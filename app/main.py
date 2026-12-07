import json
import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.routes import router
from app.config import settings
from app.providers.errors import ProviderError

logger = logging.getLogger(__name__)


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

    # Attempt to initialize the Swiggy agent. This requires an authenticated
    # MCP session and a model client; if either is unavailable the agent
    # endpoint returns 503 while health endpoints keep working.
    try:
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

        async def _ollama_model_client(model: str, prompt: str) -> str:
            import httpx

            try:
                async with httpx.AsyncClient() as client:
                    resp = await client.post(
                        "http://localhost:11434/api/generate",
                        json={"model": model, "prompt": prompt, "stream": False},
                        timeout=30.0,
                    )
                    resp.raise_for_status()
                    data = resp.json()
                    return data.get("response", "")
            except (httpx.ConnectError, httpx.HTTPError):
                return json.dumps(
                    {
                        "action": "unknown",
                        "clarification": "AI model is unavailable right now.",
                    }
                )

        async with SwiggyMCPClient(swiggy_settings, oauth_client) as mcp_client:
            provider = SwiggyFoodProvider(mcp_client.caller)
            interpreter = OllamaInterpreter(model="qwen3", client=_ollama_model_client)
            agent = FoodAgent(provider=provider, interpreter=interpreter)
            set_state(AppState(agent=agent))
            yield
    except Exception:
        logger.exception(
            "Failed to initialize Swiggy agent; agent endpoint unavailable"
        )
        yield

    if dispose_db is not None:
        await dispose_db()


def _file_token_storage():
    from app.providers.swiggy.storage import FileTokenStorage

    return FileTokenStorage("staging")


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
