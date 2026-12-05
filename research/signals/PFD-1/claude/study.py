#!/usr/bin/env python3
"""PFD-1 study (Claude, round 1): post-FOMC drift in ZN, signed by the meeting's 2-year move.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/PFD-1/claude/study.py

Implements ``research/signals/PFD-1/README.md`` (the pre-registration) and the brief
``research/briefs/signal_pfd1_study.md``. Reads only the study extract through
``ustalpha.studies.pfd1`` (nothing dated 2023-01-01 or later exists in it). Steps:

1. C1 marks (definition 2): per root, session and contract, the close of the 1-minute bar starting
   14:59 New York on the session's own calendar day; fallback the last bar starting 14:00-14:58.
   Sessions excluded in ``quality.csv`` have no mark. Grid G_R = sessions whose front contract
   (``is_front``) has a mark; G = G_ZN is the trading clock.
2. Daily single-contract returns (definition 3), yield bp: ``-1e4 (P_j / P_{j-1} - 1) / D`` in the
   front contract of j, so a position rolls at 15:00 on the session before the front switches.
3. Meeting clock (definition 5): a, T*, e = entry, x = e + 20 grid sessions. Signal s = ZT yield
   move over (a, e]; rolling scale = median |s| of the 16 most recent earlier scheduled meetings
   (at least 8); w = clip(s / scale, -1, 1). Gross = w * ZN yield move over (e, x].
4. Desk cost (``desk-v1``) pro rata: ``|w| c_root (2 + 2 rolls)``, with ``c_root`` the per-order
   cost at USD 3k DV01 read from the extract's ``desk_cost.toml`` (never written anywhere). Stress
   ``tick-v1``: one tick + USD 2.50 per contract per round trip at the entry mark.
5. Statistics per window (never pooled), benchmarks (b)-(e), diagnostics, the six development-only
   secondary tests with Holm, deflated Sharpe, kill criteria 1-5 and a causality self-check that
   corrupts every price after each entry and each exit.

Writes ``results.json``, ``events.csv`` and ``trials.jsonl`` next to this file. No raw price or
volume is written.
"""

import bisect
import datetime as dt
import hashlib
import json
import math
import statistics
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import pfd1

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}  # pre-registered, fixed
USD_PER_POINT: Final = {"ZT": 2000.0, "ZF": 1000.0, "ZN": 1000.0, "ZB": 1000.0}
SIZE_K: Final = 3.0  # USD k DV01 per unit: the only size whose desk-cost results are written
USD_PER_BP: Final = 1000.0 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip (tick-v1)
MARK_MINUTE: Final = 14 * 60 + 59  # bar starting 14:59 New York completes at 15:00
FALLBACK_FIRST: Final = 14 * 60  # fallback: last bar starting 14:00-14:58
LATENCY_MINUTE: Final = 14 * 60 + 29  # diagnostic 4: ZT's 14:29 bar on day e
HOLD: Final = 20
LONG_HOLD: Final = 40
SCALE_N: Final = 16
SCALE_MIN: Final = 8
TREND_N: Final = 21  # benchmark (d): 21 G_ZT sessions ending at e
PLACEBO_LOOKBACK: Final = 252
PLACEBO_MIN: Final = 100
PLACEBO_NW_LAG: Final = 20
PER_YEAR: Final = 8.0  # scheduled meetings a year
FIRST_MEETING: Final = dt.date(2010, 6, 23)
EXTRACT_END: Final = dt.date(2023, 1, 1)
LIFTOFF: Final = dt.date(2015, 12, 16)
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
# Definition 13: scheduled statements that changed the target (Federal Reserve table, read
# 2026-12-05 by the pre-registration author; the effective dates are the day after these).
TARGET_CHANGES: Final = {
    **{
        dt.date.fromisoformat(d): "hike"
        for d in (
            "2015-12-16",
            "2016-12-14",
            "2017-03-15",
            "2017-06-14",
            "2017-12-13",
            "2018-03-21",
            "2018-06-13",
            "2018-09-26",
            "2018-12-19",
            "2022-03-16",
            "2022-05-04",
            "2022-06-15",
            "2022-07-27",
            "2022-09-21",
            "2022-11-02",
            "2022-12-14",
        )
    },
    **{dt.date.fromisoformat(d): "cut" for d in ("2019-07-31", "2019-09-18", "2019-10-30")},
}
SLOPE_HORIZONS: Final = (5, 10, 20, 40)
SLOPE_NW_LAG: Final = 2
RUN_ID: Final = "claude-r1-20261205"
COST_ID: Final = "desk-v1"
SEED: Final = 20261205


# ----------------------------------------------------------------------------------- statistics
def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_se(x: np.ndarray, lag: int | None = None) -> float:
    """Newey-West (Bartlett) standard error of the mean of ``x`` (NaN under 3 observations)."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n < 3:
        return math.nan
    q = nw_lag(n) if lag is None else lag
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(q, n - 1) + 1):
        s += 2 * (1 - k / (q + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(s / n) if s > 0 else math.nan


def nw_t(x: np.ndarray, lag: int | None = None) -> float:
    """Newey-West t of the mean of ``x``."""
    se = nw_se(x, lag)
    return float(np.mean(x)) / se if se > 0 else math.nan


def one_sided_p(t: float, n: int) -> float:
    """One-sided p of ``mean > 0`` from a t statistic, Student t with n - 1 df."""
    if not math.isfinite(t) or n < 2:
        return math.nan
    return float(stats.t.sf(t, df=n - 1))


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values (family = the keys)."""
    order = sorted(pvals, key=lambda k: pvals[k])
    m = len(order)
    out: dict[str, float] = {}
    running = 0.0
    for i, k in enumerate(order):
        running = max(running, min(1.0, (m - i) * pvals[k]))
        out[k] = running
    return out


def ols_hac(x: np.ndarray, y: np.ndarray, lag: int) -> dict[str, float]:
    """OLS of y on [1, x] with Newey-West (Bartlett) HAC standard errors."""
    n = len(x)
    xm = np.column_stack([np.ones(n), x])
    beta, *_ = np.linalg.lstsq(xm, y, rcond=None)
    u = y - xm @ beta
    g = xm * u[:, None]
    s = g.T @ g
    for k in range(1, min(lag, n - 1) + 1):
        gk = g[k:].T @ g[:-k]
        s += (1 - k / (lag + 1)) * (gk + gk.T)
    inv = np.linalg.inv(xm.T @ xm)
    cov = inv @ s @ inv
    se = np.sqrt(np.diag(cov))
    r2 = 1 - float(u @ u) / float(((y - y.mean()) ** 2).sum()) if n > 2 else math.nan
    return {
        "n": n,
        "slope": float(beta[1]),
        "slope_se_hac": float(se[1]),
        "slope_t_hac": float(beta[1] / se[1]) if se[1] > 0 else math.nan,
        "intercept_bp": float(beta[0]),
        "intercept_t_hac": float(beta[0] / se[0]) if se[0] > 0 else math.nan,
        "r2": r2,
    }


def deflated_sharpe(
    sr: float, n: int, skew: float, kurt: float, trial_srs: Sequence[float]
) -> dict[str, float]:
    """Deflated Sharpe ratio (Bailey and Lopez de Prado 2014) of a per-period Sharpe ``sr``.

    ``kurt`` is the (non-excess) kurtosis; ``trial_srs`` the per-period Sharpes of every trial.
    """
    k = len(trial_srs)
    var = float(np.var(trial_srs, ddof=1)) if k > 1 else 0.0
    gamma = 0.5772156649
    z = stats.norm.ppf
    sr0 = (
        math.sqrt(var) * ((1 - gamma) * z(1 - 1 / k) + gamma * z(1 - 1 / (k * math.e)))
        if k > 1
        else 0.0
    )
    denom = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    dsr = float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / denom))
    psr = float(stats.norm.cdf(sr * math.sqrt(n - 1) / denom))
    return {"n_trials": k, "sr_per_meeting": sr, "sr0_expected_max": sr0, "psr": psr, "dsr": dsr}


def basic(v: np.ndarray, lag: int | None = None) -> dict[str, float]:
    """n, mean, median, sd, hit rate, NW t, annual Sharpe (8 a year) and USD of a series in bp."""
    x = np.asarray(v, dtype=float)
    n = len(x)
    if n == 0:
        return {"n": 0}
    sd = float(x.std(ddof=1)) if n > 1 else math.nan
    mean = float(x.mean())
    return {
        "n": n,
        "mean_bp": mean,
        "median_bp": float(np.median(x)),
        "sd_bp": sd,
        "hit_rate": float((x > 0).mean()),
        "nw_t": nw_t(x, lag),
        "nw_se_bp": nw_se(x, lag),
        "sharpe_annual": mean / sd * math.sqrt(PER_YEAR) if sd > 0 else math.nan,
        "mean_usd": mean * USD_PER_BP,
        "usd_per_year": mean * USD_PER_BP * PER_YEAR,
    }


def concentration(dates: Sequence[dt.date], v: np.ndarray) -> dict[str, Any]:
    """Best and worst meeting, mean without each, leave-one-year-out t range, by year."""
    x = np.asarray(v, dtype=float)
    ib, iw = int(np.argmax(x)), int(np.argmin(x))
    years = np.array([d.year for d in dates])
    loyo = {int(y): nw_t(x[years != y]) for y in sorted(set(years.tolist()))}
    by_year = {
        str(y): {
            "n": int((years == y).sum()),
            "mean_bp": float(x[years == y].mean()),
            "sum_bp": float(x[years == y].sum()),
        }
        for y in sorted(set(years.tolist()))
    }
    return {
        "best": {
            "date": str(dates[ib]),
            "net_bp": float(x[ib]),
            "mean_without_bp": float(np.delete(x, ib).mean()),
        },
        "worst": {
            "date": str(dates[iw]),
            "net_bp": float(x[iw]),
            "mean_without_bp": float(np.delete(x, iw).mean()),
        },
        "loyo_t_min": min(loyo.values()),
        "loyo_t_max": max(loyo.values()),
        "loyo_t": {str(k): t for k, t in loyo.items()},
        "by_year": by_year,
    }


def diff_t(a: dict[str, float], b: dict[str, float]) -> dict[str, float]:
    """Difference of two means with an independence-approximated SE from their NW SEs."""
    d = a["mean_bp"] - b["mean_bp"]
    se = math.sqrt(a["nw_se_bp"] ** 2 + b["nw_se_bp"] ** 2)
    return {"diff_bp": d, "se_bp_approx": se, "t_approx": d / se if se > 0 else math.nan}


# ----------------------------------------------------------------------------------------- data
@dataclass(frozen=True, slots=True, kw_only=True)
class RootData:
    """One root's mark-window bars (timestamps only decide which bars) and its front per session."""

    root: str
    bars: pd.DataFrame  # session, symbol, iid, close, minute, ts (UTC) of 14:00-14:59 same-day bars
    fronts: dict[dt.date, str]


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """One root on its grid of marked sessions."""

    root: str
    dates: list[dt.date]
    front: list[str]
    ret: np.ndarray  # yield bp over (previous grid session, j] in front[j]; 0 at index 0
    cum: np.ndarray  # cumulative ret
    roll: np.ndarray  # front[j] != front[j - 1]
    held_price: np.ndarray  # mark on j of the contract held from j (front[j + 1]); internal only
    held_iid: list[int]
    held_symbol: list[str]
    lat_ret: np.ndarray  # yield bp from the previous grid mark to j's 14:29 bar close (front[j])
    fallback_marks: list[str]
    carried_back: list[str]
    lat_fallback: list[str]

    def pos_le(self, d: dt.date) -> int:
        """Index of the last grid session dated on or before ``d``."""
        i = bisect.bisect_right(self.dates, d) - 1
        if i < 0:
            msg = f"{self.root}: no grid session on or before {d}"
            raise ValueError(msg)
        return i

    def pos_gt(self, d: dt.date) -> int:
        """Index of the first grid session dated after ``d``."""
        return bisect.bisect_right(self.dates, d)

    def dy(self, d0: dt.date, d1: dt.date) -> float:
        """Window move (d0, d1] in yield bp: sum of the grid returns dated in (d0, d1]."""
        return float(self.cum[self.pos_le(d1)] - self.cum[self.pos_le(d0)])

    def rolls(self, d0: dt.date, d1: dt.date) -> int:
        """Contract rolls of a position opened at d0's mark and closed at d1's mark."""
        i0, i1 = self.pos_gt(d0), self.pos_le(d1)
        return int(self.roll[i0 + 1 : i1 + 1].sum())


def quality_excluded(root: str) -> set[dt.date]:
    """Sessions excluded for ``root`` by ``quality.csv`` (action exclude; root and schema match)."""
    q = pd.read_csv(pfd1.study_dir() / "quality.csv", dtype=str)
    q = q[
        (q["action"] == "exclude")
        & q["root"].isin(["*", root])
        & q["schema"].isin(["*", "ohlcv-1m"])
    ]
    out: set[dt.date] = set()
    for a, b in zip(q["date_from"], q["date_to"], strict=True):
        out.update(d.date() for d in pd.date_range(a, b, freq="D"))
    return out


def load_root(root: str) -> tuple[RootData, pd.DataFrame]:
    """Read ``root``'s bars; keep same-day 14:00-14:59 bars (chosen by time, never by price).

    Returns the root data and the full bar frame (for the statement-window secondary).
    """
    raw = pfd1.bars_1m(root)
    ny = raw["ts"].dt.tz_convert(NY)
    minute = (ny.dt.hour * 60 + ny.dt.minute).to_numpy()
    same_day = ny.dt.date.to_numpy() == raw["session_date"].to_numpy()
    keep = same_day & (minute >= FALLBACK_FIRST) & (minute <= MARK_MINUTE)
    excluded = quality_excluded(root)
    keep &= ~raw["session_date"].isin(excluded).to_numpy()
    bars = pd.DataFrame(
        {
            "session": raw["session_date"].to_numpy()[keep],
            "symbol": raw["symbol"].to_numpy()[keep],
            "iid": raw["instrument_id"].to_numpy()[keep].astype(np.int64),
            "close": raw["close"].to_numpy(dtype=float)[keep],
            "minute": minute[keep],
            "ts": raw["ts"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy()[keep],  # naive UTC
        }
    )
    f = raw.loc[raw["is_front"], ["session_date", "symbol"]].drop_duplicates()
    if f["session_date"].duplicated().any():
        msg = f"{root}: more than one front contract in a session"
        raise ValueError(msg)
    fronts = dict(zip(f["session_date"], f["symbol"], strict=True))
    return RootData(root=root, bars=bars, fronts=fronts), raw


def marks_table(bars: pd.DataFrame) -> pd.DataFrame:
    """Per (session, symbol): C1 mark (14:59 bar, else last 14:00-14:58) and the 14:29 price."""
    g = bars.groupby(["session", "symbol"], sort=True)
    last = g.last()[["close", "minute", "iid"]]
    lat = bars[bars["minute"] <= LATENCY_MINUTE].groupby(["session", "symbol"], sort=True).last()
    return last.join(
        lat[["close", "minute"]].rename(columns={"close": "lat_close", "minute": "lat_minute"})
    )


def build_grid(rd: RootData) -> Grid:
    """Grid, single-contract daily returns, rolls and held contract of a root (definitions 2-3)."""
    m = marks_table(rd.bars)
    close: dict[tuple[dt.date, str], float] = m["close"].to_dict()
    minute: dict[tuple[dt.date, str], int] = m["minute"].to_dict()
    iid: dict[tuple[dt.date, str], int] = m["iid"].to_dict()
    lat_close: dict[tuple[dt.date, str], float] = m["lat_close"].to_dict()
    lat_minute: dict[tuple[dt.date, str], float] = m["lat_minute"].to_dict()
    dates = sorted(s for s, c in rd.fronts.items() if (s, c) in close)
    front = [rd.fronts[s] for s in dates]
    by_symbol: dict[str, list[dt.date]] = {}
    for s, c in sorted(close):
        by_symbol.setdefault(c, []).append(s)
    n = len(dates)
    ret, lat = np.zeros(n), np.full(n, np.nan)
    carried: list[str] = []
    lat_fb: list[str] = []
    dur = DURATION[rd.root]
    for i in range(1, n):
        c = front[i]
        p0 = close.get((dates[i - 1], c))
        if p0 is None:  # definition 3: the contract's last earlier C1 mark, listed
            earlier = [s for s in by_symbol[c] if s < dates[i]]
            if not earlier:
                msg = f"{rd.root} {dates[i]}: {c} has no earlier mark"
                raise ValueError(msg)
            p0 = close[earlier[-1], c]
            carried.append(f"{dates[i]} {c} from {earlier[-1]}")
        ret[i] = -1e4 * (close[dates[i], c] / p0 - 1) / dur
        pl = lat_close.get((dates[i], c))
        if pl is not None and np.isfinite(pl):
            lat[i] = -1e4 * (pl / p0 - 1) / dur
            if lat_minute[dates[i], c] != LATENCY_MINUTE:
                lat_fb.append(str(dates[i]))
    held = [*front[1:], front[-1]]
    hp = np.array([close.get((dates[i], held[i]), np.nan) for i in range(n)])
    return Grid(
        root=rd.root,
        dates=dates,
        front=front,
        ret=ret,
        cum=np.cumsum(ret),
        roll=np.array([False, *(front[i] != front[i - 1] for i in range(1, n))]),
        held_price=hp,
        held_iid=[int(iid.get((dates[i], held[i]), -1)) for i in range(n)],
        held_symbol=held,
        lat_ret=lat,
        fallback_marks=[str(s) for s in dates if minute[s, rd.fronts[s]] != MARK_MINUTE],
        carried_back=carried,
        lat_fallback=lat_fb,
    )


def load_ticks(ids: set[int]) -> dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]]:
    """Tick (points) per (instrument id, symbol) with definition dates (ids and symbols recur)."""
    t = pq.read_table(
        pfd1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"],
        filters=[("instrument_id", "in", sorted(ids))],
    ).to_pandas()
    book: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]] = {}
    for r in t.itertuples(index=False):
        span = (pd.Timestamp(r.first_seen).date(), pd.Timestamp(r.last_seen).date())
        book.setdefault((int(r.instrument_id), str(r.raw_symbol)), []).append(
            (*span, float(r.min_price_increment))
        )
    return book


def tick_of(
    book: Mapping[tuple[int, str], list[tuple[dt.date, dt.date, float]]],
    iid: int,
    sym: str,
    day: dt.date,
) -> float:
    """Tick of ``sym`` (id ``iid``) on ``day``: the nearest definition (within 400 days)."""
    rows = book.get((iid, sym))
    if not rows:
        msg = f"no instrument definition for {sym} ({iid})"
        raise KeyError(msg)

    def gap(r: tuple[dt.date, dt.date, float]) -> int:
        return max((r[0] - day).days, (day - r[1]).days, 0)

    best = min(rows, key=gap)
    if gap(best) > 400:
        msg = f"{sym} ({iid}): no definition within 400 days of {day}"
        raise KeyError(msg)
    return best[2]


# -------------------------------------------------------------------------------------- meetings
@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """Meeting clock (definition 5) on G = G_ZN; ``x`` is None when it falls past the extract."""

    tau: dt.date
    a: dt.date
    tstar: dt.date
    e: dt.date
    x: dt.date | None
    x_long: dt.date | None  # S3: min(G[e + 40], next scheduled meeting's T-2)
    k_ends: dict[int, dt.date]  # diagnostic 1: G[e + k] capped at the next meeting's T-2
    tm2: dt.date  # G[T* - 2] (FOMC-1 H1 entry)


def scheduled_meetings() -> pd.DataFrame:
    """Scheduled statements from 2010-06-23 (definition 1) with flags; all statement dates too."""
    ev = pfd1.fomc_events()
    ev = ev.assign(date=pd.to_datetime(ev["date"]).dt.date)
    sch = ev[(ev["scheduled"] == "1") & (ev["date"] >= FIRST_MEETING)].sort_values("date")
    return sch.reset_index(drop=True)


def clocks(zn: Grid, dates: Sequence[dt.date]) -> list[Clock]:
    """Meeting clocks for scheduled statement ``dates`` (sorted)."""
    g = zn.dates
    tstar_pos = [bisect.bisect_left(g, d) for d in dates]
    out = []
    for i, tau in enumerate(dates):
        ts = tstar_pos[i]
        ie = ts + 1
        nxt_tm2 = tstar_pos[i + 1] - 2 if i + 1 < len(dates) else None
        ix = ie + HOLD
        x = g[ix] if ix < len(g) and g[ix] < EXTRACT_END else None
        cap = nxt_tm2 if nxt_tm2 is not None and nxt_tm2 < len(g) else None

        def end(k: int, cap: int | None = cap, ie: int = ie) -> dt.date | None:
            j = ie + k if cap is None else min(ie + k, cap)
            return g[j] if j < len(g) and g[j] < EXTRACT_END else None

        k_ends = {k: d for k in SLOPE_HORIZONS if (d := end(k)) is not None}
        out.append(
            Clock(
                tau=tau,
                a=g[ts - 1],
                tstar=g[ts],
                e=g[ie],
                x=x,
                x_long=end(LONG_HOLD),
                k_ends=k_ends,
                tm2=g[ts - 2],
            )
        )
    return out


def rolling_scale(s: np.ndarray) -> tuple[np.ndarray, list[list[int]]]:
    """Median |s| of the 16 latest earlier meetings with a defined s (at least 8), and which."""
    sig = np.full(len(s), np.nan)
    used: list[list[int]] = []
    defined: list[int] = []
    for i in range(len(s)):
        prior = defined[-SCALE_N:]
        used.append(prior)
        if len(prior) >= SCALE_MIN:
            sig[i] = statistics.median(abs(float(s[j])) for j in prior)
        if np.isfinite(s[i]):
            defined.append(i)
    return sig, used


def window_of(d: dt.date) -> str:
    """Window label of a statement date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return "outside"


def outcomes(
    ck: Sequence[Clock], zt: Grid, zn: Grid, sig: np.ndarray, w: np.ndarray
) -> list[tuple[str, str]]:
    """Outcome and reason per meeting: exclusions in their pre-registered order (definition 12)."""
    out = []
    zt_set, zn_set = set(zt.dates), set(zn.dates)
    for c, sg, wi in zip(ck, sig, w, strict=True):
        if not np.isfinite(sg):
            out.append(("excluded", "burn-in"))
        elif c.x is None:
            out.append(("excluded", "after the extract"))
        elif not ({c.a, c.e} <= zt_set and {c.a, c.e, c.x} <= zn_set):
            out.append(("excluded", "no ZT or ZN mark"))
        else:
            out.append(("traded", "") if wi != 0 else ("flat", "w = 0"))
    return out


def core(zt_rd: RootData, zn_rd: RootData, dates: Sequence[dt.date], c_zn: float) -> pd.DataFrame:
    """H1 per meeting from bars: s, scale, w, outcome, hold move, rolls, gross, cost, net.

    Everything downstream of the bars, so the causality self-check can rerun it on corrupted bars.
    """
    zt, zn = build_grid(zt_rd), build_grid(zn_rd)
    ck = clocks(zn, dates)
    s = np.array([zt.dy(c.a, c.e) for c in ck])
    sig, _ = rolling_scale(s)
    w = np.clip(s / sig, -1.0, 1.0)
    oc = outcomes(ck, zt, zn, sig, w)
    rows = []
    for c, si, sg, wi, (o, r) in zip(ck, s, sig, w, oc, strict=True):
        live = o in {"traded", "flat"}
        dy = zn.dy(c.e, c.x) if live and c.x is not None else math.nan
        nr = zn.rolls(c.e, c.x) if live and c.x is not None else 0
        g = wi * dy if live else math.nan
        cost = abs(wi) * c_zn * (2 + 2 * nr) if live else math.nan
        rows.append(
            {
                "date": c.tau,
                "s_bp": si,
                "sigma_bp": sg,
                "w": wi if np.isfinite(sg) else math.nan,
                "outcome": o,
                "reason": r,
                "dy_zn_hold_bp": dy,
                "n_rolls": nr,
                "gross_bp": g,
                "cost_bp": cost,
                "net_bp": g - cost,
            }
        )
    return pd.DataFrame(rows)


# --------------------------------------------------------------------------------------- context
@dataclass(frozen=True, slots=True, kw_only=True)
class Ctx:
    """Everything a variant needs."""

    grids: dict[str, Grid]
    ck: list[Clock]
    meta: pd.DataFrame  # scheduled meetings with flags
    cost: dict[str, float]  # desk cost per order at USD 3k DV01 (never written)
    live: np.ndarray  # bool: traded or flat
    win: np.ndarray  # window label per meeting


def hold_pnl(
    ctx: Ctx, root: str, w: np.ndarray, exits: Sequence[dt.date | None]
) -> dict[str, np.ndarray]:
    """Gross, cost and net per meeting of position w * unit in ``root`` from e to ``exits``."""
    g = ctx.grids[root]
    n = len(ctx.ck)
    gross, cost, nroll, dy = (np.full(n, np.nan) for _ in range(4))
    for i, c in enumerate(ctx.ck):
        x = exits[i]
        if not ctx.live[i] or x is None:
            continue
        dy[i] = g.dy(c.e, x)
        nroll[i] = g.rolls(c.e, x)
        gross[i] = w[i] * dy[i]
        cost[i] = abs(w[i]) * ctx.cost[root] * (2 + 2 * nroll[i])
    return {"dy": dy, "gross": gross, "cost": cost, "net": gross - cost, "rolls": nroll}


def scaled(s: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Rolling scale and clipped weight of a per-meeting signal."""
    sig, _ = rolling_scale(s)
    return sig, np.clip(s / sig, -1.0, 1.0)


def window_stats(
    ctx: Ctx, pnl: Mapping[str, np.ndarray], window: str, mask: np.ndarray | None = None
) -> dict[str, Any]:
    """Gross, cost and net statistics of the meetings of one window (optionally a subset)."""
    sel = ctx.live & (ctx.win == window)
    if mask is not None:
        sel &= mask
    sel &= np.isfinite(pnl["net"])
    return {
        "gross": basic(pnl["gross"][sel]),
        "cost_mean_bp": float(np.mean(pnl["cost"][sel])) if sel.any() else math.nan,
        "net": basic(pnl["net"][sel]),
    }


def series(
    ctx: Ctx, pnl: Mapping[str, np.ndarray], window: str, key: str = "net"
) -> tuple[list[dt.date], np.ndarray]:
    """Dates and values of the meetings of one window."""
    sel = ctx.live & (ctx.win == window) & np.isfinite(pnl[key])
    return [c.tau for c, k in zip(ctx.ck, sel, strict=True) if k], pnl[key][sel]


# -------------------------------------------------------------------------------------- analysis
def h1_block(
    ctx: Ctx, h1: Mapping[str, np.ndarray], w: np.ndarray, stress: np.ndarray, window: str
) -> dict[str, Any]:
    """Everything reported for H1 in one window."""
    sel = ctx.live & (ctx.win == window)
    dates, net = series(ctx, h1, window)
    out: dict[str, Any] = window_stats(ctx, h1, window)
    out["counts"] = {
        "traded": int((sel & (w != 0)).sum()),
        "flat": int((sel & (w == 0)).sum()),
        "hawkish_w_pos": int((sel & (w > 0)).sum()),
        "dovish_w_neg": int((sel & (w < 0)).sum()),
        "mean_abs_w": float(np.abs(w[sel]).mean()),
        "share_full_size": float((np.abs(w[sel]) == 1).mean()),
        "mean_rolls": float(h1["rolls"][sel].mean()),
    }
    out["concentration"] = concentration(dates, net)
    out["hawkish"] = window_stats(ctx, h1, window, w > 0)
    out["dovish"] = window_stats(ctx, h1, window, w < 0)
    stressed = {"net": h1["gross"] - stress, "gross": h1["gross"], "cost": stress}
    out["stress_tick_v1"] = window_stats(ctx, stressed, window)
    if window == "development":
        dd = np.array([c.tau for c in ctx.ck])
        out["zero_lower_bound"] = window_stats(ctx, h1, window, dd < LIFTOFF)
        out["post_liftoff"] = window_stats(ctx, h1, window, dd >= LIFTOFF)
        zl_d, zl_v = series(ctx, {"net": np.where(dd < LIFTOFF, h1["net"], np.nan)}, window)
        pl_d, pl_v = series(ctx, {"net": np.where(dd >= LIFTOFF, h1["net"], np.nan)}, window)
        out["zero_lower_bound"]["concentration"] = concentration(zl_d, zl_v)
        out["post_liftoff"]["concentration"] = concentration(pl_d, pl_v)
    return out


def stress_cost(ctx: Ctx, w: np.ndarray, rolls: np.ndarray) -> np.ndarray:
    """tick-v1 per meeting: |w| (1 + rolls) (1e4 tick / P + 1e4 2.50 / (V P)) / D, entry mark."""
    zn = ctx.grids["ZN"]
    ids = {zn.held_iid[zn.pos_le(c.e)] for c in ctx.ck}
    book = load_ticks(ids)
    out = np.full(len(ctx.ck), np.nan)
    for i, c in enumerate(ctx.ck):
        if not ctx.live[i]:
            continue
        j = zn.pos_le(c.e)
        p = float(zn.held_price[j])
        tick = tick_of(book, zn.held_iid[j], zn.held_symbol[j], c.e)
        rt = (1e4 * tick / p + 1e4 * STRESS_FEE_USD / (USD_PER_POINT["ZN"] * p)) / DURATION["ZN"]
        out[i] = abs(w[i]) * (1 + rolls[i]) * rt
    return out


def statement_window_signal(ctx: Ctx, zt_raw: pd.DataFrame) -> np.ndarray:
    """S6: ZT yield move from S-5 to S+30 minutes on T* in T*'s front (last bar starting before)."""
    zt = ctx.grids["ZT"]
    meta = ctx.meta.set_index("date")
    tst = {c.tstar for c in ctx.ck}
    sub = zt_raw[zt_raw["session_date"].isin(tst)]
    out = np.full(len(ctx.ck), np.nan)
    for i, c in enumerate(ctx.ck):
        hh, mm = (int(v) for v in str(meta.loc[c.tau, "statement_et"]).split(":"))
        clock = pd.Timestamp(dt.datetime.combine(c.tau, dt.time(hh, mm)), tz=NY)
        front = zt.front[zt.pos_le(c.tstar)] if c.tstar in set(zt.dates) else None
        b = sub[(sub["session_date"] == c.tstar) & (sub["symbol"] == front)]
        t_ny = b["ts"].dt.tz_convert(NY)
        p0 = b.loc[t_ny < clock - pd.Timedelta(minutes=5), "close"]
        p1 = b.loc[t_ny < clock + pd.Timedelta(minutes=30), "close"]
        if len(p0) and len(p1):
            out[i] = -1e4 * (float(p1.iloc[-1]) / float(p0.iloc[-1]) - 1) / DURATION["ZT"]
    return out


def placebo(ctx: Ctx, statements: set[dt.date]) -> pd.DataFrame:
    """Benchmark (e): the H1 rule on every G anchor whose 2-session window has no statement."""
    zt, zn = ctx.grids["ZT"], ctx.grids["ZN"]
    g = zn.dates
    n = len(g)
    stmt = sorted(statements)
    sig = np.full(n, np.nan)
    valid = np.zeros(n, dtype=bool)
    for p in range(2, n - HOLD):
        k = bisect.bisect_right(stmt, g[p - 2])
        clean = k >= len(stmt) or stmt[k] > g[p]
        if clean and g[p + HOLD] < EXTRACT_END:
            valid[p] = True
            sig[p] = zt.dy(g[p - 2], g[p])
    rows = []
    for p in np.flatnonzero(valid):
        lo = max(p - PLACEBO_LOOKBACK, 0)
        prior = np.flatnonzero(valid[lo:p]) + lo
        if len(prior) < PLACEBO_MIN:
            continue
        scale = float(np.median(np.abs(sig[prior])))
        w = float(np.clip(sig[p] / scale, -1.0, 1.0))
        dy = zn.dy(g[p], g[p + HOLD])
        nr = zn.rolls(g[p], g[p + HOLD])
        gross = w * dy
        cost = abs(w) * ctx.cost["ZN"] * (2 + 2 * nr)
        rows.append(
            {
                "anchor": g[p],
                "window": window_of(g[p]),
                "w": w,
                "gross_bp": gross,
                "net_bp": gross - cost,
                "max_prior_anchor": g[int(prior.max())],
            }
        )
    return pd.DataFrame(rows)


def month_end_sessions(zn: Grid) -> set[dt.date]:
    """Sessions j in (E-3, E] for every month-end E (last G session of a month): EOM-1's window."""
    by_month: dict[tuple[int, int], int] = {}
    for i, d in enumerate(zn.dates):
        by_month[d.year, d.month] = i
    return {zn.dates[j] for i in by_month.values() for j in range(max(i - 2, 0), i + 1)}


def per_session_decomp(ctx: Ctx, w: np.ndarray, window: str) -> dict[str, Any]:
    """Diagnostic 2: mean of w * ZN yield change over hold sessions 1-5, 6-10, 11-15, 16-20."""
    zn = ctx.grids["ZN"]
    sel = ctx.live & (ctx.win == window)
    out = {}
    for lo in (1, 6, 11, 16):
        v = []
        for i in np.flatnonzero(sel):
            ie = zn.pos_le(ctx.ck[i].e)
            v.append(w[i] * (zn.cum[ie + lo + 4] - zn.cum[ie + lo - 1]))
        out[f"sessions_{lo}_{lo + 4}"] = basic(np.array(v))
    return out


def slopes(ctx: Ctx, s: np.ndarray, window: str, mask: np.ndarray | None = None) -> dict[str, Any]:
    """Diagnostic 1: OLS slope of ZN's move over (e, G[e+k]] and over (a, e] on s, HAC lag 2."""
    zn = ctx.grids["ZN"]
    sel = ctx.live & (ctx.win == window)
    if mask is not None:
        sel &= mask
    idx = np.flatnonzero(sel)
    out: dict[str, Any] = {}
    if len(idx) < 4:
        return {"n": len(idx), "note": "too few meetings"}
    y = np.array([zn.dy(ctx.ck[i].a, ctx.ck[i].e) for i in idx])
    out["impact_a_e"] = ols_hac(s[idx], y, SLOPE_NW_LAG)
    for k in SLOPE_HORIZONS:
        ii = [i for i in idx if k in ctx.ck[i].k_ends]
        y = np.array([zn.dy(ctx.ck[i].e, ctx.ck[i].k_ends[k]) for i in ii])
        r = ols_hac(s[ii], y, SLOPE_NW_LAG)
        r["n_capped"] = sum(
            ctx.grids["ZN"].pos_le(ctx.ck[i].k_ends[k]) - zn.pos_le(ctx.ck[i].e) < k for i in ii
        )
        out[f"drift_k{k}"] = r
    return out


def corr(a: np.ndarray, b: np.ndarray) -> float:
    """Pearson correlation over pairs where both are finite."""
    ok = np.isfinite(a) & np.isfinite(b)
    return float(np.corrcoef(a[ok], b[ok])[0, 1]) if ok.sum() > 2 else math.nan


# ------------------------------------------------------------------------------------ causality
def corrupt(rd: RootData, cutoff: pd.Timestamp, rng: np.random.Generator) -> RootData:
    """Copy of ``rd`` with every bar starting at or after ``cutoff`` given a random price."""
    hit = rd.bars["ts"].to_numpy() >= cutoff.tz_convert("UTC").tz_localize(None).to_datetime64()
    close = rd.bars["close"].to_numpy().copy()
    close[hit] *= 1 + rng.uniform(-0.05, 0.05, int(hit.sum()))
    return RootData(root=rd.root, bars=rd.bars.assign(close=close), fronts=rd.fronts)


def same(a: pd.Series, b: pd.Series) -> bool:
    """Equal floats (NaN equal) or equal labels."""
    if a.dtype.kind == "f":
        return bool(np.allclose(a.to_numpy(), b.to_numpy(), rtol=0, atol=1e-12, equal_nan=True))
    return bool((a.astype(str) == b.astype(str)).all())


def causality_check(
    zt_rd: RootData,
    zn_rd: RootData,
    *,
    dates: Sequence[dt.date],
    c_zn: float,
    base: pd.DataFrame,
    ck: Sequence[Clock],
) -> dict[str, Any]:
    """Corrupt prices after each entry (exit) mark; s, scale, w and set (P&L) must not change."""
    rng = np.random.default_rng(SEED)
    bad_entry, bad_exit = [], []
    n_entry = n_exit = 0
    for i, c in enumerate(ck):
        cut = pd.Timestamp(dt.datetime.combine(c.e, dt.time(15, 0)), tz=NY)
        alt = core(corrupt(zt_rd, cut, rng), corrupt(zn_rd, cut, rng), dates, c_zn)
        n_entry += 1
        bad_entry.extend(
            f"{c.tau} {col}"
            for col in ("s_bp", "sigma_bp", "w", "outcome", "reason")
            if not same(base[col].iloc[: i + 1], alt[col].iloc[: i + 1])
        )
        if c.x is None or base["outcome"].iloc[i] not in {"traded", "flat"}:
            continue
        cut = pd.Timestamp(dt.datetime.combine(c.x, dt.time(15, 0)), tz=NY)
        alt = core(corrupt(zt_rd, cut, rng), corrupt(zn_rd, cut, rng), dates, c_zn)
        n_exit += 1
        bad_exit.extend(
            f"{c.tau} {col}"
            for col in ("gross_bp", "cost_bp", "net_bp", "n_rolls")
            if not same(base[col].iloc[[i]], alt[col].iloc[[i]])
        )
    return {
        "meetings_entry_corrupted": n_entry,
        "entry_failures": bad_entry,
        "meetings_exit_corrupted": n_exit,
        "exit_failures": bad_exit,
        "passed": not bad_entry and not bad_exit,
    }


# ------------------------------------------------------------------------------------------ main
def build_ctx() -> tuple[Ctx, dict[str, RootData], pd.DataFrame, pd.DataFrame]:
    """Load data, build grids, clocks and the base H1 table."""
    rds, raws = {}, {}
    for r in ("ZT", "ZF", "ZN"):
        rds[r], raw = load_root(r)
        if r == "ZT":
            raws[r] = raw[["session_date", "symbol", "close", "ts"]]
    grids = {r: build_grid(rd) for r, rd in rds.items()}
    meta = scheduled_meetings()
    dates = meta["date"].tolist()
    table = desk_cost.load(pfd1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ("ZT", "ZF", "ZN")}
    base = core(rds["ZT"], rds["ZN"], dates, cost["ZN"])
    ck = clocks(grids["ZN"], dates)
    ctx = Ctx(
        grids=grids,
        ck=ck,
        meta=meta,
        cost=cost,
        live=base["outcome"].isin(["traded", "flat"]).to_numpy(),
        win=np.array([window_of(d) for d in dates]),
    )
    return ctx, rds, base, raws["ZT"]


def benchmarks(
    ctx: Ctx, h1: Mapping[str, np.ndarray], s: np.ndarray, plc: pd.DataFrame
) -> tuple[dict[str, Any], dict[str, dict[str, np.ndarray]]]:
    """Benchmarks (b)-(e) per window with H1 - (c), H1 - (d), H1 - (e)."""
    zt, zn = ctx.grids["ZT"], ctx.grids["ZN"]
    xs = [c.x for c in ctx.ck]
    long_zn = hold_pnl(ctx, "ZN", np.ones(len(s)), xs)
    long_zn = {**long_zn, "gross": -long_zn["dy"], "net": -long_zn["dy"] - long_zn["cost"]}
    s_c = np.array([zn.dy(c.a, c.e) for c in ctx.ck])
    s_d = np.array(
        [float(zt.cum[zt.pos_le(c.e)] - zt.cum[zt.pos_le(c.e) - TREND_N]) for c in ctx.ck]
    )
    pn = {"B/long-zn": long_zn}
    sigs = {}
    for name, sv in (("B/zn-own-move", s_c), ("B/zt-trend21", s_d)):
        sg, wv = scaled(sv)
        if not np.isfinite(sg[ctx.live]).all():
            msg = f"{name}: scale undefined at a live meeting"
            raise ValueError(msg)
        pn[name] = hold_pnl(ctx, "ZN", wv, xs)
        sigs[name] = sv
    out: dict[str, Any] = {}
    for wname in WINDOWS:
        h = window_stats(ctx, h1, wname)
        blk: dict[str, Any] = {k: window_stats(ctx, v, wname) for k, v in pn.items()}
        for k in ("B/zn-own-move", "B/zt-trend21"):
            _, d = series(ctx, {"net": h1["net"] - pn[k]["net"]}, wname)
            blk[f"H1_minus_{k}"] = basic(d)
        pw = plc[plc["window"] == wname]
        pst = {
            "net": basic(pw["net_bp"].to_numpy(), PLACEBO_NW_LAG),
            "gross": basic(pw["gross_bp"].to_numpy(), PLACEBO_NW_LAG),
            "first_anchor": str(pw["anchor"].min()),
            "last_anchor": str(pw["anchor"].max()),
            "nw_lag": PLACEBO_NW_LAG,
        }
        blk["B/placebo"] = pst
        blk["H1_minus_placebo"] = diff_t(h["net"], pst["net"]) | {
            "note": "SE = sqrt(se_H1^2 + se_placebo^2): treats the two means as independent "
            "(they overlap in time)"
        }
        out[wname] = blk
    out["signal_correlations_with_s"] = {k: corr(s[ctx.live], v[ctx.live]) for k, v in sigs.items()}
    return out, pn


def secondaries(
    ctx: Ctx, s: np.ndarray, w: np.ndarray, zt_raw: pd.DataFrame
) -> tuple[dict[str, Any], dict[str, dict[str, np.ndarray]]]:
    """The six development-only secondary tests with one-sided Holm p."""
    xs = [c.x for c in ctx.ck]
    dates = [c.tau for c in ctx.ck]
    s6 = statement_window_signal(ctx, zt_raw)
    sg6, w6 = scaled(s6)
    tc = np.array([d in TARGET_CHANGES for d in dates])
    pn = {
        "PFD-1/S1/hawkish": hold_pnl(ctx, "ZN", np.where(w > 0, w, 0.0), xs),
        "PFD-1/S2/target-change": hold_pnl(ctx, "ZN", np.where(tc, w, 0.0), xs),
        "PFD-1/S3/long-hold": hold_pnl(ctx, "ZN", w, [c.x_long for c in ctx.ck]),
        "PFD-1/S4/zf": hold_pnl(ctx, "ZF", w, xs),
        "PFD-1/S5/zt": hold_pnl(ctx, "ZT", w, xs),
        "PFD-1/S6/statement-window": hold_pnl(ctx, "ZN", np.nan_to_num(w6), xs),
    }
    res: dict[str, Any] = {}
    pv = {}
    for k, v in pn.items():
        st = window_stats(ctx, v, "development")
        n = st["net"]["n"]
        st["p_one_sided"] = one_sided_p(st["net"]["nw_t"], n)
        pv[k] = st["p_one_sided"]
        res[k] = st
    for k, p in holm(pv).items():
        res[k]["holm_p"] = p
        res[k]["passes_holm_5pct"] = p < 0.05
    dev = ctx.live & (ctx.win == "development")
    res["PFD-1/S1/hawkish"]["trades_only"] = basic(pn["PFD-1/S1/hawkish"]["net"][dev & (w > 0)])
    res["PFD-1/S2/target-change"]["trades_only"] = basic(
        pn["PFD-1/S2/target-change"]["net"][dev & tc]
    )
    res["PFD-1/S6/statement-window"]["signal"] = {
        "undefined_live_meetings": int((~np.isfinite(sg6) & ctx.live).sum()),
        "corr_with_s_dev": corr(s[dev], s6[dev]),
        "sign_agreement_dev": float((np.sign(s[dev]) == np.sign(s6[dev])).mean()),
    }
    res["note"] = (
        "Series = every live development meeting in date order, flat (0) where the variant "
        "takes no position; p from the NW t, Student t with n-1 df; Holm over the 6 tests."
    )
    return res, pn


def diagnostics(
    ctx: Ctx,
    h1: Mapping[str, np.ndarray],
    *,
    s: np.ndarray,
    w: np.ndarray,
    base: pd.DataFrame,
    b_pn: Mapping[str, Mapping[str, np.ndarray]],
) -> tuple[dict[str, Any], dict[str, dict[str, np.ndarray]]]:
    """Diagnostics 1-6 per window."""
    zt, zn = ctx.grids["ZT"], ctx.grids["ZN"]
    xs = [c.x for c in ctx.ck]
    dates = [c.tau for c in ctx.ck]
    sign_only = hold_pnl(ctx, "ZN", np.sign(w), xs)
    s_lat = np.array(
        [
            float(zt.cum[zt.pos_le(c.e) - 1] - zt.cum[zt.pos_le(c.a)] + zt.lat_ret[zt.pos_le(c.e)])
            for c in ctx.ck
        ]
    )
    _, w_lat = scaled(s_lat)
    latency = hold_pnl(ctx, "ZN", np.nan_to_num(w_lat), xs)
    lat_fb = set(zt.lat_fallback)
    eom = month_end_sessions(zn)
    g_eom = np.full(len(w), np.nan)
    for i, c in enumerate(ctx.ck):
        if ctx.live[i]:
            i0, i1 = zn.pos_le(c.e), zn.pos_le(c.x) if c.x else 0
            g_eom[i] = w[i] * sum(
                zn.ret[j] for j in range(i0 + 1, i1 + 1) if zn.dates[j] not in eom
            )
    eom_pn = {"gross": g_eom, "cost": h1["cost"], "net": g_eom - h1["cost"]}
    unsched = sorted(
        d for d in pd.to_datetime(pfd1.fomc_events().query("scheduled == '0'")["date"]).dt.date
    )
    in_hold = {
        str(c.tau): [str(u) for u in unsched if c.x and c.e < u <= c.x]
        for i, c in enumerate(ctx.ck)
        if ctx.live[i]
    }
    fomc1 = np.array([-zn.dy(c.tm2, c.e) for c in ctx.ck])
    tsm_sign = -np.sign(
        np.array([float(zt.cum[zt.pos_le(c.e)] - zt.cum[zt.pos_le(c.e) - TREND_N]) for c in ctx.ck])
    )
    meta = ctx.meta.set_index("date")
    sep = np.array([meta.loc[d, "sep"] == "1" for d in dates])
    pc = np.array([isinstance(meta.loc[d, "press_conference_et"], str) for d in dates])
    tc = np.array([d in TARGET_CHANGES for d in dates])
    out: dict[str, Any] = {}
    for wn in WINDOWS:
        sel = ctx.live & (ctx.win == wn)
        out[wn] = {
            "bkl_slopes": slopes(ctx, s, wn),
            "bkl_slopes_target_change": slopes(ctx, s, wn, tc),
            "bkl_slopes_positive_s": slopes(ctx, s, wn, s > 0),
            "bkl_slopes_negative_s": slopes(ctx, s, wn, s < 0),
            "hold_decomposition": per_session_decomp(ctx, w, wn),
            "D/sign-only": window_stats(ctx, sign_only, wn),
            "D/latency30": window_stats(ctx, latency, wn)
            | {
                "corr_s_lat_with_s": corr(s[sel], s_lat[sel]),
                "undefined_signal_meetings": int((~np.isfinite(w_lat[sel])).sum()),
                "entry_sessions_on_14xx_fallback": sorted(
                    str(ctx.ck[i].e) for i in np.flatnonzero(sel) if str(ctx.ck[i].e) in lat_fb
                ),
            },
            "eom_removed": window_stats(ctx, eom_pn, wn),
            "holds_with_unscheduled_statement": {
                k: v for k, v in in_hold.items() if v and window_of(dt.date.fromisoformat(k)) == wn
            },
            "corr_net_with_fomc1_h1": corr(h1["net"][sel], fomc1[sel]),
            "corr_net_with_tsm1_sign_at_e": corr(h1["net"][sel], tsm_sign[sel]),
            "corr_net_with_long_zn": corr(h1["net"][sel], b_pn["B/long-zn"]["net"][sel]),
            "subsets": {
                "sep": window_stats(ctx, h1, wn, sep),
                "non_sep": window_stats(ctx, h1, wn, ~sep),
                "press_conference": window_stats(ctx, h1, wn, pc),
                "no_press_conference": window_stats(ctx, h1, wn, ~pc),
                "target_change": window_stats(ctx, h1, wn, tc),
                "no_target_change": window_stats(ctx, h1, wn, ~tc),
            },
            "signal": {
                "mean_abs_s_bp": float(np.abs(s[sel]).mean()),
                "median_scale_bp": float(np.median(base["sigma_bp"][sel])),
                "sd_s_bp": float(s[sel].std(ddof=1)),
            },
        }
    return out, {"PFD-1/D/sign-only": sign_only, "PFD-1/D/latency30": latency}


def kill(h1d: dict[str, Any], h1v: dict[str, Any], plc_diff: float) -> dict[str, Any]:
    """Kill criteria 1-5 (section 7), judged at desk-v1, USD 3k DV01 per unit."""
    d, v = h1d["net"], h1v["net"]
    pl = h1d["post_liftoff"]["net"]
    k1 = d["mean_bp"] <= 0 or d["nw_t"] < 1.5
    k2 = pl["mean_bp"] <= 0
    k3 = plc_diff <= 0
    k4 = v["mean_bp"] <= 0
    k5 = h1d["stress_tick_v1"]["net"]["mean_bp"] <= 0
    any_reject = k1 or k2 or k3 or k4
    return {
        "1_development": {"mean_net_bp": d["mean_bp"], "nw_t": d["nw_t"], "n": d["n"], "fires": k1},
        "2_post_liftoff": {
            "mean_net_bp": pl["mean_bp"],
            "nw_t": pl["nw_t"],
            "n": pl["n"],
            "fires": k2,
        },
        "3_placebo": {"h1_minus_placebo_bp": plc_diff, "fires": k3},
        "4_validation": {"mean_net_bp": v["mean_bp"], "nw_t": v["nw_t"], "n": v["n"], "fires": k4},
        "5_stress": {
            "dev_mean_net_tick_v1_bp": h1d["stress_tick_v1"]["net"]["mean_bp"],
            "fires": (not any_reject) and k5,
            "applies": not any_reject,
        },
        "verdict": "reject" if any_reject else ("watch" if k5 else "pass-to-L2"),
    }


def jsonable(o: Any) -> Any:
    """Recursively convert numpy and NaN for JSON."""
    if isinstance(o, dict):
        return {str(k): jsonable(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [jsonable(v) for v in o]
    if isinstance(o, np.bool_ | bool):
        return bool(o)
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, float | np.floating):
        return None if not math.isfinite(float(o)) else round(float(o), 6)
    return o


def trials(
    code: str, entries: Sequence[tuple[str, str, dict[str, Any], str]]
) -> list[dict[str, Any]]:
    """trials.jsonl rows: per candidate and sample, net, gross and NW t."""
    rows = []
    for cid, sample, st, note in entries:
        net, gross = st["net"], st["gross"]
        status = "ok" if net.get("n", 0) > 0 else "failed"
        for metric, value, unit in (
            ("net_bp_per_meeting", net.get("mean_bp"), "bp"),
            ("gross_bp_per_meeting", gross.get("mean_bp"), "bp"),
            ("nw_t", net.get("nw_t"), "t"),
        ):
            rows.append(
                {
                    "candidate_id": cid,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": jsonable(value),
                    "unit": unit,
                    "n_obs": net.get("n", 0),
                    "cost_id": COST_ID,
                    "code": code,
                    "status": status,
                    "note": note,
                }
            )
    return rows


def events_csv(
    ctx: Ctx, base: pd.DataFrame, stress: np.ndarray, h1: Mapping[str, np.ndarray]
) -> pd.DataFrame:
    """One row per in-scope meeting (no prices)."""
    zn, zt = ctx.grids["ZN"], ctx.grids["ZT"]
    meta = ctx.meta.set_index("date")
    rows = []
    for i, c in enumerate(ctx.ck):
        live = bool(ctx.live[i])
        rows.append(
            {
                "date": c.tau,
                "window": ctx.win[i],
                "outcome": base["outcome"].iloc[i],
                "reason": base["reason"].iloc[i],
                "sep": meta.loc[c.tau, "sep"],
                "press_conference": isinstance(meta.loc[c.tau, "press_conference_et"], str),
                "target_change": TARGET_CHANGES.get(c.tau, ""),
                "session_a": c.a,
                "session_tstar": c.tstar,
                "session_e": c.e,
                "session_x": c.x or "",
                "zt_contract_e": zt.front[zt.pos_le(c.e)],
                "zn_contract_entry": zn.held_symbol[zn.pos_le(c.e)] if live else "",
                "zn_contract_exit": zn.front[zn.pos_le(c.x)] if live and c.x else "",
                "s_bp": base["s_bp"].iloc[i],
                "sigma_bp": base["sigma_bp"].iloc[i],
                "w": base["w"].iloc[i],
                "n_rolls": int(h1["rolls"][i]) if live else "",
                "dy_zn_hold_bp": h1["dy"][i],
                "gross_bp": h1["gross"][i],
                "cost_bp": h1["cost"][i],
                "net_bp": h1["net"][i],
                "stress_cost_bp": stress[i],
                "net_stress_bp": h1["gross"][i] - stress[i],
                "net_usd": h1["net"][i] * USD_PER_BP,
            }
        )
    df = pd.DataFrame(rows)
    num = df.select_dtypes("number").columns
    return df.assign(**{c: df[c].round(4) for c in num})


def main() -> None:  # noqa: PLR0915 - one linear driver; each step is a named function above
    """Run the study and write results.json, events.csv and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    ctx, rds, base, zt_raw = build_ctx()
    s = base["s_bp"].to_numpy()
    w = np.nan_to_num(base["w"].to_numpy())
    xs = [c.x for c in ctx.ck]
    h1 = hold_pnl(ctx, "ZN", w, xs)
    if not np.allclose(h1["net"][ctx.live], base["net_bp"].to_numpy()[ctx.live], atol=1e-12):
        msg = "core and hold_pnl disagree"
        raise AssertionError(msg)
    stress = stress_cost(ctx, w, h1["rolls"])

    # accounting: in scope = traded + flat + exclusions, by window and reason
    tab = base.assign(window=ctx.win).groupby(["window", "outcome", "reason"]).size()
    print("meetings by window, outcome and reason:\n", tab.to_string())
    if int(tab.sum()) != len(ctx.ck):
        msg = "meetings dropped silently"
        raise AssertionError(msg)
    _, used = rolling_scale(s)
    if any(u and max(u) >= i for i, u in enumerate(used)):
        msg = "scale uses the current or a later meeting"
        raise AssertionError(msg)

    statements = set(pd.to_datetime(pfd1.fomc_events()["date"]).dt.date)
    plc = placebo(ctx, statements)
    res: dict[str, Any] = {
        "study": "PFD-1",
        "researcher": "claude",
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "unit": "yield bp per unit (USD 3k DV01 at |w| = 1); USD = 3000 x bp",
    }
    res["H1"] = {wn: h1_block(ctx, h1, w, stress, wn) for wn in WINDOWS}
    bm, b_pn = benchmarks(ctx, h1, s, plc)
    res["benchmarks"] = bm
    diag, d_pn = diagnostics(ctx, h1, s=s, w=w, base=base, b_pn=b_pn)
    res["diagnostics"] = diag
    sec, s_pn = secondaries(ctx, s, w, zt_raw)
    res["secondary"] = sec
    plc_diff = bm["development"]["H1_minus_placebo"]["diff_bp"]
    res["kill_criteria"] = kill(res["H1"]["development"], res["H1"]["validation"], plc_diff)

    # trials and deflated Sharpe (distinct development candidates)
    entries: list[tuple[str, str, dict[str, Any], str]] = []
    for wn in WINDOWS:
        entries.append(
            (
                "PFD-1/H1/base",
                wn,
                res["H1"][wn],
                "ZN 20-session hold signed by ZT (a, e] move, rolling-median scale",
            )
        )
        entries.extend(
            (f"PFD-1/{k}", wn, bm[wn][k], "benchmark")
            for k in ("B/long-zn", "B/zn-own-move", "B/zt-trend21")
        )
        entries.append(
            ("PFD-1/B/placebo", wn, bm[wn]["B/placebo"], "per anchor (overlapping), NW lag 20")
        )
        entries.extend(
            (k, wn, diag[wn][k.removeprefix("PFD-1/")], "diagnostic")
            for k in ("PFD-1/D/sign-only", "PFD-1/D/latency30")
        )
    entries.extend((k, "development", sec[k], "secondary (Holm family of 6)") for k in s_pn)
    trial_rows = trials(code, entries)
    dev_series = {"PFD-1/H1/base": h1, **{f"PFD-1/{k}": v for k, v in b_pn.items()}, **d_pn, **s_pn}
    srs = []
    for v in dev_series.values():
        _, x = series(ctx, v, "development")
        srs.append(float(x.mean() / x.std(ddof=1)))
    _, hx = series(ctx, h1, "development")
    sr = float(hx.mean() / hx.std(ddof=1))
    res["deflated_sharpe"] = deflated_sharpe(
        sr, len(hx), float(stats.skew(hx)), float(stats.kurtosis(hx, fisher=False)), srs
    ) | {
        "note": "trials = the 12 per-meeting development candidates "
        "(placebo excluded: per anchor, overlapping)"
    }
    res["n_variants_evaluated"] = {
        "distinct_candidates": len({r["candidate_id"] for r in trial_rows}),
        "candidate_x_sample": len({(r["candidate_id"], r["sample"]) for r in trial_rows}),
    }

    print("causality self-check (corrupting bars; about a minute) ...")
    res["causality"] = causality_check(
        rds["ZT"],
        rds["ZN"],
        dates=[c.tau for c in ctx.ck],
        c_zn=ctx.cost["ZN"],
        base=base,
        ck=ctx.ck,
    )
    res["causality"]["scale_uses_only_earlier_meetings"] = True
    res["causality"]["placebo_scale_uses_only_earlier_anchors"] = bool(
        (plc["max_prior_anchor"] < plc["anchor"]).all()
    )
    res["exclusion_table"] = {f"{a} | {b} | {c or '-'}": int(n) for (a, b, c), n in tab.items()}
    res["data"] = {
        r: {
            "grid_sessions": len(g.dates),
            "fallback_marks": g.fallback_marks,
            "carried_back_marks": g.carried_back,
            "latency_fallback_sessions": len(g.lat_fallback) if r == "ZT" else 0,
            "rolls_in_sample": int(g.roll.sum()),
        }
        for r, g in ctx.grids.items()
    }
    res["data"]["grids_identical"] = (
        ctx.grids["ZT"].dates == ctx.grids["ZN"].dates == ctx.grids["ZF"].dates
    )
    res["data"]["quality_excluded_sessions"] = sorted(str(d) for d in quality_excluded("ZN"))
    res["data"]["placebo_anchors"] = {wn: int((plc["window"] == wn).sum()) for wn in WINDOWS}

    (HERE / "results.json").write_text(json.dumps(jsonable(res), indent=1) + "\n")
    events_csv(ctx, base, stress, h1).to_csv(HERE / "events.csv", index=False)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in trial_rows))
    for wn in WINDOWS:
        n = res["H1"][wn]["net"]
        print(f"H1 {wn}: net {n['mean_bp']:.3f} bp/meeting, NW t {n['nw_t']:.2f}, n {n['n']}")
    print("kill criteria:", json.dumps(jsonable(res["kill_criteria"]), indent=1))
    print("causality passed:", res["causality"]["passed"])


if __name__ == "__main__":
    main()
