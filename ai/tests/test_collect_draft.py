from datetime import UTC, datetime
from typing import Any

import httpx2
import pytest
from fake_claude import FakeClaude, claude_error, claude_message
from fake_site import fake_recipe
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine

from naengo_ai.collect import draft as cli
from naengo_ai.collect.draft import DraftResult, ingredient_lines, instruction_content, make_drafts
from naengo_ai.collect.draft_store import DraftStore
from naengo_ai.collect.models import RecipeDraft
from naengo_ai.collect.store import FetchedPage, PageStatus, PostgresPageStore

LINES = ["[가짜 양념]", "다진 가짜마늘 1큰술", "가짜소금, 가짜후추 약간"]


def item(display_name: str, source_line: int | None, **changes: Any) -> dict[str, Any]:
    fields = {"display_name": display_name, "match_name": display_name, "amount": "약간", "source_line": source_line}
    return {**fields, **changes}


def fake_draft(**changes: Any) -> dict[str, Any]:
    """LINES에 맞는 초안."""
    fields = {
        "title": "가짜볶음",
        "servings": 2,
        "cook_minutes": 10,
        "ingredients": [
            item("다진 가짜마늘", 2, match_name="가짜마늘", amount="1큰술"),
            item("가짜소금", 3),
            item("가짜후추", 3),
            item("가짜식용유", None, amount=None),
        ],
        "excluded_lines": [{"source_line": 1, "reason": "묶음 제목"}],
        "steps": ["가짜마늘을 볶는다."],
    }
    return {**fields, **changes}


async def add_page(
    engine: AsyncEngine, recipe_id: str, *, lines: Any = LINES, status: PageStatus = PageStatus.EXTRACTED
) -> None:
    extracted = status is PageStatus.EXTRACTED
    page = FetchedPage(
        source="가짜사이트",
        source_recipe_id=recipe_id,
        url=f"https://recipe.example/{recipe_id}",
        fetched_at=datetime(2026, 12, 1, tzinfo=UTC),
        status=status,
        recipe={**fake_recipe(f"가짜 요리 {recipe_id}"), "recipeIngredient": lines} if extracted else None,
    )
    assert await PostgresPageStore(engine).add(page)


async def make(engine: AsyncEngine, fake: FakeClaude, *, limit: int = 20) -> DraftResult:
    async with fake.client() as claude:
        return await make_drafts(DraftStore(engine), claude, limit=limit)


async def saved(engine: AsyncEngine) -> list[Any]:
    query = text(
        "SELECT p.source_recipe_id AS recipe_id, d.model, d.draft, d.created_at FROM recipe_drafts d "
        "JOIN raw_recipe_pages p ON p.id = d.raw_page_id ORDER BY d.id"
    )
    async with engine.connect() as connection:
        return list((await connection.execute(query)).all())


def test_재료_줄에_번호를_붙이고_한_항목에_든_여러_줄은_나눈다():
    lines = ["가짜 하나", " ", None, " 가짜 둘 \n가짜 셋"]

    assert ingredient_lines({"recipeIngredient": lines}) == {1: "가짜 하나", 2: "가짜 둘", 3: "가짜 셋"}


@pytest.mark.parametrize(
    ("value", "expected"),
    [
        ("가짜 하나\n\n가짜 둘", {1: "가짜 하나", 2: "가짜 둘"}),
        ([{"name": "가짜", "amount": 2}], {1: '{"name": "가짜", "amount": 2}'}),
        ([{"name": "가짜\u2028둘"}], {1: '{"name": "가짜\u2028둘"}'}),
        ([], {}),
        (None, {}),
    ],
    ids=["목록이 아닌 글", "글이 아닌 줄", "줄 구분 문자가 든 객체", "빈 목록", "없음"],
)
def test_재료_줄의_모양이_달라도_빠뜨리지_않는다(value, expected):
    assert ingredient_lines({"recipeIngredient": value}) == expected


def test_조리_단계에서_사진과_주소만_빼고_나머지는_그대로_넘긴다():
    instructions = [
        " 가짜 글 ",
        {"@type": "HowToStep", "text": "가짜 단계", "image": "https://img.example/1.jpg", "url": "https://a.example"},
        {"@type": "HowToStep", "position": 2, "text": "", "image": ["https://img.example/2.jpg"]},
        {
            "@type": "HowToSection",
            "name": "가짜 양념장",
            "itemListElement": [{"@type": "ListItem", "item": {"description": "가짜땅콩을 뿌린다", "text": " "}}],
        },
    ]

    assert instruction_content(instructions) == [
        "가짜 글",
        {"text": "가짜 단계"},
        {"name": "가짜 양념장", "itemListElement": [{"item": {"description": "가짜땅콩을 뿌린다"}}]},
    ]
    assert instruction_content(None) is None


@pytest.mark.anyio
async def test_초안을_저장하고_다시_돌리면_이미_만든_원본은_건너뛴다(engine: AsyncEngine):
    await add_page(engine, "101")
    await add_page(engine, "102", status=PageStatus.NO_RECIPE)
    fake = FakeClaude(claude_message(fake_draft(), model="claude-opus-5"))

    assert await make(engine, fake) == DraftResult(created=1)
    [row] = await saved(engine)
    assert (row.recipe_id, row.model, row.draft) == ("101", "claude-opus-5", fake_draft())
    assert row.created_at.tzinfo is not None

    await add_page(engine, "103")
    again = FakeClaude(claude_message(fake_draft()))
    assert await make(engine, again) == DraftResult(created=1)
    assert [row.recipe_id for row in await saved(engine)] == ["101", "103"]


@pytest.mark.anyio
async def test_원본_재료_줄에_번호를_붙여_넘기고_사진은_넘기지_않는다(engine: AsyncEngine):
    await add_page(engine, "101")
    fake = FakeClaude(claude_message(fake_draft()))

    await make(engine, fake)

    [message] = fake.messages
    assert message == {
        "title": "가짜 요리 101",
        "servings": "2 servings",
        "times": {"totalTime": "PT10M"},
        "ingredient_lines": [{"number": number, "text": line} for number, line in enumerate(LINES, start=1)],
        "instructions": [{"text": "가짜 단계 하나"}, {"text": "가짜 단계 둘"}],
    }


@pytest.mark.anyio
@pytest.mark.parametrize(
    "reply",
    [
        claude_message(fake_draft(excluded_lines=[])),
        claude_message(
            fake_draft(excluded_lines=[{"source_line": 1, "reason": "제목"}, {"source_line": 4, "reason": "?"}])
        ),
        claude_message(fake_draft(ingredients=[item("가짜마늘", 2), item("가짜소금", 3), item("가짜후추", 0)])),
        claude_message(
            fake_draft(ingredients=[], excluded_lines=[{"source_line": n, "reason": "?"} for n in (1, 2, 3)])
        ),
        claude_message(
            fake_draft(
                ingredients=[item("가짜소금", None)],
                excluded_lines=[{"source_line": n, "reason": "?"} for n in (1, 2, 3)],
            )
        ),
        claude_message(fake_draft(excluded_lines=[{"source_line": n, "reason": "?"} for n in (1, 3)])),
        claude_message(fake_draft(steps=[])),
        claude_message(fake_draft(servings=0)),
        claude_message(fake_draft(ingredients=[item(" ", 2), item("가짜소금", 3)])),
        claude_message(fake_draft(title="\u200b\u3164\ufe0f")),
        claude_message(fake_draft(ingredients=[item("파" * 51, 2), item("가짜소금", 3)])),
        claude_message(fake_draft(title="가짜\x00볶음")),
        claude_message(fake_draft(ingredients=[item("가짜마늘", 2, amount="\x00"), item("가짜소금", 3)])),
        claude_message(None, stop_reason="refusal"),
        claude_error(529),
    ],
    ids=[
        "빠진 번호",
        "뺀 줄에 없는 번호",
        "재료에 없는 번호",
        "재료 없음",
        "원본 줄에서 온 재료 없음",
        "재료로 쓰고 빼기도 한 번호",
        "조리 단계 없음",
        "0인분",
        "빈 재료 이름",
        "안 보이는 글자뿐인 이름",
        "사전에 못 넣는 긴 이름",
        "이름에 NUL",
        "양에 NUL",
        "거절",
        "과부하",
    ],
)
async def test_쓸_수_없는_응답은_저장하지_않고_실패로_세고_넘어간다(reply, engine: AsyncEngine):
    await add_page(engine, "101")
    await add_page(engine, "102")

    result = await make(engine, FakeClaude(reply, claude_message(fake_draft())))

    assert result == DraftResult(created=1, failed=1)
    assert not result.ok
    assert [row.recipe_id for row in await saved(engine)] == ["102"]


@pytest.mark.anyio
async def test_다음_요청도_실패할_오류면_더_부르지_않고_멈춘다(engine: AsyncEngine):
    for recipe_id in ("101", "102", "103"):
        await add_page(engine, recipe_id)
    fake = FakeClaude(claude_message(fake_draft()), claude_error(401))

    result = await make(engine, fake)

    assert (result.created, result.failed, len(fake.requests)) == (1, 0, 2)
    assert "401" in result.stopped
    assert not result.ok


@pytest.mark.anyio
async def test_재료_줄이_없는_원본은_묻지_않고_limit에도_세지_않는다(engine: AsyncEngine):
    await add_page(engine, "101", lines=[])
    await add_page(engine, "102", lines=None)
    for recipe_id in ("103", "104", "105"):
        await add_page(engine, recipe_id)
    fake = FakeClaude(claude_error(500), claude_message(fake_draft()))

    assert await make(engine, fake, limit=2) == DraftResult(created=1, skipped=2, failed=1)
    assert [row.recipe_id for row in await saved(engine)] == ["104"]


@pytest.mark.anyio
async def test_그사이_다른_실행이_저장한_초안은_덮어쓰지_않는다(engine: AsyncEngine):
    await add_page(engine, "101")
    store = DraftStore(engine)
    [page] = [page async for page in store.pages_without_draft()]
    draft = RecipeDraft.model_validate(fake_draft())

    assert await store.add_draft(page.page_id, draft, model="먼저")
    assert not await store.add_draft(page.page_id, draft, model="나중")

    [row] = await saved(engine)
    assert row.model == "먼저"


@pytest.mark.anyio
async def test_원본_순서를_섞고_그사이_초안이_생긴_원본은_건너뛴다(engine: AsyncEngine, monkeypatch):
    monkeypatch.setattr("random.shuffle", lambda items: items.reverse())
    for recipe_id in ("101", "102", "103"):
        await add_page(engine, recipe_id)
    store = DraftStore(engine)

    urls = []
    async for page in store.pages_without_draft():
        urls.append(page.url)
        if len(urls) == 1:
            draft = RecipeDraft.model_validate(fake_draft())
            assert await store.add_draft(page.page_id - 1, draft, model="다른 실행")

    assert urls == ["https://recipe.example/103", "https://recipe.example/101"]


@pytest.mark.anyio
async def test_묻는_사이_다른_실행이_초안을_저장했으면_버리고_따로_센다(engine: AsyncEngine, monkeypatch):
    await add_page(engine, "101")

    async def already_there(*args: object, **kwargs: object) -> bool:
        return False

    monkeypatch.setattr(DraftStore, "add_draft", already_there)

    result = await make(engine, FakeClaude(claude_message(fake_draft())))

    assert result == DraftResult(discarded=1)
    assert "버린 초안 1개" in result.summary()


@pytest.mark.anyio
async def test_도중에_끊겨도_그때까지_만든_수를_남긴다(engine: AsyncEngine, caplog):
    await add_page(engine, "101")
    await add_page(engine, "102")

    def interrupted(body: object) -> httpx2.Response:
        raise KeyboardInterrupt

    with pytest.raises(KeyboardInterrupt):
        await make(engine, FakeClaude(claude_message(fake_draft()), interrupted))
    assert "그때까지: 새로 만든 레시피 초안 1개" in caplog.text


@pytest.mark.parametrize("argv", [[], ["--limit", "0"]])
def test_limit이_없거나_1보다_작으면_받지_않는다(argv):
    with pytest.raises(SystemExit) as exited:
        cli.main(argv)
    assert exited.value.code == 2
