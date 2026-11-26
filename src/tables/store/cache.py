from pathlib import Path


class RawCache:
    """Downloaded files stored as-is under `root`, each with its HTTP ETag."""

    def __init__(self, root: Path) -> None:
        self.root = root

    def read(self, name: str) -> bytes | None:
        path = self.root / name
        return path.read_bytes() if path.exists() else None

    def etag(self, name: str) -> str | None:
        path = self._etag_path(name)
        if not path.exists():
            return None
        return path.read_text().strip() or None

    def write(self, name: str, data: bytes, etag: str | None) -> None:
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_name(path.name + ".tmp")
        tmp.write_bytes(data)
        tmp.replace(path)  # atomic
        self._etag_path(name).write_text(etag or "")

    def names(self, pattern: str) -> list[str]:
        return sorted(str(p.relative_to(self.root)) for p in self.root.glob(pattern))

    def _etag_path(self, name: str) -> Path:
        return self.root / f"{name}.etag"
