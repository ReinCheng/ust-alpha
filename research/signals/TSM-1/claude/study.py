#!/usr/bin/env python3
"""TSM-1 study (Claude, round 1): front-end time-series momentum in ZT, per the pre-registration.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/TSM-1/claude/study.py

Reads only ``ustalpha.studies.tsm1`` (the CARRY-1 extract; nothing after 2022-12-31 exists) and
``configs/calendars/fomc_dates.csv`` (diagnostic only). Steps:

1. Marks: per root, session and contract, the close of the last 1-minute bar starting between
   14:00 and 14:59 New York on the session's own calendar day (normally the 14:59 bar, which
   completes at 15:00). A session whose front contract has no such bar has no mark and is listed.
2. Grid and returns: grid = sessions whose front has a mark. The daily return of grid session d is
   measured in d's front contract from the previous grid mark to d's mark, yield bp per unit long
   DV01 (``1e4 (P_d / P_prev - 1) / D``). The contract held over (a, next a] is therefore the front
   of the next grid session: the position rolls at 15:00 on the session before the extract's front
   switches (the old contract has no bars on the switch day). No return spans two contracts.
3. Signal S_t: sum of the last L grid returns ending at t (L = 21; 63 for S4); undefined unless
   all L returns exist. Decisions: the last grid session of each ISO week (S2: of each month).
4. Positions: H1 sign(S) at USD 3k DV01, flat when S = 0 or undefined; S3 long only; S5 scaled
   S / (expanding sd of S over strictly earlier decisions), clipped at +-1; benchmark always long.
   Orders: |w_new - w_old| units, or |w_old| + |w_new| when the contract rolls at that mark. Each
   unit pays the desk's per-order cost at USD 3k DV01 (``desk-v1``); stress ``tick-v1`` (one tick +
   USD 2.50 per contract per round trip, half per order).
5. Statistics per decision period, development and validation separately; benchmark; FOMC and
   yield-change diagnostics; the five development-only secondary tests with Holm; deflated Sharpe;
   kill criteria; a causality self-check that corrupts every bar after each decision's 15:00 mark.
   Writes ``results.json``, ``weeks.csv`` and ``trials.jsonl`` next to this file. Never writes the
   desk-cost parameters, any result at another order size or any raw price.
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import tsm1

HERE: Final = Path(__file__).resolve().parent
REPO: Final = HERE.parents[3]
NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZT", "ZF")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1}  # pre-registered fixed duration proxies
FACE: Final = {"ZT": 200_000, "ZF": 100_000}  # contract face value, USD
SIZE_K: Final = 3.0  # USD k DV01 per order: the only order size whose desk results are written
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
MARK_FIRST_MINUTE: Final = 14 * 60  # a session with no bar from 14:00 on has no mark
MARK_LAST_MINUTE: Final = 14 * 60 + 59  # the bar starting 14:59 completes at 15:00
LOOKBACK: Final = 21
LOOKBACK_LONG: Final = 63
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
FOMC_KINDS: Final = ("statement", "unscheduled_statement")
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"
SEED: Final = 20261204


# ----------------------------------------------------------------------------------------- data
@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """One root's 1-minute bars with price-free helper columns computed once from ``ts``."""

    root: str
    frame: pd.DataFrame  # session, symbol, instrument_id, close, is_front, ts (naive UTC), ...


@dataclass(frozen=True, slots=True, kw_only=True)
class RootSeries:
    """One root on its grid of marked sessions (index = grid session)."""

    root: str
    grid: list[dt.date]
    front: pd.Series  # front symbol at each grid session
    ret_bp: pd.Series  # r_d over (previous grid session, d] in d's front; NaN at the first
    ret_fwd_bp: pd.Series  # return over (a, next grid session] of the contract held from a
    held: pd.Series  # contract held from a's mark to the next grid mark
    roll: pd.Series  # bool: the position changes contract at a's mark
    span: pd.Series  # calendar sessions covered by r_d (2+ when an unmarked session is skipped)
    stress_order_bp: pd.Series  # half of one tick + USD 2.50 per contract, bp per unit DV01
    tick: pd.Series  # minimum price increment (points) of the held contract
    no_mark: list[dt.date]  # calendar sessions whose front has no 14:00-14:59 bar


def prepare_bars(root: str) -> Bars:
    """Read ``root``'s bars and add the mark-window flag (from timestamps only, never prices)."""
    raw = tsm1.bars_1m(root)
    ny = raw["ts"].dt.tz_convert(NY)
    minute = (ny.dt.hour * 60 + ny.dt.minute).to_numpy()
    ny_day = ny.dt.date.to_numpy()
    same_day = ny_day == raw["session_date"].to_numpy()
    in_window = same_day & (minute >= MARK_FIRST_MINUTE) & (minute <= MARK_LAST_MINUTE)
    frame = pd.DataFrame(
        {
            "session": raw["session_date"].to_numpy(),
            "symbol": raw["symbol"].to_numpy(),
            "instrument_id": raw["instrument_id"].to_numpy(),
            "close": raw["close"].to_numpy(dtype=float),
            "is_front": raw["is_front"].to_numpy(),
            "ts": raw["ts"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy(),
            "minute": minute,
            "in_window": in_window,
        }
    )
    if not frame["ts"].is_monotonic_increasing:
        msg = f"{root}: bars are not sorted by time"
        raise ValueError(msg)
    return Bars(root=root, frame=frame)


def marks_of(bars: pd.DataFrame) -> pd.DataFrame:
    """Mark per (session, symbol): close, minute and instrument id of the last 14:00-14:59 bar."""
    sub = bars.loc[bars["in_window"], ["session", "symbol", "instrument_id", "close", "minute"]]
    return sub.groupby(["session", "symbol"], sort=True).last()


def fronts_of(bars: pd.DataFrame) -> pd.Series:
    """The extract's front symbol per session (``is_front``); exactly one per session."""
    f = bars.loc[bars["is_front"], ["session", "symbol"]].drop_duplicates()
    if f["session"].duplicated().any():
        msg = "more than one front contract in a session"
        raise ValueError(msg)
    return f.set_index("session")["symbol"].sort_index()


type TickBook = Mapping[tuple[int, str], list[tuple[dt.date, dt.date, float]]]


def load_ticks(ids: set[int]) -> TickBook:
    """Minimum price increment (points) per (instrument id, symbol) with its definition dates.

    Databento reuses instrument ids and CME reuses symbols a decade apart (ZTU0 in 2010 and 2020),
    so a tick is looked up by id, symbol and date (``tick_of``), never by id alone.
    """
    table = pq.read_table(
        tsm1.study_dir() / "instruments.parquet",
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
    """Tick of contract ``symbol`` (id ``iid``) on ``day``: the definition nearest that date."""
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


def build_root(
    root: str,
    marks: pd.DataFrame,
    fronts: pd.Series,
    calendar: Sequence[dt.date],
    ticks: TickBook,
) -> RootSeries:
    """Grid, single-contract daily returns, held contract, rolls and stress cost of one root."""
    close: dict[tuple[dt.date, str], float] = marks["close"].to_dict()
    iid: dict[tuple[dt.date, str], int] = marks["instrument_id"].to_dict()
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
    ticks_held = np.full(n, np.nan)
    for i in range(n):
        key = (grid[i], held[i])
        if key in close:
            p = close[key]
            tick = tick_of(ticks, int(iid[key]), key[1], key[0])
            ticks_held[i] = tick
            rt = 1e4 * (tick / p + STRESS_FEE_USD / (p / 100 * FACE[root])) / dur
            stress[i] = rt / 2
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
        tick=pd.Series(ticks_held, index=idx),
        no_mark=no_mark,
    )


# -------------------------------------------------------------------------------------- signals
@dataclass(frozen=True, slots=True, kw_only=True)
class Schedule:
    """Decision sessions: weekly and monthly, and calendar weeks with no marked session."""

    weekly: list[dt.date]
    monthly: list[dt.date]
    weeks_without_mark: list[str]


def schedule(grid: Sequence[dt.date], calendar: Sequence[dt.date]) -> Schedule:
    """Last grid session of each ISO week and of each month (weeks enumerated on the calendar)."""
    g = pd.Series(pd.to_datetime([str(d) for d in grid]))
    iso = g.dt.isocalendar()
    weekly = sorted(g.groupby([iso["year"], iso["week"]]).max().dt.date.tolist())
    monthly = sorted(g.groupby([g.dt.year, g.dt.month]).max().dt.date.tolist())
    cal = pd.Series(pd.to_datetime([str(d) for d in calendar])).dt.isocalendar()
    cal_weeks = {(int(a), int(b)) for a, b in zip(cal["year"], cal["week"], strict=True)}
    grid_weeks = {(int(a), int(b)) for a, b in zip(iso["year"], iso["week"], strict=True)}
    missing = sorted(f"{a}-W{b:02d}" for a, b in cal_weeks - grid_weeks)
    return Schedule(weekly=weekly, monthly=monthly, weeks_without_mark=missing)


def momentum(rs: RootSeries, lookback: int) -> pd.Series:
    """S_t: sum of the last ``lookback`` grid returns ending at t; NaN unless all exist."""
    return rs.ret_bp.rolling(lookback, min_periods=lookback).sum()


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule: decisions, target weights and the first scored decision."""

    name: str
    candidate_id: str
    root: str
    freq: str  # week | month
    decisions: list[dt.date]
    signal: pd.Series  # S at each decision (NaN when undefined)
    weight: pd.Series  # target weight at each decision; 0 before ``start``
    start: int  # index of the first scored decision (first defined weight)
    z: pd.Series  # S / expanding sd of S over earlier decisions (reporting)


def make_variant(
    name: str,
    candidate_id: str,
    rs: RootSeries,
    decisions: list[dt.date],
    *,
    lookback: int,
    rule: str,
    start_at: dt.date | None = None,
) -> Variant:
    """Target weights at ``decisions`` from data up to each decision's 15:00 mark only.

    ``rule``: sign | long_only | scaled | always_long. A rule is scored from its first decision
    with a defined weight (``start_at`` overrides it for the benchmark); afterwards an undefined
    signal means flat.
    """
    s = momentum(rs, lookback).reindex(decisions)
    sd_prior = s.expanding(min_periods=2).std(ddof=1).shift(1)  # strictly earlier decisions
    z = s / sd_prior
    match rule:
        case "sign":
            w = np.sign(s)
        case "long_only":
            w = (s > 0).astype(float).where(s.notna())
        case "scaled":
            w = z.clip(-1.0, 1.0)
        case "always_long":
            w = pd.Series(1.0, index=s.index)
        case _:
            msg = f"unknown rule {rule}"
            raise ValueError(msg)
    defined = w.notna().to_numpy()
    if start_at is not None:
        start = decisions.index(start_at)
    else:
        if not defined.any():
            msg = f"{name}: no decision has a defined weight"
            raise ValueError(msg)
        start = int(np.argmax(defined))
    w = w.fillna(0.0)
    w.iloc[:start] = 0.0
    return Variant(
        name=name,
        candidate_id=candidate_id,
        root=rs.root,
        freq="week",
        decisions=decisions,
        signal=s,
        weight=w,
        start=start,
        z=z,
    )


def all_variants(
    series: Mapping[str, RootSeries], sch: Mapping[str, Schedule]
) -> dict[str, Variant]:
    """H1, the five secondary rules and the always-long benchmark."""
    zt, zf = series["ZT"], series["ZF"]
    wk = sch["ZT"].weekly
    h1 = make_variant("H1", "TSM-1/H1/base", zt, wk, lookback=LOOKBACK, rule="sign")
    s2 = make_variant(
        "S2_monthly", "TSM-1/S2/monthly", zt, sch["ZT"].monthly, lookback=LOOKBACK, rule="sign"
    )
    return {
        "H1": h1,
        "S1_zf": make_variant(
            "S1_zf", "TSM-1/S1/zf", zf, sch["ZF"].weekly, lookback=LOOKBACK, rule="sign"
        ),
        "S2_monthly": replace(s2, freq="month"),
        "S3_longonly": make_variant(
            "S3_longonly", "TSM-1/S3/longonly", zt, wk, lookback=LOOKBACK, rule="long_only"
        ),
        "S4_lookback63": make_variant(
            "S4_lookback63", "TSM-1/S4/lookback63", zt, wk, lookback=LOOKBACK_LONG, rule="sign"
        ),
        "S5_scaled": make_variant(
            "S5_scaled", "TSM-1/S5/scaled", zt, wk, lookback=LOOKBACK, rule="scaled"
        ),
        "B_always_long": make_variant(
            "B_always_long",
            "TSM-1/B/always-long",
            zt,
            wk,
            lookback=LOOKBACK,
            rule="always_long",
            start_at=wk[h1.start],
        ),
    }


# ------------------------------------------------------------------------------------ simulation
def simulate(rs: RootSeries, v: Variant, order_cost_bp: float) -> pd.DataFrame:
    """Grid-level path: weight held over (a, next a], gross, orders, desk and stress cost at a.

    The weight changes only at decisions and is closed at the last grid session (no next mark).
    """
    w = pd.Series(np.nan, index=rs.ret_bp.index)
    w.loc[v.decisions] = v.weight.to_numpy()
    w = w.ffill().fillna(0.0)
    w.iloc[-1] = 0.0
    prev = w.shift(1, fill_value=0.0)
    n = np.where(rs.roll, prev.abs() + w.abs(), (w - prev).abs())
    held_pnl = w.to_numpy() * rs.ret_fwd_bp.to_numpy()
    bad = (w.to_numpy() != 0) & ~np.isfinite(held_pnl)
    if bad.any():
        msg = f"{v.name}: a held interval has no return ({rs.ret_bp.index[bad][:3].tolist()})"
        raise ValueError(msg)
    stress = n * rs.stress_order_bp.to_numpy()
    if not np.isfinite(stress[n > 0]).all():
        msg = f"{v.name}: an order has no stress price"
        raise ValueError(msg)
    return pd.DataFrame(
        {
            "w": w.to_numpy(),
            "gross": np.nan_to_num(held_pnl),
            "orders": n,
            "desk": n * order_cost_bp,
            "stress": np.where(n > 0, stress, 0.0),
            "ret": rs.ret_fwd_bp.to_numpy(),
            "roll_held": rs.roll.to_numpy() & (w.to_numpy() != 0),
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


def periods(path: pd.DataFrame, v: Variant, calendar: Sequence[dt.date]) -> pd.DataFrame:
    """Aggregate the path into decision periods [D_k, D_k+1), scored from ``v.start``.

    The last decision has no next 15:00 mark inside the extract: it is listed, and the orders that
    close the previous period's position at its mark are charged to the previous period.
    """
    dec = np.array(v.decisions, dtype="datetime64[D]")
    grid = np.array(path.index, dtype="datetime64[D]")
    k = np.searchsorted(dec, grid, side="right") - 1
    df = path.assign(k=k, ret=path["ret"].fillna(0.0))
    df = df.loc[df["k"] >= 0]
    agg = df.groupby("k").agg(
        gross=("gross", "sum"),
        desk=("desk", "sum"),
        stress=("stress", "sum"),
        orders=("orders", "sum"),
        ret_sum=("ret", "sum"),
        roll=("roll_held", "any"),
    )
    out = pd.DataFrame({"decision": v.decisions, "weight": v.weight.to_numpy()}).join(agg)
    last = len(out) - 1
    for col in ("desk", "stress"):
        out.loc[last - 1, col] += out.loc[last, col]
    out = out.assign(
        prev_weight=out["weight"].shift(1, fill_value=0.0),
        next_decision=[*v.decisions[1:], None],
        signal_sign=np.sign(v.signal.to_numpy()),
        z=v.z.to_numpy(),
    )
    out = out.iloc[v.start : last].reset_index(drop=True)
    cal = np.array(calendar, dtype="datetime64[D]")
    a = np.searchsorted(cal, np.array(out["decision"], dtype="datetime64[D]"), side="right")
    b = np.searchsorted(cal, np.array(out["next_decision"], dtype="datetime64[D]"), side="right")
    return out.assign(
        net=out["gross"] - out["desk"],
        net_stress=out["gross"] - out["stress"],
        sessions=b - a,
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
    """Best and worst period, mean without each, leave-one-year-out NW t range."""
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


def summarize(p: pd.DataFrame, per_year: float) -> dict[str, object]:
    """Headline statistics of one window's periods (net at desk-v1, USD 3k DV01 per order)."""
    net, gross, ns = (p[c].to_numpy(dtype=float) for c in ("net", "gross", "net_stress"))
    m, sd = float(net.mean()), float(net.std(ddof=1))
    w, pw = p["weight"].to_numpy(), p["prev_weight"].to_numpy()
    long_, short_, flat = w > 0, w < 0, w == 0
    if long_.sum() + short_.sum() + flat.sum() != len(p):
        msg = "a period is neither long, short nor flat"
        raise AssertionError(msg)
    side = {}
    for name, sel in (("long", long_), ("short", short_)):
        side[name] = {
            "periods": int(sel.sum()),
            "mean_net_bp": float(net[sel].mean()) if sel.any() else math.nan,
            "mean_gross_bp": float(gross[sel].mean()) if sel.any() else math.nan,
            "nw_t_net": nw_t(net[sel]),
        }
    by_year = {}
    for y, g in p.groupby("year"):
        gw = g["weight"].to_numpy()
        by_year[str(y)] = {
            "periods": len(g),
            "mean_net_bp": float(g["net"].mean()),
            "mean_gross_bp": float(g["gross"].mean()),
            "nw_t_net": nw_t(g["net"].to_numpy()),
            "share_long": float((gw > 0).mean()),
            "share_short": float((gw < 0).mean()),
        }
    usd = m * USD_PER_BP
    return {
        "periods": len(p),
        "position_changes": int((w != pw).sum()),
        "reversals": int((np.sign(w) * np.sign(pw) < 0).sum()),
        "orders": float(p["orders"].sum()),
        "share_long": float(long_.mean()),
        "share_short": float(short_.mean()),
        "share_flat": float(flat.mean()),
        "mean_gross_bp": float(gross.mean()),
        "nw_t_gross": nw_t(gross),
        "mean_net_bp": m,
        "nw_t_net": nw_t(net),
        "nw_lag": nw_lag(len(net)),
        "sd_net_bp": sd,
        "sharpe_annual_net": m / sd * math.sqrt(per_year) if sd > 0 else math.nan,
        "hit_rate_net": float((net > 0).mean()),
        "mean_net_stress_bp": float(ns.mean()),
        "nw_t_net_stress": nw_t(ns),
        "usd_per_period_3k": usd,
        "usd_per_day_3k": usd / float(p["sessions"].mean()),
        "usd_per_year_3k": usd * per_year,
        **concentration(net, p["year"].to_numpy()),
        "by_side": side,
        "by_year": by_year,
    }


def per_window(
    p: pd.DataFrame, per_year: float, windows: Sequence[str]
) -> dict[str, dict[str, object]]:
    """``summarize`` per window (never pooled)."""
    return {w: summarize(p.loc[p["window"] == w], per_year) for w in windows}


def num(d: Mapping[str, object], key: str) -> float:
    """A numeric field of a statistics dict, as float (raises if it is not a number)."""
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
    """Bailey and Lopez de Prado (2014) on per-week Sharpe across this study's candidates."""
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
        "sr_week": sr,
        "sr0_week": sr0,
        "trials": trials,
        "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den)),
    }


# ----------------------------------------------------------------------------------- pipeline
@dataclass(frozen=True, slots=True, kw_only=True)
class Pipeline:
    """Everything derived from bars: root series, schedules and variants."""

    series: dict[str, RootSeries]
    sch: dict[str, Schedule]
    variants: dict[str, Variant]


def run_pipeline(
    bars: Mapping[str, pd.DataFrame], calendar: Sequence[dt.date], ticks: TickBook
) -> Pipeline:
    """Marks -> returns -> signals -> target weights, for every root and variant."""
    series = {
        r: build_root(r, marks_of(bars[r]), fronts_of(bars[r]), calendar, ticks) for r in ROOTS
    }
    sch = {r: schedule(series[r].grid, calendar) for r in ROOTS}
    return Pipeline(series=series, sch=sch, variants=all_variants(series, sch))


def corrupt_from(
    bars: Mapping[str, Bars], cut_utc: np.datetime64, rng: np.random.Generator
) -> dict[str, pd.DataFrame]:
    """Copies of the bar frames whose close is random for every bar starting at or after cut."""
    out = {}
    for r in ROOTS:
        fr = bars[r].frame
        after = fr["ts"].to_numpy() >= cut_utc
        close = fr["close"].to_numpy().copy()
        close[after] = rng.uniform(50.0, 200.0, size=int(after.sum()))
        out[r] = fr.assign(close=close)
    return out


def mark_utc(day: dt.date, minute: int) -> np.datetime64:
    """``minute`` (minutes after midnight New York) on ``day`` as a naive UTC datetime64."""
    t = dt.datetime.combine(day, dt.time(minute // 60, minute % 60))
    return pd.Timestamp(t, tz=NY).tz_convert("UTC").tz_localize(None).to_datetime64()


def causality_check(
    bars: Mapping[str, Bars],
    calendar: Sequence[dt.date],
    ticks: TickBook,
    base: Pipeline,
) -> dict[str, object]:
    """Corrupt every bar from each decision's 15:00 mark on; earlier signals and weights hold.

    Every cutoff is a decision (weekly or monthly, both roots). Prices of all bars starting at or
    after 15:00 New York on the cutoff session get random values; the whole pipeline is rerun from
    the bars; every variant's S and target weight at decisions on or before the cutoff must be
    identical to the uncorrupted run. Positive control: corrupting from 14:59 (the mark bar itself)
    must change H1's S at the cutoff, so the check can fail.
    """
    rng = np.random.default_rng(SEED)
    cutoffs = sorted({d for v in base.variants.values() for d in v.decisions})
    n_cmp = 0
    for cut in cutoffs:
        new = run_pipeline(corrupt_from(bars, mark_utc(cut, 15 * 60), rng), calendar, ticks)
        for name, v in base.variants.items():
            nv = new.variants[name]
            k = sum(1 for d in v.decisions if d <= cut)
            if nv.decisions[:k] != v.decisions[:k]:
                msg = f"causality: {name} decisions changed at cutoff {cut}"
                raise AssertionError(msg)
            same_s = np.array_equal(
                v.signal.to_numpy()[:k], nv.signal.to_numpy()[:k], equal_nan=True
            )
            same_w = np.array_equal(v.weight.to_numpy()[:k], nv.weight.to_numpy()[:k])
            if not (same_s and same_w):
                msg = f"causality violated: {name} at cutoff {cut}"
                raise AssertionError(msg)
            n_cmp += k
    h1 = base.variants["H1"]
    controls = h1.decisions[h1.start :: 60]
    for cut in controls:
        new = run_pipeline(
            corrupt_from(bars, mark_utc(cut, MARK_LAST_MINUTE), rng), calendar, ticks
        )
        i = h1.decisions.index(cut)
        if new.variants["H1"].signal.iloc[i] == h1.signal.iloc[i]:
            msg = f"positive control failed at {cut}: corrupting the mark bar left S unchanged"
            raise AssertionError(msg)
    return {
        "cutoffs": len(cutoffs),
        "decision_values_compared": n_cmp,
        "passed": True,
        "corrupted": "close of every ZT and ZF bar starting at or after 15:00 NY on the cutoff",
        "positive_control_cutoffs": len(controls),
        "positive_control": "corrupting from the 14:59 bar changes H1's S at the cutoff: passed",
    }


# ----------------------------------------------------------------------------------- reporting
def fomc_dates() -> list[dt.date]:
    """FOMC statement dates (scheduled and unscheduled) from the project calendar."""
    f = pd.read_csv(REPO / "configs" / "calendars" / "fomc_dates.csv")
    f = f.loc[f["kind"].isin(FOMC_KINDS)]
    return sorted(pd.to_datetime(f["date"]).dt.date.tolist())


def fomc_flag(p: pd.DataFrame, dates: Sequence[dt.date]) -> np.ndarray:
    """True when a statement date X lies in (D_k, D_k+1]; statements precede the 15:00 mark."""
    x = np.array(dates, dtype="datetime64[D]")
    a = np.array(p["decision"], dtype="datetime64[D]")
    b = np.array(p["next_decision"], dtype="datetime64[D]")
    return np.searchsorted(x, b, side="right") > np.searchsorted(x, a, side="right")


def diagnostics(h1: pd.DataFrame, fomc: np.ndarray) -> dict[str, object]:
    """FOMC-week removal and correlation with the weekly ZT yield-change proxy, per window."""
    out: dict[str, object] = {}
    for w in WINDOWS:
        m = (h1["window"] == w).to_numpy()
        net = h1.loc[m, "net"].to_numpy()
        fm = fomc[m]
        dy = -h1.loc[m, "ret_sum"].to_numpy()
        out[w] = {
            "fomc_weeks": int(fm.sum()),
            "ex_fomc": {
                "weeks": int((~fm).sum()),
                "mean_net_bp": float(net[~fm].mean()),
                "nw_t_net": nw_t(net[~fm]),
            },
            "fomc_only": {
                "weeks": int(fm.sum()),
                "mean_net_bp": float(net[fm].mean()),
                "nw_t_net": nw_t(net[fm]),
            },
            "corr_net_vs_weekly_zt_yield_change_proxy": float(np.corrcoef(net, dy)[0, 1]),
        }
    return out


def secondary_tests(per: Mapping[str, pd.DataFrame]) -> dict[str, dict[str, object]]:
    """The five development-only tests: one-sided NW p of mean net > 0, Holm across the five."""
    out: dict[str, dict[str, object]] = {}
    for name in ("S1_zf", "S2_monthly", "S3_longonly", "S4_lookback63", "S5_scaled"):
        p = per[name]
        p = p.loc[p["window"] == "development"]
        per_year = 12.0 if name == "S2_monthly" else 52.0
        s = summarize(p, per_year)
        t = num(s, "nw_t_net")
        s["p_one_sided"] = float(1 - stats.norm.cdf(t))
        out[name] = s
    adj = holm([num(v, "p_one_sided") for v in out.values()])
    for v, a in zip(out.values(), adj, strict=True):
        v["holm_p"] = a
        v["pass_holm_5pct"] = bool(a < 0.05 and num(v, "mean_net_bp") > 0)
    return out


def trial_rows(
    per: Mapping[str, pd.DataFrame], variants: Mapping[str, Variant], code: str
) -> list[dict[str, object]]:
    """One record per evaluated candidate, window and metric (``trials.jsonl``)."""
    rows: list[dict[str, object]] = []
    plan = {
        name: (
            ("development", "validation") if name in {"H1", "B_always_long"} else ("development",)
        )
        for name in per
    }
    for name, wins in plan.items():
        v = variants[name]
        unit_metric = "net_bp_per_month" if v.freq == "month" else "net_bp_per_week"
        note = {
            "H1": "weekly sign of ZT 21-session return; desk net at USD 3k DV01 per order",
            "B_always_long": "benchmark, not a test: always long ZT, rolls only",
            "S1_zf": "ZF instead of ZT (D = 4.1)",
            "S2_monthly": "month-end decisions, 21-session signal; statistics per month",
            "S3_longonly": "long when S > 0, flat otherwise",
            "S4_lookback63": "63-session lookback",
            "S5_scaled": "weight S / expanding sd of earlier S, clipped at +-1",
        }[name]
        for w in wins:
            x = per[name].loc[per[name]["window"] == w, "net"].to_numpy()
            for metric, value, unit in (
                (unit_metric, float(x.mean()), "bp"),
                ("nw_t", nw_t(x), "t"),
            ):
                rows.append(
                    {
                        "candidate_id": v.candidate_id,
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": metric,
                        "value": value,
                        "unit": unit,
                        "n_obs": len(x),
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": note,
                    }
                )
    return rows


def weeks_table(per: Mapping[str, pd.DataFrame], fomc: np.ndarray) -> pd.DataFrame:
    """Weekly H1 table: dates, positions, signal sign and z, derived returns only (no prices)."""
    h1 = per["H1"]
    out = pd.DataFrame(
        {
            "decision_date": h1["decision"].astype("str"),
            "next_decision_date": h1["next_decision"].astype("str"),
            "window": h1["window"],
            "h1_position": h1["weight"].astype(int),
            "signal_sign": h1["signal_sign"].fillna(0).astype(int),
            "signal_z_expanding": h1["z"].round(2),
            "fomc_week": fomc,
            "roll_in_week": h1["roll"],
            "zt_yield_change_proxy_bp": (-h1["ret_sum"]).round(3),
            "h1_gross_bp": h1["gross"].round(3),
            "h1_net_bp": h1["net"].round(3),
            "h1_net_stress_bp": h1["net_stress"].round(3),
        }
    )
    b = per["B_always_long"].set_index(per["B_always_long"]["decision"].astype("str"))
    out["always_long_net_bp"] = b["net"].reindex(out["decision_date"]).round(3).to_numpy()
    for name in ("S1_zf", "S3_longonly", "S4_lookback63", "S5_scaled"):
        s = per[name].set_index(per[name]["decision"].astype("str"))
        out[f"{name}_net_bp"] = s["net"].reindex(out["decision_date"]).round(3).to_numpy()
    return out


# ---------------------------------------------------------------------------------------- main
def data_checks(
    pipe: Pipeline,
    per: Mapping[str, pd.DataFrame],
    calendar: Sequence[dt.date],
    bars: Mapping[str, Bars],
) -> dict[str, object]:
    """Week identity, listed exclusions, rolls, skipped sessions and mark timing."""
    zt = pipe.series["ZT"]
    h1v = pipe.variants["H1"]
    h1 = per["H1"]
    wk = pipe.sch["ZT"].weekly
    warm = [str(d) for d in wk[: h1v.start]]
    last = [str(wk[-1])]
    w = h1["weight"].to_numpy()
    n_long, n_short, n_flat = int((w > 0).sum()), int((w < 0).sum()), int((w == 0).sum())
    n_weeks = len(wk) + len(pipe.sch["ZT"].weeks_without_mark)
    listed = len(warm) + len(last) + len(pipe.sch["ZT"].weeks_without_mark)
    if n_weeks != n_long + n_short + n_flat + listed:
        msg = "a week was dropped silently"
        raise AssertionError(msg)
    marks = marks_of(bars["ZT"].frame)["minute"].to_dict()
    early = [str(d) for d in wk if marks[d, zt.front[d]] != MARK_LAST_MINUTE]
    mid_flat = [str(d) for d, x in zip(h1["decision"], h1["weight"], strict=True) if x == 0]
    roll_checks = {}
    for r in ROOTS:
        rs = pipe.series[r]
        mins = marks_of(bars[r].frame)["minute"].to_dict()
        roll_days = rs.roll.index[rs.roll.to_numpy()]
        switch = rs.front.ne(rs.front.shift(1)).to_numpy().copy()
        switch[0] = False
        absr = rs.ret_bp.abs().to_numpy()
        roll_checks[r] = {
            "new_contract_marks_not_14_59_on_roll_sessions": sum(
                1 for d in roll_days if mins[d, rs.held[d]] != MARK_LAST_MINUTE
            ),
            "median_abs_return_bp_switch_sessions": float(np.nanmedian(absr[switch])),
            "median_abs_return_bp_other_sessions": float(np.nanmedian(absr[~switch])),
        }
    return {
        "calendar_sessions": len(calendar),
        "weeks_identity": f"{n_weeks} calendar weeks = {n_long} long + {n_short} short + "
        f"{n_flat} flat + {listed} listed",
        "weeks_listed": {
            "warm_up_fewer_than_21_returns": warm,
            "last_decision_no_next_mark_in_extract": last,
            "calendar_weeks_without_marked_session": pipe.sch["ZT"].weeks_without_mark,
        },
        "flat_weeks_scored": mid_flat,
        "sessions_without_mark": {r: len(pipe.series[r].no_mark) for r in ROOTS},
        "zt_sessions_without_mark": [str(d) for d in zt.no_mark],
        "returns_spanning_an_unmarked_session": {
            r: int((pipe.series[r].span > 1).sum()) for r in ROOTS
        },
        "returns_missing_inside_grid": {
            r: int(pipe.series[r].ret_bp.iloc[1:].isna().sum()) for r in ROOTS
        },
        "rolls": {r: int(pipe.series[r].roll.sum()) for r in ROOTS},
        "zt_decision_marks_not_14_59": early,
        "zt_decisions_not_friday": [str(d) for d in wk if d.weekday() != 4],
        "weekly_decisions_zt_equal_zf": pipe.sch["ZT"].weekly == pipe.sch["ZF"].weekly,
        "roll_checks": roll_checks,
        "ticks_used_by_year_32nds": {
            r: {
                str(y): sorted({round(float(t) * 32, 4) for t in g.dropna()})
                for y, g in pipe.series[r].tick.groupby([d.year for d in pipe.series[r].grid])
            }
            for r in ROOTS
        },
    }


def main() -> None:
    """Run the study and write results.json, weeks.csv and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    calendar = sorted(tsm1.sessions()["session_date"].tolist())
    bars = {r: prepare_bars(r) for r in ROOTS}
    ids = {int(i) for b in bars.values() for i in b.frame["instrument_id"].unique()}
    ticks = load_ticks(ids)
    table = desk_cost.load(tsm1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ROOTS}  # never written out
    pipe = run_pipeline({r: b.frame for r, b in bars.items()}, calendar, ticks)

    per = {}
    for name, v in pipe.variants.items():
        path = simulate(pipe.series[v.root], v, cost[v.root])
        per[name] = periods(path, v, calendar)

    h1, bench = per["H1"], per["B_always_long"]
    if h1["decision"].tolist() != bench["decision"].tolist():
        msg = "benchmark weeks differ from H1 weeks"
        raise AssertionError(msg)
    fomc = fomc_flag(h1, fomc_dates())
    win = tuple(WINDOWS)
    diff = {}
    for w in win:
        m = h1["window"] == w
        d = (h1.loc[m, "net"] - bench.loc[m, "net"]).to_numpy()
        diff[w] = {
            "weeks": len(d),
            "mean_bp": float(d.mean()),
            "nw_t": nw_t(d),
            "usd_per_week_3k": float(d.mean()) * USD_PER_BP,
            "corr_h1_vs_always_long": float(
                np.corrcoef(h1.loc[m, "net"], bench.loc[m, "net"])[0, 1]
            ),
        }

    h1_rep = per_window(h1, 52.0, win)
    sec = secondary_tests(per)
    dev = h1["window"] == "development"
    trial_srs = [float(h1.loc[dev, "net"].mean() / h1.loc[dev, "net"].std(ddof=1))]
    for name, s in sec.items():
        scale = math.sqrt(12) if name == "S2_monthly" else math.sqrt(52)
        trial_srs.append(num(s, "sharpe_annual_net") / scale)
    dsr = deflated_sharpe(h1.loc[dev, "net"].to_numpy(), trial_srs)

    dv, va = h1_rep["development"], h1_rep["validation"]
    k1 = not (num(dv, "mean_net_bp") <= 0 or num(dv, "nw_t_net") < 1.5)
    k2 = num(va, "mean_net_bp") > 0
    kill = {
        "1_development": {
            "rule": "mean weekly net <= 0 or NW t < 1.5 -> reject",
            "mean_net_bp": dv["mean_net_bp"],
            "nw_t": dv["nw_t_net"],
            "verdict": "pass" if k1 else "reject",
        },
        "2_validation": {
            "rule": "mean weekly net <= 0 -> reject",
            "mean_net_bp": va["mean_net_bp"],
            "verdict": "pass" if k2 else "reject",
        },
        "3_l1_to_l2": "only if 1 and 2 pass: Grok and Antigravity blind studies, round 2, holdout",
        "overall": "reject" if not (k1 and k2) else "pass development and validation (L1 -> L2)",
    }

    causal = causality_check(bars, calendar, ticks, pipe)
    results = {
        "study": "TSM-1",
        "researcher": "claude",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "units": "per decision period: yield bp per unit DV01 (x 3,000 = USD at USD 3k DV01); "
        "net = gross - desk-v1 cost at USD 3k DV01 per order",
        "h1": h1_rep,
        "benchmark_always_long": per_window(bench, 52.0, win),
        "h1_minus_always_long": diff,
        "diagnostics": diagnostics(h1, fomc),
        "secondary_development": sec,
        "deflated_sharpe_h1_development": dsr,
        "kill_criteria": kill,
        "n_variants_evaluated": 1 + len(sec),
        "variant_first_scored_decision": {
            n: str(v.decisions[v.start]) for n, v in pipe.variants.items()
        },
        "causality_check": causal,
        "data_checks": data_checks(pipe, per, calendar, bars),
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=float) + "\n")
    weeks_table(per, fomc).to_csv(HERE / "weeks.csv", index=False)
    rows = trial_rows(per, pipe.variants, code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    brief = {
        "h1": {
            w: {
                k: h1_rep[w][k]
                for k in (
                    "periods",
                    "mean_gross_bp",
                    "mean_net_bp",
                    "nw_t_net",
                    "share_long",
                    "position_changes",
                )
            }
            for w in win
        },
        "minus_always_long": diff,
        "kill": kill["overall"],
        "secondary": {
            k: (
                round(num(v, "mean_net_bp"), 3),
                round(num(v, "nw_t_net"), 2),
                round(num(v, "holm_p"), 3),
            )
            for k, v in sec.items()
        },
    }
    print(json.dumps(brief, indent=1, default=float))


if __name__ == "__main__":
    main()
