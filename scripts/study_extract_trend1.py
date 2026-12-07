#!/usr/bin/env python3
"""Build the TREND-1 extract: 1-minute bars of every contract before the declared holdout.

Usage: uv run --locked python scripts/study_extract_trend1.py [--data DATA]

Same layout as an L0 extract (``scripts/l0_extract.py``), but it runs to the day before the
``[trend1]`` holdout in ``configs/holdouts.toml`` (development and validation), so every bar of the
holdout is physically absent. Roots: ZT ZF ZN TN ZB UB (traded; every listed contract, so a position
rolls at 15:00 on the session before the front switches and a return never spans two contracts) and
ES (front only, reported only).
"""

import argparse
import json
import sys
import tomllib
from pathlib import Path

try:
    from scripts import l0_extract  # imported as a package (tests)
except ImportError:  # run as a script: scripts/ is on sys.path
    import l0_extract  # type: ignore[no-redef]

ROOTS = ["ZT", "ZF", "ZN", "TN", "ZB", "UB", "ES"]
ALL_CONTRACTS = (
    "ZT",
    "ZF",
    "ZN",
    "TN",
    "ZB",
    "UB",
)  # every listed contract, so rolls stay in one contract
HOLDOUTS = Path(__file__).resolve().parents[1] / "configs" / "holdouts.toml"


def holdout_start(path: Path = HOLDOUTS) -> str:
    """The first day of the ``[trend1]`` holdout."""
    return str(tomllib.loads(path.read_text())["trend1"]["holdout"][0])


def main(argv: list[str] | None = None) -> int:
    """Parse the arguments and write ``data/studies/trend1``."""
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--data", type=Path, default=l0_extract.DATA_DIR)
    a = p.parse_args(argv)
    end = holdout_start()
    counts = l0_extract.build(
        "trend1",
        ROOTS,
        end,
        a.data,
        ALL_CONTRACTS,
        cap=end,
        study="TREND-1 (development + validation)",
    )
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
