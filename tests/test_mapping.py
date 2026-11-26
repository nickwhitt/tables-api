from typing import Any

import pytest

from tables.domain.common import SeasonType
from tables.domain.football import FootballGame
from tables.espn.mapping import GameNotFinalError, parse_summary
from tables.leagues import League


@pytest.fixture
def parsed(summary_payload: dict[str, Any]) -> FootballGame:
    return parse_summary(League.NFL, summary_payload)


def test_game(parsed: FootballGame) -> None:
    game = parsed.game
    assert game.id == "401872658"
    assert (game.season, game.season_type, game.week) == (2026, SeasonType.REGULAR, 1)
    assert game.status_detail == "Final"
    assert (game.home_team_id, game.home_score) == ("nfl-23", 20)
    assert (game.away_team_id, game.away_score) == ("nfl-1", 13)
    assert game.start_time.tzinfo is not None


def test_teams(parsed: FootballGame) -> None:
    assert {t.id: t.abbreviation for t in parsed.teams} == {"nfl-23": "PIT", "nfl-1": "ATL"}


def test_drives_and_plays(parsed: FootballGame) -> None:
    assert len(parsed.drives) == 26
    assert len(parsed.plays) == 189
    assert [d.sequence for d in parsed.drives] == list(range(1, 27))
    sequences = [p.sequence for p in parsed.plays]
    assert sequences == sorted(set(sequences))
    drive_ids = {d.id for d in parsed.drives}
    assert all(p.drive_id in drive_ids for p in parsed.plays)
    final = parsed.plays[-1]
    assert (final.home_score, final.away_score) == (20, 13)


def test_scrimmage_play(parsed: FootballGame) -> None:
    play = next(p for p in parsed.plays if p.id == "40187265868")
    assert play.play_type == "Pass Incompletion"
    assert (play.period, play.clock, play.clock_seconds) == (1, "14:54", 894)
    assert (play.down, play.distance, play.yards_to_endzone) == (1, 10, 62)
    assert play.possession_team_id == "nfl-23"


def test_non_downs_are_normalized(parsed: FootballGame) -> None:
    kickoff = parsed.plays[0]
    assert kickoff.play_type == "Kickoff"
    assert kickoff.down is None and kickoff.distance is None
    timeouts = [p for p in parsed.plays if p.play_type == "Official Timeout"]
    assert timeouts and all(p.yards_to_endzone is None for p in timeouts)


def test_unfinished_game_is_rejected(summary_payload: dict[str, Any]) -> None:
    summary_payload["header"]["competitions"][0]["status"]["type"]["completed"] = False
    with pytest.raises(GameNotFinalError):
        parse_summary(League.NFL, summary_payload)
