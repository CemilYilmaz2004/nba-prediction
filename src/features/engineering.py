"""Feature engineering: rolling team statistics for NBA game prediction.

Key design decisions:
- PLUS_MINUS is clipped before rolling to reduce blowout distortion
- A separate blowout_rate feature lets the model learn regression-to-mean
- shift(1) on all rolling windows prevents data leakage
"""

import logging

import pandas as pd

logger = logging.getLogger(__name__)

# Stats we use as features — choose metrics that capture team form
STAT_COLS = ["PTS", "FG_PCT", "FG3_PCT", "FT_PCT", "REB", "AST", "STL", "BLK", "TOV", "PLUS_MINUS"]

ROLLING_WINDOW = 5

# Blowout threshold: games decided by more than this margin distort rolling stats
BLOWOUT_MARGIN = 20


def _add_blowout_features(team_games: pd.DataFrame, window: int) -> pd.DataFrame:
    """Add blowout-related features before rolling stats are computed.

    Why clip PLUS_MINUS:
        A +35 blowout win inflates the rolling PLUS_MINUS average by ~6 points
        over the next 5 games. That doesn't predict future performance — it just
        means you beat a weak team badly. Clipping caps the distortion.

    Why track blowout_rate:
        Regression to the mean is real in the NBA. Teams coming off multiple
        blowout wins tend to face tougher opponents next. Giving the model this
        signal lets it learn the pattern instead of being fooled by raw stats.

    Args:
        team_games: Single-team game log, sorted by GAME_DATE ascending.
        window: Rolling window size.

    Returns:
        DataFrame with PLUS_MINUS_clipped and blowout_rate_avg{window} added.
    """
    # Clip PLUS_MINUS to [-BLOWOUT_MARGIN, +BLOWOUT_MARGIN]
    team_games["PLUS_MINUS_clipped"] = team_games["PLUS_MINUS"].clip(
        lower=-BLOWOUT_MARGIN, upper=BLOWOUT_MARGIN
    )

    # Was this game a blowout (win or loss)?
    team_games["is_blowout"] = (team_games["PLUS_MINUS"].abs() >= BLOWOUT_MARGIN).astype(float)

    # Rolling fraction of blowout games (over past `window` games, not including current)
    team_games[f"blowout_rate_avg{window}"] = (
        team_games["is_blowout"]
        .shift(1)
        .rolling(window=window, min_periods=1)
        .mean()
    )

    return team_games


def compute_rolling_team_stats(team_games: pd.DataFrame, window: int = ROLLING_WINDOW) -> pd.DataFrame:
    """Compute rolling averages of team stats over the last `window` games.

    Uses shift(1) so each row only sees PAST games — no leakage of current game data.
    PLUS_MINUS uses the clipped version to reduce blowout distortion.

    Args:
        team_games: DataFrame with one row per team-game, sorted by GAME_DATE ascending.
                    Must contain columns: TEAM_ID, GAME_DATE, and all STAT_COLS.
        window: Number of past games to average.

    Returns:
        DataFrame with original columns plus rolling avg columns (suffixed `_avg{window}`).
    """
    team_games = team_games.sort_values("GAME_DATE").copy()
    team_games = _add_blowout_features(team_games, window)

    for col in STAT_COLS:
        if col not in team_games.columns:
            logger.warning("Column %s not found — skipping", col)
            continue

        # Use clipped version for PLUS_MINUS to reduce blowout distortion
        source_col = "PLUS_MINUS_clipped" if col == "PLUS_MINUS" else col

        team_games[f"{col}_avg{window}"] = (
            team_games[source_col]
            .shift(1)
            .rolling(window=window, min_periods=1)
            .mean()
        )

    return team_games


def build_game_features(
    games_df: pd.DataFrame,
    window: int = ROLLING_WINDOW,
    star_availability: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Build the final feature matrix: one row per game with home + away rolling stats.

    Each game appears once. Features are the rolling averages of both teams
    going INTO that game (no current-game stats).

    Args:
        games_df: Raw DataFrame with one row per team-game. Must contain:
                  GAME_ID, GAME_DATE, TEAM_ID, IS_HOME (bool), WL, and STAT_COLS.
        window: Rolling window size.
        star_availability: Optional DataFrame with columns GAME_ID, TEAM_ID,
                           stars_available (int). If provided, adds home/away
                           star availability features. See src/features/lineup.py.

    Returns:
        Feature matrix with columns:
        - game_id, game_date
        - home_{col}_avg{window} for each stat
        - away_{col}_avg{window} for each stat
        - home_blowout_rate_avg{window}, away_blowout_rate_avg{window}
        - home_stars_available, away_stars_available  (if star_availability provided)
        - target: 1 if home team won, 0 if lost
    """
    logger.info("Building rolling features (window=%d) from %d team-game rows", window, len(games_df))

    # Manual loop instead of groupby.apply — pandas 2.2+ drops the groupby key
    # column from within the function, so TEAM_ID would be lost with .apply()
    parts = [
        compute_rolling_team_stats(group, window=window)
        for _, group in games_df.groupby("TEAM_ID")
    ]
    rolled = pd.concat(parts, ignore_index=True)

    avg_cols = [f"{c}_avg{window}" for c in STAT_COLS if c in games_df.columns]
    blowout_col = f"blowout_rate_avg{window}"
    all_feature_cols = avg_cols + [blowout_col]

    home = rolled[rolled["IS_HOME"]].copy()
    away = rolled[~rolled["IS_HOME"]].copy()

    home = home.rename(columns={c: f"home_{c}" for c in all_feature_cols})
    away = away.rename(columns={c: f"away_{c}" for c in all_feature_cols})

    home_prefixed = [f"home_{c}" for c in all_feature_cols]
    away_prefixed = [f"away_{c}" for c in all_feature_cols]

    merged = home[["GAME_ID", "GAME_DATE", "WL", "TEAM_ID"] + home_prefixed].merge(
        away[["GAME_ID", "TEAM_ID"] + away_prefixed],
        on="GAME_ID",
        suffixes=("_home", "_away"),
    )

    # Attach star availability if provided
    if star_availability is not None:
        home_stars = star_availability.rename(columns={"TEAM_ID": "TEAM_ID_home", "stars_available": "home_stars_available"})
        away_stars = star_availability.rename(columns={"TEAM_ID": "TEAM_ID_away", "stars_available": "away_stars_available"})
        merged = merged.merge(home_stars[["GAME_ID", "TEAM_ID_home", "home_stars_available"]], on=["GAME_ID", "TEAM_ID_home"], how="left")
        merged = merged.merge(away_stars[["GAME_ID", "TEAM_ID_away", "away_stars_available"]], on=["GAME_ID", "TEAM_ID_away"], how="left")
        # Fill NaN (games where we couldn't determine lineup) with 2 (assume stars played)
        merged["home_stars_available"] = merged["home_stars_available"].fillna(2)
        merged["away_stars_available"] = merged["away_stars_available"].fillna(2)

    merged["target"] = (merged["WL"] == "W").astype(int)

    # Drop columns used only for joining, not for the model
    drop_cols = ["WL", "TEAM_ID_home", "TEAM_ID_away"]
    merged = merged.drop(columns=[c for c in drop_cols if c in merged.columns])

    logger.info("Feature matrix shape: %s", merged.shape)
    assert not merged.empty, "Feature matrix is empty — check GAME_ID matching"

    return merged.reset_index(drop=True)
