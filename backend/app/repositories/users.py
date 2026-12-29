import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.models import RefreshToken, User


class UserRepository:
    def __init__(self, session: Session):
        self._session = session

    def get(self, user_id: uuid.UUID) -> User | None:
        return self._session.get(User, user_id)

    def by_email(self, email: str) -> User | None:
        return self._session.scalar(select(User).where(User.email == email.lower()))

    def page(self, *, page: int, page_size: int) -> tuple[list[User], int]:
        total = self._session.scalar(select(func.count()).select_from(User)) or 0
        query = select(User).order_by(User.email).offset((page - 1) * page_size).limit(page_size)
        return list(self._session.scalars(query)), total

    def refresh_token(self, token_hash: str) -> RefreshToken | None:
        """Lock the row, so that two requests cannot both exchange the same token."""
        query = select(RefreshToken).where(RefreshToken.token_hash == token_hash).with_for_update()
        return self._session.scalar(query)

    def revoke_family(self, family_id: uuid.UUID) -> None:
        self._revoke(RefreshToken.family_id == family_id)

    def revoke_all(self, user_id: uuid.UUID) -> None:
        self._revoke(RefreshToken.user_id == user_id)

    def _revoke(self, condition) -> None:
        self._session.execute(
            update(RefreshToken)
            .where(condition, RefreshToken.revoked_at.is_(None))
            .values(revoked_at=datetime.now(UTC))
        )
