"""Synthetic known-answer and causality tests of the L0 batch-5 screen (LETF-1, PIN-1).

Run: `uv run --locked pytest research/signals/L0/claude/test_screen_b5.py`.

Synthetic bars are stamped at their New York start minute (converted to UTC) so every close,
trigger and fill is known by hand.
"""

import importlib.util
import math
import sys
from collections.abc import Mapping
from datetime import date
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

NY = ZoneInfo("America/New_York")


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b5.py")
    spec = importlib.util.spec_from_file_location("l0b5_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()
UB = 22.0
ZN = 6.3


def _bars(
    prices: Mapping[date, Mapping[str, float]],
    inst: Mapping[date, int] | None = None,
    hl: Mapping[tuple[date, str], tuple[float, float]] | None = None,
) -> pd.DataFrame:
    """Prepared bars from {session: {"HH:MM" bar start: close}}; high = low = close by default."""
    rows = []
    for d, by_time in prices.items():
        for t, px in by_time.items():
            hi, lo = (hl or {}).get((d, t), (px, px))
            rows.append({"ts": pd.Timestamp(f"{d.isoformat()} {t}", tz=NY).tz_convert("UTC"),
                         "session_date": d, "instrument_id": np.uint32((inst or {}).get(d, 1)),
                         "high": hi, "low": lo, "close": px})  # fmt: skip
    out: pd.DataFrame = S.prepare(pd.DataFrame(rows))
    return out


def _days(start: str, n: int) -> list[date]:
    return [t.date() for t in pd.bdate_range(start, periods=n)]


def _hm(m: int) -> str:
    return f"{m // 60:02d}:{m % 60:02d}"


# ---------------------------------------------------------------------------------------------
# Closes, fallbacks and calendars
# ---------------------------------------------------------------------------------------------


def test_close_at_uses_the_bar_else_last_bar_within_five_minutes_else_missing() -> None:
    """A missing bar falls back to the last bar of the five minutes before; else no close."""
    d1, d2, d3 = _days("2015-03-02", 3)
    bars = _bars({d1: {"15:58": 1.0, "15:59": 2.0, "16:00": 9.0},
                  d2: {"15:55": 3.0, "15:57": 4.0},
                  d3: {"15:54": 5.0}})  # fmt: skip
    c = S.close_at(bars, S.hm("15:59"))
    assert c.loc[d1, "price"] == 2.0  # the 15:59 bar itself, never the later 16:00 bar
    assert c.loc[d2, "price"] == 4.0  # missing 15:59: last bar within 15:55..15:59
    assert c.loc[d2, "bar_minute"] == S.hm("15:57")
    assert d3 not in c.index  # 15:54 is outside the five-minute window: dropped


def test_new_york_clock_follows_daylight_saving() -> None:
    """Bars are placed by New York wall-clock time in winter and summer alike."""
    winter, summer = date(2015, 1, 6), date(2015, 7, 7)
    bars = _bars({winter: {"15:29": 1.0}, summer: {"15:29": 2.0}})
    assert set(bars["minute"]) == {S.hm("15:29")}
    utc_hours = sorted(bars["ts"].dt.hour)
    assert utc_hours == [19, 20]  # 15:29 EDT = 19:29 UTC, 15:29 EST = 20:29 UTC


def test_early_close_and_month_end_sessions() -> None:
    """A session ending before 15:00 New York is an early close; month-end is the last three."""
    d1, d2 = _days("2015-11-25", 2)
    bars = _bars({d1: {"16:59": 1.0}, d2: {"13:14": 1.0}})
    assert S.early_close_sessions(bars) == {d2}
    march = _days("2015-03-02", 22)
    assert S.month_end_sessions(march) == {date(2015, 3, 27), date(2015, 3, 30),
                                           date(2015, 3, 31)}  # fmt: skip


def test_roll_and_fomc_day_sets() -> None:
    """Roll days are per root; FOMC days are filtered by kind."""
    sd = pd.to_datetime(["2015-03-02", "2015-03-03", "2015-03-03"])
    rolls = pd.DataFrame(
        {"root": ["UB", "UB", "ZN"], "session_date": sd, "rolled": [False, True, True]}
    )
    assert S.roll_days(rolls, "UB") == {date(2015, 3, 3)}
    fomc = pd.DataFrame({"date": ["2015-03-18", "2015-04-08"], "kind": ["statement", "minutes"]})
    assert S.fomc_days(fomc, ("statement",)) == {date(2015, 3, 18)}


# ---------------------------------------------------------------------------------------------
# LETF-1
# ---------------------------------------------------------------------------------------------


def _letf_market(n: int = 70, seed: int = 0) -> tuple[list[date], dict[date, dict[str, float]]]:
    rng = np.random.default_rng(seed)
    days = _days("2015-01-05", n)
    px = 150.0
    out: dict[date, dict[str, float]] = {}
    for d in days:
        bars = {}
        for m in range(S.hm("15:20"), S.hm("16:05")):
            px *= 1.0 + 1e-4 * rng.standard_normal()
            bars[_hm(m)] = round(px * 32) / 32
        out[d] = bars
    return days, out


def test_letf_z_known_answer_side_and_one_minute_fill_delay() -> None:
    """Z matches a hand computation; long after a rally; entry at 15:30, not 15:29."""
    days, mkt = _letf_market()
    t = days[-1]
    mkt[t]["15:29"] = mkt[days[-2]]["15:59"] * 1.01  # a big rally by 15:29
    mkt[t]["15:30"] = 200.0
    mkt[t]["15:59"] = 202.0
    tab = S.letf_table(_bars(mkt), UB).set_index("session_date")
    c59 = pd.Series({d: mkt[d]["15:59"] for d in days})
    steps = (c59 / c59.shift(1) - 1.0).iloc[-61:-1]  # returns ending at t-60..t-1
    z = 0.01 / steps.std()
    assert tab.loc[t, "z"] == pytest.approx(z, rel=1e-9)
    assert tab.loc[t, "side"] == 1.0  # long after a rally
    assert tab.loc[t, "gross_bp"] == pytest.approx(1e4 * (202.0 / 200.0 - 1.0) / UB)


def test_letf_short_after_a_selloff_and_z_needs_forty_returns() -> None:
    """Short after a selloff; z needs 40 returns in its 60-session window."""
    days, mkt = _letf_market()
    t = days[-1]
    mkt[t]["15:29"] = mkt[days[-2]]["15:59"] * 0.99
    tab = S.letf_table(_bars(mkt), UB).set_index("session_date")
    assert tab.loc[t, "side"] == -1.0
    assert tab.loc[t, "z"] < -2.0
    assert tab.loc[days[40], "reason"] == "short_history"  # 39 previous returns
    assert tab.loc[days[41], "reason"] == "ok"
    assert tab.loc[days[0], "reason"] == "no_prev_close"


def test_letf_z_is_causal() -> None:
    """Changing bars from 15:30 of session t onward (and every later session) leaves z(<= t)."""
    days, mkt = _letf_market()
    base = S.letf_table(_bars(mkt), UB).set_index("session_date")
    rng = np.random.default_rng(1)
    for k in (45, 55, 65):
        t = days[k]
        bad = {d: dict(v) for d, v in mkt.items()}
        for d in days[k:]:
            for hm_, px in bad[d].items():
                if d > t or S.hm(hm_) >= S.hm("15:30"):
                    bad[d][hm_] = px * (1.0 + 0.01 * rng.standard_normal())
        alt = S.letf_table(_bars(bad), UB).set_index("session_date")
        pd.testing.assert_series_equal(alt["z"].loc[:t], base["z"].loc[:t])
        pd.testing.assert_series_equal(alt["side"].loc[:t], base["side"].loc[:t])
        before = days[k - 1]
        pd.testing.assert_series_equal(alt["gross_bp"].loc[:before], base["gross_bp"].loc[:before])


def test_letf_z_ignores_a_contract_change() -> None:
    """The day's move is never measured across a contract change."""
    days, mkt = _letf_market()
    inst = {d: (2 if i >= 60 else 1) for i, d in enumerate(days)}
    tab = S.letf_table(_bars(mkt, inst), UB).set_index("session_date")
    assert tab.loc[days[60], "reason"] == "contract_change"
    assert tab.loc[days[61], "reason"] == "ok"  # 59 same-contract returns remain in the window


def _letf_tab(z: list[float], side: list[float]) -> pd.DataFrame:
    days = _days("2015-03-02", len(z))
    return pd.DataFrame({"session_date": days, "ret_since": np.array(side) * 0.01, "sd60": 0.005,
                         "z": z, "side": side, "gross_bp": np.arange(len(z), dtype=float),
                         "reason": "ok"})  # fmt: skip


def test_letf_arm_shock_calm_and_exclusions() -> None:
    """Shock days |z| >= 2, calm days |z| < 0.5, exclusions applied first."""
    tab = _letf_tab([2.5, -2.0, 1.99, 0.3, 0.0, -3.0], [1, -1, 1, 1, 0, -1])
    d = list(tab["session_date"])
    ev, days, c = S.letf_arm(tab, {"fomc_statement": {d[5]}}, calm=False)
    assert list(ev["session_date"]) == [d[0], d[1]]  # |z| >= 2; d[5] excluded
    assert c["excluded_fomc_statement"] == 1
    assert c["eligible_sessions"] == 5
    assert list(days["event"]) == [True, True, False, False, False]
    ev, _, c = S.letf_arm(tab, {}, calm=True)
    assert list(ev["session_date"]) == [d[3]]  # |z| < 0.5 with a direction
    assert c["dropped_no_direction"] == 1


# ---------------------------------------------------------------------------------------------
# PIN-1
# ---------------------------------------------------------------------------------------------


def test_strike_distance_on_both_grids() -> None:
    """Distance to the nearest half- and quarter-point strike, in ticks."""
    ticks = np.array([120 * 64 + 3, 120 * 64 + 29, 120 * 64, 120 * 64 + 20])
    assert list(S.strike_distance(ticks, 32)) == [-3.0, 3.0, 0.0, 12.0]
    assert list(S.strike_distance(ticks, 16)) == [-3.0, 3.0, 0.0, -4.0]


def _pin_market(
    days: list[date], level: float = 120.0
) -> tuple[dict[date, dict[str, float]], dict[tuple[date, str], tuple[float, float]]]:
    """Flat days, 08:20-15:00 bars; a 08:30 bar with a one-point range on every day."""
    mkt = {d: {_hm(m): level for m in range(S.hm("08:20"), S.hm("15:00"))} for d in days}
    hl = {(d, "08:30"): (level + 0.5, level - 0.5) for d in days}
    return mkt, hl


def test_pin_trigger_side_fill_delay_and_exclusions() -> None:
    """Trigger within 4 ticks, side toward the strike, 14:30-to-14:59 fill, exclusions."""
    days = _days("2014-12-01", 40)  # Fridays at 4, 9, ..., 39; 20 sessions back from Jan 2
    fri = [d for d in days if d.weekday() == 4]
    mkt, hl = _pin_market(days)
    near, on, far, early = fri[4], fri[5], fri[6], fri[7]
    mkt[near] = dict.fromkeys(mkt[near], 120.5 - 3 / 64)  # 3 ticks below the 120.5 strike
    mkt[far] = dict.fromkeys(mkt[far], 120.5 - 5 / 64)  # 5 ticks: too far
    mkt[near]["14:30"] = 120.5 - 2 / 64  # entry
    mkt[near]["14:59"] = 120.5 - 1 / 64  # exit
    mkt[early] = {k: v for k, v in mkt[early].items() if S.hm(k) < S.hm("13:00")}
    tab = S.pin_table(_bars(mkt, hl=hl), set(), set())
    dist = dict(zip(tab["session_date"], tab["dist_half"], strict=True))
    assert (dist[near], dist[on], dist[far]) == (3.0, 0.0, 5.0)
    ev, _, c = S.pin_arm(tab, {"early_close": {early}}, (4,), "half", ZN)
    assert list(ev["session_date"]) == [near]
    assert ev["side"].iloc[0] == 1.0  # below the strike: long
    want = 1e4 * ((120.5 - 1 / 64) / (120.5 - 2 / 64) - 1.0) / ZN  # 14:30 close to 14:59 close
    assert ev["gross_bp"].iloc[0] == pytest.approx(want)
    assert c["on_strike"] == 1
    assert c["excluded_early_close"] == 1
    assert c["dropped_no_gate_input_or_trigger_close"] == 4  # under 20 sessions back
    ev_tt, _, _ = S.pin_arm(tab, {}, (1, 3), "half", ZN)
    assert all(d.weekday() in {1, 3} for d in ev_tt["session_date"])


def test_pin_only_from_2012_01_06() -> None:
    """No PIN-1 event before 2012-01-06."""
    days = _days("2011-11-01", 60)
    mkt, hl = _pin_market(days, 120.0 + 3 / 64)
    tab = S.pin_table(_bars(mkt, hl=hl), set(), set())
    ev, _, _ = S.pin_arm(tab, {}, (4,), "half", ZN)
    assert min(ev["session_date"]) == date(2012, 1, 6)


def test_pin_quiet_range_gate_and_news_shock_floor() -> None:
    """Range gate is 'at most the median'; Amendment 1 shock threshold has a 4-tick floor."""
    days = _days("2014-12-01", 26)
    mkt, hl = _pin_market(days)
    wide, jump5, jump3 = days[-1], days[-2], days[-3]
    hl[(wide, "09:00")] = (121.0, 119.0)  # range 2 > median 1: not quiet
    mkt[jump5]["14:10"] = 120.0 + 5 / 64  # 5 ticks in one minute: shock (median 0 floored at 1)
    mkt[jump3]["14:10"] = 120.0 + 3 / 64  # 3 ticks: no shock under the floor, shock if literal
    tab = S.pin_table(_bars(mkt, hl=hl), set(), set()).set_index("session_date")
    assert tab.loc[wide, "range_pts"] > tab.loc[wide, "range_med20"]
    assert tab.loc[days[-4], "range_pts"] == tab.loc[days[-4], "range_med20"]  # at most: quiet
    assert tab.loc[jump5, "quiet_med_ticks"] == 0.0
    assert bool(tab.loc[jump5, "shock"])
    assert not bool(tab.loc[jump3, "shock"])
    assert bool(tab.loc[jump3, "shock_literal"])


def test_pin_quiet_minutes_skip_release_windows() -> None:
    """Quiet minutes exclude release, FOMC-afternoon and auction windows."""
    days = _days("2014-12-01", 2)
    mkt, hl = _pin_market(days)
    bars = _bars(mkt, hl=hl)
    q = S.quiet_minute_mask(bars, {days[0]}, {days[1]})
    m = bars["minute"].to_numpy()
    sd = bars["session_date"].to_numpy()
    assert not q[m == S.hm("08:45")].any()
    assert not q[m == S.hm("10:00")].any()
    assert q[(m == S.hm("09:10"))].all()
    assert not q[(sd == days[0]) & (m == S.hm("13:45"))].any()  # FOMC statement day
    assert q[(sd == days[1]) & (m == S.hm("13:45"))].all()
    assert not q[(sd == days[1]) & (m == S.hm("13:00"))].any()  # auction day
    assert not q[m == S.hm("14:30")].any()


def test_pin_trigger_is_causal() -> None:
    """Changing bars from 14:30 of session t onward leaves the gate and trigger of t unchanged."""
    rng = np.random.default_rng(2)
    days = _days("2014-12-01", 30)
    mkt, hl = _pin_market(days)
    for d in days:
        for k in mkt[d]:
            mkt[d][k] = 120.0 + round(rng.normal(0, 4)) / 64
    base = S.pin_table(_bars(mkt, hl=hl), set(), set()).set_index("session_date")
    t = days[25]
    bad = {d: dict(v) for d, v in mkt.items()}
    for d in days[25:]:
        for k in bad[d]:
            if d > t or S.hm(k) >= S.hm("14:30"):
                bad[d][k] += round(rng.normal(0, 20)) / 64
    alt = S.pin_table(_bars(bad, hl=hl), set(), set()).set_index("session_date")
    cols = ["range_pts", "range_med20", "news_max_ticks", "quiet_med_ticks", "shock",
            "dist_half", "dist_quarter"]  # fmt: skip
    pd.testing.assert_frame_equal(alt.loc[:t, cols], base.loc[:t, cols])


# ---------------------------------------------------------------------------------------------
# Statistics and rules
# ---------------------------------------------------------------------------------------------


def test_arm_stats_best5_mde_daily_and_rules() -> None:
    """Best-five removal, MDE, daily series and the pass rules on known numbers."""
    days = _days("2011-01-03", 40)
    gross = np.array([1.0, -0.5, 0.2, 0.8, -0.1, 2.0, 0.3, 0.1, 1.5, -0.2, 0.4, 0.6])
    ev = pd.DataFrame({"session_date": days[:12], "gross_bp": gross})
    d = pd.DataFrame({"session_date": days, "event": [True] * 12 + [False] * 28})
    st = S.arm_stats(ev, d, 0.1, 4.0)
    net = gross - 0.1
    assert st["mean_net_bp"] == pytest.approx(net.mean())
    assert st["best5_removed_mean_net_bp"] == pytest.approx(np.sort(net)[:-5].mean())
    assert st["events_per_year"] == pytest.approx(3.0)
    assert st["validation_mde_bp"] == pytest.approx(2 * net.std(ddof=1) / math.sqrt(12.0))
    assert st["daily_mean_net_bp"] == pytest.approx(net.sum() / 40)
    assert st["largest_event_share_net"] == pytest.approx(net.max() / net.sum())
    rl = S.rules(st)
    assert rl["subperiods_positive"] == 1  # all events in 2011
    assert not rl["same_sign_2_of_3"]
    assert rl["gross_ge_3x_round_trip"] == (gross.mean() / 0.1 >= 3.0)
    assert not rl["all_pass"]
