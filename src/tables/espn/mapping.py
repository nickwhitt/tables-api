from typing import Any

from tables.domain.common import Game, Team, make_team_id
from tables.domain.football import Drive, FootballGame, FootballPlay
from tables.espn import models as espn
from tables.espn.codes import SEASON_TYPES
from tables.leagues import League


class GameNotFinalError(Exception):
    pass


def parse_summary(league: League, payload: dict[str, Any]) -> FootballGame:
    summary = espn.Summary.model_validate(payload)
    header = summary.header
    competition = header.competitions[0]
    status = competition.status.type
    if not status.completed:
        raise GameNotFinalError(f"Game {header.id} is not final: {status.detail}")
    home = _competitor(competition, "home")
    away = _competitor(competition, "away")

    game = Game(
        id=header.id,
        league=league,
        season=header.season.year,
        season_type=SEASON_TYPES[header.season.type],
        week=header.week,
        start_time=competition.date,
        status_detail=status.detail,
        home_score=int(home.score or 0),
        away_score=int(away.score or 0),
        neutral_site=competition.neutral_site,
        home_team_id=make_team_id(league, home.team.id),
        away_team_id=make_team_id(league, away.team.id),
    )
    teams = [_team(league, c.team) for c in (home, away)]

    drives: list[Drive] = []
    plays: list[FootballPlay] = []
    espn_drives = summary.drives.previous if summary.drives else []
    for sequence, espn_drive in enumerate(espn_drives, start=1):
        drive = _drive(league, game.id, sequence, espn_drive)
        drives.append(drive)
        plays.extend(_play(league, game.id, drive.id, p) for p in espn_drive.plays)
    plays.sort(key=lambda p: p.sequence)

    return FootballGame(game=game, teams=teams, drives=drives, plays=plays)


def event_ids(payload: dict[str, Any]) -> list[str]:
    return [event.id for event in espn.Scoreboard.model_validate(payload).events]


def _competitor(competition: espn.Competition, side: str) -> espn.Competitor:
    return next(c for c in competition.competitors if c.home_away == side)


def _team(league: League, info: espn.TeamInfo) -> Team:
    return Team(
        id=make_team_id(league, info.id),
        league=league,
        abbreviation=info.abbreviation,
        display_name=info.display_name,
        location=info.location,
        name=info.name,
        color=info.color,
    )


def _drive(league: League, game_id: str, sequence: int, d: espn.Drive) -> Drive:
    start = d.start or espn.DriveEdge()
    end = d.end or espn.DriveEdge()
    return Drive(
        id=d.id,
        game_id=game_id,
        team_id=make_team_id(league, d.team.id) if d.team else None,
        sequence=sequence,
        description=d.description,
        result=d.result,
        display_result=d.display_result,
        is_score=d.is_score,
        yards=d.yards,
        offensive_plays=d.offensive_plays,
        start_period=start.period.number if start.period else None,
        start_clock=start.clock.display_value if start.clock else None,
        start_position=start.text,
        end_period=end.period.number if end.period else None,
        end_clock=end.clock.display_value if end.clock else None,
        end_position=end.text,
        time_elapsed=d.time_elapsed.display_value if d.time_elapsed else None,
    )


def _play(league: League, game_id: str, drive_id: str, p: espn.Play) -> FootballPlay:
    start = p.start or espn.FieldPosition()
    # ESPN sends 0 or -1 for kickoffs, PATs and other non-downs.
    down = start.down if start.down in (1, 2, 3, 4) else None
    clock = p.clock.display_value if p.clock else None
    return FootballPlay(
        id=p.id,
        game_id=game_id,
        drive_id=drive_id,
        possession_team_id=make_team_id(league, start.team.id) if start.team else None,
        sequence=p.sequence_number,
        period=p.period.number,
        clock=clock,
        clock_seconds=_clock_seconds(clock),
        play_type=p.type.text if p.type else None,
        play_type_id=p.type.id if p.type else None,
        text=p.text,
        down=down,
        distance=start.distance if down else None,
        yard_line=start.yard_line,
        # ESPN sends 0 on timeouts and other non-plays.
        yards_to_endzone=start.yards_to_endzone or None,
        down_distance_text=(start.down_distance_text or "").strip() or None,
        yards=p.stat_yardage,
        scoring_play=p.scoring_play,
        penalty=p.is_penalty,
        turnover=p.is_turnover,
        home_score=p.home_score,
        away_score=p.away_score,
        wallclock=p.wallclock,
    )


def _clock_seconds(display: str | None) -> int | None:
    """'14:54' -> 894"""
    if not display:
        return None
    minutes, _, seconds = display.partition(":")
    try:
        return int(minutes) * 60 + int(float(seconds or 0))
    except ValueError:
        return None
