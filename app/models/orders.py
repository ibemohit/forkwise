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
    Text,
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
    from app.models.carts import Cart
    from app.models.budget import BudgetReservation


class FulfillmentStatus(str):
    PENDING = "pending"
    PLACED = "placed"
    CONFIRMED = "confirmed"
    PREPARING = "preparing"
    OUT_FOR_DELIVERY = "out_for_delivery"
    DELIVERED = "delivered"
    CANCELLED = "cancelled"


class PaymentStatus(str):
    NOT_PAID = "not_paid"
    PAYMENT_INITIATED = "payment_initiated"
    PAYMENT_PENDING = "payment_pending"
    PAID = "paid"
    REFUND_PENDING = "refund_pending"
    REFUNDED = "refunded"
    FAILED = "failed"


class Order(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "orders"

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
    provider_order_id: Mapped[Optional[str]] = mapped_column(String(255))
    provider_restaurant_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("provider_restaurants.id", ondelete="RESTRICT"),
        nullable=False,
    )
    address_snapshot: Mapped[dict] = mapped_column(JSONB, nullable=False)
    address_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("user_addresses.id", ondelete="SET NULL")
    )
    cart_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("carts.id", ondelete="SET NULL")
    )
    fulfillment_status: Mapped[str] = mapped_column(
        String(30), default="pending", nullable=False
    )
    payment_status: Mapped[str] = mapped_column(
        String(20), default="not_paid", nullable=False
    )
    payment_method: Mapped[Optional[str]] = mapped_column(String(50))
    payment_reference: Mapped[Optional[str]] = mapped_column(String(255))
    subtotal: Mapped[str] = mapped_column(Numeric(12, 2), nullable=False)
    tax: Mapped[str] = mapped_column(Numeric(12, 2), default="0", nullable=False)
    delivery_fee: Mapped[str] = mapped_column(
        Numeric(12, 2), default="0", nullable=False
    )
    other_fees: Mapped[str] = mapped_column(Numeric(12, 2), default="0", nullable=False)
    discount: Mapped[str] = mapped_column(Numeric(12, 2), default="0", nullable=False)
    total: Mapped[str] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    estimated_delivery_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    actual_delivery_at: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    cancelled_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    cancellation_reason: Mapped[Optional[str]] = mapped_column(Text)
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    placed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    paid_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="orders")
    provider_connection: Mapped["ProviderConnection"] = relationship(
        back_populates="orders"
    )
    provider_restaurant: Mapped["ProviderRestaurant"] = relationship(
        back_populates="orders"
    )
    address: Mapped[Optional["UserAddress"]] = relationship()
    cart: Mapped[Optional["Cart"]] = relationship(back_populates="order")
    items: Mapped[list["OrderItem"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    status_history: Mapped[list["OrderStatusHistory"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    submission_keys: Mapped[list["OrderSubmissionKey"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    submission_attempts: Mapped[list["OrderSubmissionAttempt"]] = relationship(
        back_populates="order", cascade="all, delete-orphan"
    )
    budget_reservation: Mapped[Optional["BudgetReservation"]] = relationship(
        back_populates="order", uselist=False
    )

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "provider_connection_id"],
            ["provider_connections.user_id", "provider_connections.id"],
            name="fk_order_provider_conn",
        ),
        ForeignKeyConstraint(
            ["user_id", "address_id"],
            ["user_addresses.user_id", "user_addresses.id"],
            name="fk_order_address",
        ),
        Index("ix_orders_user_id", "user_id"),
        Index("ix_orders_provider_conn", "provider_connection_id"),
        Index("ix_orders_fulfillment_status", "fulfillment_status"),
        Index("ix_orders_payment_status", "payment_status"),
        Index("ix_orders_created_at", "created_at"),
        Index("ix_orders_placed_at", "placed_at"),
        Index("ix_orders_paid_at", "paid_at"),
        Index(
            "ix_orders_user_created",
            "user_id",
            "created_at",
        ),
        Index(
            "ix_orders_user_placed",
            "user_id",
            "placed_at",
        ),
        Index(
            "ix_orders_provider_order",
            "provider_connection_id",
            "provider_order_id",
            unique=True,
            postgresql_where=("provider_order_id IS NOT NULL"),
        ),
        Index(
            "ix_orders_cart_unique",
            "cart_id",
            unique=True,
            postgresql_where=("cart_id IS NOT NULL"),
        ),
    )


class OrderItem(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "order_items"

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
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

    order: Mapped["Order"] = relationship(back_populates="items")
    provider_menu_item: Mapped[Optional["ProviderMenuItem"]] = relationship(
        back_populates="order_items"
    )

    __table_args__ = (
        Index("ix_order_items_order_id", "order_id"),
        Index("ix_order_items_provider_menu_item", "provider_menu_item_id"),
        CheckConstraint("quantity > 0", name="ck_order_item_quantity_positive"),
    )


class OrderStatusHistory(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "order_status_history"

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    fulfillment_status: Mapped[Optional[str]] = mapped_column(String(30))
    payment_status: Mapped[Optional[str]] = mapped_column(String(20))
    previous_fulfillment_status: Mapped[Optional[str]] = mapped_column(String(30))
    previous_payment_status: Mapped[Optional[str]] = mapped_column(String(20))
    source: Mapped[str] = mapped_column(String(20), default="provider", nullable=False)
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    order: Mapped["Order"] = relationship(back_populates="status_history")

    __table_args__ = (
        Index("ix_order_status_history_order_id", "order_id"),
        Index("ix_order_status_history_created_at", "created_at"),
    )


class SubmissionKeyStatus(str):
    AVAILABLE = "available"
    CLAIMED = "claimed"
    IN_PROGRESS = "in_progress"
    SUCCESS = "success"
    DEFINITIVE_REJECTION = "definitive_rejection"
    OUTCOME_UNCERTAIN = "outcome_uncertain"
    TRANSPORT_ERROR = "transport_error"


class OrderSubmissionKey(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "order_submission_keys"

    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    idempotency_key: Mapped[str] = mapped_column(String(255), nullable=False)
    current_attempt_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey(
            "order_submission_attempts.id",
            ondelete="SET NULL",
            deferrable=True,
            initially="DEFERRED",
            use_alter=True,
        ),
    )
    status: Mapped[str] = mapped_column(String(30), default="available", nullable=False)
    claim_token: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True))

    order: Mapped["Order"] = relationship(back_populates="submission_keys")
    current_attempt: Mapped[Optional["OrderSubmissionAttempt"]] = relationship()

    __table_args__ = (
        UniqueConstraint("order_id", "idempotency_key", name="uq_order_submission_key"),
        Index("ix_order_submission_keys_order_id", "order_id"),
        Index("ix_order_submission_keys_status", "status"),
        Index("ix_order_submission_keys_claim_token", "claim_token", unique=True),
    )


class SubmissionOutcome(str):
    SUCCESS = "success"
    DEFINITIVE_REJECTION = "definitive_rejection"
    OUTCOME_UNCERTAIN = "outcome_uncertain"
    TRANSPORT_ERROR = "transport_error"


class OrderSubmissionAttempt(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "order_submission_attempts"

    key_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("order_submission_keys.id", ondelete="CASCADE"),
        nullable=False,
    )
    order_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("orders.id", ondelete="CASCADE"),
        nullable=False,
    )
    attempt_number: Mapped[int] = mapped_column(default=1, nullable=False)
    claim_token: Mapped[UUID] = mapped_column(PG_UUID(as_uuid=True), nullable=False)
    request_payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    request_timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    response_timestamp: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True)
    )
    response_payload: Mapped[Optional[dict]] = mapped_column(JSONB)
    response_text: Mapped[Optional[str]] = mapped_column(Text)
    outcome: Mapped[str] = mapped_column(String(30), nullable=False)
    error_code: Mapped[Optional[str]] = mapped_column(String(100))
    provider_order_id: Mapped[Optional[str]] = mapped_column(String(255))

    key: Mapped["OrderSubmissionKey"] = relationship(back_populates="attempts")
    order: Mapped["Order"] = relationship(back_populates="submission_attempts")
    attempts: Mapped[list["OrderSubmissionAttempt"]] = relationship(
        back_populates="key", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint("key_id", "attempt_number", name="uq_order_attempt_number"),
        Index("ix_order_submission_attempts_key_id", "key_id"),
        Index("ix_order_submission_attempts_order_id", "order_id"),
        Index("ix_order_submission_attempts_outcome", "outcome"),
        Index("ix_order_submission_attempts_claim_token", "claim_token", unique=True),
    )
