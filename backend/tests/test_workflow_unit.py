"""Workflow engine pieces that need no database: conditions, validation, templates."""

from datetime import UTC, datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from app.workflows import registry
from app.workflows.actions.crm import render
from app.workflows.conditions import ConditionConfig, Rule, evaluate
from app.workflows.engine import _schedule_slot
from app.workflows.templates import TEMPLATES
from app.workflows.triggers import ScheduleConfig
from app.workflows.validation import errors, validate

# ---------------------------------------------------------------- conditions


def cond(match: str, *rules: tuple[str, str, object]) -> ConditionConfig:
    return ConditionConfig(
        match=match, rules=[Rule(field=f, operator=o, value=v) for f, o, v in rules]
    )


FACTS = {
    "score": 72,
    "priority": "high",
    "budget": None,
    "location": "DHA Phase 5, Lahore",
    "intent": "buy",
    "has_email": True,
    "has_budget": False,
}


@pytest.mark.parametrize(
    ("config", "expected"),
    [
        (cond("all", ("score", "gte", 60)), "yes"),
        (cond("all", ("score", "gte", 80)), "no"),
        (cond("all", ("score", "gte", 60), ("budget", "gt", 1000)), "missing"),
        (cond("all", ("score", "gte", 80), ("budget", "gt", 1000)), "no"),
        (cond("any", ("score", "gte", 80), ("budget", "gt", 1000)), "missing"),
        (cond("any", ("score", "gte", 60), ("budget", "gt", 1000)), "yes"),
        (cond("all", ("priority", "in", ["high", "medium"])), "yes"),
        (cond("all", ("priority", "not_in", ["high"])), "no"),
        (cond("all", ("location", "contains", "lahore")), "yes"),
        (cond("all", ("location", "not_contains", "karachi")), "yes"),
        (cond("all", ("intent", "eq", "rent")), "no"),
        (cond("all", ("has_email", "is_true", None)), "yes"),
        (cond("all", ("has_budget", "is_true", None)), "no"),  # boolean facts are never missing
    ],
)
def test_condition_table(config: ConditionConfig, expected: str) -> None:
    outcome, detail = evaluate(config, FACTS)
    assert outcome == expected
    assert len(detail) == len(config.rules)


def test_rules_are_checked_when_saved() -> None:
    with pytest.raises(ValueError, match="can't be used"):
        Rule(field="score", operator="contains", value="1")
    with pytest.raises(ValueError, match="number"):
        Rule(field="score", operator="gte", value="lots")
    with pytest.raises(ValueError, match="Unknown field"):
        Rule(field="password", operator="eq", value="x")
    with pytest.raises(ValueError):
        ConditionConfig(match="all", rules=[])
    assert Rule(field="score", operator="gte", value="60").value == 60.0


# ---------------------------------------------------------------- validation


def graph(nodes: list[tuple[str, str, dict]], edges: list[tuple[str, str, str]]) -> dict:
    return {
        "nodes": [
            {"id": i, "type": t, "config": c, "position": {"x": 0, "y": 0}} for i, t, c in nodes
        ],
        "edges": [{"id": f"{s}{h}{t}", "source": s, "target": t, "handle": h} for s, t, h in edges],
    }


NOTE = {"body": "hello"}


def messages(definition: dict) -> list[str]:
    return [i.message for i in errors(validate(definition))]


@pytest.mark.parametrize("key", list(TEMPLATES))
def test_every_template_is_valid(key: str) -> None:
    assert messages(TEMPLATES[key]["definition"]) == []


def test_needs_exactly_one_trigger() -> None:
    assert any("Add a trigger" in m for m in messages(graph([("a", "action.add_note", NOTE)], [])))
    two = graph(
        [("t1", "trigger.lead_created", {}), ("t2", "trigger.message_received", {})],
        [],
    )
    assert any("Only one trigger" in m for m in messages(two))


def test_loops_unreachable_and_bad_edges() -> None:
    loop = graph(
        [
            ("t", "trigger.lead_created", {}),
            ("a", "action.add_note", NOTE),
            ("b", "action.add_note", NOTE),
        ],
        [("t", "a", "out"), ("a", "b", "out"), ("b", "a", "out")],
    )
    assert any("loop" in m for m in messages(loop))
    lonely = graph(
        [
            ("t", "trigger.lead_created", {}),
            ("a", "action.add_note", NOTE),
            ("x", "action.add_note", NOTE),
        ],
        [("t", "a", "out")],
    )
    assert messages(lonely) == ["This step isn't connected to the trigger."]
    into_trigger = graph(
        [("t", "trigger.lead_created", {}), ("a", "action.add_note", NOTE)],
        [("t", "a", "out"), ("a", "t", "out")],
    )
    assert any("into the trigger" in m for m in messages(into_trigger))
    wrong_handle = graph(
        [("t", "trigger.lead_created", {}), ("a", "action.add_note", NOTE)],
        [("t", "a", "yes")],
    )
    assert any("isn't an output" in m for m in messages(wrong_handle))


def test_invalid_settings_are_reported_per_node() -> None:
    bad = graph(
        [("t", "trigger.lead_created", {}), ("a", "action.add_note", {"body": ""})],
        [("t", "a", "out")],
    )
    issues = errors(validate(bad))
    assert issues[0].node_id == "a"
    assert "Add note" in issues[0].message


def test_email_needs_draft_and_approval_first() -> None:
    no_approval = graph(
        [
            ("t", "trigger.lead_created", {}),
            ("d", "ai.create_draft", {}),
            ("s", "action.send_email", {}),
        ],
        [("t", "d", "out"), ("d", "s", "out")],
    )
    assert any("Human approval" in m for m in messages(no_approval))
    no_draft = graph(
        [
            ("t", "trigger.lead_created", {}),
            ("p", "flow.approval", {}),
            ("s", "action.send_email", {}),
        ],
        [("t", "p", "out"), ("p", "s", "approved")],
    )
    assert any("Write reply draft" in m for m in messages(no_draft))
    side_path = graph(
        [
            ("t", "trigger.lead_created", {}),
            ("d", "ai.create_draft", {}),
            ("p", "flow.approval", {}),
            ("s", "action.send_email", {}),
        ],
        [("t", "d", "out"), ("d", "p", "out"), ("p", "s", "approved"), ("d", "s", "out")],
    )
    assert any("Human approval" in m for m in messages(side_path))


def test_unconnected_branch_is_only_a_warning() -> None:
    definition = graph(
        [
            ("t", "trigger.lead_created", {}),
            (
                "c",
                "condition.check",
                {"rules": [{"field": "score", "operator": "gte", "value": 60}]},
            ),
            ("a", "action.add_note", NOTE),
        ],
        [("t", "c", "out"), ("c", "a", "yes")],
    )
    issues = validate(definition)
    assert errors(issues) == []
    assert [i.severity for i in issues] == ["warning"]


def test_catalogue_hides_dev_nodes_in_production() -> None:
    dev = {t["key"] for t in registry.catalogue(include_dev=True)}
    prod = {t["key"] for t in registry.catalogue(include_dev=False)}
    assert "dev.demo_fail" in dev
    assert "dev.demo_fail" not in prod
    assert {"trigger.lead_created", "condition.check", "flow.approval", "action.send_email"} <= prod


# ---------------------------------------------------------------- small helpers


def test_placeholders_use_a_fixed_list() -> None:
    lead = SimpleNamespace(
        full_name="Ahmed Khan",
        first_name="Ahmed",
        email=None,
        phone=None,
        score=72,
        priority="high",
        location="Lahore",
        budget_text=None,
        budget_amount=None,
        source="website_form",
        stage=None,
        owner=None,
    )
    assert (
        render("{{lead.name}} ({{ lead.score }}) {{lead.priority}}", lead) == "Ahmed Khan (72) High"
    )
    assert render("{{lead.password}} {{ 1+1 }}", lead) == "{{lead.password}} {{ 1+1 }}"


def test_schedule_slots_use_the_organization_time_zone() -> None:
    karachi = ZoneInfo("Asia/Karachi")
    daily = ScheduleConfig(frequency="daily", time="09:00")
    # 10:30 in Karachi (05:30 UTC) → today's 09:00 slot (04:00 UTC)
    assert _schedule_slot(daily, karachi, datetime(2027, 1, 4, 5, 30, tzinfo=UTC)) == datetime(
        2027, 1, 4, 4, 0, tzinfo=UTC
    )
    # 08:30 in Karachi → still yesterday's slot
    assert _schedule_slot(daily, karachi, datetime(2027, 1, 4, 3, 30, tzinfo=UTC)) == datetime(
        2027, 1, 3, 4, 0, tzinfo=UTC
    )
    hourly = ScheduleConfig(frequency="hourly")
    assert _schedule_slot(hourly, karachi, datetime(2027, 1, 4, 5, 42, tzinfo=UTC)) == datetime(
        2027, 1, 4, 5, 0, tzinfo=UTC
    )
    with pytest.raises(ValueError):
        ScheduleConfig(time="9am")
