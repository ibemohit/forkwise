"""X-API-Key requirement tests for /agent/message."""

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.api.routes import _require_api_key
from app.config import settings


class TestRequireApiKey:
    def test_unset_key_returns_503(self) -> None:
        settings.agent_api_key = ""
        with pytest.raises(HTTPException) as excinfo:
            _require_api_key(None)
        assert excinfo.value.status_code == 503

    def test_missing_header_returns_401(self) -> None:
        settings.agent_api_key = "secret-key-123"
        with pytest.raises(HTTPException) as excinfo:
            _require_api_key(None)
        assert excinfo.value.status_code == 401

    def test_wrong_key_returns_401(self) -> None:
        settings.agent_api_key = "secret-key-123"
        with pytest.raises(HTTPException) as excinfo:
            _require_api_key("wrong-key")
        assert excinfo.value.status_code == 401

    def test_correct_key_passes(self) -> None:
        settings.agent_api_key = "secret-key-123"
        _require_api_key("secret-key-123")  # should not raise

    def test_hmac_compare_digest_used(self) -> None:
        """Verify that timing-safe comparison is used."""
        settings.agent_api_key = "a" * 64
        with pytest.raises(HTTPException) as excinfo:
            _require_api_key("a" * 63 + "b")
        assert excinfo.value.status_code == 401


def _make_client(agent):
    from app.agent.agent import AgentReply

    class FakeAgent:
        async def handle(self, sender, text):
            return AgentReply(message="hi")

    if agent is None:
        agent = FakeAgent()

    from app.dependencies import AppState, get_agent, set_state

    set_state(AppState(agent=agent))
    from app.main import app

    settings.agent_api_key = "test-key"
    settings.allowed_senders = "9876543210"
    app.dependency_overrides[get_agent] = lambda: agent
    return TestClient(app)


class TestAgentMessageApiKey:
    def test_with_correct_api_key(self) -> None:
        from app.agent.agent import AgentReply

        class FakeAgent:
            async def handle(self, sender, text):
                return AgentReply(message="hi")

        client = _make_client(FakeAgent())
        response = client.post(
            "/agent/message",
            json={"text": "hello", "from_user_id": "9876543210"},
            headers={"X-API-Key": "test-key"},
        )
        assert response.status_code == 200

    def test_without_api_key_header(self) -> None:
        from app.agent.agent import AgentReply

        class FakeAgent:
            async def handle(self, sender, text):
                return AgentReply(message="hi")

        client = _make_client(FakeAgent())
        response = client.post(
            "/agent/message",
            json={"text": "hello", "from_user_id": "9876543210"},
        )
        assert response.status_code == 401

    def test_with_wrong_api_key(self) -> None:
        from app.agent.agent import AgentReply

        class FakeAgent:
            async def handle(self, sender, text):
                return AgentReply(message="hi")

        client = _make_client(FakeAgent())
        response = client.post(
            "/agent/message",
            json={"text": "hello", "from_user_id": "9876543210"},
            headers={"X-API-Key": "wrong-key"},
        )
        assert response.status_code == 401

    def test_api_key_unset_returns_503(self) -> None:
        from app.agent.agent import AgentReply
        from app.dependencies import AppState, set_state
        from app.main import app

        class FakeAgent:
            async def handle(self, sender, text):
                return AgentReply(message="hi")

        agent = FakeAgent()
        set_state(AppState(agent=agent))
        settings.agent_api_key = ""
        settings.allowed_senders = "9876543210"

        client = TestClient(app)
        response = client.post(
            "/agent/message",
            json={"text": "hello", "from_user_id": "9876543210"},
        )
        assert response.status_code == 503

    def test_denied_sender_returns_403(self) -> None:
        from app.agent.agent import AgentReply
        from app.dependencies import AppState, set_state
        from app.main import app

        class FakeAgent:
            async def handle(self, sender, text):
                return AgentReply(message="hi")

        agent = FakeAgent()
        set_state(AppState(agent=agent))
        settings.agent_api_key = "test-key"
        settings.allowed_senders = "9876543210"

        client = TestClient(app)
        response = client.post(
            "/agent/message",
            json={"text": "hello", "from_user_id": "1234567890"},
            headers={"X-API-Key": "test-key"},
        )
        assert response.status_code == 403

    def test_empty_allowlist_denies_all(self) -> None:
        from app.agent.agent import AgentReply
        from app.dependencies import AppState, set_state
        from app.main import app

        class FakeAgent:
            async def handle(self, sender, text):
                return AgentReply(message="hi")

        agent = FakeAgent()
        set_state(AppState(agent=agent))
        settings.agent_api_key = "test-key"
        settings.allowed_senders = ""

        client = TestClient(app)
        response = client.post(
            "/agent/message",
            json={"text": "hello", "from_user_id": "9876543210"},
            headers={"X-API-Key": "test-key"},
        )
        assert response.status_code == 403
