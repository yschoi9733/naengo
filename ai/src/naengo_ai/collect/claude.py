import logging
from collections.abc import Callable
from pathlib import Path
from types import TracebackType
from typing import Self

import httpx2
from anthropic import (
    DEFAULT_MAX_RETRIES,
    AnthropicError,
    APIError,
    APIStatusError,
    AsyncAnthropic,
    WorkloadIdentityError,
)
from pydantic import BaseModel, ValidationError

from naengo_ai.settings import REPO_ENV_FILE, HeaderSecret, LocalSettings, load_settings

logger = logging.getLogger(__name__)

# 생각한 토큰도 여기에 든다. 레시피 초안 하나의 출력은 천 토큰쯤이다
MAX_TOKENS = 16000
# 다음 요청도 똑같이 실패하는 응답: 인증 실패, 결제 문제, 권한 없음, 없는 모델, 요청 한도 초과(SDK가 알아서 다시 보낸
# 뒤에도 풀리지 않은 것)
_STOP_STATUSES = (401, 402, 403, 404, 429)
# 그 밖의 실패도 인터넷이 끊겼거나 고른 모델이 요청에 쓴 기능을 지원하지 않아(400) 모든 요청이 겪는 것일 수 있어서,
# 이만큼 연달아 실패하면 멈춘다
_MAX_FAILURES_IN_A_ROW = 10


class ClaudeSettings(LocalSettings):
    anthropic_api_key: HeaderSecret | None = None
    claude_model: str = "claude-opus-5-5"


def load_claude_settings(env_file: Path | None = REPO_ENV_FILE) -> ClaudeSettings:
    return load_settings(ClaudeSettings, "Claude API 설정을 읽지 못했다", env_file)


class ClaudeUnavailable(Exception):
    """다음 요청도 똑같이 실패한다. 더 부르지 않고 멈춘다."""


class ClaudeFailed(Exception):
    """이 요청만 실패했다."""


class ClaudeNoAnswer(ClaudeFailed):
    """서버 오류, 연결 실패, 받아들여지지 않은 요청(4xx)으로 답을 받지 못했다. 받은 답이 잘못된 것이 아니다."""


class Answer[T: BaseModel](BaseModel):
    output: T
    model: str  # 실제로 답한 모델. 거절되어 다른 모델이 대신 답했으면 그 모델이다


class Claude:
    """요청을 하나씩 보내 정해 둔 모양(Pydantic 모델)으로 답을 받는다."""

    def __init__(
        self,
        settings: ClaudeSettings,
        *,
        http_client: httpx2.AsyncClient | None = None,
        max_retries: int = DEFAULT_MAX_RETRIES,
    ) -> None:
        self._settings = settings
        self._http_client = http_client
        self._max_retries = max_retries
        self._client: AsyncAnthropic | None = None
        self._failures_in_a_row = 0

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self, kind: type[BaseException] | None, error: BaseException | None, trace: TracebackType | None
    ) -> None:
        if self._client is not None:
            await self._client.close()

    async def ask[T: BaseModel](
        self,
        *,
        system: str,
        message: str,
        output: type[T],
        check: Callable[[T], str | None] = lambda _: None,
        count_bad_answer: bool = True,
    ) -> Answer[T]:
        """check는 받은 답에서 쓸 수 없는 이유를 찾아 낸다. 이유가 있으면 실패로 보고 ClaudeFailed를 낸다.

        count_bad_answer가 False면, 받은 답을 쓸 수 없어 난 실패(거절, 모양이 다른 답, check에 걸린 답)는 연달아
        실패한 수에 넣지 않는다. 실패하면 나눠서 다시 물을 요청에 쓴다.
        """
        if self._failures_in_a_row >= _MAX_FAILURES_IN_A_ROW:
            raise ClaudeUnavailable(f"요청이 {self._failures_in_a_row}번 연달아 실패했다(이유는 로그에 있다)")
        client = self._connect()
        try:
            response = await client.beta.messages.parse(
                model=self._settings.claude_model,
                max_tokens=MAX_TOKENS,
                # 요청마다 같은 지시문은 캐시에서 읽게 한다
                system=[{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}],
                messages=[{"role": "user", "content": message}],
                output_config={"effort": "medium"},
                output_format=output,
                # 안전 분류기가 잘못 거절하면, 서버가 Anthropic이 권하는 다른 모델로 같은 요청을 다시 돌린다. 스트리밍이
                # 아니라서 거절한 모델이 쓰다 만 글은 응답에 오지 않는다
                fallbacks="default",
                betas=["server-side-fallback-2026-07-01"],
            )
        except APIStatusError as e:
            problem = f"HTTP {e.status_code} {e.type}: {e.api_message} (요청 {e.request_id})"
            if e.status_code in _STOP_STATUSES:
                raise ClaudeUnavailable(problem) from e
            raise self._failure(problem, ClaudeNoAnswer) from e
        except APIError as e:  # 연결 실패와 시간 초과 등
            raise self._failure(repr(e), ClaudeNoAnswer) from e
        except AnthropicError as e:  # 로그인 프로필의 토큰을 읽거나 새로 받지 못했다
            if isinstance(e, WorkloadIdentityError) and (e.status_code == 429 or (e.status_code or 0) >= 500):
                raise self._failure(f"로그인 토큰을 새로 받지 못했다: {e}", ClaudeNoAnswer) from e
            raise ClaudeUnavailable(f"Claude API 자격 증명을 쓸 수 없다: {e}") from e
        except ValidationError as e:
            # 오류를 그대로 옮기면 응답 글이 로그에 찍혀서, 어긋난 자리와 이유만 옮긴다
            problems = ", ".join(
                f"{'.'.join(map(str, error['loc'])) or '응답'}: {error['type']}" for error in e.errors()[:3]
            )
            raise self._failure(
                f"응답이 정한 모양이 아니다(거절하거나 max_tokens에서 잘린 글일 수 있다) — {problems}",
                counted=count_bad_answer,
            ) from None
        except (ValueError, AttributeError, TypeError) as e:
            # 깨진 JSON이나 HTML, Claude의 응답이 아닌 JSON이 200으로 오면 SDK가 이 오류를 그대로 낸다. 코드가 잘못되어
            # 난 오류일 수도 있어 어디서 났는지 남긴다. repr에는 헤더에 실은 비밀 값이 들어 있을 수 있어 str로 옮긴다
            logger.warning("Claude를 부르다 오류가 났다", exc_info=True)
            problem = f"요청을 보내지 못했거나 응답을 읽지 못했다: {type(e).__name__}: {e}"
            raise self._failure(problem, ClaudeNoAnswer) from e
        if response.stop_reason == "refusal":
            category = response.stop_details.category if response.stop_details else None
            raise self._failure(f"모델이 거절했다(분류 {category})", counted=count_bad_answer)
        if response.parsed_output is None:
            raise self._failure(f"응답에 글이 없다(stop_reason {response.stop_reason})", counted=count_bad_answer)
        if problem := check(response.parsed_output):
            raise self._failure(problem, counted=count_bad_answer)
        self._failures_in_a_row = 0
        return Answer(output=response.parsed_output, model=response.model)

    def _failure(self, problem: str, kind: type[ClaudeFailed] = ClaudeFailed, *, counted: bool = True) -> ClaudeFailed:
        if counted:
            self._failures_in_a_row += 1
        return kind(problem)

    def _connect(self) -> AsyncAnthropic:
        """처음 물을 때 클라이언트를 만든다. 물을 것이 없는 명령은 자격 증명 없이도 끝난다."""
        if self._client is None:
            key = self._settings.anthropic_api_key
            try:
                client = AsyncAnthropic(
                    api_key=key.get_secret_value() if key else None,
                    http_client=self._http_client,
                    max_retries=self._max_retries,
                )
            except AnthropicError as e:
                raise ClaudeUnavailable(f"Claude API 자격 증명을 읽지 못했다: {e}") from e
            except (OSError, ValueError, ImportError) as e:  # 인증서 경로나 프록시 설정이 잘못됐다
                raise ClaudeUnavailable(f"Claude API에 붙을 준비를 하지 못했다: {type(e).__name__}: {e}") from e
            # SDK는 자격 증명이 하나도 없으면 요청을 보낼 때에야 TypeError를 낸다
            if client.api_key is None and client.auth_token is None and client.credentials is None:
                raise ClaudeUnavailable(
                    "Claude API 자격 증명이 없다 — ant auth login으로 로그인하거나 레포 맨 위 .env의 "
                    "ANTHROPIC_API_KEY에 키를 둔다"
                )
            self._client = client
        return self._client
