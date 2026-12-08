"""Demo routes for the Forkwise chat interface.

Serves a WhatsApp Web-inspired demo frontend and proxies messages
to the agent backend without exposing API keys to the frontend.
"""

import logging
import os
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import HTMLResponse

from app.agent.agent import AgentReply, FoodAgent
from app.api.routes import _is_allowed_sender
from app.api.schemas import MessageRequest, MessageResponse
from app.config import settings
from app.dependencies import _state, get_agent

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/demo")

CHAT_HTML = r"""<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Forkwise — WhatsApp Demo</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        :root {
            --wa-green: #25d366;
            --wa-green-dark: #128c7e;
            --bg: #efe5dd;
            --chat-bg: #efe5dd;
            --msg-sent: #dcf8c6;
            --msg-received: #ffffff;
            --msg-system: #e0e0e0;
            --text-dark: #1c1e21;
            --text-muted: #767778;
            --border: #dde4ed;
        }
        body {
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Ubuntu, sans-serif;
            background: var(--bg);
            min-height: 100vh;
            display: flex;
            flex-direction: column;
            color: var(--text-dark);
        }
        header {
            background: var(--wa-green-dark);
            color: white;
            padding: 12px 16px;
            display: flex;
            align-items: center;
            gap: 10px;
            box-shadow: 0 1px 2px rgba(0,0,0,0.15);
        }
        header h1 { font-size: 18px; font-weight: 600; }
        header .subtitle { font-size: 12px; opacity: 0.9; margin-top: 2px; }
        main { flex: 1; overflow: hidden; display: flex; flex-direction: column; max-width: 100vw; }
        #chat-container {
            flex: 1;
            overflow-y: auto;
            padding: 20px 10px;
            display: flex;
            flex-direction: column-reverse;
            background: var(--chat-bg);
            background-image:
                linear-gradient(135deg, #d9efe3 25%, transparent 25%),
                linear-gradient(225deg, #d9efe3 25%, transparent 25%);
            background-size: 20px 20px;
            background-position: 0 0, 10px 10px;
        }
        #messages {
            display: flex;
            flex-direction: column;
            align-self: flex-end;
            gap: 8px;
            max-width: 100%;
        }
        .message {
            max-width: 70%;
            padding: 8px 12px;
            border-radius: 12px;
            font-size: 14px;
            line-height: 1.4;
            margin-bottom: 2px;
            position: relative;
            word-wrap: break-word;
        }
        .message.sent {
            align-self: flex-end;
            background: var(--msg-sent);
            border-bottom-right-radius: 2px;
        }
        .message.received {
            align-self: flex-start;
            background: var(--msg-received);
            border-bottom-left-radius: 2px;
            box-shadow: 0 1px 1px rgba(0,0,0,0.08);
        }
        .message.system {
            align-self: center;
            max-width: 90%;
            text-align: center;
            background: var(--msg-system);
            color: #666;
            font-size: 12px;
            padding: 4px 10px;
            border-radius: 20px;
        }
        .timestamp { font-size: 10px; color: var(--text-muted); margin-top: 4px; display: block; text-align: right; }
        .message.sent .timestamp { color: rgba(0,0,0,0.45); }
        .message.received .timestamp { color: rgba(0,0,0,0.45); }
        .card {
            border: 1px solid #dcdcdc;
            border-radius: 10px;
            padding: 8px 10px;
            margin: 6px 0;
            background: #ffffff;
        }
        .card-header { font-weight: 700; font-size: 14px; margin-bottom: 6px; color: #1c1e21; }
        .card-item { display: flex; justify-content: space-between; align-items: center; padding: 4px 0; border-bottom: 1px solid #f0f0f0; font-size: 13px; }
        .card-item:last-child { border-bottom: none; }
        .card-item .price { color: #1c1e21; font-weight: 600; }
        .card-item .name { max-width: 140px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .btn-primary {
            background: var(--wa-green);
            color: white;
            border: none;
            border-radius: 20px;
            padding: 6px 16px;
            font-size: 13px;
            font-weight: 700;
            cursor: pointer;
            margin-top: 6px;
        }
        .btn-primary:hover { background: var(--wa-green-dark); }
        .btn-secondary {
            background: transparent;
            color: #007bff;
            border: none;
            border-radius: 20px;
            padding: 6px 16px;
            font-size: 13px;
            cursor: pointer;
            margin-top: 6px;
        }
        .btn-secondary:hover { text-decoration: underline; }
        .typing-indicator {
            align-self: flex-start;
            padding: 8px 12px;
            font-size: 13px;
            color: var(--text-muted);
            margin-bottom: 4px;
            display: none;
        }
        .typing-indicator span { display: inline-block; width: 6px; height: 6px; background: #999; border-radius: 50%; margin: 0 2px; animation: bounce 1.4s infinite both; }
        .typing-indicator span:nth-child(2) { animation-delay: 0.2s; }
        .typing-indicator span:nth-child(3) { animation-delay: 0.4s; }
        @keyframes bounce { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-4px); } }
        footer {
            background: white;
            padding: 10px 16px;
            display: flex;
            gap: 10px;
            align-items: center;
            box-shadow: 0 -1px 2px rgba(0,0,0,0.1);
        }
        #message-input {
            flex: 1;
            padding: 12px 16px;
            border: 1px solid #dddfe2;
            border-radius: 24px;
            font-size: 14px;
            outline: none;
        }
        #message-input:focus { border-color: #007bff; }
        #send-btn {
            background: var(--wa-green);
            color: white;
            border: none;
            border-radius: 50%;
            width: 44px;
            height: 44px;
            display: flex;
            align-items: center;
            justify-content: center;
            cursor: pointer;
            flex-shrink: 0;
        }
        #send-btn:hover { background: var(--wa-green-dark); }
        #send-btn:disabled { background: #adb8b8; cursor: not-allowed; }
        #send-btn svg { width: 24px; height: 24px; fill: white; }
        .empty-state {
            align-self: center;
            margin-top: 40px;
            text-align: center;
            color: var(--text-muted);
            font-size: 14px;
        }
        .error-banner {
            background: #ffeaea;
            color: #c00;
            padding: 8px 12px;
            border-radius: 8px;
            font-size: 12px;
            margin: 8px auto;
            max-width: 90%;
            display: none;
            text-align: center;
        }
        .hidden { display: none !important; }
        .data-section { margin-top: 8px; font-size: 13px; }
        .json-data {
            background: #f5f5f5;
            border: 1px solid #ddd;
            border-radius: 6px;
            padding: 8px;
            font-family: monospace;
            font-size: 11px;
            overflow-x: auto;
            white-space: pre-wrap;
            margin-top: 4px;
            color: #555;
        }
    </style>
</head>
<body>
    <header>
        <div style="width: 24px; height: 24px; background: white; border-radius: 4px;"></div>
        <div>
            <h1>Forkwise</h1>
            <div class="subtitle">WhatsApp Demo · Food Ordering Assistant</div>
        </div>
    </header>
    <div class="error-banner" id="error-banner"></div>
    <main>
        <div id="chat-container">
            <div id="messages">
                <div class="message system">
                    Welcome to Forkwise! Try: <i>search biryani</i>, <i>menu</i>, <i>cart</i>, <i>order</i>, <i>track order o1</i>.
                </div>
            </div>
        </div>
        <footer>
            <input type="text" id="message-input" placeholder="Type a message…" autocomplete="off">
            <button id="send-btn" aria-label="Send"><svg viewBox="0 0 24 24"><path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
        </footer>
    </main>
    <script>
        const API_BASE = '';
        const SENDER_ID = 'demo-user';
        const messagesEl = document.getElementById('messages');
        const inputEl = document.getElementById('message-input');
        const sendBtn = document.getElementById('send-btn');
        const errorBanner = document.getElementById('error-banner');
        const typingEl = document.createElement('div');
        typingEl.className = 'typing-indicator';
        typingEl.innerHTML = '<span></span><span></span><span></span>';

        let isSending = false;

        function addMessage(text, type = 'received', data = null, html = false) {
            const div = document.createElement('div');
            div.className = 'message ' + type;
            div.textContent = '';
            if (html) {
                div.innerHTML = text;
            } else {
                div.textContent = text;
            }
            const ts = document.createElement('span');
            ts.className = 'timestamp';
            ts.textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
            div.appendChild(ts);
            messagesEl.appendChild(div);

            if (data) {
                const card = document.createElement('div');
                card.className = 'card data-section';
                card.innerHTML = renderCard(data);
                div.parentNode.insertBefore(card, div.nextSibling);
            }

            scrollToBottom();
        }

        function renderCard(data) {
            if (Array.isArray(data)) {
                let html = '<div class="card-header">Results</div>';
                for (const item of data) {
                    html += renderCardItem(item);
                }
                return html;
            }
            if (data && typeof data === 'object') {
                if (data.items) {
                    let html = '<div class="card-header">Your Cart</div>';
                    for (const item of data.items) {
                        html += renderCardItem(item);
                    }
                    return html;
                }
                return '<div class="json-data">' + escapeHtml(JSON.stringify(data, null, 2)) + '</div>';
            }
            return '';
        }

        function renderCardItem(item) {
            const name = item.name || item.item || '';
            const price = item.price !== undefined ? '₹' + item.price : '';
            const qty = item.qty !== undefined ? '×' + item.qty : '';
            return '<div class="card-item">' +
                '<span class="name">' + escapeHtml(name + ' ' + qty) + '</span>' +
                (price ? '<span class="price">' + escapeHtml(price) + '</span>' : '') +
                '</div>';
        }

        function escapeHtml(text) {
            if (!text) return '';
            return text.replace(/[&<>"']/g, m => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[m]));
        }

        function showError(msg) {
            errorBanner.textContent = msg;
            errorBanner.style.display = 'block';
            setTimeout(() => { errorBanner.style.display = 'none'; }, 5000);
        }

        function showTyping(show) {
            typingEl.style.display = show ? 'block' : 'none';
            if (show) {
                const container = document.getElementById('chat-container');
                container.appendChild(typingEl);
                scrollToBottom();
            } else {
                typingEl.remove();
            }
        }

        function scrollToBottom() {
            const container = document.getElementById('chat-container');
            container.scrollTop = container.scrollHeight;
        }

        function setSending(sending) {
            isSending = sending;
            sendBtn.disabled = sending;
            inputEl.disabled = sending;
            if (sending) {
                sendBtn.innerHTML = '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="10" fill="none" stroke="currentColor" stroke-width="3" stroke-dasharray="30" stroke-dashoffset="30"><animate attributeName="stroke-dashoffset" from="30" to="0" dur="1s" repeatCount="indefinite"/></circle></svg>';
            } else {
                sendBtn.innerHTML = '<svg viewBox="0 0 24 24"><path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" fill="none" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/></svg>';
            }
        }

        async function sendMessage() {
            const text = inputEl.value.trim();
            if (!text || isSending) return;

            addMessage(text, 'sent');
            inputEl.value = '';
            showTyping(true);
            setSending(true);

            try {
                const resp = await fetch(API_BASE + '/demo/message', {
                    method: 'POST',
                    headers: { 'Content-Type': 'application/json' },
                    body: JSON.stringify({ text: text, from_user_id: SENDER_ID })
                });
                const data = await resp.json();

                if (!resp.ok) {
                    showError(data.detail || 'Request failed');
                    addMessage('Sorry, something went wrong. Please try again.', 'received');
                    return;
                }

                addMessage(data.message, 'received', data.data || null, data.needs_clarification ? false : false);
            } catch (err) {
                showError(err.message);
                addMessage('Sorry, unable to connect. Please try again.', 'received');
            } finally {
                showTyping(false);
                setSending(false);
            }
        }

        sendBtn.addEventListener('click', sendMessage);
        inputEl.addEventListener('keypress', (e) => {
            if (e.key === 'Enter') sendMessage();
        });

        // Load backend status
        async function loadStatus() {
            try {
                const resp = await fetch(API_BASE + '/demo/status');
                const data = await resp.json();
                document.title = 'Forkwise — ' + (data.agent_backend || 'unknown') + ' Demo';
            } catch (e) {
                // Ignore status errors
            }
        }
        loadStatus();
    </script>
</body>
</html>"""

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/", response_class=HTMLResponse)
async def demo_index() -> HTMLResponse:
    """Serve the WhatsApp Web-inspired chat demo interface."""
    return HTMLResponse(content=CHAT_HTML)


@router.post("/message", response_model=MessageResponse)
async def demo_message(
    request: MessageRequest,
    agent: Annotated[FoodAgent, Depends(get_agent)] = None,
) -> MessageResponse:
    """Proxy a chat message to the agent backend.

    No API key is required for the demo endpoint, but the sender
    allowlist is still enforced.
    """
    if not _is_allowed_sender(request.from_user_id):
        raise HTTPException(status_code=403, detail="sender not allowed")

    reply: AgentReply = await agent.handle(
        request.from_user_id or "demo-user", request.text
    )
    return MessageResponse(
        message=reply.message,
        needs_clarification=reply.needs_clarification,
        data=reply.data,
    )


@router.get("/status")
async def demo_status() -> dict[str, Any]:
    """Return backend health/status for the demo configuration panel."""
    health = {"status": "unknown"}
    database = {"database": "unknown"}
    agent_backend = os.environ.get("AGENT_BACKEND", "ollama")
    agent_ready = _state is not None and _state.agent is not None

    try:
        from app.database import check_connection

        available = await check_connection()
        database = {"database": "ok" if available else "unavailable"}
        health = {"status": "ok" if available else "degraded"}
    except Exception as exc:  # noqa: BLE001 - demo status endpoint must not crash
        database = {"database": "error", "detail": str(exc)}
        health = {"status": "error", "detail": str(exc)}

    return {
        "health": health,
        "database": database,
        "agent_backend": agent_backend,
        "agent_ready": agent_ready,
        "orders_enabled": settings.orders_enabled,
        "allowed_senders_configured": bool(settings.allowed_senders.strip()),
    }
