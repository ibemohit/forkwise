import asyncio

from app.agent.agent import FoodAgent, Intent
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
        Intent(action="search", query="biryani"),
        ["get_addresses", "search_restaurants"],
        {
            "get_addresses": ToolResult(
                structured={
                    "addresses": [
                        {
                            "id": "a1",
                            "label": "Home",
                            "line1": "1 Main St",
                            "city": "Pune",
                            "postalCode": "411001",
                        }
                    ]
                },
                text="",
            ),
            "search_restaurants": ToolResult(
                structured={
                    "restaurants": [{"id": "r1", "name": "Cafe", "isOpen": True}]
                },
                text="",
            ),
        },
    )

    reply = asyncio.run(agent.handle("sender-1", "biryani near me"))

    assert reply.needs_clarification is False
    assert len(reply.data) == 1


def test_search_clarification() -> None:
    agent = _agent(
        Intent(action="search", query="biryani"),
        ["get_addresses", "search_restaurants"],
        {
            "get_addresses": ToolResult(
                structured={
                    "addresses": [
                        {
                            "id": "a1",
                            "label": "Home",
                            "line1": "1 Main St",
                            "city": "Pune",
                            "postalCode": "411001",
                        }
                    ]
                },
                text="",
            ),
            "search_restaurants": ToolResult(structured={"restaurants": []}, text=""),
        },
    )

    reply = asyncio.run(agent.handle("sender-1", "biryani"))

    # Zero results is not clarification; it's an empty search result
    assert reply.needs_clarification is False
    assert len(reply.data) == 0


def test_unknown_clarification() -> None:
    agent = _agent(Intent(action="unknown"), [], {})

    reply = asyncio.run(agent.handle("sender-1", "hmm"))

    assert reply.needs_clarification is True


def test_order_requires_confirmation() -> None:
    agent = _agent(
        Intent(action="order", payment_method="cod"),
        ["get_food_cart", "place_food_order"],
        {"get_food_cart": ToolResult(structured=CART, text="")},
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    reply = asyncio.run(agent.handle("sender-1", "order it"))

    assert reply.needs_clarification is True
    assert "Confirmation code:" in reply.message


def test_order_no_confirmed_flag() -> None:
    """Intent has no confirmed field; order always creates a pending record."""
    agent = _agent(
        Intent(action="order", payment_method="cod"),
        ["get_food_cart"],
        {"get_food_cart": ToolResult(structured=CART, text="")},
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    reply = asyncio.run(agent.handle("sender-1", "place my order"))

    # Should create a pending record, NOT place the order directly
    assert reply.needs_clarification is True
    assert "Confirmation code:" in reply.message


def test_order_requires_explicit_payment_method() -> None:
    """Order without payment method asks for it, no default to cod."""
    agent = _agent(
        Intent(action="order"),
        ["get_food_cart"],
        {"get_food_cart": ToolResult(structured=CART, text="")},
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )

    reply = asyncio.run(agent.handle("sender-1", "place my order"))

    assert reply.needs_clarification is True
    assert "payment method" in reply.message.lower()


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

    reply = asyncio.run(agent.handle("sender-1", "where is my order"))

    assert reply.data is OrderStatus.DELIVERED
