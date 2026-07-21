from pathlib import Path


def test_builder_runtime_migration_contract() -> None:
    source = Path(
        "alembic/versions/b3c4d5e6f7a8_builder_runtime_foundation.py"
    ).read_text(encoding="utf-8")

    assert 'revision: str = "b3c4d5e6f7a8"' in source
    assert 'down_revision: Union[str, None] = "a2b3c4d5e6f7"' in source

    for table in (
        "builder_projects",
        "builder_revisions",
        "builder_artifacts",
    ):
        assert f'"{table}"' in source

    for boundary in (
        "builder_project_id",
        "ai_execution_id",
        "job_run_id",
        "artifact_metadata",
    ):
        assert f'"{boundary}"' in source
