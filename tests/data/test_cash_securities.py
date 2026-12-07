import numpy as np
import pandas as pd
import pytest

from ustalpha.data.cash import (
    auctions_from_fiscal,
    auctions_from_treasurydirect,
    gsw_par_yield_at,
    merge_auction_sources,
    on_the_run,
    on_the_run_history,
    on_the_run_panel,
    securities_from_auctions,
    snapshot_time_profile,
    term_years,
    yield_outliers,
)


def _fiscal(
    cusip: str,
    auction: str,
    term: str = "10-Year",
    original: str | None = None,
    kind: str = "Note",
    *,
    reopening: bool = False,
    tips: bool = False,
    rate: str = "4.000000",
) -> dict[str, str]:
    return {
        "cusip": cusip,
        "auction_date": auction,
        "security_type": kind,
        "security_term": term,
        "original_security_term": original or term,
        "reopening": "Yes" if reopening else "No",
        "cash_management_bill_cmb": "No",
        "announcemt_date": auction,
        "closing_time_comp": "01:00 PM",
        "issue_date": auction,
        "original_issue_date": "null",
        "dated_date": auction,
        "original_dated_date": "null",
        "first_int_payment_date": "null",
        "maturity_date": "2036-11-15",
        "call_date": "null",
        "int_rate": rate,
        "high_yield": "4.010",
        "offering_amt": "42000000000",
        "total_accepted": "42000000000",
        "inflation_index_security": "Yes" if tips else "No",
        "floating_rate": "No",
    }


@pytest.fixture
def auction_table() -> pd.DataFrame:
    rows = [
        _fiscal("A10", "2026-02-11"),
        _fiscal("A10", "2026-03-11", "9-Year 11-Month", "10-Year", reopening=True),
        _fiscal("B10", "2026-05-06", rate="null"),
        _fiscal("B10", "2026-06-10", "9-Year 11-Month", "10-Year", reopening=True),
        _fiscal("T10", "2026-07-23", tips=True),
        _fiscal("L30", "2026-02-12", "29-Year 9-Month", kind="Bond"),
        _fiscal("BL1", "2026-02-10", "13-Week", kind="Bill", rate="null"),
    ]
    return auctions_from_fiscal(rows)


def test_term_years() -> None:
    assert term_years("10-Year") == 10
    assert term_years("9-Year 10-Month") == pytest.approx(9 + 10 / 12)
    assert term_years("13-Week") == pytest.approx(0.25)
    assert term_years("42-Day") == pytest.approx(42 / 365)
    assert np.isnan(term_years(None))
    assert np.isnan(term_years("ten years"))


def test_auction_rows_types_and_times(auction_table: pd.DataFrame) -> None:
    row = auction_table.set_index(["cusip", "auction_date"]).loc[
        ("A10", pd.Timestamp("2026-02-11"))
    ]
    assert row["security_type"] == "note"
    assert not row["reopening"]
    assert row["results_at_utc"] == pd.Timestamp("2026-02-11 18:02", tz="UTC")
    types = auction_table.drop_duplicates("cusip").set_index("cusip")["security_type"]
    assert types.to_dict() == {
        "BL1": "bill",
        "A10": "note",
        "L30": "bond",
        "B10": "note",
        "T10": "tips",
    }


def test_security_master_one_row_per_cusip(auction_table: pd.DataFrame) -> None:
    master = securities_from_auctions(auction_table).set_index("cusip")
    assert master.index.is_unique
    assert master.loc["A10", "n_auctions"] == 2
    assert master.loc["A10", "n_reopenings"] == 1
    assert master.loc["A10", "first_auction_date"] == pd.Timestamp("2026-02-11")
    assert master.loc["A10", "last_auction_date"] == pd.Timestamp("2026-03-11")
    assert master.loc["A10", "original_security_term"] == "10-Year"
    # The coupon comes from the first auction that reports one.
    assert master.loc["B10", "coupon_pct"] == 4.0
    assert master.loc["BL1", "coupon_pct"] == 0.0


def test_treasurydirect_fills_gaps_and_adds_new_auctions(auction_table: pd.DataFrame) -> None:
    taws = auctions_from_treasurydirect(
        [
            {
                "cusip": "B10",
                "competitiveAuctionCloseDate": "2026-05-06T00:00:00",
                "type": "Note",
                "securityTerm": "10-Year",
                "originalSecurityTerm": "10-Year",
                "reopening": "No",
                "issueDate": "2026-05-15T00:00:00",
                "maturityDate": "2036-05-15T00:00:00",
                "interestRate": "4.250",
                "competitiveAuctionCloseTime": "01:00 PM",
            },
            {
                "cusip": "C10",
                "competitiveAuctionCloseDate": "2026-08-12T00:00:00",
                "type": "Note",
                "securityTerm": "10-Year",
                "originalSecurityTerm": "10-Year",
                "reopening": "No",
                "issueDate": "2026-08-15T00:00:00",
                "maturityDate": "2036-08-15T00:00:00",
                "interestRate": "4.500",
                "competitiveAuctionCloseTime": "01:00 PM",
            },
        ]
    )
    merged = merge_auction_sources(auction_table, taws)
    keyed = merged.set_index(["cusip", "auction_date"])
    assert keyed.loc[("B10", pd.Timestamp("2026-05-06")), "coupon_pct"] == 4.25
    assert keyed.loc[("B10", pd.Timestamp("2026-05-06")), "source"] == "fiscaldata"
    assert keyed.loc[("C10", pd.Timestamp("2026-08-12")), "source"] == "treasurydirect"
    assert len(merged) == len(auction_table) + 1
    assert list(merged.dtypes) == list(auction_table.dtypes)
    with pytest.raises(ValueError, match="repeats auction keys"):
        merge_auction_sources(pd.concat([auction_table, auction_table.head(1)]), taws)


def test_on_the_run_uses_new_issue_auction_dates(auction_table: pd.DataFrame) -> None:
    history = on_the_run_history(10, auction_table=auction_table)
    assert list(history["cusip"]) == ["A10", "B10"]  # reopenings and TIPS do not count
    assert history["until"].iloc[0] == pd.Timestamp("2026-05-06")
    assert on_the_run("2026-05-05", 10, auction_table=auction_table) == "A10"
    assert on_the_run("2026-05-06", 10, auction_table=auction_table) == "B10"
    assert on_the_run("2026-06-30", 10, auction_table=auction_table) == "B10"
    assert on_the_run("2026-08-01", 10, kind="tips", auction_table=auction_table) == "T10"
    assert on_the_run("2026-03-01", 30, kind="bond", auction_table=auction_table) == "L30"
    assert on_the_run("2026-03-01", 0.25, kind="bill", auction_table=auction_table) == "BL1"
    with pytest.raises(ValueError, match="auctioned by"):
        on_the_run("2026-01-01", 10, auction_table=auction_table)
    with pytest.raises(ValueError, match="no new issues"):
        on_the_run_history(7, auction_table=auction_table)
    panel = on_the_run_panel(
        pd.to_datetime(["2026-01-05", "2026-05-06", "2026-02-11"]), 10, auction_table=auction_table
    )
    assert panel["date"].is_monotonic_increasing
    assert panel["cusip"].isna().iloc[0]
    assert list(panel["cusip"].iloc[1:]) == ["A10", "B10"]


def test_yield_outliers_need_both_neighbours() -> None:
    frame = pd.DataFrame(
        {
            "date": pd.to_datetime(["2026-01-05", "2026-01-06", "2026-01-07", "2026-01-08"] * 2),
            "cusip": ["X"] * 4 + ["Y"] * 4,
            "security_type": ["note"] * 8,
            "y": [4.0, 4.5, 4.01, 4.02, 4.0, 4.3, 4.6, 4.9],
        }
    )
    flagged = yield_outliers(frame, "y")
    assert list(zip(flagged["cusip"], flagged["date"].dt.day, strict=True)) == [("X", 6)]
    assert flagged["jump_prev_bp"].iloc[0] == pytest.approx(50)


def test_gsw_par_yield_interpolation() -> None:
    curve = pd.DataFrame({f"SVENPY{y:02d}": [float(y)] * 3 for y in range(1, 31)})
    out = gsw_par_yield_at(curve, pd.Series([2.5, 30.0, 0.5]))
    np.testing.assert_allclose(out[:2], [2.5, 30.0])
    assert np.isnan(out[2])


def test_snapshot_time_profile_finds_the_snapshot_minute() -> None:
    rng = np.random.default_rng(7)
    days = pd.bdate_range("2026-01-05", periods=80)
    minutes = pd.date_range("09:00", "16:59", freq="1min").time
    stamps = [pd.Timestamp.combine(d.date(), m) for d in days for m in minutes]
    local = pd.DatetimeIndex(stamps).tz_localize("America/New_York")
    price = 110 + np.cumsum(rng.normal(0, 0.01, len(local)))
    futures = pd.DataFrame(
        {
            "ts": (local - pd.Timedelta(minutes=1)).tz_convert("UTC"),
            "instrument_id": 1,
            "close": price,
        }
    )
    at_1130 = pd.Series(price, index=local).loc[lambda s: s.index.strftime("%H:%M") == "11:30"]
    cash = pd.DataFrame(
        {"date": days, "cusip": "N", "yield_pct": 4 - 0.12 * (at_1130.to_numpy() - 110)}
    )
    profile = snapshot_time_profile(cash, futures)
    best = profile.loc[profile["r2"].idxmax()]
    assert best["time_et"] == "11:30"
    assert best["r2"] == pytest.approx(1.0)
    assert best["corr"] < 0
    assert profile.set_index("time_et").loc["15:30", "r2"] < 0.9
    # A contract change between two days removes that pair.
    rolled = futures.assign(instrument_id=np.where(futures["ts"] >= local[len(local) // 2], 2, 1))
    assert snapshot_time_profile(cash, rolled)["n_days"].max() < profile["n_days"].max()
