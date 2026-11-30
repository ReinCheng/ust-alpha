#!/usr/bin/env python3
"""Download the $0 Databento Standard data in waves (plan: docs/DATA_PLAN_STANDARD.md).

Usage:
    uv run --locked python scripts/databento_download.py --wave D [--workers 4] [--limit N] [--dry-run]

Waves (oldest window first inside each wave, because the free L1 and depth windows roll daily):
    D  depth: mbo for the front and second Treasury contracts, last month, one file per UTC day
    B  L1: Treasury trades/tbbo/bbo-1s, STIR trades, option trades, last 12 months, per day
    A  L0 history since 2010: Treasury, STIR (incl. Eurodollar), Eris/yield/UMBS/bill/ICS roots,
       cross-asset 1-minute bars, all-CME daily bars, per year
    C  options L0 since 2010 (bars, statistics, definitions), per month
    E  everything else verified at $0 (configs/databento_wave_e.toml): weekly Treasury options, more
       STIR options incl. Eurodollar, Eris/MAC/TAS rates futures, broad futures, cross-asset option
       chains and statistics, status events, 12-month cross-asset trades

Windows listed in configs/databento_split.toml (whole-window requests that time out with HTTP 504)
are fetched in smaller pieces in the group folder "<group>_split".
Every request is quoted first and refused unless it costs exactly $0 (ustalpha.data.databento_ingest).
Files go to data/databento/ (never committed); data/databento/manifest.jsonl records each file.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import sys
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor, as_completed

import databento as db

from ustalpha.config import CONFIG_DIR
from ustalpha.data.databento_ingest import (
    DATA_ROOT,
    CostGuardError,
    DiskGuardError,
    Manifest,
    Shard,
    ShardBusyError,
    daily_windows,
    fetch,
    load_key,
    monthly_windows,
    shards,
    split_shard,
    yearly_windows,
)

UST = ("ZT", "Z3N", "ZF", "ZN", "TN", "TWE", "ZB", "UB")
UST_PARENTS = [f"{r}.FUT" for r in UST]
UST_FRONT2 = [f"{r}.v.{i}" for r in UST for i in (0, 1)]
STIR_PARENTS = ["SR3.FUT", "SR1.FUT", "ZQ.FUT"]
STIR_L0 = [*STIR_PARENTS, "GE.FUT"]
EXTRA_ROOTS = [
    f"{r}.FUT"
    for r in (
        "YIT", "YIW", "YIB", "YIY", "ETU", "EWV", "EBN", "EYT",  # Eris SOFR swap futures, Treasury-Eris spreads
        "2YY", "5YY", "10Y", "30Y",  # yield futures
        "45U", "50U", "55U", "60U",  # UMBS TBA futures
        "TBF3",  # 13-week bill futures
        "TUT", "TUF", "FYT", "NOB", "NON", "BOB",  # inter-commodity curve spreads
    )
]  # fmt: skip
CROSS = [
    f"{r}.FUT"
    for r in ("ES", "NQ", "RTY", "YM", "CL", "NG", "GC", "SI", "HG", "6E", "6J", "6B", "6A", "6C", "BTC")
]  # fmt: skip
UST_OPT = ["OZN.OPT", "OZB.OPT", "OZF.OPT", "OZT.OPT", "OUB.OPT", "OTN.OPT"]
STIR_OPT = ["SR3.OPT", "S0.OPT", "S2.OPT", "S3.OPT", "OZQ.OPT"]

TODAY = dt.datetime.now(dt.UTC).date()
L0_START = dt.date(2010, 6, 7)
L1_START = TODAY - dt.timedelta(
    days=366
)  # free L1 window: last 12 months (re-checked by the $0 guard)
DEPTH_START = TODAY - dt.timedelta(days=32)  # free depth window: last month
END = TODAY  # full UTC days only; the current day is picked up by the next run


def plan(wave: str) -> list[Shard]:
    if wave == "D":
        return shards("D", "ust_front2", UST_FRONT2, "continuous", ["mbo"],
                      daily_windows(DEPTH_START, END))  # fmt: skip
    if wave == "B":
        days = list(daily_windows(L1_START, END))
        return (
            shards("B", "ust", UST_PARENTS, "parent", ["trades", "tbbo", "bbo-1s"], days)
            + shards("B", "stir", STIR_PARENTS, "parent", ["trades"], days)
            + shards("B", "options", UST_OPT + STIR_OPT, "parent", ["trades"], days)
        )
    if wave == "A":
        yrs = list(yearly_windows(L0_START, END))
        return (
            shards("A", "ust", UST_PARENTS, "parent",
                   ["ohlcv-1m", "statistics", "definition", "status", "ohlcv-1s"], yrs)
            + shards("A", "stir", STIR_L0, "parent", ["ohlcv-1m", "statistics", "definition", "status"], yrs)
            + shards("A", "extra", EXTRA_ROOTS, "parent", ["ohlcv-1m", "statistics", "definition"], yrs)
            + shards("A", "cross", CROSS, "parent", ["ohlcv-1m"], yrs)
            + shards("A", "all_cme", ["ALL_SYMBOLS"], "raw_symbol", ["ohlcv-1d"], yrs)
        )  # fmt: skip
    if wave == "C":
        months = list(monthly_windows(L0_START, END))
        return shards("C", "options", UST_OPT + STIR_OPT, "parent",
                      ["ohlcv-1d", "ohlcv-1m", "statistics", "definition"], months)  # fmt: skip
    if wave == "E":
        cfg = tomllib.loads((CONFIG_DIR / "databento_wave_e.toml").read_text())
        yrs = list(yearly_windows(L0_START, END))
        days = list(daily_windows(L1_START, END))
        out: list[Shard] = []
        for group, g in cfg.items():  # L1 first inside the wave: its window rolls daily
            out += shards("E", group, g["symbols"], "parent", g["l1"], days)
        for group, g in cfg.items():
            out += shards("E", group, g["symbols"], "parent", g["l0"], yrs)
        return out
    msg = f"unknown wave {wave!r}"
    raise SystemExit(msg)


def apply_splits(todo: list[Shard], wave: str) -> list[Shard]:
    """Replace the shards listed in configs/databento_split.toml by their smaller pieces."""
    cfg = tomllib.loads((CONFIG_DIR / "databento_split.toml").read_text()).get(wave, {})
    out: list[Shard] = []
    stack = list(reversed(todo))
    while stack:  # a piece can be split again (group "<group>_split" in the config)
        s = stack.pop()
        g = cfg.get(s.group, {})
        if s.start[:10] in g.get(s.schema, []):
            stack += reversed(split_shard(s, int(g["days"])))
        else:
            out.append(s)
    return out


def main() -> int:  # noqa: PLR0912, PLR0915  (CLI: one branch per option)
    ap = argparse.ArgumentParser()
    ap.add_argument("--wave", required=True, choices=["A", "B", "C", "D", "E"])
    ap.add_argument("--workers", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0, help="only the first N shards (pilot)")
    ap.add_argument("--dry-run", action="store_true", help="list shards, download nothing")
    ap.add_argument("--schema", action="append", help="only these schemas (repeatable)")
    ap.add_argument("--group", action="append", help="only these symbol groups (repeatable)")
    ap.add_argument("--newest-first", action="store_true", help="newest windows first")
    a = ap.parse_args()

    todo = apply_splits(plan(a.wave), a.wave)
    if a.schema:
        todo = [s for s in todo if s.schema in a.schema]
    if a.group:
        todo = [s for s in todo if s.group in a.group]
    if a.newest_first:
        todo = sorted(todo, key=lambda s: s.start, reverse=True)
    if a.limit:
        todo = todo[: a.limit]
    manifest = Manifest()
    pending = [s for s in todo if not manifest.has(s, DATA_ROOT)]
    print(f"wave {a.wave}: {len(todo)} shards, {len(todo) - len(pending)} already done")
    if a.dry_run:
        for s in pending[:20]:
            print("  ", s.relpath, s.start, s.end)
        return 0

    key = load_key()
    client = db.Historical(key)
    failures = DATA_ROOT / "failures.jsonl"
    n_ok = n_bytes = n_fail = 0
    t0 = time.time()
    with ThreadPoolExecutor(a.workers) as ex:
        futs = {ex.submit(fetch, client, s, manifest): s for s in pending}
        for f in as_completed(futs):
            s = futs[f]
            try:
                row = f.result()
                n_ok += 1
                n_bytes += row["bytes"]
                if n_ok % 25 == 0 or n_ok == len(pending):
                    print(f"  {n_ok}/{len(pending)} done, {n_bytes / 1e9:.2f} GB, {time.time() - t0:.0f}s",
                          flush=True)  # fmt: skip
            except DiskGuardError as e:  # stop the whole run
                print(f"  STOPPED {e}", flush=True)
                for other in futs:
                    other.cancel()
                n_fail += 1
                break
            except ShardBusyError as e:  # another run has it; it will be recorded there
                print(f"  BUSY {e}", flush=True)
            except CostGuardError as e:  # refuse, never pay
                n_fail += 1
                print(f"  REFUSED {e}", flush=True)
                with failures.open("a") as fh:
                    fh.write(
                        json.dumps({"relpath": s.relpath, "error": str(e), "kind": "cost"}) + "\n"
                    )
            except Exception as e:  # report and continue; the next run retries
                n_fail += 1
                msg = f"{type(e).__name__}: {str(e).replace(key, '<key>')[:300]}"
                print(f"  FAILED {s.relpath}: {msg}", flush=True)
                with failures.open("a") as fh:
                    fh.write(
                        json.dumps({"relpath": s.relpath, "error": msg, "kind": "error"}) + "\n"
                    )
    print(
        f"wave {a.wave}: {n_ok} ok, {n_fail} failed, {n_bytes / 1e9:.2f} GB in {time.time() - t0:.0f}s"
    )
    return 0 if n_fail == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
