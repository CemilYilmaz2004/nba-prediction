"""Phase-1 baseline trainer: RandomForest + XGBoost on score-based Kaggle features.

Chronological train/val/test split by season — no random shuffle — so the model
is always evaluated on games strictly later than what it was trained on.
Conservative hyperparams (max_depth=6, n_estimators=200) — underfitting is the
expected failure mode for this first iteration.
"""

import logging
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    log_loss,
    roc_auc_score,
    roc_curve,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

logger = logging.getLogger(__name__)

FEATURE_FILE = Path("data/processed/score_based/features.parquet")
MODELS_DIR = Path("data/models/score_based")
# ROC plot lives next to the other demo figures. Single source of truth: this is
# the score-based model (the one inference actually uses), not the legacy box model.
ROC_PNG = Path("data/processed/roc_curves.png")

# Chronological split — by season start year for transparency.
TRAIN_SEASONS_THROUGH = 2020  # i.e. through season 2020-21
VAL_SEASON_START = 2021  # 2021-22
TEST_SEASON_START = 2022  # 2022-23

EXCLUDE_COLS: set[str] = {"game_id", "game_date", "season", "target"}


def _season_start_year(season: str) -> int:
    """'2021-22' -> 2021."""
    return int(season.split("-", 1)[0])


def load_features(feature_file: Path = FEATURE_FILE) -> pd.DataFrame:
    if not feature_file.exists():
        raise FileNotFoundError(
            f"{feature_file} missing — run the matching preprocessing step first "
            "(`src.data.preprocess_score_based` or `src.data.preprocess_box_based`)"
        )
    df = pd.read_parquet(feature_file)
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
        "RandomForest": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    RandomForestClassifier(
                        n_estimators=200,
                        max_depth=6,
                        min_samples_leaf=5,
                        random_state=42,
                        n_jobs=-1,
                    ),
                ),
            ]
        ),
        "XGBoost": Pipeline(
            [
                ("scaler", StandardScaler()),
                (
                    "clf",
                    XGBClassifier(
                        n_estimators=200,
                        max_depth=6,
                        learning_rate=0.05,
                        subsample=0.8,
                        colsample_bytree=0.8,
                        eval_metric="logloss",
                        random_state=42,
                        verbosity=0,
                        n_jobs=-1,
                    ),
                ),
            ]
        ),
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
    print(
        f"  {name:13s} | {label:4s} | "
        f"AUC={m['auc']:.4f}  Acc={m['accuracy']:.4f}  LogLoss={m['log_loss']:.4f}"
    )


def _print_confusion(name: str, cm: np.ndarray) -> None:
    """Print confusion matrix labelled with class meanings."""
    tn, fp, fn, tp = cm.ravel()
    print(f"\n  {name} — Test Confusion Matrix")
    print("                  pred AWAY    pred HOME")
    print(f"    true AWAY      {tn:6d}      {fp:6d}")
    print(f"    true HOME      {fn:6d}      {tp:6d}")
    print("    (away=class 0, home=class 1)")


def _print_top_importances(
    name: str, pipeline: Pipeline, feature_cols: list[str], k: int = 10
) -> None:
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


def _plot_roc(
    test_results: list[tuple[str, pd.Series, np.ndarray]],
    out_png: Path = ROC_PNG,
) -> None:
    """Draw test-set ROC curves for every model on shared axes.

    Args:
        test_results: One (model_name, y_true, y_proba) tuple per model, all
            evaluated on the same chronological test split (2022-23 holdout).
        out_png: Destination PNG path.
    """
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig, ax = plt.subplots(figsize=(6, 6))

    for name, y_true, y_proba in test_results:
        fpr, tpr, _ = roc_curve(y_true, y_proba)
        auc = roc_auc_score(y_true, y_proba)
        ax.plot(fpr, tpr, linewidth=2, label=f"{name} (AUC={auc:.3f})")

    ax.plot([0, 1], [0, 1], "k--", linewidth=1, label="Zufall (AUC=0.500)")
    ax.set_xlabel("Falsch-Positiv-Rate")
    ax.set_ylabel("Richtig-Positiv-Rate")
    ax.set_title("ROC — Score-based Modell (Holdout 2022-23)")
    ax.legend(loc="lower right")
    ax.set_aspect("equal")

    fig.tight_layout()
    fig.savefig(out_png, dpi=150)
    plt.close(fig)
    logger.info("ROC curves saved → %s", out_png)


def run(feature_file: Path = FEATURE_FILE, models_dir: Path = MODELS_DIR) -> None:
    """Train + evaluate both models, saving them under models_dir.

    Args:
        feature_file: Parquet feature matrix (Phase-1 or Phase-1.5).
        models_dir:   Directory to write fitted pipelines + feature_cols.joblib.
    """
    models_dir.mkdir(parents=True, exist_ok=True)

    df = load_features(feature_file)
    train_df, val_df, test_df = chronological_split(df)

    feature_cols = [
        c for c in df.columns if c not in EXCLUDE_COLS and c != "season_start_year"
    ]
    logger.info("Using %d features", len(feature_cols))

    X_train, y_train = train_df[feature_cols], train_df["target"]
    X_val, y_val = val_df[feature_cols], val_df["target"]
    X_test, y_test = test_df[feature_cols], test_df["target"]

    # Baseline: predict home-win every time (= majority class rate on Val/Test).
    print(
        f"\n  {'Baseline':13s} | Val  | "
        f"Acc={(y_val == 1).mean():.4f}  (always predict HOME)"
    )
    print(
        f"  {'Baseline':13s} | Test | "
        f"Acc={(y_test == 1).mean():.4f}  (always predict HOME)"
    )
    print()

    fitted: dict[str, Pipeline] = {}
    test_results: list[tuple[str, pd.Series, np.ndarray]] = []
    for name, pipeline in build_models().items():
        pipeline.fit(X_train, y_train)
        fitted[name] = pipeline
        for label, X, y in (("Val", X_val, y_val), ("Test", X_test, y_test)):
            m = _eval_split(pipeline, X, y)
            _print_metrics(name, label, m)
            if label == "Test":
                _print_confusion(name, m["confusion_matrix"])
                test_results.append((name, y, m["y_proba"]))
        _print_top_importances(name, pipeline, feature_cols)
        joblib.dump(pipeline, models_dir / f"{name.lower()}.joblib")
        print()

    joblib.dump(feature_cols, models_dir / "feature_cols.joblib")
    logger.info("Models saved → %s", models_dir)

    _plot_roc(test_results)


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Train Phase-1 / Phase-1.5 models.")
    parser.add_argument(
        "--features",
        type=Path,
        default=FEATURE_FILE,
        help=f"Feature Parquet (default: {FEATURE_FILE})",
    )
    parser.add_argument(
        "--models-dir",
        type=Path,
        default=MODELS_DIR,
        help=f"Output directory for models (default: {MODELS_DIR})",
    )
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    run(args.features, args.models_dir)
