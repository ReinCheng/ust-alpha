#!/usr/bin/env python3
"""Build the INTRA-2 holdout A extract: the ``intra1`` layout for sessions 2010-06-07..2022-12-31.

Usage: uv run --locked python scripts/study_extract_intra2_holdout.py

INTRA-2's holdout A (``research/signals/INTRA-2/HOLDOUT.md``, ``configs/holdouts.toml`` ``[intra2]``
holdout 2019-01-01..2022-12-31) forecasts 2019-2022 with ridges fitted on every event from
2010-06-07, so the extract holds the whole span. This script only copies data: it computes no
price statistic and prints row counts only (never the cost). Writes ``data/studies/intra2_ha/``
(local, never committed) with the layout of the development extract ``data/studies/intra1/``
(``scripts/l0_extract.py intra1`` plus its calendars), built the same way from the same sources:

- ``bars_1m/root=<R>/part.parquet`` for ZT, ZF, ZN, ZB, ES, NQ, CL, GC, 6E, 6J: every 1-minute OHLCV
  bar of each session's front contract by volume (``data/ref/v1/rolls_volume.parquet``), all hours,
  with ``session_date`` and ``symbol``;
- ``rolls.parquet``: the front and second contract of each root and session (weekend rows are kept
  as the source has them; the holdout code removes them, HOLDOUT.md hygiene 1);
- ``calendars/``: ``us_bls_0830.csv`` (``configs/events/us_bls_0830_2009_2026.csv``),
  ``fomc_events.csv`` and ``fomc_dates.csv`` (``configs/calendars``) and
  ``coupon_auctions_to_2022.csv`` (the seven columns of ``intra1``'s ``coupon_auctions_to_2018.csv``
  from ``configs/calendars/treasury_auctions_notes_bonds.csv``), every row dated before 2023-01-01;
- ``desk_cost.toml``: the desk-v1 cost per order at USD 3k DV01 for ZT, ZF, ZN and ZB only, written
  by ``l0_extract.desk_toml`` from the private desk table;
- ``MANIFEST.json``.

``intra1``'s ``calendars/fed_tsy_ops.csv`` and ``options/`` are not copied: neither INTRA-2 build
reads them.

Sessions 2010-06-07 up to, not including, 2023-01-01: holdout B (2023-01-01..2026-11-20) is not
extracted. Before the extract is moved into place the build refuses if: a session on or after
2023-01-01 or before 2010-06-07 is in any table; a calendar row is dated on or after 2023-01-01;
a calendar lacks rows in one of 2019-2022; the rows of sessions before 2019-01-01 (bars and rolls,
every column) or the calendar rows before 2019-01-01 differ from ``intra1``'s; or the desk cost
differs from ``intra1``'s (compared, never printed). Refuses to overwrite an existing extract, and
refuses once ``research/signals/INTRA-2/holdout_a/results.json`` exists.
"""

import argparse
import json
import sys
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Final

import duckdb
import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from l0_extract import desk_toml

START: Final = "2010-06-07"
END: Final = "2023-01-01"  # exclusive: holdout A ends 2022-12-31; holdout B is never extracted
DEV_END: Final = "2019-01-01"  # exclusive end of the development extract intra1
HOLDOUT: Final = ["2019-01-01", "2022-12-31"]  # configs/holdouts.toml [intra2] holdout
HOLDOUT_YEARS: Final = (2019, 2020, 2021, 2022)
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB", "ES", "NQ", "CL", "GC", "6E", "6J")  # intra1's order
DESK_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
REF: Final = DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
NORM: Final = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
DESK: Final = DATA_DIR / "private" / "execution_cost_desk.toml"
DEV: Final = DATA_DIR / "studies" / "intra1"
OUTPUT: Final = DATA_DIR / "studies" / "intra2_ha"
RESULTS: Final = REPO_ROOT / "research" / "signals" / "INTRA-2" / "holdout_a" / "results.json"
AUCTION_COLS: Final = [
    "auction_date",
    "security_type",
    "security_term",
    "closing_time_comp",
    "reopening",
    "inflation_index_security",
    "floating_rate",
]
# extract file -> (source, date column, columns kept (None = all), intra1 file it must extend)
CALENDARS: Final[dict[str, tuple[Path, str, list[str] | None, str]]] = {
    "us_bls_0830.csv": (
        CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv",
        "date",
        None,
        "us_bls_0830.csv",
    ),
    "fomc_events.csv": (
        CONFIG_DIR / "calendars" / "fomc_events.csv",
        "date",
        None,
        "fomc_events.csv",
    ),
    "fomc_dates.csv": (CONFIG_DIR / "calendars" / "fomc_dates.csv", "date", None, "fomc_dates.csv"),
    "coupon_auctions_to_2022.csv": (
        CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv",
        "auction_date",
        AUCTION_COLS,
        "coupon_auctions_to_2018.csv",
    ),
}
COVERAGE: Final = ("us_bls_0830.csv", "fomc_events.csv", "coupon_auctions_to_2022.csv")


def _one(con: duckdb.DuckDBPyConnection, sql: str) -> tuple[Any, ...]:
    row = con.execute(sql).fetchone()
    if row is None:
        raise ValueError(f"no row from {sql}")
    return tuple(row)


def bars_query(root: str) -> str:
    """SQL of ``root``'s front-contract 1-minute bars in the span (``l0_extract``'s query)."""
    src = NORM / f"root={root}" / "**" / "*.parquet"
    return f"""
        SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol,
               b.open, b.high, b.low, b.close, b.volume
        FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
        JOIN (SELECT session_date::DATE AS sd, front_id FROM read_parquet({lit(REF)})
              WHERE root = {lit(root)}) f
          ON f.sd = b.session_date AND b.instrument_id = f.front_id
        WHERE b.session_date >= DATE '{START}' AND b.session_date < DATE '{END}'
        ORDER BY b.ts_event
    """


def check_span(con: duckdb.DuckDBPyConnection, path: Path, label: str) -> tuple[str, str]:
    """Refuse a table holding a session outside [START, END); return its first and last session."""
    lo, hi = _one(
        con, f"SELECT min(session_date), max(session_date) FROM read_parquet({lit(path)})"
    )
    if lo is None or hi is None:
        raise ValueError(f"{label}: empty")
    lo_s, hi_s = str(lo)[:10], str(hi)[:10]
    if hi_s >= END:
        raise ValueError(f"{label}: a session on or after {END} leaked into the extract")
    if lo_s < START:
        raise ValueError(f"{label}: a session before {START} is in the extract")
    return lo_s, hi_s


def dev_differences(con: duckdb.DuckDBPyConnection, new: Path, old: Path) -> tuple[int, int]:
    """Rows of sessions before 2019-01-01 only in the new table, and only in intra1's."""
    span = f"session_date < DATE '{DEV_END}'"
    a = f"(SELECT * FROM read_parquet({lit(new)}) WHERE {span})"
    b = f"(SELECT * FROM read_parquet({lit(old)}) WHERE {span})"
    out = [
        int(_one(con, f"SELECT count(*) FROM (SELECT * FROM {x} EXCEPT ALL SELECT * FROM {y})")[0])
        for x, y in ((a, b), (b, a))
    ]
    return out[0], out[1]


def cut_calendar(src: Path, date_col: str, cols: list[str] | None) -> pd.DataFrame:
    """Rows of a calendar dated before END (text kept as published)."""
    table = pd.read_csv(src, comment="#", dtype=str, keep_default_na=False)
    table = table.loc[table[date_col] < END]
    return table.loc[:, cols] if cols is not None else table


def check_calendar(table: pd.DataFrame, date_col: str, dev: pd.DataFrame, name: str) -> int:
    """Refuse a leak, a gap in 2019-2022 or rows before 2019 that differ from intra1's."""
    days = table[date_col]
    if (days >= END).any():
        raise ValueError(f"calendars/{name}: a row on or after {END}")
    if name in COVERAGE:
        years = {int(d[:4]) for d in days}
        if missing := [y for y in HOLDOUT_YEARS if y not in years]:
            raise ValueError(f"calendars/{name}: no rows in {missing}")
    old = table.loc[days < DEV_END].reset_index(drop=True)
    if list(old.columns) != list(dev.columns) or not old.equals(dev.reset_index(drop=True)):
        raise ValueError(f"calendars/{name}: rows before {DEV_END} differ from intra1's")
    return len(table)


def build(output: Path, *, win: dict[str, Any], dev: Path = DEV) -> dict[str, Any]:
    """Write the extract to ``output`` (which must not exist); return the row counts and spans."""
    if list(win["holdout"]) != HOLDOUT:
        raise ValueError(f"[intra2] holdout {win['holdout']} differs from HOLDOUT.md {HOLDOUT}")
    if RESULTS.exists():
        raise FileExistsError("the INTRA-2 holdout A has run (holdout_a/results.json exists)")
    output = output.resolve()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"extract already exists (frozen; never overwritten): {output}")
    if not (dev / "MANIFEST.json").is_file():
        raise FileNotFoundError(f"development extract {dev} is needed for the overlap checks")
    if not DESK.is_file():
        raise FileNotFoundError("the desk cost table is missing")
    output.parent.mkdir(parents=True, exist_ok=True)
    con = connect_utc()
    counts: dict[str, int] = {}
    spans: dict[str, list[str]] = {}
    with TemporaryDirectory(prefix=".intra2_ha-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        out.mkdir()
        roots = ",".join(lit(r) for r in ROOTS)
        con.execute(f"COPY (SELECT * FROM read_parquet({lit(REF)}) WHERE root IN ({roots}) "
                    f"AND session_date >= DATE '{START}' AND session_date < DATE '{END}' "
                    f"ORDER BY root, session_date) TO {lit(out / 'rolls.parquet')} (FORMAT parquet)")  # fmt: skip
        counts["rolls"] = int(
            _one(con, f"SELECT count(*) FROM read_parquet({lit(out / 'rolls.parquet')})")[0]
        )
        spans["rolls"] = list(check_span(con, out / "rolls.parquet", "rolls"))
        tables = {"rolls": (out / "rolls.parquet", dev / "rolls.parquet")}
        for root in ROOTS:
            dst = out / "bars_1m" / f"root={root}"
            dst.mkdir(parents=True)
            part = dst / "part.parquet"
            con.execute(
                f"COPY ({bars_query(root)}) TO {lit(part)} (FORMAT parquet, COMPRESSION zstd)"
            )
            counts[root] = int(_one(con, f"SELECT count(*) FROM read_parquet({lit(part)})")[0])
            spans[root] = list(check_span(con, part, f"bars_1m/{root}"))
            tables[f"bars_1m/{root}"] = (part, dev / "bars_1m" / f"root={root}" / "part.parquet")
        overlap = {name: dev_differences(con, new, old) for name, (new, old) in tables.items()}
        if bad := {k: v for k, v in overlap.items() if any(v)}:
            raise ValueError(
                f"rows of sessions before {DEV_END} differ from the intra1 extract "
                f"(only new, only intra1): {bad}"
            )
        (out / "calendars").mkdir()
        for name, (src, col, cols, dev_name) in CALENDARS.items():
            table = cut_calendar(src, col, cols)
            dev_table = pd.read_csv(dev / "calendars" / dev_name, dtype=str, keep_default_na=False)
            counts[f"calendars/{name}"] = check_calendar(table, col, dev_table, name)
            table.to_csv(out / "calendars" / name, index=False)
        text, desk_roots = desk_toml(DESK.read_text(), list(DESK_ROOTS))
        if tuple(desk_roots) != DESK_ROOTS:
            raise ValueError(f"desk table lacks a root: found {desk_roots}")
        if text != (dev / "desk_cost.toml").read_text():
            raise ValueError("the desk cost at USD 3k DV01 differs from the intra1 extract's")
        (out / "desk_cost.toml").write_text(text)
        manifest = {
            "study": "INTRA-2 holdout A",
            "windows": win,
            "span": [START, END],
            "excluded": f"every session on or after {END} (holdout B and later)",
            "roots": list(ROOTS),
            "all_contracts": [],
            "source": "Databento GLBX.MDP3 ohlcv-1m (norm v1), front contract by volume "
            "(the intra1 / l0_extract construction)",
            "calendars": {
                name: f"{src.relative_to(REPO_ROOT)} rows dated before {END}"
                + (f" (columns {', '.join(cols)})" if cols else "")
                for name, (src, _, cols, _) in CALENDARS.items()
            },
            "overlap_check": f"bars, rolls and calendar rows before {DEV_END} equal to the "
            "intra1 extract (every column); desk cost equal to intra1's",
            "desk_cost_roots": desk_roots,
            "counts": counts,
            "session_spans": spans,
        }
        (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
        out.rename(output)
    return {"counts": counts, "session_spans": spans}


def main(argv: list[str] | None = None) -> int:
    """Write the extract and print its row counts and session spans (never the cost)."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--output", type=Path, default=OUTPUT)
    args = parser.parse_args(argv)
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["intra2"]
    print(json.dumps(build(args.output, win=win), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
