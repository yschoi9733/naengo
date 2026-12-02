import traceback
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config

from naengo_ai import db
from naengo_ai.db import REPO_ENV_FILE, DatabaseSettingsError, load_database_settings

POSTGRES_ENV = ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")


@pytest.fixture(autouse=True)
def no_postgres_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in POSTGRES_ENV:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def env_file(tmp_path: Path) -> Path:
    path = tmp_path / ".env"
    path.write_text("DB_USERNAME=naengo\nDB_PASSWORD=mysql-password\nPOSTGRES_PASSWORD=file-password\n")
    return path


def test_기본_env_파일은_작업_폴더와_상관없이_레포_맨_위_env다():
    assert REPO_ENV_FILE == Path(__file__).resolve().parents[2] / ".env"


def test_env_파일에서_비밀번호를_읽고_MySQL_값은_넘긴다(env_file):
    url = load_database_settings(env_file).url()

    assert (url.drivername, url.host, url.port, url.database, url.username) == (
        "postgresql+asyncpg",
        "localhost",
        5432,
        "naengo",
        "naengo",
    )
    assert url.password == "file-password"


def test_환경변수가_env_파일보다_앞선다(env_file, monkeypatch):
    monkeypatch.setenv("POSTGRES_PASSWORD", "env-password")
    monkeypatch.setenv("POSTGRES_PORT", "15432")

    url = load_database_settings(env_file).url()

    assert (url.password, url.port) == ("env-password", 15432)


def test_비밀번호가_없으면_알아볼_수_있는_오류를_낸다(tmp_path):
    with pytest.raises(DatabaseSettingsError, match="POSTGRES_PASSWORD"):
        load_database_settings(tmp_path / "없는.env")


def test_비밀번호가_없으면_마이그레이션은_트레이스백_없이_안내만_내고_끝난다(monkeypatch):
    def missing() -> None:
        raise DatabaseSettingsError("가짜: POSTGRES_PASSWORD가 없다")

    monkeypatch.setattr(db, "load_database_settings", missing)
    config = Config(str(Path(__file__).resolve().parents[1] / "alembic.ini"))
    config.attributes["configure_logger"] = False

    with pytest.raises(SystemExit, match="POSTGRES_PASSWORD"):
        command.upgrade(config, "head")


def test_env_파일의_빈_값은_없는_것으로_보고_기본값을_쓴다(tmp_path):
    path = tmp_path / ".env"
    path.write_text("# 한국어 주석\nPOSTGRES_USER=\nPOSTGRES_PORT=\nPOSTGRES_PASSWORD=pw\n", encoding="utf-8")

    url = load_database_settings(path).url()

    assert (url.username, url.port) == ("naengo", 5432)


def test_설정_오류에_env_파일의_다른_비밀_값이_나오지_않는다(tmp_path):
    path = tmp_path / ".env"
    path.write_text("DB_PASSWORD=mysql-secret\nJWT_KEY=jwt-secret\nPOSTGRES_PORT=port-secret\n")

    with pytest.raises(DatabaseSettingsError) as raised:
        load_database_settings(path)

    trace = "".join(traceback.format_exception(raised.value))
    assert "POSTGRES_PASSWORD" in str(raised.value)
    assert "POSTGRES_PORT" in str(raised.value)
    assert "secret" not in trace
