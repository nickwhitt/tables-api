from dataclasses import dataclass

from pydantic import Field

from tables.domain.common import DomainModel, Game, Player, Team


class DriveAttributes(DomainModel):
    sequence: int = Field(description="Order within the game, starting at 1")
    result: str | None = Field(description='e.g. "Touchdown", "Punt", "Turnover on downs"')
    is_score: bool
    play_count: int | None
    first_downs: int | None
    yards: int | None = Field(description="Net yards")
    time_of_possession: str | None
    start_period: int | None
    start_clock: str | None
    start_position: str | None = Field(description='Field position, e.g. "PIT 38"')
    start_reason: str | None = Field(description='How the drive began, e.g. "kickoff", "punt"')
    end_period: int | None
    end_clock: str | None
    end_position: str | None
    end_reason: str | None = Field(description='How the drive ended, e.g. "touchdown", "punt"')
    reached_red_zone: bool = Field(description="Reached the opponent's 20-yard line or closer")
    penalty_yards: int | None = Field(description="Net yards the drive gained or lost to penalties")


class Drive(DriveAttributes):
    id: str
    game_id: str
    team_id: str | None


class FootballPlayAttributes(DomainModel):
    sequence: int = Field(description="Order within the game, starting at 1")
    period: int = Field(description="5 or more for overtime")
    clock: str | None
    clock_seconds: int | None = Field(description="Seconds left in the period")
    play_type: str | None = Field(description='e.g. "pass", "rush", "kick_off", "timeout"')
    text: str
    down: int | None = Field(
        description="1-4; null for kickoffs, PATs, timeouts and other non-downs"
    )
    distance: int | None
    position: str | None = Field(description='Line of scrimmage, e.g. "PIT 38"')
    yards_to_endzone: int | None
    yards: int | None = Field(description="Yards gained on the play")
    scoring_play: bool
    penalty: bool
    turnover: bool
    home_score: int = Field(description="Score after the play")
    away_score: int = Field(description="Score after the play")
    game_clock_seconds: int | None = Field(description="Seconds left in the game")
    half_clock_seconds: int | None = Field(description="Seconds left in the half")
    home_timeouts: int | None = Field(description="Home timeouts remaining before the play")
    away_timeouts: int | None = Field(description="Away timeouts remaining before the play")
    goal_to_go: bool
    shotgun: bool
    no_huddle: bool
    series: int | None = Field(
        description="Series of downs within the game; increments with each first down "
        "and is shared by both teams"
    )
    series_result: str | None = Field(
        description='How the series ended, e.g. "First down", "Punt", "Touchdown"'
    )
    pass_length: str | None = Field(description='"short" or "deep"')
    pass_location: str | None = Field(description='"left", "middle" or "right"')
    air_yards: int | None = Field(description="Yards the pass traveled past the line of scrimmage")
    yards_after_catch: int | None
    run_location: str | None = Field(description='"left", "middle" or "right"')
    run_gap: str | None = Field(description='"end", "tackle" or "guard"')
    kick_distance: int | None = Field(description="Yards a punt, kickoff or field goal traveled")
    return_yards: int | None
    field_goal_result: str | None = Field(description='"made", "missed" or "blocked"')
    extra_point_result: str | None = Field(description='"good", "failed", "blocked" or "aborted"')
    two_point_result: str | None = Field(description='"success" or "failure"')
    penalty_type: str | None = Field(description='e.g. "False Start", "Defensive Holding"')
    penalty_yards: int | None
    replay_challenge: bool = Field(description="The play was reviewed or challenged")
    replay_challenge_result: str | None = Field(description='"upheld" or "reversed"')
    pass_attempt: bool
    complete_pass: bool
    incomplete_pass: bool
    rush_attempt: bool
    qb_dropback: bool
    qb_scramble: bool
    qb_kneel: bool
    qb_spike: bool
    sack: bool
    qb_hit: bool
    tackled_for_loss: bool
    first_down: bool = Field(description="By rushing, passing or penalty")
    third_down_converted: bool
    third_down_failed: bool
    fourth_down_converted: bool
    fourth_down_failed: bool
    touchdown: bool
    pass_touchdown: bool
    rush_touchdown: bool
    return_touchdown: bool
    interception: bool
    fumble: bool
    fumble_lost: bool
    safety: bool
    touchback: bool
    field_goal_attempt: bool
    extra_point_attempt: bool
    two_point_attempt: bool
    kickoff_attempt: bool
    punt_attempt: bool
    punt_blocked: bool
    punt_inside_twenty: bool
    punt_fair_catch: bool
    kickoff_inside_twenty: bool
    expected_points: float | None = Field(
        description="Expected points for the possession team before the play"
    )
    expected_points_added: float | None = Field(
        description="Change in expected points for the possession team caused by the play"
    )
    win_probability: float | None = Field(
        description="Possession team's chance of winning before the play, 0 to 1"
    )
    win_probability_added: float | None = Field(
        description="Change in the possession team's win probability caused by the play"
    )
    home_win_probability: float | None = Field(
        description="Home team's chance of winning before the play, 0 to 1"
    )
    home_win_probability_after: float | None = Field(
        description="Home team's chance of winning after the play, 0 to 1"
    )
    vegas_win_probability: float | None = Field(
        description="Possession team's win probability before the play, "
        "taking the pregame betting line into account"
    )
    completion_probability: float | None = Field(
        description="Modeled chance that a pass is completed, 0 to 1"
    )
    completion_probability_over_expected: float | None = Field(
        description="Completion (100 or 0) minus the modeled completion percentage"
    )
    pass_probability: float | None = Field(
        description="Modeled chance that the play is a dropback, 0 to 1"
    )
    pass_rate_over_expected: float | None = Field(
        description="Dropback (100 or 0) minus the modeled dropback percentage"
    )
    success: bool | None = Field(description="Whether expected points added is positive")


class FootballPlay(FootballPlayAttributes):
    id: str
    game_id: str
    drive_id: str | None
    penalty_team_id: str | None
    passer_id: str | None
    rusher_id: str | None
    receiver_id: str | None
    kicker_id: str | None  # kicks, punts, field goals and extra points
    returner_id: str | None  # kickoff and punt returns
    possession_team_id: str | None  # receiving team on kickoffs


@dataclass(frozen=True)
class FootballGame:
    game: Game
    teams: list[Team]
    players: list[Player]
    drives: list[Drive]
    plays: list[FootballPlay]
