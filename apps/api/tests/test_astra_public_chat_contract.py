from __future__ import annotations

from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def read(relative: str) -> str:
    return (ROOT / relative).read_text(encoding="utf-8")


def test_astra_plans_are_hidden_from_business_os_public_catalog() -> None:
    source = read("app/services/entitlements.py")
    for code in ("astra_free", "astra_pro", "astra_max"):
        assert f'"{code}"' in source
    assert '"is_public": False' in source
    assert '"intelligence": "ai_api"' in source


def test_astra_conversation_turns_use_rolling_commercial_policy_not_legacy_monthly_counter() -> None:
    source = read("app/core/dependencies.py")
    route = read("app/api/routes/intelligence.py")
    assert 'is_conversation_turn = (' in source
    assert 'str(plan_code or "").startswith("astra_")' in source
    assert 'use_legacy_ai_quota' in source
    assert 'ensure_request_available(' in route
    assert 'astra_usage_category' in route


def test_guest_chat_reuses_governed_gateway_with_atomic_one_turn_reservation() -> None:
    route = read("app/api/routes/astra.py")
    model = read("app/models/astra.py")
    migration = read("alembic/versions/9d4e6f7a8b9c_astra_public_chat_foundation.py")
    assert "execute_safe_text_analysis(" in route
    assert 'task_type="text.safe_analysis"' in route
    assert "request_cost_ceiling_microusd=settings.astra_guest_max_request_cost_microusd" in route
    assert "ensure_astra_guest_tenant(db)" in route
    assert "except IntegrityError" in route
    assert 'UniqueConstraint("guest_key_hash", "usage_day"' in model
    assert 'UniqueConstraint("ip_hash", "usage_day"' in model
    assert 'sa.UniqueConstraint("guest_key_hash", "usage_day"' in migration
    assert 'sa.UniqueConstraint("ip_hash", "usage_day"' in migration


def test_google_identity_and_connector_scopes_stay_separate() -> None:
    source = read("app/api/routes/astra.py")
    assert '"scope": "openid email profile"' in source
    assert "gmail.readonly" not in source
    assert "calendar.readonly" not in source
    assert 'expected_type="astra_oauth_state"' in source


def test_business_os_sso_is_one_time_and_rejects_astra_personal_targets() -> None:
    source = read("app/api/routes/astra.py")
    assert "AstraSsoTicket" in source
    assert 'expected_type="astra_business_sso"' in source
    assert "row.used_at is not None" in source
    assert "subscription[1].code in ASTRA_PLAN_CODES" in source
    assert "row.used_at = now" in source


def test_astra_routes_keep_external_actions_disabled() -> None:
    source = read("app/api/routes/astra.py")
    assert '"external_actions_requested": False' in source
    assert 'metadata={"external_actions": False}' in source
