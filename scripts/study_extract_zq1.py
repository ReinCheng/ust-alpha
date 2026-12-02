#!/usr/bin/env python3
"""Build the ZQ-1 study extract: the only data the independent studies may read.

Usage: uv run --locked python scripts/study_extract_zq1.py

Writes ``data/studies/zq1/`` (local, never committed). Windows from ``configs/holdouts.toml``
``[zq1]`` are by contract month; the holdout is removed physically:
- ``settle.parquet``: daily settlements of outright 30-day Fed funds (ZQ) and 3-month SOFR (SR3)
  futures with trade dates up to 2022-12-30, plus the final settlement of every contract that
  expires on or before 2022-12-31 (first settlement after its last trading day). Columns: root,
  instrument_id, symbol, expiration (New York date of the last trading day), tick, trade_date,
  settle_px, open_interest, cleared_volume, is_final;
- ``macro.parquet``: EFFR and SOFR daily to 2022-12-30, nonfarm payrolls (latest vintage) for
  reference months to 2022-11 (December's figure was published in January 2023);
- ``instruments.parquet`` (ZQ and SR3 outrights), ``MANIFEST.json``.
"""

from __future__ import annotations

import json
import shutil
import sys
import tomllib

import duckdb
import pandas as pd

from ustalpha.config import CONFIG_DIR, REPO_ROOT

DATA = REPO_ROOT / "data"
OUT = DATA / "studies" / "zq1"
ROOTS = ("ZQ", "SR3")
LAST_DAY = pd.Timestamp("2022-12-30").date()
OUTRIGHT = r"^(ZQ|SR3)[FGHJKMNQUVXZ][0-9]{1,2}$"


def instruments() -> pd.DataFrame:
    """Outright ZQ and SR3 definitions with the New York date of the last trading day."""
    i = pd.read_parquet(DATA / "ref" / "v1" / "instruments.parquet")
    i = i[i["root"].isin(ROOTS) & i["raw_symbol"].str.match(OUTRIGHT)].copy()
    exp = pd.to_datetime(i["expiration"], utc=True).dt.tz_convert("America/New_York")
    i["expiration_date"] = exp.dt.date
    i["first_seen_date"] = pd.to_datetime(i["first_seen"]).dt.date
    return i[["instrument_id", "raw_symbol", "root", "expiration_date", "min_price_increment",
              "first_seen_date"]].drop_duplicates()  # fmt: skip


def settlements(inst: pd.DataFrame) -> pd.DataFrame:
    """Daily settlements joined to the right definition (CME reuses ids and symbols by decade)."""
    con = duckdb.connect()
    parts = []
    for root in ROOTS:
        g = DATA / "ref" / "v1" / "daily_stats" / f"root={root}" / "**" / "*.parquet"
        parts.append(con.execute(
            f"""SELECT instrument_id, symbol, trade_date, settle_px, open_interest, cleared_volume
                FROM read_parquet('{g}', hive_partitioning = true)
                WHERE regexp_matches(symbol, '{OUTRIGHT}') AND settle_px IS NOT NULL"""
        ).df())  # fmt: skip
    s = pd.concat(parts, ignore_index=True)
    s["trade_date"] = pd.to_datetime(s["trade_date"]).dt.date
    m = s.merge(inst, left_on=["instrument_id", "symbol"], right_on=["instrument_id", "raw_symbol"])
    # the definition whose life covers the trade date: listed before it, expiring after it - 10 days
    ok = (m["first_seen_date"] <= m["trade_date"]) & (
        m["expiration_date"] >= m["trade_date"] - pd.Timedelta(days=10)
    )
    m = m[ok].sort_values(["instrument_id", "symbol", "trade_date", "expiration_date"])
    m = m.drop_duplicates(["instrument_id", "symbol", "trade_date"], keep="first")
    after = m[m["trade_date"] > m["expiration_date"]]
    first_after = after.groupby(["root", "symbol", "expiration_date"])["trade_date"].min()
    m = m.merge(first_after.rename("final_date").reset_index(),
                on=["root", "symbol", "expiration_date"], how="left")  # fmt: skip
    m["is_final"] = m["trade_date"] == m["final_date"]
    m = m[(m["trade_date"] <= m["expiration_date"]) | m["is_final"]]
    m = m.rename(columns={"min_price_increment": "tick", "expiration_date": "expiration"})
    cols = ["root", "instrument_id", "symbol", "expiration", "tick", "trade_date", "settle_px",
            "open_interest", "cleared_volume", "is_final"]  # fmt: skip
    return m[cols].sort_values(["root", "expiration", "trade_date"]).reset_index(drop=True)


def macro() -> pd.DataFrame:
    """EFFR, SOFR (daily) and payrolls (monthly, latest vintage) cut at the holdout."""
    out = []
    for name in ("effr", "sofr", "payems"):
        x = pd.read_csv(DATA / "macro" / f"{name}.csv", comment="#", parse_dates=["date"])
        cut = pd.Timestamp("2022-11-01") if name == "payems" else pd.Timestamp(LAST_DAY)
        x = x[x["date"] <= cut].rename(columns={name: "value"}).assign(series=name)
        out.append(x)
    return pd.concat(out, ignore_index=True)


def main() -> int:
    """Build the extract."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["zq1"]
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    inst = instruments()
    s = settlements(inst)
    keep = (s["trade_date"] <= LAST_DAY) | (
        s["is_final"] & (s["expiration"] <= pd.Timestamp("2022-12-31").date())
    )
    s = s[keep]
    assert not (s["is_final"] & (s["expiration"] > pd.Timestamp("2022-12-31").date())).any()
    s.to_parquet(OUT / "settle.parquet", index=False)
    inst.to_parquet(OUT / "instruments.parquet", index=False)
    mac = macro()
    mac.to_parquet(OUT / "macro.parquet", index=False)
    counts = (
        {f"settle/{r}": int((s["root"] == r).sum()) for r in ROOTS}
        | {f"final/{r}": int((s["is_final"] & (s["root"] == r)).sum()) for r in ROOTS}
        | {f"macro/{n}": int((mac["series"] == n).sum()) for n in ("effr", "sofr", "payems")}
    )
    manifest = {"study": "ZQ-1", "windows": win, "last_trade_date": str(LAST_DAY),
                "excluded": "daily settlements after 2022-12-30 and final settlements of contracts "
                            "expiring after 2022-12-31; macro after 2022-12-30 (payrolls after "
                            "reference month 2022-11)", "counts": counts}  # fmt: skip
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
