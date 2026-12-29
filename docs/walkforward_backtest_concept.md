# Walk-Forward-Backtest — Konzept (Setup B: Finals-Prediction)

**Status:** Konzept. Dieses Dokument spezifiziert *nur*, wie der Backtest
aufgebaut **wäre** — es enthält bewusst **keine Implementierung**. Der Inferenzpfad
(`src/models/predict_score_based.py`) ist bereits datums-parametriert und würde
das Vorhaben ohne neue Feature-Mathematik tragen; das Konzept hält die
methodischen Festlegungen fest, bevor (und falls) Code entsteht.

---

## 1. Ziel und Einordnung

Der Walk-Forward-Backtest beantwortet **eine** Frage sauber:

> Kann die Pipeline für einen historischen Zeitpunkt den Rolling-State exakt so
> rekonstruieren, **wie er damals war** — ohne in die Zukunft zu schauen — und
> daraus eine Prognose erzeugen?

Das ist eine **Architektur-Aussage**, keine ML-Skill-Aussage. Sie stützt die
Projektthese: *der Beitrag ist die Multi-Source-Pipeline, nicht die ML-Tiefe.*
Der Backtest zeigt, dass derselbe Code-Pfad, der live eine 2026er-Finals-Prognose
erstellt, auf sechs vergangene Finals zurückgespult werden kann und dabei
Point-in-Time-korrekt bleibt (kein Train-/Test-Leak, keine Quellen-Anachronismen).

**Was der Backtest ausdrücklich NICHT ist:** ein statistischer Beleg für
Modellgüte. Bei n = 6 Serien ist jede Accuracy-Zahl anekdotisch. Die bereits
dokumentierte Home-Court-Prior-Limitation (Modell prognostiziert tendenziell das
Heimteam) bleibt bestehen — sie wird hier ehrlich gemessen, nicht kaschiert.

---

## 2. Setup B — Definition

**Setup B = Finals-Prediction nach den Conference Finals.** Sobald die zwei
Finalisten feststehen, prognostiziert das Modell die Finals-Serie aus der
**End-of-Regular-Season-Form** beider Teams (jedes Spiel einzeln, Heimvorteil
wechselt mit dem Austragungsort; Aggregation zum Serien-Sieger).

Das deckt sich exakt mit dem `regular_season_only=True`-Pfad der Inferenz: das
Modell sah im Training nur Reg-Season-Rolling-States, also füttern wir es auch im
Playoff-Fall mit Reg-Season-Form (in-distribution).

**Warum Setup B (und nicht ein Game-Level-Rolling-Backtest über ganze Saisons):**

| Kriterium | Setup B (Finals) | Game-Level-Rolling (Alternative) |
|---|---|---|
| Nähe zur Demo | **1:1** — der Live-2026-Pick ist selbst ein Finals-Pick | nur indirekt |
| Interpretierbarkeit | 6 benannte, bekannte Serien — im Vortrag erzählbar | tausende Spiele, anonym |
| Aufwand | 6 Folds | komplettes Retraining je Saison-Schritt |
| Ehrlichkeit | zwingt zur expliziten Home-Court-Diskussion | versteckt Bias im Mittel |

Setup B ist die präsentationstaugliche, narrativ kohärente Wahl. Der
Game-Level-Backtest bliebe als Robustheits-Ergänzung denkbar, ist aber nicht
Gegenstand dieses Konzepts.

---

## 3. Walk-Forward-Schema (Expanding Window)

Klassischer Expanding-Window-Walk-Forward mit **festem Startanker 2004-05**
(30-Team-Ära, Box-Counts ab hier vollständig — dieselbe Grenze wie das
Trainingsuniversum) und je Finals **verschobenem oberen Cutoff**:

```
Anker                                   Cutoff (Reg-Season-Ende)   Prognose
2004-05 ─────────────────────────────►  2017-18                    Finals 2018
2004-05 ──────────────────────────────► 2018-19                    Finals 2019
2004-05 ───────────────────────────────► 2019-20                   Finals 2020
2004-05 ────────────────────────────────► 2020-21                  Finals 2021
2004-05 ─────────────────────────────────► 2021-22                 Finals 2022
2004-05 ──────────────────────────────────► 2022-23                Finals 2023
```

**Leakage-Kontrolle, zweifach:**

1. **Training:** Pro Fold wird nur auf Reg-Season-Spielen **bis einschließlich
   der Cutoff-Saison** trainiert. Spätere Saisons existieren für dieses Modell
   nicht.
2. **Feature-Ebene:** Jedes Feature ist ein `shift(1)`-Rolling-Mean über Spiele
   *strikt vor* dem Zielspiel (bereits im Produktiv-Pfad bewiesen, siehe
   Exact-Match-Proof). Die Finals selbst sind Playoff-Spiele (`game_id ^004`) und
   liegen ohnehin nie im Reg-Season-Trainingsset (`^002`) — die Trennung ist also
   strukturell, nicht nur durch den Cutoff.

Cutoff-Daten werden **nicht hartkodiert**, sondern je Saison empirisch als
`max(date)` über `game_id ^002` aus Mongo bestimmt (robust gegen die
verschobenen COVID-Kalender 2019-20 / 2020-21, siehe §8).

---

## 4. Datenquellen im Backtest — die zentrale methodische Festlegung

> **Backtest-Trainings nutzen `kaggle_historic` mit jeweils verschobenem Cutoff.
> Die Inferenz für die historischen Backtests bleibt im Trainings-Universum —
> ausschließlich `kaggle_historic`, KEIN `kaggle_moore`.**

Das ist die wichtigste Festlegung dieses Konzepts und ergänzt bewusst die in
Block 1.7 eingeführte Train/Inference-Asymmetrie. Die Asymmetrie aus 1.7 (Inferenz
liest zusätzlich Moore) gilt **nur für den Live-Betrieb**, nicht für die
historischen Folds.

**Begründung:**

- **Walsh deckt alle sechs Finals vollständig ab.** `kaggle_historic` reicht bis
  Saison 2022-23 — also bis einschließlich der Finals 2023. Für 2018–2023 ist
  Moore schlicht nicht nötig.
- **Moore überlappt erst ab 2023-24.** Moore in einen 2018–2023-Backtest zu
  ziehen wäre entweder redundant (Walsh hat die Daten) oder — schlimmer — ein
  **Quellen-Anachronismus**: Das Modell sähe zum Cutoff-Zeitpunkt eine Quelle,
  die es in keiner realen Vergangenheits-Situation gesehen hätte. Das verwischt
  die Provenienz und bricht die „Modell sieht nur, was zum Cutoff existierte"-
  Disziplin, die den ganzen Backtest erst aussagekräftig macht.
- **Saubere Provenienz schlägt maximale Datenmenge.** Der wissenschaftliche Wert
  liegt in der Kontrolliertheit, nicht im Daten-Maximalismus.

**Rollenverteilung der Quellen — historischer Backtest vs. Live-Demo 2026:**

| | Trainingsquelle | Inferenzquelle | Begründung |
|---|---|---|---|
| **Backtest 2018–2023** | `kaggle_historic` (Cutoff je Saison) | `kaggle_historic` | Walsh deckt den Zeitraum ab; Quellen-Disziplin |
| **Live-Pick 2026** | `kaggle_historic` (fix, bis 2022-23) | `kaggle_historic` **+ `kaggle_moore`** | Walsh hat keine 2025-26-Daten — nur Moore liefert die aktuelle Form |

Moore ist also **strikt für die Live-Demo 2026 reserviert** — dort gibt es keine
Alternative, weil Walsh 2025-26 nicht kennt. Im historischen Backtest wäre Moore
methodisch unsauber und bleibt außen vor.

---

## 5. Die sechs Finals (2018–2023)

| Jahr | Saison | Matchup (Sieger zuerst) | Serie | Cutoff (Reg-Season-Ende, ca.) |
|------|--------|-------------------------|-------|-------------------------------|
| 2018 | 2017-18 | GSW def. CLE | 4–0 | ~2018-04-11 |
| 2019 | 2018-19 | TOR def. GSW | 4–2 | ~2019-04-10 |
| 2020 | 2019-20 | LAL def. MIA | 4–2 | ~2020-08-14 (Bubble) |
| 2021 | 2020-21 | MIL def. PHX | 4–2 | ~2021-05-16 (verschobene Saison) |
| 2022 | 2021-22 | GSW def. BOS | 4–2 | ~2022-04-10 |
| 2023 | 2022-23 | DEN def. MIA | 4–1 | ~2023-04-09 |

Alle zwölf beteiligten Teams haben zum jeweiligen Cutoff volle
Reg-Season-Historie → kein Cold-Start, kein Low-Confidence-Fall (`min_periods`
ist hier nie kritisch). Cutoff-Daten sind Richtwerte; im Lauf via Mongo-Query
exakt zu ermitteln.

---

## 6. Trainings- und Inferenzprotokoll je Fold

**Training (pro Cutoff):**

1. Feature-Matrix wie `preprocess_score_based.py`, aber Saison-Obergrenze =
   Cutoff-Saison (Filter `season <= "<Cutoff-Saison>"`, weiterhin
   `source == kaggle_historic`, `game_id ^002`, `season >= 2004-05`).
2. **Hyperparameter eingefroren** auf die konservativen Phase-1-Werte. Bewusst
   **kein** Per-Fold-Tuning — das vermiede einen subtilen Tuning-Leak und hält
   die sechs Modelle vergleichbar.
3. Chronologischer Train/Val-Split innerhalb des Cutoffs (z. B. letzte Pre-Cutoff-
   Saison als Holdout), nur zur Sanity-Kontrolle — keine Modellauswahl darauf.
4. RandomForest als Primärmodell (XGBoost als Vergleich optional), `random_state=42`.

**Inferenz (pro Finals-Spiel):**

1. `predict_matchup(home, away, date=<Spieldatum>, regular_season_only=True)` —
   derselbe Pfad wie live, nur mit historischem Datum und dem Cutoff-Modell.
2. Heim/Auswärts wechselt mit dem Austragungsort; jedes der bis zu 7 Spiele wird
   einzeln prognostiziert.
3. **Wichtig für die Quellen-Disziplin:** Im Backtest läuft die Inferenz gegen ein
   Mongo-/Filter-Setup, das Moore ausschließt (s. §4). Konkret hieße das, den
   `INFERENCE_SOURCES`-Filter für den Backtest auf `(kaggle_historic,)` zu
   reduzieren — eine Backtest-Konfiguration, **nicht** eine Änderung am
   Live-Default. (Reine Konzept-Notiz; keine Umsetzung in diesem Block.)

---

## 7. Auswertung / Metriken

| Metrik | Was sie misst | Erwartung |
|---|---|---|
| **Serien-Sieger-Accuracy** (n=6) | grobe Trefferquote | anekdotisch, klein |
| **Game-Level-Accuracy** | Spiel-für-Spiel-Treffer | dominiert vom Heimvorteil |
| **Brier-Score** auf P(home win) | Kalibrierung der Wahrscheinlichkeit | aussagekräftiger als Accuracy bei kleinem n |
| **Home-Bias-Check** | Anteil prognostizierter Heimsiege vs. tatsächlich | Bestätigung der bekannten +13.5pp-Limitation |

**Erwartetes (ehrliches) Ergebnis:** Da das Modell konstant das Heimteam
favorisiert, hängt die Serien-Prognose primär am wechselnden Heimvorteil — genau
wie im 2023er-Replay (DEN@home 0.565, MIA@home 0.624, 2/5 game-level). Der
Backtest wird diesen Effekt über sechs Serien systematisch sichtbar machen. Das
ist ein **Resultat**, kein Defizit: Es belegt, dass ein Reg-Season-Form-Modell
Playoff-Auswärtsdominanz strukturell nicht sieht.

---

## 8. Reproduzierbarkeit & offene Punkte

- **COVID-Kalender 2019-20 / 2020-21:** Reg-Season-Ende verschoben (Aug 2020 bzw.
  Mai 2021), Finals außerhalb des üblichen Junis. Deshalb Cutoff je Saison **per
  Mongo-Query** (`max(date)` über `^002`) statt fixem April-Datum.
- **Team-Abkürzungen:** alle sechs Matchups nutzen kanonische Abkürzungen
  (GSW, CLE, TOR, LAL, MIA, MIL, PHX, BOS, DEN) — konsistent mit Walsh; keine
  Moore-spezifischen Mappings (z. B. `SAN`→`SAS`) nötig, da Moore hier nicht
  beteiligt ist.
- **Determinismus:** `random_state=42` über alle Folds.

---

## 9. Abgrenzung zur bestehenden Validierung

| Beleg | Was er zeigt | Verhältnis zum Walk-Forward |
|---|---|---|
| **Exact-Match-Proof** (`validate_inference.py`) | Feature-Rekonstruktion = Trainings-identisch (26/26, max \|Δ\| ~1e-16) | Fundament — sichert, dass jeder Fold korrekt rekonstruiert |
| **2023-Finals-Replay** (bereits gelaufen, 2/5) | eine Finals-Serie | **ein Fold** des Walk-Forwards — ABER mit dem vollen 2022-23-Modell, nicht per-Cutoff retrainiert. Der Walk-Forward verallgemeinert ihn mit sauberem Per-Fold-Cutoff. |

Der entscheidende Unterschied zum vorhandenen Replay: dieser nutzte das fertige,
bis 2022-23 trainierte Modell. Für 2023 ist das leak-frei (Finals sind `^004`,
nicht im `^002`-Set), für 2018–2022 wäre es das **nicht** — daher das
Per-Cutoff-Retraining im Konzept.

---

## 10. Warum hier keine Implementierung

Block 2 ist als Konzept-Block spezifiziert. Die Umsetzung wäre überschaubar — eine
Schleife über die sechs Cutoffs (Retrain → Predict → Score) auf dem vorhandenen,
datums-parametrierten Inferenzpfad — bringt aber vor der Demo-Priorität keinen
zusätzlichen Story-Wert. Das Dokument fixiert die Methodik, damit eine spätere
Implementierung nicht erneut über Quellen-Disziplin, Cutoff-Bestimmung und
Leakage-Kontrolle entscheiden muss.
