import enum
from datetime import datetime
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy import (
    JSON,
    Boolean,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import BYTEA, INET, JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.addresses import UserAddress
    from app.models.analytics import AnalyticsEvent
    from app.models.budget import BudgetProfile, BudgetReservation
    from app.models.carts import Cart
    from app.models.conversations import Conversation
    from app.models.nutrition import NutritionProfile
    from app.models.orders import Order
    from app.models.provider_oauth import ProviderConnection


class IdentityType(str, enum.Enum):
    WEBSITE = "website"
    WHATSAPP = "whatsapp"
    EMAIL = "email"
    PHONE = "phone"
    APPLE = "apple"
    GOOGLE = "google"


class IdentityProvider(str, enum.Enum):
    META = "meta"
    GOOGLE = "google"
    APPLE = "apple"
    NATIVE = "native"
    CUSTOM = "custom"


class User(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "users"

    display_name: Mapped[str | None] = mapped_column(String(100))
    avatar_url: Mapped[str | None] = mapped_column(Text)
    timezone: Mapped[str] = mapped_column(String(50), default="UTC", nullable=False)
    locale: Mapped[str] = mapped_column(String(10), default="en", nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    identities: Mapped[list["UserIdentity"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    provider_connections: Mapped[list["ProviderConnection"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    addresses: Mapped[list["UserAddress"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    preferences: Mapped[Optional["UserPreferences"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    budget_profiles: Mapped[list["BudgetProfile"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    budget_reservations: Mapped[list["BudgetReservation"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    nutrition_profile: Mapped[Optional["NutritionProfile"]] = relationship(
        back_populates="user", cascade="all, delete-orphan", uselist=False
    )
    analytics_events: Mapped[list["AnalyticsEvent"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    carts: Mapped[list["Cart"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(
        back_populates="user", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_users_is_active", "is_active"),)


class UserIdentity(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "user_identities"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    identity_type: Mapped[str] = mapped_column(String(30), nullable=False)
    identity_provider: Mapped[str] = mapped_column(String(50), nullable=False)
    external_subject_encrypted: Mapped[bytes] = mapped_column(BYTEA, nullable=False)
    identity_hmac: Mapped[bytes] = mapped_column(BYTEA, nullable=False)
    hmac_key_version: Mapped[int] = mapped_column(default=1, nullable=False)
    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    is_primary: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    user: Mapped["User"] = relationship(back_populates="identities")
    sessions: Mapped[list["UserSession"]] = relationship(
        back_populates="identity", cascade="all, delete-orphan"
    )
    conversations: Mapped[list["Conversation"]] = relationship(
        back_populates="identity", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "identity_type",
            "identity_provider",
            name="uq_user_identity_type_provider",
        ),
        UniqueConstraint(
            "identity_provider",
            "identity_hmac",
            "hmac_key_version",
            name="uq_identity_hmac_lookup",
        ),
        UniqueConstraint("user_id", "id", name="uq_user_identity_user_id"),
        Index("ix_user_identities_user_id", "user_id"),
        Index(
            "ix_user_identities_hmac_lookup",
            "identity_provider",
            "identity_hmac",
            "hmac_key_version",
        ),
        Index("ix_user_identities_primary", "user_id", "is_primary"),
    )


class UserSession(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "user_sessions"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    identity_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("user_identities.id", ondelete="CASCADE"),
        nullable=False,
    )
    session_token_hash: Mapped[str] = mapped_column(
        String(255), unique=True, nullable=False
    )
    device_info: Mapped[dict | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(INET)
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    user: Mapped["User"] = relationship(back_populates="sessions")
    identity: Mapped["UserIdentity"] = relationship(back_populates="sessions")

    __table_args__ = (
        UniqueConstraint("user_id", "id", name="uq_user_session_user_id"),
        ForeignKeyConstraint(
            ["user_id", "identity_id"],
            ["user_identities.user_id", "user_identities.id"],
            name="fk_user_session_identity",
        ),
        Index("ix_user_sessions_user_id", "user_id"),
        Index("ix_user_sessions_expires_at", "expires_at"),
        Index("ix_user_sessions_identity_id", "identity_id"),
        Index("ix_user_sessions_user_id_expires", "user_id", "expires_at"),
    )


class UserPreferences(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "user_preferences"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    dietary_restrictions: Mapped[list] = mapped_column(
        JSON, default=list, nullable=False
    )
    allergens: Mapped[list] = mapped_column(JSON, default=list, nullable=False)
    cuisine_preferences: Mapped[list] = mapped_column(
        JSON, default=list, nullable=False
    )
    spice_tolerance: Mapped[str] = mapped_column(
        String(20), default="medium", nullable=False
    )
    price_sensitivity: Mapped[str] = mapped_column(
        String(20), default="medium", nullable=False
    )
    notification_preferences: Mapped[dict] = mapped_column(
        JSON, default=dict, nullable=False
    )
    privacy_settings: Mapped[dict] = mapped_column(JSON, default=dict, nullable=False)
    nutrition_tracking_enabled: Mapped[bool] = mapped_column(
        Boolean, default=False, nullable=False
    )
    nutrition_consent_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True)
    )

    user: Mapped["User"] = relationship(back_populates="preferences")
