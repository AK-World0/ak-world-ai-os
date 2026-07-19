from __future__ import annotations

from fastapi import APIRouter, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import selectinload

from app.core.dependencies import CurrentUser, DbSession
from app.core.security import create_access_token, verify_password
from app.models import Membership, Role, User
from app.schemas.auth import AuthResponse, LoginRequest, MeResponse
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
        access_token=create_access_token(user_id=user.id),
        user=serialize_user(user),
        workspaces=serialize_workspaces(db, user),
    )


@router.get("/me", response_model=MeResponse)
def me(current_user: CurrentUser, db: DbSession) -> MeResponse:
    return MeResponse(user=serialize_user(current_user), workspaces=serialize_workspaces(db, current_user))
