"""Incremental nba_api fetch — the velocity pillar.

Designed to be triggered periodically (cron / launchd / GitHub Actions).
Pulls only games newer than the last seen date in the `games` collection,
so even daily runs stay quick and respectful of nba_api rate limits.

Default behaviour:
- Fetch only the current season (or the season passed via --season).
- Determine the cutoff date from the latest stored nba_api game in that season.
  If none exists, fall back to the season's calendrical start (October 1).
- Skip games already in the DB (composite _id makes this an O(1) check per game).

Usage:
    python -m src.data.scheduled_update [--season 2024-25] [--days N]
"""

import argparse
import logging
from datetime import datetime, timedelta

import pandas as pd
import pymongo.errors

from src.data.fetch_boxscores import (
    ensure_indexes,
    fetch_game_ids,
    get_existing_game_ids,
    load_box_scores_to_mongo,
)
from src.data.schema import SOURCE_NBA_API
from src.utils.api_call_log import ensure_indexes as ensure_log_indexes
from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

DB_NAME = "nba"
COLLECTION_NAME = "games"


def _current_season() -> str:
    """Return the season label that today's date most likely belongs to.

    NBA season runs Oct → June; if we're between July and September, the most
    recently completed season is still the relevant target.
    """
    today = datetime.utcnow()
    if today.month >= 10:
        start_year = today.year
    elif today.month <= 6:
        start_year = today.year - 1
    else:
        start_year = today.year - 1
    return f"{start_year}-{(start_year + 1) % 100:02d}"


def _latest_stored_date(season: str, db_name: str = DB_NAME) -> datetime | None:
    """Find the most recent game date already in the unified collection for a season.

    Returns None if the season has no games yet — caller falls back to the
    calendrical season start.
    """
    try:
        coll = get_database(db_name)[COLLECTION_NAME]
        cursor = (
            coll.find(
                {"source": SOURCE_NBA_API, "season": season, "date": {"$ne": None}},
                {"_id": 0, "date": 1},
            )
            .sort("date", -1)
            .limit(1)
        )
        for doc in cursor:
            return pd.to_datetime(doc["date"]).to_pydatetime()
    except pymongo.errors.PyMongoError as e:
        logger.warning("Could not query latest stored date: %s", e)
    return None


def run_incremental(
    season: str | None = None,
    days_lookback: int | None = None,
) -> dict[str, int]:
    """Fetch only games more recent than what's already stored.

    Args:
        season:        Season to scan (default: current).
        days_lookback: Override — fetch games from the last N days regardless
                       of stored cutoff. Useful for catch-up runs.

    Returns:
        Counts dict from load_box_scores_to_mongo.
    """
    season = season or _current_season()
    ensure_indexes()
    ensure_log_indexes()

    if days_lookback is not None:
        cutoff = datetime.utcnow() - timedelta(days=days_lookback)
        logger.info("Lookback override: fetching games on/after %s",
                    cutoff.date().isoformat())
    else:
        cutoff = _latest_stored_date(season)
        if cutoff is None:
            cutoff = datetime(int(season[:4]), 10, 1)  # season opener fallback
            logger.info("No prior games for %s — starting from %s",
                        season, cutoff.date().isoformat())
        else:
            logger.info("Latest stored game for %s: %s",
                        season, cutoff.date().isoformat())

    # Pull the full season's id-to-date map; filter by date locally so the
    # nba_api side stays simple (TeamGameLog has no date-range filter).
    id_to_date = fetch_game_ids(season)
    fresh = {
        gid: d for gid, d in id_to_date.items()
        if d is not None and pd.to_datetime(d) >= pd.Timestamp(cutoff)
    }
    logger.info("Filtered to %d games on/after %s (of %d total)",
                len(fresh), cutoff.date().isoformat(), len(id_to_date))

    existing_ids = get_existing_game_ids()
    counts = load_box_scores_to_mongo(season, fresh, existing_ids)
    logger.info(
        "Incremental run done — inserted=%d updated=%d skipped=%d failed=%d",
        **counts,
    )
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--season", default=None,
                        help="Season label like '2024-25' (default: current)")
    parser.add_argument("--days", type=int, default=None,
                        help="Override: fetch last N days regardless of DB state")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    )
    run_incremental(season=args.season, days_lookback=args.days)


if __name__ == "__main__":
    main()
