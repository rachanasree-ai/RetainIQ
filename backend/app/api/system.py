import uuid
from datetime import datetime

from fastapi import APIRouter
from sqlalchemy import func, select

from app.api.deps import Admin, ModelsDep, PageNumber, PageSize, SessionDep
from app.models import AuditLog
from app.schemas.common import ApiModel, Page

health_router = APIRouter(prefix="/health", tags=["System"])
audit_router = APIRouter(tags=["System"])


@health_router.get("/live")
def live() -> dict[str, str]:
    """The program is running."""
    return {"status": "ok"}


@health_router.get("/ready")
def ready(session: SessionDep, models: ModelsDep) -> dict[str, str]:
    """The database answers and a model is loaded. Otherwise the response is 503."""
    version, _ = models.active(session)
    return {"status": "ok", "model_version": version.version}


class AuditEntry(ApiModel):
    id: int
    user_id: uuid.UUID | None
    user_email: str | None  # none for tasks run on the command line
    action: str
    entity_type: str
    entity_id: str | None
    changes: dict
    created_at: datetime


@audit_router.get("/audit-logs")
def list_audit_logs(
    _: Admin, session: SessionDep, page: PageNumber = 1, page_size: PageSize = 25
) -> Page[AuditEntry]:
    total = session.scalar(select(func.count()).select_from(AuditLog)) or 0
    query = (
        select(AuditLog)
        .order_by(AuditLog.id.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    )
    items = [AuditEntry.model_validate(entry) for entry in session.scalars(query)]
    return Page(items=items, total=total, page=page, page_size=page_size)
