from __future__ import annotations

from app.schemas.developer_api import DeveloperAPIKeyCreate
from app.services.developer_api import generate_api_key_secret, hash_api_key
from app.services.intelligence_orchestrator import detect_capability, execution_scope_for


def test_api_key_secret_is_ak_world_branded_and_hashable() -> None:
    secret, prefix, digest = generate_api_key_secret()
    assert secret.startswith(("ak_test_", "ak_live_"))
    assert prefix == secret[:20]
    assert digest == hash_api_key(secret)
    assert secret not in digest
    assert len(digest) == 64


def test_developer_scope_validation_rejects_unknown_scope() -> None:
    try:
        DeveloperAPIKeyCreate(name="Bad scope", scopes=["root.everything"])
    except ValueError as exc:
        assert "Unsupported developer API scopes" in str(exc)
    else:
        raise AssertionError("Unknown developer API scope should fail validation")


def test_capability_detection_routes_builder_and_media_intents() -> None:
    assert detect_capability("Build me a premium ecommerce website", "auto") == "website_builder"
    assert detect_capability("Create a SaaS software backend", "auto") == "software_builder"
    assert detect_capability("Make a product launch video", "auto") == "video"
    assert detect_capability("Research competitor pricing", "auto") == "research"
    assert detect_capability("Hello, help me think", "auto") == "chat"


def test_explicit_capability_overrides_auto_detection() -> None:
    assert detect_capability("Build me a website", "chat") == "chat"


def test_unconnected_capabilities_are_truthfully_scoped() -> None:
    assert execution_scope_for("chat") == "text_response"
    assert execution_scope_for("website_builder") == "builder_planning_until_isolated_build_runtime"
    assert execution_scope_for("video") == "media_planning_until_capability_provider"
