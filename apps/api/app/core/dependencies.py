from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Callable

from fastapi import Depends, HTTPException, Path, Request, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.database import get_db
from app.core.security import decode_access_token
from app.models import Membership, User
from app.services.access import get_membership_for_workspace, load_user_with_memberships
from app.services.entitlements import get_entitlement_snapshot, module_key_for_api_path, tenant_has_module
from app.services.quotas import QuotaExceededError, ensure_quota_available


settings = get_settings()
bearer_scheme = HTTPBearer(auto_error=False)
DbSession = Annotated[Session, Depends(get_db)]


@dataclass(frozen=True)
class WorkspaceAccess:
    user: User
    membership: Membership

    @property
    def permission_codes(self) -> set[str]:
        return {permission.code for permission in self.membership.role.permissions}


def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer_scheme)],
    db: DbSession,
) -> User:
    credentials_error = HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Invalid or expired authentication token",
        headers={"WWW-Authenticate": "Bearer"},
    )
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise credentials_error
    try:
        payload = decode_access_token(credentials.credentials)
    except ValueError as exc:
        raise credentials_error from exc

    user = load_user_with_memberships(db, str(payload["sub"]))
    if user is None or not user.is_active:
        raise credentials_error

    try:
        token_session_version = int(payload.get("sv"))
    except (TypeError, ValueError):
        raise credentials_error
    if token_session_version != user.session_version:
        raise credentials_error

    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


def get_workspace_access(
    request: Request,
    workspace: Annotated[str, Path(min_length=2, max_length=80)],
    current_user: CurrentUser,
    db: DbSession,
) -> WorkspaceAccess:
    membership = get_membership_for_workspace(db, user_id=current_user.id, workspace_slug=workspace)
    if membership is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Workspace not found")

    if not current_user.is_platform_admin:
        module_key = module_key_for_api_path(request.url.path)
        if module_key and not tenant_has_module(db, tenant_id=membership.tenant_id, module_key=module_key):
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Current subscription does not include module access: {module_key}",
            )

    is_direct_ai_execute = request.url.path.endswith("/ai/execute")
    is_conversation_turn = (
        "/intelligence/workspace/conversations/" in request.url.path
        and request.url.path.endswith("/messages")
    )
    if request.method.upper() == "POST" and (is_direct_ai_execute or is_conversation_turn):
        plan_code = get_entitlement_snapshot(db, membership.tenant_id).plan_code
        # Astra public conversation turns use the rolling, category-aware commercial policy
        # in the conversation route. Do not stack the legacy monthly execution counter on top.
        use_legacy_ai_quota = not (is_conversation_turn and str(plan_code or "").startswith("astra_"))
        if use_legacy_ai_quota:
            try:
                ensure_quota_available(db, tenant_id=membership.tenant_id, resource="ai_credits_monthly")
            except QuotaExceededError as exc:
                raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=str(exc)) from exc

    if request.method.upper() == "POST" and request.url.path.endswith("/brain/documents/upload"):
        try:
            content_length = int(request.headers.get("content-length", "0") or "0")
        except ValueError:
            content_length = 0
        estimated_mb = max(1, (content_length + (1024 * 1024) - 1) // (1024 * 1024))
        try:
            ensure_quota_available(db, tenant_id=membership.tenant_id, resource="storage_mb", increment=estimated_mb)
        except QuotaExceededError as exc:
            raise HTTPException(status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, detail=str(exc)) from exc

    return WorkspaceAccess(user=current_user, membership=membership)


WorkspaceAccessDep = Annotated[WorkspaceAccess, Depends(get_workspace_access)]


def require_permission(permission_code: str) -> Callable[..., WorkspaceAccess]:
    def dependency(access: WorkspaceAccessDep) -> WorkspaceAccess:
        if access.user.is_platform_admin:
            return access
        if permission_code not in access.permission_codes:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=f"Missing required permission: {permission_code}",
            )
        return access

    return dependency
