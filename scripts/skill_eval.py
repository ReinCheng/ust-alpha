#!/usr/bin/env python3
"""With-vs-without evaluation of a repo skill by the AI workers (Codex, Grok, Antigravity).

Usage:
    uv run --locked python scripts/skill_eval.py prepare SKILL [--cases a,b] [--root DIR]
    uv run --locked python scripts/skill_eval.py commands SKILL [--agents codex,grok,agy]

``prepare`` generates the skill's eval inputs (``evals/make_files.py``) and builds, for every case,
agent and configuration, a clean workspace OUTSIDE the repo: ``<root>/<skill>/<case>/<agent>/
{with_skill,without_skill}/`` holding the case's input files, a ``TASK.md`` (the case prompt) and,
for ``with_skill`` only, a copy of the skill in ``skill/``. Workers in the ``without_skill``
workspace cannot see any skill, so the comparison is fair. ``commands`` prints the fleet.py
commands that run every workspace (edit mode, the worker may write only inside its workspace).
Grading reads each workspace's outputs against the case's ``graders/*.md`` (done by Claude).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
SKILLS = REPO / ".claude" / "skills"
DEFAULT_ROOT = Path.home() / "Desktop" / "ust-alpha-studies" / "skill-evals"
CFGS = ("with_skill", "without_skill")
AGENTS = ("codex", "grok", "agy")


def cases(skill: str) -> list[str]:
    """Case folder names of a skill's evals."""
    ev = SKILLS / skill / "evals"
    return sorted(d.name for d in ev.iterdir() if (d / "prompt.md").is_file())


def prompt_text(case_dir: Path) -> str:
    """The user prompt of a case (settings block removed)."""
    t = (case_dir / "prompt.md").read_text()
    return t.split("---", 2)[2].strip() if t.startswith("---") else t.strip()


def prepare(skill: str, chosen: list[str], root: Path) -> None:
    """Generate inputs and build the clean workspaces."""
    ev = SKILLS / skill / "evals"
    gen = ev / "make_files.py"
    if gen.is_file():
        subprocess.run([sys.executable, str(gen)], check=True, capture_output=True)
    for case in chosen:
        src = ev / case
        for agent in AGENTS:
            for cfg in CFGS:
                ws = root / skill / case / agent / cfg
                if ws.exists():
                    shutil.rmtree(ws)
                ws.mkdir(parents=True)
                if (src / "files").is_dir():
                    shutil.copytree(src / "files", ws, dirs_exist_ok=True)
                task = prompt_text(src)
                if cfg == "with_skill":
                    shutil.copytree(
                        SKILLS / skill, ws / "skill",
                        ignore=shutil.ignore_patterns("evals", "__pycache__", ".pytest_cache"),
                    )  # fmt: skip
                    task = (
                        f"A skill for this kind of task is in `skill/` (read `skill/SKILL.md` first "
                        f"and use its scripts and references).\n\n{task}"
                    )
                (ws / "TASK.md").write_text(
                    task + "\n\nRules for this task:\n"
                    "- Work only inside this folder: write every script and answer file here (never "
                    "/tmp) and read nothing outside it, in particular no skills or evals folder "
                    "elsewhere on this machine.\n"
                    f"- Run Python as `uv run --project {REPO} --locked python <script.py>` (numpy, "
                    "pandas and scipy are available).\n"
                    "- This folder is not a repository: skip any `make format` / `make check` "
                    "instruction appended below.\n"
                    "- Run one command per call: no `&&`, `;` or `|` chains (headless runs reject them).\n"
                    "- Finish with a 5-line summary.\n"
                )
    print(f"prepared {len(chosen)} cases x {len(AGENTS)} agents x 2 configs under {root / skill}")


def commands(skill: str, agents: list[str], root: Path) -> None:
    """Print one fleet.py command per workspace."""
    fleet = SKILLS / "ai-fleet" / "scripts" / "fleet.py"
    py = REPO / ".venv" / "bin" / "python"
    for ws in sorted((root / skill).glob("*/*/*")):
        agent = ws.parent.name
        if agent not in agents:
            continue
        tag = f"eval-{skill}-{ws.parent.parent.name}-{agent}-{ws.name}"
        extra = ""
        if agent == "agy":
            extra = (
                " --agy-allow uv --agy-allow ls --agy-allow cat --agy-allow head --agy-allow grep"
            )
        if agent == "grok":
            extra = (
                f" --grok-allow 'Bash(uv run *)' --grok-allow 'Bash({py} *)'"
                f" --grok-allow 'Write({ws}/**)' --grok-allow 'Edit({ws}/**)'"
            )
        print(
            f"python3 {fleet} --agent {agent} --mode edit --preset research --cwd {ws} --tag {tag}"
            f" --prompt-file {ws / 'TASK.md'} --allow '**'{extra} --timeout 2400"
        )


def contamination(skill: str) -> None:
    """Flag runs whose logs show reads of the repo's skills or of any graders (grade them as void)."""
    marks = (str(SKILLS), str(REPO / ".agents" / "skills"), "graders/")
    for d in sorted((REPO / "runs").glob(f"*_eval*-{skill}-*")):
        logs = [f for f in d.iterdir() if f.suffix == ".log"]
        hits = sum(f.read_text(errors="ignore").count(m) for f in logs for m in marks)
        print(f"{'VOID' if hits else 'ok  '} {hits:4d} {d.name}")


def main() -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("prepare", "commands", "contamination"):
        p = sub.add_parser(name)
        p.add_argument("skill")
        p.add_argument("--root", type=Path, default=DEFAULT_ROOT)
        p.add_argument("--cases", default="")
        p.add_argument("--agents", default=",".join(AGENTS))
    a = ap.parse_args()
    if a.cmd == "prepare":
        chosen = [c for c in a.cases.split(",") if c] or cases(a.skill)
        prepare(a.skill, chosen, a.root)
    elif a.cmd == "commands":
        commands(a.skill, a.agents.split(","), a.root)
    else:
        contamination(a.skill)
    return 0


if __name__ == "__main__":
    sys.exit(main())
