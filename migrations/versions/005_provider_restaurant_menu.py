"""005_provider_restaurant_menu

Revision ID: 005
Revises: 004
Create Date: 2026-12-03 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "005"
down_revision = "004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # provider_restaurants
    op.create_table(
        "provider_restaurants",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("provider", sa.String(50), nullable=False),
        sa.Column("provider_restaurant_id", sa.String(255), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("area", sa.String(255), nullable=True),
        sa.Column("city", sa.String(100), nullable=True),
        sa.Column(
            "cuisine_types", postgresql.JSONB(), server_default="[]", nullable=False
        ),
        sa.Column("status", sa.String(20), nullable=True),
        sa.Column("rating", sa.String(10), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("latitude", sa.String(20), nullable=True),
        sa.Column("longitude", sa.String(20), nullable=True),
        sa.Column(
            "extra_data", postgresql.JSONB(), server_default="{}", nullable=False
        ),
        sa.Column(
            "cache_ttl_seconds", sa.Integer(), server_default="86400", nullable=False
        ),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.PrimaryKeyConstraint("id", name="pk_provider_restaurants"),
        sa.UniqueConstraint(
            "provider", "provider_restaurant_id", name="uq_provider_restaurant"
        ),
    )
    op.create_index(
        "ix_provider_restaurants_provider", "provider_restaurants", ["provider"]
    )
    op.create_index(
        "ix_provider_restaurants_expires_at", "provider_restaurants", ["expires_at"]
    )
    op.create_index("ix_provider_restaurants_area", "provider_restaurants", ["area"])
    op.create_index(
        "ix_provider_restaurants_fetched_at", "provider_restaurants", ["fetched_at"]
    )

    # provider_menu_items
    op.create_table(
        "provider_menu_items",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column(
            "provider_restaurant_id", postgresql.UUID(as_uuid=True), nullable=False
        ),
        sa.Column("provider_item_id", sa.String(255), nullable=False),
        sa.Column("name", sa.String(255), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("category", sa.String(100), nullable=True),
        sa.Column("price", sa.Numeric(12, 2), nullable=False),
        sa.Column("currency", sa.String(3), server_default="INR", nullable=False),
        sa.Column(
            "is_vegetarian", sa.Boolean(), server_default="false", nullable=False
        ),
        sa.Column("is_vegan", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("allergens", postgresql.JSONB(), server_default="[]", nullable=False),
        sa.Column("variants", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column("addons", postgresql.JSONB(), server_default="{}", nullable=False),
        sa.Column(
            "availability", sa.String(20), server_default="available", nullable=False
        ),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("nutrition_info", postgresql.JSONB(), nullable=True),
        sa.Column(
            "extra_data", postgresql.JSONB(), server_default="{}", nullable=False
        ),
        sa.Column(
            "cache_ttl_seconds", sa.Integer(), server_default="86400", nullable=False
        ),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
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
        sa.ForeignKeyConstraint(
            ["provider_restaurant_id"],
            ["provider_restaurants.id"],
            ondelete="CASCADE",
            name="fk_provider_menu_items_restaurant_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_provider_menu_items"),
        sa.UniqueConstraint(
            "provider_restaurant_id", "provider_item_id", name="uq_provider_menu_item"
        ),
    )
    op.create_index(
        "ix_provider_menu_items_restaurant_id",
        "provider_menu_items",
        ["provider_restaurant_id"],
    )
    op.create_index(
        "ix_provider_menu_items_category", "provider_menu_items", ["category"]
    )
    op.create_index(
        "ix_provider_menu_items_expires_at", "provider_menu_items", ["expires_at"]
    )
    op.create_index(
        "ix_provider_menu_items_fetched_at", "provider_menu_items", ["fetched_at"]
    )


def downgrade() -> None:
    op.drop_table("provider_menu_items")
    op.drop_table("provider_restaurants")
