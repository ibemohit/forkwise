import logging
import os
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.demo import router as demo_router
from app.api.routes import router
from app.config import settings
from app.providers.errors import ProviderError

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    try:
        from app.database import dispose_db, init_db
    except ImportError:
        init_db = None
        dispose_db = None
    if init_db is not None:
        await init_db()

    agent_backend = os.getenv("AGENT_BACKEND", "ollama").lower()

    if agent_backend not in ("ollama", "mock"):
        raise RuntimeError(
            f"Invalid AGENT_BACKEND={agent_backend!r}; must be 'ollama' or 'mock'"
        )

    if agent_backend == "mock":
        if settings.environment != "development":
            raise RuntimeError(
                "AGENT_BACKEND=mock is only allowed when ENVIRONMENT=development"
            )
        try:
            from app.agent.mock_agent import MockAgent
            from app.dependencies import AppState, set_state

            set_state(AppState(agent=MockAgent()))
            logger.info("Mock agent initialized (AGENT_BACKEND=mock)")
        except Exception:
            logger.exception(
                "Failed to initialize mock agent; agent endpoint unavailable"
            )
            raise
    else:
        await _init_real_agent()

    yield

    if dispose_db is not None:
        await dispose_db()


async def _init_real_agent() -> None:
    from app.agent.agent import FoodAgent, OllamaInterpreter
    from app.dependencies import AppState, set_state
    from app.providers.swiggy.client import SwiggyMCPClient
    from app.providers.swiggy.config import SwiggySettings
    from app.providers.swiggy.oauth import SwiggyOAuthClient
    from app.providers.swiggy.provider import SwiggyFoodProvider

    swiggy_settings = SwiggySettings.from_env().to_oauth_settings()
    oauth_client = SwiggyOAuthClient(
        swiggy_settings,
        _file_token_storage(),
    )

    async def _ollama_model_client(model: str, payload: dict) -> str:
        import httpx

        body = {
            "model": model,
            "prompt": payload.get("prompt", ""),
            "system": payload.get("system", ""),
            "stream": False,
            "options": {"temperature": 0},
            "format": payload.get("format"),
        }
        if payload.get("think") is not None:
            body["think"] = payload["think"]

        async with httpx.AsyncClient() as client:
            resp = await client.post(
                settings.ollama_url,
                json=body,
                timeout=30.0,
            )
            resp.raise_for_status()
            data = resp.json()
            return data.get("response", "")

    async with SwiggyMCPClient(swiggy_settings, oauth_client) as mcp_client:
        provider = SwiggyFoodProvider(mcp_client.caller)
        interpreter = OllamaInterpreter(
            model=settings.ollama_model,
            client=_ollama_model_client,
            ollama_url=settings.ollama_url,
        )
        agent = FoodAgent(provider=provider, interpreter=interpreter)
        set_state(AppState(agent=agent))
        logger.info("Real Swiggy agent initialized")


def _file_token_storage():
    from app.providers.swiggy.storage import FileTokenStorage

    return FileTokenStorage("staging")


app = FastAPI(title="Forkwise", lifespan=lifespan)
app.include_router(router)
app.include_router(demo_router)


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
