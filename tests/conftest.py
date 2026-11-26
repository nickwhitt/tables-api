import gzip
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from tables.api.app import create_app
from tables.config import Settings
from tables.espn.mapping import parse_summary
from tables.leagues import League
from tables.store.db import create_db_engine
from tables.store.repo import save_football_game

FIXTURES = Path(__file__).parent / "fixtures"
GAME_ID = "401872658"  # 2026 week 1: ATL 13 @ PIT 20


@pytest.fixture(scope="session")
def _summary_payload() -> dict[str, Any]:
    with gzip.open(FIXTURES / f"nfl-summary-{GAME_ID}.json.gz", "rt", encoding="utf-8") as f:
        return json.load(f)


@pytest.fixture
def summary_payload(_summary_payload: dict[str, Any]) -> dict[str, Any]:
    """A fresh copy per test, so tests can modify it."""
    return json.loads(json.dumps(_summary_payload))


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(_env_file=None, data_dir=tmp_path / "data", request_delay_seconds=0)


@pytest.fixture
def client(settings: Settings, summary_payload: dict[str, Any]) -> Iterator[TestClient]:
    """API client over a database holding the fixture game."""
    engine = create_db_engine(settings.db_path)
    with sessionmaker(engine).begin() as session:
        save_football_game(session, parse_summary(League.NFL, summary_payload))
    engine.dispose()
    with TestClient(create_app(settings)) as test_client:
        yield test_client
