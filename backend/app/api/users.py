import uuid

from fastapi import APIRouter, status

from app.api.deps import Admin, CurrentUser, PageNumber, PageSize, SessionDep, SettingsDep
from app.repositories.users import UserRepository
from app.schemas.auth import PasswordChange, ProfileUpdate, UserOut, UserUpdate
from app.schemas.common import Page
from app.services.auth import AuthService

router = APIRouter(prefix="/users", tags=["Users"])


@router.get("/me")
def my_profile(user: CurrentUser) -> UserOut:
    return UserOut.model_validate(user)


@router.patch("/me")
def update_my_profile(
    body: ProfileUpdate, user: CurrentUser, session: SessionDep, settings: SettingsDep
) -> UserOut:
    return UserOut.model_validate(AuthService(session, settings).rename(user, body.full_name))


@router.post("/me/password", status_code=status.HTTP_204_NO_CONTENT)
def change_my_password(
    body: PasswordChange, user: CurrentUser, session: SessionDep, settings: SettingsDep
) -> None:
    AuthService(session, settings).change_password(
        user, body.current_password.get_secret_value(), body.new_password.get_secret_value()
    )


@router.get("")
def list_users(
    _: Admin, session: SessionDep, page: PageNumber = 1, page_size: PageSize = 25
) -> Page[UserOut]:
    users, total = UserRepository(session).page(page=page, page_size=page_size)
    return Page(
        items=[UserOut.model_validate(user) for user in users],
        total=total,
        page=page,
        page_size=page_size,
    )


@router.patch("/{user_id}")
def update_user(
    user_id: uuid.UUID, body: UserUpdate, admin: Admin, session: SessionDep, settings: SettingsDep
) -> UserOut:
    user = AuthService(session, settings).update_user(admin, user_id, body.role, body.is_active)
    return UserOut.model_validate(user)
