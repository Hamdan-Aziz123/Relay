"""Lead capture, deduplication and lead management against a real database."""

import itertools
import uuid
from collections.abc import Callable
from concurrent.futures import ThreadPoolExecutor
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.engine import Engine

from tests.helpers import invite_and_join, signup

FORM = "/api/v1/public/forms/skyline-realty"


def inquiry(**overrides: Any) -> dict[str, Any]:
    body: dict[str, Any] = {
        "submission_id": str(uuid.uuid4()),
        "full_name": "Ahmed Khan",
        "email": "ahmed@example.com",
        "phone": "+92 300 1234567",
        "interest": "Buy an apartment",
        "budget": "2 crore",
        "location": "Lahore",
        "timeline": "Within 3 months",
        "message": "I want to buy a 2-bedroom apartment in Lahore. My budget is 2 crore. "
        "I want to move within 3 months.",
        "consent": True,
    }
    body.update(overrides)
    return body


_visitor_numbers = itertools.count(1)


def visitor(make_client: Callable[[], TestClient]) -> TestClient:
    """A website visitor: no sign-in, no CSRF header, their own IP address
    (rate limits count per IP)."""
    client = make_client()
    client.headers.pop("X-CSRF-Token", None)
    number = next(_visitor_numbers)
    client.headers["X-Forwarded-For"] = f"203.0.{number // 250}.{number % 250 + 1}"
    return client


def test_public_form_describes_itself(make_client: Callable[[], TestClient]) -> None:
    signup(make_client())
    form = visitor(make_client).get(FORM)
    assert form.status_code == 200
    body = form.json()
    assert body["organization_name"] == "Skyline Realty"
    assert "Buy an apartment" in body["interest_options"]
    assert body["consent_text"] == "Skyline Realty may contact me about this inquiry."
    assert visitor(make_client).get("/api/v1/public/forms/nobody").status_code == 404


def test_first_inquiry_creates_a_lead(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    response = visitor(make_client).post(f"{FORM}/inquiries", json=inquiry())
    assert response.status_code == 201, response.text
    assert response.json()["reference"].startswith("SR-")

    leads = owner.get("/api/v1/leads").json()
    assert leads["total"] == 1
    lead = leads["items"][0]
    assert lead["full_name"] == "Ahmed Khan"
    assert lead["source"] == "website_form"
    assert lead["stage"]["name"] == "New"

    detail = owner.get(f"/api/v1/leads/{lead['id']}").json()
    assert detail["budget_amount"] == 20_000_000
    assert detail["deal_value"] == 20_000_000  # decision D12
    assert detail["location"] == "Lahore"
    assert detail["inquiry_count"] == 1
    timeline = owner.get(f"/api/v1/leads/{lead['id']}/activities").json()
    assert timeline[0]["summary"] == "Lead created from Website inquiry"


def test_second_inquiry_with_same_email_is_attached(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    site = visitor(make_client)
    first = site.post(f"{FORM}/inquiries", json=inquiry()).json()
    second = site.post(
        f"{FORM}/inquiries",
        json=inquiry(
            email=" AHMED@example.com ", phone="0300-1234567", message="Is a site visit possible?"
        ),
    ).json()
    assert first["reference"] != second["reference"]

    leads = owner.get("/api/v1/leads").json()
    assert leads["total"] == 1
    lead_id = leads["items"][0]["id"]
    inquiries = owner.get(f"/api/v1/leads/{lead_id}/inquiries").json()
    assert len(inquiries) == 2
    assert inquiries[0]["matched_by"] == "email"
    assert inquiries[0]["message"] == "Is a site visit possible?"
    assert inquiries[1]["message"].startswith("I want to buy")  # original kept unchanged
    summaries = [a["summary"] for a in owner.get(f"/api/v1/leads/{lead_id}/activities").json()]
    assert any("matched by email, no duplicate created" in s for s in summaries)


def test_phone_match_and_conflict(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    site = visitor(make_client)
    site.post(f"{FORM}/inquiries", json=inquiry(email="ahmed@example.com", phone="+92 300 1111111"))
    # Same phone, new email → attached by phone.
    site.post(f"{FORM}/inquiries", json=inquiry(email="ahmed.k@work.pk", phone="03001111111"))
    assert owner.get("/api/v1/leads").json()["total"] == 1

    site.post(
        f"{FORM}/inquiries",
        json=inquiry(full_name="Sana Malik", email="sana@example.com", phone="+92 321 2222222"),
    )
    # Email of Ahmed, phone of Sana → attached to Ahmed, flagged as possible duplicate.
    site.post(f"{FORM}/inquiries", json=inquiry(email="ahmed@example.com", phone="+92 321 2222222"))
    leads = owner.get("/api/v1/leads").json()
    assert leads["total"] == 2
    review = owner.get("/api/v1/leads", params={"view": "needs_review"}).json()
    assert [lead["full_name"] for lead in review["items"]] == ["Ahmed Khan"]
    ahmed = owner.get(f"/api/v1/leads/{review['items'][0]['id']}").json()
    assert ahmed["possible_duplicate_of"]["full_name"] == "Sana Malik"


def test_resubmitting_the_same_form_is_idempotent(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    body = inquiry()
    site = visitor(make_client)
    first = site.post(f"{FORM}/inquiries", json=body).json()
    again = site.post(f"{FORM}/inquiries", json=body).json()
    assert again["reference"] == first["reference"]
    lead_id = owner.get("/api/v1/leads").json()["items"][0]["id"]
    assert len(owner.get(f"/api/v1/leads/{lead_id}/inquiries").json()) == 1


def test_concurrent_submissions_create_one_lead(
    make_client: Callable[[], TestClient], owner_engine: Engine
) -> None:
    signup(make_client())
    browsers = [visitor(make_client) for _ in range(10)]

    def submit(client: TestClient) -> int:
        return client.post(f"{FORM}/inquiries", json=inquiry()).status_code

    with ThreadPoolExecutor(max_workers=10) as pool:
        statuses = list(pool.map(submit, browsers))
    assert statuses == [201] * 10
    with owner_engine.connect() as connection:
        assert connection.execute(text("SELECT count(*) FROM leads")).scalar() == 1
        assert connection.execute(text("SELECT count(*) FROM inquiries")).scalar() == 10
        refs = connection.execute(
            text("SELECT count(DISTINCT reference_code) FROM inquiries")
        ).scalar()
        assert refs == 10


def test_honeypot_and_validation(
    make_client: Callable[[], TestClient], owner_engine: Engine
) -> None:
    signup(make_client())
    site = visitor(make_client)
    bot = site.post(f"{FORM}/inquiries", json=inquiry(website="http://spam.example"))
    assert bot.status_code == 201  # looks accepted...
    with owner_engine.connect() as connection:  # ...but nothing was stored
        assert connection.execute(text("SELECT count(*) FROM inquiries")).scalar() == 0
    bad = site.post(f"{FORM}/inquiries", json=inquiry(email="ahmed@example", consent=False))
    assert bad.status_code == 422
    assert {"email", "consent"} <= set(bad.json()["error"]["fields"])


def test_public_form_rate_limit(make_client: Callable[[], TestClient]) -> None:
    signup(make_client())
    site = visitor(make_client)
    statuses = [
        site.post(
            f"{FORM}/inquiries",
            json=inquiry(email=f"person{i}@example.com", phone=f"+92 300 55500{i:02d}"),
        ).status_code
        for i in range(11)
    ]
    assert statuses[:10] == [201] * 10
    assert statuses[10] == 429


def test_manual_lead_with_duplicate_warning(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    created = owner.post(
        "/api/v1/leads",
        json={
            "first_name": "Ayesha",
            "last_name": "Rahman",
            "email": "ayesha.r@example.com",
            "phone": "+92 333 9876543",
            "budget": "45,000,000",
            "location": "Lahore",
            "requirements": "3-bedroom house near Johar Town, family of five.",
        },
    )
    assert created.status_code == 201, created.text
    assert created.json()["created"] is True

    check = owner.get(
        "/api/v1/leads/duplicate-check", params={"email": "Ayesha.R@example.com"}
    ).json()
    assert check["match"]["full_name"] == "Ayesha Rahman"
    assert check["match"]["matched_by"] == "email"
    assert owner.get(
        "/api/v1/leads/duplicate-check", params={"email": "new@example.com"}
    ).json() == {"match": None}

    again = owner.post(
        "/api/v1/leads", json={"first_name": "Ayesha", "email": "ayesha.r@example.com"}
    )
    assert again.status_code == 200
    assert again.json()["created"] is False
    assert owner.get("/api/v1/leads").json()["total"] == 1


def test_agent_sees_only_assigned_leads(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    joined = invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal Qureshi")
    bilal_id = joined["membership_id"]

    site = visitor(make_client)
    site.post(f"{FORM}/inquiries", json=inquiry())
    site.post(
        f"{FORM}/inquiries",
        json=inquiry(full_name="Sana Malik", email="sana@example.com", phone="+92 321 2222222"),
    )
    leads = owner.get("/api/v1/leads").json()["items"]
    ahmed = next(lead for lead in leads if lead["full_name"] == "Ahmed Khan")
    sana = next(lead for lead in leads if lead["full_name"] == "Sana Malik")

    assert agent.get("/api/v1/leads").json()["total"] == 0
    assert agent.get(f"/api/v1/leads/{ahmed['id']}").status_code == 404

    assigned = owner.patch(f"/api/v1/leads/{ahmed['id']}", json={"owner_membership_id": bilal_id})
    assert assigned.status_code == 200
    assert assigned.json()["owner"]["full_name"] == "Bilal Qureshi"

    visible = agent.get("/api/v1/leads").json()
    assert [lead["full_name"] for lead in visible["items"]] == ["Ahmed Khan"]
    assert agent.get(f"/api/v1/leads/{sana['id']}").status_code == 404
    counts = agent.get("/api/v1/leads/counts").json()
    assert counts["all"] == 1
    assert counts["mine"] == 1

    # Agents can edit their lead, but not reassign, archive or delete it.
    assert (
        agent.patch(f"/api/v1/leads/{ahmed['id']}", json={"location": "DHA Lahore"}).status_code
        == 200
    )
    assert (
        agent.patch(f"/api/v1/leads/{ahmed['id']}", json={"owner_membership_id": None}).status_code
        == 403
    )
    assert agent.post(f"/api/v1/leads/{ahmed['id']}/archive").status_code == 403
    assert agent.delete(f"/api/v1/leads/{ahmed['id']}").status_code == 403

    # A lead an agent adds is theirs.
    mine = agent.post(
        "/api/v1/leads", json={"first_name": "Usman", "email": "usman@alibuilders.pk"}
    )
    assert mine.json()["lead"]["owner"]["full_name"] == "Bilal Qureshi"


def test_stage_rules(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    visitor(make_client).post(f"{FORM}/inquiries", json=inquiry())
    lead = owner.get("/api/v1/leads").json()["items"][0]
    detail = owner.get(f"/api/v1/leads/{lead['id']}").json()
    stages = {s["name"]: s["id"] for s in detail["pipeline"]["stages"]}

    moved = owner.patch(f"/api/v1/leads/{lead['id']}", json={"stage_id": stages["Qualified"]})
    assert moved.json()["stage"]["name"] == "Qualified"

    no_reason = owner.patch(f"/api/v1/leads/{lead['id']}", json={"stage_id": stages["Lost"]})
    assert no_reason.status_code == 422
    assert no_reason.json()["error"]["code"] == "LOST_REASON_REQUIRED"

    lost = owner.patch(
        f"/api/v1/leads/{lead['id']}",
        json={"stage_id": stages["Lost"], "lost_reason": "Bought elsewhere"},
    )
    assert lost.json()["lost_reason"] == "Bought elsewhere"

    blocked = owner.patch(f"/api/v1/leads/{lead['id']}", json={"stage_id": stages["New"]})
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "REOPEN_REQUIRED"

    reopened = owner.patch(
        f"/api/v1/leads/{lead['id']}", json={"stage_id": stages["New"], "reopen": True}
    )
    assert reopened.json()["stage"]["name"] == "New"
    assert reopened.json()["lost_reason"] is None
    summaries = [a["summary"] for a in owner.get(f"/api/v1/leads/{lead['id']}/activities").json()]
    assert "Stage changed: New → Qualified" in summaries
    assert "Lead reopened: Lost → New" in summaries


def test_filters_search_sort_and_pages(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    for i in range(12):
        visitor(make_client).post(
            f"{FORM}/inquiries",
            json=inquiry(
                full_name=f"Customer {i:02d}",
                email=f"c{i}@example.com",
                phone=f"+92 300 77700{i:02d}",
            ),
        )
    first_page = owner.get(
        "/api/v1/leads", params={"page_size": 10, "sort": "full_name", "order": "asc"}
    ).json()
    assert first_page["total"] == 12
    assert len(first_page["items"]) == 10
    assert first_page["items"][0]["full_name"] == "Customer 00"
    second = owner.get(
        "/api/v1/leads", params={"page": 2, "page_size": 10, "sort": "full_name", "order": "asc"}
    ).json()
    assert [lead["full_name"] for lead in second["items"]] == ["Customer 10", "Customer 11"]

    assert owner.get("/api/v1/leads", params={"q": "customer 07"}).json()["total"] == 1
    assert owner.get("/api/v1/leads", params={"q": "c7@example"}).json()["total"] == 1
    assert owner.get("/api/v1/leads", params={"q": "0300 7770011"}).json()["total"] == 1
    assert (
        owner.get("/api/v1/leads", params={"q": "100%_"}).json()["total"] == 0
    )  # % and _ are literal
    assert owner.get("/api/v1/leads", params={"source": "referral"}).json()["total"] == 0
    assert owner.get("/api/v1/leads", params={"owner": "unassigned"}).json()["total"] == 12
    assert owner.get("/api/v1/leads", params={"page_size": 7}).status_code == 422


def test_bulk_archive_restore_and_export(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    site = visitor(make_client)
    site.post(f"{FORM}/inquiries", json=inquiry())
    site.post(
        f"{FORM}/inquiries",
        json=inquiry(
            full_name="=HYPERLINK(evil)", email="evil@example.com", phone="+92 321 2222222"
        ),
    )
    ids = [lead["id"] for lead in owner.get("/api/v1/leads").json()["items"]]

    archived = owner.post("/api/v1/leads/bulk", json={"lead_ids": ids, "action": "archive"})
    assert archived.json() == {"updated": 2, "skipped": 0}
    assert owner.get("/api/v1/leads").json()["total"] == 0
    assert owner.get("/api/v1/leads", params={"view": "archived"}).json()["total"] == 2
    owner.post("/api/v1/leads/bulk", json={"lead_ids": ids, "action": "restore"})

    csv = owner.get("/api/v1/leads/export.csv")
    assert csv.status_code == 200
    assert csv.headers["content-type"].startswith("text/csv")
    lines = csv.text.lstrip("\ufeff").splitlines()
    assert lines[0].startswith("Name,Email,Phone")
    assert len(lines) == 3
    assert any(line.startswith("'=HYPERLINK") for line in lines)  # formula neutralised


def test_notes(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    visitor(make_client).post(f"{FORM}/inquiries", json=inquiry())
    lead_id = owner.get("/api/v1/leads").json()["items"][0]["id"]
    note = owner.post(f"/api/v1/leads/{lead_id}/notes", json={"body": "Prefers DHA or Gulberg."})
    assert note.status_code == 201
    edited = owner.patch(
        f"/api/v1/leads/{lead_id}/notes/{note.json()['id']}", json={"body": "Prefers DHA."}
    )
    assert edited.json()["body"] == "Prefers DHA."
    assert owner.get(f"/api/v1/leads/{lead_id}").json()["note_count"] == 1
    assert owner.delete(f"/api/v1/leads/{lead_id}/notes/{note.json()['id']}").status_code == 204


def test_hard_delete_is_for_owners_and_admins(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    manager = make_client()
    invite_and_join(owner, manager, "sarah@skylinerealty.pk", "sales_manager", "Sarah Javed")
    visitor(make_client).post(f"{FORM}/inquiries", json=inquiry())
    lead_id = owner.get("/api/v1/leads").json()["items"][0]["id"]
    assert manager.delete(f"/api/v1/leads/{lead_id}").status_code == 403
    assert owner.delete(f"/api/v1/leads/{lead_id}").status_code == 204
    assert owner.get(f"/api/v1/leads/{lead_id}").status_code == 404


def test_leads_are_isolated_between_organizations(make_client: Callable[[], TestClient]) -> None:
    skyline = make_client()
    signup(skyline)
    brightline = make_client()
    signup(brightline, email="omar@brightline.pk", organization="Brightline Marketing")
    site = visitor(make_client)
    site.post(f"{FORM}/inquiries", json=inquiry())
    # The same person writes to Brightline: a separate lead there.
    site.post("/api/v1/public/forms/brightline-marketing/inquiries", json=inquiry())
    skyline_lead = skyline.get("/api/v1/leads").json()["items"][0]
    brightline_lead = brightline.get("/api/v1/leads").json()["items"][0]
    assert skyline_lead["id"] != brightline_lead["id"]

    assert skyline.get(f"/api/v1/leads/{brightline_lead['id']}").status_code == 404
    assert (
        skyline.patch(f"/api/v1/leads/{brightline_lead['id']}", json={"location": "x"}).status_code
        == 404
    )
    assert skyline.get(f"/api/v1/leads/{brightline_lead['id']}/inquiries").status_code == 404
    bulk = skyline.post(
        "/api/v1/leads/bulk", json={"lead_ids": [brightline_lead["id"]], "action": "archive"}
    )
    assert bulk.json() == {"updated": 0, "skipped": 1}
    assert brightline.get(f"/api/v1/leads/{brightline_lead['id']}").json()["archived_at"] is None
