from datetime import datetime
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.identity import User
    from app.models.addresses import UserAddress
    from app.models.provider_oauth import ProviderConnection
    from app.models.provider_catalog import ProviderRestaurant, ProviderMenuItem
    from app.models.orders import Order


class CartStatus(str):
    ACTIVE = "active"
    ABANDONED = "abandoned"
    CONVERTED = "converted"
    EXPIRED = "expired"


class Cart(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "carts"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_connection_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("provider_connections.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_restaurant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("provider_restaurants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    address_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("user_addresses.id", ondelete="RESTRICT"),
        nullable=False,
    )
    provider_cart_id: Mapped[Optional[str]] = mapped_column(String(255))
    provider_address_id: Mapped[Optional[str]] = mapped_column(String(255))
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    subtotal: Mapped[str] = mapped_column(Numeric(12, 2), default="0", nullable=False)
    tax: Mapped[str] = mapped_column(Numeric(12, 2), default="0", nullable=False)
    delivery_fee: Mapped[str] = mapped_column(
        Numeric(12, 2), default="0", nullable=False
    )
    other_fees: Mapped[str] = mapped_column(Numeric(12, 2), default="0", nullable=False)
    discount: Mapped[str] = mapped_column(Numeric(12, 2), default="0", nullable=False)
    total: Mapped[str] = mapped_column(Numeric(12, 2), default="0", nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    expires_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    converted_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    is_demo: Mapped[bool] = mapped_column(default=False, nullable=False)

    user: Mapped["User"] = relationship(back_populates="carts")
    provider_connection: Mapped["ProviderConnection"] = relationship(
        back_populates="carts"
    )
    provider_restaurant: Mapped["ProviderRestaurant"] = relationship(
        back_populates="carts"
    )
    address: Mapped["UserAddress"] = relationship()
    items: Mapped[list["CartItem"]] = relationship(
        back_populates="cart", cascade="all, delete-orphan"
    )
    order: Mapped[Optional["Order"]] = relationship(
        back_populates="cart", uselist=False
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "provider_connection_id", name="uq_cart_user_provider"
        ),
        ForeignKeyConstraint(
            ["user_id", "provider_connection_id"],
            ["provider_connections.user_id", "provider_connections.id"],
            name="fk_cart_provider_conn",
        ),
        ForeignKeyConstraint(
            ["user_id", "address_id"],
            ["user_addresses.user_id", "user_addresses.id"],
            name="fk_cart_address",
        ),
        Index("ix_carts_user_id", "user_id"),
        Index("ix_carts_provider_conn", "provider_connection_id"),
        Index("ix_carts_provider_restaurant", "provider_restaurant_id"),
        Index("ix_carts_status", "status"),
        Index("ix_carts_expires_at", "expires_at"),
    )


class CartItem(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "cart_items"

    cart_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("carts.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider_menu_item_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("provider_menu_items.id", ondelete="SET NULL"),
    )
    provider_item_id: Mapped[str] = mapped_column(String(255), nullable=False)
    provider_variant_ids: Mapped[list] = mapped_column(
        JSONB, default=list, nullable=False
    )
    provider_addon_ids: Mapped[list] = mapped_column(
        JSONB, default=list, nullable=False
    )
    quantity: Mapped[int] = mapped_column(default=1, nullable=False)
    unit_price: Mapped[str] = mapped_column(Numeric(12, 2), nullable=False)
    line_total: Mapped[str] = mapped_column(Numeric(12, 2), nullable=False)
    item_name_snapshot: Mapped[str] = mapped_column(String(255), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    is_demo: Mapped[bool] = mapped_column(default=False, nullable=False)

    cart: Mapped["Cart"] = relationship(back_populates="items")
    provider_menu_item: Mapped[Optional["ProviderMenuItem"]] = relationship(
        back_populates="cart_items"
    )

    __table_args__ = (
        Index("ix_cart_items_cart_id", "cart_id"),
        Index("ix_cart_items_provider_menu_item", "provider_menu_item_id"),
        CheckConstraint("quantity > 0", name="ck_cart_item_quantity_positive"),
    )
