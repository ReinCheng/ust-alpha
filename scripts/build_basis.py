#!/usr/bin/env python3
"""Build versioned daily Treasury futures basis from local FedInvest and CME data."""

import argparse
from datetime import date
from pathlib import Path

from ustalpha.config import DATA_DIR
from ustalpha.data import basis, cash, funding, store


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, default=DATA_DIR, help="read-only local input tree"
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        help="new version directory, default derived/basis/v1 under data-dir",
    )
    parser.add_argument("--start", type=date.fromisoformat, default=basis.FIRST_SESSION)
    parser.add_argument(
        "--end", type=date.fromisoformat, help="inclusive session bound, default latest local roll"
    )
    parser.add_argument("--panel-version", help="rates_1m panel version, default latest")
    args = parser.parse_args()
    data: Path = args.data_dir
    output: Path = args.output_dir or data / "derived" / "basis" / "v1"
    if output.exists():
        parser.error(f"output directory already exists: {output}")
    version = args.panel_version or store.latest_version("rates_1m", data)
    marks = basis.read_futures_marks(args.start, args.end, data=data, panel_version=version)
    last = marks["session_date"].max().date()
    frame = basis.build_panel(
        marks,
        cash.prices(args.start, last, root=data / "cash" / "fedinvest"),
        cash.securities(root=data / "cash" / "securities"),
        cash.auctions(root=data / "cash" / "securities"),
        funding.reference_rates(
            basis.FUNDING_TYPES, end=last, root=data / "funding" / "nyfed_rates"
        ),
    )
    parts = basis.write_basis(frame, output)
    print(f"Built {len(frame):,} basis rows through {last} using rates_1m/{version}")
    print(f"Wrote {len(parts)} annual partitions to {output}")


if __name__ == "__main__":
    main()
