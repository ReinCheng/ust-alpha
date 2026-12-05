#!/usr/bin/env python3
"""Build the monthly SUP-1 supply table from the local Treasury, SOMA, GDP and GSW snapshots."""

import argparse
import csv
import logging
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.factors.supply import build_monthly_supply


def _publication_dates(path: Path) -> dict[date, date]:
    with path.open(encoding="utf-8", newline="") as file:
        reader = csv.DictReader(file)
        if reader.fieldnames is None or not {"e", "publication_date"}.issubset(reader.fieldnames):
            msg = "MSPD publication CSV needs e and publication_date columns"
            raise ValueError(msg)
        dates: dict[date, date] = {}
        for row in reader:
            e = date.fromisoformat(row["e"])
            if e in dates:
                msg = f"duplicate MSPD publication override for {e}"
                raise ValueError(msg)
            dates[e] = date.fromisoformat(row["publication_date"])
        return dates


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR, help="root of the input data")
    parser.add_argument(
        "--output", type=Path, help="defaults to features/v1/supply/monthly.parquet"
    )
    parser.add_argument(
        "--mspd-publications", type=Path, help="verified release dates, CSV e,publication_date"
    )
    args = parser.parse_args()
    root = args.data_dir
    output = args.output or root / "features" / "v1" / "supply" / "monthly.parquet"
    if output.suffix != ".parquet":
        parser.error("--output must be a .parquet path")
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")

    monthly = build_monthly_supply(
        pd.read_csv(root / "supply" / "mspd_market.csv", comment="#", dtype="str"),
        pd.read_csv(root / "supply" / "soma_tsy.csv", comment="#", dtype="str"),
        load_gsw_curve(root / "curves" / "feds200628.csv"),
        pd.read_csv(root / "macro" / "gdp.csv", comment="#"),
        publication_dates=_publication_dates(args.mspd_publications)
        if args.mspd_publications
        else None,
    )
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".supply-", dir=output.parent) as stage:
        staged = Path(stage) / output.name
        monthly.to_parquet(staged, index=False)
        staged.replace(output)
    print(
        f"Wrote {len(monthly)} MSPD months ({monthly['e'].min().date()} to {monthly['e'].max().date()})"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
