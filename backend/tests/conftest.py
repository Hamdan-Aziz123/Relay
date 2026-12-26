"""Shared test setup.

Two kinds of tests:

* Unit tests need nothing running. Anything that would talk to Redis, Ollama
  or Mailpit is replaced with a fake.
* Database tests (Phase 2 on) use a real PostgreSQL: a separate database named
  `<your database>_test` is created, migrated to the latest version, and emptied
  before every test. If PostgreSQL isn't reachable they are skipped with a
  message, except in CI where REQUIRE_DB=1 turns that into a failure.

Tests marked `@pytest.mark.integration` need the full Docker stack and are
skipped unless RUN_INTEGRATION=1.
"""

import os
from collections.abc import Callable, Iterator
from urllib.parse import urlsplit, urlunsplit

import pytest

# ---------------------------------------------------------------- environment
# Set before the app is imported so Settings picks them up.
# Forced (not setdefault): Docker Compose passes APP_ENV=development from .env.
os.environ["APP_ENV"] = "test"
os.environ.setdefault("LOG_LEVEL", "WARNING")
os.environ["EMAIL_BACKEND"] = "memory"
os.environ["RATE_LIMIT_BACKEND"] = "memory"
os.environ["AI_TASK_MODE"] = "off"  # tests run AI jobs directly, with a fake model


def _with_database(url: str, name: str) -> str:
    parts = urlsplit(url)
    return urlunsplit(parts._replace(path=f"/{name}"))


_BASE_URL = os.environ.get("DATABASE_URL", "postgresql+psycopg://relay:relay@localhost:5432/relay")
_BASE_NAME = urlsplit(_BASE_URL).path.lstrip("/") or "relay"
TEST_DB_NAME = _BASE_NAME if _BASE_NAME.endswith("_test") else f"{_BASE_NAME}_test"
ADMIN_URL = _with_database(_BASE_URL, "postgres")
TEST_DB_URL = _with_database(_BASE_URL, TEST_DB_NAME)
# The app (and Alembic) must only ever see the test database.
os.environ["DATABASE_URL"] = TEST_DB_URL

from fastapi.testclient import TestClient  # noqa: E402
from sqlalchemy import create_engine, text  # noqa: E402
from sqlalchemy.engine import Engine  # noqa: E402
from sqlalchemy.exc import OperationalError  # noqa: E402

from app.core.config import get_settings  # noqa: E402
from app.core.rate_limit import MemoryRateLimiter, get_rate_limiter  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services import email_service  # noqa: E402


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    skip_integration = pytest.mark.skip(reason="integration test: run with `make test-integration`")
    skip_ollama = pytest.mark.skip(reason="needs Ollama: run with `make test-ollama`")
    for item in items:
        if "integration" in item.keywords and os.environ.get("RUN_INTEGRATION") != "1":
            item.add_marker(skip_integration)
        if "ollama" in item.keywords and os.environ.get("RUN_OLLAMA") != "1":
            item.add_marker(skip_ollama)


@pytest.fixture
def client() -> Iterator[TestClient]:
    """App client for tests that don't touch the database."""
    get_settings.cache_clear()
    app = create_app()
    # raise_server_exceptions=False lets us test the 500 error response shape.
    with TestClient(app, raise_server_exceptions=False) as test_client:
        yield test_client


# ---------------------------------------------------------------- database


@pytest.fixture(scope="session")
def owner_engine() -> Iterator[Engine]:
    """Creates and migrates the test database; yields an owner connection pool.

    The owner (not relay_app) is used only for setup and cleanup.
    """
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{TEST_DB_NAME}" WITH (FORCE)'))
            connection.execute(text(f'CREATE DATABASE "{TEST_DB_NAME}"'))
    except OperationalError as exc:
        if os.environ.get("REQUIRE_DB") == "1":
            raise
        pytest.skip(
            f"PostgreSQL is not reachable ({exc.__class__.__name__}); start it with `make up`"
        )
    finally:
        admin.dispose()

    from alembic import command
    from alembic.config import Config

    get_settings.cache_clear()
    alembic_cfg = Config(os.path.join(os.path.dirname(__file__), "..", "alembic.ini"))
    alembic_cfg.set_main_option(
        "script_location", os.path.join(os.path.dirname(__file__), "..", "migrations")
    )
    command.upgrade(alembic_cfg, "head")

    engine = create_engine(TEST_DB_URL)
    yield engine
    engine.dispose()


def _empty_all_tables(engine: Engine) -> None:
    import app.models  # noqa: F401  (register every table)
    from app.core.database import Base

    with engine.begin() as connection:
        # A test may have switched a pooled owner connection to relay_app; undo it.
        connection.execute(text("RESET ROLE"))
        for table in reversed(Base.metadata.sorted_tables):
            if table.name == "roles":
                connection.execute(text("DELETE FROM roles WHERE organization_id IS NOT NULL"))
            else:
                connection.execute(table.delete())


@pytest.fixture
def make_client(owner_engine: Engine) -> Iterator[Callable[[], TestClient]]:
    """Factory: each call returns a new browser (its own cookies).

    The database is emptied first, and emails/rate limits start fresh.
    """
    _empty_all_tables(owner_engine)
    email_service.MEMORY_OUTBOX.clear()
    get_settings.cache_clear()
    app = create_app()
    limiter = MemoryRateLimiter()
    app.dependency_overrides[get_rate_limiter] = lambda: limiter
    clients: list[TestClient] = []

    def factory() -> TestClient:
        test_client = TestClient(app, base_url="http://testserver")
        test_client.__enter__()
        csrf = test_client.get("/api/v1/auth/csrf").json()["csrf_token"]
        test_client.headers["X-CSRF-Token"] = csrf
        clients.append(test_client)
        return test_client

    yield factory
    for test_client in clients:
        test_client.__exit__(None, None, None)


@pytest.fixture
def api(make_client: Callable[[], TestClient]) -> TestClient:
    """One browser with a CSRF token, on an empty database."""
    return make_client()
