from pathlib import Path

from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL
from sqlalchemy.orm import DeclarativeBase

# 레포 맨 위 .env(ai/src/naengo_ai/db.py에서 세 칸 위). 작업 폴더가 아니라 이 파일 자리로 잡아, ai/ 밖에서 쳐도 같은
# 파일을 읽는다. 개발 설치(uv sync)에서만 레포를 가리키고, 이미지처럼 패키지로 설치하면 없는 경로가 되어 읽지 않는다
REPO_ENV_FILE = Path(__file__).resolve().parents[3] / ".env"


class Base(DeclarativeBase):
    pass


class DatabaseSettingsError(RuntimeError):
    pass


class DatabaseSettings(BaseSettings):
    # .env에는 MySQL 값(DB_PASSWORD 등)도 들어 있어서 모르는 이름은 넘긴다. 빈 값은 compose(${...:-기본값})처럼 없는
    # 것으로 본다. .env는 한국어 주석이 든 UTF-8 파일이다
    model_config = SettingsConfigDict(
        extra="ignore", env_ignore_empty=True, env_file_encoding="utf-8", hide_input_in_errors=True
    )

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
    """로컬 명령(수집·마이그레이션)이 쓴다. 환경변수를 먼저 보고, 없는 값은 env_file에서 읽는다."""
    try:
        return DatabaseSettings(_env_file=env_file)
    except ValidationError as e:
        # pydantic 오류를 그대로 찍으면 .env의 다른 비밀 값까지 나와서, 항목 이름과 이유만 옮긴다
        problems = "\n".join(
            f"{str(error['loc'][0]).upper()}: {error['msg']}" for error in e.errors(include_input=False)
        )
        raise DatabaseSettingsError(
            "Postgres 접속 설정을 읽지 못했다 — POSTGRES_PASSWORD 등을 환경변수나 "
            f"레포 맨 위 .env(.env.example 참고)에 둔다\n{problems}"
        ) from None
