"""Causal building blocks for XA-1. Day i uses only days before i.

Returns are in price bps for the leader and yield bp per unit long for the
Treasury future (price bps / duration, positive when the future's price rises).
"""

from __future__ import annotations

import datetime as dt
import math
from dataclasses import dataclass
from pathlib import Path
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.studies import xa1

NY = ZoneInfo("America/New_York")
MONTH = {"H": 3, "M": 6, "U": 9, "Z": 12}
TN_FROM = dt.date(2016, 1, 12)

K0 = 95  # 08:35, minutes after 07:00
K1 = 475  # 14:55
FOMC_LO = 419  # 13:59
FOMC_HI = 450  # 14:30
N_MIN = 540  # 07:00 .. 15:59
BETA_DAYS = 20
MIN_DAYS = 10
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
FACE = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
FALLBACK_TICK = {
    "ZT": 1 / 256,
    "ZF": 1 / 128,
    "ZN": 1 / 64,
    "TN": 1 / 64,
    "ZB": 1 / 32,
    "UB": 1 / 32,
}


def prev_sum(a: np.ndarray, window: int) -> np.ndarray:
    """Sum of the previous ``window`` entries, excluding today."""
    total = np.empty(len(a) + 1, dtype=float)
    total[0] = 0.0
    np.cumsum(a, out=total[1:])
    i = np.arange(len(a))
    left = np.maximum(i - window, 0)
    return total[i] - total[left]


def price_return_bps(ffclose: np.ndarray, lag: int) -> np.ndarray:
    """L-minute price return in bps at clock k: close of k-1 over close of k-L-1.

    ``ffclose`` columns are minute starts. The value at k uses no bar that
    starts at k or later.
    """
    out = np.full(ffclose.shape, np.nan)
    if lag + 1 >= ffclose.shape[1]:
        return out
    num = ffclose[:, lag:-1]
    den = ffclose[:, : -(lag + 1)]
    with np.errstate(invalid="ignore", divide="ignore"):
        out[:, lag + 1 :] = np.where(den > 0, 1e4 * (num / den - 1.0), np.nan)
    return out


def rolling_beta(
    x: np.ndarray, y: np.ndarray, window: int = BETA_DAYS, min_days: int = MIN_DAYS
) -> np.ndarray:
    """OLS slope of y on x with an intercept, using the previous ``window`` days.

    x and y are (days, clocks). NaN clocks are left out. Day i does not enter
    day i's slope. NaN unless at least ``min_days`` days and a positive x-variance.
    """
    ok = np.isfinite(x) & np.isfinite(y)
    xz = np.where(ok, x, 0.0)
    yz = np.where(ok, y, 0.0)
    n = ok.sum(axis=1).astype(float)
    sx, sy = xz.sum(1), yz.sum(1)
    sxx, sxy = (xz * xz).sum(1), (xz * yz).sum(1)
    flag = (n > 0).astype(float)
    rn, rsx, rsy = prev_sum(n, window), prev_sum(sx, window), prev_sum(sy, window)
    rsxx, rsxy = prev_sum(sxx, window), prev_sum(sxy, window)
    rdays = prev_sum(flag, window)
    den = rn * rsxx - rsx * rsx
    beta = np.full(len(n), np.nan)
    good = (rdays >= min_days) & (rn >= min_days) & (den > 0)
    beta[good] = (rn[good] * rsxy[good] - rsx[good] * rsy[good]) / den[good]
    return beta


def rolling_sd(g: np.ndarray, window: int = BETA_DAYS, min_days: int = MIN_DAYS) -> np.ndarray:
    """Sample standard deviation of ``g`` over the previous ``window`` days.

    ``g`` is (days, clocks) with NaN off the decision clocks. Today is excluded.
    """
    ok = np.isfinite(g)
    gz = np.where(ok, g, 0.0)
    n = ok.sum(1).astype(float)
    s = gz.sum(1)
    sq = (gz * gz).sum(1)
    flag = (n > 0).astype(float)
    rn, rs, rsq = prev_sum(n, window), prev_sum(s, window), prev_sum(sq, window)
    rdays = prev_sum(flag, window)
    var = np.full(len(n), np.nan)
    good = (rdays >= min_days) & (rn >= 2)
    var[good] = (rsq[good] - rs[good] ** 2 / rn[good]) / (rn[good] - 1.0)
    sd = np.sqrt(np.where(var > 0, var, np.nan))
    return sd


def beta_columns(lag: int) -> np.ndarray:
    """Non-overlapping decision clocks: 08:35, 08:35+L, ... up to 14:55."""
    ks = np.arange(K0, K1 + 1)
    return ks[(ks - K0) % lag == 0]


def decision_use(n_days: int, fomc: np.ndarray) -> np.ndarray:
    """True at 08:35-14:55, false on 13:59-14:30 of scheduled FOMC days."""
    use = np.zeros((n_days, N_MIN), dtype=bool)
    use[:, K0 : K1 + 1] = True
    use[fomc, FOMC_LO : FOMC_HI + 1] = False
    return use


def gap_z(
    beta: np.ndarray, x_bps: np.ndarray, y_bp: np.ndarray, use: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Gap in yield bp, its trailing z-score, and the trailing standard deviation."""
    g = beta[:, None] * x_bps - y_bp
    g = np.where(use & np.isfinite(g), g, np.nan)
    sd = rolling_sd(g)
    with np.errstate(invalid="ignore", divide="ignore"):
        z = g / sd[:, None]
    return g, z, sd


def forward_bp(open_: np.ndarray, ffclose: np.ndarray, h: int, duration: float) -> np.ndarray:
    """Yield bp per unit long from the open of k to the open of k+h (else last close)."""
    out = np.full(open_.shape, np.nan)
    if h <= 0 or h >= open_.shape[1]:
        return out
    nxt = open_[:, h:]
    fallback = ffclose[:, h - 1 : -1]
    exit_ = np.where(np.isfinite(nxt), nxt, fallback)
    with np.errstate(invalid="ignore", divide="ignore"):
        raw = np.where(
            (open_[:, :-h] > 0) & np.isfinite(exit_), exit_ / open_[:, :-h] - 1.0, np.nan
        )
    out[:, :-h] = 1e4 * raw / duration
    return out


def stress_bp(open_: np.ndarray, tick: np.ndarray, face: float, duration: float) -> np.ndarray:
    """One tick plus USD 2.50, in yield bp per unit, at each minute's own open."""
    with np.errstate(invalid="ignore", divide="ignore"):
        tick_pbps = np.where(open_ > 0, 1e4 * tick[:, None] / open_, np.nan)
        fee_pbps = np.where(open_ > 0, 1e4 * 2.5 / (open_ / 100.0 * face), np.nan)
    return (tick_pbps + fee_pbps) / duration


def simulate(desired: np.ndarray, h: int) -> np.ndarray:
    """One position at a time. An entry at k blocks k+1 .. k+h-1 that day."""
    taken = np.zeros(desired.shape, dtype=float)
    for i in range(desired.shape[0]):
        idx = np.flatnonzero(desired[i] != 0)
        if idx.size == 0:
            continue
        keep = np.empty(idx.size, dtype=np.int64)
        n = 0
        nxt = 0
        for j in idx:
            if j >= nxt:
                keep[n] = j
                n += 1
                nxt = int(j) + h
        taken[i, keep[:n]] = desired[i, keep[:n]]
    return taken


def day_pnl(
    pos: np.ndarray, fwd: np.ndarray, cost: float | np.ndarray
) -> tuple[np.ndarray, np.ndarray]:
    """Daily sum of net yield bp (0 if no trade) and the per-trade net panel (NaN if flat)."""
    net = pos * fwd - np.abs(pos) * cost
    ok = (pos != 0) & np.isfinite(net)
    day = np.where(ok, net, 0.0).sum(axis=1)
    panel = np.where(ok, net, np.nan)
    return day, panel


def assert_algebra() -> None:
    """Known answers for the rolling sum, the return index and the OLS slope."""
    got = prev_sum(np.array([1.0, 2.0, 3.0, 4.0]), 2)
    if not np.allclose(got, [0.0, 1.0, 3.0, 5.0]):
        msg = f"prev_sum {got}"
        raise RuntimeError(msg)
    close = np.array([[10.0, 10.0, 10.0, 11.0, 11.0, 12.0, 12.0]], dtype=float)
    ret = price_return_bps(close, 5)
    # clock 6 uses close[5] / close[0] - 1
    if not math.isclose(ret[0, 6], 1e4 * (12.0 / 10.0 - 1.0)):
        msg = f"return index {ret[0, 6]}"
        raise RuntimeError(msg)
    x = np.array([[1.0, 2.0], [3.0, 4.0], [5.0, 6.0]], dtype=float)
    y = -0.4 * x + 1.0
    beta = rolling_beta(x, y, window=2, min_days=2)
    if not math.isclose(beta[2], -0.4, rel_tol=0, abs_tol=1e-9):
        msg = f"beta {beta[2]}"
        raise RuntimeError(msg)
    desired = np.zeros((1, 6))
    desired[0, [0, 1, 2, 5]] = 1.0
    taken = simulate(desired, 2)
    if not np.array_equal(np.flatnonzero(taken[0]), np.array([0, 2, 5])):
        msg = f"simulate {np.flatnonzero(taken[0])}"
        raise RuntimeError(msg)


def trading_days() -> list[dt.date]:
    """Regular sessions with a bar at or after 14:59 on the session's own date."""
    s = xa1.sessions()
    ok = s["regular"].to_numpy() & (s["last_hm_own_date"].to_numpy() >= "14:59")
    return sorted(pd.to_datetime(s.loc[ok, "session_date"]).dt.date)


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date | None:
    """Last weekday of the month before expiry, or None if the symbol is not a quarter code."""
    if len(sym) <= len(root) or sym[len(root)] not in MONTH:
        return None
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, MONTH[sym[len(root)]] - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def contract_ids(root: str, days: list[dt.date]) -> dict[dt.date, int]:
    """Front, or the second from the front's first-notice day. TN only from 2016-01-12."""
    rolls = pd.read_parquet(xa1.study_dir() / "rolls.parquet")
    rolls = rolls[rolls["root"] == root].copy()
    rolls["d"] = pd.to_datetime(rolls["session_date"]).dt.date
    rolls = rolls.drop_duplicates("d").set_index("d")
    out: dict[dt.date, int] = {}
    for d in days:
        if root == "TN" and d < TN_FROM:
            continue
        if d not in rolls.index or pd.isna(rolls.loc[d, "front_id"]):
            continue
        sym = str(rolls.loc[d, "front_symbol"])
        iid = rolls.loc[d, "front_id"]
        notice = first_notice(sym, root, d)
        if notice is not None and notice <= d and not pd.isna(rolls.loc[d, "second_id"]):
            iid = rolls.loc[d, "second_id"]
        if not pd.isna(iid):
            out[d] = int(iid)
    return out


@dataclass(frozen=True, slots=True)
class Panel:
    """One contract's minute grid, rows aligned to the master trading-day list."""

    root: str
    open: np.ndarray
    ffclose: np.ndarray
    tick: np.ndarray
    n_dup: int
    n_fallback_tick: int


def _instrument_rows() -> pd.DataFrame:
    """Instrument tick bands, read once per process."""
    if not hasattr(_instrument_rows, "frame"):
        frame = pd.read_parquet(
            xa1.study_dir() / "instruments.parquet",
            columns=["instrument_id", "min_price_increment", "first_seen", "last_seen"],
        )
        _instrument_rows.frame = frame  # type: ignore[attr-defined]
    return _instrument_rows.frame  # type: ignore[attr-defined]


def _ticks(ids: dict[dt.date, int], days: list[dt.date], root: str) -> tuple[np.ndarray, int]:
    """Tick valid on each day for the traded instrument. Fallback count is the second value."""
    want = set(ids.values())
    ins = _instrument_rows()
    ins = ins[ins["instrument_id"].isin(want)]
    bands: dict[int, list[tuple[dt.date, dt.date, float]]] = {}
    for iid, tick, a, b in zip(
        ins["instrument_id"],
        ins["min_price_increment"],
        ins["first_seen"],
        ins["last_seen"],
        strict=True,
    ):
        bands.setdefault(int(iid), []).append(
            (pd.Timestamp(a).date(), pd.Timestamp(b).date(), float(tick))
        )
    out = np.empty(len(days))
    miss = 0
    for i, d in enumerate(days):
        iid = ids.get(d)
        hit: tuple[dt.date, float] | None = None
        if iid is not None:
            for a, b, tick in bands.get(iid, []):
                if a <= d <= b and (hit is None or a >= hit[0]):
                    hit = (a, tick)
        if hit is None:
            miss += 1
            out[i] = FALLBACK_TICK[root]
        else:
            out[i] = hit[1]
    return out, miss


def _minute_index(ts: pd.Series) -> tuple[pd.Series, np.ndarray]:
    """New York calendar date and minutes after 07:00 for UTC timestamps."""
    ny = pd.to_datetime(ts, utc=True).dt.tz_convert(NY)
    k = (ny.dt.hour * 60 + ny.dt.minute - 420).to_numpy()
    return ny.dt.date, np.asarray(k)


def build_rate(root: str, days: list[dt.date]) -> Panel:
    """Open and forward-filled close of the traded contract. Non-positive prices are missing."""
    ids = contract_ids(root, days)
    raw = xa1.bars_1m(root)
    session = pd.to_datetime(raw["session_date"]).dt.date
    want = session.map(ids)
    raw = raw.loc[want.to_numpy() == raw["instrument_id"].to_numpy()].copy()
    ny_date, k = _minute_index(raw["ts"])
    keep = (ny_date.to_numpy() == session.loc[raw.index].to_numpy()) & (k >= 0) & (k < N_MIN)
    raw, k = raw.loc[keep], k[keep]
    row = {d: i for i, d in enumerate(days)}
    mapped = pd.to_datetime(raw["session_date"]).dt.date.map(row)
    ok = mapped.notna().to_numpy()
    raw, k, ri = raw.loc[ok], k[ok], mapped.to_numpy()[ok].astype(np.int64)
    vol = raw["volume"].to_numpy()
    order = np.argsort(np.nan_to_num(vol), kind="mergesort")
    ri, k = ri[order], k[order]
    n_dup = int(len(ri) - len(np.unique(ri * N_MIN + k)))
    shape = (len(days), N_MIN)
    op = np.full(shape, np.nan)
    cl = np.full(shape, np.nan)
    op[ri, k] = raw["open"].to_numpy()[order]
    cl[ri, k] = raw["close"].to_numpy()[order]
    op[~(op > 0)] = np.nan
    cl[~(cl > 0)] = np.nan
    tick, miss = _ticks(ids, days, root)
    return Panel(root, op, pd.DataFrame(cl).ffill(axis=1).to_numpy(), tick, n_dup, miss)


def build_leader(root: str, days: list[dt.date]) -> Panel:
    """Close of the previous day's most-traded outright, on the master day index."""
    raw = xa1.xbars_1m(root)
    session = pd.to_datetime(raw["session_date"]).dt.date
    ny_date, k = _minute_index(raw["ts"])
    keep = (ny_date.to_numpy() == session.to_numpy()) & (k >= 0) & (k < N_MIN)
    raw, k = raw.loc[keep], k[keep]
    row = {d: i for i, d in enumerate(days)}
    mapped = pd.to_datetime(raw["session_date"]).dt.date.map(row)
    ok = mapped.notna().to_numpy()
    raw, k, ri = raw.loc[ok], k[ok], mapped.to_numpy()[ok].astype(np.int64)
    order = np.argsort(np.nan_to_num(raw["volume"].to_numpy()), kind="mergesort")
    ri, k = ri[order], k[order]
    n_dup = int(len(ri) - len(np.unique(ri * N_MIN + k)))
    cl = np.full((len(days), N_MIN), np.nan)
    cl[ri, k] = raw["close"].to_numpy()[order]
    cl[~(cl > 0)] = np.nan
    tick = np.full(len(days), np.nan)
    return Panel(root, cl, pd.DataFrame(cl).ffill(axis=1).to_numpy(), tick, n_dup, 0)


def features(
    x_ff: np.ndarray, y_ff: np.ndarray, duration: float, fomc: np.ndarray, lag: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Beta, z, trailing sd, leader return in bps and target return in yield bp.

    Beta is fit on non-overlapping clocks of the previous 20 days. z uses the
    gap at every decision clock. Scheduled FOMC days drop 13:59-14:30.
    """
    x = price_return_bps(x_ff, lag)
    y = price_return_bps(y_ff, lag) / duration
    cols = beta_columns(lag)
    xb, yb = x[:, cols].copy(), y[:, cols].copy()
    skip = (cols >= FOMC_LO) & (cols <= FOMC_HI)
    if np.any(skip):
        block = fomc[:, None] & skip[None, :]
        xb[block] = np.nan
        yb[block] = np.nan
    beta = rolling_beta(xb, yb)
    _g, z, sd = gap_z(beta, x, y, decision_use(len(fomc), fomc))
    return beta, z, sd, x, y


def calendar_sets(repo: str) -> tuple[set[dt.date], set[dt.date]]:
    """Scheduled FOMC statement dates and BLS 08:30 release dates."""
    base = Path(repo)
    fomc = pd.read_csv(base / "configs" / "calendars" / "fomc_events.csv")
    rel = pd.read_csv(base / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    statements = set(pd.to_datetime(fomc.loc[fomc["scheduled"] == 1, "date"]).dt.date)
    releases = set(pd.to_datetime(rel["date"]).dt.date)
    return statements, releases
