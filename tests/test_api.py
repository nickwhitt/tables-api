from collections.abc import Iterator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

from tables.api.app import create_app
from tables.config import Settings
from tables.domain.football import FootballGame
from tables.jsonapi.document import MEDIA_TYPE
from tables.nflverse.mapping import build_game
from tables.nflverse.models import PlayerRow, PlayRow, ScheduleRow, TeamRow
from tables.store.db import create_db_engine
from tables.store.repo import save_football_game

from .conftest import GAME_ID

GAME_URL = "/nfl/games/2026/1/pit"  # ATL @ PIT


def test_get_game(client: TestClient) -> None:
    response = client.get(GAME_URL)
    assert response.status_code == 200
    assert response.headers["content-type"] == MEDIA_TYPE
    body = response.json()
    assert body["jsonapi"] == {"version": "1.1"}
    assert "included" not in body
    game = body["data"]
    assert (game["type"], game["id"]) == ("games", GAME_ID)
    assert game["links"]["self"].endswith(GAME_URL)
    assert game["attributes"]["homeScore"] == 20
    rels = game["relationships"]
    assert rels["homeTeam"]["data"] == {"type": "teams", "id": "nfl-pit"}
    assert rels["homeTeam"]["links"]["related"].endswith("/nfl/teams/pit")
    assert "data" not in rels["plays"]
    assert rels["plays"]["links"]["related"].endswith(f"{GAME_URL}/plays")


def test_away_team_and_any_case_find_the_same_game(client: TestClient) -> None:
    for url in ("/nfl/games/2026/1/atl", "/nfl/games/2026/1/PIT"):
        game = client.get(url).json()["data"]
        assert game["id"] == GAME_ID
        assert game["links"]["self"].endswith(GAME_URL)


def test_get_game_with_includes(client: TestClient) -> None:
    body = client.get(GAME_URL, params={"include": "homeTeam,awayTeam,drives,plays"}).json()
    by_type: dict[str, int] = {}
    for resource in body["included"]:
        by_type[resource["type"]] = by_type.get(resource["type"], 0) + 1
    assert by_type == {"teams": 2, "drives": 26, "footballPlays": 175}
    assert len(body["data"]["relationships"]["drives"]["data"]) == 26


def test_sparse_fieldsets(client: TestClient) -> None:
    body = client.get(
        GAME_URL,
        params={
            "include": "plays",
            "fields[games]": "homeScore,awayScore,plays",
            "fields[footballPlays]": "text",
        },
    ).json()
    assert body["data"]["attributes"] == {"homeScore": 20, "awayScore": 13}
    assert set(body["data"]["relationships"]) == {"plays"}
    play = body["included"][0]
    assert set(play["attributes"]) == {"text"}
    assert "relationships" not in play


def test_null_to_one_relationship_is_explicit(client: TestClient) -> None:
    plays = client.get(f"{GAME_URL}/plays").json()["data"]
    assert all("data" in p["relationships"]["possessionTeam"] for p in plays)


def test_new_attributes_and_penalty_team(client: TestClient) -> None:
    game = client.get(GAME_URL).json()["data"]["attributes"]
    assert (game["stadium"], game["windSpeed"], game["overUnder"]) == ("Acrisure Stadium", 4, 40.5)
    plays = {p["id"]: p for p in client.get(f"{GAME_URL}/plays").json()["data"]}
    penalty = plays[f"{GAME_ID}-622"]
    assert penalty["attributes"]["penaltyType"] == "Offensive Holding"
    assert penalty["relationships"]["penaltyTeam"]["data"] == {"type": "teams", "id": "nfl-atl"}
    assert plays[f"{GAME_ID}-68"]["relationships"]["penaltyTeam"]["data"] is None
    team = client.get("/nfl/teams/pit").json()["data"]["attributes"]
    assert team["secondaryColor"] == "ffb612"


def test_list_plays_filtered(client: TestClient) -> None:
    body = client.get(f"{GAME_URL}/plays", params={"filter[period]": 4}).json()
    plays = body["data"]
    assert plays and all(p["attributes"]["period"] == 4 for p in plays)
    sequences = [p["attributes"]["sequence"] for p in plays]
    assert sequences == sorted(sequences)
    assert body["meta"]["total"] == len(plays)
    assert plays[0]["relationships"]["game"]["links"]["related"].endswith(GAME_URL)


def test_play_players(client: TestClient) -> None:
    plays = client.get(f"{GAME_URL}/plays", params={"include": "passer,receiver"}).json()
    by_id = {p["id"]: p for p in plays["data"]}
    included = {p["id"]: p for p in plays["included"]}
    rels = next(
        p["relationships"]
        for p in by_id.values()
        if p["relationships"]["receiver"]["data"] and p["relationships"]["passer"]["data"]
    )
    passer = included[rels["passer"]["data"]["id"]]
    assert passer["type"] == "players"
    assert passer["links"]["self"].endswith("/nfl/players/" + passer["id"].removeprefix("nfl-"))
    assert passer["attributes"]["position"] == "QB"
    assert "nfl-00-0037746" not in included  # only ever a rusher
    assert all("data" in p["relationships"]["rusher"] for p in by_id.values())


def test_player(client: TestClient) -> None:
    for gsis in ("00-0023459", "00-0023459".upper()):
        player = client.get(f"/nfl/players/{gsis}").json()["data"]
        assert (player["type"], player["id"]) == ("players", "nfl-00-0023459")
        assert player["attributes"]["displayName"] == "Aaron Rodgers"
        assert player["attributes"]["height"] == 74
        assert player["attributes"]["jerseyNumber"] == 8
        assert player["links"]["self"].endswith("/nfl/players/00-0023459")
    fallback = client.get("/nfl/players/00-0038558").json()["data"]["attributes"]
    assert fallback["displayName"] == "D.Washington" and fallback["position"] is None
    _error(client.get("/nfl/players/00-0033873"), 404)


def test_plays_filtered_by_player(client: TestClient) -> None:
    plays = client.get(f"{GAME_URL}/plays", params={"filter[player]": "00-0037746"}).json()["data"]
    assert len(plays) == 9 + sum(1 for p in plays if p["relationships"]["returner"]["data"])
    assert all(
        "nfl-00-0037746"
        in {(p["relationships"][r]["data"] or {}).get("id") for r in ("rusher", "returner")}
        for p in plays
    )
    both = client.get(f"{GAME_URL}/plays", params={"filter[player]": "00-0037228"}).json()["data"]
    roles = {
        r
        for p in both
        for r in ("passer", "rusher", "receiver")
        if (p["relationships"][r]["data"] or {}).get("id") == "nfl-00-0037228"
    }
    assert roles == {"rusher", "receiver"}
    assert client.get(f"{GAME_URL}/plays", params={"filter[player]": "nope"}).json()["data"] == []


def test_kicker_and_returner(client: TestClient) -> None:
    plays = client.get(f"{GAME_URL}/plays", params={"include": "kicker,returner"}).json()
    included = {p["id"]: p["attributes"] for p in plays["included"]}
    by_type: dict[str, list[dict]] = {}
    for p in plays["data"]:
        by_type.setdefault(p["attributes"]["playType"], []).append(p["relationships"])
    for play_type in ("kick_off", "field_goal", "xp_kick", "punt"):
        assert all(r["kicker"]["data"] for r in by_type[play_type]), play_type
    returns = [r for rels in by_type.values() for r in rels if r["returner"]["data"]]
    assert returns
    assert all(r["returner"]["data"]["id"] in included for r in returns)
    assert all(r["kicker"]["data"] is None for r in by_type["pass"])
    kicker = by_type["kick_off"][0]["kicker"]["data"]["id"]
    assert included[kicker]["position"] in {"K", "P"}


def test_drive_plays_link(client: TestClient) -> None:
    drive = client.get(f"{GAME_URL}/drives").json()["data"][0]
    related = drive["relationships"]["plays"]["links"]["related"]
    plays = client.get(related).json()["data"]
    assert plays and all(p["relationships"]["drive"]["data"]["id"] == drive["id"] for p in plays)


def test_game_quarterbacks(client: TestClient) -> None:
    game = client.get(GAME_URL, params={"include": "homeQuarterback,awayQuarterback"}).json()
    attributes = game["data"]["attributes"]
    assert "homeQuarterback" not in attributes and "awayQuarterback" not in attributes
    rels = game["data"]["relationships"]
    assert rels["homeQuarterback"]["data"] == {"type": "players", "id": "nfl-00-0023459"}
    assert rels["awayQuarterback"]["links"]["related"].endswith("/nfl/players/00-0033662")
    names = {p["id"]: p["attributes"]["displayName"] for p in game["included"]}
    assert names == {"nfl-00-0023459": "Aaron Rodgers", "nfl-00-0033662": "Cooper Rush"}

    body = client.get("/nfl/games/2026/1", params={"include": "awayQuarterback"}).json()
    assert [p["id"] for p in body["included"]] == ["nfl-00-0033662"]


def test_game_lists_narrow_by_path(client: TestClient) -> None:
    for url in ("/nfl/games/2026", "/nfl/games/2026/1"):
        body = client.get(url).json()
        assert [g["id"] for g in body["data"]] == [GAME_ID], url
        assert body["meta"]["total"] == 1
    assert client.get("/nfl/games/2026/2").json()["data"] == []
    assert client.get("/nfl/games/2025").json()["data"] == []


def test_game_list_include_and_pagination(client: TestClient) -> None:
    body = client.get("/nfl/games/2026/1", params={"include": "homeTeam"}).json()
    assert [t["id"] for t in body["included"]] == ["nfl-pit"]
    assert "next" not in body["links"] and "first" in body["links"]


def test_teams(client: TestClient) -> None:
    teams = client.get("/nfl/teams").json()["data"]
    assert [t["attributes"]["abbreviation"] for t in teams] == ["ATL", "PIT"]
    team = client.get("/nfl/teams/PIT").json()["data"]
    assert team["attributes"]["displayName"] == "Pittsburgh Steelers"
    assert team["links"]["self"].endswith("/nfl/teams/pit")


def test_latest_redirects_to_newest_week(client: TestClient) -> None:
    response = client.get(
        "/nfl/games/latest", params={"include": "homeTeam"}, follow_redirects=False
    )
    assert response.status_code == 307
    assert response.headers["location"].endswith("/nfl/games/2026/1?include=homeTeam")
    assert response.headers["cache-control"] == "no-cache"
    body = client.get("/nfl/games/latest").json()
    assert [g["id"] for g in body["data"]] == [GAME_ID]


@pytest.fixture
def two_type_client(
    settings: Settings,
    football_game: FootballGame,
    schedule: dict[str, ScheduleRow],
    teams: dict[str, TeamRow],
    plays: list[PlayRow],
    players: dict[str, PlayerRow],
) -> Iterator[TestClient]:
    """The fixture regular season game plus a copy played as a postseason game."""
    row = schedule[GAME_ID].model_copy(
        update={"game_id": "2026_19_ATL_PIT", "game_type": "WC", "week": 19}
    )
    copied = [p.model_copy(update={"game_id": row.game_id}) for p in plays]
    engine = create_db_engine(settings.db_path)
    with sessionmaker(engine).begin() as session:
        save_football_game(session, football_game)
        save_football_game(session, build_game(row, teams, copied, players))
    engine.dispose()
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def test_filter_by_season_type(two_type_client: TestClient) -> None:
    def ids(**params: str) -> list[str]:
        body = two_type_client.get("/nfl/games/2026", params=params).json()
        return [g["id"] for g in body["data"]]

    assert ids() == [GAME_ID, "2026_19_ATL_PIT"]
    assert ids(**{"filter[seasonType]": "regular"}) == [GAME_ID]
    assert ids(**{"filter[seasonType]": "postseason"}) == ["2026_19_ATL_PIT"]
    body = two_type_client.get("/nfl/games/2026", params={"filter[seasonType]": "postseason"})
    assert body.json()["meta"]["total"] == 1
    error = _error(two_type_client.get("/nfl/games/2026?filter[seasonType]=bogus"), 400)
    assert error["source"]["parameter"] == "filter[seasonType]"


def test_unknown_filters_are_rejected(client: TestClient) -> None:
    for url in (
        "/nfl/games/2026?filter[bogus]=1",
        "/nfl/games/2026/1?filter[seasonType]=regular",
        f"{GAME_URL}?filter[period]=1",
        f"{GAME_URL}/drives?filter[bogus]=1",
        f"{GAME_URL}/plays?filter[bogus]=1",
        "/nfl/teams?filter[bogus]=1",
        "/nfl/teams/pit?filter[bogus]=1",
        "/nfl/players/00-0023459?filter[bogus]=1",
    ):
        error = _error(client.get(url), 400)
        assert error["title"] == "Unsupported filter", url
    assert (
        "period, drive, player"
        in _error(client.get(f"{GAME_URL}/plays?filter[x]=1"), 400)["detail"]
    )
    assert client.get(f"{GAME_URL}/plays?filter[period]=1").status_code == 200


def _error(response, status: int) -> dict:  # type: ignore[no-untyped-def]
    assert response.status_code == status
    assert response.headers["content-type"] == MEDIA_TYPE
    errors = response.json()["errors"]
    assert errors[0]["status"] == str(status)
    return errors[0]


def test_errors(client: TestClient) -> None:
    error = _error(client.get("/nfl/games/2026/2/pit"), 404)
    assert error["detail"] == "No nfl game for 'pit' in 2026 week 2."

    _error(client.get("/nfl/teams/xyz"), 404)

    error = _error(client.get("/nfl/games/abc"), 400)
    assert error["source"] == {"parameter": "season"}

    error = _error(client.get(GAME_URL, params={"include": "referees"}), 400)
    assert error["source"] == {"parameter": "include"}

    error = _error(client.get(GAME_URL, params={"fields[games]": "nope"}), 400)
    assert error["source"] == {"parameter": "fields[games]"}

    _error(client.get(f"/games/{GAME_ID}"), 404)
    _error(client.get("/mlb/games"), 404)


def test_openapi_schema(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    expected = {
        "/nfl/teams",
        "/nfl/teams/{team}",
        "/nfl/players/{player}",
        "/nfl/games/latest",
        "/nfl/games/{season}",
        "/nfl/games/{season}/{week}",
        "/nfl/games/{season}/{week}/{team}",
        "/nfl/games/{season}/{week}/{team}/drives",
        "/nfl/games/{season}/{week}/{team}/plays",
    }
    assert set(spec["paths"]) == expected
    params = {
        p["name"] for p in spec["paths"]["/nfl/games/{season}/{week}/{team}"]["get"]["parameters"]
    }
    assert {"season", "week", "team", "include", "fields[games]", "fields[footballPlays]"} <= params
    week_params = {
        p["name"] for p in spec["paths"]["/nfl/games/{season}/{week}"]["get"]["parameters"]
    }
    assert not any(p.startswith("filter[") for p in week_params)
