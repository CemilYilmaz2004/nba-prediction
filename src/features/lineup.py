"""Star player availability features.

Problem this solves:
    If Giannis sits out 2 games for load management, his team's rolling stats
    are artificially deflated. The next game he plays, the model predicts a
    weaker team than reality. This module detects absences and adds a
    'stars_available' count as a feature.

Approach:
    1. Identify each team's top-N scorers by season PPG from the stored player_stats
    2. For each game, count how many of those stars appeared in the box score (MIN > 0)
    3. Return (GAME_ID, TEAM_ID, stars_available) — this is the CURRENT game's lineup,
       NOT the rolling average, because lineup is known before tip-off.

Note on data leakage:
    Star availability for game G uses player participation *in game G*.
    In production, you'd get this from the injury report published ~1h before tip-off.
    For historical backtesting this is fine — we know who played.
"""

import logging

import pandas as pd
import pymongo.errors

from src.data.schema import SOURCE_NBA_API
from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

DB_NAME = "nba"
COLLECTION_NAME = "games"

# How many top scorers per team to track
N_STARS = 2

# Minimum season PPG to be considered a "star" (avoids tracking bench players)
MIN_STAR_PPG = 15.0


def load_player_stats_from_mongo(
    db_name: str = DB_NAME,
    source: str = SOURCE_NBA_API,
) -> pd.DataFrame:
    """Load and flatten player_stats from all game documents.

    Filters to nba_api source — Kaggle docs lack embedded player-level stats.

    Returns:
        DataFrame with one row per player-game. Contains at minimum:
        GAME_ID, TEAM_ID, PLAYER_ID, PLAYER_NAME, MIN, PTS.
    """
    try:
        collection = get_database(db_name)[COLLECTION_NAME]
        docs = list(collection.find(
            {"source": source, "box_score.player_stats": {"$exists": True}},
            {"_id": 0, "game_id": 1, "box_score.player_stats": 1},
        ))
    except pymongo.errors.PyMongoError as e:
        logger.error("MongoDB fetch failed: %s", e)
        raise

    rows = []
    for doc in docs:
        game_id = doc.get("game_id")
        for player_row in doc.get("box_score", {}).get("player_stats", []):
            player_row["GAME_ID"] = game_id
            rows.append(player_row)

    df = pd.DataFrame(rows)
    logger.info("Loaded %d player-game rows from MongoDB", len(df))
    return df


def _parse_minutes(min_str: pd.Series) -> pd.Series:
    """Convert MIN column (e.g. '32:14' or NaN) to float minutes played.

    Args:
        min_str: Series of minute strings from BoxScoreTraditionalV2.

    Returns:
        Series of float values (0.0 for DNP/null).
    """
    def _convert(val: str | float) -> float:
        if pd.isna(val) or val == "":
            return 0.0
        try:
            parts = str(val).split(":")
            return float(parts[0]) + float(parts[1]) / 60 if len(parts) == 2 else float(parts[0])
        except (ValueError, IndexError):
            return 0.0

    return min_str.apply(_convert)


def identify_team_stars(
    player_df: pd.DataFrame, n_stars: int = N_STARS, min_ppg: float = MIN_STAR_PPG
) -> pd.DataFrame:
    """Identify the top-N scorers per team across all stored games.

    Args:
        player_df: Flattened player-game DataFrame (from load_player_stats_from_mongo).
        n_stars: How many top scorers per team to track.
        min_ppg: Minimum average PPG to qualify as a star.

    Returns:
        DataFrame with columns TEAM_ID, PLAYER_ID — one row per star player.
    """
    player_df = player_df.copy()
    player_df["MIN_float"] = _parse_minutes(player_df["MIN"])

    # Only count games where the player actually played (not DNP rows)
    active = player_df[player_df["MIN_float"] > 0].copy()

    season_ppg = (
        active
        .groupby(["TEAM_ID", "PLAYER_ID"])["PTS"]
        .agg(ppg="mean", games_played="count")
        .reset_index()
    )

    # Require at least 10 games to avoid small-sample outliers
    season_ppg = season_ppg[season_ppg["games_played"] >= 10]
    season_ppg = season_ppg[season_ppg["ppg"] >= min_ppg]

    # Top-N per team by PPG
    stars = (
        season_ppg
        .sort_values("ppg", ascending=False)
        .groupby("TEAM_ID")
        .head(n_stars)
        [["TEAM_ID", "PLAYER_ID"]]
        .reset_index(drop=True)
    )

    star_count = stars.groupby("TEAM_ID").size()
    logger.info(
        "Identified stars: %d teams with ≥1 star, %d total star-player records",
        len(star_count),
        len(stars),
    )
    return stars


def compute_star_availability(
    player_df: pd.DataFrame,
    stars: pd.DataFrame,
) -> pd.DataFrame:
    """For each game, count how many of a team's stars appeared in the box score.

    A star "appeared" if their MIN > 0 (they got court time).
    Missing from the box score entirely = DNP / did not travel / load management.

    Args:
        player_df: Flattened player-game DataFrame.
        stars: Output of identify_team_stars — (TEAM_ID, PLAYER_ID) pairs.

    Returns:
        DataFrame with columns GAME_ID, TEAM_ID, stars_available (int 0..N_STARS).
    """
    player_df = player_df.copy()
    player_df["MIN_float"] = _parse_minutes(player_df["MIN"])
    player_df["played"] = (player_df["MIN_float"] > 0).astype(int)

    # Only look at star players
    star_games = player_df.merge(stars, on=["TEAM_ID", "PLAYER_ID"], how="inner")

    availability = (
        star_games
        .groupby(["GAME_ID", "TEAM_ID"])["played"]
        .sum()
        .reset_index()
        .rename(columns={"played": "stars_available"})
    )

    # Games where no star appears at all (e.g. both sat out) → 0
    # The merge in build_game_features fills remaining NaN with N_STARS (assume played)
    logger.info(
        "Star availability computed: %d game-team records",
        len(availability),
    )

    low_availability = availability[availability["stars_available"] < N_STARS]
    logger.info(
        "%d game-team records with fewer than %d stars available (load management / injury)",
        len(low_availability),
        N_STARS,
    )

    return availability


def build_star_availability(db_name: str = DB_NAME) -> pd.DataFrame:
    """Full pipeline: load player stats → identify stars → compute per-game availability.

    Args:
        db_name: MongoDB database name.

    Returns:
        DataFrame with GAME_ID, TEAM_ID, stars_available.
    """
    player_df = load_player_stats_from_mongo(db_name)
    stars = identify_team_stars(player_df)
    availability = compute_star_availability(player_df, stars)
    return availability
