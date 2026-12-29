"""Best-of-7 series predictor — a second analytic layer on the game predictor.

The Phase-1 model (``predict_score_based.predict_matchup``) is a *game-to-game*
predictor: it returns P(home wins) for a single game. An NBA playoff series is
best-of-7, and so far we aggregate it only **naively** ("home team favoured in
each game → count home games", see ``reports/live_predictions_2026.md``) — a
rule of thumb, not a series model.

This module closes that gap as a **second layer** on top of the unchanged game
predictor (no new feature math, no re-training — see
``docs/series_predictor_concept.md``):

    [Layer 2]  series predictor  →  P(seed wins series), length distribution
                   ▲ consumes per-game probs + home-court pattern
    [Layer 1]  game predictor    →  P(home wins) per single game   (existing)

Because the game predictor sees both teams with **fixed end-of-regular-season
form**, the per-game probability depends *only on venue*. So two numbers suffice:

* ``p_home`` = P(higher seed wins **at home**)
* ``p_away`` = P(higher seed wins **away**)

Best-of-7 home-court is the **2-2-1-1-1** pattern: the higher seed hosts games
1, 2, 5, 7; the opponent hosts 3, 4, 6. The game→venue mapping is deterministic
from the game number (= current win total + 1).

Two aggregation methods are provided and must agree:

* **Analytic recursion** (primary): exact enumeration over the series-state
  tree ``f(w_seed, w_other)`` — deterministic, reproducible (no seed needed),
  trivially cheap at ≤ 2⁷ paths.
* **Monte Carlo** (cross-check): simulate N series with venue-dependent
  Bernoulli draws. Carries sampling noise → ``random_state=42`` (project
  convention). Agreement with the analytic value (up to MC noise) is itself a
  small validation result, in the spirit of the 0/330 cross-source check.

This predictor **inherits** the documented home-court-prior limitation (it turns
two venue probabilities into a clean series probability); it does not fix it.
"""

import argparse
import logging
from collections import defaultdict
from pathlib import Path

import numpy as np

from src.models.predict_score_based import MODELS_DIR, predict_matchup

logger = logging.getLogger(__name__)

# Best-of-7 2-2-1-1-1: the higher seed hosts these game numbers (1-indexed).
SEED_HOME_GAMES: frozenset[int] = frozenset({1, 2, 5, 7})
WINS_NEEDED: int = 4
SERIES_LENGTHS: tuple[int, ...] = (4, 5, 6, 7)

# Analytic vs Monte-Carlo agreement tolerance (cross-check assertion).
MC_AGREEMENT_TOL: float = 0.01
DEFAULT_MC_RUNS: int = 100_000
DEFAULT_RANDOM_STATE: int = 42


def _game_win_prob_for_seed(game_number: int, p_home: float, p_away: float) -> float:
    """Probability the higher seed wins game ``game_number`` given the venue.

    Args:
        game_number: 1-indexed game number within the series.
        p_home: P(seed wins) when the seed is at home.
        p_away: P(seed wins) when the seed is away.

    Returns:
        ``p_home`` if the seed hosts this game, else ``p_away``.
    """
    return p_home if game_number in SEED_HOME_GAMES else p_away


def series_outcome_distribution(
    p_home: float, p_away: float
) -> dict[tuple[str, int], float]:
    """Exact probability of every terminal series outcome (analytic, method 3a).

    Enumerates the full series-state tree by recursion over the running score
    ``(w_seed, w_other)``; each leaf (a team reaching ``WINS_NEEDED``) accrues
    its path probability, keyed by ``(winner, total_games_played)``.

    Args:
        p_home: P(higher seed wins a home game), in ``[0, 1]``.
        p_away: P(higher seed wins an away game), in ``[0, 1]``.

    Returns:
        Mapping ``{(winner, length): probability}`` where ``winner`` is
        ``"seed"`` or ``"other"`` and ``length`` ∈ {4, 5, 6, 7}. Probabilities
        sum to 1.0 (up to floating point).
    """
    if not (0.0 <= p_home <= 1.0 and 0.0 <= p_away <= 1.0):
        raise ValueError(f"probabilities must be in [0,1]: p_home={p_home}, p_away={p_away}")

    outcomes: dict[tuple[str, int], float] = defaultdict(float)

    def recurse(w_seed: int, w_other: int, prob: float) -> None:
        if w_seed == WINS_NEEDED:
            outcomes[("seed", w_seed + w_other)] += prob
            return
        if w_other == WINS_NEEDED:
            outcomes[("other", w_seed + w_other)] += prob
            return
        game_number = w_seed + w_other + 1
        p = _game_win_prob_for_seed(game_number, p_home, p_away)
        recurse(w_seed + 1, w_other, prob * p)
        recurse(w_seed, w_other + 1, prob * (1.0 - p))

    recurse(0, 0, 1.0)
    return dict(outcomes)


def conditional_series_win_prob(
    w_seed: int, w_other: int, p_home: float, p_away: float
) -> float:
    """P(higher seed wins the series) given the *current* series state (analytic).

    Same Markov recursion as :func:`series_outcome_distribution`, but evaluated
    from an arbitrary partial state instead of 0-0. Only the recursion's
    **start point** moves — the model and the per-game probabilities are
    unchanged. This is what powers the retrospective conditional-update
    trajectory (each played game shifts the state; the per-game probs stay
    frozen at the documented snapshot — see ``reports/live_predictions_2026.md``).

    Args:
        w_seed: Wins the higher seed already has (0..4).
        w_other: Wins the opponent already has (0..4).
        p_home: P(higher seed wins a home game), in ``[0, 1]``.
        p_away: P(higher seed wins an away game), in ``[0, 1]``.

    Returns:
        P(seed wins the series) from this state: 1.0 if the seed already has
        ``WINS_NEEDED``, 0.0 if the opponent does, else the recursive value.

    Raises:
        ValueError: if a probability is outside ``[0, 1]`` or a state is invalid.
    """
    if not (0.0 <= p_home <= 1.0 and 0.0 <= p_away <= 1.0):
        raise ValueError(f"probabilities must be in [0,1]: p_home={p_home}, p_away={p_away}")
    if not (0 <= w_seed <= WINS_NEEDED and 0 <= w_other <= WINS_NEEDED):
        raise ValueError(f"invalid series state: w_seed={w_seed}, w_other={w_other}")
    if w_seed == WINS_NEEDED and w_other == WINS_NEEDED:
        raise ValueError("both teams cannot reach WINS_NEEDED")

    def f(ws: int, wo: int) -> float:
        if ws == WINS_NEEDED:
            return 1.0
        if wo == WINS_NEEDED:
            return 0.0
        game_number = ws + wo + 1
        p = _game_win_prob_for_seed(game_number, p_home, p_away)
        return p * f(ws + 1, wo) + (1.0 - p) * f(ws, wo + 1)

    return f(w_seed, w_other)


def series_win_prob_trajectory(
    seed_results: str, p_home: float, p_away: float
) -> list[dict]:
    """Conditional P(seed wins series) after each played game (retrospective).

    Walks the real series game-by-game, advancing the Markov state by the
    higher seed's actual result, and records the conditional series-win
    probability *before* game 1 (state 0-0) and *after* every played game.

    Args:
        seed_results: The higher seed's per-game outcomes in order, as a string
            of ``"W"``/``"L"`` (e.g. ``"LLWLL"`` for a 1-4 series loss).
        p_home: Frozen P(seed wins a home game) from the documented snapshot.
        p_away: Frozen P(seed wins an away game) from the documented snapshot.

    Returns:
        One dict per node ``{game, w_seed, w_other, p_series_seed, last_result}``
        where ``game`` is 0 (pre-series) … N, and ``last_result`` is ``None``
        for the pre-series node else ``"W"``/``"L"``.

    Raises:
        ValueError: on an unknown result character or a series that runs past
            its decision (more games than the clinch allows).
    """
    seed_results = seed_results.upper()
    w_seed = w_other = 0
    trajectory = [{
        "game": 0,
        "w_seed": w_seed,
        "w_other": w_other,
        "p_series_seed": conditional_series_win_prob(w_seed, w_other, p_home, p_away),
        "last_result": None,
    }]
    for i, r in enumerate(seed_results, start=1):
        if w_seed == WINS_NEEDED or w_other == WINS_NEEDED:
            raise ValueError(f"series already decided before game {i}: {seed_results!r}")
        if r == "W":
            w_seed += 1
        elif r == "L":
            w_other += 1
        else:
            raise ValueError(f"result must be 'W' or 'L', got {r!r}")
        trajectory.append({
            "game": i,
            "w_seed": w_seed,
            "w_other": w_other,
            "p_series_seed": conditional_series_win_prob(w_seed, w_other, p_home, p_away),
            "last_result": r,
        })
    return trajectory


def aggregate_series_analytic(p_home: float, p_away: float) -> dict:
    """Series-win probability + length distribution via exact enumeration (3a).

    Args:
        p_home: P(higher seed wins a home game).
        p_away: P(higher seed wins an away game).

    Returns:
        Dict with ``p_series_seed``, ``p_series_other``, ``length_dist``
        (``{4..7: prob}``), ``expected_length`` and ``most_likely_outcome``
        (``(winner, length)``).
    """
    outcomes = series_outcome_distribution(p_home, p_away)

    p_series_seed = sum(p for (winner, _), p in outcomes.items() if winner == "seed")
    length_dist = {k: 0.0 for k in SERIES_LENGTHS}
    for (_, length), p in outcomes.items():
        length_dist[length] += p

    expected_length = sum(k * p for k, p in length_dist.items())
    most_likely = max(outcomes.items(), key=lambda kv: kv[1])[0]

    return {
        "p_series_seed": p_series_seed,
        "p_series_other": 1.0 - p_series_seed,
        "length_dist": length_dist,
        "expected_length": expected_length,
        "most_likely_outcome": most_likely,
    }


def aggregate_series_monte_carlo(
    p_home: float,
    p_away: float,
    n_runs: int = DEFAULT_MC_RUNS,
    random_state: int = DEFAULT_RANDOM_STATE,
) -> dict:
    """Series-win probability + length distribution via simulation (3b, cross-check).

    Vectorised: every series can last at most 7 games, so we draw an ``(n, 7)``
    uniform matrix, threshold it against the per-game seed-win probability, then
    find the game at which either side first reaches ``WINS_NEEDED``.

    Args:
        p_home: P(higher seed wins a home game).
        p_away: P(higher seed wins an away game).
        n_runs: Number of simulated series.
        random_state: Seed for reproducibility (project convention: 42).

    Returns:
        Same shape as :func:`aggregate_series_analytic`, plus ``n_runs``.
    """
    rng = np.random.default_rng(random_state)

    # Per-game P(seed wins), indexed by game number 1..7.
    p_per_game = np.array(
        [_game_win_prob_for_seed(g, p_home, p_away) for g in range(1, 8)]
    )

    draws = rng.random((n_runs, 7))
    seed_wins_game = draws < p_per_game  # (n, 7) bool: did the seed win game g?

    seed_cum = np.cumsum(seed_wins_game, axis=1)
    other_cum = np.cumsum(~seed_wins_game, axis=1)
    decided = (seed_cum >= WINS_NEEDED) | (other_cum >= WINS_NEEDED)

    end_idx = decided.argmax(axis=1)  # first True column → 0-indexed end game
    lengths = end_idx + 1
    seed_won = seed_cum[np.arange(n_runs), end_idx] >= WINS_NEEDED

    p_series_seed = float(seed_won.mean())
    length_dist = {k: float(np.mean(lengths == k)) for k in SERIES_LENGTHS}
    expected_length = float(lengths.mean())

    # Most likely (winner, length) pair from the simulation.
    counts: dict[tuple[str, int], int] = defaultdict(int)
    for won, length in zip(seed_won, lengths, strict=True):
        counts[("seed" if won else "other", int(length))] += 1
    most_likely = max(counts.items(), key=lambda kv: kv[1])[0]

    return {
        "p_series_seed": p_series_seed,
        "p_series_other": 1.0 - p_series_seed,
        "length_dist": length_dist,
        "expected_length": expected_length,
        "most_likely_outcome": most_likely,
        "n_runs": n_runs,
    }


def predict_series(
    seed_team: str,
    other_team: str,
    date: str = "latest",
    model_name: str = "randomforest",
    models_dir: Path = MODELS_DIR,
    regular_season_only: bool = True,
    mc_runs: int = DEFAULT_MC_RUNS,
    random_state: int = DEFAULT_RANDOM_STATE,
) -> dict:
    """Predict a best-of-7 series between the higher seed and its opponent.

    Calls the **unchanged** game predictor twice (once per venue) to obtain the
    two venue-dependent probabilities, then aggregates analytically (primary)
    and by Monte Carlo (cross-check). The two must agree within
    :data:`MC_AGREEMENT_TOL` — a logged warning fires otherwise.

    Args:
        seed_team: Higher-seed team (holds 2-2-1-1-1 home court), e.g. ``"SAS"``.
        other_team: Lower-seed opponent, e.g. ``"NYK"``.
        date: ``"YYYY-MM-DD"`` or ``"latest"`` (passed to the game predictor).
        model_name: ``"randomforest"`` (default) or ``"xgboost"``.
        models_dir: Directory holding the fitted pipelines.
        regular_season_only: Replay under the training filter (recommended).
        mc_runs: Monte-Carlo sample size.
        random_state: Monte-Carlo seed.

    Returns:
        Dict with ``seed_team``, ``other_team``, ``p_home``, ``p_away``,
        ``analytic`` and ``monte_carlo`` result blocks, ``agreement`` (abs diff
        of the two series probabilities), and ``diagnostics`` passed through
        from the game predictor (form source/date, low_confidence).
    """
    seed_team, other_team = seed_team.upper(), other_team.upper()

    # Layer 1, venue 1: seed at home → P(seed wins at home).
    home_res = predict_matchup(
        seed_team, other_team, date, model_name,
        models_dir=models_dir, regular_season_only=regular_season_only,
    )
    p_home = home_res["home_win_prob"]

    # Layer 1, venue 2: opponent at home → P(seed wins away) = 1 − P(opp at home).
    away_res = predict_matchup(
        other_team, seed_team, date, model_name,
        models_dir=models_dir, regular_season_only=regular_season_only,
    )
    p_away = 1.0 - away_res["home_win_prob"]

    analytic = aggregate_series_analytic(p_home, p_away)
    monte_carlo = aggregate_series_monte_carlo(p_home, p_away, mc_runs, random_state)

    agreement = abs(analytic["p_series_seed"] - monte_carlo["p_series_seed"])
    if agreement > MC_AGREEMENT_TOL:
        logger.warning(
            "Analytic vs Monte-Carlo series prob disagree by %.4f (> %.4f tol) — "
            "check the aggregation.", agreement, MC_AGREEMENT_TOL,
        )

    return {
        "seed_team": seed_team,
        "other_team": other_team,
        "p_home": p_home,
        "p_away": p_away,
        "analytic": analytic,
        "monte_carlo": monte_carlo,
        "agreement": agreement,
        "diagnostics": home_res["diagnostics"],
    }


def _label(winner: str, seed_team: str, other_team: str) -> str:
    """Map an internal ``"seed"``/``"other"`` label to a team abbreviation."""
    return seed_team if winner == "seed" else other_team


def _render(result: dict) -> None:
    """Print a compact, demo-friendly series summary."""
    seed, other = result["seed_team"], result["other_team"]
    a = result["analytic"]
    winner, length = a["most_likely_outcome"]
    p_seed = a["p_series_seed"] * 100

    print(f"\n{'═' * 56}")
    print(f"  SERIES (Best-of-7, 2-2-1-1-1)   {seed} (higher seed)  vs  {other}")
    print(f"{'─' * 56}")
    print(f"  Per-game: P({seed}@home)={result['p_home']:.3f}  "
          f"P({seed}@away)={result['p_away']:.3f}")
    print(f"{'─' * 56}")
    print(f"  P({seed} wins series): {p_seed:5.1f}%   "
          f"P({other} wins series): {100 - p_seed:5.1f}%")
    print(f"  Most likely:  {_label(winner, seed, other)} in {length}")
    print(f"  Expected length: {a['expected_length']:.2f} games")
    print("  Length distribution:")
    for k in SERIES_LENGTHS:
        bar = "█" * round(a["length_dist"][k] * 30)
        print(f"    {k} games  {a['length_dist'][k] * 100:5.1f}%  {bar}")
    print(f"{'─' * 56}")
    print(f"  MC cross-check (n={result['monte_carlo']['n_runs']:,}): "
          f"P({seed})={result['monte_carlo']['p_series_seed'] * 100:.1f}%  "
          f"|Δ analytic|={result['agreement']:.4f}")
    d = result["diagnostics"]
    print(f"  Form: {seed} {d['latest_source_home']} ({d['latest_date_home']})  "
          f"{other} {d['latest_source_away']} ({d['latest_date_away']})"
          + ("   ⚠ LOW CONFIDENCE" if d["low_confidence"] else ""))
    print(f"{'═' * 56}\n")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Predict an NBA best-of-7 series with the score-based model."
    )
    parser.add_argument("seed", help="Higher-seed team (home court), e.g. SAS")
    parser.add_argument("other", help="Lower-seed opponent, e.g. NYK")
    parser.add_argument("--date", default="latest", help="YYYY-MM-DD or 'latest'")
    parser.add_argument(
        "--model", default="randomforest", choices=["randomforest", "xgboost"]
    )
    parser.add_argument("--mc-runs", type=int, default=DEFAULT_MC_RUNS)
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    result = predict_series(
        args.seed, args.other, date=args.date,
        model_name=args.model, mc_runs=args.mc_runs,
    )
    _render(result)


if __name__ == "__main__":
    main()
