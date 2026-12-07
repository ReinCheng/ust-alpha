#!/usr/bin/env python3
"""Build the point-in-time STIR futures strip and its aggregate coverage report."""

from dataclasses import dataclass
from datetime import date, timedelta
from importlib import import_module
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data import store
from ustalpha.data._duckdb import sql_string_literal
from ustalpha.data.frames import utc_frame
from ustalpha.data.reference import ACTUAL, CLEARED_VOLUME, FINAL, OPEN_INTEREST, SETTLE
from ustalpha.data.sessions import CME_TZ, SESSION_OPEN_CT
from ustalpha.data.stir_strip import MONTH_CODES, ROOTS, USD_PER_BP
from ustalpha.data.swaps import SOFR_SWITCH as ED_CONVERSION_DATE
from ustalpha.data.swaps import imm_date
from ustalpha.factors.option_iv import ACTUAL_FLAG_START

iv_builder = import_module("scripts.build_option_iv" if __spec__ else "build_option_iv")
PUBLICATION_HOURS = iv_builder.PUBLICATION_HOURS
REPORT = REPO_ROOT / "research" / "data_reports" / "stir_strip.md"
SYMBOL_SUFFIX = f"[{MONTH_CODES}][0-9]{{1,2}}"
OUTRIGHT = f"({'|'.join(ROOTS)}){SYMBOL_SUFFIX}"
ROUNDED = 4
ED_LAST_SESSION = ED_CONVERSION_DATE - timedelta(days=3)
ED_FIRST_CONVERTED = date(2023, 9, 1)
CROSSOVER_SESSIONS = 20

DEFINITIONS_SQL = f"""
WITH source AS (
    SELECT root, instrument_id, raw_symbol AS symbol, ts_recv AS definition_at, ts_event,
        activation AS activated_at, expiration AS exchange_expiry_at, security_update_action,
        min_price_increment AS tick_px, make_date(maturity_year, maturity_month, 1) AS contract_month,
        CASE WHEN root IN ('SR1', 'ZQ') THEN 'monthly'
            WHEN maturity_month IN (3, 6, 9, 12) THEN 'quarterly' ELSE 'serial' END AS family
    FROM norm_definition
    WHERE root IN (SELECT unnest($roots)) AND instrument_class = 'F'
        AND regexp_full_match(raw_symbol, root || $suffix)
), terms AS (
    SELECT *, (contract_month + CASE WHEN root = 'SR3' THEN INTERVAL 3 MONTH
        ELSE INTERVAL 0 MONTH END)::DATE AS expiry_month
    FROM source
), dated AS (
    SELECT * EXCLUDE (exchange_expiry_at),
        timezone('{CME_TZ}', exchange_expiry_at)::DATE AS last_trade_date,
        root || '|' || strftime(expiry_month, '%Y-%m') AS contract_key
    FROM terms
)
SELECT * EXCLUDE (ts_event) FROM dated
QUALIFY row_number() OVER (
    PARTITION BY root, contract_key, instrument_id, symbol, definition_at
    ORDER BY ts_event DESC, security_update_action DESC, last_trade_date DESC,
        activated_at DESC, tick_px DESC
) = 1
"""

SESSIONS_SQL = f"""
WITH marked AS (
    SELECT DISTINCT root, ts_ref::DATE AS trade_date
    FROM norm_statistics
    WHERE root IN (SELECT unnest($roots))
        AND regexp_full_match(symbol, root || $suffix)
        AND stat_type = {SETTLE} AND update_action = 1
        AND isfinite(price) AND price >= 0
        AND ts_ref IS NOT NULL
        AND ts_recv >= ts_ref::DATE::TIMESTAMPTZ_NS
        AND ts_recv < ts_ref::DATE::TIMESTAMPTZ_NS + INTERVAL {PUBLICATION_HOURS} HOUR
), bounds AS (
    SELECT root, max(trade_date) AS last_stats_date
    FROM marked
    GROUP BY root
)
SELECT m.root, m.trade_date,
    m.trade_date::TIMESTAMPTZ_NS + INTERVAL {PUBLICATION_HOURS} HOUR AS available_at,
    timezone('{CME_TZ}', m.trade_date::TIMESTAMP + INTERVAL {SESSION_OPEN_CT} HOUR)
        AS definition_cutoff
FROM marked m
JOIN bounds b ON m.root = b.root AND m.trade_date <= b.last_stats_date
WHERE dayofweek(m.trade_date) BETWEEN 1 AND 5
"""

STRIP_SQL = f"""
WITH instruments AS (
    SELECT root, contract_key, instrument_id, symbol,
        min(definition_at) AS first_definition, max(last_trade_date) AS last_session
    FROM stir_definitions GROUP BY ALL
), session_keys AS (
    SELECT s.*, i.* EXCLUDE (root, first_definition, last_session)
    FROM stir_sessions s JOIN instruments i ON s.root = i.root
        AND s.definition_cutoff > i.first_definition AND s.trade_date <= i.last_session
), snapshots AS (
    SELECT s.* EXCLUDE (definition_cutoff), d.* EXCLUDE (root, contract_key, instrument_id, symbol,
        security_update_action, activated_at, last_trade_date),
        CASE WHEN d.root = 'GE' AND d.contract_month >= DATE '{ED_FIRST_CONVERTED}'
            AND s.trade_date >= DATE '{ED_LAST_SESSION}'
            THEN least(d.last_trade_date, DATE '{ED_LAST_SESSION}') ELSE d.last_trade_date END
            AS last_trade_date
    FROM session_keys s ASOF JOIN stir_definitions d
        ON s.root = d.root AND s.contract_key = d.contract_key AND s.instrument_id = d.instrument_id
        AND s.symbol = d.symbol AND s.definition_cutoff > d.definition_at
    WHERE d.activated_at < s.definition_cutoff AND s.trade_date <= d.last_trade_date
        AND d.security_update_action IN ('A', 'M')
), live AS (
    SELECT d.*, m.* EXCLUDE (option_root, trade_date, instrument_id, raw_symbol)
    FROM snapshots d LEFT JOIN stir_marks m ON d.root = m.option_root
        AND d.instrument_id = m.instrument_id AND d.symbol = m.raw_symbol
        AND d.trade_date = m.trade_date
    QUALIFY row_number() OVER (
        PARTITION BY d.root, d.trade_date, d.contract_key
        ORDER BY m.settle_px IS NOT NULL DESC, d.definition_at DESC, d.instrument_id DESC,
            d.symbol DESC
    ) = 1
), live_ranked AS (
    SELECT *, row_number() OVER (
        PARTITION BY root, trade_date, family
        ORDER BY contract_month, last_trade_date, contract_key
    ) AS live_position
    FROM live WHERE trade_date <= last_trade_date
), numbered AS (
    -- Keep position equal to live_position when marked (NULL when unmarked) so an unmarked
    -- expiring front holds slot 1 through its last_trade_date and rolls uniformly the day after.
    SELECT *, CASE WHEN settle_px IS NOT NULL THEN live_position END AS position
    FROM live_ranked
)
SELECT root, trade_date, contract_key, instrument_id, symbol, family, family = 'serial' AS is_serial,
    contract_month, year(expiry_month)::INTEGER AS expiry_year, month(expiry_month)::INTEGER
        AS expiry_month, last_trade_date, definition_at, available_at, position, live_position,
    tick_px, settle_px, settle_at, settle_flags, (settle_flags & {FINAL}) <> 0 AS settle_final,
    CASE WHEN trade_date >= DATE '{ACTUAL_FLAG_START}' THEN (settle_flags & {ACTUAL}) <> 0 END
        AS settle_actual,
    (settle_flags & {ROUNDED}) <> 0 AS settle_rounded,
    CASE WHEN trade_date >= DATE '{ACTUAL_FLAG_START}'
        THEN (settle_flags & {ACTUAL | ROUNDED}) = 0 END AS settle_theoretical,
    open_interest, open_interest_at, cleared_volume, cleared_volume_at, 100.0 - settle_px AS rate_pct,
    root = 'GE' AND trade_date = DATE '{ED_LAST_SESSION}' AND contract_month >= DATE '{ED_FIRST_CONVERTED}'
        AS ed_conversion_seam
FROM numbered
"""

VOLUME_SQL = f"""
SELECT d.root, d.trade_date, d.forward_position AS position, d.available_at,
    arg_max(s.quantity, (s.ts_recv, s.sequence, s.quantity)) AS volume,
    max(s.ts_recv) AS published_at
FROM stir_strip_daily d JOIN norm_statistics s
    ON s.root = d.root AND s.instrument_id = d.instrument_id AND s.symbol = d.symbol
    AND s.ts_ref::DATE = d.trade_date AND s.ts_recv >= d.trade_date::TIMESTAMPTZ_NS
WHERE d.root IN ('GE', 'SR3') AND s.root IN ('GE', 'SR3')
    AND s.year BETWEEN year($lo) AND year($hi + 1)
    AND d.trade_date BETWEEN $lo AND $hi AND d.family = 'quarterly'
    AND d.forward_position BETWEEN 1 AND 8
    AND s.stat_type = {CLEARED_VOLUME} AND s.update_action = 1 AND s.quantity >= 0
GROUP BY ALL
"""


def load_definitions(con: duckdb.DuckDBPyConnection, roots: tuple[str, ...] = ROOTS) -> None:
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE stir_definitions AS {DEFINITIONS_SQL}",
        {"roots": list(roots), "suffix": SYMBOL_SUFFIX},
    )


def load_sessions(con: duckdb.DuckDBPyConnection, roots: tuple[str, ...] = ROOTS) -> None:
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE stir_sessions AS {SESSIONS_SQL}",
        {"roots": list(roots), "suffix": SYMBOL_SUFFIX},
    )


def build_daily(con: duckdb.DuckDBPyConnection, lo: date, hi: date) -> pd.DataFrame:
    """Build the live contract rows from registered session and normalized data tables."""
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE stir_marks AS {iv_builder.MARKS_SQL}",
        {"start": lo, "end": hi, "pattern": OUTRIGHT, "roots": list(ROOTS)},
    )
    terms = utc_frame(con.execute(STRIP_SQL).df())
    if terms.empty:
        msg = "no STIR sessions with live outright definitions"
        raise ValueError(msg)
    terms = terms.assign(
        contract_month=terms["contract_month"].dt.date,
        last_trade_date=terms["last_trade_date"].dt.date,
    )
    periods = _reference_periods(terms[["root", "contract_month"]].drop_duplicates())
    merged = terms.merge(periods, on=["root", "contract_month"], validate="m:1")
    is_forward = merged["family"].eq("quarterly") & merged["reference_start"].gt(
        merged["trade_date"]
    )
    forward_rank = (
        merged.loc[is_forward]
        .sort_values(["root", "trade_date", "live_position"])
        .groupby(["root", "trade_date"], sort=False)
        .cumcount()
        .add(1)
    )
    return merged.assign(
        forward_position=forward_rank.reindex(merged.index)
        .where(merged["settle_px"].notna())
        .astype("Int64")
    )


def _reference_periods(contracts: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for root, month in contracts.itertuples(index=False, name=None):
        three_month = root in ("GE", "SR3")
        next_month = (pd.Timestamp(month) + pd.DateOffset(months=3 if three_month else 1)).date()
        start = imm_date(month.year, month.month) if three_month else month
        end = imm_date(next_month.year, next_month.month) if three_month else next_month
        rows.append((root, month, start, end))
    return pd.DataFrame(
        rows, columns=["root", "contract_month", "reference_start", "reference_end"]
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Crossover:
    first_win: date | None
    paired_sessions: int
    wins: int
    run_start: date | None
    run_end: date | None
    known_at: pd.Timestamp | None
    switch_date: date | None


def find_crossover(
    volumes: pd.DataFrame, calendar: pd.Series, positions: tuple[int, ...]
) -> Crossover:
    """Find the first 20-session cleared-volume lead, with its publication time."""
    days = pd.Index(calendar)
    expected = pd.MultiIndex.from_product((["GE", "SR3"], positions))
    wide = (
        volumes.loc[volumes["position"].isin(positions)]
        .pivot_table(
            index="trade_date", columns=["root", "position"], values="volume", aggfunc="first"
        )
        .reindex(index=days, columns=expected)
    )
    complete = wide.notna().all(axis=1)
    ahead = complete & wide["SR3"].sum(axis=1).gt(wide["GE"].sum(axis=1))
    first = ahead.index[ahead]
    confirmed = ahead.index[ahead.rolling(CROSSOVER_SESSIONS).sum().eq(CROSSOVER_SESSIONS)]
    counts = {
        "first_win": first[0] if len(first) else None,
        "paired_sessions": int(complete.sum()),
        "wins": int(ahead.sum()),
    }
    if not len(confirmed):
        return Crossover(**counts, run_start=None, run_end=None, known_at=None, switch_date=None)
    end = confirmed[0]
    start = days[days.get_loc(end) - CROSSOVER_SESSIONS + 1]
    used = volumes.loc[
        volumes["trade_date"].between(start, end) & volumes["position"].isin(positions)
    ]
    known_at = max(used["published_at"].max(), used["available_at"].max())
    # Friday's quantities generally arrive Monday. The switch is first usable at a strip snapshot
    # that includes all publications from the run, even if this is after the 20th trade date.
    eligible = calendar.loc[
        pd.to_datetime(calendar, utc=True).add(pd.Timedelta(hours=PUBLICATION_HOURS)).ge(known_at)
    ]
    return Crossover(
        **counts,
        run_start=start,
        run_end=end,
        known_at=known_at,
        switch_date=None if eligible.empty else eligible.iloc[0],
    )


def _crossovers(con: duckdb.DuckDBPyConnection, strip: pd.DataFrame) -> dict[str, Crossover]:
    con.register("stir_strip_daily", strip)
    marked = strip.loc[
        strip["root"].isin(("GE", "SR3"))
        & strip["family"].eq("quarterly")
        & strip["settle_px"].notna()
    ]
    dates = marked[["trade_date", "root"]].drop_duplicates()
    coverage = dates.groupby("root")["trade_date"].agg(["min", "max"])
    lo, hi = coverage.loc[["GE", "SR3"], "min"].max(), coverage.loc[["GE", "SR3"], "max"].min()
    calendar = (
        dates.loc[dates["trade_date"].between(lo, hi), "trade_date"].drop_duplicates().sort_values()
    )
    volumes = utc_frame(con.execute(VOLUME_SQL, {"lo": lo, "hi": hi}).df())
    return {
        "1-8 total": find_crossover(volumes, calendar, tuple(range(1, 9))),
        **{str(i): find_crossover(volumes, calendar, (i,)) for i in range(1, 9)},
    }


def _gaps(part: pd.DataFrame, width: int, month_step: int) -> int:
    ordered = part.loc[part["live_position"].le(width)].assign(
        months=part["expiry_year"] * 12 + part["expiry_month"],
        marked=part["settle_at"].notna(),
    )
    days = ordered.groupby("trade_date").agg(
        rows=("marked", "size"),
        marks=("marked", "sum"),
        first=("months", "min"),
        last=("months", "max"),
    )
    return int(
        (
            days["rows"].ne(width)
            | days["marks"].ne(width)
            | days["last"].sub(days["first"]).ne((width - 1) * month_step)
        ).sum()
    )


def _root_coverage(annual: pd.DataFrame) -> pd.DataFrame:
    return (
        annual.assign(unmarked=annual["settle_at"].isna())
        .groupby(["root", "year"])
        .agg(
            sessions=("trade_date", "nunique"),
            live_contracts=("contract_key", "nunique"),
            rows=("contract_key", "size"),
            unmarked_rows=("unmarked", "sum"),
        )
    )


def _coverage(annual: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    root_days = annual.groupby(["root", "year"])["trade_date"].nunique()
    fronts = annual.loc[annual["position"].eq(1)].sort_values("trade_date")
    prev = fronts.groupby(["root", "family"])["contract_key"].shift()
    rolls = (
        fronts.loc[prev.notna() & prev.ne(fronts["contract_key"])]
        .groupby(["root", "year", "family"])
        .size()
    )
    rows = []
    for (root, year, family), part in annual.groupby(["root", "year", "family"]):
        step = 3 if family == "quarterly" else 1
        serial = family == "serial"
        sessions = part["trade_date"].nunique()
        absent = root_days.loc[root, year] - sessions
        rows.append(
            (
                root,
                year,
                family,
                sessions,
                part["contract_key"].nunique(),
                len(part),
                int(part.duplicated(["trade_date", "contract_key"]).sum()),
                int(part["settle_at"].isna().sum()),
                rolls.get((root, year, family), 0),
                None if serial else _gaps(part, 8, step) + absent,
                None if serial else _gaps(part, 16, step) + absent,
            )
        )
    counts = pd.DataFrame(
        rows,
        columns=[
            "Root",
            "Year",
            "Family",
            "Sessions",
            "Live contracts",
            "Rows",
            "Duplicates",
            "Unmarked rows",
            "Front rolls",
            "Gap 1-8",
            "Gap 1-16",
        ],
    )
    flags = annual.assign(
        flags=annual["settle_flags"].astype("Int64").astype(str).fillna("Missing")
    )
    mix = flags.pivot_table(index=["root", "year"], columns="flags", aggfunc="size", fill_value=0)
    medians = (
        annual.dropna(subset="position")
        .groupby(["root", "year", "family", "position"])
        .agg(
            sessions=("trade_date", "size"),
            oi_obs=("open_interest", "count"),
            vol_obs=("cleared_volume", "count"),
            median_oi=("open_interest", "median"),
            median_volume=("cleared_volume", "median"),
        )
    )
    return counts, mix, medians


def _inventory(con: duckdb.DuckDBPyConnection, data: Path) -> str:
    tables = {row[0] for row in con.execute("SHOW TABLES").fetchall()}
    columns = [
        "Root",
        "Definition (outrights)",
        "Statistics (outrights)",
        "1d outrights",
        "1m outrights",
        "Trades (outrights)",
        "BBO",
    ]
    rows = []
    for root in ROOTS:
        row = [root]
        for schema in ("definition", "statistics", "ohlcv-1d", "ohlcv-1m", "trades"):
            parts = data / "norm" / "v1" / schema / f"root={root}"
            table = "norm_" + schema.replace("-", "_")
            if table not in tables or not any(parts.glob("*/*.parquet")):
                row.append("Absent")
                continue
            dates = {"definition": "ts_recv::DATE", "statistics": "ts_ref::DATE"}
            date_expr = dates.get(schema, "session_date::DATE")
            condition = {
                "definition": "AND instrument_class = 'F'",
                "statistics": f"AND stat_type IN ({SETTLE}, {OPEN_INTEREST}, {CLEARED_VOLUME}) "
                f"AND {date_expr} >= DATE '2010-01-01'",
            }
            lo, hi = con.execute(
                f"SELECT min({date_expr}), max({date_expr}) FROM {table} "
                f"WHERE root = $root AND regexp_full_match(symbol, $pattern) {condition.get(schema, '')}",
                {"root": root, "pattern": root + SYMBOL_SUFFIX},
            ).fetchone()
            row.append(f"{lo} to {hi}" if lo else "None under root")
        bbo = [
            schema.name
            for schema in (data / "norm" / "v1").iterdir()
            if schema.name.startswith(("bbo", "cbbo", "tbbo", "mbp", "mbo"))
            and any((schema / f"root={root}").glob("*/*.parquet"))
        ]
        rows.append([*row, ", ".join(sorted(bbo)) or "Absent"])
    return pd.DataFrame(rows, columns=columns).to_markdown(index=False)


def _definition_coverage(con: duckdb.DuckDBPyConnection) -> tuple[pd.DataFrame, pd.DataFrame]:
    ticks = con.execute("""
        WITH regimes AS (
            SELECT *, tick_px IS DISTINCT FROM lag(tick_px) OVER (
                PARTITION BY root, contract_key, instrument_id, symbol ORDER BY definition_at
            ) AS changed
            FROM stir_definitions
        )
        SELECT root, family, tick_px, min(definition_at::DATE) AS first_seen,
            max(definition_at::DATE) AS last_seen, count(DISTINCT contract_key) AS contracts,
            count(*) FILTER (WHERE changed) AS tick_regime_starts
        FROM regimes GROUP BY ALL ORDER BY root, family, tick_px
    """).df()
    dollars = con.execute(
        """
        SELECT root, round(min_price_increment_amount / display_factor / min_price_increment * 0.01,
            5) AS usd_per_bp, min(ts_recv::DATE) AS first_seen, max(ts_recv::DATE) AS last_seen,
            count(DISTINCT (maturity_year, maturity_month)) AS contracts, count(*) AS definition_rows
        FROM norm_definition
        WHERE root IN (SELECT unnest($roots)) AND instrument_class = 'F'
            AND regexp_full_match(raw_symbol, root || $suffix)
        GROUP BY ALL ORDER BY root, usd_per_bp
    """,
        {"roots": list(ROOTS), "suffix": SYMBOL_SUFFIX},
    ).df()
    return ticks, dollars


def _report(
    con: duckdb.DuckDBPyConnection,
    strip: pd.DataFrame,
    crossovers: dict[str, Crossover],
    data: Path,
) -> str:
    annual = strip.assign(year=strip["trade_date"].map(lambda d: d.year))
    counts, mix, medians = _coverage(annual)
    switches = pd.DataFrame(
        [
            (
                name,
                result.first_win,
                result.paired_sessions,
                result.wins,
                result.run_start,
                result.run_end,
                result.known_at,
                result.switch_date,
            )
            for name, result in crossovers.items()
        ],
        columns=[
            "Position",
            "First SR3 lead",
            "Comparable sessions",
            "SR3 leads",
            "Run start",
            "20th session",
            "Known at (UTC)",
            "Switch session",
        ],
    )
    ticks, dollars = _definition_coverage(con)
    definition_years = con.execute("""
        SELECT root, family, min(year(contract_month)) AS first_contract_year,
            max(year(contract_month)) AS last_contract_year, min(year(expiry_month)) AS first_expiry_year,
            max(year(expiry_month)) AS last_expiry_year, count(DISTINCT contract_key) AS contracts
        FROM stir_definitions GROUP BY ALL ORDER BY root, family
    """).df()
    dollar_facts = ", ".join(f"{root} USD {amount:.2f}" for root, amount in USD_PER_BP.items())
    eligible = crossovers["1-8 total"]
    friday_marked = strip.loc[
        strip["settle_px"].notna() & strip["trade_date"].map(lambda d: d.weekday() == 4)
    ]
    friday_total = len(friday_marked)
    friday_final_missing = int((~friday_marked["settle_final"].fillna(False)).sum())
    friday_qty_missing = int(friday_marked["cleared_volume"].isna().sum())
    return f"""# STIR futures strip coverage

Generated by `uv run --locked python scripts/build_stir_strip.py` from the normalized local
Databento `GLBX.MDP3` archive. A basis point is 0.01 IMM index points ({dollar_facts}).

## Source inventory

The definition dates are receipt dates. Statistics dates are dated settlement, cleared-volume
and open-interest references. Bars and trades use the normalized session date. Some roots have
additional files bearing the root label for options and strategies. The table counts outrights
already mapped under their root partitions. The all-CME daily files also hold UTC-day bars with
missing symbol mappings. The swap curve inventory documents recovery by dated instrument ID.
[Swap curve inventory](swap_curve.md#inventory)

{_inventory(con, data)}

{definition_years.to_markdown(index=False)}

Every root has settlement (type 3), cleared volume (type 6) and open interest (type 9) messages.
Early GE and ZQ quantity messages can lack an explicit reference date. The option-chain join
assigns those messages to the last settlement reference known for the same root, ID and symbol
within the publication window. Observed weekday sessions come from marked CME settlement dates
in `norm_statistics` within the publication cutoff, which excludes unmarked US federal holidays
and caps each root at its last normalized statistics date.

## Contract and publication conventions

- The key uses the full scheduled expiry year and month. The listed month of SR3 starts its
  reference period, and the scheduled expiry month is three months later. GE retains its original
  scheduled month at conversion. Actual last trade dates come from definitions and include the
  last trading session. SR3 and GE reference periods are third Wednesday to third Wednesday.
  For GE that is the nominal tenor, with the LIBOR fixing on the definition's last trade date.
  SR1 and ZQ reference periods are first of the month to first of the next month, end exclusive.
- Definitions must be received before 17:00 Chicago on the trade date and active in that session.
  Each daily row freezes at 17:00 UTC on the following calendar day (`PUBLICATION_HOURS = {PUBLICATION_HOURS}`).
  The option-chain settlement precedence is actual first once readable, then receipt at or after
  15:00 UTC, final flag, and latest receipt with deterministic ties. Raw flags are retained and
  rounded marks are classified separately from theoretical marks.
- `friday_final_missing`: because the 41-hour cutoff falls at Saturday 17:00 UTC for Friday
  sessions while CME publishes Friday final settlements and Friday cleared volume/open interest on
  Sunday/Monday, Friday rows generally retain their timely Friday preliminary actual mark with
  `settle_final = False` and null quantities ({friday_final_missing} of {friday_total} Friday marked rows
  lack `settle_final`; {friday_qty_missing} lack `cleared_volume`). Do not filter the strip on
  `settle_final`, `open_interest`, or `cleared_volume` without accounting for Friday coverage.
- Live contracts within each `(root, trade_date, family)` are ordered by `contract_month`
  (tie-breaking on `last_trade_date`, `contract_key`), keeping `GE|2023-06` ahead of the converted
  September 2023+ contracts on `2023-04-14`. `position` equals `live_position` when marked and is
  NULL when unmarked, so an unmarked expiring front holds slot 1 through its `last_trade_date` and
  the front roll occurs uniformly on the day after `last_trade_date` for every quarter.
- `forward_position` ranks only live quarterly contracts whose reference period has not started
  (`reference_start > trade_date`), masked to NULL when unmarked. Backward-looking contracts in
  accrual (`SR3` `position = 1` once `reference_start <= trade_date`, and front-month `SR1` / `ZQ`)
  accrue realized fixings so their effective DV01 decays linearly from nominal `USD_PER_BP` toward
  zero over the period; `position` keeps the accruing stub at 1 for backward compatibility while
  quarterly packs, bundles, flies and stitched `GE -> SR3` series index by `forward_position`
  (matching CME listed `SR3` packs at raw positions 2-5, 6-9, 10-13, 14-17).
- Quarterly and serial GE/SR3 contracts have separate positions. SR1 and ZQ have monthly positions.
  The gap counts check the first 8 or 16 live consecutive contract months for each primary family
  (quarterly or monthly) and require a mark for every slot. Serials appear whenever listed. Front
  rolls count changes between observed fronts, including at year boundaries. Sessions with no
  ranked front add no roll count on that day.

## Contract-card reconciliation

- April 2023 GE remained live and has an April 17 last trade date, as the February implementation
  plan implies. The April clearing advisory only calls out May and June as naturally expiring
  contracts. The archive confirms May 15 and June 19 last trade dates and carries a June 20 final
  settlement reference outside that live window. The April 14 rows for September 2023 and later
  GE maturities carry the conversion seam flag. CME rewrote their last trade dates, while some
  old symbol aliases kept the original expiry. The closing date applies to every affected alias.
  [CME clearing advisory](https://www.cmegroup.com/notices/clearing/2023/04/Chadv23-121.pdf)
  [CME implementation plan](https://www.cmegroup.com/articles/files/2023/eurodollar-fallbacks-implementation-plan.pdf)
- The conversion example gives December 18, 2024 as the maturity date for September 2024 SR3.
  The definition gives December 17, 2024 as the last trade date. The reference period ends
  on the third Wednesday, December 18. The conversion's 0.0001-point booking increment is
  separate from the 0.0025- and 0.005-point outright trading increments in the definitions.
  [CME conversion specification](https://www.cmegroup.com/clearing/files/libor-fallback-ed-to-sofr-specs-20230201.pdf)
- A small group of 2011 ZQ definition messages implies USD 20.835 per bp after adjusting the tick
  amount for the display factor, half the brief's USD 41.67. The trading increment is taken from
  `min_price_increment`. The inconsistent dollar field is excluded from the strip.

{dollars.to_markdown(index=False)}

## Coverage by trade year

{_root_coverage(annual).to_markdown()}

### Coverage by contract family

{counts.to_markdown(index=False, missingval="—", floatfmt=".0f")}

### Settlement flags by trade year

Counts are row totals by the raw flag value. Bit 1 (value 1) is final, bit 2 (value 2) is actual
and bit 3 (value 4) is rounded. The actual bit is usable beginning 2015-11-20.

{mix.to_markdown()}

### Definition tick regimes

Dates are the first and last observations of each tick in definition messages. Ranges can
overlap when different contracts carry different ticks. Regime starts count changes and the
first observation for each instrument ID, symbol and full key. Ticks are in index points.

{ticks.to_markdown(index=False, floatfmt=".4f")}

## GE to SR3 cleared-volume crossover

The rule uses the **sum across forward positions 1-8** on each marked CME settlement session,
comparing `GE` positions 1-8 against `SR3` forward positions 1-8 on matched reference quarters
(excluding the accruing `SR3` stub). A marked session with any missing leg volume breaks the run.
Each comparison uses the latest dated cleared-volume revision (`arg_max` by receipt time and
sequence) for each leg and its latest receipt timestamp (`max(ts_recv)`). These totals use later
publications for the crossover calculation only. Inside the parquet snapshots cleared volume is
still limited to the 41-hour cutoff. The switch is the first marked strip snapshot at which all
20 comparisons were known. The continuous change API takes GE through that session and assigns
SR3 afterward, leaving the source boundary without a change.

**GE through {eligible.switch_date or "unresolved"}.**

{switches.to_markdown(index=False, missingval="—")}

## Median open interest and cleared volume by position

Medians are in contracts and use the timely quantities that were published. Observation counts
are shown beside them. Weekends and reporting lags can reduce quantity coverage.

{medians.to_markdown(missingval="—", floatfmt=".1f")}
"""


def _write_partitions(con: duckdb.DuckDBPyConnection, strip: pd.DataFrame, output: Path) -> None:
    keys = ["root", "trade_date", "contract_key"]
    if strip.duplicated(keys).any():
        msg = "STIR strip contains duplicate dated keys"
        raise ValueError(msg)
    receipts = strip[["definition_at", "settle_at", "open_interest_at", "cleared_volume_at"]]
    if receipts.ge(strip["available_at"], axis="index").any().any():
        msg = "STIR strip contains a receipt at or after the publication cutoff"
        raise ValueError(msg)
    dated = strip.assign(year=strip["trade_date"].map(lambda d: d.year))
    # A fresh cursor: earlier report queries may leave an unfinished result on `con`.
    con = con.cursor()
    con.register("strip_to_write", dated)
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=output) as stage:
        staged = Path(stage)
        con.execute(f"""
            COPY (SELECT * FROM strip_to_write ORDER BY root, year, trade_date, family, live_position)
            TO {sql_string_literal(staged)} (FORMAT PARQUET, COMPRESSION ZSTD,
                PARTITION_BY (root, year), FILENAME_PATTERN 'part')
        """)
        staged_files = sorted(staged.glob("root=*/year=*/part*.parquet"))
        parts = {src.relative_to(staged).parent / "part.parquet": src for src in staged_files}
        if (
            len(staged_files) != len(parts)
            or len(parts) != dated[["root", "year"]].drop_duplicates().shape[0]
        ):
            msg = "unexpected number of STIR partitions in staging"
            raise ValueError(msg)
        if any(
            path.relative_to(output) not in parts
            for path in output.glob("root=*/year=*/part.parquet")
        ):
            msg = "existing STIR partition is outside the rebuilt coverage"
            raise ValueError(msg)
        for part, src in parts.items():
            dest = output / part
            dest.parent.mkdir(parents=True, exist_ok=True)
            src.replace(dest)


def main() -> None:
    """Build from the configured data tree and write the STIR coverage report."""
    with store.connect(DATA_DIR) as con:
        load_definitions(con)
        load_sessions(con)
        lo, hi = con.execute(
            "SELECT min(trade_date), max(trade_date) FROM stir_sessions"
        ).fetchone()
        strip = build_daily(con, lo, hi)
        crossovers = _crossovers(con, strip)
        report = _report(con, strip, crossovers, DATA_DIR)
        _write_partitions(con, strip, DATA_DIR / "features" / "v1" / "stir_strip")
    REPORT.write_text(report, encoding="utf-8")
    print(strip.groupby("root").size().to_string())
    print(f"Switch session {crossovers['1-8 total'].switch_date}")


if __name__ == "__main__":
    main()
