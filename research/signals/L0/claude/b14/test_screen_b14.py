"""Known-answer and causality tests of the L0 batch-14 screen (P1 R05-PAS, P2 REV5-PAS).

Run: ``uv run --locked python -m pytest research/signals/L0/claude/b14 -q``. Synthetic data only.
"""

import importlib.util
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, cast

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b14.py")
    spec = importlib.util.spec_from_file_location("l0b14_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
TICK = 1 / 64
S = 1_000_000_000
T0 = 1_500_000_000 * S  # a decision time (whole second)
DAY = 17000


def _tape(rows: list[tuple[int, float, float, float, float]], sess: int = DAY) -> Any:
    """Tape from (seconds after T0, open, high, low, close) rows of one session."""
    a = np.asarray(rows, dtype=float)
    return M.Tape(
        ts=(T0 + a[:, 0].astype(np.int64) * S).astype(np.int64),
        op=a[:, 1].copy(),
        hi=a[:, 2].copy(),
        lo=a[:, 3].copy(),
        cl=a[:, 4].copy(),
        sess=np.full(len(a), sess, dtype=np.int64),
    )


def _one(tape: Any, side: float, rest: int, t0: int = T0, sess: int = DAY) -> Any:
    return M.fill_orders(
        tape,
        t0=np.asarray([t0], dtype=np.int64),
        side=np.asarray([side]),
        sess=np.asarray([sess], dtype=np.int64),
        rest_s=rest,
    )


P = 125.0
BASE = [(-1, P, P, P, P)]  # the decision second: last trade at P (the limit)


def test_touch_at_limit_does_not_fill_buy() -> None:
    """A buy limit at P is not filled by trades at P; it crosses at the open of the bar at T."""
    tape = _tape(
        [
            *BASE,
            (3, P, P, P, P),
            (12, P, P + TICK, P, P),
            (30, P + TICK, P + TICK, P + TICK, P + TICK),
        ]
    )
    f = _one(tape, +1.0, 30)
    assert not f.passive[0]
    assert f.price[0] == P + TICK
    assert f.fill_ns[0] == T0 + 30 * S
    assert f.limit[0] == P
    assert f.status[0] == M.OK


def test_touch_at_limit_does_not_fill_sell() -> None:
    """A sell limit at P is not filled by a high equal to P."""
    tape = _tape(
        [*BASE, (5, P, P, P - TICK, P - TICK), (31, P - TICK, P - TICK, P - TICK, P - TICK)]
    )
    f = _one(tape, -1.0, 30)
    assert not f.passive[0]
    assert f.price[0] == P - TICK
    assert f.fill_ns[0] == T0 + 31 * S


def test_one_tick_through_fills_at_limit() -> None:
    """A low one tick under a buy limit fills at the limit, at that second."""
    tape = _tape([*BASE, (4, P, P, P, P), (7, P, P, P - TICK, P - TICK), (40, P, P, P, P)])
    f = _one(tape, +1.0, 30)
    assert f.passive[0]
    assert f.price[0] == P
    assert f.fill_ns[0] == T0 + 7 * S
    g = _one(_tape([*BASE, (9, P, P + TICK, P, P + TICK)]), -1.0, 30)
    assert g.passive[0]
    assert g.price[0] == P
    assert g.fill_ns[0] == T0 + 9 * S


def test_through_after_t_does_not_fill() -> None:
    """A trade-through at or after T is too late: the order crosses at the open of that bar."""
    tape = _tape([*BASE, (10, P - TICK, P, P - TICK, P - TICK)])
    f = _one(tape, +1.0, 10)
    assert not f.passive[0]
    assert f.price[0] == P - TICK
    assert f.fill_ns[0] == T0 + 10 * S
    h = _one(tape, +1.0, 11)
    assert h.passive[0]
    assert h.price[0] == P


def test_unfilled_crosses_at_first_bar_at_or_after_t() -> None:
    """Without a bar at T the cross takes the open of the next bar with a trade."""
    tape = _tape([*BASE, (2, P, P, P, P), (45, P + 2 * TICK, P + 3 * TICK, P + TICK, P + TICK)])
    f = _one(tape, +1.0, 30)
    assert not f.passive[0]
    assert f.price[0] == P + 2 * TICK
    assert f.fill_ns[0] == T0 + 45 * S


def test_cross_now_takes_first_bar_at_or_after_decision() -> None:
    """E2 (rest 0): open of the first bar starting at or after the decision, never earlier."""
    tape = _tape([(-1, 1.0, 1.0, 1.0, 1.0), (0, P, P, P, P), (1, 2.0, 2.0, 2.0, 2.0)])
    f = _one(tape, +1.0, 0)
    assert f.price[0] == P
    assert f.fill_ns[0] == T0
    assert not f.passive[0]


def test_other_session_never_used() -> None:
    """Bars of another session neither set the limit nor fill nor cross."""
    tape = _tape([(-1, P, P, P, P), (5, P, P, P - TICK, P - TICK)], sess=DAY + 1)
    f = _one(tape, +1.0, 30, sess=DAY)
    assert f.status[0] == M.NO_PRIOR
    assert not f.passive[0]
    g = _one(tape, +1.0, 0, sess=DAY)
    assert g.status[0] == M.NO_AFTER


def test_no_trade_after_is_flagged() -> None:
    """A resting order that never fills and has no later bar cannot cross: NO_AFTER."""
    f = _one(_tape([*BASE, (5, P, P, P, P)]), +1.0, 30)
    assert f.status[0] == M.NO_AFTER


def test_fill_unchanged_when_later_bars_corrupted() -> None:
    """Causality: corrupting every bar after the fill second changes no fill."""
    rng = np.random.default_rng(1)
    steps = rng.integers(-1, 2, 200) * TICK
    px = P + np.cumsum(steps)
    rows = [(-1, P, P, P, P)] + [
        (i, px[i], px[i] + TICK * (i % 2), px[i] - TICK * (i % 3 == 0), px[i]) for i in range(200)
    ]
    tape = _tape(rows)
    for rest in (0, 10, 30, 60):
        for side in (1.0, -1.0):
            for start in (0, 17, 64):
                t0 = T0 + start * S
                base = _one(tape, side, rest, t0=t0)
                bad = tape.corrupt_after(int(base.fill_ns[0]), rng)
                new = _one(bad, side, rest, t0=t0)
                assert new.price[0] == base.price[0]
                assert new.fill_ns[0] == base.fill_ns[0]
                assert new.passive[0] == base.passive[0]


def test_costs_known_answer() -> None:
    """Fee, half tick, paid cost and both stress readings at a known price."""
    assert M.fee_bp(125.0) == pytest.approx(1.25 / 78.75)
    assert M.half_tick_bp(125.0) == pytest.approx(0.5 * TICK / 125.0 * 1e4 / 6.3)
    rt = 0.1
    tr = M.Trades(
        sess=np.asarray([DAY], dtype=np.int64),
        side=np.asarray([1.0]),
        t_entry=np.asarray([T0], dtype=np.int64),
        t_exit=np.asarray([T0 + 600 * S], dtype=np.int64),
        e0_entry=np.asarray([125.0]),
        e0_exit=np.asarray([125.0]),
        m1_decision=np.asarray([125.0]),
    )

    def res(price: float, passive: bool, t: int) -> Any:
        f = M.Fills(
            price=np.asarray([price]),
            fill_ns=np.asarray([t], dtype=np.int64),
            passive=np.asarray([passive]),
            limit=np.asarray([price]),
            status=np.asarray([M.OK], dtype=np.int64),
        )
        mo = {30: {h: np.asarray([0.0]) for h in M.MARKOUTS_S}}
        return M.OrderResult(fills={30: f}, markout=mo)

    ev = M.evaluate(
        tr,
        M.POLICIES["E1"],
        res(125.0, True, T0 + 5 * S),
        res(125.0 + TICK, False, T0 + 630 * S),
        rt,
    )
    gross = (TICK / 125.0) * 1e4 / 6.3
    assert ev.gross[0] == pytest.approx(gross)
    assert ev.paid[0] == pytest.approx(M.fee_bp(125.0) + rt / 2)
    leg_e = M.half_tick_bp(125.0) + M.fee_bp(125.0)
    leg_x = M.half_tick_bp(125.0 + TICK) + M.fee_bp(125.0 + TICK)
    assert ev.stress_a[0] == pytest.approx(gross - leg_e - leg_x)
    assert ev.stress_b[0] == pytest.approx(gross - leg_e - 2 * leg_x)
    assert ev.entry_secs[0] == 5.0
    assert ev.exit_secs[0] == 30.0
    e0 = M.evaluate(tr, M.POLICIES["E0"], None, None, rt)
    assert e0.gross[0] == 0.0
    assert e0.paid[0] == pytest.approx(rt)


def _grid(seed: int = 3, days: int = 40) -> np.ndarray:
    rng = np.random.default_rng(seed)
    steps = rng.normal(0.0, 0.004, (days, M.N_MIN))
    return 125.0 * np.exp(np.cumsum(steps, axis=1))


def test_p2_returns_known_answer() -> None:
    """R at clock k uses the closes of minutes k-6 and k-1 only."""
    ff = np.tile(np.arange(1.0, M.N_MIN + 1.0), (2, 1))
    r = M.p2_returns(ff)
    k = 100
    assert r[0, k] == pytest.approx((ff[0, k - 1] / ff[0, k - 6] - 1.0) * 1e4 / 6.3)
    assert np.isnan(r[0, :6]).all()


def test_p2_sd_uses_previous_days_non_overlapping_clocks() -> None:
    """Sd of day i = population sd of r at 08:35, 08:40, ..., 14:55 of days i-20..i-1."""
    r = M.p2_returns(_grid())
    sd = M.p2_sd(r)
    assert np.isnan(sd[: M.SD_MIN_DAYS]).all()
    i = 30
    w = r[i - 20 : i][:, np.arange(M.K0, M.K1 + 1, 5)]
    assert sd[i] == pytest.approx(float(w.std()))
    j = 12
    w = r[:j][:, np.arange(M.K0, M.K1 + 1, 5)]
    assert sd[j] == pytest.approx(float(w.std()))


def test_p2_positions_fade_threshold_and_blocking() -> None:
    """|z| >= 2 fades the move; an entry blocks the next four clocks; FOMC clocks excluded."""
    r = np.zeros((1, M.N_MIN))
    sd = np.asarray([1.0])
    r[0, 100] = 2.5
    r[0, 102] = -3.0  # blocked
    r[0, 105] = -2.0  # allowed (k + 5)
    r[0, 300] = 1.99  # below threshold
    r[0, 90] = 5.0  # before 08:35
    r[0, 430] = 4.0  # FOMC exclusion
    excl = np.zeros((1, M.N_MIN), dtype=bool)
    excl[0, 419:450] = True
    pos = M.p2_positions(r, sd, excl)
    assert pos[0, 100] == -1.0
    assert pos[0, 102] == 0.0
    assert pos[0, 105] == 1.0
    assert pos[0, 300] == 0.0
    assert pos[0, 90] == 0.0
    assert pos[0, 430] == 0.0


def test_p2_decision_unchanged_when_future_corrupted() -> None:
    """Causality: z and the position at clock k ignore minutes >= k and later days."""
    ff = _grid()
    r = M.p2_returns(ff)
    sd = M.p2_sd(r)
    rng = np.random.default_rng(9)
    for i, k in ((25, 150), (33, 300), (39, 470)):
        bad = ff.copy()
        bad[i, k:] = rng.uniform(100, 150, M.N_MIN - k)
        bad[i + 1 :] = rng.uniform(100, 150, bad[i + 1 :].shape)
        r2 = M.p2_returns(bad)
        sd2 = M.p2_sd(r2)
        assert r2[i, k] == r[i, k]
        assert sd2[i] == sd[i]
        with np.errstate(invalid="ignore"):
            z1, z2 = r[i, : k + 1] / sd[i], r2[i, : k + 1] / sd2[i]
        np.testing.assert_array_equal(z1, z2)


def test_r05_targets_causal() -> None:
    """The R05 target at bar t uses bars <= t only (TA engine rule, unchanged)."""
    rng = np.random.default_rng(5)
    n = 300
    c = 125.0 + np.cumsum(rng.normal(0, 0.02, n))
    idx = pd.date_range("2015-03-02 14:00", periods=n, freq="60min", tz="UTC", name="close_time")
    bars = pd.DataFrame(
        {"open": c, "high": c + 0.02, "low": c - 0.02, "close": c, "volume": 100.0}, index=idx
    )
    fn = M.RULES_A["R05"].fn

    def target(df: pd.DataFrame) -> pd.Series:
        out: pd.Series = fn(df, cast("Any", None))
        return out

    out = target(bars)
    assert set(np.unique(out.to_numpy())) <= {-1.0, 0.0, 1.0}
    assert (out != 0).any()
    assert_causal(target, bars)


def test_daily_holm_and_concentration() -> None:
    """Daily sums, Holm adjustment and the PROCESS 2c concentration lines."""
    days = np.asarray([10, 11, 12, 13], dtype=np.int64)
    d = M.daily(np.asarray([10, 10, 13], dtype=np.int64), np.asarray([1.0, 2.0, -1.0]), days)
    np.testing.assert_allclose(d, [3.0, 0.0, 0.0, -1.0])
    with pytest.raises(ValueError, match="outside"):
        M.daily(np.asarray([14], dtype=np.int64), np.asarray([1.0]), days)
    h = M.holm({"a": 0.01, "b": 0.04})
    assert h["a"] == pytest.approx(0.02)
    assert h["b"] == pytest.approx(0.04)
    c = M.concentration(
        np.asarray([10, 11, 12], dtype=np.int64), np.asarray([3.0, 1.0, -1.0]), days
    )
    assert c["best_day_share_of_net"] == pytest.approx(1.0)
    assert c["without_best_1pct"]["net_bp"] == pytest.approx(0.0)


def test_first_notice_and_window() -> None:
    """XA-1 first-notice rule and the sample windows; the holdout is refused."""
    assert M.first_notice("ZNH5", "ZN", date(2015, 1, 5)) == date(2015, 2, 27)
    assert M.window_of(date(2018, 12, 31)) == "development"
    assert M.window_of(date(2019, 1, 2)) == "validation"
    assert M.window_of(date(2023, 1, 3)) is None
    with pytest.raises(AssertionError):
        M.assert_before_holdout([date(2023, 1, 3)])
    with pytest.raises(AssertionError):
        M.load_tape(2023, {})
    assert math.isclose(M.p_one(2.0), 0.02275, abs_tol=1e-4)
