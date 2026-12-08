"""Known-answer tests of the L0 batch-25 screen, cards K3 VMDUR-1 and K4 WKD-2 (Claude).

Run: ``uv run --locked pytest research/signals/L0/claude/b25k34 -q``. Synthetic data only: the
volatility-managed weights (causal, beta-neutral over the trailing window, known values), the
weekly clock, the weekend/holiday calendar and the hold clock through the harness engine.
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

from ustalpha.eval.lookahead import assert_causal
from ustalpha.screen.engine import LegMarks, simulate, treasury


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b25k34.py")
    spec = importlib.util.spec_from_file_location("l0b25k34_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
RNG = np.random.default_rng(7)


# ---------------------------------------------------------------- K3 weights


def _dy(n: int = 1200) -> pd.Series:
    days = [d.date() for d in pd.bdate_range("2012-01-02", periods=n)]
    vol = np.exp(np.cumsum(RNG.normal(0, 0.05, n)))
    return pd.Series(RNG.normal(0, 1, n) * 5 * vol, index=pd.Index(days))


def test_realised_variance_known_values() -> None:
    """Realised variance known values."""
    dy = pd.Series([1.0, 2.0, 3.0, np.nan, 4.0])
    rv = M.realised_variance(dy, n=3, min_obs=2)
    assert math.isnan(rv.iloc[0])
    assert rv.iloc[1] == pytest.approx((1 + 4) / 2)
    assert rv.iloc[2] == pytest.approx((1 + 4 + 9) / 3)
    assert rv.iloc[3] == pytest.approx((4 + 9) / 2)  # NaN skipped, 2 finite of 3
    assert rv.iloc[4] == pytest.approx((9 + 16) / 2)


def test_weekly_decision_days_first_session_of_iso_week() -> None:
    """Weekly decision days first session of iso week."""
    days = [date(2018, 12, 27), date(2018, 12, 28), date(2018, 12, 31), date(2019, 1, 2),
            date(2019, 1, 7), date(2019, 1, 8)]  # fmt: skip
    # 2018-12-31 (Mon) starts ISO week 2019-W01; 2019-01-02 is in the same week
    assert M.weekly_decision_days(days) == [
        date(2018, 12, 27),
        date(2018, 12, 31),
        date(2019, 1, 7),
    ]


def test_managed_weights_beta_neutral_over_trailing_window() -> None:
    """Managed weights beta neutral over trailing window."""
    rv = pd.Series(RNG.uniform(1.0, 20.0, 400), index=pd.RangeIndex(400))
    w = M.managed_weights(rv, trail=156)
    assert w["c"].iloc[:155].isna().all()
    assert w["c"].iloc[155:].notna().all()
    for t in (155, 200, 399):
        c_t = w["c"].iloc[t]
        window = rv.iloc[t - 155 : t + 1]
        # with c fixed at t, the average managed position over the trailing window is 1 unit,
        # so managed minus the constant long averages exactly zero there
        assert float((c_t / window).mean()) == pytest.approx(1.0)
        assert float((c_t / window - w["constant"].iloc[t]).mean()) == pytest.approx(0.0, abs=1e-12)
        assert w["net"].iloc[t] == pytest.approx(c_t / rv.iloc[t] - 1.0)


def test_managed_weights_known_values() -> None:
    """Managed weights known values."""
    rv = pd.Series([1.0, 4.0, 2.0])
    w = M.managed_weights(rv, trail=2)
    # t=1: mean(1/1, 1/4) = 0.625 -> c = 1.6, managed = 1.6/4 = 0.4, net = -0.6
    assert w["c"].iloc[1] == pytest.approx(1.6)
    assert w["net"].iloc[1] == pytest.approx(-0.6)
    # t=2: mean(1/4, 1/2) = 0.375 -> c = 8/3, managed = 4/3
    assert w["managed"].iloc[2] == pytest.approx(4 / 3)


def test_vmdur_weights_are_causal() -> None:
    """Vmdur weights are causal."""
    dy = _dy()
    frame = pd.DataFrame({"dy": dy.to_numpy()}, index=pd.DatetimeIndex(pd.to_datetime(dy.index)))

    def fn(df: pd.DataFrame) -> pd.Series:
        s = pd.Series(df["dy"].to_numpy(), index=pd.Index(df.index.date))
        rv = M.realised_variance(s)
        days = M.weekly_decision_days(list(s.index))
        net = M.managed_weights(rv.loc[days], trail=52)["net"]
        out = pd.Series(np.nan, index=df.index)
        out.loc[pd.DatetimeIndex(pd.to_datetime(net.index))] = net.to_numpy()
        return out

    assert_causal(fn, frame, cut_points=6)


def test_vmdur_target_parts_add_up() -> None:
    """Vmdur target parts add up."""
    dy = _dy()
    net = M.vmdur_target(dy, "net", "ZN")["ZN"]
    man = M.vmdur_target(dy, "managed", "ZN")["ZN"]
    con = M.vmdur_target(dy, "constant", "ZN")["ZN"]
    assert list(net.index) == list(man.index) == list(con.index)
    assert np.allclose(man - con, net)
    assert (con == 1.0).all()
    # labels are weekly decision dates; the first needs 156 defined weekly RVs
    rv = M.realised_variance(dy).loc[M.weekly_decision_days(list(dy.index))]
    assert len(net) == int(rv.notna().sum()) - 155


# ---------------------------------------------------------------- K4 calendar

HOL = M.market_holidays(date(2010, 1, 1), date(2024, 12, 31))
# CME marks Columbus and Veterans Day; other federal holidays have no 15:00 mark
NO_MARK = {
    d for d in HOL if not (d.month == 10 and d.day > 7) and not (d.month == 11 and d.day <= 12)
}
EXTRA_NO_MARK = {date(2018, 11, 23), date(2018, 12, 24), date(2020, 6, 30), date(2014, 12, 24),
                 date(2020, 2, 27), date(2020, 2, 28)}  # fmt: skip


def _cal(start: str, end: str) -> list[date]:
    days = [d.date() for d in pd.bdate_range(start, end)]
    return [d for d in days if d not in NO_MARK and d not in EXTRA_NO_MARK]


def test_market_holidays_contents() -> None:
    """Market holidays contents."""
    assert date(2018, 7, 4) in HOL
    assert date(2018, 3, 30) in HOL  # Good Friday
    assert date(2018, 12, 5) in HOL  # national day of mourning
    assert date(2012, 10, 29) in HOL
    assert date(2020, 6, 30) not in HOL


@pytest.mark.parametrize(
    ("s", "kind", "nxt"),
    [
        (date(2018, 6, 29), "event", date(2018, 7, 2)),  # Friday -> Monday
        (date(2018, 7, 3), "event", date(2018, 7, 5)),  # Tuesday before Wed July 4: not control
        (date(2018, 7, 10), "control", date(2018, 7, 11)),  # ordinary Tuesday
        (date(2018, 7, 11), "other", date(2018, 7, 12)),  # Wednesday night: neither
        (date(2018, 11, 21), "event", date(2018, 11, 26)),  # Thanksgiving + early-close Friday
        (date(2018, 12, 4), "event", date(2018, 12, 6)),  # Tuesday before the mourning closure
        (date(2018, 3, 29), "event", date(2018, 4, 2)),  # Good Friday
        (date(2020, 6, 29), "other", date(2020, 7, 1)),  # vendor gap alone: not an event
        (date(2020, 2, 26), "event", date(2020, 3, 2)),  # vendor gap + weekend: event
        (date(2014, 12, 23), "event", date(2014, 12, 26)),  # Christmas (Eve early close spanned)
        (date(2014, 12, 26), "event", date(2014, 12, 29)),  # then the weekend
        (date(2015, 11, 10), "control", date(2015, 11, 11)),  # Veterans Day is marked: open
    ],
)
def test_classify_nights(s: date, kind: str, nxt: date) -> None:
    """Classify nights."""
    nights = M.classify_nights(_cal("2010-06-07", "2022-12-31"), HOL)
    assert nights.loc[s, "kind"] == kind
    assert nights.loc[s, "next_session"] == nxt


def test_every_friday_session_is_an_event_and_counts() -> None:
    """Every friday session is an event and counts."""
    cal = _cal("2019-01-01", "2019-12-31")
    nights = M.classify_nights(cal, HOL)
    fridays = [d for d in cal[:-1] if d.weekday() == 4]
    assert (nights.loc[fridays, "kind"] == "event").all()
    events = nights.index[nights["kind"] == "event"]
    # midweek holidays in this synthetic 2019 (Christmas Eve and the Friday after Thanksgiving
    # are marked here): July 4 (Thu), Thanksgiving (Thu), Christmas (Wed)
    mid = [d for d in events if not nights.loc[d, "weekend"]]
    assert mid == [date(2019, 7, 3), date(2019, 11, 27), date(2019, 12, 24)]
    assert all(nights.loc[d, "holiday"] for d in mid)
    assert date(2019, 12, 31) not in nights.index  # last session: no next session in the window


def test_hold_target_labels_and_engine_clock() -> None:
    """Hold target labels and engine clock."""
    cal = _cal("2018-06-25", "2018-07-13")
    target = M.hold_target(cal, "event", HOL).to_frame("ZN")
    # held after the marks of Fri 06-29, Tue 07-03 and Fri 07-06; labels = previous sessions
    assert target.loc[date(2018, 6, 28), "ZN"] == 1.0
    assert target.loc[date(2018, 7, 2), "ZN"] == 1.0
    assert target.loc[date(2018, 7, 5), "ZN"] == 1.0
    assert target["ZN"].sum() == 3.0
    n = len(cal)
    ret = np.arange(1, n + 1, dtype=float)  # return into session i = i + 1 (distinct)
    mark_ns = np.asarray(
        pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(hours=15) for d in cal])
        .tz_localize("America/New_York")
        .tz_convert("UTC")
        .as_unit("ns")
        .asi8,
        dtype=np.int64,
    )
    lm = LegMarks(session_date=tuple(cal), mark_ns=mark_ns, long_ret_bp=ret,
                  roll_fraction=np.zeros(n), order_cost_bp=np.full(n, 0.1))  # fmt: skip
    sim = simulate(target, {"ZN": treasury("ZN")}, sample="development", marks={"ZN": lm})
    pos = {d: i for i, d in enumerate(cal)}
    exits = [date(2018, 7, 2), date(2018, 7, 5), date(2018, 7, 9)]
    expected = sum(ret[pos[d]] for d in exits)
    assert sim.daily["gross_bp"].sum() == pytest.approx(expected)
    assert len(sim.trades) == 3
    assert sim.daily["cost_bp"].sum() == pytest.approx(6 * 0.1)


def test_consecutive_events_are_one_trade() -> None:
    """Consecutive events are one trade."""
    cal = _cal("2014-12-15", "2015-01-09")
    target = M.hold_target(cal, "event", HOL).to_frame("ZN")
    n = len(cal)
    mark_ns = np.asarray(
        pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(hours=15) for d in cal])
        .tz_localize("America/New_York")
        .tz_convert("UTC")
        .as_unit("ns")
        .asi8,
        dtype=np.int64,
    )
    lm = LegMarks(session_date=tuple(cal), mark_ns=mark_ns, long_ret_bp=np.ones(n),
                  roll_fraction=np.zeros(n), order_cost_bp=np.full(n, 0.1))  # fmt: skip
    sim = simulate(target, {"ZN": treasury("ZN")}, sample="development", marks={"ZN": lm})
    tr = sim.trades
    christmas = tr.loc[tr["entry"] == date(2014, 12, 23)].iloc[0]
    assert christmas["exit"] == date(2014, 12, 29)  # Tue -> Fri -> Mon held continuously
    assert christmas["sessions"] == 2


def test_welch_and_holm_known_answers() -> None:
    """Welch and holm known answers."""
    a = np.array([1.0, 2.0, 3.0])
    b = np.array([0.0, 0.0, 0.0, 0.0])
    r = M.welch(a, b)
    assert r["diff"] == pytest.approx(2.0)
    assert math.isinf(r["t"]) or r["t"] == pytest.approx(2.0 / math.sqrt(1.0 / 3))
    adj = M.holm({"x": 0.01, "y": 0.04})
    assert adj == {"x": pytest.approx(0.02), "y": pytest.approx(0.04)}


def test_ex_best5() -> None:
    """Ex best5."""
    s = pd.Series([10.0, 9.0, 8.0, 7.0, 6.0, -1.0, 1.0])
    assert M.ex_best5(s) == pytest.approx(0.0)


def test_last_session_of_window_never_held() -> None:
    """Last session of window never held."""
    cal = _cal("2024-12-16", "2024-12-31")
    target = M.hold_target(cal, "event", HOL)
    # the label of the position after 2024-12-31's mark would be 2024-12-30: it must be flat
    assert target.loc[date(2024, 12, 30)] == 0.0
    assert max(target.index) <= date(2024, 12, 31)
    assert date(2024, 12, 31) - timedelta(days=1) in target.index
