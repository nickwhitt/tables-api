from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from tables.api.deps import ERROR_RESPONSES, get_session, render
from tables.api.resources import (
    DRIVES,
    FIELDS,
    FOOTBALL_PLAYS,
    GAMES,
    TEAMS,
    DriveListDocument,
    FootballPlayListDocument,
    GameDocument,
    GameListDocument,
    IncludedResource,
    Urls,
    drive_resource,
    football_play_resource,
    game_resource,
    team_resource,
)
from tables.domain.common import Game, SeasonType
from tables.jsonapi.document import JsonApiResponse
from tables.jsonapi.errors import JsonApiError
from tables.jsonapi.query import Fieldsets, Page, fieldsets_param, include_param, page_param
from tables.leagues import League
from tables.store import repo

router = APIRouter(prefix="/games", tags=["games"], responses=ERROR_RESPONSES)


def _require_game(session: Session, game_id: str) -> Game:
    game = repo.get_game(session, game_id)
    if game is None:
        raise JsonApiError(
            404,
            "Game not found",
            f"Game {game_id} has not been ingested. Run: tables ingest {game_id}",
        )
    return game


def _included_teams(session: Session, games: list[Game], include: set[str], url: Urls) -> list:
    ids = {g.home_team_id for g in games if "homeTeam" in include}
    ids |= {g.away_team_id for g in games if "awayTeam" in include}
    return [team_resource(t, url) for t in repo.get_teams(session, ids)] if ids else []


@router.get("", response_model=GameListDocument, summary="List games")
def list_games(
    request: Request,
    session: Session = Depends(get_session),
    league: League | None = Query(None, alias="filter[league]"),
    season: int | None = Query(None, alias="filter[season]"),
    season_type: SeasonType | None = Query(None, alias="filter[seasonType]"),
    week: int | None = Query(None, alias="filter[week]"),
    team: str | None = Query(None, alias="filter[team]", description="Team id, e.g. nfl-23"),
    page: Page = Depends(page_param),
    include: set[str] = Depends(include_param("homeTeam", "awayTeam")),
    fields: Fieldsets = Depends(fieldsets_param({GAMES: FIELDS[GAMES], TEAMS: FIELDS[TEAMS]})),
) -> JsonApiResponse:
    games, total = repo.list_games(
        session,
        league=league,
        season=season,
        season_type=season_type,
        week=week,
        team_id=team,
        offset=page.offset,
        limit=page.size,
    )
    url = Urls(request)
    document = GameListDocument(
        data=[game_resource(g, url) for g in games],
        included=_included_teams(session, games, include, url) if include else None,
        links=page.links(request, total),
        meta={"total": total},
    )
    return render(document, fields)


@router.get("/{game_id}", response_model=GameDocument, summary="Get one game")
def get_game(
    game_id: str,
    request: Request,
    session: Session = Depends(get_session),
    include: set[str] = Depends(include_param("homeTeam", "awayTeam", "drives", "plays")),
    fields: Fieldsets = Depends(
        fieldsets_param({t: FIELDS[t] for t in (GAMES, TEAMS, DRIVES, FOOTBALL_PLAYS)})
    ),
) -> JsonApiResponse:
    game = _require_game(session, game_id)
    url = Urls(request)
    included: list[IncludedResource] = list(_included_teams(session, [game], include, url))

    drive_ids = play_ids = None
    if "drives" in include:
        drives = repo.get_drives(session, game_id)
        drive_ids = [d.id for d in drives]
        included += [drive_resource(d, url) for d in drives]
    if "plays" in include:
        plays = repo.get_plays(session, game_id)
        play_ids = [p.id for p in plays]
        included += [football_play_resource(p, url) for p in plays]

    document = GameDocument(
        data=game_resource(game, url, drive_ids=drive_ids, play_ids=play_ids),
        included=included if include else None,
        links={"self": str(request.url)},
    )
    return render(document, fields)


@router.get("/{game_id}/drives", response_model=DriveListDocument, summary="A game's drives")
def list_drives(
    game_id: str,
    request: Request,
    session: Session = Depends(get_session),
    fields: Fieldsets = Depends(fieldsets_param({DRIVES: FIELDS[DRIVES]})),
) -> JsonApiResponse:
    _require_game(session, game_id)
    url = Urls(request)
    drives = repo.get_drives(session, game_id)
    document = DriveListDocument(
        data=[drive_resource(d, url) for d in drives],
        links={"self": str(request.url)},
        meta={"total": len(drives)},
    )
    return render(document, fields)


@router.get(
    "/{game_id}/plays", response_model=FootballPlayListDocument, summary="A game's play-by-play"
)
def list_plays(
    game_id: str,
    request: Request,
    session: Session = Depends(get_session),
    period: int | None = Query(None, alias="filter[period]", ge=1),
    drive: str | None = Query(None, alias="filter[drive]", description="Drive id"),
    fields: Fieldsets = Depends(fieldsets_param({FOOTBALL_PLAYS: FIELDS[FOOTBALL_PLAYS]})),
) -> JsonApiResponse:
    _require_game(session, game_id)
    url = Urls(request)
    plays = repo.get_plays(session, game_id, period=period, drive_id=drive)
    document = FootballPlayListDocument(
        data=[football_play_resource(p, url) for p in plays],
        links={"self": str(request.url)},
        meta={"total": len(plays)},
    )
    return render(document, fields)
