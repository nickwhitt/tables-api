from fastapi import APIRouter, Depends, Path, Request
from sqlalchemy.orm import Session

from tables.api.deps import ERROR_RESPONSES, get_session, render
from tables.api.resources import FIELDS, PLAYERS, PlayerDocument, Urls, player_resource
from tables.domain.common import make_player_id
from tables.jsonapi.document import JsonApiResponse
from tables.jsonapi.errors import JsonApiError
from tables.jsonapi.query import Fieldsets, fieldsets_param, known_filters
from tables.leagues import League
from tables.store import repo

PlayerPath = Path(description="Player id as used in URLs, e.g. 00-0023459")

player_fields = fieldsets_param({PLAYERS: FIELDS[PLAYERS]})


def router(league: League) -> APIRouter:
    api = APIRouter(
        prefix=f"/{league}/players",
        tags=[f"{league} players"],
        responses=ERROR_RESPONSES,
        dependencies=[Depends(known_filters())],
    )

    @api.get("/{player}", response_model=PlayerDocument, summary="One player")
    def get_player(
        request: Request,
        player: str = PlayerPath,
        session: Session = Depends(get_session),
        fields: Fieldsets = Depends(player_fields),
    ) -> JsonApiResponse:
        found = repo.get_player(session, make_player_id(league, player))
        if found is None:
            raise JsonApiError(404, "Player not found", f"No {league} player '{player}'.")
        document = PlayerDocument(
            data=player_resource(found, Urls(request)), links={"self": str(request.url)}
        )
        return render(document, fields)

    return api
