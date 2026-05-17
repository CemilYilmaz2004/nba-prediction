"""Predict win probability for an NBA matchup using pre-trained models.

Usage:
    Edit the MATCHUP config block below, then run:
    python -m src.models.predict

Requires data/processed/team_current_stats.parquet — re-run preprocess.py
if it doesn't exist yet.
"""

import logging
from pathlib import Path

import joblib
import pandas as pd

logger = logging.getLogger(__name__)

# ── Matchup Configuration ─────────────────────────────────────────────────────
HOME_TEAM = "LAL"        # Home team abbreviation
AWAY_TEAM = "TOR"        # Away team abbreviation
MODEL_NAME = "randomforest"   # "xgboost" or "randomforest"
HOME_STARS = 2           # Star players available (home) — 2 = full strength
AWAY_STARS = 2           # Star players available (away) — 2 = full strength
# ─────────────────────────────────────────────────────────────────────────────

PROCESSED_DIR = Path("data/processed")
MODELS_DIR = Path("data/models")
TEAM_STATS_FILE = PROCESSED_DIR / "team_current_stats.parquet"


def load_team_stats() -> pd.DataFrame:
    """Load the pre-computed current rolling stats for all teams.

    Returns:
        DataFrame with one row per team, columns normalised to lowercase.

    Raises:
        FileNotFoundError: If preprocess.py hasn't been run yet.
    """
    if not TEAM_STATS_FILE.exists():
        raise FileNotFoundError(
            f"{TEAM_STATS_FILE} not found — re-run: python -m src.data.preprocess"
        )
    df = pd.read_parquet(TEAM_STATS_FILE)
    df.columns = df.columns.str.lower()
    return df


def get_team_row(team_stats: pd.DataFrame, abbr: str) -> pd.Series:
    """Look up a team's current stats by abbreviation (case-insensitive).

    Args:
        team_stats: DataFrame from load_team_stats().
        abbr: Team abbreviation, e.g. "LAL", "BOS".

    Returns:
        Series with the team's latest rolling stats.

    Raises:
        ValueError: If the abbreviation is not found.
    """
    mask = team_stats["team_abbreviation"].str.upper() == abbr.upper()
    matches = team_stats[mask]
    if matches.empty:
        available = sorted(team_stats["team_abbreviation"].str.upper().tolist())
        raise ValueError(
            f"'{abbr}' not found. Available teams:\n  {', '.join(available)}"
        )
    return matches.iloc[0]


def build_feature_vector(
    home: pd.Series,
    away: pd.Series,
    feature_cols: list[str],
    home_stars: int = 2,
    away_stars: int = 2,
) -> pd.DataFrame:
    """Assemble one feature row from home and away team stats.

    Maps each stat column to home_{col} / away_{col} as expected by the model.
    Star availability defaults to 2 (assume all stars play).

    Args:
        home: Latest rolling stats for the home team.
        away: Latest rolling stats for the away team.
        feature_cols: Exact column list the model was trained on.
        home_stars: Number of star players available for home team.
        away_stars: Number of star players available for away team.

    Returns:
        Single-row DataFrame with exactly the columns in feature_cols.
    """
    exclude = {"team_id", "team_abbreviation", "game_date"}
    stat_cols = [c for c in home.index if c not in exclude]

    record: dict = {}
    for col in stat_cols:
        record[f"home_{col}"] = home[col]
        record[f"away_{col}"] = away[col]

    # Star availability isn't in rolling stats — inject as a separate signal
    record["home_stars_available"] = home_stars
    record["away_stars_available"] = away_stars

    # Align to model's expected columns (drops extras, raises if anything is missing)
    X = pd.DataFrame([record])
    missing = set(feature_cols) - set(X.columns)
    if missing:
        raise ValueError(f"Feature mismatch — columns missing from team stats: {missing}")
    return X[feature_cols]


def predict(
    home_abbr: str,
    away_abbr: str,
    model_name: str = "xgboost",
    home_stars: int = 2,
    away_stars: int = 2,
) -> None:
    """Run prediction and print win probabilities for a matchup.

    Args:
        home_abbr: Home team abbreviation (e.g. "LAL").
        away_abbr: Away team abbreviation (e.g. "BOS").
        model_name: Which saved model to use ("xgboost" or "randomforest").
        home_stars: Star players available for home team (default: 2 = full strength).
        away_stars: Star players available for away team (default: 2 = full strength).
    """
    team_stats = load_team_stats()
    home_row = get_team_row(team_stats, home_abbr)
    away_row = get_team_row(team_stats, away_abbr)

    model_path = MODELS_DIR / f"{model_name}.joblib"
    if not model_path.exists():
        raise FileNotFoundError(
            f"Model not found at {model_path} — run: python -m src.models.train"
        )

    pipeline = joblib.load(model_path)

    feature_cols_path = MODELS_DIR / "feature_cols.joblib"
    if not feature_cols_path.exists():
        raise FileNotFoundError(
            f"Feature column list not found at {feature_cols_path} — re-run: python -m src.models.train"
        )
    feature_cols: list[str] = joblib.load(feature_cols_path)

    X = build_feature_vector(home_row, away_row, feature_cols, home_stars, away_stars)
    proba = pipeline.predict_proba(X)[0]  # [away_win_prob, home_win_prob]

    home_pct = proba[1] * 100
    away_pct = proba[0] * 100

    bar_len = 20
    home_bar = "█" * round(home_pct / 100 * bar_len)
    away_bar = "█" * round(away_pct / 100 * bar_len)

    home_date = str(home_row.get("game_date", "?"))[:10]
    away_date = str(away_row.get("game_date", "?"))[:10]

    print(f"\n{'═' * 50}")
    print(f"  Matchup:  {away_abbr.upper()} (Away)  @  {home_abbr.upper()} (Home)")
    print(f"{'─' * 50}")
    print(f"  {home_abbr.upper():<6} Win  {home_pct:5.1f}%  {home_bar:<{bar_len}}")
    print(f"  {away_abbr.upper():<6} Win  {away_pct:5.1f}%  {away_bar:<{bar_len}}")
    print(f"{'─' * 50}")
    print(f"  Model: {model_name}  |  Rolling window: last 5 games")
    print(f"  {home_abbr.upper()} stats as of: {home_date}  |  Stars: {home_stars}")
    print(f"  {away_abbr.upper()} stats as of: {away_date}  |  Stars: {away_stars}")
    print(f"{'═' * 50}\n")


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    predict(HOME_TEAM, AWAY_TEAM, MODEL_NAME, HOME_STARS, AWAY_STARS)
