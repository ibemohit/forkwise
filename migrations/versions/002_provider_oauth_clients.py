"""002_provider_oauth_clients

Revision ID: 002
Revises: 001
Create Date: 2026-12-03 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "002"
down_revision = "001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # provider_oauth_clients
    op.create_table(
        "provider_oauth_clients",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("environment", sa.String(30), nullable=False),
        sa.Column("client_id", sa.String(255), nullable=False),
        sa.Column("client_secret_encrypted", postgresql.BYTEA(), nullable=True),
        sa.Column(
            "redirect_configuration",
            postgresql.JSONB(),
            server_default="{}",
            nullable=False,
        ),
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
        sa.PrimaryKeyConstraint("id", name="pk_provider_oauth_clients"),
        sa.UniqueConstraint(
            "provider", "environment", name="uq_provider_oauth_client_env"
        ),
    )
    op.create_index(
        "ix_provider_oauth_clients_provider_env",
        "provider_oauth_clients",
        ["provider", "environment"],
    )


def downgrade() -> None:
    op.drop_table("provider_oauth_clients")
