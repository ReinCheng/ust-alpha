"""Known-answer tests of the PAT-2 part-L screen E (levels, events, detections, fills).

Run: ``uv run --locked pytest -q research/signals/PAT-2/claude_e``. Synthetic data only.
"""

import importlib.util
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_e.py")
    spec = importlib.util.spec_from_file_location("pat2_claude_e_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
TICK = 1 / 64


def _weekdays(start: date, n: int) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _grid(closes: np.ndarray, contract: list[int] | None = None, start: date = date(2015, 3, 2)
          ) -> object:  # fmt: skip
    """Grid from a (sessions, N_MIN) close matrix: open = previous close, high/low = max/min."""
    c = np.asarray(closes, dtype=float)
    o = np.concatenate([c[:, :1], c[:, :-1]], axis=1)
    h, lo = np.fmax(o, c), np.fmin(o, c)
    n = c.shape[0]
    days = tuple(_weekdays(start, n))
    blocked = tuple(() for _ in days)
    return M.Grid(
        root="ZN",
        tick=TICK,
        days=days,
        contract=np.asarray(contract or [1] * n, dtype=np.int64),
        o=o,
        h=h,
        lo=lo,
        c=c,
        cf=pd.DataFrame(c).ffill(axis=1).to_numpy(dtype=float),
        regular=np.ones(n, dtype=bool),
        blocked=blocked,
        quiet=np.ones((n, M.N_MIN), dtype=bool),
    )


# ------------------------------------------------------------------------------ seal and clock


def test_seal_guard() -> None:
    """Rows on or after 2025-01-01 are refused."""
    M.assert_sealed([date(2024, 12, 31)], "x")
    with pytest.raises(AssertionError):
        M.assert_sealed([date(2025, 1, 2)], "x")


def test_minute_index_and_clock() -> None:
    """18:00 New York the evening before is minute 0; 08:20 is RTH_LO, in winter and summer."""
    assert M.mi(18, 0) == 0
    assert M.RTH_LO == M.mi(8, 20) == 860
    ts = pd.Series(pd.to_datetime(["2015-01-05 13:20", "2015-07-06 12:20", "2015-01-04 23:00"],
                                  utc=True))  # fmt: skip
    sd = pd.Series([date(2015, 1, 5), date(2015, 7, 6), date(2015, 1, 5)])
    assert M.minute_index(ts, sd).tolist() == [860, 860, 0]


def test_quiet_minutes() -> None:
    """A minute is quiet only if t..t+30 meets no blocked window."""
    q = M.quiet_minutes([(M.mi(9, 30), M.mi(10, 30))])
    assert q[M.mi(8, 59)]
    assert not q[M.mi(9, 0)]  # 09:00 + 30 reaches 09:30
    assert not q[M.mi(10, 29)]
    assert q[M.mi(10, 30)]


# ------------------------------------------------------------------------------ levels


def test_session_levels_prior_and_roll() -> None:
    """Prior levels come from the previous session of the same contract; a roll blanks them."""
    base = np.full((4, M.N_MIN), 100.0)
    for s in range(4):
        base[s, M.RTH_LO : M.RTH_HI] = 100.0 + s * 0.25
        base[s, M.RTH_LO + 10] = 101.0 + s  # RTH high
        base[s, 100] = 99.0 - s  # overnight low
    g = _grid(base, contract=[1, 1, 1, 2])
    lv = M.session_levels(g)
    assert lv.loc[1, "prior_rth_high"] == 101.0
    assert lv.loc[2, "prior_rth_high"] == 102.0
    assert lv.loc[1, "prior_globex_low"] == 99.0
    assert lv.loc[2, "on_low"] == 97.0
    assert math.isnan(lv.loc[0, "prior_rth_high"])
    assert math.isnan(lv.loc[3, "prior_rth_high"])  # roll: no level across contracts


def test_session_levels_causal() -> None:
    """Changing a later session never changes an earlier session's levels."""
    rng = np.random.default_rng(1)
    base = 100 + np.cumsum(rng.integers(-1, 2, (30, M.N_MIN)), axis=1) * TICK
    a = M.session_levels(_grid(base))
    later = base.copy()
    later[20:] += 3.0
    b = M.session_levels(_grid(later))
    pd.testing.assert_frame_equal(a.iloc[:20], b.iloc[:20])


def test_prior_week_uses_completed_week() -> None:
    """Prior-week levels on every day of a week equal the previous week's RTH extremes."""
    base = np.full((10, M.N_MIN), 100.0)
    base[2, M.RTH_LO + 5] = 105.0  # Wednesday of week 1
    base[6, M.RTH_LO + 5] = 107.0  # Tuesday of week 2: must not leak into week 2
    lv = M.session_levels(_grid(base))
    assert math.isnan(lv.loc[4, "prior_week_high"])
    assert lv.loc[5:9, "prior_week_high"].tolist() == [105.0] * 5


def test_arbitrary_levels_exclusions() -> None:
    """Control levels avoid quarter points (ZN) and named levels by more than a tick."""
    x = M.arbitrary_levels(110.0, 0.5, TICK, 0.5, [110.125])
    assert len(x)
    quarter = np.abs(x - np.round(x / 0.25) * 0.25)
    assert (quarter > TICK).all()
    assert (np.abs(x - 110.125) > TICK).all()
    assert x.min() >= 109.5
    assert x.max() <= 110.5


def test_round_levels() -> None:
    """Round levels inside the band."""
    assert M.round_levels(110.3, 0.5, 0.5).tolist() == [110.0, 110.5]


# ------------------------------------------------------------------------------ L1 / L2 events


def _session(path: dict[int, float]) -> tuple[np.ndarray, ...]:
    c = np.full(M.N_MIN, np.nan)
    for k, v in path.items():
        c[k] = v
    cf = pd.Series(c).ffill().to_numpy()
    o = np.concatenate([[cf[0]], cf[:-1]])
    o = np.where(np.isfinite(c), o, np.nan)
    return np.fmin(o, c), np.fmax(o, c), c, cf


def test_touch_bounce_and_separation() -> None:
    """A fresh touch from above that holds is a bounce; a re-touch within 30 minutes is ignored."""
    x = 110.0
    t0 = M.mi(10, 0)
    path = dict.fromkeys(range(M.RTH_LO - 40, M.N_MIN), x + 10 * TICK)
    path[t0] = x + TICK  # touch (within one tick) from above
    path[t0 + 1] = x + 10 * TICK
    path[t0 + 10] = x  # second contact, 10 minutes later: not a new touch
    lo, hi, cl, cf = _session(path)
    # the open of t0 is x + 10 ticks, so the bar reaches x + tick: contact
    ev = M.level_events(lo, hi, cl, cf, np.asarray([x]), tick=TICK)
    assert ev.t_min.tolist() == [t0]
    assert ev.t_side.tolist() == [1]
    assert ev.t_bounce.tolist() == [[True, True]]


def test_touch_failure_counts_as_no_bounce() -> None:
    """Price beyond the level 15 and 30 minutes later is not a bounce."""
    x = 110.0
    t0 = M.mi(11, 0)
    path = dict.fromkeys(range(M.RTH_LO - 40, t0), x + 10 * TICK)
    path.update(dict.fromkeys(range(t0, M.N_MIN), x - 5 * TICK))
    lo, hi, cl, cf = _session(path)
    ev = M.level_events(lo, hi, cl, cf, np.asarray([x]), tick=TICK)
    assert ev.t_min.tolist() == [t0]
    assert ev.t_bounce.tolist() == [[False, False]]


def test_crossing_move_sign() -> None:
    """An up-cross then a rise gives a positive continuation move at every horizon."""
    x = 110.0
    t0 = M.mi(11, 0)
    path = dict.fromkeys(range(M.RTH_LO - 40, t0), x - 4 * TICK)
    for k in range(t0, M.N_MIN):
        path[k] = x + TICK + (k - t0) * TICK / 4
    path = {k: round(v * 256) / 256 for k, v in path.items()}
    lo, hi, cl, cf = _session(path)
    ev = M.level_events(lo, hi, cl, cf, np.asarray([x]), tick=TICK)
    assert ev.c_min.tolist() == [t0]
    assert ev.c_dir.tolist() == [1]
    assert (ev.c_move > 0).all()


# ------------------------------------------------------------------------------ bars, zigzag


def test_build_bars_5m() -> None:
    """5-minute RTH bars aggregate minutes 08:20-08:24 into the first bar ending 08:25."""
    base = np.full((2, M.N_MIN), np.nan)
    base[:, M.RTH_LO : M.RTH_HI] = 100.0
    base[0, M.RTH_LO + 2] = 100.5
    b = M.build_bars(_grid(base), 5)
    assert len(b.c) == 160
    assert b.end[0] == M.RTH_LO + 5
    assert b.h[0] == 100.5
    assert b.c[0] == 100.0


def test_zigzag_known_answer() -> None:
    """Start low confirmed by the rise; 105 confirmed by the drop of 2; then the next low."""
    h = np.asarray([100, 102, 105, 104, 102, 101, 103, 104], dtype=float)
    lo = h - 0.5
    thr = np.full(len(h), 2.0)
    piv = M.zigzag(h, lo, thr)
    got = [(p.kind, p.price, p.t_pivot, p.t_known) for p in piv]
    assert got == [(-1, 99.5, 0, 1), (1, 105.0, 2, 4), (-1, 100.5, 5, 6)]


# ------------------------------------------------------------------------------ CP21 / CP22


def test_cp21_first_close_and_gap() -> None:
    """First close a tick beyond counts once; a level the open already passed is skipped."""
    c = np.asarray([100.0, 100.5, 100.6, 101.2, 100.4])
    ev = M.cp21_breaks(c, 100.0, {"prior_rth_high": 100.5, "on_high": 99.0}, 0.5, TICK)
    named = [e for e in ev if e[3] != "round"]
    assert named == [(2, 1, 100.5, "prior_rth_high")]
    rnd = [e for e in ev if e[3] == "round"]
    assert (2, 1, 100.5, "round") in rnd  # 100.5 broken by the close 100.6 at bar 2
    assert (3, 1, 101.0, "round") in rnd
    assert (1, 1, 100.0, "round") in rnd  # open at 100.0 is not beyond it; close 100.5 is
    assert (1, 1, 100.5, "round") not in rnd  # a close at the level is not a break


def test_new_pokes() -> None:
    """First poke of a named high and of round levels above the running high."""
    p = M._new_pokes(110.53, 110.2, 110.3, 110.0, {"on_high": 110.4}, grid=0.5, tick=TICK)
    assert (110.4, -1, "on_high") in p
    assert (110.5, -1, "round") in p
    q = M._new_pokes(110.53, 110.2, 110.45, 110.0, {"on_high": 110.4}, grid=0.5, tick=TICK)
    assert (110.4, -1, "on_high") not in q  # already poked (running high above it)


# ------------------------------------------------------------------------------ fills and exits


def _flat_grid(level: float = 100.0) -> object:
    base = np.full((1, M.N_MIN), level)
    return _grid(base)


def test_exit_stop_fill_worse_of_stop_and_open() -> None:
    """A long stop fills at min(stop, open) minus one tick."""
    g = _flat_grid()
    j = M.mi(10, 5)
    g.o[0, j], g.lo[0, j], g.h[0, j], g.c[0, j] = 99.5, 99.4, 99.5, 99.45
    out = M.exit_trade(g, 0, M.mi(10, 0), 1, stop=99.8, target=101.0, ts=-1, f=M.FLAT_AT)
    assert out == (j, 99.5 - TICK, "stop")


def test_exit_target_needs_trade_through() -> None:
    """A target fills only when a minute trades a tick through it."""
    g = _flat_grid()
    g.h[0, M.mi(10, 3)] = 100.5  # touches the target, no trade-through
    g.h[0, M.mi(10, 7)] = 100.5 + TICK
    out = M.exit_trade(g, 0, M.mi(10, 0), 1, stop=99.0, target=100.5, ts=-1, f=M.FLAT_AT)
    assert out == (M.mi(10, 7), 100.5, "target")


def test_exit_time_and_flat() -> None:
    """Without stop or target: time stop at its minute's close, else flat at 14:55."""
    g = _flat_grid()
    timed = M.exit_trade(g, 0, M.mi(10, 0), 1, stop=99.0, target=101.0, ts=M.mi(11, 0), f=M.FLAT_AT)
    assert timed[2] == "time"
    out = M.exit_trade(g, 0, M.mi(10, 0), 1, stop=99.0, target=101.0, ts=-1, f=M.FLAT_AT)
    assert out == (M.FLAT_AT - 1, 100.0, "flat")


def test_simulate_h2_mirrors_side_and_respects_window() -> None:
    """H2 trades the opposite side; entries outside 08:20-14:30 are dropped."""
    g = _flat_grid()
    sig = pd.DataFrame(
        [(0, 10, M.mi(10, 0), 1, 100.0, 0.25, 0.5, -1, "round", 100.0),
         (0, 50, M.mi(14, 40), 1, 100.0, 0.25, 0.5, -1, "round", 100.0)],
        columns=list(M.SIG_COLS),
    )  # fmt: skip
    w = (g.days[0], g.days[0])
    h1 = M.simulate(sig, g, hyp="H1", variant="all", window=w)
    h2 = M.simulate(sig, g, hyp="H2", variant="all", window=w)
    assert h1["side"].tolist() == [1]
    assert h2["side"].tolist() == [-1]


def test_simulate_quiet_blocks_entry() -> None:
    """Quiet: no entry inside a blocked window."""
    g = _flat_grid()
    g2 = M.Grid(**{**{f: getattr(g, f) for f in g.__slots__},
                   "blocked": (((M.mi(9, 30), M.mi(10, 30)),),)})  # fmt: skip
    sig = pd.DataFrame([(0, 10, M.mi(10, 0), 1, 100.0, 0.25, 0.5, -1, "round", 100.0)],
                       columns=list(M.SIG_COLS))  # fmt: skip
    w = (g.days[0], g.days[0])
    assert M.simulate(sig, g2, hyp="H1", variant="quiet", window=w).empty
    assert len(M.simulate(sig, g2, hyp="H1", variant="all", window=w)) == 1


# ------------------------------------------------------------------------------ statistics


def test_floored_t_and_holm() -> None:
    """Floored t never exceeds the iid t; Holm is monotone and capped at 1."""
    rng = np.random.default_rng(0)
    x = rng.normal(0.1, 1.0, 500)
    iid = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    assert M.floored_t(x) <= iid + 1e-12
    assert M.holm([0.01, 0.04, 0.03]) == pytest.approx([0.03, 0.06, 0.06])
    assert M.holm([0.9, 0.8]) == [1.0, 1.0]


def test_settings_count() -> None:
    """32 registered L3 settings with three-part candidate ids."""
    assert len(M.SETTINGS) == 32
    assert all(s.cid("ZN").count("/") == 2 for s in M.SETTINGS)
