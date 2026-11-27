from collections import defaultdict
from datetime import datetime, time
from zoneinfo import ZoneInfo

from tables.domain.common import Game, Player, SeasonType, Team, make_player_id, make_team_id
from tables.domain.football import Drive, FootballGame, FootballPlay
from tables.leagues import League
from tables.nflverse.models import PlayerRow, PlayRow, ScheduleRow, TeamRow

LEAGUE = League.NFL
EASTERN = ZoneInfo("America/New_York")


class GameNotFinalError(Exception):
    pass


class GameUnavailableError(Exception):
    """Final on the schedule, but its plays haven't been published yet."""


def build_game(
    schedule: ScheduleRow,
    teams: dict[str, TeamRow],
    plays: list[PlayRow],
    players: dict[str, PlayerRow] | None = None,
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
        overtime=bool(schedule.overtime),
        home_score=schedule.home_score,
        away_score=schedule.away_score,
        neutral_site=schedule.location == "Neutral",
        stadium=schedule.stadium,
        roof=schedule.roof,
        surface=schedule.surface,
        temperature=schedule.temp,
        wind_speed=schedule.wind,
        referee=schedule.referee,
        home_coach=schedule.home_coach,
        away_coach=schedule.away_coach,
        home_rest_days=schedule.home_rest,
        away_rest_days=schedule.away_rest,
        division_game=schedule.div_game,
        spread=schedule.spread_line,
        over_under=schedule.total_line,
        home_moneyline=schedule.home_moneyline,
        away_moneyline=schedule.away_moneyline,
        home_spread_odds=schedule.home_spread_odds,
        away_spread_odds=schedule.away_spread_odds,
        over_odds=schedule.over_odds,
        under_odds=schedule.under_odds,
        home_team_id=make_team_id(LEAGUE, schedule.home_team),
        away_team_id=make_team_id(LEAGUE, schedule.away_team),
        home_quarterback_id=_player_id(schedule.home_qb_id),
        away_quarterback_id=_player_id(schedule.away_qb_id),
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

    player_models = _players(schedule, ordered, players or {})

    return FootballGame(
        game=game,
        teams=team_models,
        players=player_models,
        drives=drives,
        plays=football_plays,
    )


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
            secondary_color=None,
            tertiary_color=None,
            quaternary_color=None,
            logo_url=None,
            squared_logo_url=None,
            wordmark_url=None,
            conference_logo_url=None,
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
        color=_hex(row.team_color),
        secondary_color=_hex(row.team_color2),
        tertiary_color=_hex(row.team_color3),
        quaternary_color=_hex(row.team_color4),
        logo_url=row.team_logo_espn,
        squared_logo_url=row.team_logo_squared,
        wordmark_url=row.team_wordmark,
        conference_logo_url=row.team_conference_logo,
    )


def _players(
    schedule: ScheduleRow, plays: list[PlayRow], rows: dict[str, PlayerRow]
) -> list[Player]:
    """Starting quarterbacks and players credited on a play. Ids missing from the players
    file keep the name the schedule or play gave."""
    names: dict[str, str | None] = {}
    for gsis_id, name in (
        (schedule.home_qb_id, schedule.home_qb_name),
        (schedule.away_qb_id, schedule.away_qb_name),
    ):
        if gsis_id:
            names.setdefault(gsis_id, name)
    for p in plays:
        for gsis_id, name in credited_players(p):
            names.setdefault(gsis_id, name)
    return [_player(gsis_id, rows.get(gsis_id), name) for gsis_id, name in sorted(names.items())]


def credited_players(p: PlayRow) -> list[tuple[str, str | None]]:
    """(gsis id, name) of every player a play links to."""
    pairs = (
        (p.passer_player_id, p.passer_player_name),
        (p.rusher_player_id, p.rusher_player_name),
        (p.receiver_player_id, p.receiver_player_name),
        *_kicker(p),
        *_returner(p),
    )
    return [(gsis_id, name) for gsis_id, name in pairs if gsis_id]


def _kicker(p: PlayRow) -> tuple[tuple[str | None, str | None]]:
    if p.kicker_player_id:
        return ((p.kicker_player_id, p.kicker_player_name),)
    return ((p.punter_player_id, p.punter_player_name),)


def _returner(p: PlayRow) -> tuple[tuple[str | None, str | None]]:
    if p.kickoff_returner_player_id:
        return ((p.kickoff_returner_player_id, p.kickoff_returner_player_name),)
    return ((p.punt_returner_player_id, p.punt_returner_player_name),)


def _player(gsis_id: str, row: PlayerRow | None, fallback_name: str | None) -> Player:
    return Player(
        id=make_player_id(LEAGUE, gsis_id),
        league=LEAGUE,
        display_name=row.display_name if row else fallback_name or gsis_id,
        first_name=row.first_name if row else None,
        last_name=row.last_name if row else None,
        position=row.position if row else None,
        birth_date=row.birth_date if row else None,
        height=row.height if row else None,
        weight=row.weight if row else None,
        college=row.college_name if row else None,
        headshot_url=row.headshot if row else None,
        jersey_number=row.jersey_number if row else None,
        rookie_season=row.rookie_season if row else None,
    )


def _hex(color: str | None) -> str | None:
    return color.lstrip("#").lower() if color else None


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
        reached_red_zone=summary.drive_inside20,
        penalty_yards=summary.drive_yards_penalized,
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
        scoring_play=p.sp,
        penalty=p.penalty,
        turnover=p.interception or p.fumble_lost,
        home_score=p.total_home_score,
        away_score=p.total_away_score,
        game_clock_seconds=p.game_seconds_remaining,
        half_clock_seconds=p.half_seconds_remaining,
        home_timeouts=p.home_timeouts_remaining,
        away_timeouts=p.away_timeouts_remaining,
        goal_to_go=p.goal_to_go,
        shotgun=p.shotgun,
        no_huddle=p.no_huddle,
        series=p.series,
        series_result=p.series_result,
        pass_length=p.pass_length,
        pass_location=p.pass_location,
        air_yards=p.air_yards,
        yards_after_catch=p.yards_after_catch,
        run_location=p.run_location,
        run_gap=p.run_gap,
        kick_distance=p.kick_distance,
        return_yards=p.return_yards,
        field_goal_result=p.field_goal_result,
        extra_point_result=p.extra_point_result,
        two_point_result=p.two_point_conv_result,
        penalty_type=p.penalty_type,
        penalty_yards=p.penalty_yards,
        penalty_team_id=make_team_id(LEAGUE, p.penalty_team) if p.penalty_team else None,
        passer_id=_player_id(p.passer_player_id),
        rusher_id=_player_id(p.rusher_player_id),
        receiver_id=_player_id(p.receiver_player_id),
        kicker_id=_player_id(_kicker(p)[0][0]),
        returner_id=_player_id(_returner(p)[0][0]),
        replay_challenge=p.replay_or_challenge,
        replay_challenge_result=p.replay_or_challenge_result,
        pass_attempt=p.pass_attempt,
        complete_pass=p.complete_pass,
        incomplete_pass=p.incomplete_pass,
        rush_attempt=p.rush_attempt,
        qb_dropback=p.qb_dropback,
        qb_scramble=p.qb_scramble,
        qb_kneel=p.qb_kneel,
        qb_spike=p.qb_spike,
        sack=p.sack,
        qb_hit=p.qb_hit,
        tackled_for_loss=p.tackled_for_loss,
        first_down=p.first_down,
        third_down_converted=p.third_down_converted,
        third_down_failed=p.third_down_failed,
        fourth_down_converted=p.fourth_down_converted,
        fourth_down_failed=p.fourth_down_failed,
        touchdown=p.touchdown,
        pass_touchdown=p.pass_touchdown,
        rush_touchdown=p.rush_touchdown,
        return_touchdown=p.return_touchdown,
        interception=p.interception,
        fumble=p.fumble,
        fumble_lost=p.fumble_lost,
        safety=p.safety,
        touchback=p.touchback,
        field_goal_attempt=p.field_goal_attempt,
        extra_point_attempt=p.extra_point_attempt,
        two_point_attempt=p.two_point_attempt,
        kickoff_attempt=p.kickoff_attempt,
        punt_attempt=p.punt_attempt,
        punt_blocked=p.punt_blocked,
        punt_inside_twenty=p.punt_inside_twenty,
        punt_fair_catch=p.punt_fair_catch,
        kickoff_inside_twenty=p.kickoff_inside_twenty,
        expected_points=p.ep,
        expected_points_added=p.epa,
        win_probability=p.wp,
        win_probability_added=p.wpa,
        home_win_probability=p.home_wp,
        home_win_probability_after=p.home_wp_post,
        vegas_win_probability=p.vegas_wp,
        completion_probability=p.cp,
        completion_probability_over_expected=p.cpoe,
        pass_probability=p.xpass,
        pass_rate_over_expected=p.pass_oe,
        success=p.success,
    )


def _player_id(gsis_id: str | None) -> str | None:
    return make_player_id(LEAGUE, gsis_id) if gsis_id else None


def _lower(value: str | None) -> str | None:
    return value.lower() if value else None
