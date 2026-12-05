import asyncio
import time

import pytest
from mcp.types import Tool

from app.config import settings
from app.providers.base import ProviderCapabilities
from app.providers.errors import (
    CapabilityNotSupported,
    DuplicateOrder,
    OrderOutcomeUncertain,
    OrderRejected,
    OrdersDisabled,
    ProviderError,
    RestaurantClosed,
)
from app.providers.models import OrderConfirmation, OrderStatus, RestaurantStatus
from app.providers.swiggy.client import MCPToolError, ToolResult
from app.providers.swiggy.provider import SwiggyFoodProvider

CART = {
    "restaurantId": "r1",
    "addressId": "a1",
    "lines": [{"itemId": "i1", "name": "Dosa", "quantity": 1, "unitPrice": "100"}],
    "breakdown": {"subtotal": "100", "tax": "5", "delivery": "0", "other": "0"},
    "total": "105",
}


class FakeCaller:
    def __init__(self, tools, responses):
        self._tools = tools
        self._responses = responses
        self.calls = []

    async def list_tools(self):
        return [Tool(name=name, input_schema={}) for name in self._tools]

    async def call_tool(self, name, arguments=None):
        self.calls.append((name, arguments))
        response = self._responses[name]
        if isinstance(response, Exception):
            raise response
        return response


def _provider(tools, responses, capabilities=None):
    caller = FakeCaller(tools, responses)
    return SwiggyFoodProvider(caller, capabilities), caller


def test_get_addresses() -> None:
    provider, _ = _provider(
        ["get_addresses"],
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
            )
        },
    )

    page = asyncio.run(provider.get_addresses())
    addresses = page.addresses

    assert addresses[0].id == "a1"
    assert addresses[0].provider == "swiggy"


def test_search_restaurants_status() -> None:
    provider, _ = _provider(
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

    restaurants = asyncio.run(provider.search_restaurants("biryani", "a1"))

    assert restaurants[0].status is RestaurantStatus.OPEN


def test_get_menu_and_missing_field() -> None:
    provider, _ = _provider(
        ["get_restaurant_menu"],
        {
            "get_restaurant_menu": ToolResult(
                structured={"items": [{"id": "i1", "name": "Dosa", "price": "100"}]},
                text="",
            )
        },
    )

    items = asyncio.run(provider.get_menu("r1"))
    assert items[0].price == 100

    bad, _ = _provider(
        ["get_restaurant_menu"],
        {
            "get_restaurant_menu": ToolResult(
                structured={"items": [{"name": "X"}]}, text=""
            )
        },
    )
    with pytest.raises(ProviderError):
        asyncio.run(bad.get_menu("r1"))


def test_cart_and_update() -> None:
    provider, caller = _provider(
        ["get_food_cart", "update_food_cart"],
        {
            "get_food_cart": ToolResult(structured=CART, text=""),
            "update_food_cart": ToolResult(structured=CART, text=""),
        },
    )

    cart = asyncio.run(provider.get_cart())
    updated = asyncio.run(provider.update_cart("r1", "a1", cart.lines))

    assert updated.total == 105
    assert caller.calls[1][0] == "update_food_cart"


def test_track_and_orders() -> None:
    provider, _ = _provider(
        ["track_food_order", "get_food_orders"],
        {
            "track_food_order": ToolResult(
                structured={"orderStatus": "out_for_delivery"}, text=""
            ),
            "get_food_orders": ToolResult(
                structured={
                    "orders": [
                        {
                            "orderId": "o1",
                            "restaurantId": "r1",
                            "orderStatus": "delivered",
                            "orderTotal": "105",
                        }
                    ]
                },
                text="",
            ),
        },
    )

    status = asyncio.run(provider.track_order("o1"))
    orders = asyncio.run(provider.get_orders())

    assert status is OrderStatus.OUT_FOR_DELIVERY
    assert orders[0].id == "o1"


def test_missing_tool_is_unsupported() -> None:
    provider, _ = _provider([], {})

    with pytest.raises(CapabilityNotSupported):
        asyncio.run(provider.get_addresses())


def test_place_order_disabled_by_default() -> None:
    provider, _ = _provider(
        ["get_food_cart", "place_food_order"],
        {"get_food_cart": ToolResult(structured=CART, text="")},
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )
    cart = asyncio.run(provider.get_cart())
    confirmation = OrderConfirmation(
        provider="swiggy", cart=cart, confirmed=True, payment_method="cod"
    )

    with pytest.raises(OrdersDisabled):
        asyncio.run(provider.place_order(confirmation))


def test_place_order_success_and_duplicate(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider, _ = _provider(
        ["get_food_cart", "place_food_order"],
        {
            "get_food_cart": ToolResult(structured=CART, text=""),
            "place_food_order": ToolResult(
                structured={"orderId": "o1", "status": "placed"}, text=""
            ),
        },
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )
    cart = asyncio.run(provider.get_cart())
    confirmation = OrderConfirmation(
        provider="swiggy", cart=cart, confirmed=True, payment_method="cod"
    )

    order = asyncio.run(provider.place_order(confirmation))
    assert order.id == "o1"

    with pytest.raises(ProviderError):
        asyncio.run(provider.place_order(confirmation))


def test_place_order_uncertain_outcome(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider, _ = _provider(
        ["get_food_cart", "place_food_order"],
        {
            "get_food_cart": ToolResult(structured=CART, text=""),
            "place_food_order": RuntimeError("connection reset"),
        },
        capabilities=ProviderCapabilities(payment_methods=["cod"]),
    )
    cart = asyncio.run(provider.get_cart())
    confirmation = OrderConfirmation(
        provider="swiggy", cart=cart, confirmed=True, payment_method="cod"
    )

    with pytest.raises(ProviderError):
        asyncio.run(provider.place_order(confirmation))


def _confirm(provider):
    cart = asyncio.run(provider.get_cart())
    return OrderConfirmation(
        provider="swiggy", cart=cart, confirmed=True, payment_method="cod"
    )


def _enabled_provider(responses=None):
    responses = responses or {
        "get_food_cart": ToolResult(structured=CART, text=""),
        "place_food_order": ToolResult(
            structured={"orderId": "o1", "status": "placed"}, text=""
        ),
    }
    provider, _ = _provider(
        ["get_food_cart", "place_food_order"],
        responses,
        ProviderCapabilities(payment_methods=["cod"]),
    )
    return provider


def test_duplicate_rejected_then_expires(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = _enabled_provider()
    provider.duplicate_window_seconds = 0.05
    confirmation = _confirm(provider)

    assert asyncio.run(provider.place_order(confirmation)).id == "o1"
    with pytest.raises(DuplicateOrder):
        asyncio.run(provider.place_order(confirmation))

    time.sleep(0.06)
    assert asyncio.run(provider.place_order(confirmation)).id == "o1"


def test_changed_cart_is_a_new_order(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = _enabled_provider()
    first = _confirm(provider)
    asyncio.run(provider.place_order(first))

    changed = first.cart.model_copy(update={"total": 205})
    second = OrderConfirmation(
        provider="swiggy", cart=changed, confirmed=True, payment_method="cod"
    )
    # Different signature, but it no longer matches the live cart -> rejected,
    # and importantly NOT blocked as a duplicate.
    with pytest.raises(OrderRejected):
        asyncio.run(provider.place_order(second))


def test_idempotency_key_distinguishes(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = _enabled_provider()
    confirmation = _confirm(provider)

    asyncio.run(provider.place_order(confirmation, idempotency_key="k1"))
    with pytest.raises(DuplicateOrder):
        asyncio.run(provider.place_order(confirmation, idempotency_key="k1"))
    assert (
        asyncio.run(provider.place_order(confirmation, idempotency_key="k2")).id == "o1"
    )


def test_definitive_rejections_are_order_rejected(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = _enabled_provider()
    confirmation = _confirm(provider)

    with pytest.raises(OrderRejected):
        asyncio.run(
            provider.place_order(confirmation.model_copy(update={"confirmed": False}))
        )
    with pytest.raises(OrderRejected):
        asyncio.run(
            provider.place_order(confirmation.model_copy(update={"provider": "other"}))
        )


def test_uncertain_outcome_preserves_cause(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = _enabled_provider(
        responses={
            "get_food_cart": ToolResult(structured=CART, text=""),
            "place_food_order": RuntimeError("connection reset"),
        }
    )

    with pytest.raises(OrderOutcomeUncertain) as excinfo:
        asyncio.run(provider.place_order(_confirm(provider)))

    assert isinstance(excinfo.value.__cause__, RuntimeError)


def test_definitive_provider_error_propagates(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = _enabled_provider(
        responses={
            "get_food_cart": ToolResult(structured=CART, text=""),
            "place_food_order": RestaurantClosed("closed"),
        }
    )

    with pytest.raises(RestaurantClosed):
        asyncio.run(provider.place_order(_confirm(provider)))


def test_tool_error_uncertain_preserves_cause(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    error = MCPToolError({"error": {"code": "upstream_timeout"}}, "timeout")
    provider = _enabled_provider(
        responses={
            "get_food_cart": ToolResult(structured=CART, text=""),
            "place_food_order": error,
        }
    )

    with pytest.raises(OrderOutcomeUncertain) as excinfo:
        asyncio.run(provider.place_order(_confirm(provider)))

    assert excinfo.value.__cause__ is error


def test_tool_error_definitive_rejection(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    error = MCPToolError({"error": {"code": "restaurant_closed"}}, "closed")
    provider = _enabled_provider(
        responses={
            "get_food_cart": ToolResult(structured=CART, text=""),
            "place_food_order": error,
        }
    )

    with pytest.raises(OrderRejected):
        asyncio.run(provider.place_order(_confirm(provider)))


def test_malformed_response_is_uncertain(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = _enabled_provider(
        responses={
            "get_food_cart": ToolResult(structured=CART, text=""),
            "place_food_order": ToolResult(structured=None, text=""),
        }
    )

    with pytest.raises(OrderOutcomeUncertain):
        asyncio.run(provider.place_order(_confirm(provider)))
