# tables

Hobby backend that ingests NFL play-by-play from nflverse, caches it locally, and
serves it read-only as JSON:API 1.1. It has no frontend; a Nuxt site will consume it.
Scope is NFL, with NCAAF and MLB planned. The site stays private.

The product is "Tuesday Tables": a weekly recap of the plays from the week that just
finished, loaded each Tuesday after Monday Night Football. The site never deals with
live or unfinished games. Only completed games are ingested, cached or served.

## Commands

```sh
uv sync                                           # install deps (Python 3.13, pinned)
uv run pytest                                     # tests (offline)
uv run ruff check . && uv run ruff format .       # lint + format
uv run tables ingest <game_id>...                 # load games, e.g. 2026_01_ATL_PIT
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
- The same rule applies to config files (`.gitignore`, `pyproject.toml`) and the README:
  no comments or text that explain reasons or plans.
- Ruff ignores `B008` because FastAPI's `Depends()`/`Query()` argument defaults are
  idiomatic.
- API responses and the OpenAPI text are for consumers, who can't run the CLI. Never
  mention CLI commands, ingestion or other operator steps in them.
- The user does all git commits and staging. Don't commit, and don't stage (no `git add`
  or `git rm`).
- Use `uv` for everything (`uv add`, `uv run`). There is no pip, pipenv or Poetry.
- If you run `python -I` or `-E`, also pass `-B`. Otherwise Python writes `__pycache__`,
  because those flags ignore the user's `PYTHONDONTWRITEBYTECODE`.

## Architecture

```
nflverse release files -> nflverse/ (models, files, mapping) -> domain/ -> store/ (SQLite) -> api/
          |
   data/raw/{release}/{file}  (+ .etag), data/raw/ingested.txt
```

### Data source
- nflverse-data GitHub releases (github.com/nflverse/nflverse-data/releases/download/...):
  - `pbp/play_by_play_{season}.csv.gz`: every play of the season (~11 MB, ~370 columns).
  - `schedules/games.csv.gz`: every game since 1999, with scores once final.
  - `teams/teams_colors_logos.csv.gz`: names, conferences, divisions, colors.
  - `players/players.csv.gz`: every player (~2.5 MB): full name, position, birth date,
    height, weight, college, headshot.
- Why nflverse, decided 2026-11-26:
  - It's CC BY 4.0. ESPN's Terms of Use prohibit automated extraction into a database
    and redistribution, even non-commercially.
  - NFL.com's API (`api.nfl.com`) needs auth tokens, and its old public feed is gone.
  - Bulk season files suit a weekly job better than per-game API calls.
  - Its game ids are already built from facts.
  - It has structured player columns and advanced stats (EPA, win probability). Both are
    exposed in part: see Domain notes.
- The pbp file is rebuilt daily at about 05:03 ET, so Tuesday's file should include
  Monday Night Football. Confirm this on a real Tuesday before relying on it.
- The ESPN adapter it replaced is in git history, in the commit before the switch. ESPN
  covers NCAAF and MLB in one format, so it may be worth reviving for those leagues.

### Layers
- **`nflverse/models.py`**: row models with `extra="ignore"`. Blank CSV cells become None.
  `files.read_rows` parses only the columns a model declares, with an optional row filter.
  A `ValidationError` there means nflverse changed a column we rely on.
- **`nflverse/mapping.py`**: the only module that knows both nflverse's shapes and ours.
- **`domain/`**: our vocabulary, with nothing source-specific in it. Each entity is split into
  `XAttributes` (public fields, reused as the JSON:API `attributes`) and `X` (adds
  the id and foreign keys, which become `id`/`relationships`). Python fields are
  snake_case. Output is camelCase, which JSON:API 1.1 recommends and Nuxt expects.
- **`store/`**: SQLite through plain SQLAlchemy 2.0, with sync sessions. Column names match
  domain field names, so conversion is `Model.model_validate(row)` and
  `Row(**model.model_dump(by_alias=False))`.
- **`jsonapi/`**: generic JSON:API document, error and query-parameter machinery that
  knows nothing about games. **`api/`**: the concrete resource types and routes.

### Caching and ingestion
- Downloaded files are kept as-is in `data/raw/`, each with its ETag. Every ingest makes
  conditional requests (`If-None-Match`), so unchanged files return 304 and aren't
  downloaded again.
- SQLite is disposable and rebuilt with `tables rebuild`, so there are no migrations (no
  Alembic). After a model or schema change, run `rebuild`; nothing needs downloading.
- Season files hold every game, but games are ingested by week. `data/raw/ingested.txt`
  lists the game ids ingested so far, so `rebuild` restores exactly those games rather
  than the whole season.
- A game is ingested only if the schedule has its final score (`GameNotFinalError`
  otherwise) and the pbp file has its plays (`GameUnavailableError` otherwise, which covers
  the gap before the nightly update). Both are reported as skipped. If no game is final,
  the pbp file isn't downloaded at all.
- Re-ingesting a game replaces its drives and plays wholesale, so nflverse corrections
  are picked up.
- The API never downloads anything; it only reads SQLite. Ingestion is a CLI job.
- SQLite runs in WAL mode so the CLI can ingest while the API serves reads.
- The cache writes to a temp file and renames it, so a reader never sees a partial file.

### IDs
- IDs are built from facts and stable sources, never random, so rebuilds and re-ingests
  reproduce them without any lookup table. Random GUIDs were rejected for that reason.
- Games: nflverse's `game_id` (`2026_01_ATL_PIT`: season, week, away team, home team).
- Teams: `nfl-{abbr}` in lowercase (`nfl-pit`), from nflverse's abbreviations.
- Drives: `{game_id}-d{fixed_drive}`. nflverse's `fixed_drive` corrects the NFL's raw
  drive numbers.
- Players: `nfl-{gsis_id}` in lowercase (`nfl-00-0023459`), from the GSIS id that
  nflverse uses in both the pbp and players files.
- Plays: `{game_id}-{play_id}`. The NFL's `play_id` is stable across data corrections,
  but it isn't sorted. Play `sequence` is our own 1..n ordinal from `order_sequence`.

### URLs
Decided 2026-11-26:

```
/{league}/teams[/{team}]
/{league}/players/{player}
/{league}/games/latest
/{league}/games/{season}[/{week}[/{team}[/drives|/plays]]]
```

- The league is the top namespace, so `/mlb` or `/ncaaf` can be added later.
  `routes/games.py` and `routes/teams.py` are router factories taking a `League`, and
  `app.py` mounts one of each per `League` member.
- Season and week are path segments, not `filter[...]` params. JSON:API doesn't prescribe
  URL structure. Query filters are kept only for things that aren't part of the hierarchy
  (`filter[period]`, `filter[drive]` and `filter[player]` on plays, `filter[seasonType]`
  on a season's games).
- Season, week and team identify one game, because an NFL team plays at most once a
  week. nflverse numbers postseason weeks 19-22, continuing from the regular season, so
  no season-type segment is needed.
- Game lists always start at a season. Unfiltered `/{league}/games` and
  `/{league}/teams/{team}/games` were removed because they grow without bound.
  `/{league}/teams/{team}/games/{season}` was removed because it repeats
  `/{league}/games/{season}`, which holds the same games.
- `/{league}/games/latest` redirects (307, `no-cache`, query string kept) to the newest
  week with any stored game, so clients need not know the season or week. It is registered
  before `/{season}`. Redirecting keeps one canonical `self` URL per list. With no stored
  games it is a 404. Listing past seasons is not built.
- Either team finds the game (`repo.find_game` matches home or away), and the abbreviation
  is case-insensitive. The canonical `self` link always uses the home team, so there is
  one URL per game. A 404 for the away team was rejected as surprising.
- JSON:API `id`s stay as before (`2026_01_ATL_PIT`, `nfl-pit`) and are independent of URLs.
  Clients should follow `links` rather than build URLs. `api.resources.Urls` is the only
  place URLs are constructed.
- Other leagues will need their own game key: MLB has no weeks and plays doubleheaders.

### JSON:API
- Resource types: `games`, `teams`, `players`, `drives`, `footballPlays`. Plays get a type
  per sport, because football and baseball plays share almost no fields. `games`,
  `teams` and `players` are shared across sports.
- `include`, sparse fieldsets (`fields[type]`), filters (`filter[...]`) and paging
  (`page[number]`, `page[size]`) are declared under their literal bracketed names,
  so they show up in OpenAPI/Swagger. `fieldsets_param` builds its signature
  dynamically for this.
- To-many relationships (`drives`, `plays`) only include linkage `data` when the
  related resources are in `included`. They always have a `related` link.
- An unknown `filter[name]` is a 400 on every endpoint, with the allowed names listed,
  like unknown `include` and `fields` values. FastAPI would otherwise ignore it and
  return unfiltered data. Each endpoint declares its filters and `known_filters` checks
  the rest.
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
- Games have no state attribute, since every stored game is final.
- `startTime` comes from the schedule's `gameday` + `gametime`, which are US/Eastern.
- `homeScore`/`awayScore` on a play include that play's points.
- `possessionTeam` is nflverse's `posteam`. On kickoffs that's the receiving team.
- Games carry the schedule's stadium, weather, officials, coaches, rest days and betting
  lines. Officials and coaches are names, because nflverse gives no ids for them. `spread` is positive when the home team was
  favored. Teams carry all four colors and logo URLs.
- Plays expose situation fields, outcome flags and nflverse's modeled values (expected
  points, win probability, completion probability, pass rate over expected). Flags
  are booleans and blank cells become false; modeled values stay null where nflverse
  has none (non-plays).
- `penaltyTeam` is a to-one relationship to the team that committed the penalty.
- Players are the starting quarterbacks and those credited on an ingested play as passer,
  rusher, receiver, kicker or returner, so every player a game or play links to resolves. Games link to
  their quarterbacks with to-one `homeQuarterback` and `awayQuarterback` relationships
  (with `include`), not name attributes, so a name has one source. Details come from the
  players file. An id missing from it gets a player with the schedule's or play's name and
  no other attributes, rather than a dangling link. A player carries no team, because it changes; use the play's
  `possessionTeam`. `jerseyNumber` is nflverse's most recent number, so it can be wrong
  for past seasons. There is no player list (it would be unbounded), no player stats
  (clients sum plays) and no player route under `games`.
- Plays link to `passer`, `rusher`, `receiver`, `kicker` and `returner` (to-one, with
  `include` on the play list) and filter by `filter[player]`, which matches any role.
  `kicker` is nflverse's `kicker_player_id` (kickoffs, field goals, extra points) or
  `punter_player_id`, and `returner` is its kickoff or punt returner. A play is only ever
  one of those kinds, so each pair collapses to one role. Tacklers, the interceptor and
  the sacker are not linked.
- Deliberately not exposed: the other player columns (tacklers, laterals, per-player
  stats), the cumulative `total_*_epa`/`wpa` columns, the minor kickoff and punt flags,
  `play_clock` (always 0), cross-reference ids (ESPN, PFR, PFF) and the drive start and
  end play ids.
- Play rows include non-plays (`game_start`, `timeout`, `end_quarter`, `end_game`).
- `playType` is nflverse's `play_type_nfl` in lowercase. Drive `startReason`/`endReason`
  are its drive transitions in lowercase.

### Library choices
- **httpx2** (Pydantic's maintained continuation of httpx) is used instead of Requests,
  because it supports async. Starlette's TestClient has moved to it too. Tests mock
  nflverse with `httpx2.MockTransport` passed into `NflverseClient.open`. respx doesn't
  support httpx2.
- **Plain SQLAlchemy** is used instead of SQLModel. Table rows, domain models and API resources are
  deliberately separate, so SQLModel's "one class for everything" offers little and
  adds a lagging wrapper.
- **Typer** for the CLI. Its command docstrings are the `--help` text.
- CSV is parsed with the stdlib `csv` module, keeping only the needed columns. A full
  season takes about 0.5 s, so parquet (and a pyarrow dependency) isn't worth it.

### Licensing
- The code is MIT. nflverse data is CC BY 4.0, which permits sharing with attribution
  (the README credits it). The fixtures in `tests/fixtures/nflverse/` are trimmed copies
  of real release files.
- Game facts themselves belong to no one. The play `text` is the NFL's own wording.

## Adding a league

1. Add it to `League` in `leagues.py`.
2. Add an adapter package alongside `nflverse/` for that league's source, mapping into
   the existing domain models. NCAAF can reuse the football domain models. MLB needs
   its own play model and resource type (for example `baseballPlays`).
3. Candidate sources: cfbfastR / CollegeFootballData (NCAAF, free API key), MLB's stats
   API, or the ESPN adapter from git history.
