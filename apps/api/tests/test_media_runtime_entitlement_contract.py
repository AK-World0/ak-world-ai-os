from app.services.entitlements import (
    BACKEND_MODULES,
    PROFESSIONAL_MODULES,
    module_key_for_api_path,
)


def test_video_voice_media_professional_entitlements() -> None:
    expected = {"video_api", "voice_api", "media_api"}
    assert expected <= BACKEND_MODULES
    assert expected <= PROFESSIONAL_MODULES
    assert (
        module_key_for_api_path("/api/v1/workspaces/ak-world/video/projects")
        == "video_api"
    )
    assert (
        module_key_for_api_path("/api/v1/workspaces/ak-world/voice/projects")
        == "voice_api"
    )
    assert (
        module_key_for_api_path("/api/v1/workspaces/ak-world/media/artifacts")
        == "media_api"
    )
