"""Exploratory Data Analysis — run this script or copy cells into a Jupyter notebook.

Generates plots saved to data/processed/eda_*.png
"""

# %%
import logging
from pathlib import Path

import matplotlib.pyplot as plt
import pandas as pd
import seaborn as sns

logging.basicConfig(level=logging.INFO)
PROCESSED_DIR = Path("data/processed")
PROCESSED_DIR.mkdir(parents=True, exist_ok=True)

sns.set_theme(style="whitegrid", palette="muted")

# ─────────────────────────────────────────────────────────────────────────────
# Load feature matrix (run preprocess.py first)
# ─────────────────────────────────────────────────────────────────────────────
# %%
df = pd.read_parquet(PROCESSED_DIR / "features.parquet")
print(f"Shape: {df.shape}")
print(df.describe().round(3))

# ─────────────────────────────────────────────────────────────────────────────
# 1. Home court advantage — how often does the home team win?
# ─────────────────────────────────────────────────────────────────────────────
# %%
home_win_rate = df["target"].mean()
print(f"\nHome win rate: {home_win_rate:.1%}")

fig, ax = plt.subplots(figsize=(5, 4))
ax.bar(["Away Win", "Home Win"], [(1 - home_win_rate), home_win_rate], color=["#e07b54", "#5b8db8"])
ax.set_ylabel("Proportion of Games")
ax.set_title("Home Court Advantage")
ax.set_ylim(0, 0.8)
for i, v in enumerate([(1 - home_win_rate), home_win_rate]):
    ax.text(i, v + 0.01, f"{v:.1%}", ha="center", fontweight="bold")
fig.tight_layout()
fig.savefig(PROCESSED_DIR / "eda_home_advantage.png", dpi=150)
plt.show()

# ─────────────────────────────────────────────────────────────────────────────
# 2. Field goal % — winners vs losers (home team perspective)
# ─────────────────────────────────────────────────────────────────────────────
# %%
fig, axes = plt.subplots(1, 2, figsize=(10, 4))

for ax, col, title in zip(
    axes,
    ["home_FG_PCT_avg5", "away_FG_PCT_avg5"],
    ["Home Team FG% (avg last 5)", "Away Team FG% (avg last 5)"],
    strict=True,
):
    won = df[df["target"] == 1][col].dropna()
    lost = df[df["target"] == 0][col].dropna()
    ax.hist(won, bins=20, alpha=0.6, label="Home Win", color="#5b8db8")
    ax.hist(lost, bins=20, alpha=0.6, label="Home Loss", color="#e07b54")
    ax.set_title(title)
    ax.set_xlabel("FG%")
    ax.set_ylabel("Count")
    ax.legend()

fig.suptitle("Field Goal % Distribution — Wins vs Losses", fontsize=13)
fig.tight_layout()
fig.savefig(PROCESSED_DIR / "eda_fg_pct.png", dpi=150)
plt.show()

# ─────────────────────────────────────────────────────────────────────────────
# 3. Rebounds vs Win Rate — does getting more boards predict a win?
# ─────────────────────────────────────────────────────────────────────────────
# %%
# Bin home rebound average into quartiles, then compute win rate per bin
df["reb_bin"] = pd.qcut(df["home_REB_avg5"], q=4, labels=["Q1 (low)", "Q2", "Q3", "Q4 (high)"])
win_by_reb = df.groupby("reb_bin", observed=True)["target"].mean()

fig, ax = plt.subplots(figsize=(6, 4))
win_by_reb.plot(kind="bar", ax=ax, color="steelblue", edgecolor="white")
ax.set_title("Home Win Rate by Rebound Quartile (last 5 games avg)")
ax.set_xlabel("Home Team Rebound Quartile")
ax.set_ylabel("Win Rate")
ax.set_ylim(0, 1)
ax.axhline(home_win_rate, color="red", linestyle="--", alpha=0.7, label=f"Overall avg ({home_win_rate:.1%})")
ax.legend()
ax.set_xticklabels(ax.get_xticklabels(), rotation=0)
for p in ax.patches:
    ax.text(p.get_x() + p.get_width() / 2, p.get_height() + 0.01, f"{p.get_height():.1%}", ha="center")
fig.tight_layout()
fig.savefig(PROCESSED_DIR / "eda_rebounds_vs_wins.png", dpi=150)
plt.show()

# ─────────────────────────────────────────────────────────────────────────────
# 4. Correlation heatmap — which features correlate with home win?
# ─────────────────────────────────────────────────────────────────────────────
# %%
feature_cols = [c for c in df.columns if c.endswith("_avg5")]
corr_with_target = df[feature_cols + ["target"]].corr()["target"].drop("target").sort_values()

fig, ax = plt.subplots(figsize=(7, 8))
colors = ["#e07b54" if v < 0 else "#5b8db8" for v in corr_with_target]
corr_with_target.plot(kind="barh", ax=ax, color=colors)
ax.axvline(0, color="black", linewidth=0.8)
ax.set_title("Feature Correlation with Home Win")
ax.set_xlabel("Pearson Correlation")
fig.tight_layout()
fig.savefig(PROCESSED_DIR / "eda_correlations.png", dpi=150)
plt.show()

print("\nTop positive correlators (→ home win):")
print(corr_with_target.tail(5))
print("\nTop negative correlators (→ away win):")
print(corr_with_target.head(5))
