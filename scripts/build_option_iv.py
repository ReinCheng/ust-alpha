"""Build the daily ZN options IV panel from local Parquet, without a front roll."""

import argparse
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import sql_string_literal
from ustalpha.data.frames import utc_frame
from ustalpha.data.reference import ACTUAL, CLEARED_VOLUME, FINAL, OPEN_INTEREST, SETTLE
from ustalpha.factors.option_iv import (
    ACTUAL_FLAG_START,
    CHICAGO,
    OPTION_ROOTS,
    OPTION_SYMBOL_PATTERN,
    ZN_CONTRACT_PATTERN,
    constant_maturity_panel,
    expiry_panel,
    map_option_definitions,
)

OUTPUT = DATA_DIR / "features" / "v1" / "zn_option_iv"
# Daily snapshot at 17:00 UTC the following calendar day, after typical next-day OI.
PUBLICATION_HOURS = 41
VALUATION_HOUR_CT = 14

DEFINITION_SQL = """
WITH snapshots AS (
    SELECT root, instrument_id, raw_symbol, ts_recv AS definition_at,
        struct_pack(instrument_class := instrument_class, strike_price := strike_price,
            underlying := underlying, underlying_id := underlying_id, expiration := expiration,
            activation := activation, security_update_action := security_update_action) AS terms
    FROM norm_definition
    WHERE root IN (SELECT unnest($roots))
        AND instrument_class IN ('C', 'P') AND coalesce(leg_index, 0) = 0
    QUALIFY row_number() OVER (
        PARTITION BY root, instrument_id, raw_symbol, ts_recv
        ORDER BY ts_event DESC, security_update_action DESC, expiration DESC, activation DESC,
            underlying_id DESC, underlying DESC, strike_price DESC, instrument_class DESC
    ) = 1
), changes AS (
    SELECT * FROM snapshots
    QUALIFY terms IS DISTINCT FROM lag(terms) OVER (
        PARTITION BY root, instrument_id, raw_symbol ORDER BY definition_at
    )
)
SELECT root, instrument_id, raw_symbol, definition_at, unnest(terms)
FROM changes
"""

FUTURES_SQL = f"""
WITH ref AS (
    SELECT trade_date, instrument_id AS underlying_id, symbol AS underlying,
        settle_px, settle_at, settle_flags,
        trade_date::TIMESTAMPTZ_NS + INTERVAL {PUBLICATION_HOURS} HOUR AS cutoff
    FROM daily_stats
    WHERE root = 'ZN' AND regexp_full_match(symbol, $pattern)
        AND dayofweek(trade_date) BETWEEN 1 AND 5
        AND (settle_px IS NOT NULL OR prelim_settle_px IS NOT NULL)
), timely AS (
    SELECT trade_date, underlying, underlying_id, settle_px AS future_settle_px,
        settle_at AS future_settle_at, settle_flags AS future_settle_flags
    FROM ref
    WHERE settle_at >= trade_date::TIMESTAMPTZ_NS AND settle_at < cutoff
        AND isfinite(settle_px) AND settle_px > 0
), recovery AS (
    -- Replays can move the reference table's last receipt past cutoff. Recover from the
    -- same id/symbol/date in the source feed, including the Friday preliminary.
    SELECT r.trade_date, r.underlying, r.underlying_id, s.price AS future_settle_px,
        s.ts_recv AS future_settle_at, s.stat_flags AS future_settle_flags
    FROM norm_statistics s
    JOIN ref r ON s.instrument_id = r.underlying_id AND s.symbol = r.underlying
        AND s.ts_ref::DATE = r.trade_date
    ANTI JOIN timely t USING (trade_date, underlying, underlying_id)
    WHERE s.root = 'ZN' AND s.stat_type = {SETTLE} AND s.update_action = 1
        AND s.ts_recv >= r.trade_date::TIMESTAMPTZ_NS AND s.ts_recv < r.cutoff
        AND isfinite(s.price) AND s.price > 0
    QUALIFY row_number() OVER (
        PARTITION BY r.trade_date, r.underlying, r.underlying_id
        ORDER BY (s.stat_flags & {FINAL}) DESC, s.ts_recv DESC,
            s.sequence DESC, s.stat_flags DESC, s.price DESC
    ) = 1
)
SELECT * FROM timely
UNION ALL
SELECT * FROM recovery WHERE isfinite(future_settle_px) AND future_settle_px > 0
"""

SESSION_DATES_SQL = f"""
SELECT DISTINCT session_date AS trade_date
FROM session_volume
WHERE root = 'ZN' AND dayofweek(session_date) BETWEEN 1 AND 5 AND volume > 0
    AND known_at < session_date::TIMESTAMPTZ_NS + INTERVAL {PUBLICATION_HOURS} HOUR
"""

MARKS_SQL = f"""
WITH messages AS (
    SELECT root AS option_root, instrument_id, symbol AS raw_symbol, ts_recv, sequence,
        ts_ref::DATE AS ref_date, stat_type, stat_flags, price, quantity
    FROM norm_statistics
    WHERE year BETWEEN year($start) AND year($end + 1)
        AND root IN (SELECT unnest($roots)) AND regexp_full_match(symbol, $pattern)
        AND stat_type IN ({SETTLE}, {CLEARED_VOLUME}, {OPEN_INTEREST}) AND update_action = 1
        AND ts_recv >= $start::TIMESTAMPTZ_NS
        AND ts_recv < $end::TIMESTAMPTZ_NS + INTERVAL {PUBLICATION_HOURS} HOUR
), settlements AS (
    SELECT * FROM messages
    WHERE stat_type = {SETTLE} AND ref_date BETWEEN $start AND $end
        AND isfinite(price) AND price >= 0
        AND ts_recv >= ref_date::TIMESTAMPTZ_NS
        AND ts_recv < ref_date::TIMESTAMPTZ_NS + INTERVAL {PUBLICATION_HOURS} HOUR
), first_settles AS (
    SELECT option_root, instrument_id, raw_symbol, ref_date, min(ts_recv) AS first_at
    FROM settlements GROUP BY ALL
), marks AS (
    SELECT option_root, instrument_id, raw_symbol, ref_date AS trade_date,
        price AS settle_px, ts_recv AS settle_at, stat_flags AS settle_flags
    FROM settlements
    QUALIFY row_number() OVER (
        PARTITION BY option_root, instrument_id, raw_symbol, ref_date
        -- An actual settlement outranks a theoretical one (flag readable from 2015-11-20), and a
        -- message received from 15:00 UTC of the trade date outranks an earlier one: overnight
        -- reference marks of newly listed options are not the afternoon settlement (agy review F1).
        ORDER BY CASE WHEN ref_date >= DATE '{ACTUAL_FLAG_START}'
                THEN (stat_flags & {ACTUAL}) <> 0 ELSE true END DESC,
            ts_recv >= ref_date::TIMESTAMPTZ_NS + INTERVAL 15 HOUR DESC,
            (stat_flags & {FINAL}) DESC, ts_recv DESC, sequence DESC, stat_flags DESC, price DESC
    ) = 1
), quantities AS (
    SELECT m.option_root, m.instrument_id, m.raw_symbol, m.stat_type, m.quantity, m.ts_recv,
        m.sequence, coalesce(m.ref_date, f.ref_date) AS trade_date
    FROM messages m
    ASOF LEFT JOIN first_settles f
        ON m.option_root = f.option_root AND m.instrument_id = f.instrument_id
        AND m.raw_symbol = f.raw_symbol AND m.ts_recv >= f.first_at
    WHERE m.stat_type IN ({CLEARED_VOLUME}, {OPEN_INTEREST}) AND m.quantity >= 0
), day_quantities AS (
    SELECT trade_date, option_root, instrument_id, raw_symbol,
        arg_max(quantity, (ts_recv, sequence, quantity)) FILTER (WHERE stat_type = {OPEN_INTEREST})
            AS open_interest,
        max(ts_recv) FILTER (WHERE stat_type = {OPEN_INTEREST}) AS open_interest_at,
        arg_max(quantity, (ts_recv, sequence, quantity)) FILTER (WHERE stat_type = {CLEARED_VOLUME})
            AS cleared_volume,
        max(ts_recv) FILTER (WHERE stat_type = {CLEARED_VOLUME}) AS cleared_volume_at
    FROM quantities
    WHERE trade_date BETWEEN $start AND $end AND ts_recv >= trade_date::TIMESTAMPTZ_NS
        AND ts_recv < trade_date::TIMESTAMPTZ_NS + INTERVAL {PUBLICATION_HOURS} HOUR
    GROUP BY ALL
)
SELECT * FROM marks FULL JOIN day_quantities USING (trade_date, option_root, instrument_id, raw_symbol)
"""

CHAINS_SQL = f"""
WITH live AS (
    SELECT d.option_root, d.instrument_id, d.raw_symbol, d.side, d.strike_px, d.series, d.family,
        d.expiry_at, d.expiry_date, d.underlying, d.underlying_id, d.definition_at,
        c.trade_date, c.valuation_at, c.available_at, c.previous_date, c.previous_valuation_at,
        epoch(d.expiry_at - c.valuation_at) / 86400.0 AS time_to_expiry_days
    FROM option_definitions d
    JOIN valuation_dates c ON d.listed_from <= c.valuation_at
        AND (d.definition_until IS NULL OR c.valuation_at < d.definition_until)
        AND d.expiry_at BETWEEN c.valuation_at + INTERVAL 1 DAY
            AND c.valuation_at + INTERVAL 120 DAY
    QUALIFY row_number() OVER (
        PARTITION BY c.trade_date, d.option_root, d.series, d.expiry_at,
            d.underlying, d.underlying_id, d.strike_px, d.side
        ORDER BY d.listed_from DESC, d.definition_at DESC, d.instrument_id DESC, d.raw_symbol DESC
    ) = 1
)
SELECT l.* EXCLUDE (previous_date, previous_valuation_at, definition_at),
    f.* EXCLUDE (trade_date, underlying, underlying_id),
    m.* EXCLUDE (trade_date, option_root, instrument_id, raw_symbol),
    coalesce(p.settle_px = m.settle_px AND l.definition_at <= l.previous_valuation_at
        AND (p.trade_date < DATE '{ACTUAL_FLAG_START}' OR (p.settle_flags & {ACTUAL}) <> 0),
        false) AS unchanged_from_prev
FROM live l
LEFT JOIN future_marks f USING (trade_date, underlying, underlying_id)
LEFT JOIN option_marks m USING (trade_date, option_root, instrument_id, raw_symbol)
LEFT JOIN option_marks p ON l.previous_date = p.trade_date AND l.option_root = p.option_root
    AND l.instrument_id = p.instrument_id AND l.raw_symbol = p.raw_symbol
ORDER BY l.trade_date, l.option_root, l.series, l.expiry_at, l.underlying, l.underlying_id,
    l.strike_px, l.side
"""


def _load_definitions(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    definitions = map_option_definitions(
        con.execute(DEFINITION_SQL, {"roots": list(OPTION_ROOTS)}).df()
    )
    futures = con.execute(
        "SELECT DISTINCT raw_symbol AS underlying, instrument_id AS underlying_id "
        "FROM instruments WHERE root = 'ZN' AND instrument_class = 'F'"
    ).df()
    if futures.empty:
        raise ValueError("instrument reference has no outright ZN futures")
    return definitions.merge(
        futures.assign(underlying_in_reference=True),
        on=["underlying", "underlying_id"],
        how="left",
        validate="many_to_one",
    ).assign(underlying_in_reference=lambda d: d["underlying_in_reference"].eq(True))


def _valuation_calendar(
    futures: pd.DataFrame, observed_sessions: pd.DataFrame | None = None
) -> pd.DataFrame:
    if futures.empty:
        raise ValueError("no timely dated ZN futures settlements")
    if futures.duplicated(["trade_date", "underlying", "underlying_id"]).any():
        raise ValueError("duplicate ZN futures marks for a date, symbol and id")
    dates = futures[["trade_date"]]
    if observed_sessions is not None:
        dates = pd.concat([dates, observed_sessions], ignore_index=True)
    days = dates.drop_duplicates().sort_values("trade_date", ignore_index=True)
    midnight = pd.to_datetime(days["trade_date"])
    valuation = (midnight + pd.Timedelta(hours=VALUATION_HOUR_CT)).dt.tz_localize(CHICAGO)
    return days.assign(
        valuation_at=valuation.dt.tz_convert("UTC"),
        available_at=midnight.dt.tz_localize("UTC") + pd.Timedelta(hours=PUBLICATION_HOURS),
        previous_date=days["trade_date"].shift(),
        previous_valuation_at=valuation.shift().dt.tz_convert("UTC"),
    )


def _year_quotes(con: duckdb.DuckDBPyConnection, sessions: pd.DataFrame) -> pd.DataFrame:
    first = sessions.iloc[0]
    prev: date | None = first["previous_date"]
    start = first["trade_date"] if pd.isna(prev) else prev
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE option_marks AS {MARKS_SQL}",
        {
            "start": start,
            "end": sessions.iloc[-1]["trade_date"],
            "roots": list(OPTION_ROOTS),
            "pattern": OPTION_SYMBOL_PATTERN,
        },
    )
    con.register("valuation_dates", sessions)
    return utc_frame(con.execute(CHAINS_SQL).df())


def _write_year(frame: pd.DataFrame, destination: Path, year: int) -> None:
    partition = destination / f"year={year}"
    partition.mkdir(parents=True)
    frame.to_parquet(partition / "part.parquet", index=False, compression="zstd")


def build(destination: Path) -> None:
    """Publish a new local Parquet dataset after all years have built successfully."""
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"build destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with (
        TemporaryDirectory(prefix=".zn-option-iv-", dir=destination.parent) as staging,
        TemporaryDirectory(prefix="zn-option-iv-duckdb-") as spill,
        store.connect() as con,
    ):
        con.execute(f"SET temp_directory = {sql_string_literal(spill)}")
        con.execute("SET threads = 4")
        con.execute("SET memory_limit = '2GB'")
        panel = Path(staging) / "panel"
        panel.mkdir()
        definitions = _load_definitions(con)
        # The reference-membership field is an audit of the current archive, only
        # written to the mapping table. Daily joins use the dated symbol and id.
        definitions.to_parquet(panel / "instruments.parquet", index=False, compression="zstd")
        con.register("option_definitions", definitions)
        futures = utc_frame(con.execute(FUTURES_SQL, {"pattern": ZN_CONTRACT_PATTERN}).df())
        tables = {name for (name,) in con.execute("SHOW TABLES").fetchall()}
        observed = (
            utc_frame(con.execute(SESSION_DATES_SQL).df()) if "session_volume" in tables else None
        )
        if observed is None or observed.empty:
            print(
                "Valuation dates come from ZN settlements. The ZN session-volume view has no dates."
            )
        sessions = _valuation_calendar(futures, observed)
        con.register("future_marks", futures)
        year_index = pd.to_datetime(sessions["trade_date"]).dt.year
        for year, dates in sessions.groupby(year_index, sort=True):
            quotes = _year_quotes(con, dates)
            if quotes.empty:
                raise ValueError(f"no listed ZN options matched the {year} valuation calendar")
            expiries = expiry_panel(quotes)
            constant = constant_maturity_panel(
                dates[["trade_date", "valuation_at", "available_at"]], expiries
            )
            _write_year(expiries, panel / "expiries", int(year))
            _write_year(constant, panel / "constant_maturity", int(year))
            print(
                f"{year}  {len(expiries):,} expiries  {expiries['atm_iv_ann'].count():,} ATM IVs",
                flush=True,
            )
        panel.rename(destination)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="new dataset directory")
    build(parser.parse_args().output)


if __name__ == "__main__":
    main()
