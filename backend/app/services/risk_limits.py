"""Where the Medium and High categories start. An administrator can change it in the app."""

from dataclasses import dataclass

from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import InvalidInputError
from app.models import RiskLimitSetting, User
from app.services import audit


@dataclass(frozen=True)
class Limits:
    medium_from: float
    high_from: float


def current(session: Session, settings: Settings) -> Limits:
    saved = session.get(RiskLimitSetting, 1)
    if saved is None:
        return Limits(settings.risk_medium_from, settings.risk_high_from)
    return Limits(saved.medium_from, saved.high_from)


def change(session: Session, settings: Settings, user: User, limits: Limits) -> Limits:
    """Stored predictions keep their category. New limits count from the next scoring."""
    if limits.medium_from >= limits.high_from:
        raise InvalidInputError("Medium must start below High")
    before = current(session, settings)
    session.merge(
        RiskLimitSetting(
            id=1,
            medium_from=limits.medium_from,
            high_from=limits.high_from,
            updated_by=user.id,
        )
    )
    changes = {
        name: [getattr(before, name), getattr(limits, name)]
        for name in ("medium_from", "high_from")
    }
    audit.record(session, user.id, "update", "risk_limits", None, changes)
    session.commit()
    return limits
