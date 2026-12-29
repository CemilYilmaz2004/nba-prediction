"""Finalist-agnostic inference for the Phase-1 score-based model.

Given two team abbreviations and a date, this module reconstructs each team's
rolling-stat state *as it stood going into that game* and asks the trained
RandomForest (18 score-based features) for a home-win probability. It works for
any matchup at any date — no live API needed — so it doubles as the offline
demo path when nba_api is soft-banned.

Why this is provably consistent with training
----------------------------------------------
We do **not** reimplement the feature math. Instead we pull both teams' game
histories, append a single synthetic "target game" row (home vs away, scores
unknown), and run the *exact same* ``build_score_based_features`` used by the
training preprocessing. Every feature is a ``shift(1)`` rolling mean over games
strictly **before** the target game, so the synthetic row's unknown scores never
enter its own feature vector. The reconstructed row is therefore bit-identical
to the row training would have produced for that game — see
``scripts/validate_inference.py`` for the exact-match proof.

Inference universe (one filter wider than training, on purpose)
---------------------------------------------------------------
The Phase-1 preprocessing built features over **regular-season games from
2004-05 on** (``game_id`` prefix ``002``) drawn **only** from Walsh
(``kaggle_historic``). We replay under the same *shape* filter by default
(``regular_season_only=True``) for two reasons: (1) it makes the reconstruction
exact, and (2) the model only ever saw regular-season rolling states, so feeding
it regular-season form keeps inputs in-distribution — even when predicting a
playoff game, we use each team's end-of-regular-season form.

The one deliberate widening: inference reads **both** historic Kaggle sources
(``kaggle_historic`` + ``kaggle_moore``), while training stays
``kaggle_historic``-only. Walsh stops at 2022-23; Moore carries 2023-24 onward
(incl. the live season). Without Moore, a 2025-26 matchup would be reconstructed
from each team's **April-2023** form — materially stale. Because the two sources
are temporally complementary in Mongo and land in identical top-level fields,
``build_score_based_features`` consumes the concatenation unchanged, so the
features stay training-identical in shape — only their *recency* improves. The
``diagnostics`` block reports which source supplied each team's most recent game
so callers can see, per prediction, whether the form is Walsh-historic or Moore-
current.

What happens when a team has fewer than the rolling window of games?
--------------------------------------------------------------------
The rolling features use ``min_periods=1``, so the path **never crashes** on
thin history — it degrades gracefully:

* **≥ window games** (10): full-confidence rolling mean.
* **1 .. window-1 games**: mean over whatever games exist (wider variance). We
  emit a low-confidence WARNING naming the team and its game count.
* **0 prior games** (true cold start — unknown team, or first game ever): the
  feature builder fills league-neutral priors (win_rate 0.5, point_diff 0,
  points 105, rest_days 3, h2h 0.5). The prediction is then essentially the
  model's home-court prior, not a team-specific read — we WARN loudly.

The returned ``diagnostics`` dict carries each team's prior-game count and a
``low_confidence`` flag so callers (and the demo notebook) can surface it.
"""

import argparse
import logging
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
import pymongo.errors

from src.data.schema import SOURCE_KAGGLE, SOURCE_MOORE
from src.features.score_based import ROLLING_WINDOWS, build_score_based_features
from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

DB_NAME = "nba"
COLLECTION_NAME = "games"
MODELS_DIR = Path("data/models/score_based")
MIN_SEASON = "2004-05"  # matches preprocess_score_based.py training universe

# Inference reads BOTH historic Kaggle sources: Walsh (kaggle_historic, ≤2022-23)
# and Moore (kaggle_moore, 2023-24+, incl. the live season). The two are
# temporally complementary in Mongo (no overlapping game_ids), so a team's
# history concatenates cleanly across the 2022-23 → 2023-24 seam.
#
# Training stays kaggle_historic-only — that filter lives in
# preprocess_score_based.py, not here — so widening the *inference* universe
# never leaks into the trained model. nba_api is excluded on purpose (soft-banned
# and sparse; the historic replay is the offline demo path).
INFERENCE_SOURCES = (SOURCE_KAGGLE, SOURCE_MOORE)

# Synthetic primary key for the row we are predicting. Must not collide with any
# real Kaggle game_id (those are 10-digit "00NN..." strings).
SYNTHETIC_GAME_ID = "INFERENCE__TARGET"

# Largest rolling window — a team with fewer prior games than this is flagged.
_FULL_CONFIDENCE_MIN = max(ROLLING_WINDOWS)


def _date_to_season(d: pd.Timestamp) -> str:
    """Map a calendar date to its NBA season label, e.g. 2022-12-30 -> '2022-23'.

    The NBA season spans October–June, so a date in August or later belongs to
    the season starting that year; earlier months belong to the prior season.

    Args:
        d: Date of the game to be predicted.

    Returns:
        Season label in ``YYYY-YY`` form.
    """
    start = d.year if d.month >= 8 else d.year - 1
    return f"{start}-{str(start + 1)[2:]}"


def _load_team_histories(
    home_team: str,
    away_team: str,
    cutoff: pd.Timestamp | None,
    db_name: str,
    regular_season_only: bool,
) -> pd.DataFrame:
    """Pull every game involving either team strictly before ``cutoff``.

    Both teams' *full* schedules (vs all opponents) are needed — rolling, rest
    and season-phase features are grouped per team, so head-to-head games alone
    would not reconstruct them. Head-to-head history is a subset of this pull.

    Args:
        home_team: Home team abbreviation (3 letters).
        away_team: Away team abbreviation (3 letters).
        cutoff: Exclusive upper bound on game date; ``None`` pulls all history
            (used by ``date='latest'`` to discover the most recent game first).
        db_name: MongoDB database name.
        regular_season_only: Restrict to regular-season games (``game_id ^002``)
            from ``MIN_SEASON`` on — the training *shape* filter. Note the source
            filter is always both Kaggle sources (``INFERENCE_SOURCES``), one
            wider than training; see the module docstring.

    Returns:
        DataFrame (one row per game) with game_id, date, season, source,
        home_team, away_team, home_score, away_score. Sorted by (date, game_id).

    Raises:
        pymongo.errors.PyMongoError: On Mongo failure.
    """
    query: dict = {
        "source": {"$in": list(INFERENCE_SOURCES)},
        "date": {"$ne": None},
        "$or": [
            {"home_team": {"$in": [home_team, away_team]}},
            {"away_team": {"$in": [home_team, away_team]}},
        ],
    }
    if regular_season_only:
        query["game_id"] = {"$regex": "^002"}
        query["season"] = {"$gte": MIN_SEASON}
    if cutoff is not None:
        # Compare on the ISO date string (dates are stored as 'YYYY-MM-DD').
        query["date"]["$lt"] = cutoff.strftime("%Y-%m-%d")

    projection = {
        "_id": 0,
        "game_id": 1,
        "date": 1,
        "season": 1,
        "source": 1,
        "home_team": 1,
        "away_team": 1,
        "home_score": 1,
        "away_score": 1,
    }
    try:
        coll = get_database(db_name)[COLLECTION_NAME]
        docs = list(coll.find(query, projection))
    except pymongo.errors.PyMongoError as e:
        logger.error("Mongo fetch failed: %s", e)
        raise

    df = pd.DataFrame(docs)
    if df.empty:
        return df
    df["date"] = pd.to_datetime(df["date"])
    return df.sort_values(["date", "game_id"]).reset_index(drop=True)


def _append_synthetic_target(
    history: pd.DataFrame,
    home_team: str,
    away_team: str,
    target_date: pd.Timestamp,
    season: str,
) -> pd.DataFrame:
    """Append the row to be predicted (scores unknown) to the team histories.

    The unknown scores are left as NaN. Because every feature is a ``shift(1)``
    rolling mean, this row's own scores never enter its feature vector, and no
    later game exists to consume them — so they are mathematically inert.
    """
    target = pd.DataFrame(
        [
            {
                "game_id": SYNTHETIC_GAME_ID,
                "date": target_date,
                "season": season,
                "home_team": home_team,
                "away_team": away_team,
                "home_score": np.nan,
                "away_score": np.nan,
            }
        ]
    )
    combined = pd.concat([history, target], ignore_index=True)
    return combined.sort_values(["date", "game_id"]).reset_index(drop=True)


def _latest_game_provenance(
    history: pd.DataFrame, team: str
) -> tuple[str | None, str | None]:
    """Source and date of ``team``'s most recent game in ``history``.

    Tells the caller whether the rolling state feeding the prediction was built
    from Walsh-historic (``kaggle_historic``) or Moore-current (``kaggle_moore``)
    data — the heart of the "is this form stale?" check. History is pre-sorted
    by (date, game_id), so the last matching row is the most recent.

    Args:
        history: Per-game history for both teams (sorted ascending).
        team: Team abbreviation to look up.

    Returns:
        ``(source, date_iso)`` of the team's last game, or ``(None, None)`` if
        the team has no prior games (cold start).
    """
    if history.empty:
        return None, None
    mask = (history["home_team"] == team) | (history["away_team"] == team)
    if not mask.any():
        return None, None
    last = history[mask].iloc[-1]
    return last["source"], last["date"].date().isoformat()


def build_inference_row(
    home_team: str,
    away_team: str,
    date: str = "latest",
    db_name: str = DB_NAME,
    regular_season_only: bool = True,
) -> tuple[pd.DataFrame, dict, dict]:
    """Reconstruct the feature vector for a single hypothetical matchup.

    Args:
        home_team: Home team abbreviation, e.g. ``"DEN"``.
        away_team: Away team abbreviation, e.g. ``"MIA"``.
        date: ``"YYYY-MM-DD"`` of the game, or ``"latest"`` to predict the next
            hypothetical game using each team's most recent state.
        db_name: MongoDB database name.
        regular_season_only: Replay under the training filter (recommended).

    Returns:
        Tuple ``(features_row, meta, diagnostics)``:
            * features_row: one-row DataFrame produced by the standard feature
              builder (still includes meta + target columns; caller selects
              ``feature_cols``).
            * meta: ``{home_team, away_team, target_date, season}``.
            * diagnostics: ``{n_prior_home, n_prior_away, low_confidence,
              cold_start_home, cold_start_away, latest_source_home,
              latest_date_home, latest_source_away, latest_date_away}`` — the
              ``latest_*`` fields name the source/date of each team's most recent
              game (``kaggle_moore`` = current form, ``kaggle_historic`` = Walsh).

    Raises:
        ValueError: If both teams have zero prior games (nothing to predict on).
    """
    home_team, away_team = home_team.upper(), away_team.upper()

    if date == "latest":
        full = _load_team_histories(
            home_team, away_team, None, db_name, regular_season_only
        )
        if full.empty:
            raise ValueError(
                f"No games found for {home_team!r}/{away_team!r} — check "
                "abbreviations and Mongo state."
            )
        # Predict the day after the most recent game either team played.
        target_date = full["date"].max() + pd.Timedelta(days=1)
        history = full
    else:
        target_date = pd.to_datetime(date)
        history = _load_team_histories(
            home_team, away_team, target_date, db_name, regular_season_only
        )

    season = _date_to_season(target_date)

    n_prior_home = (
        0
        if history.empty
        else int(
            (
                (history["home_team"] == home_team)
                | (history["away_team"] == home_team)
            ).sum()
        )
    )
    n_prior_away = (
        0
        if history.empty
        else int(
            (
                (history["home_team"] == away_team)
                | (history["away_team"] == away_team)
            ).sum()
        )
    )

    cold_home, cold_away = n_prior_home == 0, n_prior_away == 0
    if cold_home or cold_away:
        cold = [t for t, c in ((home_team, cold_home), (away_team, cold_away)) if c]
        logger.warning(
            "COLD START — no prior games for %s; falling back to league-neutral "
            "priors. Prediction reflects the home-court prior, not team form.",
            ", ".join(cold),
        )
    if cold_home and cold_away:
        raise ValueError(
            f"Both {home_team} and {away_team} have zero prior games — refusing "
            "to emit a meaningless all-priors prediction."
        )

    low_conf = (0 < n_prior_home < _FULL_CONFIDENCE_MIN) or (
        0 < n_prior_away < _FULL_CONFIDENCE_MIN
    )
    if low_conf:
        logger.warning(
            "LOW CONFIDENCE — rolling window is %d games but %s has %d / %s has "
            "%d prior games. Features are means over fewer games (higher variance).",
            _FULL_CONFIDENCE_MIN,
            home_team,
            n_prior_home,
            away_team,
            n_prior_away,
        )

    combined = _append_synthetic_target(
        history, home_team, away_team, target_date, season
    )
    features = build_score_based_features(combined)
    row = features[features["game_id"] == SYNTHETIC_GAME_ID]
    if len(row) != 1:
        raise RuntimeError(
            f"Expected exactly one synthetic feature row, got {len(row)}"
        )

    meta = {
        "home_team": home_team,
        "away_team": away_team,
        "target_date": target_date.date().isoformat(),
        "season": season,
    }
    src_home, date_home = _latest_game_provenance(history, home_team)
    src_away, date_away = _latest_game_provenance(history, away_team)
    diagnostics = {
        "n_prior_home": n_prior_home,
        "n_prior_away": n_prior_away,
        "low_confidence": low_conf,
        "cold_start_home": cold_home,
        "cold_start_away": cold_away,
        "latest_source_home": src_home,
        "latest_date_home": date_home,
        "latest_source_away": src_away,
        "latest_date_away": date_away,
    }
    return row.reset_index(drop=True), meta, diagnostics


def _load_model(model_name: str, models_dir: Path) -> tuple[object, list[str]]:
    """Load a fitted pipeline and its training feature-column order."""
    model_path = models_dir / f"{model_name}.joblib"
    cols_path = models_dir / "feature_cols.joblib"
    if not model_path.exists():
        raise FileNotFoundError(
            f"{model_path} not found — train first: python -m src.models.train_score_based"
        )
    if not cols_path.exists():
        raise FileNotFoundError(f"{cols_path} not found — retrain to regenerate it.")
    return joblib.load(model_path), joblib.load(cols_path)


def predict_matchup(
    home_team: str,
    away_team: str,
    date: str = "latest",
    model_name: str = "randomforest",
    db_name: str = DB_NAME,
    models_dir: Path = MODELS_DIR,
    regular_season_only: bool = True,
) -> dict:
    """Predict the home-win probability for a single matchup.

    Args:
        home_team: Home team abbreviation.
        away_team: Away team abbreviation.
        date: ``"YYYY-MM-DD"`` or ``"latest"``.
        model_name: ``"randomforest"`` (default) or ``"xgboost"``.
        db_name: MongoDB database name.
        models_dir: Directory holding the fitted pipelines + feature_cols.joblib.
        regular_season_only: Replay under the training filter (recommended).

    Returns:
        Dict with ``home_win_prob``, ``away_win_prob``, ``predicted_winner``,
        plus the ``meta`` and ``diagnostics`` blocks and the ``feature_vector``.
    """
    pipeline, feature_cols = _load_model(model_name, models_dir)
    row, meta, diagnostics = build_inference_row(
        home_team, away_team, date, db_name, regular_season_only
    )

    missing = set(feature_cols) - set(row.columns)
    if missing:
        raise ValueError(f"Reconstructed row is missing features: {sorted(missing)}")

    X = row[feature_cols]
    home_prob = float(pipeline.predict_proba(X)[0, 1])

    return {
        "home_win_prob": home_prob,
        "away_win_prob": 1.0 - home_prob,
        "predicted_winner": meta["home_team"]
        if home_prob >= 0.5
        else meta["away_team"],
        "model": model_name,
        "meta": meta,
        "diagnostics": diagnostics,
        "feature_vector": X.iloc[0].to_dict(),
    }


def _render(result: dict) -> None:
    """Print a compact, demo-friendly summary of a prediction."""
    m, d = result["meta"], result["diagnostics"]
    home, away = m["home_team"], m["away_team"]
    home_pct = result["home_win_prob"] * 100
    away_pct = result["away_win_prob"] * 100

    bar_len = 24
    print(f"\n{'═' * 52}")
    print(f"  {away} (Away)  @  {home} (Home)   —   {m['target_date']} ({m['season']})")
    print(f"{'─' * 52}")
    print(
        f"  {home:<5} (Home) Win  {home_pct:5.1f}%  {'█' * round(home_pct / 100 * bar_len)}"
    )
    print(
        f"  {away:<5} (Away) Win  {away_pct:5.1f}%  {'█' * round(away_pct / 100 * bar_len)}"
    )
    print(f"{'─' * 52}")
    print(
        f"  Predicted winner: {result['predicted_winner']}   |   model: {result['model']}"
    )
    print(
        f"  Prior games — {home}: {d['n_prior_home']}  {away}: {d['n_prior_away']}"
        + ("   ⚠ LOW CONFIDENCE" if d["low_confidence"] else "")
        + ("   ⚠ COLD START" if (d["cold_start_home"] or d["cold_start_away"]) else "")
    )
    print(
        f"  Form source  — {home}: {d['latest_source_home']} ({d['latest_date_home']})"
        f"   {away}: {d['latest_source_away']} ({d['latest_date_away']})"
    )
    print(f"{'═' * 52}\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Predict an NBA matchup with the Phase-1 score-based model."
    )
    parser.add_argument("home", help="Home team abbreviation, e.g. DEN")
    parser.add_argument("away", help="Away team abbreviation, e.g. MIA")
    parser.add_argument(
        "--date", default="latest", help="YYYY-MM-DD or 'latest' (default: latest)"
    )
    parser.add_argument(
        "--model", default="randomforest", choices=["randomforest", "xgboost"]
    )
    parser.add_argument(
        "--include-playoffs",
        action="store_true",
        help="Replay over playoff games too (off by default — training was "
        "regular-season-only, so this leaves the model's training universe).",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    result = predict_matchup(
        args.home,
        args.away,
        date=args.date,
        model_name=args.model,
        regular_season_only=not args.include_playoffs,
    )
    _render(result)


if __name__ == "__main__":
    main()
