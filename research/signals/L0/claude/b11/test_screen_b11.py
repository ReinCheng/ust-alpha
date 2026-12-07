"""Synthetic known-answer and causality tests of the L0 batch-11 screen (I3, I4, I5).

Run: ``uv run --locked pytest research/signals/L0/claude/b11/test_screen_b11.py``.
"""

import importlib.util
import math
import sys
from datetime import date, datetime
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal

NY = ZoneInfo("America/New_York")


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b11.py")
    spec = importlib.util.spec_from_file_location("l0b11_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _start_ns(day: date, hh: int, mm: int) -> int:
    ts = pd.Timestamp(datetime(day.year, day.month, day.day, hh, mm), tz=NY)
    return int(ts.tz_convert("UTC").value)


def _epoch_day(d: date) -> int:
    return (d - date(1970, 1, 1)).days


def _grid(day: date, prices: dict[tuple[int, int], float]) -> M.Grid:
    starts = np.asarray([_start_ns(day, h, m) for h, m in prices], dtype=np.int64)
    days = np.full(len(starts), _epoch_day(day), dtype=np.int64)
    close = np.asarray(list(prices.values()), dtype=float)
    return M.build_grid(starts, days, close, np.ones(len(close)))[0]


def test_ffill_rows_keeps_leading_nan() -> None:
    """Forward fill inside a row; nothing before the first value."""
    a = np.array([[np.nan, 1.0, np.nan, 3.0, np.nan], [2.0, np.nan, np.nan, np.nan, 5.0]])
    out = M.ffill_rows(a)
    assert np.isnan(out[0, 0])
    np.testing.assert_allclose(out[0, 1:], [1.0, 1.0, 3.0, 3.0])
    np.testing.assert_allclose(out[1], [2.0, 2.0, 2.0, 2.0, 5.0])


def test_close_minutes_summer_and_previous_evening() -> None:
    """Close-time minutes in New York, negative for the previous evening."""
    day = date(2014, 7, 1)
    starts = np.asarray([_start_ns(day, 9, 59), _start_ns(date(2014, 6, 30), 18, 0)])
    cm = M.close_minutes(starts, np.full(2, _epoch_day(day), dtype=np.int64))
    assert cm.tolist() == [600, -359]


def test_walk_fills_next_minute_and_caps_at_1500() -> None:
    """Fill one minute after the decision, one trade at a time, exit by 15:00."""
    day = date(2015, 3, 10)
    px = {(9, m): 100.0 + 0.01 * m for m in range(60)}
    px |= {(14, m): 101.0 for m in range(50, 60)}
    g = _grid(day, px)
    # decision at the 09:10 close (bar starting 09:09): fill = close of the bar starting 09:10
    tr = M.walk(
        g,
        np.array([0, 0]),
        np.array([9 * 60 + 10, 9 * 60 + 12]),
        np.array([1.0, -1.0]),
        hold=5,
        duration=5.0,
        tick_by_year={2015: 0.01},
        point_usd=1000.0,
    )
    assert len(tr.gross_bp) == 1  # the second decision fills before the first exit
    assert tr.entry.tolist() == [9 * 60 + 11]
    assert tr.exit.tolist() == [9 * 60 + 16]
    entry, exit_ = 100.10, 100.15
    assert tr.gross_bp[0] == pytest.approx((exit_ / entry - 1) * 1e4 / 5.0)
    late = M.walk(
        g,
        np.array([0]),
        np.array([14 * 60 + 52]),
        np.array([1.0]),
        hold=30,
        duration=5.0,
        tick_by_year={2015: 0.01},
        point_usd=1000.0,
    )
    assert late.exit.tolist() == [15 * 60]


def test_walk_stress_is_tick_plus_fees() -> None:
    """Stress = one tick plus USD 2.50 a contract, in yield bp at USD 3k DV01."""
    day = date(2015, 3, 10)
    g = _grid(day, {(9, m): 100.0 for m in range(30)})
    tr = M.walk(
        g,
        np.array([0]),
        np.array([9 * 60 + 5]),
        np.array([1.0]),
        hold=5,
        duration=5.0,
        tick_by_year={2015: 0.01},
        point_usd=1000.0,
    )
    dv01 = 100.0 * 1000.0 * 5.0 * 1e-4
    assert tr.stress_extra_bp[0] == pytest.approx(0.01 / 100.0 * 1e4 / 5.0 + 2.5 / dv01)


def test_blocked_windows() -> None:
    """Event windows: [E, E+10) and [E, E+3], plus 10:00-10:10 every session."""
    d = date(2016, 1, 8)
    b = M.blocked([d], {d: [8 * 60 + 30]}, after=10, inclusive=False)[0]
    assert b[M.col(8 * 60 + 30)]
    assert b[M.col(8 * 60 + 39)]
    assert not b[M.col(8 * 60 + 40)]
    assert b[M.col(10 * 60 + 9)]
    assert not b[M.col(10 * 60 + 10)]
    b3 = M.blocked([d], {d: [13 * 60]}, after=3, inclusive=True)[0]
    assert b3[M.col(13 * 60 + 3)]
    assert not b3[M.col(13 * 60 + 4)]


def test_ge_calendar() -> None:
    """GE last trading day and symbol year."""
    assert M.ge_last_trade(2014, 3) == date(2014, 3, 17)
    assert M.ge_contract_year(0, 12, date(2010, 6, 1)) == 2010
    assert M.ge_contract_year(0, 12, date(2018, 12, 31)) == 2020
    assert M.ge_contract_year(8, 3, date(2018, 12, 31)) == 2028


def test_black76_gamma_matches_finite_difference() -> None:
    """Black-76 gamma equals the finite-difference slope of the call delta."""
    nd = __import__("statistics").NormalDist()

    def delta(f: float) -> float:
        st = 0.06 * math.sqrt(0.1)
        return nd.cdf((math.log(f / 126.0) + 0.5 * st * st) / st)

    h = 1e-4
    fd = (delta(125.5 + h) - delta(125.5 - h)) / (2 * h)
    g = M.black76_gamma(np.array([125.5]), np.array([126.0]), np.array([0.06]), np.array([0.1]))
    assert g[0] == pytest.approx(fd, rel=1e-5)


def test_prior_normalisers_are_causal() -> None:
    """Rolling sd, pooled sd and beta use earlier sessions only."""
    rng = np.random.default_rng(0)
    idx = pd.date_range("2015-01-01", periods=80, freq="D", tz="UTC")
    data = pd.DataFrame(rng.normal(size=(80, 3)), index=idx)

    def sd_fn(df: pd.DataFrame) -> pd.DataFrame:
        v = M.prior_same_time(df.to_numpy(), 20, 15, "std")
        return pd.DataFrame(v, index=df.index)

    def pooled(df: pd.DataFrame) -> pd.Series:
        x = df.to_numpy()
        return pd.Series(M.prior_pooled_sd(x, np.ones_like(x, dtype=bool), 20, 10), df.index)

    def beta(df: pd.DataFrame) -> pd.Series:
        x = df.to_numpy()
        v = M.prior_pooled_beta(x[:, :1], x[:, 1:2], np.ones((len(x), 1), dtype=bool), 20, 10)
        return pd.Series(v, df.index)

    assert_causal(sd_fn, data)
    assert_causal(pooled, data)
    assert_causal(beta, data)
    # the value at a session excludes that session
    v = M.prior_pooled_sd(data.to_numpy(), np.ones((80, 3), dtype=bool), 20, 10)
    assert v[30] == pytest.approx(float(data.to_numpy()[10:30].ravel().std(ddof=1)))


def test_prior_pooled_beta_known_answer() -> None:
    """Pooled OLS slope recovers a known beta."""
    x = np.tile(np.arange(5.0), (30, 1))
    y = 0.5 * x + 1.0
    b = M.prior_pooled_beta(y, x, np.ones_like(x, dtype=bool), 10, 5)
    assert np.isnan(b[4])
    np.testing.assert_allclose(b[10:], 0.5)


def test_i3_candidates_fade_and_follow() -> None:
    """VOLREV-1 fades low-volume moves and follows high-volume moves."""
    n = len(M.I3_DEC)
    ret = np.zeros((1, n))
    ret[0, 0], ret[0, 1], ret[0, 2] = 0.002, -0.002, 0.002
    sig = M.I3Signals(
        ret=ret,
        sd=np.full((1, n), 0.001),
        rel_vol=np.array([[0.5, 2.5, 1.0] + [1.0] * (n - 3)]),
        blocked=np.zeros((1, n), dtype=bool),
    )
    _, c, side, tag = M.i3_candidates(sig)
    assert c.tolist() == [M.I3_DEC[0], M.I3_DEC[1]]
    assert side.tolist() == [-1.0, -1.0]  # fade a rise; follow a fall
    assert tag.tolist() == [M.FADE, M.FOLLOW]


def test_i5_candidates_direction() -> None:
    """STIRLEAD-1 trades toward the beta-implied move only when the target lags."""
    k = M.col(M.I5_HI) - M.col(M.I5_LO) + 1
    reds = np.zeros((1, k))
    reds[0, 3] = 1.0  # rates up 1 bp
    tgt = np.zeros((1, k))
    sig = M.I5Signals(
        reds=reds,
        sd=np.array([0.2]),
        target=tgt,
        beta=np.array([0.6]),
        blocked=np.zeros((1, k), dtype=bool),
    )
    _, c, side = M.i5_candidates(sig)
    assert c.tolist() == [M.I5_LO + 3]
    assert side.tolist() == [-1.0]  # yields should rise: short the future
    # a target that already moved more than half the implied move is not traded
    tgt[0, 3] = 0.4
    assert len(M.i5_candidates(sig)[0]) == 0


def test_gamma_terciles_use_prior_cutoffs() -> None:
    """Tercile cut-offs come from earlier sessions only."""
    rng = np.random.default_rng(1)
    raw = rng.lognormal(size=400)
    raw[-1] = 1e6
    gt, ter, _ = M.gamma_terciles(raw)
    assert (ter[: M.G_MED_MIN - 1] == -1).all()
    assert ter[-1] == 2
    assert np.isfinite(gt[-1])
    # changing a later session never changes an earlier tercile
    raw2 = raw.copy()
    raw2[300:] = 1e-6
    _, ter2, _ = M.gamma_terciles(raw2)
    assert (ter2[:300] == ter[:300]).all()


def test_holm() -> None:
    """Holm step-down adjustment."""
    out = M.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert out == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})
