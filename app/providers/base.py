from abc import ABC, abstractmethod

from pydantic import BaseModel

from app.config import settings
from app.providers.errors import (
    CapabilityNotSupported,
    CartLimitExceeded,
    OrdersDisabled,
    ProviderError,
)
from app.providers.models import (
    AddressPage,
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
    def name(self) -> str:
        raise NotImplementedError

    @property
    @abstractmethod
    def capabilities(self) -> ProviderCapabilities:
        raise NotImplementedError

    @abstractmethod
    async def get_addresses(
        self,
        page: int = 1,
        explicit_address_id: str | None = None,
        selected_address_id: str | None = None,
    ) -> "AddressPage":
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
            raise OrdersDisabled("orders are disabled")

        if not confirmation.confirmed:
            raise ProviderError("order was not confirmed")

        if confirmation.provider != self.name:
            raise ProviderError("confirmation is for a different provider")

        capabilities = self.capabilities
        if confirmation.payment_method not in capabilities.payment_methods:
            raise CapabilityNotSupported(
                f"payment method {confirmation.payment_method!r} is not supported"
            )

        current = await self.get_cart()
        if current != confirmation.cart:
            raise ProviderError("confirmation does not match the current cart")

        if (
            capabilities.max_cart_total is not None
            and current.total > capabilities.max_cart_total
        ):
            raise CartLimitExceeded(
                f"cart total {current.total} exceeds limit {capabilities.max_cart_total}"
            )

        return await self._place_order(confirmation)
