import json
from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from app.providers.base import FoodProvider
from app.providers.errors import ProviderError
from app.providers.models import OrderConfirmation

# A model client is an async callable: (model_name, prompt) -> raw text.
ModelClient = Callable[[str, str], Awaitable[str]]


@dataclass
class Intent:
    action: str = "unknown"
    query: str | None = None
    restaurant_id: str | None = None
    address_id: str | None = None
    payment_method: str | None = None
    order_id: str | None = None
    confirmed: bool = False
    clarification: str | None = None


@runtime_checkable
class IntentInterpreter(Protocol):
    async def interpret(self, text: str) -> Intent: ...


@dataclass
class AgentReply:
    message: str
    data: Any = None
    needs_clarification: bool = False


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
            confirmed=bool(payload.get("confirmed", False)),
            clarification=payload.get("clarification"),
        )
    except (ValueError, TypeError):
        return Intent(action="unknown", clarification="I could not read that request.")


class OllamaInterpreter:
    """Configurable local interpreter (default model: Qwen3).

    The model name and client are injectable so tests never need a running
    model. Deterministic parsing/validation happens in :func:`_parse_intent`
    and :class:`FoodAgent`, not in the model.
    """

    def __init__(self, model: str = "qwen3", client: ModelClient | None = None) -> None:
        self._model = model
        self._client = client

    async def interpret(self, text: str) -> Intent:
        if self._client is None:
            raise RuntimeError("no model client configured for OllamaInterpreter")
        raw = await self._client(self._model, text)
        return _parse_intent(raw)


class FoodAgent:
    """Deterministic orchestration over a provider and an interpreter.

    The model only proposes an :class:`Intent`; every argument is validated in
    Python and all order safety lives in :meth:`FoodProvider.place_order`.
    """

    def __init__(self, provider: FoodProvider, interpreter: IntentInterpreter) -> None:
        self._provider = provider
        self._interpreter = interpreter

    async def handle(self, text: str) -> AgentReply:
        intent = await self._interpreter.interpret(text)

        if intent.action == "unknown":
            return AgentReply(
                message=intent.clarification or "I need more detail to help.",
                needs_clarification=True,
            )

        if intent.action == "search":
            return await self._search(intent)
        if intent.action == "menu":
            return await self._menu(intent)
        if intent.action == "cart":
            return await self._cart()
        if intent.action == "track":
            return await self._track(intent)
        if intent.action == "order":
            return await self._order(intent)

        return AgentReply(message="I can help with that.", needs_clarification=True)

    async def _search(self, intent: Intent) -> AgentReply:
        if not intent.query or not intent.address_id:
            return AgentReply(
                message="Which area or address should I search near?",
                needs_clarification=True,
            )
        restaurants = await self._provider.search_restaurants(
            intent.query, intent.address_id
        )
        return AgentReply(
            message=f"Found {len(restaurants)} restaurants.", data=restaurants
        )

    async def _menu(self, intent: Intent) -> AgentReply:
        if not intent.restaurant_id:
            return AgentReply(
                message="Which restaurant's menu would you like?",
                needs_clarification=True,
            )
        items = await self._provider.get_menu(intent.restaurant_id)
        return AgentReply(message=f"Loaded {len(items)} menu items.", data=items)

    async def _cart(self) -> AgentReply:
        cart = await self._provider.get_cart()
        return AgentReply(message="Here is your current cart.", data=cart)

    async def _track(self, intent: Intent) -> AgentReply:
        if not intent.order_id:
            return AgentReply(
                message="Which order should I track?", needs_clarification=True
            )
        status = await self._provider.track_order(intent.order_id)
        return AgentReply(message=f"Order status: {status.value}.", data=status)

    async def _order(self, intent: Intent) -> AgentReply:
        if not intent.confirmed:
            return AgentReply(
                message="Please confirm the order before I place it.",
                needs_clarification=True,
            )
        if not intent.payment_method:
            return AgentReply(
                message="Which payment method should I use?",
                needs_clarification=True,
            )
        try:
            cart = await self._provider.get_cart()
            confirmation = OrderConfirmation(
                provider=self._provider.name,
                cart=cart,
                confirmed=intent.confirmed,
                payment_method=intent.payment_method,
            )
            order = await self._provider.place_order(confirmation)
        except ProviderError as exc:
            return AgentReply(message=str(exc), needs_clarification=True)
        return AgentReply(message=f"Order placed: {order.id}.", data=order)
