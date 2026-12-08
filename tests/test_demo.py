"""Demo endpoint integration tests."""

import pytest
from fastapi.testclient import TestClient

from app.agent.mock_agent import MockAgent
from app.config import settings
from app.dependencies import AppState, get_agent, set_state
from app.main import app


@pytest.fixture(autouse=True)
def _set_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("AGENT_BACKEND", "mock")
    monkeypatch.setenv("ALLOWED_SENDERS", "9315386601")
    settings.allowed_senders = "9315386601"


@pytest.fixture
def client() -> TestClient:
    app.dependency_overrides[get_agent] = lambda: MockAgent()
    set_state(AppState(agent=MockAgent()))
    client = TestClient(app)
    yield client
    app.dependency_overrides.pop(get_agent, None)
    set_state(AppState(agent=MockAgent()))


class TestDemoIndex:
    def test_demo_index_returns_html(self, client: TestClient) -> None:
        response = client.get("/demo/")
        assert response.status_code == 200
        assert "text/html" in response.headers.get("content-type", "")
        assert "Forkwise" in response.text
        assert "WhatsApp Demo" in response.text
        assert "message-input" in response.text
        assert "send-btn" in response.text


class TestDemoMessage:
    def test_demo_message_requires_sender(self, client: TestClient) -> None:
        response = client.post(
            "/demo/message",
            json={"text": "hello", "from_user_id": "9315386601"},
        )
        assert response.status_code == 200
        body = response.json()
        assert "message" in body
        assert "needs_clarification" in body

    def test_demo_message_denied_sender(self, client: TestClient) -> None:
        response = client.post(
            "/demo/message",
            json={"text": "hello", "from_user_id": "9999999999"},
        )
        assert response.status_code == 403
        assert response.json()["detail"] == "sender not allowed"

    def test_demo_message_empty_text(self, client: TestClient) -> None:
        response = client.post(
            "/demo/message",
            json={"text": "", "from_user_id": "9315386601"},
        )
        assert response.status_code == 422

    def test_demo_message_search(self, client: TestClient) -> None:
        response = client.post(
            "/demo/message",
            json={"text": "search biryani", "from_user_id": "9315386601"},
        )
        assert response.status_code == 200
        body = response.json()
        assert "Found" in body["message"] or "restaurant" in body["message"].lower()
        assert body["data"] is not None

    def test_demo_message_hello(self, client: TestClient) -> None:
        response = client.post(
            "/demo/message",
            json={"text": "hello", "from_user_id": "9315386601"},
        )
        assert response.status_code == 200
        body = response.json()
        assert "Forkwise" in body["message"]

    def test_demo_message_menu(self, client: TestClient) -> None:
        response = client.post(
            "/demo/message",
            json={"text": "menu", "from_user_id": "9315386601"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["data"] is not None

    def test_demo_message_cart(self, client: TestClient) -> None:
        response = client.post(
            "/demo/message",
            json={"text": "cart", "from_user_id": "9315386601"},
        )
        assert response.status_code == 200
        body = response.json()
        assert body["data"] is not None

    def test_demo_message_track(self, client: TestClient) -> None:
        response = client.post(
            "/demo/message",
            json={"text": "track order o1", "from_user_id": "9315386601"},
        )
        assert response.status_code == 200
        body = response.json()
        assert (
            "status" in body["message"].lower() or "delivery" in body["message"].lower()
        )


class TestDemoStatus:
    def test_demo_status_returns_json(self, client: TestClient) -> None:
        response = client.get("/demo/status")
        assert response.status_code == 200
        body = response.json()
        assert "health" in body
        assert "database" in body
        assert "agent_backend" in body
        assert "agent_ready" in body
        assert "orders_enabled" in body
        assert "allowed_senders_configured" in body

    def test_demo_status_orders_enabled_false(self, client: TestClient) -> None:
        response = client.get("/demo/status")
        assert response.json()["orders_enabled"] is False


class TestDemoSecurity:
    def test_demo_no_api_key_leak(self, client: TestClient) -> None:
        """Verify the demo HTML does not contain API keys or secrets."""
        response = client.get("/demo/")
        html = response.text
        assert "test-key-123" not in html
        assert "EAAQ" not in html
        assert "META_APP_SECRET" not in html
        assert "AGENT_API_KEY" not in html
        assert "WHATSAPP_ACCESS_TOKEN" not in html
        assert "postgresql" not in html.lower() or "postgres" not in html.lower()

    def test_demo_enforces_allowlist(self, client: TestClient) -> None:
        """Verify the demo endpoint enforces sender allowlist (security)."""
        settings.allowed_senders = ""
        try:
            response = client.post(
                "/demo/message",
                json={"text": "hello", "from_user_id": "9315386601"},
            )
            assert response.status_code == 403
        finally:
            settings.allowed_senders = "9315386601"
