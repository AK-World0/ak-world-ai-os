from app.api.routes import media_runtime
from app.core.config import get_settings
from app.core.database import Base
from app.models import MediaArtifact, MediaProductionPackage, MediaProject, MediaRenderRequest
from app.services.ai_gateway import SAFE_TASK_TYPES
from app.services.job_runtime import SAFE_HANDLER_KEYS


def test_media_runtime_foundation_contract() -> None:
    settings = get_settings()
    assert settings.media_runtime_enabled is False
    assert settings.media_ai_generation_enabled is False
    assert settings.media_render_execution_enabled is False
    assert settings.media_voice_synthesis_enabled is False
    assert settings.media_transcription_enabled is False
    assert settings.media_voice_cloning_enabled is False

    assert {
        "media_projects",
        "media_production_packages",
        "media_artifacts",
        "media_render_requests",
    } <= set(Base.metadata.tables)

    assert MediaProject.__tablename__ == "media_projects"
    assert MediaProductionPackage.__tablename__ == "media_production_packages"
    assert MediaArtifact.__tablename__ == "media_artifacts"
    assert MediaRenderRequest.__tablename__ == "media_render_requests"
    assert MediaRenderRequest.__table__.c.execution_enabled.default.arg is False

    assert "text.media_production_package" in SAFE_TASK_TYPES
    assert "media.generate_production_package" in SAFE_HANDLER_KEYS
    assert not any(value.startswith("media.render") for value in SAFE_HANDLER_KEYS)
    assert not any(value.startswith("media.synthesize") for value in SAFE_HANDLER_KEYS)
    assert not any(value.startswith("media.transcribe") for value in SAFE_HANDLER_KEYS)

    assert media_runtime.video_router is not None
    assert media_runtime.voice_router is not None
    assert media_runtime.media_router is not None
