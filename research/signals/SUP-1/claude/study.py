#!/usr/bin/env python3
"""SUP-1 study (Claude, round 1): privately held duration supply and the ZT-ZN curve.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/SUP-1/claude/study.py

Implements ``research/signals/SUP-1/README.md`` with Amendment 1. Reads only
``ustalpha.studies.sup1``. Steps:

1. Marks (``PROCESS.md`` 2b, C1): per root and contract, the close of the last 1-minute bar starting
   14:00..14:59 New York on the session's calendar day (14:59 when present). Grid = sessions where
   ZT, ZF, ZN and ZB all have a mark of the extract's front; other sessions are listed.
2. Returns over (grid session i-1, i] in the extract's front at i (a leg rolls at the mark of the
   last grid session before its front switches; no return spans two contracts):
   r = (P_i / P_{i-1} - 1) * 1e4 / D, yield bp per unit long DV01.
3. Decisions: the last grid session of each calendar month, 15:00 New York. The latest supply row
   with ``mspd_published`` at or before the decision (asserted to be month m - 1's statement);
   X = 12-month change of ``ratio_private``; z = X / sd of X over earlier decisions (from the first
   X, decision 2004-08; at least 36 earlier values); target clip(z, -1, 1); trade only when
   |target - held| >= 0.25. Decisions before the futures extract (2003-08 .. 2010-05) exist only to
   feed the expanding statistics; they are proxied by the month's last weekday.
4. Monthly P&L per unit (one unit = USD 3k DV01 per leg), legs summed; desk cost per order at USD 3k
   DV01 per leg (|dw| orders per leg per change; |w_old| + |w_new| orders per leg at a roll, which
   is 2|w| when the weight does not change at the roll); the tick + fee stress.
5. Statistics per window, benchmarks (zero, static curve, gross-supply rule), diagnostics, the five
   secondary tests (development, Holm), deflated Sharpe, kill criteria, a causality self-check.

Writes ``results.json`` and ``trials.jsonl`` next to this file. No price or cost parameter is
written or printed: only dates, positions, supply ratios and z-scores, and derived returns.
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import sup1

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 11.5}  # pre-registered (section 1.1)
FACE: Final = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "ZB": 100_000}
SIZE_K: Final = 3.0  # USD k DV01 per order per leg: the only public desk size
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
MARK_FIRST: Final = 14 * 60
MARK_LAST: Final = 14 * 60 + 59  # the 14:59 bar completes at 15:00
BAND: Final = 0.25
CHANGE_MONTHS: Final = 12
MIN_EARLIER: Final = 36
SUPPLY_COLS: Final = (
    "coupons_gross_par",
    "coupons_private_par",
    "tye_gross",
    "tye_private",
    "bills_gross",
    "bills_private",
    "gdp_usd",
    "ratio_gross",
    "ratio_private",
)
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
SEED: Final = 20261204
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"

CURVE: Final = {"ZN": 1.0, "ZT": -1.0}  # +1 unit = long ZN DV01, short ZT DV01
# variant -> (legs: root -> sign per unit, signal key)
VARIANTS: Final[dict[str, tuple[dict[str, float], str]]] = {
    "H1": (CURVE, "private_change"),
    "S1_zn": ({"ZN": 1.0}, "private_change"),
    "S2_level": (CURVE, "private_level"),
    "S3_bill_share": (CURVE, "bill_share_change"),
    "S4_zfzb": ({"ZB": 1.0, "ZF": -1.0}, "private_change"),
    "S5_gross": (CURVE, "gross_change"),
    "B_static": (CURVE, "static"),
}
SIGN: Final = {"bill_share_change": -1.0}  # S3: more bills (fewer coupons) -> short the curve
SECONDARY: Final = ("S1_zn", "S2_level", "S3_bill_share", "S4_zfzb", "S5_gross")
CANDIDATE: Final = {
    "H1": "SUP-1/H1/base",
    "S1_zn": "SUP-1/S1/zn",
    "S2_level": "SUP-1/S2/level",
    "S3_bill_share": "SUP-1/S3/bill-share",
    "S4_zfzb": "SUP-1/S4/zfzb",
    "S5_gross": "SUP-1/S5/gross",
    "B_static": "SUP-1/B/static-curve",
}


# ------------------------------------------------------------------------------------------ data
@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Every input the signals and P&L read (the causality check corrupts copies of these)."""

    marks: dict[str, pd.DataFrame]
    supply: pd.DataFrame


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Per-root arrays on the grid (index i = grid session i)."""

    sessions: list[dt.date]
    ret: dict[str, FloatArray]  # yield bp per unit long DV01 over (i-1, i]; ret[0] is NaN
    roll: dict[str, BoolArray]  # the leg rolls at session i's mark (front(i+1) != front(i))
    stress_old_bp: dict[str, FloatArray]  # half a stress round trip in the contract held into i
    stress_new_bp: dict[str, FloatArray]  # half a stress round trip in the contract held after i


def load_marks(root: str) -> pd.DataFrame:
    """15:00 New York marks per (session_date, symbol): close, instrument id, bar minute (NY)."""
    bars = sup1.bars_1m(root)
    ny = bars["ts"].dt.tz_convert(NY)
    day = pd.to_datetime(bars["session_date"].astype("str"))
    minute = ny.dt.hour * 60 + ny.dt.minute
    keep = (ny.dt.tz_localize(None).dt.normalize() == day) & minute.between(MARK_FIRST, MARK_LAST)
    sub = bars.loc[keep, ["session_date", "symbol", "instrument_id", "close"]].assign(
        minute=minute[keep]
    )
    return sub.groupby(["session_date", "symbol"], sort=True).last()


def load_fronts() -> pd.DataFrame:
    """The extract's front symbol per session (rows, ``datetime.date``) and root (columns)."""
    rolls = pd.read_parquet(sup1.study_dir() / "rolls.parquet")
    rolls = rolls.assign(session=rolls["session_date"].dt.date)
    return rolls.pivot_table(
        index="session", columns="root", values="front_symbol", aggfunc="first"
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class TickBook:
    """Tick (points) and live dates per (instrument id, symbol) of the four roots."""

    table: dict[tuple[int, str], tuple[float, dt.date, dt.date]]

    def tick(self, iid: int, sym: str, day: dt.date) -> float:
        """Tick looked up by instrument id, symbol and date together (C1 rule)."""
        row = self.table.get((iid, sym))
        if row is None:
            msg = f"no definition for {sym} ({iid})"
            raise KeyError(msg)
        tick, start, end = row
        if not start <= day <= end:
            msg = f"{sym} ({iid}) is not live on {day}"
            raise ValueError(msg)
        return tick


def load_ticks() -> TickBook:
    """The instrument definitions of the four roots as a ``TickBook``."""
    cols = ["instrument_id", "raw_symbol", "activation", "expiration", "min_price_increment"]
    t = pd.read_parquet(
        sup1.study_dir() / "instruments.parquet", columns=cols, filters=[("root", "in", ROOTS)]
    )
    if t.duplicated(["instrument_id", "raw_symbol"]).any():
        msg = "an (instrument id, symbol) pair has two definitions"
        raise ValueError(msg)
    table = {
        (int(i), str(s)): (float(p), a.date(), e.date())
        for i, s, a, e, p in zip(
            t["instrument_id"],
            t["raw_symbol"],
            t["activation"],
            t["expiration"],
            t["min_price_increment"],
            strict=True,
        )
    }
    return TickBook(table=table)


def lookup(
    marks: pd.DataFrame, col: str, days: Sequence[dt.date], syms: Sequence[str]
) -> FloatArray:
    """``marks[col]`` at (day, symbol) pairs; NaN where absent."""
    key = pd.MultiIndex.from_arrays([list(days), list(syms)])
    return marks[col].reindex(key).to_numpy(dtype=float)


def build_grid(marks: Mapping[str, pd.DataFrame], fronts: pd.DataFrame) -> list[dt.date]:
    """Sessions where every root has a mark of its extract front."""
    days = list(fronts.index)
    ok = np.ones(len(days), dtype=bool)
    for r in ROOTS:
        ok &= np.isfinite(lookup(marks[r], "close", days, list(fronts[r].astype("str"))))
    return [d for d, k in zip(days, ok, strict=True) if k]


def half_stress_bp(tick: FloatArray, price: FloatArray, root: str) -> FloatArray:
    """Half of one tick + fee round trip (one order), yield bp per unit DV01."""
    rt = 1e4 * (tick / price + STRESS_FEE_USD / (price / 100 * FACE[root])) / DURATION[root]
    return rt / 2.0


def build_market(
    marks: Mapping[str, pd.DataFrame], fronts: pd.DataFrame, grid: list[dt.date], ticks: TickBook
) -> Market:
    """Single-contract returns, roll flags and stress costs per root on the grid."""
    ret, roll, s_old, s_new = {}, {}, {}, {}
    n = len(grid)
    for r in ROOTS:
        front = fronts.loc[grid, r].astype("str").to_list()
        p_end = lookup(marks[r], "close", grid, front)
        p_start = np.full(n, np.nan)
        p_start[1:] = lookup(marks[r], "close", grid[:-1], front[1:])
        if not (np.isfinite(p_start[1:]).all() and np.isfinite(p_end).all()):
            msg = f"{r}: a held contract lacks a mark at an interval end (would cross a roll)"
            raise ValueError(msg)
        ret[r] = 1e4 * (p_end / p_start - 1.0) / DURATION[r]
        after = [*front[1:], front[-1]]
        roll[r] = np.array([a != b for a, b in zip(front, after, strict=True)])
        legs = {}
        for name, syms in (("old", front), ("new", after)):
            price = lookup(marks[r], "close", grid, syms)
            iid = lookup(marks[r], "instrument_id", grid, syms)
            tick = np.array(
                [ticks.tick(int(i), s, d) for i, s, d in zip(iid, syms, grid, strict=True)]
            )
            legs[name] = half_stress_bp(tick, price, r)
        s_old[r], s_new[r] = legs["old"], legs["new"]
    return Market(sessions=grid, ret=ret, roll=roll, stress_old_bp=s_old, stress_new_bp=s_new)


def ny_1500_utc(days: Sequence[dt.date]) -> pd.Series:
    """15:00 New York on each date, as UTC timestamps."""
    local = pd.to_datetime([str(d) for d in days]) + pd.Timedelta(hours=15)
    return pd.Series(local.tz_localize(NY).tz_convert("UTC"))


# -------------------------------------------------------------------------------------- signals
@dataclass(frozen=True, slots=True, kw_only=True)
class Decisions:
    """Monthly decisions in the futures extract: grid index, date and month label (``YYYY-MM``)."""

    idx: IntArray
    date: list[dt.date]
    month: list[str]


def decisions_of(grid: list[dt.date]) -> Decisions:
    """The last grid session (a session with a 15:00 mark) of every calendar month."""
    s = pd.Series(range(len(grid)), index=pd.to_datetime([str(d) for d in grid]))
    idx = [int(g.iloc[-1]) for _, g in s.groupby([s.index.year, s.index.month])]
    arr = np.array(idx, dtype=np.int64)
    return Decisions(idx=arr, date=[grid[i] for i in arr], month=[f"{grid[i]:%Y-%m}" for i in arr])


@dataclass(frozen=True, slots=True, kw_only=True)
class SupplyCalendar:
    """Every decision used by the expanding statistics: pre-extract proxies, then the extract's."""

    month: list[str]
    ts: pd.Series  # decision time (UTC)
    n_pre: int  # decisions before the futures extract (proxied by the month's last weekday)


def supply_calendar(supply: pd.DataFrame, dec: Decisions) -> SupplyCalendar:
    """Decision months from the month after the first statement to the extract's last decision."""
    first = pd.Period(supply["e"].min().strftime("%Y-%m"), freq="M") + 1
    start = pd.Period(dec.month[0], freq="M")
    pre = pd.period_range(first, start - 1, freq="M")
    pre_days = [
        pd.bdate_range(p.start_time, p.end_time.normalize())[-1].date() for p in pre
    ]  # fmt: skip
    months = [p.strftime("%Y-%m") for p in pre] + dec.month
    ts = ny_1500_utc([*pre_days, *dec.date])
    return SupplyCalendar(month=months, ts=ts, n_pre=len(pre))


def usable_rows(supply: pd.DataFrame, cal: SupplyCalendar) -> IntArray:
    """Row position (in ``supply`` sorted by ``e``) of the latest statement usable at each decision.

    Usable means ``mspd_published`` at or before 15:00 New York on the decision date. Asserts the
    row is the statement of month m - 1 (README section 1.2).
    """
    pub = supply["mspd_published"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("M8[ns]")
    at = cal.ts.dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("M8[ns]")
    if not (np.diff(pub) > np.timedelta64(0, "ns")).all():
        msg = "MSPD publication times are not increasing in e"
        raise ValueError(msg)
    pos = np.searchsorted(pub, at, side="right") - 1
    e_month = supply["e"].dt.strftime("%Y-%m").to_numpy()
    for k, (m, p) in enumerate(zip(cal.month, pos, strict=True)):
        want = (pd.Period(m, freq="M") - 1).strftime("%Y-%m")
        if p < 0 or e_month[p] != want:
            got = "none" if p < 0 else e_month[p]
            msg = f"decision {m} (#{k}): latest usable statement is {got}, expected {want}"
            raise AssertionError(msg)
    return pos.astype(np.int64)


def change_z(x: FloatArray) -> FloatArray:
    """z_k = x_k / sd(x_j, j < k), ddof 1, over finite earlier x; NaN with < 36 earlier values."""
    out = np.full(len(x), np.nan)
    for k in range(len(x)):
        v = x[:k][np.isfinite(x[:k])]
        if len(v) >= MIN_EARLIER and np.isfinite(x[k]):
            sd = float(np.std(v, ddof=1))
            out[k] = x[k] / sd if sd > 0 else np.nan
    return out


def level_z(x: FloatArray) -> FloatArray:
    """(x_k - mean(x_j, j < k)) / sd(x_j, j < k), ddof 1; NaN with < 36 earlier values."""
    out = np.full(len(x), np.nan)
    for k in range(len(x)):
        v = x[:k][np.isfinite(x[:k])]
        if len(v) >= MIN_EARLIER and np.isfinite(x[k]):
            sd = float(np.std(v, ddof=1))
            out[k] = (x[k] - float(v.mean())) / sd if sd > 0 else np.nan
    return out


def supply_measures(supply: pd.DataFrame) -> dict[str, FloatArray]:
    """Per statement (sorted by ``e``): the ratios, the bill share and their 12-month changes."""
    months = pd.PeriodIndex(supply["e"].dt.strftime("%Y-%m"), freq="M")
    if not (np.diff(months.asi8) == 1).all():
        msg = "supply statements are not contiguous months"
        raise ValueError(msg)
    priv = supply["ratio_private"].to_numpy(dtype=float)
    gross = supply["ratio_gross"].to_numpy(dtype=float)
    bills = supply["bills_private"].to_numpy(dtype=float)
    share = bills / (bills + supply["coupons_private_par"].to_numpy(dtype=float))

    def change(a: FloatArray) -> FloatArray:
        out = np.full(len(a), np.nan)
        out[CHANGE_MONTHS:] = a[CHANGE_MONTHS:] - a[:-CHANGE_MONTHS]
        return out

    return {
        "private_level": priv,
        "private_change": change(priv),
        "gross_change": change(gross),
        "bill_share": share,
        "bill_share_change": change(share),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Signals:
    """Per extract decision: raw signal X, z, target and held weight per variant."""

    x: dict[str, FloatArray]
    z: dict[str, FloatArray]
    target: dict[str, FloatArray]
    held: dict[str, FloatArray]
    rows: IntArray  # usable statement per extract decision (position in the sorted table)


def band_path(target: FloatArray) -> FloatArray:
    """Held weight per decision: move to the target only when it is >= 0.25 away (start flat)."""
    held = np.zeros(len(target))
    w = 0.0
    for k, t in enumerate(target):
        if abs(t - w) >= BAND:
            w = float(t)
        held[k] = w
    return held


def make_signals(supply: pd.DataFrame, dec: Decisions, static_w: float) -> Signals:
    """Signals of every variant; each uses only statements published by its decision.

    ``static_w`` (benchmark b's constant weight, the development mean |w| of H1) is the one
    quantity fixed from later data; it is excluded from the causality comparison.
    """
    sup = supply.sort_values("e", ignore_index=True)
    cal = supply_calendar(sup, dec)
    pos = usable_rows(sup, cal)
    meas = supply_measures(sup)
    # x per decision (pre-extract proxies included) then z over earlier decisions
    x_all = {k: v[pos] for k, v in meas.items()}
    z_all = {
        "private_change": change_z(x_all["private_change"]),
        "gross_change": change_z(x_all["gross_change"]),
        "bill_share_change": change_z(x_all["bill_share_change"]),
        "private_level": level_z(x_all["private_level"]),
    }
    n0 = cal.n_pre
    xs, zz, tgt, held = {}, {}, {}, {}
    for name, (_, key) in VARIANTS.items():
        if key == "static":
            xs[name] = zz[name] = np.full(len(dec.idx), np.nan)
            tgt[name] = np.full(len(dec.idx), static_w)
            held[name] = tgt[name].copy()
            continue
        z = z_all[key][n0:]
        if len(z) != len(dec.idx) or not np.isfinite(z).all():
            msg = f"{name}: signal undefined at an extract decision"
            raise ValueError(msg)
        xs[name] = x_all[key][n0:]
        zz[name] = z
        tgt[name] = np.clip(SIGN.get(key, 1.0) * z, -1.0, 1.0)
        held[name] = band_path(tgt[name])
    return Signals(x=xs, z=zz, target=tgt, held=held, rows=pos[n0:])


def path_of(held: FloatArray, dec: Decisions, n: int) -> FloatArray:
    """Position after each grid session's mark: the latest decision's held weight (0 before)."""
    w = np.zeros(n)
    ends = [*dec.idx[1:].tolist(), n]
    for k, (a, b) in enumerate(zip(dec.idx.tolist(), ends, strict=True)):
        w[a:b] = held[k]
    return w


# ----------------------------------------------------------------------------------- simulation
@dataclass(frozen=True, slots=True, kw_only=True)
class Pnl:
    """Per-session P&L of one variant (bp per unit, legs summed) and per-leg gross."""

    gross: FloatArray  # over (i-1, i], from the position held after i-1
    desk: FloatArray  # orders at session i's mark
    stress: FloatArray
    leg_gross: dict[str, FloatArray]


def simulate(
    w: FloatArray, legs: Mapping[str, float], mkt: Market, cost: Mapping[str, float]
) -> Pnl:  # fmt: skip
    """Hold ``w`` between marks; orders per leg: |dw|, or |w_old| + |w_new| at the leg's roll."""
    prev = np.concatenate([[0.0], w[:-1]])
    n = len(w)
    gross, desk, stress = np.zeros(n), np.zeros(n), np.zeros(n)
    leg_gross = {}
    for r, sgn in legs.items():
        g = np.zeros(n)
        g[1:] = sgn * prev[1:] * mkt.ret[r][1:]
        if not np.isfinite(g).all():
            msg = "missing return while a position is open"
            raise ValueError(msg)
        leg_gross[r] = g
        gross += g
        rolls = mkt.roll[r]
        orders = np.where(rolls, np.abs(prev) + np.abs(w), np.abs(w - prev))
        desk += orders * cost[r]
        stress += np.where(
            rolls,
            np.abs(prev) * mkt.stress_old_bp[r] + np.abs(w) * mkt.stress_new_bp[r],
            np.abs(w - prev) * mkt.stress_new_bp[r],
        )
    return Pnl(gross=gross, desk=desk, stress=stress, leg_gross=leg_gross)


def window_of(d: dt.date) -> str:
    """Window of a decision date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    msg = f"date {d} outside the windows"
    raise ValueError(msg)


def monthly(p: Pnl, dec: Decisions, sig_held: FloatArray, mkt: Market) -> pd.DataFrame:
    """P&L per scored month k: returns over (D_k, D_k+1], orders at [D_k, D_k+1).

    The last decision has no later mark in the extract: it is not scored (listed by the caller).
    """
    rows = []
    for k in range(len(dec.idx) - 1):
        a, b = int(dec.idx[k]), int(dec.idx[k + 1])
        rows.append(
            {
                "decision": dec.date[k],
                "month": dec.month[k],
                "window": window_of(dec.date[k]),
                "weight": float(sig_held[k]),
                "sessions": b - a,
                "gross": float(p.gross[a + 1 : b + 1].sum()),
                "desk": float(p.desk[a:b].sum()),
                "stress": float(p.stress[a:b].sum()),
                **{f"gross_{r}": float(g[a + 1 : b + 1].sum()) for r, g in p.leg_gross.items()},
                "zt_return": float(mkt.ret["ZT"][a + 1 : b + 1].sum()),
            }
        )
    out = pd.DataFrame(rows)
    out = out.assign(net=out["gross"] - out["desk"], net_stress=out["gross"] - out["stress"])
    first, last = int(dec.idx[0]), int(dec.idx[-1])
    if not (
        math.isclose(out["gross"].sum(), p.gross[first + 1 : last + 1].sum(), abs_tol=1e-9)
        and math.isclose(out["desk"].sum(), p.desk[first:last].sum(), abs_tol=1e-9)
        and p.desk[:first].sum() == 0.0
        and p.gross[: first + 1].sum() == 0.0
    ):
        msg = "monthly P&L does not reconcile with the session P&L"
        raise AssertionError(msg)
    return out


# ----------------------------------------------------------------------------------- statistics
def num(o: object) -> float:
    """A statistic stored as ``object`` back as a float (raises on a non-number)."""
    if isinstance(o, int | float | np.integer | np.floating):
        return float(o)
    msg = f"not a number: {o!r}"
    raise TypeError(msg)


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation; NaN when either series is constant."""
    if np.std(a) == 0 or np.std(b) == 0:
        return math.nan
    return float(np.corrcoef(a, b)[0, 1])


def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: FloatArray) -> float:
    """Newey-West (Bartlett) t of the mean; NaN under 6 observations."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 6:
        return math.nan
    lag = min(nw_lag(n), n - 1)
    e = v - v.mean()
    s = float(e @ e) / n
    for j in range(1, lag + 1):
        s += 2 * (1 - j / (lag + 1)) * float(e[j:] @ e[:-j]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def concentration(x: FloatArray, years: IntArray) -> dict[str, float]:
    """Best and worst month, mean without each, leave-one-year-out NW t range."""
    i_best, i_worst = int(np.argmax(x)), int(np.argmin(x))
    loyo = [nw_t(x[years != y]) for y in np.unique(years)]
    return {"best_bp": float(x[i_best]), "worst_bp": float(x[i_worst]),
            "mean_without_best_bp": float(np.delete(x, i_best).mean()),
            "mean_without_worst_bp": float(np.delete(x, i_worst).mean()),
            "loyo_nw_t_min": float(np.nanmin(loyo)),
            "loyo_nw_t_max": float(np.nanmax(loyo))}  # fmt: skip


def core_stats(net: FloatArray, gross: FloatArray, stress: FloatArray) -> dict[str, float]:
    """Monthly mean, NW t, Sharpe and hit rate of net, gross and stressed net."""
    sd, sd_g = float(np.std(net, ddof=1)), float(np.std(gross, ddof=1))
    m = float(np.mean(net))
    return {"months": len(net), "mean_gross_bp": float(np.mean(gross)),
            "nw_t_gross": nw_t(gross), "mean_net_bp": m, "nw_t_net": nw_t(net),
            "nw_lag": nw_lag(len(net)), "sd_net_bp": sd,
            "sharpe_annual_gross": float(np.mean(gross)) / sd_g * math.sqrt(12) if sd_g > 0
            else math.nan,
            "sharpe_annual_net": m / sd * math.sqrt(12) if sd > 0 else math.nan,
            "hit_rate_net": float(np.mean(net > 0)),
            "mean_net_stress_bp": float(np.mean(stress)), "nw_t_net_stress": nw_t(stress),
            "usd_per_month_3k": m * USD_PER_BP}  # fmt: skip


def years_of(days: pd.Series) -> IntArray:
    """Calendar year of each date."""
    return pd.to_datetime(days.astype("str")).dt.year.to_numpy().astype(np.int64)


def window_report(mo: pd.DataFrame, name: str) -> dict[str, object]:
    """Full monthly statistics of one window (headline, concentration, positions, by year)."""
    m = (mo["window"] == name).to_numpy()
    sel = mo.loc[m]
    years = years_of(sel["decision"])
    net = sel["net"].to_numpy()
    st: dict[str, object] = dict(
        core_stats(net, sel["gross"].to_numpy(), sel["net_stress"].to_numpy())
    )
    w = sel["weight"].to_numpy()
    w_all = mo["weight"].to_numpy()
    dw = np.abs(w_all - np.concatenate([[0.0], w_all[:-1]]))[m]
    st |= {
        "mean_abs_w": float(np.abs(w).mean()),
        "share_long_curve": float((w > 0).mean()),
        "share_short_curve": float((w < 0).mean()),
        "share_flat": float((w == 0).mean()),
        "trades": int((dw > 0).sum()),
        "mean_abs_dw_per_month": float(dw.mean()),
        "first_decision": str(sel["decision"].iloc[0]),
        "last_decision": str(sel["decision"].iloc[-1]),
    }
    st |= concentration(net, years)
    st["by_year"] = {
        str(y): {
            "months": int((years == y).sum()),
            "mean_net_bp": float(net[years == y].mean()),
            "mean_gross_bp": float(sel["gross"].to_numpy()[years == y].mean()),
            "mean_w": float(w[years == y].mean()),
        }
        for y in np.unique(years)
    }
    return st


def diff_report(a: pd.DataFrame, b: pd.DataFrame) -> dict[str, dict[str, float]]:
    """Monthly net of ``a`` minus ``b`` per window: mean, NW t, USD."""
    out = {}
    for w in WINDOWS:
        m = (a["window"] == w).to_numpy()
        d = a.loc[m, "net"].to_numpy() - b.loc[m, "net"].to_numpy()
        out[w] = {"months": len(d), "mean_bp": float(d.mean()), "nw_t": nw_t(d),
                  "usd_per_month_3k": float(d.mean()) * USD_PER_BP}  # fmt: skip
    return out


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


def deflated_sharpe(x: FloatArray, trial_sr_annual: Sequence[float]) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014): H1's monthly Sharpe against the trials' expected max."""
    n, trials = len(x), len(trial_sr_annual)
    sr = float(x.mean() / x.std(ddof=1))
    sd_trials = float(np.std(trial_sr_annual, ddof=1)) / math.sqrt(12)
    emc = 0.5772156649
    sr0 = sd_trials * ((1 - emc) * stats.norm.ppf(1 - 1 / trials)
                       + emc * stats.norm.ppf(1 - 1 / (trials * math.e)))  # fmt: skip
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, 1e-12))
    return {"sr_month": sr, "sr0_month": float(sr0), "trials": trials,
            "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))}  # fmt: skip


def secondary_family(mo: Mapping[str, pd.DataFrame]) -> dict[str, dict[str, object]]:
    """The five development tests: net statistics, one-sided p from the NW t, Holm."""
    h1 = mo["H1"]
    dev = (h1["window"] == "development").to_numpy()
    sec: dict[str, dict[str, object]] = {}
    for k in SECONDARY:
        rep = window_report(mo[k], "development")
        rep["months_same_sign_as_h1"] = int(
            (np.sign(mo[k].loc[dev, "weight"]) == np.sign(h1.loc[dev, "weight"])).sum()
        )
        rep["corr_w_with_h1"] = corr(
            mo[k].loc[dev, "weight"].to_numpy(), h1.loc[dev, "weight"].to_numpy()
        )
        sec[k] = rep
    p = [float(1 - stats.norm.cdf(num(v["nw_t_net"]))) for v in sec.values()]
    for v, pi, a in zip(sec.values(), p, holm(p), strict=True):
        v["p_one_sided"] = pi
        v["holm_p"] = a
        v["pass_holm_5pct"] = bool(a < 0.05)
    return sec


def soma_share(supply: pd.DataFrame, sig: Signals, mo: pd.DataFrame) -> dict[str, object]:
    """Split X into the gross change (issuance, duration, GDP) and minus the SOMA change.

    R_private = R_gross - R_soma with R_soma = (TYE_gross - TYE_private) / GDP, so
    X = dR_gross - dR_soma exactly. Shares are cov(component, X) / var(X) (they sum to one) and
    mean absolute contributions, per window over the scored decisions.
    """
    sup = supply.sort_values("e", ignore_index=True)
    gdp = sup["gdp_usd"].to_numpy(dtype=float)
    r_gross = sup["tye_gross"].to_numpy(dtype=float) / gdp
    r_priv = sup["tye_private"].to_numpy(dtype=float) / gdp
    if not (
        np.allclose(r_gross, sup["ratio_gross"].to_numpy(dtype=float), rtol=1e-9)
        and np.allclose(r_priv, sup["ratio_private"].to_numpy(dtype=float), rtol=1e-9)
    ):
        msg = "ratio columns are not TYE / GDP"
        raise AssertionError(msg)
    r_soma = r_gross - r_priv
    c = CHANGE_MONTHS
    pos = sig.rows[: len(mo)]
    d_gross = (r_gross[c:] - r_gross[:-c])[pos - c]
    d_soma = -(r_soma[c:] - r_soma[:-c])[pos - c]
    x = sig.x["H1"][: len(mo)]
    if not np.allclose(d_gross + d_soma, x, rtol=1e-9, atol=1e-15):
        msg = "X does not decompose into gross and SOMA changes"
        raise AssertionError(msg)
    years = years_of(mo["decision"])
    out: dict[str, object] = {}
    for w in WINDOWS:
        m = (mo["window"] == w).to_numpy()
        var = float(np.var(x[m], ddof=1))
        out[w] = {
            "mean_x": float(x[m].mean()),
            "mean_gross_component": float(d_gross[m].mean()),
            "mean_minus_soma_component": float(d_soma[m].mean()),
            "var_share_gross": float(np.cov(d_gross[m], x[m])[0, 1]) / var,
            "var_share_soma": float(np.cov(d_soma[m], x[m])[0, 1]) / var,
            "mean_abs_gross_component": float(np.abs(d_gross[m]).mean()),
            "mean_abs_soma_component": float(np.abs(d_soma[m]).mean()),
            "corr_gross_vs_minus_soma": corr(d_gross[m], d_soma[m]),
        }
    out["by_year"] = {
        str(y): {"mean_x": float(x[years == y].mean()),
                 "mean_gross_component": float(d_gross[years == y].mean()),
                 "mean_minus_soma_component": float(d_soma[years == y].mean())}
        for y in np.unique(years)
    }  # fmt: skip
    out["note"] = (
        "X = 12-month change of ratio_private (ten-year equivalents / GDP); gross component = "
        "12-month change of ratio_gross (issuance, duration drift and GDP growth); SOMA component "
        "= minus the 12-month change of SOMA ten-year equivalents / GDP"
    )
    return out


def diagnostics(
    mo: Mapping[str, pd.DataFrame], supply: pd.DataFrame, sig: Signals
) -> dict[str, object]:
    """POL-1 correlation (not computable), SOMA vs issuance share of X, legs, the ZLB share."""
    h1 = mo["H1"]
    legs, cors = {}, {}
    for w in WINDOWS:
        m = (h1["window"] == w).to_numpy()
        g_zn, g_zt = h1.loc[m, "gross_ZN"].to_numpy(), h1.loc[m, "gross_ZT"].to_numpy()
        legs[w] = {
            "mean_gross_zn_leg_bp": float(g_zn.mean()),
            "mean_gross_zt_leg_bp": float(g_zt.mean()),
            "nw_t_zn_leg": nw_t(g_zn),
            "nw_t_zt_leg": nw_t(g_zt),
        }
        hw = h1.loc[m, "weight"].to_numpy()
        cors[w] = {
            "corr_w_vs_gross_rule_w": corr(hw, mo["S5_gross"].loc[m, "weight"].to_numpy()),
            "corr_net_vs_static_curve_net": corr(
                h1.loc[m, "net"].to_numpy(), mo["B_static"].loc[m, "net"].to_numpy()
            ),
        }
    years = years_of(h1["decision"])
    small = np.abs(h1["zt_return"].to_numpy()) < 1.0
    zlb = {str(y): float(small[years == y].mean()) for y in np.unique(years)}
    return {
        "pol1_position_correlation": {
            "status": "not computable here",
            "reason": "POL-1's position needs the EPU indices, which this extract does not hold "
            "(brief: Claude computes it at review)",
        },
        "soma_vs_issuance_share_of_x": soma_share(supply, sig, h1),
        "position_and_net_correlations": cors,
        "leg_attribution_h1": legs,
        "leg_note": "gross bp per month per unit; ZN leg = w r_ZN, ZT leg = -w r_ZT",
        "share_of_months_zt_moved_less_than_1bp_by_year": zlb,
    }


def kill_criteria(
    h1_rep: Mapping[str, Mapping[str, object]], vs_static: Mapping[str, Mapping[str, float]]
) -> dict[str, object]:
    """Pre-registered kill criteria 1-2 (3 is the L2 holdout, not run at L1)."""
    dv, va = h1_rep["development"], h1_rep["validation"]
    m_dev, t_dev = num(dv["mean_net_bp"]), num(dv["nw_t_net"])
    m_val = num(va["mean_net_bp"])
    k1 = m_dev > 0 and t_dev >= 1.5
    k2 = m_val > 0
    return {
        "1_development": {"rule": "mean monthly net <= 0 or NW t < 1.5 -> reject",
                          "mean_net_bp": m_dev, "nw_t": t_dev,
                          "verdict": "pass" if k1 else "reject"},
        "2_validation": {"rule": "mean monthly net <= 0 -> reject", "mean_net_bp": m_val,
                         "nw_t": va["nw_t_net"], "verdict": "pass" if k2 else "reject"},
        "3_l1_to_l2": "not reached" if not (k1 and k2) else "Grok and Antigravity study blind, "
                      "then one holdout run by Claude",
        "card_falsifier_gain_over_static_not_a_kill_criterion": dict(vs_static),
        "overall": "proceed to L2" if (k1 and k2) else "reject",
    }  # fmt: skip


# ------------------------------------------------------------------------------------ causality
def corrupt(inp: Inputs, cut: dt.date, rng: np.random.Generator) -> Inputs:
    """Copies of the inputs with everything not usable at 15:00 New York on ``cut`` randomised.

    Every 15:00 mark of a later session (all contracts of the four roots), and every numeric field
    of the supply rows whose ``mspd_published`` is after 15:00 New York on ``cut``.
    """
    marks = {}
    for r, m in inp.marks.items():
        fut = np.array([d > cut for d in m.index.get_level_values(0)])
        close = m["close"].to_numpy(copy=True)
        close[fut] = rng.uniform(50.0, 200.0, size=int(fut.sum()))
        marks[r] = m.assign(close=close)
    sup = inp.supply.copy()
    bad = (sup["mspd_published"] > ny_1500_utc([cut]).iloc[0]).to_numpy()
    cols = list(SUPPLY_COLS)
    sup.loc[bad, cols] = sup.loc[bad, cols].to_numpy() * rng.uniform(
        0.2, 5.0, size=(int(bad.sum()), len(cols))
    )
    return Inputs(marks=marks, supply=sup)


@dataclass(frozen=True, slots=True, kw_only=True)
class Built:
    """Everything derived from the inputs that the causality check compares."""

    mkt: Market
    sig: Signals
    paths: dict[str, FloatArray]


def build(
    inp: Inputs,
    *,
    fronts: pd.DataFrame,
    grid: list[dt.date],
    ticks: TickBook,
    dec: Decisions,
    static_w: float,
) -> Built:
    """Market, signals and position paths from one set of inputs."""
    mkt = build_market(inp.marks, fronts, grid, ticks)
    sig = make_signals(inp.supply, dec, static_w)
    paths = {k: path_of(v, dec, len(grid)) for k, v in sig.held.items()}
    return Built(mkt=mkt, sig=sig, paths=paths)


def causality_check(
    inp: Inputs, base: Built, rebuild: Callable[[Inputs], Built], dec: Decisions
) -> dict[str, object]:  # fmt: skip
    """Corrupt everything not usable at each decision; signals and positions must not change."""
    rng = np.random.default_rng(SEED)
    compared = 0
    for k, cut in enumerate(dec.date):
        new = rebuild(corrupt(inp, cut, rng))
        i = int(dec.idx[k])
        for name in VARIANTS:
            if name == "B_static":
                continue
            same = (
                np.array_equal(base.paths[name][: i + 1], new.paths[name][: i + 1])
                and np.array_equal(base.sig.held[name][: k + 1], new.sig.held[name][: k + 1])
                and np.array_equal(base.sig.z[name][: k + 1], new.sig.z[name][: k + 1])
                and np.array_equal(base.sig.x[name][: k + 1], new.sig.x[name][: k + 1])
            )
            if not same:
                msg = f"causality violated: {name} at {cut}"
                raise AssertionError(msg)
            compared += i + 1
        # the corruption must bite: the next statement's change differs whenever it is corrupted
        if k + 1 < len(dec.date) and np.array_equal(
            base.sig.x["H1"][k + 1 :], new.sig.x["H1"][k + 1 :]
        ):
            msg = f"corruption at {cut} did not reach later statements"
            raise AssertionError(msg)
        # returns up to the cut are unchanged
        for r in ROOTS:
            if not np.array_equal(base.mkt.ret[r][1 : i + 1], new.mkt.ret[r][1 : i + 1]):
                msg = f"returns up to {cut} changed for {r}"
                raise AssertionError(msg)
    return {"cutoffs": len(dec.date), "position_values_compared": compared, "passed": True,
            "corrupted": ("every 15:00 mark of a later session (all contracts of the four roots); "
                          "every numeric field of supply rows with mspd_published after 15:00 NY "
                          "on the decision date"),
            "checked": ("X, z, held weight and the session position path of every variant up to "
                        "the cut; returns up to the cut; that the corruption changes later X"),
            "excluded": "B_static (constant: the development mean |w|)"}  # fmt: skip


# ----------------------------------------------------------------------------------------- main
def clean(o: object) -> object:
    """JSON-safe copy: NaN and inf become None, numpy scalars become Python numbers."""
    match o:
        case dict():
            return {str(k): clean(v) for k, v in o.items()}
        case list() | tuple():
            return [clean(v) for v in o]
        case np.generic():
            return clean(o.item())
        case float() if not math.isfinite(o):
            return None
        case _:
            return o


def trial(
    cid: str, sample: str, metric: str, value: float, *, unit: str, n_obs: int, code: str, note: str
) -> dict[str, object]:
    """One trials.jsonl record."""
    ok = math.isfinite(value)
    return {"candidate_id": cid, "run_id": RUN_ID, "sample": sample, "metric": metric,
            "value": value if ok else None, "unit": unit, "n_obs": n_obs, "cost_id": COST_ID,
            "code": code, "status": "ok" if ok else "failed", "note": note}  # fmt: skip


def write_trials(
    reps: Mapping[str, Mapping[str, Mapping[str, object]]],
    sec: Mapping[str, Mapping[str, object]],
    code: str,
) -> int:
    """trials.jsonl: one record per evaluated variant, window and metric; returns the count."""
    recs: list[dict[str, object]] = []
    metrics = (("net_bp_per_month", "mean_net_bp", "bp"), ("nw_t", "nw_t_net", "t"))
    notes = {"H1": "primary", "B_static": "benchmark (b), not a test",
             "S5_gross": "benchmark (c) in validation, not a test"}  # fmt: skip
    for k, note in notes.items():
        for w in WINDOWS:
            if k == "S5_gross" and w == "development":
                continue  # written once below as secondary test 5
            r = reps[k][w]
            recs.extend(
                trial(CANDIDATE[k], w, metric, num(r[key]), unit=unit,
                      n_obs=int(num(r["months"])), code=code, note=note)
                for metric, key, unit in metrics
            )  # fmt: skip
    for k, v in sec.items():
        note = (
            f"secondary (development only); one-sided p {num(v['p_one_sided']):.4f}, "
            f"Holm p {num(v['holm_p']):.4f}" + ("; also benchmark (c)" if k == "S5_gross" else "")
        )
        recs.extend(
            trial(CANDIDATE[k], "development", metric, num(v[key]), unit=unit,
                  n_obs=int(num(v["months"])), code=code, note=note)
            for metric, key, unit in metrics
        )  # fmt: skip
    (HERE / "trials.jsonl").write_text("".join(json.dumps(clean(r)) + "\n" for r in recs))
    return len(recs)


def h1_month_table(mo: pd.DataFrame, sig: Signals, supply: pd.DataFrame) -> list[dict[str, object]]:
    """Per scored month: date, statement used, X, z, weights and derived returns (bp per unit)."""
    n = len(mo)
    e = supply.sort_values("e", ignore_index=True)["e"].dt.strftime("%Y-%m").to_numpy()
    return [
        {
            "decision": str(r.decision),
            "window": r.window,
            "statement": str(e[p]),
            "x_ratio_change": round(float(x), 5),
            "z": round(float(z), 3),
            "target_w": round(float(t), 3),
            "held_w": round(num(r.weight), 3),
            "gross_bp": round(num(r.gross), 3),
            "net_bp": round(num(r.net), 3),
            "net_stress_bp": round(num(r.net_stress), 3),
        }
        for r, p, x, z, t in zip(
            mo.itertuples(),
            sig.rows[:n],
            sig.x["H1"][:n],
            sig.z["H1"][:n],
            sig.target["H1"][:n],
            strict=True,
        )
    ]


def supply_checks(supply: pd.DataFrame) -> dict[str, object]:
    """Timing checks of every statement row (SOMA, GSW and GDP usable when the row is used)."""
    sup = supply.sort_values("e", ignore_index=True)
    e = sup["e"]
    pub = sup["mspd_published"]
    soma_ok = bool((sup["soma_asof"] <= e).all())
    gsw_ok = bool((sup["gsw_curve_date"] < pub).all())
    # GDP of quarter ending in month q is usable from the first of q + 3; the row is used in the
    # decision month = the month of publication.
    q = pd.PeriodIndex(sup["gdp_quarter"].dt.strftime("%Y-%m"), freq="M")
    use = pd.PeriodIndex(pub.dt.tz_convert(NY).dt.strftime("%Y-%m"), freq="M")
    gdp_ok = bool(((use.asi8 - q.asi8) >= 3).all())
    pub_month_ok = bool(
        ((use.asi8 - pd.PeriodIndex(e.dt.strftime("%Y-%m"), freq="M").asi8) == 1).all()
    )
    if not (soma_ok and gsw_ok and gdp_ok and pub_month_ok):
        msg = "a supply row uses an input not yet usable"
        raise AssertionError(msg)
    return {
        "rows": len(sup),
        "first_statement": f"{e.iloc[0]:%Y-%m}",
        "last_statement": f"{e.iloc[-1]:%Y-%m}",
        "soma_asof_on_or_before_e": soma_ok,
        "gsw_curve_before_publication": gsw_ok,
        "gdp_quarter_usable_in_publication_month": gdp_ok,
        "published_in_month_after_e": pub_month_ok,
        "soma_days_before_e_range": [
            int((e - sup["soma_asof"]).dt.days.min()),
            int((e - sup["soma_asof"]).dt.days.max()),
        ],
        "gsw_days_before_publication_range": [
            int((pub - sup["gsw_curve_date"]).dt.days.min()),
            int((pub - sup["gsw_curve_date"]).dt.days.max()),
        ],
        "ratio_private_range": [
            float(sup["ratio_private"].min()),
            float(sup["ratio_private"].max()),
        ],
        "ratio_gross_range": [float(sup["ratio_gross"].min()), float(sup["ratio_gross"].max())],
    }


def main() -> None:
    """Run the study and write results.json and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    inp = Inputs(marks={r: load_marks(r) for r in ROOTS}, supply=sup1.supply())
    fronts = load_fronts()
    grid = build_grid(inp.marks, fronts)
    ticks = load_ticks()
    dec = decisions_of(grid)
    if dec.idx[-1] != len(grid) - 1:
        msg = "the extract has marks after the last decision: the final month would be partial"
        raise AssertionError(msg)
    sess = sup1.sessions()
    table = desk_cost.load(sup1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ROOTS}  # never written out

    # benchmark (b)'s weight: H1's development mean |w| (static_w does not affect H1 itself)
    pre = build(inp, fronts=fronts, grid=grid, ticks=ticks, dec=dec, static_w=0.0)
    scored = np.array([window_of(d) == "development" for d in dec.date[:-1]])
    static_w = float(np.abs(pre.sig.held["H1"][:-1][scored]).mean())
    base = build(inp, fronts=fronts, grid=grid, ticks=ticks, dec=dec, static_w=static_w)
    mkt, sig = base.mkt, base.sig

    mo = {
        k: monthly(simulate(base.paths[k], legs, mkt, cost), dec, sig.held[k], mkt)
        for k, (legs, _) in VARIANTS.items()
    }
    h1 = mo["H1"]
    all_months = sorted({f"{d:%Y-%m}" for d in sess["session_date"]})
    if dec.month != all_months:
        msg = "a calendar month of the extract has no decision"
        raise AssertionError(msg)
    excluded = {dec.month[-1]: "last decision: no later 15:00 mark in the extract (2023 removed)"}
    if len(h1) + len(excluded) != len(all_months):
        msg = "months != scored + listed exclusions"
        raise AssertionError(msg)

    reps = {
        k: {w: window_report(mo[k], w) for w in WINDOWS} for k in ("H1", "B_static", "S5_gross")
    }
    vs_static, vs_gross = diff_report(h1, mo["B_static"]), diff_report(h1, mo["S5_gross"])
    sec = secondary_family(mo)
    dev = (h1["window"] == "development").to_numpy()
    srs = [num(reps[k]["development"]["sharpe_annual_net"]) for k in ("H1", "B_static")]
    srs += [num(v["sharpe_annual_net"]) for v in sec.values()]
    dsr = deflated_sharpe(h1.loc[dev, "net"].to_numpy(), srs)
    kill = kill_criteria(reps["H1"], vs_static)

    def rebuild(x: Inputs) -> Built:
        return build(x, fronts=fronts, grid=grid, ticks=ticks, dec=dec, static_w=static_w)

    causal = causality_check(inp, base, rebuild, dec)
    grid_set = set(grid)
    last_ext = {
        f"{d:%Y-%m}": d for d in sorted(sess["session_date"])
    }  # the last extract session of each month
    checks = {
        "grid_sessions": len(grid),
        "extract_sessions": len(sess),
        "sessions_without_a_common_15h_mark_listed": [
            str(d) for d in sess["session_date"] if d not in grid_set
        ],
        "decision_months_where_last_marked_session_is_not_last_extract_session": {
            m: str(d) for m, d in zip(dec.month, dec.date, strict=True) if last_ext[m] != d
        },
        "rolls_per_root": {r: int(mkt.roll[r].sum()) for r in ROOTS},
        "rolls_on_decision_sessions": {r: int(mkt.roll[r][dec.idx].sum()) for r in ROOTS},
        "mark_rows_not_from_the_14_59_bar": {
            r: int((inp.marks[r]["minute"] < MARK_LAST).sum()) for r in ROOTS
        },
        "month_identity": (
            f"{len(all_months)} calendar months = {len(h1)} scored + {len(excluded)} listed"
        ),
        "excluded_months": excluded,
        "static_benchmark_weight": static_w,
        "supply": supply_checks(inp.supply),
        "h1_z_range_scored": [float(sig.z["H1"][:-1].min()), float(sig.z["H1"][:-1].max())],
        "h1_months_at_clip": int((np.abs(sig.z["H1"][:-1]) >= 1.0).sum()),
        "pre_extract_decisions_for_expanding_statistics": (
            "2003-08 .. 2010-05, proxied by each month's last weekday at 15:00 NY (each uses the "
            "statement of the month before; asserted)"
        ),
    }
    results = {
        "study": "SUP-1", "researcher": "claude", "round": 1, "run_id": RUN_ID,
        "code_sha256": code, "cost_id": COST_ID, "stress_id": "tick-v1",
        "units": ("monthly P&L in yield bp per unit (one unit = USD 3k DV01 per leg; legs summed); "
                  "USD at one unit"),
        "h1": reps["H1"],
        "benchmark_a_zero": "H1's own NW t against zero (h1 above)",
        "benchmark_b_static_curve": reps["B_static"],
        "h1_minus_static_curve": vs_static,
        "benchmark_c_gross_supply_rule": reps["S5_gross"],
        "h1_minus_gross_supply_rule": vs_gross,
        "diagnostics": diagnostics(mo, inp.supply, sig),
        "secondary_development": sec,
        "deflated_sharpe_h1_development": dsr,
        "kill_criteria": kill,
        "n_variants_evaluated": len(VARIANTS),
        "causality_check": causal,
        "data_checks": checks,
        "h1_months": h1_month_table(h1, sig, inp.supply),
    }  # fmt: skip
    n_trials = write_trials(reps, sec, code)
    results["trials_records"] = n_trials
    (HERE / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")

    keys = ("months", "mean_gross_bp", "mean_net_bp", "nw_t_net", "mean_net_stress_bp",
            "sharpe_annual_net", "mean_abs_w", "share_long_curve")  # fmt: skip
    summary = {
        "h1": {w: {k: v[k] for k in keys} for w, v in reps["H1"].items()},
        "static": {w: (v["mean_net_bp"], v["nw_t_net"]) for w, v in reps["B_static"].items()},
        "gross": {w: (v["mean_net_bp"], v["nw_t_net"]) for w, v in reps["S5_gross"].items()},
        "h1_minus_static": vs_static, "h1_minus_gross": vs_gross, "kill": kill["overall"],
        "secondary": {k: (v["mean_net_bp"], v["nw_t_net"], v["holm_p"]) for k, v in sec.items()},
        "dsr": dsr, "causality": causal["passed"],
    }  # fmt: skip
    print(json.dumps(clean(summary), indent=1))


if __name__ == "__main__":
    main()
