# NBA Game Outcome Prediction — Big Data Seminar

## Project
Big Data seminar presentation (Topic 30: "Big Data Anwendungen im Sport") for Prof. Dr. Staudt.
The scientific contribution is the **multi-source data pipeline architecture**;
the ML model is an end-to-end validation tool, not the headline result.

## Three Pillars (Eigenleistung)
1. **Resilience** — patterns against unstable APIs (Tenacity retries with jittered
   exponential backoff, salami-tactic per-team queries, idempotent upserts,
   structured `api_call_log` collection for empirical analysis).
2. **Schema Flexibility** — three structurally different sources (live nba_api
   JSON; historic Walsh CSV, wide one-row-per-game; Moore CSV, long
   one-row-per-team-per-game) unified into one `games` collection via the
   data-lake pattern (`source` field, composite `_id`). Each lands in identical
   top-level fields despite differing native shapes — the adapters reconcile.
3. **Scalability** — empirically validated through pandas vs. PySpark study on
   the **play_by_play event log** (13.6 M rows; subsets 1k / 10k / 100k / 1M /
   5M / 13.6M, three repetitions per cell, line chart). Source is the raw Kaggle
   SQLite, NOT MongoDB — Atlas Free Tier (512 MB) cannot hold the volume, and at
   that scale the engine crossover is real (no synthetic upsampling needed).

## Stack
- Python 3.11+, virtual env (`venv`)
- `nba_api` — live source (instable, rate-limited; currently soft-banned)
- Kaggle "NBA Database" by Wyatt Walsh — historic source (~65k games, through 2022-23)
- Kaggle "Historical NBA Data" by Eoin Moore — recency source (2023-24 onward
  incl. the live season; `TeamStatistics.csv`, long format + box scores)
- MongoDB Atlas (Free Tier, 512 MB) — central storage layer
- `pymongo`, `tenacity` — DB ops, retry logic
- `pandas` — lightweight processing
- `pyspark` (local mode) — scaling demonstration
- `scikit-learn`, `xgboost` — modelling
- Jupyter — inference demo (notebook for presentation, no code shown)

## Project Structure
```
├── data/
│   ├── raw/              # Source CSV dumps (Kaggle), gitignored
│   ├── processed/        # Parquet feature matrix, model outputs
│   └── models/           # Saved joblib models
├── notebooks/            # Exploratory analysis + demo notebook
├── src/
│   ├── data/
│   │   ├── schema.py                       # Unified document schema + helpers
│   │   ├── fetch_boxscores.py              # nba_api → games collection (live)
│   │   ├── import_from_kaggle.py           # Walsh SQLite/CSV → games collection (batch)
│   │   ├── import_from_moore.py            # Moore TeamStatistics CSV → games (2023-24+, batch)
│   │   ├── migrate_to_unified_schema.py    # One-time backfill of legacy box_scores
│   │   ├── scheduled_update.py             # Incremental nba_api fetch (velocity)
│   │   └── preprocess.py                   # Mongo → cleaned feature DataFrame
│   ├── features/         # Rolling stats, star availability
│   ├── models/           # Train, predict
│   ├── scaling/          # pandas vs. PySpark study: prepare_subsets, benchmark, plot_scaling
│   └── utils/
│       ├── mongodb_client.py
│       └── api_call_log.py                 # Resilience-trace logger
├── tests/                # pytest tests
├── requirements.txt
└── README.md
```

## MongoDB Collections
- `games` — unified game-level data (this is THE collection). One document per
  (source, game_id) tuple. Composite `_id = "{source}__{game_id}"`.
- `api_call_log` — every nba_api call attempt for the resilience analysis.
- `box_scores` — **legacy**, retained until the migration is verified, then drop.

### Unified document schema
```jsonc
{
  "_id": "nba_api__0022400123",     // composite primary key
  "game_id": "0022400123",
  "date": "2024-12-25",              // ISO YYYY-MM-DD (may be null on legacy)
  "season": "2024-25",
  "home_team": "LAL",                // 3-letter abbreviation
  "away_team": "BOS",
  "home_score": 115,
  "away_score": 110,
  "source": "nba_api",                // or "kaggle_historic" / "kaggle_moore"
  "ingested_at": "2026-04-27T18:00:00Z",
  "box_score": {                      // optional, nba_api only
    "team_stats": [away_row, home_row],
    "player_stats": [...]
  }
}
```

## Key Commands
- Migrate legacy → unified: `python -m src.data.migrate_to_unified_schema [--dry-run]`
- Full nba_api fetch: `python -m src.data.fetch_boxscores`
- Incremental update: `python -m src.data.scheduled_update [--season 2024-25] [--days N]`
- Import Walsh (SQLite/CSV): `python -m src.data.import_from_kaggle --input data/kaggle_raw/nba.sqlite`
- Import Moore (2023-24+): `python -m src.data.import_from_moore [--input-dir data/kaggle_raw/moore] [--dry-run]`
- Preprocess + features: `python -m src.data.preprocess`
- Train models: `python -m src.models.train`
- Scaling study (A3): `python -m src.scaling.prepare_subsets` → `python -m src.scaling.benchmark` → `python -m src.scaling.plot_scaling`
- Run tests: `python -m pytest tests/ -v` *(tests are stale post-refactor; rewrite pending)*
- Lint: `ruff check src/`
- Format: `ruff format src/`

## Conventions
- Type hints on all function signatures
- Docstrings (Google style) on public functions
- Data processing functions must be idempotent
- MongoDB connection via environment variable `MONGODB_URI`
- Never commit data/ directory or .env files
- Every API call writes to `api_call_log` (success / retry / failure)
- All inserts into `games` use the composite `_id` from `schema.make_composite_id`

## Architecture Decisions
- **Data lake over data warehouse:** sources coexist with `source` field,
  no premature normalisation. Provenance preserved.
- **Composite `_id`:** `{source}__{game_id}` lets the same NBA game live in the
  collection twice — once per source — for cross-source validation.
- **Moore scoped to 2023-24+ (no overlap with Walsh):** Walsh ends at 2022-23,
  so the Moore import starts at 2023-24 — temporally complementary, collision-free
  in the import window. Scope filter is by gameId type-code (`002`=regular,
  `004`=playoffs), not the free-text `gameType` (which mislabels in-season "NBA
  Cup" group games that actually count as regular season). gameId is normalised
  `zfill(10)` to match Walsh/nba_api; San Antonio remapped `SAN`→`SAS`. A 10-game
  Moore-vs-Walsh consistency gate (`scripts/check_moore_walsh_consistency.py`)
  must pass before importing — it did: **0/330 fields differed** across 10
  overlapping games (date/teams/scores + 28 box counts), 0 score discrepancies,
  box-scores bit-identical. Two independent sources confirm each other exactly.
- **Box score as embedded sub-document:** only nba_api populates `box_score`
  (BoxScoreV2 shape). The Kaggle sources (Walsh, Moore) instead carry aggregate
  team totals under `team_box` (14 counts/side, identical keys) — provenance kept
  separate from the nba_api shape so downstream code is never misled.
- **Feature engineering pipeline filters by `source`:** rolling-stat features
  require embedded team_stats → currently nba_api only.
- **Train/inference source asymmetry (deliberate):** training reads
  `kaggle_historic` only (filter in `preprocess_score_based.py` → Parquet), so
  the trained model is fixed and reproducible. *Inference*
  (`predict_score_based.py`) reads `{kaggle_historic, kaggle_moore}` —
  `INFERENCE_SOURCES` — so a 2025-26 matchup reconstructs from current Moore form,
  not stale April-2023 Walsh form. The two Kaggle sources are temporally
  complementary in Mongo and share identical top-level fields, so
  `build_score_based_features` is byte-for-byte unchanged — only feature
  *recency* widens, not feature *shape*. `nba_api` stays excluded from inference
  (soft-banned, sparse). `diagnostics.latest_source_*` reports per prediction
  which source supplied each team's most recent game.
- **PySpark in local mode:** sufficient to demonstrate engine scalability for
  the seminar; multi-node would add operational complexity without a story gain.
  Empirical result: Spark's *compute* overtakes pandas at ~13.6 M rows, but its
  one-time session startup (~2 s) means the *single-run* cost only pays off in
  service mode — the chart shows both Spark series to make that point.
- **PySpark 4.0 on Java 21, not 3.5 on Java 17:** Java 21 (LTS) is already
  installed; Spark 4.0 officially supports it, so no extra JDK. `JAVA_HOME` is
  set per-process (system Java stays 25). See `docs/spark_setup.md`.
- **No Vegas-odds comparison:** explicitly out of scope to keep the resilience
  narrative honest (we are not building a betting model).

## IMPORTANT
- Before implementing, always outline the approach first
- When working with nba_api, check endpoint docs — many endpoints have changed
- Always validate DataFrame shapes after transformations
- Prefer sklearn pipelines over manual preprocessing chains
- Resilience-log writes are fire-and-forget — must never break the data pipeline

## Presentation Context
- **Date:** 07.07.2026, last presenter of the day
- **Module:** Big Data (not ML / Data Science) — focus on pipeline, sources,
  MongoDB, scalability, **not** ML depth
- **Format:** 15–20 min explanation + live Jupyter notebook demo (no code shown)
- **Story:** Multi-source NBA data lake, MongoDB pipeline, resilience patterns,
  empirical pandas-vs-PySpark scaling — ML model as end-to-end validation
