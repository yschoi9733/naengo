import argparse
import asyncio
import logging
import sys
from collections.abc import AsyncIterator, Coroutine
from contextlib import asynccontextmanager
from typing import Any

from sqlalchemy.exc import DBAPIError

from naengo_ai.collect.draft_store import DraftStore
from naengo_ai.db import load_database_settings, new_engine
from naengo_ai.settings import SettingsError

logger = logging.getLogger(__name__)


class CommandError(Exception):
    """안내만 찍고 1로 끝낸다."""


def positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(f"1 이상이어야 한다: {value}")
    return number


@asynccontextmanager
async def open_draft_store() -> AsyncIterator[DraftStore]:
    """로컬 Postgres에 붙은 저장소. DB 오류는 안내로 바꾼다."""
    engine = new_engine(load_database_settings())
    store = DraftStore(engine)
    try:
        # 연결 거절은 DBAPIError로 감싸지 않고 OSError 그대로 온다
        try:
            await store.check_ready()
        except (DBAPIError, OSError) as e:
            raise CommandError(
                "Postgres에 붙지 못했거나 테이블이 없다 — 레포 맨 위에서 docker compose up -d --wait postgres, "
                f"ai/에서 uv run alembic upgrade head를 먼저 친다\n{e!r}"
            ) from e
        try:
            yield store
        except (DBAPIError, OSError) as e:
            logger.exception("도중에 오류로 멈췄다")
            raise CommandError(
                f"도중에 오류로 멈췄다. Postgres가 떠 있는지 본다. 다시 돌리면 저장한 것은 건너뛴다\n{e!r}"
            ) from e
    finally:
        await engine.dispose()


def run_command(command: Coroutine[Any, Any, int]) -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        return asyncio.run(command)
    except (CommandError, SettingsError) as e:
        print(e, file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 130
