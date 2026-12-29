"""Sichtungs-Skript für den Kaggle "NBA Database" (Wyatt Walsh).

Schritt 1 der zweiten Datenquelle: nur Strukturanalyse, KEIN MongoDB-Zugriff.
Erzeugt einen Markdown-Report unter `reports/kaggle_inspection.md` und gibt
denselben Inhalt parallel auf stdout aus. Idempotent re-runnable; der Report
wird bei jedem Lauf überschrieben.

Erwartet die Daten unter `./data/kaggle_raw/`. Standardfall ist ein SQLite-File
(`nba.sqlite` oder `basketball.sqlite`); CSV-Fallback wird unterstützt, falls
nur die CSV-Dumps vorliegen.

Usage:
    python scripts/inspect_kaggle.py
"""

from __future__ import annotations

import logging
import sqlite3
import sys
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pandas as pd

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
logger = logging.getLogger(__name__)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = PROJECT_ROOT / "data" / "kaggle_raw"
REPORT_PATH = PROJECT_ROOT / "reports" / "kaggle_inspection.md"

# SQLite-Dateinamen, unter denen Wyatt Walsh den Datensatz bekanntermaßen
# veröffentlicht. Erster Treffer gewinnt.
SQLITE_CANDIDATES: tuple[str, ...] = ("nba.sqlite", "basketball.sqlite")

# Tabellen-/CSV-Namen-Kandidaten für die Spiele-Tabelle.
GAME_TABLE_CANDIDATES: tuple[str, ...] = ("game", "games")

# Mongo-Schema-Pflichtfelder → Liste akzeptabler Kaggle-Spalten (case-insensitive).
# Bei mehreren Treffern gewinnt der erste.
MAPPING: dict[str, tuple[str, ...]] = {
    "game_id":    ("game_id",),
    "date":       ("game_date", "date"),
    "season":     ("season_id", "season"),
    "home_team":  ("team_abbreviation_home", "home_team_abbreviation"),
    "away_team":  ("team_abbreviation_away", "away_team_abbreviation"),
    "home_score": ("pts_home",),
    "away_score": ("pts_away",),
}

SAMPLE_SIZE = 5
SAMPLE_SEED = 42


# ---------------------------------------------------------------------------
# Reporter: parallel stdout + Markdown-Datei
# ---------------------------------------------------------------------------
class Reporter:
    """Schreibt Sektionen parallel nach stdout und in eine Markdown-Datei."""

    def __init__(self, path: Path) -> None:
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._fh = self.path.open("w", encoding="utf-8")

    def close(self) -> None:
        self._fh.close()

    def write(self, line: str = "") -> None:
        print(line)
        self._fh.write(line + "\n")

    def h1(self, title: str) -> None:
        self.write(f"\n# {title}\n")

    def h2(self, title: str) -> None:
        self.write(f"\n## {title}\n")

    def h3(self, title: str) -> None:
        self.write(f"\n### {title}\n")

    def code(self, payload: str, lang: str = "") -> None:
        self.write(f"```{lang}")
        self.write(payload.rstrip())
        self.write("```")

    def df(self, df: pd.DataFrame, max_rows: int | None = None) -> None:
        """Renders a DataFrame as a markdown table inside a fenced block."""
        if max_rows is not None:
            df = df.head(max_rows)
        # `to_markdown` braucht tabulate; daher Fallback auf `to_string`.
        try:
            self.write(df.to_markdown(index=False))
        except ImportError:
            self.code(df.to_string(index=False))


# ---------------------------------------------------------------------------
# Daten finden + laden
# ---------------------------------------------------------------------------
def find_sqlite() -> Path | None:
    for name in SQLITE_CANDIDATES:
        candidate = DATA_DIR / name
        if candidate.exists():
            return candidate
    # Fallback: irgendwas mit .sqlite-Endung?
    for candidate in DATA_DIR.glob("*.sqlite"):
        return candidate
    return None


def find_game_csv() -> Path | None:
    for name in GAME_TABLE_CANDIDATES:
        candidate = DATA_DIR / f"{name}.csv"
        if candidate.exists():
            return candidate
    # eine Ebene tiefer (z. B. nach kaggle-Entpacken in Unterordner)
    for candidate in DATA_DIR.glob("**/game.csv"):
        return candidate
    return None


@contextmanager
def sqlite_connect(path: Path) -> Iterator[sqlite3.Connection]:
    conn = sqlite3.connect(path)
    try:
        yield conn
    finally:
        conn.close()


def list_sqlite_tables(conn: sqlite3.Connection) -> pd.DataFrame:
    tables = pd.read_sql_query(
        "SELECT name FROM sqlite_master WHERE type='table' ORDER BY name",
        conn,
    )
    counts: list[int] = []
    for name in tables["name"]:
        # quoting für tab-namen mit reserved keywords
        n = pd.read_sql_query(f'SELECT COUNT(*) AS n FROM "{name}"', conn)["n"][0]
        counts.append(int(n))
    tables["rows"] = counts
    return tables


def list_csv_files() -> pd.DataFrame:
    rows: list[dict] = []
    for path in sorted(DATA_DIR.glob("**/*.csv")):
        try:
            # Schnelle Zeilenzählung ohne komplettes Parsing.
            with path.open("r", encoding="utf-8", errors="replace") as fh:
                n = sum(1 for _ in fh) - 1
        except OSError as e:
            n = -1
            logger.warning("Konnte %s nicht zählen: %s", path.name, e)
        rows.append({"file": path.relative_to(DATA_DIR).as_posix(),
                     "rows": n,
                     "size_mb": round(path.stat().st_size / 1024 / 1024, 2)})
    return pd.DataFrame(rows)


def pick_game_table(table_df: pd.DataFrame) -> str:
    names_lower = {name.lower(): name for name in table_df["name"]}
    for candidate in GAME_TABLE_CANDIDATES:
        if candidate in names_lower:
            return names_lower[candidate]
    raise RuntimeError(
        f"Keine Tabelle 'game'/'games' in SQLite gefunden. "
        f"Verfügbare Tabellen: {sorted(names_lower)}"
    )


def load_game_table_sqlite(conn: sqlite3.Connection, table: str) -> pd.DataFrame:
    return pd.read_sql_query(f'SELECT * FROM "{table}"', conn)


def load_game_table_csv(path: Path) -> pd.DataFrame:
    return pd.read_csv(path, low_memory=False)


# ---------------------------------------------------------------------------
# Analyse-Bausteine
# ---------------------------------------------------------------------------
def column_to_lower(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    df.columns = [c.lower() for c in df.columns]
    return df


def resolve_column(df: pd.DataFrame, candidates: tuple[str, ...]) -> str | None:
    for c in candidates:
        if c in df.columns:
            return c
    return None


def schema_overview(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for col in df.columns:
        dtype = str(df[col].dtype)
        non_null = int(df[col].notna().sum())
        null = int(df[col].isna().sum())
        rows.append({"column": col, "dtype": dtype,
                     "non_null": non_null, "null": null})
    return pd.DataFrame(rows)


def null_quotes(df: pd.DataFrame, columns: list[str]) -> pd.DataFrame:
    total = len(df)
    rows = []
    for col in columns:
        if col not in df.columns:
            rows.append({"column": col, "null_pct": "—", "null_count": "—"})
            continue
        n = int(df[col].isna().sum())
        rows.append({
            "column": col,
            "null_count": n,
            "null_pct": f"{(n / total * 100):.2f}%" if total else "—",
        })
    return pd.DataFrame(rows)


def season_label_from_id(season_id: object) -> str:
    """Wyatt-Walsh `season_id` ist meist "22024" (Reg) bzw. "42024" (Playoffs).

    Die letzten vier Stellen sind das Startjahr → "2024-25".
    Für nba_api-game_ids ist das Decoding analog über die game_id selbst (pos 3-4).
    """
    s = str(season_id)
    if len(s) >= 4 and s[-4:].isdigit():
        year = int(s[-4:])
        return f"{year}-{(year + 1) % 100:02d}"
    return "?"


def season_distribution(df: pd.DataFrame, season_col: str) -> pd.DataFrame:
    seasons = df[season_col].map(season_label_from_id)
    counts = seasons.value_counts().sort_index()
    return counts.rename_axis("season").reset_index(name="games")


def find_ot_column(df: pd.DataFrame) -> str | None:
    # Wyatt Walsh hat in `line_score` Spalten für OT. In `game` selbst gibt es
    # bei manchen Dumps `min` (Spielminuten) oder `pts_ot1_home` etc.
    for cand in ("pts_ot1_home", "min", "minutes"):
        if cand in df.columns:
            return cand
    return None


def sample_decades(df: pd.DataFrame, date_col: str, n: int) -> pd.DataFrame:
    """Verteilt das Sample über Dekaden, soweit verfügbar.

    Strategie: pro Dekade einen Treffer ziehen (sortiert nach Dekade),
    dann auf n Zeilen zuschneiden — bzw. mit zufälligem Rest auffüllen.
    """
    dates = pd.to_datetime(df[date_col], errors="coerce")
    work = df.assign(_decade=(dates.dt.year // 10) * 10).dropna(subset=["_decade"])
    if work.empty:
        return work.iloc[0:0]

    # je Dekade genau ein Spiel ziehen
    per_decade_idx = (
        work.groupby("_decade")
            .apply(lambda g: g.sample(1, random_state=SAMPLE_SEED).index[0])
            .tolist()
    )
    picked = work.loc[per_decade_idx]

    if len(picked) >= n:
        result = picked.sample(n, random_state=SAMPLE_SEED)
    else:
        remaining = work.drop(index=per_decade_idx)
        more = remaining.sample(min(n - len(picked), len(remaining)),
                                random_state=SAMPLE_SEED)
        result = pd.concat([picked, more])

    return result.sort_values(date_col).drop(columns=["_decade"])


def filter_playoffs(df: pd.DataFrame) -> pd.DataFrame:
    if "season_type" in df.columns:
        return df[df["season_type"].astype(str).str.contains(
            "playoff", case=False, na=False
        )]
    # Fallback: game_id beginnt mit "004" bei Playoff-Spielen im nba_api-Schema
    if "game_id" in df.columns:
        return df[df["game_id"].astype(str).str.startswith("004")]
    return df.iloc[0:0]


def filter_overtime(df: pd.DataFrame) -> pd.DataFrame:
    if "pts_ot1_home" in df.columns:
        return df[df["pts_ot1_home"].fillna(0) > 0]
    if "min" in df.columns:
        # Reguläre Spielzeit = 5 Spieler × 48 Min = 240 (Team-Min summiert)
        # Werte > 240 → OT. Aber Spalte kann fehlen oder anders kodiert sein.
        m = pd.to_numeric(df["min"], errors="coerce")
        return df[m > 240]
    return df.iloc[0:0]


def validation_sample(df: pd.DataFrame, date_col: str) -> pd.DataFrame:
    """10 game_ids gemischt: 7 historisch verteilt, 3 aus den 2 jüngsten Saisons.

    Der Datensatz endet typischerweise einige Jahre vor heute — die "aktuellen"
    Spiele werden daher relativ zum max-Datum im Datensatz gewählt, nicht
    relativ zu `datetime.now()`.
    """
    dates = pd.to_datetime(df[date_col], errors="coerce")
    work = df.assign(_date=dates).dropna(subset=["_date"])

    max_year = int(work["_date"].dt.year.max())
    recent_cutoff = max_year - 1  # letzte 2 Spieljahre

    recent = work[work["_date"].dt.year >= recent_cutoff]
    rest = work[work["_date"].dt.year < recent_cutoff]

    take_recent = recent.sample(min(3, len(recent)), random_state=SAMPLE_SEED) \
        if not recent.empty else recent
    take_rest = rest.sample(min(10 - len(take_recent), len(rest)),
                            random_state=SAMPLE_SEED) \
        if not rest.empty else rest

    out = pd.concat([take_rest, take_recent]).sort_values("_date")
    cols = ["game_id", "_date", "team_abbreviation_home",
            "team_abbreviation_away", "pts_home", "pts_away"]
    cols = [c for c in cols if c in out.columns]
    out = out[cols].rename(columns={"_date": "date"})
    return out


# ---------------------------------------------------------------------------
# Mapping- und Kompatibilitäts-Berichte
# ---------------------------------------------------------------------------
def mapping_report(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for target, candidates in MAPPING.items():
        match = resolve_column(df, candidates)
        if target == "season":
            transform = ("season_id → season-label: letzte 4 Stellen = Startjahr, "
                         "Format YYYY-YY")
        elif target == "date":
            transform = "ISO-String → datetime.date / ISO 'YYYY-MM-DD'"
        elif target in ("home_score", "away_score"):
            transform = "to int, NaN-Check (geringe Quote zu erwarten in Altdaten)"
        elif target in ("home_team", "away_team"):
            transform = ("3-Letter-Abbr direkt übernehmbar; team_id_home/away "
                         "als optionales Extra-Feld bewahren")
        elif target == "game_id":
            transform = "as-is (10-stelliger nba_api-kompatibler String)"
        else:
            transform = "—"
        rows.append({
            "mongo_field": target,
            "kaggle_column": match or "FEHLT",
            "transform": transform,
        })
    return pd.DataFrame(rows)


def compatibility_report(df: pd.DataFrame, rep: Reporter) -> None:
    rep.h3("game_id-Format")
    if "game_id" not in df.columns:
        rep.write("`game_id` fehlt — Kompatibilitätsprüfung nicht möglich.")
        return

    gids = df["game_id"].astype(str)
    lengths = gids.str.len().value_counts().sort_index()
    rep.write("Längenverteilung der `game_id`:")
    rep.code(lengths.to_string(), "")

    sample_ids = gids.sample(min(5, len(gids)), random_state=SAMPLE_SEED).tolist()
    rep.write(f"Stichprobe: `{sample_ids}`")
    rep.write("")
    rep.write("Erwartetes nba_api-Format: 10-stellig, beginnt mit `002` "
              "(Regular Season) oder `004` (Playoffs).")

    starts_002 = (gids.str.startswith("002")).sum()
    starts_004 = (gids.str.startswith("004")).sum()
    rep.write(f"- beginnt mit `002`: **{starts_002:,}** Spiele")
    rep.write(f"- beginnt mit `004`: **{starts_004:,}** Spiele")
    rep.write(f"- andere Präfixe: **{len(gids) - starts_002 - starts_004:,}** "
              "(Pre-Season, All-Star, etc.)")

    rep.h3("Team-Kodierung")
    cols = [c for c in df.columns
            if "team_abbreviation" in c or c in ("team_id_home", "team_id_away")]
    if cols:
        rep.write("Vorhandene Team-Spalten:")
        rep.code("\n".join(sorted(cols)))
    else:
        rep.write("Keine offensichtlichen Team-Spalten gefunden.")

    if "team_abbreviation_home" in df.columns:
        n_abbr = df["team_abbreviation_home"].nunique()
        sample_abbr = sorted(df["team_abbreviation_home"].dropna().unique())[:8]
        rep.write(f"- distinct Home-Abbr.: **{n_abbr}** (Beispiele: {sample_abbr})")
        rep.write("- Format: 3-Letter-Code (z. B. `LAL`, `BOS`) — identisch "
                  "zu nba_api-Boxscore-Output → **keine Transformation nötig**.")

    if "team_id_home" in df.columns:
        sample_ids = df["team_id_home"].dropna().astype(int).unique()[:5]
        rep.write(f"- `team_id_home` Beispiele: {list(sample_ids)} "
                  "(numerische NBA-Team-IDs, 10-stellig).")
        rep.write("- Optional als Zusatzfeld in `extra` mitnehmen, "
                  "primär aber Abkürzung verwenden.")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
def run() -> int:
    if not DATA_DIR.exists():
        logger.error("Datenverzeichnis fehlt: %s", DATA_DIR)
        logger.error("Lege es an und entpacke den Kaggle-Datensatz hinein.")
        return 1

    sqlite_path = find_sqlite()
    csv_path = find_game_csv() if sqlite_path is None else None

    if sqlite_path is None and csv_path is None:
        logger.error(
            "Weder SQLite (%s) noch game.csv unter %s gefunden.",
            "/".join(SQLITE_CANDIDATES), DATA_DIR,
        )
        return 1

    rep = Reporter(REPORT_PATH)
    try:
        rep.h1("Kaggle NBA-Database Inspektion (Wyatt Walsh)")
        rep.write(f"_Generiert von_ `scripts/inspect_kaggle.py` "
                  f"— Quelle: `{(sqlite_path or csv_path).relative_to(PROJECT_ROOT)}`")

        # 1. Strukturübersicht
        rep.h2("1. Strukturübersicht")
        if sqlite_path is not None:
            rep.write(f"Format: **SQLite** ({sqlite_path.stat().st_size / 1024 / 1024:.1f} MB)")
            with sqlite_connect(sqlite_path) as conn:
                tables = list_sqlite_tables(conn)
                rep.h3("Tabellen")
                rep.df(tables)
                game_table = pick_game_table(tables)
                logger.info("Lade Tabelle %r ...", game_table)
                df = load_game_table_sqlite(conn, game_table)
        else:
            rep.write(f"Format: **CSV** (kein SQLite gefunden, "
                      f"Fallback auf `{csv_path.name}`)")
            csv_overview = list_csv_files()
            rep.h3("CSV-Dateien")
            rep.df(csv_overview)
            df = load_game_table_csv(csv_path)
            game_table = csv_path.stem

        df = column_to_lower(df)
        rep.h3(f"Schema der Spiele-Tabelle (`{game_table}`)")
        rep.write(f"Zeilen: **{len(df):,}**, Spalten: **{len(df.columns)}**")
        rep.df(schema_overview(df))

        # 2. Kennzahlen
        rep.h2("2. Inhaltliche Kennzahlen")
        date_col = resolve_column(df, MAPPING["date"])
        season_col = resolve_column(df, MAPPING["season"])
        if date_col is None or season_col is None:
            rep.write(f"⚠️ Pflichtspalten fehlen — `date_col={date_col}`, "
                      f"`season_col={season_col}`. Abbruch der Kennzahlen-Sektion.")
            return 2

        dates = pd.to_datetime(df[date_col], errors="coerce")
        rep.write(f"- Spiele insgesamt: **{len(df):,}**")
        rep.write(f"- Datumsspanne: **{dates.min()} → {dates.max()}**")
        seasons = df[season_col].map(season_label_from_id)
        rep.write(f"- Saisons: **{seasons.min()}** … **{seasons.max()}** "
                  f"({seasons.nunique()} Saisons)")
        rep.write(f"- distinct Home-Teams: "
                  f"**{df.get('team_abbreviation_home', pd.Series(dtype=str)).nunique()}**")
        rep.write(f"- distinct Away-Teams: "
                  f"**{df.get('team_abbreviation_away', pd.Series(dtype=str)).nunique()}**")

        rep.h3("Verteilung Spiele pro Saison")
        sd = season_distribution(df, season_col)
        rep.write("Erste 5 Saisons:")
        rep.df(sd.head(5))
        rep.write("\nLetzte 5 Saisons:")
        rep.df(sd.tail(5))
        rep.write(f"\nQuartile: min={sd['games'].min()}, "
                  f"q25={int(sd['games'].quantile(0.25))}, "
                  f"median={int(sd['games'].median())}, "
                  f"q75={int(sd['games'].quantile(0.75))}, "
                  f"max={sd['games'].max()}")

        rep.h3("NULL-Quoten in Pflichtfeldern")
        critical = [c for c in [
            date_col, season_col,
            "team_abbreviation_home", "team_abbreviation_away",
            "pts_home", "pts_away",
            "team_id_home", "team_id_away",
        ] if c in df.columns]
        rep.df(null_quotes(df, critical))

        # 3. Samples
        rep.h2("3. Sample-Output")

        rep.h3(f"{SAMPLE_SIZE} zufällige Spiele über Dekaden verteilt")
        sample_cols = [c for c in [
            "game_id", date_col, season_col, "season_type",
            "team_abbreviation_home", "team_abbreviation_away",
            "pts_home", "pts_away",
        ] if c in df.columns]
        s_dec = sample_decades(df, date_col, SAMPLE_SIZE)
        rep.df(s_dec[sample_cols])

        rep.h3(f"{SAMPLE_SIZE} zufällige Playoff-Spiele")
        playoffs = filter_playoffs(df)
        if playoffs.empty:
            rep.write("Keine als Playoff erkennbaren Spiele gefunden.")
        else:
            rep.df(playoffs.sample(min(SAMPLE_SIZE, len(playoffs)),
                                   random_state=SAMPLE_SEED)[sample_cols])

        rep.h3(f"{SAMPLE_SIZE} Spiele mit Overtime (falls erkennbar)")
        ot_col = find_ot_column(df)
        if ot_col is None:
            rep.write("Keine offensichtliche OT-Spalte vorhanden "
                      "(`pts_ot1_home` / `min` fehlt). "
                      "OT-Erkennung müsste über `line_score`-Tabelle erfolgen.")
        else:
            ots = filter_overtime(df)
            if ots.empty:
                rep.write(f"Spalte `{ot_col}` vorhanden, aber keine OT-Treffer.")
            else:
                ot_cols = sample_cols + ([ot_col] if ot_col not in sample_cols else [])
                rep.df(ots.sample(min(SAMPLE_SIZE, len(ots)),
                                  random_state=SAMPLE_SEED)[ot_cols])

        # 4. Mapping
        rep.h2("4. Mapping-Vorschlag Kaggle → Mongo-Schema")
        rep.df(mapping_report(df))

        # 5. Kompatibilität
        rep.h2("5. Kompatibilität mit nba_api")
        compatibility_report(df, rep)

        # 6. Validierungs-Sample
        rep.h2("6. 10 Validierungs-Spiele für Basketball-Reference")
        rep.write("Manuell gegen [basketball-reference.com] prüfbar. "
                  "Mischung aus historischen und aktuellen Spielen, "
                  "deterministisch (seed=42).")
        rep.df(validation_sample(df, date_col))

        rep.write("\n---\nReport-Ende.")
        logger.info("Report geschrieben: %s", REPORT_PATH)
        return 0
    finally:
        rep.close()


if __name__ == "__main__":
    sys.exit(run())
