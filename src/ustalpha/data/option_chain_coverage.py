"""Aggregate settlement and fixed-entry ATM path coverage from a Treasury option chain."""

from pathlib import Path

import duckdb

from ustalpha.data._duckdb import sql_string_literal

EXPIRY_KEY = "root, family, option_root, series, expiry_date"
HAS_MARK = "coalesce(isfinite(settle_px) AND settle_px >= 0, false)"

SESSION_COVERAGE_SQL = """
CREATE TEMP TABLE coverage_sessions AS
SELECT v.trade_date, f.trade_date IS NOT NULL AS has_future_mark, b.last_bar_at,
    coalesce(b.last_bar_at < v.valuation_at, false) AS shortened,
    f.trade_date IS NOT NULL
        OR coalesce(b.last_bar_at >= v.valuation_at, false) AS expects_settlement
FROM valuation_dates v
LEFT JOIN (SELECT DISTINCT trade_date FROM future_marks) f USING (trade_date)
LEFT JOIN last_bars b USING (trade_date)
"""

LAST_BARS_SQL = """
SELECT v.trade_date, max(b.known_at) AS last_bar_at
FROM valuation_dates v JOIN session_volume b ON v.trade_date = b.session_date
WHERE b.root IN ('ZN', 'ZF', 'ZB') AND b.volume > 0 AND b.known_at < v.available_at
GROUP BY v.trade_date
"""

EXPIRIES_SQL = f"""
CREATE TEMP TABLE coverage_expiries AS
SELECT row_number() OVER (ORDER BY {EXPIRY_KEY}) AS expiry_id,
    {EXPIRY_KEY}, year(expiry_date) AS expiry_year,
    min(definition_at::DATE) AS first_definition, min(trade_date) AS first_session,
    min(expiry_at) AS first_expiry_at, count(DISTINCT expiry_at) AS expiry_times
FROM option_chain GROUP BY {EXPIRY_KEY}
"""

ENTRIES_SQL = f"""
CREATE TEMP TABLE coverage_entries AS
WITH tenors(lo, hi) AS (VALUES (5, 45), (5, 14), (15, 30), (31, 45)),
listing_days AS (
    SELECT DISTINCT e.expiry_id, q.trade_date, q.calendar_dte
    FROM option_chain q JOIN coverage_expiries e USING ({EXPIRY_KEY})
    JOIN coverage_sessions s USING (trade_date)
    WHERE s.expects_settlement AND q.calendar_dte BETWEEN 5 AND 45
), edges AS (
    SELECT min(trade_date) AS first_day, max(trade_date) AS last_day
    FROM coverage_sessions WHERE expects_settlement
), starts AS (
    SELECT expiry_id, lo, hi, min(trade_date) AS entry_date
    FROM listing_days JOIN tenors ON calendar_dte BETWEEN lo AND hi
    GROUP BY ALL
)
SELECT e.*, lo, hi, entry_date,
    CASE WHEN expiry_date > last_day THEN 'right'
         WHEN entry_date = first_day AND expiry_date - hi < first_day THEN 'left'
         ELSE 'none' END AS censored
FROM starts JOIN coverage_expiries e USING (expiry_id)
CROSS JOIN edges
"""

ATM_LEGS_SQL = f"""
CREATE TEMP TABLE coverage_atm_legs AS
WITH ranked AS (
    SELECT e.expiry_id, e.lo, e.hi, q.*,
        dense_rank() OVER (PARTITION BY e.expiry_id, e.lo, e.hi
            ORDER BY abs(q.strike_px - q.future_settle_px), q.strike_px,
                q.underlying, q.underlying_id) AS strike_rank
    FROM coverage_entries e JOIN option_chain q USING ({EXPIRY_KEY})
    WHERE q.trade_date = e.entry_date AND e.censored = 'none'
        AND q.future_settle_px IS NOT NULL
)
SELECT * EXCLUDE(strike_rank) FROM ranked WHERE strike_rank = 1
QUALIFY row_number() OVER (PARTITION BY expiry_id, lo, hi, side
    ORDER BY listed_from DESC, definition_at DESC, instrument_id DESC, raw_symbol DESC) = 1
"""

Q_HAS_MARK = HAS_MARK.replace("settle_px", "q.settle_px")

PATHS_SQL = f"""
CREATE TEMP TABLE coverage_paths AS
WITH expected AS (
    SELECT e.expiry_id, e.lo, e.hi, count(*) AS dates,
        count(*) FILTER (WHERE s.trade_date < e.expiry_date) AS pre_expiry_dates,
        bool_or(s.trade_date = e.expiry_date) AS expiry_in_calendar
    FROM coverage_entries e JOIN coverage_sessions s
        ON s.trade_date BETWEEN e.entry_date AND e.expiry_date AND s.expects_settlement
    WHERE e.censored = 'none' GROUP BY ALL
), matched AS (
    SELECT l.expiry_id, l.lo, l.hi,
        count(*) FILTER (WHERE {Q_HAS_MARK}) AS marked_legs,
        count(*) FILTER (
            WHERE {Q_HAS_MARK} AND q.settle_theoretical IS DISTINCT FROM true
        ) AS non_theoretical_legs,
        count(*) FILTER (
            WHERE q.futures_delta IS NOT NULL AND q.trade_date < l.expiry_date
        ) AS pre_expiry_delta_legs
    FROM coverage_atm_legs l JOIN option_chain q
        USING (root, option_root, series, expiry_date, underlying, underlying_id,
            strike_px, side, instrument_id, raw_symbol)
    JOIN coverage_sessions s ON q.trade_date = s.trade_date
    WHERE q.trade_date BETWEEN l.trade_date AND l.expiry_date AND s.expects_settlement
    GROUP BY ALL
)
SELECT e.expiry_id, e.lo, e.hi,
    expiry_in_calendar AND coalesce(marked_legs, 0) = 2 * dates AS complete,
    expiry_in_calendar AND coalesce(non_theoretical_legs, 0) = 2 * dates AS non_theoretical,
    coalesce(pre_expiry_delta_legs, 0) = 2 * pre_expiry_dates AS pre_expiry_delta
FROM expected e LEFT JOIN matched USING (expiry_id, lo, hi)
"""

ANNUAL_SQL = f"""
WITH marks AS (
    SELECT root, family, year(expiry_date) AS expiry_year,
        count(*) AS rows, count(*) FILTER (WHERE {HAS_MARK}) AS settlements,
        count(*) FILTER (WHERE {HAS_MARK} AND settle_final) AS final,
        count(*) FILTER (WHERE {HAS_MARK} AND settle_final = false) AS preliminary,
        count(*) FILTER (WHERE {HAS_MARK} AND settle_final IS NULL) AS publication_unknown,
        count(*) FILTER (WHERE {HAS_MARK} AND settle_theoretical) AS theoretical
    FROM option_chain GROUP BY ALL
), roots AS (
    SELECT root, family, expiry_year, option_root, count(*) AS expiries
    FROM coverage_expiries GROUP BY ALL
), expiry_counts AS (
    SELECT root, family, expiry_year, sum(expiries)::INTEGER AS expiries,
        string_agg(option_root || ' (' || expiries || ')', ', '
            ORDER BY option_root) AS option_roots
    FROM roots GROUP BY ALL
)
SELECT expiry_year AS "Year", family AS "Family", e.expiries AS "Expiries",
    e.option_roots AS "Globex option roots (expiries)",
    settlements AS "Marks", final AS "Final", preliminary AS "Prelim.",
    publication_unknown AS "Unknown publication", theoretical AS "Theoretical",
    rows - settlements AS "Missing"
FROM expiry_counts e JOIN marks USING (root, family, expiry_year)
WHERE root = $root
ORDER BY family, expiry_year
"""

TENOR_SQL = """
WITH sizes AS (
    SELECT root, family, year(expiry_date) AS expiry_year, lo, hi,
        median(open_interest) AS oi, count(open_interest) AS oi_n,
        median(cleared_volume) AS vol, count(cleared_volume) AS vol_n
    FROM coverage_atm_legs GROUP BY ALL
), paths AS (
    SELECT e.root, e.family, e.expiry_year, e.lo, e.hi,
        count(*) FILTER (WHERE e.censored = 'none') AS eligible,
        count(*) FILTER (WHERE e.censored = 'left') AS left_censored,
        count(*) FILTER (WHERE e.censored = 'right') AS right_censored,
        count(*) FILTER (WHERE p.complete) AS filled,
        count(*) FILTER (WHERE p.non_theoretical) AS clean,
        count(*) FILTER (WHERE p.non_theoretical AND p.pre_expiry_delta) AS with_delta
    FROM coverage_entries e LEFT JOIN coverage_paths p USING (expiry_id, lo, hi)
    GROUP BY ALL
)
SELECT expiry_year AS "Year", family AS "Family", lo || '-' || hi AS "Entry DTE",
    eligible AS "Eligible", left_censored + right_censored AS "Censored",
    filled AS "Complete", round(100.0 * filled / nullif(eligible, 0), 1) AS "Complete %",
    clean AS "No flagged theory", with_delta AS "With daily delta",
    oi AS "OI median", coalesce(oi_n, 0) AS "OI n",
    vol AS "Volume median", coalesce(vol_n, 0) AS "Volume n"
FROM paths LEFT JOIN sizes USING (root, family, expiry_year, lo, hi)
WHERE root = $root
ORDER BY family, expiry_year, (lo = 5 AND hi = 45) DESC, lo
"""

FRIDAYS_SQL = """
WITH start_dates AS (
    SELECT root, min(expiry_date) AS first_friday FROM coverage_expiries
    WHERE family = 'friday' GROUP BY root
), friday_series AS (
    SELECT root, date_trunc('week', expiry_date) AS week,
        bool_or(family = 'friday') AS weekly,
        bool_or(family IN ('quarterly', 'serial_monthly')) AS standard
    FROM coverage_expiries WHERE family <> 'wednesday' GROUP BY ALL
)
SELECT r.root AS "Root", year(s.trade_date) AS "Year", count(*) AS "Friday sessions",
    count(*) FILTER (WHERE w.weekly) AS "Weekly expiry that week",
    count(*) FILTER (WHERE NOT coalesce(w.weekly, false) AND w.standard) AS "Standard expiry only",
    count(*) FILTER (WHERE NOT coalesce(w.weekly OR w.standard, false)) AS "Neither",
    string_agg(s.trade_date::VARCHAR, ', ' ORDER BY s.trade_date)
        FILTER (WHERE NOT coalesce(w.weekly OR w.standard, false)) AS "Dates with neither"
FROM start_dates r JOIN coverage_sessions s ON s.trade_date >= r.first_friday
LEFT JOIN friday_series w ON w.root = r.root AND w.week = date_trunc('week', s.trade_date)
WHERE dayofweek(s.trade_date) = 5 AND s.expects_settlement
GROUP BY r.root, year(s.trade_date) ORDER BY r.root, year(s.trade_date)
"""

GRID_SQL = f"""
WITH strikes AS (
    SELECT DISTINCT e.expiry_id, q.strike_px
    FROM coverage_entries e JOIN option_chain q USING ({EXPIRY_KEY})
    WHERE e.lo = 5 AND e.hi = 45 AND q.trade_date = e.entry_date
), gaps AS (
    SELECT expiry_id, round(strike_px - lag(strike_px) OVER (
        PARTITION BY expiry_id ORDER BY strike_px
    ), 8) AS step FROM strikes
), per_expiry AS (
    SELECT expiry_id, step, count(*) AS n FROM gaps WHERE step > 0
    GROUP BY expiry_id, step
    QUALIFY row_number() OVER (PARTITION BY expiry_id ORDER BY n DESC, step) = 1
), per_year AS (
    SELECT e.root, e.family, e.expiry_year, p.step, count(*) AS expiries
    FROM per_expiry p JOIN coverage_expiries e USING (expiry_id) GROUP BY ALL
)
SELECT root AS "Root", family AS "Family", expiry_year AS "Year",
    string_agg(step || ' (' || expiries || ')', ', ' ORDER BY step) AS "Step (expiries)"
FROM per_year GROUP BY root, family, expiry_year ORDER BY root, family, expiry_year
"""

LISTINGS_SQL = """
SELECT root AS "Root", family AS "Family", option_root AS "Globex option root",
    min(first_definition)::VARCHAR AS "First definition (UTC date)",
    min(expiry_date)::VARCHAR AS "First expiry", max(expiry_date)::VARCHAR AS "Last listed expiry",
    count(*) FILTER (
        WHERE isodow(expiry_date) <> CASE WHEN family = 'wednesday' THEN 3 ELSE 5 END
    ) AS "Nonstandard expiry weekday",
    count(*) FILTER (WHERE expiry_times > 1) AS "Multiple expiry timestamps"
FROM coverage_expiries GROUP BY root, family, option_root ORDER BY root, family, option_root
"""

SESSION_ANOMALIES_SQL = """
SELECT year(trade_date) AS "Year",
    count(*) FILTER (WHERE expects_settlement) AS "Expected settlement dates",
    count(*) FILTER (WHERE has_future_mark AND shortened) AS "Shortened with settlements",
    count(*) FILTER (WHERE NOT expects_settlement) AS "Shortened without settlements",
    count(*) FILTER (WHERE expects_settlement AND NOT has_future_mark) AS "Missing futures date",
    string_agg(trade_date::VARCHAR, ', ' ORDER BY trade_date)
        FILTER (WHERE expects_settlement AND NOT has_future_mark) AS "Missing futures dates"
FROM coverage_sessions GROUP BY year(trade_date) ORDER BY year(trade_date)
"""


def prepare_coverage(con: duckdb.DuckDBPyConnection, directory: Path, *, has_volume: bool) -> None:
    """Prepare ATM paths using the chain, registered futures marks and UTC valuation calendar.

    The report locks the entry strike and both option identifiers after the daily
    publication cutoff. Completeness uses every observed settlement session up
    to and including the Chicago expiry date. This workspace is temporary.
    """
    bars = (
        LAST_BARS_SQL
        if has_volume
        else "SELECT NULL::DATE AS trade_date, NULL::TIMESTAMPTZ_NS AS last_bar_at WHERE false"
    )
    glob = sql_string_literal(directory / "root=*" / "year=*" / "part.parquet")
    # utc_frame stores calendar dates as UTC midnights; the connection runs in UTC.
    con.execute(
        "CREATE TEMP VIEW option_chain AS SELECT * REPLACE ("
        "CAST(trade_date AS DATE) AS trade_date, CAST(expiry_date AS DATE) AS expiry_date)"
        f" FROM read_parquet({glob})"
    )
    con.execute(f"CREATE TEMP VIEW last_bars AS {bars}")
    for sql in (SESSION_COVERAGE_SQL, EXPIRIES_SQL, ENTRIES_SQL, ATM_LEGS_SQL, PATHS_SQL):
        con.execute(sql)


def _table(con: duckdb.DuckDBPyConnection, sql: str, params: dict[str, str] | None = None) -> str:
    frame = con.execute(sql, params).df().astype(object).fillna("")
    return frame.to_markdown(index=False, disable_numparse=True)


def write_coverage(
    con: duckdb.DuckDBPyConnection, directory: Path, report: Path, *, has_volume: bool
) -> None:
    """Write aggregate counts and contract-size medians from the daily publication snapshots."""
    prepare_coverage(con, directory, has_volume=has_volume)
    roots = con.execute("SELECT DISTINCT root FROM coverage_expiries ORDER BY root").fetchall()
    ((first_day, last_day),) = con.execute(
        "SELECT min(trade_date), max(trade_date) FROM coverage_sessions WHERE expects_settlement"
    ).fetchall()
    if first_day is None:
        raise ValueError("no observed Treasury settlement sessions for coverage")
    sections = [
        "# Treasury option settlement chain coverage",
        f"Observed settlement-session window runs from {first_day} through {last_day}.",
        "## Annual listings and settlement provenance",
        *(f"### {root}\n\n{_table(con, ANNUAL_SQL, {'root': root})}" for (root,) in roots),
        "## Fixed-entry ATM settlement paths and entry quantities",
        *(f"### {root}\n\n{_table(con, TENOR_SQL, {'root': root})}" for (root,) in roots),
        "## Session gaps and early closes",
        _table(con, SESSION_ANOMALIES_SQL),
        "## Friday coverage",
        _table(con, FRIDAYS_SQL),
        "## Listing changes",
        _table(con, LISTINGS_SQL),
        "## Modal strike-grid spacing at first entry (points)",
        _table(con, GRID_SQL),
    ]
    report.write_text("\n\n".join(sections) + "\n", encoding="utf-8")
