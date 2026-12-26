"""CSV lead import (Phase 10). Needs the `leads.import` permission."""

import uuid
from typing import Annotated
from urllib.parse import unquote

from fastapi import APIRouter, Depends, Request, status
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse

from app.api.deps import DbSession, MemberContext, require
from app.api.uploads import read_upload
from app.schemas.imports import LeadImportList, LeadImportOut, PreviewRequest, PreviewResponse
from app.services import lead_import_service as imports

router = APIRouter(prefix="/lead-imports", tags=["lead imports"])

Importer = Annotated[MemberContext, Depends(require("leads.import"))]


@router.get("", response_model=LeadImportList, summary="Recent imports and the fields to map to")
def list_imports(member: Importer, db: DbSession) -> LeadImportList:
    return LeadImportList(
        items=[imports.to_out(db, i) for i in imports.recent(db, member)],
        fields=imports.fields(),
    )


@router.post(
    "",
    response_model=LeadImportOut,
    status_code=status.HTTP_201_CREATED,
    summary="Upload a CSV file (raw body, max 2 MB, 5,000 rows)",
)
async def upload(request: Request, member: Importer, db: DbSession) -> LeadImportOut:
    data = await read_upload(request, imports.MAX_FILE_BYTES, imports.TOO_LARGE)
    # The browser sends the name URL-encoded (headers must be plain ASCII).
    filename = unquote(request.headers.get("x-filename", "leads.csv"))
    item = await run_in_threadpool(imports.upload, db, member, filename, data)
    return imports.to_out(db, item)


@router.get("/{import_id}", response_model=LeadImportOut)
def get_import(import_id: uuid.UUID, member: Importer, db: DbSession) -> LeadImportOut:
    return imports.to_out(db, imports.get(db, member, import_id))


@router.post(
    "/{import_id}/preview",
    response_model=PreviewResponse,
    summary="Check every row with the chosen columns (saves nothing)",
)
def preview(
    import_id: uuid.UUID, body: PreviewRequest, member: Importer, db: DbSession
) -> PreviewResponse:
    return imports.preview(db, member, import_id, body)


@router.post(
    "/{import_id}/start",
    response_model=LeadImportOut,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Import the rows in the background",
)
def start(import_id: uuid.UUID, member: Importer, db: DbSession) -> LeadImportOut:
    return imports.to_out(db, imports.start(db, member, import_id))


@router.post("/{import_id}/cancel", response_model=LeadImportOut)
def cancel(import_id: uuid.UUID, member: Importer, db: DbSession) -> LeadImportOut:
    return imports.to_out(db, imports.cancel(db, member, import_id))


@router.get("/{import_id}/errors.csv", summary="Skipped rows and why")
def errors_csv(import_id: uuid.UUID, member: Importer, db: DbSession) -> StreamingResponse:
    return StreamingResponse(
        imports.errors_csv(db, member, import_id),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="import-skipped-rows.csv"'},
    )
