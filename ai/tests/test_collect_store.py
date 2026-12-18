import asyncio
from datetime import UTC, datetime

import pytest
from alembic import command
from alembic.config import Config
from fake_site import FakeWeb, SleepRecorder, fake_recipe, html, recipe_url, site_routes
from sqlalchemy import URL, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from naengo_ai.collect.collector import CollectResult, collect
from naengo_ai.collect.http import PoliteClient, new_http_client
from naengo_ai.collect.sites import TenThousandRecipe
from naengo_ai.collect.store import FetchedPage, PageStatus, PostgresPageStore

SITE = TenThousandRecipe()
NOW = datetime(2026, 12, 1, tzinfo=UTC)


def page(recipe_id: str, status: PageStatus, recipe: dict | None) -> FetchedPage:
    return FetchedPage(
        source=SITE.name,
        source_recipe_id=recipe_id,
        url=recipe_url(recipe_id),
        fetched_at=NOW,
        status=status,
        recipe=recipe,
    )


@pytest.mark.anyio
async def test_저장하면_있다고_답하고_같은_레시피는_다시_넣지_않는다(engine: AsyncEngine):
    store = PostgresPageStore(engine)
    await store.check_ready()

    assert not await store.has(SITE.name, "101")
    assert await store.add(page("101", PageStatus.EXTRACTED, fake_recipe()))
    assert await store.has(SITE.name, "101")
    assert not await store.add(page("101", PageStatus.NO_RECIPE, None))
    assert not await store.has("다른사이트", "101")


@pytest.mark.anyio
async def test_구조_정보는_그대로_jsonb로_남고_없으면_SQL_NULL이다(engine: AsyncEngine):
    store = PostgresPageStore(engine)
    recipe = fake_recipe()
    await store.add(page("101", PageStatus.EXTRACTED, recipe))
    await store.add(page("102", PageStatus.NO_RECIPE, None))
    await store.add(page("103", PageStatus.NOT_FOUND, None))

    async with engine.connect() as connection:
        rows = (
            await connection.execute(
                text(
                    "SELECT source_recipe_id, status, recipe, recipe IS NULL, fetched_at FROM raw_recipe_pages "
                    "ORDER BY source_recipe_id"
                )
            )
        ).all()

    assert [(row[0], row[1], row[3]) for row in rows] == [
        ("101", "extracted", False),
        ("102", "no_recipe", True),
        ("103", "not_found", True),
    ]
    assert rows[0][2] == recipe
    assert rows[0][4] == NOW


@pytest.mark.anyio
async def test_꺼냈다는_줄에_구조_정보가_없으면_DB가_거절한다(engine: AsyncEngine):
    with pytest.raises(IntegrityError):
        await PostgresPageStore(engine).add(page("101", PageStatus.EXTRACTED, None))


@pytest.mark.anyio
async def test_다시_돌리면_이미_받은_레시피는_요청하지_않는다(engine: AsyncEngine):
    store = PostgresPageStore(engine)

    async def run_once() -> tuple[CollectResult, FakeWeb]:
        web = FakeWeb(site_routes([["102", "101"]], pages={recipe_url("102"): html("", status=404)}))
        async with new_http_client(web.transport()) as http:
            client = PoliteClient(http, sleep=SleepRecorder())
            return await collect(SITE, client, store, limit=5, now=lambda: NOW), web

    first, first_web = await run_once()
    second, second_web = await run_once()

    assert first == CollectResult(last_list_page=1, saved=2, not_found=1, reached_list_end=True)
    assert recipe_url("101") in first_web.urls
    assert second == CollectResult(last_list_page=1, reached_list_end=True)
    assert not [url for url in second_web.urls if url in (recipe_url("101"), recipe_url("102"))]


async def table_exists(url: URL) -> bool:
    engine = create_async_engine(url)
    try:
        async with engine.connect() as connection:
            return await connection.scalar(text("SELECT to_regclass('raw_recipe_pages') IS NOT NULL"))
    finally:
        await engine.dispose()


def test_마이그레이션을_내렸다가_다시_올릴_수_있다(postgres_url: URL, migration_config: Config):
    config = migration_config

    try:
        command.downgrade(config, "base")
        assert not asyncio.run(table_exists(postgres_url))
    finally:
        # 여기서 실패해도 뒤 DB 테스트가 테이블 없이 줄줄이 실패하지 않게 꼭 다시 올린다
        command.upgrade(config, "head")
    assert asyncio.run(table_exists(postgres_url))


def test_모델과_마이그레이션이_같은_테이블을_적는다(migration_config: Config):
    command.check(migration_config)
