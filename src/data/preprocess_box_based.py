"""Phase-1.5 preprocessing: Kaggle games (+ team_box) → 28-feature matrix → Parquet.

Extends the Phase-1 pipeline: same Mongo filter and chronological universe, but
each game also carries the aggregate `team_box` counts ingested in Phase 1.5.
Builds two feature blocks and merges them on game_id:

    Phase-1 score features  (18)  — src.features.score_based
    Phase-1.5 box features  (10)  — src.features.box_score_based  (Four Factors)
    ----------------------------------------------------------------------------
    total                   (28)

Output feeds src/models/train_score_based.py unchanged (it discovers feature
columns dynamically), so Phase-1 and Phase-1.5 stay directly comparable.
"""

import logging
from pathlib import Path

import pandas as pd
import pymongo.errors

from src.data.schema import SOURCE_KAGGLE
from src.features.box_score_based import NEEDED_STATS, build_box_score_based_features
from src.features.score_based import build_score_based_features
from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

DB_NAME = "nba"
COLLECTION_NAME = "games"
PROCESSED_DIR = Path("data/processed/box_based")
OUTPUT_FILE = PROCESSED_DIR / "features.parquet"

MIN_SEASON = "2004-05"  # 30-team era; box counts are 100% complete from here


def load_kaggle_games_with_box(db_name: str = DB_NAME) -> pd.DataFrame:
    """Pull filtered Kaggle games with flattened team_box counts.

    Same filter chain as Phase-1 preprocessing (kaggle_historic, season >= 2004-05,
    regular season game_id ^002, non-null date), plus the `team_box` sub-document
    flattened into home_/away_<stat> columns for the stats this pipeline needs.

    Args:
        db_name: MongoDB database name.

    Returns:
        DataFrame with game_id, date, season, home_team, away_team, home_score,
        away_score and home_/away_ box counts. Sorted by (date, game_id).

    Raises:
        pymongo.errors.PyMongoError: On Mongo failure.
        RuntimeError: If no documents match the filter.
    """
    projection = {
        "_id": 0,
        "game_id": 1,
        "date": 1,
        "season": 1,
        "home_team": 1,
        "away_team": 1,
        "home_score": 1,
        "away_score": 1,
        "team_box": 1,
    }
    try:
        coll = get_database(db_name)[COLLECTION_NAME]
        cursor = coll.find(
            {
                "source": SOURCE_KAGGLE,
                "season": {"$gte": MIN_SEASON},
                "game_id": {"$regex": "^002"},
                "date": {"$ne": None},
            },
            projection,
        )
        docs = list(cursor)
    except pymongo.errors.PyMongoError as e:
        logger.error("Mongo fetch failed: %s", e)
        raise

    if not docs:
        raise RuntimeError(
            "No documents matched the Phase-1.5 filter — check Mongo state"
        )

    # Flatten team_box into home_/away_<stat> columns.
    for d in docs:
        box = d.pop("team_box", None) or {}
        home_box, away_box = box.get("home", {}), box.get("away", {})
        for stat in NEEDED_STATS:
            d[f"home_{stat}"] = home_box.get(stat)
            d[f"away_{stat}"] = away_box.get(stat)

    df = pd.DataFrame(docs)
    df["date"] = pd.to_datetime(df["date"])
    df = df.sort_values(["date", "game_id"]).reset_index(drop=True)
    logger.info(
        "Loaded %d games | seasons %s … %s",
        len(df),
        df["season"].min(),
        df["season"].max(),
    )
    return df


def _drop_incomplete_box(df: pd.DataFrame) -> pd.DataFrame:
    """Drop games missing any needed box stat; log how many (expect 0 for 2004+)."""
    box_cols = [f"{side}_{stat}" for side in ("home", "away") for stat in NEEDED_STATS]
    before = len(df)
    clean = df.dropna(subset=box_cols).reset_index(drop=True)
    dropped = before - len(clean)
    if dropped:
        logger.warning("Dropped %d/%d games with incomplete team_box", dropped, before)
    else:
        logger.info("All %d games have complete team_box counts", before)
    return clean


def run() -> pd.DataFrame:
    """End-to-end Phase-1.5 preprocessing → 28-feature Parquet."""
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    games = load_kaggle_games_with_box()
    games = _drop_incomplete_box(games)
    n = len(games)

    score_feats = build_score_based_features(games)  # 18 features + meta + target
    box_feats = build_box_score_based_features(games)  # game_id + 10 features

    features = score_feats.merge(
        box_feats, on="game_id", how="inner", validate="one_to_one"
    )
    assert len(features) == n, f"Merge changed row count: {len(features)} != {n}"

    n_feature_cols = features.shape[1] - 4  # minus game_id, game_date, season, target
    logger.info(
        "Merged feature matrix: %s (%d features)", features.shape, n_feature_cols
    )
    assert n_feature_cols == 28, f"Expected 28 features, got {n_feature_cols}"

    features.to_parquet(OUTPUT_FILE, index=False)
    logger.info("Wrote %s  shape=%s", OUTPUT_FILE, features.shape)
    return features


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    df = run()
    print(f"\nShape: {df.shape}")
    print(f"\nColumns:\n{list(df.columns)}")
    print(
        f"\nTarget distribution (home win rate):\n{df['target'].value_counts(normalize=True).round(3)}"
    )
    print(
        f"\nBox-feature describe:\n{df.filter(regex='roll_(efg|tov|oreb|ft)').describe().round(3).T}"
    )
