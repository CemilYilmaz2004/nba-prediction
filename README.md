# NBA Game Prediction — A Multi-Source Data Pipeline

[![CI](https://github.com/CemilYilmaz2004/nba-prediction/actions/workflows/ci.yml/badge.svg)](https://github.com/CemilYilmaz2004/nba-prediction/actions/workflows/ci.yml)
[![Python 3.11+](https://img.shields.io/badge/python-3.11%2B-blue.svg)](https://www.python.org/downloads/)
[![Ruff](https://img.shields.io/badge/lint-ruff-261230.svg)](https://github.com/astral-sh/ruff)
[![License: MIT](https://img.shields.io/badge/license-MIT-green.svg)](LICENSE)

Three structurally incompatible NBA data sources — a wide SQLite dump, a long-format CSV, and a
rate-limited live JSON API — reconciled into one document schema in MongoDB, with a game-outcome
model and a Markov/Monte-Carlo series forecast on top. Built solo as a Big Data seminar project at
Hochschule München (grade: 1.1; written paper 1.0, presentation 1.3).

> **The contribution is the pipeline architecture, not the model.** The classifier exists to prove
> the pipeline carries data end to end without drift. Its predictive accuracy is deliberately not
> the headline — and [the section on where it failed](#the-model-was-wrong-and-that-is-the-point)
> is not a disclaimer, it is the result.

## Architecture

```mermaid
flowchart LR
    subgraph SRC ["Sources — structurally incompatible"]
        direction TB
        A1["<b>Kaggle / Walsh</b><br/>SQLite, wide<br/>1 row per game<br/>65,642 games"]
        A2["<b>Kaggle / Moore</b><br/>CSV, long<br/>1 row per team-game<br/>3,936 games"]
        A3["<b>nba_api</b><br/>JSON, live<br/>rate-limited, soft-bans<br/>721 games"]
    end

    subgraph ADP ["Source adapters"]
        direction TB
        B1["import_from_kaggle"]
        B2["import_from_moore<br/><i>long → wide pivot</i>"]
        B3["fetch_boxscores<br/><i>retry · backoff · bulk upsert</i>"]
    end

    C["<b>MongoDB Atlas — games</b><br/>unified schema, 70,299 docs<br/>_id = source__game_id<br/><i>same game stored once per source</i>"]

    subgraph ML ["Model — end-to-end validation tool"]
        direction TB
        E["18 leakage-free<br/>rolling features"]
        F["RandomForest / XGBoost<br/>AUC 0.622"]
        G["series_predictor<br/>Markov + Monte Carlo"]
    end

    A1 --> B1 --> C
    A2 --> B2 --> C
    A3 --> B3 --> C

    C --> E --> F --> G
    C --> GATE{{"cross-source gate<br/>0 / 330 fields differ"}}

    A1 -.->|"13.6 M play-by-play rows<br/>bypass Mongo (512 MB tier)"| S["pandas vs. PySpark<br/>scaling study"]
```

The composite `_id` is the design decision the rest follows from: the same game is stored **once per
source**, deliberately duplicated. A single canonical row per game would make it impossible to ask
whether two sources agree — and that question is what the consistency gate answers (0 differing
fields across 330 compared). Re-running any import is therefore idempotent by construction.

## Results

| Claim | Evidence |
|---|---|
| Sources reconcile | Cross-source gate Walsh ↔ Moore: **0 / 330** differing fields |
| Inference ≡ training path | **26 / 26** exact match, max deviation 1.1 · 10⁻¹⁶ |
| Series math is sound | Analytic Markov vs. Monte Carlo (n = 100,000): **Δ 0.0004** |
| Model beats the naive baseline, barely | RandomForest **AUC 0.622** / accuracy 0.610 (home-win baseline ≈ 0.58) |
| Scaling claim is measured, not assumed | pandas vs. PySpark on **13.6 M** play-by-play rows; compute crossover only at full volume |
| It is tested | **49 / 49** tests, ruff clean, CI on Python 3.11 + 3.12 |

### Figures

| Scaling study — crossover only at 13.6 M rows | ROC, 2022-23 holdout |
|---|---|
| ![pandas vs. PySpark scaling benchmark](ausarbeitung/img/scaling_benchmark.png) | ![ROC curves, RandomForest vs. XGBoost](ausarbeitung/img/roc_curves.png) |

Both Spark lines matter: measured on compute alone, Spark overtakes pandas at 13.6 M rows — but with
its ~2.2 s session startup included, pandas wins across the entire tested range. Engine choice turns
on volume *and* operating mode (one-shot script vs. long-lived service), which is a more useful
finding than a clean win for either side.

## The model was wrong, and that is the point

Before the 2026 NBA Finals, the series forecast was **frozen and logged locally** (dated 2026-06-02;
the log was published with this repo in December 2026): San Antonio to win, P = 63.6%.
New York won 4-1. Of seven individually logged game picks, two hit.

![Live validation 2026 — seven pre-registered picks, two correct](ausarbeitung/img/live_validation_2026.png)

Every one of the seven points sits above the 50% line: each logged pick was a *home* pick. The two
green points are the two games the home team actually won; the five red ones are road wins. The
model carries a documented **+13.5 pp home bias** (predicted home-win rate 71.5% vs. actual 58.0%),
and it failed along exactly that axis — including the series-level forecast, where the bias
propagated cleanly into the Markov layer.

This was written down *before* the outcome was known, in
[`reports/live_predictions_2026.md`](reports/live_predictions_2026.md), and the picks were never
re-run or revised mid-series. A prediction frozen in advance and then honestly scored is worth more
than a good AUC on a holdout set — the failure mode was predicted, and the validation methodology is
what the exercise was testing.

## Quickstart

```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt -r requirements-dev.txt
pytest          # 49 tests — no MongoDB, no network, no credentials needed
ruff check .
```

Every API and database call in the test suite is mocked, so the suite is the fastest way to verify
the repo without an Atlas account.

To run the pipeline itself you need MongoDB Atlas and the raw data. Configuration is read from the
environment (via `python-dotenv`, so a local `.env` file works — it is gitignored and no example
copy is published, deliberately):

| Variable | Required | Used by | Notes |
|---|---|---|---|
| `MONGODB_URI` | yes | `src/utils/mongodb_client.py` | Atlas connection string. URL-encode special characters in the password (`@ : / ? # [ ] %`) or the URI parses wrong. |
| `KAGGLE_API_TOKEN` | no | `scripts/refresh_moore.py` | Only for re-downloading the Moore dataset. Alternative to `~/.kaggle/access_token`; mint one under Kaggle → Settings → API. |

```bash
export MONGODB_URI="mongodb+srv://<user>:<password>@<cluster>.mongodb.net/?retryWrites=true&w=majority"
```

Raw data is not in the repo (see `.gitignore`): Kaggle *NBA Database* (Wyatt Walsh) into
`data/kaggle_raw/nba.sqlite`, Kaggle *Historical NBA Data* (Eoin Moore) into `data/kaggle_raw/moore/`.

```bash
python -m src.data.import_from_kaggle --input data/kaggle_raw/nba.sqlite   # Walsh  → games
python -m src.data.import_from_moore                                       # Moore  → games
python -m src.data.preprocess_score_based                                  # Mongo  → feature parquet
python -m src.models.train_score_based                                     # RF + XGBoost, ROC
python -m src.models.predict_score_based SAS NYK --date latest             # single-game inference
python -m src.models.series_predictor SAS NYK                              # best-of-7 forecast
```

Verification and operations:

```bash
python -m scripts.validate_inference               # proves inference == training path
python -m scripts.check_moore_walsh_consistency    # cross-source field gate
python -m scripts.refresh_moore                    # idempotent daily refresh
python -m src.scaling.prepare_subsets              # then: benchmark → plot_scaling
```

## Engineering notes

**Resilience.** The live source is hostile: `nba_api` rate-limits and soft-bans by IP. Countermeasures
are Tenacity retries with jittered exponential backoff, per-team "salami" queries instead of one
large request, randomised inter-request delays, and bulk upserts that make partial runs resumable. A
real soft-ban on 2026-05-17 is logged raw and analysed in
[`reports/resilience_log_data.md`](reports/resilience_log_data.md) — the incident is what motivated
the design, so it is documented rather than hidden.

**Schema flexibility.** Walsh is one row per game, Moore is one row per *team* per game, `nba_api`
returns nested JSON. Each adapter reconciles its native shape into identical top-level fields; the
long→wide pivot discards two unpaired edge games per refresh, which is logged rather than silently
dropped.

**Scalability.** Measured on the raw 13.6 M-row play-by-play log, not the 66 k `games` collection —
at 66 k rows everything fits in cache and pandas would always win, making the question meaningless.
The Atlas free tier (512 MB) cannot hold the play-by-play volume, so the study reads the source
SQLite directly. Subsets of 1 k / 10 k / 100 k / 1 M / 5 M / 13.6 M, three repetitions, median
reported. Setup notes in [`docs/spark_setup.md`](docs/spark_setup.md).

## Repo map

| Path | Contents |
|---|---|
| `src/data/` | Unified schema, three source adapters, preprocessing |
| `src/features/`, `src/models/` | 18 leakage-free features, training, inference, series forecast, plots |
| `src/scaling/` | pandas vs. PySpark study |
| `src/utils/` | Mongo client, API call log |
| `scripts/` | Consistency gate, exact-match proof, Moore refresh, API probes |
| `tests/` | 49 tests — resilience contract, series predictor, live-log parser |
| `reports/` | Logbooks: live picks, findings, resilience analysis, refresh log |
| `docs/` | Spark setup, series-predictor concept, walk-forward concept |
| `ausarbeitung/` | Full written paper (German) and all figures |
| `AGENTS.md`, `.claude/` | Project rules for AI-assisted development |

Not in the repo (gitignored, generated locally): `data/` with raw sources, feature parquets and
trained models (~4 GB), and the raw `fetch_*.log` session logs.

## Documentation

The written paper and logbooks are in **German**. The paper is the full account — method, the
"frozen in advance" principle, architecture, results, and a limitations chapter that covers the
failures above in detail.

- **[Full paper (German)](ausarbeitung/Ausarbeitung_Big_Data_im_Profisport.md)** — *Big Data im
  Profisport: Potentiale, Use Cases und praktische Implementierung am Beispiel der NBA*
- [`reports/phase_findings.md`](reports/phase_findings.md) — running findings log, including negative
  results (Four Factors features produced no measurable lift)
- [`PROJECT_STATUS.md`](PROJECT_STATUS.md) — project-state snapshot at completion

Seminar Big Data · Hochschule München, Fakultät 07 (Topic 30: "Big Data Anwendungen im Sport") ·
Examiner: Prof. Dr. Martin Staudt · Summer semester 2026.

## Data & license

The code is MIT-licensed ([LICENSE](LICENSE)). The data is not mine to relicense and is not included
here: Kaggle *NBA Database* (Wyatt Walsh) and *Historical NBA Data* (Eoin Moore) remain under their
respective dataset licences, and `nba_api` reads public NBA Stats endpoints. This is an academic
project with no affiliation to the National Basketball Association.
