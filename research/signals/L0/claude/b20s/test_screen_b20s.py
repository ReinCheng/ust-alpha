"""Known-answer tests of the batch-20 E1-E4 screen: event calendars and decision-time causality.

Run: ``uv run --locked pytest -q research/signals/L0/claude/b20s``. Synthetic data only.
"""

import importlib.util
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b20s.py")
    spec = importlib.util.spec_from_file_location("l0b20s_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


M = _load()
SESSIONS = [d.date() for d in pd.bdate_range("2019-01-02", "2019-04-30")]


def _ny(day: date, hour: int, minute: int = 0) -> pd.Timestamp:
    """New York wall clock as a UTC timestamp."""
    return (
        pd.Timestamp(day.isoformat())
        .replace(hour=hour, minute=minute)
        .tz_localize("America/New_York")
        .tz_convert("UTC")
    )


def _quotes(*pairs: tuple[date, str]) -> frozenset[tuple[date, str]]:
    return frozenset(pairs)


# ---------------------------------------------------------------- month-end sessions


def test_month_end_sessions_are_last_session_of_each_month() -> None:
    """2019: Jan 31 (Thu), Feb 28 (Thu), Mar 29 (Fri), Apr 30 (Tue)."""
    ends = M.month_end_positions(SESSIONS)
    assert {k: SESSIONS[v] for k, v in ends.items()} == {
        (2019, 1): date(2019, 1, 31),
        (2019, 2): date(2019, 2, 28),
        (2019, 3): date(2019, 3, 29),
        (2019, 4): date(2019, 4, 30),
    }
    assert SESSIONS[ends[(2019, 3)] - 5] == date(2019, 3, 22)
    assert SESSIONS[ends[(2019, 1)] + 3] == date(2019, 2, 5)


def test_month_end_respects_a_holiday_gap() -> None:
    """Dropping the last weekday makes the previous session the month end."""
    sessions = [d for d in SESSIONS if d != date(2019, 3, 29)]
    assert sessions[M.month_end_positions(sessions)[(2019, 3)]] == date(2019, 3, 28)


def test_month_end_rejects_unsorted_sessions() -> None:
    """Session lists must be unique and ascending."""
    with pytest.raises(ValueError, match="ascending"):
        M.month_end_positions([date(2019, 1, 3), date(2019, 1, 2)])


def test_session_at_bounds() -> None:
    """Out-of-range positions give None."""
    assert M.session_at(SESSIONS, -1) is None
    assert M.session_at(SESSIONS, len(SESSIONS)) is None
    assert M.session_at(SESSIONS, 0) == date(2019, 1, 2)


# ---------------------------------------------------------------- decision-time causality


def _prices() -> pd.DataFrame:
    day = date(2019, 3, 22)
    return pd.DataFrame(
        {
            "date": pd.to_datetime([day, day, day, day]),
            "cusip": ["A", "B", "C", "D"],
            "buy_px": [100.0, 99.0, np.nan, 101.0],
            "eod_px": [100.1, 99.1, 98.0, 101.0],
            "buy_sell_available_at": [
                _ny(day, 13),
                _ny(day, 13),
                _ny(day, 13),
                _ny(day, 13, 1),
            ],
        }
    )


def test_quotes_use_only_buy_prices_released_by_1300() -> None:
    """A at 13:00 counts, C has no buy price, D is released at 13:01."""
    assert M.decision_quotes(_prices()) == {(date(2019, 3, 22), "A"), (date(2019, 3, 22), "B")}


def test_quotes_ignore_end_of_day_prices() -> None:
    """Perturbing eod_px (15:30, released the next day) leaves the decision set unchanged."""
    base = _prices()
    shocked = base.assign(eod_px=base["eod_px"] * 0 + 1.0)
    assert M.decision_quotes(base) == M.decision_quotes(shocked)


def test_entry_events_unchanged_by_later_quotes() -> None:
    """Adding quotes dated after ME-5 cannot change an E1 entry decided at ME-5."""
    issues = _issues()
    early = _quotes((date(2019, 3, 22), "N3"))
    later = early | {(date(2019, 3, 29), "N3"), (date(2019, 3, 29), "N2E")}
    a = M.index_entry_events(issues, SESSIONS, early)
    b = M.index_entry_events(issues, SESSIONS, later)
    pd.testing.assert_frame_equal(a, b)


# ---------------------------------------------------------------- E1 index entry


def _auctions() -> pd.DataFrame:
    rows = [
        # cusip, auction, issue, type, term, reopening, cmb, original term
        ("N3", "2019-03-12", "2019-03-15", "note", 3.0, False, False, "3-Year"),
        ("N2E", "2019-03-26", "2019-03-29", "note", 2.0, False, False, "2-Year"),
        ("N2A", "2019-02-26", "2019-03-01", "note", 2.0, False, False, "2-Year"),
        ("N10R", "2019-03-13", "2019-03-15", "note", 10.0, True, False, "10-Year"),
        ("N7R", "2019-03-26", "2019-04-01", "note", 7.0, True, False, "7-Year"),
        ("T5", "2019-03-21", "2019-03-29", "tips", 5.0, False, False, "5-Year"),
        ("B30R", "2019-04-11", "2019-04-15", "bond", 30.0, True, False, "30-Year"),
        ("N3B", "2019-04-09", "2019-04-15", "note", 3.0, False, False, "3-Year"),
        ("N4", "2019-03-05", "2019-03-08", "note", 4.0, False, False, "4-Year"),
    ]
    frame = pd.DataFrame(
        rows,
        columns=[
            "cusip",
            "auction_date",
            "issue_date",
            "security_type",
            "term_years",
            "reopening",
            "cash_management_bill",
            "original_security_term",
        ],
    )
    return frame.assign(
        auction_date=pd.to_datetime(frame["auction_date"]),
        issue_date=pd.to_datetime(frame["issue_date"]),
        total_accepted_usd=1e10,
        security_term=frame["original_security_term"],
    )


def _issues() -> pd.DataFrame:
    return M.new_issues(_auctions())


def test_new_issues_exclude_reopenings_tips_and_odd_terms() -> None:
    """Only first issues of nominal 2-30y tenors survive."""
    assert sorted(_issues()["cusip"]) == ["N2A", "N2E", "N3", "N3B"]


def test_index_entry_takes_issue_month_and_me5_price() -> None:
    """N3 (issued 15 Mar) enters at ME-5 = 22 Mar; N2E (issued 29 Mar) has no ME-5 price."""
    quoted = _quotes(
        (date(2019, 3, 22), "N3"),
        (date(2019, 3, 22), "N2A"),
        (date(2019, 4, 23), "N3B"),
    )
    events = M.index_entry_events(_issues(), SESSIONS, quoted).set_index("cusip")
    assert sorted(events.index) == ["N2A", "N3", "N3B"]
    assert events.loc["N3", "entry"] == date(2019, 3, 22)
    assert events.loc["N3", "exit_h1"] == date(2019, 3, 29)
    assert events.loc["N3", "exit_s1"] == date(2019, 4, 3)
    # A 2-year issued 1 March (February ended on a weekend) enters at the March rebalance.
    assert events.loc["N2A", "month"] == "2019-03"
    assert events.loc["N3B", "entry"] == date(2019, 4, 23)


def test_index_entry_requires_a_price() -> None:
    """Without a decision-time price on ME-5 there is no event."""
    assert M.index_entry_events(_issues(), SESSIONS, frozenset()).empty


# ---------------------------------------------------------------- E2 index exit


@pytest.mark.parametrize(
    ("maturity", "month"),
    [
        (date(2020, 1, 31), (2019, 2)),  # exactly one year left on 31 Jan: leaves in February
        (date(2020, 1, 15), (2019, 1)),
        (date(2020, 2, 29), (2019, 3)),
        (date(2019, 12, 31), (2019, 1)),
        (date(2020, 3, 31), (2019, 4)),
    ],
)
def test_index_exit_month(maturity: date, month: tuple[int, int]) -> None:
    """The month in which remaining maturity first drops below one year."""
    assert M.index_exit_month(maturity) == month


def test_index_exit_events_dates() -> None:
    """H1 buys at ME and exits ME+5; S1 enters ME-5; unpriced legs give None."""
    nominal = pd.DataFrame(
        {"cusip": ["X", "Y"], "maturity": [date(2020, 2, 15), date(2021, 6, 30)], "tenor": [5, 2]}
    )
    quoted = _quotes((date(2019, 2, 28), "X"))
    events = M.index_exit_events(nominal, SESSIONS, quoted)
    assert list(events["cusip"]) == ["X"]
    row = events.iloc[0]
    assert row["month"] == "2019-02"
    assert row["entry_h1"] == date(2019, 2, 28)
    assert row["exit_h1"] == date(2019, 3, 7)
    assert row["entry_s1"] is None
    assert row["exit_s1"] == date(2019, 2, 28)


# ---------------------------------------------------------------- E3 reopenings


def test_reopenings_of_10_20_30_year_issues_only() -> None:
    """The 7-year reopening (in a 5-year auction) is excluded."""
    events = M.reopening_events(_auctions())
    assert list(events["cusip"]) == ["N10R", "B30R"]
    assert events.iloc[0]["issue_date"] == date(2019, 3, 15)
    assert events.iloc[0]["auction_date"] == date(2019, 3, 13)


# ---------------------------------------------------------------- E4 new issues


def test_new_issue_first_priced_session_and_next_auction() -> None:
    """N3 is priced from its issue date; N3B the next 3-year caps N3's hold."""
    quoted = _quotes((date(2019, 3, 15), "N3"), (date(2019, 4, 16), "N3B"))
    events = M.new_issue_events(_issues(), SESSIONS, quoted).set_index("cusip")
    assert events.loc["N3", "entry"] == date(2019, 3, 15)
    assert events.loc["N3", "next_auction"] == date(2019, 4, 9)
    assert events.loc["N3B", "entry"] == date(2019, 4, 16)
    assert events.loc["N3B", "next_auction"] is None


def test_new_issue_needs_price_within_five_sessions() -> None:
    """A first price six sessions after issue does not count."""
    late = _quotes((date(2019, 3, 25), "N3"))
    events = M.new_issue_events(_issues(), SESSIONS, late)
    assert "N3" not in set(events["cusip"])


def test_new_issue_before_window_is_skipped() -> None:
    """An issue dated before the first session never enters on the first session."""
    sessions = [d for d in SESSIONS if d >= date(2019, 3, 18)]
    quoted = _quotes((date(2019, 3, 18), "N3"))
    assert "N3" not in set(M.new_issue_events(_issues(), sessions, quoted)["cusip"])


def test_capped_due() -> None:
    """20 sessions unless the next same-tenor auction comes first; None past the end."""
    entry = date(2019, 3, 15)
    assert M.capped_due(SESSIONS, entry, 20, None) == date(2019, 4, 12)
    assert M.capped_due(SESSIONS, entry, 20, date(2019, 4, 9)) == date(2019, 4, 9)
    assert M.capped_due(SESSIONS, entry, 10, date(2019, 4, 9)) == date(2019, 3, 29)
    assert M.capped_due(SESSIONS, date(2019, 4, 25), 20, None) is None


def test_hedge_root_map() -> None:
    """18b hedge buckets by remaining maturity."""
    assert [M.hedge_root(y) for y in (1.9, 3.5, 6.0, 8.0, 9.8, 19.0, 29.5)] == [
        "ZT",
        "ZF",
        "ZF",
        "ZN",
        "TN",
        "ZB",
        "UB",
    ]


# ---------------------------------------------------------------- CTD DV01 source


def _marks() -> pd.DataFrame:
    days = [date(2019, 2, 26), date(2019, 2, 27), date(2019, 2, 28)]
    return pd.DataFrame(
        {
            "symbol": ["ZNH9", "ZNH9", "ZNH9"],
            "roll_out": [False, True, False],
            "next_symbol": [None, "ZNM9", None],
            "dv01_bp": [7.0, 7.0, 7.0],
        },
        index=pd.Index(days, name="session_date"),
    )


def _basis_rows() -> pd.DataFrame:
    rows = [
        (date(2019, 2, 26), "ZNH9", "survey", 80.0, _ny(date(2019, 2, 26), 13)),
        (date(2019, 2, 26), "ZNM9", "eod", 79.0, _ny(date(2019, 2, 27), 13)),
        (date(2019, 2, 27), "ZNM9", "survey", 78.0, _ny(date(2019, 2, 27), 13, 5)),
        (date(2019, 2, 28), "ZNH9", "survey", 77.0, _ny(date(2019, 3, 1), 13)),
    ]
    return pd.DataFrame(
        rows, columns=["session_date", "symbol", "snapshot", "futures_dv01_usd", "available_at"]
    )


def test_ctd_dv01_sources_and_units() -> None:
    """Survey by 13:00, else the prior 15:30 snapshot of the held contract, else synthetic."""
    dv01, source = M.ctd_dv01_bp(_marks(), _basis_rows(), "ZN")
    assert list(source) == ["survey", "prior_eod", "synthetic"]
    # USD per 100k face -> price bp per 100: 80 / 100,000 x 10,000 = 8.0
    assert dv01.iloc[0] == pytest.approx(8.0)
    # Roll session: the next contract (ZNM9) is held after the mark; its 13:05 survey is too late.
    assert dv01.iloc[1] == pytest.approx(7.9)
    assert dv01.iloc[2] == pytest.approx(7.0)


def test_ctd_dv01_is_causal() -> None:
    """Rows released after 13:00 on the session do not change that session's value."""
    base = _basis_rows()
    late = pd.DataFrame(
        [(date(2019, 2, 28), "ZNH9", "survey", 1.0, _ny(date(2019, 2, 28), 13, 1))],
        columns=base.columns,
    )
    a, _ = M.ctd_dv01_bp(_marks(), base, "ZN")
    b, _ = M.ctd_dv01_bp(_marks(), pd.concat([base.iloc[:3], late]), "ZN")
    pd.testing.assert_series_equal(a, b)


def test_two_year_face_is_200k() -> None:
    """ZT DV01 uses a USD 200k face."""
    marks = _marks().iloc[:1].assign(symbol="ZTH9")
    rows = _basis_rows().iloc[:1].assign(symbol="ZTH9")
    dv01, _ = M.ctd_dv01_bp(marks, rows, "ZT")
    assert dv01.iloc[0] == pytest.approx(4.0)


# ---------------------------------------------------------------- statistics helpers


def test_year_sums_and_ex_spring() -> None:
    """Calendar-year sums and the March-April 2020 exclusion."""
    idx = pd.Index([date(2018, 5, 1), date(2019, 5, 1), date(2020, 3, 2), date(2020, 6, 1)])
    series = pd.Series([1.0, 2.0, 10.0, 3.0], index=idx)
    assert M.year_sums(series) == {2018: 1.0, 2019: 2.0, 2020: 13.0}
    assert M.ex_spring(series) == 6.0
