"""Opening and accepting an invitation link (/invite/<token> in the web app).

No sign-in is needed to *see* an invitation: the secret token in the link is
the proof. Accepting it either joins with your existing account (you must be
signed in as the invited email) or creates a new account.
"""

from typing import Annotated

from fastapi import APIRouter, Path, Response

from app.api.deps import (
    ClientDep,
    DbSession,
    OptionalAuth,
    SettingsDep,
    set_session_cookie,
)
from app.core.tenancy import use_organization
from app.schemas.auth import MeResponse
from app.schemas.team import AcceptInvitationRequest, InvitationPreview
from app.services import auth_service, team_service
from app.services.me_service import build_me

router = APIRouter(prefix="/invitations", tags=["invitations"])

Token = Annotated[str, Path(min_length=20, max_length=200)]


@router.get("/{token}", response_model=InvitationPreview)
def preview(token: Token, db: DbSession, auth: OptionalAuth) -> InvitationPreview:
    return team_service.preview_invitation(db, token, auth.user if auth else None)


@router.post("/{token}/accept", response_model=MeResponse)
def accept(
    token: Token,
    body: AcceptInvitationRequest,
    response: Response,
    db: DbSession,
    auth: OptionalAuth,
    client: ClientDep,
    settings: SettingsDep,
) -> MeResponse:
    new_session, new_token = team_service.accept_invitation(
        db,
        token=token,
        signed_in_user=auth.user if auth else None,
        current_session=auth.session if auth else None,
        full_name=body.full_name,
        password=body.password,
        client=client,
        settings=settings,
    )
    if new_session is not None and new_token is not None:
        if auth is not None:  # someone else was signed in on this browser: sign them out here
            auth_service.logout(db, auth.session)
        set_session_cookie(response, new_token, remember=False, settings=settings)
        session = new_session
    else:
        assert auth is not None  # noqa: S101 - accept_invitation guarantees this
        session = auth.session
    membership = auth_service.pick_membership(db, session.user, session.active_organization_id)
    if membership:
        use_organization(db, membership.organization_id)
    return build_me(db, session, membership)
