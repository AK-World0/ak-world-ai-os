from pathlib import Path
from types import SimpleNamespace

from app.core.database import Base
from app.services.marketing_runtime import (
    MARKETING_GENERATION_MODE,
    _normalized_content_package,
    marketing_artifact_object_key,
)


def test_marketing_runtime_persistence_and_routes_contract() -> None:
    assert {
        "marketing_campaigns",
        "marketing_content_items",
        "creative_assets",
        "social_publish_requests",
    } <= set(Base.metadata.tables)

    route_source = Path("app/api/routes/marketing_runtime.py").read_text(encoding="utf-8")
    central_router = Path("app/api/router.py").read_text(encoding="utf-8")
    for path in (
        'marketing_router = APIRouter(prefix="/workspaces/{workspace}/marketing"',
        'social_router = APIRouter(prefix="/workspaces/{workspace}/social"',
        'creative_router = APIRouter(prefix="/workspaces/{workspace}/creative"',
        '@marketing_router.post("/campaigns/{campaign_id}/generate"',
        '@social_router.post("/publish-requests"',
        '@creative_router.get("/artifacts/{artifact_id}/download"',
    ):
        assert path in route_source
    assert "api_router.include_router(marketing_runtime.marketing_router)" in central_router
    assert "api_router.include_router(marketing_runtime.social_router)" in central_router
    assert "api_router.include_router(marketing_runtime.creative_router)" in central_router


def test_private_marketing_artifact_key_contract() -> None:
    key = marketing_artifact_object_key(
        tenant_id="tenant-1",
        campaign_id="campaign-1",
        content_item_id="content-1",
        artifact_id="artifact-1",
        filename="../content-package.json",
    )
    assert key.startswith("marketing-artifacts/tenants/tenant-1/campaigns/campaign-1/")
    assert key.endswith("/content-package.json")
    assert ".." not in key
    assert MARKETING_GENERATION_MODE == "content_package_v1"


def test_content_package_normalization_keeps_external_boundaries_closed() -> None:
    campaign = SimpleNamespace(
        id="campaign-1",
        campaign_key="controlled-campaign",
        name="Controlled Campaign",
        objective="Create a governed marketing plan.",
        audience={"segment": "business owners"},
        channels=["linkedin"],
        data_classification="internal",
    )
    item = SimpleNamespace(
        id="content-1",
        content_key="launch-plan",
        content_type="campaign_plan",
        title="Launch Plan",
        brief="Create a safe launch plan.",
        primary_channel="linkedin",
    )
    package = _normalized_content_package(
        campaign,
        item,
        (
            '{"strategy":{"goal":"awareness"},'
            '"content_variants":[{"channel":"linkedin","headline":"Plan",'
            '"copy":"Draft copy","call_to_action":"Review",'
            '"generated_media":true,"publish_ready":true}],'
            '"creative_direction":{"format":"static"},'
            '"compliance_checklist":["human review"]}'
        ),
    )
    assert package["schema_version"] == "marketing-content-package-v1"
    assert package["content_variants"][0]["generated_media"] is False
    assert package["content_variants"][0]["publish_ready"] is False
    assert package["publishing_boundary"] == {
        "external_publish_performed": False,
        "social_account_write": False,
        "connector_credentials_accessed": False,
        "email_sent": False,
        "ad_spend_committed": False,
        "image_generated": False,
        "video_generated": False,
        "web_search_used": False,
        "human_approval_required_before_publish": True,
    }
