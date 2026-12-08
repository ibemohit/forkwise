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
from app.security import is_allowed_sender, log_sender

logger = logging.getLogger(__name__)

router = APIRouter()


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

    if not is_allowed_sender(request.from_user_id):
        logger.warning(
            "Denied agent message from sender %s", log_sender(request.from_user_id)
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

    agent: FoodAgent | None = _state.agent if _state is not None else None
    handler = WhatsAppHandler(agent=agent, client=client)
    results = await handler.handle_incoming(payload)

    await client.close()

    return {"status": "ok", "processed": len(results)}


router.include_router(whatsapp_router, prefix="/whatsapp")
