from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.models.billing import PlanEntitlement, SubscriptionPlan, TenantSubscription


PLAN_DEFINITIONS: dict[str, dict[str, Any]] = {
    "astra_free": {
        "name": "Free",
        "description": "Astra AI personal chat with a controlled monthly free-credit allowance.",
        "sort_order": 1,
        "is_public": False,
        "product_family": "astra_chat",
        "limits": {"users": 1, "agents": 0, "integrations": 0, "ai_credits_monthly": 20, "storage_mb": 0},
    },
    "astra_pro": {
        "name": "Pro",
        "description": "Higher Astra AI limits for research, writing, coding and organized projects.",
        "sort_order": 2,
        "is_public": False,
        "product_family": "astra_chat",
        "limits": {"users": 1, "agents": 0, "integrations": 0, "ai_credits_monthly": 1000, "storage_mb": 512},
    },
    "astra_max": {
        "name": "Max",
        "description": "Highest Astra AI personal limits and priority access for intensive work.",
        "sort_order": 3,
        "is_public": False,
        "product_family": "astra_chat",
        "limits": {"users": 1, "agents": 0, "integrations": 0, "ai_credits_monthly": 5000, "storage_mb": 2048},
    },
    "starter": {
        "name": "Starter",
        "description": "Core AI workspace, projects, Company Brain, CRM and calendar for a small team.",
        "sort_order": 10,
        "limits": {"users": 3, "agents": 2, "integrations": 2, "ai_credits_monthly": 1_000, "storage_mb": 1_024},
    },
    "growth": {
        "name": "Growth",
        "description": "Adds lead generation, customer operations, integrations and workforce records.",
        "sort_order": 20,
        "limits": {"users": 10, "agents": 10, "integrations": 5, "ai_credits_monthly": 5_000, "storage_mb": 5_120},
    },
    "professional": {
        "name": "Professional",
        "description": "Adds advanced workflows, marketing, social, creative, video, AI tools and finance evidence.",
        "sort_order": 30,
        "limits": {"users": 25, "agents": 25, "integrations": 15, "ai_credits_monthly": 20_000, "storage_mb": 20_480},
    },
    "business": {
        "name": "Business",
        "description": "Adds executive intelligence plus website and software delivery workspaces.",
        "sort_order": 40,
        "limits": {"users": 75, "agents": 75, "integrations": 30, "ai_credits_monthly": 75_000, "storage_mb": 51_200},
    },
    "enterprise": {
        "name": "Enterprise",
        "description": "Full AK World AI Business OS module access with custom commercial limits and integrations.",
        "sort_order": 50,
        "limits": {"users": None, "agents": None, "integrations": None, "ai_credits_monthly": None, "storage_mb": None},
    },
}

VISIBLE_MODULES: set[str] = {
    "home",
    "executive",
    "ai_workspace",
    "ai_tools",
    "ai_employees",
    "departments",
    "workflows",
    "company_brain",
    "revenue_intelligence",
    "leads",
    "crm",
    "customer_experience",
    "inbox",
    "marketing",
    "social",
    "creative",
    "video",
    "website_builder",
    "software_builder",
    "projects",
    "calendar",
    "humans",
    "finance",
    "integrations",
    "governance",
    "approvals",
    "jobs",
    "prompt_templates",
    "model_settings",
    "billing",
}

BACKEND_MODULES: set[str] = {
    "ai_api",
    "agents_api",
    "brain_api",
    "projects_api",
    "jobs_api",
    "governance_api",
    "crm_api",
    "revenue_intelligence_api",
    "leads_api",
    "customer_experience_api",
    "calendar_api",
    "integrations_api",
    "workforce_api",
    "prompt_templates_api",
    "website_builder_api",
    "software_builder_api",
    "marketing_api",
    "social_api",
    "creative_api",
    "video_api",
    "voice_api",
    "media_api",
    "communication_api",
    "finance_api",
    "autonomous_company_api",
}

STARTER_MODULES = {
    "home",
    "ai_workspace",
    "projects",
    "calendar",
    "company_brain",
    "crm",
    "governance",
    "approvals",
    "jobs",
    "prompt_templates",
    "model_settings",
    "billing",
    "ai_api",
    "projects_api",
    "brain_api",
    "crm_api",
    "governance_api",
    "jobs_api",
    "calendar_api",
    "prompt_templates_api",
    "website_builder_api",
    "software_builder_api",
}

GROWTH_MODULES = STARTER_MODULES | {
    "revenue_intelligence",
    "leads",
    "revenue_intelligence_api",
    "leads_api",
    "customer_experience",
    "inbox",
    "integrations",
    "ai_employees",
    "departments",
    "humans",
    "agents_api",
    "customer_experience_api",
    "workforce_api",
    "integrations_api",
}

PROFESSIONAL_MODULES = GROWTH_MODULES | {
    "workflows",
    "marketing",
    "social",
    "creative",
    "video",
    "ai_tools",
    "finance",
    "marketing_api",
    "social_api",
    "creative_api",
    "video_api",
    "voice_api",
    "media_api",
    "communication_api",
    "finance_api",
}

BUSINESS_MODULES = PROFESSIONAL_MODULES | {
    "autonomous_company_api",
    "executive",
    "website_builder",
    "software_builder",
    "website_builder_api",
    "software_builder_api",
}

ASTRA_FREE_MODULES = {
    "ai_workspace",
    "projects",
    "billing",
    "ai_api",
    "projects_api",
}

ASTRA_PRO_MODULES = ASTRA_FREE_MODULES | {
    "ai_tools",
    "prompt_templates",
    "prompt_templates_api",
}

ASTRA_MAX_MODULES = ASTRA_PRO_MODULES | {
    "company_brain",
    "brain_api",
}

PLAN_MODULES: dict[str, set[str]] = {
    "astra_free": ASTRA_FREE_MODULES,
    "astra_pro": ASTRA_PRO_MODULES,
    "astra_max": ASTRA_MAX_MODULES,
    "starter": STARTER_MODULES,
    "growth": GROWTH_MODULES,
    "professional": PROFESSIONAL_MODULES,
    "business": BUSINESS_MODULES,
    "enterprise": VISIBLE_MODULES | BACKEND_MODULES,
}

ACTIVE_SUBSCRIPTION_STATUSES = {"active", "trialing"}
SUBSCRIPTION_LIFECYCLE_STATUSES = {"trialing", "active", "past_due", "suspended", "cancelled"}
RESTRICTED_FALLBACK_MODULES = {"home", "billing", "governance"}


@dataclass(frozen=True)
class EntitlementSnapshot:
    plan_code: str | None
    plan_name: str | None
    subscription_status: str
    allowed_modules: set[str]
    limits: dict[str, int | None]


def ensure_plan_catalog(db: Session) -> dict[str, SubscriptionPlan]:
    settings = get_settings()
    paypal_plan_ids = {
        "starter": (settings.paypal_starter_monthly_plan_id, settings.paypal_starter_annual_plan_id),
        "growth": (settings.paypal_growth_monthly_plan_id, settings.paypal_growth_annual_plan_id),
        "professional": (settings.paypal_professional_monthly_plan_id, settings.paypal_professional_annual_plan_id),
        "business": (settings.paypal_business_monthly_plan_id, settings.paypal_business_annual_plan_id),
        "enterprise": (settings.paypal_enterprise_monthly_plan_id, settings.paypal_enterprise_annual_plan_id),
    }
    plans: dict[str, SubscriptionPlan] = {}
    for code, definition in PLAN_DEFINITIONS.items():
        plan = db.scalar(select(SubscriptionPlan).where(SubscriptionPlan.code == code))
        if plan is None:
            plan = SubscriptionPlan(
                code=code,
                name=definition["name"],
                description=definition["description"],
                status="active",
                sort_order=definition["sort_order"],
                is_public=bool(definition.get("is_public", True)),
                plan_metadata={
                    "pricing_status": "configure_before_launch",
                    "product_family": str(definition.get("product_family", "business_os")),
                },
            )
            db.add(plan)
            db.flush()
        else:
            plan.name = definition["name"]
            plan.description = definition["description"]
            plan.sort_order = definition["sort_order"]
            plan.status = "active"
            plan.is_public = bool(definition.get("is_public", True))
            plan.plan_metadata = {
                **dict(plan.plan_metadata or {}),
                "pricing_status": str((plan.plan_metadata or {}).get("pricing_status", "configure_before_launch")),
                "product_family": str(definition.get("product_family", "business_os")),
            }

        limits = definition["limits"]
        plan.user_limit = limits["users"]
        plan.agent_limit = limits["agents"]
        plan.integration_limit = limits["integrations"]
        plan.ai_credits_monthly = limits["ai_credits_monthly"]
        plan.storage_mb = limits["storage_mb"]
        monthly_plan_id, annual_plan_id = paypal_plan_ids.get(code, (None, None))
        if monthly_plan_id:
            plan.paypal_monthly_plan_id = monthly_plan_id
        if annual_plan_id:
            plan.paypal_annual_plan_id = annual_plan_id

        enabled = PLAN_MODULES[code]
        existing = {
            item.module_key: item
            for item in db.scalars(select(PlanEntitlement).where(PlanEntitlement.plan_id == plan.id)).all()
        }
        for module_key in sorted(VISIBLE_MODULES | BACKEND_MODULES):
            item = existing.get(module_key)
            if item is None:
                item = PlanEntitlement(
                    plan_id=plan.id,
                    module_key=module_key,
                    enabled=module_key in enabled,
                    entitlement_metadata={},
                )
                db.add(item)
            else:
                item.enabled = module_key in enabled
        plans[code] = plan
    db.flush()
    return plans


def ensure_tenant_subscription(
    db: Session,
    *,
    tenant_id: str,
    plan_code: str,
    status: str = "active",
    provider: str = "manual",
    billing_cycle: str = "manual",
    force_plan: bool = False,
) -> TenantSubscription:
    plans = ensure_plan_catalog(db)
    if plan_code not in plans:
        raise ValueError(f"Unknown subscription plan: {plan_code}")
    item = db.scalar(select(TenantSubscription).where(TenantSubscription.tenant_id == tenant_id))
    if item is None:
        item = TenantSubscription(
            tenant_id=tenant_id,
            plan_id=plans[plan_code].id,
            status=status,
            provider=provider,
            billing_cycle=billing_cycle,
            subscription_metadata={"source": "bootstrap_or_admin"},
        )
        db.add(item)
        db.flush()
    else:
        if force_plan:
            item.plan_id = plans[plan_code].id
        if item.provider == "manual":
            item.status = status
            item.billing_cycle = billing_cycle
    return item


def set_tenant_subscription(
    db: Session,
    *,
    tenant_id: str,
    plan_code: str,
    status: str,
    billing_cycle: str = "manual",
) -> TenantSubscription:
    plans = ensure_plan_catalog(db)
    plan = plans.get(plan_code)
    if plan is None:
        raise ValueError(f"Unknown subscription plan: {plan_code}")
    item = db.scalar(select(TenantSubscription).where(TenantSubscription.tenant_id == tenant_id))
    if item is None:
        item = TenantSubscription(
            tenant_id=tenant_id,
            plan_id=plan.id,
            status=status,
            provider="manual",
            billing_cycle=billing_cycle,
            subscription_metadata={"source": "platform_admin"},
        )
        db.add(item)
    else:
        item.plan_id = plan.id
        item.status = status
        item.provider = "manual"
        item.billing_cycle = billing_cycle
        item.provider_customer_id = None
        item.provider_subscription_id = None
    db.flush()
    return item


def get_entitlement_snapshot(db: Session, tenant_id: str) -> EntitlementSnapshot:
    row = db.execute(
        select(TenantSubscription, SubscriptionPlan)
        .join(SubscriptionPlan, SubscriptionPlan.id == TenantSubscription.plan_id)
        .where(TenantSubscription.tenant_id == tenant_id)
    ).first()

    if row is None:
        return EntitlementSnapshot(
            plan_code=None,
            plan_name=None,
            subscription_status="unconfigured",
            allowed_modules=set(RESTRICTED_FALLBACK_MODULES),
            limits={},
        )

    subscription, plan = row
    modules = {
        item.module_key
        for item in db.scalars(
            select(PlanEntitlement).where(
                PlanEntitlement.plan_id == plan.id,
                PlanEntitlement.enabled.is_(True),
            )
        ).all()
    }
    if subscription.status not in ACTIVE_SUBSCRIPTION_STATUSES:
        modules = set(RESTRICTED_FALLBACK_MODULES)

    limits = {
        "users": plan.user_limit,
        "agents": plan.agent_limit,
        "integrations": plan.integration_limit,
        "ai_credits_monthly": plan.ai_credits_monthly,
        "storage_mb": plan.storage_mb,
    }
    return EntitlementSnapshot(
        plan_code=plan.code,
        plan_name=plan.name,
        subscription_status=subscription.status,
        allowed_modules=modules,
        limits=limits,
    )


def tenant_has_module(db: Session, *, tenant_id: str, module_key: str) -> bool:
    return module_key in get_entitlement_snapshot(db, tenant_id).allowed_modules


def module_key_for_api_path(path: str) -> str | None:
    marker = "/workspaces/"
    if marker not in path:
        return None
    tail = path.split(marker, 1)[1]
    parts = [part for part in tail.split("/") if part]
    if len(parts) < 2:
        return None

    segment = parts[1]
    remainder = parts[2:]

    if segment == "revenue":
        resource = remainder[0] if remainder else "overview"
        if resource == "signals":
            return "revenue_intelligence_api"
        if resource == "leads":
            return "leads_api"
        return "crm_api"

    if segment == "integrations":
        joined = "/".join(remainder)
        calendar_read_surfaces = {"connections", "routing-rules", "monitoring", "live-readonly-status"}
        if joined in calendar_read_surfaces or joined.startswith("calendar/") or "/calendar/" in joined:
            return "calendar_api"
        return "integrations_api"

    if segment == "builders":
        builder_kind = remainder[0] if remainder else ""
        if builder_kind == "website":
            return "website_builder_api"
        if builder_kind == "software":
            return "software_builder_api"
        return None

    mapping = {
        "command-center": "home",
        "ai": "ai_api",
        "intelligence": "ai_api",
        "agents": "agents_api",
        "approvals": "governance_api",
        "audit": "governance_api",
        "jobs": "jobs_api",
        "brain": "brain_api",
        "projects": "projects_api",
        "tasks": "projects_api",
        "prompt-templates": "prompt_templates_api",
        "marketing": "marketing_api",
        "social": "social_api",
        "creative": "creative_api",
        "video": "video_api",
        "voice": "voice_api",
        "media": "media_api",
        "communication": "communication_api",
        "finance-runtime": "finance_api",
        "company-runtime": "autonomous_company_api",
        "core-artifacts": "finance_api",
        "customer-experience": "customer_experience_api",
        "workforce": "workforce_api",
        "members": "governance_api",
        "roles": "governance_api",
    }
    return mapping.get(segment)
