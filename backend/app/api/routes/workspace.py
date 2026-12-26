"""⌘K search and personal page settings (Phase 10)."""

from typing import Annotated

from fastapi import APIRouter, Query

from app.api.deps import CurrentMember, DbSession
from app.schemas.workspace import SearchResults, UiPrefs
from app.services import search_service

router = APIRouter(tags=["workspace"])


@router.get("/search", response_model=SearchResults, summary="Search for the ⌘K menu")
def search(
    member: CurrentMember, db: DbSession, q: Annotated[str, Query(max_length=100)] = ""
) -> SearchResults:
    return search_service.search(db, member, q)


@router.get("/me/ui-preferences", response_model=UiPrefs)
def get_ui_prefs(member: CurrentMember) -> UiPrefs:
    return UiPrefs.model_validate(member.membership.ui_prefs or {})


@router.put("/me/ui-preferences", response_model=UiPrefs)
def set_ui_prefs(body: UiPrefs, member: CurrentMember, db: DbSession) -> UiPrefs:
    membership = member.membership
    membership.ui_prefs = {**(membership.ui_prefs or {}), **body.model_dump()}
    db.commit()
    return UiPrefs.model_validate(membership.ui_prefs)
