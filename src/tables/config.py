from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="TABLES_", env_file=".env", extra="ignore")

    data_dir: Path = Path("data")
    http_timeout_seconds: float = 60.0
    user_agent: str = "tables/0.1 (hobby project)"

    @property
    def raw_dir(self) -> Path:
        return self.data_dir / "raw"

    @property
    def db_path(self) -> Path:
        return self.data_dir / "tables.db"


@lru_cache
def get_settings() -> Settings:
    return Settings()
