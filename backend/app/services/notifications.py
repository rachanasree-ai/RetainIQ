import uuid
from collections.abc import Iterable
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.core.errors import NotFoundError
from app.models import ROLE_IDS, Notification, NotificationKind, RoleName, User


def users_with_role(session: Session, *roles: RoleName) -> list[uuid.UUID]:
    wanted = [ROLE_IDS[role] for role in roles]
    return list(session.scalars(select(User.id).where(User.role_id.in_(wanted), User.is_active)))


def notify(
    session: Session,
    user_ids: Iterable[uuid.UUID],
    kind: NotificationKind,
    message: str,
    link: str,
    *,
    once: bool = False,
) -> None:
    """Part of the current transaction. `once` skips people with an unread one of this kind."""
    receivers = set(user_ids)
    if once:
        unread = select(Notification.user_id).where(
            Notification.kind == kind, Notification.read_at.is_(None)
        )
        receivers -= set(session.scalars(unread))
    session.add_all(
        Notification(user_id=user_id, kind=kind, message=message, link=link)
        for user_id in receivers
    )


class NotificationService:
    """People only ever see and change their own notifications."""

    def __init__(self, session: Session, user: User):
        self._session = session
        self._user = user

    def page(self, *, page: int, page_size: int) -> tuple[list[Notification], int, int]:
        mine = Notification.user_id == self._user.id
        total, unread = self._session.execute(
            select(func.count(), func.count().filter(Notification.read_at.is_(None))).where(mine)
        ).one()
        query = (
            select(Notification)
            .where(mine)
            .order_by(Notification.created_at.desc(), Notification.id)
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
        return list(self._session.scalars(query)), total, unread

    def mark_read(self, notification_id: uuid.UUID) -> None:
        found = self._session.get(Notification, notification_id)
        if found is None or found.user_id != self._user.id:
            raise NotFoundError("Notification not found")
        found.read_at = found.read_at or datetime.now(UTC)
        self._session.commit()

    def mark_all_read(self) -> None:
        self._session.execute(
            update(Notification)
            .where(Notification.user_id == self._user.id, Notification.read_at.is_(None))
            .values(read_at=datetime.now(UTC))
        )
        self._session.commit()
