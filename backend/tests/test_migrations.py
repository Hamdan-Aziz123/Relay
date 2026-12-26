"""Phase 11 migration review: from an empty database to the newest version, and
every migration can be undone and redone (downgrade → upgrade, one step at a time).

Runs on its own throw-away database so the main test database is untouched.
"""

import os
from collections.abc import Iterator

import pytest
from alembic import command
from alembic.config import Config
from alembic.script import ScriptDirectory
from sqlalchemy import create_engine, inspect, text
from sqlalchemy.exc import OperationalError

from app.core.config import get_settings
from tests.conftest import ADMIN_URL, TEST_DB_URL, _with_database

NAME = "relay_migrations_test"
URL = _with_database(TEST_DB_URL, NAME)
HERE = os.path.dirname(__file__)


@pytest.fixture
def scratch_database() -> Iterator[Config]:
    admin = create_engine(ADMIN_URL, isolation_level="AUTOCOMMIT")
    try:
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{NAME}" WITH (FORCE)'))
            connection.execute(text(f'CREATE DATABASE "{NAME}"'))
    except OperationalError:
        pytest.skip("PostgreSQL is not reachable; start it with `make up`")
    previous = os.environ["DATABASE_URL"]
    os.environ["DATABASE_URL"] = URL  # migrations/env.py reads it through get_settings()
    get_settings.cache_clear()
    config = Config(os.path.join(HERE, "..", "alembic.ini"))
    config.set_main_option("script_location", os.path.join(HERE, "..", "migrations"))
    try:
        yield config
    finally:
        os.environ["DATABASE_URL"] = previous
        get_settings.cache_clear()
        with admin.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{NAME}" WITH (FORCE)'))
        admin.dispose()


def _tables() -> set[str]:
    engine = create_engine(URL)
    try:
        return set(inspect(engine).get_table_names())
    finally:
        engine.dispose()


def test_every_migration_goes_down_and_up(scratch_database: Config) -> None:
    config = scratch_database
    revisions = [s.revision for s in ScriptDirectory.from_config(config).walk_revisions()]
    assert len(revisions) >= 11

    command.upgrade(config, "head")
    at_head = _tables()
    assert {"leads", "lead_imports", "email_verification_tokens"} <= at_head

    # Undo and redo each migration, newest first, then step down to the next one.
    for _ in revisions:
        command.downgrade(config, "-1")
        command.upgrade(config, "+1")
        command.downgrade(config, "-1")
    assert _tables() <= {"alembic_version"}  # back to an empty database

    command.upgrade(config, "head")
    assert _tables() == at_head
