from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def test_remaining_core_runtime_migration_contract() -> None:
    text = (ROOT / "alembic/versions/8c3d5e7f9a1b_remaining_core_runtime_foundation.py").read_text(encoding="utf-8")
    assert 'revision: str = "8c3d5e7f9a1b"' in text
    assert 'down_revision: str | None = "7a2f1c9e4b6d"' in text
    for table in ("core_communication_requests", "finance_records", "finance_payment_requests", "company_operating_cycles", "company_action_requests", "core_runtime_artifacts"):
        assert f'"{table}"' in text
