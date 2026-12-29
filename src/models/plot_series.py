"""Render the best-of-7 series prediction as a two-panel chart (demo figure).

Left panel:  series-win probability — higher seed vs opponent (horizontal bars).
Right panel: series-length distribution (4/5/6/7 games), **stacked by winner**,
             so both the modal length and who wins at each length are legible.

Consumes the dict from ``series_predictor.predict_series`` (the per-winner length
split is recomputed exactly via ``series_outcome_distribution``). Colours are the
two teams' real palettes — SAS black/silver, NYK blue/orange — held consistent
across both panels.

Usage:
    python -m src.models.plot_series SAS NYK
"""

import argparse
import logging
from pathlib import Path

import matplotlib.pyplot as plt

from src.models.series_predictor import (
    SERIES_LENGTHS,
    predict_series,
    series_outcome_distribution,
)

logger = logging.getLogger(__name__)

OUTPUT_PNG = Path("data/processed/series_prediction_finals2026.png")
OUTPUT_SVG = Path("data/processed/series_prediction_finals2026.svg")

# Team palettes (real colours), consistent across both panels.
SEED_FILL, SEED_EDGE = "#1d1d1b", "#b0b7bc"   # SAS: black / silver
OTHER_FILL, OTHER_EDGE = "#006bb6", "#f58426"  # NYK: blue / orange

DEFAULT_TITLE = (
    "Serien-Prediction NBA Finals 2026 — Pre-Finals-Snapshot "
    "(Datenstand 2026-05-30)"
)
METHOD_NOTE = "Markov-Rekursion, naive Unabhängigkeitsannahme zwischen Spielen"


def plot_series_prediction(
    result: dict,
    output_png: Path = OUTPUT_PNG,
    output_svg: Path | None = OUTPUT_SVG,
    title: str = DEFAULT_TITLE,
) -> Path:
    """Draw and save the two-panel series-prediction figure.

    Args:
        result: Output dict of ``series_predictor.predict_series``.
        output_png: Destination PNG path.
        output_svg: Optional SVG path for slide embedding (``None`` to skip).
        title: Figure suptitle.

    Returns:
        The PNG path written.
    """
    seed, other = result["seed_team"], result["other_team"]
    p_seed = result["analytic"]["p_series_seed"]
    p_other = result["analytic"]["p_series_other"]

    # Exact per-(winner, length) split for the stacked right panel.
    outcomes = series_outcome_distribution(result["p_home"], result["p_away"])
    seed_by_len = [outcomes.get(("seed", k), 0.0) for k in SERIES_LENGTHS]
    other_by_len = [outcomes.get(("other", k), 0.0) for k in SERIES_LENGTHS]

    fig, (ax_win, ax_len) = plt.subplots(
        1, 2, figsize=(12, 5), gridspec_kw={"width_ratios": [1, 1.3]}
    )

    # ---- Left: series-win probability (horizontal bars) --------------------
    teams = [seed, other]
    probs = [p_seed, p_other]
    fills = [SEED_FILL, OTHER_FILL]
    edges = [SEED_EDGE, OTHER_EDGE]
    y = [1, 0]  # seed on top
    ax_win.barh(y, probs, color=fills, edgecolor=edges, linewidth=2.5, height=0.55)
    for yi, p, team in zip(y, probs, teams, strict=True):
        ax_win.text(p + 0.02, yi, f"{p * 100:.1f}%", va="center", ha="left",
                    fontsize=14, fontweight="bold")
        ax_win.text(0.01, yi + 0.34, team, va="center", ha="left",
                    fontsize=11, color="#444")
    ax_win.set_xlim(0, 1)
    ax_win.set_ylim(-0.5, 1.6)
    ax_win.set_yticks([])
    ax_win.set_xlabel("P(Team gewinnt die Serie)")
    ax_win.set_title("Serien-Sieg")
    ax_win.xaxis.set_major_formatter(lambda x, _: f"{x * 100:.0f}%")
    ax_win.grid(True, axis="x", linestyle=":", alpha=0.4)
    ax_win.spines[["top", "right"]].set_visible(False)

    # ---- Right: series-length distribution, stacked by winner --------------
    x = list(SERIES_LENGTHS)
    ax_len.bar(x, seed_by_len, color=SEED_FILL, edgecolor=SEED_EDGE,
               linewidth=1.5, label=f"{seed} gewinnt")
    ax_len.bar(x, other_by_len, bottom=seed_by_len, color=OTHER_FILL,
               edgecolor=OTHER_EDGE, linewidth=1.5, label=f"{other} gewinnt")

    for xi, s, o in zip(x, seed_by_len, other_by_len, strict=True):
        total = s + o
        ax_len.text(xi, total + 0.008, f"{total * 100:.1f}%", ha="center",
                    va="bottom", fontsize=10, fontweight="bold")
        if s > 0.04:  # only label segments wide enough to read
            ax_len.text(xi, s / 2, f"{s * 100:.0f}", ha="center", va="center",
                        fontsize=8, color="white")
        if o > 0.04:
            ax_len.text(xi, s + o / 2, f"{o * 100:.0f}", ha="center", va="center",
                        fontsize=8, color="white")

    max_total = max(s + o for s, o in zip(seed_by_len, other_by_len, strict=True))
    ax_len.set_ylim(0, max_total * 1.18)  # headroom so % labels clear the title
    exp_len = result["analytic"]["expected_length"]
    ax_len.axvline(exp_len, color="gray", linestyle="--", alpha=0.7)
    ax_len.text(0.02, 0.72, f"⌀ {exp_len:.2f} Spiele", transform=ax_len.transAxes,
                color="gray", ha="left", va="top", fontsize=9)
    ax_len.set_xticks(x)
    ax_len.set_xlabel("Serienlänge [Spiele]")
    ax_len.set_ylabel("Wahrscheinlichkeit")
    ax_len.set_title("Serienlänge (gestapelt nach Sieger)")
    ax_len.yaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
    ax_len.grid(True, axis="y", linestyle=":", alpha=0.4)
    ax_len.legend(loc="upper left", frameon=False)
    ax_len.spines[["top", "right"]].set_visible(False)

    # ---- Title + provenance/method footer ----------------------------------
    fig.suptitle(title, fontsize=14, fontweight="bold")
    d = result["diagnostics"]
    footer_method = (
        f"{METHOD_NOTE}  ·  Game-Predictor: RF score_based (RS-only, "
        f"Form {d['latest_source_home']} {d['latest_date_home']})"
    )
    footer_numbers = (
        f"P({seed}@home)={result['p_home']:.3f}  ·  "
        f"P({seed}@away)={result['p_away']:.3f}  ·  "
        f"analytisch ≈ Monte-Carlo, |Δ|={result['agreement']:.4f}"
    )
    fig.text(0.5, 0.035, footer_method, ha="center", va="bottom", fontsize=8, color="gray")
    fig.text(0.5, 0.008, footer_numbers, ha="center", va="bottom", fontsize=8, color="gray")

    fig.tight_layout(rect=(0, 0.08, 1, 0.95))
    fig.savefig(output_png, dpi=150)
    logger.info("Wrote series chart → %s", output_png)
    if output_svg is not None:
        fig.savefig(output_svg)
        logger.info("Wrote series chart (SVG) → %s", output_svg)
    plt.close(fig)
    return output_png


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("seed", help="Higher-seed team (home court), e.g. SAS")
    parser.add_argument("other", help="Lower-seed opponent, e.g. NYK")
    parser.add_argument("--date", default="latest", help="YYYY-MM-DD or 'latest'")
    parser.add_argument(
        "--model", default="randomforest", choices=["randomforest", "xgboost"]
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    result = predict_series(args.seed, args.other, date=args.date, model_name=args.model)
    plot_series_prediction(result)


if __name__ == "__main__":
    main()
