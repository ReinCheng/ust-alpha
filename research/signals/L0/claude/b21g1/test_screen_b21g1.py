"""Known-answer tests of the L0 batch-21 G1 screen, card IDXDUR-1 (Claude).

Run: ``uv run --locked pytest research/signals/L0/claude/b21g1 -q``. Synthetic data only: the
projected extension of a hand-built universe of three bonds, the auction cut-off, the trailing
median, the sizes and the hold clock through the harness engine.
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

from ustalpha.data import cash
from ustalpha.eval.lookahead import assert_causal
from ustalpha.screen.engine import LegMarks, simulate, treasury


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b21g1.py")
    spec = importlib.util.spec_from_file_location("l0b21g1_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _ny(day: str, hhmm: str) -> pd.Timestamp:
    return pd.Timestamp(f"{day} {hhmm}", tz="America/New_York").tz_convert("UTC")


def _tranche(
    cusip: str, *, issue: str, maturity: str, coupon: float, par: float, results: pd.Timestamp
) -> dict[str, object]:
    return {
        "cusip": cusip,
        "issue_date": date.fromisoformat(issue),
        "maturity": date.fromisoformat(maturity),
        "coupon_pct": coupon,
        "par_usd": par,
        "call_date": None,
        "results_at": results,
    }


def _three_bonds() -> pd.DataFrame:
    """A (2y, falls under one year in Feb 2020), B (10y, reopened in Feb), C (new 5y, Feb 28)."""
    rows = [
        _tranche(
            "A",
            issue="2019-01-31",
            maturity="2021-01-31",
            coupon=2.0,
            par=100.0,
            results=_ny("2019-01-29", "13:02"),
        ),
        _tranche(
            "B",
            issue="2019-11-15",
            maturity="2029-11-15",
            coupon=3.0,
            par=200.0,
            results=_ny("2019-11-13", "13:02"),
        ),
        _tranche(
            "B",
            issue="2020-02-18",
            maturity="2029-11-15",
            coupon=3.0,
            par=100.0,
            results=_ny("2020-02-12", "13:02"),
        ),
        _tranche(
            "C",
            issue="2020-02-28",
            maturity="2025-02-28",
            coupon=1.5,
            par=150.0,
            results=_ny("2020-02-26", "13:02"),
        ),
    ]
    out = pd.DataFrame(rows)
    return out.assign(results_at=pd.DatetimeIndex(out["results_at"]).tz_convert("UTC"))


def _md_reference(coupon: float, maturity: str, settle: str) -> float:
    """Modified duration by central difference of ``cash.price_from_yield`` (independent)."""
    mat = np.array([np.datetime64(maturity)])
    stl = np.array([np.datetime64(settle)])
    c = np.array([coupon])
    h = 1e-4

    def clean(y: float) -> float:
        return float(cash.price_from_yield(np.array([y]), c, mat, stl)[0])

    prev, nxt, _ = cash.coupon_period(stl.astype("datetime64[D]"), mat.astype("datetime64[D]"))
    w = float((nxt - stl).astype(float)[0] / (nxt - prev).astype(float)[0])
    dirty = clean(coupon) + coupon / 2 * (1 - w)
    return -(clean(coupon + h) - clean(coupon - h)) / (2 * h) * 100 / dirty


# ---------------------------------------------------------------- duration


def test_par_bond_on_a_coupon_date_has_the_closed_form_duration() -> None:
    """A 2-year 2% note on its issue date at y = coupon: MD = (1 - 1.01^-4) / 0.02."""
    md = M.modified_duration([2.0], [date(2021, 1, 31)], date(2019, 1, 31))
    assert md[0] == pytest.approx((1 - 1.01**-4) / 0.02, abs=1e-10)


@pytest.mark.parametrize(
    ("coupon", "maturity", "settle"),
    [
        (3.0, "2029-11-15", "2020-02-28"),
        (2.0, "2021-01-31", "2020-02-28"),
        (0.125, "2023-05-31", "2020-08-31"),
    ],
)
def test_duration_matches_a_finite_difference_of_the_library_pricer(
    coupon: float, maturity: str, settle: str
) -> None:
    """Between coupon dates the closed form equals -dP/dy / P_dirty from ``cash``."""
    md = M.modified_duration([coupon], [date.fromisoformat(maturity)], date.fromisoformat(settle))
    assert md[0] == pytest.approx(_md_reference(coupon, maturity, settle), rel=1e-6)


# ---------------------------------------------------------------- projected extension


def test_projected_extension_of_three_bonds() -> None:
    """Feb 2020, decided 13:00 on Feb 25: old = A + B(200), new = B(300); C is not yet auctioned."""
    tr = _three_bonds()
    e = M.extension(tr, (2020, 2), _ny("2020-02-25", "13:00"))
    assert (e.prev_end, e.this_end) == (date(2020, 1, 31), date(2020, 2, 28))
    md_a = _md_reference(2.0, "2021-01-31", "2020-02-28")
    md_b = _md_reference(3.0, "2029-11-15", "2020-02-28")
    md_c = _md_reference(1.5, "2025-02-28", "2020-02-28")
    d_old = (100 * md_a + 200 * md_b) / 300
    assert e.n_old == 2
    assert e.n_new == 1  # A has under a year left on Feb 28; C is not public yet
    assert e.d_old_at_end == pytest.approx(d_old, rel=1e-6)
    assert e.projected == pytest.approx(md_b - d_old, rel=1e-6)
    assert e.late_tranches == 1
    assert e.late_par_usd == 150.0
    assert e.full == pytest.approx((300 * md_b + 150 * md_c) / 450 - d_old, rel=1e-6)
    md_a_prev = _md_reference(2.0, "2021-01-31", "2020-01-31")
    md_b_prev = _md_reference(3.0, "2029-11-15", "2020-01-31")
    assert e.literal == pytest.approx(md_b - (100 * md_a_prev + 200 * md_b_prev) / 300, rel=1e-6)


def test_auction_cutoff_is_causal() -> None:
    """C counts only once its result is public: 13:00 on its auction day is before 13:02."""
    tr = _three_bonds()
    before = M.extension(tr, (2020, 2), _ny("2020-02-26", "13:00"))
    after = M.extension(tr, (2020, 2), _ny("2020-02-26", "13:02"))
    assert before.n_new == 1
    assert after.n_new == 2
    assert after.late_tranches == 0
    assert after.projected == pytest.approx(after.full)
    # the reopening of B (results 2020-02-12) is excluded when deciding before it
    early = M.extension(tr, (2020, 2), _ny("2020-02-12", "13:00"))
    u = M.universe(tr, date(2020, 2, 28), known_by=_ny("2020-02-12", "13:00"))
    assert u.set_index("cusip").loc["B", "par_usd"] == 200.0
    assert early.n_new == 1
    # changing anything published after the decision never changes the projection
    later = tr.assign(
        par_usd=np.where(tr["results_at"] > _ny("2020-02-25", "13:00"), 1e6, tr["par_usd"])
    )
    a = M.extension(tr, (2020, 2), _ny("2020-02-25", "13:00"))
    b = M.extension(later, (2020, 2), _ny("2020-02-25", "13:00"))
    assert a.projected == b.projected


def test_missing_close_time_counts_as_end_of_auction_day() -> None:
    """R4: no close time -> 23:59 New York of the auction day."""
    raw = pd.DataFrame(
        {
            "cusip": ["X"],
            "security_type": ["note"],
            "auction_date": [pd.Timestamp("2008-03-25")],
            "issue_date": [pd.Timestamp("2008-03-31")],
            "maturity": [pd.Timestamp("2010-03-31")],
            "coupon_pct": [1.75],
            "offering_amt_usd": [2e10],
            "call_date": [pd.NaT],
            "results_at_utc": pd.Series([pd.NaT], dtype="datetime64[ns, UTC]"),
        }
    )
    tr = M.tranches(raw)
    assert tr.loc[0, "results_at"] == _ny("2008-03-25", "23:59")


def test_called_and_short_bonds_leave_the_universe() -> None:
    """R1: a callable bond is gone from its call date; one year to maturity is inclusive."""
    tr = _three_bonds()
    called = tr.assign(call_date=[None, date(2020, 2, 1), date(2020, 2, 1), None])
    u = M.universe(called, date(2020, 1, 31))
    assert set(u["cusip"]) == {"A", "B"}  # call date after as-of: still in
    assert "B" not in set(M.universe(called, date(2020, 2, 3))["cusip"])
    assert "B" in set(M.universe(tr, date(2020, 2, 3))["cusip"])
    assert "A" in set(M.universe(tr, date(2020, 1, 31))["cusip"])  # exactly one year left
    assert "A" not in set(M.universe(tr, date(2020, 2, 3))["cusip"])


# ---------------------------------------------------------------- trailing median and sizes


def test_trailing_median_uses_only_earlier_months() -> None:
    """R5: the median at m is the median of m-36..m-1; x_m itself never enters."""
    x = pd.Series(np.arange(1.0, 61.0))
    med = M.trailing_median(x)
    assert med.iloc[:24].isna().all()  # fewer than 24 earlier months
    assert med.iloc[24] == np.median(np.arange(1.0, 25.0))
    assert med.iloc[40] == np.median(np.arange(5.0, 41.0))  # months 4..39 (36 values)
    bumped = x.copy()
    bumped.iloc[40] = -1e9  # a low value moves the next median
    assert M.trailing_median(bumped).iloc[40] == med.iloc[40]
    assert M.trailing_median(bumped).iloc[41] != med.iloc[41]


def test_trailing_median_passes_assert_causal() -> None:
    """The harness-wide causality check on a monthly index."""
    rng = np.random.default_rng(1)
    idx = pd.date_range("2006-01-31", periods=80, freq="ME")
    data = pd.DataFrame({"x": rng.normal(0.08, 0.02, len(idx))}, index=idx)
    assert_causal(lambda d: M.trailing_median(d["x"]).to_frame("m"), data)


def test_sizes() -> None:
    """R5-R6: ratio clipped to [0, 2], 1 without a median; S1 strictly above."""
    x = pd.Series([0.08, 0.20, -0.01, 0.05, 0.04, 0.07])
    med = pd.Series([0.08, 0.08, 0.08, np.nan, 0.0, 0.07])
    h = M.h1_size(x, med)
    assert list(h) == [1.0, 2.0, 0.0, 1.0, 1.0, 1.0]
    s = M.s1_size(x, med)
    assert list(s) == [0.0, 1.0, 0.0, 1.0, 1.0, 0.0]


# ---------------------------------------------------------------- clock and engine


def _calendar(days: list[date]) -> pd.DataFrame:
    idx = pd.Index(days, name="session_date")
    month = pd.Series([d.year * 12 + d.month for d in days], index=idx)
    g = month.groupby(month)
    return pd.DataFrame({"n_to_month_end": g.cumcount(ascending=False).to_numpy()}, index=idx)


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


def test_month_clock_and_sized_hold_through_the_engine() -> None:
    """Decision 13:00 of E-3 trades at E-3's mark; flat at E's mark; P&L = size x 3 returns."""
    days = [d.date() for d in pd.bdate_range("2017-08-01", "2017-10-31")]
    clocks = M.month_clocks(_calendar(days))
    aug = clocks[0]
    assert (aug.entry, aug.exit) == (date(2017, 8, 28), date(2017, 8, 31))
    sizes = {c.month: s for c, s in zip(clocks, (1.5, 0.0, 0.5), strict=True)}
    target = M.sized_target(clocks, sizes, "ZN")
    assert target.index[0] == _ny("2017-08-28", "13:00")
    sim = simulate(
        target, {"ZN": treasury("ZN")}, sample="development", marks={"ZN": _legmarks(days)}
    )
    units = sim.daily["units_ZN"]
    assert units.loc[date(2017, 8, 25)] == 0.0
    assert units.loc[date(2017, 8, 28)] == 1.5
    assert units.loc[date(2017, 8, 30)] == 1.5
    assert units.loc[date(2017, 8, 31)] == 0.0
    tr = sim.trades
    assert len(tr) == 2  # September has size 0: no trade
    assert tr["gross_bp"].tolist() == pytest.approx([1.5 * 3, 0.5 * 3])
    assert tr["cost_bp"].tolist() == pytest.approx([2 * 1.5 * 0.1, 2 * 0.5 * 0.1])
    assert math.isclose(sim.daily["net_bp"].sum(), tr["net_bp"].sum())
