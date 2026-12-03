import asyncio
import os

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
    if not os.getenv("DATABASE_URL"):
        pytest.skip("DATABASE_URL not set; skipping live connectivity check")
    assert asyncio.run(check_connection()) is True
