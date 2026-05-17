"""One-time migration: legacy `box_scores` collection → unified `games` collection.

Reads each existing document from `box_scores`, derives the top-level fields
(home/away team & score, season) from the embedded `team_stats`, and inserts
a unified-schema document into `games` with `source = "nba_api"` and a
composite `_id`.

Non-destructive: the legacy collection is left untouched. Re-running the script
is safe — it upserts on the composite `_id`.

Note on `date`: BoxScoreTraditionalV2 does not return a per-game date, so for
migrated documents `date` is set to None. Going forward, `fetch_boxscores.py`
captures the date from `TeamGameLog`. A backfill script for legacy dates is
deferred until needed for the seminar visuals.

Usage:
    python -m src.data.migrate_to_unified_schema [--dry-run]
"""

import argparse
import logging
from typing import Any

import pymongo.errors
from pymongo import UpdateOne

from src.data.schema import (
    SOURCE_NBA_API,
    build_unified_document,
    derive_season_from_game_id,
    make_composite_id,
)
from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

DB_NAME = "nba"
LEGACY_COLLECTION = "box_scores"
TARGET_COLLECTION = "games"

BATCH_SIZE = 100


def _extract_team_meta(team_stats: list[dict[str, Any]]) -> dict[str, Any] | None:
    """Pull home/away team abbreviations and final scores from the embedded list.

    BoxScoreTraditionalV2 returns team_stats[0] = AWAY, team_stats[1] = HOME.
    Returns None if the structure is malformed so the caller can skip the doc.
    """
    if len(team_stats) != 2:
        return None
    away, home = team_stats[0], team_stats[1]
    try:
        return {
            "home_team": str(home["TEAM_ABBREVIATION"]),
            "away_team": str(away["TEAM_ABBREVIATION"]),
            "home_score": int(home["PTS"]),
            "away_score": int(away["PTS"]),
        }
    except (KeyError, TypeError, ValueError):
        return None


def _build_migrated_doc(legacy_doc: dict[str, Any]) -> dict[str, Any] | None:
    """Convert one legacy document into a unified-schema document.

    Returns None if the legacy document cannot be migrated (malformed team_stats,
    missing game_id) — caller logs and skips.
    """
    game_id = legacy_doc.get("game_id")
    if not game_id:
        return None

    team_stats: list[dict[str, Any]] = legacy_doc.get("team_stats", [])
    meta = _extract_team_meta(team_stats)
    if meta is None:
        return None

    try:
        season = derive_season_from_game_id(game_id)
    except ValueError:
        # Non-standard game_id: skip rather than guess wrong
        return None

    return build_unified_document(
        game_id=game_id,
        date=None,  # legacy docs lack per-game dates; backfill later if needed
        season=season,
        source=SOURCE_NBA_API,
        box_score={
            "team_stats": team_stats,
            "player_stats": legacy_doc.get("player_stats", []),
        },
        **meta,
    )


def _ensure_target_indexes(db_name: str = DB_NAME) -> None:
    """Create indexes on the target collection — composite _id is unique by design."""
    try:
        coll = get_database(db_name)[TARGET_COLLECTION]
        coll.create_index([("source", 1), ("game_id", 1)], background=True)
        coll.create_index("season", background=True)
        coll.create_index("date", background=True)
        logger.info("Ensured indexes on %s.%s", db_name, TARGET_COLLECTION)
    except pymongo.errors.PyMongoError as e:
        logger.warning("Could not create indexes on %s: %s", TARGET_COLLECTION, e)


def migrate(dry_run: bool = False, db_name: str = DB_NAME) -> dict[str, int]:
    """Stream legacy docs into the unified collection in upsert batches.

    Args:
        dry_run: If True, transform but do not write to MongoDB.
        db_name: Source/target database name.

    Returns:
        Counts dict with `read`, `migrated`, `skipped`, `failed`.
    """
    db = get_database(db_name)
    legacy = db[LEGACY_COLLECTION]
    target = db[TARGET_COLLECTION]

    if not dry_run:
        _ensure_target_indexes(db_name)

    counts = {"read": 0, "migrated": 0, "skipped": 0, "failed": 0}
    buffer: list[UpdateOne] = []

    for legacy_doc in legacy.find({}):
        counts["read"] += 1
        new_doc = _build_migrated_doc(legacy_doc)
        if new_doc is None:
            counts["skipped"] += 1
            logger.warning("Skipping malformed legacy doc game_id=%s", legacy_doc.get("game_id"))
            continue

        buffer.append(
            UpdateOne({"_id": new_doc["_id"]}, {"$set": new_doc}, upsert=True)
        )

        if len(buffer) >= BATCH_SIZE:
            counts["migrated"] += _flush(target, buffer, dry_run, counts)

    counts["migrated"] += _flush(target, buffer, dry_run, counts)
    return counts


def _flush(
    target: Any,
    buffer: list[UpdateOne],
    dry_run: bool,
    counts: dict[str, int],
) -> int:
    """Execute one bulk upsert; tolerate partial failures, return migrated count."""
    if not buffer:
        return 0

    if dry_run:
        n = len(buffer)
        logger.info("[dry-run] Would upsert %d docs", n)
        buffer.clear()
        return n

    try:
        result = target.bulk_write(buffer, ordered=False)
        n = result.upserted_count + result.modified_count
        logger.info(
            "Bulk upsert: upserted=%d modified=%d (batch=%d)",
            result.upserted_count, result.modified_count, len(buffer),
        )
    except pymongo.errors.BulkWriteError as bwe:
        details = bwe.details or {}
        upserted = len(details.get("upserted", []))
        modified = details.get("nModified", 0)
        write_errors = len(details.get("writeErrors", []))
        counts["failed"] += write_errors
        n = upserted + modified
        logger.error(
            "BulkWriteError: upserted=%d modified=%d errors=%d",
            upserted, modified, write_errors,
        )
    except pymongo.errors.PyMongoError as e:
        counts["failed"] += len(buffer)
        n = 0
        logger.error("Bulk upsert failed entirely: %s", e)
    finally:
        buffer.clear()
    return n


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true",
                        help="Transform docs but do not write to MongoDB")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    )

    logger.info("Migrating %s → %s (dry_run=%s)",
                LEGACY_COLLECTION, TARGET_COLLECTION, args.dry_run)
    counts = migrate(dry_run=args.dry_run)
    logger.info(
        "Done — read=%d migrated=%d skipped=%d failed=%d",
        counts["read"], counts["migrated"], counts["skipped"], counts["failed"],
    )


if __name__ == "__main__":
    main()
