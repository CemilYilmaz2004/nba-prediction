"""Import the Kaggle NBA Database (Wyatt Walsh) into MongoDB.

This is the second source feeding the unified `games` collection — the volume
pillar of the seminar. Documents are inserted with `source = "kaggle_historic"`
and a composite `_id` so they coexist with nba_api docs for the same game.

The adapter supports two input formats:

- **SQLite** (`*.sqlite`): primary form of the dataset on Kaggle. The script
  reads the `game` table directly via a cursor and streams rows in chunks.
- **CSV** (`*.csv`): pandas-chunked reader, useful for the smaller CSV dumps
  of the same dataset.

Scope:
- Only the game-level table (final scores, teams, dates, season type).
  Sufficient for the scaling study and ML training volume.
- Player- and play-by-play tables are intentionally not imported: they explode
  the document count past Atlas free-tier (512 MB) without adding to the story.

Idempotent: re-running the script upserts on the composite `_id`. Running it
twice on the same source is a no-op for inserted/modified counts after the
first pass.

Usage:
    python -m src.data.import_from_kaggle --input data/kaggle_raw/nba.sqlite [--limit N] [--dry-run]
    python -m src.data.import_from_kaggle --input data/raw/kaggle/game.csv [--limit N] [--dry-run]
"""

import argparse
import logging
import sqlite3
from pathlib import Path
from typing import Any, Iterator

import pandas as pd
import pymongo.errors
from pymongo import UpdateOne

from src.data.schema import SOURCE_KAGGLE, build_unified_document
from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

DB_NAME = "nba"
COLLECTION_NAME = "games"

BATCH_SIZE = 500
READ_CHUNK_SIZE = 2000

# Table candidates for the SQLite path (first match wins).
SQLITE_TABLE_CANDIDATES: tuple[str, ...] = ("game", "games")

# Map our schema field → list of acceptable source column names (first match wins).
# Lowercased; matched case-insensitively on input columns.
COLUMN_MAP: dict[str, tuple[str, ...]] = {
    "game_id": ("game_id", "gameid"),
    "date": ("game_date", "date"),
    "season_id": ("season_id", "season"),
    "home_team": ("team_abbreviation_home", "home_team_abbreviation", "home_team"),
    "away_team": ("team_abbreviation_away", "away_team_abbreviation", "away_team"),
    "home_score": ("pts_home", "home_score", "home_pts"),
    "away_score": ("pts_away", "away_score", "away_pts"),
}

# Phase-1.5: aggregate team box-score counts pulled into a `team_box` sub-document.
# These 14 stats are 100% complete in the Kaggle `game` table from season 2004-05
# on (verified in reports/phase15_planning.md). Source columns follow the fixed
# `{stat}_home` / `{stat}_away` naming, so we read them by name rather than via
# the candidate-list resolver. Stats absent in a given chunk (e.g. a minimal CSV)
# simply yield no team_box — backward compatible with the score-only import.
BOX_SCORE_STATS: tuple[str, ...] = (
    "fgm",
    "fga",
    "fg3m",
    "fg3a",
    "ftm",
    "fta",
    "oreb",
    "dreb",
    "reb",
    "ast",
    "stl",
    "blk",
    "tov",
    "pf",
)


# ---------------------------------------------------------------------------
# Transform helpers — identical logic for both input formats
# ---------------------------------------------------------------------------
def _resolve_column(df: pd.DataFrame, candidates: tuple[str, ...]) -> str | None:
    """Return the first candidate present in the DataFrame's lowercased columns."""
    cols_lower = {c.lower(): c for c in df.columns}
    for cand in candidates:
        if cand in cols_lower:
            return cols_lower[cand]
    return None


def _normalise_game_id(raw: Any) -> str:
    """Coerce game_id to the canonical 10-char zero-padded string used by nba_api.

    Kaggle stores game_id sometimes as int (loses leading zeros) and sometimes
    as string. Normalising here keeps the composite `_id` consistent with
    nba_api docs of the same game, which matters for cross-source joins.
    """
    s = str(raw).strip()
    if s.isdigit() and len(s) < 10:
        return s.zfill(10)
    return s


def _normalise_season(season_id_raw: Any) -> str:
    """Convert Wyatt Walsh `season_id` to a "YYYY-YY" label.

    Season IDs come as e.g. "22023" (regular season 2023-24) or "42022"
    (playoffs 2022-23): leading digit is the season-type code, remaining
    4 digits are the start year. Falls back to the raw string if the format
    doesn't match — prevents losing data for unusual rows.
    """
    s = str(season_id_raw).strip()
    if len(s) == 5 and s.isdigit():
        year = int(s[1:])
        return f"{year}-{(year + 1) % 100:02d}"
    if len(s) == 4 and s.isdigit():
        year = int(s)
        return f"{year}-{(year + 1) % 100:02d}"
    return s


def _extract_team_side(
    row: pd.Series, cols_lower: dict[str, str], side: str
) -> dict[str, float] | None:
    """Pull the 14 box-score counts for one team side ('home'/'away').

    Args:
        row:        A Kaggle game row.
        cols_lower: Map lowercased-column-name → original column name for this chunk.
        side:       'home' or 'away'.

    Returns:
        Dict stat→float for every present, non-NaN stat; None if no stat columns
        exist at all (score-only sources). NaN values are dropped so a partially
        populated historic row stores only what it actually has.
    """
    side_box: dict[str, float] = {}
    any_col_present = False
    for stat in BOX_SCORE_STATS:
        col = cols_lower.get(f"{stat}_{side}")
        if col is None:
            continue
        any_col_present = True
        val = row[col]
        if pd.notna(val):
            side_box[stat] = float(val)
    if not any_col_present:
        return None
    return side_box


def _extract_team_box(
    row: pd.Series, cols_lower: dict[str, str]
) -> dict[str, Any] | None:
    """Build the `team_box` sub-document, or None if the source has no box columns."""
    home = _extract_team_side(row, cols_lower, "home")
    away = _extract_team_side(row, cols_lower, "away")
    if home is None and away is None:
        return None
    return {"home": home or {}, "away": away or {}}


def _row_to_document(
    row: pd.Series, col_resolved: dict[str, str], cols_lower: dict[str, str]
) -> dict[str, Any] | None:
    """Build one unified document from a Kaggle row, or None if unusable."""
    try:
        game_id = _normalise_game_id(row[col_resolved["game_id"]])
        season = _normalise_season(row[col_resolved["season_id"]])

        date_raw = row[col_resolved["date"]]
        date_iso = (
            pd.to_datetime(date_raw).strftime("%Y-%m-%d")
            if pd.notna(date_raw)
            else None
        )

        home_score_raw = row[col_resolved["home_score"]]
        away_score_raw = row[col_resolved["away_score"]]
        if pd.isna(home_score_raw) or pd.isna(away_score_raw):
            return None
        home_score = int(home_score_raw)
        away_score = int(away_score_raw)

        home_team = str(row[col_resolved["home_team"]]).strip()
        away_team = str(row[col_resolved["away_team"]]).strip()
    except (KeyError, TypeError, ValueError) as e:
        logger.warning("Row skipped — cannot extract core fields: %s", e)
        return None

    if not (home_team and away_team):
        return None

    # Phase-1.5: aggregate team counts under `team_box` (Kaggle-specific shape).
    # `box_score` stays reserved for the nba_api BoxScoreTraditionalV2 shape, so
    # downstream code that expects that shape is never misled — provenance kept.
    team_box = _extract_team_box(row, cols_lower)
    extra = {"team_box": team_box} if team_box is not None else None

    return build_unified_document(
        game_id=game_id,
        date=date_iso,
        season=season,
        home_team=home_team,
        away_team=away_team,
        home_score=home_score,
        away_score=away_score,
        source=SOURCE_KAGGLE,
        extra=extra,
    )


# ---------------------------------------------------------------------------
# Extract — two backends, both yield (chunk_df) tuples
# ---------------------------------------------------------------------------
def _iter_csv_chunks(path: Path) -> Iterator[pd.DataFrame]:
    """Yield DataFrame chunks from a CSV file."""
    yield from pd.read_csv(path, chunksize=READ_CHUNK_SIZE, dtype={"game_id": str})


def _pick_sqlite_table(conn: sqlite3.Connection) -> str:
    """Return the first existing game table name; raise if none found."""
    rows = conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall()
    names_lower = {r[0].lower(): r[0] for r in rows}
    for cand in SQLITE_TABLE_CANDIDATES:
        if cand in names_lower:
            return names_lower[cand]
    raise RuntimeError(
        f"No game/games table in SQLite. Available: {sorted(names_lower)}"
    )


def _iter_sqlite_chunks(path: Path) -> Iterator[pd.DataFrame]:
    """Yield DataFrame chunks from the game table of a Wyatt-Walsh SQLite."""
    conn = sqlite3.connect(path)
    try:
        table = _pick_sqlite_table(conn)
        logger.info("Reading SQLite table %r from %s", table, path)
        # pandas streams the result set in chunks — bounded memory even at 65k rows.
        yield from pd.read_sql_query(
            f'SELECT * FROM "{table}"', conn, chunksize=READ_CHUNK_SIZE
        )
    finally:
        conn.close()


def _iter_chunks(path: Path) -> Iterator[pd.DataFrame]:
    """Dispatch the right reader based on file extension."""
    suffix = path.suffix.lower()
    if suffix == ".sqlite":
        return _iter_sqlite_chunks(path)
    if suffix == ".csv":
        return _iter_csv_chunks(path)
    raise ValueError(
        f"Unsupported input extension {suffix!r}; expected .sqlite or .csv"
    )


# ---------------------------------------------------------------------------
# Load — bulk upsert with partial-failure tolerance
# ---------------------------------------------------------------------------
def _ensure_indexes(db_name: str = DB_NAME) -> None:
    """Same secondary indexes as the nba_api fetch path — safe to re-run."""
    try:
        coll = get_database(db_name)[COLLECTION_NAME]
        coll.create_index([("source", 1), ("game_id", 1)], background=True)
        coll.create_index("season", background=True)
        coll.create_index("date", background=True)
        logger.info("Ensured indexes on %s.%s", db_name, COLLECTION_NAME)
    except pymongo.errors.PyMongoError as e:
        logger.warning("Could not create indexes: %s", e)


def _flush(target: Any, buffer: list[UpdateOne], counts: dict[str, int]) -> None:
    """Execute one bulk upsert; tolerate partial failures."""
    if not buffer:
        return

    try:
        result = target.bulk_write(buffer, ordered=False)
        counts["inserted"] += result.upserted_count
        counts["updated"] += result.modified_count
        logger.info(
            "Bulk upsert: upserted=%d modified=%d (batch=%d)",
            result.upserted_count,
            result.modified_count,
            len(buffer),
        )
    except pymongo.errors.BulkWriteError as bwe:
        details = bwe.details or {}
        upserted = len(details.get("upserted", []))
        modified = details.get("nModified", 0)
        write_errors = len(details.get("writeErrors", []))
        counts["inserted"] += upserted
        counts["updated"] += modified
        counts["failed"] += write_errors
        logger.error(
            "BulkWriteError: upserted=%d modified=%d errors=%d",
            upserted,
            modified,
            write_errors,
        )
    except pymongo.errors.PyMongoError as e:
        counts["failed"] += len(buffer)
        logger.error("Bulk upsert failed entirely: %s", e)
    finally:
        buffer.clear()


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------
def import_kaggle(
    input_path: Path,
    limit: int | None = None,
    dry_run: bool = False,
    db_name: str = DB_NAME,
) -> dict[str, int]:
    """Stream the Kaggle source and upsert unified documents into `games`.

    Args:
        input_path: Path to either `nba.sqlite` or a Wyatt Walsh `game.csv`.
        limit:      Optional cap on rows for smoke testing.
        dry_run:    If True, build documents but do not write to MongoDB.
        db_name:    Target database.

    Returns:
        Counts dict with keys `read`, `inserted`, `updated`, `skipped`, `failed`.
    """
    if not input_path.exists():
        raise FileNotFoundError(f"Input not found at {input_path}")

    if not dry_run:
        _ensure_indexes(db_name)

    target = get_database(db_name)[COLLECTION_NAME] if not dry_run else None
    counts = {"read": 0, "inserted": 0, "updated": 0, "skipped": 0, "failed": 0}
    buffer: list[UpdateOne] = []
    col_resolved: dict[str, str] = {}
    cols_lower: dict[str, str] = {}

    for chunk in _iter_chunks(input_path):
        if not col_resolved:
            for field, candidates in COLUMN_MAP.items():
                resolved = _resolve_column(chunk, candidates)
                if resolved is None:
                    raise ValueError(
                        f"Input missing column for '{field}' (tried: {candidates})"
                    )
                col_resolved[field] = resolved
            # Lowercased lookup reused for the fixed-name box-score columns.
            cols_lower = {c.lower(): c for c in chunk.columns}
            n_box = sum(
                1
                for s in BOX_SCORE_STATS
                for side in ("home", "away")
                if f"{s}_{side}" in cols_lower
            )
            logger.info(
                "Resolved input columns: %s | box-score columns found: %d/28",
                col_resolved,
                n_box,
            )

        for _, row in chunk.iterrows():
            counts["read"] += 1
            if limit is not None and counts["read"] > limit:
                break

            doc = _row_to_document(row, col_resolved, cols_lower)
            if doc is None:
                counts["skipped"] += 1
                continue

            buffer.append(UpdateOne({"_id": doc["_id"]}, {"$set": doc}, upsert=True))

            if len(buffer) >= BATCH_SIZE:
                if dry_run:
                    logger.info("[dry-run] Would flush batch of %d", len(buffer))
                    buffer.clear()
                else:
                    _flush(target, buffer, counts)

        if limit is not None and counts["read"] >= limit:
            break

    if dry_run:
        logger.info("[dry-run] Would flush final batch of %d", len(buffer))
        buffer.clear()
    else:
        _flush(target, buffer, counts)

    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--input",
        required=True,
        type=Path,
        help="Path to nba.sqlite or game.csv",
    )
    parser.add_argument(
        "--limit",
        type=int,
        default=None,
        help="Cap on number of rows (for smoke testing)",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Transform but do not write to MongoDB",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    )

    logger.info(
        "Importing %s (dry_run=%s, limit=%s)", args.input, args.dry_run, args.limit
    )
    counts = import_kaggle(args.input, limit=args.limit, dry_run=args.dry_run)
    logger.info(
        "Done — read=%d inserted=%d updated=%d skipped=%d failed=%d",
        counts["read"],
        counts["inserted"],
        counts["updated"],
        counts["skipped"],
        counts["failed"],
    )


if __name__ == "__main__":
    main()
