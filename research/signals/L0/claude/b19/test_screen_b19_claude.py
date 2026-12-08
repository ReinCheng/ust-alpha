"""Known-answer tests of the batch-19 independent screen (Claude): LBASIS-1 H1 and C0 check 2.

Run: ``uv run --locked pytest -q research/signals/L0/claude/b19``. Synthetic data only.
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


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b19_claude.py")
    spec = importlib.util.spec_from_file_location("l0b19_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()

BOND = M.Bond(
    cusip="TEST00001",
    coupon_pct=4.0,
    maturity=date(2030, 2, 15),
    cf=0.9,
    delivery=date(2025, 3, 31),
)


def _flat_rates(rate_bp: float, start: date, end: date) -> object:
    days = pd.date_range(start, end, freq="D")
    return M.night_rates(pd.Series(rate_bp, index=days[:1]), start, end)


def _leg(clean: list[float], fut: list[float], settle: list[date], **kw: object) -> object:
    n = len(clean)
    return M.Leg(
        bond=BOND,
        root="ZF",
        contract_month=date(2025, 3, 1),
        clean=np.array(clean, dtype=float),
        buy=np.array(kw.get("buy", clean), dtype=float),
        fut=np.array(fut, dtype=float),
        full=np.array(kw.get("full", [True] * n)),
        settle=settle,
        spike_ok=np.array(kw.get("spike_ok", [True] * n)),
    )


# ------------------------------------------------------------------------- bond arithmetic


def test_accrued_and_coupon_count_across_a_coupon_date() -> None:
    """Accrued resets on the nominal coupon date and the coupon is counted once."""
    assert M.accrued_pts(date(2025, 2, 13), 4.0, BOND.maturity) == pytest.approx(2 * 182 / 184)
    assert M.accrued_pts(date(2025, 2, 15), 4.0, BOND.maturity) == 0.0
    assert M.accrued_pts(date(2025, 2, 18), 4.0, BOND.maturity) == pytest.approx(2 * 3 / 181)
    assert M.coupons_between(date(2025, 2, 13), date(2025, 2, 18), BOND.maturity) == 1
    assert M.coupons_between(date(2025, 2, 15), date(2025, 2, 18), BOND.maturity) == 0
    assert M.coupons_between(date(2025, 2, 13), date(2025, 2, 15), BOND.maturity) == 1


def test_dv01_of_a_par_bond_matches_modified_duration() -> None:
    """10y 5% par bond on a coupon date: DV01 per 100 = 20 (1 - 1.025^-20) / 100."""
    expected = 20 * (1 - 1.025**-20) / 100
    got = M.dv01_per100(100.0, 5.0, date(2035, 2, 15), date(2025, 2, 15))
    assert got == pytest.approx(expected, rel=1e-6)


# ------------------------------------------------------------------ long-basis accounting


def test_long_basis_known_answer_across_coupon_and_weekend() -> None:
    """Flat clean price, futures up 0.5: P&L = accrual + coupon - financing - CF x 0.5."""
    settle = [date(2025, 2, 13), date(2025, 2, 14), date(2025, 2, 18)]
    leg = _leg([100.0, 100.0, 100.0], [110.0, 110.2, 110.5], settle)
    rates = _flat_rates(200.0, date(2025, 2, 1), date(2025, 3, 31))
    tr = M.run_trade(leg, 0, 2, rates)
    a0 = 2 * 182 / 184
    a1 = 2 * 3 / 181
    fin = (100 + a0) * 0.02 * 5 / 360
    expected = (a1 - a0) + 2.0 - fin - 0.9 * 0.5
    assert tr.pnl_pts == pytest.approx(expected, abs=1e-12)
    assert tr.cash_carry_pts == pytest.approx(a1 - a0 + 2.0 - fin, abs=1e-12)
    assert tr.gross_basis_chg_pts == pytest.approx(-0.45, abs=1e-12)
    assert tr.daily_pts.sum() == pytest.approx(tr.pnl_pts, abs=1e-12)
    assert len(tr.daily_pts) == 2
    # USD 10bp funding stress over 5 nights of the entry dirty price
    assert tr.stress_fin_extra_pts == pytest.approx((100 + a0) * 0.001 * 5 / 360, abs=1e-12)


def test_unmarked_session_carries_marks_and_still_telescopes() -> None:
    """A session failing the spike check carries the last marks; the sum is unchanged."""
    settle = [date(2025, 1, 6), date(2025, 1, 7), date(2025, 1, 8), date(2025, 1, 9)]
    rates = _flat_rates(150.0, date(2025, 1, 1), date(2025, 3, 31))
    good = _leg([99.0, 99.5, 99.2, 99.4], [108.0, 108.4, 108.1, 108.3], settle)
    bad = _leg(
        [99.0, 150.0, 99.2, 99.4],
        [108.0, 108.4, 108.1, 108.3],
        settle,
        spike_ok=[True, False, True, True],
    )
    tg, tb = M.run_trade(good, 0, 3, rates), M.run_trade(bad, 0, 3, rates)
    assert tg.pnl_pts == pytest.approx(tb.pnl_pts, abs=1e-12)
    assert tb.daily_pts.sum() == pytest.approx(tb.pnl_pts, abs=1e-12)
    # the spiky price never enters the marks: day 1 only accrues and finances
    assert abs(tb.daily_pts[0]) < 0.05


def test_pnl_equals_net_basis_change_plus_flat_rate_revaluation() -> None:
    """Identity behind C0 check 2: P&L - dNB = r0 H0 - r1 H1 - financing (constant rate)."""
    s0, s1 = date(2025, 1, 6), date(2025, 1, 21)
    leg = _leg([99.0, 99.6], [108.0, 108.5], [s0, s1])
    r = 180.0
    rates = _flat_rates(r, date(2025, 1, 1), date(2025, 3, 31))
    tr = M.run_trade(leg, 0, 1, rates)
    nb0 = M.net_basis_pts(BOND, 99.0, 108.0, s0, r)
    nb1 = M.net_basis_pts(BOND, 99.6, 108.5, s1, r)
    dirty0 = 99.0 + M.accrued_pts(s0, 4.0, BOND.maturity)
    fin = rates.financing_pts(dirty0, s0, s1)
    reval = r / 1e4 * (M.exposure_h(BOND, 99.0, s0) - M.exposure_h(BOND, 99.6, s1)) - fin
    assert tr.pnl_pts - (nb1 - nb0) == pytest.approx(reval, abs=1e-12)
    # and the revaluation term is small for a two-week hold at a flat rate
    assert abs(reval) < 0.02


def test_net_basis_and_implied_repo_are_consistent() -> None:
    """NB = -(IRR - r) H / 10,000, so NB is zero exactly at r = IRR."""
    s = date(2025, 1, 6)
    irr = M.implied_repo_bp(BOND, 99.0, 108.0, s)
    assert M.net_basis_pts(BOND, 99.0, 108.0, s, irr) == pytest.approx(0.0, abs=1e-12)
    h = M.exposure_h(BOND, 99.0, s)
    nb = M.net_basis_pts(BOND, 99.0, 108.0, s, 100.0)
    assert nb == pytest.approx(-(irr - 100.0) * h / 1e4, abs=1e-12)


def test_financing_uses_each_nights_latest_fixing() -> None:
    """Weekend nights take Friday's fixing; a rate change applies from its own date."""
    fix = pd.Series(
        [100.0, 300.0], index=pd.DatetimeIndex([pd.Timestamp(2025, 1, 3), pd.Timestamp(2025, 1, 6)])
    )
    nr = M.night_rates(fix, date(2025, 1, 3), date(2025, 1, 10))
    # nights Jan 3 (Fri), 4, 5 at 100; Jan 6 at 300
    got = nr.financing_pts(100.0, date(2025, 1, 3), date(2025, 1, 7))
    assert got == pytest.approx(100 * (3 * 100 + 300) / 1e4 / 360)
    with pytest.raises(ValueError, match="outside"):
        nr.financing_pts(100.0, date(2025, 1, 3), date(2025, 1, 20))


# ------------------------------------------------------------------------ FND exit rule


def _sessions(start: date, end: date) -> list[date]:
    return [d.date() for d in pd.bdate_range(start, end)]


def test_fnd_is_last_session_before_contract_month() -> None:
    """March contract: FND = Fri 2025-02-28; the last exit allowed is Wed 2025-02-26."""
    cal = _sessions(date(2025, 2, 3), date(2025, 3, 14))
    fnd = M.fnd_index(date(2025, 3, 1), cal)
    assert cal[fnd] == date(2025, 2, 28)
    assert M.entry_allowed(cal.index(date(2025, 2, 26)), fnd)
    assert not M.entry_allowed(cal.index(date(2025, 2, 27)), fnd)
    assert not M.entry_allowed(cal.index(date(2025, 2, 28)), fnd)
    assert not M.entry_allowed(cal.index(date(2025, 2, 26)), fnd, gap=3)


def test_fnd_beyond_calendar_allows_in_window_exits() -> None:
    """A contract whose FND lies after the last session never blocks an in-window exit."""
    cal = _sessions(date(2025, 2, 3), date(2025, 2, 21))
    fnd = M.fnd_index(date(2025, 6, 1), cal)
    assert M.entry_allowed(len(cal) - 1, fnd)


def test_h1_entry_cutoff_with_ten_session_hold() -> None:
    """Latest entry for the March contract is ten sessions before FND - 2 (no early closes)."""
    cal = _sessions(date(2025, 1, 2), date(2025, 3, 14))
    full = np.ones(len(cal), dtype=bool)
    fnd = M.fnd_index(date(2025, 3, 1), cal)
    allowed = [
        cal[i]
        for i in range(len(cal))
        if M.entry_allowed(M.next_full(i + M.HOLD, full), fnd)
        and M.next_full(i + M.HOLD, full) < len(cal)
    ]
    assert allowed[-1] == date(2025, 2, 12)  # +10 sessions = 2025-02-26 = FND - 2


def test_early_close_moves_the_scheduled_exit() -> None:
    """An exit due on an early close moves to the next full session."""
    full = np.array([True, True, False, True])
    assert M.next_full(2, full) == 3
    assert M.next_full(4, full) == 4


def test_choose_exit_spike_and_forced_third() -> None:
    """Spike at the due session: first passing of the next three, else the third (forced)."""
    priced = np.ones(8, dtype=bool)
    ok = np.array([True, True, False, False, True, True, True, True])
    assert M.choose_exit(2, priced, ok) == 4
    ok2 = np.array([True, True, False, False, False, False, True, True])
    assert M.choose_exit(2, priced, ok2) == 5  # forced third
    priced2 = np.array([True, True, False, True, True, True, True, True])
    assert M.choose_exit(2, priced2, np.ones(8, dtype=bool)) == 3  # missing price: next one
    assert M.choose_exit(7, priced, np.array([True] * 7 + [False])) is None


# ---------------------------------------------------------------------- 13:00 causality


def _survey_frame(day: date) -> pd.DataFrame:
    def at(clock: str) -> pd.Timestamp:
        return pd.Timestamp(f"{day} {clock}", tz="America/New_York").tz_convert("UTC")

    rows = [
        # usable: survey, front, CTD, released 13:00
        ("ZN", "survey", "front", "A", "A", at("13:00")),
        # released after the decision: ignored
        ("ZF", "survey", "front", "B", "B", at("13:01")),
        # EOD snapshot of the same day: ignored
        ("ZT", "eod", "front", "C", "C", at("13:00")),
        # next contract and non-CTD rows: ignored
        ("ZB", "survey", "next", "D", "D", at("12:00")),
        ("UB", "survey", "front", "E", "F", at("12:00")),
    ]
    frame = pd.DataFrame(
        rows,
        columns=["root", "snapshot", "contract_position", "cusip", "ctd_cusip", "available_at"],
    )
    return frame.assign(session_date=pd.Timestamp(day), contract_month=pd.Timestamp(2025, 3, 1))


@pytest.mark.parametrize("day", [date(2025, 1, 15), date(2025, 7, 15)])
def test_decision_uses_only_rows_public_by_1300_new_york(day: date) -> None:
    """Both DST regimes: only the 13:00 survey CTD row of the front is a decision input."""
    got = M.decision_rows(_survey_frame(day), day)
    assert got["root"].tolist() == ["ZN"]


def test_decision_is_unchanged_by_later_data() -> None:
    """Perturbing every row public after 13:00 (and every EOD row) leaves the decision."""
    day = date(2025, 1, 15)
    base = _survey_frame(day)
    cutoff = pd.Timestamp(f"{day} 13:00", tz="America/New_York").tz_convert("UTC")
    later = base["available_at"].gt(cutoff) | base["snapshot"].eq("eod")
    noisy = base.copy()
    noisy.loc[later, "ctd_cusip"] = "ZZZ"
    noisy.loc[later, "cusip"] = "ZZZ"
    extra = base.iloc[[0]].assign(
        available_at=cutoff + timedelta(hours=3), snapshot="eod", cusip="Q", ctd_cusip="Q"
    )
    noisy = pd.concat([noisy, extra], ignore_index=True)
    pd.testing.assert_frame_equal(
        M.decision_rows(base, day).reset_index(drop=True),
        M.decision_rows(noisy, day).reset_index(drop=True),
    )


# --------------------------------------------------------------------------- statistics


def test_floored_t_takes_the_largest_standard_error() -> None:
    """Positively autocorrelated series: NW exceeds iid and the floor uses it."""
    rng = np.random.default_rng(20261208)
    e = rng.standard_normal(2000)
    x = np.convolve(e, np.ones(10), mode="same") + 0.1
    st = M.floored_t(x)
    assert st["se"] == max(st["se_iid"], st["se_nw10"], st["se_nw21"])
    assert st["se_nw21"] > st["se_iid"]
    assert st["t"] == pytest.approx(st["mean"] / st["se"])


def test_nw_lag_zero_is_the_population_iid_se() -> None:
    """With lag 0 the NW variance is the population variance over n."""
    x = np.array([1.0, -2.0, 3.0, 0.5, -1.5, 2.0])
    assert M.nw_se(x, 0) == pytest.approx(math.sqrt(x.var() / len(x)))


def test_book_books_costs_on_order_days_and_conserves() -> None:
    """Daily gross sums to trade gross; costs split between entry and exit sessions."""
    tr = M.Trade(
        root="ZF",
        contract_month=date(2025, 3, 1),
        cusip="X",
        entry=1,
        exit=3,
        dv01=0.05,
        pnl_pts=0.01,
        daily_pts=np.array([0.004, 0.006]),
        cash_carry_pts=0.0,
        gross_basis_chg_pts=0.0,
        stress_fin_extra_pts=0.002,
        bgcr_fin_delta_pts=0.0,
        cost_bp=0.08,
    )
    bk = M.book([tr], 5)
    assert bk["gross"].sum() == pytest.approx(0.2)
    assert bk["cost"].tolist() == pytest.approx([0, 0.04, 0, 0.04, 0])
    st = M.book([tr], 5, cost_mult=2.0, fund=True)
    assert st["gross"].sum() == pytest.approx(0.2 - 0.04)
    assert st["cost"].sum() == pytest.approx(0.16)
