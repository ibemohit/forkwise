from datetime import datetime
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy import (
    Computed,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.carts import Cart, CartItem
    from app.models.orders import Order, OrderItem
    from app.models.provider_catalog import ProviderMenuItem


class RestaurantStatus(str):
    OPEN = "open"
    CLOSED = "closed"
    TEMPORARILY_CLOSED = "temporarily_closed"


class ProviderRestaurant(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "provider_restaurants"

    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    provider_restaurant_id: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    area: Mapped[Optional[str]] = mapped_column(String(255))
    city: Mapped[Optional[str]] = mapped_column(String(100))
    cuisine_types: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    status: Mapped[Optional[str]] = mapped_column(String(20))
    rating: Mapped[Optional[str]] = mapped_column(String(10))
    image_url: Mapped[Optional[str]] = mapped_column(Text)
    latitude: Mapped[Optional[str]] = mapped_column(String(20))
    longitude: Mapped[Optional[str]] = mapped_column(String(20))
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    cache_ttl_seconds: Mapped[int] = mapped_column(
        Integer, default=86400, nullable=False
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.now, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        Computed(
            "fetched_at + cache_ttl_seconds * INTERVAL '1 second'", persisted=True
        ),
        nullable=False,
    )
    is_demo: Mapped[bool] = mapped_column(default=False, nullable=False)

    menu_items: Mapped[list["ProviderMenuItem"]] = relationship(
        back_populates="restaurant", cascade="all, delete-orphan"
    )
    carts: Mapped[list["Cart"]] = relationship(back_populates="provider_restaurant")
    orders: Mapped[list["Order"]] = relationship(back_populates="provider_restaurant")

    __table_args__ = (
        UniqueConstraint(
            "provider", "provider_restaurant_id", name="uq_provider_restaurant"
        ),
        Index("ix_provider_restaurants_provider", "provider"),
        Index("ix_provider_restaurants_expires_at", "expires_at"),
        Index("ix_provider_restaurants_area", "area"),
        Index("ix_provider_restaurants_fetched_at", "fetched_at"),
    )


class AvailabilityStatus(str):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    LIMITED = "limited"


class ProviderMenuItem(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "provider_menu_items"

    provider_restaurant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("provider_restaurants.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_item_id: Mapped[str] = mapped_column(String(255), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[Optional[str]] = mapped_column(Text)
    category: Mapped[Optional[str]] = mapped_column(String(100))
    price: Mapped[str] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    is_vegetarian: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_vegan: Mapped[bool] = mapped_column(default=False, nullable=False)
    allergens: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    variants: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    addons: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    availability: Mapped[str] = mapped_column(
        String(20), default="available", nullable=False
    )
    image_url: Mapped[Optional[str]] = mapped_column(Text)
    nutrition_info: Mapped[Optional[dict]] = mapped_column(JSONB)
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    cache_ttl_seconds: Mapped[int] = mapped_column(
        Integer, default=86400, nullable=False
    )
    fetched_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=datetime.now, nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        Computed(
            "fetched_at + cache_ttl_seconds * INTERVAL '1 second'", persisted=True
        ),
        nullable=False,
    )
    is_demo: Mapped[bool] = mapped_column(default=False, nullable=False)

    restaurant: Mapped["ProviderRestaurant"] = relationship(back_populates="menu_items")
    cart_items: Mapped[list["CartItem"]] = relationship(
        back_populates="provider_menu_item"
    )
    order_items: Mapped[list["OrderItem"]] = relationship(
        back_populates="provider_menu_item"
    )

    __table_args__ = (
        UniqueConstraint(
            "provider_restaurant_id", "provider_item_id", name="uq_provider_menu_item"
        ),
        Index("ix_provider_menu_items_restaurant_id", "provider_restaurant_id"),
        Index("ix_provider_menu_items_category", "category"),
        Index("ix_provider_menu_items_expires_at", "expires_at"),
        Index("ix_provider_menu_items_fetched_at", "fetched_at"),
    )
