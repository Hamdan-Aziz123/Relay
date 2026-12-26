# Relay backend (FastAPI)

Python 3.12 · FastAPI · SQLAlchemy 2 · Alembic · PostgreSQL · Redis · Celery.

Normally you run everything from the repository root with `make up`. These
commands are for working on the backend directly.

```bash
uv sync                      # install Python 3.12 + dependencies into .venv (first time)
uv run pytest                # unit tests (no Docker needed)
uv run ruff check .          # lint
uv run ruff format .         # format
uv run mypy app              # type check
uv run bandit -c pyproject.toml -r app   # security lint
```

| Folder | Purpose |
|---|---|
| `app/main.py` | builds the FastAPI app (middleware, CORS, errors, routes) |
| `app/core/` | settings, database, logging, error format |
| `app/api/routes/` | HTTP endpoints only; they call services |
| `app/services/` | business logic |
| `app/schemas/` | Pydantic request/response models |
| `app/models/` | SQLAlchemy tables (from Phase 2) |
| `app/workers/` | Celery app and background tasks |
| `app/ai/`, `app/workflows/`, `app/integrations/` | filled in Phases 5–8 |
| `migrations/` | Alembic database migrations |
| `tests/` | Pytest tests (`integration`-marked ones need Docker) |

API documentation (when running): http://localhost:8000/api/v1/docs
