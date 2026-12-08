"""Known-answer tests of the L0 batch-16 screen, cards M10-M14 (Claude agent B).

Run: ``uv run --locked pytest research/signals/L0/claude/b16b -q``. Synthetic data only: each test
fixes an input's timing (which mark a decision executes at, how long it is held) and the sign of
the signal.
"""

import importlib.util
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.screen import treasury, window
from ustalpha.screen.engine import LegMarks, simulate


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b16b.py")
    spec = importlib.util.spec_from_file_location("l0b16b_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()
NY = "America/New_York"


def _sessions(n: int, start: date = date(2015, 3, 2)) -> list[date]:
    days = pd.bdate_range(start, periods=n)
    return [d.date() for d in days]


def _marks(days: list[date]) -> pd.DatetimeIndex:
    return S.ny_at(days)


def _ny(ts: str) -> pd.Timestamp:
    return pd.Timestamp(ts, tz=NY).tz_convert("UTC")


def _held(target: pd.DataFrame, marks: pd.DatetimeIndex, leg: str) -> np.ndarray:
    """Units held after each mark (the engine's mapping: first mark strictly after a decision)."""
    m_ns = marks.as_unit("ns").asi8
    pos = np.zeros(len(marks))
    t_ns = pd.DatetimeIndex(target.index).as_unit("ns").asi8
    k = np.searchsorted(m_ns, t_ns, side="right")
    for kk, v in zip(k, target[leg].to_numpy(), strict=True):
        if kk < len(marks):
            pos[kk:] = v
    return pos


# ------------------------------------------------------------------ hold_target (C2)


def test_hold_target_enters_next_mark_and_holds_n_sessions() -> None:
    """Hold target enters next mark and holds n sessions."""
    days = _sessions(12)
    marks = _marks(days)
    # Settlement published 19:08 New York on day 2: the first mark after it is day 3's 15:00.
    trig = pd.DataFrame({"ZN": [1.0]}, index=[_ny(f"{days[2]} 19:08")])
    tgt = S.hold_target(trig, 5, marks, days)
    held = _held(tgt, marks, "ZN")
    assert held.tolist() == [0, 0, 0, 1, 1, 1, 1, 1, 0, 0, 0, 0]
    # Decision rows are never earlier than the information they use.
    assert tgt.index[0] == trig.index[0]


def test_hold_target_morning_publication_trades_same_day() -> None:
    """Hold target morning publication trades same day."""
    days = _sessions(8)
    marks = _marks(days)
    trig = pd.DataFrame({"ZN": [1.0]}, index=[_ny(f"{days[3]} 12:05")])
    held = _held(S.hold_target(trig, 2, marks, days), marks, "ZN")
    assert held.tolist() == [0, 0, 0, 1, 1, 0, 0, 0]


def test_hold_target_publication_exactly_at_mark_waits() -> None:
    """Hold target publication exactly at mark waits."""
    days = _sessions(6)
    marks = _marks(days)
    trig = pd.DataFrame({"ZN": [1.0]}, index=[_ny(f"{days[1]} 15:00")])
    held = _held(S.hold_target(trig, 1, marks, days), marks, "ZN")
    assert held.tolist() == [0, 0, 1, 0, 0, 0]


def test_hold_target_retrigger_extends_and_latest_side_wins() -> None:
    """Hold target retrigger extends and latest side wins."""
    days = _sessions(14)
    marks = _marks(days)
    trig = pd.DataFrame(
        {"ZT": [1.0, 1.0, -1.0], "ZN": [-1.0, -1.0, 1.0]},
        index=[_ny(f"{days[0]} 20:00"), _ny(f"{days[2]} 20:00"), _ny(f"{days[8]} 20:00")],
    )
    tgt = S.hold_target(trig, 3, marks, days)
    held = _held(tgt, marks, "ZT")
    assert held.tolist() == [0, 1, 1, 1, 1, 1, 0, 0, 0, -1, -1, -1, 0, 0]
    assert (_held(tgt, marks, "ZN") == -held).all()


def test_hold_target_matches_engine_on_synthetic_marks() -> None:
    """Hold target matches engine on synthetic marks."""
    days = _sessions(10, start=date(2012, 1, 9))
    marks = _marks(days)
    lm = LegMarks(
        session_date=tuple(days),
        mark_ns=np.asarray(marks.as_unit("ns").asi8, dtype=np.int64),
        long_ret_bp=np.r_[np.nan, np.ones(9)],
        roll_fraction=np.zeros(10),
        order_cost_bp=np.zeros(10),
    )
    trig = pd.DataFrame({"ZN": [1.0]}, index=[_ny(f"{days[1]} 19:00")])
    tgt = S.hold_target(trig, 4, marks, days)
    sim = simulate(tgt, {"ZN": treasury("ZN")}, sample="development", marks={"ZN": lm})
    assert sim.daily["units_ZN"].tolist() == [0, 0, 1, 1, 1, 1, 0, 0, 0, 0]
    assert sim.daily["gross_bp"].sum() == pytest.approx(4.0)  # four session returns earned
    assert len(sim.trades) == 1


# ------------------------------------------------------------------ M10 JPY-1


def _settle(log_ret: list[float], start: date = date(2016, 5, 2)) -> pd.DataFrame:
    days = _sessions(len(log_ret), start)
    avail = [_ny(f"{d} 19:10") for d in days]
    return pd.DataFrame({"trade_date": days, "log_ret": log_ret, "available_at": avail})


def test_jpy_trigger_threshold_sign_and_time() -> None:
    """Jpy trigger threshold sign and time."""
    step = math.log1p(0.026) / 5  # five equal moves: 5-session change exactly +2.6%
    s = _settle([0.0, 0.0, step, step, step, step, step, 0.0, -0.05])
    trig = S.jpy_triggers(s, 0.025)
    # Rows 6 (2.6%) only: row 7 drops the first step (2.08%), row 8 is a yen fall.
    assert len(trig) == 1
    assert trig.index[0] == s["available_at"].iloc[6]
    assert trig["ZN"].iloc[0] == 1.0  # yen strength -> long duration
    assert S.jpy_triggers(s, 0.03).empty


def test_jpy_trigger_never_before_earlier_publications() -> None:
    """Jpy trigger never before earlier publications."""
    s = _settle([0.01] * 6)
    late = s["available_at"].iloc[3] + pd.Timedelta(days=2)  # a settlement stored late
    s.loc[3, "available_at"] = late
    trig = S.jpy_triggers(s, 0.04)
    assert (trig.index >= late).all()


def test_jpy_change_is_strictly_above() -> None:
    """Jpy change is strictly above."""
    s = _settle([0.0] * 4 + [math.log1p(0.025)])
    assert S.jpy_triggers(s, 0.025).empty


# ------------------------------------------------------------------ M11 OILCRV-1


def test_oil_trigger_sign_steepener_and_flattener() -> None:
    """Oil trigger sign steepener and flattener."""
    up = [0.016] * 10  # 10-session log change 0.16
    down = [-0.016] * 10
    s = _settle([0.0] * 10 + up + [0.0] * 10 + down)
    trig = S.oil_triggers(s, 0.15)
    first = trig.iloc[0]
    assert first["ZT"] == 1.0  # oil up -> steepener: long ZT
    assert first["ZN"] == -1.0
    assert trig.index[0] == s["available_at"].iloc[19]
    last = trig.iloc[-1]
    assert (last["ZT"], last["ZN"]) == (-1.0, 1.0)  # oil down -> flattener
    assert S.oil_triggers(s, 0.20).empty


# ------------------------------------------------------------------ M12 VIXREV-1


def test_vix_trigger_needs_rise_and_level_and_is_next_session() -> None:
    """Vix trigger needs rise and level and is next session."""
    days = _sessions(8, date(2018, 1, 29))
    v = pd.Series([15.0, 15, 15, 15, 15, 22, 21.5, 30], index=days)
    trig = S.vix_triggers(v, "ZN")
    # Day 5: 22/15 - 1 = 46.7% and 22 > 20 -> trigger; day 6: 43% and 21.5 -> trigger;
    # day 7: 30/15 = 100% -> trigger.
    assert len(trig) == 3
    assert (trig["ZN"] == -1.0).all()  # short duration
    # Known at 24:00 New York of the VIX date: executes at the next session's 15:00 mark.
    assert trig.index[0] == pd.Timestamp(f"{days[6]} 00:00", tz=NY).tz_convert("UTC")
    marks = _marks(days)
    k = np.searchsorted(marks.as_unit("ns").asi8, trig.index.as_unit("ns").asi8[:1], "right")
    assert k[0] == 6
    low = pd.Series([10.0, 10, 10, 10, 10, 19], index=days[:6])
    assert S.vix_triggers(low, "ZN").empty  # +90% but below 20


# ------------------------------------------------------------------ M13 STIRCARRY-1


def test_carry_scores_and_ranking_sign() -> None:
    """Carry scores and ranking sign."""
    n = 70
    idx = _sessions(n)
    rng = np.random.default_rng(0)
    level = pd.DataFrame({"WHITES": 100.0, "REDS": 140.0, "GREENS": 150.0}, index=idx)
    change = pd.DataFrame(
        {
            "WHITES": rng.normal(0, 1, n),
            "REDS": rng.normal(0, 1, n),
            "GREENS": rng.normal(0, 1, n),
        },
        index=idx,
    )
    sc = S.carry_scores(level, change)
    assert list(sc.columns) == ["REDS", "GREENS"]
    assert sc.iloc[:62].isna().all().all()  # 63 rows of volatility needed
    vr = change["REDS"].iloc[-63:].std(ddof=1)
    assert sc["REDS"].iloc[-1] == pytest.approx(40.0 / 4 / vr)
    pos = S.rank_positions(sc)
    last = pos.iloc[-1]
    assert sc["REDS"].iloc[-1] > sc["GREENS"].iloc[-1]  # reds roll 10 bp/quarter vs greens 2.5
    assert (last["REDS"], last["GREENS"]) == (1.0, -1.0)  # long the highest roll-down
    lo = S.rank_positions(sc, long_only=True).iloc[-1]
    assert (lo["REDS"], lo["GREENS"]) == (1.0, 0.0)
    assert (pos.iloc[:62] == 0).all().all()


def test_friday_asof_uses_data_published_before_friday_mark() -> None:
    """Friday asof uses data published before friday mark."""
    days = _sessions(10, date(2017, 3, 6))  # Mon 6 .. Fri 17 March 2017
    avail = pd.Series([_ny(f"{d + timedelta(days=1)} 13:00") for d in days], index=days)
    out = S.friday_asof(avail, date(2017, 3, 6), date(2017, 3, 17))
    assert list(out["friday"]) == [date(2017, 3, 10), date(2017, 3, 17)]
    # Friday 10 March: Thursday 9 March's settlement (published Friday 13:00) is the latest input.
    assert list(out["trade_date"]) == [date(2017, 3, 9), date(2017, 3, 16)]
    assert out["decision_at"].iloc[0] == _ny("2017-03-10 13:00")
    late = avail.copy()
    late.loc[date(2017, 3, 9)] = _ny("2017-03-10 15:30")  # after the Friday mark: not usable
    out2 = S.friday_asof(late, date(2017, 3, 6), date(2017, 3, 10))
    assert list(out2["trade_date"]) == [date(2017, 3, 8)]


# ------------------------------------------------------------------ M14 STIRMR-1


def test_slope_trigger_flatten_when_slope_high() -> None:
    """Slope trigger flatten when slope high."""
    n = 130
    idx = _sessions(n)
    rng = np.random.default_rng(1)
    reds = pd.Series(200.0, index=idx)
    greens = pd.Series(220.0 + rng.normal(0, 1, n), index=idx)
    greens.iloc[-1] = 240.0  # slope jumps far above its 126-row mean
    known = pd.Series([_ny(f"{d + timedelta(days=1)} 13:00") for d in idx], index=idx)
    trig = S.slope_triggers(greens, reds, known, 2.0)
    assert len(trig) >= 1
    last = trig.iloc[-1]
    assert (last["GREENS"], last["REDS"]) == (1.0, -1.0)  # flatten: long greens, short reds
    assert trig.index[-1] == known.iloc[-1]
    greens.iloc[-1] = 200.0
    trig2 = S.slope_triggers(greens, reds, known, 2.0)
    assert (trig2.iloc[-1]["GREENS"], trig2.iloc[-1]["REDS"]) == (-1.0, 1.0)  # steepen
    assert trig2.index.max() <= known.iloc[-1]


def test_slope_z_uses_no_future_rows() -> None:
    """Slope z uses no future rows."""
    n = 140
    idx = _sessions(n)
    rng = np.random.default_rng(2)
    reds = pd.Series(rng.normal(0, 1, n).cumsum() + 100, index=idx)
    greens = pd.Series(rng.normal(0, 1, n).cumsum() + 120, index=idx)
    known = pd.Series(S.ny_at(idx), index=idx)
    full = S.slope_triggers(greens, reds, known, 1.0)
    cut = S.slope_triggers(greens.iloc[:135], reds.iloc[:135], known.iloc[:135], 1.0)
    pd.testing.assert_frame_equal(full.loc[full.index <= cut.index.max()], cut)


# ------------------------------------------------------------------ Holm and window guard


def test_holm_two_tests() -> None:
    """Holm two tests."""
    out = S.holm({"H1": 0.01, "S1": 0.04})
    assert out["H1"] == pytest.approx(0.02)
    assert out["S1"] == pytest.approx(0.04)
    out2 = S.holm({"H1": 0.03, "S1": 0.02})
    assert out2 == pytest.approx({"S1": 0.04, "H1": 0.04})


def test_drop_after_window_end() -> None:
    """Drop after window end."""
    w = window("validation")
    tgt = pd.DataFrame(
        {"ZN": [1.0, 0.0]},
        index=[_ny("2022-12-29 19:00"), _ny("2023-01-03 12:00")],
    )
    out = S.drop_after(tgt, w)
    assert len(out) == 1
    assert out.index[0] == _ny("2022-12-29 19:00")
