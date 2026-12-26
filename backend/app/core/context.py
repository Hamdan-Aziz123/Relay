"""Who is making this request, for which organization.

Built by the dependencies in app/api/deps.py and passed to services, so a
service always knows the member's organization and permissions without
trusting anything in the request body.
"""

from dataclasses import dataclass

from app.core.permissions import Scope
from app.models import Organization, OrganizationMembership, User, UserSession


@dataclass
class AuthContext:
    session: UserSession
    user: User
    membership: OrganizationMembership | None


@dataclass
class MemberContext:
    session: UserSession
    user: User
    membership: OrganizationMembership
    organization: Organization
    role_key: str
    permissions: dict[str, Scope]

    def scope(self, permission: str) -> Scope | None:
        """'all', 'assigned', or None when the role lacks the permission."""
        return self.permissions.get(permission)
