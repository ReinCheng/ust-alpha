"""Normalise L0 trial records to the repo schema (``ustalpha.decisions.validate_trial``).

- candidate ids become ``<ID>/<arm>/<variant>`` with one hyphen in the ID (``XSROOT-WF-1`` ->
  ``XSROOTWF-1``) and an alphanumeric arm (``S1-5y`` -> arm ``S1``, variant ``5y-<build>``);
- a record whose status is not ok/failed, or an ok record with an undefined value, becomes
  ``failed`` with the reason in its note.

Usage: ``uv run --locked python scripts/l0_fix_ids.py research/signals/L0/trials.jsonl <more files>``
"""

import json
import math
import re
import sys
from pathlib import Path

CAND = re.compile(r"^[A-Z0-9]+-[0-9A-Za-z]+/[A-Za-z0-9]+/[A-Za-z0-9_.-]+$")


def fix(cid: str) -> str:
    """Repair one candidate id."""
    parts = cid.split("/")
    head = parts[0]
    if head.count("-") > 1:
        stem, _, num = head.rpartition("-")
        head = stem.replace("-", "") + "-" + num
    if len(parts) >= 3:
        hyp, var = parts[1], "-".join(parts[2:])
        m = re.match(r"^([A-Za-z0-9]+)[-_](.+)$", hyp)
        if m:
            hyp, var = m.group(1), m.group(2) + "-" + var
        return f"{head}/{hyp}/{var}"
    return cid


def main(paths: list[str]) -> None:
    """Rewrite each file in place; print how many records changed."""
    for name in paths:
        path = Path(name)
        out: list[str] = []
        changed = 0
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            rec = json.loads(line)
            touched = False
            if not CAND.match(rec["candidate_id"]):
                rec["candidate_id"] = fix(rec["candidate_id"])
                touched = True
            value = rec.get("value")
            undefined = value is None or (isinstance(value, float) and not math.isfinite(value))
            if rec.get("status") not in {"ok", "failed"} or (
                rec.get("status") == "ok" and undefined
            ):
                note = f"{rec.get('note', '')} | status was {rec.get('status')}; value undefined"
                rec["note"] = note.strip(" |")
                rec["status"] = "failed"
                touched = True
            out.append(json.dumps(rec) if touched else line)
            changed += touched
        path.write_text("\n".join(out) + "\n", encoding="utf-8")
        print(name, changed)


if __name__ == "__main__":
    main(sys.argv[1:])
