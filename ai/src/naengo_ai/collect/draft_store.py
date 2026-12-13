import random
from collections.abc import AsyncGenerator, Sequence
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel
from sqlalchemy import BigInteger, DateTime, ForeignKey, Identity, Text, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.orm import Mapped, mapped_column

from naengo_ai.collect.models import RecipeDraft, Suggestion
from naengo_ai.collect.store import PageStatus, RawRecipePage
from naengo_ai.db import Base


class RecipeDraftRow(Base):
    """수집 원본마다 레시피 초안 하나. 마이그레이션(migrations/versions)과 같게 둔다."""

    __tablename__ = "recipe_drafts"
    __table_args__ = (UniqueConstraint("raw_page_id", name="uq_recipe_drafts_raw_page"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    raw_page_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("raw_recipe_pages.id", name="fk_recipe_drafts_raw_page")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    model: Mapped[str] = mapped_column(Text)
    draft: Mapped[dict[str, Any]] = mapped_column(JSONB)


class UnmatchedName(Base):
    """사전에서 찾지 못한 재료 이름과 Claude의 제안. 공백이나 대소문자만 다른 이름(name_key가 같다)은 한 줄이다."""

    __tablename__ = "unmatched_names"
    __table_args__ = (UniqueConstraint("name_key", name="uq_unmatched_names_key"),)

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    name: Mapped[str] = mapped_column(Text)
    name_key: Mapped[str] = mapped_column(Text)
    suggestion: Mapped[dict[str, Any]] = mapped_column(JSONB)
    model: Mapped[str] = mapped_column(Text)
    suggested_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))


class RawRecipe(BaseModel):
    page_id: int
    url: str
    recipe: dict[str, Any]


class SuggestedName(BaseModel):
    name: str
    name_key: str
    suggestion: Suggestion


class DraftStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def check_ready(self) -> None:
        """DB에 붙고 테이블이 있는지 본다. 명령을 시작할 때 불러, Claude에 물은 뒤에야 실패하지 않게 한다."""
        async with self._engine.connect() as connection:
            for table in (RawRecipePage, RecipeDraftRow, UnmatchedName):
                await connection.execute(select(table.id).limit(1))

    async def pages_without_draft(self) -> AsyncGenerator[RawRecipe]:
        """구조 정보를 꺼냈고 초안이 없는 수집 원본을 하나씩 낸다.

        늘 실패하는 원본이 앞자리를 차지해 나머지가 밀리지 않게, 돌릴 때마다 순서를 섞는다. 초안 하나에 몇십 초가 걸려서
        트랜잭션을 열어 두지 않고, 그사이 다른 실행이 초안을 만든 원본은 건너뛴다.
        """
        without_draft = (
            RawRecipePage.status == PageStatus.EXTRACTED.value,
            ~select(RecipeDraftRow.id).where(RecipeDraftRow.raw_page_id == RawRecipePage.id).exists(),
        )
        async with self._engine.connect() as connection:
            page_ids = list(await connection.scalars(select(RawRecipePage.id).where(*without_draft)))
        random.shuffle(page_ids)
        page = select(RawRecipePage.url, RawRecipePage.recipe).where(*without_draft)
        for page_id in page_ids:
            async with self._engine.connect() as connection:
                row = (await connection.execute(page.where(RawRecipePage.id == page_id))).one_or_none()
            if row is not None:
                yield RawRecipe(page_id=page_id, url=row.url, recipe=row.recipe)

    async def add_draft(self, page_id: int, draft: RecipeDraft, *, model: str) -> bool:
        """새로 넣었으면 True, 그 원본의 초안이 이미 있으면 넣지 않고 False."""
        statement = (
            insert(RecipeDraftRow)
            .values(raw_page_id=page_id, created_at=datetime.now(UTC), model=model, draft=draft.model_dump(mode="json"))
            .on_conflict_do_nothing(constraint="uq_recipe_drafts_raw_page")
        )
        async with self._engine.begin() as connection:
            result = await connection.execute(statement)
        return result.rowcount == 1

    async def drafts(self) -> list[RecipeDraft]:
        async with self._engine.connect() as connection:
            rows = await connection.scalars(select(RecipeDraftRow.draft).order_by(RecipeDraftRow.id))
            return [RecipeDraft.model_validate(row) for row in rows]

    async def suggestions(self) -> list[SuggestedName]:
        query = select(UnmatchedName.name, UnmatchedName.name_key, UnmatchedName.suggestion).order_by(UnmatchedName.id)
        async with self._engine.connect() as connection:
            return [SuggestedName.model_validate(row._asdict()) for row in await connection.execute(query)]

    async def add_suggestions(self, names: Sequence[SuggestedName], *, model: str) -> int:
        """새로 넣은 줄 수를 돌려준다. 이미 제안이 있는 이름은 그대로 둔다."""
        if not names:
            return 0
        now = datetime.now(UTC)
        statement = (
            insert(UnmatchedName)
            .values([{**name.model_dump(mode="json"), "model": model, "suggested_at": now} for name in names])
            .on_conflict_do_nothing(constraint="uq_unmatched_names_key")
        )
        async with self._engine.begin() as connection:
            result = await connection.execute(statement)
        return result.rowcount
