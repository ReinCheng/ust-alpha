"""Known-answer and causality tests of the AGG-1 screen (synthetic arrays, no data).

Run: ``uv run --locked pytest research/signals/L0/claude/agg1/test_agg1.py``.
"""

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import numpy as np


def _load() -> ModuleType:
    path = Path(__file__).with_name("agg1.py")
    spec = importlib.util.spec_from_file_location("agg1_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


A = _load()


def _grid(close: np.ndarray, vol: np.ndarray | None = None) -> object:
    n = len(close)
    return A.Grid(root="ZN", close=close, vol=np.ones_like(close) if vol is None else vol,
                  net=np.zeros_like(close), iid=np.zeros(n, dtype=np.int64))  # fmt: skip


def _cal(n: int) -> object:
    return A.Calendar(fomc=np.zeros(n, dtype=bool), fomc_scheduled=np.zeros(n, dtype=bool),
                      events=tuple(() for _ in range(n)))  # fmt: skip


def test_hold_one_at_a_time_and_cut() -> None:
    """An entry blocks h decisions; a trigger inside a hold is ignored; holds stop at 14:58."""
    trig = np.zeros((1, A.N_MIN))
    trig[0, 100] = 1.0
    trig[0, 102] = -1.0  # inside the first hold: ignored
    trig[0, 105] = -1.0
    trig[0, A.K_DEC1 - 1] = 1.0
    pos = A.hold(trig, 5)
    assert pos[0, 100:105].tolist() == [1.0] * 5
    assert pos[0, 105:110].tolist() == [-1.0] * 5
    assert pos[0, 110] == 0.0
    assert pos[0, A.K_DEC1 - 1 : A.K_DEC1 + 1].tolist() == [1.0, 1.0]
    assert pos[0, A.K_DEC1 + 1 :].sum() == 0.0


def test_band_trades_only_beyond_band() -> None:
    """Trade to w only when |w - current| > band; flat outside the decision columns."""
    w = np.zeros((1, A.N_MIN))
    w[0, A.K_DEC0 : A.K_DEC0 + 5] = [0.8, 1.2, 1.9, 0.3, 0.1]
    pos = A.banded_positions(w, 1.0)
    assert pos[0, A.K_DEC0 : A.K_DEC0 + 5].tolist() == [0.0, 1.2, 1.2, 1.2, 0.1]
    assert pos[0, A.K_DEC1 + 1] == 0.0


def test_simulate_counts_exit_once() -> None:
    """A unit held from one decision to 15:00 trades two units; gross = sum of position x y."""
    pos = np.zeros((1, A.N_MIN))
    pos[0, A.K_DEC1 - 2 : A.K_DEC1 + 1] = 1.0
    y = np.zeros((1, A.N_MIN))
    y[0, A.K_DEC1 - 2 : A.K_DEC1 + 1] = [0.1, -0.2, 0.3]
    d = A.simulate_daily(pos, y, np.ones((1, A.N_MIN)))
    assert d.turnover[0] == 2.0
    assert np.isclose(d.gross[0], 0.2)
    assert d.stress_cost[0] == 2.0


def test_components_are_causal() -> None:
    """Positions decided at or before k do not change when bars after k change."""
    rng = np.random.default_rng(7)
    n = 40
    close = 120 + np.cumsum(rng.normal(0, 0.01, (n, A.N_MIN)), axis=1)
    vol = rng.uniform(100, 1000, (n, A.N_MIN))
    cal = _cal(n)
    k = A.clock(11, 0)
    base_x = A.comp_xa1(_grid(close), cal)
    base_v = A.comp_volrev(_grid(close, vol), cal)
    c2, v2 = close.copy(), vol.copy()
    c2[-1, k + 1 :] += rng.normal(0, 0.2, A.N_MIN - k - 1)
    v2[-1, k + 1 :] *= 5
    new_x = A.comp_xa1(_grid(c2), cal)
    new_v = A.comp_volrev(_grid(c2, v2), cal)
    assert np.array_equal(base_x[-1, : k + 1], new_x[-1, : k + 1])
    assert np.array_equal(base_v[-1, : k + 1], new_v[-1, : k + 1])
    assert np.array_equal(base_x[:-1], new_x[:-1])


def test_walk_forward_uses_earlier_years_only() -> None:
    """Changing the returns of year Y leaves the slope used in year Y unchanged."""
    rng = np.random.default_rng(3)
    years = np.repeat(np.arange(2010, 2019), 5)
    p = rng.choice([-1.0, 0.0, 1.0], size=(len(years), A.N_MIN))
    y = rng.normal(0, 1, (len(years), A.N_MIN))
    a = A.walk_forward({"c": p}, y, years)
    y2 = y.copy()
    y2[years >= 2015] += 10 * p[years >= 2015]
    b = A.walk_forward({"c": p}, y2, years)
    for yr in range(2012, 2016):
        assert a.slopes["c"][yr] == b.slopes["c"][yr]
    assert a.slopes["c"][2016] != b.slopes["c"][2016]
