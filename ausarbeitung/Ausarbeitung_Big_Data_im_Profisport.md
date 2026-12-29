---
title: "Big Data im Profisport"
subtitle: "Potentiale, Use Cases und praktische Implementierung am Beispiel der NBA"
author: "Cemil Yilmaz"
date: "Juli 2026"
lang: de-DE
---

# 1 Einleitung und Leitfrage

Am Anfang dieses Projekts stand keine Literaturrecherche, sondern meine eigene Ausgangsfrage: Ich verfolge die NBA seit Jahren, und je genauer man hinsieht, desto deutlicher wird, dass hinter jeder Übertragung, jeder Statistik-Grafik und jeder taktischen Analyse gewaltige Datenmengen stehen. Als Wirtschaftsinformatiker wollte ich wissen: Wie verarbeitet der Profisport diese Daten eigentlich — und kann ich die Architektur dahinter im Kleinen selbst nachbauen? Dass diese Frage trägt, zeigt der Blick auf die Branche: Der Profisport ist zu einer der sichtbarsten datengetriebenen Industrien geworden. Kamerasysteme vermessen jede Bewegung auf dem Spielfeld, Sensoren erfassen Belastungen im Training, Medienhäuser bauen Erzählformate auf Echtzeitstatistiken. Dahinter steht keine Sammlung von Einzellösungen, sondern eine wiederkehrende technische Architektur: Daten werden erfasst, übertragen, gespeichert, verarbeitet und bereitgestellt — eine Pipeline, wie sie in ähnlicher Form in jedem datenintensiven Unternehmen existiert.

Daraus ergibt sich die Leitfrage der Arbeit:

> **Wie verarbeitet der Profisport seine Daten — und kann ich diese Enterprise-Architektur im Kleinen reproduzierbar nachbauen?**

Die Frage hat zwei Hälften. Die erste ist eine Theoriefrage: Welche Wendepunkte haben den Sport zur datengetriebenen Disziplin gemacht, welche Anwendungsfelder tragen das Geschäft, und wie sieht die zugrunde liegende Referenzarchitektur aus? Die zweite Hälfte ist die Praxisfrage und bildet den Kern dieser Ausarbeitung: Ich habe eine vollständige End-to-End-Datenpipeline für NBA-Spieldaten gebaut — drei strukturell unterschiedliche Datenquellen, ein einheitliches Dokumentschema in MongoDB, Resilienzmuster gegen instabile APIs, eine empirische Skalierungsstudie und darauf aufsetzend ein Vorhersagemodell samt Serien-Prognose, die ich live gegen die NBA Finals 2026 getestet habe.

Dabei ist eine Klarstellung zentral, die sich als Kernthese durch die gesamte Arbeit zieht: **Der Beitrag dieser Arbeit ist die reproduzierbare Pipeline-Architektur, nicht das Machine-Learning-Modell.** Das Modell ist ein End-to-End-Validierungswerkzeug — es belegt, dass die Pipeline von der Rohdatenaufnahme bis zur Vorhersage konsistent funktioniert; seine Vorhersagegüte steht bewusst nicht im Zentrum. Diese Rollenverteilung ist keine Schutzbehauptung, sondern eine vor der Live-Validierung dokumentierte Designentscheidung: Die Prognose für die Finals 2026 wurde vor Serienbeginn eingefroren, das Modell favorisierte San Antonio mit 63,6 % — und lag falsch, auf eine vorab dokumentierte, erklärbare Weise. Dass der Fehlschlag exakt entlang der vorher benannten Modellgrenze verlief, ist kein Makel, sondern der Beleg, dass die Validierungsmethodik funktioniert (Kapitel 7 und 8).

Diese Ausarbeitung ist die schriftliche Nachbereitung meines Seminarvortrags vom 07.07.2026: Sie folgt dem Aufbau des Vortrags und vertieft ihn an jeder Station — mit dem Code, den Logbüchern und den Zahlen aus dem Projekt-Repository (alle Kennzahlen entsprechen dem dokumentierten Repo-Stand vom 14.06.2026). Kapitel 2 ordnet Big Data im Sport historisch und begrifflich ein. Kapitel 3 beschreibt Methodik und Arbeitsweise, insbesondere das „vorab eingefroren“-Prinzip. Kapitel 4 ist das technische Herzstück: die Architektur der Pipeline entlang ihrer drei Säulen Resilienz, Schema-Flexibilität und Skalierbarkeit. Kapitel 5 beschreibt das Vorhersagemodell, Kapitel 6 die Serien-Prognose, Kapitel 7 die Live-Validierung. Kapitel 8 fasst die methodischen Validierungsebenen zusammen, Kapitel 9 reflektiert die Limitationen, Kapitel 10 zieht Fazit und Ausblick.

# 2 Big Data im Sport

## 2.1 Drei Wendepunkte

Die Entwicklung des Profisports zur datengetriebenen Disziplin lässt sich an drei Wendepunkten festmachen.

**2002 — die Moneyball-Ära.** Die Oakland Athletics, ein Baseball-Team mit einem der kleinsten Budgets der MLB, stellten ihre Kaderplanung auf statistische Bewertungsgrößen um und erreichten damit die Playoffs — dokumentiert von Lewis (2003), begrifflich vorbereitet durch die Sabermetrics-Bewegung um Bill James. Der Wendepunkt liegt weniger in der Methode als im Nachweis, dass datenbasierte Entscheidungen das Bauchgefühl erfahrener Scouts systematisch schlagen können. Für den Basketball leistete Oliver (2004) die analoge Grundlagenarbeit; auf seine „Four Factors“ komme ich in Kapitel 5.5 zurück.

**2013 — SportVU.** Die NBA führte als erste große Liga flächendeckend optisches Kamera-Tracking ein: Ab der Saison 2013–14 erfassten SportVU-Kameras in allen Arenen die Positionen aller Spieler und des Balls (NBA & STATS LLC, 2013). Damit verschob sich die Datengrundlage fundamental — von manuell erfassten Ereignisstatistiken zu kontinuierlichen Raum-Zeit-Trajektorien.

**2017 — Second Spectrum.** Ab der Saison 2017-18 übernahm Second Spectrum als offizieller Tracking-Anbieter der NBA (NBA & Second Spectrum, 2017). Der qualitative Sprung: Computer Vision und maschinelles Lernen interpretieren die Trajektorien semantisch — das System erkennt Spielzüge, Blocks und Wurfqualität pro Szene, nicht nur Positionen.

Wie groß dieser Sprung ist, macht ein Vergleich greifbar: Ein klassischer Box-Score — die Statistiktabelle, die nach jedem Spiel veröffentlicht wird — umfasst wenige hundert Werte pro Spiel. Was optisches Tracking demgegenüber produziert, habe ich mit einer eigenen Größenordnungsrechnung überschlagen (bewusst als Eigenrechnung ausgewiesen, nicht als Fremdquelle): 25 Bilder pro Sekunde, 11 erfasste Objekte (zehn Spieler und der Ball), 2 880 Sekunden reine Spielzeit (48 Minuten), drei Raumachsen. Das ergibt

$$25 \times 11 \times 2\,880 \times 3 \approx 2{,}4\ \text{Mio. Datenpunkte pro Spiel}$$

— rund **2,4 Mio. Datenpunkte pro Spiel** allein für die Positionskoordinaten; mit weiteren Attributen wie Geschwindigkeit und Beschleunigung, die reale Tracking-Systeme zusätzlich erfassen, steigt die Größenordnung in Richtung 3 Mio. Von wenigen hundert Werten zu Millionen: Zwischen diesen beiden Zahlen liegt der Sprung von Spielstatistiken zu einer neuen Dimension von Rohdaten, aus denen Statistiken erst berechnet werden.

## 2.2 Anwendungsfelder

Kommerziell trägt Big Data im Sport drei Domänen, die sich in Use Case und Datenart unterscheiden, aber — das ist der entscheidende Punkt — dieselbe Systemtopologie teilen.

**Performance.** Taktische Analyse auf Basis räumlicher Daten: Anbieter wie Second Spectrum und Synergy Sports verarbeiten Raum-Zeit-Vektoren mit Computer Vision zu Echtzeit-Mustererkennung (Second Spectrum, o. J.; Synergy Sports, o. J.).

**Medicine.** Belastungssteuerung und Verletzungsprävention: Systeme von Catapult Sports und WHOOP erfassen biometrische Hochfrequenz-Telemetrie (bis in den 100-Hz-Bereich) und Herzratenvariabilitäts-Zeitreihen, aus denen prädiktive Verletzungsmodelle gespeist werden (Catapult Sports, o. J.; WHOOP, o. J.).

**Business & Medien.** Echtzeit-Statistik als Produkt: Sportradar beliefert Wettanbieter und Medien über Ultra-Low-Latency-APIs mit JSON-Streams, AWS produziert mit Next Gen Stats automatisiertes Storytelling für die NFL-Berichterstattung (Sportradar, o. J.; AWS, o. J.).

So unterschiedlich die Use Cases sind — unter allen liegt derselbe technische Fluss: Daten werden erfasst, übertragen, gespeichert, analysiert und bereitgestellt. Diese Querschnittsarchitektur ist der eigentliche Untersuchungsgegenstand meiner Arbeit.

## 2.3 Eine AWS-Referenzarchitektur für Sport-Tracking

Wie diese Pipeline in einer realen Enterprise-Umgebung aussieht, beschreiben Rudra, McCabe und Kumar (2021) mit einer generischen AWS-Architektur für das Tracking von Sportveranstaltungen — ein Muster, wie es bei großen Sportorganisationen gängig ist. Die Kernbausteine, von links nach rechts: RFID-/IoT-Sensoren senden 20–50 Nachrichten pro Sekunde als JSON; Amazon Kinesis übernimmt das Event-Streaming; Amazon S3 dient als zentraler Objektspeicher; SageMaker trainiert und hostet die ML-Modelle; ein API Gateway stellt die Ergebnisse bereit.

Im Vortrag habe ich diese Architektur als das erzählt, was sie ist — Enterprise-Praxis riesiger Organisationen — und mein Projekt bewusst davon abgegrenzt: Ich habe weder eigene Sensorik noch Echtzeit-Datenaufnahme; mein Einstiegspunkt sind fertige Rohdaten. Repliziert habe ich die hinteren Stufen der Kette, strukturiert und im Kleinen: Rohdaten → Transformation → Speicherung → Verarbeitung → ML → Vorhersage. Wo AWS Kinesis und S3 einsetzt, verwende ich Import-Adapter (je Quelle ein Übersetzungsmodul, das ihre Rohdaten in mein Zielformat bringt — ausführlich in Kapitel 4.4) und MongoDB Atlas; wo SageMaker steht, stehen bei mir scikit-learn-Pipelines. Der Anspruch ist nicht, AWS nachzubauen, sondern die *Struktur* der Enterprise-Praxis — mehrstufig, entkoppelt, reproduzierbar — auf Seminarmaßstab zu übertragen.

## 2.4 Die drei Vs: Profisport vs. mein Projekt

Ob ein System „Big Data“ ist, beantwortet die Literatur klassisch über die drei Vs — Volume, Velocity, Variety (Laney, 2001). Die Gegenüberstellung mit meinem Projekt fällt bewusst kontrastreich aus:

| Dimension | Profisport | Mein Projekt |
|---|---|---|
| **Volume** | ~2,4 Mio. Datenpunkte pro Spiel aus optischem Tracking (Eigenrechnung, Kap. 2.1) | ~70 000 Spiele auf Spiel-Ebene (Summe aller drei Quellen); 13,6 Mio. Play-by-Play-Zeilen für die Skalierungsstudie |
| **Velocity** | 25 Hz Kamera-Tracking, kontinuierliche Echtzeit | Tagestakt: tagesaktuelle Daten-Refreshes und Live-Picks; Echtzeit-Streaming bewusst als Ausblick (Kafka) |
| **Variety** | Heterogen: Sensorik, Video, Marktdaten in vielen Formaten | Drei strukturell verschiedene Quellformate (SQLite, CSV, JSON) → ein einheitliches Dokumentschema |

Table: Tabelle 1: Die drei Vs im Vergleich — Profisport vs. eigenes Projekt

Die ehrliche Lesart: Beim Volumen spiele ich in einer anderen Liga als der Profisport, und Echtzeit-Velocity habe ich nicht. Meine Big-Data-Eigenschaft liegt in **Variety** — drei Formate in ein Schema, empirisch validiert mit null Feldabweichungen im Cross-Source-Vergleich (Kapitel 4.4) — und in einer *belegten* Velocity im Tagestakt. Das methodische Schutzschild liefert Laney (2001) selbst: Big Data definiert sich nicht über das Volumen allein, sondern über das Zusammenspiel der drei Eigenschaften — genau dieses Zusammenspiel habe ich im Kleinen reproduziert, und wo das Volumen zur Engine-Frage wird (13,6 Mio. Zeilen), habe ich gemessen statt behauptet (Kapitel 4.5).


# 3 Methodik und Vorgehen

## 3.1 Wahl der Datenquellen

Am Anfang stand eine pragmatische, aber folgenreiche Entscheidung: nicht eine Datenquelle, sondern drei — bewusst strukturell verschieden, bewusst mit unterschiedlichen Rollen.

1. **Kaggle „NBA Database“ (Wyatt Walsh)** — das historische Fundament: 65 642 Spiele über zwei Jahrzehnte bis einschließlich Saison 2022-23, ausgeliefert als SQLite-Datenbank mit einer breiten Tabelle (eine Zeile pro Spiel) (Walsh, o. J.).
2. **Kaggle „Historical NBA Data“ (Eoin Moore)** — die Aktualitätsquelle: ab Saison 2023-24 einschließlich der laufenden Saison 2025-26, ausgeliefert als CSV im Long-Format (zwei Zeilen pro Spiel, eine pro Team) (Moore, o. J.).
3. **nba_api** — die Live-Quelle: die Python-Bibliothek für die offiziellen NBA-Statistik-Endpunkte, liefert verschachtelte JSON-Box-Scores bis auf Spielerebene, ist aber instabil, ratenlimitiert und hat mich im Projektverlauf per Soft-Ban ausgesperrt — die Gegenstelle antwortet dann einfach nicht mehr, statt einen Fehler zurückzugeben (swar, o. J.).

Diese Wahl folgt der Referenzarchitektur: Ein Enterprise-System hängt nie an einer einzigen Quelle. Walsh und Moore sind zeitlich komplementär (Walsh endet 2022-23, Moore beginnt 2023-24) und überschneidungsfrei importiert; nba_api ergänzt Detailtiefe. Dass sich die Mehr-Quellen-Strategie doppelt ausgezahlt hat — als Ausfallschutz beim Soft-Ban und als Validierungsinstrument — zeigen Kapitel 4.3 und 4.4. Ein Einzelbefund vorweg: In der Walsh-Quelle fehlt die komplette Regular Season 2012–13 (keine `season_id` 22012 in der `game`-Tabelle; siehe `reports/phase_findings.md`). Eine Einzelquelle hat blinde Flecken, die man erst bemerkt, wenn eine zweite Quelle daneben liegt.

## 3.2 Arbeitsweise

Ich habe das Projekt in Phasen entwickelt und dabei drei Arbeitsprinzipien durchgehalten:

**Logbuch statt Gedächtnis.** Jeder relevante Befund — Modellmetriken, Datenlücken, Fehlschläge, Forensik — wurde zeitnah und datiert in `reports/phase_findings.md` festgehalten. Die Live-Vorhersagen haben ein eigenes Logbuch (`reports/live_predictions_2026.md`), in dem jede Prognose vor dem jeweiligen Spiel eingetragen wurde und Ergebnisfelder leer blieben, bis gespielt war. Diese Ausarbeitung speist sich direkt aus diesen Logs — die Zahlen sind nachgeschlagen, nicht rekonstruiert.

**Konventionen als Leitplanken.** Typhinweise auf allen Funktionssignaturen, idempotente Datenverarbeitungsschritte (idempotent heißt: ein Vorgang lässt sich beliebig oft ausführen, ohne dass sich das Ergebnis ändert — wichtig, wenn Läufe abbrechen und neu starten), `random_state=42` für alle Zufallsoperationen, Linting mit ruff, pytest-Tests für die kritischen Module (allein Serien-Predictor und Live-Validierungs-Parser: 33 Tests, alle grün). Reproduzierbarkeit ist genau die Eigenschaft, die die Leitfrage einfordert — und sie entsteht aus solchen Leitplanken.

**Ehrlichkeit als Methode.** Negativergebnisse (Kapitel 5.5), Fehlprognosen (Kapitel 7) und nicht rekonstruierbare Vorfälle (Kapitel 8.3) wurden als Befunde dokumentiert, nicht wegoptimiert. Die Arbeit behandelt „das Modell lag falsch“ als Datenpunkt — nicht als Problem.

## 3.3 Das „vorab eingefroren“-Prinzip (ADR)

Das methodisch wichtigste Prinzip verdient einen eigenen Abschnitt: Zentrale Architektur- und Methodenentscheidungen habe ich vorab schriftlich festgehalten — als Architecture Decision Records (ADR): kurze, datierte Einträge, die eine Entscheidung samt Begründung dokumentieren, *bevor* man sie umsetzt — und mich danach an sie gebunden, auch wenn spätere Informationen eine „bessere“ Entscheidung nahegelegt hätten. Das anschaulichste Bild dafür stammt aus dem Vortrag: Eine Prognose wird wie in einem versiegelten Umschlag eingetütet — vor dem Spiel verschlossen, erst nach dem Spiel geöffnet, und was drinsteht, wird nicht mehr angefasst. Die wichtigsten Festlegungen:

- **Prognosen werden vor dem Ereignis eingefroren.** Der Finals-Pick basiert auf dem Datenstand vom 30.05.2026 — gemeint ist: Spiele bis einschließlich dieses Tages sind enthalten; dass die Quelle einzelne ältere Werte später noch still korrigieren kann, ist ein eigenes Thema (Kapitel 8.3) — und wurde am 02.06.2026 berechnet und geloggt, vor Spiel 1 am 03.06.2026. Während der Serie gab es keine Neuberechnung; nach jedem Spiel wurde nur das Ergebnis nachgetragen. Alles andere wäre keine Vorhersage mehr, sondern eine Nachhersage.
- **Auch die retrospektive Analyse nutzt nur eingefrorene Werte.** Der Wahrscheinlichkeitsverlauf über die Serie (Kapitel 7.3) wurde erst nach Serienende berechnet — aus den unveränderten Pro-Spiel-Wahrscheinlichkeiten des 02.06.-Snapshots; nur der Startknoten der Markov-Rekursion wandert mit dem realen Serienstand.
- **Trainings- und Inferenzuniversum sind vorab definiert.** Trainiert wird ausschließlich auf Regular-Season-Spielen der Walsh-Quelle ab 2004-05; die Inferenz füttert das Modell auch in den Playoffs mit der Form zum Ende der Regular Season. Der Grund: Das Modell soll nur Eingaben bekommen, wie es sie im Training gesehen hat („in distribution“). Eine Rechnung mit Playoff-Form existiert zwar, ist aber explizit als Sensitivitätsanalyse geflaggt — sie füttert das Modell mit Daten, die anders verteilt sind als alles, was es je gelernt hat („out of distribution“), und taugt deshalb nicht als offizieller Pick.
- **Bewusste Scope-Ausschlüsse.** Keine Vegas-Wettquoten — die Arbeit soll die Resilienz-Erzählung ehrlich halten, nicht ein Wettmodell bauen. Kein Scheduler — der Daten-Refresh ist ein idempotenter, geloggter Ein-Befehl-Vorgang; „automatisiert“ heißt hier „reproduzierbar und geloggt“, nicht „unbeaufsichtigt geplant“.

Ein Härtetest ergab sich ungeplant: Zwischen dem 01.06. und dem 02.06. änderten sich die berechneten Wahrscheinlichkeiten minimal (0,638 → 0,646), obwohl Code und Modell unverändert waren. Der 01.06.-Eintrag blieb trotzdem unangetastet im Logbuch; der neue Eintrag wurde separat datiert und die Ursache forensisch untersucht (Kapitel 8.3). Prospektive Integrität heißt auch: Man korrigiert alte Einträge nicht, man ergänzt neue.

# 4 Architektur der Pipeline

## 4.1 Überblick: drei Quellen, ein Ziel

Die Pipeline führt die drei Quellen in eine zentrale MongoDB-Atlas-Collection `games` zusammen; darauf sitzen Verarbeitung (pandas, PySpark für die Skalierungsstudie), Modelle (Random Forest bzw. XGBoost für Einzelspiele, Markov/Monte-Carlo für Serien) und als Endprodukt die Serien-Prognose. Der Fluss entspricht dem hinteren Teil der AWS-Referenzarchitektur aus Kapitel 2.3: Import-Adapter statt Kinesis, MongoDB Atlas statt S3, scikit-learn statt SageMaker.

Getragen wird die Architektur von drei Säulen, die zugleich die Gliederung dieses Kapitels sind: **Resilienz** (4.3), **Schema-Flexibilität** (4.4) und **Skalierbarkeit** (4.5). Vorab das einheitliche Schema, auf dem alles aufsetzt (4.2).

## 4.2 Das einheitliche Dokumentschema

Das Ausgangsproblem in einem Satz: Drei Quellen beschreiben dasselbe NBA-Spiel auf drei völlig verschiedene Arten — Walsh als eine breite Tabellenzeile, Moore als zwei schmale Zeilen, nba_api als verschachteltes JSON-Objekt — und gesucht ist eine gemeinsame Form, mit der der Rest der Pipeline arbeiten kann, ohne von den Quellformaten zu wissen.

Für die Speicherung solcher heterogener Daten gibt es zwei Grundphilosophien: Ein **Data Warehouse** normalisiert alle Daten vorab in ein starres, einheitliches Zielmodell (Inmon, 2005); ein **Data Lake** lässt die Rohdaten unverändert nebeneinander koexistieren und vereinheitlicht nur so viel wie nötig (Begriff nach Dixon, 2010). Meine Speicherschicht folgt dem Data-Lake-Muster: Die Quellen liegen gemeinsam in einer Collection, unterscheidbar über ein `source`-Feld, und die Provenance — also die Information, aus welcher Quelle jeder Datensatz stammt — bleibt vollständig erhalten. Jedes Spiel wird zu einem Dokument mit identischen Top-Level-Feldern, unabhängig davon, wie die Quelle es nativ strukturiert. So sieht ein echtes Dokument aus der Collection aus — Finals-Spiel 1 der Saison 2025-26, importiert aus der Moore-Quelle (gekürzt):

```json
{
  "_id": "kaggle_moore__0042500401",
  "game_id": "0042500401",
  "date": "2026-06-03",
  "season": "2025-26",
  "home_team": "SAS",
  "away_team": "NYK",
  "home_score": 95,
  "away_score": 105,
  "source": "kaggle_moore",
  "ingested_at": "…",
  "team_box": { "home": { "fgm": …, "fga": …, "reb": …, … },
                "away": { … } }
}
```

Ein nba_api-Dokument trägt exakt dieselben Top-Level-Felder, nur liegt sein Detailteil als verschachtelter `box_score` (Team- und Spielerstatistiken) vor statt als `team_box`. Diese quellspezifischen Substrukturen bleiben bewusst getrennt benannt, damit nachgelagerter Code nie über die Herkunft getäuscht wird.

Zwei Konstruktionsdetails machen dieses Schema tragfähig. **Erstens der zusammengesetzte Primärschlüssel:** Die `_id` ist eine Komposition aus Quelle und Spiel-ID (siehe `schema.py`, Docstring gekürzt):

```python
def make_composite_id(source: str, game_id: str) -> str:
    if source not in VALID_SOURCES:
        raise ValueError(f"Unknown source {source!r}; valid: {VALID_SOURCES}")
    return f"{source}__{game_id}"
```

Aus `("kaggle_moore", "0042500401")` wird `"kaggle_moore__0042500401"`. Das erlaubt etwas, das beim ersten Lesen wie ein Fehler wirkt, in Wahrheit aber Absicht ist: **Dasselbe Spiel darf zweimal in der Collection liegen — einmal pro Quelle.** Läge pro Spiel nur ein Dokument da, könnte ich nie prüfen, ob zwei Quellen dasselbe behaupten; erst die Doppelablage macht den Cross-Source-Vergleich aus Kapitel 4.4 möglich (0/330 Abweichungen). Gleichzeitig erzwingt MongoDBs Eindeutigkeits-Regel auf `_id`, dass ein wiederholter Import aus *derselben* Quelle strukturell kein Duplikat erzeugen kann.

**Zweitens ein einziger Konstruktionspfad:** Alle Importe bauen ihre Dokumente über dieselbe Funktion `build_unified_document()` (siehe `schema.py`, gekürzt):

```python
doc: dict[str, Any] = {
    "_id": make_composite_id(source, game_id),
    "game_id": game_id,
    "date": date,
    "season": season,
    "home_team": home_team,
    "away_team": away_team,
    "home_score": home_score,
    "away_score": away_score,
    "source": source,
    "ingested_at": datetime.utcnow(),
}
if box_score is not None:
    doc["box_score"] = box_score
```

Die Funktion validiert die Pflichtfelder und stempelt den Import-Zeitpunkt — egal, aus welcher Quelle ein Dokument kommt, es entsteht durch denselben Code. Damit kann kein Adapter „sein eigenes“ Schema erfinden.

## 4.3 Säule 1: Resilienz

Die Resilienz-Säule beantwortet die Frage: Was passiert, wenn die Quelle sich wehrt? Bei nba_api ist das keine theoretische Frage: Die API ist inoffiziell dokumentiert, aggressiv ratenlimitiert und quittiert zu dichte Anfragen nicht mit einem sauberen HTTP-429-Fehler, sondern mit einem Soft-Ban — der Server antwortet schlicht gar nicht mehr, jede Anfrage läuft in einen Timeout. Genau das ist mir am 17.05.2026 passiert. Die Pipeline begegnet dem mit drei Schutzebenen, die drei Alltagsfragen beantworten.

**Ebene 1 — was tun, wenn die Quelle nicht antwortet? Automatisch wiederholen, aber höflich.** Fehlgeschlagene Anfragen werden mit exponentiell wachsendem Abstand wiederholt, und auf jede Wartezeit kommt ein Jitter — eine kleine Zufallsstreuung, damit nicht viele Clients nach einer globalen Störung im Gleichtakt wieder anklopfen (siehe `fetch_boxscores.py`):

```python
_ids_retry = retry(
    retry=retry_if_exception_type(_RETRY_EXCEPTIONS),
    wait=wait_random_exponential(multiplier=2, min=10, max=180),
    stop=stop_after_attempt(5),
    before_sleep=_on_retry,
    reraise=True,
)
```

Die Tenacity-Konfiguration wiederholt nur bei Netzwerk-Ausnahmen, wartet zwischen 10 und 180 Sekunden und gibt nach fünf Versuchen kontrolliert auf, statt die Pipeline abstürzen zu lassen. Ergänzend arbeitet der Fetcher serverschonend: variable Wartezeit zwischen regulären Anfragen (1,5–3,5 s, nachdem ein starrer 0,6-s-Takt den ersten Soft-Ban provoziert hatte) und eine Salami-Taktik — statt einer großen Saison-Abfrage 60 kleine Anfragen pro Saison (30 Teams × 2 Saisonphasen), damit ein einzelner Fehlschlag billig wiederholbar ist statt eines teuren Totalverlusts.

**Ebene 2 — was, wenn man durch das Wiederholen dieselben Daten doppelt schreibt? Upserts statt blinder Inserts.** Ein Upsert ist ein Datenbank-Schreibvorgang, der einen vorhandenen Eintrag aktualisiert, statt ihn ein zweites Mal anzulegen. Die Pipeline schreibt ausschließlich so, mit dem zusammengesetzten Primärschlüssel als Anker (siehe `fetch_boxscores.py`):

```python
buffer.append(UpdateOne({"_id": unified["_id"]}, {"$set": unified}, upsert=True))
...
result = collection.bulk_write(buffer, ordered=False)
```

Die Konsequenz: Ein mehrfach ausgeführter oder nach Abbruch neu gestarteter Lauf konvergiert gegen denselben Datenbestand — genau die Idempotenz aus Kapitel 3.2, hier auf Datenbankebene. `ordered=False` sorgt zusätzlich dafür, dass ein einzelner fehlerhafter Datensatz nicht den ganzen Batch mitreißt.

**Ebene 3 — und woher weiß man hinterher, was schiefging? Jeder Versuch hinterlässt eine Spur.** Jeder Anfrageversuch (Erfolg, Wiederholung, endgültiger Fehlschlag) wird als Dokument in eine eigene Collection `api_call_log` geschrieben — mit einem entscheidenden Designdetail (siehe `api_call_log.py`):

```python
try:
    get_database(DB_NAME)[COLLECTION_NAME].insert_one(doc)
except pymongo.errors.PyMongoError as e:
    # Resilience-log failure must not break the main pipeline
    logger.warning("api_call_log insert failed: %s", e)
```

Das Logging ist fire-and-forget: Ein kaputtes Log darf niemals die Datenpipeline brechen — die Beobachtung ist der Pipeline untergeordnet, nicht umgekehrt.

**Der empirische Beleg: der Soft-Ban vom 17.05.2026.** Die Kernaussage vorweg: Die Trace-Daten beweisen, dass die Gegenstelle pauschal schwieg — und dass die Pipeline damit kontrolliert umging, statt abzustürzen. Der Beleg (`reports/resilience_log_data.md`): Binnen 15 Minuten liefen 24 Trace-Dokumente auf, 20 Wiederholungs-Ereignisse und 4 endgültige Fehlschläge, ausnahmslos Timeouts — kein einziger HTTP-429 in sämtlichen Logfiles, der Ban kündigt sich also nicht als Fehlermeldung an. Die Wiederholungszähler waren perfekt gleichverteilt (je fünfmal Versuch 1, 2, 3, 4): Kein einziger Call kam durch, jeder lief die maximale Kette ab — bei einem gewöhnlichen Netzwacklern wäre die Verteilung schief, weil die meisten Wiederholungen irgendwann durchkommen. Die geloggten Backoff-Zeiten (10,0–15,5 s, Mittel 10,9 s) entsprechen exakt der Konfiguration. Und dank der Drei-Quellen-Architektur war der Ausfall am Ende kein Datenverlust: Die Saison 2025-26 kam anschließend vollständig über Moore herein — strukturelle Redundanz als dritte Schutzebene im weiteren Sinn.

## 4.4 Säule 2: Schema-Flexibilität

Die zweite Säule beantwortet die Frage: Wie kommen drei strukturell inkompatible Quellformate verlustfrei in das eine Schema aus 4.2? Das Dokumentmodell von MongoDB macht die Vereinheitlichung möglich, aber nicht automatisch — die eigentliche Arbeit steckt in drei **Adaptern**: je Quelle ein Übersetzungsmodul, das ausschließlich diese eine Quelle kennt und ihre Eigenheiten in das Zielschema übersetzt. Data Lake heißt eben nicht „kein Aufwand“, sondern „Aufwand lokal in den Adaptern gekapselt“. Die Übersicht (Feldnamen aus dem Repo):

| Quelle | Ausgangsstruktur | Adapter · zentrale Schritte | Ergebnis im `games`-Dokument |
|---|---|---|---|
| Walsh | SQLite-Tabelle `game`, **wide**: eine Zeile pro Spiel (`team_abbreviation_home`, `pts_home`, `pts_away`, …) | `import_from_kaggle.py`: Spalten-Resolver über Kandidatenlisten (`COLUMN_MAP`); 14 Box-Zählwerte aus `{stat}_home/_away` | Top-Level-Felder + `team_box.home/away`; `_id = "kaggle_historic__{game_id}"` |
| Moore | CSV `TeamStatistics.csv`, **long**: zwei Zeilen pro Spiel (`home`-Flag), Teams als numerische `teamId`, `gameId` als Integer | `import_from_moore.py`: Zeilen-Pairing pro Spiel; `zfill(10)`; `teamId`→Kürzel via `TeamHistories.csv` (inkl. `SAN`→`SAS`); `BOX_MAP` | Top-Level-Felder + `team_box.home/away`; `_id = "kaggle_moore__{gid}"` |
| nba_api | JSON, **verschachtelt**: `BoxScoreTraditionalV2` mit Listen `team_stats` / `player_stats` | `fetch_boxscores.py`: Heim/Auswärts aus den zwei `team_stats`-Zeilen; Saison aus der `game_id` decodiert | Top-Level-Felder + eingebettetes `box_score`; `_id = "nba_api__{game_id}"` |

Table: Tabelle 2: Drei Quellformate und ihre Adapter-Schritte ins einheitliche `games`-Schema

Was „long nach unified“ konkret bedeutet, zeigt das Beispiel-Dokument aus Kapitel 4.2: Im Moore-CSV existiert Finals-Spiel 1 als **zwei** Zeilen — eine für San Antonio (`home = 1`, `teamScore = 95`), eine für New York (`home = 0`, `teamScore = 105`), beide mit derselben `gameId` und den Team-Statistiken ihrer jeweiligen Seite. Der Adapter sammelt die beiden Zeilen, erkennt die Heim/Auswärts-Rollen am Flag und faltet sie zu **einem** Dokument mit `home_team`/`away_team`, `home_score`/`away_score` und `team_box.home`/`team_box.away` zusammen. Bei Walsh läuft es umgekehrt: Dort steht dasselbe Spiel bereits als eine Zeile, aber mit anderen Spaltennamen (`pts_home` statt `teamScore` usw.) — hier übersetzt der Adapter nicht die Struktur, sondern die Benennung. Dafür nutzt er Kandidatenlisten statt fest verdrahteter Namen (siehe `import_from_kaggle.py`):

```python
COLUMN_MAP: dict[str, tuple[str, ...]] = {
    "game_id": ("game_id", "gameid"),
    "date": ("game_date", "date"),
    "home_team": ("team_abbreviation_home", "home_team_abbreviation", "home_team"),
    "away_team": ("team_abbreviation_away", "away_team_abbreviation", "away_team"),
    "home_score": ("pts_home", "home_score", "home_pts"),
    "away_score": ("pts_away", "away_score", "away_pts"),
}
```

Pro Zielfeld wird der erste passende Quellspaltenname genommen — benennt die Quelle eine Spalte um, reicht oft ein Eintrag in dieser Liste, manchmal gar keiner. Dieses Detail wird in Kapitel 8.4 noch wichtig.

Der tückischste Adapter-Schritt verdient einen genaueren Blick — die Spieltyp-Filterung bei Moore: Das Textfeld `gameType` etikettiert die Gruppenspiele des In-Season-Turniers („NBA Cup“) als eigene Kategorie, obwohl sie sportlich Regular-Season-Spiele sind; nach Label gefiltert hätten in 2023-24 genau 66 Spiele gefehlt. Stattdessen filtere ich über den Typ-Code in der Spiel-ID selbst — die dritte Ziffer der normalisierten ID (`2` = Regular Season, `4` = Playoffs), dieselbe Konvention wie bei Walsh und nba_api (siehe `import_from_moore.py`):

```python
chunk["gid"] = chunk["gameId"].map(_normalise_game_id)
chunk = chunk[chunk["gid"].str[2].isin(KEEP_TYPE_CODES)]  # {"2", "4"}
chunk["d"] = pd.to_datetime(chunk["gameDate"], errors="coerce")
chunk = chunk[chunk["d"].notna()]
chunk = chunk[chunk["d"].map(_season_from_date) >= min_season]
```

Der Ausschnitt zeigt zugleich die Scope-Abgrenzung: Moore wird erst ab Saison 2023-24 importiert, weil Walsh alles davor abdeckt — die Quellen sind im Importfenster kollisionsfrei und zeitlich komplementär.

**Empirische Validierung: das 0/330-Konsistenz-Gate.** Die Kernaussage vorweg: Zwei unabhängig gepflegte, strukturell völlig verschiedene Quellen bestätigen einander auf jedem einzelnen verglichenen Feld — auf der geprüften Stichprobe wird die Vereinheitlichung damit exakt bestätigt. Der Beleg: Vor dem Moore-Import zog ein Prüfskript (`scripts/check_moore_walsh_consistency.py`) Spiele, die in beiden Kaggle-Quellen vorliegen (Überlappungsfenster 2020-21 bis 2022-23), und verglich pro Spiel Datum, Teams, Endstände sowie 14 Box-Zählwerte pro Seite — bei 10 Stichprobenspielen 330 Felder auf exakte Gleichheit; eine einzige Score-Diskrepanz oder mehr als 5 % abweichende Felder hätten den Import gestoppt. Ergebnis: **0 von 330 Feldern wichen ab.** Das Gate lief anschließend als Spot-Check (5 Spiele, 165 Felder) bei jedem Moore-Refresh erneut, stets mit 0 Abweichungen — kumuliert über alle dokumentierten Läufe sind das rund 990 verglichene Felder ohne eine einzige Differenz. Zur ehrlichen Einordnung: Geprüft wurde eine Stichprobe, nicht alle 65 000 Spiele. Das Gate sollte vor dem Import klären, ob die Quellen zusammenpassen, und hätte bei der ersten Score-Abweichung gestoppt — für diese Aufgabe ist es gemacht, ein flächendeckendes Audit ersetzt es nicht. Schema-Flexibilität heißt in dieser Arbeit deshalb beides: Formate aufnehmen *und* ihre Konsistenz stichprobenhaft nachweisen.

## 4.5 Säule 3: Skalierbarkeit

Die dritte Säule beantwortet die Frage: Ab wann lohnt sich verteilte Verarbeitung? Die Reflexantwort — „nimm Spark, ist ja Big Data“ — wollte ich nicht übernehmen, sondern messen. Die beiden Befunde vorweg, der Rest dieses Abschnitts belegt sie:

1. **pandas gewinnt bis zur vollen Datenmenge.** Erst bei rund 13,6 Mio. Zeilen überholt Sparks reine Rechenzeit die von pandas.
2. **Rechnet man Sparks einmaligen Session-Start (~2,2 s) ein, gewinnt pandas im gesamten getesteten Bereich.** Für dieses Projekt ist pandas damit die richtige Wahl — gemessen, nicht vermutet; PySpark bleibt die belegte Reserve für den Fall, dass Datenmenge oder Betriebsmodus sich ändern.

**Design der Studie.** Datengrundlage ist das Play-by-Play-Ereignislog aus der Kaggle-SQLite-Datenbank mit **13 592 899 Zeilen** — bewusst nicht die `games`-Collection (66k Zeilen passen komplett in den CPU-Cache; pandas würde jede Zelle gewinnen, die Engine-Frage würde nie real) und bewusst nicht MongoDB (der Atlas Free Tier mit 512 MB kann das Volumen nicht halten). Die Studie liest vormaterialisierte Parquet-Subsets (`prepare_subsets.py`), sodass die Messung die Rechenzeit der Engines erfasst, nicht die Lesekosten — der Crossover ist damit *echt*, ohne synthetisches Aufblasen. Gemessen wird auf beiden Engines dieselbe Auswertung: eine Aggregation pro Spiel, bei der die Daten zwischen den Rechenkernen umverteilt werden müssen — genau die Arbeitslast, für die Spark gebaut ist (siehe `benchmark.py`):

```python
result = df.groupby("game_id").agg(
    event_count=("eventmsgtype", "size"),
    n_event_types=("eventmsgtype", "nunique"),
    max_period=("period", "max"),
)
```

Damit einzelne Ausreißer die Messung nicht verzerren, läuft jede Zelle mehrfach — ein Aufwärmlauf wird verworfen (er absorbiert Einmalkosten wie das Füllen des Dateisystem-Caches), aus drei gewerteten Läufen zählt der Median (siehe `benchmark.py`):

```python
def timed_median(fn, *args, warmup=WARMUP_RUNS, repeats=DEFAULT_REPEATS):
    for _ in range(warmup):
        fn(*args)
    reps = [time_call(fn, *args)[0] for _ in range(repeats)]
    return statistics.median(reps), reps
```

Sechs Subset-Größen (1k / 10k / 100k / 1M / 5M / 13,6M Zeilen); Spark läuft im Local Mode, denn es geht um die Frage, wie die *Engine* mit wachsender Datenmenge umgeht, nicht um Durchsatz über mehrere Maschinen. Damit die Messung nachvollziehbar bleibt, sind alle Rahmenbedingungen im Benchmark-JSON festgehalten: 8 CPU-Kerne, Spark 4.0.2 und sämtliche Einzelläufe (die drei Wiederholungen streuen durchweg kaum). Ein Detail ist bewusst gesetzt: Spark zerlegt Zwischenergebnisse standardmäßig in 200 Teilpakete (sogenannte Shuffle-Partitionen) — bei kleinen Datenmengen erzeugt das fast nur Verwaltungsaufwand und würde Spark unfair ausbremsen. Die Studie nutzt deshalb 16 Teilpakete, etwa das Doppelte der Kernzahl. Für Spark werden zwei Zeiten ausgewiesen: die reine Rechenzeit („nur Compute“, Session läuft schon) und dieselbe Rechnung plus den einmaligen Start der Spark-Session — dieser Unterschied entscheidet am Ende die Praxisfrage.

**Die Messwerte als Beleg** (Median in Sekunden; Rohdaten in `data/processed/scaling_benchmark.json`):

| Zeilen | pandas | Spark (nur Compute) | Spark (inkl. Session-Start) |
|---|---|---|---|
| 1 000 | 0,002 | 0,126 | 2,33 |
| 10 000 | 0,003 | 0,107 | 2,31 |
| 100 000 | 0,006 | 0,094 | 2,29 |
| 1 000 000 | 0,045 | 0,121 | 2,32 |
| 5 000 000 | 0,188 | 0,233 | 2,43 |
| 13 592 899 | 0,600 | 0,344 | 2,54 |

Table: Tabelle 3: Skalierungsstudie — Median-Laufzeiten in Sekunden, pandas vs. PySpark

![Abbildung 1: Skalierungsstudie pandas vs. PySpark auf dem Play-by-Play-Log (beide Achsen logarithmisch). Der Compute-Crossover liegt bei N ≈ 13,6 Mio. Zeilen; die gestrichelte Linie (Spark inkl. Session-Start) liegt im gesamten Messbereich über pandas. Eigene Messung, erzeugt mit `src/scaling/plot_scaling.py`.](img/scaling_benchmark.png)

Abbildung 1 zeigt dieselben Messwerte als Liniendiagramm, und man sieht beide Befunde direkt: pandas wächst mit der Datenmenge annähernd linear-steil, Sparks Rechenzeit bleibt dank Parallelität fast flach — die Kurven kreuzen sich bei der vollen Tabelle (0,600 s vs. 0,344 s). Und die dritte Spalte liegt durchgehend über der pandas-Spalte: Der fixe Session-Start dominiert jeden Einzellauf. Die Engine-Wahl hängt also an Volumen *und* Betriebsmodus: In einem langlebigen Service, der die Session einmal startet und viele Jobs abarbeitet, amortisiert sich der Start und der Compute-Crossover zählt; im Einzellauf-Batchjob — dem Modus dieses Projekts — gewinnt pandas bis weit über die reale Datenmenge hinaus. Ein reproduzierbarkeitsrelevanter Nebenbefund: Spark 4.0.2 läuft nicht auf dem System-Java 25; die Studie fixiert `JAVA_HOME` prozesslokal auf Java 21 LTS (dokumentiert in `docs/spark_setup.md`).


# 5 Das Vorhersagemodell

## 5.1 Rolle und Einordnung

Bevor Zahlen fallen, die Rahmenklarstellung, die auch im Vortrag der zentrale Übergang war: Wenn die Pipeline strukturell sauber ist, dann muss sie ein Machine-Learning-Modell tragen können — das ist der Prüfstein. Das Modell ist damit **Validierungswerkzeug, nicht Hauptbeitrag**. Es soll nicht beweisen, dass ich Spielausgänge treffsicher vorhersagen kann, sondern dass die Kette von der Datenaufnahme bis zur Prognose Ende-zu-Ende konsistent funktioniert. Diese Rollenzuweisung wurde vor der Live-Validierung festgelegt (Kapitel 3.3) und bestimmt die folgenden Designentscheidungen: konservative Hyperparameter, bewusst begrenzte Feature-Tiefe, keine Optimierungsschleifen auf die Testmetrik.

## 5.2 Datenbasis und Trainingsuniversum

Trainiert wird ausschließlich auf der Walsh-Quelle (`source == "kaggle_historic"`), gefiltert auf Regular-Season-Spiele (Spiel-ID-Präfix `002`) ab der Saison **2004-05**. Der Cutoff ist datengetrieben, nicht willkürlich: Ab 2004-05 spielt die Liga mit 30 Teams in stabiler Struktur, und die 14 Box-Zählwerte sind in der Quelle ab dieser Saison zu 100 % vollständig, während frühere Saisons 15–29 % Lücken aufweisen (`reports/phase_findings.md`).

Die bewusste **Quellen-Asymmetrie zwischen Training und Inferenz** ist eine der wichtigsten Architekturentscheidungen. Das Problem in Alltagssprache: Das Modell soll fix und reproduzierbar bleiben — aber eine Prognose für 2026 aus Team-Form von April 2023 wäre wertlos, denn dort endet Walsh. Die Lösung: Das Training liest nur Walsh, die Inferenz (also die spätere Anwendung des fertigen Modells auf ein konkretes Spiel) liest zusätzlich Moore (siehe `predict_score_based.py`):

```python
# Inference reads BOTH historic Kaggle sources: Walsh (kaggle_historic, ≤2022-23)
# and Moore (kaggle_moore, 2023-24+, incl. the live season). ...
# Training stays kaggle_historic-only — that filter lives in
# preprocess_score_based.py, not here — so widening the *inference* universe
# never leaks into the trained model.
INFERENCE_SOURCES = (SOURCE_KAGGLE, SOURCE_MOORE)
```

Weil beide Quellen zeitlich komplementär sind und identische Top-Level-Felder tragen, bleibt der Feature-Code byte-identisch — nur die *Aktualität* der Features verbessert sich, nicht ihre *Form*. nba_api bleibt aus der Inferenz ausgeschlossen (soft-banned und dünn besetzt). Jede Prognose weist über ein Diagnostik-Feld aus, welche Quelle die jüngste Form jedes Teams geliefert hat — Provenance bis in die einzelne Vorhersage.

## 5.3 Features und Leck-Freiheit

Der kritischste Aspekt jeder Sportvorhersage lässt sich in einem Bild fassen: **Ein Feature darf nichts über das Spiel wissen, das es vorhersagen soll — sonst schaut das Modell in die Zukunft.** Genau das ist Datenleckage (Leakage): Trainingsdaten enthalten Informationen, die zum Vorhersagezeitpunkt real nicht verfügbar gewesen wären (Kaufman, Rosset & Perlich, 2012). Ein Modell mit Leckage sieht in der Evaluation brillant aus und versagt in der Realität — es hat ja mit Wissen „gewettet“, das es nie hätte haben dürfen.

Die **18 Features** des Modells sind deshalb sämtlich aus *vergangenen* Spielen abgeleitet und lassen sich in vier Familien gruppieren (bewusst keine Einzelvorstellung — es zählt das Prinzip, nicht die Liste): **Form** (rollierende Siegquote und Punktedifferenz über die letzten 5 bzw. 10 Spiele), **Scoring** (rollierend erzielte und zugelassene Punkte über 10 Spiele), **Spielplan-Kontext** (Ruhetage seit dem letzten Spiel, Saisonphase) und **Duell-Historie** (Head-to-Head-Siegquote der Paarung samt Stichprobengröße). Alles je Team, getrennt nach `home_`/`away_`-Spalten — darin steckt der Heimvorteil implizit. Spieler-Ebene (Verletzungen, Star-Ausfälle, Aufstellungen) fließt bewusst nicht ein — eine Scope-Entscheidung, die später die wichtigste Erklärungslinie für den Fehlschlag wird (Kapitel 9).

Die technische Absicherung gegen Leckage sitzt im Kern der Feature-Berechnung (siehe `score_based.py`):

```python
def _rolling_mean(window: int):
    return lambda s: s.shift(1).rolling(window, min_periods=1).mean()

for w in windows:
    team_log[f"rolling_win_rate_{w}"] = grouped["won"].transform(_rolling_mean(w))
    team_log[f"rolling_point_diff_{w}"] = grouped["point_diff"].transform(_rolling_mean(w))
```

Das `shift(1)` versetzt jede Zeitreihe um ein Spiel: Die Kennzahlen, die ein Spiel beschreiben, werden ausschließlich aus den Spielen *davor* berechnet — das aktuelle Ergebnis kann nie in seine eigenen Features einfließen. Das `transform` auf der Gruppierung pro Team verhindert ein subtileres Leck: Ohne die Gruppen-Scopes würde das rollierende Fenster über Teamgrenzen hinweglaufen und etwa das erste Saisonspiel eines Teams mit den Werten eines anderen füttern. Nach demselben Prinzip arbeitet die Duell-Historie: Für jedes Spiel wird erst in der bisherigen Historie nachgeschlagen, und erst danach wird das Spiel selbst der Historie hinzugefügt — das aktuelle Spiel sieht sich nie selbst.

## 5.4 Modellwahl, Split und Ergebnisse

**Was ist ein Random Forest?** Die Erklärung aus dem Vortrag, weil sie das Modell entmystifiziert: Ein einzelner Entscheidungsbaum stellt eine Kette von Ja-/Nein-Fragen an die Features — „Hatte das Heimteam mindestens zwei Tage Pause? Wenn ja: Ist seine Form der letzten fünf Spiele gut? Wenn nein: Wie groß ist die durchschnittliche Punktedifferenz?“ — und landet am Ende bei einer Gewinnwahrscheinlichkeit. Ein einzelner Baum ist dabei launisch: Er hängt stark davon ab, welche Fragen er zufällig zuerst stellt. Ein **Random Forest** lässt deshalb viele solcher Bäume (hier: 200) auf leicht unterschiedlichen Datenausschnitten wachsen und **abstimmen** — das Mittel ihrer Antworten ist die Prognose.

**Warum dieses Verfahren?** Der naheliegende Standard für Ja/Nein-Vorhersagen wäre die logistische Regression — sie unterstellt aber, dass jedes Feature unabhängig und linear auf das Ergebnis wirkt. Basketball-Form funktioniert nicht so: Zwei Tage Pause bedeuten etwas anderes für ein formstarkes als für ein müdes, formschwaches Team. Solche Wechselwirkungen lernt ein Random Forest über seine Fragenketten automatisch, bleibt über Feature-Importances interpretierbar und ist als etabliertes Verfahren gut zu kommunizieren — für ein Validierungswerkzeug das richtige Profil. Die tatsächliche Konfiguration ist bewusst konservativ (siehe `train_score_based.py`):

```python
RandomForestClassifier(
    n_estimators=200,
    max_depth=6,
    min_samples_leaf=5,
    random_state=42,
    n_jobs=-1,
),
```

Flache Bäume (`max_depth=6`) und Mindestgrößen pro Blatt (`min_samples_leaf=5`) begrenzen, wie detailliert sich das Modell in die Trainingsdaten hineinsteigern kann: Underfitting — ein zu simples Modell — ist hier der akzeptable Fehler-Modus, Overfitting nicht.

**Chronologischer Split statt Zufallssplit.** Ein zufälliger Train/Test-Split würde Zukunftsspiele ins Training mischen — die zweite große Leckage-Falle. Stattdessen wird streng entlang der Zeitachse geteilt (siehe `train_score_based.py`):

```python
TRAIN_SEASONS_THROUGH = 2020  # i.e. through season 2020-21
VAL_SEASON_START = 2021       # 2021-22
TEST_SEASON_START = 2022      # 2022-23
...
train = df[df["season_start_year"] <= TRAIN_SEASONS_THROUGH]
val = df[df["season_start_year"] == VAL_SEASON_START]
test = df[df["season_start_year"] == TEST_SEASON_START]
```

Trainiert wird auf 2004-05 bis 2020-21, validiert auf 2021-22, getestet auf 2022-23 als Holdout — einem Datenabschnitt, der im Training bewusst zurückgehalten und nur zum abschließenden Testen benutzt wird. Das Modell sieht im Training zu keinem Zeitpunkt Informationen aus seiner Evaluationszukunft.

**Die Messlatte zuerst: 58 %, nicht 50 %.** Eine Baseline ist die einfachste sinnvolle Vergleichsstrategie, die ein Modell schlagen muss, um überhaupt einen Mehrwert zu haben. Beim Münzwurf läge sie bei 50 % — aber das wäre hier die falsche Messlatte: Das Heimteam gewinnt in der NBA historisch rund 58 % der Spiele, also erreicht schon die triviale Strategie „tippe immer das Heimteam“ etwa 58 % Trefferquote, ganz ohne Modell. An dieser Heim-Baseline muss sich das Modell messen.

**Ergebnisse auf dem Holdout 2022-23.** Der Random Forest erreicht eine **AUC von 0,622** — die AUC ist ein Gütemaß zwischen 0,5 und 1 dafür, wie zuverlässig das Modell Sieger von Verlierern trennt; 0,5 wäre Münzwurf, 1 wäre perfekt — bei einer Accuracy (Trefferquote) von 0,610. Das Modell schlägt die Heim-Baseline damit um wenige Prozentpunkte — ein für rein score-basierte Modelle ohne Spieler- und Marktinformation plausibler Bereich; dass mehr Box-Score-Detail die Trennschärfe nicht hebt, bestätigt diese Einordnung projektintern (Kapitel 5.5). Ein deutlich höherer Wert hätte eher Leckage-Fragen aufgeworfen als Freude ausgelöst.

Der Vergleich mit XGBoost (identischer Split, identische Features) lieferte den interessanteren Befund als die AUC selbst — **gleiche Trennschärfe, verschiedener Charakter:**

| Metrik | Random Forest | XGBoost |
|---|---|---|
| AUC (Test) | 0,622 | 0,621 |
| Accuracy (Test) | 0,610 | 0,591 |
| Home-Bias (Prozentpunkte über realer Heimsiegrate) | **+13,5** | +2,2 |

Table: Tabelle 4: Random Forest vs. XGBoost auf dem Holdout 2022-23

![Abbildung 2: ROC-Kurven auf dem Holdout 2022-23 — Random Forest (AUC 0,622) und XGBoost (AUC 0,621) sind praktisch deckungsgleich; die Diagonale entspricht dem Münzwurf. Erzeugt mit `src/models/train_score_based.py`.](img/roc_curves.png)

Die ROC-Kurven sind praktisch deckungsgleich (Abbildung 2); der Unterschied liegt im systematischen Heim-Bias: Der Random Forest sagt in 71,5 % der Testspiele einen Heimsieg vorher, real gingen 58,0 % ans Heimteam — ein Überhang von +13,5 Prozentpunkten, das Modell übertreibt den Heimvorteil also deutlich. Der Random Forest blieb trotzdem das Headline-Modell (Interpretierbarkeit; ein Validierungswerkzeug braucht keine zwei Modelle), der Bias wurde **vorab dokumentiert** — diese Zahl wird in Kapitel 7 zur zentralen Erklärungsgröße. XGBoost bleibt als Cross-Check im Repo.

**Und die Kalibrierung?** Kalibrierung beantwortet eine einfache Frage: Wenn das Modell „60 %“ sagt — gewinnt das Heimteam dann auch tatsächlich in rund 60 % dieser Fälle? Weil das Endprodukt der Arbeit eine Wahrscheinlichkeit ist, wurde genau das im Projekt geprüft (Findings-Log vom 17.05.2026): Bis etwa 0,75 passen ausgegebene und tatsächliche Häufigkeit ordentlich zusammen; darüber wird die Datenbasis dünn (weniger als 30 Spiele pro Wahrscheinlichkeits-Gruppe), sodass dort keine belastbare Aussage möglich ist. Ergänzend wurde nach Sicherheitsstufen ausgewertet: Bei seinen selbstbewussten Prognosen (P mehr als 0,25 von 50 % entfernt — nur 5,4 % aller Fälle) trifft das Modell 75,8 % der Spiele; bei den knappen (weniger als 0,10 entfernt) liegt es mit 55,9 % nahe am Münzwurf. Die ausgegebene Sicherheit trägt also echte Information. Der +13,5-pp-Home-Bias ist vor diesem Hintergrund die dokumentierte Kalibrierungsschwäche des Modells: benannt und vermessen, wenn auch ohne formale Kennzahlen wie den Brier-Score (den mittleren Fehler der ausgegebenen Wahrscheinlichkeiten), die als Ausbaustufe sinnvoll wären.

## 5.5 Ein sauberes Negativergebnis: die Four Factors

Nach dem Basismodell habe ich die naheliegende Erweiterung getestet: die „Four Factors“ nach Oliver (2004) — vier Kennzahlen, die Basketball-Erfolg statistisch erklären (effektive Wurfquote, Ballverlust-Rate, Offensiv-Rebound-Rate, Freiwurf-Rate), rollierend über 10 Spiele, je Heim- und Auswärtsteam (18 → 28 Features). Das Ergebnis: **kein messbarer AUC-Lift** (0,6220 → 0,6217), Home-Bias unverändert bis leicht schlechter, alle neuen Features ranken in den Importances weit unten. Die Diagnose ist schlüssig: Die rollierende Punktedifferenz kodiert Schießeffizienz bereits implizit — die Four Factors sind teilweise abgeleitete Größen aus denselben Daten und damit redundant. Wichtig ist der methodische Umgang: Das Negativergebnis war kein Anlass zur nachträglichen Modellanpassung, sondern wurde als vollwertiger Befund dokumentiert. Mehr Features sind nicht automatisch mehr Signal.

# 6 Serien-Prognose: Markov-Rekursion und Monte-Carlo

## 6.1 Vom Spiel zur Serie — als zweite, komponierbare Ebene

Der Kern des Problems in einem Satz: Das Modell liefert die Gewinnwahrscheinlichkeit für **ein** Spiel — gefragt ist aber die Wahrscheinlichkeit, eine ganze **Best-of-Seven-Serie** zu gewinnen, und dafür braucht es eine zweite Rechenebene. Eine NBA-Finalserie folgt dem Heimrecht-Muster 2-2-1-1-1: Der höhere Seed (das besser platzierte Team) hat Heimrecht in den Spielen 1, 2, 5 und 7, der Gegner in 3, 4 und 6.

Die Serien-Prognose (`series_predictor.py`) setzt als **zweite Ebene auf den unveränderten Game-Predictor** auf: Sie ruft `predict_matchup` genau zweimal auf — einmal pro Spielort — und erhält die beiden einzigen Größen, die sie braucht: `p_home` (Seed gewinnt zu Hause) und `p_away` (Seed gewinnt auswärts). Warum genügen zwei Zahlen für eine Serie von bis zu sieben Spielen? Weil die Team-Form eingefroren ist (Kapitel 3.3 und 5.2): Das Modell sieht beide Teams in jedem Spiel der Serie mit derselben End-of-Regular-Season-Form, also kann sich die Spielwahrscheinlichkeit innerhalb der Serie nur durch eines ändern — den Austragungsort. Für die Finals 2026 (San Antonio als höherer Seed gegen New York): `p_home = 0,6456` und `p_away = 1 − 0,5496 = 0,4504` — die eingefrorenen Werte des 02.06.-Snapshots. Kein neues Feature-Rechnen, kein Re-Training — diese Komponierbarkeit ist selbst ein Architektur-Beleg: Auf die Pipeline-Ausgabe lässt sich eine neue Analyseebene setzen, ohne die darunterliegende anzufassen.

## 6.2 Weg 1: die analytische Markov-Rekursion

Der primäre Rechenweg ist exakt: eine Rekursion über den Serien-Zustand (Siege Seed, Siege Gegner). „Markov“ heißt hier nur: Für den nächsten Schritt zählt ausschließlich der aktuelle Serienstand, nicht der Weg dorthin. Der Kern ist kompakt (siehe `series_predictor.py`):

```python
def f(ws: int, wo: int) -> float:
    if ws == WINS_NEEDED:
        return 1.0
    if wo == WINS_NEEDED:
        return 0.0
    game_number = ws + wo + 1
    p = _game_win_prob_for_seed(game_number, p_home, p_away)
    return p * f(ws + 1, wo) + (1.0 - p) * f(ws, wo + 1)
```

Vom Stand (ws, wo) aus gewinnt der Seed das nächste Spiel mit der ortabhängigen Wahrscheinlichkeit p — die Spielnummer bestimmt über das 2-2-1-1-1-Muster den Ort — und die Serien-Siegwahrscheinlichkeit ist das gewichtete Mittel der beiden möglichen Folgezustände. Mit maximal 2⁷ Pfaden ist das exakt, deterministisch und ohne Zufallszahlen reproduzierbar; als Nebenprodukt fällt die vollständige Verteilung über Seriensieger und Serienlänge ab.

## 6.3 Weg 2: Monte-Carlo — und warum überhaupt zwei Wege

Der zweite Weg beantwortet dieselbe Frage per Zufallsexperiment: die Serie 100.000-mal durchspielen und auszählen, wie oft wer gewinnt. Jedes Spiel wird dabei als Bernoulli-Ziehung simuliert — ein Münzwurf mit einstellbarer Erfolgswahrscheinlichkeit, hier `p_home` oder `p_away` je nach Austragungsort. Die Umsetzung ist vektorisiert: Statt 100.000 einzelner Schleifendurchläufe wird eine Zufallsmatrix für alle Serien gleichzeitig gezogen (siehe `series_predictor.py`, gekürzt):

```python
rng = np.random.default_rng(random_state)
p_per_game = np.array(
    [_game_win_prob_for_seed(g, p_home, p_away) for g in range(1, 8)]
)
draws = rng.random((n_runs, 7))
seed_wins_game = draws < p_per_game   # (n, 7) bool: did the seed win game g?

seed_cum = np.cumsum(seed_wins_game, axis=1)
other_cum = np.cumsum(~seed_wins_game, axis=1)
decided = (seed_cum >= WINS_NEEDED) | (other_cum >= WINS_NEEDED)
```

Pro simulierter Serie wird das erste Spiel gesucht, in dem eine Seite vier Siege erreicht; der Anteil der Seed-Titel über alle Läufe ist die Serien-Wahrscheinlichkeit (`random_state=42` macht das Experiment reproduzierbar).

Warum der doppelte Aufwand für dieselbe Frage? Zur **gegenseitigen Kontrolle**: Rekursion und Simulation sind zwei unabhängige Implementierungswege mit unterschiedlichen Fehlerquellen — ein Indexfehler im Heimrecht-Muster, eine vertauschte Wahrscheinlichkeit oder eine falsche Abbruchbedingung würde die Ergebnisse auseinandertreiben. Stimmen sie überein, ist ein ganzer Fehlerraum praktisch ausgeschlossen. Das Ergebnis: analytisch 63,6 %, Monte-Carlo 63,7 % (vierstellig: 0,6361 vs. 0,6365) — **Differenz 0,0004**, innerhalb des erwarteten Simulationsrauschens; der Code prüft die Übereinstimmung sogar zur Laufzeit gegen eine Toleranz. Diese Cross-Method-Prüfung ist die dritte Instanz des wiederkehrenden Validierungsmusters der Arbeit (Kapitel 8.2).

## 6.4 Die Prognose

Aus den eingefrorenen Spielwahrscheinlichkeiten ergab sich vor Serienstart: **P(San Antonio gewinnt die Serie) = 63,6 %**, P(New York) = 36,4 %. Der wahrscheinlichste Einzelausgang war „SAS in 7“ — mit allerdings nur 20,1 % Einzelwahrscheinlichkeit bei einer erwarteten Serienlänge von 5,80 Spielen (Abbildung 3). Diese Zahlen trennen sauber, was im Vortrag der Kernpunkt der Folie war: „Serien-Favorit“ ist nicht „sichere Sache“ — 63,6 % Serien-Sieg sind mit hoher Spiel-für-Spiel-Unsicherheit vollständig kompatibel. Getragen wurde der Pick vom Heimvorteil-Prior: San Antonio war in jedem Heimspiel favorisiert (0,646), New York in jedem eigenen (0,550) — und San Antonio hatte vier der maximal sieben Heimspiele.

![Abbildung 3: Serien-Prognose vor den Finals 2026 (eingefrorener Snapshot, Datenstand 30.05.2026): links die Serien-Siegwahrscheinlichkeit, rechts die Längenverteilung gestapelt nach Sieger — kein Einzelausgang erreicht ein Drittel Wahrscheinlichkeit. Erzeugt mit `src/models/plot_series.py`.](img/series_prediction_finals2026.png)

# 7 Live-Validierung und Ergebnisse

## 7.1 Setup: eingefroren, geloggt, dann erst gespielt

Die Live-Validierung folgt dem ADR-Prinzip aus Kapitel 3.3. Chronologie der Finals-Prognose: Datenstand eingefroren am 30.05.2026 (letzter enthaltener Spieltag), Pick berechnet und geloggt am 02.06.2026, Spiel 1 am 03.06.2026. Während der Serie wurde keine Wahrscheinlichkeit neu berechnet; nach jedem Spiel wurde nur das Ergebnis im Logbuch (`reports/live_predictions_2026.md`) nachgetragen und gegen den eingefrorenen Pick gewertet. Zusätzlich existieren zwei formale Picks aus den Western Conference Finals (geloggt am 27.05., vor den Spielen 6 und 7 der Serie San Antonio gegen Oklahoma City). Insgesamt umfasst das Logbuch **sieben formal geloggte, aufgelöste Einzelspiel-Picks**.

## 7.2 Was geschah: die nackte Bilanz

Die Realität: New York gewann die Finals **4:1** — die Serien-Prognose (63,6 % für San Antonio) lag falsch. Der eigentliche Befund der Spiel-für-Spiel-Bilanz ist aber nicht die Trefferquote, sondern ein Muster: **Alle sieben formal geloggten Picks waren Heim-Picks.** Das Modell hat in keinem einzigen Spiel das Auswärtsteam favorisiert — jede P(Heim) liegt über 0,5. Die Tabelle belegt es:

| Spiel | Datum | Heimteam | P(Heim) | Pick | Ergebnis | Pick korrekt? |
|---|---|---|---|---|---|---|
| WCF G6 | 28.05.2026 | SAS | 0,599 | SAS | SAS gewinnt heim | ✓ |
| WCF G7 | 30.05.2026 | OKC | 0,575 | OKC | SAS gewinnt auswärts | ✗ |
| Finals G1 | 03.06.2026 | SAS | 0,6456 | SAS | NYK gewinnt auswärts (105:95) | ✗ |
| Finals G2 | 05.06.2026 | SAS | 0,6456 | SAS | NYK gewinnt auswärts (105:104) | ✗ |
| Finals G3 | 08.06.2026 | NYK | 0,5496 | NYK | SAS gewinnt auswärts (115:111) | ✗ |
| Finals G4 | 10.06.2026 | NYK | 0,5496 | NYK | NYK gewinnt heim (107:106) | ✓ |
| Finals G5 | 13.06.2026 | SAS | 0,6456 | SAS | NYK gewinnt auswärts (94:90) | ✗ |

Table: Tabelle 5: Die sieben formal geloggten Live-Picks und ihre Auflösung

**Trefferquote: 2/7.** Getroffen hat das Modell genau die zwei Spiele, in denen das Heimteam tatsächlich gewann (WCF G6, Finals G4); die fünf Auswärtssiege hat es allesamt verfehlt. Vier der fünf Finals-Spiele gingen an das Auswärtsteam — eine für den Heimvorteil-Prior maximal ungünstige Serie, inklusive zweier Ein-Punkt-Entscheidungen (G2, G4).

Hier ist der +13,5-Prozentpunkte-Home-Bias aus Kapitel 5.4 kein abstrakter Testwert mehr, sondern ein geschlossenes Bild — Abbildung 4 macht es auf einen Blick sichtbar: alle sieben Punkte über der 50-%-Linie, grün nur die zwei Heimsiege. Das auf Regular-Season-Form trainierte Modell, das beide Teams mit identischer eingefrorener Form sieht, kann innerhalb einer Serie nur über das Heimrecht differenzieren — und tippt folglich strukturell das Heimteam. Der Bias ist dabei ein *Prior*, kein durchgängiger Fehler: Er trifft, wenn das Heimteam gewinnt, und verfehlt systematisch die Auswärtssiege. Diese Serie war ein Extremfall des zweiten Musters.

![Abbildung 4: Live-Validierung 2026 — jeder Punkt ein formal geloggter Pick (P(Heimteam gewinnt) auf der y-Achse). Alle sieben Picks liegen über der 50-%-Linie; grün die zwei Treffer (echte Heimsiege), rot die fünf verfehlten Auswärtssiege. Erzeugt mit `src/models/plot_live_validation.py`.](img/live_validation_2026.png)

## 7.3 Der Wahrscheinlichkeitsverlauf: Absturz eines Favoriten

Nach Serienende — und erst dann, ADR-konform — habe ich den bedingten Wahrscheinlichkeitsverlauf rekonstruiert: dieselbe Markov-Rekursion, dieselben eingefrorenen 02.06.-Wahrscheinlichkeiten, nur der Startknoten wandert mit dem realen Serienstand (`conditional_series_win_prob` in `series_predictor.py`, visualisiert durch `plot_series_evolution.py`):

| Zustand | Serienstand (SAS–NYK) | P(SAS gewinnt Serie) |
|---|---|---|
| vor der Serie | 0–0 | **63,6 %** |
| nach G1 (SAS verliert heim) | 0–1 | 43,5 % |
| nach G2 (SAS verliert heim) | 0–2 | 21,9 % |
| nach G3 (SAS gewinnt auswärts) | 1–2 | 38,4 % |
| nach G4 (SAS verliert auswärts) | 1–3 | 18,8 % |
| nach G5 (SAS verliert heim) | 1–4 | 0,0 % — NYK ist Champion |

Table: Tabelle 6: Bedingte Serien-Siegwahrscheinlichkeit entlang des realen Serienverlaufs

Die Pointe: Der einzige Aufwärtsschritt (G3) ist exakt ein Auswärtssieg — also genau der Ereignistyp, den der Home-Court-Prior des Modells strukturell nicht greift. Abbildung 5 macht die dokumentierte Limitation visuell: ein 63,6-%-Favorit, der über die Auswärtssiege fällt, die sein Modell nicht abbilden kann.

![Abbildung 5: Win-Probability-Verlauf über die Finals 2026, retrospektiv aus den eingefrorenen 02.06.-Wahrscheinlichkeiten — nur die Markov-Startposition wandert mit dem realen Serienstand. Der einzige Anstieg (nach G3) ist der SAS-Auswärtssieg. Erzeugt mit `src/models/plot_series_evolution.py`.](img/series_evolution_line_finals2026.png)

## 7.4 Einordnung: Warum der falsche Pick kein Makel ist

Zwei Einschränkungen zuerst, beide ehrlich: n = 7 ist statistisch nicht belastbar — die Live-Validierung ist eine gerichtete Beobachtung, kein Performance-Beweis. Und Sport bleibt Sport: Spiel 4 wurde mit einem Punkt entschieden; solche Momente entstehen aus Druck, Emotion und Zufall und lassen sich nie vollständig in ein Modell übersetzen. Big Data macht den Sport messbar, aber nicht berechenbar.

Entscheidend ist die methodische Lesart des Fehlschlags — und dabei die Präzisierung, was er zeigt und was nicht. Über die Vorhersagegüte sagt er nichts aus, in keine Richtung: Bei sieben Spielen hätte auch ein Treffer sie nicht belegt. Überprüfbar — und damit auch widerlegbar — war etwas anderes: das vorab dokumentierte Fehler*muster*. Der Home-Bias stand **vor** der Serie im Findings-Log (17.05., mit Zahl: +13,5 pp), der Pick wurde **vor** der Serie eingefroren — hätte das Modell Auswärtsteams favorisiert oder wäre es quer zu dieser Diagnose gescheitert, wäre sie widerlegt worden. Eingetreten ist stattdessen exakt das dokumentierte Muster (7/7 Heim-Picks, Scheitern genau an den Auswärtssiegen). Damit belegt die Live-Validierung zweierlei: dass die Pipeline Ende-zu-Ende funktioniert (die Prognose wurde aus frischen Multi-Source-Daten reproduzierbar erzeugt) und dass die Validierungsmethodik scharf genug ist, eine vorab benannte Modellgrenze unter Realbedingungen sichtbar zu machen, statt sie zu verwischen. Genau dafür war das Modell da. Der Wert des Projekts liegt in der Pipeline — der bewusst falsche Finals-Pick ist der Beleg dafür, dass die Validierung funktioniert.


# 8 Methodische Validierung

Dass ein Fehlschlag überhaupt aussagekräftig sein kann, setzt methodische Sauberkeit voraus. Dieses Kapitel bündelt die Vorkehrungen — drei Grundpfeiler, die drei Cross-Validierungs-Patterns und zwei Befunde zur Frage, was passiert, wenn sich die Quellen ändern.

## 8.1 Drei Grundpfeiler

**Keine Datenleckage.** Auf Feature-Ebene durch `shift(1)` und teamgruppierte Rolling-Fenster (Kapitel 5.3), auf Evaluations-Ebene durch den streng chronologischen Split (Kapitel 5.4), auf Prognose-Ebene durch das Einfrieren vor dem Ereignis (Kapitel 3.3). Das Modell konnte zu keinem Zeitpunkt Informationen aus seiner eigenen Zukunft sehen.

**Die richtige Baseline.** 50 % Trefferquote wäre die falsche Messlatte — wer immer das Heimteam tippt, erreicht in der NBA bereits rund 58 %. Das Modell wird deshalb gegen die Heim-Baseline gemessen (AUC 0,622 gegenüber 0,5 Zufall; Accuracy 0,610 gegenüber 0,58) und schlägt beide Referenzen — knapp, aber ehrlich.

**Echter Out-of-Sample-Test.** Über den historischen Holdout (Saison 2022-23) hinaus wurde das Modell gegen die laufenden Finals 2026 getestet — gegen Daten, die zum Trainingszeitpunkt nicht existierten. Erst diese strikte Trennung von Trainings-, Test- und Live-Daten macht ein „falsch“ aussagekräftig statt zufällig.

## 8.2 Das wiederkehrende Muster: drei Cross-Validierungen

Darüber hinaus habe ich die Pipeline an drei Stellen auf demselben Grundgedanken geprüft: **Zwei unabhängige Wege müssen zum selben Ergebnis führen.** Jede Prüfung adressiert eine andere Fehlerquelle:

| Pattern | Was wird verglichen | Ergebnis | Was damit belegt ist |
|---|---|---|---|
| **Cross-Source** | Walsh ↔ Moore: 330 Felder über 10 überlappende Spiele | **0/330 Abweichungen** | Datenquellen konsistent; Schema-Vereinheitlichung korrekt |
| **Cross-Run** | Inferenz-Rekonstruktion ↔ gespeicherte Trainings-Features: Modellwahrscheinlichkeit für 26 Testspiele | **26/26 exakte Treffer**, max. Abweichung 1,1 · 10⁻¹⁶ | Trainings- und Inferenzpfad sind derselbe Code — keine Drift möglich |
| **Cross-Method** | Analytische Markov-Rekursion ↔ Monte-Carlo-Simulation (n = 100.000) | **Differenz 0,0004** | Algorithmische Korrektheit der Serien-Aggregation |

Table: Tabelle 7: Drei unabhängige Cross-Validierungen der Pipeline

Der Cross-Run-Beleg verdient eine Auflösung in drei Fragen, weil er eine Architekturidee validiert. *Was wurde verglichen?* Für 26 Testspiele wurde die Modellwahrscheinlichkeit zweimal berechnet — einmal auf den beim Training gespeicherten Feature-Zeilen, einmal auf Feature-Zeilen, die der Inferenzpfad aus der Datenbank frisch rekonstruiert hat. *Warum ist das nicht trivial?* Weil die Inferenz die Features zu einem völlig anderen Zeitpunkt, auf einem anderen Codepfad-Einstieg und für beliebige Matchups nachbauen muss — die klassische Fehlerquelle wäre, die Feature-Logik dafür ein zweites Mal zu implementieren, mit schleichenden Abweichungen. Genau das vermeidet die Architektur: Der Inferenzpfad hängt eine synthetische Zielspiel-Zeile an die Team-Historien an und ruft exakt dieselbe Funktion `build_score_based_features` auf wie das Training. *Was beweist die Übereinstimmung?* Dass Training und Inferenz nachweislich derselbe Code sind. Der Kern des Beweises (siehe `scripts/validate_inference.py`, gekürzt):

```python
stored_prob = float(
    pipeline.predict_proba(grow[feature_cols].to_frame().T)[0, 1]
)
row, _, _ = build_inference_row(home, away, date=gdate, regular_season_only=True)
infer_prob = float(pipeline.predict_proba(row[feature_cols])[0, 1])

diff = abs(stored_prob - infer_prob)
```

Ergebnis: 26/26 Übereinstimmungen, maximale Differenz 1,1 · 10⁻¹⁶ — das ist die Rechengenauigkeit des Computers, faktisch also exakte Gleichheit. Inferenz ist damit *beweisbar* trainingsidentisch, nicht „nachgebaut und hoffentlich gleich“. Die drei Patterns prüfen unabhängige Achsen — Daten, Code, Algorithmus: Konsistenz wird an jeder kritischen Naht gemessen, nicht angenommen.

## 8.3 Ein ungeplanter vierter Befund: Concept Drift durch stille Quellkorrektur

Concept Drift bezeichnet das Phänomen, dass sich die Datenrealität über die Zeit verändert und gelernte Zusammenhänge dadurch altern (Gama et al., 2014). Die aufschlussreichste Validierungsepisode des Projekts war eine ungeplante, seltene Variante davon: Am 02.06.2026 lieferte die identische Pipeline minimal andere Wahrscheinlichkeiten als am 01.06. (0,638 → 0,6456 bzw. 0,541 → 0,5496) — bei unverändertem Code und Modell. Die Forensik (`reports/phase_findings.md`) schloss die üblichen Verdächtigen systematisch aus — Code- und Modelldateien seit Wochen unverändert, Prognose deterministisch reproduzierbar, Spielanzahl in den Team-Historien identisch, es konnte sich also nur ein *Wert* eines vorhandenen Spiels geändert haben. Der Befund: Der tagesaktuelle Moore-Refresh hatte eine stille, rückwirkende Korrektur historischer Scores durch den Datenanbieter mitgebracht.

Das eigentlich Lehrreiche ist der zweite Teil: Das konkret korrigierte Spiel ist **nachträglich nicht mehr sicher identifizierbar** — der Refresh hatte das Quell-CSV überschrieben, und der Upsert überschreibt den Ingest-Zeitstempel jedes Dokuments bei jedem Lauf (Letzteres wäre rückblickend mit einer Zeile vermeidbar gewesen: MongoDBs `$setOnInsert` erhält den Erst-Import-Stempel). Immerhin ließe sich der Kreis der Verdächtigen eingrenzen — infrage kommen nur Spiele aus den letzten zehn Partien beider Teams —, aber welcher Wert sich konkret geändert hat, lässt sich ohne eine Vorher-Kopie der Daten nicht mehr nachweisen. Zwei dokumentierte Lektionen: Erstens sind externe Datenquellen nicht statisch — retroaktive Korrekturen bereits erhobener Daten sind eine leicht übersehene Drift-Variante (man denkt bei Concept Drift an eine sich ändernde Zukunft, selten an eine sich ändernde Vergangenheit), die selbst ein fixes, deterministisches Modell nicht-reproduzierbar macht, wenn die Quelle unter ihm still korrigiert wird. Zweitens genügt Code- und Modellversionierung nicht: Reproduzierbarkeit erfordert Versionierung des Quell-*Inhalts* (Content-Hashing pro Refresh — als Future Work festgehalten, Kapitel 10.2). Für die Live-Validierung blieb der Vorfall folgenlos: Beide Stände nannten denselben Favoriten, beide Einträge stehen unverändert datiert im Logbuch.

## 8.4 Was passiert, wenn sich die Quellen ändern?

Diese Frage wurde mir im Kolloquium gestellt — müsste ich den Code anpassen, wenn sich Daten aus den Quellen ändern? —, und sie verdient eine strukturierte Antwort, die ich hier vollständig ausführe. Sie hängt davon ab, *was* sich ändert: die Struktur oder die Werte.

**Fall A — die Struktur ändert sich** (Spaltennamen, Dateiformat, neue Felder). Ja, das erfordert eine Code-Anpassung — aber ausschließlich im Ingestion-Adapter der betroffenen Quelle. Würde Moore etwa `TeamStatistics.csv` umstrukturieren, wäre allein `import_from_moore.py` anzufassen; bei einer Änderung der Walsh-Tabelle allein `import_from_kaggle.py`. Nicht betroffen wären das einheitliche Schema (`schema.py`), der Feature-Bau (`score_based.py`), Training, Inferenz und Serien-Prognose — sie arbeiten ausschließlich gegen das Zielschema und wissen nichts von den Quellformaten. Genau dafür existiert die Adapter-Schicht: Sie kapselt Quellwissen und entkoppelt es vom Rest der Pipeline. Der Walsh-Adapter zeigt das Prinzip schon heute: Er löst Spaltennamen über Kandidatenlisten auf (`COLUMN_MAP` in `import_from_kaggle.py`), sodass kleinere Umbenennungen sogar ganz ohne Codeänderung verkraftet würden.

**Fall B — die Werte ändern sich still** (rückwirkende Korrektur historischer Daten). Hier ist kein Code anzupassen — das Problem ist die *Sichtbarkeit*, und es ist kein hypothetisches: Es ist exakt der in 8.3 dokumentierte Fall. Die bestehenden Absicherungen — das 0/330-Konsistenz-Gate vor dem Import und der Spot-Check (5 Spiele, 165 Felder) bei jedem Refresh — prüfen die Konsistenz *zwischen* den Quellen; eine stille Korrektur *innerhalb* einer Quelle machen sie nicht zuverlässig sichtbar. Deshalb ist die geplante Erweiterung Content-Hashing pro Refresh (Kapitel 10.2): ein Hash über den Quellinhalt, der jede rückwirkende Änderung beim nächsten Refresh unmittelbar aufdeckt.

Kurz: Strukturänderungen treffen genau eine Adapter-Datei, Wertänderungen treffen keinen Code, sondern die Beobachtbarkeit — und für beides hat die Architektur einen benannten, lokalisierten Reaktionspfad. Das ist die praktische Auszahlung der Entkopplung aus Kapitel 4.

# 9 Reflexion und Limitationen

## 9.1 Was ist passiert? Drei Erklärungen, gewichtet

Warum lag der Pick falsch? Ich habe die Erklärungskandidaten bewusst nach Erklärungskraft gewichtet, statt sie gleichrangig aufzuzählen.

**HOCH — Trainingsuniversum und Feature-Tiefe.** Das Modell wurde ausschließlich auf Regular-Season-Spielen trainiert; Playoff-Dynamik (kürzere Rotationen, taktische Anpassung über eine Serie, Auswärtsstärke eingespielter Teams) liegt komplett außerhalb seiner Trainingsverteilung — ADR-konform, aber folgenreich. Ebenso fehlen Player-Level-Features: Star-Ausfälle, Verletzungen und Lineup-Wechsel — in Playoffs oft spielentscheidend — sind für das Modell unsichtbar. Beides zusammen erklärt strukturell, warum es die Auswärtsdominanz dieser Finals nicht greifen konnte. Wie stark die Form-Definition den Pick treibt, zeigt die dokumentierte Sensitivitätsrechnung: Füttert man das (unveränderte) Modell testweise mit Playoff-Form statt End-of-Regular-Season-Form — Eingaben, wie es sie im Training nie gesehen hat (out-of-distribution, vgl. Kapitel 3.3), und deshalb explizit nicht der offizielle Pick —, kippt das Bild deutlich Richtung New York: Dessen rollierendes 10-Spiele-Fenster — also genau die Form, die das Modell sieht — stand vor den Finals bei zehn Siegen ohne Niederlage.

**MITTEL — Concept Drift und Kontextblindheit.** Zwischen Trainings- (bis 2022-23) und Inferenz-Saison (2025-26) liegen mehrere Jahre Roster-Veränderung; die gelernten Zusammenhänge altern. Zudem fehlt ein Strength-of-Schedule-Indikator: Eine 62-20-Bilanz im Westen und eine 53-29-Bilanz im Osten sind nicht direkt vergleichbar, das Modell behandelt sie aber so.

**GERING — Modellwahl und Hyperparameter.** Random Forest und XGBoost liegen in der Trennschärfe praktisch gleichauf (ΔAUC = 0,001); die Ursache des Fehlschlags liegt nicht im Algorithmus. Der relevante Unterschied der beiden — der Home-Bias — ist eine Kalibrierungs-, keine Trennschärfe-Eigenschaft, und selbst der biasärmere XGBoost hätte an derselben Datengrundlage gehangen.

Dazu der stehende statistische Vorbehalt: Sieben Spiele sind keine belastbare Stichprobe. Der Live-Pick ist Demonstrationswerkzeug, kein Performance-Beleg — in beide Richtungen: Auch ein Treffer hätte nichts bewiesen.

## 9.2 Fünf Grenzen mit Adressierungspfaden

Die Limitationen der Arbeit verstehe ich als bewusste Designkonsequenzen, nicht als Defekte — jede war eine Scope-Entscheidung, und jede hat einen konkreten Adressierungspfad. Wichtig für die Einordnung: Alle fünf betreffen die *Vorhersagekraft des Modells*, keine die *Architektur der Pipeline*.

| # | Grenze | Adressierungspfad |
|---|---|---|
| 1 | Keine Player-Level-Features (Verletzungen, Star-Verfügbarkeit unsichtbar) | Box-Plus-Minus je Spieler, Verletzungs-Indikator als Feature-Familie |
| 2 | Keine Strength-of-Schedule-Gewichtung (Conference-Stärke unvergleichbar) | Rekursive Stärke-Schätzung über die Saison |
| 3 | Keine Playoff-Verteilung im Training (Playoffs sind out-of-distribution) | Domain-Adaptation oder separates Playoff-Retraining |
| 4 | Keine Marktintelligenz integriert (bewusster Scope-Ausschluss) | Vegas-Odds als zusätzliches Feature |
| 5 | Unabhängigkeitsannahme innerhalb der Serie (kein Momentum) | Sequentielles Modell mit Memory statt konstanter Spielwahrscheinlichkeiten |

Table: Tabelle 8: Fünf Grenzen mit Adressierungspfaden

Ergänzend als sechste, übergreifende Grenze: die kleine Live-Stichprobe (n = 7), adressierbar über den in Kapitel 10.2 skizzierten Walk-Forward-Backtest, der aus einer anekdotischen Serie sechs unabhängige Finals-Tests macht.

# 10 Fazit und Ausblick

## 10.1 Fazit

Die Leitfrage — lässt sich Enterprise-Datenpraxis im Kleinen reproduzierbar machen? — beantworte ich mit einem belegten Ja, und die Belege sind die drei Take-aways der Arbeit:

**Erstens: Die Pipeline-Architektur trägt.** Drei strukturell verschiedene Quellen (SQLite wide, CSV long, JSON verschachtelt) fließen über gekapselte Adapter in ein einheitliches Dokumentschema mit erhaltener Provenance; die drei Säulen wurden nicht nur konzipiert, sondern vermessen — Resilienz am realen Soft-Ban, Schema-Flexibilität am 0/330-Konsistenz-Gate, Skalierbarkeit an einer sechsstufigen pandas-vs.-PySpark-Studie mit echtem Crossover bei 13,6 Mio. Zeilen und der Erkenntnis, dass der Session-Startup den praktischen Break-even in den Servicebetrieb verschiebt.

**Zweitens: Methodische Sauberkeit als System.** Leckagefreiheit, die richtige Baseline und ein echter Out-of-Sample-Test bilden das Fundament; darüber liegt das wiederkehrende Muster dreier unabhängiger Cross-Validierungen (0/330 Cross-Source, 26/26 Cross-Run, 0,0004 Cross-Method) — Konsistenz wird gemessen, nicht angenommen. Der ungeplante Concept-Drift-Befund hat dieses System unter Realbedingungen getestet und eine über das Seminar hinaus gültige Lektion geliefert: Reproduzierbarkeit braucht Versionierung des Quellinhalts, nicht nur des Codes.

**Drittens: Ehrliche Reflexion als Ergebnis.** Das Modell schlug seine Baseline im plausiblen Korridor (AUC 0,622 vs. 58 % Heim-Baseline), und sein eingefrorener Finals-Pick (63,6 % San Antonio) scheiterte live — exakt entlang des vorab dokumentierten +13,5-pp-Home-Bias, sichtbar in sieben Heim-Picks bei 2/7 Treffern und vier Auswärtssiegen in fünf Finals-Spielen. Dieser Fehlschlag entwertet die Arbeit nicht, er vollendet sie: Ein Validierungswerkzeug, das seinen eigenen Blindfleck vorab benennt und dann empirisch bestätigt sieht, hat als Werkzeug funktioniert — nicht als Beweis von Vorhersagegüte, sondern als sichtbar gemachte, vorab benannte Modellgrenze. Die Pipeline ist der Beitrag; das Modell ist ihre empirische Validierung.

## 10.2 Ausblick: vom Demonstrator zur produktiven Pipeline

Die nächsten Schritte gliedere ich in drei realistische Horizonte:

**Horizont 1 — produktiv machen.** Der Walk-Forward-Backtest ist konzipiert (`docs/walkforward_backtest_concept.md`, Setup B: pro Fold Training nur auf der Vergangenheit, Inferenz auf den Finals der jeweiligen Saison, sechs Folds 2018–2023) und würde die anekdotische n=7-Validierung durch sechs unabhängige Serien-Tests ersetzen — bewusst noch nicht implementiert, aber ohne neue Feature-Mathematik umsetzbar, weil der Inferenzpfad datums-parametriert ist. Parallel würde Apache Airflow den bislang manuellen, aber idempotenten und geloggten Daten-Refresh in einen geplanten, überwachten DAG überführen.

**Horizont 2 — Modell vertiefen.** Player-Level-Features (Box-Plus-Minus, Verletzungsindikatoren) und Playoff-Domain-Adaptation adressieren die beiden HOCH-gewichteten Erklärungslinien aus Kapitel 9.1. Content-Hashing pro Refresh macht stille Quellkorrekturen sichtbar — die direkte Konsequenz aus dem Drift-Befund (Kapitel 8.3 und 8.4).

**Horizont 3 — skalieren und Echtzeit.** Wachsen Datenmenge oder Aktualitätsanspruch, liegt der Pfad bereit: verteilter PySpark-Cluster (die Engine-Frage ist empirisch vorgeklärt) und Kafka-Streaming für In-Game-Inferenz — der Sprung von eingefrorenen Pre-Game-Picks zur Live-Vorhersage, und damit die Velocity-Dimension, die in Kapitel 2.4 bewusst als Ausblick markiert wurde.

Der Schlussgedanke bleibt derselbe wie im Vortrag: Big Data macht den Sport immer messbarer — aber nie vollständig berechenbar. Zwischen einer 63,6-%-Prognose und einem Ein-Punkt-Spiel liegt der Raum, in dem Sport Sport bleibt. Eine saubere Pipeline kann diesen Raum nicht schließen; sie kann ihn aber ehrlich vermessen. Genau das hat sie getan.

# Quellenverzeichnis

AWS — Amazon Web Services. (o. J.). *NFL Next Gen Stats*. Offizielle Unternehmenswebsite. https://aws.amazon.com/sports/nfl/

Catapult Sports. (o. J.). *Offizielle Unternehmenswebsite*. https://www.catapult.com

Dixon, J. (2010). *Pentaho, Hadoop, and Data Lakes* [Blogbeitrag]. https://jamesdixon.wordpress.com/2010/10/14/pentaho-hadoop-and-data-lakes/

Gama, J., Žliobaitė, I., Bifet, A., Pechenizkiy, M., & Bouchachia, A. (2014). A survey on concept drift adaptation. *ACM Computing Surveys, 46*(4), Artikel 44.

Inmon, W. H. (2005). *Building the Data Warehouse* (4. Aufl.). Wiley.

Kaufman, S., Rosset, S., & Perlich, C. (2012). Leakage in data mining: Formulation, detection, and avoidance. *ACM Transactions on Knowledge Discovery from Data, 6*(4), Artikel 15.

Laney, D. (2001). *3D Data Management: Controlling Data Volume, Velocity, and Variety* (META Group Research Note 949). META Group (heute Gartner).

Lewis, M. (2003). *Moneyball: The Art of Winning an Unfair Game*. W. W. Norton & Company.

Moore, E. (o. J.). *Historical NBA Data* [Datensatz]. Kaggle. https://www.kaggle.com/datasets/eoinamoore/historical-nba-data-and-player-box-scores (abgerufen 06/2026)

NBA & Second Spectrum. (2017). *Second Spectrum wird offizieller Optical-Tracking-Anbieter der NBA ab Saison 2017-18* [Pressemitteilung]. NBA Communications.

NBA & STATS LLC. (2013). *NBA announces multiyear partnership with STATS LLC: SportVU player tracking in allen Arenen ab Saison 2013-14* [Pressemitteilung]. pr.nba.com.

Oliver, D. (2004). *Basketball on Paper: Rules and Tools for Performance Analysis*. Potomac Books.

Rudra, A., McCabe, N., & Kumar, V. (2021). *Building a Data Pipeline for Tracking Sporting Events Using AWS Services*. AWS Architecture Blog. https://aws.amazon.com/blogs/architecture/building-a-data-pipeline-for-tracking-sporting-events-using-aws-services (abgerufen 07/2026)

Second Spectrum. (o. J.). *Offizielle Unternehmenswebsite*. https://www.secondspectrum.com

Sportradar. (o. J.). *Offizielle Unternehmenswebsite*. https://www.sportradar.com

swar. (o. J.). *nba_api: An API Client package to access the APIs for NBA.com* [Software]. GitHub. https://github.com/swar/nba_api

Synergy Sports. (o. J.). *Offizielle Unternehmenswebsite*. https://www.synergysports.com

Walsh, W. (o. J.). *NBA Database* [Datensatz]. Kaggle. https://www.kaggle.com/datasets/wyattowalsh/basketball (abgerufen 04/2026)

WHOOP. (o. J.). *Offizielle Unternehmenswebsite*. https://www.whoop.com

*Hinweis: Die Größenordnungsrechnung „~2,4 Mio. Datenpunkte pro Spiel“ (Kapitel 2.1) ist eine eigene Überschlagsrechnung des Verfassers (25 × 11 × 2 880 × 3); die Tracking-Rate von 25 Hz folgt den NBA-/Second-Spectrum-Angaben.*

# Repo-Verweis

Sämtlicher Code, alle Logbücher und alle genannten Kennzahlen sind im Projekt-Repository nachvollziehbar (Stand aller Kennzahlen: Logbuch-Eintrag vom 14.06.2026). Die wichtigsten Einstiegspunkte:

**Pipeline (Kapitel 4):** `src/data/schema.py` (einheitliches Schema, zusammengesetzte `_id`), `src/data/fetch_boxscores.py` (nba_api-Fetcher mit Tenacity-Retry, Rate-Limits, Bulk-Upserts), `src/data/import_from_kaggle.py` (Walsh-Adapter, SQLite/CSV wide), `src/data/import_from_moore.py` (Moore-Adapter, CSV long, Typ-Code-Filter), `src/utils/api_call_log.py` (Resilienz-Tracing), `scripts/check_moore_walsh_consistency.py` (0/330-Konsistenz-Gate), `scripts/refresh_moore.py` (idempotenter Daily-Refresh).

**Skalierungsstudie (Kapitel 4.5):** `src/scaling/prepare_subsets.py`, `src/scaling/benchmark.py`, `src/scaling/plot_scaling.py`; Rohergebnisse in `data/processed/scaling_benchmark.json`; Umgebung in `docs/spark_setup.md`.

**Modell und Inferenz (Kapitel 5):** `src/data/preprocess_score_based.py` (Trainingsuniversum), `src/features/score_based.py` (18 leckagefreie Features), `src/models/train_score_based.py` (chronologischer Split, RF/XGBoost), `src/models/predict_score_based.py` (Inferenz, `INFERENCE_SOURCES`), `scripts/validate_inference.py` (26/26-Exact-Match-Beweis).

**Serien-Prognose und Live-Validierung (Kapitel 6–7):** `src/models/series_predictor.py` (Markov-Rekursion, Monte-Carlo, Conditional-Update), `src/models/plot_series.py`, `src/models/plot_series_evolution.py`, `src/models/plot_live_validation.py`; Logbücher `reports/live_predictions_2026.md` und `reports/phase_findings.md`; Resilienz-Auswertung `reports/resilience_log_data.md`.

**Reproduktion der Kernergebnisse** (venv mit `requirements.txt`, `MONGODB_URI` als Umgebungsvariable):

```
python -m src.data.import_from_kaggle --input data/kaggle_raw/nba.sqlite
python -m src.data.import_from_moore
python -m src.data.preprocess_score_based
python -m src.models.train_score_based          # AUC 0,622 / Baseline 0,58
python -m src.scaling.prepare_subsets
python -m src.scaling.benchmark                 # Crossover bei 13,6 Mio. Zeilen
python -m src.models.series_predictor SAS NYK   # P(SAS) = 63,6 %, Differenz MC = 0,0004
python -m pytest tests/ -v
```

Die Rohdaten (Kaggle-Dumps, Parquet-Subsets) liegen konventionsgemäß nicht im Repository (`data/` ist gitignored) und sind über die im Quellenverzeichnis genannten Kaggle-Datensätze reproduzierbar.

# Erklärung zur Nutzung von KI-Werkzeugen

Bei der Erstellung dieser Ausarbeitung und der zugehörigen Vortragsfolien habe ich generative KI als Hilfsmittel eingesetzt und weise dies hier transparent aus. Die Konzeption und Durchführung des Projekts, die Architekturentscheidungen, sämtliche Datenanalysen, Messungen und Ergebnisse sowie die Gliederung, Kernthese und inhaltlichen Aussagen von Vortrag und Ausarbeitung stammen von mir; sie sind im Projekt-Repository (Code, Logbücher, Reports) dokumentiert und dort unabhängig von dieser Ausarbeitung nachvollziehbar.

| Werkzeug | Einsatzzweck |
|---|---|
| Claude (Anthropic) | Ausformulierung und sprachliche Überarbeitung dieser Ausarbeitung auf Basis meiner Gliederung, meiner Vortragsfolien und der Projekt-Logbücher; Abgleich der genannten Zahlen und Code-Ausschnitte gegen den tatsächlichen Repository-Stand; Dokumentsatz (Formatierung, Tabellen, Abbildungseinbindung) |
| Claude (Anthropic) | Unterstützung bei der Erstellung der Vortragsfolien (Struktur-, Text- und Gestaltungsentwürfe auf Basis meiner Inhalte und Projekt-Ergebnisse); Auswahl und Endfassung der Folien lagen bei mir |
| KI-gestützte Entwicklungswerkzeuge | Unterstützung während der Projektentwicklung (Coding-Assistenz); Entwurf, Prüfung und Abnahme des Codes sowie alle dokumentierten Experimente und deren Auswertung lagen bei mir |

Alle inhaltlichen Aussagen, Zahlen und Code-Ausschnitte habe ich geprüft und gegen den Projektstand verifiziert; die Verantwortung für den Inhalt dieser Arbeit liegt vollständig bei mir. Generative KI wird entsprechend gängiger Praxis nicht als inhaltliche Quelle zitiert, sondern in dieser Erklärung als Werkzeug ausgewiesen.
