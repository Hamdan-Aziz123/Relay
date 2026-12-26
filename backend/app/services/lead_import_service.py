"""CSV lead import (Phase 10): upload → map columns → preview → import → report.

Every row goes through the same `deduplication_service.capture` as a website
inquiry, so an import never creates a second lead for someone who is already
there: the row is attached to the existing lead instead (same policy, same
timeline entries).

Safety:
- Files: max 2 MB, 5,000 rows, 50 columns; read as text only (never run).
- Rows are saved one by one inside a savepoint: one bad row never stops the rest.
- Progress is committed every 25 rows; a worker that crashes resumes where it
  stopped (`processed_rows`), so no row is imported twice.
- Imported leads don't start AI qualification or automations unless the person
  importing turns that on (old contacts shouldn't suddenly get workflow emails).
- The file is deleted from the database when the import ends.
"""

import csv
import io
import logging
import re
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from email_validator import EmailNotValidError, validate_email
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.context import MemberContext
from app.core.database import SessionLocal, run_after_commit
from app.core.errors import AppError
from app.core.tenancy import system_context
from app.models import (
    Lead,
    LeadImport,
    Organization,
    OrganizationMembership,
    PipelineStage,
)
from app.schemas.imports import (
    ImportField,
    ImportFieldInfo,
    ImportOptions,
    LeadImportOut,
    PreviewRequest,
    PreviewResponse,
    PreviewRow,
    RowError,
)
from app.services import audit_service, event_service
from app.services.deduplication_service import InquiryInput, capture
from app.services.normalization import normalize_email, normalize_phone

logger = logging.getLogger(__name__)

MAX_FILE_BYTES = 2 * 1024 * 1024
MAX_ROWS = 5_000
MAX_COLUMNS = 50
MAX_CELL = 1_000
MAX_ERRORS = 200
SAMPLE_ROWS = 5
PREVIEW_ROWS = 20
CHUNK = 25
STUCK_AFTER = timedelta(minutes=10)
TOO_LARGE = "The file must be 2 MB or smaller. Split it into smaller files."

FIELDS: dict[ImportField, str] = {
    "full_name": "Full name",
    "first_name": "First name",
    "last_name": "Last name",
    "email": "Email",
    "phone": "Phone",
    "company_name": "Company",
    "location": "Location",
    "interest": "Interest",
    "budget": "Budget",
    "timeline": "Timeline",
    "requirements": "Notes / requirements",
    "priority": "Priority (low, medium, high)",
    "ignore": "Don't import",
}

# Header names we recognise (lowercase, single spaces). Checked in this order.
_SYNONYMS: tuple[tuple[ImportField, tuple[str, ...]], ...] = (
    ("email", ("email", "e mail", "email address", "mail", "email id")),
    (
        "phone",
        ("phone", "phone number", "mobile", "mobile number", "cell", "whatsapp", "contact number"),
    ),
    ("first_name", ("first name", "firstname", "given name", "first")),
    ("last_name", ("last name", "lastname", "surname", "family name", "last")),
    (
        "full_name",
        ("name", "full name", "customer", "customer name", "client", "client name", "contact name"),
    ),
    ("company_name", ("company", "company name", "organization", "organisation", "business")),
    ("location", ("location", "city", "area", "address", "society", "sector")),
    ("interest", ("interest", "property", "property type", "looking for", "product", "service")),
    ("budget", ("budget", "price", "price range", "amount")),
    ("timeline", ("timeline", "timeframe", "time frame", "when")),
    ("requirements", ("notes", "note", "requirements", "message", "comments", "details")),
    ("priority", ("priority",)),
)
# Words that, inside a longer header ("customer email"), point to a field.
_CONTAINS: tuple[tuple[ImportField, str], ...] = (
    ("email", "email"),
    ("phone", "phone"),
    ("phone", "mobile"),
    ("phone", "whatsapp"),
    ("company_name", "company"),
    ("budget", "budget"),
    ("location", "city"),
)
_PHONE_CHARS = re.compile(r"[\d+]")


# ---------------------------------------------------------------- reading the file


def _decode(data: bytes) -> str:
    if b"\x00" in data[:4096]:
        raise AppError(
            "NOT_A_CSV",
            "This doesn't look like a CSV file. In Excel use File → Save As → CSV.",
            415,
        )
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:
        return data.decode("cp1252", errors="replace")  # older Excel exports


def parse_csv(data: bytes) -> tuple[list[str], list[tuple[int, list[str]]]]:
    """Headers and data rows as (line number, cells). Raises AppError if unusable."""
    if not data.strip():
        raise AppError("EMPTY_FILE", "The file is empty.", 422)
    if len(data) > MAX_FILE_BYTES:
        raise AppError("FILE_TOO_LARGE", TOO_LARGE, 413)
    text = _decode(data)
    try:
        delimiter = csv.Sniffer().sniff(text[:8192], delimiters=",;\t|").delimiter
    except csv.Error:
        delimiter = ","
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    headers: list[str] | None = None
    rows: list[tuple[int, list[str]]] = []
    try:
        for cells in reader:
            if not any(c.strip() for c in cells):
                continue
            if headers is None:
                headers = _clean_headers(cells)
                continue
            if len(rows) >= MAX_ROWS:
                raise AppError(
                    "TOO_MANY_ROWS",
                    f"A file can have at most {MAX_ROWS:,} rows. Split it into smaller files.",
                    422,
                )
            cells = [c.strip()[:MAX_CELL] for c in cells[: len(headers)]]
            cells += [""] * (len(headers) - len(cells))
            rows.append((reader.line_num, cells))
    except csv.Error as exc:
        raise AppError(
            "CSV_UNREADABLE", f"The file couldn't be read as CSV (line {reader.line_num}).", 422
        ) from exc
    if headers is None:
        raise AppError("EMPTY_FILE", "The file is empty.", 422)
    if not rows:
        raise AppError("NO_ROWS", "The file has a header row but no leads under it.", 422)
    return headers, rows


def _clean_headers(cells: list[str]) -> list[str]:
    if len(cells) > MAX_COLUMNS:
        raise AppError("TOO_MANY_COLUMNS", f"A file can have at most {MAX_COLUMNS} columns.", 422)
    headers: list[str] = []
    for index, cell in enumerate(cells, start=1):
        name = " ".join(cell.split())[:80] or f"Column {index}"
        base, n = name, 2
        while name in headers:  # two columns called "Phone" → "Phone", "Phone (2)"
            name = f"{base} ({n})"
            n += 1
        headers.append(name)
    return headers


def _key(header: str) -> str:
    return " ".join(re.sub(r"[_\-./]+", " ", header.lower()).split())


def guess_mapping(headers: list[str]) -> dict[str, ImportField]:
    """Suggest a field for each column; the person can change every choice."""
    mapping: dict[str, ImportField] = {}
    used: set[str] = set()
    for header in headers:
        key = _key(header)
        choice: ImportField = "ignore"
        for field, names in _SYNONYMS:
            if key in names and field not in used:
                choice = field
                break
        if choice == "ignore":
            for field, word in _CONTAINS:
                if word in key and field not in used:
                    choice = field
                    break
        if choice != "ignore":
            used.add(choice)
        mapping[header] = choice
    if "full_name" in used and "first_name" in used:  # "Name" + "First name": keep first/last
        for header, field in mapping.items():
            if field == "full_name":
                mapping[header] = "ignore"
    return mapping


def _check_mapping(mapping: dict[str, ImportField], headers: list[str]) -> None:
    unknown = [h for h in mapping if h not in headers]
    if unknown:
        raise AppError("MAPPING_INVALID", f"Unknown column: {unknown[0]}", 422)
    chosen = [f for f in mapping.values() if f != "ignore"]
    twice = {f for f in chosen if chosen.count(f) > 1}
    if twice:
        field = sorted(twice)[0]
        raise AppError(
            "MAPPING_INVALID", f"Only one column can be imported as {FIELDS[field]}.", 422
        )
    if "full_name" not in chosen and "first_name" not in chosen:
        raise AppError("MAPPING_INVALID", "Choose the column with the customer's name.", 422)
    if "email" not in chosen and "phone" not in chosen:
        raise AppError("MAPPING_INVALID", "Choose an email or a phone column.", 422)


# ---------------------------------------------------------------- one row


@dataclass
class RowData:
    first_name: str
    last_name: str | None
    email: str | None
    phone: str | None
    email_n: str | None
    phone_n: str | None
    values: dict[str, str | None]
    priority: str | None


def read_row(
    cells: list[str],
    headers: list[str],
    mapping: dict[str, ImportField],
    region: str,
) -> tuple[RowData | None, str | None]:
    """One CSV row → RowData, or the reason it will be skipped."""
    values: dict[str, str | None] = {}
    for header, cell in zip(headers, cells, strict=True):
        field = mapping.get(header, "ignore")
        if field != "ignore":
            values[field] = cell or None

    first, last = values.get("first_name"), values.get("last_name")
    if not first and values.get("full_name"):
        parts = (values["full_name"] or "").split()
        first, last = parts[0], " ".join(parts[1:]) or last
    if not first:
        return None, "The name is empty."

    email = values.get("email")
    email_n = None
    if email:
        try:
            validate_email(email, check_deliverability=False)
        except EmailNotValidError:
            return None, f'"{email[:80]}" is not a valid email.'
        email_n = normalize_email(email)
    phone = values.get("phone")
    phone_n = normalize_phone(phone, region) if phone else None
    if phone and phone_n is None and len(_PHONE_CHARS.findall(phone)) < 7:
        if not email:
            return None, f'"{phone[:40]}" is not a valid phone number.'
        phone = None  # keep the row (it has an email), drop the unusable phone
    if not email and not phone:
        return None, "Add an email or a phone number."
    priority = (values.get("priority") or "").lower() or None
    if priority not in (None, "low", "medium", "high"):
        priority = None
    return (
        RowData(
            first_name=first[:120],
            last_name=(last or None) and last[:120],
            email=email,
            phone=phone,
            email_n=email_n,
            phone_n=phone_n,
            values=values,
            priority=priority,
        ),
        None,
    )


# ---------------------------------------------------------------- views


def _sample(item: LeadImport) -> list[list[str]]:
    if item.file_data is None or item.status not in ("uploaded", "ready"):
        return []
    try:
        _, rows = parse_csv(item.file_data)
    except AppError:
        return []
    return [cells for _, cells in rows[:SAMPLE_ROWS]]


def to_out(db: Session, item: LeadImport) -> LeadImportOut:
    creator = (
        db.get(OrganizationMembership, item.created_by_membership_id)
        if item.created_by_membership_id
        else None
    )
    return LeadImportOut(
        id=item.id,
        filename=item.filename,
        status=item.status,  # type: ignore[arg-type]
        headers=item.headers,
        sample=_sample(item),
        mapping=item.mapping,
        options=ImportOptions.model_validate(item.options or {}),
        total_rows=item.total_rows,
        processed_rows=item.processed_rows,
        created_count=item.created_count,
        attached_count=item.attached_count,
        skipped_count=item.skipped_count,
        errors=[RowError.model_validate(e) for e in item.errors],
        created_by=creator.user.full_name if creator else None,
        created_at=item.created_at,
        started_at=item.started_at,
        finished_at=item.finished_at,
    )


def fields() -> list[ImportFieldInfo]:
    return [ImportFieldInfo(key=k, label=v) for k, v in FIELDS.items()]


def _get(db: Session, member: MemberContext, import_id: uuid.UUID) -> LeadImport:
    item = db.scalar(
        select(LeadImport).where(
            LeadImport.id == import_id, LeadImport.organization_id == member.organization.id
        )
    )
    if item is None:
        raise AppError("NOT_FOUND", "Import not found.", 404)
    return item


def get(db: Session, member: MemberContext, import_id: uuid.UUID) -> LeadImport:
    return _get(db, member, import_id)


def recent(db: Session, member: MemberContext, limit: int = 10) -> list[LeadImport]:
    return list(
        db.scalars(
            select(LeadImport)
            .where(LeadImport.organization_id == member.organization.id)
            .order_by(LeadImport.created_at.desc())
            .limit(limit)
        )
    )


# ---------------------------------------------------------------- steps


def upload(db: Session, member: MemberContext, filename: str, data: bytes) -> LeadImport:
    headers, rows = parse_csv(data)
    name = re.sub(r"[^\w .()-]+", "", filename.rsplit("/", 1)[-1])[:120] or "leads.csv"
    item = LeadImport(
        organization_id=member.organization.id,
        created_by_membership_id=member.membership.id,
        filename=name,
        status="uploaded",
        headers=headers,
        mapping=guess_mapping(headers),
        options={},
        total_rows=len(rows),
        file_data=data,
    )
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


def _check_options(db: Session, member: MemberContext, options: ImportOptions) -> None:
    if options.owner_membership_id is not None:
        if (
            member.scope("leads.assign") != "all"
            and options.owner_membership_id != member.membership.id
        ):
            raise AppError("PERMISSION_DENIED", "You can't assign leads to other people.", 403)
        owner = db.scalar(
            select(OrganizationMembership).where(
                OrganizationMembership.id == options.owner_membership_id,
                OrganizationMembership.organization_id == member.organization.id,
                OrganizationMembership.status == "active",
            )
        )
        if owner is None:
            raise AppError(
                "MEMBER_NOT_FOUND",
                "Choose an active member of your organization.",
                422,
                {"owner_membership_id": "Not an active member"},
            )
    if options.stage_id is not None:
        stage = db.scalar(
            select(PipelineStage).where(
                PipelineStage.id == options.stage_id,
                PipelineStage.organization_id == member.organization.id,
                PipelineStage.kind == "open",
            )
        )
        if stage is None:
            raise AppError(
                "STAGE_NOT_FOUND",
                "Choose an open stage of one of your pipelines.",
                422,
                {"stage_id": "Unknown stage"},
            )


def preview(
    db: Session, member: MemberContext, import_id: uuid.UUID, body: PreviewRequest
) -> PreviewResponse:
    """Check every row without saving anything; remember the choices."""
    item = _get(db, member, import_id)
    if item.status not in ("uploaded", "ready") or item.file_data is None:
        raise AppError("IMPORT_NOT_EDITABLE", "This import has already started.", 409)
    headers, rows = parse_csv(item.file_data)
    mapping = {h: body.mapping.get(h, "ignore") for h in headers}
    _check_mapping({**mapping, **body.mapping}, headers)
    _check_options(db, member, body.options)
    region = member.organization.default_phone_region

    parsed: list[tuple[int, RowData | None, str | None]] = [
        (line, *read_row(cells, headers, mapping, region)) for line, cells in rows
    ]
    emails = {r.email_n for _, r, _ in parsed if r and r.email_n}
    phones = {r.phone_n for _, r, _ in parsed if r and r.phone_n}
    by_email: dict[str, Lead] = {}
    by_phone: dict[str, Lead] = {}
    if emails or phones:
        conditions = []
        if emails:
            conditions.append(Lead.email_normalized.in_(emails))
        if phones:
            conditions.append(Lead.phone_e164.in_(phones))
        for lead in db.scalars(
            select(Lead)
            .where(Lead.organization_id == member.organization.id, or_(*conditions))
            .order_by(Lead.created_at)
        ).unique():
            if lead.email_normalized:
                by_email.setdefault(lead.email_normalized, lead)
            if lead.phone_e164:
                by_phone.setdefault(lead.phone_e164, lead)

    counts = {"create": 0, "attach": 0, "merge_in_file": 0, "skip": 0}
    preview_rows: list[PreviewRow] = []
    errors: list[RowError] = []
    seen: dict[str, int] = {}
    for line, row, error in parsed:
        if row is None:
            outcome, detail = "skip", error or "Skipped"
            errors.append(RowError(row=line, message=detail))
        else:
            outcome, detail = _classify(row, line, by_email, by_phone, seen)
        counts[outcome] += 1
        if len(preview_rows) < PREVIEW_ROWS:
            preview_rows.append(
                PreviewRow(
                    row=line,
                    name=" ".join(p for p in (row.first_name, row.last_name) if p) if row else None,
                    email=row.email if row else None,
                    phone=row.phone if row else None,
                    outcome=outcome,  # type: ignore[arg-type]
                    detail=detail,
                )
            )

    item.mapping = mapping
    item.options = body.options.model_dump(mode="json")
    item.total_rows = len(rows)
    item.status = "ready"
    db.commit()
    db.refresh(item)
    return PreviewResponse(
        lead_import=to_out(db, item),
        total_rows=len(rows),
        create=counts["create"],
        attach=counts["attach"],
        merge_in_file=counts["merge_in_file"],
        skip=counts["skip"],
        rows=preview_rows,
        errors=errors[:MAX_ERRORS],
    )


def _classify(
    row: RowData,
    line: int,
    by_email: dict[str, Lead],
    by_phone: dict[str, Lead],
    seen: dict[str, int],
) -> tuple[str, str]:
    """What will happen to a valid row: new lead, added to a lead, or merged in the file."""
    email_key = f"e:{row.email_n}" if row.email_n else None
    phone_key = f"p:{row.phone_n}" if row.phone_n else None
    existing = (by_email.get(row.email_n) if row.email_n else None) or (
        by_phone.get(row.phone_n) if row.phone_n else None
    )
    earlier = (seen.get(email_key) if email_key else None) or (
        seen.get(phone_key) if phone_key else None
    )
    for key in (email_key, phone_key):
        if key:
            seen.setdefault(key, line)
    if existing is not None:
        same = "email" if row.email_n and existing.email_normalized == row.email_n else "phone"
        detail = f"Already a lead: {existing.full_name} (same {same}). Added to it."
        if existing.archived_at is not None:
            detail += " The archived lead will be restored."
        return "attach", detail
    if earlier is not None:
        return "merge_in_file", f"Same person as row {earlier}. Added to that lead."
    return "create", "New lead"


def _queue(db: Session, import_id: str) -> None:
    if get_settings().ai_task_mode == "celery":
        from app.workers.tasks import run_lead_import_task  # late import: avoids a cycle

        run_after_commit(db, lambda: run_lead_import_task.delay(import_id))
        db.commit()
    else:  # tests and "AI off" setups: import right away
        db.commit()
        run_import(import_id)


def start(db: Session, member: MemberContext, import_id: uuid.UUID) -> LeadImport:
    item = _get(db, member, import_id)
    if item.status != "ready":
        raise AppError("IMPORT_NOT_READY", "Check the preview first, then start the import.", 409)
    _check_options(db, member, ImportOptions.model_validate(item.options or {}))
    item.status = "importing"
    item.started_at = datetime.now(UTC)
    item.processed_rows = item.created_count = item.attached_count = item.skipped_count = 0
    item.errors = []
    _queue(db, str(item.id))
    db.refresh(item)
    return item


def cancel(db: Session, member: MemberContext, import_id: uuid.UUID) -> LeadImport:
    """Discard an import that hasn't run, or stop one that is running.

    Rows already imported stay (they are normal leads now).
    """
    item = _get(db, member, import_id)
    if item.status in ("completed", "failed", "cancelled"):
        return item
    item.status = "cancelled"
    item.finished_at = datetime.now(UTC)
    item.file_data = None
    db.commit()
    db.refresh(item)
    return item


def errors_csv(db: Session, member: MemberContext, import_id: uuid.UUID) -> Iterator[str]:
    item = _get(db, member, import_id)
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["Row", "Problem"])
    for error in item.errors:
        message = str(error.get("message", ""))
        if message[:1] in ("=", "+", "-", "@"):  # never let Excel run a formula
            message = "'" + message
        writer.writerow([error.get("row"), message])
    yield out.getvalue()


# ---------------------------------------------------------------- the worker job


def _event_extra(item: LeadImport, options: ImportOptions) -> dict[str, Any]:
    return {
        "bulk_import": str(item.id),
        "qualify_with_ai": options.qualify_with_ai,
        "run_automations": options.run_automations,
    }


def _finish(db: Session, item: LeadImport, status: str) -> None:
    item.status = status
    item.finished_at = datetime.now(UTC)
    item.file_data = None
    item.errors = item.errors[:MAX_ERRORS]
    creator = (
        db.get(OrganizationMembership, item.created_by_membership_id)
        if item.created_by_membership_id
        else None
    )
    summary = (
        f"{item.created_count} new, {item.attached_count} added to existing leads, "
        f"{item.skipped_count} skipped"
    )
    audit_service.record(
        db,
        organization_id=item.organization_id,
        actor_user_id=creator.user_id if creator else None,
        action=f"leads.import_{status}",
        entity_type="lead_import",
        entity_id=item.id,
        details={
            "filename": item.filename,
            "created": item.created_count,
            "attached": item.attached_count,
            "skipped": item.skipped_count,
        },
    )
    if creator is not None:
        event_service.notify(
            db,
            organization_id=item.organization_id,
            recipient_membership_id=creator.id,
            notification_type="import.finished" if status == "completed" else "import.failed",
            title=f"Import {'finished' if status == 'completed' else 'failed'}: {item.filename}",
            body=summary,
            link=f"/leads/import?id={item.id}",
        )
    owner_id = (item.options or {}).get("owner_membership_id")
    if owner_id and item.created_count and str(owner_id) != str(item.created_by_membership_id):
        event_service.notify(
            db,
            organization_id=item.organization_id,
            recipient_membership_id=uuid.UUID(str(owner_id)),
            notification_type="lead.assigned",
            title=f"{item.created_count} imported leads were assigned to you",
            body=item.filename,
            link="/leads?view=mine",
        )


def run_import(import_id: object) -> str:
    """Import the rows (resumes after `processed_rows`). Returns the final status."""
    with SessionLocal() as db, system_context(db):
        item = db.get(LeadImport, uuid.UUID(str(import_id)))
        if item is None or item.status != "importing":
            return "skipped"
        organization = db.get(Organization, item.organization_id)
        if organization is None or organization.deletion_requested_at is not None:
            return "skipped"
        try:
            headers, rows = parse_csv(item.file_data or b"")
        except AppError as exc:
            item.errors = [{"row": 0, "message": exc.message}]
            _finish(db, item, "failed")
            db.commit()
            return "failed"

        options = ImportOptions.model_validate(item.options or {})
        extra = _event_extra(item, options)
        mapping: dict[str, ImportField] = item.mapping
        errors: list[dict[str, Any]] = list(item.errors)
        region = organization.default_phone_region
        try:
            for index in range(item.processed_rows, len(rows)):
                line, cells = rows[index]
                row, problem = read_row(cells, headers, mapping, region)
                if row is not None:
                    problem = _save_row(
                        db, organization, item, options, extra, row, line, headers, cells
                    )
                if problem is not None:
                    item.skipped_count += 1
                    if len(errors) < MAX_ERRORS:
                        errors.append({"row": line, "message": problem})
                item.processed_rows = index + 1
                if item.processed_rows % CHUNK == 0:
                    item.errors = list(errors)
                    db.commit()
                    db.refresh(item)
                    if item.status != "importing":  # cancelled meanwhile
                        return item.status
            item.errors = list(errors)
            _finish(db, item, "completed")
            db.commit()
            return "completed"
        except Exception:
            logger.exception("Lead import %s failed", item.id)
            db.rollback()
            item = db.get(LeadImport, uuid.UUID(str(import_id)))
            if item is None:
                return "failed"
            item.errors = [*item.errors, {"row": 0, "message": "The import stopped unexpectedly."}]
            _finish(db, item, "failed")
            db.commit()
            return "failed"


def _save_row(
    db: Session,
    organization: Organization,
    item: LeadImport,
    options: ImportOptions,
    extra: dict[str, Any],
    row: RowData,
    line: int,
    headers: list[str],
    cells: list[str],
) -> str | None:
    """Save one row inside a savepoint. Returns a problem, or None when saved."""
    v = row.values
    try:
        with db.begin_nested():
            result = capture(
                db,
                organization,
                InquiryInput(
                    first_name=row.first_name,
                    last_name=row.last_name,
                    email=row.email,
                    phone=row.phone,
                    source="import",
                    company_name=v.get("company_name"),
                    interest=v.get("interest"),
                    budget_text=v.get("budget"),
                    location=v.get("location"),
                    timeline_text=v.get("timeline"),
                    requirements=v.get("requirements"),
                    raw_payload={
                        "import_id": str(item.id),
                        "file": item.filename,
                        "row": line,
                        "values": dict(zip(headers, cells, strict=True)),
                    },
                    created_by_membership_id=item.created_by_membership_id,
                    owner_membership_id=options.owner_membership_id,
                    stage_id=options.stage_id,
                    event_extra=extra,
                ),
            )
            if result.created and row.priority:
                result.lead.priority = row.priority
    except AppError as exc:
        return exc.message
    except Exception:
        logger.exception("Import %s: row %s could not be saved", item.id, line)
        return "This row couldn't be saved."
    if result.created:
        item.created_count += 1
    else:
        item.attached_count += 1
    return None


def resume_stuck(db: Session) -> int:
    """Re-queue imports whose worker disappeared (called by the stale-task sweep)."""
    cutoff = datetime.now(UTC) - STUCK_AFTER
    with system_context(db):
        stuck = [
            str(i)
            for i in db.scalars(
                select(LeadImport.id).where(
                    LeadImport.status == "importing", LeadImport.updated_at < cutoff
                )
            )
        ]
    if stuck and get_settings().ai_task_mode == "celery":
        from app.workers.tasks import run_lead_import_task

        for import_id in stuck:
            run_lead_import_task.delay(import_id)
    return len(stuck)
