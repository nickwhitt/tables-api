from datetime import date
from typing import Annotated, Any

from pydantic import BaseModel, BeforeValidator, ConfigDict, field_validator


def _flag(value: Any) -> bool:
    return value not in (None, "", "0", "0.0", 0, False)


Flag = Annotated[bool, BeforeValidator(_flag)]


class NflverseRow(BaseModel):
    model_config = ConfigDict(extra="ignore")

    @field_validator("*", mode="before")
    @classmethod
    def _blank_is_none(cls, value: Any) -> Any:
        return None if value == "" else value


class ScheduleRow(NflverseRow):
    """schedules/games.csv"""

    game_id: str
    season: int
    game_type: str  # REG, WC, DIV, CON, SB
    week: int
    gameday: date
    gametime: str | None  # US/Eastern, "13:00"
    away_team: str
    home_team: str
    away_score: int | None  # blank until the game is final
    home_score: int | None
    location: str  # "Home" or "Neutral"
    overtime: int | None
    stadium: str | None
    roof: str | None
    surface: str | None
    temp: int | None
    wind: int | None
    referee: str | None
    home_coach: str | None
    away_coach: str | None
    home_qb_id: str | None
    away_qb_id: str | None
    home_qb_name: str | None
    away_qb_name: str | None
    home_rest: int | None
    away_rest: int | None
    div_game: Flag
    spread_line: float | None
    total_line: float | None
    home_moneyline: int | None
    away_moneyline: int | None
    home_spread_odds: int | None
    away_spread_odds: int | None
    over_odds: int | None
    under_odds: int | None


class TeamRow(NflverseRow):
    """teams/teams_colors_logos.csv"""

    team_abbr: str
    team_name: str
    team_nick: str
    team_conf: str | None
    team_division: str | None
    team_color: str | None
    team_color2: str | None
    team_color3: str | None
    team_color4: str | None
    team_logo_espn: str | None
    team_logo_squared: str | None
    team_wordmark: str | None
    team_conference_logo: str | None


class PlayerRow(NflverseRow):
    """players/players.csv.gz"""

    gsis_id: str
    display_name: str
    first_name: str | None
    last_name: str | None
    position: str | None
    birth_date: date | None
    height: int | None  # inches
    weight: int | None  # pounds
    college_name: str | None
    headshot: str | None
    jersey_number: int | None
    rookie_season: int | None


class PlayRow(NflverseRow):
    """pbp/play_by_play_{season}.csv.gz"""

    game_id: str
    play_id: int
    order_sequence: float
    qtr: int
    time: str | None
    quarter_seconds_remaining: int | None
    down: int | None
    ydstogo: int | None
    yrdln: str | None
    yardline_100: int | None
    posteam: str | None
    play_type_nfl: str | None
    yards_gained: int | None
    sp: Flag
    penalty: Flag
    interception: Flag
    fumble_lost: Flag
    total_home_score: int
    total_away_score: int
    desc: str | None
    fixed_drive: int | None
    fixed_drive_result: str | None
    drive_play_count: int | None
    drive_first_downs: int | None
    drive_ended_with_score: int | None
    drive_time_of_possession: str | None
    drive_quarter_start: int | None
    drive_quarter_end: int | None
    drive_game_clock_start: str | None
    drive_game_clock_end: str | None
    drive_start_yard_line: str | None
    drive_end_yard_line: str | None
    drive_start_transition: str | None
    drive_end_transition: str | None
    ydsnet: int | None
    goal_to_go: Flag
    shotgun: Flag
    no_huddle: Flag
    qb_dropback: Flag
    qb_scramble: Flag
    qb_kneel: Flag
    qb_spike: Flag
    pass_length: str | None
    pass_location: str | None
    air_yards: int | None
    yards_after_catch: int | None
    run_location: str | None
    run_gap: str | None
    kick_distance: int | None
    field_goal_result: str | None
    extra_point_result: str | None
    two_point_conv_result: str | None
    return_yards: int | None
    penalty_type: str | None
    penalty_yards: int | None
    penalty_team: str | None
    passer_player_id: str | None
    passer_player_name: str | None
    rusher_player_id: str | None
    rusher_player_name: str | None
    receiver_player_id: str | None
    receiver_player_name: str | None
    kicker_player_id: str | None
    kicker_player_name: str | None
    punter_player_id: str | None
    punter_player_name: str | None
    kickoff_returner_player_id: str | None
    kickoff_returner_player_name: str | None
    punt_returner_player_id: str | None
    punt_returner_player_name: str | None
    replay_or_challenge: Flag
    replay_or_challenge_result: str | None
    game_seconds_remaining: int | None
    half_seconds_remaining: int | None
    home_timeouts_remaining: int | None
    away_timeouts_remaining: int | None
    pass_attempt: Flag
    complete_pass: Flag
    incomplete_pass: Flag
    rush_attempt: Flag
    sack: Flag
    qb_hit: Flag
    tackled_for_loss: Flag
    first_down: Flag
    third_down_converted: Flag
    third_down_failed: Flag
    fourth_down_converted: Flag
    fourth_down_failed: Flag
    touchdown: Flag
    pass_touchdown: Flag
    rush_touchdown: Flag
    return_touchdown: Flag
    fumble: Flag
    safety: Flag
    touchback: Flag
    field_goal_attempt: Flag
    extra_point_attempt: Flag
    two_point_attempt: Flag
    kickoff_attempt: Flag
    punt_attempt: Flag
    punt_blocked: Flag
    punt_inside_twenty: Flag
    punt_fair_catch: Flag
    kickoff_inside_twenty: Flag
    ep: float | None
    epa: float | None
    wp: float | None
    wpa: float | None
    home_wp: float | None
    home_wp_post: float | None
    vegas_wp: float | None
    cp: float | None
    cpoe: float | None
    xpass: float | None
    pass_oe: float | None
    success: bool | None
    series: int | None
    series_result: str | None
    drive_inside20: Flag
    drive_yards_penalized: int | None
