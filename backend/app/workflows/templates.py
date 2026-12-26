"""Ready-made workflows. Picking one copies it into a new draft workflow."""

from copy import deepcopy
from typing import Any


def _n(
    node_id: str,
    node_type: str,
    x: int,
    y: int,
    config: dict[str, Any] | None = None,
    label: str | None = None,
) -> dict[str, Any]:
    node: dict[str, Any] = {
        "id": node_id,
        "type": node_type,
        "position": {"x": x, "y": y},
        "config": config or {},
    }
    if label:
        node["label"] = label
    return node


def _e(source: str, target: str, handle: str = "out") -> dict[str, Any]:
    return {
        "id": f"e-{source}-{handle}-{target}",
        "source": source,
        "target": target,
        "handle": handle,
    }


TEMPLATES: dict[str, dict[str, Any]] = {
    "qualify_and_draft": {
        "name": "New lead: qualify & draft reply",
        "description": "AI qualifies every new lead. Good leads get an AI reply draft that a "
        "manager approves before it is sent; weak or unclear leads go to the owner for review.",
        "definition": {
            "nodes": [
                _n("n1", "trigger.lead_created", 40, 200),
                _n("n2", "ai.qualify_lead", 320, 200),
                _n(
                    "n3",
                    "condition.check",
                    600,
                    200,
                    {"match": "all", "rules": [{"field": "score", "operator": "gte", "value": 60}]},
                    "Score ≥ 60?",
                ),
                _n("n4", "ai.create_draft", 900, 60),
                _n(
                    "n5",
                    "flow.approval",
                    1180,
                    60,
                    {
                        "approver_role": "sales_manager",
                        "timeout_hours": 24,
                        "on_timeout": "escalate",
                    },
                ),
                _n("n6", "action.send_email", 1460, 60),
                _n(
                    "n7",
                    "action.notify",
                    900,
                    240,
                    {
                        "recipient": "owner",
                        "title": "Low score lead: {{lead.name}} ({{lead.score}})",
                    },
                ),
                _n(
                    "n8",
                    "action.add_note",
                    900,
                    400,
                    {"body": "Needs manual review: the AI couldn't score {{lead.name}}."},
                ),
            ],
            "edges": [
                _e("n1", "n2"),
                _e("n2", "n3"),
                _e("n3", "n4", "yes"),
                _e("n4", "n5"),
                _e("n5", "n6", "approved"),
                _e("n3", "n7", "no"),
                _e("n3", "n8", "missing"),
            ],
        },
    },
    "returning_customer": {
        "name": "Returning customer alert",
        "description": "When an existing lead sends a new inquiry, tell the owner and add a note "
        "(Relay already merges duplicates; this makes sure nobody misses it).",
        "definition": {
            "nodes": [
                _n("n1", "trigger.inquiry_received", 40, 160, {"only_returning": True}),
                _n(
                    "n2",
                    "action.notify",
                    320,
                    100,
                    {"recipient": "owner", "title": "{{lead.name}} wrote again"},
                ),
                _n(
                    "n3",
                    "action.add_note",
                    320,
                    260,
                    {"body": "Returning customer sent a new inquiry."},
                ),
            ],
            "edges": [_e("n1", "n2"), _e("n1", "n3")],
        },
    },
    "daily_follow_up": {
        "name": "Daily follow-up nudge",
        "description": "Every morning at 09:00, remind owners about open leads nobody contacted "
        "for 3 days.",
        "definition": {
            "nodes": [
                _n(
                    "n1",
                    "trigger.schedule",
                    40,
                    160,
                    {
                        "frequency": "daily",
                        "time": "09:00",
                        "stage_kind": "open",
                        "min_days_since_contact": 3,
                    },
                ),
                _n(
                    "n2",
                    "action.notify",
                    320,
                    160,
                    {"recipient": "owner", "title": "Follow up with {{lead.name}} today"},
                ),
            ],
            "edges": [_e("n1", "n2")],
        },
    },
    "sentiment_escalation": {
        "name": "Unhappy customer escalation",
        "description": "When a customer emails, the AI reads the mood. Negative replies make the "
        "lead high priority and alert the managers.",
        "definition": {
            "nodes": [
                _n("n1", "trigger.message_received", 40, 160),
                _n("n2", "ai.analyze_sentiment", 320, 160),
                _n(
                    "n3",
                    "condition.check",
                    600,
                    160,
                    {
                        "match": "all",
                        "rules": [{"field": "sentiment", "operator": "eq", "value": "negative"}],
                    },
                    "Negative?",
                ),
                _n("n4", "action.set_priority", 900, 80, {"priority": "high"}),
                _n(
                    "n5",
                    "action.notify",
                    1180,
                    80,
                    {"recipient": "managers", "title": "Unhappy customer: {{lead.name}}"},
                ),
            ],
            "edges": [_e("n1", "n2"), _e("n2", "n3"), _e("n3", "n4", "yes"), _e("n4", "n5")],
        },
    },
    "demo_always_fails": {
        "name": "Demo: always fails",
        "description": "Practice retries: the step fails 3 times (30 s, 2 min apart), then the run "
        "shows Failed and you can retry it. Development only.",
        "dev_only": True,
        "definition": {
            "nodes": [
                _n("n1", "trigger.lead_created", 40, 160, {"source": "manual"}),
                _n("n2", "dev.demo_fail", 320, 160, {"mode": "always"}),
                _n("n3", "action.add_note", 600, 160, {"body": "Demo workflow finished."}),
            ],
            "edges": [_e("n1", "n2"), _e("n2", "n3")],
        },
    },
}


def get_template(key: str) -> dict[str, Any] | None:
    template = TEMPLATES.get(key)
    return deepcopy(template) if template else None


def listing(include_dev: bool) -> list[dict[str, Any]]:
    from app.workflows import registry

    out = []
    for key, template in TEMPLATES.items():
        if template.get("dev_only") and not include_dev:
            continue
        nodes = template["definition"]["nodes"]
        trigger = registry.get(nodes[0]["type"])
        out.append(
            {
                "key": key,
                "name": template["name"],
                "description": template["description"],
                "trigger": trigger.label if trigger else nodes[0]["type"],
                "steps": len(nodes),
                "node_types": [n["type"] for n in nodes],
            }
        )
    return out
