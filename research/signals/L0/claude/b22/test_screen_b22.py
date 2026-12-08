"""Known-answer tests of the L0 batch-22 screen, card EOMREV-1 (Claude).

Run: ``uv run --locked pytest research/signals/L0/claude/b22 -q``. Synthetic data only: the ME
calendar (holiday and vendor-gap month-ends), the hold clock through the harness engine, and the
diagnostics.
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
    path = Path(__file__).with_name("screen_b22.py")
    spec = importlib.util.spec_from_file_location("l0b22_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
HOL = M.federal_holidays(date(2010, 1, 1), date(2022, 12, 31))
# CME marks Columbus Day and Veterans Day; other federal holidays have no session
NO_MARK = frozenset(d for d in HOL if not (d.month == 10 or (d.month == 11 and d.day <= 12)))
# sessions without a 15:00 mark seen in the real calendar (early closes, Good Friday, vendor gaps)
EXTRA_NO_MARK = (
    "2010-12-31", "2013-03-29", "2013-11-29", "2014-11-28", "2018-03-30",
    "2019-11-29", "2020-02-27", "2020-02-28", "2020-06-30",
)  # fmt: skip


def _sessions(start: str, end: str, drop: tuple[str, ...] = EXTRA_NO_MARK) -> list[date]:
    """Weekdays without a holiday closure, minus ``drop`` (synthetic marked calendar)."""
    gone = {pd.Timestamp(d).date() for d in drop}
    days = [d.date() for d in pd.bdate_range(start, end)]
    return [d for d in days if d not in NO_MARK and d not in gone]


# ---------------------------------------------------------------- the ME calendar


@pytest.mark.parametrize(
    ("month", "me"),
    [
        ((2017, 8), date(2017, 8, 31)),  # ordinary Thursday
        ((2016, 4), date(2016, 4, 29)),  # month ends on a Saturday -> Friday
        ((2021, 5), date(2021, 5, 28)),  # Memorial Day on the 31st
        ((2018, 3), date(2018, 3, 29)),  # Good Friday on the 30th, 31st a Saturday
        ((2013, 3), date(2013, 3, 28)),  # Good Friday on the 29th
        ((2013, 11), date(2013, 11, 27)),  # Thanksgiving 28th, early close 29th
        ((2010, 12), date(2010, 12, 30)),  # New Year's Day observed on Friday the 31st
        ((2020, 2), date(2020, 2, 26)),  # vendor gap on the 27th and 28th
        ((2020, 6), date(2020, 6, 29)),  # vendor gap on the 30th
        ((2022, 12), date(2022, 12, 30)),  # New Year's Day 2023 observed on Monday the 2nd
    ],
)
def test_month_end_is_the_last_marked_session(month: tuple[int, int], me: date) -> None:
    """R1-R2: ME = last marked session of the calendar month."""
    cal = _sessions("2010-01-01", "2022-12-31")
    ends = {(d.year, d.month): d for d in M.month_ends(cal)}
    assert ends[month] == me
    assert len(ends) == 156


def test_unclean_months_flag_only_unmarked_business_month_ends() -> None:
    """R2 diagnostic: Memorial Day and New Year's Eve 2010 are holidays, so not flagged."""
    cal = _sessions("2010-01-01", "2022-12-31")
    flagged = set(M.unclean_months(cal))
    expected = {
        date(2013, 3, 28), date(2013, 11, 27), date(2014, 11, 26), date(2018, 3, 29),
        date(2019, 11, 27), date(2020, 2, 26), date(2020, 6, 29),
    }  # fmt: skip
    assert flagged == expected
    assert M.last_business_weekday(2021, 5, HOL) == date(2021, 5, 28)
    assert M.last_business_weekday(2010, 12, HOL) == date(2010, 12, 30)
    marked_eve = sorted({*cal, date(2021, 12, 31)})  # a marked session on an observed holiday
    assert date(2021, 12, 31) not in M.unclean_months(marked_eve)


# ---------------------------------------------------------------- the hold clock


def test_intervals_count_marked_sessions_and_skip_holidays() -> None:
    """ME+2 counts marked sessions: Labor Day 2017-09-04 has no mark."""
    cal = _sessions("2017-08-01", "2017-10-31")
    iv = dict(M.reversal_intervals(cal, 2))
    assert iv[date(2017, 8, 31)] == date(2017, 9, 5)
    assert iv[date(2017, 9, 29)] == date(2017, 10, 3)
    assert dict(M.reversal_intervals(cal, 1))[date(2017, 8, 31)] == date(2017, 9, 1)


def test_month_whose_exit_is_outside_the_calendar_is_dropped() -> None:
    """R5: the window's last month (exit after the window) has no interval."""
    cal = _sessions("2018-10-01", "2018-12-31")
    iv = M.reversal_intervals(cal, 2)
    assert [me for me, _ in iv] == [date(2018, 10, 31), date(2018, 11, 30)]
    one_after = [*cal, date(2019, 1, 2)]  # one session after ME: hold 2 still impossible
    assert [me for me, _ in M.reversal_intervals(one_after, 2)][-1] == date(2018, 11, 30)
    assert [me for me, _ in M.reversal_intervals(one_after, 1)][-1] == date(2018, 12, 31)
    with pytest.raises(ValueError, match="hold"):
        M.reversal_intervals(cal, 0)


def test_target_labels_put_the_short_after_the_me_mark() -> None:
    """R3: held after ME and ME+1 marks = labels ME-1 and ME at -1, label ME+1 at 0."""
    cal = _sessions("2017-08-01", "2017-09-30")
    tgt = M.reversal_target(cal, 2, "ZF")["ZF"]
    assert tgt.loc[date(2017, 8, 30)] == -1.0  # executes at the 08-31 (ME) mark
    assert tgt.loc[date(2017, 8, 31)] == -1.0  # executes at the 09-01 mark
    assert tgt.loc[date(2017, 9, 1)] == 0.0  # executes at 09-05 (ME+2): flat
    assert tgt.loc[date(2017, 8, 29)] == 0.0
    assert (tgt != 0).sum() == 2  # August only; September's exit is past the calendar


def _legmarks(cal: list[date], ret: float = 1.0, cost: float = 0.1) -> LegMarks:
    at = pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(hours=15) for d in cal]).tz_localize(
        "America/New_York"
    )
    n = len(cal)
    return LegMarks(
        session_date=tuple(cal),
        mark_ns=np.asarray(at.tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64),
        long_ret_bp=np.full(n, ret),
        roll_fraction=np.zeros(n),
        order_cost_bp=np.full(n, cost),
    )


@pytest.mark.parametrize(("hold", "exits"), [(2, ["2017-09-05", "2017-10-03"]), (1, None)])
def test_engine_books_exactly_the_returns_into_me1_and_me2(
    hold: int, exits: list[str] | None
) -> None:
    """Through the harness: entry at ME, exit at ME+hold, gross = -hold x return, 2 orders."""
    cal = _sessions("2017-07-03", "2017-11-30")
    lm = _legmarks(cal)
    sim = simulate(
        M.reversal_target(cal, hold, "ZF"), {"ZF": treasury("ZF")}, sample="development",
        marks={"ZF": lm},
    )  # fmt: skip
    tr = sim.trades
    mes = [me for me, _ in M.reversal_intervals(cal, hold)]
    assert list(tr["entry"]) == mes
    assert (tr["sessions"] == hold).all()
    assert np.allclose(tr["gross_bp"], -hold * 1.0)
    assert np.allclose(tr["cost_bp"], 2 * 0.1)
    assert (tr["direction"] == -1).all()
    if exits is not None:
        assert [d.isoformat() for d in tr["exit"]][1:3] == exits
    active = sim.daily.index[sim.daily["active"]]
    expected = {e for me, x in M.reversal_intervals(cal, hold) for e in cal if me < e <= x}
    assert set(active) == expected


# ---------------------------------------------------------------- diagnostics


def test_eom_move_sums_the_three_returns_into_me_and_is_causal() -> None:
    """R7: move at ME = r(ME-2) + r(ME-1) + r(ME); the value at ME uses nothing after ME."""
    cal = _sessions("2017-01-02", "2017-12-29")
    ret = pd.Series(np.arange(len(cal), dtype=float), index=pd.Index(cal))
    mv = M.eom_moves(ret, cal)
    i = cal.index(date(2017, 8, 31))
    assert mv.loc[date(2017, 8, 31)] == pytest.approx(3 * i - 3)
    idx = pd.DatetimeIndex([pd.Timestamp(d) for d in cal])

    def fn(d: pd.DataFrame) -> pd.Series:
        days = [t.date() for t in d.index]
        r = pd.Series(d["r"].to_numpy(dtype=float), index=pd.Index(days))
        out = M.eom_moves(r, cal).reindex(pd.Index(days))  # the calendar is known in advance
        return pd.Series(out.to_numpy(dtype=float), index=d.index)

    data = pd.DataFrame({"r": np.random.default_rng(1).normal(size=len(cal))}, index=idx)
    assert_causal(fn, data)


def test_reversal_vs_move_recovers_a_known_slope() -> None:
    """OLS slope and HC1 t on synthetic months: reversal = 0.5 x move + noise."""
    rng = np.random.default_rng(7)
    mes = M.month_ends(_sessions("2010-01-01", "2018-12-31"))
    move = pd.Series(rng.normal(0, 4, len(mes)), index=pd.Index(mes))
    gross = 0.5 * move.to_numpy() + rng.normal(0, 0.5, len(mes))
    trades = pd.DataFrame({"entry": mes, "gross_bp": gross, "net_bp": gross - 0.1})
    out = M.reversal_vs_move(trades, move)
    assert out["fit"]["slope"] == pytest.approx(0.5, abs=0.05)
    assert out["fit"]["t_hc1"] > 10
    assert (
        out["terciles"]["high"]["mean_reversal_gross_bp"]
        > 0
        > out["terciles"]["low"]["mean_reversal_gross_bp"]
    )


def test_month_split_and_holm() -> None:
    """Quarter-end, year-end and other months; Holm step-down."""
    mes = M.month_ends(_sessions("2017-01-02", "2017-12-29"))
    trades = pd.DataFrame({"entry": mes, "gross_bp": 1.0, "net_bp": [float(d.month) for d in mes]})
    s = M.month_split(trades)
    assert s["quarter_end"]["trades"] == 4
    assert s["quarter_end"]["net_per_trade_bp"] == pytest.approx(7.5)
    assert s["year_end"]["net_per_trade_bp"] == pytest.approx(12.0)
    assert s["other_months"]["trades"] == 8
    adj = M.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": math.nan})
    assert adj["a"] == pytest.approx(0.03)
    assert adj["c"] == pytest.approx(0.06)
    assert adj["b"] == pytest.approx(0.06)
    assert math.isnan(adj["d"])


def test_combined_book_adds_disjoint_sleeves() -> None:
    """R9: two sleeves on disjoint days add; joint sessions are zero."""
    days = pd.Index(_sessions("2017-01-02", "2017-12-29"))
    a = pd.Series(np.where(np.arange(len(days)) % 2 == 0, 1.0, 0.0), index=days)
    b = pd.Series(np.where(np.arange(len(days)) % 2 == 1, 0.5, 0.0), index=days)
    out = M.combined_book(a, b)
    assert out["joint_nonzero_sessions"] == 0
    assert out["combined"]["net_sum_bp"] == pytest.approx(a.sum() + b.sum())
    assert out["corr_daily"] == pytest.approx(-1.0)
