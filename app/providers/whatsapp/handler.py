"""WhatsApp webhook event handler.

Connects incoming WhatsApp webhook events to the Forkwise FoodAgent and sends
responses back via the WhatsApp Cloud API.
"""

import logging
from typing import Any, ClassVar

from app.agent.agent import FoodAgent
from app.providers.whatsapp.client import WhatsAppClient
from app.security import is_allowed_sender, log_sender

logger = logging.getLogger(__name__)


class WhatsAppHandler:
    """Handle incoming WhatsApp webhook events and route them to the agent.

    Duplicate protection uses a class-level :data:`_processed_ids` set that
    lives in process memory only. Production limitations:

    * Memory-resident dedup is lost on restart or redeploy.
    * With multiple workers/processes, each worker has its own set — the same
      message ID could be processed more than once across workers.
    * The set is unbounded and grows with message volume; for long-running
      deployments, replace it with a Redis-backed or database-backed dedup
      store keyed by message ID with a TTL.

    For single-worker local development this is sufficient. For production,
    swap this out before deploying to multiple replicas.
    """

    def __init__(self, agent: FoodAgent | None, client: WhatsAppClient) -> None:
        self._agent = agent
        self._client = client

    _processed_ids: ClassVar[set[str]] = set()

    def is_duplicate(self, message_id: str) -> bool:
        """Check if a message ID has already been processed."""
        if message_id in self._processed_ids:
            return True
        self._processed_ids.add(message_id)
        return False

    def _extract_messages(self, body: dict[str, Any]) -> list[dict[str, Any]]:
        """Extract message events from a WhatsApp webhook payload."""
        messages: list[dict[str, Any]] = []
        entries = body.get("entry", [])
        for entry in entries:
            for change in entry.get("changes", []):
                value = change.get("value", {})
                messages.extend(value.get("messages", []))
        return messages

    async def handle_incoming(self, body: dict[str, Any]) -> list[dict[str, Any]]:
        """Process all messages in a webhook payload.

        Returns a list of result dicts describing what was done for each message.
        """
        results: list[dict[str, Any]] = []
        for msg in self._extract_messages(body):
            message_id = msg.get("id", "")
            from_number = msg.get("from", "")

            # Sender allowlist check: denied senders get no agent call, no reply
            if not is_allowed_sender(from_number):
                logger.warning(
                    "Denied WhatsApp message from sender %s", log_sender(from_number)
                )
                continue

            if message_id and self.is_duplicate(message_id):
                continue

            from_number = msg.get("from", "")
            message_type = msg.get("type", "")

            if message_type != "text":
                results.append(
                    {
                        "message_id": message_id,
                        "status": "unsupported_type",
                        "type": message_type,
                    }
                )
                await self._send_text(
                    from_number,
                    "I only support text messages for now. Please type your request.",
                )
                continue

            text_body = msg.get("text", {}).get("body", "")
            if not text_body:
                results.append(
                    {"message_id": message_id, "status": "empty_text", "skipped": True}
                )
                continue

            if self._agent is None:
                await self._send_text(
                    from_number,
                    "The assistant is not available right now. Please try again later.",
                )
                results.append(
                    {
                        "message_id": message_id,
                        "status": "agent_unavailable",
                        "from": from_number,
                    }
                )
                continue

            reply = await self._agent.handle(from_number, text_body)

            await self._send_text(from_number, reply.message)

            results.append(
                {
                    "message_id": message_id,
                    "status": "handled",
                    "from": from_number,
                    "needs_clarification": reply.needs_clarification,
                }
            )

        return results

    async def _send_text(self, to: str, message: str) -> None:
        if not self._client.is_configured:
            return
        try:
            await self._client.send_text(to, message)
        except Exception:  # noqa: BLE001, S110 - fire-and-send, never raise
            pass
