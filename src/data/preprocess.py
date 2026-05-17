"""Load NBA games from the unified MongoDB collection and build a feature matrix.

Reads from the `games` collection populated by `fetch_boxscores.py` (live nba_api)
and `import_from_csv.py` (Kaggle historic). Top-level fields are source-agnostic;
embedded boxscore detail (`box_score.team_stats`, `box_score.player_stats`) is
nba_api-only and required for the rolling stat features used today.

Document shape consumed here:
    {
        "_id": "nba_api__0022300001",
        "game_id": "0022300001",
        "date": "2024-12-25",
        "season": "2024-25",
        "home_team": "LAL",
        "away_team": "BOS",
        "home_score": 115,
        "away_score": 110,
        "source": "nba_api",
        "box_score": {
            "team_stats": [away_row, home_row],
            "player_stats": [...]
        }
    }
"""

import logging
from pathlib import Path

import pandas as pd
import pymongo.errors

from src.data.schema import SOURCE_NBA_API
from src.features.engineering import STAT_COLS, build_game_features
from src.features.lineup import build_star_availability
from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

DB_NAME = "nba"
COLLECTION_NAME = "games"
PROCESSED_DIR = Path("data/processed")
OUTPUT_FILE = PROCESSED_DIR / "features.parquet"


def load_team_stats_from_mongo(
    db_name: str = DB_NAME,
    source: str = SOURCE_NBA_API,
) -> pd.DataFrame:
    """Fetch unified game docs and flatten team_stats into one row per team-game.

    Filters to a single source because rolling-stat feature engineering requires
    embedded team_stats — only nba_api docs carry those. Kaggle docs would be
    skipped here (they participate in scaling experiments, not in the ML pipeline).

    IS_HOME is assigned by position: box_score.team_stats[0] = away, [1] = home.

    Returns:
        DataFrame with one row per team-game, including IS_HOME and GAME_DATE.

    Raises:
        pymongo.errors.PyMongoError: On any DB read failure.
    """
    try:
        collection = get_database(db_name)[COLLECTION_NAME]
        docs = list(collection.find(
            {"source": source, "box_score.team_stats": {"$exists": True}},
            {"_id": 0, "game_id": 1, "date": 1, "season": 1, "box_score.team_stats": 1},
        ))
    except pymongo.errors.PyMongoError as e:
        logger.error("MongoDB fetch failed: %s", e)
        raise

    logger.info("Loaded %d documents from %s.%s (source=%s)",
                len(docs), db_name, COLLECTION_NAME, source)

    rows = []
    for doc in docs:
        game_id = doc.get("game_id")
        team_stats = doc.get("box_score", {}).get("team_stats", [])

        if len(team_stats) != 2:
            logger.warning(
                "Game %s has %d team rows (expected 2) — skipping",
                game_id, len(team_stats),
            )
            continue

        for idx, team_row in enumerate(team_stats):
            row = dict(team_row)
            row["GAME_ID"] = game_id
            row["IS_HOME"] = idx == 1  # index 0 = away, index 1 = home
            # Carry top-level date through so we don't have to derive it
            if doc.get("date"):
                row["GAME_DATE"] = doc["date"]
            rows.append(row)

    df = pd.DataFrame(rows)
    logger.info("Flattened team stats: %d rows", len(df))
    return df


def clean(df: pd.DataFrame) -> pd.DataFrame:
    """Validate, normalise column names, and handle missing values.

    Args:
        df: Raw flattened team-game DataFrame from load_team_stats_from_mongo.

    Returns:
        Cleaned DataFrame ready for feature engineering.
    """
    # BoxScoreTraditionalV2 uses "TO" for turnovers — normalise to "TOV"
    if "TO" in df.columns and "TOV" not in df.columns:
        df = df.rename(columns={"TO": "TOV"})

    # Parse GAME_DATE if present; otherwise derive from GAME_ID (not needed for rolling)
    if "GAME_DATE" in df.columns and df["GAME_DATE"].notna().any():
        df["GAME_DATE"] = pd.to_datetime(df["GAME_DATE"])
    else:
        # Fall back: use GAME_ID lexicographic order as a date proxy
        # (NBA game IDs are sequential — higher ID = later game)
        logger.warning("GAME_DATE missing — using GAME_ID sort order as proxy")
        df["GAME_DATE"] = pd.to_datetime("2024-10-22") + pd.to_timedelta(
            df["GAME_ID"].rank(method="dense").astype(int), unit="h"
        )

    # Derive WL from points if not already present
    if "WL" not in df.columns:
        logger.info("WL column missing — deriving from PTS")
        pts_max = df.groupby("GAME_ID")["PTS"].transform("max")
        df["WL"] = df["PTS"].eq(pts_max).map({True: "W", False: "L"})

    df = df[df["WL"].isin(["W", "L"])].copy()

    available_stats = [c for c in STAT_COLS if c in df.columns]
    missing = set(STAT_COLS) - set(available_stats)
    if missing:
        logger.warning("Stat columns not in data: %s — skipped", missing)

    before = len(df)
    df = df.dropna(subset=available_stats, how="all")
    logger.info("Dropped %d all-NaN rows; clean shape: %s", before - len(df), df.shape)

    df[available_stats] = df[available_stats].fillna(0.0)
    return df


def save_team_current_stats(clean_df: pd.DataFrame, window: int, as_of_date: pd.Timestamp | None = None) -> None:
    """Derive and save each team's most recent rolling stats for offline prediction.

    Extracts the last game row per team from the rolling stats computation,
    keeping TEAM_ABBREVIATION and all rolling avg columns. This file is used
    by predict.py so no MongoDB connection is needed at prediction time.

    Args:
        clean_df: Cleaned team-game DataFrame (output of clean()).
        window: Rolling window size — must match the one used for features.parquet.
        as_of_date: Only include games before this date (prevents data leakage).
            Defaults to now (live prediction). Pass a historical date for backtesting.
    """
    if as_of_date is None:
        as_of_date = pd.Timestamp.now()

    from src.features.engineering import STAT_COLS, compute_rolling_team_stats

    parts = [
        compute_rolling_team_stats(group.copy(), window=window)
        for _, group in clean_df.groupby("TEAM_ID")
    ]
    rolled = pd.concat(parts, ignore_index=True)

    avg_cols = [f"{c}_avg{window}" for c in STAT_COLS if c in clean_df.columns]
    blowout_col = f"blowout_rate_avg{window}"
    id_cols = [c for c in ["TEAM_ID", "TEAM_ABBREVIATION", "GAME_DATE"] if c in rolled.columns]
    keep_cols = id_cols + avg_cols + [blowout_col]

    # Most recent game per team = current form
    current = (
        rolled[keep_cols]
        .loc[lambda df: df["GAME_DATE"] < as_of_date]
        .sort_values("GAME_DATE")
        .drop_duplicates(subset=["TEAM_ID"], keep="last")
        .reset_index(drop=True)
    )

    out_path = PROCESSED_DIR / "team_current_stats.parquet"
    current.to_parquet(out_path, index=False)
    logger.info("Saved team current stats → %s  (%d teams)", out_path, len(current))


def run_preprocessing(db_name: str = DB_NAME, window: int = 5) -> pd.DataFrame:
    """Full pipeline: load → clean → feature engineering → save.

    Args:
        db_name: MongoDB database name.
        window: Rolling window size for team form features.

    Returns:
        Feature matrix DataFrame (also saved to data/processed/features.parquet).
    """
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    raw = load_team_stats_from_mongo(db_name)
    clean_df = clean(raw)

    star_availability = build_star_availability(db_name)
    features = build_game_features(clean_df, window=window, star_availability=star_availability)

    features.to_parquet(OUTPUT_FILE, index=False)
    logger.info("Saved → %s  shape=%s", OUTPUT_FILE, features.shape)

    # Side output: latest rolling stats per team (used by predict.py)
    save_team_current_stats(clean_df, window=window)

    return features


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    df = run_preprocessing()
    print(df.head())
    print(f"\nShape: {df.shape}")
    print(f"\nTarget distribution:\n{df['target'].value_counts(normalize=True).round(3)}")
