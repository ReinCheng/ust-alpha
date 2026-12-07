"""Synthetic known-answer and causality tests of the L0 batch-12 screen (J1 GAP-1, J2 HOL-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b12/test_screen_b12.py``.
"""

import importlib.util
import math
import sys
from datetime import date, datetime
from pathlib import Path
from types import ModuleType
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal

NY = ZoneInfo("America/New_York")
D_ZN = 6.3


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b12.py")
    spec = importlib.util.spec_from_file_location("l0b12_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _bars(rows: list[tuple[date, int, float, int]]) -> Any:
    """Bars from (session date, New York start minute, close, instrument id)."""
    start, day, minute, close, iid = [], [], [], [], []
    for d, m, c, i in sorted(rows, key=lambda r: (r[0], r[1])):
        ts = pd.Timestamp(datetime(d.year, d.month, d.day, m // 60, m % 60), tz=NY)
        start.append(int(ts.tz_convert("UTC").value))
        day.append(M.eday(d))
        minute.append(m)
        close.append(c)
        iid.append(i)
    return M.Bars(
        start_ns=np.asarray(start, dtype=np.int64),
        day=np.asarray(day, dtype=np.int64),
        minute=np.asarray(minute, dtype=np.int64),
        close=np.asarray(close, dtype=float),
        iid=np.asarray(iid, dtype=np.int64),
    )


def _session(
    d: date, price: float, *, last: int = 1019, iid: int = 1
) -> list[tuple[date, int, float, int]]:
    """A session with one bar per minute 08:00..``last`` at a flat price."""
    return [(d, m, price, iid) for m in range(480, last + 1)]


FRI, MON, TUE = date(2015, 3, 6), date(2015, 3, 9), date(2015, 3, 10)


def test_gap_value_sign_and_closure_flag() -> None:
    """Gap in yield bp has the right sign and size; Monday is a closure session."""
    rows = _session(FRI, 100.0) + _session(MON, 99.0) + _session(TUE, 99.0)
    tab = M.build_table(_bars(rows))
    g, status = M.gaps(tab, D_ZN, frozenset())
    assert list(status) == [M.GAP_NO_PREV, M.GAP_OK, M.GAP_OK]
    # price fell 1 percent over the weekend: yields rose by 1e4 * 0.01 / 6.3 bp
    assert g[1] == pytest.approx(1e4 * 0.01 / D_ZN)
    assert g[2] == pytest.approx(0.0)
    closure = M.closure_flags(tab.days, M.ny_days(tab))
    assert list(closure) == [True, True, False]  # Friday: Thursday absent here; Monday: Sunday


def test_gap_reference_is_last_bar_at_or_before_1500() -> None:
    """The reference is the 15:00 bar, or the last bar of an early close."""
    fri = [(FRI, m, 100.0, 1) for m in range(480, M.M1500 + 1)] + [
        (FRI, m, 50.0, 1) for m in range(M.M1500 + 1, 1020)
    ]
    rows = fri + _session(MON, 101.0)
    g, _ = M.gaps(M.build_table(_bars(rows)), D_ZN, frozenset())
    assert g[1] == pytest.approx(-1e4 * 0.01 / D_ZN)  # 15:00 bar used, later bars ignored
    early = _session(FRI, 100.0, last=779) + _session(MON, 101.0)
    g2, _ = M.gaps(M.build_table(_bars(early)), D_ZN, frozenset())
    assert g2[1] == pytest.approx(-1e4 * 0.01 / D_ZN)  # early close: its last bar


def test_gap_skips_roll_vendor_gap_and_missing_0820() -> None:
    """A roll, a vendor gap day or a missing 08:20 bar leaves the gap undefined."""
    rows = _session(FRI, 100.0, iid=1) + _session(MON, 99.0, iid=2)
    _, status = M.gaps(M.build_table(_bars(rows)), D_ZN, frozenset())
    assert status[1] == M.GAP_ROLL
    thu = date(2015, 3, 5)
    rows = _session(thu, 100.0) + _session(MON, 99.0)
    _, status = M.gaps(M.build_table(_bars(rows)), D_ZN, frozenset({M.eday(FRI)}))
    assert status[1] == M.GAP_DATA
    mon = [r for r in _session(MON, 99.0) if r[1] != M.M0820]
    _, status = M.gaps(M.build_table(_bars(_session(FRI, 100.0) + mon)), D_ZN, frozenset())
    assert status[1] == M.GAP_NO_0820


def test_closure_after_weekday_holiday() -> None:
    """The session after a weekday closure is a closure session."""
    wed, fri = date(2015, 12, 23), date(2015, 12, 25)
    rows = _session(wed, 100.0) + _session(date(2015, 12, 24), 100.0, last=794)
    rows += _session(date(2015, 12, 28), 100.0)
    tab = M.build_table(_bars(rows))
    closure = M.closure_flags(tab.days, M.ny_days(tab))
    assert list(closure) == [True, False, True]  # 28th is a Monday; Christmas Friday absent
    assert M.eday(fri) not in M.ny_days(tab)


def test_prior_median_is_strictly_causal() -> None:
    """The threshold uses earlier gaps only."""
    rng = np.random.default_rng(1)
    g = rng.normal(size=40)
    g[[3, 17]] = np.nan
    med = M.prior_median_abs(g, window=5)
    fin = np.flatnonzero(np.isfinite(g))
    k = fin[10]
    assert med[k] == pytest.approx(np.median(np.abs(g[fin[5:10]])))
    assert np.isnan(med[fin[4]])
    assert np.isfinite(med[fin[5]])
    g2 = g.copy()
    g2[k:] = 1e6
    assert M.prior_median_abs(g2, window=5)[k] == med[k]  # own and later values unused
    idx = pd.date_range("2015-01-01", periods=40, freq="D")
    frame = pd.DataFrame({"g": g}, index=idx)
    assert_causal(
        lambda f: pd.Series(M.prior_median_abs(f["g"].to_numpy(), window=5), index=f.index),
        frame,
    )


def test_fade_side_and_filter() -> None:
    """A yield rise is faded by buying the future; no trade before 250 gaps."""
    n = 300
    rng = np.random.default_rng(2)
    days = [date(2014, 1, 1) + pd.Timedelta(days=i) for i in range(n)]
    rows = []
    price = 100.0
    for i, d in enumerate(days):
        price *= 1.0 + 0.001 * rng.normal()
        rows += [(d, m, price, 1) for m in (M.M0820, M.M0821, M.M1100, M.M1500)]
        if i == n - 1:
            rows[-4] = (d, M.M0820, price * 0.98, 1)  # a large yield rise into the last 08:20
    tab = M.build_table(_bars(rows))
    dec = M.gap_decisions(tab, D_ZN, frozenset(tab.days.tolist()), frozenset())
    assert dec.g_bp[-1] > 0
    assert dec.side[-1] == 1.0  # fade a yield rise: buy the future
    assert np.all(dec.side[: M.MED_WIN + 1] == 0)  # no threshold before 250 earlier gaps
    taken = dec.side != 0
    assert np.all(np.abs(dec.g_bp[taken]) >= dec.med_bp[taken])


def test_trade_pnl_sign_and_missing_bar() -> None:
    """Long gains when the price rises; a missing exit bar skips the trade."""
    rows = [(MON, M.M0821, 100.0, 1), (MON, M.M1100, 101.0, 1), (TUE, M.M0821, 100.0, 1)]
    tab = M.build_table(_bars(rows))
    ff = M.ffill_rows(tab.price)
    rows_ = np.asarray([0, 0, 1], dtype=np.int64)
    t = M.make_trades(
        tab,
        ff,
        rows_,
        np.asarray([1.0, -1.0, 1.0]),
        entry_min=M.M0821,
        exit_min=np.full(3, M.M1100, dtype=np.int64),
        duration=D_ZN,
        tick=1 / 64,
    )
    assert t.skipped_missing_bar == 1  # Tuesday has no 11:00 bar
    assert t.gross_bp[0] == pytest.approx(1e4 * 0.01 / D_ZN)
    assert t.gross_bp[1] == pytest.approx(-1e4 * 0.01 / D_ZN)
    assert t.path_bp[0, -1] == t.gross_bp[0]
    assert t.path_bp[0, 0] == 0.0
    # stress: one tick of price in yield bp plus USD 2.50 over the contract DV01
    dv01 = 100.0 * 1000.0 * D_ZN * 1e-4
    assert t.stress_bp[0] == pytest.approx((1 / 64) / 100.0 * 1e4 / D_ZN + 2.5 / dv01)


def test_hol_events() -> None:
    """Early closes and full-closure eves are derived from bar existence."""
    thu, fri, mon = date(2016, 3, 24), date(2016, 3, 25), date(2016, 3, 28)
    wed = date(2016, 3, 23)
    rows = _session(wed, 100.0) + _session(thu, 100.0) + _session(mon, 100.0, last=779)
    tab = M.build_table(_bars(rows))
    ev = M.hol_events(tab, frozenset(), frozenset())
    assert list(ev.eve) == [False, True, False]  # Thursday before Good Friday
    assert list(ev.early) == [False, False, True]
    assert list(ev.unknown_next) == [False, False, True]  # Monday is the extract's last day
    ev2 = M.hol_events(tab, frozenset(), frozenset({M.eday(fri)}))
    assert not ev2.eve[1]
    ev3 = M.hol_events(tab, frozenset({M.eday(fri)}), frozenset())
    assert ev3.vendor_gap_next[1]
    assert not ev3.eve[1]
    assert M.last_bar_at_or_before(tab.price, M.M1500)[2] == 779


def test_corrupt_after_keeps_the_deciding_bar() -> None:
    """Corruption starts at the first bar closing after the decision."""
    bars = _bars(_session(MON, 100.0))
    t = M.decision_ns(M.eday(MON), M.M0820)
    c = M.corrupt_after(bars, t, np.random.default_rng(0), drop=False)
    changed = bars.minute[c.close != bars.close]
    assert changed.min() == M.M0821
    d = M.corrupt_after(bars, t, np.random.default_rng(0), drop=True)
    assert d.minute.max() == M.M0820


def test_stats_helpers() -> None:
    """Known answers for NW t, Holm and the HAC slope."""
    assert math.isnan(M.nw_t(np.asarray([1.0, 1.0])))
    x = np.asarray([1.0, -1.0] * 50) + 0.5
    assert M.nw_t(x, lag=0) == pytest.approx(0.5 / (x.std(ddof=0) / math.sqrt(100)))
    h = M.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert h == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})
    rng = np.random.default_rng(3)
    xv = rng.normal(size=500)
    y = -0.5 * xv + rng.normal(size=500)
    res = M.hac_slope(y, xv)
    assert res["slope"] == pytest.approx(-0.5, abs=0.1)
    assert res["t"] < -5
