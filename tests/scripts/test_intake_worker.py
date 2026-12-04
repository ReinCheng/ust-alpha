"""All-or-nothing intake of a worker's study folder (``scripts/intake_worker.py``)."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

SCRIPT = Path(__file__).parents[2] / "scripts" / "intake_worker.py"
spec = importlib.util.spec_from_file_location("intake_worker", SCRIPT)
assert spec is not None
assert spec.loader is not None
intake_worker = importlib.util.module_from_spec(spec)
sys.modules["intake_worker"] = intake_worker
spec.loader.exec_module(intake_worker)

FOLDER = "research/signals/TEST-1/codex"


def _worktree(tmp_path: Path, files: dict[str, str]) -> Path:
    wt = tmp_path / "wt"
    for rel, text in files.items():
        path = wt / FOLDER / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text)
    subprocess.run(["git", "init", "-q", str(wt)], check=True)
    subprocess.run(["git", "-C", str(wt), "add", "-A"], check=True)
    subprocess.run(
        ["git", "-C", str(wt), "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "w"],
        check=True,
    )
    return wt


def _tree(root: Path) -> dict[str, bytes]:
    return {
        str(p.relative_to(root)): p.read_bytes() for p in sorted(root.rglob("*")) if p.is_file()
    }


def test_clean_folder_is_taken_with_manifest_and_is_idempotent(tmp_path: Path) -> None:
    wt = _worktree(
        tmp_path,
        {
            "REPORT.md": "ok\n",
            "results.json": json.dumps({"a": 1, "x_iv_ann": 0.2}),
            "f/s.py": "1\n",
        },
    )
    repo = tmp_path / "repo"
    assert intake_worker.intake("TEST-1", "codex", wt, root=repo) == []
    taken = repo / FOLDER
    assert json.loads((taken / "results.json").read_text()) == {"a": 1}
    manifest = json.loads((repo / "research/signals/TEST-1/intake_codex.json").read_text())
    assert sorted(manifest["files"]) == ["REPORT.md", "f/s.py", "results.json"]
    assert len(manifest["source_commit"]) == 40
    before = _tree(repo)
    assert intake_worker.intake("TEST-1", "codex", wt, root=repo) == []
    assert _tree(repo) == before
    assert not list((repo / "research/signals/TEST-1").glob(".intake-*"))


def test_one_bad_file_leaves_the_target_untouched(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    (repo / FOLDER).mkdir(parents=True)
    (repo / FOLDER / "REPORT.md").write_text("round 1\n")
    before = _tree(repo)
    home = "/Us" + "ers/alice/data"
    wt = _worktree(
        tmp_path,
        {"REPORT.md": "round 2\n", "notes.md": f"read {home}/x.parquet\n", "d.parquet": "x"},
    )
    problems = intake_worker.intake("TEST-1", "codex", wt, root=repo)
    assert any("d.parquet" in p for p in problems)
    assert any("notes.md" in p for p in problems)
    assert _tree(repo) == before
    assert not list((repo / "research/signals/TEST-1").glob(".intake-*"))


def test_dry_run_writes_nothing(tmp_path: Path) -> None:
    wt = _worktree(tmp_path, {"REPORT.md": "ok\n"})
    repo = tmp_path / "repo"
    assert intake_worker.intake("TEST-1", "codex", wt, root=repo, dry_run=True) == []
    assert not (repo / FOLDER).exists()
