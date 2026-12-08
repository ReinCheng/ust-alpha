"""Known-answer tests of input timing and signal sign for the batch 17 N6-N9 screen."""

import importlib.util
import sys
from datetime import date, time
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ustalpha.screen.engine import LegMarks, simulate, stir_pack, treasury

_PATH = Path(__file__).resolve().parent / "screen_b17b.py"
_SPEC = importlib.util.spec_from_file_location("screen_b17b", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
sb = importlib.util.module_from_spec(_SPEC)
sys.modules["screen_b17b"] = sb
_SPEC.loader.exec_module(sb)

NY = "America/New_York"


def days(n: int, start: str = "2015-03-02") -> list[date]:
    """N business days from ``start``."""
    return [d.date() for d in pd.bdate_range(start, periods=n)]


def mark_ns(ds: list[date], hm: tuple[int, int] = (15, 0)) -> np.ndarray:
    """Mark clocks (UTC ns) at ``hm`` New York."""
    return sb.ny_ns(ds, time(*hm))


def leg(ds: list[date], ret: list[float], hm: tuple[int, int] = (15, 0)) -> LegMarks:
    """Synthetic leg marks with zero cost."""
    n = len(ds)
    return LegMarks(
        session_date=tuple(ds),
        mark_ns=mark_ns(ds, hm),
        long_ret_bp=np.asarray(ret, dtype=float),
        roll_fraction=np.zeros(n),
        order_cost_bp=np.zeros(n),
    )


# ------------------------------------------------------------------ target stamping (R4)


def test_noon_stamp_executes_at_that_sessions_mark() -> None:
    """Noon stamp executes at that sessions mark."""
    ds = days(5)
    units = np.array([0.0, 1.0, 1.0, 0.0, 0.0])
    tgt = sb.positions_to_target(ds, units, "ZN")
    sim = simulate(tgt, {"ZN": treasury("ZN")}, sample="development",
                   marks={"ZN": leg(ds, [np.nan, 1.0, 2.0, 4.0, 8.0], hm=(14, 59))})  # fmt: skip
    assert sim.daily["units_ZN"].tolist() == [0.0, 1.0, 1.0, 0.0, 0.0]
    assert sim.daily["gross_bp"].tolist() == [0.0, 0.0, 2.0, 4.0, 0.0]  # returns into s2, s3


def test_noon_stamp_on_a_stir_leg_uses_the_same_date_settlement() -> None:
    """Noon stamp on a stir leg uses the same date settlement."""
    ds = days(4)
    tgt = sb.positions_to_target(ds, np.array([0.0, 1.0, 0.0, 0.0]), "WHITE")
    sim = simulate(tgt, {"WHITE": stir_pack(1, 4)}, sample="development",
                   marks={"WHITE": leg(ds, [np.nan, 3.0, 5.0, 7.0])})  # fmt: skip
    assert sim.daily["gross_bp"].tolist() == [0.0, 0.0, 5.0, 0.0]


# ------------------------------------------------------------------ holding and stacking (R2, R5)


def test_hold_positions_holds_n_marks_and_ignores_overlaps() -> None:
    """Hold positions holds n marks and ignores overlaps."""
    units, kept = sb.hold_positions(12, [(1, -1), (3, 1), (6, 1), (7, -1)], 5)
    # (3,1) entry 3 <= exit 6 of the first trade: ignored; (6,1) entry 6 <= exit 6: ignored
    assert kept == [(1, -1), (7, -1)]
    assert units.tolist() == [0, -1, -1, -1, -1, -1, 0, -1, -1, -1, -1, -1]


# ------------------------------------------------------------------ N6 timing and sign


def test_breakeven_public_next_business_day_1615_trades_the_session_after() -> None:
    """Breakeven public next business day 1615 trades the session after."""
    ds = days(6)  # Mon 2015-03-02 .. Mon 03-09
    # value dated Mon 03-02 is public Tue 03-03 16:15 -> after Tue's mark -> Wed (index 2)
    pub = sb.ny_ns([date(2015, 3, 3)], time(16, 15))
    assert sb.entry_indices(mark_ns(ds, (14, 59)), pub).tolist() == [2]
    # a value public at 14:00 would trade the same session (strictly after rule)
    early = sb.ny_ns([date(2015, 3, 3)], time(14, 0))
    assert sb.entry_indices(mark_ns(ds, (14, 59)), early).tolist() == [1]
    # the noon stamp of the entry session is after the 16:15 publication of the day before
    sb.assert_causal_entries(pub, sb.ny_ns([ds[2]]))
    with pytest.raises(AssertionError):
        sb.assert_causal_entries(pub, sb.ny_ns([ds[1]]))


def test_breakeven_z_sign_and_side() -> None:
    """Breakeven z sign and side."""
    x = pd.Series(np.r_[np.full(300, 2.0) + 0.01 * np.sin(np.arange(300)), np.full(25, 2.5)])
    z = sb.breakeven_z(x, lag=21, window=252)
    assert z.iloc[:272].isna().all()  # 21 lags + 252 changes needed
    assert z.iloc[305] > 1  # breakevens jumped up at row 300 (inside the 21-row change)
    side = sb.side_from_z(z)
    assert side.iloc[305] == -1  # breakeven up -> short ZN
    assert sb.side_from_z(-z).iloc[305] == 1  # breakeven down -> long ZN
    assert sb.side_from_z(pd.Series([0.99, -0.99, 1.0, -1.0])).tolist() == [0, 0, -1, 1]


def test_breakeven_z_uses_no_future_rows() -> None:
    """Breakeven z uses no future rows."""
    rng = np.random.default_rng(0)
    x = pd.Series(np.cumsum(rng.normal(size=400)))
    full = sb.breakeven_z(x)
    cut = sb.breakeven_z(x.iloc[:350])
    pd.testing.assert_series_equal(full.iloc[:350], cut)


# ------------------------------------------------------------------ N7 timing and sign


def test_fade_enters_next_session_against_the_move_and_scale_excludes_the_day() -> None:
    """Fade enters next session against the move and scale excludes the day."""
    n = 70
    ds = days(n)
    dy = np.tile([1.0, -1.0], n // 2).astype(float)  # sd ~1.007 over any 60 sessions
    dy[65] = 2.5  # yield up 2.5 sd on the event day
    dy[68] = -1.9  # below 2 sd: no trade
    fe = sb.fade_entries(ds, dy, mark_ns(ds), [ds[65], ds[68], date(2015, 3, 1)])
    assert fe.entries == [(66, 1)]  # yield up -> ZN long, entered at the NEXT session
    assert fe.public_ns == [int(mark_ns(ds)[65])]
    assert (fe.events, fe.no_mark, fe.fired) == (3, 1, 1)  # a Sunday has no mark: skipped
    dy2 = dy.copy()
    dy2[65] = -2.5
    assert sb.fade_entries(ds, dy2, mark_ns(ds), [ds[65]]).entries == [(66, -1)]
    # the event day is not in its own yardstick: a huge move still fires
    dy3 = dy.copy()
    dy3[65] = 100.0
    assert sb.fade_entries(ds, dy3, mark_ns(ds), [ds[65]]).entries == [(66, 1)]


def test_fade_needs_sixty_prior_changes() -> None:
    """Fade needs sixty prior changes."""
    ds = days(40)
    dy = np.tile([1.0, -1.0], 20).astype(float)
    dy[30] = 10.0
    fe = sb.fade_entries(ds, dy, mark_ns(ds), [ds[30]])
    assert fe.entries == []
    assert fe.no_change == 1


# ------------------------------------------------------------------ N8 holidays and timing


def test_full_close_rule_keeps_halts_and_drops_early_closes_and_gaps() -> None:
    """Full close rule keeps halts and drops early closes and gaps."""
    idx = [date(2015, 11, 25), date(2015, 11, 26), date(2015, 11, 27), date(2015, 4, 3),
           date(2015, 1, 19)]  # fmt: skip
    summary = pd.DataFrame(
        {
            "has_mark": [True, False, False, False, False],
            "last_bar_ny": [time(16, 59), time(12, 59), time(13, 14), time(11, 14), time(12, 59)],
        },
        index=pd.Index(idx),
    )
    got = sb.full_closes(summary, date(2015, 1, 1), date(2015, 12, 31))
    # Thanksgiving (halt 12:59) and MLK Day kept; Black Friday (13:14) and Good Friday early
    # close (11:14) dropped; Christmas (no rows) kept; a no-row weekday that is not scheduled
    # (vendor gap) dropped
    assert date(2015, 11, 26) in got
    assert date(2015, 1, 19) in got
    assert date(2015, 11, 27) not in got
    assert date(2015, 4, 3) not in got
    assert date(2015, 12, 25) in got
    assert date(2015, 10, 2) not in got  # no row, not scheduled
    assert date(2018, 12, 5) in sb.full_closes(
        pd.DataFrame({"has_mark": [], "last_bar_ny": []}), date(2018, 12, 5), date(2018, 12, 5)
    )


def test_pre_holiday_entry_is_two_sessions_before() -> None:
    """Pre holiday entry is two sessions before."""
    # MLK 2015-01-19: last session Fri 01-16, entry Thu 01-15's mark, one session held
    ds = [date(2015, 1, 14), date(2015, 1, 15), date(2015, 1, 16), date(2015, 1, 20)]
    entries = sb.pre_holiday_entries(ds, [date(2015, 1, 19)])
    assert entries == [(1, 1)]
    units, _ = sb.hold_positions(len(ds), entries, 1)
    assert units.tolist() == [0, 1, 0, 0]  # earns the return into Fri 01-16 only
    # Christmas 2015 (Fri) with Thu 12-24 unmarked (early close): last session is Wed 12-23
    ds2 = [date(2015, 12, 21), date(2015, 12, 22), date(2015, 12, 23), date(2015, 12, 28)]
    assert sb.pre_holiday_entries(ds2, [date(2015, 12, 25)]) == [(1, 1)]


# ------------------------------------------------------------------ N9 timing and sign


def test_quarter_end_entry_five_sessions_before_last_session() -> None:
    """Quarter end entry five sessions before last session."""
    ds = [d.date() for d in pd.bdate_range("2015-03-16", "2015-04-03")]
    entries = sb.quarter_end_entries(ds)
    e = ds.index(date(2015, 3, 31))
    assert entries == [(e - 5, 1)]
    units, _ = sb.hold_positions(len(ds), entries, 5)
    assert units[e - 5 : e].tolist() == [1, 1, 1, 1, 1]
    assert units[e] == 0
    assert units.sum() == 5
    # April is not a quarter-end month
    assert (
        sb.quarter_end_entries([d.date() for d in pd.bdate_range("2015-04-01", "2015-05-01")]) == []
    )


def test_holm() -> None:
    """Holm."""
    adj = sb.holm({"H1": 0.04, "Sa": 0.01})
    assert adj == pytest.approx({"H1": 0.04, "Sa": 0.02})
    assert sb.p_two_sided(1.959964) == pytest.approx(0.05, abs=1e-6)
