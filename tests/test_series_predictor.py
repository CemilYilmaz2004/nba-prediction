"""Tests for src/models/series_predictor.py — pure aggregation, no DB/model.

These exercise the two aggregation methods (analytic 3a, Monte Carlo 3b) on
known inputs. The game-predictor layer (Mongo + fitted RF) is not touched.
"""

import math

import pytest

from src.models.series_predictor import (
    SERIES_LENGTHS,
    aggregate_series_analytic,
    aggregate_series_monte_carlo,
    conditional_series_win_prob,
    series_outcome_distribution,
    series_win_prob_trajectory,
)


def _fair_length_prob(k: int) -> float:
    """Closed-form P(best-of-7 lasts exactly k games) when every game is a coin flip.

    A series ends at game k iff one side has its 4th win in game k and exactly 3
    wins among the first k-1 — either side can be that team:
        2 * C(k-1, 3) * 0.5**k
    """
    return 2 * math.comb(k - 1, 3) * 0.5 ** k


class TestAnalyticDistribution:
    def test_outcomes_sum_to_one(self):
        outcomes = series_outcome_distribution(0.638, 0.459)
        assert sum(outcomes.values()) == pytest.approx(1.0)

    def test_lengths_are_4_to_7_only(self):
        outcomes = series_outcome_distribution(0.7, 0.4)
        assert {length for _, length in outcomes} <= set(SERIES_LENGTHS)

    def test_fair_series_is_symmetric(self):
        # Venue is irrelevant when both venue probs are 0.5 → exactly even series.
        res = aggregate_series_analytic(0.5, 0.5)
        assert res["p_series_seed"] == pytest.approx(0.5)
        assert res["p_series_other"] == pytest.approx(0.5)

    def test_fair_series_length_matches_closed_form(self):
        res = aggregate_series_analytic(0.5, 0.5)
        for k in SERIES_LENGTHS:
            assert res["length_dist"][k] == pytest.approx(_fair_length_prob(k))

    def test_length_dist_sums_to_one(self):
        res = aggregate_series_analytic(0.638, 0.459)
        assert sum(res["length_dist"].values()) == pytest.approx(1.0)

    def test_certain_seed_sweep(self):
        # Seed always wins every game → sweeps in 4 with probability 1.
        res = aggregate_series_analytic(1.0, 1.0)
        assert res["p_series_seed"] == pytest.approx(1.0)
        assert res["length_dist"][4] == pytest.approx(1.0)
        assert res["most_likely_outcome"] == ("seed", 4)

    def test_certain_other_sweep(self):
        # Seed never wins → opponent sweeps in 4.
        res = aggregate_series_analytic(0.0, 0.0)
        assert res["p_series_seed"] == pytest.approx(0.0)
        assert res["length_dist"][4] == pytest.approx(1.0)
        assert res["most_likely_outcome"] == ("other", 4)

    def test_stronger_seed_wins_series_more_often(self):
        weak = aggregate_series_analytic(0.55, 0.45)["p_series_seed"]
        strong = aggregate_series_analytic(0.75, 0.60)["p_series_seed"]
        assert strong > weak > 0.5

    def test_rejects_out_of_range_prob(self):
        with pytest.raises(ValueError):
            series_outcome_distribution(1.2, 0.5)


class TestMonteCarloCrossCheck:
    @pytest.mark.parametrize(
        "p_home,p_away",
        [(0.5, 0.5), (0.638, 0.459), (0.75, 0.40), (0.6456, 0.4504)],
    )
    def test_mc_agrees_with_analytic(self, p_home, p_away):
        analytic = aggregate_series_analytic(p_home, p_away)
        mc = aggregate_series_monte_carlo(p_home, p_away, n_runs=200_000, random_state=42)
        # Up to sampling noise — this agreement is itself a validation result.
        assert mc["p_series_seed"] == pytest.approx(analytic["p_series_seed"], abs=0.01)
        for k in SERIES_LENGTHS:
            assert mc["length_dist"][k] == pytest.approx(
                analytic["length_dist"][k], abs=0.01
            )

    def test_mc_is_reproducible(self):
        a = aggregate_series_monte_carlo(0.638, 0.459, n_runs=50_000, random_state=42)
        b = aggregate_series_monte_carlo(0.638, 0.459, n_runs=50_000, random_state=42)
        assert a["p_series_seed"] == b["p_series_seed"]

    def test_mc_length_dist_sums_to_one(self):
        mc = aggregate_series_monte_carlo(0.638, 0.459, n_runs=50_000)
        assert sum(mc["length_dist"].values()) == pytest.approx(1.0)


class TestConditionalWinProb:
    def test_state_0_0_equals_full_series(self):
        # Conditioning on the empty state must reproduce the from-scratch value.
        full = aggregate_series_analytic(0.6456, 0.4504)["p_series_seed"]
        cond = conditional_series_win_prob(0, 0, 0.6456, 0.4504)
        assert cond == pytest.approx(full)

    def test_seed_clinched_is_certain(self):
        assert conditional_series_win_prob(4, 2, 0.6456, 0.4504) == pytest.approx(1.0)

    def test_other_clinched_is_zero(self):
        assert conditional_series_win_prob(1, 4, 0.6456, 0.4504) == pytest.approx(0.0)

    def test_trailing_lowers_prob(self):
        # Falling behind 0-2 must drop the seed's series prob below the 0-0 value.
        start = conditional_series_win_prob(0, 0, 0.6456, 0.4504)
        behind = conditional_series_win_prob(0, 2, 0.6456, 0.4504)
        assert behind < start

    def test_consistency_with_one_game_recursion(self):
        # f(ws,wo) must equal p·f(ws+1,wo) + (1−p)·f(ws,wo+1) for the next game.
        p_home, p_away = 0.6456, 0.4504
        # State 0-0 → game 1 is a seed-home game (2-2-1-1-1).
        p_game1 = p_home
        manual = (
            p_game1 * conditional_series_win_prob(1, 0, p_home, p_away)
            + (1 - p_game1) * conditional_series_win_prob(0, 1, p_home, p_away)
        )
        assert conditional_series_win_prob(0, 0, p_home, p_away) == pytest.approx(manual)

    def test_rejects_out_of_range_prob(self):
        with pytest.raises(ValueError):
            conditional_series_win_prob(0, 0, 1.5, 0.5)

    def test_rejects_invalid_state(self):
        with pytest.raises(ValueError):
            conditional_series_win_prob(4, 4, 0.5, 0.5)


class TestTrajectory:
    def test_trajectory_length_includes_pre_series_node(self):
        traj = series_win_prob_trajectory("LLWLL", 0.6456, 0.4504)
        assert len(traj) == 6  # pre-series + 5 games
        assert traj[0]["game"] == 0 and traj[0]["last_result"] is None

    def test_trajectory_states_advance_correctly(self):
        traj = series_win_prob_trajectory("LLWLL", 0.6456, 0.4504)
        states = [(n["w_seed"], n["w_other"]) for n in traj]
        assert states == [(0, 0), (0, 1), (0, 2), (1, 2), (1, 3), (1, 4)]

    def test_trajectory_ends_at_zero_when_seed_eliminated(self):
        traj = series_win_prob_trajectory("LLWLL", 0.6456, 0.4504)
        assert traj[-1]["p_series_seed"] == pytest.approx(0.0)

    def test_trajectory_first_node_matches_full_series(self):
        traj = series_win_prob_trajectory("LLWLL", 0.6456, 0.4504)
        full = aggregate_series_analytic(0.6456, 0.4504)["p_series_seed"]
        assert traj[0]["p_series_seed"] == pytest.approx(full)

    def test_rejects_unknown_result_char(self):
        with pytest.raises(ValueError):
            series_win_prob_trajectory("LLXLL", 0.6456, 0.4504)

    def test_rejects_overlong_series(self):
        # A clinch at the 4th seed win means no 5th seed win can follow.
        with pytest.raises(ValueError):
            series_win_prob_trajectory("WWWWW", 0.6456, 0.4504)
