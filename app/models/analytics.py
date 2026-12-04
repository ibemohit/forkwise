from typing import TYPE_CHECKING, Optional
from uuid import UUID

from sqlalchemy import (
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PG_UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, TimestampMixin, UUIDMixin

if TYPE_CHECKING:
    from app.models.conversations import Conversation
    from app.models.identity import User, UserIdentity, UserSession


class AnalyticsEvent(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "analytics_events"

    user_id: Mapped[UUID] = mapped_column(
        PG_UUID(as_uuid=True),
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    conversation_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("conversations.id", ondelete="SET NULL")
    )
    identity_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("user_identities.id", ondelete="SET NULL")
    )
    session_id: Mapped[UUID | None] = mapped_column(
        PG_UUID(as_uuid=True), ForeignKey("user_sessions.id", ondelete="SET NULL")
    )
    event_type: Mapped[str] = mapped_column(String(50), nullable=False)
    event_name: Mapped[str] = mapped_column(String(100), nullable=False)
    properties: Mapped[dict] = mapped_column(JSONB, default=dict, nullable=False)
    provider: Mapped[str | None] = mapped_column(String(50))

    user: Mapped["User"] = relationship(back_populates="analytics_events")
    conversation: Mapped[Optional["Conversation"]] = relationship(
        back_populates="analytics_events"
    )
    identity: Mapped[Optional["UserIdentity"]] = relationship()
    session: Mapped[Optional["UserSession"]] = relationship()

    __table_args__ = (
        ForeignKeyConstraint(
            ["user_id", "conversation_id"],
            ["conversations.user_id", "conversations.id"],
            name="fk_analytics_conversation",
        ),
        ForeignKeyConstraint(
            ["user_id", "identity_id"],
            ["user_identities.user_id", "user_identities.id"],
            name="fk_analytics_identity",
        ),
        ForeignKeyConstraint(
            ["user_id", "session_id"],
            ["user_sessions.user_id", "user_sessions.id"],
            name="fk_analytics_session",
        ),
        Index("ix_analytics_events_user_id", "user_id"),
        Index("ix_analytics_events_type", "event_type"),
        Index("ix_analytics_events_created_at", "created_at"),
        Index("ix_analytics_events_conversation_id", "conversation_id"),
        Index("ix_analytics_events_identity_id", "identity_id"),
        Index("ix_analytics_events_session_id", "session_id"),
        Index(
            "ix_analytics_user_type_time",
            "user_id",
            "event_type",
            "created_at",
        ),
    )
