#!/usr/bin/env python3
"""COI-1 study (Claude, round 1): commodity open-interest growth and next-month ZN, as registered.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/COI-1/claude/study.py

Reads only ``ustalpha.studies.coi1`` (futures bars to 2022-12-31; CFTC open interest joined to
month-end decisions 1990-01 .. 2022-12; CME daily open interest and commodity month-end marks
2010-06 .. 2022-12; GSW rows available before 2023). Steps:

1. Marks (``PROCESS.md`` 2b, C1): per root, session and contract, the close of the last 1-minute bar
   starting 14:00-14:59 New York on the session's own day. Grid = sessions whose front has a mark.
   Daily single-contract returns in yield bp per unit DV01, ``1e4 (P_d / P_prev - 1) / D`` in d's
   front (D = 1.9 ZT, 4.1 ZF, 6.3 ZN). The position held over (a, next a] is in the front of the
   next grid session, so it rolls at 15:00 on the session before the switch; no return spans two
   contracts. A month's P&L is the sum of the daily returns of the weight held through it.
2. Decisions: the extract's month-end decisions (15:00 New York, last session of each month). The
   signal is computed as of the decision; the order fills at the decision's own 15:00 mark, or, when
   that session has no mark, at the first later marked session (never earlier: that would use OI
   released after the earlier mark).
3. Signal: per root, OI of the latest CFTC report released before the decision; growth x = log
   change against the previous decision, once the root has 13 reports; sector median, mean over
   sectors, g = mean of the last 12; z = (g - mean of earlier g from 1991) / their sd (>= 60).
4. H1: target clip(-z, -1, 1) units of ZN (USD 3k DV01), traded when |target - held| >= 0.25.
5. Costs: |dw| orders at a decision, |w_old| + |w_new| at a roll mark (2|w| when unchanged); each
   order pays the desk's per-order cost at USD 3k DV01 (``desk-v1``); stress ``tick-v1``.
6. Statistics per month, development and validation separately; two benchmarks; diagnostics; the
   six development-only secondary tests with Holm; deflated Sharpe; kill criteria; a causality
   self-check that corrupts every price, open-interest row and commodity mark not usable at each
   decision. Writes ``results.json`` and ``trials.jsonl`` next to this file; never writes the
   desk-cost parameters, any result at another order size, or any price, OI or volume.
"""

import bisect
import datetime as dt
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import coi1

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
TRADE_ROOTS: Final = ("ZT", "ZF", "ZN")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3}  # pre-registered fixed duration proxies
FACE: Final = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000}  # contract face value, USD
SIZE_K: Final = 3.0  # USD k DV01 per order: the only order size whose desk results are written
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
MARK_FIRST_MINUTE: Final = 14 * 60
MARK_LAST_MINUTE: Final = 14 * 60 + 59  # the bar starting 14:59 completes at 15:00
DECISION_MINUTE: Final = 15 * 60
SECTORS: Final[dict[str, tuple[str, ...]]] = {
    "energy": ("CL", "HO", "RB", "NG"),
    "metals": ("GC", "SI", "HG", "PL", "PA"),
    "agriculture": ("ZC", "ZS", "ZW", "KE", "ZL", "ZM", "ZO"),
    "livestock": ("LE", "HE", "GF"),
}
ENERGY_METALS: Final = {k: SECTORS[k] for k in ("energy", "metals")}
TREASURY: Final = {"treasury": ("ZT", "ZF", "ZN", "ZB", "UB")}
COMMODITIES: Final = tuple(r for v in SECTORS.values() for r in v)
MIN_REPORTS: Final = 13  # a root enters once it has 13 months of reports
G_MONTHS: Final = 12
Z_MIN: Final = 60
Z_FROM: Final = dt.date(1991, 1, 1)
RET_MONTHS: Final = 12
ZRET_MIN: Final = 12
THRESHOLD: Final = 0.25
STUDY_START: Final = dt.date(2010, 6, 1)
CME_FIRST_GROWTH: Final = dt.date(2010, 7, 1)  # first decision with a CME level a month earlier
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"
SEED: Final = 20261204
EPS: Final = 1e-12


# ----------------------------------------------------------------------------------------- data
@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything the pipeline reads; the causality check passes corrupted copies."""

    bars: Mapping[str, pd.DataFrame]  # mark-window bars per root (session, symbol, id, close, ...)
    fronts: Mapping[str, pd.Series]  # extract front symbol per session (metadata, no prices)
    calendar: Sequence[dt.date]
    oi: pd.DataFrame  # CFTC monthly OI joined to decisions
    daily: pd.DataFrame  # CME daily OI with available_at
    cmarks: pd.DataFrame  # commodity front marks at decisions
    gsw: pd.DataFrame  # GSW 10-year (diagnostic only)


def prepare_bars(root: str) -> tuple[pd.DataFrame, pd.Series]:
    """Mark-window bars (14:00-14:59 New York, same day) and the extract's front per session.

    Only the mark-window bars ever enter a return; every other bar is dropped here, so corrupting
    this frame corrupts every price the pipeline can read.
    """
    raw = coi1.bars_1m(root)
    if not raw["ts"].is_monotonic_increasing:
        msg = f"{root}: bars are not sorted by time"
        raise ValueError(msg)
    ny = raw["ts"].dt.tz_convert(NY)
    minute = (ny.dt.hour * 60 + ny.dt.minute).to_numpy()
    same_day = ny.dt.date.to_numpy() == raw["session_date"].to_numpy()
    keep = same_day & (minute >= MARK_FIRST_MINUTE) & (minute <= MARK_LAST_MINUTE)
    frame = pd.DataFrame(
        {
            "session": raw["session_date"].to_numpy()[keep],
            "symbol": raw["symbol"].to_numpy()[keep],
            "instrument_id": raw["instrument_id"].to_numpy()[keep],
            "close": raw["close"].to_numpy(dtype=float)[keep],
            "minute": minute[keep],
            "ts": raw["ts"].dt.tz_localize(None).to_numpy()[keep],  # naive UTC
        }
    )
    f = raw.loc[raw["is_front"], ["session_date", "symbol"]].drop_duplicates()
    if f["session_date"].duplicated().any():
        msg = f"{root}: more than one front contract in a session"
        raise ValueError(msg)
    fronts = f.set_index("session_date")["symbol"].sort_index()
    return frame, fronts


def marks_of(bars: pd.DataFrame) -> pd.DataFrame:
    """Mark per (session, symbol): close, minute and instrument id of the last 14:00-14:59 bar."""
    cols = ["session", "symbol", "instrument_id", "close", "minute"]
    return bars[cols].groupby(["session", "symbol"], sort=True).last()


type TickBook = Mapping[tuple[int, str], list[tuple[dt.date, dt.date, float]]]


def load_ticks(ids: set[int]) -> TickBook:
    """Minimum price increment (points) per (instrument id, symbol) with its definition dates."""
    table = pq.read_table(
        coi1.study_dir() / "instruments.parquet",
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
    """Tick of contract ``symbol`` (id ``iid``) on ``day``: id, symbol and date together."""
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
    return best[2]


@dataclass(frozen=True, slots=True, kw_only=True)
class RootSeries:
    """One root on its grid of marked sessions (index = grid session)."""

    root: str
    grid: list[dt.date]
    front: pd.Series
    ret_bp: pd.Series  # r_d over (previous grid session, d] in d's front; NaN at the first
    ret_fwd_bp: pd.Series  # return over (a, next grid session] of the contract held from a
    held: pd.Series
    roll: pd.Series  # the position changes contract at a's mark
    span: pd.Series  # calendar sessions covered by r_d
    stress_order_bp: pd.Series  # half of one tick + USD 2.50 per contract, bp per unit DV01
    tick: pd.Series
    minute: pd.Series  # minute of the front's mark
    no_mark: list[dt.date]


def build_root(
    root: str, marks: pd.DataFrame, fronts: pd.Series, calendar: Sequence[dt.date], ticks: TickBook
) -> RootSeries:
    """Grid, single-contract daily returns, held contract, rolls and stress cost of one root."""
    close: dict[tuple[dt.date, str], float] = marks["close"].to_dict()
    iid: dict[tuple[dt.date, str], int] = marks["instrument_id"].to_dict()
    mins: dict[tuple[dt.date, str], int] = marks["minute"].to_dict()
    front = fronts.to_dict()
    grid = [s for s in calendar if s in front and (s, front[s]) in close]
    on_grid = set(grid)
    no_mark = [s for s in calendar if s not in on_grid]
    pos = {s: i for i, s in enumerate(calendar)}
    f = [front[s] for s in grid]
    n = len(grid)
    dur = DURATION[root]
    r = np.full(n, np.nan)
    span = np.zeros(n, dtype=int)
    for i in range(1, n):
        p0 = close.get((grid[i - 1], f[i]))  # same contract at the previous grid mark
        if p0 is not None:
            r[i] = 1e4 * (close[grid[i], f[i]] / p0 - 1) / dur
        span[i] = pos[grid[i]] - pos[grid[i - 1]]
    held = [*f[1:], f[-1]]
    stress = np.full(n, np.nan)
    tick_held = np.full(n, np.nan)
    for i in range(n):
        key = (grid[i], held[i])
        if key in close:
            p = close[key]
            tick = tick_of(ticks, int(iid[key]), key[1], key[0])
            tick_held[i] = tick
            stress[i] = 1e4 * (tick / p + STRESS_FEE_USD / (p / 100 * FACE[root])) / dur / 2
    idx = pd.Index(grid)
    return RootSeries(
        root=root,
        grid=grid,
        front=pd.Series(f, index=idx),
        ret_bp=pd.Series(r, index=idx),
        ret_fwd_bp=pd.Series([*r[1:], np.nan], index=idx),
        held=pd.Series(held, index=idx),
        roll=pd.Series([held[i] != f[i] for i in range(n)], index=idx),
        span=pd.Series(span, index=idx),
        stress_order_bp=pd.Series(stress, index=idx),
        tick=pd.Series(tick_held, index=idx),
        minute=pd.Series([mins[s, fr] for s, fr in zip(grid, f, strict=True)], index=idx),
        no_mark=no_mark,
    )


def decision_utc(day: dt.date, minute: int = DECISION_MINUTE) -> pd.Timestamp:
    """``minute`` after midnight New York on ``day``, as a tz-aware UTC timestamp."""
    t = dt.datetime.combine(day, dt.time(minute // 60, minute % 60))
    return pd.Timestamp(t, tz=NY).tz_convert("UTC")


# -------------------------------------------------------------------------------------- signals
def wide(frame: pd.DataFrame, index: str, values: str) -> pd.DataFrame:
    """Pivot one value per (index, root) to index x root; raises on a duplicate key."""
    if frame.duplicated(subset=[index, "root"]).any():
        msg = f"duplicate ({index}, root) rows"
        raise ValueError(msg)
    return frame.pivot_table(
        index=index, columns="root", values=values, aggfunc="first", dropna=False
    )


def decision_times(oi: pd.DataFrame) -> pd.Series:
    """Decision time (UTC) by decision date, every month 1990-01 .. 2022-12."""
    d = oi[["decision_date", "decision_time"]].drop_duplicates().sort_values("decision_date")
    if d["decision_date"].duplicated().any():
        msg = "a decision date has two decision times"
        raise ValueError(msg)
    return d.set_index("decision_date")["decision_time"]


def cftc_levels(oi: pd.DataFrame, dec: pd.Series) -> pd.DataFrame:
    """CFTC OI (contracts) by decision x root: the report released strictly before the decision."""
    if (oi["release_time"] >= oi["decision_time"]).any():
        msg = "a CFTC row was released at or after its decision"
        raise ValueError(msg)
    lv = wide(oi, "decision_date", "open_interest")
    lv = lv.astype("float64").reindex(dec.index)
    if (lv <= 0).any().any():
        msg = "non-positive open interest"
        raise ValueError(msg)
    return lv


def cme_levels(daily: pd.DataFrame, dec: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    """CME OI by decision x root: the latest populated day with ``available_at`` < decision.

    Returns (levels, age in calendar days from that trade date to the decision date).
    """
    pop = daily.loc[daily["open_interest"].notna()].copy()
    pop = pop.assign(
        available_at=pop["available_at"].dt.tz_convert("UTC").astype("datetime64[us, UTC]"),
        oi=pop["open_interest"].astype("float64"),
    ).sort_values("available_at")
    left = pd.DataFrame({"decision_date": dec.index, "t": dec.to_numpy()}).sort_values("t")
    left = left.assign(t=left["t"].astype("datetime64[us, UTC]"))
    lv, age = {}, {}
    for root, g in pop.groupby("root"):
        m = pd.merge_asof(
            left,
            g[["available_at", "oi", "trade_date"]],
            left_on="t",
            right_on="available_at",
            direction="backward",
            allow_exact_matches=False,
        )
        lv[str(root)] = m.set_index("decision_date")["oi"]
        td = m["trade_date"]
        age[str(root)] = pd.Series(
            [
                (d - t).days if isinstance(t, dt.date) else np.nan
                for d, t in zip(m["decision_date"], td, strict=True)
            ],
            index=m["decision_date"],
            dtype=float,
        )
    return pd.DataFrame(lv).reindex(dec.index), pd.DataFrame(age).reindex(dec.index)


def growth(
    levels: pd.DataFrame, groups: Mapping[str, Sequence[str]], entered: pd.DataFrame
) -> tuple[pd.Series, pd.DataFrame]:
    """Overall monthly growth: mean over sectors of the sector median of x = dlog OI.

    ``x`` at decision t needs OI at t and at the previous decision, and ``entered`` true at t.
    Returns (overall growth by decision, x by decision x root).
    """
    roots = [r for v in groups.values() for r in v]
    lv = levels.reindex(columns=roots)
    x = np.log(lv / lv.shift(1)).where(entered.reindex(columns=roots).fillna(value=False))
    sec = pd.DataFrame({k: x[list(v)].median(axis=1, skipna=True) for k, v in groups.items()})
    return sec.mean(axis=1, skipna=True), x


def entry_mask(levels: pd.DataFrame) -> pd.DataFrame:
    """True once a root has at least ``MIN_REPORTS`` decisions with a CFTC report."""
    return levels.notna().cumsum() >= MIN_REPORTS


def twelve_month_mean(overall: pd.Series) -> pd.Series:
    """g_t = mean of overall growth over the last 12 decisions (all 12 required)."""
    return overall.rolling(G_MONTHS, min_periods=G_MONTHS).mean()


def expanding_z(s: pd.Series, *, min_n: int, start: dt.date | None) -> pd.Series:
    """z_t = (s_t - mean of earlier finite s from ``start``) / their sd (ddof 1), >= min_n."""
    v = s.to_numpy(dtype=float)
    ok = np.isfinite(v)
    if start is not None:
        ok &= np.array([d >= start for d in s.index])
    out = np.full(len(v), np.nan)
    for i in range(len(v)):
        prior = v[:i][ok[:i]]
        if np.isfinite(v[i]) and len(prior) >= min_n:
            out[i] = (v[i] - prior.mean()) / prior.std(ddof=1)
    return pd.Series(out, index=s.index)


def commodity_return(cmarks: pd.DataFrame, study: Sequence[dt.date]) -> pd.Series:
    """Mean over sectors of the sector-median 12-month log change of the front-contract mark.

    The front is the extract's front at each decision (a spliced front series, rolls included).
    """
    px = wide(cmarks, "decision_date", "close").reindex(list(study))
    px = px.reindex(columns=list(COMMODITIES)).astype("float64")
    if (px <= 0).any().any():
        msg = "non-positive commodity mark"
        raise ValueError(msg)
    r = np.log(px / px.shift(RET_MONTHS))
    sec = pd.DataFrame({k: r[list(v)].median(axis=1, skipna=True) for k, v in SECTORS.items()})
    return sec.mean(axis=1, skipna=True)


def gsw_level(gsw: pd.DataFrame, dec: pd.Series) -> pd.Series:
    """Diagnostic: GSW 10-year at the decision minus the mean of every earlier usable 10-year."""
    g = gsw.loc[gsw["SVENY10"].notna(), ["available_at", "SVENY10"]].sort_values("available_at")
    t = g["available_at"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("datetime64[us]")
    y = g["SVENY10"].to_numpy(dtype=float)
    cum = np.cumsum(y)
    out = {}
    for d, td in dec.items():
        at = np.datetime64(pd.Timestamp(td).tz_convert("UTC").tz_localize(None), "us")
        k = int(np.searchsorted(t, at, side="right"))
        out[d] = y[k - 1] - cum[k - 1] / k if k > 0 else np.nan
    return pd.Series(out, dtype=float)


@dataclass(frozen=True, slots=True, kw_only=True)
class Signals:
    """Signals by decision (index = every decision 1990-01 .. 2022-12, or study decisions)."""

    table: pd.DataFrame  # study decisions: z of every variant, z_ret, level
    x_cftc: pd.DataFrame  # commodity + treasury growth by decision x root (CFTC)
    x_cme: pd.DataFrame  # same from CME levels
    g_cftc: pd.Series
    g_cme_pure: pd.Series
    cme_age: pd.DataFrame
    entered: pd.DataFrame


def signals(inp: Inputs) -> Signals:
    """All signals from the inputs; every value at decision t uses rows usable at t only."""
    dec = decision_times(inp.oi)
    study = [d for d in dec.index if d >= STUDY_START]
    lv = cftc_levels(inp.oi, dec)
    entered = entry_mask(lv)
    ov, x_c = growth(lv, SECTORS, entered)
    ov_t, x_t = growth(lv, TREASURY, entered)
    ov_em, _ = growth(lv, ENERGY_METALS, entered)
    cme_lv, cme_age = cme_levels(inp.daily, dec.loc[study])
    cme_full = cme_lv.reindex(dec.index)
    ov_cme, x_cme = growth(cme_full, SECTORS, entered)
    hybrid = ov.where([d < CME_FIRST_GROWTH for d in dec.index], ov_cme)
    g = twelve_month_mean(ov)
    z = {
        "z_h1": expanding_z(g, min_n=Z_MIN, start=Z_FROM),
        "z_s1": expanding_z(twelve_month_mean(ov_t), min_n=Z_MIN, start=Z_FROM),
        "z_s3": expanding_z(twelve_month_mean(hybrid), min_n=Z_MIN, start=Z_FROM),
        "z_s6": expanding_z(twelve_month_mean(ov_em), min_n=Z_MIN, start=Z_FROM),
    }
    tab = pd.DataFrame({k: v.reindex(study) for k, v in z.items()})
    ret = commodity_return(inp.cmarks, study)
    tab["z_ret"] = expanding_z(ret, min_n=ZRET_MIN, start=None)
    tab["z_s4"] = (tab["z_h1"] + tab["z_ret"]) / 2
    tab["level10"] = gsw_level(inp.gsw, dec.loc[study])
    tab["decision_time"] = dec.loc[study]
    x_all = pd.concat([x_c, x_t[["ZT", "ZF", "ZN", "ZB", "UB"]]], axis=1)
    return Signals(
        table=tab,
        x_cftc=x_all,
        x_cme=x_cme.reindex(study),
        g_cftc=g.reindex(study),
        g_cme_pure=twelve_month_mean(ov_cme.reindex(study)),
        cme_age=cme_age,
        entered=entered,
    )


# ------------------------------------------------------------------------------------- variants
@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule: root, decision weights and the grid weight path."""

    name: str
    candidate_id: str
    root: str
    z: pd.Series  # signal z at each study decision (NaN before the rule is active)
    weight: pd.Series  # weight held after each decision (threshold applied)
    active: pd.Series  # the rule has a signal at the decision
    execution: list[dt.date]  # fill session of each decision on the root's grid
    path: pd.Series  # weight held over (a, next a] at every grid session a


def threshold_path(target: pd.Series) -> pd.Series:
    """Held weight after each decision: trade to target only when |target - held| >= 0.25.

    A decision without a target (only the commodity-return signal, when the month-end commodity
    marks are missing at either end of the 12-month return) keeps the held weight: no trade.
    """
    held = 0.0
    out = []
    for t in target.to_numpy(dtype=float):
        if np.isfinite(t) and abs(t - held) >= THRESHOLD - EPS:
            held = float(t)
        out.append(held)
    return pd.Series(out, index=target.index)


def active_from_first(z: pd.Series) -> pd.Series:
    """True from the first decision with a signal on (later gaps hold the position)."""
    return z.notna().cummax()


def execution_sessions(grid: Sequence[dt.date], study: Sequence[dt.date]) -> list[dt.date]:
    """Fill session of each decision: the decision session, or the first later marked session."""
    out = []
    for d in study:
        i = bisect.bisect_left(grid, d)
        if i >= len(grid):
            msg = f"decision {d} has no marked session on or after it"
            raise ValueError(msg)
        if (grid[i] - d).days > 7:
            msg = f"decision {d}: next marked session {grid[i]} is more than a week later"
            raise ValueError(msg)
        out.append(grid[i])
    return out


def path_of(grid: Sequence[dt.date], execution: Sequence[dt.date], w: pd.Series) -> pd.Series:
    """Weight path: decision k's weight from its fill mark to the next fill; 0 at the very end."""
    p = pd.Series(np.nan, index=pd.Index(grid))
    p.loc[list(execution)] = w.to_numpy()
    p = p.ffill().fillna(0.0)
    p.iloc[-1] = 0.0
    return p


NOTES: Final = {
    "H1": "clip(-z) units of ZN, z of 12-month CFTC commodity OI growth; desk net at 3k per order",
    "S1": "Treasury futures CFTC OI (ZT, ZF, ZN, ZB, UB; median growth) instead of commodities",
    "S2": "ZT instead of ZN (D = 1.9), same z",
    "S3": "CME daily OI (all outright expiries, available before the decision) from 2010-07 "
    "growth; CFTC growth through 2010-06 seeds g and the expanding z",
    "S4": "w = clip(-(z + z_ret) / 2), from the first month both exist",
    "S5": "ZF instead of ZN (D = 4.1), same z",
    "S6": "energy and metals sectors only",
    "B_always_long": "benchmark, not a test: always long ZN at the development mean |w| of H1",
    "B_commodity_return": "benchmark, not a test: H1 rule on the 12-month commodity return z "
    "(>= 12 earlier months)",
}
CANDIDATES: Final = {
    "H1": "COI-1/H1/base",
    "S1": "COI-1/S1/treasury-oi",
    "S2": "COI-1/S2/zt",
    "S3": "COI-1/S3/cme-oi",
    "S4": "COI-1/S4/oi-plus-ret",
    "S5": "COI-1/S5/zf",
    "S6": "COI-1/S6/energy-metals",
    "B_always_long": "COI-1/B/always-long",
    "B_commodity_return": "COI-1/B/commodity-return",
}
SPECS: Final = {  # name -> (root, z column)
    "H1": ("ZN", "z_h1"),
    "S1": ("ZN", "z_s1"),
    "S2": ("ZT", "z_h1"),
    "S3": ("ZN", "z_s3"),
    "S4": ("ZN", "z_s4"),
    "S5": ("ZF", "z_h1"),
    "S6": ("ZN", "z_s6"),
    "B_commodity_return": ("ZN", "z_ret"),
}


def all_variants(series: Mapping[str, RootSeries], tab: pd.DataFrame) -> dict[str, Variant]:
    """H1, S1-S6 and the two benchmarks."""
    study = list(tab.index)
    exe = {r: execution_sessions(series[r].grid, study) for r in TRADE_ROOTS}

    def mk(name: str, root: str, z: pd.Series, weight: pd.Series) -> Variant:
        return Variant(
            name=name,
            candidate_id=CANDIDATES[name],
            root=root,
            z=z,
            weight=weight,
            active=active_from_first(z),
            execution=exe[root],
            path=path_of(series[root].grid, exe[root], weight),
        )

    out = {
        name: mk(name, root, tab[col], threshold_path((-tab[col]).clip(-1.0, 1.0)))
        for name, (root, col) in SPECS.items()
    }
    dev = [WINDOWS["development"][0] <= d <= WINDOWS["development"][1] for d in study]
    size = float(out["H1"].weight.loc[dev].abs().mean())
    ones = pd.Series(1.0, index=tab.index)
    out["B_always_long"] = mk("B_always_long", "ZN", ones, ones * size)
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Pipeline:
    """Everything derived from the inputs."""

    series: dict[str, RootSeries]
    sig: Signals
    variants: dict[str, Variant]


def run_pipeline(inp: Inputs, ticks: TickBook) -> Pipeline:
    """Marks -> returns -> signals -> target weights -> grid paths."""
    series = {
        r: build_root(r, marks_of(inp.bars[r]), inp.fronts[r], inp.calendar, ticks)
        for r in TRADE_ROOTS
    }
    sig = signals(inp)
    return Pipeline(series=series, sig=sig, variants=all_variants(series, sig.table))


# ------------------------------------------------------------------------------------ simulation
def simulate(rs: RootSeries, path: pd.Series, order_cost_bp: float) -> pd.DataFrame:
    """Grid-level P&L: weight held over (a, next a], orders, desk and stress cost at a."""
    w = path.to_numpy()
    prev = np.concatenate([[0.0], w[:-1]])
    roll = rs.roll.to_numpy()
    n = np.where(roll, np.abs(prev) + np.abs(w), np.abs(w - prev))
    held_pnl = w * rs.ret_fwd_bp.to_numpy()
    bad = (w != 0) & ~np.isfinite(held_pnl)
    if bad.any():
        msg = f"{rs.root}: a held interval has no return ({rs.ret_bp.index[bad][:3].tolist()})"
        raise ValueError(msg)
    stress = n * rs.stress_order_bp.to_numpy()
    if not np.isfinite(stress[n > 0]).all():
        msg = f"{rs.root}: an order has no stress price"
        raise ValueError(msg)
    return pd.DataFrame(
        {
            "w": w,
            "gross": np.nan_to_num(held_pnl),
            "orders": n,
            "trade_orders": np.abs(w - prev),
            "roll_orders": np.where(roll, np.abs(prev) + np.abs(w) - np.abs(w - prev), 0.0),
            "desk": n * order_cost_bp,
            "stress": np.where(n > 0, stress, 0.0),
            "ret": np.nan_to_num(rs.ret_fwd_bp.to_numpy()),
            "roll": roll & (np.abs(w) + np.abs(prev) > 0),
        },
        index=rs.ret_bp.index,
    )


def window_of(d: dt.date) -> str:
    """Window of a decision date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    msg = f"decision {d} outside the windows"
    raise ValueError(msg)


def periods(grid_pnl: pd.DataFrame, v: Variant) -> pd.DataFrame:
    """Aggregate grid P&L into decision months [fill_k, fill_k+1); the last decision is listed.

    Orders at fill_k (the trade to decision k's weight and any roll that session) belong to month
    k. The last decision has no next 15:00 mark inside the extract and is not scored.
    """
    fills = np.array(v.execution, dtype="datetime64[D]")
    grid = np.array(grid_pnl.index, dtype="datetime64[D]")
    k = np.searchsorted(fills, grid, side="right") - 1
    df = grid_pnl.assign(k=k)
    df = df.loc[df["k"] >= 0]
    agg = df.groupby("k").agg(
        gross=("gross", "sum"),
        desk=("desk", "sum"),
        stress=("stress", "sum"),
        orders=("orders", "sum"),
        trade_orders=("trade_orders", "sum"),
        roll_orders=("roll_orders", "sum"),
        ret_sum=("ret", "sum"),
        roll=("roll", "any"),
        sessions=("w", "size"),
    )
    decisions = list(v.z.index)
    out = pd.DataFrame(
        {
            "decision": decisions,
            "fill": v.execution,
            "z": v.z.to_numpy(),
            "weight": v.weight.to_numpy(),
            "active": v.active.to_numpy(),
        }
    ).join(agg)
    out = out.assign(next_decision=[*decisions[1:], None])
    out = out.iloc[: len(out) - 1].reset_index(drop=True)
    if out[["gross", "desk"]].isna().any().any():
        msg = f"{v.name}: a scored month has no grid session"
        raise ValueError(msg)
    return out.assign(
        net=out["gross"] - out["desk"],
        net_stress=out["gross"] - out["stress"],
        window=[window_of(d) for d in out["decision"]],
        year=[d.year for d in out["decision"]],
    )


# ------------------------------------------------------------------------------------ statistics
def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: np.ndarray) -> float:
    """Newey-West (Bartlett) t of the mean; NaN under 10 observations."""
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


def concentration(x: np.ndarray, years: np.ndarray) -> dict[str, float]:
    """Best and worst month, mean without each, leave-one-year-out NW t range."""
    i_best, i_worst = int(np.argmax(x)), int(np.argmin(x))
    loyo = [nw_t(x[years != y]) for y in np.unique(years)]
    return {
        "best_bp": float(x[i_best]),
        "worst_bp": float(x[i_worst]),
        "mean_without_best_bp": float(np.delete(x, i_best).mean()),
        "mean_without_worst_bp": float(np.delete(x, i_worst).mean()),
        "loyo_nw_t_min": float(np.nanmin(loyo)),
        "loyo_nw_t_max": float(np.nanmax(loyo)),
    }


def summarize(p: pd.DataFrame) -> dict[str, object]:
    """Headline statistics of one window's active months (net at desk-v1, USD 3k DV01 per order)."""
    p = p.loc[p["active"]]
    net, gross, ns = (p[c].to_numpy(dtype=float) for c in ("net", "gross", "net_stress"))
    m, sd = float(net.mean()), float(net.std(ddof=1))
    w = p["weight"].to_numpy()
    by_year = {
        str(y): {
            "months": len(g),
            "mean_net_bp": float(g["net"].mean()),
            "mean_gross_bp": float(g["gross"].mean()),
            "mean_w": float(g["weight"].mean()),
            "share_long": float((g["weight"] > 0).mean()),
            "share_short": float((g["weight"] < 0).mean()),
        }
        for y, g in p.groupby("year")
    }
    return {
        "months": len(p),
        "first_month": str(p["decision"].iloc[0]),
        "mean_abs_w": float(np.abs(w).mean()),
        "mean_w": float(w.mean()),
        "share_long": float((w > 0).mean()),
        "share_short": float((w < 0).mean()),
        "share_at_cap": float((np.abs(w) >= 1 - EPS).mean()),
        "months_with_a_trade": int((p["trade_orders"] > EPS).sum()),
        "turnover_dw_per_month": float(p["trade_orders"].mean()),
        "orders_per_month": float(p["orders"].mean()),
        "mean_gross_bp": float(gross.mean()),
        "nw_t_gross": nw_t(gross),
        "mean_net_bp": m,
        "nw_t_net": nw_t(net),
        "nw_lag": nw_lag(len(net)),
        "sd_net_bp": sd,
        "sharpe_annual_net": m / sd * math.sqrt(12) if sd > 0 else math.nan,
        "hit_rate_net": float((net > 0).mean()),
        "mean_net_stress_bp": float(ns.mean()),
        "nw_t_net_stress": nw_t(ns),
        "usd_per_month_3k": m * USD_PER_BP,
        **concentration(net, p["year"].to_numpy()),
        "by_year": by_year,
    }


def per_window(p: pd.DataFrame) -> dict[str, dict[str, object]]:
    """``summarize`` per window (never pooled)."""
    return {w: summarize(p.loc[p["window"] == w]) for w in WINDOWS}


def num(d: Mapping[str, object], key: str) -> float:
    """A numeric field of a statistics dict, as float."""
    v = d[key]
    if not isinstance(v, int | float):
        msg = f"{key} is not numeric"
        raise TypeError(msg)
    return float(v)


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
    """Bailey and Lopez de Prado (2014) on per-month Sharpe across this study's candidates."""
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
        "sr_month": sr,
        "sr0_month": sr0,
        "trials": trials,
        "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den)),
    }


def corr(x: np.ndarray, y: np.ndarray) -> float | None:
    """Pearson correlation over pairs where both are finite; None when either is constant."""
    x, y = np.asarray(x, dtype=float), np.asarray(y, dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    if ok.sum() < 3 or np.std(x[ok]) == 0 or np.std(y[ok]) == 0:
        return None
    return float(np.corrcoef(x[ok], y[ok])[0, 1])


def difference(a: pd.DataFrame, b: pd.DataFrame) -> dict[str, dict[str, object]]:
    """Per window, on months where both rules are active: mean and NW t of net a - b."""
    if a["decision"].tolist() != b["decision"].tolist():
        msg = "months differ between the two rules"
        raise AssertionError(msg)
    out: dict[str, dict[str, object]] = {}
    for w in WINDOWS:
        m = (a["window"] == w) & a["active"] & b["active"]
        d = (a.loc[m, "net"] - b.loc[m, "net"]).to_numpy()
        out[w] = {
            "months": len(d),
            "first_month": str(a.loc[m, "decision"].iloc[0]) if len(d) else None,
            "mean_bp": float(d.mean()),
            "nw_t": nw_t(d),
            "usd_per_month_3k": float(d.mean()) * USD_PER_BP,
            "corr_net": corr(a.loc[m, "net"].to_numpy(), b.loc[m, "net"].to_numpy()),
            "corr_weight": corr(a.loc[m, "weight"].to_numpy(), b.loc[m, "weight"].to_numpy()),
        }
    return out


# ----------------------------------------------------------------------------------- causality
def corrupt(inp: Inputs, cut: dt.date, cut_utc: pd.Timestamp, rng: np.random.Generator) -> Inputs:
    """Inputs with every value not usable at the decision on ``cut`` replaced by noise.

    Bars starting at or after 15:00 New York on ``cut``; CFTC rows released at or after the
    decision time; CME daily rows available at or after it; commodity marks of later decisions or
    stamped at or after it.
    """
    cut_naive = cut_utc.tz_localize(None).to_datetime64()
    bars = {}
    for r, fr in inp.bars.items():
        after = fr["ts"].to_numpy() >= cut_naive
        close = fr["close"].to_numpy().copy()
        close[after] = rng.uniform(50.0, 200.0, size=int(after.sum()))
        bars[r] = fr.assign(close=close)
    oi = inp.oi.copy()
    bad = (oi["release_time"] >= cut_utc).to_numpy()
    oi.loc[bad, "open_interest"] = pd.array(
        rng.integers(1_000, 3_000_000, size=int(bad.sum())), dtype="Int64"
    )
    daily = inp.daily.copy()
    bad_d = (daily["available_at"] >= cut_utc).to_numpy()
    daily.loc[bad_d, "open_interest"] = pd.array(
        rng.integers(1_000, 3_000_000, size=int(bad_d.sum())), dtype="Int64"
    )
    cm = inp.cmarks.copy()
    late = (cm["decision_time"] > cut_utc) | (cm["mark_ts"] >= cut_utc)
    bad_c = late.to_numpy()
    cm.loc[bad_c, "close"] = rng.uniform(1.0, 3000.0, size=int(bad_c.sum()))
    del cut
    return Inputs(
        bars=bars,
        fronts=inp.fronts,
        calendar=inp.calendar,
        oi=oi,
        daily=daily,
        cmarks=cm,
        gsw=inp.gsw,
    )


ZCOLS: Final = ("z_h1", "z_s1", "z_s3", "z_s4", "z_s6", "z_ret")


def same(a: np.ndarray, b: np.ndarray) -> bool:
    """Equal arrays, NaN equal to NaN."""
    return bool(np.array_equal(a, b, equal_nan=True))


def causality_check(inp: Inputs, ticks: TickBook, base: Pipeline) -> dict[str, object]:
    """Corrupt everything not usable at each decision; every earlier signal and weight must hold.

    Benchmark (a) is sized at H1's development mean |w| by registration (an in-sample size): its
    size is excluded from the check; its timing is the same fill schedule as H1.
    Positive controls: tripling the CFTC OI usable at a decision, the last CME daily OI usable at
    it, or the commodity marks at it (every commodity root), changes the matching z there.
    """
    rng = np.random.default_rng(SEED)
    tab = base.sig.table
    dec = list(tab.index)
    n_cmp = 0
    for k, cut in enumerate(dec, start=1):
        cut_utc = tab["decision_time"].iloc[k - 1]
        new = run_pipeline(corrupt(inp, cut, cut_utc, rng), ticks)
        a = base.sig.table[list(ZCOLS)].to_numpy()[:k]
        b = new.sig.table[list(ZCOLS)].to_numpy()[:k]
        if not same(a, b):
            msg = f"causality violated: signals at cutoff {cut}"
            raise AssertionError(msg)
        for name, v in base.variants.items():
            if name == "B_always_long":
                continue
            nv = new.variants[name]
            if not same(v.weight.to_numpy()[:k], nv.weight.to_numpy()[:k]):
                msg = f"causality violated: {name} weight at cutoff {cut}"
                raise AssertionError(msg)
            pv = v.path.loc[v.path.index <= cut].to_numpy()[:-1]
            pn = nv.path.loc[nv.path.index <= cut].to_numpy()[:-1]
            if not same(pv, pn):
                msg = f"causality violated: {name} position path at cutoff {cut}"
                raise AssertionError(msg)
            n_cmp += k
    controls = positive_controls(inp, base, rng)
    return {
        "cutoffs": len(dec),
        "values_compared": n_cmp,
        "passed": True,
        "corrupted": "ZT, ZF, ZN bar closes from 15:00 NY on the cutoff; CFTC rows released at "
        "or after the cutoff decision; CME daily OI rows available at or after it; commodity "
        "marks of later decisions or stamped at or after it",
        "compared": "z of H1, S1, S3, S4, S6 and the commodity-return benchmark, every variant's "
        "decision weight and grid position path, at every decision on or before the cutoff "
        "(benchmark a's size is H1's development mean |w| by registration, so excluded)",
        "positive_controls": controls,
    }


def positive_controls(inp: Inputs, base: Pipeline, rng: np.random.Generator) -> dict[str, int]:
    """Corrupt one usable input at a decision; the matching z must change there."""
    tab = base.sig.table
    dec = list(tab.index)
    n_ok = {"cftc": 0, "cme": 0, "marks": 0}
    for cut in dec[24::24]:
        i = dec.index(cut)
        cut_utc = tab["decision_time"].iloc[i]
        oi = inp.oi.copy()
        rows = oi.index[(oi["decision_date"] == cut) & oi["root"].isin(COMMODITIES)]
        oi.loc[rows, "open_interest"] = oi.loc[rows, "open_interest"] * 3
        daily = inp.daily.copy()
        usable = daily.loc[(daily["available_at"] < cut_utc) & daily["open_interest"].notna()]
        last = usable.groupby("root")["available_at"].idxmax().to_numpy()
        daily.loc[last, "open_interest"] = daily.loc[last, "open_interest"] * 3
        cm = inp.cmarks.copy()
        rows_c = cm.index[(cm["decision_date"] == cut) & cm["close"].notna()]
        cm.loc[rows_c, "close"] = cm.loc[rows_c, "close"] * 3
        checks = (
            ("cftc", "z_h1", Inputs(**{**_fields(inp), "oi": oi})),
            ("cme", "z_s3", Inputs(**{**_fields(inp), "daily": daily})),
            ("marks", "z_ret", Inputs(**{**_fields(inp), "cmarks": cm})),
        )
        for what, col, alt in checks:
            z = signals(alt).table[col].iloc[i]
            if not np.isfinite(tab[col].iloc[i]):
                continue
            if z == tab[col].iloc[i]:
                msg = f"positive control ({what}) failed at {cut}"
                raise AssertionError(msg)
            n_ok[what] += 1
    del rng
    return n_ok


def _fields(inp: Inputs) -> dict[str, object]:
    """Fields of an ``Inputs`` as a dict (for copies with one field replaced)."""
    return {f: getattr(inp, f) for f in Inputs.__dataclass_fields__}


# ------------------------------------------------------------------------------------ reporting
def diagnostics(per: Mapping[str, pd.DataFrame], sig: Signals) -> dict[str, object]:
    """Level-signal correlation, CFTC/CME overlap, the IC of z and expectation checks."""
    h1 = per["H1"]
    tab = sig.table
    lvl = tab["level10"].reindex(h1["decision"]).to_numpy()
    out: dict[str, object] = {}
    for w in WINDOWS:
        m = (h1["window"] == w).to_numpy()
        hw = h1.loc[m]
        out[w] = {
            "corr_w_vs_gsw10_minus_expanding_mean": corr(hw["weight"].to_numpy(), lvl[m]),
            "corr_z_vs_gsw10_minus_expanding_mean": corr(hw["z"].to_numpy(), lvl[m]),
            "ic_z_vs_next_month_zn_return": corr(hw["z"].to_numpy(), hw["ret_sum"].to_numpy()),
            "ic_minus_z_vs_next_month_zn_return": corr(
                -hw["z"].to_numpy(), hw["ret_sum"].to_numpy()
            ),
            "mean_z": float(hw["z"].mean()),
            "sd_z": float(hw["z"].std(ddof=1)),
            "share_abs_z_above_1": float((hw["z"].abs() > 1).mean()),
        }
    xc, xm = sig.x_cftc.reindex(sig.x_cme.index), sig.x_cme
    per_root = {r: corr(xc[r].to_numpy(), xm[r].to_numpy()) for r in COMMODITIES if r in xm.columns}
    vals = [v for v in per_root.values() if v is not None]
    out["cftc_vs_cme_growth_2010_2022"] = {
        "corr_x_per_root": per_root,
        "median_corr_x": float(np.median(vals)),
        "corr_g_overall": corr(sig.g_cftc.to_numpy(), sig.g_cme_pure.to_numpy()),
        "months_g_both": int((sig.g_cftc.notna() & sig.g_cme_pure.notna()).sum()),
        "note": "x per root on decisions where both sources have growth (CME from 2010-07); g "
        "from the CME-only series (12 CME growth months needed, so from 2011-06)",
    }
    out["s3_vs_h1_z_corr_dev"] = corr(
        tab["z_s3"].to_numpy()[: len(h1)][(h1["window"] == "development").to_numpy()],
        tab["z_h1"].to_numpy()[: len(h1)][(h1["window"] == "development").to_numpy()],
    )
    out["h1_vs_commodity_return_z_corr"] = {
        w: corr(
            tab["z_h1"].to_numpy()[: len(h1)][(h1["window"] == w).to_numpy()],
            tab["z_ret"].to_numpy()[: len(h1)][(h1["window"] == w).to_numpy()],
        )
        for w in WINDOWS
    }
    return out


def secondary_tests(per: Mapping[str, pd.DataFrame]) -> dict[str, dict[str, object]]:
    """Development-only tests: one-sided NW p of mean net > 0, Holm across the six."""
    out: dict[str, dict[str, object]] = {}
    for name in ("S1", "S2", "S3", "S4", "S5", "S6"):
        p = per[name]
        s = summarize(p.loc[p["window"] == "development"])
        s["candidate_id"] = CANDIDATES[name]
        s["note"] = NOTES[name]
        s["p_one_sided"] = float(1 - stats.norm.cdf(num(s, "nw_t_net")))
        out[name] = s
    adj = holm([num(v, "p_one_sided") for v in out.values()])
    for v, a in zip(out.values(), adj, strict=True):
        v["holm_p"] = a
        v["pass_holm_5pct"] = bool(a < 0.05 and num(v, "mean_net_bp") > 0)
    return out


def trial_rows(per: Mapping[str, pd.DataFrame], code: str) -> list[dict[str, object]]:
    """One record per evaluated candidate, window and metric (``trials.jsonl``)."""
    rows: list[dict[str, object]] = []
    for name, p in per.items():
        wins = ("development",) if name.startswith("S") else tuple(WINDOWS)
        for w in wins:
            x = p.loc[(p["window"] == w) & p["active"], "net"].to_numpy()
            for metric, value, unit in (
                ("net_bp_per_month", float(x.mean()), "bp"),
                ("nw_t", nw_t(x), "t"),
            ):
                rows.append(
                    {
                        "candidate_id": CANDIDATES[name],
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": metric,
                        "value": value,
                        "unit": unit,
                        "n_obs": len(x),
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": NOTES[name],
                    }
                )
    return rows


def month_table(per: Mapping[str, pd.DataFrame]) -> list[dict[str, object]]:
    """Monthly table: dates, z-scores, positions and derived returns only (no prices or OI)."""
    h1 = per["H1"]
    t = pd.DataFrame(
        {
            "decision": h1["decision"].astype("str"),
            "zn_fill": h1["fill"].astype("str"),
            "window": h1["window"],
            "z": h1["z"].round(3),
            "w": h1["weight"].round(3),
            "roll_in_month": h1["roll"],
            "h1_gross_bp": h1["gross"].round(3),
            "h1_net_bp": h1["net"].round(3),
            "h1_net_stress_bp": h1["net_stress"].round(3),
        }
    )
    b = per["B_commodity_return"]
    t["z_ret"] = b["z"].round(3).to_numpy()
    t["w_commodity_return"] = b["weight"].round(3).to_numpy()
    for name in ("B_always_long", "B_commodity_return"):
        t[f"{name}_net_bp"] = per[name]["net"].where(per[name]["active"]).round(3).to_numpy()
    for name in ("S1", "S2", "S3", "S4", "S5", "S6"):
        dev = (per[name]["window"] == "development") & per[name]["active"]
        t[f"{name}_w"] = per[name]["weight"].where(dev).round(3).to_numpy()
        t[f"{name}_net_bp"] = per[name]["net"].where(dev).round(3).to_numpy()
    return t.replace({np.nan: None}).to_dict(orient="records")


def compounding_gap(rs: RootSeries, al: pd.DataFrame, marks: pd.DataFrame) -> dict[str, float]:
    """Always-long months without a roll: compounded month return minus sum of daily returns."""
    close: dict[tuple[dt.date, str], float] = marks["close"].to_dict()
    gaps = []
    nxt = [*al["fill"].iloc[1:], None]
    for f0, f1, roll, gross, w in zip(
        al["fill"], nxt, al["roll"], al["gross"], al["weight"], strict=True
    ):
        if f1 is None or roll:
            continue
        c = rs.held[f0]
        ret = 1e4 * (close[f1, c] / close[f0, c] - 1) / DURATION[rs.root]
        gaps.append(ret - gross / w)
    g = np.array(gaps)
    return {"months": len(g), "mean_bp": float(g.mean()), "max_abs_bp": float(np.abs(g).max())}


def data_checks(pipe: Pipeline, per: Mapping[str, pd.DataFrame], inp: Inputs) -> dict[str, object]:
    """Month identity, listed exclusions, fills, rolls, marks, report ages and coverage."""
    tab = pipe.sig.table
    dec = list(tab.index)
    h1 = per["H1"]
    cal_months = sorted({pd.Period(d, freq="M") for d in inp.calendar})
    cal_last: dict[pd.Period, dt.date] = {}
    for d in inp.calendar:
        cal_last[pd.Period(d, freq="M")] = d
    if [cal_last[m] for m in cal_months] != dec:
        msg = "decisions differ from the last calendar session of each month"
        raise AssertionError(msg)
    listed = [str(dec[-1])]
    n_dev = int((h1["window"] == "development").sum())
    n_val = int((h1["window"] == "validation").sum())
    if len(dec) != n_dev + n_val + len(listed):
        msg = "a month was dropped silently"
        raise AssertionError(msg)
    late = {
        r: {str(d): str(f) for d, f in zip(dec, pipe.variants[v].execution, strict=True) if d != f}
        for r, v in (("ZN", "H1"), ("ZT", "S2"), ("ZF", "S5"))
    }
    oi = inp.oi
    study_oi = oi.loc[oi["decision_date"] >= STUDY_START].dropna(subset=["open_interest"])
    age = np.array(
        [
            (d - r).days
            for d, r in zip(study_oi["decision_date"], study_oi["report_date"], strict=True)
        ]
    )
    lv = wide(oi, "decision_date", "report_date")
    repeat = int(sum((lv[c].notna() & (lv[c] == lv[c].shift(1))).sum() for c in COMMODITIES))
    entered = pipe.sig.entered
    entry = {
        r: str(entered.index[entered[r].to_numpy()][0])
        for r in [*COMMODITIES, "ZT", "ZF", "ZN", "ZB", "UB"]
    }
    cme_age = pipe.sig.cme_age[list(COMMODITIES)].to_numpy().ravel()
    cme_age = cme_age[np.isfinite(cme_age)]
    cm = inp.cmarks
    return {
        "month_identity": f"{len(dec)} decisions 2010-06..2022-12 = {n_dev} development + "
        f"{n_val} validation + {len(listed)} listed",
        "months_listed": {"last_decision_no_next_mark_in_extract": listed},
        "decisions_filled_at_a_later_session": late,
        "sessions_without_mark": {r: len(pipe.series[r].no_mark) for r in TRADE_ROOTS},
        "returns_spanning_an_unmarked_session": {
            r: int((pipe.series[r].span > 1).sum()) for r in TRADE_ROOTS
        },
        "returns_missing_inside_grid": {
            r: int(pipe.series[r].ret_bp.iloc[1:].isna().sum()) for r in TRADE_ROOTS
        },
        "rolls": {r: int(pipe.series[r].roll.sum()) for r in TRADE_ROOTS},
        "months_with_a_roll_h1": int(h1["roll"].sum()),
        "cftc_report_age_days_study": {
            "median": float(np.median(age)),
            "min": int(age.min()),
            "max": int(age.max()),
        },
        "cftc_commodity_root_months_reusing_previous_report": repeat,
        "cftc_root_entry_decision": entry,
        "commodity_return_z_missing_after_start_position_held": [
            str(d)
            for d, z, a in zip(
                dec,
                tab["z_ret"],
                [*per["B_commodity_return"]["active"].tolist(), True],
                strict=True,
            )
            if a and not np.isfinite(z)
        ],
        "h1_first_z_decision": str(
            next(d for d, z in zip(dec, tab["z_h1"], strict=True) if np.isfinite(z))
        ),
        "cme_oi_age_days_study": {
            "median": float(np.median(cme_age)),
            "max": float(cme_age.max()),
        },
        "commodity_marks": {
            "rows": len(cm),
            "missing": int(cm["close"].isna().sum()),
            "fallback_share": float(cm["used_fallback"].mean()),
        },
        "monthly_sum_of_daily_vs_compounded_no_roll_months_bp": compounding_gap(
            pipe.series["ZN"], per["B_always_long"], marks_of(inp.bars["ZN"])
        ),
        "ticks_used_32nds": {
            r: sorted({round(float(t) * 32, 4) for t in pipe.series[r].tick.dropna()})
            for r in TRADE_ROOTS
        },
    }


def kill_criteria(rep: Mapping[str, Mapping[str, object]]) -> dict[str, object]:
    """Pre-registered kill criteria 1-2 (3 is procedural)."""
    dv, va = rep["development"], rep["validation"]
    k1 = not (num(dv, "mean_net_bp") <= 0 or num(dv, "nw_t_net") < 1.5)
    k2 = num(va, "mean_net_bp") > 0
    return {
        "1_development": {
            "rule": "mean monthly net <= 0 or NW t < 1.5 -> reject",
            "mean_net_bp": dv["mean_net_bp"],
            "nw_t": dv["nw_t_net"],
            "verdict": "pass" if k1 else "reject",
        },
        "2_validation": {
            "rule": "mean monthly net <= 0 -> reject",
            "mean_net_bp": va["mean_net_bp"],
            "nw_t": va["nw_t_net"],
            "verdict": "pass" if k2 else "reject",
        },
        "3_l1_to_l2": "only if 1 and 2 pass: Grok and Antigravity blind studies, then one holdout",
        "overall": "pass development and validation (L1 -> L2)" if k1 and k2 else "reject",
    }


# ---------------------------------------------------------------------------------------- main
def load_inputs() -> Inputs:
    """Read every input once through ``ustalpha.studies.coi1``."""
    calendar = sorted(coi1.sessions()["session_date"].tolist())
    prepared = {r: prepare_bars(r) for r in TRADE_ROOTS}
    return Inputs(
        bars={r: b[0] for r, b in prepared.items()},
        fronts={r: b[1] for r, b in prepared.items()},
        calendar=calendar,
        oi=coi1.monthly_oi(),
        daily=coi1.daily_oi(),
        cmarks=coi1.month_end_marks(),
        gsw=coi1.gsw()[["available_at", "SVENY10"]],
    )


def results_of(
    pipe: Pipeline, per: Mapping[str, pd.DataFrame], inp: Inputs, ticks: TickBook, code: str
) -> dict[str, object]:
    """The full results document."""
    rep = per_window(per["H1"])
    dev = {
        n: p.loc[(p["window"] == "development") & p["active"], "net"].to_numpy()
        for n, p in per.items()
    }
    trial_srs = [float(x.mean() / x.std(ddof=1)) for x in dev.values()]
    return {
        "study": "COI-1",
        "researcher": "claude",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "units": "per month: yield bp per unit (one unit = USD 3k DV01; x 3,000 = USD); net = "
        "gross - desk-v1 cost at USD 3k DV01 per order",
        "h1": rep,
        "benchmark_always_long": per_window(per["B_always_long"]),
        "benchmark_commodity_return": per_window(per["B_commodity_return"]),
        "h1_minus_commodity_return": difference(per["H1"], per["B_commodity_return"]),
        "h1_minus_always_long": difference(per["H1"], per["B_always_long"]),
        "diagnostics": diagnostics(per, pipe.sig),
        "secondary_development": secondary_tests(per),
        "deflated_sharpe_h1_development": deflated_sharpe(dev["H1"], trial_srs),
        "kill_criteria": kill_criteria(rep),
        "n_variants_evaluated": len(per),
        "causality_check": causality_check(inp, ticks, pipe),
        "data_checks": data_checks(pipe, per, inp),
        "months": month_table(per),
    }


def main() -> None:
    """Run the study and write results.json and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    inp = load_inputs()
    ids = {int(i) for b in inp.bars.values() for i in b["instrument_id"].unique()}
    ticks = load_ticks(ids)
    table = desk_cost.load(coi1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in TRADE_ROOTS}  # never written out
    pipe = run_pipeline(inp, ticks)
    per = {
        name: periods(simulate(pipe.series[v.root], v.path, cost[v.root]), v)
        for name, v in pipe.variants.items()
    }
    results = results_of(pipe, per, inp, ticks, code)
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=float) + "\n")
    rows = trial_rows(per, code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    rep = per_window(per["H1"])
    keys = ("months", "mean_abs_w", "share_long", "share_short", "mean_gross_bp", "mean_net_bp")
    sec = secondary_tests(per)
    brief = {
        "h1": {w: {k: rep[w][k] for k in (*keys, "nw_t_net")} for w in WINDOWS},
        "benchmarks": {
            b: {w: (s[w]["mean_net_bp"], s[w]["nw_t_net"], s[w]["months"]) for w in WINDOWS}
            for b, s in (
                ("always_long", per_window(per["B_always_long"])),
                ("commodity_return", per_window(per["B_commodity_return"])),
            )
        },
        "minus_commodity_return": difference(per["H1"], per["B_commodity_return"]),
        "kill": kill_criteria(rep)["overall"],
        "secondary": {
            k: (num(v, "mean_net_bp"), num(v, "nw_t_net"), num(v, "holm_p")) for k, v in sec.items()
        },
    }
    print(json.dumps(brief, indent=1, default=float))


if __name__ == "__main__":
    main()
