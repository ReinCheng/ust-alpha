"""Known-answer and causality tests for ``ustalpha.ta.indicators`` (hand-computed examples)."""

import math
from collections.abc import Callable

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal
from ustalpha.ta import indicators as ind

NAN = np.nan


def close_to(a: np.ndarray, b: list[float], tol: float = 1e-9) -> None:
    np.testing.assert_allclose(np.asarray(a, dtype=float), np.asarray(b, dtype=float), atol=tol,
                               equal_nan=True)  # fmt: skip


def test_sma_ema_wilder_known() -> None:
    close_to(ind.sma([1, 2, 3, 4, 5], 3), [NAN, NAN, 2, 3, 4])
    # EMA(3): alpha 0.5, seed = mean(2, 4, 6) = 4; 0.5*8 + 0.5*4 = 6; 0.5*4 + 0.5*6 = 5
    close_to(ind.ema([2, 4, 6, 8, 4], 3), [NAN, NAN, 4, 6, 5])
    # Wilder(4): alpha 0.25, seed mean(1..4) = 2.5; 0.25*8 + 0.75*2.5 = 3.875
    close_to(ind.wilder([1, 2, 3, 4, 8], 4), [NAN, NAN, NAN, 2.5, 3.875])
    # NaN prefix (as MACD's signal line) is skipped before seeding
    close_to(ind.ema([NAN, 2, 4, 6, 8], 3), [NAN, NAN, NAN, 4, 6])
    with pytest.raises(ValueError, match="NaN after"):
        ind.ema([1, 2, NAN, 4], 2)


def test_rsi_known() -> None:
    # deltas 1, -1, 2, 0; Wilder(2) gains 0.5, 1.25, 0.625; losses 0.5, 0.25, 0.125
    r = ind.rsi([10, 11, 10, 12, 12], 2)
    close_to(r, [NAN, NAN, 50.0, 100 - 100 / 6, 100 - 100 / 6])
    close_to(ind.rsi([1, 2, 3, 4], 2)[2:], [100.0, 100.0])
    close_to(ind.rsi([1, 1, 1, 1], 2)[2:], [50.0, 50.0])


def test_true_range_atr_known() -> None:
    h, lo, c = [10, 11, 12], [9, 10, 10], [9.5, 10.5, 11]
    close_to(ind.true_range(h, lo, c), [1.0, 1.5, 2.0])
    close_to(ind.atr(h, lo, c, 2), [NAN, 1.25, 1.625])


def test_adx_known() -> None:
    h, lo, c = [10, 11, 12, 11], [9, 10, 10, 9], [9.5, 10.5, 11.5, 9.5]
    a, p, m = ind.adx(h, lo, c, 2)
    # TR 1.5, 2, 2.5; smoothed TR 1.75, 2.125; +DM 1, 1, 0 -> 1, 0.5; -DM 0, 0, 1 -> 0, 0.5
    close_to(p, [NAN, NAN, 100 / 1.75, 50 / 2.125])
    close_to(m, [NAN, NAN, 0.0, 50 / 2.125])
    close_to(a, [NAN, NAN, NAN, 50.0])  # DX 100 then 0, seeded mean


def test_macd_linear_known() -> None:
    # EMA of a linear series with an SMA seed lags by (n - 1) / 2: MACD = 12.5 - 5.5 = 7
    t = np.arange(60, dtype=float)
    line, sig, hist = ind.macd(t)
    assert np.isnan(line[24])
    close_to(line[25:], [7.0] * 35)
    assert np.isnan(sig[32])
    close_to(sig[33:], [7.0] * 27)
    close_to(hist[33:], [0.0] * 27)


def test_bollinger_keltner_donchian() -> None:
    mid, up, lo = ind.bollinger([1, 2, 3], 3)
    sd = math.sqrt(2 / 3)
    close_to(mid, [NAN, NAN, 2.0])
    close_to(up, [NAN, NAN, 2 + 2 * sd])
    close_to(lo, [NAN, NAN, 2 - 2 * sd])
    hh, ll = ind.donchian([1, 3, 2, 5], [0, 1, -1, 2], 2)
    close_to(hh, [NAN, 3, 3, 5])
    close_to(ll, [NAN, 0, -1, -1])
    m, u, d = ind.keltner([2, 2, 2], [1, 1, 1], [1.5, 1.5, 1.5], n=2, n_atr=2, k=2.0)
    close_to(m, [NAN, 1.5, 1.5])
    close_to(u, [NAN, 3.5, 3.5])
    close_to(d, [NAN, -0.5, -0.5])


def test_parabolic_sar_hand_trace() -> None:
    h = [10, 11, 12, 11.5, 10]
    lo = [9, 10, 11, 10, 8]
    c = [9.5, 10.5, 11.5, 10.5, 8.5]
    sar, trend = ind.parabolic_sar(h, lo, c)
    # t1 long, SAR = L0 = 9, EP 11; t2 9.04 capped at 9, EP 12, AF .04; t3 9.12; t4 9.2352 then
    # the low 8 breaks it: reverse to short at the EP 12
    close_to(sar, [NAN, 9.0, 9.0, 9.12, 12.0])
    close_to(trend, [0, 1, 1, 1, -1])


def test_supertrend_hand_trace() -> None:
    h, lo, c = [2, 3, 4, 3, 1], [1, 2, 3, 2, 0], [1.5, 2.5, 3.5, 2.5, 0.5]
    # ATR(1) = TR; lower band ratchets 0.5, 1, 2, 2, 2; the last close 0.5 < 2 turns it down
    close_to(ind.supertrend(h, lo, c, n=1, k=1.0), [1, 1, 1, 1, -1])


def test_ichimoku_is_shifted() -> None:
    h = np.arange(10, dtype=float) + 1
    lo = np.arange(10, dtype=float)
    tk, kj, sa, sb = ind.ichimoku(h, lo, tenkan=2, kijun=3, senkou=4, displacement=2)
    close_to(tk[1:3], [1.0, 2.0])  # (max of 2 highs + min of 2 lows) / 2
    close_to(kj[2:4], [1.5, 2.5])
    # span A at t = (tenkan + kijun) / 2 at t - 2
    close_to(sa[4:6], [(tk[2] + kj[2]) / 2, (tk[3] + kj[3]) / 2])
    assert np.isnan(sb[4])
    assert np.isfinite(sb[5])


def test_aroon_known() -> None:
    up, dn = ind.aroon([1, 3, 2, 1], [1, 0, 2, 3], 2)
    close_to(up, [NAN, NAN, 50.0, 0.0])
    close_to(dn, [NAN, NAN, 50.0, 0.0])


def test_slope_t_known() -> None:
    t = ind.slope_t([1, 2, 2, 4], 4)
    # slope 0.9, RSS 0.7, se sqrt(0.7 / 2 / 5)
    close_to(t, [NAN, NAN, NAN, 0.9 / math.sqrt(0.07)])
    assert ind.slope_t([1, 2, 3, 4], 4)[3] == np.inf
    assert ind.slope_t([2, 2, 2, 2], 4)[3] == 0.0


def test_er_kama_known() -> None:
    close_to(ind.efficiency_ratio([1, 2, 1, 3], 2), [NAN, NAN, 0.0, 1 / 3])
    fs, ss = 2 / 3, 2 / 31
    k2 = 2 + ss**2 * (1 - 2)
    sc3 = ((1 / 3) * (fs - ss) + ss) ** 2
    close_to(ind.kama([1, 2, 1, 3], n=2), [NAN, 2.0, k2, k2 + sc3 * (3 - k2)])


def test_vortex_trix_known() -> None:
    vp, vm = ind.vortex([3, 4, 5], [1, 2, 3], [2, 3, 4], 2)
    close_to(vp, [NAN, NAN, 1.5])
    close_to(vm, [NAN, NAN, 0.5])
    t, s = ind.trix(np.full(80, 5.0))
    assert np.nanmax(np.abs(t)) == 0.0
    assert np.isfinite(s[-1])


def test_heikin_ashi_known() -> None:
    ho, hh, hl, hc = ind.heikin_ashi([1, 2], [3, 4], [0, 1], [2, 3])
    close_to(hc, [1.5, 2.5])
    close_to(ho, [1.5, 1.5])
    close_to(hh, [3.0, 4.0])
    close_to(hl, [0.0, 1.0])


def test_oscillators_known() -> None:
    k, _ = ind.stochastic([3, 4, 5], [1, 2, 3], [2, 4, 4], n=3, k_smooth=1, d_smooth=1)
    close_to(k, [NAN, NAN, 75.0])
    close_to(ind.williams_r([3, 4, 5], [1, 2, 3], [2, 4, 4], 3), [NAN, NAN, -25.0])
    close_to(ind.cci([1, 2, 6], [1, 2, 6], [1, 2, 6], 3), [NAN, NAN, 100.0])
    close_to(ind.ibs([4, 2], [2, 2], [3, 2]), [0.5, NAN])
    close_to(ind.mfi([1, 2, 1.5], [1, 2, 1.5], [1, 2, 1.5], [10, 10, 20], 2), [NAN, NAN, 40.0])
    uo = ind.ultimate_oscillator([2, 3], [1, 1.5], [1.5, 2.5], n1=1, n2=1, n3=1)
    close_to(uo, [NAN, 100 * 1 / 1.5])


def test_volume_indicators_known() -> None:
    close_to(ind.obv([1, 2, 2, 1], [5, 6, 7, 8]), [0, 6, 6, -2])
    close_to(ind.chaikin_money_flow([2, 2], [0, 0], [2, 1], [10, 30], 2), [NAN, 0.25])
    close_to(ind.ad_line([2, 2], [0, 0], [2, 1], [10, 30]), [10.0, 10.0])


# ---------------------------------------------------------------------------------------------
# Causality: value at t unchanged when later bars are altered (and on truncation)
# ---------------------------------------------------------------------------------------------


def ohlcv(n: int = 400, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    c = 100 + np.cumsum(rng.normal(0, 0.05, n))
    o = c + rng.normal(0, 0.02, n)
    h = np.maximum(o, c) + np.abs(rng.normal(0, 0.03, n))
    lo = np.minimum(o, c) - np.abs(rng.normal(0, 0.03, n))
    v = rng.integers(1, 1000, n).astype(float)
    idx = pd.date_range("2016-01-04 14:00", periods=n, freq="5min", tz="UTC")
    return pd.DataFrame({"open": o, "high": h, "low": lo, "close": c, "volume": v}, index=idx)


type F = Callable[[pd.DataFrame], dict[str, np.ndarray]]

CASES: dict[str, F] = {
    "sma": lambda d: {"x": ind.sma(d["close"], 20)},
    "ema": lambda d: {"x": ind.ema(d["close"], 12)},
    "rsi": lambda d: {"x": ind.rsi(d["close"], 14)},
    "atr": lambda d: {"x": ind.atr(d["high"], d["low"], d["close"], 14)},
    "adx": lambda d: dict(zip("apm", ind.adx(d["high"], d["low"], d["close"]), strict=True)),
    "macd": lambda d: dict(zip("lsh", ind.macd(d["close"]), strict=True)),
    "bollinger": lambda d: dict(zip("mul", ind.bollinger(d["close"]), strict=True)),
    "keltner": lambda d: dict(zip("mul", ind.keltner(d["high"], d["low"], d["close"]),
                                  strict=True)),
    "donchian": lambda d: dict(zip("hl", ind.donchian(d["high"], d["low"], 20), strict=True)),
    "psar": lambda d: dict(zip("st", ind.parabolic_sar(d["high"], d["low"], d["close"]),
                               strict=True)),
    "supertrend": lambda d: {"x": ind.supertrend(d["high"], d["low"], d["close"])},
    "ichimoku": lambda d: dict(zip("tkab", ind.ichimoku(d["high"], d["low"]), strict=True)),
    "aroon": lambda d: dict(zip("ud", ind.aroon(d["high"], d["low"]), strict=True)),
    "slope_t": lambda d: {"x": ind.slope_t(d["close"], 20)},
    "er": lambda d: {"x": ind.efficiency_ratio(d["close"], 10)},
    "kama": lambda d: {"x": ind.kama(d["close"])},
    "vortex": lambda d: dict(zip("pm", ind.vortex(d["high"], d["low"], d["close"]), strict=True)),
    "trix": lambda d: dict(zip("ts", ind.trix(d["close"]), strict=True)),
    "heikin_ashi": lambda d: dict(zip("ohlc", ind.heikin_ashi(d["open"], d["high"], d["low"],
                                                             d["close"]), strict=True)),
    "stochastic": lambda d: dict(zip("kd", ind.stochastic(d["high"], d["low"], d["close"]),
                                     strict=True)),
    "williams_r": lambda d: {"x": ind.williams_r(d["high"], d["low"], d["close"])},
    "cci": lambda d: {"x": ind.cci(d["high"], d["low"], d["close"])},
    "ibs": lambda d: {"x": ind.ibs(d["high"], d["low"], d["close"])},
    "mfi": lambda d: {"x": ind.mfi(d["high"], d["low"], d["close"], d["volume"])},
    "uo": lambda d: {"x": ind.ultimate_oscillator(d["high"], d["low"], d["close"])},
    "obv": lambda d: {"x": ind.obv(d["close"], d["volume"])},
    "cmf": lambda d: {"x": ind.chaikin_money_flow(d["high"], d["low"], d["close"], d["volume"])},
    "ad": lambda d: {"x": ind.ad_line(d["high"], d["low"], d["close"], d["volume"])},
}  # fmt: skip


@pytest.mark.parametrize("name", sorted(CASES))
def test_indicator_causal(name: str) -> None:
    f = CASES[name]
    assert_causal(lambda d: pd.DataFrame(f(d), index=d.index), ohlcv(), atol=1e-9)
