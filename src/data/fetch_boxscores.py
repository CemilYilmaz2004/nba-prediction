"""Fetch NBA box scores for multiple seasons and load into MongoDB Atlas.

Writes into the unified `games` collection with `source = "nba_api"`.
Top-level metadata (date, season, home/away team & score) is captured during
the fetch so downstream consumers can query without unpacking embedded data.

Resilience characteristics (the seminar's first pillar):
- Bulk writes (UpdateOne + upsert) every BATCH_SIZE games to amortize Atlas latency.
- Streaming projection cursor for existing IDs — avoids the 16 MB distinct() cap.
- Variable rate limit + jittered exponential backoff to look human and dodge soft IP bans.
- Every API call attempt (success / retry / failure) is logged to `api_call_log`
  for empirical analysis in the paper.
- Idempotent re-runs: composite `_id` upsert means partial runs resume cleanly.
"""

import logging
import random
import time
from datetime import timedelta
from typing import Any

import pandas as pd
import pymongo
import pymongo.errors
import requests.exceptions
from nba_api.stats.endpoints import BoxScoreTraditionalV2, TeamGameLog
from nba_api.stats.static import teams as nba_teams
from pymongo import UpdateOne
from pymongo.collection import Collection
from tenacity import (
    RetryCallState,
    retry,
    retry_if_exception_type,
    stop_after_attempt,
    wait_random_exponential,
)

from src.data.schema import (
    SOURCE_NBA_API,
    build_unified_document,
    derive_season_from_game_id,
)
from src.utils.api_call_log import (
    ensure_indexes as ensure_log_indexes,
    log_api_call,
)
from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

# Variable rate limit — 0.6s triggered a soft IP ban earlier; 1.5–3.5s mimics human browsing
RATE_LIMIT_MIN = 1.5
RATE_LIMIT_MAX = 3.5

DB_NAME = "nba"
COLLECTION_NAME = "games"

# Flush buffered writes to Atlas in batches — amortizes ~100ms round-trip latency
BATCH_SIZE = 50

# Per-team list calls are small (~82 rows) so a shorter timeout is fine here
NBA_TIMEOUT_IDS = 30
NBA_TIMEOUT_BOX = 30

# Team-by-team strategy: one full-season call per team timed out repeatedly,
# so we now slice each season into 30 small per-team requests
SEASONS = ["2021-22", "2022-23", "2023-24", "2024-25"]

# Regular Season + Playoffs cover everything we want; preseason/all-star ignored
SEASON_TYPES = ("Regular Season", "Playoffs")

# Pause between each TeamGameLog call — small responses, but many of them, so stay polite
TEAM_QUERY_SLEEP = 0.8

# Mac Chrome UA + stats.nba.com referer — closer to real browser traffic
_NBA_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "Referer": "https://stats.nba.com",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "x-nba-stats-origin": "stats",
    "x-nba-stats-token": "true",
}

_RETRY_EXCEPTIONS = (
    requests.exceptions.ConnectionError,
    requests.exceptions.Timeout,
    requests.exceptions.ReadTimeout,
    requests.exceptions.ChunkedEncodingError,
    requests.exceptions.HTTPError,
)

# Shared retry counter — surfaced in progress logs so we can spot a degrading IP reputation
_retry_counter = {"count": 0}


def _on_retry(retry_state: RetryCallState) -> None:
    """Tenacity before_sleep callback — count retries, log next backoff, persist trace."""
    _retry_counter["count"] += 1
    fn_name = retry_state.fn.__name__ if retry_state.fn else "?"
    sleep_s = retry_state.next_action.sleep if retry_state.next_action else 0.0
    exc = retry_state.outcome.exception() if retry_state.outcome else None
    err_name = type(exc).__name__ if exc else "n/a"
    logger.warning(
        "Retry #%d  fn=%s  attempt=%d  next_sleep=%.1fs  cause=%s",
        _retry_counter["count"], fn_name, retry_state.attempt_number,
        sleep_s, err_name,
    )

    # Persist the retry event for the resilience-pillar analysis
    log_api_call(
        endpoint=fn_name,
        status="retry",
        retry_count=retry_state.attempt_number,
        error_type=err_name,
        extra={"next_sleep_s": sleep_s},
    )


# Random-exponential jitter avoids thundering-herd retries after a global hiccup
_ids_retry = retry(
    retry=retry_if_exception_type(_RETRY_EXCEPTIONS),
    wait=wait_random_exponential(multiplier=2, min=10, max=180),
    stop=stop_after_attempt(5),
    before_sleep=_on_retry,
    reraise=True,
)

_box_retry = retry(
    retry=retry_if_exception_type(_RETRY_EXCEPTIONS),
    wait=wait_random_exponential(multiplier=2, min=8, max=120),
    stop=stop_after_attempt(4),
    before_sleep=_on_retry,
    reraise=True,
)


@_ids_retry
def fetch_team_game_log(
    team_id: int, season: str, season_type: str
) -> pd.DataFrame:
    """Fetch the per-team game log for a season — full DataFrame, not just IDs.

    We capture GAME_DATE here so the downstream box-score upsert can carry it
    on the unified document (BoxScoreTraditionalV2 itself does not return a date).

    Returns:
        DataFrame with columns Game_ID, GAME_DATE, MATCHUP, ... (empty if no games).
    """
    start = time.monotonic()
    log = TeamGameLog(
        team_id=team_id,
        season=season,
        season_type_all_star=season_type,
        timeout=NBA_TIMEOUT_IDS,
        headers=_NBA_HEADERS,
    )
    df: pd.DataFrame = log.get_data_frames()[0]
    log_api_call(
        endpoint="TeamGameLog",
        status="success",
        response_time_ms=(time.monotonic() - start) * 1000,
        extra={"team_id": team_id, "season": season, "season_type": season_type,
               "row_count": len(df)},
    )
    return df


def fetch_game_ids(season: str) -> dict[str, str]:
    """Collect game IDs and their dates for a season by querying each team.

    Strategy: 30 teams × 2 season types = 60 small requests per season.
    Each game is returned twice (once per team), so we deduplicate.

    Args:
        season: Season string in YYYY-YY format (nba_api convention).


    Returns:
        Dict mapping game_id → ISO date string ("YYYY-MM-DD").
    """
    logger.info("Fetching game IDs  season=%s  (team-by-team strategy)", season)

    all_teams = nba_teams.get_teams()
    id_to_date: dict[str, str] = {}

    for i, team in enumerate(all_teams, start=1):
        team_id = team["id"]
        team_name = team["full_name"]
        added_for_team = 0

        for season_type in SEASON_TYPES:
            try:
                df = fetch_team_game_log(team_id, season, season_type)
            except Exception as e:
                # Final failure after retries — log + skip; missing IDs come back next run
                logger.error(
                    "[%s] Game-ID fetch failed  team=%s  type=%s  err=%s",
                    season, team_name, season_type, e,
                )
                log_api_call(
                    endpoint="TeamGameLog",
                    status="failure",
                    error_type=type(e).__name__,
                    extra={"team_id": team_id, "season": season,
                           "season_type": season_type},
                )
                continue

            if df.empty:
                continue

            for _, row in df.iterrows():
                gid = str(row["Game_ID"])
                if gid not in id_to_date:
                    # GAME_DATE arrives as e.g. "OCT 22, 2024" — normalise to ISO
                    try:
                        iso = pd.to_datetime(row["GAME_DATE"]).strftime("%Y-%m-%d")
                    except (ValueError, KeyError):
                        iso = None
                    id_to_date[gid] = iso
                    added_for_team += 1

            time.sleep(TEAM_QUERY_SLEEP)

        logger.info(
            "[%s] Team %d/%d  %-25s  +%d new  (total unique: %d)",
            season, i, len(all_teams), team_name, added_for_team, len(id_to_date),
        )

    logger.info("Found %d unique games for season=%s", len(id_to_date), season)
    return id_to_date


@_box_retry
def fetch_box_score(game_id: str) -> dict[str, Any]:
    """Fetch the traditional box score for a single game.

    Returns:
        Dict with keys 'game_id', 'player_stats', 'team_stats' as lists of records.
    """
    start = time.monotonic()
    bs = BoxScoreTraditionalV2(
        game_id=game_id, timeout=NBA_TIMEOUT_BOX, headers=_NBA_HEADERS
    )
    frames = bs.get_data_frames()
    player_df: pd.DataFrame = frames[0]
    team_df: pd.DataFrame = frames[1]

    log_api_call(
        endpoint="BoxScoreTraditionalV2",
        status="success",
        response_time_ms=(time.monotonic() - start) * 1000,
        extra={"game_id": game_id, "player_rows": len(player_df),
               "team_rows": len(team_df)},
    )

    return {
        "game_id": game_id,
        "player_stats": player_df.to_dict(orient="records"),
        "team_stats": team_df.to_dict(orient="records"),
    }


def _box_score_to_unified_doc(
    box: dict[str, Any], date_iso: str | None
) -> dict[str, Any] | None:
    """Translate the raw fetch_box_score output into a unified-schema document.

    Returns None if the team_stats list is malformed (caller skips).
    """
    team_stats: list[dict[str, Any]] = box.get("team_stats", [])
    if len(team_stats) != 2:
        return None

    away, home = team_stats[0], team_stats[1]
    try:
        return build_unified_document(
            game_id=box["game_id"],
            date=date_iso,
            season=derive_season_from_game_id(box["game_id"]),
            home_team=str(home["TEAM_ABBREVIATION"]),
            away_team=str(away["TEAM_ABBREVIATION"]),
            home_score=int(home["PTS"]),
            away_score=int(away["PTS"]),
            source=SOURCE_NBA_API,
            box_score={
                "team_stats": team_stats,
                "player_stats": box.get("player_stats", []),
            },
        )
    except (KeyError, TypeError, ValueError) as e:
        logger.warning("Cannot build unified doc for %s: %s", box.get("game_id"), e)
        return None


def get_existing_game_ids(
    db_name: str = DB_NAME,
    collection_name: str = COLLECTION_NAME,
    source: str = SOURCE_NBA_API,
) -> set[str]:
    """Stream all stored game_ids for a given source from MongoDB.

    Filters on `source` so a Kaggle-only doc doesn't suppress an nba_api refetch
    of the same game (we want both rows in the data lake — provenance matters).
    """
    db = get_database(db_name)
    try:
        cursor = db[collection_name].find(
            {"source": source}, {"_id": 0, "game_id": 1}
        )
        return {doc["game_id"] for doc in cursor if "game_id" in doc}
    except pymongo.errors.PyMongoError as e:
        logger.error("Failed to fetch existing game IDs from MongoDB: %s", e)
        return set()


def ensure_indexes(
    db_name: str = DB_NAME,
    collection_name: str = COLLECTION_NAME,
) -> None:
    """Idempotent index creation on the unified `games` collection.

    The composite `_id = source__game_id` already enforces per-source uniqueness;
    these secondary indexes accelerate the queries downstream code actually runs.
    """
    db = get_database(db_name)
    try:
        coll = db[collection_name]
        coll.create_index([("source", 1), ("game_id", 1)], background=True)
        coll.create_index("season", background=True)
        coll.create_index("date", background=True)
        logger.info("Ensured indexes on %s.%s", db_name, collection_name)
    except pymongo.errors.PyMongoError as e:
        logger.warning("Could not create indexes (already present?): %s", e)


def _flush_buffer(
    collection: Collection,
    buffer: list[UpdateOne],
    season: str,
    counts: dict[str, int],
) -> None:
    """Flush a batch of UpdateOne operations to MongoDB, tolerating partial failures."""
    if not buffer:
        return

    try:
        result = collection.bulk_write(buffer, ordered=False)
        counts["inserted"] += result.upserted_count
        counts["updated"] += result.modified_count
        logger.info(
            "[%s] Bulk flush: upserted=%d modified=%d (batch=%d)",
            season, result.upserted_count, result.modified_count, len(buffer),
        )
    except pymongo.errors.BulkWriteError as bwe:
        # ordered=False: Mongo continues past individual failures, result reflects what got through
        details = bwe.details or {}
        upserted = len(details.get("upserted", []))
        modified = details.get("nModified", 0)
        write_errors = len(details.get("writeErrors", []))
        counts["inserted"] += upserted
        counts["updated"] += modified
        counts["failed"] += write_errors
        logger.error(
            "[%s] BulkWriteError: upserted=%d modified=%d errors=%d  first_err=%s",
            season, upserted, modified, write_errors,
            details.get("writeErrors", [{}])[0].get("errmsg", "n/a"),
        )
    except pymongo.errors.PyMongoError as e:
        # Whole-batch failure (e.g. network cut) — count as failed; restart will re-fetch them
        counts["failed"] += len(buffer)
        logger.error("[%s] Bulk write failed entirely (%d docs lost in-flight): %s",
                     season, len(buffer), e)
    finally:
        buffer.clear()


def _format_eta(seconds: float) -> str:
    """Render a positive seconds-count as H:MM:SS."""
    if seconds <= 0 or seconds == float("inf"):
        return "—"
    return str(timedelta(seconds=int(seconds)))


def load_box_scores_to_mongo(
    season: str,
    game_id_to_date: dict[str, str | None],
    existing_ids: set[str],
    db_name: str = DB_NAME,
    collection_name: str = COLLECTION_NAME,
) -> dict[str, int]:
    """Fetch box scores for missing games and bulk-upsert unified docs into MongoDB.

    Idempotent: games already in existing_ids are skipped without any API call.

    Args:
        season:           Season label (logging only).
        game_id_to_date:  All NBA game IDs for this season → ISO date string.
        existing_ids:     game_ids already in DB — skipped, mutated in-place.
        db_name:          Target MongoDB database name.
        collection_name:  Target collection name.

    Returns:
        Summary dict with counts for 'inserted', 'updated', 'skipped', 'failed'.
    """
    db = get_database(db_name)
    collection = db[collection_name]

    remaining = [gid for gid in game_id_to_date if gid not in existing_ids]
    skipped = len(game_id_to_date) - len(remaining)
    total_remaining = len(remaining)

    logger.info(
        "[%s] Plan — total_in_db=%d  season_games=%d  skipped=%d  to_fetch=%d",
        season, len(existing_ids), len(game_id_to_date), skipped, total_remaining,
    )

    counts = {"inserted": 0, "updated": 0, "skipped": skipped, "failed": 0}
    buffer: list[UpdateOne] = []
    start = time.monotonic()
    initial_retries = _retry_counter["count"]

    for i, game_id in enumerate(remaining, start=1):
        try:
            box = fetch_box_score(game_id)
        except Exception as e:
            counts["failed"] += 1
            logger.error("[%s] Fetch failed for game %s: %s", season, game_id, e)
            log_api_call(
                endpoint="BoxScoreTraditionalV2",
                status="failure",
                error_type=type(e).__name__,
                extra={"game_id": game_id, "season": season},
            )
            time.sleep(random.uniform(RATE_LIMIT_MIN, RATE_LIMIT_MAX))
            continue

        unified = _box_score_to_unified_doc(box, game_id_to_date.get(game_id))
        if unified is None:
            counts["failed"] += 1
        else:
            buffer.append(UpdateOne({"_id": unified["_id"]}, {"$set": unified}, upsert=True))
            existing_ids.add(game_id)

        if len(buffer) >= BATCH_SIZE:
            _flush_buffer(collection, buffer, season, counts)

        # Progress log every 10 games — cheap and very useful during a 2h run
        if i % 10 == 0 or i == total_remaining:
            elapsed = time.monotonic() - start
            rate = i / elapsed if elapsed > 0 else 0.0
            eta = (total_remaining - i) / rate if rate > 0 else float("inf")
            session_retries = _retry_counter["count"] - initial_retries
            success_rate = (
                100.0 * (i - counts["failed"]) / i if i > 0 else 0.0
            )
            logger.info(
                "[%s] %d/%d (%.1f%%) | elapsed=%s | eta=%s | %.2f g/s | "
                "retries=%d | failed=%d | success=%.1f%%",
                season, i, total_remaining, 100 * i / total_remaining,
                _format_eta(elapsed), _format_eta(eta), rate,
                session_retries, counts["failed"], success_rate,
            )

        # Variable delay AFTER the call — even a retry chain still has to wait
        time.sleep(random.uniform(RATE_LIMIT_MIN, RATE_LIMIT_MAX))

    _flush_buffer(collection, buffer, season, counts)
    return counts


def main() -> None:
    """Fetch and store box scores for all configured seasons."""
    ensure_indexes()
    ensure_log_indexes()

    existing_ids = get_existing_game_ids()
    logger.info("Total nba_api games already in DB: %d", len(existing_ids))

    overall = {"inserted": 0, "updated": 0, "skipped": 0, "failed": 0}
    run_start = time.monotonic()

    for season in SEASONS:
        logger.info("=" * 70)
        logger.info("Starting season %s", season)
        logger.info("=" * 70)

        try:
            game_id_to_date = fetch_game_ids(season)
        except Exception as e:
            logger.error("Could not fetch game IDs for season %s: %s", season, e)
            continue

        counts = load_box_scores_to_mongo(season, game_id_to_date, existing_ids)

        logger.info(
            "Season %s done — inserted=%d updated=%d skipped=%d failed=%d",
            season, counts["inserted"], counts["updated"],
            counts["skipped"], counts["failed"],
        )
        for key in overall:
            overall[key] += counts[key]

    total_elapsed = time.monotonic() - run_start
    logger.info("=" * 70)
    logger.info(
        "ALL DONE — inserted=%d updated=%d skipped=%d failed=%d  "
        "total_retries=%d  elapsed=%s",
        overall["inserted"], overall["updated"], overall["skipped"],
        overall["failed"], _retry_counter["count"], _format_eta(total_elapsed),
    )


if __name__ == "__main__":
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s  %(levelname)-8s  %(name)s — %(message)s",
    )
    main()
