from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from typing import Any

import httpx2

from tables.config import Settings
from tables.domain.common import SeasonType
from tables.espn.codes import LEAGUE_PATHS, SEASON_TYPE_CODES
from tables.leagues import League


class EspnNotFoundError(Exception):
    pass


class EspnClient:
    BASE_URL = "https://site.api.espn.com/apis/site/v2/sports"

    def __init__(self, http: httpx2.AsyncClient) -> None:
        self._http = http

    @classmethod
    @asynccontextmanager
    async def open(
        cls, settings: Settings, transport: httpx2.AsyncBaseTransport | None = None
    ) -> AsyncIterator["EspnClient"]:
        async with httpx2.AsyncClient(
            timeout=settings.espn_timeout_seconds,
            headers={"User-Agent": settings.user_agent},
            follow_redirects=True,
            transport=transport,
        ) as http:
            yield cls(http)

    async def summary(self, league: League, event_id: str) -> dict[str, Any]:
        return await self._get(f"{LEAGUE_PATHS[league]}/summary", {"event": event_id})

    async def scoreboard(
        self, league: League, *, season: int, week: int, season_type: SeasonType
    ) -> dict[str, Any]:
        params = {"dates": season, "week": week, "seasontype": SEASON_TYPE_CODES[season_type]}
        return await self._get(f"{LEAGUE_PATHS[league]}/scoreboard", params)

    async def _get(self, path: str, params: dict[str, Any]) -> dict[str, Any]:
        response = await self._http.get(f"{self.BASE_URL}/{path}", params=params)
        if response.status_code == 404:
            raise EspnNotFoundError(f"ESPN has no data at {response.url}")
        response.raise_for_status()
        return response.json()
