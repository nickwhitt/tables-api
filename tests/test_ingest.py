import json
from collections.abc import Callable
from typing import Any

import httpx2
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import sessionmaker

from tables.config import Settings
from tables.domain.common import SeasonType
from tables.espn.client import EspnNotFoundError
from tables.espn.mapping import GameNotFinalError
from tables.ingest import SUMMARY, open_ingestor, rebuild_from_cache
from tables.leagues import League
from tables.store.cache import RawCache
from tables.store.db import FootballPlayRow, create_db_engine, reset_db

from .conftest import GAME_ID

SUMMARY_PATH = "/apis/site/v2/sports/football/nfl/summary"
SCOREBOARD_PATH = "/apis/site/v2/sports/football/nfl/scoreboard"


Route = httpx2.Response | Callable[[httpx2.Request], httpx2.Response]


def _not_final(payload: dict[str, Any]) -> dict[str, Any]:
    unfinished = json.loads(json.dumps(payload))
    unfinished["header"]["competitions"][0]["status"]["type"]["completed"] = False
    return unfinished


class FakeEspn:
    """Stands in for ESPN: serves canned responses by URL path, records requests."""

    def __init__(self, routes: dict[str, Route]) -> None:
        self.routes = routes
        self.requests: list[httpx2.Request] = []
        self.transport = httpx2.MockTransport(self._handle)

    def _handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        route = self.routes.get(request.url.path, httpx2.Response(404))
        return route(request) if callable(route) else route

    def calls(self, path: str) -> list[httpx2.Request]:
        return [r for r in self.requests if r.url.path == path]


def _play_count(settings: Settings) -> int:
    engine = create_db_engine(settings.db_path)
    with sessionmaker(engine)() as session:
        count = session.scalar(select(func.count()).select_from(FootballPlayRow))
    engine.dispose()
    return count or 0


async def test_final_game_is_fetched_once(
    settings: Settings, summary_payload: dict[str, Any]
) -> None:
    espn = FakeEspn({SUMMARY_PATH: httpx2.Response(200, json=summary_payload)})
    async with open_ingestor(settings, espn.transport) as ingestor:
        first = await ingestor.ingest_game(League.NFL, GAME_ID)
        second = await ingestor.ingest_game(League.NFL, GAME_ID)

    assert first.fetched and not second.fetched
    assert len(espn.calls(SUMMARY_PATH)) == 1
    assert espn.calls(SUMMARY_PATH)[0].url.params["event"] == GAME_ID
    assert RawCache(settings.raw_dir).keys(League.NFL, SUMMARY) == [GAME_ID]
    assert _play_count(settings) == 189


async def test_unfinished_game_is_not_cached_or_saved(
    settings: Settings, summary_payload: dict[str, Any]
) -> None:
    espn = FakeEspn({SUMMARY_PATH: httpx2.Response(200, json=_not_final(summary_payload))})
    async with open_ingestor(settings, espn.transport) as ingestor:
        with pytest.raises(GameNotFinalError):
            await ingestor.ingest_game(League.NFL, GAME_ID)

    assert RawCache(settings.raw_dir).keys(League.NFL, SUMMARY) == []
    assert _play_count(settings) == 0


async def test_unknown_game(settings: Settings) -> None:
    espn = FakeEspn({})  # every path 404s
    async with open_ingestor(settings, espn.transport) as ingestor:
        with pytest.raises(EspnNotFoundError):
            await ingestor.ingest_game(League.NFL, "999")
    assert RawCache(settings.raw_dir).keys(League.NFL, SUMMARY) == []


async def test_ingest_week_skips_unfinished_games(
    settings: Settings, summary_payload: dict[str, Any]
) -> None:
    unfinished_id = "401872999"

    def summary(request: httpx2.Request) -> httpx2.Response:
        if request.url.params["event"] == unfinished_id:
            return httpx2.Response(200, json=_not_final(summary_payload))
        return httpx2.Response(200, json=summary_payload)

    events = {"events": [{"id": GAME_ID}, {"id": unfinished_id}]}
    espn = FakeEspn({SCOREBOARD_PATH: httpx2.Response(200, json=events), SUMMARY_PATH: summary})
    async with open_ingestor(settings, espn.transport) as ingestor:
        result = await ingestor.ingest_week(
            League.NFL, season=2026, week=1, season_type=SeasonType.REGULAR
        )

    assert [r.football_game.game.id for r in result.ingested] == [GAME_ID]
    assert result.not_final == [unfinished_id]
    assert RawCache(settings.raw_dir).keys(League.NFL, SUMMARY) == [GAME_ID]
    params = espn.calls(SCOREBOARD_PATH)[0].url.params
    assert (params["dates"], params["week"], params["seasontype"]) == ("2026", "1", "2")


def test_rebuild_from_cache(settings: Settings, summary_payload: dict[str, Any]) -> None:
    cache = RawCache(settings.raw_dir)
    cache.write(League.NFL, SUMMARY, GAME_ID, summary_payload)
    engine = create_db_engine(settings.db_path)
    reset_db(engine)
    assert rebuild_from_cache(cache, sessionmaker(engine), League.NFL) == 1
    engine.dispose()
    assert _play_count(settings) == 189
