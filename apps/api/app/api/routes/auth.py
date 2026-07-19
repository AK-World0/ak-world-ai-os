from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.config import get_settings
from app.core.dependencies import CurrentUser, DbSession
from app.core.security import create_access_token, hash_password, verify_password
from app.models import Membership, Role, User
from app.schemas.auth import (
    AccountSecurityRead,
    AuthResponse,
    LoginRequest,
    MeResponse,
    PasswordChangeRequest,
    RevokeSessionsRequest,
    SecurityActionResponse,
)
from app.services.access import serialize_user, serialize_workspaces
from app.services.audit import record_audit_event


router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: DbSession) -> AuthResponse:
    normalized_email = payload.email.strip().lower()
    stmt = (
        select(User)
        .where(User.email == normalized_email)
        .options(
            selectinload(User.memberships).selectinload(Membership.tenant),
            selectinload(User.memberships).selectinload(Membership.role).selectinload(Role.permissions),
        )
    )
    user = db.scalar(stmt)
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")

    record_audit_event(
        db,
        action="auth.login",
        resource_type="user",
        resource_id=user.id,
        actor_user_id=user.id,
        metadata={"email": user.email},
    )
    db.commit()

    return AuthResponse(
        access_token=create_access_token(user_id=user.id, session_version=user.session_version),
        user=serialize_user(user),
        workspaces=serialize_workspaces(db, user),
    )


@router.get("/me", response_model=MeResponse)
def me(current_user: CurrentUser, db: DbSession) -> MeResponse:
    return MeResponse(user=serialize_user(current_user), workspaces=serialize_workspaces(db, current_user))


@router.get("/security", response_model=AccountSecurityRead)
def account_security(current_user: CurrentUser) -> AccountSecurityRead:
    settings = get_settings()
    return AccountSecurityRead(
        password_changed_at=current_user.password_changed_at,
        access_token_minutes=settings.access_token_minutes,
    )


@router.post("/change-password", response_model=SecurityActionResponse)
def change_password(
    payload: PasswordChangeRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> SecurityActionResponse:
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")
    if verify_password(payload.new_password, current_user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="New password must be different from the current password",
        )

    from app.models.access import utc_now

    current_user.password_hash = hash_password(payload.new_password)
    current_user.session_version += 1
    current_user.password_changed_at = utc_now()
    record_audit_event(
        db,
        action="auth.password.changed",
        resource_type="user",
        resource_id=current_user.id,
        actor_user_id=current_user.id,
        metadata={"all_prior_sessions_revoked": True},
    )
    db.commit()
    return SecurityActionResponse()


@router.post("/revoke-sessions", response_model=SecurityActionResponse)
def revoke_sessions(
    payload: RevokeSessionsRequest,
    current_user: CurrentUser,
    db: DbSession,
) -> SecurityActionResponse:
    if not verify_password(payload.current_password, current_user.password_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Current password is incorrect")

    current_user.session_version += 1
    record_audit_event(
        db,
        action="auth.sessions.revoked",
        resource_type="user",
        resource_id=current_user.id,
        actor_user_id=current_user.id,
        metadata={"scope": "all_sessions"},
    )
    db.commit()
    return SecurityActionResponse()
