# Reports — Project Logbooks

These are the working logbooks kept during the project, in **German**. They are included
deliberately rather than cleaned up: together they record what was measured, when, and what was
decided as a result — including the negative results and the predictions that turned out wrong.

The one methodological rule they enforce is that **predictions were written down before the outcome
was known** and never revised afterwards. That is what makes the live validation worth anything.

| File | What it records |
|---|---|
| [`phase_findings.md`](phase_findings.md) | **Main findings log.** One dated entry per investigation: numbers plus at most one line of interpretation per bullet. Includes negative results — e.g. the Four Factors features produced no measurable lift (AUC 0.622 → 0.6217), which is recorded rather than dropped. |
| [`live_predictions_2026.md`](live_predictions_2026.md) | **Pre-registered predictions** for the 2026 playoffs. Every pick was entered *before* the game or series was played, with the probability the model produced at that moment. Final record: 2 of 7 games; the series forecast (San Antonio, P = 63.6%) was wrong — New York won 4-1. |
| [`resilience_log_data.md`](resilience_log_data.md) | Metrics extracted from the `api_call_log` collection and the raw `fetch_*.log` files, including the `nba_api` soft-ban on 2026-05-17 that motivated the retry and backoff design. |
| [`phase1_model_inspection.md`](phase1_model_inspection.md) | RandomForest inspection, 18 features, 2022-23 holdout (1,230 test games) — calibration, confidence bands, and the +13.5 pp home bias. |
| [`phase15_model_inspection.md`](phase15_model_inspection.md) | The same inspection after adding 10 box-score features (28 total), for comparison against the above. |
| [`phase15_planning.md`](phase15_planning.md) | Feasibility analysis for the box-score features, written before implementing them. |
| [`kaggle_inspection.md`](kaggle_inspection.md) | Structural survey of the Walsh SQLite source — tables, row counts, NULL distribution. Source of the data-driven decision to train from 2004-05 onward (box-score fields are 100% complete from then; 15-29% NULL before). |
| [`kaggle_moore_inspection.md`](kaggle_moore_inspection.md) | The same survey for the Moore CSV source, including its long-format shape. |
| [`moore_refresh_log.md`](moore_refresh_log.md) | One row per `scripts/refresh_moore.py` run: rows built, inserted, updated, failed, and the cross-source consistency gate result. Demonstrates idempotency in practice — repeated runs insert ~1 new document and update the rest. |

Generated reports (`kaggle_inspection.md`, the model inspections) come from scripts in `scripts/` and
`src/models/`; the rest are maintained by hand.
