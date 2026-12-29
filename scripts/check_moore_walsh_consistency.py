"""Consistency gate (Schritt 1.3): Moore vs. Walsh on overlapping games.

Before importing Moore as a third source we must trust it agrees with the
existing Walsh data where they overlap. This samples N games present in BOTH
sources (seasons 2020-21 .. 2022-23) and compares, per game:

    * date              (exact)
    * home/away teams   (exact, after Moore's teamId -> abbreviation mapping)
    * final score       (exact)
    * 14 box-score counts on each side (exact — these are integer tallies)

Escalation rule (from the plan): if score discrepancies occur, OR more than 5%
of all compared fields differ, the check FAILS and import must NOT proceed.

Run: python -m scripts.check_moore_walsh_consistency [--n 10]
"""

import argparse
import logging
from pathlib import Path

import pandas as pd

from src.utils.mongodb_client import get_database

logger = logging.getLogger(__name__)

MOORE_DIR = Path("data/kaggle_raw/moore")
FIELD_TOLERANCE_FRACTION = 0.05  # >5% differing fields => fail

# Moore TeamStatistics column -> unified box-stat key (mirrors import mapping).
BOX_MAP: dict[str, str] = {
    "fieldGoalsMade": "fgm", "fieldGoalsAttempted": "fga",
    "threePointersMade": "fg3m", "threePointersAttempted": "fg3a",
    "freeThrowsMade": "ftm", "freeThrowsAttempted": "fta",
    "reboundsOffensive": "oreb", "reboundsDefensive": "dreb", "reboundsTotal": "reb",
    "assists": "ast", "steals": "stl", "blocks": "blk",
    "turnovers": "tov", "foulsPersonal": "pf",
}
ABBREV_OVERRIDES = {"SAN": "SAS"}  # Moore labels San Antonio 'SAN'; canonical 'SAS'


def _team_id_to_abbrev() -> dict[int, str]:
    """Active-NBA-era teamId -> canonical abbreviation, with overrides applied."""
    th = pd.read_csv(MOORE_DIR / "TeamHistories.csv")
    th["teamAbbrev"] = th["teamAbbrev"].str.strip()
    nba = th[(th["league"] == "NBA") & (th["seasonActiveTill"] >= 2100)]
    mapping = dict(zip(nba["teamId"], nba["teamAbbrev"], strict=True))
    return {tid: ABBREV_OVERRIDES.get(ab, ab) for tid, ab in mapping.items()}


def _load_moore_games() -> dict[str, dict]:
    """Build {game_id(zfill10) -> game dict} from Moore TeamStatistics, 2020-23."""
    cols = ["gameId", "gameDate", "teamId", "home", "teamScore"] + list(BOX_MAP)
    ts = pd.read_csv(
        MOORE_DIR / "TeamStatistics.csv", usecols=cols,
        dtype={"gameId": str}, low_memory=False,
    )
    ts["d"] = pd.to_datetime(ts["gameDate"], errors="coerce")
    ts = ts[(ts["d"] >= "2020-08-01") & (ts["d"] < "2023-08-01")]
    ts["gid"] = ts["gameId"].str.zfill(10)
    ts = ts[ts["gid"].str[2] == "2"]  # regular season only (matches Walsh ^002)

    id2ab = _team_id_to_abbrev()
    games: dict[str, dict] = {}
    for gid, grp in ts.groupby("gid"):
        if len(grp) != 2:
            continue
        home_row = grp[grp["home"] == 1]
        away_row = grp[grp["home"] == 0]
        if len(home_row) != 1 or len(away_row) != 1:
            continue
        h, a = home_row.iloc[0], away_row.iloc[0]
        games[gid] = {
            "date": h["d"].strftime("%Y-%m-%d"),
            "home_team": id2ab.get(h["teamId"]),
            "away_team": id2ab.get(a["teamId"]),
            "home_score": int(h["teamScore"]),
            "away_score": int(a["teamScore"]),
            "box": {
                "home": {k: int(h[src]) for src, k in BOX_MAP.items()},
                "away": {k: int(a[src]) for src, k in BOX_MAP.items()},
            },
        }
    return games


def _load_walsh(game_ids: list[str]) -> dict[str, dict]:
    """Fetch Walsh docs for the given normalized game_ids."""
    coll = get_database("nba")["games"]
    out: dict[str, dict] = {}
    for d in coll.find(
        {"source": "kaggle_historic", "game_id": {"$in": game_ids}},
        {"_id": 0, "game_id": 1, "date": 1, "home_team": 1, "away_team": 1,
         "home_score": 1, "away_score": 1, "team_box": 1},
    ):
        out[d["game_id"]] = d
    return out


def _compare_game(gid: str, moore: dict, walsh: dict) -> tuple[list[str], int, int]:
    """Return (mismatch_descriptions, n_fields_compared, n_score_mismatches)."""
    diffs: list[str] = []
    n_fields = 0
    score_mismatch = 0

    for field in ("date", "home_team", "away_team"):
        n_fields += 1
        if moore[field] != walsh.get(field):
            diffs.append(f"{field}: moore={moore[field]} walsh={walsh.get(field)}")

    for field in ("home_score", "away_score"):
        n_fields += 1
        if moore[field] != walsh.get(field):
            diffs.append(f"{field}: moore={moore[field]} walsh={walsh.get(field)}")
            score_mismatch += 1

    walsh_box = walsh.get("team_box") or {}
    if walsh_box:
        for side in ("home", "away"):
            wside = walsh_box.get(side) or {}
            for key, mval in moore["box"][side].items():
                if key not in wside:
                    continue  # Walsh may not store every stat for older rows
                n_fields += 1
                if int(wside[key]) != mval:
                    diffs.append(f"box.{side}.{key}: moore={mval} walsh={wside[key]}")
    return diffs, n_fields, score_mismatch


def run(n_sample: int = 10) -> bool:
    moore = _load_moore_games()
    coll = get_database("nba")["games"]
    walsh_ids = {
        d["game_id"]
        for d in coll.find(
            {"source": "kaggle_historic", "season": {"$gte": "2020-21",
             "$lte": "2022-23"}, "game_id": {"$regex": "^002"}},
            {"game_id": 1, "_id": 0},
        )
    }
    overlap = sorted(set(moore) & walsh_ids)
    logger.info("Overlap games available: %d", len(overlap))
    if len(overlap) < n_sample:
        raise RuntimeError(f"Only {len(overlap)} overlapping games; need {n_sample}")

    sample = pd.Series(overlap).sample(n=n_sample, random_state=42).tolist()
    walsh = _load_walsh(sample)

    print(f"\n{'=' * 78}")
    print(f"  CONSISTENCY CHECK — Moore vs Walsh, {n_sample} overlapping games (2020-23)")
    print(f"{'=' * 78}")

    total_fields = 0
    total_diffs = 0
    total_score_mismatch = 0
    walsh_has_box = False
    for gid in sample:
        diffs, nf, sm = _compare_game(gid, moore[gid], walsh[gid])
        total_fields += nf
        total_diffs += len(diffs)
        total_score_mismatch += sm
        if (walsh.get(gid, {}).get("team_box")):
            walsh_has_box = True
        m = moore[gid]
        status = "OK" if not diffs else f"{len(diffs)} DIFF"
        print(f"  {gid}  {m['away_team']}@{m['home_team']}  {m['date']}  "
              f"{m['away_score']}-{m['home_score']}  [{nf:>2} fields]  {status}")
        for d in diffs:
            print(f"      ↳ {d}")

    frac = total_diffs / total_fields if total_fields else 0.0
    print(f"  {'-' * 72}")
    print(f"  fields compared: {total_fields}   differing: {total_diffs} "
          f"({frac:.1%})   score mismatches: {total_score_mismatch}")
    print(f"  Walsh box-scores present for comparison: {walsh_has_box}")

    passed = total_score_mismatch == 0 and frac <= FIELD_TOLERANCE_FRACTION
    verdict = "PASS — safe to import" if passed else "FAIL — ESCALATE, do NOT import"
    print(f"  VERDICT: {verdict}")
    print(f"{'=' * 78}\n")
    return passed


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--n", type=int, default=10, help="sample size")
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
    ok = run(args.n)
    raise SystemExit(0 if ok else 1)


if __name__ == "__main__":
    main()
