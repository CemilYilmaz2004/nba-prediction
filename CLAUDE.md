# NBA Game Outcome Prediction — Big Data Seminar

## Project
Big Data seminar presentation (Topic 30: "Big Data Anwendungen im Sport") for Prof. Dr. Staudt.
The scientific contribution is the **multi-source data pipeline architecture**;
the ML model is an end-to-end validation tool, not the headline result.

## Three Pillars (Eigenleistung)
1. **Resilience** — patterns against unstable APIs (Tenacity retries with jittered
   exponential backoff, salami-tactic per-team queries, idempotent upserts,
   structured `api_call_log` collection for empirical analysis).
2. **Schema Flexibility** — two structurally different sources (live nba_api JSON,
   historic Kaggle CSV) unified into one `games` collection via the data-lake
   pattern (`source` field, composite `_id`).
3. **Scalability** — empirically validated through pandas vs. PySpark study
   (subsets 1k / 5k / 15k / 30k, three repetitions per cell, line chart).

## Stack
- Python 3.11+, virtual env (`venv`)
- `nba_api` — live source (instable, rate-limited)
- Kaggle "NBA Database" by Wyatt Walsh — historic source (~65k games CSV)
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
│   │   ├── import_from_kaggle.py           # Kaggle SQLite/CSV → games collection (batch)
│   │   ├── migrate_to_unified_schema.py    # One-time backfill of legacy box_scores
│   │   ├── scheduled_update.py             # Incremental nba_api fetch (velocity)
│   │   └── preprocess.py                   # Mongo → cleaned feature DataFrame
│   ├── features/         # Rolling stats, star availability
│   ├── models/           # Train, predict
│   ├── scaling/          # pandas vs. PySpark benchmark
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
  "source": "nba_api",                // or "kaggle_historic"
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
- Import Kaggle (SQLite/CSV): `python -m src.data.import_from_kaggle --input data/kaggle_raw/nba.sqlite`
- Preprocess + features: `python -m src.data.preprocess`
- Train models: `python -m src.models.train`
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
- **Box score as embedded sub-document:** only nba_api populates it. Kaggle
  docs deliberately omit it (their CSV has aggregate totals, not BoxScoreV2 shape).
- **Feature engineering pipeline filters by `source`:** rolling-stat features
  require embedded team_stats → currently nba_api only.
- **PySpark in local mode:** sufficient to demonstrate engine scalability for
  the seminar; multi-node would add operational complexity without a story gain.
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
