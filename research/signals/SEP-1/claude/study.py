"""SEP-1 (H1) and DOT-1 (H2) round 1 (Claude): STIR futures around the FOMC dot plot.

Implements `research/signals/SEP-1/README.md` (pre-registration, definitions 1-8, sections 3-7)
on the study extract read through `ustalpha.studies.sep1`, development and validation only (the
holdout rows are absent from the extract).

Run: `USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/SEP-1/claude/study.py`.
Writes results.json, events.csv and trials.jsonl next to this file.

Units. STIR prices are 100 minus a rate in percent, so 100 x (price change) is bp of rate. P&L is
bp of rate x units (1 unit = USD 3k DV01); USD = 3,000 x bp. w > 0 means SHORT futures (bet the
implied rate rises): gross = w x 100 x (P_entry - P_exit). Times: CME session dates; bar `ts`
(UTC bar start) is converted to America/New_York. Every signal uses data up to its 15:00 mark;
basis and EFFR adjustments use dates before the mark's session only.

No raw price, settlement or volume is written to any output: the files carry dates, contracts,
dots, G, S, R, Delta, b and e in bp, weights, mark sources, rate changes in bp and P&L.
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from itertools import pairwise
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import eqs1, sep1

OUT = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
RUN_ID = "claude-r1-20261205"
MARK_MIN = 14 * 60 + 59  # bar starting 14:59 New York: the C1 mark
FIRST_MIN = 14 * 60
UNIT_USD = 3000.0  # USD per bp of rate at 1 unit (USD 3k DV01)
FEE_USD = 2.50  # USD per contract per round trip (tick-v1)
USD_PER_BP = {"GE": 25.0, "SR3": 25.0, "ZQ": 41.67}
ZT_DURATION = 1.9  # S4: price return -> bp of yield per unit of DV01
ZT_USD_PER_POINT = 2000.0
WINDOWS = ("development", "validation")
GE_MONTH_CODE = {3: "H", 6: "M", 9: "U", 12: "Z", 1: "F"}
MDP2_END = dt.date(2015, 11, 19)
REGIMES = {
    "dev_2012-01..2015-06": (dt.date(2012, 1, 1), dt.date(2015, 6, 30)),
    "dev_2015-09..2018-12": (dt.date(2015, 9, 1), dt.date(2018, 12, 31)),
}
LONG_HOLD = dt.date(2019, 12, 11)
CORRUPT_AMPL = 0.05
EPS = 1e-9


# ----------------------------------------------------------------------------------------------
# Small statistics
# ----------------------------------------------------------------------------------------------


def nw_lag(n: int) -> int:
    """Newey-West lag of the brief: max(floor(4 (n/100)^(2/9)), 2)."""
    return int(max(math.floor(4 * (n / 100) ** (2 / 9)), 2))


def nw_t(x: Sequence[float] | np.ndarray, lag: int | None = None) -> float:
    """Newey-West (Bartlett) t of the mean; the brief's lag unless given."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n < 3:
        return math.nan
    q = nw_lag(n) if lag is None else lag
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(q, n - 1) + 1):
        s += 2 * (1 - k / (q + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def plain_t(x: Sequence[float] | np.ndarray) -> float:
    """Ordinary t of the mean (iid)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 2:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else math.nan


def r6(x: float | None) -> float | None:
    """Round for JSON; NaN and None become null."""
    if x is None or not np.isfinite(x):
        return None
    return round(float(x), 6)


def one_sided_p(t: float, n: int) -> float:
    """One-sided p of a t statistic (Student t, n - 1 df)."""
    if not np.isfinite(t) or n < 3:
        return math.nan
    return float(stats.t.sf(t, df=n - 1))


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    n = len(items)
    adj: dict[str, float] = {}
    run = 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (n - i) * p))
        adj[k] = run
    return adj


def deflated_sharpe(net: np.ndarray, trial_srs: Sequence[float]) -> dict[str, Any]:
    """Bailey-Lopez de Prado deflated Sharpe (per event) against the trials' Sharpes."""
    t = len(net)
    sd = float(net.std(ddof=1))
    sr = float(net.mean() / sd) if sd > 0 else math.nan
    srs = np.array([s for s in trial_srs if s is not None and np.isfinite(s)])
    n = len(srs)
    var = float(srs.var(ddof=1))
    g = 0.5772156649
    sr0 = math.sqrt(var) * (
        (1 - g) * stats.norm.ppf(1 - 1 / n) + g * stats.norm.ppf(1 - 1 / (n * math.e))
    )
    sk = float(stats.skew(net))
    ku = float(stats.kurtosis(net, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, EPS))
    z = (sr - sr0) * math.sqrt(t - 1) / den
    return {
        "sharpe_per_event": r6(sr),
        "n_trials": n,
        "var_trial_sharpe": r6(var),
        "sr0_expected_max": r6(sr0),
        "skew": r6(sk),
        "kurtosis": r6(ku),
        "dsr": r6(float(stats.norm.cdf(z))),
        "psr_vs_0": r6(float(stats.norm.cdf(sr * math.sqrt(t - 1) / den))),
    }


def ols(y: np.ndarray, x: np.ndarray, names: Sequence[str]) -> dict[str, Any] | None:
    """OLS with a constant: coefficients, plain and HC1 standard errors, n, R^2."""
    ok = np.isfinite(y) & np.all(np.isfinite(x), axis=1)
    if ok.sum() < x.shape[1] + 3:
        return None
    xx = sm.add_constant(x[ok], has_constant="add")
    fit = sm.OLS(y[ok], xx).fit()
    hc = fit.get_robustcov_results(cov_type="HC1")
    out: dict[str, Any] = {"n": int(ok.sum()), "r2": r6(float(fit.rsquared))}
    for k, nm in enumerate(["const", *names]):
        out[nm] = {
            "coef": r6(float(fit.params[k])),
            "se": r6(float(fit.bse[k])),
            "t": r6(float(fit.tvalues[k])),
            "se_hc1": r6(float(hc.bse[k])),
            "t_hc1": r6(float(hc.tvalues[k])),
        }
    return out


# ----------------------------------------------------------------------------------------------
# Contracts and marks (definitions 1 and 4)
# ----------------------------------------------------------------------------------------------


def as_date(s: pd.Series) -> pd.Series:
    """Session dates as ``datetime.date``."""
    return pd.to_datetime(s).dt.date


def quality_excluded(root: str) -> set[dt.date]:
    """Sessions excluded for ``root`` in quality.csv (action exclude, root * or ``root``)."""
    q = pd.read_csv(sep1.study_dir() / "quality.csv", dtype=str)
    q = q[(q["action"] == "exclude") & q["root"].isin(["*", root])]
    out: set[dt.date] = set()
    for a, b in zip(q["date_from"], q["date_to"], strict=True):
        out.update(d.date() for d in pd.date_range(a, b, freq="D"))
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Contract:
    """A resolved outright definition (matched on id, symbol and life)."""

    root: str
    instrument_id: int
    symbol: str
    tick: float
    named: tuple[int, int]
    resolved_by: str
    first: dt.date
    last: dt.date

    @property
    def label(self) -> str:
        """Symbol with the named month, e.g. GEZ3 (2013-12)."""
        return f"{self.symbol} ({self.named[0]}-{self.named[1]:02d})"


class Definitions:
    """Outright definitions with their lives, matched on id, symbol and date together."""

    def __init__(self, inst: pd.DataFrame) -> None:
        """Keep the definitions with their lives as dates."""
        i = inst.copy()
        i["first"] = i["first_seen"].dt.date
        i["last"] = i["last_seen"].dt.date
        i["exp_ym"] = i["expiration"].dt.year * 12 + i["expiration"].dt.month - 1
        self.inst = i
        self.lives: dict[tuple[int, str], list[tuple[dt.date, dt.date]]] = {}
        for iid, sym, a, b in zip(
            i["instrument_id"], i["raw_symbol"], i["first"], i["last"], strict=True
        ):
            self.lives.setdefault((int(iid), str(sym)), []).append((a, b))
        self._cache: dict[tuple[str, tuple[int, int], dt.date], Contract | None] = {}

    def valid(self, iid: int, sym: str, d: dt.date) -> bool:
        """True if a definition with this id and symbol covers session d."""
        return any(a <= d <= b for a, b in self.lives.get((iid, sym), []))

    def resolve(self, root: str, named: tuple[int, int], d: dt.date) -> Contract | None:
        """The definition of ``root`` named ``named`` whose life covers session d.

        Matched on root, expiry month (``eqs1.expiry_month``) and life. GE definitions of
        contracts still listed in April 2023 carry the SOFR conversion date (2023-04-14) as their
        expiration; for those the symbol (GE + month code + last year digit) is used with the same
        life condition, flagged ``symbol``. None if nothing matches.
        """
        key = (root, named, d)
        if key in self._cache:
            return self._cache[key]
        y, mth = eqs1.expiry_month(root, named)
        i = self.inst
        live = (i["root"] == root) & (i["first"] <= d) & (i["last"] >= d)
        hit = i[live & (i["exp_ym"] == y * 12 + mth - 1)]
        how = "expiry"
        if hit.empty and root == "GE":
            sym = f"GE{GE_MONTH_CODE[named[1]]}{named[0] % 10}"
            hit = i[live & (i["raw_symbol"] == sym)]
            how = "symbol"
        if len(hit) > 1:
            msg = f"{root} named {named} at {d}: {len(hit)} definitions"
            raise ValueError(msg)
        out = None
        if len(hit) == 1:
            h = hit.iloc[0]
            out = Contract(
                root=root,
                instrument_id=int(h["instrument_id"]),
                symbol=str(h["raw_symbol"]),
                tick=float(h["min_price_increment"]),
                named=named,
                resolved_by=how,
                first=h["first"],
                last=h["last"],
            )
        self._cache[key] = out
        return out


def bar_marks(bars: pd.DataFrame, root: str) -> pd.DataFrame:
    """Close of the last bar starting 14:00-14:59 New York per session, id and symbol.

    ``src`` is ``bar_1459`` when that bar starts at 14:59 and ``bar_fallback`` otherwise.
    Sessions excluded in quality.csv for ``root`` have no bar mark.
    """
    ny = bars["ts"].dt.tz_convert(NY)
    minute = ny.dt.hour * 60 + ny.dt.minute
    b = bars.assign(minute=minute, session=as_date(bars["session_date"]))
    b = b[(b["minute"] >= FIRST_MIN) & (b["minute"] <= MARK_MIN)].sort_values("ts")
    last = b.groupby(["session", "instrument_id", "symbol"], sort=False).tail(1)
    last = last[~last["session"].isin(quality_excluded(root))]
    src = np.where(last["minute"] == MARK_MIN, "bar_1459", "bar_fallback")
    return pd.DataFrame(
        {
            "session": last["session"].to_numpy(),
            "instrument_id": last["instrument_id"].astype("int64").to_numpy(),
            "symbol": last["symbol"].astype(str).to_numpy(),
            "price": last["close"].to_numpy(dtype=float),
            "src": src,
        }
    )


@dataclass(slots=True, kw_only=True)
class Store:
    """STIR bar marks and settlements keyed by (id, session), valid on id + symbol + date."""

    bars: dict[tuple[int, dt.date], tuple[float, str]] = field(default_factory=dict)
    settle: dict[tuple[int, dt.date], float] = field(default_factory=dict)
    rejected: dict[str, int] = field(default_factory=dict)

    def add_root(self, defs: Definitions, root: str) -> None:
        """Add the bar marks and the settlements of a STIR root."""
        mk = bar_marks(sep1.bars_1m(root), root)
        ok = [
            defs.valid(int(i), str(y), s)
            for i, y, s in zip(mk["instrument_id"], mk["symbol"], mk["session"], strict=True)
        ]
        self.rejected[f"{root}_bar_marks"] = len(ok) - sum(ok)
        mk = mk[ok]
        for i, s, p, src in zip(
            mk["instrument_id"], mk["session"], mk["price"], mk["src"], strict=True
        ):
            self.bars[(int(i), s)] = (float(p), str(src))
        st = sep1.settlements(root)
        st = st.assign(session=as_date(st["trade_date"]))
        st = st[~st["session"].isin(quality_excluded(root))]
        st = (
            st.sort_values(["settle_final", "settle_at"])
            .groupby(["session", "instrument_id", "symbol"], sort=False)
            .tail(1)
        )
        ok2 = [
            defs.valid(int(i), str(y), s)
            for i, y, s in zip(st["instrument_id"], st["symbol"], st["session"], strict=True)
        ]
        self.rejected[f"{root}_settlements"] = len(ok2) - sum(ok2)
        st = st[ok2]
        for i, s, p in zip(st["instrument_id"], st["session"], st["settle_px"], strict=True):
            self.settle[(int(i), s)] = float(p)


# ----------------------------------------------------------------------------------------------
# ZT front-contract index (secondary S4; PROCESS.md 2b rolls)
# ----------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class ZtIndex:
    """ZT front-contract cumulative return index on the ZT mark grid (C1 marks)."""

    grid: list[dt.date]
    level: dict[dt.date, float]  # cumulative sum of single-contract daily C1 returns
    front: dict[dt.date, int]
    switches: list[dt.date]
    tick: dict[dt.date, float]
    px_scale: dict[dt.date, float]  # front price / 100 on the session (internal; never written)
    stale_prev: list[str]

    def rolls_inside(self, entry: dt.date, exit_: dt.date) -> int:
        """Rolls inside a hold: switches j <= exit whose roll session (grid before j) > entry."""
        n = 0
        for j in self.switches:
            i = self.grid.index(j)
            if entry < self.grid[i - 1] and j <= exit_:
                n += 1
        return n


def zt_index(defs: Definitions) -> ZtIndex:
    """Build ZT's single-contract daily return index (roll at 15:00 the session before)."""
    bars = sep1.bars_1m("ZT")
    mk = bar_marks(bars, "ZT")
    marks: dict[tuple[dt.date, int], float] = {}
    for s, i, y, p in zip(
        mk["session"], mk["instrument_id"], mk["symbol"], mk["price"], strict=True
    ):
        if defs.valid(int(i), str(y), s):
            marks[(s, int(i))] = float(p)
    r = sep1.rolls()
    r = r[r["root"] == "ZT"].dropna(subset=["front_id"]).copy()
    r["session"] = as_date(r["session_date"])
    r = r.sort_values("session")
    front = {s: int(i) for s, i in zip(r["session"], r["front_id"], strict=True)}
    fsym = {s: str(y) for s, y in zip(r["session"], r["front_symbol"], strict=True)}
    grid = [s for s, i in front.items() if (s, i) in marks]
    by_c: dict[int, list[dt.date]] = {}
    for s, i in sorted(marks):
        by_c.setdefault(i, []).append(s)
    level = {grid[0]: 0.0}
    acc = 0.0
    stale: list[str] = []
    for prev, cur in pairwise(grid):
        c = front[cur]
        p_prev = marks.get((prev, c))
        if p_prev is None:
            earlier = [s for s in by_c.get(c, []) if s < cur]
            if not earlier:
                msg = f"ZT: no earlier mark of {c} before {cur}"
                raise ValueError(msg)
            p_prev = marks[(earlier[-1], c)]
            stale.append(f"{cur}: previous mark of {fsym[cur]} from {earlier[-1]}")
        acc += marks[(cur, c)] / p_prev - 1.0
        level[cur] = acc
    tick: dict[dt.date, float] = {}
    for s in grid:
        hit = defs.inst[
            (defs.inst["instrument_id"] == front[s])
            & (defs.inst["raw_symbol"] == fsym[s])
            & (defs.inst["first"] <= s)
            & (defs.inst["last"] >= s)
        ]
        tick[s] = float(hit["min_price_increment"].iloc[0]) if len(hit) else math.nan
    switches = [b for a, b in pairwise(grid) if front[a] != front[b]]
    px = {s: marks[(s, front[s])] / 100.0 for s in grid}
    return ZtIndex(
        grid=grid,
        level=level,
        front={s: front[s] for s in grid},
        switches=switches,
        tick=tick,
        px_scale=px,
        stale_prev=stale,
    )


# ----------------------------------------------------------------------------------------------
# The market: marks, basis and EFFR with optional corruption (causality self-checks)
# ----------------------------------------------------------------------------------------------


def corrupt_factor(key: int, d: dt.date) -> float:
    """Deterministic pseudo-random price factor in [1 - A, 1 + A] (causality checks)."""
    h = hashlib.sha256(f"{key}|{d.isoformat()}".encode()).digest()
    u = int.from_bytes(h[:8], "big") / 2**64
    return 1.0 + CORRUPT_AMPL * (2 * u - 1)


@dataclass(slots=True, kw_only=True)
class Market:
    """Everything the rules read.

    ``cut``: prices, settlements and EFFR dated after it are corrupted (a causality check);
    None for the real run.
    """

    grid: list[dt.date]
    pos: dict[dt.date, int]
    defs: Definitions
    store: Store
    effr: dict[dt.date, float]
    effr_dates: list[dt.date]
    ranges: pd.DataFrame
    cut: dt.date | None = None
    _basis: dict[tuple[str, dt.date], Adjust] = field(default_factory=dict)

    def with_cut(self, cut: dt.date | None) -> Market:
        """A copy sharing the data whose prices after ``cut`` are corrupted."""
        return Market(
            grid=self.grid,
            pos=self.pos,
            defs=self.defs,
            store=self.store,
            effr=self.effr,
            effr_dates=self.effr_dates,
            ranges=self.ranges,
            cut=cut,
        )

    def _bump(self, v: float, key: int, d: dt.date) -> float:
        return v * corrupt_factor(key, d) if self.cut is not None and d > self.cut else v

    def settle(self, iid: int, d: dt.date) -> float | None:
        """CME settlement of contract ``iid`` for trade date d."""
        v = self.store.settle.get((iid, d))
        return None if v is None else self._bump(v, iid, d)

    def mark(self, c: Contract, d: dt.date, mode: str = "hier") -> tuple[float, str] | None:
        """C1 mark (definition 1): 14:59 bar, last 14:00-14:58 bar, settlement (flagged), none.

        ``mode`` = ``settle`` uses the settlement only (diagnostic 7).
        """
        if not self.defs.valid(c.instrument_id, c.symbol, d):
            return None
        if mode == "hier":
            b = self.store.bars.get((c.instrument_id, d))
            if b is not None:
                return self._bump(b[0], c.instrument_id, d), b[1]
        s = self.settle(c.instrument_id, d)
        return (s, "settlement") if s is not None else None

    def effr_on(self, d: dt.date) -> float | None:
        """EFFR for observation date d, carried forward from the last observation <= d."""
        i = int(
            np.searchsorted(
                np.asarray(self.effr_dates, dtype="datetime64[D]"), np.datetime64(d), "right"
            )
        )
        if i == 0:
            return None
        od = self.effr_dates[i - 1]
        if (d - od).days > 7:
            return None
        return self._bump(self.effr[od], -1, od)

    def prev_session(self, s: dt.date) -> dt.date:
        """The grid session before s."""
        return self.grid[self.pos[s] - 1]

    def adjust(self, root: str, s: dt.date) -> Adjust:
        """B and e (percent) for a mark on session s: 60 grid dates ending the session before s.

        b_d = (100 - S_N,d) - mean(100 - S_ZQ1,d, 100 - S_ZQ2,d) for the root's quarterly
        contract named N = ``basis_named_month(d)`` and the ZQ months ``basis_zq_months(N)``,
        on the dates of the window with all three settlements (at least 40); e = mean of
        EFFR_d - target midpoint_d over the same dates (EFFR carried forward over holidays).
        """
        key = (root, s)
        if key in self._basis:
            return self._basis[key]
        end = self.pos[s] - 1
        window = self.grid[max(0, end - sep1.BASIS_DAYS + 1) : end + 1]
        bs: list[float] = []
        es: list[float] = []
        used: list[dt.date] = []
        for d in window:
            n = sep1.basis_named_month(d)
            q = self.defs.resolve(root, n, d)
            z1, z2 = (self.defs.resolve("ZQ", m, d) for m in sep1.basis_zq_months(n))
            if q is None or z1 is None or z2 is None:
                continue
            sq = (
                self.settle(q.instrument_id, d)
                if self.defs.valid(q.instrument_id, q.symbol, d)
                else None
            )
            s1 = (
                self.settle(z1.instrument_id, d)
                if self.defs.valid(z1.instrument_id, z1.symbol, d)
                else None
            )
            s2 = (
                self.settle(z2.instrument_id, d)
                if self.defs.valid(z2.instrument_id, z2.symbol, d)
                else None
            )
            ef = self.effr_on(d)
            if sq is None or s1 is None or s2 is None or ef is None:
                continue
            bs.append((100 - sq) - 0.5 * ((100 - s1) + (100 - s2)))
            es.append(ef - sep1.target_midpoint_pct(self.ranges, d))
            used.append(d)
        out = Adjust(
            b=float(np.mean(bs)) if len(bs) >= sep1.BASIS_MIN_DAYS else math.nan,
            e=float(np.mean(es)) if len(es) >= sep1.BASIS_MIN_DAYS else math.nan,
            n_dates=len(used),
            last_date=max(used) if used else None,
            first_date=min(used) if used else None,
        )
        self._basis[key] = out
        return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Adjust:
    """Root basis b and EFFR-midpoint e (percent) for one mark."""

    b: float
    e: float
    n_dates: int
    last_date: dt.date | None
    first_date: dt.date | None

    @property
    def ok(self) -> bool:
        """At least 40 basis dates (definition 4)."""
        return bool(self.n_dates >= sep1.BASIS_MIN_DAYS)


def implied(r_pct: float, a: Adjust, adj: str) -> float:
    """M = r - b - e (``full``), r (``none``), r - b (``basis``), r - e (``effr``), percent."""
    match adj:
        case "full":
            return r_pct - a.b - a.e
        case "none":
            return r_pct
        case "basis":
            return r_pct - a.b
        case "effr":
            return r_pct - a.e
        case "effr_only_zq":
            return r_pct - a.e
    msg = f"unknown adjustment {adj}"
    raise ValueError(msg)


# ----------------------------------------------------------------------------------------------
# Events (definitions 2, 3, 8) and rules
# ----------------------------------------------------------------------------------------------


def window_of(d: dt.date, windows: dict[str, list[str]]) -> str:
    """Window of a release date (``manifest()["windows"]``); ``buffer`` otherwise."""
    for name in WINDOWS:
        a, b = (dt.date.fromisoformat(x) for x in windows[name])
        if a <= d <= b:
            return name
    return "buffer"


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One SEP release with its sessions, dots and traded contract."""

    ev: sep1.SepEvent
    window: str
    year0: int
    dot: float | None  # next-year dot (end of y0 + 1), percent
    stale: float | None  # previous release's dot for the same date
    dot_y0: float | None  # current-year dot (S1)
    contract: Contract | None
    zq: Contract | None  # S1: ZQ for January of y0 + 1
    hold: int  # sessions from entry to exit


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """One evaluated variant (candidate)."""

    cid: str
    kind: str = "h1"  # h1 (entry -> exit) | h2 (decision -> exit)
    signal: str = "gap"  # gap | surprise | reaction | trend | short
    dot: str = "y1"  # y1 | stale | y0
    instrument: str = "stir"  # stir | zq | zt
    adj: str = "full"  # full | none | basis | effr
    weight: str = "gap"  # gap | matched | unit
    exit_after: int | None = None  # sessions after entry (S2, hold40); None = H1 exit
    lag: int = sep1.DOT_LAG_SESSIONS  # H2 decision lag (sessions after the statement session)
    threshold_bp: float = 0.0  # H2: trade only when |g| > threshold
    marks: str = "hier"  # hier | settle
    cost_id: str = "tick-v1"
    note: str = ""


@dataclass(slots=True, kw_only=True)
class Trade:
    """One event under one rule: traded, zero or excluded (with a reason)."""

    release: dt.date
    window: str
    outcome: str  # traded | zero | excluded
    reason: str = ""
    listed: list[str] = field(default_factory=list)
    signal_bp: float = math.nan
    w: float = 0.0
    start: dt.date | None = None
    end: dt.date | None = None
    start_src: str = ""
    end_src: str = ""
    d_rate_bp: float = math.nan  # rate change start -> end, bp (unit position, not signed by w)
    gross: float = 0.0
    cost: float = 0.0
    stress: float = 0.0
    hold: int = 0
    root: str = ""
    tick: float = math.nan

    @property
    def net(self) -> float:
        """Gross minus the decision cost."""
        return self.gross - self.cost

    @property
    def net_stress(self) -> float:
        """Gross minus the stress cost."""
        return self.gross - self.stress

    @property
    def scored(self) -> bool:
        """Traded or zero (counted in the per-event mean)."""
        return self.outcome in {"traded", "zero"}


@dataclass(frozen=True, slots=True, kw_only=True)
class World:
    """Market, events, ZT index and the S4 desk cost per order (private; never written)."""

    mkt: Market
    events: list[Event]
    zt: ZtIndex
    zt_order_bp: float


def stir_unit_cost(c: Contract, ticks: float) -> float:
    """Round-trip cost per unit, bp of rate: ``ticks`` ticks of the entry definition + fee."""
    return 100.0 * c.tick * ticks + FEE_USD / USD_PER_BP[c.root]


def rate_pct(px: float) -> float:
    """Rate (percent) of a STIR price."""
    return 100.0 - px


def next_marked(
    mkt: Market, c: Contract, target: dt.date, mode: str, limit: int = 15
) -> tuple[dt.date, tuple[float, str]] | None:
    """Mark at ``target`` or the next grid session with one (an exit without a mark moves)."""
    i = mkt.pos[target]
    for s in mkt.grid[i : i + limit]:
        mk = mkt.mark(c, s, mode)
        if mk is not None:
            return s, mk
    return None


def h2_decision(w: World, e: Event, lag: int) -> dt.date | None:
    """Decision session ``lag`` sessions after the statement session, if >= 10 remain."""
    if e.ev.exit is None:
        return None
    t = w.mkt.pos[e.ev.statement]
    x = w.mkt.pos[e.ev.exit]
    d = t + lag
    if x - d < sep1.DOT_MIN_REMAINING:
        return None
    return w.mkt.grid[d]


@dataclass(frozen=True, slots=True, kw_only=True)
class Signals:
    """The quantities of definitions 5-6 for one event (percent unless _bp)."""

    r_pre: float | None
    r_entry: float | None
    src_pre: str
    src_entry: str
    adj_pre: Adjust
    adj_entry: Adjust
    m_pre: float
    m_entry: float
    g_bp: float  # G
    s_bp: float  # S
    r_bp: float  # R
    delta_bp: float  # Delta


def signals(w: World, e: Event, mkt: Market, adj: str = "full", mode: str = "hier") -> Signals:
    """G, S, R and Delta of an event under an adjustment variant (definitions 4-5)."""
    c = e.contract
    if c is None:
        msg = f"{e.ev.release}: no contract"
        raise ValueError(msg)
    pre = mkt.mark(c, e.ev.pre, mode)
    ent = mkt.mark(c, e.ev.entry, mode)
    a_pre = mkt.adjust(c.root, e.ev.pre)
    a_ent = mkt.adjust(c.root, e.ev.entry)
    r_pre = rate_pct(pre[0]) if pre else None
    r_ent = rate_pct(ent[0]) if ent else None
    m_pre = implied(r_pre, a_pre, adj) if r_pre is not None and a_pre.ok else math.nan
    m_ent = implied(r_ent, a_ent, adj) if r_ent is not None and a_ent.ok else math.nan
    dot = e.dot if e.dot is not None else math.nan
    return Signals(
        r_pre=r_pre,
        r_entry=r_ent,
        src_pre=pre[1] if pre else "none",
        src_entry=ent[1] if ent else "none",
        adj_pre=a_pre,
        adj_entry=a_ent,
        m_pre=m_pre,
        m_entry=m_ent,
        g_bp=100 * (dot - m_ent),
        s_bp=100 * (dot - m_pre),
        r_bp=100 * (dot - e.stale) if e.stale is not None else math.nan,
        delta_bp=100 * (r_ent - r_pre) if r_pre is not None and r_ent is not None else math.nan,
    )


def h2_signal(
    w: World, e: Event, mkt: Market, d: dt.date, *, adj: str = "full", mode: str = "hier"
) -> tuple[float, Adjust, tuple[float, str] | None]:
    """G = 100 x (m(D) - dot) with b and e ending at D - 1 (definition 6), bp."""
    c = e.contract
    assert c is not None
    mk = mkt.mark(c, d, mode)
    a = mkt.adjust(c.root, d)
    if mk is None or not a.ok or e.dot is None:
        return math.nan, a, mk
    return 100 * (implied(rate_pct(mk[0]), a, adj) - e.dot), a, mk


class SkipEvent(Exception):  # noqa: N818 - control flow, not an error
    """An event that is not traded under a rule (excluded with a reason)."""


def trade_stir(
    mkt: Market,
    e: Event,
    c: Contract,
    *,
    wt: float,
    start: dt.date,
    end: dt.date,
    mode: str,
    signal_bp: float,
) -> Trade:
    """Hold ``wt`` units of contract c from the C1 mark at ``start`` to that at ``end``."""
    t = Trade(release=e.ev.release, window=e.window, outcome="traded", signal_bp=signal_bp, w=wt)
    t.root, t.tick = c.root, c.tick
    a = mkt.mark(c, start, mode)
    b = next_marked(mkt, c, end, mode)
    if a is None or b is None:
        t.outcome, t.w = "excluded", 0.0
        t.reason = "no entry mark" if a is None else "no exit mark within 15 sessions"
        return t
    t.start, t.start_src = start, a[1]
    t.end, t.end_src = b[0], b[1][1]
    if b[0] != end:
        t.listed.append(f"exit moved {end} -> {b[0]}")
    t.hold = mkt.pos[b[0]] - mkt.pos[start]
    t.d_rate_bp = 100.0 * (a[0] - b[1][0])
    t.gross = wt * t.d_rate_bp
    t.cost = abs(wt) * stir_unit_cost(c, 1.0)
    t.stress = abs(wt) * stir_unit_cost(c, 1.5)
    if wt == 0:
        t.outcome = "zero"
    return t


def trade_zt(w: World, e: Event, *, wt: float, start: dt.date, end: dt.date, sig: float) -> Trade:
    """Hold ``wt`` units of USD 3k DV01 of the ZT front contract (S4), desk-v1 decision cost."""
    t = Trade(release=e.ev.release, window=e.window, outcome="traded", signal_bp=sig, w=wt)
    t.root = "ZT"
    z = w.zt
    later = [s for s in z.grid if s >= end]
    if start not in z.level or not later:
        t.outcome, t.w = "excluded", 0.0
        t.reason = "no ZT entry mark" if start not in z.level else "no ZT exit mark"
        return t
    x = later[0]
    if x != end:
        t.listed.append(f"ZT exit moved {end} -> {x}")
    t.start, t.end, t.start_src, t.end_src = start, x, "zt_c1", "zt_c1"
    t.hold = w.mkt.pos[x] - w.mkt.pos[start]
    t.d_rate_bp = -(z.level[x] - z.level[start]) * 1e4 / ZT_DURATION
    t.gross = wt * t.d_rate_bp
    trips = 1 + z.rolls_inside(start, x)
    t.cost = abs(wt) * 2 * trips * w.zt_order_bp
    ps = z.px_scale[start]
    tick_bp = z.tick[start] * 100.0 / (ps * ZT_DURATION)
    fee_bp = FEE_USD / (ZT_USD_PER_POINT * ps * 100 * ZT_DURATION * 1e-4)
    t.stress = abs(wt) * trips * (tick_bp + fee_bp)  # tick-v1 is the S4 stress
    t.tick = z.tick[start]
    if wt == 0:
        t.outcome = "zero"
    return t


def gap_signal_h1(rule: Rule, e: Event, mkt: Market, sg: Signals) -> float:
    """The gap of an H1-type rule at entry (next-year, stale or current-year dot), bp."""
    if rule.dot == "y1":
        return sg.g_bp
    if rule.dot == "stale":
        if e.stale is None:
            raise SkipEvent("no stale dot")
        return 100 * (e.stale - sg.m_entry)
    # y0 in ZQ (S1): ZQ for January of y0 + 1, m = r - e
    if e.ev.release.month == 12:
        raise SkipEvent("December release (S1 skips)")
    if e.zq is None or e.dot_y0 is None:
        raise SkipEvent("no ZQ contract or current-year dot")
    zq_mk = mkt.mark(e.zq, e.ev.entry, rule.marks)
    if zq_mk is None:
        raise SkipEvent("no ZQ entry mark")
    return 100 * (e.dot_y0 - implied(rate_pct(zq_mk[0]), sg.adj_entry, "effr"))


def weight_h1(
    rule: Rule, e: Event, mkt: Market, sg: Signals, wbar: dict[str, float]
) -> tuple[float, float]:
    """(signal bp, w) of an H1-type rule; w > 0 = short futures."""
    match rule.signal:
        case "gap":
            sig = gap_signal_h1(rule, e, mkt, sg)
            wt = sep1.gap_weight(sig) if sig != 0 else 0.0
            if rule.weight == "matched":
                wt *= wbar[f"scale_{e.window}"]
        case "surprise":
            sig = sg.s_bp
            wt = sep1.gap_weight(sig) if np.isfinite(sig) and sig != 0 else 0.0
        case "reaction":
            sig = sg.delta_bp
            wt = float(np.sign(sig)) * wbar[e.window] if np.isfinite(sig) else 0.0
        case "short":
            sig = math.nan
            wt = 1.0 if rule.weight == "unit" else wbar[e.window]
        case _:
            msg = f"unknown H1 signal {rule.signal}"
            raise ValueError(msg)
    return sig, wt


def evaluate_h1(rule: Rule, w: World, e: Event, wbar: dict[str, float], mkt: Market) -> Trade:
    """H1-type rules: entry at T+1, exit at the H1 exit (or ``exit_after`` sessions, capped)."""
    if e.contract is None or e.ev.exit is None:
        msg = f"{e.ev.release}: no contract or exit"
        raise ValueError(msg)
    sg = signals(w, e, mkt, rule.adj if rule.instrument != "zq" else "full", rule.marks)
    start, end = e.ev.entry, e.ev.exit
    if rule.exit_after is not None:
        end = mkt.grid[min(mkt.pos[start] + rule.exit_after, mkt.pos[e.ev.exit])]
    if sg.r_entry is None:
        raise SkipEvent("no entry mark")
    if not sg.adj_entry.ok:
        raise SkipEvent("fewer than 40 basis dates")
    sig, wt = weight_h1(rule, e, mkt, sg, wbar)
    if rule.instrument == "zt":
        return trade_zt(w, e, wt=wt, start=start, end=end, sig=sig)
    c = e.zq if rule.instrument == "zq" else e.contract
    assert c is not None
    t = trade_stir(mkt, e, c, wt=wt, start=start, end=end, mode=rule.marks, signal_bp=sig)
    if rule.signal == "surprise" and not np.isfinite(sig):
        t.listed.append("S undefined (pre mark or pre basis missing): zero")
    return t


def evaluate_h2(rule: Rule, w: World, e: Event, wbar: dict[str, float], mkt: Market) -> Trade:
    """H2-type rules: decide at T + lag sessions (>= 10 left), hold to the H1 exit."""
    if e.contract is None or e.ev.exit is None:
        msg = f"{e.ev.release}: no contract or exit"
        raise ValueError(msg)
    d = h2_decision(w, e, rule.lag)
    if d is None:
        raise SkipEvent(f"fewer than {sep1.DOT_MIN_REMAINING} sessions after T+{rule.lag}")
    if rule.lag == sep1.DOT_LAG_SESSIONS and d != e.ev.dot_decision:
        msg = f"{e.ev.release}: decision {d} != sep_events {e.ev.dot_decision}"
        raise AssertionError(msg)
    g, a, mk = h2_signal(w, e, mkt, d, adj=rule.adj, mode=rule.marks)
    if mk is None:
        raise SkipEvent("no decision mark")
    if not a.ok:
        raise SkipEvent("fewer than 40 basis dates")
    match rule.signal:
        case "gap":
            sig = g
            wt = float(np.clip(g / sep1.GAP_SCALE_BP, -1.0, 1.0)) if g != 0 else 0.0
            if abs(g) <= rule.threshold_bp:
                wt = 0.0
        case "trend":
            ent = mkt.mark(e.contract, e.ev.entry, rule.marks)
            if ent is None:
                raise SkipEvent("no entry mark")
            sig = 100 * (rate_pct(mk[0]) - rate_pct(ent[0]))
            wt = float(np.sign(sig)) * wbar[e.window]
        case "short":
            sig = math.nan
            wt = 1.0 if rule.weight == "unit" else wbar[e.window]
        case _:
            msg = f"unknown H2 signal {rule.signal}"
            raise ValueError(msg)
    return trade_stir(
        mkt, e, e.contract, wt=wt, start=d, end=e.ev.exit, mode=rule.marks, signal_bp=sig
    )


def evaluate(
    rule: Rule, w: World, e: Event, wbar: dict[str, float], mkt: Market | None = None
) -> Trade:
    """One event under one rule (definitions 5-8 and the variants of sections 3 and 5)."""
    m = w.mkt if mkt is None else mkt
    try:
        if e.ev.exit is None:
            raise SkipEvent("no exit (buffer)")
        if e.contract is None:
            raise SkipEvent("no contract definition")
        if rule.kind == "h1":
            return evaluate_h1(rule, w, e, wbar, m)
        return evaluate_h2(rule, w, e, wbar, m)
    except SkipEvent as x:
        return Trade(release=e.ev.release, window=e.window, outcome="excluded", reason=str(x))


def run_rule(rule: Rule, w: World, wbar: dict[str, float] | None = None) -> list[Trade]:
    """Every event (all windows, buffer included) under a rule."""
    wb = wbar or {}
    return [evaluate(rule, w, e, wb) for e in w.events]


# ----------------------------------------------------------------------------------------------
# Building the world
# ----------------------------------------------------------------------------------------------


def build_world() -> tuple[World, dict[str, Any]]:
    """Load the extract, resolve every event's sessions, dots and contracts."""
    r = sep1.rolls()
    grid = sorted(as_date(r.loc[r["root"] == "ZT", "session_date"]).unique())
    defs = Definitions(sep1.instruments())
    store = Store()
    for root in sep1.STIR_ROOTS:
        store.add_root(defs, root)
    ef = sep1.effr()
    effr = {d.date(): float(v) for d, v in zip(ef["date"], ef["effr"], strict=True)}
    mkt = Market(
        grid=grid,
        pos={s: i for i, s in enumerate(grid)},
        defs=defs,
        store=store,
        effr=effr,
        effr_dates=sorted(effr),
        ranges=sep1.target_range(),
    )
    med = sep1.sep_medians()
    windows = sep1.manifest()["windows"]
    releases = list(med["release_date"])
    evs = sep1.sep_events(grid, releases)
    events: list[Event] = []
    for ev in evs:
        y0 = int(med.loc[med["release_date"] == ev.release, "year0"].item())
        if ev.release > ev.statement:
            msg = f"dot released after the statement session: {ev.release}"
            raise AssertionError(msg)
        root, named, _ = sep1.target_contract(ev.entry, y0 + 1)
        c = defs.resolve(root, named, ev.entry)
        zq = defs.resolve("ZQ", (y0 + 1, 1), ev.entry)
        hold = mkt.pos[ev.exit] - mkt.pos[ev.entry] if ev.exit else 0
        events.append(
            Event(
                ev=ev,
                window=window_of(ev.release, windows),
                year0=y0,
                dot=sep1.dot_pct(med, ev.release, y0 + 1),
                stale=sep1.stale_dot_pct(med, ev.release, y0 + 1),
                dot_y0=sep1.dot_pct(med, ev.release, y0),
                contract=c,
                zq=zq,
                hold=hold,
            )
        )
    path = sep1.study_dir() / "desk_cost.toml"
    zt_order_bp = desk_cost.load(path)["ZT"].order_cost_bp(3.0)
    w = World(mkt=mkt, events=events, zt=zt_index(defs), zt_order_bp=zt_order_bp)
    side = {
        "rejected_rows_by_definition": store.rejected,
        "zt_stale_previous_marks": w.zt.stale_prev,
        "grid": [str(grid[0]), str(grid[-1]), len(grid)],
    }
    return w, side


# ----------------------------------------------------------------------------------------------
# Statistics per window (section 3)
# ----------------------------------------------------------------------------------------------


def scored(trades: Sequence[Trade], window: str) -> list[Trade]:
    """Traded and zero events of a window, in release order."""
    return [t for t in trades if t.window == window and t.scored]


def arr(ts: Sequence[Trade], f: Callable[[Trade], float]) -> np.ndarray:
    """Array of a trade attribute."""
    return np.array([f(t) for t in ts], dtype=float)


def outcome_table(trades: Sequence[Trade], window: str) -> dict[str, Any]:
    """Events by outcome and reason; asserts events = traded + zero + excluded."""
    ts = [t for t in trades if t.window == window]
    n_tr = sum(t.outcome == "traded" for t in ts)
    n_z = sum(t.outcome == "zero" for t in ts)
    exc: dict[str, int] = {}
    for t in ts:
        if t.outcome == "excluded":
            exc[t.reason] = exc.get(t.reason, 0) + 1
    if n_tr + n_z + sum(exc.values()) != len(ts):
        msg = f"{window}: events do not add up"
        raise AssertionError(msg)
    return {
        "events": len(ts),
        "traded": n_tr,
        "zero": n_z,
        "excluded": exc,
        "listed": [f"{t.release}: {x}" for t in ts for x in t.listed],
    }


def loyo(ts: Sequence[Trade]) -> dict[str, Any]:
    """Leave-one-year-out (by release year) NW t and mean range."""
    years = sorted({t.release.year for t in ts})
    tv, mv = [], []
    for y in years:
        x = arr([t for t in ts if t.release.year != y], lambda t: t.net)
        tv.append(nw_t(x))
        mv.append(float(x.mean()))
    return {
        "nw_t_min": r6(min(tv)),
        "nw_t_max": r6(max(tv)),
        "mean_min": r6(min(mv)),
        "mean_max": r6(max(mv)),
        "year_dropped_at_min_t": years[int(np.nanargmin(tv))],
    }


def concentration(ts: Sequence[Trade]) -> dict[str, Any]:
    """Best and worst event, the mean without each, top-3 share, leave-one-year-out."""
    net = arr(ts, lambda t: t.net)
    ib, iw = int(np.argmax(net)), int(np.argmin(net))
    wo_b = np.delete(net, ib)
    wo_w = np.delete(net, iw)
    top3 = np.sort(net)[::-1][:3].sum()
    return {
        "best": {"release": str(ts[ib].release), "net_bp": r6(net[ib])},
        "worst": {"release": str(ts[iw].release), "net_bp": r6(net[iw])},
        "mean_without_best": r6(float(wo_b.mean())),
        "nw_t_without_best": r6(nw_t(wo_b)),
        "mean_without_worst": r6(float(wo_w.mean())),
        "nw_t_without_worst": r6(nw_t(wo_w)),
        "share_of_net_top3": r6(float(top3 / net.sum())) if net.sum() != 0 else None,
        "leave_one_year_out": loyo(ts),
    }


def group_stats(ts: Sequence[Trade], key: Callable[[Trade], str]) -> dict[str, Any]:
    """Mean net, sum and n per group."""
    out: dict[str, Any] = {}
    for k in sorted({key(t) for t in ts}):
        x = arr([t for t in ts if key(t) == k], lambda t: t.net)
        out[k] = {
            "n": len(x),
            "mean_net_bp": r6(float(x.mean())),
            "sum_net_bp": r6(float(x.sum())),
            "nw_t": r6(nw_t(x)) if len(x) >= 3 else None,
        }
    return out


def regime_of(d: dt.date) -> str:
    """Development regime (section 2) or validation sub-period label."""
    for k, (a, b) in REGIMES.items():
        if a <= d <= b:
            return k
    if d.year >= 2019:
        if d == LONG_HOLD:
            return "val_2019-12_long_hold"
        return (
            "val_2019_cuts"
            if d.year == 2019
            else ("val_2020-21_zlb" if d.year < 2022 else "val_2022_hikes")
        )
    return "other"


def core_stats(ts: Sequence[Trade]) -> dict[str, Any]:
    """Mean net, gross, cost, stress, t statistics and per-unit figures of scored events."""
    if not ts:
        return {"n": 0}
    net = arr(ts, lambda t: t.net)
    gross = arr(ts, lambda t: t.gross)
    cost = arr(ts, lambda t: t.cost)
    stress = arr(ts, lambda t: t.net_stress)
    aw = arr(ts, lambda t: abs(t.w))
    hold = arr(ts, lambda t: float(t.hold))
    n = len(net)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    half = stats.t.ppf(0.95, n - 1) * sd / math.sqrt(n) if n > 1 else math.nan
    traded = [t for t in ts if t.outcome == "traded"]
    return {
        "n": n,
        "n_traded": len(traded),
        "mean_net_bp": r6(float(net.mean())),
        "mean_net_usd": r6(float(net.mean()) * UNIT_USD),
        "mean_gross_bp": r6(float(gross.mean())),
        "mean_cost_bp": r6(float(cost.mean())),
        "mean_net_stress_tick1.5_bp": r6(float(stress.mean())),
        "nw_t_stress": r6(nw_t(stress)),
        "sd_net_bp": r6(sd),
        "nw_lag": nw_lag(n),
        "nw_t": r6(nw_t(net)),
        "plain_t": r6(plain_t(net)),
        "ci90_mean_net_bp": [r6(float(net.mean()) - half), r6(float(net.mean()) + half)],
        "hit_rate_traded": r6(float(np.mean([t.net > 0 for t in traded]))) if traded else None,
        "annual_sharpe_4_per_year": r6(float(net.mean()) / sd * 2.0) if sd > 0 else None,
        "mean_abs_w": r6(float(aw.mean())),
        "net_bp_per_unit": r6(float(net.sum() / aw.sum())) if aw.sum() > 0 else None,
        "net_bp_per_unit_session": r6(float(net.sum() / (aw * hold).sum()))
        if (aw * hold).sum() > 0
        else None,
        "sum_net_bp": r6(float(net.sum())),
    }


def marks_by_source(ts: Sequence[Trade]) -> dict[str, dict[str, int]]:
    """Entry and exit marks by source."""
    out: dict[str, dict[str, int]] = {"entry": {}, "exit": {}}
    for t in ts:
        if t.outcome == "excluded":
            continue
        out["entry"][t.start_src] = out["entry"].get(t.start_src, 0) + 1
        out["exit"][t.end_src] = out["exit"].get(t.end_src, 0) + 1
    return out


def full_stats(trades: Sequence[Trade], window: str) -> dict[str, Any]:
    """Headline statistics with concentration, by year, regime and root."""
    ts = scored(trades, window)
    out: dict[str, Any] = {
        "outcomes": outcome_table(trades, window),
        "per_event": core_stats(ts),
        "marks_by_source": marks_by_source(ts),
    }
    if len(ts) >= 3:
        out["concentration"] = concentration(ts)
        out["by_year"] = group_stats(ts, lambda t: str(t.release.year))
        out["by_regime"] = group_stats(ts, lambda t: regime_of(t.release))
        out["by_root"] = group_stats(ts, lambda t: t.root)
    if window == "validation":
        keep = [t for t in ts if t.release != LONG_HOLD]
        out["without_2019-12_hold"] = core_stats(keep)
        out["the_2019-12_hold"] = [
            {"release": str(t.release), "w": r6(t.w), "net_bp": r6(t.net), "hold": t.hold}
            for t in ts
            if t.release == LONG_HOLD
        ]
    return out


def compact_stats(trades: Sequence[Trade], window: str) -> dict[str, Any]:
    """Per-event statistics and outcomes only."""
    ts = scored(trades, window)
    return {"outcomes": outcome_table(trades, window), "per_event": core_stats(ts)}


def contrast(a: Sequence[Trade], b: Sequence[Trade], window: str) -> dict[str, Any]:
    """Rule minus benchmark per event on the common scored events."""
    da = {t.release: t for t in scored(a, window)}
    db = {t.release: t for t in scored(b, window)}
    common = sorted(set(da) & set(db))
    d = np.array([da[k].net - db[k].net for k in common])
    if len(d) < 3:
        return {"n_common": len(d)}
    return {
        "n_common": len(d),
        "rule_mean_net_bp": r6(float(np.mean([da[k].net for k in common]))),
        "benchmark_mean_net_bp": r6(float(np.mean([db[k].net for k in common]))),
        "diff_mean_bp": r6(float(d.mean())),
        "diff_nw_t": r6(nw_t(d)),
        "diff_plain_t": r6(plain_t(d)),
        "corr": r6(
            float(np.corrcoef([da[k].net for k in common], [db[k].net for k in common])[0, 1])
        ),
    }


def mean_abs_w(trades: Sequence[Trade]) -> dict[str, float]:
    """The rule's mean |w| per window (scored events; zeros count as 0)."""
    return {wn: float(np.mean([abs(t.w) for t in scored(trades, wn)])) for wn in WINDOWS}


# ----------------------------------------------------------------------------------------------
# Diagnostics (section 3)
# ----------------------------------------------------------------------------------------------


def event_signals(w: World) -> dict[dt.date, Signals]:
    """Base-case signals of every scored event."""
    return {e.ev.release: signals(w, e, w.mkt) for e in w.events if e.ev.exit is not None}


def diag_regressions(w: World, h1: Sequence[Trade], sig: dict[dt.date, Signals]) -> dict[str, Any]:
    """Diagnostic 1 (day-0 pass-through of S) and 2 (error-correction slope on G)."""
    out: dict[str, Any] = {}
    for wn in WINDOWS:
        evs = [e for e in w.events if e.window == wn]
        s_ = np.array([sig[e.ev.release].s_bp for e in evs])
        r_ = np.array([sig[e.ev.release].r_bp for e in evs])
        dl = np.array([sig[e.ev.release].delta_bp for e in evs])
        g_ = np.array([sig[e.ev.release].g_bp for e in evs])
        th = {t.release: t for t in h1 if t.window == wn and t.scored}
        hold = np.array(
            [th[e.ev.release].d_rate_bp if e.ev.release in th else math.nan for e in evs]
        )
        out[wn] = {
            "d1_delta_on_S": ols(dl, s_[:, None], ["S"]),
            "d1_delta_on_S_R": ols(dl, np.column_stack([s_, r_]), ["S", "R"]),
            "d1_delta_on_R": ols(dl, r_[:, None], ["R"]),
            "d2_hold_change_on_G": ols(hold, g_[:, None], ["G"]),
            "d2_hold_change_on_G_R": ols(hold, np.column_stack([g_, r_]), ["G", "R"]),
        }
    out["compare"] = {
        "sr1204_day0_next_year_daily": "0.34 (s.e. 0.09)",
        "sr1204_day0_next_year_intraday": "0.26 (s.e. 0.05)",
        "sr1204_gamma2_4q": 0.27,
        "sr1204_gamma2_8q": 0.13,
        "note": "S is survey-free (contains the standing dots-market gap); the slope on G is per "
        "hold (about one quarter) and in bp of rate change per bp of gap; mean-reversion toward "
        "the dot implies a POSITIVE slope (rate rises when the dot is above).",
    }
    return out


def diag_split(h1: Sequence[Trade], h2: Sequence[Trade]) -> dict[str, Any]:
    """Diagnostic 3: H1 gross entry -> D and D -> exit; correlation of the second half with H2."""
    d2 = {t.release: t for t in h2 if t.scored}
    out: dict[str, Any] = {}
    for wn in WINDOWS:
        first, second, h2g = [], [], []
        for t in scored(h1, wn):
            u = d2.get(t.release)
            if u is None:
                continue
            if u.end != t.end:
                msg = f"{t.release}: H1 and H2 exits differ"
                raise AssertionError(msg)
            first.append(t.w * (t.d_rate_bp - u.d_rate_bp))
            second.append(t.w * u.d_rate_bp)
            h2g.append(u.gross)
        a, b, c = np.array(first), np.array(second), np.array(h2g)
        out[wn] = {
            "n": len(a),
            "h1_gross_entry_to_D_mean_bp": r6(float(a.mean())),
            "nw_t_first": r6(nw_t(a)),
            "h1_gross_D_to_exit_mean_bp": r6(float(b.mean())),
            "nw_t_second": r6(nw_t(b)),
            "corr_h1_second_half_vs_h2_gross": r6(float(np.corrcoef(b, c)[0, 1])),
        }
    return out


def cycle_book(w: World, h1: Sequence[Trade], h2: Sequence[Trade]) -> list[Trade]:
    """Diagnostic 4: w from entry to D, w + w2 from D to exit, cost on traded changes."""
    d2 = {t.release: t for t in h2 if t.scored}
    ev = {e.ev.release: e for e in w.events}
    out: list[Trade] = []
    for t in h1:
        if not t.scored:
            out.append(t)
            continue
        c = ev[t.release].contract
        assert c is not None
        half = stir_unit_cost(c, 1.0) / 2
        half_s = stir_unit_cost(c, 1.5) / 2
        u = d2.get(t.release)
        n = Trade(release=t.release, window=t.window, outcome="traded", w=t.w, root=t.root)
        n.start, n.end, n.start_src, n.end_src, n.hold = (
            t.start,
            t.end,
            t.start_src,
            t.end_src,
            t.hold,
        )
        if u is None:
            n.gross, n.cost, n.stress = t.gross, t.cost, t.stress
        else:
            r1 = t.d_rate_bp - u.d_rate_bp
            n.gross = t.w * r1 + (t.w + u.w) * u.d_rate_bp
            legs = abs(t.w) + abs(u.w) + abs(t.w + u.w)
            n.cost, n.stress = half * legs, half_s * legs
        if t.w == 0 and (u is None or u.w == 0):
            n.outcome = "zero"
        out.append(n)
    return out


def diag_sign_changes(
    w: World, h1: Sequence[Trade], h2: Sequence[Trade], var: dict[str, list[Trade]]
) -> dict[str, Any]:
    """Diagnostic 6: share of events whose sign of w (w2) changes under each basis variant."""
    out: dict[str, Any] = {}
    for name in ("no-basis", "basis-only", "effr-only"):
        for which, base in (("h1", h1), ("h2", h2)):
            alt = {t.release: t for t in var[f"{which}_{name}"] if t.scored}
            for wn in WINDOWS:
                bs = [t for t in scored(base, wn) if t.release in alt]
                ch = [np.sign(t.w) != np.sign(alt[t.release].w) for t in bs]
                out[f"{which}_{name}_{wn}"] = {
                    "n": len(ch),
                    "sign_changes": int(sum(ch)),
                    "share": r6(float(np.mean(ch))) if ch else None,
                }
    return out


def diag_mdp2(w: World) -> dict[str, Any]:
    """Diagnostic 7: event-session bar marks to 2015-11-19 more than one tick from settlement."""
    n_cmp = n_far = 0
    for e in w.events:
        c = e.contract
        if c is None or e.ev.release > MDP2_END:
            continue
        for s in (e.ev.pre, e.ev.entry, e.ev.dot_decision, e.ev.exit):
            if s is None or s > MDP2_END:
                continue
            b = w.mkt.store.bars.get((c.instrument_id, s))
            st = w.mkt.store.settle.get((c.instrument_id, s))
            if b is None or st is None:
                continue
            n_cmp += 1
            n_far += abs(b[0] - st) > c.tick + EPS
    return {"comparisons": n_cmp, "more_than_one_tick": n_far}


def diag_portfolio(w: World, rules: dict[str, list[Trade]]) -> dict[str, Any]:
    """Diagnostic 9: correlation with FOMC-1 (H1, Claude log) and EQS-1 (Claude book) by overlap."""
    root = OUT.parents[1]
    out: dict[str, Any] = {}
    f1 = pd.read_csv(root / "FOMC-1" / "claude" / "events_h1.csv", usecols=["date", "net_bp"])
    f1["date"] = pd.to_datetime(f1["date"]).dt.date
    f1 = f1[f1["date"] < dt.date(2023, 1, 1)]
    eq = pd.read_csv(root / "EQS-1" / "claude" / "book.csv", usecols=["month", "net"])
    eq = eq[eq["month"] < "2023-01"]
    eqm = {pd.Period(m, "M"): float(v) for m, v in zip(eq["month"], eq["net"], strict=True)}
    pos = w.mkt.pos
    for name, trades in rules.items():
        for wn in WINDOWS:
            ts = scored(trades, wn)
            x, yf, ye = [], [], []
            for t in ts:
                if t.start is None or t.end is None:
                    continue
                a, b = pos[t.start], pos[t.end]
                tot = 0.0
                for d, v in zip(f1["date"], f1["net_bp"], strict=True):
                    i = int(
                        np.searchsorted(
                            np.asarray(w.mkt.grid, dtype="datetime64[D]"), np.datetime64(d)
                        )
                    )
                    if i - 2 < b and i + 1 > a:
                        tot += float(v)
                months = pd.period_range(t.start, t.end, freq="M")
                x.append(t.net)
                yf.append(tot)
                ye.append(sum(eqm.get(m, 0.0) for m in months))
            xa = np.array(x)
            out[f"{name}_{wn}"] = {
                "n": len(xa),
                "corr_fomc1_h1_overlapping_meetings": r6(float(np.corrcoef(xa, yf)[0, 1]))
                if np.std(yf) > 0
                else None,
                "corr_eqs1_h1_book_overlapping_months": r6(float(np.corrcoef(xa, ye)[0, 1]))
                if np.std(ye) > 0
                else None,
            }
    out["note"] = (
        "FOMC-1: Claude's published H1 log (meetings before 2023 only); EQS-1: Claude's round-1 "
        "monthly book; PFD-1's logs are not in this worktree. Overlap by calendar."
    )
    return out


def tick_sensitivity(trades: Sequence[Trade]) -> dict[str, Any]:
    """The rule if every STIR trade paid the pre-registration's expected deferred tick 0.005."""
    out = {}
    for wn in WINDOWS:
        ts = scored(trades, wn)
        net = np.array(
            [t.gross - abs(t.w) * (0.5 + FEE_USD / USD_PER_BP.get(t.root, 25.0)) for t in ts]
        )
        st = np.array(
            [t.gross - abs(t.w) * (0.75 + FEE_USD / USD_PER_BP.get(t.root, 25.0)) for t in ts]
        )
        out[wn] = {
            "mean_net_bp": r6(float(net.mean())),
            "nw_t": r6(nw_t(net)),
            "mean_net_stress_bp": r6(float(st.mean())),
        }
    return out


def power_realised(h1: Sequence[Trade], h2: Sequence[Trade]) -> dict[str, Any]:
    """Realised sd of the hold rate change and the MDE at t = 1.5 (compare section 4)."""
    out = {}
    for name, tr in (("h1", h1), ("h2", h2)):
        for wn in WINDOWS:
            x = arr(scored(tr, wn), lambda t: t.d_rate_bp)
            x = x[np.isfinite(x)]
            sd = float(x.std(ddof=1))
            out[f"{name}_{wn}"] = {
                "n": len(x),
                "sd_rate_change_bp": r6(sd),
                "mde_t1.5_at_w1_bp": r6(1.5 * sd / math.sqrt(len(x))),
            }
    return out


# ----------------------------------------------------------------------------------------------
# Causality self-checks
# ----------------------------------------------------------------------------------------------


def close(a: float, b: float) -> bool:
    """Equal to 1e-12 (NaN equals NaN)."""
    return (math.isnan(a) and math.isnan(b)) or math.isclose(a, b, abs_tol=1e-12)


def check_entry(w: World, e: Event, rule: Rule, t0: Trade, bad: list[str]) -> int:
    """G, S, b, e and w unchanged when everything after the entry session is corrupted.

    Returns the number of sessions between the last basis date and the entry session.
    """
    base = signals(w, e, w.mkt)
    cm = w.mkt.with_cut(e.ev.entry)
    alt = signals(w, e, cm)
    bad.extend(
        f"{e.ev.release} {k}"
        for k in ("g_bp", "s_bp", "m_entry", "m_pre")
        if not close(getattr(base, k), getattr(alt, k))
    )
    pairs = ((base.adj_entry, alt.adj_entry), (base.adj_pre, alt.adj_pre))
    bad.extend(
        f"{e.ev.release} {k}"
        for k in ("b", "e")
        for a1, a2 in pairs
        if not close(getattr(a1, k), getattr(a2, k))
    )
    if evaluate(rule, w, e, {}, cm).w != t0.w:
        bad.append(f"{e.ev.release} w")
    last = base.adj_entry.last_date
    if last is None or last >= e.ev.entry:
        bad.append(f"{e.ev.release} entry basis dates")
        return -1
    if base.adj_pre.last_date is None or base.adj_pre.last_date >= e.ev.pre:
        bad.append(f"{e.ev.release} pre basis dates")
    if e.ev.release > e.ev.statement:
        bad.append(f"{e.ev.release} dot after statement")
    return w.mkt.pos[e.ev.entry] - w.mkt.pos[last]


def check_decision(w: World, e: Event, rule: Rule, t0: Trade, bad: list[str]) -> bool:
    """g, b, e and w2 unchanged when everything after the decision session is corrupted."""
    d = e.ev.dot_decision
    if d is None:
        return False
    g, a, _ = h2_signal(w, e, w.mkt, d)
    cm = w.mkt.with_cut(d)
    g2, a2, _ = h2_signal(w, e, cm, d)
    if not (close(g, g2) and close(a.b, a2.b) and close(a.e, a2.e)):
        bad.append(f"{e.ev.release} g2")
    if evaluate(rule, w, e, {}, cm).w != t0.w:
        bad.append(f"{e.ev.release} w2")
    if a.last_date is None or a.last_date >= d:
        bad.append(f"{e.ev.release} D basis dates")
    return True


def check_exit(w: World, e: Event, rule: Rule, t0: Trade, bad: list[str]) -> bool:
    """The event's P&L is unchanged when everything after its exit session is corrupted."""
    if t0.end is None:
        return False
    t1 = evaluate(rule, w, e, {}, w.mkt.with_cut(t0.end))
    if not close(t0.net, t1.net):
        bad.append(f"{e.ev.release} {rule.cid} pnl")
    return True


def check_causality(
    w: World, h1_rule: Rule, h2_rule: Rule, h1: Sequence[Trade], h2: Sequence[Trade]
) -> dict[str, Any]:
    """Corrupt prices after each entry / decision / exit and show the outputs are unchanged."""
    bad: list[str] = []
    th1 = {t.release: t for t in h1}
    th2 = {t.release: t for t in h2}
    evs = [e for e in w.events if e.window in WINDOWS and e.contract is not None]
    lags = [check_entry(w, e, h1_rule, th1[e.ev.release], bad) for e in evs]
    n_dec = sum(check_decision(w, e, h2_rule, th2[e.ev.release], bad) for e in evs)
    n_pnl = sum(check_exit(w, e, h1_rule, th1[e.ev.release], bad) for e in evs)
    n_pnl += sum(check_exit(w, e, h2_rule, th2[e.ev.release], bad) for e in evs)
    if bad:
        msg = f"causality check failed: {bad}"
        raise AssertionError(msg)
    return {
        "h1_events_checked_signals_after_entry_corruption": len(evs),
        "h2_events_checked_signals_after_decision_corruption": n_dec,
        "pnl_checks_after_exit_corruption": n_pnl,
        "corruption": "every bar mark, settlement and EFFR dated after the cut x "
        f"U[1-{CORRUPT_AMPL}, 1+{CORRUPT_AMPL}]",
        "basis_and_effr_dates_strictly_before_mark_session": True,
        "min_sessions_between_last_basis_date_and_entry": min(lags),
        "dots_released_on_or_before_statement_session": True,
        "failures": bad,
    }


# ----------------------------------------------------------------------------------------------
# Rules, kill criteria, records
# ----------------------------------------------------------------------------------------------

H1_RULE = Rule(cid="SEP-1/H1/base", note="H1 as registered")
H2_RULE = Rule(cid="SEP-1/H2/dot1", kind="h2", note="H2 (DOT-1) as registered")
SECONDARIES = {
    "S1": Rule(
        cid="SEP-1/S1/current-year-zq", dot="y0", instrument="zq", note="ZQ Jan y0+1, m=r-e"
    ),
    "S2": Rule(cid="SEP-1/S2/hold20", exit_after=20, note="H1 exited 20 sessions after entry"),
    "S3": Rule(cid="SEP-1/S3/surprise", signal="surprise", note="w from S instead of G"),
    "S4": Rule(
        cid="SEP-1/S4/zt", instrument="zt", cost_id="desk-v1", note="ZT front, desk-v1 at 3k"
    ),
    "S5": Rule(cid="SEP-1/S5/dot1-t20", kind="h2", lag=20, note="H2 decided at T+20"),
    "S6": Rule(
        cid="SEP-1/S6/dot1-threshold15", kind="h2", threshold_bp=15, note="H2 only if |g|>15"
    ),
}
BENCH_H1 = {
    "reaction": Rule(
        cid="SEP-1/B/reaction",
        signal="reaction",
        weight="matched",
        note="(b) sign(Delta) x H1 mean |w|",
    ),
    "stale": Rule(
        cid="SEP-1/B/stale-dots", dot="stale", note="(c) H1 with the stale dot (own clip)"
    ),
    "short": Rule(cid="SEP-1/B/standing-short", signal="short", weight="unit", note="(d) w=+1"),
}
BENCH_H2 = {
    "trend": Rule(
        cid="SEP-1/B/trend6w",
        kind="h2",
        signal="trend",
        weight="matched",
        note="(b) H2 six-week trend x H2 mean |w2|",
    ),
}
DIAG = {
    "stale_matched": Rule(
        cid="SEP-1/D/stale-dots-matched",
        dot="stale",
        weight="matched",
        note="(c) scaled to H1 mean |w|",
    ),
    "short_matched": Rule(
        cid="SEP-1/D/standing-short-matched",
        signal="short",
        weight="matched",
        note="(d) at H1 mean |w|",
    ),
    "short_h2": Rule(
        cid="SEP-1/D/standing-short-dot1",
        kind="h2",
        signal="short",
        weight="matched",
        note="(d) D->exit at H2 mean |w2|",
    ),
    "h1_no-basis": Rule(cid="SEP-1/D/no-basis", adj="none", note="m = r"),
    "h1_basis-only": Rule(cid="SEP-1/D/basis-only", adj="basis", note="m = r - b"),
    "h1_effr-only": Rule(cid="SEP-1/D/effr-only", adj="effr", note="m = r - e"),
    "h2_no-basis": Rule(cid="SEP-1/D/no-basis-dot1", kind="h2", adj="none", note="m = r"),
    "h2_basis-only": Rule(cid="SEP-1/D/basis-only-dot1", kind="h2", adj="basis", note="m = r - b"),
    "h2_effr-only": Rule(cid="SEP-1/D/effr-only-dot1", kind="h2", adj="effr", note="m = r - e"),
    "h1_settle": Rule(cid="SEP-1/D/settlement-marks", marks="settle", note="settlement-only marks"),
    "h2_settle": Rule(
        cid="SEP-1/D/settlement-marks-dot1", kind="h2", marks="settle", note="settlement-only marks"
    ),
    "hold40": Rule(
        cid="SEP-1/D/hold40",
        exit_after=40,
        note="H1 exited 40 sessions after entry (capped at exit)",
    ),
    "dot1-t40": Rule(cid="SEP-1/D/dot1-t40", kind="h2", lag=40, note="H2 decided at T+40"),
}


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial_rows(
    cid: str,
    trades: Sequence[Trade],
    *,
    cost_id: str,
    code: str,
    note: str,
    windows: Sequence[str] = WINDOWS,
) -> list[dict[str, Any]]:
    """trials.jsonl rows of one candidate."""
    rows = []
    for wn in windows:
        ts = scored(trades, wn)
        status = "ok" if len(ts) >= 3 else "failed"
        st = core_stats(ts) if ts else {}
        for metric, key, unit in (
            ("net_bp_per_event", "mean_net_bp", "bp_x_units"),
            ("gross_bp_per_event", "mean_gross_bp", "bp_x_units"),
            ("nw_t", "nw_t", "t"),
            ("net_bp_per_unit", "net_bp_per_unit", "bp_per_unit"),
        ):
            rows.append(
                {
                    "candidate_id": cid,
                    "run_id": RUN_ID,
                    "sample": wn,
                    "metric": metric,
                    "value": st.get(key),
                    "unit": unit,
                    "n_obs": len(ts),
                    "cost_id": cost_id,
                    "code": code,
                    "status": status,
                    "note": note,
                }
            )
    return rows


def sharpe(ts: Sequence[Trade]) -> float:
    """Per-event Sharpe of net."""
    x = arr(ts, lambda t: t.net)
    sd = float(x.std(ddof=1)) if len(x) > 1 else math.nan
    return float(x.mean() / sd) if sd > 0 else math.nan


def kill_criteria(res: dict[str, Any]) -> dict[str, Any]:
    """Section 7 verdicts for H1 and H2 separately."""
    h1d, h1v = res["H1"]["development"], res["H1"]["validation"]
    h2d, h2v = res["H2"]["development"], res["H2"]["validation"]
    m1, t1 = h1d["per_event"]["mean_net_bp"], h1d["per_event"]["nw_t"]
    bmk = res["benchmarks_h1"]["reaction"]["development"]["per_event"]["mean_net_bp"]
    cap_c = res["benchmarks_h1"]["H1_minus_stale_dots"]["development"]
    regs = h1d["by_regime"]
    k: dict[str, dict[str, Any]] = {
        "H1": {
            "k1_dev_mean_net_gt_0_and_nw_t_ge_1.5": {
                "mean_net_bp": m1,
                "nw_t": t1,
                "pass": m1 > 0 and t1 >= 1.5,
            },
            "k2_dev_beats_reaction_benchmark_b": {"h1": m1, "b": bmk, "pass": m1 > bmk},
            "k3_val_mean_net_gt_0": {
                "mean_net_bp": h1v["per_event"]["mean_net_bp"],
                "pass": h1v["per_event"]["mean_net_bp"] > 0,
            },
            "k4_caps": {
                "beats_stale_dots_c_common_events": {
                    "diff_bp": cap_c["diff_mean_bp"],
                    "ok": cap_c["diff_mean_bp"] > 0,
                },
                "regime_2012-01..2015-06_gt_0": {
                    "mean": regs["dev_2012-01..2015-06"]["mean_net_bp"],
                    "ok": regs["dev_2012-01..2015-06"]["mean_net_bp"] > 0,
                },
                "regime_2015-09..2018-12_gt_0": {
                    "mean": regs["dev_2015-09..2018-12"]["mean_net_bp"],
                    "ok": regs["dev_2015-09..2018-12"]["mean_net_bp"] > 0,
                },
                "without_best_gt_0": {
                    "mean": h1d["concentration"]["mean_without_best"],
                    "ok": h1d["concentration"]["mean_without_best"] > 0,
                },
                "tick1.5_gt_0": {
                    "mean": h1d["per_event"]["mean_net_stress_tick1.5_bp"],
                    "ok": h1d["per_event"]["mean_net_stress_tick1.5_bp"] > 0,
                },
            },
        },
        "H2": {
            "k1_dev_mean_net_gt_0_and_nw_t_ge_1.5": {
                "mean_net_bp": h2d["per_event"]["mean_net_bp"],
                "nw_t": h2d["per_event"]["nw_t"],
                "pass": h2d["per_event"]["mean_net_bp"] > 0 and h2d["per_event"]["nw_t"] >= 1.5,
            },
            "k2_dev_beats_six_week_trend_b": {
                "h2": h2d["per_event"]["mean_net_bp"],
                "b": res["benchmarks_h2"]["trend"]["development"]["per_event"]["mean_net_bp"],
                "pass": h2d["per_event"]["mean_net_bp"]
                > res["benchmarks_h2"]["trend"]["development"]["per_event"]["mean_net_bp"],
            },
            "k3_val_mean_net_gt_0": {
                "mean_net_bp": h2v["per_event"]["mean_net_bp"],
                "pass": h2v["per_event"]["mean_net_bp"] > 0,
            },
            "k4_caps": {
                "without_best_gt_0": {
                    "mean": h2d["concentration"]["mean_without_best"],
                    "ok": h2d["concentration"]["mean_without_best"] > 0,
                },
                "tick1.5_gt_0": {
                    "mean": h2d["per_event"]["mean_net_stress_tick1.5_bp"],
                    "ok": h2d["per_event"]["mean_net_stress_tick1.5_bp"] > 0,
                },
            },
        },
    }
    for h in ("H1", "H2"):
        kk = k[h]
        hard = all(v["pass"] for key, v in kk.items() if key.startswith(("k1", "k2", "k3")))
        caps = all(v["ok"] for v in kk["k4_caps"].values())
        failed = [
            key for key, v in kk.items() if key.startswith(("k1", "k2", "k3")) and not v["pass"]
        ]
        kk["verdict"] = (
            "reject" if not hard else ("research-pass (L1 -> L2)" if caps else "watch (capped)")
        )
        kk["failed"] = failed
    return k


def events_frame(
    w: World, sig: dict[dt.date, Signals], h1: Sequence[Trade], h2: Sequence[Trade]
) -> pd.DataFrame:
    """One row per release: sessions, contract, dots, G, S, R, Delta, b, e, w, w2, marks, P&L."""
    t1 = {t.release: t for t in h1}
    t2 = {t.release: t for t in h2}
    rows = []
    for e in w.events:
        s = sig.get(e.ev.release)
        a, b = t1[e.ev.release], t2[e.ev.release]
        d = e.ev.dot_decision
        ad = w.mkt.adjust(e.contract.root, d) if d is not None and e.contract is not None else None
        rows.append(
            {
                "release": e.ev.release,
                "window": e.window,
                "statement": e.ev.statement,
                "pre": e.ev.pre,
                "entry": e.ev.entry,
                "decision_D": d,
                "exit": e.ev.exit,
                "exit_used": a.end,
                "hold_sessions": e.hold,
                "contract": e.contract.label if e.contract else "",
                "root": e.contract.root if e.contract else "",
                "resolved_by": e.contract.resolved_by if e.contract else "",
                "tick": e.contract.tick if e.contract else math.nan,
                "dot_next_year_pct": e.dot,
                "stale_dot_pct": e.stale,
                "G_bp": s.g_bp if s else math.nan,
                "S_bp": s.s_bp if s else math.nan,
                "R_bp": s.r_bp if s else math.nan,
                "Delta_bp": s.delta_bp if s else math.nan,
                "b_entry_bp": 100 * s.adj_entry.b if s else math.nan,
                "e_entry_bp": 100 * s.adj_entry.e if s else math.nan,
                "basis_dates_entry": s.adj_entry.n_dates if s else 0,
                "b_pre_bp": 100 * s.adj_pre.b if s else math.nan,
                "e_pre_bp": 100 * s.adj_pre.e if s else math.nan,
                "b_D_bp": 100 * ad.b if ad else math.nan,
                "e_D_bp": 100 * ad.e if ad else math.nan,
                "g2_bp": b.signal_bp,
                "w": a.w,
                "w2": b.w,
                "src_pre": s.src_pre if s else "",
                "src_entry": a.start_src,
                "src_D": b.start_src,
                "src_exit": a.end_src,
                "h1_outcome": a.outcome if not a.reason else f"{a.outcome}: {a.reason}",
                "h1_rate_change_bp": a.d_rate_bp,
                "h1_gross_bp": a.gross,
                "h1_cost_bp": a.cost,
                "h1_net_bp": a.net,
                "h2_outcome": b.outcome if not b.reason else f"{b.outcome}: {b.reason}",
                "h2_rate_change_bp": b.d_rate_bp,
                "h2_gross_bp": b.gross,
                "h2_cost_bp": b.cost,
                "h2_net_bp": b.net,
            }
        )
    df = pd.DataFrame(rows)
    num = df.select_dtypes("number").columns
    df[num] = df[num].round(4)
    return df


def jsonable(x: Any) -> Any:
    """Make dates and numpy scalars JSON-friendly."""
    match x:
        case dict():
            out: Any = {str(k): jsonable(v) for k, v in x.items()}
        case list() | tuple():
            out = [jsonable(v) for v in x]
        case dt.date():
            out = x.isoformat()
        case np.bool_():
            out = bool(x)
        case np.integer():
            out = int(x)
        case float() | np.floating():
            out = r6(float(x))
        case _:
            out = x
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Runs:
    """Trades of every evaluated rule."""

    h1: list[Trade]
    h2: list[Trade]
    b1: dict[str, list[Trade]]
    b2: dict[str, list[Trade]]
    dg: dict[str, list[Trade]]
    sec: dict[str, list[Trade]]
    cyc: list[Trade]
    scale: dict[str, float]


def run_everything(w: World) -> Runs:
    """H1, H2, benchmarks (exposure-matched), diagnostics and secondaries."""
    h1 = run_rule(H1_RULE, w)
    h2 = run_rule(H2_RULE, w)
    wb1, wb2 = mean_abs_w(h1), mean_abs_w(h2)
    b1 = {k: run_rule(r, w, wb1) for k, r in BENCH_H1.items()}
    b2 = {k: run_rule(r, w, wb2) for k, r in BENCH_H2.items()}
    scale = {}
    for wn in WINDOWS:
        common = {t.release for t in scored(b1["stale"], wn)}
        ms = np.mean([abs(t.w) for t in scored(b1["stale"], wn)])
        mh = np.mean([abs(t.w) for t in scored(h1, wn) if t.release in common])
        scale[f"scale_{wn}"] = float(mh / ms) if ms > 0 else 0.0
    dg = {k: run_rule(r, w, {**wb1, **scale} if r.kind == "h1" else wb2) for k, r in DIAG.items()}
    return Runs(
        h1=h1,
        h2=h2,
        b1=b1,
        b2=b2,
        dg=dg,
        sec={k: run_rule(r, w) for k, r in SECONDARIES.items()},
        cyc=cycle_book(w, h1, h2),
        scale=scale,
    )


def per_window(f: Callable[[str], Any]) -> dict[str, Any]:
    """``{window: f(window)}`` for development and validation."""
    return {wn: f(wn) for wn in WINDOWS}


def benchmark_results(x: Runs) -> dict[str, Any]:
    """Benchmarks (a)-(d) for H1 and (b), (d) for H2, with rule-minus-benchmark contrasts."""
    h1, h2, b1, dg = x.h1, x.h2, x.b1, x.dg
    out_h1 = {
        "matched_mean_abs_w": mean_abs_w(h1),
        "reaction": per_window(lambda wn: compact_stats(b1["reaction"], wn)),
        "H1_minus_reaction": per_window(lambda wn: contrast(h1, b1["reaction"], wn)),
        "stale_dots": per_window(lambda wn: compact_stats(b1["stale"], wn)),
        "H1_minus_stale_dots": per_window(lambda wn: contrast(h1, b1["stale"], wn)),
        "stale_dots_matched": per_window(lambda wn: compact_stats(dg["stale_matched"], wn)),
        "H1_minus_stale_dots_matched": per_window(lambda wn: contrast(h1, dg["stale_matched"], wn)),
        "stale_dots_matched_scale": x.scale,
        "standing_short_w1": per_window(lambda wn: compact_stats(b1["short"], wn)),
        "standing_short_matched": per_window(lambda wn: compact_stats(dg["short_matched"], wn)),
        "H1_minus_standing_short_matched": per_window(
            lambda wn: contrast(h1, dg["short_matched"], wn)
        ),
        "zero": "0 by construction",
        "regime_split_b_c": {
            name: group_stats(scored(tr, "development"), lambda t: regime_of(t.release))
            for name, tr in (
                ("reaction", b1["reaction"]),
                ("stale_dots", b1["stale"]),
                ("standing_short_w1", b1["short"]),
            )
        },
    }
    out_h2 = {
        "matched_mean_abs_w2": mean_abs_w(h2),
        "trend": per_window(lambda wn: compact_stats(x.b2["trend"], wn)),
        "H2_minus_trend": per_window(lambda wn: contrast(h2, x.b2["trend"], wn)),
        "standing_short_matched": per_window(lambda wn: compact_stats(dg["short_h2"], wn)),
        "H2_minus_standing_short_matched": per_window(lambda wn: contrast(h2, dg["short_h2"], wn)),
    }
    return {"benchmarks_h1": out_h1, "benchmarks_h2": out_h2}


def secondary_results(sec: dict[str, list[Trade]]) -> dict[str, Any]:
    """S1-S6 on development, one-sided p from the NW t, Holm over the six."""
    pv: dict[str, float] = {}
    sres: dict[str, Any] = {}
    for k, tr in sec.items():
        ts = scored(tr, "development")
        st = full_stats(tr, "development")
        pv[k] = one_sided_p(st["per_event"]["nw_t"], len(ts))
        st["per_event"]["one_sided_p_nw"] = r6(pv[k])
        st["validation_reported_not_tested"] = compact_stats(tr, "validation")["per_event"]
        sres[k] = {"candidate_id": SECONDARIES[k].cid, "cost_id": SECONDARIES[k].cost_id, **st}
    for k, p in holm(pv).items():
        sres[k]["holm_p"] = r6(p)
        sres[k]["holm_reject_at_0.05"] = p < 0.05
    sres["S4"]["tick_v1_stress"] = per_window(
        lambda wn: core_stats(scored(sec["S4"], wn)).get("mean_net_stress_tick1.5_bp")
    )
    sres["S4"]["note"] = (
        "desk-v1 at USD 3k DV01 per order x |w| (entry, exit, two per roll); the per-event "
        "'stress' figures of S4 are tick-v1 (one ZT tick + USD 2.50 per contract per round trip)."
    )
    return sres


def per_event_by_window(trades: Sequence[Trade]) -> dict[str, Any]:
    """Per-event statistics of a rule in each window."""
    return {wn: compact_stats(trades, wn)["per_event"] for wn in WINDOWS}


def diagnostic_results(w: World, x: Runs, sig: dict[dt.date, Signals]) -> dict[str, Any]:
    """Diagnostics 1-9, the 0.005-tick sensitivity and realised power."""
    var = {k: v for k, v in x.dg.items() if k.startswith(("h1_", "h2_"))}
    return {
        "d1_d2_regressions": diag_regressions(w, x.h1, sig),
        "d3_hold_split": diag_split(x.h1, x.h2),
        "d4_cycle_book": per_window(lambda wn: full_stats(x.cyc, wn)),
        "d6_basis_sensitivity": {
            "results": {k: per_event_by_window(v) for k, v in var.items() if "settle" not in k},
            "sign_changes": diag_sign_changes(w, x.h1, x.h2, var),
        },
        "d7_marks": {
            "settlement_only": {
                k: per_event_by_window(x.dg[k]) for k in ("h1_settle", "h2_settle")
            },
            "mdp2_event_marks_vs_settlement": diag_mdp2(w),
        },
        "d8_hold_lengths": {k: per_event_by_window(x.dg[k]) for k in ("hold40", "dot1-t40")},
        "d9_portfolio_fit": diag_portfolio(w, {"H1": x.h1, "H2": x.h2}),
        "tick_0.005_sensitivity": {"H1": tick_sensitivity(x.h1), "H2": tick_sensitivity(x.h2)},
        "power_realised": power_realised(x.h1, x.h2),
    }


def candidates(x: Runs) -> list[tuple[str, list[Trade], str, str]]:
    """Every evaluated candidate: id, trades, cost ID, note."""
    out: list[tuple[str, list[Trade], str, str]] = [
        (H1_RULE.cid, x.h1, "tick-v1", H1_RULE.note),
        (H2_RULE.cid, x.h2, "tick-v1", H2_RULE.note),
    ]
    out += [(r.cid, x.sec[k], r.cost_id, r.note) for k, r in SECONDARIES.items()]
    out += [(r.cid, x.b1[k], r.cost_id, r.note) for k, r in BENCH_H1.items()]
    out += [(r.cid, x.b2[k], r.cost_id, r.note) for k, r in BENCH_H2.items()]
    out += [(r.cid, x.dg[k], r.cost_id, r.note) for k, r in DIAG.items()]
    out.append(("SEP-1/D/cycle-book", x.cyc, "tick-v1", "H1 + H2 netted in one contract"))
    return out


def main() -> None:
    """Run the study and write results.json, events.csv and trials.jsonl."""
    code = code_hash()
    w, side = build_world()
    x = run_everything(w)
    sig = event_signals(w)
    res: dict[str, Any] = {
        "study": "SEP-1 (H1) / DOT-1 (H2)",
        "researcher": "claude",
        "run_id": RUN_ID,
        "code_sha256": code,
        "units": "bp of rate x units per event; 1 unit = USD 3k DV01; w > 0 = short futures",
        "decision_cost": "tick-v1 (tick of the entry definition + USD 2.50/contract round trip)",
        "stress_cost": "tick-1.5",
        "data": side,
        "H1": per_window(lambda wn: full_stats(x.h1, wn)),
        "H2": per_window(lambda wn: full_stats(x.h2, wn)),
        **benchmark_results(x),
        "secondaries": secondary_results(x.sec),
        "diagnostics": diagnostic_results(w, x, sig),
    }
    allc = candidates(x)
    rows: list[dict[str, Any]] = []
    for cid, tr, cost_id, note in allc:
        wins = ("development",) if cid.startswith("SEP-1/S") else WINDOWS
        rows += trial_rows(cid, tr, cost_id=cost_id, code=code, note=note, windows=wins)
    srs = [sharpe(scored(tr, "development")) for _, tr, _, _ in allc]
    res["deflated_sharpe"] = {
        f"{h}_development": deflated_sharpe(arr(scored(tr, "development"), lambda t: t.net), srs)
        for h, tr in (("H1", x.h1), ("H2", x.h2))
    }
    res["n_variants_evaluated"] = len(allc)
    res["causality"] = check_causality(w, H1_RULE, H2_RULE, x.h1, x.h2)
    res["exclusion_table"] = {
        name: {wn: outcome_table(tr, wn) for wn in (*WINDOWS, "buffer")}
        for name, tr in (("H1", x.h1), ("H2", x.h2))
    }
    res["kill_criteria"] = kill_criteria(res)
    (OUT / "results.json").write_text(json.dumps(jsonable(res), indent=1) + "\n")
    events_frame(w, sig, x.h1, x.h2).to_csv(OUT / "events.csv", index=False)
    with (OUT / "trials.jsonl").open("w") as f:
        f.writelines(json.dumps(jsonable(r)) + "\n" for r in rows)


if __name__ == "__main__":
    main()
