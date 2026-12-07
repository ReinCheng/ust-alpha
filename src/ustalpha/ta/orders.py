"""TA-SCAN wave 2 (L0 batch 8): order-level rules on top of the batch-7 engine.

The batch-7 engine (``engine.py``) takes target *states* at bar closes and fills every change at
the close of the next minute. Wave-2 setups are orders: stop orders that fill inside a minute,
protective stops, targets and time exits. This module adds that without touching ``engine.py``
(batch-7 results are unchanged): a rule returns a list of ``Intent`` (one per trade it wants) on
its contract segment's one-minute bars, and ``simulate_orders`` applies the trading window, the
quiet variant, forced exits and costs exactly as batch 7 does, on the same ``Market``.

Fill model (pre-registration ``research/signals/L0/batch_2026-12-07_ta2.md``):

- ``Fill.MARKET`` at minute ``i``: decided at the close of one-minute bar ``i`` (tau), filled at
  the close of the one-minute bar starting at tau (forward-filled inside the session), as batch 7.
- ``Fill.STOP`` at minute ``i`` with level ``L``: the order rests before minute ``i`` and fills
  inside it at the worse of ``L`` and the minute's open, plus one tick of slippage against the
  position. Its decision time (for the trading window) is the minute's start; its fill time (for
  ordering) is the minute's close. The minute's range must reach ``L``.

Engine rules for an intent (variant ``all`` or ``quiet``):

1. The entry is taken only if its decision time is on the session's own date, between 08:20 and
   the rule's ``entry_until`` (14:30 unless the rule names a later clock), not in a quiet-variant
   blocked window, and its fill time is before the session's forced flat. Otherwise the trade is
   dropped (entries are events: a dropped entry is not re-tried later).
2. The exit is the earlier of the rule's own exit and the first forced exit at or after the entry
   fill (14:55, the session's last bar if earlier, and in the quiet variant the start of each
   blocked window). Forced exits fill at the close of the minute ending at their time.
3. Costs, gross bp, daily series: as ``engine.simulate`` (two desk orders a trade).
"""

import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time
from enum import IntEnum
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.ta import bars as tabars
from ustalpha.ta import engine as eng

type IntArray = npt.NDArray[np.int64]
type FloatArray = npt.NDArray[np.float64]

MIN_NS: Final = 60_000_000_000
RTH_OPEN: Final = 8 * 60 + 20
RTH_CLOSE: Final = 15 * 60
IB_END: Final = 9 * 60 + 20
_DAY_END: Final = 24 * 60
_EPS: Final = 1e-9


class Fill(IntEnum):
    """How an order fills."""

    MARKET = 0
    STOP = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class Intent:
    """One trade a rule wants, on its segment's one-minute bars (indices into ``ctx.minutes``).

    ``exit_i = -1`` holds the position to the forced flat (14:55). ``entry_level`` and
    ``exit_level`` are the stop levels of ``Fill.STOP`` orders (NaN for market orders).
    """

    side: int
    entry_i: int
    entry_kind: Fill
    entry_level: float = math.nan
    exit_i: int = -1
    exit_kind: Fill = Fill.MARKET
    exit_level: float = math.nan


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderContext:
    """What an order rule sees: one contract segment plus the root's RTH daily table.

    ``daily`` covers the whole root sample; a rule may read only rows of sessions before the
    current one (its own session's row only for values known at the time, e.g. the RTH open).
    ``memo`` lets the rule families cache a derived view of this context (not part of equality).
    """

    root: str
    tick: float
    contract: int
    sessions: tuple[date, ...]
    minutes: pd.DataFrame
    bars_by_size: Mapping[int, pd.DataFrame]
    daily: pd.DataFrame
    calendars: eng.Calendars
    memo: dict[str, object] = field(default_factory=dict, compare=False, repr=False)


type OrderFn = Callable[[OrderContext], list[Intent]]


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderSpec:
    """A wave-2 rule: ID, function, label bar size, last entry clock and the "adapted" flag."""

    id: str
    fn: OrderFn
    bar_minutes: int = 5
    entry_until: int = eng.OPEN_HI
    adapted: bool = False


def rth_daily(minutes: pd.DataFrame) -> pd.DataFrame:
    """RTH session bars (08:20-15:00 New York) of one root from its one-minute bars.

    Args:
        minutes: one-minute bars in the bar format (``bars.minute_bars``), front contract.

    Returns:
        Frame indexed by session date (sessions with at least one RTH minute only), columns
        ``o, h, l, c`` (RTH open, high, low, close: minutes starting 08:20..14:59 on the session's
        date), ``ib_h, ib_l`` (minutes starting 08:20..09:19), ``contract`` and ``n`` (minutes).
        A session's values are known only after its 15:00 close (``ib_*`` after 09:20).
    """
    start = (minutes["tod_ny"].to_numpy(dtype=np.int64) - 1) % _DAY_END
    on = minutes["on_day"].to_numpy(dtype=bool)
    rth = on & (start >= RTH_OPEN) & (start < RTH_CLOSE)
    m = minutes.loc[rth]
    g = m.groupby("session_date", sort=True)
    ib = m.loc[(start[rth] < IB_END)]
    gi = ib.groupby("session_date", sort=True)
    out = pd.DataFrame(
        {
            "o": g["open"].first(),
            "h": g["high"].max(),
            "l": g["low"].min(),
            "c": g["close"].last(),
            "contract": g["instrument_id"].first().astype(np.int64),
            "n": g["close"].size().astype(np.int64),
        }
    )
    return out.assign(ib_h=gi["high"].max(), ib_l=gi["low"].min())


def ny_ns(day: date, minute: int) -> int:
    """UTC nanoseconds of New York minute-of-day ``minute`` on ``day``."""
    ts = pd.Timestamp(datetime.combine(day, time(minute // 60, minute % 60)), tz=tabars.NY)
    return int(ts.tz_convert("UTC").value)


@dataclass(frozen=True, slots=True, kw_only=True)
class OrderMarket:
    """A batch-7 ``Market`` plus what the order engine needs (forced exits, minute arrays)."""

    market: eng.Market
    tick: float
    daily: pd.DataFrame
    flat_ns: IntArray  # per session: forced flat time (0 if not eligible)
    forced: Mapping[eng.Variant, tuple[IntArray, IntArray]]  # sorted (time ns, session)
    windows: tuple[tuple[tuple[int, int, int], ...], ...]  # per session (lo ns, hi ns, lo minute)
    m_close_ns: IntArray
    m_open: FloatArray
    m_high: FloatArray
    m_low: FloatArray
    m_close: FloatArray
    m_sess: IntArray
    m_tod: IntArray  # New York minute of day of the close
    m_on: npt.NDArray[np.bool_]
    ctxs: tuple[tuple[int, OrderContext], ...] = ()


def build_order_market(market: eng.Market, tick: float) -> OrderMarket:
    """Forced exits, blocked windows and minute arrays for one prepared ``Market``.

    Uses ``engine.blocked_windows`` and the batch-7 constants, so the window and the quiet
    variant are the batch-7 ones exactly.
    """
    mins = market.bars[1]
    s_index = {d: i for i, d in enumerate(market.sessions)}
    m_sess = np.asarray([s_index[d] for d in mins["session_date"].tolist()], dtype=np.int64)
    m_time = pd.DatetimeIndex(mins.index).as_unit("ns").asi8.astype(np.int64)
    on = mins["on_day"].to_numpy(dtype=bool)
    last_close = np.full(len(market.sessions), np.iinfo(np.int64).min, dtype=np.int64)
    np.maximum.at(last_close, m_sess[on], m_time[on])
    flat = np.zeros(len(market.sessions), dtype=np.int64)
    wins: list[tuple[tuple[int, int, int], ...]] = []
    for i, d in enumerate(market.sessions):
        day_end = ny_ns(d, 0) + 30 * 3600 * 10**9
        wins.append(
            tuple(
                (ny_ns(d, lo), ny_ns(d, hi) if hi < _DAY_END else day_end, lo)
                for lo, hi in eng.blocked_windows(d, market.calendars)
            )
        )
        if market.eligible[i]:
            flat[i] = min(ny_ns(d, eng.FLAT_AT), int(last_close[i]))
    forced: dict[eng.Variant, tuple[IntArray, IntArray]] = {}
    for v in eng.Variant:
        ft: list[int] = []
        fs: list[int] = []
        for s, f in enumerate(flat.tolist()):
            if f <= 0:
                continue
            ft.append(f)
            fs.append(s)
            if v is eng.Variant.QUIET:
                for lo, _, lo_min in wins[s]:
                    if lo_min >= eng.OPEN_LO and lo < f:
                        ft.append(lo)
                        fs.append(s)
        t = np.asarray(ft, dtype=np.int64)
        o = np.argsort(t, kind="stable")
        forced[v] = (t[o], np.asarray(fs, dtype=np.int64)[o])
    daily = rth_daily(mins)
    return OrderMarket(market=market, tick=tick, daily=daily, flat_ns=flat,
                       forced=forced, windows=tuple(wins), m_close_ns=m_time,
                       m_open=mins["open"].to_numpy(dtype=float),
                       m_high=mins["high"].to_numpy(dtype=float),
                       m_low=mins["low"].to_numpy(dtype=float),
                       m_close=mins["close"].to_numpy(dtype=float), m_sess=m_sess,
                       m_tod=mins["tod_ny"].to_numpy(dtype=np.int64), m_on=on,
                       ctxs=_contexts(market, tick, daily))  # fmt: skip


def contexts(om: OrderMarket) -> tuple[tuple[int, OrderContext], ...]:
    """One ``OrderContext`` per contract segment, with the segment's first minute index.

    Built once per market, so a rule family may cache derived views in ``ctx.memo`` across rules.
    """
    return om.ctxs


def _contexts(
    mk: eng.Market, tick: float, daily: pd.DataFrame
) -> tuple[tuple[int, OrderContext], ...]:
    out: list[tuple[int, OrderContext]] = []
    for k, (a, _) in enumerate(mk.seg_bounds[1]):
        by_size = {b: d.iloc[slice(*mk.seg_bounds[b][k])] for b, d in mk.bars.items()}
        ctx = OrderContext(root=mk.root, tick=tick, contract=mk.seg_contract[k],
                           sessions=mk.seg_sessions[k], minutes=by_size[1], bars_by_size=by_size,
                           daily=daily, calendars=mk.calendars)  # fmt: skip
        out.append((a, ctx))
    return tuple(out)


@dataclass(frozen=True, slots=True, kw_only=True)
class IntentArrays:
    """Intents of one rule over the whole root, minute indices global (into ``market.bars[1]``)."""

    side: IntArray
    entry_i: IntArray
    entry_kind: IntArray
    entry_level: FloatArray
    exit_i: IntArray
    exit_kind: IntArray
    exit_level: FloatArray

    def __len__(self) -> int:
        return len(self.side)


def to_arrays(intents: Sequence[Intent], offset: int = 0) -> IntentArrays:
    """Intents as arrays; ``offset`` is added to the minute indices (not to ``exit_i = -1``)."""
    n = len(intents)
    ex = np.asarray([x.exit_i for x in intents], dtype=np.int64).reshape(n)
    return IntentArrays(
        side=np.asarray([x.side for x in intents], dtype=np.int64).reshape(n),
        entry_i=np.asarray([x.entry_i for x in intents], dtype=np.int64).reshape(n) + offset,
        entry_kind=np.asarray([int(x.entry_kind) for x in intents], dtype=np.int64).reshape(n),
        entry_level=np.asarray([x.entry_level for x in intents], dtype=float).reshape(n),
        exit_i=np.where(ex >= 0, ex + offset, -1),
        exit_kind=np.asarray([int(x.exit_kind) for x in intents], dtype=np.int64).reshape(n),
        exit_level=np.asarray([x.exit_level for x in intents], dtype=float).reshape(n),
    )


def _concat(parts: Sequence[IntentArrays]) -> IntentArrays:
    if not parts:
        return to_arrays([])
    return IntentArrays(
        side=np.concatenate([p.side for p in parts]),
        entry_i=np.concatenate([p.entry_i for p in parts]),
        entry_kind=np.concatenate([p.entry_kind for p in parts]),
        entry_level=np.concatenate([p.entry_level for p in parts]),
        exit_i=np.concatenate([p.exit_i for p in parts]),
        exit_kind=np.concatenate([p.exit_kind for p in parts]),
        exit_level=np.concatenate([p.exit_level for p in parts]),
    )


def _price_at(om: OrderMarket, t: IntArray, sess: IntArray) -> FloatArray:
    i = np.searchsorted(om.m_close_ns, t, side="right") - 1
    j = np.maximum(i, 0)
    ok = (i >= 0) & (om.m_sess[j] == sess)
    return np.where(ok, om.m_close[j], np.nan)


def _fills(
    om: OrderMarket, i: IntArray, kind: IntArray, level: FloatArray, buy: npt.NDArray[np.bool_]
) -> tuple[IntArray, FloatArray]:
    """Fill time (ns) and price of orders at minutes ``i`` (``buy``: the order buys)."""
    sess = om.m_sess[i]
    mkt = kind == int(Fill.MARKET)
    t = np.where(mkt, om.m_close_ns[i] + MIN_NS, om.m_close_ns[i])
    px_m = _price_at(om, t, sess)
    o = om.m_open[i]
    px_s = np.where(buy, np.fmax(level, o) + om.tick, np.fmin(level, o) - om.tick)
    if (~mkt).any():
        reach = np.where(buy, om.m_high[i] >= level - _EPS, om.m_low[i] <= level + _EPS)
        if not reach[~mkt].all() or np.isnan(level[~mkt]).any():
            msg = "a stop order fills in a minute whose range does not reach its level"
            raise ValueError(msg)
    return t, np.where(mkt, px_m, px_s)


def check_intents(om: OrderMarket, ia: IntentArrays, rule: str) -> None:
    """Fail closed on intents that are not a sequence of non-overlapping same-session trades."""
    n_min = len(om.m_close_ns)
    if not len(ia):
        return
    if not np.isin(ia.side, (-1, 1)).all():
        msg = f"{rule}: side must be -1 or +1"
        raise ValueError(msg)
    if (ia.entry_i < 0).any() or (ia.entry_i >= n_min).any() or (ia.exit_i >= n_min).any():
        msg = f"{rule}: minute index out of range"
        raise ValueError(msg)
    sess = om.m_sess[ia.entry_i]
    has_x = ia.exit_i >= 0
    if (om.m_sess[np.where(has_x, ia.exit_i, ia.entry_i)] != sess).any():
        msg = f"{rule}: an exit lies in another session than its entry"
        raise ValueError(msg)
    t_in, _ = _fills(om, ia.entry_i, ia.entry_kind, ia.entry_level, ia.side > 0)
    xi = np.where(has_x, ia.exit_i, ia.entry_i)
    t_x, _ = _fills(om, xi, ia.exit_kind, ia.exit_level, ia.side < 0)
    if (has_x & (t_x <= t_in)).any():
        msg = f"{rule}: an exit fills at or before its entry"
        raise ValueError(msg)
    order = np.argsort(t_in, kind="stable")
    t_end = np.where(has_x, t_x, np.iinfo(np.int64).max)
    prev_end = t_end[order][:-1]
    prev_sess = sess[order][:-1]
    nxt_in = t_in[order][1:]
    nxt_sess = sess[order][1:]
    overlap = (nxt_sess == prev_sess) & (nxt_in < prev_end)
    if overlap.any():
        msg = f"{rule}: trades overlap"
        raise ValueError(msg)


def rule_intents(spec: OrderSpec, om: OrderMarket) -> IntentArrays:
    """All intents of one rule over the root (the rule called once per contract segment)."""
    parts: list[IntentArrays] = []
    for a, ctx in contexts(om):
        out = spec.fn(ctx)
        if not isinstance(out, list):
            msg = f"{spec.id}: a rule must return a list of Intent"
            raise TypeError(msg)
        if any(x.entry_i >= len(ctx.minutes) or x.exit_i >= len(ctx.minutes) for x in out):
            msg = f"{spec.id}: minute index outside its segment"
            raise ValueError(msg)
        parts.append(to_arrays(out, a))
    ia = _concat(parts)
    check_intents(om, ia, spec.id)
    return ia


def _blocked(om: OrderMarket, tau: IntArray, sess: IntArray) -> npt.NDArray[np.bool_]:
    out = np.zeros(len(tau), dtype=bool)
    for k, (t, s) in enumerate(zip(tau.tolist(), sess.tolist(), strict=True)):
        out[k] = any(lo <= t < hi for lo, hi, _ in om.windows[s])
    return out


def simulate_orders(
    om: OrderMarket, ia: IntentArrays, variant: eng.Variant, *, entry_until: int = eng.OPEN_HI
) -> eng.SettingResult:
    """Trades and daily series of one rule's intents under one variant (yield bp, USD 3k DV01).

    Args:
        om: prepared root.
        ia: the rule's intents (``rule_intents``).
        variant: all hours or quiet.
        entry_until: last New York minute of day at which an entry may be decided.

    Returns:
        ``engine.SettingResult`` (same columns and daily series as batch 7).
    """
    mk = om.market
    side = ia.side.astype(float)
    sess = om.m_sess[ia.entry_i]
    mkt_in = ia.entry_kind == int(Fill.MARKET)
    t_in, px_in = _fills(om, ia.entry_i, ia.entry_kind, ia.entry_level, ia.side > 0)
    tau = np.where(mkt_in, om.m_close_ns[ia.entry_i], om.m_close_ns[ia.entry_i] - MIN_NS)
    tod = np.where(mkt_in, om.m_tod[ia.entry_i], (om.m_tod[ia.entry_i] - 1) % _DAY_END)
    ok = om.m_on[ia.entry_i] & (tod >= eng.OPEN_LO) & (tod <= entry_until)
    ok &= mk.eligible[sess] & (t_in < om.flat_ns[sess])
    if variant is eng.Variant.QUIET and len(ia):
        ok &= ~_blocked(om, tau, sess)
    has_x = ia.exit_i >= 0
    xi = np.where(has_x, ia.exit_i, ia.entry_i)
    t_x, px_x = _fills(om, xi, ia.exit_kind, ia.exit_level, ia.side < 0)
    t_x = np.where(has_x, t_x, np.iinfo(np.int64).max)
    f_t, f_s = om.forced[variant]
    j = np.searchsorted(f_t, t_in, side="left")
    jj = np.minimum(j, max(len(f_t) - 1, 0))
    f_time = f_t[jj] if len(f_t) else np.zeros(len(t_in), dtype=np.int64)
    if (ok & ((j >= len(f_t)) | (f_s[jj] != sess))).any():
        msg = "an entry has no forced exit in its session"
        raise ValueError(msg)
    use_rule = t_x <= f_time
    t_out = np.where(use_rule, t_x, f_time)
    px_out = np.where(use_rule, px_x, _price_at(om, f_time, sess))
    keep = np.flatnonzero(ok)
    if np.isnan(px_in[keep]).any() or np.isnan(px_out[keep]).any():
        msg = "a fill has no price in its session"
        raise ValueError(msg)
    s_k = side[keep]
    gross = s_k * (px_out[keep] / px_in[keep] - 1.0) * 1e4 / mk.duration
    net = gross - mk.round_trip_bp
    sk = sess[keep]
    trades = pd.DataFrame(
        {
            "session": sk,
            "side": s_k.astype(np.int64),
            "entry_ns": t_in[keep],
            "exit_ns": t_out[keep],
            "hold_min": (t_out[keep] - t_in[keep]) / MIN_NS,
            "gross_bp": gross,
            "net_bp": net,
        }
    )
    n = len(mk.sessions)
    dn = np.bincount(sk, weights=net, minlength=n)
    dg = np.bincount(sk, weights=gross, minlength=n)
    days = [d for d, e in zip(mk.sessions, mk.eligible, strict=True) if e]
    return eng.SettingResult(trades=trades,
                             daily_net_bp=pd.Series(dn[mk.eligible], index=days),
                             daily_gross_bp=pd.Series(dg[mk.eligible], index=days))  # fmt: skip


def run_order_rule(spec: OrderSpec, om: OrderMarket) -> dict[eng.Variant, eng.SettingResult]:
    """Run one order rule under both variants (the intents are computed once)."""
    ia = rule_intents(spec, om)
    return {v: simulate_orders(om, ia, v, entry_until=spec.entry_until) for v in eng.Variant}
