from fastapi import APIRouter, Depends, Path, Query, Request
from sqlalchemy.orm import Session
from starlette.responses import RedirectResponse

from tables.api.deps import ERROR_RESPONSES, get_session, render
from tables.api.resources import (
    DRIVES,
    FIELDS,
    FOOTBALL_PLAYS,
    GAMES,
    PLAYERS,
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
    player_resource,
    team_resource,
)
from tables.domain.common import Game, SeasonType, make_player_id, make_team_id
from tables.jsonapi.document import JsonApiResponse
from tables.jsonapi.errors import JsonApiError
from tables.jsonapi.query import (
    Fieldsets,
    Page,
    fieldsets_param,
    include_param,
    known_filters,
    page_param,
)
from tables.leagues import League
from tables.store import repo

SeasonPath = Path(description="Season year, e.g. 2026")
WeekPath = Path(description="Week number; postseason weeks continue the count (19-22)")
TeamPath = Path(description="Either team's abbreviation, e.g. phi")

GAME_INCLUDES = ("homeTeam", "awayTeam", "homeQuarterback", "awayQuarterback")
list_include = include_param(*GAME_INCLUDES)
list_fields = fieldsets_param({t: FIELDS[t] for t in (GAMES, TEAMS, PLAYERS)})


def season_type_filter(
    season_type: SeasonType | None = Query(
        None,
        alias="filter[seasonType]",
        description="Only regular season or only postseason games",
    ),
    _: None = Depends(known_filters("seasonType")),
) -> SeasonType | None:
    return season_type


def _included(session: Session, games: list[Game], include: set[str], url: Urls) -> list:
    team_ids = {g.home_team_id for g in games if "homeTeam" in include}
    team_ids |= {g.away_team_id for g in games if "awayTeam" in include}
    player_ids = {g.home_quarterback_id for g in games if "homeQuarterback" in include}
    player_ids |= {g.away_quarterback_id for g in games if "awayQuarterback" in include}
    player_ids.discard(None)
    teams = repo.get_teams(session, team_ids) if team_ids else []
    players = repo.get_players(session, player_ids) if player_ids else []
    return [team_resource(t, url) for t in teams] + [player_resource(p, url) for p in players]


def games_response(
    request: Request,
    session: Session,
    *,
    league: League,
    season: int | None = None,
    week: int | None = None,
    season_type: SeasonType | None = None,
    page: Page,
    include: set[str],
    fields: Fieldsets,
) -> JsonApiResponse:
    games, total = repo.list_games(
        session,
        league=league,
        season=season,
        week=week,
        season_type=season_type,
        offset=page.offset,
        limit=page.size,
    )
    url = Urls(request)
    document = GameListDocument(
        data=[game_resource(g, url) for g in games],
        included=_included(session, games, include, url) if include else None,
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
        season_type: SeasonType | None = Depends(season_type_filter),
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
            season_type=season_type,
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
        _: None = Depends(known_filters()),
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
        _: None = Depends(known_filters()),
        include: set[str] = Depends(include_param(*GAME_INCLUDES, "drives", "plays")),
        fields: Fieldsets = Depends(
            fieldsets_param({t: FIELDS[t] for t in (GAMES, TEAMS, PLAYERS, DRIVES, FOOTBALL_PLAYS)})
        ),
    ) -> JsonApiResponse:
        game = require_game(session, season, week, team)
        url = Urls(request)
        game_url = url.game(game)
        included: list[IncludedResource] = list(_included(session, [game], include, url))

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
        _: None = Depends(known_filters()),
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
        _: None = Depends(known_filters("period", "drive", "player")),
        period: int | None = Query(None, alias="filter[period]", ge=1),
        drive: str | None = Query(None, alias="filter[drive]", description="Drive id"),
        player: str | None = Query(
            None,
            alias="filter[player]",
            description="Plays the player was credited on as passer, rusher, receiver, kicker or "
            "returner; e.g. 00-0023459",
        ),
        include: set[str] = Depends(
            include_param("passer", "rusher", "receiver", "kicker", "returner")
        ),
        fields: Fieldsets = Depends(
            fieldsets_param({t: FIELDS[t] for t in (FOOTBALL_PLAYS, PLAYERS)})
        ),
    ) -> JsonApiResponse:
        game = require_game(session, season, week, team)
        url = Urls(request)
        plays = repo.get_plays(
            session,
            game.id,
            period=period,
            drive_id=drive,
            player_id=make_player_id(league, player) if player else None,
        )
        ids = {p.passer_id for p in plays if "passer" in include}
        ids |= {p.rusher_id for p in plays if "rusher" in include}
        ids |= {p.receiver_id for p in plays if "receiver" in include}
        ids |= {p.kicker_id for p in plays if "kicker" in include}
        ids |= {p.returner_id for p in plays if "returner" in include}
        ids.discard(None)
        document = FootballPlayListDocument(
            data=[football_play_resource(p, url.game(game), url) for p in plays],
            included=[player_resource(pl, url) for pl in repo.get_players(session, ids)]
            if include
            else None,
            links={"self": str(request.url)},
            meta={"total": len(plays)},
        )
        return render(document, fields)

    return api
