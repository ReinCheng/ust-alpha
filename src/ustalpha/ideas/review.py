"""Parse cross-review answers (contract: ``scripts/idea_review.py`` docstring)."""

from __future__ import annotations

import re

VERDICT = {"K": "keep", "M": "maybe", "D": "drop"}
_ID = r"(?:CX|GK|GM|CL)-\d{3}"
_LINE = re.compile(rf"^\s*-?\s*({_ID})\s*\|\s*([KMD])\s*\|\s*([^|]*)\|\s*(.*)$")


def parse_review_lines(text: str) -> list[dict[str, str]]:
    """Rows ``{id, vote, dup_of, reason}`` from the ```review fence (or the whole text if absent).

    Malformed lines are skipped; a later line for the same id replaces an earlier one.
    """
    m = re.search(r"```review\s*\n(.*?)```", text, re.DOTALL)
    body = m.group(1) if m else text
    rows: dict[str, dict[str, str]] = {}
    for ln in body.splitlines():
        hit = _LINE.match(ln)
        if not hit:
            continue
        idea_id, v, dup, why = hit.groups()
        dup = dup.strip()
        rows[idea_id] = {
            "id": idea_id,
            "vote": VERDICT[v],
            "dup_of": dup if re.fullmatch(_ID, dup) else "",
            "reason": why.strip(),
        }
    return list(rows.values())
