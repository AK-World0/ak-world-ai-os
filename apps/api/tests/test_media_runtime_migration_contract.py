from pathlib import Path


def test_video_voice_runtime_migration_contract() -> None:
    source = Path(
        "alembic/versions/7a2f1c9e4b6d_video_voice_runtime_foundation.py"
    ).read_text(encoding="utf-8")

    assert 'revision: str = "7a2f1c9e4b6d"' in source
    assert 'down_revision: str | None = "d4e5f6a7b8c9"' in source

    for table in (
        "media_projects",
        "media_production_packages",
        "media_artifacts",
        "media_render_requests",
    ):
        assert f'"{table}"' in source
