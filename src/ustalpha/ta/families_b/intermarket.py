"""Family I: intermarket rules I01-I02 (catalogue section 10); ES is a feature only, never traded.

Returns are log returns between bar closes of the same session and the same contract (never across
a roll of either contract, never across a session break). The trailing statistics use the RTH
bars (08:20-15:00 New York) of the sessions *before* the bar's session, so they are known at the
bar. The ES statistics use the 20 prior ES sessions; statistics that need ZN returns use the prior
sessions of this contract segment (up to 20, at least ``MIN_SESSIONS``), because the engine hands a
rule one roll segment and the previous contract's bars are not available to it.

- I01 (15-minute bars): z = (ES's last 15-minute return) / (sd of ES 15-minute RTH returns over the
  20 prior sessions). If |z| > 2 and the trailing correlation of ZN and ES 15-minute returns has
  |corr| > 0.3, trade ZN with sign(ES return) x sign(corr) for one bar (15 minutes).
- I02 (30-minute bars, so the 60-minute returns end at each decision time and the 30-minute hold
  is one bar): with 60-minute returns r_ES, r_ZN ending at the bar close and the trailing OLS
  beta of r_ZN on r_ES, sd of r_ES and sd of the residual u = r_ZN - beta r_ES (all from
  overlapping 60-minute returns at 30-minute RTH closes): require beta < 0 (the risk-on/off
  relation) and the two quantities "beyond 1 sd": the ES move (|r_ES| > sd_ES) and ZN's
  shortfall against the beta-implied move ((beta r_ES - r_ZN) x sign(beta r_ES) > sd_u). Trade
  ZN toward the implied move, sign(beta r_ES), for one bar (30 minutes). The literal alternative
  (also requiring |r_ZN| > sd_ZN in the implied direction) needs an ES move of several sd and
  did not fire once in 128 ZN sessions of 2015 (trade counts only were looked at).
"""

from collections.abc import Callable

import numpy as np
import pandas as pd

from ustalpha.ta.families_b._core import Ctx, check_bars, hold_for, rth_mask, to_series

SESSIONS = 20
MIN_SESSIONS = 10
I01_BAR = 15
I02_BAR = 30
Z_MIN = 2.0
CORR_MIN = 0.3


def log_returns(bars: pd.DataFrame, minutes: int, bar_minutes: int) -> pd.Series:
    """Log return over the last ``minutes`` ending at each bar close (same session and contract).

    The start price is the close of the bar that closed exactly ``minutes`` earlier; NaN if that
    bar is missing or belongs to another session or contract.
    """
    del bar_minutes
    close = bars["close"].astype(float)
    idx = pd.DatetimeIndex(bars.index)
    back = idx - pd.Timedelta(minutes=minutes)
    pos = idx.get_indexer(back)
    ok = pos >= 0
    safe = np.where(ok, pos, 0)
    same = (
        ok
        & (bars["session_date"].to_numpy()[safe] == bars["session_date"].to_numpy())
        & (bars["instrument_id"].to_numpy()[safe] == bars["instrument_id"].to_numpy())
    )
    c = close.to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(same, np.log(c / c[safe]), np.nan)
    return pd.Series(r, index=idx)


def _prior_sums(frame: pd.DataFrame, min_sessions: int) -> pd.DataFrame:
    """Sums of the columns over the ``SESSIONS`` sessions before each session (by session date)."""
    per = frame.groupby("session_date", sort=True).sum()
    count = frame.groupby("session_date", sort=True).size()
    sess_n = pd.Series(1.0, index=per.index)
    roll = per.rolling(SESSIONS, min_periods=1).sum().shift(1)
    nn = count.rolling(SESSIONS, min_periods=1).sum().shift(1)
    k = sess_n.rolling(SESSIONS, min_periods=1).sum().shift(1)
    return roll.assign(n=nn).where(k >= min_sessions)


def es_sd(es: pd.DataFrame, minutes: int, bar_minutes: int) -> pd.Series:
    """Sd of ES ``minutes`` returns at RTH bar closes over the 20 prior sessions (by session)."""
    r = log_returns(es, minutes, bar_minutes)
    rth = rth_mask(es, bar_minutes) & r.notna().to_numpy()
    f = pd.DataFrame(
        {"session_date": es["session_date"].to_numpy()[rth], "x": r[rth], "xx": r[rth] ** 2}
    )
    s = _prior_sums(f, SESSIONS)
    var = (s["xx"] - s["x"] ** 2 / s["n"]) / (s["n"] - 1)
    return var.clip(lower=0.0).pow(0.5)


def pair_stats(zn: pd.DataFrame, rz: pd.Series, re: pd.Series, bar_minutes: int) -> pd.DataFrame:
    """Trailing (prior sessions) sd, correlation and beta of paired ZN/ES returns, by session."""
    rth = rth_mask(zn, bar_minutes) & rz.notna().to_numpy() & re.notna().to_numpy()
    x, y = re[rth], rz[rth]
    f = pd.DataFrame(
        {
            "session_date": zn["session_date"].to_numpy()[rth],
            "x": x,
            "y": y,
            "xx": x * x,
            "yy": y * y,
            "xy": x * y,
        }
    )
    s = _prior_sums(f, MIN_SESSIONS)
    n = s["n"]
    vx = (s["xx"] - s["x"] ** 2 / n) / (n - 1)
    vy = (s["yy"] - s["y"] ** 2 / n) / (n - 1)
    cxy = (s["xy"] - s["x"] * s["y"] / n) / (n - 1)
    with np.errstate(divide="ignore", invalid="ignore"):
        corr = cxy / np.sqrt(vx * vy)
        beta = cxy / vx
        vu = (vy - cxy**2 / vx).clip(lower=0.0)
    return pd.DataFrame(
        {
            "sd_x": np.sqrt(vx.clip(lower=0.0)),
            "sd_y": np.sqrt(vy.clip(lower=0.0)),
            "corr": corr,
            "beta": beta,
            "sd_u": np.sqrt(vu),
        }
    )


def _es_on(zn: pd.DataFrame, es: pd.DataFrame, minutes: int, bar_minutes: int) -> pd.Series:
    """ES return ending at each ZN bar close (exact close-time match; NaN if ES has no bar)."""
    return log_returns(es, minutes, bar_minutes).reindex(pd.DatetimeIndex(zn.index))


def _by_session(zn: pd.DataFrame, table: pd.DataFrame | pd.Series) -> pd.DataFrame:
    sd = pd.Index(zn["session_date"].to_numpy())
    return pd.DataFrame(table).reindex(sd).set_axis(zn.index)


def i01(bars: pd.DataFrame, ctx: Ctx) -> pd.Series:
    """I01: ES 15-minute shock (|z| > 2) traded in ZN via the trailing ZN-ES correlation."""
    check_bars(bars)
    if ctx.bar_minutes != I01_BAR:
        raise ValueError("I01 runs on 15-minute bars")
    es = ctx.aux["ES"][I01_BAR]
    re = _es_on(bars, es, I01_BAR, I01_BAR)
    rz = log_returns(bars, I01_BAR, I01_BAR)
    sd = _by_session(bars, es_sd(es, I01_BAR, I01_BAR).rename("sd"))["sd"]
    corr = _by_session(bars, pair_stats(bars, rz, re, I01_BAR))["corr"]
    with np.errstate(invalid="ignore", divide="ignore"):
        z = re / sd
        fire = (z.abs() > Z_MIN) & (corr.abs() > CORR_MIN)
    sig = np.where(fire, np.sign(re) * np.sign(corr), 0.0).astype(np.int8)
    return to_series(hold_for(sig, 1), bars.index)


def i02(bars: pd.DataFrame, ctx: Ctx) -> pd.Series:
    """I02: ZN lags the beta-implied move after a 1-sd ES move: follow toward the implied move."""
    check_bars(bars)
    if ctx.bar_minutes != I02_BAR:
        raise ValueError("I02 runs on 30-minute bars")
    es = ctx.aux["ES"][I02_BAR]
    re = _es_on(bars, es, 60, I02_BAR)
    rz = log_returns(bars, 60, I02_BAR)
    st = _by_session(bars, pair_stats(bars, rz, re, I02_BAR))
    implied = st["beta"] * re
    side = np.sign(implied)
    with np.errstate(invalid="ignore"):
        fire = (st["beta"] < 0) & (re.abs() > st["sd_x"]) & ((implied - rz) * side > st["sd_u"])
    sig = np.where(fire, side, 0.0).astype(np.int8)
    return to_series(hold_for(sig, 1), bars.index)


RULES: dict[str, tuple[Callable[[pd.DataFrame, Ctx], pd.Series], int]] = {
    "I01": (i01, I01_BAR),
    "I02": (i02, I02_BAR),
}
