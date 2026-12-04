"""007_orders

Revision ID: 007
Revises: 006
Create Date: 2026-12-03 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "007"
down_revision = "006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # orders
    op.create_table(
        "orders",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "provider_connection_id", postgresql.UUID(as_uuid=True), nullable=False
        ),
        sa.Column("provider_order_id", sa.String(255), nullable=True),
        sa.Column(
            "provider_restaurant_id", postgresql.UUID(as_uuid=True), nullable=False
        ),
        sa.Column("address_snapshot", postgresql.JSONB(), nullable=False),
        sa.Column("address_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("cart_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column(
            "fulfillment_status",
            sa.String(30),
            server_default="pending",
            nullable=False,
        ),
        sa.Column(
            "payment_status", sa.String(20), server_default="not_paid", nullable=False
        ),
        sa.Column("payment_method", sa.String(50), nullable=True),
        sa.Column("payment_reference", sa.String(255), nullable=True),
        sa.Column("subtotal", sa.Numeric(12, 2), nullable=False),
        sa.Column("tax", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column(
            "delivery_fee", sa.Numeric(12, 2), server_default="0", nullable=False
        ),
        sa.Column("other_fees", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("discount", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("total", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column("estimated_delivery_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("actual_delivery_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancelled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("cancellation_reason", sa.Text(), nullable=True),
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("placed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], ondelete="CASCADE", name="fk_orders_user_id"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "provider_connection_id"],
            ["provider_connections.user_id", "provider_connections.id"],
            name="fk_order_provider_conn",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "address_id"],
            ["user_addresses.user_id", "user_addresses.id"],
            name="fk_order_address",
        ),
        sa.ForeignKeyConstraint(
            ["cart_id"], ["carts.id"], ondelete="SET NULL", name="fk_orders_cart_id"
        ),
        sa.ForeignKeyConstraint(
            ["provider_restaurant_id"],
            ["provider_restaurants.id"],
            ondelete="RESTRICT",
            name="fk_orders_provider_restaurant_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_orders"),
    )
    op.create_index("ix_orders_user_id", "orders", ["user_id"])
    op.create_index("ix_orders_provider_conn", "orders", ["provider_connection_id"])
    op.create_index("ix_orders_fulfillment_status", "orders", ["fulfillment_status"])
    op.create_index("ix_orders_payment_status", "orders", ["payment_status"])
    op.create_index("ix_orders_created_at", "orders", ["created_at"])
    op.create_index("ix_orders_placed_at", "orders", ["placed_at"])
    op.create_index("ix_orders_paid_at", "orders", ["paid_at"])
    op.create_index(
        "ix_orders_provider_order",
        "orders",
        ["provider_connection_id", "provider_order_id"],
        unique=True,
        postgresql_where=sa.text("provider_order_id IS NOT NULL"),
    )
    op.create_index(
        "ix_orders_cart_unique",
        "orders",
        ["cart_id"],
        unique=True,
        postgresql_where=sa.text("cart_id IS NOT NULL"),
    )

    # order_items
    op.create_table(
        "order_items",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column(
            "provider_menu_item_id", postgresql.UUID(as_uuid=True), nullable=True
        ),
        sa.Column("provider_item_id", sa.String(255), nullable=False),
        sa.Column(
            "provider_variant_ids",
            postgresql.JSONB(),
            server_default="[]",
            nullable=False,
        ),
        sa.Column(
            "provider_addon_ids",
            postgresql.JSONB(),
            server_default="[]",
            nullable=False,
        ),
        sa.Column("quantity", sa.Integer(), server_default="1", nullable=False),
        sa.Column("unit_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("line_total", sa.Numeric(12, 2), nullable=False),
        sa.Column("item_name_snapshot", sa.String(255), nullable=False),
        sa.Column("currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column(
            "extra_data", postgresql.JSONB(), server_default="{}", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            ondelete="CASCADE",
            name="fk_order_items_order_id",
        ),
        sa.ForeignKeyConstraint(
            ["provider_menu_item_id"],
            ["provider_menu_items.id"],
            ondelete="SET NULL",
            name="fk_order_items_provider_menu_item_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_order_items"),
        sa.CheckConstraint("quantity > 0", name="ck_order_item_quantity_positive"),
    )
    op.create_index("ix_order_items_order_id", "order_items", ["order_id"])
    op.create_index(
        "ix_order_items_provider_menu_item", "order_items", ["provider_menu_item_id"]
    )

    # order_status_history
    op.create_table(
        "order_status_history",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("fulfillment_status", sa.String(30), nullable=True),
        sa.Column("payment_status", sa.String(20), nullable=True),
        sa.Column("previous_fulfillment_status", sa.String(30), nullable=True),
        sa.Column("previous_payment_status", sa.String(20), nullable=True),
        sa.Column("source", sa.String(20), server_default="provider", nullable=False),
        sa.Column(
            "extra_data", postgresql.JSONB(), server_default="{}", nullable=False
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            ondelete="CASCADE",
            name="fk_order_status_history_order_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_order_status_history"),
    )
    op.create_index(
        "ix_order_status_history_order_id", "order_status_history", ["order_id"]
    )
    op.create_index(
        "ix_order_status_history_created_at", "order_status_history", ["created_at"]
    )


def downgrade() -> None:
    op.drop_table("order_status_history")
    op.drop_table("order_items")
    op.drop_table("orders")
