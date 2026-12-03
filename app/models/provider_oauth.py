from datetime import datetime
from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy import (
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.dialects.postgresql import BYTEA, JSONB, UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.identity import User
    from app.models.carts import Cart
    from app.models.orders import Order


class ProviderOAuthClient(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "provider_oauth_clients"

    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    environment: Mapped[str] = mapped_column(String(30), nullable=False)
    client_id: Mapped[str] = mapped_column(String(255), nullable=False)
    client_secret_encrypted: Mapped[Optional[bytes]] = mapped_column(BYTEA)
    redirect_configuration: Mapped[dict] = mapped_column(
        JSONB, default=dict, nullable=False
    )
    encryption_key_version: Mapped[int] = mapped_column(default=1, nullable=False)

    connections: Mapped[list["ProviderConnection"]] = relationship(
        back_populates="oauth_client"
    )

    __table_args__ = (
        UniqueConstraint(
            "provider", "environment", name="uq_provider_oauth_client_env"
        ),
        Index("ix_provider_oauth_clients_provider_env", "provider", "environment"),
    )


class ProviderConnectionStatus(str):
    PENDING = "pending"
    ACTIVE = "active"
    REVOKED = "revoked"
    EXPIRED = "expired"
    ERROR = "error"


class ProviderConnection(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "provider_connections"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    provider: Mapped[str] = mapped_column(String(50), nullable=False)
    provider_oauth_client_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("provider_oauth_clients.id", ondelete="RESTRICT"),
        nullable=False,
    )
    provider_user_id: Mapped[Optional[str]] = mapped_column(String(255))
    provider_account_email: Mapped[Optional[str]] = mapped_column(String(255))
    provider_account_phone: Mapped[Optional[str]] = mapped_column(String(50))
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    scopes: Mapped[list] = mapped_column(JSONB, default=list, nullable=False)
    extra_data: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    last_sync_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_error_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    last_error_message: Mapped[Optional[str]] = mapped_column(Text)

    user: Mapped["User"] = relationship(back_populates="provider_connections")
    oauth_client: Mapped["ProviderOAuthClient"] = relationship(
        back_populates="connections"
    )
    credentials: Mapped[Optional["OAuthCredentials"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan", uselist=False
    )
    flow_states: Mapped[list["OAuthFlowState"]] = relationship(
        back_populates="connection", cascade="all, delete-orphan"
    )
    carts: Mapped[list["Cart"]] = relationship(
        back_populates="provider_connection", cascade="all, delete-orphan"
    )
    orders: Mapped[list["Order"]] = relationship(
        back_populates="provider_connection", cascade="all, delete-orphan"
    )

    __table_args__ = (
        UniqueConstraint(
            "user_id", "provider", name="uq_provider_connection_user_provider"
        ),
        UniqueConstraint("user_id", "id", name="uq_provider_connection_user_id"),
        Index("ix_provider_connections_user_id", "user_id"),
        Index("ix_provider_connections_provider", "provider"),
        Index("ix_provider_connections_status", "status"),
        Index("ix_provider_connections_oauth_client", "provider_oauth_client_id"),
    )


class OAuthCredentials(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "oauth_credentials"

    connection_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("provider_connections.id", ondelete="CASCADE"),
        unique=True,
        nullable=False,
    )
    access_token_encrypted: Mapped[bytes] = mapped_column(BYTEA, nullable=False)
    refresh_token_encrypted: Mapped[Optional[bytes]] = mapped_column(BYTEA)
    token_type: Mapped[str] = mapped_column(
        String(50), default="Bearer", nullable=False
    )
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )
    scope: Mapped[Optional[str]] = mapped_column(Text)
    encryption_key_version: Mapped[int] = mapped_column(default=1, nullable=False)

    connection: Mapped["ProviderConnection"] = relationship(
        back_populates="credentials"
    )

    __table_args__ = (
        Index("ix_oauth_credentials_connection_id", "connection_id", unique=True),
        Index("ix_oauth_credentials_expires_at", "expires_at"),
        Index("ix_oauth_credentials_key_version", "encryption_key_version"),
    )


class OAuthFlowState(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "oauth_flow_state"

    connection_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("provider_connections.id", ondelete="CASCADE"),
        nullable=False,
    )
    state: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    pkce_verifier_encrypted: Mapped[Optional[bytes]] = mapped_column(BYTEA)
    code_challenge: Mapped[Optional[str]] = mapped_column(String(255))
    redirect_uri: Mapped[str] = mapped_column(String(500), nullable=False)
    requested_scopes: Mapped[Optional[str]] = mapped_column(Text)
    auth_code_encrypted: Mapped[Optional[bytes]] = mapped_column(BYTEA)
    claim_token: Mapped[Optional[UUID]] = mapped_column(PG_UUID(as_uuid=True))
    consumed_at: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True))
    expires_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False
    )

    connection: Mapped["ProviderConnection"] = relationship(
        back_populates="flow_states"
    )

    __table_args__ = (
        Index("ix_oauth_flow_state_connection_id", "connection_id"),
        Index("ix_oauth_flow_state_state", "state", unique=True),
        Index("ix_oauth_flow_state_expires_at", "expires_at"),
        Index("ix_oauth_flow_state_consumed", "consumed_at"),
    )
