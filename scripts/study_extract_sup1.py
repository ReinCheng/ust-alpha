#!/usr/bin/env python3
"""Freeze the SUP-1 study extract from CARRY-1 and the pre-holdout monthly supply table."""

import argparse
import json
import shutil
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR


def build_extract(carry: Path, monthly: Path, output: Path) -> int:
    """Copy the CARRY-1 tables and add only supply published before the SUP-1 holdout."""
    if output.exists() or output.is_symlink():
        msg = f"extract already exists at {output}. Use a new output directory."
        raise FileExistsError(msg)
    if output.resolve().is_relative_to(carry.resolve()):
        msg = "SUP-1 output must be outside the CARRY-1 extract"
        raise ValueError(msg)
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["sup1"]
    end = windows["holdout"][0]
    source = json.loads((carry / "MANIFEST.json").read_text())
    if (
        source["study"] != "CARRY-1"
        or source["windows"]["holdout"][0] != end
        or source["span"][1] != end
        or source["span"][0] > windows["development"][0]
    ):
        msg = "CARRY-1 manifest must cover SUP-1 development through the same exclusive cutoff"
        raise ValueError(msg)

    supply = pd.read_parquet(monthly)
    published = supply["mspd_published"]
    if not isinstance(published.dtype, pd.DatetimeTZDtype) or published.isna().any():
        msg = "supply mspd_published must be a timezone-aware timestamp on every row"
        raise ValueError(msg)
    supply = supply.loc[published < pd.Timestamp(end, tz="UTC")].sort_values("e")
    if supply.empty:
        msg = f"no supply rows published before {end}"
        raise ValueError(msg)

    manifest = {
        **source,
        "study": "SUP-1",
        "windows": windows,
        "source_extract": "carry1",
        "sources": {
            "carry1": "studies/carry1",
            "supply/monthly": "features/v1/supply/monthly.parquet (MSPD, SOMA, GSW, FRED GDP)",
        },
        "spans": {
            "carry1": source["span"],
            "supply/monthly": {
                "e": [supply["e"].min().date().isoformat(), supply["e"].max().date().isoformat()],
                "mspd_published": [
                    supply["mspd_published"].min().isoformat(),
                    supply["mspd_published"].max().isoformat(),
                ],
            },
        },
        "counts": {**source["counts"], "supply/monthly": len(supply)},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".sup1-", dir=output.parent) as stage:
        staged = Path(stage) / "extract"
        shutil.copytree(carry, staged)
        (staged / "supply").mkdir()
        supply.to_parquet(staged / "supply" / "monthly.parquet", index=False)
        (staged / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
        staged.rename(output)
    return len(supply)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="root of the input data")
    parser.add_argument(
        "--supply", type=Path, help="defaults to features/v1/supply/monthly.parquet"
    )
    parser.add_argument("--output", type=Path, help="defaults to studies/sup1")
    args = parser.parse_args()
    root = args.data_dir
    output = args.output or root / "studies" / "sup1"
    monthly = args.supply or root / "features" / "v1" / "supply" / "monthly.parquet"
    count = build_extract(root / "studies" / "carry1", monthly, output)
    print(f"Wrote SUP-1 extract with {count} supply months")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
