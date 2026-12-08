import hashlib
import hmac
import json
import logging
import re
import secrets
import time
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, ClassVar, Protocol, runtime_checkable

from app.providers.base import FoodProvider
from app.providers.errors import ProviderError
from app.providers.models import Cart, OrderConfirmation, validate_address_id

logger = logging.getLogger(__name__)

# A model client is an async callable: (model_name, prompt) -> raw text.
ModelClient = Callable[[str, str], Awaitable[str]]

_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


def _validate_id(value: str, field_name: str) -> str:
    """Validate restaurant_id / order_id against the allowed pattern."""
    if not _ID_RE.match(value or ""):
        raise ProviderError(f"Invalid {field_name}: {value!r}")
    return value


@dataclass
class Intent:
    action: str = "unknown"
    query: str | None = None
    restaurant_id: str | None = None
    address_id: str | None = None
    payment_method: str | None = None
    order_id: str | None = None
    clarification: str | None = None


@runtime_checkable
class IntentInterpreter(Protocol):
    async def interpret(self, text: str) -> Intent: ...


@dataclass
class AgentReply:
    message: str
    data: Any = None
    needs_clarification: bool = False


@dataclass
class PendingAddress:
    """Per-sender pending address choice with the page of addresses shown."""

    sender: str
    page: int
    addresses: list[dict[str, Any]]
    expires_at: float


@dataclass
class PendingOrder:
    """A pending order confirmation awaiting user CONFIRM."""

    sender: str
    cart: Cart
    cart_hash: str
    code: str
    payment_method: str
    expires_at: float


def _cart_hash(cart: Cart) -> str:
    """Stable hash of a cart for change detection."""
    return hashlib.sha256(
        json.dumps(cart.model_dump(mode="json"), sort_keys=True).encode()
    ).hexdigest()


def _generate_code() -> str:
    """Generate a 4-character confirmation code."""
    return secrets.token_hex(2).upper()


# Per-sender pending address choice (page + addresses), 5-minute expiry.
_pending_addresses: dict[str, PendingAddress] = {}

# Per-sender pending order confirmation, 5-minute expiry.
_pending_orders: dict[str, PendingOrder] = {}


def _extract_json(raw: str) -> str:
    """Extract a JSON object from text, stripping think blocks and fences.

    Strips ##think##...##/think## blocks FIRST (before fences) so that a think
    block containing braces does not corrupt JSON extraction. Then extracts
    content from markdown code fences (keeping inner content). Finally falls
    back to finding the first {...} pair.
    """
    # Strip ##think##...##/think## blocks first
    raw = re.sub(r"##think##.*?##/think##", "", raw, flags=re.DOTALL)
    # Extract content from markdown code fences (keep inner content)
    fence_match = re.search(r"```(?:json)?\s*\n?(.*?)\n?```", raw, flags=re.DOTALL)
    if fence_match:
        raw = fence_match.group(1)
    else:
        # No code fences, remove any remaining fence markers
        raw = re.sub(r"```", "", raw)
    # Find the first JSON object
    start = raw.find("{")
    end = raw.rfind("}")
    if start != -1 and end != -1 and end > start:
        return raw[start : end + 1]
    return raw.strip()


def _parse_intent(raw: str) -> Intent:
    try:
        payload = json.loads(raw)
        if not isinstance(payload, dict):
            raise TypeError("not an object")
        action = str(payload.get("action", "unknown"))
        if action not in {"search", "menu", "cart", "order", "track", "unknown"}:
            return Intent(action="unknown", clarification="I did not understand that.")
        return Intent(
            action=action,
            query=payload.get("query"),
            restaurant_id=payload.get("restaurant_id"),
            address_id=payload.get("address_id"),
            payment_method=payload.get("payment_method"),
            order_id=payload.get("order_id"),
            clarification=payload.get("clarification"),
        )
    except (ValueError, TypeError):
        return Intent(action="unknown", clarification="I could not read that request.")


class OllamaInterpreter:
    """Ollama-powered intent interpreter.

    Sends a system prompt plus the user text with temperature 0 inside
    ``options``, a JSON schema in Ollama's ``format`` field restricted to the
    allowed actions, and ``think`` disabled for qwen3. Strips ``<think>...</think>``
    blocks as a fallback.
    """

    SYSTEM_PROMPT = """You are an intent classifier for a food ordering assistant.

Return ONLY a JSON object with these fields:
- action: one of "search", "menu", "cart", "order", "track", "unknown"
- query: search query string (for search)
- restaurant_id: restaurant identifier (for menu)
- address_id: delivery address identifier (for search)
- payment_method: payment method (for order)
- order_id: order identifier (for track)
- clarification: clarification question if action is unknown

Do NOT include a "confirmed" field. Confirmation is handled by the user
sending "CONFIRM <code>" after reviewing an order summary.

Examples:
User: "search biryani near me"
{"action": "search", "query": "biryani", "address_id": "addr1"}

User: "show me the menu for r1"
{"action": "menu", "restaurant_id": "r1"}

User: "what's in my cart"
{"action": "cart"}

User: "place my order with cash on delivery"
{"action": "order", "payment_method": "cod"}

User: "where is order o123"
{"action": "track", "order_id": "o123"}

User: "hello"
{"action": "unknown", "clarification": "I can help with search, menu, cart, order, track."}"""

    JSON_SCHEMA: ClassVar[dict[str, Any]] = {
        "type": "object",
        "properties": {
            "action": {
                "type": "string",
                "enum": ["search", "menu", "cart", "order", "track", "unknown"],
            },
            "query": {"type": "string"},
            "restaurant_id": {"type": "string"},
            "address_id": {"type": "string"},
            "payment_method": {"type": "string"},
            "order_id": {"type": "string"},
            "clarification": {"type": "string"},
        },
        "required": ["action"],
        "additionalProperties": False,
    }

    def __init__(
        self,
        model: str = "qwen3",
        client: ModelClient | None = None,
        ollama_url: str = "http://localhost:11434/api/generate",
    ) -> None:
        self._model = model
        self._client = client
        self._ollama_url = ollama_url
        self._is_qwen3 = "qwen3" in model.lower()

    async def interpret(self, text: str) -> Intent:
        if self._client is None:
            raise RuntimeError("no model client configured for OllamaInterpreter")

        payload: dict[str, Any] = {
            "model": self._model,
            "system": self.SYSTEM_PROMPT,
            "prompt": text,
            "stream": False,
            "options": {"temperature": 0},
            "format": self.JSON_SCHEMA,
        }

        # Disable think for qwen3 on Ollama 0.40.21+
        if self._is_qwen3:
            payload["think"] = False

        raw = await self._client(self._model, json.dumps(payload))
        return _parse_intent(_extract_json(raw))


class FoodAgent:
    """Deterministic orchestration over a provider and an interpreter.

    The model only proposes an Intent; every argument is validated in Python
    and all order safety lives in FoodProvider.place_order.
    """

    def __init__(self, provider: FoodProvider, interpreter: IntentInterpreter) -> None:
        self._provider = provider
        self._interpreter = interpreter

    # -- address selection (CODE path, before model) ---------------------

    async def _handle_address_number(self, sender: str, text: str) -> AgentReply | None:
        """If a sender has a pending address choice and replies with a number,
        resolve it to the address ID from the stored page and remember it.

        Returns a reply if handled, None if not an address-number response.
        """
        pending = _pending_addresses.get(sender)
        if pending is None:
            return None
        if time.monotonic() > pending.expires_at:
            _pending_addresses.pop(sender, None)
            return None

        stripped = text.strip()
        if not stripped.isdigit():
            return None

        idx = int(stripped) - 1
        if idx < 0 or idx >= len(pending.addresses):
            return AgentReply(
                message=f"Invalid choice. Please reply with 1-{len(pending.addresses)}.",
                needs_clarification=True,
                data={"pending_address": True},
            )

        selected = pending.addresses[idx]
        address_id = selected["id"]
        validate_address_id(address_id)
        _pending_addresses.pop(sender, None)
        # Remember the selected address per sender (5-minute expiry)
        _selected_addresses[sender] = (address_id, time.monotonic() + 300)
        return AgentReply(
            message=f"Address selected: {selected.get('label', address_id)}.",
        )

    async def _handle_order_code(self, sender: str, text: str) -> AgentReply | None:
        """Handle CONFIRM <code> or CANCEL for a pending order.

        Returns a reply if handled, None if not an order code response.
        """
        stripped = text.strip().upper()
        pending = _pending_orders.get(sender)
        if pending is None:
            return None

        if stripped.startswith("CONFIRM "):
            code = stripped[len("CONFIRM ") :].strip()
            return await self._confirm_order(sender, code)

        if stripped == "CANCEL":
            _pending_orders.pop(sender, None)
            return AgentReply(message="Order cancelled.")

        return None

    # -- address resolution -------------------------------------------------

    async def _resolve_address(self, sender: str, intent: Intent) -> str | None:
        """Resolve an address for the sender.

        Never trusts a model-supplied address_id. Uses the stored per-sender
        selection if present, otherwise fetches the address page and asks the
        user to pick when confirmation is required.
        """
        # Use stored per-sender selection first
        if sender in _selected_addresses:
            address_id, expires_at = _selected_addresses[sender]
            if time.monotonic() <= expires_at:
                # Clear on use: remove after returning
                del _selected_addresses[sender]
                return address_id
            else:
                del _selected_addresses[sender]

        page = await self._provider.get_addresses()

        # Validate every address ID returned by the provider
        for addr in page.addresses:
            validate_address_id(addr.id)

        if page.requires_address_confirmation():
            # Store the page for later number-based selection
            _pending_addresses[sender] = PendingAddress(
                sender=sender,
                page=page.page,
                addresses=[
                    {
                        "id": a.id,
                        "label": a.label or a.id,
                        "line1": a.line1,
                        "city": a.city,
                    }
                    for a in page.addresses
                ],
                expires_at=time.monotonic() + 300,
            )
            return None

        # Single address or already explicitly selected
        if page.addresses:
            selected = page.addresses[0]
            _selected_addresses[sender] = (selected.id, time.monotonic() + 300)
            return selected.id
        if page.default_address_id:
            validate_address_id(page.default_address_id)
            _selected_addresses[sender] = (
                page.default_address_id,
                time.monotonic() + 300,
            )
            return page.default_address_id

        return None

    # -- actions ------------------------------------------------------------

    async def handle(self, sender: str, text: str) -> AgentReply:
        # Address number selection (CODE path, before model)
        address_reply = await self._handle_address_number(sender, text)
        if address_reply is not None:
            return address_reply

        # Order confirmation / cancellation (CODE path, before model)
        order_reply = await self._handle_order_code(sender, text)
        if order_reply is not None:
            return order_reply

        intent = await self._interpreter.interpret(text)

        if intent.action == "unknown":
            return AgentReply(
                message=intent.clarification or "I need more detail to help.",
                needs_clarification=True,
            )

        if intent.action == "search":
            return await self._search(sender, intent)
        if intent.action == "menu":
            return await self._menu(intent)
        if intent.action == "cart":
            return await self._cart()
        if intent.action == "track":
            return await self._track(intent)
        if intent.action == "order":
            return await self._order(sender, intent)

        return AgentReply(message="I can help with that.", needs_clarification=True)

    async def _search(self, sender: str, intent: Intent) -> AgentReply:
        if not intent.query:
            return AgentReply(
                message="What would you like to search for?",
                needs_clarification=True,
            )

        address_id = await self._resolve_address(sender, intent)
        if address_id is None:
            return await self._ask_address_selection(sender)

        _validate_id(address_id, "address_id")
        restaurants = await self._provider.search_restaurants(intent.query, address_id)
        return AgentReply(
            message=f"Found {len(restaurants)} restaurants.", data=restaurants
        )

    async def _ask_address_selection(self, sender: str) -> AgentReply:
        """Ask the user to select an address from the stored page."""
        pending = _pending_addresses.get(sender)
        if pending is None or time.monotonic() > pending.expires_at:
            return AgentReply(
                message="No address selection pending. Please search again.",
                needs_clarification=True,
            )

        lines = [
            f"{i + 1}. {a['label']} ({a['line1']}, {a['city']})"
            for i, a in enumerate(pending.addresses)
        ]
        return AgentReply(
            message="Please select an address by number:\n" + "\n".join(lines),
            needs_clarification=True,
            data={"pending_address": True, "addresses": pending.addresses},
        )

    async def _menu(self, intent: Intent) -> AgentReply:
        _validate_id(intent.restaurant_id or "", "restaurant_id")
        items = await self._provider.get_menu(intent.restaurant_id)
        return AgentReply(message=f"Loaded {len(items)} menu items.", data=items)

    async def _cart(self) -> AgentReply:
        cart = await self._provider.get_cart()
        return AgentReply(message="Here is your current cart.", data=cart)

    async def _track(self, intent: Intent) -> AgentReply:
        _validate_id(intent.order_id or "", "order_id")
        status = await self._provider.track_order(intent.order_id)
        return AgentReply(message=f"Order status: {status.value}.", data=status)

    # -- order flow ---------------------------------------------------------

    async def _order(self, sender: str, intent: Intent) -> AgentReply:
        """Handle an order intent: require explicit payment method, show summary,
        create a pending record keyed by sender with code and 5-minute expiry."""
        cart = await self._provider.get_cart()

        # Validate IDs before any further provider call
        _validate_id(cart.restaurant_id, "restaurant_id")
        _validate_id(cart.address_id, "address_id")

        # Require explicit payment method in capabilities
        if not intent.payment_method:
            return AgentReply(
                message="Which payment method should I use?",
                needs_clarification=True,
                data={"pending_payment": True},
            )
        caps = self._provider.capabilities
        if intent.payment_method not in caps.payment_methods:
            return AgentReply(
                message=f"Payment method '{intent.payment_method}' is not supported.",
                needs_clarification=True,
            )

        # Build summary using address label (looked up from provider addresses)
        address_label = await self._address_label_for(cart.address_id)
        lines_summary = "\n".join(
            f"- {line.name} x{line.quantity} @ {line.unit_price}" for line in cart.lines
        )
        summary = (
            f"Order summary:\n"
            f"Restaurant: {cart.restaurant_name or cart.restaurant_id}\n"
            f"Address: {address_label}\n"
            f"Items:\n{lines_summary}\n"
            f"Subtotal: {cart.breakdown.subtotal}\n"
            f"Tax: {cart.breakdown.tax}\n"
            f"Delivery: {cart.breakdown.delivery}\n"
            f"Total: {cart.total}\n"
            f"Payment method: {intent.payment_method}\n\n"
            f"Reply with CONFIRM <code> to place, or CANCEL to abort."
        )

        code = _generate_code()
        cart_hash = _cart_hash(cart)
        expires_at = time.monotonic() + 300  # 5 minutes

        _pending_orders[sender] = PendingOrder(
            sender=sender,
            cart=cart,
            cart_hash=cart_hash,
            code=code,
            payment_method=intent.payment_method,
            expires_at=expires_at,
        )

        return AgentReply(
            message=summary + f"\nConfirmation code: {code}",
            needs_clarification=True,
            data={"pending_code": code, "expires_in_seconds": 300},
        )

    async def _address_label_for(self, address_id: str) -> str:
        """Look up an address label from the provider's address page."""
        try:
            page = await self._provider.get_addresses()
        except (ProviderError, OSError):
            return address_id
        for addr in page.addresses:
            if addr.id == address_id:
                return addr.label or addr.id
        return address_id

    async def _confirm_order(self, sender: str, code: str) -> AgentReply:
        """Place a pending order if the code matches and the cart is unchanged."""
        pending = _pending_orders.get(sender)
        if pending is None:
            return AgentReply(
                message="No pending order to confirm.", needs_clarification=True
            )

        if time.monotonic() > pending.expires_at:
            _pending_orders.pop(sender, None)
            return AgentReply(
                message="Confirmation code has expired.", needs_clarification=True
            )

        if not hmac.compare_digest(code, pending.code):
            return AgentReply(
                message="Invalid confirmation code.", needs_clarification=True
            )

        # Re-fetch the cart and verify it hasn't changed
        current_cart = await self._provider.get_cart()
        current_hash = _cart_hash(current_cart)
        if not hmac.compare_digest(current_hash, pending.cart_hash):
            _pending_orders.pop(sender, None)
            return AgentReply(
                message="Cart has changed. Please re-review your order.",
                needs_clarification=True,
            )

        # Build OrderConfirmation from the STORED snapshot, not a fresh cart
        confirmation = OrderConfirmation(
            provider=self._provider.name,
            cart=pending.cart,
            confirmed=True,
            payment_method=pending.payment_method,
        )

        try:
            order = await self._provider.place_order(confirmation)
        except ProviderError as exc:
            _pending_orders.pop(sender, None)
            return AgentReply(message=str(exc), needs_clarification=True)

        _pending_orders.pop(sender, None)
        return AgentReply(message=f"Order placed: {order.id}.", data=order)


# Per-sender selected address ID with 5-minute expiry, cleared on use.
_selected_addresses: dict[str, tuple[str, float]] = {}
