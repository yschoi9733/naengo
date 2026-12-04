import json
import logging
from collections.abc import Callable
from contextlib import aclosing
from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel

from naengo_ai.collect.http import REQUEST_ERRORS, PoliteClient, ServerBusy, decode_text
from naengo_ai.collect.jsonld import JsonLdError, find_recipe
from naengo_ai.collect.sites import ListPageError, Site
from naengo_ai.collect.store import FetchedPage, PageStatus, PageStore, jsonb_storable

logger = logging.getLogger(__name__)

# 구조 정보를 꺼낸 페이지 없이, 구조 정보가 없다고 저장하는 페이지(구조 정보 없음·404·410)가 이만큼 오면 막혔거나
# 사이트가 바뀐 것으로 보고 멈춘다. 저장했으니 다시 돌리면 그다음 레시피부터 받는다
MAX_MISSES_SINCE_EXTRACTED = 5
# 구조 정보를 꺼낸 페이지 없이, 저장하지 않는 실패가 이만큼 나면 멈춘다. 다시 돌릴 때 또 받으므로, 흩어져 있던 실패가
# 이어 붙어 멈추는 일이 적게 넉넉히 둔다
MAX_FAILURES_SINCE_EXTRACTED = 20


class CollectResult(BaseModel):
    saved: int = 0  # 새로 저장한 줄 수. 아래 두 수도 여기에 들어 있다
    no_recipe: int = 0
    not_found: int = 0
    failed: int = 0  # 받지 못했거나 구조 정보를 읽지 못한 레시피 페이지 수
    stopped_by_busy: bool = False
    stopped_by_misses: bool = False
    stopped_by_failures: bool = False
    stopped_by_list_page: bool = False
    reached_list_end: bool = False  # limit을 채우기 전에 목록이 끝났다
    trailing_misses: int = 0  # 끝나기 직전에 구조 정보가 없다고 저장한 수(5번이 되어 멈춘 경우는 빼고)
    last_list_page: int | None = None  # 마지막으로 레시피를 꺼낸 목록 장

    @property
    def stopped(self) -> bool:
        return self.stopped_by_busy or self.stopped_by_misses or self.stopped_by_failures or self.stopped_by_list_page

    @property
    def ok(self) -> bool:
        # 구조 정보를 하나도 꺼내지 못했으면 limit을 채웠어도 성공이 아니다(차단 안내만 받았을 수 있다)
        extracted = self.saved - self.no_recipe - self.not_found
        return extracted > 0 and self.failed == 0 and not self.stopped and not self.reached_list_end

    def summary(self) -> str:
        text = (
            f"새로 저장한 페이지 {self.saved}개(구조 정보 없음 {self.no_recipe}개, 404·410 {self.not_found}개), "
            f"실패 {self.failed}개"
        )
        if self.last_list_page is not None:
            text += f", 목록은 {self.last_list_page}장까지 봤다"
        if self.reached_list_end:
            text += " — limit을 채우기 전에 목록 끝에 닿았다(마지막 목록 장이 막혔는지 본다)"
        if self.stopped_by_busy:
            text += " — 사이트가 429(요청이 너무 많음)나 503(일시적으로 처리 불가)을 돌려줘 멈췄다"
        if self.stopped_by_misses:
            text += (
                f" — 구조 정보를 꺼낸 페이지 없이, 구조 정보가 없는 페이지가 {MAX_MISSES_SINCE_EXTRACTED}번 와서 멈췄다"
            )
        if self.stopped_by_failures:
            text += f" — 구조 정보를 꺼낸 페이지 없이 {MAX_FAILURES_SINCE_EXTRACTED}번 실패해 멈췄다"
        if self.stopped_by_list_page:
            text += " — 목록 페이지를 읽지 못해 멈췄다"
        if self.trailing_misses:
            text += (
                f" — 끝나기 직전에 구조 정보 없는 페이지 {self.trailing_misses}개를 저장했다(차단 안내인지 로그를 본다)"
            )
        return text


class _Received(BaseModel):
    status: PageStatus | None = None  # None이면 저장하지 않고 다음에 다시 받는다
    recipe: dict[str, Any] | None = None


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
    misses: list[str] = []  # 구조 정보를 꺼낸 페이지 뒤로 구조 정보가 없다고 저장한 주소
    failures = 0
    try:
        async with aclosing(site.recipe_links(client, start_page)) as links:
            async for link in links:
                result.last_list_page = link.list_page
                if link.recipe_id in seen:
                    continue
                seen.add(link.recipe_id)
                if await store.has(site.name, link.recipe_id):
                    continue
                url = site.recipe_url(link.recipe_id)
                if not client.allowed(url):
                    logger.info("robots.txt가 막은 주소라 건너뛴다: %s", url)
                    continue
                received = await _receive(client, url)
                if received.status is None:
                    result.failed += 1
                else:
                    page = FetchedPage(
                        source=site.name,
                        source_recipe_id=link.recipe_id,
                        url=url,
                        fetched_at=now(),
                        status=received.status,
                        recipe=received.recipe,
                    )
                    await _save(store, page, result)
                if received.status is PageStatus.EXTRACTED:
                    misses.clear()
                    failures = 0
                elif received.status is None:
                    failures += 1
                else:
                    misses.append(url)
                if len(misses) >= MAX_MISSES_SINCE_EXTRACTED:
                    logger.error(
                        "구조 정보를 꺼낸 페이지 없이, 구조 정보가 없는 페이지가 %d번 와서 멈춘다: %s. 이 주소들을 "
                        "열어 보고, 차단 안내면 시간을 두고 다시 돌린다. 그 줄은 지워야 다시 받는다(README)",
                        len(misses),
                        _quoted(misses),
                    )
                    result.stopped_by_misses = True
                    break
                if failures >= MAX_FAILURES_SINCE_EXTRACTED:
                    logger.error(
                        "구조 정보를 꺼낸 페이지 없이 %d번 실패해 멈춘다. 막혔거나 사이트가 바뀌었는지 본다", failures
                    )
                    result.stopped_by_failures = True
                    break
                if result.saved >= limit:
                    break
            else:
                result.reached_list_end = True
    except ServerBusy as e:
        logger.error("사이트가 429(요청이 너무 많음)나 503(일시적으로 처리 불가)을 돌려줘 멈춘다: %s", e)
        result.stopped_by_busy = True
    except ListPageError as e:
        logger.error("목록 페이지를 읽지 못해 멈춘다: %s", e)
        result.stopped_by_list_page = True
    except BaseException:  # Ctrl-C(CancelledError)로 멈출 때도 몇 장까지 봤는지 남긴다
        _note_trailing_misses(result, misses)
        logger.error("수집이 중간에 멈췄다. 그때까지: %s", result.summary())
        raise
    _note_trailing_misses(result, misses)
    return result


def _note_trailing_misses(result: CollectResult, misses: list[str]) -> None:
    """멈출 만큼은 아니지만 끝나기 직전에 저장한 구조 정보 없는 페이지를 알린다(차단이 막 시작됐을 수 있다)."""
    if misses and not result.stopped_by_misses:
        result.trailing_misses = len(misses)
        logger.warning("끝나기 직전에 구조 정보가 없다고 저장한 주소: %s", _quoted(misses))


def _quoted(urls: list[str]) -> str:
    """README의 지우는 SQL에 그대로 붙일 수 있는 모양."""
    return ", ".join(f"'{url}'" for url in urls)


async def _save(store: PageStore, page: FetchedPage, result: CollectResult) -> None:
    if await store.add(page):
        # 차단 안내일 수 있는 줄은 눈에 띄게 남긴다
        level = logging.INFO if page.status is PageStatus.EXTRACTED else logging.WARNING
        logger.log(level, "저장했다: '%s' (%s)", page.url, page.status)
        result.saved += 1
        if page.status is PageStatus.NO_RECIPE:
            result.no_recipe += 1
        elif page.status is PageStatus.NOT_FOUND:
            result.not_found += 1


async def _receive(client: PoliteClient, url: str) -> _Received:
    try:
        response = await client.get(url)
    except REQUEST_ERRORS as e:
        logger.warning("받지 못했다: %s (%r)", url, e)
        return _Received()
    if response.status_code in (404, 410):  # 410은 영구히 없앴다는 뜻이다
        return _Received(status=PageStatus.NOT_FOUND)
    if response.status_code != 200:
        logger.warning("받지 못했다: %s (HTTP %d)", url, response.status_code)
        return _Received()
    try:
        html, garbled = decode_text(response)
        if not html.strip():
            logger.warning("본문이 비었다: %s", url)
            return _Received()
        recipe = find_recipe(html)
        if recipe is None:
            if garbled:
                logger.warning("UTF-8로 읽지 못해 구조 정보가 있는지 알 수 없다: %s", url)
                return _Received()
            return _Received(status=PageStatus.NO_RECIPE)
        if garbled and "\ufffd" in json.dumps(recipe, ensure_ascii=False):
            logger.warning("UTF-8로 읽지 못해 글자가 깨진 구조 정보라 저장하지 않는다: %s", url)
            return _Received()
        storable = jsonb_storable(recipe)
    except JsonLdError as e:
        logger.warning("구조 정보를 읽지 못했다: %s (%s)", url, e)
        return _Received()
    except Exception:
        # 사이트가 준 페이지를 읽다 난 예외는 그 페이지의 실패로 센다
        logger.exception("페이지를 읽다 예외가 났다: %s", url)
        return _Received()
    if not storable:
        logger.warning("구조 정보에 Postgres jsonb가 받지 않는 값(NUL·NaN 등)이 있어 저장하지 않는다: %s", url)
        return _Received()
    return _Received(status=PageStatus.EXTRACTED, recipe=recipe)
