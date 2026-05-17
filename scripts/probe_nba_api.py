"""Diagnostic probe for stats.nba.com connectivity.

Run when fetch_boxscores.py is hitting persistent ReadTimeouts. Tells us in
~3 minutes whether the issue is:
  - a soft IP ban on the stats API (Test 3 passes, Tests 1+2 fail)
  - a general outage (all tests fail)
  - something else (Tests 1+2 pass, you can resume normal fetches)

Usage:
    python -m scripts.probe_nba_api
"""

import logging
import time

import requests
from nba_api.stats.endpoints import LeagueGameFinder, TeamGameLog

# Atlanta Hawks — alphabetically first team, matches what fetch_boxscores hits first
HAWKS_ID = 1610612737
SEASON = "2023-24"

# Same headers as fetch_boxscores.py — keep in sync
HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/123.0.0.0 Safari/537.36"
    ),
    "Referer": "https://stats.nba.com",
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "x-nba-stats-origin": "stats",
    "x-nba-stats-token": "true",
}

TIMEOUT = 60


def _run(label: str, fn) -> bool:
    """Run a probe step, log timing + outcome, return True on success."""
    print(f"=== {label} ===")
    t0 = time.monotonic()
    try:
        result = fn()
        dt = time.monotonic() - t0
        print(f"  OK  elapsed={dt:.1f}s  {result}")
        return True
    except Exception as e:
        dt = time.monotonic() - t0
        print(f"  FAIL after {dt:.1f}s: {type(e).__name__}: {e}")
        return False


def probe_team_game_log() -> str:
    """Test 1: per-team endpoint we use in fetch_game_ids."""
    log = TeamGameLog(
        team_id=HAWKS_ID,
        season=SEASON,
        season_type_all_star="Regular Season",
        timeout=TIMEOUT,
        headers=HEADERS,
    )
    df = log.get_data_frames()[0]
    return f"rows={len(df)}"


def probe_league_game_finder() -> str:
    """Test 2: alternate endpoint, same data shape — sanity cross-check."""
    finder = LeagueGameFinder(
        league_id_nullable="00",
        season_nullable=SEASON,
        team_id_nullable=HAWKS_ID,
        timeout=TIMEOUT,
        headers=HEADERS,
    )
    df = finder.get_data_frames()[0]
    return f"rows={len(df)}"


def probe_raw_html() -> str:
    """Test 3: plain HTML root — distinguishes API ban from full outage."""
    r = requests.get("https://stats.nba.com/", headers=HEADERS, timeout=20)
    return f"status={r.status_code}  bytes={len(r.content)}"


def main() -> None:
    """Run all probes and print a verdict."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")

    t1 = _run(f"TEST 1: TeamGameLog (Hawks, {SEASON}, RegSeason), timeout={TIMEOUT}s",
              probe_team_game_log)
    print()
    t2 = _run(f"TEST 2: LeagueGameFinder w/ team_id_nullable, timeout={TIMEOUT}s",
              probe_league_game_finder)
    print()
    t3 = _run("TEST 3: raw GET to stats.nba.com root",
              probe_raw_html)

    print()
    print("=== VERDICT ===")
    if t1 and t2:
        print("API endpoints respond — fetch_boxscores.py should work. Resume normal run.")
    elif t3 and not (t1 or t2):
        print("Stats API is soft-banned (HTML works, API blocked).")
        print("Wait 12–24h or switch IP (VPN / mobile hotspot) before retrying.")
    elif not t3:
        print("stats.nba.com unreachable entirely — likely outage or DNS/network issue.")
    else:
        print("Mixed result — re-run probe; if reproducible, investigate manually.")


if __name__ == "__main__":
    main()
