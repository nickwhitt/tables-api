import asyncio
from typing import Annotated

import typer
from sqlalchemy.orm import sessionmaker

from tables.config import get_settings
from tables.domain.common import SeasonType
from tables.domain.football import FootballGame
from tables.ingest import IngestReport, open_ingestor, rebuild_from_cache
from tables.store.cache import RawCache
from tables.store.db import create_db_engine, reset_db

app = typer.Typer(
    help="Load NFL play-by-play from nflverse and serve it as JSON:API.", no_args_is_help=True
)


def _describe(fg: FootballGame) -> str:
    teams = {t.id: t.abbreviation for t in fg.teams}
    g = fg.game
    score = f"{teams[g.away_team_id]} {g.away_score} @ {teams[g.home_team_id]} {g.home_score}"
    status = "Final/OT" if g.overtime else "Final"
    return f"{g.id:<18} {score:<18} {status:<9} {len(fg.plays):>3} plays"


def _print(report: IngestReport) -> None:
    for asset in report.downloaded:
        typer.echo(f"downloaded  {asset}")
    for asset in report.unchanged:
        typer.echo(f"unchanged   {asset}")
    for fg in report.ingested:
        typer.echo(_describe(fg))
    for game_id in report.not_final:
        typer.echo(f"{game_id:<18} not final yet, skipped", err=True)
    for game_id in report.unavailable:
        typer.echo(f"{game_id:<18} final, but plays not published yet, skipped", err=True)
    for game_id in report.unknown:
        typer.echo(f"{game_id:<18} not on the schedule", err=True)
    skipped = len(report.not_final) + len(report.unavailable) + len(report.unknown)
    typer.echo(f"{len(report.ingested)} games, {skipped} skipped")


@app.command()
def ingest(
    game_ids: Annotated[list[str], typer.Argument(help="nflverse game ids, e.g. 2026_01_ATL_PIT")],
) -> None:
    """Load one or more finished games."""

    async def run() -> IngestReport:
        async with open_ingestor(get_settings()) as ingestor:
            return await ingestor.ingest_games(game_ids)

    report = asyncio.run(run())
    _print(report)
    raise typer.Exit(code=1 if report.unknown else 0)


@app.command("ingest-week")
def ingest_week(
    season: Annotated[int, typer.Option(help="Season year, e.g. 2026")],
    week: Annotated[int, typer.Option(help="Week number")],
    season_type: Annotated[SeasonType, typer.Option()] = SeasonType.REGULAR,
) -> None:
    """Load every finished game in one week."""

    async def run() -> IngestReport:
        async with open_ingestor(get_settings()) as ingestor:
            return await ingestor.ingest_week(season=season, week=week, season_type=season_type)

    _print(asyncio.run(run()))


@app.command()
def rebuild() -> None:
    """Drop the database and reload previously ingested games from the cache (no network)."""
    settings = get_settings()
    engine = create_db_engine(settings.db_path)
    try:
        reset_db(engine)
        count = rebuild_from_cache(RawCache(settings.raw_dir), sessionmaker(engine))
    finally:
        engine.dispose()
    typer.echo(f"Rebuilt {count} games from {settings.raw_dir}")


@app.command()
def serve(
    host: str = "127.0.0.1",
    port: int = 8000,
    reload: Annotated[bool, typer.Option(help="Restart on code changes.")] = False,
) -> None:
    """Run the API. Swagger UI is at /docs."""
    import uvicorn

    uvicorn.run("tables.api.app:create_app", factory=True, host=host, port=port, reload=reload)
