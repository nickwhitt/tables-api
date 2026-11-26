import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import httpx2
from sqlalchemy.orm import Session, sessionmaker

from tables.config import Settings
from tables.domain.common import SeasonType
from tables.domain.football import FootballGame
from tables.espn.client import EspnClient
from tables.espn.mapping import GameNotFinalError, event_ids, parse_summary
from tables.leagues import League
from tables.store.cache import RawCache
from tables.store.db import create_db_engine
from tables.store.repo import save_football_game

SUMMARY = "summary"


@dataclass(frozen=True)
class IngestResult:
    football_game: FootballGame
    fetched: bool  # False when served from the cache


@dataclass(frozen=True)
class WeekResult:
    ingested: list[IngestResult] = field(default_factory=list)
    not_final: list[str] = field(default_factory=list)


class Ingestor:
    def __init__(
        self,
        espn: EspnClient,
        cache: RawCache,
        sessions: sessionmaker[Session],
        *,
        request_delay: float = 0.0,
    ) -> None:
        self.espn = espn
        self.cache = cache
        self.sessions = sessions
        self.request_delay = request_delay

    async def ingest_game(
        self, league: League, event_id: str, *, force: bool = False
    ) -> IngestResult:
        """Raises GameNotFinalError, without caching or saving, for unfinished games."""
        payload = None if force else self.cache.read(league, SUMMARY, event_id)
        fetched = payload is None
        if payload is None:
            payload = await self.espn.summary(league, event_id)
        parsed = parse_summary(league, payload)
        if fetched:
            self.cache.write(league, SUMMARY, event_id, payload)
        with self.sessions.begin() as session:
            save_football_game(session, parsed)
        return IngestResult(parsed, fetched)

    async def ingest_week(
        self, league: League, *, season: int, week: int, season_type: SeasonType
    ) -> WeekResult:
        board = await self.espn.scoreboard(
            league, season=season, week=week, season_type=season_type
        )
        result = WeekResult()
        for event_id in event_ids(board):
            fetched = True
            try:
                game = await self.ingest_game(league, event_id)
            except GameNotFinalError:
                result.not_final.append(event_id)
            else:
                result.ingested.append(game)
                fetched = game.fetched
            if fetched and self.request_delay:
                await asyncio.sleep(self.request_delay)
        return result


def rebuild_from_cache(cache: RawCache, sessions: sessionmaker[Session], league: League) -> int:
    keys = cache.keys(league, SUMMARY)
    for key in keys:
        payload = cache.read(league, SUMMARY, key)
        assert payload is not None
        with sessions.begin() as session:
            save_football_game(session, parse_summary(league, payload))
    return len(keys)


@asynccontextmanager
async def open_ingestor(
    settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
) -> AsyncIterator[Ingestor]:
    engine = create_db_engine(settings.db_path)
    try:
        async with EspnClient.open(settings, transport) as espn:
            yield Ingestor(
                espn,
                RawCache(settings.raw_dir),
                sessionmaker(engine, expire_on_commit=False),
                request_delay=settings.request_delay_seconds,
            )
    finally:
        engine.dispose()
