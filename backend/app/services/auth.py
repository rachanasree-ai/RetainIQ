"""Accounts and sessions."""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import (
    ConflictError,
    InvalidInputError,
    NotFoundError,
    ServiceUnavailableError,
    UnauthorizedError,
)
from app.core.security import (
    LoginLimiter,
    create_access_token,
    hash_password,
    hash_token,
    new_refresh_token,
    verify_password,
)
from app.models import ROLE_IDS, RefreshToken, RoleName, User
from app.repositories.users import UserRepository
from app.services import audit


@dataclass(frozen=True)
class Tokens:
    access: str
    refresh: str


def jwt_secret(settings: Settings) -> str:
    if settings.jwt_secret is None:
        raise ServiceUnavailableError("RETAINIQ_JWT_SECRET is not set")
    return settings.jwt_secret.get_secret_value()


class AuthService:
    def __init__(self, session: Session, settings: Settings):
        self._session = session
        self._settings = settings
        self._users = UserRepository(session)

    def register(
        self, email: str, password: str, full_name: str, role: RoleName = RoleName.MANAGER
    ) -> User:
        """New accounts are managers. Only an administrator, or the command line, gives more."""
        user = User(
            email=email.lower(),
            password_hash=hash_password(password),
            full_name=full_name,
            role_id=ROLE_IDS[role],
        )
        self._session.add(user)
        try:
            self._session.flush()
        except IntegrityError as error:
            self._session.rollback()
            raise ConflictError("An account with this email already exists") from error
        audit.record(self._session, user.id, "register", "user", user.id, {"role": role.value})
        self._session.commit()
        return user

    def login(self, email: str, password: str, limiter: LoginLimiter, client: str) -> Tokens:
        key = f"{client}|{email.lower()}"
        limiter.check(key)
        user = self._users.by_email(email)
        correct = verify_password(password, user.password_hash if user else None)
        if user is None or not correct or not user.is_active:
            limiter.record_failure(key)
            # The same message in every case, so it does not reveal which emails exist.
            raise UnauthorizedError("Email or password is incorrect")
        limiter.reset(key)
        tokens = self._issue(user, family_id=uuid.uuid4())
        audit.record(self._session, user.id, "login", "user", user.id)
        self._session.commit()
        return tokens

    def refresh(self, token: str) -> Tokens:
        """Exchange a refresh token for a new pair. Each one works only once."""
        stored = self._users.refresh_token(hash_token(token))
        if stored is None or stored.expires_at <= datetime.now(UTC):
            raise UnauthorizedError("Your session has expired. Sign in again.")
        if stored.revoked_at is not None:
            # A used token came back, so it may have been copied. End the whole login.
            self._users.revoke_family(stored.family_id)
            self._session.commit()
            raise UnauthorizedError("Your session has ended. Sign in again.")
        user = self._users.get(stored.user_id)
        if user is None or not user.is_active:
            raise UnauthorizedError("This account is not active")
        stored.revoked_at = datetime.now(UTC)
        tokens = self._issue(user, family_id=stored.family_id)
        self._session.commit()
        return tokens

    def logout(self, token: str | None) -> None:
        if token and (stored := self._users.refresh_token(hash_token(token))):
            self._users.revoke_family(stored.family_id)
            self._session.commit()

    def change_password(self, user: User, current: str, new: str) -> None:
        """Changing the password signs the user out everywhere."""
        if not verify_password(current, user.password_hash):
            raise InvalidInputError("Current password is incorrect")
        user.password_hash = hash_password(new)
        self._users.revoke_all(user.id)
        audit.record(self._session, user.id, "change_password", "user", user.id)
        self._session.commit()

    def rename(self, user: User, full_name: str) -> User:
        user.full_name = full_name
        self._session.commit()
        return user

    def update_user(
        self, admin: User, user_id: uuid.UUID, role: RoleName | None, is_active: bool | None
    ) -> User:
        user = self._users.get(user_id)
        if user is None:
            raise NotFoundError("User not found")
        if user.id == admin.id:
            raise ConflictError("You cannot change your own role or deactivate yourself")
        changes = {}
        if role is not None and role != user.role_name:
            changes["role"] = [user.role.name, role.value]
            user.role_id = ROLE_IDS[role]
        if is_active is not None and is_active != user.is_active:
            changes["is_active"] = [user.is_active, is_active]
            user.is_active = is_active
            if not is_active:
                self._users.revoke_all(user.id)
        if changes:
            audit.record(self._session, admin.id, "update", "user", user.id, changes)
            self._session.commit()
            self._session.refresh(user)
        return user

    def _issue(self, user: User, family_id: uuid.UUID) -> Tokens:
        refresh = new_refresh_token()
        self._session.add(
            RefreshToken(
                user_id=user.id,
                token_hash=hash_token(refresh),  # a stolen database holds no usable tokens
                family_id=family_id,
                expires_at=datetime.now(UTC) + timedelta(days=self._settings.refresh_token_days),
            )
        )
        access = create_access_token(
            user.id,
            secret=jwt_secret(self._settings),
            minutes=self._settings.access_token_minutes,
        )
        return Tokens(access, refresh)
