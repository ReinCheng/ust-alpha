"""AGG-1 L0 screen (Claude): one netted position from every weak intraday edge (batch 11, card I6).

Card and fixed rules: ``research/signals/L0/batch_2026-12-07_intraday.md`` (card I6, "Rules for
every screen"). Development sessions only (2010-06-07..2018-12-31, filtered on load).

Run: ``USTALPHA_DATA_DIR=<repo>/data/studies/l0b11 uv run --locked python
research/signals/L0/claude/agg1/agg1.py``. Writes ``results.json`` and ``trials.jsonl`` next to this
file: aggregates only, no price levels, no cost parameters.

Grid. Rows are trading days: sessions whose front ZN has a one-minute bar starting at or after 14:59
New York on the session's own date (SEAS-1/OFI-1 convention). Columns are one-minute bars by start
minute k after 07:00 New York (k = 0..539); bar k closes, and is known, at 07:00 + k + 1. Every root
uses its own front contract of the session (the extract holds only that contract); closes are
forward-filled inside the day. A decision at the close of bar k fills at the close of bar k + 1 (the
batch's one-minute delay). Decisions run k = 89..477 (closes 08:30..14:58); the last fill is at
14:59 and every position is closed at the close of bar 479 (15:00).

Components (frozen definitions; each gives a position path p_c[k] in {-1, 0, +1}, the position
its registered rule would hold after deciding at bar k, one position at a time, cut at 14:58):

(a) XA-1, beta = 0 contrast (ZN's own reversal): g = -(5-minute yield-bp return to k); z = g over
    its sd at the decision clocks of the previous 20 days (>= 10 days, > 50 values); clocks 08:35..
    14:55, none 13:59..14:30 on FOMC statement days; |z| >= 2 -> sign(g) for 5 minutes.
(b) SEAS-1: at the 14:30 close, sign(price at 14:30 / previous trading day's 15:00 close - 1) in the
    same contract, held to 15:00.
(c) OFI-1b (frozen v01 signal): mean over ZT ZF ZN ZB UB (at least 4 present) of each contract's
    10-minute tick-rule signed volume over its trailing 20-day same-clock RMS (>= 10 days); clocks
    08:35..14:55, none 13:59..14:55 on scheduled FOMC days; |score| >= 3 -> -sign(score), 10
    minutes. OFI-1b traded ZF; here the strip signal is used for the traded root.
(d) CRV-1 H1 mapped to one leg: m = 60-minute yield-bp return of the long leg minus that of ZT
    (2s10s for ZN; for ZF the 2s5s structure, where ZF is the long leg); z over its sd at the clocks
    of the previous 20 days (>= 10); clocks as (a); |z| >= 2 -> -sign(z) on the long leg, 60 min.
(e) VOLREV-1 (card I3): at 15-minute closes 09:00..14:30, outside the 10 minutes after an event
    (08:30 BLS release, 10:00 every day as a proxy for 10:00 releases the extract has no calendar
    for, the coupon auction close, the FOMC statement): |15-minute return| > 1.5 sd (same clock,
    previous 20 days, >= 10) and relative volume (15-minute volume over its same-clock median of the
    previous 20 days) < 0.8 -> fade, > 2.0 -> follow; 30 minutes.

Forecast. y[k] = traded root's yield-bp return from the fill (close of k + 1) to the next minute's
close (k + 2): the P&L of one unit held after deciding at k. Each January from 2012 the slope b_c of
y on p_c (through the origin, all decision minutes of the earlier years, so b_c is the expected
one-minute return while the rule is in position) is refitted; f_c = b_c p_c in bp per minute; the
aggregate forecast is F = sum f_c. Target: w = clip(F / (lambda sigma^2), -3, 3), sigma = sd of the
traded root's one-minute yield-bp returns over the 30 minutes to k (floored at the training years'
1st percentile), lambda = median |F / sigma^2| over the training years' minutes with F != 0 (so
median |w| = 1 there). Each component alone goes through the same machinery with its own lambda.

Position. Start flat; at each decision trade to w only if |w - current| > band (units of USD 3k
DV01); flat at 15:00. P&L in yield bp per USD 3k DV01 unit; cost: every unit traded is one desk-v1
order at USD 3k DV01 (a change of 1.5 units pays 1.5 orders). Stress: half of one tick plus USD
1.25 per contract per unit order (one tick + USD 2.50 per round trip). EXEC-1 sensitivity: the
per-order cost lowered by a flat saving (floored at zero). Statistics on the daily series of
the out-of-sample years 2012-2018 (Newey-West t, lag floor(4 (T/100)^(2/9))).
"""

import hashlib
import json
import math
import warnings
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats as sps

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta.engine import DURATION as ENGINE_DURATION

type FloatArray = npt.NDArray[np.float64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261207"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development-walkforward-2012-2018"
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
FIRST_YEAR: Final = 2012
LAST_YEAR: Final = 2018
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2012 (2010-12 out of sample)": (2012, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
DECISION_K: Final = 3.0
N_MIN: Final = 540  # bar starts 07:00 .. 15:59 New York
K_DEC0: Final = 89  # bar closing 08:30
K_DEC1: Final = 477  # bar closing 14:58 (fill 14:59)
K_EXIT: Final = 479  # bar closing 15:00
STRIP: Final = ("ZT", "ZF", "ZN", "ZB", "UB")
# Duration proxies: engine.py for the traded roots; ZT (absent there) from CRV-1's registration.
DURATION: Final[dict[str, float]] = {**ENGINE_DURATION, "ZT": 1.9}
TICK_POINTS: Final[dict[str, float]] = {"ZF": 1 / 128, "ZN": 1 / 64}
FACE_USD: Final = 100_000.0
FEE_USD_PER_ORDER: Final = 1.25
CLIP: Final = 3.0
SIGMA_WINDOW: Final = 30
SIGMA_FLOOR_Q: Final = 0.01
BANDS: Final = (0.5, 1.0, 2.0)
EXEC_SAVINGS_BP: Final[dict[str, float]] = {
    "exec1_estimate_0.026": 0.0261,
    "exec1_confirm_0.030": 0.0300,
    "exec1_review_net_passive_0.013": 0.013,
}
COMPONENTS: Final = ("xa1_reversal", "seas1_close", "ofi1b_strip_fade", "crv1_curve_fade",
                     "volrev1")  # fmt: skip
LONG_LEG_CURVE: Final[dict[str, str]] = {"ZN": "2s10s (ZT, ZN)", "ZF": "2s5s (ZT, ZF)"}
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
VALIDATION_YEARS: Final = 4.0


def clock(hh: int, mm: int) -> int:
    """Grid index k of the bar that closes at hh:mm New York."""
    return hh * 60 + mm - 420 - 1


# ---------------------------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """Dense day x minute arrays of one root's front contract."""

    root: str
    close: FloatArray  # forward-filled inside the day
    vol: FloatArray
    net: FloatArray  # tick-rule signed volume (buy - sell); 0 without a flow row
    iid: npt.NDArray[np.int64]  # per day; -1 without bars


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Event minutes (New York minute of day) per trading day."""

    fomc: BoolArray  # statement day
    fomc_scheduled: BoolArray
    events: tuple[tuple[int, ...], ...]  # VOLREV-1 block anchors per day


def _ny(ts: pd.Series) -> tuple[npt.NDArray[np.int64], npt.NDArray[Any]]:
    ny = pd.DatetimeIndex(ts).tz_convert(NY)
    k = np.asarray(ny.hour * 60 + ny.minute - 420, dtype=np.int64)
    return k, np.asarray(ny.tz_localize(None).normalize().date, dtype=object)


def read_bars(root: str) -> pd.DataFrame:
    """Development one-minute bars of one root (sessions outside are never loaded)."""
    path = DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet"
    filt = [("session_date", ">=", DEV_START), ("session_date", "<=", DEV_END)]
    cols = ["ts", "session_date", "instrument_id", "close", "volume"]
    b = pd.read_parquet(path, columns=cols, filters=filt)
    return b.assign(session_date=pd.to_datetime(b["session_date"]).dt.date)


def read_flow(root: str) -> pd.DataFrame:
    """Tick-rule buy and sell volume per minute (bar start) and instrument, development only."""
    parts = []
    for y in range(DEV_START.year, DEV_END.year + 1):
        p = DATA_DIR / "tickflow_1m" / f"root={root}" / f"year={y}"
        if p.exists():
            parts.append(pd.read_parquet(p, columns=["minute", "instrument_id", "buy_volume",
                                                     "sell_volume"]))  # fmt: skip
    f = pd.concat(parts, ignore_index=True)
    f = f.assign(ts=pd.DatetimeIndex(f["minute"]).as_unit("ns"))
    return f.drop(columns=["minute"])


def trading_days(zn: pd.DataFrame) -> list[date]:
    """Sessions whose ZN front has a bar starting at or after 14:59 on the session's own date."""
    k, nyd = _ny(zn["ts"])
    own = nyd == zn["session_date"].to_numpy(dtype=object)
    late = own & (k >= clock(15, 0))  # bar start 14:59 has k = clock(15, 0)
    return sorted(set(zn["session_date"].to_numpy(dtype=object)[late].tolist()))


def build_grid(root: str, bars: pd.DataFrame, days: Sequence[date], *, flow: bool) -> Grid:
    """Dense arrays of one root on the trading days (own-date bars 07:00-15:59 only)."""
    b = bars
    if flow:
        f = read_flow(root)
        b = b.assign(ts=pd.DatetimeIndex(b["ts"]).as_unit("ns"))
        b = b.merge(f, on=["ts", "instrument_id"], how="left")
    k, nyd = _ny(b["ts"])
    row = {d: i for i, d in enumerate(days)}
    sd = b["session_date"].to_numpy(dtype=object)
    ri = np.asarray([row.get(d, -1) for d in sd.tolist()], dtype=np.int64)
    keep = (ri >= 0) & (k >= 0) & (k < N_MIN) & (nyd == sd)
    shape = (len(days), N_MIN)
    close = np.full(shape, np.nan)
    vol = np.zeros(shape)
    net = np.zeros(shape)
    close[ri[keep], k[keep]] = b["close"].to_numpy(dtype=float)[keep]
    vol[ri[keep], k[keep]] = b["volume"].to_numpy(dtype=float)[keep]
    if flow:
        bv = b["buy_volume"].fillna(0.0).to_numpy(dtype=float)
        sv = b["sell_volume"].fillna(0.0).to_numpy(dtype=float)
        net[ri[keep], k[keep]] = (bv - sv)[keep]
    iid = np.full(len(days), -1, dtype=np.int64)
    iid[ri[keep]] = b["instrument_id"].to_numpy(dtype=np.int64)[keep]
    ff = pd.DataFrame(close).ffill(axis=1).to_numpy(dtype=float)
    return Grid(root=root, close=ff, vol=vol, net=net, iid=iid)


def _hhmm(s: str) -> int:
    hh, mm = str(s).strip().split(":")[:2]
    return int(hh) * 60 + int(mm)


def build_calendar(days: Sequence[date]) -> Calendar:
    """FOMC flags and VOLREV-1 event anchors per trading day."""
    cal = DATA_DIR / "calendars"
    fe = pd.read_csv(cal / "fomc_events.csv")
    st_time = {date.fromisoformat(str(d)): _hhmm(t)
               for d, t in zip(fe["date"], fe["statement_et"], strict=True)}  # fmt: skip
    sched = {date.fromisoformat(str(d))
             for d, s in zip(fe["date"], fe["scheduled"], strict=True) if int(s) == 1}  # fmt: skip
    bls = {date.fromisoformat(str(d)) for d in pd.read_csv(cal / "us_bls_0830.csv")["date"]}
    auc = pd.read_csv(cal / "coupon_auctions_to_2018.csv")
    auc_t: dict[date, set[int]] = {}
    for d, t in zip(auc["auction_date"], auc["closing_time_comp"], strict=True):
        ts = pd.Timestamp(f"2000-01-01 {t}")
        auc_t.setdefault(date.fromisoformat(str(d)), set()).add(ts.hour * 60 + ts.minute)
    events = []
    for d in days:
        ev = {10 * 60}  # 10:00 releases: no calendar in the extract, blocked every day
        if d in bls:
            ev.add(8 * 60 + 30)
        ev |= auc_t.get(d, set())
        if d in st_time:
            ev.add(st_time[d])
        events.append(tuple(sorted(ev)))
    return Calendar(fomc=np.array([d in st_time for d in days]),
                    fomc_scheduled=np.array([d in sched for d in days]),
                    events=tuple(events))  # fmt: skip


# ---------------------------------------------------------------------------------------------
# Signal helpers (all causal: a value at column k uses bars <= k of the day and earlier days)
# ---------------------------------------------------------------------------------------------


def past_bp(close: FloatArray, lb: int, dur: float) -> FloatArray:
    """Yield-bp return per unit long from the close of bar k - lb to the close of bar k."""
    out = np.full(close.shape, np.nan)
    out[:, lb:] = 1e4 * (close[:, lb:] / close[:, :-lb] - 1.0) / dur
    return out


def forward_1m_bp(close: FloatArray, dur: float) -> FloatArray:
    """y[k]: yield bp per unit long from the close of bar k + 1 to the close of bar k + 2."""
    out = np.full(close.shape, np.nan)
    out[:, :-2] = 1e4 * (close[:, 2:] / close[:, 1:-1] - 1.0) / dur
    return out


def trailing_sd(x: FloatArray, cols: BoolArray, *, days: int = 20, min_days: int = 10,
                min_obs: int = 50) -> FloatArray:  # fmt: skip
    """Per day: sd (ddof 0) of x at the clock columns of the previous ``days`` days.

    ``cols`` is a day x minute mask; NaN with fewer than ``min_days`` days or ``min_obs`` values.
    """
    v = np.where(cols & np.isfinite(x), x, np.nan)
    ok = np.isfinite(v)
    n = ok.sum(axis=1).astype(float)
    s1 = np.where(ok, v, 0.0).sum(axis=1)
    s2 = np.where(ok, v * v, 0.0).sum(axis=1)
    c = np.cumsum(np.column_stack([np.ones(len(x)), n, s1, s2]), axis=0)
    c = np.vstack([np.zeros(4), c])
    i = np.arange(len(x))
    lo = np.clip(i - days, 0, None)
    nd, nn, a1, a2 = (c[i] - c[lo]).T
    with np.errstate(invalid="ignore", divide="ignore"):
        var = a2 / nn - (a1 / nn) ** 2
    good = (nd >= min_days) & (nn > min_obs) & (var > 0)
    return np.where(good, np.sqrt(np.where(good, var, 1.0)), np.nan)


def same_clock_stat(x: FloatArray, *, kind: str, days: int = 20, min_days: int = 10) -> FloatArray:
    """Per day and clock: rms, sd or median of x at the same clock over the previous days."""
    out = np.full(x.shape, np.nan)
    for i in range(min_days, len(x)):
        w = x[max(0, i - days) : i]
        cnt = np.isfinite(w).sum(axis=0)
        with np.errstate(invalid="ignore", divide="ignore"), warnings.catch_warnings():
            warnings.simplefilter("ignore", RuntimeWarning)
            match kind:
                case "rms":
                    val = np.sqrt(np.nanmean(w * w, axis=0))
                case "sd":
                    val = np.nanstd(w, axis=0, ddof=1)
                case "median":
                    val = np.nanmedian(w, axis=0)
                case _:
                    msg = f"unknown statistic {kind}"
                    raise ValueError(msg)
        out[i] = np.where(cnt >= min_days, val, np.nan)
    return out


def hold(trig: FloatArray, h: int) -> FloatArray:
    """Position path from triggers: an entry at k holds for decisions k..k+h-1.

    One position at a time; holds are cut after K_DEC1.
    """
    pos = np.zeros_like(trig)
    for i in range(trig.shape[0]):
        nxt = 0
        for k in np.flatnonzero(trig[i]).tolist():
            if k >= nxt and K_DEC0 <= k <= K_DEC1:
                pos[i, k : min(k + h, K_DEC1 + 1)] = np.sign(trig[i, k])
                nxt = k + h
    return pos


def clock_mask(n_days: int, lo: int, hi: int) -> BoolArray:
    """Day x minute mask of decision columns lo..hi (grid indices, inclusive)."""
    m = np.zeros((n_days, N_MIN), dtype=bool)
    m[:, lo : hi + 1] = True
    return m


# ---------------------------------------------------------------------------------------------
# Components
# ---------------------------------------------------------------------------------------------


def comp_xa1(g: Grid, cal: Calendar) -> FloatArray:
    """(a) XA-1 beta = 0: fade the traded root's own 5-minute move when |z| >= 2, 5 minutes."""
    gap = -past_bp(g.close, 5, DURATION[g.root])
    clocks = clock_mask(len(gap), clock(8, 35), clock(14, 55))
    clocks[np.ix_(cal.fomc, np.arange(clock(13, 59), clock(14, 30) + 1))] = False
    sd = trailing_sd(gap, clocks)
    with np.errstate(invalid="ignore"):
        z = gap / sd[:, None]
    trig = np.where(clocks & (np.abs(z) >= 2.0), np.sign(gap), 0.0)
    return hold(np.nan_to_num(trig), 5)


def comp_seas1(g: Grid) -> FloatArray:
    """(b) SEAS-1: sign(14:30 price / previous 15:00 close - 1) in the same contract, to 15:00."""
    k = clock(14, 30)
    prev = np.full(len(g.close), np.nan)
    prev[1:] = g.close[:-1, K_EXIT]
    same = np.zeros(len(g.close), dtype=bool)
    same[1:] = (g.iid[1:] == g.iid[:-1]) & (g.iid[1:] >= 0)
    r = np.where(same, g.close[:, k] / prev - 1.0, np.nan)
    pos = np.zeros_like(g.close)
    pos[:, k : K_DEC1 + 1] = np.nan_to_num(np.sign(r))[:, None]
    return pos


def ofi_score(strip: Mapping[str, Grid], lb: int = 10) -> FloatArray:
    """OFI-1b strip score: mean over the strip of each contract's z of signed volume.

    z = lb-minute signed volume over its trailing 20-day same-clock RMS; at least all but one
    contract present.
    """
    zs = []
    for g in strip.values():
        cn = np.cumsum(np.pad(g.net, ((0, 0), (1, 0))), axis=1)
        s = np.full(g.net.shape, np.nan)
        s[:, lb - 1 :] = cn[:, lb:] - cn[:, :-lb]
        s[g.iid < 0] = np.nan
        rms = same_clock_stat(s, kind="rms")
        with np.errstate(invalid="ignore", divide="ignore"):
            zs.append(np.where(rms > 0, s / rms, np.nan))
    z = np.stack(zs)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        m = np.nanmean(z, axis=0)
    return np.where(np.isfinite(z).sum(axis=0) >= len(zs) - 1, m, np.nan)


def comp_ofi1b(score: FloatArray, cal: Calendar) -> FloatArray:
    """(c) OFI-1b: |score| >= 3 -> fade for 10 minutes; clocks 08:35-14:55, FOMC block."""
    clocks = clock_mask(len(score), clock(8, 35), clock(14, 55))
    clocks[np.ix_(cal.fomc_scheduled, np.arange(clock(13, 59), clock(14, 55) + 1))] = False
    with np.errstate(invalid="ignore"):
        trig = np.where(clocks & (np.abs(score) >= 3.0), -np.sign(score), 0.0)
    return hold(np.nan_to_num(trig), 10)


def comp_crv1(long_leg: Grid, zt: Grid, cal: Calendar) -> FloatArray:
    """(d) CRV-1 H1 on the long leg: fade |z_60| >= 2 of (long - ZT) 60-minute move, 60 min."""
    m = past_bp(long_leg.close, 60, DURATION[long_leg.root]) - past_bp(zt.close, 60, DURATION["ZT"])
    clocks = clock_mask(len(m), clock(8, 35), clock(14, 55))
    clocks[np.ix_(cal.fomc, np.arange(clock(13, 59), clock(14, 30) + 1))] = False
    sd = trailing_sd(m, clocks)
    with np.errstate(invalid="ignore"):
        z = m / sd[:, None]
    trig = np.where(clocks & (np.abs(z) >= 2.0), -np.sign(z), 0.0)
    return hold(np.nan_to_num(trig), 60)


def comp_volrev(g: Grid, cal: Calendar) -> FloatArray:
    """(e) VOLREV-1: 15-minute moves beyond 1.5 sd fade on low, follow on high relative volume."""
    ks = np.arange(clock(9, 0), clock(14, 30) + 1, 15)
    r = past_bp(g.close, 15, DURATION[g.root])[:, ks]
    cv = np.cumsum(np.pad(g.vol, ((0, 0), (1, 0))), axis=1)
    v = cv[:, ks + 1] - cv[:, ks - 14]
    r[g.iid < 0] = np.nan
    v = np.where(g.iid[:, None] >= 0, v, np.nan)
    sd = same_clock_stat(r, kind="sd")
    med = same_clock_stat(v, kind="median")
    with np.errstate(invalid="ignore", divide="ignore"):
        big = np.abs(r) > 1.5 * sd
        rv = v / med
    side = np.where(big & (rv < 0.8), -np.sign(r), np.where(big & (rv > 2.0), np.sign(r), 0.0))
    side = np.nan_to_num(side)
    close_min = ks + 420 + 1  # New York minute of day of each decision
    for i, ev in enumerate(cal.events):
        for e in ev:
            side[i, (close_min >= e) & (close_min < e + 10)] = 0.0
    trig = np.zeros_like(g.close)
    trig[:, ks] = side
    return hold(trig, 30)


def components(root: str, grids: Mapping[str, Grid], cal: Calendar,
               score: FloatArray) -> dict[str, FloatArray]:  # fmt: skip
    """The five component position paths for one traded root."""
    g = grids[root]
    return {
        "xa1_reversal": comp_xa1(g, cal),
        "seas1_close": comp_seas1(g),
        "ofi1b_strip_fade": comp_ofi1b(score, cal),
        "crv1_curve_fade": comp_crv1(g, grids["ZT"], cal),
        "volrev1": comp_volrev(g, cal),
    }


# ---------------------------------------------------------------------------------------------
# Walk-forward forecast and target
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class WalkForward:
    """Per-year slopes and the per-minute forecasts (bp a minute) of every component."""

    slopes: dict[str, dict[int, float]]
    forecast: dict[str, FloatArray]  # out-of-sample rows only (others NaN)
    train_forecast: dict[int, dict[str, FloatArray]]  # year -> component -> forecast on all rows


def walk_forward(paths: Mapping[str, FloatArray], y: FloatArray,
                 years: npt.NDArray[np.int64]) -> WalkForward:  # fmt: skip
    """Expanding slope through the origin, refitted each January on earlier years only."""
    dec = np.zeros(y.shape[1], dtype=bool)
    dec[K_DEC0 : K_DEC1 + 1] = True
    slopes: dict[str, dict[int, float]] = {c: {} for c in paths}
    fc = {c: np.full(y.shape, np.nan) for c in paths}
    train_fc: dict[int, dict[str, FloatArray]] = {}
    for yr in range(FIRST_YEAR, LAST_YEAR + 1):
        tr = years < yr
        te = years == yr
        train_fc[yr] = {}
        for c, p in paths.items():
            pp = p[tr][:, dec]
            yy = y[tr][:, dec]
            ok = np.isfinite(yy) & (pp != 0)
            den = float((pp[ok] ** 2).sum())
            b = float((pp[ok] * yy[ok]).sum()) / den if den > 0 else 0.0
            slopes[c][yr] = b
            fc[c][te] = b * p[te]
            train_fc[yr][c] = b * p
    return WalkForward(slopes=slopes, forecast=fc, train_forecast=train_fc)


def sigma_1m(close: FloatArray, dur: float) -> FloatArray:
    """Sd (ddof 1) of the one-minute yield-bp returns of the 30 bars to k (inside the day)."""
    r = past_bp(close, 1, dur)
    out = np.full(close.shape, np.nan)
    df = pd.DataFrame(r.T)
    out[:] = df.rolling(SIGMA_WINDOW, min_periods=SIGMA_WINDOW - 5).std().to_numpy().T
    return out


def sigma_prev_day(sigma: FloatArray) -> FloatArray:
    """Diagnostic: one sigma per day, the previous session's median 30-minute sigma.

    Removes intraday sigma noise from the target (not registered).
    """
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        med = np.nanmedian(sigma[:, K_DEC0 : K_DEC1 + 1], axis=1)
    prev = np.full(len(sigma), np.nan)
    prev[1:] = med[:-1]
    return np.repeat(prev[:, None], sigma.shape[1], axis=1)


def targets(fc_parts: Sequence[str], wf: WalkForward, sigma: FloatArray,
            years: npt.NDArray[np.int64]) -> tuple[FloatArray, dict[int, float]]:  # fmt: skip
    """W = clip(F / (lambda sigma^2), -3, 3) on the out-of-sample rows; lambda per year."""
    w = np.full(sigma.shape, np.nan)
    lambdas: dict[int, float] = {}
    dec = np.zeros(sigma.shape[1], dtype=bool)
    dec[K_DEC0 : K_DEC1 + 1] = True
    for yr in range(FIRST_YEAR, LAST_YEAR + 1):
        tr, te = years < yr, years == yr
        f_all = np.sum([wf.train_forecast[yr][c] for c in fc_parts], axis=0)
        s_tr = sigma[tr][:, dec]
        floor = float(np.nanquantile(s_tr[np.isfinite(s_tr) & (s_tr > 0)], SIGMA_FLOOR_Q))
        sg = np.where(np.isfinite(sigma), np.maximum(sigma, floor), np.nan)
        raw = f_all / sg**2
        rt = raw[tr][:, dec]
        ft = f_all[tr][:, dec]
        sel = np.isfinite(rt) & (ft != 0)
        lam = float(np.median(np.abs(rt[sel]))) if sel.any() else math.nan
        lambdas[yr] = lam
        wy = np.clip(raw[te] / lam, -CLIP, CLIP) if math.isfinite(lam) else np.zeros_like(raw[te])
        w[te] = np.where(np.isfinite(wy), wy, 0.0)
    return w, lambdas


# ---------------------------------------------------------------------------------------------
# Position machinery and statistics
# ---------------------------------------------------------------------------------------------


def banded_positions(w: FloatArray, band: float) -> FloatArray:
    """Held position after each decision: trade to w only when |w - current| > band.

    Flat outside the decision columns (closed at 15:00).
    """
    pos = np.zeros_like(w)
    for i in range(w.shape[0]):
        cur = 0.0
        row = w[i]
        for k in range(K_DEC0, K_DEC1 + 1):
            t = row[k]
            if math.isfinite(t) and abs(t - cur) > band:
                cur = float(t)
            pos[i, k] = cur
    return pos


@dataclass(frozen=True, slots=True, kw_only=True)
class Daily:
    """Daily series of one simulated book (yield bp per USD 3k DV01 unit)."""

    gross: FloatArray
    turnover: FloatArray  # units traded (orders of USD 3k DV01)
    changes: FloatArray  # number of position changes (including the 15:00 exit)
    abs_pos: FloatArray  # mean |position| over the decision minutes
    stress_cost: FloatArray  # one tick + USD 2.50 per round trip, per unit order


def simulate_daily(pos: FloatArray, y: FloatArray, stress_unit: FloatArray) -> Daily:
    """Gross, turnover and stress cost per day for a held-position path."""
    p = np.where(np.isfinite(y), pos, 0.0)
    gross = np.nansum(p * np.nan_to_num(y), axis=1)
    prev = np.concatenate([np.zeros((len(pos), 1)), pos[:, :-1]], axis=1)
    d = np.abs(pos - prev)
    # pos is zero after K_DEC1, so d[K_DEC1 + 1] is the 15:00 exit (filled at the close of K_EXIT)
    st = np.nansum(d * np.nan_to_num(stress_unit), axis=1)
    return Daily(gross=gross, turnover=d.sum(axis=1), changes=(d > 0).sum(axis=1).astype(float),
                 abs_pos=np.abs(pos[:, K_DEC0 : K_DEC1 + 1]).mean(axis=1),
                 stress_cost=st)  # fmt: skip


def stress_unit_bp(g: Grid) -> FloatArray:
    """Stress per unit order: half of one tick plus USD 1.25 per contract, yield bp.

    At the fill price (the close of the bar after the decision), per USD 3k DV01 unit.
    """
    p = np.full(g.close.shape, np.nan)
    p[:, :-1] = g.close[:, 1:]
    tick = TICK_POINTS[g.root]
    return (1e4 * 0.5 * tick / p + 1e4 * FEE_USD_PER_ORDER / (p / 100 * FACE_USD)) / DURATION[
        g.root
    ]


def _mean(x: FloatArray) -> float:
    return float(np.mean(x)) if len(x) else math.nan


def series_stats(gross: FloatArray, net: FloatArray) -> dict[str, float]:
    """Mean, NW t and annual Sharpe of a daily gross and net series."""
    sd = float(np.std(net, ddof=1)) if len(net) > 1 else math.nan
    m = _mean(net)
    return {"days": len(net), "mean_gross_bp": _mean(gross),
            "nw_t_gross": desk_cost.nw_t(gross), "mean_net_bp": m,
            "nw_t_net": desk_cost.nw_t(net),
            "sharpe_annual_net": m / sd * math.sqrt(252) if sd > 0 else math.nan,
            "usd_per_day_net_3k": m * 1000 * DECISION_K}  # fmt: skip


def concentration(net: FloatArray, days: Sequence[date]) -> dict[str, Any]:
    """PROCESS 2c item 4 on the daily net series."""
    tot = float(net.sum())
    best = int(np.argmax(net))
    yrs = np.array([d.year for d in days])
    loyo = {str(y): {"mean_net_bp": _mean(net[yrs != y]), "nw_t": desk_cost.nw_t(net[yrs != y])}
            for y in sorted(set(yrs.tolist()))}  # fmt: skip
    cut = np.sort(net)[: len(net) - max(1, len(net) // 100)]
    return {"best_day": days[best].isoformat(),
            "best_day_share_of_total_net": float(net[best] / tot) if tot else math.nan,
            "leave_one_year_out": loyo,
            "mean_net_without_best_1pct_days_bp": _mean(cut),
            "nw_t_without_best_1pct_days": desk_cost.nw_t(cut)}  # fmt: skip


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Inputs shared by every simulated variant of one traded root."""

    root: str
    y: FloatArray
    days: tuple[date, ...]
    oos: BoolArray
    years: npt.NDArray[np.int64]
    order_bp: float
    stress_unit: FloatArray


def evaluate(book: Book, w: FloatArray, band: float, *, saving_bp: float = 0.0,
             detail: bool = True) -> dict[str, Any]:  # fmt: skip
    """Simulate one target path at one band; statistics on the out-of-sample days."""
    pos = banded_positions(np.where(book.oos[:, None], w, np.nan), band)
    dl = simulate_daily(pos, book.y, book.stress_unit)
    m = book.oos
    order = max(book.order_bp - saving_bp, 0.0)
    gross, turn = dl.gross[m], dl.turnover[m]
    net = gross - order * turn
    days = [d for d, k in zip(book.days, m, strict=True) if k]
    yrs = book.years[m]
    out: dict[str, Any] = series_stats(gross, net)
    cost_day = float((book.order_bp * turn).mean())
    out |= {
        "turnover_units_per_day": _mean(turn),
        "position_changes_per_day": _mean(dl.changes[m]),
        "mean_abs_position_units": _mean(dl.abs_pos[m]),
        "gross_per_unit_traded_bp": float(gross.sum() / turn.sum()) if turn.sum() else math.nan,
        "gross_over_cost": _mean(gross) / cost_day if cost_day > 0 else math.nan,
        "stress_mean_net_bp": _mean(gross - dl.stress_cost[m]),
        "stress_nw_t": desk_cost.nw_t(gross - dl.stress_cost[m]),
    }
    if not detail:
        return out
    sub = {}
    for name, (a, b) in SUBPERIODS.items():
        s = (yrs >= a) & (yrs <= b)
        sub[name] = series_stats(gross[s], net[s]) | {"turnover_units_per_day": _mean(turn[s])}
    out["subperiods"] = sub
    out["by_year"] = {str(y): {"mean_gross_bp": _mean(gross[yrs == y]),
                               "mean_net_bp": _mean(net[yrs == y]),
                               "nw_t_net": desk_cost.nw_t(net[yrs == y]),
                               "turnover_units_per_day": _mean(turn[yrs == y])}
                      for y in sorted(set(yrs.tolist()))}  # fmt: skip
    out["concentration"] = concentration(net, days)
    sd = float(np.std(net, ddof=1))
    out["validation_mde_bp"] = 2.0 * sd / math.sqrt(VALIDATION_YEARS * len(net) / 7.0)
    late = banded_positions(np.where(book.oos[:, None], shift_one(w), np.nan), band)
    dlate = simulate_daily(late, book.y, book.stress_unit)
    net_late = dlate.gross[m] - order * dlate.turnover[m]
    out["one_minute_later"] = {"mean_net_bp": _mean(net_late), "nw_t_net": desk_cost.nw_t(net_late),
                               "mean_gross_bp": _mean(dlate.gross[m])}  # fmt: skip
    out["impulse_path"] = impulse(pos, book)
    return out


def shift_one(w: FloatArray) -> FloatArray:
    """Target known one bar later (execution sensitivity, PROCESS 2c item 6)."""
    out = np.full(w.shape, np.nan)
    out[:, 1:] = w[:, :-1]
    return out


def impulse(pos: FloatArray, book: Book) -> dict[str, float]:
    """Mean signed cumulative yield-bp return around position changes (sign of the change).

    Measured from the fill (close of the bar after the decision); minutes relative to the fill.
    """
    leads = (-30, -15, -5, -1, 1, 5, 15, 30, 60)
    prev = np.concatenate([np.zeros((len(pos), 1)), pos[:, :-1]], axis=1)
    chg = np.where(book.oos[:, None], pos - prev, 0.0)
    ii, kk = np.nonzero(chg)
    sgn = np.sign(chg[ii, kk])
    # cumulative one-minute returns: y[k] covers fill(k) -> fill(k+1)
    yc = np.concatenate([np.zeros((len(book.y), 1)), np.cumsum(np.nan_to_num(book.y), axis=1)],
                        axis=1)  # fmt: skip
    out = {}
    for j in leads:
        a = np.clip(kk + min(j, 0), 0, N_MIN)
        b = np.clip(kk + max(j, 0), 0, N_MIN)
        v = sgn * (yc[ii, b] - yc[ii, a]) * (1 if j > 0 else -1)
        out[f"{j:+d}m"] = float(np.mean(v)) if len(v) else math.nan
    out["n_changes"] = float(len(ii))
    return out


def gates(h1: Mapping[str, Any]) -> dict[str, Any]:
    """The batch's L0 pass rule applied to H1."""
    sub = h1["subperiods"]
    pos = sum(1 for v in sub.values() if v["mean_net_bp"] > 0)
    late = sub["2016-18"]["mean_net_bp"]
    out = {
        "net_t_ge_2": bool(h1["nw_t_net"] >= T_GATE),
        "sign_in_2_of_3_subperiods": bool(pos >= 2),
        "subperiods_positive": pos,
        "positive_2016_18": bool(late > 0),
        "gross_ge_3x_desk_round_trip": bool(h1["gross_over_cost"] >= GROSS_MULTIPLE),
        "validation_mde_le_dev_mean": bool(h1["validation_mde_bp"] <= h1["mean_net_bp"]),
    }
    out["all_pass"] = all(v for k, v in out.items() if k != "subperiods_positive")
    return out


# ---------------------------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------------------------


def corr_matrix(fc: Mapping[str, FloatArray], oos: BoolArray) -> dict[str, Any]:
    """Correlation of component forecasts over the out-of-sample decision minutes."""
    names = list(fc)
    x = np.column_stack([fc[c][oos][:, K_DEC0 : K_DEC1 + 1].ravel() for c in names])
    x = np.nan_to_num(x)
    c = np.corrcoef(x, rowvar=False)
    active = (x != 0).mean(axis=0)
    co = {f"{a}|{b}": float(((x[:, i] != 0) & (x[:, j] != 0)).mean())
          for i, a in enumerate(names) for j, b in enumerate(names) if j > i}  # fmt: skip
    return {"components": names,
            "corr": [[float(v) for v in row] for row in c],
            "active_share_of_minutes": dict(zip(names, active.tolist(), strict=True)),
            "co_active_share": co}  # fmt: skip


def run_root(root: str, grids: Mapping[str, Grid], cal: Calendar, score: FloatArray, *,
             days: Sequence[date], order_bp: float) -> dict[str, Any]:  # fmt: skip
    """Components, walk-forward forecasts, aggregate and standalone books for one traded root."""
    g = grids[root]
    years = np.array([d.year for d in days], dtype=np.int64)
    y = forward_1m_bp(g.close, DURATION[root])
    y[:, K_DEC1 + 1 :] = np.nan
    y[g.iid < 0] = np.nan
    paths = components(root, grids, cal, score)
    wf = walk_forward(paths, y, years)
    sigma = sigma_1m(g.close, DURATION[root])
    oos = (years >= FIRST_YEAR) & (years <= LAST_YEAR)
    book = Book(root=root, y=y, days=tuple(days), oos=oos, years=years, order_bp=order_bp,
                stress_unit=stress_unit_bp(g))  # fmt: skip
    w_agg, lam = targets(COMPONENTS, wf, sigma, years)
    res: dict[str, Any] = {"lambda_by_year_median_abs_w_1": "calibrated, not reported",
                           "lambda_years": sorted(lam)}  # fmt: skip
    res["slopes_bp_per_minute"] = {
        c: {str(k): v for k, v in s.items()} for c, s in wf.slopes.items()
    }
    res["active_share_dev_all_years"] = {c: float((p[:, K_DEC0 : K_DEC1 + 1] != 0).mean())
                                         for c, p in paths.items()}  # fmt: skip
    res["aggregate"] = {f"band_{b:g}": evaluate(book, w_agg, b) for b in BANDS}
    res["components_alone_band_1"] = {}
    for c in COMPONENTS:
        wc, _ = targets((c,), wf, sigma, years)
        res["components_alone_band_1"][c] = evaluate(book, wc, 1.0, detail=False) | {
            "by_subperiod_mean_net_bp": _by_sub(book, wc)
        }
    w_diag, _ = targets(COMPONENTS, wf, sigma_prev_day(sigma), years)
    res["diagnostic_sigma_prev_day_band_1"] = evaluate(book, w_diag, 1.0, detail=False) | {
        "note": "not registered: sigma fixed per day (previous session's median), to show how "
        "much turnover comes from intraday sigma noise"
    }
    res["sum_of_standalone_daily_net_bp"] = float(
        sum(v["mean_net_bp"] for v in res["components_alone_band_1"].values())
    )
    res["sum_of_standalone_daily_gross_bp"] = float(
        sum(v["mean_gross_bp"] for v in res["components_alone_band_1"].values())
    )
    res["forecast_correlation"] = corr_matrix(wf.forecast, oos)
    res["mean_abs_target_oos"] = float(np.nanmean(np.abs(w_agg[oos][:, K_DEC0 : K_DEC1 + 1])))
    res["_w"] = w_agg
    res["_book"] = book
    return res


def _by_sub(book: Book, w: FloatArray) -> dict[str, float]:
    pos = banded_positions(np.where(book.oos[:, None], w, np.nan), 1.0)
    dl = simulate_daily(pos, book.y, book.stress_unit)
    net = dl.gross - book.order_bp * dl.turnover
    out = {}
    for name, (a, b) in SUBPERIODS.items():
        s = book.oos & (book.years >= a) & (book.years <= b)
        out[name] = _mean(net[s])
    return out


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    n = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (n - i) * p))
        out[k] = run
    return out


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items() if not str(k).startswith("_")}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 5)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def trial_rows(cand: str, st: Mapping[str, Any], code: str, note: str) -> list[dict[str, Any]]:
    """Trials rows of one evaluated variant: net t (decision metric), means, gross t, turnover."""
    spec: list[tuple[str, str, str]] = [
        ("nw_t_net", "nw_t", "t"),
        ("mean_net_bp", "mean_daily_net", "bp/day at 3k per unit"),
        ("mean_gross_bp", "gross_mean_daily", "bp/day at 3k per unit"),
        ("nw_t_gross", "gross_nw_t", "t"),
        ("gross_over_cost", "gross_over_cost", "ratio"),
        ("turnover_units_per_day", "turnover", "units/day"),
    ]
    rows = []
    for key, metric, unit in spec:
        v = st.get(key, math.nan)
        ok = isinstance(v, float | int) and math.isfinite(float(v))
        rows.append({"candidate_id": cand, "run_id": RUN_ID, "sample": SAMPLE, "metric": metric,
                     "value": round(float(v), 6) if ok else None, "unit": unit,
                     "n_obs": int(st["days"]), "cost_id": COST_ID, "code": code,
                     "status": "ok" if ok else "failed", "note": note})  # fmt: skip
    return rows


def main() -> int:
    """Load the extract, screen AGG-1 on ZN (H1) and ZF, write results and trials."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    desk = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    bars = {r: read_bars(r) for r in STRIP}
    days = trading_days(bars["ZN"])
    grids = {r: build_grid(r, bars[r], days, flow=True) for r in STRIP}
    cal = build_calendar(days)
    score = ofi_score(grids)
    out: dict[str, Any] = {
        "run_id": RUN_ID, "sample": SAMPLE, "cost_id": COST_ID,
        "order_size_usd_k_dv01": DECISION_K, "code_sha256": code,
        "window_loaded": [DEV_START.isoformat(), DEV_END.isoformat()],
        "out_of_sample_years": [FIRST_YEAR, LAST_YEAR],
        "trading_days_loaded": len(days),
        "subperiod_mapping": "batch sub-periods 2010-12 / 2013-15 / 2016-18; the walk-forward "
        "starts in 2012, so 2010-12 is read as 2012 alone",
        "units": "yield bp per day per USD 3k DV01 unit (engine.py duration proxies; ZT 1.9 from "
        "CRV-1); USD = 3,000 x bp; every unit traded is one desk-v1 order at USD 3k DV01",
        "dropped_components": [],
        "data_notes": [
            "no 10:00 release calendar in the extract: VOLREV-1 blocks 10:00-10:09 every day",
            "front contract by volume from the extract (no first-notice switch to the second)",
        ],
    }  # fmt: skip
    log: list[dict[str, Any]] = []
    for root in ("ZN", "ZF"):
        res = run_root(
            root, grids, cal, score, days=days, order_bp=desk[root].order_cost_bp(DECISION_K)
        )
        res["curve_for_component_d"] = LONG_LEG_CURVE[root]
        if root == "ZN":
            book, w = res["_book"], res["_w"]
            res["exec1_sensitivity_band_1"] = {
                k: evaluate(book, w, 1.0, saving_bp=s, detail=False)
                for k, s in EXEC_SAVINGS_BP.items()
            } | {"note": "flat saving per order, cost floored at zero; EXEC-1 measured ZN "
                 "08:00-14:55 non-event minutes only; sensitivity, not decision"}  # fmt: skip
            res["gates_H1"] = gates(res["aggregate"]["band_1"])
        out[root] = res
        for b in BANDS:
            st = res["aggregate"][f"band_{b:g}"]
            tag = "H1" if (root == "ZN" and b == 1.0) else "S"
            note = f"aggregate of 5 components, band {b:g}, {root}"
            if tag == "H1":
                note += "; decision; " + ("passes" if res["gates_H1"]["all_pass"] else "fails")
            log += trial_rows(f"AGG-1/{tag}/{root.lower()}_band{b:g}", st, code, note)
        log += trial_rows(f"AGG-1/D/{root.lower()}_band1_sigma_prevday",
                          res["diagnostic_sigma_prev_day_band_1"], code,
                          "diagnostic, not registered: sigma fixed per day")  # fmt: skip
        for c, st in res["components_alone_band_1"].items():
            sfx = "" if root == "ZN" else "/zf"
            log += trial_rows(f"AGG-1/C/{c}{sfx}", st, code, f"{c} alone, band 1, {root}")
    for k, st in out["ZN"]["exec1_sensitivity_band_1"].items():
        if isinstance(st, dict):
            log += trial_rows(f"AGG-1/X/zn_band1_{k}", st, code, "EXEC-1 saving sensitivity")
    sec = {f"ZN band {b:g}": out["ZN"]["aggregate"][f"band_{b:g}"] for b in (0.5, 2.0)}
    sec |= {f"ZF band {b:g}": out["ZF"]["aggregate"][f"band_{b:g}"] for b in BANDS}
    sec |= {f"ZN {c} alone": st for c, st in out["ZN"]["components_alone_band_1"].items()}
    sec |= {f"ZF {c} alone": st for c, st in out["ZF"]["components_alone_band_1"].items()}
    pv = {k: float(sps.norm.sf(v["nw_t_net"])) for k, v in sec.items()}
    out["secondaries_holm_one_sided_net"] = {
        k: {"nw_t_net": sec[k]["nw_t_net"], "p": pv[k], "holm_p": hp} for k, hp in holm(pv).items()
    }
    (OUT / "results.json").write_text(json.dumps(_clean(out), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as f:
        f.writelines(json.dumps(r) + "\n" for r in log)
    h1 = out["ZN"]["aggregate"]["band_1"]
    print(f"H1 ZN band 1: gross {h1['mean_gross_bp']:+.4f} net {h1['mean_net_bp']:+.4f} "
          f"t {h1['nw_t_net']:.2f}; gates {out['ZN']['gates_H1']}")  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
