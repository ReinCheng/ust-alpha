#!/usr/bin/env python3
"""Build the INTRA-1 holdout A extract: the ``intra1`` layout for sessions 2010-06-07..2022-12-31.

Usage: uv run --locked python scripts/study_extract_intra1_holdout.py

INTRA-1's holdout A (``research/signals/INTRA-1/HOLDOUT.md``, ``configs/holdouts.toml`` ``[intra1]``
holdout 2019-01-01..2022-12-31) forecasts 2019-2022 with models fitted on every session from
2010-06-07, so the extract holds the whole span. This script only copies data: it computes no
price statistic and prints row counts only (never the cost). Writes ``data/studies/intra1_ha/``
(local, never committed) with the layout of the development extract ``data/studies/intra1/``,
built the same way from the same sources:

- ``bars_1m/root=<R>/part.parquet`` for ZT, ZF, ZN, ZB, ES, NQ, CL, GC, 6E, 6J: every 1-minute OHLCV
  bar of each session's front contract by volume (``data/ref/v1/rolls_volume.parquet``), all hours,
  with ``session_date`` and ``symbol`` (the ``l0_extract`` query, as the INTRA-2 holdout extract);
- ``rolls.parquet``: the front and second contract of each root and session (weekend rows are kept
  as the source has them; the holdout code removes them, HOLDOUT.md hygiene 1);
- ``calendars/``: ``us_bls_0830.csv`` (``configs/events/us_bls_0830_2009_2026.csv``),
  ``fomc_events.csv`` and ``fomc_dates.csv`` (``configs/calendars``),
  ``coupon_auctions_to_2022.csv`` (the seven columns of ``intra1``'s ``coupon_auctions_to_2018.csv``
  from ``configs/calendars/treasury_auctions_notes_bonds.csv``) and ``fed_tsy_ops.csv``
  (``data/ops/fed_tsy_ops.csv``, its leading ``#`` source line kept), every row dated before
  2023-01-01;
- ``options/{oi,iv_expiries,iv_constant_maturity}/year=<Y>/part.parquet`` for Y in 2010..2022:
  byte copies of the trade-date-year partitions of ``data/features/v1/zn_option_oi/oi`` and
  ``data/features/v1/zn_option_iv/{expiries,constant_maturity}`` (``intra1`` holds the same
  partitions for 2010..2018, equal frame for frame; its ``oi_expiries`` file was removed, round 1
  review, and is not copied);
- ``desk_cost.toml``: the desk-v1 cost per order at USD 3k DV01 for ZT, ZF, ZN and ZB only, written
  by ``l0_extract.desk_toml`` from the private desk table;
- ``MANIFEST.json``.

Sessions 2010-06-07 up to, not including, 2023-01-01: holdout B (2023-01-01..2026-11-20) is not
extracted. Before the extract is moved into place the build refuses if: a session on or after
2023-01-01 or before 2010-06-07 is in the bars or rolls; a calendar row or an option trade date is
on or after 2023-01-01; a calendar or an option table lacks rows in one of 2019-2022; the rows of
sessions before 2019-01-01 (bars and rolls, every column), the calendar rows before 2019-01-01 or
the option rows with a trade date before 2019-01-01 (every column, including ``available_at``,
which the engine uses to decide what is published by 08:20) differ from ``intra1``'s; or the desk
cost differs from ``intra1``'s (compared, never printed). Refuses to overwrite an existing extract,
and refuses once ``research/signals/INTRA-1/holdout_a/results.json`` exists.
"""

import argparse
import json
import shutil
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
HOLDOUT: Final = ["2019-01-01", "2022-12-31"]  # configs/holdouts.toml [intra1] holdout
HOLDOUT_YEARS: Final = (2019, 2020, 2021, 2022)
OPTION_YEARS: Final = tuple(range(2010, 2023))
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB", "ES", "NQ", "CL", "GC", "6E", "6J")  # intra1's order
DESK_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
REF: Final = DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
NORM: Final = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
DESK: Final = DATA_DIR / "private" / "execution_cost_desk.toml"
DEV: Final = DATA_DIR / "studies" / "intra1"
OUTPUT: Final = DATA_DIR / "studies" / "intra1_ha"
RESULTS: Final = REPO_ROOT / "research" / "signals" / "INTRA-1" / "holdout_a" / "results.json"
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
    "fed_tsy_ops.csv": (
        DATA_DIR / "ops" / "fed_tsy_ops.csv",
        "operationDate",
        None,
        "fed_tsy_ops.csv",
    ),
}
COVERAGE: Final = (
    "us_bls_0830.csv",
    "fomc_events.csv",
    "coupon_auctions_to_2022.csv",
    "fed_tsy_ops.csv",
)
KEEP_COMMENTS: Final = ("fed_tsy_ops.csv",)  # the engine reads this file with comment="#"
# extract folder under options/ -> source folder of trade-date-year partitions
OPTIONS: Final[dict[str, Path]] = {
    "oi": DATA_DIR / "features" / "v1" / "zn_option_oi" / "oi",
    "iv_expiries": DATA_DIR / "features" / "v1" / "zn_option_iv" / "expiries",
    "iv_constant_maturity": DATA_DIR / "features" / "v1" / "zn_option_iv" / "constant_maturity",
}


def _rel(path: Path) -> str:
    """A path relative to the repository when inside it (the data folder may be elsewhere)."""
    return str(path.relative_to(REPO_ROOT)) if path.is_relative_to(REPO_ROOT) else path.name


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


def read_calendar(path: Path) -> pd.DataFrame:
    """A calendar CSV as text (``#`` lines skipped, as the engine reads ``fed_tsy_ops.csv``)."""
    return pd.read_csv(path, comment="#", dtype=str, keep_default_na=False)


def cut_calendar(src: Path, date_col: str, cols: list[str] | None) -> pd.DataFrame:
    """Rows of a calendar dated before END (text kept as published)."""
    table = read_calendar(src)
    table = table.loc[table[date_col] < END]
    return table.loc[:, cols] if cols is not None else table


def leading_comments(path: Path) -> str:
    """The ``#`` lines at the top of a file (the source note), newline-terminated."""
    out: list[str] = []
    for line in path.read_text().splitlines():
        if not line.startswith("#"):
            break
        out.append(line + "\n")
    return "".join(out)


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


def trade_dates(frame: pd.DataFrame) -> pd.Series:
    """The ``trade_date`` column as ISO text."""
    return pd.to_datetime(frame["trade_date"].astype(str)).dt.strftime("%Y-%m-%d")


def copy_options(out: Path, dev: Path) -> dict[str, dict[str, int]]:
    """Copy the option partitions 2010..2022 and check them; return rows per table and year.

    Refuses a partition that is not one ``part.parquet``, a row whose trade date is outside its
    partition year or on or after END, a holdout year without rows, and any difference from
    ``intra1``'s partition (every column) for the years before 2019.
    """
    counts: dict[str, dict[str, int]] = {}
    for sub, src in OPTIONS.items():
        counts[sub] = {}
        for year in OPTION_YEARS:
            part = src / f"year={year}"
            files = sorted(p.name for p in part.iterdir()) if part.is_dir() else []
            if files != ["part.parquet"]:
                raise ValueError(f"options/{sub}/year={year}: expected one part.parquet, {files}")
            dst = out / "options" / sub / f"year={year}"
            dst.mkdir(parents=True)
            shutil.copyfile(part / "part.parquet", dst / "part.parquet")
            frame = pd.read_parquet(dst / "part.parquet")
            td = trade_dates(frame)
            if (td >= END).any():
                raise ValueError(f"options/{sub}/year={year}: a trade date on or after {END}")
            if not td.str.startswith(str(year)).all():
                raise ValueError(f"options/{sub}/year={year}: a trade date outside {year}")
            if year in HOLDOUT_YEARS and frame.empty:
                raise ValueError(f"options/{sub}/year={year}: no rows")
            if f"{year}-01-01" < DEV_END:
                old = pd.read_parquet(dev / "options" / sub / f"year={year}" / "part.parquet")
                if not frame.equals(old):
                    raise ValueError(
                        f"options/{sub}/year={year}: rows before {DEV_END} differ from intra1's"
                    )
            counts[sub][str(year)] = len(frame)
        extra = sorted(
            p.name
            for p in (dev / "options" / sub).iterdir()
            if p.name not in {f"year={y}" for y in OPTION_YEARS}
        )
        if extra:
            raise ValueError(f"intra1 options/{sub} holds partitions not rebuilt here: {extra}")
    return counts


def build(output: Path, *, win: dict[str, Any], dev: Path = DEV) -> dict[str, Any]:
    """Write the extract to ``output`` (which must not exist); return the row counts and spans."""
    if list(win["holdout"]) != HOLDOUT:
        raise ValueError(f"[intra1] holdout {win['holdout']} differs from HOLDOUT.md {HOLDOUT}")
    if RESULTS.exists():
        raise FileExistsError("the INTRA-1 holdout A has run (holdout_a/results.json exists)")
    output = output.resolve()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"extract already exists (frozen; never overwritten): {output}")
    if not (dev / "MANIFEST.json").is_file():
        raise FileNotFoundError(f"development extract {dev} is needed for the overlap checks")
    if not DESK.is_file():
        raise FileNotFoundError("the desk cost table is missing")
    output.parent.mkdir(parents=True, exist_ok=True)
    con = connect_utc()
    counts: dict[str, Any] = {}
    spans: dict[str, list[str]] = {}
    with TemporaryDirectory(prefix=".intra1_ha-", dir=output.parent) as staging:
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
            dev_table = read_calendar(dev / "calendars" / dev_name)
            counts[f"calendars/{name}"] = check_calendar(table, col, dev_table, name)
            head = leading_comments(src) if name in KEEP_COMMENTS else ""
            (out / "calendars" / name).write_text(head + table.to_csv(index=False))
        counts["options"] = copy_options(out, dev)
        text, desk_roots = desk_toml(DESK.read_text(), list(DESK_ROOTS))
        if tuple(desk_roots) != DESK_ROOTS:
            raise ValueError(f"desk table lacks a root: found {desk_roots}")
        if text != (dev / "desk_cost.toml").read_text():
            raise ValueError("the desk cost at USD 3k DV01 differs from the intra1 extract's")
        (out / "desk_cost.toml").write_text(text)
        manifest = {
            "study": "INTRA-1 holdout A",
            "windows": win,
            "span": [START, END],
            "excluded": f"every session and option trade date on or after {END} "
            "(holdout B and later)",
            "roots": list(ROOTS),
            "all_contracts": [],
            "source": "Databento GLBX.MDP3 ohlcv-1m (norm v1), front contract by volume "
            "(the intra1 / l0_extract construction)",
            "calendars": {
                name: f"{_rel(src)} rows dated before {END}"
                + (f" (columns {', '.join(cols)})" if cols else "")
                for name, (src, _, cols, _) in CALENDARS.items()
            },
            "options": {
                sub: f"{_rel(src)} year partitions {OPTION_YEARS[0]}.."
                f"{OPTION_YEARS[-1]} (byte copies)"
                for sub, src in OPTIONS.items()
            },
            "overlap_check": f"bars, rolls, calendar rows and option rows before {DEV_END} equal "
            "to the intra1 extract (every column); desk cost equal to intra1's",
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
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["intra1"]
    print(json.dumps(build(args.output, win=win), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
