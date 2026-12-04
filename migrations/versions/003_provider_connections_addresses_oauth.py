"""003_provider_connections_addresses_oauth

Revision ID: 003
Revises: 002
Create Date: 2026-12-03 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "003"
down_revision = "002"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # provider_connections
    op.create_table(
        "provider_connections",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column(
            "provider_oauth_client_id", postgresql.UUID(as_uuid=True), nullable=False
        ),
        sa.Column("provider_user_id", sa.String(255), nullable=True),
        sa.Column("provider_account_email", sa.String(255), nullable=True),
        sa.Column("provider_account_phone", sa.String(50), nullable=True),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("scopes", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column(
            "extra_data", postgresql.JSONB(), server_default="{}", nullable=False
        ),
        sa.Column("last_sync_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error_message", sa.Text(), nullable=True),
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
            name="fk_provider_connections_user_id",
        ),
        sa.ForeignKeyConstraint(
            ["provider_oauth_client_id"],
            ["provider_oauth_clients.id"],
            ondelete="RESTRICT",
            name="fk_provider_connections_oauth_client",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_provider_connections"),
        sa.UniqueConstraint(
            "user_id", "provider", name="uq_provider_connection_user_provider"
        ),
        sa.UniqueConstraint("user_id", "id", name="uq_provider_connection_user_id"),
    )
    op.create_index(
        "ix_provider_connections_user_id", "provider_connections", ["user_id"]
    )
    op.create_index(
        "ix_provider_connections_provider", "provider_connections", ["provider"]
    )
    op.create_index(
        "ix_provider_connections_status", "provider_connections", ["status"]
    )
    op.create_index(
        "ix_provider_connections_oauth_client",
        "provider_connections",
        ["provider_oauth_client_id"],
    )

    # user_addresses
    op.create_table(
        "user_addresses",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "provider_connection_id", postgresql.UUID(as_uuid=True), nullable=True
        ),
        sa.Column("provider_address_id", sa.String(255), nullable=True),
        sa.Column("label", sa.String(100), nullable=False),
        sa.Column("line1", sa.String(255), nullable=False),
        sa.Column("line2", sa.String(255), nullable=True),
        sa.Column("city", sa.String(100), nullable=False),
        sa.Column("state", sa.String(100), nullable=True),
        sa.Column("postal_code", sa.String(20), nullable=False),
        sa.Column("country", sa.String(2), server_default="IN", nullable=False),
        sa.Column("latitude", sa.String(20), nullable=True),
        sa.Column("longitude", sa.String(20), nullable=True),
        sa.Column("is_default", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("is_verified", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "extra_data", postgresql.JSONB(), server_default="{}", nullable=False
        ),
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
            name="fk_user_addresses_user_id",
        ),
        sa.ForeignKeyConstraint(
            ["provider_connection_id"],
            ["provider_connections.id"],
            ondelete="SET NULL",
            name="fk_user_addresses_provider_connection",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_user_addresses"),
        sa.UniqueConstraint("user_id", "id", name="uq_user_address_user_id"),
    )
    op.create_index("ix_user_addresses_user_id", "user_addresses", ["user_id"])
    op.create_index(
        "ix_user_addresses_provider", "user_addresses", ["provider_connection_id"]
    )
    op.create_index(
        "ix_user_addresses_default",
        "user_addresses",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_default = true"),
    )

    # oauth_credentials
    op.create_table(
        "oauth_credentials",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("connection_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("access_token_encrypted", postgresql.BYTEA(), nullable=False),
        sa.Column("refresh_token_encrypted", postgresql.BYTEA(), nullable=True),
        sa.Column("token_type", sa.String(50), server_default="Bearer", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("scope", sa.Text(), nullable=True),
        sa.Column(
            "encryption_key_version", sa.Integer(), server_default="1", nullable=False
        ),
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
            ["connection_id"],
            ["provider_connections.id"],
            ondelete="CASCADE",
            name="fk_oauth_credentials_connection_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_oauth_credentials"),
        sa.UniqueConstraint("connection_id", name="uq_oauth_credentials_connection_id"),
    )
    op.create_index(
        "ix_oauth_credentials_expires_at", "oauth_credentials", ["expires_at"]
    )
    op.create_index(
        "ix_oauth_credentials_key_version",
        "oauth_credentials",
        ["encryption_key_version"],
    )

    # oauth_flow_state
    op.create_table(
        "oauth_flow_state",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("connection_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("state", sa.String(255), nullable=False),
        sa.Column("pkce_verifier_encrypted", postgresql.BYTEA(), nullable=True),
        sa.Column("code_challenge", sa.String(255), nullable=True),
        sa.Column("redirect_uri", sa.String(500), nullable=False),
        sa.Column("requested_scopes", sa.Text(), nullable=True),
        sa.Column("auth_code_encrypted", postgresql.BYTEA(), nullable=True),
        sa.Column("claim_token", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["connection_id"],
            ["provider_connections.id"],
            ondelete="CASCADE",
            name="fk_oauth_flow_state_connection_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_oauth_flow_state"),
        sa.UniqueConstraint("state", name="uq_oauth_flow_state_state"),
    )
    op.create_index(
        "ix_oauth_flow_state_connection_id", "oauth_flow_state", ["connection_id"]
    )
    op.create_index(
        "ix_oauth_flow_state_expires_at", "oauth_flow_state", ["expires_at"]
    )
    op.create_index("ix_oauth_flow_state_consumed", "oauth_flow_state", ["consumed_at"])


def downgrade() -> None:
    op.drop_table("oauth_flow_state")
    op.drop_table("oauth_credentials")
    op.drop_table("user_addresses")
    op.drop_table("provider_connections")
