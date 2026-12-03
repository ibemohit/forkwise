import os

# DATABASE_URL has no default in Settings, so provide a fake one for tests.
# Never use a real credential here.
os.environ.setdefault(
    "DATABASE_URL", "postgresql+asyncpg://user:pass@localhost:5432/forkwise_test"
)
