import asyncio
from typing import Annotated

import typer
from sqlalchemy.orm import sessionmaker

from tables.config import get_settings
from tables.domain.common import SeasonType
from tables.espn.client import EspnNotFoundError
from tables.espn.mapping import GameNotFinalError
from tables.ingest import IngestResult, WeekResult, open_ingestor, rebuild_from_cache
from tables.leagues import League
from tables.store.cache import RawCache
from tables.store.db import create_db_engine, reset_db

app = typer.Typer(help="Ingest ESPN game data and serve it as JSON:API.", no_args_is_help=True)

LeagueOption = Annotated[League, typer.Option(help="League the games belong to.")]


def _describe(result: IngestResult) -> str:
    fg = result.football_game
    teams = {t.id: t.abbreviation for t in fg.teams}
    g = fg.game
    score = f"{teams[g.away_team_id]} {g.away_score} @ {teams[g.home_team_id]} {g.home_score}"
    source = "fetched" if result.fetched else "cached"
    return f"{g.id}  {score:<22} {g.status_detail:<10} {len(fg.plays):>3} plays  ({source})"


@app.command()
def ingest(
    game_ids: Annotated[list[str], typer.Argument(help="ESPN game ids, e.g. 401872658")],
    league: LeagueOption = League.NFL,
    force: Annotated[bool, typer.Option(help="Refetch even if cached.")] = False,
) -> None:
    """Fetch, cache and load one or more games."""

    async def run() -> int:
        failures = 0
        async with open_ingestor(get_settings()) as ingestor:
            for game_id in game_ids:
                try:
                    typer.echo(_describe(await ingestor.ingest_game(league, game_id, force=force)))
                except EspnNotFoundError:
                    typer.echo(f"{game_id}  not found on ESPN", err=True)
                    failures += 1
                except GameNotFinalError:
                    typer.echo(f"{game_id}  not final yet, skipped", err=True)
                    failures += 1
        return failures

    raise typer.Exit(code=1 if asyncio.run(run()) else 0)


@app.command("ingest-week")
def ingest_week(
    season: Annotated[int, typer.Option(help="Season year, e.g. 2026")],
    week: Annotated[int, typer.Option(help="Week number")],
    season_type: Annotated[SeasonType, typer.Option()] = SeasonType.REGULAR,
    league: LeagueOption = League.NFL,
) -> None:
    """Load every finished game in one week, found via ESPN's scoreboard."""

    async def run() -> WeekResult:
        async with open_ingestor(get_settings()) as ingestor:
            return await ingestor.ingest_week(
                league, season=season, week=week, season_type=season_type
            )

    result = asyncio.run(run())
    for game in result.ingested:
        typer.echo(_describe(game))
    for game_id in result.not_final:
        typer.echo(f"{game_id}  not final yet, skipped", err=True)
    typer.echo(f"{len(result.ingested)} games, {len(result.not_final)} skipped")


@app.command()
def rebuild(league: LeagueOption = League.NFL) -> None:
    """Drop the database and reload it from the raw cache (no network)."""
    settings = get_settings()
    engine = create_db_engine(settings.db_path)
    try:
        reset_db(engine)
        count = rebuild_from_cache(RawCache(settings.raw_dir), sessionmaker(engine), league)
    finally:
        engine.dispose()
    typer.echo(f"Rebuilt {count} {league} games from {settings.raw_dir}")


@app.command()
def serve(
    host: str = "127.0.0.1",
    port: int = 8000,
    reload: Annotated[bool, typer.Option(help="Restart on code changes.")] = False,
) -> None:
    """Run the API. Swagger UI is at /docs."""
    import uvicorn

    uvicorn.run("tables.api.app:create_app", factory=True, host=host, port=port, reload=reload)
