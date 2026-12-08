"""Known-answer tests for the batch 19 main screen: accounting, fair price, FND, tail, clock."""

import importlib.util
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import financing, pnl, windows
from ustalpha.eval import desk_cost

_PATH = Path(__file__).resolve().parent / "screen_b19main.py"
_SPEC = importlib.util.spec_from_file_location("screen_b19main", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
sb = importlib.util.module_from_spec(_SPEC)
sys.modules["screen_b19main"] = sb
_SPEC.loader.exec_module(sb)

R_BP = 10.0  # flat financing rate for the hand-built cases, bp a year
FAKE_COSTS = {  # synthetic cost models for the tests only (not the desk table)
    name: desk_cost.DeskCost(name, 0.01, 0.0, 0.5, 10.0, root)
    for name, root in (("UST5YR", None), ("UST7YR", None), ("ZF", "ZF"), ("ZN", "ZN"))
}


def _settle(days: list[date]) -> pd.Series:
    """Next weekday after each session (T+1 with no holidays)."""
    out = np.busday_offset(np.asarray(days, dtype="datetime64[D]"), 1, roll="backward")
    return pd.Series(pd.DatetimeIndex(out).as_unit("ns"), index=pd.Index(days))


def _market(days: list[date], cash_marks: dict[str, pd.DataFrame], rate_bp: float) -> pnl.Market:
    """A hand-built market: flat ACT/360 financing over the actual settlement nights."""
    settle = _settle(days)
    nights = np.r_[0, np.diff(settle.to_numpy(dtype="datetime64[D]")).astype(int)]
    fractions = pd.DataFrame(
        {"gc_fraction": nights * rate_bp / 10_000 / 360, "sofr_per_bp_fraction": 0.0},
        index=pd.Index(days, name="date"),
    )
    return pnl.Market(
        sample="development",
        sessions=tuple(days),
        full_sessions=tuple(days),
        settlement=settle,
        cash_marks=cash_marks,
        futures_marks={},
        financing=financing.Financing(fractions=fractions, nights=pd.DataFrame()),
        costs=pnl.OrderCosts(models=FAKE_COSTS),
    )


def _cash_frame(days: list[date], clean: list[float], dirty0: float, dv01: float) -> pd.DataFrame:
    """Cash marks of the 2% 2025-11-15 note in the cashrv layout."""
    return pd.DataFrame(
        {
            "maturity": pd.Timestamp("2025-11-15"),
            "coupon_pct": 2.0,
            "eod_px": clean,
            "dirty_px": dirty0,
            "dv01_usd_per_100": dv01,
            "checked": True,
            "cash_bucket": 5,
        },
        index=pd.Index(days),
    )


def _book(market: pnl.Market, futures: dict[tuple[str, date], pd.Series]) -> object:
    calendar = sb.Calendar(
        sessions=market.sessions, full=frozenset(market.full_sessions), holidays=frozenset()
    )
    return sb.Book(market=market, calendar=calendar, futures=futures)


def test_long_basis_accounting_identity_across_a_coupon() -> None:
    """Hand-built long basis across the 15 Nov coupon: P&L and dNB identity to 1e-12."""
    days = [date(2020, 11, 12), date(2020, 11, 13), date(2020, 11, 16)]
    clean, fut, cf, dv01 = [100.0, 100.5, 100.25], [110.0, 110.4, 110.2], 0.9, 0.05
    acc = [182 / 184, 1 / 181, 2 / 181]  # settles 11-13, 11-16, 11-17 on a 2% coupon
    dirty0 = clean[0] + acc[0]
    rate = R_BP / 10_000 / 360
    expected_pts = [
        0.0,
        (clean[1] - clean[0]) + (acc[1] - acc[0]) + 1.0 - dirty0 * 3 * rate - cf * 0.4,
        (clean[2] - clean[1]) + (acc[2] - acc[1]) - dirty0 * 1 * rate - cf * (-0.2),
    ]
    month = date(2020, 12, 1)
    market = _market(days, {"X": _cash_frame(days, clean, dirty0, dv01)}, R_BP)
    book = _book(market, {("ZF", month): pd.Series(fut, index=days)})
    intent = sb.Intent(root="ZF", day=days[0], contract_month=month, cusip="X", cf=cf, spread_bp=0)
    trade = sb.BasisTrade(intent=intent, entry=days[0], exit=days[-1], cap=days[-1])
    path = sb.b1_path(book, trade)
    np.testing.assert_allclose(path["gross_bp"].to_numpy() * dv01, expected_pts, atol=1e-12)
    # identity: P&L = dNB + (r0 H0 - r1 H1)/1e4 - realized financing, at a flat rate
    delivery = date(2020, 12, 31)
    settle = [d.date() for d in _settle(days)]
    terms = [
        sb.carry_terms(c, 2.0, date(2025, 11, 15), s, delivery)
        for c, s in zip(clean, settle, strict=True)
    ]
    nb = [
        c - cf * f - t.income_pts + R_BP / 10_000 * t.financed
        for c, f, t in zip(clean, fut, terms, strict=True)
    ]
    realized = float(path["fin_pts"].sum())
    rebase = R_BP * (terms[0].financed - terms[-1].financed) / 10_000
    total = float(path["gross_bp"].sum()) * dv01
    assert total == pytest.approx((nb[-1] - nb[0]) + rebase - realized, abs=1e-12)
    assert realized == pytest.approx(dirty0 * 4 * rate, abs=1e-15)


def test_fair_futures_price_on_a_hand_computed_ctd() -> None:
    """2.5% 2027-08-15 CTD: fair price with and without a coupon before delivery."""
    rate = 0.002  # 20 bp
    # no coupon: settle 2020-06-02 (108 of 182 days), delivery 2020-06-30 (136 of 182)
    terms = sb.carry_terms(99.5, 2.5, date(2027, 8, 15), date(2020, 6, 2), date(2020, 6, 30))
    dirty = 99.5 + 1.25 * 108 / 182
    hand = (dirty * (1 + rate * 28 / 360) - 1.25 * 136 / 182) / 0.85
    assert terms.dirty_px == pytest.approx(dirty, abs=1e-12)
    assert sb.fair_futures_price(terms, 99.5, 20.0, 0.85) == pytest.approx(hand, abs=1e-12)
    # coupon on 2020-08-15 inside settle 2020-08-03 .. delivery 2020-09-30
    terms = sb.carry_terms(99.5, 2.5, date(2027, 8, 15), date(2020, 8, 3), date(2020, 9, 30))
    dirty = 99.5 + 1.25 * 170 / 182
    hand = (dirty * (1 + rate * 58 / 360) - 1.25 * (1 + rate * 46 / 360) - 1.25 * 46 / 184) / 0.85
    fair = sb.fair_futures_price(terms, 99.5, 20.0, 0.85)
    assert fair == pytest.approx(hand, abs=1e-12)
    # the implied repo of a futures price at its fair value is the financing rate
    assert sb.implied_repo_bp(terms, 99.5, fair, 0.85) == pytest.approx(20.0, abs=1e-9)
    # cheapness: fair - market = net basis / CF, so the roll cheapness is in 32nds of that
    assert sb.cheapness_32(0.032, 0.8, 0.016, 0.8) == pytest.approx(32 * (0.04 - 0.02))


def test_fnd_and_exit_rule() -> None:
    """FND is the last business day before the delivery month; exits never pass FND-2."""
    assert sb.first_notice_day(date(2020, 6, 1), []) == date(2020, 5, 29)
    assert sb.first_notice_day(date(2018, 9, 1), []) == date(2018, 8, 31)
    assert sb.first_notice_day(date(2020, 6, 1), [date(2020, 5, 29)]) == date(2020, 5, 28)
    days = [
        d.date() for d in pd.bdate_range("2020-05-01", "2020-06-30") if d.day != 25 or d.month != 5
    ]
    cal = sb.Calendar(sessions=tuple(days), full=frozenset(days), holidays=frozenset())
    fnd = sb.first_notice_day(date(2020, 6, 1), [])
    assert cal.before(fnd, 2) == date(2020, 5, 27)
    assert cal.before(date(2021, 2, 26), 2) is None  # FND outside the calendar
    assert sb.entry_allowed(cal.due(cal.position(date(2020, 5, 12)), 10), fnd, cal)
    assert not sb.entry_allowed(cal.due(cal.position(date(2020, 5, 13)), 10), fnd, cal)
    # 18b exit rule with a cap: first sound, else first of next three sound, else forced
    sound = {date(2020, 5, 20): (True, False), date(2020, 5, 21): (True, True)}
    cands = [date(2020, 5, 20), date(2020, 5, 21), date(2020, 5, 22)]
    assert sb.resolve_exit(cands, lambda d: sound.get(d, (True, False))) == (cands[1], False)
    five = [date(2020, 5, d) for d in (11, 12, 13, 14, 15)]
    assert sb.resolve_exit(five, lambda _: (True, False)) == (five[3], True)
    assert sb.resolve_exit(cands[:2], lambda _: (True, False)) == (cands[1], True)
    assert sb.resolve_exit(cands, lambda _: (False, False)) is None
    # the fill step applies the rule: 05-13 is skipped, 05-12 exits exactly at FND-2
    month = date(2020, 6, 1)
    frame = _cash_frame(days, [100.0] * len(days), 101.0, 0.05)
    book = _book(_market(days, {"X": frame}, R_BP), {("ZF", month): pd.Series(110.0, index=days)})
    intents = [
        sb.Intent(root="ZF", day=d, contract_month=month, cusip="X", cf=0.9, spread_bp=0.0)
        for d in (date(2020, 5, 12), date(2020, 5, 13))
    ]
    trades, skipped = sb.fill_b1(book, intents, 10)
    assert [(t.entry, t.exit) for t in trades] == [(date(2020, 5, 12), date(2020, 5, 27))]
    assert skipped["exit after FND-2"] == 1


def test_dv01_tail_and_calendar_pnl() -> None:
    """The DV01 tail makes a parallel 1 bp move flat; a 1 bp steepening pays side x 1 bp."""
    assert sb.dv01_tail(10.0, 60.0, 62.0) == pytest.approx(10 * 60 / 62)
    with pytest.raises(ValueError, match="positive"):
        sb.dv01_tail(10.0, 0.0, 62.0)
    days = [date(2020, 5, 18), date(2020, 5, 19)]
    front_dv01, next_dv01, face = 80.0, 83.0, 1_000.0  # USD per contract, ZN face / 100
    market = _market(days, {}, R_BP)
    front_px = pd.Series([130.0, 130.0 - front_dv01 / face], index=days)  # yields +1 bp
    parallel = pd.Series([129.0, 129.0 - next_dv01 / face], index=days)  # yields +1 bp
    curve = pd.Series([129.0, 129.0], index=days)  # next unchanged: front yield rises 1 bp more
    month, nxt = date(2020, 6, 1), date(2020, 9, 1)
    trade = sb.RollTrade(
        root="ZN",
        contract_month=month,
        side=1,
        entry=days[0],
        exit=days[1],
        cap=days[1],
        dv01_front=front_dv01,
        dv01_next=next_dv01,
        cheap_32=1.0,
        fallback_entry=False,
    )
    flat = sb.b2_path(_book(market, {("ZN", month): front_px, ("ZN", nxt): parallel}), trade)
    assert flat["gross_bp"].sum() == pytest.approx(0.0, abs=1e-12)
    steep = sb.b2_path(_book(market, {("ZN", month): front_px, ("ZN", nxt): curve}), trade)
    assert steep["gross_bp"].sum() == pytest.approx(-1.0, abs=1e-12)  # long front lost 1 bp
    assert steep["cost_bp"].sum() == pytest.approx(4 * 0.01)


def _table(days: list[date]) -> pd.DataFrame:
    """Synthetic basis rows: front and next CTD rows at the survey and eod clocks."""
    rows = []
    for i, day in enumerate(days):
        for snapshot, hour, plus in (("survey", 13, 0), ("eod", 13, 1)):
            released = windows.ny_clock([np.busday_offset(day, plus, roll="forward").item()], hour)
            for position, cm, nb in (
                ("front", date(2020, 6, 1), 0.05),
                ("next", date(2020, 9, 1), 0.02),
            ):
                rows.append(
                    {
                        "root": "ZN",
                        "day": day,
                        "cm": cm,
                        "contract_position": position,
                        "snapshot": snapshot,
                        "available_at": released[0],
                        "cusip": f"C{position}",
                        "ctd_cusip": f"C{position}",
                        "ctd_irr_minus_sofr_bp": float(i),
                        "conversion_factor": 0.8,
                        "net_basis_sofr_pts": nb + 0.001 * i,
                        "futures_dv01_usd": 70.0,
                        "sofr_bp": 150.0,
                    }
                )
    return pd.DataFrame(rows)


def test_13_00_causality() -> None:
    """Rows released after 13:00 on day t, and every later row, cannot change day t's decision."""
    days = [d.date() for d in pd.bdate_range("2020-03-02", periods=80)]
    cal = sb.Calendar(sessions=tuple(days), full=frozenset(days), holidays=frozenset())
    table = _table(days)
    t = days[70]
    late = table["available_at"].gt(windows.ny_clock([t], 13)[0])
    perturbed = table.copy()
    perturbed.loc[late, ["ctd_irr_minus_sofr_bp", "net_basis_sofr_pts"]] = 999.0
    perturbed.loc[late, "ctd_cusip"] = "ZZZ"
    for variant in (sb.B1_VARIANTS[0], sb.B1_VARIANTS[1]):
        base = [i for i in sb.b1_intents(sb.decision_rows(table), cal, variant) if i.day <= t]
        moved = [i for i in sb.b1_intents(sb.decision_rows(perturbed), cal, variant) if i.day <= t]
        assert base == moved
        assert base  # S1: rising spread passes its trailing median
    signal = sb.b2_signals(table, cal)[("ZN", t, date(2020, 6, 1))]
    assert signal == sb.b2_signals(perturbed, cal)[("ZN", t, date(2020, 6, 1))]
    assert not signal.fallback
    assert signal.cheap_32 == pytest.approx(32 * (0.05 - 0.02) / 0.8)
    # a survey row released at 13:01 is not usable at 13:00; the signal falls back to t-1's eod
    slow = table.copy()
    mask = slow["snapshot"].eq("survey") & slow["day"].eq(t)
    slow.loc[mask, "available_at"] = windows.ny_clock([t], 13, 1)[0]
    assert not any(
        i.day == t for i in sb.b1_intents(sb.decision_rows(slow), cal, sb.B1_VARIANTS[0])
    )
    fallback = sb.b2_signals(slow, cal)[("ZN", t, date(2020, 6, 1))]
    assert fallback.fallback
    assert math.isclose(fallback.cheap_32, 32 * (0.119 - 0.089) / 0.8)
