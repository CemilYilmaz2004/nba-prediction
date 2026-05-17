"""Skalierungsstudie: pandas vs. PySpark on the unified games collection.

Runs the same operation — rolling team-stat aggregation — on increasing subset
sizes (1k / 5k / 15k / 30k games), three repetitions each, and persists the
timing matrix as JSON. The seminar visualisation reads that JSON and renders
the line chart.

Why PySpark in local mode is enough:
- The thesis is about *engine scalability*, not multi-node performance.
- Local mode demonstrates the same DAG / lazy-evaluation / partition shuffle
  behaviour as a real cluster, without the operational overhead.
- The crossover point (where PySpark overtakes pandas) is what we want to
  observe, and that is engine-driven, not cluster-driven.

Status: scaffold — the actual aggregation kernels live below as TODO. Wire
them up once the Kaggle import has populated enough rows to make the upper
subset sizes meaningful.

Usage:
    python -m src.scaling.benchmark [--sizes 1000,5000,15000,30000] [--repeats 3]
"""

import argparse
import json
import logging
import time
from pathlib import Path
from typing import Callable

import pandas as pd

logger = logging.getLogger(__name__)

DB_NAME = "nba"
COLLECTION_NAME = "games"
RESULTS_DIR = Path("data/processed")
RESULTS_FILE = RESULTS_DIR / "scaling_benchmark.json"

DEFAULT_SIZES = (1_000, 5_000, 15_000, 30_000)
DEFAULT_REPEATS = 3


def load_subset_pandas(n: int) -> pd.DataFrame:
    """Materialise N games as a flat pandas DataFrame.

    TODO: implement actual Mongo read once Kaggle import has populated docs.
    The subset MUST be deterministic (sort by date, then take head N) so the
    pandas and PySpark runs see identical inputs.
    """
    raise NotImplementedError("Implement after Kaggle import has populated `games`")


def aggregate_pandas(df: pd.DataFrame) -> pd.DataFrame:
    """Rolling 5-game averages of PTS per team — the kernel both engines run.

    TODO: port the relevant slice of features.engineering.compute_rolling_team_stats.
    Keep it minimal: one stat column, one window, no blowout handling — the
    point is to compare engines on identical work, not to reproduce the full
    feature pipeline.
    """
    raise NotImplementedError


def aggregate_pyspark(df_pandas: pd.DataFrame):
    """Same operation, PySpark local mode.

    TODO: import pyspark lazily so the module loads even without Java installed.
    """
    raise NotImplementedError


def time_call(fn: Callable, *args, **kwargs) -> tuple[float, object]:
    """Wall-clock time of one call; returns (seconds, result)."""
    start = time.monotonic()
    result = fn(*args, **kwargs)
    return time.monotonic() - start, result


def run_benchmark(sizes: tuple[int, ...], repeats: int) -> dict:
    """Execute the benchmark matrix and return a results dict ready for plotting."""
    results = {"sizes": list(sizes), "repeats": repeats, "runs": []}

    for n in sizes:
        df = load_subset_pandas(n)
        for engine, fn in (("pandas", aggregate_pandas), ("pyspark", aggregate_pyspark)):
            for rep in range(repeats):
                seconds, _ = time_call(fn, df)
                logger.info("n=%d engine=%s rep=%d time=%.3fs", n, engine, rep, seconds)
                results["runs"].append({
                    "n": n, "engine": engine, "rep": rep, "seconds": seconds,
                })
    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sizes", default=",".join(str(s) for s in DEFAULT_SIZES),
                        help="Comma-separated subset sizes")
    parser.add_argument("--repeats", type=int, default=DEFAULT_REPEATS,
                        help="Repetitions per (size, engine) cell")
    args = parser.parse_args()

    sizes = tuple(int(s) for s in args.sizes.split(","))
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")

    results = run_benchmark(sizes, args.repeats)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_FILE.write_text(json.dumps(results, indent=2))
    logger.info("Wrote benchmark results → %s", RESULTS_FILE)


if __name__ == "__main__":
    main()
