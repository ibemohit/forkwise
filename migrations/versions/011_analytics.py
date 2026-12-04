"""011_analytics

Revision ID: 011
Revises: 010
Create Date: 2026-12-03 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "011"
down_revision = "010"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # analytics_events
    op.create_table(
        "analytics_events",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("conversation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("identity_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("session_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("event_type", sa.String(50), nullable=False),
        sa.Column("event_name", sa.String(100), nullable=False),
        sa.Column(
            "properties", postgresql.JSONB(), server_default="{}", nullable=False
        ),
        sa.Column("provider", sa.String(50), nullable=True),
        sa.Column("is_demo", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
            name="fk_analytics_events_user_id",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "conversation_id"],
            ["conversations.user_id", "conversations.id"],
            name="fk_analytics_conversation",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "identity_id"],
            ["user_identities.user_id", "user_identities.id"],
            name="fk_analytics_identity",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "session_id"],
            ["user_sessions.user_id", "user_sessions.id"],
            name="fk_analytics_session",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_analytics_events"),
    )
    op.create_index("ix_analytics_events_user_id", "analytics_events", ["user_id"])
    op.create_index("ix_analytics_events_type", "analytics_events", ["event_type"])
    op.create_index(
        "ix_analytics_events_created_at", "analytics_events", ["created_at"]
    )
    op.create_index(
        "ix_analytics_events_conversation_id", "analytics_events", ["conversation_id"]
    )
    op.create_index(
        "ix_analytics_events_identity_id", "analytics_events", ["identity_id"]
    )
    op.create_index(
        "ix_analytics_events_session_id", "analytics_events", ["session_id"]
    )


def downgrade() -> None:
    op.drop_table("analytics_events")
