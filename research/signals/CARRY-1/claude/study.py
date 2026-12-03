#!/usr/bin/env python3
"""CARRY-1 study (Claude, round 1): 2s10s Treasury futures curve carry, per the pre-registration.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> uv run --locked python research/signals/CARRY-1/claude/study.py

Reads only ``ustalpha.studies.carry1``. Steps:

1. Marks: per root and contract, the last 1-minute close at or before 15:00 New York on each CME
   session (bar start <= 14:59, same calendar day as the session). Sessions where every root has a
   front mark form the grid.
2. Contracts: the leg held from session ``a`` to the next grid session ``b`` is the extract's front
   at ``b``. When it differs from the front at ``a``, ``a`` is the roll session (the old contract
   has no bars on the switch day). Leg returns never cross a roll: each interval uses one contract.
3. Signal: slope carry C = carry(T_long) - carry(T_short), per unit DV01 over one month, from the
   latest GSW row with ``available_at`` <= decision time and the latest EFFR usable (next Federal
   Reserve business day) at the decision date. Decisions: the last grid session of each ISO week.
4. Positions: +1 flattener (long ZN DV01, short ZT DV01) when C > 0, else -1. P&L per interval in
   yield bp per USD 3k DV01 per leg; desk cost per order at USD 3k DV01; the pre-registered stress.
5. Statistics per window; static steepener benchmark; the six secondary tests (development, Holm);
   kill criteria; causality self-check. Writes ``results.json`` and ``weeks.csv`` next to this file.
"""

import datetime as dt
import json
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from pandas.tseries.holiday import USFederalHolidayCalendar
from pandas.tseries.offsets import CustomBusinessDay
from scipy import stats

from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.studies import carry1

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}  # project convention (CRV-1)
MATURITY: Final = {"ZT": 1.9, "ZF": 4.2, "ZN": 7.0, "ZB": 17.0}  # fixed CTD proxies (years)
FACE: Final = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000, "ZB": 100_000}
H_YEARS: Final = 1 / 12
SIZE_K: Final = 3.0  # USD k DV01 per order per leg: the only public desk size
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50
MARK_LAST_MINUTE: Final = 14 * 60 + 59  # bar starting 14:59 completes at 15:00
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
PRESAMPLE_START: Final = dt.date(2000, 7, 3)  # first EFFR observation in the extract
SEED: Final = 20261203
FED_BDAY: Final = CustomBusinessDay(calendar=USFederalHolidayCalendar())

# structure name: (long-end root, short-end root); +1 = flattener (long the long-end DV01)
STRUCTURES: Final = {"2s10s": ("ZN", "ZT"), "5s30s": ("ZB", "ZF")}


# ----------------------------------------------------------------------------------------- data
@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One root on the common grid: held contract, returns and roll flags per grid session."""

    root: str
    held: pd.Series  # symbol held from session a's mark to the next grid session's mark
    ret_bp: pd.Series  # yield bp per unit long DV01 over (a, next a], indexed by a
    roll: pd.Series  # bool: a is a roll session (held(a) != held(previous a))
    stress_rt_bp: pd.Series  # one tick + USD 2.50 per contract round trip, bp per unit DV01, at a


def load_marks(root: str) -> pd.DataFrame:
    """15:00 New York marks per (session_date, symbol): close, mark minute, instrument id."""
    bars = carry1.bars_1m(root)
    ny = bars["ts"].dt.tz_convert(NY)
    session_day = pd.to_datetime(bars["session_date"].astype("str"))
    minute = ny.dt.hour * 60 + ny.dt.minute
    keep = (ny.dt.tz_localize(None).dt.normalize() == session_day) & (minute <= MARK_LAST_MINUTE)
    sub = bars.loc[keep, ["session_date", "symbol", "instrument_id", "close"]].assign(
        minute=minute[keep]
    )
    out = sub.groupby(["session_date", "symbol"], sort=True).last()
    out.index = out.index.set_levels(
        pd.to_datetime(out.index.levels[0].astype("str")).date, level=0
    )
    return out


def load_fronts() -> pd.DataFrame:
    """Extract front symbol per session (rows) and root (columns)."""
    rolls = pd.read_parquet(carry1.study_dir() / "rolls.parquet")
    rolls = rolls.assign(session=rolls["session_date"].dt.date)
    return rolls.pivot_table(
        index="session", columns="root", values="front_symbol", aggfunc="first"
    )


def load_ticks(ids: set[int]) -> dict[int, float]:
    """Minimum price increment (points) per futures instrument id."""
    table = pq.read_table(
        carry1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "min_price_increment"],
        filters=[("instrument_id", "in", sorted(ids))],
    ).to_pandas()
    return table.groupby("instrument_id")["min_price_increment"].first().to_dict()


def build_grid(
    marks: Mapping[str, pd.DataFrame], fronts: pd.DataFrame
) -> tuple[list[dt.date], list[dt.date]]:
    """Grid sessions (every root has a front mark) and sessions dropped for a missing front mark."""
    have = []
    for s in fronts.index:
        ok = all((s, fronts.loc[s, r]) in marks[r].index for r in ROOTS)
        have.append(ok)
    grid = [s for s, ok in zip(fronts.index, have, strict=True) if ok]
    dropped = [s for s, ok in zip(fronts.index, have, strict=True) if not ok]
    return grid, dropped


def build_leg(
    root: str,
    marks: pd.DataFrame,
    fronts: pd.DataFrame,
    grid: list[dt.date],
    ticks: dict[int, float],
) -> Leg:
    """Held contract, interval returns, rolls and stress cost of one root on the grid."""
    front = fronts.loc[grid, root]
    held = pd.Series(front.shift(-1).fillna(front.iloc[-1]).to_numpy(), index=grid, name=root)
    nxt = [*grid[1:], None]
    close = marks["close"].to_dict()
    p0 = np.array([close[a, held[a]] for a in grid], dtype=float)
    p1 = np.array(
        [close[b, held[a]] if b is not None else np.nan for a, b in zip(grid, nxt, strict=True)],
        dtype=float,
    )
    ret = pd.Series(1e4 * (p1 / p0 - 1) / DURATION[root], index=grid, name=root)
    roll = pd.Series(held.ne(held.shift(1)).to_numpy(), index=grid)
    roll.iloc[0] = False
    iid_of = marks["instrument_id"].to_dict()
    iid = np.array([int(iid_of[a, held[a]]) for a in grid])
    tick = np.array([ticks[i] for i in iid], dtype=float)
    stress = 1e4 * (tick / p0 + STRESS_FEE_USD / (p0 / 100 * FACE[root])) / DURATION[root]
    return Leg(root=root, held=held, ret_bp=ret, roll=roll,
               stress_rt_bp=pd.Series(stress, index=grid))  # fmt: skip


# --------------------------------------------------------------------------------------- signal
def decision_utc(days: pd.Series) -> pd.Series:
    """15:00 New York on each date, in UTC."""
    local = pd.to_datetime(days.astype("str")) + pd.Timedelta(hours=15)
    return local.dt.tz_localize(NY).dt.tz_convert("UTC")


def next_fed_bday(dates: pd.Series) -> pd.Series:
    """The next Federal Reserve business day after each date."""
    hol = USFederalHolidayCalendar().holidays("1999-01-01", "2024-12-31").to_numpy("datetime64[D]")
    d = pd.to_datetime(dates).to_numpy("datetime64[D]")
    nxt = np.busday_offset(np.busday_offset(d, 0, roll="forward", holidays=hol), 1, holidays=hol)
    nxt = np.where(
        np.is_busday(d, holidays=hol), nxt, np.busday_offset(d, 0, roll="forward", holidays=hol)
    )
    return pd.Series(pd.to_datetime(nxt).date, index=dates.index)


def effr_usable(effr: pd.DataFrame) -> pd.DataFrame:
    """EFFR with the date it becomes usable: the next Federal Reserve business day."""
    return effr.assign(usable=next_fed_bday(effr["date"])).sort_values("usable", ignore_index=True)


def carry_bp(
    curve: pd.DataFrame, maturity: float, funding_pct: pd.Series | None
) -> pd.Series:  # fmt: skip
    """Pre-registered leg carry per unit DV01 over one month (bp); funding None = GSW y(1/12)."""
    y_t = zero_yield(curve, maturity)
    y_roll = zero_yield(curve, maturity - H_YEARS)
    r = zero_yield(curve, H_YEARS) if funding_pct is None else funding_pct
    return 100 * (H_YEARS * (y_t - r) + (maturity - H_YEARS) * (y_t - y_roll)) / maturity


def slope_carry(
    decisions: pd.DataFrame, gsw: pd.DataFrame, effr: pd.DataFrame
) -> pd.DataFrame:  # fmt: skip
    """C per decision for every signal definition; ``decisions`` has ``date`` and ``ts`` (UTC).

    Returns columns C_2s10s (EFFR), C_5s30s (EFFR), C_2s10s_gsw1m, curve_date, effr_date.
    """
    usable = gsw.dropna(subset=["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"])
    usable = usable.rename(columns={"date": "curve_date"}).sort_values(
        "available_at", ignore_index=True
    )
    left = decisions.sort_values("ts").reset_index(drop=True)
    curve = pd.merge_asof(left, usable, left_on="ts", right_on="available_at", direction="backward")
    e = effr_usable(effr).dropna(subset=["effr"])
    e = e.assign(usable_ts=pd.to_datetime(e["usable"].astype("str")))
    lk = left.assign(day_ts=pd.to_datetime(left["date"].astype("str")))
    fund = pd.merge_asof(
        lk, e[["usable_ts", "effr", "date"]].rename(columns={"date": "effr_date"}),
        left_on="day_ts", right_on="usable_ts", direction="backward",
    )  # fmt: skip
    r = fund["effr"]
    out = pd.DataFrame(
        {
            "date": left["date"],
            "C_2s10s": carry_bp(curve, MATURITY["ZN"], r) - carry_bp(curve, MATURITY["ZT"], r),
            "C_5s30s": carry_bp(curve, MATURITY["ZB"], r) - carry_bp(curve, MATURITY["ZF"], r),
            "C_2s10s_gsw1m": carry_bp(curve, MATURITY["ZN"], None)
            - carry_bp(curve, MATURITY["ZT"], None),
            "curve_date": curve["curve_date"],
            "effr_date": fund["effr_date"],
        }
    )
    if out[["C_2s10s", "C_5s30s", "C_2s10s_gsw1m"]].isna().any().any():
        msg = "slope carry has NaN at a decision"
        raise ValueError(msg)
    return out


def presample_dates(end: dt.date) -> tuple[list[dt.date], list[dt.date]]:
    """Weekly and month-end Federal Reserve business days before the futures sample."""
    days = pd.date_range(PRESAMPLE_START, end - dt.timedelta(days=1), freq=FED_BDAY)
    s = pd.Series(days)
    iso = s.dt.isocalendar()
    weekly = s.groupby([iso["year"], iso["week"]]).max().dt.date.tolist()
    monthly = s.groupby([s.dt.year, s.dt.month]).max().dt.date.tolist()
    return sorted(weekly), sorted(monthly)


@dataclass(frozen=True, slots=True, kw_only=True)
class Schedules:
    """Decision dates: study weekly / monthly (grid sessions) and pre-sample history."""

    weekly: list[dt.date]
    monthly: list[dt.date]
    pre_weekly: list[dt.date]
    pre_monthly: list[dt.date]


def schedules(grid: list[dt.date]) -> Schedules:
    """Last grid session of each ISO week and of each month; pre-sample equivalents."""
    s = pd.Series(pd.to_datetime([str(d) for d in grid]))
    iso = s.dt.isocalendar()
    weekly = sorted(s.groupby([iso["year"], iso["week"]]).max().dt.date.tolist())
    monthly = sorted(s.groupby([s.dt.year, s.dt.month]).max().dt.date.tolist())
    pre_w, pre_m = presample_dates(grid[0])
    return Schedules(weekly=weekly, monthly=monthly, pre_weekly=pre_w, pre_monthly=pre_m)


def frame_of(days: list[dt.date], kind: str) -> pd.DataFrame:
    """Decision table with UTC 15:00 New York timestamps."""
    d = pd.Series(days, dtype="object")
    return pd.DataFrame({"date": d, "ts": decision_utc(d), "kind": kind})


def signals(sch: Schedules, gsw: pd.DataFrame, effr: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Every variant's decisions and weights (+1 flattener). Uses only inputs usable at each date.

    Expanding statistics use the weekly C of strictly earlier decisions (pre-sample weeks from
    2000-07 included); carry1-12 averages the 12 latest month-end C values dated <= the decision.
    """
    allw = pd.concat([frame_of(sch.pre_weekly, "pre"), frame_of(sch.weekly, "study")])
    allm = pd.concat([frame_of(sch.pre_monthly, "pre"), frame_of(sch.monthly, "study")])
    cw = slope_carry(allw, gsw, effr).assign(kind=allw.sort_values("ts")["kind"].to_numpy())
    cm = slope_carry(allm, gsw, effr).assign(kind=allm.sort_values("ts")["kind"].to_numpy())
    c = cw["C_2s10s"]
    exp_mean = c.expanding().mean().shift(1)
    exp_sd = c.expanding().std(ddof=1).shift(1)
    month_c = cm.set_index("date")["C_2s10s"]
    m_dates = np.array(month_c.index, dtype="datetime64[D]")
    m_vals = month_c.to_numpy()
    idx = np.searchsorted(m_dates, np.array(cw["date"], dtype="datetime64[D]"), side="right")
    c12 = np.array([m_vals[max(0, i - 12) : i].mean() if i >= 12 else np.nan for i in idx])
    study = (cw["kind"] == "study").to_numpy()
    w = cw.loc[study].reset_index(drop=True)
    sgn = lambda x: np.where(np.asarray(x, dtype=float) > 0, 1.0, -1.0)  # noqa: E731
    z = (c / exp_sd).to_numpy()[study]
    out = {
        "H1": w.assign(weight=sgn(w["C_2s10s"]), z=z),
        "S2_expanding_mean": w.assign(weight=sgn(c.to_numpy()[study] - exp_mean.to_numpy()[study])),
        "S3_carry1_12": w.assign(weight=sgn(c12[study])),
        "S4_5s30s": w.assign(weight=sgn(w["C_5s30s"])),
        "S5_gsw_1m_funding": w.assign(weight=sgn(w["C_2s10s_gsw1m"])),
        "S6_scaled": w.assign(weight=np.clip(z, -1.0, 1.0)),
    }
    # S1: month-end decisions, started at the first weekly decision (no flat stub).
    ms = cm.loc[cm["kind"] == "study"]
    first = w.iloc[[0]]
    s1 = pd.concat([first, ms.loc[ms["date"] > first["date"].iloc[0]]], ignore_index=True)
    out["S1_monthly"] = s1.assign(weight=sgn(s1["C_2s10s"]))
    for name, f in out.items():
        if f["weight"].isna().any():
            msg = f"{name}: missing weight (warm-up too short)"
            raise ValueError(msg)
    return out


# ------------------------------------------------------------------------------------ simulation
@dataclass(slots=True, kw_only=True)
class StratPath:
    """Interval-level P&L of one strategy on the grid (index = interval start session)."""

    gross: pd.Series
    desk_cost: pd.Series
    stress_cost: pd.Series
    weight: pd.Series
    orders: dict[str, pd.Series] = field(default_factory=dict)


def simulate(
    dec: pd.DataFrame, structure: str, legs: Mapping[str, Leg], cost: Mapping[str, float]
) -> StratPath:
    """Hold ``weight`` from each decision mark to the next; charge orders at the session they occur.

    A rebalance of a leg trades |w_new - w_old| units; at a roll session it trades |w_old| (close
    the old contract) + |w_new| (open the new one). Each unit order costs the desk's per-order cost
    at USD 3k DV01 (stress: half the tick + fee round trip). The position opens at the first
    decision and closes at the last grid session.
    """
    long_r, short_r = STRUCTURES[structure]
    grid = legs[long_r].ret_bp.index
    w = pd.Series(np.nan, index=grid)
    w.loc[list(dec["date"])] = dec["weight"].to_numpy()
    w = w.ffill().fillna(0.0)
    w.iloc[-1] = 0.0  # close at the last grid session (no next mark)
    prev = w.shift(1, fill_value=0.0)
    gross = w * (legs[long_r].ret_bp - legs[short_r].ret_bp)
    desk = pd.Series(0.0, index=grid)
    stress = pd.Series(0.0, index=grid)
    orders = {}
    for r in (long_r, short_r):
        lg = legs[r]
        n = np.where(lg.roll, prev.abs() + w.abs(), (w - prev).abs())
        orders[r] = pd.Series(n, index=grid)
        desk += n * cost[r]
        stress += n * lg.stress_rt_bp / 2
    return StratPath(gross=gross.fillna(0.0), desk_cost=desk, stress_cost=stress, weight=w,
                 orders=orders)  # fmt: skip


def weekly(path: StratPath, weeks: list[dt.date]) -> pd.DataFrame:
    """Aggregate interval P&L into H1 decision weeks [D_k, D_k+1); the last has no next mark."""
    grid = path.gross.index
    k = np.searchsorted(np.array(weeks, dtype="datetime64[D]"),
                        np.array(grid, dtype="datetime64[D]"), side="right") - 1  # fmt: skip
    df = pd.DataFrame({"k": k, "gross": path.gross.to_numpy(), "desk": path.desk_cost.to_numpy(),
                       "stress": path.stress_cost.to_numpy()})  # fmt: skip
    df = df.loc[df["k"] >= 0]
    g = df.groupby("k").sum()
    out = pd.DataFrame({"decision": weeks}).join(g)
    out = out.assign(net=out["gross"] - out["desk"], net_stress=out["gross"] - out["stress"])
    # last decision: no next 15:00 mark inside the extract -> P&L not measurable; its closing
    # orders (at that decision's mark) are charged to the previous week.
    last = out.index[-1]
    for col, cst in (("net", "desk"), ("net_stress", "stress")):
        out.loc[last - 1, col] -= out.loc[last, cst]
    return out.iloc[:-1].assign(window=[window_of(d) for d in out["decision"].iloc[:-1]])


def window_of(d: dt.date) -> str:
    """Window of a decision date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    msg = f"decision {d} outside the windows"
    raise ValueError(msg)


# ------------------------------------------------------------------------------------ statistics
def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: np.ndarray) -> float:
    """Newey-West (Bartlett) t of the mean."""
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


def concentration(x: np.ndarray) -> dict[str, float]:
    """Best and worst week, mean without each, leave-one-out NW t range."""
    i_best, i_worst = int(np.argmax(x)), int(np.argmin(x))
    loo = [nw_t(np.delete(x, i)) for i in range(len(x))]
    return {"best_week_bp": float(x[i_best]), "worst_week_bp": float(x[i_worst]),
            "mean_without_best_bp": float(np.delete(x, i_best).mean()),
            "mean_without_worst_bp": float(np.delete(x, i_worst).mean()),
            "loo_nw_t_min": float(np.nanmin(loo)),
            "loo_nw_t_max": float(np.nanmax(loo))}  # fmt: skip


def series_stats(net: np.ndarray, gross: np.ndarray, stress: np.ndarray) -> dict[str, float]:
    """Headline weekly statistics of one window."""
    sd = float(np.std(net, ddof=1))
    m = float(np.mean(net))
    return {"weeks": len(net), "mean_gross_bp": float(np.mean(gross)), "nw_t_gross": nw_t(gross),
            "mean_net_bp": m, "nw_t_net": nw_t(net), "nw_lag": nw_lag(len(net)),
            "sd_net_bp": sd, "sharpe_annual_net": m / sd * math.sqrt(52) if sd > 0 else math.nan,
            "hit_rate_net": float(np.mean(net > 0)),
            "mean_net_stress_bp": float(np.mean(stress)), "nw_t_net_stress": nw_t(stress),
            "usd_per_week_3k": m * USD_PER_BP, **concentration(net)}  # fmt: skip


def window_report(
    wk: pd.DataFrame, dec: pd.DataFrame, sessions_per_week: Mapping[str, float]
) -> dict[str, object]:
    """Per-window statistics, by year, sign changes and time in the flattener."""
    weights = dec.set_index("date")["weight"]
    out: dict[str, object] = {}
    for name in WINDOWS:
        sel = wk.loc[wk["window"] == name]
        w_in = weights.loc[[d for d in weights.index if window_of(d) == name]]
        prev = weights.shift(1).loc[w_in.index]
        st = series_stats(sel["net"].to_numpy(), sel["gross"].to_numpy(),
                          sel["net_stress"].to_numpy())  # fmt: skip
        st["usd_per_day_3k"] = st["usd_per_week_3k"] / sessions_per_week[name]
        st["sign_changes"] = int(
            ((w_in != prev) & prev.notna() & (np.sign(w_in) != np.sign(prev))).sum()
        )
        st["share_flattener"] = float((w_in > 0).mean())
        by_year = {}
        for y, g in sel.groupby(pd.to_datetime(sel["decision"].astype("str")).dt.year):
            yw = weights.loc[list(g["decision"])]
            by_year[str(y)] = {"weeks": len(g), "mean_net_bp": float(g["net"].mean()),
                               "nw_t_net": nw_t(g["net"].to_numpy()),
                               "share_flattener": float((yw > 0).mean())}  # fmt: skip
        st["by_year"] = by_year
        out[name] = st
    return out


def holm(p: list[float]) -> list[float]:
    """Holm step-down adjusted p-values, in input order."""
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i]))
        adj[i] = run
    return adj.tolist()


def deflated_sharpe(x: np.ndarray, trial_srs: list[float]) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014) on per-week Sharpe, over this study's trials."""
    n, trials = len(x), len(trial_srs)
    sr = float(x.mean() / x.std(ddof=1))
    var = float(np.var(trial_srs, ddof=1))
    emc = 0.5772156649
    sr0 = math.sqrt(var) * ((1 - emc) * stats.norm.ppf(1 - 1 / trials)
                            + emc * stats.norm.ppf(1 - 1 / (trials * math.e)))  # fmt: skip
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, 1e-12))
    return {"sr_week": sr, "sr0_week": sr0, "trials": trials,
            "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den))}  # fmt: skip


# ----------------------------------------------------------------------------------- causality
def causality_check(
    sch: Schedules, gsw: pd.DataFrame, effr: pd.DataFrame, *, marks: Mapping[str, pd.DataFrame],
    base: Mapping[str, pd.DataFrame], step: int = 1,
) -> dict[str, object]:  # fmt: skip
    """Corrupt every input not usable at a cutoff decision; signals up to it must not change.

    GSW rows with ``available_at`` after the cutoff, EFFR values usable after the cutoff date and
    every futures mark after the cutoff session get random values. Positions depend on signals
    only, so the corrupted marks are passed through the same pipeline as a guard.
    """
    rng = np.random.default_rng(SEED)
    cutoffs = sorted({*sch.weekly, *sch.monthly})[::step]
    params = ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"]
    e_use = next_fed_bday(effr["date"])
    n_checked = 0
    for cut in cutoffs:
        cut_ts = decision_utc(pd.Series([cut], dtype="object")).iloc[0]
        g = gsw.copy()
        bad = g["available_at"] > cut_ts
        g.loc[bad, params] = rng.uniform(0.1, 9.0, size=(int(bad.sum()), len(params)))
        e = effr.copy()
        bad_e = (e_use > cut).to_numpy()
        e.loc[bad_e, "effr"] = rng.uniform(-5, 20, size=int(bad_e.sum()))
        for m in marks.values():
            fut = np.array([d > cut for d in m.index.get_level_values(0)])
            m.loc[fut, "close"] = rng.uniform(50, 200, size=int(fut.sum()))
        new = signals(sch, g, e)
        for name, f in base.items():
            a = f.loc[f["date"] <= cut, "weight"].to_numpy()
            b = new[name].loc[new[name]["date"] <= cut, "weight"].to_numpy()
            if not np.array_equal(a, b):
                msg = f"causality violated: {name} at cutoff {cut}"
                raise AssertionError(msg)
            n_checked += len(a)
    return {"cutoffs": len(cutoffs), "weights_compared": n_checked, "passed": True}


# ---------------------------------------------------------------------------------------- main
def roll_in_week(leg: Leg, weeks: list[dt.date], n: int) -> list[bool]:
    """Whether the leg rolls in each of the first ``n`` decision weeks [D_k, D_k+1)."""
    days = leg.roll.index[leg.roll.to_numpy()]
    return [any(weeks[i] <= d < weeks[i + 1] for d in days) for i in range(n)]


def run_variant(
    dec: pd.DataFrame, structure: str, legs: Mapping[str, Leg], cost: Mapping[str, float],
    weeks: list[dt.date],
) -> tuple[StratPath, pd.DataFrame]:  # fmt: skip
    """Simulate one variant and aggregate it to the H1 decision weeks."""
    p = simulate(dec, structure, legs, cost)
    return p, weekly(p, weeks)


def main() -> None:  # noqa: PLR0915
    """Run the study and write results.json and weeks.csv."""
    gsw = carry1.gsw()
    effr = carry1.effr()
    fronts = load_fronts()
    marks = {r: load_marks(r) for r in ROOTS}
    grid, dropped = build_grid(marks, fronts)
    ids = {int(i) for m in marks.values() for i in m["instrument_id"].unique()}
    ticks = load_ticks(ids)
    legs = {r: build_leg(r, marks[r], fronts, grid, ticks) for r in ROOTS}
    table = desk_cost.load(carry1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ROOTS}  # never written out

    sch = schedules(grid)
    sig = signals(sch, gsw, effr)
    weeks = sch.weekly

    # ---- consistency checks on data handling
    for r in ROOTS:
        lg = legs[r]
        if lg.ret_bp.iloc[:-1].isna().any():
            msg = f"{r}: missing interval return"
            raise ValueError(msg)
    n_roll = {r: int(legs[r].roll.sum()) for r in ROOTS}
    minute = {r: marks[r]["minute"].to_dict() for r in ("ZT", "ZN")}
    mark_min = pd.Series(
        [min(int(minute[r][d, legs[r].held[d]]) for r in ("ZT", "ZN")) for d in weeks], index=weeks
    )
    early_marks = [str(d) for d in weeks if mark_min[d] < 14 * 60]
    iso = pd.Series(pd.to_datetime([str(d) for d in grid])).dt.isocalendar()
    n_iso_weeks = len({(int(a), int(b)) for a, b in zip(iso["year"], iso["week"], strict=True)})
    assert len(weeks) == n_iso_weeks, "a week was dropped silently"

    sessions_per_week = {}
    for name, (a, b) in WINDOWS.items():
        wk_in = [d for d in weeks[:-1] if a <= d <= b]
        nxt = {d: weeks[weeks.index(d) + 1] for d in wk_in}
        n_sess = sum(sum(1 for s in grid if d < s <= nxt[d]) for d in wk_in)
        sessions_per_week[name] = n_sess / len(wk_in)

    static_dec = sig["H1"].assign(weight=-1.0)
    paths, wks = {}, {}
    for name, dec in {"H1": sig["H1"], "static_steepener": static_dec}.items():
        paths[name], wks[name] = run_variant(dec, "2s10s", legs, cost, weeks)
    sec_struct = {"S1_monthly": "2s10s", "S2_expanding_mean": "2s10s", "S3_carry1_12": "2s10s",
                  "S4_5s30s": "5s30s", "S5_gsw_1m_funding": "2s10s",
                  "S6_scaled": "2s10s"}  # fmt: skip
    for name, st in sec_struct.items():
        paths[name], wks[name] = run_variant(sig[name], st, legs, cost, weeks)
    static_5s30s = sig["S4_5s30s"].assign(weight=-1.0)
    _, wk_static530 = run_variant(static_5s30s, "5s30s", legs, cost, weeks)

    h1 = wks["H1"]
    st = wks["static_steepener"]
    n_listed = len(weeks) - len(h1)
    assert len(h1) + n_listed == len(weeks)
    w_h1 = sig["H1"].set_index("date")["weight"]
    sign_change_weeks = int((w_h1.diff().fillna(0) != 0).sum())
    hold_weeks = len(weeks) - 1 - sign_change_weeks  # first decision is the initial entry
    assert 1 + sign_change_weeks + hold_weeks == len(weeks)

    h1_rep = window_report(h1, sig["H1"], sessions_per_week)
    st_rep = window_report(st, static_dec, sessions_per_week)
    diff = {}
    corr = {}
    y10 = gsw.assign(day=gsw["date"].dt.date).set_index("day")
    y10s = zero_yield(y10, 10.0)
    dy10 = []
    for i, d in enumerate(h1["decision"]):
        d1 = weeks[i + 1]
        a, b = y10s.get(d, np.nan), y10s.get(d1, np.nan)
        dy10.append(100 * (b - a))
    h1 = h1.assign(dy10_bp=dy10)
    for name in WINDOWS:
        m = h1["window"] == name
        dd = (h1.loc[m, "net"] - st.loc[m, "net"]).to_numpy()
        diff[name] = {"mean_bp": float(dd.mean()), "nw_t": nw_t(dd), "weeks": len(dd),
                      "usd_per_week_3k": float(dd.mean()) * USD_PER_BP}  # fmt: skip
        ok = m & h1["dy10_bp"].notna()
        corr[name] = {
            "h1_vs_static_steepener": float(np.corrcoef(h1.loc[m, "net"], st.loc[m, "net"])[0, 1]),
            "h1_vs_weekly_change_10y_yield": float(
                np.corrcoef(h1.loc[ok, "net"], h1.loc[ok, "dy10_bp"])[0, 1]
            ),
            "weeks_with_10y_change": int(ok.sum()),
        }

    # ---- secondary family (development only)
    dev = h1["window"] == "development"
    sec = {}
    for name in sec_struct:
        x = wks[name].loc[dev, "net"].to_numpy()
        bench = (st if sec_struct[name] == "2s10s" else wk_static530).loc[dev, "net"].to_numpy()
        t = nw_t(x)
        w_dev = sig[name].set_index("date")["weight"]
        w_dev = w_dev.loc[[d for d in w_dev.index if window_of(d) == "development"]]
        sec[name] = {"mean_net_bp": float(x.mean()), "nw_t_net": t,
                     "mean_gross_bp": float(wks[name].loc[dev, "gross"].mean()),
                     "sharpe_annual_net": float(x.mean() / x.std(ddof=1) * math.sqrt(52)),
                     "p_one_sided": float(1 - stats.norm.cdf(t)),
                     "mean_net_stress_bp": float(wks[name].loc[dev, "net_stress"].mean()),
                     "share_flattener": float((w_dev > 0).mean()),
                     "mean_weight": float(w_dev.mean()),
                     "mean_abs_weight": float(w_dev.abs().mean()),
                     "minus_static_mean_bp": float((x - bench).mean()),
                     "minus_static_nw_t": nw_t(x - bench), **concentration(x)}  # fmt: skip
    adj = holm([v["p_one_sided"] for v in sec.values()])
    for v, a in zip(sec.values(), adj, strict=True):
        v["holm_p"] = a
        v["pass_holm_5pct"] = bool(a < 0.05 and v["mean_net_bp"] > 0)

    trial_srs = [float(h1.loc[dev, "net"].mean() / h1.loc[dev, "net"].std(ddof=1))]
    trial_srs += [v["sharpe_annual_net"] / math.sqrt(52) for v in sec.values()]
    dsr = deflated_sharpe(h1.loc[dev, "net"].to_numpy(), trial_srs)

    dv = h1_rep["development"]
    va = h1_rep["validation"]
    k1 = not (dv["mean_net_bp"] <= 0 or dv["nw_t_net"] < 1.5)
    k2 = va["mean_net_bp"] > 0
    kill = {
        "1_development": {"rule": "mean weekly net <= 0 or NW t < 1.5 -> reject",
                          "mean_net_bp": dv["mean_net_bp"], "nw_t": dv["nw_t_net"],
                          "verdict": "pass" if k1 else "reject"},
        "2_validation": {"rule": "mean weekly net <= 0 -> reject",
                         "mean_net_bp": va["mean_net_bp"], "verdict": "pass" if k2 else "reject"},
        "3_holdout": "not run (Claude runs it once, only if 1 and 2 pass)",
        "overall": "reject" if not (k1 and k2) else "proceed to holdout",
    }  # fmt: skip

    causal = causality_check(
        sch, gsw, effr, marks={r: m.copy() for r, m in marks.items()}, base=sig
    )

    roll_coincide = int(
        sum(((paths["H1"].weight.shift(1) != paths["H1"].weight) & legs[r].roll).sum()
            for r in ("ZT", "ZN"))
    )  # fmt: skip
    results = {
        "study": "CARRY-1", "researcher": "claude", "round": 1,
        "units": "weekly P&L in yield bp per USD 3k DV01 per leg (sum of legs); USD at that size",
        "h1": h1_rep,
        "static_steepener": st_rep,
        "h1_minus_static_steepener": diff,
        "correlations": corr,
        "secondary_development": sec,
        "deflated_sharpe_h1_development": dsr,
        "kill_criteria": kill,
        "n_variants_evaluated": 1 + len(sec),
        "causality_check": causal,
        "data_checks": {
            "grid_sessions": len(grid), "sessions_dropped_no_front_mark": [str(d) for d in dropped],
            "decision_weeks": len(weeks), "weeks_scored": len(h1),
            "weeks_listed_excluded": [str(d) for d in weeks[len(h1):]],
            "weeks_identity": f"{len(weeks)} = {len(h1)} scored + {n_listed} listed",
            "h1_entry_plus_sign_changes_plus_holds":
                f"1 + {sign_change_weeks} + {hold_weeks} = {len(weeks)}",
            "rolls_per_root": n_roll,
            "h1_rebalance_on_roll_session_leg_count": roll_coincide,
            "decision_marks_before_14h_ny": early_marks,
            "decision_weeks_not_friday": [str(d) for d in weeks if d.weekday() != 4],
            "max_gsw_row_age_days_at_decision": int(
                (pd.to_datetime(sig["H1"]["date"].astype("str"))
                 - sig["H1"]["curve_date"].dt.tz_localize(None)).dt.days.max()
            ),
            "max_effr_age_days_at_decision": int(
                (pd.to_datetime(sig["H1"]["date"].astype("str"))
                 - pd.to_datetime(sig["H1"]["effr_date"])).dt.days.max()
            ),
            "presample_weekly_decisions_for_expanding_stats": len(sch.pre_weekly),
            "sessions_per_week": sessions_per_week,
        },
    }  # fmt: skip
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=float) + "\n")

    w = sig["H1"].set_index("date")
    rows = pd.DataFrame({
        "decision_date": h1["decision"].astype("str"),
        "window": h1["window"],
        "h1_position": w.loc[list(h1["decision"]), "weight"].astype(int).to_numpy(),
        "carry_sign": np.sign(w.loc[list(h1["decision"]), "C_2s10s"]).astype(int).to_numpy(),
        "carry_z_expanding": w.loc[list(h1["decision"]), "z"].round(2).to_numpy(),
        "roll_in_week_ZT": roll_in_week(legs["ZT"], weeks, len(h1)),
        "roll_in_week_ZN": roll_in_week(legs["ZN"], weeks, len(h1)),
        "h1_gross_bp": h1["gross"].round(3),
        "h1_net_bp": h1["net"].round(3),
        "static_steepener_net_bp": st["net"].round(3),
        "h1_minus_static_bp": (h1["net"] - st["net"]).round(3),
        **{f"{k}_net_bp": wks[k]["net"].round(3) for k in sec_struct},
    })  # fmt: skip
    rows.to_csv(HERE / "weeks.csv", index=False)
    print(json.dumps({"h1": {k: {kk: v[kk] for kk in ("weeks", "mean_net_bp", "nw_t_net",
                                                       "share_flattener", "sign_changes")}
                             for k, v in h1_rep.items()},
                      "diff": diff, "kill": kill["overall"],
                      "secondary": {k: (round(v["mean_net_bp"], 3), round(v["nw_t_net"], 2),
                                        round(v["holm_p"], 3)) for k, v in sec.items()}},
                     indent=1, default=float))  # fmt: skip


if __name__ == "__main__":
    main()
