"""Known-answer tests for the multi-timeframe (X01-X03) and intermarket (I01-I02) rules."""

import numpy as np
import pandas as pd
import pytest

from tests.ta_b._bars import (
    at,
    build_bars,
    ctx_for,
    minute_frame,
    session_minutes_utc,
    synthetic_minutes,
)
from ustalpha.ta.families_b import intermarket, multitf
from ustalpha.ta.families_b._core import rth_mask

D0, D1 = "2015-03-03", "2015-03-04"


def trend_minutes(step: float, days: tuple[str, ...] = (D0, D1)) -> pd.DataFrame:
    frames = []
    price = 100.0
    for d in days:
        ts = session_minutes_utc(pd.Timestamp(d))
        close = price + step * np.arange(1, len(ts) + 1)
        frames.append(minute_frame(ts, close, session_date=[pd.Timestamp(d).date()] * len(ts)))
        price = float(close[-1])
    return pd.concat(frames, ignore_index=True)


@pytest.mark.parametrize("step", [0.001, -0.001])
def test_x03_all_timeframes_aligned(step: float):
    bars, ctx = ctx_for(trend_minutes(step), 5)
    out = multitf.x03(bars, ctx)
    assert out.iloc[-1] == np.sign(step)
    assert (out.iloc[:100] == 0).all()  # 60-minute SMA(20) still warming up


def test_x02_breakout_with_the_hourly_trend():
    bars, ctx = ctx_for(trend_minutes(0.001), 15)
    out = multitf.x02(bars, ctx)
    assert out.iloc[-1] == 1
    bars, ctx = ctx_for(trend_minutes(-0.001), 15)
    assert multitf.x02(bars, ctx).iloc[-1] == -1


def test_x01_pullback_in_uptrend_then_exit_above_sma5():
    m = trend_minutes(0.001)
    t_drop = at(build_bars(m, 5), D1, "10:00")
    starts = m["ts"] + pd.Timedelta(minutes=1)
    close = m["close"].to_numpy().copy()
    # 10 minutes of sharp fall (two 5-minute bars), then back above the 5-bar mean
    fall = (starts > t_drop) & (starts <= t_drop + pd.Timedelta(minutes=10))
    close[fall.to_numpy()] -= np.linspace(0.05, 0.5, fall.sum())
    m = m.assign(close=close, open=np.r_[close[0], close[:-1]])
    m = m.assign(high=np.maximum(m["open"], m["close"]), low=np.minimum(m["open"], m["close"]))
    bars, ctx = ctx_for(m, 5)
    out = multitf.x01(bars, ctx)
    assert out.loc[t_drop + pd.Timedelta(minutes=10)] == 1
    assert out.loc[t_drop + pd.Timedelta(minutes=15)] == 0


def test_log_returns_never_cross_sessions_or_contracts():
    m = synthetic_minutes(2, 1)
    b = build_bars(m, 15)
    r = intermarket.log_returns(b, 15, 15)
    first = b.groupby("session_date").head(1).index
    assert r.loc[first].isna().all()
    b2 = b.assign(instrument_id=np.where(np.arange(len(b)) < 40, 1, 2))
    assert np.isnan(intermarket.log_returns(b2, 15, 15).iloc[40])
    i = 50
    assert r.iloc[i] == pytest.approx(np.log(b["close"].iloc[i] / b["close"].iloc[i - 1]))


def correlated_pair(
    n_sessions: int, seed: int, rho_sign: float
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """ZN minutes and ES minutes whose returns move with sign ``rho_sign`` to ZN's."""
    zn = synthetic_minutes(n_sessions, seed, vol_ticks=2.0)
    rng = np.random.default_rng(seed + 1)
    rz = np.diff(np.log(zn["close"].to_numpy()), prepend=np.log(zn["close"].iloc[0]))
    re = rho_sign * 8.0 * rz + 0.0002 * rng.standard_normal(len(rz))
    es_close = 2000.0 * np.exp(np.cumsum(re))
    es = zn.assign(
        close=es_close,
        open=np.r_[es_close[0], es_close[:-1]],
        instrument_id=7,
    )
    es = es.assign(
        high=np.maximum(es["open"], es["close"]), low=np.minimum(es["open"], es["close"])
    )
    return zn, es


def test_pair_stats_match_numpy():
    zn, es = correlated_pair(12, 4, -1.0)
    zb = build_bars(zn, 15)
    eb = build_bars(es, 15)
    rz = intermarket.log_returns(zb, 15, 15)
    re = eb.pipe(intermarket.log_returns, 15, 15).reindex(zb.index)
    st = intermarket.pair_stats(zb, rz, re, 15)
    last = max(set(zb["session_date"]))
    keep = rth_mask(zb, 15) & (zb["session_date"] != last).to_numpy() & rz.notna().to_numpy()
    keep &= re.notna().to_numpy()
    x, y = re[keep].to_numpy(), rz[keep].to_numpy()
    assert st.loc[last, "corr"] == pytest.approx(np.corrcoef(x, y)[0, 1])
    assert st.loc[last, "beta"] == pytest.approx(np.cov(x, y)[0, 1] / np.var(x, ddof=1))
    assert st.loc[last, "corr"] < -0.9


def test_i01_es_shock_trades_zn_against_it_when_correlation_negative():
    zn, es = correlated_pair(22, 8, -1.0)  # ES sd needs 20 prior sessions
    shock_at = pd.Timestamp("2015-03-31 10:30").tz_localize("America/New_York").tz_convert("UTC")
    starts = es["ts"] + pd.Timedelta(minutes=1)
    window = ((starts > shock_at - pd.Timedelta(minutes=15)) & (starts <= shock_at)).to_numpy()
    es_close = es["close"].to_numpy().copy()
    es_close[np.flatnonzero(window)[-1] :] *= 1.03  # +3% within the 15 minutes to 10:30
    es = es.assign(close=es_close, open=np.r_[es_close[0], es_close[:-1]])
    es = es.assign(
        high=np.maximum(es["open"], es["close"]), low=np.minimum(es["open"], es["close"])
    )
    bars, ctx = ctx_for(zn, 15, aux_minutes=es)
    out = intermarket.i01(bars, ctx)
    assert out.loc[shock_at] == -1
    assert out.loc[shock_at + pd.Timedelta(minutes=15)] == 0
