"""add new statuses to orderstatus enum

Revision ID: a11098ba9f41
Revises: 252341b11f9d
Create Date: 2026-06-19 00:11:50.405552

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a11098ba9f41'
down_revision: Union[str, Sequence[str], None] = '252341b11f9d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("ALTER TYPE orderstatus ADD VALUE 'processing'")
    op.execute("ALTER TYPE orderstatus ADD VALUE 'shipped'")
    op.execute("ALTER TYPE orderstatus ADD VALUE 'delivered'")
    op.execute("ALTER TYPE orderstatus ADD VALUE 'refunded'")


def downgrade() -> None:
    """Downgrade schema."""
    pass
