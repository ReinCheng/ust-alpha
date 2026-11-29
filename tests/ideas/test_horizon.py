import pytest

from ustalpha.ideas.horizon import BOOKS, classify, holding_minutes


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
