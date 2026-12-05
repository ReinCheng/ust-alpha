#!/usr/bin/env python3
"""PRE-1 study (Claude, round 1): the ZN drift before 10:00 ET releases, per the pre-registration.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<pre1 extract> .venv/bin/python research/signals/PRE-1/claude/study.py

Reads only ``ustalpha.studies.pre1`` (nothing dated 2023 or later exists in the extract). Steps
(``research/signals/PRE-1/README.md`` section numbers):

1. Events (1.1): calendar rows with ``rule_status == "rule"`` (one per day); January ISM rows and
   rows before the first data session are listed as exclusions.
2. Contract (1.2): the ZN (ZF for S5) front of the session = ``is_front`` of the CARRY-1 1-minute
   bar starting 09:30 New York (the panel chooses the front by the previous session's volume).
   Every price below comes from that contract's 1-second bars; nothing spans two contracts.
3. Prices (1.3): P(09:30), P(09:45), P(09:58) = close of the last 1-second bar starting at or
   before 09:29:59, 09:44:59, 09:57:59 (at most 5 minutes back); entry = open of the first bar
   starting in 09:58:00..09:59:00; exit = close of the last bar starting at or before 10:04:59
   (S1: 10:29:59). ES (S2): the front is the outright with the most 09:25-10:35 volume that day
   (brief), marks are 1-minute closes of the last bar starting at or before 09:29 and 09:57.
4. Signal (1.4-1.5): r_pre in price bp; sigma = median |r_pre| of the previous 24 events with a
   defined r_pre (strictly earlier dates; the first 24 are burn-in); z = clip(r_pre / sigma, -2, 2);
   w = z / 2 units of USD 3k DV01.
5. Returns and costs (1.6-1.7): gross = w * r_post / D (yield bp per unit, D = 6.3 ZN, 4.1 ZF);
   desk cost (``desk-v1``) = c * |w| on entry + 4 c * |w| on exit (S1: 1 c on exit), c the desk cost
   per order at USD 3k DV01; stress (``tick-v1``) = |w| * (2 ticks + USD 2.50 per contract) per
   round trip, the second tick being the extra exit tick.
6. Statistics (section 3), the non-release benchmark, the 2014 diagnostic, the 6-test secondary
   family (Holm, one-sided), deflated Sharpe, kill criteria (section 7) and a causality check that
   corrupts every bar starting at or after 09:58:00 New York and confirms signals and positions
   are unchanged. Writes ``results.json`` and ``trials.jsonl`` next to this file; never writes the
   desk-cost parameters, a result at another order size or a raw price.
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import pre1

HERE: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-r1-20261204"
DURATION: Final = {"ZN": 6.3, "ZF": 4.1}  # pre-registered fixed duration proxies
FACE_USD: Final = 100_000.0  # ZN and ZF face value
SIZE_K: Final = 3.0  # USD k DV01 per order: the only size whose desk results are written
USD_PER_BP: Final = 1000.0 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
LOOKBACK: Final = 24  # events in the sigma median
Z_CAP: Final = 2.0
EXIT_MULT_EVENT: Final = 4.0  # exit cost multiple at event time (PROCESS.md section 3)
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
HALVES: Final = {
    "dev_2010_06_2014_03": (dt.date(2010, 6, 7), dt.date(2014, 3, 31)),
    "dev_2014_04_2018_12": (dt.date(2014, 4, 1), dt.date(2018, 12, 31)),
}
ISM: Final = frozenset({"ism_mfg", "ism_svc"})


def sec(h: int, m: int, s: int = 0) -> int:
    """Seconds after New York midnight."""
    return 3600 * h + 60 * m + s


T0925, T0930, T0940, T0945 = sec(9, 25), sec(9, 30), sec(9, 40), sec(9, 45)
T0953, T0958, T0959, T1005, T1030 = sec(9, 53), sec(9, 58), sec(9, 59), sec(10, 5), sec(10, 30)


# ------------------------------------------------------------------------------------------ data
def ny_clock(ts_utc: pd.Series) -> tuple[pd.Series, pd.Series]:
    """New York date and seconds after midnight of naive-UTC bar starts (DST-aware)."""
    local = pd.to_datetime(ts_utc).dt.tz_localize("UTC").dt.tz_convert(NY)
    secs = local.dt.hour * 3600 + local.dt.minute * 60 + local.dt.second
    return local.dt.date, secs.astype("int64")


def fronts(root: str) -> pd.DataFrame:
    """Front contract per session (``is_front`` of the 09:30 1-minute bar), indexed by date.

    Columns ``iid``, ``symbol`` and ``from_0930`` (False when the session has no 09:30 front bar
    and the session's ``is_front`` flag from another minute was used; the flag is per session).
    """
    t = pq.read_table(
        pre1.study_dir() / "bars_1m" / f"root={root}" / "part.parquet",
        columns=["ts", "session_date", "instrument_id", "symbol", "is_front"],
        filters=[("is_front", "==", True)],
    ).to_pandas()
    local = t["ts"].dt.tz_convert(NY)
    t = t.assign(
        day=pd.to_datetime(t["session_date"]).dt.date,
        at0930=(local.dt.hour == 9)
        & (local.dt.minute == 30)
        & (local.dt.date == t["session_date"]),
    )
    per = t.groupby("day").agg(iid=("instrument_id", "first"), n_ids=("instrument_id", "nunique"))
    if (per["n_ids"] > 1).any():
        msg = f"{root}: is_front names two contracts in one session"
        raise ValueError(msg)
    at = t[t["at0930"]].groupby("day")[["instrument_id", "symbol"]].first()
    sym = t.groupby("day")["symbol"].first()
    out = pd.DataFrame({"iid": per["iid"].astype("int64"), "symbol": sym})
    out["from_0930"] = out.index.isin(at.index)
    return out


def bars_front_1s(root: str, front: pd.DataFrame) -> pd.DataFrame:
    """The front contract's 1-second bars (``day``, ``sec``, ``open``, ``close``), sorted."""
    t = pq.read_table(
        pre1.study_dir() / "bars_1s" / f"root={root}" / "part.parquet",
        columns=["ts_event", "instrument_id", "open", "close"],
    ).to_pandas()
    day, secs = ny_clock(t["ts_event"])
    t = t.assign(day=day, sec=secs)
    key = pd.DataFrame({"day": front.index, "iid": front["iid"].to_numpy()})
    t = t.merge(key, left_on=["day", "instrument_id"], right_on=["day", "iid"], how="inner")
    t = t.sort_values(["day", "ts_event"], kind="stable")
    return t[["day", "sec", "open", "close"]].reset_index(drop=True)


def bars_es_front() -> tuple[pd.DataFrame, dict[str, int]]:
    """ES front (outright with the most 09:25-10:35 volume that day) 1-minute bars, sorted.

    Returns the bars (``day``, ``sec``, ``open``, ``close``) and a note on how often the volume
    up to 09:57 alone would have chosen another contract (the brief's choice uses later volume).
    """
    t = pre1.bars_es_1m()[["ts_event", "symbol", "volume", "open", "close"]]
    t = t[~t["symbol"].str.contains("-", regex=False)]
    day, secs = ny_clock(t["ts_event"])
    t = t.assign(day=day, sec=secs)
    vol = t.groupby(["day", "symbol"])["volume"].sum().reset_index()
    pick = vol.sort_values(["day", "volume"], ascending=[True, False]).drop_duplicates("day")
    early = t[t["sec"] < T0958].groupby(["day", "symbol"])["volume"].sum().reset_index()
    pick_early = early.sort_values(["day", "volume"], ascending=[True, False])
    pick_early = pick_early.drop_duplicates("day").set_index("day")["symbol"]
    both = pick.set_index("day")["symbol"].to_frame("full").join(pick_early.rename("early"))
    note = {
        "days": len(both),
        "days_pre_0958_volume_picks_other": int((both["full"] != both["early"]).sum()),
    }
    t = t.merge(pick[["day", "symbol"]], on=["day", "symbol"], how="inner")
    t = t.sort_values(["day", "ts_event"], kind="stable")
    return t[["day", "sec", "open", "close"]].reset_index(drop=True), note


# ----------------------------------------------------------------------------------------- marks
def last_in(b: pd.DataFrame, lo: int, hi: int, col: str) -> tuple[pd.Series, pd.Series]:
    """Per day: ``col`` and start second of the last bar starting in [lo, hi]."""
    g = b[(b["sec"] >= lo) & (b["sec"] <= hi)].groupby("day")
    return g[col].last(), g["sec"].last()


def first_in(b: pd.DataFrame, lo: int, hi: int, col: str) -> tuple[pd.Series, pd.Series]:
    """Per day: ``col`` and start second of the first bar starting in [lo, hi]."""
    g = b[(b["sec"] >= lo) & (b["sec"] <= hi)].groupby("day")
    return g[col].first(), g["sec"].first()


def marks_1s(b: pd.DataFrame) -> pd.DataFrame:
    """Section 1.3 prices per day from 1-second bars (internal; never written)."""
    out = pd.DataFrame(index=pd.Index(sorted(set(b["day"])), name="day"))
    for name, lo, hi in (
        ("p0930", T0925, T0930 - 1),
        ("p0945", T0940, T0945 - 1),
        ("p0958", T0953, T0958 - 1),
    ):
        v, s = last_in(b, lo, hi, "close")
        out[name], out[f"{name}_sec"] = v, s
    out["entry"], out["entry_sec"] = first_in(b, T0958, T0959, "open")
    for name, hi in (("exit1005", T1005 - 1), ("exit1030", T1030 - 1)):
        v, s = last_in(b, T0958, hi, "close")
        out[name], out[f"{name}_sec"] = v, s
    # an exit needs an entry, and an exit bar never starts before the entry bar
    ok = out["entry"].notna()
    for name in ("exit1005", "exit1030"):
        out.loc[~ok, name] = np.nan
        if (out.loc[ok, f"{name}_sec"] < out.loc[ok, "entry_sec"]).any():
            msg = f"{name} bar before the entry bar"
            raise AssertionError(msg)
    return out


def marks_es(b: pd.DataFrame) -> pd.DataFrame:
    """ES 09:30 and 09:58 marks: closes of the last 1-minute bar starting by 09:29 / 09:57."""
    out = pd.DataFrame(index=pd.Index(sorted(set(b["day"])), name="day"))
    out["p0930"], _ = last_in(b, T0925, T0930 - 60, "close")
    out["p0958"], _ = last_in(b, T0953, T0958 - 60, "close")
    return out


# ---------------------------------------------------------------------------------------- signal
def scale_signal(r_pre: pd.Series) -> pd.DataFrame:
    """sigma, z and z-defined flag for a date-sorted r_pre series (NaN = undefined r_pre).

    sigma at event i = median |r_pre| of the previous ``LOOKBACK`` events with a defined r_pre
    (strictly earlier rows); z = clip(r_pre / sigma, -2, 2). Uses only earlier decisions.
    """
    if not r_pre.index.is_monotonic_increasing or r_pre.index.has_duplicates:
        msg = "r_pre must be indexed by strictly increasing dates"
        raise ValueError(msg)
    valid = r_pre.dropna()
    sigma = valid.abs().rolling(LOOKBACK, min_periods=LOOKBACK).median().shift(1)
    if (sigma <= 0).any():
        msg = "sigma is zero: z undefined"
        raise ValueError(msg)
    out = pd.DataFrame({"r_pre": r_pre})
    out["sigma"] = sigma.reindex(r_pre.index)
    out["z"] = (out["r_pre"] / out["sigma"]).clip(-Z_CAP, Z_CAP)
    return out


def self_test() -> None:
    """Known answers for ``scale_signal`` (strictly earlier median, clip, NaN skipping)."""
    idx = pd.Index([dt.date(2000, 1, 1) + dt.timedelta(days=i) for i in range(30)])
    r = pd.Series(np.arange(1.0, 31.0), index=idx)
    r.iloc[5] = np.nan
    s = scale_signal(r)
    valid = r.dropna()
    assert np.isnan(s["sigma"].iloc[24])  # 24th valid event (row 24) still burn-in
    assert s["sigma"].iloc[25] == np.median(np.abs(valid.iloc[:24]))
    assert s["z"].iloc[25] == min(r.iloc[25] / s["sigma"].iloc[25], Z_CAP)
    assert np.isnan(s["z"].iloc[5])


# ------------------------------------------------------------------------------------ statistics
def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(x: np.ndarray) -> float:
    """Newey-West (Bartlett) t of the mean; NaN under 5 observations or zero variance."""
    n = len(x)
    if n < 5:
        return math.nan
    e = x - x.mean()
    lag = min(nw_lag(n), n - 1)
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(x.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def p_one_sided(t: float) -> float:
    """One-sided p of a positive mean from a NW t (normal reference)."""
    return float(1 - stats.norm.cdf(t)) if math.isfinite(t) else 1.0


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values (monotone, capped at 1)."""
    m = len(p)
    order = np.argsort(p)
    adj = np.empty(m)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, (m - rank) * p[i])
        adj[i] = min(run, 1.0)
    return [float(v) for v in adj]


def deflated_sharpe(x: np.ndarray, trial_srs: Sequence[float]) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014) on the per-event Sharpe across this study's trials."""
    n, trials = len(x), len(trial_srs)
    sr = float(x.mean() / x.std(ddof=1))
    emc = 0.5772156649
    sr0 = math.sqrt(float(np.var(trial_srs, ddof=1))) * (
        (1 - emc) * stats.norm.ppf(1 - 1 / trials) + emc * stats.norm.ppf(1 - 1 / (trials * math.e))
    )
    sk, ku = float(stats.skew(x)), float(stats.kurtosis(x, fisher=False))
    den = math.sqrt(max(1 - sk * sr + (ku - 1) / 4 * sr**2, 1e-12))
    return {
        "sr_event": sr,
        "sr0_event": float(sr0),
        "trials": trials,
        "dsr": float(stats.norm.cdf((sr - sr0) * math.sqrt(n - 1) / den)),
    }


def rnd(v: float, k: int = 4) -> float | None:
    """Round for JSON; NaN becomes null."""
    return round(float(v), k) if math.isfinite(float(v)) else None


def concentration(net: np.ndarray, years: np.ndarray, dates: np.ndarray) -> dict[str, object]:
    """Best and worst event, mean without each, and the leave-one-year-out NW t range."""
    ib, iw = int(np.argmax(net)), int(np.argmin(net))
    loyo = {int(y): nw_t(net[years != y]) for y in np.unique(years)}
    vals = [v for v in loyo.values() if math.isfinite(v)]
    return {
        "best_event": {"date": str(dates[ib]), "net_bp": rnd(net[ib])},
        "worst_event": {"date": str(dates[iw]), "net_bp": rnd(net[iw])},
        "mean_without_best": rnd(np.delete(net, ib).mean()),
        "mean_without_worst": rnd(np.delete(net, iw).mean()),
        "loyo_nw_t_min": rnd(min(vals)) if vals else None,
        "loyo_nw_t_max": rnd(max(vals)) if vals else None,
        "loyo_nw_t": {str(k): rnd(v) for k, v in loyo.items()},
    }


def summarize(t: pd.DataFrame, *, stress: bool = True) -> dict[str, object]:
    """Section 3 statistics of one window's scored event table (one row per event)."""
    n = len(t)
    if n == 0:
        return {"events": 0}
    net, gross, w = (t[c].to_numpy(dtype=float) for c in ("net", "gross", "w"))
    traded = w != 0
    first, last = min(t["date"]), max(t["date"])
    years = max((last - first).days, 1) / 365.25
    per_year = n / years
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    yrs = np.array([d.year for d in t["date"]])
    out: dict[str, object] = {
        "events": n,
        "trades": int(traded.sum()),
        "first_event": str(first),
        "last_event": str(last),
        "events_per_year": rnd(per_year, 2),
        "mean_abs_w": rnd(np.abs(w).mean()),
        "long_share": rnd((w > 0).sum() / max(traded.sum(), 1)),
        "short_share": rnd((w < 0).sum() / max(traded.sum(), 1)),
        "mean_gross_bp": rnd(gross.mean()),
        "nw_t_gross": rnd(nw_t(gross)),
        "mean_net_bp": rnd(net.mean()),
        "nw_t_net": rnd(nw_t(net)),
        "nw_lag": nw_lag(n),
        "sd_net_bp": rnd(sd),
        "sharpe_annual_net": rnd(net.mean() / sd * math.sqrt(per_year)) if sd > 0 else None,
        "hit_rate_traded": rnd((net[traded] > 0).mean()) if traded.any() else None,
        "usd_per_event_net": rnd(net.mean() * USD_PER_BP, 2),
        "usd_per_event_gross": rnd(gross.mean() * USD_PER_BP, 2),
        "concentration": concentration(net, yrs, t["date"].to_numpy()),
    }
    if stress and "stress_net" in t:
        sn = t["stress_net"].to_numpy(dtype=float)
        out["stress_tick_v1"] = {
            "mean_net_bp": rnd(sn.mean()),
            "nw_t": rnd(nw_t(sn)),
            "usd_per_event": rnd(sn.mean() * USD_PER_BP, 2),
        }
    by_year = {}
    for y in np.unique(yrs):
        m = yrs == y
        by_year[str(int(y))] = {
            "events": int(m.sum()),
            "mean_gross_bp": rnd(gross[m].mean()),
            "mean_net_bp": rnd(net[m].mean()),
            "nw_t_net": rnd(nw_t(net[m])),
        }
    out["by_year"] = by_year
    if "release" in t:
        by_rel = {}
        for rel, g in t.groupby("release"):
            x = g["net"].to_numpy(dtype=float)
            by_rel[str(rel)] = {
                "events": len(g),
                "mean_gross_bp": rnd(g["gross"].mean()),
                "mean_net_bp": rnd(x.mean()),
                "nw_t_net": rnd(nw_t(x)),
            }
        out["by_release"] = by_rel
    rp, rq = t["r_pre"].to_numpy(dtype=float), t["r_post"].to_numpy(dtype=float)
    out["corr_rpre_rpost"] = {
        "pearson": rnd(stats.pearsonr(rp, rq).statistic),
        "spearman": rnd(stats.spearmanr(rp, rq).statistic),
        "corr_z_rpost": rnd(stats.pearsonr(t["z"].to_numpy(dtype=float), rq).statistic),
    }
    return out


# -------------------------------------------------------------------------------------- variants
@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """One traded root: its daily marks (internal) and cost per unit order at USD 3k DV01."""

    root: str
    marks: pd.DataFrame
    cost_bp: float  # desk cost of one order of one unit (USD 3k DV01), bp of yield; never written
    stress_bp: pd.Series  # tick-v1 round trip incl. the extra exit tick, bp per unit, by day


def window_of(d: dt.date) -> str | None:
    """Development, validation or None by event date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def r_pre_of(m: pd.DataFrame, start: str, days: Sequence[dt.date]) -> pd.Series:
    """Price-bp drift from mark ``start`` to P(09:58) on ``days`` (NaN when a mark is missing)."""
    mm = m.reindex(pd.Index(list(days)))
    return 1e4 * (mm["p0958"] - mm[start]) / mm[start]


def score(
    days: Sequence[dt.date],
    z: pd.Series,
    mkt: Market,
    *,
    sign: float = 1.0,
    exit_col: str = "exit1005",
    exit_mult: float = EXIT_MULT_EVENT,
    min_abs_z: float = 0.0,
) -> pd.DataFrame:
    """Event rows with w, r_post (price bp), gross, net and stress (yield bp per USD 3k DV01).

    ``z`` is indexed by date; rows lacking z (burn-in, missing marks) or entry/exit carry NaN in
    ``w``. Positions: w = sign * z / 2, set to zero when |z| < ``min_abs_z``.
    """
    mm = mkt.marks.reindex(pd.Index(list(days)))
    out = pd.DataFrame(index=pd.Index(list(days), name="date"))
    out["z"] = z.reindex(out.index)
    w = sign * out["z"] / 2
    out["w"] = w.where(out["z"].abs() >= min_abs_z, 0.0).where(out["z"].notna())
    out["r_post"] = 1e4 * (mm[exit_col] - mm["entry"]) / mm["entry"]
    dur = DURATION[mkt.root]
    out["gross"] = out["w"] * out["r_post"] / dur
    out["cost"] = out["w"].abs() * mkt.cost_bp * (1 + exit_mult)
    out["net"] = out["gross"] - out["cost"]
    stress = mkt.stress_bp.reindex(out.index)
    out["stress_net"] = out["gross"] - out["w"].abs() * stress
    return out


def stress_per_unit(m: pd.DataFrame, root: str, front: pd.DataFrame) -> pd.Series:
    """tick-v1 + extra exit tick, bp of yield per unit DV01: (2 tick_usd + fee) / DV01_contract."""
    ticks = tick_book(root, front)
    dv01 = m["entry"] * FACE_USD / 100 * DURATION[root] * 1e-4  # USD per bp per contract
    tick_usd = ticks.reindex(m.index) * FACE_USD / 100
    return (2 * tick_usd + STRESS_FEE_USD) / dv01


def tick_book(root: str, front: pd.DataFrame) -> pd.Series:
    """Tick (points) of each day's front, looked up by instrument id, symbol and date together."""
    ins = pq.read_table(
        pre1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"],
        filters=[("instrument_id", "in", sorted({int(i) for i in front["iid"]}))],
    ).to_pandas()
    out = {}
    for day, row in front.iterrows():
        cand = ins[(ins["instrument_id"] == row["iid"]) & (ins["raw_symbol"] == row["symbol"])]
        if cand.empty:
            msg = f"{root}: no definition for {row['symbol']} on {day}"
            raise KeyError(msg)
        d = pd.Timestamp(day)
        gap = np.maximum.reduce(
            [
                (cand["first_seen"] - d).dt.days.to_numpy(),
                (d - cand["last_seen"]).dt.days.to_numpy(),
                np.zeros(len(cand), dtype=int),
            ]
        )
        if gap.min() > 400:
            msg = f"{root}: {row['symbol']} has no definition within 400 days of {day}"
            raise KeyError(msg)
        out[day] = float(cand["min_price_increment"].to_numpy()[int(np.argmin(gap))])
    return pd.Series(out)


# -------------------------------------------------------------------------------------- pipeline
@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Daily marks of ZN, ZF and ES (internal) plus fronts."""

    zn: pd.DataFrame
    zf: pd.DataFrame
    es: pd.DataFrame


@dataclass(frozen=True, slots=True, kw_only=True)
class Signals:
    """z by date for every signal chain (the decisions the causality check compares)."""

    h1: pd.DataFrame
    s2: pd.DataFrame
    s3: pd.DataFrame
    s5: pd.DataFrame
    bench: pd.DataFrame


def build_signals(
    inp: Inputs, ev_days: Sequence[dt.date], bench_days: Sequence[dt.date]
) -> Signals:
    """Every z chain from marks before 09:58:00 only."""
    return Signals(
        h1=scale_signal(r_pre_of(inp.zn, "p0930", ev_days)),
        s2=scale_signal(r_pre_of(inp.es, "p0930", ev_days)),
        s3=scale_signal(r_pre_of(inp.zn, "p0945", ev_days)),
        s5=scale_signal(r_pre_of(inp.zf, "p0930", ev_days)),
        bench=scale_signal(r_pre_of(inp.zn, "p0930", bench_days)),
    )


def corrupt(b: pd.DataFrame, cut: int, seed: int) -> pd.DataFrame:
    """Scramble open and close of every bar starting at or after ``cut`` seconds (New York)."""
    rng = np.random.default_rng(seed)
    m = (b["sec"] >= cut).to_numpy()
    f = 1 + rng.uniform(-0.05, 0.05, int(m.sum()))
    o, c = b["open"].to_numpy(copy=True), b["close"].to_numpy(copy=True)
    o[m] *= f
    c[m] *= f[::-1]
    return b.assign(open=o, close=c)


def same(a: pd.Series, b: pd.Series) -> bool:
    """Exact equality with NaN == NaN."""
    return bool(
        a.index.equals(b.index) and np.array_equal(a.to_numpy(), b.to_numpy(), equal_nan=True)
    )


def event_table(ev: pd.DataFrame, zn: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """Section 1.1 events with every exclusion listed (asserted to add up)."""
    data_start = min(zn.index)
    ev = ev.assign(day=ev["date"].dt.date)
    status = pd.Series("candidate", index=ev.index, dtype="str")
    status[ev["rule_status"] != "rule"] = "excluded_january_ism"
    status[(status == "candidate") & (ev["day"] < data_start)] = "excluded_before_data"
    status[(status == "candidate") & ev["day"].map(window_of).isna()] = "excluded_outside_windows"
    ev = ev.assign(status=status)
    cand = ev[ev["status"] == "candidate"]
    if cand["day"].duplicated().any():
        msg = "two rule events on one day: H1 counts a day once"
        raise ValueError(msg)
    counts = {str(k): int(v) for k, v in ev["status"].value_counts().items()}
    return ev, counts


def classify(day: dt.date, zn: pd.DataFrame, sig: pd.DataFrame, has_session: bool) -> str:
    """Why an event is or is not scored."""
    if not has_session:
        return "no_front_1s_bars"
    m = zn.loc[day]
    for col, why in (("p0930", "missing_p0930"), ("p0958", "missing_p0958")):
        if not math.isfinite(m[col]):
            return why
    if not math.isfinite(sig.loc[day, "z"]):
        return "burn_in"
    if not math.isfinite(m["entry"]):
        return "missing_entry"
    if not math.isfinite(m["exit1005"]):
        return "missing_exit"
    return "scored"


def window_rows(t: pd.DataFrame, a: dt.date, b: dt.date) -> pd.DataFrame:
    """Scored rows (finite net) with ``a <= date <= b``."""
    d = t.index.to_series()
    m = (d >= a) & (d <= b) & t["net"].notna()
    return t[m.to_numpy()].reset_index().rename(columns={"index": "date"})


def main() -> None:  # noqa: PLR0915 - one linear study script, kept in reading order
    """Run the study and write results.json and trials.jsonl."""
    self_test()
    code_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    costs = desk_cost.load(pre1.study_dir() / "desk_cost.toml")

    # ---------------------------------------------------------------- data and marks
    front_zn, front_zf = fronts("ZN"), fronts("ZF")
    b_zn, b_zf = bars_front_1s("ZN", front_zn), bars_front_1s("ZF", front_zf)
    b_es, es_note = bars_es_front()
    inp = Inputs(zn=marks_1s(b_zn), zf=marks_1s(b_zf), es=marks_es(b_es))
    zn_mkt = Market(
        root="ZN",
        marks=inp.zn,
        cost_bp=costs["ZN"].order_cost_bp(SIZE_K),
        stress_bp=stress_per_unit(inp.zn, "ZN", front_zn.reindex(inp.zn.index)),
    )
    zf_mkt = Market(
        root="ZF",
        marks=inp.zf,
        cost_bp=costs["ZF"].order_cost_bp(SIZE_K),
        stress_bp=stress_per_unit(inp.zf, "ZF", front_zf.reindex(inp.zf.index)),
    )

    # ---------------------------------------------------------------- events and benchmark days
    raw = pre1.events()
    ev, ev_counts = event_table(raw, inp.zn)
    cand = ev[ev["status"] == "candidate"].sort_values("day")
    ev_days = list(cand["day"])
    release = dict(zip(cand["day"], cand["event"], strict=True))
    cal_days = set(raw["date"].dt.date)
    sess = pd.to_datetime(pre1.sessions()["session_date"]).dt.date
    span = (WINDOWS["development"][0], WINDOWS["validation"][1])
    bench_all = sorted(
        d for d in sess if d.weekday() < 5 and span[0] <= d <= span[1] and d not in cal_days
    )
    bench_days = [
        d
        for d in bench_all
        if d in inp.zn.index
        and np.isfinite(inp.zn.loc[d, "p0930"])
        and np.isfinite(inp.zn.loc[d, "p0958"])
    ]
    sig = build_signals(inp, ev_days, bench_days)

    # every candidate event is scored or listed (assert)
    reasons = {d: classify(d, inp.zn.reindex(ev_days), sig.h1, d in inp.zn.index) for d in ev_days}
    listed = {d: r for d, r in reasons.items() if r != "scored"}
    n_scored = sum(r == "scored" for r in reasons.values())
    reason_counts = pd.Series(list(reasons.values())).value_counts().to_dict()
    assert len(raw) == sum(ev_counts.values())
    assert len(ev_days) == n_scored + len(listed)

    # ---------------------------------------------------------------- H1, variants, benchmark
    h1 = score(ev_days, sig.h1["z"], zn_mkt)
    h1["release"] = pd.Series(release)
    h1["r_pre"] = sig.h1["r_pre"]
    variants: dict[str, pd.DataFrame] = {
        "PRE-1/S1/exit1030": score(
            ev_days, sig.h1["z"], zn_mkt, exit_col="exit1030", exit_mult=1.0
        ),
        "PRE-1/S2/es-signal": score(ev_days, sig.s2["z"], zn_mkt, sign=-1.0),
        "PRE-1/S3/0945": score(ev_days, sig.s3["z"], zn_mkt),
        "PRE-1/S4/ism-only": h1[h1["release"].isin(ISM)],
        "PRE-1/S5/zf": score(ev_days, sig.s5["z"], zf_mkt),
        "PRE-1/S6/z-ge-1": score(ev_days, sig.h1["z"], zn_mkt, min_abs_z=1.0),
    }
    r_pre_of_variant = {
        "PRE-1/S2/es-signal": sig.s2["r_pre"],
        "PRE-1/S3/0945": sig.s3["r_pre"],
        "PRE-1/S5/zf": sig.s5["r_pre"],
    }
    for k, t in variants.items():
        if "r_pre" not in t:
            t["r_pre"] = r_pre_of_variant.get(k, sig.h1["r_pre"])
        t["release"] = pd.Series(release)
    bench = score(bench_days, sig.bench["z"], zn_mkt)
    bench["r_pre"] = sig.bench["r_pre"]

    # ---------------------------------------------------------------- statistics
    results: dict[str, Any] = {
        "study": "PRE-1",
        "researcher": "claude",
        "run_id": RUN_ID,
        "code_sha256": code_sha,
        "cost_id": "desk-v1",
        "stress_cost_id": "tick-v1 + one extra exit tick",
        "order_size": "USD 3k DV01 per unit and per order",
    }
    h1_win = {w: window_rows(h1, a, b) for w, (a, b) in WINDOWS.items()}
    results["H1"] = {w: summarize(t) for w, t in h1_win.items()}
    halves = {k: window_rows(h1, a, b) for k, (a, b) in HALVES.items()}
    results["diagnostic_halves"] = {k: summarize(t) for k, t in halves.items()}
    bench_win = {w: window_rows(bench, a, b) for w, (a, b) in WINDOWS.items()}
    bench_cmp = {}
    for w in WINDOWS:
        x, y = h1_win[w]["net"].to_numpy(float), bench_win[w]["net"].to_numpy(float)
        xg, yg = h1_win[w]["gross"].to_numpy(float), bench_win[w]["gross"].to_numpy(float)
        tt = stats.ttest_ind(x, y, equal_var=False)
        bench_cmp[w] = {
            "h1_minus_bench_net_bp": rnd(x.mean() - y.mean()),
            "h1_minus_bench_gross_bp": rnd(xg.mean() - yg.mean()),
            "welch_t": rnd(tt.statistic),
            "p_two_sided": rnd(tt.pvalue),
            "p_one_sided_h1_greater": rnd(tt.pvalue / 2 if tt.statistic > 0 else 1 - tt.pvalue / 2),
        }
    results["benchmarks"] = {
        "zero": {w: {"mean_net_bp": 0.0} for w in WINDOWS},
        "non_release": {
            w: summarize(t.drop(columns=["release"], errors="ignore")) for w, t in bench_win.items()
        },
        "h1_minus_non_release": bench_cmp,
        "non_release_days": {
            "weekdays_without_calendar_row": len(bench_all),
            "with_both_signal_marks": len(bench_days),
        },
    }
    a, b = WINDOWS["development"]
    sec_rows = {k: window_rows(t, a, b) for k, t in variants.items()}
    sec_stats = {k: summarize(t, stress=False) for k, t in sec_rows.items()}
    ts = [
        float(s["nw_t_net"]) if isinstance(s["nw_t_net"], float) else math.nan
        for s in sec_stats.values()
    ]
    ps = [p_one_sided(t) for t in ts]
    adj = holm(ps)
    results["secondary"] = {
        k: {"stats": sec_stats[k], "p_one_sided": rnd(p, 5), "p_holm": rnd(q, 5)}
        for k, p, q in zip(sec_stats, ps, adj, strict=True)
    }
    dev_srs = [
        float(t["net"].mean() / t["net"].std(ddof=1))
        for t in [h1_win["development"], bench_win["development"], *sec_rows.values()]
    ]
    results["deflated_sharpe_h1_development"] = deflated_sharpe(
        h1_win["development"]["net"].to_numpy(float), dev_srs
    )

    # ---------------------------------------------------------------- kill criteria
    dev, val = results["H1"]["development"], results["H1"]["validation"]
    post = results["diagnostic_halves"]["dev_2014_04_2018_12"]
    k1 = {
        "mean_net_bp": dev["mean_net_bp"],
        "nw_t": dev["nw_t_net"],
        "post2014_mean_net_bp": post["mean_net_bp"],
    }
    k1_pass = dev["mean_net_bp"] > 0 and dev["nw_t_net"] >= 1.5 and post["mean_net_bp"] > 0
    k2_pass = val["mean_net_bp"] > 0
    k3_exceeds = bench_cmp["development"]["h1_minus_bench_net_bp"] > 0
    if not (k1_pass and k2_pass):
        verdict = "reject"
    elif not k3_exceeds:
        verdict = "watch (at most)"
    else:
        verdict = "pending holdout (criteria 1-3 pass)"
    results["kill_criteria"] = {
        "1_development": {**k1, "pass": bool(k1_pass)},
        "2_validation": {"mean_net_bp": val["mean_net_bp"], "pass": bool(k2_pass)},
        "3_benchmark": {
            "h1_minus_bench_net_bp_dev": bench_cmp["development"]["h1_minus_bench_net_bp"],
            "exceeds": bool(k3_exceeds),
        },
        "4_holdout": "not run (L2: after four studies, by Claude)",
        "verdict_round1": verdict,
    }
    results["n_variants_evaluated"] = 2 + len(variants)  # H1, benchmark, six secondaries

    # ---------------------------------------------------------------- causality self-check
    bad = Inputs(
        zn=marks_1s(corrupt(b_zn, T0958, 1)),
        zf=marks_1s(corrupt(b_zf, T0958, 2)),
        es=marks_es(corrupt(b_es, T0958, 3)),
    )
    sig_bad = build_signals(bad, ev_days, bench_days)
    checks = {
        f: same(getattr(sig, f)["z"], getattr(sig_bad, f)["z"])
        for f in ("h1", "s2", "s3", "s5", "bench")
    }
    h1_bad = score(
        ev_days,
        sig_bad.h1["z"],
        Market(root="ZN", marks=bad.zn, cost_bp=zn_mkt.cost_bp, stress_bp=zn_mkt.stress_bp),
    )
    checks["h1_positions"] = same(h1["w"], h1_bad["w"])
    gross_changed = not same(h1["gross"], h1_bad["gross"])
    if not all(checks.values()) or not gross_changed:
        msg = f"causality check failed: {checks}, gross changed: {gross_changed}"
        raise AssertionError(msg)
    results["causality_check"] = {
        "corrupted": "open and close of every ZN/ZF 1-second and ES 1-minute bar starting at or "
        "after 09:58:00 New York (the extract has no bar after 10:35, so every price after the "
        "15:00 mark is absent by construction)",
        "signals_and_positions_unchanged": checks,
        "gross_changed_after_corruption": gross_changed,
    }

    # ---------------------------------------------------------------- data checks
    zn_ev = inp.zn.reindex([d for d in ev_days if d in inp.zn.index])
    results["data"] = {
        "calendar_rows": len(raw),
        "calendar_status_counts": ev_counts,
        "candidate_events": len(ev_days),
        "candidate_event_reasons": {str(k): int(v) for k, v in reason_counts.items()},
        "listed_not_scored": {str(d): r for d, r in listed.items() if r != "burn_in"},
        "burn_in_events": sum(r == "burn_in" for r in reasons.values()),
        "zn_front_not_from_0930_bar_on_event_days": int(
            (~front_zn.reindex(ev_days)["from_0930"].fillna(False).astype(bool)).sum()
        ),
        "event_day_mark_staleness_s": {
            "p0930_median": rnd(float((T0930 - 1 - zn_ev["p0930_sec"]).median()), 1),
            "p0930_over_60s": int((T0930 - 1 - zn_ev["p0930_sec"] > 60).sum()),
            "p0958_median": rnd(float((T0958 - 1 - zn_ev["p0958_sec"]).median()), 1),
            "p0958_over_60s": int((T0958 - 1 - zn_ev["p0958_sec"] > 60).sum()),
            "entry_delay_median": rnd(float((zn_ev["entry_sec"] - T0958).median()), 1),
            "entry_delay_over_5s": int((zn_ev["entry_sec"] - T0958 > 5).sum()),
            "exit_before_10_04_30": int((zn_ev["exit1005_sec"] < sec(10, 4, 30)).sum()),
        },
        "h1_abs_r_post_over_50_pbps": int((h1["r_post"].abs() > 50).sum()),
        "h1_abs_r_pre_over_50_pbps": int((h1["r_pre"].abs() > 50).sum()),
        "zn_tick_points_on_event_days": sorted(
            {float(v) for v in tick_book("ZN", front_zn.reindex(list(zn_ev.index))).to_numpy()}
        ),
        "es_front_choice": es_note,
    }

    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")

    # ---------------------------------------------------------------- trials
    rows: list[dict[str, object]] = []

    def add(cid: str, sample: str, s: Mapping[str, object], note: str) -> None:
        for metric, key, unit in (
            ("net_bp_per_event", "mean_net_bp", "bp_yield_per_event_3k_dv01"),
            ("nw_t", "nw_t_net", "t"),
        ):
            v = s.get(key)
            rows.append(
                {
                    "candidate_id": cid,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": v,
                    "unit": unit,
                    "n_obs": s.get("events"),
                    "cost_id": "desk-v1",
                    "code": code_sha,
                    "status": "ok" if v is not None else "failed",
                    "note": note,
                }
            )

    for w in WINDOWS:
        add("PRE-1/H1/base", w, results["H1"][w], "pre-registered H1")
        add(
            "PRE-1/B/non-release",
            w,
            results["benchmarks"]["non_release"][w],
            "benchmark (b), not a test",
        )
    for k, s in sec_stats.items():
        add(k, "development", s, f"secondary; Holm p {results['secondary'][k]['p_holm']}")
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


if __name__ == "__main__":
    main()
