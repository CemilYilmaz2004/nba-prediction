"""Phase-1.5 box-score features: rolling Four Factors + defensive eFG%.

Built on the aggregate team counts now stored under each Kaggle game document's
`team_box` sub-document (see src/data/import_from_kaggle.py). These counts are
100% complete for regular-season games from 2004-05 on (reports/phase15_planning.md).

Like the Phase-1 score features, **every value is a rolling mean over a team's
games strictly before the target game (shift(1))** — the box score describes the
outcome of its own game, so using a game's own counts to predict that game would
be target leakage. The rich counts are condensed into Dean Oliver's Four Factors
(rates, not raw counts) to avoid the collinearity of dumping ~16 correlated totals.

Feature set (per team, window = 10 prior games):
    eFG%  (offense)  = (FGM + 0.5·FG3M) / FGA          shooting efficiency
    TOV-rate         = TOV / (FGA + 0.44·FTA + TOV)    ball security (possession est.)
    OREB%            = OREB / (OREB + opponent DREB)   offensive rebounding
    FT-rate          = FTM / FGA                       points earned at the line
    eFG% allowed (defense) = (opp FGM + 0.5·opp FG3M) / opp FGA

= 4 offensive factors + 1 defensive factor, mirrored for home & away = 10 features.

On the defensive eFG% — is it independent of the opponent's offensive eFG%?
-----------------------------------------------------------------------------
Mechanically, a team T's *defensive eFG% allowed* in a single game equals the
shooting eFG% its opponent *achieved* in that game — they are the same number
viewed from two sides. So at the level of one game, offensive and defensive eFG
are not independent quantities; they are drawn from the same pool of per-game
shooting observations (and the league-wide mean offensive eFG% equals the
league-wide mean defensive eFG% by construction).

As a **feature in a given matchup row**, however, they are NOT the same signal:

    home_efg_def_10  = mean opponent-eFG over the HOME team's last 10 games
    away_efg_off_10  = mean own-eFG over the AWAY team's last 10 games

These aggregate disjoint sets of games (the home team's schedule vs the away
team's schedule, ~10 different opponents each) and describe different teams.
home_efg_def_10 captures how well the home defense suppressed *its own* recent
opponents' shooting — distinct information from the away team's offensive form.
Within one team's own features, efg_off and efg_def measure opposite ends of the
floor (a team can shoot well and defend poorly), so they carry complementary,
non-redundant signal. No look-ahead leakage exists because the shift(1) rolling
window never includes the target game itself.

Public entry point: build_box_score_based_features(games_df).
"""

import logging

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

ROLLING_WINDOW: int = 10

# Box-score stats this module consumes (own + opponent). Subset of the 14 stored.
NEEDED_STATS: tuple[str, ...] = (
    "fgm",
    "fga",
    "fg3m",
    "ftm",
    "fta",
    "tov",
    "oreb",
    "dreb",
)

POSSESSION_FTA_WEIGHT: float = 0.44  # standard possession-estimate coefficient

# League-typical priors for the cold-start row (a team's first game has shift(1)
# == NaN). One row per team — a rounding-error fraction of the dataset.
FACTOR_PRIORS: dict[str, float] = {
    "efg_off": 0.50,
    "tov_rate": 0.13,
    "oreb_rate": 0.27,
    "ft_rate": 0.20,
    "efg_def": 0.50,
}
FACTOR_NAMES: tuple[str, ...] = tuple(FACTOR_PRIORS.keys())


def _required_columns() -> set[str]:
    """Column names the input games_df must carry (home_/away_ box counts + meta)."""
    base = {"game_id", "date", "season", "home_team", "away_team"}
    box = {f"{side}_{stat}" for side in ("home", "away") for stat in NEEDED_STATS}
    return base | box


def _build_team_box_log(games_df: pd.DataFrame) -> pd.DataFrame:
    """Pivot one row per game into two team-perspective rows carrying box counts.

    Each output row holds a team's own counts plus the opponent counts needed for
    OREB% (opponent DREB) and defensive eFG% (opponent FGM/FGA/FG3M).

    Args:
        games_df: One row per game with home_/away_ box-count columns.

    Returns:
        Long DataFrame, 2× input length, one row per (game, team).
    """

    def _side(team_side: str, opp_side: str, is_home: bool) -> pd.DataFrame:
        out = pd.DataFrame(
            {
                "game_id": games_df["game_id"],
                "date": games_df["date"],
                "season": games_df["season"],
                "team": games_df[f"{team_side}_team"],
                "is_home": is_home,
            }
        )
        for stat in NEEDED_STATS:
            out[stat] = games_df[f"{team_side}_{stat}"]
        # Opponent fields needed by the rate formulas.
        out["opp_dreb"] = games_df[f"{opp_side}_dreb"]
        out["opp_fgm"] = games_df[f"{opp_side}_fgm"]
        out["opp_fga"] = games_df[f"{opp_side}_fga"]
        out["opp_fg3m"] = games_df[f"{opp_side}_fg3m"]
        return out

    home = _side("home", "away", True)
    away = _side("away", "home", False)
    return pd.concat([home, away], ignore_index=True)


def _safe_divide(numer: pd.Series, denom: pd.Series) -> pd.Series:
    """Element-wise divide; 0/invalid denominators yield NaN (filled later)."""
    return numer.divide(denom.where(denom != 0, np.nan))


def _add_per_game_factors(team_log: pd.DataFrame) -> pd.DataFrame:
    """Compute each game's Four Factors + defensive eFG% (pre-rolling)."""
    tl = team_log.copy()
    tl["efg_off"] = _safe_divide(tl["fgm"] + 0.5 * tl["fg3m"], tl["fga"])
    tl["tov_rate"] = _safe_divide(
        tl["tov"], tl["fga"] + POSSESSION_FTA_WEIGHT * tl["fta"] + tl["tov"]
    )
    tl["oreb_rate"] = _safe_divide(tl["oreb"], tl["oreb"] + tl["opp_dreb"])
    tl["ft_rate"] = _safe_divide(tl["ftm"], tl["fga"])
    tl["efg_def"] = _safe_divide(tl["opp_fgm"] + 0.5 * tl["opp_fg3m"], tl["opp_fga"])
    return tl


def _add_rolling_factors(team_log: pd.DataFrame) -> pd.DataFrame:
    """Roll each per-game factor over a team's prior games (shift(1), window 10).

    Mirrors src/features/score_based.py: grouped transform keeps each rolling
    window scoped to its team so no factor leaks across team boundaries.
    """
    tl = team_log.sort_values(["team", "date"]).copy()
    grouped = tl.groupby("team", sort=False)

    def _rolling_mean(s: pd.Series) -> pd.Series:
        return s.shift(1).rolling(ROLLING_WINDOW, min_periods=1).mean()

    for factor in FACTOR_NAMES:
        col = f"roll_{factor}_{ROLLING_WINDOW}"
        tl[col] = grouped[factor].transform(_rolling_mean)
        # Cold-start (first game per team) → neutral league prior.
        tl[col] = tl[col].fillna(FACTOR_PRIORS[factor])
    return tl


def _pivot_factors_to_game(team_log: pd.DataFrame) -> pd.DataFrame:
    """Reshape rolling factors into one row per game with home_/away_ prefixes."""
    factor_cols = [f"roll_{f}_{ROLLING_WINDOW}" for f in FACTOR_NAMES]
    home = team_log.loc[team_log["is_home"], ["game_id"] + factor_cols].rename(
        columns={c: f"home_{c}" for c in factor_cols}
    )
    away = team_log.loc[~team_log["is_home"], ["game_id"] + factor_cols].rename(
        columns={c: f"away_{c}" for c in factor_cols}
    )
    return home.merge(away, on="game_id", how="inner", validate="one_to_one")


def build_box_score_based_features(games_df: pd.DataFrame) -> pd.DataFrame:
    """Assemble the Phase-1.5 box-score feature block (one row per game).

    Args:
        games_df: One row per game. Required columns: game_id, date, season,
            home_team, away_team, and home_/away_ box counts for each stat in
            NEEDED_STATS (fgm, fga, fg3m, ftm, fta, tov, oreb, dreb).

    Returns:
        DataFrame with game_id + 10 rolling feature columns
        (home_/away_ × {efg_off, tov_rate, oreb_rate, ft_rate, efg_def}).
        Meant to be merged onto the Phase-1 feature matrix by game_id.

    Raises:
        ValueError: If games_df is empty or missing required columns.
    """
    if games_df.empty:
        raise ValueError("games_df is empty — cannot build box-score features")

    missing = _required_columns() - set(games_df.columns)
    if missing:
        raise ValueError(f"games_df missing required columns: {sorted(missing)}")

    games = games_df.copy()
    games["date"] = pd.to_datetime(games["date"])
    n_games = len(games)
    logger.info("Building box-score (Four-Factors) features for %d games", n_games)

    team_log = _build_team_box_log(games)
    team_log = _add_per_game_factors(team_log)
    team_log = _add_rolling_factors(team_log)

    out = _pivot_factors_to_game(team_log)
    assert len(out) == n_games, (
        f"Pivot row count mismatch: got {len(out)} expected {n_games}"
    )

    feature_cols = [c for c in out.columns if c != "game_id"]
    assert len(feature_cols) == 10, f"Expected 10 box features, got {len(feature_cols)}"
    logger.info(
        "Box-score feature block: %s (%d features)", out.shape, len(feature_cols)
    )
    return out.reset_index(drop=True)
