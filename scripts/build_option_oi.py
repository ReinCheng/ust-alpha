"""Build the daily open-interest-by-strike panel for ZN and ZF futures options.

Inputs (read-only): `norm_definition` and `norm_statistics` for the option roots of
`ustalpha.factors.option_oi.PRODUCTS` and the ZN/ZF futures settlements. Output:
`features/v1/zn_option_oi/` with `oi/year=*/part.parquet`, `expiries.parquet`,
`coverage.parquet` and `MANIFEST.json`. The destination must not exist; the panel is
written to a sibling temporary directory and renamed when every year has succeeded.
"""

import argparse
import json
import time
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import sql_string_literal
from ustalpha.data.frames import utc_frame
from ustalpha.data.reference import FINAL, OPEN_INTEREST, SETTLE
from ustalpha.factors.option_oi import (
    PRODUCTS,
    attach_definitions,
    collapse_open_interest,
    coverage_table,
    expiry_table,
    map_product_definitions,
    resolve_duplicate_ids,
)

OUTPUT = DATA_DIR / "features" / "v1" / "zn_option_oi"
# The definition query of the IV panel: one row per distinct definition version.
DEFINITION_SQL: str = run_path(str(Path(__file__).with_name("build_option_iv.py")))[
    "DEFINITION_SQL"
]
# Settlement window and final-first order of the IV panel (scripts/build_option_iv.py).
SETTLE_HOURS = 41
# Open interest arrives at most about 5 days after its reference date (archive check 2026-12-05).
LOOKBACK_DAYS = 10
LOOKAHEAD_DAYS = 15

FUTURES_SQL = f"""
SELECT root AS family, ts_ref::DATE AS trade_date, symbol AS underlying,
    instrument_id AS underlying_id, price AS future_settle_px, ts_recv AS future_settle_at,
    stat_flags AS future_settle_flags
FROM norm_statistics
WHERE root IN ('ZN', 'ZF') AND stat_type = {SETTLE} AND update_action = 1
    AND regexp_full_match(symbol, $pattern) AND ts_ref IS NOT NULL
    AND price IS NOT NULL AND isfinite(price) AND price > 0
    AND ts_recv >= ts_ref::DATE::TIMESTAMPTZ_NS
    AND ts_recv < ts_ref::DATE::TIMESTAMPTZ_NS + INTERVAL {SETTLE_HOURS} HOUR
QUALIFY row_number() OVER (
    PARTITION BY root, ts_ref::DATE, symbol, instrument_id
    ORDER BY (stat_flags & {FINAL}) DESC, ts_recv DESC, sequence DESC, stat_flags DESC, price DESC
) = 1
"""

MESSAGES_SQL = f"""
CREATE OR REPLACE TEMP TABLE option_messages AS
SELECT root AS option_root, instrument_id, symbol AS raw_symbol, ts_recv, sequence,
    ts_ref::DATE AS ref_date, stat_type, stat_flags, price, quantity
FROM norm_statistics
WHERE year BETWEEN $year - 1 AND $year + 1
    AND root IN (SELECT unnest($roots)) AND regexp_full_match(symbol, $pattern)
    AND stat_type IN ({SETTLE}, {OPEN_INTEREST}) AND update_action = 1
    AND ts_recv >= $lo AND ts_recv < $hi
"""

OPEN_INTEREST_SQL = f"""
WITH first_settles AS (
    SELECT option_root, instrument_id, raw_symbol, ref_date, min(ts_recv) AS first_at
    FROM option_messages
    WHERE stat_type = {SETTLE} AND ref_date IS NOT NULL
        AND ts_recv >= ref_date::TIMESTAMPTZ_NS
        AND ref_date IN (SELECT trade_date FROM futures_sessions)
    GROUP BY ALL
)
-- Before MDP 3 (2015-11-20) OI has no reference date: it takes the last futures session whose
-- settlement for the same listing was first received before it (the IV panel's rule, limited
-- to sessions because exchange holidays carry repeated option settlements).
SELECT m.option_root, m.instrument_id, m.raw_symbol, m.ts_recv, m.sequence, m.quantity,
    coalesce(m.ref_date, f.ref_date) AS trade_date, m.ref_date IS NULL AS ref_date_inferred
FROM option_messages m
ASOF LEFT JOIN first_settles f
    ON m.option_root = f.option_root AND m.instrument_id = f.instrument_id
    AND m.raw_symbol = f.raw_symbol AND m.ts_recv >= f.first_at
WHERE m.stat_type = {OPEN_INTEREST}
"""

SETTLES_SQL = f"""
SELECT option_root, instrument_id, raw_symbol, ref_date AS trade_date, price AS settle_px,
    ts_recv AS settle_at, stat_flags AS settle_flags
FROM option_messages
WHERE stat_type = {SETTLE} AND ref_date BETWEEN $start AND $end AND price IS NOT NULL
    AND ts_recv >= ref_date::TIMESTAMPTZ_NS
    AND ts_recv < ref_date::TIMESTAMPTZ_NS + INTERVAL {SETTLE_HOURS} HOUR
QUALIFY row_number() OVER (
    PARTITION BY option_root, instrument_id, raw_symbol, ref_date
    ORDER BY (stat_flags & {FINAL}) DESC, ts_recv DESC, sequence DESC, stat_flags DESC, price DESC
) = 1
"""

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
    "instrument_id",
    "raw_symbol",
    "open_interest",
    "ts_recv",
    "available_at",
    "open_interest_last",
    "last_changed_at",
    "oi_messages",
    "oi_values",
    "oi_revised",
    "ref_date_inferred",
    "duplicate_ids",
    "duplicate_open_interest",
    "definition_at",
    "settle_px",
    "settle_at",
    "settle_flags",
    "future_settle_px",
    "future_settle_at",
    "future_settle_flags",
    "futures_session",
]


def load_definitions(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    """Return mapped definition versions of every product (ZN and ZF options)."""
    frames = []
    for product in PRODUCTS:
        raw = con.execute(DEFINITION_SQL, {"roots": list(product.roots)}).df()
        frames.append(map_product_definitions(raw, product))
    return pd.concat(frames, ignore_index=True)


def year_panel(
    con: duckdb.DuckDBPyConnection,
    year: int,
    definitions: pd.DataFrame,
    futures: pd.DataFrame,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Build one trade-date year of the panel and its diagnostic counts."""
    start, end = pd.Timestamp(year, 1, 1), pd.Timestamp(year, 12, 31)
    roots = [root for product in PRODUCTS for root in product.roots]
    pattern = "|".join(f"(?:{product.symbol_pattern})" for product in PRODUCTS)
    con.execute(
        MESSAGES_SQL,
        {
            "year": year,
            "roots": roots,
            "pattern": pattern,
            "lo": (start - pd.Timedelta(days=LOOKBACK_DAYS)).tz_localize("UTC"),
            "hi": (end + pd.Timedelta(days=LOOKAHEAD_DAYS)).tz_localize("UTC"),
        },
    )
    con.register("futures_sessions", futures[["trade_date"]].drop_duplicates())
    messages = utc_frame(con.execute(OPEN_INTEREST_SQL).df())
    in_year = messages["trade_date"].between(start.date(), end.date())
    # Earlier receipts in the look-back window belong to the previous year's build.
    unassigned = messages["trade_date"].isna() & messages["ts_recv"].ge(start.tz_localize("UTC"))
    messages = messages.loc[in_year & ~unassigned]
    invalid = messages["quantity"].isna() | messages["quantity"].lt(0)
    counts = {
        "oi_messages": len(messages),
        "invalid_quantity": int(invalid.sum()),
        "no_trade_date": int(unassigned.sum()),
    }
    if messages.empty:
        return pd.DataFrame(columns=OI_COLUMNS), counts
    collapsed = collapse_open_interest(messages.loc[~invalid])
    mapped = attach_definitions(collapsed, definitions)
    for reason, n in mapped["reject"].value_counts().items():
        counts[f"reject_{reason}"] = int(n)
    usable = resolve_duplicate_ids(mapped.loc[mapped["reject"].isna()])
    counts["duplicate_keys"] = int(usable["duplicate_ids"].gt(1).sum())
    counts["duplicate_rows_dropped"] = int((usable["duplicate_ids"] - 1).sum())
    counts["duplicate_oi_dropped"] = int(usable["duplicate_open_interest"].sum())
    settles = utc_frame(con.execute(SETTLES_SQL, {"start": start, "end": end}).df())
    panel = usable.merge(
        settles,
        on=["option_root", "instrument_id", "raw_symbol", "trade_date"],
        how="left",
        validate="one_to_one",
    ).merge(
        futures.drop(columns="family"),
        on=["trade_date", "underlying", "underlying_id"],
        how="left",
        validate="many_to_one",
    )
    settled = futures[["family", "trade_date"]].drop_duplicates().assign(futures_session=True)
    panel = panel.merge(settled, on=["family", "trade_date"], how="left", validate="many_to_one")
    panel["futures_session"] = panel["futures_session"].eq(True)
    panel = panel[OI_COLUMNS].sort_values(
        ["trade_date", "family", "option_root", "expiry_at", "series", "strike_px", "side"],
        ignore_index=True,
    )
    for column in ("settle_flags", "future_settle_flags"):
        panel[column] = panel[column].astype("Int64")
    counts["rows"] = len(panel)
    counts["revised"] = int(panel["oi_revised"].sum())
    counts["inferred_ref_date"] = int(panel["ref_date_inferred"].sum())
    counts["no_option_settle"] = int(panel["settle_px"].isna().sum())
    counts["no_future_settle"] = int(panel["future_settle_px"].isna().sum())
    counts["not_futures_session"] = int((~panel["futures_session"]).sum())
    return panel, counts


def _write(frame: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    frame.to_parquet(path, index=False, compression="zstd")


def build(destination: Path) -> dict[str, object]:
    """Publish a new panel directory after every year has built; return the manifest."""
    started = time.monotonic()
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"build destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with (
        TemporaryDirectory(prefix=".zn-option-oi-", dir=destination.parent) as staging,
        TemporaryDirectory(prefix="zn-option-oi-duckdb-") as spill,
        store.connect() as con,
    ):
        con.execute(f"SET temp_directory = {sql_string_literal(spill)}")
        con.execute("SET threads = 4")
        con.execute("SET memory_limit = '4GB'")
        panel_dir = Path(staging) / "panel"
        definitions = load_definitions(con)
        expiries = expiry_table(definitions)
        futures_pattern = "|".join(f"(?:{p.underlying_pattern})" for p in PRODUCTS)
        futures = utc_frame(con.execute(FUTURES_SQL, {"pattern": futures_pattern}).df())
        if futures.empty:
            raise ValueError("no ZN or ZF futures settlements")
        sessions = futures.loc[
            pd.to_datetime(futures["trade_date"]).dt.day_of_week.lt(5), ["family", "trade_date"]
        ].drop_duplicates()
        years = sorted(pd.to_datetime(sessions["trade_date"]).dt.year.unique())
        coverage, root_rows, family_days = [], [], []
        by_year: dict[int, dict[str, int]] = {}
        for year in years:
            panel, counts = year_panel(con, int(year), definitions, futures)
            by_year[int(year)] = counts
            if panel.empty:
                print(f"{year}  no open interest", flush=True)
                continue
            _write(panel, panel_dir / "oi" / f"year={year}" / "part.parquet")
            coverage.append(coverage_table(panel, sessions))
            root_rows.append(
                panel.groupby(["family", "option_root"], observed=True).agg(
                    rows=("open_interest", "size"),
                    first_trade_date=("trade_date", "min"),
                    last_trade_date=("trade_date", "max"),
                )
            )
            family_days.append(panel[["family", "trade_date"]].drop_duplicates())
            print(f"{year}  {counts}", flush=True)
        if not coverage:
            raise ValueError("no open-interest rows in any year")
        _write(expiries, panel_dir / "expiries.parquet")
        coverage_frame = pd.concat(coverage, ignore_index=True)
        _write(coverage_frame, panel_dir / "coverage.parquet")
        root_summary = (
            pd.concat(root_rows)
            .groupby(["family", "option_root"])
            .agg(
                rows=("rows", "sum"),
                first_trade_date=("first_trade_date", "min"),
                last_trade_date=("last_trade_date", "max"),
            )
            .reset_index()
        )
        oi_days = pd.concat(family_days, ignore_index=True)
        missing_days = {}
        for family, days in oi_days.groupby("family"):
            seen = set(days["trade_date"])
            calendar = sessions.loc[sessions["family"].eq(family), "trade_date"]
            inside = calendar[calendar.between(min(seen), max(seen))]
            missing_days[str(family)] = sorted(str(d) for d in inside if d not in seen)
        defined = definitions.groupby("option_root")["instrument_id"].size()
        configured = [root for product in PRODUCTS for root in product.roots]
        with_oi = set(root_summary["option_root"])
        manifest: dict[str, object] = {
            "built_utc": pd.Timestamp.now(tz="UTC").isoformat(),
            "runtime_s": round(time.monotonic() - started, 1),
            "counts_by_year": by_year,
            "rows_by_root": {
                f"{r.family}/{r.option_root}": {
                    "rows": int(r.rows),
                    "first": str(r.first_trade_date),
                    "last": str(r.last_trade_date),
                }
                for r in root_summary.itertuples()
            },
            "definition_versions_by_root": {str(k): int(v) for k, v in defined.items()},
            "roots_without_outright_definitions": [r for r in configured if r not in defined],
            "roots_with_definitions_but_no_oi": [
                r for r in configured if r in defined and r not in with_oi
            ],
            "missing_oi_sessions": missing_days,
        }
        (panel_dir / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
        panel_dir.rename(destination)
    return manifest


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="new dataset directory")
    manifest = build(parser.parse_args().output)
    print(f"done in {manifest['runtime_s']} s")


if __name__ == "__main__":
    main()
