"""PAT-2 screener D: one-minute front-contract data, 2-hour / 4-hour / daily bars and calendars.

Clock (rulings R1-R6 in ``REPORT.md``):

- A Globex session ``d`` runs from 18:00 New York on ``d - 1`` to 17:00 on ``d``; a minute's
  ``offset`` is minutes from that 18:00 (0..1379). Minutes starting at or after 17:00 are dropped.
- 2-hour and 4-hour bars are anchored at 18:00: slot ``offset // B``; the last bar of a session is a
  stub that ends at 17:00. A bar is known at its scheduled end (``close_ns``), never earlier.
- The daily bar of session ``d`` holds the minutes that start before 15:00 New York on ``d`` and is
  known at 15:00 (the TA-3 mark, PROCESS 2b C1); minutes 15:00-17:00 belong to no daily bar.
- Bars never span two contracts: the front is ``rolls_volume.parquet``'s ``front_id`` and every
  run of sessions with one front is a segment; pattern state restarts in each segment.

Nothing dated 2025-01-01 or later is ever read (``SEAL``); a caller passes the last session it may
read and the loader refuses anything later.
"""

import csv
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from functools import cache
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow.dataset as ds

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
SEAL: Final = date(2025, 1, 1)
ROOTS: Final = ("ZN", "ZT", "ZF", "ZB", "UB")
BAR_SIZES: Final = ("2h", "4h", "1d")
BAR_MINUTES: Final[dict[str, int]] = {"2h": 120, "4h": 240}
SESSION_MINUTES: Final = 23 * 60  # 18:00 -> 17:00
DAILY_CLOSE_OFFSET: Final = 21 * 60  # 15:00 New York
RTH_START_OFFSET: Final = 14 * 60 + 20  # 08:20 New York
EARLY_CLOSE_OFFSET: Final = 22 * 60  # a session whose last minute starts before 16:00 is short
ENTRY_LO: Final = 8 * 60 + 20  # New York minute of day, inclusive
ENTRY_HI: Final = 14 * 60 + 30  # inclusive
DAILY_DECISION: Final = 15 * 60
QUIET_DAILY: Final = ((8 * 60, 9 * 60), (9 * 60 + 30, 10 * 60 + 30))
QUIET_AUCTION: Final = (12 * 60 + 30, 13 * 60 + 30)
FOMC_FROM: Final = 13 * 60 + 30
FOMC_LEAD: Final = 30
ZT_TICK_CHANGE: Final = date(2019, 1, 14)  # first session on the 1/256 grid (observed, R4)
TICKS: Final[dict[str, float]] = {"ZF": 1 / 128, "ZN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}
_MIN_NS: Final = 60_000_000_000


class SealError(ValueError):
    """A read or a produced row is dated in the sealed window (2025-01-01 or later)."""


def tick_size(root: str, session: date) -> float:
    """Outright minimum tick in price points of ``root`` on ``session`` (ZT changed 2019-01-14)."""
    if root == "ZT":
        return 1 / 256 if session >= ZT_TICK_CHANGE else 1 / 128
    return TICKS[root]


def check_seal(last: date) -> None:
    """Raise ``SealError`` when ``last`` is 2025-01-01 or later."""
    if last >= SEAL:
        msg = f"session {last} is in the sealed window (>= {SEAL})"
        raise SealError(msg)


@dataclass(frozen=True, slots=True, kw_only=True)
class Minutes:
    """Front-contract one-minute bars of one root, ascending by time."""

    root: str
    ts_ns: IntArray  # bar start, UTC ns
    open: FloatArray
    high: FloatArray
    low: FloatArray
    close: FloatArray
    volume: FloatArray
    sess: IntArray  # index into ``sessions``
    offset: IntArray  # minutes from the session's 18:00 start
    sessions: tuple[date, ...]
    sess_inst: IntArray  # front instrument id of each session
    sess_start_ns: IntArray  # 18:00 New York of d - 1, UTC ns

    def __post_init__(self) -> None:
        n = len(self.ts_ns)
        cols = (self.open, self.high, self.low, self.close, self.volume, self.sess, self.offset)
        if any(len(c) != n for c in cols):
            msg = "minute arrays differ in length"
            raise ValueError(msg)
        if n > 1 and not (np.diff(self.ts_ns) > 0).all():
            msg = "minutes must be strictly increasing in time"
            raise ValueError(msg)


def _session_start_ns(days: Sequence[date]) -> IntArray:
    local = pd.DatetimeIndex([pd.Timestamp(d - timedelta(days=1)) for d in days]) + pd.Timedelta(
        hours=18
    )
    return np.asarray(local.tz_localize(NY).tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


@cache
def front_map(root: str) -> dict[date, int]:
    """Session date -> front instrument id (``rolls_volume.parquet``, the volume leader)."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[(r["root"] == root) & r["front_id"].notna()]
    return {
        pd.Timestamp(d).date(): int(i)
        for d, i in zip(r["session_date"], r["front_id"], strict=True)
        if pd.Timestamp(d).date() < SEAL
    }


def load_minutes(root: str, first: date, last: date) -> Minutes:
    """Front-contract minutes of sessions ``first..last`` (``last`` must be before the seal).

    Raises:
        SealError: ``last`` is 2025-01-01 or later, or a row past ``last`` slipped through.
        ValueError: no front minutes.
    """
    check_seal(last)
    front = front_map(root)
    dset = ds.dataset(DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}", partitioning="hive")
    cols = ["ts_event", "instrument_id", "open", "high", "low", "close", "volume", "session_date"]
    parts: list[pd.DataFrame] = []
    for year in range(first.year, last.year + 2):
        if year > SEAL.year - 1:
            break  # years 2025+ are never opened
        flt = (
            (ds.field("year") == year)
            & (ds.field("session_date") >= pd.Timestamp(first).date())
            & (ds.field("session_date") <= pd.Timestamp(last).date())
        )
        t = dset.to_table(filter=flt, columns=cols).to_pandas()
        if t.empty:
            continue
        want = t["session_date"].map(front)
        keep = want.notna().to_numpy() & (
            t["instrument_id"].to_numpy(dtype=np.int64) == want.fillna(-1).to_numpy(dtype=np.int64)
        )
        parts.append(t.loc[keep])
    if not parts:
        msg = f"{root}: no front minutes in {first}..{last}"
        raise ValueError(msg)
    m = pd.concat(parts, ignore_index=True).sort_values("ts_event", kind="stable")
    if m["session_date"].max() > last:
        msg = f"{root}: a row after {last} was read"
        raise SealError(msg)
    days = sorted(set(m["session_date"]))
    pos = {d: i for i, d in enumerate(days)}
    sess = m["session_date"].map(pos).to_numpy(dtype=np.int64)
    starts = _session_start_ns(days)
    ts = np.asarray(pd.DatetimeIndex(m["ts_event"]).as_unit("ns").asi8, dtype=np.int64)
    offset = (ts - starts[sess]) // _MIN_NS
    ok = (offset >= 0) & (offset < SESSION_MINUTES)
    inst = np.array([front[d] for d in days], dtype=np.int64)
    return Minutes(
        root=root,
        ts_ns=ts[ok],
        open=m["open"].to_numpy(dtype=float)[ok],
        high=m["high"].to_numpy(dtype=float)[ok],
        low=m["low"].to_numpy(dtype=float)[ok],
        close=m["close"].to_numpy(dtype=float)[ok],
        volume=m["volume"].to_numpy(dtype=float)[ok],
        sess=sess[ok],
        offset=offset[ok],
        sessions=tuple(days),
        sess_inst=inst,
        sess_start_ns=starts,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionInfo:
    """Per-session facts used by the clock, levels and exits (index = session index)."""

    first_open: FloatArray
    last_offset: IntArray  # offset of the last minute (early close if < EARLY_CLOSE_OFFSET)
    mark_minute: IntArray  # index of the last minute starting before 15:00 (-1 if none)
    rth_high: FloatArray  # 08:20-15:00
    rth_low: FloatArray
    day_high: FloatArray  # whole Globex session
    day_low: FloatArray
    on_high: FloatArray  # overnight 18:00-08:19
    on_low: FloatArray
    roll_block: BoolArray  # last two sessions of a front contract and the first of the next
    contract_last: IntArray  # session index of the last session of this session's contract run


def session_info(m: Minutes) -> SessionInfo:
    """Session facts from the minutes (all from the session's own front contract)."""
    n = len(m.sessions)
    s = m.sess
    idx = np.arange(len(s), dtype=np.int64)
    first_idx = np.full(n, len(s), dtype=np.int64)
    last_idx = np.full(n, -1, dtype=np.int64)
    np.minimum.at(first_idx, s, idx)
    np.maximum.at(last_idx, s, idx)
    first_open = np.where(first_idx < len(s), m.open[np.minimum(first_idx, len(s) - 1)], np.nan)
    last_offset = np.where(last_idx >= 0, m.offset[np.maximum(last_idx, 0)], -1)
    mark = np.full(n, -1, dtype=np.int64)
    pre = m.offset < DAILY_CLOSE_OFFSET
    np.maximum.at(mark, s[pre], idx[pre])

    def _ext(sel: BoolArray) -> tuple[FloatArray, FloatArray]:
        hi = np.full(n, -np.inf)
        lo = np.full(n, np.inf)
        np.maximum.at(hi, s[sel], m.high[sel])
        np.minimum.at(lo, s[sel], m.low[sel])
        return np.where(np.isfinite(hi), hi, np.nan), np.where(np.isfinite(lo), lo, np.nan)

    rth_h, rth_l = _ext((m.offset >= RTH_START_OFFSET) & pre)
    day_h, day_l = _ext(np.ones(len(s), dtype=bool))
    on_h, on_l = _ext(m.offset < RTH_START_OFFSET)
    block = np.zeros(n, dtype=bool)
    contract_last = np.zeros(n, dtype=np.int64)
    run_start = 0
    for i in range(1, n + 1):
        if i == n or m.sess_inst[i] != m.sess_inst[i - 1]:
            contract_last[run_start:i] = i - 1
            if i < n:
                block[max(run_start, i - 2) : i] = True  # last two sessions of the old front
                block[i] = True  # first session of the new front
            run_start = i
    return SessionInfo(
        first_open=first_open,
        last_offset=last_offset.astype(np.int64),
        mark_minute=mark,
        rth_high=rth_h,
        rth_low=rth_l,
        day_high=day_h,
        day_low=day_l,
        on_high=on_h,
        on_low=on_l,
        roll_block=block,
        contract_last=contract_last,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """Bars of one root and one bar size, ascending; ``seg`` numbers the front-contract runs."""

    root: str
    size: str
    open: FloatArray
    high: FloatArray
    low: FloatArray
    close: FloatArray
    volume: FloatArray
    sess: IntArray
    slot: IntArray
    close_ns: IntArray  # known at (scheduled end), UTC ns
    close_tod: IntArray  # New York minute of day of the close
    seg: IntArray
    rvol: FloatArray  # volume / median same-slot volume of the prior 20 sessions

    def __len__(self) -> int:
        return len(self.close)


def make_bars(m: Minutes, size: str) -> Bars:
    """Aggregate the minutes into ``size`` bars (``2h``, ``4h`` or ``1d``); see module docstring."""
    if size == "1d":
        keep = m.offset < DAILY_CLOSE_OFFSET
        slot_all = np.zeros(len(m.offset), dtype=np.int64)
    else:
        keep = np.ones(len(m.offset), dtype=bool)
        slot_all = m.offset // BAR_MINUTES[size]
    sess = m.sess[keep]
    slot = slot_all[keep]
    key = sess * 64 + slot
    brk = np.flatnonzero(np.r_[True, key[1:] != key[:-1]])
    o = m.open[keep][brk]
    h = np.maximum.reduceat(m.high[keep], brk)
    lo = np.minimum.reduceat(m.low[keep], brk)
    last = np.r_[brk[1:] - 1, len(key) - 1]
    c = m.close[keep][last]
    v = np.add.reduceat(m.volume[keep], brk)
    bs = sess[brk]
    bslot = slot[brk]
    if size == "1d":
        end_off = np.full(len(brk), DAILY_CLOSE_OFFSET, dtype=np.int64)
    else:
        end_off = np.minimum((bslot + 1) * BAR_MINUTES[size], SESSION_MINUTES)
    close_ns = m.sess_start_ns[bs] + end_off * _MIN_NS
    close_tod = (18 * 60 + end_off) % (24 * 60)
    inst = m.sess_inst[bs]
    seg = np.cumsum(np.r_[0, (inst[1:] != inst[:-1]).astype(np.int64)])
    rvol = relative_volume(v, bs, bslot)
    return Bars(
        root=m.root,
        size=size,
        open=o,
        high=h,
        low=lo,
        close=c,
        volume=v,
        sess=bs,
        slot=bslot,
        close_ns=close_ns,
        close_tod=close_tod.astype(np.int64),
        seg=seg,
        rvol=rvol,
    )


def relative_volume(vol: FloatArray, sess: IntArray, slot: IntArray, n: int = 20) -> FloatArray:
    """``V_t`` over the median volume of the same slot in the prior ``n`` sessions (today excluded).

    Volume is summed over the front series, so the 20-session median runs across rolls (R9).
    NaN until ``n`` prior sessions of that slot exist.
    """
    df = pd.DataFrame({"v": vol, "sess": sess, "slot": slot})
    med = df.groupby("slot", sort=False)["v"].transform(
        lambda x: x.rolling(n, min_periods=n).median().shift(1)
    )
    with np.errstate(divide="ignore", invalid="ignore"):
        out = vol / med.to_numpy(dtype=float)
    return np.where(med.to_numpy(dtype=float) > 0, out, np.nan)


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Quiet-window calendar (catalogue section 3.3): FOMC block start and auction days."""

    fomc_from: Mapping[date, int]
    auctions: frozenset[date]


def _hhmm(s: str) -> int:
    hh, mm = s.strip().split(":")[:2]
    return int(hh) * 60 + int(mm)


@cache
def calendar() -> Calendar:
    """FOMC statements (``fomc_events.csv``) and note/bond auction days, from ``configs``."""
    cal = REPO_ROOT / "configs" / "calendars"
    fomc: dict[date, int] = {}
    with (cal / "fomc_events.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            day = date.fromisoformat(row["date"])
            if day >= SEAL:
                continue
            start = min(FOMC_FROM, _hhmm(row["statement_et"]) - FOMC_LEAD)
            fomc[day] = min(start, fomc.get(day, 24 * 60))
    auctions: set[date] = set()
    with (cal / "treasury_auctions_notes_bonds.csv").open(newline="") as f:
        for row in csv.DictReader(f):
            day = date.fromisoformat(row["auction_date"])
            if day < SEAL:
                auctions.add(day)
    return Calendar(fomc_from=fomc, auctions=frozenset(auctions))


def quiet_blocked(day: date, tod: int, cal: Calendar) -> bool:
    """True when New York minute ``tod`` of ``day`` lies in a quiet window (half-open)."""
    if any(a <= tod < b for a, b in QUIET_DAILY):
        return True
    if day in cal.auctions and QUIET_AUCTION[0] <= tod < QUIET_AUCTION[1]:
        return True
    return day in cal.fomc_from and tod >= cal.fomc_from[day]


def entry_allowed(
    bars: Bars, info: SessionInfo, sessions: Sequence[date], cal: Calendar
) -> BoolArray:
    """Bars whose close may open a trade (R5): window, quiet, early close, roll block.

    2-hour and 4-hour bars: closes 08:20-14:30 New York. Daily bars: the 15:00 decision (TA-3).
    Every size: not in a quiet window, not on an early-close or holiday session, not on the last two
    sessions of a front contract or the first session of the next.
    """
    out = np.zeros(len(bars), dtype=bool)
    for i in range(len(bars)):
        s = int(bars.sess[i])
        tod = int(bars.close_tod[i])
        if bars.size == "1d":
            if tod != DAILY_DECISION:
                continue
        elif not ENTRY_LO <= tod <= ENTRY_HI:
            continue
        if info.roll_block[s] or info.last_offset[s] < EARLY_CLOSE_OFFSET:
            continue
        if quiet_blocked(sessions[s], tod, cal):
            continue
        out[i] = True
    return out


def bp_per_point(root: str, sessions: Sequence[date]) -> FloatArray:
    """Yield bp per 1.00 price point per session (GSW DV01 dated before the session, RISK-1)."""
    dv01 = futures_dv01_bp_series(root, list(sessions), curve=_gsw())
    return np.asarray(100.0 / dv01.to_numpy(dtype=float), dtype=float)


@cache
def _gsw() -> pd.DataFrame:
    return load_gsw_curve()


def desk_v1_order_bp(root: str) -> float:
    """desk-v1 cost of one order of one USD 3k DV01 unit, yield bp (never printed or written)."""
    return desk_cost.load()[root].order_cost_bp(desk_cost.DECISION_K)
