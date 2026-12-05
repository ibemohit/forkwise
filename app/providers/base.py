import asyncio
import json
import time
from abc import ABC, abstractmethod

from pydantic import BaseModel

from app.config import settings
from app.providers.errors import (
    CapabilityNotSupported,
    CartLimitExceeded,
    DuplicateOrder,
    OrderOutcomeUncertain,
    OrderRejected,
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

DEFAULT_DUPLICATE_WINDOW_SECONDS = 60.0


class ProviderCapabilities(BaseModel):
    payment_methods: list[str]
    max_cart_total: Money | None = None
    supports_coupons: bool = False
    supports_cancellation: bool = False


class FoodProvider(ABC):
    # In-memory duplicate guard window. Process-local only: multi-worker
    # deployments need shared idempotency storage or a single worker.
    duplicate_window_seconds: float = DEFAULT_DUPLICATE_WINDOW_SECONDS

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

    async def place_order(
        self, confirmation: OrderConfirmation, idempotency_key: str | None = None
    ) -> Order:
        lock: asyncio.Lock | None = getattr(self, "_place_lock", None)
        if lock is None:
            lock = asyncio.Lock()
            self._place_lock = lock
        async with lock:
            return await self._place_order_locked(confirmation, idempotency_key)

    async def _place_order_locked(
        self, confirmation: OrderConfirmation, idempotency_key: str | None
    ) -> Order:
        if not settings.orders_enabled:
            raise OrdersDisabled("orders are disabled")

        if not confirmation.confirmed:
            raise OrderRejected("order was not confirmed")

        if confirmation.provider != self.name:
            raise OrderRejected("confirmation is for a different provider")

        capabilities = self.capabilities
        if confirmation.payment_method not in capabilities.payment_methods:
            raise CapabilityNotSupported(
                f"payment method {confirmation.payment_method!r} is not supported"
            )

        current = await self.get_cart()
        if current != confirmation.cart:
            raise OrderRejected("confirmation does not match the current cart")

        if (
            capabilities.max_cart_total is not None
            and current.total > capabilities.max_cart_total
        ):
            raise CartLimitExceeded(
                f"cart total {current.total} exceeds limit {capabilities.max_cart_total}"
            )

        key = idempotency_key or json.dumps(
            current.model_dump(mode="json"), sort_keys=True
        )
        now = time.monotonic()
        recent: dict[str, float] = getattr(self, "_recent_submissions", None) or {}
        self._recent_submissions = recent
        last = recent.get(key)
        if last is not None and now - last < self.duplicate_window_seconds:
            raise DuplicateOrder(
                "an identical order was submitted too recently; "
                "check get_orders before retrying"
            )

        try:
            order = await self._place_order(confirmation)
        except ProviderError:
            # Definitive provider rejection: the order was not placed.
            raise
        except Exception as exc:
            # Transport/timeout: the order may have been placed. Never retry
            # automatically; check get_orders/track_order first.
            raise OrderOutcomeUncertain(
                "order outcome is uncertain; check get_orders before retrying"
            ) from exc

        recent[key] = now
        return order
