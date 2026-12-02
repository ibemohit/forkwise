import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.config import settings
from app.providers.base import FoodProvider, ProviderCapabilities
from app.providers.errors import ProviderError
from app.providers.models import (
    Address,
    Cart,
    CartLine,
    MenuItem,
    Order,
    OrderConfirmation,
    OrderStatus,
    PriceBreakdown,
    Restaurant,
)


def _cart() -> Cart:
    return Cart(
        provider="test",
        restaurant_id="r1",
        address_id="a1",
        lines=[
            CartLine(
                provider="test",
                item_id="i1",
                name="Dosa",
                quantity=1,
                unit_price=Decimal(100),
            )
        ],
        breakdown=PriceBreakdown(
            provider="test",
            subtotal=Decimal(100),
            tax=Decimal(5),
            delivery=Decimal(0),
            other=Decimal(0),
        ),
        total=Decimal(105),
    )


class DummyProvider(FoodProvider):
    @property
    def capabilities(self) -> ProviderCapabilities:
        return ProviderCapabilities(payment_methods=["cod"])

    async def get_addresses(self) -> list[Address]:
        return []

    async def search_restaurants(self, query: str, address_id: str) -> list[Restaurant]:
        return []

    async def search_menu(self, restaurant_id: str, query: str) -> list[MenuItem]:
        return []

    async def get_menu(self, restaurant_id: str) -> list[MenuItem]:
        return []

    async def get_cart(self) -> Cart:
        return _cart()

    async def update_cart(
        self, restaurant_id: str, address_id: str, lines: list[CartLine]
    ) -> Cart:
        return _cart()

    async def get_orders(self) -> list[Order]:
        return []

    async def track_order(self, order_id: str) -> OrderStatus:
        return OrderStatus.PLACED

    async def _place_order(self, confirmation: OrderConfirmation) -> Order:
        return Order(
            provider="test",
            id="o1",
            status=OrderStatus.PLACED,
            cart=confirmation.cart,
        )


def test_negative_price_rejected() -> None:
    with pytest.raises(ValidationError):
        MenuItem(provider="test", id="i1", name="Dosa", price=Decimal(-1))


def test_abstract_class_cannot_be_instantiated() -> None:
    with pytest.raises(TypeError):
        FoodProvider()


def test_place_order_refuses_when_orders_disabled(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", False)
    provider = DummyProvider()
    confirmation = OrderConfirmation(provider="test", cart=_cart(), confirmed=True)

    with pytest.raises(ProviderError):
        asyncio.run(provider.place_order(confirmation))
