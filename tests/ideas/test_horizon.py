import pandas as pd
import pytest

from ustalpha.ideas.horizon import BOOKS, assign_books, classify, holding_minutes


@pytest.mark.parametrize(
    ("text", "minutes"),
    [("5-30", 30), ("15", 15), ("60-240", 240), ("1-10 days", 14400), ("2-8 weeks", 80640),
     ("overnight", 960), ("60 (auction day 09:00-14:00 et)", 60), ("1-3 months", 129600),
     ("n/a", None)],
)  # fmt: skip
def test_holding_minutes(text: str, minutes: float | None) -> None:
    assert holding_minutes(text) == minutes


@pytest.mark.parametrize(
    ("h", "hc", "tt", "cat", "book"),
    [("5-30", "", "duration", "order_flow", "A_intraday_5_60m"),
     ("60-240", "intraday", "duration", "auction_supply", "B_intraday_hours"),
     ("1-2 days", "", "basis", "basis_repo", "C_overnight_1_2d"),
     ("2-10 days", "multiday", "cusip_rv", "cash_rv", "D_multiday_3_10d"),
     ("2-8 weeks", "weekly_plus", "spread", "swaps_spreads", "E_weeks_plus"),
     ("daily conditioner", "", "duration", "regime_filter", "F_conditioner"),
     ("5-30", "", "conditioner", "regime_filter", "F_conditioner"),
     ("any", "", "any", "other", "G_method_tool"),
     ("5-30", "", "any", "ml_method", "G_method_tool"),
     ("1-5", "daily", "duration", "event_macro", "A_intraday_5_60m")],
)  # fmt: skip
def test_classify(h: str, hc: str, tt: str, cat: str, book: str) -> None:
    assert classify(h, hc, tt, cat) == book
    assert book in BOOKS


def test_repo_and_skill_sources_are_tools() -> None:
    assert (
        classify("daily conditioner", "", "conditioner", "alternative_data", "repo")
        == "G_method_tool"
    )
    assert classify("5-30", "", "duration", "order_flow", "vendor_doc") == "A_intraday_5_60m"


@pytest.mark.parametrize(
    ("text", "minutes"),
    [("1-4h", 240), ("2-5 days", 7200), ("08:30-09:00 ET", None), ("5-30 hold", 30),
     ("60 (auction day 09:00-14:00 ET)", 60), ("2 wks", 20160)],
)  # fmt: skip
def test_units_and_clock_times(text: str, minutes: float | None) -> None:
    assert holding_minutes(text) == minutes


def test_retag_beats_conditioner_trade_type() -> None:
    cat = pd.DataFrame(
        {"id": ["CX-087", "CX-088", "CL-032"], "horizon_min": ["daily conditioner"] * 2 + ["5-60"],
         "horizon_class": ["", "", "intraday"], "trade_type": ["conditioner"] * 3,
         "category": ["basis_repo"] * 3, "source_type": ["repo", "journal", "central_bank"]}
    )  # fmt: skip
    ov = pd.DataFrame(
        {"id": ["CX-087", "CX-088"], "horizon_class": ["daily", ""],
         "horizon_min": ["1-2 sessions", ""], "by": ["codex", "codex"]}
    )  # fmt: skip
    out = assign_books(cat, ov).set_index("id")
    assert out.loc["CX-087", "book"] == "C_overnight_1_2d"  # re-tagged trade, even from a repo
    assert out.loc["CX-088", "book"] == "F_conditioner"  # confirmed conditioner
    assert out.loc["CL-032", "book"] == "F_conditioner"  # never re-tagged: original role stands
    assert out.loc["CX-087", "horizon_retagged_by"] == "codex"
