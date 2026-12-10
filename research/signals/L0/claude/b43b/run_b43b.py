# ruff: noqa: PLR0917
"""L0 batch 43 screen B (Claude, second implementation): XFLOW-1 and EVBETA-1.

Binding text: ``research/signals/L0/batch_2026-12-09_b43_breadth2.md``, the common rules of
``batch_2026-12-08_b31_clocks.md`` and sections 2 and 5 of
``research/ideas/round42_2026-12-09/SCOUT_BREADTH.md``. The numbered rulings are in ``REPORT.md``
(written before any return was computed). Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b43b/run_b43b.py

Reads the front-contract 1-minute panel and the tick-rule flow of ZT, ZF, ZN, TN, ZB and UB,
partitions ``year <= 2024`` only, rows filtered to sessions before 2025-01-01. Writes
``results.json`` and ``trials.jsonl`` next to this file: aggregates only (no price level, no trade
ledger, no desk-cost parameter).
"""

import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds

from ustalpha.book.mtm_sources import DURATION
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.units import TREASURY_FUTURES

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
NY: Final = "America/New_York"
RUN_ID: Final = "claude-r1-20261209"
BUILD: Final = "b43b"
COST_ID: Final = "desk-v1"
K_DV01: Final = 3.0
SEAL: Final = date(2025, 1, 1)
FIRST_YEAR: Final = 2010
LAST_YEAR: Final = 2024
EPOCH: Final = date(1970, 1, 1)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
DEV_YEARS: Final = (date(2018, 12, 31) - date(2010, 6, 7)).days / 365.25
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
RIDX: Final = {r: i for i, r in enumerate(ROOTS)}
TN_START: Final = date(2016, 1, 12)
OPS_FROM: Final = date(2024, 5, 1)
DQ_DAYS: Final = (date(2014, 10, 3), date(2020, 2, 27), date(2020, 2, 28), date(2020, 6, 30))
M0: Final = 6 * 60 + 40  # first bar minute kept (06:40 New York)
M1: Final = 15 * 60 + 30  # one past the last bar minute kept (15:30)
NCOL: Final = M1 - M0
STALE: Final = 10  # minutes: P(T) needs a bar starting in [T - 10, T - 1]
FEE_USD_SIDE: Final = 1.25
NW_LAGS: Final = (10, 21)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MIN_DEV_TRADES: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5

# XFLOW-1
GRID: Final = tuple(range(8 * 60 + 40, 14 * 60 + 41, 10))  # bar end minutes 08:40..14:40
XF_HIST: Final = 20
XF_MIN_SLOT: Final = 12
XF_MIN_BARS: Final = 100
XF_Z: Final = 3.0
END_OF_DAY: Final = 24 * 60

# EVBETA-1
EV_ROOTS: Final = ("ZT", "ZN", "ZB", "UB")
EV_HIST: Final = 40
EV_W_MAX: Final = 2.0
MARK_1500: Final = 15 * 60


class SealError(AssertionError):
    """Raised when anything dated on or after 2025-01-01 would be read."""


# ---------------------------------------------------------------------------------------------
# Time and seal helpers
# ---------------------------------------------------------------------------------------------


def eday(d: date) -> int:
    """Days since 1970-01-01."""
    return (d - EPOCH).days


def from_eday(k: int) -> date:
    """Inverse of ``eday``."""
    return EPOCH + timedelta(days=int(k))


def check_sealed(days: Iterable[int]) -> None:
    """Fail closed if any epoch day is on or after 2025-01-01."""
    arr = np.asarray(list(days), dtype=np.int64)
    if arr.size and int(arr.max()) >= eday(SEAL):
        msg = f"a session on or after {SEAL} was loaded (sealed)"
        raise SealError(msg)


def hhmm(text: str) -> int:
    """Minutes after midnight of ``HH:MM`` or ``HH:MM AM/PM``."""
    t = text.strip().upper()
    pm = t.endswith("PM")
    am = t.endswith("AM")
    if pm or am:
        t = t[:-2].strip()
    h, m = (int(x) for x in t.split(":"))
    if pm and h != 12:
        h += 12
    if am and h == 12:
        h = 0
    return h * 60 + m


# ---------------------------------------------------------------------------------------------
# Loading (sealed)
# ---------------------------------------------------------------------------------------------


def _year_filter(year: int) -> pc.Expression:
    if year >= SEAL.year:
        msg = f"partition year={year} is sealed"
        raise SealError(msg)
    lo = date(year, 1, 1)
    hi = min(date(year, 12, 31), SEAL - timedelta(days=1))
    return (pc.field("session_date") >= pa.scalar(lo, pa.date32())) & (
        pc.field("session_date") <= pa.scalar(hi, pa.date32())
    )


def _ny_minute(ts: pd.Series, session_day: npt.NDArray[np.int64]) -> npt.NDArray[np.int64]:
    """New York minute of day of UTC timestamps; -1 where the New York date is not the session."""
    loc = pd.DatetimeIndex(ts).tz_convert(NY)
    day = np.asarray(loc.normalize().tz_localize(None).as_unit("s").asi8, dtype=np.int64) // 86400
    minute = np.asarray(loc.hour * 60 + loc.minute, dtype=np.int64)
    return np.where(day == session_day, minute, -1)


def read_panel(root: str, year: int) -> pd.DataFrame:
    """1-minute panel rows of one root-year with sessions before the seal, day window only.

    Returns columns ``day`` (session epoch day), ``minute`` (New York minute of the bar start),
    ``iid``, ``close``, ``roll`` (panel roll flag). Bars without volume are dropped.
    """
    flt = _year_filter(year)
    path = DATA_DIR / "panels" / "rates_1m" / "v2" / f"root={root}" / f"year={year}"
    if not path.is_dir():
        msg = f"missing panel partition {root} {year}"
        raise FileNotFoundError(msg)
    tbl = ds.dataset(path, format="parquet").to_table(
        columns=["ts", "session_date", "instrument_id", "close", "volume", "roll_session"],
        filter=flt,
    )
    day = np.asarray(
        pc.cast(pc.cast(tbl["session_date"], pa.int32()), pa.int64()).to_numpy(), dtype=np.int64
    )
    check_sealed(day)
    ts = tbl["ts"].to_pandas()
    minute = _ny_minute(ts, day)
    out = pd.DataFrame(
        {
            "day": day,
            "minute": minute,
            "iid": tbl["instrument_id"].to_numpy().astype(np.int64),
            "close": tbl["close"].to_numpy(),
            "volume": tbl["volume"].to_numpy().astype(np.float64),
            "roll": tbl["roll_session"].to_numpy(zero_copy_only=False).astype(bool),
        }
    )
    keep = (out["minute"] >= M0) & (out["minute"] < M1) & (out["volume"] > 0)
    return out.loc[keep].drop(columns="volume").reset_index(drop=True)


def read_tickflow(root: str, year: int) -> pd.DataFrame:
    """Tick-rule flow rows of one root-year (sessions before the seal), day window only.

    Returns columns ``day``, ``minute``, ``iid``, ``signed`` (buy minus sell volume, contracts).
    """
    flt = _year_filter(year)
    path = DATA_DIR / "features" / "v1" / "tickflow_1m" / f"root={root}" / f"year={year}"
    if not path.is_dir():
        msg = f"missing tickflow partition {root} {year}"
        raise FileNotFoundError(msg)
    tbl = ds.dataset(path, format="parquet").to_table(
        columns=["instrument_id", "session_date", "minute", "buy_volume", "sell_volume"],
        filter=flt,
    )
    day = np.asarray(
        pc.cast(pc.cast(tbl["session_date"], pa.int32()), pa.int64()).to_numpy(), dtype=np.int64
    )
    check_sealed(day)
    minute = _ny_minute(tbl["minute"].to_pandas(), day)
    buy = np.nan_to_num(tbl["buy_volume"].to_numpy(zero_copy_only=False).astype(float))
    sell = np.nan_to_num(tbl["sell_volume"].to_numpy(zero_copy_only=False).astype(float))
    out = pd.DataFrame(
        {
            "day": day,
            "minute": minute,
            "iid": tbl["instrument_id"].to_numpy().astype(np.int64),
            "signed": buy - sell,
        }
    )
    keep = (out["minute"] >= M0) & (out["minute"] < M1)
    return out.loc[keep].reset_index(drop=True)


def load_rolls() -> pd.DataFrame:
    """Front instrument ids by (root, session epoch day), sessions before the seal only."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    day = pd.to_datetime(r["session_date"]).to_numpy().astype("datetime64[D]").astype(np.int64)
    out = pd.DataFrame(
        {"root": r["root"].astype(str).to_numpy(), "day": day, "front": r["front_id"].to_numpy()}
    )
    return out.loc[out["day"] < eday(SEAL)].reset_index(drop=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class RootData:
    """Per-root session-by-minute matrices on the common calendar."""

    root: str
    usable: BoolArray  # (N,) panel bars are of the rolls front (ruling 2)
    roll: BoolArray  # (N,) roll session (ruling 2)
    front: FloatArray  # (N,) front instrument id (NaN if none)
    pb: FloatArray  # (N, NCOL + 1) P(T) at boundary minute M0 + k (ruling 3)
    flow_cum: FloatArray  # (N, NCOL + 1) cumulative signed volume up to boundary M0 + k
    mismatch: int  # sessions whose panel bars are not of the rolls front


def boundary_prices(close: FloatArray, stale: int = STALE) -> FloatArray:
    """P(T) for every boundary minute: close of the last bar starting in [T - stale, T - 1].

    ``close`` is (N, NCOL) with NaN where no bar traded. Column k of the result is boundary
    minute ``M0 + k``; column 0 is NaN.
    """
    filled = pd.DataFrame(close).ffill(axis=1, limit=stale - 1).to_numpy(dtype=float)
    out = np.full((close.shape[0], close.shape[1] + 1), np.nan)
    out[:, 1:] = filled
    return out


def load_root(root: str, cal: IntArray, rolls: pd.DataFrame) -> RootData:
    """Front-contract price and flow matrices of one root on the calendar ``cal``."""
    n = cal.size
    pos = pd.Series(np.arange(n), index=cal)
    rr = rolls.loc[rolls["root"] == root].set_index("day")["front"]
    front = rr.reindex(cal).to_numpy(dtype=float)
    prev_front = np.r_[np.nan, front[:-1]]
    roll = ~np.isfinite(front) | (np.isfinite(prev_front) & (front != prev_front))
    close = np.full((n, NCOL), np.nan)
    flow = np.zeros((n, NCOL))
    has_front = np.zeros(n, dtype=bool)
    has_other = np.zeros(n, dtype=bool)
    first = TN_START.year if root == "TN" else FIRST_YEAR
    for year in range(first, LAST_YEAR + 1):
        pan = read_panel(root, year)
        si = pos.reindex(pan["day"].to_numpy()).to_numpy()
        ok = np.isfinite(si)
        if root == "TN":
            ok &= pan["day"].to_numpy() >= eday(TN_START)
        pan = pan.loc[ok]
        si = si[ok].astype(np.int64)
        is_front = pan["iid"].to_numpy() == front[si]
        np.logical_or.at(has_front, si[is_front], True)
        np.logical_or.at(has_other, si[~is_front], True)
        roll_flag = pan["roll"].to_numpy()
        np.logical_or.at(roll, si[roll_flag], True)
        close[si[is_front], pan["minute"].to_numpy()[is_front] - M0] = pan["close"].to_numpy()[
            is_front
        ]
        tf = read_tickflow(root, year)
        ti = pos.reindex(tf["day"].to_numpy()).to_numpy()
        tok = np.isfinite(ti)
        tf = tf.loc[tok]
        ti = ti[tok].astype(np.int64)
        tfront = tf["iid"].to_numpy() == front[ti]
        np.add.at(
            flow,
            (ti[tfront], tf["minute"].to_numpy()[tfront] - M0),
            tf["signed"].to_numpy()[tfront],
        )
    usable = has_front & ~has_other
    if root == "TN":
        usable &= cal >= eday(TN_START)
    close[~usable] = np.nan
    flow_cum = np.zeros((n, NCOL + 1))
    flow_cum[:, 1:] = np.cumsum(flow, axis=1)
    return RootData(
        root=root,
        usable=usable,
        roll=roll,
        front=front,
        pb=boundary_prices(close),
        flow_cum=flow_cum,
        mismatch=int(np.sum(has_front & has_other)),
    )


def zn_calendar() -> IntArray:
    """ZN panel sessions 2010-06-07..2024-12-31 with a ZN bar 08:20-15:00 (ruling 2)."""
    days: list[npt.NDArray[np.int64]] = []
    for year in range(FIRST_YEAR, LAST_YEAR + 1):
        pan = read_panel("ZN", year)
        m = pan["minute"].to_numpy()
        days.append(pan["day"].to_numpy()[(m >= 8 * 60 + 20) & (m < 15 * 60)])
    cal = np.unique(np.concatenate(days))
    cal = cal[(cal >= eday(WINDOWS["development"][0])) & (cal <= eday(WINDOWS["recent"][1]))]
    check_sealed(cal)
    return cal.astype(np.int64)


# ---------------------------------------------------------------------------------------------
# Calendars
# ---------------------------------------------------------------------------------------------


def _dates(values: Iterable[Any]) -> list[date]:
    return [pd.Timestamp(v).date() for v in values]


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Event dates and clock times used by the exclusions and the events (rulings 4, 12, 18)."""

    bls0830: frozenset[date]
    rel1000: frozenset[date]
    coupon_auction: frozenset[date]
    fomc_after: Mapping[date, int]  # minute after which the FOMC day is excluded
    buyback: frozenset[date]


def load_calendars() -> Calendars:
    """Read the release, auction, FOMC and buyback calendars (cut at the seal)."""
    cfg = REPO_ROOT / "configs"
    bls = pd.read_csv(cfg / "events" / "us_bls_0830_2009_2026.csv", comment="#")
    if set(bls["time_et"].astype(str)) != {"08:30"}:
        msg = "BLS file holds a time other than 08:30"
        raise ValueError(msg)
    rel = pd.read_csv(cfg / "events" / "us_1000_rule_releases.csv", comment="#")
    if set(rel["time_et"].astype(str)) != {"10:00"}:
        msg = "10:00 rule file holds a time other than 10:00"
        raise ValueError(msg)
    auc = pd.read_csv(cfg / "calendars" / "treasury_auctions_notes_bonds.csv", comment="#")
    auc_ok = (auc["closing_time_comp"].astype(str).str.strip() == "01:00 PM") & (
        auc["floating_rate"].astype(str).str.strip() != "Yes"
    )
    fomc = pd.read_csv(cfg / "calendars" / "fomc_events.csv", comment="#")
    fomc_after: dict[date, int] = {}
    for d, t in zip(_dates(fomc["date"]), fomc["statement_et"].astype(str), strict=True):
        m = hhmm(t)
        if m <= 16 * 60:  # statements inside the session
            fomc_after[d] = min(13 * 60 + 55, m - 5)
    bb = pd.read_csv(DATA_DIR / "ops" / "tsy_buybacks.csv", comment="#")
    bbd = frozenset(d for d in _dates(bb["operation_date"]) if OPS_FROM <= d < SEAL)

    def cut(xs: Iterable[date]) -> frozenset[date]:
        return frozenset(d for d in xs if d < SEAL)

    return Calendars(
        bls0830=cut(_dates(bls["date"])),
        rel1000=cut(_dates(rel["date"])),
        coupon_auction=cut(_dates(auc.loc[auc_ok, "auction_date"])),
        fomc_after={d: m for d, m in fomc_after.items() if d < SEAL},
        buyback=bbd,
    )


def excluded_days(cal: IntArray, cals: Calendars) -> BoolArray:
    """Whole-day exclusions of ruling 4 (data-quality days, buyback days from 2024-05-01)."""
    bad = {eday(d) for d in DQ_DAYS} | {eday(d) for d in cals.buyback}
    return np.isin(cal, np.fromiter(bad, dtype=np.int64))


def month_last(cal: IntArray) -> BoolArray:
    """True on the last calendar session of each month."""
    months = np.array([from_eday(int(k)).year * 12 + from_eday(int(k)).month for k in cal])
    return np.r_[months[1:] != months[:-1], True]


def exclusion_intervals(d: date, is_month_last: bool, cals: Calendars) -> list[tuple[int, int]]:
    """Excluded [a, b] minute intervals of one session (ruling 12)."""
    out: list[tuple[int, int]] = [(14 * 60 + 45, 15 * 60 + 5)]
    if d in cals.bls0830:
        out.append((8 * 60 + 25, 8 * 60 + 50))
    if d in cals.rel1000:
        out.append((9 * 60 + 55, 10 * 60 + 20))
    if d in cals.coupon_auction:
        out.append((12 * 60 + 55, 13 * 60 + 20))
    if d in cals.fomc_after:
        out.append((cals.fomc_after[d] + 1, END_OF_DAY))
    if is_month_last:
        out.append((14 * 60 + 31, END_OF_DAY))
    return out


def touches(lo: int, hi: int, intervals: Sequence[tuple[int, int]]) -> bool:
    """True if the half-open span (lo, hi] meets any closed interval [a, b]."""
    return any(lo < b and hi >= a for a, b in intervals)


# ---------------------------------------------------------------------------------------------
# Units and costs
# ---------------------------------------------------------------------------------------------


def dy_bp(p0: FloatArray | float, p1: FloatArray | float, root: str) -> FloatArray:
    """Yield change in bp of ``root`` from price ``p0`` to ``p1`` (positive = yields up)."""
    return np.asarray(-(np.asarray(p1) / np.asarray(p0) - 1.0) * 1e4 / DURATION[root], dtype=float)


def contract_dv01(price: FloatArray | float, root: str) -> FloatArray:
    """USD per bp of yield of one contract at ``price`` (points)."""
    face = TREASURY_FUTURES[root].face_usd
    return np.asarray(np.asarray(price) * face / 100.0 * DURATION[root] * 1e-4, dtype=float)


def stress_order_bp(price: FloatArray | float, root: str) -> FloatArray:
    """One tick plus USD 1.25 per contract for one order, bp of yield (ruling 5)."""
    p = np.asarray(price, dtype=float)
    tick_bp = TREASURY_FUTURES[root].tick / p * 1e4 / DURATION[root]
    return np.asarray(tick_bp + FEE_USD_SIDE / contract_dv01(p, root), dtype=float)


def load_costs() -> dict[str, float]:
    """desk-v1 order cost at USD 3k DV01 per root, bp (never printed)."""
    table = desk_cost.load()
    return {r: table[r].order_cost_bp(K_DV01) for r in ROOTS}


# ---------------------------------------------------------------------------------------------
# XFLOW-1
# ---------------------------------------------------------------------------------------------


def era_roots(day: int) -> tuple[str, ...]:
    """Strip of a session (ruling 10)."""
    if day >= eday(TN_START):
        return ROOTS
    return tuple(r for r in ROOTS if r != "TN")


def neighbours(root: str, era: Sequence[str]) -> tuple[str, ...]:
    """Adjacent roots in the era's maturity order (ruling 15)."""
    i = list(era).index(root)
    return tuple(era[j] for j in (i - 1, i + 1) if 0 <= j < len(era))


def xflow_bars(data: Mapping[str, RootData]) -> tuple[FloatArray, FloatArray]:
    """Per-bar dy (bp) and DV01-weighted flow (USD per bp) of every root, shape (N, G, R).

    Bar g covers minute bars starting ``GRID[g] - 10 .. GRID[g] - 1``; values at bar g use data up
    to the bar end only.
    """
    n = next(iter(data.values())).pb.shape[0]
    g_end = np.asarray(GRID) - M0
    dy = np.full((n, len(GRID), len(ROOTS)), np.nan)
    flow = np.full((n, len(GRID), len(ROOTS)), np.nan)
    for r, rd in data.items():
        j = RIDX[r]
        p1 = rd.pb[:, g_end]
        p0 = rd.pb[:, g_end - 10]
        dy[:, :, j] = dy_bp(p0, p1, r)
        vol = rd.flow_cum[:, g_end] - rd.flow_cum[:, g_end - 10]
        flow[:, :, j] = vol * contract_dv01(p1, r)
    return dy, flow


def xflow_model(
    dy: FloatArray,
    flow: FloatArray,
    era_mask: BoolArray,
    sess_ok: BoolArray,
    est_ok: BoolArray,
    n_hist: int = XF_HIST,
    min_slot: int = XF_MIN_SLOT,
    min_bars: int = XF_MIN_BARS,
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Flow z-scores and price displacements of every root and bar (rulings 13-14).

    Args:
        dy: (N, G, R) bar yield changes, bp.
        flow: (N, G, R) bar DV01-weighted signed flow.
        era_mask: (N, R) roots of each session's strip.
        sess_ok: (N,) eligible sessions.
        est_ok: (N, G) bars usable for estimation (flow window clear of exclusions).
        n_hist: number of earlier eligible same-era sessions used (all required).
        min_slot: minimum estimation bars per clock slot for the slot sd.
        min_bars: minimum estimation bars in all.

    Returns:
        ``(z, e, e_sd)``, each (N, G, R); NaN where undefined. Values of session s use session s's
        own bar (data up to the bar end) and only earlier sessions' bars for the fits.
    """
    n, g, nr = dy.shape
    z = np.full((n, g, nr), np.nan)
    e = np.full((n, g, nr), np.nan)
    e_sd = np.full((n, g, nr), np.nan)
    hist: dict[tuple[bool, ...], list[int]] = {}
    for s in range(n):
        if not sess_ok[s]:
            continue
        key = tuple(bool(x) for x in era_mask[s])
        past = hist.setdefault(key, [])
        if len(past) >= n_hist:
            h = np.asarray(past[-n_hist:], dtype=np.int64)
            roots = np.flatnonzero(era_mask[s])
            fh = flow[h][:, :, roots]
            dh = dy[h][:, :, roots]
            okh = est_ok[h] & np.all(np.isfinite(fh), axis=2) & np.all(np.isfinite(dh), axis=2)
            if int(okh.sum()) >= min_bars:
                s_h = fh.sum(axis=2)
                s_t = flow[s][:, roots].sum(axis=1)
                x = s_h[okh]
                den = float(x @ x)
                cnt = okh.sum(axis=0)
                for j, r in enumerate(roots):
                    if den > 0:
                        beta = float(x @ fh[:, :, j][okh]) / den
                        i_h = np.where(okh, fh[:, :, j] - beta * s_h, np.nan)
                        sd = np.full(g, np.nan)
                        good = cnt >= min_slot
                        if good.any():
                            sd[good] = np.nanstd(i_h[:, good], axis=0, ddof=1)
                        i_t = flow[s, :, r] - beta * s_t
                        with np.errstate(invalid="ignore", divide="ignore"):
                            z[s, :, r] = np.where(sd > 0, i_t / sd, np.nan)
                    others = [k for k in range(len(roots)) if k != j]
                    xo = dh[:, :, others][okh]
                    yo = dh[:, :, j][okh]
                    gamma, *_ = np.linalg.lstsq(xo, yo, rcond=None)
                    res = yo - xo @ gamma
                    e[s, :, r] = dy[s, :, r] - dy[s][:, roots[others]] @ gamma
                    e_sd[s, :, r] = float(np.std(res, ddof=1))
        past.append(s)
    return z, e, e_sd


def xflow_triggers(z: FloatArray, e: FloatArray, e_sd: FloatArray) -> BoolArray:
    """Trigger of ruling 14: |z| >= 3, displacement in the flow's direction, |e| >= 1 sd."""
    with np.errstate(invalid="ignore"):
        return (
            (np.abs(z) >= XF_Z)
            & (np.sign(e) == -np.sign(z))
            & (np.abs(e) >= e_sd)
            & (e != 0)
            & np.isfinite(z)
            & np.isfinite(e)
            & np.isfinite(e_sd)
        )


@dataclass(frozen=True, slots=True, kw_only=True)
class Trades:
    """Per-trade outcomes of one arm (bp per USD 3k DV01 unit)."""

    day: IntArray
    minute: IntArray  # entry minute
    root: IntArray  # trigger root (XFLOW) or pair root (EVBETA) index
    pos: FloatArray  # +1 / -1 on (root minus hedge) yield spread (receive = -1)
    gross: FloatArray
    cost: FloatArray
    cost_info: FloatArray
    stress: FloatArray

    @property
    def net(self) -> FloatArray:
        """Net P&L at desk-v1."""
        return np.asarray(self.gross - self.cost, dtype=float)

    @property
    def stress_net(self) -> FloatArray:
        """Net P&L under the tick stress."""
        return np.asarray(self.gross - self.stress, dtype=float)

    def subset(self, mask: BoolArray) -> Trades:
        """Trades restricted to ``mask``."""
        return Trades(
            day=self.day[mask],
            minute=self.minute[mask],
            root=self.root[mask],
            pos=self.pos[mask],
            gross=self.gross[mask],
            cost=self.cost[mask],
            cost_info=self.cost_info[mask],
            stress=self.stress[mask],
        )


def make_trades(rows: Sequence[Mapping[str, float]]) -> Trades:
    """Trades from row dicts (empty-safe)."""
    cols = ("day", "minute", "root", "pos", "gross", "cost", "cost_info", "stress")
    arr = {c: np.asarray([r[c] for r in rows], dtype=float) for c in cols}
    return Trades(
        day=arr["day"].astype(np.int64),
        minute=arr["minute"].astype(np.int64),
        root=arr["root"].astype(np.int64),
        pos=arr["pos"],
        gross=arr["gross"],
        cost=arr["cost"],
        cost_info=arr["cost_info"],
        stress=arr["stress"],
    )


def xflow_trades(
    trig: BoolArray,
    e: FloatArray,
    trade_ok: BoolArray,
    cal: IntArray,
    data: Mapping[str, RootData],
    costs: Mapping[str, float],
    hold: int,
) -> Trades:
    """Baskets of ruling 15 from the triggers (one position per trigger root at a time)."""
    rows: list[dict[str, float]] = []
    n, g, _ = trig.shape
    for s in range(n):
        if not trig[s].any():
            continue
        era = era_roots(int(cal[s]))
        busy_until: dict[int, int] = {}
        for gi in range(g):
            if not trade_ok[s, gi]:
                continue
            t = GRID[gi]
            t_in, t_out = t + 1, t + 1 + hold
            for j in np.flatnonzero(trig[s, gi]):
                if busy_until.get(int(j), -1) > t_in:
                    continue
                r = ROOTS[int(j)]
                legs = (r, *neighbours(r, era))
                p_in = np.array([data[x].pb[s, t_in - M0] for x in legs])
                p_out = np.array([data[x].pb[s, t_out - M0] for x in legs])
                if not (np.all(np.isfinite(p_in)) and np.all(np.isfinite(p_out))):
                    continue
                moves = np.array([float(dy_bp(p_in[k], p_out[k], x)) for k, x in enumerate(legs)])
                spread = moves[0] - moves[1:].mean()
                direction = -float(np.sign(e[s, gi, j]))
                nb = len(legs) - 1
                rows.append(
                    {
                        "day": float(cal[s]),
                        "minute": float(t_in),
                        "root": float(j),
                        "pos": direction,
                        "gross": direction * spread,
                        "cost": 2.0 * sum(costs[x] for x in legs),
                        "cost_info": 2.0 * (costs[r] + sum(costs[x] for x in legs[1:]) / nb),
                        "stress": 2.0
                        * sum(float(stress_order_bp(p_in[k], x)) for k, x in enumerate(legs)),
                    }
                )
                busy_until[int(j)] = t_out
    return make_trades(rows)


# ---------------------------------------------------------------------------------------------
# EVBETA-1
# ---------------------------------------------------------------------------------------------


def evbeta_model(
    m: FloatArray, dy5: FloatArray, eod: FloatArray, n_hist: int = EV_HIST
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """End-of-day betas, 5-minute gaps and weights of the events of one release time (ruling 19).

    Args:
        m: (n,) ZF 5-minute yield change per event, events in time order (one per date).
        dy5: (n, K) each pair root's 5-minute yield change.
        eod: (n, K) each pair root's release-to-15:00 yield change (known only after 15:00).
        n_hist: number of earlier events used for the slope and the sd (all required).

    Returns:
        ``(b, u, w)`` each (n, K): the slope from the previous ``n_hist`` events, the gap
        u = dy5 - b m and the weight clip(|u| / sd(u), 0, 2); NaN where undefined.
    """
    n, k = dy5.shape
    b = np.full((n, k), np.nan)
    u = np.full((n, k), np.nan)
    w = np.full((n, k), np.nan)
    for kk in range(k):
        ok = np.isfinite(m) & np.isfinite(dy5[:, kk]) & np.isfinite(eod[:, kk])
        for i in range(n):
            past = np.flatnonzero(ok[:i])
            if past.size < n_hist or not (np.isfinite(m[i]) and np.isfinite(dy5[i, kk])):
                continue
            h = past[-n_hist:]
            x, y = m[h], eod[h, kk]
            vx = float(np.var(x))
            if vx <= 0:
                continue
            slope = float(np.mean((x - x.mean()) * (y - y.mean()))) / vx
            u_h = dy5[h, kk] - slope * x
            sd = float(np.std(u_h, ddof=1))
            b[i, kk] = slope
            u[i, kk] = dy5[i, kk] - slope * m[i]
            if sd > 0:
                w[i, kk] = min(abs(u[i, kk]) / sd, EV_W_MAX)
    return b, u, w


@dataclass(frozen=True, slots=True, kw_only=True)
class EventSet:
    """Events of one release time with their inputs."""

    time: int  # release minute
    s: IntArray  # calendar index of each event
    m: FloatArray
    dy5: FloatArray
    eod: FloatArray


def evbeta_events(
    cal: IntArray, data: Mapping[str, RootData], dates: frozenset[date], time: int, ok: BoolArray
) -> EventSet:
    """Inputs of every event of one release time on eligible sessions (ruling 18)."""
    want = np.isin(cal, np.fromiter((eday(d) for d in dates), dtype=np.int64)) & ok
    s = np.flatnonzero(want).astype(np.int64)
    zf = data["ZF"].pb
    m = dy_bp(zf[s, time - M0], zf[s, time + 5 - M0], "ZF")
    dy5 = np.column_stack(
        [dy_bp(data[r].pb[s, time - M0], data[r].pb[s, time + 5 - M0], r) for r in EV_ROOTS]
    )
    eod = np.column_stack(
        [dy_bp(data[r].pb[s, time - M0], data[r].pb[s, MARK_1500 - M0], r) for r in EV_ROOTS]
    )
    return EventSet(time=time, s=s, m=m, dy5=dy5, eod=eod)


def evbeta_trades(
    ev: EventSet,
    u: FloatArray,
    w: FloatArray,
    cal: IntArray,
    data: Mapping[str, RootData],
    costs: Mapping[str, float],
    exit_minute: int | None,
) -> Trades:
    """Pair trades of ruling 20; ``exit_minute`` None means release + 90 minutes."""
    rows: list[dict[str, float]] = []
    t_in = ev.time + 6
    t_out = ev.time + 90 if exit_minute is None else exit_minute
    zf = data["ZF"].pb
    for i, s in enumerate(ev.s):
        for kk, r in enumerate(EV_ROOTS):
            wi = w[i, kk]
            if not (np.isfinite(wi) and wi > 0):
                continue
            pk0, pk1 = data[r].pb[s, t_in - M0], data[r].pb[s, t_out - M0]
            pf0, pf1 = zf[s, t_in - M0], zf[s, t_out - M0]
            if not np.all(np.isfinite([pk0, pk1, pf0, pf1])):
                continue
            spread = float(dy_bp(pk0, pk1, r)) - float(dy_bp(pf0, pf1, "ZF"))
            direction = -float(np.sign(u[i, kk]))
            rt = 2.0 * (costs[r] + costs["ZF"])
            rows.append(
                {
                    "day": float(cal[s]),
                    "minute": float(t_in),
                    "root": float(RIDX[r]),
                    "pos": direction,
                    "gross": wi * direction * spread,
                    "cost": wi * rt,
                    "cost_info": wi * rt,
                    "stress": wi
                    * 2.0
                    * (float(stress_order_bp(pk0, r)) + float(stress_order_bp(pf0, "ZF"))),
                }
            )
    return make_trades(rows)


# ---------------------------------------------------------------------------------------------
# Statistics and gates
# ---------------------------------------------------------------------------------------------


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    x = np.asarray(x, dtype=float)
    t = x.size
    xc = x - x.mean()
    s = float(xc @ xc) / t
    for k in range(1, min(lag, t - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1.0)) * float(xc[k:] @ xc[:-k]) / t
    return math.sqrt(max(s, 0.0) / t)


def floored_t(x: FloatArray) -> float:
    """Mean / max(iid SE, NW lag 10, NW lag 21) of a daily series (ruling 6)."""
    x = np.asarray(x, dtype=float)
    if x.size < 3 or not np.any(x):
        return float("nan")
    se = max(float(np.std(x, ddof=1)) / math.sqrt(x.size), *(nw_se(x, k) for k in NW_LAGS))
    return float(x.mean() / se) if se > 0 else float("nan")


def iid_t(x: FloatArray) -> float:
    """Per-trade iid t."""
    x = np.asarray(x, dtype=float)
    if x.size < 2:
        return float("nan")
    sd = float(np.std(x, ddof=1))
    return float(x.mean() / (sd / math.sqrt(x.size))) if sd > 0 else float("nan")


def p_two(t: float) -> float:
    """Two-sided normal p-value."""
    if not math.isfinite(t):
        return float("nan")
    return 2.0 * (1.0 - NormalDist().cdf(abs(t)))


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values (non-finite p counted as 1)."""
    items = sorted((p if math.isfinite(p) else 1.0, k) for k, p in ps.items())
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def daily_series(day: IntArray, vals: FloatArray, cal: IntArray) -> FloatArray:
    """Values summed per calendar session, zero on sessions without a trade."""
    out = np.zeros(cal.size)
    if day.size:
        idx = np.searchsorted(cal, day)
        if np.any(idx >= cal.size) or np.any(cal[np.minimum(idx, cal.size - 1)] != day):
            msg = "trade day not on the calendar"
            raise ValueError(msg)
        np.add.at(out, idx, vals)
    return out


def fin(x: float | None) -> float | None:
    """Rounded float, or None when missing or not finite."""
    if x is None:
        return None
    return round(float(x), 6) if math.isfinite(float(x)) else None


def window_stats(tr: Trades, cal: IntArray) -> dict[str, Any]:
    """Aggregates of one arm in one window (ruling 6)."""
    n = int(tr.day.size)
    net = tr.net
    daily = daily_series(tr.day, net, cal)
    years = np.array([from_eday(int(k)).year for k in tr.day], dtype=np.int64)
    mean_cost = float(tr.cost.mean()) if n else float("nan")
    out: dict[str, Any] = {
        "trades": n,
        "sessions": int(cal.size),
        "trade_sessions": int(np.unique(tr.day).size),
        "gross_bp_per_trade": fin(tr.gross.mean()) if n else None,
        "net_bp_per_trade": fin(net.mean()) if n else None,
        "gross_over_round_trip": fin(tr.gross.mean() / mean_cost) if n else None,
        "daily_net_floored_t": fin(floored_t(daily)),
        "daily_gross_floored_t": fin(floored_t(daily_series(tr.day, tr.gross, cal))),
        "daily_mean_net_bp": fin(daily.mean()),
        "trade_net_iid_t": fin(iid_t(net)),
        "stress_net_bp_per_trade": fin(tr.stress_net.mean()) if n else None,
        "stress_daily_floored_t": fin(floored_t(daily_series(tr.day, tr.stress_net, cal))),
        "info_net_share_costed_bp_per_trade": (
            fin((tr.gross - tr.cost_info).mean()) if n else None
        ),
        "hit_rate": fin(float(np.mean(net > 0))) if n else None,
        "net_sd_bp": fin(float(np.std(net, ddof=1))) if n > 1 else None,
        "long_spread_trades": int(np.sum(tr.pos > 0)),
        "short_spread_trades": int(np.sum(tr.pos < 0)),
        "net_sum_bp": fin(net.sum()),
    }
    total = float(net.sum())
    top5 = float(np.sort(net)[::-1][:BEST_N].sum()) if n else 0.0
    out["top5_trade_share_of_net"] = fin(top5 / total) if n and total != 0 else None
    out["by_year"] = {
        str(y): {
            "trades": int((years == y).sum()),
            "net_bp_per_trade": fin(net[years == y].mean()),
            "net_sum_bp": fin(net[years == y].sum()),
        }
        for y in sorted(set(years.tolist()))
    }
    shares = (
        [float(net[years == y].sum()) / total for y in set(years.tolist())] if total > 0 else []
    )
    out["max_year_share_of_net"] = fin(max(shares)) if shares else None
    if n:
        dsum = pd.Series(net).groupby(tr.day).sum()
        best = set(dsum.sort_values(ascending=False).index[:BEST_N].tolist())
        rest = np.array([d not in best for d in tr.day])
        out["net_ex_best5_sessions_sum_bp"] = fin(net[rest].sum())
    else:
        out["net_ex_best5_sessions_sum_bp"] = None
    return out


def split(tr: Trades, cal: IntArray) -> dict[str, tuple[Trades, IntArray]]:
    """Trades and calendar of each window."""
    out: dict[str, tuple[Trades, IntArray]] = {}
    for name, (lo, hi) in WINDOWS.items():
        cm = (cal >= eday(lo)) & (cal <= eday(hi))
        tm = (tr.day >= eday(lo)) & (tr.day <= eday(hi))
        out[name] = (tr.subset(tm), cal[cm])
    return out


def subperiods(tr: Trades) -> dict[str, Any]:
    """Development sub-period means (ruling 6)."""
    years = np.array([from_eday(int(k)).year for k in tr.day], dtype=np.int64)
    out: dict[str, Any] = {}
    for name, (a, b) in SUBPERIODS.items():
        m = (years >= a) & (years <= b) & (tr.day <= eday(WINDOWS["development"][1]))
        out[name] = {
            "trades": int(m.sum()),
            "net_bp_per_trade": fin(tr.net[m].mean()) if m.any() else None,
        }
    return out


def l0_gate(dev: Mapping[str, Any], subs: Mapping[str, Any]) -> dict[str, Any]:
    """L0 gate on development (ruling 7)."""
    n = int(dev["trades"])
    net = dev["net_bp_per_trade"]
    sd = dev["net_sd_bp"]
    ratio = dev["gross_over_round_trip"]
    t = dev["daily_net_floored_t"]
    n_val = n / DEV_YEARS * 4.0
    mde = 2.0 * sd / math.sqrt(n_val) if (sd is not None and n_val > 0) else None
    pos_sub = sum(
        1 for v in subs.values() if v["net_bp_per_trade"] is not None and v["net_bp_per_trade"] > 0
    )
    rules = {
        "dev_trades_ge_100": n >= MIN_DEV_TRADES,
        "floored_t_ge_2": t is not None and t >= T_GATE,
        "subperiods_2_of_3": pos_sub >= 2,
        "gross_ge_3x_round_trip": ratio is not None and ratio >= GROSS_MULTIPLE,
        "val_mde_le_dev_net": mde is not None and net is not None and mde <= net,
    }
    return {
        "rules": rules,
        "validation_mde_bp_per_trade": fin(mde),
        "positive_subperiods": pos_sub,
        "pass": all(rules.values()),
    }


def admission(stats: Mapping[str, Mapping[str, Any]], corr_eom: float) -> dict[str, Any]:
    """Book admission (ruling 8)."""
    dev, val, rec = stats["development"], stats["validation"], stats["recent"]

    def pos(x: Any) -> bool:
        return x is not None and x > 0

    rules = {
        "dev_net_gt_0": pos(dev["net_bp_per_trade"]),
        "val_net_gt_0": pos(val["net_bp_per_trade"]),
        "dev_floored_t_ge_1": (
            dev["daily_net_floored_t"] is not None and dev["daily_net_floored_t"] >= ADMIT_T
        ),
        "dev_ex_best5_gt_0": pos(dev["net_ex_best5_sessions_sum_bp"]),
        "val_ex_best5_gt_0": pos(val["net_ex_best5_sessions_sum_bp"]),
        "dev_max_year_share_le_40pct": (
            dev["max_year_share_of_net"] is not None
            and dev["max_year_share_of_net"] <= ADMIT_DEV_SHARE
        ),
        "val_max_year_share_le_60pct": (
            val["max_year_share_of_net"] is not None
            and val["max_year_share_of_net"] <= ADMIT_VAL_SHARE
        ),
        "abs_corr_eom1_lt_0_3": math.isfinite(corr_eom) and abs(corr_eom) < ADMIT_CORR,
        "recent_net_gt_0": pos(rec["net_bp_per_trade"]),
    }
    return {
        "rules": rules,
        "corr_eom1_dev_val": fin(corr_eom),
        "book_candidate": all(rules.values()),
    }


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN if either is constant)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.size < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def eom_proxy(cal: IntArray, zn: RootData) -> FloatArray:
    """Daily gross of the EOM-1 proxy (ruling 8): long ZN from E-3 to E at the 15:00 marks."""
    p15 = zn.pb[:, MARK_1500 - M0]
    last = month_last(cal)
    out = np.zeros(cal.size)
    for e_idx in np.flatnonzero(last):
        for s in range(max(e_idx - 2, 1), e_idx + 1):
            same = zn.front[s] == zn.front[s - 1]
            if same and np.isfinite(p15[s]) and np.isfinite(p15[s - 1]):
                out[s] = -float(dy_bp(p15[s - 1], p15[s], "ZN"))
    return out


# ---------------------------------------------------------------------------------------------
# Driver
# ---------------------------------------------------------------------------------------------


def arm_result(tr: Trades, cal: IntArray, eom: FloatArray) -> dict[str, Any]:
    """Every window's aggregates, gates and the EOM-1 correlation of one arm."""
    parts = split(tr, cal)
    stats = {k: window_stats(t, c) for k, (t, c) in parts.items()}
    subs = subperiods(parts["development"][0])
    dv = (cal >= eday(WINDOWS["development"][0])) & (cal <= eday(WINDOWS["validation"][1]))
    c = corr(daily_series(tr.day, tr.net, cal)[dv], eom[dv])
    return {
        "windows": stats,
        "subperiods": subs,
        "l0": l0_gate(stats["development"], subs),
        "admission": admission(stats, c),
        "dev_p_two_sided": fin(p_two(stats["development"]["daily_net_floored_t"] or math.nan)),
    }


def block_info(tr: Trades, cal: IntArray) -> dict[str, Any]:
    """H1 net by entry block in each window (ruling 17, information)."""
    blocks = {
        "0841-1059": (0, 11 * 60),
        "1100-1259": (11 * 60, 13 * 60),
        "1300-1444": (13 * 60, 1440),
    }
    out: dict[str, Any] = {}
    for name, (lo, hi) in blocks.items():
        sub = tr.subset((tr.minute >= lo) & (tr.minute < hi))
        out[name] = {
            w: {
                "trades": int(t.day.size),
                "net_bp_per_trade": fin(t.net.mean()) if t.day.size else None,
            }
            for w, (t, _) in split(sub, cal).items()
        }
    return out


def run() -> dict[str, Any]:
    """Load, screen both cards and return the results dictionary."""
    cal = zn_calendar()
    rolls = load_rolls()
    cals = load_calendars()
    costs = load_costs()
    data = {r: load_root(r, cal, rolls) for r in ROOTS}
    for rd in data.values():
        check_sealed(cal[rd.usable])
    n = cal.size
    days = [from_eday(int(k)) for k in cal]
    bad_day = excluded_days(cal, cals)
    last = month_last(cal)

    # ------------------------------------------------------------------ XFLOW-1
    era_mask = np.zeros((n, len(ROOTS)), dtype=bool)
    for s in range(n):
        for r in era_roots(int(cal[s])):
            era_mask[s, RIDX[r]] = True
    usable = np.column_stack([data[r].usable for r in ROOTS])
    rolling = np.column_stack([data[r].roll for r in ROOTS])
    strip_ok = np.all(usable | ~era_mask, axis=1)
    no_roll = ~np.any(rolling & era_mask, axis=1)
    sess_ok = strip_ok & no_roll & ~bad_day
    intervals = [exclusion_intervals(days[s], bool(last[s]), cals) for s in range(n)]
    est_ok = np.array([[not touches(t - 10, t, iv) for t in GRID] for iv in intervals])
    dy, flow = xflow_bars(data)
    era_valid = np.all(
        (np.isfinite(dy) & np.isfinite(flow)) | ~era_mask[:, None, :], axis=2
    )  # (N, G)
    est_ok &= era_valid & sess_ok[:, None]
    z, e, e_sd = xflow_model(dy, flow, era_mask, sess_ok, est_ok)
    trig = xflow_triggers(z, e, e_sd) & era_mask[:, None, :] & sess_ok[:, None, None]
    xf_arms: dict[str, Trades] = {}
    for arm, hold in (("H1", 10), ("S1", 30)):
        ok = np.array([[not touches(t - 10, t + 1 + hold, iv) for t in GRID] for iv in intervals])
        xf_arms[arm] = xflow_trades(trig, e, ok & sess_ok[:, None], cal, data, costs, hold)
    xf_arms["S2"] = xf_arms["H1"].subset(xf_arms["H1"].root == RIDX["ZN"])

    # ------------------------------------------------------------------ EVBETA-1
    ev_ok = ~bad_day & np.all(np.column_stack([data[r].usable for r in ("ZF", *EV_ROOTS)]), axis=1)
    ev_sets = [
        evbeta_events(cal, data, cals.bls0830, 8 * 60 + 30, ev_ok),
        evbeta_events(cal, data, cals.rel1000, 10 * 60, ev_ok),
    ]
    ev_arms: dict[str, list[Trades]] = {"H1": [], "S1": []}
    ev_counts: dict[str, Any] = {}
    for es in ev_sets:
        _, u, w = evbeta_model(es.m, es.dy5, es.eod)
        ev_arms["H1"].append(evbeta_trades(es, u, w, cal, data, costs, MARK_1500))
        ev_arms["S1"].append(evbeta_trades(es, u, w, cal, data, costs, None))
        ev_counts[f"{es.time // 60:02d}{es.time % 60:02d}"] = {
            "events": int(es.s.size),
            "events_with_weight": int(np.any(np.isfinite(w) & (w > 0), axis=1).sum()),
            "mean_weight": fin(float(np.nanmean(w))) if np.isfinite(w).any() else None,
        }
    ev_final = {k: concat_trades(v) for k, v in ev_arms.items()}

    eom = eom_proxy(cal, data["ZN"])
    res_xf = {a: arm_result(t, cal, eom) for a, t in xf_arms.items()}
    res_ev = {a: arm_result(t, cal, eom) for a, t in ev_final.items()}
    for res in (res_xf, res_ev):
        secs = {
            a: (math.nan if r["dev_p_two_sided"] is None else r["dev_p_two_sided"])
            for a, r in res.items()
            if a != "H1"
        }
        for a, p in holm(secs).items():
            res[a]["holm_p_secondaries_dev"] = fin(p)
    trig_count = {
        w: int(trig[(cal >= eday(lo)) & (cal <= eday(hi))].sum()) for w, (lo, hi) in WINDOWS.items()
    }
    by_root = {
        r: {
            w: int(t.day.size)
            for w, (t, _) in split(xf_arms["H1"].subset(xf_arms["H1"].root == RIDX[r]), cal).items()
        }
        for r in ROOTS
    }
    return {
        "run_id": RUN_ID,
        "build": BUILD,
        "cost_id": COST_ID,
        "order_dv01_k": K_DV01,
        "meta": {
            "calendar_sessions": int(n),
            "first_session": str(from_eday(int(cal[0]))),
            "max_session_loaded": str(from_eday(int(cal.max()))),
            "sealed_before": str(SEAL),
            "whole_day_excluded": int(bad_day.sum()),
            "panel_front_mismatch_sessions": {r: data[r].mismatch for r in ROOTS},
            "usable_sessions": {r: int(data[r].usable.sum()) for r in ROOTS},
            "roll_sessions": {r: int((data[r].roll & data[r].usable).sum()) for r in ROOTS},
            "xflow_eligible_sessions": int(sess_ok.sum()),
            "xflow_estimation_bars": int(est_ok.sum()),
            "xflow_sessions_with_model": int(np.any(np.isfinite(z), axis=(1, 2)).sum()),
            "xflow_triggers": trig_count,
            "xflow_h1_trades_by_root": by_root,
            "evbeta_events": ev_counts,
        },
        "XFLOW-1": {**res_xf, "info_h1_by_entry_block": block_info(xf_arms["H1"], cal)},
        "EVBETA-1": res_ev,
    }


def concat_trades(parts: Sequence[Trades]) -> Trades:
    """Concatenate trades and sort by day and entry minute."""
    fields = ("day", "minute", "root", "pos", "gross", "cost", "cost_info", "stress")
    cat = {f: np.concatenate([getattr(p, f) for p in parts]) for f in fields}
    order = np.lexsort((cat["minute"], cat["day"]))
    return Trades(**{f: v[order] for f, v in cat.items()})


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """Rows for ``trials.jsonl`` (schema of the earlier L0 screens)."""
    rows: list[dict[str, Any]] = []
    metrics = (
        ("trades", "count", "trades"),
        ("gross_bp_per_trade", "bp", "gross_bp_per_trade"),
        ("net_bp_per_trade", "bp", "net_bp_per_trade"),
        ("gross_over_round_trip", "ratio", "gross_over_round_trip"),
        ("daily_net_floored_t", "t", "daily_net_floored_t"),
        ("tick_stress_net_bp_per_trade", "bp", "stress_net_bp_per_trade"),
        ("daily_mean_net_bp", "bp", "daily_mean_net_bp"),
    )
    for card in ("XFLOW-1", "EVBETA-1"):
        for arm, r in res[card].items():
            if arm.startswith("info"):
                continue
            cid = f"{card}/{arm}/{BUILD}"
            note = f"L0 batch 43 screen B (Claude); rulings in L0/claude/{BUILD}/REPORT.md; {card}"

            def row(
                sample: str, metric: str, value: float | None, unit: str, n_obs: int
            ) -> dict[str, Any]:
                return {
                    "candidate_id": cid,  # noqa: B023
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": value,
                    "unit": unit,
                    "n_obs": n_obs,
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok",
                    "note": note,  # noqa: B023
                }

            for w, st in r["windows"].items():
                nn = int(st["trades"])
                for metric, unit, key in metrics:
                    v = st[key]
                    if v is not None:
                        rows.append(row(w, metric, float(v), unit, nn))
            ndev = int(r["windows"]["development"]["trades"])
            rows.append(row("development", "l0_pass", float(r["l0"]["pass"]), "bool", ndev))
            if r["admission"]["corr_eom1_dev_val"] is not None:
                rows.append(
                    row(
                        "development",
                        "corr_eom1_proxy",
                        float(r["admission"]["corr_eom1_dev_val"]),
                        "corr",
                        ndev,
                    )
                )
            if arm == "H1":
                rows.append(
                    row(
                        "development",
                        "book_candidate",
                        float(r["admission"]["book_candidate"]),
                        "bool",
                        ndev,
                    )
                )
                rows.append(
                    row(
                        "recent",
                        "recent_net_gt_0",
                        float(r["admission"]["rules"]["recent_net_gt_0"]),
                        "bool",
                        int(r["windows"]["recent"]["trades"]),
                    )
                )
            elif r.get("holm_p_secondaries_dev") is not None:
                rows.append(
                    row("development", "holm_p", float(r["holm_p_secondaries_dev"]), "p", ndev)
                )
    return rows


def main() -> None:
    """Run the screen and write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    res = run()
    res["code_sha256"] = code
    (OUT / "results.json").write_text(json.dumps(res, indent=1, sort_keys=False) + "\n")
    rows = trial_rows(res, code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


if __name__ == "__main__":
    main()
