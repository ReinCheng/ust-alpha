#!/usr/bin/env python3
"""Measure paired STIR futures half-spreads and count trades in listed structures."""

from collections.abc import Sequence
from datetime import date
from importlib import import_module

import duckdb
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data import store
from ustalpha.data._duckdb import sql_string_literal
from ustalpha.data.stir_strip import INDEX_POINTS_PER_BP, read_stir_strip

build = import_module("scripts.build_stir_strip" if __spec__ else "build_stir_strip")
option_spreads = import_module(
    "scripts.measure_option_spreads" if __spec__ else "measure_option_spreads"
)
PAIR_GAP_S = option_spreads.PAIR_GAP_S
ROOTS = ("SR3", "SR1", "ZQ")
START = date(2025, 11, 30)
REPORT = REPO_ROOT / "research" / "data_reports" / "stir_futures_spreads.md"

TAPE_SQL = """
SELECT session_date AS trade_date, ts_recv, ts_event, instrument_id, symbol, sequence,
    price, size, side, regexp_full_match(symbol, {root} || {suffix}) AS outright,
    CASE WHEN regexp_full_match(symbol, {root} || {suffix} || '-' || {root} || {suffix}) THEN 'Calendar'
        WHEN regexp_full_match(symbol, 'SR3:AB 01Y ' || {suffix}) THEN 'Pack'
        WHEN regexp_full_match(symbol, 'SR3:AB [0-9]{{2}}Y ' || {suffix}) THEN 'Bundle'
        WHEN regexp_full_match(symbol, {root} || ':FS [0-9]{{2}}M ' || {suffix}) THEN 'Monthly strip'
        END AS strategy
FROM norm_trades
WHERE root = {root} AND date >= DATE {start} AND session_date >= DATE {start}
"""

PAIRS_SQL = f"""
WITH ordered AS (
    SELECT *, lag(ts_recv) OVER w AS prior_at, lag(ts_event) OVER w AS prior_event,
        lag(sequence) OVER w AS prior_sequence, lag(side) OVER w AS prior_side,
        lag(price) OVER w AS prior_px, lag(size) OVER w AS prior_size
    FROM stir_tape WHERE outright
    WINDOW w AS (PARTITION BY trade_date, instrument_id, symbol
        ORDER BY ts_recv, sequence, ts_event, side, price, size)
), opposite AS (
    SELECT t.*, r.contract_key, r.family, r.position, r.rank_source
    FROM ordered t LEFT JOIN stir_ranks r USING (trade_date, instrument_id, symbol)
    WHERE t.side IN ('A', 'B') AND t.prior_side IN ('A', 'B') AND t.side <> t.prior_side
        AND t.ts_recv <= t.prior_at + INTERVAL {PAIR_GAP_S} SECOND
        AND (t.ts_recv, t.sequence, t.ts_event) <> (t.prior_at, t.prior_sequence, t.prior_event)
        AND isfinite(t.price) AND t.price > 0 AND isfinite(t.prior_px) AND t.prior_px > 0
        AND t.size > 0 AND t.prior_size > 0
), current_ticks AS (
    SELECT t.*, CASE WHEN d.activated_at <= t.ts_recv AND d.security_update_action IN ('A', 'M')
        THEN d.tick_px END AS tick_px
    FROM opposite t ASOF LEFT JOIN stir_definitions d
        ON d.root = $root AND t.contract_key = d.contract_key AND t.instrument_id = d.instrument_id
        AND t.symbol = d.symbol AND t.ts_recv >= d.definition_at
), both_ticks AS (
    SELECT t.*, CASE WHEN d.activated_at <= t.prior_at AND d.security_update_action IN ('A', 'M')
        THEN d.tick_px END AS prior_tick_px
    FROM current_ticks t ASOF LEFT JOIN stir_definitions d
        ON d.root = $root AND t.contract_key = d.contract_key AND t.instrument_id = d.instrument_id
        AND t.symbol = d.symbol AND t.prior_at >= d.definition_at
), half_spreads AS (
    SELECT family, position, rank_source, tick_px, prior_tick_px,
        CASE WHEN size = 1 THEN '1' WHEN size <= 5 THEN '2-5' WHEN size <= 20 THEN '6-20'
            WHEN size <= 100 THEN '21-100' ELSE '101+' END AS size_bucket,
        round((price - prior_px) * CASE WHEN side = 'B' THEN 0.5 ELSE -0.5 END, 9) AS half_px
    FROM both_ticks
)
SELECT *, half_px / {INDEX_POINTS_PER_BP} AS half_bp, half_px / nullif(tick_px, 0) AS half_ticks
FROM half_spreads
"""

LISTED_DEFINITIONS_SQL = """
WITH legs AS (
    SELECT instrument_id, raw_symbol AS symbol, ts_recv AS definition_at,
        activation, expiration, security_update_action, leg_count, leg_index,
        leg_raw_symbol AS leg_symbol, leg_instrument_id AS leg_id,
        CASE WHEN regexp_full_match(raw_symbol, $root || $suffix || '-' || $root || $suffix)
                AND leg_count = 2 THEN 'Calendar'
            WHEN regexp_full_match(raw_symbol, 'SR3:AB 01Y ' || $suffix) AND leg_count = 4 THEN 'Pack'
            WHEN regexp_full_match(raw_symbol, 'SR3:AB [0-9]{2}Y ' || $suffix)
                AND leg_count > 4 THEN 'Bundle'
            WHEN regexp_full_match(raw_symbol, $root || ':FS [0-9]{2}M ' || $suffix)
                THEN 'Monthly strip' END AS strategy
    FROM norm_definition
    WHERE root = $root AND year >= year($start::DATE) - 1
        AND instrument_class = 'S' AND security_type = 'FUT' AND user_defined_instrument = 'N'
    QUALIFY row_number() OVER (PARTITION BY instrument_id, symbol, definition_at, leg_index
        ORDER BY ts_event DESC, security_update_action DESC, leg_id DESC, leg_symbol DESC) = 1
)
SELECT instrument_id, symbol, strategy, definition_at, activation, expiration, security_update_action,
    leg_count, list(struct_pack(id := leg_id, symbol := leg_symbol) ORDER BY leg_index) AS legs
FROM legs WHERE strategy IS NOT NULL GROUP BY ALL
"""

LISTED_COUNTS_SQL = """
WITH traded AS (
    SELECT trade_date, instrument_id, symbol, strategy,
        min(ts_recv) AS first_trade_at, count(*) AS trade_count
    FROM stir_tape WHERE strategy IS NOT NULL GROUP BY ALL
), identified AS (
    SELECT t.*, d.leg_count, d.legs, coalesce(d.strategy = t.strategy
        AND d.security_update_action IN ('A', 'M') AND d.activation <= t.first_trade_at
        AND d.expiration >= t.first_trade_at, false) AS matched
    FROM traded t ASOF LEFT JOIN stir_listed d
        ON t.instrument_id = d.instrument_id AND t.symbol = d.symbol
        AND t.first_trade_at >= d.definition_at
), position_by_trade AS (
    SELECT t.trade_date, t.instrument_id, t.symbol, strategy, t.leg_count, trade_count, matched,
        count(r.contract_month) AS legs_ranked,
        arg_min(r.family, r.contract_month) AS family,
        arg_min(r.position, r.contract_month) AS near_position,
        arg_min(r.rank_source, r.contract_month) AS rank_source,
        date_diff('month', min(r.contract_month), max(r.contract_month)) AS calendar_months
    FROM identified t LEFT JOIN LATERAL unnest(t.legs) AS leg(item) ON true
    LEFT JOIN stir_ranks r ON r.trade_date = t.trade_date AND r.symbol = leg.item.symbol
        AND r.instrument_id = leg.item.id
    GROUP BY ALL
), positions AS (
    SELECT strategy, matched, leg_count, trade_count,
        matched AND legs_ranked = leg_count AS positioned,
        CASE WHEN positioned THEN family END AS family,
        CASE WHEN positioned THEN near_position END AS position,
        CASE WHEN positioned THEN rank_source END AS rank_source,
        CASE WHEN positioned AND strategy = 'Calendar' THEN calendar_months END AS months
    FROM position_by_trade
)
SELECT strategy, leg_count, family, position, rank_source, months, matched,
    sum(trade_count)::BIGINT AS trades, count(*) AS instrument_sessions
FROM positions GROUP BY ALL ORDER BY strategy, rank_source, family, position, months, leg_count
"""


def _paired_results(con: duckdb.DuckDBPyConnection, root: str) -> str:
    con.execute(f"CREATE OR REPLACE TEMP TABLE stir_pairs AS {PAIRS_SQL}", {"root": root})
    pairs, no_position, no_tick, mixed_tick = con.execute("""
        SELECT count(*), count(*) FILTER (WHERE position IS NULL),
            count(*) FILTER (WHERE position IS NOT NULL AND (
                NOT coalesce(isfinite(tick_px) AND tick_px > 0, false)
                OR NOT coalesce(isfinite(prior_tick_px) AND prior_tick_px > 0, false))),
            count(*) FILTER (WHERE isfinite(tick_px) AND isfinite(prior_tick_px)
                AND tick_px > 0 AND prior_tick_px > 0 AND tick_px <> prior_tick_px)
        FROM stir_pairs
    """).fetchone()
    table = con.execute("""
        SELECT family, position, rank_source, coalesce(size_bucket, 'All') AS size_contracts,
            count(*) AS pairs, median(half_ticks) AS median_ticks, avg(half_ticks) AS mean_ticks,
            median(half_bp) AS median_bp, avg(half_bp) AS mean_bp
        FROM stir_pairs WHERE position IS NOT NULL AND isfinite(tick_px)
            AND tick_px > 0 AND tick_px = prior_tick_px
        GROUP BY GROUPING SETS ((family, position, rank_source), (family, position, rank_source, size_bucket))
        ORDER BY family, position, rank_source,
            CASE size_contracts WHEN 'All' THEN 0 WHEN '1' THEN 1 WHEN '2-5' THEN 2
                WHEN '6-20' THEN 3 WHEN '21-100' THEN 4 ELSE 5 END
    """).df()
    return (
        f"{pairs:,} candidate opposite-side pairs. {no_position:,} had no dated position, "
        f"{no_tick:,} ranked pairs lacked a valid tick, and {mixed_tick:,} crossed tick regimes.\n\n"
        f"{table.to_markdown(index=False, floatfmt='.4f')}\n"
    )


def _listed_results(con: duckdb.DuckDBPyConnection, params: dict[str, object]) -> str:
    con.execute(f"CREATE OR REPLACE TEMP TABLE stir_listed AS {LISTED_DEFINITIONS_SQL}", params)
    definitions = con.execute(
        """
        SELECT strategy, count(DISTINCT (instrument_id, symbol, activation)) AS listings
        FROM stir_listed WHERE expiration::DATE >= $start GROUP BY ALL ORDER BY strategy
    """,
        {"start": START},
    ).df()
    counts = con.execute(LISTED_COUNTS_SQL).df()
    matched = counts.loc[counts["matched"]]
    totals = matched.groupby("strategy")["trades"].sum().rename("matched_trade_count")
    summary = definitions.join(totals, on="strategy").fillna({"matched_trade_count": 0})
    unresolved = counts.loc[~counts["matched"], "trades"].sum()
    no_rank = matched.loc[matched["position"].isna(), "trades"].sum()
    positioned = matched.loc[matched["position"].notna()].drop(columns="matched")
    return (
        f"{summary.to_markdown(index=False, floatfmt='.0f')}\n\n"
        f"{unresolved:,} strategy-format prints had no live listed definition before the first "
        f"print of their session. {no_rank:,} matched prints lacked one or more dated leg positions.\n\n"
        f"{positioned.to_markdown(index=False, missingval='—', floatfmt='.0f')}\n"
    )


def _report_root(con: duckdb.DuckDBPyConnection, root: str, strip: pd.DataFrame) -> str:
    params = {"root": root, "suffix": build.SYMBOL_SUFFIX, "start": START}
    con.register("rank_input", strip)
    con.execute("""
        CREATE OR REPLACE TEMP TABLE stir_ranks AS
        SELECT trade_date, instrument_id, symbol, contract_key, contract_month, family,
            coalesce(position, live_position) AS position,
            CASE WHEN rank_input.position IS NULL THEN 'Definition' ELSE 'Settlement' END AS rank_source
        FROM rank_input
    """)
    tape = TAPE_SQL.format(
        **{name: sql_string_literal(str(value)) for name, value in params.items()}
    )
    con.execute(f"CREATE OR REPLACE TEMP VIEW stir_tape AS {tape}")
    lo, hi, trades, sided = con.execute("""
        SELECT min(trade_date), max(trade_date), count(*), count(*) FILTER (WHERE side IN ('A', 'B'))
        FROM stir_tape WHERE outright
    """).fetchone()
    return (
        f"## {root}\n\n{lo} to {hi}. {trades:,} outright prints, {sided:,} with an aggressor side.\n\n"
        f"### Outright effective half-spread\n\n{_paired_results(con, root)}\n"
        f"### Listed structure trades\n\n{_listed_results(con, params)}\n"
    )


def write_report(sections: Sequence[str]) -> None:
    """Write the aggregate Globex measurements and listed counts to Markdown."""
    intro = f"""# STIR futures effective half-spreads and listed structure trades

Generated by `uv run --locked python scripts/measure_stir_spreads.py` from normalized Databento
`GLBX.MDP3` trades starting {START}. The first session in the tape is December 1. Outright pairs
require successive prints in the same dated contract and CME session, opposite known aggressors,
and at most {PAIR_GAP_S} seconds between receipts. An intervening print with unknown side breaks
adjacency. Prints tied on both timestamps and sequence have ambiguous order. Buyer initiation is
`B`. The half-spread is half the later aggressor's signed price
step, with ticks from the definition in force at both receipts. A basis point is 0.01 index points.
The size bucket is the later print's size in contracts. Negative signed estimates remain in the
sample. Tick sizes or sides with no eligible pair produce no estimate.

The position source is `Settlement` for a marked contract and `Definition` for an unmarked contract
ranked among the full set of live definitions. The latter rows include the end of the tape where
settlements have not been normalized. The root and position family are held fixed when reporting
aggregates. With no STIR BBO in the archive, market movement between prints can enter either side
of the estimate. The tape covers Globex prints, and the estimates exclude brokerage and exchange fees.

Listed trade counts include unsigned prints. They use dated exchange-defined instruments with
the same ID and symbol on the tape and in the definition. Calendars have two same-root legs.
SR3 `AB` instruments with four legs are packs, and the longer `AB` instruments are bundles. `FS`
denotes a monthly strip. Their position is the nearest leg's position and its rank source. Calendars
also show the number of listed months between the two legs. A missing leg rank is counted apart
from positioned trades.

"""
    REPORT.write_text(intro + "\n".join(sections), encoding="utf-8")
    print(f"Wrote {REPORT.name}")


def main() -> None:
    """Measure the futures tape against the published STIR strip."""
    with store.connect(DATA_DIR) as con:
        build.load_definitions(con, ROOTS)
        sections = [_report_root(con, root, read_stir_strip(root, START)) for root in ROOTS]
    write_report(sections)


if __name__ == "__main__":
    main()
