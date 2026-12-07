"""WhatsApp Cloud API client (Meta Graph API)."""

import hashlib
import hmac
from typing import Any

import httpx

from app.config import settings


class WhatsAppError(Exception):
    """Raised when the WhatsApp Cloud API returns an error."""

    def __init__(self, message: str, status_code: int | None = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class WhatsAppClient:
    """Async client for the Meta WhatsApp Cloud API.

    Uses bearer-token authentication. Never logs access tokens or secrets.
    """

    def __init__(
        self,
        access_token: str | None = None,
        phone_number_id: str | None = None,
        api_version: str | None = None,
    ) -> None:
        self._access_token = access_token or settings.whatsapp_access_token
        self._phone_number_id = phone_number_id or settings.whatsapp_phone_number_id
        self._api_version = api_version or settings.whatsapp_api_version
        self._base_url = (
            f"https://graph.facebook.com/{self._api_version}"
            if self._api_version
            else "https://graph.facebook.com"
        )
        self._client = httpx.AsyncClient(timeout=30.0)

    @property
    def is_configured(self) -> bool:
        return bool(self._access_token and self._phone_number_id)

    async def send_text(self, to: str, message: str) -> dict[str, Any]:
        """Send a text message via WhatsApp Cloud API."""
        if not self.is_configured:
            raise WhatsAppError("WhatsApp client is not configured")

        url = f"{self._base_url}/{self._phone_number_id}/messages"
        headers = {
            "Authorization": f"Bearer {self._access_token}",
            "Content-Type": "application/json",
        }
        payload = {
            "messaging_product": "whatsapp",
            "recipient_type": "individual",
            "to": to,
            "type": "text",
            "text": {"body": message},
        }

        response = await self._client.post(url, headers=headers, json=payload)
        if response.status_code >= 400:
            raise WhatsAppError(
                f"WhatsApp API error: {response.status_code} {response.text}",
                status_code=response.status_code,
            )
        return response.json()

    async def close(self) -> None:
        await self._client.aclose()

    def verify_signature(self, payload: bytes, signature: str | None) -> bool:
        """Validate X-Hub-Signature-256 using META_APP_SECRET."""
        if not signature or not settings.meta_app_secret:
            return False
        try:
            scheme, _, hash_hex = signature.partition("=")
            if scheme.lower() != "sha256":
                return False
            expected = hmac.new(
                settings.meta_app_secret.encode("utf-8"),
                payload,
                hashlib.sha256,
            ).hexdigest()
            return hmac.compare_digest(expected, hash_hex)
        except (AttributeError, TypeError, ValueError):
            return False
