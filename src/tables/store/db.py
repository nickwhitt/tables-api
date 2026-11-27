from datetime import UTC, date, datetime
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
    conference: Mapped[str | None]
    division: Mapped[str | None]
    color: Mapped[str | None]
    secondary_color: Mapped[str | None]
    tertiary_color: Mapped[str | None]
    quaternary_color: Mapped[str | None]
    logo_url: Mapped[str | None]
    squared_logo_url: Mapped[str | None]
    wordmark_url: Mapped[str | None]
    conference_logo_url: Mapped[str | None]


class PlayerRow(Base):
    __tablename__ = "players"

    id: Mapped[str] = mapped_column(primary_key=True)
    league: Mapped[str] = mapped_column(index=True)
    display_name: Mapped[str]
    first_name: Mapped[str | None]
    last_name: Mapped[str | None]
    position: Mapped[str | None]
    birth_date: Mapped[date | None]
    height: Mapped[int | None]
    weight: Mapped[int | None]
    college: Mapped[str | None]
    headshot_url: Mapped[str | None]
    jersey_number: Mapped[int | None]
    rookie_season: Mapped[int | None]


class GameRow(Base):
    __tablename__ = "games"
    __table_args__ = (Index("ix_games_schedule", "league", "season", "season_type", "week"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    league: Mapped[str]
    season: Mapped[int]
    season_type: Mapped[str]
    week: Mapped[int]
    start_time: Mapped[datetime] = mapped_column(UTCDateTime)
    overtime: Mapped[bool]
    home_score: Mapped[int]
    away_score: Mapped[int]
    neutral_site: Mapped[bool]
    stadium: Mapped[str | None]
    roof: Mapped[str | None]
    surface: Mapped[str | None]
    temperature: Mapped[int | None]
    wind_speed: Mapped[int | None]
    referee: Mapped[str | None]
    home_coach: Mapped[str | None]
    away_coach: Mapped[str | None]
    home_rest_days: Mapped[int | None]
    away_rest_days: Mapped[int | None]
    division_game: Mapped[bool]
    spread: Mapped[float | None]
    over_under: Mapped[float | None]
    home_moneyline: Mapped[int | None]
    away_moneyline: Mapped[int | None]
    home_spread_odds: Mapped[int | None]
    away_spread_odds: Mapped[int | None]
    over_odds: Mapped[int | None]
    under_odds: Mapped[int | None]
    home_team_id: Mapped[str] = mapped_column(ForeignKey("teams.id"), index=True)
    away_team_id: Mapped[str] = mapped_column(ForeignKey("teams.id"), index=True)
    home_quarterback_id: Mapped[str | None] = mapped_column(ForeignKey("players.id"))
    away_quarterback_id: Mapped[str | None] = mapped_column(ForeignKey("players.id"))


class DriveRow(Base):
    __tablename__ = "drives"

    id: Mapped[str] = mapped_column(primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"), index=True)
    team_id: Mapped[str | None] = mapped_column(ForeignKey("teams.id"))
    sequence: Mapped[int]
    result: Mapped[str | None]
    is_score: Mapped[bool]
    play_count: Mapped[int | None]
    first_downs: Mapped[int | None]
    yards: Mapped[int | None]
    time_of_possession: Mapped[str | None]
    start_period: Mapped[int | None]
    start_clock: Mapped[str | None]
    start_position: Mapped[str | None]
    start_reason: Mapped[str | None]
    end_period: Mapped[int | None]
    end_clock: Mapped[str | None]
    end_position: Mapped[str | None]
    end_reason: Mapped[str | None]
    reached_red_zone: Mapped[bool]
    penalty_yards: Mapped[int | None]


class FootballPlayRow(Base):
    __tablename__ = "football_plays"
    __table_args__ = (Index("ix_football_plays_game_sequence", "game_id", "sequence"),)

    id: Mapped[str] = mapped_column(primary_key=True)
    game_id: Mapped[str] = mapped_column(ForeignKey("games.id"))
    drive_id: Mapped[str | None] = mapped_column(ForeignKey("drives.id"), index=True)
    possession_team_id: Mapped[str | None] = mapped_column(ForeignKey("teams.id"))
    penalty_team_id: Mapped[str | None] = mapped_column(ForeignKey("teams.id"))
    passer_id: Mapped[str | None] = mapped_column(ForeignKey("players.id"), index=True)
    rusher_id: Mapped[str | None] = mapped_column(ForeignKey("players.id"), index=True)
    receiver_id: Mapped[str | None] = mapped_column(ForeignKey("players.id"), index=True)
    kicker_id: Mapped[str | None] = mapped_column(ForeignKey("players.id"), index=True)
    returner_id: Mapped[str | None] = mapped_column(ForeignKey("players.id"), index=True)
    sequence: Mapped[int]
    period: Mapped[int]
    clock: Mapped[str | None]
    clock_seconds: Mapped[int | None]
    play_type: Mapped[str | None]
    text: Mapped[str]
    down: Mapped[int | None]
    distance: Mapped[int | None]
    position: Mapped[str | None]
    yards_to_endzone: Mapped[int | None]
    yards: Mapped[int | None]
    scoring_play: Mapped[bool]
    penalty: Mapped[bool]
    turnover: Mapped[bool]
    home_score: Mapped[int]
    away_score: Mapped[int]
    game_clock_seconds: Mapped[int | None]
    half_clock_seconds: Mapped[int | None]
    home_timeouts: Mapped[int | None]
    away_timeouts: Mapped[int | None]
    goal_to_go: Mapped[bool]
    shotgun: Mapped[bool]
    no_huddle: Mapped[bool]
    series: Mapped[int | None]
    series_result: Mapped[str | None]
    pass_length: Mapped[str | None]
    pass_location: Mapped[str | None]
    air_yards: Mapped[int | None]
    yards_after_catch: Mapped[int | None]
    run_location: Mapped[str | None]
    run_gap: Mapped[str | None]
    kick_distance: Mapped[int | None]
    return_yards: Mapped[int | None]
    field_goal_result: Mapped[str | None]
    extra_point_result: Mapped[str | None]
    two_point_result: Mapped[str | None]
    penalty_type: Mapped[str | None]
    penalty_yards: Mapped[int | None]
    replay_challenge: Mapped[bool]
    replay_challenge_result: Mapped[str | None]
    pass_attempt: Mapped[bool]
    complete_pass: Mapped[bool]
    incomplete_pass: Mapped[bool]
    rush_attempt: Mapped[bool]
    qb_dropback: Mapped[bool]
    qb_scramble: Mapped[bool]
    qb_kneel: Mapped[bool]
    qb_spike: Mapped[bool]
    sack: Mapped[bool]
    qb_hit: Mapped[bool]
    tackled_for_loss: Mapped[bool]
    first_down: Mapped[bool]
    third_down_converted: Mapped[bool]
    third_down_failed: Mapped[bool]
    fourth_down_converted: Mapped[bool]
    fourth_down_failed: Mapped[bool]
    touchdown: Mapped[bool]
    pass_touchdown: Mapped[bool]
    rush_touchdown: Mapped[bool]
    return_touchdown: Mapped[bool]
    interception: Mapped[bool]
    fumble: Mapped[bool]
    fumble_lost: Mapped[bool]
    safety: Mapped[bool]
    touchback: Mapped[bool]
    field_goal_attempt: Mapped[bool]
    extra_point_attempt: Mapped[bool]
    two_point_attempt: Mapped[bool]
    kickoff_attempt: Mapped[bool]
    punt_attempt: Mapped[bool]
    punt_blocked: Mapped[bool]
    punt_inside_twenty: Mapped[bool]
    punt_fair_catch: Mapped[bool]
    kickoff_inside_twenty: Mapped[bool]
    expected_points: Mapped[float | None]
    expected_points_added: Mapped[float | None]
    win_probability: Mapped[float | None]
    win_probability_added: Mapped[float | None]
    home_win_probability: Mapped[float | None]
    home_win_probability_after: Mapped[float | None]
    vegas_win_probability: Mapped[float | None]
    completion_probability: Mapped[float | None]
    completion_probability_over_expected: Mapped[float | None]
    pass_probability: Mapped[float | None]
    pass_rate_over_expected: Mapped[float | None]
    success: Mapped[bool | None]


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
