"""One error format for the whole API.

Every error response looks the same, so the frontend can handle all of them with
one piece of code:

    {
      "error": {
        "code": "LEAD_NOT_FOUND",          # stable, for code to check
        "message": "Lead not found.",      # human-readable
        "fields": {"email": "..."},        # only for validation errors
        "request_id": "a1b2c3d4"            # to find the matching log lines
      }
    }

Internal details (stack traces, SQL, file paths) are logged on the server and
never sent to the browser.
"""

import logging
from typing import Any

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.core.logging import request_id_var

logger = logging.getLogger(__name__)


class AppError(Exception):
    """Raise this from services for errors the user should see.

    Example: raise AppError("LEAD_NOT_FOUND", "Lead not found.", status_code=404)
    """

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = 400,
        fields: dict[str, str] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.status_code = status_code
        self.fields = fields


_HTTP_STATUS_CODES: dict[int, str] = {
    400: "BAD_REQUEST",
    401: "NOT_AUTHENTICATED",
    403: "PERMISSION_DENIED",
    404: "NOT_FOUND",
    405: "METHOD_NOT_ALLOWED",
    409: "CONFLICT",
    429: "RATE_LIMITED",
}


def error_body(code: str, message: str, fields: dict[str, str] | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {"code": code, "message": message}
    if fields:
        body["fields"] = fields
    body["request_id"] = request_id_var.get()
    return {"error": body}


async def handle_app_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, AppError)  # noqa: S101 - registered only for AppError
    return JSONResponse(
        status_code=exc.status_code, content=error_body(exc.code, exc.message, exc.fields)
    )


async def handle_http_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, StarletteHTTPException)  # noqa: S101
    code = _HTTP_STATUS_CODES.get(exc.status_code, "HTTP_ERROR")
    message = exc.detail if isinstance(exc.detail, str) else "Request failed."
    return JSONResponse(
        status_code=exc.status_code,
        content=error_body(code, message),
        headers=getattr(exc, "headers", None),
    )


async def handle_validation_error(_: Request, exc: Exception) -> JSONResponse:
    assert isinstance(exc, RequestValidationError)  # noqa: S101
    fields: dict[str, str] = {}
    for err in exc.errors():
        # loc looks like ("body", "email"); skip the first part ("body"/"query").
        location = ".".join(str(part) for part in err.get("loc", ())[1:]) or "request"
        fields.setdefault(location, str(err.get("msg", "Invalid value")))
    return JSONResponse(
        status_code=422,
        content=error_body("VALIDATION_ERROR", "Some fields are invalid.", fields),
    )


async def handle_unexpected_error(_: Request, exc: Exception) -> JSONResponse:
    # Full details go to the server log only.
    logger.exception("Unhandled error", exc_info=exc)
    return JSONResponse(
        status_code=500,
        content=error_body("INTERNAL_ERROR", "Something went wrong on our side. Please try again."),
    )


def register_error_handlers(app: FastAPI) -> None:
    app.add_exception_handler(AppError, handle_app_error)
    app.add_exception_handler(StarletteHTTPException, handle_http_error)
    app.add_exception_handler(RequestValidationError, handle_validation_error)
    app.add_exception_handler(Exception, handle_unexpected_error)
