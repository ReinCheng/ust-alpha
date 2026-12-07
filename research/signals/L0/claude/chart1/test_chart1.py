"""Known-answer and causality tests of the CHART-1 data layer (synthetic data only).

Run: ``uv run --locked pytest research/signals/L0/claude/chart1/test_chart1.py``.
"""

import importlib.util
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import numpy as np
import pandas as pd
import pytest

_P = Path(__file__).with_name("chart1_data.py")
_SPEC = importlib.util.spec_from_file_location("chart1_data_t", _P)
assert _SPEC is not None
assert _SPEC.loader is not None
CD = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = CD
_SPEC.loader.exec_module(CD)


def _chain(n: int, seed: int = 0) -> Any:
    """Synthetic chain of n sessions (random walk; fixed seed)."""
    rng = np.random.default_rng(seed)
    ret = rng.normal(0, 0.003, n)
    ret[0] = np.nan
    c = 120 * np.cumprod(1 + np.nan_to_num(ret))
    o = c * (1 + rng.normal(0, 0.001, n))
    h = np.maximum(o, c) * 1.002
    lo = np.minimum(o, c) * 0.998
    v = rng.uniform(1e5, 2e5, n)
    sess = tuple(date(2015, 1, 1) + timedelta(days=i) for i in range(n))
    return CD.Chain(root="ZN", sessions=sess, front=("ZNH5",) * n, o=o, h=h, lo=lo, c=c, v=v,
                    ret_cc=ret, r_bp=np.zeros(n), r_bp_late=np.zeros(n),
                    switch=np.zeros(n, dtype=bool), fill_px=c, fill_fallback=0,
                    r_intra_bp=np.zeros(n))  # fmt: skip


def test_draw_known_bar() -> None:
    """A two-bar image has its bars, ticks and volume at hand-computed pixels."""
    n = 2
    o = np.array([1.0, 2.0])
    h = np.array([2.0, 3.0])
    lo = np.array([0.0, 1.0])
    c = np.array([1.5, 2.5])
    img = CD.draw(o=o, h=h, lo=lo, c=c, ma=np.full(n, np.nan), v=np.array([1.0, 2.0]))
    assert img is not None
    assert img.shape == (CD.IMG_H, 6)
    # Bar 0: high 2 of range 0..3 -> row 50 - round(2/3*50) = 17; low 0 -> row 50.
    assert img[17:51, 1].all()
    assert img[:17, 1].sum() == 0
    # Bar 1 spans 1..3 -> rows 0..33; open at 2 -> row 17 in column 3, close 2.5 -> row 8.
    assert img[0:34, 4].all()
    assert img[17, 3] == 1
    assert img[8, 5] == 1
    # Volume: bar 1 is the largest -> 12 rows; bar 0 -> 6 rows; blank separator row 51.
    assert img[CD.IMG_H - 12 :, 4].all()
    assert img[CD.IMG_H - 6 :, 1].all()
    assert img[CD.IMG_H - 7, 1] == 0
    assert img[51].sum() == 0


def test_draw_degenerate_is_none() -> None:
    """A flat window cannot be scaled and gives no image."""
    x = np.ones(3)
    assert CD.draw(o=x, h=x, lo=x, c=x, ma=x, v=x) is None


def test_daily_images_are_causal() -> None:
    """Changing data after session k leaves the image and vector of k unchanged."""
    ch = _chain(80)
    imgs, idx, vec = CD.daily_images(ch)
    assert imgs.shape[1:] == (64, 60)
    assert idx[0] == CD.WIN + CD.MA_WIN - 2
    k = 50
    pert = _chain(80)
    for arr in (pert.o, pert.h, pert.lo, pert.c, pert.v):
        arr[k + 1 :] *= 1.5
    pert.ret_cc[k + 1 :] = 0.01
    imgs2, idx2, vec2 = CD.daily_images(pert)
    row = int(np.flatnonzero(idx == k)[0])
    assert np.array_equal(imgs[row], imgs2[np.flatnonzero(idx2 == k)[0]])
    assert np.allclose(vec[row], vec2[np.flatnonzero(idx2 == k)[0]])
    assert not np.array_equal(imgs[-1], imgs2[-1])


def test_daily_images_skip_missing_returns() -> None:
    """A missing return removes every image whose window needs it."""
    ch = _chain(80)
    ch.ret_cc[60] = np.nan
    _, idx, _ = CD.daily_images(ch)
    assert not np.any((idx >= 60) & (idx <= 60 + CD.WIN + CD.MA_WIN - 2))


def test_forward_sum() -> None:
    """Forward sums are NaN when a term is missing or past the end."""
    x = np.array([1.0, 2.0, np.nan, 4.0, 5.0, 6.0])
    out = CD.forward_sum(x, 2)
    assert out[0] == pytest.approx(3.0)
    assert np.isnan(out[1])
    assert np.isnan(out[2])
    assert out[3] == pytest.approx(9.0)
    assert np.isnan(out[5])


def test_daily_table_clock() -> None:
    """Mark, fill and the daily bar follow the 15:00 New York clock."""
    ts = pd.to_datetime(["2015-03-02 23:00", "2015-03-03 14:00", "2015-03-03 19:59",
                         "2015-03-03 20:00", "2015-03-03 20:30"], utc=True)  # fmt: skip
    b = pd.DataFrame({"ts": ts, "session_date": [date(2015, 3, 3)] * 5,
                      "instrument_id": [1] * 5, "symbol": ["ZNH5"] * 5,
                      "open": [1.0, 2.0, 3.0, 4.0, 5.0], "high": [1.0, 2.0, 3.0, 9.0, 9.0],
                      "low": [1.0, 2.0, 3.0, 0.1, 0.1], "close": [1.0, 2.0, 3.0, 4.0, 5.0],
                      "volume": [1.0, 1.0, 1.0, 100.0, 100.0]})  # fmt: skip
    ny = b["ts"].dt.tz_convert(CD.NY)
    b = b.assign(ny_date=ny.dt.date, minute=ny.dt.hour * 60 + ny.dt.minute)
    d = CD.daily_table(b).iloc[0]
    assert d["mark"] == 3.0  # 14:59 New York bar (19:59 UTC in winter)
    assert d["fill"] == 4.0  # 15:00 bar
    assert d["high"] == 3.0  # bars after the mark are not in the image's bar
    assert d["volume"] == 3.0
    assert d["open"] == 1.0
