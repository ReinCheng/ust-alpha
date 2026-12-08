"""Known-answer tests of the L0 batch-20 futures screen, cards E9 and E10 (Claude agent R).

Run: ``uv run --locked pytest research/signals/L0/claude/b20r -q``. Synthetic data only.
"""

import importlib.util
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b20r.py")
    spec = importlib.util.spec_from_file_location("l0b20r_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
HOL = M.federal_holidays(date(2010, 1, 1), date(2022, 12, 31))
# CME marks Columbus Day and Veterans Day (checked on the real calendar); other holidays have none
NO_MARK = frozenset(d for d in HOL if not (d.month == 10 or (d.month == 11 and d.day <= 12)))


def _sessions(start: str, end: str, drop: tuple[str, ...] = ()) -> list[date]:
    """Weekdays without a holiday closure, minus ``drop`` (synthetic marked calendar)."""
    gone = {pd.Timestamp(d).date() for d in drop}
    days = [d.date() for d in pd.bdate_range(start, end)]
    return [d for d in days if d not in NO_MARK and d not in gone]


# ---------------------------------------------------------------- E9 coupon-date calendar


@pytest.mark.parametrize(
    ("fifteenth", "payment", "entry"),
    [
        (date(2017, 5, 15), date(2017, 5, 15), date(2017, 5, 10)),  # Monday, a session
        (date(2014, 11, 15), date(2014, 11, 17), date(2014, 11, 12)),  # Saturday -> Monday
        (date(2015, 11, 15), date(2015, 11, 16), date(2015, 11, 11)),  # Sun -> Mon; Vet. Day marked
        (date(2016, 2, 15), date(2016, 2, 16), date(2016, 2, 10)),  # Presidents Day -> Tuesday
        (date(2021, 2, 15), date(2021, 2, 16), date(2021, 2, 10)),  # Presidents Day -> Tuesday
        (date(2018, 1, 15), date(2018, 1, 16), date(2018, 1, 10)),  # MLK Day -> Tuesday (S1)
    ],
)
def test_coupon_event_dates_with_weekend_and_holiday_shifts(
    fifteenth: date, payment: date, entry: date
) -> None:
    """Payment = first session on/after the 15th; entry = 3rd session strictly before it."""
    cal = _sessions("2010-01-01", "2022-12-31")
    ev = {e.month: e for e in M.coupon_events(cal, range(1, 13))}[fifteenth]
    assert ev.payment == payment
    assert ev.entry == entry
    assert M.business_day_on_or_after(fifteenth, HOL) == payment


def test_payment_session_is_unchanged_when_counted_from_the_shifted_date() -> None:
    """3 sessions before the 15th = 3 sessions before P (no session between the 15th and P)."""
    cal = _sessions("2014-01-01", "2016-12-31")
    for e in M.coupon_events(cal, range(1, 13)):
        assert M.nth_before(cal, e.payment, 3) == e.entry


def test_missing_mark_on_a_15th_moves_the_exit_to_the_next_session() -> None:
    """A vendor gap on a weekday 15th: the next marked session is P (card: 'the next session')."""
    cal = _sessions("2017-08-01", "2017-08-31", drop=("2017-08-15",))
    (ev,) = M.coupon_events(cal, [8])
    assert ev.payment == date(2017, 8, 16)
    assert ev.entry == date(2017, 8, 10)


def test_refunding_months_only_and_window_edges_dropped() -> None:
    """H1 trades Feb/May/Aug/Nov; an event whose entry precedes the calendar is dropped."""
    cal = _sessions("2016-02-12", "2016-12-31")  # the February entry (2016-02-10) is outside
    evs = M.coupon_events(cal, M.REFUNDING_MONTHS)
    assert [e.month.month for e in evs] == [5, 8, 11]


def test_coupon_target_holds_three_returns_and_is_labelled_one_session_earlier() -> None:
    """Held after the marks of entry..P-1; labels are the previous session (R1)."""
    cal = _sessions("2017-05-01", "2017-05-31")
    tgt = M.coupon_target(cal, [5], "ZN")
    held_sessions = [d for d in cal if tgt["ZN"].iloc[cal.index(d)] == 1.0]
    assert held_sessions == [date(2017, 5, 10), date(2017, 5, 11), date(2017, 5, 12)]
    labels = list(tgt.index)
    assert labels[cal.index(date(2017, 5, 10))] == date(2017, 5, 9)
    assert tgt["ZN"].sum() == 3.0


# ---------------------------------------------------------------- E10 signal and risk scaling


def _dy(n: int = 400, seed: int = 1) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.DatetimeIndex(pd.bdate_range("2012-01-02", periods=n))
    data = rng.normal(0.0, [3.0, 4.0, 5.0, 6.0], size=(n, 4))
    return pd.DataFrame(data, index=idx, columns=list(M.CURVE_ROOTS))


def test_curve_state_is_causal() -> None:
    """Sign of the 63-session change and the 60-session sigma use only rows <= t."""
    assert_causal(lambda d: M.curve_state(d, 63), _dy())
    assert_causal(lambda d: M.curve_state(d, 126), _dy())


def test_curve_units_are_causal() -> None:
    """The equal-risk units at t use only rows <= t."""
    assert_causal(lambda d: M.curve_units(M.curve_state(d, 63)), _dy())


def test_pooled_target_rows_do_not_change_when_the_future_changes() -> None:
    """Every weekly decision labelled <= cut is identical after corrupting rows after the cut."""
    dy = _dy()
    dy.index = pd.Index(dy.index.date)
    base = M.pooled_target(dy, 63)
    cut = dy.index[250]
    bad = dy.copy()
    bad.loc[[d > cut for d in bad.index]] = 99.0
    other = M.pooled_target(bad, 63)
    keep = [d for d in base.index if d <= cut]
    pd.testing.assert_frame_equal(base.loc[keep], other.loc[keep])


def test_lookback_sign_known_answer_and_steepener_legs() -> None:
    """A curve that steepened 1 bp a day -> +1; steepener = long short tenor, short long tenor."""
    n = 130
    idx = pd.Index([d.date() for d in pd.bdate_range("2013-01-07", periods=n)])
    rng = np.random.default_rng(3)
    dy = pd.DataFrame(rng.normal(0, 0.1, size=(n, 4)), index=idx, columns=list(M.CURVE_ROOTS))
    dy["ZB"] += 1.0  # ZN/ZB steepens 1 bp a day
    dy["ZT"] -= 1.0  # ZT/ZF and ZT/ZN steepen 1 bp a day
    st = M.curve_state(dy, 63)
    assert math.isnan(st["sign_ZNZB"].iloc[61])
    last = st.iloc[-1]
    assert last["sign_ZNZB"] == 1.0
    assert last["sign_ZTZF"] == 1.0
    assert last["sign_ZTZN"] == 1.0
    tgt = M.pooled_target(dy, 63)
    row = tgt.iloc[-1]
    assert row["ZNZB_ZN"] > 0
    assert row["ZNZB_ZB"] == -row["ZNZB_ZN"]
    assert row["ZTZF_ZT"] > 0
    assert row["ZTZF_ZF"] < 0


def test_lookback_sum_counts_missing_changes_as_zero() -> None:
    """A roll-gap NaN contributes zero to the 63-session change and is excluded from sigma."""
    n = 70
    idx = pd.Index([d.date() for d in pd.bdate_range("2014-03-03", periods=n)])
    dy = pd.DataFrame(0.0, index=idx, columns=list(M.CURVE_ROOTS))
    dy["ZF"] = np.r_[np.full(n - 1, 0.5), 2.0]  # ZT/ZF spread change +0.5, last +2
    dy.iloc[n - 5, dy.columns.get_loc("ZF")] = np.nan
    filled, strict = M.spread_frames(dy)
    assert filled["ZTZF"].iloc[n - 5] == 0.0
    assert math.isnan(strict["ZTZF"].iloc[n - 5])
    st = M.curve_state(dy, 63)
    assert st.iloc[-1]["sign_ZTZF"] == 1.0
    assert st.iloc[-1]["sign_ZNZB"] == 0.0  # unchanged curve -> flat


def test_equal_risk_units_known_answer() -> None:
    """Units are inverse to sigma and average 1: sigmas 1, 2, 4, 4 -> 2, 1, 0.5, 0.5."""
    names = [f"{s}{lg}" for s, lg in M.CURVES]
    row = {f"sign_{c}": 1.0 for c in names} | {
        f"sigma_{c}": s for c, s in zip(names, [1.0, 2.0, 4.0, 4.0], strict=True)
    }
    u = M.curve_units(pd.DataFrame([row]))
    np.testing.assert_allclose(u.iloc[0].to_numpy(), [2.0, 1.0, 0.5, 0.5])
    np.testing.assert_allclose(
        u.iloc[0].to_numpy() * np.array([1.0, 2.0, 4.0, 4.0]), 2.0
    )  # equal ex-ante risk


def test_units_flat_when_any_curve_is_undefined() -> None:
    """A NaN sigma or sign on one curve keeps the whole book flat (R11)."""
    names = [f"{s}{lg}" for s, lg in M.CURVES]
    row = {f"sign_{c}": 1.0 for c in names} | {f"sigma_{c}": 2.0 for c in names}
    row["sigma_ZNZB"] = math.nan
    u = M.curve_units(pd.DataFrame([row]))
    assert (u.to_numpy() == 0.0).all()


def test_sigma_uses_the_60_sessions_ending_at_t() -> None:
    """Sigma at t = sample sd (ddof 1) of the last 60 spread changes, t included."""
    dy = _dy(200)
    st = M.curve_state(dy, 63)
    _, strict = M.spread_frames(dy)
    t = 150
    want = float(np.std(strict["ZFZN"].to_numpy()[t - 59 : t + 1], ddof=1))
    assert st["sigma_ZFZN"].iloc[t] == pytest.approx(want)


def test_rebalance_on_friday_or_last_session_of_week() -> None:
    """Fridays; Good Friday 2014-04-18 -> Thursday; label = the session before."""
    cal = _sessions("2014-04-07", "2014-04-25", drop=("2014-04-18",))
    pairs = M.rebalance_labels(cal)
    assert pairs == [
        (date(2014, 4, 10), date(2014, 4, 11)),
        (date(2014, 4, 16), date(2014, 4, 17)),
        (date(2014, 4, 24), date(2014, 4, 25)),
    ]


def test_curve_runs_side_split_sums_to_total() -> None:
    """Steepener + flattener net equals the curve's total net; runs count sign changes."""
    units = np.array([0.0, 1.0, 1.0, -0.5, -0.5, 0.0])
    names = ("ZTZF_ZT", "ZTZF_ZF")
    daily = pd.DataFrame(
        {
            f"units_{names[0]}": units,
            f"units_{names[1]}": -units,
            f"gross_bp_{names[0]}": [0.0, 0.0, 1.0, 2.0, -1.0, 0.5],
            f"gross_bp_{names[1]}": [0.0, 0.0, 0.5, 0.0, 0.0, 0.0],
            f"cost_bp_{names[0]}": [0.0, 0.1, 0.0, 0.15, 0.0, 0.05],
            f"cost_bp_{names[1]}": [0.0, 0.1, 0.0, 0.15, 0.0, 0.05],
        }
    )
    r = M.curve_runs(daily, ("ZT", "ZF"))
    assert r["runs"] == 2
    total = r["net_by_side_bp"]["steepener"] + r["net_by_side_bp"]["flattener"]
    assert total == pytest.approx(r["net_sum_bp"])
    assert r["gross_by_side_bp"]["steepener"] == pytest.approx(3.5)
    assert r["gross_by_side_bp"]["flattener"] == pytest.approx(-0.5)


def test_holm_known_answer() -> None:
    """Holm: p (0.01, 0.04, 0.03) -> (0.03, 0.06, 0.06)."""
    out = M.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert out == pytest.approx({"a": 0.03, "b": 0.06, "c": 0.06})
