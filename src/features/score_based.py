"""Score-based rolling features for Phase-1 (Kaggle-only) NBA prediction.

Designed for the historical Kaggle source where each game document carries
only final scores, teams and a date — no embedded box-score. All features
are derived from past games strictly before the target game (shift(1)) to
prevent look-ahead leakage. Min_periods=1 keeps the very first games of a
team in the dataset usable (cold-start) instead of dropping them.

Public entry point: build_score_based_features(games_df).
"""

import logging
from collections.abc import Iterable

import pandas as pd

logger = logging.getLogger(__name__)

ROLLING_WINDOWS: tuple[int, ...] = (5, 10)
H2H_LAST_N: int = 10
H2H_MIN_CONFIDENCE: int = 3  # below this n, fall back to 0.5
H2H_FALLBACK: float = 0.5
DEFAULT_REST_DAYS: int = 3  # plausible NBA default for first-of-season / debut

# Season-phase bucket boundaries (game number per team within season).
# Splits 82 games into roughly thirds. Playoffs (003) are out by upstream filter.
SEASON_PHASE_EARLY_MAX: int = 27
SEASON_PHASE_MID_MAX: int = 55


def _build_team_game_log(games_df: pd.DataFrame) -> pd.DataFrame:
    """Pivot one row per game into two rows (one per team perspective).

    Args:
        games_df: One row per game with columns
            game_id, date, season, home_team, away_team, home_score, away_score.

    Returns:
        Long DataFrame with one row per (game, team) — 2× the input length.
        Columns: game_id, date, season, team, opponent, is_home,
                 points_scored, points_allowed, point_diff, won.
    """
    home = pd.DataFrame({
        "game_id": games_df["game_id"],
        "date": games_df["date"],
        "season": games_df["season"],
        "team": games_df["home_team"],
        "opponent": games_df["away_team"],
        "is_home": True,
        "points_scored": games_df["home_score"],
        "points_allowed": games_df["away_score"],
    })
    away = pd.DataFrame({
        "game_id": games_df["game_id"],
        "date": games_df["date"],
        "season": games_df["season"],
        "team": games_df["away_team"],
        "opponent": games_df["home_team"],
        "is_home": False,
        "points_scored": games_df["away_score"],
        "points_allowed": games_df["home_score"],
    })
    long_df = pd.concat([home, away], ignore_index=True)
    long_df["point_diff"] = long_df["points_scored"] - long_df["points_allowed"]
    long_df["won"] = (long_df["point_diff"] > 0).astype(int)
    return long_df


def _add_rolling_features(
    team_log: pd.DataFrame,
    windows: Iterable[int] = ROLLING_WINDOWS,
) -> pd.DataFrame:
    """Add rolling-window features per team using past games only (shift(1)).

    Args:
        team_log: Long team-game DataFrame from _build_team_game_log.
        windows: Window sizes (in games) to compute means over.

    Returns:
        Same DataFrame with added columns:
            rolling_win_rate_{w}, rolling_point_diff_{w}  (for each w in windows)
            rolling_points_scored_10, rolling_points_allowed_10
        Sorted by (team, date) ascending.
    """
    team_log = team_log.sort_values(["team", "date"]).copy()
    grouped = team_log.groupby("team", sort=False)

    # transform keeps each rolling window scoped to its team — without it,
    # rolling() on the post-shift Series would silently leak across team
    # boundaries (e.g. LAL's first game would average BOS's previous games).
    def _rolling_mean(window: int):
        return lambda s: s.shift(1).rolling(window, min_periods=1).mean()

    for w in windows:
        team_log[f"rolling_win_rate_{w}"] = grouped["won"].transform(_rolling_mean(w))
        team_log[f"rolling_point_diff_{w}"] = grouped["point_diff"].transform(_rolling_mean(w))

    # Scoring/defense features only at the wider window — narrow window is noisy
    team_log["rolling_points_scored_10"] = grouped["points_scored"].transform(_rolling_mean(10))
    team_log["rolling_points_allowed_10"] = grouped["points_allowed"].transform(_rolling_mean(10))

    # True cold start: a team's very first game has shift(1) == NaN even with
    # min_periods=1. Fill with neutral priors so the scaler doesn't crash.
    # These affect at most one row per team per source — a rounding-error fraction.
    for w in windows:
        team_log[f"rolling_win_rate_{w}"] = team_log[f"rolling_win_rate_{w}"].fillna(0.5)
        team_log[f"rolling_point_diff_{w}"] = team_log[f"rolling_point_diff_{w}"].fillna(0.0)
    team_log["rolling_points_scored_10"] = team_log["rolling_points_scored_10"].fillna(105.0)
    team_log["rolling_points_allowed_10"] = team_log["rolling_points_allowed_10"].fillna(105.0)
    return team_log


def _add_rest_days(team_log: pd.DataFrame) -> pd.DataFrame:
    """Days since this team's previous game (any opponent, any season).

    Cross-season gap fills with DEFAULT_REST_DAYS — those are summer breaks
    and would otherwise look like 100+ rest days, biasing the model.
    First-ever game per team also fills with DEFAULT_REST_DAYS.
    """
    team_log = team_log.sort_values(["team", "date"]).copy()
    diffs = team_log.groupby("team", sort=False)["date"].diff().dt.days

    # Cap inter-season gaps at a plausible in-season value
    diffs = diffs.where(diffs <= 14, DEFAULT_REST_DAYS)
    team_log["rest_days"] = diffs.fillna(DEFAULT_REST_DAYS).astype(int)
    return team_log


def _add_season_phase(team_log: pd.DataFrame) -> pd.DataFrame:
    """Bucket the team's game number within its season into early/mid/late."""
    team_log = team_log.sort_values(["team", "season", "date"]).copy()
    game_num = team_log.groupby(["team", "season"], sort=False).cumcount() + 1

    phase = pd.Series(2, index=team_log.index, dtype="int8")  # late default
    phase[game_num <= SEASON_PHASE_MID_MAX] = 1
    phase[game_num <= SEASON_PHASE_EARLY_MAX] = 0
    team_log["season_phase"] = phase
    return team_log


def _compute_h2h(
    games_df: pd.DataFrame,
    last_n: int = H2H_LAST_N,
) -> pd.DataFrame:
    """Per-game head-to-head win rate from the home team's perspective.

    Walks games chronologically, maintaining an unordered-pair history of
    winners. Lookup before append guarantees no leakage (current game never
    sees itself).

    Args:
        games_df: One row per game with home/away teams, scores, date, game_id.
        last_n:   How many most recent prior meetings to average over.

    Returns:
        DataFrame indexed by game_id with columns h2h_home_win_rate, h2h_n_games.
        Falls back to 0.5 when fewer than H2H_MIN_CONFIDENCE prior meetings exist.
    """
    sorted_games = games_df.sort_values(["date", "game_id"]).reset_index(drop=True)
    history: dict[frozenset, list[str]] = {}
    records: list[dict] = []

    # itertuples is ~10× iterrows on 60k rows
    for row in sorted_games.itertuples(index=False):
        pair = frozenset((row.home_team, row.away_team))
        prior = history.get(pair, [])
        n_prior = len(prior)

        if n_prior >= H2H_MIN_CONFIDENCE:
            recent = prior[-last_n:]
            h2h_rate = sum(w == row.home_team for w in recent) / len(recent)
        else:
            h2h_rate = H2H_FALLBACK

        records.append({
            "game_id": row.game_id,
            "h2h_home_win_rate": h2h_rate,
            "h2h_n_games": n_prior,
        })

        winner = row.home_team if row.home_score > row.away_score else row.away_team
        history.setdefault(pair, []).append(winner)

    return pd.DataFrame.from_records(records)


def _pivot_team_features_to_game(team_log: pd.DataFrame) -> pd.DataFrame:
    """Reshape team-level features into one row per game with home_/away_ prefixes."""
    feature_cols = [
        c for c in team_log.columns
        if c.startswith("rolling_") or c in ("rest_days", "season_phase")
    ]

    home = (
        team_log.loc[team_log["is_home"], ["game_id"] + feature_cols]
        .rename(columns={c: f"home_{c}" for c in feature_cols})
    )
    away = (
        team_log.loc[~team_log["is_home"], ["game_id"] + feature_cols]
        .rename(columns={c: f"away_{c}" for c in feature_cols})
    )
    return home.merge(away, on="game_id", how="inner", validate="one_to_one")


def build_score_based_features(games_df: pd.DataFrame) -> pd.DataFrame:
    """Assemble the full Phase-1 feature matrix from game-level documents.

    Args:
        games_df: One row per game. Required columns:
            game_id, date (datetime-like), season, home_team, away_team,
            home_score, away_score.

    Returns:
        Feature matrix, one row per game, indexed by integer position.
        Columns include game_id, game_date, season, all home_*/away_* rolling
        features, h2h_home_win_rate, h2h_n_games, target (= home_win).
    """
    if games_df.empty:
        raise ValueError("games_df is empty — cannot build features")

    required = {"game_id", "date", "season", "home_team", "away_team",
                "home_score", "away_score"}
    missing = required - set(games_df.columns)
    if missing:
        raise ValueError(f"games_df missing required columns: {sorted(missing)}")

    games = games_df.copy()
    games["date"] = pd.to_datetime(games["date"])

    n_games = len(games)
    logger.info("Building score-based features for %d games", n_games)

    team_log = _build_team_game_log(games)
    team_log = _add_rolling_features(team_log)
    team_log = _add_rest_days(team_log)
    team_log = _add_season_phase(team_log)

    game_features = _pivot_team_features_to_game(team_log)
    assert len(game_features) == n_games, (
        f"Pivot row count mismatch: got {len(game_features)} expected {n_games}"
    )

    h2h = _compute_h2h(games)
    game_features = game_features.merge(h2h, on="game_id", how="inner",
                                        validate="one_to_one")

    meta = games[["game_id", "date", "season", "home_score", "away_score"]].rename(
        columns={"date": "game_date"}
    )
    out = meta.merge(game_features, on="game_id", how="inner",
                     validate="one_to_one")
    out["target"] = (out["home_score"] > out["away_score"]).astype(int)
    out = out.drop(columns=["home_score", "away_score"])

    logger.info("Feature matrix shape: %s | home win rate: %.3f",
                out.shape, out["target"].mean())
    return out.reset_index(drop=True)
