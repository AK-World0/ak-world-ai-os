from pathlib import Path

from app.services.entitlements import (
    BUSINESS_MODULES,
    module_key_for_api_path,
)


def test_builder_api_entitlements_are_business_scoped() -> None:
    assert "website_builder_api" in BUSINESS_MODULES
    assert "software_builder_api" in BUSINESS_MODULES

    assert (
        module_key_for_api_path(
            "/api/v1/workspaces/ak-world/builders/website/projects"
        )
        == "website_builder_api"
    )
    assert (
        module_key_for_api_path(
            "/api/v1/workspaces/ak-world/builders/software/projects"
        )
        == "software_builder_api"
    )


def test_builder_routes_are_tenant_and_permission_scoped() -> None:
    source = Path("app/api/routes/builders.py").read_text(encoding="utf-8")
    assert 'require_permission("projects.view")' in source
    assert 'require_permission("projects.manage")' in source
    assert "BuilderProject.tenant_id == tenant_id" in source
    assert "artifact_storage_private=True" in source
