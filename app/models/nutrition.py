from datetime import datetime
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.identity import User


class NutritionProfile(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "nutrition_profiles"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    age: Mapped[Optional[int]] = mapped_column(Integer)
    sex: Mapped[Optional[str]] = mapped_column(String(20))
    height_cm: Mapped[Optional[str]] = mapped_column(Numeric(5, 2))
    weight_kg: Mapped[Optional[str]] = mapped_column(Numeric(5, 2))
    activity_level: Mapped[Optional[str]] = mapped_column(String(30))
    goal: Mapped[Optional[str]] = mapped_column(String(30))
    target_calories: Mapped[Optional[int]] = mapped_column(Integer)
    target_protein_g: Mapped[Optional[int]] = mapped_column(Integer)
    target_carbs_g: Mapped[Optional[int]] = mapped_column(Integer)
    target_fat_g: Mapped[Optional[int]] = mapped_column(Integer)
    target_fiber_g: Mapped[Optional[int]] = mapped_column(Integer)
    target_sodium_mg: Mapped[Optional[int]] = mapped_column(Integer)
    target_sugar_g: Mapped[Optional[int]] = mapped_column(Integer)
    home_food_pct: Mapped[int] = mapped_column(Integer, default=50, nullable=False)
    is_confirmed: Mapped[bool] = mapped_column(default=False, nullable=False)
    calculated_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="nutrition_profile")
    logs: Mapped[list["NutritionLog"]] = relationship(
        back_populates="profile", cascade="all, delete-orphan"
    )

    __table_args__ = (
        CheckConstraint("age BETWEEN 1 AND 120", name="ck_nutrition_age"),
        CheckConstraint(
            "home_food_pct BETWEEN 0 AND 100", name="ck_nutrition_home_food_pct"
        ),
        CheckConstraint("height_cm > 0", name="ck_nutrition_height_positive"),
        CheckConstraint("weight_kg > 0", name="ck_nutrition_weight_positive"),
    )


class LogSource(str):
    ORDER = "order"
    MANUAL = "manual"
    ESTIMATE = "estimate"


class NutritionLog(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "nutrition_logs"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    order_id: Mapped[Optional[UUID]] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("orders.id", ondelete="SET NULL")
    )
    logged_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    source: Mapped[str] = mapped_column(String(20), nullable=False)
    estimate_source: Mapped[Optional[str]] = mapped_column(String(50))
    estimate_confidence: Mapped[Optional[str]] = mapped_column(String(20))
    calories: Mapped[Optional[int]] = mapped_column(Integer)
    protein_g: Mapped[Optional[str]] = mapped_column(Numeric(5, 2))
    carbs_g: Mapped[Optional[str]] = mapped_column(Numeric(5, 2))
    fat_g: Mapped[Optional[str]] = mapped_column(Numeric(5, 2))
    fiber_g: Mapped[Optional[str]] = mapped_column(Numeric(5, 2))
    sodium_mg: Mapped[Optional[int]] = mapped_column(Integer)
    sugar_g: Mapped[Optional[str]] = mapped_column(Numeric(5, 2))
    meal_type: Mapped[Optional[str]] = mapped_column(String(20))
    notes: Mapped[Optional[str]] = mapped_column(Text)
    is_estimate: Mapped[bool] = mapped_column(default=True, nullable=False)
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)

    profile: Mapped[Optional["NutritionProfile"]] = relationship(back_populates="logs")

    __table_args__ = (
        Index("ix_nutrition_logs_user_id", "user_id"),
        Index("ix_nutrition_logs_logged_at", "logged_at"),
        Index("ix_nutrition_logs_order_id", "order_id"),
        Index("ix_nutrition_logs_source", "source"),
        Index(
            "ix_nutrition_logs_user_logged",
            "user_id",
            "logged_at",
        ),
    )
