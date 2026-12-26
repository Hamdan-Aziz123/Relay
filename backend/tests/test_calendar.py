"""Calendar and meetings (Phase 7) against a real database."""

import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, date, datetime, time, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.exc import IntegrityError

from app.core.database import SessionLocal
from app.services import calendar_service, email_service
from tests.helpers import invite_and_join, login, signup

PKT = ZoneInfo("Asia/Karachi")


def work_day(offset: int = 3) -> date:
    """A Monday-Saturday a few days ahead (never today, so nothing is 'in the past')."""
    day = datetime.now(PKT).date() + timedelta(days=offset)
    while day.isoweekday() == 7:
        day += timedelta(days=1)
    return day


def at(day: date, hour: int, minute: int = 0) -> str:
    return datetime.combine(day, time(hour, minute), tzinfo=PKT).isoformat()


def add_lead(
    client: TestClient, name: str = "Ahmed", email: str = "ahmed@example.com"
) -> dict[str, Any]:
    response = client.post(
        "/api/v1/leads", json={"first_name": name, "last_name": "Khan", "email": email}
    )
    assert response.status_code == 201, response.text
    return response.json()["lead"]  # type: ignore[no-any-return]


def book(client: TestClient, start: str, end: str, **extra: Any) -> Any:
    body = {
        "title": "Site visit with Ahmed",
        "type": "site_visit",
        "starts_at": start,
        "ends_at": end,
    }
    return client.post("/api/v1/meetings", json={**body, **extra})


def meeting_emails() -> list[Any]:
    return [m for m in email_service.MEMORY_OUTBOX if m.kind.startswith("meeting_")]


def test_schedule_site_visit_with_reminders_email_and_activity(
    make_client: Callable[[], TestClient],
) -> None:
    owner = make_client()
    signup(owner)
    lead = add_lead(owner)
    day = work_day()
    created = book(owner, at(day, 15), at(day, 16), lead_id=lead["id"], location="DHA Phase 5")
    assert created.status_code == 201, created.text
    meeting = created.json()
    assert meeting["status"] == "confirmed"
    assert meeting["lead"]["full_name"] == "Ahmed Khan"
    # 15:00 in Karachi (UTC+5) is 10:00 UTC.
    assert datetime.fromisoformat(meeting["starts_at"]).astimezone(UTC).hour == 10
    assert {r["kind"] for r in meeting["reminders"]} == {"customer_email", "host_in_app"}
    assert meeting["history"][0]["action"] == "created"

    [email] = meeting_emails()
    assert email.to == "ahmed@example.com"
    assert email.kind == "meeting_confirmation"
    assert "3:00 PM" in email.text and "DHA Phase 5" in email.text

    summaries = [a["summary"] for a in owner.get(f"/api/v1/leads/{lead['id']}/activities").json()]
    assert any(s.startswith("Site visit scheduled") for s in summaries)
    listed = owner.get(
        "/api/v1/meetings", params={"from": at(day, 0), "to": at(day, 23), "lead_id": lead["id"]}
    ).json()
    assert [m["id"] for m in listed] == [meeting["id"]]


def test_conflicts_buffer_and_suggestion(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    day = work_day()
    assert book(owner, at(day, 15), at(day, 16)).status_code == 201
    overlap = book(owner, at(day, 15, 30), at(day, 16, 30))
    assert overlap.status_code == 409
    error = overlap.json()["error"]
    assert error["code"] == "MEETING_CONFLICT"
    # The buffer (15 min) blocks 16:00-16:15, so the next free half hour is 16:30.
    suggested = datetime.fromisoformat(error["fields"]["suggested_start"]).astimezone(PKT)
    assert (suggested.hour, suggested.minute) == (16, 30)
    in_buffer = book(owner, at(day, 16, 10), at(day, 17))
    assert in_buffer.status_code == 409
    assert book(owner, at(day, 16, 15), at(day, 17)).status_code == 201


def test_working_hours_past_and_manager_override(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    day = work_day()
    early = book(owner, at(day, 8), at(day, 9))
    assert early.status_code == 422
    assert early.json()["error"]["code"] == "OUTSIDE_WORKING_HOURS"
    assert book(owner, at(day, 8), at(day, 9), allow_outside_hours=True).status_code == 201
    assert book(agent, at(day, 20), at(day, 21), allow_outside_hours=True).status_code == 403

    sunday = day + timedelta(days=(7 - day.isoweekday()))
    assert book(owner, at(sunday, 11), at(sunday, 12)).status_code == 422

    yesterday = datetime.now(PKT).date() - timedelta(days=1)
    past = book(owner, at(yesterday, 11), at(yesterday, 12), allow_outside_hours=True)
    assert past.json()["error"]["code"] == "MEETING_IN_PAST"
    backwards = book(owner, at(day, 12), at(day, 11))
    assert backwards.status_code == 422


def test_reschedule_and_cancel(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    lead = add_lead(owner)
    day = work_day()
    first = book(owner, at(day, 11), at(day, 12), lead_id=lead["id"]).json()
    second = book(owner, at(day, 14), at(day, 15)).json()

    clash = owner.patch(
        f"/api/v1/meetings/{first['id']}",
        json={"sequence": first["sequence"], "starts_at": at(day, 14, 30)},
    )
    assert clash.status_code == 409
    moved = owner.patch(
        f"/api/v1/meetings/{first['id']}",
        json={"sequence": first["sequence"], "starts_at": at(day, 16)},
    )
    assert moved.status_code == 200, moved.text
    data = moved.json()
    assert data["status"] == "rescheduled"
    assert datetime.fromisoformat(data["ends_at"]).astimezone(PKT).hour == 17  # length kept
    assert [h["action"] for h in data["history"]] == ["created", "rescheduled"]
    stale = owner.patch(
        f"/api/v1/meetings/{first['id']}", json={"sequence": first["sequence"], "title": "x"}
    )
    assert stale.status_code == 409
    assert [m.kind for m in meeting_emails()] == ["meeting_confirmation", "meeting_rescheduled"]

    cancelled = owner.post(f"/api/v1/meetings/{second['id']}/cancel", json={"reason": "Client ill"})
    assert cancelled.json()["status"] == "cancelled"
    assert cancelled.json()["reminders"] == []  # pending reminders were cancelled
    # The freed slot can be booked again.
    assert book(owner, at(day, 14), at(day, 15)).status_code == 201


def test_database_refuses_double_booking(
    make_client: Callable[[], TestClient], owner_engine: Engine
) -> None:
    owner = make_client()
    signup(owner)
    day = work_day()
    assert book(owner, at(day, 10), at(day, 11)).status_code == 201
    with owner_engine.begin() as connection, pytest.raises(IntegrityError):
        connection.execute(
            text(
                "INSERT INTO meetings (organization_id, host_membership_id, title, type, "
                "starts_at, ends_at, blocked_until) "
                "SELECT organization_id, host_membership_id, 'Sneaky', 'call', "
                "starts_at + interval '10 minutes', ends_at, blocked_until FROM meetings"
            )
        )


def test_concurrent_bookings_only_one_wins(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    browsers = []
    for _ in range(6):  # six signed-in browsers of the same person
        browser = make_client()
        assert login(browser, "ali@skylinerealty.pk").status_code == 200
        browsers.append(browser)
    day = work_day()

    def attempt(client: TestClient) -> int:
        return book(client, at(day, 12), at(day, 13)).status_code  # type: ignore[no-any-return]

    with ThreadPoolExecutor(max_workers=6) as pool:
        statuses = list(pool.map(attempt, browsers))
    assert sorted(statuses) == [201, 409, 409, 409, 409, 409]


def test_reminders_are_sent_once(
    make_client: Callable[[], TestClient], owner_engine: Engine
) -> None:
    owner = make_client()
    signup(owner)
    lead = add_lead(owner)
    day = work_day()
    book(owner, at(day, 15), at(day, 16), lead_id=lead["id"])
    with owner_engine.begin() as connection:
        connection.execute(
            text("UPDATE meeting_reminders SET send_at = now() - interval '1 minute'")
        )
    with SessionLocal() as db:
        assert calendar_service.send_due_reminders(db) == 2
    with SessionLocal() as db:
        assert calendar_service.send_due_reminders(db) == 0
    assert [m.kind for m in meeting_emails()].count("meeting_reminder") == 1
    with owner_engine.connect() as connection:
        notes = connection.execute(
            text("SELECT count(*) FROM notifications WHERE type = 'meeting.reminder'")
        ).scalar()
    assert notes == 1


def test_availability_and_settings(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    day = work_day()
    book(owner, at(day, 10), at(day, 11))
    avail = owner.get("/api/v1/calendar/availability", params={"date": day.isoformat()}).json()
    assert avail["working"] is True
    assert avail["timezone"] == "Asia/Karachi"
    assert len(avail["busy"]) == 1
    starts = {
        datetime.fromisoformat(s["starts_at"]).astimezone(PKT).strftime("%H:%M")
        for s in avail["free"]
    }
    assert "09:00" not in starts  # would run into the 10:00 meeting... (9:00-10:00 + 15 min buffer)
    assert "11:30" in starts and "11:00" not in starts  # 11:00-11:15 is buffer
    assert "18:00" in starts and "18:30" not in starts  # must end by 19:00

    changed = owner.patch(
        "/api/v1/calendar/settings", json={"buffer_minutes": 0, "work_days": [1, 2, 3, 4, 5]}
    )
    assert changed.status_code == 200
    assert changed.json()["work_days"] == [1, 2, 3, 4, 5]
    bad = owner.patch(
        "/api/v1/calendar/settings", json={"work_start": "18:00", "work_end": "09:00"}
    )
    assert bad.status_code == 422


def test_ics_files(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    lead = add_lead(owner)
    day = work_day()
    meeting = book(
        owner, at(day, 15), at(day, 16), lead_id=lead["id"], location="DHA, Lahore"
    ).json()
    one = owner.get(f"/api/v1/meetings/{meeting['id']}.ics")
    assert one.status_code == 200
    assert one.headers["content-type"].startswith("text/calendar")
    body = one.text
    assert body.startswith("BEGIN:VCALENDAR\r\n") and body.endswith("END:VCALENDAR\r\n")
    assert f"UID:{meeting['id']}@relay.local" in body
    assert f"DTSTART:{day.strftime('%Y%m%d')}T100000Z" in body
    assert "LOCATION:DHA\\, Lahore" in body
    export = owner.get("/api/v1/calendar/export.ics")
    assert export.text.count("BEGIN:VEVENT") == 1


def test_permissions_and_isolation(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    joined = invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal")
    day = work_day()
    owners_meeting = book(owner, at(day, 10), at(day, 11)).json()

    # Agents book only in their own calendar, and only see their meetings.
    other_host = book(
        agent, at(day, 12), at(day, 13), host_membership_id=owners_meeting["host"]["membership_id"]
    )
    assert other_host.status_code == 403
    mine = book(agent, at(day, 12), at(day, 13))
    assert mine.status_code == 201
    window = {"from": at(day, 0), "to": at(day, 23)}
    assert [m["title"] for m in agent.get("/api/v1/meetings", params=window).json()] == [
        "Site visit with Ahmed"
    ]
    assert agent.get(f"/api/v1/meetings/{owners_meeting['id']}").status_code == 404
    # A manager can book in the agent's calendar; the agent is notified.
    for_agent = book(owner, at(day, 15), at(day, 16), host_membership_id=joined["membership_id"])
    assert for_agent.status_code == 201
    assert len(agent.get("/api/v1/meetings", params=window).json()) == 2

    other = make_client()
    signup(other, email="omar@brightline.pk", organization="Brightline Marketing")
    assert other.get(f"/api/v1/meetings/{owners_meeting['id']}").status_code == 404
    assert other.get("/api/v1/meetings", params=window).json() == []
    assert other.get(f"/api/v1/meetings/{uuid.uuid4()}.ics").status_code == 404
