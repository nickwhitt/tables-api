from collections.abc import Iterable

from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from tables.domain.common import Game, Player, SeasonType, Team
from tables.domain.football import Drive, FootballGame, FootballPlay
from tables.leagues import League
from tables.store.db import DriveRow, FootballPlayRow, GameRow, PlayerRow, TeamRow


def save_football_game(session: Session, fg: FootballGame) -> None:
    """Upserts the game and teams; replaces its drives and plays."""
    for team in fg.teams:
        session.merge(TeamRow(**team.model_dump(by_alias=False)))
    for player in fg.players:
        session.merge(PlayerRow(**player.model_dump(by_alias=False)))
    session.merge(GameRow(**fg.game.model_dump(by_alias=False)))
    session.flush()

    game_id = fg.game.id
    session.execute(delete(FootballPlayRow).where(FootballPlayRow.game_id == game_id))
    session.execute(delete(DriveRow).where(DriveRow.game_id == game_id))
    session.add_all(DriveRow(**d.model_dump(by_alias=False)) for d in fg.drives)
    session.flush()  # drives must exist before plays (FK)
    session.add_all(FootballPlayRow(**p.model_dump(by_alias=False)) for p in fg.plays)


def get_game(session: Session, game_id: str) -> Game | None:
    row = session.get(GameRow, game_id)
    return Game.model_validate(row) if row else None


def list_games(
    session: Session,
    *,
    league: League | None = None,
    season: int | None = None,
    week: int | None = None,
    season_type: SeasonType | None = None,
    team_id: str | None = None,
    offset: int = 0,
    limit: int = 25,
) -> tuple[list[Game], int]:
    """Returns (page, total matching)."""
    stmt = select(GameRow)
    if league is not None:
        stmt = stmt.where(GameRow.league == league)
    if season is not None:
        stmt = stmt.where(GameRow.season == season)
    if week is not None:
        stmt = stmt.where(GameRow.week == week)
    if season_type is not None:
        stmt = stmt.where(GameRow.season_type == season_type)
    if team_id is not None:
        stmt = stmt.where(or_(GameRow.home_team_id == team_id, GameRow.away_team_id == team_id))

    total = session.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = session.scalars(
        stmt.order_by(GameRow.start_time, GameRow.id).offset(offset).limit(limit)
    )
    return [Game.model_validate(r) for r in rows], total


def latest_week(session: Session, *, league: League) -> tuple[int, int] | None:
    """(season, week) of the newest stored game."""
    row = session.execute(
        select(GameRow.season, GameRow.week)
        .where(GameRow.league == league)
        .order_by(GameRow.season.desc(), GameRow.week.desc())
        .limit(1)
    ).first()
    return (row.season, row.week) if row else None


def find_game(
    session: Session, *, league: League, season: int, week: int, team_id: str
) -> Game | None:
    """The game `team_id` played in that week, home or away."""
    row = session.scalars(
        select(GameRow).where(
            GameRow.league == league,
            GameRow.season == season,
            GameRow.week == week,
            or_(GameRow.home_team_id == team_id, GameRow.away_team_id == team_id),
        )
    ).first()
    return Game.model_validate(row) if row else None


def get_team(session: Session, team_id: str) -> Team | None:
    row = session.get(TeamRow, team_id)
    return Team.model_validate(row) if row else None


def get_teams(session: Session, team_ids: Iterable[str]) -> list[Team]:
    rows = session.scalars(
        select(TeamRow).where(TeamRow.id.in_(set(team_ids))).order_by(TeamRow.id)
    )
    return [Team.model_validate(r) for r in rows]


def list_teams(session: Session, *, league: League | None = None) -> list[Team]:
    stmt = select(TeamRow).order_by(TeamRow.league, TeamRow.abbreviation)
    if league is not None:
        stmt = stmt.where(TeamRow.league == league)
    return [Team.model_validate(r) for r in session.scalars(stmt)]


def get_player(session: Session, player_id: str) -> Player | None:
    row = session.get(PlayerRow, player_id)
    return Player.model_validate(row) if row else None


def get_players(session: Session, player_ids: Iterable[str]) -> list[Player]:
    rows = session.scalars(
        select(PlayerRow).where(PlayerRow.id.in_(set(player_ids))).order_by(PlayerRow.id)
    )
    return [Player.model_validate(r) for r in rows]


def get_drives(session: Session, game_id: str) -> list[Drive]:
    rows = session.scalars(
        select(DriveRow).where(DriveRow.game_id == game_id).order_by(DriveRow.sequence)
    )
    return [Drive.model_validate(r) for r in rows]


def get_plays(
    session: Session,
    game_id: str,
    *,
    period: int | None = None,
    drive_id: str | None = None,
    player_id: str | None = None,
) -> list[FootballPlay]:
    stmt = select(FootballPlayRow).where(FootballPlayRow.game_id == game_id)
    if period is not None:
        stmt = stmt.where(FootballPlayRow.period == period)
    if drive_id is not None:
        stmt = stmt.where(FootballPlayRow.drive_id == drive_id)
    if player_id is not None:
        stmt = stmt.where(
            or_(
                FootballPlayRow.passer_id == player_id,
                FootballPlayRow.rusher_id == player_id,
                FootballPlayRow.receiver_id == player_id,
                FootballPlayRow.kicker_id == player_id,
                FootballPlayRow.returner_id == player_id,
            )
        )
    rows = session.scalars(stmt.order_by(FootballPlayRow.sequence))
    return [FootballPlay.model_validate(r) for r in rows]
