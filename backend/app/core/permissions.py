"""Who may do what: the single source of truth for permissions.

Relay uses role-based access control (RBAC). Each member of an organization has
one role; each role grants a set of permissions. Some permissions have a scope:

- "all"      → for every record in the organization
- "assigned" → only for leads (and their conversations, meetings...) assigned
               to this member

Routes never check role names. They ask for a permission (`require("leads.edit")`)
and services read the scope. Custom roles (Phase 9) store their own map in
`roles.permissions`; `permissions_for_role` reads either source, so every check
stays the same.

The table below matches docs (implementation plan, Part 6.3) and the
"Roles & permissions" board.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Literal

if TYPE_CHECKING:
    from app.models import Role

Scope = Literal["all", "assigned"]

OWNER = "owner"
ADMIN = "admin"
SALES_MANAGER = "sales_manager"
SALES_AGENT = "sales_agent"
SYSTEM_ROLE_KEYS: tuple[str, ...] = (OWNER, ADMIN, SALES_MANAGER, SALES_AGENT)

PERMISSIONS: dict[str, str] = {
    "leads.view": "View leads",
    "leads.create": "Create leads",
    "leads.edit": "Edit leads",
    "leads.archive": "Archive leads",
    "leads.delete": "Permanently delete leads",
    "leads.assign": "Assign leads",
    "leads.import": "Import leads from CSV",
    "pipeline.move_stage": "Move pipeline stage",
    "conversations.view": "View conversations",
    "drafts.generate": "Draft replies with AI",
    "drafts.approve": "Approve and send emails",
    "meetings.manage": "Manage meetings",
    "workflows.manage": "Manage workflows",
    "workflows.view_runs": "View workflow runs",
    "workflows.retry": "Retry or cancel workflow runs",
    "ai_agent.configure": "Configure AI Agent",
    "dashboard.view": "View dashboard",
    "team.manage": "Manage team and invitations",
    "roles.manage": "Manage roles",
    "integrations.manage": "Manage integrations",
    "org.settings": "Edit organization settings",
    "org.delete": "Billing and delete organization",
    "audit.view": "View audit log",
}

_ALL = "all"
_ASSIGNED = "assigned"

_MANAGER: dict[str, Scope] = {
    "leads.view": _ALL,
    "leads.create": _ALL,
    "leads.edit": _ALL,
    "leads.archive": _ALL,
    "leads.assign": _ALL,
    "leads.import": _ALL,
    "pipeline.move_stage": _ALL,
    "conversations.view": _ALL,
    "drafts.generate": _ALL,
    "drafts.approve": _ALL,
    "meetings.manage": _ALL,
    "workflows.view_runs": _ALL,
    "workflows.retry": _ALL,
    "dashboard.view": _ALL,
}

_ADMIN: dict[str, Scope] = {
    **_MANAGER,
    "leads.delete": _ALL,
    "workflows.manage": _ALL,
    "ai_agent.configure": _ALL,
    "team.manage": _ALL,
    "roles.manage": _ALL,
    "integrations.manage": _ALL,
    "org.settings": _ALL,
    "audit.view": _ALL,
}

ROLE_PERMISSIONS: dict[str, dict[str, Scope]] = {
    OWNER: {**_ADMIN, "org.delete": _ALL},
    ADMIN: _ADMIN,
    SALES_MANAGER: _MANAGER,
    SALES_AGENT: {
        "leads.view": _ASSIGNED,
        "leads.create": _ALL,
        "leads.edit": _ASSIGNED,
        "pipeline.move_stage": _ASSIGNED,
        "conversations.view": _ASSIGNED,
        "drafts.generate": _ASSIGNED,
        "meetings.manage": _ASSIGNED,
        "dashboard.view": _ASSIGNED,
    },
}

SYSTEM_ROLE_NAMES: dict[str, str] = {
    OWNER: "Owner",
    ADMIN: "Admin",
    SALES_MANAGER: "Sales Manager",
    SALES_AGENT: "Sales Agent",
}

SYSTEM_ROLE_DESCRIPTIONS: dict[str, str] = {
    OWNER: "Full access, including billing and deleting the organization.",
    ADMIN: "Settings, team, integrations and all data",
    SALES_MANAGER: "Assign leads, approve emails, see whole pipeline",
    SALES_AGENT: "Work on assigned leads and draft replies",
}

# Roles that can be given through an invitation or a role change. Owner is
# never handed out this way (ownership transfer is a separate, later feature).
ASSIGNABLE_ROLE_KEYS: tuple[str, ...] = (ADMIN, SALES_MANAGER, SALES_AGENT)


def permissions_for(role_key: str) -> dict[str, Scope]:
    return dict(ROLE_PERMISSIONS.get(role_key, {}))


# Permissions that only the Owner may ever hold (never in a custom role).
OWNER_ONLY: frozenset[str] = frozenset({"org.delete"})
# Permissions that make sense "for assigned leads only"; the rest are all-or-nothing.
SCOPABLE: frozenset[str] = frozenset(
    {
        "leads.view",
        "leads.edit",
        "leads.archive",
        "pipeline.move_stage",
        "conversations.view",
        "drafts.generate",
        "drafts.approve",
        "meetings.manage",
        "dashboard.view",
    }
)


def clean_permissions(raw: dict[str, Any] | None) -> dict[str, Scope]:
    """Keep only known permissions with a valid scope; never Owner-only ones."""
    out: dict[str, Scope] = {}
    for key, value in (raw or {}).items():
        if key not in PERMISSIONS or key in OWNER_ONLY:
            continue
        if value == _ALL or (value == _ASSIGNED and key in SCOPABLE):
            out[key] = value
    return out


def permissions_for_role(role: "Role") -> dict[str, Scope]:
    """System roles: the table above. Custom roles: what the organization saved."""
    if role.organization_id is None:
        return permissions_for(role.key)
    return clean_permissions(role.permissions)


@dataclass(frozen=True)
class MatrixRow:
    permission: str
    label: str


@dataclass(frozen=True)
class MatrixGroup:
    title: str
    rows: tuple[MatrixRow, ...]


# How the Roles page groups permissions (same groups as the board).
MATRIX: tuple[MatrixGroup, ...] = (
    MatrixGroup(
        "Leads & CRM",
        (
            MatrixRow("leads.view", "View leads"),
            MatrixRow("leads.create", "Create leads"),
            MatrixRow("leads.edit", "Edit leads"),
            MatrixRow("leads.archive", "Delete / archive leads"),
            MatrixRow("leads.assign", "Assign leads"),
            MatrixRow("pipeline.move_stage", "Move pipeline stage"),
        ),
    ),
    MatrixGroup(
        "Communication",
        (
            MatrixRow("conversations.view", "View all conversations"),
            MatrixRow("drafts.generate", "Draft replies with AI"),
            MatrixRow("drafts.approve", "Approve emails"),
            MatrixRow("meetings.manage", "Manage meetings"),
        ),
    ),
    MatrixGroup(
        "Automation & AI",
        (
            MatrixRow("workflows.manage", "Manage workflows"),
            MatrixRow("workflows.view_runs", "View workflow runs"),
            MatrixRow("ai_agent.configure", "Configure AI Agent"),
        ),
    ),
    MatrixGroup(
        "Administration",
        (
            MatrixRow("team.manage", "Manage team"),
            MatrixRow("roles.manage", "Manage roles"),
            MatrixRow("integrations.manage", "Manage integrations"),
            MatrixRow("org.settings", "Edit organization settings"),
            MatrixRow("org.delete", "Billing & delete organization"),
            MatrixRow("audit.view", "View audit log"),
        ),
    ),
)
