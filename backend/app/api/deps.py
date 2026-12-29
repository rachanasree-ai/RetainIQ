"""Objects that routes ask for: database session, settings, signed-in user."""

from collections.abc import Callable, Iterator
from typing import Annotated

from fastapi import Depends, Query, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import Settings
from app.core.errors import PermissionDeniedError, UnauthorizedError
from app.core.security import read_access_token
from app.models import RoleName, User
from app.repositories.users import UserRepository
from app.services.auth import jwt_secret
from app.services.model_provider import ModelProvider

_bearer = HTTPBearer(auto_error=False, description="Access token from /auth/login")


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_session(request: Request) -> Iterator[Session]:
    """One session per request. Anything not committed is rolled back when it closes."""
    with request.app.state.session_factory() as session:
        yield session


def get_model_provider(request: Request) -> ModelProvider:
    return request.app.state.models


SettingsDep = Annotated[Settings, Depends(get_app_settings)]
SessionDep = Annotated[Session, Depends(get_session)]
ModelsDep = Annotated[ModelProvider, Depends(get_model_provider)]


def get_current_user(
    session: SessionDep,
    settings: SettingsDep,
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(_bearer)],
) -> User:
    """The user is read on every request, so losing a role or access takes effect at once."""
    if credentials is None:
        raise UnauthorizedError("Sign in to continue")
    user_id = read_access_token(credentials.credentials, secret=jwt_secret(settings))
    user = UserRepository(session).get(user_id)
    if user is None or not user.is_active:
        raise UnauthorizedError("This account is not active")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def require(*roles: RoleName) -> Callable[[User], User]:
    def check(user: CurrentUser) -> User:
        if user.role_name not in roles:
            raise PermissionDeniedError("Your role does not allow this")
        return user

    return check


Admin = Annotated[User, Depends(require(RoleName.ADMIN))]
AdminOrAnalyst = Annotated[User, Depends(require(RoleName.ADMIN, RoleName.ANALYST))]
AdminOrManager = Annotated[User, Depends(require(RoleName.ADMIN, RoleName.MANAGER))]

PageNumber = Annotated[int, Query(ge=1, le=100_000)]
PageSize = Annotated[int, Query(ge=1, le=100)]
