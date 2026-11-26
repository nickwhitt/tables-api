from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx2

from tables.config import Settings

SCHEDULES = "schedules/games.csv.gz"
TEAMS = "teams/teams_colors_logos.csv.gz"
PLAYERS = "players/players.csv.gz"


def pbp_asset(season: int) -> str:
    return f"pbp/play_by_play_{season}.csv.gz"


class NflverseClient:
    BASE_URL = "https://github.com/nflverse/nflverse-data/releases/download"

    def __init__(self, http: httpx2.AsyncClient) -> None:
        self._http = http

    @classmethod
    @asynccontextmanager
    async def open(
        cls, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> AsyncIterator["NflverseClient"]:
        async with httpx2.AsyncClient(
            timeout=settings.http_timeout_seconds,
            headers={"User-Agent": settings.user_agent},
            follow_redirects=True,
            transport=transport,
        ) as http:
            yield cls(http)

    async def download(
        self, asset: str, etag: str | None = None
    ) -> tuple[bytes, str | None] | None:
        """Returns None when `etag` is still current (HTTP 304)."""
        headers = {"If-None-Match": etag} if etag else {}
        response = await self._http.get(f"{self.BASE_URL}/{asset}", headers=headers)
        if response.status_code == 304:
            return None
        response.raise_for_status()
        return response.content, response.headers.get("ETag")
