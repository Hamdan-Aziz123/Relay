"""Every error must use the same JSON shape and carry a request ID."""

from fastapi import FastAPI
from fastapi.testclient import TestClient
from pydantic import BaseModel

from app.core.config import get_settings
from app.core.errors import AppError
from app.main import create_app


class Item(BaseModel):
    name: str
    quantity: int


def make_app_with_test_routes() -> FastAPI:
    get_settings.cache_clear()
    app = create_app()

    @app.post("/test/items")
    def create_item(item: Item) -> Item:
        return item

    @app.get("/test/app-error")
    def app_error() -> None:
        raise AppError("LEAD_NOT_FOUND", "Lead not found.", status_code=404)

    @app.get("/test/crash")
    def crash() -> None:
        raise RuntimeError("database password is hunter2")  # must never reach the user

    return app


def test_unknown_route_uses_standard_error_shape(client: TestClient) -> None:
    response = client.get("/api/v1/does-not-exist")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "NOT_FOUND"
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_validation_error_lists_fields() -> None:
    with TestClient(make_app_with_test_routes()) as client:
        response = client.post("/test/items", json={"name": "Flat", "quantity": "many"})
    assert response.status_code == 422
    error = response.json()["error"]
    assert error["code"] == "VALIDATION_ERROR"
    assert "quantity" in error["fields"]


def test_app_error_keeps_code_and_status() -> None:
    with TestClient(make_app_with_test_routes()) as client:
        response = client.get("/test/app-error")
    assert response.status_code == 404
    assert response.json()["error"]["code"] == "LEAD_NOT_FOUND"


def test_unexpected_error_hides_details() -> None:
    with TestClient(make_app_with_test_routes(), raise_server_exceptions=False) as client:
        response = client.get("/test/crash")
    assert response.status_code == 500
    error = response.json()["error"]
    assert error["code"] == "INTERNAL_ERROR"
    assert "hunter2" not in response.text
    assert error["request_id"] == response.headers["X-Request-ID"]


def test_request_id_is_reused_when_safe(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "abc123"})
    assert response.headers["X-Request-ID"] == "abc123"


def test_unsafe_request_id_is_replaced(client: TestClient) -> None:
    response = client.get("/api/v1/health", headers={"X-Request-ID": "bad id\nInjected: yes"})
    assert response.headers["X-Request-ID"] != "bad id\nInjected: yes"
    assert response.headers["X-Request-ID"].isalnum()
