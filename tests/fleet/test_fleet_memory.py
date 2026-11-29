"""The fleet launcher puts each worker's standing memory at the top of its prompt."""

from __future__ import annotations

import importlib.util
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
