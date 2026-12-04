"""010_nutrition

Revision ID: 010
Revises: 009
Create Date: 2026-12-03 00:00:00.000000

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision = "010"
down_revision = "009"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # nutrition_profiles
    op.create_table(
        "nutrition_profiles",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("age", sa.Integer(), nullable=True),
        sa.Column("sex", sa.String(20), nullable=True),
        sa.Column("height_cm", sa.Numeric(5, 2), nullable=True),
        sa.Column("weight_kg", sa.Numeric(5, 2), nullable=True),
        sa.Column("activity_level", sa.String(30), nullable=True),
        sa.Column("goal", sa.String(30), nullable=True),
        sa.Column("target_calories", sa.Integer(), nullable=True),
        sa.Column("target_protein_g", sa.Integer(), nullable=True),
        sa.Column("target_carbs_g", sa.Integer(), nullable=True),
        sa.Column("target_fat_g", sa.Integer(), nullable=True),
        sa.Column("target_fiber_g", sa.Integer(), nullable=True),
        sa.Column("target_sodium_mg", sa.Integer(), nullable=True),
        sa.Column("target_sugar_g", sa.Integer(), nullable=True),
        sa.Column("home_food_pct", sa.Integer(), server_default="50", nullable=False),
        sa.Column("is_confirmed", sa.Boolean(), server_default="false", nullable=False),
        sa.Column("calculated_at", sa.DateTime(timezone=True), nullable=True),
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
            name="fk_nutrition_profiles_user_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_nutrition_profiles"),
        sa.UniqueConstraint("user_id", name="uq_nutrition_profiles_user_id"),
        sa.CheckConstraint("age BETWEEN 1 AND 120", name="ck_nutrition_age"),
        sa.CheckConstraint(
            "home_food_pct BETWEEN 0 AND 100", name="ck_nutrition_home_food_pct"
        ),
        sa.CheckConstraint("height_cm > 0", name="ck_nutrition_height_positive"),
        sa.CheckConstraint("weight_kg > 0", name="ck_nutrition_weight_positive"),
    )

    # nutrition_logs
    op.create_table(
        "nutrition_logs",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            server_default=sa.text("gen_random_uuid()"),
            nullable=False,
        ),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), nullable=False),
        sa.Column("order_id", postgresql.UUID(as_uuid=True), nullable=True),
        sa.Column("logged_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("source", sa.String(20), nullable=False),
        sa.Column("estimate_source", sa.String(50), nullable=True),
        sa.Column("estimate_confidence", sa.String(20), nullable=True),
        sa.Column("calories", sa.Integer(), nullable=True),
        sa.Column("protein_g", sa.Numeric(5, 2), nullable=True),
        sa.Column("carbs_g", sa.Numeric(5, 2), nullable=True),
        sa.Column("fat_g", sa.Numeric(5, 2), nullable=True),
        sa.Column("fiber_g", sa.Numeric(5, 2), nullable=True),
        sa.Column("sodium_mg", sa.Integer(), nullable=True),
        sa.Column("sugar_g", sa.Numeric(5, 2), nullable=True),
        sa.Column("meal_type", sa.String(20), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_estimate", sa.Boolean(), server_default="true", nullable=False),
        sa.Column("is_demo", sa.Boolean(), server_default="false", nullable=False),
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
            ["user_id"],
            ["users.id"],
            ondelete="CASCADE",
            name="fk_nutrition_logs_user_id",
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
            ondelete="SET NULL",
            name="fk_nutrition_logs_order_id",
        ),
        sa.PrimaryKeyConstraint("id", name="pk_nutrition_logs"),
    )
    op.create_index("ix_nutrition_logs_user_id", "nutrition_logs", ["user_id"])
    op.create_index("ix_nutrition_logs_logged_at", "nutrition_logs", ["logged_at"])
    op.create_index("ix_nutrition_logs_order_id", "nutrition_logs", ["order_id"])
    op.create_index("ix_nutrition_logs_source", "nutrition_logs", ["source"])


def downgrade() -> None:
    op.drop_table("nutrition_logs")
    op.drop_table("nutrition_profiles")
