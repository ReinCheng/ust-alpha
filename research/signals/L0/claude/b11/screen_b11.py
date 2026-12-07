"""L0 batch 11 screen (Claude): I3 VOLREV-1, I4 GAMMA-2, I5 STIRLEAD-1 on the extract ``l0b11``.

Cards and fixed rules: ``research/signals/L0/batch_2026-12-07_intraday.md``. Development sessions
only (2010-06-07..2018-12-31; the extract holds nothing later and the loader refuses anything
outside). Run from the repo root::

    USTALPHA_DATA_DIR=<repo>/data/studies/l0b11 uv run --locked python \
        research/signals/L0/claude/b11/screen_b11.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only, no price levels,
no cost parameters, no trade ledger.

Clock and grid. A one-minute bar is stamped at its UTC start and known at its close (start + 1
minute). For every session of a root the front contract's closes are placed on a grid of New York
close-time minutes measured from midnight of the session date (``rolls.parquet`` front id; bars of
the previous evening carry negative minutes) and forward-filled inside the session, so ``P[s, c]``
is the last close known at minute ``c``. A decision "at minute c" uses ``P[s, <= c]`` only.

Fills and exits. A decision at close-time ``c`` fills at ``P[s, c + 1]`` (the close of the first
minute after the deciding bar); the exit fills at ``P[s, min(c + 1 + hold, 15:00, last bar)]``.
No entry when the fill minute is after the session's last bar. One position at a time per rule and
root: a decision is taken only if its fill is at or after the previous trade's exit fill.

Units. Gross yield bp of one trade = side x (exit / entry - 1) x 1e4 / duration (engine proxies:
ZF 4.4, ZN 6.3, ZB 15, UB 22; ZT 1.9, the proxy of the earlier L0 screens, because the engine has
none). Net = gross - two desk-v1 orders at USD 3k DV01 (``desk_cost.toml``, never written out).
Stress = one tick (the minimum positive price step of the root in the entry's year, read from the
grid of closes) + USD 2.50 per contract per round trip, contracts = 3000 / contract DV01 at the
entry price.

Event windows (I3, I4; batch "as I2"): no entry whose decision minute c lies in [E, E + 10) for an
08:30 BLS release (``us_bls_0830.csv``), a coupon auction close (``coupon_auctions_to_2018.csv``,
13:00 and the few 11:30 closes), an FOMC statement (``fomc_events.csv``). The extract has no 10:00
release calendar: 10:00-10:10 is excluded on every session. I5: decisions c in [E, E + 3] for the
same events, plus 10:00-10:10 every session.

Statistics. Per card: trades, gross and net per trade, Newey-West t (lag 5) of the daily net
series (every eligible session, zero without a trade), sub-periods 2010-12 / 2013-15 / 2016-18,
per year, gross over the round trip, the stress, entry one minute later, concentration (best day,
leave one year out, without the best 1% of trades), the impulse path and the validation MDE
(2.0 x sd(net per trade) / sqrt(4 years of the development trade rate)).
"""

import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from itertools import pairwise
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta.engine import DURATION as ENGINE_DURATION

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261207"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
DECISION_K: Final = 3.0  # USD k DV01 per order
DURATION: Final[dict[str, float]] = {**ENGINE_DURATION, "ZT": 1.9}
POINT_USD: Final[dict[str, float]] = {
    "ZT": 2000.0,
    "ZF": 1000.0,
    "ZN": 1000.0,
    "ZB": 1000.0,
    "UB": 1000.0,
}
FEE_USD_RT: Final = 2.50
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
REGIMES: Final[dict[str, tuple[int, int]]] = {"2010-15": (2010, 2015), "2016-18": (2016, 2018)}
NW_LAG: Final = 5
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
VALIDATION_YEARS: Final = 4.0
MDE_Z: Final = 2.0
Z95: Final = NormalDist().inv_cdf(0.975)

GRID_LO: Final = -7 * 60  # 17:00 New York of the previous evening
GRID_HI: Final = 24 * 60
NCOL: Final = GRID_HI - GRID_LO
FLAT_AT: Final = 15 * 60
EVENT_TEN: Final = 10
EVENT_THREE: Final = 3
TEN_AM: Final = 10 * 60


def col(minute: int) -> int:
    """Grid column of a New York close-time minute of the session date."""
    return minute - GRID_LO


# ---------------------------------------------------------------------------------------------
# Data: grids of closes and volumes
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """One root's (or one contract slot's) closes and volumes on the session x minute grid."""

    sessions: tuple[date, ...]
    price: FloatArray  # (n_sessions, NCOL): last close known at each close-time minute (ffill)
    volume: FloatArray  # (n_sessions, NCOL): volume of the bar closing at that minute (0 if none)
    last_close: IntArray  # per session: last close-time minute of the session date (-1 if none)


def ffill_rows(a: FloatArray) -> FloatArray:
    """Forward-fill NaN along axis 1 (each row on its own; leading NaN stay NaN)."""
    ok = np.isfinite(a)
    idx = np.where(ok, np.arange(a.shape[1])[None, :], 0)
    np.maximum.accumulate(idx, axis=1, out=idx)
    out = a[np.arange(a.shape[0])[:, None], idx]
    out[~ok[np.arange(a.shape[0])[:, None], idx]] = np.nan
    return out


def close_minutes(ts_start_ns: IntArray, session_days: IntArray) -> IntArray:
    """New York close-time minute of each bar relative to midnight of its session date.

    Args:
        ts_start_ns: bar start, ns since the epoch, UTC.
        session_days: session date as days since 1970-01-01.

    Returns:
        Minutes (negative for bars of the previous evening).
    """
    close = pd.DatetimeIndex(ts_start_ns + 60_000_000_000, tz="UTC").tz_convert(NY)
    local_min = close.tz_localize(None).as_unit("ns").asi8 // 60_000_000_000
    return (local_min - session_days * 1440).astype(np.int64)


def build_grid(
    ts_start_ns: IntArray,
    session_days: IntArray,
    close: FloatArray,
    volume: FloatArray,
    *,
    slot: IntArray | None = None,
    n_slots: int = 1,
) -> list[Grid]:
    """Grids from one-minute bars of a single contract per (session, slot).

    Args:
        ts_start_ns: bar start (UTC ns).
        session_days: session date per bar (days since the epoch).
        close: bar close.
        volume: bar volume.
        slot: per bar, which grid it belongs to (default: all 0).
        n_slots: number of grids.

    Returns:
        One ``Grid`` per slot over the union of sessions (sorted).

    Raises:
        ValueError: on two bars of one slot at one minute (two contracts mixed).
    """
    sl = np.zeros(len(close), dtype=np.int64) if slot is None else slot
    days = np.unique(session_days)
    s_idx = np.searchsorted(days, session_days)
    cm = close_minutes(ts_start_ns, session_days)
    keep = (cm >= GRID_LO) & (cm < GRID_HI)
    s_idx, cm, sl = s_idx[keep], cm[keep], sl[keep]
    cl, vo = close[keep], volume[keep]
    sessions = tuple(date(1970, 1, 1) + timedelta(days=int(d)) for d in days)
    out: list[Grid] = []
    for k in range(n_slots):
        m = sl == k
        raw = np.full((len(days), NCOL), np.nan)
        flat = s_idx[m] * NCOL + (cm[m] - GRID_LO)
        if len(np.unique(flat)) != len(flat):
            msg = "two bars of one grid slot at the same minute"
            raise ValueError(msg)
        raw.ravel()[flat] = cl[m]
        vol = np.zeros((len(days), NCOL))
        vol.ravel()[flat] = vo[m]
        last = np.full(len(days), -1, dtype=np.int64)
        on = cm[m] >= 0
        np.maximum.at(last, s_idx[m][on], cm[m][on])
        out.append(Grid(sessions=sessions, price=ffill_rows(raw), volume=vol, last_close=last))
    return out


def _days(col_: Any) -> IntArray:
    return np.asarray(col_, dtype="datetime64[D]").astype(np.int64)


def load_front(root: str) -> Grid:
    """Front-contract grid of one root (front id from ``rolls.parquet``), development only."""
    t = pq.read_table(
        DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet",
        columns=["ts", "session_date", "instrument_id", "close", "volume"],
    )
    df = t.to_pandas()
    sd = df["session_date"].to_numpy(dtype="datetime64[D]")
    if sd.min() < np.datetime64(DEV_START) or sd.max() > np.datetime64(DEV_END):
        msg = f"{root}: sessions outside development in the extract"
        raise ValueError(msg)
    rolls = pd.read_parquet(DATA_DIR / "rolls.parquet")
    rolls = rolls.loc[rolls["root"] == root]
    front = dict(
        zip(
            rolls["session_date"].to_numpy(dtype="datetime64[D]").astype(np.int64),
            rolls["front_id"].to_numpy(dtype=float),
            strict=True,
        )
    )
    days = sd.astype(np.int64)
    want = np.asarray([front.get(int(d), np.nan) for d in np.unique(days)])
    want_row = want[np.searchsorted(np.unique(days), days)]
    keep = df["instrument_id"].to_numpy(dtype=float) == want_row
    ts = pd.DatetimeIndex(df["ts"]).as_unit("ns").asi8[keep]
    return build_grid(
        ts,
        days[keep],
        df["close"].to_numpy(dtype=float)[keep],
        df["volume"].to_numpy(dtype=float)[keep],
    )[0]


# ---------------------------------------------------------------------------------------------
# Eurodollar reds (GE quarterlies 5-8)
# ---------------------------------------------------------------------------------------------

QUARTER_MONTH: Final[dict[str, int]] = {"H": 3, "M": 6, "U": 9, "Z": 12}


def ge_last_trade(year: int, month: int) -> date:
    """Last trading day of a GE contract: two London business days before the third Wednesday.

    Approximated by the Monday before the third Wednesday (London holidays ignored; used only to
    rank the listed quarterlies of a session).
    """
    first = date(year, month, 1)
    wed = first + timedelta(days=(2 - first.weekday()) % 7 + 14)
    return wed - timedelta(days=2)


def ge_contract_year(digit: int, month: int, last_seen: date) -> int:
    """Expiry year of a GE symbol: the first year ending in ``digit`` not before ``last_seen``.

    A contract trades until its expiry month, so (year, month) >= the last session it was seen
    (censored at the end of the extract for contracts expiring later).
    """
    y = last_seen.year - (last_seen.year % 10) + digit
    while (y, month) < (last_seen.year, last_seen.month):
        y += 10
    return y


def reds_map(ids: pd.DataFrame, sessions: Sequence[date]) -> dict[tuple[int, int], int]:
    """(session day, instrument id) -> slot 0..3 of the reds (quarterlies 5-8 of the session).

    Args:
        ids: one row per GE outright: ``instrument_id``, ``symbol`` (e.g. ``GEZ5``),
            ``first``/``last`` session dates with bars.
        sessions: the sessions to map.

    Returns:
        The map; a session with fewer than eight listed live quarterlies maps nothing.
    """
    rows = []
    for iid, sym, first, last in ids[["instrument_id", "symbol", "first", "last"]].itertuples(
        index=False
    ):
        m = QUARTER_MONTH.get(sym[2])
        if m is None:
            continue
        y = ge_contract_year(int(sym[3]), m, last)
        rows.append((int(iid), first, ge_last_trade(y, m)))
    out: dict[tuple[int, int], int] = {}
    for d in sessions:
        live = sorted((ltd, iid) for iid, first, ltd in rows if first <= d < ltd)
        if len(live) < 8:
            continue
        day = (d - date(1970, 1, 1)).days
        for k, (_, iid) in enumerate(live[4:8]):
            out[day, iid] = k
    return out


def load_reds(sessions: Sequence[date]) -> list[Grid]:
    """Four grids, one per red slot (5th..8th quarterly), on the GE sessions."""
    path = DATA_DIR / "bars_1m" / "root=GE" / "part.parquet"
    meta = pq.read_table(path, columns=["session_date", "instrument_id", "symbol"])
    meta = meta.filter(pc.equal(pc.utf8_length(meta["symbol"]), 4))
    agg = meta.group_by(["instrument_id", "symbol"]).aggregate(
        [("session_date", "min"), ("session_date", "max")]
    )
    ids = agg.to_pandas().rename(columns={"session_date_min": "first", "session_date_max": "last"})
    mp = reds_map(ids, sessions)
    need = sorted({i for _, i in mp})
    t = pq.read_table(
        path,
        columns=["ts", "session_date", "instrument_id", "close", "volume"],
        filters=[("instrument_id", "in", need)],
    )
    days = _days(t["session_date"].to_numpy())
    iid = t["instrument_id"].to_numpy().astype(np.int64)
    key = days * (1 << 32) + iid
    want = np.asarray([d * (1 << 32) + i for d, i in mp], dtype=np.int64)
    keep = np.isin(key, want)
    slot_of = dict(zip((d * (1 << 32) + i for d, i in mp), mp.values(), strict=True))
    slot = np.asarray([slot_of[k] for k in key[keep].tolist()], dtype=np.int64)
    ts = pd.DatetimeIndex(t["ts"].to_numpy()[keep]).as_unit("ns").asi8
    return build_grid(
        ts,
        days[keep],
        t["close"].to_numpy()[keep],
        t["volume"].to_numpy()[keep].astype(float),
        slot=slot,
        n_slots=4,
    )


# ---------------------------------------------------------------------------------------------
# Calendars and event blocks
# ---------------------------------------------------------------------------------------------


def hm(text: str) -> int:
    """Minutes after midnight of ``"HH:MM"`` or ``"HH:MM AM/PM"``."""
    s = text.strip()
    pm = s.endswith("PM")
    am = s.endswith("AM")
    h, m = (int(x) for x in s.removesuffix("PM").removesuffix("AM").strip().split(":"))
    if pm and h != 12:
        h += 12
    if am and h == 12:
        h = 0
    return h * 60 + m


def load_events() -> dict[date, list[int]]:
    """Session date -> New York minutes of scheduled events (08:30 BLS, auctions, FOMC)."""
    cal = DATA_DIR / "calendars"
    ev: dict[date, list[int]] = {}
    for d in pd.read_csv(cal / "us_bls_0830.csv")["date"].unique():
        ev.setdefault(date.fromisoformat(str(d)), []).append(hm("08:30"))
    auc = pd.read_csv(cal / "coupon_auctions_to_2018.csv")
    for d, t in zip(auc["auction_date"], auc["closing_time_comp"], strict=True):
        ev.setdefault(date.fromisoformat(str(d)), []).append(hm(str(t)))
    fomc = pd.read_csv(cal / "fomc_events.csv")
    for d, t in zip(fomc["date"], fomc["statement_et"], strict=True):
        ev.setdefault(date.fromisoformat(str(d)), []).append(hm(str(t)))
    return ev


def blocked(
    sessions: Sequence[date], events: Mapping[date, Sequence[int]], *, after: int, inclusive: bool
) -> BoolArray:
    """Per (session, grid column): decision minute inside an event window.

    Windows: [E, E + after) (``inclusive=False``) or [E, E + after] (``inclusive=True``) for each
    event minute E of the session, plus 10:00-10:10 every session (no 10:00 calendar).
    """
    out = np.zeros((len(sessions), NCOL), dtype=bool)
    out[:, col(TEN_AM) : col(TEN_AM + EVENT_TEN)] = True
    end = after + 1 if inclusive else after
    for i, d in enumerate(sessions):
        for e in events.get(d, ()):
            out[i, col(e) : col(e + end)] = True
    return out


# ---------------------------------------------------------------------------------------------
# Trades
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Trades:
    """Trades of one rule on one root (no prices)."""

    session: IntArray
    decision: IntArray  # close-time minute of the decision
    side: FloatArray
    entry: IntArray  # fill minute
    exit: IntArray
    gross_bp: FloatArray
    stress_extra_bp: FloatArray  # stress round trip in bp (tick + fees) at the entry price
    tag: IntArray  # rule-specific label (e.g. 0 fade, 1 follow)


def walk(
    grid: Grid,
    dec_s: IntArray,
    dec_c: IntArray,
    side: FloatArray,
    *,
    hold: int,
    duration: float,
    tick_by_year: Mapping[int, float],
    point_usd: float,
    delay: int = 1,
    tag: IntArray | None = None,
) -> Trades:
    """Turn candidate decisions into trades, one position at a time.

    Args:
        grid: the traded root.
        dec_s: session index of each candidate (any order).
        dec_c: close-time minute (New York) of each candidate's decision.
        side: +1 long, -1 short.
        hold: minutes from the fill to the exit (capped at 15:00 and the session's last bar).
        duration: duration proxy.
        tick_by_year: the root's price tick by year (points).
        point_usd: USD per point per contract.
        delay: minutes from the decision to the fill (1; 2 for the one-bar-later sensitivity).
        tag: optional per-candidate label carried to the trade.

    Returns:
        ``Trades``; a candidate is skipped when its fill is before the previous exit, after the
        session's last bar, or at or after 15:00.
    """
    tg = np.zeros(len(dec_s), dtype=np.int64) if tag is None else tag
    order = np.lexsort((dec_c, dec_s))
    rows: list[tuple[int, int, float, int, int, int]] = []
    busy_s, busy_until = -1, -(10**9)
    for j in order.tolist():
        s, c = int(dec_s[j]), int(dec_c[j])
        fill = c + delay
        last = int(grid.last_close[s])
        if fill > last or fill >= FLAT_AT:
            continue
        if s == busy_s and fill < busy_until:
            continue
        ex = min(fill + hold, FLAT_AT, last)
        rows.append((s, c, float(side[j]), fill, ex, int(tg[j])))
        busy_s, busy_until = s, ex
    if not rows:
        e_i, e_f = np.zeros(0, dtype=np.int64), np.zeros(0)
        return Trades(
            session=e_i,
            decision=e_i,
            side=e_f,
            entry=e_i,
            exit=e_i,
            gross_bp=e_f,
            stress_extra_bp=e_f,
            tag=e_i,
        )
    a = np.asarray(rows, dtype=float)
    s_, c_, sd_, en, ex_, tg_ = (a[:, k] for k in range(6))
    si, eni, exi = s_.astype(np.int64), en.astype(np.int64), ex_.astype(np.int64)
    pe = grid.price[si, eni - GRID_LO]
    px = grid.price[si, exi - GRID_LO]
    gross = sd_ * (px / pe - 1.0) * 1e4 / duration
    years = np.asarray([grid.sessions[k].year for k in si.tolist()])
    tick = np.asarray([tick_by_year[int(y)] for y in years])
    dv01_contract = pe * point_usd * duration * 1e-4
    stress = tick / pe * 1e4 / duration + FEE_USD_RT / dv01_contract
    return Trades(
        session=si,
        decision=c_.astype(np.int64),
        side=sd_,
        entry=eni,
        exit=exi,
        gross_bp=gross,
        stress_extra_bp=stress,
        tag=tg_.astype(np.int64),
    )


def subset(t: Trades, mask: BoolArray) -> Trades:
    """Trades where ``mask`` holds."""
    return Trades(
        session=t.session[mask],
        decision=t.decision[mask],
        side=t.side[mask],
        entry=t.entry[mask],
        exit=t.exit[mask],
        gross_bp=t.gross_bp[mask],
        stress_extra_bp=t.stress_extra_bp[mask],
        tag=t.tag[mask],
    )


def tick_by_year(grid: Grid) -> dict[int, float]:
    """Smallest positive step between consecutive one-minute closes, by year (points)."""
    out: dict[int, float] = {}
    years = np.asarray([d.year for d in grid.sessions])
    for y in np.unique(years).tolist():
        p = grid.price[years == y]
        d = np.abs(np.diff(p, axis=1))
        d = d[np.isfinite(d) & (d > 1e-9)]
        out[int(y)] = float(np.round(d.min(), 8))
    return out


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_t(x: FloatArray, lag: int = NW_LAG) -> float:
    """Newey-West t of the mean with Bartlett weights; NaN under 3 values or zero variance."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 3:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def _mean(v: FloatArray) -> float:
    return float(v.mean()) if len(v) else math.nan


def daily(t: Trades, values: FloatArray, days: IntArray, n_sessions: int) -> FloatArray:
    """Per eligible session (``days``, session indices) the sum of ``values`` of its trades."""
    tot = np.bincount(t.session, weights=values, minlength=n_sessions)
    return tot[days]


def stats(t: Trades, rt: float, sessions: Sequence[date], days: IntArray) -> dict[str, Any]:
    """Decision statistics of one trade set at round trip ``rt`` (yield bp, never written).

    Args:
        t: trades.
        rt: desk round trip at USD 3k DV01 (bp).
        sessions: the root's sessions.
        days: indices of the eligible sessions of the daily series (in time order).

    Returns:
        Trades, gross and net per trade, daily NW t, sub-periods, years, concentration, MDE.
    """
    n_s = len(sessions)
    g = t.gross_bp
    net = g - rt
    dn = daily(t, net, days, n_s)
    dg = daily(t, g, days, n_s)
    dyears = np.asarray([sessions[k].year for k in days.tolist()])
    tyears = np.asarray([sessions[k].year for k in t.session.tolist()], dtype=np.int64)
    # calendar span of the daily series (a subset of days, e.g. one gamma tercile, still spans the
    # whole window, so the validation trade count scales with calendar time)
    n_years = (
        ((sessions[int(days[-1])] - sessions[int(days[0])]).days + 1) / 365.25 if len(days) else 0.0
    )
    per_year = len(g) / n_years if n_years else math.nan
    sd = float(net.std(ddof=1)) if len(net) > 1 else math.nan
    mde = MDE_Z * sd / math.sqrt(per_year * VALIDATION_YEARS) if len(net) > 1 else math.nan

    def block(tm: BoolArray, dm: BoolArray) -> dict[str, float]:
        return {
            "n": int(tm.sum()),
            "gross_bp": _mean(g[tm]),
            "net_bp": _mean(net[tm]),
            "gross_t": nw_t(g[tm]),
            "daily_net_t": nw_t(dn[dm]),
            "daily_net_bp": _mean(dn[dm]),
            "sessions": int(dm.sum()),
        }

    sub = {
        k: block((tyears >= a) & (tyears <= b), (dyears >= a) & (dyears <= b))
        for k, (a, b) in SUBPERIODS.items()
    }
    reg = {
        k: block((tyears >= a) & (tyears <= b), (dyears >= a) & (dyears <= b))
        for k, (a, b) in REGIMES.items()
    }
    yrs = {str(y): block(tyears == y, dyears == y) for y in np.unique(dyears).tolist()}
    # concentration
    total_net = float(net.sum())
    total_gross = float(g.sum())
    best_day_share_gross = float(dg.max() / total_gross) if total_gross > 0 else math.nan
    loyo = {str(y): _mean(net[tyears != y]) for y in np.unique(dyears).tolist()}
    k1 = max(1, len(g) // 100)
    keep = np.argsort(g)[: len(g) - k1] if len(g) > k1 else np.arange(0)
    return {
        "trades": len(g),
        "sessions": len(days),
        "trades_per_year": per_year,
        "gross_bp_per_trade": _mean(g),
        "net_bp_per_trade": _mean(net),
        "net_usd_per_trade": _mean(net) * 1000.0 * DECISION_K,
        "gross_t_trades": nw_t(g),
        "gross_t_daily": nw_t(dg),
        "net_t_daily": nw_t(dn),
        "daily_net_bp": _mean(dn),
        "hit_rate_net": float((net > 0).mean()) if len(net) else math.nan,
        "gross_over_round_trip": _mean(g) / rt,
        "net_sharpe_annual": (
            float(dn.mean() / dn.std(ddof=1)) * math.sqrt(252.0)
            if len(dn) > 1 and dn.std(ddof=1) > 0
            else math.nan
        ),
        "stress_net_bp_per_trade": _mean(g - t.stress_extra_bp),
        "stress_net_t_daily": nw_t(daily(t, g - t.stress_extra_bp, days, n_s)),
        "subperiods": sub,
        "regimes": reg,
        "years": yrs,
        "concentration": {
            "best_day_share_of_gross": best_day_share_gross,
            "best_day_share_of_net": (float(dn.max() / total_net) if total_net > 0 else math.nan),
            "leave_one_year_out_net_bp_min": min(loyo.values()) if loyo else math.nan,
            "leave_one_year_out_net_bp_max": max(loyo.values()) if loyo else math.nan,
            "without_best_1pct_gross_bp": _mean(g[keep]),
            "without_best_1pct_net_bp": _mean(net[keep]),
        },
        "validation_mde_bp": mde,
    }


def rules(st: Mapping[str, Any]) -> dict[str, Any]:
    """The batch's pass rule on one statistics block."""
    subs = st["subperiods"]
    pos = sum(1 for v in subs.values() if v["n"] and v["net_bp"] > 0)
    late = subs["2016-18"]
    out = {
        "net_t_ge_2": bool(st["net_t_daily"] >= T_GATE),
        "sign_2_of_3": bool(pos >= 2),
        "positive_2016_18": bool(late["n"] > 0 and late["net_bp"] > 0),
        "gross_ge_3x_round_trip": bool(st["gross_over_round_trip"] >= GROSS_MULTIPLE),
        "validation_mde_le_dev_mean": bool(
            math.isfinite(st["validation_mde_bp"])
            and st["validation_mde_bp"] <= st["net_bp_per_trade"]
        ),
    }
    out["subperiods_positive"] = pos
    out["all_pass"] = all(v for k, v in out.items() if k != "subperiods_positive")
    return out


def impulse(grid: Grid, t: Trades, duration: float, lo: int, hi: int) -> list[dict[str, float]]:
    """Mean side-adjusted cumulative yield bp from the decision minute, offsets ``lo..hi``.

    Bands: mean +- 1.96 s.e. with trades treated as independent (overlap ignored).
    """
    out = []
    p0 = grid.price[t.session, t.decision - GRID_LO]
    for k in range(lo, hi + 1):
        c = np.clip(t.decision + k, 0, FLAT_AT) - GRID_LO
        v = t.side * (grid.price[t.session, c] / p0 - 1.0) * 1e4 / duration
        v = v[np.isfinite(v)]
        se = float(v.std(ddof=1) / math.sqrt(len(v))) if len(v) > 1 else math.nan
        m = _mean(v)
        out.append(
            {"k": k, "n": len(v), "mean_bp": m, "lo_bp": m - Z95 * se, "hi_bp": m + Z95 * se}
        )
    return out


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def p_two_sided(t: float) -> float:
    """Normal two-sided p of a t statistic."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else 1.0


# ---------------------------------------------------------------------------------------------
# Rolling normalisers (causal: rows before the session only)
# ---------------------------------------------------------------------------------------------


def prior_same_time(x: FloatArray, window: int, min_obs: int, fn: str) -> FloatArray:
    """Per session and column: ``fn`` (std or median) over the previous ``window`` sessions."""
    df = pd.DataFrame(x)
    r = df.rolling(window, min_periods=min_obs)
    v = r.std(ddof=1) if fn == "std" else r.median()
    return v.shift(1).to_numpy(dtype=float)


def prior_pooled_sd(x: FloatArray, mask: BoolArray, window: int, min_sessions: int) -> FloatArray:
    """Per session: sd of ``x`` pooled over the masked cells of the previous ``window`` sessions."""
    v = np.where(mask & np.isfinite(x), x, 0.0)
    n = (mask & np.isfinite(x)).sum(axis=1).astype(float)
    s1 = pd.Series(v.sum(axis=1)).rolling(window, min_periods=min_sessions).sum().shift(1)
    s2 = pd.Series((v * v).sum(axis=1)).rolling(window, min_periods=min_sessions).sum().shift(1)
    nn = pd.Series(n).rolling(window, min_periods=min_sessions).sum().shift(1)
    var = (s2 - s1 * s1 / nn) / (nn - 1.0)
    return np.sqrt(var.to_numpy(dtype=float))


def prior_pooled_beta(
    y: FloatArray, x: FloatArray, mask: BoolArray, window: int, min_sessions: int
) -> FloatArray:
    """Per session: OLS slope (with intercept) of y on x over the previous ``window`` sessions."""
    ok = mask & np.isfinite(x) & np.isfinite(y)
    xv, yv = np.where(ok, x, 0.0), np.where(ok, y, 0.0)

    def roll(a: FloatArray) -> FloatArray:
        s = pd.Series(a).rolling(window, min_periods=min_sessions).sum().shift(1)
        return s.to_numpy(dtype=float)

    n = roll(ok.sum(axis=1).astype(float))
    sx, sy = roll(xv.sum(axis=1)), roll(yv.sum(axis=1))
    sxy, sxx = roll((xv * yv).sum(axis=1)), roll((xv * xv).sum(axis=1))
    return (sxy - sx * sy / n) / (sxx - sx * sx / n)


# ---------------------------------------------------------------------------------------------
# Card I3: VOLREV-1
# ---------------------------------------------------------------------------------------------

I3_DEC: Final = tuple(range(9 * 60, 14 * 60 + 31, 15))
I3_LEN: Final = 15
I3_HOLD: Final = 30
I3_Z: Final = 1.5
I3_LOW: Final = 0.8
I3_HIGH: Final = 2.0
I3_WIN: Final = 20
I3_MIN: Final = 15
FADE: Final = 0
FOLLOW: Final = 1


@dataclass(frozen=True, slots=True, kw_only=True)
class I3Signals:
    """Per (session, decision clock): 15-minute return, its threshold and relative volume."""

    ret: FloatArray
    sd: FloatArray
    rel_vol: FloatArray
    blocked: BoolArray


def i3_signals(grid: Grid, blk: BoolArray) -> I3Signals:
    """15-minute return, same-clock sd and relative volume over the prior 20 sessions."""
    cs = np.asarray([col(c) for c in I3_DEC])
    p = grid.price
    ret = p[:, cs] / p[:, cs - I3_LEN] - 1.0
    cv = np.cumsum(grid.volume, axis=1)
    vol = cv[:, cs] - cv[:, cs - I3_LEN]
    has = np.isfinite(ret)
    ret = np.where(has, ret, np.nan)
    vol = np.where(has, vol, np.nan)
    sd = prior_same_time(ret, I3_WIN, I3_MIN, "std")
    med = prior_same_time(vol, I3_WIN, I3_MIN, "median")
    with np.errstate(divide="ignore", invalid="ignore"):
        rel = vol / med
    return I3Signals(ret=ret, sd=sd, rel_vol=rel, blocked=blk[:, cs])


def i3_candidates(
    sig: I3Signals, low: float = I3_LOW, high: float = I3_HIGH
) -> tuple[IntArray, IntArray, FloatArray, IntArray]:
    """Decisions of the VOLREV-1 rule: fade low-volume, follow high-volume large moves."""
    big = np.abs(sig.ret) > I3_Z * sig.sd
    ok = big & np.isfinite(sig.sd) & np.isfinite(sig.rel_vol) & ~sig.blocked
    fade = ok & (sig.rel_vol < low)
    follow = ok & (sig.rel_vol > high)
    s, k = np.nonzero(fade | follow)
    sgn = np.sign(sig.ret[s, k])
    tag = np.where(follow[s, k], FOLLOW, FADE).astype(np.int64)
    side = np.where(tag == FOLLOW, sgn, -sgn)
    dec = np.asarray(I3_DEC)[k]
    keep = side != 0
    return s[keep], dec[keep], side[keep], tag[keep]


def i3_bucket_diag(grid: Grid, sig: I3Signals, duration: float) -> list[dict[str, float]]:
    """All large moves (no position limit): forward 30-minute continuation by relative volume.

    Continuation = sign(move) x yield-bp return from the fill (c + 1) to c + 31, gross.
    """
    cs = np.asarray([col(c) for c in I3_DEC])
    big = (np.abs(sig.ret) > I3_Z * sig.sd) & np.isfinite(sig.rel_vol) & ~sig.blocked
    s, k = np.nonzero(big)
    c = cs[k]
    p1 = grid.price[s, c + 1]
    p2 = grid.price[s, np.minimum(c + 1 + I3_HOLD, col(FLAT_AT))]
    cont = np.sign(sig.ret[s, k]) * (p2 / p1 - 1.0) * 1e4 / duration
    rv = sig.rel_vol[s, k]
    edges = [0.0, 0.5, 0.8, 1.0, 1.5, 2.0, 3.0, np.inf]
    out = []
    for a, b in pairwise(edges):
        m = (rv >= a) & (rv < b) & np.isfinite(cont)
        v = cont[m]
        out.append(
            {
                "rel_vol_lo": a,
                "rel_vol_hi": b if math.isfinite(b) else None,
                "n": int(m.sum()),
                "continuation_bp": _mean(v),
                "t_trades": nw_t(v),
            }
        )
    return out


# ---------------------------------------------------------------------------------------------
# Card I4: GAMMA-2
# ---------------------------------------------------------------------------------------------

I4_LO: Final = 9 * 60
I4_HI: Final = 14 * 60 + 30
I4_LEN: Final = 5
I4_HOLD: Final = 15
I4_Z: Final = 1.5
I4_WIN: Final = 20
I4_MIN: Final = 10
G_BAND: Final = 1.0  # points around the futures settlement
G_MED_WIN: Final = 60
G_MED_MIN: Final = 40
TERC_WIN: Final = 250
TERC_MIN: Final = 120
MONTHLY: Final = ("quarterly", "serial_monthly")
SQRT_2PI: Final = math.sqrt(2.0 * math.pi)


def black76_gamma(
    f: FloatArray, k: FloatArray, sigma: FloatArray, t_years: FloatArray
) -> FloatArray:
    """Black-76 gamma per point of the future (undiscounted): phi(d1) / (F sigma sqrt(T))."""
    st = sigma * np.sqrt(t_years)
    d1 = (np.log(f / k) + 0.5 * st * st) / st
    return np.exp(-0.5 * d1 * d1) / SQRT_2PI / (f * st)


def chain_gamma() -> tuple[pd.DataFrame, dict[str, float]]:
    """Per chain trade date and monthly expiry: dollar gamma of OI within +-1 point.

    Dollar gamma = Black-76 gamma x OI x USD 1,000 a point x F^2 / 100 (USD of delta per 1%
    move); summed over calls and puts with |strike - future settle| <= 1 point and finite IV.

    Returns:
        (frame with ``trade_date``, ``available_at``, ``expiry_at``, ``dgamma``, ``oi_total``;
        coverage counts).
    """
    cols = [
        "trade_date",
        "family",
        "expiry_at",
        "available_at",
        "strike_px",
        "future_settle_px",
        "iv_ann",
        "time_to_expiry_days",
        "open_interest",
    ]
    o = pd.read_parquet(DATA_DIR / "option_chain" / "root=ZN", columns=cols)
    td = o["trade_date"].astype(str)
    if td.min() < DEV_START.isoformat() or td.max() > DEV_END.isoformat():
        msg = "option chain outside development"
        raise ValueError(msg)
    oi_total = o.groupby("trade_date")["open_interest"].sum()
    o = o.loc[o["family"].isin(MONTHLY)]
    near = (o["strike_px"] - o["future_settle_px"]).abs() <= G_BAND + 1e-9
    o = o.loc[near & (o["time_to_expiry_days"] > 0)]
    oi = o["open_interest"].fillna(0).to_numpy(dtype=float)
    iv = o["iv_ann"].to_numpy(dtype=float)
    good = np.isfinite(iv) & (iv > 0)
    f = o["future_settle_px"].to_numpy(dtype=float)
    gam = np.zeros(len(o))
    gam[good] = black76_gamma(
        f[good],
        o["strike_px"].to_numpy(dtype=float)[good],
        iv[good],
        o["time_to_expiry_days"].to_numpy(dtype=float)[good] / 365.0,
    )
    dg = gam * oi * 1000.0 * f * f / 100.0
    frame = pd.DataFrame(
        {
            "trade_date": o["trade_date"].to_numpy(),
            "expiry_at": o["expiry_at"],
            "available_at": o["available_at"],
            "dgamma": dg,
        }
    )
    g = frame.groupby(["trade_date", "expiry_at"], as_index=False).agg(
        available_at=("available_at", "max"), dgamma=("dgamma", "sum")
    )
    g["oi_total"] = g["trade_date"].map(oi_total).to_numpy(dtype=float)
    cover = {
        "near_rows": float(len(o)),
        "near_rows_iv_missing_share": float((~good).mean()),
        "near_oi_iv_missing_share": float(oi[~good].sum() / oi.sum()),
    }
    return g, cover


def gamma_by_session(g: pd.DataFrame, sessions: Sequence[date]) -> tuple[FloatArray, IntArray]:
    """Raw near-the-money dollar gamma for each session (decision 09:00 New York).

    The chain used is the latest trade date with ``available_at`` <= 09:00 New York of the session
    and positive total open interest (the extract has no OI on Friday trade dates); the two
    nearest monthly expiries with ``expiry_at`` after 09:00 are summed.

    Returns:
        (raw dollar gamma per session or NaN, chain age in calendar days).
    """
    chains = g.groupby("trade_date").agg(av=("available_at", "max"), oi=("oi_total", "first"))
    chains = chains.loc[chains["oi"] > 0].sort_values("av")
    av_ns = pd.DatetimeIndex(chains["av"]).as_unit("ns").asi8
    by_chain = dict(list(g.groupby("trade_date")))
    raw = np.full(len(sessions), np.nan)
    age = np.full(len(sessions), -1, dtype=np.int64)
    for i, d in enumerate(sessions):
        dec = pd.Timestamp(year=d.year, month=d.month, day=d.day, hour=9, tz=NY).tz_convert("UTC")
        j = int(np.searchsorted(av_ns, dec.value, side="right")) - 1
        if j < 0:
            continue
        td = chains.index[j]
        grp = by_chain[td]
        live = grp.loc[pd.DatetimeIndex(grp["expiry_at"]).as_unit("ns").asi8 > dec.value]
        live = live.sort_values("expiry_at").head(2)
        if len(live) < 2:
            continue
        raw[i] = float(live["dgamma"].sum())
        age[i] = (d - date.fromisoformat(str(td))).days
    return raw, age


def gamma_terciles(raw: FloatArray) -> tuple[FloatArray, IntArray, IntArray]:
    """G_t = raw / rolling 60-session median (incl. t); tercile by the prior 250 sessions' G.

    Returns:
        (G, causal tercile 0/1/2 or -1, full-sample tercile 0/1/2 or -1).
    """
    s = pd.Series(raw)
    med = s.rolling(G_MED_WIN, min_periods=G_MED_MIN).median()
    gt = (s / med).to_numpy(dtype=float)
    gs = pd.Series(gt)
    q1 = gs.rolling(TERC_WIN, min_periods=TERC_MIN).quantile(1 / 3).shift(1).to_numpy()
    q2 = gs.rolling(TERC_WIN, min_periods=TERC_MIN).quantile(2 / 3).shift(1).to_numpy()
    ter = np.full(len(gt), -1, dtype=np.int64)
    ok = np.isfinite(gt) & np.isfinite(q1) & np.isfinite(q2)
    ter[ok] = np.where(gt[ok] > q2[ok], 2, np.where(gt[ok] > q1[ok], 1, 0))
    fin = np.isfinite(gt)
    f1, f2 = np.nanquantile(gt, [1 / 3, 2 / 3])
    full = np.full(len(gt), -1, dtype=np.int64)
    full[fin] = np.where(gt[fin] > f2, 2, np.where(gt[fin] > f1, 1, 0))
    return gt, ter, full


def i4_candidates(grid: Grid, blk: BoolArray) -> tuple[IntArray, IntArray, FloatArray]:
    """XA-1-style reversal: fade the last 5-minute move beyond 1.5 pooled rolling sd."""
    cs = np.arange(col(I4_LO), col(I4_HI) + 1)
    p = grid.price
    r = p[:, cs] / p[:, cs - I4_LEN] - 1.0
    mask = np.ones_like(r, dtype=bool)
    sd = prior_pooled_sd(r, mask, I4_WIN, I4_MIN)
    big = (np.abs(r) > I4_Z * sd[:, None]) & np.isfinite(sd)[:, None] & ~blk[:, cs]
    s, k = np.nonzero(big)
    side = -np.sign(r[s, k])
    keep = side != 0
    return s[keep], (cs[k] + GRID_LO)[keep], side[keep]


# ---------------------------------------------------------------------------------------------
# Card I5: STIRLEAD-1
# ---------------------------------------------------------------------------------------------

I5_LO: Final = 8 * 60
I5_HI: Final = 14 * 60 + 55
I5_HOLD: Final = 10
I5_Z: Final = 2.0
I5_SD_WIN: Final = 20
I5_SD_MIN: Final = 10
I5_BETA_WIN: Final = 60
I5_BETA_MIN: Final = 40
I5_LAG_SHARE: Final = 0.5


def align(grid: Grid, sessions: Sequence[date]) -> Grid:
    """``grid`` re-indexed onto ``sessions`` (missing sessions: NaN prices, last bar -1)."""
    pos = {d: i for i, d in enumerate(grid.sessions)}
    idx = np.asarray([pos.get(d, -1) for d in sessions])
    have = idx >= 0
    price = np.full((len(sessions), NCOL), np.nan)
    vol = np.zeros((len(sessions), NCOL))
    last = np.full(len(sessions), -1, dtype=np.int64)
    price[have] = grid.price[idx[have]]
    vol[have] = grid.volume[idx[have]]
    last[have] = grid.last_close[idx[have]]
    return Grid(sessions=tuple(sessions), price=price, volume=vol, last_close=last)


def reds_change(reds: Sequence[Grid]) -> FloatArray:
    """Mean 1-minute change of the four reds' implied rates (bp, + = rates up), per close minute.

    NaN where any slot has no price at c - 1 or c.
    """
    ch = np.stack([-(np.diff(r.price, axis=1)) * 100.0 for r in reds])
    out = np.full((ch.shape[1], NCOL), np.nan)
    out[:, 1:] = ch.mean(axis=0)
    return out


def yield_change(grid: Grid, duration: float) -> FloatArray:
    """1-minute yield change (bp, + = yields up) of a futures grid at each close minute."""
    out = np.full(grid.price.shape, np.nan)
    out[:, 1:] = -(grid.price[:, 1:] / grid.price[:, :-1] - 1.0) * 1e4 / duration
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class I5Signals:
    """Per (session, decision minute): reds change, its sd, the target's change and beta."""

    reds: FloatArray
    sd: FloatArray  # per session
    target: FloatArray
    beta: FloatArray  # per session
    blocked: BoolArray


def i5_signals(red_ch: FloatArray, tgt_ch: FloatArray, blk: BoolArray) -> I5Signals:
    """Rolling sd of the reds' change (prior 20 sessions) and beta (prior 60 sessions)."""
    cs = np.arange(col(I5_LO), col(I5_HI) + 1)
    x = red_ch[:, cs]
    y = tgt_ch[:, cs]
    mask = np.ones_like(x, dtype=bool)
    sd = prior_pooled_sd(x, mask, I5_SD_WIN, I5_SD_MIN)
    beta = prior_pooled_beta(y, x, mask, I5_BETA_WIN, I5_BETA_MIN)
    return I5Signals(reds=x, sd=sd, target=y, beta=beta, blocked=blk[:, cs])


def i5_candidates(sig: I5Signals) -> tuple[IntArray, IntArray, FloatArray]:
    """Trade the target toward beta x reds when it has moved less than half of that."""
    implied = sig.beta[:, None] * sig.reds
    big = np.abs(sig.reds) > I5_Z * sig.sd[:, None]
    lag = sig.target * np.sign(implied) < I5_LAG_SHARE * np.abs(implied)
    ok = big & lag & np.isfinite(implied) & np.isfinite(sig.target) & ~sig.blocked
    ok &= np.isfinite(sig.sd)[:, None] & (implied != 0)
    s, k = np.nonzero(ok)
    side = -np.sign(implied[s, k])  # yields up -> short the future
    return s, (k + col(I5_LO) + GRID_LO).astype(np.int64), side


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


class Trials:
    """Collects trials.jsonl rows."""

    def __init__(self, code: str) -> None:
        """Start an empty log for the code hash ``code``."""
        self.code = code
        self.rows: list[dict[str, Any]] = []

    def add(
        self, cand: str, metric: str, value: float, unit: str, *, n: int, note: str = ""
    ) -> None:
        """One number (NaN logged as null with status ``nan``)."""
        fin = math.isfinite(float(value))
        self.rows.append(
            {
                "candidate_id": cand,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": round(float(value), 6) if fin else None,
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok" if fin else "nan",
                "note": note,
            }
        )

    def add_block(
        self, cand: str, st: Mapping[str, Any], rl: Mapping[str, Any] | None, note: str = ""
    ) -> None:
        """The decision numbers of one candidate."""
        n = int(st["trades"])
        self.add(
            cand,
            "nw_t",
            st["net_t_daily"],
            "t",
            n=int(st["sessions"]),
            note=note or "daily net series, NW lag 5",
        )
        for key, metric, unit in (
            ("trades", "trades", "count"),
            ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
            ("net_bp_per_trade", "net_bp_per_trade", "bp"),
            ("gross_t_daily", "gross_nw_t", "t"),
            ("gross_over_round_trip", "gross_over_round_trip", "ratio"),
            ("stress_net_bp_per_trade", "stress_net_bp_per_trade", "bp"),
            ("validation_mde_bp", "validation_mde_bp", "bp"),
        ):
            self.add(cand, metric, st[key], unit, n=n)
        for name, v in st["subperiods"].items():
            self.add(cand, f"sub_{name}_net_bp_per_trade", v["net_bp"], "bp", n=int(v["n"]))
            self.add(cand, f"sub_{name}_gross_bp_per_trade", v["gross_bp"], "bp", n=int(v["n"]))
        if rl is not None:
            self.add(
                cand,
                "rule_all_pass",
                float(rl["all_pass"]),
                "pass",
                n=n,
                note=", ".join(k for k, v in rl.items() if v is False),
            )


def clean(obj: Any) -> Any:
    """JSON-safe copy (NaN -> null, numpy scalars -> Python, floats rounded)."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [clean(v) for v in obj]
    if isinstance(obj, bool | np.bool_):
        return bool(obj)
    if isinstance(obj, int | np.integer):
        return int(obj)
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 5)
    return obj


@dataclass(frozen=True, slots=True, kw_only=True)
class Root:
    """A traded root prepared for the cards."""

    name: str
    grid: Grid
    rt: float
    ticks: dict[int, float]
    duration: float


def eligible_days(grid: Grid, lo: int, hi: int, first: int = 0) -> IntArray:
    """Sessions (index >= first) with a bar closing inside [lo, hi] New York."""
    v = np.isfinite(grid.volume[:, col(lo) : col(hi) + 1]) & (
        grid.volume[:, col(lo) : col(hi) + 1] > 0
    )
    idx = np.flatnonzero(v.any(axis=1))
    return idx[idx >= first].astype(np.int64)


def run_trades(
    root: Root,
    cand: tuple[IntArray, IntArray, FloatArray],
    hold: int,
    *,
    delay: int = 1,
    tag: IntArray | None = None,
) -> Trades:
    """``walk`` on a root's grid."""
    s, c, side = cand
    return walk(
        root.grid,
        s,
        c,
        side,
        hold=hold,
        duration=root.duration,
        tick_by_year=root.ticks,
        point_usd=POINT_USD[root.name],
        delay=delay,
        tag=tag,
    )


def first_defined(sd: FloatArray) -> int:
    """First session whose normaliser is defined (the daily series starts there)."""
    fin = np.flatnonzero(np.isfinite(sd) if sd.ndim == 1 else np.isfinite(sd).any(axis=1))
    return int(fin[0]) if len(fin) else 0


def card_i3(
    roots: Mapping[str, Root], events: Mapping[date, list[int]], log: Trials
) -> dict[str, Any]:
    """VOLREV-1: ZN decides; ZF, ZB, UB replicate."""
    out: dict[str, Any] = {
        "card": "I3 VOLREV-1",
        "rule": {
            "clock": "15-minute bar closes 09:00-14:30 New York",
            "move": "|15m return| > 1.5 sd (same clock, prior 20 sessions)",
            "fade": "relative volume < 0.8",
            "follow": "relative volume > 2.0",
            "hold_min": I3_HOLD,
            "one_position_at_a_time": True,
        },
    }
    pvals: dict[str, float] = {}
    for name in ("ZN", "ZF", "ZB", "UB"):
        r = roots[name]
        blk = blocked(r.grid.sessions, events, after=EVENT_TEN, inclusive=False)
        sig = i3_signals(r.grid, blk)
        s, c, side, tag = i3_candidates(sig)
        tr = run_trades(r, (s, c, side), I3_HOLD, tag=tag)
        days = eligible_days(r.grid, 9 * 60, 15 * 60, first_defined(sig.sd))
        st = stats(tr, r.rt, r.grid.sessions, days)
        rl = rules(st)
        key = name.lower()
        res: dict[str, Any] = {
            "H1" if name == "ZN" else "replication": st,
            "rules": rl,
            "candidates": len(s),
        }
        cid = f"VOLREV-1/{'H1' if name == 'ZN' else 'R'}/{key}"
        log.add_block(cid, st, rl)
        for leg, lab in ((FADE, "fade"), (FOLLOW, "follow")):
            sub = subset(tr, tr.tag == leg)
            sl = stats(sub, r.rt, r.grid.sessions, days)
            res[f"leg_{lab}"] = sl
            res[f"leg_{lab}_rules"] = rules(sl)
            lid = f"VOLREV-1/{'H1' if name == 'ZN' else 'R'}-{lab}/{key}"
            log.add_block(lid, sl, rules(sl))
            pvals[lid] = p_two_sided(sl["net_t_daily"])
            res[f"impulse_{lab}"] = impulse(r.grid, sub, r.duration, -30, 60)
        if name != "ZN":
            pvals[cid] = p_two_sided(st["net_t_daily"])
        late = run_trades(r, (s, c, side), I3_HOLD, delay=2, tag=tag)
        res["entry_one_minute_later"] = stats(late, r.rt, r.grid.sessions, days)
        log.add_block(f"VOLREV-1/X-late/{key}", res["entry_one_minute_later"], None)
        res["volume_bucket_continuation"] = i3_bucket_diag(r.grid, sig, r.duration)
        out[name] = res
    out["holm_secondaries"] = holm(pvals)
    return out


def card_i4(root: Root, events: Mapping[date, list[int]], log: Trials) -> dict[str, Any]:
    """GAMMA-2: the reversal rule on top- versus bottom-tercile gamma days (ZN)."""
    g, cover = chain_gamma()
    grid = root.grid
    raw, age = gamma_by_session(g, grid.sessions)
    gt, ter, full = gamma_terciles(raw)
    blk = blocked(grid.sessions, events, after=EVENT_TEN, inclusive=False)
    s, c, side = i4_candidates(grid, blk)
    tr = run_trades(root, (s, c, side), I4_HOLD)
    first = first_defined(np.where(ter >= 0, 1.0, np.nan))
    base_days = eligible_days(grid, I4_LO, 15 * 60, first)
    t_ter = ter[tr.session]
    out: dict[str, Any] = {
        "card": "I4 GAMMA-2",
        "gamma_coverage": cover,
        "rule": {
            "clock": "every minute close 09:00-14:30",
            "move": "|5m return| > 1.5 sd (pooled prior 20 sessions)",
            "hold_min": I4_HOLD,
            "tercile": "G_t vs the prior 250 sessions' G "
            "(1/3, 2/3 quantiles); G_t = near-money dollar gamma / rolling 60-session median",
        },
    }
    out["chain_age_days"] = {
        str(k): int(v) for k, v in zip(*np.unique(age[age >= 0], return_counts=True), strict=True)
    }
    out["sessions_with_G"] = int(np.isfinite(gt).sum())
    out["G_quantiles"] = {q: float(np.nanquantile(gt, float(q))) for q in ("0.1", "0.5", "0.9")}
    pvals: dict[str, float] = {}
    labels = {2: "top", 1: "middle", 0: "bottom"}
    for k, lab in labels.items():
        days = base_days[ter[base_days] == k]
        sub = subset(tr, t_ter == k)
        st = stats(sub, root.rt, grid.sessions, days)
        rl = rules(st)
        cid = f"GAMMA-2/{'H1' if k == 2 else 'C'}/{lab}"
        log.add_block(cid, st, rl)
        out[lab] = {"stats": st, "rules": rl}
        if k != 2:
            pvals[cid] = p_two_sided(st["net_t_daily"])
        out[lab]["impulse"] = impulse(grid, sub, root.duration, -15, 30)
    all_days = base_days[ter[base_days] >= 0]
    sub_all = subset(tr, t_ter >= 0)
    out["all_days"] = {"stats": stats(sub_all, root.rt, grid.sessions, all_days)}
    log.add_block("GAMMA-2/C/all", out["all_days"]["stats"], None)
    t_diff = top_minus_bottom(tr, t_ter, out, log)
    pvals["GAMMA-2/I/top-minus-bottom"] = p_two_sided(t_diff)
    # full-sample terciles (look-ahead in the cut-offs only; a reading, not the decision)
    ft = full[tr.session]
    for k, lab in ((2, "top"), (0, "bottom")):
        days = base_days[full[base_days] == k]
        st = stats(subset(tr, ft == k), root.rt, grid.sessions, days)
        out[f"{lab}_full_sample_terciles"] = st
        log.add_block(f"GAMMA-2/S-fullterc/{lab}", st, None)
    late = run_trades(root, (s, c, side), I4_HOLD, delay=2)
    lt = ter[late.session]
    out["top_entry_one_minute_later"] = stats(
        subset(late, lt == 2), root.rt, grid.sessions, base_days[ter[base_days] == 2]
    )
    log.add_block("GAMMA-2/X-late/top", out["top_entry_one_minute_later"], None)
    out["gross_by_G_quintile"] = gross_by_g(tr, gt)
    out["holm_secondaries"] = holm(pvals)
    return out


def gross_by_g(tr: Trades, gt: FloatArray) -> list[dict[str, Any]]:
    """Gross per trade by G quintile (all days with G): the dose-response reading."""
    gq = gt[tr.session]
    fin = np.isfinite(gq)
    edges = np.nanquantile(gt, [0.0, 0.2, 0.4, 0.6, 0.8, 1.0])
    dose = []
    for a, b in pairwise(edges):
        m = fin & (gq >= a) & (gq <= b)
        dose.append(
            {
                "G_lo": float(a),
                "G_hi": float(b),
                "n": int(m.sum()),
                "gross_bp": _mean(tr.gross_bp[m]),
                "gross_t": nw_t(tr.gross_bp[m]),
            }
        )
    return dose


def top_minus_bottom(tr: Trades, t_ter: IntArray, out: dict[str, Any], log: Trials) -> float:
    """Top- minus bottom-tercile gross per trade and its NW t (rows in session order)."""
    top, bot = subset(tr, t_ter == 2), subset(tr, t_ter == 0)
    diff = _mean(top.gross_bp) - _mean(bot.gross_bp)
    pooled = np.concatenate([top.gross_bp, bot.gross_bp])
    dummy = np.concatenate([np.ones(len(top.gross_bp)), np.zeros(len(bot.gross_bp))])
    order = np.argsort(np.concatenate([top.session, bot.session]), kind="stable")
    t_diff = hac_slope_t(pooled[order], dummy[order])
    out["top_minus_bottom_gross_bp"] = {"diff": diff, "nw_t": t_diff}
    log.add("GAMMA-2/I/top-minus-bottom", "gross_diff_bp_per_trade", diff, "bp", n=len(pooled))
    log.add("GAMMA-2/I/top-minus-bottom", "gross_diff_nw_t", t_diff, "t", n=len(pooled))
    return t_diff


def hac_slope_t(y: FloatArray, d: FloatArray, lag: int = NW_LAG) -> float:
    """Newey-West t of the slope of y on [1, d] (difference of means), rows in time order."""
    if len(y) < 4 or d.min() == d.max():
        return math.nan
    x = np.column_stack([np.ones(len(y)), d])
    xtx_inv = np.linalg.inv(x.T @ x)
    beta = xtx_inv @ (x.T @ y)
    u = y - x @ beta
    g = x * u[:, None]
    s = g.T @ g
    for k in range(1, lag + 1):
        gk = g[k:].T @ g[:-k]
        s += (1.0 - k / (lag + 1)) * (gk + gk.T)
    v = xtx_inv @ s @ xtx_inv
    return float(beta[1] / math.sqrt(v[1, 1]))


def card_i5(
    roots: Mapping[str, Root], reds: Sequence[Grid], events: Mapping[date, list[int]], log: Trials
) -> dict[str, Any]:
    """STIRLEAD-1: ZF decides; ZT and ZN reported."""
    out: dict[str, Any] = {
        "card": "I5 STIRLEAD-1",
        "rule": {
            "clock": "every minute close 08:00-14:55",
            "trigger": "|reds 1m change| > 2 sd (pooled prior 20 sessions)",
            "lag": "target change x sign(beta x reds) < 0.5 |beta x reds|",
            "beta": "OLS of the target's 1m yield change on the reds' 1m change, prior 60 sessions",
            "hold_min": I5_HOLD,
        },
    }
    pvals: dict[str, float] = {}
    for name in ("ZF", "ZT", "ZN"):
        r = roots[name]
        rd = [align(x, r.grid.sessions) for x in reds]
        red_ch = reds_change(rd)
        tgt = yield_change(r.grid, r.duration)
        blk = blocked(r.grid.sessions, events, after=EVENT_THREE, inclusive=True)
        sig = i5_signals(red_ch, tgt, blk)
        cand = i5_candidates(sig)
        tr = run_trades(r, cand, I5_HOLD)
        first = max(first_defined(sig.sd), first_defined(sig.beta))
        days = eligible_days(r.grid, I5_LO, 15 * 60, first)
        st = stats(tr, r.rt, r.grid.sessions, days)
        rl = rules(st)
        cid = f"STIRLEAD-1/{'H1' if name == 'ZF' else 'R'}/{name.lower()}"
        log.add_block(cid, st, rl)
        if name != "ZF":
            pvals[cid] = p_two_sided(st["net_t_daily"])
        late = run_trades(r, cand, I5_HOLD, delay=2)
        res: dict[str, Any] = {"stats": st, "rules": rl, "candidates": len(cand[0])}
        res["entry_one_minute_later"] = stats(late, r.rt, r.grid.sessions, days)
        log.add_block(f"STIRLEAD-1/X-late/{name.lower()}", res["entry_one_minute_later"], None)
        res["impulse"] = impulse(r.grid, tr, r.duration, -10, 20)
        b = sig.beta[np.isfinite(sig.beta)]
        res["beta_quantiles"] = {q: float(np.quantile(b, float(q))) for q in ("0.1", "0.5", "0.9")}
        res["reds_session_coverage"] = float(np.isfinite(red_ch[:, col(12 * 60)]).mean())
        res["catch_up_regression"] = catch_up(sig, r.grid, r.duration)
        out[name] = res
    out["holm_secondaries"] = holm(pvals)
    return out


def catch_up(sig: I5Signals, grid: Grid, duration: float) -> dict[str, float]:
    """Slope of the target's next-10-minute yield change (fill to exit) on the minute's gap.

    gap = beta x reds - target change (bp), at every decision minute with a defined beta and a
    reds move beyond 2 sd (no lag filter, no position limit). Slope 1 = full catch-up.
    """
    cs = np.arange(col(I5_LO), col(I5_HI) + 1)
    gap = sig.beta[:, None] * sig.reds - sig.target
    big = (np.abs(sig.reds) > I5_Z * sig.sd[:, None]) & ~sig.blocked
    s, k = np.nonzero(big & np.isfinite(gap))
    c = cs[k]
    p1 = grid.price[s, c + 1]
    p2 = grid.price[s, np.minimum(c + 1 + I5_HOLD, col(FLAT_AT))]
    fwd = -(p2 / p1 - 1.0) * 1e4 / duration
    x = gap[s, k]
    ok = np.isfinite(fwd) & np.isfinite(x)
    x, y = x[ok], fwd[ok]
    if len(x) < 10:
        return {"n": len(x)}
    xc = x - x.mean()
    slope = float(xc @ (y - y.mean()) / (xc @ xc))
    order = np.argsort(s[ok], kind="stable")
    return {
        "n": len(x),
        "slope": slope,
        "nw_t": hac_slope_t(y[order], x[order]),
        "mean_abs_gap_bp": float(np.abs(x).mean()),
    }


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def main() -> int:
    """Run the three cards and write ``results.json`` and ``trials.jsonl``."""
    costs = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    roots: dict[str, Root] = {}
    for name in ("ZN", "ZF", "ZB", "UB", "ZT"):
        g = load_front(name)
        roots[name] = Root(
            name=name,
            grid=g,
            rt=costs[name].round_trip_bp(DECISION_K),
            ticks=tick_by_year(g),
            duration=DURATION[name],
        )
    events = load_events()
    log = Trials(code_hash())
    res: dict[str, Any] = {
        "batch": "research/signals/L0/batch_2026-12-07_intraday.md",
        "run_id": RUN_ID,
        "sample": "development 2010-06-07..2018-12-31",
        "cost_id": COST_ID,
        "decision_size": "USD 3k DV01 per order",
        "notes": [
            "No 10:00 release calendar in the extract: 10:00-10:10 excluded every session.",
            "Auction windows use every coupon auction close in the calendar (13:00 and the few "
            "11:30 closes).",
            "Event calendar holds BLS 08:30 releases only (no Census/BEA 08:30, no jobless "
            "claims).",
            "ZT duration proxy 1.9 (engine.py has none for ZT).",
        ],
        "ticks_by_root": {k: sorted(set(v.ticks.values())) for k, v in roots.items()},
    }
    res["VOLREV-1"] = card_i3(roots, events, log)
    res["GAMMA-2"] = card_i4(roots["ZN"], events, log)
    reds = load_reds(roots["ZF"].grid.sessions)
    res["STIRLEAD-1"] = card_i5(roots, reds, events, log)
    (OUT / "results.json").write_text(json.dumps(clean(res), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as fh:
        for row in log.rows:
            fh.write(json.dumps(row) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
