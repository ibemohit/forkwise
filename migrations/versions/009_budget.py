"""009_budget

Revision ID: 009
Revises: 008
Create Date: 2026-12-03 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "009"
down_revision = "008"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # budget_profiles
    op.create_table(
        "budget_profiles",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "name", sa.String(100), server_default="Monthly Food Budget", nullable=False
        ),
        sa.Column("period", sa.String(20), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column(
            "alert_threshold_pct", sa.Integer(), server_default="80", nullable=False
        ),
        sa.Column("hard_limit", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "rollover_unused", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column(
            "reservation_ttl_minutes", sa.Integer(), server_default="15", nullable=False
        ),
        sa.Column("start_date", sa.Date(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
            name="fk_budget_profiles_user_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_budget_profiles"),
    )
    op.create_index("ix_budget_profiles_user_id", "budget_profiles", ["user_id"])
    op.create_index(
        "ix_budget_profiles_active_period",
        "budget_profiles",
        ["user_id", "period", "currency"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )

    # budget_reservations
    op.create_table(
        "budget_reservations",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("budget_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column("status", sa.String(20), server_default="pending", nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column(
            "extra_data", postgresql.JSONB(), server_default="{}", nullable=False
        ),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("released_at", sa.DateTime(timezone=True), nullable=True),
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
            ["budget_profile_id"],
            ["budget_profiles.id"],
            ondelete="CASCADE",
            name="fk_budget_reservations_budget_profile_id",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            ondelete="SET NULL",
            name="fk_budget_reservations_order_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_budget_reservations"),
        sa.CheckConstraint("amount > 0", name="ck_budget_reservation_amount_positive"),
    )
    op.create_index(
        "ix_budget_reservations_profile_id",
        "budget_reservations",
        ["budget_profile_id"],
    )
    op.create_index(
        "ix_budget_reservations_order_id", "budget_reservations", ["order_id"]
    )
    op.create_index("ix_budget_reservations_status", "budget_reservations", ["status"])
    op.create_index(
        "ix_budget_reservations_expires_at", "budget_reservations", ["expires_at"]
    )
    op.create_index(
        "ix_budget_reservations_period",
        "budget_reservations",
        ["budget_profile_id", "period_start", "period_end"],
    )

    # budget_transactions
    op.create_table(
        "budget_transactions",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("budget_profile_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("reservation_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("refund_event_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("transaction_type", sa.String(20), nullable=False),
        sa.Column("direction", sa.String(10), nullable=False),
        sa.Column("amount", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column("description", sa.String(255), nullable=True),
        sa.Column("period_start", sa.Date(), nullable=False),
        sa.Column("period_end", sa.Date(), nullable=False),
        sa.Column(
            "extra_data", postgresql.JSONB(), server_default="{}", nullable=False
        ),
        sa.Column("is_demo", sa.Boolean(), server_default="false", nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["budget_profile_id"],
            ["budget_profiles.id"],
            ondelete="CASCADE",
            name="fk_budget_transactions_budget_profile_id",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            ondelete="SET NULL",
            name="fk_budget_transactions_order_id",
        ),
        sa.ForeignKeyConstraint(
            ["reservation_id"],
            ["budget_reservations.id"],
            ondelete="SET NULL",
            name="fk_budget_transactions_reservation_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_budget_transactions"),
        sa.CheckConstraint(
            "((transaction_type = 'spending' AND direction = 'debit') OR "
            "(transaction_type = 'refund' AND direction = 'credit') OR "
            "(transaction_type = 'adjustment' AND direction IN ('debit', 'credit')) OR "
            "(transaction_type = 'rollover' AND direction = 'credit'))",
            name="ck_budget_txn_type_direction",
        ),
        sa.CheckConstraint("amount > 0", name="ck_budget_txn_amount_positive"),
    )
    op.create_index(
        "ix_budget_transactions_profile_id",
        "budget_transactions",
        ["budget_profile_id"],
    )
    op.create_index(
        "ix_budget_transactions_period",
        "budget_transactions",
        ["budget_profile_id", "period_start", "period_end"],
    )
    op.create_index(
        "ix_budget_transactions_order_id", "budget_transactions", ["order_id"]
    )
    op.create_index(
        "ix_budget_transactions_reservation_id",
        "budget_transactions",
        ["reservation_id"],
    )
    op.create_index(
        "ix_budget_transactions_refund_event_id",
        "budget_transactions",
        ["refund_event_id"],
    )
    op.create_index(
        "ix_budget_transactions_direction", "budget_transactions", ["direction"]
    )

    # Partial unique indexes for budget_transactions
    op.create_index(
        "uq_budget_txn_order_spending",
        "budget_transactions",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text(
            "order_id IS NOT NULL AND transaction_type = 'spending'"
        ),
    )
    op.create_index(
        "uq_budget_txn_refund_event",
        "budget_transactions",
        ["refund_event_id"],
        unique=True,
        postgresql_where=sa.text("refund_event_id IS NOT NULL"),
    )
    op.create_index(
        "uq_budget_txn_reservation",
        "budget_transactions",
        ["reservation_id"],
        unique=True,
        postgresql_where=sa.text("reservation_id IS NOT NULL"),
    )


def downgrade() -> None:
    op.drop_table("budget_transactions")
    op.drop_table("budget_reservations")
    op.drop_table("budget_profiles")
