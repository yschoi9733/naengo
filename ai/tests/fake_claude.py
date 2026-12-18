"""Claude와 Spring 대신 쓰는 가짜. 진짜 SDK와 클라이언트에 가짜 전송을 끼워, 네트워크와 비용 없이 돌린다."""

import json
from collections.abc import Callable
from typing import Any

import httpx2
from anthropic import DefaultAsyncHttpxClient
from pydantic import SecretStr

from naengo_ai.collect.backend import BackendClient, BackendSettings
from naengo_ai.collect.claude import Claude, ClaudeSettings

MODEL = "claude-opus-5-5"
BACKEND = "http://backend.example"
TOKEN = "fake-internal-token"

Reply = httpx2.Response | Exception | Callable[[dict[str, Any]], httpx2.Response]


def claude_message(output: Any, *, model: str = MODEL, stop_reason: str = "end_turn") -> httpx2.Response:
    """Claude가 준 응답. output은 구조화 출력(객체)이거나 글 그대로이고, None이면 글이 없는 응답이다."""
    text = output if isinstance(output, str) else json.dumps(output, ensure_ascii=False)
    details = {"type": "refusal", "category": "bio", "explanation": "가짜"} if stop_reason == "refusal" else None
    return httpx2.Response(
        200,
        json={
            "id": "msg_fake",
            "type": "message",
            "role": "assistant",
            "model": model,
            "content": [] if output is None else [{"type": "text", "text": text}],
            "stop_reason": stop_reason,
            "stop_sequence": None,
            "stop_details": details,
            "usage": {"input_tokens": 1, "output_tokens": 1},
        },
    )


def claude_error(status: int) -> httpx2.Response:
    return httpx2.Response(status, json={"type": "error", "error": {"type": "fake_error", "message": "가짜 오류"}})


class FakeClaude:
    """응답을 차례로 정해 두고, 들어온 요청 본문을 남긴다. 정해 둔 것보다 많이 부르면 실패한다."""

    def __init__(self, *replies: Reply) -> None:
        self._replies = list(replies)
        self.requests: list[dict[str, Any]] = []

    @property
    def messages(self) -> list[Any]:
        return [json.loads(request["messages"][0]["content"]) for request in self.requests]

    def client(self, settings: ClaudeSettings | None = None) -> Claude:
        return Claude(
            settings or ClaudeSettings(anthropic_api_key=SecretStr("fake-key"), claude_model=MODEL),
            http_client=DefaultAsyncHttpxClient(transport=httpx2.MockTransport(self._handle)),
            max_retries=0,
        )

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        body = json.loads(request.content)
        self.requests.append(body)
        if not self._replies:
            raise AssertionError("정해 둔 것보다 Claude를 많이 불렀다")
        reply = self._replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return reply(body) if callable(reply) else reply


ALLERGENS = [{"code": "SOYBEAN", "name": "대두"}, {"code": "WHEAT", "name": "밀"}, {"code": "EGG", "name": "알류"}]


def ingredient(
    ingredient_id: int, name: str, *, aliases: list[str] | None = None, allergens: list[str] | None = None
) -> dict[str, Any]:
    return {"id": ingredient_id, "name": name, "aliases": aliases or [], "allergens": allergens or []}


class FakeBackend:
    def __init__(
        self,
        ingredients: list[dict[str, Any]] | None = None,
        *,
        ingredients_reply: httpx2.Response | Exception | None = None,
        allergens_reply: httpx2.Response | Exception | None = None,
    ) -> None:
        self._routes = {
            "/internal/v1/ingredients": ingredients_reply or httpx2.Response(200, json=ingredients or []),
            "/api/v1/allergens": allergens_reply or httpx2.Response(200, json=ALLERGENS),
        }
        self.requests: list[httpx2.Request] = []

    def client(self) -> BackendClient:
        http = httpx2.AsyncClient(transport=httpx2.MockTransport(self._handle))
        return BackendClient(http, BackendSettings(backend_url=f"{BACKEND}/", internal_api_token=SecretStr(TOKEN)))

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        reply = self._routes[request.url.path]
        if isinstance(reply, Exception):
            raise reply
        return reply
