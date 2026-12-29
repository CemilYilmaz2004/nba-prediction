# Phase-1 Modell-Inspektion — RandomForest (18 Features, Test-Saison 2022-23)


Test-Spiele: 1230 | Saisons 2022-23…2022-23 | Features: 18

## Sektion 1 — Kalibration (Home-Win-Wahrscheinlichkeit)


| Bucket | n_samples | mean_pred_proba | actual_home_win_rate |
|---|---|---|---|
| 0.50-0.55 | 184 | 0.527 | 0.560 |
| 0.55-0.60 | 185 | 0.574 | 0.622 |
| 0.60-0.65 | 199 | 0.625 | 0.573 |
| 0.65-0.70 | 157 | 0.672 | 0.701 |
| 0.70-0.75 | 90 | 0.725 | 0.722 |
| 0.75-0.80 | 51 | 0.772 | 0.745 |
| 0.80-0.85 | 13 * | 0.819 | 0.846 |
| 0.85-0.90 | 1 * | 0.880 | 1.000 |
| 0.90-0.95 | 0 | — | — |
| 0.95-1.00 | 0 | — | — |


_* = n < 30 (statistisch wackelig)_


_350 Test-Predictions mit proba < 0.50 (Away-Tip) liegen ausserhalb der Spec-Buckets und sind hier nicht einzeln aufgelistet (spiegelsymmetrisch zur Home-Kalibration)._


## Sektion 2 — Confidence-Stratified Performance


| Band | n_samples | Accuracy | % of Predictions |
|---|---|---|---|
| High  (|p-0.5| > 0.25) | 66 | 0.758 | 5.4% |
| Mid   (0.10 < |p-0.5| <= 0.25) | 581 | 0.644 | 47.2% |
| Low   (|p-0.5| <= 0.10) | 583 | 0.559 | 47.4% |


## Sektion 3 — Top-N High-Confidence Predictions


### Top-10 High-Confidence & KORREKT

| game_id | datum | home | away | pred_proba | predicted | actual | endstand |
|---|---|---|---|---|---|---|---|
| 0022200858 | 2023-02-13 | CLE | SAS | 0.880 | HOME | HOME | 117-109 |
| 0022200696 | 2023-01-21 | MIN | HOU | 0.834 | HOME | HOME | 113-104 |
| 0022200100 | 2022-10-31 | MIL | DET | 0.831 | HOME | HOME | 110-108 |
| 0022200768 | 2023-01-31 | DEN | NOP | 0.829 | HOME | HOME | 122-113 |
| 0022201184 | 2023-04-04 | MEM | POR | 0.827 | HOME | HOME | 119-109 |
| 0022200242 | 2022-11-20 | SAC | DET | 0.826 | HOME | HOME | 137-129 |
| 0022200113 | 2022-11-02 | MIL | DET | 0.825 | HOME | HOME | 116-91 |
| 0022200330 | 2022-12-02 | CLE | ORL | 0.818 | HOME | HOME | 107-96 |
| 0022200663 | 2023-01-16 | MEM | PHX | 0.814 | HOME | HOME | 136-106 |
| 0022200020 | 2022-10-21 | ATL | ORL | 0.811 | HOME | HOME | 108-98 |


### Top-10 High-Confidence & FALSCH

| game_id | datum | home | away | pred_proba | predicted | actual | endstand |
|---|---|---|---|---|---|---|---|
| 0022201218 | 2023-04-09 | CLE | CHA | 0.811 | HOME | AWAY | 95-106 |
| 0022200948 | 2023-03-03 | BOS | BKN | 0.809 | HOME | AWAY | 105-115 |
| 0022201170 | 2023-04-02 | SAC | SAS | 0.793 | HOME | AWAY | 134-142 |
| 0022200086 | 2022-10-29 | DAL | OKC | 0.786 | HOME | AWAY | 111-117 |
| 0022200054 | 2022-10-25 | OKC | LAC | 0.229 | AWAY | HOME | 108-94 |
| 0022200007 | 2022-10-19 | MIA | CHI | 0.766 | HOME | AWAY | 108-116 |
| 0022200043 | 2022-10-23 | LAC | PHX | 0.763 | HOME | AWAY | 95-112 |
| 0022200130 | 2022-11-04 | PHX | POR | 0.761 | HOME | AWAY | 106-108 |
| 0022200485 | 2022-12-23 | NYK | CHI | 0.759 | HOME | AWAY | 117-118 |
| 0022200460 | 2022-12-19 | SAC | CHA | 0.759 | HOME | AWAY | 119-125 |


## Sektion 4 — Home-Bias-Quantifizierung


### Confusion Matrix (Test)

|  | pred AWAY | pred HOME |
|---|---|---|
| true AWAY | 193 | 323 |
| true HOME | 157 | 557 |


_away = class 0, home = class 1_


Predicted Home Rate : 71.5%
Actual Home Win Rate: 58.0%
Delta (pred - actual): +13.5 Prozentpunkte

### Per-Class Metrics

| Klasse | Precision | Recall | F1 | Support |
|---|---|---|---|---|
| AWAY (0) | 0.551 | 0.374 | 0.446 | 516 |
| HOME (1) | 0.633 | 0.780 | 0.699 | 714 |


## Sektion 5 — Single-Game-Inspektion

Übersprungen. Aktivieren mit `--predict-game <GAME_ID>`.
