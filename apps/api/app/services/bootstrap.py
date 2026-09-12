from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.security import hash_password
from app.models import Membership, Permission, Role, Tenant, User
from app.services.ai_gateway import ensure_ai_catalog
from app.services.entitlements import ensure_plan_catalog, ensure_tenant_subscription
from app.services.integrations import ensure_provider_catalog
from app.services.operating_team import ensure_ak_world_operating_team
from app.services.prompt_templates import ensure_prompt_template_catalog

PERMISSIONS: dict[str, str] = {
    "workspace.view": "View a tenant workspace and its core context.",
    "users.manage": "Manage workspace users, memberships and roles.",
    "permissions.manage": "Manage role and permission assignments.",
    "approvals.view": "View approval and escalation requests.",
    "approvals.manage": "Approve, reject and create governed requests.",
    "audit.view": "View tenant audit events and evidence.",
    "jobs.view": "View background jobs, schedules and run history.",
    "jobs.manage": "Create, retry, pause and manage jobs.",
    "integrations.view": "View workspace integrations, provider health and sync history.",
    "integrations.manage": "Manage workspace integrations and connector settings.",
    "billing.manage": "Manage plan, billing and usage settings.",
    "ai.execute": "Allow governed AI execution within workspace policy.",
    "ai.usage.view": "View tenant-scoped AI execution, token and cost usage records.",
    "agents.view": "View the tenant AI employee registry.",
    "agents.manage": "Create and update AI employee records and operating state.",
    "projects.view": "View projects, tasks and human/AI work assignments.",
    "projects.manage": "Create and update projects, tasks and assignments.",
    "brain.view": "View permission-scoped Company Brain source metadata.",
    "brain.manage": "Create and manage Company Brain sources, documents and ingestion state.",
    "brain.retrieve": "Run permission-aware Company Brain retrieval with traceable citations.",
    "departments.view": "View department command centers and operating metrics.",
    "departments.manage": "Create and update departments, goals and management assignments.",
    "humans.view": "View human workforce records, availability and workload.",
    "humans.manage": "Create and update human workforce records.",
    "handoffs.view": "View human/AI work handoffs and escalation state.",
    "handoffs.manage": "Create and transition governed work handoffs.",
    "organization.view": "View the human and AI organization structure.",
    "organization.manage": "Manage organization reporting and collaboration relations.",
    "revenue.view": "View Revenue Intelligence, leads, CRM accounts, contacts and pipeline records.",
    "revenue.manage": "Create and update governed Revenue OS records, stages, follow-ups and handoffs.",
    "cx.view": "View customer identities, support cases, SLA state, escalations and customer history.",
    "cx.manage": "Create and update governed customer-experience records, cases and escalation state.",
    "inbox.view": "View tenant-scoped channels, conversations, messages and reply drafts.",
    "inbox.manage": (
        "Create and update internal inbox records and governed reply drafts without external delivery."
    ),
    "prompts.view": "View tenant-scoped built-in and custom prompt templates.",
    "prompts.manage": "Create, update and remove custom tenant-scoped prompt templates.",
    "devices.view": "View trusted Executive Companion devices, pairing state and capability grants.",
    "devices.pair": "Create one-time secure Executive Companion pairing sessions.",
    "devices.manage": "Revoke devices and rotate trusted device credentials.",
    "devices.capabilities.manage": "Manage per-device capability grants and approval requirements.",
    "devices.commands.view": "View governed Executive Companion device commands and execution evidence.",
    "devices.commands.manage": "Create and cancel governed Executive Companion device commands.",
}

ROLE_PERMISSION_CODES: dict[str, set[str]] = {
    "owner": set(PERMISSIONS),
    "admin": set(PERMISSIONS) - {"billing.manage"},
    "manager": {
        "workspace.view",
        "approvals.view",
        "approvals.manage",
        "audit.view",
        "jobs.view",
        "jobs.manage",
        "integrations.view",
        "integrations.manage",
        "ai.execute",
        "ai.usage.view",
        "agents.view",
        "agents.manage",
        "projects.view",
        "projects.manage",
        "brain.view",
        "brain.manage",
        "brain.retrieve",
        "departments.view",
        "departments.manage",
        "humans.view",
        "humans.manage",
        "handoffs.view",
        "handoffs.manage",
        "organization.view",
        "organization.manage",
        "revenue.view",
        "revenue.manage",
        "cx.view",
        "cx.manage",
        "inbox.view",
        "inbox.manage",
        "prompts.view",
        "prompts.manage",
    },
    "member": {
        "workspace.view",
        "approvals.view",
        "jobs.view",
        "integrations.view",
        "ai.execute",
        "ai.usage.view",
        "agents.view",
        "projects.view",
        "projects.manage",
        "brain.view",
        "brain.retrieve",
        "departments.view",
        "humans.view",
        "handoffs.view",
        "handoffs.manage",
        "organization.view",
        "revenue.view",
        "revenue.manage",
        "cx.view",
        "cx.manage",
        "inbox.view",
        "inbox.manage",
        "prompts.view",
        "prompts.manage",
    },
    "viewer": {
        "workspace.view",
        "approvals.view",
        "jobs.view",
        "integrations.view",
        "ai.usage.view",
        "agents.view",
        "projects.view",
        "brain.view",
        "brain.retrieve",
        "departments.view",
        "humans.view",
        "handoffs.view",
        "organization.view",
        "revenue.view",
        "cx.view",
        "inbox.view",
        "prompts.view",
    },
}

ROLE_NAMES = {
    "owner": "Owner",
    "admin": "Administrator",
    "manager": "Manager",
    "member": "Member",
    "viewer": "Viewer",
}


def ensure_permission_catalog(db: Session) -> dict[str, Permission]:
    permission_by_code: dict[str, Permission] = {}
    for code, description in PERMISSIONS.items():
        permission = db.scalar(select(Permission).where(Permission.code == code))
        if permission is None:
            permission = Permission(code=code, description=description)
            db.add(permission)
            db.flush()
        permission_by_code[code] = permission
    return permission_by_code


def ensure_tenant_roles(db: Session, tenant: Tenant) -> dict[str, Role]:
    permission_by_code = ensure_permission_catalog(db)
    roles: dict[str, Role] = {}
    for role_code, permission_codes in ROLE_PERMISSION_CODES.items():
        role = db.scalar(select(Role).where(Role.tenant_id == tenant.id, Role.code == role_code))
        if role is None:
            role = Role(
                tenant_id=tenant.id,
                code=role_code,
                name=ROLE_NAMES[role_code],
                description=f"Built-in {ROLE_NAMES[role_code].lower()} role for {tenant.name}.",
                is_system=True,
            )
            db.add(role)
            db.flush()
        role.permissions = [permission_by_code[code] for code in sorted(permission_codes)]
        roles[role_code] = role
    return roles


def bootstrap_tenant_001(
    db: Session,
    *,
    admin_email: str,
    admin_password: str,
    admin_name: str = "AK World Owner",
) -> tuple[Tenant, User]:
    tenant = db.scalar(select(Tenant).where(Tenant.slug == "ak-world"))
    if tenant is None:
        tenant = Tenant(tenant_number="TNT-001", slug="ak-world", name="AK World", status="active")
        db.add(tenant)
        db.flush()

    roles = ensure_tenant_roles(db, tenant)

    normalized_email = admin_email.strip().lower()
    user = db.scalar(select(User).where(User.email == normalized_email))
    if user is None:
        user = User(
            email=normalized_email,
            full_name=admin_name.strip() or "AK World Owner",
            password_hash=hash_password(admin_password),
            is_active=True,
            is_platform_admin=True,
        )
        db.add(user)
        db.flush()
    else:
        # The configured AK World owner must remain the platform administrator even
        # when the user row existed before bootstrap or was first linked by Google.
        user.is_active = True
        user.is_platform_admin = True
        if not user.full_name.strip():
            user.full_name = admin_name.strip() or "AK World Owner"

    membership = db.scalar(
        select(Membership).where(Membership.tenant_id == tenant.id, Membership.user_id == user.id)
    )
    if membership is None:
        membership = Membership(
            tenant_id=tenant.id,
            user_id=user.id,
            role_id=roles["owner"].id,
            status="active",
        )
        db.add(membership)
    else:
        membership.role_id = roles["owner"].id
        membership.status = "active"

    ensure_plan_catalog(db)
    owner_subscription = ensure_tenant_subscription(
        db,
        tenant_id=tenant.id,
        plan_code="enterprise",
        status="active",
        provider="manual",
        billing_cycle="manual",
        force_plan=True,
    )
    owner_subscription.provider = "manual"
    owner_subscription.status = "active"
    owner_subscription.billing_cycle = "manual"
    owner_subscription.cancel_at_period_end = False
    owner_subscription.entitlement_verified_at = datetime.now(UTC)
    owner_subscription.risk_status = "normal"
    owner_subscription.subscription_metadata = {
        **dict(owner_subscription.subscription_metadata or {}),
        "source": "ak_world_platform_owner",
        "subscription_purchase_required": False,
        "owner_email": normalized_email,
    }
    ensure_ai_catalog(db, tenant)
    ensure_provider_catalog(db)
    ensure_prompt_template_catalog(db, tenant)
    ensure_ak_world_operating_team(db, tenant)

    db.commit()
    db.refresh(tenant)
    db.refresh(user)
    return tenant, user
