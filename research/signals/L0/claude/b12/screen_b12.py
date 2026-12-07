"""L0 batch 12 screen (Claude): J1 GAP-1 and J2 HOL-1 on the extract ``l0b11``.

Cards and fixed rules: ``research/signals/L0/batch_2026-12-07_b12_clocks.md``. Development sessions
only (2010-06-07..2018-12-31; the loader refuses anything else). Run from the repo root::

    USTALPHA_DATA_DIR=$PWD/data/studies/l0b11 uv run --locked python \
        research/signals/L0/claude/b12/screen_b12.py

Writes ``results.json``, ``trials.jsonl`` and two figures next to this file: aggregates only, no
price levels, no cost parameters, no trade ledger.

Clock. Bars are stamped at their UTC start and named by their New York start minute, as the cards
do ("the 08:20 bar" starts 08:20 and closes 08:21). A bar is known at its close. Each root keeps
the front contract of ``rolls.parquet`` and only bars whose New York date is the session date and
that start at or after 08:00 (the previous evening and the early morning are never used).
``price[s, m]`` is the close of the bar starting at minute ``m`` of session ``s`` (NaN when that
minute has no bar); a named bar that is missing makes the trade skip (counted), never a fill at
another minute.

J1 GAP-1. A session ``s`` is a closure session when the calendar day before it had no ZN bar
starting between 08:20 and 15:00 (the card's parenthesis "Mondays and the first session after a
holiday" and its count of about 470 fix this reading of "previous weekday"; read literally,
Mondays would drop out). Gap ``g(s)``: yield change from the close of the last bar starting at or
before 15:00 of the previous session with New York bars to the close of ``s``'s 08:20 bar, in the
traded root; skipped (counted) when the two bars are different contracts or a vendor gap day lies
between them. Threshold: median ``|g|`` of the previous 250 sessions with a defined gap (every
kind, strictly before ``s``). Fade: futures side ``sign(g)`` (yields rose -> buy), from the close of
the 08:21 bar to the close of the 11:00 bar (15:00 in variant d).

J2 HOL-1. A session is an event when its next weekday has no ZN bar starting 08:20-15:00 (a full
closure) or its last ZN bar starts before 15:00 (an early close). Long from the close of the 08:21
bar to the close of the session's last bar starting at or before 15:00.

Units and costs. Gross yield bp = side x (exit / entry - 1) x 1e4 / duration (engine proxies; ZT
1.9 is listed but unused). Net = gross - two desk-v1 orders at USD 3k DV01 (``desk_cost.toml``,
never written out). Stress = one tick + USD 2.50 per contract per round trip, contracts = 3000 /
contract DV01 at the entry price. NW t: lag 5 on the trade series in time order.
"""

import hashlib
import json
import math
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta.engine import DURATION as ENGINE_DURATION

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261207"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
EPOCH: Final = date(1970, 1, 1)
DECISION_K: Final = 3.0  # USD k DV01 per order
DURATION: Final[dict[str, float]] = {**ENGINE_DURATION, "ZT": 1.9}
POINT_USD: Final = 1000.0  # ZF, ZN, ZB: USD per point per contract
TICK: Final[dict[str, float]] = {"ZF": 1 / 128, "ZN": 1 / 64, "ZB": 1 / 32}  # CME outright ticks
FEE_USD_RT: Final = 2.50
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
REGIMES: Final[dict[str, tuple[int, int]]] = {"2010-15": (2010, 2015), "2016-18": (2016, 2018)}
NW_LAG: Final = 5
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
VALIDATION_YEARS: Final = 4.0  # validation window 2019-01-01..2022-12-31
MDE_Z: Final = 2.0  # PROCESS section 1 (decides)
MDE_Z_POWER: Final = 2.8  # 80 percent power, two-sided 5 percent (the cards' power notes)
Z95: Final = NormalDist().inv_cdf(0.975)
MED_WIN: Final = 250
DAY_MIN: Final = 1440
FIRST_MIN: Final = 8 * 60  # bars starting before 08:00 are never used by either card
M0820: Final = 8 * 60 + 20
M0821: Final = M0820 + 1
M0822: Final = M0820 + 2
M1100: Final = 11 * 60
M1500: Final = 15 * 60
STEP: Final = 15
MIN_NS: Final = 60_000_000_000

# Treasury roots (ZT ZF ZN ZB) have no bar on this NFP Friday while ES, CL, 6E, GE trade: a vendor
# gap, not a closure. A gap spanning it and an "eve" before it are skipped and counted.
DATA_GAPS: Final = frozenset({date(2014, 10, 3)})
# Holiday sessions that trade until 13:00 New York in every other year but are absent from the
# whole GLBX extract in 2013-14 (every root empty): a closure or a vendor gap, not decidable here.
# The cards' rule is applied to the bars as they are; a sensitivity treats these days as open.
ABSENT_HOLIDAYS: Final = frozenset(
    date.fromisoformat(d)
    for d in (
        "2013-01-21",
        "2013-02-18",
        "2013-05-27",
        "2013-07-04",
        "2013-09-02",
        "2013-11-28",
        "2014-01-20",
        "2014-02-17",
    )
)


def eday(d: date) -> int:
    """Days since 1970-01-01."""
    return (d - EPOCH).days


def from_eday(k: int) -> date:
    """Inverse of ``eday``."""
    return EPOCH + timedelta(days=int(k))


# ---------------------------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """Front-contract one-minute bars of one root on their own session date, sorted by start."""

    start_ns: IntArray  # UTC ns of the bar start
    day: IntArray  # session date, epoch days
    minute: IntArray  # New York start minute of the session date (0..1439)
    close: FloatArray
    iid: IntArray


def load_bars(root: str) -> Bars:
    """Front-contract bars of ``root`` (front id from ``rolls.parquet``), development only.

    Raises:
        ValueError: when the extract holds sessions outside development.
    """
    df = pd.read_parquet(
        DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet",
        columns=["ts", "session_date", "instrument_id", "close"],
    )
    day = np.asarray(df["session_date"], dtype="datetime64[D]").astype(np.int64)
    if day.min() < eday(DEV_START) or day.max() > eday(DEV_END):
        msg = f"{root}: sessions outside development in the extract"
        raise ValueError(msg)
    rolls = pd.read_parquet(DATA_DIR / "rolls.parquet")
    rolls = rolls.loc[rolls["root"] == root]
    front = pd.Series(
        rolls["front_id"].to_numpy(dtype=float),
        index=np.asarray(rolls["session_date"], dtype="datetime64[D]").astype(np.int64),
    )
    want = front.reindex(day).to_numpy(dtype=float)
    iid = df["instrument_id"].to_numpy().astype(np.int64)
    start = pd.DatetimeIndex(df["ts"]).as_unit("ns")
    local = start.tz_convert(NY).tz_localize(None).as_unit("ns").asi8 // MIN_NS
    minute = local - day * DAY_MIN
    keep = (iid == want) & (minute >= FIRST_MIN) & (minute < DAY_MIN)
    order = np.argsort(start.asi8[keep], kind="stable")
    return Bars(
        start_ns=start.asi8[keep][order],
        day=day[keep][order],
        minute=minute[keep][order].astype(np.int64),
        close=df["close"].to_numpy(dtype=float)[keep][order],
        iid=iid[keep][order],
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Table:
    """One root's sessions x New York start minutes (raw closes, NaN where no bar)."""

    days: IntArray
    price: FloatArray  # (n_sessions, 1440)
    iid: IntArray  # front contract of each session


def build_table(b: Bars) -> Table:
    """Scatter bars onto the session x minute table.

    Raises:
        ValueError: on two bars at one minute or two contracts in one session.
    """
    days = np.unique(b.day)
    s = np.searchsorted(days, b.day)
    flat = s * DAY_MIN + b.minute
    if np.any(np.diff(flat) <= 0) and len(np.unique(flat)) != len(flat):
        msg = "two bars at the same session minute"
        raise ValueError(msg)
    price = np.full((len(days), DAY_MIN), np.nan)
    price.ravel()[flat] = b.close
    order = np.argsort(s, kind="stable")
    ss, ii = s[order], b.iid[order]
    if np.any((np.diff(ss) == 0) & (np.diff(ii) != 0)):
        msg = "two contracts in one session"
        raise ValueError(msg)
    hi = ii[np.searchsorted(ss, np.arange(len(days)))]
    return Table(days=days, price=price, iid=hi)


def ffill_rows(a: FloatArray) -> FloatArray:
    """Forward-fill NaN along axis 1 (each row on its own; leading NaN stay NaN)."""
    ok = np.isfinite(a)
    idx = np.where(ok, np.arange(a.shape[1])[None, :], 0)
    np.maximum.accumulate(idx, axis=1, out=idx)
    rows = np.arange(a.shape[0])[:, None]
    out = a[rows, idx]
    out[~ok[rows, idx]] = np.nan
    return out


def last_bar_at_or_before(price: FloatArray, hi: int) -> IntArray:
    """Per session: start minute of the last bar starting at or before ``hi`` (-1 if none)."""
    ok = np.isfinite(price[:, : hi + 1])
    rev = ok[:, ::-1]
    pos = hi - rev.argmax(axis=1)
    return np.where(ok.any(axis=1), pos, -1).astype(np.int64)


def has_ny_bars(price: FloatArray) -> BoolArray:
    """Per session: at least one bar starting 08:20-15:00 New York."""
    return np.isfinite(price[:, M0820 : M1500 + 1]).any(axis=1)


# ---------------------------------------------------------------------------------------------
# J1 GAP-1: decisions
# ---------------------------------------------------------------------------------------------

GAP_OK: Final = 0
GAP_NO_0820: Final = 1
GAP_NO_PREV: Final = 2
GAP_ROLL: Final = 3
GAP_DATA: Final = 4
GAP_STATUS: Final = ("ok", "no_0820_bar", "no_previous_session", "roll_inside_gap", "vendor_gap")


@dataclass(frozen=True, slots=True, kw_only=True)
class GapDecisions:
    """Per session of one root: closure flag, gap (yield bp), threshold and fade side."""

    closure: BoolArray
    g_bp: FloatArray
    status: IntArray
    med_bp: FloatArray  # median |g| of the previous 250 defined gaps (NaN before 250)
    side: FloatArray  # futures side of the filtered fade: sign(g) when |g| >= med, else 0


def closure_flags(days: IntArray, zn_ny_days: frozenset[int]) -> BoolArray:
    """Closure session: the calendar day before had no ZN bar starting 08:20-15:00."""
    return np.asarray([int(d) - 1 not in zn_ny_days for d in days.tolist()], dtype=bool)


def gaps(tab: Table, duration: float, gap_days: frozenset[int]) -> tuple[FloatArray, IntArray]:
    """Gap of each session in yield bp and its status code (``GAP_*``).

    The reference is the close of the last bar starting at or before 15:00 of the previous session
    with a bar 08:20-15:00; the gap ends at the close of the session's own 08:20 bar.
    """
    ny = has_ny_bars(tab.price)
    ny_idx = np.flatnonzero(ny)
    n = len(tab.days)
    pos = np.searchsorted(ny_idx, np.arange(n)) - 1
    prev = np.where(pos >= 0, ny_idx[np.clip(pos, 0, None)], -1)
    pc = np.clip(prev, 0, None)
    ref = tab.price[pc, last_bar_at_or_before(tab.price, M1500)[pc]]
    c0820 = tab.price[:, M0820]
    gd = np.asarray(sorted(gap_days), dtype=np.int64)
    gap_between = np.searchsorted(gd, tab.days, side="left") - np.searchsorted(
        gd, tab.days[pc], side="right"
    )
    status = np.select(
        [~np.isfinite(c0820), prev < 0, tab.iid[pc] != tab.iid, gap_between > 0],
        [GAP_NO_0820, GAP_NO_PREV, GAP_ROLL, GAP_DATA],
        default=GAP_OK,
    ).astype(np.int64)
    g = np.where(status == GAP_OK, -(c0820 / ref - 1.0) * 1e4 / duration, np.nan)
    return g, status


def prior_median_abs(g: FloatArray, window: int = MED_WIN) -> FloatArray:
    """Per session: median |g| over the previous ``window`` sessions with a defined gap.

    Strictly causal: the value at a session uses gaps of earlier sessions only; NaN until
    ``window`` earlier gaps exist and on sessions without a gap.
    """
    fin = np.flatnonzero(np.isfinite(g))
    a = pd.Series(np.abs(g[fin])).rolling(window, min_periods=window).median().shift(1)
    out = np.full(len(g), np.nan)
    out[fin] = a.to_numpy(dtype=float)
    return out


def gap_decisions(
    tab: Table, duration: float, zn_ny_days: frozenset[int], gap_days: frozenset[int]
) -> GapDecisions:
    """All J1 decisions of one root; every input is known at the close of the 08:20 bar."""
    g, status = gaps(tab, duration, gap_days)
    med = prior_median_abs(g)
    take = np.isfinite(g) & np.isfinite(med) & (np.abs(g) >= med)
    side = np.where(take, np.sign(g), 0.0)
    return GapDecisions(
        closure=closure_flags(tab.days, zn_ny_days), g_bp=g, status=status, med_bp=med, side=side
    )


# ---------------------------------------------------------------------------------------------
# J2 HOL-1: events
# ---------------------------------------------------------------------------------------------


def next_weekday(d: int) -> int:
    """Next Monday-Friday after epoch day ``d``."""
    k = d + 1
    while from_eday(k).weekday() >= 5:
        k += 1
    return k


@dataclass(frozen=True, slots=True, kw_only=True)
class HolEvents:
    """Per ZN session: early close, eve of a full closure, and why a session cannot be decided."""

    days: IntArray
    early: BoolArray
    eve: BoolArray
    unknown_next: BoolArray  # next weekday lies after the extract
    vendor_gap_next: BoolArray  # next weekday is a vendor gap day


def hol_events(zn: Table, gap_days: frozenset[int], treat_open: frozenset[int]) -> HolEvents:
    """J2 events from ZN bar existence (an exchange-calendar fact known before the session).

    Args:
        zn: ZN table.
        gap_days: vendor gap days (an eve of one is not an event; counted).
        treat_open: days treated as trading (sensitivity for the 2013-14 absent holidays).
    """
    ny = has_ny_bars(zn.price)
    ny_days = frozenset(zn.days[ny].tolist()) | treat_open
    last_day = int(zn.days.max())
    last_min = last_bar_at_or_before(zn.price, DAY_MIN - 1)
    nxt = np.asarray([next_weekday(int(d)) for d in zn.days.tolist()], dtype=np.int64)
    unknown = (nxt > last_day) & ny
    vgap = np.isin(nxt, np.asarray(sorted(gap_days), dtype=np.int64)) & ny
    closed_next = np.asarray([int(k) not in ny_days for k in nxt.tolist()], dtype=bool)
    eve = ny & ~unknown & ~vgap & closed_next
    early = ny & (last_min < M1500)
    return HolEvents(days=zn.days, early=early, eve=eve, unknown_next=unknown, vendor_gap_next=vgap)


# ---------------------------------------------------------------------------------------------
# Trades
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeSet:
    """Trades of one variant (no prices kept)."""

    day: IntArray
    side: FloatArray
    gross_bp: FloatArray
    stress_bp: FloatArray  # stress round trip (tick + fees) in yield bp
    path_bp: FloatArray  # (n, k): cumulative side-adjusted yield bp at the path clocks
    path_min: IntArray  # minutes after the entry bar of each path clock
    skipped_missing_bar: int


def make_trades(
    tab: Table,
    ff: FloatArray,
    rows: IntArray,
    side: FloatArray,
    *,
    entry_min: int,
    exit_min: IntArray,
    duration: float,
    tick: float,
) -> TradeSet:
    """Fill at the close of the entry bar, exit at the close of each row's exit bar.

    Args:
        tab: the traded root.
        ff: ``tab.price`` forward-filled within each session (path clocks only).
        rows: session indices of the decisions (time order).
        side: futures side per decision (+1 long).
        entry_min: New York start minute of the entry bar.
        exit_min: start minute of each decision's exit bar.
        duration: duration proxy.
        tick: price tick (points).

    Returns:
        The trades; a decision whose entry or exit bar is missing is skipped and counted.
    """
    pe = tab.price[rows, entry_min]
    px = tab.price[rows, exit_min]
    ok = np.isfinite(pe) & np.isfinite(px) & (exit_min > entry_min)
    r, sd, pe, px, xm = rows[ok], side[ok], pe[ok], px[ok], exit_min[ok]
    gross = sd * (px / pe - 1.0) * 1e4 / duration
    dv01_contract = pe * POINT_USD * duration * 1e-4
    stress = tick / pe * 1e4 / duration + FEE_USD_RT / dv01_contract
    horizon = int(xm.max() - entry_min) if len(xm) else 0
    steps = np.asarray([*range(0, horizon, STEP), horizon], dtype=np.int64)
    clock = np.minimum(entry_min + steps[None, :], xm[:, None])
    path = sd[:, None] * (ff[r[:, None], clock] / pe[:, None] - 1.0) * 1e4 / duration
    path[:, -1] = gross  # the last clock is each trade's own exit
    return TradeSet(
        day=tab.days[r],
        side=sd,
        gross_bp=gross,
        stress_bp=stress,
        path_bp=path,
        path_min=steps,
        skipped_missing_bar=int((~ok).sum()),
    )


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_t(x: FloatArray, lag: int = NW_LAG) -> float:
    """Newey-West t of the mean (Bartlett weights); NaN under 3 values or zero variance."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 3:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def hac_slope(y: FloatArray, x: FloatArray, lag: int = NW_LAG) -> dict[str, float]:
    """OLS slope of y on x (with intercept), Newey-West t (Bartlett, ``lag``) and correlation."""
    ok = np.isfinite(x) & np.isfinite(y)
    xv, yv = x[ok], y[ok]
    n = len(xv)
    if n < 5:
        return {"n": n, "slope": math.nan, "t": math.nan, "corr": math.nan}
    xm = np.column_stack([np.ones(n), xv])
    xtx_inv = np.linalg.inv(xm.T @ xm)
    beta = xtx_inv @ xm.T @ yv
    u = yv - xm @ beta
    sc = xm * u[:, None]
    s = sc.T @ sc
    for k in range(1, min(lag, n - 1) + 1):
        gk = sc[k:].T @ sc[:-k]
        s += (1.0 - k / (lag + 1)) * (gk + gk.T)
    v = xtx_inv @ s @ xtx_inv
    return {
        "n": n,
        "slope": float(beta[1]),
        "t": float(beta[1] / math.sqrt(v[1, 1])),
        "corr": float(np.corrcoef(xv, yv)[0, 1]),
    }


def _mean(v: FloatArray) -> float:
    return float(v.mean()) if len(v) else math.nan


def years_of(days: IntArray) -> IntArray:
    """Calendar year of each epoch day."""
    return np.asarray([from_eday(int(d)).year for d in days.tolist()], dtype=np.int64)


def _block(g: FloatArray, net: FloatArray, m: BoolArray) -> dict[str, float]:
    return {
        "n": int(m.sum()),
        "gross_bp": _mean(g[m]),
        "net_bp": _mean(net[m]),
        "gross_t": nw_t(g[m]),
        "net_t": nw_t(net[m]),
    }


def concentration(net: FloatArray, gross: FloatArray, yrs: IntArray) -> dict[str, Any]:
    """PROCESS 2c: top-5 trades' share of net, best year, result without it, leave-one-year-out."""
    tot_net, tot_gross = float(net.sum()), float(gross.sum())
    top5 = float(np.sort(net)[::-1][:5].sum())
    top5_g = float(np.sort(gross)[::-1][:5].sum())
    uy = np.unique(yrs)
    by_year = {int(y): float(net[yrs == y].sum()) for y in uy.tolist()}
    best = max(by_year, key=lambda y: by_year[y]) if by_year else -1
    wo = yrs != best
    k1 = max(1, len(net) // 100)
    keep = np.argsort(net)[: len(net) - k1]
    return {
        "top5_share_of_net": top5 / tot_net if tot_net > 0 else math.nan,
        "top5_share_of_gross": top5_g / tot_gross if tot_gross > 0 else math.nan,
        "top5_note": "share undefined when the total is not positive",
        "best_year": best,
        "without_best_year": _block(gross, net, wo),
        "leave_one_year_out_net_bp_min": min(_mean(net[yrs != y]) for y in uy.tolist()),
        "leave_one_year_out_net_bp_max": max(_mean(net[yrs != y]) for y in uy.tolist()),
        "without_best_1pct_net_bp": _mean(net[keep]),
    }


def path_summary(t: TradeSet) -> list[dict[str, float]]:
    """Impulse path: mean cumulative gross (side-adjusted) at each 15-minute clock, 95% bands."""
    out = []
    for j, k in enumerate(t.path_min.tolist()):
        v = t.path_bp[:, j]
        v = v[np.isfinite(v)]
        m = _mean(v)
        se = float(v.std(ddof=1) / math.sqrt(len(v))) if len(v) > 1 else math.nan
        out.append(
            {
                "min_after_entry": k,
                "n": len(v),
                "mean_bp": m,
                "lo_bp": m - Z95 * se,
                "hi_bp": m + Z95 * se,
            }
        )
    return out


def stats(t: TradeSet, rt: float, span_years: float) -> dict[str, Any]:
    """Decision statistics of one trade set (``rt`` = desk round trip at 3k, never written).

    Args:
        t: trades in time order.
        rt: desk-v1 round trip at USD 3k DV01 per order (yield bp).
        span_years: calendar years over which the variant could trade (for the trade rate).

    Returns:
        Counts, gross and net with NW t on the trade series, sub-periods, regimes, years,
        concentration, stress, validation MDE.
    """
    g = t.gross_bp
    net = g - rt
    yrs = years_of(t.day)
    n = len(g)
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    rate = n / span_years if span_years > 0 else math.nan
    n_val = rate * VALIDATION_YEARS
    return {
        "trades": n,
        "share_long": float((t.side > 0).mean()) if n else math.nan,
        "gross_bp_per_trade": _mean(g),
        "net_bp_per_trade": _mean(net),
        "net_usd_per_trade": _mean(net) * 1000.0 * DECISION_K,
        "sd_bp_per_trade": sd,
        "gross_t": nw_t(g),
        "net_t": nw_t(net),
        "hit_rate_net": float((net > 0).mean()) if n else math.nan,
        "gross_over_round_trip": _mean(g) / rt,
        "stress_net_bp_per_trade": _mean(g - t.stress_bp),
        "stress_net_t": nw_t(g - t.stress_bp),
        "subperiods": {
            k: _block(g, net, (yrs >= a) & (yrs <= b)) for k, (a, b) in SUBPERIODS.items()
        },
        "regimes": {k: _block(g, net, (yrs >= a) & (yrs <= b)) for k, (a, b) in REGIMES.items()},
        "years": {str(y): _block(g, net, yrs == y) for y in np.unique(yrs).tolist()},
        "concentration": concentration(net, g, yrs) if n else {},
        "trades_per_year": rate,
        "expected_validation_trades": n_val,
        "validation_mde_bp": MDE_Z * sd / math.sqrt(n_val) if n > 1 else math.nan,
        "validation_mde_bp_80pct_power": (
            MDE_Z_POWER * sd / math.sqrt(n_val) if n > 1 else math.nan
        ),
        "impulse_path": path_summary(t),
        "skipped_missing_entry_or_exit_bar": t.skipped_missing_bar,
    }


def pass_rule(st: Mapping[str, Any]) -> dict[str, Any]:
    """The batch's pass rule on one statistics block."""
    subs = st["subperiods"]
    pos = sum(1 for v in subs.values() if v["n"] and v["net_bp"] > 0)
    late = subs["2016-18"]
    out: dict[str, Any] = {
        "net_t_ge_2": bool(st["net_t"] >= T_GATE),
        "sign_2_of_3": bool(pos >= 2),
        "positive_2016_18": bool(late["n"] > 0 and late["net_bp"] > 0),
        "gross_ge_3x_round_trip": bool(st["gross_over_round_trip"] >= GROSS_MULTIPLE),
        "validation_mde_le_dev_mean": bool(
            math.isfinite(st["validation_mde_bp"])
            and st["validation_mde_bp"] <= st["net_bp_per_trade"]
        ),
    }
    out["all_pass"] = all(out.values())
    out["subperiods_positive"] = pos
    return out


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def p_two_sided(t: float) -> float:
    """Normal two-sided p of a t statistic (1 when undefined)."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else 1.0


def span_years(days: IntArray) -> float:
    """Calendar years from the first to the last epoch day (inclusive)."""
    return (int(days.max()) - int(days.min()) + 1) / 365.25 if len(days) else math.nan


# ---------------------------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------------------------


class Trials:
    """Collects trials.jsonl rows."""

    def __init__(self, code: str) -> None:
        """Start an empty log for the code hash ``code``."""
        self.code = code
        self.rows: list[dict[str, Any]] = []

    def add(
        self, cand: str, metric: str, value: float, unit: str, *, n: int, note: str = ""
    ) -> None:
        """One number; a non-finite value is logged as status ``failed`` with value 0."""
        fin = math.isfinite(float(value))
        self.rows.append(
            {
                "candidate_id": cand,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": round(float(value), 6) if fin else 0.0,
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok" if fin else "failed",
                "note": note if fin else f"undefined value; {note}".rstrip("; "),
            }
        )

    def add_block(
        self, cand: str, st: Mapping[str, Any], rule: Mapping[str, Any], note: str = ""
    ) -> None:
        """The decision numbers of one variant."""
        n = int(st["trades"])
        for key, metric, unit in (
            ("net_t", "nw_t", "t"),
            ("trades", "trades", "count"),
            ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
            ("net_bp_per_trade", "net_bp_per_trade", "bp"),
            ("gross_t", "gross_nw_t", "t"),
            ("gross_over_round_trip", "gross_over_round_trip", "ratio"),
            ("stress_net_bp_per_trade", "stress_net_bp_per_trade", "bp"),
            ("validation_mde_bp", "validation_mde_bp", "bp"),
        ):
            self.add(cand, metric, st[key], unit, n=n, note=note)
        for name, v in st["subperiods"].items():
            self.add(cand, f"sub_{name}_net_bp_per_trade", v["net_bp"], "bp", n=int(v["n"]))
            self.add(cand, f"sub_{name}_gross_bp_per_trade", v["gross_bp"], "bp", n=int(v["n"]))
        conc = st["concentration"]
        if conc:
            self.add(cand, "top5_share_of_net", conc["top5_share_of_net"], "ratio", n=n)
            wo = conc["without_best_year"]
            self.add(
                cand,
                "net_bp_without_best_year",
                wo["net_bp"],
                "bp",
                n=int(wo["n"]),
                note=f"best year {conc['best_year']}",
            )
        fails = ", ".join(k for k, v in rule.items() if v is False)
        self.add(cand, "rule_all_pass", float(rule["all_pass"]), "pass", n=n, note=fails)


def clean(obj: Any) -> Any:
    """JSON-safe copy (NaN -> null, numpy scalars -> Python, floats rounded)."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [clean(v) for v in obj]
    if isinstance(obj, bool | np.bool_):
        return bool(obj)
    if isinstance(obj, int | np.integer):
        return int(obj)
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 5)
    return obj


# ---------------------------------------------------------------------------------------------
# Roots
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Root:
    """A traded root prepared for the cards."""

    name: str
    bars: Bars
    tab: Table
    ff: FloatArray
    rt: float
    duration: float
    tick: float


def data_tick(tab: Table) -> float:
    """Smallest positive step between consecutive one-minute closes (points)."""
    d = np.abs(np.diff(tab.price, axis=1))
    d = d[np.isfinite(d) & (d > 1e-9)]
    return float(np.round(d.min(), 8))


def prepare(name: str, costs: Mapping[str, desk_cost.DeskCost]) -> Root:
    """Load a root and check its tick against the contract specification.

    Raises:
        ValueError: when the data's smallest price step differs from the specification.
    """
    bars = load_bars(name)
    tab = build_table(bars)
    tk = data_tick(tab)
    if not math.isclose(tk, TICK[name], rel_tol=1e-6):
        msg = f"{name}: data tick {tk} differs from the specification {TICK[name]}"
        raise ValueError(msg)
    return Root(
        name=name,
        bars=bars,
        tab=tab,
        ff=ffill_rows(tab.price),
        rt=costs[name].round_trip_bp(DECISION_K),
        duration=DURATION[name],
        tick=TICK[name],
    )


def ny_days(tab: Table) -> frozenset[int]:
    """Epoch days with a bar starting 08:20-15:00."""
    return frozenset(tab.days[has_ny_bars(tab.price)].tolist())


# ---------------------------------------------------------------------------------------------
# Card J1: GAP-1
# ---------------------------------------------------------------------------------------------


def gap_trades(
    r: Root,
    dec: GapDecisions,
    mask: BoolArray,
    *,
    exit_at: int,
    filtered: bool = True,
    entry_at: int = M0821,
) -> TradeSet:
    """Trades of the fade on the sessions in ``mask`` (filtered by the median rule or not)."""
    side = dec.side if filtered else np.where(np.isfinite(dec.g_bp), np.sign(dec.g_bp), 0.0)
    rows = np.flatnonzero(mask & (side != 0))
    return make_trades(
        r.tab,
        r.ff,
        rows,
        side[rows],
        entry_min=entry_at,
        exit_min=np.full(len(rows), exit_at, dtype=np.int64),
        duration=r.duration,
        tick=r.tick,
    )


def gap_accounting(dec: GapDecisions, mask: BoolArray, *, filtered: bool) -> dict[str, int]:
    """Why sessions of ``mask`` did or did not reach a trade decision."""
    st = dec.status[mask]
    out = {f"skipped_{GAP_STATUS[k]}": int((st == k).sum()) for k in range(1, len(GAP_STATUS))}
    ok = mask & (dec.status == GAP_OK)
    out["sessions"] = int(mask.sum())
    out["gap_defined"] = int(ok.sum())
    out["no_threshold_yet"] = int((ok & ~np.isfinite(dec.med_bp)).sum())
    thr = ok & np.isfinite(dec.med_bp)
    out["below_median"] = int((thr & (dec.side == 0)).sum())
    out["signals"] = int((thr & (dec.side != 0)).sum())
    if not filtered:
        out["no_threshold_yet"] = 0
        out["below_median"] = 0
        out["zero_gap"] = int((ok & (dec.g_bp == 0)).sum())
        out["signals"] = int((ok & (dec.g_bp != 0)).sum())
    return out


def eligible_span(r: Root, dec: GapDecisions, *, filtered: bool) -> float:
    """Years during which the variant could trade (from its first defined decision)."""
    ok = np.isfinite(dec.g_bp)
    if filtered:
        ok &= np.isfinite(dec.med_bp)
    first = int(r.tab.days[np.flatnonzero(ok)[0]])
    return span_years(np.asarray([first, int(r.tab.days.max())], dtype=np.int64))


def exploratory_gap(r: Root, dec: GapDecisions, mask: BoolArray) -> dict[str, Any]:
    """EXPLORATORY: unfiltered relation of g to the 08:21-11:00 yield change (no decision)."""
    rows = np.flatnonzero(mask & np.isfinite(dec.g_bp))
    pe, px = r.tab.price[rows, M0821], r.tab.price[rows, M1100]
    ok = np.isfinite(pe) & np.isfinite(px)
    rows, pe, px = rows[ok], pe[ok], px[ok]
    y = -(px / pe - 1.0) * 1e4 / r.duration
    g = dec.g_bp[rows]
    fade = -np.sign(g) * y  # yield bp earned by fading
    out: dict[str, Any] = {"regression_y_on_g": hac_slope(y, g)}
    yrs = years_of(r.tab.days[rows])
    out["all"] = {"n": len(y), "mean_yield_change_bp": _mean(y), "t_yield_change": nw_t(y)}
    out["all_by_subperiod"] = {
        k: {"n": int(m.sum()), "mean_yield_change_bp": _mean(y[m]), "t": nw_t(y[m])}
        for k, (a, b) in SUBPERIODS.items()
        for m in [(yrs >= a) & (yrs <= b)]
    }
    for name, m in (("g_positive", g > 0), ("g_negative", g < 0)):
        out[name] = {
            "n": int(m.sum()),
            "mean_yield_change_bp": _mean(y[m]),
            "t_yield_change": nw_t(y[m]),
            "mean_fade_gross_bp": _mean(fade[m]),
        }
    return out


def card_j1(roots: Mapping[str, Root], log: Trials) -> dict[str, Any]:
    """J1 GAP-1: H1 and the five secondaries, diagnostics, exploratory reading."""
    zn_days = ny_days(roots["ZN"].tab)
    gd = frozenset(eday(d) for d in DATA_GAPS)
    decs = {k: gap_decisions(r.tab, r.duration, zn_days, gd) for k, r in roots.items()}
    zn, dzn = roots["ZN"], decs["ZN"]
    span_f = eligible_span(zn, dzn, filtered=True)
    zf, zb = roots["ZF"], roots["ZB"]
    span_zf = eligible_span(zf, decs["ZF"], filtered=True)
    span_zb = eligible_span(zb, decs["ZB"], filtered=True)
    span_all = eligible_span(zn, dzn, filtered=False)
    variants: dict[str, tuple[Root, GapDecisions, BoolArray, int, bool, float]] = {
        "H1/zn": (zn, dzn, dzn.closure, M1100, True, span_f),
        "Sa/control": (zn, dzn, ~dzn.closure, M1100, True, span_f),
        "Sb/zf": (zf, decs["ZF"], decs["ZF"].closure, M1100, True, span_zf),
        "Sc/zb": (zb, decs["ZB"], decs["ZB"].closure, M1100, True, span_zb),
        "Sd/zn15": (zn, dzn, dzn.closure, M1500, True, span_f),
        "Se/znnofilter": (zn, dzn, dzn.closure, M1100, False, span_all),
    }
    out: dict[str, Any] = {"variants": {}}
    for key, (r, d, mask, ex, filt, span) in variants.items():
        t = gap_trades(r, d, mask, exit_at=ex, filtered=filt)
        st = stats(t, r.rt, span)
        rule = pass_rule(st)
        st["pass_rule"] = rule
        st["accounting"] = gap_accounting(d, mask, filtered=filt)
        out["variants"][key] = st
        log.add_block(f"GAP-1/{key}", st, rule)
    sec = {k: p_two_sided(v["net_t"]) for k, v in out["variants"].items() if k != "H1/zn"}
    out["holm_net"] = holm(sec)
    for k, p in out["holm_net"].items():
        log.add(f"GAP-1/{k}", "holm_p_net", p, "p", n=out["variants"][k]["trades"])
    out["diagnostics"] = j1_diagnostics(roots, decs, log)
    out["exploratory_unfiltered_g_vs_0821_1100"] = {
        "label": "EXPLORATORY reading, not a test: y = ZN yield change 08:21-11:00 close",
        "closure_sessions": exploratory_gap(zn, dzn, dzn.closure),
        "ordinary_sessions": exploratory_gap(zn, dzn, ~dzn.closure),
    }
    out["events_per_year"] = j1_event_counts(zn, dzn)
    return out


def j1_diagnostics(
    roots: Mapping[str, Root], decs: Mapping[str, GapDecisions], log: Trials
) -> dict[str, Any]:
    """Entry one bar later, closure minus control, and the 2013-14 absent-holiday sensitivity."""
    zn, dzn = roots["ZN"], decs["ZN"]
    span_f = eligible_span(zn, dzn, filtered=True)
    out: dict[str, Any] = {}
    late = stats(gap_trades(zn, dzn, dzn.closure, exit_at=M1100, entry_at=M0822), zn.rt, span_f)
    out["H1_entry_one_bar_later"] = late
    log.add_block("GAP-1/Dlate/zn", late, pass_rule(late), note="diagnostic")
    h1 = gap_trades(zn, dzn, dzn.closure, exit_at=M1100).gross_bp
    ctl = gap_trades(zn, dzn, ~dzn.closure, exit_at=M1100).gross_bp
    diff = _mean(h1) - _mean(ctl)
    se = math.sqrt(h1.var(ddof=1) / len(h1) + ctl.var(ddof=1) / len(ctl))
    out["closure_minus_control_gross"] = {"diff_bp": diff, "welch_t": diff / se}
    rows = np.flatnonzero(dzn.closure & (dzn.side != 0))
    c20, c21 = zn.tab.price[rows, M0820], zn.tab.price[rows, M0821]
    delay = dzn.side[rows] * (c21 / c20 - 1.0) * 1e4 / zn.duration
    delay = delay[np.isfinite(delay)]
    out["H1_pre_entry"] = {
        "signals": len(rows),
        "mean_abs_gap_bp": _mean(np.abs(dzn.g_bp[rows])),
        "note": "the fade side loses |g| over the gap by construction (impulse before entry)",
        "delay_minute_0820_to_0821_close_bp": _mean(delay),
        "delay_minute_t": nw_t(delay),
    }
    zn_days = ny_days(zn.tab) | frozenset(eday(d) for d in ABSENT_HOLIDAYS)
    gd = frozenset(eday(d) for d in DATA_GAPS)
    alt = gap_decisions(zn.tab, zn.duration, zn_days, gd)
    st = stats(gap_trades(zn, alt, alt.closure, exit_at=M1100), zn.rt, span_f)
    out["H1_absent_2013_14_holidays_treated_open"] = st
    log.add_block("GAP-1/Dopen/zn", st, pass_rule(st), note="diagnostic")
    return out


def j1_event_counts(zn: Root, dec: GapDecisions) -> dict[str, dict[str, int]]:
    """Closure sessions per year: Mondays, other weekdays, and H1 signals."""
    yrs = years_of(zn.tab.days)
    wd = np.asarray([from_eday(int(d)).weekday() for d in zn.tab.days.tolist()])
    out = {}
    for y in np.unique(yrs).tolist():
        m = (yrs == y) & dec.closure & has_ny_bars(zn.tab.price)
        out[str(y)] = {
            "closure_sessions": int(m.sum()),
            "mondays": int((m & (wd == 0)).sum()),
            "after_weekday_closure": int((m & (wd != 0)).sum()),
            "h1_signals": int((m & (dec.side != 0)).sum()),
        }
    return out


# ---------------------------------------------------------------------------------------------
# Card J2: HOL-1
# ---------------------------------------------------------------------------------------------


def hol_trades(r: Root, days: IntArray) -> tuple[TradeSet, int]:
    """Long from the 08:21 bar close to the last bar starting at or before 15:00 of ``r``.

    Returns:
        Trades and the number of event days on which ``r`` has no session.
    """
    pos = np.searchsorted(r.tab.days, days)
    have = (pos < len(r.tab.days)) & (r.tab.days[np.clip(pos, 0, len(r.tab.days) - 1)] == days)
    rows = pos[have]
    exit_min = last_bar_at_or_before(r.tab.price, M1500)[rows]
    t = make_trades(
        r.tab,
        r.ff,
        rows,
        np.ones(len(rows)),
        entry_min=M0821,
        exit_min=exit_min,
        duration=r.duration,
        tick=r.tick,
    )
    return t, int((~have).sum())


def hol_lists(ev: HolEvents) -> dict[str, Any]:
    """Derived early-close and pre-closure sessions, counts per year and the dates."""
    yrs = years_of(ev.days)
    per_year = {
        str(y): {
            "early_close": int((ev.early & (yrs == y)).sum()),
            "full_closure_eve": int((ev.eve & (yrs == y)).sum()),
            "both": int((ev.early & ev.eve & (yrs == y)).sum()),
            "events": int(((ev.early | ev.eve) & (yrs == y)).sum()),
        }
        for y in np.unique(yrs).tolist()
    }

    def iso(m: BoolArray) -> list[str]:
        return [from_eday(int(d)).isoformat() for d in ev.days[m].tolist()]

    return {
        "per_year": per_year,
        "early_close_dates": iso(ev.early),
        "full_closure_eve_dates": iso(ev.eve),
        "not_decidable_next_weekday_after_extract": iso(ev.unknown_next),
        "skipped_next_weekday_vendor_gap": iso(ev.vendor_gap_next),
    }


def card_j2(roots: Mapping[str, Root], log: Trials) -> dict[str, Any]:
    """J2 HOL-1: H1 and three secondaries, the derived event list, diagnostics."""
    zn = roots["ZN"]
    gd = frozenset(eday(d) for d in DATA_GAPS)
    ev = hol_events(zn.tab, gd, frozenset())
    span = span_years(zn.tab.days)
    sets = {
        "H1/zn": (zn, ev.early | ev.eve),
        "Sa/earlyclose": (zn, ev.early),
        "Sb/closureeve": (zn, ev.eve),
        "Sc/zb": (roots["ZB"], ev.early | ev.eve),
    }
    out: dict[str, Any] = {"events": hol_lists(ev), "variants": {}}
    for key, (r, mask) in sets.items():
        t, absent = hol_trades(r, ev.days[mask])
        st = stats(t, r.rt, span)
        rule = pass_rule(st)
        st["pass_rule"] = rule
        st["events"] = int(mask.sum())
        st["skipped_root_has_no_session"] = absent
        out["variants"][key] = st
        log.add_block(f"HOL-1/{key}", st, rule)
    sec = {k: p_two_sided(v["net_t"]) for k, v in out["variants"].items() if k != "H1/zn"}
    out["holm_net"] = holm(sec)
    for k, p in out["holm_net"].items():
        log.add(f"HOL-1/{k}", "holm_p_net", p, "p", n=out["variants"][k]["trades"])
    out["diagnostics"] = j2_diagnostics(zn, ev, span, log)
    return out


def j2_diagnostics(zn: Root, ev: HolEvents, span: float, log: Trials) -> dict[str, Any]:
    """Exclusive partition, 2013-14 absent holidays treated open, Sandy removed."""
    out: dict[str, Any] = {}
    parts = {
        "early_only": ev.early & ~ev.eve,
        "eve_only": ev.eve & ~ev.early,
        "early_and_eve": ev.early & ev.eve,
    }
    for k, m in parts.items():
        t, _ = hol_trades(zn, ev.days[m])
        out[k] = {
            "n": len(t.gross_bp),
            "gross_bp": _mean(t.gross_bp),
            "net_bp": _mean(t.gross_bp - zn.rt),
            "net_t": nw_t(t.gross_bp - zn.rt),
        }
    last = last_bar_at_or_before(zn.tab.price, DAY_MIN - 1)
    groups = {
        "last_bar_1259_us_holiday_sessions": ev.early & (last == 12 * 60 + 59),
        "last_bar_1314_half_days": ev.early & (last == 13 * 60 + 14),
        "other_early_closes": ev.early & (last != 12 * 60 + 59) & (last != 13 * 60 + 14),
    }
    split: dict[str, Any] = {"label": "EXPLORATORY post-hoc split of the early closes"}
    for k, m in groups.items():
        t, _ = hol_trades(zn, ev.days[m])
        split[k] = {
            "n": len(t.gross_bp),
            "gross_bp": _mean(t.gross_bp),
            "gross_t": nw_t(t.gross_bp),
            "net_bp": _mean(t.gross_bp - zn.rt),
            "net_t": nw_t(t.gross_bp - zn.rt),
        }
    out["early_close_split_by_last_bar"] = split
    gd = frozenset(eday(d) for d in DATA_GAPS)
    alt = hol_events(zn.tab, gd, frozenset(eday(d) for d in ABSENT_HOLIDAYS))
    st = stats(hol_trades(zn, alt.days[alt.early | alt.eve])[0], zn.rt, span)
    out["H1_absent_2013_14_holidays_treated_open"] = st
    log.add_block("HOL-1/Dopen/zn", st, pass_rule(st), note="diagnostic")
    sandy = eday(date(2012, 10, 29))
    m = (ev.early | ev.eve) & (ev.days != sandy)
    st2 = stats(hol_trades(zn, ev.days[m])[0], zn.rt, span)
    out["H1_without_2012_10_29_unscheduled_close"] = st2
    log.add_block("HOL-1/Dnosandy/zn", st2, pass_rule(st2), note="diagnostic")
    return out


# ---------------------------------------------------------------------------------------------
# Causality self-check
# ---------------------------------------------------------------------------------------------


def corrupt_after(b: Bars, t_ns: int, rng: np.random.Generator, *, drop: bool) -> Bars:
    """Bars whose close time is after ``t_ns`` replaced by noise (or dropped when ``drop``)."""
    i0 = int(np.searchsorted(b.start_ns, t_ns - MIN_NS, side="right"))
    if drop:
        return Bars(
            start_ns=b.start_ns[:i0],
            day=b.day[:i0],
            minute=b.minute[:i0],
            close=b.close[:i0],
            iid=b.iid[:i0],
        )
    close = b.close.copy()
    close[i0:] = rng.uniform(50.0, 200.0, len(close) - i0)
    return Bars(start_ns=b.start_ns, day=b.day, minute=b.minute, close=close, iid=b.iid)


def decision_ns(day: int, minute: int) -> int:
    """UTC ns of the close of the bar starting at New York ``minute`` on epoch ``day``."""
    d = from_eday(day)
    ts = pd.Timestamp(d.year, d.month, d.day, minute // 60, minute % 60, tz=NY) + pd.Timedelta(
        minutes=1
    )
    return int(ts.tz_convert("UTC").value)


def _same(a: float, b: float) -> bool:
    return (math.isnan(a) and math.isnan(b)) or a == b


def check_gap_causality(r: Root, zn_days: frozenset[int], *, drop: bool, every: int = 1) -> int:
    """Re-decide every J1 session of ``r`` with every later bar corrupted; return the count.

    Raises:
        AssertionError: when any decision (closure flag, gap, threshold, side) changes.
    """
    gd = frozenset(eday(d) for d in DATA_GAPS)
    base = gap_decisions(r.tab, r.duration, zn_days, gd)
    rng = np.random.default_rng(20261207)
    rows = np.flatnonzero(np.isfinite(base.g_bp))[::every]
    for s in rows.tolist():
        day = int(r.tab.days[s])
        bars = corrupt_after(r.bars, decision_ns(day, M0820), rng, drop=drop)
        tab = build_table(bars)
        k = int(np.searchsorted(tab.days, day))
        dec = gap_decisions(tab, r.duration, zn_days, gd)
        same = (
            dec.closure[k] == base.closure[s]
            and _same(float(dec.g_bp[k]), float(base.g_bp[s]))
            and _same(float(dec.med_bp[k]), float(base.med_bp[s]))
            and dec.side[k] == base.side[s]
        )
        if not same:
            msg = f"{r.name}: J1 decision of {from_eday(day)} changed when later bars changed"
            raise AssertionError(msg)
    return len(rows)


def check_hol_causality(zn: Root) -> int:
    """Re-derive J2 events with every bar after each event's decision replaced by noise.

    Raises:
        AssertionError: when the event set changes.
    """
    gd = frozenset(eday(d) for d in DATA_GAPS)
    base = hol_events(zn.tab, gd, frozenset())
    ev = base.early | base.eve
    rng = np.random.default_rng(7)
    days = base.days[ev].tolist()
    for day in days:
        tab = build_table(corrupt_after(zn.bars, decision_ns(int(day), M0820), rng, drop=False))
        alt = hol_events(tab, gd, frozenset())
        if not np.array_equal(alt.early | alt.eve, ev):
            msg = f"J2 event set changed when bars after {from_eday(int(day))} changed"
            raise AssertionError(msg)
    return len(days)


def causality(roots: Mapping[str, Root]) -> dict[str, Any]:
    """Every J1 decision (all roots; values corrupted) and J2 event re-derived from corrupted bars.

    Dropping later bars (instead of corrupting them) is run on every 4th ZN decision.
    """
    zn_days = ny_days(roots["ZN"].tab)
    out: dict[str, Any] = {}
    for k, r in roots.items():
        out[f"j1_{k}_decisions_checked_values_corrupted"] = check_gap_causality(
            r, zn_days, drop=False
        )
    out["j1_ZN_decisions_checked_later_bars_dropped"] = check_gap_causality(
        roots["ZN"], zn_days, drop=True, every=4
    )
    out["j2_events_checked_values_corrupted"] = check_hol_causality(roots["ZN"])
    out["result"] = "unchanged"
    out["note"] = (
        "J1 decisions use bars closing at or before 08:21 New York of the session. J2 uses no "
        "price; its event set is read from bar existence (the exchange calendar), which is known "
        "before the session except for the unscheduled 2012-10-29 close (sensitivity reported)."
    )
    return out


# ---------------------------------------------------------------------------------------------
# Figures
# ---------------------------------------------------------------------------------------------

BLUE: Final = "#257de0"
ORANGE: Final = "#f47230"
AQUA: Final = "#00b894"
INK: Final = "#191919"
INK2: Final = "#666666"


def figures(j1: Mapping[str, Any], j2: Mapping[str, Any]) -> None:
    """Impulse paths (figure 1) and gross per year of each H1 (figure 2)."""
    import matplotlib as mpl  # noqa: PLC0415 - optional plotting dependency, loaded at the end

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK})
    fig, ax = plt.subplots(1, 2, figsize=(10, 3.8), constrained_layout=True)
    series = (
        (ax[0], j1["variants"]["Sd/zn15"]["impulse_path"], BLUE, "GAP-1 H1 rule held to 15:00"),
        (ax[0], j1["variants"]["Sa/control"]["impulse_path"], ORANGE, "control: ordinary days"),
        (ax[1], j2["variants"]["H1/zn"]["impulse_path"], AQUA, "HOL-1 H1 long ZN"),
    )
    for a, path, c, lab in series:
        x = [p["min_after_entry"] for p in path]
        a.plot(x, [p["mean_bp"] for p in path], color=c, lw=2, label=lab)
        lo, hi = [p["lo_bp"] for p in path], [p["hi_bp"] for p in path]
        a.fill_between(x, lo, hi, color=c, alpha=0.15, lw=0)
    ax[0].axvline(M1100 - M0821, color=INK2, lw=1, ls=":")
    ax[0].text(M1100 - M0821 + 4, ax[0].get_ylim()[0] * 0.9, "H1 exit (11:00 bar)", color=INK2)
    ax[0].set_title("GAP-1: fade of the gap, mean gross per trade (95% band)", color=INK)
    ax[1].set_title("HOL-1: long ZN, mean gross per trade (95% band)", color=INK)
    for a in ax:
        a.axhline(0, color=INK2, lw=0.8)
        a.set_xlabel("minutes after the entry fill (close of the 08:21 bar); held flat after exit")
        a.set_ylabel("cumulative gross, yield bp per trade")
        a.legend(frameon=False, loc="upper left")
        a.spines[["top", "right"]].set_visible(False)
    fig.savefig(OUT / "fig1_impulse_paths.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(10, 3.4), constrained_layout=True)
    for a, card, title in ((ax[0], j1, "GAP-1 H1 (ZN)"), (ax[1], j2, "HOL-1 H1 (ZN)")):
        yrs = card["variants"]["H1/zn"]["years"]
        ys = sorted(yrs)
        xs = np.arange(len(ys))
        a.bar(xs - 0.2, [yrs[y]["gross_bp"] for y in ys], 0.38, color=BLUE, label="gross")
        a.bar(xs + 0.2, [yrs[y]["net_bp"] for y in ys], 0.38, color=ORANGE, label="net (desk-v1)")
        a.set_xticks(xs, [f"{y}\nn={yrs[y]['n']}" for y in ys])
        a.axhline(0, color=INK2, lw=0.8)
        a.set_title(f"{title}: mean per trade by year", color=INK)
        a.set_ylabel("yield bp per trade, USD 3k DV01")
        a.legend(frameon=False)
        a.spines[["top", "right"]].set_visible(False)
    fig.savefig(OUT / "fig2_by_year.png", dpi=130)
    plt.close(fig)


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def headline(name: str, st: Mapping[str, Any]) -> str:
    """One printable line (no prices, no cost parameters)."""
    subs = " / ".join(f"{v['net_bp']:+.3f}" for v in st["subperiods"].values())
    return (
        f"{name:22s} n={st['trades']:4d} gross={st['gross_bp_per_trade']:+.3f} "
        f"net={st['net_bp_per_trade']:+.3f} t={st['net_t']:+.2f} subs(net)={subs} "
        f"pass={st['pass_rule']['all_pass'] if 'pass_rule' in st else '-'}"
    )


def print_summary(res: Mapping[str, Any]) -> None:
    """Headline lines and the J2 event counts per year."""
    for card in ("GAP-1", "HOL-1"):
        for k, st in res[card]["variants"].items():
            print(headline(f"{card}/{k}", st))
        print("holm", {k: round(v, 4) for k, v in res[card]["holm_net"].items()})
    print("HOL-1 events per year:")
    for y, v in res["HOL-1"]["events"]["per_year"].items():
        print(" ", y, v)


def iter_rows(rows: Iterable[Mapping[str, Any]]) -> Iterable[str]:
    """JSON lines."""
    for r in rows:
        yield json.dumps(r) + "\n"


def main() -> int:
    """Run both cards, the causality check, write the outputs."""
    costs = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    roots = {k: prepare(k, costs) for k in ("ZN", "ZF", "ZB")}
    log = Trials(code_hash())
    res: dict[str, Any] = {
        "batch": "research/signals/L0/batch_2026-12-07_b12_clocks.md",
        "run_id": RUN_ID,
        "sample": "development 2010-06-07..2018-12-31",
        "cost_id": COST_ID,
        "decision_size": "USD 3k DV01 per order",
        "units": "yield bp per trade per USD 3k DV01; NW t lag 5 on the trade series",
        "mde_assumption": (
            "validation 2019-01-01..2022-12-31 (4 years) at the development trade rate over the "
            "span in which the variant could trade; MDE = 2.0 x sd(net per trade) / "
            "sqrt(expected validation trades) decides; 2.8 x (80 percent power) also shown"
        ),
        "vendor_gap_days": sorted(d.isoformat() for d in DATA_GAPS),
        "absent_holiday_sessions_2013_14": sorted(d.isoformat() for d in ABSENT_HOLIDAYS),
    }
    res["GAP-1"] = card_j1(roots, log)
    res["HOL-1"] = card_j2(roots, log)
    res["causality_self_check"] = causality(roots)
    (OUT / "results.json").write_text(json.dumps(clean(res), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(iter_rows(log.rows))
    figures(res["GAP-1"], res["HOL-1"])
    print_summary(res)
    print("causality:", res["causality_self_check"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
