"""Causality of every B rule: targets at t do not change when any data after t changes.

The data after a cut time (ZN and ES one-minute bars starting at or after the cut) is replaced by
a different path; every bar size and the ES feature bars are rebuilt from the altered minutes, so
session levels, value areas, VWAP, higher timeframes and intermarket statistics are all exercised.
Targets of bars closing at or before the cut must be identical.
"""

from functools import cache

import numpy as np
import pandas as pd
import pytest

from tests.ta_b._bars import FakeCtx, build_bars, synthetic_minutes
from ustalpha.ta.families_b import RULES

N_SESSIONS = 23
NY = "America/New_York"
CUTS = (
    "2015-03-31 11:00",  # mid-RTH of the last session
    "2015-03-30 14:30",  # end of the entry window the day before
    "2015-03-31 06:00",  # overnight, before the session's levels are complete
    "2015-03-27 08:50",  # end of the opening range
)
SETTINGS = [(rid, b) for rid, spec in RULES.items() for b in spec.bar_sizes]


def _with_es(zn: pd.DataFrame, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    rz = np.diff(np.log(zn["close"].to_numpy()), prepend=np.log(zn["close"].iloc[0]))
    re = -6.0 * rz + 0.0003 * rng.standard_normal(len(rz))
    c = 2000.0 * np.exp(np.cumsum(re))
    o = np.r_[c[0], c[:-1]]
    return zn.assign(
        close=c,
        open=o,
        high=np.maximum(o, c) * 1.0001,
        low=np.minimum(o, c) * 0.9999,
        instrument_id=9,
    )


def _alter(m: pd.DataFrame, cut: pd.Timestamp, seed: int) -> pd.DataFrame:
    after = (m["ts"] >= cut).to_numpy()
    rng = np.random.default_rng(seed)
    close = m["close"].to_numpy().copy()
    k = int(after.sum())
    start = close[~after][-1]
    close[after] = start * np.exp(np.cumsum(rng.normal(0.0, 4e-4, k)))
    open_ = m["open"].to_numpy().copy()
    open_[after] = np.r_[start, close[after][:-1]]
    high = m["high"].to_numpy().copy()
    low = m["low"].to_numpy().copy()
    high[after] = np.maximum(open_[after], close[after]) + rng.uniform(0, 0.05, k)
    low[after] = np.minimum(open_[after], close[after]) - rng.uniform(0, 0.05, k)
    vol = m["volume"].to_numpy().copy()
    vol[after] = rng.integers(1, 5000, k)
    return m.assign(close=close, open=open_, high=high, low=low, volume=vol)


@cache
def _contexts(cut: str | None) -> dict[int, FakeCtx]:
    zn = synthetic_minutes(N_SESSIONS, 11, vol_ticks=1.5)
    es = _with_es(zn, 12)
    if cut is not None:
        t = pd.Timestamp(cut).tz_localize(NY).tz_convert("UTC")
        zn, es = _alter(zn, t, 13), _alter(es, t, 14)
    sizes = {s: build_bars(zn, s) for s in (1, 5, 15, 30, 60)}
    aux = {"ES": {s: build_bars(es, s) for s in (1, 5, 15, 30, 60)}}
    return {b: FakeCtx("ZN", b, sizes, aux) for b in (5, 15, 30, 60)}


@cache
def _targets(rid: str, b: int, cut: str | None) -> pd.Series:
    ctx = _contexts(cut)[b]
    bars = ctx.bars_by_size[b]
    out = RULES[rid].fn(bars, ctx)  # type: ignore[arg-type]
    assert out.index.equals(bars.index)
    assert not out.isna().any()
    assert set(np.unique(out.to_numpy())) <= {-1, 0, 1}
    return out


@pytest.mark.parametrize(("rid", "b"), SETTINGS, ids=[f"{r}@{b}" for r, b in SETTINGS])
@pytest.mark.parametrize("cut", CUTS)
def test_targets_unchanged_by_later_data(rid: str, b: int, cut: str):
    base = _targets(rid, b, None)
    alt = _targets(rid, b, cut)
    t = pd.Timestamp(cut).tz_localize(NY).tz_convert("UTC")
    upto = base.index <= t
    assert upto.sum() > 0
    pd.testing.assert_series_equal(base[upto], alt.loc[base.index[upto]], check_names=False)


def test_rule_set_matches_the_catalogue():
    ids = set(RULES)
    want = {f"S{i:02d}" for i in range(1, 17)} | {"M01", "M02", "M03", "X01", "X02", "X03"}
    want |= {"I01", "I02"} | {f"K0{i}" for i in range(1, 7)} | {f"P0{i}" for i in range(1, 7)}
    assert ids == want
    assert len(SETTINGS) == 16 + 3 + 3 + 2 + 6 * 4 + 6 * 4


def test_most_rules_trade_on_the_synthetic_sample():
    silent = [f"{r}@{b}" for r, b in SETTINGS if (_targets(r, b, None) == 0).all()]
    assert len(silent) <= 8, silent
