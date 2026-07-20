from __future__ import annotations

from pathlib import Path


def test_research_workspace_migration_is_chained_to_current_head() -> None:
    root = Path(__file__).resolve().parents[3]
    migration = (
        root
        / "apps"
        / "api"
        / "alembic"
        / "versions"
        / "a2b3c4d5e6f7_research_workspace_ai_ceo_core.py"
    ).read_text(encoding="utf-8")

    assert 'revision: str = "a2b3c4d5e6f7"' in migration
    assert 'down_revision: Union[str, None] = "91a2b3c4d5e6"' in migration
    assert '"ai_workspace_conversations"' in migration
    assert '"research_sessions"' in migration
    assert '"research_sources"' in migration
    assert '"research_citations"' in migration
    assert '"executive_observations"' in migration
    assert '"executive_plans"' in migration
