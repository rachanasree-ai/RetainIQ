from typing import Annotated

from fastapi import APIRouter, Cookie, Request, Response, status

from app.api.deps import SessionDep, SettingsDep
from app.core.config import Settings
from app.core.errors import PermissionDeniedError, UnauthorizedError
from app.schemas.auth import LoginRequest, RegisterRequest, TokenResponse, UserOut
from app.services.auth import AuthService, Tokens

router = APIRouter(prefix="/auth", tags=["Authentication"])
REFRESH_COOKIE = "retainiq_refresh"
COOKIE_PATH = "/api/v1/auth"
RefreshCookie = Annotated[str | None, Cookie(alias=REFRESH_COOKIE, include_in_schema=False)]


@router.post("/register", status_code=status.HTTP_201_CREATED)
def register(body: RegisterRequest, session: SessionDep, settings: SettingsDep) -> UserOut:
    """Create a Customer Success Manager account."""
    if not settings.allow_sign_up:
        raise PermissionDeniedError("Creating accounts is turned off. Sign in instead.")
    user = AuthService(session, settings).register(
        body.email, body.password.get_secret_value(), body.full_name
    )
    return UserOut.model_validate(user)


@router.post("/login")
def login(
    body: LoginRequest,
    request: Request,
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
) -> TokenResponse:
    client = request.client.host if request.client else "unknown"
    tokens = AuthService(session, settings).login(
        body.email, body.password.get_secret_value(), request.app.state.login_limiter, client
    )
    return _send(tokens, response, settings)


@router.post("/refresh")
def refresh(
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    token: RefreshCookie = None,
) -> TokenResponse:
    if token is None:
        raise UnauthorizedError("Sign in to continue")
    return _send(AuthService(session, settings).refresh(token), response, settings)


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    response: Response,
    session: SessionDep,
    settings: SettingsDep,
    token: RefreshCookie = None,
) -> None:
    AuthService(session, settings).logout(token)
    response.delete_cookie(REFRESH_COOKIE, path=COOKIE_PATH)


def _send(tokens: Tokens, response: Response, settings: Settings) -> TokenResponse:
    response.set_cookie(
        REFRESH_COOKIE,
        tokens.refresh,
        max_age=settings.refresh_token_days * 24 * 60 * 60,
        path=COOKIE_PATH,
        httponly=True,  # JavaScript cannot read it
        samesite="strict",  # other websites cannot make the browser send it
        secure=settings.cookie_secure,
    )
    return TokenResponse(access_token=tokens.access, expires_in=settings.access_token_minutes * 60)
