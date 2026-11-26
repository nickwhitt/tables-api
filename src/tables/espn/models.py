from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict
from pydantic.alias_generators import to_camel


class EspnModel(BaseModel):
    model_config = ConfigDict(extra="ignore", alias_generator=to_camel, validate_by_name=True)


class IdRef(EspnModel):
    id: str


class PeriodRef(EspnModel):
    number: int


class Clock(EspnModel):
    display_value: str


class PlayType(EspnModel):
    id: str
    text: str


class TeamInfo(EspnModel):
    id: str
    abbreviation: str
    display_name: str
    location: str | None = None
    name: str | None = None
    color: str | None = None


class Competitor(EspnModel):
    id: str
    home_away: Literal["home", "away"]
    score: str | None = None
    team: TeamInfo


class StatusType(EspnModel):
    completed: bool
    detail: str


class Status(EspnModel):
    type: StatusType


class Competition(EspnModel):
    id: str
    date: datetime
    neutral_site: bool = False
    status: Status
    competitors: list[Competitor]


class Season(EspnModel):
    year: int
    type: int


class Header(EspnModel):
    id: str
    season: Season
    week: int | None = None
    competitions: list[Competition]


class FieldPosition(EspnModel):
    down: int | None = None
    distance: int | None = None
    yard_line: int | None = None
    yards_to_endzone: int | None = None
    down_distance_text: str | None = None
    team: IdRef | None = None


class Play(EspnModel):
    id: str
    sequence_number: int
    type: PlayType | None = None
    text: str = ""
    period: PeriodRef
    clock: Clock | None = None
    home_score: int = 0
    away_score: int = 0
    scoring_play: bool = False
    is_penalty: bool = False
    is_turnover: bool = False
    stat_yardage: int | None = None
    start: FieldPosition | None = None
    wallclock: datetime | None = None


class DriveEdge(EspnModel):
    period: PeriodRef | None = None
    clock: Clock | None = None
    text: str | None = None


class Drive(EspnModel):
    id: str
    description: str | None = None
    team: IdRef | None = None
    start: DriveEdge | None = None
    end: DriveEdge | None = None
    time_elapsed: Clock | None = None
    yards: int | None = None
    is_score: bool = False
    offensive_plays: int | None = None
    result: str | None = None
    display_result: str | None = None
    plays: list[Play] = []


class Drives(EspnModel):
    previous: list[Drive] = []


class Summary(EspnModel):
    """GET {sport}/{league}/summary?event={id}"""

    header: Header
    drives: Drives | None = None  # absent before kickoff


class ScoreboardEvent(EspnModel):
    id: str


class Scoreboard(EspnModel):
    """GET {sport}/{league}/scoreboard?dates={season}&week={n}&seasontype={n}"""

    events: list[ScoreboardEvent] = []
