"""SEAS-3 round 1 (Claude): the annual Treasury return cycle in ZN, development and validation.

Implements ``research/signals/SEAS-3/README.md`` (pre-registration) as written: long USD 3k DV01 of
ZN for the holds of September, October and November, short for March, April and May, flat in every
other month and over every month's last three sessions of the ZN session grid G. Each hold runs
from the C1 mark (15:00 New York) of the last G session of month m-1 to the C1 mark of the
fourth-to-last G session of month m, in the ZN contract that is front on the exit session.

Units: yield bp per unit of USD 3k DV01 (``_bp``), USD per USD 3k DV01 (``_usd``). Gross
g = -s * dy with dy = -1e4 (P_b - P_a) / P_a / D. Desk cost (``desk-v1``) is two orders at USD 3k
DV01, read from the extract's ``desk_cost.toml``; only the per-hold cost at that size is written.

Timing: the position of a hold depends only on the calendar month and on which sessions belong to
G (no price enters the rule); every mark is a 15:00 close known at its timestamp. Data: the SEAS-3
study extract (``USTALPHA_DATA_DIR``), rows dated before 2023-01-01 only.

Run: ``USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/SEAS-3/claude/study.py``.
Writes ``results.json``, ``holds.csv`` and ``trials.jsonl`` next to this file.
"""

import csv
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, cast

import numpy as np
import pandas as pd
from scipy import stats as sps

from ustalpha.eval import desk_cost
from ustalpha.studies import seas3

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = "America/New_York"
RUN_ID = "claude-r1-20261205"
COST_ID = "desk-v1"
DECISION_K = 3.0  # USD k DV01 per order: the decision size (the only size reported)
USD_PER_BP = 1000.0 * DECISION_K
DURATION = {"ZN": 6.3, "ZF": 4.1, "ZB": 13.5}  # fixed durations of the pre-registration, def. 6
FACE_USD = 100_000.0  # face value of ZN, ZF and ZB (CME contract specs); USD per point = face / 100
FEE_USD_RT = 2.50  # tick-v1: USD per contract per round trip
CUT = pd.Timestamp("2023-01-01")  # nothing dated on or after this is used
WINDOWS = {
    "development": (pd.Period("2010-06", "M"), pd.Period("2018-12", "M")),
    "validation": (pd.Period("2019-01", "M"), pd.Period("2022-12", "M")),
}
FIRST_MONTH, LAST_MONTH = WINDOWS["development"][0], WINDOWS["validation"][1]
AUTUMN, SPRING = (9, 10, 11), (3, 4, 5)
MONTH_NAMES = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
SEED = 20261205

type Arr = Sequence[float] | np.ndarray | pd.Series


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule: candidate id, root, exit rule and a position per calendar month."""

    cid: str
    root: str
    exit_rule: str  # "fourth_last" (H1: last three sessions flat) or "last" (month-end included)
    position: Mapping[int, int]  # calendar month -> +1 / -1; absent = flat
    family: str  # "primary", "secondary" or "benchmark"


def _pos(long: Sequence[int], short: Sequence[int] = ()) -> dict[int, int]:
    return {**dict.fromkeys(long, 1), **dict.fromkeys(short, -1)}


VARIANTS = (
    Variant(
        cid="SEAS-3/H1/base",
        root="ZN",
        exit_rule="fourth_last",
        position=_pos(AUTUMN, SPRING),
        family="primary",
    ),
    Variant(
        cid="SEAS-3/S1/shift-earlier",
        root="ZN",
        exit_rule="fourth_last",
        position=_pos((8, 9, 10), (2, 3, 4)),
        family="secondary",
    ),
    Variant(
        cid="SEAS-3/S2/month-end-in",
        root="ZN",
        exit_rule="last",
        position=_pos(AUTUMN, SPRING),
        family="secondary",
    ),
    Variant(
        cid="SEAS-3/S3/zf",
        root="ZF",
        exit_rule="fourth_last",
        position=_pos(AUTUMN, SPRING),
        family="secondary",
    ),
    Variant(
        cid="SEAS-3/S4/zb",
        root="ZB",
        exit_rule="fourth_last",
        position=_pos(AUTUMN, SPRING),
        family="secondary",
    ),
    Variant(
        cid="SEAS-3/S5/autumn-only",
        root="ZN",
        exit_rule="fourth_last",
        position=_pos(AUTUMN),
        family="secondary",
    ),
    Variant(
        cid="SEAS-3/B/always-long",
        root="ZN",
        exit_rule="fourth_last",
        position=_pos(AUTUMN + SPRING),
        family="benchmark",
    ),
    Variant(
        cid="SEAS-3/B/placebo-3m",
        root="ZN",
        exit_rule="fourth_last",
        position=_pos((12, 1, 2), (6, 7, 8)),
        family="benchmark",
    ),
    Variant(
        cid="SEAS-3/B/every-month-long",
        root="ZN",
        exit_rule="fourth_last",
        position=_pos(range(1, 13)),
        family="benchmark",
    ),
)


# --------------------------------------------------------------------------------------------
# Data: marks, grid, rolls, exclusions, ticks
# --------------------------------------------------------------------------------------------


def c1_marks(bars: pd.DataFrame) -> pd.DataFrame:
    """C1 mark of each (session, contract): close of the 14:59 NY bar, else the last 14:00-14:58.

    Args:
        bars: 1-minute bars with ``ts`` (bar start, UTC), ``session_date``, ``instrument_id``,
            ``symbol``, ``close``.

    Returns:
        One row per (``session``, ``instrument_id``, ``symbol``) with ``mark`` (contract points),
        ``mark_ts`` (bar start, UTC) and ``fallback`` (True when no 14:59 bar). Only bars on the
        session's own calendar date in New York are used.
    """
    ny = bars["ts"].dt.tz_convert(NY)
    minute = ny.dt.hour * 60 + ny.dt.minute
    session = pd.to_datetime(bars["session_date"].astype(str))
    keep = (
        (minute >= 14 * 60)
        & (minute <= 14 * 60 + 59)
        & (ny.dt.tz_localize(None).dt.normalize() == session)
    )
    w = pd.DataFrame(
        {
            "session": session[keep],
            "instrument_id": bars.loc[keep, "instrument_id"].astype("int64"),
            "symbol": bars.loc[keep, "symbol"],
            "mark": bars.loc[keep, "close"],
            "mark_ts": bars.loc[keep, "ts"],
            "minute": minute[keep],
        }
    ).sort_values(["session", "instrument_id", "mark_ts"])
    last = w.groupby(["session", "instrument_id", "symbol"], sort=True).tail(1)
    out = last.assign(fallback=last["minute"] != 14 * 60 + 59).drop(columns="minute")
    return out.reset_index(drop=True)


def front_table(root: str) -> pd.DataFrame:
    """Front contract per session (``rolls()``), dated before the cut."""
    r = seas3.rolls()
    r = r[r["root"] == root].assign(session=lambda d: pd.to_datetime(d["session_date"]))
    if r["session"].max() >= CUT:
        msg = "rolls table carries rows on or after 2023-01-01"
        raise RuntimeError(msg)
    return (
        pd.DataFrame(
            {
                "session": r["session"],
                "front_id": r["front_id"].astype("int64"),
                "front_symbol": r["front_symbol"],
            }
        )
        .sort_values("session")
        .reset_index(drop=True)
    )


def check_front_consistency(bars: pd.DataFrame, front: pd.DataFrame) -> int:
    """Assert that the bars' ``is_front`` contract equals the roll table's front on each session."""
    f = bars.loc[bars["is_front"], ["session_date", "instrument_id", "symbol"]].drop_duplicates()
    f = f.assign(session=pd.to_datetime(f["session_date"].astype(str)))
    if f["session"].duplicated().any():
        msg = "more than one is_front contract on a session"
        raise RuntimeError(msg)
    m = f.merge(front, on="session", how="inner")
    bad = (m["instrument_id"].astype("int64") != m["front_id"]) | (m["symbol"] != m["front_symbol"])
    if bad.any():
        msg = f"is_front disagrees with rolls() on {int(bad.sum())} sessions"
        raise RuntimeError(msg)
    return len(m)


def session_grid(marks: pd.DataFrame, front: pd.DataFrame) -> pd.DataFrame:
    """Grid G: sessions on which the front contract has a C1 mark (with that contract)."""
    m = front.merge(
        marks,
        left_on=["session", "front_id", "front_symbol"],
        right_on=["session", "instrument_id", "symbol"],
        how="inner",
    )
    return m[["session", "front_id", "front_symbol"]].sort_values("session").reset_index(drop=True)


def exclusion_rows(root: str) -> pd.DataFrame:
    """``configs/data_quality.csv`` exclude rows for ``root`` or "*" on ohlcv-1m, before the cut."""
    rows: list[dict[str, Any]] = []
    with (REPO / "configs" / "data_quality.csv").open(newline="") as fh:
        for r in csv.DictReader(fh):
            start = pd.Timestamp(r["date_from"])
            if start >= CUT:  # rows dated in or after the unusable window are not used
                continue
            if (
                r["action"] == "exclude"
                and r["root"] in {"*", root}
                and r["schema"] in {"*", "ohlcv-1m"}
            ):
                rows.append(
                    {"start": start, "end": pd.Timestamp(r["date_to"]), "reason": r["reason"]}
                )
    return pd.DataFrame(rows, columns=["start", "end", "reason"])


def all_exclusion_dates(root: str) -> list[tuple[pd.Timestamp, pd.Timestamp]]:
    """Date ranges of the applicable exclude rows (for the report)."""
    e = exclusion_rows(root)
    return list(zip(e["start"], e["end"], strict=True))


def tick_lookup(root: str) -> pd.DataFrame:
    """Outright futures definitions of ``root``: id, symbol, validity dates and tick (points)."""
    i = seas3.instruments()
    i = i[(i["root"] == root) & (i["instrument_class"] == "F")]
    uom = i["unit_of_measure_qty"].dropna()
    if not (uom == FACE_USD).all():
        msg = f"{root}: face value differs from {FACE_USD}"
        raise RuntimeError(msg)
    return pd.DataFrame(
        {
            "instrument_id": i["instrument_id"].astype("int64"),
            "symbol": i["raw_symbol"],
            "activation": i["activation"].dt.normalize(),
            "expiration": i["expiration"],
            "tick": i["min_price_increment"].astype(float),
        }
    )


def tick_of(ticks: pd.DataFrame, instrument_id: int, symbol: str, day: pd.Timestamp) -> float:
    """Tick of a contract matched on id, symbol and date together (PROCESS.md 2b)."""
    m = ticks[
        (ticks["instrument_id"] == instrument_id)
        & (ticks["symbol"] == symbol)
        & (ticks["activation"] <= day)
        & (ticks["expiration"] >= day)
    ]
    if len(m) != 1:
        msg = f"tick lookup for {symbol} ({instrument_id}) on {day.date()}: {len(m)} matches"
        raise RuntimeError(msg)
    return float(m["tick"].iloc[0])


# --------------------------------------------------------------------------------------------
# Holds
# --------------------------------------------------------------------------------------------


def schedule(grid: pd.DataFrame, exit_rule: str) -> pd.DataFrame:
    """Entry session a, exit session b and contract (front on b) of every month's hold.

    Uses the calendar and the grid only. A month needs at least four G sessions; the entry is the
    last G session of the previous month (absent for the first month of the extract).
    """
    g = grid.assign(month=grid["session"].dt.to_period("M"))
    by_month: dict[Any, pd.DataFrame] = {
        m: d.reset_index(drop=True) for m, d in g.groupby("month", sort=True)
    }
    rows = []
    for m in pd.period_range(FIRST_MONTH, LAST_MONTH, freq="M"):
        cur, prev = by_month.get(m), by_month.get(m - 1)
        if cur is None or len(cur) < 4:
            msg = f"month {m} has fewer than four G sessions"
            raise RuntimeError(msg)
        k = len(cur) - 4 if exit_rule == "fourth_last" else len(cur) - 1
        b = cur.iloc[k]
        a = prev["session"].iloc[-1] if prev is not None else pd.NaT
        rows.append(
            {
                "month": m,
                "entry_session": a,
                "exit_session": b["session"],
                "contract_id": int(b["front_id"]),
                "contract": b["front_symbol"],
                "n_sessions": int(((g["session"] > a) & (g["session"] <= b["session"])).sum())
                if prev is not None
                else 0,
            }
        )
    return pd.DataFrame(rows)


def price_holds(
    sched: pd.DataFrame, rd: RootData, *, root: str, cost_bp: float, ticks: pd.DataFrame
) -> pd.DataFrame:
    """Status (kept or first exclusion reason), long return, cost and stress of every hold.

    ``r_long_bp`` is the yield-bp gain of a long: 1e4 (P_b - P_a) / P_a / D. ``cost_bp`` is the
    desk round trip at USD 3k DV01 (two orders); ``stress_bp`` the tick-v1 round trip.
    """
    marks, grid, front = rd.marks, rd.grid, rd.front
    mk = marks.set_index(["session", "instrument_id", "symbol"])["mark"]
    excl = exclusion_rows(root)
    dur = DURATION[root]
    fronts = front.set_index("session")["front_id"]
    out = []
    for h in sched.to_dict("records"):
        a, b, cid, sym = h["entry_session"], h["exit_session"], h["contract_id"], h["contract"]
        status, r_long, stress, entry_role = "kept", math.nan, math.nan, ""
        inside: Any = (
            grid["session"][(grid["session"] > a) & (grid["session"] <= b)] if pd.notna(a) else []
        )
        hit = [
            x["reason"]
            for _, x in excl.iterrows()
            if any((s >= x["start"]) & (s <= x["end"]) for s in inside)
        ]
        pa = mk.get((a, cid, sym), math.nan) if pd.notna(a) else math.nan
        pb = mk.get((b, cid, sym), math.nan)
        if hit:
            status = "excluded: data_quality " + hit[0].split(":")[0]
        elif not np.isfinite(pa):
            status = "excluded: no C1 mark at entry" + (
                " (before the extract)" if pd.isna(a) else ""
            )
        elif not np.isfinite(pb):
            status = "excluded: no C1 mark at exit"
        else:
            r_long = 1e4 * (pb - pa) / pa / dur
            tick = tick_of(ticks, cid, sym, a)
            stress = (1e4 * tick / pa + 1e4 * FEE_USD_RT / (pa * FACE_USD / 100.0)) / dur
            entry_role = "front" if int(fronts.get(a, -1)) == cid else "second"
        out.append(
            {
                "status": status,
                "r_long_bp": r_long,
                "cost_bp": cost_bp,
                "stress_bp": stress,
                "entry_role": entry_role,
            }
        )
    return pd.concat([sched.reset_index(drop=True), pd.DataFrame(out)], axis=1)


@dataclass(frozen=True, slots=True, kw_only=True)
class RootData:
    """Everything one root's holds need, built from its bars."""

    marks: pd.DataFrame
    grid: pd.DataFrame
    front: pd.DataFrame


def build_root(bars: pd.DataFrame, root: str) -> RootData:
    """Marks, grid and front table of ``root`` from its 1-minute bars."""
    front = front_table(root)
    marks = c1_marks(bars)
    return RootData(marks=marks, grid=session_grid(marks, front), front=front)


def window_of(m: pd.Period) -> str:
    """Window of a hold month."""
    for name, (lo, hi) in WINDOWS.items():
        if lo <= m <= hi:
            return name
    msg = f"month {m} outside the study windows"
    raise RuntimeError(msg)


def variant_holds(base: pd.DataFrame, v: Variant) -> pd.DataFrame:
    """Active-month holds of a variant with gross, net and stressed net (yield bp per unit)."""
    s = base["month"].map(lambda m: v.position.get(m.month, 0))
    d = base.assign(position=s)[s != 0].copy()
    gross = d["position"] * d["r_long_bp"]
    return d.assign(
        window=d["month"].map(window_of),
        leg=np.where(d["position"] > 0, "long", "short"),
        year=d["month"].map(lambda m: m.year),
        gross_bp=gross,
        net_bp=gross - d["cost_bp"],
        stress_net_bp=gross - d["stress_bp"],
    ).reset_index(drop=True)


# --------------------------------------------------------------------------------------------
# Statistics
# --------------------------------------------------------------------------------------------


def nw_lag(n: int) -> int:
    """Newey-West lag of the pre-registration: max(floor(4 (T/100)^(2/9)), 2)."""
    return int(max(math.floor(4 * (n / 100) ** (2 / 9)), 2))


def nw_se(x: Arr) -> float:
    """Newey-West (Bartlett) standard error of the mean of a series in date order (NaN if n < 5)."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n < 5 or not np.isfinite(v).all():
        return math.nan
    lag = nw_lag(n)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(s / n) if s > 0 else math.nan


def nw_t(x: Arr) -> float:
    """Newey-West t of the mean of a series in date order."""
    v = np.asarray(x, dtype=float)
    se = nw_se(v)
    return float(v.mean() / se) if np.isfinite(se) else math.nan


def simple_t(x: Arr) -> float:
    """Ordinary t of the mean (independent observations)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 2 or v.std(ddof=1) == 0:
        return math.nan
    return float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v))))


def one_sided_p(t: float, n: int) -> float:
    """One-sided p of a positive mean from a t statistic (Student t, n - 1 degrees of freedom)."""
    return float(sps.t.sf(t, df=n - 1)) if np.isfinite(t) else math.nan


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values."""
    order = np.argsort(p)
    m = len(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * p[i]))
        adj[i] = run
    return [float(x) for x in adj]


def _r(x: float, nd: int = 4) -> float | None:
    return round(float(x), nd) if np.isfinite(x) else None


def series_stats(d: pd.DataFrame, per_year: int) -> dict[str, Any]:
    """Headline statistics of an active-month series (kept holds, date order)."""
    net, gross = d["net_bp"].to_numpy(), d["gross_bp"].to_numpy()
    if len(net) == 0:
        return {"n": 0}
    sd = float(net.std(ddof=1)) if len(net) > 1 else math.nan
    return {
        "n": len(net),
        "n_long": int((d["position"] > 0).sum()),
        "n_short": int((d["position"] < 0).sum()),
        "mean_gross_bp": _r(gross.mean()),
        "mean_cost_bp_per_hold": _r(d["cost_bp"].mean()),
        "mean_net_bp": _r(net.mean()),
        "median_net_bp": _r(float(np.median(net))),
        "sd_net_bp": _r(sd),
        "hit_rate": _r(float((net > 0).mean())),
        "nw_lag": nw_lag(len(net)),
        "nw_t_net": _r(nw_t(net)),
        "nw_t_gross": _r(nw_t(gross)),
        "nw_ci95_net_bp": [_r(net.mean() - 1.96 * nw_se(net)), _r(net.mean() + 1.96 * nw_se(net))],
        "mean_sessions_per_hold": _r(d["n_sessions"].mean(), 2),
        "sharpe_annual": _r(math.sqrt(per_year) * net.mean() / sd),
        "usd_net_per_hold": _r(USD_PER_BP * net.mean(), 0),
        "usd_net_per_year": _r(USD_PER_BP * net.mean() * per_year, 0),
        "stress_tick_v1": {
            "mean_stress_cost_bp_per_hold": _r(d["stress_bp"].mean()),
            "mean_net_bp": _r(d["stress_net_bp"].mean()),
            "nw_t": _r(nw_t(d["stress_net_bp"])),
        },
    }


def annual_contrast(d: pd.DataFrame) -> dict[str, Any]:
    """Sum of a year's active-month net, its mean and t over years, and reliance on 1-2 years."""
    by = d.groupby("year")["net_bp"].agg(["sum", "count"])
    full = by[by["count"] == by["count"].max()]
    srt = by["sum"].sort_values(ascending=False)

    def summ(s: pd.Series) -> dict[str, Any]:
        return {
            "n_years": len(s),
            "mean_bp": _r(s.mean()),
            "t_years": _r(simple_t(s)),
            "years_positive": int((s > 0).sum()),
        }

    return {
        "by_year_sum_net_bp": {int(cast(int, y)): _r(v) for y, v in by["sum"].items()},
        "all_years": summ(by["sum"]),
        "full_cycles_only": summ(full["sum"]),
        "without_best_year": {"dropped": int(srt.index[0]), **summ(srt.iloc[1:])},
        "without_best_two_years": {
            "dropped": [int(x) for x in srt.index[:2]],
            **summ(srt.iloc[2:]),
        },
        "without_worst_year": {"dropped": int(srt.index[-1]), **summ(srt.iloc[:-1])},
    }


def concentration(d: pd.DataFrame) -> dict[str, Any]:
    """Best and worst month, mean without each, leave-one-year-out NW t range, by year, by leg."""
    net = d["net_bp"]
    ib, iw = int(cast(int, net.idxmax())), int(cast(int, net.idxmin()))
    loyo = {}
    for y in sorted(d["year"].unique()):
        rest = d[d["year"] != y]["net_bp"]
        loyo[int(y)] = {"mean_bp": _r(rest.mean()), "nw_t": _r(nw_t(rest))}
    ts = [v["nw_t"] for v in loyo.values() if v["nw_t"] is not None]
    legs = {}
    for leg, g in d.groupby("leg"):
        legs[str(leg)] = {
            "n": len(g),
            "mean_gross_bp": _r(g["gross_bp"].mean()),
            "mean_net_bp": _r(g["net_bp"].mean()),
            "nw_t": _r(nw_t(g["net_bp"])),
            "hit_rate": _r(float((g["net_bp"] > 0).mean())),
        }
    by_year = {
        int(cast(int, y)): {
            "n": len(g),
            "sum_net_bp": _r(g["net_bp"].sum()),
            "mean_net_bp": _r(g["net_bp"].mean()),
        }
        for y, g in d.groupby("year")
    }
    return {
        "best_month": {
            "month": str(d.loc[ib, "month"]),
            "net_bp": _r(net[ib]),
            "mean_without_bp": _r(net.drop(ib).mean()),
        },
        "worst_month": {
            "month": str(d.loc[iw, "month"]),
            "net_bp": _r(net[iw]),
            "mean_without_bp": _r(net.drop(iw).mean()),
        },
        "leave_one_year_out_nw_t_range": [_r(min(ts)), _r(max(ts))] if ts else None,
        "leave_one_year_out": loyo,
        "by_year": by_year,
        "legs": legs,
    }


def window_block(d: pd.DataFrame, per_year: int) -> dict[str, Any]:
    """All statistics of one variant in one window (kept holds only)."""
    k = d[d["status"] == "kept"].sort_values("month").reset_index(drop=True)
    out = series_stats(k, per_year)
    if out["n"] >= 3:
        out["concentration"] = concentration(k)
        out["annual_contrast"] = annual_contrast(k)
    return out


def deflated_sharpe(net: np.ndarray, n_trials: int, sr_trials: Sequence[float]) -> dict[str, Any]:
    """Deflated Sharpe (Bailey and Lopez de Prado 2014) of a per-period net series.

    SR0 = sd(SR_trials) * ((1 - gamma) z(1 - 1/N) + gamma z(1 - 1/(N e))); DSR = PSR(SR0).
    """
    n = len(net)
    sr = float(net.mean() / net.std(ddof=1))
    skew, kurt = float(sps.skew(net)), float(sps.kurtosis(net, fisher=False))
    sd_trials = float(np.std(sr_trials, ddof=1))
    g = 0.5772156649015329
    sr0 = sd_trials * (
        (1 - g) * sps.norm.ppf(1 - 1 / n_trials) + g * sps.norm.ppf(1 - 1 / (n_trials * math.e))
    )
    den = 1 - skew * sr + (kurt - 1) / 4 * sr**2

    def psr(star: float) -> float:
        return float(sps.norm.cdf((sr - star) * math.sqrt(n - 1) / math.sqrt(den)))

    return {
        "n": n,
        "sr_per_hold": _r(sr),
        "skew": _r(skew),
        "kurtosis": _r(kurt),
        "n_trials": n_trials,
        "sd_trial_sr": _r(sd_trials),
        "sr0": _r(float(sr0)),
        "psr_vs_0": _r(psr(0.0)),
        "dsr": _r(psr(float(sr0))),
    }


# --------------------------------------------------------------------------------------------
# Self-checks
# --------------------------------------------------------------------------------------------


def schedule_key(base: pd.DataFrame) -> pd.DataFrame:
    """The price-free part of a hold table: months, sessions, contracts, positions, status."""
    pos = base["month"].map(lambda m: VARIANTS[0].position.get(m.month, 0))
    return base.assign(position=pos)[
        ["month", "entry_session", "exit_session", "contract_id", "contract", "status", "position"]
    ].reset_index(drop=True)


def causality_checks(
    bars: pd.DataFrame, rd: RootData, base: pd.DataFrame, cost_bp: float, ticks: pd.DataFrame
) -> dict[str, Any]:
    """Corrupt prices and show the rule does not move.

    (1) Every price replaced by noise: grid, schedule, contracts, positions and the kept/excluded
    set are identical (no price enters the rule). (2) For each kept H1 hold, every price after its
    exit bar is corrupted: that hold's gross, and every position and hold, are unchanged.
    """
    rng = np.random.default_rng(SEED)
    px = ["open", "high", "low", "close"]

    def rebuild(b: pd.DataFrame) -> pd.DataFrame:
        r = build_root(b, "ZN")
        sch = schedule(r.grid, "fourth_last")
        return price_holds(sch, r, root="ZN", cost_bp=cost_bp, ticks=ticks)

    noisy = bars.copy()
    noisy[px] = noisy[px].to_numpy() * rng.uniform(0.5, 1.5, size=(len(noisy), 1))
    b1 = rebuild(noisy)
    all_noise_same = schedule_key(b1).equals(schedule_key(base))

    h1 = variant_holds(base, VARIANTS[0])
    kept = h1[h1["status"] == "kept"]
    exit_ts = rd.marks.set_index(["session", "instrument_id", "symbol"])["mark_ts"]
    fails, n_checked = [], 0
    for h in kept.to_dict("records"):
        t_exit = exit_ts[(h["exit_session"], h["contract_id"], h["contract"])] + pd.Timedelta(
            minutes=1
        )
        after = (bars["ts"] >= t_exit).to_numpy()
        cor = bars.copy()
        cor.loc[after, px] = cor.loc[after, px].to_numpy() * rng.uniform(
            0.5, 1.5, size=(int(after.sum()), 1)
        )
        b2 = rebuild(cor)
        row = b2[b2["month"] == h["month"]].iloc[0]
        same_hold = math.isclose(
            row["r_long_bp"],
            base.loc[base["month"] == h["month"], "r_long_bp"].iloc[0],
            rel_tol=0,
            abs_tol=1e-12,
        )
        if not (same_hold and schedule_key(b2).equals(schedule_key(base))):
            fails.append(str(h["month"]))
        n_checked += 1
    return {
        "all_prices_noised_rule_unchanged": bool(all_noise_same),
        "holds_checked_future_corruption": n_checked,
        "holds_changed": fails,
        "position_inputs": "calendar month of the hold and the session grid G only",
    }


# --------------------------------------------------------------------------------------------
# Main
# --------------------------------------------------------------------------------------------


def load_bars(root: str) -> pd.DataFrame:
    """1-minute bars of ``root``; refuses any row on or after the cut."""
    b: pd.DataFrame = seas3.bars_1m(root)
    if pd.Timestamp(str(max(b["session_date"]))) >= CUT:
        msg = f"{root} bars carry sessions on or after 2023-01-01"
        raise RuntimeError(msg)
    return b


def month_table(base: pd.DataFrame) -> dict[str, Any]:
    """Mean long return by calendar month and window (kept holds): the shape of the cycle."""
    k = base[base["status"] == "kept"].assign(
        cal=base["month"].map(lambda m: m.month), window=base["month"].map(window_of)
    )
    out: dict[str, Any] = {}
    for w, g in k.groupby("window"):
        out[str(w)] = {
            MONTH_NAMES[int(cast(int, c)) - 1]: {
                "n": len(x),
                "mean_long_bp": _r(x["r_long_bp"].mean()),
                "t": _r(simple_t(x["r_long_bp"])),
            }
            for c, x in g.groupby("cal")
        }
    return out


def month_end_corr(
    zn: RootData, base_last: pd.DataFrame, cost_bp: float, ticks: pd.DataFrame
) -> dict[str, Any]:
    """Correlation of S2 (and H1) net with the signed month-end return of the same months.

    Month-end return: long ZN from the C1 mark of the fourth-to-last G session to that of the last
    G session of the month, in the front contract on the last session (EOM-1's window); signed by
    the H1 position.
    """
    last = schedule(zn.grid, "last")
    four = schedule(zn.grid, "fourth_last")
    me = last.assign(entry_session=four["exit_session"].to_numpy())
    me = price_holds(me, zn, root="ZN", cost_bp=cost_bp, ticks=ticks)
    h1 = variant_holds(price_holds(four, zn, root="ZN", cost_bp=cost_bp, ticks=ticks), VARIANTS[0])
    s2 = variant_holds(base_last, VARIANTS[2])
    out: dict[str, Any] = {}
    for w in WINDOWS:
        j = (
            s2[s2["window"] == w][["month", "net_bp", "position", "status"]]
            .merge(
                me[["month", "r_long_bp", "status"]].rename(
                    columns={"r_long_bp": "me_long", "status": "me_st"}
                ),
                on="month",
            )
            .merge(
                h1[["month", "net_bp", "status"]].rename(
                    columns={"net_bp": "h1_net", "status": "h1_st"}
                ),
                on="month",
            )
        )
        j = j[(j["status"] == "kept") & (j["me_st"] == "kept") & (j["h1_st"] == "kept")]
        signed = j["position"] * j["me_long"]
        out[w] = {
            "n": len(j),
            "corr_s2_net_vs_signed_month_end": _r(float(np.corrcoef(j["net_bp"], signed)[0, 1])),
            "corr_s2_net_vs_long_month_end": _r(
                float(np.corrcoef(j["net_bp"], j["me_long"])[0, 1])
            ),
            "corr_h1_net_vs_signed_month_end": _r(float(np.corrcoef(j["h1_net"], signed)[0, 1])),
            "mean_signed_month_end_bp": _r(signed.mean()),
            "nw_t_signed_month_end": _r(nw_t(signed)),
        }
    return out


def exclusion_table(h1: pd.DataFrame) -> dict[str, Any]:
    """Scheduled = traded + excluded, by window and first reason (asserted)."""
    out: dict[str, Any] = {}
    for w, g in h1.groupby("window"):
        counts = g["status"].value_counts().to_dict()
        scheduled = len(g)
        traded = int(counts.get("kept", 0))
        if scheduled != traded + sum(v for k, v in counts.items() if k != "kept"):
            msg = "a hold dropped silently"
            raise RuntimeError(msg)
        out[str(w)] = {
            "scheduled": scheduled,
            "traded": traded,
            "excluded": {k: int(v) for k, v in counts.items() if k != "kept"},
            "excluded_months": [str(m) for m in g.loc[g["status"] != "kept", "month"]],
        }
    return out


def gap_sensitivity(bars: pd.DataFrame, h1: pd.DataFrame) -> dict[str, Any]:
    """Not the registered rule: the validation mean if the March 2020 entry were on 2020-02-28.

    Sessions 2020-02-27 and 2020-02-28 have no ZN bar in 14:00-14:59 New York (vendor gap), so G
    skips them and the March 2020 hold enters at the 2020-02-26 mark (registered rule). Here the
    entry is instead the open of the hold contract's first bar at or after 15:00 on 2020-02-28.
    Also: validation without March 2020, and the probability of a development t this low if the
    true mean were the L0-implied 3.1 bp (normal approximation with the NW standard error).
    """
    m = pd.Period("2020-03", "M")
    row = h1[h1["month"] == m].iloc[0]
    ny = bars["ts"].dt.tz_convert(NY)
    sel = (
        (pd.to_datetime(bars["session_date"].astype(str)) == pd.Timestamp("2020-02-28"))
        & (bars["instrument_id"].astype("int64") == row["contract_id"])
        & (bars["symbol"] == row["contract"])
        & (ny.dt.hour >= 15)
    )
    first = bars[sel].sort_values("ts").iloc[0]
    exit_sel = (
        (pd.to_datetime(bars["session_date"].astype(str)) == row["exit_session"])
        & (bars["instrument_id"].astype("int64") == row["contract_id"])
        & (bars["symbol"] == row["contract"])
    )
    pb = float(c1_marks(bars[exit_sel])["mark"].iloc[0])
    pa = float(first["open"])
    g_alt = row["position"] * 1e4 * (pb - pa) / pa / DURATION["ZN"]
    val = h1[(h1["window"] == "validation") & (h1["status"] == "kept")]
    alt = val["net_bp"].where(val["month"] != m, g_alt - row["cost_bp"])
    dev = h1[(h1["window"] == "development") & (h1["status"] == "kept")]["net_bp"].to_numpy()
    se = nw_se(dev)
    return {
        "march_2020_registered_entry_session": str(row["entry_session"].date()),
        "march_2020_net_bp_registered": _r(row["net_bp"]),
        "march_2020_net_bp_entry_2020_02_28_15h": _r(g_alt - row["cost_bp"]),
        "validation_mean_net_bp_with_alt_entry": _r(alt.mean()),
        "validation_nw_t_with_alt_entry": _r(nw_t(alt)),
        "validation_mean_net_bp_without_march_2020": _r(
            val.loc[val["month"] != m, "net_bp"].mean()
        ),
        "dev_prob_mean_this_low_if_true_3p1bp": _r(float(sps.norm.cdf((dev.mean() - 3.1) / se))),
        "dev_prob_mean_this_low_if_true_7p6bp": _r(float(sps.norm.cdf((dev.mean() - 7.6) / se))),
    }


def per_year_of(v: Variant) -> int:
    """Active holds a year (annualisation of the Sharpe)."""
    return len(v.position)


def write_trials(blocks: Mapping[str, Mapping[str, Any]], code: str) -> None:
    """One JSON line per variant, window and metric."""
    lines = []
    for v in VARIANTS:
        for w in WINDOWS:
            b = blocks[v.cid][w]
            n = int(b.get("n", 0))
            note = f"{v.family}; {v.root}; exit {v.exit_rule}; desk cost, USD 3k DV01/order"
            for metric, key, unit in (
                ("net_bp_per_active_month", "mean_net_bp", "bp_yield_per_unit_3k_dv01"),
                ("gross_bp_per_active_month", "mean_gross_bp", "bp_yield_per_unit_3k_dv01"),
                ("nw_t", "nw_t_net", "t"),
            ):
                val = b.get(key)
                lines.append(
                    json.dumps(
                        {
                            "candidate_id": v.cid,
                            "run_id": RUN_ID,
                            "sample": w,
                            "metric": metric,
                            "value": val,
                            "unit": unit,
                            "n_obs": n,
                            "cost_id": COST_ID,
                            "code": code,
                            "status": "ok" if val is not None else "failed",
                            "note": note,
                        }
                    )
                )
    (HERE / "trials.jsonl").write_text("\n".join(lines) + "\n")


def write_holds(h1: pd.DataFrame) -> None:
    """``holds.csv``: one row per scheduled H1 active month; dates and derived returns only."""
    cols = [
        "month",
        "window",
        "leg",
        "status",
        "contract",
        "entry_contract_role",
        "entry_session",
        "exit_session",
        "n_sessions",
        "position",
        "gross_bp",
        "cost_bp",
        "net_bp",
        "stress_net_bp",
        "net_usd",
    ]
    d = h1.assign(
        month=h1["month"].astype(str),
        entry_contract_role=h1["entry_role"],
        entry_session=h1["entry_session"].dt.strftime("%Y-%m-%d").fillna(""),
        exit_session=h1["exit_session"].dt.strftime("%Y-%m-%d"),
        net_usd=(USD_PER_BP * h1["net_bp"]).round(0),
    )
    for c in ("gross_bp", "cost_bp", "net_bp", "stress_net_bp"):
        d[c] = d[c].round(4)
    d.loc[d["status"] != "kept", ["cost_bp"]] = math.nan
    d[cols].to_csv(HERE / "holds.csv", index=False)


def secondary_family(blocks: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """The five secondary tests, one-sided, Holm-adjusted within each window."""
    sec = [v for v in VARIANTS if v.family == "secondary"]
    out: dict[str, Any] = {}
    for w in WINDOWS:
        p = [
            one_sided_p(blocks[v.cid][w]["nw_t_net"] or math.nan, blocks[v.cid][w]["n"])
            for v in sec
        ]
        adj = holm(p)
        out[w] = {
            v.cid: {
                "n": blocks[v.cid][w]["n"],
                "mean_net_bp": blocks[v.cid][w]["mean_net_bp"],
                "nw_t": blocks[v.cid][w]["nw_t_net"],
                "p_one_sided": _r(pi),
                "p_holm": _r(pa),
                "reject_at_0.05_holm": bool(pa < 0.05),
            }
            for v, pi, pa in zip(sec, p, adj, strict=True)
        }
    return out


def kill_criteria(blocks: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Kill criteria 1-4 of the pre-registration (5 is the forward holdout: not run)."""
    h1d, h1v = blocks["SEAS-3/H1/base"]["development"], blocks["SEAS-3/H1/base"]["validation"]
    pl = blocks["SEAS-3/B/placebo-3m"]["development"]
    k1 = h1d["mean_net_bp"] > 0 and h1d["nw_t_net"] >= 1.5
    k2 = h1v["mean_net_bp"] > 0
    stress = h1d["stress_tick_v1"]["mean_net_bp"]
    k3 = stress > 0
    k4 = pl["mean_net_bp"] < h1d["mean_net_bp"]
    verdict = "reject" if not (k1 and k2) else ("research-pass" if (k3 and k4) else "watch")
    return {
        "1_development": {
            "rule": "mean net > 0 and NW t >= 1.5",
            "mean_net_bp": h1d["mean_net_bp"],
            "nw_t": h1d["nw_t_net"],
            "pass": bool(k1),
        },
        "2_validation": {
            "rule": "mean net > 0",
            "mean_net_bp": h1v["mean_net_bp"],
            "pass": bool(k2),
        },
        "3_stress": {
            "rule": "development mean net under tick-v1 > 0 (applies if 1-2 pass)",
            "mean_net_bp": stress,
            "pass": bool(k3),
            "applies": bool(k1 and k2),
        },
        "4_placebo": {
            "rule": "placebo (c) development mean net < H1's (applies if 1-2 pass)",
            "placebo_mean_net_bp": pl["mean_net_bp"],
            "h1_mean_net_bp": h1d["mean_net_bp"],
            "pass": bool(k4),
            "applies": bool(k1 and k2),
        },
        "5_holdout": "not run (forward window 2026-12..2028-11; L2 only)",
        "round1_verdict": verdict,
    }


def main() -> None:
    """Run the study and write the deliverables."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    dc = desk_cost.load(seas3.study_dir() / "desk_cost.toml")
    bars: dict[str, pd.DataFrame] = {}
    rds: dict[str, RootData] = {}
    bases: dict[tuple[str, str], pd.DataFrame] = {}
    ticks = {r: tick_lookup(r) for r in DURATION}
    data_notes: dict[str, Any] = {}
    for root in DURATION:
        bars[root] = load_bars(root)
        rds[root] = build_root(bars[root], root)
        n_cons = check_front_consistency(bars[root], rds[root].front)
        g = rds[root].grid.merge(
            rds[root].marks,
            left_on=["session", "front_id", "front_symbol"],
            right_on=["session", "instrument_id", "symbol"],
        )
        data_notes[root] = {
            "sessions_in_rolls": len(rds[root].front),
            "sessions_in_G": len(rds[root].grid),
            "sessions_front_consistent": n_cons,
            "G_marks_fallback": int(g["fallback"].sum()),
            "roll_sessions_without_front_mark": sorted(
                str(s.date())
                for s in set(rds[root].front["session"]) - set(rds[root].grid["session"])
            ),
            "exclude_rows_applicable": [
                [str(a.date()), str(b.date())] for a, b in all_exclusion_dates(root)
            ],
        }
        cost = 2.0 * dc[root].order_cost_bp(DECISION_K)
        for rule in ("fourth_last", "last"):
            sch = schedule(rds[root].grid, rule)
            bases[root, rule] = price_holds(
                sch, rds[root], root=root, cost_bp=cost, ticks=ticks[root]
            )

    blocks: dict[str, dict[str, Any]] = {}
    holds_by_variant: dict[str, pd.DataFrame] = {}
    for v in VARIANTS:
        hv = variant_holds(bases[v.root, v.exit_rule], v)
        holds_by_variant[v.cid] = hv
        blocks[v.cid] = {w: window_block(hv[hv["window"] == w], per_year_of(v)) for w in WINDOWS}

    h1 = holds_by_variant["SEAS-3/H1/base"]
    al = holds_by_variant["SEAS-3/B/always-long"]
    ident = np.allclose(
        h1["gross_bp"], np.where(h1["position"] > 0, 1, -1) * al["gross_bp"], equal_nan=True
    )
    if not ident:
        msg = "H1 != (b) in autumn and -(b) in spring"
        raise RuntimeError(msg)
    if not ((h1["leg"] == "long") == h1["month"].map(lambda m: m.month in AUTUMN)).all():
        msg = "leg labels disagree with the calendar"
        raise RuntimeError(msg)

    sr_dev = []
    for v in VARIANTS:
        k = holds_by_variant[v.cid]
        kn = k[(k["window"] == "development") & (k["status"] == "kept")]["net_bp"].to_numpy()
        sr_dev.append(float(kn.mean() / kn.std(ddof=1)))
    h1_dev_net = h1[(h1["window"] == "development") & (h1["status"] == "kept")]["net_bp"].to_numpy()
    cand = [s for s, v in zip(sr_dev, VARIANTS, strict=True) if v.family != "benchmark"]
    dsr = {
        "all_9_trials": deflated_sharpe(h1_dev_net, len(VARIANTS), sr_dev),
        "6_candidates_h1_s1_s5": deflated_sharpe(h1_dev_net, len(cand), cand),
    }

    zn_cost = 2.0 * dc["ZN"].order_cost_bp(DECISION_K)
    oct14 = h1[
        (h1["window"] == "development")
        & (h1["status"] == "kept")
        & (h1["month"] != pd.Period("2014-10", "M"))
    ]
    results: dict[str, Any] = {
        "study": "SEAS-3",
        "run_id": RUN_ID,
        "researcher": "claude",
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_id": "tick-v1",
        "order_dv01_usd_k": DECISION_K,
        "units": "yield bp per unit of USD 3k DV01 per active month; USD per USD 3k DV01",
        "durations": DURATION,
        "H1": blocks["SEAS-3/H1/base"],
        "H1_sensitivity_drop_2014_10": {
            "n": len(oct14),
            "mean_net_bp": _r(oct14["net_bp"].mean()),
            "nw_t": _r(nw_t(oct14["net_bp"])),
        },
        "sensitivity_not_registered": gap_sensitivity(bars["ZN"], h1),
        "benchmarks": {
            "a_zero": 0.0,
            "b_always_long_same_months": blocks["SEAS-3/B/always-long"],
            "c_placebo_shift_3m": blocks["SEAS-3/B/placebo-3m"],
            "d_every_month_long": blocks["SEAS-3/B/every-month-long"],
        },
        "secondary": {v.cid: blocks[v.cid] for v in VARIANTS if v.family == "secondary"},
        "secondary_family_holm": secondary_family(blocks),
        "secondary_2_month_end_correlation": month_end_corr(
            rds["ZN"], bases["ZN", "last"], zn_cost, ticks["ZN"]
        ),
        "month_of_year_long_return_zn": {
            "exit_fourth_last": month_table(bases["ZN", "fourth_last"]),
            "exit_last": month_table(bases["ZN", "last"]),
        },
        "deflated_sharpe_h1_development": dsr,
        "kill_criteria": kill_criteria(blocks),
        "n_variants_evaluated": len(VARIANTS),
        "exclusions_h1": exclusion_table(h1),
        "exclusions_by_variant": {
            v.cid: exclusion_table(holds_by_variant[v.cid]) for v in VARIANTS
        },
        "h1_holds_entered_in_second_contract": int((h1["entry_role"] == "second").sum()),
        "data": data_notes,
    }
    results["causality"] = causality_checks(
        bars["ZN"], rds["ZN"], bases["ZN", "fourth_last"], zn_cost, ticks["ZN"]
    )
    if (
        not results["causality"]["all_prices_noised_rule_unchanged"]
        or results["causality"]["holds_changed"]
    ):
        msg = "causality self-check failed"
        raise RuntimeError(msg)

    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    write_holds(h1)
    write_trials(blocks, code)


if __name__ == "__main__":
    main()
