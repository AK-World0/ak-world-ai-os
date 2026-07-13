from __future__ import annotations

import os
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

TEST_DB = Path(__file__).resolve().parent / "test_api.db"
os.environ["APP_ENV"] = "test"
os.environ["DATABASE_URL"] = f"sqlite:///{TEST_DB}"
os.environ["JWT_SECRET"] = "test-secret-that-is-long-enough-for-local-tests-only"
os.environ["INTEGRATION_SECRET_KEY"] = "test-integration-secret-that-is-long-enough"
os.environ["BRAIN_STORAGE_ROOT"] = str(Path(__file__).resolve().parent / "test_brain_storage")

from app.core.config import get_settings  # noqa: E402
get_settings.cache_clear()

from app.core.database import Base, SessionLocal, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.bootstrap import bootstrap_tenant_001  # noqa: E402


@pytest.fixture(autouse=True)
def clean_database() -> None:
    import shutil
    shutil.rmtree(Path(os.environ["BRAIN_STORAGE_ROOT"]), ignore_errors=True)
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        bootstrap_tenant_001(
            db,
            admin_email="owner@example.com",
            admin_password="Strong-Test-Password-123!",
            admin_name="AK World Owner",
        )
    yield


@pytest.fixture
def client() -> TestClient:
    with TestClient(app) as test_client:
        yield test_client


@pytest.fixture
def auth_headers(client: TestClient) -> dict[str, str]:
    response = client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.com", "password": "Strong-Test-Password-123!"},
    )
    assert response.status_code == 200, response.text
    token = response.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}
