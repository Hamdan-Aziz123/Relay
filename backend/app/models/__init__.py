"""SQLAlchemy table models.

Every model module is imported here so Alembic and the tests see all tables.
The tables themselves are created by the SQL migrations in migrations/versions;
these classes describe them to Python. docs/DATABASE.md explains each table.
"""

from app.models.ai import AIAgentConfig, AITask, LeadQualification
from app.models.audit import AuditLog
from app.models.calendar import CalendarSettings, Meeting, MeetingHistory, MeetingReminder
from app.models.crm import (
    Activity,
    Event,
    Inquiry,
    Lead,
    Note,
    Notification,
    OrganizationCounter,
    Pipeline,
    PipelineStage,
    PublicForm,
)
from app.models.identity import (
    EmailVerificationToken,
    Invitation,
    Organization,
    OrganizationMembership,
    PasswordResetToken,
    Role,
    User,
    UserSession,
)
from app.models.imports import LeadImport
from app.models.inbox import Approval, Conversation, EmailDraft, Message, OutboundEmail
from app.models.media import Media
from app.models.workflows import (
    AssignmentGroup,
    Workflow,
    WorkflowRun,
    WorkflowStepRun,
    WorkflowVersion,
)

__all__ = [
    "AIAgentConfig",
    "AITask",
    "Activity",
    "Approval",
    "AssignmentGroup",
    "AuditLog",
    "CalendarSettings",
    "Conversation",
    "EmailDraft",
    "EmailVerificationToken",
    "Event",
    "Inquiry",
    "Invitation",
    "Lead",
    "LeadImport",
    "LeadQualification",
    "Media",
    "Meeting",
    "MeetingHistory",
    "MeetingReminder",
    "Message",
    "Note",
    "Notification",
    "Organization",
    "OrganizationCounter",
    "OrganizationMembership",
    "OutboundEmail",
    "PasswordResetToken",
    "Pipeline",
    "PipelineStage",
    "PublicForm",
    "Role",
    "User",
    "UserSession",
    "Workflow",
    "WorkflowRun",
    "WorkflowStepRun",
    "WorkflowVersion",
]
