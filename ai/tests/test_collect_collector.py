import asyncio
import gzip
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

from naengo_ai.collect import http as collect_http
from naengo_ai.collect.collector import (
    MAX_FAILURES_SINCE_EXTRACTED,
    MAX_MISSES_SINCE_EXTRACTED,
    CollectResult,
    collect,
)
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
                recipe_url("102"): html("<html><body><p>가짜 안내</p></body></html>"),
                recipe_url("103"): html("", status=404),
            },
        )
    )
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(
        last_list_page=1, saved=3, no_recipe=1, not_found=1, reached_list_end=True, trailing_misses=2
    )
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


async def test_최소_간격만_길게_주면_최대_간격도_그만큼_늘린다():
    sleep = SleepRecorder()
    web = FakeWeb(site_routes([["101"]]))

    async with new_http_client(web.transport()) as http:
        client = PoliteClient(http, min_delay=3, sleep=sleep)
        await collect(SITE, client, MemoryStore(), limit=100, now=lambda: NOW)

    assert sleep.seconds
    assert all(seconds == 3.0 for seconds in sleep.seconds)


async def test_상한보다_큰_본문은_저장하지_않고_실패로_센다(monkeypatch):
    monkeypatch.setattr(collect_http, "MAX_BODY_BYTES", 2000)
    web = FakeWeb(site_routes([["101", "102"]], pages={recipe_url("101"): html("가" * 1000)}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, saved=1, failed=1, reached_list_end=True)
    assert list(store.pages) == [(SITE.name, "102")]


async def test_압축해_보낸_본문은_한_번만_풀어_읽는다():
    recipe = fake_recipe()
    body = gzip.compress(recipe_page(recipe).encode())
    page = httpx2.Response(200, headers={"Content-Encoding": "gzip"}, content=body)
    store = MemoryStore()

    await run(FakeWeb(site_routes([["101"]], pages={recipe_url("101"): page})), store)

    assert store.pages[(SITE.name, "101")].recipe == recipe


@pytest.mark.parametrize("name", ["Bot", "engoBot"])
async def test_우리_이름의_중간이나_끝만_적힌_묶음은_따르지_않는다(name):
    robots = ROBOTS + f"\nUser-agent: {name}\nDisallow: /\n"
    store = MemoryStore()

    result = await run(FakeWeb(site_routes([["101"]], robots=robots)), store)

    assert result.saved == 1
    assert list(store.pages) == [(SITE.name, "101")]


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


@pytest.mark.parametrize("status", [429, 503])
async def test_429나_503을_받으면_더_보내지_않고_멈춘다(status):
    web = FakeWeb(site_routes([["101", "102", "103"]], pages={recipe_url("102"): httpx2.Response(status)}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, saved=1, stopped_by_busy=True)
    assert not result.ok
    assert web.urls[-1] == recipe_url("102")


@pytest.mark.parametrize("status", [429, 503])
async def test_목록_장에서_429나_503을_받아도_멈춘다(status):
    routes = site_routes([["101"]])
    routes[list_url(2)] = httpx2.Response(status)
    web = FakeWeb(routes)

    result = await run(web)

    assert result == CollectResult(last_list_page=1, saved=1, stopped_by_busy=True)
    assert web.urls[-1] == list_url(2)


async def test_목록_장을_읽지_못하면_멈추고_요약에_알린다():
    routes = site_routes([["101"]])
    routes[list_url(2)] = html("", status=500)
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


async def test_요약에_수와_429_503_여부가_나온다():
    result = CollectResult(saved=5, no_recipe=1, not_found=2, failed=1, stopped_by_busy=True)

    assert result.summary() == (
        "새로 저장한 페이지 5개(구조 정보 없음 1개, 404·410 2개), 실패 1개 — 사이트가 429(요청이 너무 많음)나 "
        "503(일시적으로 처리 불가)을 돌려줘 멈췄다"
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
        "새로 저장한 페이지 3개(구조 정보 없음 0개, 404·410 0개), 실패 0개, 목록은 7장까지 봤다"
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


@pytest.mark.parametrize(
    "body",
    [
        b"\xef\xbb\xbfUser-agent: *\nDisallow: /recipe/1\n",
        b"User-agent: *\r\nDisallow: /recipe/1\r\n",
        b"User-agent: *\rDisallow: /recipe/1\r",
        b"# top\n\tUser-Agent : * # all\n  DISALLOW:/recipe/1  \n\nSitemap: https://www.10000recipe.com/sitemap.xml",
    ],
    ids=["BOM", "CRLF", "CR", "공백·주석·대소문자"],
)
async def test_robots_txt를_어떻게_적어도_규칙을_지킨다(body):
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
        "Access denied\nUser-Agent: NaengoBot",
        "Sitemap: 점검 중",
        "Disallow: /",
        "\x00User-agent: *\nDisallow: /",
        "Crawl-delay: 10\nUser-agent: *\nDisallow: /admin/",
        "User-agent: # all\nDisallow: /",
        "User-agent: *\nDisallow: /a\n\nUser-agent:\nDisallow: /",
        "User-agent: N/A\nAllow: /\n\nUser-agent: *\nDisallow: /",
        "User-agent: Naengo\nAllow: /\n\nUser-agent: *\nDisallow: /",
        "User-agent: NaengoBot/1.0\nDisallow: /\n\nUser-agent: *\nAllow: /",
        "User-agent: NaengoBot, OtherBot\nDisallow: /",
        "User agent: *\nDisallow: /",
        "User-agent: *\nDisallow: recipe/",
        "User-agent: *\nDisallow: /a b",
        "User-agent: *\nDissalow: /",
        "User-agent: *\nCrawl-delay: 120s",
        "User-agent: *\nCrawl-delay: 5,5",
        "User-agent: *\nCrawl-delay: ５",
        "User-agent: *\nRequest-rate: 1/5x",
        "User-agent: *\nRequest-rate: 0/5",
        "User-agent: *\nVisit-time: 0200-0500",
        "User-agent: *\nDisallow: /레시피",
        "User-agent: *\nCrawl-delay: 10\nUser-agent: *\nCrawl-delay: 1",
        "User-agent: *\nCrawl-delay: 10\nDisallow: /a\ncrawl-delay: 1",
        "User-agent: *\nRequest-rate: 1/1m\nRequest-rate: 5/1",
        "User-agent: *\nUser-agent: NaengoBot\nCrawl-delay: 10\n\nUser-agent: NaengoBot\nCrawl-delay: 1",
        "User-agent: *\nCrawl-delay: " + "9" * 400,
        "User-agent: *\nRequest-rate: 1/" + "9" * 400,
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


async def test_410도_없는_페이지로_저장한다():
    web = FakeWeb(site_routes([["101", "102"]], pages={recipe_url("101"): html("", status=410)}))

    result = await run(web)

    assert result == CollectResult(last_list_page=1, saved=2, not_found=1, reached_list_end=True)


async def test_다른_봇의_규칙은_따르지_않는다():
    robots = "User-agent: dotbot\nDisallow: /\n\nUser-agent: *\nDisallow: /admin/\n"
    web = FakeWeb(site_routes([["101"]], robots=robots))

    await run(web)

    assert recipe_url("101") in web.urls


BLOCKED = html("<html><body><p>가짜 접근 제한 안내</p></body></html>")


async def test_구조_정보_없는_페이지가_잇달아_오면_저장하고_멈춘다(caplog):
    ids = [str(100 + n) for n in range(MAX_MISSES_SINCE_EXTRACTED + 2)]
    store = MemoryStore()
    web = FakeWeb(site_routes([ids], pages={recipe_url(i): BLOCKED for i in ids}))

    result = await run(web, store)

    assert result == CollectResult(
        last_list_page=1, saved=MAX_MISSES_SINCE_EXTRACTED, no_recipe=MAX_MISSES_SINCE_EXTRACTED, stopped_by_misses=True
    )
    assert not result.ok
    assert recipe_url(ids[MAX_MISSES_SINCE_EXTRACTED]) not in web.urls
    assert ", ".join(f"'{recipe_url(i)}'" for i in ids[:MAX_MISSES_SINCE_EXTRACTED]) in caplog.text


async def test_없는_레시피가_잇달아_있어도_다시_돌리면_그다음부터_받는다():
    ids = [str(100 + n) for n in range(MAX_MISSES_SINCE_EXTRACTED)]
    routes = site_routes([[*ids, "200"]], pages={recipe_url(i): html("", status=404) for i in ids})
    store = MemoryStore()

    first = await run(FakeWeb(routes), store)
    web = FakeWeb(routes)
    again = await run(web, store, limit=1)

    assert first.stopped_by_misses
    assert again == CollectResult(last_list_page=1, saved=1)
    assert again.ok
    assert web.urls == [ROBOTS_URL, list_url(1), recipe_url("200")]


async def test_robots_txt가_레시피를_막으면_요청하지_않고_목록_끝까지_본다():
    ids = [str(100 + n) for n in range(MAX_MISSES_SINCE_EXTRACTED + 2)]
    web = FakeWeb(site_routes([ids], robots="User-agent: *\nDisallow: /recipe/1\n"))

    result = await run(web)

    assert result == CollectResult(last_list_page=1, reached_list_end=True)
    assert not result.ok
    assert web.urls == [ROBOTS_URL, list_url(1), list_url(2)]


BROKEN = html('<script type="application/ld+json">{"@type": "Recipe", </script>')


def numbered(count: int, start: int = 1000) -> list[str]:
    return [str(start + n) for n in range(count)]


@pytest.mark.parametrize("route", [html("", status=403), BROKEN], ids=["403", "읽지 못한 구조 정보"])
async def test_레시피_페이지가_잇달아_실패하면_멈춘다(route):
    ids = numbered(MAX_FAILURES_SINCE_EXTRACTED + 2)
    web = FakeWeb(site_routes([ids], pages={recipe_url(i): route for i in ids}))

    result = await run(web, limit=10)

    assert result == CollectResult(last_list_page=1, failed=MAX_FAILURES_SINCE_EXTRACTED, stopped_by_failures=True)
    assert not result.ok
    assert result.summary().endswith(f"{MAX_FAILURES_SINCE_EXTRACTED}번 실패해 멈췄다")
    assert recipe_url(ids[MAX_FAILURES_SINCE_EXTRACTED]) not in web.urls


async def test_구조_정보를_꺼낸_페이지가_나오면_처음부터_센다():
    failing = numbered(MAX_FAILURES_SINCE_EXTRACTED - 1)
    more_failing = numbered(MAX_FAILURES_SINCE_EXTRACTED - 1, start=2000)
    missing = numbered(MAX_MISSES_SINCE_EXTRACTED - 1, start=3000)
    more_missing = numbered(MAX_MISSES_SINCE_EXTRACTED - 1, start=4000)
    pages = {recipe_url(i): html("", status=500) for i in [*failing, *more_failing]}
    pages |= {recipe_url(i): html("", status=404) for i in [*missing, *more_missing]}
    web = FakeWeb(site_routes([[*failing, *missing, "1", *more_failing, *more_missing, "2"]], pages=pages))

    result = await run(web)

    assert result == CollectResult(
        last_list_page=1,
        saved=2 * MAX_MISSES_SINCE_EXTRACTED,
        not_found=2 * (MAX_MISSES_SINCE_EXTRACTED - 1),
        failed=2 * (MAX_FAILURES_SINCE_EXTRACTED - 1),
        reached_list_end=True,
    )


async def test_실패는_구조_정보_없는_페이지의_셈을_끊지_않는다():
    ids = numbered(MAX_MISSES_SINCE_EXTRACTED + 2)
    pages = {recipe_url(i): BLOCKED for i in ids} | {recipe_url(ids[1]): html("", status=500)}
    web = FakeWeb(site_routes([ids], pages=pages))

    result = await run(web)

    assert result.stopped_by_misses
    assert result.no_recipe == MAX_MISSES_SINCE_EXTRACTED
    assert recipe_url(ids[-1]) not in web.urls


@pytest.mark.parametrize("route", [html("", status=302), BROKEN], ids=["302", "읽지 못한 구조 정보"])
async def test_흩어진_실패가_있어도_다시_돌리면_새_레시피를_받는다(route):
    ids = numbered(80)
    bad = ids[::8]
    pages = {recipe_url(i): route for i in bad}
    store = MemoryStore()

    first = await run(FakeWeb(site_routes([ids], pages=pages)), store)
    again = await run(FakeWeb(site_routes([ids, ["1", "2"]], pages=pages)), store)

    assert first == CollectResult(last_list_page=1, saved=70, failed=10, reached_list_end=True)
    assert again == CollectResult(last_list_page=2, saved=2, failed=10, reached_list_end=True)


@pytest.mark.parametrize("stop", ["limit", "429", "목록 장", "목록 끝"])
async def test_끝나기_직전에_저장한_구조_정보_없는_페이지를_알린다(stop, caplog):
    pages = {recipe_url("102"): BLOCKED, recipe_url("103"): BLOCKED}
    if stop == "429":
        pages[recipe_url("104")] = httpx2.Response(429)
    routes = site_routes([["101", "102", "103", *(["104"] if stop in ("limit", "429") else [])]], pages=pages)
    if stop == "목록 장":
        routes[list_url(2)] = html("", status=500)

    result = await run(FakeWeb(routes), limit=3 if stop == "limit" else 10)

    assert result.saved == 3
    assert result.trailing_misses == 2
    assert result.ok is (stop == "limit")
    assert "구조 정보 없는 페이지 2개를 저장했다" in result.summary()
    assert f"'{recipe_url('102')}', '{recipe_url('103')}'" in caplog.text


@pytest.mark.parametrize("how", ["취소", "DB 오류"])
async def test_도중에_끝나도_요약과_저장한_구조_정보_없는_주소를_남긴다(how, caplog):
    reached = asyncio.Event()

    class StoppingStore(MemoryStore):
        async def has(self, source: str, source_recipe_id: str) -> bool:
            if source_recipe_id == "103":
                if how == "DB 오류":
                    raise RuntimeError("가짜 DB 오류")
                reached.set()
                await asyncio.Event().wait()
            return await super().has(source, source_recipe_id)

    web = FakeWeb(site_routes([["101", "102", "103"]], pages={recipe_url("102"): BLOCKED}))
    task = asyncio.create_task(run(web, StoppingStore()))
    if how == "취소":
        await reached.wait()
        task.cancel()

    with pytest.raises(asyncio.CancelledError if how == "취소" else RuntimeError):
        await task
    assert "새로 저장한 페이지 2개" in caplog.text
    assert "목록은 1장까지 봤다" in caplog.text
    assert f"'{recipe_url('102')}'" in caplog.text


@pytest.mark.parametrize("route", [BLOCKED, html("", status=404)], ids=["구조 정보 없음", "404"])
async def test_구조_정보를_하나도_꺼내지_못하면_limit을_채워도_성공이_아니다(route, caplog):
    web = FakeWeb(site_routes([["101", "102", "103"]], pages={recipe_url(i): route for i in ("101", "102")}))

    blocked_only = await run(web, limit=2)
    mixed = await run(FakeWeb(web.routes), limit=3)

    assert (blocked_only.saved, blocked_only.stopped, blocked_only.ok) == (2, False, False)
    assert mixed.ok
    assert f"저장했다: '{recipe_url('101')}'" in caplog.text
    assert f"저장했다: '{recipe_url('103')}'" not in caplog.text


@pytest.mark.parametrize("body", ["", "  \n"])
async def test_본문이_빈_페이지는_저장하지_않고_실패로_센다(body):
    web = FakeWeb(site_routes([["101", "102"]], pages={recipe_url("101"): html(body)}))
    store = MemoryStore()

    result = await run(web, store)

    assert result == CollectResult(last_list_page=1, saved=1, failed=1, reached_list_end=True)
    assert list(store.pages) == [(SITE.name, "102")]


async def test_조금씩_흘려보내는_응답은_전체_시간_제한으로_끊는다(monkeypatch):
    monkeypatch.setattr("naengo_ai.collect.http.TOTAL_TIMEOUT_SECONDS", 0.5)
    web = FakeWeb(site_routes([["101", "102"]]))

    async def drip(request: httpx2.Request) -> httpx2.Response:
        response = web._handle(request)
        if str(request.url) == recipe_url("101"):
            await asyncio.Event().wait()
        return response

    async with new_http_client(httpx2.MockTransport(drip)) as http:
        client = PoliteClient(http, sleep=SleepRecorder())
        result = await collect(SITE, client, MemoryStore(), limit=5, now=lambda: NOW)

    assert result == CollectResult(last_list_page=1, saved=1, failed=1, reached_list_end=True)


async def test_robots_txt가_UTF_8이_아니면_요청하지_않고_멈춘다():
    routes = site_routes([["101"]])
    routes[ROBOTS_URL] = httpx2.Response(200, content="User-agent: *\nDisallow: /레시피".encode("euc-kr"))
    web = FakeWeb(routes)

    with pytest.raises(RobotsUnavailable):
        await run(web)
    assert web.urls == [ROBOTS_URL]


@pytest.mark.parametrize(("rate", "seconds"), [("1/5", 5.0), ("1/5s", 5.0), ("2/10s", 5.0), ("1/1m", 60.0)])
async def test_아는_모양의_request_rate는_모두_따른다(rate, seconds):
    sleep = SleepRecorder()

    await run(FakeWeb(site_routes([["101"]], robots=f"User-agent: *\nRequest-rate: {rate}\n")), sleep=sleep)

    assert sleep.seconds
    assert set(sleep.seconds) == {seconds}


async def test_묶음마다_간격이_하나씩이면_우리_묶음의_간격을_따른다():
    sleep = SleepRecorder()
    robots = (
        "User-agent: dotbot\nCrawl-delay: 30\n\nUser-agent: a-bot\nUser-agent: *\nCrawl-delay: 3\nRequest-rate: 1/4\n"
    )

    await run(FakeWeb(site_routes([["101"]], robots=robots)), sleep=sleep)

    assert sleep.seconds
    assert set(sleep.seconds) == {4.0}
