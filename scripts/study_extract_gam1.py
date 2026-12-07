#!/usr/bin/env python3
"""Build the GAM-1 L0 screen extract (development only; L0 batch 2026-12-07 gam).

Usage: uv run --locked python scripts/study_extract_gam1.py

Writes ``data/studies/gam1/`` with the layout of ``scripts/l0_extract.py`` (front-contract ZN
1-minute bars, rolls, desk-v1 cost at USD 3k DV01, manifest) for sessions before 2019-01-01, plus
``option_oi/part.parquet``: the ZN-family rows of ``features/v1/zn_option_oi`` whose trade date and
``available_at`` are both before 2019-01-01. Validation and every later session stay unread.
"""

import json
import sys

import l0_extract  # scripts/ is on sys.path when run as a script

NAME = "gam1"
ROOTS = ["ZN"]


def main() -> int:
    """Write the extract (refuses to overwrite), then add the option open-interest rows."""
    end = l0_extract.DEV_END
    counts = l0_extract.build(NAME, ROOTS, end, l0_extract.DATA_DIR)
    out = (l0_extract.DATA_DIR / "studies" / NAME).resolve()
    src = l0_extract.DATA_DIR / "features" / "v1" / "zn_option_oi" / "oi" / "**" / "*.parquet"
    dst = out / "option_oi"
    dst.mkdir()
    part = dst / "part.parquet"
    con = l0_extract.connect_utc()
    con.execute(
        f"COPY (SELECT * FROM read_parquet({l0_extract.lit(src)}, hive_partitioning = true,"
        f" union_by_name = true) WHERE family = 'ZN' AND trade_date < DATE '{end}'"
        f" AND available_at < TIMESTAMPTZ '{end} 00:00:00+00' ORDER BY trade_date, instrument_id)"
        f" TO {l0_extract.lit(part)} (FORMAT parquet, COMPRESSION zstd)"
    )
    row = con.execute(
        f"SELECT count(*), max(trade_date), max(available_at) FROM read_parquet({l0_extract.lit(part)})"
    ).fetchone()
    if row is None or row[0] == 0:
        raise ValueError("no option open-interest rows were written")
    if str(row[1]) >= end or str(row[2])[:10] >= end:
        raise ValueError("an option row on or after the end of development leaked into the extract")
    counts["option_oi/ZN"] = int(row[0])
    manifest_path = out / "MANIFEST.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["study"] = "L0 screen gam1 (GAM-1)"
    manifest["counts"] = counts
    manifest["option_oi"] = {
        "source": "features/v1/zn_option_oi (scripts/build_option_oi.py)",
        "filter": f"family ZN, trade_date and available_at before {end}",
    }
    manifest_path.write_text(json.dumps(manifest, indent=1) + "\n")
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
