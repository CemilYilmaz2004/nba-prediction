"""Scaling study: pandas vs. PySpark on the play-by-play event log (A3).

Runs one identical operation — a per-game aggregation over the NBA play-by-play
event log — on increasing subset sizes (1k / 10k / 100k / 1M / 5M / 13.6M),
several repetitions each, and persists the timing matrix as JSON. The seminar
visualisation (`plot_scaling.py`) reads that JSON and renders the line chart.

Why play_by_play and not the games collection:
- The scaling question is only real at volume. The unified `games` collection
  (~66 k rows) fits in L3 cache; pandas would win every cell and no crossover
  would appear. The play_by_play table has 13.6 M real rows — enough that
  PySpark's distributed model overtakes pandas without any synthetic upsampling.
- The table lives in the raw Kaggle SQLite, not MongoDB: Atlas Free Tier
  (512 MB) cannot hold it. The scaling study therefore reads pre-materialised
  Parquet subsets (see prepare_subsets.py), so timings reflect engine compute,
  not SQLite read cost.

The kernel — identical work for both engines:
    groupBy(game_id).agg(count(*), nunique(eventmsgtype), max(period))
A shuffle-heavy reduce: exactly the workload PySpark is built to distribute and
the one that exposes pandas' single-core ceiling as N grows.

Spark timing is reported as two series (the plot draws both):
- "Spark (nur Compute)"        — warm session, read + aggregate + action only.
- "Spark (inkl. Session-Startup)" — compute + the one-time session startup.
The gap between them is the fixed JVM/session overhead: irrelevant in a
long-running service (pay once, amortise over many jobs), dominant in a
single-run job. That distinction is a core point of the seminar narrative.

Why PySpark in local mode is enough: the thesis is about *engine* scalability,
not multi-node throughput. Local mode shows the same DAG / lazy-evaluation /
shuffle behaviour as a cluster, without the operational overhead.

Usage:
    python -m src.scaling.benchmark [--sizes 1000,10000,...] [--repeats 3]
    (run `python -m src.scaling.prepare_subsets` first to create the Parquet)
"""

import argparse
import json
import logging
import os
import statistics
import subprocess
import time
from collections.abc import Callable
from pathlib import Path

import pandas as pd

from src.scaling.prepare_subsets import SUBSET_DIR, subset_path

logger = logging.getLogger(__name__)

RESULTS_DIR = Path("data/processed")
RESULTS_FILE = RESULTS_DIR / "scaling_benchmark.json"

DEFAULT_REPEATS = 3
WARMUP_RUNS = 1  # discarded: pays JIT / filesystem-cache / Spark first-job cost

# Moderate shuffle partition count: Spark's default (200) cripples small-N cells
# with scheduling overhead, the opposite extreme starves large-N parallelism.
# ~2× cores is a fair middle ground for a single-machine comparison.
SHUFFLE_PARTITIONS = max(8, (os.cpu_count() or 4) * 2)


def discover_sizes() -> list[int]:
    """Subset sizes present on disk, parsed from pbp_{N}.parquet filenames.

    Lets the benchmark pick up whatever prepare_subsets materialised — including
    the full-table subset, whose exact size is not in DEFAULT_SIZES.
    """
    sizes = [int(p.stem.split("_")[1]) for p in SUBSET_DIR.glob("pbp_*.parquet")]
    return sorted(sizes)


def _java21_home() -> str:
    """Resolve the JDK 21 home for the Spark subprocess (not hardcoded).

    Spark 4.0 supports Java 17/21; this machine's system Java is 25, on which
    Spark fails (locked-down JVM internals). We point JAVA_HOME at Java 21 only
    for this process. See docs/spark_setup.md.
    """
    return subprocess.check_output(
        ["/usr/libexec/java_home", "-v", "21"], text=True
    ).strip()


def build_spark():
    """Create a local-mode SparkSession on Java 21. Caller is responsible for stop()."""
    os.environ["JAVA_HOME"] = _java21_home()
    from pyspark.sql import SparkSession  # lazy: module imports without Java present

    spark = (
        SparkSession.builder.master("local[*]")
        .appName("nba-scaling-benchmark")
        .config("spark.ui.enabled", "false")
        .config("spark.sql.shuffle.partitions", str(SHUFFLE_PARTITIONS))
        .getOrCreate()
    )
    spark.sparkContext.setLogLevel("ERROR")
    return spark


def aggregate_pandas(path: Path) -> int:
    """Per-game aggregation in pandas: read Parquet → groupby → materialise.

    Returns the number of game groups (forces full evaluation).
    """
    df = pd.read_parquet(path)
    result = df.groupby("game_id").agg(
        event_count=("eventmsgtype", "size"),
        n_event_types=("eventmsgtype", "nunique"),
        max_period=("period", "max"),
    )
    return len(result)


def aggregate_spark(spark, path: Path) -> int:
    """Same per-game aggregation in PySpark. Lazy until the .count() action.

    Reads the same Parquet, so the comparison is engine-for-engine on identical
    input. Returns the number of game groups.
    """
    from pyspark.sql import functions as F

    df = spark.read.parquet(str(path))
    result = df.groupBy("game_id").agg(
        F.count("*").alias("event_count"),
        F.countDistinct("eventmsgtype").alias("n_event_types"),
        F.max("period").alias("max_period"),
    )
    return result.count()  # action: triggers the whole DAG


def time_call(fn: Callable, *args, **kwargs) -> tuple[float, object]:
    """Wall-clock time of one call; returns (seconds, result)."""
    start = time.monotonic()
    result = fn(*args, **kwargs)
    return time.monotonic() - start, result


def timed_median(
    fn: Callable, *args, warmup: int = WARMUP_RUNS, repeats: int = DEFAULT_REPEATS
) -> tuple[float, list[float]]:
    """Run fn warmup+repeats times; return (median of timed reps, the timed reps).

    Warm-up runs are executed but discarded — they absorb JIT compilation,
    filesystem cache population and Spark's first-job overhead.
    """
    for _ in range(warmup):
        fn(*args)
    reps = [time_call(fn, *args)[0] for _ in range(repeats)]
    return statistics.median(reps), reps


def run_benchmark(sizes: tuple[int, ...], repeats: int) -> dict:
    """Execute the full benchmark matrix and return a plot-ready results dict."""
    # Only benchmark sizes whose Parquet was actually materialised.
    available = [n for n in sizes if subset_path(n).exists()]
    missing = [n for n in sizes if n not in available]
    if missing:
        logger.warning(
            "No Parquet for sizes %s — run prepare_subsets first. Skipping them.",
            missing,
        )
    if not available:
        raise RuntimeError(f"No subset Parquet found in {SUBSET_DIR}")

    # Session startup is a one-time fixed cost, measured once (cold JVM).
    startup_s, spark = time_call(build_spark)
    logger.info("Spark %s session startup: %.2fs", spark.version, startup_s)

    results = {
        "source": "play_by_play (Kaggle SQLite) → Parquet subsets",
        "kernel": "groupBy(game_id).agg(count, nunique(eventmsgtype), max(period))",
        "sizes": available,
        "repeats": repeats,
        "warmup": WARMUP_RUNS,
        "spark_version": spark.version,
        "cpu_count": os.cpu_count(),
        "shuffle_partitions": SHUFFLE_PARTITIONS,
        "spark_session_startup_seconds": startup_s,
        "runs": [],
    }

    try:
        for n in available:
            path = subset_path(n)

            pd_median, pd_reps = timed_median(
                aggregate_pandas, path, repeats=repeats
            )
            logger.info("n=%d pandas median=%.3fs", n, pd_median)

            sp_median, sp_reps = timed_median(
                aggregate_spark, spark, path, repeats=repeats
            )
            logger.info("n=%d spark(compute) median=%.3fs", n, sp_median)

            results["runs"].append({
                "n": n,
                "pandas_seconds": pd_median,
                "pandas_reps": pd_reps,
                "spark_compute_seconds": sp_median,
                "spark_compute_reps": sp_reps,
                # Single-run cost: every job re-pays the session startup.
                "spark_incl_startup_seconds": startup_s + sp_median,
            })
    finally:
        spark.stop()

    return results


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--sizes",
        default=None,
        help="Comma-separated subset sizes; default = all materialised Parquet on disk",
    )
    parser.add_argument(
        "--repeats", type=int, default=DEFAULT_REPEATS,
        help="Timed repetitions per (size, engine) cell",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    sizes = (
        tuple(int(s) for s in args.sizes.split(","))
        if args.sizes
        else tuple(discover_sizes())
    )
    if not sizes:
        raise SystemExit("No subsets found — run `python -m src.scaling.prepare_subsets` first")

    results = run_benchmark(sizes, args.repeats)

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    RESULTS_FILE.write_text(json.dumps(results, indent=2))
    logger.info("Wrote benchmark results → %s", RESULTS_FILE)


if __name__ == "__main__":
    main()
