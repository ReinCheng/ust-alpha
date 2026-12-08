"""Known-answer tests for daily Treasury cash-futures basis data."""

from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ustalpha.data import basis, cash


# CME's public Conversion Factor Look-Up Tables, row by coupon percent and column by
# rounded years/months. The workbook and exact sheet names are linked in basis.md.
# Each root was checked using an eligible issue in June 2021, March 2024 and June 2026.
@pytest.mark.parametrize(
    ("root", "contract", "maturity", "coupon_pct", "expected"),
    [
        ("ZT", "2021-06-01", "2023-04-30", 0.125, 0.8994),  # 91282CBX8, D7
        ("ZT", "2024-03-01", "2025-12-31", 0.375, 0.9079),  # 91282CBC4, E9
        ("ZT", "2026-06-01", "2028-06-15", 3.875, 0.9605),  # 91282CNH0, B37
        ("Z3N", "2021-06-01", "2024-04-15", 0.375, 0.8554),  # 91282CBV2, D9
        ("Z3N", "2024-03-01", "2027-02-28", 1.125, 0.8713),  # 912828ZB9, C15
        ("Z3N", "2026-06-01", "2029-06-30", 3.25, 0.9255),  # 91282CEV9, B32
        ("ZF", "2021-06-01", "2025-08-31", 0.25, 0.7908),  # 91282CAJ0, O8
        ("ZF", "2024-03-01", "2028-08-31", 4.375, 0.9377),  # 91282CHX2, L41
        ("ZF", "2026-06-01", "2031-04-30", 3.875, 0.9119),  # 91282CQK0, G37
        ("ZN", "2021-06-01", "2030-11-15", 0.875, 0.6402),  # 91282CAV3, E13
        ("ZN", "2024-03-01", "2030-09-30", 4.625, 0.9269),  # 91282CHZ7, P43
        ("ZN", "2026-06-01", "2034-02-15", 4, 0.8806),  # 91282CJZ5, L38
        ("TN", "2021-06-01", "2030-11-15", 0.875, 0.6402),  # 91282CAV3, E13
        ("TN", "2024-03-01", "2033-11-15", 4.5, 0.8926),  # 91282CJJ1, D42
        ("TN", "2026-06-01", "2035-11-15", 4, 0.8595),  # 91282CPJ4, E38
        ("ZB", "2021-06-01", "2037-02-15", 4.75, 0.875),  # 912810PT9, CV44
        ("ZB", "2024-03-01", "2039-11-15", 4.375, 0.8375),  # 912810QD3, CV41
        ("ZB", "2026-06-01", "2041-08-15", 1.75, 0.5835),  # 912810TA6, CX20
        ("UB", "2021-06-01", "2046-08-15", 2.25, 0.5176),  # 912810RT7, BJ24
        ("UB", "2024-03-01", "2050-11-15", 1.625, 0.423),  # 912810SS8, BD19
        ("UB", "2026-06-01", "2053-08-15", 4.125, 0.7508),  # 912810TT5, BB39
    ],
)
def test_conversion_factors_against_cme_lookup(root, contract, maturity, coupon_pct, expected):
    assert (
        basis.conversion_factor(
            root, coupon_pct, date.fromisoformat(contract), date.fromisoformat(maturity)
        )
        == expected
    )


def _master(
    maturity: str,
    *,
    issue: str = "2021-06-30",
    first_coupon: str = "2021-12-31",
    term: float = 5.0,
    cusip: str = "synthetic",
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cusip": [cusip],
            "security_type": "note",
            "term_years": term,
            "coupon_pct": 6.0,
            "issue_date": pd.Timestamp(issue),
            "dated_date": pd.Timestamp(issue),
            "first_coupon_date": pd.Timestamp(first_coupon),
            "maturity": pd.Timestamp(maturity),
            "call_date": pd.NaT,
        }
    )


def _auctions() -> pd.DataFrame:
    return pd.DataFrame(
        columns=["cusip", "reopening", "security_type", "security_term", "issue_date"]
    ).astype({"reopening": bool, "issue_date": "datetime64[ns]"})


def _rates(*rows: tuple[str, str, float, str]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            (kind, pd.Timestamp(day, tz="UTC"), pct, pd.Timestamp(at, tz="UTC"))
            for kind, day, pct, at in rows
        ],
        columns=["rate_type", "date", "rate_pct", "available_at"],
    )


def _marks(root: str, contract: str, dates: list[str]) -> pd.DataFrame:
    days = pd.DatetimeIndex(dates).as_unit("ns")
    clocks = {
        snapshot: (days + pd.Timedelta(clock)).tz_localize("America/New_York").tz_convert("UTC")
        for snapshot, clock in [("survey", "11:30:00"), ("eod", "15:30:00")]
    }
    return pd.concat(
        [
            pd.DataFrame(
                {
                    "root": root,
                    "contract_month": pd.Timestamp(contract),
                    "session_date": days,
                    "snapshot": snapshot,
                    "futures_px": 100.0,
                    "futures_mark_at": stamp,
                    "futures_available_at": stamp,
                }
            )
            for snapshot, stamp in clocks.items()
        ],
        ignore_index=True,
    ).astype({"contract_month": "datetime64[ns]"})


def _prices(days: list[str], cusip: str = "synthetic") -> pd.DataFrame:
    dates = pd.DatetimeIndex(days).as_unit("ns")
    return cash.add_release_times(
        pd.DataFrame({"date": dates, "cusip": cusip, "buy_px": 99.75, "eod_px": 99.75}),
        list(dates),
    )


@pytest.mark.parametrize(
    (
        "root",
        "month",
        "session",
        "maturity",
        "settle",
        "delivery",
        "cash_ai",
        "delivery_ai",
        "coupon",
        "days_after_coupon",
    ),
    [
        (
            "ZN",
            "2024-06-01",
            "2024-06-14",
            "2031-08-15",
            "2024-06-17",
            "2024-06-28",
            3 * 123 / 182,
            3 * 134 / 182,
            0,
            0,
        ),
        # Coupon scheduled Sunday June 30 pays July 1, two calendar days before delivery.
        (
            "ZT",
            "2024-06-01",
            "2024-06-26",
            "2026-06-30",
            "2024-06-27",
            "2024-07-03",
            3 * 179 / 182,
            3 * 3 / 184,
            3,
            2,
        ),
        # June 30 is both the delivery day and the coupon date for this long contract.
        (
            "ZN",
            "2025-06-01",
            "2025-06-26",
            "2032-06-30",
            "2025-06-27",
            "2025-06-30",
            3 * 178 / 181,
            0,
            3,
            0,
        ),
    ],
)
def test_implied_repo_and_carry_by_hand(
    *,
    root,
    month,
    session,
    maturity,
    settle,
    delivery,
    cash_ai,
    delivery_ai,
    coupon,
    days_after_coupon,
):
    # Matching 6% par CF at a rounded multiple of six months.
    master = _master(maturity, term=5 if root == "ZT" else 10)
    if maturity.endswith("08-15"):
        master = _master(maturity, issue="2021-08-15", first_coupon="2022-02-15", term=10)
    if maturity.startswith("2032"):
        master = _master(maturity, issue="2022-06-30", first_coupon="2022-12-31", term=10)
    panel = basis.build_panel(
        _marks(root, month, [session]),
        _prices([session]),
        master,
        _auctions(),
        _rates(
            ("SOFR", "2024-01-02", 5.0, "2024-01-03 13:00"),
            ("TGCR", "2024-01-02", 4.5, "2024-01-03 13:00"),
        ),
    )
    out = panel.loc[panel["snapshot"].eq("eod")].iloc[0]
    term_days = (date.fromisoformat(delivery) - date.fromisoformat(settle)).days
    exposure = (99.75 + cash_ai) * term_days / 360 - coupon * days_after_coupon / 360
    income = delivery_ai - cash_ai + coupon
    assert out["cash_settle_date"] == pd.Timestamp(settle)
    assert out["last_delivery_date"] == pd.Timestamp(delivery)
    assert out["conversion_factor"] == 1
    assert out["gross_basis_pts"] == -0.25
    assert out["implied_repo_bp"] == pytest.approx((income + 0.25) / exposure * 10_000)
    assert out["carry_sofr_pts"] == pytest.approx(income - 0.05 * exposure)
    assert out["net_basis_sofr_pts"] == pytest.approx(-0.25 - out["carry_sofr_pts"])
    assert out["carry_tgcr_pts"] == pytest.approx(income - 0.045 * exposure)
    assert pd.isna(out["carry_bgcr_pts"])
    assert out["ctd_irr_minus_sofr_bp"] == pytest.approx(out["implied_repo_bp"] - 500)
    assert out["futures_dv01_usd"] == pytest.approx(out["ctd_dv01_usd"])
    assert out["ctd_dv01_usd"] > 0
    assert set(panel.columns).isdisjoint({"cash_px", "futures_px"})


def test_odd_first_coupon_is_prorated_and_paid_on_the_next_fedwire_day():
    session = "2022-12-29"
    panel = basis.build_panel(
        _marks("Z3N", "2022-12-01", [session]),
        _prices([session]),
        _master("2025-12-31", issue="2022-08-31", first_coupon="2022-12-31", term=3.333),
        _auctions(),
        _rates(("SOFR", "2022-12-28", 4.5, "2022-12-29 13:00")),
    )
    # Long cash settles Dec 30. New Year was observed Jan 2, so the coupon pays Jan 3.
    out = panel.loc[panel["snapshot"].eq("eod")].iloc[0]
    cash_ai = 3 * 121 / 184
    coupon = 3 * 122 / 184
    delivery_ai = 3 * 5 / 181
    financed = ((99.75 + cash_ai) * 6 - coupon * 2) / 360
    assert out["last_delivery_date"] == pd.Timestamp("2023-01-05")
    assert out["implied_repo_bp"] == pytest.approx(
        (0.25 - cash_ai + coupon + delivery_ai) / financed * 10_000
    )
    assert np.isfinite(out["ctd_dv01_usd"])
    assert out["ctd_dv01_usd"] > 0


def test_point_in_time_prices_and_funding_across_dst():
    days = ["2024-03-08", "2024-03-11"]
    prices = _prices(days)
    rates = _rates(
        ("SOFR", "2024-03-07", 4.7, "2024-03-08 13:00"),
        ("SOFR", "2024-03-08", 4.8, "2024-03-11 12:00"),
        ("SOFR", "2024-03-11", 4.9, "2024-03-12 12:00"),
    )
    stamps = _marks("ZT", "2024-03-01", days)
    master = _master("2026-03-31")
    out = basis.build_panel(stamps, prices, master, _auctions(), rates)
    friday = out.loc[out["session_date"].eq(pd.Timestamp(days[0]))].set_index("snapshot")
    assert friday.loc["survey", "available_at"] == pd.Timestamp("2024-03-08 18:00Z")
    assert friday.loc["survey", "sofr_bp"] == 470
    assert friday.loc["eod", "available_at"] == pd.Timestamp("2024-03-11 17:00Z")
    assert friday.loc["eod", "sofr_bp"] == 480
    cutoff = pd.Timestamp("2024-03-08 18:00Z")
    later_prices = prices.assign(eod_px=101.0)
    later_rates = rates.assign(
        rate_pct=rates["rate_pct"].where(rates["available_at"].le(cutoff), 7)
    )
    altered = basis.build_panel(stamps, later_prices, master, _auctions(), later_rates)
    pd.testing.assert_frame_equal(
        out.loc[out["available_at"].le(cutoff)], altered.loc[altered["available_at"].le(cutoff)]
    )
    futures = pd.Series(pd.to_datetime(["2024-03-11 18:00Z", None], utc=True))
    cash_at = pd.Series(pd.to_datetime(["2024-03-11 17:00Z", "2024-03-11 17:00Z"], utc=True))
    expiry = basis.available_at(cash_at, futures)
    assert expiry.iloc[0] == futures.iloc[0]
    assert pd.isna(expiry.iloc[1])


def test_zn_grade_changes_by_delivery_month_and_reopening_issue_date():
    security = _master("2032-06-30", issue="2022-06-30", first_coupon="2022-12-31", term=10)
    assert len(basis.deliverable_basket("ZN", date(2023, 6, 1), security, _auctions())) == 1
    assert basis.deliverable_basket("ZN", date(2023, 9, 1), security, _auctions()).empty
    old_bond = _master("2035-11-15", issue="2005-11-15", first_coupon="2006-05-15", term=30).assign(
        security_type="bond"
    )
    reopening = pd.DataFrame(
        {
            "cusip": ["synthetic"],
            "reopening": [True],
            "security_type": ["note"],
            "security_term": ["10-Year"],
            "issue_date": [pd.Timestamp("2026-02-17")],
        }
    )
    assert basis.deliverable_basket("TN", date(2025, 12, 1), old_bond, reopening).empty
    basket = basis.deliverable_basket("TN", date(2026, 3, 1), old_bond, reopening)
    assert basket["eligible_from"].tolist() == [pd.Timestamp("2026-02-17")]
    earlier = basis.build_panel(
        _marks("TN", "2026-03-01", ["2026-02-16", "2026-02-17"]),
        _prices(["2026-02-16", "2026-02-17"]),
        pd.concat(
            [
                old_bond,
                _master(
                    "2035-09-15",
                    issue="2025-09-15",
                    first_coupon="2026-03-15",
                    term=10,
                    cusip="other",
                ),
            ],
            ignore_index=True,
        ),
        reopening,
        _rates(("SOFR", "2026-02-13", 4.0, "2026-02-16 13:00")),
    )
    assert earlier.loc[earlier["cusip"].eq("synthetic"), "session_date"].unique().tolist() == [
        pd.Timestamp("2026-02-17"),
    ]


def test_z3n_grade_change_enters_on_its_effective_trade_date():
    note = _master("2023-06-30", issue="2016-06-30", first_coupon="2016-12-31", term=7)
    assert basis.deliverable_basket("Z3N", date(2020, 6, 1), note, _auctions()).empty
    expanded = basis.deliverable_basket("Z3N", date(2020, 9, 1), note, _auctions())
    assert expanded["eligible_from"].tolist() == [pd.Timestamp("2020-07-13")]


@pytest.mark.parametrize(
    ("root", "month", "delivery"),
    [
        ("ZN", date(2024, 3, 1), date(2024, 3, 28)),  # CME 24-055
        ("UB", date(2021, 12, 1), date(2021, 12, 31)),  # CME 21-426
        ("ZT", date(2021, 3, 1), date(2021, 4, 5)),  # CME 21-069
        ("ZF", date(2026, 3, 1), date(2026, 4, 3)),  # CME SER-9590
    ],
)
def test_cme_clearing_delivery_dates(root, month, delivery):
    assert basis.last_delivery_date(root, month) == delivery


def _parquet(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False)


def test_mark_selection_uses_bar_end_and_the_actual_next_quarter(tmp_path: Path):
    session = date(2024, 3, 11)
    front = pd.DataFrame(
        {
            "root": ["ZT"],
            "session_date": [session],
            "front_id": [12],
            "front_symbol": ["ZTH4"],
            "second_symbol": ["ZTU4"],
        }
    )
    _parquet(front, tmp_path / "ref/v1/rolls_volume.parquet")
    starts = pd.to_datetime(
        ["2024-03-11 15:29Z", "2024-03-11 19:29Z", "2024-03-11 19:30Z"], utc=True
    )
    # After the DST change those UTC timestamps are 11:29, 15:29 and 15:30 New York.
    bars = pd.DataFrame(
        {
            "session_date": session,
            "instrument_id": 12,
            "symbol": "ZTH4",
            "ts": starts,
            "available_at": starts + pd.Timedelta(minutes=1),
            "close": [100.0, 101.0, 102.0],
        }
    )
    _parquet(bars, tmp_path / "panels/rates_1m/v2/root=ZT/year=2024/part.parquet")
    deferred = pd.concat(
        [
            bars.iloc[[1]].assign(symbol="ZTM4", instrument_id=13, close=103.0),
            bars.iloc[[1]].assign(symbol="ZTU4", instrument_id=14, close=104.0),
        ],
        ignore_index=True,
    ).rename(columns={"ts": "ts_event"})
    _parquet(
        deferred.drop(columns="available_at"),
        tmp_path / "norm/v1/ohlcv-1m/root=ZT/year=2024/part.parquet",
    )
    marks = basis.read_futures_marks(session, session, data=tmp_path).set_index(
        ["contract_position", "snapshot"]
    )
    assert marks.loc[("front", "survey"), "futures_mark_at"] == pd.Timestamp("2024-03-11 15:30Z")
    assert marks.loc[("front", "eod"), "futures_px"] == 101
    assert marks.loc[("front", "eod"), "futures_available_at"] == pd.Timestamp("2024-03-11 19:30Z")
    assert marks.loc[("next", "eod"), "symbol"] == "ZTM4"
    assert marks.loc[("next", "eod"), "futures_px"] == 103
    assert pd.isna(marks.loc[("next", "survey"), "futures_available_at"])


def test_ctd_switch_has_same_contract_and_snapshot_with_no_gap():
    days = ["2024-03-11", "2024-03-12", "2024-03-13", "2024-03-14"]
    stamps = _marks("ZT", "2024-03-01", days).assign(
        contract_position=["next", "front", "front", "front"] * 2
    )
    stamps.loc[stamps["session_date"].eq(pd.Timestamp(days[2])), "futures_available_at"] = pd.NaT
    master = pd.concat(
        [_master("2026-03-31", cusip="a"), _master("2026-03-31", cusip="b")], ignore_index=True
    )
    a, b = _prices(days, "a"), _prices(days, "b")
    b.loc[b["date"].eq(pd.Timestamp(days[0])), "eod_px"] += 1
    a.loc[a["date"].eq(pd.Timestamp(days[1])), "eod_px"] += 1
    prices = pd.concat([a, b], ignore_index=True)
    rates = _rates(("SOFR", "2024-03-07", 5.0, "2024-03-08 13:00"))
    panel = basis.build_panel(stamps, prices, master, _auctions(), rates)
    eod = panel.loc[panel["snapshot"].eq("eod")].drop_duplicates("session_date")
    assert eod["ctd_cusip"].fillna("").tolist() == ["a", "b", "", "a"]
    assert eod["ctd_switch"].isna().tolist() == [True, False, True, True]
    assert bool(eod["ctd_switch"].iloc[1])
    assert eod["n_priced"].tolist() == [2, 2, 0, 2]
    survey = panel.loc[panel["snapshot"].eq("survey")].drop_duplicates("session_date")
    assert not bool(survey["ctd_switch"].iloc[1])
    first_eod = stamps["snapshot"].eq("eod") & stamps["session_date"].eq(pd.Timestamp(days[0]))
    delayed = stamps.assign(
        futures_available_at=stamps["futures_available_at"].mask(
            first_eod, pd.Timestamp("2024-03-14 18:00Z")
        )
    )
    revised = basis.build_panel(delayed, prices, master, _auctions(), rates)
    second_eod = revised["snapshot"].eq("eod") & revised["session_date"].eq(pd.Timestamp(days[1]))
    assert revised.loc[second_eod, "ctd_switch"].isna().all()
