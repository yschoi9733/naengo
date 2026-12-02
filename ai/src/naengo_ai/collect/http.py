import asyncio
import math
import random
import re
from collections.abc import Awaitable, Callable

import httpx2
from protego import Protego

USER_AGENT = "NaengoBot"
MIN_DELAY_SECONDS = 1.0
# robots.txt가 이보다 긴 간격을 요구하면 따를 수 없는 것으로 보고 수집하지 않는다(몇백 개도 며칠 걸린다)
MAX_ROBOTS_DELAY_SECONDS = 60.0
REQUEST_TIMEOUT_SECONDS = 20.0
# 요청이 실패했다는 예외. InvalidURL은 HTTPError가 아니라 따로 적는다
REQUEST_ERRORS = (httpx2.HTTPError, httpx2.InvalidURL)

# robots.txt의 규칙 줄. Host:처럼 차단 안내문에도 나오는 줄은 규칙으로 보지 않는다
_ROBOTS_LINE = re.compile(
    r"\s*(?:(?:user-?agent|allow|disallow|crawl-delay|request-rate)\s*:|sitemap\s*:\s*https?://)", re.IGNORECASE
)
_AGENT_LINE = re.compile(r"^\s*user-?agent\s*:([^#\r\n]*).*$", re.IGNORECASE | re.MULTILINE)


class RobotsUnavailable(Exception):
    """robots.txt를 받지 못했거나 따를 수 없다. 이때는 페이지를 하나도 요청하지 않는다."""


class TooManyRequests(Exception):
    """사이트가 429를 돌려줬다. 더 보내지 않고 멈춘다."""


class Disallowed(Exception):
    """robots.txt가 막은 주소다."""


def valid_delay(seconds: float) -> bool:
    return math.isfinite(seconds) and seconds >= MIN_DELAY_SECONDS


def new_http_client(transport: httpx2.AsyncBaseTransport | None = None) -> httpx2.AsyncClient:
    # 넘겨주기(3xx)는 따라가지 않는다 — 넘겨받은 주소는 robots.txt 검사를 거치지 않는다
    return httpx2.AsyncClient(
        headers={"User-Agent": USER_AGENT},
        timeout=REQUEST_TIMEOUT_SECONDS,
        follow_redirects=False,
        transport=transport,
    )


def decode_text(response: httpx2.Response) -> tuple[str, bool]:
    """본문을 UTF-8로 읽는다. 둘째 값은 UTF-8이 아닌 바이트가 있어 글자가 깨졌을 수 있는지다."""
    try:
        return response.content.decode("utf-8-sig"), False
    except UnicodeDecodeError:
        return response.content.decode("utf-8-sig", "replace"), True


def _plain_agents(line: re.Match[str]) -> str:
    """protego는 이름이 통째로 같아야 그 묶음을 적용해서, 버전·설명을 떼고 쉼표로 적은 이름을 줄마다 나눈다."""
    names = [match.group() for part in line.group(1).split(",") if (match := re.match(r"[\w*.-]+", part.strip()))]
    return "\n".join(f"User-agent: {name}" for name in names) or line.group()


class PoliteClient:
    """한 사이트에 한 번에 하나씩, 요청 사이에 쉬면서 robots.txt가 허락한 주소만 요청한다."""

    def __init__(
        self,
        http: httpx2.AsyncClient,
        *,
        min_delay: float = MIN_DELAY_SECONDS,
        max_delay: float = 2.0,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        uniform: Callable[[float, float], float] = random.uniform,
    ) -> None:
        if not valid_delay(min_delay) or not valid_delay(max_delay):
            raise ValueError(f"요청 사이 간격은 {MIN_DELAY_SECONDS:g}초 이상의 유한한 값이다: {min_delay}, {max_delay}")
        if max_delay < min_delay:
            raise ValueError(f"최대 간격({max_delay})이 최소 간격({min_delay})보다 짧다")
        self._http = http
        self._min_delay = min_delay
        self._max_delay = max_delay
        self._sleep = sleep
        self._uniform = uniform
        self._lock = asyncio.Lock()
        self._requested = False
        self._robots: Protego | None = None

    async def load_robots(self, base_url: str) -> None:
        url = f"{base_url}/robots.txt"
        try:
            response = await self._send(url)
        except REQUEST_ERRORS as e:
            raise RobotsUnavailable(f"{url}: {e!r}") from e
        # RFC 9309는 4xx를 "제한 없음"으로 보지만, 이슈에서 정한 대로 200이 아니면(넘겨주기·404 포함) 받지 못한 것으로
        # 보고 멈춘다
        if response.status_code != 200:
            raise RobotsUnavailable(f"{url}: HTTP {response.status_code}")
        # robots.txt는 UTF-8이다(RFC 9309). BOM을 떼지 않으면 첫 묶음의 규칙을 놓친다
        text = response.content.decode("utf-8-sig", "replace")
        # 200으로 온 차단·점검 안내는 규칙이 하나도 없는 robots.txt로 읽혀 모두 허락된다
        lines = [line for line in text.splitlines() if line.split("#")[0].strip()]
        if text.lstrip().startswith("<") or (lines and not any(_ROBOTS_LINE.match(line) for line in lines)):
            raise RobotsUnavailable(f"{url}: robots.txt가 아닌 내용이 왔다")
        # 표준 라이브러리 해석기는 와일드카드(*·$)와 소수 Crawl-delay를 읽지 못해 RFC 9309를 따르는 protego로 읽는다
        robots = Protego.parse(_AGENT_LINE.sub(_plain_agents, text))
        delay = robots.crawl_delay(USER_AGENT) or 0.0
        request_rate = robots.request_rate(USER_AGENT)
        if request_rate is not None and request_rate.requests > 0:
            delay = max(delay, request_rate.seconds / request_rate.requests)
        if robots.visit_time(USER_AGENT) is not None:
            raise RobotsUnavailable(f"{url}: 방문 시간대(Visit-time)를 정해 두었는데 따르는 기능이 없다")
        if delay > MAX_ROBOTS_DELAY_SECONDS:
            raise RobotsUnavailable(
                f"{url}: 요청 간격 {delay:g}초를 요구한다(따를 수 있는 상한 {MAX_ROBOTS_DELAY_SECONDS:g}초)"
            )
        self._min_delay = max(self._min_delay, delay)
        self._max_delay = max(self._max_delay, self._min_delay)
        self._robots = robots

    def allowed(self, url: str) -> bool:
        if self._robots is None:
            raise RuntimeError("load_robots를 먼저 부른다")
        return self._robots.can_fetch(url, USER_AGENT)

    async def get(self, url: str) -> httpx2.Response:
        if not self.allowed(url):
            raise Disallowed(url)
        response = await self._send(url)
        if response.status_code == 429:
            raise TooManyRequests(url)
        return response

    async def _send(self, url: str) -> httpx2.Response:
        async with self._lock:
            if self._requested:
                await self._sleep(self._uniform(self._min_delay, self._max_delay))
            self._requested = True
            return await self._http.get(url)
