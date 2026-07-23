from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_marketing_runtime_migration_contract() -> None:
    text = (ROOT / "alembic/versions/d4e5f6a7b8c9_marketing_social_creative_runtime.py").read_text(encoding="utf-8")
    assert 'revision: str = "d4e5f6a7b8c9"' in text
    assert 'down_revision: str | None = "b3c4d5e6f7a8"' in text
    for table in (
        "marketing_campaigns",
        "marketing_content_items",
        "creative_assets",
        "social_publish_requests",
    ):
        assert f'"{table}"' in text
