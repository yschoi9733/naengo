from typing import Any

import httpx2
import pytest
from fake_claude import BACKEND, MODEL, TOKEN, FakeBackend, FakeClaude, claude_error, claude_message, ingredient
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine
from test_collect_draft import add_page, fake_draft, item

from naengo_ai.collect import match as match_module
from naengo_ai.collect.backend import BackendUnavailable
from naengo_ai.collect.draft_store import DraftStore
from naengo_ai.collect.match import MatchResult, match_drafts, name_key
from naengo_ai.collect.models import RecipeDraft

pytestmark = pytest.mark.anyio


def alias(name: str, ingredient_id: int, ingredient_name: str) -> dict[str, Any]:
    suggestion = {"kind": "alias", "ingredient_id": ingredient_id, "ingredient_name": ingredient_name}
    return {"asked_name": name, "suggestion": suggestion}


def new(name: str, *allergens: str) -> dict[str, Any]:
    return {
        "asked_name": name,
        "suggestion": {"kind": "new", "standard_name": name, "allergens": list(allergens)},
    }


def suggestions(*items: dict[str, Any], **changes: Any) -> httpx2.Response:
    return claude_message({"suggestions": list(items)}, **changes)


async def add_draft(engine: AsyncEngine, recipe_id: str, *names: str) -> None:
    await add_page(engine, recipe_id)
    draft = RecipeDraft.model_validate(fake_draft(ingredients=[item(name, 1) for name in names]))
    store = DraftStore(engine)
    async for page in store.pages_without_draft():
        assert await store.add_draft(page.page_id, draft, model=MODEL)


async def match(engine: AsyncEngine, backend: FakeBackend, claude: FakeClaude) -> MatchResult:
    async with claude.client() as client:
        return await match_drafts(DraftStore(engine), backend.client(), client)


async def saved(engine: AsyncEngine) -> dict[str, Any]:
    async with engine.connect() as connection:
        rows = await connection.execute(text("SELECT name, name_key, suggestion, model FROM unmatched_names"))
        return {row.name: (row.name_key, row.suggestion, row.model) for row in rows}


@pytest.mark.parametrize(
    "name",
    [
        "LA대파",
        "la 대파",
        "\N{FULLWIDTH LATIN CAPITAL LETTER L}A대\u3000파 ",
        "LA대\u200b파\ufe0f",
        "la\u1103\u1162\u1111\u1161",
    ],
)
async def test_공백과_대소문자와_유니코드_표기만_다른_이름은_같게_본다(name):
    assert name_key(name) == "la대파"


async def test_표준_이름이나_다른_이름과_공백만_다르면_맞추고_GET만_보낸다(engine: AsyncEngine):
    await add_draft(engine, "101", "가짜 대파", "가짜쪽파")
    backend = FakeBackend([ingredient(1, "가짜대파"), ingredient(2, "가짜실파", aliases=["가짜 쪽파"])])

    result = await match(engine, backend, FakeClaude())

    assert result == MatchResult(drafts=1, matched_drafts=1)
    assert result.ok
    assert sorted((r.method, str(r.url), r.headers.get("X-Internal-Token")) for r in backend.requests) == [
        ("GET", f"{BACKEND}/api/v1/allergens", None),
        ("GET", f"{BACKEND}/internal/v1/ingredients", TOKEN),
    ]


async def test_못_찾은_이름은_한_줄씩_제안과_저장하고_다시_돌리면_묻지_않는다(engine: AsyncEngine):
    await add_draft(engine, "101", "가짜 간장", "가짜대파")
    await add_draft(engine, "102", "가짜간장", "가짜파")
    await add_draft(engine, "103", "가짜대파")
    backend = FakeBackend([ingredient(1, "가짜대파")])
    fake = FakeClaude(
        suggestions(new("가짜 간장", "SOYBEAN", "WHEAT"), alias("가짜파", 1, "가짜대파"), model="claude-opus-5")
    )

    result = await match(engine, backend, fake)

    assert result == MatchResult(drafts=3, matched_drafts=1, unmatched=2, suggested=2)
    assert fake.messages == [{"names": ["가짜 간장", "가짜파"], "already_suggested": []}]
    assert await saved(engine) == {
        "가짜 간장": (
            "가짜간장",
            {"kind": "new", "standard_name": "가짜 간장", "allergens": ["SOYBEAN", "WHEAT"]},
            "claude-opus-5",
        ),
        "가짜파": ("가짜파", {"kind": "alias", "ingredient_id": 1, "ingredient_name": "가짜대파"}, "claude-opus-5"),
    }

    await add_draft(engine, "104", "가짜두부")
    again = FakeClaude(suggestions(new("가짜두부", "SOYBEAN")))
    assert await match(engine, backend, again) == MatchResult(drafts=4, matched_drafts=1, unmatched=3, suggested=1)
    suggested = [{"standard_name": "가짜 간장", "allergens": ["SOYBEAN", "WHEAT"]}]
    assert again.messages == [{"names": ["가짜두부"], "already_suggested": suggested}]
    assert backend.requests and all(request.method == "GET" for request in backend.requests)


async def test_사전과_알레르기_코드_목록을_지시문에_싣는다(engine: AsyncEngine):
    await add_draft(engine, "101", "가짜파")
    backend = FakeBackend([ingredient(7, "가짜대파", aliases=["가짜왕파"], allergens=["EGG"])])
    fake = FakeClaude(suggestions(alias("가짜파", 7, "가짜대파")))

    await match(engine, backend, fake)

    system = fake.requests[0]["system"][0]["text"]
    assert '{"id": 7, "name": "가짜대파", "aliases": ["가짜왕파"], "allergens": ["EGG"]}' in system
    assert '{"code": "SOYBEAN", "name": "대두"}' in system


@pytest.mark.parametrize(
    "answers",
    [
        [alias("가짜파", 99, "가짜대파")],
        [alias("가짜파", 1, "가짜양파")],
        [new("가짜파", "SOYBEAN", "없는코드")],
        [{**new("가짜파"), "suggestion": {"kind": "new", "standard_name": "가짜 대파", "allergens": []}}],
        [],
        [alias("가짜파", 1, "가짜대파"), new("가짜파")],
        [new("묻지 않은 이름")],
    ],
    ids=[
        "사전에 없는 id",
        "id와 다른 이름",
        "목록에 없는 코드",
        "사전에 있는 표준 이름",
        "제안 없음",
        "제안 둘",
        "다른 이름",
    ],
)
async def test_쓸_수_없는_제안은_그_이름만_저장하지_않고_실패로_센다(answers, engine: AsyncEngine):
    await add_draft(engine, "101", "가짜파", "가짜두부")
    fake = FakeClaude(suggestions(*answers, new("가짜두부", "SOYBEAN")))

    result = await match(engine, FakeBackend([ingredient(1, "가짜대파")]), fake)

    assert result == MatchResult(drafts=1, unmatched=2, suggested=1, failed=1)
    assert not result.ok
    assert list(await saved(engine)) == ["가짜두부"]


async def test_실패한_묶음은_반으로_나눠_다시_묻고_하나만_남으면_실패로_센다(engine: AsyncEngine, monkeypatch):
    monkeypatch.setattr(match_module, "NAMES_PER_REQUEST", 3)
    await add_draft(engine, "101", "가짜하나", "가짜둘", "가짜셋", "가짜넷")
    refusal = claude_message(None, stop_reason="refusal")
    fake = FakeClaude(
        refusal, suggestions(new("가짜하나")), refusal, refusal, suggestions(new("가짜셋")), suggestions(new("가짜넷"))
    )

    result = await match(engine, FakeBackend(), fake)

    assert [message["names"] for message in fake.messages] == [
        ["가짜하나", "가짜둘", "가짜셋"],
        ["가짜하나"],
        ["가짜둘", "가짜셋"],
        ["가짜둘"],
        ["가짜셋"],
        ["가짜넷"],
    ]
    assert result == MatchResult(drafts=1, unmatched=4, suggested=3, failed=1)
    assert sorted(await saved(engine)) == ["가짜넷", "가짜셋", "가짜하나"]


@pytest.mark.parametrize("status", [529, 400, 413])
async def test_답을_못_받은_묶음은_나누지_않고_실패로_센다(status, engine: AsyncEngine, monkeypatch):
    monkeypatch.setattr(match_module, "NAMES_PER_REQUEST", 2)
    await add_draft(engine, "101", "가짜하나", "가짜둘", "가짜셋")
    fake = FakeClaude(claude_error(status), suggestions(new("가짜셋")))

    result = await match(engine, FakeBackend(), fake)

    assert result == MatchResult(drafts=1, unmatched=3, suggested=1, failed=2)


async def test_나눠_다시_묻는_사이의_실패로는_멈추지_않는다(engine: AsyncEngine, monkeypatch):
    monkeypatch.setattr(match_module, "NAMES_PER_REQUEST", 16)
    names = [f"가짜{number:02}" for number in range(1, 17)]
    await add_draft(engine, "101", *names)
    refusal = claude_message(None, stop_reason="refusal")
    # 앞 8개는 늘 거절된다. 16개 묶음부터 하나씩 남을 때까지 나눠 묻는 동안 거절이 16번 이어진다
    fake = FakeClaude(*[refusal] * 16, suggestions(*(new(name) for name in names[8:])))

    result = await match(engine, FakeBackend(), fake)

    assert result == MatchResult(drafts=1, unmatched=16, suggested=8, failed=8)
    assert fake.messages[-1]["names"] == names[8:]


async def test_쓸_수_있는_제안이_하나도_없는_묶음은_나눠_다시_묻는다(engine: AsyncEngine):
    await add_draft(engine, "101", "가짜하나", "가짜둘")
    fake = FakeClaude(suggestions(), suggestions(new("가짜하나")), suggestions(alias("가짜둘", 99, "가짜")))

    result = await match(engine, FakeBackend(), fake)

    assert result == MatchResult(drafts=1, unmatched=2, suggested=1, failed=1)


async def test_멈출_오류면_더_부르지_않고_앞서_받은_제안은_남긴다(engine: AsyncEngine, monkeypatch):
    monkeypatch.setattr(match_module, "NAMES_PER_REQUEST", 1)
    await add_draft(engine, "101", "가짜달걀", "가짜계란", "가짜두부")
    fake = FakeClaude(suggestions(new("가짜달걀", "EGG")), claude_error(429))

    result = await match(engine, FakeBackend(), fake)

    assert (result.unmatched, result.suggested, result.failed, len(fake.requests)) == (3, 1, 0, 2)
    assert "429" in result.stopped
    assert not result.ok
    assert fake.messages[1]["already_suggested"] == [{"standard_name": "가짜달걀", "allergens": ["EGG"]}]


async def test_사전에_들어간_제안은_앞서_제안한_재료로_넘기지_않는다(engine: AsyncEngine):
    await add_draft(engine, "101", "가짜계란")
    await match(engine, FakeBackend(), FakeClaude(suggestions(new("가짜계란", "EGG"))))
    await add_draft(engine, "102", "가짜왕란")
    fake = FakeClaude(suggestions(alias("가짜왕란", 1, "가짜계란")))

    await match(engine, FakeBackend([ingredient(1, "가짜계란", allergens=["EGG"])]), fake)

    assert fake.messages == [{"names": ["가짜왕란"], "already_suggested": []}]


async def test_공백만_다른_이름이_서로_다른_재료에_있으면_맞추지_않고_묻지도_않는다(engine: AsyncEngine, caplog):
    await add_draft(engine, "101", "가짜파")
    backend = FakeBackend([ingredient(1, "가짜 파"), ingredient(2, "가짜쪽파", aliases=["가짜파"])])

    assert await match(engine, backend, FakeClaude()) == MatchResult(drafts=1, unmatched=1)
    assert "서로 다른 재료" in caplog.text


async def test_표준_이름은_같은데_알레르기_코드가_다른_제안이_있으면_경고한다(engine: AsyncEngine, caplog):
    await add_draft(engine, "101", "가짜달걀", "가짜계란")
    second = {**new("가짜계란"), "suggestion": {"kind": "new", "standard_name": "가짜 달걀", "allergens": []}}

    result = await match(engine, FakeBackend(), FakeClaude(suggestions(new("가짜달걀", "EGG"), second)))

    assert result.suggested == 2
    assert "알레르기 코드가 서로 다르다: '가짜달걀' [(), ('EGG',)]" in caplog.text

    caplog.clear()
    await match(engine, FakeBackend([ingredient(1, "가짜달걀", allergens=["EGG"])]), FakeClaude())
    assert "알레르기 코드가 서로 다르다" not in caplog.text


async def test_한_재료의_이름끼리_공백만_다르면_그_재료로_맞춘다(engine: AsyncEngine):
    await add_draft(engine, "101", "가짜파")
    backend = FakeBackend([ingredient(1, "가짜파", aliases=["가짜 파"])])

    assert await match(engine, backend, FakeClaude()) == MatchResult(drafts=1, matched_drafts=1)


@pytest.mark.parametrize(
    "reply",
    [httpx2.Response(401), httpx2.Response(500), httpx2.Response(200, text="<html>"), httpx2.ConnectError("가짜")],
    ids=["401", "500", "JSON이 아님", "연결 실패"],
)
@pytest.mark.parametrize("which", ["ingredients_reply", "allergens_reply"])
async def test_목록을_받지_못하면_맞추지_않고_멈춘다(which, reply, engine: AsyncEngine):
    await add_draft(engine, "101", "가짜파")
    fake = FakeClaude()

    with pytest.raises(BackendUnavailable):
        await match(engine, FakeBackend(**{which: reply}), fake)
    assert fake.requests == []
