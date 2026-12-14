from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


RoleLiteral = Literal["viewer", "researcher", "environmental_analyst", "administrator"]


class UserRegisterRequest(BaseModel):
    name: str = Field(min_length=2, max_length=150)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    role: RoleLiteral = "viewer"


class UserLoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1, max_length=128)


class RefreshTokenRequest(BaseModel):
    refresh_token: str | None = None


class UserResponse(BaseModel):
    id: int
    name: str
    email: EmailStr
    role: str
    is_active: bool
    created_at: datetime

    model_config = {"from_attributes": True}


class AuthTokenResponse(BaseModel):
    access_token: str
    refresh_token: str
    token_type: str = "bearer"
    expires_in_seconds: int
    csrf_token: str
    user: UserResponse


class UserRoleUpdateRequest(BaseModel):
    role: RoleLiteral | None = None
    is_active: bool | None = None
