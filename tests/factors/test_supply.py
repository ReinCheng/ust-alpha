from datetime import date
from math import exp, expm1, sqrt

import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal
from ustalpha.factors.supply import (
    build_monthly_supply,
    gdp_publication,
    mspd_publication,
    soma_publication,
)

MSPD_COLUMNS = (
    "record_date",
    "security_class1_desc",
    "security_class2_desc",
    "interest_rate_pct",
    "maturity_date",
    "outstanding_amt",
)
SOMA_COLUMNS = ("asOfDate", "cusip", "securityType", "parValue")


def _curve(
    observed: str, available: str, *, beta0: float = 4.0, beta1: float = 0.0
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "date": [pd.Timestamp(observed, tz="UTC")],
            "available_at": [pd.Timestamp(available, tz="UTC")],
            "BETA0": [beta0],
            "BETA1": [beta1],
            "BETA2": [0.0],
            "BETA3": [0.0],
            "TAU1": [1.0],
            "TAU2": [1.0],
            "SVENPY10": [3.0],
        }
    )


def test_curve_priced_coupon_duration_and_publication_boundary() -> None:
    mspd = pd.DataFrame(
        [
            ("2021-12-31", "Notes", "912000001", 5.0, "2022-12-31", 100),
            ("2021-12-31", "Bonds", "912000002", 4.0, "2022-01-15", 35),
            ("2021-12-31", "Notes", "912000003", 6.0, "2021-12-31", 20),
            ("2021-12-31", "Notes", "Total Treasury Notes", None, None, 120),
        ],
        columns=MSPD_COLUMNS,
    )
    soma = pd.DataFrame([("2021-12-29", "912000099", "TIPS", 10_000)], columns=SOMA_COLUMNS)
    curves = pd.concat(
        [
            _curve("2021-12-27", "2022-01-06 21:00:00.000001", beta0=10),
            _curve("2021-12-24", "2022-01-06 21:00", beta1=-2),
            _curve("2021-12-23", "2022-01-05", beta0=float("nan")),
            _curve("2021-12-22", "2022-01-04", beta0=1),
        ],
        ignore_index=True,
    )
    gdp = pd.DataFrame({"date": ["2021-07-01"], "gdp": [23_000.0]})
    row = build_monthly_supply(mspd, soma, curves, gdp).iloc[0]

    # The 1-year bond's curve price has two cash flows. Its flat discount factor
    # per period solves a quadratic, independent of the builder's price inversion.
    first_zero = 0.04 + 0.02 * expm1(-0.5) / 0.5
    final_zero = 0.04 + 0.02 * expm1(-1)
    coupon = 0.025
    price = coupon * exp(-0.5 * first_zero) + (1 + coupon) * exp(-final_zero)
    df = (sqrt(coupon**2 + 4 * (1 + coupon) * price) - coupon) / (2 * (1 + coupon))
    modified = (0.5 * coupon * df + (1 + coupon) * df**2) / price * df
    near_maturity = 0.5 * 15 / 184
    par_duration = (1 - 1.015**-20) / 0.03
    expected_tye = (100e6 * modified + 35e6 * near_maturity) / par_duration
    assert row["n_securities"] == 2
    assert row["gsw_curve_date"] == pd.Timestamp("2021-12-24", tz="UTC")
    assert row["tye_gross"] == pytest.approx(expected_tye, rel=1e-12)
    assert row["tye_private"] == pytest.approx(expected_tye, rel=1e-12)
    assert row["ratio_gross"] == pytest.approx(expected_tye / 23e12)


def test_soma_nets_by_cusip_and_clips_overholdings(caplog: pytest.LogCaptureFixture) -> None:
    mspd = pd.DataFrame(
        [
            ("2022-01-31", "Notes", "912000001", 4.0, "2023-01-31", 65),
            ("2022-01-31", "Notes", "912000001", 4.0, "2023-01-31", 35),
            ("2022-01-31", "Notes", "912000001", 4.0, "2023-01-31", ""),
            ("2022-01-31", "Bonds", "912000002", 4.0, "2023-01-31", 60),
            ("2022-01-31", "Bills Maturity Value", "912000003", None, "2022-02-28", 45),
            ("2022-01-31", "Floating Rate Notes", "912000004", None, "2023-01-31", 75),
        ],
        columns=MSPD_COLUMNS,
    )
    soma = pd.DataFrame(
        [
            ("2022-01-19", "912000001", "NotesBonds", 10e6),
            ("2022-01-26", "912000001", "NotesBonds", 55e6),
            ("2022-01-26", "912000002", "NotesBonds", 70e6),
            ("2022-01-26", "912000003", "Bills", 30e6),
            ("2022-01-26", "912000004", "FRNs", 50e6),
            ("2022-01-26", "912000005", "NotesBonds", 25e6),
            ("2022-02-02", "912000001", "NotesBonds", 90e6),
        ],
        columns=SOMA_COLUMNS,
    )
    gdp = pd.DataFrame({"date": ["2021-07-01"], "gdp": [23_000.0]})
    row = build_monthly_supply(mspd, soma, _curve("2022-01-10", "2022-01-25"), gdp).iloc[0]
    assert row["soma_asof"] == pd.Timestamp("2022-01-26", tz="UTC")
    assert row["n_securities"] == 2
    assert row["coupons_gross_par"] == 160e6
    assert row["coupons_private_par"] == 45e6
    assert row["tye_private"] == pytest.approx(row["tye_gross"] * 45 / 160)
    assert row["bills_gross"] == 45e6
    assert row["bills_private"] == 15e6
    assert "above MSPD par (1): 912000002" in caplog.text
    assert "absent from the live MSPD detail (1): 912000005" in caplog.text


@pytest.mark.parametrize(
    ("e", "expected"),
    [
        (date(2018, 11, 30), "2018-12-07 21:00"),
        (date(2020, 6, 30), "2020-07-07 20:00"),
        (date(2022, 12, 31), "2023-01-06 21:00"),
    ],
)
def test_mspd_holidays_and_daylight_saving(e: date, expected: str) -> None:
    assert mspd_publication(e) == pd.Timestamp(expected, tz="UTC")


def test_mspd_release_override_changes_curve_selection() -> None:
    mspd = pd.DataFrame(
        [("2022-12-31", "Notes", "912000001", 4.0, "2024-01-31", 500)], columns=MSPD_COLUMNS
    )
    soma = pd.DataFrame([("2022-12-28", "912000001", "NotesBonds", 40e6)], columns=SOMA_COLUMNS)
    curves = pd.concat(
        [_curve("2022-12-22", "2023-01-05"), _curve("2022-12-23", "2023-01-09", beta0=2)]
    )
    gdp = pd.DataFrame({"date": ["2022-07-01"], "gdp": [25_000.0]})
    monthly = build_monthly_supply(
        mspd, soma, curves, gdp, publication_dates={date(2022, 12, 31): date(2023, 1, 9)}
    )
    row = monthly.iloc[0]
    assert row["mspd_published"] == pd.Timestamp("2023-01-09 21:00", tz="UTC")
    assert row["gsw_curve_date"] == pd.Timestamp("2022-12-23", tz="UTC")


def test_soma_holiday_and_gdp_quarter_availability() -> None:
    assert soma_publication(date(2019, 11, 27)) == pd.Timestamp("2019-11-29 21:30", tz="UTC")
    assert gdp_publication(date(2022, 3, 31)) == pd.Timestamp("2022-06-01 04:00", tz="UTC")
    mspd = pd.DataFrame(
        [
            ("2022-04-30", "Notes", "912000001", 4.0, "2023-01-31", 100),
            ("2022-05-31", "Notes", "912000001", 4.0, "2023-01-31", 100),
        ],
        columns=MSPD_COLUMNS,
    )
    soma = pd.DataFrame([("2022-04-27", "912000001", "NotesBonds", 10e6)], columns=SOMA_COLUMNS)
    gdp = pd.DataFrame(
        {"date": ["2021-10-01", "2022-01-01", "2022-04-01"], "gdp": [24_000, 25_000, 26_000]}
    )
    monthly = build_monthly_supply(mspd, soma, _curve("2022-04-19", "2022-05-03"), gdp)
    assert monthly["gdp_quarter"].tolist() == [
        pd.Timestamp("2021-12-31", tz="UTC"),
        pd.Timestamp("2022-03-31", tz="UTC"),
    ]
    assert monthly["gdp_usd"].tolist() == [24e12, 25e12]


def test_future_supply_and_curve_rows_do_not_change_past_values() -> None:
    ends = pd.date_range("2020-01-31", periods=12, freq="ME", tz="UTC")
    publication = pd.DatetimeIndex([mspd_publication(day) for day in ends.date])
    month_dates = pd.Series(ends, index=publication)
    raw = pd.DataFrame({"millions": 100.0, "soma_par": 10e6, "zero_pct": 4.0}, index=publication)
    gdp = pd.DataFrame({"date": ["2019-07-01"], "gdp": [20_000]})

    def factor(frame: pd.DataFrame) -> pd.DataFrame:
        e = month_dates.loc[frame.index].to_numpy()
        mspd = pd.DataFrame(
            {
                "record_date": e,
                "security_class1_desc": "Notes",
                "security_class2_desc": "912000001",
                "interest_rate_pct": 4.0,
                "maturity_date": "2022-12-31",
                "outstanding_amt": frame["millions"].to_numpy(),
            }
        )
        soma = pd.DataFrame(
            {
                "asOfDate": e,
                "cusip": "912000001",
                "securityType": "NotesBonds",
                "parValue": frame["soma_par"].to_numpy(),
            }
        )
        curves = pd.DataFrame(
            {
                "date": e,
                "available_at": frame.index,
                "BETA0": frame["zero_pct"].to_numpy(),
                "BETA1": 0.0,
                "BETA2": 0.0,
                "BETA3": 0.0,
                "TAU1": 1.0,
                "TAU2": 1.0,
                "SVENPY10": 4.0,
            }
        )
        return build_monthly_supply(mspd, soma, curves, gdp).set_index("mspd_published")

    assert_causal(factor, raw)
