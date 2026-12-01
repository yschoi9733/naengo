import logging
import re
from collections.abc import AsyncGenerator
from html.parser import HTMLParser
from typing import Protocol

import httpx2

from naengo_ai.collect.http import Disallowed, PoliteClient

logger = logging.getLogger(__name__)


class ListPageError(Exception):
    """레시피 주소를 찾는 목록 페이지를 읽지 못했다. 다음 주소를 모르니 수집을 멈춘다."""


class Site(Protocol):
    """사이트마다 다른 부분(레시피 주소 찾기). 받은 페이지에서 구조 정보를 꺼내는 일은 사이트와 상관없이 같다."""

    name: str
    base_url: str

    def recipe_url(self, recipe_id: str) -> str: ...

    def recipe_ids(self, client: PoliteClient, start_page: int) -> AsyncGenerator[str]: ...


_RECIPE_HREF = re.compile(r"/recipe/(\d+)")


class _RecipeLinks(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.ids: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag != "a":
            return
        for name, value in attrs:
            if name == "href" and value and (match := _RECIPE_HREF.fullmatch(value)):
                self.ids.append(match.group(1))


def parse_recipe_ids(html: str) -> list[str]:
    """만개의레시피 목록 페이지에서 레시피 번호를 나온 순서대로, 겹치지 않게 꺼낸다."""
    parser = _RecipeLinks()
    parser.feed(html)
    parser.close()
    return list(dict.fromkeys(parser.ids))


class TenThousandRecipe:
    name = "10000recipe"
    base_url = "https://www.10000recipe.com"

    def recipe_url(self, recipe_id: str) -> str:
        return f"{self.base_url}/recipe/{recipe_id}"

    def list_url(self, page: int) -> str:
        return f"{self.base_url}/recipe/list.html?order=reco&page={page}"

    async def recipe_ids(self, client: PoliteClient, start_page: int) -> AsyncGenerator[str]:
        """추천순 목록을 start_page장부터 넘기며 레시피 번호를 낸다."""
        previous: list[str] = []
        page = start_page
        while True:
            url = self.list_url(page)
            try:
                response = await client.get(url)
            except (httpx2.HTTPError, Disallowed) as e:
                raise ListPageError(f"{url}: {e!r}") from e
            if response.status_code != 200:
                raise ListPageError(f"{url}: HTTP {response.status_code}")
            ids = parse_recipe_ids(response.text)
            logger.info("목록 %d장: 레시피 %d개", page, len(ids))
            # 마지막 장을 넘기면 빈 목록이 온다. 앞 장을 되풀이해 주더라도 끝없이 돌지 않게 끝으로 본다
            if not ids or ids == previous:
                return
            for recipe_id in ids:
                yield recipe_id
            previous = ids
            page += 1


SITES: dict[str, Site] = {site.name: site for site in (TenThousandRecipe(),)}
