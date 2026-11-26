from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import DateTime, Engine, ForeignKey, Index, create_engine, event
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column
from sqlalchemy.types import TypeDecorator


class UTCDateTime(TypeDecorator[datetime]):
    """Stores naive UTC, returns aware UTC."""

    impl = DateTime
    cache_ok = True

    def process_bind_param(self, value: datetime | None, dialect: object) -> datetime | None:
        return value.astimezone(UTC).replace(tzinfo=None) if value else None

    def process_result_value(self, value: datetime | None, dialect: object) -> datetime | None:
        return value.replace(tzinfo=UTC) if value else None


class Base(DeclarativeBase):
    pass


class TeamRow(Base):
    __tablename__ = "teams"

    id: Mapped[str] = mapped_column(primary_key=True)
    league: Mapped[str] = mapped_column(index=True)
    abbreviation: Mapped[str]
    display_name: Mapped[str]
    location: Mapped[str | None]
    name: Mapped[str | None]
    color: Mapped[str | None]


class GameRow(Base):
    __tablename__ = "games"
    __table_args__ = (Index("ix_games_schedule", "league", "season", "season_type", "week"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    league: Mapped[str]
    season: Mapped[int]
    season_type: Mapped[str]
    week: Mapped[int | None]
    start_time: Mapped[datetime] = mapped_column(UTCDateTime)
    status_detail: Mapped[str]
    home_score: Mapped[int]
    away_score: Mapped[int]
    neutral_site: Mapped[bool]
    home_team_id: Mapped[str] = mapped_column(ForeignKey("teams.id"), index=True)
    away_team_id: Mapped[str] = mapped_column(ForeignKey("teams.id"), index=True)


class DriveRow(Base):
    __tablename__ = "drives"

    id: Mapped[str] = mapped_column(primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), index=True)
    team_id: Mapped[str | None] = mapped_column(ForeignKey("teams.id"))
    sequence: Mapped[int]
    description: Mapped[str | None]
    result: Mapped[str | None]
    display_result: Mapped[str | None]
    is_score: Mapped[bool]
    yards: Mapped[int | None]
    offensive_plays: Mapped[int | None]
    start_period: Mapped[int | None]
    start_clock: Mapped[str | None]
    start_position: Mapped[str | None]
    end_period: Mapped[int | None]
    end_clock: Mapped[str | None]
    end_position: Mapped[str | None]
    time_elapsed: Mapped[str | None]


class FootballPlayRow(Base):
    __tablename__ = "football_plays"
    __table_args__ = (Index("ix_football_plays_game_sequence", "game_id", "sequence"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"))
    drive_id: Mapped[str | None] = mapped_column(ForeignKey("drives.id"), index=True)
    possession_team_id: Mapped[str | None] = mapped_column(ForeignKey("teams.id"))
    sequence: Mapped[int]
    period: Mapped[int]
    clock: Mapped[str | None]
    clock_seconds: Mapped[int | None]
    play_type: Mapped[str | None]
    play_type_id: Mapped[str | None]
    text: Mapped[str]
    down: Mapped[int | None]
    distance: Mapped[int | None]
    yard_line: Mapped[int | None]
    yards_to_endzone: Mapped[int | None]
    down_distance_text: Mapped[str | None]
    yards: Mapped[int | None]
    scoring_play: Mapped[bool]
    penalty: Mapped[bool]
    turnover: Mapped[bool]
    home_score: Mapped[int]
    away_score: Mapped[int]
    wallclock: Mapped[datetime | None] = mapped_column(UTCDateTime)


def create_db_engine(path: Path) -> Engine:
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path}")

    @event.listens_for(engine, "connect")
    def _sqlite_pragmas(dbapi_conn, _record) -> None:  # type: ignore[no-untyped-def]
        dbapi_conn.execute("PRAGMA foreign_keys = ON")
        dbapi_conn.execute("PRAGMA journal_mode = WAL")

    Base.metadata.create_all(engine)
    return engine


def reset_db(engine: Engine) -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
