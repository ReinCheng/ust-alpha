import pandas as pd

from tests.ideas.test_ideas import idea
from ustalpha.ideas.catalog import (
    AgentRounds,
    cluster_duplicates,
    final_entries,
    markdown_cell,
    parse_retractions,
    scorecard,
)


def checks(rows: list[tuple[str, str]]) -> pd.DataFrame:
    return pd.DataFrame(rows, columns=["id", "verdict"])


def rounds() -> AgentRounds:
    r1 = [idea(id=f"CX-00{k}") for k in (1, 2, 3, 4)]
    return AgentRounds(
        agent="codex",
        r1=r1,
        r1_checks=checks(
            [
                ("CX-001", "verified"),
                ("CX-002", "dead"),
                ("CX-003", "quote_not_found"),
                ("CX-004", "unverifiable"),
            ]
        ),
        r2=[idea(id="CX-002", url="https://example.org/fixed")],
        r2_checks=checks([("CX-002", "verified")]),
        retracted={"CX-003"},
    )


def test_final_entries_apply_fixes_and_retractions() -> None:
    fin = final_entries(rounds()).set_index("id")
    assert list(fin.index) == ["CX-001", "CX-002", "CX-004"]
    assert fin.loc["CX-002", "url"] == "https://example.org/fixed"
    assert fin.loc["CX-002", "round"] == 2
    assert bool(fin.loc["CX-004", "unresolved"])


def test_scorecard_counts() -> None:
    s = scorecard(rounds())
    assert (s["submitted"], s["ok_r1_auto"], s["failed_r1"]) == (4, 1, 3)
    assert (s["fixed_r2"], s["retracted"], s["final_pass"]) == (1, 1, 2)
    assert (s["final_unverifiable"], s["final_failed_citation"]) == (1, 0)


def test_parse_retractions() -> None:
    text = "fixed below\nRETRACT: CX-003, CX-010 (could not find)\nretracted: GK-001\n"
    assert parse_retractions(text) == {"CX-003", "CX-010", "GK-001"}


def test_markdown_cell_escapes_pipes_and_flattens_newlines() -> None:
    assert markdown_cell("first | second\nthird") == r"first \| second third"
    assert markdown_cell(15) == "15"


def test_cluster_duplicates() -> None:
    df = pd.DataFrame(
        [
            idea(id="CX-001", title="Pre-release drift before CPI").model_dump(),
            idea(
                id="GK-001", title="pre release drift before CPI prints", url="https://b.org"
            ).model_dump(),
            idea(id="GM-001", title="VWAP deviation", category="technical_indicator").model_dump(),
            idea(
                id="CL-001", title="Auction tail scaler", url="https://example.org/paper/"
            ).model_dump(),
        ]
    )
    assert cluster_duplicates(df).tolist() == ["CX-001", "CX-001", "GM-001", "CL-001"]


def test_manual_override_counts_as_pass() -> None:
    r = rounds()
    r = AgentRounds(**{**r.__dict__, "manual": {"CX-004": "verified"}})
    fin = final_entries(r).set_index("id")
    assert fin.loc["CX-004", "verdict"] == "verified"
    assert not bool(fin.loc["CX-004", "unresolved"])
    s = scorecard(r)
    assert (s["ok_r1_manual"], s["failed_r1"], s["final_pass"]) == (1, 2, 3)
    assert s["first_time_right"] == 0.5
