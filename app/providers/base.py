from abc import ABC, abstractmethod

from pydantic import BaseModel

from app.config import settings
from app.providers.errors import ProviderError
from app.providers.models import (
    Address,
    Cart,
    CartLine,
    MenuItem,
    Money,
    Order,
    OrderConfirmation,
    OrderStatus,
    Restaurant,
)


class ProviderCapabilities(BaseModel):
    payment_methods: list[str]
    max_cart_total: Money | None = None
    supports_coupons: bool = False
    supports_cancellation: bool = False


class FoodProvider(ABC):
    @property
    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        raise NotImplementedError

    @abstractmethod
    async def get_addresses(self) -> list[Address]:
        raise NotImplementedError

    @abstractmethod
    async def search_restaurants(self, query: str, address_id: str) -> list[Restaurant]:
        raise NotImplementedError

    @abstractmethod
    async def search_menu(self, restaurant_id: str, query: str) -> list[MenuItem]:
        raise NotImplementedError

    @abstractmethod
    async def get_menu(self, restaurant_id: str) -> list[MenuItem]:
        raise NotImplementedError

    @abstractmethod
    async def get_cart(self) -> Cart:
        raise NotImplementedError

    @abstractmethod
    async def update_cart(
        self, restaurant_id: str, address_id: str, lines: list[CartLine]
    ) -> Cart:
        raise NotImplementedError

    @abstractmethod
    async def get_orders(self) -> list[Order]:
        raise NotImplementedError

    @abstractmethod
    async def track_order(self, order_id: str) -> OrderStatus:
        raise NotImplementedError

    @abstractmethod
    async def _place_order(self, confirmation: OrderConfirmation) -> Order:
        raise NotImplementedError

    async def place_order(self, confirmation: OrderConfirmation) -> Order:
        if not settings.orders_enabled:
            raise ProviderError("orders are disabled")

        current = await self.get_cart()
        if current != confirmation.cart:
            raise ProviderError("confirmation does not match the current cart")

        return await self._place_order(confirmation)
