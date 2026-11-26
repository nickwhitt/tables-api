from dataclasses import dataclass
from datetime import datetime

from pydantic import Field

from tables.domain.common import DomainModel, Game, Team


class DriveAttributes(DomainModel):
    sequence: int = Field(description="Order within the game, starting at 1")
    description: str | None
    result: str | None
    display_result: str | None
    is_score: bool
    yards: int | None
    offensive_plays: int | None
    start_period: int | None
    start_clock: str | None
    start_position: str | None = Field(description='Field position, e.g. "PIT 38"')
    end_period: int | None
    end_clock: str | None
    end_position: str | None
    time_elapsed: str | None


class Drive(DriveAttributes):
    id: str
    game_id: str
    team_id: str | None


class FootballPlayAttributes(DomainModel):
    sequence: int = Field(description="Sort key within the game; not contiguous")
    period: int
    clock: str | None
    clock_seconds: int | None = Field(description="Seconds left in the period")
    play_type: str | None
    play_type_id: str | None
    text: str
    down: int | None = Field(
        description="1-4; null for kickoffs, PATs, timeouts and other non-downs"
    )
    distance: int | None
    yard_line: int | None = Field(description="0-100, measured from the home team's goal line")
    yards_to_endzone: int | None
    down_distance_text: str | None = Field(description='e.g. "1st & 10 at PIT 38"')
    yards: int | None = Field(description="Yards gained on the play")
    scoring_play: bool
    penalty: bool
    turnover: bool
    home_score: int
    away_score: int
    wallclock: datetime | None


class FootballPlay(FootballPlayAttributes):
    id: str
    game_id: str
    drive_id: str | None
    possession_team_id: str | None  # at the start of the play (kicking team on kickoffs)


@dataclass(frozen=True)
class FootballGame:
    game: Game
    teams: list[Team]
    drives: list[Drive]
    plays: list[FootballPlay]
