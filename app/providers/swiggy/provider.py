from decimal import Decimal, InvalidOperation
from typing import Any

from app.providers.base import FoodProvider, ProviderCapabilities
from app.providers.errors import (
    CapabilityNotSupported,
    OrderOutcomeUncertain,
    OrderRejected,
    ProviderError,
)
from app.providers.models import (
    Address,
    AddressPage,
    Cart,
    CartLine,
    MenuItem,
    Money,
    Order,
    OrderConfirmation,
    OrderStatus,
    PriceBreakdown,
    Restaurant,
    RestaurantStatus,
)
from app.providers.swiggy.client import MCPToolCaller, MCPToolError, ToolResult

# Tool error codes that definitively mean the order was NOT accepted. The live
# Swiggy catalogue is unverified (staging unreachable), so this set is
# best-effort and intentionally conservative: anything not listed is treated as
# an uncertain outcome, never a definitive rejection.
_DEFINITIVE_ORDER_ERRORS = frozenset(
    {
        "restaurant_closed",
        "minimum_order_not_met",
        "cart_limit_exceeded",
        "payment_method_not_supported",
        "order_rejected",
    }
)

# Logical operation -> candidate tool names actually advertised by the server.
# The first name present in the live ``tools/list`` catalogue is used, so we
# never assume an unverified tool name is callable.
_TOOL_CANDIDATES: dict[str, tuple[str, ...]] = {
    "addresses": ("get_addresses",),
    "search_restaurants": ("search_restaurants",),
    "search_menu": ("search_menu",),
    "menu": ("get_restaurant_menu", "get_menu"),
    "cart": ("get_food_cart", "get_cart"),
    "update_cart": ("update_food_cart", "update_cart"),
    "orders": ("get_food_orders", "get_orders"),
    "track": ("track_food_order", "track_order"),
    "place": ("place_food_order",),
    "payment_options": ("get_payment_options",),
}


def _pick(data: dict[str, Any], *keys: str) -> Any:
    for key in keys:
        if key in data and data[key] is not None:
            return data[key]
    return None


def _require(data: dict[str, Any], *keys: str) -> Any:
    value = _pick(data, *keys)
    if value is None:
        raise ProviderError(f"missing required field {keys[0]!r}")
    return value


def _money(value: Any) -> Money:
    try:
        return Decimal(str(value))
    except (InvalidOperation, ValueError) as exc:
        raise ProviderError("invalid price value") from exc


def _structured(result: ToolResult) -> dict[str, Any]:
    if isinstance(result.structured, dict):
        return result.structured
    raise ProviderError("tool returned no structured content")


def _error_code(structured: Any) -> str | None:
    if not isinstance(structured, dict):
        return None
    inner = structured.get("error")
    if isinstance(inner, dict):
        structured = inner
    value = _pick(structured, "code", "errorCode", "error", "reason")
    return str(value).lower() if value is not None else None


def _list(data: dict[str, Any], *keys: str) -> list[dict[str, Any]]:
    value = _pick(data, *keys)
    if value is None:
        return []
    if not isinstance(value, list):
        raise ProviderError("expected a list")
    return [item for item in value if isinstance(item, dict)]


class SwiggyFoodProvider(FoodProvider):
    """Adapter mapping our :class:`FoodProvider` contract onto live MCP tools.

    Capabilities (payment methods, cart limit) are never hardcoded: they are
    supplied by the caller after discovery, or default to empty/unknown so the
    order gate rejects everything until verified.
    """

    def __init__(
        self,
        caller: MCPToolCaller,
        capabilities: ProviderCapabilities | None = None,
    ) -> None:
        self._caller = caller
        self._capabilities = capabilities or ProviderCapabilities(
            payment_methods=[], max_cart_total=None
        )
        self._tools: dict[str, str] = {}
        self._resolved = False

    @property
    def name(self) -> str:
        return "swiggy"

    @property
    def capabilities(self) -> ProviderCapabilities:
        return self._capabilities

    async def _resolve(self) -> None:
        if self._resolved:
            return
        available = {tool.name for tool in await self._caller.list_tools()}
        resolved: dict[str, str] = {}
        for key, candidates in _TOOL_CANDIDATES.items():
            for candidate in candidates:
                if candidate in available:
                    resolved[key] = candidate
                    break
        self._tools = resolved
        self._resolved = True

    async def _call(self, key: str, arguments: dict[str, Any]) -> ToolResult:
        await self._resolve()
        name = self._tools.get(key)
        if name is None:
            raise CapabilityNotSupported(f"no tool available for {key}")
        return await self._caller.call_tool(name, arguments)

    async def get_addresses(
        self,
        page: int = 1,
        explicit_address_id: str | None = None,
        selected_address_id: str | None = None,
    ) -> AddressPage:
        args: dict[str, Any] = {"page": page}
        if explicit_address_id is not None:
            args["explicitAddressId"] = explicit_address_id
        if selected_address_id is not None:
            args["selectedAddressId"] = selected_address_id
        data = _structured(await self._call("addresses", args))
        addresses = [
            Address(
                provider=self.name,
                id=str(_require(item, "id", "addressId")),
                label=str(_pick(item, "label", "addressCategory") or ""),
                line1=str(_require(item, "line1", "addressLine1", "street")),
                line2=_pick(item, "line2", "addressLine2"),
                city=str(_require(item, "city")),
                postal_code=str(_require(item, "postalCode", "pincode")),
            )
            for item in _list(data, "addresses", "data")
        ]
        pagination = _pick(data, "pagination") or {}
        return AddressPage(
            addresses=addresses,
            page=int(_pick(pagination, "page") or page),
            page_size=int(_pick(pagination, "pageSize") or 10),
            total=int(_pick(pagination, "total") or len(addresses)),
            total_pages=int(_pick(pagination, "totalPages") or 1),
            has_more=bool(_pick(pagination, "hasMore") or False),
            default_address_id=_pick(data, "defaultAddressId"),
            resolution_source=_pick(data, "resolutionSource"),
        )

    async def search_restaurants(self, query: str, address_id: str) -> list[Restaurant]:
        data = _structured(
            await self._call(
                "search_restaurants", {"query": query, "addressId": address_id}
            )
        )
        restaurants: list[Restaurant] = []
        for item in _list(data, "restaurants", "data"):
            raw_status = _pick(item, "status")
            is_open = _pick(item, "isOpen")
            if raw_status is not None:
                status = RestaurantStatus(str(raw_status))
            elif isinstance(is_open, bool):
                status = RestaurantStatus.OPEN if is_open else RestaurantStatus.CLOSED
            else:
                raise ProviderError("missing restaurant status")
            restaurants.append(
                Restaurant(
                    provider=self.name,
                    id=str(_require(item, "id", "restaurantId")),
                    name=str(_require(item, "name")),
                    status=status,
                    area=_pick(item, "area", "areaName"),
                )
            )
        return restaurants

    async def search_menu(self, restaurant_id: str, query: str) -> list[MenuItem]:
        data = _structured(
            await self._call(
                "search_menu", {"restaurantId": restaurant_id, "query": query}
            )
        )
        return self._parse_menu(data)

    async def get_menu(self, restaurant_id: str) -> list[MenuItem]:
        data = _structured(await self._call("menu", {"restaurantId": restaurant_id}))
        return self._parse_menu(data)

    def _parse_menu(self, data: dict[str, Any]) -> list[MenuItem]:
        items: list[MenuItem] = []
        for item in _list(data, "items", "menu", "data"):
            items.append(
                MenuItem(
                    provider=self.name,
                    id=str(_require(item, "id", "itemId", "menu_item_id")),
                    name=str(_require(item, "name")),
                    price=_money(_require(item, "price", "final_price")),
                    available=bool(_pick(item, "available") is not False),
                )
            )
        return items

    async def get_cart(self) -> Cart:
        data = _structured(await self._call("cart", {}))
        return self._parse_cart(data)

    async def update_cart(
        self, restaurant_id: str, address_id: str, lines: list[CartLine]
    ) -> Cart:
        cart_items = [
            {
                "itemId": line.item_id,
                "quantity": line.quantity,
                "variants": line.variants,
                "addons": line.addons,
            }
            for line in lines
        ]
        data = _structured(
            await self._call(
                "update_cart",
                {
                    "restaurantId": restaurant_id,
                    "addressId": address_id,
                    "cartItems": cart_items,
                },
            )
        )
        return self._parse_cart(data)

    def _parse_cart(self, data: dict[str, Any]) -> Cart:
        lines = [
            CartLine(
                provider=self.name,
                item_id=str(_require(item, "itemId", "item_id", "id")),
                name=str(_require(item, "name")),
                quantity=int(_require(item, "quantity")),
                unit_price=_money(_require(item, "unitPrice", "price")),
            )
            for item in _list(data, "lines", "items", "cartItems")
        ]
        breakdown_raw = _pick(data, "breakdown") or {}
        breakdown = PriceBreakdown(
            provider=self.name,
            subtotal=_money(_pick(breakdown_raw, "subtotal") or 0),
            tax=_money(_pick(breakdown_raw, "tax") or 0),
            delivery=_money(_pick(breakdown_raw, "delivery") or 0),
            other=_money(_pick(breakdown_raw, "other") or 0),
        )
        return Cart(
            provider=self.name,
            restaurant_id=str(_require(data, "restaurantId", "restaurant_id")),
            address_id=str(_require(data, "addressId", "address_id")),
            lines=lines,
            breakdown=breakdown,
            total=_money(_require(data, "total", "orderTotal")),
        )

    async def get_orders(self) -> list[Order]:
        data = _structured(await self._call("orders", {}))
        orders: list[Order] = []
        for item in _list(data, "orders", "data"):
            # LIMITATION: the live Swiggy order-history schema is unverified
            # (staging unreachable). This minimal cart is assembled only from
            # provided totals; it is NOT the real order cart. Revisit once the
            # real response shape is confirmed.
            cart = Cart(
                provider=self.name,
                restaurant_id=str(_require(item, "restaurantId")),
                address_id=str(_pick(item, "addressId") or "unknown"),
                lines=[],
                breakdown=PriceBreakdown(
                    provider=self.name,
                    subtotal=_money(_pick(item, "orderTotal") or 0),
                    tax=Money(0),
                    delivery=Money(0),
                    other=Money(0),
                ),
                total=_money(_require(item, "orderTotal")),
            )
            orders.append(
                Order(
                    provider=self.name,
                    id=str(_require(item, "orderId")),
                    status=OrderStatus(str(_require(item, "orderStatus"))),
                    cart=cart,
                )
            )
        return orders

    async def track_order(self, order_id: str) -> OrderStatus:
        data = _structured(await self._call("track", {"orderId": order_id}))
        raw = _pick(data, "orderStatus", "status")
        if raw is None:
            raise ProviderError("missing order status")
        return OrderStatus(str(raw))

    async def _place_order(self, confirmation: OrderConfirmation) -> Order:
        try:
            result = await self._call(
                "place",
                {
                    "addressId": confirmation.cart.address_id,
                    "paymentMethod": confirmation.payment_method,
                },
            )
        except MCPToolError as exc:
            code = _error_code(exc.structured)
            if code in _DEFINITIVE_ORDER_ERRORS:
                raise OrderRejected(f"order rejected: {code}") from exc
            # Tool-level error that is not a known definitive rejection: the
            # order may have been accepted. Never treat as definitive.
            raise OrderOutcomeUncertain(
                "order outcome is uncertain; check get_orders before retrying"
            ) from exc

        try:
            data = _structured(result)
            raw_status = _pick(data, "status", "orderStatus") or "placed"
            return Order(
                provider=self.name,
                id=str(_require(data, "orderId")),
                status=OrderStatus(str(raw_status)),
                cart=confirmation.cart,
            )
        except ProviderError as exc:
            # A malformed/empty response after submission is not proof the
            # order failed; the order may have been accepted.
            raise OrderOutcomeUncertain(
                "order response could not be parsed; check get_orders before retrying"
            ) from exc
