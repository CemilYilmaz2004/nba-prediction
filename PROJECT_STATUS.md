# Projekt-Status — NBA Game Outcome Prediction

> **Hinweis:** Momentaufnahme vom Projektabschluss (Stand 14.06.2026, Vortrag 07.07.2026).
> Bewusst unverändert erhalten — das Dokument belegt den Arbeitsstand und die
> Entscheidungswege während des Projekts, nicht einen offenen Aufgabenstand.

Zentraler Anlaufpunkt für den Projektstand. Detailbefunde liegen in `reports/`;
dieses Dokument verweist darauf, statt sie zu duplizieren.

---

## 1. Quick Status

| | |
|---|---|
| **Letztes Update** | 2026-06-14 |
| **Aktuelle Phase** | ✓ **Finals beendet — NYK Champion 4:1.** Spiel 5 nachgetragen (`live_predictions_2026.md`): NYK 94 – SAS 90 @SAS → 06-02-Pick SAS (P=0.6456) **✗ Fehler** (fünfter Auswärtssieg). **Formale Finals-Pick-Bilanz: 1/5**; auch beide Serien-Level-Picks (naiv SAS 4:3 + Serien-Predictor P(SAS)=63.6 %) lagen falsch — Champion NYK. 4 von 5 Spielen Auswärtssiege: Home-Court-Prior-Blindfleck bis auf Serienebene. Moore-Refresh (latest gameDate 06-13, Collection 70.299 Docs) + Konsistenz-Gate (165 Felder, 0 Abw. → PASS). **Schritt 2e komplett erledigt:** (i) Conditional-Series-Update + 2 Verlaufs-Plots (Linie + Markov-Baum), (ii) Live-Validierungs-Chart (Streu, n=7, Trefferquote 2/7) — alle EN BLOC aus eingefrorenen 06-02-Probs, log unangetastet |
| **Nächster Schritt** | ⏳ **A2 Resilienz-Log narrativ auswerten** (Schritt 4), dann **Vortragsfolien** (Schritt 5). 2e-Plots sind Folien-14-Kandidaten. Optional: Content-Hashing-Future-Work |
| **Tage bis Vortrag** | 23 (Vortrag 07.07.2026) |
| **Nächste harte Deadline** | A2-Resilienz-Auswertung; danach Folienbau (Vortrag 07.07.2026) |

---

## 2. Architektur-Überblick

Big-Data-Seminararbeit (Topic 30, Prof. Dr. Staudt): Vorhersage des Spielausgangs
von NBA-Partien. Der wissenschaftliche Beitrag ist die **Multi-Source-Daten-Pipeline**,
nicht die ML-Tiefe — das Modell ist End-to-End-Validierungswerkzeug, kein Headline-Resultat.

Drei-Säulen-Architektur (Eigenleistung):
- **Resilienz** — Patterns gegen instabile APIs (Tenacity-Retry mit jittered Backoff,
  Salami-Taktik bei Team-Queries, idempotente Upserts, `api_call_log`-Trace).
- **Schema-Flexibilität** — drei strukturell verschiedene Quellen (Live-`nba_api`-JSON,
  historische Walsh-CSV, Moore-CSV im Long-Format) vereint in einer `games`-Collection
  (Data-Lake-Pattern: `source`-Feld, Composite-`_id`).
- **Skalierbarkeit** — empirisch via pandas-vs-PySpark-Studie (noch offen).

**Stack:** Python 3.11, MongoDB Atlas (Free Tier), `pymongo` + `tenacity`, `pandas`,
`scikit-learn` + `xgboost`, PySpark (lokal, geplant), Jupyter (Demo).
**Datenquellen:** Kaggle "NBA Database" (Wyatt Walsh, historisch bis 2022-23) +
Kaggle "Historical NBA Data" (Eoin Moore, ab 2023-24 inkl. laufender Saison) +
`nba_api` (live, derzeit soft-banned).

---

## 3. Abgeschlossene Phasen

### ✓ Phase 0 — Setup & Multi-Source-Migration
- Repo-Setup, `venv`, MongoDB-Atlas-Anbindung via `MONGODB_URI`.
- Beide Quellen in unified Schema (`games`, Composite-`_id = {source}__{game_id}`).
- Kaggle-Batch-Import (`import_from_kaggle.py`) + nba_api-Live-Fetch + Migration der
  Legacy-`box_scores` → unified.
- **Output:** `games`-Collection mit Kaggle + nba_api Docs (siehe Sektion 7).

### ✓ Phase 1 — Score-based Modell
- 18 rollierende Features (Win-Rate, Punktedifferenz, Rest, Season-Phase, H2H) aus
  reinen Endständen, chronologischer Split (Train ≤2020 / Val 2021 / Test 2022-23).
- RandomForest + XGBoost, konservative Hyperparameter.
- **Test-AUC RF 0.622** (marginal besser als XGB), Home-Bias RF +13.5pp / XGB +2.2pp.
- Key Findings: gute Kalibration bis ~0.75; High-Confidence-Band (5.4% der Spiele)
  mit 75.8% Accuracy → Confidence-Filtering-Potenzial.
- Detail: `reports/phase1_model_inspection.md`, `reports/phase_findings.md`.

### ✓ Phase 1.5 — Four-Factors-Erweiterung
- `team_box`-Sub-Doc (14 Box-Score-Counts/Team) in Mongo nachgezogen; ab 2004-05
  zu 100% vollständig. Daraus rollierende Four Factors + def. eFG% (18→28 Features).
- **Bewusster Befund — kein Lift:** RF Test-AUC 0.622→0.6217, Home-Bias +13.5→+13.7pp;
  XGB AUC 0.620, Bias +2.2→+4.3pp. Box-Features ranken niedrig (efg_off ~0.038).
- Interpretation: rollierende Punktedifferenz kodiert Schießeffizienz bereits — mehr
  Box-Detail liefert kein zusätzliches Signal. Stützt die These „Pipeline ist der
  Beitrag, nicht ML-Tiefe". **Negativergebnis ist ein Resultat, kein Defizit.**
- Detail: `reports/phase15_planning.md`, `reports/phase15_model_inspection.md`.

### ✓ Inferenz-Pfad (score_based) — finalisten-agnostisch & validiert
- `src/models/predict_score_based.py`: rekonstruiert Rolling-State beider Teams
  über eine synthetische Target-Row + den **unveränderten** `build_score_based_features`
  (kein Re-Implementieren der Feature-Mathematik → keine Train-Inference-Drift).
- **Exact-Match-Beweis** (`scripts/validate_inference.py`): 26/26 Test-Spiele,
  max |Δ| = 0.00e+00 vs. gespeicherte Modell-Proba. Belegt Train-Inference-Konsistenz.
- min_periods-Verhalten dokumentiert (≥10 full, 1–9 low-confidence, 0 cold-start-Prior).
- Altes `predict.py` verworfen (inkompatibel).
- **Block 1.7 (2026-05-27): Inferenz liest jetzt beide Kaggle-Quellen.**
  Quellenfilter `kaggle_historic` → `{kaggle_historic, kaggle_moore}`
  (`INFERENCE_SOURCES`). Training UNVERÄNDERT (Filter sitzt in
  `preprocess_score_based.py`→Parquet; `train_score_based.py` liest nur Parquet),
  nba_api weiterhin ausgeschlossen. Re-Validierung: Exact-Match 26/26 (max |Δ|
  1.11e-16), DEN-MIA-Replay unverändert 2/5 (Cutoff Juni 2023 < Moore-Beginn), Smoke
  2025-26 grün. Neue Diagnostics `latest_source_*` belegen pro Prognose Moore-Form
  (2026-04-12) statt stale Walsh-Form (April 2023).

### ✓ Moore-Integration — dritte Quelle (Säule Schema-Flexibilität)
- `src/data/import_from_moore.py`: importiert Eoin-Moore-Datensatz ab Saison 2023-24
  (typecode-2|4 = Regular Season + Playoffs), `source="kaggle_moore"`, idempotenter
  Upsert. **3927 Dokumente** eingefügt, Walsh/nba_api unangetastet.
- **Konsistenz-Gate bestanden** (`scripts/check_moore_walsh_consistency.py`): 10
  überlappende Spiele (2020-23), 330 Felder, **0 Abweichungen**, 0 Score-Diskrepanzen,
  Box-Scores bit-identisch.
- Eine Mapping-Eigenheit: Moore labelt San Antonio `SAN` → Override auf `SAS`
  (Walsh/NBA-Standard). gameId 8-stellig → `zfill(10)` quellenkonsistent.
- **2025-26 jetzt in Mongo verfügbar** — schließt die Lücke nach dem nba_api-Soft-Ban.
- Detail: `reports/kaggle_moore_inspection.md`, `reports/phase_findings.md`.

### ✓ A3 — Skalierungsstudie pandas vs. PySpark (Säule 3)
- Quelle: **`play_by_play`** (13,6 M Event-Zeilen) aus der rohen Kaggle-SQLite —
  bewusst NICHT Mongo (Atlas Free Tier 512 MB hält das Volumen nicht). Subsets
  1k/10k/100k/1M/5M/13,6M einmalig nach Parquet materialisiert (`prepare_subsets`).
- Kernel: `groupBy(game_id).agg(count, nunique(eventmsgtype), max(period))` —
  identische Arbeit für beide Engines, shuffle-lastiger Reduce. Median aus 3 Reps,
  1 Warm-up verworfen.
- **Echter Compute-Crossover bei ~13,6 M Zeilen** (pandas 0,60 s vs. Spark-Compute
  0,34 s) — ohne synthetisches Upsampling. Aber Sparks Session-Startup (~2,2 s fix)
  macht den *Single-Run* erst im Service-Modus rentabel → Chart zeigt beide
  Spark-Linien (Compute / inkl. Startup).
- Stack: **PySpark 4.0 auf Java 21** (LTS, bereits installiert; Spark 3.5 deckte nur
  Java 17). `JAVA_HOME` per-Prozess gesetzt, System-Java 25 unangetastet.
- Detail: `reports/phase_findings.md`, `docs/spark_setup.md`. Artefakte:
  `data/processed/scaling_benchmark.json` + `scaling_benchmark.png`.

---

## 4. Offene Schritte (priorisiert)

| Prio | Schritt | Status | Deadline |
|------|---------|--------|----------|
| 1 | ~~Inferenz-Quellenfilter `kaggle_historic` → `{kaggle_historic, kaggle_moore}` erweitern~~ | ✓ erledigt 2026-05-27 (Block 1.7) | — |
| 1b | ~~**Block 2:** Walk-Forward-Backtest-Konzept (Setup B, Finals-Prediction) — Doku~~ | ✓ erledigt 2026-05-27 → `docs/walkforward_backtest_concept.md` | — |
| 2 | ~~Demo-Finals-Pick (SAS vs NYK) eintragen~~ | ✓ erledigt 2026-06-01 → `reports/live_predictions_2026.md` | — |
| 2b | Finals-Ergebnisse nach jedem Spiel nachtragen + Trefferquote auswerten | ⏳ laufend (Serienstart ~04.06.2026) | bis Serienende |
| 2c | Refresh-Automatisierung entscheiden (Moore: aktuell **manuell**, ein Befehl — kein Scheduler) | ⏳ offen — siehe Sektion 9 | vor Demo |
| 2d | ~~**Serien-Predictor implementieren** (Ebene 2 auf dem Game-Predictor): Best-of-7-Aggregation aus Pro-Spiel-Probs + Heimrecht-Muster. Analytischer Markov-/Baum-Ansatz (primär) + Monte Carlo als Cross-Check.~~ | ✓ erledigt 2026-06-02 → `src/models/series_predictor.py` (+ `tests/test_series_predictor.py`, 15/15). Finals: P(SAS Serie)=63.6 %, „SAS in 7"; analytisch≈MC \|Δ\|=0.0004. `live_predictions_2026.md` + `phase_findings.md` aktualisiert | — |
| 2e | ⭐ **Visualisierungen nach Serienende (Details im Block direkt unter dieser Tabelle):** (i) **Win-Probability-Verlauf der Serien-Prognose** → **ZWEI Plots** (Plot 1 Linie + Plot 2 Tree-mit-Truth-Path), Vortragsverwendung **Mitte Juni beim Folienbau** entschieden, Kandidat für **Folie 14 / visueller Höhepunkt**; Conditional Series Updates des Serien-Predictors pro Spiel; (ii) **Live-Validierungs-Chart** — Pick-Prob vs. Ergebnis (Streudiagramm). **Beide eingefroren auf 06-02-Pro-Spiel-Probs (ADR), EN BLOC nach Serienende.** — Modul Live-Validierung: `src/models/plot_live_validation.py` (analog `plot_series.py`), liest `reports/live_predictions_2026.md`, parst **alle** geloggten Live-Picks (inkl. Conference Finals, nicht nur Finals) + Ergebnisse und plottet. **X:** Spiele chronologisch (Spiel-ID o. Datum, je nach Lesbarkeit) · **Y:** P(Home gewinnt) [0,1] · 50%-Referenzlinie horizontal (gestrichelt, grau) · ein Punkt/Spiel · Farbe grün=Pick korrekt, rot=Pick falsch · Folien-Annotation „n = X. Anekdotische Validierung, nicht statistisch belastbar." · Footer identisch zum Pre-Finals-Snapshot (visuelle Konsistenz). Output `data/processed/live_validation_2026.{png,svg}`, Aufruf `python -m src.models.plot_live_validation`. **Begründung Option 2 (Streu) statt Option 1 (kumulative Trefferquote):** verbindet Confidence + Outcome visuell, reift mit der Confidence-Stratifizierungs-Story (Phase-1-High-Confidence-Band, Sektion 6); kumulative Quote ist bei kleinem n methodisch problematisch + visuell schwach. **Parser-Hinweis (Entscheidung 06-04):** Parser muss **zwei** Eintragsformate unterstützen — Block-Form (WCF: ein Block/Spiel) + Tabellen-Form (Finals: 7-Zeilen-Tabelle); beide liefern dasselbe Tupel `(spiel/datum, P(home), pick, ergebnis, ✓/✗)`, der Tabellen-Pfad fächert auf bis zu 7 Punkte auf. Logbuch bleibt **unangetastet** — Vereinheitlichung wäre eine retroaktive Änderung an einem prospektiven Dokument und höhlte das „prospektiv dokumentiert"-Argument aus. **Format ab 06-04 eingefroren:** neue Picks folgen einer der zwei existierenden Formen, kein drittes Layout → „zwei Parser" ist Obergrenze, nicht Startpunkt. | **(i) ✓ erledigt 2026-06-14** — Conditional-Series-Update + ZWEI Plots (Linie + Markov-Baum mit Truth-Path) aus eingefrorenen 06-02-Probs → `src/models/plot_series_evolution.py`, `series_evolution_{line,tree}_finals2026.{png,svg}`; neue `conditional_series_win_prob`/`series_win_prob_trajectory` in `series_predictor.py` (+13 Tests). **(ii) ✓ erledigt 2026-06-14** — Live-Validierungs-Chart (Streu) → `src/models/plot_live_validation.py`, `live_validation_2026.{png,svg}`; Parser liest Logbuch unverändert, n=7, Trefferquote 2/7, alle Picks Heim-Picks (Home-Bias visuell), 5 Parser-Tests. **Gesamt-Suite series+live: 33/33, ruff sauber** | ✓ erledigt 2026-06-14 |
| 3 | ~~A3 Skalierungsstudie pandas vs. PySpark (Säule 3)~~ | ✓ erledigt 2026-05-23 | — |
| 4 | A2 Resilienz-Log narrativ auswerten | ⏳ offen | vor Ausarbeitung |
| 5 | Vortragsfolien | ⏳ offen | 07.07.2026 |
| 6 | Ausarbeitung schreiben | ⏳ offen | 31.07.2026 |
| FW | **Content-Hashing für Quell-Refresh** (Pro-Spiel-Score-Hash o. versioniertes CSV-Diff im Refresh-Log) — macht stille Upstream-Korrekturen sichtbar | ⏳ **Future Work** — Verbesserungsvorschlag, dokumentiert in `phase_findings.md` 06-02. Umsetzung **optional vor Vortrag**: falls Zeit nach Serien-Predictor, sonst Future-Work-Abschnitt der Ausarbeitung | optional |

---

### ⭐ Schritt 2e — Visualisierung: Win-Probability-Verlauf der Serien-Prognose (Folie 14, visueller Höhepunkt)

> **NICHT VERGESSEN — umzusetzen EN BLOC nach Serienende, nicht live während der Finals.**
> Begründung: Der Verlauf ist deterministisch rückwirkend rekonstruierbar
> (Pro-Spiel-Wahrscheinlichkeiten eingefroren, Serien-Stände aus dem Logbuch) — kein
> Live-Druck nötig.

**Konzept — Conditional Series Updates:** nach jedem gespielten Finals-Spiel den
**existierenden** Serien-Predictor (`src/models/series_predictor.py`) mit dem
aktualisierten Serien-Stand neu aufrufen. Die Markov-Rekursion läuft ab 0-0, dann
1-0 / 0-1, dann 2-0 / 1-1 / 0-2 … bis zur Serien-Entscheidung. Es ändert sich nur der
**Startpunkt** der Rekursion (andere Markov-Aufgabe), nicht das Modell.

> **HARTER CONSTRAINT (ADR):** Die Pro-Spiel-Wahrscheinlichkeiten dürfen **NIEMALS** neu
> generiert werden. Sie kommen ausschließlich aus dem dokumentierten **06-02-Snapshot**
> (RS-only-Form, `p_home`/`p_away` eingefroren). Jede Neuberechnung mit Playoff-Form
> wäre ein **Distribution-Mismatch** und eine **ADR-Verletzung**. Das Modell macht
> keine neuen Predictions — nur die Markov-Startposition wandert.

Methodisch sauber: kein Lernen aus Playoff-Spielen, in-distribution, konsistent mit der
Logik der 06-02-Picks.

**Dual-Output-Entscheidung (06-04):** Statt eine Option als Standard zu wählen,
werden **ZWEI** Plots gebaut. Beide entstehen **EN BLOC nach Serienende** aus den
eingefrorenen **06-02-Pro-Spiel-Probs** (ADR-konform — keine Neuberechnung). Die
**Vortragsverwendung wird Mitte Juni beim Foliendeck-Bau** entschieden: beide
Varianten haben methodischen Wert, die nicht-genutzte landet als Backup-Folie oder
als Abbildung in der Ausarbeitung. Mehraufwand für Plot 2 ≈ 1–2 h.

- **Plot 1 — Linienplot (Win-Probability-Verlauf), matplotlib.** Schritt-/
  Punkt-Linien-Plot. X: Spielnummer 0…Serienende · Y: P(SAS gewinnt Serie) [0,1] ·
  50%-Referenzlinie horizontal gestrichelt · Annotation pro Punkt: tatsächlicher
  Spielausgang (W/L für SAS) · Endpunkt 100 % oder 0 % (Serie entschieden) · Style
  konsistent mit `plot_series.py` / `plot_scaling.py`. **Längen-Verteilung** (ehem.
  Option 2) ist **kein** separater Output mehr — optional als Inset integrieren,
  falls visuell sinnvoll, sonst weglassen. Output:
  `data/processed/series_evolution_line_finals2026.{png,svg}`.
- **Plot 2 — Tree-Darstellung mit Truth-Path.** Vollständiger Markov-Baum über die
  Serie. Knoten = mögliche Serien-Stände, Kanten = Spielausgänge · Knoten-
  Beschriftung mit P(SAS gewinnt Serie **ab diesem Knoten**) · Farbcodierung der
  Knoten nach SAS-Wahrscheinlichkeit · tatsächlich gespielter **Truth-Path**
  deutlich hervorgehoben (dickere Linie, Pfeil-Marker) · Endknoten der Serie
  markiert. **Tool-Empfehlung:** matplotlib mit manueller Gitter-Anordnung der
  Knoten (Lattice, z. B. x = gespielte Spiele, y = w_seed − w_other) — kein
  Graphviz-System-Dependency, style-konsistent, reproduzierbar; networkx optional
  als Layout-Helfer. Graphviz nur, falls es bei der Umsetzung sichtbar saubereres
  Layout liefert (freie Wahl bei Implementierung). Output:
  `data/processed/series_evolution_tree_finals2026.{png,svg}`.

**Begründung Dual-Output:** Vortrags-Entscheidung erst beim Folienbau; beide
Varianten methodisch wertvoll. Implementierung beider Plots weiterhin EN BLOC nach
Serienende — der Verlauf ist deterministisch rückwirkend rekonstruierbar.

---

## 5. Drei Säulen — Status

| Säule | Status | Belegt durch |
|-------|--------|--------------|
| Resilienz | ⏳ technisch demonstriert, Doku offen | Tenacity-Retry, Soft-Ban-Log (`api_call_log`) |
| Schema-Flexibilität | ✓ demonstriert | Multi-Source in unified Schema, 2012-13-Lücke als Argument |
| Skalierbarkeit | ✓ belegt | A3: pandas-vs-PySpark auf play_by_play (13,6 M), echter Compute-Crossover |

---

## 6. Story-Bausteine für die Ausarbeitung

Methodische Diskussionspunkte, die belegt vorliegen:
- **Modellwahl-Trade-off RF vs. XGB** — RF marginal höhere AUC, aber deutlich höherer Home-Bias (+13.5 vs +2.2pp).
- **Score-only vs. Four-Factors-Negativergebnis** — reichere Box-Score-Features bringen keinen Lift, weil Punktedifferenz Effizienz bereits kodiert.
- **Datenlücke 2012-13** — fehlt komplett in der Kaggle-Quelle → konkretes Multi-Source-Argument (Einzelquelle hat blinde Flecken).
- **Soft-Ban als API-Governance-Lektion** — nba_api antwortet mit ReadTimeout statt HTTP 429 → Resilienz-Design muss darauf reagieren.
- **Home-Bias als Limitation** — Modell überpredicted Heimsiege; ehrlich als Grenze benannt.
- **Bewusster Scope-Verzicht** — `line_score` / `other_stats` / `inactive_players` mit Begründung weggelassen (Coverage-Lücken, fehlendes Importance-Signal).
- **Skalierungs-Crossover & Service-vs-Single-Run** — Spark-Compute überholt pandas erst bei ~13,6 M Zeilen; der fixe Session-Startup verschiebt den *praktischen* Break-even nach hinten. Zeigt, dass „Big Data"-Tooling kein Selbstzweck ist — die Engine-Wahl hängt am Volumen UND am Betriebsmodus.
- **Komponierbarkeit der Pipeline-Ausgabe** — der Serien-Predictor (✓ implementiert, Ebene 2) setzt eine analytische Best-of-7-Aggregation auf den **unveränderten** Game-Predictor; kein Re-Training nötig. Monte-Carlo-Cross-Check stimmt mit dem analytischen Wert überein (|Δ|=0.0004). Stützt erneut „Beitrag ist die Architektur, nicht die ML-Tiefe". Detail: `docs/series_predictor_concept.md`.
- **Cross-Method-Validierung als drittes Element der methodischen Linie** — Markov-Rekursion vs. Monte Carlo stimmen auf **|Δ|=0.0004** überein. Reiht sich ein neben **Cross-Source** (0/330 Felder Moore-vs-Walsh) und **Cross-Run** (26/26 Inferenz-vs-gespeicherte-Proba): drei unabhängige Konsistenz-Belege über verschiedene Achsen — ein wiederkehrendes Qualitäts-Muster, nicht ein Einzelfall.
- **Unsicherheits-Verteilung als Reflexions-Material (Wahrscheinlichkeit ≠ Sicherheit)** — die Serienlängen-Verteilung zeigt: 63.6 % Serien-Wahrscheinlichkeit für SAS ist kompatibel mit hoher Spiel-für-Spiel-Unsicherheit; das wahrscheinlichste *Einzel*-Ergebnis (SAS in 7) trägt nur **20.1 %**. Gutes Vortrags-Material, um den Unterschied zwischen Serien-Favorit und „sicherer Sache" sauber zu trennen.

---

## 7. Datenstand

| Collection | Quelle (`source`) | Docs | Zeitraum | Box-Score |
|---|---|---|---|---|
| `games` | `kaggle_historic` (Walsh) | 65.642 | 1946-47 … 2022-23 | `team_box`-Sub-Doc (ab 2004-05 vollständig) |
| `games` | `kaggle_moore` (Moore) | 3.935 | 2023-24 … 2025-26 (inkl. Playoffs/Finals) | `team_box`-Sub-Doc (100% vollständig) |
| `games` | `nba_api` | 721 | 2024-25 (Teil) | embedded `box_score` |
| | **Σ** | **70.298** | | |

**Letzter Refresh 2026-06-11** (`scripts/refresh_moore.py`, ohne `--skip-download`):
CSV changed, latest `gameDate` **2026-06-10**, +1 neuer Doc (3934 → 3935, =Finals G4
`0042500404`), 3934 idempotent ge-upsertet (Timestamp-Churn), 0 failed. Cross-Source-
Spot-Check 5 Spiele / 165 Felder / 0 Diff → PASS. Log: `reports/moore_refresh_log.md`.
Trainingsuniversum (Regular Season, 2004-05 …, `^002`, **nur Walsh**): 21.579 Spiele.
Inferenz-Universum (seit Block 1.7): **Walsh + Moore** (`INFERENCE_SOURCES`),
gleiche Shape-Filter — Walsh liefert ≤2022-23, Moore 2023-24+, lückenlos konkateniert.
`box_scores` (Legacy): nach Migration verifiziert, Drop ausstehend.

---

## 8. Repo-Übersicht

| Pfad | Inhalt |
|------|--------|
| `src/data/` | Import (`import_from_kaggle`, `import_from_moore`), Migration, Preprocessing (`preprocess_score_based`, `preprocess_box_based`), Schema (3 Quellen) |
| `src/features/` | Feature-Engineering — `score_based` (18 Features), `box_score_based` (Four Factors, 10) |
| `src/models/` | Training (`train_score_based`), Inferenz/Game-Predictor (`predict_score_based`, finalisten-agnostisch, validiert), Serien-Predictor (`series_predictor`, **✓ implementiert** — Ebene 2, Best-of-7-Aggregation analytisch + MC-Cross-Check), Serien-Visualisierung (`plot_series` → `data/processed/series_prediction_finals2026.{png,svg}`) |
| `src/scaling/` | pandas-vs-PySpark-Benchmark (A3, noch offen) |
| `src/utils/` | `mongodb_client`, `api_call_log` (Resilienz-Trace) |
| `scripts/` | `inspect_phase1_predictions`, `probe_nba_api`, `validate_inference`, `check_moore_walsh_consistency`, `refresh_moore` (Moore-Refresh-Wrapper) |
| `reports/` | Detailreports + `phase_findings.md` (maschinelles Logbuch) + `live_predictions_2026.md` (prospektive Picks) + `moore_refresh_log.md` (Refresh-Paper-Trail) |
| `data/` | gitignored — lokaler Mongo-Mirror / Parquet / Modelle, nicht persistent versioniert |

---

## 9. Daten-Refresh & Automatisierungs-Status

**Frage: Ist der Kaggle-/Moore-Refresh automatisiert? — Teilweise.**

- **Was automatisiert IST:** `scripts/refresh_moore.py` bündelt das vorher manuelle
  Drei-Schritt-Ritual (Kaggle-CLI-Download → Entpacken → `import_from_moore`) in
  **einen idempotenten Befehl**. Enthält: Preflight-Check (CLI + Token vorhanden?),
  Tenacity-Retry mit Backoff auf den Download (3 Versuche, deckt transiente 5xx/Netz),
  CSV-Snapshot-Vergleich (changed?), Ermittlung des jüngsten `gameDate`, idempotenten
  Upsert und **automatisches Anhängen einer Zeile an `reports/moore_refresh_log.md`**
  (Paper-Trail: wann gezogen, Deltas, latest_gameDate).
- **Was NICHT automatisiert ist:** Es gibt **keinen Scheduler** — kein cron, kein
  launchd, kein CI-Job (verifiziert am 2026-06-01). Der Befehl muss **manuell**
  angestoßen werden. „Automatisiert" heißt hier: *ein Befehl, reproduzierbar,
  geloggt* — nicht *unbeaufsichtigt nach Zeitplan*.
- **Bewertung für das Seminar:** Für eine Demo-/Seminararbeit ist der manuelle
  Ein-Befehl-Refresh angemessen — man zieht bewusst kurz vor Demo/Auswertung frisch
  und sieht das Delta im Log. Ein Scheduler (launchd/cron, z.B. wöchentlich) wäre
  ein kleiner Zusatz, brächte aber operativen Aufwand (Token-Lifetime, Logrotation,
  Fehler-Benachrichtigung) ohne Story-Gewinn. **Offene Entscheidung (Schritt 2c):**
  manuell belassen + im Vortrag als bewusste Wahl benennen, oder einen Wochen-Job
  einrichten. Empfehlung: manuell belassen.
- **Walsh (`import_from_kaggle`) / nba_api:** Walsh ist eine statische historische
  Quelle (endet 2022-23) → einmaliger Batch-Import, kein Refresh nötig. nba_api ist
  soft-banned → derzeit kein Live-Update.
- **Bekannte Lücke — Refresh ist nicht inhalts-versioniert (Drift-Forensik 06-02):**
  `_snapshot` speichert nur Metadaten (mtime/size/latest-date), nicht den CSV-Inhalt;
  der Upsert `{"$set": doc}` überschreibt `ingested_at` bei jedem Lauf. Folge: eine
  stille Upstream-Korrektur eines Scores ist nach dem Fakt **nicht rekonstruierbar**
  (empirisch am 06-02 belegt, s. `phase_findings.md`). **Verbesserungsvorschlag
  (Future Work, optional vor Vortrag):** Quell-Inhalt pro Refresh hashen
  (Pro-Spiel-Score-Hash) oder versioniertes CSV-Diff ins Log schreiben.

---

_Pflege: nach jeder abgeschlossenen Phase, jedem durchgeführten offenen Schritt oder
neuer Erkenntnis aktualisieren — insbesondere „Letztes Update", „Aktuelle Phase" und
„Nächster Schritt" in Sektion 1._
