#!/usr/bin/env python3
"""Build the FPUT-1 round-1 extract (development and validation; README section 2).

Usage: uv run --locked python scripts/study_extract_fput1.py

Writes ``data/studies/fput1/`` with the layout of ``scripts/l0_extract.py`` (front-contract 1-minute
bars of ES, ZT and ZF, every SR3 contract, rolls, desk-v1 cost at USD 3k DV01, manifest) for sessions
2010-06-07 up to, not including, 2022-01-01: the holdout starts 2022-01-01 and is not in the extract.
"""

import json
import sys

import l0_extract  # scripts/ is on sys.path when run as a script

END = "2022-01-01"  # end of validation ([fput1]); the holdout is never extracted here
ROOTS = ["ES", "ZT", "ZF", "SR3"]


def main() -> int:
    """Write the extract (refuses to overwrite)."""
    l0_extract.DEV_END = END  # this study's validation ends later than an L0 screen's development
    counts = l0_extract.build("fput1", ROOTS, END, l0_extract.DATA_DIR, ("SR3",))
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
