"""초안 만들기와 맞추기 명령의 출력과 종료 코드."""

import httpx2
import pytest
from fake_claude import TOKEN, FakeBackend, FakeClaude, claude_error, claude_message, ingredient
from sqlalchemy import URL
from sqlalchemy.ext.asyncio import AsyncEngine
from test_collect_draft import add_page, fake_draft

from naengo_ai.collect import cli, draft, match
from naengo_ai.collect.backend import BackendSettings
from naengo_ai.collect.claude import ClaudeSettings
from naengo_ai.db import DatabaseSettings
from naengo_ai.settings import SettingsError

DRAFT_ARGS = draft.parse_args(["--limit", "20"])


@pytest.fixture(autouse=True)
def settings(monkeypatch: pytest.MonkeyPatch) -> None:
    """개발자 컴퓨터의 환경변수와 .env를 읽지 않게 한다."""
    monkeypatch.setattr(draft, "load_claude_settings", ClaudeSettings)
    monkeypatch.setattr(match, "load_claude_settings", ClaudeSettings)
    monkeypatch.setattr(match, "load_backend_settings", lambda: BackendSettings(internal_api_token=TOKEN))


@pytest.fixture
def database(engine: AsyncEngine, postgres_url: URL, monkeypatch: pytest.MonkeyPatch) -> AsyncEngine:
    settings = DatabaseSettings(
        postgres_host=postgres_url.host,
        postgres_port=postgres_url.port,
        postgres_db=postgres_url.database,
        postgres_user=postgres_url.username,
        postgres_password=postgres_url.password,
    )
    monkeypatch.setattr(cli, "load_database_settings", lambda: settings)
    return engine


def use(monkeypatch: pytest.MonkeyPatch, *, claude: FakeClaude, backend: FakeBackend | None = None) -> None:
    for module in (draft, match):
        monkeypatch.setattr(module, "Claude", lambda settings: claude.client())
    if backend is not None:
        monkeypatch.setattr(match, "BackendClient", lambda http, settings: backend.client())


@pytest.mark.anyio
async def test_초안을_만들고_수를_출력한다(database: AsyncEngine, monkeypatch, capsys):
    await add_page(database, "101")
    await add_page(database, "102", lines=[])
    use(monkeypatch, claude=FakeClaude(claude_message(fake_draft())))

    assert await draft.run(DRAFT_ARGS) == 0
    assert capsys.readouterr().out == "새로 만든 레시피 초안 1개, 재료 줄이 없어 건너뛴 원본 1개, 실패 0개\n"


@pytest.mark.anyio
@pytest.mark.parametrize(
    ("status", "summary"), [(500, "실패 1개"), (401, "도중에 멈췄다: HTTP 401")], ids=["실패", "멈춤"]
)
async def test_초안을_만들다_실패하거나_멈추면_1로_끝난다(status, summary, database: AsyncEngine, monkeypatch, capsys):
    await add_page(database, "101")
    use(monkeypatch, claude=FakeClaude(claude_error(status)))

    assert await draft.run(DRAFT_ARGS) == 1
    assert summary in capsys.readouterr().out


@pytest.mark.anyio
async def test_맞춘_결과를_출력한다(database: AsyncEngine, monkeypatch, capsys):
    await add_page(database, "101")
    claude = FakeClaude(claude_message(fake_draft()))
    use(monkeypatch, claude=claude)
    await draft.run(DRAFT_ARGS)
    capsys.readouterr()
    names = ["가짜마늘", "가짜소금", "가짜후추", "가짜식용유"]
    use(monkeypatch, claude=claude, backend=FakeBackend([ingredient(n, name) for n, name in enumerate(names)]))

    assert await match.run() == 0
    assert capsys.readouterr().out == (
        "레시피 초안 1개(재료를 모두 맞춘 초안 1개), 맞추지 못한 이름 0개(이번에 새로 제안을 받은 이름 0개, 실패 0개)\n"
    )

    use(monkeypatch, claude=FakeClaude(claude_error(402)), backend=FakeBackend())
    assert await match.run() == 1
    out = capsys.readouterr().out
    assert "맞추지 못한 이름 4개(이번에 새로 제안을 받은 이름 0개, 실패 0개) — 도중에 멈췄다: HTTP 402" in out


@pytest.mark.anyio
async def test_백엔드에서_목록을_받지_못하면_안내할_오류로_바꾼다(database: AsyncEngine, monkeypatch):
    use(monkeypatch, claude=FakeClaude(), backend=FakeBackend(ingredients_reply=httpx2.ConnectError("가짜")))

    with pytest.raises(cli.CommandError, match="백엔드가 떠 있는지 본다"):
        await match.run()


@pytest.mark.parametrize("main", [lambda: draft.main(["--limit", "1"]), lambda: match.main([])], ids=["draft", "match"])
def test_Postgres에_붙지_못하면_안내하고_1로_끝난다(main, monkeypatch, capsys):
    refused = DatabaseSettings(postgres_host="127.0.0.1", postgres_port=1, postgres_password="fake-password")
    monkeypatch.setattr(cli, "load_database_settings", lambda: refused)
    use(monkeypatch, claude=FakeClaude(), backend=FakeBackend())

    assert main() == 1
    err = capsys.readouterr().err
    assert "docker compose up -d --wait postgres" in err
    assert "fake-password" not in err


@pytest.mark.anyio
async def test_도중에_DB_오류가_나면_로그를_남기고_안내할_오류로_바꾼다(database: AsyncEngine, caplog):
    with pytest.raises(cli.CommandError, match="도중에 오류로 멈췄다"):
        async with cli.open_draft_store():
            raise ConnectionRefusedError("가짜 연결 거절")
    assert "ConnectionRefusedError" in caplog.text


def test_설정을_읽지_못하면_안내하고_1로_끝난다(monkeypatch, capsys):
    def missing() -> DatabaseSettings:
        raise SettingsError("가짜 안내")

    monkeypatch.setattr(cli, "load_database_settings", missing)

    assert draft.main(["--limit", "1"]) == 1
    assert capsys.readouterr().err == "가짜 안내\n"


def test_Ctrl_C로_멈추면_130으로_끝난다(monkeypatch):
    async def interrupted(args: object) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(draft, "run", interrupted)

    assert draft.main(["--limit", "1"]) == 130
