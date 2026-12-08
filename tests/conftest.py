import os

# DATABASE_URL has no default in Settings, so provide a fake one for tests.
# Never use a real credential here. The app runs against forkwise_dev; tests
# may override TEST_DATABASE_URL with a *_test database.
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://user:pass@localhost:5432/forkwise_dev"
)
