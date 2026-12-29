"""Phase-1 model inspector — calibration, confidence strata, top predictions,
home-bias, and optional single-game explanation.

Reuses the *exact* chronological split from src.models.train_score_based so the
test set here is identical to the one the model was evaluated on at training
time (season 2022-23). Predictions are joined back to game metadata (team
abbreviations, final scores) pulled from MongoDB by game_id — these live in the
`games` collection, not in the feature Parquet.

Two parallel outputs: a readable stdout dump and a Markdown report at
reports/phase1_model_inspection.md (intended for the seminar write-up).

Usage:
    python -m scripts.inspect_phase1_predictions [--model {rf,xgb}]
    python -m scripts.inspect_phase1_predictions --predict-game 0022200123
"""

import argparse
import logging
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.metrics import (
    confusion_matrix,
    precision_recall_fscore_support,
)

from src.models.train_score_based import (
    FEATURE_FILE,
    chronological_split,
    load_features,
)

logger = logging.getLogger(__name__)

MODELS_DIR = Path("data/models/score_based")
REPORT_FILE = Path("reports/phase1_model_inspection.md")

# CLI alias -> model joblib filename (as written by train_score_based.run).
MODEL_FILES = {"rf": "randomforest.joblib", "xgb": "xgboost.joblib"}
MODEL_LABELS = {"rf": "RandomForest", "xgb": "XGBoost"}

# Mongo source for the historic Kaggle games (team names + final scores).
DB_NAME = "nba"
COLLECTION_NAME = "games"
SOURCE_KAGGLE = "kaggle_historic"

CALIBRATION_EDGES = np.round(np.arange(0.50, 1.0001, 0.05), 2)
MIN_BUCKET_N = 30  # below this a bucket is flagged statistically shaky


# --------------------------------------------------------------------------- #
# Dual-output emitter: everything goes to both stdout and a Markdown buffer.
# --------------------------------------------------------------------------- #
class Report:
    """Collects report content and renders it to stdout and Markdown in parallel."""

    def __init__(self) -> None:
        self._md: list[str] = []

    def title(self, text: str) -> None:
        print(f"\n{'=' * 78}\n{text}\n{'=' * 78}")
        self._md.append(f"# {text}\n")

    def section(self, text: str) -> None:
        print(f"\n{'-' * 78}\n{text}\n{'-' * 78}")
        self._md.append(f"\n## {text}\n")

    def line(self, text: str = "") -> None:
        print(text)
        self._md.append(text)

    def note(self, text: str) -> None:
        print(f"  ({text})")
        self._md.append(f"\n_{text}_\n")

    def table(self, headers: list[str], rows: list[list[str]]) -> None:
        """Render a table as aligned fixed-width (stdout) and GFM pipes (Markdown)."""
        cols = [headers] + rows
        widths = [max(len(str(r[i])) for r in cols) for i in range(len(headers))]

        # stdout: aligned columns
        sep = "  "
        print("  " + sep.join(h.ljust(widths[i]) for i, h in enumerate(headers)))
        print("  " + sep.join("-" * widths[i] for i in range(len(headers))))
        for row in rows:
            print("  " + sep.join(str(c).ljust(widths[i]) for i, c in enumerate(row)))

        # markdown: pipe table
        self._md.append("")
        self._md.append("| " + " | ".join(headers) + " |")
        self._md.append("|" + "|".join("---" for _ in headers) + "|")
        for row in rows:
            self._md.append("| " + " | ".join(str(c) for c in row) + " |")
        self._md.append("")

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(self._md) + "\n", encoding="utf-8")
        print(f"\nMarkdown report written → {path}")


# --------------------------------------------------------------------------- #
# Loading
# --------------------------------------------------------------------------- #
def load_model_and_features(
    model_key: str,
    models_dir: Path = MODELS_DIR,
    feature_file: Path = FEATURE_FILE,
) -> tuple[object, list[str], pd.DataFrame]:
    """Load the chosen fitted pipeline, its feature columns, and the feature frame.

    Args:
        model_key:    'rf' or 'xgb'.
        models_dir:   Directory holding the model + feature_cols.joblib.
        feature_file: Parquet feature matrix matching the model.

    Returns:
        (fitted_pipeline, feature_cols, full_feature_dataframe).

    Raises:
        FileNotFoundError: If the model, feature-column, or Parquet file is missing.
    """
    model_path = models_dir / MODEL_FILES[model_key]
    feature_cols_file = models_dir / "feature_cols.joblib"
    if not model_path.exists():
        raise FileNotFoundError(
            f"Model file missing: {model_path}\n"
            "Train first (`python -m src.models.train_score_based [--features ...]`)."
        )
    if not feature_cols_file.exists():
        raise FileNotFoundError(
            f"Feature-column file missing: {feature_cols_file}\n"
            "Train first (`python -m src.models.train_score_based [--features ...]`)."
        )

    model = joblib.load(model_path)
    feature_cols = joblib.load(feature_cols_file)
    df = load_features(feature_file)  # clear FileNotFoundError if absent
    return model, feature_cols, df


def fetch_game_meta(game_ids: list[str]) -> dict[str, dict]:
    """Look up team abbreviations and final scores for the given game_ids.

    Mongo is treated as optional: on any connection/query failure we log a
    warning and return an empty map so the calibration / confidence / bias
    sections (which don't need metadata) still run.

    Args:
        game_ids: game_id strings to resolve.

    Returns:
        Map game_id -> {home_team, away_team, home_score, away_score}.
        Empty if Mongo is unreachable.
    """
    try:
        from src.utils.mongodb_client import get_database

        coll = get_database(DB_NAME)[COLLECTION_NAME]
        cursor = coll.find(
            {"source": SOURCE_KAGGLE, "game_id": {"$in": game_ids}},
            {
                "_id": 0,
                "game_id": 1,
                "home_team": 1,
                "away_team": 1,
                "home_score": 1,
                "away_score": 1,
            },
        )
        meta = {d["game_id"]: d for d in cursor}
        logger.info("Resolved %d/%d game_ids from Mongo", len(meta), len(game_ids))
        return meta
    except Exception as e:  # noqa: BLE001 — degrade gracefully, never crash the report
        logger.warning(
            "Could not fetch game metadata from Mongo (%s: %s) — "
            "team names and scores will show as 'n/a'",
            type(e).__name__,
            e,
        )
        return {}


# --------------------------------------------------------------------------- #
# Section 1 — Calibration
# --------------------------------------------------------------------------- #
def section_calibration(rep: Report, proba: np.ndarray, y_true: np.ndarray) -> None:
    rep.section("Sektion 1 — Kalibration (Home-Win-Wahrscheinlichkeit)")

    home_mask = proba >= 0.50
    n_away_tip = int((~home_mask).sum())

    p = proba[home_mask]
    y = y_true[home_mask]
    bucket_idx = np.digitize(p, CALIBRATION_EDGES[1:-1], right=False)

    rows: list[list[str]] = []
    for i in range(len(CALIBRATION_EDGES) - 1):
        lo, hi = CALIBRATION_EDGES[i], CALIBRATION_EDGES[i + 1]
        in_bucket = bucket_idx == i
        n = int(in_bucket.sum())
        if n == 0:
            rows.append([f"{lo:.2f}-{hi:.2f}", "0", "—", "—"])
            continue
        mean_p = p[in_bucket].mean()
        actual = y[in_bucket].mean()
        flag = " *" if n < MIN_BUCKET_N else ""
        rows.append(
            [
                f"{lo:.2f}-{hi:.2f}",
                f"{n}{flag}",
                f"{mean_p:.3f}",
                f"{actual:.3f}",
            ]
        )

    rep.table(
        ["Bucket", "n_samples", "mean_pred_proba", "actual_home_win_rate"],
        rows,
    )
    rep.note(f"* = n < {MIN_BUCKET_N} (statistisch wackelig)")
    rep.note(
        f"{n_away_tip} Test-Predictions mit proba < 0.50 (Away-Tip) liegen "
        "ausserhalb der Spec-Buckets und sind hier nicht einzeln aufgelistet "
        "(spiegelsymmetrisch zur Home-Kalibration)."
    )


# --------------------------------------------------------------------------- #
# Section 2 — Confidence-stratified performance
# --------------------------------------------------------------------------- #
def section_confidence(rep: Report, proba: np.ndarray, y_true: np.ndarray) -> None:
    rep.section("Sektion 2 — Confidence-Stratified Performance")

    conf = np.abs(proba - 0.5)
    pred = (proba >= 0.5).astype(int)
    correct = pred == y_true
    total = len(proba)

    bands = [
        ("High  (|p-0.5| > 0.25)", conf > 0.25),
        ("Mid   (0.10 < |p-0.5| <= 0.25)", (conf > 0.10) & (conf <= 0.25)),
        ("Low   (|p-0.5| <= 0.10)", conf <= 0.10),
    ]

    rows: list[list[str]] = []
    for label, mask in bands:
        n = int(mask.sum())
        acc = correct[mask].mean() if n else float("nan")
        pct = n / total * 100
        rows.append(
            [
                label,
                str(n),
                "—" if n == 0 else f"{acc:.3f}",
                f"{pct:.1f}%",
            ]
        )

    rep.table(["Band", "n_samples", "Accuracy", "% of Predictions"], rows)


# --------------------------------------------------------------------------- #
# Section 3 — Top-N predictions
# --------------------------------------------------------------------------- #
def _format_pred_rows(sub: pd.DataFrame, meta: dict[str, dict]) -> list[list[str]]:
    rows: list[list[str]] = []
    for _, r in sub.iterrows():
        gid = r["game_id"]
        m = meta.get(gid, {})
        home = m.get("home_team", "n/a")
        away = m.get("away_team", "n/a")
        if "home_score" in m and "away_score" in m:
            endstand = f"{m['home_score']}-{m['away_score']}"
        else:
            endstand = "n/a"
        predicted = "HOME" if r["proba"] >= 0.5 else "AWAY"
        actual = "HOME" if r["target"] == 1 else "AWAY"
        date = pd.Timestamp(r["game_date"]).date().isoformat()
        rows.append(
            [
                gid,
                date,
                home,
                away,
                f"{r['proba']:.3f}",
                predicted,
                actual,
                endstand,
            ]
        )
    return rows


def section_top_n(
    rep: Report, test_df: pd.DataFrame, meta: dict[str, dict], k: int = 10
) -> None:
    rep.section("Sektion 3 — Top-N High-Confidence Predictions")

    pred = (test_df["proba"] >= 0.5).astype(int)
    correct = pred == test_df["target"]
    ranked = test_df.assign(
        _conf=(test_df["proba"] - 0.5).abs(),
        _correct=correct,
    ).sort_values("_conf", ascending=False)

    headers = [
        "game_id",
        "datum",
        "home",
        "away",
        "pred_proba",
        "predicted",
        "actual",
        "endstand",
    ]

    rep.line(f"\n### Top-{k} High-Confidence & KORREKT")
    hits = ranked[ranked["_correct"]].head(k)
    rep.table(headers, _format_pred_rows(hits, meta))

    rep.line(f"\n### Top-{k} High-Confidence & FALSCH")
    misses = ranked[~ranked["_correct"]].head(k)
    rep.table(headers, _format_pred_rows(misses, meta))


# --------------------------------------------------------------------------- #
# Section 4 — Home-bias quantification
# --------------------------------------------------------------------------- #
def section_home_bias(rep: Report, proba: np.ndarray, y_true: np.ndarray) -> None:
    rep.section("Sektion 4 — Home-Bias-Quantifizierung")

    pred = (proba >= 0.5).astype(int)
    cm = confusion_matrix(y_true, pred, labels=[0, 1])
    tn, fp, fn, tp = cm.ravel()

    rep.line("\n### Confusion Matrix (Test)")
    rep.table(
        ["", "pred AWAY", "pred HOME"],
        [
            ["true AWAY", str(tn), str(fp)],
            ["true HOME", str(fn), str(tp)],
        ],
    )
    rep.note("away = class 0, home = class 1")

    predicted_home_rate = pred.mean()
    actual_home_rate = y_true.mean()
    rep.line()
    rep.line(f"Predicted Home Rate : {predicted_home_rate * 100:.1f}%")
    rep.line(f"Actual Home Win Rate: {actual_home_rate * 100:.1f}%")
    rep.line(
        f"Delta (pred - actual): {(predicted_home_rate - actual_home_rate) * 100:+.1f} "
        "Prozentpunkte"
    )

    precision, recall, f1, support = precision_recall_fscore_support(
        y_true, pred, labels=[0, 1], zero_division=0
    )
    rep.line("\n### Per-Class Metrics")
    rep.table(
        ["Klasse", "Precision", "Recall", "F1", "Support"],
        [
            [
                "AWAY (0)",
                f"{precision[0]:.3f}",
                f"{recall[0]:.3f}",
                f"{f1[0]:.3f}",
                str(support[0]),
            ],
            [
                "HOME (1)",
                f"{precision[1]:.3f}",
                f"{recall[1]:.3f}",
                f"{f1[1]:.3f}",
                str(support[1]),
            ],
        ],
    )


# --------------------------------------------------------------------------- #
# Section 5 — Single-game inspection (optional)
# --------------------------------------------------------------------------- #
def _local_feature_impact(
    model: object,
    x_row: pd.DataFrame,
    feature_cols: list[str],
    baseline: pd.Series,
) -> pd.Series:
    """Approximate per-feature local impact without SHAP.

    For each feature we replace *only that feature* with its training-set median
    and measure how much the predicted home-win probability moves. A large delta
    means this game's actual value for that feature pushed the prediction away
    from a "typical game" baseline. This is a one-at-a-time local sensitivity —
    cheap, dependency-free, and good enough for an explanatory demo.

    Args:
        model: fitted sklearn pipeline with predict_proba.
        x_row: single-row DataFrame with this game's features.
        feature_cols: ordered feature names.
        baseline: per-feature baseline values (training medians).

    Returns:
        Series of signed impacts indexed by feature, descending by |impact|.
    """
    base_proba = model.predict_proba(x_row[feature_cols])[0, 1]
    impacts: dict[str, float] = {}
    for feat in feature_cols:
        perturbed = x_row.copy()
        perturbed[feat] = baseline[feat]
        p = model.predict_proba(perturbed[feature_cols])[0, 1]
        impacts[feat] = base_proba - p  # contribution of the actual value
    return pd.Series(impacts).reindex(
        pd.Series(impacts).abs().sort_values(ascending=False).index
    )


def _shap_feature_impact(
    model: object, x_row: pd.DataFrame, feature_cols: list[str]
) -> pd.Series | None:
    """Try SHAP TreeExplainer; return None if SHAP is unavailable or fails."""
    try:
        import shap  # noqa: F401
    except ImportError:
        return None
    try:
        # Pipeline = StandardScaler -> tree clf. Explain the clf on scaled input.
        scaler = model.named_steps["scaler"]
        clf = model.named_steps["clf"]
        x_scaled = scaler.transform(x_row[feature_cols])
        explainer = shap.TreeExplainer(clf)
        sv = explainer.shap_values(x_scaled)
        # Binary classifiers may return a list [class0, class1].
        vals = sv[1] if isinstance(sv, list) else sv
        vals = np.asarray(vals).reshape(-1)
        s = pd.Series(vals, index=feature_cols)
        return s.reindex(s.abs().sort_values(ascending=False).index)
    except Exception as e:  # noqa: BLE001 — any SHAP hiccup -> fallback
        logger.warning("SHAP failed (%s) — using sensitivity fallback", e)
        return None


def section_single_game(
    rep: Report,
    model: object,
    feature_cols: list[str],
    df: pd.DataFrame,
    train_df: pd.DataFrame,
    game_id: str,
    meta: dict[str, dict],
) -> None:
    rep.section(f"Sektion 5 — Single-Game-Inspektion: {game_id}")

    match = df[df["game_id"] == game_id]
    if match.empty:
        rep.line(
            f"game_id '{game_id}' nicht im Feature-Datensatz gefunden "
            f"({len(df)} Spiele, {df['season'].min()}…{df['season'].max()})."
        )
        return

    x_row = match.iloc[[0]].reset_index(drop=True)
    proba = model.predict_proba(x_row[feature_cols])[0, 1]
    pred = "HOME" if proba >= 0.5 else "AWAY"
    actual = "HOME" if x_row["target"].iloc[0] == 1 else "AWAY"

    m = meta.get(game_id, {})
    home = m.get("home_team", "n/a")
    away = m.get("away_team", "n/a")
    endstand = (
        f"{m['home_score']}-{m['away_score']}"
        if "home_score" in m and "away_score" in m
        else "n/a"
    )
    date = pd.Timestamp(x_row["game_date"].iloc[0]).date().isoformat()

    rep.line()
    rep.line(f"Matchup        : {away} @ {home}  ({date})")
    rep.line(f"Predicted Proba: {proba:.3f}  → Tip: {pred}")
    rep.line(f"Actual Outcome : {actual}  (Endstand {endstand})")
    rep.line(f"Korrekt?       : {'JA' if pred == actual else 'NEIN'}")

    rep.line(f"\n### Alle {len(feature_cols)} Feature-Werte")
    feat_rows = [[f, f"{x_row[f].iloc[0]:g}"] for f in feature_cols]
    rep.table(["Feature", "Wert"], feat_rows)

    # Top-5 impacts: SHAP if available, else local sensitivity fallback.
    impact = _shap_feature_impact(model, x_row, feature_cols)
    method = "SHAP (TreeExplainer)"
    if impact is None:
        baseline = train_df[feature_cols].median()
        impact = _local_feature_impact(model, x_row, feature_cols, baseline)
        method = "lokale Sensitivität (Median-Baseline, SHAP nicht installiert)"

    rep.line(f"\n### Top-5 Feature-Impact — Methode: {method}")
    top5 = impact.head(5)
    rep.table(
        ["Feature", "Impact (→ Home-Proba)", "Richtung"],
        [
            [feat, f"{val:+.4f}", "↑ Home" if val > 0 else "↓ Away"]
            for feat, val in top5.items()
        ],
    )


# --------------------------------------------------------------------------- #
# Orchestration
# --------------------------------------------------------------------------- #
def run(
    model_key: str,
    predict_game: str | None,
    models_dir: Path = MODELS_DIR,
    feature_file: Path = FEATURE_FILE,
    report_file: Path = REPORT_FILE,
    label: str = "Phase-1",
) -> None:
    # Load first — fail fast with a clear message before emitting any report.
    model, feature_cols, df = load_model_and_features(
        model_key, models_dir, feature_file
    )

    rep = Report()
    rep.title(
        f"{label} Modell-Inspektion — {MODEL_LABELS[model_key]} "
        f"({len(feature_cols)} Features, Test-Saison 2022-23)"
    )

    train_df, _val_df, test_df = chronological_split(df)
    if test_df.empty:
        raise RuntimeError(
            "Test-Split ist leer — stimmt die Saison-Konfiguration im Trainer?"
        )

    X_test = test_df[feature_cols]
    proba = model.predict_proba(X_test)[:, 1]
    y_true = test_df["target"].to_numpy()
    test_df = test_df.assign(proba=proba)

    rep.line(
        f"\nTest-Spiele: {len(test_df)} | "
        f"Saisons {test_df['season'].min()}…{test_df['season'].max()} | "
        f"Features: {len(feature_cols)}"
    )

    # Game metadata for sections 3 & 5 (Mongo optional).
    needed_ids = test_df["game_id"].tolist()
    if predict_game and predict_game not in needed_ids:
        needed_ids.append(predict_game)
    meta = fetch_game_meta(needed_ids)

    section_calibration(rep, proba, y_true)
    section_confidence(rep, proba, y_true)
    section_top_n(rep, test_df, meta)
    section_home_bias(rep, proba, y_true)

    if predict_game:
        section_single_game(rep, model, feature_cols, df, train_df, predict_game, meta)
    else:
        rep.section("Sektion 5 — Single-Game-Inspektion")
        rep.line("Übersprungen. Aktivieren mit `--predict-game <GAME_ID>`.")

    rep.save(report_file)


# Built-in presets so the common Phase-1 / Phase-1.5 runs need no path juggling.
PHASE_PRESETS: dict[str, dict] = {
    "1": {
        "models_dir": Path("data/models/score_based"),
        "feature_file": Path("data/processed/score_based/features.parquet"),
        "report_file": Path("reports/phase1_model_inspection.md"),
        "label": "Phase-1",
    },
    "1.5": {
        "models_dir": Path("data/models/box_based"),
        "feature_file": Path("data/processed/box_based/features.parquet"),
        "report_file": Path("reports/phase15_model_inspection.md"),
        "label": "Phase-1.5",
    },
}


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Inspect Phase-1 / Phase-1.5 model predictions."
    )
    parser.add_argument(
        "--phase",
        choices=["1", "1.5"],
        default="1",
        help="Which trained pipeline to inspect (default: 1).",
    )
    parser.add_argument(
        "--model",
        choices=["rf", "xgb"],
        default="rf",
        help="Which model to inspect (default: rf = RandomForest).",
    )
    parser.add_argument(
        "--predict-game",
        metavar="GAME_ID",
        default=None,
        help="Inspect a single game in detail (features, proba, impacts).",
    )
    return parser.parse_args()


if __name__ == "__main__":
    import sys

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    args = parse_args()
    preset = PHASE_PRESETS[args.phase]
    try:
        run(args.model, args.predict_game, **preset)
    except (FileNotFoundError, RuntimeError) as e:
        logger.error("%s", e)
        sys.exit(1)
