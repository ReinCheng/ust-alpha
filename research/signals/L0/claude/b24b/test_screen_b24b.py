"""Known-answer tests for the batch 24b screen: the weekly-cohort statistic and the gates."""

import importlib.util
import json
import math
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ustalpha import decisions

_PATH = Path(__file__).resolve().parent / "screen_b24b.py"
_SPEC = importlib.util.spec_from_file_location("screen_b24b", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
s24b = importlib.util.module_from_spec(_SPEC)
sys.modules["screen_b24b"] = s24b
_SPEC.loader.exec_module(s24b)


def test_weekly_cohorts_group_by_iso_week() -> None:
    """Trades in the same ISO week average together; ISO week 53 and year boundaries hold."""
    entries = [
        date(2020, 12, 28),  # ISO 2020-W53
        date(2021, 1, 1),  # ISO 2020-W53 (same cohort)
        date(2021, 1, 4),  # ISO 2021-W01
        date(2021, 1, 8),  # ISO 2021-W01
        date(2021, 1, 11),  # ISO 2021-W02
    ]
    cohorts = s24b.weekly_cohorts(entries, [1.0, 3.0, -2.0, 0.0, 5.0])
    assert list(cohorts.index) == [(2020, 53), (2021, 1), (2021, 2)]
    assert cohorts.to_numpy() == pytest.approx([2.0, -1.0, 5.0])


def test_cohort_statistic_known_answer() -> None:
    """Mean and Newey-West lag-2 (Bartlett) SE computed by hand on five cohort values."""
    values = np.array([1.0, 2.0, -1.0, 3.0, 0.0])
    n = len(values)
    e = values - values.mean()
    gamma = [float(e[k:] @ e[: n - k]) / n for k in range(3)]
    variance = gamma[0] + 2 * (2 / 3) * gamma[1] + 2 * (1 / 3) * gamma[2]
    se = math.sqrt(variance) / math.sqrt(n)
    stat = s24b.cohort_stat(values)
    assert stat.cohorts == 5
    assert stat.mean_bp == pytest.approx(1.0)
    assert stat.se_bp == pytest.approx(se)
    assert stat.t == pytest.approx(1.0 / se)
    assert math.isnan(s24b.cohort_stat([1.0, 2.0]).t)


def test_gate_block_known_answers() -> None:
    """Four tests on a hand-built trade table: a pass, then a year that fails."""
    entries = [d.date() for d in pd.bdate_range("2021-01-04", "2022-12-30")]
    rng = np.random.default_rng(5)
    net = 0.5 + 0.2 * rng.standard_normal(len(entries))
    trades = pd.DataFrame(
        {
            "entry": entries,
            "gross_bp": net + 0.08,
            "cost_bp": 0.08,
            "net_bp": net,
            "stress_net_bp": net - 0.1,
        }
    )
    good = s24b.gate_block(trades, [2021, 2022])
    assert good["passes_all"]
    assert good["cohort"]["cohorts"] == 104
    assert good["metrics"]["gross_over_round_trip"] == pytest.approx(
        trades["gross_bp"].mean() / 0.08
    )
    bad = trades.assign(net_bp=np.where([d.year == 2022 for d in entries], -0.1, net))
    block = s24b.gate_block(bad, [2021, 2022])
    assert not block["tests"]["net_per_trade_positive_each_year"]
    assert block["metrics"]["net_bp_per_trade_2022"] == pytest.approx(-0.1)


def test_trial_rows_are_valid(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Rows carry the three sample labels, pass the validator, and results have no nulls."""
    monkeypatch.setattr(s24b, "OUT", tmp_path)
    out = s24b.Output(code="x" * 64)
    out.results = {"a": float("nan"), "b": None, "c": 1.0}
    for sample in ("development", "validation", "recent"):
        out.trial(sample, "cohort_t_nw2", 1.5, unit="t", n_obs=50)
    out.trial("validation", "cohort_t_nw2", float("nan"), unit="t", n_obs=50)
    out.save()
    rows = [json.loads(line) for line in (tmp_path / "trials.jsonl").read_text().splitlines()]
    assert [r["sample"] for r in rows] == ["development", "validation", "recent"]
    assert all(decisions.validate_trial(r) == [] for r in rows)
    assert all(r["run_id"] == "claude-r4-20261208" for r in rows)
    assert "null" not in (tmp_path / "results.json").read_text()


def test_written_trials_are_valid() -> None:
    """Every row of this folder's trials.jsonl passes the repository validator."""
    path = Path(__file__).resolve().parent / "trials.jsonl"
    if not path.is_file():
        pytest.skip("screen not run yet")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert rows
    assert all(decisions.validate_trial(row) == [] for row in rows)
    assert {row["sample"] for row in rows} == {"development", "validation", "recent"}
