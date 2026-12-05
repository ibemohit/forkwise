import asyncio
from decimal import Decimal

import pytest
from pydantic import ValidationError

from app.config import settings
from app.providers.base import FoodProvider, ProviderCapabilities
from app.providers.errors import (
    CapabilityNotSupported,
    CartLimitExceeded,
    OrdersDisabled,
    ProviderError,
)
from app.providers.models import (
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


def _confirmation(**overrides) -> OrderConfirmation:
    data = {
        "provider": "test",
        "cart": _cart(),
        "confirmed": True,
        "payment_method": "cod",
    }
    data.update(overrides)
    return OrderConfirmation(**data)


class DummyProvider(FoodProvider):
    def __init__(
        self,
        name: str = "test",
        capabilities: ProviderCapabilities | None = None,
        cart: Cart | None = None,
    ) -> None:
        self._name = name
        self._capabilities = capabilities or ProviderCapabilities(
            payment_methods=["cod"]
        )
        self._cart = cart or _cart()

    @property
    def name(self) -> str:
        return self._name

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    async def get_addresses(
        self, page=1, explicit_address_id=None, selected_address_id=None
    ):
        from app.providers.models import AddressPage

        return AddressPage(addresses=[])

    async def search_restaurants(self, query: str, address_id: str) -> list[Restaurant]:
        return []

    async def search_menu(self, restaurant_id: str, query: str) -> list[MenuItem]:
        return []

    async def get_menu(self, restaurant_id: str) -> list[MenuItem]:
        return []

    async def get_cart(self) -> Cart:
        return self._cart

    async def update_cart(
        self, restaurant_id: str, address_id: str, lines: list[CartLine]
    ) -> Cart:
        return self._cart

    async def get_orders(self) -> list[Order]:
        return []

    async def track_order(self, order_id: str) -> OrderStatus:
        return OrderStatus.PLACED

    async def _place_order(self, confirmation: OrderConfirmation) -> Order:
        return Order(
            provider=self._name,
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

    with pytest.raises(OrdersDisabled):
        asyncio.run(provider.place_order(_confirmation()))


def test_place_order_requires_confirmation(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = DummyProvider()

    with pytest.raises(ProviderError):
        asyncio.run(provider.place_order(_confirmation(confirmed=False)))


def test_place_order_rejects_provider_mismatch(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = DummyProvider()

    with pytest.raises(ProviderError):
        asyncio.run(provider.place_order(_confirmation(provider="someone-else")))


def test_place_order_rejects_unsupported_payment_method(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = DummyProvider()

    with pytest.raises(CapabilityNotSupported):
        asyncio.run(provider.place_order(_confirmation(payment_method="card")))


def test_place_order_rejects_cart_over_limit(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = DummyProvider(
        capabilities=ProviderCapabilities(
            payment_methods=["cod"], max_cart_total=Decimal(50)
        )
    )

    with pytest.raises(CartLimitExceeded):
        asyncio.run(provider.place_order(_confirmation()))


def test_place_order_happy_path(monkeypatch) -> None:
    monkeypatch.setattr(settings, "orders_enabled", True)
    provider = DummyProvider()

    order = asyncio.run(provider.place_order(_confirmation()))

    assert order.id == "o1"
    assert order.status is OrderStatus.PLACED
