import math
from datetime import datetime
from enum import StrEnum
from typing import Any, Protocol

from pydantic import BaseModel
from sqlalchemy import BigInteger, CheckConstraint, DateTime, Identity, Text, UniqueConstraint, select
from sqlalchemy.dialects.postgresql import JSONB, insert
from sqlalchemy.ext.asyncio import AsyncEngine
from sqlalchemy.orm import Mapped, mapped_column

from naengo_ai.db import Base


class PageStatus(StrEnum):
    EXTRACTED = "extracted"  # 구조 정보를 꺼냈다
    NO_RECIPE = "no_recipe"  # 페이지에 레시피 구조 정보가 없다
    NOT_FOUND = "not_found"  # 페이지가 없다(404·410)


class RawRecipePage(Base):
    """받은 레시피 페이지마다 한 줄. 마이그레이션(migrations/versions)과 같게 둔다."""

    __tablename__ = "raw_recipe_pages"
    __table_args__ = (
        UniqueConstraint("source", "source_recipe_id", name="uq_raw_recipe_pages_source_recipe"),
        CheckConstraint("status IN ('extracted', 'no_recipe', 'not_found')", name="ck_raw_recipe_pages_status"),
        CheckConstraint("(status = 'extracted') = (recipe IS NOT NULL)", name="ck_raw_recipe_pages_recipe"),
    )

    id: Mapped[int] = mapped_column(BigInteger, Identity(), primary_key=True)
    source: Mapped[str] = mapped_column(Text)
    source_recipe_id: Mapped[str] = mapped_column(Text)
    url: Mapped[str] = mapped_column(Text)
    fetched_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[str] = mapped_column(Text)
    # None을 JSON null이 아니라 SQL NULL로 넣는다(위 검사 조건이 NULL을 본다)
    recipe: Mapped[dict[str, Any] | None] = mapped_column(JSONB(none_as_null=True))


def jsonb_storable(value: Any) -> bool:
    """Postgres jsonb는 NUL 문자, UTF-8로 바꿀 수 없는 짝 없는 서로게이트(\\ud800 등), NaN·Infinity를 받지 않는다."""
    if isinstance(value, float):
        return math.isfinite(value)
    if isinstance(value, str):
        if "\x00" in value:
            return False
        try:
            value.encode("utf-8")
        except UnicodeEncodeError:
            return False
        return True
    if isinstance(value, dict):
        return all(jsonb_storable(key) and jsonb_storable(item) for key, item in value.items())
    if isinstance(value, list):
        return all(jsonb_storable(item) for item in value)
    return True


class FetchedPage(BaseModel):
    source: str
    source_recipe_id: str
    url: str
    fetched_at: datetime
    status: PageStatus
    recipe: dict[str, Any] | None


class PageStore(Protocol):
    async def has(self, source: str, source_recipe_id: str) -> bool: ...

    async def add(self, page: FetchedPage) -> bool: ...


class PostgresPageStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._engine = engine

    async def check_ready(self) -> None:
        """DB에 붙고 테이블이 있는지 본다. 수집을 시작하기 전에 불러, 사이트에 요청을 보낸 뒤에야 실패하지 않게 한다."""
        async with self._engine.connect() as connection:
            await connection.execute(select(RawRecipePage.id).limit(1))

    async def has(self, source: str, source_recipe_id: str) -> bool:
        query = select(RawRecipePage.id).where(
            RawRecipePage.source == source, RawRecipePage.source_recipe_id == source_recipe_id
        )
        async with self._engine.connect() as connection:
            return await connection.scalar(query) is not None

    async def add(self, page: FetchedPage) -> bool:
        """새로 넣었으면 True, 같은 레시피가 이미 있으면 넣지 않고 False."""
        statement = (
            insert(RawRecipePage)
            .values(
                source=page.source,
                source_recipe_id=page.source_recipe_id,
                url=page.url,
                fetched_at=page.fetched_at,
                status=page.status.value,
                recipe=page.recipe,
            )
            .on_conflict_do_nothing(constraint="uq_raw_recipe_pages_source_recipe")
        )
        async with self._engine.begin() as connection:
            result = await connection.execute(statement)
        return result.rowcount == 1
