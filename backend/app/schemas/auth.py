import uuid
from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, EmailStr, Field, SecretStr, StringConstraints

from app.models import RoleName
from app.schemas.common import ApiModel

FullName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100)]
NewPassword = Annotated[SecretStr, Field(min_length=10, max_length=128)]


class RegisterRequest(BaseModel):
    email: EmailStr
    password: NewPassword
    full_name: FullName


class LoginRequest(BaseModel):
    email: EmailStr
    password: Annotated[SecretStr, Field(max_length=128)]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int = Field(description="Seconds until the access token expires")


class UserOut(ApiModel):
    id: uuid.UUID
    email: str
    full_name: str
    role: RoleName = Field(validation_alias="role_name")
    is_active: bool
    created_at: datetime


class ProfileUpdate(BaseModel):
    full_name: FullName


class PasswordChange(BaseModel):
    current_password: Annotated[SecretStr, Field(max_length=128)]
    new_password: NewPassword


class UserUpdate(BaseModel):
    role: RoleName | None = None
    is_active: bool | None = None
