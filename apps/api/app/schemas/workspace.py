from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, EmailStr, Field


class WorkspaceContext(BaseModel):
    id: str
    tenant_number: str
    slug: str
    name: str
    status: str
    role: str
    permissions: list[str]
    plan_code: str | None
    plan_name: str | None
    subscription_status: str
    allowed_modules: list[str]
    limits: dict[str, int | None]


class WorkspaceOnboardRequest(BaseModel):
    company_name: str = Field(min_length=2, max_length=160)
    slug: str = Field(min_length=2, max_length=80, pattern=r"^[a-z0-9][a-z0-9-]*$")
    owner_email: EmailStr
    owner_name: str = Field(min_length=2, max_length=160)
    temporary_password: str = Field(min_length=12, max_length=200)
    plan_code: str = Field(default="starter", pattern=r"^(starter|growth|professional|business|enterprise)$")


WorkspaceRoleCode = Literal["owner", "admin", "manager", "member", "viewer"]
WorkspaceMemberStatus = Literal["active", "inactive"]


class WorkspaceRoleRead(BaseModel):
    id: str
    code: WorkspaceRoleCode
    name: str
    description: str
    permission_codes: list[str]


class WorkspaceMemberRead(BaseModel):
    membership_id: str
    user_id: str
    email: EmailStr
    full_name: str
    role_code: WorkspaceRoleCode
    role_name: str
    status: str
    is_platform_admin: bool
    created_at: datetime


class WorkspaceMemberCreate(BaseModel):
    email: EmailStr
    full_name: str = Field(min_length=2, max_length=160)
    role_code: WorkspaceRoleCode = "member"
    temporary_password: str | None = Field(default=None, min_length=12, max_length=200)


class WorkspaceMemberUpdate(BaseModel):
    role_code: WorkspaceRoleCode | None = None
    status: WorkspaceMemberStatus | None = None
