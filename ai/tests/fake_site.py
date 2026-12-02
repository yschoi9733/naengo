"""실제 사이트 대신 쓰는 가짜. 공개 레포라 실제 레시피 글·페이지 HTML은 쓰지 않고 가짜 이름과 재료로 만든다."""

import json
from collections.abc import Callable
from typing import Any

import httpx2

from naengo_ai.collect.store import FetchedPage

BASE = "https://www.10000recipe.com"
ROBOTS_URL = f"{BASE}/robots.txt"
ROBOTS = "User-agent: *\nDisallow: /admin/\nDisallow: /app/\nDisallow: /static/\n"
MEDIA_HOSTS = ("img.example", "video.example")

Route = httpx2.Response | Exception | Callable[[httpx2.Request], httpx2.Response]


def fake_recipe(name: str = "가짜 달걀볶음밥") -> dict[str, Any]:
    return {
        "@context": "https://schema.org",
        "@type": "Recipe",
        "name": name,
        "image": ["https://img.example/main.jpg"],
        "recipeIngredient": ["가짜 달걀 2개", "가짜 밥 1공기"],
        "recipeInstructions": [
            {"@type": "HowToStep", "text": "가짜 단계 하나", "image": "https://img.example/step1.jpg"},
            {"@type": "HowToStep", "text": "가짜 단계 둘", "video": "https://video.example/step2.mp4"},
        ],
        "recipeYield": "2 servings",
        "totalTime": "PT10M",
    }


def page_with_json_ld(*blocks: str) -> str:
    scripts = "".join(f'<script type="application/ld+json">{block}</script>' for block in blocks)
    return f"<html><head>{scripts}</head><body><p>가짜 페이지</p></body></html>"


def recipe_page(recipe: dict[str, Any]) -> str:
    return page_with_json_ld(json.dumps(recipe, ensure_ascii=False))


def list_page(ids: list[str]) -> str:
    items = "".join(
        f'<li><a href="/recipe/{i}" class="common_sp_link"><img src="https://img.example/{i}.jpg"></a>'
        f'<a href="/recipe/{i}">가짜 레시피 {i}</a></li>'
        for i in ids
    )
    return f'<html><body><ul>{items}</ul><a href="/recipe/list.html?order=reco&page=2">2</a></body></html>'


def list_url(page: int) -> str:
    return f"{BASE}/recipe/list.html?order=reco&page={page}"


def recipe_url(recipe_id: str) -> str:
    return f"{BASE}/recipe/{recipe_id}"


def html(body: str, status: int = 200) -> httpx2.Response:
    return httpx2.Response(status, text=body, headers={"Content-Type": "text/html; charset=utf-8"})


# 없는 레시피에 사이트가 주는 안내(실제 페이지를 옮긴 것이 아니라 알아보는 모양만 손으로 만들었다)
MISSING_PAGE = "<script> alert('레시피 정보가 없습니다.'); location.replace('/fake-home'); </script>\n"


class FakeWeb:
    """주소마다 응답을 정해 두고, 들어온 요청을 차례로 남기는 가짜 전송."""

    def __init__(self, routes: dict[str, Route]) -> None:
        self.routes = routes
        self.requests: list[httpx2.Request] = []

    @property
    def urls(self) -> list[str]:
        return [str(request.url) for request in self.requests]

    def transport(self) -> httpx2.MockTransport:
        return httpx2.MockTransport(self._handle)

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        url = str(request.url)
        if url not in self.routes:
            raise AssertionError(f"정해 두지 않은 주소를 요청했다: {url}")
        route = self.routes[url]
        if isinstance(route, Exception):
            raise route
        if callable(route):
            return route(request)
        return route


def site_routes(
    lists: list[list[str]], pages: dict[str, Route] | None = None, robots: str = ROBOTS
) -> dict[str, Route]:
    """robots.txt, 목록 1장부터 lists 순서대로(그 뒤 장은 빈 목록), 레시피 페이지(기본은 가짜 레시피)."""
    routes: dict[str, Route] = {ROBOTS_URL: httpx2.Response(200, text=robots)}
    for page, ids in enumerate([*lists, []], start=1):
        routes[list_url(page)] = html(list_page(ids))
        for recipe_id in ids:
            routes.setdefault(recipe_url(recipe_id), html(recipe_page(fake_recipe(f"가짜 레시피 {recipe_id}"))))
    routes.update(pages or {})
    return routes


class MemoryStore:
    def __init__(self, pages: list[FetchedPage] | None = None) -> None:
        self.pages = {(page.source, page.source_recipe_id): page for page in pages or []}

    async def has(self, source: str, source_recipe_id: str) -> bool:
        return (source, source_recipe_id) in self.pages

    async def add(self, page: FetchedPage) -> bool:
        key = (page.source, page.source_recipe_id)
        if key in self.pages:
            return False
        self.pages[key] = page
        return True


class SleepRecorder:
    def __init__(self) -> None:
        self.seconds: list[float] = []

    async def __call__(self, seconds: float) -> None:
        self.seconds.append(seconds)
