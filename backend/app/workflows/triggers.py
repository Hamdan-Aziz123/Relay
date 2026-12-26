"""Triggers: what starts a workflow.

Event triggers listen to the outbox events Relay already writes (Part 6.8 of the
plan). The scheduled trigger runs hourly or daily and starts one run per lead
that matches its filter. Every run is about one lead.
"""

import re
from typing import Any, Literal

from pydantic import field_validator

from app.models import Lead
from app.workflows.conditions import PRIORITIES, SOURCES
from app.workflows.registry import FieldSpec, NodeConfig, NodeType, register

ANY = (("any", "Any"),)
MEETING_TYPES = (
    ("site_visit", "Site visit"),
    ("call", "Call"),
    ("proposal", "Proposal meeting"),
    ("internal", "Internal"),
)


class LeadCreatedConfig(NodeConfig):
    source: str = "any"

    @field_validator("source")
    @classmethod
    def known(cls, value: str) -> str:
        if value != "any" and value not in dict(SOURCES):
            raise ValueError("Unknown source")
        return value


class InquiryConfig(NodeConfig):
    only_returning: bool = False


class EmptyConfig(NodeConfig):
    pass


class MeetingConfig(NodeConfig):
    meeting_type: Literal["any", "site_visit", "call", "proposal", "internal"] = "any"


class StageChangedConfig(NodeConfig):
    to_stage_id: str | None = None  # None = any stage


class PriorityChangedConfig(NodeConfig):
    to: Literal["any", "low", "medium", "high"] = "any"


TIME_RE = re.compile(r"^([01]\d|2[0-3]):([0-5]\d)$")


class ScheduleConfig(NodeConfig):
    frequency: Literal["hourly", "daily"] = "daily"
    time: str = "09:00"
    stage_kind: Literal["open", "any"] = "open"
    min_days_since_contact: int = 3

    @field_validator("time")
    @classmethod
    def valid_time(cls, value: str) -> str:
        if not TIME_RE.match(value):
            raise ValueError("Use a time like 09:00")
        return value

    @field_validator("min_days_since_contact")
    @classmethod
    def days(cls, value: int) -> int:
        if not 0 <= value <= 90:
            raise ValueError("Between 0 and 90 days")
        return value


def _lead_created(config: LeadCreatedConfig, payload: dict[str, Any], lead: Lead) -> bool:
    return config.source == "any" or lead.source == config.source


def _inquiry(config: InquiryConfig, payload: dict[str, Any], lead: Lead) -> bool:
    return not config.only_returning or payload.get("matched_by") not in (None, "none")


def _always(config: NodeConfig, payload: dict[str, Any], lead: Lead) -> bool:
    return True


def _meeting(config: MeetingConfig, payload: dict[str, Any], lead: Lead) -> bool:
    return config.meeting_type == "any" or payload.get("type") == config.meeting_type


def _stage(config: StageChangedConfig, payload: dict[str, Any], lead: Lead) -> bool:
    return not config.to_stage_id or payload.get("to_stage_id") == config.to_stage_id


def _priority(config: PriorityChangedConfig, payload: dict[str, Any], lead: Lead) -> bool:
    return config.to == "any" or payload.get("to") == config.to


def _trigger(
    key: str,
    label: str,
    description: str,
    model: type[NodeConfig],
    events: tuple[str, ...],
    matcher: Any,
    fields: tuple[FieldSpec, ...] = (),
) -> None:
    register(
        NodeType(
            key=key,
            kind="trigger",
            label=label,
            description=description,
            group="Triggers",
            config_model=model,
            fields=fields,
            handler=matcher,
            event_types=events,
        )
    )


_trigger(
    "trigger.lead_created",
    "New lead created",
    "A new lead arrives from the form, email or is added by hand.",
    LeadCreatedConfig,
    ("lead.created",),
    _lead_created,
    (FieldSpec("source", "Only from source", "select", options=ANY + SOURCES),),
)
_trigger(
    "trigger.inquiry_received",
    "New inquiry received",
    "Any inquiry, including a returning customer writing again.",
    InquiryConfig,
    ("inquiry.received",),
    _inquiry,
    (FieldSpec("only_returning", "Only returning customers", "boolean"),),
)
_trigger(
    "trigger.message_received",
    "Customer email received",
    "A customer replies by email (Inbox).",
    EmptyConfig,
    ("message.received",),
    _always,
)
_trigger(
    "trigger.meeting_scheduled",
    "Meeting scheduled",
    "A site visit, call or meeting is booked for the lead.",
    MeetingConfig,
    ("meeting.scheduled",),
    _meeting,
    (FieldSpec("meeting_type", "Meeting type", "select", options=ANY + MEETING_TYPES),),
)
_trigger(
    "trigger.stage_changed",
    "Lead stage changed",
    "The lead moves to another pipeline stage.",
    StageChangedConfig,
    ("lead.stage_changed",),
    _stage,
    (FieldSpec("to_stage_id", "Moved to stage", "stage", help="Leave empty for any stage"),),
)
_trigger(
    "trigger.priority_changed",
    "Lead priority changed",
    "Priority is changed by a person or by the AI.",
    PriorityChangedConfig,
    ("lead.priority_changed",),
    _priority,
    (FieldSpec("to", "New priority", "select", options=ANY + PRIORITIES),),
)
_trigger(
    "trigger.schedule",
    "On a schedule",
    "Every hour or every day; one run per matching lead (max 200).",
    ScheduleConfig,
    (),
    None,
    (
        FieldSpec(
            "frequency",
            "Repeat",
            "select",
            options=(("hourly", "Every hour"), ("daily", "Every day")),
        ),
        FieldSpec("time", "At (organization time)", "time", show_if=("frequency", "daily")),
        FieldSpec(
            "stage_kind",
            "Leads in",
            "select",
            options=(("open", "Open stages"), ("any", "Any stage")),
        ),
        FieldSpec(
            "min_days_since_contact",
            "Not contacted for at least (days)",
            "number",
            min=0,
            max=90,
        ),
    ),
)

EVENT_TRIGGERS: dict[str, str] = {
    event: key
    for key, events in (
        ("trigger.lead_created", ("lead.created",)),
        ("trigger.inquiry_received", ("inquiry.received",)),
        ("trigger.message_received", ("message.received",)),
        ("trigger.meeting_scheduled", ("meeting.scheduled",)),
        ("trigger.stage_changed", ("lead.stage_changed",)),
        ("trigger.priority_changed", ("lead.priority_changed",)),
    )
    for event in events
}
