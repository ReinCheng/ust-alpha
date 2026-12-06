#!/usr/bin/env python3
"""Build the ROLL-2 / RREV-1 study extract: roll-pair bars, settlements and the roll schedule, before 2023.

Usage: uv run --locked python scripts/study_extract_roll2.py [--output DIR]

ROLL-2 (H1) and RREV-1 (H2) (``research/signals/ROLL-2/README.md``) use the quarterly rolls of ZT,
ZF, ZN, TN, ZB and UB whose first notice day (FND) falls 2010-06-07..2022-12-31 for development and
validation; the holdout (FND 2023-01-01..2026-11-30) is removed, so no bar, settlement or quality
row dated 2023 or later is kept. Each roll's pair (the expiring "front" contract and the "next"
quarterly) is chosen by the exchange calendar (``ustalpha.studies.roll2.roll_schedule``), never by
volume. Writes ``data/studies/roll2/`` (local, never committed; refuses to overwrite an existing
extract, which is frozen once built):
- ``bars_1m/root=<R>/part.parquet``: 1-minute bars starting 14:00-15:14 New York of the front and
  next outrights and of the listed front-next calendar spread, sessions from the session after the
  previous roll's FND to FND+2 (``leg``, ``fnd``);
- ``settlements.parquet``: CME daily settlement and open interest of the same instruments and
  sessions;
- ``rolls.parquet``: the roll schedule with instrument ids and ticks (definitions only);
- ``instruments.parquet``: the matched definitions rows;
- ``quality.csv`` (rows starting before 2023);
- ``desk_cost.toml``: the desk's cost per order at USD 3k DV01 for each root only (``PROCESS.md``
  section 3: workers get the decision-size cost, not the table; valid at 3k only);
- ``MANIFEST.json`` (with the rolls whose contracts are absent from the definitions, e.g. TN before
  2016).
"""

import argparse
import datetime as dt
import json
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any

import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit
from ustalpha.eval import desk_cost
from ustalpha.studies.roll2 import PRIMARY_ROOTS, ROOTS, add_business_days, roll_schedule

START, CUT = "2010-06-07", "2023-01-01"
FIRST_SESSION, LAST_FND = dt.date(2010, 6, 7), dt.date(2022, 12, 31)
DESK_TABLE = "desk_cost.toml"
NY = "America/New_York"
CLOCK = ("14:00", "15:14")  # bar starts kept, New York
DEF_COLS = ["instrument_id", "raw_symbol", "root", "instrument_class", "expiration",
            "min_price_increment", "first_seen", "last_seen"]  # fmt: skip


@dataclass(frozen=True, slots=True, kw_only=True)
class Sources:
    """Where the raw inputs live (the defaults are the repository's ``data/`` and ``configs/``)."""

    norm: Path
    ref: Path
    quality: Path
    desk: Path


def check_windows(win: dict[str, Any]) -> None:
    """Refuse windows that would put a holdout roll inside the extract."""
    if win["development"][0] != START:
        raise ValueError(f"roll2 development must start on {START}")
    if win["validation"][1] >= CUT or win["holdout"][0] < CUT:
        raise ValueError(
            "roll2 windows must end validation before 2023 and start the holdout after it"
        )


def cut_csv(src: Path, dst: Path, date_col: str) -> int:
    """Copy a table keeping rows dated before ``CUT`` exactly as published; return the count."""
    rows = pd.read_csv(src, dtype=str, keep_default_na=False)
    rows = rows[rows[date_col] < CUT]
    dst.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(dst, index=False)
    return len(rows)


def desk_at_decision_size(text: str) -> tuple[str, list[str]]:
    """A desk table holding only each root's cost per order at ``DECISION_K`` (flat, 3k only).

    Returns the TOML text and the roots found. The fitted parameters are not written.
    """
    k = desk_cost.DECISION_K
    models = desk_cost.parse(text)
    lines = ["# desk-v1 cost per order at USD 3k DV01 only (ROLL-2 extract); valid at 3k only"]
    found: list[str] = []
    for root in ROOTS:
        m = next((m for m in models.values() if m.root == root), None)
        if m is None:
            continue
        found.append(root)
        lines += [
            "",
            f"[instruments.{root}]",
            f'root = "{root}"',
            f"cost1 = {-m.order_cost_bp(k)!r}",
            "cost2 = 0.0",
            f"dv01_min_k = {k!r}",
            f"dv01_max_k = {k!r}",
        ]
    return "\n".join(lines) + "\n", found


def _match(defs: pd.DataFrame, symbol: str, cls: str, expiry: dt.date, on: dt.date) -> pd.DataFrame:
    """Definition rows of ``symbol`` expiring in ``expiry``'s month and listed on ``on``."""
    x = defs[(defs["raw_symbol"] == symbol) & (defs["instrument_class"] == cls)]
    exp = pd.to_datetime(x["expiration"])
    x = x[(exp.dt.year == expiry.year) & (exp.dt.month == expiry.month)]
    seen = pd.to_datetime(x["first_seen"]).dt.date
    last = pd.to_datetime(x["last_seen"]).dt.date
    return x[(seen <= on) & (last >= on)]


def schedule(defs: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    """The roll schedule with matched instrument ids and ticks; also the unmatched rolls.

    Raises:
        ValueError: if a roll of a primary root (ZN, ZB, UB) cannot be matched to exactly one
            definition per instrument, or any match is ambiguous.
    """
    rows, missing = [], []
    for root in ROOTS:
        for r in roll_schedule(root, FIRST_SESSION, LAST_FND).itertuples():
            d = r.delivery
            ny, nm0 = divmod(d.year * 12 + d.month - 1 + 3, 12)
            legs = {
                "front": _match(defs, r.front_symbol, "F", d, r.fnd_m10),
                "next": _match(defs, r.next_symbol, "F", dt.date(ny, nm0 + 1, 1), r.fnd_m10),
                "spread": _match(defs, r.spread_symbol, "S", d, r.fnd_m10),
            }
            n = {k: len(v) for k, v in legs.items()}
            if any(v > 1 for v in n.values()):
                raise ValueError(f"{r.spread_symbol} (FND {r.fnd}): ambiguous definitions {n}")
            if any(v == 0 for v in n.values()):
                if root in PRIMARY_ROOTS:
                    raise ValueError(f"{r.spread_symbol} (FND {r.fnd}): no definition {n}")
                missing.append(f"{root} {r.fnd}")
                continue
            row = r._asdict()
            row.pop("Index")
            row["start_session"] = max(add_business_days(r.prev_fnd, 1), FIRST_SESSION)
            row["end_session"] = add_business_days(r.fnd, 2)
            for leg, x in legs.items():
                row[f"{leg}_id"] = int(x["instrument_id"].iloc[0])
                row[f"{leg}_tick"] = float(x["min_price_increment"].iloc[0])
            rows.append(row)
    return pd.DataFrame(rows), missing


def _keys(sched: pd.DataFrame) -> pd.DataFrame:
    """One row per (root, roll, leg): instrument id, symbol and the session range kept."""
    out = []
    for leg in ("front", "next", "spread"):
        k = sched[["root", "fnd", f"{leg}_id", f"{leg}_symbol", "start_session", "end_session"]]
        out.append(
            k.rename(columns={f"{leg}_id": "instrument_id", f"{leg}_symbol": "symbol"}).assign(
                leg=leg
            )
        )
    return pd.concat(out, ignore_index=True)


def write_tables(src: Sources, out: Path) -> tuple[dict[str, int], pd.DataFrame, list[str]]:
    """Write the schedule, definitions and quality rows; return counts, schedule, unmatched."""
    defs = pd.read_parquet(src.ref / "instruments.parquet", columns=DEF_COLS)
    defs = defs[defs["root"].isin(ROOTS)]
    sched, missing = schedule(defs)
    sched.to_parquet(out / "rolls.parquet", index=False)
    ids = set(sched[["front_id", "next_id", "spread_id"]].to_numpy().ravel().tolist())
    keep = defs[defs["instrument_id"].isin(ids)]
    keep = keep[pd.to_datetime(keep["first_seen"]) < pd.Timestamp(CUT)]
    keep.reset_index(drop=True).to_parquet(out / "instruments.parquet", index=False)
    counts = {
        "rolls": len(sched),
        "instruments": len(keep),
        "quality": cut_csv(src.quality, out / "quality.csv", "date_from"),
    }
    return counts, sched, missing


def write_prices(src: Sources, out: Path, sched: pd.DataFrame) -> dict[str, int]:
    """Write the roll-pair bars and the daily settlements; return the counts."""
    con = connect_utc()
    keys = _keys(sched)
    con.register("k", keys)
    hm = f"strftime(timezone('{NY}', b.ts_event), '%H:%M')"
    counts: dict[str, int] = {}
    for root in ROOTS:
        glob = src.norm / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
        q = f"""
            SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol,
                   b.open, b.high, b.low, b.close, b.volume, k.leg, k.fnd
            FROM read_parquet({lit(glob)}, hive_partitioning = true, union_by_name = true) b
            JOIN (SELECT * FROM k WHERE root = {lit(root)}) k
              ON b.instrument_id = k.instrument_id AND b.symbol = k.symbol
             AND b.session_date BETWEEN k.start_session AND k.end_session
            WHERE b.session_date < DATE '{CUT}' AND {hm} BETWEEN '{CLOCK[0]}' AND '{CLOCK[1]}'
            ORDER BY b.ts_event, k.leg
        """
        dst = out / "bars_1m" / f"root={root}"
        dst.mkdir(parents=True)
        con.execute(f"COPY ({q}) TO {lit(dst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)")  # fmt: skip
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(dst / 'part.parquet')})"
        ).fetchone()
        counts[f"bars_1m/{root}"] = int(n[0]) if n else 0
    parts = [
        f"""
        SELECT k.root, k.leg, k.fnd, s.instrument_id, s.symbol, s.trade_date, s.settle_px,
               s.settle_final, s.settle_at, s.open_interest, s.open_interest_at
        FROM read_parquet({lit(src.ref / "daily_stats" / f"root={root}" / "**" / "*.parquet")},
                          hive_partitioning = true, union_by_name = true) s
        JOIN (SELECT * FROM k WHERE root = {lit(root)}) k
          ON s.instrument_id = k.instrument_id AND s.symbol = k.symbol
         AND s.trade_date BETWEEN k.start_session AND k.end_session
        WHERE s.trade_date < DATE '{CUT}'
        """
        for root in ROOTS
    ]
    settle = out / "settlements.parquet"
    con.execute(f"COPY ({' UNION ALL '.join(parts)} ORDER BY root, fnd, leg, trade_date) "
                f"TO {lit(settle)} (FORMAT parquet)")  # fmt: skip
    for root in ROOTS:
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(settle)}) WHERE root = {lit(root)}"
        ).fetchone()
        counts[f"settlements/{root}"] = int(n[0]) if n else 0
    return counts


def build(src: Sources, output: Path, *, win: dict[str, Any]) -> dict[str, int]:
    """Write the extract to ``output`` (which must not exist); return the row counts."""
    check_windows(win)
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"extract already exists (frozen; build a new version): {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".roll2-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        out.mkdir()
        counts, sched, missing = write_tables(src, out)
        counts |= write_prices(src, out, sched)
        desk_roots: list[str] = []
        if src.desk.is_file():
            text, desk_roots = desk_at_decision_size(src.desk.read_text())
            (out / DESK_TABLE).write_text(text)
        else:
            print(f"warning: desk table missing ({src.desk.name}); no desk view", file=sys.stderr)
        manifest = {
            "study": "ROLL-2",
            "hypotheses": {"H1": "ROLL-2", "H2": "RREV-1"},
            "windows": win,
            "span": [START, CUT],
            "roots": list(ROOTS),
            "hours_ny": f"bars starting {CLOCK[0]}-{CLOCK[1]}",
            "sources": {
                "futures": "Databento GLBX.MDP3 ohlcv-1m and statistics (daily_stats); definitions",
                "calendar": "CBOT rules: FND = last business day before the delivery month",
                "desk_cost": f"desk-v1 cost per order at USD {desk_cost.DECISION_K:g}k DV01 only",
            },
            "rolls_without_definitions": missing,
            "desk_cost_roots": desk_roots,
            "counts": counts,
        }
        (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1, default=str) + "\n")
        out.rename(output)
    return counts


def main(argv: list[str] | None = None) -> int:
    """Parse the paths and write the extract."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--norm", type=Path, default=DATA_DIR / "norm" / "v1")
    parser.add_argument("--ref", type=Path, default=DATA_DIR / "ref" / "v1")
    parser.add_argument("--quality", type=Path, default=CONFIG_DIR / "data_quality.csv")
    parser.add_argument("--desk", type=Path, default=DATA_DIR / "studies" / "carry1" / DESK_TABLE)
    parser.add_argument("--output", type=Path, default=DATA_DIR / "studies" / "roll2")
    args = parser.parse_args(argv)
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["roll2"]
    src = Sources(norm=args.norm, ref=args.ref, quality=args.quality, desk=args.desk)
    counts = build(src, args.output, win=win)
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
