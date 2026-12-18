import asyncio
from logging.config import fileConfig

from alembic import context
from sqlalchemy import URL, Connection, pool
from sqlalchemy.ext.asyncio import create_async_engine

from naengo_ai.collect.draft_store import RecipeDraftRow, UnmatchedName
from naengo_ai.collect.store import RawRecipePage
from naengo_ai.db import Base, load_database_settings
from naengo_ai.settings import SettingsError

# alembic.ini는 시스템 인코딩으로 읽혀서 한국어 주석을 여기에 둔다. DB 주소는 ini가 아니라 아래에서 환경변수와 레포
# 맨 위 .env로 정한다. 새 마이그레이션은 ai/에서 uv run alembic revision -m <설명> --rev-id <다음 네 자리 번호>로 만든다
# (ini의 post_write_hooks가 ruff로 다듬는다)
config = context.config

# 테스트는 configure_logger를 꺼서, pytest가 잡아 둔 로그 설정을 덮어쓰지 않게 한다
if config.config_file_name is not None and config.attributes.get("configure_logger", True):
    fileConfig(config.config_file_name, disable_existing_loggers=False)

# 테이블을 더하면 그 모델도 불러와 여기에 적는다. 불러온 모델만 Base.metadata에 올라간다
MODELS = (RawRecipePage, RecipeDraftRow, UnmatchedName)
target_metadata = Base.metadata


def database_url() -> URL:
    # 테스트는 Testcontainers 주소를 넘기고, 명령은 환경변수와 레포 맨 위 .env에서 읽는다
    url = config.attributes.get("url")
    if url is not None:
        return url
    try:
        return load_database_settings().url()
    except SettingsError as e:
        raise SystemExit(str(e)) from e


def run_migrations(connection: Connection) -> None:
    context.configure(connection=connection, target_metadata=target_metadata)
    with context.begin_transaction():
        context.run_migrations()


async def run_async_migrations() -> None:
    engine = create_async_engine(database_url(), poolclass=pool.NullPool)
    try:
        async with engine.connect() as connection:
            await connection.run_sync(run_migrations)
    finally:
        await engine.dispose()


if context.is_offline_mode():
    raise SystemExit("--sql(오프라인) 마이그레이션은 쓰지 않는다")
asyncio.run(run_async_migrations())
