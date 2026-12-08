# Forkwise

Forkwise is a food ordering assistant that connects customers to restaurants via WhatsApp. It features a WhatsApp Web-inspired demo interface for testing the complete ordering workflow before production WhatsApp publishing.

## Architecture

- **Backend**: FastAPI, Python 3.12, SQLAlchemy 2.x, asyncpg, PostgreSQL 16
- **Agent**: Ollama (qwen3) or Mock (deterministic, no external deps)
- **Provider**: Swiggy MCP for restaurant/menu discovery
- **WhatsApp**: Meta Cloud API webhook for incoming/outgoing messages
- **Database**: Alembic migrations (13 versions), 27 tables

## Project Structure

```
forkwise/
├── app/
│   ├── __init__.py
├── ├── agent/
│   │   ├── agent.py          # Core FoodAgent with OllamaInterpreter
│   │   └── mock_agent.py     # Deterministic mock agent for local testing
│   ├── api/
│   │   ├── demo.py           # Demo routes: /demo, /demo/message, /demo/status
│   │   ├── routes.py         # API routes: /agent/message, /whatsapp/webhook, /chat
│   │   └── schemas.py        # Pydantic request/response models
│   ├── config.py             # Pydantic settings (env var configuration)
│   ├── database.py           # Database init/connection helpers
│   ├── dependencies.py       # AppState singleton, get_agent dependency
│   ├── main.py               # FastAPI app, lifespan, router mounting
│   ├── providers/
│   │   ├── base.py           # FoodProvider ABC, AddressPage/AddressId models
│   │   ├── errors.py         # ProviderError, DuplicateOrder, InvalidProviderId
│   │   ├── models.py         # Cart, OrderConfirmation, Address models
│   │   ├── swiggy/           # Swiggy MCP client, OAuth, provider
│   │   └── whatsapp/         # WhatsApp Cloud API client and handler
│   └── ...
├── migrations/               # Alembic migrations (001–013)
├── tests/                    # Test suite (230 tests)
│   ├── test_demo.py          # Demo endpoint integration tests
│   └── ...
├── docker-compose.yml        # PostgreSQL 16 container
├── .env.example              # Example environment configuration
└── README.md                 # This file
```

## Demo Interface

A WhatsApp Web-inspired chat interface is available at:

```
http://127.0.0.1:8000/demo/
```

### Demo Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/demo/` | GET | WhatsApp Web-inspired chat UI |
| `/demo/message` | POST | Send a message to the agent (no API key required) |
| `/demo/status` | GET | Backend health/configuration status |

### Demo Scenarios

Try these messages in the chat:

- `hello` — Greeting and help
- `search biryani` — Restaurant discovery
- `menu` — Menu browsing
- `cart` — View cart
- `order with cash on delivery` — Place an order (requires CONFIRM code)
- `CONFIRM <code>` — Confirm a pending order
- `CANCEL` — Cancel a pending order
- `track order o1` — Order tracking

## Quick Start

### 1. Install dependencies

```bash
cd /Users/mohitkumar/Downloads/forkwise
.venv/bin/pip install -r requirements.txt
```

### 2. Configure environment

Copy `.env.example` to `.env` and fill in your values:

```bash
cp .env.example .env
```

Key settings:
- `AGENT_BACKEND=mock` — Use mock agent (no Ollama needed)
- `ALLOWED_SENDERS=9315386601` — Comma-separated allowed phone numbers
- `AGENT_API_KEY=test-key-123` — API key for `/agent/message` endpoint
- `DATABASE_URL` — PostgreSQL connection string

### 3. Start the database

```bash
docker compose up -d
```

Or use a local PostgreSQL instance.

### 4. Run migrations

```bash
.venv/bin/alembic upgrade head
```

### 5. Start the server

```bash
AGENT_BACKEND=mock ALLOWED_SENDERS=9315386601 AGENT_API_KEY=test-key-123 \
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
```

### 6. Open the demo

```
http://127.0.0.1:8000/demo/
```

## Running Tests

```bash
# All tests
TEST_DATABASE_URL=postgresql+asyncpg://mohitkumar@localhost/forkwise_test \
  REQUIRE_DB=1 AGENT_BACKEND=mock \
  .venv/bin/pytest tests/ -q

# Demo tests only
TEST_DATABASE_URL=postgresql+asyncpg://mohitkumar@localhost/forkwise_test \
  REQUIRE_DB=1 AGENT_BACKEND=mock \
  .venv/bin/pytest tests/test_demo.py -v
```

### Linting

```bash
.venv/bin/ruff check .
.venv/bin/ruff format --check .
```

## Security

- `ALLOWED_SENDERS` empty means **deny all** — no messages are processed unless the sender is explicitly allowed
- `AGENT_API_KEY` is required for `/agent/message`; 503 if unset, 401 on mismatch
- `ORDERS_ENABLED=false` by default — order placement is disabled in demo
- No API keys, Meta tokens, or credentials are exposed to the frontend
- Sender allowlists and order confirmation safeguards are always enforced

## WhatsApp Webhook

For production WhatsApp integration, configure the webhook in the Meta WhatsApp Business dashboard:

- **Callback URL**: `https://your-domain.com/whatsapp/webhook`
- **Verify token**: Set `WHATSAPP_VERIFY_TOKEN` in `.env`
- **Subscribe to fields**: `messages`

The webhook validates `X-Hub-Signature-256` using `META_APP_SECRET`.

## License

Internal use.