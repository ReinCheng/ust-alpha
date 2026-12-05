#!/usr/bin/env python3
"""Build the OPX-1 study extract: CARRY-1 plus expiring-series open interest, underlyings and calendars.

Usage: uv run --locked python scripts/study_extract_opx1.py [--carry DIR] [--panel DIR] [--norm DIR] [--output DIR]

OPX-1 (``research/signals/OPX-1/README.md``) trades ZN toward the largest open-interest strike of the
expiring option series from 10:00 to the 15:00 ET settlement. Its holdout starts 2023-01-01, so nothing
dated, received or expiring on or after that day is kept. Writes ``data/studies/opx1/`` (local, never
committed; refuses an existing destination, builds in a sibling staging directory and renames):
- a copy of the frozen CARRY-1 extract (ZT, ZF, ZN, ZB 1-minute bars, all hours, sessions before 2023;
  sessions, rolls, instruments, quality, GSW, EFFR); ``desk_cost.toml`` is a local link, not a copy;
- ``option_oi/root=<ZN|ZF>/part.parquet``: rows of ``features/v1/zn_option_oi`` for series expiring
  before 2023, on trade dates in the 14 calendar days before the expiry date (never the expiry date
  itself), strikes within 1.5 points of that trade date's underlying settlement (rows without a
  settlement keep every strike); option settlements are dropped;
- ``expiries.parquet``: the panel's series table, expiry dates before 2023;
- ``underlying_1m/root=<ZN|ZF>/part.parquet``: 1-minute bars 09:00-15:30 New York of each series' own
  underlying contract on its expiry session and up to 16 calendar days after it (benchmark (c));
- ``calendars/``: BLS 08:30 releases, FOMC events and dates, Treasury note and bond auctions, before 2023;
- ``MANIFEST.json``.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import shutil
import tomllib
from pathlib import Path
from tempfile import TemporaryDirectory

import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data._duckdb import sql_string_literal as lit

FAMILIES = ("ZN", "ZF")
BAND_POINTS = 1.5
LOOKBACK_DAYS = 14
AFTER_DAYS = 16
CLOCK_NY = ("09:00", "15:30")
DESK_TABLE = "desk_cost.toml"
BAR_COLUMNS = [
    "underlying_id",
    "underlying",
    "ts",
    "session_date",
    "open",
    "high",
    "low",
    "close",
    "volume",
]
OI_COLUMNS = [
    "trade_date",
    "family",
    "option_root",
    "series",
    "weekday_label",
    "expiry_at",
    "expiry_date",
    "underlying",
    "underlying_id",
    "strike_px",
    "side",
    "open_interest",
    "ts_recv",
    "available_at",
    "open_interest_last",
    "last_changed_at",
    "oi_revised",
    "ref_date_inferred",
    "definition_at",
    "future_settle_px",
    "future_settle_at",
    "futures_session",
]
CALENDARS = {
    "us_bls_0830.csv": ("events/us_bls_0830_2009_2026.csv", "date"),
    "fomc_events.csv": ("calendars/fomc_events.csv", "date"),
    "fomc_dates.csv": ("calendars/fomc_dates.csv", "date"),
    "treasury_auctions_notes_bonds.csv": (
        "calendars/treasury_auctions_notes_bonds.csv",
        "auction_date",
    ),
}


def select_option_oi(oi: pd.DataFrame, start: dt.date, cut: dt.date) -> pd.DataFrame:
    """Keep the expiring series' rows OPX-1 needs (see the module docstring)."""
    trade = pd.to_datetime(oi["trade_date"])
    expiry = pd.to_datetime(oi["expiry_date"])
    near = (oi["strike_px"] - oi["future_settle_px"]).abs() <= BAND_POINTS + 1e-9
    keep = (
        expiry.ge(pd.Timestamp(start))
        & expiry.lt(pd.Timestamp(cut))
        & trade.lt(expiry)
        & trade.ge(expiry - pd.Timedelta(days=LOOKBACK_DAYS))
        & (near | oi["future_settle_px"].isna())
    )
    out = oi.loc[keep, OI_COLUMNS]
    if out["available_at"].dt.tz is None:
        raise ValueError("open interest needs timezone-aware available_at")
    return out.sort_values(["family", "expiry_date", "series", "trade_date", "strike_px", "side"])


def underlying_bars(norm: Path, windows: pd.DataFrame, family: str, cut: dt.date) -> pd.DataFrame:
    """1-minute bars of each window's underlying contract, 09:00-15:30 New York, sessions before ``cut``."""
    if windows.empty:
        return pd.DataFrame(columns=BAR_COLUMNS)
    glob = norm / f"root={family}" / "**" / "*.parquet"
    con = connect_utc()
    con.register("w", windows[["underlying_id", "underlying", "start", "end"]])
    q = f"""
        SELECT DISTINCT w.underlying_id, w.underlying, b.ts_event AS ts, b.session_date,
               b.open, b.high, b.low, b.close, b.volume
        FROM read_parquet({lit(glob)}, hive_partitioning = true, union_by_name = true) b
        JOIN w ON b.instrument_id = w.underlying_id AND b.symbol = w.underlying
              AND b.session_date >= w.start AND b.session_date <= w."end"
        WHERE b.session_date < DATE '{cut.isoformat()}'
          AND strftime(timezone('America/New_York', b.ts_event), '%H:%M')
              BETWEEN '{CLOCK_NY[0]}' AND '{CLOCK_NY[1]}'
        ORDER BY w.underlying_id, ts
    """
    return con.execute(q).df()


def build(carry: Path, panel: Path, norm: Path, output: Path) -> dict[str, int]:
    """Write the extract to ``output`` and return the added row counts."""
    cfg = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())
    win = cfg["opx1"]
    manifest = json.loads((carry / "MANIFEST.json").read_text())
    cut_s = win["holdout"][0]
    if manifest.get("study") != "CARRY-1" or manifest["span"][1] != cut_s:
        raise ValueError(
            "source must be the frozen CARRY-1 extract ending at the OPX-1 holdout start"
        )
    if win["validation"][1] >= cut_s:
        raise ValueError("opx1 validation must end before the holdout start")
    start, cut = dt.date.fromisoformat(manifest["span"][0]), dt.date.fromisoformat(cut_s)
    output = output.resolve()
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"extract destination already exists: {output}")
    desk = (carry / DESK_TABLE).resolve(strict=True)

    oi = pd.read_parquet(panel / "oi", columns=OI_COLUMNS, filters=[("trade_date", "<", cut)])
    oi = select_option_oi(oi, start, cut)
    expiries = pd.read_parquet(panel / "expiries.parquet")
    edate = pd.to_datetime(expiries["expiry_date"])
    expiries = expiries[edate.ge(pd.Timestamp(start)) & edate.lt(pd.Timestamp(cut))]
    expiries = expiries.sort_values(["family", "expiry_date", "series"], ignore_index=True)

    counts: dict[str, int] = {"expiries": len(expiries)}
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".opx1-", dir=output.parent) as staging:
        extract = Path(staging) / "extract"
        shutil.copytree(carry, extract, ignore=shutil.ignore_patterns(DESK_TABLE))
        (extract / DESK_TABLE).symlink_to(desk)
        expiries.to_parquet(extract / "expiries.parquet", index=False)
        for family in FAMILIES:
            rows = oi[oi["family"] == family]
            part = extract / "option_oi" / f"root={family}"
            part.mkdir(parents=True)
            rows.to_parquet(part / "part.parquet", index=False, compression="zstd")
            counts[f"option_oi/{family}"] = len(rows)
            ser = expiries.loc[expiries["family"] == family]
            windows = pd.DataFrame(
                {
                    "underlying_id": ser["underlying_id"].astype("int64"),
                    "underlying": ser["underlying"].astype(str),
                    "start": pd.to_datetime(ser["expiry_date"]).dt.date,
                    "end": (
                        pd.to_datetime(ser["expiry_date"]) + pd.Timedelta(days=AFTER_DAYS)
                    ).dt.date,
                }
            ).drop_duplicates()
            bars = underlying_bars(norm, windows, family, cut)
            part = extract / "underlying_1m" / f"root={family}"
            part.mkdir(parents=True)
            bars.to_parquet(part / "part.parquet", index=False, compression="zstd")
            counts[f"underlying_1m/{family}"] = len(bars)
        (extract / "calendars").mkdir()
        for name, (src, col) in CALENDARS.items():
            table = pd.read_csv(CONFIG_DIR / src, comment="#", dtype=str)
            table = table[table[col] < cut_s]
            table.to_csv(extract / "calendars" / name, index=False)
            counts[f"calendars/{name}"] = len(table)
        manifest.update(
            {
                "study": "OPX-1",
                "windows": win,
                "source_extract": "carry1 (copied unchanged; desk cost linked)",
                "option_oi": {
                    "source": "features/v1/zn_option_oi (scripts/build_option_oi.py)",
                    "expiry_before": cut_s,
                    "lookback_calendar_days": LOOKBACK_DAYS,
                    "strike_band_points_of_prior_settle": BAND_POINTS,
                },
                "underlying_1m": {"clock_ny": list(CLOCK_NY), "days_after_expiry": AFTER_DAYS},
            }
        )
        manifest.setdefault("counts", {}).update(counts)
        (extract / "MANIFEST.json").write_text(json.dumps(manifest, indent=1) + "\n")
        extract.rename(output)
    print(json.dumps(counts, indent=1))
    return counts


def main() -> None:
    """Parse the inputs and the new destination of the study extract."""
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("--carry", type=Path, default=DATA_DIR / "studies" / "carry1")
    parser.add_argument("--panel", type=Path, default=DATA_DIR / "features" / "v1" / "zn_option_oi")
    parser.add_argument("--norm", type=Path, default=DATA_DIR / "norm" / "v1" / "ohlcv-1m")
    parser.add_argument("--output", type=Path, default=DATA_DIR / "studies" / "opx1")
    args = parser.parse_args()
    build(args.carry, args.panel, args.norm, args.output)


if __name__ == "__main__":
    main()
