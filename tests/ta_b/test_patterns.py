"""Known-answer tests for the Lo-Mamaysky-Wang pattern algorithm (P01-P05) and flags (P06)."""

import numpy as np
import pytest

from tests.ta_b._bars import FakeCtx, ohlc_bars
from ustalpha.ta.families_b import patterns as pat


def test_cv_bandwidth_prefers_smoothing_for_a_noisy_curve():
    rng = np.random.default_rng(3)
    x = np.linspace(0, 2 * np.pi, pat.WINDOW)
    clean = np.sin(x)
    noisy = clean + 0.3 * rng.standard_normal(pat.WINDOW)
    h = pat.cv_bandwidth(np.vstack([noisy, clean]))
    assert pat.H_GRID[0] < h[0] < pat.H_GRID[-1]  # interior optimum for signal + noise
    # leave-one-out CV agrees with a direct computation at the chosen bandwidth
    lag = np.arange(pat.WINDOW)[:, None] - np.arange(pat.WINDOW)[None, :]
    k = np.exp(-(lag**2) / (2 * h[0] ** 2))
    np.fill_diagonal(k, 0.0)
    fit = (k @ noisy) / k.sum(axis=1)
    cv_best = np.mean((noisy - fit) ** 2)
    for hh in pat.H_GRID:
        k = np.exp(-(lag**2) / (2 * hh**2))
        np.fill_diagonal(k, 0.0)
        assert np.mean((noisy - (k @ noisy) / k.sum(axis=1)) ** 2) >= cv_best - 1e-12


def test_kernel_slope_sign_matches_numerical_derivative():
    rng = np.random.default_rng(5)
    p = np.cumsum(rng.standard_normal(pat.WINDOW))
    h = 2.0
    s = pat.kernel_slope_sign(p[None, :], np.array([h]))[0]

    def m(x: float) -> float:
        w = np.exp(-((x - np.arange(pat.WINDOW)) ** 2) / (2 * h * h))
        return float((w * p).sum() / w.sum())

    num = np.array([m(x + 1e-5) - m(x - 1e-5) for x in range(pat.WINDOW)])
    big = np.abs(num) > 1e-9
    np.testing.assert_array_equal(s[big], np.sign(num[big]))


def test_extrema_of_a_sine_alternate_at_known_dates():
    x = np.arange(pat.WINDOW, dtype=float)
    p = np.sin(2 * np.pi * x / 19)
    s = pat.kernel_slope_sign(p[None, :], np.array([0.3]))[0]
    ext = pat.extrema(p, s)
    assert [(j, k) for j, k, _ in ext] == [(5, 1), (14, -1), (24, 1), (33, -1)]


def _ext(vals: list[float], first: int, start: int = 10) -> list[tuple[int, int, float]]:
    pos = [pat.FINAL_POS - 6 * (len(vals) - 1 - i) for i in range(len(vals))]
    assert pos[0] >= 0
    assert start >= 0
    return [
        (pp, first * (1 if i % 2 == 0 else -1), v)
        for i, (pp, v) in enumerate(zip(pos, vals, strict=True))
    ]


def _codes(vals: list[float], first: int) -> set[int]:
    return {d.code for d in pat.classify(_ext(vals, first), t=100)}


@pytest.mark.parametrize(
    ("vals", "first", "code"),
    [
        ([100.0, 99.0, 101.0, 99.1, 100.1], 1, pat.HS),
        ([100.0, 101.0, 99.0, 100.9, 99.9], -1, pat.IHS),
        ([100.0, 99.0, 100.5, 98.5, 101.0], 1, pat.BTOP),
        ([100.0, 101.0, 99.5, 101.5, 99.0], -1, pat.BBOT),
        ([101.0, 99.0, 100.5, 99.5, 100.2], 1, pat.TTOP),
        ([99.0, 101.0, 99.5, 100.5, 99.8], -1, pat.TBOT),
        ([100.0, 99.0, 100.1, 99.05, 100.05], 1, pat.RTOP),
        ([99.0, 100.0, 99.05, 100.1, 98.95], -1, pat.RBOT),
    ],
)
def test_five_extrema_definitions(vals: list[float], first: int, code: int):
    assert code in _codes(vals, first)


def test_definitions_reject_wrong_shapes():
    # E1 a minimum cannot make a head-and-shoulders top
    assert pat.HS not in _codes([100.0, 99.0, 101.0, 99.1, 100.1], -1)
    # shoulders more than 1.5% apart
    assert pat.HS not in _codes([100.0, 99.0, 104.0, 99.1, 103.2], 1)
    # rectangle tops more than 0.75% from their average
    assert pat.RTOP not in _codes([100.0, 99.0, 101.5, 99.05, 100.05], 1)
    # pattern not completed at window position l - 1
    ext = [(p - 1, k, v) for p, k, v in _ext([100.0, 99.0, 101.0, 99.1, 100.1], 1)]
    assert pat.classify(ext, t=100) == []


def test_double_top_and_bottom():
    top = [(5, 1, 100.0), (12, -1, 99.0), (20, 1, 99.5), (27, -1, 99.2), (34, 1, 100.1)]
    found = {d.code: d for d in pat.classify(top, t=50)}
    assert pat.DTOP in found
    assert found[pat.DTOP].upper == pytest.approx(100.1)
    # tops too close in time (34 - 13 = 21 <= 22)
    near = [(13, 1, 100.0), (20, -1, 99.0), (27, 1, 99.5), (30, -1, 99.2), (34, 1, 100.1)]
    assert pat.DTOP not in {d.code for d in pat.classify(near, t=50)}
    bottom = [(p, -k, 200.0 - v) for p, k, v in top]
    assert pat.DBOT in {d.code for d in pat.classify(bottom, t=50)}


def test_detect_lmw_finds_a_head_and_shoulders_end_to_end():
    knots = [(0, 99.5), (6, 100.5), (13, 99.6), (20, 101.2), (27, 99.7), (34, 100.4), (37, 100.0)]
    xs, ys = zip(*knots, strict=True)
    close = np.interp(np.arange(pat.WINDOW), xs, ys)
    found = pat.detect_lmw(close)
    assert any(d.code == pat.HS and d.t == pat.WINDOW - 1 for d in found)
    hs = next(d for d in found if d.code == pat.HS)
    assert hs.upper == pytest.approx(101.2)  # invalidation at the head


def test_reversal_targets_hold_six_bars_or_invalidate():
    close = np.full(20, 100.0)
    dets = [pat.Detection(t=3, code=pat.HS, upper=101.0, lower=101.0)]
    out = pat.reversal_targets(close, dets, bull=pat.IHS, bear=pat.HS)
    assert (out[:3] == 0).all()
    assert (out[3:9] == -1).all()
    assert (out[9:] == 0).all()
    close[5] = 101.5  # close beyond the head
    out = pat.reversal_targets(close, dets, bull=pat.IHS, bear=pat.HS)
    assert (out[3:5] == -1).all()
    assert (out[5:] == 0).all()


def test_breakout_targets_trade_first_close_beyond_within_six_bars():
    close = np.full(20, 100.0)
    close[6:] = 100.6
    dets = [pat.Detection(t=2, code=pat.TTOP, upper=100.5, lower=99.5)]
    out = pat.breakout_targets(close, dets, (pat.TTOP, pat.TBOT))
    assert (out[:6] == 0).all()
    assert (out[6:12] == 1).all()
    assert (out[12:] == 0).all()
    late = np.full(20, 100.0)
    late[10:] = 100.6  # 8 bars after detection: too late
    assert (pat.breakout_targets(late, dets, (pat.TTOP, pat.TBOT)) == 0).all()


def test_bull_flag():
    rows = [(100.0, 100.05, 99.95, 100.0)] * 20
    for k in range(1, 11):
        c = 100.0 + 0.2 * k
        rows.append((c - 0.2, c + 0.02, c - 0.22, c))
    for k, half in enumerate([0.15, 0.125, 0.1, 0.075, 0.05, 0.025]):
        c = 101.95 - 0.05 * k
        rows.append((c + 0.02, c + half, c - half, c))
    rows.append((101.7, 102.35, 101.7, 102.3))  # breakout
    rows += [(102.3, 102.35, 102.25, 102.3)] * 8
    bars = ohlc_bars(rows)
    out = pat.RULE_FNS["P06"](bars, FakeCtx("ZN", 5, {})).to_numpy()
    b = 36
    assert (out[:b] == 0).all()
    assert (out[b : b + 6] == 1).all()
    assert (out[b + 6 :] == 0).all()
