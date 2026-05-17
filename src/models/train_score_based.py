"""Phase-1 baseline trainer: RandomForest + XGBoost on score-based Kaggle features.

Chronological train/val/test split by season — no random shuffle — so the model
is always evaluated on games strictly later than what it was trained on.
Conservative hyperparams (max_depth=6, n_estimators=200) — underfitting is the
expected failure mode for this first iteration.
"""

import logging
from pathlib import Path

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    log_loss,
    roc_auc_score,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

logger = logging.getLogger(__name__)

FEATURE_FILE = Path("data/processed/score_based/features.parquet")
MODELS_DIR = Path("data/models/score_based")

# Chronological split — by season start year for transparency.
TRAIN_SEASONS_THROUGH = 2020  # i.e. through season 2020-21
VAL_SEASON_START = 2021       # 2021-22
TEST_SEASON_START = 2022      # 2022-23

EXCLUDE_COLS: set[str] = {"game_id", "game_date", "season", "target"}


def _season_start_year(season: str) -> int:
    """'2021-22' -> 2021."""
    return int(season.split("-", 1)[0])


def load_features() -> pd.DataFrame:
    if not FEATURE_FILE.exists():
        raise FileNotFoundError(
            f"{FEATURE_FILE} missing — run "
            "`python -m src.data.preprocess_score_based` first"
        )
    df = pd.read_parquet(FEATURE_FILE)
    df["season_start_year"] = df["season"].map(_season_start_year)
    return df.sort_values("game_date").reset_index(drop=True)


def chronological_split(
    df: pd.DataFrame,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Split by season start year: train ≤ 2020, val = 2021, test = 2022."""
    train = df[df["season_start_year"] <= TRAIN_SEASONS_THROUGH]
    val = df[df["season_start_year"] == VAL_SEASON_START]
    test = df[df["season_start_year"] == TEST_SEASON_START]

    def _bounds(d: pd.DataFrame) -> str:
        if d.empty:
            return "<empty>"
        return f"{d['season'].min()} … {d['season'].max()} ({len(d)} games)"

    logger.info("Train: %s", _bounds(train))
    logger.info("Val  : %s", _bounds(val))
    logger.info("Test : %s", _bounds(test))
    return train, val, test


def build_models() -> dict[str, Pipeline]:
    return {
        "RandomForest": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", RandomForestClassifier(
                n_estimators=200,
                max_depth=6,
                min_samples_leaf=5,
                random_state=42,
                n_jobs=-1,
            )),
        ]),
        "XGBoost": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", XGBClassifier(
                n_estimators=200,
                max_depth=6,
                learning_rate=0.05,
                subsample=0.8,
                colsample_bytree=0.8,
                eval_metric="logloss",
                random_state=42,
                verbosity=0,
                n_jobs=-1,
            )),
        ]),
    }


def _eval_split(pipeline: Pipeline, X: pd.DataFrame, y: pd.Series) -> dict:
    proba = pipeline.predict_proba(X)[:, 1]
    pred = (proba >= 0.5).astype(int)
    return {
        "auc": roc_auc_score(y, proba),
        "accuracy": accuracy_score(y, pred),
        "log_loss": log_loss(y, proba),
        "confusion_matrix": confusion_matrix(y, pred),
        "y_proba": proba,
    }


def _print_metrics(name: str, label: str, m: dict) -> None:
    print(f"  {name:13s} | {label:4s} | "
          f"AUC={m['auc']:.4f}  Acc={m['accuracy']:.4f}  LogLoss={m['log_loss']:.4f}")


def _print_confusion(name: str, cm: np.ndarray) -> None:
    """Print confusion matrix labelled with class meanings."""
    tn, fp, fn, tp = cm.ravel()
    print(f"\n  {name} — Test Confusion Matrix")
    print(f"                  pred AWAY    pred HOME")
    print(f"    true AWAY      {tn:6d}      {fp:6d}")
    print(f"    true HOME      {fn:6d}      {tp:6d}")
    print(f"    (away=class 0, home=class 1)")


def _print_top_importances(name: str, pipeline: Pipeline, feature_cols: list[str], k: int = 10) -> None:
    clf = pipeline.named_steps["clf"]
    if not hasattr(clf, "feature_importances_"):
        return
    importances = (
        pd.Series(clf.feature_importances_, index=feature_cols)
        .sort_values(ascending=False)
        .head(k)
    )
    print(f"\n  {name} — Top-{k} Feature Importances")
    for feat, imp in importances.items():
        print(f"    {feat:38s} {imp:.4f}")


def run() -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    df = load_features()
    train_df, val_df, test_df = chronological_split(df)

    feature_cols = [c for c in df.columns if c not in EXCLUDE_COLS
                    and c != "season_start_year"]
    logger.info("Using %d features", len(feature_cols))

    X_train, y_train = train_df[feature_cols], train_df["target"]
    X_val, y_val = val_df[feature_cols], val_df["target"]
    X_test, y_test = test_df[feature_cols], test_df["target"]

    # Baseline: predict home-win every time (= majority class rate on Val/Test).
    print(f"\n  {'Baseline':13s} | Val  | "
          f"Acc={(y_val == 1).mean():.4f}  (always predict HOME)")
    print(f"  {'Baseline':13s} | Test | "
          f"Acc={(y_test == 1).mean():.4f}  (always predict HOME)")
    print()

    fitted: dict[str, Pipeline] = {}
    for name, pipeline in build_models().items():
        pipeline.fit(X_train, y_train)
        fitted[name] = pipeline
        for label, X, y in (("Val", X_val, y_val), ("Test", X_test, y_test)):
            m = _eval_split(pipeline, X, y)
            _print_metrics(name, label, m)
            if label == "Test":
                _print_confusion(name, m["confusion_matrix"])
        _print_top_importances(name, pipeline, feature_cols)
        joblib.dump(pipeline, MODELS_DIR / f"{name.lower()}.joblib")
        print()

    joblib.dump(feature_cols, MODELS_DIR / "feature_cols.joblib")
    logger.info("Models saved → %s", MODELS_DIR)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    run()
