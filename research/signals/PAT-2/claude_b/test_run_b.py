# ruff: noqa: D103
# (test names state what each test checks)
"""Known-answer and causality tests for PAT-2 screener B (synthetic data only)."""

import math
import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

from pat2b_data import NY, Bars, Minutes, Sessions, infer_tick, wilder_atr_prev
from pat2b_detect import Conf, Result, _pivot_patterns, make_views, zigzag
from pat2b_sim import midnight_ns, precedence_filter, simulate
from run_b import floored_t, holm_pass

DAY = date(2015, 3, 4)


def _sessions(n: int = 1, tick: float = 1 / 64) -> Sessions:
    dates = tuple(pd.Timestamp(DAY) + pd.Timedelta(days=i) for i in range(n))
    return Sessions(
        dates=tuple(d.date() for d in dates),
        seg=np.zeros(n, dtype=np.int64),
        symbol=("ZNH5",) * n,
        tick=np.full(n, tick),
        regular=np.ones(n, dtype=bool),
        roll_skip=np.zeros(n, dtype=bool),
        blocked=(((480, 540), (570, 630)),) * n,
        rth_open=np.full(n, 125.0),
        start_ns=np.zeros(n, dtype=np.int64),
    )


def _bars_from_close(cl: np.ndarray, spread: float = 0.02) -> Bars:
    n = len(cl)
    op = np.r_[cl[0], cl[:-1]]
    hi = np.maximum(op, cl) + spread
    lo = np.minimum(op, cl) - spread
    seg = np.zeros(n, dtype=np.int64)
    return Bars(
        size=15,
        ts_close=np.arange(n, dtype=np.int64),
        close_mod=np.full(n, 600),
        sess=np.zeros(n, dtype=np.int64),
        seg=seg,
        bod=np.zeros(n, dtype=np.int64),
        op=op,
        hi=hi,
        lo=lo,
        cl=cl,
        vol=np.ones(n),
        atr_prev=wilder_atr_prev(hi, lo, cl, seg),
        rvol=np.ones(n),
    )


def test_wilder_atr_known_answer() -> None:
    hi = np.full(20, 2.0)
    lo = np.full(20, 1.0)
    cl = np.full(20, 1.5)
    atr = wilder_atr_prev(hi, lo, cl, np.zeros(20, dtype=np.int64))
    assert np.isnan(atr[:14]).all()
    assert atr[14] == pytest.approx(1.0)  # ATR through bar 13, used at bar 14
    assert atr[19] == pytest.approx(1.0)


def test_infer_tick() -> None:
    px = np.array([100.0, 100 + 1 / 128, 100 + 3 / 128])
    assert infer_tick(px, 1 / 256) == pytest.approx(1 / 128)
    assert infer_tick(np.array([100.0, 100 + 1 / 256]), 1 / 256) == pytest.approx(1 / 256)


def test_zigzag_pivots_dated_at_confirmation() -> None:
    cl = np.r_[np.linspace(100, 101, 20), np.linspace(101, 99, 20), np.linspace(99, 100.5, 20)]
    b = _bars_from_close(cl)
    pp, pt, pk, py, *_ = zigzag(b.hi, b.lo, b.atr_prev, b.seg)
    assert len(pp) >= 2
    for p, t, k, y in zip(pp, pt, pk, py, strict=True):
        assert k > t  # known strictly after the extreme printed
        if y == 1:
            assert b.lo[k] <= p - 2.0 * b.atr_prev[k] + 1e-12
            assert b.hi[t] == p


def _rw(seed: int, n: int = 3000) -> np.ndarray:
    rng = np.random.default_rng(seed)
    return 120 + np.cumsum(rng.normal(0, 0.05, n))


@pytest.mark.parametrize("cut", [900, 1700, 2500])
def test_pivot_patterns_are_causal(cut: int) -> None:
    """Confirmations up to bar ``cut`` are identical when the later bars do not exist."""
    cl = _rw(7)
    full = _bars_from_close(cl)
    sess = _sessions()

    def run(b: Bars) -> list[tuple[str, int, int, float]]:
        res = Result()
        for v in make_views(b, sess):
            _pivot_patterns(v, res)
        return sorted((c.pattern, c.t, c.d, round(c.stop, 9)) for c in res.confs if c.t <= cut)

    short = Bars(
        **{
            f: (
                getattr(full, f)[: cut + 1]
                if isinstance(getattr(full, f), np.ndarray)
                else getattr(full, f)
            )
            for f in Bars.__dataclass_fields__
        }
    )
    a, b_ = run(full), run(short)
    assert a == b_
    assert len(a) > 0


def test_head_and_shoulders_top_confirms_short() -> None:
    # prior rise, LS, T1, head, T2, RS, then a break of the neckline
    knots = [(0, 97.0), (30, 103.0), (38, 101.0), (48, 104.6), (58, 101.0), (66, 103.0), (80, 99.0)]
    t = np.arange(81)
    cl = np.interp(t, [k[0] for k in knots], [k[1] for k in knots])
    b = _bars_from_close(cl, spread=0.05)
    b = replace(b, atr_prev=np.full(81, 0.4))
    res = Result()
    for v in make_views(b, _sessions()):
        _pivot_patterns(v, res)
    hs = [c for c in res.confs if c.pattern == "CP01"]
    assert len(hs) == 1
    c = hs[0]
    assert c.d == -1
    assert b.cl[c.t] <= c.level - 1 / 64
    assert c.stop == pytest.approx(103.0 + 0.05 + 1 / 64)  # right shoulder high + one tick
    assert c.target == pytest.approx(c.level - c.ht)


def _one_day_market(
    path: list[tuple[int, float, float, float, float]],
) -> tuple[Bars, Minutes, Sessions]:
    """One bar closing at 11:00 NY and one-minute bars (mod, o, h, l, c) after it."""
    sess = _sessions()
    mid = int(midnight_ns(sess)[0])
    mods = np.array([p[0] for p in path], dtype=np.int64)
    m = Minutes(
        ts=mid + mods * 60_000_000_000,
        mod=mods,
        sess=np.zeros(len(path), dtype=np.int64),
        op=np.array([p[1] for p in path]),
        hi=np.array([p[2] for p in path]),
        lo=np.array([p[3] for p in path]),
        cl=np.array([p[4] for p in path]),
        vol=np.ones(len(path)),
    )
    tau = mid + 660 * 60_000_000_000
    bars = Bars(
        size=15,
        ts_close=np.array([tau]),
        close_mod=np.array([660]),
        sess=np.zeros(1, dtype=np.int64),
        seg=np.zeros(1, dtype=np.int64),
        bod=np.zeros(1, dtype=np.int64),
        op=np.array([125.0]),
        hi=np.array([125.1]),
        lo=np.array([124.9]),
        cl=np.array([125.0]),
        vol=np.ones(1),
        atr_prev=np.array([0.2]),
        rvol=np.ones(1),
    )
    return bars, m, sess


def _conf(d: int, stop: float, target: float) -> Conf:
    return Conf(
        pattern="CP03",
        t=0,
        d=d,
        stop=stop,
        target=target,
        hold=78,
        ht=0.2,
        first=0,
        vol_ok=True,
        level=125.0,
    )


def test_stop_fills_at_worse_of_stop_and_open_plus_tick() -> None:
    tk = 1 / 64
    path = [
        (659, 125.0, 125.0, 125.0, 125.0),
        (660, 125.0, 125.02, 124.98, 125.0),
        (661, 124.70, 124.72, 124.60, 124.65),
    ]  # gap through the stop at 124.8
    bars, m, sess = _one_day_market(path)
    tr = simulate([_conf(1, 124.8, 125.5)], bars, m, sess, "ZN", "H1", midnight_ns(sess))
    assert tr.exit_kind == ("stop",)
    exit_px = 124.70 - tk
    assert tr.gross_bp[0] == pytest.approx((exit_px / 125.0 - 1) * 1e4 / 6.3)


def test_target_needs_trade_through_and_h2_mirrors() -> None:
    tk = 1 / 64
    path = [
        (660, 125.0, 125.0, 125.0, 125.0),
        (661, 125.0, 125.2, 125.0, 125.1),  # touch only
        (662, 125.1, 125.2 + tk, 125.1, 125.15),
    ]
    path += [(663 + i, 125.15, 125.15, 125.15, 125.15) for i in range(300)]
    bars, m, sess = _one_day_market(path)
    tr1 = simulate([_conf(1, 124.8, 125.2)], bars, m, sess, "ZN", "H1", midnight_ns(sess))
    assert tr1.exit_kind == ("target",)
    assert tr1.gross_bp[0] == pytest.approx((125.2 / 125.0 - 1) * 1e4 / 6.3)
    # H2: short with H1's target (125.2) as a stop order: triggered on the touch at 661
    tr2 = simulate([_conf(1, 124.8, 125.2)], bars, m, sess, "ZN", "H2", midnight_ns(sess))
    assert tr2.exit_kind == ("stop",)
    assert tr2.side[0] == -1
    assert tr2.gross_bp[0] == pytest.approx(-((125.2 + tk) / 125.0 - 1) * 1e4 / 6.3)


def test_forced_exit_before_quiet_window_and_1400_flat() -> None:
    path = [
        (660 + i, 125.0 + i * 1e-4, 125.0 + i * 1e-4, 125.0 + i * 1e-4, 125.0 + i * 1e-4)
        for i in range(300)
    ]
    bars, m, sess = _one_day_market(path)
    tr = simulate([_conf(1, 124.9, math.nan)], bars, m, sess, "ZN", "H1", midnight_ns(sess))
    assert tr.exit_kind == ("forced",)
    # flat at 14:55 = price at the close of the 14:54 minute (mod 894)
    assert tr.gross_bp[0] == pytest.approx(((125.0 + 234e-4) / 125.0 - 1) * 1e4 / 6.3)


def test_entry_window_and_risk_cap() -> None:
    path = [(660 + i, 125.0, 125.0, 125.0, 125.0) for i in range(300)]
    bars, m, sess = _one_day_market(path)
    far = _conf(1, 125.0 - 0.61, math.nan)  # 0.61 > 3 x ATR 0.2
    assert len(simulate([far], bars, m, sess, "ZN", "H1", midnight_ns(sess)).sess) == 0
    late = replace(bars, close_mod=np.array([875]))  # 14:35 decision: outside 08:20-14:30
    ok = _conf(1, 124.9, math.nan)
    assert len(simulate([ok], late, m, sess, "ZN", "H1", midnight_ns(sess)).sess) == 0


def test_precedence_keeps_hs_over_double() -> None:
    a = _conf(-1, 126.0, 124.0)
    hs = replace(a, pattern="CP01")
    dt = replace(a, pattern="CP03")
    other = replace(a, pattern="CP03", d=1)
    kept = precedence_filter([hs, dt, other])
    assert [c.pattern for c in kept] == ["CP01", "CP03"]
    assert kept[1].d == 1


def test_floored_t_and_holm() -> None:
    rng = np.random.default_rng(1)
    x = rng.normal(0.1, 1.0, 1500)
    t = floored_t(x)
    assert t <= x.mean() / (x.std(ddof=1) / math.sqrt(len(x))) + 1e-9
    assert holm_pass([5.0, 2.1, 0.5]) == [True, False, False]
    assert holm_pass([3.0, 2.9]) == [True, True]


def test_minutes_timezone_assumption() -> None:
    ts = pd.Timestamp("2015-03-04 11:00", tz=NY)
    assert int(midnight_ns(_sessions())[0]) + 660 * 60_000_000_000 == ts.tz_convert("UTC").value
