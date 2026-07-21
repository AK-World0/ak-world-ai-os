from app.services.entitlements import PROFESSIONAL_MODULES, module_key_for_api_path


def test_professional_plan_marketing_runtime_entitlements() -> None:
    assert "marketing_api" in PROFESSIONAL_MODULES
    assert "social_api" in PROFESSIONAL_MODULES
    assert "creative_api" in PROFESSIONAL_MODULES
    assert module_key_for_api_path("/api/v1/workspaces/ak-world/marketing/campaigns") == "marketing_api"
    assert module_key_for_api_path("/api/v1/workspaces/ak-world/social/publish-requests") == "social_api"
    assert module_key_for_api_path("/api/v1/workspaces/ak-world/creative/artifacts") == "creative_api"
