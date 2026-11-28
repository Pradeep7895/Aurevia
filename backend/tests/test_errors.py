from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.errors import AppError


def _add_test_routes(app: FastAPI) -> None:
    @app.get("/_test/app-error")
    async def raise_app_error() -> None:
        raise AppError("ROOM_UNAVAILABLE", "Room is no longer available", 409)

    @app.get("/_test/boom")
    async def raise_unhandled() -> None:
        raise RuntimeError("secret internal detail")

    @app.get("/_test/validate")
    async def validate(nights: int) -> dict[str, int]:
        return {"nights": nights}


def test_app_error_shape(app: FastAPI, client: TestClient) -> None:
    _add_test_routes(app)
    res = client.get("/_test/app-error")
    assert res.status_code == 409
    assert res.json() == {
        "error": {"code": "ROOM_UNAVAILABLE", "message": "Room is no longer available"}
    }


def test_not_found_shape(client: TestClient) -> None:
    res = client.get("/api/v1/does-not-exist")
    assert res.status_code == 404
    assert res.json()["error"]["code"] == "NOT_FOUND"


def test_validation_error_shape(app: FastAPI, client: TestClient) -> None:
    _add_test_routes(app)
    res = client.get("/_test/validate?nights=abc")
    assert res.status_code == 422
    err = res.json()["error"]
    assert err["code"] == "VALIDATION_ERROR"
    assert err["details"][0]["loc"] == ["query", "nights"]


def test_unhandled_error_hides_details(app: FastAPI, client: TestClient) -> None:
    _add_test_routes(app)
    res = client.get("/_test/boom")
    assert res.status_code == 500
    assert res.json()["error"]["code"] == "INTERNAL_ERROR"
    assert "secret" not in res.text


def test_request_id_is_echoed(client: TestClient) -> None:
    res = client.get("/api/v1/does-not-exist", headers={"X-Request-ID": "abc123"})
    assert res.headers["X-Request-ID"] == "abc123"
