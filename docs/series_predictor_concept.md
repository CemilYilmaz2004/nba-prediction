# Serien-Predictor — Konzept (Best-of-7-Aggregation)

**Status:** ✓ **Implementiert** (2026-06-02) — `src/models/series_predictor.py`
(Aggregation 3a analytisch + 3b Monte Carlo) und `src/models/plot_series.py`
(Kombi-Panel-Visualisierung); Tests in `tests/test_series_predictor.py` (15/15).
Dieses Dokument hält die methodischen Festlegungen fest, die der Implementierung
vorausgingen, und ist jetzt die Spezifikation hinter dem Code. Verwandt mit
`docs/walkforward_backtest_concept.md` (Setup B), dessen „Aggregation zum
Serien-Sieger" dieser Predictor realisiert.

> **Realisiertes Ergebnis (Finals 2026, SAS vs NYK):** P(SAS gewinnt Serie) =
> 63.6 % (analytisch), MC-Cross-Check 63.7 % → |Δ| = 0.0004. Wahrscheinlichster
> Ausgang „SAS in 7" (nur 20.1 % als Einzel-Ergebnis), ⌀-Serienlänge 5.80 Spiele.
> Doku: `reports/live_predictions_2026.md`, Grafik
> `data/processed/series_prediction_finals2026.png`.
>
> **Tatsächlicher Ausgang & Conditional-Verlauf (Schritt 2e (i), 2026-06-14):** NYK
> gewann die Serie **4:1** — der 63.6-%-Favorit SAS scheiterte über die Auswärtssiege
> (Home-Court-Prior-Limitation). Der retrospektive **Conditional-Series-Update**
> (`conditional_series_win_prob` / `series_win_prob_trajectory`, additiv, **eingefrorene**
> 06-02-Probs, ADR-konform) liefert P(SAS Serie) entlang des realen Verlaufs:
> 63.6 → 43.5 → 21.9 → 38.4 → 18.8 → 0 %. Visualisiert in
> `src/models/plot_series_evolution.py` → `series_evolution_{line,tree}_finals2026.{png,svg}`.

---

## 1. Ziel und Einordnung

Das bestehende Modell ist ein **Game-to-Game-Predictor**: gegeben Heim/Auswärts +
Datum liefert es P(Heim gewinnt) für **ein** Einzelspiel
(`src/models/predict_score_based.py`, RF `score_based`, 18 Reg-Season-Rolling-
Features). Eine NBA-Playoff-Serie ist aber **Best-of-7**. Bislang aggregieren wir
sie nur **naiv** („Heimteam in jedem Spiel favorisiert → Heimspiele zählen", s.
`reports/live_predictions_2026.md`) — das ist kein echtes Serien-Modell, sondern
eine Faustregel.

Der Serien-Predictor schließt diese Lücke als **zweite Ebene auf dem
Game-Predictor**:

> Wandle die Pro-Spiel-Wahrscheinlichkeiten (die je nach Austragungsort variieren)
> + das Heimrecht-Muster in **P(Team gewinnt die Serie)** und eine Verteilung der
> **Serienlänge** (4/5/6/7 Spiele) um.

**Architektur (zwei Ebenen):**

```
  [Ebene 2]  Serien-Predictor   →  P(SAS gewinnt Serie), P(Länge=k)
                  ▲  konsumiert pro-Spiel-Probs + Heimrecht-Muster
  [Ebene 1]  Game-Predictor     →  P(Heim gewinnt) je Einzelspiel  (existiert)
```

Der Game-Predictor bleibt **unverändert** — der Serien-Predictor ruft ihn nur auf
und aggregiert. Keine neue Feature-Mathematik, kein Re-Training.

**Was er NICHT ist:** ein besseres Form-Modell. Da der Game-Predictor beide Teams
mit fixer End-of-RS-Form sieht, hängt die Pro-Spiel-Prob **allein vom
Austragungsort** ab. Der Serien-Predictor macht aus genau zwei Zahlen
(P(Team@home), P(Team@away)) eine saubere Serienwahrscheinlichkeit — er erbt die
dokumentierte Home-Court-Prior-Limitation, behebt sie nicht.

---

## 2. Eingaben

- **Pro-Spiel-Wahrscheinlichkeiten** vom Game-Predictor. Bei fixer Form genügen
  zwei Werte: `p_home` = P(höherer Seed gewinnt zuhause), `p_away` = P(höherer
  Seed gewinnt auswärts). Beispiel Finals 2026 (SAS höherer Seed): `p_home =
  0.638`, `p_away = 1 − 0.541 = 0.459`.
- **Heimrecht-Muster** Best-of-7, **2-2-1-1-1**: der höhere Seed hat Heimrecht in
  den Spielen **1, 2, 5, 7**, der Gegner in **3, 4, 6**. Das Spiel-→-Venue-Mapping
  ist deterministisch aus der Spielnummer (= aktuelle Siegsumme + 1).

---

## 3. Zwei Ansätze (Implementierungs-Optionen)

### 3a. Analytischer Markov-/Baum-Ansatz *(empfohlen, primär)*
Enumeriere alle Serienpfade exakt über eine Rekursion über den Serienstand
`f(w_seed, w_gegner)`:

```text
f(4, *)   = 1.0                      # Seed hat die Serie gewonnen
f(*, 4)   = 0.0                      # Gegner hat gewonnen
sonst:    g = w_seed + w_gegner + 1  # nächste Spielnummer
          p = p_home wenn Spiel g @Seed-Heim sonst p_away
          f = p · f(w_seed+1, w_gegner) + (1−p) · f(w_seed, w_gegner+1)
```

`f(0,0)` ist P(Seed gewinnt Serie). Die Serienlängen-Verteilung fällt aus
denselben Pfaden ab (Pfade mit genau 4 Seed-Siegen bzw. 4 Gegner-Siegen, gruppiert
nach Gesamtspielzahl). **Exakt, deterministisch, reproduzierbar** (kein Seed
nötig), bei ≤ 2⁷ Pfaden trivial billig.

### 3b. Monte-Carlo-Simulator *(als Cross-Check)*
Simuliere N (z. B. 100 000) Serien: pro Spiel ziehe Bernoulli(p) mit dem
venue-abhängigen p, bis ein Team 4 Siege hat; zähle Seriensieger und Länge.
Einfach, generalisiert (beliebige Spiel-abhängige Probs), liefert die
Längen-Verteilung direkt — aber **Sampling-Rauschen** → `random_state=42` zwingend
(Projekt-Konvention).

### Empfehlung
**3a analytisch als Hauptpfad** (passt zum Reproduzierbarkeits-Ethos: exakte
Werte, `random_state` irrelevant), **3b Monte Carlo als unabhängiger Cross-Check**.
Beide müssen bis auf MC-Rauschen übereinstimmen — diese Übereinstimmung ist selbst
ein kleiner Validierungs-Beleg (im Geist der 0/330-Cross-Source-Validierung).

---

## 4. Ausgaben

- `p_series_seed` — P(höherer Seed gewinnt die Serie).
- `p_series_other` — Komplement.
- `length_dist` — P(Serie endet nach 4 / 5 / 6 / 7 Spielen).
- `expected_length` — Erwartungswert der Serienlänge.
- `most_likely_outcome` — wahrscheinlichster Ausgang (Sieger + Länge, z. B.
  „SAS in 6").
- Diagnostics durchgereicht (Form-Quelle/-Datum, low_confidence) vom
  Game-Predictor — Provenance bleibt sichtbar.

---

## 5. Einbettung

- Neues Modul, z. B. `src/models/series_predictor.py`, das `predict_matchup`
  (Ebene 1) für `p_home`/`p_away` aufruft und 3a/3b aggregiert. CLI analog:
  `python -m src.models.series_predictor SAS NYK` → Serien-Report.
- Speist `reports/live_predictions_2026.md`: ersetzt den **naiven 4:3-Zähl-Pick**
  durch eine echte Serienwahrscheinlichkeit (der naive Pick bleibt als
  dokumentierter Vorläufer erhalten, nicht gelöscht — Paper-Trail).
- Story-Wert fürs Seminar: zeigt, dass die Pipeline-Ausgabe **komponierbar** ist —
  derselbe unveränderte Game-Predictor trägt eine zweite analytische Ebene, ohne
  Re-Training. Reiht sich in die These „Beitrag ist die Architektur, nicht die
  ML-Tiefe" ein.

---

_Offene Entscheidung bei der Implementierung: nur 3a, oder 3a + 3b als Cross-Check.
Empfehlung: beide (3b ist ~15 Zeilen und liefert den Validierungs-Beleg)._
