import json
from datetime import UTC, datetime

import httpx2
import pytest
from fake_site import (
    MEDIA_HOSTS,
    ROBOTS,
    ROBOTS_URL,
    FakeWeb,
    MemoryStore,
    SleepRecorder,
    fake_recipe,
    html,
    list_url,
    page_with_json_ld,
    recipe_page,
    recipe_url,
    site_routes,
)

from naengo_ai.collect.collector import MAX_CONSECUTIVE_FAILURES, CollectResult, collect
from naengo_ai.collect.http import USER_AGENT, PoliteClient, RobotsUnavailable, new_http_client
from naengo_ai.collect.sites import TenThousandRecipe
from naengo_ai.collect.store import FetchedPage, PageStatus

pytestmark = pytest.mark.anyio

SITE = TenThousandRecipe()
NOW = datetime(2026, 12, 1, tzinfo=UTC)


async def run(
    web: FakeWeb, store: MemoryStore | None = None, *, limit: int = 100, sleep: SleepRecorder | None = None
) -> CollectResult:
    async with new_http_client(web.transport()) as http:
        client = PoliteClient(http, sleep=sleep or SleepRecorder())
        return await collect(SITE, client, store or MemoryStore(), limit=limit, now=lambda: NOW)


def saved_page(recipe_id: str) -> FetchedPage:
    return FetchedPage(
        source=SITE.name,
        source_recipe_id=recipe_id,
        url=recipe_url(recipe_id),
        fetched_at=NOW,
        status=PageStatus.EXTRACTED,
        recipe=fake_recipe(),
    )


@pytest.mark.parametrize(
    "route",
    [httpx2.Response(500), httpx2.Response(404), httpx2.Response(429), httpx2.ConnectError("가짜 연결 실패")],
    ids=["5xx", "404", "429", "연결 실패"],
)
async def test_robots_txt를_받지_못하면_페이지를_하나도_요청하지_않고_멈춘다(route):
    web = FakeWeb({ROBOTS_URL: route})

    with pytest.raises(RobotsUnavailable):
        await run(web)
    assert web.urls == [ROBOTS_URL]


async def test_받은_페이지를_상태별로_저장하고_사진_영상은_요청하지_않는다():
    recipe = fake_recipe()
    web = FakeWeb(
        site_routes(
            [["101", "102", "103"]],
            pages={
                recipe_url("101"): html(recipe_page(recipe)),
                recipe_url("102"): html("<script>alert('레시피 정보가 없습니다.');</script>"),
                recipe_url("103"): html("", status=404),
            },
        )
    )
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(saved=3, no_recipe=1, not_found=1)
    assert result.ok
    pages = store.pages
    assert pages[(SITE.name, "101")].status is PageStatus.EXTRACTED
    assert pages[(SITE.name, "101")].recipe == recipe
    assert pages[(SITE.name, "102")].status is PageStatus.NO_RECIPE
    assert pages[(SITE.name, "102")].recipe is None
    assert pages[(SITE.name, "103")].status is PageStatus.NOT_FOUND
    assert pages[(SITE.name, "101")].fetched_at == NOW
    assert web.urls == [ROBOTS_URL, list_url(1), recipe_url("101"), recipe_url("102"), recipe_url("103"), list_url(2)]
    assert not [url for url in web.urls if any(host in url for host in MEDIA_HOSTS)]
    assert {request.headers["User-Agent"] for request in web.requests} == {USER_AGENT}


async def test_요청_사이마다_1초_이상_쉰다():
    sleep = SleepRecorder()
    web = FakeWeb(site_routes([["101", "102"], ["103"]]))

    await run(web, sleep=sleep)

    assert len(sleep.seconds) == len(web.urls) - 1
    assert all(1.0 <= seconds <= 2.0 for seconds in sleep.seconds)


async def test_robots_txt의_crawl_delay가_더_길면_그만큼_쉰다():
    sleep = SleepRecorder()
    web = FakeWeb(site_routes([["101"]], robots="User-agent: *\nCrawl-delay: 5\n"))

    await run(web, sleep=sleep)

    assert sleep.seconds
    assert all(seconds == 5.0 for seconds in sleep.seconds)


async def test_간격을_1초_아래로_줄일_수_없다():
    async with new_http_client() as http:
        for min_delay, max_delay in [(0.5, 2.0), (float("nan"), 2.0), (1.0, float("inf"))]:
            with pytest.raises(ValueError):
                PoliteClient(http, min_delay=min_delay, max_delay=max_delay)


async def test_robots_txt가_막은_레시피는_요청하지_않는다():
    robots = ROBOTS + "\nUser-agent: NaengoBot\nDisallow: /recipe/102\n"
    web = FakeWeb(site_routes([["101", "102", "103"]], robots=robots))
    store = MemoryStore()

    result = await run(web, store)

    assert recipe_url("102") not in web.urls
    assert sorted(recipe_id for _, recipe_id in store.pages) == ["101", "103"]
    assert result.ok


async def test_페이지_하나가_실패해도_다음으로_넘어가고_실패는_종료_코드로_알린다():
    web = FakeWeb(
        site_routes(
            [["101", "102", "103", "104"]],
            pages={
                recipe_url("101"): html("", status=500),
                recipe_url("102"): httpx2.ReadTimeout("가짜 시간 초과"),
                recipe_url("103"): httpx2.Response(302, headers={"Location": "/index.html"}),
            },
        )
    )
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(saved=1, failed=3)
    assert not result.ok
    assert list(store.pages) == [(SITE.name, "104")]
    assert f"{TenThousandRecipe.base_url}/index.html" not in web.urls


async def test_읽지_못한_구조_정보는_없다고_저장하지_않고_실패로_센다():
    broken = '<script type="application/ld+json">{"@type": "Recipe", "name": </script>'
    web = FakeWeb(site_routes([["101"]], pages={recipe_url("101"): html(broken)}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(failed=1)
    assert store.pages == {}


async def test_429를_받으면_더_보내지_않고_멈춘다():
    web = FakeWeb(site_routes([["101", "102", "103"]], pages={recipe_url("102"): httpx2.Response(429)}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(saved=1, stopped_by_429=True)
    assert not result.ok
    assert web.urls[-1] == recipe_url("102")


async def test_목록_장에서_429를_받아도_멈춘다():
    routes = site_routes([["101"]])
    routes[list_url(2)] = httpx2.Response(429)
    web = FakeWeb(routes)

    result = await run(web)

    assert result == CollectResult(saved=1, stopped_by_429=True)
    assert web.urls[-1] == list_url(2)


async def test_목록_장을_읽지_못하면_실패로_세고_멈춘다():
    routes = site_routes([["101"]])
    routes[list_url(2)] = html("", status=503)
    web = FakeWeb(routes)

    result = await run(web)

    assert result == CollectResult(saved=1, failed=1)
    assert web.urls[-1] == list_url(2)


async def test_이미_저장한_레시피는_다시_요청하지_않는다():
    web = FakeWeb(site_routes([["101", "102"]]))
    store = MemoryStore([saved_page("101")])

    result = await run(web, store)

    assert result.saved == 1
    assert recipe_url("101") not in web.urls
    assert recipe_url("102") in web.urls


async def test_여러_장에_겹쳐_나온_레시피는_한_번만_요청한다():
    web = FakeWeb(site_routes([["101", "102"], ["102", "103"]]))

    result = await run(web)

    assert result.saved == 3
    assert web.urls.count(recipe_url("102")) == 1


async def test_limit만큼_저장하면_다음_페이지를_요청하지_않는다():
    web = FakeWeb(site_routes([["101", "102", "103"]], pages={recipe_url("102"): html("", status=404)}))

    result = await run(web, limit=2)

    assert result == CollectResult(saved=2, not_found=1)
    assert web.urls == [ROBOTS_URL, list_url(1), recipe_url("101"), recipe_url("102")]


async def test_요약에_수와_429_여부가_나온다():
    result = CollectResult(saved=5, no_recipe=1, not_found=2, failed=1, stopped_by_429=True)

    assert result.summary() == (
        "새로 저장한 페이지 5개(구조 정보 없음 1개, 404 2개), 실패 1개 — 429(요청이 너무 많음)를 받아 멈췄다"
    )


async def test_레시피_페이지가_잇달아_실패하면_멈춘다():
    ids = [str(100 + n) for n in range(MAX_CONSECUTIVE_FAILURES + 2)]
    web = FakeWeb(site_routes([ids], pages={recipe_url(i): html("", status=403) for i in ids}))

    result = await run(web)

    assert result == CollectResult(failed=MAX_CONSECUTIVE_FAILURES, stopped_by_failures=True)
    assert not result.ok
    assert recipe_url(ids[MAX_CONSECUTIVE_FAILURES]) not in web.urls
    assert result.summary().endswith(f"{MAX_CONSECUTIVE_FAILURES}번 잇달아 실패해 멈췄다")


async def test_사이에_성공이_있으면_잇단_실패를_처음부터_센다():
    failing = [str(100 + n) for n in range(MAX_CONSECUTIVE_FAILURES - 1)]
    more = [str(200 + n) for n in range(MAX_CONSECUTIVE_FAILURES - 1)]
    pages = {recipe_url(i): html("", status=500) for i in [*failing, *more]}
    web = FakeWeb(site_routes([[*failing, "150", *more]], pages=pages))

    result = await run(web)

    assert result == CollectResult(saved=1, failed=2 * (MAX_CONSECUTIVE_FAILURES - 1))


@pytest.mark.parametrize("bad", ["가짜\x00설명", "가짜\ud800설명"], ids=["NUL", "짝 없는 서로게이트"])
async def test_jsonb가_받지_않는_구조_정보는_저장하지_않고_실패로_센다(bad):
    # 실제 페이지에서는 JSON 안의 \u0000·\ud800 이스케이프로 들어온다
    block = json.dumps({**fake_recipe(), "description": bad})
    web = FakeWeb(site_routes([["101", "102"]], pages={recipe_url("101"): html(page_with_json_ld(block))}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(saved=1, failed=1)
    assert list(store.pages) == [(SITE.name, "102")]
