from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import IntegrationConnection, IntegrationProvider, Tenant, User
from app.services.audit import record_audit_event
from app.services.integrations import ensure_provider_catalog


def seed_integration_demo_data(db: Session, *, tenant: Tenant, owner: User) -> None:
    ensure_provider_catalog(db)
    provider_by_key = {
        item.provider_key: item
        for item in db.scalars(select(IntegrationProvider).where(IntegrationProvider.is_active.is_(True))).all()
    }
    specs = [
        (
            "gmail-sandbox",
            "gmail",
            "AK World Gmail Sandbox",
            ["https://www.googleapis.com/auth/gmail.readonly"],
        ),
        (
            "signed-webhook-sandbox",
            "generic_webhook",
            "Signed Webhook Sandbox",
            ["events.read"],
        ),
    ]
    for connection_key, provider_key, display_name, scopes in specs:
        provider = provider_by_key[provider_key]
        item = db.scalar(
            select(IntegrationConnection).where(
                IntegrationConnection.tenant_id == tenant.id,
                IntegrationConnection.connection_key == connection_key,
            )
        )
        if item is not None:
            continue
        item = IntegrationConnection(
            tenant_id=tenant.id,
            provider_id=provider.id,
            connection_key=connection_key,
            display_name=display_name,
            status="disconnected",
            environment="sandbox",
            mode="read_only",
            scopes=scopes,
            rate_limit_limit=1000,
            rate_limit_remaining=1000,
            connection_metadata={
                "seeded": True,
                "outbound_enabled": False,
                "external_actions_enabled": False,
            },
        )
        db.add(item)
        db.flush()
        record_audit_event(
            db,
            tenant_id=tenant.id,
            actor_user_id=owner.id,
            action="integration.connection.demo_seeded",
            resource_type="integration_connection",
            resource_id=item.id,
            metadata={"provider": provider_key, "sandbox": True, "read_only": True},
        )
    db.commit()
