from __future__ import annotations

from pydantic import BaseModel, EmailStr, Field


class LoginRequest(BaseModel):
    email: EmailStr
    password: str = Field(min_length=1)


class UserSummary(BaseModel):
    id: str
    email: EmailStr
    full_name: str
    is_platform_admin: bool


class WorkspaceSummary(BaseModel):
    id: str
    tenant_number: str
    slug: str
    name: str
    role: str
    permissions: list[str]
    plan_code: str | None
    plan_name: str | None
    subscription_status: str
    allowed_modules: list[str]
    limits: dict[str, int | None]


class AuthResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserSummary
    workspaces: list[WorkspaceSummary]


class MeResponse(BaseModel):
    user: UserSummary
    workspaces: list[WorkspaceSummary]
