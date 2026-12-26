"""group orders

Revision ID: c83d1f6a5b27
Revises: b41f7c2d9e08
Create Date: 2026-12-26 17:33:33.459605

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c83d1f6a5b27"
down_revision: str | Sequence[str] | None = "b41f7c2d9e08"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "group_orders",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("host_id", sa.String(length=32), nullable=False),
        sa.Column("restaurant_id", sa.String(length=10), nullable=False),
        sa.Column("cart_id", sa.String(length=32), nullable=False),
        sa.Column("order_id", sa.String(length=32), nullable=True),
        sa.Column("token_hash", sa.String(length=64), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("link_expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("link_revoked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("status IN ('open','ordered','closed')", name="ck_group_orders_status"),
        sa.ForeignKeyConstraint(
            ["cart_id"],
            ["carts.id"],
        ),
        sa.ForeignKeyConstraint(
            ["host_id"],
            ["users.id"],
        ),
        sa.ForeignKeyConstraint(
            ["order_id"],
            ["orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["restaurant_id"],
            ["restaurants.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("cart_id"),
        sa.UniqueConstraint("order_id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_group_orders_host_id"), "group_orders", ["host_id"], unique=False)
    op.create_index(
        "uq_group_orders_one_open_per_host",
        "group_orders",
        ["host_id"],
        unique=True,
        postgresql_where=sa.text("status = 'open'"),
        sqlite_where=sa.text("status = 'open'"),
    )
    op.create_table(
        "group_members",
        sa.Column("id", sa.String(length=32), nullable=False),
        sa.Column("group_id", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("is_host", sa.Boolean(), nullable=False),
        sa.Column("diet", sa.String(length=20), nullable=True),
        sa.Column("allergens", sa.JSON(), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=True),
        sa.Column("joined_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "diet IN ('veg','eggetarian','jain','nonveg')", name="ck_group_members_diet"
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["group_orders.id"],
        ),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("token_hash"),
    )
    op.create_index(op.f("ix_group_members_group_id"), "group_members", ["group_id"], unique=False)
    op.create_table(
        "group_items",
        sa.Column("member_id", sa.String(length=32), nullable=False),
        sa.Column("dish_id", sa.String(length=10), nullable=False),
        sa.Column("group_id", sa.String(length=32), nullable=False),
        sa.Column("quantity", sa.Integer(), nullable=False),
        sa.CheckConstraint("quantity BETWEEN 1 AND 50", name="ck_group_items_quantity"),
        sa.ForeignKeyConstraint(
            ["dish_id"],
            ["dishes.id"],
        ),
        sa.ForeignKeyConstraint(
            ["group_id"],
            ["group_orders.id"],
        ),
        sa.ForeignKeyConstraint(
            ["member_id"],
            ["group_members.id"],
        ),
        sa.PrimaryKeyConstraint("member_id", "dish_id"),
    )
    op.create_index(op.f("ix_group_items_group_id"), "group_items", ["group_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_group_items_group_id"), table_name="group_items")
    op.drop_table("group_items")
    op.drop_index(op.f("ix_group_members_group_id"), table_name="group_members")
    op.drop_table("group_members")
    op.drop_index(
        "uq_group_orders_one_open_per_host",
        table_name="group_orders",
        postgresql_where=sa.text("status = 'open'"),
        sqlite_where=sa.text("status = 'open'"),
    )
    op.drop_index(op.f("ix_group_orders_host_id"), table_name="group_orders")
    op.drop_table("group_orders")
