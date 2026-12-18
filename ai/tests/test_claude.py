from pathlib import Path

import httpx2
import pytest
from anthropic import WorkloadIdentityError
from fake_claude import MODEL, FakeClaude, claude_error, claude_message
from pydantic import BaseModel

from naengo_ai.collect.claude import Answer, Claude, ClaudeFailed, ClaudeNoAnswer, ClaudeSettings, ClaudeUnavailable

pytestmark = pytest.mark.anyio


class Toy(BaseModel):
    name: str
    count: int


async def ask(fake: FakeClaude, settings: ClaudeSettings | None = None) -> Answer[Toy]:
    async with fake.client(settings) as claude:
        return await claude.ask(system="가짜 지시", message="가짜 물음", output=Toy)


async def test_정한_모양으로_답을_받고_답한_모델을_함께_낸다():
    fake = FakeClaude(claude_message({"name": "가짜", "count": 2}, model="claude-opus-5"))

    answer = await ask(fake)

    assert (answer.output, answer.model) == (Toy(name="가짜", count=2), "claude-opus-5")
    [request] = fake.requests
    assert request["model"] == MODEL
    assert request["output_config"]["format"]["type"] == "json_schema"
    assert request["fallbacks"] == "default"


async def test_모델은_설정으로_바꾼다():
    fake = FakeClaude(claude_message({"name": "가짜", "count": 2}))

    await ask(fake, ClaudeSettings(anthropic_api_key="fake-key", claude_model="claude-sonnet-5-5"))

    assert fake.requests[0]["model"] == "claude-sonnet-5-5"


@pytest.mark.parametrize("status", [401, 402, 403, 404, 429])
async def test_다음_요청도_똑같이_실패할_오류는_ClaudeUnavailable(status):
    with pytest.raises(ClaudeUnavailable, match=str(status)):
        await ask(FakeClaude(claude_error(status)))


@pytest.mark.parametrize(
    "reply",
    [
        claude_error(400),
        claude_error(500),
        claude_error(529),
        httpx2.ReadTimeout("가짜 시간 초과"),
        httpx2.ConnectError("가짜 연결 실패"),
        claude_message(None, stop_reason="refusal"),
        claude_message({"name": "가짜", "count": 2}, stop_reason="refusal"),
        claude_message("죄송하지만 할 수 없습니다", stop_reason="refusal"),
        claude_message('{"name": "가짜", "cou', stop_reason="max_tokens"),
        claude_message({"name": "가짜"}),
        claude_message(None),
        httpx2.Response(200, text='{"id":', headers={"Content-Type": "application/json"}),
        httpx2.Response(200, text="<html>", headers={"Content-Type": "text/html"}),
        httpx2.Response(200, json={"type": "error"}),
    ],
    ids=[
        "400",
        "500",
        "529",
        "시간 초과",
        "연결 실패",
        "글 없는 거절",
        "모양이 맞는 거절",
        "글로 온 거절",
        "잘린 응답",
        "모양이 다른 응답",
        "글 없는 응답",
        "깨진 JSON",
        "HTML",
        "Claude의 응답이 아닌 JSON",
    ],
)
async def test_이_요청만의_실패는_ClaudeFailed(reply):
    with pytest.raises(ClaudeFailed):
        await ask(FakeClaude(reply))


async def test_확인에_걸린_답은_ClaudeFailed이고_연달아_실패한_수에_센다():
    fake = FakeClaude(*[claude_message({"name": "가짜", "count": 2})] * 10)
    async with fake.client() as claude:
        for _ in range(10):
            with pytest.raises(ClaudeFailed, match="count가 2다"):
                await claude.ask(system="", message="", output=Toy, check=lambda toy: f"count가 {toy.count}다")
        with pytest.raises(ClaudeUnavailable, match="10번 연달아"):
            await claude.ask(system="", message="", output=Toy)


@pytest.mark.parametrize(
    ("reply", "expected"),
    [
        (claude_error(400), True),
        (claude_error(413), True),
        (claude_error(408), True),
        (claude_error(409), True),
        (claude_error(529), True),
        (httpx2.ConnectError("가짜 연결 실패"), True),
        (claude_message(None, stop_reason="refusal"), False),
        (claude_message({"name": "가짜"}), False),
    ],
    ids=["400", "413", "408", "409", "529", "연결 실패", "거절", "모양이 다른 응답"],
)
async def test_답을_받지_못한_실패는_ClaudeNoAnswer로_받은_답을_못_쓰는_실패와_구분한다(reply, expected):
    with pytest.raises(ClaudeFailed) as raised:
        await ask(FakeClaude(reply))
    assert isinstance(raised.value, ClaudeNoAnswer) is expected


async def test_count_bad_answer가_False면_받은_답을_못_쓴_실패만_연달아_실패한_수에_넣지_않는다():
    refusal = claude_message(None, stop_reason="refusal")
    fake = FakeClaude(*[refusal] * 12, *[claude_error(529)] * 10)
    async with fake.client() as claude:
        for _ in range(12):
            with pytest.raises(ClaudeFailed, match="거절"):
                await claude.ask(system="", message="", output=Toy, count_bad_answer=False)
        for _ in range(10):
            with pytest.raises(ClaudeNoAnswer):
                await claude.ask(system="", message="", output=Toy, count_bad_answer=False)
        with pytest.raises(ClaudeUnavailable, match="10번 연달아"):
            await claude.ask(system="", message="", output=Toy)


async def test_부르다_난_예상하지_못한_오류는_어디서_났는지_로그에_남긴다(monkeypatch, caplog):
    async def broken(*args: object, **kwargs: object) -> None:
        raise TypeError("가짜 인자 오류")

    monkeypatch.setattr("anthropic.resources.beta.messages.AsyncMessages.parse", broken)

    with pytest.raises(ClaudeNoAnswer, match="가짜 인자 오류"):
        await ask(FakeClaude())
    [record] = [record for record in caplog.records if record.name == "naengo_ai.collect.claude"]
    assert record.exc_info is not None
    assert record.exc_info[0] is TypeError


async def test_모양이_다른_응답의_글을_오류에_옮기지_않는다():
    with pytest.raises(ClaudeFailed) as raised:
        await ask(FakeClaude(claude_message({"name": "비밀 원문", "count": "비밀 원문"})))

    assert "count" in str(raised.value)
    assert "비밀 원문" not in str(raised.value)


async def test_다른_모델이_대신_답한_응답도_받는다():
    reply = claude_message({"name": "가짜", "count": 2}, model="claude-opus-5")
    body = reply.json()
    body["content"].insert(
        0,
        {
            "type": "fallback",
            "from": {"model": MODEL},
            "to": {"model": "claude-opus-5"},
            "trigger": {"type": "refusal", "category": "bio"},
        },
    )

    answer = await ask(FakeClaude(httpx2.Response(200, json=body)))

    assert (answer.output.name, answer.model) == ("가짜", "claude-opus-5")


async def test_연달아_10번_실패하면_더_보내지_않고_사이에_답을_받으면_다시_센다():
    refusal = claude_message(None, stop_reason="refusal")
    failures = [
        *[claude_error(400), claude_error(529), httpx2.ConnectError("가짜 연결 실패")] * 2,
        *[refusal, claude_message({"name": "가짜"}), claude_message(None)],
    ]
    ok = claude_message({"name": "가짜", "count": 2})
    fake = FakeClaude(*failures, ok, *failures, claude_error(400))
    async with fake.client() as claude:

        async def once() -> str:
            try:
                await claude.ask(system="가짜 지시", message="가짜 물음", output=Toy)
            except ClaudeFailed:
                return "실패"
            except ClaudeUnavailable:
                return "멈춤"
            return "답"

        results = [await once() for _ in range(21)]

    assert results == ["실패"] * 9 + ["답"] + ["실패"] * 10 + ["멈춤"]
    assert len(fake.requests) == 20


@pytest.fixture
def no_credentials(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """환경변수와 로그인 프로필이 하나도 없는 컴퓨터."""
    for name in (
        "ANTHROPIC_API_KEY",
        "ANTHROPIC_AUTH_TOKEN",
        "ANTHROPIC_PROFILE",
        "ANTHROPIC_CONFIG_DIR",
        "ANTHROPIC_FEDERATION_RULE_ID",
        "XDG_CONFIG_HOME",
    ):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("HOME", str(tmp_path))


async def test_자격_증명이_없으면_부르지_않고_ClaudeUnavailable(no_credentials):
    fake = FakeClaude()

    with pytest.raises(ClaudeUnavailable, match="ant auth login"):
        await ask(fake, ClaudeSettings())
    assert fake.requests == []


async def test_로그인_프로필을_읽지_못해도_ClaudeUnavailable(no_credentials, monkeypatch):
    monkeypatch.setenv("ANTHROPIC_PROFILE", "없는프로필")

    with pytest.raises(ClaudeUnavailable):
        await ask(FakeClaude(), ClaudeSettings())


@pytest.mark.parametrize(("status", "expected"), [(503, ClaudeNoAnswer), (400, ClaudeUnavailable)])
async def test_로그인_토큰을_새로_못_받으면_잠깐의_서버_오류만_넘어간다(status, expected, monkeypatch):
    async def refresh_failed(*args: object, **kwargs: object) -> None:
        raise WorkloadIdentityError("가짜", status_code=status)

    monkeypatch.setattr("anthropic.resources.beta.messages.AsyncMessages.parse", refresh_failed)

    with pytest.raises(expected):
        await ask(FakeClaude())


# SDK가 만들다 만 클라이언트를 치우면서 경고를 낸다
@pytest.mark.filterwarnings("ignore::pytest.PytestUnraisableExceptionWarning")
async def test_클라이언트를_만들지_못하면_ClaudeUnavailable(monkeypatch):
    monkeypatch.setenv("SSL_CERT_FILE", "/없는/인증서.pem")

    async with Claude(ClaudeSettings(anthropic_api_key="fake-key")) as claude:
        with pytest.raises(ClaudeUnavailable, match="FileNotFoundError"):
            await claude.ask(system="", message="", output=Toy)


async def test_묻지_않으면_자격_증명이_없어도_된다(no_credentials):
    async with Claude(ClaudeSettings()):
        pass
