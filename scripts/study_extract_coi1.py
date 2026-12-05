#!/usr/bin/env python3
"""Build COI-1 inputs from CARRY-1, CFTC reports and normalized CME data.

Usage: uv run --locked python scripts/study_extract_coi1.py [--data-dir PATH] [--output-dir PATH]

The default destination is <data-dir>/studies/coi1. Use a fresh destination for each build.
"""

import argparse
import json
import shutil
import tomllib
from datetime import date, datetime, time, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd
from pandas.tseries.holiday import GoodFriday, USFederalHolidayCalendar

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import sql_string_literal
from ustalpha.data.frames import utc_frame
from ustalpha.data.reference import OPEN_INTEREST, SETTLE
from ustalpha.studies.coi1 import NAME

NY = "America/New_York"
FIRST_MONTH = date(1990, 1, 1)
COT_LOOKBACK = date(1989, 1, 1)
COT_PATH = Path("cftc/cot_legacy_futures.csv")
CFTC = "https://www.cftc.gov/MarketReports/CommitmentsofTraders"
CFTC_ARCHIVE = f"{CFTC}/HistoricalCompressed/index.htm"
CFTC_SCHEDULE = f"{CFTC}/ReleaseSchedule/index.htm"
CFTC_NOTICES = f"{CFTC}/HistoricalSpecialAnnouncements/index.htm"

NYMEX = "NEW YORK MERCANTILE EXCHANGE"
COMEX = "COMMODITY EXCHANGE INC"
CBOT = "CHICAGO BOARD OF TRADE"
CME = "CHICAGO MERCANTILE EXCHANGE"
KCBT = "KANSAS CITY BOARD OF TRADE"

# CFTC Legacy Futures Only archive and the February 2022 rename notice, checked 2026-12-04.
# Each entry gives the code, accepted contract names, and venue. Names are normalized below.
MARKETS = {
    "CL": ("067651", r"CRUDE OIL LIGHT SWEET|WTI PHYSICAL", NYMEX),
    "HO": (
        "022651",
        r"NO 2 HEATING OIL N Y HARBOR|2 HEATING OIL NY HARBOR ULSD|NY HARBOR (?:ULSD|USLD)",
        NYMEX,
    ),
    "RB": ("111659", r"GASOLINE BLENDSTOCK RBOB|GASOLINE RBOB", NYMEX),
    "NG": ("023651", r"NATURAL GAS|NAT GAS NYME", NYMEX),
    "GC": ("088691", r"GOLD", COMEX),
    "SI": ("084691", r"SILVER", COMEX),
    "HG": ("085692", r"COPPER GRADE 1|COPPER 1", COMEX),
    "PL": ("076651", r"PLATINUM", NYMEX),
    "PA": ("075651", r"PALLADIUM", NYMEX),
    "ZC": ("002602", r"CORN", CBOT),
    "ZS": ("005602", r"SOYBEANS", CBOT),
    "ZW": ("001602", r"WHEAT|WHEAT SRW", CBOT),
    "KE": ("001612", r"WHEAT|WHEAT HRW", f"{KCBT}|{CBOT}"),
    "ZL": ("007601", r"SOYBEAN OIL", CBOT),
    "ZM": ("026603", r"SOYBEAN MEAL", CBOT),
    "ZO": ("004603", r"OATS", CBOT),
    "LE": ("057642", r"LIVE CATTLE", CME),
    "HE": ("054642", r"LEAN HOGS", CME),
    "GF": ("061641", r"FEEDER CATTLE", CME),
    "ZT": ("042601", r"2 YEAR U S TREASURY NOTES|UST 2Y NOTE", CBOT),
    "ZF": ("044601", r"5 YEAR U S TREASURY NOTES|UST 5Y NOTE", CBOT),
    "ZN": (
        "043602",
        r"10 YEAR U S TREASURY NOTES|6 5 10 YEAR U S TREASURY NOTE|UST 10Y NOTE",
        CBOT,
    ),
    "ZB": ("020601", r"LONG TERM U S TREASURY BONDS|U S TREASURY BONDS|UST BOND", CBOT),
    "UB": ("020604", r"LONG TERM U S TREASURY BONDS|ULTRA U S TREASURY BONDS|ULTRA UST BOND", CBOT),
}
ROOTS = tuple(MARKETS)
COMMODITIES = ROOTS[:-5]
# These legacy codes end 1997-12-30 and the identically named successor markets start 1998-01-06.
# The old figures are in 1,000-bushel units; each of these contracts is 5,000 bushels.
GRAIN_PREDECESSORS = {
    "ZC": "002601",
    "ZS": "005601",
    "ZW": "001601",
    "KE": "001611",
    "ZO": "004601",
}
GRAIN_CHANGE = pd.Timestamp("1998-01-01")

# Historical CFTC rules and Briese, Appendix B (contemporaneous release log). See the data report.
MIDMONTH_START = date(1990, 11, 1)
BIWEEKLY_START = date(1992, 10, 6)
BIWEEKLY_FRIDAY = date(1992, 10, 16)
WEEKLY_START = date(2000, 10, 9)
# Dates in CFTC special notices and the 2018-19 catch-up schedule (release 7864-19).
# Use the stated normal-service date for the unresolved 2013 catch-up days (release 6745-13).
RELEASE_DATES = {
    "2008-12-22": "2008-12-29",
    "2013-10-01": "2013-10-25",
    "2013-10-08": "2013-11-08",
    "2013-10-15": "2013-11-08",
    "2013-10-22": "2013-11-08",
    "2013-10-29": "2013-11-08",
    "2014-07-01": "2014-07-04",
    "2014-12-23": "2014-12-30",
    "2015-06-30": "2015-07-06",
    "2018-12-24": "2019-02-01",
    "2018-12-31": "2019-02-05",
    "2019-01-08": "2019-02-08",
    "2019-01-15": "2019-02-12",
    "2019-01-22": "2019-02-15",
    "2019-01-29": "2019-02-19",
    "2019-02-05": "2019-02-22",
    "2019-02-12": "2019-02-26",
    "2019-02-19": "2019-03-01",
    "2019-02-26": "2019-03-05",
    "2020-12-21": "2020-12-28",
    "2021-06-15": "2021-06-21",
}
FEDERAL_CLOSURES = ["1994-04-27", "2004-06-11", "2007-01-02", "2018-12-05"]


def month_end_decisions(sessions: pd.Series, cme_start: date, cutoff: date) -> pd.DataFrame:
    """15:00 ET decisions in UTC on the last session of each month, before the cutoff."""
    historical = pd.date_range(FIRST_MONTH, cme_start - timedelta(days=1), freq="B")
    historical = historical.difference(GoodFriday.dates(FIRST_MONTH, cme_start))
    observed = pd.DatetimeIndex(sessions)
    observed = observed[(observed >= pd.Timestamp(cme_start)) & (observed.day_of_week < 5)]
    dates = historical.union(observed)
    dates = dates[(dates < pd.Timestamp(cutoff)) & (dates >= pd.Timestamp(FIRST_MONTH))]
    ends = dates[~dates.to_period("M").duplicated(keep="last")]
    decisions = (ends + pd.Timedelta(hours=15)).tz_localize(NY).tz_convert("UTC")
    return pd.DataFrame({"decision_date": ends.date, "decision_time": decisions})


def _release_day(report: date, business: pd.offsets.CustomBusinessDay) -> date | None:
    if report.isoformat() in RELEASE_DATES:
        return date.fromisoformat(RELEASE_DATES[report.isoformat()])
    if report < MIDMONTH_START:
        if report.day < 20:  # Unpublished mid-month backfill in this archive era.
            return None
        next_month = pd.Timestamp(report) + pd.offsets.MonthBegin()
        return business.rollforward(next_month + pd.Timedelta(days=10)).date()
    if report < BIWEEKLY_START:
        return (pd.Timestamp(report) + 6 * business).date()
    # When Monday is the as-of date, processing is still on the usual Tuesday-to-Friday clock.
    tuesday = report + timedelta(days=1 - report.weekday())
    if report < WEEKLY_START:
        friday = tuesday + timedelta(days=3)
        if (friday - BIWEEKLY_FRIDAY).days % 14:
            friday += timedelta(days=7)
        tuesday = friday - timedelta(days=3)
    return (pd.Timestamp(max(report, tuesday)) + 3 * business).date()


def _release_calendar(reports: pd.DataFrame) -> pd.DataFrame:
    business = pd.offsets.CustomBusinessDay(
        calendar=USFederalHolidayCalendar(), holidays=FEDERAL_CLOSURES
    )
    issues = reports[["report_date"]].drop_duplicates(ignore_index=True)
    dates = issues["report_date"].dt.date.map(lambda day: _release_day(day, business))
    releases = (pd.to_datetime(dates) + pd.Timedelta(hours=15, minutes=30)).dt.tz_localize(NY)
    # A supplied CFTC schedule takes precedence. Date-only entries use the standard time.
    for column in ("release_date", "release_time"):
        if column in reports:
            schedule = reports[["report_date", column]].dropna().drop_duplicates()
            supplied = schedule[column].map(_scheduled_timestamp)
            releases = (
                issues["report_date"]
                .map(pd.Series(supplied.array, index=schedule["report_date"]))
                .combine_first(releases)
            )
    return issues.assign(release_time=pd.to_datetime(releases, utc=True)).dropna()


def _scheduled_timestamp(value: str) -> pd.Timestamp:
    if len(value) == 10:
        return pd.Timestamp(datetime.combine(date.fromisoformat(value), time(15, 30)), tz=NY)
    ts = pd.Timestamp(value)
    if ts.tzinfo is None:
        msg = "CFTC schedule timestamps must carry an offset or be ISO dates"
        raise ValueError(msg)
    return ts.tz_convert(NY)


def read_cot(path: Path) -> pd.DataFrame:
    """Read the local archive, preserving leading code zeros and hashes inside market names."""
    with path.open() as stream:
        skip = int(stream.readline().startswith("#"))
    return pd.read_csv(path, skiprows=skip, dtype={"code": "str", "open_interest": "Int64"})


def monthly_oi(reports: pd.DataFrame, decisions: pd.DataFrame, cutoff: date) -> pd.DataFrame:
    """Join each 15:00 ET decision to the last public CFTC issue strictly before it."""
    dated = reports.assign(report_date=pd.to_datetime(reports["report_date"], format="%Y-%m-%d"))
    dated = dated.loc[
        dated["report_date"].ge(pd.Timestamp(COT_LOOKBACK))
        & dated["report_date"].lt(pd.Timestamp(cutoff))
    ]
    if dated.empty:
        msg = "No CFTC reports dated before the cutoff"
        raise ValueError(msg)
    issues = _release_calendar(dated).sort_values(["release_time", "report_date"])
    releases = pd.merge_asof(
        decisions.loc[decisions["decision_date"] < cutoff].sort_values("decision_time"),
        issues,
        left_on="decision_time",
        right_on="release_time",
        allow_exact_matches=False,
    )
    contracts = _verified_markets(dated)
    grid = releases.merge(pd.DataFrame({"root": ROOTS}), how="cross")
    table = grid.merge(contracts, how="left", on=["report_date", "root"], validate="many_to_one")
    return table.assign(report_date=table["report_date"].dt.date).sort_values(
        ["decision_time", "root"], ignore_index=True
    )


def _verified_markets(reports: pd.DataFrame) -> pd.DataFrame:
    by_code = {code: (root, names, exchange) for root, (code, names, exchange) in MARKETS.items()}
    by_code.update({code: by_code[MARKETS[root][0]] for root, code in GRAIN_PREDECESSORS.items()})
    table = reports.loc[
        reports["code"].isin(by_code), ["report_date", "market", "code", "open_interest"]
    ].copy()
    names = table["market"].str.upper().str.replace(r"[^A-Z0-9]+", " ", regex=True).str.strip()
    for code, (_, contract, exchange) in by_code.items():
        if (
            not names.loc[table["code"].eq(code)]
            .str.fullmatch(rf"(?:{contract}) (?:{exchange})", na=False)
            .all()
        ):
            msg = f"Unexpected market name for CFTC code {code}"
            raise ValueError(msg)
    converted = table["code"].isin(GRAIN_PREDECESSORS.values())
    if (converted & table["report_date"].ge(GRAIN_CHANGE)).any():
        msg = "CFTC grain predecessor appears after the 1998 code change"
        raise ValueError(msg)
    if not table.loc[converted, "open_interest"].mod(5).eq(0).all():
        msg = "Pre-1998 grain OI is not divisible by five thousand-bushel units"
        raise ValueError(msg)
    table.loc[converted, "open_interest"] = table.loc[converted, "open_interest"] // 5
    return table.drop(columns="market").assign(
        root=table["code"].map({code: info[0] for code, info in by_code.items()}),
        open_interest=table["open_interest"].astype("Int64"),
    )


def daily_oi(
    con: duckdb.DuckDBPyConnection, sessions: pd.Series, start: date, cutoff: date
) -> pd.DataFrame:
    """Sum normalized CME OI across outright expiries, available when the last input prints."""
    roots = ", ".join(map(sql_string_literal, ROOTS))
    # Like reference.DAILY_STATS_SQL: use explicit ts_ref when available and the last settled
    # date on older feeds. Keep the symbol in the key because numeric instrument IDs are reused.
    totals = utc_frame(
        con.execute(
            f"""
        WITH stats AS (
            SELECT root, instrument_id, symbol, ts_recv, CAST(ts_ref AS DATE) AS ref_date,
                   stat_type, quantity
            FROM norm_statistics
            WHERE root IN ({roots}) AND year BETWEEN year($start) AND year($end)
              AND update_action = 1 AND stat_type IN ({SETTLE}, {OPEN_INTEREST})
              AND regexp_full_match(symbol, root || '[FGHJKMNQUVXZ][0-9]{{1,2}}')
              AND (CAST(ts_ref AS DATE) BETWEEN $start AND $end - 1
                   OR (ts_ref IS NULL AND ts_recv < CAST($end AS TIMESTAMPTZ)))
        ), settle_clock AS (
            SELECT root, instrument_id, symbol, ref_date, min(ts_recv) AS first_at
            FROM stats WHERE stat_type = {SETTLE} AND ref_date IS NOT NULL GROUP BY ALL
        ), dated AS (
            SELECT s.root, s.instrument_id, s.symbol, s.ts_recv, s.quantity,
                   coalesce(s.ref_date, c.ref_date) AS trade_date
            FROM stats s ASOF LEFT JOIN settle_clock c ON s.root = c.root
                AND s.instrument_id = c.instrument_id AND s.symbol = c.symbol AND s.ts_recv >= c.first_at
            WHERE s.stat_type = {OPEN_INTEREST} AND s.quantity IS NOT NULL AND s.quantity >= 0
        ), expiry_oi AS (
            SELECT root, trade_date, symbol, arg_max(quantity, ts_recv) AS expiry_oi,
                   max(ts_recv) AS open_interest_at
            FROM dated WHERE trade_date >= $start AND trade_date < $end
                AND isodow(trade_date) BETWEEN 1 AND 5
            GROUP BY root, trade_date, symbol
        )
        SELECT root, trade_date, CAST(sum(expiry_oi) AS BIGINT) AS open_interest,
               max(open_interest_at) AS available_at, count(*) AS n_expiries
        FROM expiry_oi GROUP BY root, trade_date
        HAVING max(open_interest_at) < CAST($end AS TIMESTAMPTZ)
        """,
            {"start": start, "end": cutoff},
        ).df()
    )
    dates = pd.to_datetime(sessions)
    dates = dates.loc[
        dates.ge(pd.Timestamp(start)) & dates.lt(pd.Timestamp(cutoff)) & dates.dt.day_of_week.lt(5)
    ]
    trade_dates = pd.Index(dates.dt.date).union(pd.Index(totals["trade_date"]), sort=True).unique()
    grid = pd.MultiIndex.from_product([ROOTS, trade_dates], names=["root", "trade_date"]).to_frame(
        index=False
    )
    table = grid.merge(totals, how="left", on=["root", "trade_date"], validate="one_to_one")
    return table.assign(
        open_interest=table["open_interest"].astype("Int64"),
        n_expiries=table["n_expiries"].fillna(0).astype("int64"),
    )


def month_end_marks(
    con: duckdb.DuckDBPyConnection, decisions: pd.DataFrame, start: date, cutoff: date
) -> pd.DataFrame:
    """Commodity front prices in points from the last bar ending at or before 15:00 ET."""
    roots = ", ".join(map(sql_string_literal, COMMODITIES))
    con.register("coi_decisions", decisions)
    table = utc_frame(
        con.execute(
            f"""
        WITH grid AS (
            SELECT d.decision_date, d.decision_time, unnest([{roots}]) AS root
            FROM coi_decisions d WHERE d.decision_date >= $start AND d.decision_date < $end
        ), fronts AS (
            SELECT d.*, f.front_id, f.front_symbol AS symbol
            FROM grid d LEFT JOIN rolls f ON f.root = d.root AND f.session_date = d.decision_date
        ), marks AS (
            SELECT f.root, f.decision_date, f.decision_time, f.symbol,
                   arg_max(b.close, b.ts_event) AS close, max(b.ts_event) AS mark_ts
            FROM fronts f LEFT JOIN norm_ohlcv_1m b ON b.root = f.root
                AND b.session_date = f.decision_date AND b.instrument_id = f.front_id
                AND b.symbol = f.symbol AND b.close IS NOT NULL AND b.root IN ({roots})
                AND b.year BETWEEN year($start) AND year($end - 1)
                AND b.ts_event >= f.decision_time - INTERVAL 1 HOUR
                AND b.ts_event <= f.decision_time - INTERVAL 1 MINUTE
            GROUP BY ALL
        )
        SELECT *, coalesce(mark_ts < decision_time - INTERVAL 1 MINUTE, false) AS used_fallback
        FROM marks ORDER BY decision_time, root
        """,
            {"start": start, "end": cutoff},
        ).df()
    )
    return table.assign(decision_date=pd.to_datetime(table["decision_date"]).dt.date)


def build_extract(data: Path, output: Path) -> dict[str, object]:
    """Write a fresh COI-1 extract and return the manifest metadata."""
    if output.exists() or output.is_symlink():
        msg = f"Extract already exists: {output}"
        raise FileExistsError(msg)
    windows = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())[NAME]
    start, cutoff = map(date.fromisoformat, (windows["development"][0], windows["holdout"][0]))
    carry = data / "studies" / "carry1"
    source = json.loads((carry / "MANIFEST.json").read_text())
    if source["study"] != "CARRY-1" or source["span"] != [start.isoformat(), cutoff.isoformat()]:
        msg = (
            "COI-1 requires the CARRY-1 extract with matching development start and holdout cutoff"
        )
        raise ValueError(msg)
    sessions = pd.read_parquet(carry / "sessions.parquet", columns=["session_date"])["session_date"]
    decisions = month_end_decisions(sessions, start, cutoff)
    with store.connect(data) as con:
        tables = {
            "cot/monthly_oi": monthly_oi(read_cot(data / COT_PATH), decisions, cutoff),
            "cme/daily_oi": daily_oi(con, sessions, start, cutoff),
            "cme/month_end_marks": month_end_marks(con, decisions, start, cutoff),
        }
    manifest = {
        **source,
        "study": "COI-1",
        "windows": windows,
        "source_extract": "carry1",
        "sources": {
            "cot": str(COT_PATH),
            "statistics": "norm/v1/statistics",
            "marks": "norm/v1/ohlcv-1m",
            "fronts": "ref/v1/rolls_volume.parquet",
        },
        "cot_codes": {root: spec[0] for root, spec in MARKETS.items()},
        "cot_predecessors": GRAIN_PREDECESSORS,
        "cot_predecessor_oi_divisor": 5,
        "cot_release_sources": [CFTC_ARCHIVE, CFTC_SCHEDULE, CFTC_NOTICES],
        "cme_oi_roots": ROOTS,
        "commodity_mark_roots": COMMODITIES,
        "spans": {
            name: [str(table[col].min()), str(table[col].max())]
            for (name, table), col in zip(
                tables.items(), ("decision_date", "trade_date", "decision_date"), strict=True
            )
        },
        "counts": {**source["counts"], **{name: len(table) for name, table in tables.items()}},
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=f".{output.name}-", dir=output.parent) as temp:
        staged = Path(temp) / output.name
        shutil.copytree(carry, staged)
        for name, table in tables.items():
            dest = staged / f"{name}.parquet"
            dest.parent.mkdir(exist_ok=True)
            table.to_parquet(dest, index=False)
        (staged / "MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n")
        staged.rename(output)
    return manifest


def main() -> None:
    """Parse local paths and build the extract."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    output = args.output_dir or args.data_dir / "studies" / NAME
    build_extract(args.data_dir, output)
    print(f"Wrote COI-1 extract to {output}")


if __name__ == "__main__":
    main()
