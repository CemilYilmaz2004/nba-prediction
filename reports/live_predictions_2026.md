# Live Predictions 2026 NBA Playoffs

Dokumentation der prospektiven Vorhersagen unseres Modells.
**Wichtig: jede Prediction wurde VOR dem Spiel/der Serie eingetragen,
nicht retrospektiv ergänzt.** Ergebnis- und Trefferquoten-Felder bleiben leer,
bis das jeweilige Spiel gespielt ist.

## Methodische Hinweise (gelten für alle Einträge)

- **Modell:** RandomForest `score_based` (18 Reg-Season-Rolling-Features),
  trainiert auf `kaggle_historic` (2004-05 … 2022-23). Unverändert seit Phase 1.
- **Form-Input:** `regular_season_only=True` → End-of-Regular-Season-Form
  2025-26 (Cutoff ~2026-04-12, Quelle `kaggle_moore`). Das Modell sah im Training
  nur Reg-Season-Rolling-States, daher wird es auch in den Playoffs mit
  Reg-Season-Form gefüttert (in-distribution) — konsistent mit
  `docs/walkforward_backtest_concept.md`, Setup B.
- **Leak-Freiheit:** Die Prognose nutzt ausschließlich Spiele *vor* dem
  Prediction-Datum und nur Reg-Season-Spiele (`game_id ^002`). Playoff-Ergebnisse
  fließen nie in den Feature-Vektor — die Picks sind echt prospektiv.
- **Konsequenz (dokumentierte Limitation):** Da das Modell nicht auf
  Playoff-Spiele aktualisiert, ist die einzige Schwankung zwischen den Spielen
  einer Serie das **Heimrecht**. Das ist genau der bekannte Home-Court-Prior
  (+13.5pp Home-Bias, siehe `reports/phase_findings.md`) — hier ehrlich
  ausgewiesen, nicht kaschiert.
- **Confidence-Band:** `high` = |P−0.5| > 0.25, `low` = |P−0.5| ≤ 0.10, sonst
  `mid` (Bänder aus der Phase-1-Kalibrierungsanalyse).

---

## Conference Finals

### Western Conference Finals — Serienkontext (Stand Prediction-Datum 2026-05-27)

Serie **SAS vs OKC steht 2:2** nach Spiel 4 (G4 am 2026-05-24, SAS 103–82 OKC).
- SAS gewann G1 (auswärts) und G4 (heim); OKC gewann G2 und G3.
- Heimrecht-Muster (2-2-1-1-1): G5 @OKC · **G6 @SAS** · G7 @OKC.
- G5/G6/G7 sind zum Prediction-Datum **noch nicht in den Daten** → prospektiv.

**Auflösung (Stand 2026-06-01, Daten via `kaggle_moore`):** SAS gewinnt die Serie
**4:3** und zieht ins Finale ein.
- G5 @OKC: OKC 127–114 (OKC führt 3:2) · **G6 @SAS: SAS 118–91** (3:3) ·
  **G7 @OKC: SAS 111–103** (SAS auswärts → 4:3).

### Spurs vs OKC, Spiel 6 (geplant ~2026-05-28)
- Prediction-Datum: 2026-05-27
- Modell: RandomForest score_based
- Heimteam: SAS
- Auswärtsteam: OKC
- P(Home gewinnt): **0.599** (Pick: SAS)
- P(Away gewinnt): 0.401
- Diagnostics:
  - latest_source_home: kaggle_moore · latest_date_home: 2026-04-12
  - latest_source_away: kaggle_moore · latest_date_away: 2026-04-12
  - n_prior_home (SAS): 1684 · n_prior_away (OKC): 1358 · low_confidence: false
- Confidence-Band: **low** (|P−0.5| = 0.099)
- Tatsächliches Ergebnis: **SAS 118–91 OKC** (2026-05-28) → Heimteam SAS gewinnt.
- Trefferquote: **✓ Treffer** (Pick SAS, SAS gewinnt).

### Spurs vs OKC, Spiel 7 (falls relevant; geplant ~2026-05-30)
- Prediction-Datum: 2026-05-27
- Modell: RandomForest score_based
- Heimteam: OKC
- Auswärtsteam: SAS
- P(Home gewinnt): **0.575** (Pick: OKC)
- P(Away gewinnt): 0.425
- Diagnostics:
  - latest_source_home: kaggle_moore · latest_date_home: 2026-04-12
  - latest_source_away: kaggle_moore · latest_date_away: 2026-04-12
  - n_prior_home (OKC): 1358 · n_prior_away (SAS): 1684 · low_confidence: false
- Confidence-Band: **low** (|P−0.5| = 0.075)
- Bedingung: nur relevant, falls die Serie nach G6 3:3 steht. → **War der Fall** (3:3).
- Tatsächliches Ergebnis: **SAS 111–103 OKC** (2026-05-30) → Heimteam OKC verliert,
  SAS gewinnt **auswärts** und entscheidet die Serie.
- Trefferquote: **✗ Fehler** (Pick OKC heim, tatsächlich SAS auswärts).

> **WCF-Bilanz der formalen Picks: 1/2.** Der G7-Fehler ist exakt der
> dokumentierte Home-Court-Prior-Blindfleck (+13.5pp Home-Bias): das
> Reg-Season-Form-Modell tippt das Heimteam, ein Playoff-**Auswärtssieg** des
> entscheidenden Teams ist genau das, was es strukturell verfehlt. Ehrlich
> ausgewiesen, nicht kaschiert — stützt die These „Pipeline ist der Beitrag,
> nicht ML-Tiefe".

> Hinweis: Der Pick „SAS heim, OKC auswärts" (G6) bzw. „OKC heim" (G7) ist
> allein heimvorteil-getrieben — das Modell sieht beide Teams mit identischer
> End-of-RS-Form. Spiel 5 (@OKC) teilte denselben Wert wie Spiel 7
> (P(OKC heim) = 0.575) und ging an OKC (127–114) — als impliziter Pick wäre es
> ein Treffer, ist aber kein formaler Log-Eintrag.

---

## NBA Finals

### Finalisten-Kontext (Stand 2026-06-01)
- **West: San Antonio Spurs (SAS)** — schlägt OKC 4:3 in den WCF (s. oben).
- **Ost: New York Knicks (NYK)** — **sweept** Cleveland (CLE) **4:0** in den ECF
  (G1 115–104, G2 109–93, G3 121–108 auswärts, G4 130–93 auswärts).
- **Heimrecht: SAS.** Reg-Season-Bilanz 2025-26 SAS **62–20** vs. NYK **53–29** →
  bessere Bilanz bekommt das Heimrecht. Finals-Muster (2-2-1-1-1):
  G1/G2 @SAS · G3/G4 @NYK · G5 @SAS · G6 @NYK · G7 @SAS.

### Pre-Finals-Pick (eingetragen 2026-06-01, vor Serienstart ~2026-06-04)
- Prediction-Datum: **2026-06-01** (beide Finalisten stehen fest, kein Finals-Spiel gespielt → prospektiv)
- Modell: RandomForest score_based, `regular_season_only=True` (End-of-RS-Form 2025-26)

**Spiele @SAS (G1/G2/G5/G7) — Heimteam SAS:**
- P(Home SAS gewinnt): **0.638** · P(Away NYK): 0.362 → **Pick: SAS**
- Diagnostics: latest_source_home/away = `kaggle_moore` (2026-04-12);
  n_prior SAS 1684 / NYK 1680; low_confidence: false
- Confidence-Band: **mid** (|P−0.5| = 0.138)

**Spiele @NYK (G3/G4/G6) — Heimteam NYK:**
- P(Home NYK gewinnt): **0.541** · P(Away SAS): 0.459 → **Pick: NYK**
- Diagnostics: latest_source_home/away = `kaggle_moore` (2026-04-12);
  n_prior NYK 1680 / SAS 1684; low_confidence: false
- Confidence-Band: **low** (|P−0.5| = 0.041)

**Serien-Pick (vorläufig, naiv-heimrecht-getrieben):** Da das Modell beide Teams nur
mit identischer End-of-RS-Form sieht, ist das Heimteam in jedem Spiel favorisiert →
SAS in vier Heimspielen (inkl. G7), NYK in drei. Naiv zählt das auf
**SAS 4 : NYK 3 = SAS-Titel** hinaus. Das ist explizit ein Home-Court-Prior-Pick,
kein Form-Update über die Serie.

> **Interim — wird durch echten Serien-Predictor ersetzt.** Dieser 4:3-Zähl-Pick
> ist eine Faustregel, kein Serien-Modell. Geplant (Schritt 2d, konzipiert in
> `docs/series_predictor_concept.md`): eine Ebene-2-Aggregation, die aus den
> Pro-Spiel-Probs (@SAS 0.638, @NYK 0.459 für SAS) + dem 2-2-1-1-1-Muster die
> echte **P(SAS gewinnt die Serie)** + Serienlängen-Verteilung rechnet
> (analytischer Markov-/Baum-Ansatz, Monte Carlo als Cross-Check). Der naive Pick
> bleibt als dokumentierter Vorläufer hier stehen.

- Tatsächliches Ergebnis: [wird nach Serie/Spielen eingetragen]
- Trefferquote: [wird nach Serie/Spielen eingetragen]

> **Limitation, transparent:** SAS hatte in den Playoffs bereits gezeigt, dass
> Auswärtssiege fallen (G7 @OKC). Der Home-Court-Prior wird also auch hier
> getestet — wir tragen die Spiel-Ergebnisse nach Serienstart ein und werten die
> Trefferquote ehrlich aus.

---

### Pre-Finals-Pick — Neuberechnung auf vollem Refresh-Stand (eingetragen 2026-06-02, vor Serienstart ~2026-06-04)

> **Warum ein zweiter Eintrag?** Neuberechnung auf dem vollen Moore-Refresh-Stand
> (letztes Spiel 2026-05-30). Der 06-01-Pick oben bleibt als ursprünglich
> datierter, prospektiver Eintrag **unangetastet** (prospektive Integrität). Die
> Werte unten weichen minimal ab (0.638→0.646, 0.541→0.550) — Ursache **verifiziert**
> als nachträgliche Datenquellen-Korrektur (Concept-Drift), Forensik dokumentiert in
> `reports/phase_findings.md` (Eintrag 2026-06-02). Beide Picks sind prospektiv (kein
> Finals-Spiel gespielt) und nennen denselben Sieger — die Drift ändert die
> Pick-Richtung nicht.

- Prediction-Datum: **2026-06-02** · Modell: RandomForest `score_based`,
  `regular_season_only=True` (End-of-RS-Form 2025-26, Cutoff 2026-04-12)
- Heimrecht-Muster (2-2-1-1-1): G1/G2 @SAS · G3/G4 @NYK · G5 @SAS · G6 @NYK · G7 @SAS

**Alle 7 möglichen Finals-Spiele — P(Home gewinnt):**

| Spiel | Heim | Auswärts | P(Home) | Pick | Band | Form-Quelle (beide Teams) |
|-------|------|----------|---------|------|------|---------------------------|
| G1 | SAS | NYK | **0.6456** | SAS | mid (Δ0.146) | kaggle_moore (2026-04-12) |
| G2 | SAS | NYK | **0.6456** | SAS | mid (Δ0.146) | kaggle_moore (2026-04-12) |
| G3 | NYK | SAS | **0.5496** | NYK | low (Δ0.050) | kaggle_moore (2026-04-12) |
| G4 | NYK | SAS | **0.5496** | NYK | low (Δ0.050) | kaggle_moore (2026-04-12) |
| G5 | SAS | NYK | **0.6456** | SAS | mid (Δ0.146) | kaggle_moore (2026-04-12) |
| G6 | NYK | SAS | **0.5496** | NYK | low (Δ0.050) | kaggle_moore (2026-04-12) |
| G7 | SAS | NYK | **0.6456** | SAS | mid (Δ0.146) | kaggle_moore (2026-04-12) |

- Diagnostics (für beide Venue-Konfigurationen identisch): n_prior SAS 1684 / NYK 1680,
  `low_confidence: false`, latest_source beider Teams `kaggle_moore` (2026-04-12).
- Hinweis: P(Home) hängt im RS-only-Modell nur vom Heimteam ab (beide Teams mit
  identischer, eingefrorener End-of-RS-Form) → alle @SAS-Spiele teilen 0.6456, alle
  @NYK-Spiele 0.5496. Die einzige Schwankung über die Serie ist das **Heimrecht**.

**Serien-Pick (vorläufig, naiv-heimrecht-getrieben):** SAS gewinnt seine vier
Heimspiele (G1/G2/G5/G7), NYK seine drei (G3/G4/G6) → **SAS 4 : NYK 3 = SAS-Titel**.
Reiner Home-Court-Prior-Pick, kein Form-Update über die Serie. *Bleibt als
dokumentierter Vorläufer stehen* — durch den echten Serien-Predictor (s. u.) ergänzt.

**Serien-Predictor (Ebene 2 — echte Best-of-7-Wahrscheinlichkeit, eingetragen 2026-06-02):**
`src/models/series_predictor.py`, analytische Markov-Rekursion über das 2-2-1-1-1-Muster,
aus den Pro-Spiel-Probs `p_home = P(SAS@home) = 0.6456`, `p_away = P(SAS@away) = 1 − 0.5496 = 0.4504`.

- **P(SAS gewinnt die Serie): 63.6 %** · P(NYK): 36.4 %
- Wahrscheinlichster Ausgang: **SAS in 7** — als *Einzel*-Ergebnis aber nur **20.1 %** · erwartete Serienlänge: **5.80 Spiele**

**Serienlängen-Verteilung (gestapelt nach Sieger):**

| Serienlänge | P(SAS gewinnt) | P(NYK gewinnt) | Summe |
|---|---|---|---|
| 4 Spiele | 8.5 % | 3.8 % | 12.2 % |
| 5 Spiele | 19.3 % | 7.1 % | 26.4 % |
| 6 Spiele | 15.8 % | 14.5 % | 30.2 % |
| 7 Spiele | **20.1 %** | 11.0 % | 31.1 % |
| **Σ (Serien-Sieg)** | **63.6 %** | **36.4 %** | **100 %** |

- **Cross-Check Monte Carlo** (n=100 000, `random_state=42`): P(SAS)=63.7 %,
  |Δ analytisch| = **0.0004** → analytisch und MC stimmen überein (eigener Mini-Validierungs-Beleg;
  reiht sich ins Validierungs-Pattern 0/330 Cross-Source · 26/26 Cross-Run · jetzt 0.0004 Cross-Method).
- Diagnostics durchgereicht: Form beider Teams `kaggle_moore` (2026-04-12), `low_confidence: false`.
- **Visualisierung:** `data/processed/series_prediction_finals2026.png` (+ `.svg` für Folien) —
  Kombi-Panel (Serien-Sieg + Längenverteilung gestapelt nach Sieger), erzeugt via
  `python -m src.models.plot_series SAS NYK`.

> Der Serien-Predictor erbt die Home-Court-Prior-Limitation (er macht aus zwei
> Venue-Probs eine saubere Serienwahrscheinlichkeit, behebt den Bias nicht). Der
> Mehrwert: aus dem naiven „4:3" wird eine kalibrierte Wahrscheinlichkeit + Längen-
> Verteilung, **ohne den Game-Predictor zu ändern** — Beleg für die Komponierbarkeit
> der Pipeline-Ausgabe (These „Beitrag ist die Architektur, nicht die ML-Tiefe").

**Methodik-Notiz (RS-only, Begründung):** Das Modell wurde ausschließlich auf
Regular-Season-Rolling-States trainiert (`preprocess_score_based.py`, `^002`,
2004-05+). Es auch in den Playoffs mit End-of-RS-Form zu füttern hält die Inputs
**in-distribution** — konsistent mit `docs/walkforward_backtest_concept.md` (Setup B).
Der frische 05-30-Datenstand ändert diesen Pick NICHT, weil RS-Form auf 04-12
eingefroren ist; er wirkt nur im Sensitivity-Lauf unten.

#### Sensitivity (NICHT der primäre Pick): Playoff-Form `--include-playoffs` — OOD

> **Out-of-Distribution.** Dieser Lauf zieht das Rolling-Fenster aus dem Playoff-Run
> (statt End-of-RS) und entfernt den Saison-Floor → das Modell sieht Rolling-States,
> wie es sie im Training **nie** gesehen hat. Interessanter Befund zur „Form-Definition",
> aber **methodisch nicht der Headline-Pick**.

| Venue | P(Home) | Pick | Form-Fenster (Last-10) |
|-------|---------|------|------------------------|
| @SAS | **0.514** | SAS | Playoff-Run bis 2026-05-30 — SAS 6S-4N (zähe 7-Spiele-WCF gg. OKC) |
| @NYK | **0.650** | NYK | Playoff-Run bis 2026-05-25 — NYK **10S-0N** (Sweep-Parade, +51/+40/+37) |

- n_prior (volle Franchise-Historie, ohne Saison-Floor): SAS 2677 / NYK 6168 — relevant
  nur für h2h/Counts, nicht für das Rolling-Mittel.
- Interpretation: NYKs glühender Sweep-Run hebt seinen Heimwert auf 0.65, SAS' Mühe
  drückt seinen auf knapp über Münzwurf. Materiell anderer Eindruck als RS-only —
  genau der Grund, warum die Form-Definition explizit gemacht und RS-only als offiziell
  gewählt wird.

- Tatsächliches Ergebnis: [wird nach Serie/Spielen eingetragen]
- Trefferquote: [wird nach Serie/Spielen eingetragen]

---

## Finals — Spiel-für-Spiel-Ergebnisse (nachgetragen)

> Pro gespieltem Finals-Spiel ein Block (Form konsistent mit den WCF-Einträgen).
> Der **Pick stammt unverändert aus dem 06-02-Snapshot** (RS-only-Form, Cutoff
> 2026-04-12) — hier wird ausschließlich das tatsächliche Ergebnis ergänzt und
> gegen den eingefrorenen Pick gewertet. Keine neue Pro-Spiel-Inferenz, kein
> Series-Predictor-Lauf vor Serienende (ADR-konform).

### Finals Spiel 1 (2026-06-03, @SAS)
- Pick-Quelle: **06-02-Snapshot**, Zeile G1 (@SAS), unverändert
- Heimteam: SAS · Auswärtsteam: NYK
- P(Home SAS gewinnt): **0.6456** (Pick: SAS) · P(Away NYK): 0.3544
- Confidence-Band: **mid** (|P−0.5| = 0.146)
- Diagnostics (aus 06-02): latest_source beider Teams `kaggle_moore` (2026-04-12);
  n_prior SAS 1684 / NYK 1680; low_confidence: false
- Tatsächliches Ergebnis: **NYK 105 – SAS 95** (game_id `0042500401`, Quelle
  `kaggle_moore`) → Heimteam SAS verliert, NYK gewinnt **auswärts**.
- Trefferquote: **✗ Fehler** (Pick SAS heim, tatsächlich NYK auswärts).
- Methodik-Vermerk: Pick UNVERÄNDERT aus 06-02. ADR-konform, keine neue Inferenz
  mit Playoff-Form.

> **Home-Court-Prior-Blindfleck, zweite Instanz.** Wie WCF G7 (@OKC, SAS gewann
> auswärts) ist auch dies ein **Auswärtssieg** des Gewinners — genau das, was das
> Reg-Season-Form-Modell strukturell verfehlt (es tippt das Heimteam, +13.5pp
> Home-Bias). Ehrlich ausgewiesen, nicht kaschiert.

### Finals Spiel 2 (2026-06-05, @SAS)
- Pick-Quelle: **06-02-Snapshot**, Zeile G2 (@SAS), unverändert
- Heimteam: SAS · Auswärtsteam: NYK
- P(Home SAS gewinnt): **0.6456** (Pick: SAS) · P(Away NYK): 0.3544
- Confidence-Band: **mid** (|P−0.5| = 0.146)
- Diagnostics (aus 06-02): latest_source beider Teams `kaggle_moore` (2026-04-12);
  n_prior SAS 1684 / NYK 1680; low_confidence: false
- Tatsächliches Ergebnis: **SAS 104 – NYK 105** (game_id `0042500402`, Quelle
  `kaggle_moore`) → Heimteam SAS verliert mit 1 Punkt, NYK gewinnt **auswärts**.
- Trefferquote: **✗ Fehler** (Pick SAS heim, tatsächlich NYK auswärts).
- Methodik-Vermerk: Pick UNVERÄNDERT aus 06-02. ADR-konform, keine neue Inferenz
  mit Playoff-Form.

**Serien-Stand nach G2: NYK führt 2:0** (beide Siege **auswärts @SAS**, G2 mit
nur 1 Punkt). Restliche Heimrecht-Spiele (2-2-1-1-1): G3/G4 @NYK · G5 @SAS ·
G6 @NYK · G7 @SAS.

> **Home-Court-Prior-Blindfleck, dritte Instanz in Folge.** WCF G7 (@OKC), Finals
> G1 (@SAS) und jetzt Finals G2 (@SAS) sind **alle drei Auswärtssiege** des
> Gewinners — exakt das wiederkehrende Muster, das ein Reg-Season-Form-Modell mit
> +13.5pp Home-Bias strukturell verfehlt. NYK gewinnt beide Finals-Spiele in San
> Antonio, obwohl SAS sowohl Heimrecht als auch (knapp) das stärkere RS-Form-Signal
> hat. Die formale Finals-Pick-Bilanz steht damit bei **0/2**; das Modell tippt in
> jedem @SAS-Spiel SAS, die Realität liefert den Auswärtssieg. Ehrlich ausgewiesen
> — liefert weiteres Material für die Limitations-Diskussion (Home-Bias).

> **Series-Predictor-Hinweis (ADR):** Der Conditional-Series-Update-Lauf des
> Serien-Predictors (Markov-Rekursion ab dem aktuellen Stand 0:2) und die
> Win-Probability-Verlaufs-Plots werden **EN BLOC nach Serienende** gebaut — aus
> den **eingefrorenen 06-02-Pro-Spiel-Probs**, nicht neu generiert (Schritt 2e).
> Hier wird nur das Ergebnis nachgetragen; keine neue Pro-Spiel-Inferenz, kein
> Predictor-Lauf während der laufenden Serie.

### Finals Spiel 3 (2026-06-08, @NYK)
- Pick-Quelle: **06-02-Snapshot**, Zeile G3 (@NYK), unverändert
- Heimteam: NYK · Auswärtsteam: SAS
- P(Home NYK gewinnt): **0.5496** (Pick: NYK) · P(Away SAS): 0.4504
- Confidence-Band: **low** (|P−0.5| = 0.050)
- Diagnostics (aus 06-02): latest_source beider Teams `kaggle_moore` (2026-04-12);
  n_prior NYK 1680 / SAS 1684; low_confidence: false
- Tatsächliches Ergebnis: **NYK 111 – SAS 115** (game_id `0042500403`, Quelle
  `kaggle_moore`) → Heimteam NYK verliert, SAS gewinnt **auswärts**.
- Trefferquote: **✗ Fehler** (Pick NYK heim, tatsächlich SAS auswärts).
- Methodik-Vermerk: Pick UNVERÄNDERT aus 06-02. ADR-konform, keine neue Inferenz
  mit Playoff-Form.

**Serien-Stand nach G3: NYK führt 2:1.** SAS bricht mit dem ersten Heim-Resultat-Bruch
der Serie das Sweep-Risiko und verkürzt auswärts @NYK. Restliche Heimrecht-Spiele
(2-2-1-1-1): G4 @NYK · G5 @SAS · G6 @NYK · G7 @SAS.

> **Home-Court-Prior-Blindfleck, vierte Instanz in Folge.** WCF G7 (@OKC), Finals G1
> (@SAS), G2 (@SAS) und jetzt G3 (@NYK) sind **alle vier Auswärtssiege** des Gewinners.
> Diesmal kippt der Bias in die andere Richtung: das Modell tippt das Heimteam **NYK**,
> SAS gewinnt auswärts — derselbe Mechanismus (+13.5pp Home-Bias), nur mit vertauschten
> Rollen. Die formale Finals-Pick-Bilanz steht damit bei **0/3**. Bemerkenswert: kein
> einziges Finals-Spiel ging bisher an das Heimteam — exakt das, was ein
> Reg-Season-Form-Modell mit Home-Prior strukturell nicht greifen kann. Ehrlich
> ausgewiesen — weiteres Material für die Limitations-Diskussion (Home-Bias).

### Finals Spiel 4 (2026-06-10, @NYK)
- Pick-Quelle: **06-02-Snapshot**, Zeile G4 (@NYK), unverändert
- Heimteam: NYK · Auswärtsteam: SAS
- P(Home NYK gewinnt): **0.5496** (Pick: NYK) · P(Away SAS): 0.4504
- Confidence-Band: **low** (|P−0.5| = 0.050)
- Diagnostics (aus 06-02): latest_source beider Teams `kaggle_moore` (2026-04-12);
  n_prior NYK 1680 / SAS 1684; low_confidence: false
- Tatsächliches Ergebnis: **NYK 107 – SAS 106** (game_id `0042500404`, Quelle
  `kaggle_moore`) → Heimteam NYK gewinnt mit 1 Punkt **zu Hause**.
- Trefferquote: **✓ Treffer** (Pick NYK heim, NYK gewinnt heim).
- Methodik-Vermerk: Pick UNVERÄNDERT aus 06-02. ADR-konform, keine neue Inferenz
  mit Playoff-Form.

**Serien-Stand nach G4: NYK führt 3:1** und steht einen Sieg vor dem Titel.
Restliche Heimrecht-Spiele (2-2-1-1-1): G5 @SAS · G6 @NYK · G7 @SAS.

> **Erster Heimsieg der Serie — und erster formaler Finals-Treffer.** Nach vier
> Auswärtssiegen in Folge (WCF G7 @OKC, Finals G1/G2 @SAS, G3 @NYK) bricht G4 das
> Muster: zum **ersten Mal in der Serie gewinnt das Heimteam** — und genau hier
> liegt der Home-Court-Prior des Modells erstmals richtig. Die formale
> Finals-Pick-Bilanz verbessert sich damit von 0/3 auf **1/4**. Lehrreich für die
> Limitations-Diskussion: der +13.5pp-Home-Bias ist kein durchgängiger Fehler,
> sondern ein **Prior** — er trifft, wenn das Heimteam tatsächlich gewinnt, und
> verfehlt nur die (in dieser Serie auffällig häufigen) Auswärtssiege. Das knappe
> 1-Punkt-Resultat unterstreicht zugleich, wie nah das Spiel an einem fünften
> Auswärtssieg war. Ehrlich ausgewiesen, nicht kaschiert.

### Finals Spiel 5 (2026-06-13, @SAS) — Serienentscheidung
- Pick-Quelle: **06-02-Snapshot**, Zeile G5 (@SAS), unverändert
- Heimteam: SAS · Auswärtsteam: NYK
- P(Home SAS gewinnt): **0.6456** (Pick: SAS) · P(Away NYK): 0.3544
- Confidence-Band: **mid** (|P−0.5| = 0.146)
- Diagnostics (aus 06-02): latest_source beider Teams `kaggle_moore` (2026-04-12);
  n_prior SAS 1684 / NYK 1680; low_confidence: false
- Tatsächliches Ergebnis: **NYK 94 – SAS 90** (game_id `0042500405`, Quelle
  `kaggle_moore`) → Heimteam SAS verliert, NYK gewinnt **auswärts** und macht den
  Titel klar.
- Trefferquote: **✗ Fehler** (Pick SAS heim, tatsächlich NYK auswärts).
- Methodik-Vermerk: Pick UNVERÄNDERT aus 06-02. ADR-konform, keine neue Inferenz
  mit Playoff-Form.

**Serien-Stand nach G5: NYK gewinnt die Finals 4:1 und ist NBA-Champion 2026.**
NYK schließt die Serie im fünften Spiel auswärts @SAS ab. Spiel-Bilanz der Serie:
G1 @SAS NYK-Auswärtssieg · G2 @SAS NYK-Auswärtssieg · G3 @NYK SAS-Auswärtssieg ·
G4 @NYK NYK-Heimsieg · G5 @SAS NYK-Auswärtssieg → **4 von 5 Spielen Auswärtssiege.**

> **Home-Court-Prior-Blindfleck — Schlussbilanz der Serie.** Vier der fünf
> Finals-Spiele gingen an die **Auswärts**-Mannschaft; nur G4 (NYK heim) entsprach
> dem Heimrecht-Pick. Die formale Finals-Pick-Bilanz schließt damit bei **1/5**.
> Auch die beiden Serien-Level-Picks lagen falsch: der naive Heimrecht-Zähl-Pick
> (SAS 4:3) und der Serien-Predictor (P(SAS-Titel) = 63.6 %, P(NYK) = 36.4 %)
> favorisierten beide SAS — Champion wurde NYK. Das ist die saubere, ehrlich
> ausgewiesene Demonstration der dokumentierten Limitation: ein Reg-Season-Form-Modell
> mit +13.5pp Home-Bias kann eine von Auswärtssiegen geprägte Serie strukturell nicht
> greifen. Stützt die Kernthese „der Beitrag ist die Pipeline-Architektur, nicht die
> ML-Tiefe" — das Modell ist End-to-End-Validierungswerkzeug, nicht das Headline-Resultat.

---

## Schritt 2e (i) — Win-Probability-Verlauf der Serien-Prognose (EN-BLOC nach Serienende, 2026-06-14)

> **Retrospektiver Conditional-Series-Update.** Mit Serienende ist die ADR-Sperre
> aufgehoben. Der Verlauf ist **deterministisch rückwirkend** rekonstruiert: derselbe
> Serien-Predictor (`src/models/series_predictor.py`), nur die Markov-**Startposition**
> wandert mit dem realen Serien-Stand. **Die Pro-Spiel-Probs sind die eingefrorenen
> 06-02-Werte** (`p_home = P(SAS@home) = 0.6456`, `p_away = P(SAS@away) = 0.4504`) —
> **nie neu generiert** (harter ADR-Constraint, sonst Distribution-Mismatch mit
> Playoff-Form). Keine neue Pro-Spiel-Inferenz.

**Conditional P(SAS gewinnt die Serie) entlang des tatsächlichen Verlaufs** (SAS =
höherer Seed, 2-2-1-1-1; reales Ergebnis NYK 4:1):

| Knoten | Stand SAS-NYK | Spiel (Venue, SAS-Ergebnis) | P(SAS Serie) |
|--------|---------------|------------------------------|--------------|
| vor Serie | 0-0 | — | **63.6 %** |
| nach G1 | 0-1 | G1 @SAS, SAS **L** | 43.5 % |
| nach G2 | 0-2 | G2 @SAS, SAS **L** | 21.9 % |
| nach G3 | 1-2 | G3 @NYK, SAS **W** | 38.4 % |
| nach G4 | 1-3 | G4 @NYK, SAS **L** | 18.8 % |
| nach G5 | 1-4 | G5 @SAS, SAS **L** | **0.0 %** (NYK Champion) |

- Lesart: Der Serien-Favorit SAS (63.6 % vor der Serie) fällt mit den zwei
  Heimniederlagen in San Antonio auf 21.9 %, klettert mit dem G3-Auswärtssieg kurz
  auf 38.4 % zurück und wird in G5 eliminiert. Der **einzige** Aufwärts-Schritt ist
  exakt das Spiel, das der Home-Court-Prior strukturell nicht greift (SAS-Auswärtssieg).
- **Methodik-Disziplin:** identische 06-02-`p_home`/`p_away`, keine Neuberechnung;
  nur `conditional_series_win_prob(w_seed, w_other, …)` mit wanderndem Startknoten
  (additive Funktionen in `series_predictor.py`, 13 neue Tests, 28/28 grün).
- **Visualisierung (2 Plots, Folie-14-Kandidaten):**
  - Plot 1 (Linie): `data/processed/series_evolution_line_finals2026.{png,svg}`
  - Plot 2 (Markov-Baum mit Truth-Path): `data/processed/series_evolution_tree_finals2026.{png,svg}`
  - Aufruf: `python -m src.models.plot_series_evolution`

> **Story-Wert.** Der Verlauf macht die dokumentierte Home-Court-Prior-Limitation
> *visuell*: ein 63.6-%-Serien-Favorit, der genau über die Auswärtssiege scheitert,
> die ein Reg-Season-Form-Modell nicht abbilden kann. Komponierbarkeit erneut belegt —
> dieselbe unveränderte Aggregations-Ebene liefert zusätzlich den Conditional-Verlauf,
> ohne den Game-Predictor anzufassen.

---

## Schritt 2e (ii) — Live-Validierungs-Chart (Pick-Confidence vs. Ergebnis, 2026-06-14)

> **Streudiagramm aller formal geloggten Picks** (Conference Finals + NBA Finals),
> gebaut mit `src/models/plot_live_validation.py` (`python -m
> src.models.plot_live_validation`). Der Parser liest **dieses Logbuch
> unverändert** und zieht jeden aufgelösten Pick (Block mit `P(Home … gewinnt)` +
> `Trefferquote: ✓/✗`) heraus; prospektive Blöcke (`Trefferquote: [wird nach …]`)
> und die 7-Zeilen-06-02-Tabelle (keine Ergebnis-Spalte) fallen automatisch raus.

**Geparste Datenpunkte (n = 7, chronologisch):**

| Spiel | Datum | P(Home) | Pick | Ergebnis |
|-------|-------|---------|------|----------|
| WCF G6 | 2026-05-28 | 0.599 | SAS | ✓ |
| WCF G7 | 2026-05-30 | 0.575 | OKC | ✗ |
| F G1 | 2026-06-03 | 0.6456 | SAS | ✗ |
| F G2 | 2026-06-05 | 0.6456 | SAS | ✗ |
| F G3 | 2026-06-08 | 0.5496 | NYK | ✗ |
| F G4 | 2026-06-10 | 0.5496 | NYK | ✓ |
| F G5 | 2026-06-13 | 0.6456 | SAS | ✗ |

- **Trefferquote: 2/7.** Achse Y = P(Heim gewinnt); 50 %-Referenzlinie; grün = Pick
  korrekt, rot = falsch. Folien-Annotation „n = 7. Anekdotische Validierung, nicht
  statistisch belastbar."
- **Visueller Kern-Befund:** **alle 7 Punkte liegen über 0.5** — jeder einzelne Pick
  war ein **Heim-Pick** (der Home-Court-Prior). Genau die 2 Spiele, in denen das
  Heimteam tatsächlich gewann (WCF G6, F G4), sind grün; die 5 Auswärtssiege sind rot.
  Der Chart macht den +13.5pp-Home-Bias als geschlossenes Bild sichtbar.
- Output: `data/processed/live_validation_2026.{png,svg}`. Parser durch 5 Tests
  abgesichert (`tests/test_plot_live_validation.py`).

> **Begründung Streu (Option 2) statt kumulativer Trefferquote (Option 1):** verbindet
> Confidence + Outcome visuell und reift mit der Confidence-Stratifizierungs-Story; eine
> kumulative Quote ist bei n=7 methodisch schwach und visuell flach.
