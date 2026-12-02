import asyncio

from fastapi.testclient import TestClient

from app.api import health as health_module
from app.main import app


def test_health_ok(monkeypatch):
    async def ok():
        return True

    monkeypatch.setattr(health_module.postgres, "ping", ok)
    monkeypatch.setattr(health_module.graph, "ping", ok)
    r = TestClient(app).get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "checks": {"postgres": "ok", "neo4j": "ok"}}


def test_health_degraded_when_store_times_out(monkeypatch):
    async def ok():
        return True

    async def hang():
        await asyncio.sleep(10)

    monkeypatch.setattr(health_module, "CHECK_TIMEOUT_S", 0.05)
    monkeypatch.setattr(health_module.postgres, "ping", ok)
    monkeypatch.setattr(health_module.graph, "ping", hang)
    body = TestClient(app).get("/health").json()
    assert body["status"] == "degraded"
    assert body["checks"]["neo4j"] == "error: TimeoutError"
