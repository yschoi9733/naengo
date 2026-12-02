import httpx2
import pytest
from fake_site import MISSING_PAGE, FakeWeb, SleepRecorder, html, list_page, list_url, site_routes

from naengo_ai.collect.http import PoliteClient, new_http_client
from naengo_ai.collect.sites import ListPageError, TenThousandRecipe, parse_recipe_ids

pytestmark = pytest.mark.anyio


def test_목록에서_레시피_번호를_순서대로_겹치지_않게_꺼낸다():
    page = list_page(["101", "102"]) + '<a href="/recipe/abc">x</a><a href="/recipe/103/comment">y</a>'

    assert parse_recipe_ids(page) == ["101", "102"]


def test_같은_사이트의_절대_주소도_읽고_다른_사이트_주소는_넘긴다():
    page = (
        '<a href="https://www.10000recipe.com/recipe/101">a</a>'
        '<a href="/recipe/102?from=list">b</a>'
        '<a href="https://other.example/recipe/103">c</a>'
    )

    assert parse_recipe_ids(page) == ["101", "102"]


def test_읽을_수_없는_href는_건너뛴다():
    assert parse_recipe_ids('<a href="http://[bad/recipe/1">x</a>' + list_page(["101"])) == ["101"]


async def ids_from(web: FakeWeb, start_page: int) -> list[str]:
    async with new_http_client(web.transport()) as http:
        client = PoliteClient(http, sleep=SleepRecorder())
        await client.load_robots(TenThousandRecipe.base_url)
        return [link.recipe_id async for link in TenThousandRecipe().recipe_links(client, start_page)]


async def test_레시피마다_찾은_목록_장을_함께_낸다():
    web = FakeWeb(site_routes([["101"], ["102", "103"]]))
    async with new_http_client(web.transport()) as http:
        client = PoliteClient(http, sleep=SleepRecorder())
        await client.load_robots(TenThousandRecipe.base_url)
        links = [(link.recipe_id, link.list_page) async for link in TenThousandRecipe().recipe_links(client, 1)]

    assert links == [("101", 1), ("102", 2), ("103", 2)]


async def test_시작_장부터_빈_장이_나올_때까지_넘긴다():
    web = FakeWeb(site_routes([["101", "102"], ["103"], ["104"]]))

    assert await ids_from(web, start_page=2) == ["103", "104"]
    assert web.urls[1:] == [list_url(2), list_url(3), list_url(4)]


async def test_앞_장과_같은_장이_오면_끝으로_본다():
    routes = site_routes([["101"]])
    routes[list_url(2)] = html(list_page(["101"]))
    web = FakeWeb(routes)

    assert await ids_from(web, start_page=1) == ["101"]


@pytest.mark.parametrize(
    "route",
    [html("", status=500), httpx2.ConnectError("가짜 연결 실패")],
    ids=["5xx", "연결 실패"],
)
async def test_목록_장을_읽지_못하면_ListPageError(route):
    routes = site_routes([["101"]])
    routes[list_url(2)] = route
    web = FakeWeb(routes)

    with pytest.raises(ListPageError):
        await ids_from(web, start_page=1)


async def test_시작_장에서_레시피를_하나도_못_찾으면_ListPageError():
    routes = site_routes([["101"]])
    routes[list_url(1)] = html("<html><body><p>바뀐 마크업</p></body></html>")
    web = FakeWeb(routes)

    with pytest.raises(ListPageError):
        await ids_from(web, start_page=1)


async def test_목록을_읽다_예외가_나면_ListPageError(monkeypatch):
    import naengo_ai.collect.sites as sites

    def broken(html_text: str) -> list[str]:
        raise RuntimeError("가짜 파서 오류")

    monkeypatch.setattr(sites, "parse_recipe_ids", broken)

    with pytest.raises(ListPageError):
        await ids_from(FakeWeb(site_routes([["101"]])), start_page=1)


async def test_끝을_넘긴_장이_앞_장들을_번갈아_되풀이해도_끝으로_본다():
    routes = site_routes([["101"], ["102"]])
    routes[list_url(3)] = html(list_page(["101"]))
    web = FakeWeb(routes)

    assert await ids_from(web, start_page=1) == ["101", "102"]
    assert web.urls[-1] == list_url(3)


def test_없는_레시피_안내는_페이지_전체가_그_모양일_때만_알아본다():
    site = TenThousandRecipe()

    assert site.is_missing_page(MISSING_PAGE)
    assert not site.is_missing_page(f"<html><body>{MISSING_PAGE}</body></html>")
    assert not site.is_missing_page(MISSING_PAGE + '<script type="application/ld+json">{"@type": "Recipe"}</script>')
    assert not site.is_missing_page("<script>alert('가짜 접근 제한 안내'); location.replace('/fake-home');</script>")
    assert not site.is_missing_page("")
