"""Dashboard (Phase 9)."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.deps import DbSession, MemberContext, require
from app.schemas.dashboard import DashboardOverview, Range
from app.services import dashboard_service

router = APIRouter(prefix="/dashboard", tags=["dashboard"])
Viewer = Annotated[MemberContext, Depends(require("dashboard.view"))]


@router.get("/overview", response_model=DashboardOverview)
def overview(member: Viewer, db: DbSession, range: Range = "30d") -> DashboardOverview:
    return dashboard_service.overview(db, member, range)


@router.get("/export.csv", summary="Download the dashboard numbers as CSV")
def export(member: Viewer, db: DbSession, range: Range = "30d") -> Response:
    data = dashboard_service.overview(db, member, range)
    return Response(
        content=dashboard_service.to_csv(data),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="relay-dashboard-{range}.csv"'},
    )
