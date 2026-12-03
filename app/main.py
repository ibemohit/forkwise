from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.config import settings
from app.providers.errors import ProviderError


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        from app.database import dispose_db, init_db
    except ImportError:
        # SQLAlchemy/asyncpg not installed: run without a database.
        init_db = None
        dispose_db = None
    if init_db is not None:
        await init_db()
    try:
        yield
    finally:
        if dispose_db is not None:
            await dispose_db()


app = FastAPI(title="Forkwise", lifespan=lifespan)
app.include_router(router)


@app.exception_handler(ProviderError)
async def provider_error_handler(_request: Request, exc: ProviderError) -> JSONResponse:
    return JSONResponse(
        status_code=502,
        content={"error": "provider_error", "message": str(exc)},
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "environment": settings.environment}


@app.get("/health/database")
async def database_health() -> JSONResponse:
    try:
        from app.database import check_connection
    except ImportError:
        return JSONResponse(status_code=503, content={"database": "unavailable"})
    available = await check_connection()
    return JSONResponse(
        status_code=200 if available else 503,
        content={"database": "ok" if available else "unavailable"},
    )
