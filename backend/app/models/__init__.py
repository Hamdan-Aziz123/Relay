"""SQLAlchemy table models.

Every model module is imported here so Alembic and the tests see all tables.
The tables themselves are created by the SQL migrations in migrations/versions;
these classes describe them to Python. docs/DATABASE.md explains each table.
"""

from app.models.ai import AIAgentConfig, AITask, LeadQualification
from app.models.audit import AuditLog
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
    Invitation,
    Organization,
    OrganizationMembership,
    PasswordResetToken,
    Role,
    User,
    UserSession,
)

__all__ = [
    "AIAgentConfig",
    "AITask",
    "Activity",
    "AuditLog",
    "Event",
    "Inquiry",
    "Invitation",
    "Lead",
    "LeadQualification",
    "Note",
    "Notification",
    "Organization",
    "OrganizationCounter",
    "OrganizationMembership",
    "PasswordResetToken",
    "Pipeline",
    "PipelineStage",
    "PublicForm",
    "Role",
    "User",
    "UserSession",
]
