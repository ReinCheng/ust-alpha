#!/usr/bin/env python3
"""Build the INTRA-1 holdout extracts: the ``intra1`` layout to 2022 (A) or to 2026-11-20 (B).

Usage::

    uv run --locked python scripts/study_extract_intra1_holdout.py               # holdout A
    uv run --locked python scripts/study_extract_intra1_holdout.py --holdout-b   # holdout B

INTRA-1's holdout A (``research/signals/INTRA-1/HOLDOUT.md``, ``configs/holdouts.toml`` ``[intra1]``
holdout 2019-01-01..2022-12-31) forecasts 2019-2022 with models fitted on every session from
2010-06-07, so the extract holds the whole span. Holdout B (``HOLDOUT_B.md``, ``holdout_b``
2023-01-01..2026-11-20) forecasts 2023-2026 the same way. This script only copies data: it computes
no price statistic and prints row counts only (never the cost). Writes ``data/studies/intra1_ha/``
(A) or ``data/studies/intra1_hb/`` (B) (local, never committed) with the layout of the development
extract ``data/studies/intra1/``, built the same way from the same sources:

- ``bars_1m/root=<R>/part.parquet`` for ZT, ZF, ZN, ZB, ES, NQ, CL, GC, 6E, 6J: every 1-minute OHLCV
  bar of each session's front contract by volume (``data/ref/v1/rolls_volume.parquet``), all hours,
  with ``session_date`` and ``symbol`` (the ``l0_extract`` query, as the INTRA-2 holdout extract);
- ``rolls.parquet``: the front and second contract of each root and session (weekend rows are kept
  as the source has them; the holdout code removes them, HOLDOUT.md hygiene 1);
- ``calendars/``: ``us_bls_0830.csv`` (``configs/events/us_bls_0830_2009_2026.csv``),
  ``fomc_events.csv`` and ``fomc_dates.csv`` (``configs/calendars``),
  ``coupon_auctions_to_<2022|2026>.csv`` (the seven columns of ``intra1``'s
  ``coupon_auctions_to_2018.csv`` from ``configs/calendars/treasury_auctions_notes_bonds.csv``) and
  ``fed_tsy_ops.csv`` (``data/ops/fed_tsy_ops.csv``, its leading ``#`` source line kept), every
  row dated before the span's end;
- ``options/{oi,iv_expiries,iv_constant_maturity}/year=<Y>/part.parquet`` for every year of the
  span: byte copies of the trade-date-year partitions of ``data/features/v1/zn_option_oi/oi`` and
  ``data/features/v1/zn_option_iv/{expiries,constant_maturity}`` (``intra1`` holds the same
  partitions for 2010..2018, equal frame for frame; its ``oi_expiries`` file was removed, round 1
  review, and is not copied). For B the 2026 partition is the source's rows with a trade date up
  to 2026-11-20 (the source runs past the window end), checked equal to them frame for frame;
- ``desk_cost.toml``: the desk-v1 cost per order at USD 3k DV01 for ZT, ZF, ZN and ZB only, written
  by ``l0_extract.desk_toml`` from the private desk table;
- ``MANIFEST.json``.

Spans: A sessions 2010-06-07 up to, not including, 2023-01-01 (holdout B is not extracted); B
sessions 2010-06-07 to 2026-11-20 (the forward window from 2026-12-08 is not extracted). The
reference extract of the overlap check is ``intra1`` before 2019-01-01 for A and ``intra1_ha``
before 2023-01-01 for B. Before the extract is moved into place the build refuses if: a session
after the span's last session or before 2010-06-07 is in the bars or rolls; a calendar row or an
option trade date is after the last session; a calendar or an option table lacks rows in one of
the predicted years (2019-2022 for A, 2023-2026 for B); the rows of sessions before the overlap
date (bars and rolls, every column), the calendar rows before it or the option rows with a trade
date before it (every column, including ``available_at``, which the engine uses to decide what is
published by 08:20) differ from the reference extract's; or the desk cost differs from the
reference extract's (compared, never printed). Refuses to overwrite an existing extract, and
refuses once that holdout's ``research/signals/INTRA-1/holdout_<a|b>/results.json`` exists.
"""

import argparse
import datetime as dt
import json
import shutil
import sys
import tomllib
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import Any, Final

import duckdb
import pandas as pd
import pyarrow as pa  # type: ignore[import-untyped]
import pyarrow.compute as pc  # type: ignore[import-untyped]
import pyarrow.parquet as pq  # type: ignore[import-untyped]

from ustalpha.config import CONFIG_DIR, DATA_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

sys.path.insert(0, str(Path(__file__).resolve().parent))
from l0_extract import desk_toml

START: Final = "2010-06-07"
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB", "ES", "NQ", "CL", "GC", "6E", "6J")  # intra1's order
DESK_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
REF: Final = DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
NORM: Final = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
DESK: Final = DATA_DIR / "private" / "execution_cost_desk.toml"
STUDY_DIR: Final = REPO_ROOT / "research" / "signals" / "INTRA-1"


@dataclass(frozen=True, slots=True, kw_only=True)
class Holdout:
    """One holdout extract: its span, the reference extract of the overlap check and its guard."""

    name: str  # "A" or "B"
    end: str  # exclusive end of the sessions, calendar rows and option trade dates
    dev_end: str  # exclusive end of the rows that must equal the reference extract's
    window_key: str  # the key of configs/holdouts.toml [intra1]
    window: tuple[str, str]  # the holdout window of the plan
    years: tuple[int, ...]  # predicted years: every calendar and option table needs rows in each
    option_years: tuple[int, ...]  # option partitions copied
    trim_last_option_year: bool  # the last partition may run past the window end: keep rows < end
    auction_name: str  # this extract's auction calendar file
    dev_auction_name: str  # the reference extract's auction calendar file
    dev: Path  # the reference extract
    output: Path
    results: Path  # once this exists the extract is never rebuilt

    @property
    def study(self) -> str:
        """The manifest's study name (the holdout code checks it)."""
        return f"INTRA-1 holdout {self.name}"

    @property
    def last(self) -> str:
        """The last session of the span."""
        return (dt.date.fromisoformat(self.end) - dt.timedelta(days=1)).isoformat()


A: Final = Holdout(
    name="A",
    end="2023-01-01",  # holdout A ends 2022-12-31; holdout B is never extracted here
    dev_end="2019-01-01",  # exclusive end of the development extract intra1
    window_key="holdout",
    window=("2019-01-01", "2022-12-31"),  # configs/holdouts.toml [intra1] holdout
    years=(2019, 2020, 2021, 2022),
    option_years=tuple(range(2010, 2023)),
    trim_last_option_year=False,
    auction_name="coupon_auctions_to_2022.csv",
    dev_auction_name="coupon_auctions_to_2018.csv",
    dev=DATA_DIR / "studies" / "intra1",
    output=DATA_DIR / "studies" / "intra1_ha",
    results=STUDY_DIR / "holdout_a" / "results.json",
)
B: Final = Holdout(
    name="B",
    end="2026-11-21",  # holdout B ends 2026-11-20; the forward window is never extracted
    dev_end="2023-01-01",  # exclusive end of the holdout A extract intra1_ha
    window_key="holdout_b",
    window=("2023-01-01", "2026-11-20"),  # configs/holdouts.toml [intra1] holdout_b
    years=(2023, 2024, 2025, 2026),
    option_years=tuple(range(2010, 2027)),
    trim_last_option_year=True,
    auction_name="coupon_auctions_to_2026.csv",
    dev_auction_name="coupon_auctions_to_2022.csv",
    dev=DATA_DIR / "studies" / "intra1_ha",
    output=DATA_DIR / "studies" / "intra1_hb",
    results=STUDY_DIR / "holdout_b" / "results.json",
)
HOLDOUTS: Final = {"A": A, "B": B}
AUCTION_COLS: Final = [
    "auction_date",
    "security_type",
    "security_term",
    "closing_time_comp",
    "reopening",
    "inflation_index_security",
    "floating_rate",
]
AUCTIONS: Final = "coupon_auctions"  # stands for the holdout's own auction file name
# extract file -> (source, date column, columns kept (None = all), reference extract's file)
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
    AUCTIONS: (
        CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv",
        "auction_date",
        AUCTION_COLS,
        AUCTIONS,
    ),
    "fed_tsy_ops.csv": (
        DATA_DIR / "ops" / "fed_tsy_ops.csv",
        "operationDate",
        None,
        "fed_tsy_ops.csv",
    ),
}
COVERAGE: Final = ("us_bls_0830.csv", "fomc_events.csv", AUCTIONS, "fed_tsy_ops.csv")
KEEP_COMMENTS: Final = ("fed_tsy_ops.csv",)  # the engine reads this file with comment="#"
# extract folder under options/ -> source folder of trade-date-year partitions
OPTIONS: Final[dict[str, Path]] = {
    "oi": DATA_DIR / "features" / "v1" / "zn_option_oi" / "oi",
    "iv_expiries": DATA_DIR / "features" / "v1" / "zn_option_iv" / "expiries",
    "iv_constant_maturity": DATA_DIR / "features" / "v1" / "zn_option_iv" / "constant_maturity",
}


def file_names(h: Holdout, name: str) -> tuple[str, str]:
    """A calendar's file name in this extract and in the reference extract."""
    return (h.auction_name, h.dev_auction_name) if name == AUCTIONS else (name, name)


def _rel(path: Path) -> str:
    """A path relative to the repository when inside it (the data folder may be elsewhere)."""
    return str(path.relative_to(REPO_ROOT)) if path.is_relative_to(REPO_ROOT) else path.name


def _one(con: duckdb.DuckDBPyConnection, sql: str) -> tuple[Any, ...]:
    row = con.execute(sql).fetchone()
    if row is None:
        raise ValueError(f"no row from {sql}")
    return tuple(row)


def bars_query(root: str, h: Holdout = A) -> str:
    """SQL of ``root``'s front-contract 1-minute bars in the span (``l0_extract``'s query)."""
    src = NORM / f"root={root}" / "**" / "*.parquet"
    return f"""
        SELECT b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol,
               b.open, b.high, b.low, b.close, b.volume
        FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
        JOIN (SELECT session_date::DATE AS sd, front_id FROM read_parquet({lit(REF)})
              WHERE root = {lit(root)}) f
          ON f.sd = b.session_date AND b.instrument_id = f.front_id
        WHERE b.session_date >= DATE '{START}' AND b.session_date < DATE '{h.end}'
        ORDER BY b.ts_event
    """


def check_span(
    con: duckdb.DuckDBPyConnection, path: Path, label: str, h: Holdout = A
) -> tuple[str, str]:
    """Refuse a table holding a session outside [START, end); return its first and last session."""
    lo, hi = _one(
        con, f"SELECT min(session_date), max(session_date) FROM read_parquet({lit(path)})"
    )
    if lo is None or hi is None:
        raise ValueError(f"{label}: empty")
    lo_s, hi_s = str(lo)[:10], str(hi)[:10]
    if hi_s >= h.end:
        raise ValueError(
            f"{label}: a session on or after {h.end} (after {h.last}) leaked into the extract"
        )
    if lo_s < START:
        raise ValueError(f"{label}: a session before {START} is in the extract")
    return lo_s, hi_s


def dev_differences(
    con: duckdb.DuckDBPyConnection, new: Path, old: Path, h: Holdout = A
) -> tuple[int, int]:
    """Rows of sessions before the overlap date only in the new table, and only in the reference."""
    span = f"session_date < DATE '{h.dev_end}'"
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


def cut_calendar(src: Path, date_col: str, cols: list[str] | None, h: Holdout = A) -> pd.DataFrame:
    """Rows of a calendar dated before the span's end (text kept as published)."""
    table = read_calendar(src)
    table = table.loc[table[date_col] < h.end]
    return table.loc[:, cols] if cols is not None else table


def leading_comments(path: Path) -> str:
    """The ``#`` lines at the top of a file (the source note), newline-terminated."""
    out: list[str] = []
    for line in path.read_text().splitlines():
        if not line.startswith("#"):
            break
        out.append(line + "\n")
    return "".join(out)


def check_calendar(
    table: pd.DataFrame, date_col: str, dev: pd.DataFrame, name: str, h: Holdout = A
) -> int:
    """Refuse a leak, a predicted year without rows or overlap rows that differ from the reference."""
    days = table[date_col]
    if (days >= h.end).any():
        raise ValueError(f"calendars/{name}: a row on or after {h.end} (after {h.last})")
    if name in COVERAGE:
        years = {int(d[:4]) for d in days}
        if missing := [y for y in h.years if y not in years]:
            raise ValueError(f"calendars/{name}: no rows in {missing}")
    old = table.loc[days < h.dev_end].reset_index(drop=True)
    if list(old.columns) != list(dev.columns) or not old.equals(dev.reset_index(drop=True)):
        raise ValueError(f"calendars/{name}: rows before {h.dev_end} differ from {h.dev.name}'s")
    return len(table)


def trade_dates(frame: pd.DataFrame) -> pd.Series:
    """The ``trade_date`` column as ISO text."""
    return pd.to_datetime(frame["trade_date"].astype(str)).dt.strftime("%Y-%m-%d")


def copy_partition(src: Path, dst: Path, year: int, h: Holdout) -> None:
    """Copy one option partition: bytes, or (B's last year) its rows with a trade date < end.

    The trimmed copy keeps the source's schema (pyarrow filter) and is checked equal to the
    source's rows before the end, frame for frame.
    """
    if not (h.trim_last_option_year and year == h.option_years[-1]):
        shutil.copyfile(src, dst)
        return
    table = pq.read_table(src)
    end = dt.date.fromisoformat(h.end)
    pq.write_table(table.filter(pc.less(table["trade_date"], pa.scalar(end))), dst)
    full = pd.read_parquet(src)
    want = full.loc[(trade_dates(full) < h.end).to_numpy()].reset_index(drop=True)
    if not pd.read_parquet(dst).equals(want):
        raise ValueError(f"options year={year}: the trimmed copy differs from the source's rows")


def copy_options(out: Path, dev: Path, h: Holdout = A) -> dict[str, dict[str, int]]:
    """Copy the option partitions of the span and check them; return rows per table and year.

    Refuses a partition that is not one ``part.parquet``, a row whose trade date is outside its
    partition year or on or after the end, a predicted year without rows, and any difference
    from the reference extract's partition (every column) for the years before the overlap date.
    """
    counts: dict[str, dict[str, int]] = {}
    for sub, src in OPTIONS.items():
        counts[sub] = {}
        for year in h.option_years:
            part = src / f"year={year}"
            files = sorted(p.name for p in part.iterdir()) if part.is_dir() else []
            if files != ["part.parquet"]:
                raise ValueError(f"options/{sub}/year={year}: expected one part.parquet, {files}")
            dst = out / "options" / sub / f"year={year}"
            dst.mkdir(parents=True)
            copy_partition(part / "part.parquet", dst / "part.parquet", year, h)
            frame = pd.read_parquet(dst / "part.parquet")
            td = trade_dates(frame)
            if (td >= h.end).any():
                raise ValueError(
                    f"options/{sub}/year={year}: a trade date on or after {h.end} (after {h.last})"
                )
            if not td.str.startswith(str(year)).all():
                raise ValueError(f"options/{sub}/year={year}: a trade date outside {year}")
            if year in h.years and frame.empty:
                raise ValueError(f"options/{sub}/year={year}: no rows")
            if f"{year}-01-01" < h.dev_end:
                old = pd.read_parquet(dev / "options" / sub / f"year={year}" / "part.parquet")
                if not frame.equals(old):
                    raise ValueError(
                        f"options/{sub}/year={year}: rows before {h.dev_end} differ from "
                        f"{dev.name}'s"
                    )
            counts[sub][str(year)] = len(frame)
        extra = sorted(
            p.name
            for p in (dev / "options" / sub).iterdir()
            if p.name not in {f"year={y}" for y in h.option_years}
        )
        if extra:
            raise ValueError(f"{dev.name} options/{sub} holds partitions not rebuilt here: {extra}")
    return counts


def preflight(output: Path, *, win: dict[str, Any], h: Holdout) -> Path:
    """Refuse a window that differs from the plan, a holdout that has run, an existing extract or
    a missing input; return the resolved output path."""
    if tuple(win.get(h.window_key, ())) != h.window:
        raise ValueError(
            f"[intra1] {h.window_key} {win.get(h.window_key)} differs from the plan {list(h.window)}"
        )
    if h.results.exists():
        raise FileExistsError(
            f"the INTRA-1 holdout {h.name} has run ({h.results.parent.name}/results.json exists)"
        )
    output = output.resolve()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"extract already exists (frozen; never overwritten): {output}")
    if not (h.dev / "MANIFEST.json").is_file():
        raise FileNotFoundError(f"reference extract {h.dev} is needed for the overlap checks")
    if not DESK.is_file():
        raise FileNotFoundError("the desk cost table is missing")
    return output


def write_calendars(out: Path, h: Holdout, counts: dict[str, Any]) -> dict[str, str]:
    """Cut, check and write the five calendars; return each file's source note."""
    (out / "calendars").mkdir()
    sources: dict[str, str] = {}
    for key, (src, col, cols, _) in CALENDARS.items():
        name, dev_name = file_names(h, key)
        table = cut_calendar(src, col, cols, h)
        dev_table = read_calendar(h.dev / "calendars" / dev_name)
        counts[f"calendars/{name}"] = check_calendar(table, col, dev_table, key, h)
        head = leading_comments(src) if key in KEEP_COMMENTS else ""
        (out / "calendars" / name).write_text(head + table.to_csv(index=False))
        sources[name] = f"{_rel(src)} rows dated before {h.end}" + (
            f" (columns {', '.join(cols)})" if cols else ""
        )
    return sources


def build(output: Path, *, win: dict[str, Any], h: Holdout = A) -> dict[str, Any]:
    """Write the extract to ``output`` (which must not exist); return the row counts and spans."""
    output = preflight(output, win=win, h=h)
    dev = h.dev
    output.parent.mkdir(parents=True, exist_ok=True)
    con = connect_utc()
    counts: dict[str, Any] = {}
    spans: dict[str, list[str]] = {}
    with TemporaryDirectory(prefix=f".{output.name}-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        out.mkdir()
        roots = ",".join(lit(r) for r in ROOTS)
        con.execute(f"COPY (SELECT * FROM read_parquet({lit(REF)}) WHERE root IN ({roots}) "
                    f"AND session_date >= DATE '{START}' AND session_date < DATE '{h.end}' "
                    f"ORDER BY root, session_date) TO {lit(out / 'rolls.parquet')} (FORMAT parquet)")  # fmt: skip
        counts["rolls"] = int(
            _one(con, f"SELECT count(*) FROM read_parquet({lit(out / 'rolls.parquet')})")[0]
        )
        spans["rolls"] = list(check_span(con, out / "rolls.parquet", "rolls", h))
        tables = {"rolls": (out / "rolls.parquet", dev / "rolls.parquet")}
        for root in ROOTS:
            dst = out / "bars_1m" / f"root={root}"
            dst.mkdir(parents=True)
            part = dst / "part.parquet"
            con.execute(
                f"COPY ({bars_query(root, h)}) TO {lit(part)} (FORMAT parquet, COMPRESSION zstd)"
            )
            counts[root] = int(_one(con, f"SELECT count(*) FROM read_parquet({lit(part)})")[0])
            spans[root] = list(check_span(con, part, f"bars_1m/{root}", h))
            tables[f"bars_1m/{root}"] = (part, dev / "bars_1m" / f"root={root}" / "part.parquet")
        overlap = {name: dev_differences(con, new, old, h) for name, (new, old) in tables.items()}
        if bad := {k: v for k, v in overlap.items() if any(v)}:
            raise ValueError(
                f"rows of sessions before {h.dev_end} differ from the {dev.name} extract "
                f"(only new, only {dev.name}): {bad}"
            )
        sources = write_calendars(out, h, counts)
        counts["options"] = copy_options(out, dev, h)
        text, desk_roots = desk_toml(DESK.read_text(), list(DESK_ROOTS))
        if tuple(desk_roots) != DESK_ROOTS:
            raise ValueError(f"desk table lacks a root: found {desk_roots}")
        if text != (dev / "desk_cost.toml").read_text():
            raise ValueError(f"the desk cost at USD 3k DV01 differs from the {dev.name} extract's")
        (out / "desk_cost.toml").write_text(text)
        first, last = h.option_years[0], h.option_years[-1]
        manifest = {
            "study": h.study,
            "windows": win,
            "span": [START, h.end],
            "excluded": f"every session and option trade date on or after {h.end} "
            + ("(holdout B and later)" if h.name == "A" else "(the forward window and later)"),
            "roots": list(ROOTS),
            "all_contracts": [],
            "source": "Databento GLBX.MDP3 ohlcv-1m (norm v1), front contract by volume "
            "(the intra1 / l0_extract construction)",
            "calendars": sources,
            "options": {
                sub: f"{_rel(src)} year partitions {first}..{last} (byte copies"
                + (f"; {last} trade dates before {h.end} only)" if h.trim_last_option_year else ")")
                for sub, src in OPTIONS.items()
            },
            "overlap_check": f"bars, rolls, calendar rows and option rows before {h.dev_end} equal "
            f"to the {dev.name} extract (every column); desk cost equal to {dev.name}'s",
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
    parser.add_argument("--holdout-b", action="store_true", help="build the holdout B extract")
    parser.add_argument("--output", type=Path, default=None)
    args = parser.parse_args(argv)
    h = B if args.holdout_b else A
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["intra1"]
    print(json.dumps(build(args.output or h.output, win=win, h=h), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
