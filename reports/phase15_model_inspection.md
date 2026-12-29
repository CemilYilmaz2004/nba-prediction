# Phase-1.5 Modell-Inspektion — RandomForest (28 Features, Test-Saison 2022-23)


Test-Spiele: 1230 | Saisons 2022-23…2022-23 | Features: 28

## Sektion 1 — Kalibration (Home-Win-Wahrscheinlichkeit)


| Bucket | n_samples | mean_pred_proba | actual_home_win_rate |
|---|---|---|---|
| 0.50-0.55 | 184 | 0.526 | 0.543 |
| 0.55-0.60 | 215 | 0.574 | 0.633 |
| 0.60-0.65 | 194 | 0.624 | 0.557 |
| 0.65-0.70 | 151 | 0.673 | 0.722 |
| 0.70-0.75 | 92 | 0.725 | 0.696 |
| 0.75-0.80 | 40 | 0.769 | 0.825 |
| 0.80-0.85 | 6 * | 0.814 | 1.000 |
| 0.85-0.90 | 1 * | 0.855 | 1.000 |
| 0.90-0.95 | 0 | — | — |
| 0.95-1.00 | 0 | — | — |


_* = n < 30 (statistisch wackelig)_


_347 Test-Predictions mit proba < 0.50 (Away-Tip) liegen ausserhalb der Spec-Buckets und sind hier nicht einzeln aufgelistet (spiegelsymmetrisch zur Home-Kalibration)._


## Sektion 2 — Confidence-Stratified Performance


| Band | n_samples | Accuracy | % of Predictions |
|---|---|---|---|
| High  (|p-0.5| > 0.25) | 47 | 0.851 | 3.8% |
| Mid   (0.10 < |p-0.5| <= 0.25) | 549 | 0.634 | 44.6% |
| Low   (|p-0.5| <= 0.10) | 634 | 0.566 | 51.5% |


## Sektion 3 — Top-N High-Confidence Predictions


### Top-10 High-Confidence & KORREKT

| game_id | datum | home | away | pred_proba | predicted | actual | endstand |
|---|---|---|---|---|---|---|---|
| 0022200858 | 2023-02-13 | CLE | SAS | 0.855 | HOME | HOME | 117-109 |
| 0022200113 | 2022-11-02 | MIL | DET | 0.826 | HOME | HOME | 116-91 |
| 0022201184 | 2023-04-04 | MEM | POR | 0.820 | HOME | HOME | 119-109 |
| 0022200100 | 2022-10-31 | MIL | DET | 0.816 | HOME | HOME | 110-108 |
| 0022200663 | 2023-01-16 | MEM | PHX | 0.814 | HOME | HOME | 136-106 |
| 0022200624 | 2023-01-11 | DEN | PHX | 0.807 | HOME | HOME | 126-97 |
| 0022200768 | 2023-01-31 | DEN | NOP | 0.800 | HOME | HOME | 122-113 |
| 0022200242 | 2022-11-20 | SAC | DET | 0.799 | HOME | HOME | 137-129 |
| 0022200696 | 2023-01-21 | MIN | HOU | 0.795 | HOME | HOME | 113-104 |
| 0022200330 | 2022-12-02 | CLE | ORL | 0.794 | HOME | HOME | 107-96 |


### Top-10 High-Confidence & FALSCH

| game_id | datum | home | away | pred_proba | predicted | actual | endstand |
|---|---|---|---|---|---|---|---|
| 0022201218 | 2023-04-09 | CLE | CHA | 0.792 | HOME | AWAY | 95-106 |
| 0022200086 | 2022-10-29 | DAL | OKC | 0.774 | HOME | AWAY | 111-117 |
| 0022200948 | 2023-03-03 | BOS | BKN | 0.767 | HOME | AWAY | 105-115 |
| 0022200043 | 2022-10-23 | LAC | PHX | 0.765 | HOME | AWAY | 95-112 |
| 0022200130 | 2022-11-04 | PHX | POR | 0.764 | HOME | AWAY | 106-108 |
| 0022201170 | 2023-04-02 | SAC | SAS | 0.758 | HOME | AWAY | 134-142 |
| 0022200108 | 2022-11-02 | PHI | WAS | 0.752 | HOME | AWAY | 111-121 |
| 0022200007 | 2022-10-19 | MIA | CHI | 0.749 | HOME | AWAY | 108-116 |
| 0022200460 | 2022-12-19 | SAC | CHA | 0.747 | HOME | AWAY | 119-125 |
| 0022200471 | 2022-12-21 | NYK | TOR | 0.746 | HOME | AWAY | 106-113 |


## Sektion 4 — Home-Bias-Quantifizierung


### Confusion Matrix (Test)

|  | pred AWAY | pred HOME |
|---|---|---|
| true AWAY | 190 | 326 |
| true HOME | 157 | 557 |


_away = class 0, home = class 1_


Predicted Home Rate : 71.8%
Actual Home Win Rate: 58.0%
Delta (pred - actual): +13.7 Prozentpunkte

### Per-Class Metrics

| Klasse | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| AWAY (0) | 0.548 | 0.368 | 0.440 | 516 |
| HOME (1) | 0.631 | 0.780 | 0.698 | 714 |


## Sektion 5 — Single-Game-Inspektion

Übersprungen. Aktivieren mit `--predict-game <GAME_ID>`.
