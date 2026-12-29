"""Tests for the live-predictions log parser in plot_live_validation.

The parser is the fragile part (markdown → structured picks), so it gets an
isolated fixture rather than the real, growing log. The fixture reproduces the
two real block shapes (WCF + Finals) plus the two block kinds that must be
ignored (a prospective block with an unresolved Trefferquote, and a pure
context block).
"""

import pytest

from src.models.plot_live_validation import parse_live_picks

# Mirrors the real reports/live_predictions_2026.md block shapes.
_FIXTURE = """\
# Live Predictions

### Context block (Stand 2026-05-27)
Some prose, no probability, no Trefferquote.

### Spurs vs OKC, Spiel 6 (geplant ~2026-05-28)
- Prediction-Datum: 2026-05-27
- P(Home gewinnt): **0.599** (Pick: SAS)
- Tatsächliches Ergebnis: **SAS 118-91 OKC** (2026-05-28)
- Trefferquote: **✓ Treffer** (Pick SAS, SAS gewinnt).

### Pre-Finals-Pick (eingetragen 2026-06-02, vor Serienstart ~2026-06-04)
- P(Home SAS gewinnt): **0.646** · P(Away NYK): 0.354 → **Pick: SAS**
- Trefferquote: [wird nach Serie/Spielen eingetragen]

### Finals Spiel 3 (2026-06-08, @NYK)
- P(Home NYK gewinnt): **0.5496** (Pick: NYK) · P(Away SAS): 0.4504
- Tatsächliches Ergebnis: **NYK 111 – SAS 115** (game_id `0042500403`)
- Trefferquote: **✗ Fehler** (Pick NYK heim, tatsächlich SAS auswärts).
"""


@pytest.fixture
def picks(tmp_path):
    md = tmp_path / "log.md"
    md.write_text(_FIXTURE, encoding="utf-8")
    return parse_live_picks(md)


def test_keeps_only_resolved_picks(picks):
    # Context block (no prob) and prospective block (no ✓/✗) must be dropped.
    assert len(picks) == 2


def test_chronological_order(picks):
    assert [p["date"] for p in picks] == ["2026-05-28", "2026-06-08"]


def test_wcf_block_fields(picks):
    wcf = picks[0]
    assert wcf["stage"] == "WCF"
    assert wcf["label"] == "WCF G6"
    assert wcf["p_home"] == pytest.approx(0.599)
    assert wcf["pick"] == "SAS"
    assert wcf["correct"] is True


def test_finals_block_fields(picks):
    fin = picks[1]
    assert fin["stage"] == "Finals"
    assert fin["label"] == "F G3"
    assert fin["p_home"] == pytest.approx(0.5496)
    assert fin["pick"] == "NYK"
    assert fin["correct"] is False


def test_real_log_parses_to_seven(tmp_path):
    # Sanity check against the actual committed log (currently 7 played games).
    from pathlib import Path

    log = Path("reports/live_predictions_2026.md")
    if not log.exists():
        pytest.skip("live-predictions log not present")
    picks = parse_live_picks(log)
    assert len(picks) == 7
    assert sum(p["correct"] for p in picks) == 2  # documented 2/7 hit rate
