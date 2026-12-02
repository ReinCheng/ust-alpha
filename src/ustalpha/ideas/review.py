"""Parse cross-review answers (contract: ``scripts/idea_review.py`` docstring)."""

from __future__ import annotations

import re
from typing import TypedDict


class ReviewRow(TypedDict):
    """One idea's peer-review vote and supporting text."""

    id: str
    vote: str
    dup_of: str
    reason: str


class RetagRow(TypedDict):
    """One idea's revised holding-period classification."""

    id: str
    horizon_class: str
    horizon_min: str
    note: str


VERDICT = {"K": "keep", "M": "maybe", "D": "drop"}
_ID = r"(?:CX|GK|GM|CL)-\d{3}"
_LINE = re.compile(rf"^\s*-?\s*({_ID})\s*\|\s*([KMD])\s*\|\s*([^|]*)\|\s*(.*)$")


def parse_review_lines(text: str) -> list[ReviewRow]:
    """Rows ``{id, vote, dup_of, reason}`` from the ```review fence (or the whole text if absent).

    Malformed lines are skipped; a later line for the same id replaces an earlier one.
    """
    m = re.search(r"```review\s*\n(.*?)```", text, re.DOTALL)
    body = m.group(1) if m else text
    rows: dict[str, ReviewRow] = {}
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


_RETAG = re.compile(
    rf"^\s*-?\s*({_ID})\s*\|\s*(conditioner|intraday|daily|multiday|weekly_plus)\s*\|\s*([^|]*)\|\s*(.*)$"
)


def parse_retag_lines(text: str) -> list[RetagRow]:
    """Rows ``{id, horizon_class, horizon_min, note}`` from the ```retag fence (empty if absent).

    ``conditioner`` keeps the entry a conditioner (horizon_class "");
    ``-`` keeps the old horizon_min.
    """
    m = re.search(r"```retag\s*\n(.*?)```", text, re.DOTALL)
    if m is None:
        return []
    rows: dict[str, RetagRow] = {}
    for ln in m.group(1).splitlines():
        hit = _RETAG.match(ln)
        if not hit:
            continue
        idea_id, hc, hmin, why = hit.groups()
        hmin = hmin.strip().strip('"')
        rows[idea_id] = {
            "id": idea_id,
            "horizon_class": "" if hc == "conditioner" else hc,
            "horizon_min": "" if hmin in {"-", ""} else hmin,
            "note": why.strip(),
        }
    return list(rows.values())
