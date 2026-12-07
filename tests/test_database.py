import asyncio
import os
import sys

import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("asyncpg")

from app.config import settings
from app.database import (
    check_connection,
    create_engine,
    dispose_db,
    get_engine,
    get_session_factory,
    init_db,
)


def test_engine_and_session_factory_are_singletons() -> None:
    asyncio.run(init_db())
    try:
        assert get_engine() is get_engine()
        assert get_session_factory() is get_session_factory()
    finally:
        asyncio.run(dispose_db())


def test_create_engine_returns_async_engine() -> None:
    engine = create_engine("postgresql+asyncpg://u:p@localhost:5432/db")
    assert engine is not None
    asyncio.run(engine.dispose())


def test_check_connection_returns_false_on_bad_host(monkeypatch) -> None:
    monkeypatch.setattr(
        settings, "database_url", "postgresql+asyncpg://u:p@127.0.0.1:1/db"
    )
    asyncio.run(dispose_db())
    try:
        assert asyncio.run(check_connection()) is False
    finally:
        asyncio.run(dispose_db())


def test_live_connection() -> None:
    require_db = os.getenv("REQUIRE_DB") == "1"
    url = os.getenv("TEST_DATABASE_URL")
    if not url:
        if require_db:
            pytest.fail("REQUIRE_DB=1 but TEST_DATABASE_URL is not set")
        pytest.skip("TEST_DATABASE_URL not set; skipping live connectivity check")
    db_name = url.rsplit("/", 1)[-1].split("?")[0]
    if not db_name.endswith("_test"):
        pytest.fail(f"Database name '{db_name}' does not end in '_test'")
    settings.database_url = url
    asyncio.run(dispose_db())
    try:
        assert asyncio.run(check_connection()) is True
    finally:
        asyncio.run(dispose_db())


def test_schema_drift_zero() -> None:
    """Verify alembic upgrade head produces zero schema drift vs ORM models."""
    require_db = os.getenv("REQUIRE_DB") == "1"
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        if require_db:
            pytest.fail("REQUIRE_DB=1 but TEST_DATABASE_URL is not set")
        pytest.skip("TEST_DATABASE_URL not set; skipping schema drift check")

    db_name = database_url.rsplit("/", 1)[-1].split("?")[0]
    if not db_name.endswith("_test"):
        pytest.fail(f"Database name '{db_name}' does not end in '_test'")

    import subprocess

    env = {
        **os.environ,
        "DATABASE_URL": database_url,
        "TEST_DATABASE_URL": database_url,
    }

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode != 0:
        pytest.fail(f"alembic upgrade head failed: {result.stderr}")

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "check"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode != 0:
        pytest.fail(
            f"Schema drift detected:\nstdout: {result.stdout}\nstderr: {result.stderr}"
        )


def test_migration_008_circular_fk_against_postgres() -> None:
    """Verify Migration 008 upgrade succeeds on a fresh PostgreSQL database.

    Runs the full upgrade/downgrade/upgrade cycle and checks that the circular
    FK between order_submission_keys and order_submission_attempts exists
    with the correct properties.
    """
    require_db = os.getenv("REQUIRES_DB") == "1" or os.getenv("REQUIRE_DB") == "1"
    database_url = os.getenv("TEST_DATABASE_URL")
    if not database_url:
        if require_db:
            pytest.fail("REQUIRES_DB=1 but TEST_DATABASE_URL is not set")
        pytest.skip("TEST_DATABASE_URL not set; skipping")

    db_name = database_url.rsplit("/", 1)[-1].split("?")[0]
    if not db_name.endswith("_test"):
        pytest.fail(f"Database name '{db_name}' does not end in '_test'")

    import subprocess

    env = {
        **os.environ,
        "DATABASE_URL": database_url,
        "TEST_DATABASE_URL": database_url,
    }

    # Downgrade to base first (clean slate)
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "base"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode != 0:
        pytest.fail(f"alembic downgrade base failed: {result.stderr}")

    # Upgrade to 008 specifically
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "008"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode != 0:
        pytest.fail(f"alembic upgrade 008 failed: {result.stderr}")

    # Verify both tables exist and circular FK via asyncpg
    import asyncio as _asyncio

    async def _verify():
        import asyncpg

        conn = await asyncpg.connect(database_url.replace("+asyncpg", ""))
        try:
            tables = await conn.fetch(
                "SELECT table_name FROM information_schema.tables WHERE table_schema='public' AND table_name IN ('order_submission_keys', 'order_submission_attempts')"
            )
            table_names = {r["table_name"] for r in tables}
            assert "order_submission_keys" in table_names, (
                "order_submission_keys missing"
            )
            assert "order_submission_attempts" in table_names, (
                "order_submission_attempts missing"
            )

            fk_row = await conn.fetchrow(
                "SELECT pg_get_constraintdef(oid) AS def FROM pg_constraint WHERE conrelid = 'order_submission_keys'::regclass AND conname = 'fk_order_submission_keys_current_attempt'"
            )
            assert fk_row is not None, "circular FK missing"
            fk_def = fk_row["def"]
            assert "DEFERRABLE INITIALLY DEFERRED" in fk_def, "FK not deferred"
            assert "ON DELETE SET NULL" in fk_def, "FK not SET NULL"
        finally:
            await conn.close()

    _asyncio.run(_verify())

    # Upgrade to head
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode != 0:
        pytest.fail(f"alembic upgrade head failed: {result.stderr}")

    # Downgrade to base and upgrade again
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "downgrade", "base"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode != 0:
        pytest.fail(f"alembic downgrade base failed: {result.stderr}")

    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        check=False,
        capture_output=True,
        text=True,
        env=env,
    )
    if result.returncode != 0:
        pytest.fail(f"alembic upgrade head (2nd) failed: {result.stderr}")
