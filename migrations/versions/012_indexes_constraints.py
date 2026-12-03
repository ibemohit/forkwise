"""012_indexes_constraints

Revision ID: 012
Revises: 011
Create Date: 2026-12-03 00:00:00.000000

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "012"
down_revision = "011"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Performance indexes
    op.create_index(
        "ix_user_sessions_user_id_expires", "user_sessions", ["user_id", "expires_at"]
    )
    op.create_index(
        "ix_provider_conn_user_provider",
        "provider_connections",
        ["user_id", "provider"],
    )
    op.create_index(
        "ix_provider_rest_provider_fetched",
        "provider_restaurants",
        ["provider", "fetched_at"],
    )
    op.create_index("ix_provider_rest_expires", "provider_restaurants", ["expires_at"])
    op.create_index(
        "ix_provider_menu_rest_fetched",
        "provider_menu_items",
        ["provider_restaurant_id", "fetched_at"],
    )
    op.create_index("ix_provider_menu_expires", "provider_menu_items", ["expires_at"])
    op.create_index("ix_carts_user_status", "carts", ["user_id", "status"])
    op.create_index(
        "ix_orders_user_created",
        "orders",
        ["user_id", "created_at"],
        postgresql_using="btree",
        postgresql_ops={"created_at": "DESC"},
    )
    op.create_index(
        "ix_orders_user_placed",
        "orders",
        ["user_id", "placed_at"],
        postgresql_using="btree",
        postgresql_ops={"placed_at": "DESC"},
    )
    op.create_index(
        "ix_budget_user_period_active",
        "budget_profiles",
        ["user_id", "period", "currency"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )
    op.create_index(
        "ix_budget_txn_profile_period",
        "budget_transactions",
        ["budget_profile_id", "period_start", "period_end"],
    )
    op.create_index(
        "ix_budget_txn_order_spending",
        "budget_transactions",
        ["order_id"],
        unique=True,
        postgresql_where=sa.text("transaction_type = 'spending'"),
    )
    op.create_index(
        "ix_budget_txn_refund_event",
        "budget_transactions",
        ["refund_event_id"],
        unique=True,
        postgresql_where=sa.text("refund_event_id IS NOT NULL"),
    )
    op.create_index(
        "ix_budget_txn_res_consumption",
        "budget_transactions",
        ["reservation_id"],
        unique=True,
        postgresql_where=sa.text("reservation_id IS NOT NULL"),
    )
    op.create_index(
        "ix_budget_res_profile_status",
        "budget_reservations",
        ["budget_profile_id", "status"],
    )
    op.create_index(
        "ix_budget_res_period",
        "budget_reservations",
        ["budget_profile_id", "period_start", "period_end"],
    )
    op.create_index(
        "ix_nutrition_logs_user_logged",
        "nutrition_logs",
        ["user_id", "logged_at"],
        postgresql_using="btree",
        postgresql_ops={"logged_at": "DESC"},
    )
    op.create_index(
        "ix_analytics_user_type_time",
        "analytics_events",
        ["user_id", "event_type", "created_at"],
        postgresql_using="btree",
        postgresql_ops={"created_at": "DESC"},
    )

    # Trigger-based TTL for provider catalog (PostgreSQL compatible)
    # Generated columns don't support mutable expressions referencing other columns
    # Use triggers instead to compute expires_at = fetched_at + cache_ttl_seconds * interval '1 second'

    # Trigger function for provider_restaurants
    op.execute("""
        CREATE OR REPLACE FUNCTION update_provider_restaurants_expires_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.expires_at := NEW.fetched_at + (NEW.cache_ttl_seconds || ' seconds')::interval;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql IMMUTABLE;
    """)

    op.execute(
        "DROP TRIGGER IF EXISTS trigger_update_provider_restaurants_expires_at ON provider_restaurants;"
    )
    op.execute("""
        CREATE TRIGGER trigger_update_provider_restaurants_expires_at
        BEFORE INSERT OR UPDATE ON provider_restaurants
        FOR EACH ROW
        EXECUTE FUNCTION update_provider_restaurants_expires_at();
    """)

    # Trigger function for provider_menu_items
    op.execute("""
        CREATE OR REPLACE FUNCTION update_provider_menu_items_expires_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.expires_at := NEW.fetched_at + (NEW.cache_ttl_seconds || ' seconds')::interval;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql IMMUTABLE;
    """)

    op.execute(
        "DROP TRIGGER IF EXISTS trigger_update_provider_menu_items_expires_at ON provider_menu_items;"
    )
    op.execute("""
        CREATE TRIGGER trigger_update_provider_menu_items_expires_at
        BEFORE INSERT OR UPDATE ON provider_menu_items
        FOR EACH ROW
        EXECUTE FUNCTION update_provider_menu_items_expires_at();
    """)


def downgrade() -> None:
    # Drop triggers and functions
    op.execute(
        "DROP TRIGGER IF EXISTS trigger_update_provider_restaurants_expires_at ON provider_restaurants;"
    )
    op.execute("DROP FUNCTION IF EXISTS update_provider_restaurants_expires_at();")
    op.execute(
        "DROP TRIGGER IF EXISTS trigger_update_provider_menu_items_expires_at ON provider_menu_items;"
    )
    op.execute("DROP FUNCTION IF EXISTS update_provider_menu_items_expires_at();")

    # Drop performance indexes
    op.drop_index("ix_user_sessions_user_id_expires", "user_sessions")
    op.drop_index("ix_provider_conn_user_provider", "provider_connections")
    op.drop_index("ix_provider_rest_provider_fetched", "provider_restaurants")
    op.drop_index("ix_provider_rest_expires", "provider_restaurants")
    op.drop_index("ix_provider_menu_rest_fetched", "provider_menu_items")
    op.drop_index("ix_provider_menu_expires", "provider_menu_items")
    op.drop_index("ix_carts_user_status", "carts")
    op.drop_index("ix_orders_user_created", "orders")
    op.drop_index("ix_orders_user_placed", "orders")
    op.drop_index("ix_budget_user_period_active", "budget_profiles")
    op.drop_index("ix_budget_txn_profile_period", "budget_transactions")
    op.drop_index("ix_budget_txn_order_spending", "budget_transactions")
    op.drop_index("ix_budget_txn_refund_event", "budget_transactions")
    op.drop_index("ix_budget_txn_res_consumption", "budget_transactions")
    op.drop_index("ix_budget_res_profile_status", "budget_reservations")
    op.drop_index("ix_budget_res_period", "budget_reservations")
    op.drop_index("ix_nutrition_logs_user_logged", "nutrition_logs")
    op.drop_index("ix_analytics_user_type_time", "analytics_events")
