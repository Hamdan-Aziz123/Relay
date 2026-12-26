"""Collects every route module into one router mounted at /api/v1."""

from fastapi import APIRouter

from app.api.routes import (
    ai,
    auth,
    calendar,
    dashboard,
    health,
    imports,
    inbox,
    invitations,
    leads,
    media,
    notifications,
    organizations,
    pipeline,
    public,
    roles,
    team,
    workflows,
    workspace,
)

api_router = APIRouter()
api_router.include_router(health.router)
api_router.include_router(auth.router)
api_router.include_router(organizations.router)
api_router.include_router(team.router)
api_router.include_router(roles.router)
api_router.include_router(invitations.router)
api_router.include_router(imports.router)
api_router.include_router(leads.router)
api_router.include_router(public.router)
api_router.include_router(pipeline.router)
api_router.include_router(ai.router)
api_router.include_router(inbox.router)
api_router.include_router(calendar.router)
api_router.include_router(workflows.router)
api_router.include_router(dashboard.router)
api_router.include_router(notifications.router)
api_router.include_router(media.router)
api_router.include_router(workspace.router)
