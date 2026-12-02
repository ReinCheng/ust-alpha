"""Process-level tests for protected access and immutable approvals."""

import hashlib
import json
import os
from datetime import UTC, datetime, timedelta

import pytest


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(files, *, pinned=None):
    return (
        "run",
        files["plan"],
        "--registry-id",
        "synthetic-window",
        "--ledger",
        files["vault"],
        "--plan-sha256",
        pinned or sha(files["plan"]),
    )


def holdout_gate(study, files, bundle):
    return study.gate(
        bundle,
        "--phase",
        "holdout",
        "--claim",
        files["claim"],
        "--claim-sha256",
        sha(files["claim"]),
    )


def test_concurrent_workdirs_share_one_atomic_claim(holdout_files, study, process):
    files = holdout_files()
    left = study.root / "isolated-left"
    right = study.root / "isolated-right"
    left.mkdir()
    right.mkdir()
    with (
        process("holdout_once", *command(files), cwd=left) as first,
        process("holdout_once", *command(files), cwd=right) as second,
    ):
        first.communicate(timeout=12)
        second.communicate(timeout=12)
    assert sorted([first.returncode, second.returncode]) == [0, 1]
    statuses = [json.loads(line)["status"] for line in files["claim"].read_text().splitlines()]
    assert statuses == ["claimed", "finished"]
    assert (files["output"] / "one-read").read_text() == "runner entered"


@pytest.mark.parametrize("mode", ["runner crash", "empty claim", "protected digest mismatch"])
def test_interruption_or_bad_protected_input_consumes_the_window(holdout_files, invoke, mode):
    files = holdout_files(crash=mode == "runner crash")
    if mode == "empty claim":
        files["claim"].touch()
    elif mode == "protected digest mismatch":
        files["protected"].write_text("changed since the inventory freeze")
    first = invoke("holdout_once", *command(files))
    assert first.returncode == (1 if mode == "empty claim" else 3)
    claim = files["claim"].read_bytes()
    assert invoke("holdout_once", *command(files)).returncode == 1
    assert files["claim"].read_bytes() == claim
    assert (files["output"] / "one-read").exists() == (mode == "runner crash")


@pytest.mark.parametrize(
    "problem",
    [
        "runner",
        "import",
        "unexpected import",
        "workdir",
        "plan",
        "replay",
        "attempted bypass",
        "unavailable",
        "prior exposure",
        "immature data",
        "relative ledger",
    ],
)
def test_preflight_failures_leave_the_window_unread_and_unclaimed(holdout_files, invoke, problem):
    state = "unavailable" if problem == "unavailable" else "unused"
    files = holdout_files(window_key="holdout_forward", registry_state=state)
    plan = files["plan"]
    original = sha(plan)
    if problem in {"runner", "import", "unexpected import"}:
        name = {"runner": "execute.py", "import": "calculator.py", "unexpected import": "extra.py"}[
            problem
        ]
        (files["snapshot"] / name).write_text("raise RuntimeError('changed after freeze')")
    elif problem == "workdir":
        (files["snapshot"] / "sandbox").rmdir()
    elif problem == "plan":
        plan.write_text(plan.read_text() + "\nAn unapproved edit\n")
    elif problem in {"replay", "attempted bypass"}:
        replay = plan.parent / "replay.json"
        receipt = json.loads(replay.read_text())
        key = "status" if problem == "replay" else "snapshot_sha256"
        receipt[key] = "fail" if key == "status" else "0" * 64
        replay.write_text(json.dumps(receipt))
        plan.write_text(
            plan.read_text().replace(files["data"]["Approved replay digest"], sha(replay))
        )
        original = sha(plan)
    elif problem in {"prior exposure", "immature data"}:
        registry = files["registry"]
        raw = registry.read_text()
        if problem == "prior exposure":
            interval = raw.split("holdout_forward = ")[1].splitlines()[0]
            raw = raw.replace("seen = []", f"seen = {interval}")
        else:
            future = (datetime.now(UTC) + timedelta(days=5)).isoformat()
            raw += f'available_after = "{future}"\n'
        registry.write_text(raw)
        plan.write_text(
            plan.read_text().replace(files["data"]["Approved registry digest"], sha(registry))
        )
        original = sha(plan)
    # A FIFO would block if a preflight failure tried to read the protected contents.
    files["protected"].unlink()
    os.mkfifo(files["protected"])
    args = list(command(files, pinned=original))
    if problem == "relative ledger":
        args[5] = files["vault"].name
    result = invoke("holdout_once", *args)
    assert result.returncode == 2, result.stderr
    assert not files["claim"].exists()
    assert not files["output"].exists()


@pytest.mark.parametrize(
    ("holdout_t", "override", "expected"),
    [
        (1.5, "", "validated"),
        (1.2, "", "watch"),
        (1.2, "holdout_min_net_t = 1.1", "validated"),
        (float("nan"), "", None),
    ],
)
def test_actual_holdout_result_and_preregistered_verdict(
    study, holdout_files, invoke, *, holdout_t, override, expected
):
    files = holdout_files(
        result_t=holdout_t,
        profile="primary",
        primary=override,
        window_key="holdout_forward",
    )
    run = invoke("holdout_once", *command(files), FLEET_TEST_LEAK="synthetic-inherited-marker")
    if expected is None:
        assert run.returncode == 3
        assert files["claim"].exists()
        return
    assert run.returncode == 0, run.stderr + (files["output"] / "runner.stderr").read_text()
    bundle = files["bundle"]
    bundle["holdout"] = json.loads((files["output"] / "result.json").read_text())
    report = holdout_gate(study, files, bundle)
    assert report.returncode == 0, report.stderr
    assert json.loads(report.stdout)["registry_status"] == expected
    bundle["holdout"]["net_mean"] = float("nan")
    assert holdout_gate(study, files, bundle).returncode == 2
    bundle["holdout"]["net_mean"] = 0.25
    bundle["validation"]["net_mean"] += 0.25
    assert holdout_gate(study, files, bundle).returncode == 2


def test_verdict_requires_completed_claim(study, gate_files):
    bundle = gate_files()
    bundle["holdout"] = {"net_mean": 1, "net_t": 7}
    result = study.gate(bundle, "--phase", "holdout")
    assert result.returncode == 2
    assert "completed custodian claim" in result.stderr
