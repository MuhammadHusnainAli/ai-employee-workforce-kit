"""Fixtures for the models module's tests."""

from collections.abc import AsyncIterator
from pathlib import Path

import pytest

from wfk_platform.db import Database
from wfk_platform.migrate import Runner, ensure_database

MODELS_DB = "postgresql://wfk:wfk@127.0.0.1:7017/models_test"
MIGRATIONS = Path(__file__).resolve().parents[2] / "migrations" / "models"


@pytest.fixture
async def models_db() -> AsyncIterator[Database]:
    """A fresh, migrated models_db per test (just up): the catalog is installation-wide."""
    import psycopg

    try:
        with psycopg.connect(MODELS_DB.rsplit("/", 1)[0] + "/postgres", autocommit=True) as c:
            c.execute("DROP DATABASE IF EXISTS models_test WITH (FORCE)")
    except psycopg.OperationalError as exc:
        pytest.skip(f"Postgres not running (just up): {exc}")
    ensure_database(MODELS_DB)
    Runner(MODELS_DB, MIGRATIONS).up()
    db = Database(MODELS_DB, tenant_role="wfk_app")
    await db.open()
    yield db
    await db.close()
