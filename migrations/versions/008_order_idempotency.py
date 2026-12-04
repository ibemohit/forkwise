"""008_order_idempotency

Revision ID: 008
Revises: 007
Create Date: 2026-12-03 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "008"
down_revision = "007"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # 1. Create order_submission_keys WITHOUT the FK to order_submission_attempts
    op.create_table(
        "order_submission_keys",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("idempotency_key", sa.String(255), nullable=False),
        sa.Column("current_attempt_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("status", sa.String(30), server_default="available", nullable=False),
        sa.Column("claim_token", postgresql.UUID(as_uuid=True), nullable=True),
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
            ["order_id"],
            ["orders.id"],
            ondelete="CASCADE",
            name="fk_order_submission_keys_order_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_order_submission_keys"),
        sa.UniqueConstraint(
            "order_id", "idempotency_key", name="uq_order_submission_key"
        ),
    )
    op.create_index(
        "ix_order_submission_keys_order_id", "order_submission_keys", ["order_id"]
    )
    op.create_index(
        "ix_order_submission_keys_status", "order_submission_keys", ["status"]
    )
    op.create_index(
        "ix_order_submission_keys_claim_token",
        "order_submission_keys",
        ["claim_token"],
        unique=True,
    )

    # 2. Create order_submission_attempts with FK to order_submission_keys
    op.create_table(
        "order_submission_attempts",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("key_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("attempt_number", sa.Integer(), server_default="1", nullable=False),
        sa.Column("claim_token", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("request_payload", postgresql.JSONB(), nullable=False),
        sa.Column("request_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("response_timestamp", sa.DateTime(timezone=True), nullable=True),
        sa.Column("response_payload", postgresql.JSONB(), nullable=True),
        sa.Column("response_text", sa.Text(), nullable=True),
        sa.Column("outcome", sa.String(30), nullable=False),
        sa.Column("error_code", sa.String(100), nullable=True),
        sa.Column("provider_order_id", sa.String(255), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["key_id"],
            ["order_submission_keys.id"],
            ondelete="CASCADE",
            name="fk_order_submission_attempts_key_id",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            ondelete="CASCADE",
            name="fk_order_submission_attempts_order_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_order_submission_attempts"),
        sa.UniqueConstraint("key_id", "attempt_number", name="uq_order_attempt_number"),
    )
    op.create_index(
        "ix_order_submission_attempts_key_id", "order_submission_attempts", ["key_id"]
    )
    op.create_index(
        "ix_order_submission_attempts_order_id",
        "order_submission_attempts",
        ["order_id"],
    )
    op.create_index(
        "ix_order_submission_attempts_outcome", "order_submission_attempts", ["outcome"]
    )
    op.create_index(
        "ix_order_submission_attempts_claim_token",
        "order_submission_attempts",
        ["claim_token"],
        unique=True,
    )

    # 3. Add the circular FK: order_submission_keys.current_attempt_id -> order_submission_attempts.id
    op.create_foreign_key(
        "fk_order_submission_keys_current_attempt",
        "order_submission_keys",
        "order_submission_attempts",
        ["current_attempt_id"],
        ["id"],
        ondelete="SET NULL",
        deferrable=True,
        initially="DEFERRED",
    )


def downgrade() -> None:
    # Drop the circular FK first
    op.drop_constraint(
        "fk_order_submission_keys_current_attempt",
        "order_submission_keys",
        type_="foreignkey",
    )
    # Then drop dependent tables in correct order
    op.drop_table("order_submission_attempts")
    op.drop_table("order_submission_keys")
