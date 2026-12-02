import argparse

import pytest
from sqlalchemy.exc import DBAPIError

from naengo_ai.collect import __main__ as cli
from naengo_ai.collect.__main__ import parse_args
from naengo_ai.db import DatabaseSettings


def test_기본값():
    args = parse_args(["10000recipe", "--limit", "5"])

    assert (args.site, args.limit, args.start_page, args.min_delay, args.max_delay) == ("10000recipe", 5, 1, 1.0, 2.0)


@pytest.mark.parametrize(
    "extra",
    [
        ["--min-delay", "0.5"],
        ["--max-delay", "0.9"],
        ["--min-delay", "nan"],
        ["--max-delay", "inf"],
        ["--min-delay", "3", "--max-delay", "2"],
        ["--start-page", "0"],
    ],
)
def test_잘못된_인자는_받지_않는다(extra):
    with pytest.raises(SystemExit) as exited:
        parse_args(["10000recipe", "--limit", "5", *extra])
    assert exited.value.code == 2


@pytest.mark.parametrize("argv", [["10000recipe"], ["10000recipe", "--limit", "0"], ["없는사이트", "--limit", "5"]])
def test_limit이_없거나_사이트를_모르면_받지_않는다(argv):
    with pytest.raises(SystemExit) as exited:
        parse_args(argv)
    assert exited.value.code == 2


def test_min_delay만_길게_주면_max_delay도_따라간다():
    args = parse_args(["10000recipe", "--limit", "5", "--min-delay", "3"])

    assert (args.min_delay, args.max_delay) == (3.0, 3.0)


def test_Ctrl_C로_멈추면_트레이스백_없이_130으로_끝난다(monkeypatch):
    async def interrupted(args: argparse.Namespace, settings: DatabaseSettings | None) -> int:
        raise KeyboardInterrupt

    monkeypatch.setattr(cli, "load_database_settings", lambda: None)
    monkeypatch.setattr(cli, "run", interrupted)

    assert cli.main(["10000recipe", "--limit", "5"]) == 130


@pytest.mark.anyio
@pytest.mark.parametrize(
    "error", [DBAPIError("가짜", None, Exception("가짜 연결 끊김")), ConnectionRefusedError("가짜 연결 거절")]
)
async def test_수집하다_DB_오류가_나면_트레이스백_없이_안내하고_1로_끝난다(error, monkeypatch, capsys):
    async def ready(self: object) -> None:
        return None

    async def broken(*args: object, **kwargs: object) -> None:
        raise error

    monkeypatch.setattr(cli.PostgresPageStore, "check_ready", ready)
    monkeypatch.setattr(cli, "collect", broken)

    assert await cli.run(parse_args(["10000recipe", "--limit", "5"]), DatabaseSettings(postgres_password="x")) == 1
    assert "Postgres가 떠 있는지 본다" in capsys.readouterr().err
