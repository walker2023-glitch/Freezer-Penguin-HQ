"""Baseline schema matching the current SQLAlchemy models.

Revision ID: 0001_baseline
Revises:
Create Date: 2026-12-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0001_baseline"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "categories",
        sa.Column("category_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("category_name", sa.String(length=50), nullable=False),
        sa.PrimaryKeyConstraint("category_id"),
    )
    op.create_index("ix_categories_category_id", "categories", ["category_id"])

    op.create_table(
        "Users",
        sa.Column("user_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("hashed_password", sa.String(length=255), nullable=True),
        sa.Column("tier_status", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=True),
        sa.Column("total_spent", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.Column("lifetime_item_count", sa.Integer(), nullable=True),
        sa.Column("current_item_count", sa.Integer(), nullable=True),
        sa.Column("total_food_wasted", sa.Integer(), nullable=True),
        sa.Column("total_food_wasted_cost", sa.Numeric(precision=10, scale=2), nullable=True),
        sa.PrimaryKeyConstraint("user_id"),
    )
    op.create_index("ix_Users_email", "Users", ["email"], unique=True)

    op.create_table(
        "Units",
        sa.Column("unit_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.PrimaryKeyConstraint("unit_id"),
    )

    op.create_table(
        "storage_locations",
        sa.Column("location_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.PrimaryKeyConstraint("location_id"),
    )

    op.create_table(
        "households",
        sa.Column("household_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(length=120), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["created_by"], ["Users.user_id"]),
        sa.PrimaryKeyConstraint("household_id"),
    )
    op.create_index("ix_households_created_by", "households", ["created_by"])

    op.create_table(
        "barcode_master",
        sa.Column("UPC", sa.String(length=15), nullable=False),
        sa.Column("product_name", sa.String(length=100), nullable=False),
        sa.Column("brand", sa.String(length=100), nullable=True),
        sa.Column("default_shelf_life", sa.Integer(), nullable=True),
        sa.Column("category_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["category_id"], ["categories.category_id"]),
        sa.PrimaryKeyConstraint("UPC"),
    )
    op.create_index("ix_barcode_master_UPC", "barcode_master", ["UPC"])

    op.create_table(
        "household_members",
        sa.Column("membership_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("household_id", sa.Integer(), nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("role", sa.String(length=20), nullable=False),
        sa.Column("joined_at", sa.DateTime(), nullable=False),
        sa.Column("revoked_at", sa.DateTime(), nullable=True),
        sa.ForeignKeyConstraint(["household_id"], ["households.household_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["Users.user_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("membership_id"),
        sa.UniqueConstraint("household_id", "user_id", name="uq_household_members_household_user"),
    )
    op.create_index("ix_household_members_household_id", "household_members", ["household_id"])
    op.create_index("ix_household_members_user_id", "household_members", ["user_id"])

    op.create_table(
        "household_invites",
        sa.Column("invite_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("household_id", sa.Integer(), nullable=False),
        sa.Column("created_by", sa.Integer(), nullable=False),
        sa.Column("invite_code_hash", sa.String(length=64), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.Column("accepted_at", sa.DateTime(), nullable=True),
        sa.Column("accepted_by", sa.Integer(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["accepted_by"], ["Users.user_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["created_by"], ["Users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["household_id"], ["households.household_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("invite_id"),
    )
    op.create_index("ix_household_invites_created_by", "household_invites", ["created_by"])
    op.create_index("ix_household_invites_expires_at", "household_invites", ["expires_at"])
    op.create_index("ix_household_invites_household_id", "household_invites", ["household_id"])
    op.create_index(
        "ix_household_invites_invite_code_hash",
        "household_invites",
        ["invite_code_hash"],
        unique=True,
    )

    op.create_table(
        "inventory_items",
        sa.Column("item_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=True),
        sa.Column("product_name", sa.String(length=255), nullable=True),
        sa.Column("expiration_date", sa.Date(), nullable=False),
        sa.Column("UPC", sa.String(length=15), nullable=True),
        sa.Column("location_id", sa.Integer(), nullable=False),
        sa.Column("unit_id", sa.Integer(), nullable=False),
        sa.Column("is_consumed", sa.Boolean(), nullable=True),
        sa.Column("household_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(["UPC"], ["barcode_master.UPC"]),
        sa.ForeignKeyConstraint(["household_id"], ["households.household_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["location_id"], ["storage_locations.location_id"]),
        sa.ForeignKeyConstraint(["unit_id"], ["Units.unit_id"]),
        sa.ForeignKeyConstraint(["user_id"], ["Users.user_id"]),
        sa.PrimaryKeyConstraint("item_id"),
    )
    op.create_index("ix_inventory_items_UPC", "inventory_items", ["UPC"])
    op.create_index("ix_inventory_items_expiration_date", "inventory_items", ["expiration_date"])
    op.create_index("ix_inventory_items_household_id", "inventory_items", ["household_id"])
    op.create_index("ix_inventory_items_is_consumed", "inventory_items", ["is_consumed"])
    op.create_index("ix_inventory_items_item_id", "inventory_items", ["item_id"])

    op.create_table(
        "recipes",
        sa.Column("recipe_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("spoonacular_id", sa.Integer(), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("source_url", sa.Text(), nullable=True),
        sa.Column("ready_in_minutes", sa.Integer(), nullable=True),
        sa.Column("servings", sa.Integer(), nullable=True),
        sa.Column("gemini_safety_approved", sa.Boolean(), nullable=False),
        sa.Column("gemini_rank", sa.Integer(), nullable=True),
        sa.Column("cached_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("recipe_id"),
    )
    op.create_index("ix_recipes_gemini_rank", "recipes", ["gemini_rank"])
    op.create_index("ix_recipes_spoonacular_id", "recipes", ["spoonacular_id"], unique=True)

    op.create_table(
        "recipe_ingredients",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.Column("item_id", sa.Integer(), nullable=True),
        sa.Column("ingredient_name", sa.String(length=255), nullable=False),
        sa.Column("spoonacular_ingredient_id", sa.Integer(), nullable=True),
        sa.Column("is_matched_to_inventory", sa.Boolean(), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["inventory_items.item_id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipes.recipe_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_recipe_ingredients_item_id", "recipe_ingredients", ["item_id"])
    op.create_index("ix_recipe_ingredients_recipe_id", "recipe_ingredients", ["recipe_id"])

    op.create_table(
        "recipe_ingredients_has_recipes",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("recipe_ingredients_id", sa.Integer(), nullable=True),
        sa.Column("recipes_recipe_id", sa.Integer(), nullable=True),
        sa.ForeignKeyConstraint(
            ["recipe_ingredients_id"], ["recipe_ingredients.id"], ondelete="CASCADE"
        ),
        sa.ForeignKeyConstraint(["recipes_recipe_id"], ["recipes.recipe_id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )

    op.create_table(
        "ai_audit_logs",
        sa.Column("log_id", sa.BigInteger(), autoincrement=True, nullable=False),
        sa.Column("input_prompt", sa.Text(), nullable=False),
        sa.Column("raw_output", sa.Text(), nullable=False),
        sa.Column("accuracy_coefficient", sa.Numeric(precision=5, scale=4), nullable=True),
        sa.PrimaryKeyConstraint("log_id"),
    )
    op.create_index("ix_ai_audit_logs_log_id", "ai_audit_logs", ["log_id"])


def downgrade() -> None:
    op.drop_index("ix_ai_audit_logs_log_id", table_name="ai_audit_logs")
    op.drop_table("ai_audit_logs")
    op.drop_table("recipe_ingredients_has_recipes")
    op.drop_index("ix_recipe_ingredients_recipe_id", table_name="recipe_ingredients")
    op.drop_index("ix_recipe_ingredients_item_id", table_name="recipe_ingredients")
    op.drop_table("recipe_ingredients")
    op.drop_index("ix_recipes_spoonacular_id", table_name="recipes")
    op.drop_index("ix_recipes_gemini_rank", table_name="recipes")
    op.drop_table("recipes")
    op.drop_index("ix_inventory_items_item_id", table_name="inventory_items")
    op.drop_index("ix_inventory_items_is_consumed", table_name="inventory_items")
    op.drop_index("ix_inventory_items_household_id", table_name="inventory_items")
    op.drop_index("ix_inventory_items_expiration_date", table_name="inventory_items")
    op.drop_index("ix_inventory_items_UPC", table_name="inventory_items")
    op.drop_table("inventory_items")
    op.drop_index("ix_household_invites_invite_code_hash", table_name="household_invites")
    op.drop_index("ix_household_invites_household_id", table_name="household_invites")
    op.drop_index("ix_household_invites_expires_at", table_name="household_invites")
    op.drop_index("ix_household_invites_created_by", table_name="household_invites")
    op.drop_table("household_invites")
    op.drop_index("ix_household_members_user_id", table_name="household_members")
    op.drop_index("ix_household_members_household_id", table_name="household_members")
    op.drop_table("household_members")
    op.drop_index("ix_barcode_master_UPC", table_name="barcode_master")
    op.drop_table("barcode_master")
    op.drop_index("ix_households_created_by", table_name="households")
    op.drop_table("households")
    op.drop_table("storage_locations")
    op.drop_table("Units")
    op.drop_index("ix_Users_email", table_name="Users")
    op.drop_table("Users")
    op.drop_index("ix_categories_category_id", table_name="categories")
    op.drop_table("categories")
