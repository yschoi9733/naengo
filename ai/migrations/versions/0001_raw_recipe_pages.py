"""수집 원본 테이블

Revision ID: 0001
Revises:
Create Date: 2026-12-01 11:30:50.125510

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "raw_recipe_pages",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("source", sa.Text(), nullable=False),
        sa.Column("source_recipe_id", sa.Text(), nullable=False),
        sa.Column("url", sa.Text(), nullable=False),
        sa.Column("fetched_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", sa.Text(), nullable=False),
        sa.Column("recipe", postgresql.JSONB(), nullable=True),
        sa.UniqueConstraint("source", "source_recipe_id", name="uq_raw_recipe_pages_source_recipe"),
        sa.CheckConstraint("status IN ('extracted', 'no_recipe', 'not_found')", name="ck_raw_recipe_pages_status"),
        sa.CheckConstraint("(status = 'extracted') = (recipe IS NOT NULL)", name="ck_raw_recipe_pages_recipe"),
    )


def downgrade() -> None:
    op.drop_table("raw_recipe_pages")
