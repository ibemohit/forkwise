import asyncio
import os
import sys

import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("asyncpg")

from app.config import settings  # noqa: E402
from app.database import (  # noqa: E402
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
