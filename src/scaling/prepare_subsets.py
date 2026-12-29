"""Materialise deterministic play-by-play subsets for the scaling study (A3).

The pandas-vs-PySpark benchmark needs identical inputs at increasing scale.
Reading 13.6 M rows from SQLite on every benchmark repetition would conflate
SQLite read cost with engine compute, so we materialise the subsets to Parquet
**once** here; the benchmark then reads only Parquet.

Source: the raw Kaggle SQLite (`data/kaggle_raw/nba.sqlite`), table
`play_by_play` (~13.6 M event rows). Deliberately NOT MongoDB — Atlas Free Tier
(512 MB) cannot hold the play-by-play volume; the scaling study operates on the
bulk source, which is exactly where the engine question becomes real.

Column projection is minimal by design: the benchmark kernel is
`groupBy(game_id).agg(count(*), nunique(eventmsgtype), max(period))`, so only
those three columns are read. Narrower input = the timing reflects engine
compute, not column I/O.

Subsets are nested (1k ⊂ 10k ⊂ … ⊂ full) via `ORDER BY rowid LIMIT N`: rowid is
the stable insertion order (chronological by game), so each smaller subset is a
prefix of the larger ones — the engines see consistent data as N grows.

Usage:
    python -m src.scaling.prepare_subsets [--sizes 1000,10000,...] [--force]
"""

import argparse
import logging
import sqlite3
from pathlib import Path

import pandas as pd

logger = logging.getLogger(__name__)

SQLITE_PATH = Path("data/kaggle_raw/nba.sqlite")
SUBSET_DIR = Path("data/processed/scaling")
TABLE = "play_by_play"

# The three columns the benchmark kernel touches — nothing else.
KERNEL_COLUMNS = ("game_id", "eventmsgtype", "period")

# Scaling staircase. The final, full-table size is appended at runtime once the
# real row count is known, so the largest subset is always exactly the table.
DEFAULT_SIZES: tuple[int, ...] = (1_000, 10_000, 100_000, 1_000_000, 5_000_000)


def subset_path(n: int) -> Path:
    """Parquet path for the N-row subset."""
    return SUBSET_DIR / f"pbp_{n}.parquet"


def _table_row_count(con: sqlite3.Connection) -> int:
    """Total rows in the play_by_play table."""
    return con.execute(f"SELECT COUNT(*) FROM {TABLE}").fetchone()[0]


def resolve_sizes(requested: tuple[int, ...], total: int) -> list[int]:
    """Clamp requested sizes to the table and guarantee a full-table subset.

    Drops sizes larger than the table, then appends the exact total so the top
    of the staircase is the complete play_by_play table (not a rounded 13.6 M).

    Args:
        requested: Subset sizes the caller asked for.
        total: Actual play_by_play row count.

    Returns:
        Sorted, de-duplicated sizes, each ≤ total, with total included.
    """
    sizes = {n for n in requested if n < total}
    sizes.add(total)
    return sorted(sizes)


def materialise_subset(con: sqlite3.Connection, n: int) -> int:
    """Read the first N play_by_play rows (kernel columns only) → Parquet.

    Args:
        con: Open SQLite connection.
        n: Number of rows (a prefix in rowid order).

    Returns:
        Rows actually written (asserted to equal n).
    """
    cols = ", ".join(KERNEL_COLUMNS)
    query = f"SELECT {cols} FROM {TABLE} ORDER BY rowid LIMIT {n}"
    df = pd.read_sql_query(query, con)

    # Validate shape before persisting — a short read would silently shrink a
    # benchmark cell and skew the scaling curve.
    assert len(df) == n, f"Expected {n} rows for subset, got {len(df)}"
    assert list(df.columns) == list(KERNEL_COLUMNS), (
        f"Column projection drifted: {list(df.columns)}"
    )

    out = subset_path(n)
    df.to_parquet(out, index=False)
    nulls = df.isna().sum().to_dict()
    logger.info("Wrote %s | rows=%d | nulls=%s", out, len(df), nulls)
    return len(df)


def run(sizes: tuple[int, ...] = DEFAULT_SIZES, force: bool = False) -> list[int]:
    """Materialise all subsets in the staircase.

    Args:
        sizes: Requested subset sizes (full table is appended automatically).
        force: Re-write even if the Parquet already exists.

    Returns:
        The resolved list of subset sizes that now exist on disk.
    """
    if not SQLITE_PATH.exists():
        raise FileNotFoundError(
            f"Kaggle SQLite not found at {SQLITE_PATH} — this file is gitignored; "
            "download the Kaggle 'NBA Database' dump first."
        )

    SUBSET_DIR.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(SQLITE_PATH)
    try:
        total = _table_row_count(con)
        resolved = resolve_sizes(sizes, total)
        logger.info("play_by_play has %d rows | subset staircase: %s", total, resolved)

        for n in resolved:
            out = subset_path(n)
            if out.exists() and not force:
                logger.info("Skip %s (exists; use --force to rewrite)", out)
                continue
            materialise_subset(con, n)
    finally:
        con.close()

    return resolved


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sizes",
        default=",".join(str(s) for s in DEFAULT_SIZES),
        help="Comma-separated subset sizes (full table is always added)",
    )
    parser.add_argument(
        "--force", action="store_true", help="Re-write existing Parquet files"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    sizes = tuple(int(s) for s in args.sizes.split(","))
    run(sizes, force=args.force)


if __name__ == "__main__":
    main()
