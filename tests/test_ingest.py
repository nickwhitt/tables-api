import httpx2
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from tables.config import Settings
from tables.domain.common import SeasonType
from tables.ingest import ingested_game_ids, open_ingestor, rebuild_from_cache
from tables.nflverse.client import PLAYERS, SCHEDULES, TEAMS, NflverseClient, pbp_asset
from tables.store.cache import RawCache
from tables.store.db import FootballPlayRow, create_db_engine, reset_db

from .conftest import FUTURE_ID, GAME_ID, NO_PLAYS_ID, fixture_bytes

PREFIX = "/" + NflverseClient.BASE_URL.split("/", 3)[3] + "/"


class FakeNflverse:
    """Serves fixture files by asset path, with ETag / 304 support."""

    def __init__(self) -> None:
        self.requests: list[httpx2.Request] = []
        self.transport = httpx2.MockTransport(self._handle)

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        asset = request.url.path.removeprefix(PREFIX)
        etag = f'"{asset}-v1"'
        if request.headers.get("If-None-Match") == etag:
            return httpx2.Response(304)
        return httpx2.Response(200, content=fixture_bytes(asset), headers={"ETag": etag})

    def assets(self) -> list[str]:
        return [r.url.path.removeprefix(PREFIX) for r in self.requests]


def _play_count(settings: Settings) -> int:
    engine = create_db_engine(settings.db_path)
    with sessionmaker(engine)() as session:
        count = session.scalar(select(func.count()).select_from(FootballPlayRow))
    engine.dispose()
    return count or 0


async def test_ingest_week(settings: Settings) -> None:
    nflverse = FakeNflverse()
    async with open_ingestor(settings, nflverse.transport) as ingestor:
        report = await ingestor.ingest_week(season=2026, week=1, season_type=SeasonType.REGULAR)

    assert [fg.game.id for fg in report.ingested] == [GAME_ID]
    assert report.unavailable == [NO_PLAYS_ID]
    assert sorted(report.downloaded) == sorted([SCHEDULES, TEAMS, PLAYERS, pbp_asset(2026)])
    assert _play_count(settings) == 175
    assert ingested_game_ids(RawCache(settings.raw_dir)) == [GAME_ID]


async def test_unchanged_files_are_not_downloaded_again(settings: Settings) -> None:
    nflverse = FakeNflverse()
    async with open_ingestor(settings, nflverse.transport) as ingestor:
        await ingestor.ingest_games([GAME_ID])
        report = await ingestor.ingest_games([GAME_ID])

    assert report.downloaded == []
    assert sorted(report.unchanged) == sorted([SCHEDULES, TEAMS, PLAYERS, pbp_asset(2026)])
    assert [fg.game.id for fg in report.ingested] == [GAME_ID]


async def test_unfinished_week_skips_play_download(settings: Settings) -> None:
    nflverse = FakeNflverse()
    async with open_ingestor(settings, nflverse.transport) as ingestor:
        report = await ingestor.ingest_week(season=2026, week=13, season_type=SeasonType.REGULAR)

    assert report.not_final == [FUTURE_ID]
    assert report.ingested == []
    assert nflverse.assets() == [SCHEDULES]
    assert ingested_game_ids(RawCache(settings.raw_dir)) == []


async def test_unknown_game(settings: Settings) -> None:
    async with open_ingestor(settings, FakeNflverse().transport) as ingestor:
        report = await ingestor.ingest_games(["1999_01_XXX_YYY"])
    assert report.unknown == ["1999_01_XXX_YYY"]


async def test_rebuild_restores_ingested_games_only(settings: Settings) -> None:
    async with open_ingestor(settings, FakeNflverse().transport) as ingestor:
        await ingestor.ingest_games([GAME_ID])

    engine = create_db_engine(settings.db_path)
    reset_db(engine)
    assert rebuild_from_cache(RawCache(settings.raw_dir), sessionmaker(engine)) == 1
    engine.dispose()
    assert _play_count(settings) == 175
