from collections import defaultdict
from datetime import datetime, time
from zoneinfo import ZoneInfo

from tables.domain.common import Game, SeasonType, Team, make_team_id
from tables.domain.football import Drive, FootballGame, FootballPlay
from tables.leagues import League
from tables.nflverse.models import PlayRow, ScheduleRow, TeamRow

LEAGUE = League.NFL
EASTERN = ZoneInfo("America/New_York")


class GameNotFinalError(Exception):
    pass


class GameUnavailableError(Exception):
    """Final on the schedule, but its plays haven't been published yet."""


def build_game(
    schedule: ScheduleRow, teams: dict[str, TeamRow], plays: list[PlayRow]
) -> FootballGame:
    if schedule.home_score is None or schedule.away_score is None:
        raise GameNotFinalError(f"{schedule.game_id} is not final")
    if not plays:
        raise GameUnavailableError(f"{schedule.game_id} has no plays published yet")

    game = Game(
        id=schedule.game_id,
        league=LEAGUE,
        season=schedule.season,
        season_type=season_type_of(schedule),
        week=schedule.week,
        start_time=_kickoff(schedule),
        status_detail="Final/OT" if schedule.overtime else "Final",
        home_score=schedule.home_score,
        away_score=schedule.away_score,
        neutral_site=schedule.location == "Neutral",
        home_team_id=make_team_id(LEAGUE, schedule.home_team),
        away_team_id=make_team_id(LEAGUE, schedule.away_team),
    )
    abbreviations = (schedule.home_team, schedule.away_team)
    team_models = [_team(abbr, teams.get(abbr)) for abbr in abbreviations]

    ordered = sorted(plays, key=lambda p: p.order_sequence)
    by_drive: dict[int, list[PlayRow]] = defaultdict(list)
    for play in ordered:
        if play.fixed_drive is not None:
            by_drive[play.fixed_drive].append(play)
    drives = [_drive(game.id, number, rows) for number, rows in sorted(by_drive.items())]
    football_plays = [_play(game.id, sequence, p) for sequence, p in enumerate(ordered, start=1)]

    return FootballGame(game=game, teams=team_models, drives=drives, plays=football_plays)


def season_type_of(schedule: ScheduleRow) -> SeasonType:
    return SeasonType.REGULAR if schedule.game_type == "REG" else SeasonType.POSTSEASON


def _kickoff(schedule: ScheduleRow) -> datetime:
    clock = time.fromisoformat(schedule.gametime) if schedule.gametime else time(0)
    return datetime.combine(schedule.gameday, clock, tzinfo=EASTERN)


def _team(abbreviation: str, row: TeamRow | None) -> Team:
    if row is None:
        return Team(
            id=make_team_id(LEAGUE, abbreviation),
            league=LEAGUE,
            abbreviation=abbreviation,
            display_name=abbreviation,
            location=None,
            name=None,
            conference=None,
            division=None,
            color=None,
        )
    return Team(
        id=make_team_id(LEAGUE, abbreviation),
        league=LEAGUE,
        abbreviation=abbreviation,
        display_name=row.team_name,
        location=row.team_name.removesuffix(row.team_nick).strip() or None,
        name=row.team_nick,
        conference=row.team_conf,
        division=row.team_division,
        color=row.team_color.lstrip("#").lower() if row.team_color else None,
    )


def _drive_id(game_id: str, number: int) -> str:
    return f"{game_id}-d{number}"


def _drive(game_id: str, number: int, rows: list[PlayRow]) -> Drive:
    # Drive columns are blank on administrative rows such as GAME_START.
    summary = next((r for r in rows if r.drive_play_count is not None), rows[0])
    team = next((r.posteam for r in rows if r.posteam), None)
    return Drive(
        id=_drive_id(game_id, number),
        game_id=game_id,
        team_id=make_team_id(LEAGUE, team) if team else None,
        sequence=number,
        result=summary.fixed_drive_result,
        is_score=bool(summary.drive_ended_with_score),
        play_count=summary.drive_play_count,
        first_downs=summary.drive_first_downs,
        yards=summary.ydsnet,
        time_of_possession=summary.drive_time_of_possession,
        start_period=summary.drive_quarter_start,
        start_clock=summary.drive_game_clock_start,
        start_position=summary.drive_start_yard_line,
        start_reason=_lower(summary.drive_start_transition),
        end_period=summary.drive_quarter_end,
        end_clock=summary.drive_game_clock_end,
        end_position=summary.drive_end_yard_line,
        end_reason=_lower(summary.drive_end_transition),
    )


def _play(game_id: str, sequence: int, p: PlayRow) -> FootballPlay:
    return FootballPlay(
        id=f"{game_id}-{p.play_id}",
        game_id=game_id,
        drive_id=_drive_id(game_id, p.fixed_drive) if p.fixed_drive is not None else None,
        possession_team_id=make_team_id(LEAGUE, p.posteam) if p.posteam else None,
        sequence=sequence,
        period=p.qtr,
        clock=p.time,
        clock_seconds=p.quarter_seconds_remaining,
        play_type=_lower(p.play_type_nfl),
        text=p.desc or "",
        down=p.down,
        distance=p.ydstogo if p.down else None,
        position=p.yrdln,
        yards_to_endzone=p.yardline_100,
        yards=p.yards_gained,
        scoring_play=bool(p.sp),
        penalty=bool(p.penalty),
        turnover=bool(p.interception or p.fumble_lost),
        home_score=p.total_home_score,
        away_score=p.total_away_score,
    )


def _lower(value: str | None) -> str | None:
    return value.lower() if value else None
