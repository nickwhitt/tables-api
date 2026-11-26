from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel

from tables.leagues import League


class DomainModel(BaseModel):
    model_config = ConfigDict(
        alias_generator=to_camel,
        validate_by_name=True,
        validate_by_alias=True,
        serialize_by_alias=True,
        from_attributes=True,
    )


class SeasonType(StrEnum):
    PRESEASON = "preseason"
    REGULAR = "regular"
    POSTSEASON = "postseason"


def make_team_id(league: League, abbreviation: str) -> str:
    return f"{league}-{abbreviation.lower()}"


def split_team_id(team_id: str) -> tuple[League, str]:
    """`"nfl-pit"` -> `(League.NFL, "pit")`"""
    league, _, abbreviation = team_id.partition("-")
    return League(league), abbreviation


class TeamAttributes(DomainModel):
    league: League
    abbreviation: str
    display_name: str
    location: str | None
    name: str | None
    conference: str | None
    division: str | None
    color: str | None = Field(description='Hex RGB without "#", e.g. "a71930"')


class Team(TeamAttributes):
    id: str


class GameAttributes(DomainModel):
    league: League
    season: int
    season_type: SeasonType
    week: int
    start_time: datetime
    status_detail: str = Field(description='"Final" or "Final/OT"')
    home_score: int
    away_score: int
    neutral_site: bool


class Game(GameAttributes):
    id: str
    home_team_id: str
    away_team_id: str
