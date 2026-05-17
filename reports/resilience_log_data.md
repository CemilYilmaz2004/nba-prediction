# Resilience Log — Empirical Data

Maschinell extrahierte Kennzahlen aus `api_call_log` (MongoDB) und den
`fetch_*.log` Files. Stand: 2026-05-17.

## 1. `api_call_log` Collection — Aggregate

| Kennzahl | Wert |
|---|---|
| Total Trace-Dokumente | 24 |
| Zeitspanne (UTC) | 2026-05-17 08:32:15 — 08:47:11 |
| Status: `retry` | 20 |
| Status: `failure` (Tenacity gibt auf) | 4 |
| Status: `success` | 0 |
| Distinct Error-Types | 1 (`ReadTimeout`) |
| Distinct Endpoints | `fetch_team_game_log` (20), `TeamGameLog` (4) |

**Hinweis:** Die `api_call_log`-Collection wurde erst im Mai eingeführt und
deckt damit nur den Soft-Ban-Vorfall vom 17.05. ab. Frühere Calls
(April-25-Sessions, die die initialen 721 Spiele lieferten) wurden noch
ohne Trace-Schreibung ausgeführt — Stats dazu nur aus den Logfiles.

### Retry-Count-Verteilung (Tenacity-Versuchsnummer)
| `retry_count` | n |
|---|---|
| 1 | 5 |
| 2 | 5 |
| 3 | 5 |
| 4 | 5 |

Verteilung perfekt gleichverteilt → jeder Call läuft die maximalen 4 Retries
durch und scheitert dann. Klassisches Soft-Ban-Muster.

### Backoff-Statistik (`next_sleep_s`)
| Kennzahl | Wert |
|---|---|
| n | 20 |
| Mittel | 10.87 s |
| Min | 10.00 s |
| Max | 15.54 s |

Exponentielles Backoff mit Jitter — Min 10s ist die konfigurierte Untergrenze,
Max 15.54s konsistent mit Versuch #4 + Jitter.

---

## 2. `fetch_*.log` — Pro Session

| Logfile | Start (lokal) | Dauer | Levels (INFO/WARN/ERROR) | ReadTimeouts | Game-ID Fetch Failures | Erfolg |
|---|---|---|---|---|---|---|
| `fetch_20260425_1622.log` | 2026-04-25 16:22:47 | 9.3 min | 18 / 7 / 1 | 7 | 0 | Teilweise (2 Saisons begonnen) |
| `fetch_20260425_1633.log` | 2026-04-25 16:33:09 | 18.5 min | 32 / 13 / 3 | 13 | 0 | **Erfolgreich** (4 Saisons inkl. 2024-25, 721 Spiele ingestet) |
| `fetch_dryrun_2023-24.log` | 2026-04-25 16:56:52 | 3.8 min | 1 / 5 / 1 | 5 | 1 | Dry-Run |
| `fetch_20260517_1031.log` | 2026-05-17 10:31:44 | 15.5 min | 10 / 20 / 4 | 20 | 4 | **Soft-Ban: 0 neue Spiele** |

---

## 3. Timeline — Wichtige Ereignisse

| Datum / Zeit (UTC) | Ereignis |
|---|---|
| 2026-04-25 16:22 | Erste produktive Fetch-Session, erste ReadTimeouts in `fetch_game_ids` (7×) — werden alle durch Retries gerettet |
| 2026-04-25 16:33 | Zweite Session: 13× ReadTimeout, 3 Errors — Pipeline läuft trotzdem durch |
| 2026-05-13 17:54 | Re-Ingestion der 721 nba_api Spiele (Saison 2024-25) ins unified-Schema (Migration) |
| 2026-05-17 10:31 | Soft-Ban-Vorfall beginnt — alle Calls an `stats.nba.com` → ReadTimeout |
| 2026-05-17 10:32:15 | Erste Retry geloggt (`api_call_log` doc #1) |
| 2026-05-17 10:34:58 | Erstes `failure` nach 4 Retries (Team-ID-Fetch Atlanta Hawks, Regular Season) |
| 2026-05-17 10:38:14 | Atlanta Hawks Playoffs ebenfalls failure |
| 2026-05-17 10:38:14 | Team 1/30 abgeschlossen — **0 neue Spiele** |
| 2026-05-17 10:47:11 | Letzter geloggter Retry — Session abgebrochen |

**Soft-Ban-Erkennungs-Indikator:** Aus den Logs ist der Soft-Ban nicht durch
HTTP 429 sichtbar, sondern durch konstante `ReadTimeout` (30s server-side
Stille). Keine einzige HTTP-429-Response in **allen** Logfiles.

---

## 4. Endpoint-Verhalten (aggregate aus allen Quellen)

| Endpoint / Funktion | Retry-Events (Logs + Mongo) | Permanente Failures |
|---|---|---|
| `fetch_team_game_log` | 20 (Mongo) + ~30 (Logs) | 4 |
| `fetch_game_ids` / `fetch_game_ids_for_team` | ~25 (Logs) | 1 |
| `TeamGameLog` (Mongo only, alt-shape) | 4 | 0 |
| `BoxScoreTraditionalV2` | 0 | 0 |

Boxscore-Endpoint war in den geloggten Sessions nie ein Bottleneck — der
Soft-Ban traf die Game-ID-Discovery, nicht die Spiel-Details.

---

## 5. Was nicht in den Daten ist (Caveats)

- Keine HTTP-Status-Codes (alle Failures sind `ReadTimeout` ohne Response-Code)
- Keine `response_time_ms` Werte in `api_call_log` (Code loggt None, weil Timeout = kein Response-Zeitpunkt)
- Keine erfolgreichen Calls in `api_call_log` (nur Retry- und Failure-Pfade werden persistiert)
- April-25-Sessions: rohe Anzahl Calls und Antwortzeiten nur via Logfile-Heuristik (Retry-Counts in den Tabellen oben), keine Per-Call-Latenz
