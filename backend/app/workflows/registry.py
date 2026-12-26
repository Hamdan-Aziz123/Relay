"""Every node type in one place.

Each node type has: a key ("action.assign_lead"), a group for the builder's
library, a Pydantic model that validates its settings, a list of form fields
(the builder draws its settings panel from these), its output handles, and the
function that runs it. `GET /workflows/node-types` returns this catalogue, so
the builder and the engine can never disagree about what a node is.
"""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, ValidationError

Kind = Literal["trigger", "condition", "ai", "action", "approval", "flow"]
FieldType = Literal[
    "text", "textarea", "number", "select", "boolean", "member", "group", "stage", "rules", "time"
]


class NodeConfig(BaseModel):
    """Base for every node's settings: unknown keys are refused."""

    model_config = ConfigDict(extra="forbid")


@dataclass(frozen=True)
class FieldSpec:
    key: str
    label: str
    type: FieldType
    required: bool = False
    help: str | None = None
    options: tuple[tuple[str, str], ...] = ()
    min: float | None = None
    max: float | None = None
    show_if: tuple[str, str] | None = None  # (other key, value)

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "label": self.label,
            "type": self.type,
            "required": self.required,
            "help": self.help,
            "options": [{"value": v, "label": label} for v, label in self.options],
            "min": self.min,
            "max": self.max,
            "show_if": {"key": self.show_if[0], "value": self.show_if[1]} if self.show_if else None,
        }


Handler = Callable[..., Any]


@dataclass
class NodeType:
    key: str
    kind: Kind
    label: str
    description: str
    group: str
    config_model: type[NodeConfig]
    fields: tuple[FieldSpec, ...] = ()
    handles: tuple[str, ...] = ("out",)
    handler: Handler | None = None
    event_types: tuple[str, ...] = ()  # triggers only
    dev_only: bool = False
    extra: dict[str, Any] = field(default_factory=dict)

    def validate_config(
        self, config: dict[str, Any] | None
    ) -> tuple[NodeConfig | None, str | None]:
        try:
            return self.config_model.model_validate(config or {}), None
        except ValidationError as exc:
            first = exc.errors()[0]
            where = ".".join(str(p) for p in first.get("loc", ()) if p != "__root__")
            message = str(first.get("msg", "Invalid settings")).removeprefix("Value error, ")
            return None, f"{where}: {message}" if where else message

    def default_config(self) -> dict[str, Any]:
        try:
            return self.config_model().model_dump(mode="json")
        except ValidationError:
            return {}

    def as_dict(self) -> dict[str, Any]:
        return {
            "key": self.key,
            "kind": self.kind,
            "label": self.label,
            "description": self.description,
            "group": self.group,
            "handles": list(self.handles),
            "fields": [f.as_dict() for f in self.fields],
            "default_config": self.default_config(),
            "dev_only": self.dev_only,
            "extra": self.extra,
        }


NODE_TYPES: dict[str, NodeType] = {}

GROUP_ORDER = ("Triggers", "Conditions", "AI", "Actions", "Flow", "Developer")


def register(node_type: NodeType) -> NodeType:
    if node_type.key in NODE_TYPES:
        raise ValueError(f"Node type {node_type.key} registered twice")
    NODE_TYPES[node_type.key] = node_type
    return node_type


def handler_for(key: str) -> Callable[[Handler], Handler]:
    """Decorator that attaches the run function to an already registered node type."""

    def wrap(fn: Handler) -> Handler:
        NODE_TYPES[key].handler = fn
        return fn

    return wrap


def get(key: str) -> NodeType | None:
    load_all()
    return NODE_TYPES.get(key)


_loaded = False


def load_all() -> None:
    """Import the modules that register node types (once)."""
    global _loaded
    if _loaded:
        return
    _loaded = True
    from app.workflows import conditions, triggers  # noqa: F401
    from app.workflows.actions import ai, crm, flow  # noqa: F401


def catalogue(include_dev: bool) -> list[dict[str, Any]]:
    load_all()
    types = [t for t in NODE_TYPES.values() if include_dev or not t.dev_only]
    order = {g: i for i, g in enumerate(GROUP_ORDER)}
    return [t.as_dict() for t in sorted(types, key=lambda t: order.get(t.group, 99))]
