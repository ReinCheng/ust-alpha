"""ETFWF-1 build B (Claude, run ``claude-r1-20261210``): CLOCKWF-1 machine on Treasury ETF flows.

Binding text: card ETFWF-1 of ``research/signals/L0/batch_2026-12-10_b54_etfecb.md``. The marks,
instruments, per-event leg statistics, training statistic, sizing, netting ledger, desk-v1 / tick-v1
costs, OPS-1 footprint and the CLOCKWF-1 comparison book come from the frozen CLOCKWF-1 machine
(``../b42_recon/clockwf1_frozen.py``, pinned by sha256). The ETF flow series, the six flow clocks,
the windows V1-V3, the walk-forward loop over the 216 cells, the interval merge that averages
overlapping events, the circular-shift placebo and the report rows are built here. From the repo
root::

    uv run --locked python research/signals/L0/claude/b54b/run_b54b.py

Nothing dated 2025-01-01 or later is read: the ETF table is filtered inside the parquet scan and
``guard`` raises on a later row; the frozen loaders stop at 2024-12-31. Writes ``results.json`` and
``trials.jsonl`` (aggregates only: no ETF value, no price level, no trade ledger, no cost level).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.screen.verdict import newey_west_t

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def code_hash(path: Path) -> str:
    """sha256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


F: Final = _load_module("clockwf1_frozen_for_b54b", FROZEN_PATH)

CARD: Final = "ETFWF-1"
BUILD: Final = "b54b"
CANDIDATE: Final = f"{CARD}/H1/{BUILD}"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1+tick-v1"
OUT_RESULTS: Final = "results.json"
OUT_TRIALS: Final = "trials.jsonl"
ETF_PATH: Final = DATA_DIR / "derived" / "etf_shares" / "v1" / "etf_shares.parquet"
SEAL: Final = date(2025, 1, 1)  # first unreadable date
SEAL_END: Final = date(2024, 12, 31)
YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
    "2019-2022": tuple(range(2019, 2023)),
    "2023-2024": (2023, 2024),
}
DECISION: Final = "2019-2024"
DEVELOPMENT: Final = "2013-2018"
T_MIN: Final = F.T_MIN
MIN_TRAIN: Final = F.MIN_TRAIN
LAG: Final = F.PRIMARY_LAG
N_PLACEBO: Final = 200
MIN_SHIFT: Final = 250
SEED: Final = 20261210
PASS_SHARPE: Final = 0.7
PASS_T: Final = 2.0
PASS_YEARS: Final = 4
PASS_PLACEBO_PCT: Final = 95.0
PASS_CORR: Final = 0.3
PASS_GROSS_RT: Final = 3.0
CLOCKWF1_SHARPE: Final = 1.0405
DAY: Final = F.DAY
MARK_MIN: Final = F.MARK_MIN
BASES: Final = F.BASES
INSTRUMENTS: Final = tuple(F.INSTRUMENTS)

# Card: fixed approximate effective durations (years), never fitted. TIP excluded.
DURATION: Final[dict[str, float]] = {
    "TLT": 17.0,
    "TLH": 11.5,
    "SPTL": 16.0,
    "TBT": -34.0,
    "IEF": 7.5,
    "IEI": 4.5,
    "GOVT": 6.0,
    "SPTI": 5.0,
    "SHY": 1.9,
    "SPTS": 1.9,
    "SHV": 0.3,
    "SGOV": 0.1,
}
SEGMENTS: Final[dict[str, tuple[str, ...]]] = {
    "LONG": ("TLT", "TLH", "SPTL", "TBT"),
    "MID": ("IEF", "IEI", "GOVT", "SPTI"),
    "SHORT": ("SHY", "SPTS", "SHV", "SGOV"),
}
ISHARES: Final = frozenset({"TLT", "TLH", "IEF", "IEI", "GOVT", "SHY", "SHV", "SGOV"})
CLOCKS: Final = tuple(f"{side}_{seg}" for seg in SEGMENTS for side in ("IN", "OUT"))
WINDOWS: Final[dict[str, int]] = {"V1": 1, "V2": 3, "V3": 5}
Z_WINDOW: Final = 250
JOIN_OBS: Final = 250
THRESHOLD: Final = 1.5
R2_THRESHOLDS: Final = (1.0, 2.0)
R1_LOOKBACK: Final = 5

RULINGS: Final = (
    "1 Shares and NAV: shares = shares_out_split_adj; NAV is put on the same split basis as "
    "nav / split_factor_to_current. The table's SPDR NAV is unadjusted (it halves on the SPTL "
    "2017-10-16 and SPTI 2019-09-23 2-for-1 splits), so the literal product would double every "
    "pre-split SPDR flow; for every other fund the factor is 1 and nothing changes.",
    "2 nav_t-1 = the fund's latest non-null NAV on a row dated before t (previous row, forward "
    "filled within the fund). The flow of a fund's first share observation is undefined (not "
    "counted).",
    "3 Missing shares (null, including qa_flag-nulled values): the fund has no flow on that "
    "date (0 in F) and its next non-null row's difference spans the gap. A segment's dated "
    "observations are the dates on which at least one of its funds has a non-null share count "
    "(a date where all are null, e.g. 2024-03-29, is not an observation); weekend and "
    "non-common-calendar rows that carry a share count are kept as dated observations.",
    "4 Joining ('SPDR, GOVT and SGOV join when they have 250 observations'): a fund's flow "
    "enters F only from its 251st share observation (250 earlier non-null share counts), for "
    "every fund, so inception seeding never enters F.",
    "5 z_t = F_t / sd(ddof 1) of the segment's previous 250 observations (t-250..t-1); "
    "undefined before 250 earlier observations or when that sd is 0. IN fires at z >= 1.5, "
    "OUT at z <= -1.5 (6 clocks: IN/OUT x LONG, MID, SHORT).",
    "6 Event day D = the first master session (the frozen calendar: days with a ZN 15:00 "
    "mark) strictly after date t. Several dates of one clock that map to the same D give one "
    "event (as the frozen clock_from_dates). A D outside the loaded sessions is dropped.",
    "7 Windows from 15:00 marks: V1 D..D+1, V2 D..D+3, V3 D..D+5 master sessions (frozen "
    "KIND_MM spans and leg_stats: gross, standalone entry + exit + roll cost, validity). 6 "
    "clocks x 3 windows x 12 frozen instruments = 216 cells.",
    "8 Training (card: 'CLOCKWF-1 unchanged'): frozen train_screen on the per-event net "
    "(direction = sign of the training mean gross), Newey-West t with the automatic lag, "
    ">= 30 events, t >= 2.5, net mean > 0 in both halves; training events are the valid "
    "events whose exit session is before 1 January Y; per clock the eligible cell with the "
    "highest t is held (ties: first in V1-V3 x instrument order). RULEWF-1 P's daily-P&L "
    "training t is not adopted (the card names the CLOCKWF-1 machine).",
    "9 Averaging (card: 'overlapping events in one cell are averaged, as RULEWF-1'): every "
    "event of a held cell has the same sign, so the averaged position is one unit (x weight) "
    "while any event is open; the cell's traded events are merged into intervals (an event "
    "entering at or before the open interval's exit extends it) and passed to the frozen "
    "book_legs / ledger (netting of same-contract same-minute orders, desk-v1 per Treasury "
    "leg at USD 3k DV01, tick-v1 for the pack, rolls). Sizing = frozen size_year with "
    "concurrency 1 (as RULEWF-1 P ruling 8): equal risk, one scale a year, at most one unit.",
    "10 A year-Y cell trades the valid events whose entry session is in Y; Treasury events "
    "overlapping the OPS-1 buyback footprint (from 2024-05-01) are not traded (frozen ruling "
    "9); an event whose exit is after the last loaded session (2024-12-31) is not traded.",
    "11 Book statistics (frozen conventions): daily net on every master session (flat = 0), "
    "Sharpe = mean / sd x sqrt(252), NW t of the daily net at lag 10 (automatic lag "
    "reported), a year is positive when its summed net > 0.",
    "12 Placebo: 200 runs (seed 20261210 + k); in each, every segment's z series (all its "
    "defined observations up to 2024-12-31) is shifted circularly by its own offset drawn "
    "uniformly from [250, L - 250] observations (LONG, MID, SHORT drawn in that order), so "
    "IN and OUT of one segment move together; thresholds and machine unchanged. Percentile = "
    "share of placebo Sharpes below the real one (ties half); the gate is percentile > 95 "
    "(frozen convention), the p95 Sharpe is reported.",
    "13 CLOCKWF-1 book: the frozen machine (sha256 pinned), primary lag, full book, its own "
    "test years 2013-2024, cut to 2019-2024 (reproduces Sharpe 1.0405). Correlation = Pearson "
    "of the daily nets over the 2019-2024 master sessions; the equal-risk sum divides each "
    "daily net by its own 2019-2024 sd. Correlation on days both books are active reported.",
    "14 Gross / round trip: over the held cells' traded events of 2019-2024, sum of direction x "
    "gross per unit over the sum of standalone round-trip costs per unit (frozen leg cost: "
    "entry + exit + roll), unweighted. Pack events use tick-v1 (desk-v1 does not cover SR3/ED); "
    "the Treasury-only ratio and the netted book's gross / cost ratio are reported. No cost "
    "level is written.",
    "15 R1 (no gate): prior 5-session return = long return of ZN / ZB (bp per USD 3k DV01 unit, "
    "frozen marks) from mark s-5 to mark s, s = the last master session on or before t; dates "
    "with a missing mark or unknown return in that span are skipped; Pearson correlation of "
    "F_t and of z_t with it, per segment, on dates t in each period (2010-06-08..2018 as "
    "'2010-2018').",
    "16 R2 (no gate): the same machine with thresholds 1.0 and 2.0 (no placebo). R3 (no gate): "
    "iShares funds only (LONG TLT, TLH; MID IEF, IEI, GOVT; SHORT SHY, SHV, SGOV) at 1.5 (no "
    "placebo).",
    "17 Trials: 2013-2018 = development; the 2019-2024 decision statistics are written under "
    "sample 'validation' with the window in the metric note; 2019-2022 (validation) and "
    "2023-2024 (recent) sub-period rows are added. Report rows use candidate ids "
    "ETFWF-1/R1/b54b, ETFWF-1/R2/b54b (threshold in the metric name), ETFWF-1/R3/b54b.",
    "18 Seal: the ETF table is read with date <= 2024-12-31 inside the parquet scan, the "
    "frozen loaders stop at 2024-12-31, guard() raises on a later row, and the latest date "
    "of every source is recorded. No post-pass read is implemented in this build.",
)

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """An input row is dated after the run's last readable date."""


def guard(name: str, days: Iterable[Any], end: date = SEAL_END) -> None:
    """Raise ``SealError`` on any date after ``end``; record the latest date seen per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        msg = f"{name}: no dated rows"
        raise ValueError(msg)
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} is after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


# ------------------------------------------------------------------ flows (pure)


def load_etf(end: date = SEAL_END) -> pd.DataFrame:
    """ETF rows of the card's 12 funds dated <= ``end`` (filtered inside the scan)."""
    df = pd.read_parquet(
        ETF_PATH,
        columns=["date", "ticker", "nav", "split_factor_to_current", "shares_out_split_adj"],
        filters=[("date", "<=", end), ("ticker", "in", sorted(DURATION))],
    )
    df = df.assign(date=pd.to_datetime(df["date"]).dt.date, ticker=df["ticker"].astype(str))
    guard("etf_shares", df["date"], end)
    if df.duplicated(["ticker", "date"]).any():
        msg = "duplicate (ticker, date) rows in the ETF table"
        raise ValueError(msg)
    missing = set(DURATION) - set(df["ticker"])
    if missing:
        msg = f"ETF table lacks {sorted(missing)}"
        raise ValueError(msg)
    return df.sort_values(["ticker", "date"], kind="stable").reset_index(drop=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class FundFlow:
    """One fund's flows on its non-null share dates (ascending)."""

    ticker: str
    days: tuple[date, ...]
    flow: FloatArray  # USD per bp; NaN on the first observation
    n_prior: IntArray  # earlier non-null share observations


def fund_flow(rows: pd.DataFrame, duration: float, ticker: str = "") -> FundFlow:
    """dDV01 = (S_t - S_prev) x NAV_t-1 x D x 1e-4 on the fund's non-null share rows (rulings 1-3).

    ``rows``: one fund's rows (date, nav, split_factor_to_current, shares_out_split_adj), any
    order. NAV_t-1 is the latest non-null split-adjusted NAV on a row dated before t.
    """
    g = rows.sort_values("date", kind="stable").reset_index(drop=True)
    nav_adj = g["nav"].astype(float) / g["split_factor_to_current"].astype(float)
    nav_prev = nav_adj.ffill().shift(1)
    shares = g["shares_out_split_adj"].astype(float)
    ok = shares.notna().to_numpy()
    s = shares.to_numpy()[ok]
    nv = nav_prev.to_numpy()[ok]
    flow = np.full(len(s), np.nan)
    if len(s) > 1:
        flow[1:] = (s[1:] - s[:-1]) * nv[1:] * duration * 1e-4
    return FundFlow(
        ticker=ticker,
        days=tuple(g["date"].to_numpy()[ok]),
        flow=flow,
        n_prior=np.arange(len(s), dtype=np.int64),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class SegmentFlow:
    """A segment's summed flow and trailing z on its dated observations (ascending)."""

    name: str
    days: tuple[date, ...]
    flow: FloatArray
    z: FloatArray


def trailing_z(f: FloatArray, window: int = Z_WINDOW) -> FloatArray:
    """z_j = f_j / sd(f_{j-window} .. f_{j-1}) (ddof 1); NaN before ``window`` earlier values."""
    out = np.full(len(f), np.nan)
    if len(f) > window:
        win = np.lib.stride_tricks.sliding_window_view(f[:-1], window)
        sd = win.std(axis=1, ddof=1)
        with np.errstate(invalid="ignore", divide="ignore"):
            out[window:] = np.where(sd > 0, f[window:] / np.where(sd > 0, sd, 1.0), np.nan)
    return out


def segment_flow(name: str, funds: Sequence[FundFlow], join_obs: int = JOIN_OBS) -> SegmentFlow:
    """F_t = sum of joined funds' flows on the union of their share dates; z_t (rulings 3-5)."""
    days = sorted({d for f in funds for d in f.days})
    pos = {d: i for i, d in enumerate(days)}
    total = np.zeros(len(days))
    for f in funds:
        use = (f.n_prior >= join_obs) & np.isfinite(f.flow)
        idx = np.array([pos[d] for d in f.days], dtype=np.int64)
        np.add.at(total, idx[use], f.flow[use])
    return SegmentFlow(name=name, days=tuple(days), flow=total, z=trailing_z(total))


def build_segments(
    etf: pd.DataFrame, tickers: Iterable[str] | None = None
) -> dict[str, SegmentFlow]:
    """The three segments' flows (optionally restricted to ``tickers``)."""
    keep = set(tickers) if tickers is not None else set(DURATION)
    flows = {
        tk: fund_flow(g, DURATION[tk], tk)
        for tk, g in etf.groupby("ticker", sort=True)
        if tk in keep
    }
    return {
        seg: segment_flow(seg, [flows[t] for t in funds if t in flows])
        for seg, funds in SEGMENTS.items()
    }


def event_sessions(days: Sequence[date], hits: BoolArray, master: Sequence[date]) -> IntArray:
    """Master index of the first session strictly after each hit date (unique, ascending)."""
    m = np.array(master, dtype=object)
    hit_days = [d for d, h in zip(days, hits.tolist(), strict=True) if h]
    idx = np.searchsorted(m, np.array(hit_days, dtype=object), side="right").astype(np.int64)
    return np.unique(idx[idx < len(m)])


def clock_events(
    segs: Mapping[str, SegmentFlow],
    master: Sequence[date],
    threshold: float = THRESHOLD,
    z_override: Mapping[str, FloatArray] | None = None,
) -> dict[str, IntArray]:
    """Event sessions D of the six clocks (IN: z >= thr; OUT: z <= -thr)."""
    out: dict[str, IntArray] = {}
    for seg, sf in segs.items():
        z = z_override[seg] if z_override is not None else sf.z
        with np.errstate(invalid="ignore"):
            up = np.isfinite(z) & (z >= threshold)
            dn = np.isfinite(z) & (z <= -threshold)
        out[f"IN_{seg}"] = event_sessions(sf.days, up, master)
        out[f"OUT_{seg}"] = event_sessions(sf.days, dn, master)
    return {c: out[c] for c in CLOCKS}


def shift_z(z: FloatArray, rng: np.random.Generator) -> FloatArray:
    """Circular shift of the defined part of ``z`` by an offset in [250, L - 250] (ruling 12)."""
    ok = np.flatnonzero(np.isfinite(z))
    span = len(ok)
    if span < 2 * MIN_SHIFT + 1:
        msg = f"z series too short to shift: {span}"
        raise ValueError(msg)
    off = int(rng.integers(MIN_SHIFT, span - MIN_SHIFT + 1))
    out = z.copy()
    out[ok] = np.roll(z[ok], off)
    return out


# ------------------------------------------------------------------ cells and the machine


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Frozen inputs used by the machine."""

    bases: Mapping[str, Any]
    year: IntArray
    n: int
    slots: Any
    footprints: Sequence[tuple[int, int]]


def window_spans(d: IntArray, k: int, n: int) -> Any:
    """Frozen ``Spans`` (KIND_MM) from mark D to mark D+k."""
    a, b = d.copy(), d + k
    return F.Spans(
        kind=F.KIND_MM,
        a=a,
        b=b,
        d=d.copy(),
        slot=np.full(len(d), -1, dtype=np.int64),
        ok=(a >= 0) & (b < n),
        entry_t=a * DAY + MARK_MIN,
        exit_t=b * DAY + MARK_MIN,
    )


def build_cells(events: Mapping[str, IntArray], mkt: Market) -> list[Any]:
    """Every (clock, window, instrument) cell as a frozen ``Cell`` (216 cells)."""
    cells: list[Any] = []
    for clock in CLOCKS:
        for w, k in WINDOWS.items():
            sp = window_spans(events[clock], k, mkt.n)
            per_base = {b: F.leg_stats(mkt.bases[b], sp) for b in BASES}
            for inst, legs in F.INSTRUMENTS.items():
                gross = np.zeros(len(sp.d))
                cost = np.zeros(len(sp.d))
                valid = sp.ok.copy()
                for b, f in legs:
                    g, c, v = per_base[b]
                    gross = gross + f * np.nan_to_num(g)
                    cost = cost + abs(f) * np.nan_to_num(c)
                    valid = valid & v
                cells.append(
                    F.Cell(
                        clock=clock,
                        window=w,
                        instrument=inst,
                        sp=sp,
                        gross=gross,
                        cost=cost,
                        valid=valid,
                    )
                )
    return cells


def select_year(cells: Sequence[Any], mkt: Market, year: int) -> list[Any]:
    """Cells held in test ``year``: frozen training statistic, best t per clock, frozen sizing."""
    best: dict[str, Any] = {}
    excl: dict[int, BoolArray] = {}
    for c in cells:
        if len(c.valid) == 0:
            continue
        exit_year = mkt.year[np.clip(c.sp.b, 0, mkt.n - 1)]
        train = c.valid & (exit_year < year)
        k = int(train.sum())
        if k < MIN_TRAIN:
            continue
        sign, t, sd, agree = F.train_screen(c.gross[train], c.cost[train], LAG)
        if not (math.isfinite(t) and t >= T_MIN and agree and sd > 0):
            continue
        prev = best.get(c.clock)
        if prev is not None and prev.t >= t:
            continue
        entry_year = mkt.year[np.clip(c.sp.a, 0, mkt.n - 1)]
        test = c.valid & (entry_year == year)
        if c.instrument != "PACK" and mkt.footprints:
            key = id(c.sp)
            if key not in excl:
                excl[key] = F.ops_excluded(c.sp, mkt.footprints)
            test = test & ~excl[key]
        best[c.clock] = F.Held(
            cell=c,
            year=year,
            sign=sign,
            t=t,
            n_train=k,
            sd=sd,
            conc=1,
            weight=math.nan,
            test=test,
        )
    return F.size_year([best[k] for k in CLOCKS if k in best])


def best_training_t(cells: Sequence[Any], mkt: Market, years: Sequence[int]) -> dict[str, Any]:
    """Diagnostic: per year and clock, the highest training t (>= 30 events) and its halves rule."""
    out: dict[str, Any] = {}
    for y in years:
        row: dict[str, Any] = {}
        for c in cells:
            exit_year = mkt.year[np.clip(c.sp.b, 0, mkt.n - 1)]
            train = c.valid & (exit_year < y)
            if int(train.sum()) < MIN_TRAIN:
                continue
            _, t, _, agree = F.train_screen(c.gross[train], c.cost[train], LAG)
            if not math.isfinite(t):
                continue
            prev = row.get(c.clock)
            if prev is None or t > prev["t"]:
                row[c.clock] = {"cell": c.key, "t": round(float(t), 3), "halves_ok": bool(agree)}
        out[str(y)] = row
    return out


def merge_intervals(a: IntArray, b: IntArray) -> tuple[IntArray, IntArray]:
    """Union of event intervals (entry mark a, exit mark b), input in any order.

    An entry at or before the open interval's exit extends that interval (ruling 9).
    """
    if len(a) == 0:
        return a, b
    o = np.lexsort((b, a))
    a, b = a[o], b[o]
    out_a = [int(a[0])]
    out_b = [int(b[0])]
    for x, y in zip(a[1:].tolist(), b[1:].tolist(), strict=True):
        if x <= out_b[-1]:
            out_b[-1] = max(out_b[-1], y)
        else:
            out_a.append(x)
            out_b.append(y)
    return np.array(out_a, dtype=np.int64), np.array(out_b, dtype=np.int64)


def averaged_held(h: Any) -> Any:
    """A held cell whose traded events are merged into one-unit intervals (frozen ``Held``)."""
    m = h.test
    ma, mb = merge_intervals(h.cell.sp.a[m], h.cell.sp.b[m])
    sp = F.Spans(
        kind=F.KIND_MM,
        a=ma,
        b=mb,
        d=ma.copy(),
        slot=np.full(len(ma), -1, dtype=np.int64),
        ok=np.ones(len(ma), dtype=bool),
        entry_t=ma * DAY + MARK_MIN,
        exit_t=mb * DAY + MARK_MIN,
    )
    k = len(ma)
    cell = replace(h.cell, sp=sp, gross=np.zeros(k), cost=np.zeros(k), valid=np.ones(k, dtype=bool))
    return replace(h, cell=cell, test=np.ones(k, dtype=bool))


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine:
    """One run: cells held per test year and the daily book."""

    held: dict[int, list[Any]]
    gross: FloatArray
    cost: FloatArray

    @property
    def net(self) -> FloatArray:
        """Daily net (bp per USD 3k DV01 unit)."""
        return self.gross - self.cost


def run_machine(events: Mapping[str, IntArray], mkt: Market, years: Sequence[int]) -> Machine:
    """Cells, walk-forward selection, sizes and the netted daily book (frozen ledger)."""
    cells = build_cells(events, mkt)
    held = {y: select_year(cells, mkt, y) for y in years}
    every = [averaged_held(h) for hs in held.values() for h in hs if h.test.any()]
    legs = F.book_legs(every)
    gross, cost = F.ledger([mkt.bases[b] for b in BASES], legs, mkt.n, mkt.slots)
    return Machine(held=held, gross=np.asarray(gross), cost=np.asarray(cost))


# ------------------------------------------------------------------ statistics


def fin(x: float | None, nd: int = 6) -> float | None:
    """Rounded finite float or None."""
    if x is None:
        return None
    return round(float(x), nd) if math.isfinite(float(x)) else None


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of a daily series (frozen convention; 0 when flat)."""
    return float(F.sharpe(x))


def period_stats(net: FloatArray, year: IntArray, years: Sequence[int]) -> dict[str, Any]:
    """Daily-ledger statistics of the sessions in ``years`` (frozen conventions)."""
    m = np.isin(year, list(years))
    x = net[m]
    by_year = {int(y): float(net[year == y].sum()) for y in years}
    flat = float(x.std()) == 0.0
    t10 = 0.0 if flat else float(newey_west_t(x, F.BOOK_NW_LAG))
    ta = 0.0 if flat else float(desk_cost.nw_t(x))
    return {
        "years": [int(y) for y in years],
        "sessions": int(m.sum()),
        "active_sessions": int((x != 0).sum()),
        "sharpe": fin(sharpe(x), 4),
        "nw_t_lag10": fin(t10, 4),
        "nw_t_auto": fin(ta, 4),
        "mean_daily_net_bp": fin(float(x.mean()), 5),
        "years_positive": int(sum(v > 0 for v in by_year.values())),
        "net_bp_by_year": {str(y): fin(v, 2) for y, v in by_year.items()},
        "sharpe_by_year": {str(y): fin(sharpe(net[year == y]), 3) for y in years},
    }


def book_stats(mach: Machine, year: IntArray) -> dict[str, Any]:
    """Period statistics of a machine's book."""
    return {p: period_stats(mach.net, year, ys) for p, ys in PERIODS.items()}


def pct_rank(values: FloatArray, x: float) -> float:
    """Share of ``values`` below ``x`` (ties half), in percent."""
    return float(100.0 * ((values < x).mean() + 0.5 * (values == x).mean()))


def held_summary(mach: Machine) -> dict[str, Any]:
    """Cells held per year and how often each cell, window and instrument was held."""
    per_year = {
        str(y): [
            {
                "cell": h.cell.key,
                "sign": int(h.sign),
                "train_t": round(float(h.t), 3),
                "train_events": int(h.n_train),
                "relative_weight": round(float(h.weight), 4),
                "test_events": int(h.test.sum()),
            }
            for h in hs
        ]
        for y, hs in mach.held.items()
    }
    every = [h for hs in mach.held.values() for h in hs]

    def top(xs: Iterable[str], k: int = 15) -> list[list[Any]]:
        return [[a, b] for a, b in Counter(xs).most_common(k)]

    out: dict[str, Any] = {
        "per_year": per_year,
        "n_cells_per_year": {y: len(v) for y, v in per_year.items()},
    }
    for p in (DEVELOPMENT, DECISION):
        sel = [h for h in every if h.year in PERIODS[p]]
        out[p] = {
            "cell_years": len(sel),
            "reversal_share": fin(sum(h.sign < 0 for h in sel) / len(sel), 3) if sel else None,
            "clocks": top((h.cell.clock for h in sel), 6),
            "windows": top((h.cell.window for h in sel), 3),
            "instruments": top((h.cell.instrument for h in sel), 12),
            "most_held_cells": top(f"{h.cell.key} ({h.sign:+d})" for h in sel),
        }
    return out


def gross_over_round_trip(mach: Machine, year: IntArray, years: Sequence[int]) -> dict[str, Any]:
    """Held events' summed directional gross over summed standalone round trips (ruling 14)."""
    g_all = c_all = g_tsy = c_tsy = 0.0
    n_all = n_tsy = 0
    for y in years:
        for h in mach.held.get(y, []):
            m = h.test
            g = float((h.sign * h.cell.gross[m]).sum())
            c = float(h.cell.cost[m].sum())
            g_all += g
            c_all += c
            n_all += int(m.sum())
            if h.cell.instrument != "PACK":
                g_tsy += g
                c_tsy += c
                n_tsy += int(m.sum())
    yr = np.isin(year, list(years))
    bg = float(mach.gross[yr].sum()) if yr.any() else math.nan
    bc = float(mach.cost[yr].sum()) if yr.any() else math.nan
    return {
        "events": n_all,
        "gross_over_round_trip": fin(g_all / c_all, 3) if c_all > 0 else None,
        "treasury_events": n_tsy,
        "treasury_gross_over_round_trip": fin(g_tsy / c_tsy, 3) if c_tsy > 0 else None,
        "netted_book_gross_over_cost": fin(bg / bc, 3) if bc > 0 else None,
    }


def corr_and_sum(a: FloatArray, b: FloatArray) -> dict[str, Any]:
    """Pearson correlation of two daily nets, on joint active days, and the equal-risk sum."""
    sa, sb = float(a.std(ddof=1)), float(b.std(ddof=1))
    corr = float(np.corrcoef(a, b)[0, 1]) if sa > 0 and sb > 0 else math.nan
    both = (a != 0) & (b != 0)
    cj = (
        float(np.corrcoef(a[both], b[both])[0, 1])
        if both.sum() > 2 and a[both].std() > 0 and b[both].std() > 0
        else math.nan
    )
    combo = (a / sa if sa > 0 else 0 * a) + (b / sb if sb > 0 else 0 * b)
    return {
        "daily_corr": fin(corr, 4),
        "joint_active_days": int(both.sum()),
        "corr_joint_active_days": fin(cj, 4),
        "equal_risk_sum_sharpe": fin(sharpe(combo), 4),
    }


# ------------------------------------------------------------------ report row R1


def prior_return(base: Any, s: IntArray, k: int = R1_LOOKBACK) -> FloatArray:
    """Long return from mark s-k to mark s (NaN if a mark is missing or a return unknown)."""
    out = np.full(len(s), np.nan)
    ok = s >= k
    i, j = s[ok] - k, s[ok]
    clean = (base.cum_nan[j] - base.cum_nan[i] == 0) & base.has_mark[i] & base.has_mark[j]
    vals = base.cum_r[j] - base.cum_r[i]
    out[np.flatnonzero(ok)] = np.where(clean, vals, np.nan)
    return out


def r1_rows(segs: Mapping[str, SegmentFlow], master: Sequence[date], bases: Any) -> dict[str, Any]:
    """Correlation of F_t (and z_t) with the prior 5-session ZN / ZB return, by period."""
    m = np.array(master, dtype=object)
    periods = {
        "2010-2018": (date(2010, 1, 1), date(2018, 12, 31)),
        "2019-2022": (date(2019, 1, 1), date(2022, 12, 31)),
        "2023-2024": (date(2023, 1, 1), date(2024, 12, 31)),
        "2019-2024": (date(2019, 1, 1), date(2024, 12, 31)),
    }
    out: dict[str, Any] = {}
    for seg, sf in segs.items():
        days = np.array(sf.days, dtype=object)
        s = np.searchsorted(m, days, side="right").astype(np.int64) - 1
        inside = s >= 0
        for root in ("ZN", "ZB"):
            r = np.full(len(days), np.nan)
            r[inside] = prior_return(bases[root], s[inside])
            row: dict[str, Any] = {}
            for p, (lo, hi) in periods.items():
                sel = np.array([lo <= d <= hi for d in sf.days]) & np.isfinite(r)
                fz = sel & np.isfinite(sf.z)
                row[p] = {
                    "n": int(sel.sum()),
                    "corr_F": fin(float(np.corrcoef(sf.flow[sel], r[sel])[0, 1]), 4)
                    if sel.sum() > 2
                    else None,
                    "corr_z": fin(float(np.corrcoef(sf.z[fz], r[fz])[0, 1]), 4)
                    if fz.sum() > 2
                    else None,
                }
            out[f"{seg}/{root}"] = row
    return out


# ------------------------------------------------------------------ loading and the run


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    """Frozen inputs, the ETF table and the market of one run."""

    inp: Any
    mkt: Market
    etf: pd.DataFrame


def load_all() -> Loaded:
    """Frozen inputs (marks, costs, OPS-1 footprint) through 2024-12-31 and the ETF table."""
    if code_hash(FROZEN_PATH) != FROZEN_SHA256:
        msg = f"frozen machine changed: {code_hash(FROZEN_PATH)}"
        raise RuntimeError(msg)
    inp = F.load_inputs(F.make_config(None, post_pass=False))
    etf = load_etf()
    year = np.asarray(inp.cal.year, dtype=np.int64)
    mkt = Market(
        bases=inp.bases, year=year, n=inp.cal.n, slots=inp.slots, footprints=inp.footprints
    )
    seal = seal_record()
    if max(seal.values()) >= SEAL.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    return Loaded(inp=inp, mkt=mkt, etf=etf)


def seal_record() -> dict[str, str]:
    """Latest loaded date of every source (this script and the frozen machine)."""
    return {**LOADED, **{f"frozen:{k}": v for k, v in F.LOADED.items()}}


def clockwf1_book(inp: Any) -> FloatArray:
    """CLOCKWF-1's full daily book from the frozen machine, test years 2013-2024 (its default)."""
    wf = F.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=list(F.DEFAULT_YEARS),
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    return np.asarray(wf.net["full"], dtype=float)


def event_counts(events: Mapping[str, IntArray], year: IntArray) -> dict[str, Any]:
    """Events per clock per year (2010-2024)."""
    return {
        c: {
            "total": len(ev),
            "per_year": {str(y): int((year[ev] == y).sum()) for y in range(2010, 2025)},
        }
        for c, ev in events.items()
    }


def data_summary(etf: pd.DataFrame, segs: Mapping[str, SegmentFlow]) -> dict[str, Any]:
    """Counts and dates only (no ETF value)."""
    funds: dict[str, Any] = {}
    for tk, g in etf.groupby("ticker", sort=True):
        ok = g.loc[g["shares_out_split_adj"].notna(), "date"].sort_values()
        funds[str(tk)] = {
            "rows": len(g),
            "share_observations": len(ok),
            "null_share_rows": int(g["shares_out_split_adj"].isna().sum()),
            "first": ok.iloc[0].isoformat(),
            "joins_F_on": ok.iloc[JOIN_OBS].isoformat() if len(ok) > JOIN_OBS else None,
            "duration": DURATION[str(tk)],
        }
    seg_info = {
        s: {
            "observations": len(sf.days),
            "first_z": sf.days[int(np.flatnonzero(np.isfinite(sf.z))[0])].isoformat(),
            "z_ge_1.5_share": fin(float((np.nan_to_num(sf.z) >= THRESHOLD).mean()), 4),
            "z_le_-1.5_share": fin(float((np.nan_to_num(sf.z) <= -THRESHOLD).mean()), 4),
        }
        for s, sf in segs.items()
    }
    return {"funds": funds, "segments": seg_info}


def verdict(
    dec: Mapping[str, Any], pl_pct: float, cmp: Mapping[str, Any], grt: Mapping[str, Any]
) -> dict[str, Any]:
    """Every pass gate of the card computable in one build (build agreement is the lead's)."""
    gates = {
        "sharpe_ge_0.7": (dec["sharpe"] or 0.0) >= PASS_SHARPE,
        "nw_t_lag10_ge_2": (dec["nw_t_lag10"] or 0.0) >= PASS_T,
        "years_positive_ge_4": dec["years_positive"] >= PASS_YEARS,
        "above_placebo_p95": pl_pct > PASS_PLACEBO_PCT,
        "corr_clockwf1_lt_0.3": cmp["daily_corr"] is not None and cmp["daily_corr"] < PASS_CORR,
        "equal_risk_sum_above_clockwf1": bool(cmp["equal_risk_sum_above_clockwf1"]),
        "gross_ge_3x_round_trip": (grt["gross_over_round_trip"] or 0.0) >= PASS_GROSS_RT,
    }
    return {
        "gates": gates,
        "pass_this_build": all(gates.values()),
        "builds_agree": "judged by the lead against build A (verdict; Sharpe within 0.15)",
    }


type TrialKey = tuple[str, str, str]  # candidate id, sample, metric


def trial_row(key: TrialKey, value: float, unit: str, n: int, note: str) -> dict[str, Any]:
    """One trials.jsonl record (shape of b51o)."""
    cid, sample, metric = key
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": round(float(value), 6),
        "unit": unit,
        "n_obs": int(n),
        "cost_id": COST_ID,
        "code": CODE_SHA,
        "status": "ok",
        "note": note,
    }


CODE_SHA: Final = code_hash(Path(__file__))
NOTE: Final = f"L0 batch 54 build B (Claude), {CARD}; rulings in L0/claude/b54b/results.json"
DECISION_NOTE: Final = f"decision window 2019-2024 (validation + recent); {NOTE}"


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Trial records of H1 and the report rows; finite values only."""
    rows: list[dict[str, Any]] = []

    def add(key: TrialKey, value: Any, unit: str, n: int, note: str = NOTE) -> None:
        if value is None or not math.isfinite(float(value)):
            return
        rows.append(trial_row(key, float(value), unit, n, note))

    def book_rows(cid: str, book: Mapping[str, Any], suffix: str = "") -> None:
        for sample, p, name, note in (
            ("development", DEVELOPMENT, "", NOTE),
            ("validation", DECISION, "", DECISION_NOTE),
            ("validation", "2019-2022", "_2019_2022", NOTE),
            ("recent", "2023-2024", "", NOTE),
        ):
            st = book[p]
            n = st["sessions"]
            add((cid, sample, f"sharpe{name}{suffix}"), st["sharpe"], "ratio", n, note)
            add((cid, sample, f"mean_bp_per_session{name}{suffix}"), st["mean_daily_net_bp"],
                "bp", n, note)  # fmt: skip
            if p in {DEVELOPMENT, DECISION}:
                add((cid, sample, f"nw_t_lag10{suffix}"), st["nw_t_lag10"], "t", n, note)
                add((cid, sample, f"years_positive{suffix}"), st["years_positive"], "count", n,
                    note)  # fmt: skip

    book_rows(CANDIDATE, res["book"])
    for sample, p, note in (
        ("development", DEVELOPMENT, NOTE),
        ("validation", DECISION, DECISION_NOTE),
    ):
        n = res["book"][p]["sessions"]
        add((CANDIDATE, sample, "placebo_percentile"), res["placebo"][p]["percentile"], "pct", n,
            note)  # fmt: skip
        add((CANDIDATE, sample, "placebo_p95_sharpe"), res["placebo"][p]["p95"], "ratio", n, note)
        grt = res["gross_round_trip"][p]
        add((CANDIDATE, sample, "gross_over_round_trip"), grt["gross_over_round_trip"], "ratio",
            grt["events"], note)  # fmt: skip
    cmp = res["comparison_2019_2024"]
    n = cmp["sessions"]
    for metric, value in (
        ("corr_clockwf1_daily", cmp["daily_corr"]),
        ("equal_risk_sum_clockwf1_sharpe", cmp["equal_risk_sum_sharpe"]),
        ("clockwf1_sharpe", cmp["clockwf1_sharpe"]),
    ):
        add((CANDIDATE, "validation", metric), value, "ratio", n, DECISION_NOTE)
    add((CANDIDATE, "validation", "l0_pass"), float(res["verdict"]["pass_this_build"]), "bool", n,
        DECISION_NOTE)  # fmt: skip
    for thr, r2 in res["report_rows"]["R2"].items():
        book_rows(f"{CARD}/R2/{BUILD}", r2["book"], f"_thr{thr}")
    book_rows(f"{CARD}/R3/{BUILD}", res["report_rows"]["R3"]["book"])
    samples = {"2010-2018": "development", "2019-2022": "validation", "2023-2024": "recent"}
    for key, per in res["report_rows"]["R1"].items():
        seg, root = key.split("/")
        for p, sample in samples.items():
            v = per[p]
            add((f"{CARD}/R1/{BUILD}", sample, f"corr_F_{seg}_ret5_{root}"), v["corr_F"],
                "ratio", v["n"])  # fmt: skip
    return rows


def run(n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """The screen: real machine, placebo, comparison, report rows; writes results and trials."""
    ld = load_all()
    mkt, cal = ld.mkt, ld.inp.cal
    segs = build_segments(ld.etf)
    events = clock_events(segs, cal.days)
    mach = run_machine(events, mkt, YEARS)
    book = book_stats(mach, mkt.year)
    pl: dict[str, list[float]] = {p: [] for p in (DEVELOPMENT, DECISION)}
    for k in range(n_placebo):
        rng = np.random.default_rng(SEED + k)
        zs = {seg: shift_z(segs[seg].z, rng) for seg in SEGMENTS}
        fake = clock_events(segs, cal.days, z_override=zs)
        m = run_machine(fake, mkt, YEARS)
        for p, vals in pl.items():
            vals.append(sharpe(m.net[np.isin(mkt.year, PERIODS[p])]))
        if (k + 1) % 25 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)
    placebo: dict[str, Any] = {"n": n_placebo, "seed": SEED, "min_shift_obs": MIN_SHIFT}
    for p, vals in pl.items():
        v = np.array(vals) if vals else np.zeros(1)
        real = sharpe(mach.net[np.isin(mkt.year, PERIODS[p])])
        placebo[p] = {
            "percentile": fin(pct_rank(v, real), 2),
            "p50": fin(float(np.percentile(v, 50)), 4),
            "p95": fin(float(np.percentile(v, 95)), 4),
            "p99": fin(float(np.percentile(v, 99)), 4),
            "real_above_p95": bool(real > float(np.percentile(v, 95))),
        }
    dm = np.isin(mkt.year, PERIODS[DECISION])
    wf = clockwf1_book(ld.inp)
    a = mach.net[dm]
    cw = corr_and_sum(a, wf[dm])
    cw_sh = sharpe(wf[dm])
    cmp = {
        "sessions": int(dm.sum()),
        "etfwf1_sharpe": fin(sharpe(a), 4),
        "clockwf1_sharpe": fin(cw_sh, 4),
        "clockwf1_reproduced_1.0405": abs(cw_sh - CLOCKWF1_SHARPE) < 5e-4,
        **cw,
        "equal_risk_sum_above_clockwf1": bool((cw["equal_risk_sum_sharpe"] or -9.0) > cw_sh),
    }
    grt = {p: gross_over_round_trip(mach, mkt.year, PERIODS[p]) for p in (DEVELOPMENT, DECISION)}
    r2 = {}
    for thr in R2_THRESHOLDS:
        m2 = run_machine(clock_events(segs, cal.days, threshold=thr), mkt, YEARS)
        r2[f"{thr:.1f}"] = {
            "book": book_stats(m2, mkt.year),
            "n_cells_per_year": {str(y): len(v) for y, v in m2.held.items()},
            "corr_clockwf1_2019_2024": corr_and_sum(m2.net[dm], wf[dm])["daily_corr"],
        }
    segs3 = build_segments(ld.etf, ISHARES)
    m3 = run_machine(clock_events(segs3, cal.days), mkt, YEARS)
    r3 = {
        "funds": sorted(ISHARES),
        "book": book_stats(m3, mkt.year),
        "n_cells_per_year": {str(y): len(v) for y, v in m3.held.items()},
        "corr_clockwf1_2019_2024": corr_and_sum(m3.net[dm], wf[dm])["daily_corr"],
    }
    seal = seal_record()
    max_latest = max(seal.values())
    if max_latest >= SEAL.isoformat() or cal.days[-1] >= SEAL:
        msg = f"seal breached: {max_latest}"
        raise SealError(msg)
    res: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": CODE_SHA,
        "frozen_sha256": FROZEN_SHA256,
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(YEARS),
            "data_end": SEAL_END.isoformat(),
            "post_pass_read": False,
            "windows_sessions_after_D": WINDOWS,
            "threshold": THRESHOLD,
            "z_window": Z_WINDOW,
            "join_obs": JOIN_OBS,
            "t_min": T_MIN,
            "min_train_events": MIN_TRAIN,
            "training_lag": LAG,
            "book_nw_lag": F.BOOK_NW_LAG,
            "durations": DURATION,
            "segments": SEGMENTS,
        },
        "seal": {
            "latest_date_loaded": seal,
            "max_latest": max_latest,
            "first_unreadable": SEAL.isoformat(),
        },
        "data": {
            "master_sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "cells": len(CLOCKS) * len(WINDOWS) * len(INSTRUMENTS),
            "ops1_operations": ld.inp.n_ops,
            **data_summary(ld.etf, segs),
        },
        "events": event_counts(events, mkt.year),
        "book": book,
        "gross_2019_2024": {"gross_sharpe": fin(sharpe(mach.gross[dm]), 4)},
        "gross_round_trip": grt,
        "held": held_summary(mach),
        "best_training_t": best_training_t(build_cells(events, mkt), mkt, YEARS),
        "placebo": placebo,
        "comparison_2019_2024": cmp,
        "report_rows": {
            "R1": r1_rows(segs, cal.days, mkt.bases),
            "R2": r2,
            "R3": r3,
            "note": "declared report rows; never decide",
        },
    }
    res["verdict"] = verdict(
        book[DECISION], placebo[DECISION]["percentile"] or 0.0, cmp, grt[DECISION]
    )
    (HERE / OUT_RESULTS).write_text(json.dumps(res, indent=1, default=str) + "\n")
    rows = trial_rows(res)
    (HERE / OUT_TRIALS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    return res


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo`` (default 200)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    args = ap.parse_args(argv)
    res = run(args.placebo)
    show = {
        "book": {
            p: {k: v for k, v in s.items() if k != "sharpe_by_year"} for p, s in res["book"].items()
        },
        "placebo": res["placebo"],
        "comparison": res["comparison_2019_2024"],
        "gross_round_trip": res["gross_round_trip"],
        "verdict": res["verdict"],
        "n_cells_per_year": res["held"]["n_cells_per_year"],
        "max_latest": res["seal"]["max_latest"],
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
