# tables

Ingests NFL play-by-play from ESPN's (undocumented) JSON API, caches it
locally, and serves it read-only as [JSON:API 1.1](https://jsonapi.org/format/1.1/).

## Setup

Requires [uv](https://docs.astral.sh/uv/) (`brew install uv`). uv installs the
pinned Python (3.13) and all dependencies on first use.

```sh
uv sync
```

## Usage

```sh
uv run tables ingest 401872658                    # one or more ESPN game ids
uv run tables ingest-week --season 2026 --week 1  # every game in a week
uv run tables rebuild                             # rebuild SQLite from the raw cache (no network)
uv run tables serve --reload                      # API on :8000, Swagger UI at /docs
```

Examples:

```
GET /games?filter[season]=2026&filter[week]=1&include=homeTeam,awayTeam
GET /games/401872658?include=drives,plays&fields[footballPlays]=clock,downDistanceText,text
GET /games/401872658/plays?filter[period]=4
GET /teams/nfl-23
```

## How it works

```
ESPN JSON -> espn/models.py -> espn/mapping.py -> domain/ -> store/ (SQLite) -> api/ (JSON:API)
                 |
          data/raw/*.json.gz  (raw cache: the source of truth)
```

- **Raw cache is the source of truth.** Every ESPN response is saved gzipped
  under `data/raw/`. SQLite (`data/tables.db`) is disposable: after changing
  models or the schema, run `tables rebuild`. There are no migrations.
- **Finished games only.** Unfinished games are skipped and never cached. A
  finished game never changes, so each one is fetched from ESPN exactly once.
- **The API never calls ESPN.** It only reads SQLite; loading data is the CLI's job.
- **The domain layer has no ESPN in it.** `espn/mapping.py` is the only module
  that knows both shapes. If ESPN changes something, parsing fails with a
  Pydantic `ValidationError` there rather than producing bad data.
- **IDs:** games, drives and plays use ESPN's ids. Teams are namespaced by
  league (`nfl-23`), because ESPN reuses team numbers across leagues.

Settings come from `TABLES_*` environment variables or `.env`; see `src/tables/config.py`.

## Development

```sh
uv run pytest
uv run ruff check . && uv run ruff format .
```

Tests use a saved ESPN response (`tests/fixtures/`) and never touch the network.

## License

The code is under the [MIT License](LICENSE).

## ESPN data

This project is not affiliated with, endorsed by or connected to ESPN. It reads
ESPN's publicly reachable but undocumented API, which ESPN may change or restrict
at any time.

ESPN's API responses, including the cached copies under `data/` and the test
fixture in `tests/fixtures/`, are ESPN's content. The MIT License covers this
project's code only and grants no rights to ESPN's content. If you use this project, you are
responsible for following [ESPN's Terms of Use](https://disneytermsofuse.com/).
Fetch data sparingly, and don't redistribute it.
