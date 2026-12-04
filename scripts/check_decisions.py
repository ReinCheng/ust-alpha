#!/usr/bin/env python3
"""Validate every ``research/signals/<ID>/decision.json`` and ``trials.jsonl`` (PROCESS.md 5-6).

Usage: uv run --locked python scripts/check_decisions.py   (exit 1 and list the problems)
"""

from __future__ import annotations

from ustalpha.decisions import check_all


def main() -> int:
    problems = check_all()
    for p in problems:
        print("PROBLEM:", p)
    print(f"decision and trial records: {'FAIL' if problems else 'ok'}")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
