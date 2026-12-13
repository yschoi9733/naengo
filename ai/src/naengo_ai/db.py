from pathlib import Path

from pydantic import SecretStr
from sqlalchemy import URL
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from sqlalchemy.orm import DeclarativeBase

from naengo_ai.settings import REPO_ENV_FILE, LocalSettings, load_settings


class Base(DeclarativeBase):
    pass


class DatabaseSettings(LocalSettings):
    postgres_host: str = "localhost"
    postgres_port: int = 5432
    postgres_db: str = "naengo"
    postgres_user: str = "naengo"
    postgres_password: SecretStr

    def url(self) -> URL:
        return URL.create(
            "postgresql+asyncpg",
            username=self.postgres_user,
            password=self.postgres_password.get_secret_value(),
            host=self.postgres_host,
            port=self.postgres_port,
            database=self.postgres_db,
        )


def load_database_settings(env_file: Path | None = REPO_ENV_FILE) -> DatabaseSettings:
    return load_settings(
        DatabaseSettings,
        "Postgres 접속 설정을 읽지 못했다 — POSTGRES_PASSWORD 등을 환경변수나 "
        "레포 맨 위 .env(.env.example 참고)에 둔다",
        env_file,
    )


def new_engine(settings: DatabaseSettings) -> AsyncEngine:
    # 쉬는 사이 끊긴 연결은 다시 맺고, 오류에 레시피 원문(SQL 값)을 찍지 않는다
    return create_async_engine(settings.url(), pool_pre_ping=True, hide_parameters=True)
