# NBA Game Outcome Prediction

Big Data Seminar — HM München (Topic 30: "Big Data Anwendungen im Sport")

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Set your MongoDB connection string:
```bash
export MONGODB_URI="your_connection_string"
```

---

## Pipeline (run in this order)

### 1. Fetch box scores from NBA API → MongoDB
```bash
python -m src.data.fetch_boxscores
```
Only needed when new games should be added. Skips games already in the DB.

### 2. Preprocess + feature engineering
```bash
python -m src.data.preprocess
```
Reads from MongoDB, computes 5-game rolling stats, saves:
- `data/processed/features.parquet` — training data (721 games)
- `data/processed/team_current_stats.parquet` — latest stats per team (used for prediction)

### 3. Train models
```bash
python -m src.models.train
```
Trains RandomForest and XGBoost on a chronological train/test split. Saves:
- `data/models/xgboost.joblib`
- `data/models/randomforest.joblib`
- `data/models/feature_cols.joblib`
- `data/processed/roc_curves.png`
- `data/processed/feature_importance.png`

**Results (2024-25 season, 145 test games):**

| Model        | Accuracy | ROC-AUC |
|--------------|----------|---------|
| XGBoost      | 68.3%    | 0.637   |
| RandomForest | 63.4%    | 0.650   |

Baseline (always predict home win): **58.0%**

---

## Predict a Matchup

```bash
python -m src.models.predict <HOME> <AWAY>
```

First argument = Home team, second = Away team (NBA abbreviations).

**Examples:**
```bash
# Timberwolves (Home) vs Lakers (Away)
python -m src.models.predict MIN LAL

# Lakers (Home) vs Celtics (Away)
python -m src.models.predict LAL BOS

# Use RandomForest instead of XGBoost
python -m src.models.predict MIN LAL --model randomforest

# Simulate injury: Anthony Edwards out (home stars reduced to 1)
python -m src.models.predict MIN LAL --home-stars 1

# Simulate load management: LeBron sits (away stars reduced to 1)
python -m src.models.predict MIN LAL --away-stars 1
```

**All available team abbreviations** — pass any invalid abbreviation to see the full list:
```bash
python -m src.models.predict XYZ LAL
```

**Parameters:**

| Parameter | Description | Default |
|-----------|-------------|---------|
| `home` | Home team abbreviation (e.g. `LAL`) | required |
| `away` | Away team abbreviation (e.g. `BOS`) | required |
| `--model` | `xgboost` or `randomforest` | `xgboost` |
| `--home-stars` | Star players available for home team | `2` |
| `--away-stars` | Star players available for away team | `2` |

---

## Project Structure

```
├── data/
│   ├── processed/          # features.parquet, team_current_stats.parquet, plots
│   └── models/             # trained model files (.joblib)
├── notebooks/              # exploratory analysis
├── src/
│   ├── data/
│   │   ├── fetch_boxscores.py   # NBA API → MongoDB
│   │   └── preprocess.py        # MongoDB → feature matrix
│   ├── features/
│   │   ├── engineering.py       # rolling stats, blowout features
│   │   └── lineup.py            # star player availability
│   ├── models/
│   │   ├── train.py             # model training & evaluation
│   │   └── predict.py           # win probability for a matchup
│   └── utils/
│       └── mongodb_client.py    # MongoDB connection helper
└── tests/
```
