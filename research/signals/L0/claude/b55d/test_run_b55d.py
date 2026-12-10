"""Known-answer tests of the OTRPRE-1R on-the-run switch (batch 55 Card B, build D).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b55d``. Synthetic auctions only.
"""

import importlib.util
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b55d.py")
    spec = importlib.util.spec_from_file_location("l0b55d_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()

# cusip, auction, announce, issue, maturity, security_term, original term, reopening, term, offer
ROWS = [
    (
        "P2",
        "2019-02-26",
        "2019-02-21",
        "2019-02-28",
        "2021-02-28",
        "2-Year",
        "2-Year",
        False,
        2.0,
        40e9,
    ),
    (
        "OLD7",
        "2014-03-31",
        "2014-03-26",
        "2014-03-31",
        "2021-03-31",
        "7-Year",
        "7-Year",
        False,
        7.0,
        29e9,
    ),
    (
        "OLD7",
        "2019-03-26",
        "2019-03-21",
        "2019-04-01",
        "2021-03-31",
        "2-Year",
        "7-Year",
        True,
        7.0,
        40e9,
    ),
    (
        "N2",
        "2019-04-23",
        "2019-04-18",
        "2019-04-30",
        "2021-04-30",
        "2-Year",
        "2-Year",
        False,
        2.0,
        40e9,
    ),
    (
        "TEN",
        "2019-05-08",
        "2019-05-02",
        "2019-05-15",
        "2029-05-15",
        "10-Year",
        "10-Year",
        False,
        10.0,
        27e9,
    ),
    (
        "TEN",
        "2019-06-21",
        "2019-06-18",
        "2019-06-25",
        "2029-05-15",
        "9-Year 11-Month",
        "10-Year",
        True,
        10.0,
        25e6,
    ),
    (
        "TEN",
        "2019-06-12",
        "2019-06-06",
        "2019-06-17",
        "2029-05-15",
        "9-Year 11-Month",
        "10-Year",
        True,
        10.0,
        24e9,
    ),
    (
        "TINY",
        "2019-07-01",
        "2019-06-27",
        "2019-07-02",
        "2021-06-30",
        "2-Year",
        "2-Year",
        False,
        2.0,
        25e6,
    ),
]


def _book(otr: str) -> object:
    cols = ["cusip", "auction_date", "announcement_date", "issue_date", "maturity"]
    frame = pd.DataFrame([r[:5] for r in ROWS], columns=cols)
    for c in cols[1:]:
        frame[c] = pd.to_datetime(frame[c])
    auctions = frame.assign(
        security_term=[r[5] for r in ROWS],
        original_security_term=[r[6] for r in ROWS],
        reopening=[r[7] for r in ROWS],
        term_years=[r[8] for r in ROWS],
        offering_amt_usd=[r[9] for r in ROWS],
        total_accepted_usd=[r[9] for r in ROWS],
        security_type="note",
        cash_management_bill=False,
    )
    first = frame.drop_duplicates("cusip")
    securities = pd.DataFrame(
        {
            "cusip": first["cusip"],
            "security_type": "note",
            "first_auction_date": first["auction_date"],
            "call_date": pd.NaT,
            "coupon_pct": 2.0,
            "maturity": first["maturity"],
            "issue_date": first["issue_date"],
        }
    )
    return M.build_book(auctions, securities, otr=otr)


def test_reopening_new_tenor_matches_whole_years_only() -> None:
    """Only exact 'k-Year' terms with k in 2, 3, 5, 7, 10 give a tenor."""
    terms = pd.Series(["2-Year", "5-Year", "10-Year", "9-Year 11-Month", "30-Year", "4-Year", "x"])
    got = M.reopening_new_tenor(terms).tolist()
    assert got[:3] == [2, 5, 10]
    assert all(pd.isna(v) for v in got[3:])


def test_old_definition_ignores_reopened_new_issue() -> None:
    """'old' files only non-reopenings; P of the April 2-year is the February one."""
    book = _book("old")
    assert book.previous_new_issue(2, date(2019, 4, 23)) == "P2"
    assert "OLD7" not in set(book.new_issues[2]["cusip"])
    assert book.on_the_runs(date(2019, 3, 28)) >= {"P2"}


def test_fixed_definition_files_reopening_under_its_security_term() -> None:
    """'fixed' makes the 2-year reopening of a 7-year note the 2-year new issue (tenor 2)."""
    book = _book("fixed")
    assert book.previous_new_issue(2, date(2019, 4, 23)) == "OLD7"
    # auctioned, not yet issued: both the outgoing P2 and the incoming OLD7 are on the run
    assert {"P2", "OLD7"} <= book.on_the_runs(date(2019, 3, 28))
    assert "P2" not in book.on_the_runs(date(2019, 4, 2))
    assert list(book.new_issues[7]["cusip"]) == ["OLD7"]  # only the 2014 new 7-year
    row = book.nominal.loc[book.nominal["auction_d"].eq(date(2019, 3, 26))].iloc[0]
    assert bool(row["new_issue"])
    assert int(row["otr_tenor"]) == 2


def test_fixed_definition_drops_test_auctions_and_month_terms() -> None:
    """Sub-USD-1bn auctions are never new issues; 'k-Year m-Month' reopenings stay reopenings."""
    book = _book("fixed")
    assert "TINY" not in set(book.new_issues[2]["cusip"])
    assert book.previous_new_issue(2, date(2019, 7, 30)) == "N2"
    assert list(book.new_issues[10]["cusip"]) == ["TEN"]
    old = _book("old")
    assert "TINY" in set(old.new_issues[2]["cusip"])  # 'old' is unchanged, test auction kept


def test_unknown_definition_fails_closed() -> None:
    """An unknown switch value raises."""
    with pytest.raises(ValueError, match="unknown on-the-run"):
        _book("new")


def test_repair_rule_needs_every_condition() -> None:
    """Card B: floored t >= 2 with net, 2x-cost net and delayed net all positive."""
    ok = {
        "floored_daily_t": 2.01,
        "net_bp_per_event": 0.4,
        "net_2x_cost_bp_per_event": 0.3,
        "delay_net_bp_per_event": 0.2,
    }
    assert M.repair_rule(ok)["met"]
    assert not M.repair_rule(ok | {"floored_daily_t": 1.99})["met"]
    assert not M.repair_rule(ok | {"delay_net_bp_per_event": -0.01})["met"]
    assert not M.repair_rule(ok | {"net_2x_cost_bp_per_event": float("nan")})["met"]
