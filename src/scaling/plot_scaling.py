"""Render the pandas-vs-PySpark scaling chart from the benchmark JSON (A3).

Reads data/processed/scaling_benchmark.json (written by benchmark.py) and draws
three series on log-log axes:
- pandas
- Spark (nur Compute)            — warm session, the engine's true scaling curve
- Spark (inkl. Session-Startup)  — single-run cost, compute + fixed startup

Log-log makes the crossover legible across 1k … 13.6 M rows and 0.002 … ~3 s.
The compute crossover (where Spark overtakes pandas) is detected and annotated.

Usage:
    python -m src.scaling.plot_scaling
"""

import json
import logging
from pathlib import Path

import matplotlib.pyplot as plt

logger = logging.getLogger(__name__)

RESULTS_FILE = Path("data/processed/scaling_benchmark.json")
OUTPUT_FILE = Path("data/processed/scaling_benchmark.png")


def _find_compute_crossover(ns: list[int], pandas: list[float],
                            spark: list[float]) -> int | None:
    """Smallest N where Spark compute first beats pandas (linear-interp skipped)."""
    for n, p, s in zip(ns, pandas, spark, strict=True):
        if s < p:
            return n
    return None


def plot(results: dict, output: Path = OUTPUT_FILE) -> Path:
    """Draw and save the scaling chart.

    Args:
        results: Parsed benchmark JSON (see benchmark.run_benchmark).
        output: Destination PNG path.

    Returns:
        The path written.
    """
    runs = sorted(results["runs"], key=lambda r: r["n"])
    ns = [r["n"] for r in runs]
    pandas_med = [r["pandas_seconds"] for r in runs]
    spark_comp = [r["spark_compute_seconds"] for r in runs]
    spark_full = [r["spark_incl_startup_seconds"] for r in runs]

    # Min/max error bars from the timed reps (honest spread, not stdev on n=3).
    pandas_err = _bars([r["pandas_reps"] for r in runs], pandas_med)
    spark_err = _bars([r["spark_compute_reps"] for r in runs], spark_comp)

    fig, ax = plt.subplots(figsize=(9, 6))

    ax.errorbar(ns, pandas_med, yerr=pandas_err, marker="o", capsize=3,
                label="pandas", color="#1f77b4", linewidth=2)
    ax.errorbar(ns, spark_comp, yerr=spark_err, marker="s", capsize=3,
                label="Spark (nur Compute)", color="#ff7f0e", linewidth=2)
    ax.plot(ns, spark_full, marker="^", linestyle="--",
            label="Spark (inkl. Session-Startup)", color="#ff7f0e",
            alpha=0.7, linewidth=2)

    ax.set_xscale("log")
    ax.set_yscale("log")
    ax.set_xlabel("Anzahl play_by_play-Zeilen (N)")
    ax.set_ylabel(f"Laufzeit [s] (Median aus {results['repeats']} Wiederholungen)")
    ax.set_title("Skalierung: pandas vs. PySpark\n"
                 "groupBy(game_id) über das NBA play-by-play Event-Log")
    ax.grid(True, which="both", linestyle=":", alpha=0.4)
    ax.legend(loc="upper left")

    crossover = _find_compute_crossover(ns, pandas_med, spark_comp)
    if crossover is not None:
        ax.axvline(crossover, color="gray", linestyle=":", alpha=0.6)
        ax.annotate(
            f"Compute-Crossover\nab N≈{crossover:,}",
            xy=(crossover, min(pandas_med)),
            xytext=(0.55, 0.12), textcoords="axes fraction",
            fontsize=9, color="gray",
            arrowprops=dict(arrowstyle="->", color="gray", alpha=0.6),
        )

    startup = results["spark_session_startup_seconds"]
    ax.text(0.98, 0.02,
            f"Spark {results['spark_version']} | local[*] | "
            f"shuffle={results['shuffle_partitions']} | startup≈{startup:.1f}s",
            transform=ax.transAxes, ha="right", va="bottom",
            fontsize=8, color="gray")

    fig.tight_layout()
    fig.savefig(output, dpi=150)
    plt.close(fig)
    logger.info("Wrote scaling chart → %s", output)
    return output


def _bars(reps_list: list[list[float]], medians: list[float]):
    """Build a 2×N yerr array (lower, upper) from rep min/max around each median."""
    lower = [m - min(reps) for reps, m in zip(reps_list, medians, strict=True)]
    upper = [max(reps) - m for reps, m in zip(reps_list, medians, strict=True)]
    return [lower, upper]


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    if not RESULTS_FILE.exists():
        raise SystemExit(f"{RESULTS_FILE} not found — run `python -m src.scaling.benchmark` first")
    results = json.loads(RESULTS_FILE.read_text())
    plot(results)


if __name__ == "__main__":
    main()
