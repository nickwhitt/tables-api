from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from tables.api.deps import ERROR_RESPONSES, get_session, render
from tables.api.resources import FIELDS, TEAMS, TeamDocument, TeamListDocument, Urls, team_resource
from tables.jsonapi.document import JsonApiResponse
from tables.jsonapi.errors import JsonApiError
from tables.jsonapi.query import Fieldsets, fieldsets_param
from tables.leagues import League
from tables.store import repo

router = APIRouter(prefix="/teams", tags=["teams"], responses=ERROR_RESPONSES)

team_fields = fieldsets_param({TEAMS: FIELDS[TEAMS]})


@router.get("", response_model=TeamListDocument, summary="List teams")
def list_teams(
    request: Request,
    session: Session = Depends(get_session),
    league: League | None = Query(None, alias="filter[league]"),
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


@router.get("/{team_id}", response_model=TeamDocument, summary="Get one team")
def get_team(
    team_id: str,
    request: Request,
    session: Session = Depends(get_session),
    fields: Fieldsets = Depends(team_fields),
) -> JsonApiResponse:
    team = repo.get_team(session, team_id)
    if team is None:
        raise JsonApiError(404, "Team not found", f"No team with id {team_id}.")
    document = TeamDocument(
        data=team_resource(team, Urls(request)), links={"self": str(request.url)}
    )
    return render(document, fields)
