from collections.abc import AsyncIterator, Iterator
from pathlib import Path

import docker
import pytest
import yaml
from alembic import command
from alembic.config import Config
from docker.errors import DockerException
from sqlalchemy import URL, text
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine
from testcontainers.community.postgres import PostgresContainer

REPO_ROOT = Path(__file__).resolve().parents[2]
ALEMBIC_INI = REPO_ROOT / "ai" / "alembic.ini"


@pytest.fixture
def anyio_backend() -> str:
    return "asyncio"


def postgres_image() -> str:
    """로컬과 같은 판으로 테스트하도록 compose.yaml의 postgres 이미지를 그대로 쓴다."""
    compose = yaml.safe_load((REPO_ROOT / "compose.yaml").read_text(encoding="utf-8"))
    return compose["services"]["postgres"]["image"]


def alembic_config(url: URL) -> Config:
    config = Config(str(ALEMBIC_INI))
    config.attributes["url"] = url
    config.attributes["configure_logger"] = False
    return config


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[URL]:
    """마이그레이션을 끝까지 올린 테스트용 Postgres 주소. Docker가 없으면 건너뛴다(CI는 건너뛴 테스트를 실패로 본다)."""
    try:
        client = docker.from_env()
        try:
            client.ping()
        finally:
            client.close()
    except DockerException as e:
        pytest.skip(f"Docker가 없어 DB 테스트를 건너뛴다: {e}")
    with PostgresContainer(postgres_image(), username="naengo", password="naengo", dbname="naengo") as container:
        url = URL.create(
            "postgresql+asyncpg",
            username="naengo",
            password="naengo",
            host=container.get_container_host_ip(),
            port=int(container.get_exposed_port(5432)),
            database="naengo",
        )
        command.upgrade(alembic_config(url), "head")
        yield url


@pytest.fixture
def migration_config(postgres_url: URL) -> Config:
    return alembic_config(postgres_url)


@pytest.fixture(autouse=True)
def in_order(monkeypatch: pytest.MonkeyPatch) -> None:
    """초안을 만들 원본과 제안받을 이름을 섞지 않고, 모은 순서대로 고르게 한다."""
    monkeypatch.setattr("random.shuffle", lambda items: None)


@pytest.fixture
async def engine(postgres_url: URL) -> AsyncIterator[AsyncEngine]:
    engine = create_async_engine(postgres_url)
    try:
        yield engine
    finally:
        async with engine.begin() as connection:
            await connection.execute(text("TRUNCATE raw_recipe_pages, recipe_drafts, unmatched_names"))
        await engine.dispose()
