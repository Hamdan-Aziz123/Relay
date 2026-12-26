"""Phase 11 security review: generated permission matrix, sign-in required,
headers, and no secrets in the request log.

The matrix is built from the routes themselves: every endpoint that asks for a
permission is called by every role that lacks it, and must answer 403. A new
endpoint is covered automatically; a new *public* endpoint fails the test until
it is added to PUBLIC on purpose.
"""

import importlib
import logging
import pkgutil
import re
import uuid
from collections.abc import Callable, Iterator
from typing import Annotated, Any, get_args, get_origin, get_type_hints

from fastapi.testclient import TestClient

import app.api.routes as routes_package
from app.core.permissions import ROLE_PERMISSIONS
from app.main import create_app
from tests.helpers import invite_and_join, signup

API = "/api/v1"

# Endpoints anyone may call without signing in. Keep this list short and reviewed.
PUBLIC = {
    "GET /api/v1/health",
    "GET /api/v1/health/dependencies",
    "GET /api/v1/auth/csrf",
    "POST /api/v1/auth/signup",
    "POST /api/v1/auth/login",
    "POST /api/v1/auth/logout",
    "POST /api/v1/auth/password/forgot",
    "POST /api/v1/auth/password/reset",
    "POST /api/v1/auth/verify-email",
    "GET /api/v1/invitations/{token}",
    "POST /api/v1/invitations/{token}/accept",
    "GET /api/v1/public/forms/{slug}",
    "POST /api/v1/public/forms/{slug}/inquiries",
}


def _endpoints() -> list[tuple[str, Any]]:
    """Every endpoint as (full path, route), read from each route module's own
    APIRouter (`app/api/routes/*.py`). This avoids FastAPI internals that change
    between versions (how included routers are stored)."""
    found: list[tuple[str, Any]] = []
    for module_info in pkgutil.iter_modules(routes_package.__path__):
        module = importlib.import_module(f"{routes_package.__name__}.{module_info.name}")
        router = getattr(module, "router", None)
        for route in getattr(router, "routes", []):
            if getattr(route, "methods", None) and getattr(route, "endpoint", None):
                found.append((API + route.path, route))
    return found


def _routes() -> list[tuple[str, Any]]:
    found = _endpoints()
    # Cross-check with the app's OpenAPI document: nothing may be missed.
    documented = {
        f"{method.upper()} {path}"
        for path, operations in create_app().openapi()["paths"].items()
        for method in operations
    }
    walked = {f"{m} {p}" for p, r in found for m in r.methods - {"HEAD", "OPTIONS"}}
    assert documented <= walked, (sorted(documented - walked)[:10], len(found))
    assert len(found) > 100
    return found


def _permissions(route: Any) -> set[str]:
    """Permissions the endpoint asks for: `Annotated[..., Depends(require("x"))]`
    parameters, read from its type hints (works on any FastAPI version)."""
    found: set[str] = set()
    hints = get_type_hints(route.endpoint, include_extras=True)
    for hint in hints.values():
        if get_origin(hint) is not Annotated:
            continue
        for extra in get_args(hint)[1:]:
            permission = getattr(getattr(extra, "dependency", None), "required_permission", None)
            if permission:
                found.add(permission)
    return found


def _calls(full_path: str, route: Any) -> Iterator[tuple[str, str]]:
    path = re.sub(r"\{[^}]+\}", lambda _: str(uuid.uuid4()), full_path)
    for method in sorted(route.methods - {"HEAD", "OPTIONS"}):
        yield method, path


def _send(client: TestClient, method: str, path: str) -> Any:
    if method in ("POST", "PUT", "PATCH"):
        return client.request(method, path, json={})
    return client.request(method, path)


def test_every_private_endpoint_needs_sign_in(make_client: Callable[[], TestClient]) -> None:
    anonymous = make_client()  # has a CSRF token, but no session
    checked = 0
    for full_path, route in _routes():
        for method, path in _calls(full_path, route):
            if f"{method} {full_path}" in PUBLIC:
                continue
            response = _send(anonymous, method, path)
            assert response.status_code == 401, f"{method} {full_path} → {response.status_code}"
            checked += 1
    assert checked > 100  # the whole API, not a handful


def test_public_list_is_exact() -> None:
    names = {f"{m} {p}" for p, r in _routes() for m in r.methods - {"HEAD", "OPTIONS"}}
    assert names >= PUBLIC, sorted(PUBLIC - names)  # no stale entries


def test_permission_matrix(make_client: Callable[[], TestClient]) -> None:
    owner = make_client()
    signup(owner)
    # A custom role with a single permission is the strictest case.
    viewer_role = owner.post(
        f"{API}/roles", json={"name": "Lead Viewer", "permissions": {"leads.view": "assigned"}}
    )
    assert viewer_role.status_code == 201, viewer_role.text
    viewer_key = next(r["key"] for r in viewer_role.json()["roles"] if r["name"] == "Lead Viewer")
    browsers: dict[str, tuple[TestClient, dict[str, str]]] = {
        "owner": (owner, ROLE_PERMISSIONS["owner"])
    }
    for key, email in (
        ("admin", "sana@skylinerealty.pk"),
        ("sales_manager", "omar@skylinerealty.pk"),
        ("sales_agent", "bilal@skylinerealty.pk"),
        (viewer_key, "zoya@skylinerealty.pk"),
    ):
        browser = make_client()
        invite_and_join(owner, browser, email, key, email.split("@")[0].title())
        permissions = browser.get(f"{API}/auth/me").json()["permissions"]
        browsers[key] = (browser, permissions)

    checked = 0
    for full_path, route in _routes():
        required = _permissions(route)
        if not required:
            continue
        for role, (browser, permissions) in browsers.items():
            if all(p in permissions for p in required):
                continue
            for method, path in _calls(full_path, route):
                response = _send(browser, method, path)
                assert response.status_code == 403, (
                    f"{role}: {method} {full_path} → {response.status_code} {response.text[:120]}"
                )
                checked += 1
    assert checked > 50


def test_security_headers(make_client: Callable[[], TestClient]) -> None:
    client = make_client()
    response = client.get(f"{API}/health")
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["x-frame-options"] == "DENY"
    assert response.headers["referrer-policy"] == "no-referrer"
    assert "default-src 'none'" in response.headers["content-security-policy"]
    assert response.headers["cache-control"] == "no-store"
    assert "strict-transport-security" not in response.headers  # only in production


def test_request_log_never_contains_tokens(make_client: Callable[[], TestClient]) -> None:
    client = make_client()
    secret = "s3cretInvitationToken0123456789abcdef"  # noqa: S105 - a fake token
    # Our own handler on the request logger: the app replaces the root handlers,
    # tests run with LOG_LEVEL=WARNING (INFO is switched on just here), and an
    # earlier Alembic run may have disabled existing loggers.
    lines: list[str] = []

    class Collect(logging.Handler):
        def emit(self, record: logging.LogRecord) -> None:
            lines.append(record.getMessage())

    request_logger = logging.getLogger("relay.request")
    handler, previous, was_disabled = Collect(), request_logger.level, request_logger.disabled
    request_logger.addHandler(handler)
    request_logger.setLevel(logging.INFO)
    request_logger.disabled = False
    try:
        client.get(f"{API}/invitations/{secret}")
    finally:
        request_logger.removeHandler(handler)
        request_logger.setLevel(previous)
        request_logger.disabled = was_disabled
    assert any("/invitations/***" in line for line in lines), lines
    assert not any(secret in line for line in lines)
