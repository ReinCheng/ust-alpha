#!/usr/bin/env python3
"""VVR-1 round 1 (Claude): the equity volatility-to-volume ratio and ZF in 12 monthly tranches.

Usage, from the worktree root (``USTALPHA_DATA_DIR`` points at the VVR-1 study extract)::

    uv run --locked python research/signals/VVR-1/claude/study.py

Implements ``research/signals/VVR-1/README.md`` on the study extract (``ustalpha.studies.vvr1``;
nothing after 2022-12-31):

- Equity inputs per CME equity session d: r_d = log ES front 15:59 close over the same contract's
  previous 15:59 close (C1: a session without a close is skipped and the next return spans it inside
  one contract); V_d = all-outright ES contracts x front close x 50 plus MES contracts x close x 5.
- Decision m: 15:00 New York on the last Treasury session of month m. VVR_m = mean |r_d| / mean V_d
  over the equity sessions whose rows are available (17:00 New York) after decision m-1 and before
  decision m. S_m = log VVR_m - log VVR_{m-12}.
- H1: a tranche of sign(S_m)/12 units of ZF (unit = USD 3k DV01) opens at each decision and lives
  12 months; the position is the sum of live tranches, traded at the 15:00 mark (close of the 14:59
  bar of the front, fallback the last bar 14:00-14:59). Returns in yield bp with fixed durations
  (ZT 1.9, ZF 4.1, ZN 6.3), never across a roll; rolls at 15:00 on the session before the front
  switches. Desk cost (``desk-v1``) at USD 3k DV01 per order: |dw| orders at a trade, 2|w| at a
  roll; stress (``tick-v1``) one tick + USD 2.50 per contract per round trip.
- P&L months are labelled by the decision that ends them; development = P&L months to 2018-12,
  validation = 2019-01 .. 2022-12. The tranche opened 2022-12-30 has no P&L inside the extract.

Writes ``results.json`` and ``trials.jsonl`` next to this file: dates, positions, signal signs and
derived returns in bp of yield only (no prices, no volumes, no desk-cost parameters, no other size).
"""

import datetime as dt
import hashlib
import itertools
import json
import math
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import vvr1

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
TREASURY: Final = ("ZF", "ZN", "ZT")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3}  # project convention (TSM-1, CRV-1)
FACE: Final = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000}
SIZE_K: Final = 3.0  # USD k DV01 per order: the only public desk size
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50
MARK_FIRST_MIN: Final = 14 * 60  # fallback window start (14:00 New York)
MARK_LAST_MIN: Final = 14 * 60 + 59  # the 14:59 bar closes at 15:00
DECISION_TIME: Final = dt.time(15, 0)
LAST_DECISION: Final = dt.date(2022, 12, 31)
YEAR: Final = 12  # months in the signal's yearly change and in the tranche life
Z_MIN_HIST: Final = 24
MIN_SESSIONS: Final = 10  # a month needs this many returns and volumes for a defined VVR
MULTIPLIER: Final = {"ES": 50, "MES": 5, "NQ": 20, "YM": 5, "RTY": 50}
INDEX_ROOTS: Final = ("ES", "NQ", "YM", "RTY")  # S1 (RTY once its yearly change exists)
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"
SEED: Final = 20261204

type Tables = Mapping[str, pd.DataFrame]


# ------------------------------------------------------------------------------------- calendar
def month_end_decisions(grids: Mapping[str, list[dt.date]]) -> tuple[list[dt.date], list[str]]:
    """Decision session of each month, 2010-06 .. 2022-12, and the months where it moved.

    The extract's last session of the month, unless it has no 15:00 front mark in a Treasury root
    (holiday half-session or vendor gap): then the last session of that month with a mark in every
    root (PROCESS 2b, C1: "the session before" is the last session with a mark).
    """
    s = pd.Series(sorted(vvr1.sessions()["session_date"]))
    last = s.groupby(s.map(lambda d: (d.year, d.month))).max()
    marked = set.intersection(*(set(g) for g in grids.values()))
    m = pd.Series(sorted(marked))
    last_marked = m.groupby(m.map(lambda d: (d.year, d.month))).max()
    out, moved = [], []
    for ym, d in last.items():
        if d > LAST_DECISION:
            continue
        dd = last_marked[ym]
        if dd != d:
            moved.append(f"{d} -> {dd}")
        out.append(dd)
    months = [d.year * 12 + d.month for d in out]
    if any(b - a != 1 for a, b in itertools.pairwise(months)):
        msg = "month-end decisions are not one per calendar month"
        raise ValueError(msg)
    return out, moved


def decision_utc(d: dt.date) -> pd.Timestamp:
    """15:00 New York on ``d``, in UTC."""
    return pd.Timestamp(dt.datetime.combine(d, DECISION_TIME, tzinfo=NY)).tz_convert("UTC")


def window_of(d: dt.date) -> str:
    """Window of a P&L month, by the decision that ends it."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return "outside"


# ------------------------------------------------------------------------------ Treasury marks
def marks_from_bars(bars: pd.DataFrame) -> pd.DataFrame:
    """15:00 marks per (session_date, symbol): close of the 14:59 bar, else the last 14:00-14:59.

    Only bars that start 14:00-14:59 New York on the session's own date are read, so nothing at or
    after the 15:00 decision enters a mark. Columns: close, minute (bar start), instrument_id.
    """
    ny = bars["ts"].dt.tz_convert(NY)
    minute = ny.dt.hour * 60 + ny.dt.minute
    keep = (minute >= MARK_FIRST_MIN) & (minute <= MARK_LAST_MIN)
    sub = bars.loc[keep, ["ts", "session_date", "symbol", "instrument_id", "close"]].assign(
        minute=minute[keep], day=ny[keep].dt.date
    )
    sub = sub.loc[sub["day"] == sub["session_date"]].sort_values("ts")
    return sub.groupby(["session_date", "symbol"])[["close", "minute", "instrument_id"]].last()


def fronts_from_bars(bars: pd.DataFrame) -> pd.Series:
    """The extract's front symbol per session (``is_front``)."""
    f = bars.loc[bars["is_front"]].groupby("session_date")["symbol"].unique()
    if (f.map(len) != 1).any():
        msg = "more than one front symbol in a session"
        raise ValueError(msg)
    return f.map(lambda a: str(a[0]))


def tick_table() -> dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]]:
    """Outright futures ticks keyed by (instrument id, symbol), with their listing span."""
    ins = pd.read_parquet(vvr1.study_dir() / "instruments.parquet")
    ins = ins.loc[(ins["security_type"] == "FUT") & (ins["leg_count"] == 0)]
    ins = ins.loc[ins["root"].isin(TREASURY)]
    out: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]] = {}
    for iid, sym, a, b, tick in zip(
        ins["instrument_id"], ins["raw_symbol"], ins["activation"], ins["expiration"],
        ins["min_price_increment"], strict=True,
    ):  # fmt: skip
        out.setdefault((int(iid), str(sym)), []).append(
            (pd.Timestamp(a).date(), pd.Timestamp(b).date(), float(tick))
        )
    return out


def tick_of(table: Mapping[tuple[int, str], list[tuple[dt.date, dt.date, float]]],
            iid: int, sym: str, d: dt.date) -> float:  # fmt: skip
    """Tick (points) of a contract by instrument id, symbol and date together (PROCESS 2b)."""
    hits = [t for a, b, t in table.get((iid, sym), []) if a <= d <= b]
    if len(hits) != 1:
        msg = f"tick of {sym} (id {iid}) on {d}: {len(hits)} matches"
        raise ValueError(msg)
    return hits[0]


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One Treasury root on its own mark grid: held contract, interval returns, rolls, stress."""

    root: str
    grid: list[dt.date]  # sessions whose front has a 15:00 mark
    held: pd.Series  # contract held from the mark of a to the next grid mark
    ret_bp: pd.Series  # yield bp per unit long over (a, next a], one contract, indexed by a
    roll: pd.Series  # a is a roll session (held(a) differs from held(previous a))
    stress_rt_bp: pd.Series  # one tick + USD 2.50 per contract per round trip, bp per unit
    no_mark: list[dt.date]  # sessions without a front mark (C1: skipped, spanned)
    fallback_marks: int  # grid marks taken before the 14:59 bar


def build_leg(root: str, ticks: Mapping[tuple[int, str], list[tuple[dt.date, dt.date, float]]]
              ) -> tuple[Leg, pd.DataFrame]:  # fmt: skip
    """Marks, fronts and the interval returns of one root (no return spans two contracts)."""
    bars = vvr1.bars_1m(root)
    mk = marks_from_bars(bars)
    front = fronts_from_bars(bars)
    have = set(mk.index)
    sessions = sorted(front.index)
    grid = [s for s in sessions if (s, front[s]) in have]
    no_mark = [s for s in sessions if (s, front[s]) not in have]
    held = [front[b] for b in grid[1:]] + [front[grid[-1]]]
    close = mk["close"].to_dict()
    iid = mk["instrument_id"].to_dict()
    ret, stress = [], []
    for a, b, h in zip(grid, [*grid[1:], None], held, strict=True):
        p0 = close.get((a, h))
        if p0 is None:
            msg = f"{root}: contract {h} held from {a} has no 15:00 mark there"
            raise ValueError(msg)
        p1 = close.get((b, h)) if b is not None else math.nan
        if p1 is None:
            msg = f"{root}: contract {h} has no 15:00 mark on {b}"
            raise ValueError(msg)
        ret.append(1e4 * (p1 / p0 - 1) / DURATION[root])
        tick = tick_of(ticks, int(iid[a, h]), h, a)
        stress.append(1e4 * (tick / p0 + STRESS_FEE_USD / (p0 / 100 * FACE[root])) / DURATION[root])
    held_s = pd.Series(held, index=grid)
    roll = held_s.ne(held_s.shift(1))
    roll.iloc[0] = False
    fb = int((mk.loc[[(s, front[s]) for s in grid], "minute"] < MARK_LAST_MIN).sum())
    leg = Leg(root=root, grid=grid, held=held_s, ret_bp=pd.Series(ret, index=grid), roll=roll,
              stress_rt_bp=pd.Series(stress, index=grid), no_mark=no_mark,
              fallback_marks=fb)  # fmt: skip
    return leg, mk


# ---------------------------------------------------------------------------------- equity side
def returns_c1(t: pd.DataFrame) -> tuple[pd.Series, int, int]:
    """Same-contract log return per session; a session after a missing close spans it (C1).

    Returns the series, the number of spanned returns, and the number of closes with no return
    (the last earlier close is in another contract, so a return would cross a roll).
    """
    close, prev, sym = t["close"], t["prev_close"], t["front_symbol"]
    r = np.log(close / prev)
    last_close = close.shift(1).ffill()
    last_sym = sym.where(close.notna()).shift(1).ffill()
    gap = close.notna() & prev.isna()
    span = gap & (last_sym == sym) & last_close.notna()
    r = r.where(~span, np.log(close / last_close))
    return r, int(span.sum()), int((gap & ~span).sum())


def dollar_volume(t: pd.DataFrame, root: str, price: pd.Series) -> pd.Series:
    """Contracts x price x multiplier (USD); price = the root's close, else the given price."""
    mult = t["contract_multiplier"].dropna().unique()
    if len(mult) != 1 or int(mult[0]) != MULTIPLIER[root]:
        msg = f"{root}: unexpected contract multiplier {mult}"
        raise ValueError(msg)
    px = t["close"].fillna(price)
    return t["volume_contracts"].astype("float64") * px * MULTIPLIER[root]


def equity_daily(tables: Tables) -> tuple[dict[str, pd.DataFrame], dict[str, int]]:
    """Per index root: session_date, available_at, r (log return) and dv (USD dollar volume).

    ES dollar volume adds MES from its listing (MES contracts x MES close x 5, the ES front close
    when MES has none). A session without a close converts its volume at the last earlier close.
    """
    out, info = {}, {}
    for root in INDEX_ROOTS:
        t = tables[root].sort_values("session_date", ignore_index=True)
        r, spanned, lost = returns_c1(t)
        px = t["close"].ffill()
        dv = dollar_volume(t, root, px)
        if root == "ES":
            m = tables["MES"].set_index("session_date").reindex(t["session_date"])
            m = m.reset_index().assign(contract_multiplier=MULTIPLIER["MES"])
            mes = dollar_volume(m, "MES", px).fillna(0.0)
            dv = dv + mes.to_numpy()
            out["ES_no_MES"] = pd.DataFrame({"session_date": t["session_date"],
                                             "available_at": t["available_at"], "r": r,
                                             "dv": dollar_volume(t, root, px)})  # fmt: skip
        out[root] = pd.DataFrame({"session_date": t["session_date"],
                                  "available_at": t["available_at"], "r": r, "dv": dv})  # fmt: skip
        info[f"{root}_spanned_returns"] = spanned
        info[f"{root}_closes_without_return"] = lost
    return out, info


def monthly_ratio(daily: pd.DataFrame, dec_utc: pd.DatetimeIndex, decisions: list[dt.date]
                  ) -> pd.DataFrame:  # fmt: skip
    """Mean |r|, mean dollar volume and log VVR per decision from the sessions before it.

    Window of decision i: rows with ``available_at`` after decision i-1 and before decision i (a
    row is complete at 17:00 New York, so the decision session itself falls into the next month).
    A window is full when the root had volume on or before decision i-1's session.
    """
    have_v = daily["dv"].notna() & (daily["dv"] > 0)
    first = daily.loc[have_v, "session_date"].min()
    k = dec_utc.searchsorted(pd.DatetimeIndex(daily["available_at"]), side="left")
    d = daily.assign(k=k, abs_r=daily["r"].abs(), dv=daily["dv"].where(have_v))
    d = d.loc[d["k"] < len(decisions)]
    g = d.groupby("k").agg(mean_abs_r=("abs_r", "mean"), n_r=("abs_r", "count"),
                           mean_dv=("dv", "mean"), n_v=("dv", "count"))  # fmt: skip
    g = g.reindex(range(len(decisions)))
    full = np.array([i >= 1 and decisions[i - 1] >= first for i in range(len(decisions))])
    ok = full & (g["n_r"] >= MIN_SESSIONS).to_numpy() & (g["n_v"] >= MIN_SESSIONS).to_numpy()
    g = g.assign(full=full, ok=ok)
    g["log_vol"] = np.log(g["mean_abs_r"]).where(ok)
    g["log_dv"] = np.log(g["mean_dv"]).where(ok)
    g["log_vvr"] = g["log_vol"] - g["log_dv"]
    g["sum_r"] = d.groupby("k")["r"].sum().reindex(range(len(decisions))).where(ok)
    g.index = pd.Index(decisions, name="decision")
    return g


def yearly_change(x: pd.Series) -> pd.Series:
    """x_t - x_{t-12} on the monthly decision index."""
    return x - x.shift(YEAR)


def signals(tables: Tables, decisions: list[dt.date]) -> pd.DataFrame:
    """Every signal of the study at each decision; a pure function of the equity tables.

    Columns: s_h1 (ES log VVR yearly change), s_vol and s_volume (its volatility and volume parts:
    s_h1 = s_vol - s_volume), s_h1_no_mes (diagnostic), s_three_index (S1: equal-weighted yearly
    change of log VVR over ES, NQ, YM and RTY once RTY's change exists), r_es_12m (XMOM-1's
    12-month ES log return over the same sessions).
    """
    dec_utc = pd.DatetimeIndex([decision_utc(d) for d in decisions])
    daily, _ = equity_daily(tables)
    mo = {k: monthly_ratio(v, dec_utc, decisions) for k, v in daily.items()}
    es = mo["ES"]
    out = pd.DataFrame(index=es.index)
    out["s_h1"] = yearly_change(es["log_vvr"])
    out["s_vol"] = yearly_change(es["log_vol"])
    out["s_volume"] = yearly_change(es["log_dv"])
    out["s_h1_no_mes"] = yearly_change(mo["ES_no_MES"]["log_vvr"])
    per_root = pd.DataFrame({r: yearly_change(mo[r]["log_vvr"]) for r in INDEX_ROOTS})
    core = per_root[["ES", "NQ", "YM"]].notna().all(axis=1)
    out["s_three_index"] = per_root.mean(axis=1, skipna=True).where(core)
    out["n_index_roots"] = per_root.notna().sum(axis=1).where(core, 0)
    out["r_es_12m"] = es["sum_r"].rolling(YEAR, min_periods=YEAR).sum()
    return out


# ------------------------------------------------------------------------------------- rules
def tranche_position(tranche: pd.Series) -> pd.Series:
    """Sum of the live tranches: each decision's tranche lives 12 months (NaN tranche = 0)."""
    return tranche.fillna(0.0).rolling(YEAR, min_periods=1).sum()


def h1_tranche(s: pd.Series) -> pd.Series:
    """H1 tranche: sign(S)/12 (NaN before the first yearly change)."""
    return np.sign(s) / YEAR


def expanding_z(s: pd.Series, min_hist: int = Z_MIN_HIST) -> pd.Series:
    """S over the standard deviation of all earlier finite S (at least ``min_hist`` of them)."""
    out, hist = [], []
    for v in s.to_numpy(float):
        ok = math.isfinite(v) and len(hist) >= min_hist
        out.append(v / float(np.std(hist, ddof=1)) if ok else math.nan)
        if math.isfinite(v):
            hist.append(v)
    return pd.Series(out, index=s.index)


def positions(sig: pd.DataFrame) -> dict[str, pd.Series]:
    """Target position (units of USD 3k DV01) after each decision, per candidate."""
    z = expanding_z(sig["s_h1"])
    first = sig["s_h1"].first_valid_index()
    always = pd.Series(np.where(sig.index >= first, 1.0, 0.0), index=sig.index)
    return {
        "H1": tranche_position(h1_tranche(sig["s_h1"])),
        "S1": tranche_position(h1_tranche(sig["s_three_index"])),
        "S2": tranche_position(z.clip(-1.0, 1.0) / YEAR),
        "S3": np.sign(sig["s_h1"]).fillna(0.0),
        "B_always_long": always,
        "B_vol_only": tranche_position(h1_tranche(sig["s_vol"])),
    }


# ------------------------------------------------------------------------------- simulation
def simulate(target: pd.Series, leg: Leg, order_bp: float, decisions: list[dt.date]
             ) -> pd.DataFrame:  # fmt: skip
    """Monthly P&L of holding ``target`` (set at each decision's 15:00 mark) in ``leg``.

    Orders: |w - w_prev| at a decision, |w_prev| + |w| at a roll session (2|w| when no decision
    falls on it). Each unit order costs the desk's per-order cost at USD 3k DV01 (stress: half a
    tick-plus-fee round trip). Month m collects the intervals starting at sessions from decision
    m-1 (inclusive) to decision m (exclusive) and is labelled by decision m.
    """
    grid = leg.grid
    off = [d for d in decisions if d not in set(grid)]
    if off:
        msg = f"{leg.root}: decisions without a 15:00 mark: {off}"
        raise ValueError(msg)
    w = pd.Series(np.nan, index=grid)
    w.loc[decisions] = target.reindex(decisions).fillna(0.0).to_numpy()
    w = w.ffill().fillna(0.0)
    prev = w.shift(1, fill_value=0.0)
    orders = pd.Series(np.where(leg.roll, prev.abs() + w.abs(), (w - prev).abs()), index=grid)
    dec_days = np.array(decisions, dtype="datetime64[D]")
    m = np.searchsorted(dec_days, np.array(grid, dtype="datetime64[D]"), side="right")
    f = pd.DataFrame({"m": m, "w": w.to_numpy(), "long_bp": leg.ret_bp.to_numpy(),
                      "gross": (w * leg.ret_bp).to_numpy(),
                      "desk": (orders * order_bp).to_numpy(),
                      "stress": (orders * leg.stress_rt_bp / 2).to_numpy(),
                      "roll": leg.roll.to_numpy()}, index=grid)  # fmt: skip
    f = f.loc[(f["m"] >= 1) & (f["m"] < len(decisions))]
    if f["long_bp"].isna().any():
        msg = f"{leg.root}: an interval inside a P&L month has no return"
        raise ValueError(msg)
    wg = f.groupby("m")["w"]
    if (wg.max() != wg.min()).any():
        msg = "position changed inside a month"
        raise ValueError(msg)
    g = f.groupby("m").agg(w=("w", "first"), long_bp=("long_bp", "sum"), gross=("gross", "sum"),
                           desk=("desk", "sum"), stress=("stress", "sum"),
                           rolls=("roll", "sum"), sessions=("w", "size"))  # fmt: skip
    g = g.reindex(range(1, len(decisions)))
    g["month_end"] = [decisions[i] for i in g.index]
    g["opened_at"] = [decisions[i - 1] for i in g.index]
    g["month"] = [d.strftime("%Y-%m") for d in g["month_end"]]
    g["net"] = g["gross"] - g["desk"]
    g["net_stress"] = g["gross"] - g["stress"]
    g["window"] = [window_of(d) for d in g["month_end"]]
    return g.set_index("month")


# ---------------------------------------------------------------------------------- statistics
def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: np.ndarray, lag: int | None = None) -> float:
    """Newey-West (Bartlett) t of the mean; the pre-registered lag unless one is given."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    q = nw_lag(n) if lag is None else lag
    e = v - v.mean()
    s = float(e @ e) / n
    for j in range(1, min(q, n - 1) + 1):
        s += 2 * (1 - j / (q + 1)) * float(e[j:] @ e[:-j]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def concentration(mo: pd.DataFrame) -> dict[str, Any]:
    """Best and worst month, the mean without each, and the leave-one-year-out NW t range."""
    x = mo["net"].to_numpy(float)
    ib, iw = int(np.argmax(x)), int(np.argmin(x))
    years = np.array([int(m[:4]) for m in mo.index])
    loyo = {int(y): nw_t(x[years != y]) for y in sorted(set(years))}
    lo = min(loyo, key=lambda y: loyo[y])
    hi = max(loyo, key=lambda y: loyo[y])
    return {"best_month": mo.index[ib], "best_bp": float(x[ib]),
            "mean_without_best_bp": float(np.delete(x, ib).mean()),
            "worst_month": mo.index[iw], "worst_bp": float(x[iw]),
            "mean_without_worst_bp": float(np.delete(x, iw).mean()),
            "loyo_nw_t_min": loyo[lo], "loyo_nw_t_min_dropped_year": lo,
            "loyo_nw_t_max": loyo[hi], "loyo_nw_t_max_dropped_year": hi}  # fmt: skip


def window_stats(mo: pd.DataFrame) -> dict[str, Any]:
    """Headline monthly statistics of one window (bp of yield per unit of USD 3k DV01)."""
    x = mo["net"].to_numpy(float)
    sd = float(np.std(x, ddof=1))
    active = mo["w"] != 0
    out: dict[str, Any] = {
        "months": len(mo), "first_month": mo.index[0], "last_month": mo.index[-1],
        "mean_abs_w": float(mo["w"].abs().mean()),
        "share_long": float((mo["w"] > 0).mean()), "share_short": float((mo["w"] < 0).mean()),
        "share_flat": float((mo["w"] == 0).mean()),
        "mean_gross_bp": float(mo["gross"].mean()), "nw_t_gross": nw_t(mo["gross"].to_numpy()),
        "mean_net_bp": float(x.mean()), "nw_t": nw_t(x), "nw_lag": nw_lag(len(x)),
        "nw_t_lag12": nw_t(x, YEAR), "sd_net_bp": sd,
        "sharpe_annual": float(x.mean() / sd * math.sqrt(12)) if sd > 0 else math.nan,
        "hit_rate_active": float((mo.loc[active, "net"] > 0).mean()) if active.any() else math.nan,
        "mean_net_stress_bp": float(mo["net_stress"].mean()),
        "nw_t_stress": nw_t(mo["net_stress"].to_numpy()),
        "nw_t_stress_lag12": nw_t(mo["net_stress"].to_numpy(), YEAR),
        "usd_per_month_one_unit": float(x.mean() * USD_PER_BP),
        "rolls": int(mo["rolls"].sum()),
    }  # fmt: skip
    out |= concentration(mo)
    by_year = {}
    for y, g in mo.groupby(mo.index.str[:4]):
        by_year[y] = {"months": len(g), "mean_net_bp": float(g["net"].mean()),
                      "sum_net_bp": float(g["net"].sum()), "mean_w": float(g["w"].mean()),
                      "sum_long_bp": float(g["long_bp"].sum())}  # fmt: skip
    out["by_year"] = by_year
    return out


def holm(p: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values."""
    items = sorted(p.items(), key=lambda kv: kv[1])
    out, run, n = {}, 0.0, len(items)
    for i, (k, v) in enumerate(items):
        run = max(run, min(1.0, (n - i) * v))
        out[k] = run
    return out


def one_sided_p(t: float) -> float:
    """P(Z > t); 1 when t is undefined."""
    return float(stats.norm.sf(t)) if math.isfinite(t) else 1.0


def deflated_sharpe(x: np.ndarray, trial_srs: list[float]) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014) deflated Sharpe of monthly ``x`` over the trials."""
    n, trials = len(x), len(trial_srs)
    sr = float(x.mean() / x.std(ddof=1))
    var = float(np.var(trial_srs, ddof=1))
    emc = 0.5772156649
    sr0 = math.sqrt(var) * ((1 - emc) * stats.norm.ppf(1 - 1 / trials)
                            + emc * stats.norm.ppf(1 - 1 / (trials * math.e)))  # fmt: skip
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, 1e-12))
    return {"sr_month": sr, "sr0_month": sr0, "trials": trials,
            "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))}  # fmt: skip


# ----------------------------------------------------------------------------------- causality
def corrupt_after(tables: Tables, cut: pd.Timestamp, rng: np.random.Generator) -> dict[str, Any]:
    """Copies of the equity tables with every row completed after ``cut`` given random values."""
    out = {}
    for root, t in tables.items():
        bad = (t["available_at"] > cut).to_numpy()
        n = int(bad.sum())
        c = t.copy()
        c.loc[bad, "close"] = rng.uniform(500, 9000, n)
        c.loc[bad, "prev_close"] = rng.uniform(500, 9000, n)
        c.loc[bad, "volume_contracts"] = pd.array(rng.integers(1, 10**7, n), dtype="Int64")
        out[root] = c
    return out


def causality_check(tables: Tables, decisions: list[dt.date], sig: pd.DataFrame,
                    pos: Mapping[str, pd.Series], bars_check: Callable[[], dict[str, Any]]
                    ) -> dict[str, Any]:  # fmt: skip
    """Corrupt every equity row completed after each decision; signals and positions up to it hold.

    Positions are a function of the equity tables only; Treasury marks are checked separately by
    corrupting every bar from 15:00 on and rebuilding the marks.
    """
    rng = np.random.default_rng(SEED)
    cols = ["s_h1", "s_vol", "s_volume", "s_three_index", "r_es_12m"]
    bad: list[str] = []
    for i, d in enumerate(decisions):
        s2 = signals(corrupt_after(tables, decision_utc(d), rng), decisions)
        p2 = positions(s2)
        a = sig.iloc[: i + 1][cols].to_numpy(float)
        b = s2.iloc[: i + 1][cols].to_numpy(float)
        same = np.allclose(a, b, rtol=0, atol=1e-12, equal_nan=True)
        same &= all(np.allclose(pos[k].iloc[: i + 1], p2[k].iloc[: i + 1], rtol=0, atol=1e-12)
                    for k in pos)  # fmt: skip
        if not same:
            bad.append(str(d))
    return {"decisions_checked": len(decisions), "signals_or_positions_changed": bad,
            "passed": not bad, **bars_check()}  # fmt: skip


def marks_check(root: str, mk: pd.DataFrame) -> dict[str, Any]:
    """Randomise every bar starting at or after 15:00 New York on its session date; marks hold."""
    rng = np.random.default_rng(SEED + 1)
    bars = vvr1.bars_1m(root)
    ny = bars["ts"].dt.tz_convert(NY)
    late = ((ny.dt.hour * 60 + ny.dt.minute) >= 15 * 60).to_numpy()
    c = bars.copy()
    c.loc[late, "close"] = rng.uniform(50, 200, int(late.sum()))
    mk2 = marks_from_bars(c)
    same = mk2.index.equals(mk.index) and np.array_equal(mk2["close"], mk["close"])
    return {f"{root}_bars_randomised_from_1500": int(late.sum()), f"{root}_marks_unchanged": same}


# --------------------------------------------------------------------------------------- main
def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial(*, cid: str, sample: str, metric: str, value: float, unit: str, n: int, note: str,
          code: str) -> dict[str, Any]:  # fmt: skip
    """One trials.jsonl record."""
    ok = math.isfinite(value)
    return {"candidate_id": cid, "run_id": RUN_ID, "sample": sample, "metric": metric,
            "value": round(value, 6) if ok else None, "unit": unit, "n_obs": n,
            "cost_id": COST_ID, "code": code, "status": "ok" if ok else "failed",
            "note": note}  # fmt: skip


def diagnostics(sig: pd.DataFrame, pos: Mapping[str, pd.Series], h1: pd.DataFrame,
                long_zf: pd.DataFrame) -> dict[str, Any]:  # fmt: skip
    """XMOM-1 correlation, the volatility/volume split, the MES effect and a paper-style check."""
    xm = np.sign(sig["r_es_12m"])
    out: dict[str, Any] = {}
    for name in ("development", "validation", "all"):
        sel = h1 if name == "all" else h1.loc[h1["window"] == name]
        opened = list(sel["opened_at"])
        w = pos["H1"].reindex(opened).to_numpy(float)
        x = xm.reindex(opened).to_numpy(float)
        ok = np.isfinite(x)
        s = sig.loc[opened]
        both = s["s_vol"].notna() & s["s_volume"].notna()
        out[name] = {
            "corr_h1_position_with_sign_es_12m": float(np.corrcoef(w[ok], x[ok])[0, 1]),
            "corr_h1_tranche_sign_with_sign_es_12m": float(
                np.corrcoef(np.sign(s["s_h1"].to_numpy(float))[ok], x[ok])[0, 1]),
            "months_with_xmom_sign": int(ok.sum()),
            "share_vol_and_volume_parts_same_direction": float(
                (np.sign(s.loc[both, "s_vol"]) == np.sign(s.loc[both, "s_volume"])).mean()),
            "share_sign_s_equals_sign_vol_part": float(
                (np.sign(s.loc[both, "s_h1"]) == np.sign(s.loc[both, "s_vol"])).mean()),
            "share_tranches_long": float((s["s_h1"] > 0).mean()),
        }  # fmt: skip
    s_all = sig.dropna(subset=["s_h1"])
    flips = s_all.loc[np.sign(s_all["s_h1"]) != np.sign(s_all["s_h1_no_mes"])]
    out["mes_sign_flips"] = {
        "decisions": [str(d) for d in flips.index],
        "note": "H1 tranche signs that differ when MES volume is left out",
    }
    # paper-style (reported, not counted): S_t against the next 12 months of the long ZF return
    lz = long_zf["long_bp"].to_numpy(float)
    fwd = pd.Series([lz[i + 1: i + 1 + YEAR].sum() if i + YEAR < len(lz) else math.nan
                     for i in range(len(lz))], index=list(long_zf["month_end"]))  # fmt: skip
    pap = {}
    for name in ("development", "validation"):
        dd = [d for d in sig.index if window_of(d) == name]
        j = pd.DataFrame({"s": sig["s_h1"].reindex(dd), "f": fwd.reindex(dd)}).dropna()
        c = float(j["s"].corr(j["f"])) if len(j) > 2 else math.nan
        pap[name] = {"decisions": len(j), "corr_s_with_next_12m_long_zf_bp": c,
                     "r_squared": c * c if math.isfinite(c) else math.nan}  # fmt: skip
    out["paper_style_overlapping"] = pap
    return out


def main() -> int:  # noqa: PLR0915
    """Run H1, the benchmarks, the diagnostics and the secondary family; write the deliverables."""
    code = code_hash()
    costs = desk_cost.load(vvr1.study_dir() / "desk_cost.toml")
    ticks = tick_table()
    legs, marks = {}, {}
    for r in TREASURY:
        legs[r], marks[r] = build_leg(r, ticks)
    decisions, moved = month_end_decisions({r: legs[r].grid for r in TREASURY})
    tables = {r: vvr1.equity_daily(r) for r in vvr1.EQUITY_ROOTS}
    sig = signals(tables, decisions)
    pos = positions(sig)
    _, eq_info = equity_daily(tables)
    order_bp = {r: costs[r].order_cost_bp(SIZE_K) for r in TREASURY}

    def run(target: pd.Series, root: str = "ZF") -> pd.DataFrame:
        return simulate(target, legs[root], order_bp[root], decisions)

    first_sig = sig["s_h1"].first_valid_index()
    i_first = decisions.index(first_sig)
    sims = {"H1": run(pos["H1"]), "S1": run(pos["S1"]), "S2": run(pos["S2"]),
            "S3": run(pos["S3"]), "S4": run(pos["H1"], "ZN"), "S5": run(pos["H1"], "ZT"),
            "B_always_long": run(pos["B_always_long"]),
            "B_vol_only": run(pos["B_vol_only"])}  # fmt: skip
    all_months = sims["H1"]
    scored_mask = np.array([d > first_sig for d in all_months["month_end"]])
    excluded = list(all_months.index[~scored_mask])
    scored = {k: v.loc[scored_mask] for k, v in sims.items()}
    h1 = scored["H1"]
    if len(all_months) != len(h1) + len(excluded) or (h1["window"] == "outside").any():
        msg = "months do not add up to scored + excluded"
        raise AssertionError(msg)
    if (all_months.loc[~scored_mask, "w"] != 0).any():
        msg = "an excluded month carries a position"
        raise AssertionError(msg)

    def win(name: str, key: str = "H1") -> pd.DataFrame:
        return scored[key].loc[scored[key]["window"] == name]

    res: dict[str, Any] = {
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "size": "USD 3k DV01 per order",
    }
    res["H1"] = {n: window_stats(win(n)) for n in WINDOWS}
    dv, va = res["H1"]["development"], res["H1"]["validation"]
    k1_pass = dv["mean_net_bp"] > 0 and dv["nw_t"] >= 1.5 and dv["nw_t_lag12"] >= 1.0
    k2_pass = va["mean_net_bp"] > 0
    res["kill_criteria"] = {
        "1_development": {"rule": "reject if mean net <= 0 or NW t < 1.5 (lag-12 t also >= 1.0)",
                          "mean_net_bp": dv["mean_net_bp"], "nw_t": dv["nw_t"],
                          "nw_t_lag12": dv["nw_t_lag12"],
                          "verdict": "pass" if k1_pass else "reject"},
        "2_validation": {"rule": "reject if mean net <= 0", "mean_net_bp": va["mean_net_bp"],
                         "verdict": "pass" if k2_pass else "reject"},
        "3_l1_to_l2": "eligible: blind study by Grok and Antigravity, then one holdout run"
        if (k1_pass and k2_pass) else "not reached",
        "verdict": "eligible for L2" if (k1_pass and k2_pass) else "rejected",
    }  # fmt: skip

    bench: dict[str, Any] = {k: {n: window_stats(win(n, k)) for n in WINDOWS}
                             for k in ("B_always_long", "B_vol_only")}  # fmt: skip
    diff = {}
    for n in WINDOWS:
        x = win(n)["net"].to_numpy(float) - win(n, "B_vol_only")["net"].to_numpy(float)
        diff[n] = {
            "months": len(x),
            "mean_bp": float(x.mean()),
            "nw_t": nw_t(x),
            "nw_t_lag12": nw_t(x, YEAR),
            "months_positions_differ": int((win(n)["w"] != win(n, "B_vol_only")["w"]).sum()),
        }
    bench["H1_minus_vol_only"] = diff
    res["benchmarks"] = bench

    sec_names = {
        "S1": "VVR-1/S1/three-index",
        "S2": "VVR-1/S2/zscore",
        "S3": "VVR-1/S3/one-month",
        "S4": "VVR-1/S4/zn",
        "S5": "VVR-1/S5/zt",
    }
    sec = {k: window_stats(win("development", k)) for k in sec_names}
    hp = holm({k: one_sided_p(v["nw_t"]) for k, v in sec.items()})
    for k, v in sec.items():
        v["p_one_sided"] = one_sided_p(v["nw_t"])
        v["holm_p"] = hp[k]
        v["candidate_id"] = sec_names[k]
    sec["S1"]["months_with_rty"] = int((sig.loc[list(win("development", "S1")["opened_at"]),
                                                 "n_index_roots"] == 4).sum())  # fmt: skip
    z_first = expanding_z(sig["s_h1"]).first_valid_index()
    sec["S2"]["first_z_decision"] = str(z_first)
    res["secondary"] = {"family": "development only; Holm one-sided over 5 (pre-registered NW t)",
                        **sec}  # fmt: skip

    ids = {"H1": "VVR-1/H1/base", **sec_names, "B_always_long": "VVR-1/B/always-long",
           "B_vol_only": "VVR-1/B/vol-only"}  # fmt: skip
    dev_net = {k: win("development", k)["net"].to_numpy(float) for k in ids}
    srs = [float(v.mean() / v.std(ddof=1)) for v in dev_net.values()]
    best = max(ids, key=lambda k: float(dev_net[k].mean() / dev_net[k].std(ddof=1)))
    res["deflated_sharpe"] = {"H1_development": deflated_sharpe(dev_net["H1"], srs),
                              "best_development_candidate": ids[best],
                              "best_development": deflated_sharpe(dev_net[best], srs),
                              "trials": list(ids.values())}  # fmt: skip
    res["n_variants_evaluated"] = len(ids)

    res["diagnostics"] = diagnostics(sig, pos, h1, all_months)
    res["causality"] = causality_check(
        tables, decisions, sig, pos,
        lambda: marks_check("ZF", marks["ZF"]),
    )  # fmt: skip
    rolls_ok = all(
        bool((legs[r].held.shift(1)[legs[r].roll] != legs[r].held[legs[r].roll]).all())
        for r in TREASURY
    )
    res["causality"]["returns_inside_one_contract"] = rolls_ok

    res["data"] = {
        "decisions": len(decisions), "first_decision": str(decisions[0]),
        "last_decision": str(decisions[-1]), "decisions_moved_no_mark": moved,
        "first_signal_decision": str(first_sig),
        "first_signal_index": i_first,
        "pnl_months_total": len(all_months), "pnl_months_scored": len(h1),
        "pnl_months_excluded": excluded,
        "exclusion_reason": "P&L months before the first tranche (no yearly change yet)",
        "last_tranche_cut": f"the tranche opened {decisions[-1]} has no P&L inside the extract",
        "equity": eq_info,
        "equity_months_with_vvr": int(sig["s_h1"].notna().sum() + YEAR),
        "treasury": {r: {"sessions_without_front_mark": len(legs[r].no_mark),
                         "no_mark_sessions": [str(d) for d in legs[r].no_mark],
                         "fallback_marks_on_grid": legs[r].fallback_marks,
                         "rolls": int(legs[r].roll.sum())} for r in TREASURY},
        "desk_cost": "private; not written",
    }  # fmt: skip
    res["h1_monthly"] = [
        {"month": m, "opened_at": str(r["opened_at"]), "window": r["window"],
         "tranche_sign": int(np.sign(sig.loc[r["opened_at"], "s_h1"])),
         "w": round(float(r["w"]), 6), "gross_bp": round(float(r["gross"]), 4),
         "net_bp": round(float(r["net"]), 4), "net_stress_bp": round(float(r["net_stress"]), 4),
         "vol_only_w": round(float(scored["B_vol_only"].loc[m, "w"]), 6)}
        for m, r in h1.iterrows()
    ]  # fmt: skip
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")

    rows = []
    for k, cid in ids.items():
        windows = ["development"] if k in sec_names else list(WINDOWS)
        for n in windows:
            st = res["H1"][n] if k == "H1" else (
                sec[k] if k in sec_names else bench[k][n])  # fmt: skip
            note = f"lag-{st['nw_lag']} NW t; lag-12 t {st['nw_t_lag12']:.3f}"
            common: dict[str, Any] = {"cid": cid, "sample": n, "n": st["months"],
                                      "note": note, "code": code}  # fmt: skip
            rows += [trial(metric="net_bp_per_month", value=st["mean_net_bp"], unit="bp_yield",
                           **common),
                     trial(metric="nw_t", value=st["nw_t"], unit="t", **common)]  # fmt: skip
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))

    for n in WINDOWS:
        s = res["H1"][n]
        print("H1", n, {k: s[k] for k in ("months", "mean_abs_w", "mean_gross_bp", "mean_net_bp",
                                          "nw_t", "nw_t_lag12", "sharpe_annual",
                                          "mean_net_stress_bp")})  # fmt: skip
    print("kill", res["kill_criteria"]["verdict"])
    for k in sec_names:
        print(k, round(sec[k]["mean_net_bp"], 3), round(sec[k]["nw_t"], 3),
              round(sec[k]["holm_p"], 3))  # fmt: skip
    print("causality", res["causality"]["passed"], res["causality"]["ZF_marks_unchanged"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
