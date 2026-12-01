from pathlib import Path

import pytest

from naengo_ai.db import REPO_ENV_FILE, DatabaseSettingsError, load_database_settings

POSTGRES_ENV = ("POSTGRES_HOST", "POSTGRES_PORT", "POSTGRES_DB", "POSTGRES_USER", "POSTGRES_PASSWORD")


@pytest.fixture(autouse=True)
def no_postgres_env(monkeypatch):
    for name in POSTGRES_ENV:
        monkeypatch.delenv(name, raising=False)


@pytest.fixture
def env_file(tmp_path):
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
