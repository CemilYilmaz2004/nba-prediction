"""Tests for src/data/fetch_boxscores.py — no real API or DB calls needed."""

from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
import pymongo.errors

from src.data.fetch_boxscores import fetch_game_ids, fetch_box_score, load_box_scores_to_mongo


# ---------------------------------------------------------------------------
# fetch_game_ids
# ---------------------------------------------------------------------------

class TestFetchGameIds:
    @patch("src.data.fetch_boxscores.LeagueGameFinder")
    def test_returns_sorted_unique_ids(self, mock_finder_cls):
        df = pd.DataFrame({"GAME_ID": ["002", "001", "002", "003"]})
        mock_finder_cls.return_value.get_data_frames.return_value = [df]

        result = fetch_game_ids()

        assert result == ["001", "002", "003"]

    @patch("src.data.fetch_boxscores.LeagueGameFinder")
    def test_empty_dataframe_returns_empty_list(self, mock_finder_cls):
        mock_finder_cls.return_value.get_data_frames.return_value = [pd.DataFrame()]

        result = fetch_game_ids()

        assert result == []


# ---------------------------------------------------------------------------
# fetch_box_score
# ---------------------------------------------------------------------------

class TestFetchBoxScore:
    @patch("src.data.fetch_boxscores.BoxScoreTraditionalV2")
    def test_returns_expected_structure(self, mock_bs_cls):
        player_df = pd.DataFrame({"PLAYER_ID": [1, 2], "PTS": [20, 15]})
        team_df = pd.DataFrame({"TEAM_ID": [10, 20], "PTS": [105, 98]})
        mock_bs_cls.return_value.get_data_frames.return_value = [player_df, team_df]

        result = fetch_box_score("0022401234")

        assert result["game_id"] == "0022401234"
        assert len(result["player_stats"]) == 2
        assert len(result["team_stats"]) == 2
        assert result["player_stats"][0]["PTS"] == 20


# ---------------------------------------------------------------------------
# load_box_scores_to_mongo
# ---------------------------------------------------------------------------

class TestLoadBoxScoresToMongo:
    @patch("src.data.fetch_boxscores.time.sleep")          # skip real waits
    @patch("src.data.fetch_boxscores.fetch_box_score")
    @patch("src.data.fetch_boxscores.get_database")
    def test_counts_inserts_and_updates(self, mock_get_db, mock_fetch, mock_sleep):
        # First game → upserted (new), second → updated (existing)
        mock_fetch.side_effect = [
            {"game_id": "001", "player_stats": [], "team_stats": []},
            {"game_id": "002", "player_stats": [], "team_stats": []},
        ]

        upserted_result = MagicMock(upserted_id="abc123")
        updated_result = MagicMock(upserted_id=None)

        mock_collection = MagicMock()
        mock_collection.update_one.side_effect = [upserted_result, updated_result]
        mock_get_db.return_value.__getitem__.return_value = mock_collection

        summary = load_box_scores_to_mongo(["001", "002"])

        assert summary == {"inserted": 1, "updated": 1, "failed": 0}
        assert mock_sleep.call_count == 2

    @patch("src.data.fetch_boxscores.time.sleep")
    @patch("src.data.fetch_boxscores.fetch_box_score")
    @patch("src.data.fetch_boxscores.get_database")
    def test_fetch_failure_counted_not_raised(self, mock_get_db, mock_fetch, mock_sleep):
        mock_fetch.side_effect = Exception("nba_api timeout")

        mock_collection = MagicMock()
        mock_get_db.return_value.__getitem__.return_value = mock_collection

        summary = load_box_scores_to_mongo(["001"])

        assert summary["failed"] == 1
        assert summary["inserted"] == 0

    @patch("src.data.fetch_boxscores.time.sleep")
    @patch("src.data.fetch_boxscores.fetch_box_score")
    @patch("src.data.fetch_boxscores.get_database")
    def test_mongo_error_counted_not_raised(self, mock_get_db, mock_fetch, mock_sleep):
        mock_fetch.return_value = {"game_id": "001", "player_stats": [], "team_stats": []}

        mock_collection = MagicMock()
        mock_collection.update_one.side_effect = pymongo.errors.PyMongoError("conn error")
        mock_get_db.return_value.__getitem__.return_value = mock_collection

        summary = load_box_scores_to_mongo(["001"])

        assert summary["failed"] == 1
