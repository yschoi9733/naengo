from pydantic import SecretStr, ValidationError
from pydantic_settings import BaseSettings, SettingsConfigDict
from sqlalchemy import URL
from sqlalchemy.orm import DeclarativeBase

# ai 명령은 ai/에서 치므로 레포 맨 위 .env는 한 칸 위다(backend의 bootRun이 ../.env를 읽는 것과 같다)
REPO_ENV_FILE = "../.env"


class Base(DeclarativeBase):
    pass


class DatabaseSettingsError(RuntimeError):
    pass


class DatabaseSettings(BaseSettings):
    # .env에는 MySQL 값(DB_PASSWORD 등)도 들어 있어서 모르는 이름은 넘긴다
    model_config = SettingsConfigDict(extra="ignore")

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


def load_database_settings(env_file: str | None = REPO_ENV_FILE) -> DatabaseSettings:
    """로컬 명령(수집·마이그레이션)이 쓴다. 환경변수를 먼저 보고, 없는 값은 env_file에서 읽는다."""
    try:
        return DatabaseSettings(_env_file=env_file)
    except ValidationError as e:
        raise DatabaseSettingsError(
            "Postgres 접속 설정을 읽지 못했다 — POSTGRES_PASSWORD 등을 환경변수나 "
            f"레포 맨 위 .env(.env.example 참고)에 둔다\n{e}"
        ) from e
