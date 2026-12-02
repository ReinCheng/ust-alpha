"""Registration, extract, reconciliation and gate regressions."""

import csv
import json

import pytest


def test_markdown_freeze_and_toml_original(study, invoke, skill_dir):
    original = invoke("protocol", "prereg", study.reg)
    assert original.returncode == 0, original.stderr
    frozen = json.loads(original.stdout)
    assert frozen["gates"]["followup"]["development_min_net_t"] == 2.5
    assert frozen["gates"]["followup"]["holdout_min_net_t"] == 1.5
    toml = study.root / "registration.toml"
    toml.write_text(study.reg.read_text().split("```toml\n")[1].split("```")[0])
    assert invoke("protocol", "prereg", toml).returncode == 0
    template = invoke("protocol", "prereg", skill_dir / "assets" / "preregistration.md")
    assert template.returncode == 2
    assert "placeholder" in template.stderr


@pytest.mark.parametrize(
    ("old", "new", "error"),
    [
        ('feature = "Synthetic policy"', 'feature = ""', "rule.feature"),
        ('power = "Synthetic policy"', 'power = ""', "inference.power"),
        ('decision = "Synthetic policy"', 'decision = ""', "costs.decision"),
        ('stress = "Synthetic policy"', 'stress = ""', "costs.stress"),
        ('operator = ">="', 'operator = "<OPERATOR>"', "placeholder"),
        ('clock = "Synthetic policy"', 'clock = "<TIMEZONE>"', "placeholder"),
        ('intended_use = "Synthetic policy"', 'intended_use = "<Category>"', "placeholder"),
        ('hypothesis = "Synthetic policy"', 'hypothesis = "<方向>"', "placeholder"),
        ("latency_seconds = 1", "latency_seconds = 0", "latency"),
        ("latency_seconds = 1", "latency_seconds = inf", "finite"),
        ("threshold = 1", "threshold = true", "finite"),
    ],
)
def test_registration_validates_policy_content(study, invoke, old, new, error):
    study.reg.write_text(study.reg.read_text().replace(old, new, 1))
    result = invoke("protocol", "prereg", study.reg)
    assert result.returncode == 2
    assert error in result.stderr


@pytest.mark.parametrize(
    ("append", "valid"),
    [
        ("The target starts at t +1 and a second decision is at t + 3.\n", True),
        ("The measured t = +2.0 on the safe data.\n", False),
        ("## Results\nA measured study.\n", False),
        ("## Expectations\nPower yields an expected t = +2.0.\n", True),
    ],
)
def test_unscored_registration_and_clock_math(study, invoke, append, valid):
    study.reg.write_text(study.reg.read_text() + append)
    assert (invoke("protocol", "prereg", study.reg).returncode == 0) == valid


@pytest.mark.parametrize("style", ["heading", "bold"])
def test_dated_amendment_preserves_original_profile(study, invoke, style):
    study.registration(primary="holdout_min_net_t = 1.1")
    original = study.reg.read_text()
    baseline = json.loads(invoke("protocol", "prereg", study.reg).stdout)
    date_label = study.day(0)
    title = (
        f"### {date_label} — recorded reason"
        if style == "heading"
        else f"**{date_label}, after the review.**"
    )
    amendment = (
        f"## Amendments\n\n{title}\nNew requirement from the review.\n\n"
        "```toml\n[gates.followup]\ndevelopment_min_net_t = 3.0\n```\n"
    )
    study.reg.write_text(original + amendment)
    base_args = ("--baseline-sha256", baseline["original_registration_sha256"])
    updated = invoke("protocol", "prereg", study.reg, *base_args)
    assert updated.returncode == 0, updated.stderr
    new = json.loads(updated.stdout)
    assert new["gates"]["primary"] == baseline["gates"]["primary"]
    assert new["gates"]["followup"]["development_min_net_t"] == 3.0
    assert new["registration_sha256"] != baseline["registration_sha256"]
    assert invoke("protocol", "prereg", study.reg).returncode == 2

    updated_input = original.replace(
        'mechanism = "Synthetic policy"', 'mechanism = "Edited original"'
    )
    study.reg.write_text(updated_input + amendment)
    result = invoke("protocol", "prereg", study.reg, *base_args)
    assert result.returncode == 2
    assert "frozen original" in result.stderr


@pytest.mark.parametrize(
    "problem", ["placeholder", "earlier", "reverse", "no-reason", "primary", "relax"]
)
def test_amendments_reject_invalid_dates_or_post_result_gate_changes(study, invoke, problem):
    original = study.reg.read_text()
    baseline = json.loads(invoke("protocol", "prereg", study.reg).stdout)
    current = study.day(0)
    later = study.day(1)
    amendment = {
        "placeholder": "### YYYY-MM-DD — Review\nReason\n",
        "earlier": f"### {study.day(-3)} — Review\nReason\n",
        "reverse": f"### {later} — Review\nReason\n### {current} — Review\nReason\n",
        "no-reason": f"### {current}\nDetail\n",
        "primary": (
            f"### {current} — Review\nDetails\n"
            "```toml\n[gates.primary]\nholdout_min_net_t = 0.5\n```\n"
        ),
        "relax": (
            f"### {current} — Review\nDetails\n"
            "```toml\n[gates.followup]\nvalidation_net_floor = -2\n```\n"
        ),
    }[problem]
    study.reg.write_text(original + "## Amendments\n\n" + amendment)
    result = invoke(
        "protocol",
        "prereg",
        study.reg,
        "--baseline-sha256",
        baseline["original_registration_sha256"],
    )
    assert result.returncode == 2


@pytest.mark.parametrize("problem", ["overlap", "reversed", "seen", "forward-seen", "bad-date"])
def test_registration_disjoint_windows_and_prior_exposure(study, invoke, problem):
    if problem == "forward-seen":
        study.registration(window_key="holdout_forward")
    raw = study.reg.read_text()
    if problem == "overlap":
        raw = raw.replace(study.day(1), study.day(2), 1)
    elif problem == "reversed":
        raw = raw.replace(study.day(4), study.day(6), 1)
    elif problem == "bad-date":
        raw = raw.replace(study.day(4), "0000-01-01", 1)
    else:
        raw = raw.replace("seen = []", f'seen = ["{study.day(4)}", "{study.day(4)}"]')
    study.reg.write_text(raw)
    assert invoke("protocol", "prereg", study.reg).returncode == 2


def test_worker_reader_and_recorded_missing_mark(study):
    _, _, checked = study.extract(split="worker")
    assert checked.returncode == 0, checked.stderr
    assert json.loads(checked.stdout)["counts"] == {"development": 2, "validation": 1}


@pytest.mark.parametrize(
    "problem",
    [
        "calendar omission",
        "extra row",
        "holdout split",
        "duplicate",
        "clock at cut",
        "close after cut",
        "entry before latency",
        "feature spill",
        "future availability",
        "session",
        "segment",
        "contract",
        "missing-substitution",
        "validation-label-spill",
    ],
)
def test_extract_footprint_rejects_calendar_timing_and_boundary_bugs(study, problem):
    records = study.footprint()
    if problem == "calendar omission":
        records.pop()
    elif problem == "extra row":
        records.append({**records[0], "row_id": "undeclared"})
    elif problem == "holdout split":
        records[0]["split"] = "holdout"
    elif problem == "duplicate":
        records.append(records[0].copy())
    elif problem == "clock at cut":
        records[0]["exit_bar_start"] = records[0]["deadline_at"]
    elif problem == "close after cut":
        records[0]["exit_at"] = study.clock(2)
    elif problem == "entry before latency":
        records[0]["entry_at"] = records[0]["decision_at"]
    elif problem == "feature spill":
        records[0]["feature_start"] = study.clock(-1)
    elif problem == "future availability":
        records[0]["available_at"] = study.clock(1.1)
    elif problem in {"session", "segment", "contract"}:
        records[0][f"feature_{problem}"] = "wrong-boundary"
    elif problem == "missing-substitution":
        records[1]["exit_at"] = study.clock(2.75)
    else:
        records[-1]["deadline_at"] = study.clock(97)
    _, _, checked = study.extract(split="worker", rows=records)
    assert checked.returncode == 2


@pytest.mark.parametrize("version", ["round2-declaration.json", "round2_declaration.py"])
def test_shipped_declaration_and_stable_ties(study, skill_dir, version):
    declaration = skill_dir / "assets" / version
    trials = [{"id": value, "status": "scored", "development_score": 1} for value in ("b", "a")]
    result, args = study.bind_scores(
        study.round2_args(), declared=declaration, trials=trials, PYTHONHASHSEED="2"
    )
    assert result.returncode == 0, result.stderr
    assert json.loads(result.stdout)["pick"] == "a"
    other_seed = study.protocol("round2", *args, PYTHONHASHSEED="3")
    assert other_seed.stdout == result.stdout


@pytest.mark.parametrize("problem", ["late assignment", "dynamic", "validation", "omitted"])
def test_ast_declaration_rejects_reassignment_execution_and_invalid_selector(
    study, skill_dir, problem
):
    path = study.root / "declaration.py"
    source = (skill_dir / "assets" / "round2_declaration.py").read_text()
    raw = {
        "late assignment": source + "\nDECLARED_VARIANTS = []\n",
        "dynamic": source + "\nPath('unexpected').touch()\n",
        "validation": source.replace('"development"', '"validation"'),
        "omitted": source.replace("SELECTION_RULE =", "IGNORED ="),
    }[problem]
    path.write_text(raw)
    result = study.protocol("round2", path, *study.round2_args())
    assert result.returncode == 2
    assert not (study.root / "unexpected").exists()


@pytest.mark.parametrize(
    ("count", "override", "valid"), [(20, 20, True), (21, 20, False), (21, 21, True)]
)
def test_round2_family_cap_is_configured_before_scoring(study, skill_dir, count, override, valid):
    study.reg.write_text(
        study.reg.read_text().replace("max_variants = 20", f"max_variants = {override}")
    )
    declaration = json.loads((skill_dir / "assets" / "round2-declaration.json").read_text())
    declaration["variants"] = [
        {"id": f"v{n:02}", "reason": "Registered perturbation", "spec": {"offset": n}}
        for n in range(count)
    ]
    path = study.root / "declaration.json"
    path.write_text(json.dumps(declaration))
    result = study.protocol("round2", path, *study.round2_args())
    assert (result.returncode == 0) == valid


@pytest.mark.parametrize("mode", ["missing cap", "over cap", "present"])
def test_round2_cumulative_budget(study, invoke, skill_dir, mode):
    policy = 'families = ["synthetic-family", "fallback"]'
    if mode != "missing cap":
        policy += f"\nmax_total_variants = {2 if mode == 'over cap' else 3}"
    study.reg.write_text(study.reg.read_text().replace("[round2]", "[round2]\n" + policy))
    if mode == "missing cap":
        assert invoke("protocol", "prereg", study.reg).returncode == 2
        return
    doc = json.loads((skill_dir / "assets" / "round2-declaration.json").read_text())
    del doc["family_id"]
    doc["families"] = {
        "synthetic-family": doc.pop("variants"),
        "fallback": [
            {"id": "c", "reason": "Registered additional family", "spec": {"clock": "earlier"}}
        ],
    }
    path = study.root / "declaration.json"
    path.write_text(json.dumps(doc))
    result = study.protocol("round2", path, *study.round2_args())
    assert (result.returncode == 0) == (mode == "present")


@pytest.mark.parametrize("problem", ["scorer", "declaration", "extract", "scores", "overwrite"])
def test_before_score_freeze_binds_artifacts_and_cannot_be_rewritten(study, skill_dir, problem):
    decl = study.root / "declaration.json"
    decl.write_bytes((skill_dir / "assets" / "round2-declaration.json").read_bytes())
    before = study.round2_args()
    result, scored = study.bind_scores(before, declared=decl)
    assert result.returncode == 0
    freeze = study.root / "round2-freezes" / "synthetic.lane-a.json"
    original = freeze.read_bytes()
    target = {
        "scorer": study.root / "scorer.py",
        "declaration": decl,
        "extract": study.root / "development.csv",
        "scores": study.root / "scores.json",
    }.get(problem)
    if target is not None:
        target.write_text(target.read_text() + "\n")
    result = (
        study.protocol("round2", decl, *before)
        if target is None
        else study.protocol("round2", *scored)
    )
    assert result.returncode == 2
    assert freeze.read_bytes() == original


@pytest.mark.parametrize(
    "problem",
    [
        "bad-pick",
        "hidden",
        "id-only",
        "missing",
        "duplicate",
        "validation",
        "inf",
        "nan",
        "bool",
        "all failed",
    ],
)
def test_round2_reconciles_complete_bound_development_scores(study, problem):
    variants = [
        {"id": key, "status": "scored", "development_score": score}
        for key, score in [("b", 1), ("a", 2)]
    ]
    pick = "b" if problem == "bad-pick" else "a"
    if problem == "hidden":
        variants.append({**variants[0], "id": "hidden"})
    elif problem == "id-only":
        variants[0] = {"id": "b"}
    elif problem == "missing":
        variants.pop()
    elif problem == "duplicate":
        variants.append(variants[0])
    elif problem == "validation":
        variants[1]["validation_score"] = 3
    elif problem in {"inf", "nan", "bool"}:
        variants[0]["development_score"] = {"inf": float("inf"), "nan": float("nan"), "bool": True}[
            problem
        ]
    elif problem == "all failed":
        pick = None
        variants = [
            {"id": row["id"], "status": "failed", "reason": "Unestimable"} for row in variants
        ]
    result, _ = study.bind_scores(study.round2_args(), trials=variants, pick=pick)
    if problem == "all failed":
        assert result.returncode == 0, result.stderr
        assert json.loads(result.stdout)["pick"] is None
    else:
        assert result.returncode == 2


@pytest.mark.parametrize("problem", ["duplicate spec", "duplicate id", "wrong metric"])
def test_round2_declaration_binds_the_registered_inventory_and_metric(study, skill_dir, problem):
    data = json.loads((skill_dir / "assets" / "round2-declaration.json").read_text())
    if problem == "duplicate spec":
        data["variants"][1]["spec"] = data["variants"][0]["spec"]
    elif problem == "duplicate id":
        data["variants"][1]["id"] = "a"
    else:
        data["selection"]["metric"] = "other-estimator"
    path = study.root / "declaration.json"
    path.write_text(json.dumps(data))
    assert study.protocol("round2", path, *study.round2_args()).returncode == 2


def update_evidence(study, bundle, key, **fields):
    path = study.root / bundle["evidence"][key]["path"]
    path.write_text(json.dumps(json.loads(path.read_text()) | fields))
    bundle["evidence"][key] = study.ref(path)


def test_gate_uses_exact_cutoffs_and_conditional_kill_applicability(study, gate_files):
    bundle = gate_files()
    exact = study.gate(bundle)
    assert exact.returncode == 0, exact.stderr + exact.stdout
    report = json.loads(exact.stdout)
    assert report["checks"]["development_min_net_t"] == "pass"
    assert report["checks"]["decay"] == "not_applicable"
    assert report["checks"]["conditional"] == "not_applicable"
    bundle["validation"]["net_mean"] = 0
    no_validation = study.gate(bundle)
    assert no_validation.returncode == 1
    assert json.loads(no_validation.stdout)["registry_status"] == "rejected"


def test_registered_override_changes_only_its_profile(study, gate_files):
    study.registration(primary="development_min_net_t = 1.1")
    bundle = gate_files("primary")
    bundle["development"]["net_t"] = 1.2
    assert study.gate(bundle).returncode == 0
    bundle["profile"] = "followup"
    failure = study.gate(bundle)
    assert failure.returncode == 1
    assert json.loads(failure.stdout)["checks"]["development_min_net_t"] == "fail"


def test_followup_requires_at_least_one_reconciled_pick(study, gate_files):
    bundle = gate_files()
    selection = study.root / "selection.json"
    selection.write_text(json.dumps(json.loads(selection.read_text()) | {"pick": None}))
    update_evidence(study, bundle, "rounds", round2={"lane-a": study.ref(selection)})
    result = study.gate(bundle)
    assert result.returncode == 1
    assert json.loads(result.stdout)["checks"]["rounds"] == "fail"


@pytest.mark.parametrize(
    "problem",
    [
        "missing record",
        "self-attestation",
        "false roster",
        "tampered record",
        "missing rounds",
        "wrong split",
        "holdout block",
        "claimed not applicable",
        "conditional missing",
        "all negative",
        "partial neighbour",
    ],
)
def test_gate_rejects_unbound_evidence(study, gate_files, problem):
    bundle = gate_files()
    if problem == "missing record":
        del bundle["evidence"]["costs"]
    elif problem == "self-attestation":
        bundle["evidence"]["timing"] = True
    elif problem == "false roster":
        update_evidence(study, bundle, "rounds", round2={})
    elif problem == "tampered record":
        (study.root / "checked.md").write_text("changed since the evidence freeze")
    elif problem == "missing rounds":
        del bundle["evidence"]["rounds"]
    elif problem == "wrong split":
        bundle["development_extract"] = bundle["validation_extract"]
    elif problem == "holdout block":
        bundle["holdout"] = None
    elif problem == "claimed not applicable":
        update_evidence(
            study, bundle, "decay", status="not_applicable", values={"baseline": 2, "recent": 0.5}
        )
    elif problem == "conditional missing":
        update_evidence(study, bundle, "conditional", values={"condition_count": 1})
    else:
        update_evidence(
            study,
            bundle,
            "neighbourhood",
            net_by_neighbour={"later": -0.01} if problem == "all negative" else {},
        )
    result = study.gate(bundle)
    assert result.returncode != 0
    if problem == "claimed not applicable":
        assert json.loads(result.stdout)["checks"]["decay"] == "fail"


@pytest.mark.parametrize(
    "problem",
    ["mismatched scored inventory", "missing sharpe", "bad Holm", "low DSR", "slack DSR count"],
)
def test_gate_reconciles_registered_inference(study, gate_files, problem):
    bundle = gate_files()
    if problem == "mismatched scored inventory":
        ledger = study.root / "trial-ledger.json"
        ledger.write_text(json.dumps(json.loads(ledger.read_text())[:-2]))
        changes = {"trial_ledger": study.ref(ledger)}
    else:
        changes = {
            "missing sharpe": {"per_period_sharpes": {"r1": -0.04}},
            "bad Holm": {"holm": {"r1": 0.32, "variant-a": 0.001}},
            "low DSR": {"dsr": 0.5},
            "slack DSR count": {"dsr_trial_count": 2},
        }[problem]
        record = study.root / "registered-multiplicity.json"
        record.write_text(json.dumps(json.loads(record.read_text()) | changes))
        changes = {"record": study.ref(record)}
    update_evidence(study, bundle, "multiplicity", **changes)
    assert study.gate(bundle).returncode != 0


@pytest.mark.parametrize("bad", [float("nan"), float("inf"), True, "-inf"])
def test_gate_rejects_nonfinite_or_nonnumeric_metrics(study, gate_files, bad):
    bundle = gate_files()
    bundle["development"]["net_t"] = bad
    assert study.gate(bundle).returncode == 2


def test_kill_order_marks_later_checks_not_evaluated(study, gate_files):
    bundle = gate_files()
    update_evidence(study, bundle, "bad_calendar", values={"missing_events": 1})
    failed = study.gate(bundle)
    assert failed.returncode == 1
    checks = json.loads(failed.stdout)["checks"]
    assert checks["bad_calendar"] == "fail"
    assert (
        checks["decay"]
        == checks["conditional"]
        == checks["development_min_net_t"]
        == "not_evaluated"
    )


@pytest.mark.parametrize(
    "field",
    [
        "row_id",
        "decision_at",
        "side",
        "position",
        "entry_mark",
        "net",
        "flat",
        "extract",
    ],
)
def test_blind_replay_rejects_trade_level_discrepancies(study, gate_files, field):
    bundle = gate_files()
    qualification = study.gate(bundle)
    assert qualification.returncode == 0, qualification.stderr
    approved = study.root / "qualification.json"
    approved.write_text(qualification.stdout)
    independent = study.root / "independent.csv"
    rows = study.trade_rows()
    if field == "extract":
        extract = study.root / "development.csv"
        extract.write_text(extract.read_text() + "\n")
    elif field == "flat":
        rows[1]["net"] = 12
    else:
        rows[0][field] = {
            "row_id": "different",
            "decision_at": study.clock(3),
            "side": -1,
            "position": 2,
            "entry_mark": 99,
            "net": 0,
        }[field]
    with independent.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    result = study.replay(approved, "0" * 64)
    assert result.returncode == 2
