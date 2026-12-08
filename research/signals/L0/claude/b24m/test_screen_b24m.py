"""Known-answer tests for the batch 24 screen: frozen rules, calendar rulings and trial rows."""

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import pandas as pd
import pytest

from ustalpha import decisions

_PATH = Path(__file__).resolve().parent / "screen_b24m.py"
_SPEC = importlib.util.spec_from_file_location("screen_b24m", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
s24 = importlib.util.module_from_spec(_SPEC)
sys.modules["screen_b24m"] = s24
_SPEC.loader.exec_module(s24)


def test_rules_are_the_frozen_copies() -> None:
    """R1 is batch 19c (20 bp filter, marking fix), R2 is batch 19 B1 H1 (neither)."""
    r1, r2 = s24.RULES
    assert (r1.candidate_id, r1.irr_filter, r1.marking_fix) == ("LBASIS-2/H1/irr20", True, True)
    assert (r2.candidate_id, r2.irr_filter, r2.marking_fix) == (
        "LBASIS-1/H1/uncond10",
        False,
        False,
    )
    assert s24.s19c.THRESHOLD_BP == 20.0
    assert s24.sb.B1_VARIANTS[0].hold == 10
    assert s24.sb.B1_VARIANTS[0].candidate_id == "LBASIS-1/H1/uncond10"


def test_holidays_drop_days_with_fedinvest_prices() -> None:
    """Skill holidays plus Columbus and Veterans, minus open FedInvest days."""
    closed = s24.recent_holidays([date(2023, 11, 10), date(2023, 4, 7)])
    assert date(2023, 10, 9) in closed  # Columbus Day
    assert date(2024, 11, 11) in closed  # Veterans Day
    assert date(2024, 12, 25) in closed
    assert date(2025, 1, 1) in closed  # needed for the 2024-12-31 settlement
    assert date(2023, 11, 10) not in closed  # Veterans Day observed, FedInvest open
    assert date(2023, 4, 7) not in closed  # Good Friday, FedInvest open


def test_early_closes_add_unmarked_fedinvest_sessions() -> None:
    """Listed SIFMA dates in the window, plus sessions where no root has a 15:30 mark."""
    days = [date(2023, 4, 6), date(2023, 4, 7), date(2023, 4, 10), date(2020, 12, 31)]
    marked = {date(2023, 4, 6): 7, date(2023, 4, 10): 7, date(2020, 12, 31): 7}
    early, added = s24.recent_early_closes(days, marked)
    assert added == [date(2023, 4, 7)]
    assert date(2023, 4, 6) in early
    assert date(2024, 12, 31) in early
    assert date(2023, 4, 10) not in early
    assert all(s24.START <= d <= s24.END for d in early)


def test_spread_table_buckets() -> None:
    """Decision-spread buckets used in the diagnostics."""
    trades = pd.DataFrame(
        {"spread_bp": [-30.0, -5.0, 10.0, 25.0, 60.0], "gross_bp": 1.0, "net_bp": [1, 2, 3, 4, 5]}
    )
    table = s24.spread_table(SimpleNamespace(trades=trades))
    assert [v["net_bp_per_trade"] for v in table.values()] == [1, 2, 3, 4, 5]


def test_trial_rows_pass_the_repository_validator(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Rows use sample 'validation' with the 'recent 2023-2024' note and no nulls."""
    monkeypatch.setattr(s24, "OUT", tmp_path)
    out = s24.Output(code="x" * 64)
    out.results = {"a": float("nan"), "b": 1.0}
    out.trial("LBASIS-2/H1/irr20", "net_daily_bp", 0.5, unit="bp", n_obs=10)
    out.trial("LBASIS-2/H1/irr20", "net_daily_t", float("nan"), unit="t", n_obs=10)
    out.save()
    rows = [json.loads(line) for line in (tmp_path / "trials.jsonl").read_text().splitlines()]
    assert len(rows) == 1
    assert rows[0]["sample"] == "validation"
    assert rows[0]["note"] == "recent 2023-2024"
    assert rows[0]["run_id"] == "claude-r3-20261208"
    assert decisions.validate_trial(rows[0]) == []
    assert "null" not in (tmp_path / "results.json").read_text()


def test_written_trials_are_valid() -> None:
    """Every row of this folder's trials.jsonl passes the repository validator."""
    path = Path(__file__).resolve().parent / "trials.jsonl"
    if not path.is_file():
        pytest.skip("screen not run yet")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert rows
    assert all(decisions.validate_trial(row) == [] for row in rows)
    assert {row["candidate_id"] for row in rows} == {"LBASIS-2/H1/irr20", "LBASIS-1/H1/uncond10"}
