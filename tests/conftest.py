from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from tables.api.app import create_app
from tables.config import Settings
from tables.domain.football import FootballGame
from tables.nflverse.client import PLAYERS, SCHEDULES, TEAMS, pbp_asset
from tables.nflverse.files import read_rows
from tables.nflverse.mapping import build_game
from tables.nflverse.models import PlayerRow, PlayRow, ScheduleRow, TeamRow
from tables.store.db import create_db_engine
from tables.store.repo import save_football_game

# Trimmed copies of nflverse release files (CC-BY 4.0), laid out by asset path.
FIXTURES = Path(__file__).parent / "fixtures" / "nflverse"
GAME_ID = "2026_01_ATL_PIT"  # final: ATL 13 @ PIT 20
UNLISTED_PLAYER_ID = "00-0038558"  # credited on plays, absent from the players file
NO_PLAYS_ID = "2026_01_NE_SEA"  # final, but absent from the pbp fixture
FUTURE_ID = "2026_13_HOU_PIT"  # not played yet


def fixture_bytes(asset: str) -> bytes:
    return (FIXTURES / asset).read_bytes()


@pytest.fixture
def schedule() -> dict[str, ScheduleRow]:
    return {r.game_id: r for r in read_rows(fixture_bytes(SCHEDULES), ScheduleRow)}


@pytest.fixture
def teams() -> dict[str, TeamRow]:
    return {r.team_abbr: r for r in read_rows(fixture_bytes(TEAMS), TeamRow)}


@pytest.fixture
def players() -> dict[str, PlayerRow]:
    return {r.gsis_id: r for r in read_rows(fixture_bytes(PLAYERS), PlayerRow)}


@pytest.fixture
def plays() -> list[PlayRow]:
    return read_rows(fixture_bytes(pbp_asset(2026)), PlayRow)


@pytest.fixture
def football_game(
    schedule: dict[str, ScheduleRow],
    teams: dict[str, TeamRow],
    plays: list[PlayRow],
    players: dict[str, PlayerRow],
) -> FootballGame:
    return build_game(schedule[GAME_ID], teams, plays, players)


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data")


@pytest.fixture
def client(settings: Settings, football_game: FootballGame) -> Iterator[TestClient]:
    """API client over a database holding the fixture game."""
    engine = create_db_engine(settings.db_path)
    with sessionmaker(engine).begin() as session:
        save_football_game(session, football_game)
    engine.dispose()
    with TestClient(create_app(settings)) as test_client:
        yield test_client
