#!/usr/bin/env python3
"""Build the STIR-1 study extract: the only data the independent studies may read.

Usage: uv run --locked python scripts/study_extract_stir1.py

Writes ``data/studies/stir1/`` (local, never committed). Windows from ``configs/holdouts.toml``
``[stir1]``; the holdout is removed physically (``research/signals/STIR-1/README.md`` section 2):
- ``settle.parquet``: daily settlements of outright one-month SOFR (SR1) and 30-day Fed funds (ZQ)
  futures with trade dates up to 2024-11-29 (the last trading day of the validation window), plus
  the final settlement of every contract whose month ends by 2024-11-30 (first settlement after
  its last trading day). Columns: root, instrument_id, symbol, expiration (New York date of the
  last trading day), tick, trade_date, settle_px, open_interest, cleared_volume, is_final;
- ``macro.parquet``: daily EFFR and SOFR (percent) and RRP balances (USD billion, FRED RRPONTSYD)
  to 2024-11-29;
- ``instruments.parquet`` (SR1 and ZQ outrights), ``MANIFEST.json``.
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
import sys
import tomllib

import duckdb
import pandas as pd

from ustalpha.config import CONFIG_DIR, REPO_ROOT

DATA = REPO_ROOT / "data"
OUT = DATA / "studies" / "stir1"
ROOTS = ("SR1", "ZQ")
LAST_DAY = dt.date(2024, 11, 29)
LAST_MONTH_END = dt.date(2024, 11, 30)
OUTRIGHT = r"^(SR1|ZQ)[FGHJKMNQUVXZ][0-9]{1,2}$"
SERIES = ("effr", "sofr", "rrp")


def instruments() -> pd.DataFrame:
    """Outright SR1 and ZQ definitions with the New York date of the last trading day."""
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
    """EFFR, SOFR and RRP (daily) cut at the end of the validation window."""
    out = []
    for name in SERIES:
        x = pd.read_csv(DATA / "macro" / f"{name}.csv", comment="#", parse_dates=["date"])
        x = x[x["date"] <= pd.Timestamp(LAST_DAY)].rename(columns={name: "value"})
        out.append(x.assign(series=name))
    return pd.concat(out, ignore_index=True)


def main() -> int:
    """Build the extract."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["stir1"]
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir(parents=True)
    inst = instruments()
    s = settlements(inst)
    # a contract month ends on or after its last trading day: final settlements of months to 2024-11
    keep = (s["trade_date"] <= LAST_DAY) | (s["is_final"] & (s["expiration"] <= LAST_MONTH_END))
    s = s[keep]
    assert not (s["trade_date"] > LAST_DAY).any() or bool(
        (s.loc[s["trade_date"] > LAST_DAY, "expiration"] <= LAST_MONTH_END).all()
    )
    s.to_parquet(OUT / "settle.parquet", index=False)
    inst.to_parquet(OUT / "instruments.parquet", index=False)
    mac = macro()
    assert mac["date"].max() <= pd.Timestamp(LAST_DAY)
    mac.to_parquet(OUT / "macro.parquet", index=False)
    counts = (
        {f"settle/{r}": int((s["root"] == r).sum()) for r in ROOTS}
        | {f"final/{r}": int((s["is_final"] & (s["root"] == r)).sum()) for r in ROOTS}
        | {f"macro/{n}": int((mac["series"] == n).sum()) for n in SERIES}
    )
    manifest = {"study": "STIR-1", "windows": win, "last_trade_date": str(LAST_DAY),
                "excluded": "daily settlements after 2024-11-29, final settlements of contract "
                            "months after 2024-11, macro after 2024-11-29", "counts": counts}  # fmt: skip
    (OUT / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
