#!/usr/bin/env python3
"""Build the EQS-1 study extract: 14:00-15:00 marks of ES, ZT and the STIR strips, before 2023.

Usage: uv run --locked python scripts/study_extract_eqs1.py [--output DIR]

EQS-1 (``research/signals/EQS-1/README.md``) decides at month-end 15:00 marks 2010-07..2022-09 for
development and validation and holds three months; its holdout (decisions 2023-01..2026-08) is
removed, so no bar, settlement, roll, macro or calendar row dated 2023 or later (or published
then) is kept. Writes ``data/studies/eqs1/`` (local, never committed; refuses to overwrite an
existing extract, which is frozen once built):
- ``bars_1m/root=<R>/part.parquet``: 1-minute bars starting 14:00-14:59 New York, sessions
  2010-06-01..2022-12-30. ES and ZT: front and second contract (``is_front``); GE and SR3: every
  outright quarterly contract; ZQ: every outright monthly contract;
- ``settlements.parquet``: CME daily settlements of those GE, SR3 and ZQ outrights;
- ``rolls.parquet`` (ES, ZT) and ``instruments.parquet`` (outright definitions of the five roots);
- ``macro/effr.csv`` (observations dated before 2022-12-30, all published before 2023) and
  ``macro/core_cpi.csv`` (reference months to 2022-11, published by 2022-12-13);
- ``calendars/fomc_events.csv``, ``calendars/fomc_dates.csv`` (rows dated before 2023) and
  ``calendars/fed_target_range.csv`` (target-range changes effective before 2023, from the
  Federal Reserve's table);
- ``quality.csv`` (rows starting before 2023);
- ``desk_cost.toml``: the desk's cost per order at USD 3k DV01 for ZT only (``PROCESS.md``
  section 3: workers get the decision-size cost, not the table; valid at 3k only);
- ``MANIFEST.json``.
"""

import argparse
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
from ustalpha.studies.eqs1 import FRONT_ROOTS, ROOTS, STIR_ROOTS

START, CUT = "2010-06-01", "2023-01-01"
DEV_START, LAST_VALIDATION_DECISION = "2010-07-01", "2022-09-30"
EFFR_BEFORE = "2022-12-30"  # the 2022-12-30 observation is published on 2023-01-03
CPI_LAST_MONTH = "2022-11-01"  # December 2022 CPI was published in January 2023
DESK_TABLE = "desk_cost.toml"
NY = "America/New_York"
OUTRIGHT = {
    "ES": "^ES[HMUZ][0-9]{1,2}$",
    "ZT": "^ZT[HMUZ][0-9]{1,2}$",
    "GE": "^GE[HMUZ][0-9]{1,2}$",
    "SR3": "^SR3[HMUZ][0-9]{1,2}$",
    "ZQ": "^ZQ[FGHJKMNQUVXZ][0-9]{1,2}$",
}
CALENDARS = {"fomc_dates.csv": "date", "fomc_events.csv": "date"}
TARGET_RANGE_SOURCE = (
    "https://www.federalreserve.gov/monetarypolicy/openmarket.htm (read 2026-12-05)"
)
#: Target-range changes by effective date (the day after the statement), from the source above.
TARGET_RANGE = (
    ("2008-12-16", "decrease", 0.00, 0.25),
    ("2015-12-17", "increase", 0.25, 0.50),
    ("2016-12-15", "increase", 0.50, 0.75),
    ("2017-03-16", "increase", 0.75, 1.00),
    ("2017-06-15", "increase", 1.00, 1.25),
    ("2017-12-14", "increase", 1.25, 1.50),
    ("2018-03-22", "increase", 1.50, 1.75),
    ("2018-06-14", "increase", 1.75, 2.00),
    ("2018-09-27", "increase", 2.00, 2.25),
    ("2018-12-20", "increase", 2.25, 2.50),
    ("2019-08-01", "decrease", 2.00, 2.25),
    ("2019-09-19", "decrease", 1.75, 2.00),
    ("2019-10-31", "decrease", 1.50, 1.75),
    ("2020-03-04", "decrease", 1.00, 1.25),
    ("2020-03-16", "decrease", 0.00, 0.25),
    ("2022-03-17", "increase", 0.25, 0.50),
    ("2022-05-05", "increase", 0.75, 1.00),
    ("2022-06-16", "increase", 1.50, 1.75),
    ("2022-07-28", "increase", 2.25, 2.50),
    ("2022-09-22", "increase", 3.00, 3.25),
    ("2022-11-03", "increase", 3.75, 4.00),
    ("2022-12-15", "increase", 4.25, 4.50),
)


def check_windows(win: dict[str, Any]) -> None:
    """Refuse windows whose decisions or exits would need rows from the holdout period."""
    if win["development"][0] != DEV_START:
        raise ValueError(f"eqs1 development must start on {DEV_START}")
    if win["validation"][1] > LAST_VALIDATION_DECISION or win["holdout"][0] < CUT:
        raise ValueError(
            "eqs1 validation decisions must end by 2022-09-30 (three-month exits before 2023) "
            "and the holdout must start in 2023"
        )


def cut_csv(src: Path, dst: Path, date_col: str) -> int:
    """Copy a calendar keeping rows dated before ``CUT`` exactly as published; return the count."""
    rows = pd.read_csv(src, dtype=str, keep_default_na=False)
    rows = rows[rows[date_col] < CUT]
    dst.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(dst, index=False)
    return len(rows)


def cut_macro(src: Path, dst: Path, column: str, *, before: str | None, last: str | None) -> int:
    """Copy a FRED series (``date,<column>``; ``#`` comments) cut by observation date."""
    x = pd.read_csv(src, comment="#", dtype={"date": str})
    if column not in x.columns:
        raise ValueError(f"{src.name}: column {column!r} missing")
    if before is not None:
        x = x[x["date"] < before]
    if last is not None:
        x = x[x["date"] <= last]
    dst.parent.mkdir(parents=True, exist_ok=True)
    x[["date", column]].to_csv(dst, index=False)
    return len(x)


def desk_at_decision_size(text: str) -> tuple[str, list[str]]:
    """A desk table holding only ZT's cost per order at ``DECISION_K`` (flat, 3k only).

    Returns the TOML text and the roots found. The fitted parameters are not written. GE, SR3,
    ZQ and ES have no desk entry (their decision cost is ``tick-v1``).
    """
    k = desk_cost.DECISION_K
    models = desk_cost.parse(text)
    lines = ["# desk-v1 cost per order at USD 3k DV01 only (EQS-1 extract); valid at 3k only"]
    found: list[str] = []
    for root in ROOTS:
        m = models.get(root)
        if m is None or m.root != root:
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


@dataclass(frozen=True, slots=True, kw_only=True)
class Sources:
    """Where the raw inputs live (the defaults are the repository's ``data/`` and ``configs/``)."""

    norm: Path
    ref: Path
    macro: Path
    calendars: Path
    quality: Path
    desk: Path


def _count(con: Any, path: Path, where: str = "") -> int:
    n = con.execute(f"SELECT count(*) FROM read_parquet({lit(path)}) {where}").fetchone()
    return int(n[0]) if n else 0


def write_bars(src: Sources, out: Path) -> dict[str, int]:
    """Write ES/ZT rolls and the 14:00-14:59 New York bars of every root; return the counts."""
    con = connect_utc()
    span = f"session_date >= DATE '{START}' AND session_date < DATE '{CUT}'"
    clock = f"strftime(timezone('{NY}', b.ts_event), '%H:%M') BETWEEN '14:00' AND '14:59'"
    rolls_src = f"read_parquet({lit(src.ref / 'rolls_volume.parquet')})"
    fronts = ",".join(lit(r) for r in FRONT_ROOTS)
    con.execute(f"COPY (SELECT * FROM {rolls_src} WHERE root IN ({fronts}) AND {span} "
                f"ORDER BY root, session_date) TO {lit(out / 'rolls.parquet')} (FORMAT parquet)")  # fmt: skip
    counts = {"rolls": _count(con, out / "rolls.parquet")}
    cols = "b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol, b.open, b.high, b.low, b.close, b.volume"  # fmt: skip
    for root in ROOTS:
        glob = src.norm / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
        bars = f"read_parquet({lit(glob)}, hive_partitioning = true, union_by_name = true)"
        where = f"{span.replace('session_date', 'b.session_date')} AND {clock}"
        if root in FRONT_ROOTS:
            q = f"""
                SELECT {cols}, b.instrument_id = f.front_id AS is_front
                FROM {bars} b
                JOIN (SELECT * FROM {rolls_src} WHERE root = {lit(root)}) f
                  ON f.session_date = b.session_date
                 AND (b.instrument_id = f.front_id OR b.instrument_id = f.second_id)
                WHERE {where}
                ORDER BY b.ts_event, b.instrument_id
            """
        else:
            q = f"""
                SELECT {cols} FROM {bars} b
                WHERE {where} AND regexp_matches(b.symbol, {lit(OUTRIGHT[root])})
                ORDER BY b.ts_event, b.instrument_id
            """
        dst = out / "bars_1m" / f"root={root}"
        dst.mkdir(parents=True)
        con.execute(f"COPY ({q}) TO {lit(dst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)")  # fmt: skip
        counts[f"bars_1m/{root}"] = _count(con, dst / "part.parquet")
    return counts


def write_settlements(src: Sources, out: Path) -> dict[str, int]:
    """Write the CME daily settlements of the STIR outrights; return the counts per root."""
    con = connect_utc()
    parts = []
    for root in STIR_ROOTS:
        glob = src.ref / "daily_stats" / f"root={root}" / "**" / "*.parquet"
        parts.append(f"""
            SELECT {lit(root)} AS root, instrument_id, symbol, trade_date, settle_px,
                   settle_final, settle_at
            FROM read_parquet({lit(glob)}, hive_partitioning = true, union_by_name = true)
            WHERE regexp_matches(symbol, {lit(OUTRIGHT[root])}) AND settle_px IS NOT NULL
              AND trade_date >= DATE '{START}' AND trade_date < DATE '{CUT}'
        """)  # fmt: skip
    settle = out / "settlements.parquet"
    con.execute(f"COPY ({' UNION ALL '.join(parts)} ORDER BY root, trade_date, symbol) "
                f"TO {lit(settle)} (FORMAT parquet)")  # fmt: skip
    return {
        f"settlements/{root}": _count(con, settle, f"WHERE root = {lit(root)}")
        for root in STIR_ROOTS
    }


def write_tables(src: Sources, out: Path) -> dict[str, int]:
    """Write definitions, macro series, calendars and quality rows; return the counts."""
    inst = pd.read_parquet(src.ref / "instruments.parquet")
    keep = pd.Series(False, index=inst.index)
    for root, pattern in OUTRIGHT.items():
        keep |= (inst["root"] == root) & inst["raw_symbol"].str.match(pattern)
    inst[keep].reset_index(drop=True).to_parquet(out / "instruments.parquet", index=False)
    counts = {
        "instruments": int(keep.sum()),
        "macro/effr": cut_macro(
            src.macro / "effr.csv",
            out / "macro" / "effr.csv",
            "effr",
            before=EFFR_BEFORE,
            last=None,
        ),
        "macro/core_cpi": cut_macro(
            src.macro / "core_cpi.csv",
            out / "macro" / "core_cpi.csv",
            "core_cpi",
            before=None,
            last=CPI_LAST_MONTH,
        ),
    }
    for name, date_col in CALENDARS.items():
        counts[f"calendars/{name.removesuffix('.csv')}"] = cut_csv(
            src.calendars / name, out / "calendars" / name, date_col
        )
    tr = pd.DataFrame(
        TARGET_RANGE, columns=["effective_date", "direction", "lower_pct", "upper_pct"]
    )
    tr = tr[tr["effective_date"] < CUT]
    tr.to_csv(out / "calendars" / "fed_target_range.csv", index=False)
    counts["calendars/fed_target_range"] = len(tr)
    counts["quality"] = cut_csv(src.quality, out / "quality.csv", "date_from")
    return counts


def build(src: Sources, output: Path, *, win: dict[str, Any]) -> dict[str, int]:
    """Write the extract to ``output`` (which must not exist); return the row counts."""
    check_windows(win)
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"extract already exists (frozen; build a new version): {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".eqs1-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        out.mkdir()
        counts = write_bars(src, out) | write_settlements(src, out) | write_tables(src, out)
        desk_roots: list[str] = []
        if src.desk.is_file():
            text, desk_roots = desk_at_decision_size(src.desk.read_text())
            (out / DESK_TABLE).write_text(text)
        else:
            print(f"warning: desk table missing ({src.desk.name}); secondary 5 has no cost", file=sys.stderr)  # fmt: skip
        manifest = {
            "study": "EQS-1",
            "windows": win,
            "span": [START, CUT],
            "roots": list(ROOTS),
            "hours_ny": "bars starting 14:00-14:59",
            "sources": {
                "futures": "Databento GLBX.MDP3 ohlcv-1m; rolls_volume (ES, ZT); daily_stats (GE, SR3, ZQ)",
                "macro": "FRED EFFR (before 2022-12-30) and CPILFESL (to 2022-11), latest vintage",
                "calendars": "configs/calendars (FOMC); " + TARGET_RANGE_SOURCE,
                "desk_cost": f"desk-v1 cost per order at USD {desk_cost.DECISION_K:g}k DV01 only",
            },
            "desk_cost_roots": desk_roots,
            "counts": counts,
        }  # fmt: skip
        (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
        out.rename(output)
    return counts


def main(argv: list[str] | None = None) -> int:
    """Parse the paths and write the extract."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--norm", type=Path, default=DATA_DIR / "norm" / "v1")
    parser.add_argument("--ref", type=Path, default=DATA_DIR / "ref" / "v1")
    parser.add_argument("--macro", type=Path, default=DATA_DIR / "macro")
    parser.add_argument("--calendars", type=Path, default=CONFIG_DIR / "calendars")
    parser.add_argument("--quality", type=Path, default=CONFIG_DIR / "data_quality.csv")
    parser.add_argument("--desk", type=Path, default=DATA_DIR / "studies" / "carry1" / DESK_TABLE)
    parser.add_argument("--output", type=Path, default=DATA_DIR / "studies" / "eqs1")
    args = parser.parse_args(argv)
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["eqs1"]
    src = Sources(
        norm=args.norm,
        ref=args.ref,
        macro=args.macro,
        calendars=args.calendars,
        quality=args.quality,
        desk=args.desk,
    )
    counts = build(src, args.output, win=win)
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
