from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings
from app.core.database import SessionLocal
from app.models import AIModelCatalog, AIProvider, PlatformSecret, PlatformSetting
from app.services.integration_security import decrypt_secret, encrypt_secret


PAYPAL_SECRET_FIELDS: dict[str, str] = {
    "client_id": "paypal_client_id",
    "client_secret": "paypal_client_secret",
    "webhook_id": "paypal_webhook_id",
    "merchant_id": "paypal_merchant_id",
}


def paypal_secret_scope(environment: str) -> str:
    return "paypal:live" if environment == "live" else "paypal:sandbox"


def paypal_plan_setting_key(environment: str) -> str:
    return f"paypal.plan_ids.{environment if environment == 'live' else 'sandbox'}"


SECRET_FIELD_MAP: dict[tuple[str, str], str] = {
    ("ai:openai", "api_key"): "openai_api_key",
    ("ai:anthropic", "api_key"): "anthropic_api_key",
    ("ai:google", "api_key"): "google_ai_api_key",
    ("ai:groq", "api_key"): "groq_api_key",
    ("ai:zen", "api_key"): "zen_api_key",
    ("ai:cloudflare", "api_token"): "cloudflare_api_token",
    ("ai:cloudflare", "account_id"): "cloudflare_account_id",
    ("ai:openrouter", "api_key"): "openrouter_api_key",
    ("ai:nara", "api_key"): "nara_api_key",
    ("ai:agentrouter", "api_key"): "agentrouter_api_key",
    ("ai:bluesminds", "api_key"): "bluesminds_api_key",
    # Legacy PayPal scope remains readable for the existing Sandbox installation.
    ("paypal", "client_id"): "paypal_client_id",
    ("paypal", "client_secret"): "paypal_client_secret",
    ("paypal", "webhook_id"): "paypal_webhook_id",
    ("paypal", "merchant_id"): "paypal_merchant_id",
    ("paypal:sandbox", "client_id"): "paypal_client_id",
    ("paypal:sandbox", "client_secret"): "paypal_client_secret",
    ("paypal:sandbox", "webhook_id"): "paypal_webhook_id",
    ("paypal:sandbox", "merchant_id"): "paypal_merchant_id",
    ("paypal:live", "client_id"): "paypal_client_id",
    ("paypal:live", "client_secret"): "paypal_client_secret",
    ("paypal:live", "webhook_id"): "paypal_webhook_id",
    ("paypal:live", "merchant_id"): "paypal_merchant_id",
    ("google_auth", "client_id"): "astra_google_client_id",
    ("google_auth", "client_secret"): "astra_google_client_secret",
    ("turnstile", "site_key"): "astra_turnstile_site_key",
    ("turnstile", "secret_key"): "astra_turnstile_secret_key",
}


PROVIDER_SETTING_MAP: dict[str, dict[str, str]] = {
    "openai-adapter": {
        "enabled": "openai_enabled",
        "model_key": "openai_model",
        "api_base_url": "openai_api_base_url",
    },
    "openai-free-adapter": {
        "enabled": "openai_enabled",
        "model_key": "openai_free_model",
        "api_base_url": "openai_api_base_url",
    },
    "anthropic-adapter": {
        "enabled": "anthropic_enabled",
        "model_key": "anthropic_model",
        "api_base_url": "anthropic_api_base_url",
    },
    "google-ai-adapter": {
        "enabled": "google_ai_enabled",
        "model_key": "google_ai_model",
        "api_base_url": "google_ai_api_base_url",
    },
    "groq-adapter": {
        "enabled": "groq_enabled",
        "model_key": "groq_model",
        "api_base_url": "groq_api_base_url",
    },
    "zen-adapter": {
        "enabled": "zen_enabled",
        "model_key": "zen_model",
        "api_base_url": "zen_api_base_url",
    },
    "cloudflare-adapter": {
        "enabled": "cloudflare_workers_ai_enabled",
        "model_key": "cloudflare_model",
        "api_base_url": "cloudflare_api_base_url",
    },
    "openrouter-adapter": {
        "enabled": "openrouter_enabled",
        "model_key": "openrouter_model",
        "api_base_url": "openrouter_api_base_url",
    },
    "nara-adapter": {
        "enabled": "nara_enabled",
        "model_key": "nara_model",
        "api_base_url": "nara_api_base_url",
    },
    "agentrouter-adapter": {
        "enabled": "agentrouter_enabled",
        "model_key": "agentrouter_model",
        "api_base_url": "agentrouter_api_base_url",
    },
    "bluesminds-adapter": {
        "enabled": "bluesminds_enabled",
        "model_key": "bluesminds_model",
        "api_base_url": "bluesminds_api_base_url",
    },
}


class SecretState(BaseModel):
    scope: str
    key: str
    configured: bool
    fingerprint: str | None = None
    status: str = "missing"
    last_test_status: str = "untested"
    last_tested_at: datetime | None = None
    last_error: str = ""
    rotation_count: int = 0


def upsert_platform_secret(
    db: Session,
    *,
    scope: str,
    key: str,
    value: str,
    kind: str,
    actor_user_id: str,
) -> PlatformSecret:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Secret value cannot be empty")
    encrypted, fingerprint = encrypt_secret({"value": cleaned})
    item = db.scalar(
        select(PlatformSecret).where(
            PlatformSecret.secret_scope == scope,
            PlatformSecret.secret_key == key,
        )
    )
    now = datetime.now(UTC)
    if item is None:
        item = PlatformSecret(
            secret_scope=scope,
            secret_key=key,
            secret_kind=kind,
            encrypted_payload=encrypted,
            secret_fingerprint=fingerprint,
            status="active",
            rotation_count=0,
            created_by_user_id=actor_user_id,
            rotated_at=now,
            secret_metadata={"plaintext_persisted": False},
        )
        db.add(item)
    else:
        if item.secret_fingerprint != fingerprint:
            item.rotation_count += 1
        item.secret_kind = kind
        item.encrypted_payload = encrypted
        item.secret_fingerprint = fingerprint
        item.status = "active"
        item.rotated_at = now
        item.created_by_user_id = actor_user_id
        item.last_test_status = "untested"
        item.last_tested_at = None
        item.last_error = ""
        item.secret_metadata = {
            **dict(item.secret_metadata or {}),
            "plaintext_persisted": False,
        }
    db.flush()
    return item


def secret_value(db: Session, scope: str, key: str) -> str | None:
    item = db.scalar(
        select(PlatformSecret).where(
            PlatformSecret.secret_scope == scope,
            PlatformSecret.secret_key == key,
            PlatformSecret.status == "active",
        )
    )
    if item is None:
        return None
    payload = decrypt_secret(item.encrypted_payload)
    value = str(payload.get("value") or "").strip()
    return value or None


def list_secret_states(db: Session) -> list[SecretState]:
    items = db.scalars(
        select(PlatformSecret).order_by(
            PlatformSecret.secret_scope,
            PlatformSecret.secret_key,
        )
    ).all()
    return [
        SecretState(
            scope=item.secret_scope,
            key=item.secret_key,
            configured=True,
            fingerprint=item.secret_fingerprint[-12:],
            status=item.status,
            last_test_status=item.last_test_status,
            last_tested_at=item.last_tested_at,
            last_error=item.last_error,
            rotation_count=item.rotation_count,
        )
        for item in items
    ]


def mark_secret_test(
    db: Session,
    *,
    scope: str,
    key: str,
    ok: bool,
    error: str = "",
) -> PlatformSecret | None:
    item = db.scalar(
        select(PlatformSecret).where(
            PlatformSecret.secret_scope == scope,
            PlatformSecret.secret_key == key,
        )
    )
    if item is None:
        return None
    item.last_test_status = "passed" if ok else "failed"
    item.last_tested_at = datetime.now(UTC)
    item.last_error = error[:1000]
    db.flush()
    return item


def setting_value(db: Session, key: str) -> dict[str, Any]:
    item = db.scalar(select(PlatformSetting).where(PlatformSetting.setting_key == key))
    return dict(item.setting_value or {}) if item else {}


def upsert_setting(
    db: Session,
    *,
    key: str,
    value: dict[str, Any],
    actor_user_id: str,
) -> PlatformSetting:
    item = db.scalar(select(PlatformSetting).where(PlatformSetting.setting_key == key))
    if item is None:
        item = PlatformSetting(
            setting_key=key,
            setting_value=value,
            updated_by_user_id=actor_user_id,
        )
        db.add(item)
    else:
        item.setting_value = value
        item.updated_by_user_id = actor_user_id
    db.flush()
    return item


def runtime_settings(
    db: Session | None = None,
    *,
    paypal_environment: str | None = None,
) -> Settings:
    base = get_settings()
    owns_session = db is None
    session = db or SessionLocal()
    try:
        updates: dict[str, Any] = {}

        commercial = setting_value(session, "commercial.runtime")
        selected_environment = (
            paypal_environment
            or str(commercial.get("paypal_environment") or base.paypal_environment)
        )
        selected_environment = "live" if selected_environment == "live" else "sandbox"

        # Non-PayPal secrets are static across environments.
        for (scope, key), field_name in SECRET_FIELD_MAP.items():
            if scope == "paypal" or scope.startswith("paypal:"):
                continue
            value = secret_value(session, scope, key)
            if value:
                updates[field_name] = value

        # PayPal Sandbox and Live credentials are isolated. Legacy `paypal/*`
        # records remain a Sandbox-only fallback so the existing installation
        # continues working without exposing or copying plaintext values.
        selected_scope = paypal_secret_scope(selected_environment)
        for key, field_name in PAYPAL_SECRET_FIELDS.items():
            value = secret_value(session, selected_scope, key)
            if not value and selected_environment == "sandbox":
                value = secret_value(session, "paypal", key)
            if value:
                updates[field_name] = value
        updates["paypal_environment"] = selected_environment

        for key in (
            "paypal_enabled",
            "astra_google_auth_enabled",
            "astra_turnstile_enabled",
            "astra_password_registration_enabled",
            "astra_require_google_identity_for_free",
            "astra_payment_require_google_identity",
            "paypal_merchant_label",
            "paypal_settlement_currency",
            "paypal_require_exact_amount",
            "paypal_require_merchant_match",
        ):
            if key in commercial:
                updates[key] = commercial[key]

        paypal_plans = setting_value(
            session, paypal_plan_setting_key(selected_environment)
        )
        if not paypal_plans and selected_environment == "sandbox":
            paypal_plans = setting_value(session, "paypal.plan_ids")
        for field_name, value in paypal_plans.items():
            if field_name.startswith("paypal_") and isinstance(value, str) and value.strip():
                updates[field_name] = value.strip()

        providers = session.scalars(select(AIProvider)).all()
        for provider in providers:
            mapping = PROVIDER_SETTING_MAP.get(provider.provider_key)
            if mapping is None:
                continue
            metadata = dict(provider.provider_metadata or {})
            owner_enabled = bool(metadata.get("owner_enabled", provider.status == "active"))
            updates[mapping["enabled"]] = owner_enabled
            if metadata.get("api_base_url"):
                updates[mapping["api_base_url"]] = str(metadata["api_base_url"]).strip()

            configured_model_key = str(
                metadata.get("default_model_key")
                or getattr(base, mapping["model_key"], "")
                or ""
            ).strip()
            model = None
            if configured_model_key:
                model = session.scalar(
                    select(AIModelCatalog).where(
                        AIModelCatalog.provider_id == provider.id,
                        AIModelCatalog.model_key == configured_model_key,
                    )
                )
            if model is None:
                model = session.scalar(
                    select(AIModelCatalog)
                    .where(AIModelCatalog.provider_id == provider.id)
                    .order_by(AIModelCatalog.updated_at.desc())
                )
            if model is not None:
                updates[mapping["model_key"]] = model.model_key
                short = provider.provider_key.removesuffix("-adapter").replace("-", "_")
                if provider.provider_key == "google-ai-adapter":
                    short = "google_ai"
                elif provider.provider_key == "cloudflare-adapter":
                    short = "cloudflare"
                elif provider.provider_key == "openai-free-adapter":
                    short = "openai_free"
                elif provider.provider_key == "openai-adapter":
                    short = "openai"
                input_field = f"{short}_input_cost_microusd_per_1k"
                output_field = f"{short}_output_cost_microusd_per_1k"
                context_field = f"{short}_context_window"
                if hasattr(base, input_field):
                    updates[input_field] = model.input_cost_microusd_per_1k
                if hasattr(base, output_field):
                    updates[output_field] = model.output_cost_microusd_per_1k
                if hasattr(base, context_field):
                    updates[context_field] = model.context_window

        routing = setting_value(session, "ai.routing")
        free_order = routing.get("free_provider_order")
        if isinstance(free_order, list) and free_order:
            updates["astra_free_provider_order"] = [str(value) for value in free_order]
        paid_primary = routing.get("paid_primary_provider")
        if isinstance(paid_primary, str) and paid_primary:
            updates["ai_primary_text_provider"] = paid_primary

        any_external = any(
            bool(updates.get(field, getattr(base, field)))
            for field in (
                "openai_enabled",
                "anthropic_enabled",
                "google_ai_enabled",
                "groq_enabled",
                "zen_enabled",
                "cloudflare_workers_ai_enabled",
                "openrouter_enabled",
                "nara_enabled",
                "agentrouter_enabled",
                "bluesminds_enabled",
            )
        )
        if any_external:
            updates["ai_external_providers_enabled"] = True
        return base.model_copy(update=updates)
    finally:
        if owns_session:
            session.close()
