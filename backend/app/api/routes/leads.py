"""Leads (Leads and Lead details boards). Every route checks a permission, and
services limit Sales Agents to their assigned leads."""

import uuid
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query, Response, status
from fastapi.responses import StreamingResponse

from app.api.deps import ClientDep, CurrentMember, DbSession, MemberContext, require
from app.core.errors import AppError
from app.schemas.leads import (
    ActivityOut,
    BulkAction,
    BulkResult,
    CreateLeadResponse,
    DuplicateCheckResponse,
    InquiryOut,
    LeadCounts,
    LeadCreate,
    LeadDetail,
    LeadFilters,
    LeadListResponse,
    LeadUpdate,
    NoteOut,
    NoteWrite,
    PipelineOut,
    Priority,
    Source,
    View,
)
from app.services import lead_service, next_action_service

router = APIRouter(tags=["leads"])

Viewer = Annotated[MemberContext, Depends(require("leads.view"))]
Creator = Annotated[MemberContext, Depends(require("leads.create"))]


def lead_filters(
    view: View = "all",
    q: Annotated[str | None, Query(max_length=100)] = None,
    stage: Annotated[list[uuid.UUID] | None, Query()] = None,
    priority: Annotated[list[Priority] | None, Query()] = None,
    source: Annotated[list[Source] | None, Query()] = None,
    owner: Annotated[list[str] | None, Query(description="Membership ids, or 'unassigned'")] = None,
    created_from: date | None = None,
    created_to: date | None = None,
) -> LeadFilters:
    return LeadFilters(
        view=view,
        q=q,
        stage=stage or [],
        priority=priority or [],
        source=source or [],
        owner=owner or [],
        created_from=created_from,
        created_to=created_to,
    )


Filters = Annotated[LeadFilters, Depends(lead_filters)]


@router.get("/pipelines", response_model=list[PipelineOut])
def list_pipelines(member: CurrentMember, db: DbSession) -> list[PipelineOut]:
    return lead_service.pipelines(db, member)


PAGE_SIZES = (10, 25, 50, 100)


@router.get("/leads", response_model=LeadListResponse)
def list_leads(
    member: Viewer,
    db: DbSession,
    filters: Filters,
    sort: Literal["created_at", "last_activity_at", "full_name", "score"] = "created_at",
    order: Literal["asc", "desc"] = "desc",
    page: Annotated[int, Query(ge=1, le=10_000)] = 1,
    # Query strings arrive as text ("25"). A Literal[10, 25, ...] of ints would
    # refuse "25", so take an int and check the allowed sizes ourselves.
    page_size: Annotated[int, Query()] = 10,
) -> LeadListResponse:
    if page_size not in PAGE_SIZES:
        raise AppError(
            "VALIDATION_ERROR",
            "Some fields are invalid.",
            422,
            fields={"page_size": "Choose 10, 25, 50 or 100."},
        )
    leads, total = lead_service.list_leads(
        db, member, filters, sort=sort, order=order, page=page, page_size=page_size
    )
    actions = next_action_service.for_leads(db, leads)
    return LeadListResponse(
        items=[lead_service.to_list_item(lead, actions.get(lead.id)) for lead in leads],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.get("/leads/counts", response_model=LeadCounts, summary="Counts for the view tabs")
def lead_counts(member: Viewer, db: DbSession) -> LeadCounts:
    return lead_service.counts(db, member)


@router.get("/leads/export.csv", summary="Download the filtered leads as CSV")
def export_leads(member: Viewer, db: DbSession, filters: Filters) -> StreamingResponse:
    return StreamingResponse(
        lead_service.export_csv(db, member, filters),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": 'attachment; filename="relay-leads.csv"'},
    )


@router.get("/leads/duplicate-check", response_model=DuplicateCheckResponse)
def duplicate_check(
    member: Creator,
    db: DbSession,
    email: Annotated[str | None, Query(max_length=254)] = None,
    phone: Annotated[str | None, Query(max_length=40)] = None,
) -> DuplicateCheckResponse:
    return DuplicateCheckResponse(match=lead_service.duplicate_check(db, member, email, phone))


@router.post("/leads", response_model=CreateLeadResponse, status_code=status.HTTP_201_CREATED)
def create_lead(
    body: LeadCreate, member: Creator, db: DbSession, response: Response
) -> CreateLeadResponse:
    lead, created, matched_by, message = lead_service.create_lead(db, member, body)
    if not created:
        response.status_code = status.HTTP_200_OK  # attached to an existing lead
    detail = lead_service.to_detail(db, member, lead)
    return CreateLeadResponse(
        lead=detail,
        created=created,
        matched_by=matched_by,
        message=message,
    )


@router.post("/leads/bulk", response_model=BulkResult)
def bulk_update(body: BulkAction, member: Viewer, db: DbSession) -> BulkResult:
    return lead_service.bulk(db, member, body)


@router.get("/leads/{lead_id}", response_model=LeadDetail)
def get_lead(lead_id: uuid.UUID, member: Viewer, db: DbSession) -> LeadDetail:
    return lead_service.to_detail(db, member, lead_service.get_lead(db, member, lead_id))


@router.patch("/leads/{lead_id}", response_model=LeadDetail)
def update_lead(lead_id: uuid.UUID, body: LeadUpdate, member: Viewer, db: DbSession) -> LeadDetail:
    lead = lead_service.update_lead(db, member, lead_id, body)
    return lead_service.to_detail(db, member, lead)


@router.post("/leads/{lead_id}/archive", response_model=LeadDetail)
def archive_lead(lead_id: uuid.UUID, member: Viewer, db: DbSession) -> LeadDetail:
    return lead_service.to_detail(db, member, lead_service.set_archived(db, member, lead_id, True))


@router.post("/leads/{lead_id}/restore", response_model=LeadDetail)
def restore_lead(lead_id: uuid.UUID, member: Viewer, db: DbSession) -> LeadDetail:
    return lead_service.to_detail(db, member, lead_service.set_archived(db, member, lead_id, False))


@router.delete("/leads/{lead_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_lead(lead_id: uuid.UUID, member: Viewer, db: DbSession, client: ClientDep) -> Response:
    lead_service.delete_lead(db, member, lead_id, client.ip_address)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/leads/{lead_id}/activities", response_model=list[ActivityOut])
def lead_activities(lead_id: uuid.UUID, member: Viewer, db: DbSession) -> list[ActivityOut]:
    return lead_service.activities(db, member, lead_id)


@router.get("/leads/{lead_id}/inquiries", response_model=list[InquiryOut])
def lead_inquiries(lead_id: uuid.UUID, member: Viewer, db: DbSession) -> list[InquiryOut]:
    return lead_service.inquiries(db, member, lead_id)


@router.get("/leads/{lead_id}/notes", response_model=list[NoteOut])
def lead_notes(lead_id: uuid.UUID, member: Viewer, db: DbSession) -> list[NoteOut]:
    return lead_service.notes(db, member, lead_id)


@router.post("/leads/{lead_id}/notes", response_model=NoteOut, status_code=status.HTTP_201_CREATED)
def add_note(lead_id: uuid.UUID, body: NoteWrite, member: Viewer, db: DbSession) -> NoteOut:
    return lead_service.add_note(db, member, lead_id, body.body)


@router.patch("/leads/{lead_id}/notes/{note_id}", response_model=NoteOut)
def edit_note(
    lead_id: uuid.UUID, note_id: uuid.UUID, body: NoteWrite, member: Viewer, db: DbSession
) -> NoteOut:
    return lead_service.edit_note(db, member, lead_id, note_id, body.body)


@router.delete("/leads/{lead_id}/notes/{note_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_note(lead_id: uuid.UUID, note_id: uuid.UUID, member: Viewer, db: DbSession) -> Response:
    lead_service.delete_note(db, member, lead_id, note_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
