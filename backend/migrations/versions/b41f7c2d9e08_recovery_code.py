"""recovery code for a forgotten password

Revision ID: b41f7c2d9e08
Revises: 36ac9906c7a7
Create Date: 2026-12-26 10:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b41f7c2d9e08"
down_revision: str | Sequence[str] | None = "36ac9906c7a7"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column("users", sa.Column("recovery_hash", sa.String(length=64), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "recovery_hash")
