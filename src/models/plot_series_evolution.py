"""Retrospective win-probability evolution of the Finals-2026 series prediction.

Builds the two **Schritt 2e** figures EN BLOC after the series ended, from the
**frozen 06-02 per-game probabilities** — never regenerated (hard ADR
constraint, see ``PROJECT_STATUS.md`` Schritt 2e and
``reports/live_predictions_2026.md``). The only thing that moves game-to-game is
the Markov **start state**; the game predictor is not re-run.

Plot 1 — line:  P(SAS wins series) vs. game number 0…end, annotated with the
                higher seed's actual W/L at each step.
Plot 2 — tree:  the full best-of-7 Markov lattice, every node labelled with the
                conditional P(SAS wins series from that node), coloured by that
                probability, with the actually-played truth path highlighted.

Usage:
    python -m src.models.plot_series_evolution
"""

import argparse
import logging
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib import cm, colors
from matplotlib.lines import Line2D

from src.models.series_predictor import (
    WINS_NEEDED,
    conditional_series_win_prob,
    series_win_prob_trajectory,
)

logger = logging.getLogger(__name__)

# ── Frozen inputs from the documented 06-02 snapshot (RS-only form) ──────────
# These are NOT recomputed here. p_home/p_away come verbatim from
# reports/live_predictions_2026.md (Pre-Finals-Pick 06-02): the game predictor
# saw both teams with identical end-of-RS form, so the per-game prob depends
# only on venue. SAS is the higher seed (2-2-1-1-1 home court: G1/2/5/7).
SEED, OTHER = "SAS", "NYK"
P_HOME = 0.6456  # P(SAS wins at home)
P_AWAY = 0.4504  # P(SAS wins away) = 1 − 0.5496
# Higher-seed (SAS) actual per-game result, in order. NYK won 4-1:
#   G1 @SAS L · G2 @SAS L · G3 @NYK W · G4 @NYK L · G5 @SAS L
SEED_RESULTS = "LLWLL"

OUTPUT_LINE_PNG = Path("data/processed/series_evolution_line_finals2026.png")
OUTPUT_LINE_SVG = Path("data/processed/series_evolution_line_finals2026.svg")
OUTPUT_TREE_PNG = Path("data/processed/series_evolution_tree_finals2026.png")
OUTPUT_TREE_SVG = Path("data/processed/series_evolution_tree_finals2026.svg")

# Team palettes (real colours), consistent with plot_series.py.
SEED_FILL, SEED_EDGE = "#1d1d1b", "#b0b7bc"   # SAS: black / silver
OTHER_FILL, OTHER_EDGE = "#006bb6", "#f58426"  # NYK: blue / orange

# Diverging map: P(SAS) high → SAS-dark, P(SAS) low → NYK-blue.
_NODE_CMAP = colors.LinearSegmentedColormap.from_list(
    "sas_nyk", [OTHER_FILL, "#f2f2f2", SEED_FILL]
)

# Two-line footer (one long line clips on the figure edges).
FOOTER_TOP = (
    f"Markov-Rekursion · eingefrorene 06-02-Pro-Spiel-Probs (ADR — keine "
    f"Neuberechnung) · P({SEED}@home)={P_HOME:.3f} · P({SEED}@away)={P_AWAY:.3f}"
)
FOOTER_BOTTOM = "Game-Predictor: RF score_based (RS-only, Form kaggle_moore 2026-04-12)"


def _draw_footer(fig: plt.Figure) -> None:
    """Write the shared two-line provenance/method footer."""
    fig.text(0.5, 0.028, FOOTER_TOP, ha="center", va="bottom", fontsize=7.5, color="gray")
    fig.text(0.5, 0.008, FOOTER_BOTTOM, ha="center", va="bottom", fontsize=7.5, color="gray")


def plot_evolution_line(
    output_png: Path = OUTPUT_LINE_PNG,
    output_svg: Path | None = OUTPUT_LINE_SVG,
) -> Path:
    """Draw and save Plot 1 — the win-probability line/step trajectory.

    Args:
        output_png: Destination PNG path.
        output_svg: Optional SVG path for slide embedding (``None`` to skip).

    Returns:
        The PNG path written.
    """
    traj = series_win_prob_trajectory(SEED_RESULTS, P_HOME, P_AWAY)
    games = [n["game"] for n in traj]
    probs = [n["p_series_seed"] for n in traj]

    fig, ax = plt.subplots(figsize=(10, 5.5))

    ax.axhline(0.5, color="gray", linestyle="--", alpha=0.7, linewidth=1)
    ax.text(0.02, 0.515, "50 %", color="gray", fontsize=9, va="bottom")

    ax.plot(games, probs, drawstyle="steps-post", color=SEED_FILL,
            linewidth=1.2, alpha=0.5, zorder=1)
    ax.plot(games, probs, "-", color=SEED_FILL, linewidth=2.4, zorder=2)

    # One marker per node, coloured + annotated by the actual game result.
    for n in traj:
        g, p, res = n["game"], n["p_series_seed"], n["last_result"]
        if res is None:                       # pre-series node
            face = "white"
        elif res == "W":                      # SAS won this game
            face = SEED_FILL
        else:                                 # SAS lost (NYK won)
            face = OTHER_FILL
        ax.scatter([g], [p], s=110, facecolor=face, edgecolor=SEED_EDGE,
                   linewidth=1.8, zorder=3)
        label = f"{p * 100:.1f}%"
        if res is not None:
            label += f"\n{SEED} {res}"
        ax.annotate(label, (g, p), textcoords="offset points",
                    xytext=(0, 14 if p < 0.85 else -28), ha="center",
                    fontsize=9, fontweight="bold")

    ax.set_xticks(games)
    ax.set_xticklabels(["vor\nSerie"] + [f"nach\nG{g}" for g in games[1:]])
    ax.set_ylim(-0.05, 1.05)
    ax.set_xlim(-0.4, games[-1] + 0.4)
    ax.set_ylabel(f"P({SEED} gewinnt die Serie)")
    ax.yaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
    ax.grid(True, axis="y", linestyle=":", alpha=0.4)
    ax.spines[["top", "right"]].set_visible(False)

    ax.set_title(
        f"Win-Probability-Verlauf — NBA Finals 2026 ({SEED} vs {OTHER})\n"
        f"Serien-Prognose, retrospektiv aus eingefrorenen 06-02-Probs · "
        f"Ausgang: {OTHER} gewinnt 4:1",
        fontsize=12.5, fontweight="bold",
    )
    legend_handles = [
        Line2D([0], [0], marker="o", linestyle="", markerfacecolor=SEED_FILL,
               markeredgecolor=SEED_EDGE, markersize=10, label=f"{SEED} gewinnt das Spiel"),
        Line2D([0], [0], marker="o", linestyle="", markerfacecolor=OTHER_FILL,
               markeredgecolor=SEED_EDGE, markersize=10, label=f"{OTHER} gewinnt das Spiel"),
    ]
    ax.legend(handles=legend_handles, loc="upper right", frameon=False, fontsize=9)

    _draw_footer(fig)
    fig.tight_layout(rect=(0, 0.06, 1, 1))
    fig.savefig(output_png, dpi=150)
    logger.info("Wrote evolution line chart → %s", output_png)
    if output_svg is not None:
        fig.savefig(output_svg)
        logger.info("Wrote evolution line chart (SVG) → %s", output_svg)
    plt.close(fig)
    return output_png


def _series_lattice_nodes() -> list[tuple[int, int]]:
    """All reachable best-of-7 states ``(w_seed, w_other)`` (incl. terminals)."""
    nodes: list[tuple[int, int]] = []
    for ws in range(WINS_NEEDED + 1):
        for wo in range(WINS_NEEDED + 1):
            if ws == WINS_NEEDED and wo == WINS_NEEDED:
                continue  # impossible — series ends at the 4th win
            nodes.append((ws, wo))
    return nodes


def plot_evolution_tree(
    output_png: Path = OUTPUT_TREE_PNG,
    output_svg: Path | None = OUTPUT_TREE_SVG,
) -> Path:
    """Draw and save Plot 2 — the Markov lattice with the truth path.

    Every node is the conditional P(SAS wins series from that state); the
    actually-played path (0-0 → … → 1-4) is overlaid as a thick highlighted
    line with directional markers.

    Args:
        output_png: Destination PNG path.
        output_svg: Optional SVG path for slide embedding (``None`` to skip).

    Returns:
        The PNG path written.
    """
    nodes = _series_lattice_nodes()
    # Lattice coords: x = games played, y = seed-lead (w_seed − w_other).
    pos = {(ws, wo): (ws + wo, ws - wo) for (ws, wo) in nodes}
    prob = {
        (ws, wo): conditional_series_win_prob(ws, wo, P_HOME, P_AWAY)
        for (ws, wo) in nodes
    }
    truth_path = [(n["w_seed"], n["w_other"])
                  for n in series_win_prob_trajectory(SEED_RESULTS, P_HOME, P_AWAY)]
    truth_states = set(truth_path)

    fig, ax = plt.subplots(figsize=(13, 7))

    # ── Edges: every game transition (seed win goes up, opponent win down) ──
    for (ws, wo) in nodes:
        if ws == WINS_NEEDED or wo == WINS_NEEDED:
            continue  # terminal: no children
        x0, y0 = pos[(ws, wo)]
        for child in [(ws + 1, wo), (ws, wo + 1)]:
            x1, y1 = pos[child]
            on_truth = (ws, wo) in truth_states and child in truth_states
            ax.plot([x0, x1], [y0, y1],
                    color=(SEED_FILL if on_truth else "#cccccc"),
                    linewidth=(3.4 if on_truth else 1.0),
                    zorder=(3 if on_truth else 1),
                    solid_capstyle="round")

    # ── Nodes: colour by P(SAS), label with the probability ──
    norm = colors.Normalize(0.0, 1.0)
    for (ws, wo) in nodes:
        x, y = pos[(ws, wo)]
        p = prob[(ws, wo)]
        terminal = ws == WINS_NEEDED or wo == WINS_NEEDED
        on_truth = (ws, wo) in truth_states
        ax.scatter([x], [y], s=(900 if on_truth else 620),
                   facecolor=_NODE_CMAP(norm(p)),
                   edgecolor=(OTHER_EDGE if on_truth else "#888888"),
                   linewidth=(3.0 if on_truth else 1.0),
                   zorder=(5 if on_truth else 2))
        txt_color = "white" if (p > 0.62 or p < 0.20) else "#222222"
        ax.text(x, y + 0.0, f"{ws}-{wo}", ha="center", va="center",
                fontsize=8, fontweight="bold", color=txt_color, zorder=6)
        ax.text(x, y - 0.34, f"{p * 100:.0f}%", ha="center", va="center",
                fontsize=7.5, color="#333333", zorder=6,
                fontweight=("bold" if on_truth else "normal"))
        if terminal:
            winner = SEED if ws == WINS_NEEDED else OTHER
            ax.text(x, y + 0.34, f"{winner}✓", ha="center", va="center",
                    fontsize=7.5, color="#333333", zorder=6)

    # Directional marker on the final truth node (series end).
    xe, ye = pos[truth_path[-1]]
    ax.scatter([xe], [ye], marker="*", s=260, color=OTHER_EDGE,
               edgecolor="white", linewidth=0.8, zorder=7)

    ax.set_xlabel("Gespielte Spiele")
    ax.set_xticks(range(0, 8))
    ax.set_yticks([])
    ax.set_ylim(-4.6, 4.6)
    ax.set_xlim(-0.5, 7.5)
    ax.spines[["top", "right", "left"]].set_visible(False)
    ax.set_title(
        f"Markov-Baum der Serien-Prognose — NBA Finals 2026 ({SEED} vs {OTHER})\n"
        f"Knoten: Stand {SEED}-{OTHER} · Wert: P({SEED} gewinnt Serie ab Knoten) · "
        f"hervorgehobener Pfad = tatsächlicher Verlauf ({OTHER} 4:1)",
        fontsize=12.5, fontweight="bold",
    )

    sm = cm.ScalarMappable(norm=norm, cmap=_NODE_CMAP)
    cbar = fig.colorbar(sm, ax=ax, fraction=0.025, pad=0.01)
    cbar.set_label(f"P({SEED} gewinnt Serie)")
    cbar.set_ticks([0, 0.5, 1.0])
    cbar.set_ticklabels(["0%", "50%", "100%"])

    legend_handles = [
        Line2D([0], [0], color=SEED_FILL, linewidth=3.4, label="tatsächlicher Verlauf"),
        Line2D([0], [0], color="#cccccc", linewidth=1.0, label="nicht gespielte Pfade"),
    ]
    ax.legend(handles=legend_handles, loc="lower right", frameon=False, fontsize=9)

    _draw_footer(fig)
    fig.tight_layout(rect=(0, 0.06, 1, 0.99))
    fig.savefig(output_png, dpi=150)
    logger.info("Wrote evolution tree chart → %s", output_png)
    if output_svg is not None:
        fig.savefig(output_svg)
        logger.info("Wrote evolution tree chart (SVG) → %s", output_svg)
    plt.close(fig)
    return output_png


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--no-svg", action="store_true", help="Skip the SVG outputs (PNG only)"
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    plot_evolution_line(output_svg=None if args.no_svg else OUTPUT_LINE_SVG)
    plot_evolution_tree(output_svg=None if args.no_svg else OUTPUT_TREE_SVG)


if __name__ == "__main__":
    main()
