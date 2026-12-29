"""Validate the score-based inference path two ways.

1. EXACT-MATCH CORRECTNESS PROOF
   For a sample of 2022-23 regular-season test games (games that are in the
   feature parquet and thus in the model's test set), reconstruct the feature
   vector via the inference path and compare the resulting home-win probability
   to the probability the model assigns to the *stored* feature row. These must
   agree to floating-point tolerance — that is the proof that inference rebuilds
   training-identical features.

   Note on why the Finals can't be used here: the Finals are playoff games
   (game_id ^004, June 2023) and the parquet is regular-season-only (^002), so
   no stored feature row exists to compare against. Hence the proof runs on
   regular-season test games (including the on-theme Dec-2022 DEN–MIA meeting).

2. FINALS REPLAY DEMO (backup demo, not an exact-match proof)
   Predict each game of the 2023 Finals (DEN vs MIA) using each team's
   end-of-regular-season form, and compare to the actual outcome.

Run: python -m scripts.validate_inference
"""

import logging

import joblib
import pandas as pd

from src.models.predict_score_based import (
    MODELS_DIR,
    build_inference_row,
    predict_matchup,
)

logger = logging.getLogger(__name__)

FEATURE_FILE = "data/processed/score_based/features.parquet"
TOLERANCE = 1e-9


def _load_test_games() -> pd.DataFrame:
    """Stored 2022-23 (test season) feature rows, with home/away teams attached.

    The parquet holds only game_id (not team abbreviations), so we re-derive
    home/away by joining against the team labels via a second source: we read
    them straight from Mongo for the sampled game_ids.
    """
    df = pd.read_parquet(FEATURE_FILE)
    df = df[df["season"] == "2022-23"].reset_index(drop=True)
    return df


def _attach_teams(game_ids: list[str]) -> dict[str, tuple[str, str]]:
    """game_id -> (home_team, away_team) from Mongo for the sampled games."""
    from src.utils.mongodb_client import get_database

    coll = get_database("nba")["games"]
    docs = coll.find(
        {"source": "kaggle_historic", "game_id": {"$in": game_ids}},
        {"_id": 0, "game_id": 1, "home_team": 1, "away_team": 1, "date": 1},
    )
    return {d["game_id"]: (d["home_team"], d["away_team"], d["date"]) for d in docs}


def prove_exact_match(n_sample: int = 25) -> bool:
    """Reconstruct features for sampled test games; compare model probabilities.

    Returns True iff every sampled game matches within TOLERANCE.
    """
    pipeline = joblib.load(MODELS_DIR / "randomforest.joblib")
    feature_cols = joblib.load(MODELS_DIR / "feature_cols.joblib")

    test = _load_test_games()
    # Always include the Dec-2022 DEN–MIA regular-season meeting if present.
    den_mia = test[test["game_id"] == "0022200535"]
    sample = test.sample(n=min(n_sample, len(test)), random_state=42)
    sample = pd.concat([den_mia, sample]).drop_duplicates("game_id")

    teams = _attach_teams(sample["game_id"].tolist())

    print(f"\n{'=' * 78}")
    print("  EXACT-MATCH CORRECTNESS PROOF  (2022-23 regular-season test games)")
    print(f"{'=' * 78}")
    print(f"  {'game_id':<12} {'matchup':<14} {'date':<12} "
          f"{'stored P':>9} {'infer P':>9} {'|Δ|':>10}")
    print(f"  {'-' * 72}")

    max_diff = 0.0
    all_ok = True
    for _, grow in sample.iterrows():
        gid = grow["game_id"]
        if gid not in teams:
            continue
        home, away, gdate = teams[gid]

        stored_prob = float(
            pipeline.predict_proba(grow[feature_cols].to_frame().T)[0, 1]
        )
        row, _, _ = build_inference_row(home, away, date=gdate, regular_season_only=True)
        infer_prob = float(pipeline.predict_proba(row[feature_cols])[0, 1])

        diff = abs(stored_prob - infer_prob)
        max_diff = max(max_diff, diff)
        ok = diff < TOLERANCE
        all_ok &= ok
        flag = "OK" if ok else "MISMATCH"
        print(f"  {gid:<12} {f'{away}@{home}':<14} {gdate:<12} "
              f"{stored_prob:9.6f} {infer_prob:9.6f} {diff:10.2e}  {flag}")

    print(f"  {'-' * 72}")
    print(f"  games checked: {len(sample)}   max |Δ|: {max_diff:.2e}   "
          f"tolerance: {TOLERANCE:.0e}   ->  {'PASS' if all_ok else 'FAIL'}")
    print(f"{'=' * 78}\n")
    return all_ok


# 2023 NBA Finals — (home, away, actual home win?) per game.
FINALS_2023 = [
    ("DEN", "MIA", "2023-06-01", True),   # G1: DEN 104–93
    ("DEN", "MIA", "2023-06-04", False),  # G2: DEN 108–111
    ("MIA", "DEN", "2023-06-07", False),  # G3: MIA 94–109
    ("MIA", "DEN", "2023-06-09", False),  # G4: MIA 95–108
    ("DEN", "MIA", "2023-06-12", True),   # G5: DEN 94–89 (DEN wins series 4–1)
]


def replay_finals() -> None:
    """Predict each 2023 Finals game from end-of-regular-season form."""
    print(f"\n{'=' * 78}")
    print("  FINALS REPLAY DEMO — 2023 NBA Finals (DEN beat MIA 4–1)")
    print("  Inputs: each team's regular-season form (model's training universe)")
    print(f"{'=' * 78}")
    print(f"  {'game':<6} {'matchup':<14} {'date':<12} "
          f"{'P(home win)':>12} {'pred':>6} {'actual':>8} {'hit':>5}")
    print(f"  {'-' * 72}")

    hits = 0
    for i, (home, away, date, home_won) in enumerate(FINALS_2023, start=1):
        res = predict_matchup(home, away, date=date, regular_season_only=True)
        p_home = res["home_win_prob"]
        pred_home = p_home >= 0.5
        actual = home if home_won else away
        pred = home if pred_home else away
        hit = pred == actual
        hits += hit
        print(f"  G{i:<5} {f'{away}@{home}':<14} {date:<12} "
              f"{p_home:12.3f} {pred:>6} {actual:>8} {'✓' if hit else '✗':>5}")

    print(f"  {'-' * 72}")
    print(f"  game-level accuracy: {hits}/{len(FINALS_2023)}")
    print("  (Same regular-season form for all 5 games; the swing is home-court "
          "advantage as the venue alternates.)")
    print(f"{'=' * 78}\n")


def main() -> None:
    logging.basicConfig(level=logging.WARNING, format="%(levelname)s | %(message)s")
    ok = prove_exact_match()
    replay_finals()
    if not ok:
        raise SystemExit("Exact-match proof FAILED — inference diverges from training.")


if __name__ == "__main__":
    main()
