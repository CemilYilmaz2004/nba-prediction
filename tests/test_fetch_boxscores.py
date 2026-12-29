"""Tests for src/data/fetch_boxscores.py — no real API or DB calls needed.

Focus is the resilience contract (the seminar's first pillar): a failing team
query, a failing box-score fetch or a dead Mongo connection must be *counted*,
never raised, and an already-stored game must cost zero API calls.
"""

from unittest.mock import MagicMock, patch

import pandas as pd
import pymongo.errors
from pymongo import UpdateOne

from src.data.fetch_boxscores import (
    _box_score_to_unified_doc,
    _flush_buffer,
    fetch_box_score,
    fetch_game_ids,
    load_box_scores_to_mongo,
)

SEASON = "2023-24"


def _box(game_id: str, home_pts: int = 105, away_pts: int = 98) -> dict:
    """Minimal fetch_box_score payload: team_stats is [away, home] by convention."""
    return {
        "game_id": game_id,
        "player_stats": [],
        "team_stats": [
            {"TEAM_ABBREVIATION": "BOS", "PTS": away_pts},
            {"TEAM_ABBREVIATION": "LAL", "PTS": home_pts},
        ],
    }


# ---------------------------------------------------------------------------
# fetch_game_ids — team-by-team "salami tactic", 30 teams x 2 season types
# ---------------------------------------------------------------------------

class TestFetchGameIds:
    @patch("src.data.fetch_boxscores.time.sleep")
    @patch("src.data.fetch_boxscores.fetch_team_game_log")
    def test_maps_game_id_to_iso_date_and_deduplicates(self, mock_log, mock_sleep):
        # Same game returned by both teams of the matchup — must collapse to one entry
        mock_log.return_value = pd.DataFrame(
            {
                "Game_ID": ["0022300001", "0022300002", "0022300001"],
                "GAME_DATE": ["OCT 22, 2023", "OCT 24, 2023", "OCT 22, 2023"],
            }
        )

        result = fetch_game_ids(SEASON)

        assert result == {"0022300001": "2023-10-22", "0022300002": "2023-10-24"}

    @patch("src.data.fetch_boxscores.time.sleep")
    @patch("src.data.fetch_boxscores.fetch_team_game_log")
    def test_empty_dataframe_returns_empty_dict(self, mock_log, mock_sleep):
        mock_log.return_value = pd.DataFrame()

        assert fetch_game_ids(SEASON) == {}

    @patch("src.data.fetch_boxscores.time.sleep")
    @patch("src.data.fetch_boxscores.log_api_call")
    @patch("src.data.fetch_boxscores.fetch_team_game_log")
    def test_team_query_failure_is_skipped_not_raised(
        self, mock_log, mock_api_log, mock_sleep
    ):
        """A dead team query must not abort the other 59 — missing IDs return next run."""
        mock_log.side_effect = Exception("nba_api timeout")

        result = fetch_game_ids(SEASON)

        assert result == {}
        assert mock_api_log.call_count > 0  # failure landed in api_call_log


# ---------------------------------------------------------------------------
# fetch_box_score
# ---------------------------------------------------------------------------

class TestFetchBoxScore:
    @patch("src.data.fetch_boxscores.log_api_call")  # success path writes to api_call_log
    @patch("src.data.fetch_boxscores.BoxScoreTraditionalV2")
    def test_returns_expected_structure(self, mock_bs_cls, mock_api_log):
        player_df = pd.DataFrame({"PLAYER_ID": [1, 2], "PTS": [20, 15]})
        team_df = pd.DataFrame({"TEAM_ID": [10, 20], "PTS": [105, 98]})
        mock_bs_cls.return_value.get_data_frames.return_value = [player_df, team_df]

        result = fetch_box_score("0022401234")

        assert result["game_id"] == "0022401234"
        assert len(result["player_stats"]) == 2
        assert len(result["team_stats"]) == 2
        assert result["player_stats"][0]["PTS"] == 20


# ---------------------------------------------------------------------------
# _box_score_to_unified_doc — pure translation into the unified schema
# ---------------------------------------------------------------------------

class TestBoxScoreToUnifiedDoc:
    def test_builds_unified_document(self):
        doc = _box_score_to_unified_doc(_box("0022300001"), "2023-10-22")

        assert doc is not None
        assert doc["_id"] == "nba_api__0022300001"
        assert doc["season"] == "2023-24"
        assert (doc["home_team"], doc["home_score"]) == ("LAL", 105)
        assert (doc["away_team"], doc["away_score"]) == ("BOS", 98)

    def test_malformed_team_stats_returns_none(self):
        """Anything but exactly two teams is unusable — caller counts it as failed."""
        assert _box_score_to_unified_doc({"game_id": "0022300001", "team_stats": []}, None) is None

    def test_unparseable_game_id_returns_none(self):
        assert _box_score_to_unified_doc(_box("bad-id"), None) is None


# ---------------------------------------------------------------------------
# _flush_buffer — bulk write with partial-failure tolerance
# ---------------------------------------------------------------------------

class TestFlushBuffer:
    def _counts(self) -> dict[str, int]:
        return {"inserted": 0, "updated": 0, "skipped": 0, "failed": 0}

    def test_counts_upserted_and_modified(self):
        collection = MagicMock()
        collection.bulk_write.return_value = MagicMock(upserted_count=3, modified_count=2)
        counts = self._counts()
        buffer = [UpdateOne({"_id": "x"}, {"$set": {}}, upsert=True)]

        _flush_buffer(collection, buffer, SEASON, counts)

        assert counts["inserted"] == 3
        assert counts["updated"] == 2
        assert buffer == []  # always cleared, even on success

    def test_bulk_write_error_counts_partial_success(self):
        """ordered=False: Mongo writes past individual errors — keep what got through."""
        collection = MagicMock()
        collection.bulk_write.side_effect = pymongo.errors.BulkWriteError(
            {
                "upserted": [{"index": 0}, {"index": 1}],
                "nModified": 1,
                "writeErrors": [{"errmsg": "dup key"}],
            }
        )
        counts = self._counts()
        buffer = [UpdateOne({"_id": "x"}, {"$set": {}}, upsert=True)]

        _flush_buffer(collection, buffer, SEASON, counts)

        assert counts == {"inserted": 2, "updated": 1, "skipped": 0, "failed": 1}
        assert buffer == []

    def test_whole_batch_failure_counts_every_doc_failed(self):
        collection = MagicMock()
        collection.bulk_write.side_effect = pymongo.errors.PyMongoError("network cut")
        counts = self._counts()
        buffer = [UpdateOne({"_id": str(i)}, {"$set": {}}, upsert=True) for i in range(4)]

        _flush_buffer(collection, buffer, SEASON, counts)

        assert counts["failed"] == 4
        assert buffer == []  # cleared so a restart re-fetches them cleanly

    def test_empty_buffer_is_a_noop(self):
        collection = MagicMock()

        _flush_buffer(collection, [], SEASON, self._counts())

        collection.bulk_write.assert_not_called()


# ---------------------------------------------------------------------------
# load_box_scores_to_mongo
# ---------------------------------------------------------------------------

class TestLoadBoxScoresToMongo:
    @patch("src.data.fetch_boxscores.time.sleep")  # skip real rate-limit waits
    @patch("src.data.fetch_boxscores.fetch_box_score")
    @patch("src.data.fetch_boxscores.get_database")
    def test_counts_inserts_and_updates(self, mock_get_db, mock_fetch, mock_sleep):
        mock_fetch.side_effect = [_box("0022300001"), _box("0022300002")]

        collection = MagicMock()
        collection.bulk_write.return_value = MagicMock(upserted_count=1, modified_count=1)
        mock_get_db.return_value.__getitem__.return_value = collection

        summary = load_box_scores_to_mongo(
            SEASON,
            {"0022300001": "2023-10-22", "0022300002": "2023-10-24"},
            set(),
        )

        assert summary == {"inserted": 1, "updated": 1, "skipped": 0, "failed": 0}
        assert mock_sleep.call_count == 2

    @patch("src.data.fetch_boxscores.time.sleep")
    @patch("src.data.fetch_boxscores.fetch_box_score")
    @patch("src.data.fetch_boxscores.get_database")
    def test_existing_games_are_skipped_without_api_call(
        self, mock_get_db, mock_fetch, mock_sleep
    ):
        """Idempotency: a re-run over stored games must not touch the API at all."""
        collection = MagicMock()
        mock_get_db.return_value.__getitem__.return_value = collection

        summary = load_box_scores_to_mongo(
            SEASON,
            {"0022300001": "2023-10-22", "0022300002": "2023-10-24"},
            {"0022300001", "0022300002"},
        )

        assert summary["skipped"] == 2
        assert summary["inserted"] == 0
        mock_fetch.assert_not_called()
        collection.bulk_write.assert_not_called()

    @patch("src.data.fetch_boxscores.time.sleep")
    @patch("src.data.fetch_boxscores.log_api_call")
    @patch("src.data.fetch_boxscores.fetch_box_score")
    @patch("src.data.fetch_boxscores.get_database")
    def test_fetch_failure_counted_not_raised(
        self, mock_get_db, mock_fetch, mock_api_log, mock_sleep
    ):
        mock_fetch.side_effect = Exception("nba_api timeout")
        mock_get_db.return_value.__getitem__.return_value = MagicMock()

        summary = load_box_scores_to_mongo(SEASON, {"0022300001": "2023-10-22"}, set())

        assert summary["failed"] == 1
        assert summary["inserted"] == 0

    @patch("src.data.fetch_boxscores.time.sleep")
    @patch("src.data.fetch_boxscores.fetch_box_score")
    @patch("src.data.fetch_boxscores.get_database")
    def test_mongo_error_counted_not_raised(self, mock_get_db, mock_fetch, mock_sleep):
        mock_fetch.return_value = _box("0022300001")

        collection = MagicMock()
        collection.bulk_write.side_effect = pymongo.errors.PyMongoError("conn error")
        mock_get_db.return_value.__getitem__.return_value = collection

        summary = load_box_scores_to_mongo(SEASON, {"0022300001": "2023-10-22"}, set())

        assert summary["failed"] == 1

    @patch("src.data.fetch_boxscores.time.sleep")
    @patch("src.data.fetch_boxscores.fetch_box_score")
    @patch("src.data.fetch_boxscores.get_database")
    def test_successful_game_is_added_to_existing_ids(
        self, mock_get_db, mock_fetch, mock_sleep
    ):
        """existing_ids is mutated in place so a later season-run skips this game."""
        mock_fetch.return_value = _box("0022300001")
        collection = MagicMock()
        collection.bulk_write.return_value = MagicMock(upserted_count=1, modified_count=0)
        mock_get_db.return_value.__getitem__.return_value = collection

        existing: set[str] = set()
        load_box_scores_to_mongo(SEASON, {"0022300001": "2023-10-22"}, existing)

        assert existing == {"0022300001"}
