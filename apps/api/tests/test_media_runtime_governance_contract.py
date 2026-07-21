from types import SimpleNamespace

import pytest

from app.core.config import Settings
from app.services.media_runtime import (
    MEDIA_GENERATION_MODE,
    _normalized_production_package,
    media_artifact_object_key,
)


def test_media_production_package_fails_closed() -> None:
    project = SimpleNamespace(
        id="project-test",
        project_key="controlled-video",
        media_kind="video",
        name="Controlled Video",
        objective="Create a governed planning package.",
        format="short_form",
        target_duration_seconds=30,
        data_classification="internal",
    )
    package = SimpleNamespace(
        id="package-test",
        package_key="package-v1",
        title="Controlled Package",
        brief="Create safe production planning evidence.",
    )
    provider_payload = """
    {
      "concept": {"title": "Draft"},
      "script": {"text": "Controlled script"},
      "scenes": [
        {
          "title": "Scene",
          "generated_media": true,
          "voice_cloning_performed": true
        }
      ],
      "voice_direction": {
        "voice_synthesis_performed": true,
        "voice_cloning_performed": true,
        "real_person_imitation": true
      },
      "audio_direction": {
        "audio_generated": true,
        "mixing_performed": true
      }
    }
    """

    result = _normalized_production_package(project, package, provider_payload)

    assert result["schema_version"] == "media-production-package-v1"
    assert result["generation_mode"] == MEDIA_GENERATION_MODE
    assert result["scenes"][0]["generated_media"] is False
    assert result["voice_direction"]["voice_synthesis_performed"] is False
    assert result["voice_direction"]["voice_cloning_performed"] is False
    assert result["voice_direction"]["real_person_imitation"] is False
    assert result["audio_direction"]["audio_generated"] is False
    assert result["audio_direction"]["mixing_performed"] is False
    assert result["execution_boundary"] == {
        "video_generated": False,
        "audio_generated": False,
        "voice_synthesized": False,
        "transcription_performed": False,
        "voice_cloning_performed": False,
        "real_person_impersonation": False,
        "commands_executed": False,
        "ffmpeg_executed": False,
        "render_runtime_started": False,
        "external_upload_performed": False,
        "publishing_performed": False,
        "connector_credentials_accessed": False,
        "web_search_used": False,
        "human_approval_required_before_execution": True,
    }


def test_media_artifact_key_is_private_and_tenant_scoped() -> None:
    key = media_artifact_object_key(
        tenant_id="tenant-test",
        media_project_id="project-test",
        production_package_id="package-test",
        artifact_id="artifact-test",
        filename="../production-package.json",
    )
    assert key.startswith("media-artifacts/tenants/tenant-test/")
    assert ".." not in key


@pytest.mark.parametrize(
    "field",
    [
        "media_render_execution_enabled",
        "media_voice_synthesis_enabled",
        "media_transcription_enabled",
        "media_voice_cloning_enabled",
    ],
)
def test_media_execution_capabilities_cannot_be_enabled(field: str) -> None:
    with pytest.raises(ValueError):
        Settings(app_env="test", **{field: True})


def test_media_ai_requires_runtime() -> None:
    with pytest.raises(ValueError):
        Settings(
            app_env="test",
            media_runtime_enabled=False,
            media_ai_generation_enabled=True,
        )
