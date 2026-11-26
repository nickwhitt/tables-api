from fastapi.testclient import TestClient

from tables.jsonapi.document import MEDIA_TYPE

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


def test_drive_plays_link(client: TestClient) -> None:
    drive = client.get(f"{GAME_URL}/drives").json()["data"][0]
    related = drive["relationships"]["plays"]["links"]["related"]
    plays = client.get(related).json()["data"]
    assert plays and all(p["relationships"]["drive"]["data"]["id"] == drive["id"] for p in plays)


def test_game_lists_narrow_by_path(client: TestClient) -> None:
    for url in ("/nfl/games", "/nfl/games/2026", "/nfl/games/2026/1"):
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


def test_team_games(client: TestClient) -> None:
    team = client.get("/nfl/teams/atl").json()["data"]
    games = client.get(team["relationships"]["games"]["links"]["related"]).json()["data"]
    assert [g["id"] for g in games] == [GAME_ID]
    assert [g["id"] for g in client.get("/nfl/teams/atl/games/2026").json()["data"]] == [GAME_ID]
    assert client.get("/nfl/teams/atl/games/2025").json()["data"] == []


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
    _error(client.get("/nfl/teams/xyz/games"), 404)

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
        "/nfl/teams/{team}/games",
        "/nfl/teams/{team}/games/{season}",
        "/nfl/games",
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
