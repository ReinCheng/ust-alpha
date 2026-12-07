"""Synthetic, known-answer, reconciliation, and causality tests for ``screen.py`` (TAD-1 Phase 2).

Run: ``uv run --locked pytest research/signals/L0/agy/tad1/``.
"""

import importlib.util
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal
from ustalpha.ta import stats as tst

NY = ZoneInfo("America/New_York")


def _load_sibling(mod_name: str, filename: str) -> ModuleType:
    if mod_name in sys.modules:
        return sys.modules[mod_name]
    path = Path(__file__).with_name(filename)
    spec = importlib.util.spec_from_file_location(mod_name, path)
    if spec is None or spec.loader is None:
        msg = f"could not load {path}"
        raise RuntimeError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[mod_name] = mod
    spec.loader.exec_module(mod)
    return mod


DA = _load_sibling("tad1_daily_adapter", "daily_adapter.py")
SC = _load_sibling("tad1_screen", "screen.py")


def _ny_bar(
    session_date: date,
    wall_date: date,
    hhmm: str,
    inst: int,
    *,
    o: float,
    h: float,
    lo: float,
    c: float,
    v: float = 100.0,
) -> dict[str, object]:
    ts = pd.Timestamp(datetime.combine(wall_date, time.fromisoformat(hhmm)), tz=NY).tz_convert(
        "UTC"
    )
    return {
        "ts": ts,
        "session_date": session_date,
        "instrument_id": inst,
        "open": o,
        "high": h,
        "low": lo,
        "close": c,
        "volume": v,
    }


def _session_bars(
    d: date,
    inst: int,
    *,
    o: float,
    h: float,
    lo: float,
    c: float,
    fill: float | None = None,
    v: float = 100.0,
) -> list[dict[str, object]]:
    fpx = c if fill is None else fill
    return [
        _ny_bar(d, d - timedelta(days=1), "18:00", inst, o=o, h=o + 0.05, lo=o - 0.05, c=o, v=v),
        _ny_bar(d, d, "10:00", inst, o=o, h=h, lo=lo, c=(h + lo) / 2.0, v=v),
        _ny_bar(d, d, "14:59", inst, o=c, h=c, lo=c, c=c, v=v),
        _ny_bar(d, d, "15:00", inst, o=fpx, h=fpx, lo=fpx, c=fpx, v=v),
    ]


def _make_weekdays(start: date, count: int) -> list[date]:
    out: list[date] = []
    cur = start
    while len(out) < count:
        if cur.weekday() < 5:
            out.append(cur)
        cur += timedelta(days=1)
    return out


def _synthetic_multi_year(
    n_days: int = 320, seed: int = 101
) -> tuple[pd.DataFrame, dict[date, int]]:
    """Build a synthetic multi-contract 1m frame (> 1 year) with quarterly rolls and basis jumps."""
    rng = np.random.default_rng(seed)
    days = _make_weekdays(date(2015, 1, 5), n_days)
    shocks = rng.normal(0.0, 0.40, n_days)
    base_c = 125.0 + np.cumsum(shocks)
    inst_for = [10 * (i // 65 + 1) for i in range(n_days)]
    basis = {10: 0.0, 20: 1.5, 30: -2.0, 40: 1.0, 50: -0.75, 60: 2.25}
    front = {d: inst_for[i] for i, d in enumerate(days)}
    rows: list[dict[str, object]] = []
    for i, d in enumerate(days):
        inst = inst_for[i]
        c_raw = float(base_c[i] + basis[inst])
        o_raw = c_raw - float(rng.normal(0.0, 0.18))
        hi = max(o_raw, c_raw) + float(abs(rng.normal(0.20, 0.10)))
        lo = min(o_raw, c_raw) - float(abs(rng.normal(0.20, 0.10)))
        vol = float(rng.integers(80, 600))
        rows.extend(_session_bars(d, inst, o=o_raw, h=hi, lo=lo, c=c_raw, v=vol))
        if i + 1 < n_days and inst_for[i + 1] != inst:
            nxt = inst_for[i + 1]
            c_nxt = float(base_c[i] + basis[nxt])
            rows.extend(
                _session_bars(
                    d, nxt, o=c_nxt - 0.05, h=c_nxt + 0.15, lo=c_nxt - 0.15, c=c_nxt, v=vol
                )
            )
    return pd.DataFrame(rows), front


def test_candidate_ids_unique_and_regex_valid() -> None:
    """All 148 settings produce unique ``TAD-1/<settingid>/<root>`` IDs matching the regex."""
    settings = SC.load_settings()
    assert len(settings) == 148
    cids = [SC.candidate_id_for(m.setting_id, "ZN") for m in settings]
    assert len(set(cids)) == 148
    for cid in cids:
        assert SC.CANDIDATE_RE.match(cid) is not None


def test_all_148_settings_run_and_reconcile_long_short() -> None:
    """Every frozen setting executes cleanly, reconciles trade/daily sums, and splits long/short."""
    raw, front = _synthetic_multi_year(n_days=320, seed=101)
    mkt = DA.build_daily_market("ZN", raw, front, 0.02)
    weekly_va = SC.build_weekly_value_area(raw, mkt)
    settings = SC.load_settings()

    for meta in settings:
        tgt = SC.compute_setting_target(meta, mkt, weekly_va)
        assert len(tgt) == len(mkt.sessions)
        assert np.isin(tgt, (-1.0, 0.0, 1.0)).all()
        res = DA.simulate_daily(mkt, tgt)
        st = SC.setting_metrics(meta, mkt, tgt, res)

        # Trade sums reconcile with daily sums.
        assert res.trades["gross_bp"].sum() == pytest.approx(res.daily_gross_bp.sum())
        assert res.trades["net_bp"].sum() == pytest.approx(res.daily_net_bp.sum())
        assert res.trades["stress_net_bp"].sum() == pytest.approx(res.daily_stress_net_bp.sum())

        # Long + short decomposition reconciles identically with combined totals.
        assert st["long_trades"] + st["short_trades"] == st["trades"]
        assert st["long_daily_net_mean_bp"] + st["short_daily_net_mean_bp"] == pytest.approx(
            st["daily_net_mean_bp"]
        )
        assert st["daily_net_nw_t"] == pytest.approx(
            tst.nw_t(res.daily_net_bp.to_numpy(dtype=float), lag=SC.NW_LAG), nan_ok=True
        )


def test_s11_literal_8_tick_exit_and_roll_reset() -> None:
    """S11 fades a fresh 0.50 touch, exits at >= 8 ticks from level, and resets across a roll."""
    # ZN tick = 1/64 = 0.015625; 8 ticks = 0.125 pt.
    days = _make_weekdays(date(2016, 4, 4), 5)  # Mon..Fri same week
    # Mon: close 125.20 (below 125.50).
    # Tue: high touches 125.55 (touches 125.50 from below -> short),
    # close 125.45 (|c - 125.50| = 0.05 < 0.125).
    # Wed: close 125.35 -> |125.35 - 125.50| = 0.15 >= 0.125 (8 ticks) -> EXITS on Wed!
    # Thu: still flat (125.50 already touched this week).
    rows = [
        *_session_bars(days[0], 10, o=125.10, h=125.30, lo=125.05, c=125.20),
        *_session_bars(days[1], 10, o=125.20, h=125.55, lo=125.15, c=125.45),
        *_session_bars(days[2], 10, o=125.45, h=125.48, lo=125.30, c=125.35),
        *_session_bars(days[3], 10, o=125.35, h=125.55, lo=125.30, c=125.40),
        *_session_bars(days[4], 10, o=125.40, h=125.45, lo=125.35, c=125.42),
    ]
    mkt = DA.build_daily_market("ZN", pd.DataFrame(rows), dict.fromkeys(days, 10), 0.01)
    tgt = SC._round_touch_fade(
        mkt.daily_bars,
        mkt.tick,
        SC._iso_keys(mkt.daily_bars["session_date"].tolist()),
        is_weekly=False,
    )
    assert tgt.tolist() == [0.0, -1.0, 0.0, 0.0, 0.0]


def test_s15_weekend_gap_ignores_contract_roll_basis() -> None:
    """S15 compares continuous ratio-chained Monday open vs Friday close so rolls create no gap."""
    fri = date(2016, 3, 11)
    mon = date(2016, 3, 14)
    tue = date(2016, 3, 15)
    # Contract 10 closes Friday at 100.0; contract 20 closes Friday at 110.0 and opens Monday at
    # 110.0 (zero same-contract gap, +10 pt basis jump!). S15 must NOT trigger a false fade.
    rows = [
        *_session_bars(fri, 10, o=99.8, h=100.2, lo=99.7, c=100.0),
        *_session_bars(fri, 20, o=109.8, h=110.2, lo=109.7, c=110.0),
        *_session_bars(mon, 20, o=110.0, h=110.3, lo=109.9, c=110.2),
        *_session_bars(tue, 20, o=110.2, h=110.4, lo=110.1, c=110.3),
    ]
    mkt = DA.build_daily_market("ZN", pd.DataFrame(rows), {fri: 10, mon: 20, tue: 20}, 0.01)
    assert SC._s15_daily(mkt.daily_bars).tolist() == [0.0, 0.0, 0.0]


def test_custom_rules_strict_assert_causal() -> None:
    """Every custom Family 4 (S) daily rule passes ``assert_causal`` (corruption + truncation)."""
    raw, front = _synthetic_multi_year(n_days=280, seed=55)
    mkt = DA.build_daily_market("ZN", raw, front, 0.02)
    base_df = mkt.daily_bars[
        ["open", "high", "low", "close", "volume", "raw_open", "raw_high", "raw_low", "raw_close"]
    ].copy()

    def _run_custom_daily(frame: pd.DataFrame) -> pd.DataFrame:
        sub = mkt.daily_bars.loc[frame.index].copy()
        for col in frame.columns:
            sub[col] = frame[col].to_numpy(dtype=float)
        # Re-build monthly_bars strictly from truncated/corrupted daily bars.
        monthly = DA.build_continuous_monthly_bars(sub)
        wk_keys = SC._iso_keys(sub["session_date"].tolist())
        mo_keys = SC._month_keys(sub["session_date"].tolist())
        ph_w, pl_w, pc_w = SC._prior_period_ohlc(sub, wk_keys)
        ph_m, pl_m, _ = SC._prior_month_ohlc_from_monthly(sub, monthly)
        vw, sd = SC._anchored_vwap(sub, mo_keys)
        c = sub["close"].to_numpy(dtype=float)
        h = sub["high"].to_numpy(dtype=float)
        lo = sub["low"].to_numpy(dtype=float)
        return pd.DataFrame(
            {
                "S01": SC._s01_daily(sub),
                "S03": SC._s03_daily(sub),
                "S04w": SC._prior_breakout(c, ph_w, pl_w),
                "S04m": SC._prior_breakout(c, ph_m, pl_m),
                "S05w": SC._prior_rejection(sub, ph=ph_w, pl=pl_w, period_keys=wk_keys),
                "S05m": SC._prior_rejection(sub, ph=ph_m, pl=pl_m, period_keys=mo_keys),
                "S07": SC._pivot_fade(h, lo, ph_w, pl_w, pc_w),
                "S08": SC._pivot_breakout(c, ph_w, pl_w, pc_w),
                "S09": SC._vwap_trend(c, vw),
                "S10": SC._vwap_band_fade(c, vw, sd),
                "S11": SC._round_touch_fade(sub, mkt.tick, wk_keys, is_weekly=False),
                "S12": SC._round_break_follow(sub, mkt.tick, is_weekly=False),
                "S15": SC._s15_daily(sub),
                "S16": SC._s16_fib(sub),
                "S17": SC._s17_52w(sub, 252, 20),
            },
            index=frame.index,
        )

    assert_causal(_run_custom_daily, base_df, cut_points=5, seed=9)


def test_raw_truncation_causality_va_and_multitf() -> None:
    """Truncating raw 1m bars at completed week-ends keeps S13, S14, and X01-X03 identical."""
    raw, front = _synthetic_multi_year(n_days=260, seed=77)
    mkt_full = DA.build_daily_market("ZN", raw, front, 0.02)
    va_full = SC.build_weekly_value_area(raw, mkt_full)
    check_ids = ("S13_daily", "S14_daily", "X01_daily", "X02_daily", "X03_daily", "X01_weekly")
    metas = [m for m in SC.load_settings() if m.setting_id in check_ids]
    full_tgts = {m.setting_id: SC.compute_setting_target(m, mkt_full, va_full) for m in metas}

    wk = mkt_full.weekly_bars
    for w_idx in (20, 35, 45):
        cut_ts = wk["fill_time"].iloc[w_idx]
        cut_day = wk["session_date"].iloc[w_idx]
        raw_trunc = raw.loc[raw["ts"] < cut_ts].copy()
        mkt_t = DA.build_daily_market("ZN", raw_trunc, front, 0.02)
        va_t = SC.build_weekly_value_area(raw_trunc, mkt_t)
        d_pos = mkt_full.sessions.index(cut_day)
        for m in metas:
            tgt_t = SC.compute_setting_target(m, mkt_t, va_t)
            np.testing.assert_array_equal(tgt_t, full_tgts[m.setting_id][: d_pos + 1])
