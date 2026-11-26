import gzip
import json
from pathlib import Path
from typing import Any

from tables.leagues import League

SUFFIX = ".json.gz"


class RawCache:
    def __init__(self, root: Path) -> None:
        self.root = root

    def read(self, league: League, kind: str, key: str) -> dict[str, Any] | None:
        path = self._path(league, kind, key)
        if not path.exists():
            return None
        with gzip.open(path, "rt", encoding="utf-8") as f:
            return json.load(f)

    def write(self, league: League, kind: str, key: str, payload: dict[str, Any]) -> None:
        path = self._path(league, kind, key)
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        with gzip.open(tmp, "wt", encoding="utf-8") as f:
            json.dump(payload, f)
        tmp.replace(path)  # atomic

    def keys(self, league: League, kind: str) -> list[str]:
        directory = self.root / league / kind
        return sorted(p.name.removesuffix(SUFFIX) for p in directory.glob(f"*{SUFFIX}"))

    def _path(self, league: League, kind: str, key: str) -> Path:
        return self.root / league / kind / f"{key}{SUFFIX}"
