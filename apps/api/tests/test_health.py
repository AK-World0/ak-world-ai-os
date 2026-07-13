from app.api.routes import health as health_module
from app.schemas.common import HealthDependency


def test_health(client):
    response = client.get("/api/v1/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_liveness_alias(client):
    response = client.get("/api/v1/health/live")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_readiness_returns_dependency_evidence(client, monkeypatch):
    healthy = lambda name: HealthDependency(name=name, status="ok", latency_ms=0.1, detail="test")
    monkeypatch.setattr(health_module, "_check_database", lambda: "ok")
    monkeypatch.setattr(health_module, "_check_redis", lambda: "ok")
    monkeypatch.setattr(health_module, "_check_storage", lambda: "ok")
    monkeypatch.setattr(health_module, "_check_malware_scanner", lambda: "ok")
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] == "ready"
    assert set(payload["dependencies"]) == {"database", "redis", "storage", "malware_scanner"}


def test_readiness_returns_503_when_dependency_fails(client, monkeypatch):
    monkeypatch.setattr(health_module, "_check_database", lambda: "ok")
    monkeypatch.setattr(health_module, "_check_redis", lambda: (_ for _ in ()).throw(RuntimeError("down")))
    monkeypatch.setattr(health_module, "_check_storage", lambda: "ok")
    monkeypatch.setattr(health_module, "_check_malware_scanner", lambda: "ok")
    response = client.get("/api/v1/health/ready")
    assert response.status_code == 503
    assert response.json()["status"] == "not_ready"
    assert response.json()["dependencies"]["redis"]["status"] == "error"
