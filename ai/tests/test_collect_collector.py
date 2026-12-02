import asyncio
import json
from datetime import UTC, datetime

import httpx2
import pytest
from fake_site import (
    MEDIA_HOSTS,
    MISSING_PAGE,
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

from naengo_ai.collect.collector import MAX_CONSECUTIVE_MISSES, CollectResult, collect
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
            [["102", "103", "101"]],
            pages={
                recipe_url("101"): html(recipe_page(recipe)),
                recipe_url("102"): html("<html><body><p>가짜 안내</p></body></html>"),
                recipe_url("103"): html("", status=404),
            },
        )
    )
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, saved=3, no_recipe=1, not_found=1, reached_list_end=True)
    pages = store.pages
    assert pages[(SITE.name, "101")].status is PageStatus.EXTRACTED
    assert pages[(SITE.name, "101")].recipe == recipe
    assert pages[(SITE.name, "102")].status is PageStatus.NO_RECIPE
    assert pages[(SITE.name, "102")].recipe is None
    assert pages[(SITE.name, "103")].status is PageStatus.NOT_FOUND
    assert pages[(SITE.name, "101")].fetched_at == NOW
    assert web.urls == [ROBOTS_URL, list_url(1), recipe_url("102"), recipe_url("103"), recipe_url("101"), list_url(2)]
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
    assert result.failed == 0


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

    assert result == CollectResult(last_list_page=1, saved=1, failed=3, reached_list_end=True)
    assert not result.ok
    assert list(store.pages) == [(SITE.name, "104")]
    assert f"{TenThousandRecipe.base_url}/index.html" not in web.urls


async def test_읽지_못한_구조_정보는_없다고_저장하지_않고_실패로_센다():
    broken = '<script type="application/ld+json">{"@type": "Recipe", "name": </script>'
    web = FakeWeb(site_routes([["101"]], pages={recipe_url("101"): html(broken)}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, failed=1, reached_list_end=True)
    assert store.pages == {}


async def test_429를_받으면_더_보내지_않고_멈춘다():
    web = FakeWeb(site_routes([["101", "102", "103"]], pages={recipe_url("102"): httpx2.Response(429)}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, saved=1, stopped_by_429=True)
    assert not result.ok
    assert web.urls[-1] == recipe_url("102")


async def test_목록_장에서_429를_받아도_멈춘다():
    routes = site_routes([["101"]])
    routes[list_url(2)] = httpx2.Response(429)
    web = FakeWeb(routes)

    result = await run(web)

    assert result == CollectResult(last_list_page=1, saved=1, stopped_by_429=True)
    assert web.urls[-1] == list_url(2)


async def test_목록_장을_읽지_못하면_멈추고_요약에_알린다():
    routes = site_routes([["101"]])
    routes[list_url(2)] = html("", status=503)
    web = FakeWeb(routes)

    result = await run(web)

    assert result == CollectResult(last_list_page=1, saved=1, stopped_by_list_page=True)
    assert not result.ok
    assert result.summary().endswith("목록 페이지를 읽지 못해 멈췄다")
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
    web = FakeWeb(site_routes([["101", "102", "103", "104"]], pages={recipe_url("102"): html("", status=404)}))

    result = await run(web, limit=3)

    assert result == CollectResult(last_list_page=1, saved=3, not_found=1)
    assert web.urls == [ROBOTS_URL, list_url(1), recipe_url("101"), recipe_url("102"), recipe_url("103")]


async def test_limit을_넘는_줄은_저장하지_않고_다음에_다시_받는다():
    pages = {recipe_url(i): html("", status=404) for i in ("102", "103")}
    web = FakeWeb(site_routes([["101", "102", "103", "104", "105"]], pages=pages))
    store = MemoryStore()

    result = await run(web, store, limit=2)

    assert result == CollectResult(last_list_page=1, saved=2)
    assert result.ok
    assert sorted(recipe_id for _, recipe_id in store.pages) == ["101", "104"]
    assert recipe_url("105") not in web.urls


async def test_뒤에_구조_정보를_꺼낸_페이지가_없으면_구조_정보_없음_줄은_저장하지_않는다():
    no_recipe = html("<html><body><p>가짜 안내</p></body></html>")
    web = FakeWeb(site_routes([["101", "102"]], pages={recipe_url("102"): no_recipe}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, saved=1, reached_list_end=True)
    assert not result.ok
    assert "목록 끝에 닿았다" in result.summary()
    assert list(store.pages) == [(SITE.name, "101")]


async def test_요약에_수와_429_여부가_나온다():
    result = CollectResult(saved=5, no_recipe=1, not_found=2, failed=1, stopped_by_429=True)

    assert result.summary() == (
        "새로 저장한 페이지 5개(구조 정보 없음 1개, 404 2개), 실패 1개 — 429(요청이 너무 많음)를 받아 멈췄다"
    )


async def test_레시피_페이지가_잇달아_실패하면_멈춘다():
    ids = [str(100 + n) for n in range(MAX_CONSECUTIVE_MISSES + 2)]
    web = FakeWeb(site_routes([ids], pages={recipe_url(i): html("", status=403) for i in ids}))

    result = await run(web)

    assert result == CollectResult(last_list_page=1, failed=MAX_CONSECUTIVE_MISSES, stopped_by_misses=True)
    assert not result.ok
    assert recipe_url(ids[MAX_CONSECUTIVE_MISSES]) not in web.urls
    assert result.summary().endswith(f"{MAX_CONSECUTIVE_MISSES}번 잇달아 나와 멈췄다")


async def test_차단_안내처럼_구조_정보_없는_페이지가_잇달아_오면_멈춘다():
    ids = [str(100 + n) for n in range(MAX_CONSECUTIVE_MISSES + 2)]
    blocked = html("<html><body><p>가짜 접근 제한 안내</p></body></html>")
    store = MemoryStore()
    web = FakeWeb(site_routes([ids], pages={recipe_url(i): blocked for i in ids}))

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, stopped_by_misses=True)
    assert not result.ok
    assert store.pages == {}
    assert recipe_url(ids[MAX_CONSECUTIVE_MISSES]) not in web.urls


async def test_사이에_구조_정보를_꺼낸_페이지가_있으면_처음부터_센다():
    first = [str(100 + n) for n in range(MAX_CONSECUTIVE_MISSES - 1)]
    second = [str(200 + n) for n in range(MAX_CONSECUTIVE_MISSES - 1)]
    pages = {recipe_url(i): html("", status=500) for i in first}
    pages |= {recipe_url(i): html("", status=404) for i in second}
    web = FakeWeb(site_routes([[*first, "150", *second, "160"]], pages=pages))

    result = await run(web)

    assert result == CollectResult(
        last_list_page=1,
        saved=MAX_CONSECUTIVE_MISSES + 1,
        not_found=MAX_CONSECUTIVE_MISSES - 1,
        failed=MAX_CONSECUTIVE_MISSES - 1,
        reached_list_end=True,
    )


@pytest.mark.parametrize(
    "bad",
    ["가짜\x00설명", "가짜\ud800설명", float("nan"), float("inf")],
    ids=["NUL", "짝 없는 서로게이트", "NaN", "Infinity"],
)
async def test_jsonb가_받지_않는_구조_정보는_저장하지_않고_실패로_센다(bad):
    # 실제 페이지에서는 JSON 안의 \u0000·\ud800 이스케이프로 들어온다
    block = json.dumps({**fake_recipe(), "description": bad})
    web = FakeWeb(site_routes([["101", "102"]], pages={recipe_url("101"): html(page_with_json_ld(block))}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, saved=1, failed=1, reached_list_end=True)
    assert list(store.pages) == [(SITE.name, "102")]


async def test_저장하다_예외가_나면_그때까지의_요약을_로그에_남기고_예외는_그대로_낸다(caplog):
    class BrokenStore(MemoryStore):
        async def add(self, page: FetchedPage) -> bool:
            if page.source_recipe_id == "102":
                raise RuntimeError("가짜 DB 오류")
            return await super().add(page)

    web = FakeWeb(site_routes([["101", "102"]]))

    with pytest.raises(RuntimeError, match="가짜 DB 오류"):
        await run(web, BrokenStore())
    assert "그때까지: 새로 저장한 페이지 1개" in caplog.text


async def test_robots_txt의_와일드카드_규칙과_소수_crawl_delay를_따른다():
    sleep = SleepRecorder()
    robots = "User-agent: *\nDisallow: /*/102$\nCrawl-delay: 2.5\n"
    web = FakeWeb(site_routes([["101", "102", "103"]], robots=robots))

    await run(web, sleep=sleep)

    assert recipe_url("102") not in web.urls
    assert recipe_url("103") in web.urls
    assert sleep.seconds
    assert all(seconds == 2.5 for seconds in sleep.seconds)


@pytest.mark.parametrize(
    "stop_route",
    [httpx2.Response(429), html("", status=503)],
    ids=["429", "목록 장 실패"],
)
async def test_멈추면_아직_저장하지_않은_구조_정보_없음_404_줄은_버린다(stop_route):
    no_recipe = html("<html><body><p>가짜 안내</p></body></html>")
    pages = {recipe_url("101"): no_recipe, recipe_url("102"): html("", status=404)}
    routes = site_routes([["101", "102"]], pages=pages)
    routes[list_url(2)] = stop_route
    store = MemoryStore()

    result = await run(FakeWeb(routes), store)

    assert result.saved == 0
    assert result.stopped
    assert store.pages == {}


async def test_구조_정보를_읽다_예상_못_한_예외가_나도_그_페이지만_실패로_센다(monkeypatch):
    import naengo_ai.collect.collector as collector

    real = collector.find_recipe

    def flaky(html_text: str) -> dict | None:
        if "가짜 레시피 101" in html_text:
            raise RuntimeError("가짜 파서 오류")
        return real(html_text)

    monkeypatch.setattr(collector, "find_recipe", flaky)
    store = MemoryStore()

    result = await run(FakeWeb(site_routes([["101", "102"]])), store)

    assert result == CollectResult(last_list_page=1, saved=1, failed=1, reached_list_end=True)
    assert list(store.pages) == [(SITE.name, "102")]


def test_요약에_목록을_몇_장까지_봤는지_나온다():
    assert CollectResult(saved=3, last_list_page=7).summary() == (
        "새로 저장한 페이지 3개(구조 정보 없음 0개, 404 0개), 실패 0개, 목록은 7장까지 봤다"
    )


async def test_아주_깊게_중첩된_구조_정보는_저장하지_않고_실패로_센다():
    nested: list = []
    for _ in range(2000):
        nested = [nested]
    block = json.dumps({**fake_recipe(), "recipeInstructions": "__N__"}).replace('"__N__"', json.dumps(nested))
    web = FakeWeb(site_routes([["101", "102"]], pages={recipe_url("101"): html(page_with_json_ld(block))}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, saved=1, failed=1, reached_list_end=True)
    assert list(store.pages) == [(SITE.name, "102")]


async def test_잇단_실패로_멈추면_건너뛸_목록_장과_저장하지_않은_주소를_로그로_알린다(caplog):
    ids = [str(100 + n) for n in range(MAX_CONSECUTIVE_MISSES)]
    pages = {recipe_url(i): html("", status=404) for i in ids}
    routes = site_routes([["90"], ids], pages=pages)

    await run(FakeWeb(routes))

    assert "--start-page 3" in caplog.text
    assert recipe_url(ids[0]) in caplog.text


async def test_robots_txt가_레시피를_잇달아_막으면_멈춘다():
    ids = [str(100 + n) for n in range(MAX_CONSECUTIVE_MISSES + 2)]
    web = FakeWeb(site_routes([ids], robots="User-agent: *\nDisallow: /recipe/1\n"))

    result = await run(web)

    assert result == CollectResult(last_list_page=1, stopped_by_misses=True)
    assert not [url for url in web.urls if url.startswith(f"{TenThousandRecipe.base_url}/recipe/1")]


async def test_robots_txt의_request_rate를_따른다():
    sleep = SleepRecorder()
    web = FakeWeb(site_routes([["101"]], robots="User-agent: *\nRequest-rate: 1/5s\n"))

    await run(web, sleep=sleep)

    assert sleep.seconds
    assert all(seconds == 5.0 for seconds in sleep.seconds)


@pytest.mark.parametrize("robots", ["User-agent: *\nCrawl-delay: 86400\n", "User-agent: *\nRequest-rate: 1/1h\n"])
async def test_robots_txt가_터무니없이_긴_간격을_요구하면_요청하지_않고_멈춘다(robots):
    web = FakeWeb(site_routes([["101"]], robots=robots))

    with pytest.raises(RobotsUnavailable):
        await run(web)
    assert web.urls == [ROBOTS_URL]


async def test_사이트가_없다고_알린_레시피는_잇달아_나와도_저장하고_멈추지_않는다():
    missing = [str(100 + n) for n in range(MAX_CONSECUTIVE_MISSES + 2)]
    routes = site_routes([[*missing, "200"]], pages={recipe_url(i): html(MISSING_PAGE) for i in missing})
    store = MemoryStore()

    result = await run(FakeWeb(routes), store)
    again_web = FakeWeb(routes)
    again = await run(again_web, store)

    assert result == CollectResult(
        last_list_page=1, saved=len(missing) + 1, no_recipe=len(missing), reached_list_end=True
    )
    assert store.pages[(SITE.name, missing[0])].status is PageStatus.NO_RECIPE
    assert again == CollectResult(last_list_page=1, reached_list_end=True)
    assert again_web.urls == [ROBOTS_URL, list_url(1), list_url(2)]


async def test_사이트가_없다고_알린_레시피는_잇단_셈을_끊지도_않는다():
    blocked = [str(100 + n) for n in range(MAX_CONSECUTIVE_MISSES)]
    ids = [*blocked[:2], "150", *blocked[2:], "200"]
    pages = {recipe_url(i): html("<html><body><p>가짜 접근 제한 안내</p></body></html>") for i in blocked}
    web = FakeWeb(site_routes([ids], pages=pages | {recipe_url("150"): html(MISSING_PAGE)}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, saved=1, no_recipe=1, stopped_by_misses=True)
    assert list(store.pages) == [(SITE.name, "150")]
    assert recipe_url("200") not in web.urls


async def test_없다고_알린_레시피도_limit에_들어간다():
    pages = {recipe_url(i): html(MISSING_PAGE) for i in ("101", "102", "103")}
    web = FakeWeb(site_routes([["101", "102", "103"]], pages=pages))

    result = await run(web, limit=2)

    assert result == CollectResult(last_list_page=1, saved=2, no_recipe=2)
    assert recipe_url("103") not in web.urls


@pytest.mark.parametrize(
    "body",
    [b"\xef\xbb\xbfUser-agent: *\nDisallow: /recipe/1\n", b"User-agent: *\r\nDisallow: /recipe/1\r\n"],
    ids=["BOM", "CRLF"],
)
async def test_robots_txt에_BOM이나_CRLF가_있어도_규칙을_지킨다(body):
    routes = site_routes([["101", "200"]])
    routes[ROBOTS_URL] = httpx2.Response(200, content=body)
    web = FakeWeb(routes)

    await run(web)

    assert recipe_url("101") not in web.urls
    assert recipe_url("200") in web.urls


@pytest.mark.parametrize(
    "body",
    [
        "\n<!doctype html><html><body>가짜 점검 안내</body></html>",
        "Access denied",
        "Access denied\nHost: www.10000recipe.com\nIP: 192.0.2.1",
        "Sitemap: 점검 중",
        '{"error": "blocked"}',
        "<p>Disallow: /</p>",
    ],
)
async def test_robots_txt_자리에_다른_내용이_오면_요청하지_않고_멈춘다(body):
    routes = site_routes([["101"]])
    routes[ROBOTS_URL] = html(body)
    web = FakeWeb(routes)

    with pytest.raises(RobotsUnavailable):
        await run(web)
    assert web.urls == [ROBOTS_URL]


async def test_사람이_정한_긴_간격은_robots_txt_상한과_상관없다():
    sleep = SleepRecorder()
    async with new_http_client(FakeWeb(site_routes([["101"]])).transport()) as http:
        client = PoliteClient(http, min_delay=90, max_delay=90, sleep=sleep)
        result = await collect(SITE, client, MemoryStore(), limit=5, now=lambda: NOW)

    assert result.saved == 1
    assert set(sleep.seconds) == {90}


def page_bytes(content: bytes, content_type: str = "text/html") -> httpx2.Response:
    return httpx2.Response(200, content=content, headers={"Content-Type": content_type})


@pytest.mark.parametrize("charset", ["idna", "base64", "unknown-charset", "euc-kr"])
async def test_헤더의_문자셋과_상관없이_UTF_8로_읽는다(charset):
    page = page_bytes(recipe_page(fake_recipe()).encode(), f"text/html; charset={charset}")
    store = MemoryStore()

    await run(FakeWeb(site_routes([["101"]], pages={recipe_url("101"): page})), store)

    assert store.pages[(SITE.name, "101")].recipe == fake_recipe()


async def test_UTF_8_BOM이_있어도_읽는다():
    page = page_bytes(("\ufeff" + recipe_page(fake_recipe())).encode())
    store = MemoryStore()

    await run(FakeWeb(site_routes([["101"]], pages={recipe_url("101"): page})), store)

    assert store.pages[(SITE.name, "101")].recipe == fake_recipe()


async def test_구조_정보_밖의_깨진_바이트는_상관없다():
    page = page_bytes(recipe_page(fake_recipe()).encode() + b"\xff")
    store = MemoryStore()

    result = await run(FakeWeb(site_routes([["101"]], pages={recipe_url("101"): page})), store)

    assert result.failed == 0
    assert store.pages[(SITE.name, "101")].recipe == fake_recipe()


@pytest.mark.parametrize("encoding", ["euc-kr", "utf-16"])
async def test_UTF_8이_아닌_페이지는_저장하지_않고_실패로_센다(encoding):
    page = page_bytes(recipe_page(fake_recipe()).encode(encoding))
    store = MemoryStore()

    result = await run(FakeWeb(site_routes([["101", "102"]], pages={recipe_url("101"): page})), store)

    assert result == CollectResult(last_list_page=1, saved=1, failed=1, reached_list_end=True)
    assert list(store.pages) == [(SITE.name, "102")]


async def test_주소_오류도_그_페이지만_실패로_센다():
    web = FakeWeb(site_routes([["101", "102"]], pages={recipe_url("101"): httpx2.InvalidURL("가짜 주소 오류")}))

    result = await run(web)

    assert result == CollectResult(last_list_page=1, saved=1, failed=1, reached_list_end=True)


@pytest.mark.parametrize("body", ["", "# 주석뿐인 파일\n"])
async def test_규칙이_없는_robots_txt는_막는_곳이_없는_것으로_본다(body):
    result = await run(FakeWeb(site_routes([["101"]], robots=body)))

    assert result.saved == 1


async def test_도중에_취소해도_그때까지의_요약을_남긴다(caplog):
    reached = asyncio.Event()

    class HangingStore(MemoryStore):
        async def has(self, source: str, source_recipe_id: str) -> bool:
            if source_recipe_id == "102":
                reached.set()
                await asyncio.Event().wait()
            return await super().has(source, source_recipe_id)

    task = asyncio.create_task(run(FakeWeb(site_routes([["101", "102"]])), HangingStore()))
    await reached.wait()
    task.cancel()

    with pytest.raises(asyncio.CancelledError):
        await task
    assert "새로 저장한 페이지 1개" in caplog.text
    assert "목록은 1장까지 봤다" in caplog.text


async def test_흩어진_실패는_다시_돌려도_잇단_실패가_되지_않는다():
    ids = [str(1000 + n) for n in range(50)]
    bad = ids[::9][:MAX_CONSECUTIVE_MISSES]
    pages = {recipe_url(i): html('<script type="application/ld+json">{"@type": "Recipe", </script>') for i in bad}
    store = MemoryStore()

    first = await run(FakeWeb(site_routes([ids], pages=pages)), store)
    again = await run(FakeWeb(site_routes([ids, ["2000", "2001"]], pages=pages)), store)

    assert first == CollectResult(last_list_page=1, saved=45, failed=5, reached_list_end=True)
    assert again == CollectResult(last_list_page=2, saved=2, failed=5, reached_list_end=True)


async def test_구조_정보를_꺼낸_줄을_먼저_저장한다():
    web = FakeWeb(site_routes([["101", "102"]], pages={recipe_url("101"): html("", status=404)}))
    store = MemoryStore()

    result = await run(web, store, limit=1)

    assert result == CollectResult(last_list_page=1, saved=1)
    assert list(store.pages) == [(SITE.name, "102")]


async def test_저장한_레시피_사이사이로_온_차단_안내는_저장하지_않는다():
    new = [str(1000 + n) for n in range(12)]
    stored = [str(2000 + n) for n in range(12)]
    ids = [recipe_id for pair in zip(new, stored, strict=True) for recipe_id in pair]
    blocked = html("<html><body><p>가짜 접근 제한 안내</p></body></html>")
    web = FakeWeb(site_routes([[*ids, "3000"]], pages={recipe_url(i): blocked for i in new}))
    store = MemoryStore([saved_page(i) for i in stored])

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, saved=1, reached_list_end=True)
    assert not await store.has(SITE.name, new[0])
    assert await store.has(SITE.name, "3000")


async def test_410도_없는_페이지로_저장한다():
    web = FakeWeb(site_routes([["101", "102"]], pages={recipe_url("101"): html("", status=410)}))

    result = await run(web)

    assert result == CollectResult(last_list_page=1, saved=2, not_found=1, reached_list_end=True)


@pytest.mark.parametrize(
    "agent",
    [
        "NaengoBot",
        "naengobot",
        "NaengoBot/1.0",
        "NaengoBot/1.0 (recipe)",
        "NaengoBot, OtherBot",
        "OtherBot,NaengoBot/2 # 주석",
    ],
)
async def test_robots_txt의_이름을_어떻게_적어도_규칙을_지킨다(agent):
    robots = f"User-agent: *\nDisallow: /admin/\n\nUser-agent: {agent}\nDisallow: /recipe/102\n"
    web = FakeWeb(site_routes([["101", "102", "103"]], robots=robots))

    await run(web)

    assert recipe_url("102") not in web.urls
    assert recipe_url("103") in web.urls


async def test_다른_봇의_규칙은_따르지_않는다():
    robots = "User-agent: dotbot\nDisallow: /\n\nUser-agent: *\nDisallow: /admin/\n"
    web = FakeWeb(site_routes([["101"]], robots=robots))

    await run(web)

    assert recipe_url("101") in web.urls


async def test_robots_txt가_방문_시간대를_정하면_요청하지_않고_멈춘다():
    web = FakeWeb(site_routes([["101"]], robots="User-agent: *\nVisit-time: 0200-0500\n"))

    with pytest.raises(RobotsUnavailable):
        await run(web)
    assert web.urls == [ROBOTS_URL]
