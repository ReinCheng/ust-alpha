"""Families T, R, V, U: valid targets, causality, and hand-checked rules."""

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal
from ustalpha.ta.engine import Calendars, Context
from ustalpha.ta.families_a import RULES

CTX = Context(root="ZN", contract=1, bar_minutes=5, sessions=(), bars_by_size={},
              calendars=Calendars(fomc_block_from={}, auction_days=frozenset()))  # fmt: skip


def bars(n: int = 900, seed: int = 5) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    c = 120 + np.cumsum(rng.normal(0, 0.03, n))
    c = np.round(c * 64) / 64  # tick grid: ties and flat bars occur
    o = np.concatenate([[c[0]], c[:-1]])
    h = np.maximum(o, c) + np.round(np.abs(rng.normal(0, 0.02, n)) * 64) / 64
    lo = np.minimum(o, c) - np.round(np.abs(rng.normal(0, 0.02, n)) * 64) / 64
    v = rng.integers(0, 3000, n).astype(float)
    v[rng.random(n) < 0.03] *= 6.0  # volume spikes
    idx = pd.date_range("2016-01-04 13:05", periods=n, freq="5min", tz="UTC")
    tod = (idx.tz_convert("America/New_York").hour * 60) + idx.tz_convert("America/New_York").minute
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c, "volume": v,
                         "tod_ny": np.asarray(tod, dtype=float)}, index=idx)  # fmt: skip


def test_catalogue_count() -> None:
    counts = {"T": 22, "R": 13, "V": 6, "U": 5}
    expected = [f"{f}{i:02d}" for f, n in counts.items() for i in range(1, n + 1)]
    assert sorted(RULES) == sorted(expected)
    assert all(s.bar_sizes == (5, 15, 30, 60) and s.id == k for k, s in RULES.items())


@pytest.mark.parametrize("rid", sorted(RULES))
def test_rule_valid_and_causal(rid: str) -> None:
    data = bars(7000) if rid in {"U02", "U03"} else bars()  # 20 sessions of each bar time
    fn = RULES[rid].fn
    out = fn(data, CTX)
    assert out.index.equals(data.index)
    v = out.to_numpy()
    assert not np.isnan(v).any()
    assert np.isin(v, (-1, 0, 1)).all()
    assert (v != 0).any(), f"{rid} never takes a position on random bars"
    assert_causal(lambda x: fn(x, CTX), data, cut_points=4)


def frame(c: list[float], o: list[float] | None = None, h: list[float] | None = None,
          lo: list[float] | None = None) -> pd.DataFrame:  # fmt: skip
    n = len(c)
    idx = pd.date_range("2016-01-04 14:00", periods=n, freq="5min", tz="UTC")
    o = o or c
    return pd.DataFrame({"open": o, "high": h or [max(a, b) for a, b in zip(o, c, strict=True)],
                         "low": lo or [min(a, b) for a, b in zip(o, c, strict=True)], "close": c,
                         "volume": [1.0] * n, "tod_ny": [0.0] * n}, index=idx)  # fmt: skip


def test_t06_close_vs_sma20() -> None:
    c = [100.0] * 19 + [101.0, 101.0, 99.0, 100.0]
    out = RULES["T06"].fn(frame(c), CTX).tolist()
    # SMA20 at bar 19 = 100.05 < 101 -> long; bar 21: 99 < SMA -> short; bar 22 equal side kept
    assert out[:19] == [0.0] * 19
    assert out[19:22] == [1.0, 1.0, -1.0]


def test_r08_ibs_next_bar() -> None:
    f = frame([1.1, 1.9, 1.5], o=[1.5, 1.5, 1.5], h=[2.0, 2.0, 2.0], lo=[1.0, 1.0, 1.0])
    assert RULES["R08"].fn(f, CTX).tolist() == [1.0, -1.0, 0.0]


def test_v04_follows_wide_bar_for_four_bars() -> None:
    n = 30
    c = [100.0 + 0.1 * (i % 2) for i in range(n)]
    o = [x - 0.05 for x in c]
    h = [x + 0.05 for x in c]
    lo = [x - 0.1 for x in c]
    o[20], c[20], h[20], lo[20] = 100.0, 103.0, 103.0, 100.0  # range 3 >> 2 x ATR
    out = RULES["V04"].fn(frame(c, o, h, lo), CTX).tolist()
    assert out[20:25] == [1.0, 1.0, 1.0, 1.0, 0.0]
    assert RULES["V05"].fn(frame(c, o, h, lo), CTX).iloc[20] == -1


def test_t07_breakout_and_exit() -> None:
    c = [100.0] * 21 + [101.0, 101.0, 99.0]
    out = RULES["T07"].fn(frame(c), CTX).tolist()
    # bar 21 closes above the previous 20 highs; bar 23 closes below the previous 10 lows and
    # below the previous 20 lows: the exit and a short entry at once (reverse)
    assert out[20:24] == [0.0, 1.0, 1.0, -1.0]
