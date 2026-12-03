"""001_core_identity_auth

Revision ID: 001
Revises:
Create Date: 2026-12-03 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    # users
    op.create_table(
        "users",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("display_name", sa.String(100), nullable=True),
        sa.Column("avatar_url", sa.Text(), nullable=True),
        sa.Column("timezone", sa.String(50), server_default="UTC", nullable=False),
        sa.Column("locale", sa.String(10), server_default="en", nullable=False),
        sa.Column("is_active", sa.Boolean(), server_default="true", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.PrimaryKeyConstraint("id", name="pk_users"),
    )
    op.create_index("ix_users_is_active", "users", ["is_active"])

    # user_identities
    op.create_table(
        "user_identities",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("identity_type", sa.String(30), nullable=False),
        sa.Column("identity_provider", sa.String(50), nullable=False),
        sa.Column("external_subject_encrypted", postgresql.BYTEA(), nullable=False),
        sa.Column("identity_hmac", postgresql.BYTEA(), nullable=False),
        sa.Column("hmac_key_version", sa.Integer(), server_default="1", nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "extra_data", postgresql.JSONB(), server_default="{}", nullable=False
        ),
        sa.Column("is_primary", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
            name="fk_user_identities_user_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_identities"),
        sa.UniqueConstraint(
            "user_id",
            "identity_type",
            "identity_provider",
            name="uq_user_identity_type_provider",
        ),
        sa.UniqueConstraint(
            "identity_provider",
            "identity_hmac",
            "hmac_key_version",
            name="uq_identity_hmac_lookup",
        ),
        sa.UniqueConstraint("user_id", "id", name="uq_user_identity_user_id"),
    )
    op.create_index("ix_user_identities_user_id", "user_identities", ["user_id"])
    op.create_index(
        "ix_user_identities_hmac_lookup",
        "user_identities",
        ["identity_provider", "identity_hmac", "hmac_key_version"],
    )
    op.create_index(
        "ix_user_identities_primary", "user_identities", ["user_id", "is_primary"]
    )

    # user_sessions
    op.create_table(
        "user_sessions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("identity_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("session_token_hash", sa.String(255), nullable=False),
        sa.Column("device_info", postgresql.JSONB(), nullable=True),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("revoked_at", sa.DateTime(timezone=True), nullable=True),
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
            name="fk_user_sessions_user_id",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "identity_id"],
            ["user_identities.user_id", "user_identities.id"],
            name="fk_user_session_identity",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_sessions"),
        sa.UniqueConstraint("session_token_hash", name="uq_user_sessions_token_hash"),
        sa.UniqueConstraint("user_id", "id", name="uq_user_session_user_id"),
    )
    op.create_index("ix_user_sessions_user_id", "user_sessions", ["user_id"])
    op.create_index("ix_user_sessions_expires_at", "user_sessions", ["expires_at"])
    op.create_index("ix_user_sessions_identity_id", "user_sessions", ["identity_id"])

    # user_preferences
    op.create_table(
        "user_preferences",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "dietary_restrictions",
            postgresql.JSON(),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("allergens", postgresql.JSON(), server_default="[]", nullable=False),
        sa.Column(
            "cuisine_preferences",
            postgresql.JSON(),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "spice_tolerance", sa.String(20), server_default="medium", nullable=False
        ),
        sa.Column(
            "price_sensitivity", sa.String(20), server_default="medium", nullable=False
        ),
        sa.Column(
            "notification_preferences",
            postgresql.JSON(),
            server_default="{}",
            nullable=False,
        ),
        sa.Column(
            "privacy_settings", postgresql.JSON(), server_default="{}", nullable=False
        ),
        sa.Column(
            "nutrition_tracking_enabled",
            sa.Boolean(),
            server_default="false",
            nullable=False,
        ),
        sa.Column("nutrition_consent_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
            name="fk_user_preferences_user_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_preferences"),
        sa.UniqueConstraint("user_id", name="uq_user_preferences_user_id"),
    )


def downgrade() -> None:
    op.drop_table("user_preferences")
    op.drop_table("user_sessions")
    op.drop_table("user_identities")
    op.drop_table("users")
