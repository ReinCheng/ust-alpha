#!/usr/bin/env python3
"""AUC-2 round-1 study (Claude): the multi-day long-end auction concession as a futures spread.

Usage (from the worktree root, ``USTALPHA_DATA_DIR`` pointing at the AUC-2 extract)::

    uv run --locked python research/signals/AUC-2/claude/study.py

Implements ``research/signals/AUC-2/README.md`` exactly; deviations are listed in ``REPORT.md``.

1. C1 marks (close of the 14:59 New York bar; fallback: the last bar starting 14:00-14:58 of the
   same session and contract) for every contract of ZF, ZN, ZB and UB on every session.
2. Session grid G: sessions on which the ZN front contract has a C1 mark.
3. Auctions in scope (30-year from 2010-06-07, 20-year from 2020-05-01, nominal fixed coupon),
   exclusions 1-7 in their order with the first reason per auction.
4. H1: short UB (30-year) or ZB (20-year) against ZN, DV01-neutral, C1 mark of G[i-5] to the C1
   mark of T = G[i]; one contract per leg per window (the front of the exit session).
5. Desk cost (``desk-v1``, four orders at USD 3k DV01) and the ``tick-v1`` stress.
6. Statistics per window (development and validation apart), benchmarks (a)-(d), diagnostics,
   the six-test secondary family (Holm, one-sided), deflated Sharpe, kill criteria, causality
   checks (price corruption after each exit; auction-result corruption).

Outputs (this folder): ``results.json``, ``events.csv``, ``trials.jsonl``, ``steps_auc2.png``.
No raw prices or volumes are written; only dates, contracts, positions and derived returns.
"""

import datetime as dt
import hashlib
import json
import math
from bisect import bisect_right
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import auc2

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = ZoneInfo("America/New_York")
RUN_ID = "claude-r1-20261205"
COST_ID = "desk-v1"
DECISION_K = 3.0  # USD k DV01 per order: the only size at which desk-cost results are reported
UNIT_USD = 3_000.0  # USD per bp per unit (USD 3k DV01 per leg)
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "TN": 8.4, "ZB": 13.5, "UB": 18.5}
CONTRACT_POINT_USD = {"ZF": 1_000.0, "ZN": 1_000.0, "ZB": 1_000.0, "UB": 1_000.0}
FEE_USD_RT = 2.50  # tick-v1: USD per contract per round trip
PRICE_ROOTS = ("ZF", "ZN", "ZB", "UB")
MARK_MINUTE = 14 * 60 + 59
FALLBACK_FIRST = 14 * 60
H1_MAP = {"30-Year": "UB", "20-Year": "ZB"}
SWAP_MAP = {"30-Year": "ZB", "20-Year": "UB"}
SCOPE_FROM = {"30-Year": dt.date(2010, 6, 7), "20-Year": dt.date(2020, 5, 1)}
WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
DEV_HALVES: dict[str, tuple[dt.date, dt.date]] = {
    "development_2010_2014": (dt.date(2010, 6, 7), dt.date(2014, 12, 31)),
    "development_2015_2018": (dt.date(2015, 1, 1), dt.date(2018, 12, 31)),
}
EXTRACT_END = dt.date(2022, 12, 31)
RESULT_COLUMNS = (
    "total_tendered",
    "total_accepted",
    "bid_to_cover_ratio",
    "high_yield",
    "high_discnt_margin",
    "avg_med_yield",
    "low_yield",
    "int_rate",
    "primary_dealer_accepted",
    "direct_bidder_accepted",
    "indirect_bidder_accepted",
    "soma_accepted",
)
REASONS = {
    1: "offering below USD 1bn",
    2: "closing time not 01:00 PM",
    3: "no ZN mark on auction day",
    4: "FOMC statement in window",
    5: "month-end session in window",
    6: "data-quality exclude in window",
    7: "no C1 mark for a leg contract at entry or exit",
}
SEED = 20261205


# --------------------------------------------------------------------------------------------
# Data: marks, fronts, grid, calendars
# --------------------------------------------------------------------------------------------


def c1_marks(bars: pd.DataFrame, root: str) -> pd.DataFrame:
    """C1 marks of every contract on every session of one root (contract points).

    The mark is the close of the bar starting 14:59 New York on the session date; fallback, the
    close of the last bar starting 14:00-14:58 on that date. The value on session s uses only bars
    that end by 15:00 on s.
    """
    ny = bars["ts"].dt.tz_convert(NY)
    sess = pd.to_datetime(bars["session_date"])
    minute = ny.dt.hour * 60 + ny.dt.minute
    same_day = ny.dt.tz_localize(None).dt.normalize() == sess
    keep = same_day & minute.between(FALLBACK_FIRST, MARK_MINUTE)
    sub = pd.DataFrame(
        {
            "session_date": sess[keep],
            "instrument_id": bars.loc[keep, "instrument_id"].astype("int64"),
            "symbol": bars.loc[keep, "symbol"].astype(str),
            "minute": minute[keep],
            "mark": bars.loc[keep, "close"].astype(float),
        }
    )
    if sub.duplicated(["session_date", "instrument_id", "minute"]).any():
        msg = f"{root}: duplicate 1-minute bars for a contract"
        raise ValueError(msg)
    prim = sub[sub["minute"] == MARK_MINUTE].assign(kind="c1")
    fb = (
        sub[sub["minute"] < MARK_MINUTE]
        .sort_values("minute")
        .groupby(["session_date", "instrument_id"])
        .tail(1)
        .assign(kind="fallback")
    )
    out = pd.concat([prim, fb]).drop_duplicates(["session_date", "instrument_id"], keep="first")
    return out.assign(root=root).drop(columns="minute").reset_index(drop=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """One C1 mark: contract points, its kind and the contract symbol."""

    price: float
    kind: str
    symbol: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Context:
    """Everything the rules read: marks, fronts, the grid G and the calendars."""

    marks: Mapping[tuple[str, pd.Timestamp, int], Mark]
    front: Mapping[tuple[str, pd.Timestamp], tuple[int, str]]
    grid: Sequence[pd.Timestamp]
    gidx: Mapping[pd.Timestamp, int]
    month_end: frozenset[pd.Timestamp]
    fomc: Sequence[pd.Timestamp]
    quality: Sequence[tuple[pd.Timestamp, pd.Timestamp, str]]
    ticks: Mapping[tuple[int, str], Sequence[tuple[pd.Timestamp, pd.Timestamp, float]]]
    cost: Mapping[str, float]


def load_bars() -> dict[str, pd.DataFrame]:
    """The 1-minute bars of the price roots, cut to 14:00-14:59 New York (all a mark can use)."""
    out: dict[str, pd.DataFrame] = {}
    for root in PRICE_ROOTS:
        b = auc2.bars_1m(root)
        ny = b["ts"].dt.tz_convert(NY)
        minute = ny.dt.hour * 60 + ny.dt.minute
        out[root] = b.loc[
            minute.between(FALLBACK_FIRST, MARK_MINUTE),
            ["ts", "session_date", "instrument_id", "symbol", "close", "is_front"],
        ].reset_index(drop=True)
    return out


def front_map(rolls: pd.DataFrame) -> dict[tuple[str, pd.Timestamp], tuple[int, str]]:
    """Front contract (id, symbol) per root and session from the roll table."""
    r = rolls[rolls["root"].isin(PRICE_ROOTS)].dropna(subset=["front_id"])
    return {
        (str(root), pd.Timestamp(d)): (int(fid), str(sym))
        for root, d, fid, sym in zip(
            r["root"], r["session_date"], r["front_id"], r["front_symbol"], strict=True
        )
    }


def tick_table(
    instruments: pd.DataFrame,
) -> dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]]:
    """Tick size per (instrument id, symbol) with the dates the id was live (id + symbol + date)."""
    f = instruments[
        instruments["root"].isin(PRICE_ROOTS) & (instruments["instrument_class"] == "F")
    ]
    out: dict[tuple[int, str], list[tuple[pd.Timestamp, pd.Timestamp, float]]] = {}
    for iid, sym, a, b, tick in zip(
        f["instrument_id"],
        f["raw_symbol"],
        f["first_seen"],
        f["last_seen"],
        f["min_price_increment"],
        strict=True,
    ):
        out.setdefault((int(iid), str(sym)), []).append(
            (pd.Timestamp(a).normalize(), pd.Timestamp(b).normalize(), float(tick))
        )
    return out


def fomc_statements(fomc: pd.DataFrame) -> list[pd.Timestamp]:
    """Statement and unscheduled-statement dates, sorted."""
    s = fomc[fomc["kind"].isin(["statement", "unscheduled_statement"])]
    return sorted(pd.Timestamp(d) for d in s["date"])


def quality_rows() -> list[tuple[pd.Timestamp, pd.Timestamp, str]]:
    """Exclude rows of ``configs/data_quality.csv`` that apply to 1-minute bars, dated pre-2023."""
    q = pd.read_csv(REPO / "configs" / "data_quality.csv", dtype=str)
    q = q[(q["action"] == "exclude") & q["schema"].isin(["*", "ohlcv-1m"])]
    q = q[pd.to_datetime(q["date_from"]) <= pd.Timestamp(EXTRACT_END)]
    return [
        (pd.Timestamp(a), pd.Timestamp(b), str(r))
        for a, b, r in zip(q["date_from"], q["date_to"], q["root"], strict=True)
    ]


def build_context(
    bars: Mapping[str, pd.DataFrame],
    rolls: pd.DataFrame,
    instruments: pd.DataFrame,
    fomc: pd.DataFrame,
    cost: Mapping[str, float],
) -> Context:
    """Marks, fronts, the grid G (ZN front has a C1 mark) and the calendars."""
    front = front_map(rolls)
    allm = pd.concat([c1_marks(bars[r], r) for r in PRICE_ROOTS], ignore_index=True)
    marks = {
        (str(root), pd.Timestamp(d), int(iid)): Mark(price=float(p), kind=str(k), symbol=str(s))
        for root, d, iid, p, k, s in zip(
            allm["root"],
            allm["session_date"],
            allm["instrument_id"],
            allm["mark"],
            allm["kind"],
            allm["symbol"],
            strict=True,
        )
    }
    zn_sessions = sorted({d for (root, d) in front if root == "ZN"})
    grid = [d for d in zn_sessions if ("ZN", d, front["ZN", d][0]) in marks]
    gser = pd.Series(grid)
    month_end = frozenset(
        gser.groupby([gser.dt.year, gser.dt.month]).tail(3).tolist() if grid else []
    )
    return Context(
        marks=marks,
        front=front,
        grid=grid,
        gidx={d: i for i, d in enumerate(grid)},
        month_end=month_end,
        fomc=fomc_statements(fomc),
        quality=quality_rows(),
        ticks=tick_table(instruments),
        cost=cost,
    )


def in_scope_auctions(auctions: pd.DataFrame) -> pd.DataFrame:
    """Nominal fixed-coupon 30-year (from 2010-06-07) and 20-year (from 2020-05-01) auctions."""
    a = auctions[
        (auctions["inflation_index_security"] == "No")
        & (auctions["floating_rate"] == "No")
        & auctions["original_security_term"].isin(list(H1_MAP))
    ].copy()
    a["date"] = pd.to_datetime(a["auction_date"])
    start = a["original_security_term"].map(lambda t: pd.Timestamp(SCOPE_FROM[t]))
    a = a[(a["date"] >= start) & (a["date"] <= pd.Timestamp(EXTRACT_END))]
    return a.sort_values(["date", "original_security_term"]).reset_index(drop=True)


def window_of(d: pd.Timestamp) -> str:
    """Sample window of an auction date."""
    for name, (a, b) in WINDOWS.items():
        if pd.Timestamp(a) <= d <= pd.Timestamp(b):
            return name
    return "outside"


# --------------------------------------------------------------------------------------------
# Rules
# --------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One leg of a window: contract, entry and exit mark kinds, yield change (bp)."""

    root: str
    iid: int
    symbol: str
    kind_a: str
    kind_b: str
    dy_bp: float
    stress_bp: float
    rolled_inside: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """A traded window or the first reason it was not traded."""

    a: int
    b: int
    legs: tuple[Leg, ...] = ()
    reason: int | None = None
    detail: str = ""


def leg_return(ctx: Context, root: str, a: pd.Timestamp, b: pd.Timestamp) -> Leg | None:
    """Yield change of the contract that is front on exit session ``b``, C1 marks at a and b.

    Returns ``None`` when the contract has no C1 mark at a or b. Positive = yield up.
    """
    fr = ctx.front.get((root, b))
    if fr is None:
        return None
    iid, sym = fr
    ma, mb = ctx.marks.get((root, a, iid)), ctx.marks.get((root, b, iid))
    if ma is None or mb is None:
        return None
    if ma.symbol != sym or mb.symbol != sym:
        msg = f"{root} {iid}: symbol mismatch {ma.symbol}/{mb.symbol} vs front {sym}"
        raise ValueError(msg)
    dur = DURATION[root]
    dy = -1e4 * (mb.price - ma.price) / ma.price / dur
    tick = tick_on(ctx, iid, sym, a)
    stress = (
        1e4 * tick / ma.price + 1e4 * FEE_USD_RT / (CONTRACT_POINT_USD[root] * ma.price)
    ) / dur
    fa = ctx.front.get((root, a))
    return Leg(
        root=root,
        iid=iid,
        symbol=sym,
        kind_a=ma.kind,
        kind_b=mb.kind,
        dy_bp=dy,
        stress_bp=stress,
        rolled_inside=fa is None or fa[0] != iid,
    )


def tick_on(ctx: Context, iid: int, sym: str, d: pd.Timestamp) -> float:
    """Tick of a contract on a date, matched on instrument id, symbol and date."""
    rows = [t for a, b, t in ctx.ticks.get((iid, sym), []) if a <= d <= b]
    if len(rows) != 1:
        msg = f"tick lookup for {iid} {sym} on {d.date()}: {len(rows)} matches"
        raise ValueError(msg)
    return rows[0]


def screen(ctx: Context, a: int, b: int, roots: Sequence[str]) -> tuple[int | None, str]:
    """Exclusions 4-6 of definition 4 on the window (G[a], G[b]]: first reason or ``None``."""
    da, db = ctx.grid[a], ctx.grid[b]
    k = bisect_right(ctx.fomc, da)
    if k < len(ctx.fomc) and ctx.fomc[k] <= db:
        return 4, f"FOMC {ctx.fomc[k].date()}"
    me = [ctx.grid[j] for j in range(a + 1, b + 1) if ctx.grid[j] in ctx.month_end]
    if me:
        return 5, f"month-end session {me[0].date()}"
    sess = ctx.grid[a : b + 1]
    for qa, qb, qr in ctx.quality:
        if (qr == "*" or qr in roots) and any(qa <= s <= qb for s in sess):
            return 6, f"quality {qa.date()}..{qb.date()} ({qr})"
    return None, ""


def spread_window(
    ctx: Context, a: int, b: int, roots: Sequence[str], *, screen_window: tuple[int, int] | None
) -> Window:
    """Evaluate one window: exclusions 4-6 (on ``screen_window``, default (a, b)), then marks."""
    if a < 0 or b >= len(ctx.grid):
        return Window(a=a, b=b, reason=7, detail="window runs outside the extract's grid")
    sa, sb = screen_window or (a, b)
    if sa < 0:
        return Window(a=a, b=b, reason=7, detail="window runs outside the extract's grid")
    reason, detail = screen(ctx, sa, sb, roots)
    if reason is not None:
        return Window(a=a, b=b, reason=reason, detail=detail)
    legs: list[Leg] = []
    for r in roots:
        leg = leg_return(ctx, r, ctx.grid[a], ctx.grid[b])
        if leg is None:
            return Window(a=a, b=b, reason=7, detail=f"{r} contract has no C1 mark")
        legs.append(leg)
    return Window(a=a, b=b, legs=tuple(legs))


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """A spread rule relative to the auction session index i (H1 and the secondaries)."""

    cid: str
    entry: int
    exit: int
    mapping: Mapping[str, str]
    hedge: str | None
    sign: float = 1.0  # +1: short the long-end leg, long the hedge; -1 the reverse
    screen_as_h1: bool = False  # exclusions 4-6 on H1's window (secondary 6)


H1 = Rule(cid="AUC-2/H1/base", entry=-5, exit=0, mapping=H1_MAP, hedge="ZN")
S1 = Rule(cid="AUC-2/S1/post-rebound", entry=0, exit=5, mapping=H1_MAP, hedge="ZN", sign=-1.0)
S3 = Rule(cid="AUC-2/S3/zf-hedge", entry=-5, exit=0, mapping=H1_MAP, hedge="ZF")
S4 = Rule(cid="AUC-2/S4/swap-map", entry=-5, exit=0, mapping=SWAP_MAP, hedge="ZN")
S5 = Rule(cid="AUC-2/S5/outright", entry=-5, exit=0, mapping=H1_MAP, hedge=None)
S6 = Rule(cid="AUC-2/S6/pre-day", entry=-5, exit=-1, mapping=H1_MAP, hedge="ZN", screen_as_h1=True)
BD = Rule(
    cid="AUC-2/B/zf-zn", entry=-5, exit=0, mapping={"30-Year": "ZF", "20-Year": "ZF"}, hedge="ZN"
)


def rule_roots(rule: Rule, tenor: str) -> tuple[str, ...]:
    """Roots of a rule for one tenor: (long-end leg[, hedge])."""
    lead = rule.mapping[tenor]
    return (lead,) if rule.hedge is None else (lead, rule.hedge)


def gross_of(legs: Sequence[Leg], sign: float) -> float:
    """Spread P&L in yield bp per unit: sign * (dy_lead - dy_hedge); outright: sign * dy_lead."""
    g = legs[0].dy_bp - (legs[1].dy_bp if len(legs) > 1 else 0.0)
    return sign * g


def pre_exclusion(ctx: Context, row: Mapping[str, Any]) -> tuple[int | None, str, int | None]:
    """Exclusions 1-3 (offering, closing time, auction date in G): reason, detail, index of T."""
    if float(row["offering_amt"]) < 1e9:
        return 1, f"offering {float(row['offering_amt']):,.0f}", None
    if str(row["closing_time_comp"]).strip() != "01:00 PM":
        return 2, f"closing {row['closing_time_comp']}", None
    i = ctx.gidx.get(pd.Timestamp(row["date"]))
    if i is None:
        return 3, "auction date not in G", None
    return None, "", i


def run_rule(ctx: Context, auctions: pd.DataFrame, rule: Rule) -> pd.DataFrame:
    """One row per in-scope auction: kept (gross, cost, stress) or the first exclusion reason."""
    rows: list[dict[str, Any]] = []
    for row in auctions.to_dict("records"):
        tenor = str(row["original_security_term"])
        roots = rule_roots(rule, tenor)
        rec: dict[str, Any] = {
            "auction_date": pd.Timestamp(row["date"]).date().isoformat(),
            "tenor": tenor,
            "reopening": row["reopening"],
            "window": window_of(pd.Timestamp(row["date"])),
            "lead_root": roots[0],
            "hedge_root": roots[1] if len(roots) > 1 else "",
        }
        reason, detail, i = pre_exclusion(ctx, row)
        win: Window | None = None
        if i is not None:
            sw = (i + H1.entry, i + H1.exit) if rule.screen_as_h1 else None
            win = spread_window(ctx, i + rule.entry, i + rule.exit, roots, screen_window=sw)
            reason, detail = win.reason, win.detail
        rec |= {"reason_code": reason, "reason": REASONS.get(reason or 0, "kept"), "detail": detail}
        if win is not None and win.a >= 0 and win.b < len(ctx.grid):
            rec |= {
                "entry_session": ctx.grid[win.a].date().isoformat(),
                "exit_session": ctx.grid[win.b].date().isoformat(),
            }
        if win is not None and win.reason is None:
            rec |= trade_fields(ctx, win, rule)
        rows.append(rec)
    out = pd.DataFrame(rows)
    out["kept"] = out["reason_code"].isna()
    return out


def trade_fields(ctx: Context, win: Window, rule: Rule) -> dict[str, Any]:
    """Contracts, positions, per-leg yield changes, gross, desk cost, stress and net (bp, USD)."""
    legs = win.legs
    g = gross_of(legs, rule.sign)
    cost = sum(2.0 * ctx.cost[leg.root] for leg in legs)
    stress = sum(leg.stress_bp for leg in legs)
    lead_pos = -UNIT_USD * rule.sign
    out: dict[str, Any] = {
        "lead_contract": legs[0].symbol,
        "lead_dv01_usd": lead_pos,
        "dy_lead_bp": legs[0].dy_bp,
        "lead_marks": f"{legs[0].kind_a}/{legs[0].kind_b}",
        "gross_bp": g,
        "cost_bp": cost,
        "net_bp": g - cost,
        "stress_bp": stress,
        "net_stress_bp": g - stress,
        "net_usd": UNIT_USD * (g - cost),
        "rolled_inside": any(leg.rolled_inside for leg in legs),
    }
    if len(legs) > 1:
        out |= {
            "hedge_contract": legs[1].symbol,
            "hedge_dv01_usd": -lead_pos,
            "dy_hedge_bp": legs[1].dy_bp,
            "hedge_marks": f"{legs[1].kind_a}/{legs[1].kind_b}",
        }
    return out


# --------------------------------------------------------------------------------------------
# Statistics
# --------------------------------------------------------------------------------------------


def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def long_run_var(x: npt.NDArray[np.float64], lag: int) -> float:
    """Bartlett long-run variance of a series (demeaned inside)."""
    e = x - x.mean()
    n = len(e)
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return s


def nw_t(x: Iterable[float], lag: int | None = None) -> float:
    """Newey-West t of the mean of a series in its given (date) order; NaN under 5 obs."""
    v = np.asarray(list(x), dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 5:
        return math.nan
    s = long_run_var(v, nw_lag(n) if lag is None else lag)
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def ols_hac(y: npt.NDArray[np.float64], x: npt.NDArray[np.float64]) -> dict[str, float]:
    """OLS of y on [1, x] with Newey-West (Bartlett) standard errors; intercept, slope, t, R2."""
    n = len(y)
    xm = np.column_stack([np.ones(n), x])
    xtx_inv = np.linalg.inv(xm.T @ xm)
    beta = xtx_inv @ xm.T @ y
    u = y - xm @ beta
    sc = xm * u[:, None]
    lag = nw_lag(n)
    s = sc.T @ sc
    for k in range(1, lag + 1):
        g = sc[k:].T @ sc[:-k]
        s += (1 - k / (lag + 1)) * (g + g.T)
    v = xtx_inv @ s @ xtx_inv
    r2 = 1 - float(u @ u) / float(((y - y.mean()) ** 2).sum())
    return {
        "n": n,
        "intercept_bp": float(beta[0]),
        "intercept_t": float(beta[0] / math.sqrt(v[0, 0])),
        "slope": float(beta[1]),
        "slope_t": float(beta[1] / math.sqrt(v[1, 1])),
        "r2": r2,
    }


def years_of(span: tuple[dt.date, dt.date]) -> float:
    """Length of a date span in years."""
    return ((span[1] - span[0]).days + 1) / 365.25


def basic(x: Sequence[float] | npt.NDArray[np.float64]) -> dict[str, float]:
    """n, mean, median, sd, hit rate and NW t of a series in date order."""
    v = np.asarray(x, dtype=float)
    if len(v) == 0:
        return {"n": 0}
    return {
        "n": len(v),
        "mean": float(v.mean()),
        "median": float(np.median(v)),
        "sd": float(v.std(ddof=1)) if len(v) > 1 else math.nan,
        "hit_rate": float((v > 0).mean()),
        "nw_t": nw_t(v),
    }


def summarize(ev: pd.DataFrame, span: tuple[dt.date, dt.date]) -> dict[str, Any]:
    """Headline statistics with concentration, by year, by tenor and the stress (kept events)."""
    ev = ev[ev["kept"]].sort_values("auction_date")
    if ev.empty:
        return {"n": 0}
    per_year = len(ev) / years_of(span)
    net = ev["net_bp"].to_numpy(float)
    out: dict[str, Any] = {
        "n": len(ev),
        "events_per_year": per_year,
        "by_tenor_n": ev["tenor"].value_counts().to_dict(),
        "new_issues": int((ev["reopening"] == "No").sum()),
        "reopenings": int((ev["reopening"] == "Yes").sum()),
        "gross": basic(ev["gross_bp"].to_numpy(float)),
        "mean_cost_bp": float(ev["cost_bp"].mean()),
        "net": basic(net),
        "net_usd_per_event": float(net.mean() * UNIT_USD),
        "net_usd_per_year": float(net.mean() * UNIT_USD * per_year),
        "sharpe_annual_net": float(net.mean() / net.std(ddof=1) * math.sqrt(per_year))
        if len(net) > 2
        else math.nan,
        "stress_tick_v1": {
            "mean_stress_cost_bp": float(ev["stress_bp"].mean()),
            "net": basic(ev["net_stress_bp"].to_numpy(float)),
        },
        "concentration": concentration(ev),
        "by_year": by_group(ev, ev["auction_date"].str[:4]),
        "by_tenor": by_group(ev, ev["tenor"]),
    }
    return out


def concentration(ev: pd.DataFrame) -> dict[str, Any]:
    """Best and worst event (net), the mean without each, and the leave-one-year-out t range."""
    net = ev["net_bp"].to_numpy(float)
    ib, iw = int(np.argmax(net)), int(np.argmin(net))
    years = ev["auction_date"].str[:4].to_numpy()
    loyo = {y: nw_t(net[years != y]) for y in sorted(set(years))}
    loyo_mean = {y: float(net[years != y].mean()) for y in sorted(set(years))}
    return {
        "best": {
            "date": ev["auction_date"].iloc[ib],
            "net_bp": float(net[ib]),
            "mean_without": float(np.delete(net, ib).mean()),
        },
        "worst": {
            "date": ev["auction_date"].iloc[iw],
            "net_bp": float(net[iw]),
            "mean_without": float(np.delete(net, iw).mean()),
        },
        "loyo_t_min": float(np.nanmin(list(loyo.values()))),
        "loyo_t_max": float(np.nanmax(list(loyo.values()))),
        "loyo_mean_min": min(loyo_mean.values()),
        "loyo_mean_max": max(loyo_mean.values()),
        "loyo_t": loyo,
    }


def concentration_of(ev: pd.DataFrame) -> dict[str, Any]:
    """Concentration of the kept rows of an event frame (``net_bp`` in date order)."""
    k = ev[ev["kept"]].sort_values("auction_date")
    return concentration(k) if len(k) > 2 else {}


def by_group(ev: pd.DataFrame, key: pd.Series) -> dict[str, dict[str, float]]:
    """n, mean gross, mean net and NW t (net) by a key."""
    return {
        str(k): {
            "n": len(g),
            "mean_gross_bp": float(g["gross_bp"].mean()),
            "mean_net_bp": float(g["net_bp"].mean()),
            "nw_t_net": nw_t(g["net_bp"]),
        }
        for k, g in ev.groupby(key, sort=True)
    }


def one_sided_p(t: float, n: int) -> float:
    """One-sided p of a positive mean from a t statistic (Student t, n-1 df)."""
    return float(stats.t.sf(t, df=max(n - 1, 1))) if math.isfinite(t) else 1.0


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values."""
    pv = np.asarray(p, dtype=float)
    m = len(pv)
    order = np.argsort(pv)
    adj = np.maximum.accumulate(np.minimum(1.0, (m - np.arange(m)) * pv[order]))
    out = np.empty(m)
    out[order] = adj
    return [float(v) for v in out]


def deflated_sharpe(x: npt.NDArray[np.float64], n_trials: int, sr_sd: float) -> dict[str, float]:
    """Deflated Sharpe ratio (Bailey and Lopez de Prado 2014) of a per-event series."""
    n = len(x)
    sr = float(x.mean() / x.std(ddof=1))
    sk = float(stats.skew(x))
    ku = float(stats.kurtosis(x, fisher=False))
    gamma = 0.5772156649015329
    sr0 = (
        sr_sd
        * (
            (1 - gamma) * stats.norm.ppf(1 - 1 / n_trials)
            + gamma * stats.norm.ppf(1 - 1 / (n_trials * math.e))
        )
        if n_trials > 1
        else 0.0
    )
    den = math.sqrt(1 - sk * sr + (ku - 1) / 4 * sr**2)

    def psr(star: float) -> float:
        return float(stats.norm.cdf((sr - star) * math.sqrt(n - 1) / den))

    return {
        "n": n,
        "sr_per_event": sr,
        "skew": sk,
        "kurtosis": ku,
        "n_trials": n_trials,
        "sr_trials_sd": sr_sd,
        "sr0": float(sr0),
        "psr_vs_0": psr(0.0),
        "dsr": psr(float(sr0)),
    }


# --------------------------------------------------------------------------------------------
# Benchmarks and diagnostics
# --------------------------------------------------------------------------------------------


def auction_span(ctx: Context, auctions: pd.DataFrame) -> set[int]:
    """Grid indices G[k-4..k] of every in-scope auction (kept or not); off-grid maps forward."""
    span: set[int] = set()
    for d in auctions["date"]:
        k = bisect_right(ctx.grid, pd.Timestamp(d) - pd.Timedelta(days=1))  # first G >= date
        span.update(range(max(k - 4, 0), k + 1))
    return span


def in_window(ctx: Context, a: int, b: int, name: str) -> bool:
    """True if G[a] and G[b] both lie in sample window ``name`` (and inside the grid)."""
    if a < 0 or b >= len(ctx.grid):
        return False
    lo, hi = WINDOWS[name]
    return pd.Timestamp(lo) <= ctx.grid[a] and ctx.grid[b] <= pd.Timestamp(hi)


def matched_weeks(
    ctx: Context, auctions: pd.DataFrame, h1: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Benchmark (b): the H1 spread over (G[i-15], G[i-10]] and (G[i+5], G[i+10]] per event."""
    span = auction_span(ctx, auctions)
    rows, ctrl_rows = [], []
    for e in h1[h1["kept"]].to_dict("records"):
        i = ctx.gidx[pd.Timestamp(e["auction_date"])]
        roots = (e["lead_root"], "ZN")
        vals = []
        for side, (a, b) in (("pre", (i - 15, i - 10)), ("post", (i + 5, i + 10))):
            why = control_invalid(ctx, a, b, roots, span=span, window=e["window"])
            g = math.nan
            if not why:
                w = spread_window(ctx, a, b, roots, screen_window=None)
                if w.reason is None:
                    g = gross_of(w.legs, 1.0)
                    vals.append(g)
                else:
                    why = REASONS[w.reason]
            ctrl_rows.append(
                {
                    "auction_date": e["auction_date"],
                    "side": side,
                    "valid": not why,
                    "why": why or "valid",
                    "gross_bp": g,
                }
            )
        rows.append(
            {
                "auction_date": e["auction_date"],
                "window": e["window"],
                "tenor": e["tenor"],
                "n_controls": len(vals),
                "control_gross_bp": float(np.mean(vals)) if vals else math.nan,
                "h1_gross_bp": e["gross_bp"],
                "cost_bp": e["cost_bp"],
            }
        )
    out = pd.DataFrame(rows)
    out["diff_bp"] = out["h1_gross_bp"] - out["control_gross_bp"]
    return out, pd.DataFrame(ctrl_rows)


def control_invalid(
    ctx: Context, a: int, b: int, roots: Sequence[str], *, span: set[int], window: str
) -> str:
    """Why a control window (G[a], G[b]] is invalid ('' if valid before the mark check)."""
    if not in_window(ctx, a, b, window):
        return "outside the event's sample window or the extract"
    if any(j in span for j in range(a + 1, b + 1)):
        return "overlaps an auction span"
    reason, _ = screen(ctx, a, b, roots)
    return REASONS[reason] if reason is not None else ""


def static_carry(ctx: Context, window: str, lead: str, hedge: str = "ZN") -> dict[str, Any]:
    """Benchmark (c): the spread over every five-session window (G[j-5], G[j]] in the window."""
    g = []
    n_all = 0
    for j in range(5, len(ctx.grid)):
        if not in_window(ctx, j - 5, j, window):
            continue
        n_all += 1
        w = spread_window(ctx, j - 5, j, (lead, hedge), screen_window=None)
        if w.reason is None:
            g.append(gross_of(w.legs, 1.0))
    v = np.asarray(g)
    cost = 2.0 * (ctx.cost[lead] + ctx.cost[hedge])
    return {
        "legs": f"{lead}-{hedge}",
        "n_windows": len(v),
        "n_candidate_windows": n_all,
        "mean_gross_bp": float(v.mean()),
        "mean_net_bp": float(v.mean() - cost),
        "nw_t_gross_lag5plus": nw_t(v, max(nw_lag(len(v)), 5)),
        "note": "overlapping windows; NW lag at least 5",
    }


def steps(ctx: Context, h1: pd.DataFrame) -> pd.DataFrame:
    """Per-step spread return G[i-k-1] -> G[i-k], k = 4..0, on the H1 window contracts."""
    rows = []
    for e in h1[h1["kept"]].to_dict("records"):
        i = ctx.gidx[pd.Timestamp(e["auction_date"])]
        rec: dict[str, Any] = {
            "auction_date": e["auction_date"],
            "window": e["window"],
            "tenor": e["tenor"],
        }
        for k in range(4, -1, -1):
            a, b = ctx.grid[i - k - 1], ctx.grid[i - k]
            vals = []
            for r in (e["lead_root"], "ZN"):
                iid = ctx.front[r, ctx.grid[i]][0]
                ma, mb = ctx.marks.get((r, a, iid)), ctx.marks.get((r, b, iid))
                vals.append(
                    math.nan
                    if ma is None or mb is None
                    else -1e4 * (mb.price - ma.price) / ma.price / DURATION[r]
                )
            rec[f"step_T-{k}" if k else "step_T"] = vals[0] - vals[1]
        rows.append(rec)
    return pd.DataFrame(rows)


def step_summary(st: pd.DataFrame) -> dict[str, Any]:
    """Mean, NW t and n of each step; the sum of step means."""
    cols = [c for c in st.columns if c.startswith("step_")]
    out = {
        c: {
            "mean_bp": float(st[c].mean()),
            "nw_t": nw_t(st[c].dropna()),
            "n": int(st[c].notna().sum()),
        }
        for c in cols
    }
    return {"steps": out, "sum_of_step_means_bp": float(sum(v["mean_bp"] for v in out.values()))}


def other_auction_inside(
    ctx: Context, h1: pd.DataFrame, others: pd.Series, *, include_t: bool
) -> pd.Series:
    """Per kept event: an auction of ``others`` dated in (G[i-5], T) or (G[i-5], T]."""
    ds = sorted(pd.Timestamp(d) for d in others)
    flags = []
    for e in h1[h1["kept"]].to_dict("records"):
        i = ctx.gidx[pd.Timestamp(e["auction_date"])]
        a, t = ctx.grid[i - 5], ctx.grid[i]
        flags.append(any(a < d < t or (include_t and d == t) for d in ds))
    return pd.Series(flags, index=h1[h1["kept"]].index)


def gsw_check(ctx: Context, h1: pd.DataFrame) -> dict[str, Any]:
    """Data check: H1 gross against the GSW zero-yield change of 30y minus 7y over the window."""
    g = auc2.gsw()
    g = g.assign(d=g["date"].dt.tz_convert(None).dt.normalize()).set_index("d")
    spread = ((g["SVENY30"] - g["SVENY07"]) * 100.0).dropna()
    xs, ys = [], []
    for e in h1[h1["kept"]].to_dict("records"):
        i = ctx.gidx[pd.Timestamp(e["auction_date"])]
        a, b = ctx.grid[i - 5], ctx.grid[i]
        if a in spread.index and b in spread.index:
            xs.append(float(spread[b] - spread[a]))
            ys.append(float(e["gross_bp"]))
    x, y = np.asarray(xs), np.asarray(ys)
    return {
        "n": len(x),
        "corr": float(np.corrcoef(x, y)[0, 1]),
        "slope": float(np.polyfit(x, y, 1)[0]),
        "note": "GSW end-of-day fitted zero yields, not the futures' CTDs: a sign and scale check",
    }


# --------------------------------------------------------------------------------------------
# Causality
# --------------------------------------------------------------------------------------------

KEY_COLS = [
    "auction_date",
    "reason_code",
    "entry_session",
    "exit_session",
    "lead_contract",
    "hedge_contract",
    "lead_dv01_usd",
    "hedge_dv01_usd",
    "gross_bp",
]


def causality_prices(
    bars: Mapping[str, pd.DataFrame],
    base: pd.DataFrame,
    auctions: pd.DataFrame,
    make_ctx: Callable[[Mapping[str, pd.DataFrame]], Context],
) -> dict[str, Any]:
    """Corrupt every price after each event's exit (15:00 on T) and rerun H1.

    The rows of auctions dated on or before the cut must be identical (status, sessions,
    contracts, positions and gross). Only the 14:00-14:59 bars can enter a mark, so the
    corruption of those bars is the corruption of all prices after the cut.
    """
    rng = np.random.default_rng(SEED)
    cuts = sorted(set(base.loc[base["exit_session"].notna(), "auction_date"]))
    failures: list[str] = []
    for d in cuts:
        cut = pd.Timestamp(f"{d} 15:00", tz=NY).tz_convert("UTC")
        bad = {}
        for r, b in bars.items():
            after = (b["ts"] >= cut).to_numpy()
            noise = rng.normal(0.0, 0.5, size=len(b)) * after
            bad[r] = b.assign(close=b["close"].to_numpy() + noise)
        rerun = run_rule(make_ctx(bad), auctions, H1)
        keep = base["auction_date"] <= d
        left = base.loc[keep, KEY_COLS].reset_index(drop=True)
        right = rerun.loc[keep, KEY_COLS].reset_index(drop=True)
        if not left.equals(right):
            failures.append(d)
    return {"cuts_tested": len(cuts), "failures": failures, "ok": not failures}


def causality_results(ctx: Context, auctions: pd.DataFrame, base: pd.DataFrame) -> dict[str, Any]:
    """Corrupt every auction-result column and show H1 is unchanged."""
    rng = np.random.default_rng(SEED + 1)
    bad = auctions.copy()
    for c in RESULT_COLUMNS:
        bad[c] = [f"{v:.4f}" for v in rng.uniform(0, 1e11, len(bad))]
    rerun = run_rule(ctx, bad, H1)
    cols = [*KEY_COLS, "net_bp"]
    same = base[cols].reset_index(drop=True).equals(rerun[cols].reset_index(drop=True))
    return {"columns": list(RESULT_COLUMNS), "h1_unchanged": bool(same)}


# --------------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------------


@dataclass(slots=True)
class Trials:
    """Collector of trials.jsonl records."""

    code: str
    rows: list[dict[str, Any]] = field(default_factory=list)

    def add(self, cid: str, sample: str, s: Mapping[str, Any], note: str = "") -> None:
        """Three records (net, gross, NW t of net) for one candidate and sample."""
        n = int(s.get("n", 0))
        status = "ok" if n > 0 else "failed"
        for metric, value, unit in (
            ("net_bp_per_event", s.get("net_mean"), "bp"),
            ("gross_bp_per_event", s.get("gross_mean"), "bp"),
            ("nw_t", s.get("net_t"), "t"),
        ):
            self.rows.append(
                {
                    "candidate_id": cid,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": value,
                    "unit": unit,
                    "n_obs": n,
                    "cost_id": COST_ID,
                    "code": self.code,
                    "status": status,
                    "note": note,
                }
            )


def flat(ev: pd.DataFrame) -> dict[str, Any]:
    """Short summary of kept events: n, gross mean, net mean, net NW t, per-event Sharpe."""
    k = ev[ev["kept"]].sort_values("auction_date")
    if k.empty:
        return {"n": 0}
    net = k["net_bp"].to_numpy(float)
    return {
        "n": len(k),
        "gross_mean": float(k["gross_bp"].mean()),
        "net_mean": float(net.mean()),
        "gross_t": nw_t(k["gross_bp"]),
        "net_t": nw_t(net),
        "sr_event": float(net.mean() / net.std(ddof=1)) if len(net) > 2 else math.nan,
    }


def exclusion_table(ev: pd.DataFrame) -> dict[str, dict[str, int]]:
    """In-scope auctions by window and first reason (kept included)."""
    t = ev.groupby(["window", "reason"]).size()
    return {w: {r: int(n) for (w2, r), n in t.items() if w2 == w} for w in ev["window"].unique()}


def json_default(o: Any) -> Any:
    """JSON encoder for numpy scalars and NaN-free floats."""
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.floating):
        return float(o)
    if isinstance(o, np.bool_):
        return bool(o)
    msg = f"not JSON serialisable: {type(o)}"
    raise TypeError(msg)


def clean(o: Any) -> Any:
    """Replace NaN and inf by None recursively."""
    if isinstance(o, dict):
        return {str(k): clean(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [clean(v) for v in o]
    if isinstance(o, float | np.floating) and not math.isfinite(float(o)):
        return None
    return o


def secondary_family(
    ctx: Context, auctions: pd.DataFrame, h1: pd.DataFrame
) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """Secondaries 1-6 (development tests; 6 also validation) with Holm one-sided p."""
    ev = {r.cid: run_rule(ctx, auctions, r) for r in (S1, S3, S4, S5, S6)}
    s1 = ev[S1.cid].set_index("auction_date")
    hh = h1.set_index("auction_date")
    both = hh["kept"] & s1["kept"]
    s2 = hh[["tenor", "reopening", "window"]].assign(
        kept=both,
        gross_bp=hh["gross_bp"] + s1["gross_bp"],
        cost_bp=hh["cost_bp"] + s1["cost_bp"],
        stress_bp=hh["stress_bp"] + s1["stress_bp"],
    )
    s2 = s2.assign(
        net_bp=s2["gross_bp"] - s2["cost_bp"], net_stress_bp=s2["gross_bp"] - s2["stress_bp"]
    ).reset_index()
    ev["AUC-2/S2/inverted-v"] = s2
    order = [
        "AUC-2/S1/post-rebound",
        "AUC-2/S2/inverted-v",
        "AUC-2/S3/zf-hedge",
        "AUC-2/S4/swap-map",
        "AUC-2/S5/outright",
        "AUC-2/S6/pre-day",
    ]
    dev = {c: flat(ev[c][ev[c]["window"] == "development"]) for c in order}
    p = [one_sided_p(dev[c]["net_t"], dev[c]["n"]) for c in order]
    adj = holm(p)
    fam = {
        c: {
            **dev[c],
            "p_one_sided": p[k],
            "p_holm": adj[k],
            "concentration": concentration_of(ev[c][ev[c]["window"] == "development"]),
        }
        for k, c in enumerate(order)
    }
    fam["AUC-2/S6/pre-day"]["validation"] = flat(ev[S6.cid][ev[S6.cid]["window"] == "validation"])
    return ev, fam


def kill_criteria(res: Mapping[str, Any]) -> dict[str, Any]:
    """Kill criteria 1-5 of section 7 and the round-1 verdict."""
    dev, val = res["h1"]["development"], res["h1"]["validation"]
    late = res["h1"]["development_2015_2018"]
    b = res["benchmarks"]["b_matched_weeks"]["development"]
    k1 = dev["net"]["mean"] > 0 and dev["net"]["nw_t"] >= 1.5
    k2 = late["net"]["mean"] > 0
    k3 = b["h1_minus_b_mean_bp"] > 0
    k4 = val["net"]["mean"] > 0
    k5 = dev["stress_tick_v1"]["net"]["mean"] > 0
    out = {
        "1_development_net_and_t": {
            "pass": k1,
            "mean_net_bp": dev["net"]["mean"],
            "nw_t": dev["net"]["nw_t"],
            "rule": "reject if mean <= 0 or t < 1.5",
        },
        "2_development_2015_2018": {
            "pass": k2,
            "mean_net_bp": late["net"]["mean"],
            "rule": "reject if mean <= 0",
        },
        "3_development_h1_minus_b": {
            "pass": k3,
            "mean_bp": b["h1_minus_b_mean_bp"],
            "nw_t": b["h1_minus_b_nw_t"],
            "rule": "reject if mean <= 0",
        },
        "4_validation_net": {
            "pass": k4,
            "mean_net_bp": val["net"]["mean"],
            "rule": "reject if mean <= 0",
        },
        "5_stress_tick_v1": {
            "pass": k5,
            "mean_net_bp": dev["stress_tick_v1"]["net"]["mean"],
            "rule": "if 1-4 pass and this <= 0: at most watch",
        },
    }
    if not (k1 and k2 and k3 and k4):
        failed = [k for k, v in out.items() if not v["pass"] and not k.startswith("5")]
        verdict = f"rejected (failed: {', '.join(failed)})"
    elif not k5:
        verdict = "watch (stress)"
    else:
        verdict = "passes round-1 gates 1-5; holdout pending (kill 6)"
    return {"criteria": out, "round1_verdict": verdict}


def h1_block(ctx: Context, auctions: pd.DataFrame, h1: pd.DataFrame) -> dict[str, Any]:
    """H1 per window, the development halves and the mark kinds."""
    kept = h1[h1["kept"]]
    out = {w: summarize(h1[h1["window"] == w], WINDOWS[w]) for w in WINDOWS}
    for name, span in DEV_HALVES.items():
        out[name] = summarize(in_span(h1, span), span)
    out["mark_kinds"] = {
        "lead": kept["lead_marks"].value_counts().to_dict(),
        "hedge": kept["hedge_marks"].value_counts().to_dict(),
    }
    out["grid_sessions"] = len(ctx.grid)
    out["in_scope"] = len(auctions)
    return out


def in_span(ev: pd.DataFrame, span: tuple[dt.date, dt.date]) -> pd.DataFrame:
    """Rows with auction date inside a span."""
    d = ev["auction_date"]
    return ev[(d >= span[0].isoformat()) & (d <= span[1].isoformat())]


def matched_block(mw: pd.DataFrame, ctrl: pd.DataFrame) -> dict[str, Any]:
    """Benchmark (b) per window: control mean, H1 - (b), its NW t and concentration."""
    bmw: dict[str, Any] = {}
    for w in WINDOWS:
        m = mw[(mw["window"] == w)]
        mm = m[m["n_controls"] > 0].sort_values("auction_date")
        cw = ctrl[ctrl["auction_date"].isin(m["auction_date"])]
        bmw[w] = {
            "events": len(m),
            "events_with_controls": len(mm),
            "events_without_controls": m.loc[m["n_controls"] == 0, "auction_date"].tolist(),
            "controls_valid": int(cw["valid"].sum()),
            "control_invalid_reasons": cw.loc[~cw["valid"], "why"].value_counts().to_dict(),
            "control_mean_gross_bp": float(mm["control_gross_bp"].mean()),
            "control_mean_net_bp": float((mm["control_gross_bp"] - mm["cost_bp"]).mean()),
            "control_nw_t_gross": nw_t(mm["control_gross_bp"]),
            "h1_gross_matched_bp": float(mm["h1_gross_bp"].mean()),
            "h1_minus_b_mean_bp": float(mm["diff_bp"].mean()),
            "h1_minus_b_nw_t": nw_t(mm["diff_bp"]),
            "h1_minus_b_concentration": concentration_of(
                mm.assign(kept=True, net_bp=mm["diff_bp"])
            ),
            "h1_net_minus_b_gross_mean_bp": float((mm["diff_bp"] - mm["cost_bp"]).mean()),
            "h1_net_minus_b_gross_nw_t": nw_t(mm["diff_bp"] - mm["cost_bp"]),
            "note": "H1 - (b) compares the same rule (same legs, same cost) in event and "
            "control weeks, so it equals the gross difference; the stricter H1 net - (b) "
            "gross is beside it",
        }
    return bmw


def carry_block(ctx: Context, kept: pd.DataFrame) -> dict[str, Any]:
    """Benchmark (c) per window: carry of each leg pair and H1 minus it (event tenor mix)."""
    carry: dict[str, Any] = {}
    for w in WINDOWS:
        kw = kept[kept["window"] == w].sort_values("auction_date")
        cw = {lead: static_carry(ctx, w, lead) for lead in sorted(set(kw["lead_root"]))}
        diff = kw["gross_bp"] - kw["lead_root"].map({k: v["mean_gross_bp"] for k, v in cw.items()})
        carry[w] = {
            "by_legs": cw,
            "h1_minus_c_mean_bp": float(diff.mean()),
            "h1_minus_c_nw_t": nw_t(diff),
        }
    return carry


def diagnostics_block(
    ctx: Context, raw: pd.DataFrame, auctions: pd.DataFrame, h1: pd.DataFrame, st: pd.DataFrame
) -> dict[str, Any]:
    """Steps, level control, 10-year and 30-year auctions inside the window, GSW data check."""
    kept = h1[h1["kept"]]
    tenors = auctions["original_security_term"]
    ten_yr = raw[
        (raw["original_security_term"] == "10-Year")
        & (raw["inflation_index_security"] == "No")
        & (raw["floating_rate"] == "No")
    ]["auction_date"]
    in10 = other_auction_inside(ctx, h1, ten_yr, include_t=True)
    in30 = other_auction_inside(ctx, h1, auctions.loc[tenors == "30-Year", "date"], include_t=False)
    diag: dict[str, Any] = {}
    for w in WINDOWS:
        kw = kept[kept["window"] == w].sort_values("auction_date")
        d20 = kw[kw["tenor"] == "20-Year"]
        diag[w] = {
            "steps": step_summary(st[st["window"] == w]),
            "level_control_gross_on_dy_zn": ols_hac(
                kw["gross_bp"].to_numpy(float), kw["dy_hedge_bp"].to_numpy(float)
            ),
            "share_with_10y_auction_inside": float(in10[kw.index].mean()),
            "n_with_10y_auction_inside": int(in10[kw.index].sum()),
            "twenty_year_with_30y_inside": flat(d20[in30[d20.index]]) if len(d20) else {"n": 0},
            "twenty_year_without_30y_inside": flat(d20[~in30[d20.index]]) if len(d20) else {"n": 0},
            "by_reopening": by_group(kw, kw["reopening"]),
            "gsw_check": gsw_check(ctx, kw),
        }
    return diag


def trials_block(
    code: str, h1: pd.DataFrame, res: Mapping[str, Any], fam: Mapping[str, Any]
) -> Trials:
    """All trial records: H1, its development halves, S1-S6, benchmarks (b)-(d)."""
    tr = Trials(code=code)
    for w in WINDOWS:
        tr.add(H1.cid, w, flat(h1[h1["window"] == w]))
    for name, span in DEV_HALVES.items():
        tr.add(H1.cid, "development", flat(in_span(h1, span)), note=f"sub-sample {name}")
    for c, f in fam.items():
        tr.add(c, "development", f)
    tr.add(S6.cid, "validation", fam[S6.cid]["validation"])
    bench = res["benchmarks"]
    for w in WINDOWS:
        b = bench["b_matched_weeks"][w]
        stats_b = {
            "n": b["events_with_controls"],
            "net_mean": b["control_mean_net_bp"],
            "gross_mean": b["control_mean_gross_bp"],
            "net_t": b["control_nw_t_gross"],
        }
        note = (
            f"control mean; H1-(b) {b['h1_minus_b_mean_bp']:.3f} bp, t {b['h1_minus_b_nw_t']:.2f}"
        )
        tr.add("AUC-2/B/matched-weeks", w, stats_b, note=note)
        for lead, cw in bench["c_static_carry"][w]["by_legs"].items():
            stats_c = {
                "n": cw["n_windows"],
                "net_mean": cw["mean_net_bp"],
                "gross_mean": cw["mean_gross_bp"],
                "net_t": cw["nw_t_gross_lag5plus"],
            }
            tr.add("AUC-2/B/static-carry", w, stats_c, note=f"{lead}-ZN, per 5-session window")
        tr.add("AUC-2/B/zf-zn", w, bench["d_zf_zn"][w])
    return tr


def dsr_block(h1: pd.DataFrame, fam: Mapping[str, Any], n_var: int) -> dict[str, Any]:
    """Deflated Sharpe of H1 development net against all trials and against the tested rules."""
    srs = [flat(h1[h1["window"] == "development"])["sr_event"]] + [fam[c]["sr_event"] for c in fam]
    sd = float(np.std(srs, ddof=1))
    dev = h1[h1["kept"] & (h1["window"] == "development")].sort_values("auction_date")
    x = dev["net_bp"].to_numpy(float)
    return {
        "h1_development_all_trials": deflated_sharpe(x, n_var, sd),
        "h1_development_tested_rules": deflated_sharpe(x, 1 + len(fam), sd),
        "note": "sr_trials_sd = sd of the development per-event net Sharpes of H1 and S1-S6",
    }


def main() -> None:
    """Run the study and write the deliverables."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    desk = desk_cost.load(auc2.study_dir() / "desk_cost.toml")
    cost = {r: desk[r].order_cost_bp(DECISION_K) for r in PRICE_ROOTS}
    bars = load_bars()
    rolls, instruments, fomc = auc2.rolls(), auc2.instruments(), auc2.fomc_dates()

    def make_ctx(b: Mapping[str, pd.DataFrame]) -> Context:
        return build_context(b, rolls, instruments, fomc, cost)

    ctx = make_ctx(bars)
    raw = auc2.auctions()
    auctions = in_scope_auctions(raw)
    h1 = run_rule(ctx, auctions, H1)
    if len(h1) != len(auctions) or h1["kept"].sum() + h1["reason_code"].notna().sum() != len(h1):
        msg = "an in-scope auction was dropped silently"
        raise AssertionError(msg)
    kept = h1[h1["kept"]]
    if kept["rolled_inside"].any():
        msg = "an H1 window spans a front switch"
        raise AssertionError(msg)
    res: dict[str, Any] = {
        "study": "AUC-2",
        "researcher": "claude",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "decision_size": "USD 3k DV01 per order",
        "durations": DURATION,
        "grid_first_last": [ctx.grid[0].date().isoformat(), ctx.grid[-1].date().isoformat()],
    }
    res["exclusions"] = {
        "by_window_and_reason": exclusion_table(h1),
        "in_scope": len(auctions),
        "kept": int(h1["kept"].sum()),
    }
    res["h1"] = h1_block(ctx, auctions, h1)
    mw, ctrl = matched_weeks(ctx, auctions, h1)
    bd = run_rule(ctx, auctions, BD)
    bd = bd[bd["auction_date"].isin(kept["auction_date"])]
    res["benchmarks"] = {
        "a_zero": "the H1 statistics are tests against zero",
        "b_matched_weeks": matched_block(mw, ctrl),
        "c_static_carry": carry_block(ctx, kept),
        "d_zf_zn": {w: flat(bd[bd["window"] == w]) for w in WINDOWS},
    }
    sec, fam = secondary_family(ctx, auctions, h1)
    s1dev = sec[S1.cid][sec[S1.cid]["window"] == "development"]
    res["secondary_family"] = {
        "tests": fam,
        "holm": "one-sided, 6 tests, development",
        "s1_exclusions_dev": exclusion_table(s1dev),
    }
    st = steps(ctx, h1)
    res["diagnostics"] = diagnostics_block(ctx, raw, auctions, h1, st)
    res["causality"] = {
        "prices_after_exit": causality_prices(bars, h1, auctions, make_ctx),
        "auction_results": causality_results(ctx, auctions, h1),
        "no_return_spans_a_roll": bool(not kept["rolled_inside"].any()),
        "month_end_note": "month-end membership uses the month's trading calendar (known ahead)",
    }
    tr = trials_block(code, h1, res, fam)
    res["n_variants_evaluated"] = len({r["candidate_id"] for r in tr.rows})
    res["deflated_sharpe"] = dsr_block(h1, fam, res["n_variants_evaluated"])
    res["kill_criteria"] = kill_criteria(res)
    write_events(h1, sec, mw, bd)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(clean(r)) + "\n" for r in tr.rows))
    text = json.dumps(clean(res), indent=1, default=json_default)
    (HERE / "results.json").write_text(text + "\n")
    plot_steps(st)
    plot_cumulative(h1)


def write_events(
    h1: pd.DataFrame, sec: Mapping[str, pd.DataFrame], mw: pd.DataFrame, bd: pd.DataFrame
) -> None:
    """events.csv: one row per in-scope auction (H1), with S6, S1, (b) and (d) beside it."""
    cols = [
        "auction_date",
        "tenor",
        "reopening",
        "window",
        "reason",
        "detail",
        "lead_root",
        "hedge_root",
        "lead_contract",
        "hedge_contract",
        "entry_session",
        "exit_session",
        "lead_dv01_usd",
        "hedge_dv01_usd",
        "lead_marks",
        "hedge_marks",
        "dy_lead_bp",
        "dy_hedge_bp",
        "gross_bp",
        "cost_bp",
        "net_bp",
        "net_usd",
        "stress_bp",
        "net_stress_bp",
    ]
    out = h1[cols].set_index("auction_date")
    s6 = sec[S6.cid].set_index("auction_date")
    s1 = sec[S1.cid].set_index("auction_date")
    out = out.assign(
        s6_gross_bp=s6["gross_bp"],
        s6_net_bp=s6["net_bp"],
        s1_reason=s1["reason"],
        s1_net_bp=s1["net_bp"],
        b_control_gross_bp=mw.set_index("auction_date")["control_gross_bp"],
        b_n_controls=mw.set_index("auction_date")["n_controls"],
        d_zf_zn_gross_bp=bd.set_index("auction_date")["gross_bp"],
    )
    num = out.select_dtypes("number").columns
    out[num] = out[num].round(4)
    out.reset_index().to_csv(HERE / "events.csv", index=False)


def plot_steps(st: pd.DataFrame) -> None:
    """Mean spread return per step into the auction, development and validation (bars, +-2 se)."""
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    cols = [c for c in st.columns if c.startswith("step_")]
    fig, ax = plt.subplots(figsize=(7, 3.6))
    for k, (w, color) in enumerate((("development", "#2a6f97"), ("validation", "#c97c1e"))):
        s = st[st["window"] == w]
        m = s[cols].mean()
        se = s[cols].std(ddof=1) / np.sqrt(s[cols].notna().sum())
        x = np.arange(len(cols)) + (k - 0.5) * 0.38
        ax.bar(x, m, width=0.38, color=color, label=f"{w} (n={len(s)})", yerr=2 * se, capsize=3)
    ax.axhline(0, color="black", lw=0.8)
    ax.set_xticks(np.arange(len(cols)), [c.replace("step_", "into ") for c in cols])
    ax.set_ylabel("mean spread return (yield bp)")
    ax.set_xlabel("session step (close-to-close at the 15:00 marks)")
    ax.set_title("AUC-2: where the long-end-minus-ZN move happens (H1 events, +-2 s.e.)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(HERE / "steps_auc2.png", dpi=130)
    plt.close(fig)


def plot_cumulative(h1: pd.DataFrame) -> None:
    """Cumulative desk-net P&L of H1 by event, development and validation (bp per unit)."""
    import matplotlib as mpl  # noqa: PLC0415

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    fig, ax = plt.subplots(figsize=(7, 3.6))
    for w, color in (("development", "#2a6f97"), ("validation", "#c97c1e")):
        k = h1[h1["kept"] & (h1["window"] == w)].sort_values("auction_date")
        x = pd.to_datetime(k["auction_date"])
        ax.step(x, k["net_bp"].cumsum(), where="post", color=color, label=f"{w} (n={len(k)})")
    ax.axhline(0, color="black", lw=0.8)
    ax.set_ylabel("cumulative net (yield bp per unit)")
    ax.set_xlabel("auction date")
    ax.set_title("AUC-2 H1: cumulative desk-net P&L per event (USD 3k DV01 per leg)")
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(HERE / "cumulative_auc2.png", dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    main()
