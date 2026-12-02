"""Headless input, model identity, quota, intake and privacy regressions."""

import json

import pytest


def verifier(invoke, artifact, *options, format_="stderr"):
    return invoke(
        "fleet_ops",
        "verify-model",
        artifact,
        "--format",
        format_,
        "--model",
        "synthetic-floor",
        "--effort",
        "approved",
        "--quota-line",
        "Provider exception [POOL_CLOSED]",
        "--quota-code",
        "pool_limit",
        *options,
    )


@pytest.mark.parametrize(
    ("body", "stderr", "valid"),
    [
        ("model: synthetic-floor\nreasoning effort: approved", "", False),
        (
            "Provider exception [POOL_CLOSED]",
            "model: synthetic-floor\nreasoning effort: approved",
            True,
        ),
        (
            "model: synthetic-floor",
            "model: synthetic-floor\nreasoning effort: approved\nmodel: downgraded",
            False,
        ),
        (
            "--- stderr\nmodel: synthetic-floor",
            "model: synthetic-floor\nreasoning effort: approved",
            False,
        ),
        (
            "",
            "model: synthetic-floor\nreasoning effort: approved\nreasoning effort: downgraded",
            False,
        ),
        ("no provider telemetry", "requested --model synthetic-floor --effort approved", False),
        ("", "model: synthetic-floor", False),
        ("x\n" * 160, "model: synthetic-floor\nreasoning effort: approved", True),
    ],
)
def test_runtime_proof_ignores_flags_and_stdout_and_sees_later_fallback(
    invoke,
    tmp_path,
    body,
    stderr,
    valid,
):
    log = tmp_path / "combined.log"
    log.write_text(f"$ cli --model synthetic-floor\n--- stdout\n{body}\n--- stderr\n{stderr}\n")
    result = verifier(invoke, log, format_="combined")
    assert (result.returncode == 0) == valid


@pytest.mark.parametrize(
    ("line", "code"),
    [
        ("Provider exception [POOL_CLOSED]", 3),
        ('{"error":{"code":"pool_limit"}}', 3),
        ('{"event":"debug","code":"pool_limit"}', 0),
        ("a prompt suggests Provider exception [POOL_CLOSED] is possible", 0),
        ("429 too many requests", 0),
    ],
)
def test_quota_requires_exact_stderr_error_including_markerless_stream(
    invoke, tmp_path, line, code
):
    log = tmp_path / "stderr.log"
    log.write_text("model: synthetic-floor\nreasoning effort: approved\n" + line)
    assert verifier(invoke, log).returncode == code


def test_normalized_model_events_are_checked_for_one_run(invoke, tmp_path):
    records = tmp_path / "actual.jsonl"
    stderr = tmp_path / "stderr"
    row = {
        "event": "model_used",
        "run_id": "run",
        "model": "synthetic-floor",
        "effort": "approved",
        "evidence": "runtime record",
    }
    records.write_text(json.dumps(row) + "\n")
    stderr.write_text("")
    args = ("--run-id", "run", "--stderr", stderr)
    assert verifier(invoke, records, *args, format_="jsonl").returncode == 0
    assert verifier(invoke, records, "--run-id", "different", format_="jsonl").returncode == 2
    records.write_text(json.dumps(row) + "\n" + json.dumps(row | {"model": "fallback"}))
    assert verifier(invoke, records, *args, format_="jsonl").returncode == 2
    stderr.write_text("Provider exception [POOL_CLOSED]")
    assert verifier(invoke, records, *args, format_="jsonl").returncode == 3


def brief_inputs(root):
    (root / "task.md").write_text("Study the registered rule and produce the required artifact.")
    (root / "memory.md").write_text("Previous mistake was an end-of-bar timing error.")
    (root / "rules.md").write_text("Use the approved research protocol.")
    return (
        "brief",
        "task.md",
        "--root",
        root,
        "--mode",
        "edit",
        "--memory",
        "memory.md",
        "--rules",
        "rules.md",
        "--allow",
        "lane/**",
        "--allow-command",
        "approved runner",
        "--check",
        "format-source",
        "--check",
        "validate-source",
    )


def test_mode_aware_briefs_and_continuation(invoke, tmp_path):
    args = brief_inputs(tmp_path)
    result = invoke("fleet_ops", *args, "--continuation")
    assert result.returncode == 0, result.stderr
    brief = result.stdout
    assert brief.startswith("<your_standing_memory")
    for text in (
        "Headless edit",
        "lane/**",
        "approved runner",
        "format-source",
        "validate-source",
        "Skip narration",
        "Continuation",
    ):
        assert text in brief
    assert "&" * 2 not in brief
    read = invoke("fleet_ops", "brief", "task.md", "--root", tmp_path, "--mode", "read")
    assert read.returncode == 0
    assert "Keep shell and writes disabled" in read.stdout
    assert "validate-source" not in read.stdout


@pytest.mark.parametrize(
    "problem",
    [
        "chained",
        "semicolon",
        "fallback",
        "absolute input",
        "parent input",
        "secret task",
        "secret memory",
        "secret rules",
        "secret attachment",
        "path restriction",
        "symlink",
        "scope",
        "missing memory",
        "missing path",
    ],
)
def test_brief_rejects_unsafe_paths_content_and_commands(invoke, tmp_path, problem):
    root = tmp_path / "brief"
    root.mkdir()
    args = list(brief_inputs(root))
    secret = "opaque-fixture-payload"  # secret-scan: ignore (synthetic test value)
    if problem in {"chained", "semicolon", "fallback"}:
        chain = {"chained": "&" * 2, "semicolon": ";", "fallback": "||"}[problem]
        args.extend(["--check", f"format-source {chain} validate-source"])
    elif problem in {"absolute input", "parent input"}:
        args[1] = root / "task.md" if problem == "absolute input" else "../task.md"
    elif problem.startswith("secret"):
        filename = problem.split()[1] + ".md"
        key_name = "SYNTHETIC_" + "API_KEY"  # split so the repo's own scanner skips the fixture
        (root / filename).write_text(f'{key_name} = "{secret}"')
        if problem == "secret attachment":
            args.extend(["--include", filename])
    elif problem == "path restriction":
        args.extend(["--include", "brief_private.txt"])
        (root / "brief_private.txt").write_text("restricted")
    elif problem == "symlink":
        outside = tmp_path / "external.md"
        outside.write_text("outside")
        (root / "export.md").symlink_to(outside)
        args.extend(["--include", "export.md"])
    elif problem == "scope":
        args[args.index("--allow") + 1] = "../outside/**"
    elif problem == "missing memory":
        index = args.index("--memory")
        del args[index : index + 2]
    else:
        args.extend(["--include", "missing.md"])
    result = invoke("fleet_ops", *args)
    assert result.returncode == 2
    assert result.stdout == ""
    assert secret not in result.stderr


@pytest.mark.parametrize("error", ["tracked", "untracked", "symlink", "missing", "quality", None])
def test_intake_checks_inventory_files_and_quality(invoke, tmp_path, error):
    lane = tmp_path / "lane"
    lane.mkdir()
    report = lane / "REPORT.md"
    report.write_text("Complete worker report")
    changes = [report.relative_to(tmp_path).as_posix()]
    trusted = tmp_path / "gate.json"
    gate = {"changed": changes, "out_of_scope": [], "passed": True, "make_check_rc": 0}
    if error in {"tracked", "untracked"}:
        path = f"{error}-offscope.txt"
        (tmp_path / path).write_text("Changed artifact")
        changes.append(path)
    elif error == "symlink":
        (lane / "escape.md").symlink_to(trusted)
        changes.append("lane/escape.md")
    elif error == "quality":
        gate["make_check_rc"] = 1
    elif error == "missing":
        report.unlink()
    trusted.write_text(json.dumps(gate))
    check = invoke(
        "fleet_ops",
        "intake",
        trusted,
        "--root",
        tmp_path,
        "--scope",
        "lane",
        "--require",
        "lane/REPORT.md",
    )
    assert (check.returncode == 0) == (error is None)


@pytest.mark.parametrize(
    ("suffix", "content"),
    [
        (".md", "At 47k: +0.20"),
        (".md", "At $47k: +0.20"),
        (".md", "The optimal size is 47k"),
        (".md", "| Order size (USD DV01) | Net |\n| --- | --- |\n| 47000 | 1 |"),
        (".md", "| 47k | 1 |"),
        (".txt", "A second display uses 47k/wing for this premise."),
        (".json", '{"notes":"At 47k: +0.20"}'),
        (".json", '{"47k": {"net": 1}}'),
        (".json", '{"size_grid":[47000]}'),
        (".json", '{"choice":{"spec":{"order_size":47000}}}'),
        (".ipynb", '{"cells":[{"source":["Order size: 47k"],"outputs":[]}]}'),
        (".ipynb", '{"cells":[{"outputs":[{"text":["at 47k: +0.20"]}]}]}'),
        (
            ".ipynb",
            json.dumps(
                {
                    "cells": [
                        {
                            "outputs": [
                                {
                                    "data": {
                                        "text/markdown": (
                                            "| Order size (USD DV01) | Net |\n"
                                            "| --- | --- |\n| 47000 | 1 |"
                                        )
                                    },
                                }
                            ]
                        }
                    ]
                }
            ),
        ),
        (".csv", "Order size (USD DV01),net\n47000,1\n"),
        (".tsv", "order_size_contracts\tnet\n47000\t1\n"),
        (".py", "COST_SLOPE = 0.0047000\n"),
    ],
)
def test_public_formats_flag_private_content_with_non_echoing_output(
    invoke, tmp_path, suffix, content
):
    filename = "report-47k" + suffix
    (tmp_path / filename).write_text(content)
    result = invoke(
        "privacy_check", "--root", tmp_path, "--decision-size", "37 contracts", filename
    )
    assert result.returncode == 1, result.stderr
    assert "artifact 1" in result.stderr
    assert all(token not in (result.stdout + result.stderr) for token in ("47k", "47000", filename))


@pytest.mark.parametrize(
    ("filename", "content"),
    [
        ("approved.csv", "order_size_contracts,net\n37,1\n"),
        ("approved.md", "Vendor coverage was 500 contracts. Order size: 37 contracts."),
        ("approved.json", '{"order_size_contracts":"37 contracts","net":2}'),
    ],
)
def test_clean_approved_size_and_benign_universe_counts(invoke, tmp_path, filename, content):
    (tmp_path / filename).write_text(content)
    result = invoke(
        "privacy_check", "--root", tmp_path, "--decision-size", "37 contracts", filename
    )
    assert result.returncode == 0, result.stderr


def test_multi_leg_approval_is_bound_to_rule_leg_and_units(invoke, tmp_path):
    report = tmp_path / "page.md"
    args = (
        "--root",
        tmp_path,
        "--rule",
        "fly",
        "--decision-size",
        "wing=41 USD DV01",
        "--decision-size",
        "belly=79 USD DV01",
        "page.md",
    )
    report.write_text("Use 41 USD DV01 per wing and 79 USD DV01 per belly.")
    assert invoke("privacy_check", *args).returncode == 0
    for line in ("Use 79 USD DV01 per wing.", "Use 41 DV01 per wing.", "Order size: 41 USD DV01."):
        report.write_text(line)
        assert invoke("privacy_check", *args).returncode == 1
    nested = tmp_path / "results.json"
    nested.write_text('{"rule_id":"another-rule","wing_size_usd_dv01":41,"belly_size_usd_dv01":79}')
    assert invoke("privacy_check", *args[:-1], nested.name).returncode == 1
    missing_rule = [option for option in args if option not in ("--rule", "fly")]
    assert invoke("privacy_check", *missing_rule).returncode == 2


@pytest.mark.parametrize(
    "mode", ["malformed JSON", "ragged CSV", "symlink", "unreadable", "private path"]
)
def test_scanner_fails_closed_on_unreviewable_artifacts(invoke, tmp_path, mode):
    relative = {
        "malformed JSON": "data.json",
        "ragged CSV": "table.csv",
        "symlink": "site/page.md",
        "unreadable": "absent.md",
        "private path": "private_report.json",
    }[mode]
    target = tmp_path / relative
    if mode == "malformed JSON":
        target.write_text('{"order_size":32')
    elif mode == "ragged CSV":
        target.write_text("size,net\n32\n")
    elif mode == "symlink":
        target.parent.symlink_to(tmp_path)
    elif mode == "private path":
        target.write_text('{"size_grid":[32,36]}')
    result = invoke("privacy_check", "--root", tmp_path, "--decision-size", "32", relative)
    assert result.returncode == (1 if mode == "private path" else 2)


def test_public_cost_opt_out_is_explicit(invoke, tmp_path):
    (tmp_path / "public.json").write_text('{"size_grid":[32,36]}')
    base = ("--root", tmp_path, "public.json")
    assert invoke("privacy_check", *base).returncode == 2
    assert invoke("privacy_check", *base, "--no-private-cost").returncode == 0
    assert (
        invoke("privacy_check", *base, "--no-private-cost", "--decision-size", "36").returncode == 2
    )
