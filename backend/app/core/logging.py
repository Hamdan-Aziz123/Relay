"""Structured (JSON) logging with a request ID on every line.

Each HTTP request gets a short random ID. It is added to every log line written
while that request is handled, returned to the browser in the `X-Request-ID`
header, and included in error responses. When a user reports "error ref 7F2A",
we can find every log line for that exact request.

Rule for this project: never log passwords, tokens, API keys or the full text of
customer messages.
"""

import json
import logging
import re
import sys
from contextvars import ContextVar
from datetime import UTC, datetime

request_id_var: ContextVar[str | None] = ContextVar("request_id", default=None)

# URL parts that are secrets (invitation links carry their token in the path).
_SECRET_PATHS = re.compile(r"(/invitations/)[^/]+")


def redact_path(path: str) -> str:
    """'/api/v1/invitations/abc123/accept' → '/api/v1/invitations/***/accept'."""
    return _SECRET_PATHS.sub(r"\1***", path)


class JsonFormatter(logging.Formatter):
    """Format each log record as one line of JSON (easy to search and parse)."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, object] = {
            "time": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        request_id = request_id_var.get()
        if request_id:
            payload["request_id"] = request_id
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)


def configure_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # Uvicorn's own access log duplicates our request log; keep its errors only.
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
