"""Persist API call traces to MongoDB for the resilience-pillar analysis.

Every nba_api call attempt — successful, retried, or failed — gets one document.
This is the empirical foundation for retry-rate / response-time / failure-mode
discussions in the seminar paper.

Design notes:
- Logging never raises: a broken log must not break the data pipeline.
- Insert is fire-and-forget on the caller's thread; per-call latency is acceptable
  here because a single insert (~5-15ms) is dwarfed by the ~2s polite delay
  between nba_api requests.
- The `extra` dict allows callers to attach context (game_id, season, team_id)
  without bloating the function signature.
"""

import logging
from datetime import datetime
from typing import Any, Literal

import pymongo.errors

from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

DB_NAME = "nba"
COLLECTION_NAME = "api_call_log"

CallStatus = Literal["success", "retry", "failure"]


def log_api_call(
    *,
    endpoint: str,
    status: CallStatus,
    status_code: int | None = None,
    response_time_ms: float | None = None,
    retry_count: int = 0,
    error_type: str | None = None,
    extra: dict[str, Any] | None = None,
) -> None:
    """Insert one trace document for an nba_api call attempt.

    Args:
        endpoint:         Endpoint name (e.g. "BoxScoreTraditionalV2", "TeamGameLog").
        status:           "success", "retry" (will retry), or "failure" (gave up).
        status_code:      HTTP status code if available.
        response_time_ms: Wall-clock duration of the call attempt.
        retry_count:      Attempt number — 0 for the first try.
        error_type:       Exception class name on retry/failure (e.g. "ReadTimeout").
        extra:            Optional context fields merged into the document.
    """
    doc: dict[str, Any] = {
        "ts": datetime.utcnow(),
        "endpoint": endpoint,
        "status": status,
        "status_code": status_code,
        "response_time_ms": response_time_ms,
        "retry_count": retry_count,
        "error_type": error_type,
    }
    if extra:
        doc.update(extra)

    try:
        get_database(DB_NAME)[COLLECTION_NAME].insert_one(doc)
    except pymongo.errors.PyMongoError as e:
        # Resilience-log failure must not break the main pipeline
        logger.warning("api_call_log insert failed: %s", e)


def ensure_indexes(
    db_name: str = DB_NAME,
    collection_name: str = COLLECTION_NAME,
) -> None:
    """Idempotent indexes for time-range and per-endpoint queries."""
    try:
        coll = get_database(db_name)[collection_name]
        coll.create_index("ts", background=True)
        coll.create_index([("endpoint", 1), ("ts", -1)], background=True)
        coll.create_index([("status", 1), ("ts", -1)], background=True)
        logger.info("Ensured indexes on %s.%s", db_name, collection_name)
    except pymongo.errors.PyMongoError as e:
        logger.warning("api_call_log index creation failed: %s", e)
