"""Train and evaluate RandomForest + XGBoost on NBA game features."""

import logging
from pathlib import Path

import joblib
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    ConfusionMatrixDisplay,
    accuracy_score,
    classification_report,
    roc_auc_score,
    roc_curve,
)
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from xgboost import XGBClassifier

logger = logging.getLogger(__name__)

PROCESSED_DIR = Path("data/processed")
MODELS_DIR = Path("data/models")
FEATURE_FILE = PROCESSED_DIR / "features.parquet"


def load_features() -> pd.DataFrame:
    """Load the preprocessed feature matrix.

    Returns:
        Feature DataFrame including 'game_date' and 'target' columns.
    """
    if not FEATURE_FILE.exists():
        raise FileNotFoundError(f"Run preprocess.py first — {FEATURE_FILE} not found")
    df = pd.read_parquet(FEATURE_FILE)
    df.columns = df.columns.str.lower()  # normalize to lowercase
    return df


def time_based_split(df: pd.DataFrame, test_ratio: float = 0.2) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split data chronologically to avoid leakage.

    Using a random split would let the model "see the future" — time-based
    split better reflects real prediction conditions.

    Args:
        df: Feature DataFrame with a 'game_date' column.
        test_ratio: Fraction of (most recent) games used for testing.

    Returns:
        (train_df, test_df) tuple.
    """
    df_sorted = df.sort_values("game_date")
    split_idx = int(len(df_sorted) * (1 - test_ratio))
    train = df_sorted.iloc[:split_idx]
    test = df_sorted.iloc[split_idx:]
    logger.info(
        "Train: %d games (up to %s), Test: %d games (from %s)",
        len(train), train["game_date"].max().date(),
        len(test), test["game_date"].min().date(),
    )
    return train, test


def get_feature_cols(df: pd.DataFrame) -> list[str]:
    """Return feature column names (everything except metadata and target)."""
    exclude = {"game_id", "game_date", "target"}
    return [c for c in df.columns if c not in exclude]


def build_models() -> dict[str, Pipeline]:
    """Define the model pipelines to compare.

    Returns:
        Dict mapping model name to sklearn Pipeline.
    """
    return {
        "RandomForest": Pipeline([
            ("scaler", StandardScaler()),  # RF doesn't need scaling, but keeps pipeline uniform
            ("clf", RandomForestClassifier(
                n_estimators=200,
                max_depth=6,        # avoid overfitting on ~580 training games
                min_samples_leaf=5,
                random_state=42,
            )),
        ]),
        "XGBoost": Pipeline([
            ("scaler", StandardScaler()),
            ("clf", XGBClassifier(
                n_estimators=200,
                max_depth=4,
                learning_rate=0.05,
                subsample=0.8,
                colsample_bytree=0.8,
                eval_metric="logloss",
                random_state=42,
                verbosity=0,
            )),
        ]),
    }


def evaluate_model(
    name: str,
    pipeline: Pipeline,
    X_train: pd.DataFrame,
    y_train: pd.Series,
    X_test: pd.DataFrame,
    y_test: pd.Series,
) -> dict:
    """Fit a model and return evaluation metrics.

    Args:
        name: Model name for logging.
        pipeline: Untrained sklearn Pipeline.
        X_train, y_train: Training data.
        X_test, y_test: Test data.

    Returns:
        Dict with accuracy, roc_auc, and the fitted pipeline.
    """
    pipeline.fit(X_train, y_train)
    y_pred = pipeline.predict(X_test)
    y_proba = pipeline.predict_proba(X_test)[:, 1]

    acc = accuracy_score(y_test, y_pred)
    auc = roc_auc_score(y_test, y_proba)

    logger.info("── %s ──", name)
    logger.info("Accuracy: %.3f | ROC-AUC: %.3f", acc, auc)
    print(f"\n{'─'*40}")
    print(f"  {name}")
    print(f"{'─'*40}")
    print(f"  Accuracy : {acc:.3f}")
    print(f"  ROC-AUC  : {auc:.3f}")
    print(classification_report(y_test, y_pred, target_names=["Away Win", "Home Win"]))

    return {"name": name, "accuracy": acc, "roc_auc": auc, "pipeline": pipeline, "y_proba": y_proba}


def plot_results(results: list[dict], y_test: pd.Series, feature_cols: list[str]) -> None:
    """Save ROC curves and feature importance plots.

    Args:
        results: List of dicts returned by evaluate_model.
        y_test: True labels for the test set.
        feature_cols: List of feature names.
    """
    PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

    # ── ROC Curves ──────────────────────────────────────────────────────────────
    fig, ax = plt.subplots(figsize=(7, 5))
    for r in results:
        fpr, tpr, _ = roc_curve(y_test, r["y_proba"])
        ax.plot(fpr, tpr, label=f"{r['name']} (AUC={r['roc_auc']:.3f})")
    ax.plot([0, 1], [0, 1], "k--", alpha=0.5)
    ax.set_xlabel("False Positive Rate")
    ax.set_ylabel("True Positive Rate")
    ax.set_title("ROC Curves — NBA Game Prediction")
    ax.legend()
    fig.tight_layout()
    path = PROCESSED_DIR / "roc_curves.png"
    fig.savefig(path, dpi=150)
    logger.info("Saved ROC curves to %s", path)
    plt.close(fig)

    # ── Feature Importance (best model by AUC) ──────────────────────────────────
    best = max(results, key=lambda r: r["roc_auc"])
    clf = best["pipeline"].named_steps["clf"]

    if hasattr(clf, "feature_importances_"):
        importances = pd.Series(clf.feature_importances_, index=feature_cols).sort_values(ascending=True)
        fig, ax = plt.subplots(figsize=(7, 6))
        importances.tail(15).plot(kind="barh", ax=ax, color="steelblue")
        ax.set_title(f"Top-15 Feature Importances — {best['name']}")
        ax.set_xlabel("Importance")
        fig.tight_layout()
        path = PROCESSED_DIR / "feature_importance.png"
        fig.savefig(path, dpi=150)
        logger.info("Saved feature importance plot to %s", path)
        plt.close(fig)


def run_training() -> None:
    """Full training pipeline: load → split → train → evaluate → save."""
    MODELS_DIR.mkdir(parents=True, exist_ok=True)

    df = load_features()
    train_df, test_df = time_based_split(df)

    feature_cols = get_feature_cols(df)
    X_train, y_train = train_df[feature_cols], train_df["target"]
    X_test, y_test = test_df[feature_cols], test_df["target"]

    logger.info("Features: %d | Train games: %d | Test games: %d", len(feature_cols), len(X_train), len(X_test))

    models = build_models()
    results = []
    for name, pipeline in models.items():
        result = evaluate_model(name, pipeline, X_train, y_train, X_test, y_test)
        results.append(result)

        # Save each trained model
        model_path = MODELS_DIR / f"{name.lower()}.joblib"
        joblib.dump(result["pipeline"], model_path)
        logger.info("Saved %s to %s", name, model_path)

    # Save feature column list once — used by predict.py to align input vectors
    feature_cols_path = MODELS_DIR / "feature_cols.joblib"
    joblib.dump(feature_cols, feature_cols_path)
    logger.info("Saved feature columns → %s", feature_cols_path)

    # Summary comparison
    print(f"\n{'═'*40}")
    print("  SUMMARY")
    print(f"{'═'*40}")
    for r in sorted(results, key=lambda x: x["roc_auc"], reverse=True):
        print(f"  {r['name']:15s} | Acc: {r['accuracy']:.3f} | AUC: {r['roc_auc']:.3f}")

    plot_results(results, y_test, feature_cols)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    run_training()
