from typing import Any

import pytest
from fastapi.testclient import TestClient

from app.main import create_app
from app.services import health


def _patch_checks(
    monkeypatch: pytest.MonkeyPatch, db: str, redis: str, ext: dict[str, bool] | None = None
) -> None:
    async def fake_db(_: Any) -> str:
        return db

    async def fake_redis(_: Any) -> str:
        return redis

    async def fake_ext(_: Any) -> dict[str, bool]:
        return ext or {"postgis": True, "vector": True, "btree_gist": True}

    monkeypatch.setattr(health, "check_db", fake_db)
    monkeypatch.setattr(health, "check_redis", fake_redis)
    monkeypatch.setattr(health, "check_db_extensions", fake_ext)


def test_health_ok(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_checks(monkeypatch, db="ok", redis="ok")
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["db"] == "ok"
    assert body["redis"] == "ok"
    assert body["extensions"]["postgis"] is True


def test_health_degraded_returns_503(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    _patch_checks(monkeypatch, db="error", redis="ok")
    res = client.get("/api/v1/health")
    assert res.status_code == 503
    assert res.json()["status"] == "degraded"
    assert res.json()["extensions"] == {}


@pytest.mark.integration
def test_health_against_real_services() -> None:
    """Runs only with RUN_INTEGRATION=1 and Postgres/Redis reachable (CI, docker compose)."""
    with TestClient(create_app()) as client:  # context manager runs lifespan
        res = client.get("/api/v1/health")
    assert res.status_code == 200, res.text
    body = res.json()
    assert body["db"] == "ok"
    assert body["redis"] == "ok"
    assert all(body["extensions"].values()), body["extensions"]
