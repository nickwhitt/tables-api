from typing import Annotated, ClassVar, Literal

from fastapi import Request
from pydantic import BaseModel, Field

from tables.domain.common import Game, GameAttributes, Team, TeamAttributes, split_team_id
from tables.domain.football import (
    Drive,
    DriveAttributes,
    FootballPlay,
    FootballPlayAttributes,
)
from tables.jsonapi.document import (
    Document,
    Links,
    Relationship,
    Resource,
    ResourceIdentifier,
)

TEAMS = "teams"
GAMES = "games"
DRIVES = "drives"
FOOTBALL_PLAYS = "footballPlays"


class TeamResource(Resource):
    type: Literal["teams"]
    attributes: TeamAttributes
    relationship_names: ClassVar[frozenset[str]] = frozenset({"games"})


class GameResource(Resource):
    type: Literal["games"]
    attributes: GameAttributes
    relationship_names: ClassVar[frozenset[str]] = frozenset(
        {"homeTeam", "awayTeam", "drives", "plays"}
    )


class DriveResource(Resource):
    type: Literal["drives"]
    attributes: DriveAttributes
    relationship_names: ClassVar[frozenset[str]] = frozenset({"game", "team", "plays"})


class FootballPlayResource(Resource):
    type: Literal["footballPlays"]
    attributes: FootballPlayAttributes
    relationship_names: ClassVar[frozenset[str]] = frozenset(
        {"game", "drive", "possessionTeam", "penaltyTeam"}
    )


IncludedResource = Annotated[
    TeamResource | GameResource | DriveResource | FootballPlayResource,
    Field(discriminator="type"),
]


class GameDocument(Document[GameResource]):
    included: list[IncludedResource] | None = None


class GameListDocument(Document[list[GameResource]]):
    included: list[IncludedResource] | None = None


class TeamDocument(Document[TeamResource]):
    pass


class TeamListDocument(Document[list[TeamResource]]):
    pass


class DriveListDocument(Document[list[DriveResource]]):
    pass


class FootballPlayListDocument(Document[list[FootballPlayResource]]):
    pass


def _field_names(resource: type[Resource]) -> frozenset[str]:
    attributes = resource.model_fields["attributes"].annotation
    assert isinstance(attributes, type) and issubclass(attributes, BaseModel)
    names = {f.alias or n for n, f in attributes.model_fields.items()}
    return frozenset(names | resource.relationship_names)


# Valid `fields[type]` names per resource type.
FIELDS: dict[str, frozenset[str]] = {
    TEAMS: _field_names(TeamResource),
    GAMES: _field_names(GameResource),
    DRIVES: _field_names(DriveResource),
    FOOTBALL_PLAYS: _field_names(FootballPlayResource),
}


class Urls:
    """Canonical URLs: /{league}/teams/{abbr} and /{league}/games/{season}/{week}/{home}."""

    def __init__(self, request: Request) -> None:
        self.base = str(request.base_url).rstrip("/")

    def team(self, team_id: str) -> str:
        league, abbreviation = split_team_id(team_id)
        return f"{self.base}/{league}/teams/{abbreviation}"

    def team_games(self, team_id: str) -> str:
        return f"{self.team(team_id)}/games"

    def game(self, game: Game) -> str:
        _, home = split_team_id(game.home_team_id)
        return f"{self.base}/{game.league}/games/{game.season}/{game.week}/{home}"


def _attributes[A: BaseModel](model: type[A], obj: BaseModel) -> A:
    return model.model_validate(obj.model_dump(include=set(model.model_fields)))


def _to_one(type_: str, id_: str | None, related: str | None = None) -> Relationship:
    return Relationship(
        data=ResourceIdentifier(type=type_, id=id_) if id_ else None,
        links=Links(related=related) if related else None,
    )


def _to_many(type_: str, ids: list[str] | None, related: str) -> Relationship:
    if ids is None:
        return Relationship(links=Links(related=related))
    return Relationship(
        data=[ResourceIdentifier(type=type_, id=i) for i in ids], links=Links(related=related)
    )


def team_resource(team: Team, url: Urls) -> TeamResource:
    return TeamResource(
        type=TEAMS,
        id=team.id,
        attributes=_attributes(TeamAttributes, team),
        relationships={"games": Relationship(links=Links(related=url.team_games(team.id)))},
        links=Links(self_=url.team(team.id)),
    )


def game_resource(
    game: Game,
    url: Urls,
    *,
    drive_ids: list[str] | None = None,
    play_ids: list[str] | None = None,
) -> GameResource:
    game_url = url.game(game)
    return GameResource(
        type=GAMES,
        id=game.id,
        attributes=_attributes(GameAttributes, game),
        relationships={
            "homeTeam": _to_one(TEAMS, game.home_team_id, url.team(game.home_team_id)),
            "awayTeam": _to_one(TEAMS, game.away_team_id, url.team(game.away_team_id)),
            "drives": _to_many(DRIVES, drive_ids, f"{game_url}/drives"),
            "plays": _to_many(FOOTBALL_PLAYS, play_ids, f"{game_url}/plays"),
        },
        links=Links(self_=game_url),
    )


def drive_resource(drive: Drive, game_url: str, url: Urls) -> DriveResource:
    return DriveResource(
        type=DRIVES,
        id=drive.id,
        attributes=_attributes(DriveAttributes, drive),
        relationships={
            "game": _to_one(GAMES, drive.game_id, game_url),
            "team": _to_one(
                TEAMS, drive.team_id, url.team(drive.team_id) if drive.team_id else None
            ),
            "plays": Relationship(
                links=Links(related=f"{game_url}/plays?filter[drive]={drive.id}")
            ),
        },
    )


def football_play_resource(play: FootballPlay, game_url: str, url: Urls) -> FootballPlayResource:
    team = play.possession_team_id
    penalty_team = play.penalty_team_id
    return FootballPlayResource(
        type=FOOTBALL_PLAYS,
        id=play.id,
        attributes=_attributes(FootballPlayAttributes, play),
        relationships={
            "game": _to_one(GAMES, play.game_id, game_url),
            "drive": _to_one(DRIVES, play.drive_id),
            "possessionTeam": _to_one(TEAMS, team, url.team(team) if team else None),
            "penaltyTeam": _to_one(
                TEAMS, penalty_team, url.team(penalty_team) if penalty_team else None
            ),
        },
    )
