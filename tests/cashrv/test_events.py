from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import dated, events, pnl
from ustalpha.cashrv.windows import ny_clock
from ustalpha.eval.lookahead import assert_causal


@pytest.mark.parametrize(
    ("month", "notice", "enter", "due"),
    [
        ("2019-06-01", "2019-05-31", "2019-05-16", "2019-05-30"),
        ("2019-12-01", "2019-11-29", "2019-11-14", "2019-11-27"),
        ("2020-12-01", "2020-11-30", "2020-11-13", "2020-11-27"),
    ],
)
def test_delivery_notice_offsets(month, notice, enter, due):
    days = events.event_calendar(date(2018, 1, 2), date(2020, 12, 31))
    event = events.delivery_window(date.fromisoformat(month), days)
    assert [d.isoformat() for d in (event.notice, event.entry, event.due)] == [
        notice,
        enter,
        due,
    ]


def _issue_tape():
    auction = pd.DatetimeIndex(
        [
            "2019-02-06",
            "2019-03-12",
            "2019-04-10",
            "2019-05-08",
            "2019-06-12",
            "2019-07-10",
            "2019-08-07",
            "2019-09-11",
            "2019-10-09",
            "2019-11-06",
            "2019-12-11",
            "2020-01-08",
        ]
    )
    issue = pd.DatetimeIndex(
        [
            "2019-02-15",
            "2019-03-15",
            "2019-04-15",
            "2019-05-15",
            "2019-06-17",
            "2019-07-15",
            "2019-08-15",
            "2019-09-16",
            "2019-10-15",
            "2019-11-15",
            "2019-12-16",
            "2020-01-15",
        ]
    )
    return pd.DataFrame(
        {
            "cusip": list("AAABBBCCCDDD"),
            "auction_date": auction,
            "issue_date": issue,
            "term_years": 10.0,
            "security_type": "note",
            "reopening": np.tile([False, True, True], 4),
            "cash_management_bill": False,
        },
        index=ny_clock(auction.date, 13, 2),
    )


def test_issue_mapping_ignores_reopenings_and_the_when_issued_bond():
    tape = _issue_tape()
    state = events.new_coupon_issues(tape.assign(results_at_utc=tape.index))
    assert events.old_otr_at(state, date(2019, 5, 14)).loc[10, "cusip"] == "A"
    replacement = events.old_otr_at(state, date(2019, 5, 15)).loc[10]
    assert replacement["cusip"] == "B"
    assert replacement["old_cusip"] == "A"
    assert events.old_otr_at(state, date(2019, 8, 15)).loc[10, "old_cusip"] == "B"
    late = state.copy()
    late.loc[late["cusip"].eq("B"), "results_at_utc"] = ny_clock([date(2019, 5, 15)], 13, 1)[0]
    assert events.old_otr_at(late, date(2019, 5, 15)).loc[10, "cusip"] == "A"


def test_issue_mapping_is_causal():
    def map_issue(tape):
        state = events.new_coupon_issues(tape.assign(results_at_utc=tape.index))
        output = [
            events.old_otr_at(state, day).reindex([10])["cusip"].fillna("none").iloc[0]
            for day in tape.index.tz_convert("America/New_York").date
        ]
        return pd.Series(output, index=tape.index, name="on_the_run")

    assert_causal(map_issue, _issue_tape())


def test_old_otr_entries_hold_the_named_predecessor_through_calendar_offset():
    tape = _issue_tape()
    auction = tape.assign(results_at_utc=tape.index)
    start, end = date(2019, 11, 1), date(2019, 12, 31)
    calendar = events.event_calendar(start, end)
    entry = date(2019, 11, 22)  # Five cash sessions after Friday Nov. 15.
    survey = pd.DataFrame(
        {
            "date": [entry, entry],
            "cusip": ["C", "D"],
            "root": "TN",
            "stale": False,
            "maturity": [pd.Timestamp("2029-08-15"), pd.Timestamp("2029-11-15")],
            "eod_px": [np.nan, 100.0],
        }
    )
    risk = pd.DataFrame(
        {"maturity": [pd.Timestamp("2029-11-15")], "duration": [8.9]},
        index=pd.MultiIndex.from_tuples([(entry, "TN")], names=["date", "root"]),
    )
    result = events.old_otr_entries(auction, survey, risk, calendar, start=start, end=end, offset=5)
    assert len(result.entries) == 1
    expected = result.entries[0].entry
    assert expected.cusip == "C"
    assert expected.entry_day == entry
    assert expected.due == date(2019, 12, 9)  # Thanksgiving skipped, early Friday counted.
    assert (
        events.old_otr_entries(
            auction,
            survey.assign(eod_px=[999.0, 2.0]),
            risk,
            calendar,
            start=start,
            end=end,
            offset=5,
        )
        == result
    )


def _basis_tape():
    day = date(2020, 2, 14)
    clock = ny_clock([day] * 3, 13)
    return pd.DataFrame(
        {
            "root": "ZN",
            "session_date": pd.Timestamp(day),
            "symbol": "ZNH0",
            "contract_month": pd.Timestamp("2020-03-01"),
            "contract_position": "front",
            "cusip": ["A", "B", "LATE"],
            "ctd_cusip": ["A", "A", "LATE"],
            "maturity": pd.Timestamp("2027-02-15"),
            "n_implied_repo": 2,
            "n_deliverables": 2,
            "futures_dv01_usd": 72.0,
            "implied_repo_bp": [350.0, 345.0, 999.0],
            "conversion_factor": [0.83, 0.82, 0.80],
            "gross_basis_pts": 0.2,
            "futures_mark_at": ny_clock([day] * 3, 11, 30),
            "available_at": clock + pd.to_timedelta([0, 0, 1], unit="s"),
        }
    )


def test_delivery_selection_freezes_public_ctd_cf_and_ignores_eod():
    day = date(2020, 2, 14)
    event = events.Delivery(
        month=date(2020, 3, 1),
        notice=date(2020, 2, 28),
        entry=day,
        due=date(2020, 2, 27),
    )
    survey = pd.DataFrame(
        {"date": [day, day], "cusip": ["A", "LATE"], "stale": False, "eod_px": [np.nan, 80.0]}
    )
    basis = _basis_tape()
    got = events.ctd_entries(
        [event], basis, survey, pd.DataFrame(), pd.DataFrame(), futures_hedge=True
    )
    assert len(got.entries) == 1
    e = got.entries[0]
    assert e.repo_gap == "gap ≤ 5 bp"
    assert e.entry.cusip == "A"
    assert e.entry.basis_hedge == pnl.BasisHedge(
        symbol="ZNH0",
        conversion_factor=0.83,
        dv01_bp=7.2,
    )
    mutated = basis.copy()
    mutated.loc[mutated["cusip"].eq("LATE"), "implied_repo_bp"] *= 1_000
    assert (
        events.ctd_entries(
            [event],
            mutated,
            survey.assign(eod_px=1.0),
            pd.DataFrame(),
            pd.DataFrame(),
            futures_hedge=True,
        )
        == got
    )


def test_delivery_cash_bracket_uses_nearest_timely_eligible_nondeliverables():
    day = date(2020, 2, 14)
    event = events.Delivery(
        month=date(2020, 3, 1),
        notice=date(2020, 2, 28),
        entry=day,
        due=date(2020, 2, 27),
    )
    survey = pd.DataFrame(
        {
            "date": day,
            "cusip": ["A", "WIDE_LO", "LOW", "B", "STALE", "HIGH", "WIDE_HI"],
            "maturity_years": [7.0, 4.0, 6.0, 6.9, 7.1, 7.4, 9.0],
            "stale": [False, False, False, False, True, False, False],
            "eod_px": [np.nan, 100, np.nan, 100, 100, np.nan, 100],
        }
    )
    basis = _basis_tape().assign(last_delivery_date=pd.Timestamp("2020-03-31"))
    auctions = _issue_tape().assign(announcement_date=lambda t: t["auction_date"])
    securities = basis.loc[basis["cusip"].isin(["A", "B"]), ["cusip", "maturity"]].assign(
        security_type="note",
        term_years=10,
        coupon_pct=2,
        issue_date=pd.Timestamp("2017-02-15"),
        dated_date=pd.Timestamp("2017-02-15"),
        first_coupon_date=pd.Timestamp("2017-08-15"),
        call_date=pd.NaT,
    )
    result = events.ctd_entries([event], basis, survey, securities, auctions, futures_hedge=False)
    assert len(result.entries) == 1
    assert result.entries[0].entry.fair == pnl.FairHedge(
        nearest="LOW", shorter="LOW", longer="HIGH"
    )
    assert (
        events.ctd_entries(
            [event], basis, survey.assign(eod_px=1.0), securities, auctions, futures_hedge=False
        )
        == result
    )


def test_survey_cutoff_and_completed_minutes_are_causal():
    earliest = date(2020, 2, 3)
    days = tuple(pd.bdate_range(earliest, periods=12).date)
    series = (
        pd.concat(
            [
                _basis_tape().assign(
                    session_date=pd.Timestamp(day),
                    futures_mark_at=ny_clock([day] * 3, 11, 30),
                    available_at=ny_clock([day] * 3, 13) + pd.to_timedelta([0, 0, 1], unit="s"),
                )
                for day in days
            ],
            ignore_index=True,
        )
        .set_index("available_at")
        .sort_index()
    )

    def winner(rows):
        known = events.known_survey(rows.assign(available_at=rows.index)).loc[
            lambda f: f["cusip"].eq(f["ctd_cusip"])
        ]
        return known["conversion_factor"]

    assert_causal(winner, series)
    late_bar = _basis_tape().assign(futures_mark_at=ny_clock([earliest] * 3, 11, 31))
    assert events.known_survey(late_bar).empty


def test_front_roll_keeps_dated_prices_on_each_side():
    days = tuple(pd.bdate_range("2020-02-24", periods=3).date)
    marks = pd.DataFrame(
        {
            "root": "ZN",
            "session_date": [days[0], days[1], days[1], days[2]],
            "symbol": ["ZNH0", "ZNH0", "ZNM0", "ZNM0"],
            "snapshot": "afternoon",
            "mark_px": [100.0, 101.0, 110.0, 112.0],
            "mark_at": ny_clock([days[0], days[1], days[1], days[2]], 15, 30),
        }
    )
    front = marks.iloc[[0, 2, 3]]
    risk = front.set_index(["session_date", "root"])[["symbol"]].assign(dv01_bp=5.0)
    held = dated.rolled_front_paths(
        marks, front[["root", "session_date", "symbol"]], risk, days, ["ZN"]
    )["ZN"]
    assert held["roll_out"].tolist() == [False, True, False]
    np.testing.assert_allclose(pnl.futures_path(held, pd.Index(days)), [0, 20, 40])
    np.testing.assert_allclose(pnl.futures_path(held, pd.Index(days[1:])), [0, 40])
    dated_contract = dated.dated_paths(marks)["ZNH0"]
    assert not dated_contract["roll_out"].any()
    assert dated_contract["mark_px"].tolist() == [100.0, 101.0]
