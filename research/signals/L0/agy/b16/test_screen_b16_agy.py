"""Known-answer timing, sign, causality, and holdout tests for batch 16 cards M15-M18."""

import importlib.util
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.screen import HoldoutSealedError, treasury
from ustalpha.screen.engine import LegMarks, simulate

MODULE_PATH = Path(__file__).resolve().parent / "screen_b16_agy.py"


def _load_screen_module() -> ModuleType:
    """Load the sibling ``screen_b16_agy.py`` module without relative imports."""
    spec = importlib.util.spec_from_file_location("screen_b16_agy", MODULE_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load module spec from {MODULE_PATH}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules["screen_b16_agy"] = module
    spec.loader.exec_module(module)
    return module


scr = _load_screen_module()


def _synthetic_mark_grid(start: date, n_days: int) -> tuple[list[date], np.ndarray]:
    """Return ``n_days`` weekday dates and their 15:00 NY mark timestamps in UTC ns."""
    days = [d.date() for d in pd.bdate_range(start, periods=n_days)]
    ts = (
        pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(hours=15) for d in days])
        .tz_localize("America/New_York")
        .tz_convert("UTC")
    )
    return days, np.asarray(ts.as_unit("ns").asi8, dtype=np.int64)


def _synthetic_leg_marks(days: list[date], mark_ns: np.ndarray) -> LegMarks:
    """Build zero-cost synthetic LegMarks with +1 bp/session returns for engine verification."""
    n = len(days)
    return LegMarks(
        session_date=tuple(days),
        mark_ns=mark_ns,
        long_ret_bp=np.ones(n, dtype=np.float64),
        roll_fraction=np.zeros(n, dtype=np.float64),
        order_cost_bp=np.zeros(n, dtype=np.float64),
    )


def test_m15_slopemom_sign_cadence_and_lag() -> None:
    """Verify M15 steepener/flattener signs, 21-session cadence, and GSW 10-weekday lag."""
    obs_dates = pd.bdate_range("2010-01-04", periods=130, tz="UTC")
    # First 70 obs flat slope=1.00; next 30 obs steepen to 1.50; last 30 obs flatten to 0.50.
    s2 = np.full(130, 1.0)
    s10 = np.concatenate([np.full(70, 2.0), np.full(30, 2.5), np.full(30, 1.5)])
    gsw = pd.DataFrame(
        {
            "date": obs_dates,
            "available_at": obs_dates + pd.offsets.BDay(10),
            "SVENY02": s2,
            "SVENY10": s10,
        }
    )
    mark_dates, mark_ns = _synthetic_mark_grid(date(2010, 6, 7), 80)
    target = scr.slopemom_signal_from_gsw(gsw, mark_dates, mark_ns, lookback=10, rebalance_every=21)
    # 80 sessions -> rebalance indices 0, 21, 42, 63 (4 rows).
    assert len(target) == 4
    assert list(target.columns) == ["ZT", "ZN"]

    # Check exact timing of lag: a steepening on obs index 70 (2010-04-12) is public on 2010-04-26,
    # well before 2010-06-07 (index 0); obs index 100 (2010-05-24) flattens to 0.50 and becomes
    # public 10 weekdays later on 2010-06-07 00:00 UTC, BEFORE 2010-06-07 15:00 NY mark!
    # At index 0 (2010-06-07), latest public obs is index 100 (slope=0.50 vs slope[90]=1.50 -> -1).
    assert target.iloc[0]["ZT"] == -1.0
    assert target.iloc[0]["ZN"] == 1.0

    # Now shift obs 100 availability to 2010-06-08 00:00 UTC (AFTER 2010-06-07 15:00 NY):
    # At 2010-06-07 15:00 NY only obs 99 (slope=1.50, flat vs obs 89=1.50) or earlier is visible.
    gsw_lagged = gsw.copy()
    gsw_lagged.loc[100:, "available_at"] = gsw_lagged.loc[100:, "available_at"] + pd.Timedelta(
        days=2
    )
    # Make obs 99 steepening (+0.5 vs obs 89) so we distinguish pre- vs post-lag cleanly.
    gsw_lagged.loc[95:99, "SVENY10"] = 3.0
    target_lagged = scr.slopemom_signal_from_gsw(
        gsw_lagged, mark_dates, mark_ns, lookback=10, rebalance_every=21
    )
    # On 2010-06-07 (index 0), obs 100 is NOT yet public -> sees obs 99 steepening -> (+1, -1)!
    assert target_lagged.iloc[0]["ZT"] == 1.0
    assert target_lagged.iloc[0]["ZN"] == -1.0
    # By index 21 (2010-07-06), obs 100..129 are public (flat 0.50 vs 0.50 -> 0.0).
    assert target_lagged.iloc[1]["ZT"] == 0.0
    assert target_lagged.iloc[1]["ZN"] == 0.0


def test_m16_convx_threshold_low_and_timing() -> None:
    """Verify M16 needs 252-day low + drop < threshold and ignores pre-archive triggers."""
    obs_dates = pd.bdate_range("2010-01-04", periods=300, tz="UTC")
    y10 = np.full(300, 3.00, dtype=np.float64)
    # Day 260: new 252-session low with -12 bp drop (triggers S1 <-10bp, NOT H1 <-15bp).
    y10[260] = 2.88
    # Day 275: recovers to 2.95, then drops 20 bp from 3.15 -> NOT at 252-day low (min is 2.88).
    y10[265:275] = 3.15
    y10[275] = 2.95
    # Day 290: new 252-session low at 2.70 with -25 bp 10-day drop (triggers BOTH H1 and S1).
    y10[280:290] = 2.95
    y10[290] = 2.70
    gsw = pd.DataFrame(
        {
            "date": obs_dates,
            "available_at": obs_dates + pd.offsets.BDay(10),
            "SVENY10": y10,
        }
    )

    _, sides_h1 = scr.convx_triggers_from_gsw(gsw, chg_threshold_bp=-15.0)
    _, sides_s1 = scr.convx_triggers_from_gsw(gsw, chg_threshold_bp=-10.0)
    assert sides_h1[260] == 0.0
    assert sides_s1[260] == 1.0
    assert sides_h1[275] == 0.0
    assert sides_s1[275] == 0.0
    assert sides_h1[290] == 1.0
    assert sides_s1[290] == 1.0

    # Verify stale pre-archive trigger before mark_dates[0] does NOT pile onto mark_dates[0].
    mark_dates, mark_ns = _synthetic_mark_grid(date(2012, 1, 3), 20)
    trig_ns, trig_sides = scr.convx_triggers_from_gsw(gsw, chg_threshold_bp=-15.0)
    target = scr.schedule_hold_positions(mark_dates, mark_ns, trig_ns, trig_sides, hold_sessions=5)
    assert (target["ZN"] == 0.0).all()


def test_m17_and_m18_weekly_zscore_sign_and_availability_delay() -> None:
    """Verify M17/M18 weekly z-score signs and strict next-mark execution after available_at."""
    # Build 160 Fridays of synthetic weekly observations.
    fridays = [d.date() for d in pd.date_range("2011-01-07", periods=160, freq="W-FRI")]
    vals = np.sin(np.arange(160, dtype=np.float64)) * 0.1
    # Week 155 neutral (0 -> no trigger); week 156 extreme positive (+1);
    # week 157 moderate positive (~+1.2 sd -> +1 at 1.0, 0 at 1.5); week 158 extreme negative (-1).
    vals[155] = 0.0
    vals[156] = 2.0
    vals[157] = 0.22
    vals[158] = -2.0
    # Publication time: Saturday 17:00 UTC (mimicking zn_option_iv).
    avail = pd.DatetimeIndex(
        [pd.Timestamp(d) + pd.Timedelta(days=1, hours=17) for d in fridays], tz="UTC"
    )
    # Delay week 158 to Monday 15:08 NY (mimicking a late OI receipt on 2017-04-24 19:08 UTC).
    mon_158 = fridays[158] + timedelta(days=3)
    late_ts = pd.Timestamp(mon_158, tz="America/New_York") + pd.Timedelta(hours=15, minutes=8)
    avail_list = list(avail)
    avail_list[158] = late_ts.tz_convert("UTC")

    df = pd.DataFrame(
        {
            "trade_date": fridays,
            "metric": vals,
            "available_at": pd.DatetimeIndex(avail_list),
        }
    )
    trig_ns, sides_10, weekly = scr.weekly_zscore_triggers(
        df,
        date_col="trade_date",
        value_col="metric",
        avail_col="available_at",
        z_window=156,
        threshold=1.0,
    )
    _, sides_15, _ = scr.weekly_zscore_triggers(
        df,
        date_col="trade_date",
        value_col="metric",
        avail_col="available_at",
        z_window=156,
        threshold=1.5,
    )
    # First 155 weeks are NaN warmup -> side 0; week 155 neutral -> side 0.
    assert weekly["z"].iloc[:155].isna().all()
    assert sides_10[155] == 0.0
    assert sides_10[156] == 1.0
    assert sides_15[156] == 1.0
    assert 1.0 <= float(weekly["z"].iloc[157]) < 1.5
    assert sides_10[157] == 1.0
    assert sides_15[157] == 0.0
    assert sides_10[158] == -1.0
    assert sides_15[158] == -1.0

    # Map onto daily ZN marks around weeks 155..159 using threshold=1.5 (weeks 156 and 158 fire).
    mark_dates, mark_ns = _synthetic_mark_grid(fridays[155], 30)
    target = scr.schedule_hold_positions(
        mark_dates, mark_ns, trig_ns, sides_15, hold_sessions=5, leg_name="ZN"
    )
    sim = simulate(
        target,
        {"ZN": treasury("ZN")},
        sample="development",
        marks={"ZN": _synthetic_leg_marks(mark_dates, mark_ns)},
    )
    # Week 156 Friday (available Saturday 17:00 UTC) must enter on Monday 15:00 NY, NOT Friday.
    units = sim.daily["units_ZN"]
    mon_156 = fridays[156] + timedelta(days=3)
    assert float(units.loc[fridays[156]]) == 0.0
    assert float(units.loc[mon_156]) == 1.0
    # Week 158 was delayed to Monday 15:08 NY -> CANNOT execute Monday 15:00; enters Tuesday 15:00!
    tue_158 = fridays[158] + timedelta(days=4)
    assert float(units.loc[mon_158]) == 0.0
    assert float(units.loc[tue_158]) == -1.0


def test_hold_5_sessions_exact_duration_and_non_stacking() -> None:
    """Verify isolated trigger holds exactly 5 sessions and overlapping same-sign does not stack."""
    mark_dates, mark_ns = _synthetic_mark_grid(date(2015, 1, 5), 25)
    # Isolated trigger before mark 2 (2015-01-07 15:00 NY).
    t2 = pd.Timestamp(mark_dates[2], tz="America/New_York").tz_convert("UTC")
    trig_ns = np.asarray([int(t2.as_unit("ns").value)], dtype=np.int64)
    target = scr.schedule_hold_positions(
        mark_dates, mark_ns, trig_ns, np.asarray([1.0]), hold_sessions=5
    )
    sim = simulate(
        target,
        {"ZN": treasury("ZN")},
        sample="development",
        marks={"ZN": _synthetic_leg_marks(mark_dates, mark_ns)},
    )
    assert len(sim.trades) == 1
    assert int(sim.trades.iloc[0]["sessions"]) == 5
    assert sim.trades.iloc[0]["entry"] == mark_dates[2]
    assert sim.trades.iloc[0]["exit"] == mark_dates[7]

    # Two consecutive same-sign triggers at marks 2 and 3 -> max position stays 1.0, holds 6 days.
    t3 = pd.Timestamp(mark_dates[3], tz="America/New_York").tz_convert("UTC")
    trig2 = np.asarray([int(t2.as_unit("ns").value), int(t3.as_unit("ns").value)], dtype=np.int64)
    target2 = scr.schedule_hold_positions(
        mark_dates, mark_ns, trig2, np.asarray([1.0, 1.0]), hold_sessions=5
    )
    sim2 = simulate(
        target2,
        {"ZN": treasury("ZN")},
        sample="development",
        marks={"ZN": _synthetic_leg_marks(mark_dates, mark_ns)},
    )
    assert len(sim2.trades) == 1
    assert float(sim2.trades.iloc[0]["max_abs_units"]) == 1.0
    assert int(sim2.trades.iloc[0]["sessions"]) == 6


def test_prefix_causality_and_holdout_guard() -> None:
    """Verify future mutations leave past targets unchanged and 2023+ raises HoldoutSealedError."""
    obs_dates = pd.bdate_range("2010-01-04", periods=100, tz="UTC")
    rng = np.random.default_rng(42)
    base = pd.DataFrame(
        {
            "date": obs_dates,
            "available_at": obs_dates + pd.offsets.BDay(10),
            "SVENY02": 1.0 + rng.normal(0.0, 0.05, 100),
            "SVENY10": 2.5 + rng.normal(0.0, 0.05, 100),
        }
    )
    mutated = base.copy()
    mutated.loc[60:, "SVENY10"] = 99.0  # Extreme shock strictly after obs 59.

    mark_dates, mark_ns = _synthetic_mark_grid(date(2010, 3, 1), 60)
    t_base = scr.slopemom_signal_from_gsw(base, mark_dates, mark_ns, lookback=10, rebalance_every=5)
    t_mut = scr.slopemom_signal_from_gsw(
        mutated, mark_dates, mark_ns, lookback=10, rebalance_every=5
    )
    shock_avail = mutated.loc[60, "available_at"]
    before_shock = t_base.index < shock_avail
    assert before_shock.any()
    pd.testing.assert_frame_equal(t_base.loc[before_shock], t_mut.loc[before_shock])

    # Guarded loaders must refuse 2023-01-01 or later.
    with pytest.raises(HoldoutSealedError):
        scr._load_gsw_upto(date(2023, 1, 1))
    with pytest.raises(HoldoutSealedError):
        scr._load_option_iv_cm30(date(2023, 1, 1))
    with pytest.raises(HoldoutSealedError):
        scr._load_option_oi_pcr(date(2023, 1, 1))


def test_holm_adjust_known_answer() -> None:
    """Verify Holm-Bonferroni step-down adjusted p-values preserve order and monotonicity."""
    adj = scr.holm_adjust([0.01, 0.04, 0.03, 0.20])
    assert adj == pytest.approx([0.04, 0.09, 0.09, 0.20])
    assert scr.holm_adjust([0.025]) == pytest.approx([0.025])
    assert scr.holm_adjust([]) == []
