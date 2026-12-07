"""Known-answer timing, eligibility, causality and scoring tests for batch 9."""

from datetime import UTC, date, datetime
from pathlib import Path

import pandas as pd
import pytest
from screen_evt import (
    AUC,
    REL,
    REL_ROOTS,
    Auction,
    Clock,
    Mark,
    Order,
    SessionFilters,
    _auction_orders,
    _auction_signals,
    _bar_start,
    _exclusion_counts,
    _read_auctions,
    _read_filters,
    _release_orders,
    _result,
    dealer_surprises,
    evaluate_event,
    reaction_side,
    read_marks,
    release_sides,
    surprise_threshold,
)

from ustalpha.eval.lookahead import assert_causal

DAY = date(2015, 6, 8)


@pytest.mark.parametrize(
    ("clock", "adjacent", "entry_hour", "exit_hour"),
    [
        (AUC, ("13:04", "14:54", "14:56"), (17, 5), (18, 55)),
        (REL, ("08:34", "09:54", "09:56"), (12, 35), (13, 55)),
    ],
)
def test_fills_use_exact_front_minute_and_no_bar_after_exit(
    tmp_path: Path,
    clock: Clock,
    adjacent: tuple[str, str, str],
    entry_hour: tuple[int, int],
    exit_hour: tuple[int, int],
) -> None:
    """Only the stated 1m bar's close fills, regardless of neighboring bars or second contract."""
    assert _bar_start(DAY, clock.entry) == datetime(2015, 6, 8, *entry_hour, tzinfo=UTC)
    assert _bar_start(DAY, clock.exit) == datetime(2015, 6, 8, *exit_hour, tzinfo=UTC)
    before_entry, before_exit, after_exit = adjacent
    rows = [
        (before_entry, 75.0, 42, True),
        (clock.entry, 100.0, 42, True),
        (clock.entry, 999.0, 99, False),
        (before_exit, 125.0, 42, True),
        (clock.exit, 100.63, 42, True),
        (after_exit, -999.0, 91, True),
    ]
    path = tmp_path / "bars.parquet"
    pd.DataFrame(
        [(DAY, _bar_start(DAY, t), close, contract, front) for t, close, contract, front in rows],
        columns=["session_date", "ts", "close", "instrument_id", "is_front"],
    ).to_parquet(path)
    requested = {(DAY, clock.entry), (DAY, clock.exit)}
    marks = read_marks(path, requested)
    assert marks.keys() == requested
    tape = {("ZN", *minute): mark for minute, mark in marks.items()}
    order = Order(day=DAY, root="ZN", side=1)
    event = evaluate_event(order, clock, tape, 0.25)
    assert event is not None
    assert event.gross_bp == pytest.approx(10.0)
    assert event.net_bp == pytest.approx(9.75)
    assert event.path_bp[-1] == pytest.approx(event.gross_bp)
    tape["ZN", DAY, after_exit] = Mark(close_points=999.0, instrument_id=91)
    assert evaluate_event(order, clock, tape, 0.25) == event
    del tape["ZN", DAY, clock.exit]
    tape["ZN", DAY, before_exit] = Mark(close_points=125.0, instrument_id=42)
    assert evaluate_event(order, clock, tape, 0.25) is None


def test_different_contract_at_exit_is_refused() -> None:
    """No return may bridge two dated front contracts."""
    order = Order(day=DAY, root="ZN", side=1)
    tape = {
        ("ZN", DAY, AUC.entry): Mark(close_points=100.0, instrument_id=1),
        ("ZN", DAY, AUC.exit): Mark(close_points=101.0, instrument_id=2),
    }
    with pytest.raises(ValueError, match="two front contracts"):
        evaluate_event(order, AUC, tape, 0.25)


def test_dealer_surprise_uses_previous_six_of_the_same_original_term() -> None:
    """The seventh same-term observation uses six older shares, and no current or future share."""
    dates = pd.date_range("2013-01-01 18:05", periods=36, freq="D", tz="UTC")
    auctions = pd.DataFrame(
        {
            "term": ["3-Year" if i % 2 else "5-Year" for i in range(len(dates))],
            "dealer_share": [0.5 if i % 2 else i / 64.0 for i in range(len(dates))],
        },
        index=dates,
    )
    surprise = dealer_surprises(auctions)
    assert surprise.iloc[:12].isna().all()
    assert surprise.iloc[12] == pytest.approx(7.0 / 64.0)
    assert surprise.iloc[13] == 0.0
    assert_causal(dealer_surprises, auctions)


def test_auction_calendar_and_ex_soma_denominator(tmp_path: Path) -> None:
    """Retain nominal 13:00 coupon auctions and divide dealer awards by non-SOMA awards."""
    path = tmp_path / "auctions.csv"
    path.write_text(
        "auction_date,original_security_term,inflation_index_security,floating_rate,"
        "closing_time_comp,primary_dealer_accepted,total_accepted,soma_accepted\n"
        "2010-06-04,2-Year,No,No,01:00 PM,60,240,40\n"
        "2010-06-07,3-Year,No,No,01:00 PM,60,240,40\n"
        "2010-06-08,5-Year,Yes,No,01:00 PM,60,240,40\n"
        "2010-06-09,2-Year,No,Yes,01:00 PM,60,240,40\n"
        "2010-06-10,10-Year,No,No,11:30 AM,60,240,40\n"
        "2019-01-02,30-Year,No,No,01:00 PM,60,240,40\n"
    )
    auctions = _read_auctions(path)
    assert auctions == [Auction(day=date(2010, 6, 7), term="3-Year", dealer_share=0.3)]
    assert auctions[0].root == "ZF"


def test_surprise_history_keeps_earlier_auction_on_excluded_market_day() -> None:
    """An earlier observed dealer allocation remains information on an excluded trade date."""
    days = [timestamp.date() for timestamp in pd.date_range("2014-01-02", periods=7, tz="UTC")]
    auctions = [
        Auction(day=day, term="2-Year", dealer_share=(i + 1) / 16) for i, day in enumerate(days)
    ]
    filters = SessionFilters(
        sessions=frozenset(days),
        early_closes=frozenset(),
        rolls=frozenset({days[2]}),
        statements=frozenset(),
    )
    records, base_count = _auction_signals(auctions, filters)
    assert base_count == 6
    assert len(records) == 1
    assert records[0][0].day == days[-1]
    assert records[0][1] == pytest.approx(3.5 / 16)


def test_threshold_ignores_current_and_simultaneous_auctions() -> None:
    """Both current auctions use the identical median of the 24 strictly earlier surprises."""
    dates = pd.date_range("2014-01-02 18:05", periods=26, freq="D", tz="UTC")
    dates = dates.insert(25, dates[24])
    surprises = pd.Series([i / 100 for i in range(1, 25)] + [-0.8, 0.9, 0.3], index=dates)
    threshold = surprise_threshold(surprises)
    assert threshold.iloc[:24].isna().all()
    assert threshold.iloc[24:26].to_list() == pytest.approx([0.125, 0.125])
    assert threshold.iloc[26] == pytest.approx(0.145)
    assert_causal(
        lambda frame: surprise_threshold(frame["surprise"]), surprises.to_frame("surprise")
    )


def test_auction_sides_reaction_flat_and_strict_median() -> None:
    """Dealer and reaction directions are independent, and equality misses the S2 cutoff."""
    auction = Auction(day=DAY, term="10-Year", dealer_share=0.3)
    key = ("ZN", DAY, AUC.reaction_start)
    reply = ("ZN", DAY, AUC.reaction_end)
    first = Mark(close_points=100.0, instrument_id=2)
    tape = {key: first, reply: Mark(close_points=101.0, instrument_id=2)}
    signals, _ = _auction_orders([(auction, 0.1, 0.1)], tape)
    assert signals["H1"][0].side == -1
    assert signals["S1"][0].side == 1
    assert not signals["S2"]
    tape[reply] = first
    signals, _ = _auction_orders([(auction, -0.2, 0.1)], tape)
    assert signals["S1"][0].side == 0
    assert signals["S2"][0].side == 1
    flat = evaluate_event(signals["S1"][0], AUC, {}, 0.25)
    assert flat is not None
    assert not flat.traded
    assert flat.gross_bp == flat.net_bp == 0.0


@pytest.mark.parametrize(
    ("signs", "expected"),
    [
        ((1, 1, 1, 1), (1, 0)),
        ((-1, -1, -1, -1), (-1, 0)),
        ((1, 1, 1, 0), (0, 0)),
        ((0, -1, 1, 0), (0, -1)),
        ((-1, 1, -1, -1), (0, 1)),
        ((1, -1, 0, -1), (0, 0)),
        ((None, -1, 1, 1), None),
    ],
)
def test_release_agreement_and_opposite_sign_rule(
    signs: tuple[int | None, ...], expected: tuple[int, int] | None
) -> None:
    """The agreement filter needs four same nonzero signs and a fade needs a true opposite."""
    assert release_sides(dict(zip(REL_ROOTS, signs, strict=True))) == expected


def test_release_reaction_ends_before_the_entry_bar() -> None:
    """A contradictory move in the entry or later bars cannot alter release agreement."""
    tape = {
        (root, DAY, minute): Mark(close_points=points, instrument_id=1)
        for root in REL_ROOTS
        for minute, points in (
            (REL.reaction_start, 100.0),
            (REL.reaction_end, 101.0),
            (REL.entry, 50.0),
        )
    }
    assert release_sides({root: reaction_side(tape, root, DAY, REL) for root in REL_ROOTS}) == (
        1,
        0,
    )
    orders, _ = _release_orders([DAY], tape)
    assert orders == {
        "H1": [Order(day=DAY, root="ZN", side=1)],
        "S1": [],
        "S2": [Order(day=DAY, root="ZF", side=1)],
    }
    del tape["ZB", DAY, REL.reaction_end]
    assert release_sides({root: reaction_side(tape, root, DAY, REL) for root in REL_ROOTS}) is None


def test_release_feature_is_causal() -> None:
    """Later event reactions cannot change already completed release decisions."""
    data = pd.DataFrame(
        {"ZT": [1, 0, -1] * 8, "ZF": [1, -1, -1] * 8, "ZN": [1, 1, -1] * 8, "ZB": [1, 0, -1] * 8},
        index=pd.date_range("2015-01-01 13:35", periods=24, freq="D", tz="UTC"),
    )

    def decide(reactions: pd.DataFrame) -> pd.DataFrame:
        sides = [
            release_sides(dict(zip(REL_ROOTS, row, strict=True)))
            for row in reactions.loc[:, list(REL_ROOTS)].itertuples(index=False, name=None)
        ]
        return pd.DataFrame(sides, index=reactions.index, columns=["follow", "fade"])

    assert_causal(decide, data)


def test_common_exclusions_use_all_rolls_and_fomc_statements_only(tmp_path: Path) -> None:
    """Exclude early-close, roll, FOMC statement and missing sessions, with disjoint counts."""
    days = [date(2018, 12, i) for i in range(10, 17)]
    pd.DataFrame(
        {"session_date": days[:6], "has_last_hour": [True, False, True, True, True, True]}
    ).to_parquet(tmp_path / "sessions.parquet")
    pd.DataFrame(
        {
            "session_date": [days[2], days[4], days[5]],
            "root": ["UB", "ZN", "ZF"],
            "rolled": [True, False, False],
        }
    ).to_parquet(tmp_path / "rolls.parquet")
    calendars = tmp_path / "calendars"
    calendars.mkdir()
    (calendars / "fomc_dates.csv").write_text(
        f"date,kind\n{days[1]},statement\n{days[3]},statement\n{days[4]},minutes\n2019-01-01,statement\n"
    )
    filters = _read_filters(tmp_path)
    assert filters.statements == {days[1], days[3]}
    assert _exclusion_counts(days, filters) == {
        "calendar_events": 7,
        "no_session": 1,
        "early_close": 1,
        "roll": 1,
        "fomc_statement": 1,
        "after_session_exclusions": 3,
    }


def test_eligible_flat_counts_once_and_costs_nothing() -> None:
    """Event and trade denominators differ when a selected reaction is exactly zero."""
    days = [date(2015, 6, i) for i in range(8, 15)]
    orders = [Order(day=day, root="ZN", side=int(i != 0)) for i, day in enumerate(days)]
    tape = {
        ("ZN", day, minute): Mark(close_points=points, instrument_id=1)
        for i, day in enumerate(days)
        for minute, points in ((AUC.entry, 100.0), (AUC.exit, 100.0 + i * 0.63))
    }
    result = _result(orders, AUC, tape, {"ZN": 1.0})
    assert result.summary.n == 7
    assert result.summary.n_trades == 6
    assert result.summary.net_bp_per_event == pytest.approx(204.0 / 7)
    assert result.summary.net_bp_per_trade == pytest.approx(34.0)
    assert result.largest_event_share_net == pytest.approx(59.0 / 204)
    assert result.without_best_five.net_bp_per_event == pytest.approx(4.5)
