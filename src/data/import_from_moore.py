"""Import the Eoin Moore "Historical NBA Data" dataset into MongoDB.

This is the **third** source feeding the unified `games` collection. Its role is
recency: Walsh (`kaggle_historic`) ends at season 2022-23, while Moore is updated
through the current season — so this adapter is scoped to **2023-24 onward**,
leaving everything earlier to Walsh (no overlap, no double-counting).

Source file
-----------
`TeamStatistics.csv` — long format, one row per (team, game). Each game therefore
appears as two rows distinguished by the `home` flag; we pivot them into one
unified document carrying `team_box.{home,away}` (the same 14 aggregate counts
the Walsh import stores, under identical keys, so the Phase-1.5 feature builder
works unchanged on Moore docs).

Scope filter
------------
Games are kept by **gameId type-code** (the 3rd digit of the zero-padded 10-char
id), not by the free-text `gameType` label:

    type-code 2  -> Regular Season  (includes in-season "NBA Cup" group games,
                    which the text label splits out but which count as regular
                    season and carry 002… ids)
    type-code 4  -> Playoffs

Everything else (preseason 1, all-star 3, play-in 5, cup-final 6) is dropped.
This is exactly "Regular Season + Playoffs" and matches the `^002`/`^004` filter
the inference path already uses. The data is imported unfiltered by phase beyond
that — downstream code decides what to train/infer on.

Team mapping
------------
Moore encodes teams as numeric `teamId`. `TeamHistories.csv` maps id -> abbrev,
but the abbreviation is era-specific (one id has many rows) and carries trailing
whitespace; we take the active-NBA-era row and strip it. One value diverges from
the canonical NBA/Walsh abbreviation — San Antonio "SAN" -> "SAS" — overridden so
the same franchise has one abbreviation across all three sources.

Idempotent: re-running upserts on the composite `_id = "kaggle_moore__{gid}"`.
Walsh and nba_api documents are never touched (different `_id` prefix).

Usage:
    python -m src.data.import_from_moore [--input-dir data/kaggle_raw/moore]
        [--min-season 2023-24] [--limit N] [--dry-run]
"""

import argparse
import logging
from pathlib import Path
from typing import Any, Iterator

import pandas as pd
import pymongo.errors
from pymongo import UpdateOne

from src.data.schema import SOURCE_MOORE, build_unified_document
from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

DB_NAME = "nba"
COLLECTION_NAME = "games"
BATCH_SIZE = 500
READ_CHUNK_SIZE = 20000

DEFAULT_INPUT_DIR = Path("data/kaggle_raw/moore")
TEAM_STATS_FILE = "TeamStatistics.csv"
TEAM_HISTORIES_FILE = "TeamHistories.csv"

DEFAULT_MIN_SEASON = "2023-24"  # Walsh covers everything earlier
KEEP_TYPE_CODES = frozenset({"2", "4"})  # regular season + playoffs

# Moore TeamStatistics column -> unified box-stat key. Identical keys to the
# Walsh import so src/features/box_score_based.py consumes both sources alike.
BOX_MAP: dict[str, str] = {
    "fieldGoalsMade": "fgm", "fieldGoalsAttempted": "fga",
    "threePointersMade": "fg3m", "threePointersAttempted": "fg3a",
    "freeThrowsMade": "ftm", "freeThrowsAttempted": "fta",
    "reboundsOffensive": "oreb", "reboundsDefensive": "dreb", "reboundsTotal": "reb",
    "assists": "ast", "steals": "stl", "blocks": "blk",
    "turnovers": "tov", "foulsPersonal": "pf",
}

# Moore TeamHistories labels San Antonio "SAN"; canonical NBA/Walsh is "SAS".
ABBREV_OVERRIDES: dict[str, str] = {"SAN": "SAS"}

USECOLS = ["gameId", "gameDate", "teamId", "home", "teamScore"] + list(BOX_MAP)


# ---------------------------------------------------------------------------
# Mapping + transform helpers
# ---------------------------------------------------------------------------
def load_team_id_to_abbrev(input_dir: Path) -> dict[int, str]:
    """Build active-NBA-era teamId -> canonical abbreviation, overrides applied.

    Args:
        input_dir: Moore dataset directory containing TeamHistories.csv.

    Returns:
        Mapping from numeric teamId to a 3-letter abbreviation.
    """
    th = pd.read_csv(input_dir / TEAM_HISTORIES_FILE)
    th["teamAbbrev"] = th["teamAbbrev"].str.strip()
    nba = th[(th["league"] == "NBA") & (th["seasonActiveTill"] >= 2100)]
    mapping = dict(zip(nba["teamId"], nba["teamAbbrev"]))
    return {tid: ABBREV_OVERRIDES.get(ab, ab) for tid, ab in mapping.items()}


def _normalise_game_id(raw: Any) -> str:
    """Zero-pad Moore's int-stored gameId to the canonical 10-char NBA form."""
    s = str(raw).strip()
    return s.zfill(10) if s.isdigit() and len(s) < 10 else s


def _season_from_date(d: pd.Timestamp) -> str:
    """NBA season label for a date (month >= August => season starts that year)."""
    start = d.year if d.month >= 8 else d.year - 1
    return f"{start}-{(start + 1) % 100:02d}"


def _team_box_from_row(row: pd.Series) -> dict[str, float]:
    """Pull the 14 box-score counts from one TeamStatistics row."""
    return {key: float(row[src]) for src, key in BOX_MAP.items()}


def _game_to_document(
    gid: str,
    home_row: pd.Series,
    away_row: pd.Series,
    id2abbrev: dict[int, str],
) -> dict[str, Any] | None:
    """Build one unified document from a game's home + away TeamStatistics rows."""
    home_team = id2abbrev.get(home_row["teamId"])
    away_team = id2abbrev.get(away_row["teamId"])
    if not home_team or not away_team:
        logger.warning("Skip %s — unmapped teamId(s): %s / %s",
                       gid, home_row["teamId"], away_row["teamId"])
        return None
    if pd.isna(home_row["teamScore"]) or pd.isna(away_row["teamScore"]):
        return None

    date = pd.to_datetime(home_row["gameDate"])
    team_box = {
        "home": _team_box_from_row(home_row),
        "away": _team_box_from_row(away_row),
    }
    return build_unified_document(
        game_id=gid,
        date=date.strftime("%Y-%m-%d"),
        season=_season_from_date(date),
        home_team=home_team,
        away_team=away_team,
        home_score=int(home_row["teamScore"]),
        away_score=int(away_row["teamScore"]),
        source=SOURCE_MOORE,
        extra={"team_box": team_box},
    )


# ---------------------------------------------------------------------------
# Extract — stream TeamStatistics, regroup the split rows of each game
# ---------------------------------------------------------------------------
def _iter_documents(
    input_dir: Path, min_season: str, id2abbrev: dict[int, str]
) -> Iterator[dict[str, Any]]:
    """Yield unified documents from TeamStatistics, filtered to scope.

    Streams the CSV in chunks but buffers by gameId across chunk boundaries so a
    game whose two rows straddle a chunk edge is still paired correctly.
    """
    pending: dict[str, list[pd.Series]] = {}
    path = input_dir / TEAM_STATS_FILE

    for chunk in pd.read_csv(
        path, usecols=USECOLS, dtype={"gameId": str},
        chunksize=READ_CHUNK_SIZE, low_memory=False,
    ):
        chunk["gid"] = chunk["gameId"].map(_normalise_game_id)
        chunk = chunk[chunk["gid"].str[2].isin(KEEP_TYPE_CODES)]
        chunk["d"] = pd.to_datetime(chunk["gameDate"], errors="coerce")
        chunk = chunk[chunk["d"].notna()]
        chunk = chunk[chunk["d"].map(_season_from_date) >= min_season]

        for row in chunk.itertuples(index=False):
            s = pd.Series(row._asdict())
            pending.setdefault(s["gid"], []).append(s)
            rows = pending[s["gid"]]
            if len(rows) == 2:
                home = [r for r in rows if r["home"] == 1]
                away = [r for r in rows if r["home"] == 0]
                if len(home) == 1 and len(away) == 1:
                    doc = _game_to_document(s["gid"], home[0], away[0], id2abbrev)
                    if doc is not None:
                        yield doc
                else:
                    logger.warning("Skip %s — home flag not 1/1: %s",
                                   s["gid"], [r["home"] for r in rows])
                del pending[s["gid"]]

    if pending:
        logger.warning("%d games left unpaired (only one row seen): %s",
                       len(pending), list(pending)[:5])


# ---------------------------------------------------------------------------
# Load — bulk upsert (same pattern as import_from_kaggle)
# ---------------------------------------------------------------------------
def _ensure_indexes(db_name: str) -> None:
    try:
        coll = get_database(db_name)[COLLECTION_NAME]
        coll.create_index([("source", 1), ("game_id", 1)], background=True)
        coll.create_index("season", background=True)
        coll.create_index("date", background=True)
        logger.info("Ensured indexes on %s.%s", db_name, COLLECTION_NAME)
    except pymongo.errors.PyMongoError as e:
        logger.warning("Could not create indexes: %s", e)


def _flush(target: Any, buffer: list[UpdateOne], counts: dict[str, int]) -> None:
    if not buffer:
        return
    try:
        result = target.bulk_write(buffer, ordered=False)
        counts["inserted"] += result.upserted_count
        counts["updated"] += result.modified_count
        logger.info("Bulk upsert: upserted=%d modified=%d (batch=%d)",
                    result.upserted_count, result.modified_count, len(buffer))
    except pymongo.errors.BulkWriteError as bwe:
        details = bwe.details or {}
        counts["inserted"] += len(details.get("upserted", []))
        counts["updated"] += details.get("nModified", 0)
        counts["failed"] += len(details.get("writeErrors", []))
        logger.error("BulkWriteError: errors=%d", len(details.get("writeErrors", [])))
    except pymongo.errors.PyMongoError as e:
        counts["failed"] += len(buffer)
        logger.error("Bulk upsert failed entirely: %s", e)
    finally:
        buffer.clear()


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def import_moore(
    input_dir: Path = DEFAULT_INPUT_DIR,
    min_season: str = DEFAULT_MIN_SEASON,
    limit: int | None = None,
    dry_run: bool = False,
    db_name: str = DB_NAME,
) -> dict[str, int]:
    """Stream Moore TeamStatistics and upsert unified documents into `games`.

    Args:
        input_dir:  Moore dataset directory (TeamStatistics.csv, TeamHistories.csv).
        min_season: Lowest season to import (inclusive), "YYYY-YY". Defaults to
            2023-24 so Walsh keeps everything earlier.
        limit:      Optional cap on documents built (smoke testing).
        dry_run:    Build documents but do not write to MongoDB.
        db_name:    Target database.

    Returns:
        Counts dict with keys `built`, `inserted`, `updated`, `failed`.
    """
    ts_path = input_dir / TEAM_STATS_FILE
    if not ts_path.exists():
        raise FileNotFoundError(f"{ts_path} not found")

    id2abbrev = load_team_id_to_abbrev(input_dir)
    logger.info("Mapped %d active NBA teamIds", len(id2abbrev))

    if not dry_run:
        _ensure_indexes(db_name)
    target = get_database(db_name)[COLLECTION_NAME] if not dry_run else None

    counts = {"built": 0, "inserted": 0, "updated": 0, "failed": 0}
    buffer: list[UpdateOne] = []

    for doc in _iter_documents(input_dir, min_season, id2abbrev):
        counts["built"] += 1
        buffer.append(UpdateOne({"_id": doc["_id"]}, {"$set": doc}, upsert=True))
        if len(buffer) >= BATCH_SIZE:
            if dry_run:
                logger.info("[dry-run] Would flush batch of %d", len(buffer))
                buffer.clear()
            else:
                _flush(target, buffer, counts)
        if limit is not None and counts["built"] >= limit:
            break

    if dry_run:
        logger.info("[dry-run] Would flush final batch of %d", len(buffer))
        buffer.clear()
    else:
        _flush(target, buffer, counts)

    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--min-season", default=DEFAULT_MIN_SEASON)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    )
    logger.info("Importing Moore from %s (min_season=%s, dry_run=%s, limit=%s)",
                args.input_dir, args.min_season, args.dry_run, args.limit)
    counts = import_moore(
        input_dir=args.input_dir, min_season=args.min_season,
        limit=args.limit, dry_run=args.dry_run,
    )
    logger.info("Done — built=%d inserted=%d updated=%d failed=%d",
                counts["built"], counts["inserted"],
                counts["updated"], counts["failed"])


if __name__ == "__main__":
    main()
