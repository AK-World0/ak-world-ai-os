from app.services.entitlements import BACKEND_MODULES, BUSINESS_MODULES, PROFESSIONAL_MODULES, module_key_for_api_path


def test_remaining_core_runtime_entitlements() -> None:
    assert {"communication_api", "finance_api", "autonomous_company_api"} <= BACKEND_MODULES
    assert {"communication_api", "finance_api"} <= PROFESSIONAL_MODULES
    assert "autonomous_company_api" in BUSINESS_MODULES
    assert module_key_for_api_path("/api/v1/workspaces/ak-world/communication/requests") == "communication_api"
    assert module_key_for_api_path("/api/v1/workspaces/ak-world/finance-runtime/records") == "finance_api"
    assert module_key_for_api_path("/api/v1/workspaces/ak-world/company-runtime/cycles") == "autonomous_company_api"
