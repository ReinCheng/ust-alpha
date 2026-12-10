"""Known-answer tests of the OTRPRE-1R on-the-run switch (batch 55 Card B, build C).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b55c``. Synthetic auctions, plus one
``localdata`` check of the 2019-03-26 case named in the pre-registration.
"""

import importlib.util
import sys
from datetime import date
from pathlib import Path
from types import ModuleType, SimpleNamespace

import pandas as pd
import pytest

from ustalpha.data import cash


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b55c.py")
    spec = importlib.util.spec_from_file_location("l0b55c_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _auctions() -> pd.DataFrame:
    """Two-year issues A (new), B (reopened 7-year as 2-Year), C (new), and distractors."""
    rows = [
        # cusip, auction, term, security_term, reopening, offering
        ("A", "2019-02-26", 2.0, "2-Year", False, 40e9),
        ("O7", "2019-02-27", 7.0, "7-Year", False, 32e9),
        ("B", "2019-03-26", 7.0, "2-Year", True, 40e9),  # D1: new 2-year that reopens a 7-year
        ("T", "2019-06-21", 10.0, "9-Year 11-Month", True, 25e6),  # test auction, not k-Year
        ("S", "2019-04-10", 2.0, "2-Year", False, 25e6),  # a sub-1bn non-reopening: dropped
        ("R10", "2019-04-11", 10.0, "9-Year 10-Month", True, 24e9),  # ordinary 10y reopening
        ("R20", "2019-04-17", 20.0, "20-Year", True, 16e9),  # k = 20 is not in the fixed set
        ("C", "2019-04-23", 2.0, "2-Year", False, 40e9),
    ]
    frame = pd.DataFrame(
        rows,
        columns=[
            "cusip",
            "auction_date",
            "term_years",
            "security_term",
            "reopening",
            "offering_amt_usd",
        ],
    )
    auction = pd.to_datetime(frame["auction_date"])
    return frame.assign(
        auction_date=auction,
        announcement_date=auction - pd.Timedelta(days=5),
        issue_date=auction + pd.Timedelta(days=5),
        security_type="note",
        cash_management_bill=False,
    )


def test_old_definition_is_the_frozen_library_rule() -> None:
    """``old`` keeps only non-reopenings, as events.new_coupon_issues (and keeps sub-1bn rows)."""
    old = M.new_issues(_auctions(), "old")
    assert sorted(old["cusip"]) == ["A", "C", "O7", "S"]
    assert dict(zip(old["cusip"], old["tenor"], strict=True))["O7"] == 7


def test_fixed_definition_adds_k_year_reopenings_and_drops_tests() -> None:
    """``fixed`` adds reopenings whose security_term is exactly k-Year, k in 2,3,5,7,10."""
    fixed = M.new_issues(_auctions(), "fixed")
    tenor = dict(zip(fixed["cusip"], fixed["tenor"], strict=True))
    assert sorted(tenor) == ["A", "B", "C", "O7"]
    assert tenor["B"] == 2  # filed under security_term, not original_security_term
    assert tenor["O7"] == 7
    with pytest.raises(ValueError, match="unknown"):
        M.new_issues(_auctions(), "other")


def test_previous_otr_moves_to_the_reopened_issue() -> None:
    """P of C is A under ``old`` and B under ``fixed``; B is an added event with P = A."""
    auctions = _auctions()
    sessions = tuple(d.date() for d in pd.bdate_range("2019-01-02", "2019-06-28"))

    def ctx(otr: str) -> SimpleNamespace:
        return SimpleNamespace(issues=M.new_issues(auctions, otr), sessions=sessions)

    old, fixed = M.previous_otrs(ctx("old")), M.previous_otrs(ctx("fixed"))
    c, b = ("C", date(2019, 4, 23)), ("B", date(2019, 3, 26))
    assert old[c] == (2, "S")  # the frozen rule even counts the sub-1bn non-reopening
    assert fixed[c] == (2, "B")
    assert b not in old
    assert fixed[b] == (2, "A")
    changes = M.definition_changes(ctx("old"), ctx("fixed"))
    assert [x["cusip"] for x in changes["added"]] == ["B"]
    assert [x["cusip"] for x in changes["removed"]] == ["S"]
    assert [x["previous_otr_fixed"] for x in changes["previous_otr_changed"]] == ["B"]


@pytest.mark.localdata
def test_d1_case_2019_03_26() -> None:
    """The pre-registration's D1 example is a 2-year new issue under ``fixed`` only."""
    if not (cash.SECURITIES_DIR / "auctions.parquet").exists():
        pytest.skip("auction table not available")
    auctions = M.read_auctions(date(2019, 12, 31))
    day = pd.Timestamp(2019, 3, 26)
    old = M.new_issues(auctions, "old")
    fixed = M.new_issues(auctions, "fixed")
    assert old.loc[old["auction_date"].eq(day)].empty
    hit = fixed.loc[fixed["auction_date"].eq(day)]
    assert list(hit["tenor"]) == [2]
    assert fixed["offering_amt_usd"].min() >= M.MIN_OFFERING_USD
