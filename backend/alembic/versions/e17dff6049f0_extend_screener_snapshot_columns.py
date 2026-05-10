"""extend screener snapshot columns

Revision ID: e17dff6049f0
Revises: bcf9cadd786c
Create Date: 2026-05-10 08:34:30.283002

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = "e17dff6049f0"
down_revision: Union[str, Sequence[str], None] = "bcf9cadd786c"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        "screener_snapshot_latest",
        sa.Column("sector", sa.Text(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("reference_price", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("avg_volume_15", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("target4", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("trailing_stop", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("ma20", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("ma50", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("ma100", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("ma150", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("ma200", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("macd", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("macd_signal", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("bb_upper", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("bb_middle", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("bb_lower", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("rsi", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("psar", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("ichimoku_span_a", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("ichimoku_span_b", sa.Float(), nullable=True),
    )

    op.add_column(
        "screener_snapshot_latest",
        sa.Column("signal_snapshot_time", sa.DateTime(timezone=True), nullable=True),
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("screener_snapshot_latest", "signal_snapshot_time")
    op.drop_column("screener_snapshot_latest", "ichimoku_span_b")
    op.drop_column("screener_snapshot_latest", "ichimoku_span_a")
    op.drop_column("screener_snapshot_latest", "psar")
    op.drop_column("screener_snapshot_latest", "rsi")
    op.drop_column("screener_snapshot_latest", "bb_lower")
    op.drop_column("screener_snapshot_latest", "bb_middle")
    op.drop_column("screener_snapshot_latest", "bb_upper")
    op.drop_column("screener_snapshot_latest", "macd_signal")
    op.drop_column("screener_snapshot_latest", "macd")
    op.drop_column("screener_snapshot_latest", "ma200")
    op.drop_column("screener_snapshot_latest", "ma150")
    op.drop_column("screener_snapshot_latest", "ma100")
    op.drop_column("screener_snapshot_latest", "ma50")
    op.drop_column("screener_snapshot_latest", "ma20")
    op.drop_column("screener_snapshot_latest", "trailing_stop")
    op.drop_column("screener_snapshot_latest", "target4")
    op.drop_column("screener_snapshot_latest", "avg_volume_15")
    op.drop_column("screener_snapshot_latest", "reference_price")
    op.drop_column("screener_snapshot_latest", "sector")