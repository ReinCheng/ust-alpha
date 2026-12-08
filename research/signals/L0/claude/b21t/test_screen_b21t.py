"""Known-answer tests for the batch 21 TIPS screen (G4 TIPSAUC-1, G5 TIPSSEAS-1)."""

import importlib.util
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

_PATH = Path(__file__).resolve().parent / "screen_b21t.py"
_SPEC = importlib.util.spec_from_file_location("screen_b21t", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
sb = importlib.util.module_from_spec(_SPEC)
sys.modules["screen_b21t"] = sb
_SPEC.loader.exec_module(sb)


def _cpi(levels: dict[date, float], released: dict[date, date]) -> object:
    """A small CPI table: levels by data month, each released at 08:30 New York on a date."""
    return sb.Cpi(
        level={sb.month_number(m): v for m, v in levels.items()},
        released={sb.month_number(m): sb.ny_time(released[m], 8, 30) for m in levels},
        assumed=frozenset(),
    )


# CPI-U NSA, January and February 2018 (BLS): 247.867 and 248.991.
JAN18, FEB18 = 247.867, 248.991


def test_reference_cpi_and_index_ratio_by_hand() -> None:
    """Reference CPI interpolation and index ratio match a hand-computed day."""
    level = {sb.month_number(date(2018, 1, 1)): JAN18, sb.month_number(date(2018, 2, 1)): FEB18}
    # 2018-04-20: April has 30 days, so ref = Jan + 19/30 x (Feb - Jan).
    # 247.867 + 19/30 x 1.124 = 247.867 + 0.7118667 = 248.5788667 -> 248.57887
    assert sb.reference_cpi(date(2018, 4, 20), level) == pytest.approx(248.57887, abs=1e-12)
    # Base: dated 2018-04-15: 247.867 + 14/30 x 1.124 = 248.3915333 -> 248.39153
    base = sb.reference_cpi(date(2018, 4, 15), level)
    assert base == pytest.approx(248.39153, abs=1e-12)
    # Index ratio = 248.57887 / 248.39153 = 1.000754... -> 1.00075
    assert sb.index_ratio(date(2018, 4, 20), base, level) == pytest.approx(1.00075, abs=1e-12)
    # The first of the month uses CPI(m-3) exactly; the last day is 29/30 of the way.
    assert sb.reference_cpi(date(2018, 4, 1), level) == pytest.approx(JAN18)
    assert sb.needed_month(date(2018, 4, 20)) == sb.month_number(date(2018, 2, 1))


def test_tips_real_yield_from_price() -> None:
    """The real yield of a TIPS real clean price matches par and a hand-priced bond."""
    mat = np.asarray(["2019-04-15"], dtype="datetime64[D]")
    settle = np.asarray(["2018-04-15"], dtype="datetime64[D]")
    # At par on a coupon date the real yield equals the real coupon.
    par = sb.real_yield_pct(np.asarray([100.0]), np.asarray([0.625]), mat, settle)
    assert par[0] == pytest.approx(0.625, abs=1e-8)
    # Hand price at 1% real: two coupons of 0.3125 and the principal, v = 1 / 1.005.
    v = 1 / 1.005
    price = 0.3125 * v + 100.3125 * v**2
    assert price == pytest.approx(99.62779, abs=1e-5)
    solved = sb.real_yield_pct(np.asarray([price]), np.asarray([0.625]), mat, settle)
    assert solved[0] == pytest.approx(1.0, abs=1e-8)
    # One bp of real yield moves this price by about its duration x price / 1e4.
    dv01 = sb.real_dv01(solved, np.asarray([0.625]), mat, settle)[0]
    assert 0.0095 < dv01 < 0.0100


def test_known_accrual_uses_only_released_cpi() -> None:
    """The known accrual uses only CPI released before the decision."""
    months = {
        date(2017, 12, 1): 246.524,
        date(2018, 1, 1): JAN18,
        date(2018, 2, 1): FEB18,
        date(2018, 3, 1): 249.554,
    }
    released = {
        date(2017, 12, 1): date(2018, 1, 12),
        date(2018, 1, 1): date(2018, 2, 14),
        date(2018, 2, 1): date(2018, 3, 13),
        date(2018, 3, 1): date(2018, 4, 11),
    }
    cpi = _cpi(months, released)
    # Decision 2018-04-02 13:00: the April accrual is Feb/Jan, both public; March is not yet.
    decision = sb.ny_time(date(2018, 4, 2), 13)
    expected = 12e4 * (FEB18 / JAN18 - 1)
    assert sb.known_accrual_bp(decision, cpi) == pytest.approx(expected)
    # Changing a CPI month released after the decision leaves the signal unchanged.
    later = dict(months)
    later[date(2018, 3, 1)] = 999.0
    assert sb.known_accrual_bp(decision, _cpi(later, released)) == pytest.approx(expected)
    # If February's CPI had been released after the decision, the signal must refuse.
    late = dict(released)
    late[date(2018, 2, 1)] = date(2018, 4, 3)
    with pytest.raises(sb.CpiNotReleasedError):
        sb.known_accrual_bp(decision, _cpi(months, late))
    # A release at 08:30 on the decision day is public by 13:00.
    same_day = dict(released)
    same_day[date(2018, 2, 1)] = date(2018, 4, 2)
    assert sb.known_accrual_bp(decision, _cpi(months, same_day)) == pytest.approx(expected)


def test_load_cpi_stops_at_cutoff(tmp_path: Path) -> None:
    """CPI rows released after the cutoff are never read; old months get the assumed release."""
    path = tmp_path / "cpi.csv"
    path.write_text(
        "observation_date,CPIAUCNS\n2020-10-01,260.388\n2020-11-01,260.229\n2020-12-01,260.474\n"
    )
    releases = {
        sb.month_number(date(2020, 10, 1)): sb.ny_time(date(2020, 11, 12), 8, 30),
        sb.month_number(date(2020, 11, 1)): sb.ny_time(date(2020, 12, 10), 8, 30),
        sb.month_number(date(2020, 12, 1)): sb.ny_time(date(2021, 1, 13), 8, 30),
    }
    cpi = sb.load_cpi(path, releases, sb.ny_time(date(2020, 12, 31), 23, 59))
    assert max(cpi.level) == sb.month_number(date(2020, 11, 1))
    # Months before the BLS calendar get the assumed 15th-of-next-month release.
    assert sb.assumed_release(sb.month_number(date(2008, 1, 1))) == sb.ny_time(
        date(2008, 2, 15), 8, 30
    )


def test_cash_pnl_accrual_inflation_and_funding() -> None:
    """Accrual, inflation, coupon and funding pieces of the TIPS P&L by hand."""
    dv01 = 0.05
    # Constant clean price and ratio, accrued rises 0.01: P&L = 0.01 x ratio / DV01.
    value = np.asarray([100.0, 100.01]) * 1.02
    pnl = sb.tips_cash_bp(value, np.zeros(2), np.zeros(2), dv01, 1)
    assert pnl[1] == pytest.approx(0.01 * 1.02 / dv01)
    # Funding one night at 2% ACT/360 costs invoice x 0.02 / 360.
    gc = np.asarray([0.0, 0.02 / 360])
    funded = sb.tips_cash_bp(np.asarray([102.0, 102.0]), np.zeros(2), gc, dv01, 1)
    assert funded[1] == pytest.approx(-102.0 * 0.02 / 360 / dv01)
    # A short earns the negative of the long.
    assert sb.tips_cash_bp(value, np.zeros(2), gc, dv01, -1)[1] == pytest.approx(
        -sb.tips_cash_bp(value, np.zeros(2), gc, dv01, 1)[1]
    )
    # The inflation part is the prior dirty real price times the ratio change.
    infl = sb.inflation_bp(np.asarray([101.0, 101.0]), np.asarray([1.0, 1.001]), dv01, 1)
    assert infl[1] == pytest.approx(101.0 * 0.001 / dv01)
    # A coupon paid in the interval is added at its inflation-adjusted amount.
    coupons = np.asarray([0.0, 0.3125 * 1.03])
    flat = sb.tips_cash_bp(np.asarray([103.0, 103.0]), coupons, np.zeros(2), dv01, 1)
    assert flat[1] == pytest.approx(0.3125 * 1.03 / dv01)


def test_score_gates_on_a_synthetic_book() -> None:
    """Gates and the underpowered mark on a synthetic daily book."""
    days = pd.Index(pd.bdate_range("2018-01-02", "2020-12-31").date)
    rng = np.random.default_rng(1)
    net = rng.normal(0.5, 1.0, len(days))
    daily = pd.DataFrame(
        {
            "net_bp": net,
            "gross_bp": net + 0.1,
            "stress_net_bp": net - 0.2,
            "halfspread_net_bp": net - 0.1,
        },
        index=days,
    )
    summary = pd.DataFrame(
        {
            "gross_bp": [5.0] * 10,
            "cost_bp": [1.0] * 10,
            "net_bp": [4.0] * 10,
            "session_1_gross_bp": [1.0] * 10,
            "forced": [False] * 10,
            "cash_bp": [5.0] * 10,
            "inflation_bp": [1.0] * 10,
            "funding_bp": [-0.5] * 10,
            "hedge_bp": [0.0] * 10,
        }
    )
    book = sb.Book(trades=(), ledgers=(), daily=daily, summary=summary, skipped={})
    eom = pd.Series(rng.normal(0.0, 1.0, len(days)), index=days)
    metrics, gates = sb.score(book, book, eom)
    assert gates["net_and_t"]
    assert gates["gross_cost"]
    assert metrics["session_1_gross_share"] == pytest.approx(0.2)
    result = sb.verdict(metrics, gates)
    assert result["underpowered"]
