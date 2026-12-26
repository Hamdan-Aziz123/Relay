"""⌘K search (Phase 10): leads, conversations and automations the person may see.

Every list uses the same visibility rules as its own page: Sales Agents find
only their leads and those leads' conversations; automations need a workflow
permission.
"""

from sqlalchemy import func, or_, select
from sqlalchemy.orm import Session

from app.core.context import MemberContext
from app.core.queries import escape_like
from app.models import Conversation, Lead, Workflow
from app.schemas.leads import LeadFilters
from app.schemas.workspace import (
    SearchConversation,
    SearchLead,
    SearchResults,
    SearchWorkflow,
)
from app.services import inbox_service, lead_service

LIMIT = 5


def search(db: Session, member: MemberContext, q: str) -> SearchResults:
    q = " ".join(q.split())[:100]
    if len(q) < 2:
        return SearchResults(query=q, leads=[], conversations=[], workflows=[])
    pattern = f"%{escape_like(q.lower())}%"

    leads: list[SearchLead] = []
    if member.scope("leads.view"):
        rows = db.scalars(
            lead_service._apply_filters(select(Lead), member, LeadFilters(view="all", q=q))
            .order_by(Lead.last_activity_at.desc())
            .limit(LIMIT)
        ).unique()
        leads = [
            SearchLead(
                id=lead.id,
                name=lead.full_name,
                detail=lead.email or lead.phone or lead.company_name,
                stage=lead.stage.name,
            )
            for lead in rows
        ]

    conversations: list[SearchConversation] = []
    if member.scope("conversations.view"):
        rows = db.execute(
            inbox_service._visible(select(Conversation, Lead.full_name), member)
            .where(
                or_(
                    func.lower(Conversation.subject).like(pattern, escape="\\"),
                    func.lower(Lead.full_name).like(pattern, escape="\\"),
                )
            )
            .order_by(Conversation.last_message_at.desc())
            .limit(LIMIT)
        ).all()
        conversations = [
            SearchConversation(id=c.id, subject=c.subject, lead_name=name) for c, name in rows
        ]

    workflows: list[SearchWorkflow] = []
    if member.scope("workflows.manage") or member.scope("workflows.view_runs"):
        rows = db.scalars(
            select(Workflow)
            .where(
                Workflow.organization_id == member.organization.id,
                func.lower(Workflow.name).like(pattern, escape="\\"),
            )
            .order_by(Workflow.name)
            .limit(LIMIT)
        )
        workflows = [SearchWorkflow(id=w.id, name=w.name, status=w.status) for w in rows]

    return SearchResults(query=q, leads=leads, conversations=conversations, workflows=workflows)
