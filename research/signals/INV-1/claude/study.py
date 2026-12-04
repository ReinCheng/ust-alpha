#!/usr/bin/env python3
"""INV-1 study (Claude, round 1): dealer inventory compensation after coupon settlement (ZN).

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/INV-1/claude/study.py

Reads only ``ustalpha.studies.inv1`` (the CARRY-1 extract; nothing from 2023-01-01 on),
``configs/calendars/treasury_auctions_notes_bonds.csv`` and ``configs/calendars/fomc_dates.csv``.
Implements ``research/signals/INV-1/README.md`` (sections 1-7):

1. Marks (``PROCESS.md`` 2b, C1): per root, session and contract, the close of the last 1-minute
   bar starting 14:00-14:59 New York on the session's own date (normally the 14:59 bar). Grid = the
   sessions whose front contract has a mark. The return of grid session d is measured in d's front
   from the previous grid mark to d's mark, ``1e4 (P_d / P_prev - 1) / D`` yield bp per unit long
   DV01, so positions roll at 15:00 on the session before the front switches and no return spans
   two contracts. A hold's return is the sum of the grid returns inside it.
2. Clusters: fixed-coupon nominal notes and bonds (no TIPS, no FRNs) grouped by ``issue_date`` s;
   an auction belongs to s only if its ``auction_date`` is before s. Universe s >= 2010-06-07.
   Inventory I_s = sum of ``primary_dealer_accepted`` x D_tenor / 6.3 (tenor by
   ``original_security_term``). Size w = min(I_s / median(I of earlier clusters), 1.5) / 1.5,
   with at least 24 earlier clusters.
3. Entry: the 15:00 mark of s (or the last marked session before s). Exit: five marked sessions
   later, or earlier at the mark of the last marked session before the month's third-to-last
   trading session (the start of EOM-1's window); holds under two sessions are not traded; a
   cluster whose entry falls inside an open hold is skipped. Every outcome is listed.
4. Costs: two ``desk-v1`` orders per hold at USD 3k DV01 scaled by w; stress ``tick-v1``.
5. Statistics per hold (NW, lag max(floor(4 (T/100)^(2/9)), 2)), development and validation
   separately; placebo benchmark; six development-only secondary tests with Holm; deflated
   Sharpe; kill criteria; a causality self-check.

Writes ``results.json``, ``holds.csv`` and ``trials.jsonl`` next to this file. Never writes the
desk-cost parameters, a result at another order size or any raw price.
"""

import bisect
import datetime as dt
import hashlib
import itertools
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import inv1

HERE: Final = Path(__file__).resolve().parent
REPO: Final = HERE.parents[3]
NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}  # pre-registered proxies
FACE: Final = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "ZB": 100_000}  # USD per contract
TENOR_D: Final = {"2-Year": 1.9, "3-Year": 2.8, "5-Year": 4.6, "7-Year": 6.3, "10-Year": 8.5,
                  "20-Year": 14.5, "30-Year": 19.0}  # fmt: skip
TENOR_ROOT: Final = {"2-Year": "ZT", "3-Year": "ZT", "5-Year": "ZF", "7-Year": "ZN",
                     "10-Year": "ZN", "20-Year": "ZB", "30-Year": "ZB"}  # fmt: skip
ZN_D: Final = 6.3
SIZE_K: Final = 3.0  # USD k DV01 per order: the only order size whose desk results are written
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
MARK_FIRST: Final = 14 * 60
MARK_LAST: Final = 14 * 60 + 59  # the bar starting 14:59 completes at 15:00
TRADING_MIN_BARS: Final = 300
TRADING_LAST_MINUTE: Final = 13 * 60
HOLD: Final = 5
HOLD_S3: Final = 3
MIN_HOLD: Final = 2
WARMUP: Final = 24
W_CAP: Final = 1.5
UNIVERSE_START: Final = dt.date(2010, 6, 7)
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
EXTRACT_END: Final = dt.date(2023, 1, 1)  # every bar from here on is physically absent
FOMC_KINDS: Final = ("statement", "unscheduled_statement")
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"
SEED: Final = 20261204
AUCTIONS_CSV: Final = REPO / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv"
FOMC_CSV: Final = REPO / "configs" / "calendars" / "fomc_dates.csv"
SECONDARY: Final = ("S1", "S2", "S3", "S4", "S5", "S6")
CANDIDATE: Final = {
    "H1": "INV-1/H1/base",
    "S1": "INV-1/S1/totalaccepted",
    "S2": "INV-1/S2/tenormatched",
    "S3": "INV-1/S3/hold3",
    "S4": "INV-1/S4/midmonth",
    "S5": "INV-1/S5/monthend",
    "S6": "INV-1/S6/exfomc",
    "B": "INV-1/B/placebo",
}
NOTE: Final = {
    "H1": "long ZN at w x 3k DV01, settlement 15:00 mark to +5 marked sessions or EOM-1 cutoff",
    "S1": "H1 with total_accepted instead of primary_dealer_accepted in I_s",
    "S2": "H1 legs in each auction's own root (ZT/ZF/ZN/ZB), DV01 share of I_s, total w x 3k",
    "S3": "H1 with a three-session hold",
    "S4": "H1 rule on mid-month clusters only (s on the 10th-20th)",
    "S5": "H1 rule on month-end clusters only (s on/after the 25th or on the 1st-2nd)",
    "S6": "H1 holds that contain no FOMC statement (scheduled or unscheduled)",
    "B": "placebo, not a test: Wednesday five-session long ZN, size 1, non-settlement weeks",
}
STATUS_TRADED: Final = "traded"
STATUS_WARMUP: Final = "warm-up (fewer than 24 earlier clusters)"
STATUS_OVERLAP: Final = "skipped: entry inside an open INV-1 hold"
STATUS_SHORT: Final = "too short: hold under two sessions (EOM-1 cutoff)"
STATUS_INSIDE: Final = "too short: entry inside EOM-1's window"


# ----------------------------------------------------------------------------------------- data
@dataclass(frozen=True, slots=True, kw_only=True)
class MarkBars:
    """One root's own-date 14:00-14:59 New York bars (the only bars any rule reads)."""

    root: str
    frame: pd.DataFrame  # session, symbol, instrument_id, close, ts (naive UTC), minute
    fronts: pd.Series  # session -> front symbol (``is_front``; no prices)


def prepare_bars(root: str) -> MarkBars:
    """Read ``root``'s 1-minute bars and keep the own-date 14:00-14:59 bars."""
    raw = inv1.bars_1m(root)
    if (raw["ts"] >= pd.Timestamp(EXTRACT_END, tz="UTC")).any():
        msg = f"{root}: bars on or after {EXTRACT_END} exist; the holdout must be absent"
        raise AssertionError(msg)
    ny = raw["ts"].dt.tz_convert(NY)
    minute = (ny.dt.hour * 60 + ny.dt.minute).to_numpy()
    same_day = ny.dt.date.to_numpy() == raw["session_date"].to_numpy()
    keep = same_day & (minute >= MARK_FIRST) & (minute <= MARK_LAST)
    f = raw.loc[raw["is_front"], ["session_date", "symbol"]].drop_duplicates()
    if f["session_date"].duplicated().any():
        msg = f"{root}: more than one front contract in a session"
        raise ValueError(msg)
    frame = pd.DataFrame(
        {
            "session": raw["session_date"].to_numpy()[keep],
            "symbol": raw["symbol"].to_numpy()[keep],
            "instrument_id": raw["instrument_id"].to_numpy()[keep].astype(np.int64),
            "close": raw["close"].to_numpy(dtype=float)[keep],
            "ts": raw["ts"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy()[keep],
            "minute": minute[keep],
        }
    )
    if not frame["ts"].is_monotonic_increasing:
        msg = f"{root}: bars are not sorted by time"
        raise ValueError(msg)
    fronts = f.set_index("session_date")["symbol"].sort_index()
    return MarkBars(root=root, frame=frame, fronts=fronts)


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """Marked sessions of one root with single-contract returns (yield bp per unit long DV01)."""

    root: str
    dates: list[dt.date]  # grid sessions (front has a 15:00 mark)
    index: dict[dt.date, int]
    front: list[str]  # front contract of each grid session (held over (previous, this])
    ret_bp: np.ndarray  # return into grid session i; NaN at 0 or if the front lacks a prior mark
    minute: list[int]  # mark minute of each grid session's front
    close: dict[tuple[dt.date, str], float]  # internal: never written
    iid: dict[tuple[dt.date, str], int]


def build_grid(mb: MarkBars, sessions: Sequence[dt.date]) -> Grid:
    """Grid, marks and single-contract returns of one root."""
    mk = mb.frame.groupby(["session", "symbol"], sort=True)[
        ["close", "instrument_id", "minute"]
    ].last()
    close = {(k[0], k[1]): float(v) for k, v in zip(mk.index, mk["close"], strict=True)}
    iid = {(k[0], k[1]): int(v) for k, v in zip(mk.index, mk["instrument_id"], strict=True)}
    mins = {(k[0], k[1]): int(v) for k, v in zip(mk.index, mk["minute"], strict=True)}
    front_of = mb.fronts.to_dict()
    dates: list[dt.date] = []
    fronts: list[str] = []
    minute: list[int] = []
    for d in sessions:
        f = front_of.get(d)
        if f is not None and (d, f) in close:
            dates.append(d)
            fronts.append(str(f))
            minute.append(mins[d, f])
    ret = np.full(len(dates), np.nan)
    dur = DURATION[mb.root]
    for i in range(1, len(dates)):
        p, d, f = dates[i - 1], dates[i], fronts[i]
        if (p, f) in close:
            if iid[p, f] != iid[d, f]:
                msg = f"{mb.root} {d}: marks of {f} carry different instrument ids"
                raise AssertionError(msg)
            ret[i] = 1e4 * (close[d, f] / close[p, f] - 1) / dur
    return Grid(
        root=mb.root,
        dates=dates,
        index={d: i for i, d in enumerate(dates)},
        front=fronts,
        ret_bp=ret,
        minute=minute,
        close=close,
        iid=iid,
    )


type TickBook = Mapping[tuple[int, str], list[tuple[dt.date, dt.date, float]]]


def load_ticks(ids: set[int]) -> TickBook:
    """Minimum price increment (points) per (instrument id, symbol) with its definition dates."""
    table = pq.read_table(
        inv1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"],
        filters=[("instrument_id", "in", sorted(ids))],
    ).to_pandas()
    book: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]] = {}
    for row in table.itertuples(index=False):
        key = (int(row.instrument_id), str(row.raw_symbol))
        span = (pd.Timestamp(row.first_seen).date(), pd.Timestamp(row.last_seen).date())
        book.setdefault(key, []).append((*span, float(row.min_price_increment)))
    return book


def tick_of(book: TickBook, iid: int, symbol: str, day: dt.date) -> float:
    """Tick of contract ``symbol`` (id ``iid``) on ``day`` (looked up by id, symbol and date)."""
    rows = book.get((iid, symbol))
    if not rows:
        msg = f"no instrument definition for {symbol} ({iid})"
        raise KeyError(msg)

    def gap(r: tuple[dt.date, dt.date, float]) -> int:
        return max((r[0] - day).days, (day - r[1]).days, 0)

    best = min(rows, key=gap)
    if gap(best) > 400:
        msg = f"{symbol} ({iid}): no definition within 400 days of {day}"
        raise KeyError(msg)
    return float(best[2])


# ------------------------------------------------------------------------------------ calendars
@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Sessions, trading days, EOM-1 cutoffs and windows, FOMC statement dates."""

    sessions: list[dt.date]
    trading_days: list[dt.date]
    month_end: list[dt.date]  # E_m, sorted
    cutoff: list[dt.date]  # C_m: last ZN-marked session before E_m's third-to-last trading day
    eom_window_days: frozenset[dt.date]  # sessions d with C_m < d <= E_m
    fomc: list[dt.date]


def load_calendars(zn: Grid) -> Calendars:
    """Trading days (EOM-1 amendment 1), EOM-1 cutoffs from the ZN grid, FOMC statements."""
    s = inv1.sessions()
    sessions = sorted(s["session_date"].tolist())
    last = s["last_bar_ny"]
    own = last.dt.date.to_numpy() == s["session_date"].to_numpy()
    last_min = (last.dt.hour * 60 + last.dt.minute).to_numpy()
    ok = (s["n_bars"].to_numpy() > TRADING_MIN_BARS) & own & (last_min >= TRADING_LAST_MINUTE)
    trading = sorted(s.loc[ok, "session_date"].tolist())
    by_month: dict[tuple[int, int], list[dt.date]] = {}
    for d in trading:
        by_month.setdefault((d.year, d.month), []).append(d)
    month_end, cutoff = [], []
    window: set[dt.date] = set()
    for days in by_month.values():
        if len(days) < 3:
            msg = f"month {days[0]:%Y-%m} has fewer than three trading days in the extract"
            raise AssertionError(msg)
        e, t3 = days[-1], days[-3]
        j = bisect.bisect_left(zn.dates, t3) - 1
        if j < 0:
            continue
        c = zn.dates[j]
        month_end.append(e)
        cutoff.append(c)
        window.update(d for d in sessions if c < d <= e)
    f = pd.read_csv(FOMC_CSV)
    fomc = sorted(pd.to_datetime(f.loc[f["kind"].isin(FOMC_KINDS), "date"]).dt.date.tolist())
    return Calendars(
        sessions=sessions,
        trading_days=trading,
        month_end=month_end,
        cutoff=cutoff,
        eom_window_days=frozenset(window),
        fomc=fomc,
    )


def window_of(d: dt.date) -> str | None:
    """Window of a settlement (or placebo) date; None outside both."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def cluster_type(s: dt.date) -> str:
    """mid-month (10th-20th), month-end (on/after the 25th or the 1st-2nd) or other."""
    if 10 <= s.day <= 20:
        return "mid-month"
    if s.day >= 25 or s.day <= 2:
        return "month-end"
    return "other"


# ------------------------------------------------------------------------------------- clusters
def load_auctions() -> pd.DataFrame:
    """Fixed-coupon nominal note and bond auctions (TIPS and FRNs out)."""
    a = pd.read_csv(AUCTIONS_CSV)
    a = a.loc[(a["inflation_index_security"] == "No") & (a["floating_rate"] == "No")]
    # Settlements from 2023 on are holdout clusters (not run at L1) and cannot affect any scored
    # decision (sizes use earlier clusters only); the newest rows carry "Yes" placeholders.
    a = a.loc[pd.to_datetime(a["issue_date"]).dt.date < EXTRACT_END]
    out = pd.DataFrame(
        {
            "auction_date": pd.to_datetime(a["auction_date"]).dt.date,
            "issue_date": pd.to_datetime(a["issue_date"]).dt.date,
            "term": a["original_security_term"].astype(str),
            "security_term": a["security_term"].astype(str),
            "pd_usd": a["primary_dealer_accepted"].astype(float),
            "total_usd": a["total_accepted"].astype(float),
        }
    ).reset_index(drop=True)
    unknown = set(out["term"]) - set(TENOR_D)
    if unknown:
        msg = f"unknown original_security_term values {sorted(unknown)}"
        raise ValueError(msg)
    if out[["pd_usd", "total_usd"]].isna().any().any():
        msg = "missing allotment in a fixed-coupon auction row"
        raise ValueError(msg)
    return out


def build_clusters(auctions: pd.DataFrame) -> pd.DataFrame:
    """One row per settlement date s >= 2010-06-07 with I_s (PD and total) and leg shares.

    Only auctions with ``auction_date`` before s belong to s (rule 3); an issue date with no such
    auction is no cluster. I is in USD of ZN-duration equivalents.
    """
    a = auctions.loc[
        (auctions["auction_date"] < auctions["issue_date"])
        & (auctions["issue_date"] >= UNIVERSE_START)
    ]
    d = a["term"].map(TENOR_D).to_numpy(dtype=float)
    a = a.assign(
        inv_pd=a["pd_usd"].to_numpy() * d / ZN_D,
        inv_total=a["total_usd"].to_numpy() * d / ZN_D,
        root=a["term"].map(TENOR_ROOT),
    )
    rows = []
    for s, g in a.groupby("issue_date", sort=True):
        legs = g.groupby("root")["inv_pd"].sum()
        rows.append(
            {
                "s": s,
                "n_auctions": len(g),
                "terms": "+".join(sorted(g["term"])),
                "I_pd": float(g["inv_pd"].sum()),
                "I_total": float(g["inv_total"].sum()),
                "shares": {str(r): float(v) / float(legs.sum()) for r, v in legs.items()},
            }
        )
    out = pd.DataFrame(rows)
    out["type"] = [cluster_type(s) for s in out["s"]]
    out["window"] = [window_of(s) for s in out["s"]]
    return out


def expanding_size(inv: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """W = min(I / median(I of strictly earlier clusters), 1.5) / 1.5; NaN under 24 earlier."""
    w = np.full(len(inv), np.nan)
    med = np.full(len(inv), np.nan)
    for i in range(WARMUP, len(inv)):
        m = float(np.median(inv[:i]))
        med[i] = m
        w[i] = min(inv[i] / m, W_CAP) / W_CAP
    return w, med


# ---------------------------------------------------------------------------------------- holds
@dataclass(frozen=True, slots=True, kw_only=True)
class Plan:
    """Decisions of one rule (no prices): one row per candidate entry."""

    name: str
    rows: pd.DataFrame  # key date, window, type, status, entry, exit, sessions, w, ...


def exit_index(e: int, cal: Calendars, zn: Grid, hold: int) -> tuple[int | None, str]:
    """Exit grid index for an entry at grid index ``e`` and its status (no prices read)."""
    ed = zn.dates[e]
    m = bisect.bisect_right(cal.month_end, ed)
    if m >= len(cal.month_end):
        return None, "data drop: no EOM-1 cutoff after the entry in the extract"
    cut = zn.index[cal.cutoff[m]]
    if e > cut:
        return None, STATUS_INSIDE
    x = min(e + hold, cut)  # cut is a grid index, so x is inside the extract
    if x - e < MIN_HOLD:
        return x, STATUS_SHORT
    return x, "ok"


def entry_index(s: dt.date, zn: Grid) -> int | None:
    """Grid index of the 15:00 mark of s, or of the last marked session before s."""
    j = bisect.bisect_right(zn.dates, s) - 1
    return j if j >= 0 else None


def plan_holds(
    name: str,
    keys: Sequence[dt.date],
    sizes: Sequence[float],
    extra: Mapping[str, Sequence[object]],
    *,
    cal: Calendars,
    zn: Grid,
    hold: int,
    eligible: Sequence[bool] | None = None,
) -> Plan:
    """Apply entry, exit, minimum-length and overlap rules in date order (prices never read).

    ``sizes`` is NaN in warm-up. ``eligible`` restricts which keys may trade (S4/S5); ineligible
    keys are not listed. Overlap is judged against this rule's own traded holds.
    """
    rows: list[dict[str, object]] = []
    open_until = -1
    for k, key in enumerate(keys):
        if eligible is not None and not eligible[k]:
            continue
        row: dict[str, object] = {"key": key, **{c: v[k] for c, v in extra.items()}}
        row |= {"w": sizes[k], "entry": None, "exit": None, "sessions": 0}
        e = entry_index(key, zn)
        if not math.isfinite(float(sizes[k])):
            status = STATUS_WARMUP
        elif e is None:
            status = "data drop: no marked session at or before s in the extract"
        elif e < open_until:
            status = STATUS_OVERLAP
            row["entry"] = zn.dates[e]
        else:
            x, st = exit_index(e, cal, zn, hold)
            row["entry"] = zn.dates[e]
            if x is not None:
                row["exit"] = zn.dates[x]
                row["sessions"] = x - e
            status = STATUS_TRADED if st == "ok" else st
            if status == STATUS_TRADED and x is not None:
                open_until = x
        row["status"] = status
        rows.append(row)
    return Plan(name=name, rows=pd.DataFrame(rows))


def placebo_keys(cal: Calendars, settle: set[dt.date], zn: Grid) -> list[dt.date]:
    """Wednesdays of calendar weeks with no coupon settlement and no EOM-1 window session."""
    first, last = cal.sessions[0], cal.sessions[-1]
    monday = first - dt.timedelta(days=first.weekday())
    out = []
    while monday <= last:
        week = {monday + dt.timedelta(days=i) for i in range(7)}
        wed = monday + dt.timedelta(days=2)
        if not (week & settle) and not (week & cal.eom_window_days) and window_of(wed):
            j = bisect.bisect_left(zn.dates, wed)
            if j < len(zn.dates):
                out.append(wed)
        monday += dt.timedelta(days=7)
    return out


def placebo_plan(cal: Calendars, settle: set[dt.date], zn: Grid) -> Plan:
    """Placebo holds: entry at the Wednesday mark (or the next marked session), size 1."""
    keys = placebo_keys(cal, settle, zn)
    rows: list[dict[str, object]] = []
    open_until = -1
    for wed in keys:
        e = bisect.bisect_left(zn.dates, wed)
        row: dict[str, object] = {"key": wed, "window": window_of(wed), "type": "placebo"}
        row |= {"w": 1.0, "entry": zn.dates[e], "exit": None, "sessions": 0}
        if e < open_until:
            row["status"] = STATUS_OVERLAP
        else:
            x, st = exit_index(e, cal, zn, HOLD)
            if x is not None:
                row["exit"] = zn.dates[x]
                row["sessions"] = x - e
            row["status"] = STATUS_TRADED if st == "ok" else st
            if row["status"] == STATUS_TRADED and x is not None:
                open_until = x
        rows.append(row)
    return Plan(name="B", rows=pd.DataFrame(rows))


# -------------------------------------------------------------------------------------- returns
@dataclass(frozen=True, slots=True, kw_only=True)
class Pricing:
    """Grids, desk costs at the decision size (never written) and the tick book."""

    grids: dict[str, Grid]
    cost3k: dict[str, float] = field(repr=False)
    ticks: TickBook = field(repr=False)


def leg_return(g: Grid, entry: dt.date, exit_: dt.date) -> tuple[float, int, str]:
    """Sum of grid returns in (entry, exit], contract rolls inside, and the entry contract."""
    if entry not in g.index or exit_ not in g.index:
        return math.nan, 0, ""
    i, j = g.index[entry], g.index[exit_]
    r = g.ret_bp[i + 1 : j + 1]
    if len(r) == 0 or not np.isfinite(r).all():
        return math.nan, 0, ""
    held = g.front[i + 1 : j + 1]
    rolls = sum(1 for a, b in itertools.pairwise(held) if a != b)
    return float(r.sum()), rolls, held[0]


def stress_rt_bp(p: Pricing, root: str, entry: dt.date, contract: str) -> float:
    """One tick + USD 2.50 per contract per round trip, bp of yield per unit DV01 at entry."""
    g = p.grids[root]
    px, iid = g.close[entry, contract], g.iid[entry, contract]
    tick = tick_of(p.ticks, iid, contract, entry)
    return 1e4 * (tick / px + STRESS_FEE_USD / (px / 100 * FACE[root])) / DURATION[root]


def score(plan: Plan, p: Pricing, legs: Callable[[pd.Series], Mapping[str, float]]) -> pd.DataFrame:
    """Gross, desk net and stress net (bp per USD 3k DV01 at the held size) of traded holds.

    ``legs`` maps a plan row to {root: share of the hold's DV01}. A traded hold without a return in
    some leg becomes a data drop (status changed and listed).
    """
    rows = plan.rows.copy()
    n = len(rows)
    out = {k: np.full(n, np.nan) for k in ("g_unit", "gross", "net", "net_stress", "net_rolls")}
    rolls = np.zeros(n, dtype=int)
    status = rows["status"].tolist()
    for k in range(n):
        if status[k] != STATUS_TRADED:
            continue
        r = rows.iloc[k]
        w = float(r["w"])
        g_unit = gross = cost = stress = roll_cost = 0.0
        nroll = 0
        for root, share in legs(r).items():
            ret, nr, contract = leg_return(p.grids[root], r["entry"], r["exit"])
            if not math.isfinite(ret):
                status[k] = f"data drop: no {root} return over the hold"
                break
            g_unit += share * ret
            gross += w * share * ret
            cost += w * share * 2 * p.cost3k[root]
            roll_cost += w * share * 2 * p.cost3k[root] * nr
            stress += w * share * stress_rt_bp(p, root, r["entry"], contract)
            nroll += nr
        else:
            out["g_unit"][k] = g_unit
            out["gross"][k] = gross
            out["net"][k] = gross - cost
            out["net_stress"][k] = gross - stress
            out["net_rolls"][k] = gross - cost - roll_cost
            rolls[k] = nroll
    return rows.assign(status=status, rolls=rolls, **out)


# ----------------------------------------------------------------------------------- statistics
def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * float((n / 100) ** (2 / 9))), 2)


def nw_t(x: np.ndarray) -> float:
    """Newey-West (Bartlett) t of the mean, observations in date order; NaN under 10."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    lag = nw_lag(n)
    e = v - v.mean()
    s = float(e @ e) / n
    for j in range(1, lag + 1):
        s += 2 * (1 - j / (lag + 1)) * float(e[j:] @ e[:-j]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def traded(t: pd.DataFrame, w: str | None = None) -> pd.DataFrame:
    """Traded holds of window ``w`` (all windows if None), in date order."""
    x = t.loc[t["status"] == STATUS_TRADED]
    if w is not None:
        x = x.loc[x["window"] == w]
    return x.sort_values("key")


def daily_sharpe(t: pd.DataFrame, zn: Grid, cost3k: float, w: str) -> dict[str, float]:
    """Annualised Sharpe of the daily net P&L (zeros between holds), ZN grid sessions."""
    a, b = WINDOWS[w]
    last_exit = max(t["exit"]) if len(t) else b
    days = [d for d in zn.dates if a <= d <= max(b, last_exit)]
    pos = {d: i for i, d in enumerate(days)}
    pnl = np.zeros(len(days))
    for e, x, wt in zip(t["entry"], t["exit"], t["w"], strict=True):
        i, j = zn.index[e], zn.index[x]
        for k in range(i + 1, j + 1):
            pnl[pos[zn.dates[k]]] += wt * zn.ret_bp[k]
        if e in pos:
            pnl[pos[e]] -= wt * cost3k
        pnl[pos[x]] -= wt * cost3k
    sd = float(pnl.std(ddof=1))
    return {"sharpe_annual_daily_net": float(pnl.mean() / sd * math.sqrt(252)),
            "daily_sessions": len(days)}  # fmt: skip


def concentration(x: np.ndarray, years: np.ndarray, dates: Sequence[dt.date]) -> dict[str, object]:
    """Best and worst hold, mean without each, leave-one-year-out NW t range."""
    i_best, i_worst = int(np.argmax(x)), int(np.argmin(x))
    loyo = {str(y): nw_t(x[years != y]) for y in np.unique(years)}
    return {
        "best_bp": float(x[i_best]),
        "best_date": str(dates[i_best]),
        "worst_bp": float(x[i_worst]),
        "worst_date": str(dates[i_worst]),
        "mean_without_best_bp": float(np.delete(x, i_best).mean()),
        "mean_without_worst_bp": float(np.delete(x, i_worst).mean()),
        "loyo_nw_t_min": float(np.nanmin(list(loyo.values()))),
        "loyo_nw_t_max": float(np.nanmax(list(loyo.values()))),
        "loyo_nw_t": loyo,
    }


def summarize(t: pd.DataFrame, years: float) -> dict[str, object]:
    """Headline statistics of traded holds (bp per USD 3k DV01 at the held size, desk-v1)."""
    net, gross, ns = (t[c].to_numpy(dtype=float) for c in ("net", "gross", "net_stress"))
    yr = np.array([d.year for d in t["key"]])
    m = float(net.mean())
    per_year = len(t) / years
    by_year = {
        str(y): {
            "holds": int((yr == y).sum()),
            "mean_w": float(t["w"].to_numpy()[yr == y].mean()),
            "mean_gross_bp": float(gross[yr == y].mean()),
            "mean_net_bp": float(net[yr == y].mean()),
            "nw_t_net": nw_t(net[yr == y]),
            "hit_rate_net": float((net[yr == y] > 0).mean()),
            "usd_3k": float(net[yr == y].sum()) * USD_PER_BP,
        }
        for y in np.unique(yr)
    }
    return {
        "holds": len(t),
        "holds_by_type": t["type"].value_counts().to_dict(),
        "mean_w": float(t["w"].mean()),
        "mean_sessions": float(t["sessions"].mean()),
        "mean_gross_unit_bp": float(t["g_unit"].mean()),
        "mean_gross_bp": float(gross.mean()),
        "nw_t_gross": nw_t(gross),
        "mean_net_bp": m,
        "nw_t_net": nw_t(net),
        "nw_lag": nw_lag(len(net)),
        "median_net_bp": float(np.median(net)),
        "sd_net_bp": float(net.std(ddof=1)),
        "hit_rate_net": float((net > 0).mean()),
        "mean_net_stress_bp": float(ns.mean()),
        "nw_t_net_stress": nw_t(ns),
        "holds_with_a_roll": int((t["rolls"] > 0).sum()),
        "mean_net_if_rolls_charged_two_orders_bp": float(t["net_rolls"].mean()),
        "usd_per_hold_3k": m * USD_PER_BP,
        "holds_per_year": per_year,
        "usd_per_year_3k": m * USD_PER_BP * per_year,
        **concentration(net, yr, t["key"].tolist()),
        "by_year": by_year,
    }


def accounting(plan_rows: pd.DataFrame, w: str) -> dict[str, object]:
    """Clusters = traded + warm-up + skipped for overlap + too short + listed data drops."""
    e = plan_rows.loc[plan_rows["window"] == w]
    st = e["status"]
    n_tr = int((st == STATUS_TRADED).sum())
    n_wu = int((st == STATUS_WARMUP).sum())
    n_ov = int((st == STATUS_OVERLAP).sum())
    n_sh = int(st.isin([STATUS_SHORT, STATUS_INSIDE]).sum())
    drops = e.loc[st.str.startswith("data drop")]
    if len(e) != n_tr + n_wu + n_ov + n_sh + len(drops):
        msg = f"{w}: a cluster dropped silently"
        raise AssertionError(msg)

    def listed(mask: pd.Series) -> list[dict[str, str]]:
        sub = e.loc[mask]
        return [
            {"s": str(k), "type": str(ty), "status": str(s)}
            for k, ty, s in zip(sub["key"], sub["type"], sub["status"], strict=True)
        ]

    return {
        "clusters": len(e),
        "clusters_by_type": e["type"].value_counts().to_dict(),
        "traded": n_tr,
        "traded_by_type": e.loc[st == STATUS_TRADED, "type"].value_counts().to_dict(),
        "warm_up": n_wu,
        "skipped_overlap": n_ov,
        "too_short": n_sh,
        "data_drops": len(drops),
        "identity": f"{len(e)} = {n_tr} traded + {n_wu} warm-up + {n_ov} overlap + "
        f"{n_sh} too short + {len(drops)} data drops",
        "skipped_overlap_list": listed(st == STATUS_OVERLAP),
        "too_short_list": listed(st.isin([STATUS_SHORT, STATUS_INSIDE])),
        "data_drop_list": listed(st.str.startswith("data drop")),
    }


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values, in input order."""
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i]))
        adj[i] = run
    return adj.tolist()


def deflated_sharpe(x: np.ndarray, trial_srs: Sequence[float]) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014) on per-hold Sharpe across this study's candidates."""
    n, trials = len(x), len(trial_srs)
    sr = float(x.mean() / x.std(ddof=1))
    var = float(np.var(trial_srs, ddof=1))
    emc = 0.5772156649
    sr0 = math.sqrt(var) * (
        (1 - emc) * stats.norm.ppf(1 - 1 / trials) + emc * stats.norm.ppf(1 - 1 / (trials * math.e))
    )
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, 1e-12))
    return {
        "sr_hold": sr,
        "sr0_hold": float(sr0),
        "trials": trials,
        "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den)),
    }


def num(d: Mapping[str, object], key: str) -> float:
    """A numeric field of a statistics dict, as float."""
    v = d[key]
    if not isinstance(v, int | float):
        msg = f"{key} is not numeric"
        raise TypeError(msg)
    return float(v)


# ------------------------------------------------------------------------------------- pipeline
@dataclass(frozen=True, slots=True, kw_only=True)
class Decisions:
    """Everything decided before any return: clusters, sizes and every rule's plan."""

    clusters: pd.DataFrame
    plans: dict[str, Plan]


def decide(auctions: pd.DataFrame, cal: Calendars, zn: Grid) -> Decisions:
    """Clusters, sizes and the plans of H1, S1-S5 and the placebo (S6 filters H1's holds)."""
    cl = build_clusters(auctions)
    w_pd, med_pd = expanding_size(cl["I_pd"].to_numpy())
    w_tot, _ = expanding_size(cl["I_total"].to_numpy())
    cl = cl.assign(w=w_pd, median_prior=med_pd, w_total=w_tot)
    keys = cl["s"].tolist()
    extra = {"window": cl["window"].tolist(), "type": cl["type"].tolist()}
    plans = {
        "H1": plan_holds("H1", keys, w_pd.tolist(), extra, cal=cal, zn=zn, hold=HOLD),
        "S1": plan_holds("S1", keys, w_tot.tolist(), extra, cal=cal, zn=zn, hold=HOLD),
        "S3": plan_holds("S3", keys, w_pd.tolist(), extra, cal=cal, zn=zn, hold=HOLD_S3),
        "S4": plan_holds("S4", keys, w_pd.tolist(), extra, cal=cal, zn=zn, hold=HOLD,
                         eligible=[t == "mid-month" for t in extra["type"]]),
        "S5": plan_holds("S5", keys, w_pd.tolist(), extra, cal=cal, zn=zn, hold=HOLD,
                         eligible=[t == "month-end" for t in extra["type"]]),
    }  # fmt: skip
    settle = set(auctions.loc[auctions["auction_date"] < auctions["issue_date"], "issue_date"])
    plans["B"] = placebo_plan(cal, settle, zn)
    return Decisions(clusters=cl, plans=plans)


def contains_fomc(entry: dt.date, exit_: dt.date, fomc: Sequence[dt.date]) -> bool:
    """True if an FOMC statement date d satisfies entry < d <= exit (statement before 15:00)."""
    i = bisect.bisect_right(fomc, entry)
    return i < len(fomc) and fomc[i] <= exit_


DECISION_COLS: Final = ("key", "window", "type", "status", "entry", "exit", "sessions", "w")


def same_decisions(a: Decisions, b: Decisions, upto: dt.date) -> bool:
    """Clusters, sizes and plans of every rule agree for keys on or before ``upto``."""
    ca = a.clusters.loc[a.clusters["s"] <= upto]
    cb = b.clusters.loc[b.clusters["s"] <= upto]
    cols = ["s", "n_auctions", "terms", "I_pd", "I_total", "w", "w_total", "median_prior"]
    if len(ca) != len(cb) or not ca[cols].reset_index(drop=True).equals(
        cb[cols].reset_index(drop=True)
    ):
        return False
    if [dict(x) for x in ca["shares"]] != [dict(x) for x in cb["shares"]]:
        return False
    for n, pa in a.plans.items():
        ra = pa.rows.loc[pa.rows["key"] <= upto, list(DECISION_COLS)].reset_index(drop=True)
        rb = b.plans[n].rows
        rb = rb.loc[rb["key"] <= upto, list(DECISION_COLS)].reset_index(drop=True)
        if not ra.equals(rb):
            return False
    return True


def mark_utc(day: dt.date, minute: int) -> np.datetime64:
    """``minute`` (minutes after midnight New York) on ``day`` as a naive UTC datetime64."""
    t = dt.datetime.combine(day, dt.time(minute // 60, minute % 60))
    return pd.Timestamp(t, tz=NY).tz_convert("UTC").tz_localize(None).to_datetime64()


def corrupt_bars(
    frames: Mapping[str, MarkBars], cut: np.datetime64, rng: np.random.Generator
) -> dict[str, MarkBars]:
    """Copies whose close is random for every bar starting at or after ``cut``."""
    out = {}
    for r, mb in frames.items():
        after = mb.frame["ts"].to_numpy() >= cut
        close = mb.frame["close"].to_numpy().copy()
        close[after] = rng.uniform(50.0, 200.0, size=int(after.sum()))
        out[r] = MarkBars(root=r, frame=mb.frame.assign(close=close), fronts=mb.fronts)
    return out


def corrupt_auctions(a: pd.DataFrame, s: dt.date, rng: np.random.Generator) -> pd.DataFrame:
    """Rows with auction_date on or after s get random amounts, terms and issue dates."""
    bad = (a["auction_date"] >= s).to_numpy()
    n = int(bad.sum())
    out = a.copy()
    shift = rng.integers(-40, 41, size=n)
    out.loc[bad, "issue_date"] = [s + dt.timedelta(days=int(k)) for k in shift]
    out.loc[bad, "pd_usd"] = rng.uniform(0, 1e11, size=n)
    out.loc[bad, "total_usd"] = rng.uniform(0, 2e11, size=n)
    out.loc[bad, "term"] = rng.choice(sorted(TENOR_D), size=n)
    return out


def causality_check(
    frames: Mapping[str, MarkBars],
    auctions: pd.DataFrame,
    sessions: Sequence[dt.date],
    base: Decisions,
) -> dict[str, object]:
    """Corrupt the future at every scored cluster; the decisions up to it must not change.

    For each cluster s in the windows: every bar's close at or after 15:00 New York on the entry
    session (all four roots) is random, and every auction row with ``auction_date`` on or after s
    gets random amounts, terms and issue dates (some land on or before s). Grids, calendars,
    clusters, sizes and every plan are rebuilt; all decisions with key <= s must be identical.
    Positive controls: changing the dealer allotment of an auction already in cluster s changes
    I_s and w, and corrupting the entry's 14:59 bar changes the hold's gross return.
    """
    rng = np.random.default_rng(SEED)
    h1 = base.plans["H1"].rows
    scored = h1.loc[h1["window"].notna() & h1["entry"].notna()]
    for s, e in zip(scored["key"], scored["entry"], strict=True):
        bars = corrupt_bars(frames, mark_utc(e, 15 * 60), rng)
        zn = build_grid(bars["ZN"], sessions)
        new = decide(corrupt_auctions(auctions, s, rng), load_calendars(zn), zn)
        if not same_decisions(base, new, s):
            msg = f"causality violated: decisions up to {s} changed with the future corrupted"
            raise AssertionError(msg)
    # positive control 1: an allotment inside the cluster moves I_s and w
    tr = h1.loc[h1["status"] == STATUS_TRADED]
    probes = tr.iloc[:: max(len(tr) // 8, 1)]
    for s in probes["key"]:
        a = auctions.copy()
        row = a.index[(a["issue_date"] == s) & (a["auction_date"] < s)][0]
        a.loc[row, "pd_usd"] = a.loc[row, "pd_usd"] * 0.5
        zn = build_grid(frames["ZN"], sessions)
        new = decide(a, load_calendars(zn), zn)
        if same_decisions(base, new, s):
            msg = f"positive control failed at {s}: halving an allotment left the decisions"
            raise AssertionError(msg)
    # positive control 2: corrupting from the entry bar changes the gross return
    zn0 = build_grid(frames["ZN"], sessions)
    for e, x in zip(probes["entry"], probes["exit"], strict=True):
        bars = corrupt_bars(frames, mark_utc(e, MARK_LAST), rng)
        zn1 = build_grid(bars["ZN"], sessions)
        if leg_return(zn0, e, x)[0] == leg_return(zn1, e, x)[0]:
            msg = f"positive control failed at {e}: corrupting the entry bar left the return"
            raise AssertionError(msg)
    return {
        "cutoffs": len(scored),
        "passed": True,
        "corrupted": "close of every ZT/ZF/ZN/ZB bar from 15:00 NY on the entry session; every "
        "auction row with auction_date >= s (amounts, terms, issue dates moved within +-40 days)",
        "compared": "clusters (members, I_s, w, median), and entry, exit, sessions, w and status "
        "of H1, S1, S3, S4, S5 and the placebo for every key <= s",
        "positive_controls": len(probes),
        "positive_control": "halving an in-cluster allotment changes the decisions; corrupting "
        "the 14:59 entry bar changes the gross return: passed",
    }


# ------------------------------------------------------------------------------------ reporting
def years_in(w: str) -> float:
    """Window length in years."""
    a, b = WINDOWS[w]
    return ((b - a).days + 1) / 365.25


def trial_rows(scored: Mapping[str, pd.DataFrame], code: str) -> list[dict[str, object]]:
    """One record per evaluated candidate, window and metric (``trials.jsonl``)."""
    rows: list[dict[str, object]] = []
    for name, t in scored.items():
        wins = ("development", "validation") if name in {"H1", "B"} else ("development",)
        for w in wins:
            x = traded(t, w)["net"].to_numpy()
            for met, value, unit in (
                ("net_bp_per_hold", float(x.mean()), "bp per USD 3k DV01 at held size"),
                ("nw_t", nw_t(x), "t"),
            ):
                rows.append(
                    {
                        "candidate_id": CANDIDATE[name],
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": met,
                        "value": value,
                        "unit": unit,
                        "n_obs": len(x),
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": NOTE[name],
                    }
                )
    return rows


def holds_table(dec: Decisions, h1: pd.DataFrame) -> pd.DataFrame:
    """Cluster table: dates, inventory (public auction data), size, status, derived returns."""
    cl = dec.clusters.set_index("s")
    t = h1.set_index("key")
    return pd.DataFrame(
        {
            "settlement": [str(s) for s in t.index],
            "window": t["window"].fillna("").to_numpy(),
            "type": t["type"].to_numpy(),
            "terms": cl.loc[t.index, "terms"].to_numpy(),
            "inventory_zn_eq_usd_bn": (cl.loc[t.index, "I_pd"] / 1e9).round(3).to_numpy(),
            "w": t["w"].round(4).to_numpy(),
            "status": t["status"].to_numpy(),
            "entry": [str(x) if x is not None else "" for x in t["entry"]],
            "exit": [str(x) if x is not None else "" for x in t["exit"]],
            "sessions": t["sessions"].to_numpy(),
            "rolls": t["rolls"].to_numpy(),
            "gross_unit_bp": t["g_unit"].round(3).to_numpy(),
            "gross_bp": t["gross"].round(3).to_numpy(),
            "net_bp": t["net"].round(3).to_numpy(),
            "net_stress_bp": t["net_stress"].round(3).to_numpy(),
        }
    )


def tenor_mapping_check(auctions: pd.DataFrame, dec: Decisions) -> dict[str, object]:
    """Sizes if D followed ``security_term`` (remaining term) instead of the original term.

    A position-level diagnostic only (no return is computed): 2- and 5-year auctions that reopen
    old 5- or 7-year notes carry the original term. Reports how many auctions and sizes differ.
    """

    def tenor(st: str, orig: str) -> str:
        y = int(st.split("-", maxsplit=1)[0])
        if "Month" in st:
            y += 1
        t = f"{y}-Year"
        return t if t in TENOR_D else orig

    a = auctions.assign(
        term=[tenor(s, o) for s, o in zip(auctions["security_term"], auctions["term"], strict=True)]
    )
    bad = (auctions["term"] != a["term"]) & (auctions["issue_date"] >= UNIVERSE_START)
    alt = build_clusters(a)
    w_alt, _ = expanding_size(alt["I_pd"].to_numpy())
    w0 = dec.clusters["w"].to_numpy()
    ok = np.isfinite(w0) & np.isfinite(w_alt)
    diff = np.abs(w0[ok] - w_alt[ok])
    return {
        "auctions_where_original_term_differs_from_auctioned_tenor": int(bad.sum()),
        "clusters_affected": int(auctions.loc[bad, "issue_date"].nunique()),
        "corr_w": float(np.corrcoef(w0[ok], w_alt[ok])[0, 1]),
        "clusters_with_abs_w_change_over_0.05": int((diff > 0.05).sum()),
        "max_abs_w_change": float(diff.max()),
        "note": "diagnostic of sizes only; H1 follows the pre-registration (original term)",
    }


def main() -> None:  # noqa: PLR0915
    """Run the study and write results.json, holds.csv and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    frames = {r: prepare_bars(r) for r in ROOTS}
    sessions = sorted(inv1.sessions()["session_date"].tolist())
    grids = {r: build_grid(frames[r], sessions) for r in ROOTS}
    zn = grids["ZN"]
    cal = load_calendars(zn)
    auctions = load_auctions()
    ids = {int(i) for mb in frames.values() for i in mb.frame["instrument_id"].unique()}
    table = desk_cost.load(inv1.study_dir() / "desk_cost.toml")
    pricing = Pricing(
        grids=grids,
        cost3k={r: table[r].order_cost_bp(SIZE_K) for r in ROOTS},  # never written out
        ticks=load_ticks(ids),
    )
    dec = decide(auctions, cal, zn)

    def zn_only(_: pd.Series) -> dict[str, float]:
        return {"ZN": 1.0}

    shares = dict(zip(dec.clusters["s"], dec.clusters["shares"], strict=True))

    def tenor_legs(r: pd.Series) -> dict[str, float]:
        return dict(shares[r["key"]])

    sc = {n: score(dec.plans[n], pricing, zn_only) for n in ("H1", "S1", "S3", "S4", "S5", "B")}
    sc["S2"] = score(dec.plans["H1"], pricing, tenor_legs)
    h1 = sc["H1"]
    fomc_in = [
        st == STATUS_TRADED and contains_fomc(e, x, cal.fomc)
        for st, e, x in zip(h1["status"], h1["entry"], h1["exit"], strict=True)
    ]
    sc["S6"] = h1.assign(
        status=np.where(fomc_in, "excluded: hold contains an FOMC statement", h1["status"])
    )

    win = tuple(WINDOWS)
    h1_rep: dict[str, dict[str, object]] = {}
    for w in win:
        t = traded(h1, w)
        rep = summarize(t, years_in(w))
        rep |= daily_sharpe(t, zn, pricing.cost3k["ZN"], w)
        rep["accounting"] = accounting(h1, w)
        h1_rep[w] = rep

    bench, diff = {}, {}
    first_trade = traded(h1)["key"].min()
    for w in win:
        bt = traded(sc["B"], w)
        x = bt["net"].to_numpy()
        rel = traded(h1, w)["net"].to_numpy()
        welch = stats.ttest_ind(rel, x, equal_var=False)
        matched = bt.loc[bt["key"] >= first_trade, "net"].to_numpy()
        bench[w] = {
            "weeks_listed": int((sc["B"]["window"] == w).sum()),
            "holds": len(x),
            "status_counts": sc["B"].loc[sc["B"]["window"] == w, "status"].value_counts().to_dict(),
            "mean_gross_bp": float(bt["gross"].mean()),
            "mean_net_bp": float(x.mean()),
            "nw_t_net": nw_t(x),
            "sd_net_bp": float(x.std(ddof=1)),
            "hit_rate_net": float((x > 0).mean()),
            "mean_net_bp_from_first_h1_trade": float(matched.mean()),
            "holds_from_first_h1_trade": len(matched),
            "by_year_mean_net_bp": {
                str(y): float(g["net"].mean())
                for y, g in bt.assign(y=[d.year for d in bt["key"]]).groupby("y")
            },
        }
        hg = traded(h1, w)
        diff[w] = {
            "h1_minus_placebo_net_bp": float(rel.mean() - x.mean()),
            "welch_t": float(welch.statistic),
            "welch_p_two_sided": float(welch.pvalue),
            "h1_gross_unit_minus_placebo_gross_bp": float(hg["g_unit"].mean() - bt["gross"].mean()),
            "note": "H1 is at size w (mean below 1), the placebo at size 1; the unit-gross line "
            "compares both per unit DV01 before costs (descriptive)",
        }

    sec: dict[str, dict[str, object]] = {}
    for name in SECONDARY:
        t = traded(sc[name], "development")
        s = summarize(t, years_in("development"))
        s.pop("by_year")
        s.pop("loyo_nw_t")
        if name in {"S1", "S3", "S4", "S5"}:
            s["accounting"] = {
                k: v
                for k, v in accounting(sc[name], "development").items()
                if not k.endswith("_list")
            }
        if name == "S6":
            s["h1_holds_with_fomc_excluded"] = int(
                ((sc["S6"]["window"] == "development") & np.array(fomc_in)).sum()
            )
        s["p_one_sided"] = float(1 - stats.norm.cdf(num(s, "nw_t_net")))
        sec[name] = s
    for s, a in zip(sec.values(), holm([num(s, "p_one_sided") for s in sec.values()]), strict=True):
        s["holm_p"] = a
        s["pass_holm_5pct"] = bool(a < 0.05 and num(s, "mean_net_bp") > 0)

    dev = traded(h1, "development")["net"].to_numpy()
    trial_srs = [float(dev.mean() / dev.std(ddof=1))]
    for name in SECONDARY:
        x = traded(sc[name], "development")["net"].to_numpy()
        trial_srs.append(float(x.mean() / x.std(ddof=1)))
    dsr = deflated_sharpe(dev, trial_srs)

    dv, va = h1_rep["development"], h1_rep["validation"]
    k1 = not (num(dv, "mean_net_bp") <= 0 or num(dv, "nw_t_net") < 1.5)
    k2 = num(va, "mean_net_bp") > 0
    kill = {
        "1_development": {
            "rule": "mean net per hold <= 0 or NW t < 1.5 -> reject",
            "mean_net_bp": dv["mean_net_bp"],
            "nw_t": dv["nw_t_net"],
            "verdict": "pass" if k1 else "reject",
        },
        "2_validation": {
            "rule": "mean net per hold <= 0 -> reject",
            "mean_net_bp": va["mean_net_bp"],
            "verdict": "pass" if k2 else "reject",
        },
        "3_l1_to_l2": "only if 1 and 2 pass: Grok and Antigravity blind studies, then a holdout",
        "3_verdict": "triggered" if (k1 and k2) else "not triggered",
        "overall": "pass development and validation (L1 -> L2)" if (k1 and k2) else "reject",
    }

    causal = causality_check(frames, auctions, sessions, dec)
    cl = dec.clusters
    results = {
        "study": "INV-1",
        "researcher": "claude",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "units": "per hold: yield bp per USD 3k DV01 at the held size w x 3k (x 3,000 = USD); net "
        "= gross - two desk-v1 orders at USD 3k DV01 scaled by w; gross_unit = per unit DV01",
        "h1": h1_rep,
        "placebo": bench,
        "h1_minus_placebo": diff,
        "secondary_development": sec,
        "deflated_sharpe_h1_development": dsr,
        "kill_criteria": kill,
        "n_variants_evaluated": 1 + len(SECONDARY),
        "placebo_note": "reported, not a test; not counted in Holm or the deflated Sharpe",
        "causality_check": causal,
        "clusters": {
            "universe_from": str(UNIVERSE_START),
            "in_universe_to_2022": int((cl["s"] <= WINDOWS["validation"][1]).sum()),
            "first_sized_cluster": str(cl.loc[cl["w"].notna(), "s"].min()),
            "by_terms": cl.loc[cl["window"].notna(), "terms"].value_counts().to_dict(),
            "w_mean_by_type_scored": {
                str(k): float(v)
                for k, v in cl.loc[cl["window"].notna()].groupby("type")["w"].mean().items()
            },
            "w_at_cap_share_scored": float(
                (cl.loc[cl["window"].notna() & cl["w"].notna(), "w"] >= 1 - 1e-12).mean()
            ),
            "tiny_clusters_under_1bn_zn_eq": [
                {"s": str(s), "terms": t, "inventory_zn_eq_usd_bn": round(i / 1e9, 4)}
                for s, t, i in zip(cl["s"], cl["terms"], cl["I_pd"], strict=True)
                if i < 1e9
            ],
        },
        "tenor_mapping_check": tenor_mapping_check(auctions, dec),
        "data_checks": {
            "zn_grid_sessions": len(zn.dates),
            "zn_sessions_without_mark": len(sessions) - len(zn.dates),
            "zn_marks_not_14_59": sum(1 for m in zn.minute if m != MARK_LAST),
            "zn_grid_returns_missing": int(np.isnan(zn.ret_bp[1:]).sum()),
            "trading_days": len(cal.trading_days),
            "eom_months": len(cal.month_end),
            "fomc_statements": len(cal.fomc),
            "h1_max_abs_gross_unit_bp": float(traded(h1)["g_unit"].abs().max()),
        },
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=float) + "\n")
    holds_table(dec, h1).to_csv(HERE / "holds.csv", index=False)
    rows = trial_rows({k: sc[k] for k in ("H1", *SECONDARY, "B")}, code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    brief = {
        "h1": {
            w: {
                k: h1_rep[w][k]
                for k in (
                    "holds",
                    "mean_w",
                    "mean_gross_bp",
                    "mean_net_bp",
                    "nw_t_net",
                    "hit_rate_net",
                    "sharpe_annual_daily_net",
                    "mean_net_stress_bp",
                )
            }
            for w in win
        },
        "identity": {w: accounting(h1, w)["identity"] for w in win},
        "placebo": {w: (bench[w]["holds"], bench[w]["mean_net_bp"]) for w in win},
        "diff": diff,
        "kill": kill["overall"],
        "secondary": {
            k: (
                v["holds"],
                round(num(v, "mean_net_bp"), 3),
                round(num(v, "nw_t_net"), 2),
                round(num(v, "holm_p"), 3),
            )
            for k, v in sec.items()
        },
        "dsr": dsr,
    }
    print(json.dumps(brief, indent=1, default=float))


if __name__ == "__main__":
    main()
