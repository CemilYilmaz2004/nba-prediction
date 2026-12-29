"""Refresh the Eoin Moore dataset: download from Kaggle, import to MongoDB, log.

Wraps the manual three-step ritual (kaggle CLI download → unzip → run
`import_from_moore`) into one idempotent command. After each run a Markdown row
is appended to ``reports/moore_refresh_log.md`` so we have a paper trail of
when the recency source was last pulled and what the upsert deltas were —
useful when a 2025-26 prediction suddenly drifts and you want to know whether
the underlying CSV moved.

One-time setup (CLI + API token):
    pip install -r requirements.txt
    # Mint a token at https://www.kaggle.com/settings  (Account → API → Create New Token)
    # New auth (current Kaggle): write the token string to ~/.kaggle/access_token
    mkdir -p ~/.kaggle && printf '%s' "<TOKEN>" > ~/.kaggle/access_token
    chmod 600 ~/.kaggle/access_token
    # ...or export KAGGLE_API_TOKEN in the environment instead.
    # Legacy auth (still accepted): ~/.kaggle/kaggle.json

Usage:
    python -m scripts.refresh_moore [--skip-download] [--dry-run]
        [--min-season 2023-24] [--limit N] [--input-dir PATH]
"""

import argparse
import logging
import os
import shutil
import subprocess
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pandas as pd
from tenacity import (
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_exponential,
)

from src.data.import_from_moore import (
    DEFAULT_INPUT_DIR,
    DEFAULT_MIN_SEASON,
    TEAM_STATS_FILE,
    import_moore,
)

logger = logging.getLogger(__name__)

# Kaggle dataset slug — title is "NBA Dataset: Box Scores and Stats (1947 - Today)".
# If Kaggle ever returns 404 here, mint the new slug from the dataset URL.
DATASET_SLUG = "eoinamoore/historical-nba-data-and-player-box-scores"
# Current Kaggle auth: a bare token string in ~/.kaggle/access_token, or the
# KAGGLE_API_TOKEN env var. Legacy auth (~/.kaggle/kaggle.json) is still honoured.
KAGGLE_ACCESS_TOKEN_PATH = Path.home() / ".kaggle" / "access_token"
KAGGLE_LEGACY_TOKEN_PATH = Path.home() / ".kaggle" / "kaggle.json"
LOG_PATH = Path("reports/moore_refresh_log.md")


def _has_kaggle_auth() -> bool:
    """True if any supported Kaggle credential is present.

    Accepts (in priority order) the current token file, the ``KAGGLE_API_TOKEN``
    env var, or the legacy ``kaggle.json``. The access_token file must hold a
    non-empty string — an empty file is treated as no credential.
    """
    if KAGGLE_ACCESS_TOKEN_PATH.exists() and KAGGLE_ACCESS_TOKEN_PATH.read_text().strip():
        return True
    if os.environ.get("KAGGLE_API_TOKEN", "").strip():
        return True
    return KAGGLE_LEGACY_TOKEN_PATH.exists()


def _preflight() -> None:
    """Fail fast with copy-pasteable guidance if kaggle CLI or token are missing."""
    if shutil.which("kaggle") is None:
        raise SystemExit(
            "kaggle CLI not found on PATH. Install it via:\n"
            "    pip install -r requirements.txt\n"
            "and make sure the project venv is active."
        )
    if not _has_kaggle_auth():
        raise SystemExit(
            "Kaggle API token missing. Kaggle's current auth uses an access "
            "token, not kaggle.json.\n"
            "Mint one at https://www.kaggle.com/settings "
            "(Account → API → Create New Token), then either:\n"
            f"    mkdir -p ~/.kaggle && printf '%s' '<TOKEN>' > {KAGGLE_ACCESS_TOKEN_PATH}\n"
            f"    chmod 600 {KAGGLE_ACCESS_TOKEN_PATH}\n"
            "  …or export it in the environment:\n"
            "    export KAGGLE_API_TOKEN='<TOKEN>'\n"
            f"  (Legacy {KAGGLE_LEGACY_TOKEN_PATH} is still accepted as a fallback.)"
        )


@retry(
    stop=stop_after_attempt(3),
    wait=wait_exponential(multiplier=2, min=2, max=30),
    retry=retry_if_exception_type(subprocess.CalledProcessError),
    reraise=True,
)
def _download(input_dir: Path) -> None:
    """Run `kaggle datasets download --unzip --force` into ``input_dir``.

    Retried up to three times with exponential backoff on non-zero exit
    (covers transient 5xx / network drops). A genuine 404 / auth error will
    still surface after the retries are exhausted.
    """
    input_dir.mkdir(parents=True, exist_ok=True)
    logger.info("Downloading %s → %s (may take a few minutes)…", DATASET_SLUG, input_dir)
    subprocess.run(
        [
            "kaggle", "datasets", "download",
            "-d", DATASET_SLUG,
            "-p", str(input_dir),
            "--unzip",
            "--force",
        ],
        check=True,
    )


def _snapshot(path: Path) -> dict[str, Any]:
    """Return ``{mtime, size_mb}`` for ``path``, or ``{}`` if missing."""
    if not path.exists():
        return {}
    st = path.stat()
    return {
        "mtime": datetime.fromtimestamp(st.st_mtime, tz=UTC),
        "size_mb": round(st.st_size / (1024 * 1024), 2),
    }


def _latest_game_date(path: Path) -> str | None:
    """Return the maximum ``gameDate`` (YYYY-MM-DD) in TeamStatistics.csv, or None.

    Streams in chunks so 13M+ rows never sit in RAM at once for this one column.
    """
    if not path.exists():
        return None
    latest: pd.Timestamp | None = None
    for chunk in pd.read_csv(path, usecols=["gameDate"], chunksize=200_000):
        chunk_max = pd.to_datetime(chunk["gameDate"], errors="coerce").max()
        if pd.notna(chunk_max) and (latest is None or chunk_max > latest):
            latest = chunk_max
    return latest.strftime("%Y-%m-%d") if latest is not None else None


def _append_log_entry(
    ts: datetime,
    snapshot_before: dict[str, Any],
    snapshot_after: dict[str, Any],
    latest_game_date: str | None,
    counts: dict[str, int],
    dry_run: bool,
    skip_download: bool,
) -> None:
    """Append one Markdown row to ``LOG_PATH`` (creates header on first run)."""
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    new_file = not LOG_PATH.exists()

    mtime_str = (
        snapshot_after["mtime"].isoformat(timespec="seconds")
        if snapshot_after.get("mtime")
        else "—"
    )
    size_str = snapshot_after.get("size_mb", "—")
    csv_changed = (
        bool(snapshot_before)
        and bool(snapshot_after)
        and snapshot_before.get("mtime") != snapshot_after.get("mtime")
    )

    with LOG_PATH.open("a", encoding="utf-8") as f:
        if new_file:
            f.write("# Moore Dataset Refresh Log\n\n")
            f.write(
                f"One row per `scripts/refresh_moore.py` run. Source: Kaggle "
                f"`{DATASET_SLUG}`.\n\n"
            )
            f.write(
                "| run_at_utc | dry | skip_dl | csv_changed | size_mb | mtime_utc "
                "| latest_gameDate | built | inserted | updated | failed |\n"
            )
            f.write(
                "|------------|-----|---------|-------------|---------|-----------"
                "|-----------------|-------|----------|---------|--------|\n"
            )
        f.write(
            f"| {ts.isoformat(timespec='seconds')} "
            f"| {'yes' if dry_run else 'no'} "
            f"| {'yes' if skip_download else 'no'} "
            f"| {'yes' if csv_changed else 'no'} "
            f"| {size_str} "
            f"| {mtime_str} "
            f"| {latest_game_date or '—'} "
            f"| {counts['built']} "
            f"| {counts['inserted']} "
            f"| {counts['updated']} "
            f"| {counts['failed']} |\n"
        )


def refresh(
    input_dir: Path = DEFAULT_INPUT_DIR,
    min_season: str = DEFAULT_MIN_SEASON,
    limit: int | None = None,
    dry_run: bool = False,
    skip_download: bool = False,
) -> dict[str, int]:
    """Run the full refresh pipeline; return the import counts dict.

    Args:
        input_dir:     Moore dataset directory (TeamStatistics.csv lives here).
        min_season:    Lowest season to import (inclusive), "YYYY-YY".
        limit:         Optional cap on documents built (smoke testing).
        dry_run:       Build documents but do not write to MongoDB.
        skip_download: Re-import the CSVs that are already on disk.

    Returns:
        ``{built, inserted, updated, failed}`` from ``import_moore``.
    """
    ts_path = input_dir / TEAM_STATS_FILE
    snap_before = _snapshot(ts_path)

    if skip_download:
        logger.info("Skipping download (--skip-download); reusing %s", input_dir)
    else:
        _preflight()
        _download(input_dir)

    snap_after = _snapshot(ts_path)
    if snap_after:
        changed = bool(snap_before) and snap_before.get("mtime") != snap_after.get("mtime")
        logger.info(
            "TeamStatistics.csv: %.2f MB, %s",
            snap_after["size_mb"],
            "CHANGED since last run" if changed else "unchanged",
        )

    latest = _latest_game_date(ts_path)
    if latest:
        logger.info("Latest gameDate in CSV: %s", latest)

    logger.info(
        "Importing into MongoDB (min_season=%s, dry_run=%s, limit=%s)",
        min_season, dry_run, limit,
    )
    counts = import_moore(
        input_dir=input_dir,
        min_season=min_season,
        limit=limit,
        dry_run=dry_run,
    )
    logger.info(
        "Import done — built=%d inserted=%d updated=%d failed=%d",
        counts["built"], counts["inserted"], counts["updated"], counts["failed"],
    )

    _append_log_entry(
        ts=datetime.now(UTC),
        snapshot_before=snap_before,
        snapshot_after=snap_after,
        latest_game_date=latest,
        counts=counts,
        dry_run=dry_run,
        skip_download=skip_download,
    )
    logger.info("Refresh-log entry appended to %s", LOG_PATH)
    return counts


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input-dir", type=Path, default=DEFAULT_INPUT_DIR)
    parser.add_argument("--min-season", default=DEFAULT_MIN_SEASON)
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument(
        "--dry-run", action="store_true",
        help="Build documents but do not write to MongoDB",
    )
    parser.add_argument(
        "--skip-download", action="store_true",
        help="Skip the Kaggle download step (re-import existing CSVs only)",
    )
    args = parser.parse_args()

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    )

    refresh(
        input_dir=args.input_dir,
        min_season=args.min_season,
        limit=args.limit,
        dry_run=args.dry_run,
        skip_download=args.skip_download,
    )


if __name__ == "__main__":
    main()
