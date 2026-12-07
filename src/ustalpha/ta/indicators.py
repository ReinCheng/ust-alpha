"""Textbook technical indicators on bar arrays (TA-SCAN), causal and NaN during warm-up.

Every function takes aligned one-dimensional arrays of one contract segment in bar order and
returns float arrays of the same length; the value at bar t uses bars <= t only. Conventions
(fixed before any result was seen; the catalogue gives only the parameters):

- SMA: mean of the last n values. EMA: alpha = 2 / (n + 1), seeded with the SMA of the first n
  valid values (StockCharts). Wilder's smoothing (RSI, ATR, ADX): alpha = 1 / n, seeded the same
  way.
- True range at the first bar is high - low; afterwards max(H - L, |H - C_prev|, |L - C_prev|).
- Standard deviations (Bollinger, z-score) are population (ddof = 0), as Bollinger defines them.
- Where a ratio has a zero denominator (flat bars) the neutral value is returned (RSI and MFI 50,
  stochastic 50, %R -50, CCI 0, CMF 0, efficiency ratio 0); IBS is NaN on a zero-range bar.
"""

import numpy as np
import numpy.typing as npt
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view
from scipy.signal import lfilter

type Arr = npt.NDArray[np.float64]


def _a(x: npt.ArrayLike) -> Arr:
    return np.asarray(x, dtype=float)


def _nan(n: int) -> Arr:
    return np.full(n, np.nan)


def shift(x: npt.ArrayLike, k: int = 1) -> Arr:
    """Value k bars back, x[t - k] (NaN for the first k bars)."""
    a = _a(x)
    out = _nan(len(a))
    if k < len(a):
        out[k:] = a[: len(a) - k]
    return out


def rolling_sum(x: npt.ArrayLike, n: int) -> Arr:
    """Sum of the last n values (NaN if any is NaN or fewer than n)."""
    return pd.Series(_a(x)).rolling(n, min_periods=n).sum().to_numpy(dtype=float)


def sma(x: npt.ArrayLike, n: int) -> Arr:
    """Simple moving average of the last n values."""
    return pd.Series(_a(x)).rolling(n, min_periods=n).mean().to_numpy(dtype=float)


def rolling_std(x: npt.ArrayLike, n: int) -> Arr:
    """Population standard deviation of the last n values."""
    return pd.Series(_a(x)).rolling(n, min_periods=n).std(ddof=0).to_numpy(dtype=float)


def rolling_max(x: npt.ArrayLike, n: int) -> Arr:
    """Maximum of the last n values (including the current one)."""
    return pd.Series(_a(x)).rolling(n, min_periods=n).max().to_numpy(dtype=float)


def rolling_min(x: npt.ArrayLike, n: int) -> Arr:
    """Minimum of the last n values (including the current one)."""
    return pd.Series(_a(x)).rolling(n, min_periods=n).min().to_numpy(dtype=float)


def _recursive(x: npt.ArrayLike, n: int, alpha: float) -> Arr:
    """Recursive mean y = alpha x + (1 - alpha) y_prev, seeded with the mean of n first values."""
    a = _a(x)
    out = _nan(len(a))
    finite = np.flatnonzero(np.isfinite(a))
    if not len(finite):
        return out
    f = int(finite[0])
    if not np.isfinite(a[f:]).all():
        msg = "recursive average: NaN after the first valid value"
        raise ValueError(msg)
    s = f + n - 1
    if s >= len(a):
        return out
    seed = float(a[f : s + 1].mean())
    out[s] = seed
    if s + 1 < len(a):
        y, _ = lfilter([alpha], [1.0, -(1.0 - alpha)], a[s + 1 :], zi=[(1.0 - alpha) * seed])
        out[s + 1 :] = y
    return out


def ema(x: npt.ArrayLike, n: int) -> Arr:
    """Exponential moving average, alpha = 2 / (n + 1), SMA seed."""
    return _recursive(x, n, 2.0 / (n + 1.0))


def wilder(x: npt.ArrayLike, n: int) -> Arr:
    """Wilder's smoothing (RMA), alpha = 1 / n, SMA seed."""
    return _recursive(x, n, 1.0 / n)


def rsi(close: npt.ArrayLike, n: int = 14) -> Arr:
    """Wilder's RSI in [0, 100]; first value at bar n."""
    c = _a(close)
    d = np.diff(c, prepend=np.nan)
    gain = np.where(np.isnan(d), np.nan, np.maximum(d, 0.0))
    loss = np.where(np.isnan(d), np.nan, np.maximum(-d, 0.0))
    ag, al = wilder(gain, n), wilder(loss, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = 100.0 - 100.0 / (1.0 + ag / al)
    r = np.where((al == 0) & (ag > 0), 100.0, r)
    return np.where((al == 0) & (ag == 0), 50.0, r)


def true_range(high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike) -> Arr:
    """True range; the first bar's is high - low."""
    h, lo, c = _a(high), _a(low), _a(close)
    cp = shift(c)
    tr = np.fmax(h - lo, np.fmax(np.abs(h - cp), np.abs(lo - cp)))
    if len(tr):
        tr[0] = h[0] - lo[0]
    return tr


def atr(high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, n: int = 14) -> Arr:
    """Wilder's average true range; first value at bar n - 1 (mean of the first n TRs)."""
    return wilder(true_range(high, low, close), n)


def adx(
    high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, n: int = 14
) -> tuple[Arr, Arr, Arr]:
    """Wilder's ADX, +DI and -DI (DI from bar n, ADX from bar 2n - 1)."""
    h, lo, c = _a(high), _a(low), _a(close)
    up = h - shift(h)
    dn = shift(lo) - lo
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = true_range(h, lo, c)
    if len(tr):
        pdm[0] = mdm[0] = tr[0] = np.nan
    s_tr, s_p, s_m = wilder(tr, n), wilder(pdm, n), wilder(mdm, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = np.where(s_tr > 0, 100.0 * s_p / s_tr, 0.0)
        mdi = np.where(s_tr > 0, 100.0 * s_m / s_tr, 0.0)
        tot = pdi + mdi
        dx = np.where(tot > 0, 100.0 * np.abs(pdi - mdi) / tot, 0.0)
    nan = np.isnan(s_tr)
    pdi[nan] = mdi[nan] = dx[nan] = np.nan
    return wilder(dx, n), pdi, mdi


def macd(
    close: npt.ArrayLike, fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[Arr, Arr, Arr]:
    """MACD line (EMA fast - EMA slow), signal line (EMA of the line) and histogram."""
    line = ema(close, fast) - ema(close, slow)
    sig = ema(line, signal)
    return line, sig, line - sig


def bollinger(close: npt.ArrayLike, n: int = 20, k: float = 2.0) -> tuple[Arr, Arr, Arr]:
    """Middle (SMA), upper and lower bands (population sd)."""
    mid = sma(close, n)
    sd = rolling_std(close, n)
    return mid, mid + k * sd, mid - k * sd


def keltner(
    high: npt.ArrayLike,
    low: npt.ArrayLike,
    close: npt.ArrayLike,
    *,
    n: int = 20,
    n_atr: int = 10,
    k: float = 2.0,
) -> tuple[Arr, Arr, Arr]:
    """Keltner channel: EMA(n) middle, +/- k x ATR(n_atr)."""
    mid = ema(close, n)
    a = atr(high, low, close, n_atr)
    return mid, mid + k * a, mid - k * a


def donchian(high: npt.ArrayLike, low: npt.ArrayLike, n: int) -> tuple[Arr, Arr]:
    """Highest high and lowest low of the last n bars including the current bar."""
    return rolling_max(high, n), rolling_min(low, n)


def parabolic_sar(
    high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, af0: float = 0.02,
    af_max: float = 0.2,
) -> tuple[Arr, Arr]:  # fmt: skip
    """Wilder's Parabolic SAR and trend (+1 long, -1 short; 0 at bar 0).

    Start at bar 1: long if C1 >= C0 (SAR = L0, EP = max(H0, H1)), else short (SAR = H0,
    EP = min(L0, L1)). Each later bar: SAR += AF (EP - SAR), capped by the two previous lows
    (long) or highs (short); a low below (high above) the SAR reverses: SAR := EP, EP := the bar's
    extreme, AF := af0; otherwise a new extreme raises AF by af0 up to af_max.
    """
    h, lo, c = _a(high).tolist(), _a(low).tolist(), _a(close).tolist()
    n = len(h)
    sar = [np.nan] * n
    trend = [0.0] * n
    if n < 2:
        return np.asarray(sar), np.asarray(trend)
    long = c[1] >= c[0]
    s = lo[0] if long else h[0]
    ep = max(h[0], h[1]) if long else min(lo[0], lo[1])
    af = af0
    sar[1], trend[1] = s, 1.0 if long else -1.0
    for t in range(2, n):
        s = s + af * (ep - s)
        if long:
            s = min(s, lo[t - 1], lo[t - 2])
            if lo[t] < s:
                long, s, ep, af = False, ep, lo[t], af0
            elif h[t] > ep:
                ep, af = h[t], min(af + af0, af_max)
        else:
            s = max(s, h[t - 1], h[t - 2])
            if h[t] > s:
                long, s, ep, af = True, ep, h[t], af0
            elif lo[t] < ep:
                ep, af = lo[t], min(af + af0, af_max)
        sar[t], trend[t] = s, 1.0 if long else -1.0
    return np.asarray(sar, dtype=float), np.asarray(trend, dtype=float)


def supertrend(
    high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, n: int = 10, k: float = 3.0
) -> Arr:
    """Supertrend direction (+1 up, -1 down, 0 during warm-up).

    Bands hl2 +/- k ATR(n); the upper band only moves down (unless the previous close was above
    it), the lower only up (unless the previous close was below it). Direction turns up when the
    close is above the upper band, down when below the lower band; it starts at the first ATR bar
    as +1 if the close >= hl2, else -1.
    """
    h, lo, c = _a(high), _a(low), _a(close)
    a = atr(h, lo, c, n)
    hl2 = (h + lo) / 2.0
    bu, bl = (hl2 + k * a).tolist(), (hl2 - k * a).tolist()
    cl = c.tolist()
    out = [0.0] * len(cl)
    valid = np.flatnonzero(np.isfinite(a))
    if not len(valid):
        return np.asarray(out)
    t0 = int(valid[0])
    fu, fl = bu[t0], bl[t0]
    d = 1.0 if cl[t0] >= hl2[t0] else -1.0
    out[t0] = d
    for t in range(t0 + 1, len(cl)):
        nfu = bu[t] if (bu[t] < fu or cl[t - 1] > fu) else fu
        nfl = bl[t] if (bl[t] > fl or cl[t - 1] < fl) else fl
        if d < 0 and cl[t] > nfu:
            d = 1.0
        elif d > 0 and cl[t] < nfl:
            d = -1.0
        fu, fl = nfu, nfl
        out[t] = d
    return np.asarray(out, dtype=float)


def ichimoku(
    high: npt.ArrayLike, low: npt.ArrayLike, *, tenkan: int = 9, kijun: int = 26, senkou: int = 52,
    displacement: int = 26,
) -> tuple[Arr, Arr, Arr, Arr]:  # fmt: skip
    """Tenkan, Kijun and the cloud at t (spans computed at t - displacement: causal)."""

    def mid(n: int) -> Arr:
        return (rolling_max(high, n) + rolling_min(low, n)) / 2.0

    tk, kj = mid(tenkan), mid(kijun)
    span_a = shift((tk + kj) / 2.0, displacement)
    span_b = shift(mid(senkou), displacement)
    return tk, kj, span_a, span_b


def aroon(high: npt.ArrayLike, low: npt.ArrayLike, n: int = 25) -> tuple[Arr, Arr]:
    """Aroon up and down over the last n + 1 bars: 100 (n - bars since the extreme) / n.

    Ties go to the most recent extreme.
    """
    h, lo = _a(high), _a(low)
    up, dn = _nan(len(h)), _nan(len(h))
    if len(h) <= n:
        return up, dn
    wh = sliding_window_view(h, n + 1)[:, ::-1]
    wl = sliding_window_view(lo, n + 1)[:, ::-1]
    up[n:] = 100.0 * (n - np.argmax(wh, axis=1)) / n
    dn[n:] = 100.0 * (n - np.argmin(wl, axis=1)) / n
    return up, dn


def slope_t(close: npt.ArrayLike, n: int = 20) -> Arr:
    """The t statistic of the OLS slope of the last n closes on time (residual df n - 2).

    A perfect fit gives +/- inf (0 for a flat window).
    """
    c = _a(close)
    out = _nan(len(c))
    if len(c) < n:
        return out
    x = np.arange(n, dtype=float)
    xc = x - x.mean()
    sxx = float(xc @ xc)
    w = sliding_window_view(c, n)
    b = (w @ xc) / sxx
    dev = w - w.mean(axis=1, keepdims=True)
    syy = np.einsum("ij,ij->i", dev, dev)
    rss = np.maximum(syy - b * b * sxx, 0.0)
    se = np.sqrt(rss / (n - 2) / sxx)
    with np.errstate(divide="ignore", invalid="ignore"):
        t = np.where(se > 1e-12 * np.maximum(np.abs(b), 1e-300), b / se, np.sign(b) * np.inf)
    out[n - 1 :] = np.where(b == 0, 0.0, t)
    return out


def efficiency_ratio(close: npt.ArrayLike, n: int = 10) -> Arr:
    """Kaufman: |C_t - C_{t-n}| / sum of |C_i - C_{i-1}| over the last n changes (0 if flat)."""
    c = _a(close)
    change = np.abs(c - shift(c, n))
    vol = rolling_sum(np.abs(np.diff(c, prepend=np.nan)), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        er = np.where(vol > 0, change / vol, 0.0)
    return np.where(np.isnan(vol), np.nan, er)


def kama(close: npt.ArrayLike, n: int = 10, fast: int = 2, slow: int = 30) -> Arr:
    """Kaufman adaptive moving average, seeded with the close at bar n - 1."""
    c = _a(close)
    er = efficiency_ratio(c, n)
    fs, ss = 2.0 / (fast + 1.0), 2.0 / (slow + 1.0)
    sc = ((er * (fs - ss) + ss) ** 2).tolist()
    cl = c.tolist()
    out = [np.nan] * len(cl)
    if len(cl) < n:
        return np.asarray(out)
    k = cl[n - 1]
    out[n - 1] = k
    for t in range(n, len(cl)):
        k = k + sc[t] * (cl[t] - k)
        out[t] = k
    return np.asarray(out, dtype=float)


def vortex(
    high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, n: int = 14
) -> tuple[Arr, Arr]:
    """VI+ and VI- over n bars (from bar n)."""
    h, lo, c = _a(high), _a(low), _a(close)
    vp = np.abs(h - shift(lo))
    vm = np.abs(lo - shift(h))
    tr = true_range(h, lo, c)
    if len(tr):
        tr[0] = np.nan
    s = rolling_sum(tr, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return rolling_sum(vp, n) / s, rolling_sum(vm, n) / s


def trix(close: npt.ArrayLike, n: int = 15, signal: int = 9) -> tuple[Arr, Arr]:
    """TRIX (percent one-bar change of the triple EMA) and its EMA signal line."""
    e3 = ema(ema(ema(close, n), n), n)
    t = 100.0 * (e3 / shift(e3) - 1.0)
    return t, ema(t, signal)


def heikin_ashi(
    open_: npt.ArrayLike, high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike
) -> tuple[Arr, Arr, Arr, Arr]:
    """Heikin-Ashi open, high, low, close (HA open seeded with (O0 + C0) / 2)."""
    o, h, lo, c = _a(open_), _a(high), _a(low), _a(close)
    hc = (o + h + lo + c) / 4.0
    ho = _nan(len(o))
    if len(o):
        seed = (o[0] + c[0]) / 2.0
        ho[0] = seed
        if len(o) > 1:
            y, _ = lfilter([0.5], [1.0, -0.5], hc[:-1], zi=[0.5 * seed])
            ho[1:] = y
    return ho, np.maximum(h, np.maximum(ho, hc)), np.minimum(lo, np.minimum(ho, hc)), hc


def stochastic(
    high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, *, n: int = 14,
    k_smooth: int = 3, d_smooth: int = 3,
) -> tuple[Arr, Arr]:  # fmt: skip
    """Full stochastic: %K = SMA(k_smooth) of raw %K(n), %D = SMA(d_smooth) of %K."""
    hh, ll = rolling_max(high, n), rolling_min(low, n)
    rng = hh - ll
    with np.errstate(divide="ignore", invalid="ignore"):
        raw = np.where(rng > 0, 100.0 * (_a(close) - ll) / rng, 50.0)
    raw = np.where(np.isnan(rng), np.nan, raw)
    k = sma(raw, k_smooth)
    return k, sma(k, d_smooth)


def williams_r(high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, n: int = 14) -> Arr:
    """Williams %R in [-100, 0]."""
    hh, ll = rolling_max(high, n), rolling_min(low, n)
    rng = hh - ll
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(rng > 0, -100.0 * (hh - _a(close)) / rng, -50.0)
    return np.where(np.isnan(rng), np.nan, r)


def cci(high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, n: int = 20) -> Arr:
    """Commodity channel index: (TP - SMA(TP)) / (0.015 x mean absolute deviation)."""
    tp = (_a(high) + _a(low) + _a(close)) / 3.0
    out = _nan(len(tp))
    if len(tp) < n:
        return out
    w = sliding_window_view(tp, n)
    m = w.mean(axis=1)
    mad = np.abs(w - m[:, None]).mean(axis=1)
    with np.errstate(divide="ignore", invalid="ignore"):
        out[n - 1 :] = np.where(mad > 0, (tp[n - 1 :] - m) / (0.015 * mad), 0.0)
    return out


def ibs(high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike) -> Arr:
    """Internal bar strength (C - L) / (H - L); NaN on a zero-range bar."""
    h, lo, c = _a(high), _a(low), _a(close)
    rng = h - lo
    with np.errstate(divide="ignore", invalid="ignore"):
        return np.where(rng > 0, (c - lo) / rng, np.nan)


def mfi(
    high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, volume: npt.ArrayLike,
    n: int = 14,
) -> Arr:  # fmt: skip
    """Money flow index over n typical-price changes (from bar n)."""
    tp = (_a(high) + _a(low) + _a(close)) / 3.0
    flow = tp * _a(volume)
    d = np.diff(tp, prepend=np.nan)
    pos = np.where(np.isnan(d), np.nan, np.where(d > 0, flow, 0.0))
    neg = np.where(np.isnan(d), np.nan, np.where(d < 0, flow, 0.0))
    sp, sn = rolling_sum(pos, n), rolling_sum(neg, n)
    tot = sp + sn
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(tot > 0, 100.0 * sp / tot, 50.0)
    return np.where(np.isnan(tot), np.nan, out)


def ultimate_oscillator(
    high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, *, n1: int = 7, n2: int = 14,
    n3: int = 28,
) -> Arr:  # fmt: skip
    """Williams' ultimate oscillator 100 (4 A1 + 2 A2 + A3) / 7 (from bar n3)."""
    h, lo, c = _a(high), _a(low), _a(close)
    cp = shift(c)
    bp = c - np.fmin(lo, cp)
    tr = np.fmax(h, cp) - np.fmin(lo, cp)
    if len(c):
        bp[0] = tr[0] = np.nan

    def avg(n: int) -> Arr:
        s_tr = rolling_sum(tr, n)
        with np.errstate(divide="ignore", invalid="ignore"):
            r = np.where(s_tr > 0, rolling_sum(bp, n) / s_tr, 0.5)
        return np.where(np.isnan(s_tr), np.nan, r)

    return 100.0 * (4.0 * avg(n1) + 2.0 * avg(n2) + avg(n3)) / 7.0


def obv(close: npt.ArrayLike, volume: npt.ArrayLike) -> Arr:
    """On-balance volume, 0 at the first bar."""
    c, v = _a(close), _a(volume)
    step = np.sign(np.diff(c, prepend=c[0] if len(c) else np.nan)) * v
    return np.cumsum(step)


def money_flow_volume(
    high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, volume: npt.ArrayLike
) -> Arr:
    """Chaikin money flow volume ((C - L) - (H - C)) / (H - L) x V (0 on a zero-range bar)."""
    h, lo, c = _a(high), _a(low), _a(close)
    rng = h - lo
    with np.errstate(divide="ignore", invalid="ignore"):
        mfm = np.where(rng > 0, ((c - lo) - (h - c)) / rng, 0.0)
    return mfm * _a(volume)


def chaikin_money_flow(
    high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, volume: npt.ArrayLike,
    n: int = 20,
) -> Arr:  # fmt: skip
    """CMF: sum of money flow volume over sum of volume, n bars (0 if no volume)."""
    sv = rolling_sum(volume, n)
    sm = rolling_sum(money_flow_volume(high, low, close, volume), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(sv > 0, sm / sv, 0.0)
    return np.where(np.isnan(sv), np.nan, out)


def ad_line(
    high: npt.ArrayLike, low: npt.ArrayLike, close: npt.ArrayLike, volume: npt.ArrayLike
) -> Arr:
    """Accumulation/distribution line: cumulative money flow volume."""
    return np.cumsum(money_flow_volume(high, low, close, volume))
