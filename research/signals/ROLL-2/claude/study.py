#!/usr/bin/env python3
"""ROLL-2 (H1) and RREV-1 (H2), round 1 (Claude): Treasury calendar-spread pressure at the roll.

Usage (from the worktree root, ``USTALPHA_DATA_DIR`` pointing at the ``roll2`` study extract)::

    .venv/bin/python research/signals/ROLL-2/claude/study.py

Implements ``research/signals/ROLL-2/README.md`` (pre-registration) and
``research/briefs/signal_roll2_study.md``. Reads only ``ustalpha.studies.roll2`` (holdout rows are
absent from the extract). Steps:

1. Calendar and roll pairs from ``roll2.rolls()`` checked against ``roll2.roll_schedule`` (FND by
   the CBOT rule); ticks checked by instrument id and symbol against ``roll2.instruments()``.
2. Per roll, a table of business days with the C1 marks of the listed spread and both outrights
   (``roll2.c1_marks``), the settlement spread SS = settle(front) - settle(next), open interest with
   publication times, and the mark M at level (a) listed C1 or (b) SS (definition 5).
3. Definition 3, the listed spread's price convention (front minus next), before any scoring.
4. Entry FND-10, exit FND-2 with the fallbacks of definition 7; H1 short spread, H2 =
   -sign(SS(FND-11) - SS(FND-16)); units, ``spread-v1`` cost, ``tick-v1`` two-leg stress, desk view
   at USD 3k DV01.
5. Statistics on the roll-date series (mean of ZN, ZB, UB per FND), development and validation
   separately; concentration; benchmarks (b)-(e); diagnostics; six secondary tests with Holm.
6. Kill criteria; causality self-checks by corruption; outputs (aggregates only, no prices).
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import roll2 as r

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
RUN_ID = "claude-r1-20261206"
COST_ID = "spread-v1"
PRIMARY = r.PRIMARY_ROOTS
CONTROLS = ("ZT", "ZF")
SECONDARY_ROOT = "TN"
WINDOWS = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
HALVES = {"2010-2014": (2010, 2014), "2015-2018": (2015, 2018)}
DESK_K = 3.0  # USD k DV01 per order: the only size reported
DESK_ORDERS = 4  # two orders per leg per round trip
MIN_EARLIER = 8  # earlier rolls needed by the expanding rules (benchmark e, S2, R1)
PRIOR_SD_BP = 0.29  # README section 4 prior for the roll-date series sd
SEED = 20261206
ENTRY_CLOCK = dt.time(15, 0)
OI_OFFSETS = tuple(range(-15, 2))
STEP_OFFSETS = tuple(range(-10, -2))  # step FND-k -> FND-(k-1), k = 10..3

type Row = dict[str, Any]


# --- statistics --------------------------------------------------------------------------------


def nw_lag(n: int) -> int:
    """Newey-West lag of the brief: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: Iterable[float], lag: int | None = None) -> float:
    """Newey-West (Bartlett) t of the mean of a series ordered in time; NaN under 3 values.

    ``lag`` defaults to the brief's rule ``nw_lag``; lag 0 is the iid t (population variance).
    """
    v = np.asarray(list(x), dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 3:
        return math.nan
    lag = min(nw_lag(n) if lag is None else lag, n - 1)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def p_one_sided(t: float, n: int) -> float:
    """One-sided p of a positive mean from a NW t, Student t with n - 1 degrees of freedom."""
    if not math.isfinite(t) or n < 2:
        return math.nan
    return float(stats.t.sf(t, df=n - 1))


def _f(x: float) -> float | None:
    """A finite float rounded for JSON, else None."""
    return round(float(x), 5) if x is not None and math.isfinite(float(x)) else None


def describe(x: pd.Series) -> Row:
    """Per contract-roll description: n, mean, median, sd, hit rate, USD at 3k DV01 per leg."""
    v = x.dropna().astype(float)
    if v.empty:
        return {"n": 0}
    return {
        "n": len(v),
        "mean_bp": _f(v.mean()),
        "median_bp": _f(v.median()),
        "sd_bp": _f(v.std(ddof=1)) if len(v) > 1 else None,
        "hit_rate": _f((v > 0).mean()),
        "mean_usd": _f(3000 * v.mean()),
    }


def roll_date_series(df: pd.DataFrame, col: str) -> pd.Series:
    """The inference series: mean of ``col`` over the roots trading on each FND, ordered by FND."""
    d = df[df[col].notna()]
    return d.groupby("fnd")[col].mean().sort_index()


def rd_describe(rd: pd.Series) -> Row:
    """Roll-date series statistics: mean, sd, NW t, one-sided p, annualised Sharpe (4 a year)."""
    n = len(rd)
    if n == 0:
        return {"n": 0}
    sd = float(rd.std(ddof=1)) if n > 1 else math.nan
    t = nw_t(rd)
    return {
        "n_dates": n,
        "mean_bp": _f(rd.mean()),
        "sd_bp": _f(sd),
        "nw_t": _f(t),
        "nw_lag": min(nw_lag(n), n - 1) if n > 2 else None,
        "p_one_sided": _f(p_one_sided(t, n)),
        "sharpe_annual": _f(rd.mean() / sd * 2) if sd > 0 else None,
        "mean_usd_per_date": _f(3000 * rd.mean()),
    }


def concentration(rd: pd.Series) -> Row:
    """Best and worst roll date, mean without each, leave-one-year-out t range, by year."""
    if len(rd) < 3:
        return {}
    years = np.array([d.year for d in rd.index])
    loyo = {int(y): nw_t(rd[years != y]) for y in np.unique(years)}
    best, worst = rd.idxmax(), rd.idxmin()
    by_year = {
        int(y): {"n": int((years == y).sum()), "mean_bp": _f(rd[years == y].mean())}
        for y in np.unique(years)
    }
    return {
        "best_date": str(best),
        "best_bp": _f(rd[best]),
        "mean_without_best_bp": _f(rd.drop(best).mean()),
        "worst_date": str(worst),
        "worst_bp": _f(rd[worst]),
        "mean_without_worst_bp": _f(rd.drop(worst).mean()),
        "loyo_t_min": _f(min(loyo.values())),
        "loyo_t_max": _f(max(loyo.values())),
        "loyo_t_min_year_dropped": min(loyo, key=lambda k: loyo[k]),
        "by_year": by_year,
    }


def holm(pvals: dict[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p-values (family-wise), monotone."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    running = 0.0
    for i, (k, p) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def deflated_sharpe(sr: float, sr_trials: list[float], x: pd.Series) -> float:
    """Bailey and Lopez de Prado deflated Sharpe probability of a per-period Sharpe ``sr``."""
    n_trials, t = len(sr_trials), len(x)
    if n_trials < 2 or t < 3:
        return math.nan
    g = 0.5772156649
    v = float(np.var(sr_trials, ddof=1))
    sr0 = math.sqrt(v) * (
        (1 - g) * stats.norm.ppf(1 - 1 / n_trials) + g * stats.norm.ppf(1 - 1 / (n_trials * math.e))
    )
    skew = float(stats.skew(x))
    kurt = float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - skew * sr + (kurt - 1) / 4 * sr**2, 1e-12))
    return float(stats.norm.cdf((sr - sr0) * math.sqrt(t - 1) / den))


# --- data --------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class RootData:
    """Everything one root's evaluation reads (one pair's rows are tagged by its ``fnd``)."""

    root: str
    rolls: pd.DataFrame
    bars: pd.DataFrame
    settle: pd.DataFrame


def window_of(fnd: dt.date) -> str:
    """Window by FND (README section 2); the extract holds nothing later than validation."""
    for name, (a, b) in WINDOWS.items():
        if a <= fnd <= b:
            return name
    msg = f"FND {fnd} outside development and validation"
    raise ValueError(msg)


def excluded_days(root: str) -> set[dt.date]:
    """Days without a level-(a) mark: quality rows with action ``exclude`` (definition 5)."""
    q = pd.read_csv(r.study_dir() / "quality.csv")
    q = q[
        (q["action"] == "exclude")
        & q["root"].isin(["*", root])
        & q["schema"].isin(["*", "ohlcv-1m"])
    ]
    out: set[dt.date] = set()
    for a, b in zip(q["date_from"], q["date_to"], strict=True):
        out |= {d.date() for d in pd.date_range(a, b, freq="D")}
    return out


def check_schedule(root: str, rolls: pd.DataFrame, inst: pd.DataFrame) -> Row:
    """Assert the extract's roll table equals the CBOT-rule schedule; check ticks by id+symbol."""
    sched = r.roll_schedule(root, WINDOWS["development"][0], WINDOWS["validation"][1])
    m = rolls.merge(sched, on=["root", "fnd"], how="left", suffixes=("", "_rule"))
    cols = ["front_symbol", "next_symbol", "spread_symbol", "prev_fnd", "fnd_m10", "fnd_m2"]
    for c in cols:
        if (m[c] != m[f"{c}_rule"]).any():
            msg = f"{root}: rolls() {c} differs from roll_schedule"
            raise AssertionError(msg)
    for leg in ("front", "next", "spread"):
        j = rolls.merge(
            inst,
            left_on=[f"{leg}_id", f"{leg}_symbol"],
            right_on=["instrument_id", "raw_symbol"],
            how="left",
        )
        if j["min_price_increment"].isna().any():
            msg = f"{root}: {leg} definitions missing"
            raise AssertionError(msg)
        if not np.allclose(j["min_price_increment"], j[f"{leg}_tick"]):
            msg = f"{root}: {leg} tick differs from the definition"
            raise AssertionError(msg)
        live = (pd.to_datetime(j["fnd_m10"]) >= j["first_seen"].dt.normalize()) & (
            pd.to_datetime(j["fnd_m10"]) <= j["last_seen"].dt.normalize()
        )
        if not live.all():
            msg = f"{root}: {leg} definition not live on FND-10"
            raise AssertionError(msg)
    n_rule = len(sched)
    return {"rolls_extract": len(rolls), "rolls_by_rule": n_rule, "schedule_match": True}


def load_root(root: str, inst: pd.DataFrame) -> tuple[RootData, Row]:
    """Load one root's rolls, bars (with New York minute) and settlements; check the schedule."""
    rolls = r.rolls()
    rolls = rolls[rolls["root"] == root].sort_values("fnd", ignore_index=True)
    check = check_schedule(root, rolls, inst)
    bars = r.bars_1m(root)
    bars = bars.assign(hm=bars["ts"].dt.tz_convert(NY).dt.strftime("%H:%M"))
    settle = r.settlements(root)
    return RootData(root=root, rolls=rolls, bars=bars, settle=settle), check


def business_days(a: dt.date, b: dt.date) -> list[dt.date]:
    """Business days a..b inclusive (definition 1)."""
    days = (a + dt.timedelta(days=i) for i in range((b - a).days + 1))
    return [d for d in days if r.is_business_day(d)]


def day_table(
    roll: pd.Series, bars: pd.DataFrame, settle: pd.DataFrame, excluded: set[dt.date], sign: float
) -> pd.DataFrame:
    """One roll pair's business days: C1 marks, settlements, SS, open interest and the mark M.

    ``sign`` is +1 when the listed spread is quoted front minus next, -1 otherwise (definition 3).
    All values on a row are known by the 15:00 mark of that session except the settlement and
    open-interest columns, which carry their own publication times.
    """
    days = business_days(roll["start_session"], roll["end_session"])
    tab = pd.DataFrame(index=pd.Index(days, name="session", dtype=object))
    ids = {"front": roll["front_id"], "next": roll["next_id"], "spread": roll["spread_id"]}
    for leg, iid in ids.items():
        got = set(bars.loc[bars["leg"] == leg, "instrument_id"].unique())
        got |= set(settle.loc[settle["leg"] == leg, "instrument_id"].unique())
        if got - {iid}:
            msg = f"{roll['root']} {roll['fnd']} {leg}: ids {got} differ from {iid}"
            raise AssertionError(msg)
    marks = r.c1_marks(bars) if len(bars) else pd.DataFrame(columns=["instrument_id"])
    for leg, iid in ids.items():
        m = marks[marks["instrument_id"] == iid].set_index("session_date")
        c1 = m["mark"].reindex(days) if len(m) else pd.Series(np.nan, index=days)
        c1 = c1.where(~c1.index.isin(excluded))
        tab[f"{leg}_c1"] = c1.to_numpy(dtype=float)
        tab[f"{leg}_c1_1459"] = (
            (m["mark_minute"].reindex(days) == "14:59").to_numpy(dtype=bool)
            if len(m)
            else np.zeros(len(days), dtype=bool)
        )
        s = settle[settle["instrument_id"] == iid].set_index("trade_date")
        for src, dst in (
            ("settle_px", "settle"),
            ("settle_at", "settle_at"),
            ("open_interest", "oi"),
            ("open_interest_at", "oi_at"),
        ):
            tab[f"{dst}_{leg}"] = s[src].reindex(days).to_numpy()
    tab["spread_c1"] = sign * tab["spread_c1"]
    tab["ss"] = tab["settle_front"] - tab["settle_next"]
    tab["ss_at"] = tab[["settle_at_front", "settle_at_next"]].max(axis=1, skipna=False)
    has_a = tab["spread_c1"].notna()
    tab["mark"] = tab["spread_c1"].where(has_a, tab["ss"])
    tab["level"] = np.where(has_a, "a", np.where(tab["ss"].notna(), "b", ""))
    return tab


def latest(
    tab: pd.DataFrame, col: str, upto: dt.date, after: dt.date | None = None
) -> dt.date | None:
    """Latest business day d <= ``upto`` (and > ``after``) whose ``col`` is not missing."""
    idx = tab.index
    ok = tab[col].notna().to_numpy() & np.array([d <= upto for d in idx])
    if after is not None:
        ok &= np.array([d > after for d in idx])
    hits = idx[ok]
    return hits[-1] if len(hits) else None


def ny_ts(day: dt.date, clock: dt.time = ENTRY_CLOCK) -> pd.Timestamp:
    """A New York wall-clock time on ``day`` as a UTC timestamp."""
    return pd.Timestamp(dt.datetime.combine(day, clock, tzinfo=NY)).tz_convert("UTC")


# --- definition 3: the listed spread's price convention ------------------------------------------


def convention_check(data: RootData, excluded: set[dt.date]) -> Row:
    """Median of (listed C1 - SS) on development sessions with a 14:59 spread bar (definition 3).

    Passes when the median lies within one outright (front) tick of zero. Also reports the median
    of |listed - SS| against |listed + SS| (the opposite convention) and the listed spread's own
    settlement against SS, so the check discriminates between the two conventions.
    """
    diffs, opp, own, ticks = [], [], [], []
    for _, roll in data.rolls.iterrows():
        if window_of(roll["fnd"]) != "development":
            continue
        b = data.bars[data.bars["fnd"] == roll["fnd"]]
        s = data.settle[data.settle["fnd"] == roll["fnd"]]
        tab = day_table(roll, b, s, excluded, 1.0)
        tab = tab[tab.index <= roll["fnd"]]
        ok = tab["spread_c1_1459"] & tab["spread_c1"].notna() & tab["ss"].notna()
        diffs.extend((tab.loc[ok, "spread_c1"] - tab.loc[ok, "ss"]).tolist())
        opp.extend((tab.loc[ok, "spread_c1"] + tab.loc[ok, "ss"]).tolist())
        own.extend((tab["settle_spread"] - tab["ss"]).dropna().tolist())
        ticks.extend([roll["front_tick"]] * int(ok.sum()))
    d, o = np.asarray(diffs), np.asarray(opp)
    tick = float(np.median(ticks)) if ticks else math.nan
    med = float(np.median(d)) if len(d) else math.nan
    return {
        "n_sessions": len(d),
        "median_listed_minus_ss_outright_ticks": _f(med / tick),
        "median_abs_listed_minus_ss_outright_ticks": _f(float(np.median(np.abs(d))) / tick),
        "median_abs_listed_plus_ss_outright_ticks": _f(float(np.median(np.abs(o))) / tick),
        "share_within_one_outright_tick": _f(float((np.abs(d) <= tick + 1e-12).mean())),
        "share_closer_to_front_minus_next": _f(float((np.abs(d) < np.abs(o)).mean())),
        "n_listed_settlements": len(own),
        "median_listed_settle_minus_ss_outright_ticks": (
            _f(float(np.median(own)) / tick) if own else None
        ),
        "passes": bool(abs(med) <= tick + 1e-12),
    }


# --- per-roll evaluation -----------------------------------------------------------------------


def _bp(points: float, pf: float, root: str) -> float:
    return float(r.points_to_bp(points, pf, root))


def _front_price(tab: pd.DataFrame, day: dt.date) -> float:
    """P_f(day): the front's C1 mark, else its settlement on ``day`` (definition 8)."""
    v = tab.loc[day, "front_c1"]
    return float(v) if pd.notna(v) else float(tab.loc[day, "settle_front"])


def _signal(
    tab: pd.DataFrame, fnd: dt.date, e: dt.date, back: int
) -> tuple[float, dt.date | None, dt.date | None, bool]:
    """SS(FND-11) - SS(FND-``back``) with the latest-earlier fallback, strictly before entry e.

    Returns (s, end day, start day, capped) where ``capped`` says the end day was moved before an
    entry that itself moved earlier than FND-10 (never the same print as the entry mark).
    """
    end_target = r.add_business_days(fnd, -11)
    start_target = r.add_business_days(fnd, -back)
    capped = end_target >= e
    if capped:
        end_target = r.add_business_days(e, -1)
        start_target = r.add_business_days(end_target, -(back - 11))
    d_end = latest(tab, "ss", end_target)
    d_start = latest(tab, "ss", start_target)
    if d_end is None or d_start is None:
        return math.nan, d_end, d_start, capped
    return float(tab.loc[d_end, "ss"] - tab.loc[d_start, "ss"]), d_end, d_start, capped


def _settle_window(tab: pd.DataFrame, root: str, last: dt.date, tick: float) -> Row:
    """Settlement-marked window ending ``last`` (L-10 -> L-2; signal L-11 minus L-16)."""
    e = latest(tab, "ss", r.add_business_days(last, -10))
    x = latest(tab, "ss", r.add_business_days(last, -2), after=e) if e else None
    if e is None or x is None:
        return {"long_bp": math.nan, "cost_bp": math.nan, "s": math.nan}
    pf = float(tab.loc[e, "settle_front"])
    d_end = latest(tab, "ss", min(r.add_business_days(last, -11), r.add_business_days(e, -1)))
    d_start = latest(tab, "ss", r.add_business_days(last, -16))
    s = (
        float(tab.loc[d_end, "ss"] - tab.loc[d_start, "ss"])
        if d_end is not None and d_start is not None
        else math.nan
    )
    return {
        "long_bp": _bp(tab.loc[x, "ss"] - tab.loc[e, "ss"], pf, root),
        "cost_bp": float(r.spread_v1_bp(tick, pf, root)),
        "s": s,
    }


def _months_before(fnd: dt.date) -> list[tuple[int, int]]:
    """The two calendar months before the roll month (benchmarks b and d)."""
    out = []
    for k in (2, 1):
        y, m0 = divmod(fnd.year * 12 + fnd.month - 1 - k, 12)
        out.append((y, m0 + 1))
    return out


def _s4(
    bars: pd.DataFrame, tab: pd.DataFrame, roll: pd.Series, sign: float, ex: set[dt.date]
) -> Row:
    """S4: short the listed spread from the 14:54 bar close to the 15:04 bar close on FND-3."""
    day = roll["fnd_m3"]
    if day in ex:
        return {"s4_status": "excluded day"}
    sp = bars[(bars["leg"] == "spread") & (bars["session_date"] == day)].set_index("hm")
    if "14:54" not in sp.index or "15:04" not in sp.index:
        return {"s4_status": "no 14:54 or 15:04 spread bar"}
    pf = _front_price(tab, day)
    move = sign * float(sp.loc["15:04", "close"] - sp.loc["14:54", "close"])
    return {
        "s4_status": "traded",
        "s4_gross_bp": -_bp(move, pf, roll["root"]),
        "s4_cost_bp": float(r.spread_v1_bp(roll["spread_tick"], pf, roll["root"])),
    }


def _liquidity(bars: pd.DataFrame, roll: pd.Series) -> Row:
    """Bar coverage of the three legs over sessions FND-10..FND-2, 14:00-14:59 New York."""
    days = set(business_days(roll["fnd_m10"], roll["fnd_m2"]))
    b = bars[bars["session_date"].isin(days) & (bars["hm"] <= "14:59")]
    out: Row = {"liq_sessions": len(days)}
    for leg in ("spread", "next", "front"):
        bl = b[b["leg"] == leg]
        per = bl.groupby("session_date").size().reindex(sorted(days), fill_value=0)
        out[f"liq_{leg}_bars_median"] = float(per.median())
        out[f"liq_{leg}_1459_share"] = float(
            bl.loc[bl["hm"] == "14:59", "session_date"].nunique() / len(days)
        )
        out[f"liq_{leg}_volume"] = float(bl["volume"].sum())
    return out


def evaluate_roll(  # noqa: PLR0915 (one flat list of per-roll quantities)
    data: RootData, roll: pd.Series, tab: pd.DataFrame, bars: pd.DataFrame, *, sign: float,
    ex: set[dt.date],
) -> Row:  # fmt: skip
    """Every per-roll quantity of H1, H2, the benchmarks, the secondaries and the diagnostics."""
    root, fnd = data.root, roll["fnd"]
    row: Row = {
        "root": root,
        "fnd": fnd,
        "window": window_of(fnd),
        "front_symbol": roll["front_symbol"],
        "next_symbol": roll["next_symbol"],
        "spread_symbol": roll["spread_symbol"],
    }
    e = latest(tab, "mark", roll["fnd_m10"], after=roll["prev_fnd"])
    x = latest(tab, "mark", roll["fnd_m2"], after=e) if e is not None else None
    if e is None:
        return row | {"status": "no entry mark after the previous FND"}
    if x is None:
        return row | {"status": "no exit mark after the entry"}
    pf = _front_price(tab, e)
    tick = float(roll["spread_tick"])
    move = float(tab.loc[x, "mark"] - tab.loc[e, "mark"])
    long_bp = _bp(move, pf, root)
    cost = float(r.spread_v1_bp(tick, pf, root))
    stress = float(r.tick_v1_legs_bp(roll["front_tick"], roll["next_tick"], pf, root))
    entry_ts = ny_ts(e)
    row |= {
        "status": "traded",
        "entry_session": e,
        "exit_session": x,
        "entry_moved": e != roll["fnd_m10"],
        "exit_moved": x != roll["fnd_m2"],
        "entry_level": tab.loc[e, "level"],
        "exit_level": tab.loc[x, "level"],
        "long_bp": long_bp,
        "move_ticks": move / tick,
        "h1_gross_bp": -long_bp,
        "cost_bp": cost,
        "stress_cost_bp": stress,
        "h1_net_bp": -long_bp - cost,
    }
    # H2 signal (settlements strictly before the entry)
    s, d11, d16, capped = _signal(tab, fnd, e, 16)
    late = [d for d in (d11, d16) if d is not None and not tab.loc[d, "ss_at"] < entry_ts]
    p = -float(np.sign(s)) if math.isfinite(s) and s != 0 else math.nan
    row |= {
        "h2_s": s,
        "h2_signal_end": d11,
        "h2_signal_start": d16,
        "h2_signal_capped": capped,
        "h2_signal_published_after_entry": len(late),
        "h2_position": p,
        "h2_status": "traded" if math.isfinite(p) else ("s = 0" if s == 0 else "no signal"),
        "h2_gross_bp": p * long_bp,
        "h2_net_bp": p * long_bp - cost if math.isfinite(p) else math.nan,
    }
    s21, _, _, _ = _signal(tab, fnd, e, 21)
    row["r2_s"] = s21
    # settlement-marked H1 and H2 and the non-roll controls (benchmarks b and d)
    es = latest(tab, "ss", roll["fnd_m10"], after=roll["prev_fnd"])
    xs = latest(tab, "ss", roll["fnd_m2"], after=es) if es is not None else None
    if es is not None and xs is not None:
        pfs = float(tab.loc[es, "settle_front"])
        ls = _bp(tab.loc[xs, "ss"] - tab.loc[es, "ss"], pfs, root)
        cs = float(r.spread_v1_bp(tick, pfs, root))
        row |= {"settle_long_bp": ls, "settle_cost_bp": cs}
    for i, (y, m) in enumerate(_months_before(fnd), start=1):
        c = _settle_window(tab, root, r.last_business_day(y, m), tick)
        row |= {
            f"ctl{i}_long_bp": c["long_bp"],
            f"ctl{i}_cost_bp": c["cost_bp"],
            f"ctl{i}_s": c["s"],
        }
    # S1: FND-5 -> FND-2
    e5 = latest(tab, "mark", roll["fnd_m5"], after=roll["prev_fnd"])
    x5 = latest(tab, "mark", roll["fnd_m2"], after=e5) if e5 is not None else None
    if e5 is not None and x5 is not None:
        pf5 = _front_price(tab, e5)
        row |= {
            "s1_gross_bp": -_bp(tab.loc[x5, "mark"] - tab.loc[e5, "mark"], pf5, root),
            "s1_cost_bp": float(r.spread_v1_bp(tick, pf5, root)),
        }
    # S2: the front's open-interest share from values published before the 15:00 entry
    pub = (
        tab["oi_front"].notna()
        & tab["oi_next"].notna()
        & (tab["oi_at_front"] < entry_ts)
        & (tab["oi_at_next"] < entry_ts)
    )
    if pub.any():
        d_oi = tab.index[pub.to_numpy()][-1]
        row["oi_share_entry"] = float(
            tab.loc[d_oi, "oi_front"] / (tab.loc[d_oi, "oi_front"] + tab.loc[d_oi, "oi_next"])
        )
        row["oi_share_entry_date"] = d_oi
    row |= _s4(bars, tab, roll, sign, ex)
    # diagnostics: per-step moves (marks at the exact sessions, and settlement-only) and OI share
    for k in STEP_OFFSETS:
        d0, d1 = r.add_business_days(fnd, k), r.add_business_days(fnd, k + 1)
        for col, name in (("mark", "step"), ("ss", "sstep")):
            v0 = tab.loc[d0, col] if d0 in tab.index else math.nan
            v1 = tab.loc[d1, col] if d1 in tab.index else math.nan
            row[f"{name}{k}"] = (
                _bp(v1 - v0, pf, root) if pd.notna(v0) and pd.notna(v1) else math.nan
            )
    for k in OI_OFFSETS:
        d = r.add_business_days(fnd, k)
        if d in tab.index and pd.notna(tab.loc[d, "oi_front"]) and pd.notna(tab.loc[d, "oi_next"]):
            tot = tab.loc[d, "oi_front"] + tab.loc[d, "oi_next"]
            row[f"oi{k}"] = float(tab.loc[d, "oi_front"] / tot) if tot > 0 else math.nan
    # ZN outright yield change over the window (for the level-bet regression)
    fx = tab.loc[x, "front_c1"] if pd.notna(tab.loc[x, "front_c1"]) else tab.loc[x, "settle_front"]
    fe = tab.loc[e, "front_c1"] if pd.notna(tab.loc[e, "front_c1"]) else tab.loc[e, "settle_front"]
    row["front_yield_change_bp"] = -_bp(fx - fe, pf, root)
    row |= _liquidity(bars, roll)
    return row


def expanding_rules(df: pd.DataFrame) -> pd.DataFrame:
    """Benchmark (e) drift, S2 median and R1 sd_8 from earlier rolls of the same root only."""
    parts = []
    for _, g in df.sort_values("fnd").groupby("root", sort=False):
        g2 = g.copy()
        lb = g2["long_bp"]
        prior_n = lb.notna().cumsum().shift(1).fillna(0)
        drift = lb.expanding().mean().shift(1)
        g2["drift_bar_bp"] = drift.where(prior_n >= MIN_EARLIER)
        oi = g2["oi_share_entry"] if "oi_share_entry" in g2 else pd.Series(np.nan, index=g2.index)
        oi_n = oi.notna().cumsum().shift(1).fillna(0)
        g2["oi_median_prior"] = oi.expanding().median().shift(1).where(oi_n >= MIN_EARLIER)
        s = g2["h2_s"]
        s_n = s.notna().cumsum().shift(1).fillna(0)
        g2["sd8_prior"] = s.rolling(8, min_periods=8).std(ddof=1).shift(1).where(s_n >= MIN_EARLIER)
        parts.append(g2)
    out = pd.concat(parts).sort_values(["fnd", "root"], ignore_index=True)
    p = out["h2_position"]
    out["h2dn_gross_bp"] = p * (out["long_bp"] - out["drift_bar_bp"])
    out["h2dn_net_bp"] = out["h2dn_gross_bp"] - out["cost_bp"]
    sel = out["oi_share_entry"] > out["oi_median_prior"]
    out["s2_gross_bp"] = out["h1_gross_bp"].where(sel & out["oi_median_prior"].notna())
    out["s2_cost_bp"] = out["cost_bp"].where(out["s2_gross_bp"].notna())
    size = np.minimum(out["h2_s"].abs() / out["sd8_prior"], 2.0)
    out["r1_size"] = size.where(p.notna())
    out["r1_gross_bp"] = p * size * out["long_bp"]
    out["r1_cost_bp"] = size * out["cost_bp"]
    p2 = -np.sign(out["r2_s"]).where(out["r2_s"] != 0)
    out["r2_position"] = p2
    out["r2_gross_bp"] = p2 * out["long_bp"]
    # settlement-marked rules and their non-roll controls (benchmarks b and d)
    out["h1s_net_bp"] = -out["settle_long_bp"] - out["settle_cost_bp"]
    out["h2s_net_bp"] = p * out["settle_long_bp"] - out["settle_cost_bp"]
    for i in (1, 2):
        out[f"ctl{i}_b_net_bp"] = -out[f"ctl{i}_long_bp"] - out[f"ctl{i}_cost_bp"]
        pc = -np.sign(out[f"ctl{i}_s"]).where(out[f"ctl{i}_s"] != 0)
        out[f"ctl{i}_d_net_bp"] = pc * out[f"ctl{i}_long_bp"] - out[f"ctl{i}_cost_bp"]
    out["ctl_b_net_bp"] = out[["ctl1_b_net_bp", "ctl2_b_net_bp"]].mean(axis=1)
    out["ctl_d_net_bp"] = out[["ctl1_d_net_bp", "ctl2_d_net_bp"]].mean(axis=1)
    out["gate_b_bp"] = out["h1s_net_bp"] - out["ctl_b_net_bp"]
    out["gate_d_bp"] = out["h2s_net_bp"] - out["ctl_d_net_bp"]
    out["gate_b_strict_bp"] = out["h1s_net_bp"] - (
        -out[["ctl1_long_bp", "ctl2_long_bp"]].mean(axis=1)
    )
    return out


def evaluate_root(data: RootData, ex: set[dt.date], sign: float) -> pd.DataFrame:
    """Per-roll table of one root (every roll of the extract, traded or listed with a reason)."""
    bars_by = dict(tuple(data.bars.groupby("fnd")))
    settle_by = dict(tuple(data.settle.groupby("fnd")))
    empty_b, empty_s = data.bars.iloc[:0], data.settle.iloc[:0]
    rows = []
    for _, roll in data.rolls.iterrows():
        b = bars_by.get(roll["fnd"], empty_b)
        s = settle_by.get(roll["fnd"], empty_s)
        tab = day_table(roll, b, s, ex, sign)
        rows.append(evaluate_roll(data, roll, tab, b, sign=sign, ex=ex))
    return pd.DataFrame(rows)


# --- aggregation -------------------------------------------------------------------------------


def rule_summary(
    df: pd.DataFrame, gross: str, cost: str, roots: Iterable[str], *, stress: str | None = None,
    desk: dict[str, float] | None = None, halves: bool = False, extra: bool = True,
) -> Row:  # fmt: skip
    """Per contract-roll (by root, pooled) and roll-date statistics of one rule in one window."""
    d = df[df["root"].isin(list(roots)) & df[gross].notna()].copy()
    d["net"] = d[gross] - d[cost]
    out: Row = {
        "pooled": {
            "gross": describe(d[gross]),
            "cost": describe(d[cost]),
            "net": describe(d["net"]),
        },
        "by_root": {
            root: {"gross": describe(g[gross]), "net": describe(g["net"])}
            for root, g in d.groupby("root")
        },
    }
    rd = roll_date_series(d, "net")
    out["roll_date_net"] = rd_describe(rd)
    out["roll_date_gross"] = rd_describe(roll_date_series(d, gross))
    if extra:
        out["concentration"] = concentration(rd)
    if stress:
        d["stress_net"] = d[gross] - d[stress]
        out["stress_tick_v1_legs"] = {
            "net": describe(d["stress_net"]),
            "roll_date": rd_describe(roll_date_series(d, "stress_net")),
        }
    if desk:
        d["desk_net"] = d[gross] - d["root"].map(desk)
        out["desk_view_3k"] = {
            "net": describe(d["desk_net"]),
            "roll_date": rd_describe(roll_date_series(d, "desk_net")),
        }
    if halves:
        out["halves"] = {}
        for name, (y0, y1) in HALVES.items():
            h = d[[y0 <= f.year <= y1 for f in d["fnd"]]]
            out["halves"][name] = {
                "net": describe(h["net"]),
                "roll_date": rd_describe(roll_date_series(h, "net")),
            }
    return out


def ticks_summary(df: pd.DataFrame, roots: Iterable[str]) -> Row:
    """H1 gross in spread ticks (short spread = -move), by root and pooled."""
    d = df[df["root"].isin(list(roots)) & df["move_ticks"].notna()]
    return {
        "pooled_mean_ticks": _f(-d["move_ticks"].mean()),
        "by_root_mean_ticks": {k: _f(-g["move_ticks"].mean()) for k, g in d.groupby("root")},
    }


def level_shares(df: pd.DataFrame, roots: Iterable[str]) -> Row:
    """Share of entry and exit marks at each level, by root; moved entries and exits."""
    d = df[df["root"].isin(list(roots)) & (df["status"] == "traded")]
    out: Row = {}
    for root, g in d.groupby("root"):
        out[root] = {
            "entry_level_a": _f((g["entry_level"] == "a").mean()),
            "exit_level_a": _f((g["exit_level"] == "a").mean()),
            "both_level_a": _f(((g["entry_level"] == "a") & (g["exit_level"] == "a")).mean()),
            "entries_moved": int(g["entry_moved"].sum()),
            "exits_moved": int(g["exit_moved"].sum()),
        }
    return out


def roll_counts(df: pd.DataFrame) -> Row:
    """In-scope rolls = traded + listed (with reason) by window and root; asserts no silent drop."""
    out: Row = {}
    for (w, root), g in df.groupby(["window", "root"]):
        traded = int((g["status"] == "traded").sum())
        listed = g.loc[g["status"] != "traded", "status"].value_counts().to_dict()
        if traded + sum(listed.values()) != len(g):
            msg = f"{w} {root}: rolls dropped silently"
            raise AssertionError(msg)
        h2_listed = (
            g.loc[(g["status"] == "traded") & (g["h2_status"] != "traded"), "h2_status"]
            .value_counts()
            .to_dict()
        )
        out.setdefault(w, {})[root] = {
            "in_scope": len(g),
            "traded_h1": traded,
            "listed_h1": listed,
            "traded_h2": int((g["h2_status"] == "traded").sum()),
            "listed_h2": {**listed, **h2_listed},
        }
    return out


def gate_summary(df: pd.DataFrame, col: str, roots: Iterable[str]) -> Row:
    """Per contract-roll gate statistic averaged by roll date: mean, NW t."""
    d = df[df["root"].isin(list(roots)) & df[col].notna()]
    return {"per_roll": describe(d[col]), "roll_date": rd_describe(roll_date_series(d, col))}


def diagnostics(df: pd.DataFrame, roots: tuple[str, ...]) -> Row:
    """Per-step decomposition, open-interest migration, marks-only H1, level-bet regression."""
    out: Row = {}
    d = df[df["root"].isin(roots) & (df["status"] == "traded")]
    for w, g in d.groupby("window"):
        steps: Row = {}
        for k in STEP_OFFSETS:
            lab = f"FND{k}->FND{k + 1}"
            rd = roll_date_series(g, f"step{k}")
            rds = roll_date_series(g, f"sstep{k}")
            steps[lab] = {
                "listed_or_settle_marks_long_bp": _f(rd.mean()),
                "nw_t": _f(nw_t(rd)),
                "n_dates": len(rd),
                "settle_only_long_bp": _f(rds.mean()),
                "settle_only_nw_t": _f(nw_t(rds)),
                "by_root_long_bp": {
                    root: _f(gr[f"step{k}"].mean()) for root, gr in g.groupby("root")
                },
            }
        oi: Row = {}
        for k in OI_OFFSETS:
            if f"oi{k}" in g:
                oi[f"FND{k:+d}"] = {
                    root: _f(gr[f"oi{k}"].mean()) for root, gr in g.groupby("root")
                } | {"n": int(g[f"oi{k}"].notna().sum())}
        both_a = g[(g["entry_level"] == "a") & (g["exit_level"] == "a")]
        rd_h1 = roll_date_series(g, "h1_gross_bp")
        zn = g[g["root"] == "ZN"].set_index("fnd")["front_yield_change_bp"].reindex(rd_h1.index)
        ok = zn.notna()
        reg: Row = {}
        if ok.sum() > 5:
            x = sm.add_constant(zn[ok].to_numpy(dtype=float))
            fit = sm.OLS(rd_h1[ok].to_numpy(dtype=float), x).fit(
                cov_type="HAC", cov_kwds={"maxlags": nw_lag(int(ok.sum()))}
            )
            reg = {
                "beta_bp_per_bp": _f(fit.params[1]),
                "beta_nw_t": _f(fit.tvalues[1]),
                "alpha_bp": _f(fit.params[0]),
                "alpha_nw_t": _f(fit.tvalues[0]),
                "r2": _f(fit.rsquared),
                "n_dates": int(ok.sum()),
            }
        out[str(w)] = {
            "per_step": steps,
            "oi_front_share_by_offset": oi,
            "h1_all_level_a": rule_summary(both_a, "h1_gross_bp", "cost_bp", roots, extra=False),
            "h2_all_level_a": rule_summary(both_a, "h2_gross_bp", "cost_bp", roots, extra=False),
            "h1_settlement_marks_only": rule_summary(
                g.assign(_g=-g["settle_long_bp"]), "_g", "settle_cost_bp", roots, extra=False
            ),
            "h1_gross_on_zn_yield_change": reg,
        }
    return out


def liquidity_summary(df: pd.DataFrame) -> Row:
    """Median bar counts and 14:59 coverage FND-10..FND-2; spread volume relative to next leg."""
    out: Row = {}
    d = df[df["status"] == "traded"]
    for (w, root), g in d.groupby(["window", "root"]):
        ratio = g["liq_spread_volume"] / g["liq_next_volume"].replace(0, np.nan)
        out.setdefault(str(w), {})[root] = {
            "spread_bars_14_median": _f(g["liq_spread_bars_median"].median()),
            "spread_1459_share": _f(g["liq_spread_1459_share"].mean()),
            "next_1459_share": _f(g["liq_next_1459_share"].mean()),
            "front_1459_share": _f(g["liq_front_1459_share"].mean()),
            "spread_to_next_volume_ratio_median": _f(ratio.median()),
        }
    return out


# --- causality self-checks ---------------------------------------------------------------------

KEY_COLS = (
    "status", "entry_session", "exit_session", "entry_level", "exit_level", "h2_s",
    "h2_position", "h1_gross_bp", "h2_gross_bp", "s1_gross_bp", "s4_gross_bp",
    "oi_share_entry", "r2_s",
)  # fmt: skip


def _same(a: pd.DataFrame, b: pd.DataFrame, cols: Iterable[str]) -> bool:
    for c in cols:
        if c not in a:
            continue
        x, y = a[c], b[c]
        if x.dtype.kind == "f":
            if not np.allclose(x.to_numpy(float), y.to_numpy(float), equal_nan=True):
                return False
        elif not x.fillna("~").astype(str).equals(y.fillna("~").astype(str)):
            return False
    return True


def corrupt(
    data: RootData, base: pd.DataFrame, rng: np.random.Generator, *,
    bars_after: Callable[[pd.Series], pd.Timestamp] | None,
    settle_from: Callable[[pd.Series], dt.date] | None,
    oi_after_entry: bool = False,
) -> RootData:  # fmt: skip
    """Copy of ``data`` with prices, settlements or open interest replaced by noise, per pair."""
    traded = base.set_index("fnd")
    bars, settle = data.bars.copy(), data.settle.copy()
    for _, roll in data.rolls.iterrows():
        fnd = roll["fnd"]
        if fnd not in traded.index or traded.loc[fnd, "status"] != "traded":
            continue
        rec = traded.loc[fnd]
        mb = bars["fnd"] == fnd
        ms = settle["fnd"] == fnd
        if bars_after is not None:
            m = mb & (bars["ts"] >= bars_after(rec))
            for c in ("open", "high", "low", "close"):
                bars.loc[m, c] = rng.normal(100, 30, int(m.sum()))
        if settle_from is not None:
            m = ms & (settle["trade_date"] >= settle_from(rec))
            settle.loc[m, "settle_px"] = rng.normal(100, 30, int(m.sum()))
            settle.loc[m, "open_interest"] = rng.uniform(0, 1e6, int(m.sum()))
        if oi_after_entry:
            m = ms & (settle["open_interest_at"] >= ny_ts(rec["entry_session"]))
            settle.loc[m, "open_interest"] = rng.uniform(0, 1e6, int(m.sum()))
    return RootData(root=data.root, rolls=data.rolls, bars=bars, settle=settle)


def causality_checks(data: RootData, base: pd.DataFrame, ex: set[dt.date], sign: float) -> Row:
    """Corrupt the future and show positions, entries, signals and the roll set are unchanged."""
    rng = np.random.default_rng(SEED)
    out: Row = {}
    c1 = corrupt(
        data, base, rng,
        bars_after=lambda rec: ny_ts(rec["exit_session"], dt.time(15, 0)),
        settle_from=lambda rec: rec["exit_session"] + dt.timedelta(days=1),
    )  # fmt: skip
    t1 = evaluate_root(c1, ex, sign)
    out["after_exit_prices_and_settlements"] = _same(base, t1, KEY_COLS)
    c2 = corrupt(
        data, base, rng, bars_after=None,
        settle_from=lambda rec: r.add_business_days(rec.name, -10),
    )  # fmt: skip
    t2 = evaluate_root(c2, ex, sign)
    out["settlements_from_fnd_m10_h2_signal"] = _same(base, t2, ("h2_s", "h2_position", "r2_s"))
    c3 = corrupt(data, base, rng, bars_after=None, settle_from=None, oi_after_entry=True)
    t3 = evaluate_root(c3, ex, sign)
    out["oi_published_at_or_after_entry_s2"] = _same(base, t3, ("oi_share_entry",))
    return out


# --- main --------------------------------------------------------------------------------------


def secondary_tests(dev: pd.DataFrame, tn_dev: pd.DataFrame) -> Row:
    """The six-test family on development (Holm, one-sided, within each hypothesis)."""
    specs = {
        "H1": {
            "ROLL-2/S1/peak": (dev, "s1_gross_bp", "s1_cost_bp", PRIMARY),
            "ROLL-2/S2/oi-dose": (dev, "s2_gross_bp", "s2_cost_bp", PRIMARY),
            "ROLL-2/S3/tn": (tn_dev, "h1_gross_bp", "cost_bp", (SECONDARY_ROOT,)),
            "ROLL-2/S4/index-minute": (dev, "s4_gross_bp", "s4_cost_bp", PRIMARY),
        },
        "H2": {
            "RREV-1/R1/sized": (dev, "r1_gross_bp", "r1_cost_bp", PRIMARY),
            "RREV-1/R2/signal10": (dev, "r2_gross_bp", "cost_bp", PRIMARY),
        },
    }
    out: Row = {}
    for hyp, fam in specs.items():
        res, pv = {}, {}
        for name, (d, g, c, roots) in fam.items():
            s = rule_summary(d, g, c, roots, extra=True)
            res[name] = s
            pv[name] = s["roll_date_net"].get("p_one_sided") or 1.0
        adj = holm(pv)
        for name in fam:
            res[name]["holm_p"] = _f(adj[name])
        out[hyp] = res
    return out


def kill_h(
    hyp: str, dev: Row, val: Row, gate: Row, sign_by_root: Row, *, third: Row | None = None
) -> Row:
    """Kill criteria 1-6 of one hypothesis (README section 7) and the L1 verdict."""
    pooled = dev["pooled"]["net"]["mean_bp"]
    t = dev["roll_date_net"]["nw_t"]
    k: Row = {}
    k["1_development"] = {
        "mean_net_bp": pooled,
        "roll_date_nw_t": t,
        "reject": bool(pooled is None or pooled <= 0 or t is None or t < 1.5),
    }
    later = dev["halves"]["2015-2018"]["net"]["mean_bp"]
    k["2_later_half_2015_2018"] = {
        "mean_net_bp": later,
        "reject": bool(later is None or later <= 0),
    }
    if hyp == "H1":
        gm = gate["roll_date"]["mean_bp"]
        k["3_benchmark_b_non_roll"] = {
            "mean_bp": gm,
            "nw_t": gate["roll_date"]["nw_t"],
            "reject": bool(gm is None or gm <= 0),
        }
        zn, zbub = sign_by_root["ZN"], sign_by_root["ZB+UB"]
        k["4_sign_zn_vs_zb_ub"] = {
            "zn_mean_gross_bp": zn,
            "zb_ub_mean_gross_bp": zbub,
            "reject": bool(np.sign(zn) * np.sign(zbub) < 0),
        }
    else:
        assert third is not None
        dn = third["roll_date"]["mean_bp"]
        k["3_drift_neutral_e"] = {
            "mean_net_bp": dn,
            "mean_gross_bp": third["gross_mean_bp"],
            "nw_t": third["roll_date"]["nw_t"],
            "reject": bool(dn is None or dn <= 0),
        }
        gm = gate["roll_date"]["mean_bp"]
        k["4_benchmark_d_non_roll"] = {
            "mean_bp": gm,
            "nw_t": gate["roll_date"]["nw_t"],
            "reject": bool(gm is None or gm <= 0),
        }
    vm = val["pooled"]["net"]["mean_bp"]
    k["5_validation"] = {
        "mean_net_bp": vm,
        "roll_date_nw_t": val["roll_date_net"]["nw_t"],
        "reject": bool(vm is None or vm <= 0),
    }
    sm_ = dev["stress_tick_v1_legs"]["net"]["mean_bp"]
    hard = any(v["reject"] for v in k.values())
    k["6_stress_tick_v1_legs"] = {
        "dev_mean_net_bp": sm_,
        "caps_at_watch": bool(not hard and (sm_ is None or sm_ <= 0)),
    }
    verdict = (
        "reject"
        if hard
        else ("watch" if k["6_stress_tick_v1_legs"]["caps_at_watch"] else "research-pass")
    )
    k["7_holdout"] = "not run at L1"
    k["verdict"] = verdict
    return k


def trial_rows(
    cid: str, sample: str, s: Row, code: str, *, note: str = "", status: str = "ok"
) -> list[Row]:
    """Three trial records (net, gross, NW t) of one variant and window."""
    rd = s.get("roll_date_net", {})
    vals = {
        "net_bp_per_roll": s["pooled"]["net"].get("mean_bp"),
        "gross_bp_per_roll": s["pooled"]["gross"].get("mean_bp"),
        "nw_t": rd.get("nw_t"),
    }
    return [
        {
            "candidate_id": cid,
            "run_id": RUN_ID,
            "sample": sample,
            "metric": m,
            "value": v,
            "unit": "t" if m == "nw_t" else "bp",
            "n_obs": rd.get("n_dates") if m == "nw_t" else s["pooled"]["net"].get("n"),
            "cost_id": COST_ID,
            "code": code,
            "status": status,
            "note": note,
        }
        for m, v in vals.items()
    ]


def main() -> None:  # noqa: PLR0912, PLR0915 (one linear script of reported sections)
    """Run the study and write results.json, rolls.csv and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    inst = r.instruments()
    desk_tab = desk_cost.load(r.study_dir() / "desk_cost.toml")
    desk = {root: DESK_ORDERS * desk_tab[root].order_cost_bp(DESK_K) for root in r.ROOTS}
    frames, checks, conv, causal, ex_all = [], {}, {}, {}, {}
    for root in r.ROOTS:
        data, checks[root] = load_root(root, inst)
        ex = excluded_days(root)
        ex_all[root] = sorted(str(d) for d in ex)
        conv[root] = convention_check(data, ex)
        sign = 1.0 if conv[root]["passes"] else -1.0
        conv[root]["marks_negated"] = sign < 0
        base = evaluate_root(data, ex, sign)
        if root in PRIMARY:
            causal[root] = causality_checks(data, base, ex, sign)
        frames.append(base)
        print(f"{root}: {len(base)} rolls")
    allr = expanding_rules(pd.concat(frames, ignore_index=True))
    res: Row = {
        "study": "ROLL-2 (H1) and RREV-1 (H2)",
        "researcher": "claude",
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_id": "tick-v1 on both outright legs",
        "desk_view": "desk-v1, four orders at USD 3k DV01 per roll (never a gate)",
        "units": "bp of yield of the front leg per unit (USD 3k DV01 per leg); USD = 3000 x bp",
        "schedule_check": checks,
        "quality_exclusions_level_a": ex_all,
        "price_convention_check": conv,
        "roll_counts": roll_counts(allr),
        "mark_levels": {},
        "spread_ticks_h1": {},
        "H1": {},
        "H2": {},
        "benchmarks": {},
    }
    by_w = {w: allr[allr["window"] == w] for w in WINDOWS}
    for w, d in by_w.items():
        dev = w == "development"
        res["mark_levels"][w] = level_shares(d, PRIMARY)
        res["spread_ticks_h1"][w] = ticks_summary(d, PRIMARY)
        res["H1"][w] = rule_summary(
            d, "h1_gross_bp", "cost_bp", PRIMARY, stress="stress_cost_bp", desk=desk, halves=dev
        )
        res["H2"][w] = rule_summary(
            d, "h2_gross_bp", "cost_bp", PRIMARY, stress="stress_cost_bp", desk=desk, halves=dev
        )
        dn = d[d["h2dn_gross_bp"].notna() & d["root"].isin(PRIMARY)]
        res["benchmarks"][w] = {
            "b_non_roll_gate_h1": gate_summary(d, "gate_b_bp", PRIMARY),
            "b_non_roll_gate_h1_strict_controls_gross": gate_summary(
                d, "gate_b_strict_bp", PRIMARY
            ),
            "b_h1_settle_net": gate_summary(d, "h1s_net_bp", PRIMARY),
            "b_non_roll_controls_net": gate_summary(d, "ctl_b_net_bp", PRIMARY),
            "d_non_roll_gate_h2": gate_summary(d, "gate_d_bp", PRIMARY),
            "d_h2_settle_net": gate_summary(d, "h2s_net_bp", PRIMARY),
            "d_non_roll_controls_net": gate_summary(d, "ctl_d_net_bp", PRIMARY),
            "e_drift_neutral_h2": {
                "gross_mean_bp": _f(dn["h2dn_gross_bp"].mean()),
                "per_roll_net": describe(dn["h2dn_net_bp"]),
                "roll_date": rd_describe(roll_date_series(dn, "h2dn_net_bp")),
                "roll_date_gross": rd_describe(roll_date_series(dn, "h2dn_gross_bp")),
            },
            "c_controls": {
                root: {
                    "H1": rule_summary(d, "h1_gross_bp", "cost_bp", (root,), extra=False),
                    "H2": rule_summary(d, "h2_gross_bp", "cost_bp", (root,), extra=False),
                }
                for root in CONTROLS
            },
            "TN_reported": {
                "H1": rule_summary(d, "h1_gross_bp", "cost_bp", ("TN",), extra=False),
                "H2": rule_summary(d, "h2_gross_bp", "cost_bp", ("TN",), extra=False),
            },
        }
    res["diagnostics"] = diagnostics(allr, PRIMARY)
    res["diagnostics"]["liquidity"] = liquidity_summary(allr)
    feb_may = allr[
        allr["fnd"].isin([dt.date(2020, 2, 28), dt.date(2020, 5, 29)]) & allr["root"].isin(PRIMARY)
    ]
    res["diagnostics"]["rolls_2020_feb_may"] = {
        f"{row.root} {row.fnd}": {
            "h1_net_bp": _f(row.h1_net_bp),
            "h2_position": _f(row.h2_position),
            "h2_net_bp": _f(row.h2_net_bp),
            "entry_level": row.entry_level,
            "exit_level": row.exit_level,
        }
        for row in feb_may.itertuples()
    }
    res["diagnostics"]["h2_signal_published_after_entry"] = int(
        allr["h2_signal_published_after_entry"].fillna(0).sum()
    )
    res["diagnostics"]["h2_signal_capped"] = int(allr["h2_signal_capped"].fillna(False).sum())
    res["causality_checks"] = causal
    dev = by_w["development"]
    res["secondary"] = secondary_tests(dev, dev)
    # sign agreement (kill 4) and kill criteria
    g = dev[dev["root"].isin(PRIMARY) & dev["h1_gross_bp"].notna()]
    sign_by_root = {
        "ZN": _f(g.loc[g["root"] == "ZN", "h1_gross_bp"].mean()),
        "ZB+UB": _f(g.loc[g["root"].isin(["ZB", "UB"]), "h1_gross_bp"].mean()),
    }
    b_dev = res["benchmarks"]["development"]
    res["kill_criteria"] = {
        "H1": kill_h("H1", res["H1"]["development"], res["H1"]["validation"],
                     b_dev["b_non_roll_gate_h1"], sign_by_root),
        "H2": kill_h("H2", res["H2"]["development"], res["H2"]["validation"],
                     b_dev["d_non_roll_gate_h2"], sign_by_root, third=b_dev["e_drift_neutral_h2"]),
    }  # fmt: skip
    h2g = dev[dev["root"].isin(PRIMARY) & dev["h2_gross_bp"].notna()]
    res["kill_criteria"]["H2"]["sign_zn_vs_zb_ub_reported"] = {
        "ZN": _f(h2g.loc[h2g["root"] == "ZN", "h2_gross_bp"].mean()),
        "ZB+UB": _f(h2g.loc[h2g["root"].isin(["ZB", "UB"]), "h2_gross_bp"].mean()),
    }
    # power: realised sd of the roll-date series against the 0.29 bp prior
    power: Row = {"prior_sd_bp": PRIOR_SD_BP}
    for hyp, col in (("H1", "h1_net_bp"), ("H2", "h2_net_bp")):
        for w, d in by_w.items():
            rd = roll_date_series(d[d["root"].isin(PRIMARY)], col)
            sd = float(rd.std(ddof=1))
            n = len(rd)
            power[f"{hyp}_{w}"] = {
                "realised_sd_bp": _f(sd),
                "ratio_to_prior": _f(sd / PRIOR_SD_BP),
                "n_dates": n,
                "mde_t1p5_bp": _f(1.5 * sd / math.sqrt(n)),
                "mde_80pct_power_bp": _f((1.5 + 0.84) * sd / math.sqrt(n)),
            }
    lv = dev[dev["root"].isin(PRIMARY)]
    corr = lv.pivot_table(index="fnd", columns="root", values="long_bp").corr()
    power["cross_root_corr_long_move_dev"] = {
        f"{a}-{b}": _f(corr.loc[a, b]) for a, b in (("ZN", "ZB"), ("ZN", "UB"), ("ZB", "UB"))
    }
    power["per_root_sd_long_move_dev_bp"] = {
        k: _f(gr["long_bp"].std(ddof=1)) for k, gr in lv.groupby("root")
    }
    res["power"] = power
    # deflated Sharpe (development roll-date series): five rules for ROLL-2, three for RREV-1
    dsr: Row = {}
    for hyp, base_col, fam in (
        ("H1", ("h1_gross_bp", "cost_bp", PRIMARY), res["secondary"]["H1"]),
        ("H2", ("h2_gross_bp", "cost_bp", PRIMARY), res["secondary"]["H2"]),
    ):
        b = rule_summary(dev, *base_col)["roll_date_net"]
        srs = [b["mean_bp"] / b["sd_bp"]] + [
            v["roll_date_net"]["mean_bp"] / v["roll_date_net"]["sd_bp"] for v in fam.values()
        ]
        dd = dev[dev["root"].isin(PRIMARY) & dev[base_col[0]].notna()]
        rd = roll_date_series(dd.assign(n=dd[base_col[0]] - dd[base_col[1]]), "n")
        dsr[hyp] = {"n_rules": len(srs), "sharpe_per_roll_date": _f(srs[0]),
                    "deflated_sharpe_prob": _f(deflated_sharpe(srs[0], srs, rd))}  # fmt: skip
    res["deflated_sharpe"] = dsr
    # inference sensitivity of the headline t (same series; reported, never a decision)
    sens: Row = {}
    for hyp, col in (("H1", "h1_net_bp"), ("H2", "h2_net_bp")):
        for w, d in by_w.items():
            rd = roll_date_series(d[d["root"].isin(PRIMARY)], col)
            sens[f"{hyp}_{w}"] = {
                "iid_t": _f(float(stats.ttest_1samp(rd, 0.0).statistic)),
                **{f"nw_t_lag{k}": _f(nw_t(rd, k)) for k in (1, 2, 3, 4)},
                "mean_without_2011_02_28_bp": _f(
                    rd.drop(dt.date(2011, 2, 28), errors="ignore").mean()
                ),
            }
    res["inference_sensitivity"] = sens
    # trials
    trials: list[Row] = []
    for w in WINDOWS:
        trials += trial_rows("ROLL-2/H1/base", w, res["H1"][w], code)
        trials += trial_rows("RREV-1/H2/base", w, res["H2"][w], code)
        bw = res["benchmarks"][w]
        for cid, key in (("ROLL-2/B/non-roll", "b_non_roll_gate_h1"),
                         ("RREV-1/B/non-roll", "d_non_roll_gate_h2")):  # fmt: skip
            gs = bw[key]
            trials += trial_rows(
                cid, w,
                {"pooled": {"net": gs["per_roll"], "gross": gs["per_roll"]},
                 "roll_date_net": gs["roll_date"]},
                code, note="gate statistic: settlement-marked rule net minus mean of its two "
                "non-roll controls' net (cost nearly cancels; gross = net here)",
            )  # fmt: skip
        e = bw["e_drift_neutral_h2"]
        trials += trial_rows(
            "RREV-1/B/drift-neutral", w,
            {"pooled": {"net": e["per_roll_net"], "gross": {"mean_bp": e["gross_mean_bp"]}},
             "roll_date_net": e["roll_date"]},
            code, note="g2_dn = p (long move - expanding mean of earlier rolls), net of spread-v1",
        )  # fmt: skip
        for root in CONTROLS:
            for hyp, cid in (("H1", "ROLL-2"), ("H2", "RREV-1")):
                trials += trial_rows(
                    f"{cid}/B/{root.lower()}", w, bw["c_controls"][root][hyp], code,
                    note="control root, reported only",
                )  # fmt: skip
    for name in ("2015-2018",):
        for hyp, cid in (("H1", "ROLL-2/H1/base"), ("H2", "RREV-1/H2/base")):
            h = res[hyp]["development"]["halves"][name]
            trials += trial_rows(
                cid, f"development_{name}",
                {"pooled": {"net": h["net"], "gross": {"mean_bp": None}},
                 "roll_date_net": h["roll_date"]},
                code, note="kill 2 gate half",
            )  # fmt: skip
    for fam in res["secondary"].values():
        for cid, s in fam.items():
            trials += trial_rows(cid, "development", s, code, note=f"Holm p {s['holm_p']}")
    res["n_variants_evaluated"] = len({t["candidate_id"] for t in trials})
    res["n_tests_counted"] = {"primary": 2, "secondary_family": 6}
    (HERE / "trials.jsonl").write_text("".join(json.dumps(t) + "\n" for t in trials))
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    write_rolls_csv(allr)


def write_rolls_csv(allr: pd.DataFrame) -> None:
    """One row per root and roll: dates, symbols, levels, positions and derived bp (no prices)."""
    role = {
        **dict.fromkeys(PRIMARY, "primary"),
        "TN": "secondary S3",
        "ZT": "control",
        "ZF": "control",
    }
    out = allr.assign(role=allr["root"].map(role))
    out["h2_signal_sign"] = np.sign(out["h2_s"])
    cols = [
        "root", "role", "fnd", "window", "front_symbol", "next_symbol", "spread_symbol", "status",
        "entry_session", "exit_session", "entry_level", "exit_level", "h2_signal_sign",
        "h2_position", "h2_status", "h1_gross_bp", "cost_bp", "h1_net_bp", "h2_gross_bp",
        "h2_net_bp",
    ]  # fmt: skip
    out = out[cols].sort_values(["root", "fnd"])
    for c in ("h1_gross_bp", "cost_bp", "h1_net_bp", "h2_gross_bp", "h2_net_bp"):
        out[c] = out[c].round(4)
    out.to_csv(HERE / "rolls.csv", index=False)


if __name__ == "__main__":
    main()
