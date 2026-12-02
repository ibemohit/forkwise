from decimal import Decimal
from enum import Enum

from pydantic import BaseModel, Field

Money = Decimal


class RestaurantStatus(str, Enum):
    OPEN = "open"
    CLOSED = "closed"


class OrderStatus(str, Enum):
    PLACED = "placed"
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class Address(BaseModel):
    provider: str
    id: str
    label: str
    line1: str
    line2: str | None = None
    city: str
    postal_code: str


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
    address_id: str
    lines: list[CartLine]
    breakdown: PriceBreakdown
    total: Money = Field(ge=0)


class Order(BaseModel):
    provider: str
    id: str
    status: OrderStatus
    cart: Cart


class OrderConfirmation(BaseModel):
    provider: str
    cart: Cart
    confirmed: bool
    payment_method: str
