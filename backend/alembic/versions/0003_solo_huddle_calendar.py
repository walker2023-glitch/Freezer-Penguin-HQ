"""Solo storage defaults, Huddle posts, and meal/grocery calendar.

Revision ID: 0003_solo_huddle_calendar
Revises: 0002_household_defaults
Create Date: 2026-12-24

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0003_solo_huddle_calendar"
down_revision: Union[str, None] = "0002_household_defaults"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("storage_locations", sa.Column("user_id", sa.Integer(), nullable=True))
    op.create_index("ix_storage_locations_user_id", "storage_locations", ["user_id"])
    if op.get_bind().dialect.name != "sqlite":
        op.create_foreign_key(
            "fk_storage_locations_user_id",
            "storage_locations",
            "Users",
            ["user_id"],
            ["user_id"],
            ondelete="CASCADE",
        )

    op.create_table(
        "huddle_posts",
        sa.Column("post_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("household_id", sa.Integer(), nullable=True),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["Users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["household_id"], ["households.household_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("post_id"),
    )
    op.create_index("ix_huddle_posts_user_id", "huddle_posts", ["user_id"])
    op.create_index("ix_huddle_posts_household_id", "huddle_posts", ["household_id"])
    op.create_index("ix_huddle_posts_created_at", "huddle_posts", ["created_at"])

    op.create_table(
        "calendar_entries",
        sa.Column("entry_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("user_id", sa.Integer(), nullable=False),
        sa.Column("household_id", sa.Integer(), nullable=True),
        sa.Column("entry_kind", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("planned_date", sa.Date(), nullable=False),
        sa.Column("meal_slot", sa.String(length=20), nullable=True),
        sa.Column("grocery_items", sa.Text(), nullable=True),
        sa.Column("source", sa.String(length=20), nullable=False),
        sa.Column("suggestion_id", sa.String(length=64), nullable=True),
        sa.Column("calendar_provider", sa.String(length=20), nullable=True),
        sa.Column("external_event_id", sa.String(length=255), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["Users.user_id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["household_id"], ["households.household_id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("entry_id"),
    )
    op.create_index("ix_calendar_entries_user_id", "calendar_entries", ["user_id"])
    op.create_index("ix_calendar_entries_household_id", "calendar_entries", ["household_id"])
    op.create_index("ix_calendar_entries_entry_kind", "calendar_entries", ["entry_kind"])
    op.create_index("ix_calendar_entries_planned_date", "calendar_entries", ["planned_date"])


def downgrade() -> None:
    op.drop_index("ix_calendar_entries_planned_date", table_name="calendar_entries")
    op.drop_index("ix_calendar_entries_entry_kind", table_name="calendar_entries")
    op.drop_index("ix_calendar_entries_household_id", table_name="calendar_entries")
    op.drop_index("ix_calendar_entries_user_id", table_name="calendar_entries")
    op.drop_table("calendar_entries")
    op.drop_index("ix_huddle_posts_created_at", table_name="huddle_posts")
    op.drop_index("ix_huddle_posts_household_id", table_name="huddle_posts")
    op.drop_index("ix_huddle_posts_user_id", table_name="huddle_posts")
    op.drop_table("huddle_posts")
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("fk_storage_locations_user_id", "storage_locations", type_="foreignkey")
    op.drop_index("ix_storage_locations_user_id", table_name="storage_locations")
    op.drop_column("storage_locations", "user_id")
