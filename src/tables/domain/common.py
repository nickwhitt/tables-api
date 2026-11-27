from datetime import date, datetime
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
    REGULAR = "regular"
    POSTSEASON = "postseason"


def make_team_id(league: League, abbreviation: str) -> str:
    return f"{league}-{abbreviation.lower()}"


def split_team_id(team_id: str) -> tuple[League, str]:
    """`"nfl-pit"` -> `(League.NFL, "pit")`"""
    league, _, abbreviation = team_id.partition("-")
    return League(league), abbreviation


def make_player_id(league: League, gsis_id: str) -> str:
    return f"{league}-{gsis_id.lower()}"


def split_player_id(player_id: str) -> tuple[League, str]:
    """`"nfl-00-0023459"` -> `(League.NFL, "00-0023459")`"""
    league, _, gsis_id = player_id.partition("-")
    return League(league), gsis_id


class TeamAttributes(DomainModel):
    league: League
    abbreviation: str
    display_name: str
    location: str | None
    name: str | None
    conference: str | None
    division: str | None
    color: str | None = Field(description='Primary color, hex RGB without "#", e.g. "a71930"')
    secondary_color: str | None = Field(description="Same format as `color`")
    tertiary_color: str | None = Field(description="Same format as `color`")
    quaternary_color: str | None = Field(description="Same format as `color`")
    logo_url: str | None
    squared_logo_url: str | None = Field(description="Logo cropped to a square")
    wordmark_url: str | None
    conference_logo_url: str | None


class Team(TeamAttributes):
    id: str


class PlayerAttributes(DomainModel):
    league: League
    display_name: str
    first_name: str | None
    last_name: str | None
    position: str | None
    birth_date: date | None
    height: int | None = Field(description="Inches")
    weight: int | None = Field(description="Pounds")
    college: str | None
    headshot_url: str | None
    jersey_number: int | None = Field(description="Most recent jersey number")
    rookie_season: int | None


class Player(PlayerAttributes):
    id: str


class GameAttributes(DomainModel):
    league: League
    season: int
    season_type: SeasonType
    week: int
    start_time: datetime
    overtime: bool = Field(description="Went to overtime")
    home_score: int
    away_score: int
    neutral_site: bool
    stadium: str | None
    roof: str | None = Field(description='"outdoors", "dome", "closed" or "open"')
    surface: str | None = Field(description='e.g. "grass", "fieldturf"')
    temperature: int | None = Field(description="Degrees Fahrenheit; null for indoor games")
    wind_speed: int | None = Field(description="Miles per hour; null for indoor games")
    referee: str | None
    home_coach: str | None
    away_coach: str | None
    home_rest_days: int | None = Field(description="Days since the home team's previous game")
    away_rest_days: int | None = Field(description="Days since the away team's previous game")
    division_game: bool
    spread: float | None = Field(
        description="Closing point spread. Positive when the home team was favored, "
        "negative when the away team was"
    )
    over_under: float | None = Field(description="Closing total points line")
    home_moneyline: int | None = Field(description="American odds")
    away_moneyline: int | None = Field(description="American odds")
    home_spread_odds: int | None = Field(description="American odds on the home team's spread")
    away_spread_odds: int | None = Field(description="American odds on the away team's spread")
    over_odds: int | None = Field(description="American odds on the total going over")
    under_odds: int | None = Field(description="American odds on the total going under")


class Game(GameAttributes):
    id: str
    home_team_id: str
    away_team_id: str
    home_quarterback_id: str | None  # starting quarterback
    away_quarterback_id: str | None
