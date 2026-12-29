# Moore Dataset Refresh Log

One row per `scripts/refresh_moore.py` run. Source: Kaggle `eoinamoore/historical-nba-data-and-player-box-scores`.

| run_at_utc | dry | skip_dl | csv_changed | size_mb | mtime_utc | latest_gameDate | built | inserted | updated | failed |
|------------|-----|---------|-------------|---------|-----------|-----------------|-------|----------|---------|--------|
| 2026-06-01T07:23:12+00:00 | yes | yes | no | 34.35 | 2026-05-25T08:42:08+00:00 | 2026-05-24 | 100 | 0 | 0 | 0 |
| 2026-06-01T07:27:47+00:00 | no | no | yes | 34.35 | 2026-06-01T07:27:24+00:00 | 2026-05-30 | 3931 | 4 | 3927 | 0 |
| 2026-06-04T06:42:05+00:00 | no | no | yes | 34.35 | 2026-06-04T06:41:42+00:00 | 2026-05-30 | 3931 | 0 | 3931 | 0 |
| 2026-06-04T17:47:29+00:00 | no | no | yes | 34.35 | 2026-06-04T17:47:06+00:00 | 2026-06-03 | 3932 | 1 | 3931 | 0 |
| 2026-06-06T14:32:09+00:00 | no | no | yes | 34.35 | 2026-06-06T14:31:45+00:00 | 2026-06-05 | 3933 | 1 | 3932 | 0 |
| 2026-06-10T11:19:14+00:00 | no | no | yes | 34.35 | 2026-06-10T11:18:50+00:00 | 2026-06-08 | 3934 | 1 | 3933 | 0 |
| 2026-06-11T09:57:36+00:00 | no | no | yes | 34.35 | 2026-06-11T09:57:13+00:00 | 2026-06-10 | 3935 | 1 | 3934 | 0 |
| 2026-06-14T15:31:23+00:00 | no | no | yes | 34.35 | 2026-06-14T15:31:00+00:00 | 2026-06-13 | 3936 | 1 | 3935 | 0 |

## Notizen

### 2026-06-04 — Refresh nach Finals Spiel 1
- **Datenstand-Aktualität:** neuester `gameDate` jetzt **2026-06-03** (vorher 05-30) →
  Finals Spiel 1 (`0042500401`, NYK 105 – SAS 95, @SAS) ist in Mongo. `inserted=1`
  (das eine neue Finals-Spiel), `updated=3931` = `ingested_at`-Timestamp-Churn (jeder
  Upsert schreibt den Stempel neu), keine 3931 Inhaltsänderungen — vgl. Drift-Forensik
  `phase_findings.md` 06-02. 2 Spiele am CSV-Rand ungepaart verworfen (`0022500652`,
  `0022500651`, nur eine Team-Zeile) — bekannter Long-Format-Rand-Effekt, kein Fehler.
- **Cross-Source-Spot-Check (Routine):** Ein In-Mongo-Vergleich Walsh↔Moore ist
  **strukturell nicht möglich** — die Quellen sind temporal komplementär (Walsh ≤2022-23,
  Moore-Import 2023-24+, kollisionsfrei by design) → **0 überlappende game_ids** in der
  `games`-Collection (verifiziert: Walsh 65 642 / Moore 3 932 / Überlappung 0). Der
  Konsistenz-Beweis läuft daher auf den **Roh-Quellen** via
  `python -m scripts.check_moore_walsh_consistency --n 5` (Walsh aus Mongo, Moore aus der
  heute frisch gezogenen Roh-CSV): **5 Spiele (2020-23), 165 Felder verglichen,
  0 Abweichungen, 0 Score-Mismatches → PASS.** Bestätigt: die neue Moore-CSV stimmt auf
  den überlappenden Saisons weiter bit-genau mit Walsh überein.

### 2026-06-06 — Refresh nach Finals Spiel 2
- **Datenstand-Aktualität:** neuester `gameDate` jetzt **2026-06-05** (vorher 06-03) →
  Finals Spiel 2 (`0042500402`, SAS 104 – NYK 105, @SAS) ist in Mongo. `inserted=1`
  (das eine neue Finals-Spiel), `updated=3932` = `ingested_at`-Timestamp-Churn (jeder
  Upsert schreibt den Stempel neu), keine 3932 Inhaltsänderungen — vgl. Drift-Forensik
  `phase_findings.md` 06-02. Dieselben 2 Spiele am CSV-Rand ungepaart verworfen
  (`0022500652`, `0022500651`, nur eine Team-Zeile) — bekannter Long-Format-Rand-Effekt,
  kein Fehler. Collection jetzt **70.296 Docs** (Moore 3933 / Walsh 65 642 / nba_api 721).
- **Cross-Source-Spot-Check (Routine):** `python -m scripts.check_moore_walsh_consistency
  --n 5` (Walsh aus Mongo, Moore aus der heute frisch gezogenen Roh-CSV): **5 Spiele
  (2020-23), 165 Felder verglichen, 0 Abweichungen, 0 Score-Mismatches → PASS.**
  Bestätigt: die neue Moore-CSV stimmt auf den überlappenden Saisons weiter bit-genau
  mit Walsh überein.
- **Serien-Stand:** NYK führt nach G2 **2:0** — beide Siege auswärts @SAS (G2 mit nur
  1 Punkt, SAS 104 – NYK 105). Ergebnis gegen den eingefrorenen 06-02-Pick gewertet in
  `live_predictions_2026.md` → **✗ Fehler** (dritter Auswärtssieg in Folge, den der
  Home-Court-Prior verfehlt). Series-Predictor-Lauf weiterhin erst nach Serienende (ADR).

### 2026-06-10 — Refresh nach Finals Spiel 3
- **Datenstand-Aktualität:** neuester `gameDate` jetzt **2026-06-08** (vorher 06-05) →
  Finals Spiel 3 (`0042500403`, NYK 111 – SAS 115, @NYK) ist in Mongo. `inserted=1`
  (das eine neue Finals-Spiel), `updated=3933` = `ingested_at`-Timestamp-Churn (jeder
  Upsert schreibt den Stempel neu), keine 3933 Inhaltsänderungen — vgl. Drift-Forensik
  `phase_findings.md` 06-02. Dieselben 2 Spiele am CSV-Rand ungepaart verworfen
  (`0022500652`, `0022500651`, nur eine Team-Zeile) — bekannter Long-Format-Rand-Effekt,
  kein Fehler. Collection jetzt **70.297 Docs** (Moore 3934 / Walsh 65 642 / nba_api 721).
- **Cross-Source-Spot-Check (Routine):** `python -m scripts.check_moore_walsh_consistency
  --n 5` (Walsh aus Mongo, Moore aus der heute frisch gezogenen Roh-CSV): **5 Spiele
  (2020-23), 165 Felder verglichen, 0 Abweichungen, 0 Score-Mismatches → PASS.**
  Bestätigt: die neue Moore-CSV stimmt auf den überlappenden Saisons weiter bit-genau
  mit Walsh überein.
- **Serien-Stand:** SAS verkürzt mit dem **ersten Heim-Resultat-Bruch der Serie** auf
  **1:2** — SAS gewinnt G3 **auswärts @NYK** (115–111). Ergebnis gegen den eingefrorenen
  06-02-Pick gewertet in `live_predictions_2026.md` → **✗ Fehler** (vierter Auswärtssieg
  des Gewinners in Folge, den der Home-Court-Prior verfehlt — diesmal kippt er die andere
  Richtung: Pick war NYK-heim). Series-Predictor-Lauf weiterhin erst nach Serienende (ADR).

### 2026-06-11 — Refresh nach Finals Spiel 4
- **Datenstand-Aktualität:** neuester `gameDate` jetzt **2026-06-10** (vorher 06-08) →
  Finals Spiel 4 (`0042500404`, NYK 107 – SAS 106, @NYK) ist in Mongo. `inserted=1`
  (das eine neue Finals-Spiel), `updated=3934` = `ingested_at`-Timestamp-Churn (jeder
  Upsert schreibt den Stempel neu), keine 3934 Inhaltsänderungen — vgl. Drift-Forensik
  `phase_findings.md` 06-02. Dieselben 2 Spiele am CSV-Rand ungepaart verworfen
  (`0022500652`, `0022500651`, nur eine Team-Zeile) — bekannter Long-Format-Rand-Effekt,
  kein Fehler. Collection jetzt **70.298 Docs** (Moore 3935 / Walsh 65 642 / nba_api 721).
- **Cross-Source-Spot-Check (Routine):** `python -m scripts.check_moore_walsh_consistency
  --n 5` (Walsh aus Mongo, Moore aus der heute frisch gezogenen Roh-CSV): **5 Spiele
  (2020-23), 165 Felder verglichen, 0 Abweichungen, 0 Score-Mismatches → PASS.**
  Bestätigt: die neue Moore-CSV stimmt auf den überlappenden Saisons weiter bit-genau
  mit Walsh überein.
- **Serien-Stand:** NYK führt nach G4 **3:1** und steht einen Sieg vor dem Titel —
  NYK gewinnt G4 **zu Hause @NYK** (107–106, nur 1 Punkt), der **erste Heimsieg der
  Serie** nach vier Auswärtssiegen in Folge. Ergebnis gegen den eingefrorenen
  06-02-Pick gewertet in `live_predictions_2026.md` → **✓ Treffer** (erster formaler
  Finals-Treffer; der Home-Court-Prior liegt erstmals richtig, Bilanz 1/4).
  Series-Predictor-Lauf weiterhin erst nach Serienende (ADR).

### 2026-06-14 — Refresh nach Finals Spiel 5 (Serienende)
- **Datenstand-Aktualität:** neuester `gameDate` jetzt **2026-06-13** (vorher 06-10) →
  Finals Spiel 5 (`0042500405`, NYK 94 – SAS 90, @SAS) ist in Mongo. `inserted=1`
  (das eine neue Finals-Spiel), `updated=3935` = `ingested_at`-Timestamp-Churn (jeder
  Upsert schreibt den Stempel neu), keine 3935 Inhaltsänderungen — vgl. Drift-Forensik
  `phase_findings.md` 06-02. Dieselben 2 Spiele am CSV-Rand ungepaart verworfen
  (`0022500652`, `0022500651`, nur eine Team-Zeile) — bekannter Long-Format-Rand-Effekt,
  kein Fehler. Collection jetzt **70.299 Docs** (Moore 3936 / Walsh 65 642 / nba_api 721).
- **Cross-Source-Spot-Check (Routine):** `python -m scripts.check_moore_walsh_consistency
  --n 5` (Walsh aus Mongo, Moore aus der heute frisch gezogenen Roh-CSV): **5 Spiele
  (2020-23), 165 Felder verglichen, 0 Abweichungen, 0 Score-Mismatches → PASS.**
  Bestätigt: die neue Moore-CSV stimmt auf den überlappenden Saisons weiter bit-genau
  mit Walsh überein.
- **Serien-Stand: SERIE BEENDET — NYK gewinnt die Finals 4:1 und ist Champion.**
  NYK gewinnt G5 **auswärts @SAS** (94–90) und macht den Titel im fünften Spiel klar.
  Ergebnis gegen den eingefrorenen 06-02-Pick gewertet in `live_predictions_2026.md`
  → **✗ Fehler** (Pick SAS heim, NYK gewinnt auswärts; fünfter Auswärtssieg in sechs
  Finals-/WCF-Schlussspielen). **Formale Finals-Pick-Bilanz: 1/5.** Der naive
  Heimrecht-Pick (SAS 4:3) **und** der Serien-Predictor (P(SAS-Titel) = 63.6 %) lagen
  beide auf SAS — die Serie ging an NYK: der Home-Court-Prior-Blindfleck schlägt diesmal
  auch auf Serienebene durch (4 von 5 Spielen Auswärtssiege).
- **Series-Predictor EN-BLOC (jetzt entsperrt):** Mit Serienende ist die ADR-Sperre
  aufgehoben — der retrospektive Conditional-Update-Lauf + Win-Probability-Verlaufs-Plots
  aus den **eingefrorenen** 06-02-Pro-Spiel-Probs (Schritt 2e) sind jetzt fällig.
  Steht als nächster Arbeitsschritt aus (nicht Teil dieses Refreshs).
