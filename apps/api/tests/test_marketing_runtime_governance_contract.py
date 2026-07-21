from app.core.config import Settings
from app.services.ai_gateway import SAFE_TASK_TYPES
from app.services.job_runtime import SAFE_HANDLER_KEYS


def test_marketing_runtime_governance_registry() -> None:
    assert "text.marketing_content_package" in SAFE_TASK_TYPES
    assert "marketing.generate_content_package" in SAFE_HANDLER_KEYS


def test_marketing_ai_requires_runtime_and_external_provider() -> None:
    try:
        Settings(app_env="test", marketing_ai_generation_enabled=True)
    except ValueError:
        pass
    else:
        raise AssertionError("Marketing AI must fail closed without runtime and external provider")


def test_social_outbound_publish_cannot_be_enabled_in_foundation() -> None:
    try:
        Settings(app_env="test", social_outbound_publish_enabled=True)
    except ValueError:
        pass
    else:
        raise AssertionError("Social outbound publishing must fail closed in this foundation")
