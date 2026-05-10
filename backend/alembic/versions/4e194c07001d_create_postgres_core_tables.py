"""create postgres core tables

Revision ID: 4e194c07001d
Revises:
Create Date: 2026-05-10 06:54:49.775516

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers, used by Alembic.
revision: str = "4e194c07001d"
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("CREATE EXTENSION IF NOT EXISTS pgcrypto")

    op.create_table(
        "watchlist_lists",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column("user_id", sa.Text(), nullable=False),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column(
            "is_default",
            sa.Boolean(),
            nullable=False,
            server_default=sa.text("FALSE"),
        ),
        sa.Column(
            "sort_order",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.create_index(
        "ix_watchlist_lists_user_id",
        "watchlist_lists",
        ["user_id"],
    )

    op.create_index(
        "ux_watchlist_lists_user_default",
        "watchlist_lists",
        ["user_id"],
        unique=True,
        postgresql_where=sa.text("is_default = TRUE"),
    )

    op.create_table(
        "watchlist_items",
        sa.Column(
            "id",
            postgresql.UUID(as_uuid=True),
            primary_key=True,
            server_default=sa.text("gen_random_uuid()"),
        ),
        sa.Column(
            "list_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("watchlist_lists.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("symbol", sa.Text(), nullable=False),
        sa.Column(
            "sort_order",
            sa.Integer(),
            nullable=False,
            server_default=sa.text("0"),
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.UniqueConstraint(
            "list_id",
            "symbol",
            name="uq_watchlist_items_list_symbol",
        ),
    )

    op.create_index(
        "ix_watchlist_items_list_id",
        "watchlist_items",
        ["list_id"],
    )

    op.create_index(
        "ix_watchlist_items_symbol",
        "watchlist_items",
        ["symbol"],
    )

    op.create_table(
        "company_master",
        sa.Column("symbol", sa.Text(), primary_key=True),
        sa.Column("company_name", sa.Text(), nullable=True),
        sa.Column("industry", sa.Text(), nullable=True),
        sa.Column("sector", sa.Text(), nullable=True),
        sa.Column("exchange", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.create_index(
        "ix_company_master_industry",
        "company_master",
        ["industry"],
    )

    op.create_index(
        "ix_company_master_exchange",
        "company_master",
        ["exchange"],
    )

    op.create_table(
        "article_cache",
        sa.Column("id", sa.Text(), primary_key=True),
        sa.Column("title", sa.Text(), nullable=False),
        sa.Column("summary", sa.Text(), nullable=True),
        sa.Column("source", sa.Text(), nullable=True),
        sa.Column("category", sa.Text(), nullable=True),
        sa.Column("url", sa.Text(), nullable=True),
        sa.Column("image_url", sa.Text(), nullable=True),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "fetched_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )

    op.execute(
        """
        CREATE INDEX ix_article_cache_published_at
        ON article_cache (published_at DESC NULLS LAST)
        """
    )

    op.create_index(
        "ix_article_cache_source",
        "article_cache",
        ["source"],
    )

    op.create_index(
        "ix_article_cache_category",
        "article_cache",
        ["category"],
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_article_cache_category", table_name="article_cache")
    op.drop_index("ix_article_cache_source", table_name="article_cache")
    op.execute("DROP INDEX IF EXISTS ix_article_cache_published_at")
    op.drop_table("article_cache")

    op.drop_index("ix_company_master_exchange", table_name="company_master")
    op.drop_index("ix_company_master_industry", table_name="company_master")
    op.drop_table("company_master")

    op.drop_index("ix_watchlist_items_symbol", table_name="watchlist_items")
    op.drop_index("ix_watchlist_items_list_id", table_name="watchlist_items")
    op.drop_table("watchlist_items")

    op.drop_index("ux_watchlist_lists_user_default", table_name="watchlist_lists")
    op.drop_index("ix_watchlist_lists_user_id", table_name="watchlist_lists")
    op.drop_table("watchlist_lists")