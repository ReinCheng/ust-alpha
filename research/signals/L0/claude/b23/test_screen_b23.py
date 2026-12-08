"""Known-answer tests of the L0 batch-23 screen, card MINUTES-1 (Claude).

Run: ``uv run --locked pytest research/signals/L0/claude/b23 -q``. Synthetic prices only: the
minutes calendar (read from the repository's config) mapped onto marked sessions, the hold clock
through the harness engine, the coincident-event flags and the statistics helpers.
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
from ustalpha.screen.engine import LegMarks, simulate, treasury


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b23.py")
    spec = importlib.util.spec_from_file_location("l0b23_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _sessions(start: str, end: str, drop: tuple[str, ...] = ()) -> list[date]:
    """Weekdays minus ``drop`` (synthetic marked calendar)."""
    gone = {pd.Timestamp(d).date() for d in drop}
    return [d.date() for d in pd.bdate_range(start, end) if d.date() not in gone]


# ---------------------------------------------------------------- the minutes calendar


def test_minutes_calendar_counts_and_known_dates() -> None:
    """R1: the config's minutes days; 68 in development and 32 in validation."""
    days = M.minutes_days()
    dev = [d for d in days if date(2010, 6, 7) <= d <= date(2018, 12, 31)]
    val = [d for d in days if date(2019, 1, 1) <= d <= date(2022, 12, 31)]
    assert len(dev) == 68
    assert len(val) == 32
    assert date(2010, 4, 6) in days  # minutes of the March 16, 2010 meeting
    assert date(2010, 2, 17) in days
    assert all(d.weekday() < 5 for d in days)
    statements = set(M.statement_days())
    assert not statements & set(days)  # minutes never fall on a statement day


def test_minutes_day_maps_to_the_session_before_and_itself() -> None:
    """R1-R2: H1 = (last marked session before D, D); S1 = (D, next marked session)."""
    cal = _sessions("2017-06-01", "2017-08-31", drop=("2017-07-04",))
    d = date(2017, 7, 5)  # minutes of the June 2017 meeting, the day after Independence Day
    h1 = dict(M.event_intervals(cal, [d], before=1, after=0))
    s1 = dict(M.event_intervals(cal, [d], before=0, after=1))
    assert h1[d] == (date(2017, 7, 3), date(2017, 7, 5))  # July 4 has no mark
    assert s1[d] == (date(2017, 7, 5), date(2017, 7, 6))


def test_unmarked_minutes_day_holds_to_the_next_mark() -> None:
    """R1 (PROCESS 2b C1): a release day without a mark spans it to the next marked session."""
    cal = _sessions("2017-06-01", "2017-08-31", drop=("2017-07-05",))
    d = date(2017, 7, 5)
    assert dict(M.event_intervals(cal, [d], before=1, after=0))[d] == (
        date(2017, 7, 4),
        date(2017, 7, 6),
    )
    assert dict(M.event_intervals(cal, [d], before=0, after=1))[d] == (
        date(2017, 7, 6),
        date(2017, 7, 7),
    )


def test_events_outside_the_calendar_are_dropped() -> None:
    """R4: entry before the first session or exit after the last one -> no hold."""
    cal = _sessions("2018-11-01", "2018-11-30")
    first, last = cal[0], cal[-1]
    assert M.event_intervals(cal, [first], before=1, after=0) == []
    assert M.event_intervals(cal, [last], before=0, after=1) == []
    assert M.event_intervals(cal, [date(2018, 12, 19)], before=1, after=0) == []
    assert M.event_intervals(cal, [date(2018, 10, 17)], before=0, after=1) == []  # before cal
    assert len(M.event_intervals(cal, [last], before=1, after=0)) == 1
    with pytest.raises(ValueError, match="at least one return"):
        M.event_intervals(cal, [last], before=0, after=0)


def test_real_minutes_days_map_onto_a_weekday_calendar() -> None:
    """Every minutes day 2010-2022 on a full weekday calendar is its own anchor."""
    cal = _sessions("2010-06-07", "2022-12-31")
    days = [d for d in M.minutes_days() if date(2010, 6, 7) < d <= date(2022, 12, 30)]
    iv = dict(M.event_intervals(cal, days, before=1, after=0))
    assert len(iv) == len(days)
    for d, (entry, exit_) in iv.items():
        assert exit_ == d
        assert cal.index(exit_) - cal.index(entry) == 1


# ---------------------------------------------------------------- the hold clock


def test_target_labels_put_the_long_after_the_entry_mark() -> None:
    """R3: H1 held after the D-1 mark only = label D-2 at +1, label D-1 at 0."""
    cal = _sessions("2017-06-01", "2017-08-31")
    d = date(2017, 7, 5)
    tgt = M.event_target(cal, [d], "ZN", before=1, after=0)["ZN"]
    assert tgt.loc[date(2017, 7, 3)] == 1.0  # executes at the 07-04 mark (D-1)
    assert tgt.loc[date(2017, 7, 4)] == 0.0  # executes at the 07-05 mark (D): flat
    assert (tgt != 0).sum() == 1
    s1 = M.event_target(cal, [d], "ZN", before=0, after=1)["ZN"]
    assert s1.loc[date(2017, 7, 4)] == 1.0  # executes at D's mark
    assert (s1 != 0).sum() == 1


def _legmarks(cal: list[date], ret: np.ndarray, cost: float = 0.1) -> LegMarks:
    at = pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(hours=15) for d in cal]).tz_localize(
        "America/New_York"
    )
    n = len(cal)
    return LegMarks(
        session_date=tuple(cal),
        mark_ns=np.asarray(at.tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64),
        long_ret_bp=ret,
        roll_fraction=np.zeros(n),
        order_cost_bp=np.full(n, cost),
    )


@pytest.mark.parametrize(("before", "after"), [(1, 0), (0, 1)])
def test_engine_books_exactly_the_return_into_the_exit(before: int, after: int) -> None:
    """Through the harness: one session held, gross = the return into the exit, 2 orders."""
    cal = _sessions("2017-01-02", "2017-12-29", drop=("2017-07-04",))
    days = [d for d in M.minutes_days() if date(2017, 1, 3) <= d <= date(2017, 12, 28)]
    ret = np.arange(len(cal), dtype=float)  # return into session i = i bp
    sim = simulate(
        M.event_target(cal, days, "ZN", before=before, after=after),
        {"ZN": treasury("ZN")},
        sample="development",
        marks={"ZN": _legmarks(cal, ret)},
    )
    tr = sim.trades
    iv = M.event_intervals(cal, days, before=before, after=after)
    assert len(tr) == len(days) == 8
    assert list(tr["entry"]) == [e for _, (e, _) in iv]
    assert list(tr["exit"]) == [x for _, (_, x) in iv]
    assert (tr["sessions"] == 1).all()
    assert np.allclose(tr["gross_bp"], [float(cal.index(x)) for _, (_, x) in iv])
    assert np.allclose(tr["cost_bp"], 2 * 0.1)
    assert (tr["direction"] == 1).all()
    assert int(sim.daily["active"].sum()) == len(days)


def test_target_is_causal_in_prices() -> None:
    """The target depends on the calendar only, never on a price."""
    cal = _sessions("2017-01-02", "2017-12-29")
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d in cal])
    days = M.minutes_days()

    def fn(d: pd.DataFrame) -> pd.Series:
        sub = [t.date() for t in d.index]
        held = M.held_from_intervals(
            cal, [x for _, x in M.event_intervals(cal, days, before=1, after=0)]
        )
        return pd.Series(held.reindex(pd.Index(sub)).to_numpy(dtype=float), index=d.index)

    data = pd.DataFrame({"p": np.random.default_rng(3).normal(size=len(cal))}, index=idx)
    assert_causal(fn, data)


# ---------------------------------------------------------------- diagnostics


def test_coincidence_flags_within_two_sessions() -> None:
    """R6: distances count marked sessions; an event on an unmarked day maps forward."""
    cal = _sessions("2017-06-01", "2017-07-31", drop=("2017-07-04",))
    d = date(2017, 7, 5)  # anchor index i
    events = {
        "payrolls": (date(2017, 7, 7),),  # +2 sessions -> flagged
        "cpi": (date(2017, 7, 10),),  # +3 -> not flagged
        "fomc": (date(2017, 7, 4),),  # unmarked -> maps to 07-05, distance 0
        "month_end": (date(2017, 6, 29),),  # 06-29, 06-30, 07-03, 07-05: -3 -> not flagged
    }
    f = M.coincidence(cal, [d], events).set_index("day").loc[d]
    assert bool(f["payrolls"])
    assert not bool(f["cpi"])
    assert bool(f["fomc"])
    assert not bool(f["month_end"])
    assert bool(f["coincident"])
    alone = M.coincidence(cal, [d], {"cpi": (date(2017, 7, 10),)}).set_index("day").loc[d]
    assert not bool(alone["coincident"])
    assert M.month_ends(cal)[:2] == [date(2017, 6, 30), date(2017, 7, 31)]


def test_coincident_split_and_holm() -> None:
    """Split of per-trade statistics by flag; Holm step-down."""
    days = [date(2017, 1, 4), date(2017, 2, 22), date(2017, 4, 5)]
    entries = [date(2017, 1, 3), date(2017, 2, 21), date(2017, 4, 4)]
    trades = pd.DataFrame(
        {"entry": entries, "gross_bp": [1.0, 2.0, 3.0], "net_bp": [0.9, 1.9, 2.9]}
    )
    flags = pd.DataFrame(
        {"day": days, "anchor": days, "cpi": [True, False, False], "fomc": [False, False, True]}
    ).assign(coincident=[True, False, True])
    out = M.coincident_split(trades, dict(zip(entries, days, strict=True)), flags)
    assert out["coincident"]["trades"] == 2
    assert out["coincident"]["net_per_trade_bp"] == pytest.approx(1.9)
    assert out["isolated"]["net_per_trade_bp"] == pytest.approx(1.9)
    assert out["near_cpi"]["trades"] == 1
    adj = M.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": math.nan})
    assert adj["a"] == pytest.approx(0.03)
    assert adj["c"] == pytest.approx(0.06)
    assert adj["b"] == pytest.approx(0.06)
    assert math.isnan(adj["d"])


def test_corr_full_counts_joint_sessions() -> None:
    """Disjoint sleeves: zero joint sessions, correlation defined on the full sample."""
    days = pd.Index(_sessions("2016-01-04", "2017-12-29"))
    a = pd.Series(np.where(np.arange(len(days)) % 2 == 0, 1.0, 0.0), index=days)
    b = pd.Series(np.where(np.arange(len(days)) % 2 == 1, 0.5, 0.0), index=days)
    out = M.corr_full(a, b)
    assert out["joint_nonzero_sessions"] == 0
    assert out["corr"] == pytest.approx(-1.0)
    assert math.isnan(out["corr_joint"])
    assert M.welch_t(np.array([1.0, 2.0, 3.0]), np.array([1.0, 2.0, 3.0])) == pytest.approx(0.0)
