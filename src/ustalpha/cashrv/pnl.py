"""Settlement, financing, hedge marks and fixed-DV01 cash RV accounting."""

import csv
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import ArrayLike, NDArray

from ustalpha.cashrv.curve import (
    CASH_BUCKETS,
    HEDGE_ROOTS,
    NOMINAL_TYPES,
    FloatArray,
    cash_bucket,
    remaining_years,
    survey_calendar,
)
from ustalpha.cashrv.windows import check_dates, ny_clock, resolve_range
from ustalpha.config import DATA_DIR
from ustalpha.data import cash, store
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.frames import utc_frame
from ustalpha.data.funding import RATES_DIR
from ustalpha.data.gsw import GSW_PATH, PUBLICATION_LAG_WEEKDAYS
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series, futures_yield_change_bp
from ustalpha.screen.marks import held_contract_returns

SOFR_START: Final = date(2018, 4, 3)
DV01_USD: Final = desk_cost.DECISION_K * 1_000
_RATE_TYPES: Final = ("EFFR", "SOFR")
_EXACT_FRONT: Final = """
SELECT session_date, instrument_id, symbol, ts, close AS mark_px
FROM read_parquet($paths, hive_partitioning = false)
WHERE session_date BETWEEN $lo AND $hi
  AND CAST(timezone('America/New_York', ts) AS TIME) = TIME '15:29:00'
ORDER BY session_date
"""
_EXACT_OTHER: Final = """
SELECT session_date, instrument_id, symbol, ts_event AS ts, close AS mark_px
FROM read_parquet($paths, hive_partitioning = false)
WHERE session_date BETWEEN $lo AND $hi AND session_date IN (SELECT day FROM wanted_rolls)
  AND CAST(timezone('America/New_York', ts_event) AS TIME) = TIME '15:29:00'
"""


def settle_days(days: Sequence[date]) -> pd.Series:
    """T+1 weekday settlement labels for nominal coupon securities."""
    labels = pd.Series(pd.DatetimeIndex(list(days)))
    return cash.settlement_date(labels, pd.Series("note", index=labels.index, dtype="str"))


def accrued_and_remaining(
    coupon_pct: ArrayLike, maturity: ArrayLike, settle: ArrayLike
) -> tuple[FloatArray, NDArray[np.int64]]:
    """Return accrued USD per 100 par and scheduled semiannual coupons remaining at settlement."""
    coupons = np.asarray(coupon_pct, dtype=np.float64)
    maturity_days = np.asarray(maturity, dtype="datetime64[D]")
    settlement_days = np.asarray(settle, dtype="datetime64[D]")
    if not (np.isfinite(coupons) & (coupons >= 0) & (settlement_days < maturity_days)).all():
        msg = "coupon accounting requires finite coupons and settlement before maturity"
        raise ValueError(msg)
    prior, following, left = cash.coupon_period(settlement_days, maturity_days)
    accrued_px = coupons / 2 * ((settlement_days - prior) / (following - prior))
    return np.asarray(accrued_px, dtype=np.float64), left


def bond_dv01(
    yield_pct: FloatArray, coupon_pct: pd.Series, maturity: pd.Series, settle: pd.Series
) -> FloatArray:
    """Return USD per yield bp per 100 par using a symmetric 1 bp street-price shock."""
    lower = cash.price_from_yield(yield_pct - 0.01, coupon_pct, maturity, settle)
    upper = cash.price_from_yield(yield_pct + 0.01, coupon_pct, maturity, settle)
    return (lower - upper) / 2


def read_rates(*, sample: str) -> pd.DataFrame:
    """Read effective-night SOFR and EFFR percent, including a prior as-of anchor."""
    start, end = resolve_range(sample)
    anchor = start - timedelta(days=7)
    parts = [
        pd.read_parquet(
            RATES_DIR / f"year={year}" / "part.parquet",
            columns=["date", "rate_type", "rate_pct", "available_at"],
            filters=[
                ("date", ">=", pd.Timestamp(anchor, tz="UTC")),
                ("date", "<=", pd.Timestamp(end, tz="UTC")),
                ("rate_type", "in", list(_RATE_TYPES)),
            ],
        )
        for year in range(anchor.year, end.year + 1)
    ]
    rates = pd.concat(parts, ignore_index=True)
    if rates.empty or rates.duplicated(["date", "rate_type"]).any():
        msg = "funding rates must have unique, nonempty effective dates by series"
        raise ValueError(msg)
    return rates


def known_funding_pct(rates: pd.DataFrame, decisions: pd.DatetimeIndex) -> FloatArray:
    """Latest SOFR or pre-launch EFFR released by each 13:00 decision, in percent."""
    if decisions.tz is None or pd.DatetimeIndex(rates["available_at"]).tz is None:
        msg = "funding release and decision times must be timezone-aware"
        raise ValueError(msg)
    switch = ny_clock([SOFR_START], 0)[0]
    known = np.full(len(decisions), np.nan)
    for rate_type, mask in (("EFFR", decisions < switch), ("SOFR", decisions >= switch)):
        known[mask] = (
            rates.loc[rates["rate_type"].eq(rate_type)]
            .sort_values("available_at")
            .set_index("available_at")["rate_pct"]
            .reindex(decisions[mask], method="ffill")
            .to_numpy(dtype=float)
        )
    return known


def financing_fractions(rates: pd.DataFrame, settlements: Sequence[date]) -> FloatArray:
    """Simple ACT/360 financing fractions between consecutive settlement labels.

    Each night is charged on its start date using the applicable effective rate, with
    that print covering up to four calendar nights. Missing rates propagate as NaN.
    The first fraction is zero and settlements must be strictly ascending.
    """
    labels = pd.DatetimeIndex(list(settlements), tz="UTC")
    if labels.empty or not labels.is_monotonic_increasing or labels.has_duplicates:
        msg = "settlements must be nonempty and strictly ascending"
        raise ValueError(msg)
    switch = pd.Timestamp(SOFR_START, tz="UTC")
    before = rates["date"].lt(switch)
    keep = (rates["rate_type"].eq("EFFR") & before) | (rates["rate_type"].eq("SOFR") & ~before)
    applicable = rates.loc[keep].set_index("date")["rate_pct"].sort_index()
    nights = pd.date_range(labels[0], labels[-1], inclusive="left", freq="D")
    fractions = applicable.reindex(nights, method="ffill", tolerance=pd.Timedelta(days=3)) / 36_000
    offsets = np.asarray((labels - labels[0]).days, dtype=int)
    values = fractions.to_numpy(dtype=float)
    return np.asarray(
        [0.0, *(values[a:b].sum() for a, b in pairwise(offsets))],
        dtype=np.float64,
    )


def _published_par_curve(start: date, end: date) -> pd.DataFrame:
    # GSW is an ascending, unpartitioned CSV. Stop at the upper bound while streaming.
    columns = [f"SVENPY{i:02d}" for i in range(1, 31)]
    anchor = start - timedelta(days=45)
    with GSW_PATH.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source)
        header = next((row for row in rows if row and row[0].strip().upper() == "DATE"), [])
        labels = [item.strip().upper() for item in header]
        positions = [labels.index(column) for column in columns]
        values = []
        for row in rows:
            day = date.fromisoformat(row[0])
            if day > end:
                break
            if day >= anchor:
                values.append((day, *(row[i].strip() for i in positions)))
    if not values:
        msg = "no GSW reference curve in the cash sample and its initial reference state"
        raise ValueError(msg)
    frame = pd.DataFrame(values, columns=["date", *columns])
    published = pd.to_datetime(frame["date"], utc=True) + pd.offsets.BDay(PUBLICATION_LAG_WEEKDAYS)
    par = frame.loc[:, columns].apply(pd.to_numeric, errors="coerce")
    out: pd.DataFrame = par.assign(date=published).loc[published.le(pd.Timestamp(end, tz="UTC"))]
    return out


def exact_close(bars: pd.DataFrame, *, sample: str) -> pd.DataFrame:
    """Select bar-start 15:29 New York closes, available at 15:30:00 New York."""
    days = pd.DatetimeIndex(bars["session_date"]).date
    check_dates(days, sample)
    stamps = pd.DatetimeIndex(bars["ts"])
    if stamps.tz is None:
        msg = "minute bar starts must be timezone-aware"
        raise ValueError(msg)
    end = stamps + pd.Timedelta(minutes=1)
    exact = end == ny_clock(days, 15, 30)
    return bars.loc[exact].assign(session_date=days[exact], mark_at=end[exact])


def _year_parts(root: Path, start: date, end: date) -> list[str]:
    parts = [
        str(path)
        for year in range(start.year, end.year + 1)
        for path in sorted((root / f"year={year}").glob("*.parquet"))
    ]
    if not parts:
        msg = "no local Treasury futures parquet partitions for the requested sample"
        raise FileNotFoundError(msg)
    return parts


def read_futures_marks(
    roots: Sequence[str],
    *,
    sample: str,
    start: date | str | None = None,
    end: date | str | None = None,
) -> dict[str, pd.DataFrame]:
    """Read 15:30 futures points and causal entry DV01 proxies for each root.

    Rolls and same-contract previous marks come from the screen harness. GSW reference
    dates are the publication-day labels so the entry mark uses an already published curve.
    """
    lo, hi = resolve_range(sample, start, end)
    if not roots or set(roots).difference(HEDGE_ROOTS):
        msg = "cash hedges must be specified Treasury futures roots"
        raise ValueError(msg)
    version = store.latest_version("rates_1m", DATA_DIR)
    if version is None:
        msg = "the front Treasury futures panel is missing"
        raise FileNotFoundError(msg)
    curve = _published_par_curve(lo, hi)
    with connect_utc() as con:
        result = {}
        for root in roots:
            panel = DATA_DIR / "panels" / "rates_1m" / version / f"root={root}"
            front = con.execute(
                _EXACT_FRONT, {"paths": _year_parts(panel, lo, hi), "lo": lo, "hi": hi}
            ).df()
            front = exact_close(utc_frame(front), sample=sample)
            if front.empty or front["session_date"].duplicated().any():
                msg = f"{root} requires unique and nonempty 15:30 front marks"
                raise ValueError(msg)
            switch = front["instrument_id"].shift(-1).ne(front["instrument_id"])
            roll_days = front.loc[switch & front["instrument_id"].shift(-1).notna(), "session_date"]
            other_px = pd.Series(dtype=float, index=pd.MultiIndex.from_arrays([[], []]))
            if not roll_days.empty:
                norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
                con.register("wanted_rolls", pd.DataFrame({"day": pd.to_datetime(roll_days)}))
                other = con.execute(
                    _EXACT_OTHER, {"paths": _year_parts(norm, lo, hi), "lo": lo, "hi": hi}
                ).df()
                con.unregister("wanted_rolls")
                exact = exact_close(utc_frame(other), sample=sample)
                nexts = front.assign(
                    instrument_id=front["instrument_id"].shift(-1),
                    symbol=front["symbol"].shift(-1),
                )
                keys = ["session_date", "instrument_id", "symbol"]
                other_px = exact.merge(
                    nexts.loc[roll_days.index, keys], on=keys, validate="one_to_one"
                ).set_index(keys[:2])["mark_px"]
            marks = held_contract_returns(front, other_px)
            sessions = pd.DatetimeIndex(marks["session_date"], tz="UTC")
            # The DV01 API uses strict prior dates. As-of a 15:30 mark, a curve released
            # at 00:00 UTC on the same date is already available.
            dv01 = futures_dv01_bp_series(root, sessions + pd.Timedelta(days=1), curve=curve)
            result[root] = marks.assign(dv01_bp=dv01.to_numpy()).set_index("session_date")
    return result


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderCosts:
    """Only the desk-v1 fixed-size per-order costs in yield bp."""

    cash_bp: Mapping[int, float]
    futures_bp: Mapping[str, float]

    def round_trip_bp(self, bucket: int, root: str | None) -> float:
        """Base two cash orders and, if hedged, two futures orders at USD 3,000 DV01."""
        return 2 * (self.cash_bp[bucket] + (self.futures_bp[root] if root else 0.0))


def read_order_costs(*, sample: str) -> OrderCosts:
    """Load desk-v1 at the decision size without returning private model parameters."""
    resolve_range(sample)
    models = desk_cost.load()
    return OrderCosts(
        cash_bp={
            bucket: models[f"UST{bucket}YR"].order_cost_bp(desk_cost.DECISION_K)
            for bucket in CASH_BUCKETS
        },
        futures_bp={root: models[root].order_cost_bp(desk_cost.DECISION_K) for root in HEDGE_ROOTS},
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Sample-local cash marks, futures marks, funding increments, and costs."""

    sample: str
    sessions: tuple[date, ...]
    cash_marks: Mapping[str, pd.DataFrame]
    futures_marks: Mapping[str, pd.DataFrame]
    funding: pd.Series
    costs: OrderCosts


def prepare_market(
    prices: pd.DataFrame,
    rates: pd.DataFrame,
    futures: Mapping[str, pd.DataFrame],
    costs: OrderCosts,
    *,
    sample: str,
) -> Market:
    """Prepare execution-only dirty USD per 100, fixed cash flows and entry DV01."""
    sessions = survey_calendar(prices, sample=sample)
    for marks in futures.values():
        check_dates(pd.DatetimeIndex(marks.index).date, sample)
    if prices.duplicated(["date", "cusip"]).any():
        msg = "execution prices must have unique date and CUSIP keys"
        raise ValueError(msg)
    col = ["date", "cusip", "maturity", "coupon_pct", "eod_px"]
    nominal = prices.loc[
        prices["type_raw"].isin(NOMINAL_TYPES)
        & prices["eod_px"].gt(0)
        & np.isfinite(prices["eod_px"])
        & np.isfinite(prices["coupon_pct"]),
        col,
    ]
    settle = settle_days(list(pd.DatetimeIndex(nominal["date"]).date)).set_axis(nominal.index)
    pending = nominal["maturity"].gt(settle)
    nominal, settle = nominal.loc[pending], settle.loc[pending]
    maturity, coupon, px = nominal["maturity"], nominal["coupon_pct"], nominal["eod_px"]
    accrued_px, coupons_left = accrued_and_remaining(coupon, maturity, settle)
    yields_pct = cash.yield_from_price(px, coupon, maturity, settle)
    marks = nominal.drop(columns="eod_px").assign(
        date=pd.DatetimeIndex(nominal["date"]).date,
        dirty_px=px + accrued_px,
        coupons_left=coupons_left,
        dv01_usd_per_100=bond_dv01(yields_pct, coupon, maturity, settle),
    )
    funding = financing_fractions(rates, list(pd.DatetimeIndex(settle_days(sessions)).date))
    return Market(
        sample=sample,
        sessions=sessions,
        cash_marks={
            str(cusip): rows.drop(columns="cusip").set_index("date").sort_index()
            for cusip, rows in marks.groupby("cusip", sort=False)
        },
        futures_marks=dict(futures),
        funding=pd.Series(funding, index=pd.Index(sessions)),
        costs=costs,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """One cash position with optional opposing hedge, at sample-local survey marks."""

    cusip: str
    entry: date
    exit: date
    root: str | None
    side: int = 1


class UnpricedTradeError(ValueError):
    """The selected trade lacks an exact endpoint, financing, or entry DV01."""


@dataclass(frozen=True, slots=True, kw_only=True)
class HedgePath:
    """Long-equivalent gross bp, rolls and marking coverage along a survey hold."""

    long_bp: FloatArray
    rolls: NDArray[np.int64]
    gaps: NDArray[np.int64]
    paired: NDArray[np.bool_]


def hedge_path(marks: pd.DataFrame, sessions: Sequence[date]) -> HedgePath:
    """Mark a fixed-entry-DV01 long hedge across exact endpoints and harness rolls."""
    entry, exit_day = sessions[0], sessions[-1]
    if entry not in marks.index or exit_day not in marks.index:
        msg = "missing exact futures endpoint"
        raise UnpricedTradeError(msg)
    during = marks.loc[entry:exit_day]
    dv01 = float(during["dv01_bp"].iloc[0])
    if not np.isfinite(dv01) or dv01 <= 0:
        msg = "missing futures entry DV01"
        raise UnpricedTradeError(msg)
    prev = during["prev_px"].to_numpy(dtype=float)[1:]
    current = during["mark_px"].to_numpy(dtype=float)[1:]
    if bool(during["roll_out"].iloc[0]) and not np.isfinite(prev[0]):
        msg = "missing carried contract at the futures entry mark"
        raise UnpricedTradeError(msg)
    move = -futures_yield_change_bp(prev, current, dv01)
    missing = ~np.isfinite(move)
    idx = pd.Index(sessions)
    post = idx.searchsorted(during.index)
    rolls = np.zeros(len(idx), dtype=np.int64)
    gaps = np.zeros(len(idx), dtype=np.int64)
    long_bp = np.zeros(len(idx))
    np.add.at(rolls, post[1:-1], during["roll_out"].to_numpy(dtype=np.int64)[1:-1])
    np.add.at(gaps, post[1:], missing)
    np.add.at(long_bp, post[1:], np.where(missing, 0.0, move))
    marked = idx.isin(during.index)
    paired = marked & np.r_[False, marked[:-1]] & (gaps == 0)
    return HedgePath(long_bp=long_bp, rolls=rolls, gaps=gaps, paired=paired)


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    """Daily paired marks, signed P&L in yield bp and coverage of a selected trade."""

    order: Order
    daily: pd.DataFrame
    cash_bucket: int
    hedge_rolls: int
    roll_gaps: int


def execute(market: Market, order: Order) -> Fill:
    """Execute a cash order at exact marks and account for cash, hedge and desk-v1 costs."""
    check_dates((order.entry, order.exit), market.sample)
    if order.entry >= order.exit or order.side not in (-1, 1):
        msg = "require positive holding length and a side of +1 or -1"
        raise ValueError(msg)
    sessions = market.funding.loc[order.entry : order.exit].index
    if order.entry not in sessions or order.exit not in sessions:
        msg = "entry and exit must be survey dates"
        raise ValueError(msg)
    live = market.cash_marks.get(order.cusip)
    if live is None or order.entry not in live.index or order.exit not in live.index:
        msg = "missing cash EOD endpoint"
        raise UnpricedTradeError(msg)
    marks = live.reindex(sessions)
    first, last = marks.iloc[0], marks.iloc[-1]
    financing = market.funding.reindex(sessions).to_numpy(dtype=float, copy=True)
    financing[0] = 0.0
    dv01 = float(first["dv01_usd_per_100"])
    if not np.isfinite(financing).all() or not np.isfinite(dv01) or dv01 <= 0:
        msg = "missing settlement financing or cash entry DV01"
        raise UnpricedTradeError(msg)
    cash_present = marks["dirty_px"].notna().to_numpy(dtype=bool)
    cash_value = (
        marks["dirty_px"]
        + (first["coupons_left"] - marks["coupons_left"]) * first["coupon_pct"] / 2
    )
    change_px = cash_value.ffill().diff().fillna(0.0).to_numpy(dtype=float)
    cash_bp = order.side * (change_px - float(first["dirty_px"]) * financing) / dv01
    buckets = cash_bucket(
        remaining_years([first["maturity"], last["maturity"]], [order.entry, order.exit])
    )
    cost_bp = np.zeros(len(sessions))
    cost_bp[[0, -1]] = [market.costs.cash_bp[int(bucket)] for bucket in buckets]
    hedge_bp = np.zeros(len(sessions))
    paired = cash_present & np.r_[False, cash_present[:-1]]
    n_rolls = n_gaps = 0
    if order.root is not None:
        hedge = hedge_path(market.futures_marks[order.root], list(sessions))
        hedge_bp = -order.side * hedge.long_bp
        order_bp = market.costs.futures_bp[order.root]
        cost_bp[[0, -1]] += order_bp
        cost_bp += 2 * order_bp * hedge.rolls
        paired &= hedge.paired
        n_rolls, n_gaps = int(hedge.rolls.sum()), int(hedge.gaps.sum())
    gross_bp = cash_bp + hedge_bp
    daily = pd.DataFrame(
        {
            "cash_bp": cash_bp,
            "hedge_bp": hedge_bp,
            "gross_bp": gross_bp,
            "cost_bp": cost_bp,
            "net_bp": gross_bp - cost_bp,
            "net_usd": DV01_USD * (gross_bp - cost_bp),
            "paired": paired,
        },
        index=sessions,
    )
    return Fill(
        order=order,
        daily=daily,
        cash_bucket=int(buckets[0]),
        hedge_rolls=n_rolls,
        roll_gaps=n_gaps,
    )
