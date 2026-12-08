"""Known-answer tests of the L0 batch-26 screen (SBREG-1, EVRP-1, CTACRD-1 proxy).

Run: ``uv run --locked pytest research/signals/L0/claude/b26 -q``. Synthetic data only: each test
fixes an input's timing (which mark a decision executes at, which input it may use, how long it is
held) or the sign of a signal.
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
from ustalpha.screen import treasury
from ustalpha.screen.engine import LegMarks, execution_index, simulate


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b26.py")
    spec = importlib.util.spec_from_file_location("l0b26_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


S = _load()
NY = "America/New_York"


def _sessions(n: int, start: date = date(2015, 3, 2)) -> list[date]:
    return [d.date() for d in pd.bdate_range(start, periods=n)]


def _ny(ts: str) -> pd.Timestamp:
    return pd.Timestamp(ts, tz=NY).tz_convert("UTC")


def _cal(days: list[date]) -> object:
    return S.Calendar(mark_times=S.ny_at(days), session_dates=tuple(days))


def _held(target: pd.DataFrame, marks: pd.DatetimeIndex, leg: str) -> np.ndarray:
    """Units held after each mark (the engine's rule: first mark strictly after a decision)."""
    m_ns = marks.as_unit("ns").asi8
    pos = np.zeros(len(marks))
    t_ns = pd.DatetimeIndex(target.index).as_unit("ns").asi8
    k = np.searchsorted(m_ns, t_ns, side="right")
    for kk, v in zip(k, target[leg].to_numpy(), strict=True):
        if kk < len(marks):
            pos[kk:] = v
    return pos


# ------------------------------------------------------------------ decision clock (R2, R3)


def test_friday_decision_executes_at_that_fridays_mark() -> None:
    """Friday decision executes at that Friday's mark."""
    days = _sessions(15)  # Monday 2015-03-02 onwards
    cal = _cal(days)
    dec = S.decision_days(cal, S.FRIDAY)
    assert [d.weekday() for d in dec["session"]] == [4, 4, 4]
    k = execution_index(
        cal.mark_times.as_unit("ns").asi8,
        pd.DatetimeIndex(dec["decision_at"]).as_unit("ns").asi8,
    )
    assert [days[int(i)] for i in k] == list(dec["session"])


def test_monday_decision_skips_a_holiday_monday() -> None:
    """A Monday without a mark makes no decision (R2)."""
    days = [d for d in _sessions(15) if d != date(2015, 3, 9)]
    dec = S.decision_days(_cal(days), S.MONDAY)
    assert list(dec["session"]) == [date(2015, 3, 2), date(2015, 3, 16)]


def test_asof_uses_previous_session_published_before_the_mark() -> None:
    """Thursday's ES settlement (19:08) is used Friday; a late one falls back to Wednesday."""
    dates = [date(2015, 3, 4), date(2015, 3, 5), date(2015, 3, 6)]  # Wed, Thu, Fri
    on_time = pd.Series([_ny("2015-03-04 19:08"), _ny("2015-03-05 19:08"), _ny("2015-03-06 19:08")])
    dec = pd.DataFrame({"session": [date(2015, 3, 6)], "decision_at": [_ny("2015-03-06 14:59:59")]})
    assert S.asof_positions(dates, on_time, dec).tolist() == [1]
    late = pd.Series([_ny("2015-03-04 19:08"), _ny("2015-03-06 15:30"), _ny("2015-03-06 19:08")])
    assert S.asof_positions(dates, late, dec).tolist() == [0]
    # A same-day row is never used even if its timestamp were early (date < session).
    early = pd.Series([_ny("2015-03-04 19:08"), _ny("2015-03-05 19:08"), _ny("2015-03-06 09:00")])
    assert S.asof_positions(dates, early, dec).tolist() == [1]


def test_cot_release_friday_1530_is_used_monday_not_friday() -> None:
    """A Tuesday report released Friday 15:30 enters Monday's decision, not Friday's."""
    reports = [date(2015, 3, 3), date(2015, 3, 10)]  # Tuesdays
    avail = pd.Series([_ny("2015-03-06 15:30"), _ny("2015-03-13 15:30")])
    dec = pd.DataFrame(
        {
            "session": [date(2015, 3, 6), date(2015, 3, 9), date(2015, 3, 16)],
            "decision_at": [
                _ny("2015-03-06 14:59:59"),
                _ny("2015-03-09 14:59:59"),
                _ny("2015-03-16 14:59:59"),
            ],
        }
    )
    assert S.asof_positions(reports, avail, dec).tolist() == [-1, 0, 1]
    # Delayed to Monday 15:30 (holiday week): Monday's decision still uses the older report.
    delayed = pd.Series([_ny("2015-03-06 15:30"), _ny("2015-03-16 15:30")])
    assert S.asof_positions(reports, delayed, dec).tolist() == [-1, 0, 0]


def test_vix_close_is_known_at_midnight() -> None:
    """VIX close of Thursday is public at 24:00 New York Thursday (before Friday's mark)."""
    t = S.end_of_day([date(2015, 3, 5)])[0]
    assert t == _ny("2015-03-06 00:00")
    assert t < _ny("2015-03-06 14:59:59")


# ------------------------------------------------------------------ hold clock (R4)


def test_hold_target_holds_n_sessions_from_the_decision_mark() -> None:
    """A Friday trigger is held after marks k..k+N-1 and closed at k+N."""
    days = _sessions(20)
    cal = _cal(days)
    at = cal.mark_times[4] - pd.Timedelta(seconds=1)  # Friday 2015-03-06
    tgt = S.hold_target(pd.DataFrame({"ZN": [-1.0]}, index=[at]), 10, cal.mark_times, days)
    held = _held(tgt, cal.mark_times, "ZN")
    assert held.tolist() == [0] * 4 + [-1] * 10 + [0] * 6


def test_retrigger_restarts_hold_and_latest_side_wins() -> None:
    """A second trigger restarts the hold; an opposite trigger flips."""
    days = _sessions(20)
    cal = _cal(days)
    t1 = cal.mark_times[0] - pd.Timedelta(seconds=1)
    t2 = cal.mark_times[5] - pd.Timedelta(seconds=1)
    trig = pd.DataFrame({"ZN": [1.0, -1.0]}, index=[t1, t2])
    held = _held(S.hold_target(trig, 10, cal.mark_times, days), cal.mark_times, "ZN")
    assert held.tolist() == [1] * 5 + [-1] * 10 + [0] * 5


def test_engine_books_n_returns_with_the_right_sign() -> None:
    """Through the harness: short 10 sessions on a falling-price leg earns +10 x the move."""
    days = _sessions(25, start=date(2015, 3, 2))
    marks = S.ny_at(days)
    lm = LegMarks(
        session_date=tuple(days),
        mark_ns=marks.as_unit("ns").asi8,
        long_ret_bp=np.full(len(days), -1.0),  # long loses 1 bp a session
        roll_fraction=np.zeros(len(days)),
        order_cost_bp=np.zeros(len(days)),
    )
    at = marks[4] - pd.Timedelta(seconds=1)
    tgt = S.hold_target(pd.DataFrame({"ZN": [-1.0]}, index=[at]), 10, marks, days)
    sim = simulate(tgt, {"ZN": treasury("ZN")}, sample="development", marks={"ZN": lm})
    assert sim.daily["gross_bp"].sum() == pytest.approx(10.0)
    assert len(sim.trades) == 1
    assert int(sim.trades["direction"].iloc[0]) == -1
    assert int(sim.trades["sessions"].iloc[0]) == 10


# ------------------------------------------------------------------ SBREG-1 (R10)


def test_sbreg_side_signs() -> None:
    """Positive rho follows ES; negative rho fades it; small z or rho band is flat."""
    z = np.array([1.5, 1.5, -1.2, -1.2, 0.9, 1.0, 2.0, np.nan])
    rho = np.array([0.5, -0.5, 0.3, -0.3, 0.9, 0.2, -0.2, 0.9])
    assert S.sbreg_side(z, rho).tolist() == [1, -1, -1, 1, 0, 0, 0, 0]


def test_sbreg_features_known_answer() -> None:
    """Known z = 10-day sum / (252-day sd x sqrt 10); rho = 1 when ZN moves with ES."""
    rng = np.random.default_rng(1)
    idx = pd.Index(_sessions(300))
    es = pd.Series(rng.normal(0, 0.01, 300), index=idx)
    zn = 0.1 * es + 0.0
    f = S.sbreg_features(es, zn)
    last = f.iloc[-1]
    expect = es.iloc[-10:].sum() / (es.iloc[-252:].std(ddof=1) * math.sqrt(10))
    assert last["z"] == pytest.approx(expect)
    assert last["rho"] == pytest.approx(1.0)
    assert f["z"].iloc[:251].isna().all()
    assert f["rho"].iloc[:62].isna().all()


def test_sbreg_features_causal() -> None:
    """SBREG features at t use rows up to t only."""
    rng = np.random.default_rng(2)
    t = pd.DatetimeIndex(pd.bdate_range("2014-01-01", periods=400))
    data = pd.DataFrame({"es": rng.normal(0, 0.01, 400), "zn": rng.normal(0, 0.003, 400)}, index=t)
    assert_causal(lambda d: S.sbreg_features(d["es"], d["zn"]), data)


# ------------------------------------------------------------------ EVRP-1 (R11)


def test_evrp_daily_known_answer() -> None:
    """Constant 1% daily moves: RV = 252 x 1e-4; VIX 20 -> 0.04; EVRP = 0.04 - 0.0252."""
    idx = pd.Index(_sessions(30))
    es = pd.Series(np.where(np.arange(30) % 2 == 0, 0.01, -0.01), index=idx)
    vix = pd.Series(20.0, index=idx)
    ev = S.evrp_daily(vix, es)
    assert ev.iloc[:20].isna().all()
    assert ev.iloc[-1] == pytest.approx(0.04 - 0.0252)


def test_evrp_daily_causal() -> None:
    """EVRP at t uses VIX and ES returns up to t only."""
    rng = np.random.default_rng(3)
    t = pd.DatetimeIndex(pd.bdate_range("2014-01-01", periods=120))
    data = pd.DataFrame({"vix": rng.uniform(10, 40, 120), "es": rng.normal(0, 0.01, 120)}, index=t)
    assert_causal(lambda d: S.evrp_daily(d["vix"], d["es"]), data)


def test_evrp_sides_and_legs() -> None:
    """High premium: long ZB (H1) and the flattener ZB +1 / ZT -1 (S1); low: the mirror."""
    side = S.evrp_side(np.array([1.0, 0.99, -1.0, np.nan]))
    assert side.tolist() == [1, 0, -1, 0]
    at = pd.DatetimeIndex([_ny(f"2015-03-0{d} 14:59:59") for d in (2, 3, 4, 5)])
    h1 = S.evrp_triggers(side, at, flattener=False)
    s1 = S.evrp_triggers(side, at, flattener=True)
    assert list(h1.columns) == ["ZB"]
    assert h1["ZB"].tolist() == [1, -1]
    assert s1[["ZB", "ZT"]].to_numpy().tolist() == [[1, -1], [-1, 1]]


def test_rolling_z_includes_current_row() -> None:
    """Last z value over a window that includes it."""
    x = pd.Series([1.0, 2.0, 3.0, 4.0, 10.0])
    z = S.rolling_z(x, 5)
    w = np.array([1.0, 2.0, 3.0, 4.0, 10.0])
    assert z.iloc[-1] == pytest.approx((10 - w.mean()) / w.std(ddof=1))
    assert z.iloc[:4].isna().all()


# ------------------------------------------------------------------ CTACRD-1 (R12)


def test_trend_score_and_vol_rule() -> None:
    """Steady rises give S = +3; a volatile tail makes vol10 exceed its 63-session median."""
    n = 200
    ret = np.full(n, 0.001)
    ret[-10:] = [0.01, -0.005, 0.01, -0.005, 0.01, -0.005, 0.01, -0.005, 0.01, 0.0]
    f = S.trend_vol_features(pd.Series(ret, index=pd.Index(_sessions(n))))
    assert f["S"].iloc[-1] == 3
    assert f["vol10"].iloc[-1] > f["vol_med"].iloc[-1]
    assert f["S"].iloc[:125].isna().all()


def test_trend_vol_features_causal() -> None:
    """CTACRD ZN features at t use returns up to t only."""
    rng = np.random.default_rng(4)
    t = pd.DatetimeIndex(pd.bdate_range("2014-01-01", periods=300))
    data = pd.DataFrame({"r": rng.normal(0, 0.003, 300)}, index=t)
    assert_causal(lambda d: S.trend_vol_features(d["r"]), data)


def test_ctacrd_side_fades_crowded_trend() -> None:
    """Crowded long uptrend in high vol -> short ZN; mirror -> long; otherwise flat."""
    score = np.array([3, 3, 3, -3, -3, 2])
    zc = np.array([1.6, 1.4, 2.0, -1.5, -2.0, 2.0])
    vol = np.array([2.0, 2.0, 1.0, 2.0, 2.0, 2.0])
    med = np.ones(6)
    assert S.ctacrd_side(score, zc, vol, med).tolist() == [-1, 0, 0, 1, 1, 0]


# ------------------------------------------------------------------ statistics helpers


def test_ex_best5_and_holm() -> None:
    """Mean without the five best days; Holm over two p-values."""
    net = pd.Series([10.0, 9.0, 8.0, 7.0, 6.0, -1.0, 1.0])
    assert S.ex_best5(net) == pytest.approx(0.0)
    adj = S.holm({"a": 0.01, "b": 0.04, "c": math.nan})
    assert adj["a"] == pytest.approx(0.02)
    assert adj["b"] == pytest.approx(0.04)
    assert math.isnan(adj["c"])
