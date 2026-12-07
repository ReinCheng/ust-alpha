"""Build an as-of per-instrument Treasury option settlement chain from local Parquet."""

import argparse
from collections.abc import Mapping
from dataclasses import dataclass
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import sql_string_literal
from ustalpha.data.frames import utc_frame
from ustalpha.data.option_chain import model_marks
from ustalpha.data.option_chain_coverage import write_coverage
from ustalpha.data.reference import SETTLE
from ustalpha.factors.option_iv import map_option_definitions, series_pattern

iv_builder = import_module("scripts.build_option_iv" if __spec__ else "build_option_iv")
OUTPUT = DATA_DIR / "features" / "v1" / "option_chain"


@dataclass(frozen=True, slots=True, kw_only=True)
class Product:
    """Globex futures root, standard option root and Wednesday weekly prefix."""

    root: str
    standard: str
    wednesday: str

    @property
    def weeklies(self) -> Mapping[str, str]:
        return {self.wednesday: "wednesday", self.root: "friday"}

    @property
    def option_roots(self) -> list[str]:
        return [self.standard, *(f"{prefix}{n}" for prefix in self.weeklies for n in range(1, 6))]

    @property
    def option_pattern(self) -> str:
        return series_pattern(self.standard, self.weeklies) + r"\s+[CP][0-9]+"

    @property
    def futures_pattern(self) -> str:
        return rf"{self.root}[HMUZ][0-9]{{1,2}}"


# CME Treasury weeklies (verified 2026-12-07), plus the standard option roots.
# https://www.cmegroup.com/markets/interest-rates/weekly-treasury-options
PRODUCTS = (
    Product(root="ZN", standard="OZN", wednesday="WY"),
    Product(root="ZF", standard="OZF", wednesday="WF"),
    Product(root="ZB", standard="OZB", wednesday="WB"),
)

FUTURES_SQL = iv_builder.FUTURES_SQL.replace("root = 'ZN'", "root = $root")
SESSION_DATES_SQL = iv_builder.SESSION_DATES_SQL.replace("root = 'ZN'", "root = $root")

CHAIN_SQL = """
WITH live AS (
    SELECT d.option_root, d.instrument_id, d.raw_symbol, d.side, d.strike_px, d.series, d.family,
        CAST(d.expiry_at AS TIMESTAMPTZ_NS) AS expiry_at, d.expiry_date, d.underlying, d.underlying_id,
        CAST(d.definition_at AS TIMESTAMPTZ_NS) AS definition_at,
        CAST(d.listed_from AS TIMESTAMPTZ_NS) AS listed_from,
        c.trade_date, c.previous_date, c.valuation_at, c.available_at,
        date_diff('day', c.trade_date, d.expiry_date) AS calendar_dte,
        epoch(d.expiry_at - c.valuation_at) / 86400.0 AS time_to_expiry_days
    FROM option_definitions d
    JOIN valuation_dates c ON c.trade_date <= d.expiry_date
        AND d.listed_from <= c.valuation_at AND d.listed_from < d.expiry_at
        -- Take the version live immediately before expiry if the contract stops by valuation.
        AND (d.definition_until IS NULL OR c.valuation_at < d.definition_until
            OR d.expiry_at <= d.definition_until)
    -- One row per contract and day (agy review F2): a renamed symbol or a re-listed instrument id
    -- for the same series, strike and side keeps only the most recently listed definition.
    QUALIFY row_number() OVER (
        PARTITION BY c.trade_date, d.option_root, d.series, d.strike_px, d.side
        ORDER BY d.listed_from DESC, d.definition_at DESC, d.instrument_id DESC, d.raw_symbol DESC
    ) = 1
)
-- contract_key identifies a contract among those live on a date; series codes carry a one-digit
-- year, so the same key returns ten years later.
SELECT l.* EXCLUDE (previous_date),
    l.option_root || '|' || l.series || '|' || l.side || '|' || CAST(l.strike_px AS VARCHAR)
        AS contract_key,
    f.* EXCLUDE (trade_date, underlying, underlying_id),
    m.* EXCLUDE (trade_date, option_root, instrument_id, raw_symbol),
    coalesce(p.settle_px = m.settle_px, false) AS unchanged_from_prev
FROM live l
LEFT JOIN future_marks f USING (trade_date, underlying, underlying_id)
LEFT JOIN option_marks m USING (trade_date, option_root, instrument_id, raw_symbol)
LEFT JOIN option_marks p ON p.trade_date = l.previous_date AND p.option_root = l.option_root
    AND p.instrument_id = l.instrument_id AND p.raw_symbol = l.raw_symbol
ORDER BY l.trade_date, l.option_root, l.series, l.expiry_at, l.strike_px, l.side,
    l.instrument_id, l.raw_symbol
"""


def load_definitions(con: duckdb.DuckDBPyConnection, product: Product) -> pd.DataFrame:
    """Read point-in-time definition versions for the product's standard and weekly roots."""
    definitions = con.execute(iv_builder.DEFINITION_SQL, {"roots": product.option_roots}).df()
    if definitions.empty:
        return definitions
    return map_option_definitions(
        definitions,
        standard_root=product.standard,
        weekly_families=product.weeklies,
        underlying_pattern=product.futures_pattern,
    )


def _has_settlements(con: duckdb.DuckDBPyConnection, product: Product) -> bool:
    ((has_settlements,),) = con.execute(
        f"""
        SELECT EXISTS (
            SELECT 1 FROM norm_statistics WHERE root IN (SELECT unnest($roots))
                AND regexp_full_match(symbol, $pattern)
                AND stat_type = {SETTLE} AND update_action = 1
                AND ts_ref IS NOT NULL AND isfinite(price) AND price >= 0
        )
        """,
        {"roots": product.option_roots, "pattern": product.option_pattern},
    ).fetchall()
    return bool(has_settlements)


def _load_calendar(
    con: duckdb.DuckDBPyConnection, *, has_volume: bool
) -> tuple[pd.DataFrame, pd.DataFrame]:
    futures = pd.concat(
        [
            utc_frame(
                con.execute(
                    FUTURES_SQL, {"root": product.root, "pattern": product.futures_pattern}
                ).df()
            )
            for product in PRODUCTS
        ],
        ignore_index=True,
    )
    observed = None
    if has_volume:
        observed = pd.concat(
            [
                utc_frame(con.execute(SESSION_DATES_SQL, {"root": product.root}).df())
                for product in PRODUCTS
            ],
            ignore_index=True,
        )
    return futures, iv_builder._valuation_calendar(futures, observed)


def year_chain(
    con: duckdb.DuckDBPyConnection, product: Product, sessions: pd.DataFrame
) -> pd.DataFrame:
    """Use registered definitions and futures marks to build one year of daily option rows."""
    first = sessions.iloc[0]
    previous = first["previous_date"]
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE option_marks AS {iv_builder.MARKS_SQL}",
        {
            "start": first["trade_date"] if pd.isna(previous) else previous,
            "end": sessions.iloc[-1]["trade_date"],
            "roots": product.option_roots,
            "pattern": product.option_pattern,
        },
    )
    con.register("valuation_dates", sessions)
    quotes = utc_frame(con.execute(CHAIN_SQL).df())
    # One timestamp precision, and the Chicago expiry as a calendar date (agy review F9).
    stamps = {
        c: quotes[c].dt.as_unit("ns")
        for c in quotes.columns
        if isinstance(quotes[c].dtype, pd.DatetimeTZDtype)
    }
    quotes = quotes.assign(**stamps)
    if isinstance(quotes["expiry_date"].dtype, pd.DatetimeTZDtype):
        quotes["expiry_date"] = quotes["expiry_date"].dt.tz_convert("UTC").dt.date
    return model_marks(quotes)


def _write_product(
    con: duckdb.DuckDBPyConnection,
    product: Product,
    definitions: pd.DataFrame,
    sessions: pd.DataFrame,
    panel: Path,
) -> None:
    con.register("option_definitions", definitions)
    years = pd.to_datetime(sessions["trade_date"]).dt.year
    for year, dates in sessions.groupby(years, sort=True):
        if dates["valuation_at"].max() < definitions["listed_from"].min():
            continue
        chain = year_chain(con, product, dates)
        if chain.empty:
            continue
        iv_builder._write_year(chain, panel / f"root={product.root}", int(year))
        print(f"{product.root} {year}  {len(chain):,} option rows", flush=True)


def build(destination: Path, *, report: Path | None = None) -> None:
    """Build in a sibling staging directory and publish the finished local chain by rename."""
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"build destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with (
        TemporaryDirectory(prefix=".option-chain-", dir=destination.parent) as staging,
        TemporaryDirectory(prefix="option-chain-duckdb-") as spill,
        store.connect() as con,
    ):
        con.execute(f"SET temp_directory = {sql_string_literal(spill)}")
        con.execute("SET threads = 4")
        con.execute("SET memory_limit = '2GB'")
        tables = {name for (name,) in con.execute("SHOW TABLES").fetchall()}
        missing = {"norm_definition", "norm_statistics", "daily_stats"} - tables
        if missing:
            raise ValueError(f"option chain needs local views {sorted(missing)}")
        panel = Path(staging) / "panel"
        panel.mkdir()
        futures, sessions = _load_calendar(con, has_volume="session_volume" in tables)
        con.register("future_marks", futures)
        for product in PRODUCTS:
            definitions = load_definitions(con, product)
            if definitions.empty or not _has_settlements(con, product):
                if product.root == "ZN":
                    raise ValueError(
                        "missing outright ZN option definitions or settlement statistics"
                    )
                print(f"{product.root} skipped: no outright definitions or settlement statistics")
                continue
            _write_product(con, product, definitions, sessions, panel)
        if not (panel / "root=ZN").is_dir():
            raise ValueError("no ZN option definitions overlapped the valuation dates")
        if report is not None:
            con.register("valuation_dates", sessions)
            write_coverage(con, panel, report, has_volume="session_volume" in tables)
        panel.rename(destination)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, default=OUTPUT, help="new local dataset directory")
    parser.add_argument("--report", type=Path, help="write an aggregate Markdown coverage snapshot")
    args = parser.parse_args()
    build(args.output, report=args.report)


if __name__ == "__main__":
    main()
