"""레시피 초안과 맞추지 못한 이름 테이블

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-13 12:00:00.000000

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | Sequence[str] | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "recipe_drafts",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("raw_page_id", sa.BigInteger(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("draft", postgresql.JSONB(), nullable=False),
        sa.ForeignKeyConstraint(["raw_page_id"], ["raw_recipe_pages.id"], name="fk_recipe_drafts_raw_page"),
        sa.UniqueConstraint("raw_page_id", name="uq_recipe_drafts_raw_page"),
    )
    op.create_table(
        "unmatched_names",
        sa.Column("id", sa.BigInteger(), sa.Identity(), primary_key=True),
        sa.Column("name", sa.Text(), nullable=False),
        sa.Column("name_key", sa.Text(), nullable=False),
        sa.Column("suggestion", postgresql.JSONB(), nullable=False),
        sa.Column("model", sa.Text(), nullable=False),
        sa.Column("suggested_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("name_key", name="uq_unmatched_names_key"),
    )


def downgrade() -> None:
    op.drop_table("unmatched_names")
    op.drop_table("recipe_drafts")
