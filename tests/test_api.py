import asyncio

from fastapi.testclient import TestClient

from app.agent.agent import AgentReply
from app.dependencies import AppState, get_agent, set_state
from app.main import app
from app.providers.errors import ProviderError


class FakeAgent:
    def __init__(self, reply=None, exc=None):
        self._reply = reply
        self._exc = exc

    async def handle(self, sender, text):
        if self._exc is not None:
            raise self._exc
        return self._reply


def _client(agent, api_key="test-key", from_user_id="9876543210"):
    from app.config import settings

    settings.agent_api_key = api_key
    settings.allowed_senders = "9876543210"
    app.dependency_overrides[get_agent] = lambda: agent
    return TestClient(app)


def test_health() -> None:
    client = _client(FakeAgent())
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_ready() -> None:
    client = _client(FakeAgent())
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json()["status"] == "ready"


def test_database_health_does_not_leak_secrets() -> None:
    client = _client(FakeAgent())
    response = client.get("/health/database")
    assert response.status_code in (200, 503)
    body = response.json()
    assert body["database"] in ("ok", "unavailable")
    assert "password" not in body and "postgresql" not in str(body)


def test_agent_message() -> None:
    client = _client(FakeAgent(AgentReply(message="hi", data={"x": 1})))
    response = client.post(
        "/agent/message",
        json={"text": "hello", "from_user_id": "9876543210"},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["message"] == "hi"
    assert body["data"] == {"x": 1}


def test_agent_clarification() -> None:
    client = _client(
        FakeAgent(AgentReply(message="which area?", needs_clarification=True))
    )
    response = client.post(
        "/agent/message",
        json={"text": "food", "from_user_id": "9876543210"},
        headers={"X-API-Key": "test-key"},
    )
    assert response.json()["needs_clarification"] is True


def test_empty_text_rejected() -> None:
    client = _client(FakeAgent())
    response = client.post(
        "/agent/message",
        json={"text": "", "from_user_id": "9876543210"},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 422


def test_provider_error_returns_502() -> None:
    client = _client(FakeAgent(exc=ProviderError("boom")))
    response = client.post(
        "/agent/message",
        json={"text": "hello", "from_user_id": "9876543210"},
        headers={"X-API-Key": "test-key"},
    )
    assert response.status_code == 502
    assert response.json()["error"] == "provider_error"


def test_agent_is_app_singleton() -> None:
    agent = FakeAgent(AgentReply(message="x"))
    set_state(AppState(agent=agent))

    async def check() -> bool:
        first = await get_agent()
        second = await get_agent()
        return first is second is agent

    assert asyncio.run(check())
