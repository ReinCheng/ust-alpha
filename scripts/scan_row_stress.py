"""List (or strip) per-row tick-stress fields in published study outputs.

A per-row stress net (or tick cost) beside a per-row gross backs out the entry price, because the
tick term is tick_size / (price x duration). Aggregates are fine. Usage:
    uv run --locked python scripts/scan_row_stress.py            # report
    uv run --locked python scripts/scan_row_stress.py --strip    # remove the fields in place
"""

from __future__ import annotations

import argparse
import csv
import json
import re
from collections.abc import Iterator
from pathlib import Path

STRESS = re.compile(r"stress|tick_cost|tick_bp|cost_tick", re.IGNORECASE)
# Row lists that are ledgers of single trades, events or periods (not summaries of variants or cells).
LEDGER = re.compile(
    r"event|month|week|daily|trade|ledger|pair|record|hold|primary_months", re.IGNORECASE
)
LEDGER_CSV = re.compile(r"^(events|trades|weeks|months|holds|days|pairs)\.csv$")
ROOT = Path(__file__).resolve().parents[1] / "research" / "signals"


def row_lists(obj: object, path: str = "") -> Iterator[tuple[str, list[dict[str, object]]]]:
    """Yield (json path, list) for every list of at least 5 dicts."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            yield from row_lists(v, f"{path}/{k}")
    elif isinstance(obj, list):
        if len(obj) >= 5 and all(isinstance(r, dict) for r in obj):
            yield path, obj
        else:
            for i, v in enumerate(obj[:50]):
                yield from row_lists(v, f"{path}[{i}]")


def scan_json(f: Path, *, strip: bool) -> None:
    """Report (and optionally strip) per-row stress fields in one results.json."""
    data = json.loads(f.read_text())
    hits = []
    for path, rows in row_lists(data):
        if not LEDGER.search(path.rsplit("/", 1)[-1]):
            continue
        bad = sorted({k for r in rows for k in r if STRESS.search(k)})
        if not bad:
            continue
        hits.append((path, len(rows), bad))
        if strip:
            for r in rows:
                for k in bad:
                    r.pop(k, None)
    if not hits:
        return
    print(f.relative_to(ROOT.parents[1]))
    for h in hits:
        print("   ", *h)
    if strip:
        note = "per-row stress/tick-cost fields removed 2026-12-06 (they back out prices)"
        data.setdefault("intake_notes", []).append(note)
        f.write_text(json.dumps(data, indent=1) + "\n")


def scan_csv(f: Path, *, strip: bool) -> None:
    """Report (and optionally strip) stress columns in one per-row CSV ledger."""
    with f.open(newline="") as fh:
        rows = list(csv.DictReader(fh))
    header = list(rows[0]) if rows else []
    bad = [h for h in header if STRESS.search(h)]
    if not bad:
        return
    print(f.relative_to(ROOT.parents[1]), "CSV columns:", bad)
    if strip:
        keep = [h for h in header if h not in bad]
        with f.open("w", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=keep, extrasaction="ignore")
            w.writeheader()
            w.writerows(rows)


def main() -> None:
    """Scan every study's results.json and per-row CSV ledgers."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--strip", action="store_true")
    args = ap.parse_args()
    for f in sorted(ROOT.glob("*/*/results.json")):
        scan_json(f, strip=args.strip)
    for f in sorted(ROOT.glob("*/*/*.csv")):
        if LEDGER_CSV.match(f.name):
            scan_csv(f, strip=args.strip)


if __name__ == "__main__":
    main()
