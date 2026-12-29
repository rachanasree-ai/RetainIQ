import uuid

from sqlalchemy.orm import Session

from app.models import AuditLog


def record(
    session: Session,
    user_id: uuid.UUID | None,
    action: str,
    entity_type: str,
    entity_id: object = None,
    changes: dict | None = None,
) -> None:
    """Add an audit entry to the current transaction: saved only if the action itself is saved."""
    session.add(
        AuditLog(
            user_id=user_id,
            action=action,
            entity_type=entity_type,
            entity_id=None if entity_id is None else str(entity_id),
            changes=changes or {},
        )
    )
