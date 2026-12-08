"""Known-answer tests of the L0 batch-31 screen B (``run_b31b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b31b -q``. Synthetic data only. The tests
fix the clock (P(T) uses bars starting strictly before T, same session), causality of the z-scores,
the London clock, the early-close list, the option-expiry rule, the fade direction, the sweep
trigger, the 30-minute rule, the seal and the floored standard error.
"""

import importlib.util
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from ustalpha.cashrv.windows import EARLY_CLOSES


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b31b.py"
    spec = importlib.util.spec_from_file_location("l0b31b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
S = R.SEC_NS


def _tape() -> object:
    """Two sessions: bars at 10, 11, 12 s (session A) and 100, 101 s (session B)."""
    ts = np.array([10, 11, 12, 100, 101], dtype=np.int64) * S
    close = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    vol = np.ones(5, dtype=np.int64)
    iid = np.array([7, 7, 7, 8, 8], dtype=np.int64)
    day = np.array([1, 1, 1, 2, 2], dtype=np.int64)
    return R.build_tape("ZN", ts, iid, close, vol, day)


def test_px_before_is_strict_and_same_session() -> None:
    """P(T) is the close of the last bar starting strictly before T, in the same session."""
    tape = _tape()
    pos = np.array([0, 0, 0, 0, 1, 1], dtype=np.int64)
    t = np.array([10, 11, 12, 50, 100, 500], dtype=np.int64) * S
    got = R.px_before(tape, pos, t)
    assert np.isnan(got[0])  # no bar before the first bar
    assert got[1] == 1.0  # bar at 11 s is not yet known at T = 11 s
    assert got[2] == 2.0
    assert got[3] == 3.0  # never reads the next session
    assert np.isnan(got[4])  # session B has nothing before 100 s
    assert got[5] == 5.0


def test_build_tape_refuses_two_contracts_in_a_session() -> None:
    """A session with two front contracts is an error."""
    ts = np.array([1, 2], dtype=np.int64) * S
    with pytest.raises(ValueError, match="more than one"):
        R.build_tape("ZN", ts, np.array([1, 2]), np.ones(2), np.ones(2, np.int64), np.array([5, 5]))


def test_zscore_is_causal_and_needs_60() -> None:
    """Z at i uses only the previous 60 eligible values; later values never change it."""
    rng = np.random.default_rng(1)
    s = rng.normal(size=200)
    ok = np.ones(200, dtype=bool)
    ok[::7] = False
    z = R.zscore(s, ok)
    assert np.all(np.isnan(z[: 60 + 8]) | (np.cumsum(ok) - ok >= 60)[: 60 + 8])
    i = 150
    prev = np.flatnonzero(ok[:i])[-60:]
    assert z[i] == pytest.approx(s[i] / np.std(s[prev], ddof=1))
    s2 = s.copy()
    s2[i + 1 :] = 1e6
    assert R.zscore(s2, ok)[i] == pytest.approx(z[i])
    # an ineligible day still gets a z from the eligible history
    j = int(np.flatnonzero(~ok)[-1])
    assert np.isfinite(z[j])


def test_resid_z_uses_prior_window_only() -> None:
    """The S2 residual fit uses the previous 250 sessions only."""
    rng = np.random.default_rng(2)
    m = rng.normal(size=400)
    s = 0.5 * m + rng.normal(scale=0.1, size=400)
    ok = np.ones(400, dtype=bool)
    e, z = R.resid_z(s, m, ok)
    assert np.all(np.isnan(e[:250]))
    assert np.isfinite(z[300])
    s2 = s.copy()
    s2[301:] = 99.0
    e2, z2 = R.resid_z(s2, m, ok)
    assert e2[300] == pytest.approx(e[300])
    assert z2[300] == pytest.approx(z[300])


@pytest.mark.parametrize(
    ("day", "sec"),
    [
        (date(2019, 3, 12), 12 * 3600),
        (date(2019, 7, 1), 11 * 3600),
        (date(2019, 10, 29), 12 * 3600),
        (date(2019, 12, 2), 11 * 3600),
    ],
)
def test_london_clock(day: date, sec: int) -> None:
    """London 16:00 is 12:00 New York in the mismatch weeks, else 11:00."""
    assert int(R.london_clock_sec(np.array([R.eday(day)]))[0]) == sec


def test_sifma_rule_matches_audited_list() -> None:
    """The rule list reproduces the 2018-2024 early closes in ustalpha.cashrv.windows."""
    mine = set().union(*(R.sifma_early_closes(y) for y in range(2018, 2025)))
    assert mine == set(EARLY_CLOSES)


def test_option_expiry_friday() -> None:
    """November 2019: last Friday at least two sessions before the month's last session."""
    days = [date(2019, 11, d) for d in range(1, 30) if date(2019, 11, d).weekday() < 5]
    days = [d for d in days if d != date(2019, 11, 28)]
    got = R.option_expiry_fridays([R.eday(d) for d in days])
    assert got == frozenset({R.eday(date(2019, 11, 22))})


def test_fade_direction_and_pnl() -> None:
    """A push up (z >= 2) is faded short; a later fall earns positive bp."""
    z = np.array([2.5, -2.5, 1.0])
    take = np.ones(3, dtype=bool)
    entry = np.array([100.0, 100.0, 100.0])
    exit_ = np.array([99.0, 99.0, 99.0])
    ok, pos, gross = R.fade_trades(z, take, entry, exit_, 6.3)
    assert ok.tolist() == [True, True, False]
    assert pos[0] == -1.0
    assert pos[1] == 1.0
    assert gross[0] == pytest.approx(1e4 * 0.01 / 6.3)
    assert gross[1] == pytest.approx(-1e4 * 0.01 / 6.3)


def test_sweep_trigger() -> None:
    """Event = volume at or above the hour threshold and a 2-tick change from the last trade."""
    tick = 1 / 64
    close = np.array([100.0, 100.0 + 2 * tick, 100.0 + 3 * tick, 100.0 + 3 * tick - 2 * tick])
    vol = np.array([500, 500, 500, 10], dtype=np.int64)
    hour = np.array([9, 9, 9, 9], dtype=np.int64)
    thr = np.full(24, np.inf)
    thr[9] = 400.0
    ev = R.sweep_session_events(np.arange(4, dtype=np.int64), close, vol, hour, thr, tick)
    assert ev.tolist() == [1]


def test_sweep_threshold_needs_history() -> None:
    """No threshold before 20 sessions; the 99.9th percentile of the pooled hour after."""
    hist = [{9: np.arange(100, dtype=np.int64)} for _ in range(19)]
    assert np.all(np.isinf(R.sweep_thresholds(hist)))
    hist.append({9: np.arange(100, dtype=np.int64)})
    thr = R.sweep_thresholds(hist)
    pool = np.concatenate([h[9] for h in hist])
    assert thr[9] == pytest.approx(np.percentile(pool, 99.9))
    assert np.isinf(thr[10])


def test_greedy_gap() -> None:
    """Only the first event per 30 minutes is kept, counting from kept events."""
    t = np.array([0, 600, 1799, 1800, 3000, 3700], dtype=np.int64) * S
    assert R.greedy_gap(t).tolist() == [True, False, False, True, False, True]


def test_seal() -> None:
    """Partitions of 2025 and later are refused; a 2025 session fails the check."""
    with pytest.raises(R.SealError):
        R.read_partition("ZN", 2025)
    with pytest.raises(R.SealError):
        R.check_sealed([R.eday(date(2025, 1, 2))])
    R.check_sealed([R.eday(date(2024, 12, 31))])


def test_floored_t_not_above_iid() -> None:
    """The floored SE is at least the iid SE, so |t| never exceeds the iid t."""
    rng = np.random.default_rng(3)
    x = rng.normal(0.1, 1.0, size=500)
    t, se = R.floored_t(x)
    iid_se = np.std(x, ddof=1) / np.sqrt(x.size)
    assert se >= iid_se - 1e-15
    assert abs(t) <= abs(x.mean() / iid_se) + 1e-12


def test_month_ranks() -> None:
    """Rank 0 from the end is the month's last session; rank 0 from the start its first."""
    days = np.array(
        [R.eday(date(2019, 1, d)) for d in (29, 30, 31)]
        + [R.eday(date(2019, 2, d)) for d in (1, 4)],
        dtype=np.int64,
    )
    end, start = R.month_ranks(days)
    assert end.tolist() == [2, 1, 0, 1, 0]
    assert start.tolist() == [0, 1, 2, 0, 1]


def test_tick_stress() -> None:
    """One ZN tick per side plus fees, in yield bp."""
    got = float(R.tick_stress_bp("ZN", np.array([125.0]))[0])
    tick_bp = (1 / 64) / 125.0 * 1e4 / 6.3
    fee_bp = 1.25 / (125.0 * 1000 * 6.3e-4)
    assert got == pytest.approx(2 * (tick_bp + fee_bp))


def test_holm() -> None:
    """Holm step-down adjustment."""
    got = R.holm({"a": 0.01, "b": 0.04})
    assert got["a"] == pytest.approx(0.02)
    assert got["b"] == pytest.approx(0.04)
