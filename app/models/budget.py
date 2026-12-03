from datetime import date, datetime
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.identity import User
    from app.models.orders import Order


class BudgetPeriod(str):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"


class BudgetProfile(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "budget_profiles"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name: Mapped[str] = mapped_column(
        String(100), default="Monthly Food Budget", nullable=False
    )
    period: Mapped[str] = mapped_column(String(20), nullable=False)
    amount: Mapped[str] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    alert_threshold_pct: Mapped[int] = mapped_column(default=80, nullable=False)
    hard_limit: Mapped[bool] = mapped_column(default=False, nullable=False)
    rollover_unused: Mapped[bool] = mapped_column(default=False, nullable=False)
    reservation_ttl_minutes: Mapped[int] = mapped_column(default=15, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[Optional[date]] = mapped_column(Date)
    is_active: Mapped[bool] = mapped_column(default=True, nullable=False)

    user: Mapped["User"] = relationship(back_populates="budget_profiles")
    transactions: Mapped[list["BudgetTransaction"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )
    reservations: Mapped[list["BudgetReservation"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index(
            "uq_budget_profile_user_period_currency",
            "user_id",
            "period",
            "currency",
            unique=True,
            postgresql_where=("is_active = true"),
        ),
        CheckConstraint(
            "alert_threshold_pct BETWEEN 1 AND 100", name="ck_budget_threshold_pct"
        ),
        CheckConstraint(
            "reservation_ttl_minutes > 0", name="ck_budget_reservation_ttl"
        ),
        Index("ix_budget_profiles_user_id", "user_id"),
        Index(
            "ix_budget_profiles_active_period",
            "user_id",
            "period",
            "currency",
            postgresql_where=("is_active = true"),
        ),
    )


class TransactionType(str):
    SPENDING = "spending"
    ADJUSTMENT = "adjustment"
    ROLLOVER = "rollover"
    REFUND = "refund"


class TransactionDirection(str):
    DEBIT = "debit"
    CREDIT = "credit"


class BudgetTransaction(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "budget_transactions"

    budget_profile_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("budget_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    order_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL")
    )
    reservation_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("budget_reservations.id", ondelete="SET NULL"),
    )
    refund_event_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(
            as_uuid=True
        )  # ForeignKey("refund_events.id", ondelete="SET NULL") -- future table
    )
    transaction_type: Mapped[str] = mapped_column(String(20), nullable=False)
    direction: Mapped[str] = mapped_column(String(10), nullable=False)
    amount: Mapped[str] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    description: Mapped[Optional[str]] = mapped_column(String(255))
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    is_demo: Mapped[bool] = mapped_column(default=False, nullable=False)

    profile: Mapped["BudgetProfile"] = relationship(back_populates="transactions")

    __table_args__ = (
        CheckConstraint(
            "((transaction_type = 'spending' AND direction = 'debit') OR "
            "(transaction_type = 'refund' AND direction = 'credit') OR "
            "(transaction_type = 'adjustment' AND direction IN ('debit', 'credit')) OR "
            "(transaction_type = 'rollover' AND direction = 'credit'))",
            name="ck_budget_txn_type_direction",
        ),
        CheckConstraint("amount > 0", name="ck_budget_txn_amount_positive"),
        Index(
            "uq_budget_txn_order_spending",
            "order_id",
            unique=True,
            postgresql_where=("order_id IS NOT NULL AND transaction_type = 'spending'"),
        ),
        Index(
            "uq_budget_txn_refund_event",
            "refund_event_id",
            unique=True,
            postgresql_where=("refund_event_id IS NOT NULL"),
        ),
        Index(
            "uq_budget_txn_reservation",
            "reservation_id",
            unique=True,
            postgresql_where=("reservation_id IS NOT NULL"),
        ),
        Index("ix_budget_transactions_profile_id", "budget_profile_id"),
        Index(
            "ix_budget_transactions_period",
            "budget_profile_id",
            "period_start",
            "period_end",
        ),
        Index("ix_budget_transactions_order_id", "order_id"),
        Index("ix_budget_transactions_reservation_id", "reservation_id"),
        Index("ix_budget_transactions_refund_event_id", "refund_event_id"),
        Index("ix_budget_transactions_direction", "direction"),
    )


class ReservationStatus(str):
    PENDING = "pending"
    CONSUMED = "consumed"
    RELEASED = "released"
    EXPIRED = "expired"


class BudgetReservation(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "budget_reservations"

    budget_profile_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("budget_profiles.id", ondelete="CASCADE"),
        nullable=False,
    )
    order_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL")
    )
    amount: Mapped[str] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), default="INR", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    period_start: Mapped[date] = mapped_column(Date, nullable=False)
    period_end: Mapped[date] = mapped_column(Date, nullable=False)
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    released_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    profile: Mapped["BudgetProfile"] = relationship(back_populates="reservations")
    order: Mapped[Optional["Order"]] = relationship(back_populates="budget_reservation")

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_budget_reservation_amount_positive"),
        Index("ix_budget_reservations_profile_id", "budget_profile_id"),
        Index("ix_budget_reservations_order_id", "order_id"),
        Index("ix_budget_reservations_status", "status"),
        Index("ix_budget_reservations_expires_at", "expires_at"),
        Index(
            "ix_budget_reservations_period",
            "budget_profile_id",
            "period_start",
            "period_end",
        ),
    )
