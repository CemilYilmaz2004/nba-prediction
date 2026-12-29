"""Live-validation scatter — every formally logged prospective pick vs. outcome.

**Schritt 2e (ii).** Parses all formally logged live picks (Conference Finals +
NBA Finals) out of ``reports/live_predictions_2026.md`` and plots each as one
point: x = the game (chronological), y = the logged ``P(Home gewinnt)``, colour
= green if the pick was correct, red if not. A 50 %-reference line separates
home-favoured from away-favoured picks.

**Why a scatter (not a cumulative hit-rate curve):** it shows *confidence and
outcome together*, which dovetails with the Phase-1 confidence-stratification
story. A cumulative rate is methodically weak at small n and visually flat.

**The log is never edited to make parsing easier** (that would retroactively
touch a prospective document). Reality: every game that *has a result* is logged
in block form — one ``### …`` heading per game carrying ``P(Home … gewinnt): **x**``
and ``Trefferquote: **✓/✗**``. The prospective pre-series blocks carry
``Trefferquote: [wird nach …]`` (no ✓/✗) and the 7-row 06-02 table has no result
column, so both drop out of the filter naturally. n is therefore the count of
played, formally-logged games (currently 7).

Usage:
    python -m src.models.plot_live_validation
"""

import argparse
import logging
import re
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

logger = logging.getLogger(__name__)

LOG_PATH = Path("reports/live_predictions_2026.md")
OUTPUT_PNG = Path("data/processed/live_validation_2026.png")
OUTPUT_SVG = Path("data/processed/live_validation_2026.svg")

# Outcome colours (green = pick correct, red = pick wrong).
CORRECT_FILL, WRONG_FILL = "#1a9850", "#d73027"

# Block parser: one record per `### …` section that carries BOTH a logged
# P(Home …) and a resolved Trefferquote (✓/✗). Everything else is skipped.
_HEADING_RE = re.compile(r"^### (.+)$", re.MULTILINE)
_DATE_RE = re.compile(r"(\d{4}-\d{2}-\d{2})")
_PHOME_RE = re.compile(r"P\(Home[^)]*gewinnt\):\s*\*\*([0-9.]+)\*\*")
_PICK_RE = re.compile(r"Pick:\s*([A-Z]{2,3})")
_RESULT_RE = re.compile(r"Trefferquote:\s*\*\*\s*(✓|✗)")
_SPIEL_RE = re.compile(r"Spiel\s+(\d+)")

FOOTER = (
    "Game-Predictor: RF score_based (RS-only, End-of-RS-Form, Form kaggle_moore "
    "2026-04-12)  ·  Picks prospektiv geloggt, 06-02-Snapshot eingefroren "
    "(reports/live_predictions_2026.md)"
)


def parse_live_picks(md_path: Path = LOG_PATH) -> list[dict]:
    """Extract every formally logged, resolved pick from the live-predictions log.

    Walks the ``### …`` blocks and keeps only those that carry both a logged
    ``P(Home … gewinnt)`` probability and a resolved ``Trefferquote`` (✓/✗).

    Args:
        md_path: Path to ``live_predictions_2026.md``.

    Returns:
        One dict per played game, chronologically sorted, with keys
        ``label``, ``stage`` (``"WCF"``/``"Finals"``), ``date``, ``p_home``,
        ``pick`` and ``correct`` (bool).

    Raises:
        ValueError: if a block heading has no game number or no date (would
            point to an unexpected log format — fail loud rather than mis-plot).
    """
    text = md_path.read_text(encoding="utf-8")
    headings = list(_HEADING_RE.finditer(text))
    picks: list[dict] = []

    for i, h in enumerate(headings):
        block = text[h.end() : headings[i + 1].start() if i + 1 < len(headings) else len(text)]
        result_m = _RESULT_RE.search(block)
        phome_m = _PHOME_RE.search(block)
        if not result_m or not phome_m:
            continue  # prospective / context block — no resolved pick

        heading = h.group(1)
        date_m = _DATE_RE.search(heading)
        spiel_m = _SPIEL_RE.search(heading)
        if not date_m or not spiel_m:
            raise ValueError(f"unparseable resolved-pick heading: {heading!r}")

        stage = "Finals" if "Finals" in heading else "WCF"
        label_prefix = "F" if stage == "Finals" else "WCF"
        pick_m = _PICK_RE.search(block)
        picks.append({
            "label": f"{label_prefix} G{spiel_m.group(1)}",
            "stage": stage,
            "date": date_m.group(1),
            "p_home": float(phome_m.group(1)),
            "pick": pick_m.group(1) if pick_m else None,
            "correct": result_m.group(1) == "✓",
        })

    picks.sort(key=lambda d: d["date"])
    logger.info("Parsed %d resolved picks from %s", len(picks), md_path)
    for p in picks:
        logger.info("  %-8s %s  P(home)=%.4f  pick=%s  %s",
                    p["label"], p["date"], p["p_home"], p["pick"],
                    "✓" if p["correct"] else "✗")
    return picks


def plot_live_validation(
    picks: list[dict],
    output_png: Path = OUTPUT_PNG,
    output_svg: Path | None = OUTPUT_SVG,
) -> Path:
    """Draw and save the live-validation scatter (pick confidence vs. outcome).

    Args:
        picks: Output of :func:`parse_live_picks` (chronologically sorted).
        output_png: Destination PNG path.
        output_svg: Optional SVG path for slide embedding (``None`` to skip).

    Returns:
        The PNG path written.

    Raises:
        ValueError: if ``picks`` is empty.
    """
    if not picks:
        raise ValueError("no resolved picks to plot — check the log parser")

    n = len(picks)
    n_correct = sum(p["correct"] for p in picks)
    x = list(range(n))

    fig, ax = plt.subplots(figsize=(11, 6))

    ax.axhline(0.5, color="gray", linestyle="--", alpha=0.7, linewidth=1)
    ax.text(0.02, 0.508, "50 %", color="gray", fontsize=9, va="bottom", ha="left")
    # Faint band annotations: above 0.5 = home favoured, below = away favoured.
    ax.text(-0.45, 0.97, "Heim favorisiert", color="#888", fontsize=8.5, va="top")
    ax.text(-0.45, 0.03, "Auswärts favorisiert", color="#888", fontsize=8.5, va="bottom")

    for xi, p in zip(x, picks, strict=True):
        face = CORRECT_FILL if p["correct"] else WRONG_FILL
        ax.scatter([xi], [p["p_home"]], s=200, facecolor=face,
                   edgecolor="white", linewidth=1.5, zorder=3)
        ax.annotate(f"{p['p_home'] * 100:.1f}%", (xi, p["p_home"]),
                    textcoords="offset points", xytext=(0, 13), ha="center",
                    fontsize=8.5, fontweight="bold", color=face)
        ax.annotate(f"Pick {p['pick']}", (xi, p["p_home"]),
                    textcoords="offset points", xytext=(0, -16), ha="center",
                    fontsize=7.5, color="#555")

    ax.set_xticks(x)
    ax.set_xticklabels([f"{p['label']}\n{p['date'][5:]}" for p in picks], fontsize=9)
    ax.set_xlim(-0.6, n - 0.4)
    ax.set_ylim(0.0, 1.0)
    ax.set_ylabel("P(Heimteam gewinnt das Spiel)")
    ax.yaxis.set_major_formatter(lambda v, _: f"{v * 100:.0f}%")
    ax.grid(True, axis="y", linestyle=":", alpha=0.4)
    ax.spines[["top", "right"]].set_visible(False)

    ax.set_title(
        "Live-Validierung 2026 — prospektive Picks vs. tatsächliches Ergebnis\n"
        f"Conference Finals + NBA Finals · Trefferquote {n_correct}/{n}",
        fontsize=13, fontweight="bold",
    )

    legend_handles = [
        Line2D([0], [0], marker="o", linestyle="", markerfacecolor=CORRECT_FILL,
               markeredgecolor="white", markersize=12, label="Pick korrekt"),
        Line2D([0], [0], marker="o", linestyle="", markerfacecolor=WRONG_FILL,
               markeredgecolor="white", markersize=12, label="Pick falsch"),
    ]
    ax.legend(handles=legend_handles, loc="lower right", frameon=False, fontsize=10)

    # Honest-scope annotation (small n).
    ax.text(0.5, 0.92,
            f"n = {n}. Anekdotische Validierung, nicht statistisch belastbar.",
            transform=ax.transAxes, ha="center", va="top", fontsize=9,
            style="italic", color="#444",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="#f5f5f5", edgecolor="#ccc"))

    fig.text(0.5, 0.012, FOOTER, ha="center", va="bottom", fontsize=7.5, color="gray")
    fig.tight_layout(rect=(0, 0.05, 1, 1))
    fig.savefig(output_png, dpi=150)
    logger.info("Wrote live-validation chart → %s", output_png)
    if output_svg is not None:
        fig.savefig(output_svg)
        logger.info("Wrote live-validation chart (SVG) → %s", output_svg)
    plt.close(fig)
    return output_png


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", type=Path, default=LOG_PATH)
    parser.add_argument("--no-svg", action="store_true", help="Skip the SVG output")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    picks = parse_live_picks(args.input)
    plot_live_validation(picks, output_svg=None if args.no_svg else OUTPUT_SVG)


if __name__ == "__main__":
    main()
