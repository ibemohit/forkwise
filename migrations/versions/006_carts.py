"""006_carts

Revision ID: 006
Revises: 005
Create Date: 2026-12-03 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "006"
down_revision = "005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # carts
    op.create_table(
        "carts",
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
        sa.Column(
            "provider_restaurant_id", postgresql.UUID(as_uuid=True), nullable=False
        ),
        sa.Column("address_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("provider_cart_id", sa.String(255), nullable=True),
        sa.Column("provider_address_id", sa.String(255), nullable=True),
        sa.Column("status", sa.String(20), server_default="active", nullable=False),
        sa.Column("subtotal", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("tax", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column(
            "delivery_fee", sa.Numeric(12, 2), server_default="0", nullable=False
        ),
        sa.Column("other_fees", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("discount", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("total", sa.Numeric(12, 2), server_default="0", nullable=False),
        sa.Column("currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column(
            "extra_data", postgresql.JSONB(), server_default="{}", nullable=False
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("converted_at", sa.DateTime(timezone=True), nullable=True),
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
            ["user_id"], ["users.id"], ondelete="CASCADE", name="fk_carts_user_id"
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "provider_connection_id"],
            ["provider_connections.user_id", "provider_connections.id"],
            name="fk_cart_provider_conn",
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "address_id"],
            ["user_addresses.user_id", "user_addresses.id"],
            name="fk_cart_address",
        ),
        sa.ForeignKeyConstraint(
            ["provider_restaurant_id"],
            ["provider_restaurants.id"],
            ondelete="RESTRICT",
            name="fk_carts_provider_restaurant_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_carts"),
        sa.UniqueConstraint(
            "user_id", "provider_connection_id", name="uq_cart_user_provider"
        ),
    )
    op.create_index("ix_carts_user_id", "carts", ["user_id"])
    op.create_index("ix_carts_provider_conn", "carts", ["provider_connection_id"])
    op.create_index("ix_carts_provider_restaurant", "carts", ["provider_restaurant_id"])
    op.create_index("ix_carts_status", "carts", ["status"])
    op.create_index("ix_carts_expires_at", "carts", ["expires_at"])

    # cart_items
    op.create_table(
        "cart_items",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("cart_id", postgresql.UUID(as_uuid=True), nullable=False),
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
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.ForeignKeyConstraint(
            ["cart_id"], ["carts.id"], ondelete="CASCADE", name="fk_cart_items_cart_id"
        ),
        sa.ForeignKeyConstraint(
            ["provider_menu_item_id"],
            ["provider_menu_items.id"],
            ondelete="SET NULL",
            name="fk_cart_items_provider_menu_item_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_cart_items"),
        sa.CheckConstraint("quantity > 0", name="ck_cart_item_quantity_positive"),
    )
    op.create_index("ix_cart_items_cart_id", "cart_items", ["cart_id"])
    op.create_index(
        "ix_cart_items_provider_menu_item", "cart_items", ["provider_menu_item_id"]
    )


def downgrade() -> None:
    op.drop_table("cart_items")
    op.drop_table("carts")
