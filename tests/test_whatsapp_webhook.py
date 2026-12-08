"""WhatsApp webhook tests.

Mocks external Meta API calls; never sends real messages.
"""

import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.agent.agent import AgentReply
from app.config import settings
from app.dependencies import AppState, set_state
from app.main import app


class FakeAgent:
    def __init__(self, reply=None, exc=None):
        self._reply = reply
        self._exc = exc

    async def handle(self, sender, text):
        if self._exc is not None:
            raise self._exc
        return self._reply


def _client(
    agent=None,
    verify_token="test-verify-token",
    app_secret="test-secret",
    access_token="test-token",
):
    settings.whatsapp_verify_token = verify_token
    settings.meta_app_secret = app_secret
    settings.whatsapp_access_token = access_token
    settings.whatsapp_phone_number_id = "123456789"
    settings.allowed_senders = "+1234567890"
    if agent is not None:
        set_state(AppState(agent=agent))
    return TestClient(app)


def _make_signature(payload: bytes, secret: str) -> str:
    return (
        "sha256="
        + hmac.new(secret.encode("utf-8"), payload, hashlib.sha256).hexdigest()
    )


def _text_webhook_payload(from_number: str, message_id: str, text: str) -> dict:
    return {
        "object": "whatsapp_business_account",
        "entry": [
            {
                "changes": [
                    {
                        "value": {
                            "messaging_product": "whatsapp",
                            "messages": [
                                {
                                    "id": message_id,
                                    "from": from_number,
                                    "type": "text",
                                    "text": {"body": text},
                                }
                            ],
                        }
                    }
                ]
            }
        ],
    }


class TestWebhookVerification:
    def test_valid_challenge(self) -> None:
        client = _client()
        response = client.get(
            "/whatsapp/webhook",
            params={
                "hub.mode": "subscribe",
                "hub.challenge": "123456",
                "hub.verify_token": "test-verify-token",
            },
        )
        assert response.status_code == 200
        assert response.text == "123456"

    def test_invalid_verify_token(self) -> None:
        client = _client()
        response = client.get(
            "/whatsapp/webhook",
            params={
                "hub.mode": "subscribe",
                "hub.challenge": "123456",
                "hub.verify_token": "wrong-token",
            },
        )
        assert response.status_code == 403

    def test_missing_parameters(self) -> None:
        client = _client()
        response = client.get("/whatsapp/webhook")
        assert response.status_code == 400

    def test_empty_verify_token_returns_503(self) -> None:
        client = _client(verify_token="")
        response = client.get(
            "/whatsapp/webhook",
            params={
                "hub.mode": "subscribe",
                "hub.challenge": "123456",
                "hub.verify_token": "anything",
            },
        )
        assert response.status_code == 503


class TestIncomingMessage:
    def _post(
        self,
        client: TestClient,
        payload: dict,
        secret: str = "test-secret",
        valid_signature: bool = True,
    ):
        body = json.dumps(payload).encode("utf-8")
        headers = {"content-type": "application/json"}
        if valid_signature:
            headers["x-hub-signature-256"] = _make_signature(body, secret)
        return client.post("/whatsapp/webhook", content=body, headers=headers)

    def test_text_message_handled(self) -> None:
        agent = FakeAgent(AgentReply(message="Hello from Forkwise!"))
        client = _client(agent)
        payload = _text_webhook_payload("+1234567890", "msg-001", "hello")
        response = self._post(client, payload, secret="test-secret")
        assert response.status_code == 200
        body = response.json()
        assert body["status"] == "ok"
        assert body["processed"] == 1

    def test_invalid_signature_rejected(self) -> None:
        agent = FakeAgent(AgentReply(message="hi"))
        client = _client(agent)
        payload = _text_webhook_payload("+1234567890", "msg-002", "hello")
        body = json.dumps(payload).encode("utf-8")
        headers = {
            "content-type": "application/json",
            "x-hub-signature-256": "sha256=badsignature",
        }
        response = client.post("/whatsapp/webhook", content=body, headers=headers)
        assert response.status_code == 401

    def test_duplicate_message_skipped(self) -> None:
        agent = FakeAgent(AgentReply(message="hi"))
        client = _client(agent)
        payload = _text_webhook_payload("+1234567890", "msg-003", "hello")
        # First request
        response1 = self._post(client, payload, secret="test-secret")
        assert response1.status_code == 200
        assert response1.json()["processed"] == 1
        # Second request with same message ID should be skipped
        response2 = self._post(client, payload, secret="test-secret")
        assert response2.status_code == 200
        body = response2.json()
        assert body["processed"] == 0

    def test_unsupported_message_type(self) -> None:
        agent = FakeAgent(AgentReply(message="hi"))
        client = _client(agent)
        payload = {
            "object": "whatsapp_business_account",
            "entry": [
                {
                    "changes": [
                        {
                            "value": {
                                "messaging_product": "whatsapp",
                                "messages": [
                                    {
                                        "id": "msg-004",
                                        "from": "+1234567890",
                                        "type": "image",
                                        "image": {"id": "img-123"},
                                    }
                                ],
                            }
                        }
                    ]
                }
            ],
        }
        response = self._post(client, payload, secret="test-secret")
        assert response.status_code == 200
        body = response.json()
        assert body["processed"] == 1

    def test_missing_meta_secret_returns_503(self) -> None:
        agent = FakeAgent(AgentReply(message="hi"))
        client = _client(agent, app_secret="", access_token="")
        payload = _text_webhook_payload("+1234567890", "msg-005", "hello")
        response = self._post(client, payload, secret="test-secret")
        assert response.status_code == 503

    def test_agent_exception_does_not_crash_webhook(self) -> None:
        agent = FakeAgent(exc=RuntimeError("agent failure"))
        client = _client(agent)
        payload = _text_webhook_payload("+1234567890", "msg-006", "hello")
        response = self._post(client, payload, secret="test-secret")
        # Webhook should still return 200 even if agent fails
        assert response.status_code == 200

    def test_denied_sender_no_reply(self) -> None:
        """Messages from senders not on the allowlist produce no reply."""
        agent = FakeAgent(AgentReply(message="hi"))
        client = _client(agent)
        # Sender not on allowlist (only +1234567890 is allowed)
        payload = _text_webhook_payload("+9999999999", "msg-007", "hello")
        response = self._post(client, payload, secret="test-secret")
        assert response.status_code == 200
        body = response.json()
        assert body["processed"] == 0  # No messages processed
