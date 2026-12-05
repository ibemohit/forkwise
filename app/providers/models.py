from decimal import Decimal
from enum import Enum
from typing import Annotated

from pydantic import BaseModel, Field

Money = Decimal

AddressId = Annotated[str, Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")]


class RestaurantStatus(str, Enum):
    OPEN = "open"
    CLOSED = "closed"


class OrderStatus(str, Enum):
    PENDING_PAYMENT = "pending_payment"
    PLACED = "placed"
    FAILED = "failed"
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class Address(BaseModel):
    provider: str
    id: AddressId
    label: str
    line1: str
    line2: str | None = None
    city: str
    postal_code: str


class AddressPage(BaseModel):
    addresses: list[Address]
    page: int = 1
    page_size: int = 10
    total: int = 0
    total_pages: int = 0
    has_more: bool = False
    default_address_id: str | None = None
    resolution_source: str | None = None

    def requires_address_confirmation(self) -> bool:
        return self.total > 1 and self.resolution_source == "ranked_saved_address"


class Restaurant(BaseModel):
    provider: str
    id: str
    name: str
    status: RestaurantStatus
    area: str | None = None


class MenuItemVariant(BaseModel):
    provider: str
    id: str
    name: str
    price: Money = Field(ge=0)


class MenuItemAddon(BaseModel):
    provider: str
    id: str
    name: str
    price: Money = Field(ge=0)


class MenuItem(BaseModel):
    provider: str
    id: str
    name: str
    price: Money = Field(ge=0)
    variants: list[MenuItemVariant] = []
    addons: list[MenuItemAddon] = []
    available: bool = True


class CartLine(BaseModel):
    provider: str
    item_id: str
    name: str
    quantity: int = Field(ge=1)
    unit_price: Money = Field(ge=0)
    variants: list[str] = []
    addons: list[str] = []


class PriceBreakdown(BaseModel):
    provider: str
    subtotal: Money = Field(ge=0)
    tax: Money = Field(ge=0)
    delivery: Money = Field(ge=0)
    other: Money = Field(ge=0)


class Cart(BaseModel):
    provider: str
    restaurant_id: str
    restaurant_name: str | None = None
    address_id: AddressId
    lines: list[CartLine]
    breakdown: PriceBreakdown
    total: Money = Field(ge=0)


class Order(BaseModel):
    provider: str
    id: str
    status: OrderStatus
    cart: Cart
    payment_method: str | None = None
    paas_id: str | None = None
    transaction_id: str | None = None


class OrderConfirmation(BaseModel):
    provider: str
    cart: Cart
    confirmed: bool
    payment_method: str
