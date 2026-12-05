"""Daily open interest by strike for ZN and ZF futures options (OPX-1 and GAM-1 inputs).

Definitions reuse the point-in-time mapping of `ustalpha.factors.option_iv`: the
listing key is root, instrument ID and raw symbol; each statistic takes the
definition version received at or before the statistic itself; weekly prefixes
name the expiry weekday; the dated underlying symbol and ID come from the
definition. Every output row carries `available_at`, the receipt time of the
first open-interest message for its trade date. Nothing is forward-filled.
"""

from collections.abc import Mapping
from dataclasses import dataclass
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.factors.option_iv import (
    INSTRUMENT_KEY,
    WEEKLY_FAMILIES,
    ZN_CONTRACT_PATTERN,
    map_option_definitions,
    series_pattern,
)

NEW_YORK = ZoneInfo("America/New_York")
MESSAGE_KEY = [*INSTRUMENT_KEY, "trade_date"]
STRIKE_KEY = [
    "trade_date",
    "family",
    "option_root",
    "series",
    "expiry_at",
    "underlying",
    "underlying_id",
    "strike_px",
    "side",
]
SERIES_KEY = ["family", "option_root", "series", "expiry_at", "underlying", "underlying_id"]


@dataclass(frozen=True, slots=True, kw_only=True)
class OptionProduct:
    """CME roots of one futures-option product (verified against local definitions 2026-12-05).

    Attributes:
        family: Futures root of the underlying, e.g. ``"ZN"``.
        standard_root: Root of the quarterly and serial monthly options.
        weekly: Pairs of two-letter weekly prefix and expiry weekday label.
        underlying_pattern: Regex of the dated futures contracts.
    """

    family: str
    standard_root: str
    weekly: tuple[tuple[str, str], ...]
    underlying_pattern: str

    @property
    def weekly_families(self) -> Mapping[str, str]:
        """Weekly prefix to weekday label."""
        return dict(self.weekly)

    @property
    def roots(self) -> tuple[str, ...]:
        """Every option root: the standard root and weeks 1-5 of each weekly prefix."""
        return (
            self.standard_root,
            *(f"{prefix}{week}" for prefix, _ in self.weekly for week in range(1, 6)),
        )

    @property
    def symbol_pattern(self) -> str:
        """Regex of an outright call or put raw symbol, e.g. ``ZN1M6 C1100``."""
        return series_pattern(self.standard_root, self.weekly_families) + r"\s+[CP][0-9]+"


ZN_OPTIONS = OptionProduct(
    family="ZN",
    standard_root="OZN",
    weekly=tuple(WEEKLY_FAMILIES.items()),
    underlying_pattern=ZN_CONTRACT_PATTERN,
)
# 5-year weeklies: VF Monday, GF Tuesday, WF Wednesday, HF Thursday, ZF1-ZF5 Friday.
# https://www.cmegroup.com/markets/interest-rates/weekly-treasury-options.html
ZF_OPTIONS = OptionProduct(
    family="ZF",
    standard_root="OZF",
    weekly=(
        ("VF", "monday"),
        ("GF", "tuesday"),
        ("WF", "wednesday"),
        ("HF", "thursday"),
        ("ZF", "friday"),
    ),
    underlying_pattern=r"ZF[HMUZ][0-9]{1,2}",
)
PRODUCTS = (ZN_OPTIONS, ZF_OPTIONS)


def _require(frame: pd.DataFrame, columns: list[str], name: str) -> None:
    missing = [column for column in columns if column not in frame.columns]
    if missing:
        raise ValueError(f"{name} lacks columns {missing}")


def map_product_definitions(definitions: pd.DataFrame, product: OptionProduct) -> pd.DataFrame:
    """Map one product's outright definition versions (see `map_option_definitions`).

    Returns:
        Active versions with `family` set to the futures root (ZN or ZF) and the
        series type in `weekday_label` (monday..friday, quarterly or serial_monthly).
    """
    mapped = map_option_definitions(
        definitions,
        standard_root=product.standard_root,
        weekly_families=product.weekly_families,
        underlying_pattern=product.underlying_pattern,
    )
    return mapped.rename(columns={"family": "weekday_label"}).assign(family=product.family)


def collapse_open_interest(messages: pd.DataFrame) -> pd.DataFrame:
    """Reduce open-interest messages to one row per listing key and trade date.

    Args:
        messages: One row per open-interest message with `option_root`,
            `instrument_id`, `raw_symbol`, `trade_date` (the statistic's
            reference date), UTC `ts_recv`, `sequence`, nonnegative `quantity`
            (contracts) and `ref_date_inferred`.

    Returns:
        `open_interest` and `ts_recv` from the first message received;
        `available_at` equals that `ts_recv`. `open_interest_last` is the
        last value received and `last_changed_at` the receipt of the first
        message carrying it after the final change, so a consumer at time t
        uses `open_interest_last` only when `last_changed_at <= t`.
        `oi_values` counts value changes plus one; repeats do not delay
        availability.

    Raises:
        ValueError: If messages are empty, lack columns or have invalid quantities.
    """
    columns = [*MESSAGE_KEY, "ts_recv", "sequence", "quantity", "ref_date_inferred"]
    _require(messages, columns, "open-interest messages")
    if messages.empty:
        raise ValueError("no open-interest messages")
    quantity = messages["quantity"]
    if quantity.isna().any() or quantity.lt(0).any() or messages["trade_date"].isna().any():
        raise ValueError("open-interest messages need a trade date and a nonnegative quantity")
    ordered = messages.sort_values([*MESSAGE_KEY, "ts_recv", "sequence", "quantity"]).reset_index(
        drop=True
    )
    first_in_key = ~ordered.duplicated(MESSAGE_KEY)
    changed = first_in_key | ordered["quantity"].ne(ordered["quantity"].shift())
    out = (
        ordered.assign(run_start=ordered["ts_recv"].where(changed), changed=changed)
        .groupby(MESSAGE_KEY, sort=False, observed=True)
        .agg(
            open_interest=("quantity", "first"),
            ts_recv=("ts_recv", "first"),
            open_interest_last=("quantity", "last"),
            last_changed_at=("run_start", "last"),
            oi_messages=("quantity", "size"),
            oi_values=("changed", "sum"),
            ref_date_inferred=("ref_date_inferred", "any"),
        )
        .reset_index()
    )
    return out.assign(
        available_at=out["ts_recv"],
        oi_revised=out["oi_values"].gt(1),
        open_interest=out["open_interest"].astype("int64"),
        open_interest_last=out["open_interest_last"].astype("int64"),
        oi_messages=out["oi_messages"].astype("int64"),
        oi_values=out["oi_values"].astype("int64"),
    )


def attach_definitions(open_interest: pd.DataFrame, definitions: pd.DataFrame) -> pd.DataFrame:
    """Join each row to the definition version known when its statistic arrived.

    Args:
        open_interest: Output of `collapse_open_interest`.
        definitions: Output of `map_product_definitions` for any products.

    Returns:
        Every input row with the definition terms of the latest version with
        `definition_at <= ts_recv` for the same root, instrument ID and raw
        symbol (deleted versions are excluded, so a message after a deletion
        keeps the last version that was listed). `reject` is null for usable
        rows, otherwise `no_definition` (no version yet received),
        `after_expiry` (trade date after the Chicago expiry date) or
        `before_trade_date` (received before the trade date began in UTC).
    """
    _require(open_interest, [*MESSAGE_KEY, "ts_recv"], "open interest")
    terms = [
        "definition_at",
        "family",
        "weekday_label",
        "series",
        "side",
        "strike_px",
        "expiry_at",
        "expiry_date",
        "underlying",
        "underlying_id",
        "listed_from",
    ]
    _require(definitions, [*INSTRUMENT_KEY, *terms], "definitions")
    right = definitions[[*INSTRUMENT_KEY, *terms]].sort_values("definition_at", kind="stable")
    left = open_interest.sort_values("ts_recv", kind="stable")
    merged = pd.merge_asof(
        left,
        right,
        left_on="ts_recv",
        right_on="definition_at",
        by=INSTRUMENT_KEY,
        direction="backward",
        allow_exact_matches=True,
    )
    day_start = pd.to_datetime(merged["trade_date"]).dt.tz_localize("UTC")
    reject = np.select(
        [
            merged["definition_at"].isna().to_numpy(dtype=bool),
            (merged["trade_date"] > merged["expiry_date"]).fillna(False).to_numpy(dtype=bool),
            merged["ts_recv"].lt(day_start).to_numpy(dtype=bool),
        ],
        ["no_definition", "after_expiry", "before_trade_date"],
        default="",
    )
    return merged.assign(reject=pd.Series(reject, index=merged.index).replace("", None))


def resolve_duplicate_ids(rows: pd.DataFrame) -> pd.DataFrame:
    """Keep one listing per trade date, series, expiry, underlying, strike and side.

    The most recently listed definition wins, then the latest definition
    receipt, instrument ID and raw symbol (the `option_iv` chain rule).
    `duplicate_ids` counts the listings that shared the strike key and
    `duplicate_open_interest` sums the first-received OI of the dropped ones.
    The kept row keeps its own `available_at`.
    """
    _require(
        rows,
        [*STRIKE_KEY, "listed_from", "definition_at", "instrument_id", "raw_symbol"],
        "rows",
    )
    ordered = rows.sort_values(
        [*STRIKE_KEY, "listed_from", "definition_at", "instrument_id", "raw_symbol"],
        ascending=[True] * len(STRIKE_KEY) + [False] * 4,
        kind="stable",
    )
    groups = ordered.groupby(STRIKE_KEY, sort=False, observed=True)
    counts = groups["open_interest"].transform("size")
    total = groups["open_interest"].transform("sum")
    kept = ordered.loc[~ordered.duplicated(STRIKE_KEY)]
    return kept.assign(
        duplicate_ids=counts.loc[kept.index].astype("int64"),
        duplicate_open_interest=(total - ordered["open_interest"]).loc[kept.index].astype("int64"),
    ).reset_index(drop=True)


def _modal_step(strikes: pd.Series) -> float:
    levels = np.unique(np.round(strikes.to_numpy(dtype=np.float64) * 128.0)) / 128.0
    steps = np.diff(levels)
    if steps.size == 0:
        return np.nan
    values, counts = np.unique(steps, return_counts=True)
    return float(values[np.argmax(counts)])


def expiry_table(definitions: pd.DataFrame) -> pd.DataFrame:
    """Summarize each listed series and expiry from all mapped definition versions.

    Returns:
        One row per family, root, series, UTC `expiry_at` and dated underlying:
        weekday label, Chicago `expiry_date` (taken as the last trade date),
        its weekday, first `listed_from`, listing length in calendar days,
        listed strikes and the modal adjacent strike step in points.
        `expiry_versions` > 1 marks a series whose expiry changed between
        definition versions (each expiry gets its own row).
    """
    _require(
        definitions,
        [*SERIES_KEY, "weekday_label", "expiry_date", "listed_from", "strike_px", "instrument_id"],
        "definitions",
    )
    grouped = definitions.groupby(SERIES_KEY, sort=True, observed=True)
    out = grouped.agg(
        weekday_label=("weekday_label", "first"),
        expiry_date=("expiry_date", "first"),
        listed_from=("listed_from", "min"),
        definition_versions=("instrument_id", "size"),
        instruments=("instrument_id", "nunique"),
        listed_strikes=("strike_px", "nunique"),
    )
    out["strike_step_px"] = grouped["strike_px"].apply(_modal_step)
    out = out.reset_index()
    expiry = pd.to_datetime(out["expiry_date"])
    versions = out.groupby(
        ["family", "option_root", "series", "underlying", "underlying_id"], observed=True
    )["expiry_at"].transform("nunique")
    return out.assign(
        last_trade_date=out["expiry_date"],
        expiry_weekday=expiry.dt.day_name().str.lower(),
        listing_days=(out["expiry_at"] - out["listed_from"]).dt.total_seconds() / 86_400.0,
        expiry_versions=versions.astype("int64"),
    )


def next_session(trade_dates: pd.Series, sessions: pd.Series) -> pd.Series:
    """Return the first session date strictly after each trade date (null past the end)."""
    calendar = np.sort(pd.to_datetime(pd.Series(sessions.unique())).to_numpy())
    days = pd.to_datetime(trade_dates).to_numpy()
    position = np.searchsorted(calendar, days, side="right")
    found = position < calendar.size
    values = np.where(
        found, calendar[np.minimum(position, calendar.size - 1)], np.datetime64("NaT", "ns")
    )
    return pd.Series(pd.to_datetime(values).date, index=trade_dates.index).where(found, None)


def receipt_hours(available_at: pd.Series, session_date: pd.Series) -> pd.Series:
    """Hours from New York midnight that starts `session_date` to `available_at`.

    For example 8.0 is 08:00 ET on the next session and -2.5 is 21:30 ET the
    evening before it.
    """
    midnight = pd.to_datetime(session_date).dt.tz_localize(NEW_YORK, ambiguous="NaT")
    return (available_at - midnight.dt.tz_convert("UTC")).dt.total_seconds() / 3_600.0


def _share_below(hours: pd.Series, limit: float) -> pd.Series:
    """1.0 below the limit, 0.0 at or above it, null without a next session."""
    return hours.lt(limit).astype("float64").where(hours.notna())


def coverage_table(rows: pd.DataFrame, sessions: pd.DataFrame) -> pd.DataFrame:
    """Count series, expiry days, strikes and receipt times by family, label and year.

    Args:
        rows: Panel rows (one year or more) with STRIKE_KEY, `weekday_label`,
            `expiry_date`, `open_interest` and `available_at`.
        sessions: `family` and `trade_date` of every futures settlement session.

    Returns:
        Per family, weekday label and trade-date year: rows, series, expiry
        dates inside the year, series-days, mean strikes with OI > 0 per
        series-day, share of rows with OI > 0, median series-day total OI,
        receipt hours relative to the next session's New York midnight (null after
        the last session)
        (median, 95th percentile, and the series-day maximum's 95th
        percentile), shares of first values received before 08:00 and 10:00 ET,
        the share whose last value was known before 10:00 ET and the share revised.
    """
    _require(
        rows,
        [
            *STRIKE_KEY,
            "weekday_label",
            "expiry_date",
            "open_interest",
            "available_at",
            "last_changed_at",
            "oi_revised",
        ],
        "rows",
    )
    parts = []
    for family, chunk in rows.groupby("family", sort=True, observed=True):
        calendar = sessions.loc[sessions["family"].eq(family), "trade_date"]
        parts.append(chunk.assign(next_session=next_session(chunk["trade_date"], calendar)))
    frame = pd.concat(parts)
    positive = frame["open_interest"].gt(0)
    frame = frame.assign(
        year=pd.to_datetime(frame["trade_date"]).dt.year,
        receipt_h=receipt_hours(frame["available_at"], frame["next_session"]),
        last_h=receipt_hours(frame["last_changed_at"], frame["next_session"]),
        positive=positive,
        positive_strike=frame["strike_px"].where(positive),
        series_id=frame.groupby(["option_root", "series", "expiry_at"], observed=True).ngroup(),
    )
    group = ["family", "weekday_label", "year"]
    day_key = [*group, "trade_date", "series_id"]
    days = (
        frame.groupby(day_key, observed=True)
        .agg(
            strikes=("positive_strike", "nunique"),
            total_oi=("open_interest", "sum"),
            last_h=("receipt_h", "max"),
        )
        .reset_index()
    )
    expiring = frame.loc[
        pd.to_datetime(frame["expiry_date"]).dt.year.eq(frame["year"]), [*group, "expiry_date"]
    ]
    receipt = frame.groupby(group, observed=True)["receipt_h"]
    out = frame.groupby(group, observed=True).agg(
        rows=("open_interest", "size"),
        series=("series_id", "nunique"),
        positive_share=("positive", "mean"),
        receipt_median_h=("receipt_h", "median"),
        first_trade_date=("trade_date", "min"),
    )
    out["receipt_p95_h"] = receipt.quantile(0.95)
    keys = [frame[c] for c in group]
    out["before_0800"] = _share_below(frame["receipt_h"], 8.0).groupby(keys).mean()
    out["before_1000"] = _share_below(frame["receipt_h"], 10.0).groupby(keys).mean()
    out["last_before_1000"] = _share_below(frame["last_h"], 10.0).groupby(keys).mean()
    out["revised_share"] = frame["oi_revised"].groupby([frame[c] for c in group]).mean()
    day_groups = days.groupby(group, observed=True)
    per_day = day_groups.agg(
        series_days=("strikes", "size"),
        strikes_per_series_day=("strikes", "mean"),
        median_series_day_oi=("total_oi", "median"),
    )
    per_day["complete_p95_h"] = day_groups["last_h"].quantile(0.95)
    per_day["complete_before_1000"] = (
        _share_below(days["last_h"], 10.0).groupby([days[c] for c in group]).mean()
    )
    expiries = expiring.groupby(group, observed=True)["expiry_date"].nunique().rename("expiry_days")
    return (
        out.join(per_day)
        .join(expiries)
        .reset_index()
        .assign(expiry_days=lambda d: d["expiry_days"].fillna(0).astype("int64"))
    )
