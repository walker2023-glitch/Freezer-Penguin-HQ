"""Add household storage defaults, unit names, and waste_logs.

Revision ID: 0002_household_defaults
Revises: 0001_baseline
Create Date: 2026-12-23

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0002_household_defaults"
down_revision: Union[str, None] = "0001_baseline"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column("storage_locations", sa.Column("location_name", sa.String(length=50), nullable=True))
    op.add_column("storage_locations", sa.Column("household_id", sa.Integer(), nullable=True))
    op.create_index("ix_storage_locations_household_id", "storage_locations", ["household_id"])
    # SQLite cannot ALTER TABLE to add a foreign key. Fresh SQLite databases
    # still get the constraint from SQLAlchemy create_all / the model.
    if op.get_bind().dialect.name != "sqlite":
        op.create_foreign_key(
            "fk_storage_locations_household_id",
            "storage_locations",
            "households",
            ["household_id"],
            ["household_id"],
            ondelete="CASCADE",
        )
    op.add_column("Units", sa.Column("unit_name", sa.String(length=20), nullable=True))
    op.create_table(
        "waste_logs",
        sa.Column("waste_id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("reason", sa.String(length=255), nullable=True),
        sa.Column("date_discarded", sa.DateTime(), nullable=True),
        sa.Column("item_id", sa.Integer(), nullable=False),
        sa.ForeignKeyConstraint(["item_id"], ["inventory_items.item_id"]),
        sa.PrimaryKeyConstraint("waste_id"),
    )


def downgrade() -> None:
    op.drop_table("waste_logs")
    op.drop_column("Units", "unit_name")
    if op.get_bind().dialect.name != "sqlite":
        op.drop_constraint("fk_storage_locations_household_id", "storage_locations", type_="foreignkey")
    op.drop_index("ix_storage_locations_household_id", table_name="storage_locations")
    op.drop_column("storage_locations", "household_id")
    op.drop_column("storage_locations", "location_name")
