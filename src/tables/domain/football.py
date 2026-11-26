from dataclasses import dataclass

from pydantic import Field

from tables.domain.common import DomainModel, Game, Team


class DriveAttributes(DomainModel):
    sequence: int = Field(description="Order within the game, starting at 1")
    result: str | None = Field(description='e.g. "Touchdown", "Punt", "Turnover on downs"')
    is_score: bool
    play_count: int | None
    first_downs: int | None
    yards: int | None = Field(description="Net yards")
    time_of_possession: str | None
    start_period: int | None
    start_clock: str | None
    start_position: str | None = Field(description='Field position, e.g. "PIT 38"')
    start_reason: str | None = Field(description='How the drive began, e.g. "kickoff", "punt"')
    end_period: int | None
    end_clock: str | None
    end_position: str | None
    end_reason: str | None = Field(description='How the drive ended, e.g. "touchdown", "punt"')


class Drive(DriveAttributes):
    id: str
    game_id: str
    team_id: str | None


class FootballPlayAttributes(DomainModel):
    sequence: int = Field(description="Order within the game, starting at 1")
    period: int = Field(description="5 or more for overtime")
    clock: str | None
    clock_seconds: int | None = Field(description="Seconds left in the period")
    play_type: str | None = Field(description='e.g. "pass", "rush", "kick_off", "timeout"')
    text: str
    down: int | None = Field(
        description="1-4; null for kickoffs, PATs, timeouts and other non-downs"
    )
    distance: int | None
    position: str | None = Field(description='Line of scrimmage, e.g. "PIT 38"')
    yards_to_endzone: int | None
    yards: int | None = Field(description="Yards gained on the play")
    scoring_play: bool
    penalty: bool
    turnover: bool
    home_score: int = Field(description="Score after the play")
    away_score: int = Field(description="Score after the play")


class FootballPlay(FootballPlayAttributes):
    id: str
    game_id: str
    drive_id: str | None
    possession_team_id: str | None  # receiving team on kickoffs


@dataclass(frozen=True)
class FootballGame:
    game: Game
    teams: list[Team]
    drives: list[Drive]
    plays: list[FootballPlay]
