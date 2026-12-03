# Forkwise

Forkwise is a local-first food-ordering backend that connects a Python agent to
Swiggy's official MCP server. It keeps all deterministic application logic in
Python and uses a configurable local LLM only to interpret user intent.

## Architecture

```
FastAPI (app/main.py, app/api)
        |
   FoodAgent (app/agent/agent.py)         <- deterministic orchestration
        |
   SwiggyFoodProvider (app/providers/swiggy/provider.py)
        |
   SwiggyMCPClient (app/providers/swiggy/client.py)
        |
   OAuthClientProvider (official mcp SDK) + OAuthCallbackListener
        |
   Swiggy MCP server (Streamable HTTP, configurable server_url)
```

- `app/providers/base.py` — `FoodProvider` ABC and the non-bypassable
  `place_order` safety gate.
- `app/providers/swiggy/storage.py` — `FileTokenStorage` (0600 files, 0700 dir).
- `app/providers/swiggy/callback.py` — loopback one-shot OAuth callback listener.
- `app/providers/swiggy/oauth.py` — wires the listener into the SDK provider.
- `app/providers/swiggy/client.py` — authenticated MCP session lifecycle.
- `app/providers/swiggy/provider.py` — maps the `FoodProvider` contract onto the
  tools actually advertised by the live `tools/list`.
- `app/agent/agent.py` — intent interpretation + deterministic tool selection.
- `app/api/` — request/response schemas and routes.

## Configuration

Copy `.env.example` to `.env` and fill in values. Nothing secret is committed.

```
ENVIRONMENT=development
ORDERS_ENABLED=false
SWIGGY_MCP_URL=<configured MCP resource URL>
SWIGGY_REDIRECT_URI=http://127.0.0.1:8765/callback
SWIGGY_ENVIRONMENT=staging
OLLAMA_MODEL=qwen3
```

`SWIGGY_MCP_URL` and `SWIGGY_REDIRECT_URI` are required and never hardcoded.
The redirect URI must use an explicit loopback port and match what is
allowlisted with Swiggy.

## Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Run

```bash
uvicorn app.main:app --reload
```

- `GET /health` — liveness.
- `GET /ready` — readiness.
- `POST /agent/message` `{"text": "..."}` — natural-language request.

## OAuth setup

1. Register the exact `SWIGGY_REDIRECT_URI` with Swiggy (staging requires
   redirect allowlisting during application review).
2. On the first authenticated call the SDK performs discovery, dynamic client
   registration, PKCE, and the browser authorization (phone + OTP).
3. Tokens are stored by `FileTokenStorage` under `~/.config/forkwise/`.

## Security boundaries

- Orders are disabled by default (`ORDERS_ENABLED=false`). `place_order`
  verifies confirmation, provider identity, payment method, current-cart match,
  cart limit, and rejects duplicate submissions. Uncertain outcomes raise
  `OrderOutcomeUncertain` (never auto-retried) with guidance to check order
  history/status first; definitive rejections raise `OrderRejected`.
- Duplicate protection is a 60-second, per-process guard keyed by an optional
  idempotency key (or the cart signature). The in-memory `asyncio.Lock` and
  duplicate window are **process-local only**: multi-worker deployments require
  shared idempotency storage (file/DB/Redis) or a single worker.
- Credentials never appear in source control or logs.
- The callback listener binds `127.0.0.1` only and is one-shot.

## Staging demo (repeatable)

1. Confirm `SWIGGY_MCP_URL` points at the staging MCP server and the redirect
   URI is allowlisted.
2. Start the app with `ORDERS_ENABLED=false`.
3. `POST /agent/message` a search request; verify restaurants are discovered.
4. Inspect `GET /ready` and logs (no secrets).
5. Only after explicit review, enable orders in a disposable environment.

## Blocked / unverified

Live Swiggy staging integration is currently **blocked**: the staging host was
not resolvable from the development machine and staging OAuth redirect
allowlisting has not been verified. Tool schemas are mapped defensively from the
documented catalogue and the live `tools/list`; any missing tool raises
`CapabilityNotSupported` rather than guessing. No real restaurant, menu, cart,
or order data is fabricated anywhere in the codebase or tests.
## PostgreSQL

Prerequisite: Docker Desktop (Apple Silicon supported; uses `postgres:16-alpine`).

```bash
cp .env.example .env        # set POSTGRES_PASSWORD and DATABASE_URL
docker compose up -d        # start PostgreSQL
docker compose ps           # check status / health
docker compose restart db   # restart (data preserved in the named volume)
docker compose stop         # stop without deleting data
docker compose down         # stop and remove containers (volume kept)
```

Migrations (Alembic):

```bash
alembic upgrade head        # apply migrations
alembic revision --autogenerate -m "message"   # create a new migration
```

Connectivity check: `GET /health/database` returns `{"database":"ok"}` or 503
without exposing credentials.

> Warning: `docker compose down -v` deletes the `forkwise_pgdata` volume and all
> database data. Do not use it casually.

Troubleshooting: ensure the container is healthy (`docker compose ps`), that
`DATABASE_URL` matches `POSTGRES_USER/PASSWORD/DB` and port 5432, and that no
other service occupies 5432. Credentials are never returned by the API or logs.
