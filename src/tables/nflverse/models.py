from datetime import date
from typing import Any

from pydantic import BaseModel, ConfigDict, field_validator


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


class TeamRow(NflverseRow):
    """teams/teams_colors_logos.csv"""

    team_abbr: str
    team_name: str
    team_nick: str
    team_conf: str | None
    team_division: str | None
    team_color: str | None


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
    sp: int | None
    penalty: int | None
    interception: int | None
    fumble_lost: int | None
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
