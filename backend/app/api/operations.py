"""Segments, monitoring, reports, notifications and risk limits."""

import uuid
from dataclasses import asdict
from datetime import date

from fastapi import APIRouter, Response, status
from sqlalchemy import select

from app.api.deps import (
    Admin,
    AdminOrAnalyst,
    CurrentUser,
    PageNumber,
    PageSize,
    SessionDep,
    SettingsDep,
)
from app.models import ModelVersion
from app.schemas.operations import (
    DriftOut,
    HealthOut,
    NotificationOut,
    NotificationPage,
    RiskLimitsIn,
    SegmentRunOut,
)
from app.schemas.predictions import RiskLimits
from app.services import risk_limits
from app.services.monitoring import MonitoringService
from app.services.notifications import NotificationService
from app.services.reports import ReportKind, ReportService
from app.services.segments import SegmentService

segments_router = APIRouter(prefix="/segments", tags=["Segments"])
monitoring_router = APIRouter(prefix="/monitoring", tags=["Monitoring"])
reports_router = APIRouter(prefix="/reports", tags=["Reports"])
notifications_router = APIRouter(prefix="/notifications", tags=["Notifications"])
settings_router = APIRouter(prefix="/settings", tags=["Settings"])


@segments_router.get("")
def latest_segments(
    _: CurrentUser, session: SessionDep, settings: SettingsDep
) -> SegmentRunOut | None:
    """The newest segments, or null when none were made yet."""
    run = SegmentService(session, settings).latest()
    return SegmentRunOut.model_validate(run) if run else None


@segments_router.post("/runs", status_code=status.HTTP_201_CREATED)
def make_segments(
    user: AdminOrAnalyst, session: SessionDep, settings: SettingsDep
) -> SegmentRunOut:
    """Group the active customers again. This replaces the current segments."""
    return SegmentRunOut.model_validate(SegmentService(session, settings).run(user))


@monitoring_router.get("/drift")
def input_drift(_: AdminOrAnalyst, session: SessionDep) -> DriftOut:
    """How much the customers changed between the first and the newest scoring run."""
    return DriftOut.model_validate(MonitoringService(session).drift())


@monitoring_router.get("/health")
def model_health(_: AdminOrAnalyst, session: SessionDep) -> HealthOut:
    return HealthOut.model_validate(MonitoringService(session).health())


@reports_router.get("/{kind}", response_class=Response)
def download_report(
    kind: ReportKind,
    _: CurrentUser,
    session: SessionDep,
    first_day: date | None = None,
    last_day: date | None = None,
) -> Response:
    """A CSV file. Both days are included, and leaving them out means all time."""
    return Response(
        ReportService(session).build(kind, first_day, last_day),
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{kind}-report.csv"'},
    )


@notifications_router.get("")
def list_notifications(
    user: CurrentUser, session: SessionDep, page: PageNumber = 1, page_size: PageSize = 25
) -> NotificationPage:
    found, total, unread = NotificationService(session, user).page(page=page, page_size=page_size)
    items = [NotificationOut.model_validate(item) for item in found]
    return NotificationPage(items=items, total=total, page=page, page_size=page_size, unread=unread)


@notifications_router.post("/read-all", status_code=status.HTTP_204_NO_CONTENT)
def read_all_notifications(user: CurrentUser, session: SessionDep) -> None:
    NotificationService(session, user).mark_all_read()


@notifications_router.post("/{notification_id}/read", status_code=status.HTTP_204_NO_CONTENT)
def read_notification(notification_id: uuid.UUID, user: CurrentUser, session: SessionDep) -> None:
    NotificationService(session, user).mark_read(notification_id)


@settings_router.get("/risk-thresholds")
def get_risk_limits(_: CurrentUser, session: SessionDep, settings: SettingsDep) -> RiskLimits:
    contact_from = session.scalar(
        select(ModelVersion.decision_threshold).where(ModelVersion.is_active)
    )
    return RiskLimits(**asdict(risk_limits.current(session, settings)), contact_from=contact_from)


@settings_router.put("/risk-thresholds")
def change_risk_limits(
    body: RiskLimitsIn, user: Admin, session: SessionDep, settings: SettingsDep
) -> RiskLimits:
    """Existing scores keep their category until the customers are scored again."""
    limits = risk_limits.Limits(body.medium_from, body.high_from)
    risk_limits.change(session, settings, user, limits)
    return get_risk_limits(user, session, settings)
