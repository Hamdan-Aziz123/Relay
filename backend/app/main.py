"""Relay API — application entry point.

`create_app()` builds the FastAPI application:
1. logging is configured,
2. a middleware gives every request an ID and logs how long it took,
3. CORS rules decide which browser origins may call the API,
4. state-changing requests must carry the CSRF token (see below),
5. one error format is registered for every kind of error,
6. all routes are mounted under /api/v1.

CSRF ("cross-site request forgery") protection
    A malicious site could make your browser send a POST to Relay with your
    session cookie attached. To prevent it, every POST/PUT/PATCH/DELETE must
    include an `X-CSRF-Token` header equal to the `relay_csrf` cookie. Other
    sites can't read our cookies, so they can't produce the header ("double
    submit cookie"). The session cookie is also SameSite=Lax, a second layer.
    Public endpoints used by the website inquiry form (/public/...) are exempt.

Run locally:  uvicorn app.main:app --reload   (Docker Compose does this for you)
API docs:     http://localhost:8000/api/v1/docs
"""

import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.router import api_router
from app.core.config import get_settings
from app.core.errors import error_body, handle_unexpected_error, register_error_handlers
from app.core.logging import configure_logging, request_id_var
from app.core.security import tokens_match

API_PREFIX = "/api/v1"
UNSAFE_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
CSRF_EXEMPT_PREFIXES = (f"{API_PREFIX}/public/",)
logger = logging.getLogger("relay.request")


def create_app() -> FastAPI:
    settings = get_settings()
    configure_logging(settings.log_level)

    app = FastAPI(
        title="Relay API",
        version=settings.app_version,
        description="AI Sales & Customer Engagement Platform",
        openapi_url=f"{API_PREFIX}/openapi.json",
        docs_url=f"{API_PREFIX}/docs",
        redoc_url=None,
    )

    # Registered first, so it runs *inside* request_context (errors get an ID).
    @app.middleware("http")
    async def csrf_protection(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        path = request.url.path
        if (
            request.method in UNSAFE_METHODS
            and path.startswith(API_PREFIX)
            and not path.startswith(CSRF_EXEMPT_PREFIXES)
        ):
            cookie = request.cookies.get(settings.csrf_cookie_name, "")
            header = request.headers.get("x-csrf-token", "")
            if not cookie or not header or not tokens_match(cookie, header):
                return JSONResponse(
                    status_code=403,
                    content=error_body(
                        "CSRF_FAILED", "Your session check failed. Refresh the page and try again."
                    ),
                )
        return await call_next(request)

    @app.middleware("http")
    async def request_context(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        # Reuse the caller's ID if it looks safe, otherwise make a new short one.
        incoming = request.headers.get("x-request-id", "")
        request_id = (
            incoming if incoming.isalnum() and len(incoming) <= 64 else uuid.uuid4().hex[:12]
        )
        token = request_id_var.set(request_id)
        started = time.perf_counter()
        try:
            try:
                response = await call_next(request)
            except Exception as exc:
                # Unexpected crash: answer with the standard error shape (and the
                # request ID) instead of a bare "Internal Server Error" page.
                response = await handle_unexpected_error(request, exc)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            duration_ms = round((time.perf_counter() - started) * 1000)
            logger.info("%s %s (%d ms)", request.method, request.url.path, duration_ms)
            request_id_var.reset(token)

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,  # needed for the session cookie from Phase 2
        allow_methods=["GET", "POST", "PATCH", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "X-Request-ID", "X-CSRF-Token"],
        expose_headers=["X-Request-ID"],
    )

    register_error_handlers(app)
    app.include_router(api_router, prefix=API_PREFIX)
    return app


app = create_app()
