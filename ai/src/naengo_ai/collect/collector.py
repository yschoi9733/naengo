import json
import logging
from collections.abc import Callable
from contextlib import aclosing
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from naengo_ai.collect.http import REQUEST_ERRORS, PoliteClient, TooManyRequests, decode_text
from naengo_ai.collect.jsonld import JsonLdError, find_recipe
from naengo_ai.collect.sites import ListPageError, Site
from naengo_ai.collect.store import FetchedPage, PageStatus, PageStore, jsonb_storable

logger = logging.getLogger(__name__)

# 구조 정보를 얻지 못한 레시피(실패·구조 정보 없음·404·robots.txt가 막은 주소)가 이만큼 잇달아 나오면 막혔거나 사이트가
# 바뀐 것으로 보고 멈춘다. 두면 차단 안내 페이지를 "구조 정보 없음"으로 쌓거나, limit을 못 채운 채 목록 끝까지 돈다
MAX_CONSECUTIVE_MISSES = 5


class CollectResult(BaseModel):
    saved: int = 0  # 새로 저장한 줄 수. 아래 두 수도 여기에 들어 있다
    no_recipe: int = 0
    not_found: int = 0
    failed: int = 0  # 받지 못했거나 구조 정보를 읽지 못한 레시피 페이지 수
    stopped_by_429: bool = False
    stopped_by_misses: bool = False
    stopped_by_list_page: bool = False
    reached_list_end: bool = False  # limit을 채우기 전에 목록이 끝났다
    last_list_page: int | None = None  # 마지막으로 레시피를 꺼낸 목록 장

    @property
    def stopped(self) -> bool:
        return self.stopped_by_429 or self.stopped_by_misses or self.stopped_by_list_page

    @property
    def ok(self) -> bool:
        return self.failed == 0 and not self.stopped and not self.reached_list_end

    def summary(self) -> str:
        text = (
            f"새로 저장한 페이지 {self.saved}개(구조 정보 없음 {self.no_recipe}개, 404 {self.not_found}개), "
            f"실패 {self.failed}개"
        )
        if self.last_list_page is not None:
            text += f", 목록은 {self.last_list_page}장까지 봤다"
        if self.reached_list_end:
            text += " — limit을 채우기 전에 목록 끝에 닿았다(마지막 목록 장이 막혔는지 본다)"
        if self.stopped_by_429:
            text += " — 429(요청이 너무 많음)를 받아 멈췄다"
        if self.stopped_by_misses:
            text += f" — 구조 정보를 얻지 못한 레시피가 {MAX_CONSECUTIVE_MISSES}번 잇달아 나와 멈췄다"
        if self.stopped_by_list_page:
            text += " — 목록 페이지를 읽지 못해 멈췄다"
        return text


class _Received(BaseModel):
    status: PageStatus
    recipe: dict[str, Any] | None = None
    missing: bool = False  # 사이트가 없다고 알린 레시피


def _utc_now() -> datetime:
    return datetime.now(UTC)


async def collect(
    site: Site,
    client: PoliteClient,
    store: PageStore,
    *,
    limit: int,
    start_page: int = 1,
    now: Callable[[], datetime] = _utc_now,
) -> CollectResult:
    """저장하지 않은 레시피 페이지를 받아 limit 줄까지 저장한다. robots.txt를 못 받으면 RobotsUnavailable을 낸다."""
    if limit < 1:
        raise ValueError(f"limit은 1 이상이다: {limit}")
    await client.load_robots(site.base_url)
    result = CollectResult()
    seen: set[str] = set()
    # 구조 정보 없음·404로 받은 페이지는 차단 안내였을 수 있어서, 뒤에 구조 정보를 꺼낸 페이지가 나와야 저장한다.
    # 그 전에 끝나거나 멈추면 버려 다음 실행에서 다시 받는다
    pending: list[FetchedPage] = []
    misses: list[str] = []  # 잇달아 구조 정보를 얻지 못한 레시피 주소
    try:
        async with aclosing(site.recipe_links(client, start_page)) as links:
            async for link in links:
                result.last_list_page = link.list_page
                recipe_id = link.recipe_id
                if recipe_id in seen:
                    continue
                seen.add(recipe_id)
                if await store.has(site.name, recipe_id):
                    # 저장한 레시피를 사이에 둔 실패는 잇단 실패가 아니다(흩어진 실패가 다시 돌릴 때 이어 붙지 않게).
                    # 요청한 것이 아니라서 막히지 않았다는 근거는 못 되니, 쌓아 둔 줄은 저장하지 않고 버린다
                    misses.clear()
                    _drop(pending)
                    continue
                url = site.recipe_url(recipe_id)
                received = None
                if not client.allowed(url):
                    logger.info("robots.txt가 막은 주소라 건너뛴다: %s", url)
                else:
                    received = await _receive(site, client, url)
                    if received is None:
                        result.failed += 1
                if received is None:
                    misses.append(url)
                else:
                    page = FetchedPage(
                        source=site.name,
                        source_recipe_id=recipe_id,
                        url=url,
                        fetched_at=now(),
                        status=received.status,
                        recipe=received.recipe,
                    )
                    if received.missing:
                        # 사이트가 없다고 알린 레시피는 차단 안내가 아니니 바로 저장하고, 잇단 셈에 넣지 않는다
                        await _save(store, [page], result)
                    elif received.status is PageStatus.EXTRACTED:
                        # 구조 정보를 꺼낸 줄을 먼저 넣고, 쌓인 줄은 limit까지만 저장한다. 남은 줄은 다음에 다시 받는다
                        room = limit - result.saved - 1
                        await _save(store, [page, *pending[:room]], result)
                        del pending[:room]
                        misses.clear()
                    else:
                        pending.append(page)
                        misses.append(url)
                if len(misses) >= MAX_CONSECUTIVE_MISSES:
                    logger.error(
                        "구조 정보를 얻지 못한 레시피가 %d번 잇달아 나와 멈춘다: %s. 이 주소들을 열어 보고, 차단 "
                        "안내면 시간을 두고 다시 돌린다. 정말 없는 레시피면 --start-page %d로 이 목록 장을 건너뛴다"
                        "(이 장의 남은 레시피도 건너뛴다)",
                        len(misses),
                        ", ".join(misses),
                        link.list_page + 1,
                    )
                    result.stopped_by_misses = True
                    break
                if result.saved >= limit:
                    break
            else:
                result.reached_list_end = True
    except TooManyRequests as e:
        logger.error("429(요청이 너무 많음)를 받아 멈춘다: %s", e)
        result.stopped_by_429 = True
    except ListPageError as e:
        logger.error("목록 페이지를 읽지 못해 멈춘다: %s", e)
        result.stopped_by_list_page = True
    except BaseException:  # Ctrl-C(CancelledError)로 멈출 때도 몇 장까지 봤는지 남긴다
        logger.error("수집이 중간에 멈췄다. 그때까지: %s", result.summary())
        raise
    _drop(pending)
    return result


def _drop(pages: list[FetchedPage]) -> None:
    if pages:
        logger.info("저장하지 않은 페이지(다음 실행에서 다시 받는다): %s", ", ".join(page.url for page in pages))
    pages.clear()


async def _save(store: PageStore, pages: list[FetchedPage], result: CollectResult) -> None:
    for page in pages:
        if await store.add(page):
            logger.info("저장했다: %s (%s)", page.url, page.status)
            result.saved += 1
            if page.status is PageStatus.NO_RECIPE:
                result.no_recipe += 1
            elif page.status is PageStatus.NOT_FOUND:
                result.not_found += 1


async def _receive(site: Site, client: PoliteClient, url: str) -> _Received | None:
    """페이지를 받아 저장할 것을 돌려준다. 저장하지 않고 다음에 다시 받을 실패면 None."""
    try:
        response = await client.get(url)
    except REQUEST_ERRORS as e:
        logger.warning("받지 못했다: %s (%r)", url, e)
        return None
    if response.status_code in (404, 410):  # 410은 영구히 없앴다는 뜻이다
        return _Received(status=PageStatus.NOT_FOUND)
    if response.status_code != 200:
        logger.warning("받지 못했다: %s (HTTP %d)", url, response.status_code)
        return None
    try:
        html, garbled = decode_text(response)
        if site.is_missing_page(html):
            return _Received(status=PageStatus.NO_RECIPE, missing=True)
        recipe = find_recipe(html)
        if garbled and (recipe is None or "\ufffd" in json.dumps(recipe, ensure_ascii=False)):
            logger.warning("UTF-8로 읽지 못해 글자가 깨진 페이지라 저장하지 않는다: %s", url)
            return None
        if recipe is None:
            return _Received(status=PageStatus.NO_RECIPE)
        storable = jsonb_storable(recipe)
    except JsonLdError as e:
        logger.warning("구조 정보를 읽지 못했다: %s (%s)", url, e)
        return None
    except Exception:
        # 사이트가 준 페이지를 읽다 난 예외는 그 페이지의 실패로 센다. 모든 페이지에서 나면 잇단 실패로 멈춘다
        logger.exception("페이지를 읽다 예외가 났다: %s", url)
        return None
    if not storable:
        logger.warning("구조 정보에 Postgres jsonb가 받지 않는 값(NUL·NaN 등)이 있어 저장하지 않는다: %s", url)
        return None
    return _Received(status=PageStatus.EXTRACTED, recipe=recipe)
