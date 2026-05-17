"""Phase-1 preprocessing: load Kaggle games from Mongo → score-based features → Parquet.

Restricts to Regular-Season Kaggle games from the 2004-05 season onward
(30-team league era, stationary data-generating process). Output feeds
src/models/train_score_based.py.
"""

import logging
from pathlib import Path

import pandas as pd
import pymongo.errors

from src.data.schema import SOURCE_KAGGLE
from src.features.score_based import build_score_based_features
from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

DB_NAME = "nba"
COLLECTION_NAME = "games"
PROCESSED_DIR = Path("data/processed/score_based")
OUTPUT_FILE = PROCESSED_DIR / "features.parquet"

MIN_SEASON = "2004-05"  # 30-team era; lex compare on "YYYY-YY" works here


def load_kaggle_games(db_name: str = DB_NAME) -> pd.DataFrame:
    """Pull filtered Kaggle game documents into a flat DataFrame.

    Filter chain (Mongo-side, in this order):
        1. source == kaggle_historic
        2. season >= 2004-05  (lex compare on YYYY-YY)
        3. game_id starts with "002"  (Regular Season; excludes preseason 001,
           playoffs 004, and the 003 All-Star anomalies)
        4. date is not null

    Args:
        db_name: MongoDB database name.

    Returns:
        DataFrame with columns game_id, date, season, home_team, away_team,
        home_score, away_score. Sorted by date ascending.
    """
    try:
        coll = get_database(db_name)[COLLECTION_NAME]
        cursor = coll.find(
            {
                "source": SOURCE_KAGGLE,
                "season": {"$gte": MIN_SEASON},
                "game_id": {"$regex": "^002"},
                "date": {"$ne": None},
            },
            {
                "_id": 0,
                "game_id": 1, "date": 1, "season": 1,
                "home_team": 1, "away_team": 1,
                "home_score": 1, "away_score": 1,
            },
        )
        docs = list(cursor)
    except pymongo.errors.PyMongoError as e:
        logger.error("Mongo fetch failed: %s", e)
        raise

    df = pd.DataFrame(docs)
    if df.empty:
        raise RuntimeError("No documents matched the Phase-1 filter — check Mongo state")

    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["date", "game_id"]).reset_index(drop=True)
    logger.info(
        "Loaded %d games | seasons %s … %s | dates %s … %s",
        len(df), df["season"].min(), df["season"].max(),
        df["date"].min().date(), df["date"].max().date(),
    )
    return df


def run() -> pd.DataFrame:
    """End-to-end Phase-1 preprocessing."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    games = load_kaggle_games()
    before = len(games)
    features = build_score_based_features(games)
    assert len(features) == before, "Feature pivot lost rows"

    features.to_parquet(OUTPUT_FILE, index=False)
    logger.info("Wrote %s  shape=%s", OUTPUT_FILE, features.shape)
    return features


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    df = run()
    print(f"\nShape: {df.shape}")
    print(f"\nSeason coverage:\n{df['season'].value_counts().sort_index().tail(20)}")
    print(f"\nTarget distribution (home win rate):\n{df['target'].value_counts(normalize=True).round(3)}")
    print(f"\nFirst 5 rows:\n{df.head()}")
