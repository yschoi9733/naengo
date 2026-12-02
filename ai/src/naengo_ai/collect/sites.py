import logging
import re
from collections.abc import AsyncGenerator
from html.parser import HTMLParser
from typing import Protocol
from urllib.parse import urljoin, urlsplit

from pydantic import BaseModel

from naengo_ai.collect.http import REQUEST_ERRORS, Disallowed, PoliteClient, decode_text

logger = logging.getLogger(__name__)


class ListPageError(Exception):
    """레시피 주소를 찾는 목록 페이지를 읽지 못했다. 다음 주소를 모르니 수집을 멈춘다."""


class RecipeLink(BaseModel):
    recipe_id: str
    list_page: int  # 이 레시피를 찾은 목록 장. 다시 돌릴 때 --start-page로 쓴다


class Site(Protocol):
    """사이트마다 다른 부분(레시피 주소 찾기). 받은 페이지에서 구조 정보를 꺼내는 일은 사이트와 상관없이 같다."""

    name: str
    base_url: str

    def recipe_url(self, recipe_id: str) -> str: ...

    def recipe_links(self, client: PoliteClient, start_page: int) -> AsyncGenerator[RecipeLink]: ...

    def is_missing_page(self, html: str) -> bool:
        """그 레시피가 없다고 사이트가 알리는 페이지인지. 차단 안내와 헷갈리지 않게, 확실한 모양만 참으로 본다."""
        ...


_BASE_URL = "https://www.10000recipe.com"
_RECIPE_PATH = re.compile(r"/recipe/(\d+)")
# 없는 레시피에는 404가 아니라, 알림을 띄우고 첫 화면으로 보내는 이 스크립트 하나만 200으로 온다
_MISSING_PAGE = re.compile(
    r"<script>\s*alert\('레시피 정보가 없습니다\.'\);\s*location\.replace\('[^']*'\);\s*</script>"
)


class _Links(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag == "a":
            self.hrefs.extend(value for name, value in attrs if name == "href" and value)


def parse_recipe_ids(html: str) -> list[str]:
    """만개의레시피 목록 페이지에서 레시피 번호를 나온 순서대로, 겹치지 않게 꺼낸다."""
    parser = _Links()
    parser.feed(html)
    parser.close()
    ids: list[str] = []
    for href in parser.hrefs:
        try:
            link = urlsplit(urljoin(f"{_BASE_URL}/recipe/list.html", href))
        except ValueError:
            logger.warning("목록에서 읽을 수 없는 주소를 건너뛴다: %r", href)
            continue
        match = _RECIPE_PATH.fullmatch(link.path)
        if link.netloc == urlsplit(_BASE_URL).netloc and match:
            ids.append(match.group(1))
    return list(dict.fromkeys(ids))


class TenThousandRecipe:
    name = "10000recipe"
    base_url = _BASE_URL

    def recipe_url(self, recipe_id: str) -> str:
        return f"{self.base_url}/recipe/{recipe_id}"

    def is_missing_page(self, html: str) -> bool:
        return _MISSING_PAGE.fullmatch(html.strip()) is not None

    def list_url(self, page: int) -> str:
        return f"{self.base_url}/recipe/list.html?order=reco&page={page}"

    async def recipe_links(self, client: PoliteClient, start_page: int) -> AsyncGenerator[RecipeLink]:
        """추천순 목록을 start_page장부터 넘기며 레시피 번호를 낸다."""
        seen: set[str] = set()
        page = start_page
        while True:
            url = self.list_url(page)
            try:
                response = await client.get(url)
            except (*REQUEST_ERRORS, Disallowed) as e:
                raise ListPageError(f"{url}: {e!r}") from e
            if response.status_code != 200:
                raise ListPageError(f"{url}: HTTP {response.status_code}")
            try:
                ids = parse_recipe_ids(decode_text(response)[0])
            except Exception as e:
                logger.exception("목록을 읽다 예외가 났다: %s", url)
                raise ListPageError(f"{url}: 목록을 읽다 예외가 났다 ({e!r})") from e
            logger.info("목록 %d장: 레시피 %d개", page, len(ids))
            # 시작 장이 비었으면 마크업이 바뀌었거나 목록 끝을 넘긴 장이라 실패로 알린다
            if not ids and page == start_page:
                raise ListPageError(f"{url}: 레시피 번호를 하나도 찾지 못했다(마크업이 바뀌었거나 목록 끝을 넘긴 장)")
            # 빈 장이나, 이번에 이미 본 번호만 있는 장(끝을 넘긴 장에서 앞 장을 되풀이해 주는 경우)이면 목록 끝이다
            new_ids = [recipe_id for recipe_id in ids if recipe_id not in seen]
            if not new_ids:
                return
            for recipe_id in new_ids:
                seen.add(recipe_id)
                yield RecipeLink(recipe_id=recipe_id, list_page=page)
            page += 1


SITES: dict[str, Site] = {site.name: site for site in (TenThousandRecipe(),)}
