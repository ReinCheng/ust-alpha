"""Replay the fixed EXEC-1 policies on the ZN estimate extract and publish aggregates."""

import csv
import hashlib
import json
import math
import os
import runpy
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from functools import cache
from pathlib import Path
from typing import Literal, Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

START = date(2025, 12, 1)
END = date(2026, 7, 31)
INCIDENT = date(2025, 11, 28)
CLOSED = frozenset({date(2025, 12, 25), date(2026, 1, 1)})
NY = ZoneInfo("America/New_York")
NS_PER_S = 1_000_000_000
NS_PER_MIN = 60 * NS_PER_S
OPEN = time(8)
CLOSE = time(15)
VOL_MIN = 30
QUOTE_AGE_S = 30
REST_S = (5, 15, 30, 60)
MARKOUT_S = (10, 60, 300)
INTRA_FIRST_MIN = 8 * 60 + 30
INTRA_LAST_MIN = 14 * 60 + 25
TICK_POINTS = 1 / 64  # CME ZN outright specifications, verified 2026-12-07.
USD_PER_POINT = 1_000.0  # $100,000 face, quoted at 100 points of par.
DURATION = 6.3  # Fixed CTD-duration proxy in the EXEC-1 plan.
BP_PER_RETURN = 10_000 / DURATION
SIZE_DV01_USD = 3_000
IMBALANCE_THRESHOLD = 0.3
GATE_T = 2.0
BOOTSTRAP_DRAWS = 1_000
BOOTSTRAP_SEED = 20261207
POLICIES = ("P0", *(f"P1-{wait_s}s" for wait_s in REST_S), "P2")
SIZES = ("10 contracts", "USD 3k DV01")
CLOCKS = ("5-minute grid", "INTRA-1 clocks")
CME_SPEC = (
    "https://www.cmegroup.com/markets/interest-rates/us-treasury/10-year-us-treasury-note/specs"
)
CME_DV01 = "https://www.cmegroup.com/trading/interest-rates/files/Calculating_the_Dollar_Value_of_a_Basis_Point.pdf"
DATABENTO_BBO = "https://databento.com/docs/schemas/bbo"
DATABENTO_TRADES = "https://databento.com/docs/schemas/trades"
DATABENTO_MDP = "https://databento.com/docs/datasets/glbx-mdp3"
CME_HOLIDAYS = "https://www.cmegroup.com/trading-hours"

type Ints = npt.NDArray[np.int64]
type Floats = npt.NDArray[np.float64]
type Bools = npt.NDArray[np.bool_]
type Side = Literal[1, -1]
type FillKind = Literal["cross", "queue", "through"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Top:
    """Top of book in quoted points and contracts, known at the lookup instant."""

    bid_points: float
    ask_points: float
    bid_qty: int
    ask_qty: int

    @property
    def mid_points(self) -> float:
        """Return the midpoint in quoted points."""
        return (self.bid_points + self.ask_points) / 2


@dataclass(frozen=True, slots=True, kw_only=True)
class Quotes:
    """One front and session of interval-end quotes on a UTC nanosecond clock."""

    time_ns: Ints
    bid_points: Floats
    ask_points: Floats
    bid_qty: Ints
    ask_qty: Ints
    valid: Bools

    def asof(self, target_ns: Ints) -> Ints:
        """Find fresh, valid quote indices at or before UTC times, or -1 for missing."""
        raw = self.time_ns.searchsorted(target_ns, side="right") - 1
        idx = raw.clip(min=0)
        fresh = target_ns - self.time_ns[idx] <= QUOTE_AGE_S * NS_PER_S
        return np.asarray(np.where((raw >= 0) & fresh & self.valid[idx], idx, -1), dtype=np.int64)

    def top(self, idx: int) -> Top:
        """Get a previously matched quote without looking ahead."""
        if idx < 0:
            msg = "no valid BBO at requested time"
            raise ValueError(msg)
        return Top(
            bid_points=float(self.bid_points[idx]),
            ask_points=float(self.ask_points[idx]),
            bid_qty=int(self.bid_qty[idx]),
            ask_qty=int(self.ask_qty[idx]),
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Trades:
    """One session's ordered trades, in UTC nanoseconds, points and contracts."""

    time_ns: Ints
    price_points: Floats
    qty: Ints
    aggressor: Ints  # +1 buy, -1 sell, 0 unspecified


@dataclass(frozen=True, slots=True, kw_only=True)
class Fill:
    """A simulated piece of an order, stamped in UTC nanoseconds."""

    time_ns: int
    qty: int
    price_points: float
    kind: FillKind


@dataclass(frozen=True, slots=True, kw_only=True)
class EventWindow:
    """A scheduled exclusion with inclusive UTC start and exclusive UTC end."""

    start_ns: int
    end_ns: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Front:
    """Volume-selected dated contract and roll status for one session."""

    instrument_id: int
    symbol: str
    rolled: bool


class OrderRow(TypedDict):
    """In-memory cost, policy and fill metrics per completed order."""

    day: str
    decision_ns: int
    hour_et: int
    intra: bool
    vol_bp: float
    policy: str
    size: str
    qty: int
    rested: bool
    passive_qty: int
    through_qty: int
    cost_bp: float
    saving_bp: float
    first_fill_s: float
    completion_s: float
    first_passive_s: float | None
    qty_weighted_fill_s: float


class PassiveRow(TypedDict):
    """In-memory passive fill record passed to the execution-research skill."""

    ts: int
    day: str
    side: Side
    qty: int
    fill_px: float
    policy: str
    size: str
    intra: bool
    liquidity_flag: str


class MarkoutCalculator(Protocol):
    """Entry point of the execution-research skill's markout script."""

    def __call__(
        self,
        fills: pd.DataFrame,
        quotes: pd.DataFrame,
        *,
        horizons_s: Sequence[float],
        unit: str,
        max_quote_age_s: float,
        session_gap_s: float,
    ) -> tuple[pd.DataFrame, dict[str, object]]:
        """Align fills with causal mids and return per-fill marks and skill diagnostics."""
        ...


def cross_now(side: Side, qty: int, top: Top, time_ns: int) -> tuple[Fill, ...]:
    """Fill at the opposing touch up to display and one tick worse for the remainder."""
    if qty <= 0:
        msg = "crossing quantity must be positive"
        raise ValueError(msg)
    points, depth = (top.ask_points, top.ask_qty) if side == 1 else (top.bid_points, top.bid_qty)
    at_touch = min(qty, depth)
    fill = Fill(time_ns=time_ns, qty=at_touch, price_points=points, kind="cross")
    if qty == at_touch:
        return (fill,)
    return (
        fill,
        Fill(
            time_ns=time_ns,
            qty=qty - at_touch,
            price_points=points + side * TICK_POINTS,
            kind="cross",
        ),
    )


def queue_fills(
    trades: Trades, side: Side, qty: int, top: Top, *, joined_ns: int, expires_ns: int
) -> tuple[Fill, ...]:
    """Deplete initial FIFO ahead on opposite-side prints, strictly between join and expiry.

    A print strictly through the limit fills the remaining quantity at the resting limit. Quote
    changes never fill the order or alter queue priority. Prices are points and sizes contracts.
    """
    limit, ahead = (top.bid_points, top.bid_qty) if side == 1 else (top.ask_points, top.ask_qty)
    lo = trades.time_ns.searchsorted(joined_ns, side="right")
    hi = trades.time_ns.searchsorted(expires_ns, side="left")
    points = trades.price_points[lo:hi]
    through = np.flatnonzero(side * (points - limit) < 0)
    stop = int(through[0]) if through.size else len(points)
    at_limit = lo + np.flatnonzero(
        (points[:stop] == limit) & (trades.aggressor[lo : lo + stop] == -side)
    )
    volume = trades.qty[at_limit].cumsum()
    filled = np.clip(volume - ahead, 0, qty)
    fill_qty = np.diff(filled, prepend=0)
    fills = tuple(
        Fill(time_ns=int(trades.time_ns[i]), qty=int(size), price_points=limit, kind="queue")
        for i, size in zip(at_limit, fill_qty, strict=True)
        if size > 0
    )
    left = qty - (int(filled[-1]) if filled.size else 0)
    if through.size and left:
        return (
            *fills,
            Fill(
                time_ns=int(trades.time_ns[lo + stop]), qty=left, price_points=limit, kind="through"
            ),
        )
    return fills


def rest_then_cross(
    passive: Sequence[Fill], side: Side, qty: int, fallback: Top, expires_ns: int
) -> tuple[Fill, ...]:
    """Take eligible passive clips in order and cross the open contracts at the deadline."""
    fills = []
    left = qty
    for fill in passive:
        if fill.time_ns >= expires_ns:
            break
        take = min(left, fill.qty)
        fills.append(
            Fill(time_ns=fill.time_ns, qty=take, price_points=fill.price_points, kind=fill.kind)
        )
        left -= take
        if not left:
            return tuple(fills)
    return (*fills, *cross_now(side, left, fallback, expires_ns))


def imbalance_cross(side: Side, top: Top) -> bool:
    """Make the P2 crossing decision from the decision-second displayed sizes."""
    imbalance = (top.bid_qty - top.ask_qty) / (top.bid_qty + top.ask_qty)
    return side * imbalance > IMBALANCE_THRESHOLD


def order_cost_bp(fills: Sequence[Fill], side: Side, decision_mid_points: float) -> float:
    """Return quantity-weighted cost in yield bp, with positive denoting cost paid."""
    move = sum(fill.qty * (fill.price_points - decision_mid_points) for fill in fills)
    qty = sum(fill.qty for fill in fills)
    return side * move * BP_PER_RETURN / (qty * decision_mid_points)


def contract_dv01_usd(mid_points: float) -> float:
    """Size using USD DV01 per ZN, with the registered duration and session-opening mid."""
    return DURATION * mid_points * USD_PER_POINT / 10_000


def overlaps_event(windows: Sequence[EventWindow], start_ns: int, end_ns: int) -> bool:
    """Check whether a closed UTC exposure interval touches an excluded event minute."""
    return any(start_ns < event.end_ns and end_ns >= event.start_ns for event in windows)


def _clock_ns(day: date, clock: time) -> int:
    return pd.Timestamp(datetime.combine(day, clock, NY).astimezone(UTC)).value


def _event_window(day: date, clock: time) -> EventWindow:
    center = _clock_ns(day, clock)
    return EventWindow(start_ns=center - NS_PER_MIN, end_ns=center + 6 * NS_PER_MIN)


def _load_events(data: Path) -> tuple[dict[date, tuple[EventWindow, ...]], dict[str, int]]:
    rules = (
        ("fomc_events.csv", "date", "statement_et", "fomc", None, "%H:%M"),
        (
            "treasury_auctions_notes_bonds.csv",
            "auction_date",
            "closing_time_comp",
            "auction",
            time(13),
            "%I:%M %p",
        ),
        ("us_bls_0830.csv", "date", "time_et", "bls", time(8, 30), "%H:%M"),
        ("us_1000_releases.csv", "date", "time_et", "release_1000", time(10), "%H:%M"),
    )
    by_day: defaultdict[date, set[EventWindow]] = defaultdict(set)
    counts: Counter[str] = Counter()
    for file, day_col, time_col, kind, required_clock, fmt in rules:
        starts: set[tuple[date, time]] = set()
        with (data / file).open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                day = date.fromisoformat(row[day_col])
                if not START <= day <= END or (kind == "fomc" and row["scheduled"] != "1"):
                    continue
                clock = datetime.strptime(row[time_col], fmt).time()
                if required_clock is not None and clock != required_clock:
                    counts[f"{kind}_outside_registered_clock"] += 1
                    continue
                if kind == "release_1000" and row["rule_status"] != "rule":
                    counts["release_1000_flagged_uncertain_rows"] += 1
                starts.add((day, clock))
                by_day[day].add(_event_window(day, clock))
                counts[f"{kind}_rows"] += 1
        counts[f"{kind}_unique_clocks"] = len(starts)
        if not starts:
            msg = f"no {kind} event clocks in the estimate calendar"
            raise ValueError(msg)
    return {
        day: tuple(sorted(windows, key=lambda window: window.start_ns))
        for day, windows in by_day.items()
    }, dict(counts)


def _load_fronts(data: Path) -> dict[date, Front]:
    frame = pd.read_parquet(
        data / "rolls_volume.parquet",
        columns=["session_date", "front_id", "front_symbol", "rolled"],
        filters=[
            ("root", "==", "ZN"),
            ("session_date", ">=", datetime.combine(START, time())),
            ("session_date", "<=", datetime.combine(END, time())),
        ],
    ).sort_values("session_date")
    if frame.empty or frame.isna().any().any() or frame["session_date"].duplicated().any():
        msg = "missing, null or duplicate ZN estimate roll rows"
        raise ValueError(msg)
    fronts = {}
    previous = None
    for raw_day, instrument, symbol, rolled in frame.itertuples(index=False, name=None):
        current = (int(instrument), str(symbol))
        changed = previous is not None and current != previous
        fronts[pd.Timestamp(raw_day).date()] = Front(
            instrument_id=current[0], symbol=current[1], rolled=bool(rolled) or changed
        )
        previous = current
    return fronts


def _read_tape(
    data: Path, schema: str, day: date, front: Front, columns: list[str]
) -> pd.DataFrame:
    partition = data / schema / "root=ZN" / f"date={day}"
    files = sorted(partition.glob("*.parquet"))
    if not files:
        msg = f"missing {schema} ZN estimate partition for {day}"
        raise FileNotFoundError(msg)
    filters = [
        ("instrument_id", "==", front.instrument_id),
        ("symbol", "==", front.symbol),
        ("session_date", "==", day),
        ("ts_recv", ">=", datetime.combine(day, time(7, 30), NY).astimezone(UTC)),
        ("ts_recv", "<=", datetime.combine(day, CLOSE, NY).astimezone(UTC)),
    ]
    frame = pd.concat(
        [pd.read_parquet(path, columns=columns, filters=filters) for path in files],
        ignore_index=True,
    )
    stamp = pd.DatetimeIndex(frame["ts_recv"])
    if frame.empty or stamp.tz is None or stamp.hasnans or not stamp.is_monotonic_increasing:
        msg = f"empty {schema} or invalid receive timestamps for {day}"
        raise ValueError(msg)
    return frame


def _recv_ns(frame: pd.DataFrame) -> Ints:
    return pd.DatetimeIndex(frame["ts_recv"]).tz_convert(UTC).as_unit("ns").asi8


def _valid_prices(points: Floats) -> Bools:
    # Also reject the vendor's undefined-price sentinel, which decodes to > 9e9 points.
    clean = np.isfinite(points) & (points > 0) & (points < 1e9) & (points % TICK_POINTS == 0)
    return np.asarray(clean, dtype=np.bool_)


def _load_trades(data: Path, day: date, front: Front) -> tuple[Trades, Counter[str]]:
    frame = _read_tape(
        data,
        "trades",
        day,
        front,
        [
            "ts_recv",
            "ts_event",
            "sequence",
            "price",
            "size",
            "side",
            "action",
            "flags",
            "ts_in_delta",
            "depth",
        ],
    )
    t_ns = _recv_ns(frame)
    points = frame["price"].to_numpy(dtype=np.float64)
    qty = frame["size"].to_numpy(dtype=np.int64)
    signs = frame["side"].map({"A": -1, "B": 1, "N": 0})
    if not (
        _valid_prices(points).all()
        and (qty > 0).all()
        and frame["action"].eq("T").all()
        and signs.notna().all()
        and frame["ts_event"].le(frame["ts_recv"]).all()
    ):
        msg = f"invalid trade records for {day}"
        raise ValueError(msg)
    trades = Trades(
        time_ns=t_ns, price_points=points, qty=qty, aggressor=np.asarray(signs, dtype=np.int64)
    )
    return trades, Counter(
        {
            "trade_rows": len(frame),
            "trade_rows_unspecified_side": int(signs.eq(0).sum()),
            "trade_rows_repeated_fields": int(frame.duplicated().sum()),
        }
    )


def _load_quotes(data: Path, day: date, front: Front) -> tuple[Quotes, Counter[str]]:
    frame = _read_tape(
        data,
        "bbo-1s",
        day,
        front,
        [
            "ts_recv",
            "bid_px_00",
            "ask_px_00",
            "bid_sz_00",
            "ask_sz_00",
        ],
    )
    q_ns = _recv_ns(frame)
    if np.any(np.diff(q_ns) <= 0) or np.any(q_ns % NS_PER_S != 0):
        msg = f"ambiguous or misaligned BBO interval ends for {day}"
        raise ValueError(msg)
    bid = frame["bid_px_00"].to_numpy(dtype=np.float64)
    ask = frame["ask_px_00"].to_numpy(dtype=np.float64)
    bid_qty = frame["bid_sz_00"].to_numpy(dtype=np.int64)
    ask_qty = frame["ask_sz_00"].to_numpy(dtype=np.int64)
    clean = _valid_prices(bid) & _valid_prices(ask) & (bid_qty > 0) & (ask_qty > 0)
    positive_spread = ask > bid
    return Quotes(
        time_ns=q_ns,
        bid_points=bid,
        ask_points=ask,
        bid_qty=bid_qty,
        ask_qty=ask_qty,
        valid=clean & positive_spread,
    ), Counter(
        {
            "quote_rows": len(frame),
            "quote_locked": int((ask == bid).sum()),
            "quote_crossed": int((ask < bid).sum()),
            "quote_invalid_price_or_size": int((~clean).sum()),
        }
    )


def trailing_vol_bp(quotes: Quotes, opens_ns: int, close_ns: int) -> Floats:
    """Compute 30 one-minute log-mid returns ending at each minute, in yield bp."""
    minutes = np.arange(opens_ns - VOL_MIN * NS_PER_MIN, close_ns, NS_PER_MIN, dtype=np.int64)
    idx = quotes.asof(minutes)
    mid = np.where(idx >= 0, (quotes.bid_points[idx] + quotes.ask_points[idx]) / 2, np.nan)
    one_min = np.diff(np.log(mid)) * BP_PER_RETURN
    windows = np.lib.stride_tricks.sliding_window_view(one_min, VOL_MIN)
    return np.sqrt(np.square(windows).sum(axis=1))


def _replay_day(
    day: date, quotes: Quotes, trades: Trades, windows: Sequence[EventWindow], audit: Counter[str]
) -> tuple[list[OrderRow], list[PassiveRow], float | None]:
    opens, close = _clock_ns(day, OPEN), _clock_ns(day, CLOSE)
    times = np.arange(opens, close, 5 * NS_PER_MIN, dtype=np.int64)
    deadlines = times[:, None] + np.asarray((0, *REST_S), dtype=np.int64) * NS_PER_S
    indices = quotes.asof(deadlines)
    vol = trailing_vol_bp(quotes, opens, close)[::5]
    audit["candidate_clocks"] += len(times)
    if indices[0, 0] < 0:
        audit["clocks_missing_sizing_quote"] += len(times)
        return [], [], None
    dv01 = contract_dv01_usd(quotes.top(int(indices[0, 0])).mid_points)
    full_size = round(SIZE_DV01_USD / dv01)
    size_qty = dict(zip(SIZES, (10, full_size), strict=True))
    order_rows: list[OrderRow] = []
    passive_rows: list[PassiveRow] = []
    sides: tuple[Side, Side] = (1, -1)
    for i, (entry_raw, rv, quote_indices) in enumerate(zip(times, vol, indices, strict=True)):
        entry_ns = int(entry_raw)
        if overlaps_event(windows, entry_ns, entry_ns + max(REST_S) * NS_PER_S):
            audit["clocks_excluded_by_event"] += 1
            continue
        if (quote_indices < 0).any():
            audit["clocks_missing_entry_or_deadline_quote"] += 1
            continue
        clock_min = OPEN.hour * 60 + 5 * i
        intra = INTRA_FIRST_MIN <= clock_min <= INTRA_LAST_MIN
        audit["kept_clocks"] += 1
        audit["kept_intra_clocks"] += int(intra)
        audit["kept_clocks_missing_rv"] += int(not np.isfinite(rv))
        top, *fallbacks = (quotes.top(int(idx)) for idx in quote_indices)
        mid = top.mid_points
        for side in sides:
            passive = queue_fills(
                trades,
                side,
                max(size_qty.values()),
                top,
                joined_ns=entry_ns,
                expires_ns=entry_ns + max(REST_S) * NS_PER_S,
            )
            cross = imbalance_cross(side, top)
            for size, qty in size_qty.items():
                immediate = cross_now(side, qty, top, entry_ns)
                p0_bp = order_cost_bp(immediate, side, mid)
                resting = {
                    wait: rest_then_cross(passive, side, qty, future, entry_ns + wait * NS_PER_S)
                    for wait, future in zip(REST_S, fallbacks, strict=True)
                }
                executions = (immediate, *resting.values(), immediate if cross else resting[30])
                for policy, fills in zip(POLICIES, executions, strict=True):
                    posted = policy != "P0" and (policy != "P2" or not cross)
                    passive_pieces = [fill for fill in fills if fill.kind != "cross"]
                    cost_bp = order_cost_bp(fills, side, mid)
                    order_rows.append(
                        OrderRow(
                            day=day.isoformat(),
                            decision_ns=entry_ns,
                            hour_et=clock_min // 60,
                            intra=intra,
                            vol_bp=float(rv),
                            policy=policy,
                            size=size,
                            qty=qty,
                            rested=posted,
                            passive_qty=sum(fill.qty for fill in passive_pieces),
                            through_qty=sum(
                                fill.qty for fill in passive_pieces if fill.kind == "through"
                            ),
                            cost_bp=cost_bp,
                            saving_bp=p0_bp - cost_bp,
                            first_fill_s=(fills[0].time_ns - entry_ns) / NS_PER_S,
                            completion_s=(fills[-1].time_ns - entry_ns) / NS_PER_S,
                            first_passive_s=(passive_pieces[0].time_ns - entry_ns) / NS_PER_S
                            if passive_pieces
                            else None,
                            qty_weighted_fill_s=sum(
                                fill.qty * (fill.time_ns - entry_ns) for fill in fills
                            )
                            / (qty * NS_PER_S),
                        )
                    )
                    passive_rows.extend(
                        PassiveRow(
                            ts=fill.time_ns,
                            day=day.isoformat(),
                            side=side,
                            qty=fill.qty,
                            fill_px=fill.price_points,
                            policy=policy,
                            size=size,
                            intra=intra,
                            liquidity_flag="passive",
                        )
                        for fill in passive_pieces
                    )
    return order_rows, passive_rows, dv01


def _markout_calculator() -> MarkoutCalculator:
    repo = Path(__file__).resolve().parents[4]
    path = repo / ".claude/skills/execution-research/scripts/markout_tca.py"
    return cast("MarkoutCalculator", runpy.run_path(str(path))["compute_markouts"])


def _day_markouts(
    calculator: MarkoutCalculator,
    rows: list[PassiveRow],
    quotes: Quotes,
    day: date,
    windows: Sequence[EventWindow],
    *,
    audit: Counter[str],
) -> pd.DataFrame:
    fills = pd.DataFrame(rows).sort_values("ts", kind="stable", ignore_index=True)
    ns = fills["ts"].to_numpy(dtype=np.int64)
    fill_quote_idx = quotes.asof(ns)
    fill_has_quote = fill_quote_idx >= 0
    bid, ask = quotes.bid_points[fill_quote_idx], quotes.ask_points[fill_quote_idx]
    spread = ask - bid
    fill_px = fills["fill_px"].to_numpy(dtype=np.float64)
    outside = (fill_px < bid - 2 * spread) | (fill_px > ask + 2 * spread)
    audit["passive_pieces_outside_bbo_band"] += int((fill_has_quote & outside).sum())
    audit["passive_pieces_without_fill_quote"] += int((~fill_has_quote).sum())
    fills["ts"] = pd.to_datetime(ns, utc=True, unit="ns")
    q = pd.DataFrame(
        {
            "ts": pd.to_datetime(quotes.time_ns[quotes.valid], utc=True, unit="ns"),
            "bid_px": quotes.bid_points[quotes.valid],
            "ask_px": quotes.ask_points[quotes.valid],
        }
    )
    aligned, _ = calculator(
        fills,
        q,
        horizons_s=MARKOUT_S,
        unit="bps",
        max_quote_age_s=QUOTE_AGE_S,
        session_gap_s=QUOTE_AGE_S,
    )
    close_ns = _clock_ns(day, CLOSE)
    out = aligned[["day", "policy", "size", "intra", "qty"]].copy()
    for horizon in MARKOUT_S:
        end_ns = ns + horizon * NS_PER_S
        inside_event = np.fromiter(
            (
                overlaps_event(windows, int(start), int(end))
                for start, end in zip(ns, end_ns, strict=True)
            ),
            dtype=np.bool_,
            count=len(ns),
        )
        suffix = f"{horizon}s"
        fill_mo = aligned[f"fill_markout_{suffix}"].to_numpy(dtype=np.float64)
        as_bp = aligned[f"adverse_selection_{suffix}"].to_numpy(dtype=np.float64) / DURATION
        usable_quote = fill_has_quote & (quotes.asof(end_ns) >= 0) & np.isfinite(fill_mo)
        reason = np.full(len(ns), "observed")
        reason[~usable_quote] = "quote"
        reason[inside_event] = "event"
        reason[end_ns > close_ns] = "close"
        out[f"reason_{suffix}"] = reason
        out[f"fill_markout_{suffix}_bp"] = np.where(
            reason == "observed", fill_mo / DURATION, np.nan
        )
        out[f"adverse_selection_{suffix}_bp"] = np.where(reason == "observed", as_bp, np.nan)
    return out


class MeanBP(TypedDict):
    """Point estimate and CR1 day-cluster inference for a mean in yield bp."""

    n: int
    days: int
    mean_bp: float | None
    se_bp: float | None
    t: float | None


class FillStats(TypedDict):
    """Fill rates and elapsed seconds from decision, for a group of orders."""

    orders: int
    posted_orders: int
    passive_orders: int
    passive_full_orders: int
    ordered_contracts: int
    passive_contracts: int
    trade_through_contracts: int
    posted_rate: float
    passive_any_rate_all: float
    passive_full_rate_all: float
    passive_contract_share_all: float
    passive_any_rate_posted: float | None
    passive_full_rate_posted: float | None
    passive_contract_share_posted: float | None
    completion_rate: float
    first_fill_mean_s: float
    first_fill_median_s: float
    completion_mean_s: float
    completion_median_s: float
    first_passive_mean_s: float | None
    first_passive_median_s: float | None
    contract_weighted_fill_mean_s: float


class Slice(TypedDict):
    """Cost, savings and simulation fill diagnostics for a reporting cell."""

    clocks: str
    size: str
    policy: str
    hour_et: int | None
    volatility_tercile: str | None
    cost: MeanBP
    median_cost_bp: float
    median_cost_day_bootstrap_se_bp: float | None
    saving_vs_p0: MeanBP | None
    fills: FillStats


class Markout(TypedDict):
    """Quantity-weighted passive piece marks and their observation counts."""

    clocks: str
    size: str
    policy: str
    horizon_s: int
    passive_pieces: int
    observed_contracts: int
    omitted_pieces: dict[str, int]
    fill_markout: MeanBP
    adverse_selection: MeanBP


class DV01Summary(TypedDict):
    """Session-level proxy DV01 summarized across eligible dates."""

    min_usd_per_bp: float
    median_usd_per_bp: float
    mean_usd_per_bp: float
    max_usd_per_bp: float
    days_by_full_order_contracts: dict[int, int]


class Trial(TypedDict):
    """Aggregate record for a fixed policy's unconditional estimate result."""

    candidate_id: str
    sample: str
    clocks: str
    size: str
    metric: str
    value: float | None
    t: float | None
    n_obs: int
    units: str
    status: str


class Results(TypedDict):
    """Publishable aggregate results from the frozen estimate replay."""

    study: str
    start: str
    end: str
    code_sha256: str
    confirm: None
    estimate_gate_t: float
    audit: dict[str, int]
    event_calendar: dict[str, int]
    excluded_sessions: dict[str, list[str]]
    dv01: DV01Summary
    volatility_tercile_cutoffs_bp: list[float]
    judgment_calls: dict[str, str]
    results: list[Slice]
    passive_markouts: list[Markout]
    trials: list[Trial]


def _mean_bp(values: Floats, day_codes: Ints, weights: Floats | None = None) -> MeanBP:
    if not len(values):
        return MeanBP(n=0, days=0, mean_bp=None, se_bp=None, t=None)
    w = np.ones(len(values)) if weights is None else weights
    mu = float(np.average(values, weights=w))
    residuals = np.bincount(day_codes, weights=w * (values - mu))
    days = len(residuals)
    se = (
        math.sqrt(days / (days - 1) * float(residuals @ residuals)) / float(w.sum())
        if days > 1
        else None
    )
    return MeanBP(n=len(values), days=days, mean_bp=mu, se_bp=se, t=mu / se if se else None)


def _day_codes(frame: pd.DataFrame) -> Ints:
    return np.asarray(pd.factorize(frame["day"], sort=True)[0], dtype=np.int64)


@cache
def _bootstrap_counts(days: int) -> Ints:
    return np.random.default_rng(BOOTSTRAP_SEED).multinomial(
        days, np.full(days, 1 / days), size=BOOTSTRAP_DRAWS
    )


def _median_se_bp(values: Floats, day_codes: Ints, days: int) -> float | None:
    if days < 2:
        return None
    # A bootstrap day's multiplicity applies to every order of that day. Cumulative counts by
    # unique cost and day let us find each resampled median without materializing its orders.
    unique, codes = np.unique(values, return_inverse=True)
    cumulative = np.zeros((len(unique), days), dtype=np.int64)
    np.add.at(cumulative, (codes, day_codes), 1)
    np.cumsum(cumulative, axis=0, out=cumulative)
    draws = _bootstrap_counts(days)
    total = draws @ cumulative[-1]
    medians = np.zeros(BOOTSTRAP_DRAWS)
    for rank in ((total - 1) // 2, total // 2):
        lower = np.zeros(BOOTSTRAP_DRAWS, dtype=np.int64)
        upper = np.full(BOOTSTRAP_DRAWS, len(unique) - 1, dtype=np.int64)
        while (lower < upper).any():
            probe = (lower + upper) // 2
            at_or_below = (draws * cumulative[probe]).sum(axis=1)
            too_low = at_or_below <= rank
            lower = np.where(too_low, probe + 1, lower)
            upper = np.where(too_low, upper, probe)
        medians += unique[lower] / 2
    return float(medians.std(ddof=1))


def _fill_stats(frame: pd.DataFrame) -> FillStats:
    size = frame["qty"]
    passive = frame["passive_qty"]
    rested = frame["rested"]
    posted_qty = int(size[rested].sum())
    posted_orders = int(rested.sum())
    any_passive = int(passive.gt(0).sum())
    full_passive = int(passive.eq(size).sum())
    passive_qty = int(passive.sum())
    total_qty = int(size.sum())
    first_passive = frame["first_passive_s"].dropna()
    return FillStats(
        orders=len(frame),
        posted_orders=posted_orders,
        passive_orders=any_passive,
        passive_full_orders=full_passive,
        ordered_contracts=total_qty,
        passive_contracts=passive_qty,
        trade_through_contracts=int(frame["through_qty"].sum()),
        posted_rate=posted_orders / len(frame),
        passive_any_rate_all=any_passive / len(frame),
        passive_full_rate_all=full_passive / len(frame),
        passive_contract_share_all=passive_qty / total_qty,
        passive_any_rate_posted=any_passive / posted_orders if posted_orders else None,
        passive_full_rate_posted=full_passive / posted_orders if posted_orders else None,
        passive_contract_share_posted=passive_qty / posted_qty if posted_qty else None,
        completion_rate=1.0,
        first_fill_mean_s=float(frame["first_fill_s"].mean()),
        first_fill_median_s=float(frame["first_fill_s"].median()),
        completion_mean_s=float(frame["completion_s"].mean()),
        completion_median_s=float(frame["completion_s"].median()),
        first_passive_mean_s=float(first_passive.mean()) if len(first_passive) else None,
        first_passive_median_s=float(first_passive.median()) if len(first_passive) else None,
        contract_weighted_fill_mean_s=float(np.average(frame["qty_weighted_fill_s"], weights=size)),
    )


def _cost_slices(orders: pd.DataFrame) -> tuple[list[Slice], list[float]]:
    clocks = orders.drop_duplicates("decision_ns")["vol_bp"].dropna()
    if clocks.empty:
        msg = "no trailing volatility estimates available"
        raise ValueError(msg)
    cuts = [float(x) for x in np.quantile(clocks.to_numpy(dtype=np.float64), [1 / 3, 2 / 3])]
    vol = orders["vol_bp"].to_numpy(dtype=np.float64)
    labels = np.asarray(["low", "mid", "high"])[np.searchsorted(cuts, vol, side="left")]
    orders = orders.assign(volatility_tercile=np.where(np.isfinite(vol), labels, "unclassified"))
    out: list[Slice] = []
    cohorts = (orders, orders.loc[orders["intra"]])
    for clocks_label, cohort in zip(CLOCKS, cohorts, strict=True):
        for axes in ([], ["hour_et"], ["volatility_tercile"], ["hour_et", "volatility_tercile"]):
            for (size, policy, *levels), group in cohort.groupby(
                ["size", "policy", *axes], sort=False
            ):
                by_axis = dict(zip(axes, levels, strict=True))
                day = _day_codes(group)
                values = group["cost_bp"].to_numpy(dtype=np.float64)
                mean = _mean_bp(values, day)
                savings = group["saving_bp"].to_numpy(dtype=np.float64)
                out.append(
                    Slice(
                        clocks=clocks_label,
                        size=str(size),
                        policy=str(policy),
                        hour_et=int(cast("int", by_axis["hour_et"]))
                        if "hour_et" in by_axis
                        else None,
                        volatility_tercile=str(by_axis["volatility_tercile"])
                        if "volatility_tercile" in by_axis
                        else None,
                        cost=mean,
                        median_cost_bp=float(np.median(values)),
                        median_cost_day_bootstrap_se_bp=_median_se_bp(values, day, mean["days"]),
                        saving_vs_p0=None if policy == "P0" else _mean_bp(savings, day),
                        fills=_fill_stats(group),
                    )
                )
    return out, cuts


def _markout_summary(marks: pd.DataFrame) -> list[Markout]:
    out: list[Markout] = []
    if marks.empty:
        return out
    for clocks, cohort in zip(CLOCKS, (marks, marks.loc[marks["intra"]]), strict=True):
        for (size, policy), group in cohort.groupby(["size", "policy"], sort=False):
            for horizon in MARKOUT_S:
                label = f"{horizon}s"
                reason = group[f"reason_{label}"]
                observed = group.loc[reason.eq("observed")]
                day = _day_codes(observed)
                qty = observed["qty"].to_numpy(dtype=np.float64)
                out.append(
                    Markout(
                        clocks=clocks,
                        size=str(size),
                        policy=str(policy),
                        horizon_s=horizon,
                        passive_pieces=len(group),
                        observed_contracts=int(qty.sum()),
                        omitted_pieces={
                            str(k): int(v)
                            for k, v in reason[reason.ne("observed")].value_counts().items()
                        },
                        fill_markout=_mean_bp(
                            observed[f"fill_markout_{label}_bp"].to_numpy(dtype=np.float64),
                            day,
                            qty,
                        ),
                        adverse_selection=_mean_bp(
                            observed[f"adverse_selection_{label}_bp"].to_numpy(dtype=np.float64),
                            day,
                            qty,
                        ),
                    )
                )
    return out


JUDGMENTS = {
    "Sessions and roll days": (
        "Use prior-session volume fronts from the supplied roll table, matching ID and symbol on "
        "each New York session date. Exclude flagged rolls and front changes. Christmas and New "
        "Year's Day have no daytime front session. A half day has no front trade between 14:55 "
        "and 15:00 ET inclusive. That tape rule also catches an outage covering the close. "
        f"[CME holiday hours]({CME_HOLIDAYS})."
    ),
    "Clocks": (
        "Both sides independently every five minutes from 08:00 through 14:55 ET. Repeat the "
        "summary on the 08:30 to 14:25 ET decision subset in the INTRA-1 registration, using both "
        "sides at each clock. Each order is a separate replay with the same unmodified tape. "
        "[INTRA-1 decision grid](../../INTRA-1/README.md#1-definitions)."
    ),
    "Event minutes": (
        "Exclude the full minutes e-1 through e+5 inclusive, corresponding to the interval "
        "[e-1 min, e+6 min). Drop a clock if its longest order could overlap that interval. "
        "Use supplied 08:30 BLS and 10:00 releases, 13:00 competitive note and bond auction closes "
        "and scheduled FOMC statements. Coalesce repeated clocks. The 10:00 calendar is rule-based "
        "and includes the flagged January dates."
    ),
    "Quote and trade clocks": (
        "Use BBO interval-end `ts_recv` and trade receive `ts_recv`, both in UTC. Use the latest "
        "BBO at or before the query, with maximum age 30 seconds. A locked, crossed, one-sided or "
        "invalid last snapshot makes that query unavailable. Require a decision quote and all "
        "four deadline quotes for common support. Keep trade rows in feed order, including ties "
        "and repeated fields. The extract has no unique trade ID. "
        f"[Databento BBO]({DATABENTO_BBO}), [Databento trades]({DATABENTO_TRADES})."
    ),
    "Queue through quote moves": (
        "Hold the original limit and join-depth queue until expiry even when the touch moves away "
        "and comes back. Deplete the queue with contra-side volume at the limit. Any strict "
        "trade-through fills the remainder at the limit, including prints with unspecified side. "
        "Keep the original queue through cancellations and "
        "depth resets. The skill's generic queue simulator credits quote moves and depth drops, so "
        "the replay implements the registered trade-only FIFO rule directly. "
        f"[Databento CME normalization]({DATABENTO_MDP})."
    ),
    "Partial fills and ties": (
        "The contract that exactly clears the queue ahead earns no fill. Credit surplus contracts "
        "in order up to the requested amount. A trade's timestamp must be strictly after joining "
        "and strictly before T. Cross the open remainder at T, with fresh display at or before T. "
        "Use the same queue path for each T and size, clipping it to the order."
    ),
    "Taking liquidity": (
        "Use the opposing displayed size first. Price every additional contract one outright tick "
        "worse. CME ZN is USD 1,000 per point and one tick is 1/64 point (USD 15.625). L1 measures "
        "visible touch depth. Deeper book impact, hidden liquidity, explicit costs, transmission "
        "latency and tape response are outside this approximation. "
        f"[CME ZN contract specifications]({CME_SPEC})."
    ),
    "Daily size and cost": (
        "Set the day's full clip using the 08:00 ET as-of mid P, with DV01 per contract equal to "
        "6.3 x P x USD 1,000 / 10,000. Round USD 3,000 divided by DV01 to the nearest contract "
        "(ties to even). The plan supplies the 6.3 CTD-duration proxy. CME supplies the contract "
        "multiplier and duration approximation. Use the decision mid for the return denominator "
        "of each order and weight fills by contracts. A positive signed cost is paid. "
        f"[CME DV01 calculation]({CME_DV01})."
    ),
    "P2 decision": (
        "Cross for I > 0.3 on buys or I < -0.3 on sells. Equality rests for 30 seconds. "
        "The rest branch shares the P1-30s replay."
    ),
    "Volatility": (
        "Use the square root of the sum of squared one-minute log-mid returns over the preceding "
        "30 minutes, through the decision, in yield bp. Warm up from 07:30 ET on the same session. "
        "Historical event minutes can enter the trailing measurement. Estimate pooled tercile cuts "
        "across unique retained clocks, assign ties downward and reuse the cuts for the INTRA-1 "
        "subset. The cuts describe the sample. Missing volatility has its own reporting cell."
    ),
    "Inference": (
        "Give every order equal weight. Pair P0 and the alternative on decision, side and size, "
        "then calculate P0 cost minus alternative cost. CR1 standard errors use New York session "
        "days and retain all within-day dependence. Bootstrap medians with 1,000 whole-day draws "
        "of the sample's cluster count, seed 20261207, with the volatility cuts fixed."
    ),
    "Fill rates and elapsed time": (
        "Report how often orders fill partly or fully passively and what share of contracts do. "
        "Use all orders as the displayed denominator, including P2 immediate crosses. Also report "
        "the conditional rates among posted orders in JSON. Time starts at decision. First fill "
        "and completion include immediate and deadline crosses. Passive wait conditions on at "
        "least one passive fill."
    ),
    "Markouts": (
        "Use each passive piece's trade timestamp and quantity, with the skill's causal "
        "`markout_tca.py` and the fill-time as-of mid as denominator. Report signed future mid "
        "minus fill (positive favorable) and negative signed mid-to-mid change (positive adverse). "
        "Censor a horizon if it touches an event minute, passes 15:00 ET or lacks valid as-of "
        "quotes in the same observed session segment. Cluster by day and weight by contracts."
    ),
}


def measure_estimate(data: Path) -> Results:
    """Read the supplied estimate extract only and return aggregate EXEC-1 statistics."""
    fronts = _load_fronts(data)
    windows, event_counts = _load_events(data)
    markouts = _markout_calculator()
    audit: Counter[str] = Counter()
    excluded: dict[str, list[str]] = {
        k: [] for k in ("closed", "roll", "half_day", "no_sizing_quote")
    }
    order_rows: list[OrderRow] = []
    day_marks = []
    dv01_by_day = []
    for stamp in pd.bdate_range(START, END):
        day = stamp.date()
        audit["estimate_weekdays"] += 1
        if day in CLOSED or day == INCIDENT:
            excluded["closed"].append(day.isoformat())
            continue
        front = fronts.get(day)
        if front is None:
            msg = f"missing volume-selected ZN front for {day}"
            raise ValueError(msg)
        if front.rolled:
            excluded["roll"].append(day.isoformat())
            continue
        trades, trade_audit = _load_trades(data, day, front)
        if trades.time_ns[-1] < _clock_ns(day, time(14, 55)):
            excluded["half_day"].append(day.isoformat())
            continue
        quotes, quote_audit = _load_quotes(data, day, front)
        audit.update(trade_audit)
        audit.update(quote_audit)
        orders, passive, dv01 = _replay_day(day, quotes, trades, windows.get(day, ()), audit)
        if dv01 is None:
            excluded["no_sizing_quote"].append(day.isoformat())
            continue
        if not orders:
            msg = f"no supported comparison clocks in the regular session on {day}"
            raise ValueError(msg)
        audit["eligible_sessions"] += 1
        dv01_by_day.append(dv01)
        order_rows.extend(orders)
        if passive:
            day_marks.append(
                _day_markouts(markouts, passive, quotes, day, windows.get(day, ()), audit=audit)
            )
    if not order_rows:
        msg = "the EXEC-1 estimate tape has no eligible orders"
        raise ValueError(msg)
    results, cuts = _cost_slices(pd.DataFrame(order_rows))
    marks = _markout_summary(
        pd.concat(day_marks, ignore_index=True) if day_marks else pd.DataFrame()
    )
    trials = []
    for row in _overall(results):
        test = row["saving_vs_p0"] or row["cost"]
        trials.append(
            Trial(
                candidate_id=f"EXEC-1/{row['policy']}",
                sample="estimate",
                clocks=row["clocks"],
                size=row["size"],
                metric="saving_vs_p0_bp" if row["saving_vs_p0"] else "cost_bp",
                value=test["mean_bp"],
                t=test["t"],
                n_obs=test["n"],
                units="yield bp per order",
                status="ok",
            )
        )
    return Results(
        study="EXEC-1",
        start=START.isoformat(),
        end=END.isoformat(),
        code_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        confirm=None,
        estimate_gate_t=GATE_T,
        audit=dict(audit),
        event_calendar=event_counts,
        excluded_sessions=excluded,
        dv01=DV01Summary(
            min_usd_per_bp=min(dv01_by_day),
            median_usd_per_bp=float(np.median(dv01_by_day)),
            mean_usd_per_bp=float(np.mean(dv01_by_day)),
            max_usd_per_bp=max(dv01_by_day),
            days_by_full_order_contracts=dict(
                sorted(Counter(round(SIZE_DV01_USD / dv01) for dv01 in dv01_by_day).items())
            ),
        ),
        volatility_tercile_cutoffs_bp=cuts,
        judgment_calls=JUDGMENTS,
        results=results,
        passive_markouts=marks,
        trials=trials,
    )


def _overall(slices: Sequence[Slice]) -> list[Slice]:
    rows = [row for row in slices if row["hour_et"] is None and row["volatility_tercile"] is None]
    return sorted(
        rows,
        key=lambda row: (
            CLOCKS.index(row["clocks"]),
            SIZES.index(row["size"]),
            POLICIES.index(row["policy"]),
        ),
    )


def _f(value: float | None, digits: int = 4) -> str:
    return "—" if value is None else f"{value:.{digits}f}"


def _cost_panels(results: Results) -> list[str]:
    out = []
    for by_hour, label in ((True, "New York hour"), (False, "Trailing volatility tercile")):
        cells = {
            (
                row["clocks"],
                row["size"],
                row["hour_et"] if by_hour else row["volatility_tercile"],
                row["policy"],
            ): row
            for row in results["results"]
            if (row["hour_et"] is not None) == by_hour
            and (row["volatility_tercile"] is None) == by_hour
        }
        levels: Sequence[int | str] = (
            range(8, 15) if by_hour else ("low", "mid", "high", "unclassified")
        )
        out.extend(
            [
                "",
                f"### {label}",
                "",
                f"| Clocks | Size | {label} | {' | '.join(POLICIES)} |",
                "|" + "---|" * (3 + len(POLICIES)),
            ]
        )
        for clocks in CLOCKS:
            for size in SIZES:
                for level in levels:
                    if (clocks, size, level, "P0") not in cells:
                        continue
                    values = [cells[clocks, size, level, policy] for policy in POLICIES]
                    metrics = " | ".join(
                        f"{_f(row['cost']['mean_bp'])} ({_f(row['cost']['se_bp'])}) / "
                        f"{_f(row['median_cost_bp'])} "
                        f"({_f(row['median_cost_day_bootstrap_se_bp'])})"
                        for row in values
                    )
                    name = f"{level:02d}:00" if isinstance(level, int) else level
                    out.append(f"| {clocks} | {size} | {name} | {metrics} |")
    return out


def render_report(results: Results) -> str:
    """Render the estimate report from aggregate statistics with no tape-level output."""
    rows = _overall(results["results"])
    headline = [row for row in rows if row["size"] == SIZES[1] and row["policy"] == "P2"]
    audit, dv01 = results["audit"], results["dv01"]
    exclusions = results["excluded_sessions"]
    event = results["event_calendar"]
    n_days, weekdays = audit["eligible_sessions"], audit["estimate_weekdays"]
    quote_misses = audit.get("clocks_missing_entry_or_deadline_quote", 0)
    size_misses = audit.get("clocks_missing_sizing_quote", 0)
    event_misses = audit.get("clocks_excluded_by_event", 0)
    uncertain_releases = event.get("release_1000_flagged_uncertain_rows", 0)
    rv_misses = audit.get("kept_clocks_missing_rv", 0)
    lower_cut, upper_cut = results["volatility_tercile_cutoffs_bp"]
    lines = [
        "# EXEC-1 · ZN execution on the estimate window",
        "",
        f"{results['start']} through {results['end']}. Costs and savings are yield bp per order.",
        "",
    ]
    for row in headline:
        saving = row["saving_vs_p0"]
        assert saving is not None
        t = saving["t"]
        gate = "met" if t is not None and t >= results["estimate_gate_t"] else "missed"
        lines.append(
            f"- **{row['clocks']}, USD 3k DV01.** P2 saved {_f(saving['mean_bp'])} bp "
            f"per order against P0 (day-clustered t = {_f(t, 2)}). It {gate} the estimate leg "
            f"of the t ≥ {results['estimate_gate_t']:g} gate."
        )
    lines.extend(
        [
            "",
            "The registered headline is the full-size P2 comparison in the confirm window. "
            "Confirmation is pending and requires t ≥ 2 in both windows.",
            "",
            "## Coverage and sizing",
            "",
            f"- The replay covered {n_days} of {weekdays} New York weekdays. "
            f"Full closures fell on {', '.join(exclusions['closed'])}. "
            f"Rolls fell on {', '.join(exclusions['roll'])}. "
            f"Half days fell on {', '.join(exclusions['half_day'])}.",
            f"- {audit['kept_clocks']:,} of {audit['candidate_clocks']:,} clocks remained after "
            f"{event_misses:,} event exclusions, {size_misses:,} "
            f"missing sizing quotes and {quote_misses:,} missing entry or deadline quotes. "
            f"{audit['kept_intra_clocks']:,} retained clocks fall on the INTRA-1 grid.",
            f"- The calendars supply {event['bls_unique_clocks']} BLS, "
            f"{event['release_1000_unique_clocks']} 10:00, {event['auction_unique_clocks']} "
            f"13:00 auction and {event['fomc_unique_clocks']} scheduled FOMC clocks. "
            f"{event.get('auction_outside_registered_clock', 0)} auction rows close at 11:30 ET. "
            f"{uncertain_releases} 10:00 rows carry the January flag.",
            f"- The median DV01 proxy was USD {dv01['median_usd_per_bp']:.2f} per bp per contract "
            f"(range {dv01['min_usd_per_bp']:.2f} to {dv01['max_usd_per_bp']:.2f}). "
            "Full order sizes were "
            + ", ".join(
                f"{qty} contracts on {days} days"
                for qty, days in dv01["days_by_full_order_contracts"].items()
            )
            + ".",
            f"- Trailing volatility cutoffs were {_f(lower_cut)} and {_f(upper_cut)} bp. "
            f"{rv_misses:,} retained clocks had unavailable volatility.",
            f"- In {audit['quote_rows']:,} regular-session and warm-up quotes, the audit found "
            f"{audit['quote_locked']:,} locks, {audit['quote_crossed']:,} crosses and "
            f"{audit['quote_invalid_price_or_size']:,} invalid prices or sizes. In "
            f"{audit['trade_rows']:,} trades, {audit['trade_rows_unspecified_side']:,} have an "
            f"unspecified side and {audit['trade_rows_repeated_fields']:,} repeat all selected "
            "trade fields. "
            f"{audit.get('passive_pieces_outside_bbo_band', 0):,} passive pieces across policies "
            "and sizes were more than two spreads outside the fill-time BBO.",
            "",
            "## Cost per order and paired savings",
            "",
            "Positive cost is paid. Positive savings favor the alternative. Both means use "
            "day-clustered standard errors. Median standard errors use the day bootstrap.",
            "",
            "| Clocks | Size | Policy | Orders | Days | Mean | Mean SE | Median | Median SE | "
            "Saving | Saving SE | Saving t |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in rows:
        cost, saving = row["cost"], row["saving_vs_p0"]
        diff = (
            [_f(saving[k], 2 if k == "t" else 4) for k in ("mean_bp", "se_bp", "t")]
            if saving
            else ["—"] * 3
        )
        lines.append(
            f"| {row['clocks']} | {row['size']} | {row['policy']} | "
            f"{cost['n']:,} | {cost['days']} | "
            f"{_f(cost['mean_bp'])} | {_f(cost['se_bp'])} | {_f(row['median_cost_bp'])} | "
            f"{_f(row['median_cost_day_bootstrap_se_bp'])} | {' | '.join(diff)} |"
        )
    lines.extend(
        [
            "",
            "## Passive fill rates and timing",
            "",
            "Percentages use all orders or contracts in each group. Every replayed order completes "
            "under the fixed crossing assumption. Times show mean / median seconds from decision. "
            "The first passive fill column uses orders with a passive fill.",
            "",
            "| Clocks | Size | Policy | Posted % | Any passive % | All passive % | "
            "Contracts passive % | First fill s | Completion s | First passive s |",
            "|---|---|---|---:|---:|---:|---:|---:|---:|---:|",
        ]
    )
    for row in rows:
        f = row["fills"]
        lines.append(
            f"| {row['clocks']} | {row['size']} | {row['policy']} | {f['posted_rate']:.1%} | "
            f"{f['passive_any_rate_all']:.1%} | {f['passive_full_rate_all']:.1%} | "
            f"{f['passive_contract_share_all']:.1%} | {f['first_fill_mean_s']:.2f} / "
            f"{f['first_fill_median_s']:.2f} | {f['completion_mean_s']:.2f} / "
            f"{f['completion_median_s']:.2f} | {_f(f['first_passive_mean_s'], 2)} / "
            f"{_f(f['first_passive_median_s'], 2)} |"
        )
    lines.extend(
        [
            "",
            "## Passive fill markouts",
            "",
            "Cells show signed fill markout / adverse selection in yield bp, followed by observed "
            "contracts. Both means are contract-weighted. Positive markout favors the position. "
            "Positive adverse selection is unfavorable. P0 crosses at entry. JSON includes "
            "standard errors and omitted piece counts by horizon and reason.",
            "",
            "| Clocks | Size | Policy | +10 s | +60 s | +300 s |",
            "|---|---|---|---:|---:|---:|",
        ]
    )
    marks = {
        (m["clocks"], m["size"], m["policy"], m["horizon_s"]): m
        for m in results["passive_markouts"]
    }
    for row in rows:
        cells = []
        for horizon in MARKOUT_S:
            m = marks.get((row["clocks"], row["size"], row["policy"], horizon))
            cells.append(
                f"{_f(m['fill_markout']['mean_bp'])} / {_f(m['adverse_selection']['mean_bp'])} "
                f"({m['observed_contracts']:,})"
                if m
                else "—"
            )
        if row["policy"] != "P0":
            lines.append(
                f"| {row['clocks']} | {row['size']} | {row['policy']} | {' | '.join(cells)} |"
            )
    lines.extend(
        [
            "",
            "## Cost by hour and volatility",
            "",
            "Cells show mean (SE) / median (SE), in yield bp. The full hour-by-volatility table, "
            "paired savings and fill statistics for each cell are in [results.json](results.json).",
            *_cost_panels(results),
            "",
            "## Judgment calls",
            "",
            "| Choice | Implementation |",
            "|---|---|",
            *(f"| {label} | {decision} |" for label, decision in results["judgment_calls"].items()),
            "",
            "## Reproduction",
            "",
            "Point `USTALPHA_DATA_DIR` to the estimate extract and run from the repository root.",
            "",
            "```sh",
            "uv run --locked python research/signals/EXEC-1/codex/exec1.py",
            "```",
            "",
            "The JSON includes the "
            "source hash and the aggregate trial ledger for the fixed policies. "
            "[EXEC-1 measurement plan](../README.md).",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    """Write the estimate-only aggregate JSON and report into this contribution folder."""
    path = os.environ.get("USTALPHA_DATA_DIR")
    if not path:
        msg = "USTALPHA_DATA_DIR must point to the EXEC-1 estimate extract"
        raise ValueError(msg)
    results = measure_estimate(Path(path))
    output = Path(__file__).resolve().parent
    payload = json.dumps(results, indent=2, ensure_ascii=False, allow_nan=False) + "\n"
    report = render_report(results)
    (output / "results.json").write_text(payload, encoding="utf-8")
    (output / "REPORT.md").write_text(report, encoding="utf-8")


if __name__ == "__main__":
    main()
