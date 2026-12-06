"""Aggregate front ZN quoted costs from 1-second BBO without loading trade fields."""

import argparse
import json
from datetime import date, datetime, time, timedelta
from math import ceil
from pathlib import Path
from typing import TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.eval.desk_cost import DECISION_K, load
from ustalpha.units import spec

ROOT = "ZN"
NEW_YORK = ZoneInfo("America/New_York")
FIRST_UTC_DATE = date(2025, 11, 30)
LAST_UTC_DATE = date(2026, 12, 1)
DAY_SEED, DAY_START, DAY_END = 9 * 60, 9 * 60 + 30, 15 * 60
HALT, OPEN, EVENING_END = 17 * 60, 18 * 60, 21 * 60
ENTRY_MINUTE = "18:30"
DV01_PER_CONTRACT_USD = 70.0  # ZN nominal DV01 in the ONI-1 pre-registration, section 1.
TARGET_DV01_USD = 1000 * DECISION_K
ORDER_CONTRACTS = ceil(TARGET_DV01_USD / DV01_PER_CONTRACT_USD)
POINT_VALUE_USD = spec(ROOT).point_usd
BAD_QUOTE_FLAGS = (1 << 3) | (1 << 2)  # Databento bad ts_recv or possibly bad book.

# CBOT rate futures holiday cutoffs in New York, checked against the holiday hours and BBO
# on 2026-12-06. The schedule sources are linked in REPORT.md.
EARLY_CLOSE = {
    date(2025, 12, 24): 13 * 60 + 15,
    date(2026, 1, 19): 13 * 60,
    date(2026, 2, 16): 13 * 60,
    date(2026, 4, 3): 11 * 60 + 15,
    date(2026, 5, 25): 13 * 60,
    date(2026, 6, 19): 13 * 60,
    date(2026, 7, 3): 13 * 60,
    date(2026, 9, 7): 13 * 60,
    date(2026, 11, 26): 13 * 60,
    date(2026, 11, 27): 13 * 60 + 15,
}
CLOSED = {date(2025, 12, 25), date(2026, 1, 1)}
FRONT_KEY = ["session_date", "instrument_id", "symbol"]
QUOTE_COLS = ["ts_recv", *FRONT_KEY, "bid_px_00", "ask_px_00", "bid_sz_00", "ask_sz_00", "flags"]
STATE_COLS = ["spread_ticks", "bid_size_contracts", "ask_size_contracts"]
COST_COLS = ["half_spread_twice_bp", "full_spread_twice_bp", "full_spread_twice_plus_depth_bp"]
PERCENTILES = (0.25, 0.5, 0.75, 0.9)


class CostSummary(TypedDict):
    """Quantiles of per-session, time-weighted 18:30 cost in bp of yield."""

    sessions: int
    full_minute_sessions: int
    quoted_seconds: int
    percentiles_bp: dict[str, dict[str, float]]


def _clock_label(minute: int) -> str:
    hour, minute_of_hour = divmod(minute, 60)
    return f"{hour:02d}:{minute_of_hour:02d}"


def _utc_at(day: date, minute: int) -> pd.Timestamp:
    hour, minute_of_hour = divmod(minute, 60)
    return pd.Timestamp(datetime.combine(day, time(hour, minute_of_hour), NEW_YORK)).tz_convert(
        "UTC"
    )


def _read_fronts(data: Path) -> pd.DataFrame:
    rolls = pd.read_parquet(
        data / "ref/v1/rolls_volume.parquet",
        columns=["session_date", "front_id", "front_symbol"],
        filters=[("root", "=", ROOT)],
    ).rename(columns={"front_id": "instrument_id", "front_symbol": "symbol"})
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date
    mask = rolls["session_date"].between(FIRST_UTC_DATE, LAST_UTC_DATE + timedelta(days=1))
    fronts = rolls.loc[mask & ~rolls["session_date"].isin(CLOSED)]
    if fronts.empty or fronts["session_date"].duplicated().any() or fronts.isna().any().any():
        msg = "Need one complete ZN front per covered roll session"
        raise ValueError(msg)
    opens = [_utc_at(day - timedelta(days=1), OPEN) for day in fronts["session_date"]]
    fronts = fronts.assign(
        instrument_id=fronts["instrument_id"].astype("uint32"),
        session_open=pd.DatetimeIndex(opens).as_unit("ns"),
    )

    definition_root = data / f"norm/v1/definition/root={ROOT}"
    definition_files = [
        path
        for year in range(FIRST_UTC_DATE.year - 1, LAST_UTC_DATE.year + 1)
        for path in sorted((definition_root / f"year={year}").glob("*.parquet"))
    ]
    if not definition_files:
        msg = "No dated ZN contract definitions found"
        raise FileNotFoundError(msg)
    columns = [
        "instrument_id",
        "raw_symbol",
        "instrument_class",
        "ts_recv",
        "expiration",
        "min_price_increment",
    ]
    definitions = pd.concat(
        [pd.read_parquet(path, columns=columns) for path in definition_files], ignore_index=True
    ).rename(columns={"raw_symbol": "symbol", "min_price_increment": "tick_points"})
    contract_key = ["instrument_id", "symbol"]
    outright = definitions.loc[definitions["instrument_class"].eq("F")].merge(
        fronts[contract_key].drop_duplicates(), on=contract_key, validate="many_to_one"
    )
    matched = pd.merge_asof(
        fronts.sort_values("session_open"),
        outright.sort_values("ts_recv"),
        left_on="session_open",
        right_on="ts_recv",
        by=contract_key,
    )
    bad_definition = (
        ~np.isfinite(matched["tick_points"])
        | matched["tick_points"].le(0)
        | ~matched["expiration"].gt(matched["session_open"])
    )
    if bad_definition.any():
        msg = "Missing valid ZN tick definition as of a front session open"
        raise ValueError(msg)
    return matched[[*FRONT_KEY, "tick_points"]]


def _inside_windows(quotes: pd.DataFrame) -> pd.Series[bool]:
    local = quotes["ts_recv"].dt.tz_convert(NEW_YORK)
    minute = local.dt.hour * 60 + local.dt.minute
    day_end = quotes["session_date"].map(EARLY_CLOSE).fillna(DAY_END)
    weekday = local.dt.day_of_week
    day = minute.ge(DAY_SEED) & minute.lt(day_end) & weekday.lt(5)
    evening = minute.between(OPEN, EVENING_END, inclusive="left") & ~weekday.isin([4, 5])
    # ts_recv labels the end of the preceding second. At exactly 18:00 it is pre-open.
    after_open = minute.ne(OPEN) | local.dt.second.gt(0)
    inside: pd.Series[bool] = (day | (evening & after_open)) & ~quotes["session_date"].isin(CLOSED)
    return inside


def _quote_states(quotes: pd.DataFrame) -> pd.DataFrame:
    """Convert to tick spreads and mark unavailable books, including subsequent held seconds."""
    spread_ticks = (quotes["ask_px_00"] - quotes["bid_px_00"]) / quotes["tick_points"]
    two_sided = (
        np.isfinite(quotes["bid_px_00"])
        & np.isfinite(quotes["ask_px_00"])
        & quotes["bid_px_00"].gt(0)
        & quotes["ask_px_00"].gt(0)
        & quotes["bid_sz_00"].gt(0)
        & quotes["ask_sz_00"].gt(0)
    )
    flagged = (quotes["flags"] & BAD_QUOTE_FLAGS).ne(0)
    crossed_or_locked = two_sided & spread_ticks.le(0)
    good = two_sided & ~crossed_or_locked & ~flagged
    if not np.isclose(spread_ticks[good], spread_ticks[good].round(), atol=1e-6, rtol=0).all():
        msg = "ZN quoted spread is off the dated contract's tick grid"
        raise ValueError(msg)
    return quotes[["ts_recv", "session_date"]].assign(
        spread_ticks=spread_ticks.round().where(good),
        bid_size_contracts=quotes["bid_sz_00"].where(good),
        ask_size_contracts=quotes["ask_sz_00"].where(good),
        flagged=flagged,
        crossed_or_locked=crossed_or_locked,
        one_sided=~two_sided,
    )


def _read_quotes(data: Path, fronts: pd.DataFrame) -> tuple[pd.DataFrame, list[str]]:
    quote_root = data / f"norm/v1/bbo-1s/root={ROOT}"
    paths = [
        path
        for path in sorted(quote_root.glob("date=*/*.parquet"))
        if FIRST_UTC_DATE.isoformat()
        <= path.parent.name.removeprefix("date=")
        <= LAST_UTC_DATE.isoformat()
    ]
    if not paths:
        msg = "No ZN bbo-1s partitions in the requested UTC date range"
        raise FileNotFoundError(msg)
    front_days = set(fronts["session_date"])
    missing_front: set[date] = set()
    parts: list[pd.DataFrame] = []
    for path in paths:
        quotes = pd.read_parquet(path, columns=QUOTE_COLS)
        quotes = quotes.loc[_inside_windows(quotes)]
        missing_front.update(quotes.loc[~quotes["session_date"].isin(front_days), "session_date"])
        front = quotes.merge(fronts, on=FRONT_KEY, validate="many_to_one")
        parts.append(_quote_states(front))
    return pd.concat(parts, ignore_index=True), sorted(day.isoformat() for day in missing_front)


def _minute_totals(states: pd.DataFrame, seconds: pd.DatetimeIndex) -> pd.DataFrame:
    """Sum per-second spreads, sizes and depth flags on a single active window's UTC grid."""
    states = states.set_index("ts_recv")[STATE_COLS].sort_index()
    if states.index.has_duplicates:
        msg = "Duplicate ZN front BBO at the same timestamp"
        raise ValueError(msg)
    # As-of reindexing preserves unknown state after a bad snapshot. ffill() would bridge it.
    sampled = states.reindex(seconds, method="ffill")
    spread = sampled["spread_ticks"]
    bid, ask = sampled["bid_size_contracts"], sampled["ask_size_contracts"]
    buy_fits, sell_fits = ask.ge(ORDER_CONTRACTS), bid.ge(ORDER_CONTRACTS)
    two_sided = spread.notna()
    values = pd.DataFrame(
        {
            "scheduled_seconds": 1,
            "quoted_seconds": two_sided,
            "direct_seconds": two_sided & seconds.isin(states.index),
            "spread_ticks_sum": spread,
            "one_tick_seconds": spread.eq(1),
            "bid_size_sum": bid,
            "ask_size_sum": ask,
            "buy_fits_seconds": buy_fits,
            "sell_fits_seconds": sell_fits,
            "both_fit_seconds": buy_fits & sell_fits,
        },
        index=seconds,
    )
    minute = seconds.tz_convert(NEW_YORK).strftime("%H:%M").rename("minute_ny")
    return values.groupby(minute).sum().reset_index()


def _session_minutes(quotes: pd.DataFrame, fronts: pd.DataFrame) -> pd.DataFrame:
    by_session = dict(iter(quotes.groupby("session_date", sort=False)))
    empty = quotes.iloc[:0]
    minutes: list[pd.DataFrame] = []
    for day, _, _, tick_points in fronts.itertuples(index=False, name=None):
        segment_dates = (day, day - timedelta(days=1))
        bounds = ((DAY_SEED, DAY_START, EARLY_CLOSE.get(day, DAY_END)), (OPEN, OPEN, EVENING_END))
        states = by_session.get(day, empty)
        for segment_day, (seed, start, stop) in zip(segment_dates, bounds, strict=True):
            end = _utc_at(segment_day, stop)
            active = states["ts_recv"].between(_utc_at(segment_day, seed), end, inclusive="left")
            seconds = pd.date_range(_utc_at(segment_day, start), end, freq="s", inclusive="left")
            totals = _minute_totals(states.loc[active], seconds).assign(
                session_date=day, tick_bp=tick_points * POINT_VALUE_USD / DV01_PER_CONTRACT_USD
            )
            minutes.append(totals)
    return pd.concat(minutes, ignore_index=True)


def _minute_profile(minutes: pd.DataFrame) -> pd.DataFrame:
    """Pool observed seconds within each New York clock minute across front sessions."""
    sums = (
        minutes.assign(sessions=minutes["quoted_seconds"].gt(0))
        .drop(columns=["session_date", "tick_bp"])
        .groupby("minute_ny")
        .sum()
    )
    clock = [
        _clock_label(minute) for minute in (*range(DAY_START, DAY_END), *range(HALT, EVENING_END))
    ]
    sums = sums.reindex(clock, fill_value=0)
    metric_numerator = {
        "time_weighted_spread_ticks": "spread_ticks_sum",
        "one_tick_share": "one_tick_seconds",
        "mean_bid_size_contracts": "bid_size_sum",
        "mean_ask_size_contracts": "ask_size_sum",
        "buy_fits_share": "buy_fits_seconds",
        "sell_fits_share": "sell_fits_seconds",
        "both_fit_share": "both_fit_seconds",
    }
    counts = sums[["sessions", "scheduled_seconds", "quoted_seconds", "direct_seconds"]]
    denominator = sums["quoted_seconds"].where(sums["quoted_seconds"].gt(0))
    return counts.assign(
        **{name: sums[numerator] / denominator for name, numerator in metric_numerator.items()}
    )


def _cost_summary(sessions: pd.DataFrame) -> CostSummary:
    quantiles = sessions[COST_COLS].quantile(PERCENTILES)
    quantiles.index = ["p25", "median", "p75", "p90"]
    return {
        "sessions": len(sessions),
        "full_minute_sessions": int(sessions["quoted_seconds"].eq(60).sum()),
        "quoted_seconds": int(sessions["quoted_seconds"].sum()),
        "percentiles_bp": {
            cost: {str(label): float(value) for label, value in quantiles[cost].items()}
            for cost in COST_COLS
        },
    }


def _entry_costs(minutes: pd.DataFrame) -> pd.DataFrame:
    entry = minutes.loc[minutes["minute_ny"].eq(ENTRY_MINUTE) & minutes["quoted_seconds"].gt(0)]
    if entry.empty:
        msg = "No usable front ZN BBO at 18:30 New York"
        raise ValueError(msg)
    seconds = entry["quoted_seconds"]
    spread_bp = entry["spread_ticks_sum"] / seconds * entry["tick_bp"]
    # Each short side incurs one extra tick on that leg, on top of a full spread per leg.
    short_legs = 2 - (entry["buy_fits_seconds"] + entry["sell_fits_seconds"]) / seconds
    return entry.assign(
        half_spread_twice_bp=spread_bp,
        full_spread_twice_bp=2 * spread_bp,
        full_spread_twice_plus_depth_bp=2 * spread_bp + short_legs * entry["tick_bp"],
        quarter=pd.to_datetime(entry["session_date"]).dt.to_period("Q").astype(str),
    )


def main() -> None:
    """Read the authorized quote inputs and write aggregate results beside this script."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("data", type=Path, help="Main checkout's data directory")
    data = parser.parse_args().data
    fronts = _read_fronts(data)
    quotes, missing_front = _read_quotes(data, fronts)
    minutes = _session_minutes(quotes, fronts)
    entry = _entry_costs(minutes)
    quote_exclusions = quotes[["flagged", "crossed_or_locked", "one_sided"]].sum().to_dict()
    results = {
        "sample": {
            "first_utc_partition_date": FIRST_UTC_DATE.isoformat(),
            "last_utc_partition_date": LAST_UTC_DATE.isoformat(),
            "first_front_session_date": fronts["session_date"].min().isoformat(),
            "last_front_session_date": fronts["session_date"].max().isoformat(),
            "front_sessions": len(fronts),
            "quote_session_dates_without_front": missing_front,
            "excluded_quote_records_including_daytime_seed": quote_exclusions,
            "daytime_early_closes_ny": {
                day.isoformat(): _clock_label(minute) for day, minute in EARLY_CLOSE.items()
            },
        },
        "order": {
            "target_dv01_usd": TARGET_DV01_USD,
            "dv01_usd_per_contract": DV01_PER_CONTRACT_USD,
            "order_size_contracts": ORDER_CONTRACTS,
            "tick_values_usd_per_contract": sorted(
                {tick * POINT_VALUE_USD for tick in fronts["tick_points"]}
            ),
            "desk_v1_zn_order_cost_bp": load(data / "studies/oni1/desk_cost.toml")[
                ROOT
            ].order_cost_bp(DECISION_K),
        },
        "round_trip_at_1830_ny": {
            "overall": _cost_summary(entry),
            "by_session_quarter": {
                quarter: _cost_summary(g) for quarter, g in entry.groupby("quarter")
            },
        },
        "by_clock_minute_ny": json.loads(
            _minute_profile(minutes).to_json(orient="index", double_precision=9)
        ),
    }
    Path(__file__).with_name("results.json").write_text(
        json.dumps(results, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )


if __name__ == "__main__":
    main()
