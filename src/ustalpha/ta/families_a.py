"""TA-SCAN families T, R, V, U (agent A): 46 rules exactly as ``catalogue.md``, on 5/15/30/60m bars.

Readings where the catalogue leaves a choice (fixed before any result was seen):

- "Flip" rules hold the last signalled side until the opposite signal (``hold_until_reverse``);
  T19 ("flip each bar") is the sign of the 12-bar return, flat when it is exactly zero.
- Entry/exit rules use ``signals.state_machine``: an opposite entry reverses, exits are checked
  before entries at each bar, "N bars" means a time exit N bars after the entry bar.
- "X crosses L" as an exit is any change of side of X - L after the entry bar (``cross_any``);
  "crosses up through" is ``cross_above`` (previous <= level < current).
- Breakouts compare the close with the extreme of the previous n bars (the current bar excluded);
  "opposite N-bar extreme" exits compare the close with the previous N bars' opposite extreme.
- Range-expansion and ATR-channel rules compare with the ATR of the previous bar.
- R11/R12: a 20-bar high is a high above the previous 20 highs; the divergence compares the
  indicator with its value at the previous such high (mirror for lows).
- V01: a squeeze bar has bandwidth at or below the minimum of the last 120 bandwidths; it arms a
  break; the first later close beyond a band enters and disarms.
- V02: NR7 = range at or below the minimum of the last 7 ranges; only the next bar's close may
  break the NR7 bar's high (long) or low (short); the exit level is the NR7 bar's opposite extreme.
- V03: an inside bar arms the mother bar's high and low (a newer inside bar replaces them); the
  first later close beyond one enters; exit at a close beyond the mother bar's opposite extreme.
- U02/U03: the median volume of the same bar close time (New York) over the previous 20 sessions
  of the contract that have that bar.
- T22: three Heikin-Ashi candles in a row of one colour with no wick on the opposite side (a
  bullish candle with HA low = HA open); exit at the first candle of the opposite colour.
"""

from collections.abc import Callable
from typing import Final

import numpy as np
import pandas as pd

from ustalpha.ta import indicators as ind
from ustalpha.ta.engine import Context, RuleSpec
from ustalpha.ta.signals import (
    FloatArray,
    cross_above,
    cross_any,
    cross_below,
    hold_until_reverse,
    sign_target,
    state_machine,
)

SIZES: Final = (5, 15, 30, 60)

type Arrays = tuple[FloatArray, FloatArray, FloatArray, FloatArray, FloatArray]
type ArrFn = Callable[[Arrays, pd.DataFrame], FloatArray]


def _arrays(b: pd.DataFrame) -> Arrays:
    return (b["open"].to_numpy(dtype=float), b["high"].to_numpy(dtype=float),
            b["low"].to_numpy(dtype=float), b["close"].to_numpy(dtype=float),
            b["volume"].to_numpy(dtype=float))  # fmt: skip


def _wrap(f: ArrFn) -> Callable[[pd.DataFrame, Context], pd.Series]:
    def fn(bars: pd.DataFrame, ctx: Context) -> pd.Series:
        del ctx
        return pd.Series(f(_arrays(bars), bars), index=bars.index, dtype=float)

    return fn


def _gt(a: FloatArray, b: FloatArray | float) -> FloatArray:
    with np.errstate(invalid="ignore"):
        return np.asarray(a > b, dtype=float)


def _lt(a: FloatArray, b: FloatArray | float) -> FloatArray:
    with np.errstate(invalid="ignore"):
        return np.asarray(a < b, dtype=float)


def _flip(a: FloatArray, b: FloatArray) -> FloatArray:
    return hold_until_reverse(_gt(a, b), _lt(a, b))


# ---------------------------------------------------------------------------------------------
# 1. Trend following
# ---------------------------------------------------------------------------------------------


def t01(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """SMA(5) / SMA(20), flip."""
    c = x[3]
    return _flip(ind.sma(c, 5), ind.sma(c, 20))


def t02(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """SMA(10) / SMA(50), flip."""
    c = x[3]
    return _flip(ind.sma(c, 10), ind.sma(c, 50))


def t03(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """EMA(12) / EMA(26), flip."""
    c = x[3]
    return _flip(ind.ema(c, 12), ind.ema(c, 26))


def t04(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """MACD(12,26,9) line vs signal, flip."""
    line, sig, _ = ind.macd(x[3])
    return _flip(line, sig)


def t05(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """MACD histogram zero cross confirmed by the MACD sign; exit when the histogram turns."""
    line, _, hist = ind.macd(x[3])
    zero = np.zeros(len(hist))
    le = cross_above(hist, zero) & (_gt(line, 0.0) > 0)
    se = cross_below(hist, zero) & (_lt(line, 0.0) > 0)
    return state_machine(le, se, cross_below(hist, zero), cross_above(hist, zero))


def t06(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Close vs SMA(20), flip."""
    c = x[3]
    return _flip(c, ind.sma(c, 20))


def _donchian_rule(x: Arrays, n_in: int, n_out: int) -> FloatArray:
    _, h, lo, c, _ = x
    hh_in, ll_in = ind.shift(ind.rolling_max(h, n_in)), ind.shift(ind.rolling_min(lo, n_in))
    hh_out, ll_out = ind.shift(ind.rolling_max(h, n_out)), ind.shift(ind.rolling_min(lo, n_out))
    return state_machine(_gt(c, hh_in), _lt(c, ll_in), _lt(c, ll_out), _gt(c, hh_out))


def t07(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Donchian(20) breakout, exit at the opposite 10-bar extreme (Turtle system 1)."""
    return _donchian_rule(x, 20, 10)


def t08(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Donchian(55) breakout, exit at the opposite 20-bar extreme (Turtle system 2)."""
    return _donchian_rule(x, 55, 20)


def t09(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Bollinger(20,2) breakout (momentum), exit when C crosses SMA20."""
    c = x[3]
    mid, up, lo = ind.bollinger(c)
    ex = cross_any(c, mid)
    return state_machine(_gt(c, up), _lt(c, lo), ex, ex)


def t10(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Keltner(EMA20, 2 x ATR10) breakout, exit when C crosses EMA20."""
    _, h, lo_, c, _ = x
    mid, up, lo = ind.keltner(h, lo_, c)
    ex = cross_any(c, mid)
    return state_machine(_gt(c, up), _lt(c, lo), ex, ex)


def t11(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """ADX(14) > 25 with the leading DI; exit when ADX < 20 or the DIs cross."""
    _, h, lo, c, _ = x
    a, p, m = ind.adx(h, lo, c)
    strong = _gt(a, 25.0) > 0
    le = strong & (_gt(p, m) > 0)
    se = strong & (_gt(m, p) > 0)
    weak = _lt(a, 20.0) > 0
    return state_machine(le, se, weak | (_lt(p, m) > 0), weak | (_lt(m, p) > 0))


def t12(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Parabolic SAR(0.02, 0.2): the SAR trend."""
    _, h, lo, c, _ = x
    return ind.parabolic_sar(h, lo, c)[1]


def t13(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Supertrend(10, 3) direction."""
    _, h, lo, c, _ = x
    return ind.supertrend(h, lo, c)


def t14(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Tenkan/Kijun cross above (long) or below (short) the cloud; exit on the opposite cross."""
    _, h, lo, c, _ = x
    tk, kj, sa, sb = ind.ichimoku(h, lo)
    top, bot = np.fmax(sa, sb), np.fmin(sa, sb)
    up, dn = cross_above(tk, kj), cross_below(tk, kj)
    with np.errstate(invalid="ignore"):
        le = up & (c > top)
        se = dn & (c < bot)
    return state_machine(le, se, dn, up)


def t15(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Aroon(25) up/down cross with the leader above 70; exit on the opposite cross."""
    _, h, lo, _, _ = x
    up, dn = ind.aroon(h, lo)
    cu, cd = cross_above(up, dn), cross_above(dn, up)
    le = cu & (_gt(up, 70.0) > 0)
    se = cd & (_gt(dn, 70.0) > 0)
    return state_machine(le, se, cd, cu)


def t16(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """20-bar regression slope with |t| > 2, sign of the slope; exit when |t| < 1."""
    t = ind.slope_t(x[3], 20)
    ex = _lt(np.abs(t), 1.0)
    return state_machine(_gt(t, 2.0), _lt(t, -2.0), ex, ex)


def t17(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Close above a rising KAMA(10,2,30) (long) / below a falling one (short), flip."""
    c = x[3]
    k = ind.kama(c)
    kp = ind.shift(k)
    with np.errstate(invalid="ignore"):
        lo = (c > k) & (k > kp)
        sh = (c < k) & (k < kp)
    return hold_until_reverse(lo, sh)


def t18(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Efficiency ratio(10) > 0.3 in the direction of the 10-bar change; exit when ER < 0.2."""
    c = x[3]
    er = ind.efficiency_ratio(c, 10)
    chg = c - ind.shift(c, 10)
    on = _gt(er, 0.3) > 0
    ex = _lt(er, 0.2)
    return state_machine(on & (_gt(chg, 0.0) > 0), on & (_lt(chg, 0.0) > 0), ex, ex)


def t19(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Sign of the 12-bar return, re-read every bar."""
    c = x[3]
    return sign_target(c / ind.shift(c, 12) - 1.0)


def t20(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Vortex(14) VI+ / VI- cross, flip."""
    _, h, lo, c, _ = x
    vp, vm = ind.vortex(h, lo, c)
    return _flip(vp, vm)


def t21(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """TRIX(15) vs its 9-bar signal, flip."""
    t, s = ind.trix(x[3])
    return _flip(t, s)


def t22(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Three same-colour Heikin-Ashi candles without an opposite wick; exit on an opposite one."""
    o, h, lo, c, _ = x
    ho, hh, hl, hc = ind.heikin_ashi(o, h, lo, c)
    bull, bear = hc > ho, hc < ho
    bull_clean = bull & (hl >= ho)
    bear_clean = bear & (hh <= ho)

    def three(z: np.ndarray) -> np.ndarray:
        z1 = np.concatenate([[False], z[:-1]])
        z2 = np.concatenate([[False, False], z[:-2]])
        return np.asarray(z & z1 & z2, dtype=bool)

    return state_machine(three(bull_clean), three(bear_clean), bear, bull)


# ---------------------------------------------------------------------------------------------
# 2. Oscillators and mean reversion
# ---------------------------------------------------------------------------------------------


def _const(n: int, v: float) -> FloatArray:
    return np.full(n, v)


def r01(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """RSI(14) up through 30 (long), down through 70 (short); exit when RSI crosses 50."""
    r = ind.rsi(x[3], 14)
    n = len(r)
    ex = cross_any(r, _const(n, 50.0))
    return state_machine(cross_above(r, _const(n, 30.0)), cross_below(r, _const(n, 70.0)), ex, ex)


def r02(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Connors RSI(2) < 10 long, > 90 short; exit when C crosses SMA(5)."""
    c = x[3]
    r = ind.rsi(c, 2)
    ex = cross_any(c, ind.sma(c, 5))
    return state_machine(_lt(r, 10.0), _gt(r, 90.0), ex, ex)


def r03(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Stochastic(14,3,3): %K crosses %D up below 20 / down above 80; exit when %K crosses 50."""
    _, h, lo, c, _ = x
    k, d = ind.stochastic(h, lo, c)
    le = cross_above(k, d) & (_lt(k, 20.0) > 0)
    se = cross_below(k, d) & (_gt(k, 80.0) > 0)
    ex = cross_any(k, _const(len(k), 50.0))
    return state_machine(le, se, ex, ex)


def r04(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Williams %R(14): back above -80 (long), below -20 (short); exit when %R crosses -50."""
    _, h, lo, c, _ = x
    w = ind.williams_r(h, lo, c)
    n = len(w)
    ex = cross_any(w, _const(n, -50.0))
    return state_machine(cross_above(w, _const(n, -80.0)), cross_below(w, _const(n, -20.0)), ex, ex)


def r05(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """CCI(20): back above -100 (long), below +100 (short); exit when CCI crosses 0."""
    _, h, lo, c, _ = x
    v = ind.cci(h, lo, c)
    n = len(v)
    ex = cross_any(v, _const(n, 0.0))
    return state_machine(cross_above(v, _const(n, -100.0)), cross_below(v, _const(n, 100.0)),
                         ex, ex)  # fmt: skip


def r06(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Bollinger(20,2) touch: fade a close outside the band; exit when C crosses SMA20."""
    c = x[3]
    mid, up, lo = ind.bollinger(c)
    ex = cross_any(c, mid)
    return state_machine(_lt(c, lo), _gt(c, up), ex, ex)


def r07(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """The z-score of C vs SMA(20) with sd(20): fade |z| > 2; exit when |z| < 0.5."""
    c = x[3]
    sd = ind.rolling_std(c, 20)
    with np.errstate(divide="ignore", invalid="ignore"):
        z = np.where(sd > 0, (c - ind.sma(c, 20)) / sd, np.nan)
    ex = _lt(np.abs(z), 0.5)
    return state_machine(_lt(z, -2.0), _gt(z, 2.0), ex, ex)


def r08(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """IBS < 0.2 long, > 0.8 short, for the next bar."""
    _, h, lo, c, _ = x
    v = ind.ibs(h, lo, c)
    return _lt(v, 0.2) - _gt(v, 0.8)


def r09(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """MFI(14) < 20 long, > 80 short; exit when MFI crosses 50."""
    _, h, lo, c, v = x
    m = ind.mfi(h, lo, c, v)
    ex = cross_any(m, _const(len(m), 50.0))
    return state_machine(_lt(m, 20.0), _gt(m, 80.0), ex, ex)


def r10(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Ultimate oscillator(7,14,28) < 30 long, > 70 short; exit when it crosses 50."""
    _, h, lo, c, _ = x
    u = ind.ultimate_oscillator(h, lo, c)
    ex = cross_any(u, _const(len(u), 50.0))
    return state_machine(_lt(u, 30.0), _gt(u, 70.0), ex, ex)


def _divergence(
    h: FloatArray, lo: FloatArray, osc: FloatArray, n: int = 20
) -> tuple[np.ndarray, np.ndarray]:
    """Short at a new n-bar high with a lower oscillator than at the previous one; long mirror."""
    with np.errstate(invalid="ignore"):
        new_hi = h > ind.shift(ind.rolling_max(h, n))
        new_lo = lo < ind.shift(ind.rolling_min(lo, n))

    def prev_val(flag: np.ndarray) -> FloatArray:
        idx = np.where(flag, np.arange(len(flag)), -1)
        last = np.maximum.accumulate(idx) if len(idx) else idx
        before = ind.shift(last.astype(float))  # most recent flagged bar strictly before t
        ok = np.nan_to_num(before, nan=-1.0) >= 0
        return np.where(ok, osc[np.maximum(np.nan_to_num(before, nan=0.0).astype(int), 0)], np.nan)

    with np.errstate(invalid="ignore"):
        short = new_hi & (osc < prev_val(new_hi))
        long = new_lo & (osc > prev_val(new_lo))
    return long, short


def r11(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """RSI(14) divergence at 20-bar extremes; exit after 10 bars or when RSI crosses 50."""
    _, h, lo, c, _ = x
    r = ind.rsi(c, 14)
    le, se = _divergence(h, lo, r)
    ex = cross_any(r, _const(len(r), 50.0))
    return state_machine(le, se, ex, ex, max_hold=10)


def r12(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """MACD-line divergence at 20-bar extremes; exit after 10 bars or when MACD crosses signal."""
    _, h, lo, c, _ = x
    line, sig, _ = ind.macd(c)
    le, se = _divergence(h, lo, line)
    ex = cross_any(line, sig)
    return state_machine(le, se, ex, ex, max_hold=10)


def r13(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """RSI(14) as trend: long > 70, short < 30; exit when RSI is back inside 50."""
    r = ind.rsi(x[3], 14)
    return state_machine(_gt(r, 70.0), _lt(r, 30.0), _lt(r, 50.0), _gt(r, 50.0))


# ---------------------------------------------------------------------------------------------
# 3. Volatility and range
# ---------------------------------------------------------------------------------------------


def v01(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Bollinger squeeze (bandwidth at its 120-bar low), then a band break; exit C crosses SMA20."""
    c = x[3]
    mid, up, lo = ind.bollinger(c)
    with np.errstate(divide="ignore", invalid="ignore"):
        bw = (up - lo) / mid
        squeeze = bw <= ind.rolling_min(bw, 120)
        brk_up, brk_dn = c > up, c < lo
    le = np.zeros(len(c), dtype=bool)
    se = np.zeros(len(c), dtype=bool)
    armed = False
    sq, bu, bd = squeeze.tolist(), brk_up.tolist(), brk_dn.tolist()
    for t in range(len(c)):
        if armed and (bu[t] or bd[t]):
            le[t], se[t] = bu[t], bd[t]
            armed = False
        if sq[t]:
            armed = True
    ex = cross_any(c, mid)
    return state_machine(le, se, ex, ex)


def _level_machine(
    c: FloatArray,
    *,
    long_entry: np.ndarray,
    short_entry: np.ndarray,
    long_stop: FloatArray,
    short_stop: FloatArray,
    max_hold: int | None,
) -> FloatArray:
    """Entries with a stop level fixed at entry: a long exits on a close below its level."""
    cl = c.tolist()
    le, se = long_entry.tolist(), short_entry.tolist()
    ls, ss = long_stop.tolist(), short_stop.tolist()
    out = [0.0] * len(cl)
    p, e, lvl = 0, 0, 0.0
    for t in range(len(cl)):
        if p != 0:
            hit = cl[t] < lvl if p > 0 else cl[t] > lvl
            opp = se[t] if p > 0 else le[t]
            if hit or opp or (max_hold is not None and t - e >= max_hold):
                p = 0
        if p == 0:
            if le[t] and not se[t]:
                p, e, lvl = 1, t, ls[t]
            elif se[t] and not le[t]:
                p, e, lvl = -1, t, ss[t]
        out[t] = float(p)
    return np.asarray(out, dtype=float)


def v02(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """NR7, break of its high/low on the next bar; exit after 6 bars or at the opposite extreme."""
    _, h, lo, c, _ = x
    rng = h - lo
    with np.errstate(invalid="ignore"):
        nr7 = rng <= ind.rolling_min(rng, 7)
    prev_nr7 = np.concatenate([[False], nr7[:-1]])
    ph, pl = ind.shift(h), ind.shift(lo)
    with np.errstate(invalid="ignore"):
        le = prev_nr7 & (c > ph)
        se = prev_nr7 & (c < pl)
    return _level_machine(c, long_entry=le, short_entry=se, long_stop=pl, short_stop=ph,
                          max_hold=6)  # fmt: skip


def v03(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Inside bar: the first later close beyond the mother bar; exit at its opposite extreme."""
    _, h, lo, c, _ = x
    n = len(c)
    hl, ll, cl = h.tolist(), lo.tolist(), c.tolist()
    le = np.zeros(n, dtype=bool)
    se = np.zeros(n, dtype=bool)
    stop_l = np.full(n, np.nan)
    stop_s = np.full(n, np.nan)
    armed = False
    mh = ml = 0.0
    for t in range(1, n):
        if armed:
            if cl[t] > mh:
                le[t], stop_l[t], armed = True, ml, False
            elif cl[t] < ml:
                se[t], stop_s[t], armed = True, mh, False
        if hl[t] < hl[t - 1] and ll[t] > ll[t - 1]:
            armed, mh, ml = True, hl[t - 1], ll[t - 1]
    return _level_machine(c, long_entry=le, short_entry=se, long_stop=stop_l,
                          short_stop=stop_s, max_hold=None)  # fmt: skip


def _expansion(x: Arrays) -> tuple[np.ndarray, np.ndarray]:
    o, h, lo, c, _ = x
    a = ind.shift(ind.atr(h, lo, c, 14))
    with np.errstate(invalid="ignore"):
        big = (h - lo) > 2.0 * a
    return big & (c > o), big & (c < o)


def v04(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Range > 2 x ATR(14): follow the bar for 4 bars."""
    up, dn = _expansion(x)
    return state_machine(up, dn, max_hold=4)


def v05(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Range > 2 x ATR(14): fade the bar for 4 bars."""
    up, dn = _expansion(x)
    return state_machine(dn, up, max_hold=4)


def v06(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """ATR channel: C beyond C_prev +/- 1.5 ATR(14), follow; exit on the wrong side of EMA(10)."""
    _, h, lo, c, _ = x
    a = ind.shift(ind.atr(h, lo, c, 14))
    cp = ind.shift(c)
    e = ind.ema(c, 10)
    return state_machine(_gt(c, cp + 1.5 * a), _lt(c, cp - 1.5 * a), _lt(c, e), _gt(c, e))


# ---------------------------------------------------------------------------------------------
# 6. Volume
# ---------------------------------------------------------------------------------------------


def u01(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """OBV vs its SMA(20), flip."""
    o = ind.obv(x[3], x[4])
    return _flip(o, ind.sma(o, 20))


def _spike(x: Arrays, b: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    o, _, _, c, v = x
    key = b["tod_ny"].to_numpy(dtype=np.int64)
    s = pd.Series(v)
    med = (
        s.groupby(key)
        .transform(lambda g: g.rolling(20, min_periods=20).median().shift(1))
        .to_numpy(dtype=float)
    )
    with np.errstate(invalid="ignore"):
        big = v > 3.0 * med
    return big & (c > o), big & (c < o)


def u02(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Volume > 3 x the 20-session median of the same bar time: follow the bar for 3 bars."""
    up, dn = _spike(x, b)
    return state_machine(up, dn, max_hold=3)


def u03(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Volume spike: fade the bar for 3 bars."""
    up, dn = _spike(x, b)
    return state_machine(dn, up, max_hold=3)


def u04(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """Chaikin money flow(20) beyond +/-0.1, follow; exit when |CMF| < 0.05."""
    _, h, lo, c, v = x
    m = ind.chaikin_money_flow(h, lo, c, v)
    ex = _lt(np.abs(m), 0.05)
    return state_machine(_gt(m, 0.1), _lt(m, -0.1), ex, ex)


def u05(x: Arrays, b: pd.DataFrame) -> FloatArray:
    """A/D line vs its EMA(10), flip."""
    _, h, lo, c, v = x
    a = ind.ad_line(h, lo, c, v)
    return _flip(a, ind.ema(a, 10))


_FUNCS: Final[dict[str, ArrFn]] = {
    "T01": t01, "T02": t02, "T03": t03, "T04": t04, "T05": t05, "T06": t06, "T07": t07,
    "T08": t08, "T09": t09, "T10": t10, "T11": t11, "T12": t12, "T13": t13, "T14": t14,
    "T15": t15, "T16": t16, "T17": t17, "T18": t18, "T19": t19, "T20": t20, "T21": t21,
    "T22": t22,
    "R01": r01, "R02": r02, "R03": r03, "R04": r04, "R05": r05, "R06": r06, "R07": r07,
    "R08": r08, "R09": r09, "R10": r10, "R11": r11, "R12": r12, "R13": r13,
    "V01": v01, "V02": v02, "V03": v03, "V04": v04, "V05": v05, "V06": v06,
    "U01": u01, "U02": u02, "U03": u03, "U04": u04, "U05": u05,
}  # fmt: skip

RULES: Final[dict[str, RuleSpec]] = {
    k: RuleSpec(id=k, bar_sizes=SIZES, fn=_wrap(f)) for k, f in _FUNCS.items()
}
