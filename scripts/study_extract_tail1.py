"""Build a new TAIL-1 extract from the frozen CARRY-1 extract and ES month ends."""

import argparse
import json
import shutil
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.studies.tail1 import ROOTS

ES_TAIL = Path("features/v1/es_option_tail/monthly.parquet")
WINDOWS = ("development", "validation", "holdout")
DESK_TABLE = "desk_cost.toml"


def build(source: Path, monthly: Path, destination: Path) -> None:
    """Copy CARRY-1 and retain only ES snapshots dated and known before the holdout."""
    cfg = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())
    win = cfg["tail1"]
    if any(win[key] != cfg["carry1"][key] for key in WINDOWS):
        raise ValueError("TAIL-1 requires the CARRY-1 date windows")
    start, end = win["development"][0], win["holdout"][0]
    manifest = json.loads((source / "MANIFEST.json").read_text())
    if (
        manifest["study"] != "CARRY-1"
        or manifest["span"] != [start, end]
        or manifest["roots"] != list(ROOTS)
        or any(manifest["windows"][key] != win[key] for key in WINDOWS)
    ):
        raise ValueError("source must be the frozen pre-holdout CARRY-1 extract")
    cutoff = pd.Timestamp(end, tz="UTC")
    table = pd.read_parquet(monthly)
    dates = pd.to_datetime(table["trade_date"], utc=True).dt.normalize()
    if table["available_at"].dt.tz is None:
        raise ValueError("ES month ends require timezone-aware availability timestamps")
    keep = (
        dates.ge(pd.Timestamp(start, tz="UTC"))
        & dates.lt(cutoff)
        & table["available_at"].lt(cutoff)
    )
    cropped = table.loc[keep].sort_values("trade_date", ignore_index=True)
    if cropped.empty or cropped["trade_date"].duplicated().any():
        raise ValueError("expected unique pre-holdout ES month ends")

    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"extract destination already exists: {destination}")
    desk = (source / DESK_TABLE).resolve(strict=True)
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".tail1-", dir=destination.parent) as staging:
        extract = Path(staging) / "extract"
        shutil.copytree(source, extract, ignore=shutil.ignore_patterns(DESK_TABLE))
        # Keep the private table available by reference without writing its parameters.
        (extract / DESK_TABLE).symlink_to(desk)
        tail = extract / "es_tail"
        tail.mkdir()
        cropped.to_parquet(tail / "monthly.parquet", index=False, compression="zstd")
        manifest.update(
            {
                "study": "TAIL-1",
                "windows": win,
                "source_extract": "carry1",
                "es_tail_month_ends": [
                    str(pd.Timestamp(cropped["trade_date"].iloc[i]).date()) for i in (0, -1)
                ],
                "es_tail_valid_ljv_months": int(cropped["ljv_30d"].count()),
                "desk_cost_source": "carry1/desk_cost.toml (local link)",
            }
        )
        manifest["counts"]["es_tail/monthly"] = len(cropped)
        (extract / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
        extract.rename(destination)
    print(
        f"TAIL-1 extract  {len(cropped)} pre-holdout month ends  {cropped['ljv_30d'].count()} valid LJV"
    )


def main() -> None:
    """Parse the inputs and new destination of the study extract."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--carry", type=Path, default=DATA_DIR / "studies" / "carry1")
    parser.add_argument("--monthly", type=Path, default=DATA_DIR / ES_TAIL)
    parser.add_argument("--output", type=Path, default=DATA_DIR / "studies" / "tail1")
    args = parser.parse_args()
    build(args.carry, args.monthly, args.output)


if __name__ == "__main__":
    main()
