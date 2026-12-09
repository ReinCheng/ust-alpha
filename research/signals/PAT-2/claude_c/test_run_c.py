"""Known-answer and causality tests of PAT-2 screener C (synthetic data only).

Run: ``uv run --locked pytest -q research/signals/PAT-2/claude_c``.
"""

import dataclasses
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))

import pat2c_bars as pb  # noqa: E402  (sibling modules of this study folder)
import pat2c_detect as pdet  # noqa: E402
import pat2c_sim as ps  # noqa: E402

TICK = 1 / 64


def _minutes(ts_ny: pd.DatetimeIndex, px: np.ndarray, sess: list[date]) -> pb.Minutes:
    """Synthetic one-contract minutes at New York times ``ts_ny`` with closes ``px``."""
    ts = ts_ny.tz_convert("UTC")
    n = len(px)
    return pb.Minutes(
        root="ZN",
        ts=np.asarray(ts.as_unit("ns").asi8, dtype=np.int64),
        o=px.copy(),
        h=px + TICK,
        lo=px - TICK,
        c=px.copy(),
        v=np.full(n, 100.0),
        sess=np.array([pb.day_int(d) for d in sess], dtype=np.int64),
        seg=np.zeros(n, dtype=np.int64),
        mod=np.asarray(ts_ny.hour * 60 + ts_ny.minute, dtype=np.int64),
        nyday=np.array([pb.day_int(d.date()) for d in ts_ny], dtype=np.int64),
        seg_tick=np.array([TICK]),
        seg_roll=np.array([False]),
    )


def _one_session() -> pb.Minutes:
    start = pd.Timestamp("2015-03-09 18:00", tz=pb.NY)  # Monday evening -> session Tuesday
    ts = pd.date_range(start, periods=23 * 60, freq="min")
    px = 128.0 + np.arange(len(ts)) * TICK / 8
    return _minutes(ts, px, [date(2015, 3, 10)] * len(ts))


def _bars(c: np.ndarray, rng: float = 0.1, size: str = "2h") -> pb.Bars:
    """Synthetic bars (one segment, 12 bars per session) from closes."""
    n = len(c)
    h, lo = c + rng, c - rng
    sess = (np.arange(n) // 12 + pb.day_int(date(2015, 1, 5))).astype(np.int64)
    return pb.Bars(
        size=size,
        seg=np.zeros(n, dtype=np.int64),
        sess=sess,
        bin=(np.arange(n) % 12).astype(np.int64),
        o=np.r_[c[0], c[:-1]],
        h=h,
        lo=lo,
        c=c,
        v=np.full(n, 100.0),
        i0=np.arange(n, dtype=np.int64),
        i1=np.arange(n, dtype=np.int64),
        end_ns=np.arange(n, dtype=np.int64) * 7_200_000_000_000,
        end_mod=np.full(n, 600, dtype=np.int64),
        end_off=np.full(n, 960, dtype=np.int64),
        atr_prev=pb.wilder_atr_prev(h.copy(), lo.copy(), c.copy()),
        rvol=np.full(n, 2.0),
        rvol_ok=np.ones(n, dtype=bool),
    )


def _fake(b: pb.Bars) -> tuple[pb.Minutes, pb.SessionLevels]:
    sess = np.unique(b.sess)
    k = len(sess)
    nan = np.full(k, np.nan)
    m = pb.Minutes(
        root="ZN",
        ts=np.zeros(1, dtype=np.int64),
        o=np.zeros(1),
        h=np.zeros(1),
        lo=np.zeros(1),
        c=np.zeros(1),
        v=np.zeros(1),
        sess=np.zeros(1, dtype=np.int64),
        seg=np.zeros(1, dtype=np.int64),
        mod=np.zeros(1, dtype=np.int64),
        nyday=np.zeros(1, dtype=np.int64),
        seg_tick=np.array([TICK]),
        seg_roll=np.array([False]),
    )
    lev = pb.SessionLevels(
        sess=sess,
        seg=np.zeros(k, dtype=np.int64),
        open_px=nan,
        rth_h=nan,
        rth_l=nan,
        glx_h=nan,
        glx_l=nan,
        on_h=nan,
        on_l=nan,
    )
    return m, lev


def _path(points: list[tuple[int, float]]) -> np.ndarray:
    """Piecewise-linear closes through (bar, price) knots."""
    xs, ys = zip(*points, strict=True)
    return np.interp(np.arange(xs[-1] + 1), xs, ys)


def _detect(c: np.ndarray) -> pdet.Detector:
    b = _bars(c)
    m, lev = _fake(b)
    det = pdet.Detector("ZN", b, m, lev)
    det.run()
    return det


# ------------------------------------------------------------------------------ seal and bars


def test_seal_refused() -> None:
    """Reads ending on or after 2025-01-01 are refused."""
    assert pb.check_end(date(2024, 12, 31)) == date(2024, 12, 31)
    with pytest.raises(ValueError, match="sealed"):
        pb.check_end(date(2025, 1, 1))


def test_bar_anchoring_2h_4h_daily() -> None:
    """2 h bars end at 20:00 ... 16:00 and a 17:00 stub; daily bars stop before 15:00."""
    m = _one_session()
    b2 = pb.build_bars(m, "2h")
    assert len(b2) == 12
    assert list(b2.end_mod[:3]) == [20 * 60, 22 * 60, 0]
    assert list(b2.end_mod[-2:]) == [16 * 60, 17 * 60]
    b4 = pb.build_bars(m, "4h")
    assert len(b4) == 6
    assert int(b4.end_mod[4]) == 14 * 60
    bd = pb.build_bars(m, "1d")
    assert len(bd) == 1
    last_in = m.c[m.mod == 14 * 60 + 59][0]
    assert bd.c[0] == last_in
    assert int(pd.Timestamp(int(bd.end_ns[0]), tz="UTC").tz_convert(pb.NY).hour) == 15


def test_wilder_atr_uses_previous_bar() -> None:
    """ATR at t is the Wilder ATR of bar t-1 (NaN until 15 bars exist)."""
    c = np.full(30, 100.0)
    atr = pb.wilder_atr_prev(c + 0.5, c - 0.5, c)
    assert np.isnan(atr[:14]).all()
    assert atr[14] == pytest.approx(1.0)
    assert atr[29] == pytest.approx(1.0)


def test_observed_tick() -> None:
    """The tick is the smallest step between distinct prices."""
    assert pb.observed_tick(np.array([100.0, 100 + 3 / 64, 100 + 5 / 64])) == pytest.approx(2 / 64)


# ------------------------------------------------------------------------------ zigzag


def test_zigzag_pivot_known_only_after_reversal() -> None:
    """A swing high is confirmed on the first bar whose low is 2 ATR below it, not before."""
    c = _path([(0, 100.0), (20, 100.0), (30, 103.0), (45, 99.0)])
    b = _bars(c)
    piv = pdet.zigzag_pivots(b.h, b.lo, b.atr_prev)
    high = next(p for p in piv if p.kind == 1 and p.ip == 30)
    a = b.atr_prev[high.ik]
    assert b.lo[high.ik] <= b.h[30] - 2 * a
    assert all(b.lo[j] > b.h[30] - 2 * b.atr_prev[j] for j in range(31, high.ik))


def test_zigzag_causal_on_random_walk() -> None:
    """Pivots from a truncated series equal the full series' pivots known before the cut."""
    rng = np.random.default_rng(7)
    c = 100 + np.cumsum(rng.normal(0, 0.1, 2000))
    b = _bars(c)
    full = pdet.zigzag_pivots(b.h, b.lo, b.atr_prev)
    cut = 1234
    part = pdet.zigzag_pivots(b.h[:cut], b.lo[:cut], b.atr_prev[:cut])
    assert part == [p for p in full if p.ik < cut]


# ------------------------------------------------------------------------------ patterns


def test_head_and_shoulders_top_confirms_on_neckline_close() -> None:
    """A clean H&S top gives one CP01 short on the first close below the neckline."""
    c = _path(
        [
            (0, 99.0),
            (20, 99.0),
            (36, 103.0),
            (42, 101.5),
            (56, 105.0),
            (70, 101.5),
            (76, 103.0),
            (100, 97.0),
        ]
    )
    det = _detect(c)
    hs = [s for s in det.signals if s.cp == "CP01"]
    assert len(hs) == 1
    s = hs[0]
    assert s.d == -1
    neck = 101.5 - 0.1
    assert c[s.t] <= neck - TICK
    assert c[s.t - 1] > neck - TICK
    assert s.stop == pytest.approx(103.1 + TICK)
    assert s.target == pytest.approx(s.brk - s.ht)
    assert det.counts["CP01"].detected == 1


def test_double_bottom_long_on_close_above_peak() -> None:
    """A double bottom confirms long on the first close above the peak between the lows."""
    c = _path([(0, 104.0), (20, 104.0), (36, 100.0), (46, 102.5), (56, 100.05), (80, 106.0)])
    det = _detect(c)
    db = [s for s in det.signals if s.cp == "CP04"]
    assert len(db) == 1
    assert db[0].d == 1
    assert c[db[0].t] >= 102.6 + TICK > c[db[0].t - 1]


def test_detector_is_causal() -> None:
    """Signals on bars before a cut do not change when later bars are added."""
    rng = np.random.default_rng(11)
    c = 120 + np.cumsum(rng.normal(0, 0.12, 3000))
    full = _detect(c)
    cut = 1900
    part = _detect(c[:cut])

    def key(s: pdet.Signal) -> tuple[object, ...]:
        tgt = round(s.target, 9) if math.isfinite(s.target) else None
        return (s.cp, s.t, s.d, round(s.stop, 9), tgt, s.lt)

    a = [key(s) for s in full.signals if s.t < cut - 1]
    b = [key(s) for s in part.signals if s.t < cut - 1]
    assert a == b
    assert len(a) > 50


def test_precedence_keeps_hs_over_double_and_swing() -> None:
    """On one bar and side, H&S wins over a double top and a swing break."""
    base = {
        "t": 5,
        "d": -1,
        "close": 1.0,
        "stop": 2.0,
        "target": 0.0,
        "lt": 6,
        "ht": 1.0,
        "brk": 1.0,
        "far": 2.0,
        "ip_first": 0,
        "atr": 0.1,
    }
    sigs = [pdet.Signal(cp=cp, **base) for cp in ("CP03", "CP01", "CP23", "CP21")]
    kept = {s.cp for s in pdet.Detector._precedence(sigs)}
    assert kept == {"CP01", "CP21"}


# ------------------------------------------------------------------------------ entries and fills


def test_quiet_windows() -> None:
    """10:00 is blocked every day, 12:00 is free, FOMC days block 14:00, auctions 12:30-13:30."""
    day = pb.day_int(date(2015, 3, 18))
    cal = ps.Calendar(fomc_from={day: 13 * 60 + 30}, auctions=frozenset({day + 1}))
    assert ps.blocked(cal, day - 1, 10 * 60)
    assert not ps.blocked(cal, day - 1, 12 * 60)
    assert ps.blocked(cal, day, 14 * 60)
    assert not ps.blocked(cal, day - 1, 14 * 60)
    assert ps.blocked(cal, day + 1, 13 * 60)
    assert not ps.blocked(cal, day + 1, 12 * 60)


def _sig(d: int, stop: float, target: float) -> pdet.Signal:
    return pdet.Signal(
        cp="CP21",
        t=0,
        d=d,
        close=100.0,
        stop=stop,
        target=target,
        lt=6,
        ht=1.0,
        brk=100.0,
        far=math.nan,
        ip_first=0,
        atr=0.5,
    )


def test_h2_swaps_levels_and_risk_cap() -> None:
    """H2 fades: other side, stop at H1's target, target at H1's stop; 3-ATR risk cap."""
    s = _sig(1, 99.5, 101.0)
    assert ps.hypothesis_levels(s, "H1") == (1, 99.5, 101.0)
    assert ps.hypothesis_levels(s, "H2") == (-1, 101.0, 99.5)
    assert ps.risk_ok(s)
    assert not ps.risk_ok(_sig(1, 98.0, 101.0))  # 2 points > 3 x 0.5
    assert not ps.risk_ok(_sig(1, 100.5, 101.0))  # stop on the wrong side


def test_exit_scan_stop_target_and_time() -> None:
    """Stop: worse of stop and open minus a tick; target needs a trade-through; tie -> stop."""
    ts = pd.date_range("2015-03-10 10:00", periods=6, freq="min", tz=pb.NY)
    px = np.array([100.0, 100.0, 100.0, 100.0, 100.0, 100.0])
    m = _minutes(ts, px, [date(2015, 3, 10)] * 6)
    m = dataclasses.replace(
        m,
        lo=np.array([99.9, 99.9, 99.4, 99.9, 99.9, 99.9]),
        o=np.array([100.0, 100.0, 99.45, 100.0, 100.0, 100.0]),
    )
    i, fill, why = ps.exit_scan(m, 0, 5, 1, 99.5, math.nan, TICK)
    assert (i, why) == (2, "stop")
    assert fill == pytest.approx(99.45 - TICK)
    m2 = dataclasses.replace(
        m, lo=np.full(6, 99.9), h=np.array([100, 100, 100.5, 100.53, 100, 100])
    )
    i, fill, why = ps.exit_scan(m2, 0, 5, 1, 99.0, 100.5, TICK)
    assert (i, fill, why) == (3, 100.5, "target")  # 100.5 + one tick first traded at minute 3
    i, fill, why = ps.exit_scan(m2, 0, 5, 1, 99.0, 102.0, TICK)
    assert (i, fill, why) == (5, 100.0, "time")
    m3 = dataclasses.replace(
        m,
        lo=np.array([99.9, 99.4, 99.9, 99.9, 99.9, 99.9]),
        h=np.array([100, 101.0, 100, 100, 100, 100]),
    )
    assert ps.exit_scan(m3, 0, 5, 1, 99.5, 100.5, TICK)[2] == "stop"


def test_on_grid_rounds_away_from_entry() -> None:
    """Stops and targets go to the tick grid, away from the entry."""
    assert ps.on_grid(99.51, -1, TICK) == pytest.approx(99.5)
    assert ps.on_grid(100.51, 1, TICK) == pytest.approx(100.515625)
    assert ps.on_grid(100.5, 1, TICK) == pytest.approx(100.5)


def test_booking_on_marks() -> None:
    """A trade spanning two marks books three pieces that sum to the price change."""
    marks = pb.Marks(
        sess=np.array([1, 2, 3, 4], dtype=np.int64),
        minute=np.arange(4, dtype=np.int64),
        ns=np.array([100, 200, 300, 400], dtype=np.int64),
        px=np.array([10.0, 11.0, 12.5, 12.0]),
        seg=np.zeros(4, dtype=np.int64),
    )
    tr = ps.Trade(
        cp="CP21",
        hyp="H1",
        t=0,
        d=-1,
        entry_min=0,
        exit_min=0,
        entry_ns=150,
        exit_ns=350,
        entry_px=10.5,
        exit_px=12.25,
        reason="time",
    )
    bk = ps.book([tr], marks, np.full(4, 2.0))
    assert bk.gross_bp.tolist() == pytest.approx([0.0, -1.0, -3.0, 0.5])
    assert bk.trade_gross_bp[0] == pytest.approx(-(12.25 - 10.5) * 2.0)
    assert bk.orders.tolist() == [0, 1, 0, 1]
