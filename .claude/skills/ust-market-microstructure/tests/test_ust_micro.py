"""Known-answer tests for Treasury quote, price, delivery and clock calculators.

Inputs are hand-built. Published anchors are the 31 CFR 356 bill examples, a par
bond, the CME 6 percent conversion factor, and the June 2022 / June 2026 delivery
dates that follow from the business-day rules in ``ust_micro``.
"""

from __future__ import annotations

import importlib.util
import json
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from types import ModuleType

import pytest

HERE = Path(__file__).resolve().parents[1] / "scripts"


def _load(name: str) -> ModuleType:
    """Load a script module by file path so the skill does not need to be installed."""
    spec = importlib.util.spec_from_file_location(name, HERE / f"{name}.py")
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


um = _load("ust_micro")


def test_outright_tick_dollars() -> None:
    """Face and outright tick dollars match the eight-contract table."""
    assert um.get_spec("TU").tick_usd == 7.8125
    assert um.get_spec("3Y").face_usd == 200_000
    assert um.get_spec("3Y").tick_usd == 7.8125
    assert um.get_spec("FV").tick_usd == 7.8125
    assert um.get_spec("TY").tick_usd == 15.625
    assert um.get_spec("UXY").tick_usd == 15.625
    assert um.get_spec("TWE").tick_usd == 31.25
    assert um.get_spec("US").tick_usd == 31.25
    assert um.get_spec("WN").tick_usd == 31.25
    assert um.get_spec("ZN").point_value_usd == 1000.0
    assert um.get_spec("ZT").point_value_usd == 2000.0


def test_zn_quote_keeps_the_half_cent() -> None:
    """110-165 on TY is 110 + 16.5/32, and two ticks are 31.25 dollars, not 31.26."""
    points = um.parse_quote("110-165", "half")
    assert points == 110.515625
    assert um.parse_quote("110'165", "half") == points
    spec = um.get_spec("ZN")
    assert um.points_to_usd(spec, points) == 110515.625
    assert um.ticks_to_usd(spec, 1) == 15.625
    assert um.ticks_to_usd(spec, 2) == 31.25
    assert um.format_quote(points, "half") == "110-165"


def test_fraction_digit_depends_on_the_contract() -> None:
    """A third digit of 4 is a half-32nd on TU and illegal on TY. ZB has no third digit."""
    assert um.parse_quote("110-164", "eighth") == 110.515625
    assert um.parse_quote("110-162", "quarter") == 110 + 16.25 / 32
    assert um.parse_quote("110-167", "quarter") == 110 + 16.75 / 32
    assert um.parse_quote("110-16", "plain") == 110.5
    with pytest.raises(ValueError, match="0 or 5"):
        um.parse_quote("110-164", "half")
    with pytest.raises(ValueError, match="whole 32nds"):
        um.parse_quote("110-165", "plain")
    with pytest.raises(ValueError, match="0, 2, 5 or 7"):
        um.parse_quote("110-163", "quarter")


def test_bill_examples_from_the_regulation() -> None:
    """31 CFR 356 Appendix B worked examples, to the published rounded figures."""
    assert um.bill_price(0.07610, 90) == 98.0975
    assert um.bill_discount(95.934567, 182) == pytest.approx(0.080415158, abs=1e-9)
    short = um.bill_investment_rate(99.559444, 20, 365)
    ratio = (100.0 - 99.559444) / 99.559444
    assert short == pytest.approx(ratio * (365 / 20))
    # The CFR example rounds that ratio to six decimals (0.004425) before multiplying.
    assert round(round(ratio, 6) * 18.25, 6) == 0.080756
    long = um.bill_investment_rate(92.265, 364, 365)
    assert long == pytest.approx(0.082373244, abs=1e-9)
    assert um._year_basis(date(2019, 2, 28)) == 365
    assert um._year_basis(date(2019, 3, 1)) == 366


def test_par_bond_on_a_coupon_date_is_100() -> None:
    """A 6 percent bond settled on a coupon date at a 6 percent yield is par."""
    maturity = date(2026, 8, 15)
    settle = date(2025, 8, 15)
    clean = um.clean_price(6.0, 0.06, maturity, settle)
    assert clean == pytest.approx(100.0, abs=1e-9)
    assert um.accrued_per_100(6.0, maturity, settle) == 0.0
    solved = um.yield_from_clean(6.0, 100.0, maturity, settle)
    assert solved == pytest.approx(0.06, abs=1e-12)


def test_accrued_uses_the_actual_coupon_period() -> None:
    """One percent, 181-day half-year, 90 days: half-coupon times 90/181."""
    maturity = date(2025, 8, 15)
    previous = date(2025, 2, 15)
    assert (maturity - previous).days == 181
    settle = previous + timedelta(days=90)
    accrued = um.accrued_per_100(1.0, maturity, settle)
    assert accrued == pytest.approx(0.5 * 90 / 181)


def test_month_end_coupon_step_and_odd_first_period() -> None:
    """August 31 minus six months is the last day of February. Odd first coupons raise."""
    assert um.add_months(date(2024, 8, 31), -6) == date(2024, 2, 29)
    assert um.add_months(date(2025, 8, 31), -6) == date(2025, 2, 28)
    with pytest.raises(ValueError, match="odd first"):
        um.clean_price(
            4.0,
            0.04,
            date(2030, 8, 15),
            date(2024, 5, 15),
            dated=date(2024, 8, 15),
        )


def test_yield_round_trip_off_a_coupon_date() -> None:
    """Newton recovers the yield that produced a clean price between coupon dates."""
    maturity = date(2031, 2, 15)
    settle = date(2024, 11, 20)
    clean = um.clean_price(4.0, 0.045, maturity, settle)
    solved = um.yield_from_clean(4.0, clean, maturity, settle)
    assert solved == pytest.approx(0.045, abs=1e-10)
    assert um.dv01_per_100(4.0, 0.045, maturity, settle) > 0


def test_conversion_factor_of_six_percent_is_one() -> None:
    """A 6 percent coupon on a coupon anniversary factors to 1.0000."""
    assert um.conversion_factor(0.06, 0, 0) == 1.0
    assert um.conversion_factor(0.06, 7, 0) == 1.0
    assert um._round_coupon_eighth(0.040625) == pytest.approx(0.04125)


def test_conversion_factor_matches_the_cme_algebra() -> None:
    """4.125 percent with 6 years and 6 months follows the standard factor formula."""
    coupon = 0.04125
    c_term = 1.0 / (1.03**12)
    a_term = 1.0 / 1.03
    d_term = (coupon / 0.06) * (1.0 - c_term)
    raw = a_term * (coupon / 2.0 + c_term + d_term)
    assert um.conversion_factor(coupon, 6, 6) == round(raw + 1e-12, 4)


def test_basis_invoice_and_ctd_rank() -> None:
    """Invoice, gross basis, implied repo and repo-adjusted ranking have closed forms."""
    assert um.invoice_principal_usd(110.0, 0.8, 100_000) == pytest.approx(88_000)
    assert um.gross_basis_points(90.0, 110.0, 0.8) == pytest.approx(2.0)
    assert um.implied_repo(100.0, 101.0, 90) == pytest.approx(0.04)
    with_coupon = um.implied_repo(100.0, 101.0, 90, [(2.0, 30)])
    assert with_coupon == pytest.approx(1080 / 8940)
    assert um.futures_dv01_usd(78.125, 0.8) == pytest.approx(97.65625)
    assert um.bp_per_tick(um.get_spec("ZN"), 0.078125) == pytest.approx(0.2)
    ranked = um.rank_by_repo_advantage(
        [("special", 0.05, 0.01), ("gc", 0.04, 0.04), ("rich", 0.03, 0.035)]
    )
    assert [row["name"] for row in ranked] == ["special", "gc", "rich"]


def test_default_holidays_skip_floating_recommendations() -> None:
    """Good Friday 2022 is 15 April. Columbus Day is not a default full close."""
    assert um.good_friday(2022) == date(2022, 4, 15)
    holidays = um.bond_holidays(2022)
    assert date(2022, 4, 15) in holidays
    assert date(2022, 5, 30) in holidays
    assert date(2022, 6, 20) in holidays
    assert date(2022, 7, 4) in holidays
    assert date(2022, 10, 10) not in holidays
    assert date(2022, 12, 26) in holidays
    assert date(2019, 6, 19) not in um.bond_holidays(2019)
    assert date(2021, 12, 31) in um.bond_holidays(2022)


def test_june_2022_long_and_short_delivery() -> None:
    """June 2022: Memorial Day, Juneteenth and 4 July move the published dates."""
    zn = um.delivery_calendar("ZN", 2022, 6)
    assert zn.first_delivery == "2022-06-01"
    assert zn.first_intention == "2022-05-27"
    assert zn.first_notice == "2022-05-31"
    assert zn.last_trade == "2022-06-21"
    assert zn.last_trade_time_ct == "12:01"
    assert zn.last_intention == "2022-06-28"
    assert zn.last_notice == "2022-06-29"
    assert zn.last_delivery == "2022-06-30"
    assert zn.roll_window_start == "2022-05-23"
    zf = um.delivery_calendar("FV", 2022, 6)
    assert zf.last_trade == "2022-06-30"
    assert zf.last_trade_time_ct is None
    assert zf.last_intention == "2022-07-01"
    assert zf.last_notice == "2022-07-05"
    assert zf.last_delivery == "2022-07-06"


def test_march_2017_and_june_2026_delivery() -> None:
    """No holiday sits between 27 February 2017 and 1 March. June 2026 skips 19 June."""
    march = um.delivery_calendar("TY", 2017, 3)
    assert march.first_intention == "2017-02-27"
    assert march.first_notice == "2017-02-28"
    assert march.first_delivery == "2017-03-01"
    june = um.delivery_calendar("ZN", 2026, 6)
    assert june.first_intention == "2026-05-28"
    assert june.first_delivery == "2026-06-01"
    assert june.last_trade == "2026-06-18"
    assert june.last_intention == "2026-06-26"
    assert june.last_delivery == "2026-06-30"
    short = um.delivery_calendar("ZT", 2026, 6)
    assert short.last_trade == "2026-06-30"
    assert short.last_intention == "2026-07-01"
    assert short.last_delivery == "2026-07-06"


def test_non_quarterly_month_and_unknown_root_raise() -> None:
    """Delivery months are March, June, September and December only."""
    with pytest.raises(ValueError, match="unknown Treasury future"):
        um.get_spec("ES")
    with pytest.raises(ValueError, match="March, June"):
        um.delivery_calendar("ZN", 2024, 4)


def _et(year: int, month: int, day: int, hour: int, minute: int, *, second: int = 0) -> datetime:
    """Build an America/New_York timestamp."""
    return datetime(year, month, day, hour, minute, second, tzinfo=um.ET)


def test_event_clock_sessions_and_settlement_window() -> None:
    """Session cuts, the 30-second settlement window, and the Friday halt."""
    data = um.event_clock(datetime.fromisoformat("2024-06-12T08:28:00-04:00"))
    assert data["session"] == "ny_data"
    assert data["globex"] == "open"
    assert data["nearest_clock"]["name"] == "bls_pfei"
    assert data["nearest_clock"]["minutes"] == 2.0
    assert data["utc"].startswith("2024-06-12T12:28:00")

    settle = um.event_clock(datetime.fromisoformat("2024-11-07T19:59:40+00:00"))
    assert settle["session"] == "ny_afternoon"
    assert settle["cme_settle_window"] is True
    assert settle["et"].startswith("2024-11-07T14:59:40")

    friday = um.event_clock(datetime.fromisoformat("2024-11-08T22:30:00+00:00"))
    assert friday["globex"] == "weekend"
    assert friday["session"] == "weekend"

    assert um.session_bucket(_et(2024, 6, 9, 18, 0)) == "asia"
    assert um.session_bucket(_et(2024, 6, 10, 0, 30)) == "asia"
    assert um.session_bucket(_et(2024, 6, 10, 2, 0)) == "london"
    assert um.session_bucket(_et(2024, 6, 10, 8, 20)) == "ny_data"
    assert um.session_bucket(_et(2024, 6, 10, 13, 0)) == "ny_afternoon"
    assert um.session_bucket(_et(2024, 6, 10, 15, 0)) == "ny_late"
    assert um.globex_state(_et(2024, 6, 10, 17, 30)) == "maintenance"
    assert um.globex_state(_et(2024, 6, 9, 17, 30)) == "weekend"
    assert um.event_clock(_et(2024, 6, 10, 14, 59, second=29))["cme_settle_window"] is False
    assert um.event_clock(_et(2024, 6, 10, 14, 59, second=30))["cme_settle_window"] is True
    on_settle = um.event_clock(_et(2024, 6, 10, 15, 0, second=0))
    assert on_settle["cme_settle_window"] is True
    assert on_settle["nearest_clock"]["minutes"] == 0.0
    assert um.event_clock(_et(2024, 6, 10, 15, 0, second=1))["cme_settle_window"] is False


def test_naive_timestamp_is_rejected() -> None:
    """A clock without a timezone is not interpreted as Eastern or UTC."""
    with pytest.raises(ValueError, match="timezone-aware"):
        um.event_clock(datetime(2024, 6, 12, 12, 28))


def test_cli_quote_and_calendar(capsys: pytest.CaptureFixture[str]) -> None:
    """The quote and calendar subcommands print the same numbers as the library."""
    assert um.main(["quote", "--root", "TY", "--price", "110-165"]) == 0
    quoted = json.loads(capsys.readouterr().out)
    assert quoted["points"] == 110.515625
    assert quoted["contract_usd"] == 110515.625
    assert um.main(["calendar", "--root", "ZN", "--year", "2022", "--month", "6"]) == 0
    calendar = json.loads(capsys.readouterr().out)
    assert calendar["last_trade"] == "2022-06-21"
    assert calendar["first_intention"] == "2022-05-27"
    assert um.main(["bill", "--days", "10"]) == 2
