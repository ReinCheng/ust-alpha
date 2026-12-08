"""Decision and trial record checks (``ustalpha.decisions``)."""

import json
from pathlib import Path

from ustalpha import decisions

GOOD = {
    "id": "XMOM-1",
    "stage": "closed",
    "verdict": "rejected",
    "use": "none",
    "candidate_id": "XMOM-1/H1/base",
    "gate": "development: mean net <= 0 or NW t < 1.5",
    "cost_id": "desk-v1",
    "decision_size_dv01_usd": 3000,
    "metrics": [
        {
            "sample": "development",
            "metric": "net_bp_per_month",
            "value": 0.4,
            "unit": "bp",
            "n_obs": 90,
        }
    ],
    "evidence": ["research/signals/PROCESS.md"],
    "date": "2026-12-04",
}


def test_good_decision_passes() -> None:
    assert decisions.validate_decision(GOOD, "XMOM-1") == []


def test_bad_decision_names_every_problem() -> None:
    bad = {
        **GOOD,
        "verdict": "promising",
        "candidate_id": "H1",
        "metrics": [{"sample": "dev", "metric": "x", "value": "1.2", "unit": "bp", "n_obs": -1}],
        "evidence": ["research/signals/NOPE.md"],
    }
    problems = decisions.validate_decision(bad, "XMOM-2")
    text = " ".join(problems)
    for word in ("verdict", "candidate_id", "sample", "value", "n_obs", "evidence", "folder"):
        assert word in text


def test_trial_records() -> None:
    ok = {
        "candidate_id": "XMOM-1/S3/lookback6",
        "run_id": "codex-r1-20261203",
        "sample": "development",
        "metric": "net_bp_per_month",
        "value": -0.2,
        "unit": "bp",
        "n_obs": 90,
        "cost_id": "desk-v1",
        "status": "ok",
    }
    assert decisions.validate_trial(ok) == []
    failed = {
        "candidate_id": "XMOM-1/H1/base",
        "run_id": "grok-r1-20261205",
        "cost_id": "desk-v1",
        "status": "failed",
    }
    assert decisions.validate_trial(failed) == []
    assert decisions.validate_trial({**ok, "run_id": "codex-20261203"})
    assert decisions.validate_trial({**ok, "cost_id": "desk-v1+tick-v1"}) == []  # legs priced apart
    assert decisions.validate_trial({**ok, "cost_id": "desk-v1+free"})


def test_overlay_takes_the_verdict_from_the_record(tmp_path: Path) -> None:
    (tmp_path / "XMOM-1").mkdir()
    (tmp_path / "XMOM-1" / "decision.json").write_text(json.dumps(GOOD))
    rows = [{"id": "XMOM-1", "status": "researching"}, {"id": "EOM-1", "status": "watch"}]
    out = decisions.overlay(rows, tmp_path)
    assert out[0]["status"] == "rejected"
    assert out[0]["use"] == "none"
    assert out[1] == rows[1]


def test_repository_records_are_valid() -> None:
    assert decisions.check_all() == []
