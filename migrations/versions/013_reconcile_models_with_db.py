"""013_reconcile_models_with_db

Revision ID: 013
Revises: 012
Create Date: 2026-12-03 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "013"
down_revision = "012"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Drop trigger-based TTL from migration 012; models use plain NOT NULL columns
    op.execute(
        "DROP TRIGGER IF EXISTS trigger_update_provider_restaurants_expires_at ON provider_restaurants;"
    )
    op.execute("DROP FUNCTION IF EXISTS update_provider_restaurants_expires_at();")
    op.execute(
        "DROP TRIGGER IF EXISTS trigger_update_provider_menu_items_expires_at ON provider_menu_items;"
    )
    op.execute("DROP FUNCTION IF EXISTS update_provider_menu_items_expires_at();")

    # Drop is_demo columns (no mock/demo data in this project)
    # carts/cart_items/order_items never had is_demo in migrations 001-012
    op.drop_column("analytics_events", "is_demo")
    op.drop_column("budget_transactions", "is_demo")
    op.drop_column("messages", "is_demo")
    op.drop_column("nutrition_logs", "is_demo")
    op.drop_column("orders", "is_demo")
    op.drop_column("provider_menu_items", "is_demo")
    op.drop_column("provider_restaurants", "is_demo")

    # Add updated_at to 9 tables missing it
    op.add_column(
        "analytics_events",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "budget_transactions",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "messages",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "nutrition_logs",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "oauth_flow_state",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "order_items",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "order_status_history",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "order_submission_attempts",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )
    op.add_column(
        "user_sessions",
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
    )

    # Add is_active to provider_restaurants (migration 005 omitted it)
    op.add_column(
        "provider_restaurants",
        sa.Column(
            "is_active",
            sa.Boolean(),
            server_default=sa.text("false"),
            nullable=False,
        ),
    )

    # Fix nullability on expires_at (triggers enforced it; models declare NOT NULL)
    op.alter_column(
        "provider_menu_items",
        "expires_at",
        existing_type=postgresql.TIMESTAMP(timezone=True),
        nullable=False,
    )
    op.alter_column(
        "provider_restaurants",
        "expires_at",
        existing_type=postgresql.TIMESTAMP(timezone=True),
        nullable=False,
    )

    # Add 10 missing foreign keys declared by models
    op.create_foreign_key(
        "fk_analytics_events_conversation_id",
        "analytics_events",
        "conversations",
        ["conversation_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_analytics_events_identity_id",
        "analytics_events",
        "user_identities",
        ["identity_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_analytics_events_session_id",
        "analytics_events",
        "user_sessions",
        ["session_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_carts_address_id",
        "carts",
        "user_addresses",
        ["address_id"],
        ["id"],
        ondelete="RESTRICT",
    )
    op.create_foreign_key(
        "fk_carts_provider_connection_id",
        "carts",
        "provider_connections",
        ["provider_connection_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_conversations_provider_connection_id",
        "conversations",
        "provider_connections",
        ["provider_connection_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_conversations_identity_id",
        "conversations",
        "user_identities",
        ["identity_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_orders_provider_connection_id",
        "orders",
        "provider_connections",
        ["provider_connection_id"],
        ["id"],
        ondelete="CASCADE",
    )
    op.create_foreign_key(
        "fk_orders_address_id",
        "orders",
        "user_addresses",
        ["address_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_user_sessions_identity_id",
        "user_sessions",
        "user_identities",
        ["identity_id"],
        ["id"],
        ondelete="CASCADE",
    )

    # Drop old index names superseded by migration 012
    op.drop_index("ix_budget_reservations_period", table_name="budget_reservations")
    op.drop_index("ix_budget_transactions_period", table_name="budget_transactions")
    op.drop_index(
        "uq_budget_txn_order_spending",
        table_name="budget_transactions",
        postgresql_where=sa.text(
            "order_id IS NOT NULL AND transaction_type = 'spending'"
        ),
    )
    op.drop_index(
        "uq_budget_txn_refund_event",
        table_name="budget_transactions",
        postgresql_where=sa.text("refund_event_id IS NOT NULL"),
    )
    op.drop_index(
        "uq_budget_txn_reservation",
        table_name="budget_transactions",
        postgresql_where=sa.text("reservation_id IS NOT NULL"),
    )

    # budget_profiles: replace 012's ix_budget_user_period_active with model's unique partial index
    op.drop_index(
        "ix_budget_user_period_active",
        table_name="budget_profiles",
        postgresql_where=sa.text("is_active = true"),
    )
    op.create_index(
        "uq_budget_profile_user_period_currency",
        "budget_profiles",
        ["user_id", "period", "currency"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )

    # Recreate indexes without DESC to match model declarations
    # (migration 012 created them with DESC; models declare without)
    op.drop_index("ix_analytics_user_type_time", table_name="analytics_events")
    op.create_index(
        "ix_analytics_user_type_time",
        "analytics_events",
        ["user_id", "event_type", "created_at"],
    )
    op.drop_index("ix_nutrition_logs_user_logged", table_name="nutrition_logs")
    op.create_index(
        "ix_nutrition_logs_user_logged",
        "nutrition_logs",
        ["user_id", "logged_at"],
    )
    op.drop_index("ix_orders_user_created", table_name="orders")
    op.create_index(
        "ix_orders_user_created",
        "orders",
        ["user_id", "created_at"],
    )
    op.drop_index("ix_orders_user_placed", table_name="orders")
    op.create_index(
        "ix_orders_user_placed",
        "orders",
        ["user_id", "placed_at"],
    )

    # Drop old index names from migration 005 superseded by migration 012
    op.drop_index(
        "ix_provider_restaurants_expires_at", table_name="provider_restaurants"
    )
    op.drop_index(
        "ix_provider_restaurants_fetched_at", table_name="provider_restaurants"
    )
    op.drop_index("ix_provider_menu_items_expires_at", table_name="provider_menu_items")
    op.drop_index("ix_provider_menu_items_fetched_at", table_name="provider_menu_items")

    # Drop ix_budget_profiles_active_period (replaced by uq_budget_profile_user_period_currency)
    op.drop_index(
        "ix_budget_profiles_active_period",
        table_name="budget_profiles",
        postgresql_where=sa.text("is_active = true"),
    )


def downgrade() -> None:
    # Reverse budget_profiles index
    op.drop_index(
        "uq_budget_profile_user_period_currency",
        table_name="budget_profiles",
        postgresql_where=sa.text("is_active = true"),
    )
    op.create_index(
        "ix_budget_user_period_active",
        "budget_profiles",
        ["user_id", "period", "currency"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )
    op.create_index(
        "ix_budget_profiles_active_period",
        "budget_profiles",
        ["user_id", "period", "currency"],
        unique=True,
        postgresql_where=sa.text("is_active = true"),
    )
    # Restore indexes with DESC (migration 012 original state)
    op.drop_index("ix_analytics_user_type_time", table_name="analytics_events")
    op.create_index(
        "ix_analytics_user_type_time",
        "analytics_events",
        ["user_id", "event_type", "created_at"],
        postgresql_using="btree",
        postgresql_ops={"created_at": "DESC"},
    )
    op.drop_index("ix_nutrition_logs_user_logged", table_name="nutrition_logs")
    op.create_index(
        "ix_nutrition_logs_user_logged",
        "nutrition_logs",
        ["user_id", "logged_at"],
        postgresql_using="btree",
        postgresql_ops={"logged_at": "DESC"},
    )
    op.drop_index("ix_orders_user_created", table_name="orders")
    op.create_index(
        "ix_orders_user_created",
        "orders",
        ["user_id", "created_at"],
        postgresql_using="btree",
        postgresql_ops={"created_at": "DESC"},
    )
    op.drop_index("ix_orders_user_placed", table_name="orders")
    op.create_index(
        "ix_orders_user_placed",
        "orders",
        ["user_id", "placed_at"],
        postgresql_using="btree",
        postgresql_ops={"placed_at": "DESC"},
    )
    op.create_index(
        "ix_provider_restaurants_expires_at",
        "provider_restaurants",
        ["expires_at"],
    )
    op.create_index(
        "ix_provider_restaurants_fetched_at",
        "provider_restaurants",
        ["fetched_at"],
    )
    op.create_index(
        "ix_provider_menu_items_expires_at",
        "provider_menu_items",
        ["expires_at"],
    )
    op.create_index(
        "ix_provider_menu_items_fetched_at",
        "provider_menu_items",
        ["fetched_at"],
    )

    # Restore old index names
    op.create_index(
        "uq_budget_txn_reservation",
        "budget_transactions",
        ["reservation_id"],
        unique=True,
        postgresql_where=sa.text("reservation_id IS NOT NULL"),
    )
    op.create_index(
        "uq_budget_txn_refund_event",
        "budget_transactions",
        ["refund_event_id"],
        unique=True,
        postgresql_where=sa.text("refund_event_id IS NOT NULL"),
    )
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
        "ix_budget_transactions_period",
        "budget_transactions",
        ["budget_profile_id", "period_start", "period_end"],
    )
    op.create_index(
        "ix_budget_reservations_period",
        "budget_reservations",
        ["budget_profile_id", "period_start", "period_end"],
    )

    # Drop foreign keys
    op.drop_constraint(
        "fk_user_sessions_identity_id", "user_sessions", type_="foreignkey"
    )
    op.drop_constraint("fk_orders_address_id", "orders", type_="foreignkey")
    op.drop_constraint("fk_orders_provider_connection_id", "orders", type_="foreignkey")
    op.drop_constraint(
        "fk_conversations_identity_id", "conversations", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_conversations_provider_connection_id",
        "conversations",
        type_="foreignkey",
    )
    op.drop_constraint("fk_carts_provider_connection_id", "carts", type_="foreignkey")
    op.drop_constraint("fk_carts_address_id", "carts", type_="foreignkey")
    op.drop_constraint(
        "fk_analytics_events_session_id", "analytics_events", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_analytics_events_identity_id", "analytics_events", type_="foreignkey"
    )
    op.drop_constraint(
        "fk_analytics_events_conversation_id", "analytics_events", type_="foreignkey"
    )

    # Drop is_active and revert expires_at nullability
    op.drop_column("provider_restaurants", "is_active")
    op.alter_column(
        "provider_restaurants",
        "expires_at",
        existing_type=postgresql.TIMESTAMP(timezone=True),
        nullable=True,
    )
    op.alter_column(
        "provider_menu_items",
        "expires_at",
        existing_type=postgresql.TIMESTAMP(timezone=True),
        nullable=True,
    )

    # Drop updated_at columns
    op.drop_column("user_sessions", "updated_at")
    op.drop_column("order_submission_attempts", "updated_at")
    op.drop_column("order_status_history", "updated_at")
    op.drop_column("order_items", "updated_at")
    op.drop_column("oauth_flow_state", "updated_at")
    op.drop_column("nutrition_logs", "updated_at")
    op.drop_column("messages", "updated_at")
    op.drop_column("budget_transactions", "updated_at")
    op.drop_column("analytics_events", "updated_at")

    # Restore is_demo columns
    op.add_column(
        "provider_restaurants",
        sa.Column(
            "is_demo", sa.BOOLEAN(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column(
        "provider_menu_items",
        sa.Column(
            "is_demo", sa.BOOLEAN(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column(
        "orders",
        sa.Column(
            "is_demo", sa.BOOLEAN(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column(
        "nutrition_logs",
        sa.Column(
            "is_demo", sa.BOOLEAN(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column(
        "messages",
        sa.Column(
            "is_demo", sa.BOOLEAN(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column(
        "budget_transactions",
        sa.Column(
            "is_demo", sa.BOOLEAN(), server_default=sa.text("false"), nullable=False
        ),
    )
    op.add_column(
        "analytics_events",
        sa.Column(
            "is_demo", sa.BOOLEAN(), server_default=sa.text("false"), nullable=False
        ),
    )

    # Recreate trigger-based TTL
    op.execute("""
        CREATE OR REPLACE FUNCTION update_provider_menu_items_expires_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.expires_at := NEW.fetched_at + (NEW.cache_ttl_seconds || ' seconds')::interval;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql IMMUTABLE;
    """)
    op.execute("""
        CREATE TRIGGER trigger_update_provider_menu_items_expires_at
        BEFORE INSERT OR UPDATE ON provider_menu_items
        FOR EACH ROW
        EXECUTE FUNCTION update_provider_menu_items_expires_at();
    """)
    op.execute("""
        CREATE OR REPLACE FUNCTION update_provider_restaurants_expires_at()
        RETURNS TRIGGER AS $$
        BEGIN
            NEW.expires_at := NEW.fetched_at + (NEW.cache_ttl_seconds || ' seconds')::interval;
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql IMMUTABLE;
    """)
    op.execute("""
        CREATE TRIGGER trigger_update_provider_restaurants_expires_at
        BEFORE INSERT OR UPDATE ON provider_restaurants
        FOR EACH ROW
        EXECUTE FUNCTION update_provider_restaurants_expires_at();
    """)
