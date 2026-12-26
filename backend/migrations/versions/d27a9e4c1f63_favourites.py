"""favourites and read notifications

Revision ID: d27a9e4c1f63
Revises: 65980a8d9d81
Create Date: 2026-12-26 21:10:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d27a9e4c1f63"
down_revision: str | Sequence[str] | None = "65980a8d9d81"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Two new tables. Nothing that exists is changed."""
    op.create_table(
        "favourites",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("user_id", sa.String(length=32), nullable=False),
        sa.Column("dish_id", sa.String(length=10), nullable=True),
        sa.Column("restaurant_id", sa.String(length=10), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("seen_open", sa.Boolean(), nullable=True),
        sa.Column("reopened_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(dish_id IS NULL) <> (restaurant_id IS NULL)", name="ck_favourites_one_thing"
        ),
        sa.ForeignKeyConstraint(["dish_id"], ["dishes.id"]),
        sa.ForeignKeyConstraint(["restaurant_id"], ["restaurants.id"]),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "dish_id", name="uq_favourites_user_dish"),
        sa.UniqueConstraint("user_id", "restaurant_id", name="uq_favourites_user_restaurant"),
    )
    op.create_index(op.f("ix_favourites_user_id"), "favourites", ["user_id"], unique=False)
    op.create_table(
        "notification_reads",
        sa.Column("user_id", sa.String(length=32), nullable=False),
        sa.Column("notification_id", sa.String(length=100), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"]),
        sa.PrimaryKeyConstraint("user_id", "notification_id"),
    )


def downgrade() -> None:
    """Deletes all favourites."""
    op.drop_table("notification_reads")
    op.drop_index(op.f("ix_favourites_user_id"), table_name="favourites")
    op.drop_table("favourites")
