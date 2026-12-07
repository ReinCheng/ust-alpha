"""Build the daily swap and spread panels from the existing read-only data store."""

import argparse
import hashlib
import json
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory

import duckdb
import pandas as pd

from ustalpha.data import gsw, store, swaps
from ustalpha.data._duckdb import sql_string_literal

_FIRST_DAY = date(2010, 6, 7)
_ERIS = dict(
    zip(
        ("YIA", "YIT", "YIC", "YID", "YIW", "YIB", "YIY", "YII", "YIL", "YIO", "YIE"),
        (1, 2, 3, 4, 5, 7, 10, 12, 15, 20, 30),
        strict=True,
    )
)
_ERIS_CROSS = ("EAT", "EIC", "ETC", "ETW", "EID", "ECW", "EDW", "EIB", "EIY", "EBY")
_MAC = ("T1S", "F1S", "S1S", "N1S", "E1S", "B1S")
# CME delivery-grade short ends, in months. These are synthetic bonds.
# https://www.cmegroup.com/articles/2024/calculating-us-treasury-futures-conversion-factors.html
_DELIVERY = {
    "ZT": (2, 21),
    "Z3N": (3, 33),
    "ZF": (5, 50),
    "ZN": (7, 78),
    "TN": (10, 113),
}
_YIELD = {"2YY": 2, "5YY": 5, "10Y": 10}
# CME launch trade dates for the modern contracts. Earlier records can reuse a root.
# https://www.cmegroup.com/tools-information/lookups/advisories/ser/SER-7551.pdf
# https://www.cmegroup.com/notices/electronic-trading/2021/08/20210809.html
_TN_LAUNCH = date(2016, 1, 11)
_YIELD_LAUNCH = date(2021, 8, 16)
_LISTED = ("ETU", "EWV", "EBN", "EYT")
_INVENTORY = ("GE", "SR3", *_ERIS, *_LISTED, *_ERIS_CROSS, *_MAC)
_ROOTS = (*_INVENTORY, *_DELIVERY, *_YIELD)
_INSTRUMENT = ["root", "instrument_id", "symbol"]
_KEYS = ["date", "mark", "tenor_years"]
_ANALYTICS = [
    "coupon_bp",
    "past_payments_px",
    "alignment_interest_px",
    "unpaid_accrual_px",
    "pv01_usd",
]


@dataclass(frozen=True, slots=True, kw_only=True)
class Build:
    start: date
    end: date
    output: Path
    data: Path = store.DATA
    eris_analytics: Path | None = None


def _view_names(con: duckdb.DuckDBPyConnection) -> set[str]:
    return {str(row[0]) for row in con.execute("SHOW TABLES").fetchall()}


def _load_daily_bars(con: duckdb.DuckDBPyConnection, lo: date, hi: date) -> None:
    # ALL_SYMBOLS daily files can lack symbol mappings. Recover only identities
    # with one dated definition across the whole catalogue for that UTC day.
    con.execute(
        """
        CREATE TEMP TABLE daily_bars AS
        WITH known AS (
            SELECT b.root, b.instrument_id, b.symbol, b.ts_event, b.ts_event::DATE AS date
            FROM norm_ohlcv_1d b SEMI JOIN contracts USING (root, instrument_id, symbol)
            WHERE b.root IN (SELECT unnest($roots)) AND b.ts_event >= $lo AND b.ts_event < $hi
              AND b.volume > 0
        ), unknown AS (
            SELECT DISTINCT instrument_id, ts_event, ts_event::DATE AS date
            FROM norm_ohlcv_1d
            WHERE root = '_unknown' AND symbol IS NULL AND volume > 0
              AND ts_event >= $lo AND ts_event < $hi
              AND instrument_id IN (
                  SELECT instrument_id FROM contracts WHERE root IN (SELECT unnest($roots))
              )
        ), dated AS (
            SELECT i.root, b.instrument_id, i.raw_symbol AS symbol, b.ts_event, b.date
            FROM unknown b JOIN instruments i USING (instrument_id)
            WHERE b.date BETWEEN i.first_seen::DATE AND i.last_seen::DATE
            QUALIFY count(*) OVER (PARTITION BY b.instrument_id, b.ts_event) = 1
        ), remapped AS (
            SELECT d.* FROM dated d SEMI JOIN contracts USING (root, instrument_id, symbol)
            WHERE d.root IN (SELECT unnest($roots))
        ), bars AS (
            SELECT *, FALSE AS remapped FROM known
            UNION ALL
            SELECT *, TRUE AS remapped FROM remapped ANTI JOIN known USING (root, instrument_id,
                                                                          symbol, ts_event)
        )
        SELECT root, instrument_id, symbol, date, count(DISTINCT ts_event) AS bars_1d,
               count(DISTINCT ts_event) FILTER (WHERE remapped) AS bars_1d_remapped
        FROM bars GROUP BY ALL
        """,
        {"lo": lo, "hi": hi, "roots": _INVENTORY},
    )


def _load_prices(con: duckdb.DuckDBPyConnection, request: Build) -> None:
    """Materialize narrow per-contract daily inputs once for all comparisons."""
    required = {"instruments", "norm_definition", "norm_ohlcv_1m", "daily_stats"}
    views = _view_names(con)
    if missing := required - views:
        msg = f"Run the existing data normalization and reference build first. Missing {sorted(missing)}"
        raise ValueError(msg)
    lo = max(_FIRST_DAY, request.start - timedelta(days=8))
    bounds = {"lo": lo, "hi": request.end}
    con.execute(
        """
        CREATE TEMP TABLE contracts AS
        SELECT root, instrument_id, raw_symbol AS symbol, instrument_class,
               timezone('UTC', expiration::TIMESTAMP) AS expiration,
               timezone('UTC', first_seen::TIMESTAMP) AS first_seen,
               timezone('UTC', last_seen::TIMESTAMP) AS last_seen
        FROM instruments
        WHERE root IN (SELECT unnest($roots)) AND instrument_class IN ('F', 'S')
          AND NOT starts_with(raw_symbol, 'UD:')
    """,
        {"roots": _ROOTS},
    )
    con.execute(
        """
        CREATE TEMP TABLE minute_daily AS
        WITH bars AS (
            SELECT b.root, b.instrument_id, b.symbol, b.session_date AS date,
                   b.ts_event, b.close, b.volume,
                   CAST(timezone('America/New_York', b.ts_event) AS TIME)
                       BETWEEN TIME '14:00:00' AND TIME '14:59:00' AS in_mark
            FROM norm_ohlcv_1m b SEMI JOIN contracts USING (root, instrument_id, symbol)
            WHERE b.root IN (SELECT unnest($roots)) AND b.session_date >= $lo
              AND b.session_date < $hi AND b.volume > 0
        )
        SELECT root, instrument_id, symbol, date, count(DISTINCT ts_event) AS bars_1m,
               min(ts_event) + INTERVAL 1 MINUTE AS first_trade_at,
               arg_max(close, (ts_event, volume, close)) FILTER (WHERE in_mark) AS price_px,
               max(ts_event) FILTER (WHERE in_mark) + INTERVAL 1 MINUTE AS price_at
        FROM bars GROUP BY ALL
    """,
        {**bounds, "roots": _ROOTS},
    )
    if "norm_ohlcv_1d" in views:
        _load_daily_bars(con, lo, request.end)
    else:
        con.execute("""
            CREATE TEMP TABLE daily_bars AS
            SELECT root, instrument_id, symbol, date, bars_1m AS bars_1d,
                   bars_1m AS bars_1d_remapped
            FROM minute_daily LIMIT 0
        """)
    con.execute(
        """
        CREATE TEMP TABLE statistics AS
        SELECT root, instrument_id, symbol, trade_date AS date,
               settle_px, settle_at, settle_final, settle_flags, open_interest, open_interest_at,
               oi_date_inferred, cleared_volume, cleared_volume_at
        FROM daily_stats SEMI JOIN contracts USING (root, instrument_id, symbol)
        WHERE root IN (SELECT unnest($roots)) AND trade_date >= $lo AND trade_date < $hi
    """,
        {**bounds, "roots": _ROOTS},
    )
    con.execute("""
        CREATE TEMP TABLE prices AS
        SELECT root, instrument_id, symbol, date, price_px, price_at, first_trade_at,
               timezone('America/New_York', date + TIME '15:00:00') AS available_at,
               '15:00' AS mark, NULL::BOOLEAN AS settle_final
        FROM minute_daily WHERE isfinite(price_px)
        UNION ALL
        SELECT root, instrument_id, symbol, date, settle_px, settle_at, first_trade_at,
               settle_at, 'settlement', settle_final
        FROM statistics LEFT JOIN minute_daily USING (root, instrument_id, symbol, date)
        WHERE isfinite(settle_px) AND settle_at IS NOT NULL AND settle_at >= date
    """)


def _strip_quotes(con: duckdb.DuckDBPyConnection, request: Build) -> pd.DataFrame:
    # Expiration can be shortened for the GE conversion, and SR3 expires at the
    # *end* of the accrual quarter. Use the listing's maturity year/month instead.
    rows = con.execute(
        """
        WITH quarterly AS (
            SELECT root, instrument_id, raw_symbol AS symbol, maturity_year, maturity_month,
                   min(ts_recv) AS defined_at
            FROM norm_definition
            WHERE root IN ('GE', 'SR3') AND instrument_class = 'F'
              AND maturity_month IN (3, 6, 9, 12)
              AND maturity_year BETWEEN 2010 AND 2050
            GROUP BY ALL
        ), oi AS (
            SELECT root, instrument_id, symbol, date AS oi_date, open_interest, open_interest_at,
                   greatest(open_interest_at, date + INTERVAL 1 DAY) AS oi_cutoff
            FROM statistics WHERE open_interest IS NOT NULL AND open_interest_at IS NOT NULL
              AND root IN ('GE', 'SR3')
        )
        SELECT p.date, p.root, p.mark, p.symbol, p.price_px, p.available_at,
               q.maturity_year, q.maturity_month, oi.open_interest
        FROM prices p JOIN quarterly q USING (root, instrument_id, symbol)
        ASOF LEFT JOIN oi ON p.root = oi.root AND p.instrument_id = oi.instrument_id
          AND p.symbol = oi.symbol AND oi.oi_cutoff <= least(
              p.available_at, timezone('America/New_York', p.date + TIME '15:00:00'))
        WHERE p.date >= $lo AND p.date < $hi AND q.defined_at <= p.available_at
          AND p.date - oi.oi_date <= 7
        QUALIFY row_number() OVER (
            PARTITION BY p.date, p.root, p.mark, q.maturity_year, q.maturity_month
            ORDER BY oi.open_interest DESC, p.price_at DESC, p.instrument_id, p.symbol
        ) = 1
    """,
        {"lo": request.start, "hi": request.end},
    ).df()
    return rows.assign(
        imm_start=[
            swaps.imm_date(year, month)
            for year, month in zip(rows["maturity_year"], rows["maturity_month"], strict=True)
        ],
        available_at=pd.to_datetime(rows["available_at"], utc=True),
    )


def _delivery_bp(rows: pd.DataFrame, root_column: str, price_column: str) -> pd.Series:
    result = pd.Series(float("nan"), index=rows.index)
    for root, (_, term_months) in _DELIVERY.items():
        match = rows[root_column].eq(root)
        result.loc[match] = swaps.treasury_delivery_proxy_bp(
            rows.loc[match, price_column], term_months
        )
    return result


def _treasury(con: duckdb.DuckDBPyConnection) -> pd.DataFrame:
    # Yield settlements can be carried on untraded contracts. Use the nearest
    # monthly fixing with a same-session trade known by the mark.
    columns = """
        p.date, p.mark, p.root AS treasury_root, p.symbol AS treasury_symbol,
        p.price_px, p.available_at AS treasury_available_at, p.settle_final AS treasury_final
    """
    direct = con.execute(
        f"""
        SELECT {columns}, 'cme_yield_future' AS treasury_source
        FROM prices p JOIN contracts c USING (root, instrument_id, symbol)
        WHERE p.root IN (SELECT unnest(?)) AND c.instrument_class = 'F'
          AND p.date >= ? AND c.first_seen <= p.available_at
          AND p.first_trade_at <= least(p.available_at, c.expiration)
          AND p.date <= timezone('America/New_York', c.expiration)::DATE
          AND (p.mark = 'settlement' OR c.expiration >= p.available_at)
        QUALIFY row_number() OVER (
            PARTITION BY p.root, p.date, p.mark ORDER BY c.expiration, p.instrument_id
        ) = 1
    """,
        [list(_YIELD), _YIELD_LAUNCH],
    ).df()
    deliverable_sql = f"""
        SELECT {columns}, 'cme_delivery_proxy' AS treasury_source
        FROM prices p JOIN rolls r
          ON p.date = r.session_date AND p.root = r.root
          AND p.instrument_id = r.front_id AND p.symbol = r.front_symbol
        WHERE p.root IN (SELECT unnest(?)) AND (p.root <> 'TN' OR p.date >= ?)
    """
    if "rolls" not in _view_names(con):
        msg = "Missing Treasury rolls. Run the existing reference build first."
        raise ValueError(msg)
    deliverable = con.execute(deliverable_sql, [list(_DELIVERY), _TN_LAUNCH]).df()
    result = pd.concat(
        [
            direct.assign(
                tenor_years=direct["treasury_root"].map(_YIELD),
                treasury_yield_bp=direct["price_px"] * 100,
            ),
            deliverable.assign(
                tenor_years=deliverable["treasury_root"].map(
                    {root: tenor for root, (tenor, _) in _DELIVERY.items()}
                ),
                treasury_yield_bp=_delivery_bp(deliverable, "treasury_root", "price_px"),
            ),
        ],
        ignore_index=True,
    ).drop(columns=["price_px"])
    result["date"] = pd.to_datetime(result["date"], utc=True)
    result["treasury_available_at"] = pd.to_datetime(result["treasury_available_at"], utc=True)
    return result


def _eris_trades(con: duckdb.DuckDBPyConnection, request: Build) -> pd.DataFrame:
    con.execute(
        """
        CREATE TEMP TABLE eris_contracts AS
        WITH listed_months AS (
            SELECT root, instrument_id, raw_symbol AS symbol, min(ts_recv) AS defined_at,
                   make_date(maturity_year, maturity_month, 15) AS midmonth
            FROM norm_definition
            WHERE root IN (SELECT unnest(?)) AND instrument_class = 'F'
              AND maturity_month IN (3, 6, 9, 12) AND maturity_year BETWEEN 2000 AND 2050
            GROUP BY ALL
        )
        SELECT *, (midmonth + ((10 - dayofweek(midmonth)) % 7)::INTEGER) AS imm_start
        FROM listed_months
    """,
        [[root for root, tenor in _ERIS.items() if tenor in swaps.TENORS]],
    )
    con.execute("""
        CREATE TEMP TABLE treasury_sessions AS
        SELECT date AS prev_date FROM minute_daily WHERE root = 'ZT'
        UNION
        SELECT date AS prev_date FROM statistics WHERE root = 'ZT' AND isfinite(settle_px)
    """)
    bounds = {"lo": request.start, "hi": request.end}
    # Package quotes are net change on day, not the difference in the levels.
    # Match the actual Eris and Treasury legs, including mismatched expiry months.
    listed = con.execute(
        """
        WITH legs AS (
            SELECT root, instrument_id, raw_symbol AS symbol, min(ts_recv) AS defined_at,
                max(leg_instrument_id) FILTER (WHERE leg_index = 0 AND leg_side = 'B') AS eris_id,
                max(leg_raw_symbol) FILTER (WHERE leg_index = 0 AND leg_side = 'B') AS eris_symbol,
                max(leg_instrument_id) FILTER (WHERE leg_index = 1 AND leg_side = 'A') AS treasury_id,
                max(leg_raw_symbol) FILTER (WHERE leg_index = 1 AND leg_side = 'A') AS treasury_symbol
            FROM norm_definition WHERE root IN (SELECT unnest($roots)) AND leg_count = 2
            GROUP BY ALL
            HAVING count(DISTINCT leg_instrument_id) = 2
        )
        SELECT s.date, s.root, s.symbol, s.mark, l.eris_symbol, e.root AS eris_root,
               d.prev_date, ep.settle_px AS prev_eris_px, ep.settle_at AS prev_eris_at, c.imm_start,
               l.treasury_symbol, t.root AS treasury_root, t.price_px AS treasury_px,
               tp.settle_px AS prev_treasury_px, tp.settle_at AS prev_treasury_at,
               s.price_px AS listed_px, e.price_px AS outright_eris_px,
               s.price_px + t.price_px - tp.settle_px + ep.settle_px AS listed_eris_px,
               greatest(s.available_at, e.available_at, t.available_at) AS market_available_at,
               date_diff('minute', least(s.price_at, e.price_at, t.price_at)::TIMESTAMPTZ,
                   greatest(s.price_at, e.price_at, t.price_at)::TIMESTAMPTZ) AS leg_mark_skew_minutes
        FROM prices s JOIN legs l USING (root, instrument_id, symbol)
        JOIN prices e ON e.date = s.date AND e.mark = s.mark
            AND e.symbol = l.eris_symbol AND e.instrument_id = l.eris_id
        JOIN prices t ON t.date = s.date AND t.mark = s.mark
            AND t.symbol = l.treasury_symbol AND t.instrument_id = l.treasury_id
        JOIN eris_contracts c ON c.root = e.root AND c.symbol = e.symbol
            AND c.instrument_id = e.instrument_id AND c.defined_at <= s.price_at
        ASOF JOIN treasury_sessions d ON s.date > d.prev_date
        JOIN statistics ep ON ep.root = e.root AND ep.date = d.prev_date
            AND ep.instrument_id = e.instrument_id AND ep.symbol = e.symbol
        JOIN statistics tp ON tp.root = t.root AND tp.date = d.prev_date
            AND tp.instrument_id = t.instrument_id AND tp.symbol = t.symbol
        WHERE s.mark = '15:00' AND l.defined_at <= s.price_at
          AND ep.settle_px > 0 AND tp.settle_px > 0
          AND ep.settle_at <= s.price_at AND tp.settle_at <= s.price_at
          AND s.date >= $lo AND s.date < $hi
    """,
        {**bounds, "roots": _LISTED},
    ).df()
    outright = con.execute(
        """
        SELECT p.date, p.root, p.symbol, p.mark, p.root AS eris_root, p.symbol AS eris_symbol,
               p.price_px AS outright_eris_px, p.available_at AS market_available_at,
               d.prev_date, ep.settle_px AS prev_eris_px, ep.settle_at AS prev_eris_at, c.imm_start
        FROM prices p JOIN eris_contracts c USING (root, instrument_id, symbol)
        ASOF LEFT JOIN treasury_sessions d ON p.date > d.prev_date
        LEFT JOIN statistics ep
          ON ep.root = p.root AND ep.instrument_id = p.instrument_id AND ep.symbol = p.symbol
          AND ep.date = d.prev_date AND ep.settle_at <= p.available_at AND ep.settle_px > 0
        WHERE p.first_trade_at <= p.available_at AND c.defined_at <= p.available_at
          AND p.price_px > 0 AND p.date < c.imm_start AND p.date >= $lo AND p.date < $hi
        QUALIFY row_number() OVER (
            PARTITION BY p.date, p.root, p.mark
            ORDER BY c.imm_start, p.price_at DESC, p.instrument_id
        ) = 1
    """,
        bounds,
    ).df()
    return pd.concat(
        [
            outright.assign(kind="outright"),
            listed.assign(kind="listed"),
        ],
        ignore_index=True,
    )


def _compare(
    trades: pd.DataFrame, curve: pd.DataFrame, spreads: pd.DataFrame, analytics: Path | None
) -> pd.DataFrame:
    trades = trades.assign(
        tenor_years=trades["eris_root"].map(_ERIS),
        date=pd.to_datetime(trades["date"], utc=True),
        imm_start=pd.to_datetime(trades["imm_start"], utc=True),
        prev_date=pd.to_datetime(trades["prev_date"], utc=True),
        market_available_at=pd.to_datetime(trades["market_available_at"], utc=True),
        prev_eris_at=pd.to_datetime(trades["prev_eris_at"], utc=True),
        prev_treasury_at=pd.to_datetime(trades["prev_treasury_at"], utc=True),
    )
    sofr = curve.loc[
        curve["benchmark"].eq("sofr"),
        [
            *_KEYS,
            "rate_bp",
            "annuity_years",
            "available_at",
            "strip_symbols",
        ],
    ]
    gsw_leg = spreads.loc[
        spreads["benchmark"].eq("sofr") & spreads["treasury_source"].eq("gsw"),
        [*_KEYS, "spread_bp", "treasury_yield_bp", "treasury_available_at"],
    ].rename(
        columns={
            "spread_bp": "strip_gsw_spread_bp",
            "treasury_yield_bp": "gsw_yield_bp",
            "treasury_available_at": "gsw_available_at",
        }
    )
    frame = trades.merge(sofr, on=_KEYS, how="left", validate="many_to_one")
    frame = frame.merge(gsw_leg, on=_KEYS, how="left", validate="many_to_one").rename(
        columns={"available_at": "strip_available_at", "rate_bp": "strip_rate_bp"}
    )
    frame["matched_delivery_yield_bp"] = _delivery_bp(frame, "treasury_root", "treasury_px")
    frame["prev_matched_delivery_yield_bp"] = _delivery_bp(
        frame, "treasury_root", "prev_treasury_px"
    )
    frame["listed_minus_outright_px"] = frame["listed_eris_px"] - frame["outright_eris_px"]
    frame["listed_minus_outright_proxy_bp"] = (
        -100 * frame["listed_minus_outright_px"] / frame["annuity_years"]
    )
    return _with_eris_analytics(_change_gaps(frame, sofr), analytics)


def _change_gaps(frame: pd.DataFrame, sofr: pd.DataFrame) -> pd.DataFrame:
    prev = (
        sofr.loc[sofr["mark"].eq("settlement")]
        .drop(columns="mark")
        .rename(
            columns={
                "date": "prev_date",
                "rate_bp": "prev_strip_rate_bp",
                "annuity_years": "prev_annuity_years",
                "available_at": "prev_strip_available_at",
                "strip_symbols": "prev_strip_symbols",
            }
        )
    )
    frame = frame.merge(prev, on=["prev_date", "tenor_years"], how="left", validate="many_to_one")
    mark = frame["listed_eris_px"].fillna(frame["outright_eris_px"])
    same_strip = frame["strip_symbols"].eq(frame["prev_strip_symbols"])
    # Before swap effective date there is no paid or unpaid coupon. The
    # one-session change approximates price-alignment drift as zero.
    matched = same_strip & (frame["date"] < frame["imm_start"])
    frame["eris_change_proxy_bp"] = (
        -100 * (mark - frame["prev_eris_px"]) / frame["prev_annuity_years"]
    ).where(matched)
    frame["strip_minus_eris_change_bp"] = (
        frame["strip_rate_bp"] - frame["prev_strip_rate_bp"] - frame["eris_change_proxy_bp"]
    )
    treasury_change_bp = (
        frame["matched_delivery_yield_bp"] - frame["prev_matched_delivery_yield_bp"]
    )
    frame["listed_delivery_change_proxy_bp"] = frame["eris_change_proxy_bp"] - treasury_change_bp
    frame["strip_delivery_spread_change_bp"] = (
        frame["strip_rate_bp"] - frame["prev_strip_rate_bp"] - treasury_change_bp
    ).where(matched)
    return frame


def _with_eris_analytics(frame: pd.DataFrame, path: Path | None) -> pd.DataFrame:
    keys = ["date", "eris_symbol"]
    if path is None:
        for column in _ANALYTICS:
            frame[column] = float("nan")
        frame["analytics_at"] = pd.Series(pd.NaT, index=frame.index, dtype="datetime64[us, UTC]")
    else:
        analytics = pd.read_parquet(path, columns=["date", "symbol", "available_at", *_ANALYTICS])
        known = analytics["available_at"]
        if not isinstance(known.dtype, pd.DatetimeTZDtype) or known.isna().any():
            msg = "Eris analytics available_at must contain nonmissing timezone-aware timestamps"
            raise ValueError(msg)
        analytics = analytics.rename(
            columns={"symbol": "eris_symbol", "available_at": "analytics_at"}
        )
        analytics = analytics.assign(
            date=pd.to_datetime(analytics["date"], utc=True),
            analytics_at=pd.to_datetime(analytics["analytics_at"], utc=True),
        )
        frame = frame.merge(analytics, on=keys, how="left", validate="many_to_one")
        # A same-date close file can arrive later. The comparison remains
        # unavailable until that release, with the later timestamp retained.
    for side in ("outright", "listed"):
        frame[f"{side}_eris_rate_bp"] = swaps.eris_par_rate_bp(
            frame[f"{side}_eris_px"], **{column: frame[column] for column in _ANALYTICS}
        )
    frame["outright_gsw_spread_bp"] = frame["outright_eris_rate_bp"] - frame["gsw_yield_bp"]
    frame["listed_delivery_spread_bp"] = (
        frame["listed_eris_rate_bp"] - frame["matched_delivery_yield_bp"]
    )
    frame["strip_minus_outright_bp"] = frame["strip_rate_bp"] - frame["outright_eris_rate_bp"]
    frame["strip_minus_listed_bp"] = frame["strip_rate_bp"] - frame["listed_eris_rate_bp"]
    # Every constituent timestamp is also retained for analytics on subsets.
    frame["available_at"] = frame[
        [
            "market_available_at",
            "strip_available_at",
            "prev_strip_available_at",
            "prev_eris_at",
            "prev_treasury_at",
            "gsw_available_at",
            "analytics_at",
        ]
    ].max(axis=1)
    return frame


def _write_inventory(con: duckdb.DuckDBPyConnection, stage: Path, request: Build) -> dict[str, int]:
    con.execute(
        """
        CREATE TEMP TABLE inventory AS
        WITH daily AS (
            SELECT root, instrument_id, symbol, date,
                   coalesce(bars_1m, 0) AS bars_1m, coalesce(bars_1d, 0) AS bars_1d,
                   coalesce(bars_1d_remapped, 0) AS bars_1d_remapped, first_trade_at,
                   CASE WHEN bars_1m > 0 THEN timezone('America/New_York', date + TIME '17:00:00')
                   END AS bars_1m_available_at,
                   CASE WHEN bars_1d > 0 THEN timezone('UTC', date + INTERVAL 1 DAY)
                   END AS bars_1d_available_at,
                   settle_at, settle_final, settle_flags, open_interest, open_interest_at,
                   oi_date_inferred, cleared_volume, cleared_volume_at, year(date) AS year
            FROM minute_daily FULL JOIN daily_bars USING (root, instrument_id, symbol, date)
            FULL JOIN statistics USING (root, instrument_id, symbol, date)
            WHERE root IN (SELECT unnest($roots)) AND date >= $lo AND date < $hi
        )
        SELECT *, greatest(bars_1m_available_at, bars_1d_available_at, settle_at,
                           open_interest_at, cleared_volume_at) AS available_at FROM daily
    """,
        {"roots": _INVENTORY, "lo": request.start, "hi": request.end},
    )
    con.execute(f"""
        COPY inventory TO {sql_string_literal(stage / "inventory_daily")}
          (FORMAT parquet, PARTITION_BY (year), COMPRESSION zstd)
    """)
    con.execute(
        f"""
        COPY (
            SELECT c.*, min(i.date) AS first_date, max(i.date) AS last_date,
                count(i.date) FILTER (WHERE i.bars_1m + i.bars_1d > 0) AS traded_days,
                sum(i.bars_1m) AS bars_1m, sum(i.bars_1d) AS bars_1d,
                sum(i.bars_1d_remapped) AS bars_1d_remapped,
                count(i.open_interest) AS oi_days,
                greatest(max(c.last_seen), max(i.available_at)) AS available_at
            FROM contracts c LEFT JOIN inventory i USING (root, instrument_id, symbol)
            WHERE c.root IN (SELECT unnest($roots)) GROUP BY ALL ORDER BY root, symbol, instrument_id
        ) TO {sql_string_literal(stage / "inventory_contracts.parquet")}
        (FORMAT parquet, COMPRESSION zstd)
    """,
        {"roots": _INVENTORY},
    )
    counts = con.execute("SELECT count(*), sum(bars_1d_remapped) FROM inventory").fetchone()
    assert counts is not None
    return {"inventory_daily": int(counts[0]), "daily_bars_remapped": int(counts[1] or 0)}


def _write_years(frame: pd.DataFrame, path: Path) -> None:
    if frame.empty:
        path.mkdir()
        frame.to_parquet(path / "empty.parquet", index=False, compression="zstd")
    else:
        frame.assign(year=frame["date"].dt.year).to_parquet(
            path, index=False, partition_cols=["year"], compression="zstd"
        )


def build(request: Build) -> None:
    """Write a complete version atomically using read-only local market inputs."""
    if request.end <= request.start:
        msg = "Start must be before the exclusive end date"
        raise ValueError(msg)
    if request.output.exists():
        msg = f"{request.output} already exists. Choose a new output version."
        raise FileExistsError(msg)
    request.output.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".swap-build-", dir=request.output.parent) as scratch:
        stage = Path(scratch) / "version"
        stage.mkdir()
        with store.connect(request.data) as con:
            _load_prices(con, request)
            curve = swaps.strip_par_rates(_strip_quotes(con, request))
            if curve.empty:
                msg = "No contiguous, liquid GE/SR3 swap strip in the requested period."
                raise ValueError(msg)
            gsw_path = request.data / "curves" / gsw.GSW_PATH.name
            gsw_curve = gsw.load_gsw_curve(gsw_path)
            spreads = swaps.spread_panel(curve, gsw_curve, _treasury(con))
            comparison = _compare(
                _eris_trades(con, request), curve, spreads, request.eris_analytics
            )
            inventory_counts = _write_inventory(con, stage, request)
        for name, frame in (
            ("par_swap", curve),
            ("swap_spread", spreads),
            ("eris_comparison", comparison),
        ):
            _write_years(frame, stage / name)
        counts = {
            "par_swap": len(curve),
            "swap_spread": len(spreads),
            "eris_comparison": len(comparison),
            "inventory_daily": inventory_counts["inventory_daily"],
        }
        (stage / "manifest.json").write_text(
            json.dumps(
                {
                    "start": request.start.isoformat(),
                    "end_exclusive": request.end.isoformat(),
                    "rows": counts,
                    "daily_bars_remapped": inventory_counts["daily_bars_remapped"],
                    "eris_analytics": request.eris_analytics is not None,
                    "gsw_sha256": hashlib.sha256(gsw_path.read_bytes()).hexdigest(),
                },
                indent=2,
            )
            + "\n",
            encoding="utf-8",
        )
        stage.rename(request.output)
    print(f"Built {request.output} ({counts})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", type=date.fromisoformat, default=_FIRST_DAY)
    parser.add_argument(
        "--end",
        type=date.fromisoformat,
        default=date.today() + timedelta(days=1),
        help="Exclusive observation date",
    )
    parser.add_argument("--data", type=Path, default=store.DATA, help="Read-only data root")
    parser.add_argument(
        "--output", type=Path, help="New version directory (default: <data>/swaps/v1)"
    )
    parser.add_argument(
        "--eris-analytics",
        type=Path,
        help="Optional dated Eris coupon, B/C, accrual and PV01 Parquet",
    )
    args = parser.parse_args()
    build(
        Build(
            start=args.start,
            end=args.end,
            output=args.output or args.data / "swaps" / "v1",
            data=args.data,
            eris_analytics=args.eris_analytics,
        )
    )


if __name__ == "__main__":
    main()
