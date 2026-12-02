"""Workflow integration, release, and skill layout checks."""

import hashlib
import json
import re
import subprocess
import sys

import pytest


def sha(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def test_skill_layout_reference_links_and_corrected_failure_catalogue(skill_dir):
    entry = skill_dir / "SKILL.md"
    source = entry.read_text()
    header = source.split("---", maxsplit=2)[1]
    assert "name: quant-signal-fleet" in header
    description = next(line for line in header.splitlines() if line.startswith("description: "))
    assert len(description.removeprefix("description: ")) <= 1024
    assert "pre-registration" in description
    assert "预注册" in description
    assert len(source.splitlines()) < 120
    for file in [entry, *skill_dir.glob("references/*.md")]:
        for target in re.findall(r"\]\(([^)]+)\)", file.read_text()):
            if "://" not in target:
                assert (file.parent / target.split("#")[0]).exists(), (file, target)
    fleet = (skill_dir / "references" / "fleet.md").read_text()
    table = fleet.split("## Failure catalogue", 1)[1]
    rows = [line for line in table.splitlines() if line.startswith("|")][2:]
    assert len(rows) == 22
    stale = next(row for row in rows if "Stale commit hashes" in row)
    assert "Re-scan every repository file" in stale
    assert "re-arm" not in stale.lower()
    assert (
        source.index("7. Merge and replay")
        < source.index("8. Holdout")
        < source.index("10. Release")
    )
    report = (skill_dir / "assets" / "report.md").read_text()
    assert [line[3:] for line in report.splitlines() if line.startswith("## ")] == [
        "What was done and every deviation",
        "Results table",
        "Literature",
        "Family, conditioners, and placebo",
        "Data problems",
        "How far it can be pushed",
        "Plain-language explanation",
    ]


def test_source_syntax_works_on_supported_python(skill_dir, tmp_path):
    check = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            (
                "import ast, pathlib, sys\n"
                "for path in pathlib.Path(sys.argv[1]).glob('scripts/*.py'):\n"
                "    ast.parse(path.read_text(), feature_version=(3, 11))"
            ),
            str(skill_dir),
        ],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert check.returncode == 0, check.stderr


@pytest.mark.parametrize(
    "case",
    [
        "failed-primary-round-two",
        "interrupted-protected-run",
        "runtime-and-release-intake",
    ],
)
def test_eval_scaffold_matches_companion_layout(skill_dir, tmp_path, case):
    directory = skill_dir / "evals" / case
    assert f"name: {case}" in (directory / "case.yaml").read_text()
    assert "Input file: handoff.md" in (directory / "prompt.md").read_text()
    assert list(directory.glob("graders/*-g.md"))
    scaffold = subprocess.run(
        ["bash", str(directory / "place-files.sh")],
        cwd=tmp_path,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert scaffold.returncode == 0, scaffold.stderr
    assert (tmp_path / "handoff.md").read_bytes() == (
        directory / "files" / "handoff.md"
    ).read_bytes()


@pytest.mark.parametrize("qualifies", [True, False])
def test_offline_study_reaches_a_safe_notebook_and_page(
    study,
    holdout_files,
    skill_dir,
    invoke,
    qualifies,
):
    files = holdout_files()
    root = study.root
    worker = root / "lane"
    worker.mkdir()
    template = (skill_dir / "assets" / "report.md").read_text()
    (worker / "REPORT.md").write_text(
        template.replace("<ID>", "Synthetic").replace("<researcher>", "Lane")
    )
    (worker / "results.json").write_text('{"verdict":"rejected"}')
    (worker / "study.py").write_text("RULE = 'registered parent'\n")
    gate = root / "launcher-gate.json"
    gate.write_text(
        json.dumps(
            {
                "changed": ["lane/REPORT.md", "lane/results.json", "lane/study.py"],
                "out_of_scope": [],
                "passed": True,
                "make_check_rc": 0,
            }
        )
    )
    checked = invoke(
        "fleet_ops",
        "intake",
        gate,
        "--root",
        root,
        "--scope",
        "lane",
        "--require",
        "lane/REPORT.md",
        "--require",
        "lane/results.json",
        "--require",
        "lane/study.py",
    )
    assert checked.returncode == 0, checked.stderr
    metrics = files["bundle"]
    if qualifies:
        execution = invoke(
            "holdout_once",
            "run",
            files["plan"],
            "--registry-id",
            "synthetic-window",
            "--ledger",
            files["vault"],
            "--plan-sha256",
            sha(files["plan"]),
        )
        assert execution.returncode == 0, execution.stderr
        metrics["holdout"] = json.loads((files["output"] / "result.json").read_text())
        decision = study.gate(
            metrics,
            "--phase",
            "holdout",
            "--claim",
            files["claim"],
            "--claim-sha256",
            sha(files["claim"]),
        )
    else:
        metrics["validation"]["net_mean"] = 0
        decision = study.gate(metrics)
        assert not files["claim"].exists()
    status = json.loads(decision.stdout)["registry_status"]
    assert status == ("validated" if qualifies else "rejected")
    publish = root / "site"
    publish.mkdir()
    (publish / "registry.json").write_text(json.dumps({"verdict": status}))
    (publish / "aggregate.json").write_text(
        json.dumps(
            {
                "development": metrics["development"]["net_mean"],
                "holdout": metrics.get("holdout", {}).get("net_mean"),
            }
        )
    )
    for template, target in [("final.md", "FINAL.md"), ("textbook-page.md", "textbook.md")]:
        body = (skill_dir / "assets" / template).read_text()
        body = re.sub(r"<[^<>]+>", "Synthetic signal", body)
        (publish / target).write_text(body + f"\nDecision is **{status}**.\n")
    source = [
        "import json\n",
        "from pathlib import Path\n",
        "print(json.loads(Path('aggregate.json').read_text()))\n",
    ]
    notebook = publish / "study.ipynb"
    cells = [
        {
            "cell_type": "code",
            "source": source,
            "outputs": [],
            "execution_count": None,
            "metadata": {},
        }
    ]
    notebook.write_text(
        json.dumps(
            {
                "cells": cells,
                "nbformat": 4,
                "nbformat_minor": 4,
                "metadata": {},
            }
        )
    )
    files["protected"].parent.rename(root / "unmounted-fixture")
    executed = subprocess.run(
        [
            sys.executable,
            "-I",
            "-c",
            (
                "import json\nfrom pathlib import Path\n"
                "for cell in json.loads(Path('study.ipynb').read_text())['cells']:\n"
                "    exec(''.join(cell['source']))\n"
            ),
        ],
        cwd=publish,
        capture_output=True,
        text=True,
        check=False,
        timeout=10,
    )
    assert executed.returncode == 0, executed.stderr
    assert "'development': 0.5" in executed.stdout
    cells[0]["outputs"] = [{"output_type": "stream", "name": "stdout", "text": [executed.stdout]}]
    cells[0]["execution_count"] = 1
    document = json.loads(notebook.read_text())
    notebook.write_text(json.dumps(document | {"cells": cells}))
    staged = sorted(file.name for file in publish.iterdir())
    scan = invoke("privacy_check", "--root", publish, "--no-private-cost", *staged)
    assert scan.returncode == 0, scan.stderr
    assert status in (publish / "textbook.md").read_text()
