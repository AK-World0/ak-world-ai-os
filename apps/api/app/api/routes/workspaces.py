from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends

from app.core.dependencies import CurrentUser, WorkspaceAccess, require_permission
from app.schemas.auth import WorkspaceSummary
from app.schemas.workspace import WorkspaceContext
from app.services.access import serialize_workspaces


router = APIRouter(prefix="/workspaces", tags=["workspaces"])


@router.get("", response_model=list[WorkspaceSummary])
def list_workspaces(current_user: CurrentUser) -> list[WorkspaceSummary]:
    return serialize_workspaces(current_user)


@router.get("/{workspace}/context", response_model=WorkspaceContext)
def workspace_context(
    access: Annotated[WorkspaceAccess, Depends(require_permission("workspace.view"))],
) -> WorkspaceContext:
    tenant = access.membership.tenant
    return WorkspaceContext(
        id=tenant.id,
        tenant_number=tenant.tenant_number,
        slug=tenant.slug,
        name=tenant.name,
        status=tenant.status,
        role=access.membership.role.code,
        permissions=sorted(access.permission_codes),
    )
