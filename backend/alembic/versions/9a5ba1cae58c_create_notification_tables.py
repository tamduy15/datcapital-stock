"""create notification tables

Revision ID: 9a5ba1cae58c
Revises: 15d850a3cfe1
Create Date: 2026-05-10 07:46:57.666106

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "9a5ba1cae58c"
down_revision: Union[str, Sequence[str], None] = "15d850a3cfe1"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "notifications",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("type", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("href", sa.Text(), nullable=True),
        sa.Column(
            "level",
            sa.Text(),
            nullable=False,
            server_default=sa.text("'info'"),
        ),
        sa.Column(
            "is_read",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("read_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_by", sa.Text(), nullable=True),
        sa.Column("meta_json", sa.Text(), nullable=True),
    )

    op.create_index(
        "ix_notifications_user_read_created",
        "notifications",
        ["user_id", "is_read", "created_at"],
    )

    op.create_index(
        "ix_notifications_created_by_type",
        "notifications",
        ["created_by", "type", "created_at"],
    )

    op.create_table(
        "market_notification_state",
        sa.Column("state_key", sa.Text(), primary_key=True),
        sa.Column("state_json", sa.Text(), nullable=False),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.create_table(
        "watchlist_notification_state",
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("symbol", sa.Text(), nullable=False),
        sa.Column("last_action", sa.Text(), nullable=True),
        sa.Column("last_signal_label", sa.Text(), nullable=True),
        sa.Column("last_signal_time", sa.Text(), nullable=True),
        sa.Column("last_target1", sa.Float(), nullable=True),
        sa.Column("last_target2", sa.Float(), nullable=True),
        sa.Column("last_target3", sa.Float(), nullable=True),
        sa.Column("last_stop_loss", sa.Float(), nullable=True),
        sa.Column(
            "target1_notified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.Column(
            "target2_notified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.Column(
            "target3_notified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.Column(
            "stop_loss_notified",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.PrimaryKeyConstraint(
            "user_id",
            "symbol",
            name="pk_watchlist_notification_state",
        ),
    )

    op.create_index(
        "ix_watchlist_notification_state_symbol",
        "watchlist_notification_state",
        ["symbol"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        "ix_watchlist_notification_state_symbol",
        table_name="watchlist_notification_state",
    )
    op.drop_table("watchlist_notification_state")

    op.drop_table("market_notification_state")

    op.drop_index(
        "ix_notifications_created_by_type",
        table_name="notifications",
    )
    op.drop_index(
        "ix_notifications_user_read_created",
        table_name="notifications",
    )
    op.drop_table("notifications")