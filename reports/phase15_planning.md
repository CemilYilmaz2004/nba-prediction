# Phase 1.5 Planung — Box-Score-Features aus Kaggle

_Analyse-Quelle:_ `data/kaggle_raw/nba.sqlite` (2.2 GB) + `reports/kaggle_inspection.md`
_Status:_ Analyse abgeschlossen, **keine Implementierung** — wartet auf Go.
_Trainings-Universum:_ Regular Season, 2004-05 … 2022-23, **21.579 Spiele** (identisch zu Phase 1).

---

## 1. NULL-Analyse 2004–2023

### Box-Score-Felder in `game` (home; away spiegelt)

NULL-Quote pro Saison für `fga, fg3a, oreb, dreb, reb, ast, stl, blk, tov, pf`:

| Saison | games | fga | fg3a | oreb | dreb | reb | ast | stl | blk | tov | pf |
|--------|------:|----:|-----:|-----:|-----:|----:|----:|----:|----:|----:|---:|
| 2004-05 … 2022-23 (alle) | 21.579 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

**Kernbefund: ab Saison 2004-05 sind alle Standard-Box-Score-Felder zu 100 % vollständig — 0 NULLs.**
Die in `kaggle_inspection.md` dokumentierten globalen NULL-Quoten (15–29 %) stammen **ausschliesslich aus historischen Saisons vor 2004** und betreffen unser Trainings-Universum nicht.

Stichprobe-Saisons (2005-06, 2010-11, 2014-15, 2018-19, 2021-22): alle Felder 0.0 % NULL.
`fgm, ftm, pts, plus_minus` ohnehin durchgehend gefüllt.

### ⚠ Datenlücke: Saison 2012-13 fehlt komplett

In der Quelle existiert **kein** `season_id = 22012` (Regular Season 2012-13). Vorhanden für 2012 nur Pre-Season, All-Star, Playoffs.

| season_id | type | n |
|-----------|------|--:|
| 22011 | Regular Season | 990 (Lockout, korrekt) |
| **22012** | **Regular Season** | **0 — fehlt** |
| 22013 | Regular Season | 1.230 |

→ Das ist **kein neues Problem von Phase 1.5** — es betrifft bereits den Phase-1-Datensatz (deshalb 21.579 statt ~22.800 Spiele). Wird hier nur dokumentiert, ist kein Blocker.

---

## 2. Andere Tabellen

### `other_stats` — 28.271 Zeilen

**Deckt 18.229 / 21.579 Ziel-Spiele ab (84.5 %).** Enthält **echte Zusatzfelder, die `game` NICHT hat:**

| Spalte | Bedeutung | NULL% (Ziel) |
|--------|-----------|-------------:|
| pts_paint_home/away | Punkte in der Zone | 0.0 |
| pts_2nd_chance_home/away | Punkte nach Off-Rebound | 0.0 |
| pts_fb_home/away | Fastbreak-Punkte | 0.0 |
| largest_lead_home/away | grösste Führung | 0.0 |
| lead_changes / times_tied | Spielverlauf-Dynamik | 0.0 |
| total_turnovers_home/away | Ballverluste (Team gesamt) | 0.0 |
| pts_off_to_home/away | Punkte nach gegn. Ballverlust | 0.2 |
| team_rebounds_home/away | Team-Rebounds (ohne Spieler) | 5.1 |

Sample (game_id `0020400001`, HOU vs DET): pts_paint 30/28, pts_fb 2/7, largest_lead 6/11, lead_changes 12, times_tied 8.
**Verdikt:** kein Duplikat zu `game`, aber **15.5 % Coverage-Lücke** → würde Imputation/NaN-Handling auf jeder abgeleiteten Feature erzwingen.

### `line_score` — 58.053 Zeilen

**Deckt 19.544 / 21.579 Ziel-Spiele ab (90.6 %).** Quarter-by-Quarter-Punkte, wo vorhanden **0 % NULL**.

| game_id | Q1 h/a | Q2 h/a | Q3 h/a | Q4 h/a | Endstand |
|---------|--------|--------|--------|--------|----------|
| 0020400002 | 30/23 | 24/17 | 25/26 | 28/32 | 107-98 |
| 0020400003 | 24/14 | 26/17 | 22/26 | 17/21 | 89-78 |
| 0020400001 | 19/18 | 18/20 | 22/21 | 28/20 | 87-79 |

OT-Spalten bis `pts_ot10` vorhanden. **Verdikt:** sauber, ermöglicht Q1/Q4-Differenz-Features ("Slow Starter" / "Clutch"). Coverage 90.6 % (9.4 % Lücke).

### `inactive_players` — 110.191 Zeilen

**Deckt 18.446 / 21.579 Ziel-Spiele ab (85.5 %), Ø 5.6 Ausfälle/Spiel.** Spalten: nur `player_id, first_name, last_name, jersey_num, team_*`.

**Verdikt:** enthält **keinerlei Importance-Signal** (keine Minuten, kein BPM/VORP, kein Marktwert). Ein sinnvolles "Star Player Out"-Feature bräuchte ein separates Spieler-Wert-Modell — hoher Aufwand, hohes Risiko eines schwachen, willkürlichen Features. **Methodisch nicht tragfähig im Seminar-Scope.**

---

## 3. Empfehlung

### Zentrale methodische Randbedingung: Leakage

Jedes Box-Score-Feld beschreibt das **Ergebnis des Spiels selbst** (der Endstand steckt darin). Es darf **niemals als Feature des laufenden Spiels** verwendet werden — das wäre Target-Leakage. Phase 1 löst das bereits korrekt über **rollierende, gelagte Aggregate vergangener Spiele**. Phase 1.5 muss exakt diesem Muster folgen: Box-Score-Reichtum → rollierende Effizienz-Kennzahlen über die letzten N Spiele.

### Felder ins erweiterte Mongo-Schema (nur aus `game`)

Pro Team (home/away) die 14 Count-Felder — **100 % vollständig, kein Coverage-Risiko:**
`fgm, fga, fg3m, fg3a, ftm, fta, oreb, dreb, reb, ast, stl, blk, tov, pf`

Ablage als Sub-Dokument `team_box: {home: {...}, away: {...}}` (analog zur bestehenden `box_score`-Konvention für nba_api; idempotenter `$set`-Upsert auf `_id`).
`plus_minus` wird **nicht** übernommen (== Score-Differenz → Leakage + redundant).

### Zusätzlich importierte Tabellen

**Keine.** `other_stats`, `line_score`, `inactive_players` werden in Phase 1.5 **nicht** importiert (Begründung in Sektion 4). Das hält die Pipeline auf einer 100-%-Quelle und vermeidet Imputations-Artefakte.

### Phase-1.5-Feature-Set: Dean Oliver's Four Factors (rollierend, gelagt)

Statt 28 hochkorrelierter Roh-Counts → die literatur-etablierten **Four Factors** als rollierende Raten (letzte 10 Spiele, nur Vergangenheit). Pro Spiel exakt berechenbar, da home & away in derselben Zeile liegen:

| # | Feature | Formel | je Team |
|---|---------|--------|---------|
| 1 | eFG% (Wurfeffizienz) | (FGM + 0.5·FG3M) / FGA | home, away |
| 2 | TOV-Rate (Ballsicherheit) | TOV / (FGA + 0.44·FTA + TOV) | home, away |
| 3 | OREB% (Off-Rebound-Quote) | OREB / (OREB + Gegner-DREB) | home, away |
| 4 | FT-Rate (Linientreffer) | FTA / FGA | home, away |

= **8 neue Offensiv-Features.** Optional defensiv: rollierende **gegnerische eFG%** (der prädiktivste Defensiv-Faktor) je Team = **+2 Features.**

**Feature-Budget:** 18 (Phase 1) + 8–10 = **26–28 Features** bei 21.579 Samples → komfortabel unter der 30–40-Richtschnur, gutes Sample/Feature-Verhältnis.

---

## 4. Verworfen mit Begründung

| Verworfen | Begründung |
|-----------|------------|
| **`inactive_players`** (Star-Out-Feature) | Kein Importance-Signal in der Tabelle; bräuchte separates Spieler-Wert-Modell → out of scope, Risiko eines willkürlichen Features. **Klar dagegen entschieden.** |
| **`other_stats`** (pts_paint, pts_fb, …) | Inhaltlich reizvoll, aber nur 84.5 % Coverage → 15.5 % Imputation auf jeder Feature. Style-Narrativ ist Nice-to-have, kein Kern. **Auf Phase 2 vertagt, falls Style-Story gewünscht.** |
| **`line_score`** (Q1/Q4-Clutch) | Sauber & 90.6 % Coverage; **stärkster Kandidat fürs nächste Inkrement.** Bewusst draussen, um Phase 1.5 auf eine 100-%-Quelle (`game`) und eine klare wissenschaftliche Story (Four Factors) zu fokussieren. Ein einzelnes "Q4-Net-Rating"-Feature wäre der erste Add danach. |
| **Roh-Counts als Features** (fgm, reb, …) | 28 stark korrelierte Counts → Kollinearität + Overfitting-Gefahr. Stattdessen zu 4 entkorrelierten Raten kondensiert. |
| **`plus_minus`** | Identisch zur Score-Differenz → Leakage + redundant. |
| **Defensive Four Factors über eFG% hinaus** | Kollinear zu den Offensiv-Pendants; nur defensive eFG% behalten. |

### Methodische Risiken (benannt)

1. **Leakage** — Box-Score nur rollierend/gelagt, nie als Current-Game-Feature. Validierung: Feature-Berechnung darf das aktuelle Spiel nicht einschliessen (shift vor rolling).
2. **Kollinearität / Feature-Explosion** — durch Four-Factors-Kondensation entschärft.
3. **Coverage-Löcher** in den verworfenen Tabellen — durch Beschränkung auf `game` (100 %) vermieden.
4. **2012-13-Lücke** — vorbestehend, dokumentiert, kein Blocker.
5. **Chronologischer Split** — der bestehende Train/Val/Test-Split (≤2020 / 2021 / 2022) muss unverändert übernommen werden, sonst sind Phase-1- und Phase-1.5-Zahlen nicht vergleichbar.

---

## 5. Geschätzter Aufwand

| Schritt | Inhalt | Aufwand |
|---------|--------|---------|
| 1 | `import_from_kaggle.py` um 14 Box-Score-Felder/Team erweitern (`team_box`-Sub-Doc), `COLUMN_MAP` + `_row_to_document` | ~2–3 h |
| 2 | Re-Import / idempotenter `$set`-Upsert der bestehenden Kaggle-Docs | ~0.5 h (Laufzeit) |
| 3 | `src/features/box_score_based.py` — rollierende Four Factors, gelagt; Shape-Validierung | ~3–4 h |
| 4 | Preprocess-Orchestrator (analog `preprocess_score_based.py`) → erweitertes Parquet | ~1–2 h |
| 5 | Training via bestehende `train_score_based.py`-Logik + `inspect_phase1_predictions.py` zum Vergleich | ~1–2 h |

**Summe: ≈ 2.5–3 Sessions / 8–11 h.** Größter Posten ist das Feature-Modul (korrekte Lag-/Rolling-Logik + Validierung gegen Leakage).

---

_Nächster Schritt: Go von Cemil zu diesem Feature-Set, dann Implementierung in der obigen Reihenfolge._
