# tables

Hobby backend that ingests football play-by-play from ESPN's undocumented JSON API,
caches it locally, and serves it read-only as JSON:API 1.1. It has no frontend; a
Nuxt site will consume it. Scope is NFL, with NCAAF and MLB planned.

The product is "Tuesday Tables": a weekly recap of the plays from the week that just
finished, loaded each Tuesday after Monday Night Football. The site never deals with
live or unfinished games. Only completed games are ingested, cached or served.

## Commands

```sh
uv sync                                           # install deps (Python 3.13, pinned)
uv run pytest                                     # tests (offline)
uv run ruff check . && uv run ruff format .       # lint + format
uv run tables ingest <game_id>...                 # fetch + load games
uv run tables ingest-week --season 2026 --week 1
uv run tables rebuild                             # rebuild SQLite from raw cache
uv run tables serve --reload                      # API on :8000, Swagger at /docs
```

## Conventions

- Comments are short and only explain code that would otherwise be hard to follow.
  Design decisions and their reasons go in this file, never in code comments.
- Explain an API attribute's meaning with `Field(description=...)` on the domain
  `*Attributes` models, not with a comment, so it shows up in OpenAPI, Swagger and the
  generated Nuxt types.
- The same rule applies to config files (`.gitignore`, `pyproject.toml`): no comments
  that explain reasons.
- Ruff ignores `B008` because FastAPI's `Depends()`/`Query()` argument defaults are
  idiomatic.
- The user does all git commits. Don't commit.
- Use `uv` for everything (`uv add`, `uv run`). There is no pip, pipenv or Poetry.
- If you run `python -I` or `-E`, also pass `-B`. Otherwise Python writes `__pycache__`,
  because those flags ignore the user's `PYTHONDONTWRITEBYTECODE`.

## Architecture

```
ESPN JSON -> espn/models.py -> espn/mapping.py -> domain/ -> store/ (SQLite) -> api/ (JSON:API)
                 |
          data/raw/{league}/{kind}/{id}.json.gz
```

### Data source
- ESPN endpoints (site.api.espn.com/apis/site/v2/sports/{sport}/{league}/...):
  - `summary?event={id}`: one call returns a whole game, with play-by-play under
    `drives.previous[].plays[]`.
  - `scoreboard?dates={season}&week={n}&seasontype={n}`: finds the game ids in a week.
- `sports.core.api.espn.com/.../plays` has richer per-play participants, but it
  isn't used yet.
- We write our own models instead of depending on community specs such as
  `aaronweldy/espn-openapi`, because those go stale. Use them only as a reference.

### Layers
- **`espn/models.py`**: upstream models with `extra="ignore"`, covering only the fields
  we use. New ESPN fields can't break parsing. A `ValidationError` there is the
  early warning that ESPN changed something we rely on.
- **`espn/mapping.py`**: the only module that knows both ESPN's shapes and ours. ESPN
  quirks are cleaned up here: down 0 or -1 becomes None, and `yardsToEndzone` 0 becomes None.
- **`domain/`**: our vocabulary, with nothing ESPN-specific in it. Each entity is split into
  `XAttributes` (public fields, reused as the JSON:API `attributes`) and `X` (adds
  the id and foreign keys, which become `id`/`relationships`). Python fields are
  snake_case. Output is camelCase, which JSON:API 1.1 recommends and Nuxt expects.
- **`store/`**: SQLite through plain SQLAlchemy 2.0, with sync sessions. Column names match
  domain field names, so conversion is `Model.model_validate(row)` and
  `Row(**model.model_dump(by_alias=False))`.
- **`jsonapi/`**: generic JSON:API document, error and query-parameter machinery that
  knows nothing about games. **`api/`**: the concrete resource types and routes.

### Caching and ingestion
- The raw ESPN responses on disk are the source of truth. SQLite is disposable and
  rebuilt with `tables rebuild`, so there are no migrations (no Alembic). After a model
  or schema change, run `rebuild`; nothing needs refetching.
- ESPN clients get raw dicts, not models. The raw payload is what gets cached.
- Only final games are ingested. `parse_summary` raises `GameNotFinalError` for an
  unfinished game, so it is never cached or saved, and `ingest-week` reports it as
  skipped. A final game never changes, so each one is fetched once and the cache never
  expires (`--force` refetches). Bulk ingests pause `request_delay_seconds` between fetches.
- The API never calls ESPN; it only reads SQLite. Ingestion is a CLI job.
- SQLite runs in WAL mode so the CLI can ingest while the API serves reads.
- The cache writes to a temp file and renames it, so a reader never sees a partial file.

### IDs
- Games, drives and plays use ESPN ids, which are globally unique.
- Teams are namespaced by league (`nfl-23`), because ESPN reuses team numbers across leagues.

### JSON:API
- Resource types: `games`, `teams`, `drives`, `footballPlays`. Plays get a type per
  sport, because football and baseball plays share almost no fields. `games` and
  `teams` are shared across sports.
- `include`, sparse fieldsets (`fields[type]`), filters (`filter[...]`) and paging
  (`page[number]`, `page[size]`) are declared under their literal bracketed names,
  so they show up in OpenAPI/Swagger. `fieldsets_param` builds its signature
  dynamically for this.
- To-many relationships (`drives`, `plays`) only include linkage `data` when the
  related resources are in `included`. They always have a `related` link.
- `JsonApiModel` leaves out None members, because JSON:API treats absent and null
  differently. Relationship `data` is the exception: an explicit None is sent as
  `null`, meaning "no related resource".
- Endpoints return a pre-rendered `JsonApiResponse` so sparse fieldsets can prune the
  output. Their `response_model` exists only to document the full shape in OpenAPI.
- Every error, including FastAPI's own 404s and validation errors, is a JSON:API
  error document. Invalid query params return 400, not FastAPI's default 422, as
  the spec requires.
- Not built yet: `Accept`/`Content-Type` media-type negotiation (406/415).

### Domain notes
- Games have no state attribute, since every stored game is final. Postponed or
  canceled games are never `completed` on ESPN, so they're skipped like unfinished ones.
- `yardLine` is ESPN's 0-100 field position. From the data seen so far, it is measured from the
  home team's goal line. `yardsToEndzone` is the unambiguous one.
- `possessionTeam` is ESPN's `start.team`. On kickoffs that's the kicking team.

### Library choices
- **httpx2** (Pydantic's maintained continuation of httpx) is used instead of Requests,
  because it supports async. Starlette's TestClient has moved to it too. Tests mock
  ESPN with `httpx2.MockTransport` passed into `EspnClient.open`. respx doesn't
  support httpx2.
- **Plain SQLAlchemy** is used instead of SQLModel. Table rows, domain models and API resources are
  deliberately separate, so SQLModel's "one class for everything" offers little and
  adds a lagging wrapper.
- **Typer** for the CLI. Its command docstrings are the `--help` text.

### Licensing
- The code is MIT. ESPN's API responses are ESPN's content and aren't covered (see the
  README). Game facts themselves (scores, downs, play results) belong to no one.
  The concerns are ESPN's Terms of Use and redistributing their raw responses.
- `tests/fixtures/nfl-summary-401872658.json.gz` is ESPN's own content. Before making the
  repo public, replace it with a trimmed, hand-edited fixture, or have tests download it.

## Adding a league

1. Add it to `League` in `leagues.py`, and its ESPN URL segment to `LEAGUE_PATHS` in
   `espn/codes.py`. NCAAF is `football/college-football`, MLB is `baseball/mlb`.
2. NCAAF should reuse the football models and mapping as is.
3. MLB needs its own play model and resource type (for example `baseballPlays`) and its own mapping.
