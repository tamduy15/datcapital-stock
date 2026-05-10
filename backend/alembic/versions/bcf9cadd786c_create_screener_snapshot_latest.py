"""create screener snapshot latest

Revision ID: bcf9cadd786c
Revises: 9a5ba1cae58c
Create Date: 2026-05-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "bcf9cadd786c"
down_revision: Union[str, Sequence[str], None] = "9a5ba1cae58c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "screener_snapshot_latest",
        sa.Column("symbol", sa.Text(), nullable=False),
        sa.Column("mode", sa.Text(), nullable=False, server_default=sa.text("'mid'")),
        sa.Column("timeframe", sa.Text(), nullable=False, server_default=sa.text("'D'")),

        sa.Column("company_name", sa.Text(), nullable=True),
        sa.Column("industry", sa.Text(), nullable=True),
        sa.Column("exchange", sa.Text(), nullable=True),

        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("change_value", sa.Float(), nullable=True),
        sa.Column("change_pct", sa.Float(), nullable=True),
        sa.Column("volume", sa.Float(), nullable=True),

        sa.Column("signal", sa.Text(), nullable=True),
        sa.Column("signal_code", sa.Text(), nullable=True),
        sa.Column("signal_side", sa.Text(), nullable=True),
        sa.Column("action", sa.Text(), nullable=True),
        sa.Column("entry_price", sa.Float(), nullable=True),
        sa.Column("target1", sa.Float(), nullable=True),
        sa.Column("target2", sa.Float(), nullable=True),
        sa.Column("target3", sa.Float(), nullable=True),
        sa.Column("stop_loss", sa.Float(), nullable=True),
        sa.Column("holding", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("last_signal_label", sa.Text(), nullable=True),
        sa.Column("last_signal_time", sa.DateTime(timezone=True), nullable=True),

        sa.Column("has_buy_today", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("has_buy_5", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("has_buy_10", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("has_buy_20", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("has_buy_60", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("has_sell_today", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("has_sell_5", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("has_sell_10", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("has_sell_20", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("has_sell_60", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),

        sa.Column("is_week_high", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_week_low", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_month_high", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_month_low", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_quarter_high", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_quarter_low", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_six_month_high", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_six_month_low", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_year_high", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_year_low", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_all_time_high", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("is_all_time_low", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),

        sa.Column("avg_volume_bucket", sa.Text(), nullable=True),
        sa.Column("is_volume_spike", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),

        sa.Column("ma50_cross_up_ma200", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("ma50_above_ma200", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("price_cross_up_ma20", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("price_above_ma20", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("price_cross_up_ma50", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("price_above_ma50", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("price_cross_up_ma100", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("price_above_ma100", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("price_cross_up_ma200", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("price_above_ma200", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),

        sa.Column("macd_cross_up_signal", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("macd_above_signal", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),

        sa.Column("bb_break_upper", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("bb_break_lower", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("bb_touch_upper", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("bb_touch_lower", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),

        sa.Column("rsi_ge_70", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("rsi_le_30", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),

        sa.Column("psar_cross_up", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),
        sa.Column("price_above_psar", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),

        sa.Column("price_above_ichimoku_cloud", sa.Boolean(), nullable=False, server_default=sa.text("FALSE")),

        sa.Column("snapshot_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),

        sa.PrimaryKeyConstraint("symbol", "mode", "timeframe", name="pk_screener_snapshot_latest"),
    )

    op.create_index("ix_screener_snapshot_signal", "screener_snapshot_latest", ["signal"])
    op.create_index("ix_screener_snapshot_signal_code", "screener_snapshot_latest", ["signal_code"])
    op.create_index("ix_screener_snapshot_exchange", "screener_snapshot_latest", ["exchange"])
    op.create_index("ix_screener_snapshot_industry", "screener_snapshot_latest", ["industry"])
    op.create_index("ix_screener_snapshot_mode_timeframe", "screener_snapshot_latest", ["mode", "timeframe"])
    op.create_index("ix_screener_snapshot_last_signal_time", "screener_snapshot_latest", ["last_signal_time"])


def downgrade() -> None:
    op.drop_index("ix_screener_snapshot_last_signal_time", table_name="screener_snapshot_latest")
    op.drop_index("ix_screener_snapshot_mode_timeframe", table_name="screener_snapshot_latest")
    op.drop_index("ix_screener_snapshot_industry", table_name="screener_snapshot_latest")
    op.drop_index("ix_screener_snapshot_exchange", table_name="screener_snapshot_latest")
    op.drop_index("ix_screener_snapshot_signal_code", table_name="screener_snapshot_latest")
    op.drop_index("ix_screener_snapshot_signal", table_name="screener_snapshot_latest")
    op.drop_table("screener_snapshot_latest")