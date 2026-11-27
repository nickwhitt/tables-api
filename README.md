# tables

Ingests NFL play-by-play from [nflverse](https://github.com/nflverse/nflverse-data), caches it
locally, and serves it read-only as [JSON:API 1.1](https://jsonapi.org/format/1.1/).

## Setup

Requires [uv](https://docs.astral.sh/uv/) (`brew install uv`). uv installs the
pinned Python (3.13) and all dependencies on first use.

```sh
uv sync
```

## Usage

```sh
uv run tables ingest 2026_01_ATL_PIT              # one or more nflverse game ids
uv run tables ingest-week --season 2026 --week 1  # every finished game in a week
uv run tables rebuild                             # rebuild SQLite from the raw cache (no network)
uv run tables serve --reload                      # API on :8000, Swagger UI at /docs
```

Examples:

```
GET /nfl/games/2025?filter[seasonType]=postseason # a season's postseason games
GET /nfl/games/2026/1                         # a week's games
GET /nfl/games/2026/1/phi                     # one game, by either team
GET /nfl/games/2026/1/phi?include=drives,plays&fields[footballPlays]=clock,position,text
GET /nfl/games/2026/1/phi/plays?filter[period]=4
GET /nfl/games/2026/1/phi/plays?filter[player]=00-0023459&include=passer
GET /nfl/players/00-0023459
```

## How it works

```
nflverse release files -> nflverse/ -> domain/ -> store/ (SQLite) -> api/ (JSON:API)
          |
   data/raw/  (downloaded files, as-is)
```

- Ingest downloads the season's play-by-play file, the schedule and the team
  list from nflverse's GitHub releases. Files that haven't changed since the
  last run aren't downloaded again.
- Only finished games are loaded. Unfinished games, and finished games whose
  plays haven't been published yet, are skipped and reported.
- SQLite (`data/tables.db`) can be rebuilt at any time from `data/raw/` with
  `tables rebuild`, which reloads every game ingested so far.
- The API only reads SQLite. Loading data is the CLI's job.
- URLs are namespaced by league (`/nfl/...`). Within a season and week, a game is
  found by either team's abbreviation; its `self` link uses the home team.
- IDs: games use nflverse's ids (`2026_01_ATL_PIT`), teams are `nfl-pit`, drives
  are `{game}-d{n}` and plays are `{game}-{play_id}`.

Settings come from `TABLES_*` environment variables or `.env`; see `src/tables/config.py`.

## Development

```sh
uv run pytest
uv run ruff check . && uv run ruff format .
```

Tests use trimmed nflverse files (`tests/fixtures/nflverse/`) and never touch the network.

## License

The code is under the [MIT License](LICENSE).

## Data

Play-by-play, schedule and team data come from
[nflverse-data](https://github.com/nflverse/nflverse-data), licensed under
[CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). That includes the cached
files under `data/` and the test fixtures under `tests/fixtures/nflverse/`. This
project is not affiliated with nflverse or the NFL.
