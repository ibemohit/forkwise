import hmac
import json
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request

from app.agent.agent import FoodAgent
from app.api.schemas import MessageRequest, MessageResponse
from app.config import settings
from app.dependencies import _state, get_agent
from app.providers.whatsapp.client import WhatsAppClient
from app.providers.whatsapp.handler import WhatsAppHandler

logger = logging.getLogger(__name__)

router = APIRouter()


def _parse_allowed_senders() -> set[str]:
    """Parse ALLOWED_SENDERS env var into a set of strings.

    Entries are digits-only phone numbers (without "+") or alphanumeric BSUIDs.
    Empty string means deny all.
    """
    raw = settings.allowed_senders.strip()
    if not raw:
        return set()
    return {s.strip() for s in raw.split(",") if s.strip()}


def _is_allowed_sender(sender: str | None) -> bool:
    """Check if a sender is on the allowlist.

    Also accepts a BSUID in from_user_id/user_id.
    Empty allowlist means deny all.
    """
    allowed = _parse_allowed_senders()
    if not allowed:
        return False
    if sender is None:
        return False
    return sender in allowed


def _log_sender(sender: str | None) -> str:
    """Return a safe log representation of a sender (last 2 digits only)."""
    if sender is None:
        return "unknown"
    digits = "".join(c for c in sender if c.isdigit())
    if len(digits) <= 2:
        return "**"
    return "**" + digits[-2:]


def _require_api_key(x_api_key: str | None) -> None:
    """Require X-API-Key header matching AGENT_API_KEY.

    401 on mismatch, 503 if AGENT_API_KEY is unset.
    """
    if not settings.agent_api_key:
        raise HTTPException(status_code=503, detail="agent not configured")
    if x_api_key is None or not hmac.compare_digest(x_api_key, settings.agent_api_key):
        raise HTTPException(status_code=401, detail="invalid API key")


@router.post("/agent/message", response_model=MessageResponse)
async def agent_message(
    request: MessageRequest,
    x_api_key: Annotated[str | None, Header(alias="X-API-Key")] = None,
    agent: Annotated[FoodAgent, Depends(get_agent)] = None,
) -> MessageResponse:
    _require_api_key(x_api_key)

    if not _is_allowed_sender(request.from_user_id):
        logger.warning(
            "Denied agent message from sender %s", _log_sender(request.from_user_id)
        )
        raise HTTPException(status_code=403, detail="sender not allowed")

    reply = await agent.handle(request.from_user_id or "unknown", request.text)
    return MessageResponse(
        message=reply.message,
        needs_clarification=reply.needs_clarification,
        data=reply.data,
    )


@router.get("/ready")
async def ready() -> dict[str, str]:
    return {"status": "ready"}


# WhatsApp webhook router (mounted under /api/whatsapp)
whatsapp_router = APIRouter()


@whatsapp_router.get("/webhook")
async def whatsapp_verify(
    hub_mode: str | None = Query(None, alias="hub.mode"),
    hub_challenge: str | None = Query(None, alias="hub.challenge"),
    hub_verify_token: str | None = Query(None, alias="hub.verify_token"),
) -> dict[str, str] | int:
    """Meta webhook verification challenge.

    Uses hmac.compare_digest for constant-time comparison. Refuses when
    WHATSAPP_VERIFY_TOKEN is empty.
    """
    if not settings.whatsapp_verify_token:
        raise HTTPException(status_code=503, detail="webhook not configured")

    if hub_mode == "subscribe" and hub_challenge:
        if not hmac.compare_digest(
            hub_verify_token or "", settings.whatsapp_verify_token
        ):
            raise HTTPException(status_code=403, detail="verification token mismatch")
        return int(hub_challenge)
    raise HTTPException(status_code=400, detail="missing verification parameters")


@whatsapp_router.post("/webhook")
async def whatsapp_incoming(
    request: Request,
    x_hub_signature_256: str | None = Header(None, alias="x-hub-signature-256"),
) -> dict[str, Any]:
    """Receive WhatsApp messages and delivery statuses from Meta."""
    body = await request.body()

    if not settings.meta_app_secret or not settings.whatsapp_access_token:
        raise HTTPException(status_code=503, detail="WhatsApp not configured")

    client = WhatsAppClient()
    if not client.verify_signature(body, x_hub_signature_256):
        raise HTTPException(status_code=401, detail="invalid signature")

    payload = json.loads(body)

    # Sender allowlist check before agent call: filter out denied senders
    all_messages = _extract_all_messages(payload)
    allowed_messages = []
    for msg in all_messages:
        from_number = msg.get("from", "")
        if not _is_allowed_sender(from_number):
            logger.warning(
                "Denied WhatsApp message from sender %s",
                _log_sender(from_number),
            )
            continue
        allowed_messages.append(msg)

    agent: FoodAgent | None = _state.agent if _state is not None else None
    handler = WhatsAppHandler(agent=agent, client=client)
    results = await handler.handle_incoming(payload, allowed_messages)

    await client.close()

    return {"status": "ok", "processed": len(results)}


def _extract_all_messages(body: dict[str, Any]) -> list[dict[str, Any]]:
    """Extract all message events from a WhatsApp webhook payload."""
    messages: list[dict[str, Any]] = []
    entries = body.get("entry", [])
    for entry in entries:
        for change in entry.get("changes", []):
            value = change.get("value", {})
            messages.extend(value.get("messages", []))
    return messages


router.include_router(whatsapp_router, prefix="/whatsapp")
