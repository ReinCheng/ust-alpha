"""Run the frozen SWSP-1 development card and its three secondaries."""

import csv
import hashlib
import json
import math
from collections import Counter
from dataclasses import asdict, dataclass
from datetime import UTC, date, timedelta
from pathlib import Path
from typing import Final, TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from numpy.typing import ArrayLike, NDArray
from statsmodels.stats.multitest import multipletests

from ustalpha.book import ledger
from ustalpha.config import DATA_DIR
from ustalpha.data import store
from ustalpha.data.frames import utc_frame
from ustalpha.data.gsw import PUBLICATION_LAG_WEEKDAYS
from ustalpha.data.stir_strip import USD_PER_BP
from ustalpha.eval.desk_cost import DECISION_K
from ustalpha.eval.desk_cost import load as load_desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series, futures_yield_change_bp
from ustalpha.risk.pca import daily_yield_changes_bp, factor_returns, rolling_pca
from ustalpha.ta.stats import SUBPERIODS, nw_se, nw_t

type Floats = NDArray[np.float64]
type Ints = NDArray[np.int64]
type Bools = NDArray[np.bool_]

DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
START_UTC: Final = pd.Timestamp(DEV_START, tz=UTC)
END_UTC: Final = pd.Timestamp(DEV_END + timedelta(days=1), tz=UTC)
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "codex-r0-20261207"
COST_ID: Final = "desk-v1+tick-v1"
DV01_USD: Final = DECISION_K * 1_000
STIR_DV01_USD: Final = USD_PER_BP["GE"]
FEE_USD_PER_CONTRACT_SIDE: Final = 1.25
SPREAD_WINDOW: Final = 504
DEALER_WINDOW: Final = 52
DEALER_WARMUP_WEEKS: Final = DEALER_WINDOW + 4  # Include the publication lag at the first Friday.
NW_LAG: Final = 10
VALIDATION_YEARS: Final = 4.0
PLAUSIBLE_MOVE_BP: Final = 5.0  # Gap scan, upper end of the ex-ante 2-5 bp range.
ROOTS: Final = ("ZT", "ZF", "ZN")
REGIMES: Final = {"2010-15": (2010, 2015), "2016-18": (2016, 2018)}
COUPON_KEYS: Final = {
    "SBP2013": ("PDPUSGCS3LNOP", "PDPUSGCS36NOP", "PDPUSGCS611NOP", "PDPUSGCSM11NOP"),
    "SBN2013": (
        "PDPOSGSC-L2",
        "PDPOSGSC-G2L3",
        "PDPOSGSC-G3L6",
        "PDPOSGSC-G6L7",
        "PDPOSGSC-G7L11",
        "PDPOSGSC-G11",
    ),
    "SBN2015": (
        "PDPOSGSC-L2",
        "PDPOSGSC-G2L3",
        "PDPOSGSC-G3L6",
        "PDPOSGSC-G6L7",
        "PDPOSGSC-G7L11",
        "PDPOSGSC-G11",
    ),
}  # FR 2004 nominal fixed-coupon maturity buckets, verified against the local release table.

TREASURY_SQL: Final = """
    WITH marks AS (
        SELECT root, session_date AS day, instrument_id, symbol, close AS close_px,
               ts AS bar_start, available_at AS bar_end, degraded,
               count(*) OVER (PARTITION BY root, session_date) AS eligible_minutes
        FROM rates_1m
        WHERE root IN ('ZT', 'ZF', 'ZN') AND year BETWEEN 2010 AND 2018
          AND session_date BETWEEN $start_day AND $end_day
          AND ts >= $start_at AND available_at < $end_at
          AND ts >= timezone('America/New_York', session_date::TIMESTAMP + INTERVAL 14 HOURS)
          AND ts < timezone('America/New_York', session_date::TIMESTAMP + INTERVAL 15 HOURS)
          AND available_at <= timezone(
              'America/New_York', session_date::TIMESTAMP + INTERVAL 15 HOURS
          )
        QUALIFY row_number() OVER (PARTITION BY root, session_date ORDER BY ts DESC) = 1
    )
    SELECT * FROM marks ORDER BY root, day
"""


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """The tenor, expression and exit policy of one frozen candidate."""

    candidate_id: str
    tenor: int = 5
    root: str = "ZF"
    quarters: int = 20
    dealer: bool = True
    hold: int = 15
    z_exit: bool = True


VARIANTS: Final = (
    Variant(candidate_id="SWSP-1/H1/base"),
    Variant(candidate_id="SWSP-1/S1/2y", tenor=2, root="ZT", quarters=8),
    Variant(candidate_id="SWSP-1/S2/nodealer", dealer=False),
    Variant(candidate_id="SWSP-1/S3/30session", hold=30, z_exit=False),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Bounded development inputs with UTC timestamps and native quote units."""

    treasury: pd.DataFrame
    rolls: pd.DataFrame
    spreads: pd.DataFrame
    dealer: pd.DataFrame
    strip: pd.DataFrame
    curve: pd.DataFrame
    eom: pd.DataFrame


@dataclass(frozen=True, slots=True, kw_only=True)
class Strip:
    """Dated GE prices and ticks in IMM points, plus the known entry position map."""

    prices_px: pd.DataFrame
    ticks_px: pd.DataFrame
    entries: pd.DataFrame
    expiry: pd.Series[pd.Timestamp]


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """The marked calendar for one Treasury root and the shared dated strip."""

    days: pd.DatetimeIndex
    marks_at: pd.DatetimeIndex
    treasury_px: Floats
    dv01_bp: Floats
    roll_days: pd.DatetimeIndex
    strip: Strip


@dataclass(frozen=True, slots=True, kw_only=True)
class Ticket:
    """One signal's dated contracts, marked fill indexes and fixed-size strip costs."""

    friday: pd.Timestamp
    side: int
    marks: Ints
    strip_keys: tuple[str, ...]
    strip_entry_bp: float
    strip_exit_bp: float
    exit_reason: str

    @property
    def entry(self) -> int:
        """Index of the first fill mark."""
        return int(self.marks[0])

    @property
    def exit(self) -> int:
        """Index of the last fill mark."""
        return int(self.marks[-1])


@dataclass(frozen=True, slots=True, kw_only=True)
class Orders:
    """Executable tickets and counts on the Friday decision clock."""

    tickets: tuple[Ticket, ...]
    ready_fridays: pd.DatetimeIndex
    censored_fridays: pd.DatetimeIndex
    diagnostics: dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Pnl:
    """Gross and net bp per USD 3,000 DV01, with sessions by tickets."""

    gross_bp: Floats
    net_bp: Floats


def mark_times(days: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Translate UTC session-date labels into 15:00 New York instants in UTC."""
    local = days.tz_convert(UTC).tz_localize(None) + pd.Timedelta(hours=15)
    return local.tz_localize(NY).tz_convert(UTC)


def _read_curve(path: Path) -> pd.DataFrame:
    columns = [f"SVENPY{year:02d}" for year in range(1, 9)]
    lag = pd.offsets.BDay(PUBLICATION_LAG_WEEKDAYS)
    first_day = DEV_START - timedelta(days=60)
    final_day = (pd.Timestamp(DEV_END) - lag).date()
    selected: list[tuple[date, list[str]]] = []
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source)
        head = next(row for row in rows if row and row[0].strip().upper() == "DATE")
        indexes = [head.index(column) for column in columns]
        for row in rows:
            observed = date.fromisoformat(row[0])
            if first_day <= observed <= final_day:
                selected.append((observed, [row[index] for index in indexes]))
            if observed >= final_day:
                break
    frame = pd.DataFrame([values for _, values in selected], columns=columns)
    curve: pd.DataFrame = frame.apply(pd.to_numeric, errors="coerce")
    observed_at = pd.to_datetime([day for day, _ in selected], utc=True)
    published_at = observed_at + lag
    if curve.empty or observed_at.has_duplicates or not observed_at.is_monotonic_increasing:
        msg = "GSW has no unique ascending development observations"
        raise ValueError(msg)
    # The risk library joins strictly before the session label. This label admits a curve
    # published by 00:00 UTC on the session date, while preserving its actual observation date.
    return curve.assign(
        observed_on=observed_at,
        published_at=published_at,
        date=published_at - pd.Timedelta(days=1),
    )


def read_inputs() -> Inputs:
    """Read panel v2 marks and bounded source rows through the configured local data store."""
    bounds = {
        "start_day": DEV_START,
        "end_day": DEV_END,
        "start_at": START_UTC,
        "end_at": END_UTC,
    }
    with store.connect(data=DATA_DIR, panel_version="v2") as con:
        treasury = con.execute(TREASURY_SQL, bounds).df()
        rolls = con.execute(
            """
            SELECT root, session_date AS day, front_id, front_symbol, rolled
            FROM rolls WHERE root IN ('ZT', 'ZF', 'ZN')
               AND session_date BETWEEN ? AND ?
            ORDER BY root, day
            """,
            [DEV_START, DEV_END],
        ).df()
        spreads = con.execute(
            """
            SELECT date AS day, tenor_years, spread_bp, swap_available_at, treasury_available_at
            FROM read_parquet(?, hive_partitioning = true)
            WHERE year BETWEEN 2010 AND 2018 AND date >= ? AND date < ?
              AND primary_benchmark AND mark = '15:00' AND treasury_source = 'gsw'
              AND tenor_years IN (2, 5) AND swap_available_at < ? AND treasury_available_at < ?
            ORDER BY tenor_years, day
            """,
            [
                str(DATA_DIR / "swaps/v1/swap_spread/year=*/*.parquet"),
                START_UTC,
                END_UTC,
                END_UTC,
                END_UTC,
            ],
        ).df()
        dealer = con.execute(
            """
            SELECT asof_date AS day, keyid, series_break, value_usd_mn, available_at
            FROM read_parquet(?)
            WHERE asof_date >= ? AND asof_date < ? AND available_at < ?
              AND keyid IN (SELECT unnest(?::VARCHAR[]))
            ORDER BY day, keyid
            """,
            [
                str(DATA_DIR / "funding/nyfed_primary_dealer.parquet"),
                START_UTC - pd.Timedelta(weeks=DEALER_WARMUP_WEEKS),
                END_UTC,
                END_UTC,
                sorted({key for keys in COUPON_KEYS.values() for key in keys}),
            ],
        ).df()
        strip = con.execute(
            """
            SELECT trade_date AS day, contract_key, forward_position, tick_px, last_trade_date,
                definition_at,
                CASE WHEN settle_at < $end_at THEN settle_px END AS settle_px,
                CASE WHEN settle_at < $end_at THEN settle_at END AS settle_at
            FROM read_parquet($strip, hive_partitioning = true)
            WHERE year BETWEEN 2010 AND 2018 AND trade_date BETWEEN $start_day AND $end_day
              AND family = 'quarterly' AND definition_at < $end_at
            ORDER BY day, forward_position
            """,
            {
                "strip": str(DATA_DIR / "features/v1/stir_strip/root=GE/year=*/part.parquet"),
                "start_day": DEV_START,
                "end_day": DEV_END,
                "end_at": END_UTC,
            },
        ).df()
        eom = con.execute(
            """
            SELECT session_date AS day, net_bp
            FROM read_parquet(?)
            WHERE sleeve = 'EOM-1' AND "window" = ? AND session_date BETWEEN ? AND ?
            ORDER BY day
            """,
            [
                str(DATA_DIR / "book/v1/daily_streams.parquet"),
                ledger.DEVELOPMENT,
                DEV_START,
                DEV_END,
            ],
        ).df()
    return Inputs(
        treasury=_with_utc_day(treasury),
        rolls=_with_utc_day(rolls),
        spreads=_with_utc_day(
            spreads.assign(
                available_at=spreads[["swap_available_at", "treasury_available_at"]].max(axis=1),
            )
        ),
        dealer=_with_utc_day(dealer),
        strip=_with_utc_day(strip),
        curve=_read_curve(DATA_DIR / "curves/feds200628.csv"),
        eom=_with_utc_day(eom),
    )


def _with_utc_day(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty:
        msg = f"No development observations for local source with columns {list(frame.columns)}"
        raise ValueError(msg)
    day = pd.to_datetime(frame["day"], utc=True)
    if day.isna().any() or not (day.eq(day.dt.normalize()) & day.lt(END_UTC)).all():
        msg = "Expected valid UTC-midnight source dates through development only"
        raise ValueError(msg)
    return utc_frame(frame.assign(day=day))


def _tables(inputs: Inputs) -> dict[str, tuple[pd.DataFrame, str]]:
    return {
        "treasury_15_marks": (inputs.treasury, "day"),
        "treasury_roll_calendar": (inputs.rolls, "day"),
        "swap_spreads": (inputs.spreads, "day"),
        "dealer_coupon_buckets": (inputs.dealer, "day"),
        "ge_quarterly_strip": (inputs.strip, "day"),
        "gsw_dv01_observations": (inputs.curve, "observed_on"),
        "eom1_h1_development_sleeve": (inputs.eom, "day"),
    }


class Coverage(TypedDict):
    """Number of retained source records and final observation date."""

    rows: int
    last_date: str


def input_coverage(inputs: Inputs) -> dict[str, Coverage]:
    """Return row counts and the last observation date for each bounded source."""
    return {
        name: {"rows": len(frame), "last_date": pd.Timestamp(frame[day].max()).date().isoformat()}
        for name, (frame, day) in _tables(inputs).items()
    }


def build_strip(quotes: pd.DataFrame) -> Strip:
    """Pivot dated GE settlements without shifting positions after missing marks."""
    expiry = quotes.assign(expiry=pd.to_datetime(quotes["last_trade_date"], utc=True))
    if (
        expiry.duplicated(["day", "contract_key"]).any()
        or expiry.groupby("contract_key")["expiry"].nunique().ne(1).any()
    ):
        msg = "A GE contract has a duplicate mark or an inconsistent last trade date"
        raise ValueError(msg)
    known_definition = quotes["definition_at"].le(mark_times(pd.DatetimeIndex(quotes["day"])))
    usable = quotes["settle_px"].gt(0) & quotes["tick_px"].gt(0) & quotes["settle_at"].notna()
    tradable = usable & known_definition & expiry["expiry"].gt(expiry["day"])
    positions = quotes.loc[tradable & quotes["forward_position"].notna()]
    if positions.duplicated(["day", "forward_position"]).any():
        msg = "Multiple tradable GE contracts occupy the same dated strip position"
        raise ValueError(msg)
    return Strip(
        prices_px=quotes.pivot_table(
            index="day", columns="contract_key", values="settle_px", aggfunc="first"
        ),
        ticks_px=quotes.pivot_table(
            index="day", columns="contract_key", values="tick_px", aggfunc="first"
        ),
        entries=positions.pivot_table(
            index="day", columns="forward_position", values="contract_key", aggfunc="first"
        ),
        expiry=expiry.groupby("contract_key")["expiry"].first(),
    )


def build_market(inputs: Inputs, strip: Strip, root: str) -> Market:
    """Prepare a root's valid C1 marks and authoritative dated front-roll calendar."""
    frame = inputs.treasury.loc[inputs.treasury["root"].eq(root)]
    calendar = inputs.rolls.loc[inputs.rolls["root"].eq(root)].set_index("day")
    days = pd.DatetimeIndex(frame["day"])
    front = calendar.reindex(days)
    if (
        days.empty
        or not days.is_unique
        or not days.is_monotonic_increasing
        or not np.array_equal(front["front_id"], frame["instrument_id"])
        or not np.array_equal(front["front_symbol"], frame["symbol"])
        or not frame["close_px"].gt(0).all()
    ):
        msg = f"{root}: bad C1 marks or inconsistent dated front contract"
        raise ValueError(msg)
    return Market(
        days=days,
        marks_at=mark_times(days),
        treasury_px=frame["close_px"].to_numpy(dtype=float),
        dv01_bp=futures_dv01_bp_series(root, days, curve=inputs.curve).to_numpy(dtype=float),
        roll_days=pd.DatetimeIndex(calendar.index[calendar["rolled"]]),
        strip=strip,
    )


def coupon_inventory(raw: pd.DataFrame) -> pd.DataFrame:
    """Sum complete nominal coupon buckets in USD millions at their joint release time."""
    frames = []
    for segment, keys in COUPON_KEYS.items():
        rows = raw.loc[raw["series_break"].eq(segment) & raw["keyid"].isin(keys)]
        if rows.empty or rows.duplicated(["day", "keyid"]).any():
            msg = f"Missing or duplicated coupon data in {segment}"
            raise ValueError(msg)
        reports = rows.groupby("day")
        frames.append(
            pd.DataFrame(
                {
                    "value_usd_mn": reports["value_usd_mn"].sum(min_count=len(keys)),
                    "available_at": reports["available_at"].max(),
                    "series_break": segment,
                }
            ).reset_index()
        )
    return pd.concat(frames, ignore_index=True).sort_values("day", ignore_index=True)


def _source_order(source: pd.DataFrame) -> tuple[pd.DataFrame, pd.DatetimeIndex, Ints]:
    ordered = source.sort_values("day", ignore_index=True)
    days = pd.DatetimeIndex(ordered["day"])
    available = pd.DatetimeIndex(ordered["available_at"])
    if days.has_duplicates or days.hasnans or available.hasnans or available.tz is None:
        msg = "A point-in-time input has duplicate dates or invalid availability"
        raise ValueError(msg)
    return ordered, days, available.as_unit("ns").asi8


def spread_asof(
    source: pd.DataFrame, cutoffs: pd.DatetimeIndex, *, window: int = SPREAD_WINDOW
) -> pd.DataFrame:
    """Calculate the latest known spread's z-score against its prior available marks."""
    ordered, days, available_ns = _source_order(source)
    values_bp = ordered["spread_bp"].to_numpy(dtype=float)
    z = np.full(len(cutoffs), np.nan)
    releases_ns = np.full(len(cutoffs), pd.NaT.value, dtype=np.int64)
    observed_ns = releases_ns.copy()
    for i, cutoff_ns in enumerate(cutoffs.as_unit("ns").asi8):
        known = np.flatnonzero((available_ns <= cutoff_ns) & np.isfinite(values_bp))
        if not len(known):
            continue
        last = known[-1]
        observed_ns[i] = days[last].value
        if len(known) <= window:
            continue
        comparison = known[-(window + 1) : -1]
        history_bp = values_bp[comparison]
        sd_bp = float(history_bp.std(ddof=1))
        if sd_bp > 0:
            z[i] = (values_bp[last] - history_bp.mean()) / sd_bp
            releases_ns[i] = max(available_ns[last], available_ns[comparison].max())
    return pd.DataFrame(
        {
            "z": z,
            "latest_at": pd.to_datetime(releases_ns, utc=True),
            "observed_on": pd.to_datetime(observed_ns, utc=True),
        },
        index=cutoffs,
    )


def dealer_asof(
    source: pd.DataFrame, cutoffs: pd.DatetimeIndex, *, window: int = DEALER_WINDOW
) -> pd.DataFrame:
    """Compare known coupon inventory with a prior-week median within one reporting break."""
    ordered, days, available_ns = _source_order(source)
    inventory_usd_mn = ordered["value_usd_mn"].to_numpy(dtype=float)
    segments = ordered["series_break"].to_numpy()
    condition = np.full(len(cutoffs), np.nan)
    releases_ns = np.full(len(cutoffs), pd.NaT.value, dtype=np.int64)
    day_ns = days.as_unit("ns").asi8
    week_ns = pd.Timedelta(weeks=1).value
    for i, cutoff_ns in enumerate(cutoffs.as_unit("ns").asi8):
        known = np.flatnonzero(available_ns <= cutoff_ns)[-(window + 1) :]
        if len(known) <= window:
            continue
        latest = known[-1]
        sample_usd_mn = inventory_usd_mn[known]
        if (
            (segments[known] == segments[latest]).all()
            and (np.diff(day_ns[known]) == week_ns).all()
            and np.isfinite(sample_usd_mn).all()
        ):
            condition[i] = np.sign(sample_usd_mn[-1] - np.median(sample_usd_mn[:-1]))
            releases_ns[i] = available_ns[known].max()
    return pd.DataFrame(
        {"condition": condition, "latest_at": pd.to_datetime(releases_ns, utc=True)},
        index=cutoffs,
    )


def signal_side(z: ArrayLike, dealer: ArrayLike | None) -> Ints:
    """Return +1 for widening, -1 for narrowing and 0 for a flat Friday."""
    scores = np.asarray(z, dtype=float)
    inventory = None if dealer is None else np.asarray(dealer, dtype=float)
    widening = (scores <= -1.5) & (True if inventory is None else inventory > 0)
    narrowing = (scores >= 1.5) & (True if inventory is None else inventory < 0)
    return np.select([widening, narrowing], [1, -1], default=0)


def entry_slot(
    marks_at: pd.DatetimeIndex, decision_at: pd.Timestamp, latest_at: pd.Timestamp, delay: int = 0
) -> int:
    """Locate the first mark at or after the decision and strictly after the latest input."""
    if pd.isna(latest_at) or latest_at > decision_at:
        msg = "A decision cannot consume a missing or future publication"
        raise ValueError(msg)
    return (
        max(
            int(marks_at.searchsorted(decision_at, side="left")),
            int(marks_at.searchsorted(latest_at, side="right")),
        )
        + delay
    )


def exit_slot(
    post_entry: Ints, z: Floats, *, side: int, hold: int, z_exit: bool, boundary: str | None
) -> tuple[int, str] | None:
    """Return the exit index within the viable post-entry marks, or a same-mark boundary exit.

    The returned index addresses `post_entry`. A boundary with no later mark returns -1.
    An unsettled ticket at the development cutoff returns None.
    """
    if z_exit:
        first_hits = np.flatnonzero(side * z[post_entry[:hold]] >= -0.25)
        if len(first_hits):
            return int(first_hits[0]), "z"
    if len(post_entry) >= hold:
        return hold - 1, "horizon"
    if boundary is not None:
        return len(post_entry) - 1, boundary
    return None


def strip_contracts_per_delivery(quarters: int) -> float:
    """Return the number of GE contracts at each delivery for equal strip DV01."""
    return DV01_USD / (STIR_DV01_USD * quarters)


def strip_fill_cost_bp(dated_ticks_px: ArrayLike) -> float:
    """Half a dated tick plus fees at each delivery, in rate bp per matched strip."""
    tick_px = np.asarray(dated_ticks_px, dtype=float)
    if not len(tick_px) or not (np.isfinite(tick_px) & (tick_px > 0)).all():
        msg = "A strip fill is missing a valid dated tick"
        raise ValueError(msg)
    tick_usd = 0.5 * 100 * tick_px * STIR_DV01_USD
    return float((tick_usd + FEE_USD_PER_CONTRACT_SIDE).sum()) * (
        strip_contracts_per_delivery(len(tick_px)) / DV01_USD
    )


def spread_pnl_bp(
    side: int,
    *,
    treasury_start_px: float,
    treasury_end_px: ArrayLike,
    treasury_dv01_bp: float,
    stir_start_px: ArrayLike,
    stir_end_px: ArrayLike,
) -> Floats:
    """Return widening or narrowing P&L in yield bp per USD 3,000 of each leg's DV01."""
    treasury_yield_change_bp = futures_yield_change_bp(
        treasury_start_px, treasury_end_px, treasury_dv01_bp
    )
    stir_price_change_bp = 100 * (
        np.asarray(stir_end_px, dtype=float) - np.asarray(stir_start_px, dtype=float)
    ).mean(axis=-1)
    return np.asarray(-side * (treasury_yield_change_bp + stir_price_change_bp), dtype=float)


def _roll_bounds(
    market: Market, entry: int, keys: tuple[str, ...]
) -> tuple[pd.Timestamp, pd.Timestamp, str | None]:
    day = market.days[entry]
    slot = int(market.roll_days.searchsorted(day, side="right"))
    previous_roll = market.roll_days[slot - 1] if slot else START_UTC
    next_roll = market.roll_days[slot] if slot < len(market.roll_days) else END_UTC
    expiry = min(market.strip.expiry.loc[list(keys)])
    boundary = min(next_roll, expiry)
    if boundary >= END_UTC:
        return previous_roll, END_UTC, None
    return previous_roll, boundary, "treasury_roll" if next_roll <= expiry else "ge_expiry"


def _schedule_ticket(
    variant: Variant,
    market: Market,
    *,
    entry: int,
    friday: pd.Timestamp,
    side: int,
    keys: tuple[str, ...],
    z: Floats,
) -> Ticket | None:
    _, boundary, reason = _roll_bounds(market, entry, keys)
    end = int(market.days.searchsorted(boundary))
    observed = market.strip.prices_px.reindex(index=market.days[entry + 1 : end], columns=keys)
    ticks = market.strip.ticks_px.reindex(index=observed.index, columns=keys)
    marked = observed.gt(0).all(axis=1) & ticks.gt(0).all(axis=1)
    post_entry = np.flatnonzero(marked.to_numpy()) + entry + 1
    choice = exit_slot(
        post_entry, z, side=side, hold=variant.hold, z_exit=variant.z_exit, boundary=reason
    )
    if choice is None:
        return None
    last, exit_reason = choice
    marks = np.r_[np.int64(entry), post_entry[: last + 1]]
    ends = market.strip.ticks_px.loc[market.days[marks[[0, -1]]], list(keys)]
    return Ticket(
        friday=friday,
        side=side,
        marks=marks,
        strip_keys=keys,
        strip_entry_bp=strip_fill_cost_bp(ends.iloc[0]),
        strip_exit_bp=strip_fill_cost_bp(ends.iloc[1]),
        exit_reason=exit_reason,
    )


def plan_orders(
    variant: Variant,
    market: Market,
    friday_spread: pd.DataFrame,
    dealer: pd.DataFrame,
    exit_z: Floats,
    *,
    delay: int = 0,
) -> Orders:
    """Apply the Friday rule and mark clock using publication times and dated quote coverage."""
    scores = friday_spread["z"].to_numpy(dtype=float)
    condition = dealer["condition"].to_numpy(dtype=float) if variant.dealer else None
    latest = friday_spread["latest_at"]
    if variant.dealer:
        latest = pd.concat([latest, dealer["latest_at"]], axis=1).max(axis=1)
    ready = np.isfinite(scores)
    if condition is not None:
        ready &= np.isfinite(condition)
    fridays = pd.DatetimeIndex(friday_spread.index)
    positions = market.strip.entries.reindex(
        index=market.days, columns=range(1, variant.quarters + 1)
    )
    complete = np.flatnonzero(positions.notna().all(axis=1).to_numpy())
    fill_marks_at = market.marks_at[complete]
    sides = signal_side(scores, condition)
    tickets: list[Ticket] = []
    censored: list[pd.Timestamp] = []
    unfilled = 0
    for signal_index in np.flatnonzero(sides):
        trigger = int(signal_index)
        friday = fridays[trigger]
        slot = entry_slot(fill_marks_at, friday, pd.Timestamp(latest.iloc[trigger]), delay)
        if slot >= len(complete):
            unfilled += 1
            censored.append(friday)
            continue
        entry = int(complete[slot])
        ticket = _schedule_ticket(
            variant,
            market,
            entry=entry,
            friday=friday,
            side=int(sides[trigger]),
            keys=tuple(positions.iloc[entry]),
            z=exit_z,
        )
        if ticket is None:
            censored.append(friday)
        else:
            tickets.append(ticket)
    entry_days = [(market.marks_at[t.entry].date() - t.friday.date()).days for t in tickets]
    ready_days = pd.DatetimeIndex(fridays[ready].tz_convert(NY).date, tz=UTC)
    age_days = ready_days - pd.DatetimeIndex(friday_spread.loc[ready, "observed_on"])
    return Orders(
        tickets=tuple(tickets),
        ready_fridays=fridays[ready],
        censored_fridays=pd.DatetimeIndex(censored, tz=UTC),
        diagnostics={
            "calendar_fridays": len(fridays),
            "fridays_with_spread_z": int(np.isfinite(scores).sum()),
            "fridays_with_dealer_median": int(dealer["condition"].notna().sum()),
            "ready_fridays": int(ready.sum()),
            "first_ready_friday": fridays[ready][0].date().isoformat() if ready.any() else None,
            "latest_spread_observation_age_days_median": (
                float(np.median(age_days.days)) if ready.any() else None
            ),
            "joint_entry_marks": len(complete),
            "widening_triggers": int((sides == 1).sum()),
            "narrowing_triggers": int((sides == -1).sum()),
            "unfilled_at_cutoff": unfilled,
            "filled_but_exit_censored": len(censored) - unfilled,
            "censored_decision_dates": [day.date().isoformat() for day in censored],
            "exit_counts": dict(Counter(t.exit_reason for t in tickets)),
            "same_friday_entries": entry_days.count(0),
            "max_entry_delay_calendar_days": max(entry_days, default=None),
            "max_holding_marked_sessions": max((len(t.marks) - 1 for t in tickets), default=None),
            "skipped_joint_marks_while_held": sum(
                t.exit - t.entry + 1 - len(t.marks) for t in tickets
            ),
        },
    )


class CostSummary(TypedDict):
    """Paid round trips in bp at the frozen decision size."""

    tickets: int
    strip_bp_mean: float | None
    strip_bp_min: float | None
    strip_bp_max: float | None
    total_bp_mean: float | None
    total_bp_min: float | None
    total_bp_max: float | None
    strip_mean_over_one_third_of_plausible_move: bool | None


def round_trip(orders: Orders, treasury_bp: float) -> CostSummary:
    """Summarise charged strip and combined round trips before scoring returns."""
    strip_bp = [t.strip_entry_bp + t.strip_exit_bp for t in orders.tickets]
    mean_bp = float(np.mean(strip_bp)) if strip_bp else None
    low_bp = min(strip_bp, default=None)
    high_bp = max(strip_bp, default=None)
    return {
        "tickets": len(strip_bp),
        "strip_bp_mean": mean_bp,
        "strip_bp_min": low_bp,
        "strip_bp_max": high_bp,
        "total_bp_mean": _add_cost(mean_bp, treasury_bp),
        "total_bp_min": _add_cost(low_bp, treasury_bp),
        "total_bp_max": _add_cost(high_bp, treasury_bp),
        "strip_mean_over_one_third_of_plausible_move": (
            None if mean_bp is None else mean_bp > PLAUSIBLE_MOVE_BP / 3
        ),
    }


def _add_cost(strip_bp: float | None, treasury_bp: float) -> float | None:
    return None if strip_bp is None else strip_bp + treasury_bp


def _ticket_value(market: Market, ticket: Ticket, rows: Ints) -> Floats:
    strip_px = market.strip.prices_px.reindex(
        index=market.days[rows], columns=ticket.strip_keys
    ).to_numpy(dtype=float)
    entry_strip_px = market.strip.prices_px.loc[
        market.days[ticket.entry], list(ticket.strip_keys)
    ].to_numpy(dtype=float)
    return spread_pnl_bp(
        ticket.side,
        treasury_start_px=float(market.treasury_px[ticket.entry]),
        treasury_end_px=market.treasury_px[rows],
        treasury_dv01_bp=float(market.dv01_bp[ticket.entry]),
        stir_start_px=entry_strip_px,
        stir_end_px=strip_px,
    )


def mark_pnl(market: Market, orders: Orders, treasury_round_trip_bp: float) -> Pnl:
    """Accrue fixed-contract mark changes and charge costs only on the two fill dates."""
    gross = np.zeros((len(market.days), len(orders.tickets)))
    paid = np.zeros_like(gross)
    for column, ticket in enumerate(orders.tickets):
        value_bp = _ticket_value(market, ticket, ticket.marks)
        if not np.isfinite(value_bp).all():
            msg = "A marked, executable ticket has a missing price"
            raise ValueError(msg)
        gross[ticket.marks, column] = np.diff(value_bp, prepend=0.0)
        paid[ticket.entry, column] += treasury_round_trip_bp / 2 + ticket.strip_entry_bp
        paid[ticket.exit, column] += treasury_round_trip_bp / 2 + ticket.strip_exit_bp
    return Pnl(gross_bp=gross, net_bp=gross - paid)


def _finite(value: float) -> float | None:
    return float(value) if math.isfinite(value) else None


def _divide(numerator: float, denominator: float) -> float | None:
    return _finite(numerator / denominator) if denominator else None


class Performance(TypedDict):
    """Session, Friday and trade metrics for one development cut."""

    sessions: int
    trades: int
    eligible_fridays: int | None
    flat_fridays: int | None
    gross_bp_per_eligible_friday: float | None
    net_bp_per_eligible_friday: float | None
    gross_total_bp: float
    net_total_bp: float
    gross_bp_per_day: float | None
    net_bp_per_day: float | None
    gross_bp_per_trade: float | None
    net_bp_per_trade: float | None
    mean_paid_round_trip_bp: float | None
    gross_to_round_trip: float | None
    gross_daily_t: float | None
    net_daily_t: float | None
    net_daily_sd_bp: float | None
    net_trade_sd_bp: float | None
    net_trade_hit_rate: float | None
    treasury_order_sides: int
    strip_contract_sides: int
    gross_dv01_turnover_usd_per_bp: float


def summarize(
    pnl: Pnl,
    orders: Orders,
    daily_mask: Bools,
    trade_mask: Bools,
    *,
    eligible: int | None = None,
    book_all_trades: bool = False,
) -> Performance:
    """Summarise bp and turnover on the chosen mark dates and completed decision tickets."""
    book = np.ones(len(orders.tickets), dtype=bool) if book_all_trades else trade_mask
    gross_trade = pnl.gross_bp[:, trade_mask].sum()
    net_by_trade = pnl.net_bp[:, trade_mask].sum(axis=0)
    net_trade = net_by_trade.sum()
    n_trades = int(trade_mask.sum())
    gross_daily = pnl.gross_bp[np.ix_(daily_mask, book)].sum(axis=1)
    net_daily = pnl.net_bp[np.ix_(daily_mask, book)].sum(axis=1)
    n_days = len(net_daily)
    trade_turnover = sum(
        int(daily_mask[t.entry]) + int(daily_mask[t.exit])
        for t, include in zip(orders.tickets, book, strict=True)
        if include
    )
    return {
        "sessions": n_days,
        "trades": n_trades,
        "eligible_fridays": eligible,
        "flat_fridays": None if eligible is None else eligible - n_trades,
        "gross_bp_per_eligible_friday": (
            _divide(gross_trade, eligible) if eligible is not None else None
        ),
        "net_bp_per_eligible_friday": (
            _divide(net_trade, eligible) if eligible is not None else None
        ),
        "gross_total_bp": float(gross_daily.sum()),
        "net_total_bp": float(net_daily.sum()),
        "gross_bp_per_day": _divide(gross_daily.sum(), n_days),
        "net_bp_per_day": _divide(net_daily.sum(), n_days),
        "gross_bp_per_trade": _divide(gross_trade, n_trades),
        "net_bp_per_trade": _divide(net_trade, n_trades),
        "mean_paid_round_trip_bp": _divide(gross_trade - net_trade, n_trades),
        "gross_to_round_trip": _divide(gross_trade, gross_trade - net_trade),
        "gross_daily_t": _finite(nw_t(gross_daily, lag=NW_LAG)),
        "net_daily_t": _finite(nw_t(net_daily, lag=NW_LAG)),
        "net_daily_sd_bp": float(net_daily.std(ddof=1)) if n_days > 1 else None,
        "net_trade_sd_bp": float(net_by_trade.std(ddof=1)) if n_trades > 1 else None,
        "net_trade_hit_rate": _divide(int((net_by_trade > 0).sum()), n_trades),
        "treasury_order_sides": trade_turnover,
        "strip_contract_sides": trade_turnover * round(DV01_USD / STIR_DV01_USD),
        "gross_dv01_turnover_usd_per_bp": 2 * DV01_USD * trade_turnover,
    }


def _calendar_cut(pnl: Pnl, market: Market, orders: Orders, lo: int, hi: int) -> Performance:
    decision_year = np.array([t.friday.year for t in orders.tickets], dtype=np.int64)
    ready_year = orders.ready_fridays.year
    censored_year = orders.censored_fridays.year
    daily = np.asarray((market.days.year >= lo) & (market.days.year <= hi), dtype=bool)
    eligible = int(((ready_year >= lo) & (ready_year <= hi)).sum()) - int(
        ((censored_year >= lo) & (censored_year <= hi)).sum()
    )
    trades = (decision_year >= lo) & (decision_year <= hi)
    # The daily tape keeps P&L on its accrual date, including entries in another year.
    return summarize(pnl, orders, daily, trades, eligible=eligible, book_all_trades=True)


def _side_cut(pnl: Pnl, market: Market, orders: Orders, side: int) -> Performance:
    chosen = np.array([t.side == side for t in orders.tickets], dtype=bool)
    return summarize(pnl, orders, np.ones(len(market.days), dtype=bool), chosen)


class Power(TypedDict):
    """Validation power projected from completed development tickets only."""

    development_trades: int
    development_independent_episodes: int
    estimated_validation_trades: float
    estimated_validation_effective_trades: float
    development_net_trade_sd_bp: float | None
    development_mde_bp_per_trade: float | None
    validation_mde_bp_per_trade: float | None
    validation_mde_without_overlap_adjustment_bp: float | None


def independent_episodes(tickets: tuple[Ticket, ...]) -> int:
    """Count connected overlap groups of held intervals, including same-day tickets."""
    count = 0
    last_exit = -1
    for ticket in sorted(tickets, key=lambda t: (t.entry, t.exit)):
        if ticket.entry >= last_exit:
            count += 1
        last_exit = max(last_exit, ticket.exit)
    return count


def projected_power(net_trade_bp: Floats, orders: Orders) -> Power:
    """Project four validation years at the development trade and episode rates."""
    expected_ratio = VALIDATION_YEARS * 365.25 / ((DEV_END - DEV_START).days + 1)
    episodes = independent_episodes(orders.tickets)
    expected = len(net_trade_bp) * expected_ratio
    effective = episodes * expected_ratio
    sd_bp = float(net_trade_bp.std(ddof=1)) if len(net_trade_bp) > 1 else None
    return {
        "development_trades": len(net_trade_bp),
        "development_independent_episodes": episodes,
        "estimated_validation_trades": expected,
        "estimated_validation_effective_trades": effective,
        "development_net_trade_sd_bp": sd_bp,
        "development_mde_bp_per_trade": (
            None if sd_bp is None else _divide(2 * sd_bp, math.sqrt(episodes))
        ),
        "validation_mde_bp_per_trade": (
            None if sd_bp is None else _divide(2 * sd_bp, math.sqrt(effective))
        ),
        "validation_mde_without_overlap_adjustment_bp": (
            None if sd_bp is None else _divide(2 * sd_bp, math.sqrt(expected))
        ),
    }


def _net_stats(net_bp: Floats) -> dict[str, float | int | None]:
    return {
        "sessions": len(net_bp),
        "net_total_bp": float(net_bp.sum()),
        "net_bp_per_day": _divide(net_bp.sum(), len(net_bp)),
        "net_daily_t": _finite(nw_t(net_bp, lag=NW_LAG)),
    }


def concentration(market: Market, orders: Orders, pnl: Pnl) -> dict[str, object]:
    """Best-day and best-ticket contributions, deletions, and a leave-year-out check."""
    trade_bp = pnl.net_bp.sum(axis=0)
    daily_bp = pnl.net_bp.sum(axis=1)
    total_bp = float(daily_bp.sum())
    best_day = int(daily_bp.argmax())
    order = np.argsort(-trade_bp, kind="stable")
    n_drop = math.ceil(0.01 * len(trade_bp))
    keep = order[n_drop:]
    best_five_bp = float(trade_bp[order[:5]].sum())
    best_trade_bp = float(trade_bp[order[0]]) if len(order) else 0.0
    return {
        "best_five_trades_net_bp": best_five_bp,
        "best_five_trades_share_of_signed_net": _divide(best_five_bp, total_bp),
        "best_trade_net_bp": best_trade_bp if len(order) else None,
        "best_trade_share_of_signed_net": _divide(best_trade_bp, total_bp),
        "best_trade_decision_date": (
            orders.tickets[order[0]].friday.date().isoformat() if len(order) else None
        ),
        "best_day_net_bp": float(daily_bp[best_day]),
        "best_day_share_of_signed_net": _divide(daily_bp[best_day], total_bp),
        "best_day": market.days[best_day].date().isoformat(),
        "excluded_best_1pct_trades": n_drop,
        "without_best_1pct_trades": _net_stats(pnl.net_bp[:, keep].sum(axis=1)),
        "leave_calendar_year_out": {
            str(year): _net_stats(daily_bp[market.days.year != year])
            for year in range(DEV_START.year, DEV_END.year + 1)
        },
    }


def _risk_factors(inputs: Inputs) -> pd.DataFrame:
    frame = inputs.treasury
    dated = frame["symbol"].astype(str) + "/" + frame["instrument_id"].astype(str)
    marks = frame.assign(contract=dated, is_front=True).set_axis(
        mark_times(pd.DatetimeIndex(frame["day"]))
    )
    changes = daily_yield_changes_bp(marks, ROOTS, curve=inputs.curve)
    scores = factor_returns(changes, rolling_pca(changes))
    return scores[["pc2_bp"]].assign(level_zn_yield_bp=changes["ZN"])


def _risk_fit(pnl: pd.Series[float], factor: pd.Series[float]) -> dict[str, object]:
    fit = pd.concat([pnl.rename("pnl_bp"), factor.rename("factor_bp")], axis=1, sort=False).dropna()
    x = fit["factor_bp"].to_numpy(dtype=float)
    y = fit["pnl_bp"].to_numpy(dtype=float)
    beta = None
    if len(fit) > 2 and x.std() > 0:
        centered = x - x.mean()
        beta = float(centered @ (y - y.mean()) / (centered @ centered))
    return {
        "overlapping_sessions": len(fit),
        "beta_bp_per_factor_bp": beta,
        "matched_net": _net_stats(y),
        "residual_net": _net_stats(y - beta * x) if beta is not None else None,
    }


def _gates(full: Performance, subperiods: dict[str, Performance], power: Power) -> dict[str, bool]:
    t = full["net_daily_t"]
    gross_to_cost = full["gross_to_round_trip"]
    mde = power["validation_mde_bp_per_trade"]
    net_trade_bp = full["net_bp_per_trade"]
    return {
        "net_nw_t_ge_2": t is not None and t >= 2,
        "positive_net_2_of_3": sum(s["net_total_bp"] > 0 for s in subperiods.values()) >= 2,
        "positive_net_2016_18": subperiods["2016-18"]["net_total_bp"] > 0,
        "gross_ge_3x_round_trip": gross_to_cost is not None and gross_to_cost >= 3,
        "validation_mde_le_dev_mean": (
            mde is not None and net_trade_bp is not None and mde <= net_trade_bp
        ),
    }


def p_holm(p_values: list[float | None]) -> list[float | None]:
    """Apply Holm across all registered secondary slots, including an undefined test slot."""
    corrected = multipletests([1.0 if p is None else p for p in p_values], method="holm")[1]
    return [None if p is None else float(q) for p, q in zip(p_values, corrected, strict=True)]


class Evaluation(TypedDict):
    """Aggregate evidence for one candidate, with the three formal p-value adjustments."""

    definition: dict[str, object]
    costs: CostSummary
    clock: dict[str, object]
    full: Performance
    years: dict[str, Performance]
    subperiods: dict[str, Performance]
    regimes: dict[str, Performance]
    sides: dict[str, Performance]
    power: Power
    concentration: dict[str, object]
    risk: dict[str, object]
    gates: dict[str, bool]
    eom1_corr: float | None
    eom1_shared_sessions: int
    net_p_one_sided: float | None
    net_p_holm_secondaries: float | None
    holm_reject_at_005: bool | None


def evaluate(
    variant: Variant,
    market: Market,
    orders: Orders,
    pnl: Pnl,
    *,
    costs: CostSummary,
    risk: pd.DataFrame,
    eom: pd.DataFrame,
) -> Evaluation:
    """Build the aggregate development evidence for a frozen candidate."""
    full = _calendar_cut(pnl, market, orders, DEV_START.year, DEV_END.year)
    subperiods = {
        label: _calendar_cut(pnl, market, orders, lo, hi) for label, (lo, hi) in SUBPERIODS.items()
    }
    power = projected_power(pnl.net_bp.sum(axis=0), orders)
    net = pd.Series(pnl.net_bp.sum(axis=1), index=market.days, name="SWSP-1")
    pair = pd.concat(
        [net, eom.set_index("day")["net_bp"].rename("EOM-1")], axis=1, sort=False
    ).dropna()
    corr = ledger.correlations(pair).to_numpy(dtype=float)[0, 1]
    at_mark = net.set_axis(market.marks_at)
    t = full["net_daily_t"]
    return {
        "definition": asdict(variant),
        "costs": costs,
        "clock": orders.diagnostics,
        "full": full,
        "years": {
            str(year): _calendar_cut(pnl, market, orders, year, year)
            for year in range(DEV_START.year, DEV_END.year + 1)
        },
        "subperiods": subperiods,
        "regimes": {
            label: _calendar_cut(pnl, market, orders, lo, hi) for label, (lo, hi) in REGIMES.items()
        },
        "sides": {
            "widening_long_treasury": _side_cut(pnl, market, orders, 1),
            "narrowing_short_treasury": _side_cut(pnl, market, orders, -1),
        },
        "power": power,
        "concentration": concentration(market, orders, pnl),
        "risk": {
            "zone": "common same-contract Treasury-marked days",
            "zn_level": _risk_fit(at_mark, risk["level_zn_yield_bp"]),
            "pca2_slope": _risk_fit(at_mark, risk["pc2_bp"]),
        },
        "gates": _gates(full, subperiods, power),
        "eom1_corr": _finite(float(corr)),
        "eom1_shared_sessions": len(pair),
        "net_p_one_sided": None if t is None else 0.5 * math.erfc(t / math.sqrt(2)),
        "net_p_holm_secondaries": None,
        "holm_reject_at_005": None,
    }


class ImpulsePoint(TypedDict):
    """An aggregate gross path at one offset, with pointwise 95% bands."""

    sessions_from_entry: int
    n_trades: int
    mean_gross_bp: float | None
    band_low_bp: float | None
    band_high_bp: float | None


def impulse(market: Market, orders: Orders) -> dict[str, list[ImpulsePoint]]:
    """Build pre- and post-entry paths in the entry contracts, stopping at contract boundaries."""
    offsets = np.arange(-10, 41)
    paths = np.full((len(orders.tickets), len(offsets)), np.nan)
    years = np.array([t.friday.year for t in orders.tickets], dtype=np.int64)
    for i, ticket in enumerate(orders.tickets):
        earliest, boundary, _ = _roll_bounds(market, ticket.entry, ticket.strip_keys)
        left = int(market.days.searchsorted(earliest))
        right = int(market.days.searchsorted(boundary))
        rows = ticket.entry + offsets
        observed = (rows >= left) & (rows < right)
        paths[i, observed] = _ticket_value(market, ticket, rows[observed])

    result: dict[str, list[ImpulsePoint]] = {}
    for label, (lo, hi) in REGIMES.items():
        regime = paths[(years >= lo) & (years <= hi)]
        points: list[ImpulsePoint] = []
        for offset, series in zip(offsets, regime.T, strict=True):
            values = series[np.isfinite(series)]
            mean = float(values.mean()) if len(values) else math.nan
            band = 1.96 * nw_se(values, lag=NW_LAG)
            points.append(
                {
                    "sessions_from_entry": int(offset),
                    "n_trades": len(values),
                    "mean_gross_bp": _finite(mean),
                    "band_low_bp": _finite(mean - band),
                    "band_high_bp": _finite(mean + band),
                }
            )
        result[label] = points
    return result


def plot_impulse(points: dict[str, list[ImpulsePoint]], path: Path) -> None:
    """Render the H1 aggregate gross path and pointwise bands by regime."""
    figure = Figure(figsize=(9.6, 4.0), layout="constrained")
    FigureCanvasAgg(figure)
    axes = figure.subplots(1, 2, sharex=True, sharey=True)
    for axis, (regime, rows) in zip(axes, points.items(), strict=True):
        x = [row["sessions_from_entry"] for row in rows]
        mean = np.array([row["mean_gross_bp"] for row in rows], dtype=float)
        low = np.array([row["band_low_bp"] for row in rows], dtype=float)
        high = np.array([row["band_high_bp"] for row in rows], dtype=float)
        axis.axhline(0.0, color="#777777", linewidth=0.8)
        axis.axvline(0.0, color="#777777", linewidth=0.8, linestyle="--")
        axis.axvline(15.0, color="#a34d27", linewidth=0.8, linestyle=":")
        axis.plot(x, mean, color="#086a74", linewidth=1.6)
        axis.fill_between(x, low, high, where=np.isfinite(low), color="#086a74", alpha=0.17)
        axis.set(title=regime, xlabel="Treasury marked sessions from entry")
        axis.grid(axis="y", alpha=0.15)
    axes[0].set_ylabel("Widening or narrowing gross P&L (bp)")
    figure.suptitle("SWSP-1 H1 gross spread path with pointwise 95% bands")
    figure.savefig(path, dpi=150)


class Trial(TypedDict):
    """One L0 ledger row carrying the gross-edge register and net inference."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str
    gross_t: float | None
    gross_to_round_trip: float | None
    net_mean_bp: float | None
    net_t: float | None
    p_raw: float | None
    p_holm: float | None


def _write_trials(
    results: dict[str, Evaluation], output: Path, fingerprint: str, decision: str
) -> None:
    rows: list[Trial] = []
    for candidate_id, result in results.items():
        full = result["full"]
        note = (
            f"Gross edge register and daily Newey-West (lag {NW_LAG}). H1 verdict: {decision}."
            if candidate_id == VARIANTS[0].candidate_id
            else f"Gross edge register and daily Newey-West (lag {NW_LAG}). Secondary Holm, m=3."
        )
        rows.append(
            {
                "candidate_id": candidate_id,
                "run_id": RUN_ID,
                "sample": ledger.DEVELOPMENT,
                "metric": "gross_mean_bp",
                "value": full["gross_bp_per_trade"],
                "unit": "bp",
                "n_obs": full["trades"],
                "cost_id": COST_ID,
                "code": fingerprint,
                "status": "ok" if full["trades"] else "failed",
                "note": note,
                "gross_t": full["gross_daily_t"],
                "gross_to_round_trip": full["gross_to_round_trip"],
                "net_mean_bp": full["net_bp_per_trade"],
                "net_t": full["net_daily_t"],
                "p_raw": result["net_p_one_sided"],
                "p_holm": result["net_p_holm_secondaries"],
            }
        )
    output.write_text("".join(json.dumps(row, allow_nan=False) + "\n" for row in rows))


def data_diagnostics(
    inputs: Inputs, inventory: pd.DataFrame, market: dict[str, Market]
) -> dict[str, object]:
    """Summarise source gaps and timing without exposing individual market observations."""
    return {
        "eligible_treasury_minute_bars": int(
            inputs.treasury["eligible_minutes"].to_numpy(dtype=np.int64).sum()
        ),
        "treasury": {
            root: {
                "marked_sessions": len(view.days),
                "rolls": len(view.roll_days),
                "roll_calendar_sessions_without_c1_mark": int(
                    inputs.rolls.loc[inputs.rolls["root"].eq(root), "day"]
                    .isin(view.days)
                    .eq(False)
                    .sum()
                ),
                "fallback_marks": int(
                    (
                        inputs.treasury.loc[inputs.treasury["root"].eq(root), "bar_end"]
                        < view.marks_at
                    ).sum()
                ),
            }
            for root, view in market.items()
        },
        "spread_observations": {
            str(tenor): {
                "rows": len(frame),
                "first_observation_date": pd.Timestamp(frame["day"].min()).date().isoformat(),
                "last_observation_date": pd.Timestamp(frame["day"].max()).date().isoformat(),
            }
            for tenor, frame in inputs.spreads.groupby("tenor_years")
        },
        "dealer_weekly_reports": {
            segment: {
                "reports": len(frame),
                "complete": int(frame["value_usd_mn"].notna().sum()),
                "first_report_date": pd.Timestamp(frame["day"].min()).date().isoformat(),
                "last_report_date": pd.Timestamp(frame["day"].max()).date().isoformat(),
            }
            for segment, frame in inventory.groupby("series_break")
        },
        "ge_quarterly_sessions": int(inputs.strip["day"].nunique()),
        "ge_top20_settlements_received_after_1500": int(
            (
                inputs.strip["forward_position"].le(20)
                & inputs.strip["settle_at"].gt(mark_times(pd.DatetimeIndex(inputs.strip["day"])))
            ).sum()
        ),
        "ge_top20_settlements_available_on_last_development_date": int(
            (
                inputs.strip["day"].eq(pd.Timestamp(DEV_END, tz=UTC))
                & inputs.strip["forward_position"].le(20)
                & inputs.strip["settle_px"].notna()
            ).sum()
        ),
    }


def run() -> None:
    """Reproduce the bounded screen and write its aggregate evidence beside this file."""
    inputs = read_inputs()
    coverage = input_coverage(inputs)
    last_date = max(source["last_date"] for source in coverage.values())
    print(f"Read {sum(source['rows'] for source in coverage.values()):,} source rows.")
    print(f"Last date read: {last_date}")
    for label, source in coverage.items():
        print(f"  {label}: {source['rows']:,} rows through {source['last_date']}")

    inventory = coupon_inventory(inputs.dealer)
    strip = build_strip(inputs.strip)
    markets = {root: build_market(inputs, strip, root) for root in ROOTS}
    friday = mark_times(pd.date_range(DEV_START, DEV_END, freq="W-FRI", tz=UTC))
    dealer = dealer_asof(inventory, friday)
    tenor_rows = {
        tenor: inputs.spreads.loc[inputs.spreads["tenor_years"].eq(tenor)] for tenor in (2, 5)
    }
    spread = {tenor: spread_asof(frame, friday) for tenor, frame in tenor_rows.items()}
    exit_z = {
        (v.tenor, v.root): spread_asof(tenor_rows[v.tenor], markets[v.root].marks_at)["z"].to_numpy(
            dtype=float
        )
        for v in (VARIANTS[0], VARIANTS[1])
    }
    plans = {
        v.candidate_id: plan_orders(
            v, markets[v.root], spread[v.tenor], dealer, exit_z[v.tenor, v.root]
        )
        for v in VARIANTS
    }
    base = VARIANTS[0]
    delayed = plan_orders(
        base,
        markets[base.root],
        spread[base.tenor],
        dealer,
        exit_z[base.tenor, base.root],
        delay=1,
    )
    desk = load_desk_cost()
    treasury_costs = {root: desk[root].round_trip_bp(DECISION_K) for root in ("ZF", "ZT")}
    costs = {
        v.candidate_id: round_trip(plans[v.candidate_id], treasury_costs[v.root]) for v in VARIANTS
    }
    for candidate_id, cost in costs.items():
        print(
            f"{candidate_id} round trip (bp per USD 3,000 DV01): "
            f"GE strip {cost['strip_bp_mean']}, combined {cost['total_bp_mean']}"
        )

    risk = _risk_factors(inputs)
    results = {
        v.candidate_id: evaluate(
            v,
            markets[v.root],
            plans[v.candidate_id],
            mark_pnl(markets[v.root], plans[v.candidate_id], treasury_costs[v.root]),
            costs=costs[v.candidate_id],
            risk=risk,
            eom=inputs.eom,
        )
        for v in VARIANTS
    }
    secondaries = [results[v.candidate_id] for v in VARIANTS[1:]]
    corrected = p_holm([row["net_p_one_sided"] for row in secondaries])
    for row, p in zip(secondaries, corrected, strict=True):
        row["net_p_holm_secondaries"] = p
        row["holm_reject_at_005"] = None if p is None else p <= 0.05

    decision = (
        "advance to L1 replication"
        if all(results[base.candidate_id]["gates"].values())
        else ("stops at L0")
    )
    delayed_pnl = mark_pnl(markets[base.root], delayed, treasury_costs[base.root])
    path = impulse(markets[base.root], plans[base.candidate_id])
    script = Path(__file__).resolve()
    fingerprint = hashlib.sha256(script.read_bytes()).hexdigest()
    result = {
        "card": "L1 SWSP-1",
        "run_id": RUN_ID,
        "code_sha256": fingerprint,
        "sample": ledger.DEVELOPMENT,
        "window": [DEV_START.isoformat(), DEV_END.isoformat()],
        "read_rows": sum(source["rows"] for source in coverage.values()),
        "last_date_read": last_date,
        "cost_id": COST_ID,
        "dv01_usd_each_leg": DV01_USD,
        "nw_lag": NW_LAG,
        "projected_validation_years": VALIDATION_YEARS,
        "plausible_upper_move_bp": PLAUSIBLE_MOVE_BP,
        "verdict": decision,
        "coverage": coverage,
        "data": data_diagnostics(inputs, inventory, markets),
        "variants": results,
        "h1_one_mark_entry_delay": {
            "clock": delayed.diagnostics,
            "costs": round_trip(delayed, treasury_costs[base.root]),
            "full": _calendar_cut(delayed_pnl, markets[base.root], delayed, 2010, 2018),
            "regimes": {
                name: _calendar_cut(delayed_pnl, markets[base.root], delayed, lo, hi)
                for name, (lo, hi) in REGIMES.items()
            },
        },
        "h1_impulse_by_regime": path,
    }
    (script.parent / "results.json").write_text(
        json.dumps(result, indent=2, allow_nan=False) + "\n"
    )
    _write_trials(results, script.parent / "trials.jsonl", fingerprint, decision)
    plot_impulse(path, script.parent / "h1_impulse.png")
    print(f"SWSP-1 {decision}: {json.dumps(results[base.candidate_id]['gates'])}")


if __name__ == "__main__":
    run()
