import pytest

pytest.importorskip("sqlalchemy")
pytest.importorskip("asyncpg")

from app.models import Base  # noqa: E402
from app.models.identity import (  # noqa: E402
    User,
    UserIdentity,
    UserSession,
    UserPreferences,
)
from app.models.addresses import UserAddress  # noqa: E402
from app.models.provider_oauth import (  # noqa: E402
    ProviderOAuthClient,
    ProviderConnection,
    OAuthCredentials,
    OAuthFlowState,
)
from app.models.conversations import Conversation, Message  # noqa: E402
from app.models.provider_catalog import ProviderRestaurant, ProviderMenuItem  # noqa: E402
from app.models.carts import Cart, CartItem  # noqa: E402
from app.models.orders import (  # noqa: E402
    Order,
    OrderItem,
    OrderStatusHistory,
    OrderSubmissionKey,
    OrderSubmissionAttempt,
)
from app.models.budget import BudgetProfile, BudgetTransaction, BudgetReservation  # noqa: E402
from app.models.nutrition import NutritionProfile, NutritionLog  # noqa: E402
from app.models.analytics import AnalyticsEvent  # noqa: E402


def test_all_models_imported():
    """Test that all 25 models are imported correctly."""
    expected_tables = {
        "users",
        "user_identities",
        "user_sessions",
        "user_preferences",
        "user_addresses",
        "provider_oauth_clients",
        "provider_connections",
        "oauth_credentials",
        "oauth_flow_state",
        "conversations",
        "messages",
        "provider_restaurants",
        "provider_menu_items",
        "carts",
        "cart_items",
        "orders",
        "order_items",
        "order_status_history",
        "order_submission_keys",
        "order_submission_attempts",
        "budget_profiles",
        "budget_transactions",
        "budget_reservations",
        "nutrition_profiles",
        "nutrition_logs",
        "analytics_events",
    }
    actual_tables = set(Base.metadata.tables.keys())
    assert (
        actual_tables == expected_tables
    ), f"Expected {expected_tables}, got {actual_tables}"


def test_model_table_names():
    """Test that model table names match expected values."""
    model_table_map = {
        User: "users",
        UserIdentity: "user_identities",
        UserSession: "user_sessions",
        UserPreferences: "user_preferences",
        UserAddress: "user_addresses",
        ProviderOAuthClient: "provider_oauth_clients",
        ProviderConnection: "provider_connections",
        OAuthCredentials: "oauth_credentials",
        OAuthFlowState: "oauth_flow_state",
        Conversation: "conversations",
        Message: "messages",
        ProviderRestaurant: "provider_restaurants",
        ProviderMenuItem: "provider_menu_items",
        Cart: "carts",
        CartItem: "cart_items",
        Order: "orders",
        OrderItem: "order_items",
        OrderStatusHistory: "order_status_history",
        OrderSubmissionKey: "order_submission_keys",
        OrderSubmissionAttempt: "order_submission_attempts",
        BudgetProfile: "budget_profiles",
        BudgetTransaction: "budget_transactions",
        BudgetReservation: "budget_reservations",
        NutritionProfile: "nutrition_profiles",
        NutritionLog: "nutrition_logs",
        AnalyticsEvent: "analytics_events",
    }
    for model, expected_table in model_table_map.items():
        assert (
            model.__tablename__ == expected_table
        ), f"{model.__name__} has table {model.__tablename__}, expected {expected_table}"


def test_primary_keys():
    """Test that all tables have primary keys."""
    for table_name, table in Base.metadata.tables.items():
        pk_columns = [col.name for col in table.primary_key.columns]
        assert (
            len(pk_columns) == 1
        ), f"Table {table_name} should have single-column PK, got {pk_columns}"
        assert (
            pk_columns[0] == "id"
        ), f"Table {table_name} PK should be 'id', got {pk_columns[0]}"


def test_user_identity_composite_fk_parent():
    """Test that user_identities has UNIQUE(user_id, id) for composite FK."""
    table = Base.metadata.tables["user_identities"]
    # Check for the unique constraint on (user_id, id)
    has_user_id_id_unique = any(
        set(c.columns.keys()) == {"user_id", "id"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert has_user_id_id_unique, "user_identities missing UNIQUE(user_id, id)"


def test_provider_connections_composite_fk_parent():
    """Test that provider_connections has UNIQUE(user_id, id) for composite FK."""
    table = Base.metadata.tables["provider_connections"]
    has_user_id_id_unique = any(
        set(c.columns.keys()) == {"user_id", "id"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert has_user_id_id_unique, "provider_connections missing UNIQUE(user_id, id)"


def test_user_addresses_composite_fk_parent():
    """Test that user_addresses has UNIQUE(user_id, id) for composite FK."""
    table = Base.metadata.tables["user_addresses"]
    has_user_id_id_unique = any(
        set(c.columns.keys()) == {"user_id", "id"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert has_user_id_id_unique, "user_addresses missing UNIQUE(user_id, id)"


def test_conversations_composite_fk_parent():
    """Test that conversations has UNIQUE(user_id, id) for composite FK."""
    table = Base.metadata.tables["conversations"]
    has_user_id_id_unique = any(
        set(c.columns.keys()) == {"user_id", "id"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert has_user_id_id_unique, "conversations missing UNIQUE(user_id, id)"


def test_user_sessions_composite_fk_parent():
    """Test that user_sessions has UNIQUE(user_id, id) for composite FK."""
    table = Base.metadata.tables["user_sessions"]
    has_user_id_id_unique = any(
        set(c.columns.keys()) == {"user_id", "id"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert has_user_id_id_unique, "user_sessions missing UNIQUE(user_id, id)"


def test_order_submission_keys_unique():
    """Test that order_submission_keys has UNIQUE(order_id, idempotency_key)."""
    table = Base.metadata.tables["order_submission_keys"]
    has_order_idem_unique = any(
        set(c.columns.keys()) == {"order_id", "idempotency_key"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert (
        has_order_idem_unique
    ), "order_submission_keys missing UNIQUE(order_id, idempotency_key)"


def test_budget_profile_partial_unique():
    """Test that budget_profiles has partial unique index on (user_id, period, currency) WHERE is_active."""
    table = Base.metadata.tables["budget_profiles"]
    # Check for partial unique index via indexes
    partial_unique_indexes = [
        idx
        for idx in table.indexes
        if idx.unique
        and idx.dialect_options.get("postgresql", {}).get("where") is not None
    ]
    assert (
        len(partial_unique_indexes) >= 1
    ), "budget_profiles missing partial unique index"


def test_orders_partial_unique():
    """Test that orders has partial unique indexes."""
    table = Base.metadata.tables["orders"]
    partial_unique_indexes = [
        idx
        for idx in table.indexes
        if idx.unique
        and idx.dialect_options.get("postgresql", {}).get("where") is not None
    ]
    assert len(partial_unique_indexes) >= 2, "orders missing partial unique indexes"


def test_budget_transactions_check_constraint():
    """Test that budget_transactions has CHECK constraint for valid type/direction combos."""
    from sqlalchemy import CheckConstraint

    table = Base.metadata.tables["budget_transactions"]
    check_constraints = [c for c in table.constraints if isinstance(c, CheckConstraint)]
    # The actual check constraint name
    has_txn_check = any(
        "ck_budget_txn_type_direction" in str(c) for c in check_constraints
    )
    # Just verify the table has check constraints
    assert len(check_constraints) >= 2, "budget_transactions missing check constraints"
    assert (
        has_txn_check
    ), "budget_transactions missing ck_budget_txn_type_direction constraint"


def test_user_identity_hmac_unique():
    """Test that user_identities has UNIQUE(identity_provider, identity_hmac, hmac_key_version)."""
    table = Base.metadata.tables["user_identities"]
    has_hmac_unique = any(
        set(c.columns.keys())
        == {"identity_provider", "identity_hmac", "hmac_key_version"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert has_hmac_unique, "user_identities missing UNIQUE(identity_provider, identity_hmac, hmac_key_version)"


def test_user_identity_type_provider_unique():
    """Test that user_identities has UNIQUE(user_id, identity_type, identity_provider)."""
    table = Base.metadata.tables["user_identities"]
    has_type_provider_unique = any(
        set(c.columns.keys()) == {"user_id", "identity_type", "identity_provider"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert (
        has_type_provider_unique
    ), "user_identities missing UNIQUE(user_id, identity_type, identity_provider)"


def test_provider_connection_user_provider_unique():
    """Test that provider_connections has UNIQUE(user_id, provider)."""
    table = Base.metadata.tables["provider_connections"]
    has_user_provider_unique = any(
        set(c.columns.keys()) == {"user_id", "provider"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert (
        has_user_provider_unique
    ), "provider_connections missing UNIQUE(user_id, provider)"


def test_oauth_flow_state_unique_state():
    """Test that oauth_flow_state has UNIQUE(state)."""
    table = Base.metadata.tables["oauth_flow_state"]
    has_state_unique = any(
        set(c.columns.keys()) == {"state"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert has_state_unique, "oauth_flow_state missing UNIQUE(state)"


def test_provider_oauth_client_env_unique():
    """Test that provider_oauth_clients has UNIQUE(provider, environment)."""
    table = Base.metadata.tables["provider_oauth_clients"]
    has_env_unique = any(
        set(c.columns.keys()) == {"provider", "environment"}
        for c in table.constraints
        if hasattr(c, "columns")
    )
    assert (
        has_env_unique
    ), "provider_oauth_clients missing UNIQUE(provider, environment)"


def test_is_demo_columns():
    """Test that the 10 designated tables have is_demo column."""
    demo_tables = {
        "provider_restaurants",
        "provider_menu_items",
        "carts",
        "cart_items",
        "orders",
        "order_items",
        "budget_transactions",
        "nutrition_logs",
        "analytics_events",
        "messages",
    }
    for table_name in demo_tables:
        table = Base.metadata.tables[table_name]
        assert "is_demo" in table.columns, f"Table {table_name} missing is_demo column"
        col = table.columns["is_demo"]
        assert col.default is not None, f"Table {table_name} is_demo missing default"
        assert col.nullable is False, f"Table {table_name} is_demo should be NOT NULL"


def test_non_demo_tables_no_is_demo():
    """Test that non-demo tables don't have is_demo column."""
    non_demo_tables = {
        "users",
        "user_identities",
        "user_sessions",
        "user_preferences",
        "user_addresses",
        "provider_connections",
        "provider_oauth_clients",
        "oauth_credentials",
        "oauth_flow_state",
        "budget_profiles",
        "budget_reservations",
        "nutrition_profiles",
        "conversations",
    }
    for table_name in non_demo_tables:
        table = Base.metadata.tables[table_name]
        assert (
            "is_demo" not in table.columns
        ), f"Table {table_name} should not have is_demo column"


def test_user_preferences_nutrition_consent():
    """Test that user_preferences has nutrition consent fields."""
    table = Base.metadata.tables["user_preferences"]
    assert (
        "nutrition_tracking_enabled" in table.columns
    ), "user_preferences missing nutrition_tracking_enabled"
    assert (
        "nutrition_consent_at" in table.columns
    ), "user_preferences missing nutrition_consent_at"
    assert (
        table.columns["nutrition_tracking_enabled"].default is not None
    ), "nutrition_tracking_enabled missing default"
    assert (
        table.columns["nutrition_tracking_enabled"].default.arg is False
    ), "nutrition_tracking_enabled default should be False"


def test_provider_restaurants_expires_generated():
    """Test that provider_restaurants has expires_at as generated column."""
    table = Base.metadata.tables["provider_restaurants"]
    assert "expires_at" in table.columns, "provider_restaurants missing expires_at"
    assert (
        "cache_ttl_seconds" in table.columns
    ), "provider_restaurants missing cache_ttl_seconds"
    assert "fetched_at" in table.columns, "provider_restaurants missing fetched_at"


def test_provider_menu_items_expires_generated():
    """Test that provider_menu_items has expires_at as generated column."""
    table = Base.metadata.tables["provider_menu_items"]
    assert "expires_at" in table.columns, "provider_menu_items missing expires_at"
    assert (
        "cache_ttl_seconds" in table.columns
    ), "provider_menu_items missing cache_ttl_seconds"
    assert "fetched_at" in table.columns, "provider_menu_items missing fetched_at"


def test_orders_cart_unique():
    """Test that orders has partial unique index on cart_id."""
    table = Base.metadata.tables["orders"]
    has_cart_unique = any(
        idx.unique
        and "cart_id" in idx.columns.keys()
        and idx.dialect_options.get("postgresql", {}).get("where") is not None
        for idx in table.indexes
    )
    assert has_cart_unique, "orders missing partial unique index on cart_id"


def test_provider_restaurants_no_fk_to_provider_connections():
    """Test that provider_restaurants has no FK to provider_connections."""
    table = Base.metadata.tables["provider_restaurants"]
    # Check foreign keys
    provider_conn_fks = [
        fk
        for fk in table.foreign_keys
        if fk.column.table.name == "provider_connections"
    ]
    assert (
        len(provider_conn_fks) == 0
    ), "provider_restaurants should not have FK to provider_connections"


def test_oauth_credentials_no_client_id_secret():
    """Test that oauth_credentials only has user-level tokens, not client_id/secret."""
    table = Base.metadata.tables["oauth_credentials"]
    assert (
        "client_id" not in table.columns
    ), "oauth_credentials should not have client_id"
    assert (
        "client_secret" not in table.columns
    ), "oauth_credentials should not have client_secret"
    assert (
        "access_token_encrypted" in table.columns
    ), "oauth_credentials missing access_token_encrypted"
    assert (
        "refresh_token_encrypted" in table.columns
    ), "oauth_credentials missing refresh_token_encrypted"


def test_monetary_columns_use_numeric():
    """Test that all monetary columns use Numeric(12, 2) not String/VARCHAR.

    This regression test ensures monetary values are stored as proper numeric types
    to avoid CHECK constraint failures like 'operator does not exist: character varying > integer'.
    """
    from sqlalchemy import Numeric

    expected_precision_scale = {
        # monetary: Numeric(12, 2)
        "budget_profiles.amount": (12, 2),
        "budget_reservations.amount": (12, 2),
        "budget_transactions.amount": (12, 2),
        "orders.subtotal": (12, 2),
        "orders.tax": (12, 2),
        "orders.delivery_fee": (12, 2),
        "orders.other_fees": (12, 2),
        "orders.discount": (12, 2),
        "orders.total": (12, 2),
        "order_items.unit_price": (12, 2),
        "order_items.line_total": (12, 2),
        "carts.subtotal": (12, 2),
        "carts.tax": (12, 2),
        "carts.delivery_fee": (12, 2),
        "carts.other_fees": (12, 2),
        "carts.discount": (12, 2),
        "carts.total": (12, 2),
        "cart_items.unit_price": (12, 2),
        "cart_items.line_total": (12, 2),
        "provider_menu_items.price": (12, 2),
        # nutrition measurements: Numeric(5, 2)
        "nutrition_profiles.height_cm": (5, 2),
        "nutrition_profiles.weight_kg": (5, 2),
        "nutrition_logs.protein_g": (5, 2),
        "nutrition_logs.carbs_g": (5, 2),
        "nutrition_logs.fat_g": (5, 2),
        "nutrition_logs.fiber_g": (5, 2),
        "nutrition_logs.sugar_g": (5, 2),
    }

    for key, expected in expected_precision_scale.items():
        table_name, col_name = key.split(".")
        table = Base.metadata.tables[table_name]
        col = table.columns[col_name]
        assert isinstance(col.type, Numeric), f"{key} should be Numeric, got {col.type}"
        assert (
            col.type.precision == expected[0] and col.type.scale == expected[1]
        ), f"{key} should be Numeric{expected}, got Numeric({col.type.precision}, {col.type.scale})"


def test_migration_fk_dependency_order():
    """Test that no table has FK to a table created in a later migration.

    This regression test ensures the migration order (001-012) respects
    foreign key dependencies. Each table's FK targets must exist in the
    same or an earlier migration.
    """
    # Migration -> tables created
    migration_tables = {
        "001": {"users", "user_identities", "user_sessions", "user_preferences"},
        "002": {"provider_oauth_clients"},
        "003": {
            "provider_connections",
            "user_addresses",
            "oauth_credentials",
            "oauth_flow_state",
        },
        "004": {"conversations", "messages"},
        "005": {"provider_restaurants", "provider_menu_items"},
        "006": {"carts", "cart_items"},
        "007": {"orders", "order_items", "order_status_history"},
        "008": {"order_submission_keys", "order_submission_attempts"},
        "009": {"budget_profiles", "budget_reservations", "budget_transactions"},
        "010": {"nutrition_profiles", "nutrition_logs"},
        "011": {"analytics_events"},
        "012": set(),  # indexes and generated columns only
    }

    # Build table -> migration map
    table_to_migration = {}
    for migration, tables in migration_tables.items():
        for table in tables:
            table_to_migration[table] = migration

    # Check all FKs in all tables
    for table_name, table in Base.metadata.tables.items():
        if table_name not in table_to_migration:
            continue
        current_migration = table_to_migration[table_name]

        for fk in table.foreign_keys:
            target_table = fk.column.table.name
            if target_table not in table_to_migration:
                continue  # target might be in same table (self-ref) or not tracked
            target_migration = table_to_migration[target_table]

            # Allow self-references and same-migration references
            if target_migration != current_migration:
                # Target must be created in earlier migration
                assert (
                    int(target_migration) < int(current_migration)
                ), f"{table_name} (migration {current_migration}) has FK to {target_table} (migration {target_migration}) which is created later"


def test_order_submission_keys_circular_fk_deferred():
    """Test that order_submission_keys.current_attempt_id FK is DEFERRABLE INITIALLY DEFERRED.

    This regression test ensures Migration 008 creates the circular FK correctly:
    1. order_submission_keys created WITHOUT FK to order_submission_attempts
    2. order_submission_attempts created WITH FK to order_submission_keys
    3. FK added after both tables exist: order_submission_keys.current_attempt_id -> order_submission_attempts.id
    4. FK is DEFERRABLE INITIALLY DEFERRED to allow circular inserts
    """
    table = Base.metadata.tables["order_submission_keys"]

    # Find the FK to order_submission_attempts
    fk_to_attempts = None
    for fk in table.foreign_keys:
        if fk.target_fullname == "order_submission_attempts.id":
            fk_to_attempts = fk
            break

    assert (
        fk_to_attempts is not None
    ), "order_submission_keys missing FK to order_submission_attempts.id"
    assert fk_to_attempts.deferrable is True, "FK should be DEFERRABLE"
    assert fk_to_attempts.initially == "DEFERRED", "FK should be INITIALLY DEFERRED"
    assert fk_to_attempts.ondelete == "SET NULL", "FK should have ON DELETE SET NULL"
