from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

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
from tables.domain.common import Game, make_team_id
from tables.jsonapi.document import JsonApiResponse
from tables.jsonapi.errors import JsonApiError
from tables.jsonapi.query import Fieldsets, Page, fieldsets_param, include_param, page_param
from tables.leagues import League
from tables.store import repo

SeasonPath = Path(description="Season year, e.g. 2026")
WeekPath = Path(description="Week number; postseason weeks continue the count (19-22)")
TeamPath = Path(description="Either team's abbreviation, e.g. phi")

list_include = include_param("homeTeam", "awayTeam")
list_fields = fieldsets_param({GAMES: FIELDS[GAMES], TEAMS: FIELDS[TEAMS]})


def _included_teams(session: Session, games: list[Game], include: set[str], url: Urls) -> list:
    ids = {g.home_team_id for g in games if "homeTeam" in include}
    ids |= {g.away_team_id for g in games if "awayTeam" in include}
    return [team_resource(t, url) for t in repo.get_teams(session, ids)] if ids else []


def games_response(
    request: Request,
    session: Session,
    *,
    league: League,
    season: int | None = None,
    week: int | None = None,
    page: Page,
    include: set[str],
    fields: Fieldsets,
) -> JsonApiResponse:
    games, total = repo.list_games(
        session,
        league=league,
        season=season,
        week=week,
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


def router(league: League) -> APIRouter:
    api = APIRouter(prefix=f"/{league}/games", tags=[f"{league} games"], responses=ERROR_RESPONSES)

    def require_game(session: Session, season: int, week: int, team: str) -> Game:
        game = repo.find_game(
            session, league=league, season=season, week=week, team_id=make_team_id(league, team)
        )
        if game is None:
            raise JsonApiError(
                404,
                "Game not found",
                f"No {league} game for '{team}' in {season} week {week}.",
            )
        return game

    @api.get(
        "/latest",
        status_code=307,
        response_class=RedirectResponse,
        responses={307: {"description": "Redirects to the newest week with games"}},
        summary="The newest week's games",
    )
    def latest(request: Request, session: Session = Depends(get_session)) -> RedirectResponse:
        newest = repo.latest_week(session, league=league)
        if newest is None:
            raise JsonApiError(404, "No games", f"No {league} games are available.")
        target = Urls(request).week(league, *newest)
        if request.url.query:
            target = f"{target}?{request.url.query}"
        return RedirectResponse(target, status_code=307, headers={"Cache-Control": "no-cache"})

    @api.get("/{season}", response_model=GameListDocument, summary="A season's games")
    def list_season(
        request: Request,
        season: int = SeasonPath,
        session: Session = Depends(get_session),
        page: Page = Depends(page_param),
        include: set[str] = Depends(list_include),
        fields: Fieldsets = Depends(list_fields),
    ) -> JsonApiResponse:
        return games_response(
            request,
            session,
            league=league,
            season=season,
            page=page,
            include=include,
            fields=fields,
        )

    @api.get("/{season}/{week}", response_model=GameListDocument, summary="A week's games")
    def list_week(
        request: Request,
        season: int = SeasonPath,
        week: int = WeekPath,
        session: Session = Depends(get_session),
        page: Page = Depends(page_param),
        include: set[str] = Depends(list_include),
        fields: Fieldsets = Depends(list_fields),
    ) -> JsonApiResponse:
        return games_response(
            request,
            session,
            league=league,
            season=season,
            week=week,
            page=page,
            include=include,
            fields=fields,
        )

    @api.get("/{season}/{week}/{team}", response_model=GameDocument, summary="One game")
    def get_game(
        request: Request,
        season: int = SeasonPath,
        week: int = WeekPath,
        team: str = TeamPath,
        session: Session = Depends(get_session),
        include: set[str] = Depends(include_param("homeTeam", "awayTeam", "drives", "plays")),
        fields: Fieldsets = Depends(
            fieldsets_param({t: FIELDS[t] for t in (GAMES, TEAMS, DRIVES, FOOTBALL_PLAYS)})
        ),
    ) -> JsonApiResponse:
        game = require_game(session, season, week, team)
        url = Urls(request)
        game_url = url.game(game)
        included: list[IncludedResource] = list(_included_teams(session, [game], include, url))

        drive_ids = play_ids = None
        if "drives" in include:
            drives = repo.get_drives(session, game.id)
            drive_ids = [d.id for d in drives]
            included += [drive_resource(d, game_url, url) for d in drives]
        if "plays" in include:
            plays = repo.get_plays(session, game.id)
            play_ids = [p.id for p in plays]
            included += [football_play_resource(p, game_url, url) for p in plays]

        document = GameDocument(
            data=game_resource(game, url, drive_ids=drive_ids, play_ids=play_ids),
            included=included if include else None,
            links={"self": str(request.url)},
        )
        return render(document, fields)

    @api.get(
        "/{season}/{week}/{team}/drives",
        response_model=DriveListDocument,
        summary="A game's drives",
    )
    def list_drives(
        request: Request,
        season: int = SeasonPath,
        week: int = WeekPath,
        team: str = TeamPath,
        session: Session = Depends(get_session),
        fields: Fieldsets = Depends(fieldsets_param({DRIVES: FIELDS[DRIVES]})),
    ) -> JsonApiResponse:
        game = require_game(session, season, week, team)
        url = Urls(request)
        drives = repo.get_drives(session, game.id)
        document = DriveListDocument(
            data=[drive_resource(d, url.game(game), url) for d in drives],
            links={"self": str(request.url)},
            meta={"total": len(drives)},
        )
        return render(document, fields)

    @api.get(
        "/{season}/{week}/{team}/plays",
        response_model=FootballPlayListDocument,
        summary="A game's play-by-play",
    )
    def list_plays(
        request: Request,
        season: int = SeasonPath,
        week: int = WeekPath,
        team: str = TeamPath,
        session: Session = Depends(get_session),
        period: int | None = Query(None, alias="filter[period]", ge=1),
        drive: str | None = Query(None, alias="filter[drive]", description="Drive id"),
        fields: Fieldsets = Depends(fieldsets_param({FOOTBALL_PLAYS: FIELDS[FOOTBALL_PLAYS]})),
    ) -> JsonApiResponse:
        game = require_game(session, season, week, team)
        url = Urls(request)
        plays = repo.get_plays(session, game.id, period=period, drive_id=drive)
        document = FootballPlayListDocument(
            data=[football_play_resource(p, url.game(game), url) for p in plays],
            links={"self": str(request.url)},
            meta={"total": len(plays)},
        )
        return render(document, fields)

    return api
