from fastapi import APIRouter, Depends, Path, Request
from sqlalchemy.orm import Session

from tables.api.deps import ERROR_RESPONSES, get_session, render
from tables.api.resources import (
    FIELDS,
    TEAMS,
    TeamDocument,
    TeamListDocument,
    Urls,
    team_resource,
)
from tables.domain.common import Team, make_team_id
from tables.jsonapi.document import JsonApiResponse
from tables.jsonapi.errors import JsonApiError
from tables.jsonapi.query import Fieldsets, fieldsets_param, known_filters
from tables.leagues import League
from tables.store import repo

TeamPath = Path(description="Team abbreviation, e.g. phi")

team_fields = fieldsets_param({TEAMS: FIELDS[TEAMS]})


def router(league: League) -> APIRouter:
    api = APIRouter(
        prefix=f"/{league}/teams",
        tags=[f"{league} teams"],
        responses=ERROR_RESPONSES,
        dependencies=[Depends(known_filters())],
    )

    def require_team(session: Session, team: str) -> Team:
        found = repo.get_team(session, make_team_id(league, team))
        if found is None:
            raise JsonApiError(404, "Team not found", f"No {league} team '{team}'.")
        return found

    @api.get("", response_model=TeamListDocument, summary="All teams")
    def list_teams(
        request: Request,
        session: Session = Depends(get_session),
        fields: Fieldsets = Depends(team_fields),
    ) -> JsonApiResponse:
        url = Urls(request)
        teams = repo.list_teams(session, league=league)
        document = TeamListDocument(
            data=[team_resource(t, url) for t in teams],
            links={"self": str(request.url)},
            meta={"total": len(teams)},
        )
        return render(document, fields)

    @api.get("/{team}", response_model=TeamDocument, summary="One team")
    def get_team(
        request: Request,
        team: str = TeamPath,
        session: Session = Depends(get_session),
        fields: Fieldsets = Depends(team_fields),
    ) -> JsonApiResponse:
        found = require_team(session, team)
        document = TeamDocument(
            data=team_resource(found, Urls(request)), links={"self": str(request.url)}
        )
        return render(document, fields)

    return api
