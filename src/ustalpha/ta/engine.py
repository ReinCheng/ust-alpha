"""TA-SCAN engine: target positions at bar closes -> trades, daily net and gross (yield bp).

Exact semantics: ``research/signals/L0/claude/ta_scan/INTERFACE.md`` (and ``catalogue.md``,
"Common conventions"). In short, for a decision at bar close tau (New York time, on the session's
own date): OPEN zone 08:20 <= tau <= 14:30 (position := target), HOLD zone 14:30 < tau < 14:55
(keep if the target agrees, else flat), FLAT otherwise; quiet variant: tau inside a blocked window
is FLAT. A decision fills at the close of the one-minute bar starting at tau (one-minute delay,
forward-filled in the session). Forced exits fill at their own minute: 14:55 (or the session's
last bar if earlier) and, in the quiet variant, the start of each blocked window. Each trade pays
two desk orders at USD 3k DV01; gross yield bp = side x (exit / entry - 1) x 1e4 / duration.
"""

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import StrEnum
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.ta import bars as tabars

type IntArray = npt.NDArray[np.int64]
type FloatArray = npt.NDArray[np.float64]

DURATION: Final[dict[str, float]] = {"ZF": 4.4, "ZN": 6.3, "TN": 8.0, "ZB": 15.0, "UB": 22.0}
OPEN_LO: Final = 8 * 60 + 20
OPEN_HI: Final = 14 * 60 + 30  # inclusive
FLAT_AT: Final = 14 * 60 + 55
DAILY_WINDOWS: Final = ((8 * 60, 9 * 60), (9 * 60 + 30, 10 * 60 + 30))
AUCTION_WINDOW: Final = (12 * 60 + 30, 13 * 60 + 30)
FOMC_FROM: Final = 13 * 60 + 30
FOMC_LEAD: Final = 30  # minutes before an earlier statement (12:30 in 2011-12)
_DAY_END: Final = 24 * 60
_MIN_NS: Final = 60_000_000_000
_ZONE_FLAT: Final = 0
_ZONE_OPEN: Final = 1
_ZONE_HOLD: Final = 2


class Variant(StrEnum):
    """Filter variant of the trading window."""

    ALL = "all"
    QUIET = "quiet"


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Event calendars used by the quiet variant (and available to rules)."""

    fomc_block_from: Mapping[date, int]  # New York minute of day from which the day is blocked
    auction_days: frozenset[date]
    bls_days: frozenset[date] = frozenset()


@dataclass(frozen=True, slots=True, kw_only=True)
class Context:
    """What a rule function knows besides its bars (see INTERFACE.md)."""

    root: str
    contract: int
    bar_minutes: int
    sessions: tuple[date, ...]
    bars_by_size: Mapping[int, pd.DataFrame]
    calendars: Calendars
    aux: Mapping[str, Mapping[int, pd.DataFrame]] = field(default_factory=dict)


type RuleFn = Callable[[pd.DataFrame, Context], pd.Series]


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleSpec:
    """One catalogue rule: ID, the bar sizes it runs on, and its target function."""

    id: str
    bar_sizes: tuple[int, ...]
    fn: RuleFn


def _hhmm(s: str) -> int:
    t = time.fromisoformat(s.strip())
    return t.hour * 60 + t.minute


def calendars_from_frames(
    fomc_events: pd.DataFrame, auctions: pd.DataFrame, bls: pd.DataFrame | None = None
) -> Calendars:
    """Calendars from the extract's CSV frames.

    Args:
        fomc_events: ``fomc_events.csv`` (``date``, ``statement_et`` HH:MM New York).
        auctions: ``coupon_auctions_to_2018.csv`` (``auction_date``); every row is a coupon
            auction day (notes, bonds, TIPS, FRNs).
        bls: ``us_bls_0830.csv`` (``date``), optional.

    Returns:
        ``Calendars``; an FOMC day is blocked from min(13:30, statement - 30 minutes).
    """
    fb: dict[date, int] = {}
    for d, st in zip(fomc_events["date"], fomc_events["statement_et"], strict=True):
        day = date.fromisoformat(str(d))
        start = min(FOMC_FROM, _hhmm(str(st)) - FOMC_LEAD)
        fb[day] = min(start, fb.get(day, _DAY_END))
    auc = frozenset(date.fromisoformat(str(d)) for d in auctions["auction_date"])
    bl = frozenset() if bls is None else frozenset(date.fromisoformat(str(d)) for d in bls["date"])
    return Calendars(fomc_block_from=fb, auction_days=auc, bls_days=bl)


def blocked_windows(day: date, cal: Calendars) -> list[tuple[int, int]]:
    """Quiet-variant blocked windows of a session date, New York minutes, half-open."""
    out = list(DAILY_WINDOWS)
    if day in cal.auction_days:
        out.append(AUCTION_WINDOW)
    if day in cal.fomc_block_from:
        out.append((cal.fomc_block_from[day], _DAY_END))
    return out


# ---------------------------------------------------------------------------------------------
# Market: one root, its bars per size, fills and forced exits
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class EventPlan:
    """Decision and forced-exit events of one bar size and variant (rule-independent)."""

    zone: IntArray  # per bar: 0 flat, 1 open, 2 hold
    hold_rank: IntArray  # per bar: position inside its HOLD run (0 = not hold)
    ev_bar: IntArray  # per event: bar index of a decision, -1 for a forced exit
    ev_time: IntArray  # per event: fill time (ns UTC)
    ev_price: FloatArray  # per event: fill price
    ev_sess: IntArray  # per event: session index


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """One root's development data prepared for the engine."""

    root: str
    duration: float
    round_trip_bp: float
    calendars: Calendars
    sessions: tuple[date, ...]  # every session with front bars
    eligible: npt.NDArray[np.bool_]  # per session: a one-minute bar in 08:20-14:30 on its date
    bars: Mapping[int, pd.DataFrame]  # size -> bars (all segments, time order); 1 = minutes
    seg_bounds: Mapping[int, list[tuple[int, int]]]  # size -> [(start, stop)) per segment
    seg_contract: tuple[int, ...]
    seg_sessions: tuple[tuple[date, ...], ...]
    plans: Mapping[tuple[int, Variant], EventPlan]
    aux: Mapping[str, Mapping[int, pd.DataFrame]]


def _ny_ns(day: date, minute: int) -> int:
    ts = pd.Timestamp(datetime.combine(day, time(minute // 60, minute % 60)), tz=tabars.NY)
    return int(ts.tz_convert("UTC").value)


def _price_at(m_time: IntArray, m_close: FloatArray, m_sess: IntArray, t: IntArray,
              sess: IntArray) -> FloatArray:  # fmt: skip
    """Close of the last one-minute bar closing at or before ``t`` in session ``sess`` (or NaN)."""
    i = np.searchsorted(m_time, t, side="right") - 1
    ok = (i >= 0) & (m_sess[np.maximum(i, 0)] == sess)
    return np.where(ok, m_close[np.maximum(i, 0)], np.nan)


def _plan(
    b: pd.DataFrame,
    *,
    sess_of_bar: IntArray,
    variant: Variant,
    flat_ns: IntArray,
    windows_ns: Sequence[list[tuple[int, int, int]]],
    minute: tuple[IntArray, FloatArray, IntArray],
) -> EventPlan:
    m_time, m_close, m_sess = minute
    tau = pd.DatetimeIndex(b.index).as_unit("ns").asi8.astype(np.int64)
    tod = b["tod_ny"].to_numpy(dtype=np.int64)
    on = b["on_day"].to_numpy(dtype=bool)
    fill_t = tau + _MIN_NS
    zone = np.full(len(b), _ZONE_FLAT, dtype=np.int64)
    zone[on & (tod >= OPEN_LO) & (tod <= OPEN_HI)] = _ZONE_OPEN
    zone[on & (tod > OPEN_HI) & (tod < FLAT_AT)] = _ZONE_HOLD
    zone[fill_t >= flat_ns[sess_of_bar]] = _ZONE_FLAT
    forced_t: list[int] = []
    forced_s: list[int] = []
    for s, f in enumerate(flat_ns.tolist()):
        if f > 0:
            forced_t.append(f)
            forced_s.append(s)
    if variant is Variant.QUIET:
        nwin = max((len(w) for w in windows_ns), default=0)
        los = np.full((len(windows_ns), max(nwin, 1)), np.iinfo(np.int64).max, dtype=np.int64)
        his = np.full((len(windows_ns), max(nwin, 1)), np.iinfo(np.int64).min, dtype=np.int64)
        for s, wins in enumerate(windows_ns):
            for j, (lo, hi, lo_min) in enumerate(wins):
                los[s, j], his[s, j] = lo, hi
                # a forced exit at a window start inside the trading day (none needed before
                # 08:20: no position can be open then)
                if lo_min >= OPEN_LO and lo < flat_ns[s]:
                    forced_t.append(lo)
                    forced_s.append(s)
        blocked = np.zeros(len(b), dtype=bool)
        for j in range(nwin):
            blocked |= (tau >= los[sess_of_bar, j]) & (tau < his[sess_of_bar, j])
        zone[blocked & on] = _ZONE_FLAT
    # rank inside HOLD runs (a run follows the previous bar of the same session)
    hold = zone == _ZONE_HOLD
    rank = np.zeros(len(b), dtype=np.int64)
    for i in np.flatnonzero(hold).tolist():
        prev_hold = i > 0 and hold[i - 1] and sess_of_bar[i - 1] == sess_of_bar[i]
        rank[i] = rank[i - 1] + 1 if prev_hold else 1
    dec = np.flatnonzero(zone != _ZONE_FLAT)
    d_time = fill_t[dec]
    d_sess = sess_of_bar[dec]
    f_time = np.asarray(forced_t, dtype=np.int64)
    f_sess = np.asarray(forced_s, dtype=np.int64)
    ev_time = np.concatenate([d_time, f_time])
    ev_sess = np.concatenate([d_sess, f_sess])
    ev_bar = np.concatenate([dec.astype(np.int64), np.full(len(f_time), -1, dtype=np.int64)])
    # time order; at equal times a decision comes before a forced exit (never happens on the grid)
    order = np.lexsort((ev_bar < 0, ev_time))
    ev_time, ev_sess, ev_bar = ev_time[order], ev_sess[order], ev_bar[order]
    # forced exits fill at the close of the bar ending at their time (price known then)
    price = _price_at(m_time, m_close, m_sess, ev_time, ev_sess)
    if np.isnan(price).any():
        msg = "an event has no price in its session"
        raise ValueError(msg)
    return EventPlan(zone=zone, hold_rank=rank, ev_bar=ev_bar, ev_time=ev_time, ev_price=price,
                     ev_sess=ev_sess)  # fmt: skip


def build_market(
    root: str,
    raw: pd.DataFrame,
    front: Mapping[date, int],
    calendars: Calendars,
    round_trip_bp: float,
    *,
    start: date | None = None,
    sizes: Sequence[int] = tabars.BAR_SIZES,
    aux: Mapping[str, Mapping[int, pd.DataFrame]] | None = None,
) -> Market:
    """Prepare one root: front bars per size, segments, eligible sessions and event plans.

    Args:
        root: traded root (a key of ``DURATION``).
        raw: the root's one-minute bars (``bars.RAW_COLS``; ``session_date`` as ``date``).
        front: session -> front ``instrument_id``.
        calendars: event calendars.
        round_trip_bp: desk cost of two orders at USD 3k DV01, yield bp (never written out).
        start: first session to keep (TN: 2016-01-11).
        sizes: bar sizes to build.
        aux: other roots' bars for rules (``Context.aux``).

    Returns:
        The ``Market``.
    """
    if root not in DURATION:
        msg = f"no duration proxy for {root}"
        raise ValueError(msg)
    r = raw.loc[raw["session_date"] >= start] if start is not None else raw
    fr = tabars.front_only(r, front)
    mins = tabars.minute_bars(fr)
    sessions = tuple(sorted(set(mins["session_date"].tolist())))
    s_index = {d: i for i, d in enumerate(sessions)}
    m_sess = np.asarray([s_index[d] for d in mins["session_date"].tolist()], dtype=np.int64)
    m_time = pd.DatetimeIndex(mins.index).as_unit("ns").asi8.astype(np.int64)
    m_close = mins["close"].to_numpy(dtype=float)
    tod = mins["tod_ny"].to_numpy(dtype=np.int64)
    on = mins["on_day"].to_numpy(dtype=bool)
    # eligible: a one-minute bar starting in 08:20..14:30 (close 08:21..14:31) on the session date
    start_tod = (tod - 1) % _DAY_END
    in_hours = on & (start_tod >= OPEN_LO) & (start_tod <= OPEN_HI)
    eligible = np.bincount(m_sess[in_hours], minlength=len(sessions)) > 0
    # forced-flat time per session: 14:55 or the last bar's close if earlier (0: no bar that day)
    last_close = np.full(len(sessions), np.iinfo(np.int64).min, dtype=np.int64)
    np.maximum.at(last_close, m_sess[on], m_time[on])
    flat_ns = np.zeros(len(sessions), dtype=np.int64)
    windows_ns: list[list[tuple[int, int, int]]] = []
    for i, d in enumerate(sessions):
        day_end = _ny_ns(d, 0) + 30 * 3600 * 10**9  # beyond any bar of the session date
        wins = [(_ny_ns(d, lo), _ny_ns(d, hi) if hi < _DAY_END else day_end, lo)
                for lo, hi in blocked_windows(d, calendars)]  # fmt: skip
        windows_ns.append(wins)
        if eligible[i]:
            flat_ns[i] = min(_ny_ns(d, FLAT_AT), int(last_close[i]))
    seg = tabars.segments(front, sessions)
    bars_by: dict[int, pd.DataFrame] = {1: mins}
    for b in sizes:
        bars_by[b] = tabars.resample(mins, b)
    seg_bounds: dict[int, list[tuple[int, int]]] = {}
    for b, df in bars_by.items():
        ids = df["instrument_id"].to_numpy(dtype=np.int64)
        cuts = np.flatnonzero(np.diff(ids) != 0) + 1
        st = np.concatenate([[0], cuts]).tolist()
        en = [*cuts.tolist(), len(df)]
        if len(st) != len(seg):
            msg = f"{root} {b}m: {len(st)} contract runs in bars but {len(seg)} segments"
            raise ValueError(msg)
        seg_bounds[b] = list(zip(st, en, strict=True))
    plans: dict[tuple[int, Variant], EventPlan] = {}
    minute = (m_time, m_close, m_sess)
    for b in sizes:
        df = bars_by[b]
        sob = np.asarray([s_index[d] for d in df["session_date"].tolist()], dtype=np.int64)
        for v in Variant:
            plans[b, v] = _plan(df, sess_of_bar=sob, variant=v, flat_ns=flat_ns,
                                  windows_ns=windows_ns, minute=minute)  # fmt: skip
    return Market(root=root, duration=DURATION[root], round_trip_bp=round_trip_bp,
                  calendars=calendars, sessions=sessions, eligible=eligible, bars=bars_by,
                  seg_bounds=seg_bounds, seg_contract=tuple(c for c, _ in seg),
                  seg_sessions=tuple(tuple(s) for _, s in seg), plans=plans,
                  aux=aux or {})  # fmt: skip


# ---------------------------------------------------------------------------------------------
# Running a rule
# ---------------------------------------------------------------------------------------------


def rule_targets(spec: RuleSpec, market: Market, bar_minutes: int) -> FloatArray:
    """Target position at every bar of one size, the rule called once per contract segment.

    Raises:
        ValueError: if the rule returns a wrong index, NaN or a value outside {-1, 0, 1}.
    """
    df = market.bars[bar_minutes]
    out = np.zeros(len(df))
    for k, (a, z) in enumerate(market.seg_bounds[bar_minutes]):
        by_size = {b: d.iloc[slice(*market.seg_bounds[b][k])] for b, d in market.bars.items()}
        ctx = Context(root=market.root, contract=market.seg_contract[k], bar_minutes=bar_minutes,
                      sessions=market.seg_sessions[k], bars_by_size=by_size,
                      calendars=market.calendars, aux=market.aux)  # fmt: skip
        seg = df.iloc[a:z]
        tgt = spec.fn(seg, ctx)
        if not isinstance(tgt, pd.Series) or not tgt.index.equals(seg.index):
            msg = f"{spec.id}: target must be a Series on the bars' index"
            raise ValueError(msg)
        v = tgt.to_numpy(dtype=float)
        if np.isnan(v).any() or not np.isin(v, (-1.0, 0.0, 1.0)).all():
            msg = f"{spec.id}: target values must be -1, 0 or +1 without NaN"
            raise ValueError(msg)
        out[a:z] = v
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class SettingResult:
    """Trades (no prices) and daily series of one rule setting."""

    trades: pd.DataFrame  # session, side, entry_ns, exit_ns, hold_min, gross_bp, net_bp
    daily_net_bp: pd.Series  # eligible sessions, 0 without a trade
    daily_gross_bp: pd.Series


def positions(plan: EventPlan, target: FloatArray) -> FloatArray:
    """Engine position after each decision bar (zone logic; HOLD keeps only an agreeing target)."""
    d = np.where(plan.zone == _ZONE_OPEN, target, 0.0)
    if (plan.hold_rank > 0).any():
        for r in range(1, int(plan.hold_rank.max()) + 1):
            i = np.flatnonzero(plan.hold_rank == r)
            prev = d[i - 1]
            d[i] = np.where(target[i] == prev, prev, 0.0)
    return d


def simulate(
    market: Market, bar_minutes: int, variant: Variant, target: FloatArray
) -> SettingResult:
    """Trades and daily series of one target path under one variant.

    Args:
        market: prepared root.
        bar_minutes: bar size of ``target``.
        variant: all hours or quiet.
        target: per bar of ``market.bars[bar_minutes]``, in {-1, 0, 1}.

    Returns:
        ``SettingResult`` in yield bp at USD 3k DV01 per order.
    """
    plan = market.plans[bar_minutes, variant]
    d = positions(plan, target)
    pos = np.where(plan.ev_bar >= 0, d[np.maximum(plan.ev_bar, 0)], 0.0)
    prev = np.concatenate([[0.0], pos[:-1]])
    chg = np.flatnonzero(pos != prev)
    opens = chg[pos[chg] != 0]
    nxt = np.searchsorted(chg, opens, side="right")
    if len(opens) and nxt.max() >= len(chg):
        msg = "a trade is still open at the end of the data"
        raise ValueError(msg)
    closes = chg[nxt]
    if (plan.ev_sess[opens] != plan.ev_sess[closes]).any():
        msg = "a trade spans two sessions"
        raise ValueError(msg)
    side = pos[opens]
    gross = side * (plan.ev_price[closes] / plan.ev_price[opens] - 1.0) * 1e4 / market.duration
    net = gross - market.round_trip_bp
    sess = plan.ev_sess[opens]
    trades = pd.DataFrame(
        {
            "session": sess,
            "side": side.astype(np.int64),
            "entry_ns": plan.ev_time[opens],
            "exit_ns": plan.ev_time[closes],
            "hold_min": (plan.ev_time[closes] - plan.ev_time[opens]) / _MIN_NS,
            "gross_bp": gross,
            "net_bp": net,
        }
    )
    if not market.eligible[sess].all():
        msg = "a trade on a session that is not eligible"
        raise ValueError(msg)
    n = len(market.sessions)
    dn = np.bincount(sess, weights=net, minlength=n)
    dg = np.bincount(sess, weights=gross, minlength=n)
    days = [d_ for d_, e in zip(market.sessions, market.eligible, strict=True) if e]
    return SettingResult(trades=trades,
                         daily_net_bp=pd.Series(dn[market.eligible], index=days),
                         daily_gross_bp=pd.Series(dg[market.eligible], index=days))  # fmt: skip


def run_rule(spec: RuleSpec, market: Market, bar_minutes: int) -> dict[Variant, SettingResult]:
    """Run one rule at one bar size under both variants (the target is computed once)."""
    if bar_minutes not in spec.bar_sizes:
        msg = f"{spec.id} does not run on {bar_minutes}-minute bars"
        raise ValueError(msg)
    tgt = rule_targets(spec, market, bar_minutes)
    return {v: simulate(market, bar_minutes, v, tgt) for v in Variant}
