from collections import defaultdict
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from dataclasses import dataclass, field

import httpx2
from sqlalchemy.orm import Session, sessionmaker

from tables.config import Settings
from tables.domain.common import SeasonType
from tables.domain.football import FootballGame
from tables.nflverse.client import PLAYERS, SCHEDULES, TEAMS, NflverseClient, pbp_asset
from tables.nflverse.files import read_rows
from tables.nflverse.mapping import (
    GameNotFinalError,
    GameUnavailableError,
    build_game,
    credited_players,
    season_type_of,
)
from tables.nflverse.models import PlayerRow, PlayRow, ScheduleRow, TeamRow
from tables.store.cache import RawCache
from tables.store.db import create_db_engine
from tables.store.repo import save_football_game

MANIFEST = "ingested.txt"


@dataclass
class IngestReport:
    ingested: list[FootballGame] = field(default_factory=list)
    not_final: list[str] = field(default_factory=list)
    unavailable: list[str] = field(default_factory=list)
    unknown: list[str] = field(default_factory=list)
    downloaded: list[str] = field(default_factory=list)
    unchanged: list[str] = field(default_factory=list)


class Ingestor:
    def __init__(
        self, client: NflverseClient, cache: RawCache, sessions: sessionmaker[Session]
    ) -> None:
        self.client = client
        self.cache = cache
        self.sessions = sessions

    async def ingest_week(self, *, season: int, week: int, season_type: SeasonType) -> IngestReport:
        report = IngestReport()
        schedule = await self._schedule(report)
        game_ids = [
            s.game_id
            for s in schedule.values()
            if s.season == season and s.week == week and season_type_of(s) is season_type
        ]
        await self._ingest(game_ids, schedule, report)
        return report

    async def ingest_games(self, game_ids: Iterable[str]) -> IngestReport:
        report = IngestReport()
        schedule = await self._schedule(report)
        known = []
        for game_id in game_ids:
            (known if game_id in schedule else report.unknown).append(game_id)
        await self._ingest(known, schedule, report)
        return report

    async def _ingest(
        self, game_ids: list[str], schedule: dict[str, ScheduleRow], report: IngestReport
    ) -> None:
        final = []
        for game_id in game_ids:
            row = schedule[game_id]
            if row.home_score is None or row.away_score is None:
                report.not_final.append(game_id)
            else:
                final.append(row)
        if not final:
            return

        teams = await self._teams(report)
        by_season: dict[int, list[ScheduleRow]] = defaultdict(list)
        for row in final:
            by_season[row.season].append(row)
        for season, rows in sorted(by_season.items()):
            plays = _plays_by_game(await self._download(pbp_asset(season), report), rows)
            players = _player_rows(await self._download(PLAYERS, report), plays, rows)
            for row in rows:
                try:
                    fg = build_game(row, teams, plays.get(row.game_id, []), players)
                except GameUnavailableError:
                    report.unavailable.append(row.game_id)
                    continue
                self._save(fg)
                report.ingested.append(fg)
        self._record(fg.game.id for fg in report.ingested)

    async def _schedule(self, report: IngestReport) -> dict[str, ScheduleRow]:
        rows = read_rows(await self._download(SCHEDULES, report), ScheduleRow)
        return {r.game_id: r for r in rows}

    async def _teams(self, report: IngestReport) -> dict[str, TeamRow]:
        return {r.team_abbr: r for r in read_rows(await self._download(TEAMS, report), TeamRow)}

    async def _download(self, asset: str, report: IngestReport) -> bytes:
        cached = self.cache.read(asset)
        result = await self.client.download(asset, self.cache.etag(asset) if cached else None)
        if result is None:
            assert cached is not None
            report.unchanged.append(asset)
            return cached
        data, etag = result
        self.cache.write(asset, data, etag)
        report.downloaded.append(asset)
        return data

    def _save(self, fg: FootballGame) -> None:
        with self.sessions.begin() as session:
            save_football_game(session, fg)

    def _record(self, game_ids: Iterable[str]) -> None:
        ingested = set(ingested_game_ids(self.cache)) | set(game_ids)
        path = self.cache.root / MANIFEST
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("".join(f"{g}\n" for g in sorted(ingested)))


def ingested_game_ids(cache: RawCache) -> list[str]:
    path = cache.root / MANIFEST
    return path.read_text().split() if path.exists() else []


def rebuild_from_cache(cache: RawCache, sessions: sessionmaker[Session]) -> int:
    """Reloads every previously ingested game from cached files. No network."""
    game_ids = set(ingested_game_ids(cache))
    schedules, teams, player_data = cache.read(SCHEDULES), cache.read(TEAMS), cache.read(PLAYERS)
    if not game_ids or schedules is None or teams is None:
        return 0
    schedule = {r.game_id: r for r in read_rows(schedules, ScheduleRow) if r.game_id in game_ids}
    team_rows = {r.team_abbr: r for r in read_rows(teams, TeamRow)}
    by_season: dict[int, list[ScheduleRow]] = defaultdict(list)
    for row in schedule.values():
        by_season[row.season].append(row)

    count = 0
    for season, rows in sorted(by_season.items()):
        data = cache.read(pbp_asset(season))
        if data is None:
            continue
        plays = _plays_by_game(data, rows)
        players = _player_rows(player_data, plays, rows) if player_data else {}
        for row in rows:
            try:
                fg = build_game(row, team_rows, plays.get(row.game_id, []), players)
            except (GameNotFinalError, GameUnavailableError):
                continue
            with sessions.begin() as session:
                save_football_game(session, fg)
            count += 1
    return count


def _plays_by_game(data: bytes, rows: list[ScheduleRow]) -> dict[str, list[PlayRow]]:
    wanted = {r.game_id for r in rows}
    plays: dict[str, list[PlayRow]] = defaultdict(list)
    for play in read_rows(data, PlayRow, keep=lambda r: r["game_id"] in wanted):
        plays[play.game_id].append(play)
    return plays


def _player_rows(
    data: bytes, plays: dict[str, list[PlayRow]], schedule: list[ScheduleRow]
) -> dict[str, PlayerRow]:
    wanted = {gsis_id for s in schedule for gsis_id in (s.home_qb_id, s.away_qb_id) if gsis_id}
    wanted |= {
        gsis_id
        for game_plays in plays.values()
        for p in game_plays
        for gsis_id, _ in credited_players(p)
    }
    rows = read_rows(data, PlayerRow, keep=lambda r: r["gsis_id"] in wanted)
    return {r.gsis_id: r for r in rows}


@asynccontextmanager
async def open_ingestor(
    settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
) -> AsyncIterator[Ingestor]:
    engine = create_db_engine(settings.db_path)
    try:
        async with NflverseClient.open(settings, transport) as client:
            yield Ingestor(
                client, RawCache(settings.raw_dir), sessionmaker(engine, expire_on_commit=False)
            )
    finally:
        engine.dispose()
