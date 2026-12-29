# Kaggle Moore-Datensatz — Sichtung (Schritt 1.2)

**Datensatz:** `eoinamoore/historical-nba-data-and-player-box-scores`
**Lokal:** `data/kaggle_raw/moore/` (gitignored)
**Gesichtet:** 2026-05-26
**Zweck:** dritte Quelle für die `games`-Collection — schließt die Lücke ab
Saison 2023-24, die Walsh (endet 2022-23) nicht abdeckt. Macht 2025-26 für den
Live-/Replay-Inferenzpfad verfügbar, nachdem nba_api soft-banned ist.

---

## a) Strukturübersicht

| Datei | Größe | Zeilen | Granularität | Für uns relevant |
|---|---|---|---|---|
| `Games.csv` | 11 MB | 73.270 | 1 Zeile / Spiel (wide) | Quer-Check (keine Box-Stats) |
| `TeamStatistics.csv` | 36 MB | 146.542 | **1 Zeile / Team / Spiel (long)** | **PRIMÄRQUELLE Import** |
| `TeamStatisticsExtended.csv` | 38 MB | — | wie oben + 45 Advanced-Stats | optional (Phase 2+) |
| `PlayerStatistics.csv` | 390 MB | — | 1 Zeile / Spieler / Spiel | nicht importiert (Volumen) |
| `PlayerStatisticsExtended.csv` | 453 MB | — | Spieler + Advanced | nicht importiert |
| `PlayByPlay.parquet` | 933 MB | — | Event-Log | nicht importiert (Skalierungs-Säule nutzt Walsh-SQLite) |
| `Players.csv` | 0.5 MB | — | Spieler-Stammdaten | nicht importiert |
| `TeamHistories.csv` | 7 KB | 146 | teamId → Abbrev (pro Epoche) | **Mapping-Tabelle** |
| `LeagueSchedule24_25.csv` | 0.1 MB | — | Zukunfts-Spielplan | nicht importiert |
| `LeagueSchedule25_26.csv` | 0.2 MB | — | Zukunfts-Spielplan | nicht importiert |

**Import-Strategie:** `TeamStatistics.csv` ist die einzige Datei, die Spiel-Meta
**und** alle 14 Box-Stats trägt — und das im Long-Format mit `home`-Flag, also
mit zwei Zeilen pro Spiel, die sich sauber zu einem Heim/Auswärts-Dokument
pivotieren lassen. `Games.csv` hat keine Box-Stats und wird nicht als Quelle
gebraucht (dient höchstens dem Quer-Check).

---

## b) Zeitliche Abdeckung

- **Gesamt:** 1946-11-26 … **2026-05-24** (laufende 2025-26-Playoffs!).
- **Aktualität:** letztes Spiel 2026-05-24 — exakt das, was uns nach dem
  nba_api-Soft-Ban fehlt.
- **Saison wird aus dem Datum abgeleitet** (Monat ≥ August → Saisonbeginn dieses
  Jahres). Die gameId-basierte Ableitung ist bei Altdaten mehrdeutig
  (yy „46" = 1946 **oder** 2046) — fürs Import-Fenster (≥ 2023-24) irrelevant,
  aber die Datumsableitung ist generell eindeutig und wird verwendet.

**Spiele pro Saison im Import-Fenster** (gameId-typecode, s. Abschnitt c):

| Saison | Regular Season (tc 2) | Playoffs (tc 4) | Summe Import |
|---|---|---|---|
| 2023-24 | 1230 | 82 | 1312 |
| 2024-25 | 1225 | 84 | 1309 |
| 2025-26 | 1230 | 76 (laufend) | 1306 |
| **Σ** | **3685** | **242** | **3927** |

> 2023-24 Regular Season = 1230 (volle Saison) **nur**, wenn die 66
> „NBA Emirates Cup"-Gruppenspiele mitgezählt werden — Moore labelt sie separat
> im `gameType`-Text, aber ihre gameId ist typecode 2 (= Regular Season, zählen
> in der Tabelle). Würde man nach dem Text-Label `gameType=="Regular Season"`
> filtern, fehlten 66 Spiele. Deshalb filtern wir über die **gameId-typecode**,
> nicht über das Text-Label (s. c).

---

## c) Schema `TeamStatistics.csv`

**59 Spalten**, Long-Format (eine Zeile je Team je Spiel, exakt 2 Zeilen/Spiel —
verifiziert: 3927 Heim- + 3927 Auswärts-Zeilen im Import-Fenster, perfekt gepaart).

**Schlüssel- und Score-Felder:**

| Spalte | Typ | Bemerkung |
|---|---|---|
| `gameId` | int → str | **8-stellig** (führende „00" fehlen, da als int gespeichert) |
| `gameDate` / `gameDateTimeEst` | datetime | `gameDate` = ISO-Datum |
| `teamId` | int | numerische NBA-ID (z. B. 1610612743 = DEN) — **keine Abbrev-Spalte** |
| `opponentTeamId` | int | Gegner-ID |
| `home` | 0/1 | Heim-Flag → für Pivot Heim/Auswärts |
| `win` | 0/1 | |
| `teamScore` / `opponentScore` | int | Endstand aus Team-Perspektive |
| `gameType` | str | Text-Label (s. u.) — **nicht** maßgeblich, gameId ist es |

**gameId-Format:** 8-stellig, z. B. `42500314`. Das ist der NBA-Standard-gameId
**ohne führende „00"** (int-Speicherung frisst die Nullen — identisches Problem
wie bei Walsh). `zfill(10)` → `0042500314`. Dekodierung der 10-stelligen Form:

```
00 4 25 00314
│  │ │  └ laufende Spielnummer
│  │ └ Saison-Startjahr yy (25 = 2025-26)
│  └ typecode: 1=Preseason 2=RegSeason 3=All-Star 4=Playoffs 5=Play-In 6=Cup-Finale
└ Präfix
```

**typecode × gameType (Import-Fenster ≥ 2023-24):**

| typecode | bedeutet | gameType-Labels darin | importiert? |
|---|---|---|---|
| 2 | Regular Season | „Regular Season" **+ „NBA Emirates Cup" (Gruppe)** | ✅ |
| 4 | Playoffs | „Playoffs" | ✅ |
| 1 | Preseason | „Preseason" (204) | ❌ Exhibition |
| 3 | All-Star | „All-Star Game" (7), teamId 9xxx | ❌ keine echten Teams |
| 5 | Play-In | „Play-in Tournament" (18) | ❌ war nicht im Trainings-Universum |
| 6 | Cup-Finale | „NBA Cup"/„Emirates Cup"-Finale (3) | ❌ zählt offiziell nicht als RS |

→ **Import-Filter = gameId-typecode ∈ {2, 4}.** Das ist exakt „Regular Season +
Playoffs", liefert vollständige Saisons und ist deckungsgleich mit dem
`^002`/`^004`-Filter des bestehenden Inferenzpfads.

**14 Box-Stats — 100 % vollständig** für 2023-24+ (0 NULLs, alle geprüft):

| Moore-Spalte | → `team_box`-Key (Walsh-kompatibel) |
|---|---|
| `fieldGoalsMade` / `fieldGoalsAttempted` | `fgm` / `fga` |
| `threePointersMade` / `threePointersAttempted` | `fg3m` / `fg3a` |
| `freeThrowsMade` / `freeThrowsAttempted` | `ftm` / `fta` |
| `reboundsOffensive` / `reboundsDefensive` / `reboundsTotal` | `oreb` / `dreb` / `reb` |
| `assists` / `steals` / `blocks` / `turnovers` / `foulsPersonal` | `ast` / `stl` / `blk` / `tov` / `pf` |

Identische Key-Namen wie der Walsh-Import → `src/features/box_score_based.py`
funktioniert unverändert auf Moore-Dokumenten.

**Team-Kodierung — Mapping `teamId` → Abbreviation (`TeamHistories.csv`):**

- `teamId` ist **nicht eindeutig**: eine ID hat mehrere Zeilen je Epoche
  (z. B. 1610612737 = TRI/MIL/STL/**ATL**). Für das Import-Fenster wird die
  **aktive NBA-Zeile** genommen (`league=="NBA"`, `seasonActiveTill>=2100`).
- `teamAbbrev` hat **Trailing-Whitespace** → `.strip()`.
- **Eine Abweichung vom NBA-/Walsh-Standard:** San Antonio = **`SAN`** (Moore)
  vs. **`SAS`** (Walsh/nba_api). → Override `SAN → SAS` beim Mapping, sonst
  alle 30 Teams identisch. (Geprüft per Set-Vergleich Moore↔Walsh 2020-23: der
  einzige NBA-Team-Unterschied.)

---

## d) Mapping-Vorschlag Moore → Mongo-Schema

Pivot der zwei `TeamStatistics`-Zeilen eines Spiels (per `home`-Flag) in **ein**
Unified-Dokument — identisches Schema wie Walsh/nba_api:

| Mongo-Feld | Quelle (Moore) |
|---|---|
| `_id` | `"kaggle_moore__" + game_id` (Composite, kollisionsfrei mit Walsh) |
| `game_id` | `gameId.zfill(10)` |
| `date` | `gameDate` → `YYYY-MM-DD` |
| `season` | aus `date` abgeleitet (`YYYY-YY`) |
| `home_team` | Abbrev(`teamId` der Zeile mit `home==1`), Override SAN→SAS |
| `away_team` | Abbrev(`teamId` der Zeile mit `home==0`) |
| `home_score` | `teamScore` der Heim-Zeile |
| `away_score` | `teamScore` der Auswärts-Zeile |
| `source` | `"kaggle_moore"` (neue Konstante in `schema.py`) |
| `team_box.home` | 14 Box-Stats der Heim-Zeile |
| `team_box.away` | 14 Box-Stats der Auswärts-Zeile |

Neuer Import: `src/data/import_from_moore.py`, analog `import_from_kaggle.py`
(idempotenter Bulk-Upsert auf `_id`, Index-Sicherung, partielle Fehler-Toleranz).
Erfordert `SOURCE_MOORE = "kaggle_moore"` + Aufnahme in `VALID_SOURCES`
(`schema.py`) — additiv, kein Eingriff in den Inferenzpfad.

---

## e) Konflikt-Analyse (game_id-Überlappung mit Walsh)

- **Walsh deckt 1946-47 … 2022-23 ab, hat 0 Spiele ≥ 2023-24.** Das
  Moore-Import-Fenster (≥ 2023-24) ist damit **zeitlich komplementär und
  kollisionsfrei** — kein einziges Spiel doppelt.
- **gameId-Normalisierung ist quellenübergreifend konsistent:** in den
  Überlappungssaisons 2020-21…2022-23 teilen Walsh und Moore **2311 identische
  normalisierte gameIds** — `zfill(10)` erzeugt also dieselben IDs für dasselbe
  Spiel. Das ist die Voraussetzung für den Konsistenz-Check (Schritt 1.3).
- **Doppelte Spiele generell:** Das Composite-`_id`-Design (`{source}__{game_id}`)
  erlaubt dasselbe Spiel bewusst mehrfach (je Quelle) — für Cross-Source-
  Validierung. Im Import-Fenster tritt der Fall aber gar nicht auf, weil Walsh
  dort leer ist. Bestehende Walsh-/nba_api-Dokumente werden durch den
  Moore-Import nie berührt (anderer `_id`-Präfix, reiner Upsert auf
  `kaggle_moore__…`).

---

## Fazit / Go für Import

Schema kompatibel, Box-Stats vollständig, Mapping geklärt (ein Override),
kollisionsfrei. **Voraussetzung: Konsistenz-Check (1.3) muss bestehen**, bevor
importiert wird. Zielmenge Import: **3927 Spiele** (2023-24 bis 2025-26,
typecode 2|4).
