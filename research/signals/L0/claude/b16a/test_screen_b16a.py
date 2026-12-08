"""Known-answer tests of the L0 batch-16 screen, cards M1-M5 (input timing and signal sign).

Run: ``uv run --locked pytest research/signals/L0/claude/b16a -q``. Synthetic marks, except the
tests marked ``localdata`` (calendars and auction sizes only; no price is read).
"""

import importlib.util
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.screen.engine import LegMarks, simulate

NY = "America/New_York"


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b16a.py")
    spec = importlib.util.spec_from_file_location("l0b16a_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _days(start: str, end: str) -> list[date]:
    return [d.date() for d in pd.bdate_range(start, end)]


def _leg(days: list[date], ret: list[float] | np.ndarray) -> LegMarks:
    local = pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(hours=15) for d in days])
    ns = local.tz_localize(NY).tz_convert("UTC").as_unit("ns").asi8.astype(np.int64)
    n = len(days)
    return LegMarks(
        session_date=tuple(days),
        mark_ns=ns,
        long_ret_bp=np.asarray(ret, dtype=float),
        roll_fraction=np.zeros(n),
        order_cost_bp=np.zeros(n),
    )


def _unit_returns(days: list[date]) -> np.ndarray:
    """Return into session i = 2**i: every earned session is identifiable from the sum."""
    return np.array([float(2**i) for i in range(len(days))])


def _earned(days: list[date], pnl: float) -> list[date]:
    bits = round(abs(pnl))
    return [d for i, d in enumerate(days) if bits >> i & 1]


# ---------------------------------------------------------------- calendar helpers


def test_nth_before_and_on_or_after() -> None:
    """Known answer: nth before and on or after."""
    cal = [date(2015, 3, d) for d in (2, 3, 4, 5, 6, 9)]
    assert M.nth_before(cal, date(2015, 3, 9), 1) == date(2015, 3, 6)
    assert M.nth_before(cal, date(2015, 3, 9), 2) == date(2015, 3, 5)
    assert M.nth_before(cal, date(2015, 3, 7), 1) == date(2015, 3, 6)  # weekend day
    assert M.nth_before(cal, date(2015, 3, 2), 1) is None
    assert M.on_or_after(cal, date(2015, 3, 7)) == date(2015, 3, 9)
    assert M.on_or_after(cal, date(2015, 3, 4), 2) == date(2015, 3, 6)
    assert M.on_or_after(cal, date(2015, 3, 10)) is None


def test_held_from_intervals_union_and_edges() -> None:
    """Known answer: held from intervals union and edges."""
    cal = _days("2015-03-02", "2015-03-13")
    held = M.held_from_intervals(
        cal,
        [(cal[1], cal[3]), (cal[2], cal[4]), (cal[8], date(2015, 3, 20)), (cal[5], cal[5])],
    )
    assert held.tolist() == [0, 1, 1, 1, 0, 0, 0, 0, 0, 0]  # union; outside/empty dropped


def test_to_labels_executes_on_intended_mark() -> None:
    """Known answer: to labels executes on intended mark."""
    days = _days("2015-03-02", "2015-03-13")
    held = pd.DataFrame({"ZN": 0.0}, index=pd.Index(days))
    held.loc[days[3], "ZN"] = 1.0  # held after the mark of day 3 only -> earns return into day 4
    sim = simulate(
        M.to_labels(held), {"ZN": M.treasury("ZN")}, sample="development",
        marks={"ZN": _leg(days, _unit_returns(days))},
    )  # fmt: skip
    assert _earned(days, sim.daily["gross_bp"].sum()) == [days[4]]


# ---------------------------------------------------------------- M1 EOMC-1


def test_m1_holds_last_four_returns_long_first_leg() -> None:
    """Known answer: m1 holds last four returns long first leg."""
    days = _days("2015-03-23", "2015-04-03")  # March ends Tue 2015-03-31
    held = M.eomc_held(days, "ZB", "ZF")
    e = days.index(date(2015, 3, 31))
    on = [d for d, v in zip(days, held["ZB"], strict=True) if v and d.month == 3]
    assert on == days[e - 4 : e]  # after the marks of E-4..E-1 (April is cut short here)
    assert (held["ZF"] == -held["ZB"]).all()
    ret = _unit_returns(days)
    sim = simulate(
        M.to_labels(held), {"ZB": M.treasury("ZB"), "ZF": M.treasury("ZF")},
        sample="development", marks={"ZB": _leg(days, ret), "ZF": _leg(days, 0 * ret)},
    )  # fmt: skip
    pnl = sim.daily["gross_bp"].sum()
    assert pnl > 0  # long ZB earns a rally of ZB
    assert [d for d in _earned(days, pnl) if d.month == 3] == days[e - 3 : e + 1]  # E-3..E
    sim2 = simulate(
        M.to_labels(held), {"ZB": M.treasury("ZB"), "ZF": M.treasury("ZF")},
        sample="development", marks={"ZB": _leg(days, 0 * ret), "ZF": _leg(days, ret)},
    )  # fmt: skip
    assert sim2.daily["gross_bp"].sum() < 0  # short ZF loses a rally of ZF


# ---------------------------------------------------------------- M2 PREMAC-1


def test_m2_one_session_before_release_skips_holiday() -> None:
    """Known answer: m2 one session before release skips holiday."""
    # payrolls Fri 2015-04-03 (Good Friday: no mark); CPI Tue 2015-04-14
    days = [d for d in _days("2015-03-30", "2015-04-17") if d != date(2015, 4, 3)]
    iv = M.premac_intervals(days, [date(2015, 4, 3), date(2015, 4, 14)])
    assert iv == [(date(2015, 4, 1), date(2015, 4, 2)), (date(2015, 4, 10), date(2015, 4, 13))]
    held = M.held_from_intervals(days, iv).to_frame("ZN")
    sim = simulate(
        M.to_labels(held), {"ZN": M.treasury("ZN")}, sample="development",
        marks={"ZN": _leg(days, _unit_returns(days))},
    )  # fmt: skip
    pnl = sim.daily["gross_bp"].sum()
    assert pnl > 0  # long ZN
    assert _earned(days, pnl) == [date(2015, 4, 2), date(2015, 4, 13)]  # never the release day


# ---------------------------------------------------------------- M3 AUCMID-1


def test_m3_entry_five_sessions_before_exit_on_auction_day() -> None:
    """Known answer: m3 entry five sessions before exit on auction day."""
    days = _days("2015-04-13", "2015-05-08")
    a = date(2015, 4, 28)
    assert M.aucmid_intervals(days, [a]) == [(date(2015, 4, 21), a)]
    assert M.aucmid_intervals(days, [a], after=2) == [(date(2015, 4, 21), date(2015, 4, 30))]
    held = (-M.held_from_intervals(days, M.aucmid_intervals(days, [a]))).to_frame("ZF")
    sim = simulate(
        M.to_labels(held), {"ZF": M.treasury("ZF")}, sample="development",
        marks={"ZF": _leg(days, _unit_returns(days))},
    )  # fmt: skip
    pnl = sim.daily["gross_bp"].sum()
    assert pnl < 0  # short loses a rally
    i = days.index(a)
    assert _earned(days, pnl) == days[i - 4 : i + 1]  # returns into A-4..A (five)


def _auction_rows(rows: list[tuple[str, str]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "auction_date": [date.fromisoformat(d) for d, _ in rows],
            "announcement_date": [date.fromisoformat(d) for d, _ in rows],
            "security_type": "note",
            "security_term": [t for _, t in rows],
            "reopening": False,
            "offering_amt_usd": 1e9,
        }
    )


def test_m3_drops_postponed_and_rejects_duplicates() -> None:
    """Known answer: m3 drops postponed and rejects duplicates."""
    a = _auction_rows(
        [("2015-11-04", "2-Year"), ("2015-11-23", "2-Year"), ("2015-11-24", "5-Year")]
    )
    out = M.midcurve_auctions(a)
    assert list(out["auction_date"]) == [date(2015, 11, 23), date(2015, 11, 24)]
    with pytest.raises(ValueError, match="more than one"):
        M.midcurve_auctions(_auction_rows([("2016-11-20", "2-Year"), ("2016-11-28", "2-Year")]))


# ---------------------------------------------------------------- M4 TAXDAY-1


def test_m4_tax_dates_roll_weekends() -> None:
    """Known answer: m4 tax dates roll weekends."""
    t = M.tax_dates([2012, 2014])
    assert date(2012, 12, 17) in t  # Sat 15th -> Mon 17th
    assert date(2012, 9, 17) in t  # Sat
    assert date(2014, 3, 17) in t  # Sat
    assert date(2014, 6, 16) in t  # Sun
    assert date(2012, 3, 15) in t  # Thu
    assert len(t) == 8


def test_m4_short_into_and_long_after() -> None:
    """Known answer: m4 short into and long after."""
    days = _days("2015-06-08", "2015-06-26")
    tt = date(2015, 6, 15)
    pre = M.taxday_intervals(days, [tt], post=False)
    post = M.taxday_intervals(days, [tt], post=True)
    assert pre == [(date(2015, 6, 10), tt)]
    assert post == [(tt, date(2015, 6, 18))]
    for iv, sign in ((pre, -1.0), (post, 1.0)):
        held = (sign * M.held_from_intervals(days, iv)).to_frame("ZT")
        sim = simulate(
            M.to_labels(held), {"ZT": M.treasury("ZT")}, sample="development",
            marks={"ZT": _leg(days, _unit_returns(days))},
        )  # fmt: skip
        pnl = sim.daily["gross_bp"].sum()
        assert np.sign(pnl) == sign
        a, b = days.index(iv[0][0]), days.index(iv[0][1])
        assert _earned(days, pnl) == days[a + 1 : b + 1]  # three returns


# ---------------------------------------------------------------- M5 QRASIZE-1


def _refunding(rows: list[tuple[str, str]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "statement_date": [date.fromisoformat(d) for d, _ in rows],
            "statement_time_et": [t for _, t in rows],
        }
    )


def test_m5_sizes_sides_and_release_time() -> None:
    """Known answer: m5 sizes sides and release time."""
    ref = _refunding(
        [("2018-01-31", "08:30"), ("2018-05-02", "NOT STATED"), ("2018-08-01", "08:30")]
    )
    auc = pd.DataFrame(
        {
            "announcement_date": [date(2018, 1, 31)] * 2 + [date(2018, 5, 2)] * 2
            + [date(2018, 8, 1)] * 2 + [date(2018, 5, 10)],
            "security_type": ["note", "bond", "note", "bond", "note", "bond", "note"],
            "offering_amt_usd": [10.0, 5.0, 11.0, 5.0, 11.0, 5.0, 99.0],
        }
    )  # fmt: skip
    ev = M.refunding_events(ref, auc)
    assert [e.statement_date for e in ev] == [date(2018, 5, 2), date(2018, 8, 1)]
    assert [e.side for e in ev] == [1, 0]  # the 2018-05-10 announcement is not a statement total
    assert ev[0].known_at == pd.Timestamp("2018-05-02 11:00", tz=NY).tz_convert("UTC")


def test_m5_executes_at_statement_mark_holds_ten_sessions() -> None:
    """Known answer: m5 executes at statement mark holds ten sessions."""
    days = _days("2018-04-23", "2018-05-25")
    ev = M.RefundingEvent(
        statement_date=date(2018, 5, 2),
        known_at=pd.Timestamp("2018-05-02 11:00", tz=NY).tz_convert("UTC"),
        total_usd=73.0,
        prev_total_usd=66.0,
    )
    mark_at = pd.Series(
        pd.DatetimeIndex([pd.Timestamp(d) + pd.Timedelta(hours=15) for d in days])
        .tz_localize(NY)
        .tz_convert("UTC"),
        index=pd.Index(days),
    )
    target = M.qrasize_target([ev], mark_at)
    ret = _unit_returns(days)
    sim = simulate(
        target, {"ZT": M.treasury("ZT"), "ZN": M.treasury("ZN")}, sample="development",
        marks={"ZT": _leg(days, ret), "ZN": _leg(days, 0 * ret)},
    )  # fmt: skip
    pnl = sim.daily["gross_bp"].sum()
    assert pnl > 0  # size rose -> steepener: long ZT
    s = days.index(date(2018, 5, 2))
    assert _earned(days, pnl) == days[s + 1 : s + 11]  # ten returns after the statement mark
    late = M.RefundingEvent(
        statement_date=ev.statement_date,
        known_at=pd.Timestamp("2018-05-02 15:30", tz=NY).tz_convert("UTC"),
        total_usd=60.0,
        prev_total_usd=66.0,
    )
    sim2 = simulate(
        M.qrasize_target([late], mark_at), {"ZT": M.treasury("ZT"), "ZN": M.treasury("ZN")},
        sample="development", marks={"ZT": _leg(days, ret), "ZN": _leg(days, 0 * ret)},
    )  # fmt: skip
    pnl2 = sim2.daily["gross_bp"].sum()
    assert pnl2 < 0  # cut -> flattener: short ZT
    assert _earned(days, pnl2)[0] == days[s + 2]  # known after 15:00 -> next session's mark


# ---------------------------------------------------------------- local calendars (no prices)


@pytest.mark.localdata
def test_local_inputs_timing_and_seal() -> None:
    """Known answer: local inputs timing and seal."""
    if not M.AUCTIONS.is_file():
        pytest.skip("no local auctions file")
    with pytest.raises(ValueError, match="holdout"):
        M.read_auctions(date(2023, 1, 1))
    with pytest.raises(ValueError, match="holdout"):
        M.release_dates(["cpi"], date(2023, 6, 1))
    auc = M.read_auctions(date(2018, 12, 31))
    assert max(auc["auction_date"]) <= date(2018, 12, 31)
    mid = M.midcurve_auctions(auc.loc[auc["auction_date"] >= date(2010, 1, 1)])
    assert len(mid) == 3 * 12 * 9 - 1  # 2010-2018, one postponed 2y dropped
    nfp = M.release_dates(["empsit"], date(2018, 12, 31))
    assert date(2013, 10, 22) in nfp
    assert date(2013, 10, 4) not in nfp
    ref = M.read_refunding(date(2018, 12, 31))
    ev = [e for e in M.refunding_events(ref, auc) if e.statement_date >= date(2010, 6, 7)]
    sides = {e.statement_date: e.side for e in ev if e.side}
    assert sides[date(2018, 1, 31)] == 1
    assert sides[date(2014, 4, 30)] == -1
    assert sum(1 for s in sides.values() if s > 0) == 4
    assert sum(1 for s in sides.values() if s < 0) == 8
    for e in ev:  # the decision is known before the statement day's 15:00 mark
        assert e.known_at.tz_convert(NY).date() == e.statement_date
        assert e.known_at.tz_convert(NY).hour < 15
