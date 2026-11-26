from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from sqlalchemy.orm import sessionmaker

from tables.api.routes import games, players, teams
from tables.config import Settings, get_settings
from tables.jsonapi.document import JsonApiResponse
from tables.jsonapi.errors import install_error_handlers
from tables.leagues import League
from tables.store.db import create_db_engine

DESCRIPTION = """
Football play-by-play, served as [JSON:API 1.1](https://jsonapi.org/format/1.1/).

Read-only.
"""


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        engine = create_db_engine(settings.db_path)
        app.state.sessions = sessionmaker(engine, expire_on_commit=False)
        yield
        engine.dispose()

    app = FastAPI(
        title="tables",
        version="0.1.0",
        description=DESCRIPTION,
        lifespan=lifespan,
        default_response_class=JsonApiResponse,
    )
    install_error_handlers(app)
    for league in League:
        app.include_router(teams.router(league))
        app.include_router(games.router(league))
        app.include_router(players.router(league))
    return app
