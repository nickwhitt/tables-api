from tables.domain.common import SeasonType
from tables.leagues import League

# The {sport}/{league} segment of ESPN URLs
LEAGUE_PATHS: dict[League, str] = {
    League.NFL: "football/nfl",
}

SEASON_TYPE_CODES: dict[SeasonType, int] = {
    SeasonType.PRESEASON: 1,
    SeasonType.REGULAR: 2,
    SeasonType.POSTSEASON: 3,
    SeasonType.OFFSEASON: 4,
}

SEASON_TYPES: dict[int, SeasonType] = {code: st for st, code in SEASON_TYPE_CODES.items()}
