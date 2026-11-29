"""The fleet launcher puts each worker's standing memory at the top of its prompt."""

from __future__ import annotations

import importlib.util
import subprocess
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO = Path(__file__).parents[2]
SCRIPT = REPO / ".claude" / "skills" / "ai-fleet" / "scripts" / "fleet.py"


@pytest.fixture(scope="module")
def fleet() -> ModuleType:
    spec = importlib.util.spec_from_file_location("fleet_mod", SCRIPT)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules["fleet_mod"] = mod
    spec.loader.exec_module(mod)
    return mod


def test_memory_wrapped_when_present(fleet: ModuleType, tmp_path: Path) -> None:
    (tmp_path / ".agents" / "memory").mkdir(parents=True)
    (tmp_path / ".agents" / "memory" / "agy.md").write_text("only cite URLs you saw\n")
    out = fleet.agent_memory(tmp_path, "agy")
    assert out.startswith('<your_standing_memory file=".agents/memory/agy.md">')
    assert "only cite URLs you saw" in out
    assert fleet.agent_memory(tmp_path, "codex") == ""


@pytest.mark.parametrize("agent", ["codex", "grok", "agy"])
def test_repo_has_memory_for_every_worker(fleet: ModuleType, agent: str) -> None:
    assert "Written by Claude" in fleet.agent_memory(REPO, agent)


@pytest.mark.parametrize(
    ("path", "pattern", "ok"),
    [("src/a.py", "src/*.py", True), ("src/x/a.py", "src/*.py", False),
     ("src/x/a.py", "src/**/*.py", True), ("src/a.py", "src/**/*.py", True),
     ("tests/t.py", "src/**", False), (".env", ".env", True)],
)  # fmt: skip
def test_glob_match_keeps_star_inside_a_directory(
    fleet: ModuleType, path: str, pattern: str, ok: bool
) -> None:
    assert fleet.glob_match(path, pattern) is ok


def test_worker_env_drops_secrets(fleet: ModuleType, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABENTO_API_KEY", "x")
    monkeypatch.setenv("SOME_TOKEN", "y")
    monkeypatch.setenv("PATH_HINT", "keep")
    env = fleet.worker_env()
    assert "DATABENTO_API_KEY" not in env
    assert "SOME_TOKEN" not in env
    assert env["PATH_HINT"] == "keep"


def test_secret_files_found(fleet: ModuleType, tmp_path: Path) -> None:
    (tmp_path / ".env").write_text("K=1\n")
    (tmp_path / ".env.example").write_text("K=\n")
    assert fleet.secret_files(tmp_path) == [".env"]


def test_gate_refuses_out_of_scope_before_running_code(fleet: ModuleType, tmp_path: Path) -> None:
    subprocess.run(["git", "init", "-q"], cwd=tmp_path, check=True)
    (tmp_path / "pre.txt").write_text("dirty before\n")
    before = fleet.git_dirty(tmp_path)
    (tmp_path / "pre.txt").write_text("changed by worker\n")  # already-dirty file edited again
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "ok.py").write_text("x = 1\n")
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    gate = fleet.run_gate(tmp_path, run_dir, before, ["src/*.py", "run/**"])
    assert gate["out_of_scope"] == ["pre.txt"]
    assert gate["make_check_rc"] is None  # make check never ran
    assert not gate["passed"]
