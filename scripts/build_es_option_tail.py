"""Build ES option settlement strikes, expiry summaries, and 30-day month ends.

Reads the local v1 normalization of Databento GLBX.MDP3 via ustalpha.data.store.
The data directory can point to a read-only archive. The output must be a new directory.
"""

import argparse
import sys
from collections.abc import Iterator
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import numpy as np
import pandas as pd
import pyarrow as pa
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.config import DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import sql_string_literal
from ustalpha.data.frames import utc_frame
from ustalpha.data.reference import ACTUAL, FINAL, OPEN_INTEREST, SETTLE
from ustalpha.factors.es_option_tail import (
    FUTURE_PATTERN,
    MAX_DAYS,
    MIN_DAYS,
    OPTION_PATTERN,
    STALE_SESSIONS,
    early_exercise_audit,
    expiry_panel,
    mark_strikes,
    monthly_panel,
)
from ustalpha.factors.option_iv import ACT_DAYS_PER_YEAR, ACTUAL_FLAG_START, CHICAGO

PANEL = Path("features/v1/es_option_tail")
REGULAR_SETTLE_CHANGE = date(2020, 10, 26)  # CME SER-8591.
INTRADAY_STAT_FLAG = 8  # Databento GLBX.MDP3 statistics flags (MDP 3 only).
IV_SHIFT_LIMIT_VOL_POINTS = 0.5
PARQUET_DTYPES = {
    **dict.fromkeys(
        ("trade_date", "expiry_date", "effr_observation_date"), pd.ArrowDtype(pa.date32())
    ),
    **dict.fromkeys(
        (
            "option_root",
            "raw_symbol",
            "series",
            "family",
            "exercise_style",
            "side",
            "underlying",
            "cfi",
        ),
        "str",
    ),
    **dict.fromkeys(
        ("instrument_id", "underlying_id", "settle_flags", "future_settle_flags", "open_interest"),
        "Int64",
    ),
    **dict.fromkeys(
        (
            "expiry_at",
            "activation",
            "definition_at",
            "definition_until",
            "listed_from",
            "valuation_at",
            "available_at",
            "settle_at",
            "future_settle_at",
            "open_interest_at",
            "effr_available_at",
        ),
        "datetime64[ns, UTC]",
    ),
}

DEFINITIONS_SQL = """
WITH snapshots AS (
    SELECT root AS option_root, instrument_id, raw_symbol, ts_recv AS definition_at,
        struct_pack(side := instrument_class, strike_px := strike_price,
            underlying := underlying, underlying_id := underlying_id, expiry_at := expiration,
            activation := activation, action := security_update_action, cfi := cfi) AS terms
    FROM norm_definition
    WHERE root = 'ES' AND regexp_full_match(raw_symbol, $option_pattern)
        AND coalesce(leg_index, 0) = 0 AND ts_recv IS NOT NULL
    QUALIFY row_number() OVER (
        PARTITION BY root, instrument_id, raw_symbol, ts_recv ORDER BY ts_event DESC, terms DESC
    ) = 1
), changes AS (
    SELECT * FROM snapshots
    QUALIFY terms IS DISTINCT FROM lag(terms) OVER (
        PARTITION BY option_root, instrument_id, raw_symbol ORDER BY definition_at
    )
), versions AS (
    SELECT * EXCLUDE (terms), unnest(terms),
        lead(definition_at) OVER (
            PARTITION BY option_root, instrument_id, raw_symbol ORDER BY definition_at
        ) AS definition_until
    FROM changes
), outrights AS (
    SELECT *, split_part(raw_symbol, ' ', 1) AS series,
        (timezone('America/Chicago', expiry_at))::DATE AS expiry_date,
        greatest(definition_at, activation) AS listed_from
    FROM versions
    WHERE action <> 'D' AND side IN ('C', 'P') AND isfinite(strike_px) AND strike_px > 0
        AND expiry_at IS NOT NULL AND activation IS NOT NULL
        AND coalesce(substr(cfi, 3, 1), '') IN ('', 'X', 'A')
        AND regexp_full_match(raw_symbol, option_root || '[FGHJKMNQUVXZ][0-9]{1,2} +'
            || side || '[0-9]+([.][0-9]+)?')
)
SELECT * EXCLUDE (action), CASE
    WHEN substr(series, 3, 1) IN ('H', 'M', 'U', 'Z') THEN 'quarterly'
    ELSE 'serial_monthly' END AS family,
    'american' AS exercise_style
FROM outrights
ORDER BY option_root, instrument_id, raw_symbol, definition_at
"""

LIVE_SQL = """
SELECT d.option_root, d.instrument_id, d.raw_symbol, d.side, d.strike_px, d.series, d.family, d.exercise_style,
    d.expiry_at, d.expiry_date, d.underlying, d.underlying_id, d.definition_at,
    c.trade_date, c.valuation_at, c.available_at, c.session_number,
    c.rate_ann, c.effr_observation_date, c.effr_available_at,
    date_diff('day', c.trade_date, d.expiry_date) AS time_to_expiry_days
FROM option_definitions d
JOIN valuation_dates c ON d.listed_from <= c.valuation_at
    AND (d.definition_until IS NULL OR c.valuation_at < d.definition_until)
    AND d.expiry_date BETWEEN c.trade_date::DATE + $min_days AND c.trade_date::DATE + $max_days
QUALIFY row_number() OVER (
    PARTITION BY c.trade_date, d.option_root, d.series, d.expiry_at,
        d.underlying, d.underlying_id, d.strike_px, d.side
    ORDER BY d.listed_from DESC, d.definition_at DESC, d.instrument_id DESC, d.raw_symbol DESC
) = 1
"""

STRIKES_SQL = f"""
WITH keys AS (
    SELECT trade_date, option_root AS root, instrument_id, raw_symbol AS symbol, false AS is_future FROM live
    UNION
    SELECT trade_date, 'ES' AS root, underlying_id AS instrument_id, underlying AS symbol, true FROM live
    WHERE underlying_id > 0 AND regexp_full_match(underlying, $future_pattern)
), marks AS (
    SELECT k.*, s.ts_recv AS published_at, s.stat_type, s.stat_flags, s.price, s.quantity
    FROM norm_statistics s
    JOIN keys k ON s.ts_ref::DATE = k.trade_date::DATE AND s.root = k.root
        AND s.instrument_id = k.instrument_id AND s.symbol = k.symbol
    JOIN valuation_dates c USING (trade_date)
    WHERE s.year BETWEEN year($start) AND year($end + 1)
        AND s.root = 'ES'
        AND s.ts_recv >= $start::TIMESTAMPTZ AND s.ts_recv < c.available_at
        AND s.ts_recv >= k.trade_date::DATE::TIMESTAMPTZ AND s.update_action = 1
        AND ((s.stat_type = {SETTLE} AND isfinite(s.price) AND s.price >= 0
            AND (NOT k.is_future OR s.price > 0)
            AND (k.trade_date < DATE '{ACTUAL_FLAG_START}' OR s.stat_flags & {INTRADAY_STAT_FLAG} = 0))
             OR (s.stat_type = {OPEN_INTEREST} AND s.quantity >= 0))
    QUALIFY row_number() OVER (
        PARTITION BY k.trade_date, k.root, k.instrument_id, k.symbol, s.stat_type
        ORDER BY (k.trade_date >= DATE '{ACTUAL_FLAG_START}' AND s.stat_flags & {ACTUAL} <> 0) DESC,
            (s.stat_flags & {FINAL}) DESC, s.ts_recv DESC, s.sequence DESC, s.stat_flags DESC,
            s.price DESC, s.quantity DESC
    ) = 1
)
SELECT l.*, l.time_to_expiry_days / {ACT_DAYS_PER_YEAR} AS time_years,
    f.price AS future_settle_px, f.published_at AS future_settle_at, f.stat_flags AS future_settle_flags,
    s.price AS settle_px, s.published_at AS settle_at, s.stat_flags AS settle_flags,
    o.quantity AS open_interest, o.published_at AS open_interest_at
FROM live l
LEFT JOIN marks f ON f.trade_date = l.trade_date AND f.root = 'ES' AND f.instrument_id = l.underlying_id
    AND f.symbol = l.underlying AND f.stat_type = {SETTLE}
LEFT JOIN marks s ON s.trade_date = l.trade_date AND s.root = l.option_root AND s.instrument_id = l.instrument_id
    AND s.symbol = l.raw_symbol AND s.stat_type = {SETTLE}
LEFT JOIN marks o ON o.trade_date = l.trade_date AND o.root = l.option_root AND o.instrument_id = l.instrument_id
    AND o.symbol = l.raw_symbol AND o.stat_type = {OPEN_INTEREST}
ORDER BY l.trade_date, l.option_root, l.series, l.expiry_at, l.underlying_id, l.strike_px, l.side
"""


def _valuation_calendar(sessions: pd.DataFrame) -> pd.DataFrame:
    days = sessions.sort_values("trade_date", ignore_index=True)
    if days.empty or days["trade_date"].duplicated().any():
        raise ValueError("expected distinct ES futures session-volume dates")
    dates = pd.to_datetime(days["trade_date"]).astype("datetime64[ns]")
    months = dates.dt.to_period("M")
    last_observed = dates.eq(dates.groupby(months).transform("max"))
    # A terminal partial month has no confirmed last session. Retain it only
    # when the calendar reaches the month's last possible (weekday) session.
    month_end = last_observed & (
        months.lt(months.max()) | dates.eq(dates + pd.offsets.BMonthEnd(0))
    )
    old_regular = dates.lt(pd.Timestamp(REGULAR_SETTLE_CHANGE)) & ~month_end
    valuation = (
        dates + pd.Timedelta(hours=15) + pd.to_timedelta(old_regular.astype(int) * 15, unit="min")
    )
    cutoff = dates + pd.Timedelta(hours=17)
    return days.assign(
        trade_date=dates,
        session_number=np.arange(len(days)),
        is_month_end=month_end,
        valuation_at=valuation.dt.tz_localize(CHICAGO).dt.tz_convert("UTC"),
        available_at=cutoff.dt.tz_localize(CHICAGO).dt.tz_convert("UTC"),
    )


def _discount_rates(days: pd.DataFrame, path: Path) -> pd.DataFrame:
    rates = pd.read_csv(path, comment="#", usecols=["date", "effr"], na_values=".").dropna()
    if rates.empty or rates["date"].duplicated().any():
        raise ValueError("expected unique, dated EFFR observations")
    observed = pd.to_datetime(rates["date"]).astype("datetime64[ns]")
    holidays = USFederalHolidayCalendar().holidays(observed.min(), days["trade_date"].max())
    published = pd.Series(
        np.busday_offset(
            observed.to_numpy(dtype="datetime64[D]"),
            1,
            roll="backward",
            holidays=holidays.to_numpy(dtype="datetime64[D]"),
        ),
        index=rates.index,
    )
    # Use the afternoon revision deadline on the next Fed business day. FRED
    # supplies observation dates and the current vintage, so availability is modeled.
    rate_at = (published + pd.Timedelta(hours=14, minutes=30)).dt.tz_localize("America/New_York")
    rates = pd.DataFrame(
        {
            "effr_observation_date": observed,
            "effr_available_at": rate_at.dt.tz_convert("UTC").astype("datetime64[ns, UTC]"),
            "rate_ann": pd.to_numeric(rates["effr"]) / 100.0,
        }
    ).sort_values(["effr_available_at", "effr_observation_date"])
    return pd.merge_asof(
        days,
        rates,
        left_on="valuation_at",
        right_on="effr_available_at",
        tolerance=pd.Timedelta(days=7),
    )


def _year_strikes(
    con: duckdb.DuckDBPyConnection,
    days: pd.DataFrame,
    first_session: int,
    warm_days: int,
    *,
    min_days: int,
    max_days: int,
) -> pd.DataFrame:
    con.register("valuation_dates", days)
    con.execute(
        f"CREATE OR REPLACE TEMP TABLE live AS {LIVE_SQL}",
        {
            "min_days": min_days,
            "max_days": max_days + warm_days,
        },
    )
    start, end = (pd.Timestamp(value).date() for value in days["trade_date"].iloc[[0, -1]])
    has_listings = con.execute("SELECT EXISTS (SELECT 1 FROM live)").fetchone()
    query = STRIKES_SQL if has_listings and has_listings[0] else STRIKES_SQL + " LIMIT 0"
    quotes = utc_frame(
        con.execute(
            query,
            {
                "start": start,
                "end": end,
                "future_pattern": FUTURE_PATTERN,
            },
        ).df()
    ).assign(
        trade_date=lambda d: pd.to_datetime(d["trade_date"]).dt.date,
        expiry_date=lambda d: d["expiry_date"].dt.date,
        effr_observation_date=lambda d: d["effr_observation_date"].dt.date,
    )
    marked = mark_strikes(quotes)
    return marked.loc[
        marked["session_number"].ge(first_session) & marked["time_to_expiry_days"].le(max_days)
    ]


def _write_table(frame: pd.DataFrame, path: Path) -> None:
    # Preserve the same date, identifier and timestamp types in empty partitions.
    dtypes = {col: dtype for col, dtype in PARQUET_DTYPES.items() if col in frame}
    frame.astype(dtypes).to_parquet(path, index=False, compression="zstd")


def _write_year(frame: pd.DataFrame, panel: Path, table: str, year: int) -> None:
    directory = panel / table / f"year={year}"
    directory.mkdir(parents=True, exist_ok=True)
    _write_table(frame, directory / "part.parquet")


def _load_inputs(con: duckdb.DuckDBPyConnection, data: Path) -> pd.DataFrame:
    con.execute(
        f"CREATE TEMP TABLE option_definitions AS {DEFINITIONS_SQL}",
        {"option_pattern": OPTION_PATTERN},
    )
    observed = con.execute("""
        SELECT DISTINCT session_date AS trade_date FROM session_volume
        WHERE root = 'ES' AND volume > 0 AND dayofweek(session_date) BETWEEN 1 AND 5
    """).df()
    return _discount_rates(_valuation_calendar(observed), data / "macro" / "effr.csv")


def _strike_batches(
    con: duckdb.DuckDBPyConnection, days: pd.DataFrame, min_days: int, max_days: int
) -> Iterator[tuple[int, pd.DataFrame, pd.DataFrame]]:
    lookback = STALE_SESSIONS - 1
    warm_days = (
        int((days["trade_date"] - days["trade_date"].shift(lookback)).dt.days.max())
        if len(days) > lookback
        else 0
    )
    for year, calendar in days.groupby(days["trade_date"].dt.year):
        first, last = int(calendar.index[0]), int(calendar.index[-1])
        strikes = _year_strikes(
            con,
            days.iloc[max(0, first - lookback) : last + 1],
            first,
            warm_days,
            min_days=min_days,
            max_days=max_days,
        )
        yield int(year), calendar, strikes


def _exercise_summary(audit: pd.DataFrame) -> pd.DataFrame:
    return audit.groupby(pd.to_datetime(audit["trade_date"]).dt.year.rename("year")).agg(
        puts=("premium_fraction", "size"),
        iv_changes=("iv_change_vol_points", "count"),
        p95_iv_change_vol_points=("iv_change_vol_points", lambda x: x.quantile(0.95)),
    )


def _write_partitions(
    con: duckdb.DuckDBPyConnection, days: pd.DataFrame, panel: Path, min_days: int, max_days: int
) -> pd.DataFrame:
    audits, summaries = [], []
    for year, calendar, strikes in _strike_batches(con, days, min_days, max_days):
        expiries = expiry_panel(strikes)
        month_ends = calendar.loc[calendar["is_month_end"], "trade_date"].dt.date
        audits.append(early_exercise_audit(strikes.loc[strikes["trade_date"].isin(month_ends)]))
        _write_year(strikes, panel, "strikes", year)
        _write_year(expiries, panel, "expiries", year)
        summaries.append(expiries)
        print(
            f"{year}  {len(calendar):,} sessions  {len(expiries):,} option expiries",
            file=sys.stderr,
            flush=True,
        )
    exercise = _exercise_summary(pd.concat(audits, ignore_index=True))
    if exercise.empty:
        print("No American puts entered a valid month-end expiry fit.", file=sys.stderr)
    else:
        print(exercise.to_string(), file=sys.stderr)
        exceeds = exercise["p95_iv_change_vol_points"].gt(IV_SHIFT_LIMIT_VOL_POINTS).sum()
        print(
            f"Years with P95 IV reduction above {IV_SHIFT_LIMIT_VOL_POINTS:g} vol points: {exceeds}",
            file=sys.stderr,
        )
    return pd.concat(summaries, ignore_index=True)


def _session_panel(days: pd.DataFrame, expiries: pd.DataFrame) -> pd.DataFrame:
    counts = expiries.groupby("trade_date").agg(
        option_expiries=("ljv", "size"),
        valid_ljv_expiries=("ljv", "count"),
        expiries_too_few_tail_strikes=("too_few_tail_strikes", "sum"),
    )
    days = days.assign(
        trade_date=lambda d: d["trade_date"].dt.date,
        effr_observation_date=lambda d: d["effr_observation_date"].dt.date,
    ).join(counts, on="trade_date")
    days = days.assign(**{col: days[col].fillna(0).astype(int) for col in counts.columns})
    return days.assign(
        no_option_expiries=days["option_expiries"].eq(0),
        no_valid_ljv_expiry=days["valid_ljv_expiries"].eq(0),
    )


def build(
    data: Path, destination: Path, *, min_days: int = MIN_DAYS, max_days: int = MAX_DAYS
) -> None:
    """Publish a new local panel from American ES settlements available at each cutoff.

    Args:
        data: Read-only v1 GLBX archive and EFFR inputs.
        destination: New local panel directory, published atomically.
        min_days: Inclusive minimum tenor in calendar days.
        max_days: Inclusive maximum tenor in calendar days.
    """
    if not 1 <= min_days <= max_days:
        raise ValueError("expected 1 <= min_days <= max_days")
    destination = destination.resolve()
    if destination.exists():
        raise FileExistsError(f"build destination already exists: {destination}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with (
        TemporaryDirectory(prefix=".es-option-tail-", dir=destination.parent) as staging,
        store.connect(data=data) as con,
    ):
        panel = Path(staging) / "panel"
        panel.mkdir()
        con.execute(f"SET temp_directory = {sql_string_literal(Path(staging) / 'spill')}")
        con.execute("SET threads = 4")
        con.execute("SET memory_limit = '2GB'")
        days = _load_inputs(con, data)
        definitions = utc_frame(con.execute("SELECT * FROM option_definitions").df()).assign(
            expiry_date=lambda d: d["expiry_date"].dt.date
        )
        _write_table(definitions, panel / "instruments.parquet")
        expiries = _write_partitions(con, days, panel, min_days, max_days)
        sessions = _session_panel(days, expiries)
        _write_table(sessions, panel / "sessions.parquet")
        monthly = monthly_panel(sessions, expiries)
        _write_table(monthly, panel / "monthly.parquet")
        panel.rename(destination)
        print(
            f"ES option tail ({min_days}-{max_days} calendar days)  {len(monthly):,} month ends  "
            f"{monthly['ljv_30d'].count():,} valid LJV  "
            f"{monthly['atm_iv_30d_ann'].count():,} valid ATM IV  "
            f"{monthly['put25_skew_30d_iv_ann'].count():,} valid 25-delta put skew"
        )


def main() -> None:
    """Parse local input and output paths for the ES option panel."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data", type=Path, default=DATA_DIR, help="archive with norm/v1, ref/v1 and EFFR"
    )
    parser.add_argument(
        "--output", type=Path, help="new panel directory, default <data>/features/v1/es_option_tail"
    )
    parser.add_argument("--min-days", type=int, default=MIN_DAYS, help="minimum calendar tenor")
    parser.add_argument("--max-days", type=int, default=MAX_DAYS, help="maximum calendar tenor")
    args = parser.parse_args()
    build(
        args.data, args.output or args.data / PANEL, min_days=args.min_days, max_days=args.max_days
    )


if __name__ == "__main__":
    main()
