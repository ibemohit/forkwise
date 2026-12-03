from app.config import Settings


def test_database_url_default() -> None:
    settings = Settings()

    assert settings.database_url.startswith("postgresql+asyncpg://")
    assert settings.orders_enabled is False


def test_database_url_override() -> None:
    settings = Settings(database_url="postgresql+asyncpg://u:p@h:5432/db")

    assert settings.database_url == "postgresql+asyncpg://u:p@h:5432/db"
