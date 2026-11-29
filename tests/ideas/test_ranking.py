import pandas as pd

from ustalpha.ideas.ranking import decision_status, rank, union_groups


def cat() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "id": ["CX-001", "GK-002", "GM-003", "CL-004", "CX-005"],
            "book": ["A_intraday_5_60m", "A_intraday_5_60m", "D_multiday_3_10d", "A_intraday_5_60m",
                     "A_intraday_5_60m"],
            "evidence_grade": ["A", "B", "A", "E", "A"],
            "intraday_relevance": ["direct", "direct", "transfer", "speculative", "direct"],
        }
    )  # fmt: skip


def reviews() -> pd.DataFrame:
    rows = [
        ("CX-001", "grok", "keep", "", ""),
        ("CX-001", "agy", "keep", "", ""),
        ("GK-002", "codex", "maybe", "CX-001", "same idea"),
        ("GM-003", "codex", "maybe", "CX-001", "cross-book link"),
        ("CL-004", "codex", "drop", "", "no mechanism"),
        ("CL-004", "grok", "drop", "", "costs"),
        ("CX-005", "grok", "keep", "", ""),
    ]
    return pd.DataFrame(rows, columns=["id", "reviewer", "vote", "dup_of", "reason"])


def test_union_groups() -> None:
    assert union_groups(["a", "b", "c"], [("b", "a"), ("x", "c")]) == {"a": "a", "b": "a", "c": "c"}


def test_status_parsing() -> None:
    assert decision_status("drop") == "exploratory_fail"
    assert decision_status("drop at 1m (retest at 1s if ever)") == "exploratory_fail"
    assert decision_status("drop (needs overnight data to test properly)") == "untested_needs_data"
    assert decision_status("needs trades data") == "untested_needs_data"
    assert decision_status("promote to pre-registered test") == "exploratory_pass"
    assert decision_status("watch") == ""


def test_rank_tiers_duplicates_and_trials() -> None:
    trials = pd.DataFrame(
        {"signal": ["gk002_x", "cx005_y"], "decision": ["promote to pre-registered test", "drop"]}
    )
    df = rank(cat(), reviews(), trials).set_index("id")
    # CX-001: two keeps, grade A, direct -> tier 1
    assert df.loc["CX-001", "tier"] == 1
    # GK-002 duplicates CX-001 within the same book; the tested member leads the group
    assert df.loc["GK-002", "group_lead"]
    assert df.loc["CX-001", "duplicate_of"] == "GK-002"
    assert df.loc["GK-002", "also_covers"] == "CX-001"
    # a pass does not promote: GK-002 keeps its vote-based tier (one maybe -> tier 2)
    assert df.loc["GK-002", "tier"] == 2
    assert df.loc["GK-002", "our_test"] == "exploratory_pass"
    # the cross-book mark does not merge, it is shown as related
    assert df.loc["GM-003", "group_lead"]
    assert "CX-001" in df.loc["GM-003", "related"]
    # two drops and no keep -> rejected
    assert df.loc["CL-004", "rejected"]
    # a failed quick test caps the tier at 3 despite a keep vote
    assert df.loc["CX-005", "tier"] == 3


def test_unreviewed_idea_never_tier_one() -> None:
    df = rank(cat().iloc[[0]], reviews().iloc[0:0]).set_index("id")
    assert df.loc["CX-001", "n_reviews"] == 0
    assert df.loc["CX-001", "tier"] == 2
