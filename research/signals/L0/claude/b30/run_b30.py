# ruff: noqa: PLR0911, PLR0915
"""L0 batch 30 screen (Claude): NOWCPI-0..3 (Cleveland Fed nowcast CPI surprise) and CTACRD-1 H1.

Binding cards: ``research/signals/L0/batch_2026-12-08_b30_nowcast.md``; C1 is card L3 of
``batch_2026-12-08_b26_scout.md``. The numbered rulings are in ``REPORT.md`` (written before any
return was computed). Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data/studies/l0b30 uv run --locked python \
        research/signals/L0/claude/b30/run_b30.py

Reads only the extract ``l0b30`` (bars to 2024-12-31). Writes ``results.json`` and ``trials.jsonl``
next to this file: aggregates only, no price level, no trade ledger, no cost parameter.
"""

import hashlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data.positioning import cot_release_date
from ustalpha.eval import desk_cost

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
EXTRACT: Final = "l0b30"
DECISION_K: Final = 3.0  # USD k DV01 per order
DURATION: Final[dict[str, float]] = {"ZT": 1.9, "ZF": 4.5, "ZN": 6.3, "ZB": 15.0}
ROOTS: Final = ("ZT", "ZN")
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
NOWCAST_DEV_START: Final = date(2013, 9, 1)
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
S_MIN: Final = 0.05
G_HEAD: Final = 0.10
G_CORE: Final = 0.05
TREND_N: Final = 3
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MDE_Z: Final = 2.0
VAL_YEARS: Final = 4.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
CORR_MIN_OBS: Final = 250
BEST_N: Final = 5
EARLY_CLOSE: Final = 15 * 60
COT_CODE: Final = "043602"
COT_RELEASE: Final = time(15, 30)
MONDAY: Final = 0
C1_HOLD: Final = 10
C1_Z_N: Final = 156
C1_ZC: Final = 1.5
FOMC_KINDS: Final = ("statement", "unscheduled_statement")


def hm(text: str) -> int:
    """Minutes after New York midnight of ``"HH:MM"``."""
    h, m = text.split(":")
    return int(h) * 60 + int(m)


def close_bar(text: str) -> int:
    """Start minute of the bar whose close is "the HH:MM close" (ruling 1: one minute earlier)."""
    return hm(text) - 1


BAR_0829: Final = close_bar("08:29")
BAR_0844: Final = close_bar("08:44")
BAR_1500: Final = close_bar("15:00")


# ---------------------------------------------------------------------------------------------
# Bars and calendars
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Root:
    """Per-session facts of one root: named closes, contract, early closes and roll days."""

    name: str
    sessions: tuple[date, ...]
    closes: Mapping[int, pd.DataFrame]  # bar start minute -> frame (session_date: iid, price)
    early: frozenset[date]
    rolled: frozenset[date]


def prepare(bars: pd.DataFrame) -> pd.DataFrame:
    """Bars with New York ``minute`` and ``ny_date`` (ruling 1); one contract per session checked.

    Args:
        bars: ``ts`` (tz-aware UTC bar start), ``session_date`` (date), ``instrument_id``,
            ``close``.

    Returns:
        Sorted bars with ``minute`` (New York minutes after midnight of the bar start) and
        ``ny_date`` (New York calendar date of the bar start).
    """
    if getattr(bars["ts"].dt, "tz", None) is None:
        msg = "bars: ts must be tz-aware UTC"
        raise ValueError(msg)
    out = bars.sort_values("ts", kind="stable").reset_index(drop=True)
    ids = out.groupby("session_date")["instrument_id"]
    if ids.transform("min").ne(ids.transform("max")).any():
        msg = "bars: a session holds more than one contract"
        raise ValueError(msg)
    ny = out["ts"].dt.tz_convert(NY)
    return out.assign(minute=(ny.dt.hour * 60 + ny.dt.minute).to_numpy(), ny_date=ny.dt.date)


def closes_at(bars: pd.DataFrame, minute: int) -> pd.DataFrame:
    """Close of the bar starting exactly at ``minute`` on each session's own New York day.

    Returns:
        Indexed by ``session_date``: ``iid`` and ``price``; sessions without that bar are absent
        (ruling 2: no fallback).
    """
    sel = bars.loc[(bars["minute"] == minute) & (bars["ny_date"] == bars["session_date"])]
    return pd.DataFrame(
        {"iid": sel["instrument_id"].to_numpy(), "price": sel["close"].to_numpy(dtype=float)},
        index=pd.Index(sel["session_date"].to_numpy(), name="session_date"),
    )


def early_closes(bars: pd.DataFrame) -> frozenset[date]:
    """Sessions whose last bar starts before 15:00 New York on the session day (ruling 4)."""
    last = bars.groupby("session_date", sort=True).tail(1)
    mins = np.where(last["ny_date"] == last["session_date"], last["minute"], -1)
    return frozenset(last["session_date"].to_numpy()[mins < EARLY_CLOSE])


def build_root(name: str, bars: pd.DataFrame, rolls: pd.DataFrame) -> Root:
    """Collect the named closes, early closes and roll days of one root."""
    b = prepare(bars)
    r = rolls.loc[rolls["root"].eq(name) & rolls["rolled"]]
    return Root(
        name=name,
        sessions=tuple(sorted(set(b["session_date"]))),
        closes={m: closes_at(b, m) for m in (BAR_0829, BAR_0844, BAR_1500)},
        early=early_closes(b),
        rolled=frozenset(pd.to_datetime(r["session_date"]).dt.date),
    )


def read_bars(name: str) -> pd.DataFrame:
    """1-minute bars of one root from the extract (2010-06-07..2024-12-31)."""
    path = DATA_DIR / "bars_1m" / f"root={name}" / "part.parquet"
    cols = ["ts", "session_date", "instrument_id", "close"]
    b = pd.read_parquet(path, columns=cols)
    return b.assign(session_date=pd.to_datetime(b["session_date"]).dt.date)


def fomc_days(fomc: pd.DataFrame) -> frozenset[date]:
    """FOMC statement days (ruling 6)."""
    return frozenset(pd.to_datetime(fomc.loc[fomc["kind"].isin(FOMC_KINDS), "date"]).dt.date)


def leg(root: Root, start: tuple[date, int], end: tuple[date, int]) -> tuple[float, str | None]:
    """Simple return from the ``start`` close to the ``end`` close (session, bar minute).

    Returns:
        (return, None) or (NaN, reason) when a bar is missing or the contracts differ. Reads only
        the two named bars.
    """
    a = root.closes[start[1]]
    b = root.closes[end[1]]
    if start[0] not in a.index or end[0] not in b.index:
        return math.nan, "missing_bar"
    pa, pb = a.loc[start[0]], b.loc[end[0]]
    if pa["iid"] != pb["iid"]:
        return math.nan, "contract_change"
    return float(pb["price"] / pa["price"] - 1.0), None


def excluded(root: Root, day: date, fomc: frozenset[date]) -> str | None:
    """First exclusion hit by ``day`` for ``root`` (FOMC, early close, roll), else None."""
    if day in fomc:
        return "fomc_statement"
    if day in root.early:
        return "early_close"
    if day in root.rolled:
        return "roll_day"
    return None


def neighbour(root: Root, day: date, step: int) -> date | None:
    """The session ``step`` (+1 next, -1 previous) from ``day`` among the root's sessions."""
    s = root.sessions
    i = int(np.searchsorted(np.array(s, dtype=object), day))
    on_day = i < len(s) and s[i] == day
    j = (i + 1 if on_day else i) if step > 0 else i - 1
    return s[j] if 0 <= j < len(s) else None


def window_of(day: date, *, nowcast: bool) -> str | None:
    """Window name of a date (nowcast cards start 2013-09-01 in development)."""
    for name, (a, b) in WINDOWS.items():
        lo = max(a, NOWCAST_DEV_START) if nowcast and name == "development" else a
        if lo <= day <= b:
            return name
    return None


# ---------------------------------------------------------------------------------------------
# Nowcast inputs
# ---------------------------------------------------------------------------------------------


def nowcast_asof(
    vint: pd.DataFrame, target: str, measure: str, cutoff: date, *, inclusive: bool
) -> float:
    """Latest vintage of (target month, measure) dated before ``cutoff`` (or on it if inclusive).

    Args:
        vint: vintages with ``target_month``, ``measure``, ``vintage_date`` (date),
            ``nowcast_pct``.
        target: target month ``YYYY-MM``.
        measure: ``cpi`` or ``core_cpi``.
        cutoff: the date the value is used on.
        inclusive: allow a vintage dated ``cutoff`` (N3 at 15:00, ruling 11); False for the
            release-day use (ruling 10: strictly before the release date).

    Returns:
        The nowcast (percent, month over month), NaN when no vintage qualifies.
    """
    v = vint.loc[vint["target_month"].eq(target) & vint["measure"].eq(measure)]
    d = v["vintage_date"]
    v = v.loc[(d <= cutoff) if inclusive else (d < cutoff)]
    if v.empty:
        return math.nan
    return float(v.sort_values("vintage_date", kind="stable")["nowcast_pct"].iloc[-1])


def cpi_events(rel: pd.DataFrame, vint: pd.DataFrame) -> pd.DataFrame:
    """One row per CPI release date with surprises and the N3 trend inputs (rulings 9-11).

    Returns:
        Columns ``release`` (date), ``target``, ``head_act``, ``core_act``, ``head_now``,
        ``core_now`` (last vintage strictly before the release), ``s_head``, ``s_core``,
        ``head_trend``, ``core_trend`` (mean actual of the previous three releases, NaN with fewer).

    Raises:
        ValueError: the rebuilt nowcast differs from the file's ``nowcast_pct`` or the file's
            nowcast date is not before the release.
    """
    r = rel.loc[rel["measure"].isin(["cpi", "core_cpi"])].copy()
    r = r.assign(
        release=pd.to_datetime(r["release_date"]).dt.date,
        ndate=pd.to_datetime(r["nowcast_date"]).dt.date,
    )
    if (r["ndate"] >= r["release"]).any():
        msg = "a nowcast_date is not strictly before its release"
        raise ValueError(msg)
    wide = r.pivot_table(
        index=["release", "target_month"],
        columns="measure",
        values=["actual_pct", "nowcast_pct"],
        aggfunc="first",
    )
    wide = wide.dropna().reset_index().sort_values("release", kind="stable")
    out = pd.DataFrame(
        {
            "release": wide["release"].to_numpy(),
            "target": wide["target_month"].to_numpy(),
            "head_act": wide[("actual_pct", "cpi")].to_numpy(dtype=float),
            "core_act": wide[("actual_pct", "core_cpi")].to_numpy(dtype=float),
            "head_now": wide[("nowcast_pct", "cpi")].to_numpy(dtype=float),
            "core_now": wide[("nowcast_pct", "core_cpi")].to_numpy(dtype=float),
        }
    )
    if out["release"].duplicated().any():
        msg = "two CPI target months share a release date"
        raise ValueError(msg)
    for meas, col in (("cpi", "head_now"), ("core_cpi", "core_now")):
        rebuilt = np.array(
            [
                nowcast_asof(vint, t, meas, d, inclusive=False)
                for t, d in zip(out["target"], out["release"], strict=True)
            ]
        )
        if not np.allclose(rebuilt, out[col].to_numpy(dtype=float), atol=1e-9, rtol=0.0):
            msg = f"{meas}: rebuilt nowcast differs from the releases file"
            raise ValueError(msg)
    trend = {
        c: out[c].shift(1).rolling(TREND_N, min_periods=TREND_N).mean()
        for c in ("head_act", "core_act")
    }
    return out.assign(
        s_head=out["head_act"] - out["head_now"],
        s_core=out["core_act"] - out["core_now"],
        head_trend=trend["head_act"].to_numpy(dtype=float),
        core_trend=trend["core_act"].to_numpy(dtype=float),
    )


def surprise_side(s: float, threshold: float = S_MIN) -> float:
    """ZN side from a core (or headline) surprise: hot -> short (-1), cold -> long (+1), else 0."""
    if not math.isfinite(s) or abs(s) < threshold:
        return 0.0
    return -1.0 if s > 0 else 1.0


def gap_side(g: float, threshold: float) -> float:
    """N3 side: g >= threshold -> short ZN, g <= -threshold -> long, else 0."""
    if not math.isfinite(g):
        return 0.0
    if g >= threshold:
        return -1.0
    if g <= -threshold:
        return 1.0
    return 0.0


# ---------------------------------------------------------------------------------------------
# Event trades
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One event trade (yield bp at USD 3k DV01)."""

    window: str
    entry_day: date
    exit_day: date
    side: float
    gross_bp: float
    rt_bp: float


def yield_bp(ret: float, side: float, root: str) -> float:
    """Ruling 8: side x 10^4 x return / duration."""
    return side * 1e4 * ret / DURATION[root]


def event_trade(
    root: Root,
    *,
    window: str,
    side: float,
    entry: tuple[date, int],
    exit_: tuple[date, int],
    fomc: frozenset[date],
    rt: float,
    counts: dict[str, int],
) -> Trade | None:
    """Apply the exclusions to every touched session, then fill at the named closes.

    Counts each drop reason in ``counts``. Reads only the entry and exit bars.
    """
    for day in sorted({entry[0], exit_[0]}):
        why = excluded(root, day, fomc)
        if why is not None:
            counts[f"excluded_{why}"] = counts.get(f"excluded_{why}", 0) + 1
            return None
    ret, why = leg(root, entry, exit_)
    if why is not None:
        counts[f"dropped_{why}"] = counts.get(f"dropped_{why}", 0) + 1
        return None
    counts["trades"] = counts.get("trades", 0) + 1
    return Trade(
        window=window,
        entry_day=entry[0],
        exit_day=exit_[0],
        side=side,
        gross_bp=yield_bp(ret, side, root.name),
        rt_bp=rt,
    )


def reaction(root: Root, day: date) -> float:
    """ZN 08:29-to-08:44 close-to-close price return of ``day`` (NaN when a bar is missing)."""
    ret, _ = leg(root, (day, BAR_0829), (day, BAR_0844))
    return ret


type Signal = tuple[float, tuple[date, int], tuple[date, int]]
type Rule = Callable[[pd.Series], Signal | str]


def run_events(
    ev: pd.DataFrame, root: Root, rule: Rule, fomc: frozenset[date], rt: float
) -> tuple[list[Trade], dict[str, dict[str, int]]]:
    """Trades of one arm: ``rule`` maps an event row to (side, entry, exit) or a skip reason."""
    trades: list[Trade] = []
    counts: dict[str, dict[str, int]] = {w: {} for w in WINDOWS}
    for _, row in ev.iterrows():
        w = window_of(row["release"], nowcast=True)
        if w is None:
            continue
        c = counts[w]
        c["events"] = c.get("events", 0) + 1
        got = rule(row)
        if isinstance(got, str):
            c[got] = c.get(got, 0) + 1
            continue
        side, entry, exit_ = got
        t = event_trade(
            root, window=w, side=side, entry=entry, exit_=exit_, fomc=fomc, rt=rt, counts=c
        )
        if t is not None:
            trades.append(t)
    return trades, counts


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def iid_t(x: np.ndarray) -> float:
    """T of the mean with the iid standard error; NaN under 3 values or zero variance."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else math.nan


def nw_se(x: np.ndarray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: np.ndarray) -> float:
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (project convention)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def hc1_ols(y: np.ndarray, x: np.ndarray) -> dict[str, Any]:
    """OLS with a constant and HC1 errors.

    Args:
        y: dependent variable (n).
        x: regressors without the constant (n x k).

    Returns:
        ``n``, ``coef`` and ``t_hc1`` (constant first), ``r2``.
    """
    y = np.asarray(y, dtype=float)
    xm = np.column_stack([np.ones(len(y)), np.asarray(x, dtype=float)])
    n, k = xm.shape
    inv = np.linalg.inv(xm.T @ xm)
    beta = inv @ xm.T @ y
    u = y - xm @ beta
    meat = (xm * (u**2)[:, None]).T @ xm
    cov = inv @ meat @ inv * n / (n - k)
    tss = float(((y - y.mean()) ** 2).sum())
    return {
        "n": n,
        "coef": beta.tolist(),
        "t_hc1": (beta / np.sqrt(np.diag(cov))).tolist(),
        "r2": 1.0 - float(u @ u) / tss if tss > 0 else math.nan,
    }


def _mean(v: np.ndarray) -> float:
    return float(np.mean(v)) if len(v) else math.nan


def ex_best(v: np.ndarray, k: int = BEST_N) -> float:
    """Mean without the ``k`` largest values (NaN when nothing is left)."""
    s = np.sort(np.asarray(v, dtype=float))
    return _mean(s[:-k]) if len(s) > k else math.nan


def top_share(v: np.ndarray, k: int = BEST_N) -> float:
    """Share of the total net from the ``k`` best values (NaN when the total is not positive)."""
    v = np.asarray(v, dtype=float)
    tot = float(v.sum())
    return float(np.sort(v)[::-1][:k].sum() / tot) if tot > 0 else math.nan


def year_share(days: Sequence[date], v: np.ndarray) -> tuple[float, int | None]:
    """Largest calendar-year share of the total net (NaN when the total is not positive)."""
    if not len(v):
        return math.nan, None
    by = pd.Series(np.asarray(v, dtype=float)).groupby([d.year for d in days]).sum()
    tot = float(by.sum())
    if tot <= 0:
        return math.nan, None
    i = int(np.argmax(by.to_numpy()))
    return float(by.iloc[i] / tot), int(by.index[i])


def span_years(name: str, *, nowcast: bool) -> float:
    """Length of a window in years (nowcast cards start 2013-09-01 in development)."""
    a, b = WINDOWS[name]
    if nowcast and name == "development":
        a = NOWCAST_DEV_START
    return ((b - a).days + 1) / 365.25


def trade_stats(trades: Sequence[Trade], name: str, *, nowcast: bool) -> dict[str, Any]:
    """Per-trade statistics of one arm in one window (yield bp at USD 3k DV01)."""
    tr = sorted((t for t in trades if t.window == name), key=lambda t: t.entry_day)
    g = np.array([t.gross_bp for t in tr], dtype=float)
    rt = np.array([t.rt_bp for t in tr], dtype=float)
    net = g - rt
    side = np.array([t.side for t in tr], dtype=float)
    years = [t.entry_day.year for t in tr]
    n = len(tr)
    by_year = {}
    for y in sorted(set(years)):
        s = np.array([yy == y for yy in years])
        by_year[str(y)] = {
            "n": int(s.sum()),
            "net_bp": _mean(net[s]),
            "sum_net_bp": float(net[s].sum()),
        }
    sides = {}
    for lab, sv in (("long", 1.0), ("short", -1.0)):
        s = side == sv
        sides[lab] = {
            "n": int(s.sum()),
            "gross_bp": _mean(g[s]),
            "net_bp": _mean(net[s]),
            "t_net": iid_t(net[s]),
        }
    sub = {}
    for lab, (y0, y1) in SUBPERIODS.items():
        s = np.array([y0 <= y <= y1 for y in years], dtype=bool)
        sub[lab] = {"n": int(s.sum()), "net_bp": _mean(net[s]) if n else math.nan}
    per_year = n / span_years(name, nowcast=nowcast)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    n4 = per_year * VAL_YEARS
    return {
        "trades": n,
        "trades_per_year": per_year,
        "gross_bp": _mean(g),
        "t_gross": iid_t(g),
        "net_bp": _mean(net),
        "t_net": iid_t(net),
        "t_kind": "iid per trade",
        "sd_net_bp": sd,
        "hit_rate_net": float((net > 0).mean()) if n else math.nan,
        "gross_ge_3x_rt": bool(n and _mean(g) >= GROSS_MULTIPLE * _mean(rt)),
        "top5_share": top_share(net),
        "net_ex_best5_bp": ex_best(net),
        "by_year": by_year,
        "sides": sides,
        "subperiods": sub,
        "val_mde_bp": MDE_Z * sd / math.sqrt(n4) if n > 1 and n4 > 0 else math.nan,
    }


def l0_gates(st: Mapping[str, Any]) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling 15)."""
    pos = sum(1 for v in st["subperiods"].values() if v["n"] and v["net_bp"] > 0)
    t, mde, net = st["t_net"], st["val_mde_bp"], st["net_bp"]
    g = {
        "t_ge_2": bool(math.isfinite(t) and t >= T_GATE),
        "subperiods_positive": pos,
        "sign_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(st["gross_ge_3x_rt"]),
        "val_mde_le_dev_net": bool(math.isfinite(mde) and mde <= net),
        "underpowered": st["trades"] < UNDERPOWERED_N,
    }
    every = all(g[k] for k in ("t_ge_2", "sign_2_of_3", "gross_ge_3x_rt", "val_mde_le_dev_net"))
    if not every:
        g["verdict"] = "fail"
    elif g["underpowered"]:
        g["verdict"] = "pass, underpowered: review"
    else:
        g["verdict"] = "pass"
    return g


def _corr(a: pd.Series, b: pd.Series) -> float:
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < CORR_MIN_OBS or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan
    return float(j["a"].corr(j["b"]))


def admission(
    daily: Mapping[str, pd.Series], t_dev: float, eom: Mapping[str, pd.Series]
) -> dict[str, Any]:
    """Book admission (ruling 16) on daily net series keyed by window.

    Args:
        daily: window -> daily net (yield bp) on ZN marked sessions, zero when flat.
        t_dev: the development t of ruling 14.
        eom: ``booked`` and ``mtm`` EOM-1 proxy series over all sessions.
    """
    d, v, r = (daily[k].to_numpy(dtype=float) for k in WINDOWS)
    dev_share, dev_year = year_share(list(daily["development"].index), d)
    val_share, val_year = year_share(list(daily["validation"].index), v)
    pooled = pd.concat([daily["development"], daily["validation"]])
    corrs = [_corr(pooled, eom["booked"]), _corr(pooled, eom["mtm"])]
    fin = [c for c in corrs if math.isfinite(c)]
    corr = max(fin) if fin else math.nan
    checks = {
        "dev_mean_gt_0": _mean(d) > 0,
        "val_mean_gt_0": _mean(v) > 0,
        "dev_t_ge_1": math.isfinite(t_dev) and t_dev >= ADMIT_T,
        "dev_ex_best5_gt_0": ex_best(d) > 0,
        "val_ex_best5_gt_0": ex_best(v) > 0,
        "dev_year_share_le_40": math.isfinite(dev_share) and dev_share <= ADMIT_DEV_SHARE,
        "val_year_share_le_60": math.isfinite(val_share) and val_share <= ADMIT_VAL_SHARE,
        "corr_eom1_lt_0.3": math.isfinite(corr) and corr < ADMIT_CORR,
        "recent_mean_gt_0": _mean(r) > 0,
        "recent_ex_best5_gt_0": ex_best(r) > 0,
    }
    return {
        "checks": {k: bool(x) for k, x in checks.items()},
        "values": {
            "dev_year_share": dev_share,
            "dev_top_year": dev_year,
            "val_year_share": val_share,
            "val_top_year": val_year,
            "corr_eom1_booked": corrs[0],
            "corr_eom1_mtm": corrs[1],
            "recent_mean_bp": _mean(r),
            "recent_ex_best5_bp": ex_best(r),
        },
        "book_candidate": all(checks.values()),
    }


def booked_daily(trades: Sequence[Trade], sessions: Sequence[date]) -> dict[str, pd.Series]:
    """Trade net booked on its exit session, zero on other sessions, per window (ruling 16)."""
    idx = sorted(set(sessions) | {t.exit_day for t in trades})
    s = pd.Series(0.0, index=pd.Index(idx))
    for t in trades:
        s.loc[t.exit_day] += t.gross_bp - t.rt_bp
    return split_windows(s)


def split_windows(s: pd.Series, *, nowcast: bool = True) -> dict[str, pd.Series]:
    """Sessions of a daily series by window."""
    out = {}
    for name, (a, b) in WINDOWS.items():
        lo = max(a, NOWCAST_DEV_START) if nowcast and name == "development" else a
        out[name] = s.loc[[lo <= d <= b for d in s.index]]
    return out


def holm(ts: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted two-sided normal p values of t statistics (NaN t -> p 1)."""
    p = {
        k: 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else 1.0
        for k, t in ts.items()
    }
    order = sorted(p, key=p.__getitem__)
    m = len(order)
    out: dict[str, float] = {}
    run = 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (m - i) * p[k]))
        out[k] = run
    return out


# ---------------------------------------------------------------------------------------------
# Marks, EOM-1 proxy and C1
# ---------------------------------------------------------------------------------------------


def daily_marks(root: Root) -> pd.DataFrame:
    """15:00 closes (bar 14:59) by session with the within-contract return (ruling 17).

    Returns:
        Indexed by session: ``iid``, ``price``, ``ret`` (NaN on a contract change, i.e. a roll),
        ``roll`` (bool).
    """
    m = root.closes[BAR_1500].sort_index()
    same = m["iid"].eq(m["iid"].shift(1))
    ret = (m["price"] / m["price"].shift(1) - 1.0).where(same)
    roll = ~same
    roll.iloc[0] = False
    return m.assign(ret=ret, roll=roll.to_numpy())


def path_pnl(marks: pd.DataFrame, pos: np.ndarray, rt: float) -> pd.DataFrame:
    """Daily P&L of a position path on the marks.

    Args:
        marks: ``daily_marks`` frame (n rows).
        pos: units held over each session's return (pos[k] earns ret[k]); decided at mark k-1.
        rt: round trip (two orders) per unit, yield bp.

    Returns:
        ``gross_bp``, ``cost_bp``, ``net_bp`` per session; orders at mark k cost
        |pos[k+1] - pos[k]| x rt / 2, booked on session k; a roll session held earns zero and
        pays one extra round trip (ruling 17). The position after the last mark is closed there.
    """
    n = len(marks)
    p = np.asarray(pos, dtype=float)
    ret = marks["ret"].to_numpy(dtype=float)
    roll = marks["roll"].to_numpy(dtype=bool)
    gross = np.where(np.isfinite(ret), p * ret * 1e4 / DURATION["ZN"], 0.0)
    nxt = np.append(p[1:], 0.0)
    cost = np.abs(nxt - p) * rt / 2.0 + np.where(roll, np.abs(p) * rt, 0.0)
    if n:
        cost[0] += abs(p[0]) * rt / 2.0  # the order that set pos[0] (none in practice)
    return pd.DataFrame(
        {"gross_bp": gross, "cost_bp": cost, "net_bp": gross - cost}, index=marks.index
    )


def eom1_proxy(marks: pd.DataFrame, rt: float) -> dict[str, pd.Series]:
    """EOM-1 H1 proxy: long ZN over the last three marked sessions of each month (ruling 16).

    Returns:
        ``mtm`` (daily net) and ``booked`` (each month's net on its last session).
    """
    days = list(marks.index)
    months = pd.Series([(d.year, d.month) for d in days])
    rank = months.groupby(months).cumcount(ascending=False).to_numpy()
    pos = (rank <= 2).astype(float)  # last three sessions' returns
    pnl = path_pnl(marks, pos, rt)
    booked = pnl["net_bp"].groupby(months.to_numpy()).transform("sum")
    booked = booked.where(rank == 0, 0.0)
    return {"mtm": pnl["net_bp"], "booked": pd.Series(booked.to_numpy(), index=marks.index)}


def cot_table(cot: pd.DataFrame) -> pd.DataFrame:
    """ZN legacy non-commercial net share of open interest with its release time (ruling 17).

    Returns:
        Indexed by report date (ascending): ``share``, ``zc`` (156-report z, current included,
        ddof 1) and ``release_at`` (UTC, 15:30 New York on ``cot_release_date``).
    """
    c = cot.loc[cot["code"].astype(str).str.zfill(6).eq(COT_CODE)].copy()
    c = c.assign(report=pd.to_datetime(c["report_date"]).dt.date).sort_values("report")
    if c["report"].duplicated().any():
        msg = "duplicate ZN COT report dates"
        raise ValueError(msg)
    share = (c["noncomm_long"] - c["noncomm_short"]) / c["open_interest"]
    r = share.rolling(C1_Z_N, min_periods=C1_Z_N)
    zc = (share - r.mean()) / r.std(ddof=1)
    rel = [
        datetime.combine(cot_release_date(d)[0], COT_RELEASE, tzinfo=NY).astimezone(ZoneInfo("UTC"))
        for d in c["report"]
    ]
    return pd.DataFrame(
        {
            "share": share.to_numpy(dtype=float),
            "zc": zc.to_numpy(dtype=float),
            "release_at": pd.DatetimeIndex(rel),
        },
        index=pd.Index(c["report"].to_numpy(), name="report"),
    )


def cot_asof(cot: pd.DataFrame, at: pd.Timestamp) -> int:
    """Row of the latest report released at or before ``at`` (UTC); -1 when none."""
    rel = pd.DatetimeIndex(cot["release_at"]).as_unit("ns").asi8
    run = np.maximum.accumulate(rel)
    return int(np.searchsorted(run, pd.Timestamp(at).as_unit("ns").value, side="right")) - 1


def trend_features(marks: pd.DataFrame) -> pd.DataFrame:
    """S = sum of signs of the 21/63/126-session return sums, vol10 and its 63-session median."""
    r = marks["ret"].fillna(0.0)
    score = sum(np.sign(r.rolling(k, min_periods=k).sum()) for k in (21, 63, 126))
    vol = r.rolling(10, min_periods=10).std(ddof=1)
    med = vol.rolling(63, min_periods=63).median()
    return pd.DataFrame({"S": score, "vol10": vol, "vol_med": med}, index=marks.index)


def c1_side(score: float, zc: float, vol: float, med: float) -> float:
    """CTACRD-1 H1: -1 on S = +3, zc >= 1.5, vol10 > median; +1 on the mirror; else 0."""
    if not all(math.isfinite(x) for x in (score, zc, vol, med)) or vol <= med:
        return 0.0
    if score == 3 and zc >= C1_ZC:
        return -1.0
    if score == -3 and zc <= -C1_ZC:
        return 1.0
    return 0.0


def c1_triggers(marks: pd.DataFrame, cot: pd.DataFrame) -> pd.DataFrame:
    """Monday decisions: mark index, side and the inputs used (features of the previous mark).

    Returns:
        One row per Monday mark from the second mark on: ``k`` (mark index of the Monday),
        ``session``, ``side``, ``feature_session`` (last marked session before Monday),
        ``report`` (COT report date used, None when none).
    """
    feat = trend_features(marks)
    days = list(marks.index)
    rows = []
    for k in range(1, len(days)):
        d = days[k]
        if d.weekday() != MONDAY:
            continue
        at = pd.Timestamp(datetime.combine(d, time(15, 0), tzinfo=NY)).tz_convert("UTC")
        i = cot_asof(cot, at)
        f = feat.iloc[k - 1]
        zc = float(cot["zc"].iloc[i]) if i >= 0 else math.nan
        rows.append(
            {
                "k": k,
                "session": d,
                "feature_session": days[k - 1],
                "report": cot.index[i] if i >= 0 else None,
                "side": c1_side(float(f["S"]), zc, float(f["vol10"]), float(f["vol_med"])),
            }
        )
    return pd.DataFrame(rows)


def c1_path(n: int, trig: pd.DataFrame) -> np.ndarray:
    """Position over each mark's return: a trigger at mark k holds k+1..k+10; restarts overwrite."""
    pos = np.zeros(n)
    for k, s in zip(trig["k"], trig["side"], strict=True):
        if s != 0:
            pos[k + 1 : k + 1 + C1_HOLD] = s
    return pos


def c1_trades(marks: pd.DataFrame, pos: np.ndarray, pnl: pd.DataFrame, rt: float) -> pd.DataFrame:
    """Blocks of equal nonzero position: entry session (mark before the block), gross and net.

    Net = gross - one round trip - one extra round trip per roll held (ruling 17).
    """
    days = list(marks.index)
    rows = []
    k = 0
    n = len(pos)
    while k < n:
        if pos[k] == 0:
            k += 1
            continue
        j = k
        while j + 1 < n and pos[j + 1] == pos[k]:
            j += 1
        gross = float(pnl["gross_bp"].iloc[k : j + 1].sum())
        rolls = int(marks["roll"].iloc[k : j + 1].sum())
        rows.append(
            {
                "entry": days[k - 1] if k > 0 else days[k],
                "exit": days[j],
                "side": float(pos[k]),
                "gross_bp": gross,
                "rolls": rolls,
                "net_bp": gross - rt * (1 + rolls),
            }
        )
        k = j + 1
    return pd.DataFrame(rows, columns=["entry", "exit", "side", "gross_bp", "rolls", "net_bp"])


def c1_stats(name: str, trades: pd.DataFrame, daily: pd.Series, rt: float) -> dict[str, Any]:
    """C1 statistics in one window: floored daily t, per-trade stats, by year, sides."""
    a, b = WINDOWS[name]
    tr = trades.loc[[a <= d <= b for d in trades["entry"]]] if len(trades) else trades
    net = tr["net_bp"].to_numpy(dtype=float) if len(tr) else np.array([])
    g = tr["gross_bp"].to_numpy(dtype=float) if len(tr) else np.array([])
    side = tr["side"].to_numpy(dtype=float) if len(tr) else np.array([])
    dn = daily.to_numpy(dtype=float)
    years = [d.year for d in daily.index]
    entry_years = [d.year for d in tr["entry"]] if len(tr) else []
    by_year = {
        str(y): {"sum_net_bp": float(s), "trades": entry_years.count(int(y))}
        for y, s in pd.Series(dn).groupby(years).sum().items()
    }
    sub = {}
    for lab, (y0, y1) in SUBPERIODS.items():
        s = np.array([y0 <= y <= y1 for y in years], dtype=bool)
        sub[lab] = {"n": int(s.sum()), "net_bp": _mean(dn[s])}  # daily mean
    n = len(tr)
    per_year = n / span_years(name, nowcast=False)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    n4 = per_year * VAL_YEARS
    sides = {
        lab: {
            "n": int((side == sv).sum()),
            "net_bp": _mean(net[side == sv]),
            "gross_bp": _mean(g[side == sv]),
        }
        for lab, sv in (("long", 1.0), ("short", -1.0))
    }
    return {
        "trades": n,
        "trades_per_year": per_year,
        "gross_bp": _mean(g),
        "net_bp": _mean(net),
        "t_net": floored_t(dn),
        "t_kind": "floored daily: max(iid, NW10, NW21)",
        "t_net_iid_per_trade": iid_t(net),
        "t_gross_iid_per_trade": iid_t(g),
        "sessions": len(dn),
        "active_sessions": int((dn != 0).sum()),
        "rolls_held": int(tr["rolls"].sum()) if n else 0,
        "sd_net_bp": sd,
        "hit_rate_net": float((net > 0).mean()) if n else math.nan,
        "gross_ge_3x_rt": bool(n and _mean(g) >= GROSS_MULTIPLE * rt),
        "top5_share": top_share(net),
        "net_ex_best5_bp": ex_best(net),
        "by_year": by_year,
        "sides": sides,
        "subperiods": sub,
        "val_mde_bp": MDE_Z * sd / math.sqrt(n4) if n > 1 and n4 > 0 else math.nan,
    }


# ---------------------------------------------------------------------------------------------
# Card rules
# ---------------------------------------------------------------------------------------------


def n1_rule(*, head: bool = False, next_day: Root | None = None) -> Rule:
    """N1: side from the core (or headline) surprise, 08:44 close to the 15:00 close.

    ``next_day``: exit at the next session's 15:00 close of that root (S1).
    """

    def rule(row: pd.Series) -> Signal | str:
        side = surprise_side(float(row["s_head" if head else "s_core"]))
        if side == 0:
            return "no_signal"
        r: date = row["release"]
        exit_day = r
        if next_day is not None:
            nxt = neighbour(next_day, r, +1)
            if nxt is None:
                return "no_next_session"
            exit_day = nxt
        return side, (r, BAR_0844), (exit_day, BAR_1500)

    return rule


def n2_rule(zn: Root, *, disagree: bool) -> Rule:
    """N2: core-surprise direction on days the first reaction disagreed (H1) or agreed (S1)."""

    def rule(row: pd.Series) -> Signal | str:
        side = surprise_side(float(row["s_core"]))
        if side == 0:
            return "no_signal"
        r: date = row["release"]
        react = reaction(zn, r)
        if not math.isfinite(react):
            return "dropped_missing_reaction_bar"
        if react == 0:
            return "zero_reaction"
        # side = -sign(s_core); disagree = reaction has the sign of s_core = -side.
        is_dis = np.sign(react) == -side
        if is_dis != disagree:
            return "other_class"
        return side, (r, BAR_0844), (r, BAR_1500)

    return rule


def n3_rule(zn: Root, vint: pd.DataFrame, *, core: bool, inclusive: bool = True) -> Rule:
    """N3: nowcast minus the three-release trend at the 15:00 close of the session before."""
    meas, trend, thr = ("core_cpi", "core_trend", G_CORE) if core else ("cpi", "head_trend", G_HEAD)

    def rule(row: pd.Series) -> Signal | str:
        r: date = row["release"]
        prev = neighbour(zn, r, -1)
        if prev is None:
            return "no_previous_session"
        if not math.isfinite(float(row[trend])):
            return "short_trend_history"
        now = nowcast_asof(vint, str(row["target"]), meas, prev, inclusive=inclusive)
        side = gap_side(now - float(row[trend]), thr)
        if side == 0:
            return "no_signal"
        return side, (prev, BAR_1500), (r, BAR_1500)

    return rule


def n3_gaps(ev: pd.DataFrame, zn: Root, vint: pd.DataFrame) -> pd.DataFrame:
    """N3 diagnostic inputs per event: g (head and core) and the surprises (no prices)."""
    rows = []
    for _, row in ev.iterrows():
        prev = neighbour(zn, row["release"], -1)
        if prev is None:
            continue
        gh = nowcast_asof(vint, row["target"], "cpi", prev, inclusive=True) - row["head_trend"]
        gc = nowcast_asof(vint, row["target"], "core_cpi", prev, inclusive=True) - row["core_trend"]
        rows.append(
            {
                "release": row["release"],
                "g_head": gh,
                "g_core": gc,
                "s_head": row["s_head"],
                "s_core": row["s_core"],
            }
        )
    return pd.DataFrame(rows)


def n0_regression(ev: pd.DataFrame, zn: Root, fomc: frozenset[date]) -> dict[str, Any]:
    """N0 per window: ZN 08:29-08:44 yield change on s_core and s_head, HC1 (ruling 13)."""
    out: dict[str, Any] = {}
    for name in WINDOWS:
        counts: dict[str, int] = {}
        ys, xs = [], []
        for _, row in ev.iterrows():
            if window_of(row["release"], nowcast=True) != name:
                continue
            counts["events"] = counts.get("events", 0) + 1
            why = excluded(zn, row["release"], fomc)
            if why is not None:
                counts[f"excluded_{why}"] = counts.get(f"excluded_{why}", 0) + 1
                continue
            r = reaction(zn, row["release"])
            if not math.isfinite(r):
                counts["dropped_missing_bar"] = counts.get("dropped_missing_bar", 0) + 1
                continue
            ys.append(-1e4 * r / DURATION["ZN"])
            xs.append([row["s_core"], row["s_head"]])
        fit = hc1_ols(np.array(ys), np.array(xs))
        out[name] = {
            "counts": counts,
            "terms": ["const", "s_core", "s_head"],
            **fit,
            "corr_s_core_s_head": float(np.corrcoef(np.array(xs).T)[0, 1]),
        }
    d = out["development"]
    usable = (d["coef"][1] > 0 and d["t_hc1"][1] >= T_GATE) or d["r2"] >= 0.10
    out["usable_in_development"] = bool(usable)
    return out


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, bool | np.bool_):
        return bool(obj)
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 4)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, date):
        return obj.isoformat()
    return obj


def trial_row(
    cand: str, sample: str, st: Mapping[str, Any], code: str, verdict: str
) -> dict[str, Any]:
    """One trials row per variant and sample (field set of ``research/signals/L0/trials.jsonl``)."""
    t = float(st["t_net"])
    ok = math.isfinite(t)
    note = (
        f"L0 batch 30; trades {st['trades']}, gross {st['gross_bp']:.3f} bp, net "
        f"{st['net_bp']:.3f} bp per trade (yield bp at USD 3k DV01); t = {st['t_kind']}; "
        f"{verdict}"
    )
    return {
        "candidate_id": cand,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": "t_net",
        "value": round(t, 6) if ok else 0.0,
        "unit": "t",
        "n_obs": int(st["trades"]),
        "cost_id": COST_ID,
        "code": code,
        "status": "ok" if ok else "failed",
        "note": note if ok else note + "; t undefined (fewer than 3 trades), value set to 0",
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One evaluated event variant."""

    cand: str
    root: Root
    rule: Rule
    diagnostic: bool = False


def event_arm(
    arm: Arm, ev: pd.DataFrame, ctx: Mapping[str, Any]
) -> tuple[dict[str, Any], list[Trade]]:
    """Trades, per-window stats, L0 gates and book admission of one event arm."""
    rt = ctx["rt"][arm.root.name]
    trades, counts = run_events(ev, arm.root, arm.rule, ctx["fomc"], rt)
    stats = {w: trade_stats(trades, w, nowcast=True) for w in WINDOWS}
    gates = l0_gates(stats["development"])
    daily = booked_daily(trades, ctx["sessions"])
    adm = admission(daily, stats["development"]["t_net"], ctx["eom"])
    return {"counts": counts, "stats": stats, "l0": gates, "admission": adm}, trades


def subset_stats(trades: Sequence[Trade], keep: Callable[[Trade], bool]) -> dict[str, Any]:
    """Per-window stats of the trades selected by ``keep``."""
    sel = [t for t in trades if keep(t)]
    return {w: trade_stats(sel, w, nowcast=True) for w in WINDOWS}


def main() -> int:
    """Read the extract, screen every card and write results.json and trials.jsonl."""
    manifest = json.loads((DATA_DIR / "MANIFEST.json").read_text())
    if "batch 30" not in manifest["study"]:
        msg = f"USTALPHA_DATA_DIR is not the l0b30 extract: {DATA_DIR}"
        raise RuntimeError(msg)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cost = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    rt = {r: cost[r].round_trip_bp(DECISION_K) for r in ROOTS}
    rolls = pd.read_parquet(DATA_DIR / "rolls.parquet")
    roots = {r: build_root(r, read_bars(r), rolls) for r in ROOTS}
    zn, zt = roots["ZN"], roots["ZT"]
    cal = DATA_DIR / "calendars"
    fomc = fomc_days(pd.read_csv(cal / "fomc_dates.csv"))
    vint = pd.read_csv(cal / "clevelandfed_nowcast_vintages.csv")
    vint = vint.assign(vintage_date=pd.to_datetime(vint["vintage_date"]).dt.date)
    ev = cpi_events(pd.read_csv(cal / "clevelandfed_nowcast_releases.csv"), vint)
    bls = pd.read_csv(cal / "us_bls_0830.csv")
    bls_cpi = set(pd.to_datetime(bls.loc[bls["event"].eq("cpi"), "date"]).dt.date)
    check = ev.loc[[r <= date(2022, 12, 31) for r in ev["release"]], "release"]
    marks = daily_marks(zn)
    eom = eom1_proxy(marks, rt["ZN"])
    ctx = {"rt": rt, "fomc": fomc, "sessions": list(marks.index), "eom": eom}
    log: list[dict[str, Any]] = []

    # N0
    n0 = n0_regression(ev, zn, fomc)
    for w in WINDOWS:
        f = n0[w]
        ok = math.isfinite(f["t_hc1"][1])
        log.append(
            {
                "candidate_id": "NOWCPI-0/D0/reg",
                "run_id": RUN_ID,
                "sample": w,
                "metric": "t_s_core_hc1",
                "value": round(f["t_hc1"][1], 6) if ok else 0.0,
                "unit": "t",
                "n_obs": int(f["n"]),
                "cost_id": COST_ID,
                "code": code,
                "status": "ok" if ok else "failed",
                "note": f"L0 batch 30 N0 diagnostic: ZN 08:29-08:44 yield bp on s_core, "
                f"s_head; coef s_core {f['coef'][1]:.3f} bp/pp, s_head "
                f"{f['coef'][2]:.3f}, HC1 t s_head {f['t_hc1'][2]:.2f}, R2 "
                f"{f['r2']:.3f}; proxy usable in development: "
                f"{n0['usable_in_development']}",
            }
        )
    proxy_ok = n0["usable_in_development"]

    arms = {
        "NOWCPI-1": [
            Arm(cand="NOWCPI-1/H1/zn", root=zn, rule=n1_rule()),
            Arm(cand="NOWCPI-1/S1/next", root=zn, rule=n1_rule(next_day=zn)),
            Arm(cand="NOWCPI-1/S2/zt", root=zt, rule=n1_rule()),
            Arm(cand="NOWCPI-1/D1/head", root=zn, rule=n1_rule(head=True), diagnostic=True),
        ],
        "NOWCPI-2": [
            Arm(cand="NOWCPI-2/H1/fade", root=zn, rule=n2_rule(zn, disagree=True)),
            Arm(cand="NOWCPI-2/S1/agree", root=zn, rule=n2_rule(zn, disagree=False)),
        ],
        "NOWCPI-3": [
            Arm(cand="NOWCPI-3/H1/pre", root=zn, rule=n3_rule(zn, vint, core=False)),
            Arm(cand="NOWCPI-3/S1/core", root=zn, rule=n3_rule(zn, vint, core=True)),
            Arm(
                cand="NOWCPI-3/D1/lag",
                root=zn,
                rule=n3_rule(zn, vint, core=False, inclusive=False),
                diagnostic=True,
            ),
        ],
    }
    cards: dict[str, Any] = {}
    trades_of: dict[str, list[Trade]] = {}
    for card, lst in arms.items():
        res: dict[str, Any] = {}
        for arm in lst:
            out, trades = event_arm(arm, ev, ctx)
            trades_of[arm.cand] = trades
            if card in {"NOWCPI-1", "NOWCPI-2"} and not proxy_ok:
                out["flag"] = "proxy failed"
            res[arm.cand] = out
            for w in WINDOWS:
                verdict = (
                    f"diagnostic; L0 {out['l0']['verdict']}"
                    if arm.diagnostic
                    else f"L0 {out['l0']['verdict']}; book candidate "
                    f"{out['admission']['book_candidate']}"
                )
                log.append(trial_row(arm.cand, w, out["stats"][w], code, verdict))
        main_arms = [a.cand for a in lst if not a.diagnostic]
        res["holm"] = {
            w: holm({c: res[c]["stats"][w]["t_net"] for c in main_arms}) for w in WINDOWS
        }
        cards[card] = res

    # N1 diagnostics: agree / disagree split of the H1 trades by the first reaction
    def react_class(t: Trade) -> str:
        r = reaction(zn, t.entry_day)
        if not math.isfinite(r) or r == 0:
            return "none"
        return "disagree" if np.sign(r) == -t.side else "agree"

    h1 = trades_of["NOWCPI-1/H1/zn"]
    cards["NOWCPI-1"]["diagnostics"] = {
        k: subset_stats(h1, lambda t, k=k: react_class(t) == k)
        for k in ("agree", "disagree", "none")
    }
    gaps = n3_gaps(ev, zn, vint)
    diag3 = {}
    for w in WINDOWS:
        g = gaps.loc[[window_of(d, nowcast=True) == w for d in gaps["release"]]].dropna()
        diag3[w] = {
            "n": len(g),
            "corr_g_head_s_head": float(g["g_head"].corr(g["s_head"])),
            "corr_g_core_s_core": float(g["g_core"].corr(g["s_core"])),
            "hit_sign_g_head_s_head": float((np.sign(g["g_head"]) == np.sign(g["s_head"])).mean()),
        }
    cards["NOWCPI-3"]["diagnostics"] = diag3

    # C1
    cot = cot_table(pd.read_csv(DATA_DIR / "cot_legacy_positions.csv", dtype={"code": str}))
    trig = c1_triggers(marks, cot)
    pos = c1_path(len(marks), trig)
    pnl = path_pnl(marks, pos, rt["ZN"])
    c1t = c1_trades(marks, pos, pnl, rt["ZN"])
    daily = split_windows(pnl["net_bp"], nowcast=False)
    c1 = {w: c1_stats(w, c1t, daily[w], rt["ZN"]) for w in WINDOWS}
    for w in WINDOWS:
        a, b = WINDOWS[w]
        sel = trig.loc[[a <= d <= b for d in trig["session"]]]
        c1[w]["mondays"] = len(sel)
        c1[w]["signals"] = int((sel["side"] != 0).sum())
        c1[w]["signals_long"] = int((sel["side"] > 0).sum())
        c1[w]["mondays_without_cot"] = int(sel["report"].isna().sum())
    c1_gates = l0_gates(c1["development"])
    c1_adm = admission(daily, c1["development"]["t_net"], eom)
    cards["CTACRD-1"] = {"CTACRD-1/H1/fade10": {"stats": c1, "l0": c1_gates, "admission": c1_adm}}
    c1_verdict = f"L0 {c1_gates['verdict']}; book candidate {c1_adm['book_candidate']}"
    log.extend(trial_row("CTACRD-1/H1/fade10", w, c1[w], code, c1_verdict) for w in WINDOWS)

    results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "extract": EXTRACT,
        "code_sha256": code,
        "windows": {k: [a.isoformat(), b.isoformat()] for k, (a, b) in WINDOWS.items()},
        "nowcast_development_start": NOWCAST_DEV_START.isoformat(),
        "units": "yield bp per trade at USD 3k DV01 (ZT 1.9, ZN 6.3 duration proxies); net = "
        "gross minus two desk-v1 orders",
        "data_checks": {
            "cpi_events": len(ev),
            "cpi_events_by_window": {
                w: sum(window_of(d, nowcast=True) == w for d in ev["release"]) for w in WINDOWS
            },
            "release_dates_to_2022_not_in_bls_cpi": int(sum(d not in bls_cpi for d in check)),
            "nowcast_rebuilt_from_vintages": True,
            "zn_early_close_sessions": len(zn.early),
            "eom1_proxy_dev_mean_net_bp": float(
                split_windows(eom["mtm"], nowcast=False)["development"].mean()
            ),
        },
        "NOWCPI-0": n0,
        **cards,
    }
    (OUT / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(json.dumps(row) + "\n" for row in log)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
