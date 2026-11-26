from datetime import UTC, datetime

import pytest

from tables.domain.common import SeasonType
from tables.domain.football import FootballGame
from tables.nflverse.files import read_rows
from tables.nflverse.mapping import GameNotFinalError, GameUnavailableError, build_game
from tables.nflverse.models import PlayRow, ScheduleRow, TeamRow

from .conftest import FUTURE_ID, GAME_ID


def test_game(football_game: FootballGame) -> None:
    game = football_game.game
    assert game.id == GAME_ID
    assert (game.season, game.season_type, game.week) == (2026, SeasonType.REGULAR, 1)
    assert game.start_time == datetime(2026, 9, 13, 17, 0, tzinfo=UTC)  # 1:00 pm EDT
    assert game.status_detail == "Final"
    assert (game.home_team_id, game.home_score) == ("nfl-pit", 20)
    assert (game.away_team_id, game.away_score) == ("nfl-atl", 13)
    assert not game.neutral_site


def test_teams(football_game: FootballGame) -> None:
    pit = next(t for t in football_game.teams if t.id == "nfl-pit")
    assert (pit.display_name, pit.location, pit.name) == (
        "Pittsburgh Steelers",
        "Pittsburgh",
        "Steelers",
    )
    assert (pit.conference, pit.division, pit.color) == ("AFC", "AFC North", "000000")


def test_drives_and_plays(football_game: FootballGame) -> None:
    assert len(football_game.drives) == 26
    assert len(football_game.plays) == 175
    assert [p.sequence for p in football_game.plays] == list(range(1, 176))
    drive_ids = {d.id for d in football_game.drives}
    assert all(p.drive_id in drive_ids for p in football_game.plays)
    first = football_game.drives[0]
    assert (first.id, first.team_id, first.result) == (f"{GAME_ID}-d1", "nfl-pit", "Punt")
    assert (first.play_count, first.yards, first.time_of_possession) == (3, 4, "1:09")
    assert (first.start_reason, first.end_reason) == ("kickoff", "punt")
    final = football_game.plays[-1]
    assert (final.play_type, final.home_score, final.away_score) == ("end_game", 20, 13)


def test_scrimmage_play(football_game: FootballGame) -> None:
    play = next(p for p in football_game.plays if p.id == f"{GAME_ID}-68")
    assert play.play_type == "pass"
    assert (play.period, play.clock, play.clock_seconds) == (1, "14:54", 894)
    assert (play.down, play.distance, play.position, play.yards_to_endzone) == (1, 10, "PIT 38", 62)
    assert play.possession_team_id == "nfl-pit"


def test_kickoff_belongs_to_receiving_team(football_game: FootballGame) -> None:
    kickoff = next(p for p in football_game.plays if p.play_type == "kick_off")
    assert kickoff.down is None and kickoff.distance is None
    assert kickoff.possession_team_id == "nfl-pit"


def test_score_includes_the_scoring_play(football_game: FootballGame) -> None:
    plays = football_game.plays
    i = next(i for i, p in enumerate(plays) if p.scoring_play)
    before, scoring = plays[i - 1], plays[i]
    assert (scoring.home_score + scoring.away_score) > (before.home_score + before.away_score)


def test_overtime_and_neutral_site(
    schedule: dict[str, ScheduleRow], teams: dict[str, TeamRow], plays: list[PlayRow]
) -> None:
    row = schedule[GAME_ID].model_copy(update={"overtime": 1, "location": "Neutral"})
    game = build_game(row, teams, plays).game
    assert game.status_detail == "Final/OT"
    assert game.neutral_site


def test_unfinished_game_is_rejected(
    schedule: dict[str, ScheduleRow], teams: dict[str, TeamRow]
) -> None:
    with pytest.raises(GameNotFinalError):
        build_game(schedule[FUTURE_ID], teams, [])


def test_final_game_without_plays_is_unavailable(
    schedule: dict[str, ScheduleRow], teams: dict[str, TeamRow]
) -> None:
    with pytest.raises(GameUnavailableError):
        build_game(schedule[GAME_ID], teams, [])


def test_read_rows_ignores_extra_columns_and_blanks() -> None:
    data = b"team_abbr,team_name,team_nick,team_conf,team_division,team_color,extra\n"
    data += b"PIT,Pittsburgh Steelers,Steelers,,,#000000,x\n"
    (row,) = read_rows(data, TeamRow)
    assert row.team_conf is None and row.team_color == "#000000"
