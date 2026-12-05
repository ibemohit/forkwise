import asyncio

from app.agent.agent import FoodAgent, Intent
from app.config import settings
from app.providers.base import ProviderCapabilities
from app.providers.models import OrderStatus
from app.providers.swiggy.client import ToolResult
from app.providers.swiggy.provider import SwiggyFoodProvider
from tests.test_swiggy_provider import CART, FakeCaller


class FakeInterpreter:
    def __init__(self, intent):
        self._intent = intent

    async def interpret(self, text):
        return self._intent


def _agent(intent, tools, responses, capabilities=None):
    provider = SwiggyFoodProvider(FakeCaller(tools, responses), capabilities)
    return FoodAgent(provider, FakeInterpreter(intent))


def test_search_success() -> None:
    agent = _agent(
        Intent(action="search", query="biryani", address_id="a1"),
        ["search_restaurants"],
        {
            "search_restaurants": ToolResult(
                structured={
                    "restaurants": [{"id": "r1", "name": "Cafe", "isOpen": True}]
                },
                text="",
            )
        },
    )

    reply = asyncio.run(agent.handle("biryani near me"))

    assert reply.needs_clarification is False
    assert len(reply.data) == 1


def test_search_clarification() -> None:
    agent = _agent(Intent(action="search", query="biryani"), [], {})

    reply = asyncio.run(agent.handle("biryani"))

    assert reply.needs_clarification is True


def test_unknown_clarification() -> None:
    agent = _agent(Intent(action="unknown"), [], {})

    reply = asyncio.run(agent.handle("hmm"))

    assert reply.needs_clarification is True


def test_order_requires_confirmation() -> None:
    agent = _agent(
        Intent(action="order", payment_method="cod"),
        ["get_food_cart", "place_food_order"],
        {"get_food_cart": ToolResult(structured=CART, text="")},
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    reply = asyncio.run(agent.handle("order it"))

    assert reply.needs_clarification is True


def test_order_success(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    agent = _agent(
        Intent(action="order", confirmed=True, payment_method="cod"),
        ["get_food_cart", "place_food_order"],
        {
            "get_food_cart": ToolResult(structured=CART, text=""),
            "place_food_order": ToolResult(
                structured={"orderId": "o1", "status": "placed"}, text=""
            ),
        },
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    reply = asyncio.run(agent.handle("place my order"))

    assert "o1" in reply.message
    assert reply.needs_clarification is False


def test_track_success() -> None:
    agent = _agent(
        Intent(action="track", order_id="o1"),
        ["track_food_order"],
        {
            "track_food_order": ToolResult(
                structured={"orderStatus": "delivered"}, text=""
            )
        },
    )

    reply = asyncio.run(agent.handle("where is my order"))

    assert reply.data is OrderStatus.DELIVERED
