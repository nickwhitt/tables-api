from datetime import UTC, datetime

import pytest

from tables.domain.common import SeasonType
from tables.domain.football import FootballGame
from tables.nflverse.files import read_rows
from tables.nflverse.mapping import GameNotFinalError, GameUnavailableError, build_game
from tables.nflverse.models import NflverseRow, PlayerRow, PlayRow, ScheduleRow, TeamRow

from .conftest import FUTURE_ID, GAME_ID, UNLISTED_PLAYER_ID


def test_game(football_game: FootballGame) -> None:
    game = football_game.game
    assert game.id == GAME_ID
    assert (game.season, game.season_type, game.week) == (2026, SeasonType.REGULAR, 1)
    assert game.start_time == datetime(2026, 9, 13, 17, 0, tzinfo=UTC)  # 1:00 pm EDT
    assert not game.overtime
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
    assert game.overtime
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


class _Pair(NflverseRow):
    team_abbr: str
    team_conf: str | None
    team_color: str | None


def test_read_rows_ignores_extra_columns_and_blanks() -> None:
    data = b"team_abbr,team_conf,team_color,extra\nPIT,,#000000,x\n"
    (row,) = read_rows(data, _Pair)
    assert row.team_conf is None and row.team_color == "#000000"


def test_game_details(football_game: FootballGame) -> None:
    game = football_game.game
    assert (game.stadium, game.roof, game.surface) == ("Acrisure Stadium", "outdoors", "grass")
    assert (game.temperature, game.wind_speed, game.referee) == (77, 4, "Brad Rogers")
    assert (game.home_coach, game.away_quarterback_id) == ("Mike McCarthy", "nfl-00-0033662")
    assert (game.spread, game.over_under, game.home_moneyline) == (6.5, 40.5, -298)
    assert (game.home_rest_days, game.division_game) == (7, False)


def test_team_branding(football_game: FootballGame) -> None:
    pit = next(t for t in football_game.teams if t.id == "nfl-pit")
    assert (pit.secondary_color, pit.tertiary_color) == ("ffb612", "c60c30")
    assert pit.logo_url == "https://a.espncdn.com/i/teamlogos/nfl/500/pit.png"


def test_play_details(football_game: FootballGame) -> None:
    by_id = {p.id: p for p in football_game.plays}
    pass_play = by_id[f"{GAME_ID}-68"]
    assert (pass_play.pass_length, pass_play.pass_location, pass_play.air_yards) == (
        "short",
        "right",
        10,
    )
    assert pass_play.shotgun and pass_play.pass_attempt and not pass_play.sack
    assert (pass_play.game_clock_seconds, pass_play.home_timeouts) == (3594, 3)
    assert pass_play.expected_points_added == pytest.approx(-0.4058, abs=1e-4)
    assert pass_play.success is False

    penalty = by_id[f"{GAME_ID}-622"]
    assert (penalty.penalty_type, penalty.penalty_yards) == ("Offensive Holding", 10)
    assert penalty.penalty_team_id == "nfl-atl"

    field_goal = by_id[f"{GAME_ID}-1956"]
    assert (field_goal.field_goal_result, field_goal.kick_distance) == ("missed", 54)
    assert by_id[f"{GAME_ID}-211"].sack


def test_drive_details(football_game: FootballGame) -> None:
    assert not football_game.drives[0].reached_red_zone
    assert any(d.reached_red_zone for d in football_game.drives)


def test_players_are_the_ones_credited_on_plays(football_game: FootballGame) -> None:
    ids = {p.id for p in football_game.players}
    assert len(ids) == 22
    assert "nfl-00-0033873" not in ids
    rodgers = next(p for p in football_game.players if p.id == "nfl-00-0023459")
    assert (rodgers.display_name, rodgers.position, rodgers.height) == ("Aaron Rodgers", "QB", 74)
    assert rodgers.headshot_url and rodgers.birth_date
    assert rodgers.jersey_number == 8
    play_ids = {
        i
        for p in football_game.plays
        for i in (p.passer_id, p.rusher_id, p.receiver_id, p.kicker_id, p.returner_id)
        if i
    }
    assert play_ids == ids


def test_player_missing_from_players_file_keeps_the_plays_name(
    football_game: FootballGame,
) -> None:
    washington = next(p for p in football_game.players if p.id == f"nfl-{UNLISTED_PLAYER_ID}")
    assert washington.display_name == "D.Washington"
    assert washington.position is None and washington.headshot_url is None


def test_starting_quarterbacks_are_players_even_when_not_credited(
    schedule: dict[str, ScheduleRow],
    teams: dict[str, TeamRow],
    plays: list[PlayRow],
    players: dict[str, PlayerRow],
) -> None:
    row = schedule[GAME_ID].model_copy(update={"home_qb_id": "00-0033873"})
    game = build_game(row, teams, plays, players)
    assert game.game.home_quarterback_id == "nfl-00-0033873"
    mahomes = next(p for p in game.players if p.id == "nfl-00-0033873")
    assert mahomes.display_name == "Patrick Mahomes"
    assert len(game.players) == 23

    unlisted = build_game(row.model_copy(update={"home_qb_id": "00-0000001"}), teams, plays, {})
    assert next(p for p in unlisted.players if p.id == "nfl-00-0000001").display_name == (
        "Aaron Rodgers"
    )
