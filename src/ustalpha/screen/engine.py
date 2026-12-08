"""Daily simulation of a target position series on 15:00 New York marks.

Conventions (all fixed here; a study that departs from them says so):

- **Target.** A DataFrame whose columns are the leg names and whose values are units of USD 3k DV01
  (signed, fractional allowed; +1 = long futures worth USD 3k DV01; a DV01-neutral spread is
  ``+1, -1``). A row is a decision: the position to hold from its execution until the next
  decision. Rows are either tz-aware timestamps (the time every input of the row was known) or
  dates. **A date label d means "known by the end of New York calendar day d"** (24:00 New York),
  so it trades at the next session's 15:00 mark. Settlement- or release-based inputs published
  after midnight must be indexed by their ``available_at`` timestamps.
- **Execution clock.** A decision known at time T trades at the leg's first mark strictly after T
  (``execution_index``): Treasury legs at the 15:00 mark (the close of the last 14:00-14:59 bar,
  ``available_at`` of the mark), STIR legs at the 15:00 settlement of the trade date. Several
  decisions mapping to one mark: the last one wins. Before the first decision the leg is flat.
- **Window.** Each sample is simulated from flat to flat: the target in force at the window's
  first mark is entered there (decisions before it collapse onto it) and every position is closed
  at the window's last mark (exit orders charged). Decisions that would execute after the window
  are dropped; any decision dated 2025-01-01 or later raises ``HoldoutSealedError``.
- **P&L.** Booked daily, per leg, in yield bp per USD 3k DV01 (rate bp for STIR legs):
  ``units held after the previous mark x long_ret_bp`` of the leg (``marks``). The return into a
  session is always measured inside one contract (rolls: ``marks``). A missing return (roll gap)
  contributes zero.
- **Costs.** Per order, proportional to the units traded. Treasury legs: ``desk-v1`` per order,
  ``DeskCost.order_cost_bp(DECISION_K)`` (yield bp per USD 3k DV01 unit; ZT, ZF, ZN, TN, ZB, UB
  only). STIR legs: ``tick-v1``, half of (one tick + USD 2.50 per contract) per order side
  (``marks.stir_order_cost_bp``). **Rolls** are one exit and one entry order on the rolled share
  ``f`` of the position (Treasury ``f = 1`` at ``roll_out``; packs ``f`` = share of legs
  replaced): cost at a mark = ``c x (f (|u_prev| + |u_new|) + (1 - f) |u_new - u_prev|)``.
- **Trades.** A trade is a maximal run of consecutive calendar sessions over which the position
  vector (all legs, after each session's mark) is nonzero with the same sign on every leg; a size
  change inside the run stays in the trade, a sign change of any leg (or going flat) ends it. Entry
  = the session whose mark opens it, exit = the session whose mark closes it. Its gross is the P&L
  of the sessions after entry through exit; its cost is every order at its marks, where an order
  set shared by two trades (a flip) is split per leg in proportion ``|u_prev| : |u_new|``. Trade
  P&L sums to the daily P&L exactly. ``direction`` = sign of the first nonzero leg (in column
  order) at entry; ``rt_bp`` = round trip of the entry position (two orders on every leg).
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, timedelta
from functools import cache
from typing import Final, Literal

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.screen import marks as mk
from ustalpha.screen.windows import HOLDOUT_START, HoldoutSealedError, check_day, window

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type Dv01Convention = Literal["gsw", "fixed"]

NY: Final = "America/New_York"
DESK_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")


@dataclass(frozen=True, slots=True, kw_only=True)
class LegSpec:
    """One tradable leg: a Treasury future (front, rolled) or a GE/SR3 pack."""

    kind: Literal["treasury", "stir_pack"]
    root: str | None = None
    pack: tuple[int, int] | None = None
    dv01: Dv01Convention = "gsw"

    @property
    def cost_id(self) -> str:
        """Decision cost model of the leg."""
        return "desk-v1" if self.kind == "treasury" else "tick-v1"

    def __post_init__(self) -> None:
        if self.kind == "treasury":
            if self.root not in DESK_ROOTS:
                msg = f"Treasury legs need a desk-v1 root {DESK_ROOTS}, got {self.root!r}"
                raise ValueError(msg)
        elif self.kind == "stir_pack":
            if self.pack is None:
                msg = "a stir_pack leg needs pack=(first, last)"
                raise ValueError(msg)
        else:
            msg = f"unknown leg kind {self.kind!r}"
            raise ValueError(msg)


def treasury(root: str, *, dv01: Dv01Convention = "gsw") -> LegSpec:
    """A Treasury futures leg (front contract, rolled at 15:00 the session before the switch)."""
    return LegSpec(kind="treasury", root=root, dv01=dv01)


def stir_pack(first: int = 5, last: int = 8) -> LegSpec:
    """A GE/SR3 pack leg (``forward_position`` first..last, equal weight; reds by default)."""
    return LegSpec(kind="stir_pack", pack=(first, last))


@dataclass(frozen=True, slots=True, kw_only=True)
class LegMarks:
    """Arrays the engine needs for one leg, one entry per marked session (ascending)."""

    session_date: tuple[date, ...]
    mark_ns: IntArray  # UTC ns: execution clock of the mark
    long_ret_bp: FloatArray  # P&L of +1 unit held from the previous mark (NaN -> 0)
    roll_fraction: FloatArray  # share of the position rolled at this mark (0..1)
    order_cost_bp: FloatArray  # cost of one order of one unit at this mark

    def __post_init__(self) -> None:
        n = len(self.session_date)
        arrays = (self.mark_ns, self.long_ret_bp, self.roll_fraction, self.order_cost_bp)
        if any(len(a) != n for a in arrays):
            msg = "LegMarks arrays must have one entry per session"
            raise ValueError(msg)
        if n > 1 and not (np.diff(self.mark_ns) > 0).all():
            msg = "LegMarks mark times must be strictly increasing"
            raise ValueError(msg)

    def between(self, start: date, end: date) -> LegMarks:
        """The marks of sessions ``start..end``."""
        keep = np.array([start <= d <= end for d in self.session_date], dtype=bool)
        return LegMarks(
            session_date=tuple(d for d, k in zip(self.session_date, keep, strict=True) if k),
            mark_ns=self.mark_ns[keep],
            long_ret_bp=self.long_ret_bp[keep],
            roll_fraction=self.roll_fraction[keep],
            order_cost_bp=self.order_cost_bp[keep],
        )


@cache
def _desk_order_cost(root: str) -> float:
    """desk-v1 cost of one order of one USD 3k DV01 unit (never logged or written)."""
    return desk_cost.load()[root].order_cost_bp(desk_cost.DECISION_K)


def _ns(values: pd.DatetimeIndex | pd.Series) -> IntArray:
    """UTC nanoseconds of tz-aware timestamps."""
    return np.asarray(pd.DatetimeIndex(values).as_unit("ns").asi8, dtype=np.int64)


def leg_marks(spec: LegSpec, sample: str) -> LegMarks:
    """Load a leg's marks for the sample's window (cached readers in ``marks``)."""
    w = window(sample)
    if spec.kind == "treasury":
        if spec.root is None:
            msg = "Treasury leg without a root"
            raise ValueError(msg)
        m = mk.treasury_marks([spec.root], w.start, w.end, sample=sample)
        ret = m["long_ret_bp" if spec.dv01 == "gsw" else "long_ret_bp_fixed"]
        cost = np.full(len(m), _desk_order_cost(spec.root))
        return LegMarks(
            session_date=tuple(m["session_date"]),
            mark_ns=_ns(m["available_at"]),
            long_ret_bp=ret.to_numpy(dtype=float),
            roll_fraction=m["roll_out"].to_numpy(dtype=float),
            order_cost_bp=cost,
        )
    if spec.pack is None:
        msg = "STIR leg without a pack"
        raise ValueError(msg)
    p = mk.stir_pack_marks(spec.pack, w.start, w.end, sample=sample)
    return LegMarks(
        session_date=tuple(p["trade_date"]),
        mark_ns=_ns(p["mark_at"]),
        long_ret_bp=p["long_ret_bp"].to_numpy(dtype=float),
        roll_fraction=p["reform_fraction"].to_numpy(dtype=float),
        order_cost_bp=np.asarray(mk.stir_order_cost_bp(p["tick_bp"].to_numpy(dtype=float))),
    )


def decision_times(index: pd.Index) -> tuple[IntArray, list[date]]:
    """UTC ns decision times and New York label dates of a target index.

    Tz-aware timestamps are used as they are. Dates (``datetime.date`` or a naive midnight
    ``DatetimeIndex``) become 24:00 New York of that date (known by the end of the day).

    Raises:
        ValueError: naive timestamps with a time of day.
    """
    if isinstance(index, pd.DatetimeIndex) and index.tz is not None:
        utc = index.tz_convert("UTC")
        return _ns(utc), list(index.tz_convert(NY).date)
    if isinstance(index, pd.DatetimeIndex) and not (index == index.normalize()).all():
        msg = "naive timestamps with a time of day are ambiguous; make them tz-aware"
        raise ValueError(msg)
    days = [pd.Timestamp(v).date() for v in index]
    ends = pd.DatetimeIndex([pd.Timestamp(d + timedelta(days=1)) for d in days]).tz_localize(NY)
    return _ns(ends.tz_convert("UTC")), days


def execution_index(mark_ns: IntArray, decision_ns: IntArray) -> IntArray:
    """Index of the first mark strictly after each decision time (``len(mark_ns)`` if none)."""
    return np.searchsorted(mark_ns, decision_ns, side="right").astype(np.int64)


def first_mark_after(t: pd.Timestamp, sample: str, *, root: str = "ZN") -> pd.Timestamp:
    """The 15:00 New York mark (bar close, UTC) of ``root`` that executes a decision known at ``t``.

    Raises:
        ValueError: ``t`` is naive or no mark follows it inside the sample.
    """
    if t.tzinfo is None:
        msg = "decision time must be tz-aware"
        raise ValueError(msg)
    m = mk.treasury_marks([root], sample=sample)
    marks = pd.DatetimeIndex(m["available_at"])
    i = int(execution_index(_ns(marks), _ns(pd.DatetimeIndex([t])))[0])
    if i >= len(marks):
        msg = f"no {root} mark after {t} in {sample}"
        raise ValueError(msg)
    return marks[i]


def _positions(lm: LegMarks, decision_ns: IntArray, values: FloatArray) -> FloatArray:
    """Units held after each mark of one leg (ffill of the last decision executed by then)."""
    n = len(lm.session_date)
    idx = execution_index(lm.mark_ns, decision_ns)
    ok = idx < n
    pos = pd.Series(np.nan, index=np.arange(n), dtype=float)
    if ok.any():
        last = pd.Series(values[ok], index=idx[ok]).groupby(level=0).last()
        pos.loc[last.index] = last.to_numpy(dtype=float)
    return np.array(pos.ffill().fillna(0.0).to_numpy(dtype=float), dtype=np.float64)


@dataclass(frozen=True, slots=True, kw_only=True)
class Simulation:
    """Result of ``simulate``: daily P&L, trades and diagnostics of one sample."""

    sample: str
    legs: Mapping[str, LegSpec]
    daily: pd.DataFrame
    trades: pd.DataFrame
    roll_orders: int
    roll_gaps: int
    notes: tuple[str, ...] = field(default_factory=tuple)

    @property
    def cost_id(self) -> str:
        """Cost ids of the legs, joined (``desk-v1``, ``tick-v1`` or ``desk-v1+tick-v1``)."""
        return "+".join(sorted({s.cost_id for s in self.legs.values()}))


def simulate(
    target: pd.DataFrame,
    legs: Mapping[str, LegSpec],
    *,
    sample: str,
    marks: Mapping[str, LegMarks] | None = None,
) -> Simulation:
    """Trade ``target`` on 15:00 marks over the sample's window (conventions: module docstring).

    Args:
        target: decisions (rows) x legs (columns), units of USD 3k DV01; NaN is not allowed (use 0
            for flat).
        legs: leg name -> ``LegSpec``; must match ``target``'s columns.
        sample: ``"development"`` or ``"validation"``.
        marks: optional pre-built ``LegMarks`` per leg (tests); default loads them.

    Returns:
        ``Simulation`` with ``daily`` (index ``session_date``: ``gross_bp``, ``cost_bp``,
        ``net_bp``, ``turnover_units``, ``roll_units``, ``active``, ``n_exits``, and per leg
        ``units_<leg>`` (held after the session's mark), ``gross_bp_<leg>``, ``cost_bp_<leg>``)
        and ``trades`` (see ``trade_list``). Yield bp per USD 3k DV01 (rate bp for STIR legs).

    Raises:
        HoldoutSealedError: a decision is dated 2025-01-01 or later.
        ValueError: columns do not match the legs, non-finite values, or empty marks.
    """
    w = window(sample)
    if list(target.columns) != list(legs):
        msg = f"target columns {list(target.columns)} must equal the legs {list(legs)} in order"
        raise ValueError(msg)
    values = target.to_numpy(dtype=float)
    if not np.isfinite(values).all():
        msg = "target values must be finite (use 0 for flat)"
        raise ValueError(msg)
    t_ns, labels = decision_times(target.index)
    if labels:
        check_day(max(labels), "target decision")
    order = np.argsort(t_ns, kind="stable")
    t_ns, values = t_ns[order], values[order]
    loaded = {
        name: (marks[name] if marks is not None else leg_marks(spec, sample)).between(
            w.start, w.end
        )
        for name, spec in legs.items()
    }
    for name, lm in loaded.items():
        if not lm.session_date:
            msg = f"leg {name}: no marks in the {sample} window"
            raise ValueError(msg)
        if lm.session_date[-1] >= HOLDOUT_START:
            msg = f"leg {name} has a mark in the holdout"
            raise HoldoutSealedError(msg)
    calendar = pd.Index(sorted({d for lm in loaded.values() for d in lm.session_date}))
    frames: dict[str, pd.DataFrame] = {}
    roll_orders = roll_gaps = 0
    for j, (name, lm) in enumerate(loaded.items()):
        pos = _positions(lm, t_ns, values[:, j])
        pos[-1] = 0.0  # close at the window's last mark
        prev = np.r_[0.0, pos[:-1]]
        ret = np.nan_to_num(lm.long_ret_bp, nan=0.0)
        f = lm.roll_fraction.copy()
        f[-1] = 0.0  # the last mark only closes the position
        orders = f * (np.abs(prev) + np.abs(pos)) + (1 - f) * np.abs(pos - prev)
        roll_units = f * (np.abs(prev) + np.abs(pos))
        roll_orders += int(((f > 0) & (np.abs(prev) + np.abs(pos) > 0)).sum())
        roll_gaps += int((np.isnan(lm.long_ret_bp[1:]) & (prev[1:] != 0)).sum())
        frames[name] = pd.DataFrame(
            {
                "units": pos,
                "prev": prev,
                "gross": prev * ret,
                "cost": orders * lm.order_cost_bp,
                "turnover": (1 - f) * np.abs(pos - prev),
                "roll": roll_units,
                "unit_cost": lm.order_cost_bp,
            },
            index=pd.Index(lm.session_date),
        ).reindex(calendar)
    daily = _daily(frames, calendar)
    trades = trade_list(frames, calendar, list(legs))
    daily = daily.assign(n_exits=_exits(trades, calendar))
    return Simulation(
        sample=sample,
        legs=dict(legs),
        daily=daily,
        trades=trades,
        roll_orders=roll_orders,
        roll_gaps=roll_gaps,
    )


def _daily(frames: Mapping[str, pd.DataFrame], calendar: pd.Index) -> pd.DataFrame:
    cols: dict[str, object] = {}
    gross = np.zeros(len(calendar))
    cost = np.zeros(len(calendar))
    turnover = np.zeros(len(calendar))
    roll = np.zeros(len(calendar))
    active = np.zeros(len(calendar), dtype=bool)
    for name, f in frames.items():
        g = f["gross"].fillna(0.0).to_numpy(dtype=float)
        c = f["cost"].fillna(0.0).to_numpy(dtype=float)
        units = f["units"].ffill().fillna(0.0).to_numpy(dtype=float)
        held = np.r_[0.0, units[:-1]]
        gross += g
        cost += c
        turnover += f["turnover"].fillna(0.0).to_numpy(dtype=float)
        roll += f["roll"].fillna(0.0).to_numpy(dtype=float)
        active |= held != 0
        cols[f"units_{name}"] = units
        cols[f"gross_bp_{name}"] = g
        cols[f"cost_bp_{name}"] = c
    return pd.DataFrame(
        {
            "gross_bp": gross,
            "cost_bp": cost,
            "net_bp": gross - cost,
            "turnover_units": turnover,
            "roll_units": roll,
            "active": active,
            **cols,
        },
        index=pd.Index(calendar, name="session_date"),
    )


def _exits(trades: pd.DataFrame, calendar: pd.Index) -> npt.NDArray[np.int64]:
    counts = trades.groupby("exit").size() if len(trades) else pd.Series(dtype=np.int64)
    return np.asarray(counts.reindex(calendar, fill_value=0).to_numpy(), dtype=np.int64)


def trade_list(
    frames: Mapping[str, pd.DataFrame], calendar: pd.Index, names: list[str]
) -> pd.DataFrame:
    """Trades from per-leg frames on the calendar (definition: module docstring).

    Returns:
        One row per trade: ``trade_id``, ``entry``, ``exit`` (session dates), ``sessions`` (marked
        calendar sessions from entry to exit), ``direction`` (+1/-1), ``signs`` (e.g.
        ``"ZN:+,ZF:-"``), ``units_<leg>`` at entry, ``max_abs_units``, ``gross_bp``, ``cost_bp``,
        ``net_bp`` and ``rt_bp`` (round trip of the entry position at the entry marks' costs).
    """
    n, k = len(calendar), len(names)
    units = np.column_stack([frames[m]["units"].ffill().fillna(0.0).to_numpy() for m in names])
    units = units.reshape(n, k)
    sign = np.sign(units)
    nonzero = (sign != 0).any(axis=1)
    change = np.r_[True, (sign[1:] != sign[:-1]).any(axis=1)]
    starts = nonzero & change
    run = np.cumsum(starts) - 1
    tid = np.where(nonzero, run, -1).astype(np.int64)  # trade held after each session's mark
    n_trades = int(starts.sum())
    columns = [
        "trade_id", "entry", "exit", "sessions", "direction", "signs",
        *[f"units_{m}" for m in names], "max_abs_units", "gross_bp", "cost_bp", "net_bp", "rt_bp",
    ]  # fmt: skip
    if n_trades == 0:
        return pd.DataFrame(columns=columns)
    prev_tid = np.r_[-1, tid[:-1]]
    gross = np.zeros(n_trades)
    cost = np.zeros(n_trades)
    for m in names:
        f = frames[m]
        g = f["gross"].fillna(0.0).to_numpy(dtype=float)
        c = f["cost"].fillna(0.0).to_numpy(dtype=float)
        held = prev_tid >= 0
        np.add.at(gross, prev_tid[held], g[held])
        u = f["units"].ffill().fillna(0.0).to_numpy(dtype=float)
        p = np.r_[0.0, u[:-1]]
        same = prev_tid == tid
        denom = np.abs(p) + np.abs(u)
        close_share = np.divide(np.abs(p), denom, out=np.zeros(n), where=denom > 0)
        close_share = np.where(same, 0.0, np.where(tid < 0, 1.0, close_share))
        close_share = np.where(prev_tid < 0, 0.0, close_share)
        to_close = c * close_share
        to_open = c - to_close
        np.add.at(cost, prev_tid[prev_tid >= 0], to_close[prev_tid >= 0])
        np.add.at(cost, tid[tid >= 0], to_open[tid >= 0])
    first = np.flatnonzero(starts)
    last = np.array([np.flatnonzero(tid == i)[-1] for i in range(n_trades)], dtype=np.int64)
    exit_pos = last + 1  # liquidation at the window's end guarantees a closing mark
    unit_cost = np.column_stack(
        [frames[m]["unit_cost"].ffill().bfill().fillna(0.0).to_numpy() for m in names]
    ).reshape(n, k)
    entry_units = units[first]
    rt = 2.0 * (np.abs(entry_units) * unit_cost[first]).sum(axis=1)
    first_nonzero = np.argmax(entry_units != 0, axis=1)
    direction = np.sign(entry_units[np.arange(n_trades), first_nonzero]).astype(np.int64)
    sign_text = [
        ",".join(
            f"{m}:{'+' if s > 0 else '-' if s < 0 else '0'}"
            for m, s in zip(names, row, strict=True)
        )
        for row in sign[first]
    ]
    max_abs = np.array(
        [np.abs(units[a : b + 1]).max() for a, b in zip(first, last, strict=True)], dtype=float
    )
    out = pd.DataFrame(
        {
            "trade_id": np.arange(n_trades),
            "entry": [calendar[int(i)] for i in first],
            "exit": [calendar[int(i)] for i in exit_pos],
            "sessions": exit_pos - first,
            "direction": direction,
            "signs": sign_text,
            **{f"units_{m}": entry_units[:, j] for j, m in enumerate(names)},
            "max_abs_units": max_abs,
            "gross_bp": gross,
            "cost_bp": cost,
            "net_bp": gross - cost,
            "rt_bp": rt,
        }
    )
    return out.loc[:, columns]
