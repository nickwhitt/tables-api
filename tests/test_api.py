from fastapi.testclient import TestClient

from tables.jsonapi.document import MEDIA_TYPE

from .conftest import GAME_ID


def test_get_game(client: TestClient) -> None:
    response = client.get(f"/games/{GAME_ID}")
    assert response.status_code == 200
    assert response.headers["content-type"] == MEDIA_TYPE
    body = response.json()
    assert body["jsonapi"] == {"version": "1.1"}
    assert "included" not in body
    game = body["data"]
    assert (game["type"], game["id"]) == ("games", GAME_ID)
    assert game["attributes"]["homeScore"] == 20
    assert game["attributes"]["seasonType"] == "regular"
    rels = game["relationships"]
    assert rels["homeTeam"]["data"] == {"type": "teams", "id": "nfl-pit"}
    # To-many linkage is only sent when included; the related link always is.
    assert "data" not in rels["plays"]
    assert rels["plays"]["links"]["related"].endswith(f"/games/{GAME_ID}/plays")


def test_get_game_with_includes(client: TestClient) -> None:
    body = client.get(
        f"/games/{GAME_ID}", params={"include": "homeTeam,awayTeam,drives,plays"}
    ).json()
    by_type: dict[str, int] = {}
    for resource in body["included"]:
        by_type[resource["type"]] = by_type.get(resource["type"], 0) + 1
    assert by_type == {"teams": 2, "drives": 26, "footballPlays": 175}
    assert len(body["data"]["relationships"]["drives"]["data"]) == 26


def test_sparse_fieldsets(client: TestClient) -> None:
    body = client.get(
        f"/games/{GAME_ID}",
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
    plays = client.get(f"/games/{GAME_ID}/plays").json()["data"]
    assert all("data" in p["relationships"]["possessionTeam"] for p in plays)


def test_list_plays_filtered(client: TestClient) -> None:
    body = client.get(f"/games/{GAME_ID}/plays", params={"filter[period]": 4}).json()
    plays = body["data"]
    assert plays and all(p["attributes"]["period"] == 4 for p in plays)
    sequences = [p["attributes"]["sequence"] for p in plays]
    assert sequences == sorted(sequences)
    assert body["meta"]["total"] == len(plays)


def test_drive_plays_link(client: TestClient) -> None:
    drive = client.get(f"/games/{GAME_ID}/drives").json()["data"][0]
    related = drive["relationships"]["plays"]["links"]["related"]
    plays = client.get(related).json()["data"]
    assert plays and all(p["relationships"]["drive"]["data"]["id"] == drive["id"] for p in plays)


def test_list_games_filters_and_pagination(client: TestClient) -> None:
    body = client.get(
        "/games", params={"filter[season]": 2026, "filter[week]": 1, "include": "homeTeam"}
    ).json()
    assert [g["id"] for g in body["data"]] == [GAME_ID]
    assert body["meta"]["total"] == 1
    assert [t["id"] for t in body["included"]] == ["nfl-pit"]
    assert "next" not in body["links"] and "first" in body["links"]

    assert client.get("/games", params={"filter[week]": 2}).json()["data"] == []
    assert client.get("/games", params={"filter[team]": "nfl-atl"}).json()["meta"]["total"] == 1


def test_teams(client: TestClient) -> None:
    teams = client.get("/teams").json()["data"]
    assert [t["attributes"]["abbreviation"] for t in teams] == ["ATL", "PIT"]
    team = client.get("/teams/nfl-pit").json()["data"]
    assert team["attributes"]["displayName"] == "Pittsburgh Steelers"


def _error(response, status: int) -> dict:  # type: ignore[no-untyped-def]
    assert response.status_code == status
    assert response.headers["content-type"] == MEDIA_TYPE
    errors = response.json()["errors"]
    assert errors[0]["status"] == str(status)
    return errors[0]


def test_errors(client: TestClient) -> None:
    error = _error(client.get("/games/123"), 404)
    assert "tables ingest 123" in error["detail"]

    error = _error(client.get(f"/games/{GAME_ID}", params={"include": "referees"}), 400)
    assert error["source"] == {"parameter": "include"}

    error = _error(client.get(f"/games/{GAME_ID}", params={"fields[games]": "nope"}), 400)
    assert error["source"] == {"parameter": "fields[games]"}

    error = _error(client.get("/games", params={"filter[week]": "abc"}), 400)
    assert error["source"] == {"parameter": "filter[week]"}

    _error(client.get("/nope"), 404)


def test_openapi_schema(client: TestClient) -> None:
    spec = client.get("/openapi.json").json()
    assert "/games/{game_id}" in spec["paths"]
    params = {p["name"] for p in spec["paths"]["/games/{game_id}"]["get"]["parameters"]}
    assert {"include", "fields[games]", "fields[footballPlays]"} <= params
    schemas = spec["components"]["schemas"]
    play_attrs = schemas["FootballPlayAttributes"]["properties"]
    assert {"down", "distance", "yardsToEndzone", "clockSeconds"} <= set(play_attrs)
