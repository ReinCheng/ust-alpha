#!/usr/bin/env python3
"""Build the OFI-1 study extract: the only data the independent studies may read.

Usage: uv run --locked python scripts/study_extract_ofi1.py
       uv run --locked python scripts/study_extract_ofi1.py --holdout-run   # Claude only, once

Two spans from ``configs/holdouts.toml`` ``[ofi1]``: development + validation (2010-06-07 ..
2022-12-31; OFI-1L, tick-rule flow) and the calibration year (2025-12-01 .. 2026-11-27; OFI-1F,
true aggressor flow). Everything from 2023-01-01 to 2025-11-30 is physically removed (the OFI-1L
holdout and a buffer), and nothing after the calibration year exists yet. Writes
``data/studies/ofi1/`` (local, never committed):
- ``bars_1m/root=<R>/part.parquet``: 1-minute OHLCV of the session's front and second contract
  (``rolls_volume``), 07:00-16:00 New York on weekdays, with ``is_front``;
- ``tickflow_1m/root=<R>/part.parquet``: tick-rule buy, sell and unsigned volume per minute and
  contract (``scripts/build_tickflow.py``), same contracts and hours;
- ``flow_1m/root=<R>/part.parquet``: true aggressor buy and sell volume per minute (calibration
  year only), same contracts and hours;
- ``sessions.parquet``, ``rolls.parquet``, ``instruments.parquet``, ``dataset_condition.parquet``,
  ``quality.csv``, ``desk_cost.toml`` (the desk's execution cost; owner-approved, never committed),
  ``MANIFEST.json``.
``--holdout-run`` writes ``data/studies/ofi1_full/`` with the OFI-1L holdout added (Claude only).
"""

from __future__ import annotations

import datetime as dt
import json
import shutil
import sys
import tomllib
from pathlib import Path

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

DATA = REPO_ROOT / "data"
NORM, REF, FEAT, PANELS = (
    DATA / "norm" / "v1",
    DATA / "ref" / "v1",
    DATA / "features" / "v1",
    DATA / "panels",
)
OUT = DATA / "studies" / "ofi1"
ROOTS = ["ZT", "ZF", "ZN", "TN", "ZB", "UB"]
NY = "America/New_York"


def day_after(d: str) -> str:
    """The ISO date after ``d``."""
    return (dt.date.fromisoformat(d) + dt.timedelta(days=1)).isoformat()


def main() -> int:
    """Write the extract (or the holdout-run extract)."""
    win = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["ofi1"]
    spans = [(win["development"][0], win["holdout"][0]),
             (win["calibration"][0], day_after(win["calibration"][1]))]  # fmt: skip
    out = OUT
    if "--holdout-run" in sys.argv:
        out = OUT.with_name("ofi1_full")
        spans[0] = (win["development"][0], day_after(win["holdout"][1]))
    return build(win, spans, out)


def build(win: dict[str, object], spans: list[tuple[str, str]], out: Path) -> int:
    """Write every table for sessions inside ``spans`` ([start, end) date pairs) to ``out``."""
    if out.exists():
        shutil.rmtree(out)
    out.mkdir(parents=True)
    con = connect_utc()

    def span(col: str) -> str:
        return "(" + " OR ".join(f"({col} >= DATE '{a}' AND {col} < DATE '{b}')"
                                 for a, b in spans) + ")"  # fmt: skip

    hours = (
        "dayofweek(timezone('{NY}', {ts})) BETWEEN 1 AND 5 "
        "AND strftime(timezone('{NY}', {ts}), '%H:%M') >= '07:00' "
        "AND strftime(timezone('{NY}', {ts}), '%H:%M') < '16:00'"
    )
    rolls = f"read_parquet({lit(REF / 'rolls_volume.parquet')})"
    roots = ",".join(lit(r) for r in ROOTS)
    con.execute(
        f"COPY (SELECT * FROM {rolls} WHERE root IN ({roots}) AND {span('session_date')}) "
        f"TO {lit(out / 'rolls.parquet')} (FORMAT parquet)"
    )
    shutil.copy2(REF / "instruments.parquet", out / "instruments.parquet")
    shutil.copy2(DATA / "meta" / "dataset_condition.parquet", out / "dataset_condition.parquet")
    shutil.copy2(CONFIG_DIR / "data_quality.csv", out / "quality.csv")
    zn = PANELS / "rates_1m" / "v1" / "root=ZN" / "**" / "*.parquet"
    con.execute(
        f"""COPY (
            SELECT session_date, count(*) AS n_bars,
                   min(strftime(timezone('{NY}', ts), '%H:%M')) AS first_hm_own_date,
                   max(strftime(timezone('{NY}', ts), '%H:%M')) AS last_hm_own_date,
                   count(*) > 300 AS regular
            FROM read_parquet({lit(zn)}, hive_partitioning = true)
            WHERE {span("session_date")} AND CAST(timezone('{NY}', ts) AS DATE) = session_date
            GROUP BY 1 ORDER BY 1
        ) TO {lit(out / "sessions.parquet")} (FORMAT parquet)"""
    )
    counts: dict[str, int] = {}
    for root in ROOTS:
        front = f"(SELECT * FROM {rolls} WHERE root = {lit(root)})"
        tables = {
            "bars_1m": (
                NORM / "ohlcv-1m",
                "b.ts_event AS ts, b.session_date, b.instrument_id, b.symbol, b.open, b.high, "
                "b.low, b.close, b.volume",
                "b.ts_event",
            ),
            "tickflow_1m": (
                FEAT / "tickflow_1m",
                "b.minute AS ts, b.session_date, b.instrument_id, b.symbol, b.buy_volume, "
                "b.sell_volume, b.unsigned_volume, b.n_seconds",
                "b.minute",
            ),
            "flow_1m": (
                FEAT / "flow_1m",
                f"b.minute AS ts, CAST(timezone('{NY}', b.minute) AS DATE) AS session_date, "
                "b.instrument_id, b.symbol, b.buy_volume, b.sell_volume, b.unsigned_volume, "
                "b.n_trades",
                "b.minute",
            ),
        }
        for name, (base, cols, ts) in tables.items():
            src = base / f"root={root}" / "**" / "*.parquet"
            # Within 07:00-16:00 New York the CME session date is the New York date.
            date = (
                "b.session_date"
                if name != "flow_1m"
                else f"CAST(timezone('{NY}', b.minute) AS DATE)"
            )
            where = (
                span(date)
                if name != "flow_1m"
                else (f"{date} >= DATE '{spans[1][0]}' AND {date} < DATE '{spans[1][1]}'")
            )  # true flow exists only for the calibration year
            join = f"JOIN {front} f ON f.session_date = {date}"
            q = f"""
                SELECT {cols}, b.instrument_id = f.front_id AS is_front
                FROM read_parquet({lit(src)}, hive_partitioning = true, union_by_name = true) b
                {join}
                 AND (b.instrument_id = f.front_id OR b.instrument_id = f.second_id)
                WHERE {where} AND {hours.format(NY=NY, ts=ts)}
                ORDER BY {ts}
            """
            dst = out / name / f"root={root}"
            dst.mkdir(parents=True, exist_ok=True)
            con.execute(
                f"COPY ({q}) TO {lit(dst / 'part.parquet')} (FORMAT parquet, COMPRESSION zstd)"
            )
            n = con.execute(
                f"SELECT count(*) FROM read_parquet({lit(dst / 'part.parquet')})"
            ).fetchone()
            counts[f"{name}/{root}"] = int(n[0]) if n else 0
    n = con.execute(
        f"SELECT count(*) FROM read_parquet({lit(out / 'sessions.parquet')})"
    ).fetchone()
    counts["sessions"] = int(n[0]) if n else 0
    manifest = {
        "study": "OFI-1",
        "windows": win,
        "spans": spans,
        "excluded": "every session outside the spans (holdout, buffer and later)",
        "roots": ROOTS,
        "hours_ny": ["07:00", "16:00"],
        "counts": counts,
    }
    (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
    desk = DATA / "private" / "execution_cost_desk.toml"
    if (
        desk.is_file()
    ):  # the desk's cost model (owner-approved for the researchers; never committed)
        shutil.copy2(desk, out / "desk_cost.toml")
    print(json.dumps(counts, indent=1))
    return 0


if __name__ == "__main__":
    if {"-h", "--help"}.intersection(sys.argv[1:]):
        print(__doc__)
        sys.exit(0)
    sys.exit(main())
