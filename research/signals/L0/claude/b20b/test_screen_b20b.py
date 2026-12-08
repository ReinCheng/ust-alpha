"""Known-answer tests of the L0 batch-20b IDXOUT-1 screen (exit month, hedges, causality).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b20b``. Synthetic data only.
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
    path = Path(__file__).with_name("screen_b20b.py")
    spec = importlib.util.spec_from_file_location("l0b20b_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
ME = date(2018, 11, 30)
NOTE = "MARKET BASED NOTE"
BILL = "MARKET BASED BILL"


def _ny(day: date, hour: int) -> pd.Timestamp:
    local = pd.Timestamp(day) + pd.Timedelta(hours=hour)
    return local.tz_localize("America/New_York").tz_convert("UTC")


def _row(
    cusip: str, kind: str, maturity: str, day: date = ME, **extra: object
) -> dict[str, object]:
    return {
        "date": pd.Timestamp(day),
        "cusip": cusip,
        "type_raw": kind,
        "coupon_pct": 0.0 if kind == BILL else 1.5,
        "maturity": pd.Timestamp(maturity),
        "call_date": pd.NaT,
        "buy_px": 99.0,
        "sell_px": 98.9,
        "eod_px": 99.0,
        "buy_sell_available_at": _ny(day, 13),
        "eod_available_at": _ny(day, 37),
        **extra,
    }


def _book() -> pd.DataFrame:
    rows = [
        _row("EXIT15", NOTE, "2019-11-15"),  # below 1y from 2018-11-16: exits Nov 2018
        _row("EXIT30", NOTE, "2019-11-30"),  # below 1y from 2018-12-01: exits Dec 2018
        _row("GONE", NOTE, "2019-10-15"),  # exited at the end of October 2018
        _row("STAY_A", NOTE, "2019-12-31"),
        _row("STAY_B", NOTE, "2020-01-15"),
        _row("FAR", NOTE, "2020-08-15"),  # more than 1.5 years: not a stayer
        _row("BILL_A", BILL, "2019-11-07"),
        _row("BILL_B", BILL, "2019-11-21"),
        _row("BILL_C", BILL, "2019-10-24"),
        _row("CMB", BILL, "2019-11-14"),
        _row("NOQUOTE", BILL, "2019-11-15", buy_px=np.nan),
    ]
    return pd.DataFrame(rows)


@pytest.mark.parametrize(
    ("maturity", "expected"),
    [
        (date(2019, 11, 15), date(2018, 11, 1)),
        (date(2019, 1, 31), date(2018, 2, 1)),
        (date(2019, 2, 28), date(2018, 3, 1)),
        (date(2019, 3, 31), date(2018, 4, 1)),
        (date(2020, 2, 29), date(2019, 3, 1)),
        (date(2019, 11, 1), date(2018, 11, 1)),
        (date(2019, 10, 31), date(2018, 11, 1)),
    ],
)
def test_exit_month_known_answers(maturity: date, expected: date) -> None:
    """The month in which remaining maturity first drops below one calendar year."""
    assert M.exit_month(maturity) == expected


def test_month_ends_pick_last_session() -> None:
    """ME is the last survey session of each month."""
    days = [date(2018, 11, 28), date(2018, 11, 30), date(2018, 12, 3), date(2018, 12, 31)]
    assert M.month_ends(days) == (date(2018, 11, 30), date(2018, 12, 31))


def test_exiting_notes_select_only_this_month() -> None:
    """Only the note crossing one year during November exits at November's ME."""
    out = M.exiting_notes(_book(), ME)
    assert list(out["cusip"]) == ["EXIT15"]


def test_matched_bill_nearest_regular_quoted() -> None:
    """Nearest-maturity bill with a 13:00 quote, excluding CMBs; ties go to the earlier maturity."""
    book = _book()
    due = date(2018, 12, 7)
    assert M.matched_bill(book, ME, date(2019, 11, 15), due, frozenset({"CMB"})) == "BILL_B"
    # Without the CMB exclusion the 1-day-away CMB wins.
    assert M.matched_bill(book, ME, date(2019, 11, 15), due, frozenset()) == "CMB"
    # Equal 7-day gaps (11-07 and 11-21 around 11-14): the earlier maturity wins.
    assert M.matched_bill(book, ME, date(2019, 11, 14), due, frozenset({"CMB"})) == "BILL_A"


def test_matched_stayer_nearest_index_member() -> None:
    """The stayer must stay in the index past ME and have at most 1.5 years left."""
    book = _book()
    # EXIT30 exits next month, so it is a stayer at November's ME and is nearest.
    assert M.matched_stayer(book, ME, date(2019, 11, 15)) == "EXIT30"
    without = book.loc[book["cusip"].ne("EXIT30")]
    assert M.matched_stayer(without, ME, date(2019, 11, 15)) == "STAY_A"
    only_far = book.loc[book["cusip"].isin(["EXIT15", "FAR", "GONE"])]
    assert M.matched_stayer(only_far, ME, date(2019, 11, 15)) is None


def test_selection_is_causal_at_1300() -> None:
    """EOD prices of ME, BUY quotes released after 13:00 and later rows cannot change choices."""
    book = _book()
    later = pd.DataFrame([_row("NEWBILL", BILL, "2019-11-15", day=date(2018, 12, 3))])
    base = (
        list(M.exiting_notes(book, ME)["cusip"]),
        M.matched_bill(book, ME, date(2019, 11, 15), date(2018, 12, 7), frozenset({"CMB"})),
        M.matched_stayer(book, ME, date(2019, 11, 15)),
    )
    late = _row("LATEBILL", BILL, "2019-11-15")
    late["buy_sell_available_at"] = _ny(ME, 14)
    shocked = pd.concat(
        [book.assign(eod_px=book["eod_px"] * 0.5), later, pd.DataFrame([late])],
        ignore_index=True,
    )
    after = (
        list(M.exiting_notes(shocked, ME)["cusip"]),
        M.matched_bill(shocked, ME, date(2019, 11, 15), date(2018, 12, 7), frozenset({"CMB"})),
        M.matched_stayer(shocked, ME, date(2019, 11, 15)),
    )
    assert base == after


def test_due_date_moves_past_early_close() -> None:
    """ME+5 survey sessions, moved to the next full session; None past the calendar."""
    sessions = list(pd.bdate_range("2018-11-26", periods=12).date)
    full = [d for d in sessions if d != sessions[9]]
    assert M.due_date(sessions, full, sessions[4], 5) == sessions[10]
    assert M.due_date(sessions, full, sessions[8], 5) is None


def test_ctd_dv01_uses_held_contract() -> None:
    """On a roll session the DV01 comes from the next contract; gaps take earlier values."""
    days = [date(2018, 11, 28), date(2018, 11, 29), date(2018, 11, 30)]
    futures = pd.DataFrame(
        {
            "symbol": ["ZTZ8", "ZTZ8", "ZTH9"],
            "roll_out": [False, True, False],
            "next_symbol": [None, "ZTH9", None],
        },
        index=days,
    )
    table = pd.DataFrame(
        {
            "root": "ZT",
            "session_date": [days[0], days[1], days[1]],
            "symbol": ["ZTZ8", "ZTZ8", "ZTH9"],
            "snapshot": ["eod", "eod", "survey"],
            "futures_dv01_usd": [40.0, 41.0, 42.0],
        }
    )
    out = M.ctd_dv01_bp(futures, table, "ZT")
    np.testing.assert_allclose(out, [2.0, 2.1, 2.1])


def test_decision_branches() -> None:
    """The file's fixed decision rule."""
    assert "not replicated" in M.decision_branch(h1=False, h1b=True, s1b=True)
    assert "front-end curve" in M.decision_branch(h1=True, h1b=False, s1b=False)
    assert "validation read" in M.decision_branch(h1=True, h1b=False, s1b=True)
