"""Known-answer tests of the L0 batch-42 screen C (month-end clock, causal beta, seal, accounting).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b42c``. Synthetic data, plus one
check of the written ``results.json`` that every input stopped before the 2025-01-01 seal.
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b42c.py")
    spec = importlib.util.spec_from_file_location("l0b42c_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _weekdays(start: date, n: int) -> list[date]:
    out, day = [], start
    while len(out) < n:
        if day.weekday() < 5:
            out.append(day)
        day += timedelta(days=1)
    return out


# ------------------------------------------------------------------------------ seal


def test_seal_guard() -> None:
    """Seal guard."""
    assert M.assert_sealed([date(2024, 12, 31)], "x") == date(2024, 12, 31)
    with pytest.raises(AssertionError):
        M.assert_sealed([date(2024, 12, 31), date(2025, 1, 1)], "x")
    with pytest.raises(ValueError, match="no dates"):
        M.assert_sealed([], "x")


def test_month_ends_never_reach_past_the_seal() -> None:
    """Month ends never reach past the seal."""
    sessions = _weekdays(date(2024, 11, 1), 60)  # runs into 2025
    ends = M.month_ends([d for d in sessions if d <= M.LAST])
    assert ends[-1].end == date(2024, 12, 31)
    assert ends[-1].after is None  # E+3 would be in 2025
    assert all(me.end < M.SEAL for me in ends)


def test_written_results_respect_the_seal() -> None:
    """Written results respect the seal."""
    path = Path(__file__).with_name("results.json")
    if not path.is_file():
        pytest.skip("results.json not written yet")
    last = json.loads(path.read_text())["data"]["last_read"]
    assert last
    assert all(date.fromisoformat(v) < M.SEAL for v in last.values())


# ------------------------------------------------------------------------------ clock


def test_entry_is_three_sessions_before_the_month_end() -> None:
    """Entry is three sessions before the month end."""
    sessions = _weekdays(date(2019, 1, 1), 80)
    ends = M.month_ends(sessions)
    jan = ends[0]
    assert jan.end == date(2019, 1, 31)
    assert jan.entry == date(2019, 1, 28)
    assert jan.entry < jan.end
    assert (jan.entry.year, jan.entry.month) == (jan.end.year, jan.end.month)
    assert jan.after == date(2019, 2, 5)
    for me in ends:
        k = sessions.index(me.end)
        assert sessions[k - M.LEAD] == me.entry
        assert sessions[k + 1].month != me.end.month


def test_month_end_respects_holidays() -> None:
    """Month end respects holidays."""
    # 2018-03-30 (Good Friday) closed: E is Thursday 2018-03-29.
    sessions = [d for d in _weekdays(date(2018, 3, 1), 30) if d != date(2018, 3, 30)]
    ends = M.month_ends(sessions)
    assert ends[0].end == date(2018, 3, 29)
    assert ends[0].entry == date(2018, 3, 26)


def test_partial_last_month_is_not_an_event() -> None:
    """Partial last month is not an event."""
    sessions = _weekdays(date(2019, 1, 1), 25)  # stops early in February
    ends = M.month_ends(sessions)
    assert [me.end for me in ends] == [date(2019, 1, 31)]


# ------------------------------------------------------------------------------ beta


def _beta_series(n: int, slope: float) -> tuple[list[date], pd.Series, pd.Series]:
    rng = np.random.default_rng(7)
    days = _weekdays(date(2015, 1, 1), n)
    x = pd.Series(rng.normal(size=n), index=pd.Index(days))
    y = pd.Series(slope * x.to_numpy() + 0.3, index=pd.Index(days))
    return days, y, x


def test_beta_recovers_a_known_slope() -> None:
    """Beta recovers a known slope."""
    days, y, x = _beta_series(400, 0.7)
    (beta,) = M.lookback_beta(y, [x], 300, days)
    assert beta == pytest.approx(0.7, abs=1e-10)


def test_beta_uses_only_changes_before_the_entry() -> None:
    """Beta uses only changes before the entry."""
    days, y, x = _beta_series(400, 0.7)
    entry = 300
    poisoned = y.copy()
    poisoned.iloc[entry - 1 + 1 :] = 1e6  # entry day and later
    (a,) = M.lookback_beta(y, [x], entry, days)
    (b,) = M.lookback_beta(poisoned, [x], entry, days)
    assert a == b
    # The last change used is dated E-4 (one session before the entry E-3) ...
    moved = y.copy()
    moved.iloc[entry - 1] += 5.0
    (c,) = M.lookback_beta(moved, [x], entry, days)
    assert c != a
    # ... and the window is BETA_SESSIONS changes long.
    early = y.copy()
    early.iloc[entry - 1 - M.BETA_SESSIONS] += 5.0
    (d,) = M.lookback_beta(early, [x], entry, days)
    assert d == a


def test_beta_needs_enough_history() -> None:
    """Beta needs enough history."""
    days, y, x = _beta_series(400, 0.7)
    with pytest.raises(M.UnpricedError):
        M.lookback_beta(y, [x], M.BETA_MIN - 1, days)
    (beta,) = M.lookback_beta(y, [x], M.BETA_MIN + 1, days)
    assert math.isfinite(beta)


def test_two_regressor_beta() -> None:
    """Two regressor beta."""
    rng = np.random.default_rng(3)
    days = _weekdays(date(2015, 1, 1), 300)
    x1 = pd.Series(rng.normal(size=300), index=pd.Index(days))
    x2 = pd.Series(rng.normal(size=300), index=pd.Index(days))
    y = 0.2 * x1 + 0.5 * x2
    b = M.lookback_beta(y, [x1, x2], 290, days)
    np.testing.assert_allclose(b, [0.2, 0.5], atol=1e-10)


# ------------------------------------------------------------------------------ index ratio


def test_reference_cpi_and_index_ratio() -> None:
    """Reference cpi and index ratio."""
    key = M.month_key(date(2020, 4, 1))
    level = {key - 3: 250.0, key - 2: 253.0}
    # April has 30 days: day 16 is 15/30 of the way from CPI(Jan) to CPI(Feb).
    assert M.reference_cpi(date(2020, 4, 16), level) == pytest.approx(251.5)
    assert M.reference_cpi(date(2020, 4, 1), level) == pytest.approx(250.0)
    assert M.index_ratio(date(2020, 4, 16), 230.0, level) == round(251.5 / 230.0, 5)
    assert math.isnan(M.index_ratio(date(2020, 6, 1), 230.0, level))


def test_cpi_must_be_public_at_entry() -> None:
    """Cpi must be public at entry."""
    key = M.month_key(date(2015, 3, 1))
    at = M.ny_time(date(2015, 2, 24), 15, 30)
    cpi = M.Cpi(
        level={key - 3: 1.0, key - 2: 1.0},
        released={key - 3: at - pd.Timedelta(days=30), key - 2: at + pd.Timedelta(days=2)},
    )
    assert not M.cpi_public([date(2015, 3, 2)], cpi, at)
    assert M.cpi_public([date(2015, 3, 2)], cpi, at + pd.Timedelta(days=3))


# ------------------------------------------------------------------------------ plumbing


def test_fill_gc_uses_the_previous_per_night_rate() -> None:
    """Fill gc uses the previous per night rate."""
    settles = pd.DatetimeIndex(["2017-12-27", "2017-12-28", "2017-12-29", "2018-01-02"])
    gc = pd.Series([0.0, 0.01, 0.01, np.nan], index=settles)
    out = M.fill_gc(gc, settles)
    assert out.iloc[-1] == pytest.approx(0.04)  # four nights at the last per-night rate
    assert out.iloc[:3].tolist() == gc.iloc[:3].tolist()


def test_futures_dy_spans_sessions_and_drops_roll_gaps() -> None:
    """Futures dy spans sessions and drops roll gaps."""
    days = _weekdays(date(2019, 1, 7), 5)
    marks = pd.DataFrame(
        {
            "mark_px": [100.0, 100.5, 101.0, 101.0, 102.0],
            "prev_px": [np.nan, 100.0, 100.5, np.nan, 101.0],
            "dv01_bp": [10.0] * 5,
        },
        index=pd.Index(days),
    )
    fedinvest = [days[0], days[2], days[3], days[4]]  # skips days[1]
    dy = M.futures_dy_on_sessions(marks, fedinvest)
    assert math.isnan(dy.iloc[0])
    assert dy.iloc[1] == pytest.approx(-10.0)  # two futures moves of -5 bp each
    assert math.isnan(dy.iloc[2])  # roll gap
    assert dy.iloc[3] == pytest.approx(-10.0)


def test_bucket_edges() -> None:
    """Bucket edges."""
    assert M.in_bucket(1.5, "2y")
    assert not M.in_bucket(3.5, "2y")
    assert M.in_bucket(3.5, "5y")
    assert not M.in_bucket(12.5, "10y")
    assert not M.in_bucket(14.9, "30y")
    assert M.in_bucket(30.0, "30y")


def test_trial_ids_have_three_parts() -> None:
    """Trial ids have three parts."""
    stats = {"events": 2, "net_bp_per_event": 0.1, "eom1_corr": {"full": 0.1}}
    windows = dict.fromkeys(M.WINDOWS, stats) | {f"development_{h}": stats for h in M.SUBPERIODS}
    rows = M.trial_rows("TIPSEOM-1", {"H1": {"windows": windows}}, "abc")
    assert rows
    assert {r["candidate_id"] for r in rows} == {"TIPSEOM-1/H1/b42c"}
    assert {r["sample"] for r in rows} == {"development", "validation", "recent"}
    assert all(len(r["candidate_id"].split("/")) == 3 for r in rows)
    assert all(r["run_id"] == "claude-r0-20261209" for r in rows)
