import argparse
import asyncio
import logging
import sys

from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import create_async_engine

from naengo_ai.collect.collector import collect
from naengo_ai.collect.http import (
    DEFAULT_MAX_DELAY_SECONDS,
    MIN_DELAY_SECONDS,
    PoliteClient,
    RobotsUnavailable,
    new_http_client,
    valid_delay,
)
from naengo_ai.collect.sites import SITES
from naengo_ai.collect.store import PostgresPageStore
from naengo_ai.db import DatabaseSettings, DatabaseSettingsError, load_database_settings

logger = logging.getLogger(__name__)


def _positive_int(value: str) -> int:
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError(f"1 이상이어야 한다: {value}")
    return number


def _delay(value: str) -> float:
    seconds = float(value)
    if not valid_delay(seconds):
        raise argparse.ArgumentTypeError(f"{MIN_DELAY_SECONDS:g}초 이상의 유한한 값이어야 한다: {value}")
    return seconds


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="python -m naengo_ai.collect",
        description="레시피 페이지를 받아 수집 원본 테이블에 저장한다. 이미 저장한 레시피는 다시 요청하지 않는다.",
    )
    parser.add_argument("site", choices=sorted(SITES), help="출처 사이트")
    parser.add_argument(
        "--limit",
        type=_positive_int,
        required=True,
        help="새로 저장할 최대 줄 수(구조 정보가 없던 페이지와 404·410이었던 페이지도 센다)",
    )
    parser.add_argument("--start-page", type=_positive_int, default=1, help="레시피 목록을 몇째 장부터 볼지(기본 1)")
    parser.add_argument("--min-delay", type=_delay, default=MIN_DELAY_SECONDS, help="요청 사이 최소 간격(초, 기본 1)")
    parser.add_argument("--max-delay", type=_delay, help="요청 사이 최대 간격(초, 기본 2와 --min-delay 가운데 큰 값)")
    args = parser.parse_args(argv)
    if args.max_delay is None:
        args.max_delay = max(DEFAULT_MAX_DELAY_SECONDS, args.min_delay)
    if args.max_delay < args.min_delay:
        parser.error("--max-delay가 --min-delay보다 짧다")
    return args


async def run(args: argparse.Namespace, settings: DatabaseSettings) -> int:
    # 쉬는 사이 끊긴 연결은 다시 맺고, 오류에 레시피 원문(SQL 값)을 찍지 않는다
    engine = create_async_engine(settings.url(), pool_pre_ping=True, hide_parameters=True)
    try:
        store = PostgresPageStore(engine)
        try:
            await store.check_ready()
        except (DBAPIError, OSError) as e:
            print(
                "Postgres에 붙지 못했거나 수집 원본 테이블이 없다 — 레포 맨 위에서 "
                "docker compose up -d --wait postgres, ai/에서 uv run alembic upgrade head를 먼저 친다\n"
                f"{e!r}",
                file=sys.stderr,
            )
            return 1
        async with new_http_client() as http:
            client = PoliteClient(http, min_delay=args.min_delay, max_delay=args.max_delay)
            try:
                result = await collect(SITES[args.site], client, store, limit=args.limit, start_page=args.start_page)
            except RobotsUnavailable as e:
                print(f"robots.txt를 받지 못했거나 따를 수 없어 수집하지 않고 멈춘다: {e}", file=sys.stderr)
                return 1
            except (DBAPIError, OSError) as e:  # 연결 거절은 DBAPIError로 감싸지 않고 OSError 그대로 온다
                logger.exception("수집하다 오류로 멈췄다")
                print(
                    f"수집하다 오류로 멈췄다. Postgres가 떠 있는지 본다. 다시 돌리면 저장한 레시피는 건너뛴다\n{e!r}",
                    file=sys.stderr,
                )
                return 1
    finally:
        await engine.dispose()
    print(result.summary())
    return 0 if result.ok else 1


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        settings = load_database_settings()
    except DatabaseSettingsError as e:
        print(e, file=sys.stderr)
        return 1
    try:
        return asyncio.run(run(args, settings))
    except KeyboardInterrupt:
        return 130


if __name__ == "__main__":
    sys.exit(main())
