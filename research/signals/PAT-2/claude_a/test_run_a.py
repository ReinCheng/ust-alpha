"""Tests for PAT-2 screener A: pivot causality, detection causality, the seal, and fills.

Run: ``uv run --locked pytest research/signals/PAT-2/claude_a/test_run_a.py``.
"""

import math
import sys
from dataclasses import replace
from datetime import date, datetime, time, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
import run_a as ra

TICK = ra.TICK["ZN"]


def _sessions(n: int) -> list[date]:
    out: list[date] = []
    d = date(2015, 1, 5)
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def make_minutes(n_sessions: int = 30, seed: int = 7, vol_ticks: float = 1.6) -> ra.Minutes:
    """Synthetic ZN front minutes 18:00 (prior day) to 17:00 New York, one contract."""
    rng = np.random.default_rng(seed)
    sess = _sessions(n_sessions)
    starts: list[int] = []
    sidx: list[int] = []
    mods: list[int] = []
    on: list[bool] = []
    for i, d in enumerate(sess):
        t0 = pd.Timestamp(datetime.combine(d - timedelta(days=1), time(18, 0)), tz=ra.NY)
        for k in range(23 * 60):
            ts = t0 + pd.Timedelta(minutes=k)
            starts.append(int(ts.tz_convert("UTC").value))
            sidx.append(i)
            mods.append(ts.hour * 60 + ts.minute)
            on.append(ts.date() == d)
    n = len(starts)
    steps = np.round(rng.standard_normal(n) * vol_ticks) * TICK
    c = 125.0 + np.cumsum(steps)
    o = np.r_[125.0, c[:-1]]
    h = np.maximum(o, c) + rng.integers(0, 2, n) * TICK
    lo = np.minimum(o, c) - rng.integers(0, 2, n) * TICK
    return ra.Minutes(
        root="ZN",
        start=np.asarray(starts, dtype=np.int64),
        o=o,
        h=h,
        lo=lo,
        c=c,
        v=rng.integers(1, 50, n).astype(float),
        sess=np.asarray(sidx, dtype=np.int64),
        contract=np.full(n, 1, dtype=np.int64),
        mod=np.asarray(mods, dtype=np.int64),
        on_day=np.asarray(on),
        sessions=sess,
    )


def empty_cal() -> ra.Calendars:
    """No events."""
    return ra.Calendars(fomc_from={}, auctions=frozenset(), bls=frozenset())


def cut_bars(b: ra.Bars, n: int) -> ra.Bars:
    """The first ``n`` bars (what was known at the close of bar n-1)."""
    kw = {f: getattr(b, f)[:n] for f in b.__dataclass_fields__ if f != "size"}
    return ra.Bars(size=b.size, **kw)


def test_zigzag_pivots_never_change_after_confirmation() -> None:
    """Pivots known at bar T are identical whether or not later bars exist."""
    m = make_minutes()
    b = ra.build_bars(m, 5)
    h, lo, a = b.h.tolist(), b.lo.tolist(), b.atr_prev.tolist()
    full = ra.zigzag(h, lo, a, 0, len(h))
    assert len(full.kind) > 20
    for cut in (300, 777, 1500, len(h) - 1):
        part = ra.zigzag(h, lo, a, 0, cut)
        known = [i for i, tk in enumerate(full.tk) if tk < cut]
        assert len(part.kind) == len(known)
        for i in known:
            assert (part.kind[i], part.price[i], part.tp[i], part.tk[i]) == (
                full.kind[i],
                full.price[i],
                full.tp[i],
                full.tk[i],
            )
    for k, p, tp, tk in zip(full.kind, full.price, full.tp, full.tk, strict=True):
        assert tk > tp  # confirmed strictly after the extreme printed
        assert p == (b.h[tp] if k == 1 else b.lo[tp])


def test_zigzag_threshold_uses_previous_atr() -> None:
    """A swing high is confirmed only once a low is k x ATR(t-1) below it."""
    m = make_minutes(seed=3)
    b = ra.build_bars(m, 15)
    pv = ra.zigzag(b.h.tolist(), b.lo.tolist(), b.atr_prev.tolist(), 0, len(b.h))
    for k, p, tk in zip(pv.kind, pv.price, pv.tk, strict=True):
        a = b.atr_prev[tk]
        if k == 1:
            assert b.lo[tk] <= p - ra.K_ZZ * a
        else:
            assert b.h[tk] >= p + ra.K_ZZ * a


@pytest.mark.parametrize("size", [5, 15, 60])
def test_detection_is_causal(size: int) -> None:
    """Confirmations up to bar T do not change when bars after T are removed."""
    m = make_minutes(n_sessions=40, seed=11, vol_ticks=2.0)
    si = ra.session_info(m, empty_cal())
    b = ra.build_bars(m, size)
    full, _, _ = ra.detect_series(b, "ZN", si, lambda t: True)
    assert len(full) > 10
    cols = ["pid", "t", "d", "stop", "target", "L", "B"]
    for frac in (0.4, 0.7):
        n = int(len(b.c) * frac)
        part, _, _ = ra.detect_series(cut_bars(b, n), "ZN", si, lambda t: True)
        f = full.loc[full["t"] < n - 1, cols].sort_values(["t", "pid"]).reset_index(drop=True)
        p = part.loc[part["t"] < n - 1, cols].sort_values(["t", "pid"]).reset_index(drop=True)
        pd.testing.assert_frame_equal(f, p)


def test_pivots_used_only_after_their_confirmation() -> None:
    """Every pivot of a pivot pattern was confirmed at or before the confirmation bar."""
    m = make_minutes(n_sessions=40, seed=5, vol_ticks=2.0)
    si = ra.session_info(m, empty_cal())
    b = ra.build_bars(m, 5)
    pv = ra.zigzag(b.h.tolist(), b.lo.tolist(), b.atr_prev.tolist(), 0, len(b.h))
    known = {(tp, k): tk for tp, k, tk in zip(pv.tp, pv.kind, pv.tk, strict=True)}
    conf, _, _ = ra.detect_series(b, "ZN", si, lambda t: True)
    piv_pats = {
        "CP01",
        "CP02",
        "CP03",
        "CP04",
        "CP05",
        "CP06",
        "CP07",
        "CP08",
        "CP09",
        "CP10",
        "CP13",
        "CP14",
        "CP15",
        "CP16",
        "CP18",
        "CP23",
    }
    checked = 0
    for r in conf.itertuples(index=False):
        if r.pid not in piv_pats:
            continue
        for tp, k, _p in r.piv:
            assert known[tp, k] <= r.t
            checked += 1
    assert checked > 0


def test_seal_refuses_2025() -> None:
    """No partition at or after the shared seal can be requested."""
    with pytest.raises(ra.SealError):
        ra.load_minutes("ZN", [2024, 2025])
    assert ra.years_for("stage2")[-1] == 2024
    assert ra.years_for("development")[-1] == 2018


@pytest.mark.localdata
def test_loaded_sessions_before_seal() -> None:
    """The latest loaded session of the stage-2 years is before 2025-01-01."""
    p = ra.data_dir() / "norm" / "v1" / "ohlcv-1m" / "root=ZN" / "year=2024"
    if not p.exists():
        pytest.skip("local data not available")
    m = ra.load_minutes("ZN", [2024])
    assert max(m.sessions) < ra.SEAL


def _one_trade_setup() -> tuple[ra.Minutes, ra.Bars, ra.SessionInfo, int]:
    m = make_minutes(n_sessions=3, seed=1, vol_ticks=0.0)
    si = ra.session_info(m, empty_cal())
    b = ra.build_bars(m, 5)
    # a 5-minute bar closing at 11:00 New York on the second session
    s = 1
    t = int(np.flatnonzero((b.sess == s) & (b.tod == 660))[0])
    return m, b, si, t


def _row(
    b: ra.Bars, t: int, d: int, stop: float, target: float, *, length: int = 6
) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "t": t,
                "d": d,
                "stop": stop,
                "target": target,
                "L": length,
                "close_ns": int(b.close_ns[t]),
                "sess": int(b.sess[t]),
                "npiv": 0,
            }
        ]
    )


def _minute_index(m: ra.Minutes, day: date, hh: int, mm: int) -> int:
    ts = int(pd.Timestamp(datetime.combine(day, time(hh, mm)), tz=ra.NY).tz_convert("UTC").value)
    return int(np.searchsorted(m.start, ts))


def test_entry_fills_at_close_of_next_minute_and_time_stop() -> None:
    """Entry = close of the minute starting at the bar close; time stop one minute after."""
    m, b, si, t = _one_trade_setup()
    day = m.sessions[1]
    i_fill = _minute_index(m, day, 11, 0)
    m.c[i_fill] = 126.0
    m.c[i_fill + 1 :] = 126.0
    m.o[i_fill + 1 :] = 126.0
    m.h[i_fill + 1 :] = 126.0
    m.lo[i_fill + 1 :] = 126.0
    i_exit = _minute_index(m, day, 11, 30)  # bar t+6 closes 11:30; exit = close of 11:30 minute
    m.c[i_exit] = 126.5
    tr = ra.simulate(_row(b, t, 1, 120.0, math.nan), "H1", m, b, si, "ZN")
    assert len(tr) == 1
    assert tr[0].entry == 126.0
    assert tr[0].exit == 126.5
    assert tr[0].reason == "time"
    assert tr[0].gross_bp == pytest.approx((126.5 / 126.0 - 1) * 1e4 / ra.DURATION["ZN"])


def test_stop_fills_at_worse_of_stop_and_open_plus_tick_and_wins_ties() -> None:
    """A long stop fills at min(stop, open) - tick; stop beats target in the same minute."""
    m, b, si, t = _one_trade_setup()
    day = m.sessions[1]
    i0 = _minute_index(m, day, 11, 0)
    for arr in (m.o, m.h, m.lo, m.c):
        arr[i0:] = 126.0
    k = _minute_index(m, day, 11, 7)
    m.o[k], m.lo[k], m.h[k], m.c[k] = 125.5, 125.0, 127.0, 125.2  # gaps through the stop
    tr = ra.simulate(_row(b, t, 1, 125.75, 126.5), "H1", m, b, si, "ZN")
    assert tr[0].reason == "stop"
    assert tr[0].exit == 125.5 - TICK
    # the fade (H2) swaps: stop at 126.5, target at 125.75 -> its stop (high 127) also hits
    tr2 = ra.simulate(_row(b, t, 1, 125.75, 126.5), "H2", m, b, si, "ZN")
    assert tr2[0].side == -1
    assert tr2[0].reason == "stop"
    assert tr2[0].exit == max(126.5, 125.5) + TICK


def test_target_needs_trade_through_by_one_tick() -> None:
    """A long target at X fills only when a minute's high reaches X + tick, at X."""
    m, b, si, t = _one_trade_setup()
    day = m.sessions[1]
    i0 = _minute_index(m, day, 11, 0)
    for arr in (m.o, m.h, m.lo, m.c):
        arr[i0:] = 126.0
    k1 = _minute_index(m, day, 11, 3)
    m.h[k1] = 126.5  # touches the target only
    k2 = _minute_index(m, day, 11, 9)
    m.h[k2] = 126.5 + TICK
    tr = ra.simulate(_row(b, t, 1, 125.0, 126.5), "H1", m, b, si, "ZN")
    assert tr[0].reason == "target"
    assert tr[0].exit == 126.5
    assert tr[0].t_out == int(m.start[k2]) + ra.MIN


def test_forced_flat_at_1455_and_one_position_at_a_time() -> None:
    """Positions close at the 14:55 minute; a second signal while busy is ignored."""
    m, b, si, _ = _one_trade_setup()
    day = m.sessions[1]
    t = int(np.flatnonzero((b.sess == 1) & (b.tod == 14 * 60 + 30))[0])
    i_flat = _minute_index(m, day, 14, 54)  # the minute ending at 14:55
    m.c[i_flat] = 130.0
    rows = pd.concat(
        [_row(b, t, 1, 100.0, math.nan, length=60), _row(b, t + 1, -1, 200.0, math.nan, length=60)],
        ignore_index=True,
    )
    tr = ra.simulate(rows, "H1", m, b, si, "ZN")
    assert len(tr) == 1
    assert tr[0].reason == "flat"
    assert tr[0].exit == 130.0


def test_quiet_windows_block_entries() -> None:
    """Eligibility removes confirmations inside quiet windows and outside 08:20-14:30."""
    m = make_minutes(n_sessions=25, seed=2)
    si = ra.session_info(m, empty_cal())
    b = ra.build_bars(m, 5)
    rows = []
    for tod in (8 * 60 + 45, 9 * 60 + 15, 10 * 60, 11 * 60, 14 * 60 + 35):
        t = int(np.flatnonzero((b.sess == 20) & (b.tod == tod))[0])
        rows.append(
            {
                "pid": "CP21",
                "t": t,
                "d": 1,
                "stop": b.c[t] - 0.5 * b.atr_prev[t],
                "target": math.nan,
                "vol": False,
            }
        )
    df = ra.eligibility(pd.DataFrame(rows), b, si, m, "ZN")
    assert df["ok_win"].tolist() == [False, True, False, True, False]


def test_rvol_uses_prior_sessions_only() -> None:
    """Relative volume at a bar is unchanged when later sessions' volume changes."""
    m = make_minutes(n_sessions=30, seed=4)
    b1 = ra.build_bars(m, 15)
    m2 = replace(m, v=m.v.copy())
    m2.v[m2.sess >= 25] *= 50
    b2 = ra.build_bars(m2, 15)
    sel = b1.sess < 25
    np.testing.assert_array_equal(b1.rvol[sel], b2.rvol[sel])
