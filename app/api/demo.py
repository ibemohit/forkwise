"""Demo routes for the Forkwise chat interface.

Serves a WhatsApp mobile-inspired demo frontend and proxies messages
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
    <meta name="viewport" content="width=device-width, initial-scale=1.0, maximum-scale=1.0, user-scalable=no">
    <title>Forkwise — WhatsApp</title>
    <style>
        * { box-sizing: border-box; margin: 0; padding: 0; }
        :root {
            --wa-green: #25d366;
            --wa-green-dark: #128c7e;
            --wa-light-green: #dcf8c6;
            --wa-dark-green: #075e54;
            --wa-bg: #efe5dd;
            --wa-msg-sent: #dcf8c6;
            --wa-msg-received: #ffffff;
            --wa-msg-system: #ece5dd;
            --wa-text-dark: #1c1e21;
            --wa-text-muted: #767778;
            --wa-text-light: #b7bcc1;
            --wa-border: #e1dddd;
        }
        html, body {
            height: 100%;
            font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Ubuntu, 'Helvetica Neue', sans-serif;
            background: var(--wa-bg);
            color: var(--wa-text-dark);
            overflow: hidden;
            -webkit-tap-highlight-color: transparent;
        }
        body { margin: 0; }
        /* Header - WhatsApp mobile style */
        header {
            background: var(--wa-green-dark);
            color: white;
            height: 56px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            padding: 0 12px;
            box-shadow: 0 1px 2px rgba(0,0,0,0.15);
            position: sticky;
            top: 0;
            z-index: 100;
        }
        header .header-left {
            display: flex;
            align-items: center;
            gap: 10px;
            flex: 1;
            min-width: 0;
        }
        header .avatar {
            width: 36px;
            height: 36px;
            border-radius: 50%;
            background: #757575;
            flex-shrink: 0;
        }
        header .title-group {
            min-width: 0;
        }
        header h1 {
            font-size: 19px;
            font-weight: 600;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        header .subtitle {
            font-size: 12px;
            opacity: 0.85;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        header .header-right {
            display: flex;
            gap: 18px;
            flex-shrink: 0;
        }
        header .icon-btn {
            background: transparent;
            border: none;
            color: white;
            cursor: pointer;
            font-size: 22px;
            padding: 4px;
            display: flex;
            align-items: center;
            justify-content: center;
        }
        header .icon-btn svg { width: 22px; height: 22px; fill: none; stroke: currentColor; stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round; }
        /* Chat area */
        #chat-container {
            flex: 1;
            overflow-y: auto;
            padding: 16px 10px 4px 10px;
            background: var(--wa-bg);
            display: flex;
            flex-direction: column-reverse;
        }
        #messages {
            display: flex;
            flex-direction: column-reverse;
            gap: 6px;
            width: 100%;
        }
        /* Message bubble */
        .message {
            max-width: 72%;
            padding: 8px 12px;
            border-radius: 12px;
            font-size: 15px;
            line-height: 1.4;
            position: relative;
            word-wrap: break-word;
            clear: both;
        }
        .message.sent {
            float: right;
            background: var(--wa-msg-sent);
            border-bottom-right-radius: 2px;
        }
        .message.received {
            float: left;
            background: var(--wa-msg-received);
            border-bottom-left-radius: 2px;
            box-shadow: 0 1px 2px rgba(0,0,0,0.1);
        }
        .message.system {
            float: none;
            margin: 16px auto 0 auto;
            max-width: 88%;
            background: var(--wa-msg-system);
            color: var(--wa-text-light);
            font-size: 12px;
            padding: 6px 10px;
            border-radius: 20px;
            text-align: center;
            clear: both;
        }
        .msg-content {
            position: relative;
            display: inline-block;
        }
        .timestamp {
            font-size: 11px;
            color: var(--wa-text-light);
            margin-top: 3px;
            display: block;
            text-align: right;
        }
        .message.sent .timestamp { color: rgba(0,0,0,0.45); }
        .message.received .timestamp { color: rgba(0,0,0,0.45); }
        .read-receipts {
            font-size: 11px;
            color: var(--wa-text-light);
            margin-top: 2px;
            display: block;
            text-align: right;
        }
        .message.sent .read-receipts { color: #202927; }
        /* Cards */
        .card {
            border: 1px solid #dcdcdc;
            border-radius: 10px;
            padding: 6px 8px;
            margin: 4px 0;
            background: #ffffff;
            clear: both;
            max-width: 72%;
        }
        .card.sent { float: right; }
        .card.received { float: left; }
        .card.system { float: none; margin: 10px auto 0 auto; max-width: 88%; border-color: #e1dddd; background: #ffffff; }
        .card-header { font-weight: 700; font-size: 14px; margin-bottom: 5px; color: #1c1e21; }
        .card-item { display: flex; justify-content: space-between; align-items: center; padding: 4px 0; border-bottom: 1px solid #f0f0f0; font-size: 13px; }
        .card-item:last-child { border-bottom: none; }
        .card-item .name { max-width: 150px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
        .card-item .price { color: #1c1e21; font-weight: 600; }
        .card-item .qty { color: #667781; font-size: 12px; }
        .btn-primary {
            background: var(--wa-dark-green);
            color: white;
            border: none;
            border-radius: 20px;
            padding: 5px 14px;
            font-size: 13px;
            font-weight: 700;
            cursor: pointer;
            margin-top: 5px;
            display: inline-block;
            text-decoration: none;
        }
        .btn-primary:hover { background: var(--wa-green-dark); }
        .btn-secondary {
            background: transparent;
            color: var(--wa-dark-green);
            border: 1px solid var(--wa-dark-green);
            border-radius: 20px;
            padding: 5px 14px;
            font-size: 13px;
            cursor: pointer;
            margin-top: 5px;
            display: inline-block;
            text-decoration: none;
        }
        .btn-secondary:hover { background: rgba(7,94,84,0.1); }
        /* Typing indicator */
        .typing-indicator {
            float: left;
            padding: 8px 12px;
            font-size: 13px;
            color: var(--wa-text-muted);
            margin-bottom: 4px;
            clear: both;
            max-width: 72%;
            display: none;
        }
        .typing-indicator span { display: inline-block; width: 6px; height: 6px; background: #999; border-radius: 50%; margin: 0 2px; animation: bounce 1.4s infinite both; }
        .typing-indicator span:nth-child(2) { animation-delay: 0.2s; }
        .typing-indicator span:nth-child(3) { animation-delay: 0.4s; }
        @keyframes bounce { 0%, 100% { transform: translateY(0); } 50% { transform: translateY(-4px); } }
        /* Footer / input */
        footer {
            background: white;
            padding: 8px 10px;
            display: flex;
            gap: 8px;
            align-items: center;
            box-shadow: 0 -1px 3px rgba(0,0,0,0.1);
            position: sticky;
            bottom: 0;
            z-index: 100;
        }
        #message-input {
            flex: 1;
            padding: 12px 16px;
            border: 1px solid #dddfe2;
            border-radius: 24px;
            font-size: 15px;
            outline: none;
            background: #f0f2f5;
        }
        #message-input:focus { border-color: #007bff; background: #ffffff; }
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
        .icon-btn-second { background: transparent; border: none; color: #767778; cursor: pointer; font-size: 22px; padding: 4px; flex-shrink: 0; }
        .icon-btn-second svg { width: 22px; height: 22px; fill: none; stroke: currentColor; stroke-width: 2.2; stroke-linecap: round; stroke-linejoin: round; }
        /* Empty state */
        .empty-state {
            float: none;
            margin: 40px auto 0 auto;
            max-width: 88%;
            text-align: center;
            color: var(--wa-text-muted);
            font-size: 15px;
            clear: both;
        }
        /* Error banner */
        .error-banner {
            background: #ffeaea;
            color: #c00;
            padding: 8px 12px;
            border-radius: 10px;
            font-size: 13px;
            margin: 8px auto 0 auto;
            max-width: 92%;
            display: none;
            text-align: center;
            clear: both;
        }
        /* Data section within messages */
        .data-section { margin-top: 6px; font-size: 13px; clear: both; }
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
        /* Scrollbar */
        ::-webkit-scrollbar { width: 6px; }
        ::-webkit-scrollbar-track { background: transparent; }
        ::-webkit-scrollbar-thumb { background: rgba(0,0,0,0.2); border-radius: 3px; }
        /* Desktop: max-width chat container */
        @media (min-width: 600px) {
            body { display: flex; justify-content: center; align-items: center; }
            #app-wrap {
                width: 100%;
                max-width: 420px;
                height: 100vh;
                display: flex;
                flex-direction: column;
                background: var(--wa-bg);
            }
            header { position: relative; }
            footer { position: relative; }
        }
    </style>
</head>
<body>
    <div id="app-wrap">
        <header>
            <div class="header-left">
                <div class="avatar"></div>
                <div class="title-group">
                    <h1>Forkwise Bot</h1>
                    <div class="subtitle">Online</div>
                </div>
            </div>
            <div class="header-right">
                <button class="icon-btn" aria-label="Search"><svg viewBox="0 0 24 24"><circle cx="11" cy="11" r="8" stroke="currentColor" stroke-width="2"/><path d="M21 21l-4.3-4.3" stroke="currentColor" stroke-width="2"/></svg></button>
                <button class="icon-btn" aria-label="More options"><svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="1" fill="currentColor"/><circle cx="19" cy="12" r="1" fill="currentColor"/><circle cx="5" cy="12" r="1" fill="currentColor"/></svg></button>
            </div>
        </header>
        <div class="error-banner" id="error-banner"></div>
        <div id="chat-container">
            <div id="messages">
                <div class="message system">
                    Welcome to Forkwise! Try: <i>search biryani</i>, <i>menu</i>, <i>cart</i>, <i>order</i>, <i>track order o1</i>.
                    <span class="timestamp">Now</span>
                </div>
            </div>
        </div>
        <div class="typing-indicator" id="typing">
            <span></span><span></span><span></span>
        </div>
        <footer>
            <button class="icon-btn-second" aria-label="Attach"><svg viewBox="0 0 24 24"><path d="M22 2H11l-9 9 5 9 12-13z" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
            <input type="text" id="message-input" placeholder="Type a message…" autocomplete="off" spellcheck="false">
            <button id="send-btn" aria-label="Send"><svg viewBox="0 0 24 24"><path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg></button>
        </footer>
    </div>
    <script>
        const API_BASE = '';
        const SENDER_ID = '9315386601';
        const messagesEl = document.getElementById('messages');
        const inputEl = document.getElementById('message-input');
        const sendBtn = document.getElementById('send-btn');
        const errorBanner = document.getElementById('error-banner');
        const typingEl = document.getElementById('typing');

        let isSending = false;

        function addMessage(text, type = 'received', data = null) {
            const div = document.createElement('div');
            div.className = 'message ' + type;
            div.textContent = text;
            const ts = document.createElement('span');
            ts.className = 'timestamp';
            ts.textContent = new Date().toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });
            div.appendChild(ts);
            if (type === 'sent') {
                const rr = document.createElement('span');
                rr.className = 'read-receipts';
                rr.textContent = '\u2714\u2714';
                div.appendChild(rr);
            }
            messagesEl.appendChild(div);

            if (data) {
                const card = document.createElement('div');
                card.className = 'card ' + type;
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
            const price = item.price !== undefined ? '\u20B9' + item.price : '';
            const qty = item.qty !== undefined ? '\u00d7' + item.qty : '';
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
                sendBtn.innerHTML = '<svg viewBox="0 0 24 24"><path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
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

                addMessage(data.message, 'received', data.data || null);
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

        try { inputEl.focus(); } catch (e) {}

        scrollToBottom();
    </script>
</body>
</html>"""

# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get("/", response_class=HTMLResponse)
async def demo_index() -> HTMLResponse:
    """Serve the WhatsApp mobile-inspired chat demo interface."""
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
