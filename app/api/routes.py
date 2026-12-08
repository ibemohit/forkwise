import hmac
import json
import logging
from typing import Annotated, Any

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request
from fastapi.responses import HTMLResponse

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


@router.get("/chat", response_class=HTMLResponse)
async def chat_ui() -> HTMLResponse:
    """Simple click-to-chat UI for testing the WhatsApp bot."""
    return HTMLResponse(
        content=r"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Forkwise WhatsApp Bot</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        body { font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; background: #f5f5f5; min-height: 100vh; display: flex; flex-direction: column; align-items: center; justify-content: center; padding: 20px; }
        .card { background: white; border-radius: 16px; padding: 32px; max-width: 420px; width: 100%; box-shadow: 0 4px 20px rgba(0,0,0,0.08); }
        h1 { color: #1a1a1a; margin-bottom: 8px; font-size: 24px; }
        p { color: #666; margin-bottom: 24px; font-size: 14px; }
        .whatsapp-btn { display: flex; align-items: center; justify-content: center; gap: 10px; background: #25d366; color: white; border: none; border-radius: 12px; padding: 16px 24px; font-size: 16px; font-weight: 600; width: 100%; margin-bottom: 20px; cursor: pointer; text-decoration: none; }
        .whatsapp-btn:hover { background: #1eb855; }
        .whatsapp-btn svg { width: 24px; height: 24px; }
        .divider { display: flex; align-items: center; text-align: center; color: #999; font-size: 12px; margin: 20px 0; }
        .divider::before, .divider::after { content: ''; flex: 1; border-bottom: 1px solid #ddd; }
        .input-group { margin-bottom: 14px; }
        .input-group label { display: block; font-size: 12px; color: #666; margin-bottom: 6px; font-weight: 500; }
        .input-group input { width: 100%; padding: 10px; border: 1px solid #ddd; border-radius: 8px; font-size: 14px; }
        .btn-row { display: flex; gap: 10px; margin-bottom: 16px; }
        .btn-row button { flex: 1; padding: 12px; border-radius: 8px; font-size: 14px; font-weight: 600; cursor: pointer; border: none; }
        .btn-whatsapp { background: #25d366; color: white; }
        .btn-whatsapp:hover { background: #1eb855; }
        .btn-test { background: #007bff; color: white; }
        .btn-test:hover { background: #0056b3; }
        .response { margin-top: 16px; padding: 14px; border-radius: 8px; background: #fff; border: 1px solid #eee; font-size: 13px; line-height: 1.5; color: #333; display: none; }
        .response.error { color: #d32f2f; border-color: #ffcdd2; }
        .hint { font-size: 12px; color: #888; margin-top: 8px; }
    </style>
</head>
<body>
    <div class="card">
        <h1>Forkwise Bot</h1>
        <p>Order food via WhatsApp.</p>
        <div class="input-group">
            <label>WhatsApp Business Number</label>
            <input type="text" id="waNumber" value="" placeholder="e.g. 919876543210 (include country code)">
        </div>
        <a id="waLink" class="whatsapp-btn" target="_blank">
            <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><path d="M2 12s3 8 10 8 10-8 10-8-3-8-10-8-10 8-10 8z"/><path d="M12 6.5c-3.2 0-4.3 1.4-4.3 3.1 0 2.8 3.3 5.5 5.8 6.5V18h6v-2.7c3-1 5.8-3.8 5.8-6.9 0-1.7-1.1-3.1-4.3-3.1"/></svg>
            Open Chat in WhatsApp
        </a>
        <div class="divider"><span>Or test directly via API</span></div>
        <div class="input-group">
            <label>Your phone number (sender)</label>
            <input type="text" id="sender" value="9876543210" placeholder="e.g. 9315386601">
        </div>
        <div class="input-group">
            <label>Message</label>
            <input type="text" id="message" value="hello" placeholder="e.g. search biryani">
        </div>
        <div class="btn-row">
            <button class="btn-test" onclick="sendMessage()">Send Test Message</button>
        </div>
        <div id="result" class="response"></div>
        <p class="hint">API key: test-key-123 &nbsp;|&nbsp; Endpoint: /agent/message</p>
    </div>
    <script>
        function updateWhatsAppLink() {
            const num = document.getElementById('waNumber').value.replace(/\D/g, '');
            const link = document.getElementById('waLink');
            if (num) {
                link.href = 'https://wa.me/' + num;
                link.style.display = 'flex';
            } else {
                link.style.display = 'none';
            }
        }
        document.getElementById('waNumber').addEventListener('input', updateWhatsAppLink);
        updateWhatsAppLink();

        async function sendMessage() {
            const sender = document.getElementById('sender').value;
            const message = document.getElementById('message').value;
            const result = document.getElementById('result');
            result.style.display = 'block';
            result.textContent = 'Sending...';
            try {
                const resp = await fetch('/agent/message', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json', 'X-API-Key': 'test-key-123' },
                    body: JSON.stringify({ text: message, from_user_id: sender })
                });
                const data = await resp.json();
                result.className = 'response' + (resp.ok ? '' : ' error');
                result.textContent = JSON.stringify(data, null, 2);
            } catch (e) {
                result.className = 'response error';
                result.textContent = 'Error: ' + e.message;
            }
        }
    </script>
</body>
</html>"""
    )
