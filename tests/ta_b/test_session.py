"""Known-answer tests for the session levels and the S and M rules on scripted price paths."""

import numpy as np
import pandas as pd
import pytest

from tests.ta_b._bars import at, build_bars, ctx_for, scripted
from ustalpha.ta.families_b import intraday, levels, session

TICK = 1 / 64
D0, D1 = "2015-03-03", "2015-03-04"

# Prior session: overnight far away (must not enter RTH levels), RTH high 101, low 100, close
# 100.5, a post-RTH spike at 15:00 (excluded from RTH).
PRIOR = [
    ("e18:00", 105.0),
    ("08:19", 100.5),
    ("09:00", 101.0),
    ("09:05", 100.0),
    ("09:10", 100.5),
    ("15:00", 106.0),
    ("16:00", 100.5),
]


def run(rule: str, days: dict[str, list[tuple[str, float]]], **kw: object) -> pd.Series:
    minutes = scripted(days, **kw)  # type: ignore[arg-type]
    bars, ctx = ctx_for(minutes, 5)
    fn = (session.RULE_FNS | intraday.RULE_FNS)[rule]
    out = fn(bars, ctx)
    assert out.index.equals(bars.index)
    assert set(np.unique(out.to_numpy())) <= {-1, 0, 1}
    return out


def tgt(out: pd.Series, day: str, hhmm: str) -> int:
    return int(out.loc[at(out.to_frame(), day, hhmm)])


def test_value_area_known_profiles():
    # one-tick minutes at ticks 0..4 with volumes 10, 20, 40, 20, 10: POC 2, tie -> both sides
    p = np.arange(5) * TICK + 100.0
    assert levels.value_area(p, p, np.array([10, 20, 40, 20, 10.0]), TICK) == (
        pytest.approx(100.0 + TICK),
        pytest.approx(100.0 + 3 * TICK),
    )
    # volumes 5, 30, 40, 10, 15: from POC 2 the bigger side is below (30 vs 10) -> 70% at [1, 2]
    assert levels.value_area(p, p, np.array([5, 30, 40, 10, 15.0]), TICK) == (
        pytest.approx(100.0 + TICK),
        pytest.approx(100.0 + 2 * TICK),
    )
    # a minute spanning 4 ticks spreads its volume evenly
    lo, hi = levels.value_area(
        np.array([100.0]), np.array([100.0 + 3 * TICK]), np.array([8.0]), TICK
    )
    assert hi - lo == pytest.approx(2 * TICK)


def test_session_table_prior_rth_levels_and_overnight():
    days = {
        D0: PRIOR,
        D1: [("e18:00", 100.5), ("03:00", 100.75), ("05:00", 100.25), ("07:00", 100.5)],
    }
    t = levels.session_table(build_bars(scripted(days), 1), TICK)
    d0, d1 = pd.Timestamp(D0).date(), pd.Timestamp(D1).date()
    assert t.loc[d0, "rth_high"] == 101.0
    assert t.loc[d0, "rth_low"] == 100.0
    assert t.loc[d0, "rth_close"] == 100.5  # 15:00 spike excluded
    assert np.isnan(t.loc[d0, "p_rth_high"])  # no prior session
    assert t.loc[d1, "p_rth_high"] == 101.0
    assert t.loc[d1, "p_rth_low"] == 100.0
    assert t.loc[d1, "p_rth_close"] == 100.5
    assert t.loc[d1, "on_high"] == 100.75
    assert t.loc[d1, "on_low"] == 100.25


def test_value_area_of_a_scripted_session():
    days = {D0: [("e18:00", 100.0), ("10:00", 100.25), ("12:00", 100.125)]}
    t = levels.session_table(build_bars(scripted(days), 1), TICK)
    d0 = pd.Timestamp(D0).date()
    assert t.loc[d0, "val"] == pytest.approx(100.125)
    assert t.loc[d0, "vah"] == pytest.approx(100.25)


def test_session_vwap_and_sd():
    days = {D0: [("e18:00", 100.0), ("08:30", 101.0)]}
    minutes = scripted(days, volume={D0: [("e18:00", 100.0), ("08:30", 300.0)]})
    vw = levels.session_vwap(build_bars(minutes, 1))
    first = vw.iloc[0]
    assert first["vwap"] == 100.0
    assert first["sd"] == 0.0
    # at 08:35 close: 10 minutes at 100 (v=100), 08:30 minute typical (100+101+101)/3 (v=300),
    # 4 minutes at 101 (v=300)
    p = np.r_[np.full(10, 100.0), (100 + 101 + 101) / 3, np.full(4, 101.0)]
    v = np.r_[np.full(10, 100.0), np.full(5, 300.0)]
    m = (p * v).sum() / v.sum()
    sd = np.sqrt((v * (p - m) ** 2).sum() / v.sum())
    row = vw.loc[at(vw, D0, "08:35")]
    assert row["vwap"] == pytest.approx(m)
    assert row["sd"] == pytest.approx(sd)


def test_s01_first_breakout_of_the_opening_range():
    out = run(
        "S01",
        {
            D1: [
                ("e18:00", 100.0),
                ("08:30", 100.25),
                ("08:35", 100.0),
                ("09:00", 100.5),
                ("10:00", 99.9),
                ("11:00", 100.5),
            ]
        },
    )
    assert tgt(out, D1, "08:50") == 0
    assert tgt(out, D1, "09:00") == 0
    assert tgt(out, D1, "09:05") == 1
    assert tgt(out, D1, "10:00") == 1
    assert tgt(out, D1, "10:05") == 0
    assert tgt(out, D1, "11:05") == 0  # first breakout only


def test_s03_initial_balance_extension_exits_back_inside():
    out = run(
        "S03",
        {
            D1: [
                ("e18:00", 100.0),
                ("08:30", 100.25),
                ("08:35", 100.0),
                ("09:30", 100.5),
                ("10:00", 100.25),
                ("11:00", 100.5),
            ]
        },
    )
    assert tgt(out, D1, "09:30") == 0
    assert tgt(out, D1, "09:35") == 1
    assert tgt(out, D1, "10:05") == 0
    assert tgt(out, D1, "11:05") == 0


def test_s04_prior_high_breakout_exits_25pct_inside():
    out = run(
        "S04",
        {
            D0: PRIOR,
            D1: [
                ("e18:00", 100.5),
                ("09:00", 101.1),
                ("10:00", 100.8),
                ("10:30", 100.7),
            ],
        },
    )
    assert tgt(out, D1, "09:05") == 1
    assert tgt(out, D1, "10:05") == 1
    assert tgt(out, D1, "10:35") == 0
    assert (out.loc[out.index < at(out.to_frame(), D1, "08:25")] == 0).all()


def test_s05_rejection_of_prior_high():
    out = run(
        "S05",
        {
            D0: PRIOR,
            D1: [
                ("e18:00", 100.5),
                ("09:00", 101.1),
                ("09:05", 100.9),
                ("10:00", 99.95),
            ],
        },
    )
    assert tgt(out, D1, "09:05") == 0
    assert tgt(out, D1, "09:10") == -1
    assert tgt(out, D1, "10:00") == -1
    assert tgt(out, D1, "10:05") == 0


def test_s06_overnight_breakout():
    out = run(
        "S06",
        {
            D1: [
                ("e18:00", 100.5),
                ("03:00", 100.75),
                ("05:00", 100.25),
                ("07:00", 100.5),
                ("09:00", 100.8),
                ("09:30", 100.6),
            ]
        },
    )
    assert tgt(out, D1, "09:00") == 0
    assert tgt(out, D1, "09:05") == 1
    assert tgt(out, D1, "09:35") == 0


def test_pivot_levels():
    v = session.make_view(*_bars_and_minutes({D0: PRIOR, D1: [("e18:00", 100.5)]}), TICK)
    p, r1, s1 = session.pivots(v, pd.Timestamp(D1).date())
    assert (p, r1, s1) == (pytest.approx(100.5), pytest.approx(101.0), pytest.approx(100.0))


def _bars_and_minutes(
    days: dict[str, list[tuple[str, float]]],
) -> tuple[pd.DataFrame, pd.DataFrame]:
    minutes = scripted(days)
    bars, ctx = ctx_for(minutes, 5)
    return bars, ctx.bars_by_size[1]


def test_s07_fade_at_r1_exit_at_pivot():
    out = run(
        "S07",
        {
            D0: PRIOR,
            D1: [
                ("e18:00", 100.5),
                ("09:00", 100.9),
                ("09:05", 101.0),
                ("10:00", 100.5),
            ],
        },
    )
    assert tgt(out, D1, "09:05") == 0
    assert tgt(out, D1, "09:10") == -1
    assert tgt(out, D1, "10:00") == -1
    assert tgt(out, D1, "10:05") == 0


def test_s08_breakout_through_r1_exit_through_pivot():
    out = run(
        "S08",
        {
            D0: PRIOR,
            D1: [
                ("e18:00", 100.5),
                ("09:00", 101.1),
                ("10:00", 100.6),
                ("10:30", 100.4),
            ],
        },
    )
    assert tgt(out, D1, "09:05") == 1
    assert tgt(out, D1, "10:05") == 1
    assert tgt(out, D1, "10:35") == 0


def test_s09_vwap_side_and_s10_band_fade():
    days = {D1: [("e18:00", 100.0), ("09:00", 100.25), ("10:00", 99.5), ("10:05", 100.0)]}
    s9 = run("S09", days)
    assert tgt(s9, D1, "09:05") == 1
    assert tgt(s9, D1, "10:05") == -1
    s10 = run("S10", days)
    assert tgt(s10, D1, "09:05") == -1  # first jump is beyond 2 sd above the VWAP
    assert tgt(s10, D1, "10:05") != -1


def test_s11_first_touch_of_half_point_fade():
    out = run(
        "S11",
        {
            D1: [
                ("e18:00", 100.25),
                ("09:00", 100.4),
                ("09:05", 100.5),
                ("09:15", 100.4375),
                ("09:20", 100.375),
                ("10:00", 100.5),
            ]
        },
    )
    assert tgt(out, D1, "09:05") == 0
    assert tgt(out, D1, "09:10") == -1
    assert tgt(out, D1, "09:20") == -1  # 4 ticks from the level
    assert tgt(out, D1, "09:25") == 0  # 8 ticks reached
    assert tgt(out, D1, "10:05") == 0  # not a first touch


def test_s12_close_through_by_two_ticks_follow():
    out = run(
        "S12",
        {
            D1: [
                ("e18:00", 100.25),
                ("09:00", 100.5 + TICK),
                ("09:05", 100.5 + 2 * TICK),
                ("10:00", 100.5 - TICK),
                ("10:30", 100.5 + 3 * TICK),
            ]
        },
    )
    assert tgt(out, D1, "09:05") == 0
    assert tgt(out, D1, "09:10") == 1
    assert tgt(out, D1, "10:05") == 0
    assert tgt(out, D1, "10:35") == 0


VA_PRIOR = [("e18:00", 100.0), ("10:00", 100.25), ("12:00", 100.125)]  # VA = [100.125, 100.25]


def test_s13_eighty_percent_rule():
    out = run(
        "S13",
        {
            D0: VA_PRIOR,
            D1: [
                ("e18:00", 100.5),
                ("09:00", 100.2),
                ("10:00", 100.125),
            ],
        },
    )
    assert tgt(out, D1, "09:05") == 0
    assert tgt(out, D1, "09:10") == -1
    assert tgt(out, D1, "10:00") == -1
    assert tgt(out, D1, "10:05") == 0


def test_s14_open_outside_value_area_follow():
    out = run("S14", {D0: VA_PRIOR, D1: [("e18:00", 100.5), ("09:00", 100.2), ("10:00", 100.5)]})
    assert tgt(out, D1, "08:25") == 1
    assert tgt(out, D1, "09:00") == 1
    assert tgt(out, D1, "09:05") == 0
    assert tgt(out, D1, "10:05") == 0


def test_s15_gap_fade_until_filled_or_11():
    out = run(
        "S15",
        {
            D0: PRIOR,
            D1: [
                ("e18:00", 100.5),
                ("03:00", 100.75),
                ("09:00", 100.6),
                ("09:30", 100.5),
            ],
        },
    )
    assert tgt(out, D1, "08:25") == -1
    assert tgt(out, D1, "09:30") == -1
    assert tgt(out, D1, "09:35") == 0
    out = run("S15", {D0: PRIOR, D1: [("e18:00", 100.5), ("03:00", 100.75)]})
    assert tgt(out, D1, "10:55") == -1
    assert tgt(out, D1, "11:00") == 0


def test_s16_fibonacci_pullback():
    rally = [(f"{7 + (k * 5) // 60:02d}:{(k * 5) % 60:02d}", 100.0 + k / 12) for k in range(13)]
    out = run(
        "S16",
        {
            D1: [
                ("e18:00", 100.0),
                *rally,
                ("08:30", 100.6),
                ("08:35", 100.45),
                ("08:40", 100.5),
                ("09:30", 101.0),
            ]
        },
    )
    assert tgt(out, D1, "08:35") == 0
    assert tgt(out, D1, "08:40") == 0
    assert tgt(out, D1, "08:45") == 1
    assert tgt(out, D1, "09:30") == 1
    assert tgt(out, D1, "09:35") == 0


def test_m_rules_hold_from_1425_to_1455():
    days = {D0: [("e18:00", 100.5)], D1: [("e18:00", 100.0), ("08:40", 100.1), ("14:00", 100.2)]}
    m1, m2, m3 = run("M01", days), run("M02", days), run("M03", days)
    for out, sign in ((m1, 1), (m2, -1), (m3, 1)):
        assert tgt(out, D1, "14:20") == 0
        assert tgt(out, D1, "14:25") == sign
        assert tgt(out, D1, "14:50") == sign
        assert tgt(out, D1, "14:55") == 0
        assert (out.loc[out.index < at(out.to_frame(), D1, "14:25")] == 0).all()
