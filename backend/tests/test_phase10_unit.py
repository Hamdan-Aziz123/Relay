"""Phase 10 pieces that need no database: CSV reading, column guessing, next actions."""

from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.errors import AppError
from app.services.lead_import_service import (
    _check_mapping,
    guess_mapping,
    parse_csv,
    read_row,
)
from app.services.next_action_service import suggest

NOW = datetime(2026, 12, 26, 10, 0, tzinfo=UTC)


def test_csv_is_read_with_excel_quirks() -> None:
    data = (
        "\ufeffName;E-mail;Phone;Phone\r\n"
        "Ayesha Khan;AYESHA@example.com ;0300 1234567;\r\n"
        ";;;\r\n"  # blank rows are skipped
        '"Bilal, Jr";bilal@example.com;;0321 7654321\r\n'
    ).encode()
    headers, rows = parse_csv(data)
    assert headers == ["Name", "E-mail", "Phone", "Phone (2)"]  # BOM gone, duplicate renamed
    assert [cells[0] for _, cells in rows] == ["Ayesha Khan", "Bilal, Jr"]
    assert rows[1][0] == 4  # line number in the file, for error messages


def test_csv_limits_and_bad_files() -> None:
    with pytest.raises(AppError) as empty:
        parse_csv(b"   ")
    assert empty.value.code == "EMPTY_FILE"
    with pytest.raises(AppError) as header_only:
        parse_csv(b"name,email\n")
    assert header_only.value.code == "NO_ROWS"
    with pytest.raises(AppError) as binary:
        parse_csv(b"PK\x03\x04\x00\x00 an xlsx file")
    assert binary.value.status_code == 415
    many = "name,email\n" + "".join(f"P{i},p{i}@x.pk\n" for i in range(5_001))
    with pytest.raises(AppError) as too_many:
        parse_csv(many.encode())
    assert too_many.value.code == "TOO_MANY_ROWS"
    wide = ",".join(f"c{i}" for i in range(51)) + "\n" + ",".join("x" * 51) + "\n"
    with pytest.raises(AppError) as columns:
        parse_csv(wide.encode())
    assert columns.value.code == "TOO_MANY_COLUMNS"


def test_columns_are_guessed_and_checked() -> None:
    mapping = guess_mapping(
        ["Customer Name", "Email Address", "Mobile", "City", "Budget (PKR)", "Notes", "Agent"]
    )
    assert mapping == {
        "Customer Name": "full_name",
        "Email Address": "email",
        "Mobile": "phone",
        "City": "location",
        "Budget (PKR)": "budget",
        "Notes": "requirements",
        "Agent": "ignore",
    }
    template = guess_mapping(
        ["Name", "Email", "Phone", "City", "Interest", "Budget", "Notes", "Priority"]
    )
    assert "ignore" not in template.values()  # the example file maps by itself
    both = guess_mapping(["Name", "First name", "Last name", "Phone"])
    assert both["Name"] == "ignore" and both["First name"] == "first_name"

    headers = ["A", "B"]
    with pytest.raises(AppError, match="name"):
        _check_mapping({"A": "email", "B": "phone"}, headers)
    with pytest.raises(AppError, match="email or a phone"):
        _check_mapping({"A": "full_name", "B": "location"}, headers)
    with pytest.raises(AppError, match="Only one column"):
        _check_mapping({"A": "email", "B": "email"}, headers)
    with pytest.raises(AppError, match="Unknown column"):
        _check_mapping({"A": "full_name", "C": "email"}, headers)


def test_rows_become_leads_or_a_reason() -> None:
    headers = ["Name", "Email", "Phone", "Priority"]
    mapping: dict[str, Any] = {
        "Name": "full_name",
        "Email": "email",
        "Phone": "phone",
        "Priority": "priority",
    }
    row, problem = read_row(
        ["Ayesha  Khan Durrani", "", "0300 1234567", "HIGH"], headers, mapping, "PK"
    )
    assert problem is None and row is not None
    assert (row.first_name, row.last_name) == ("Ayesha", "Khan Durrani")
    assert row.phone_n == "+923001234567" and row.priority == "high"

    _, problem = read_row(["", "a@b.pk", "", ""], headers, mapping, "PK")
    assert problem == "The name is empty."
    _, problem = read_row(["Omar", "not-an-email", "", ""], headers, mapping, "PK")
    assert problem is not None and "not a valid email" in problem
    _, problem = read_row(["Omar", "", "", ""], headers, mapping, "PK")
    assert problem == "Add an email or a phone number."
    _, problem = read_row(["Omar", "", "12", ""], headers, mapping, "PK")
    assert problem is not None and "not a valid phone" in problem
    row, problem = read_row(["Omar", "omar@x.pk", "12", "urgent"], headers, mapping, "PK")
    assert problem is None and row is not None
    assert row.phone is None and row.priority is None  # bad phone dropped, email kept


def _lead(**overrides: Any) -> Any:
    values: dict[str, Any] = {
        "archived_at": None,
        "stage": SimpleNamespace(kind="open"),
        "possible_duplicate_of_id": None,
        "qualification_status": "completed",
        "next_follow_up_at": None,
        "next_follow_up_note": None,
        "owner_membership_id": "someone",
        "last_contacted_at": NOW - timedelta(days=1),
        "created_at": NOW - timedelta(days=3),
        "last_activity_at": NOW - timedelta(days=1),
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_next_action_rules_in_order() -> None:
    def code(lead: Any, **kw: Any) -> str | None:
        action = suggest(lead, now=NOW, **kw)
        return action.code if action else None

    assert code(_lead()) is None
    assert code(_lead(stage=SimpleNamespace(kind="won"), possible_duplicate_of_id="x")) is None
    assert code(_lead(possible_duplicate_of_id="x", qualification_status="needs_review")) == (
        "review_duplicate"
    )
    assert code(_lead(qualification_status="needs_review"), needs_reply=True) == "review_ai"
    assert code(_lead(owner_membership_id=None), needs_reply=True) == "reply"
    overdue = suggest(
        _lead(next_follow_up_at=NOW - timedelta(days=2), next_follow_up_note="Send brochure"),
        now=NOW,
    )
    assert overdue is not None and overdue.label == "Follow-up overdue by 2 days: Send brochure"
    assert code(_lead(owner_membership_id=None, last_contacted_at=None)) == "assign"
    waiting = suggest(_lead(last_contacted_at=None), now=NOW)
    assert waiting is not None and (waiting.tone, waiting.label) == (
        "urgent",
        "Make first contact · waiting 3 days",
    )
    assert code(_lead(next_follow_up_at=NOW + timedelta(hours=5))) == "follow_up_due"
    quiet = suggest(_lead(last_activity_at=NOW - timedelta(days=9)), now=NOW)
    assert quiet is not None and quiet.label == "Check in · quiet for 9 days"
    ai = suggest(_lead(), now=NOW, ai_next_action="Share the payment plan.")
    assert ai is not None and (ai.code, ai.tone) == ("ai", "ai")
