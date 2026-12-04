import asyncio
import math
import random
import re
from collections.abc import Awaitable, Callable

import httpx2
from protego import Protego

USER_AGENT = "NaengoBot"
MIN_DELAY_SECONDS = 1.0
DEFAULT_MAX_DELAY_SECONDS = 2.0  # 최소 간격이 이보다 길면 최소 간격을 쓴다
# robots.txt가 이보다 긴 간격을 요구하면 따를 수 없는 것으로 보고 수집하지 않는다(몇백 개도 며칠 걸린다)
MAX_ROBOTS_DELAY_SECONDS = 60.0
REQUEST_TIMEOUT_SECONDS = 20.0  # 연결·읽기 한 번마다
TOTAL_TIMEOUT_SECONDS = 60.0  # 요청 하나 전체. 조금씩 흘려보내는 응답은 위 제한에 걸리지 않는다
# 압축을 푼 본문의 상한. 만개의레시피는 레시피 페이지가 300KB쯤, 목록 장이 150KB쯤이다
MAX_BODY_BYTES = 10 * 1024 * 1024


class BodyTooLarge(Exception):
    """응답 본문이 MAX_BODY_BYTES를 넘는다."""


# 요청이 실패했다는 예외. InvalidURL과 전체 시간 초과(TimeoutError)는 HTTPError가 아니라 따로 적는다
REQUEST_ERRORS = (httpx2.HTTPError, httpx2.InvalidURL, TimeoutError, BodyTooLarge)

# 아는 모양의 robots.txt 줄(주석과 앞뒤 공백을 뗀 것). 해석기(protego)는 모르는 줄과 값을 조용히 버려서, 막힌 주소를
# 요청하거나 간격을 어길 수 있다. 여기에 맞지 않는 줄이 하나라도 있으면 수집하지 않는다
_ROBOTS_LINE = re.compile(
    r"""
    user-agent\s*:\s*(?P<agent>\*|[a-z][a-z0-9_.-]*)
    | (?P<rule>(?:allow|disallow)\s*:\s*(?:[/*][!-~]*)?
        | (?P<delay>crawl-delay)\s*:\s*[0-9]{1,6}(?:\.[0-9]{1,6})?
        | (?P<rate>request-rate)\s*:\s*[1-9][0-9]{0,5}/[1-9][0-9]{0,5}[smh]?)
    | sitemap\s*:\s*https?://[!-~]+
    """,
    re.IGNORECASE | re.VERBOSE | re.ASCII,
)


class RobotsUnavailable(Exception):
    """robots.txt를 받지 못했거나 따를 수 없다. 이때는 페이지를 하나도 요청하지 않는다."""


class ServerBusy(Exception):
    """사이트가 429(요청이 너무 많음)나 503(일시적으로 처리 불가)을 돌려줬다. 더 보내지 않고 멈춘다."""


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


def _check_robots(url: str, text: str) -> None:
    agents: set[str] = set()
    group_delays: set[str] = set()
    group_has_rule = False
    for line in text.splitlines():
        line = line.split("#", 1)[0].strip()
        if not line:
            continue
        match = _ROBOTS_LINE.fullmatch(line)
        if match is None:
            raise RobotsUnavailable(f"{url}: 모르는 줄이 있다: {line[:80]!r}")
        if match["agent"]:
            agent = match["agent"].lower()
            # protego는 우리 이름의 앞부분만 적힌 묶음(Naengo 등)도 우리 것으로 본다. 중간·끝 부분(Bot 등)은 보지 않는다
            if agent != USER_AGENT.lower() and USER_AGENT.lower().startswith(agent):
                raise RobotsUnavailable(f"{url}: 우리에게 적용할지 알 수 없는 이름이다: {line[:80]!r}")
            if agent in agents:
                raise RobotsUnavailable(f"{url}: 같은 이름이 두 번 나온다: {line[:80]!r}")
            agents.add(agent)
            if group_has_rule:
                group_has_rule = False
                group_delays.clear()
        elif match["rule"]:
            if not agents:
                raise RobotsUnavailable(f"{url}: 누구에게 적용할지(User-agent) 알 수 없는 규칙이 있다: {line[:80]!r}")
            group_has_rule = True
            # protego는 한 묶음의 간격 줄이 겹치면 나중 값만 쓴다
            if kind := match["delay"] or match["rate"]:
                if kind.lower() in group_delays:
                    raise RobotsUnavailable(f"{url}: 한 묶음에 간격이 두 번 나온다: {line[:80]!r}")
                group_delays.add(kind.lower())


class PoliteClient:
    """한 사이트에 한 번에 하나씩, 요청 사이에 쉬면서 robots.txt가 허락한 주소만 요청한다."""

    def __init__(
        self,
        http: httpx2.AsyncClient,
        *,
        min_delay: float = MIN_DELAY_SECONDS,
        max_delay: float | None = None,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
        uniform: Callable[[float, float], float] = random.uniform,
    ) -> None:
        if max_delay is None:
            max_delay = max(DEFAULT_MAX_DELAY_SECONDS, min_delay)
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
        try:
            text = response.content.decode("utf-8-sig")  # robots.txt는 UTF-8이다(RFC 9309)
        except UnicodeDecodeError as e:
            raise RobotsUnavailable(f"{url}: UTF-8이 아니다") from e
        _check_robots(url, text)
        # 표준 라이브러리 해석기는 와일드카드(*·$)와 소수 Crawl-delay를 읽지 못해 RFC 9309를 따르는 protego로 읽는다
        robots = Protego.parse(text)
        delay = robots.crawl_delay(USER_AGENT) or 0.0
        request_rate = robots.request_rate(USER_AGENT)
        if request_rate is not None and request_rate.requests > 0:
            delay = max(delay, request_rate.seconds / request_rate.requests)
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
        if response.status_code in (429, 503):
            raise ServerBusy(f"{url} (HTTP {response.status_code})")
        return response

    async def _send(self, url: str) -> httpx2.Response:
        async with self._lock:
            if self._requested:
                await self._sleep(self._uniform(self._min_delay, self._max_delay))
            self._requested = True
            async with asyncio.timeout(TOTAL_TIMEOUT_SECONDS):
                return await self._get_limited(url)

    async def _get_limited(self, url: str) -> httpx2.Response:
        async with self._http.stream("GET", url) as response:
            body = bytearray()
            async for chunk in response.aiter_bytes():
                body += chunk
                if len(body) > MAX_BODY_BYTES:
                    raise BodyTooLarge(f"{url}: 본문이 {MAX_BODY_BYTES:,}바이트를 넘는다")
        # 받은 본문은 압축을 푼 것이라, 다시 풀지 않게 압축·길이 머리글을 빼고 응답을 새로 만든다
        headers = [
            (name, value)
            for name, value in response.headers.multi_items()
            if name.lower() not in ("content-encoding", "content-length", "transfer-encoding")
        ]
        return httpx2.Response(response.status_code, headers=headers, content=bytes(body), request=response.request)
