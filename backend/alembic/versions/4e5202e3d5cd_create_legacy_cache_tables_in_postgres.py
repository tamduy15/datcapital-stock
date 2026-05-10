"""create legacy cache tables in postgres

Revision ID: 4e5202e3d5cd
Revises: 1e226ab6cbec
Create Date: 2026-05-10

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "4e5202e3d5cd"
down_revision: Union[str, Sequence[str], None] = "1e226ab6cbec"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "company_profile_cache",
        sa.Column("symbol", sa.Text(), primary_key=True),
        sa.Column("company_name", sa.Text(), nullable=True),
        sa.Column("industry", sa.Text(), nullable=True),
        sa.Column("sector", sa.Text(), nullable=True),
        sa.Column("exchange", sa.Text(), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("history", sa.Text(), nullable=True),
        sa.Column("charter_capital", sa.Float(), nullable=True),
        sa.Column("issued_share", sa.Float(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )

    op.create_table(
        "company_news_cache",
        sa.Column("symbol", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("subtitle", sa.Text(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("symbol", "url", name="pk_company_news_cache"),
    )
    op.create_index("ix_company_news_symbol_published", "company_news_cache", ["symbol", "published_at"])

    op.create_table(
        "company_events_cache",
        sa.Column("symbol", sa.Text(), nullable=False),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("issue_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("record_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("exright_date", sa.DateTime(timezone=True), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("event_code", sa.Text(), nullable=True),
        sa.Column("ratio", sa.Text(), nullable=True),
        sa.Column("value", sa.Text(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("symbol", "title", name="pk_company_events_cache"),
    )
    op.create_index("ix_company_events_symbol_published", "company_events_cache", ["symbol", "published_at"])

    op.create_table(
        "news_article_cache",
        sa.Column("url", sa.Text(), primary_key=True),
        sa.Column("title", sa.Text(), nullable=True),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("published_at", sa.Text(), nullable=True),
        sa.Column("published_at_ts", sa.DateTime(timezone=True), nullable=True),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("image_url_raw", sa.Text(), nullable=True),
        sa.Column("image_url_final", sa.Text(), nullable=True),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.text("now()")),
    )
    op.create_index("ix_news_article_published", "news_article_cache", ["published_at_ts", "fetched_at"])

    op.create_table(
        "market_ranking_snapshot_latest",
        sa.Column("rank_type", sa.Text(), nullable=False),
        sa.Column("market_index", sa.Text(), nullable=False),
        sa.Column("symbol", sa.Text(), nullable=False),
        sa.Column("exchange", sa.Text(), nullable=True),
        sa.Column("price", sa.Float(), nullable=True),
        sa.Column("change", sa.Float(), nullable=True),
        sa.Column("change_pct", sa.Float(), nullable=True),
        sa.Column("value", sa.Float(), nullable=True),
        sa.Column("avg_volume_20d", sa.Float(), nullable=True),
        sa.Column("volume_spike_20d_pct", sa.Float(), nullable=True),
        sa.Column("last_updated", sa.DateTime(timezone=True), nullable=True),
        sa.Column("snapshot_time", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index(
        "ix_market_ranking_index_type",
        "market_ranking_snapshot_latest",
        ["market_index", "rank_type"],
    )


def downgrade() -> None:
    op.drop_index("ix_market_ranking_index_type", table_name="market_ranking_snapshot_latest")
    op.drop_table("market_ranking_snapshot_latest")

    op.drop_index("ix_news_article_published", table_name="news_article_cache")
    op.drop_table("news_article_cache")

    op.drop_index("ix_company_events_symbol_published", table_name="company_events_cache")
    op.drop_table("company_events_cache")

    op.drop_index("ix_company_news_symbol_published", table_name="company_news_cache")
    op.drop_table("company_news_cache")

    op.drop_table("company_profile_cache")