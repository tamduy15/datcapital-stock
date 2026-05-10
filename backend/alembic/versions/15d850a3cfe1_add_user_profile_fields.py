"""add user profile fields

Revision ID: 15d850a3cfe1
Revises: b99aeaeeef30
Create Date: 2026-05-10 07:04:13.103358

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "15d850a3cfe1"
down_revision: Union[str, Sequence[str], None] = "b99aeaeeef30"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "users",
        sa.Column("phone", sa.Text(), nullable=True),
    )

    op.add_column(
        "users",
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("users", "expires_at")
    op.drop_column("users", "phone")