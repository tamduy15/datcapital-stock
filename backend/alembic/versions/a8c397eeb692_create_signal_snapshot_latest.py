"""create signal snapshot latest

Revision ID: 8c397eeb692
Revises: e17dff6049f0
Create Date: 2026-05-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "8c397eeb692"
down_revision: Union[str, Sequence[str], None] = "e17dff6049f0"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "signal_snapshot_latest",
        sa.Column("symbol", sa.Text(), nullable=False),
        sa.Column("timeframe", sa.Text(), nullable=False, server_default=sa.text("'D'")),
        sa.Column("mode", sa.Text(), nullable=False, server_default=sa.text("'mid'")),
        sa.Column("action", sa.Text(), nullable=True),
        sa.Column("candle_state", sa.Text(), nullable=True),
        sa.Column("last_signal_label", sa.Text(), nullable=True),
        sa.Column("last_signal_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("signal_side", sa.Text(), nullable=True),
        sa.Column("is_buy_signal_today", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_sell_signal_today", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_signal_today", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("holding", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("entry_price", sa.Float(), nullable=True),
        sa.Column("stop_loss", sa.Float(), nullable=True),
        sa.Column("target1", sa.Float(), nullable=True),
        sa.Column("target2", sa.Float(), nullable=True),
        sa.Column("target3", sa.Float(), nullable=True),
        sa.Column("target4", sa.Float(), nullable=True),
        sa.Column("trailing_stop", sa.Float(), nullable=True),
        sa.Column("rs_value", sa.Float(), nullable=True),
        sa.Column("score", sa.Float(), nullable=True),
        sa.Column("snapshot_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("symbol", "timeframe", "mode", name="pk_signal_snapshot_latest"),
    )

    op.create_index(
        "ix_signal_snapshot_latest_symbol",
        "signal_snapshot_latest",
        ["symbol"],
    )

    op.create_index(
        "ix_signal_snapshot_latest_holding",
        "signal_snapshot_latest",
        ["holding"],
    )

    op.create_index(
        "ix_signal_snapshot_latest_last_signal_time",
        "signal_snapshot_latest",
        ["last_signal_time"],
    )


def downgrade() -> None:
    op.drop_index("ix_signal_snapshot_latest_last_signal_time", table_name="signal_snapshot_latest")
    op.drop_index("ix_signal_snapshot_latest_holding", table_name="signal_snapshot_latest")
    op.drop_index("ix_signal_snapshot_latest_symbol", table_name="signal_snapshot_latest")
    op.drop_table("signal_snapshot_latest")