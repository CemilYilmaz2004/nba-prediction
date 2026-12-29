"""Unified MongoDB document schema for the multi-source NBA games data lake.

Two upstream sources write into the same `games` collection:

- **nba_api** (live, instable): provides full embedded `box_score` (team + player stats),
  but is rate-limited and prone to soft IP bans → resilience pillar.
- **kaggle_historic** (Wyatt Walsh "NBA Database", stable CSV dump): game-level
  metadata only, no boxscore detail → volume / scaling pillar.
- **kaggle_moore** (Eoin Moore "Historical NBA Data", stable CSV dump): same
  game-level shape as Walsh plus aggregate team box-scores; covers 2023-24
  onward (incl. the current season) where Walsh ends at 2022-23 → recency.

All sources guarantee the same set of top-level fields. Source-specific detail
data lives under `box_score` (only present for nba_api docs in practice).

Primary key: composite `_id = "{source}__{game_id}"` so the same NBA game can
exist twice — once per source — without colliding. This is the data-lake pattern:
provenance is preserved, downstream code filters on `source` when it cares.
"""

from datetime import datetime
from typing import Any, Literal

SOURCE_NBA_API: Literal["nba_api"] = "nba_api"
SOURCE_KAGGLE: Literal["kaggle_historic"] = "kaggle_historic"
SOURCE_MOORE: Literal["kaggle_moore"] = "kaggle_moore"
VALID_SOURCES: tuple[str, ...] = (SOURCE_NBA_API, SOURCE_KAGGLE, SOURCE_MOORE)

REQUIRED_FIELDS: tuple[str, ...] = (
    "game_id",
    "date",
    "season",
    "home_team",
    "away_team",
    "home_score",
    "away_score",
    "source",
)


def make_composite_id(source: str, game_id: str) -> str:
    """Build the composite `_id` used as primary key in the games collection.

    Args:
        source:  One of VALID_SOURCES.
        game_id: NBA game id string (10 chars for nba_api format).

    Returns:
        Composite id string `"{source}__{game_id}"`.

    Raises:
        ValueError: If the source is not a recognised value.
    """
    if source not in VALID_SOURCES:
        raise ValueError(f"Unknown source {source!r}; valid: {VALID_SOURCES}")
    return f"{source}__{game_id}"


def derive_season_from_game_id(game_id: str) -> str:
    """Decode the season label from an nba_api game_id.

    NBA game_ids encode the season in positions 3-4 as a 2-digit year:
    "0022400123" → year prefix "24" → season "2024-25".

    Args:
        game_id: 10-char nba_api game id.

    Returns:
        Season label in "YYYY-YY" format.

    Raises:
        ValueError: If the game_id is not in the expected format.
    """
    if len(game_id) < 5 or not game_id[3:5].isdigit():
        raise ValueError(f"Cannot decode season from game_id={game_id!r}")
    year = 2000 + int(game_id[3:5])
    return f"{year}-{(year + 1) % 100:02d}"


def build_unified_document(
    *,
    game_id: str,
    date: str | datetime | None,
    season: str,
    home_team: str,
    away_team: str,
    home_score: int,
    away_score: int,
    source: str,
    box_score: dict[str, Any] | None = None,
    extra: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Assemble a unified-schema document with composite `_id` and ingest timestamp.

    Args:
        game_id:    Source-native game identifier.
        date:       Game date (ISO string, datetime, or None if unknown).
        season:     Season label e.g. "2024-25".
        home_team:  3-letter team abbreviation.
        away_team:  3-letter team abbreviation.
        home_score: Final home points.
        away_score: Final away points.
        source:     One of VALID_SOURCES.
        box_score:  Optional nested boxscore (player_stats, team_stats).
        extra:      Optional source-specific extra fields merged at top level.

    Returns:
        Dict ready for upsert into the `games` collection.
    """
    doc: dict[str, Any] = {
        "_id": make_composite_id(source, game_id),
        "game_id": game_id,
        "date": date,
        "season": season,
        "home_team": home_team,
        "away_team": away_team,
        "home_score": home_score,
        "away_score": away_score,
        "source": source,
        "ingested_at": datetime.utcnow(),
    }
    if box_score is not None:
        doc["box_score"] = box_score
    if extra:
        # Top-level extras for source-specific fields; never overwrite required keys
        for k, v in extra.items():
            if k in doc:
                raise ValueError(f"extra field {k!r} would overwrite required field")
            doc[k] = v
    return doc


def validate_document(doc: dict[str, Any]) -> None:
    """Assert that a document carries every required top-level field.

    Args:
        doc: Document dict to validate.

    Raises:
        ValueError: On missing required fields or unknown source.
    """
    missing = [f for f in REQUIRED_FIELDS if f not in doc]
    if missing:
        raise ValueError(f"Document missing required fields: {missing}")
    if doc["source"] not in VALID_SOURCES:
        raise ValueError(f"Invalid source {doc['source']!r}; valid: {VALID_SOURCES}")
