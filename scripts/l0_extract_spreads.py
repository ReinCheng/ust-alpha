#!/usr/bin/env python3
"""Build the L0 batch 6 extract (Treasury calendar spreads): development sessions only.

Usage: uv run --locked python scripts/l0_extract_spreads.py [--name l0b6]

L0 batch 6 screens three calendar-spread candidates (CSR-1, CSM-1, CSX-1;
``research/lit/gemini_app/calendar_spreads_2026-12-06.md``). Like every L0 screen it reads
development data only (sessions 2010-06-07..2018-12-31; PROCESS.md section 1), so validation and
holdout stay unread. The roll pair of each session is chosen by the exchange calendar as in ROLL-2
(``ustalpha.studies.roll2.roll_schedule``), never by volume: the front is the nearest quarterly
contract up to and including its first notice day (FND); from the next session the pair moves on.

Writes ``data/studies/<NAME>/`` (local, never committed; refuses to overwrite: frozen once built):

- ``bars_1m/root=<R>/part.parquet``: 1-minute bars starting 07:30-16:59 New York of the session's
  front and next outrights and of the listed front-next calendar spread (``leg``, ``fnd``);
- ``settlements.parquet``: CME daily settlement and open interest of the same instruments and
  sessions;
- ``rolls.parquet``: the roll schedule with instrument ids, ticks and the session range kept;
- ``spread_ticks.csv``: the listed spread's tick (points) per root and roll;
- ``instruments.parquet``: the matched definitions rows;
- ``quality.csv``: rows of ``configs/data_quality.csv`` starting before 2019;
- ``desk_cost.toml``: the desk-v1 cost per order at USD 3k DV01 only (the fitted table never leaves
  ``data/private``);
- ``calendars/``: ``fomc_dates.csv`` and ``fomc_events.csv`` (statement times) and the BLS 08:30
  release calendar, rows dated before 2019 only;
- ``MANIFEST.json``.

Nothing is printed except row counts.
"""

import argparse
import datetime as dt
import json
import sys
from dataclasses import dataclass
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit
from ustalpha.eval import desk_cost
from ustalpha.studies.roll2 import add_business_days, roll_schedule

ROOTS = ("ZF", "ZN", "TN", "ZB", "UB")
START, LAST = dt.date(2010, 6, 7), dt.date(2018, 12, 31)
CUT = "2019-01-01"  # nothing dated on or after this
#: First session of a root when later than START (TN: the Ultra 10-year from 2016-01-12; the code
#: was a different contract before, configs/data_quality.csv).
ROOT_START = {"TN": dt.date(2016, 1, 12)}
NY = "America/New_York"
CLOCK = ("07:30", "16:59")  # bar starts kept, New York
DEF_COLS = ["instrument_id", "raw_symbol", "root", "instrument_class", "expiration",
            "min_price_increment", "first_seen", "last_seen"]  # fmt: skip
LEGS = ("front", "next", "spread")


@dataclass(frozen=True, slots=True, kw_only=True)
class Sources:
    """Where the raw inputs live (the defaults are the repository's ``data/`` and ``configs/``)."""

    norm: Path
    ref: Path
    quality: Path
    desk: Path
    fomc_dates: Path
    fomc_events: Path
    bls: Path


def next_quarterly(delivery: dt.date) -> dt.date:
    """First day of the delivery month three months after ``delivery``."""
    y, m0 = divmod(delivery.year * 12 + delivery.month - 1 + 3, 12)
    return dt.date(y, m0 + 1, 1)


def session_range(
    prev_fnd: dt.date, fnd: dt.date, first: dt.date, last: dt.date
) -> tuple[dt.date, dt.date] | None:
    """Sessions in which a pair is front and next: the session after ``prev_fnd`` to ``fnd``.

    Clipped to ``first..last``; ``None`` when nothing is left.
    """
    a = max(add_business_days(prev_fnd, 1), first)
    b = min(fnd, last)
    return (a, b) if a <= b else None


def match_definition(
    defs: pd.DataFrame, symbol: str, cls: str, expiry: dt.date, on: dt.date
) -> pd.DataFrame:
    """Definition rows of ``symbol`` (class ``cls``) expiring in ``expiry``'s month, listed on ``on``."""
    x = defs[(defs["raw_symbol"] == symbol) & (defs["instrument_class"] == cls)]
    exp = pd.to_datetime(x["expiration"])
    x = x[(exp.dt.year == expiry.year) & (exp.dt.month == expiry.month)]
    seen = pd.to_datetime(x["first_seen"]).dt.date
    last = pd.to_datetime(x["last_seen"]).dt.date
    return x[(seen <= on) & (last >= on)]


def schedule(defs: pd.DataFrame) -> pd.DataFrame:
    """Every roll pair active in a development session, with instrument ids and ticks.

    Pairs are matched to definitions on FND-10 as in ROLL-2.

    Raises:
        ValueError: if an instrument of a kept pair has no definition or an ambiguous one.
    """
    rows = []
    for root in ROOTS:
        first = ROOT_START.get(root, START)
        for r in roll_schedule(root, START, dt.date(2019, 3, 31)).itertuples():
            span = session_range(r.prev_fnd, r.fnd, first, LAST)
            if span is None:
                continue
            legs = {
                "front": match_definition(defs, r.front_symbol, "F", r.delivery, r.fnd_m10),
                "next": match_definition(
                    defs, r.next_symbol, "F", next_quarterly(r.delivery), r.fnd_m10
                ),
                "spread": match_definition(defs, r.spread_symbol, "S", r.delivery, r.fnd_m10),
            }
            n = {k: len(v) for k, v in legs.items()}
            if any(v != 1 for v in n.values()):
                raise ValueError(f"{r.spread_symbol} (FND {r.fnd}): definitions {n}")
            row = r._asdict()
            row.pop("Index")
            row["start_session"], row["end_session"] = span
            for leg, x in legs.items():
                row[f"{leg}_id"] = int(x["instrument_id"].iloc[0])
                row[f"{leg}_tick"] = float(x["min_price_increment"].iloc[0])
            rows.append(row)
    return pd.DataFrame(rows)


def keys(sched: pd.DataFrame) -> pd.DataFrame:
    """One row per (root, roll, leg): instrument id, symbol and the session range kept."""
    cols = ["root", "fnd", "start_session", "end_session"]
    return pd.concat(
        [
            sched[[*cols, f"{leg}_id", f"{leg}_symbol"]]
            .rename(columns={f"{leg}_id": "instrument_id", f"{leg}_symbol": "symbol"})
            .assign(leg=leg)
            for leg in LEGS
        ],
        ignore_index=True,
    )


def cut_csv(src: Path, dst: Path, date_col: str) -> int:
    """Copy a CSV keeping rows dated before ``CUT`` exactly as published; return the count."""
    rows = pd.read_csv(src, dtype=str, keep_default_na=False)
    rows = rows[rows[date_col] < CUT]
    dst.parent.mkdir(parents=True, exist_ok=True)
    rows.to_csv(dst, index=False)
    return len(rows)


def desk_at_decision_size(text: str) -> tuple[str, list[str]]:
    """Each root's desk-v1 cost per order at ``DECISION_K`` only; return the TOML and roots found."""
    k = desk_cost.DECISION_K
    models = desk_cost.parse(text)
    lines = ["# desk-v1 cost per order at USD 3k DV01 only (L0 batch 6 extract); valid at 3k only"]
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


def write_tables(src: Sources, out: Path) -> tuple[dict[str, int], pd.DataFrame]:
    """Write the schedule, ticks, definitions, quality rows and calendars; return counts, schedule."""
    defs = pd.read_parquet(src.ref / "instruments.parquet", columns=DEF_COLS)
    defs = defs[defs["root"].isin(ROOTS)]
    sched = schedule(defs)
    sched.to_parquet(out / "rolls.parquet", index=False)
    sched[["root", "fnd", "spread_symbol", "spread_tick", "front_tick", "next_tick"]].to_csv(
        out / "spread_ticks.csv", index=False
    )
    ids = set(sched[[f"{leg}_id" for leg in LEGS]].to_numpy().ravel().tolist())
    keep = defs[defs["instrument_id"].isin(ids)]
    keep = keep[pd.to_datetime(keep["first_seen"]) < pd.Timestamp(CUT)]
    keep.reset_index(drop=True).to_parquet(out / "instruments.parquet", index=False)
    cal = out / "calendars"
    counts = {
        "rolls": len(sched),
        "instruments": len(keep),
        "quality": cut_csv(src.quality, out / "quality.csv", "date_from"),
        "fomc_dates": cut_csv(src.fomc_dates, cal / "fomc_dates.csv", "date"),
        "fomc_events": cut_csv(src.fomc_events, cal / "fomc_events.csv", "date"),
        "bls_0830": cut_csv(src.bls, cal / "us_bls_0830.csv", "date"),
    }
    return counts, sched


def write_prices(src: Sources, out: Path, sched: pd.DataFrame) -> dict[str, int]:
    """Write the roll-pair bars and daily settlements; return the counts."""
    con = connect_utc()
    con.register("k", keys(sched))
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
        part = dst / "part.parquet"
        con.execute(f"COPY ({q}) TO {lit(part)} (FORMAT parquet, COMPRESSION zstd)")
        row = con.execute(
            f"SELECT count(*), max(session_date) FROM read_parquet({lit(part)})"
        ).fetchone()
        if row and row[1] is not None and str(row[1]) >= CUT:
            raise ValueError(f"{root}: a session on or after {CUT} leaked into the extract")
        for leg in LEGS:
            n = con.execute(
                f"SELECT count(*) FROM read_parquet({lit(part)}) WHERE leg = {lit(leg)}"
            ).fetchone()
            counts[f"bars_1m/{root}/{leg}"] = int(n[0]) if n else 0
    parts = [
        f"""
        SELECT k.root, k.leg, k.fnd, s.instrument_id, s.symbol, s.trade_date, s.settle_px,
               s.settle_final, s.settle_at, s.open_interest, s.open_interest_at
        FROM read_parquet({lit(src.ref / "daily_stats" / f"root={root}" / "**" / "*.parquet")},
                          hive_partitioning = true, union_by_name = true) s
        JOIN (SELECT * FROM k WHERE root = {lit(root)}) k
          ON s.instrument_id = k.instrument_id AND s.symbol = k.symbol
         AND CAST(s.trade_date AS DATE) BETWEEN k.start_session AND k.end_session
        WHERE CAST(s.trade_date AS DATE) < DATE '{CUT}'
        """
        for root in ROOTS
    ]
    settle = out / "settlements.parquet"
    con.execute(
        f"COPY ({' UNION ALL '.join(parts)} ORDER BY root, fnd, leg, trade_date) "
        f"TO {lit(settle)} (FORMAT parquet)"
    )
    for root in ROOTS:
        n = con.execute(
            f"SELECT count(*) FROM read_parquet({lit(settle)}) WHERE root = {lit(root)}"
        ).fetchone()
        counts[f"settlements/{root}"] = int(n[0]) if n else 0
    return counts


def build(src: Sources, output: Path) -> dict[str, int]:
    """Write the extract to ``output`` (which must not exist); return the row counts."""
    output = output.resolve()
    if output.exists():
        raise FileExistsError(f"extract already exists (frozen; use a new name): {output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=f".{output.name}-", dir=output.parent) as staging:
        out = Path(staging) / "extract"
        out.mkdir()
        counts, sched = write_tables(src, out)
        counts |= write_prices(src, out, sched)
        desk_roots: list[str] = []
        if src.desk.is_file():
            text, desk_roots = desk_at_decision_size(src.desk.read_text())
            (out / "desk_cost.toml").write_text(text)
        else:
            print(f"warning: desk table missing ({src.desk.name}); no desk cost", file=sys.stderr)
        manifest = {
            "study": f"L0 batch 6 screen {output.name} (calendar spreads: CSR-1, CSM-1, CSX-1)",
            "span": [START.isoformat(), LAST.isoformat()],
            "excluded": f"every session on or after {CUT} (validation, holdout and later)",
            "roots": list(ROOTS),
            "root_start": {k: v.isoformat() for k, v in ROOT_START.items()},
            "hours_ny": f"bars starting {CLOCK[0]}-{CLOCK[1]}",
            "pair": (
                "exchange calendar (ustalpha.studies.roll2.roll_schedule): front = nearest "
                "quarterly from the session after the previous FND up to and including its own "
                "FND; next = the following quarterly; spread = listed front-next calendar spread"
            ),
            "sources": {
                "futures": "Databento GLBX.MDP3 ohlcv-1m (norm v1), statistics (daily_stats), definitions",
                "calendar": "CBOT rules: FND = last business day before the delivery month",
                "desk_cost": f"desk-v1 cost per order at USD {desk_cost.DECISION_K:g}k DV01 only",
                "fomc": "configs/calendars/fomc_dates.csv and fomc_events.csv (rows before 2019)",
                "bls_0830": "configs/events/us_bls_0830_2009_2026.csv (rows before 2019)",
            },
            "desk_cost_roots": desk_roots,
            "counts": counts,
        }
        (out / "MANIFEST.json").write_text(json.dumps(manifest, indent=1, default=str) + "\n")
        out.rename(output)
    return counts


def main(argv: list[str] | None = None) -> int:
    """Parse the paths and write the extract."""
    p = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    p.add_argument("--name", default="l0b6")
    p.add_argument("--data", type=Path, default=DATA_DIR)
    a = p.parse_args(argv)
    cal = CONFIG_DIR / "calendars"
    src = Sources(
        norm=a.data / "norm" / "v1",
        ref=a.data / "ref" / "v1",
        quality=CONFIG_DIR / "data_quality.csv",
        desk=a.data / "private" / "execution_cost_desk.toml",
        fomc_dates=cal / "fomc_dates.csv",
        fomc_events=cal / "fomc_events.csv",
        bls=CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv",
    )
    print(json.dumps(build(src, a.data / "studies" / a.name), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
