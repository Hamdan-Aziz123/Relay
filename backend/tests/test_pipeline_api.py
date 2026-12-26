"""Pipeline board, stage moves and pipeline settings (Phase 4), against a real database."""

from collections.abc import Callable
from typing import Any

from fastapi.testclient import TestClient

from tests.helpers import invite_and_join, signup


def add_lead(client: TestClient, first_name: str, email: str, **extra: Any) -> dict[str, Any]:
    response = client.post(
        "/api/v1/leads",
        json={"first_name": first_name, "email": email, "budget": "2 crore", **extra},
    )
    assert response.status_code == 201, response.text
    return response.json()["lead"]  # type: ignore[no-any-return]


def board(client: TestClient, **params: Any) -> dict[str, Any]:
    response = client.get("/api/v1/pipeline", params=params)
    assert response.status_code == 200, response.text
    return response.json()  # type: ignore[no-any-return]


def stages(data: dict[str, Any]) -> dict[str, str]:
    return {c["stage"]["name"]: c["stage"]["id"] for c in data["columns"]}


def column(data: dict[str, Any], name: str) -> dict[str, Any]:
    return next(c for c in data["columns"] if c["stage"]["name"] == name)


def move(
    client: TestClient, lead: dict[str, Any], stage_id: str, version: int, **extra: Any
) -> Any:
    return client.patch(
        f"/api/v1/leads/{lead['id']}/stage",
        json={"stage_id": stage_id, "version": version, **extra},
    )


def test_board_columns_counts_and_totals(api: TestClient) -> None:
    signup(api)
    add_lead(api, "Ahmed", "ahmed@example.com")
    add_lead(api, "Sana", "sana@example.com", budget="45 lakh")
    data = board(api)
    assert [c["stage"]["name"] for c in data["columns"]] == [
        "New",
        "Qualified",
        "Contacted",
        "Proposal",
        "Won",
        "Lost",
    ]
    new = column(data, "New")
    assert new["count"] == 2
    assert new["total_value"] == 24_500_000
    assert [card["full_name"] for card in new["cards"]] == [
        "Sana",
        "Ahmed",
    ]  # latest activity first
    assert data["total_count"] == 2
    assert data["total_value"] == 24_500_000
    assert "Chose another agency" in data["lost_reasons"]


def test_valid_moves_are_logged_and_bump_the_version(api: TestClient) -> None:
    signup(api)
    lead = add_lead(api, "Ahmed", "ahmed@example.com")
    ids = stages(board(api))

    moved = move(api, lead, ids["Qualified"], 1)
    assert moved.status_code == 200, moved.text
    result = moved.json()
    assert result["from_stage"]["name"] == "New"
    assert result["to_stage"]["name"] == "Qualified"
    assert result["card"]["version"] == 2

    won = move(api, lead, ids["Won"], 2)
    assert won.status_code == 200
    timeline = [a["summary"] for a in api.get(f"/api/v1/leads/{lead['id']}/activities").json()]
    assert "Stage changed: New → Qualified" in timeline
    assert "Stage changed: Qualified → Won" in timeline
    assert column(board(api), "Won")["count"] == 1


def test_stale_version_is_refused(api: TestClient) -> None:
    signup(api)
    lead = add_lead(api, "Ahmed", "ahmed@example.com")
    ids = stages(board(api))
    assert move(api, lead, ids["Qualified"], 1).status_code == 200
    stale = move(api, lead, ids["Contacted"], 1)  # another tab still shows version 1
    assert stale.status_code == 409
    assert stale.json()["error"]["code"] == "VERSION_CONFLICT"


def test_lost_needs_reason_and_closed_leads_must_be_reopened(api: TestClient) -> None:
    signup(api)
    lead = add_lead(api, "Ahmed", "ahmed@example.com")
    ids = stages(board(api))

    no_reason = move(api, lead, ids["Lost"], 1)
    assert no_reason.status_code == 422
    assert no_reason.json()["error"]["code"] == "LOST_REASON_REQUIRED"

    lost = move(
        api,
        lead,
        ids["Lost"],
        1,
        lost_reason="Chose another agency",
        lost_details="Found a cheaper unit in Bahria Town.",
    )
    assert lost.status_code == 200
    detail = api.get(f"/api/v1/leads/{lead['id']}").json()
    assert detail["lost_reason"] == "Chose another agency"
    assert detail["lost_details"] == "Found a cheaper unit in Bahria Town."

    blocked = move(api, lead, ids["New"], 2)
    assert blocked.status_code == 409
    assert blocked.json()["error"]["code"] == "REOPEN_REQUIRED"
    assert "Reopen the deal first" in blocked.json()["error"]["message"]
    won_directly = move(api, lead, ids["Won"], 2)
    assert won_directly.status_code == 409

    reopened = api.post(f"/api/v1/leads/{lead['id']}/reopen", json={"version": 2})
    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["to_stage"]["name"] == "New"
    assert reopened.json()["previous_lost_reason"] == "Chose another agency"
    detail = api.get(f"/api/v1/leads/{lead['id']}").json()
    assert detail["lost_reason"] is None
    assert api.post(f"/api/v1/leads/{lead['id']}/reopen", json={"version": 3}).status_code == 409


def test_manual_order_within_a_column(api: TestClient) -> None:
    signup(api)
    first = add_lead(api, "First", "first@example.com")
    second = add_lead(api, "Second", "second@example.com")
    third = add_lead(api, "Third", "third@example.com")
    manual = board(api, sort="manual")
    assert [c["full_name"] for c in column(manual, "New")["cards"]] == ["Third", "Second", "First"]
    new_id = column(manual, "New")["stage"]["id"]

    # Drag "First" between "Third" and "Second".
    response = move(api, first, new_id, 1, after_id=third["id"], before_id=second["id"])
    assert response.status_code == 200
    reordered = board(api, sort="manual")
    assert [c["full_name"] for c in column(reordered, "New")["cards"]] == [
        "Third",
        "First",
        "Second",
    ]
    # Reordering inside a column is not a stage change: no timeline entry.
    timeline = [a["type"] for a in api.get(f"/api/v1/leads/{first['id']}/activities").json()]
    assert "stage_changed" not in timeline


def test_load_more(api: TestClient) -> None:
    signup(api)
    for i in range(23):
        add_lead(api, f"Lead {i:02d}", f"lead{i}@example.com")
    data = board(api)
    new = column(data, "New")
    assert new["count"] == 23
    assert len(new["cards"]) == 20
    assert new["next_offset"] == 20
    more = api.get(f"/api/v1/pipeline/columns/{new['stage']['id']}", params={"offset": 20}).json()
    assert len(more["cards"]) == 3
    assert more["next_offset"] is None


def test_agents_move_only_their_own_leads(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    agent = make_client()
    joined = invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal Qureshi")
    unassigned = add_lead(owner, "Ahmed", "ahmed@example.com")
    mine = add_lead(owner, "Sana", "sana@example.com", owner_membership_id=joined["membership_id"])
    ids = stages(board(owner))

    # An agent can't even see an unassigned lead, so it is "not found".
    assert move(agent, unassigned, ids["Qualified"], 1).status_code == 404
    assert move(agent, mine, ids["Qualified"], 1).status_code == 200
    agent_board = board(agent)
    assert agent_board["total_count"] == 1


def test_lead_page_uses_the_same_stage_rules(api: TestClient) -> None:
    signup(api)
    lead = add_lead(api, "Ahmed", "ahmed@example.com")
    ids = stages(board(api))
    response = api.patch(f"/api/v1/leads/{lead['id']}", json={"stage_id": ids["Lost"]})
    assert response.status_code == 422  # same Lost rule as the board
    assert response.json()["error"]["code"] == "LOST_REASON_REQUIRED"


def test_other_organizations_leads_are_not_found(make_client: Callable[[], TestClient]) -> None:
    skyline = make_client()
    signup(skyline)
    brightline = make_client()
    signup(brightline, email="omar@brightline.pk", organization="Brightline Marketing")
    theirs = add_lead(brightline, "Ahmed", "ahmed@example.com")
    my_stage = stages(board(skyline))["Qualified"]
    their_stage = stages(board(brightline))["Qualified"]
    assert move(skyline, theirs, my_stage, 1).status_code == 404
    assert move(skyline, theirs, their_stage, 1).status_code == 404
    assert skyline.get(f"/api/v1/pipeline/columns/{their_stage}").status_code == 404
    assert (
        skyline.post(f"/api/v1/leads/{theirs['id']}/reopen", json={"version": 1}).status_code == 404
    )


def test_stage_cannot_come_from_another_pipeline(api: TestClient) -> None:
    signup(api)
    lead = add_lead(api, "Ahmed", "ahmed@example.com")
    created = api.post("/api/v1/pipelines", json={"name": "Rentals"})
    assert created.status_code == 201
    other_stage = created.json()["stages"][1]["id"]
    response = move(api, lead, other_stage, 1)
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "STAGE_NOT_FOUND"


def test_pipeline_settings(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    rentals = owner.post("/api/v1/pipelines", json={"name": "Rentals"}).json()
    assert (
        owner.post(
            f"/api/v1/pipelines/{rentals['id']}/stages", json={"name": "Viewing", "color": "teal"}
        ).status_code
        == 204
    )
    duplicate = owner.post(f"/api/v1/pipelines/{rentals['id']}/stages", json={"name": "viewing"})
    assert duplicate.status_code == 409

    managed = {p["name"]: p for p in owner.get("/api/v1/pipelines/manage").json()}
    names = [s["name"] for s in managed["Rentals"]["stages"]]
    assert names == ["New", "Qualified", "Contacted", "Proposal", "Viewing", "Won", "Lost"]

    open_ids = [s["id"] for s in managed["Rentals"]["stages"] if s["kind"] == "open"]
    assert (
        owner.put(
            f"/api/v1/pipelines/{rentals['id']}/stage-order",
            json={"stage_ids": list(reversed(open_ids))},
        ).status_code
        == 204
    )
    reordered = next(
        p for p in owner.get("/api/v1/pipelines/manage").json() if p["name"] == "Rentals"
    )
    assert [s["name"] for s in reordered["stages"]][:2] == ["Viewing", "Proposal"]
    assert [s["name"] for s in reordered["stages"]][-2:] == ["Won", "Lost"]

    won_id = next(s["id"] for s in reordered["stages"] if s["kind"] == "won")
    assert owner.delete(f"/api/v1/pipeline-stages/{won_id}").status_code == 409
    viewing_id = next(s["id"] for s in reordered["stages"] if s["name"] == "Viewing")
    assert owner.delete(f"/api/v1/pipeline-stages/{viewing_id}").status_code == 204

    # A stage with leads can't be deleted.
    sales = managed["Sales Pipeline"]
    new_id = sales["stages"][0]["id"]
    add_lead(owner, "Ahmed", "ahmed@example.com")
    assert owner.delete(f"/api/v1/pipeline-stages/{new_id}").status_code == 409

    # The default pipeline can't be deleted; another one can become default.
    assert owner.delete(f"/api/v1/pipelines/{sales['id']}").status_code == 409
    assert (
        owner.patch(f"/api/v1/pipelines/{rentals['id']}", json={"is_default": True}).status_code
        == 204
    )
    assert board(owner)["pipeline"]["name"] == "Rentals"

    agent = make_client()
    invite_and_join(owner, agent, "bilal@skylinerealty.pk", "sales_agent", "Bilal Qureshi")
    assert agent.get("/api/v1/pipelines/manage").status_code == 403
    assert agent.post("/api/v1/pipelines", json={"name": "Mine"}).status_code == 403
