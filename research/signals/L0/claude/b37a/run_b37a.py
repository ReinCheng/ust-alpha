"""L0 batch 37 screen A (Claude): six daily cards from public practitioner sources.

Binding: ``research/signals/L0/batch_2026-12-08_b37_unconv_daily.md`` (frozen specifics), the source
sections it names, the common rules of batches 36 and 31, and the numbered rulings in ``REPORT.md``
next to this file (written before any return was computed). Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b37a/run_b37a.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only, no price level, no
desk-cost parameter, no null value. Nothing dated 2025-01-01 or later is read.
"""

import hashlib
import json
import math
import os
from bisect import bisect_left, bisect_right
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from functools import cache
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow.dataset as ds
import pyarrow.parquet as pq

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data import basis, cash
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.verdict import long_run_sd
from ustalpha.studies.roll2 import first_notice_day

type FloatArray = npt.NDArray[np.float64]
type Row = dict[str, Any]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
NOTE: Final = "L0 batch 37 screen A (Claude); rulings in L0/claude/b37a/REPORT.md"
SEAL: Final = date(2025, 1, 1)
DATA_START: Final = date(2010, 1, 1)
FIRST_SESSION: Final = date(2010, 6, 7)
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB", "UB")
MONTH_CODE: Final = {3: "H", 6: "M", 9: "U", 12: "Z"}
CODE_MONTH: Final = {v: k for k, v in MONTH_CODE.items()}
DEFAULT_TICK: Final = {"ZT": 1 / 128, "ZF": 1 / 128, "ZN": 1 / 64, "ZB": 1 / 32, "UB": 1 / 32}
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
NB_DEV_START: Final = date(2011, 7, 1)
SUBPERIODS: Final = (
    (date(2010, 6, 7), date(2012, 12, 31)),
    (date(2013, 1, 1), date(2015, 12, 31)),
    (date(2016, 1, 1), date(2018, 12, 31)),
)
SOFR_START: Final = date(2018, 4, 2)
STALE_MIN: Final = 5
MIN_EVENTS: Final = 100
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
ADMIT_T: Final = 1.0
ADMIT_CORR: Final = 0.30
SHARE_DEV: Final = 0.40
SHARE_VAL: Final = 0.60
SEALED_MAX: list[date] = []  # latest date of every dataset loaded (seal evidence; tested)


# ---------------------------------------------------------------------------------------------
# Seal and calendar
# ---------------------------------------------------------------------------------------------


def note_loaded(days: Iterable[Any], what: str) -> None:
    """Record the latest date loaded by a reader and refuse anything in the sealed holdout."""
    latest = max((pd.Timestamp(d).date() for d in days if not pd.isna(d)), default=None)
    if latest is None:
        return
    if latest >= SEAL:
        msg = f"{what} loaded a row dated {latest} (sealed from {SEAL})"
        raise ValueError(msg)
    SEALED_MAX.append(latest)


def key_of(year: int, month: int) -> int:
    """Integer key of a quarterly contract (delivery year and month)."""
    return year * 12 + month


def key_ym(key: int) -> tuple[int, int]:
    """Delivery year and month of a contract key."""
    y, m = divmod(key, 12)
    return (y - 1, 12) if m == 0 else (y, m)


def symbol_key(symbol: str, trade_day: date) -> int:
    """Contract key of a one-digit-year symbol traded on ``trade_day`` (nearest listed year)."""
    month = CODE_MONTH[symbol[-2]]
    digit = int(symbol[-1])
    year = trade_day.year + (digit - trade_day.year) % 10
    if key_of(year, month) < key_of(trade_day.year, trade_day.month) - 3:
        year += 10
    return key_of(year, month)


@cache
def daily_stats(root: str) -> pd.DataFrame:
    """Outright settlement and OI rows of ``root`` for trade dates 2010-01-01..2024-12-31."""
    path = DATA_DIR / "ref" / "v1" / "daily_stats" / f"root={root}" / "data_0.parquet"
    flt = (ds.field("trade_date") >= DATA_START) & (ds.field("trade_date") < SEAL)
    cols = ["symbol", "trade_date", "settle_px", "settle_at", "open_interest", "open_interest_at"]
    t = ds.dataset(path).to_table(columns=cols, filter=flt).to_pandas()
    t = t.loc[t["symbol"].str.fullmatch(rf"{root}[HMUZ]\d")].copy()
    t["trade_date"] = pd.to_datetime(t["trade_date"]).dt.date
    t = t.loc[[d.weekday() < 5 for d in t["trade_date"]]]
    note_loaded(t["trade_date"], f"daily_stats {root}")
    t["key"] = [symbol_key(s, d) for s, d in zip(t["symbol"], t["trade_date"], strict=True)]
    return t.sort_values(["trade_date", "key", "settle_at"]).drop_duplicates(
        ["trade_date", "key"], keep="last"
    )


@cache
def sessions() -> tuple[date, ...]:
    """Ruling 2: weekday ZN trade dates with a settlement, 2010-06-07..2024-12-31."""
    t = daily_stats("ZN")
    days = sorted(
        {d for d, px in zip(t["trade_date"], t["settle_px"], strict=True) if math.isfinite(px)}
    )
    return tuple(d for d in days if d >= FIRST_SESSION)


def session_index(day: date) -> int:
    """Index of the first session on or after ``day``."""
    return bisect_left(sessions(), day)


@cache
def fnd_index(key: int) -> int:
    """Ruling 2: session index of FND (the first session on or after it) of a contract."""
    y, m = key_ym(key)
    fnd = first_notice_day(y, m)
    if fnd > sessions()[-1]:  # beyond the data: count weekdays past the last session
        return len(sessions()) - 1 + int(np.busday_count(sessions()[-1], fnd))
    return session_index(fnd)


@cache
def contract_keys() -> tuple[int, ...]:
    """Quarterly contract keys spanning the session list."""
    return tuple(key_of(y, m) for y in range(2010, 2026) for m in (3, 6, 9, 12))


@cache
def traded_contract() -> npt.NDArray[np.int64]:
    """Ruling 3: C(t), the nearest contract whose FND-3 session is after session t."""
    n = len(sessions())
    out = np.zeros(n, dtype=np.int64)
    keys = contract_keys()
    j = 0
    for i in range(n):
        while fnd_index(keys[j]) - 3 <= i:
            j += 1
        out[i] = keys[j]
    return out


def fnd3(key: int) -> int:
    """Session index of FND-3 of a contract (the latest exit, ruling 3)."""
    return fnd_index(key) - 3


def window_bounds(name: str, start: date | None = None) -> tuple[int, int]:
    """First and last session index of a window (optionally with a later start)."""
    lo, hi = WINDOWS[name]
    lo = max(lo, start) if start else lo
    return session_index(lo), bisect_right(sessions(), hi) - 1


def ny_at(day: date, hh: int, mm: int = 0) -> pd.Timestamp:
    """A New York clock time on ``day`` as a UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, time(hh, mm), tzinfo=NY)).tz_convert("UTC")


# ---------------------------------------------------------------------------------------------
# Market arrays per root
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Market:
    """Session-aligned arrays of one root (settlements per contract, conversion, costs)."""

    root: str
    settle: dict[int, FloatArray]
    dv01: FloatArray  # price bp per yield bp, known before the session
    tick: dict[int, float]  # points
    cost_bp: float  # desk-v1 order of one unit (never printed)
    contract: npt.NDArray[np.int64]
    fnd3: dict[int, int]

    def px(self, key: int, i: int) -> float:
        """Settlement of contract ``key`` on session ``i`` (NaN if none)."""
        arr = self.settle.get(key)
        return float(arr[i]) if arr is not None else math.nan

    def tick_bp(self, key: int, i: int) -> float:
        """One tick of contract ``key`` in yield bp per unit on session ``i``."""
        return self.tick.get(key, DEFAULT_TICK.get(self.root, 1 / 64)) * 100.0 / self.dv01[i]


@cache
def gsw_curve() -> pd.DataFrame:
    """GSW curve rows dated before the seal (DV01 conversion of the harness, ruling 4)."""
    c = load_gsw_curve()
    c = c.loc[c["date"] < pd.Timestamp(SEAL, tz="UTC")]
    note_loaded(c["date"].dt.date, "GSW curve")
    return c


@cache
def ticks(root: str) -> dict[int, float]:
    """Minimum price increment per contract key from ``instruments.parquet`` (expiration month)."""
    i = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "instruments.parquet",
        columns=["raw_symbol", "root", "instrument_class", "expiration", "min_price_increment"],
    )
    i = i.loc[(i["root"] == root) & (i["instrument_class"] == "F")]
    i = i.loc[i["raw_symbol"].str.fullmatch(rf"{root}[HMUZ]\d") & i["expiration"].notna()]
    exp = pd.to_datetime(i["expiration"], utc=True)
    keep = exp < pd.Timestamp(SEAL + timedelta(days=400), tz="UTC")
    out: dict[int, float] = {}
    for e, tk in zip(exp[keep], i.loc[keep, "min_price_increment"], strict=True):
        out[key_of(e.year, e.month)] = float(tk)
    return out


@cache
def market(root: str) -> Market:
    """Settlement arrays, conversions and costs of one root on the session list."""
    days = sessions()
    pos = {d: k for k, d in enumerate(days)}
    t = daily_stats(root)
    t = t.loc[t["trade_date"].isin(pos)]
    settle: dict[int, FloatArray] = {}
    for key, g in t.groupby("key"):
        arr = np.full(len(days), np.nan)
        idx = np.array([pos[d] for d in g["trade_date"]], dtype=np.int64)
        arr[idx] = g["settle_px"].to_numpy(dtype=float)
        settle[int(str(key))] = arr
    labels = pd.DatetimeIndex([pd.Timestamp(d) for d in days]).tz_localize("UTC")
    dv = futures_dv01_bp_series(root, labels, curve=gsw_curve()).to_numpy(dtype=float)
    cost = desk_cost.load()[root].order_cost_bp(desk_cost.DECISION_K)
    con = traded_contract()
    return Market(
        root=root,
        settle=settle,
        dv01=dv,
        tick=ticks(root),
        cost_bp=float(cost),
        contract=con,
        fnd3={k: fnd3(k) for k in contract_keys()},
    )


# ---------------------------------------------------------------------------------------------
# P&L engines (rulings 4-7 and 14)
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Event:
    """One trade (or one NBTIME-1 tranche), P&L per unit of USD 3k DV01."""

    root: str
    key: int
    entry: int
    exit: int
    sign: int
    units: float
    gross: float = 0.0
    cost: float = 0.0
    stress: float = 0.0  # extra one-tick-per-side cost
    triggers: int = 1
    tag: str = ""

    @property
    def net(self) -> float:
        """Net per unit (own entry and exit orders)."""
        return self.gross - self.cost


@dataclass(slots=True, kw_only=True)
class Ledger:
    """Daily ledger (window sessions) and events of one arm in one window."""

    i0: int
    i1: int
    gross: FloatArray
    cost: FloatArray
    stress: FloatArray
    events: list[Event] = field(default_factory=list)
    triggers: int = 0
    tranche_units: float = 1.0
    overlap: int = 1

    @property
    def net(self) -> FloatArray:
        """Daily net at desk-v1."""
        return self.gross - self.cost

    def __add__(self, other: Ledger) -> Ledger:
        if (self.i0, self.i1) != (other.i0, other.i1):
            msg = "ledgers of different windows"
            raise ValueError(msg)
        return Ledger(
            i0=self.i0,
            i1=self.i1,
            gross=self.gross + other.gross,
            cost=self.cost + other.cost,
            stress=self.stress + other.stress,
            events=self.events + other.events,
            triggers=self.triggers + other.triggers,
            tranche_units=self.tranche_units,
            overlap=self.overlap,
        )


def empty_ledger(i0: int, i1: int) -> Ledger:
    """A flat ledger over sessions ``i0..i1``."""
    n = i1 - i0 + 1
    return Ledger(i0=i0, i1=i1, gross=np.zeros(n), cost=np.zeros(n), stress=np.zeros(n))


def run_unit(mk: Market, triggers: Mapping[int, int], hold: int, i0: int, i1: int) -> Ledger:
    """Rulings 3-6: one-unit positions from triggers {session index: direction} in ``i0..i1``.

    A trigger at session i enters at i's settlement in C(i) and exits ``hold`` sessions later or at
    FND-3 of the contract, whichever is first; a same-direction trigger while open in the same
    contract extends the exit; an opposite trigger reverses. Positions close at ``i1``.
    """
    led = empty_ledger(i0, i1)
    pos: Event | None = None
    last_px = math.nan
    last_i = -1

    def close(ev: Event, i: int) -> None:
        c = mk.cost_bp * ev.units
        s = mk.tick_bp(ev.key, i) * ev.units
        ev.cost += c
        ev.stress += s
        ev.exit = i
        led.cost[i - i0] += c
        led.stress[i - i0] += s
        led.events.append(ev)

    for i in range(i0, i1 + 1):
        if pos is not None:
            px = mk.px(pos.key, i)
            if math.isfinite(px):
                g = pos.sign * pos.units * (px - last_px) * 100.0 / mk.dv01[last_i]
                pos.gross += g
                led.gross[i - i0] += g
                last_px, last_i = px, i
        d = int(triggers.get(i, 0))
        if d != 0:
            led.triggers += 1
        due = pos is not None and (i >= pos.exit or i >= mk.fnd3[pos.key] or i == i1)
        if d != 0 and i < i1:
            c_new = int(mk.contract[i])
            if pos is not None and pos.sign == d and pos.key == c_new and i < mk.fnd3[pos.key]:
                pos.exit = min(max(pos.exit, i + hold), mk.fnd3[c_new])
                pos.triggers += 1
                continue
            px_new = mk.px(c_new, i)
            if pos is not None:
                close(pos, i)
                pos = None
            if not math.isfinite(px_new):
                continue
            pos = Event(
                root=mk.root,
                key=c_new,
                entry=i,
                exit=min(i + hold, mk.fnd3[c_new]),
                sign=d,
                units=1.0,
            )
            c = mk.cost_bp
            s = mk.tick_bp(c_new, i)
            pos.cost += c
            pos.stress += s
            led.cost[i - i0] += c
            led.stress[i - i0] += s
            last_px, last_i = px_new, i
        elif due and pos is not None:
            close(pos, i)
            pos = None
    if pos is not None:
        close(pos, i1)
    return led


def run_tranches(
    mk: Market, signals: Mapping[int, int], hold: int, units: float, *, i0: int, i1: int
) -> Ledger:
    """Ruling 14: overlapping tranches of ``units`` from {session index: direction}; netted book.

    Each event is one tranche normalised to one unit; per-event cost is its own two orders. The
    ledger's cost is charged on the change of the summed position per contract at each settlement.
    """
    led = empty_ledger(i0, i1)
    led.tranche_units = units
    led.overlap = hold
    n = i1 - i0 + 1
    held: dict[int, FloatArray] = {}
    for i, d in sorted(signals.items()):
        if not (i0 <= i < i1) or d == 0:
            continue
        led.triggers += 1
        key = int(mk.contract[i])
        if not math.isfinite(mk.px(key, i)):
            continue
        ex = min(i + hold, mk.fnd3[key], i1)
        ev = Event(root=mk.root, key=key, entry=i, exit=ex, sign=d, units=units)
        last_px, last_i = mk.px(key, i), i
        for j in range(i + 1, ex + 1):
            px = mk.px(key, j)
            if math.isfinite(px):
                g = d * (px - last_px) * 100.0 / mk.dv01[last_i]
                ev.gross += g
                led.gross[j - i0] += g * units
                last_px, last_i = px, j
        ev.cost = 2 * mk.cost_bp
        ev.stress = mk.tick_bp(key, i) + mk.tick_bp(key, ex)
        led.events.append(ev)
        arr = held.setdefault(key, np.zeros(n))
        arr[i - i0 : ex - i0] += d * units
    for key, arr in held.items():
        prev = np.r_[0.0, arr[:-1]]
        traded = np.abs(arr - prev)
        led.cost += traded * mk.cost_bp
        led.stress += traded * np.array([mk.tick_bp(key, i0 + k) for k in range(n)])
    return led


# ---------------------------------------------------------------------------------------------
# Statistics and gates (rulings 7-9)
# ---------------------------------------------------------------------------------------------


def se_iid(x: FloatArray) -> float:
    """Iid standard error of the mean."""
    return float(np.std(x, ddof=1) / math.sqrt(len(x))) if len(x) > 1 else math.nan


def floored_t(x: FloatArray) -> dict[str, float]:
    """Ruling 7: t of the daily mean on the largest of the iid, NW10 and NW21 standard errors."""
    n = len(x)
    if n < 30 or not np.any(x != 0):
        return {"mean": float(np.mean(x)) if n else math.nan}
    mean = float(np.mean(x))
    s_iid = se_iid(x)
    s10 = long_run_sd(x, lag=10) / math.sqrt(n)
    s21 = long_run_sd(x, lag=21) / math.sqrt(n)
    se = max(s_iid, s10, s21)
    return {
        "mean": mean,
        "t_iid": mean / s_iid,
        "t_nw10": mean / s10,
        "t_nw21": mean / s21,
        "t_floored": mean / se,
    }


def p_two(t: float) -> float:
    """Two-sided normal p-value."""
    return 2 * (1 - NormalDist().cdf(abs(t))) if math.isfinite(t) else 1.0


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    order = sorted(ps, key=lambda k: ps[k])
    m = len(order)
    out: dict[str, float] = {}
    run = 0.0
    for r, k in enumerate(order):
        run = max(run, min(1.0, (m - r) * ps[k]))
        out[k] = run
    return out


def year_of(i: int) -> int:
    """Calendar year of session index ``i``."""
    return sessions()[i].year


def ledger_stats(led: Ledger, eom: FloatArray | None) -> dict[str, Any]:
    """Every reported statistic of one arm in one window (ruling 7)."""
    net = led.net
    evs = led.events
    out: dict[str, Any] = {"triggers": led.triggers, "events": len(evs), "sessions": len(net)}
    days = sessions()[led.i0 : led.i1 + 1]
    out["daily"] = floored_t(net)
    out["daily_gross"] = floored_t(led.gross)
    out["daily_net_sum_bp"] = float(net.sum())
    out["daily_stress_net_sum_bp"] = float((net - led.stress).sum())
    srt = np.sort(net)
    out["daily_mean_ex_best5"] = float(np.mean(srt[:-5])) if len(srt) > 5 else math.nan
    years = np.array([d.year for d in days])
    by_year: dict[str, Any] = {}
    total = float(net.sum())
    for y in sorted(set(years.tolist())):
        sel = years == y
        ys = float(net[sel].sum())
        ey = [e for e in evs if year_of(e.entry) == y]
        by_year[str(y)] = {
            "net_sum_bp": ys,
            "share_of_net": ys / total if total > 0 else math.nan,
            "events": len(ey),
            "net_bp_per_event": float(np.mean([e.net for e in ey])) if ey else math.nan,
        }
    out["by_year"] = by_year
    shares = [v["share_of_net"] for v in by_year.values() if math.isfinite(v["share_of_net"])]
    out["max_year_share"] = max(shares) if shares and total > 0 else math.nan
    if eom is not None and np.std(net) > 0 and np.std(eom) > 0:
        out["corr_eom1"] = float(np.corrcoef(net, eom)[0, 1])
    if evs:
        g = np.array([e.gross for e in evs])
        c = np.array([e.cost for e in evs])
        s = np.array([e.stress for e in evs])
        nn = g - c
        n_eff = len(evs) / led.overlap
        sd = float(np.std(nn, ddof=1)) if len(evs) > 1 else math.nan
        out["event"] = {
            "gross_bp": float(g.mean()),
            "net_bp": float(nn.mean()),
            "round_trip_bp": float(c.mean()),
            "gross_over_rt": float(g.mean() / c.mean()),
            "stress_net_bp": float((nn - s).mean()),
            "sd_net_bp": sd,
            "n_eff": n_eff,
            "t": float(nn.mean() / (sd / math.sqrt(n_eff))) if sd > 0 else math.nan,
            "hit_rate": float((nn > 0).mean()),
            "long_events": int(sum(e.sign > 0 for e in evs)),
            "long_net_bp": float(np.mean([e.net for e in evs if e.sign > 0]))
            if any(e.sign > 0 for e in evs)
            else math.nan,
            "short_net_bp": float(np.mean([e.net for e in evs if e.sign < 0]))
            if any(e.sign < 0 for e in evs)
            else math.nan,
            "mean_sessions": float(np.mean([e.exit - e.entry for e in evs])),
        }
        top = np.sort(nn)[::-1][:5]
        tot = float(nn.sum())
        out["event"]["top5_share"] = float(top.sum() / tot) if tot > 0 else math.nan
        units = sum(e.units for e in evs)
        out["event"]["book_cost_bp_per_unit_event"] = float(led.cost.sum() / units)
        by_root: dict[str, Any] = {}
        for r in sorted({e.root for e in evs}):
            er = [e.net for e in evs if e.root == r]
            by_root[r] = {"events": len(er), "net_bp_per_event": float(np.mean(er))}
        out["by_root"] = by_root
    return out


def l0_gates(dev: Mapping[str, Any], val: Mapping[str, Any], dev_led: Ledger) -> dict[str, Any]:
    """Ruling 8: PROCESS section 1 gates on development (and the validation MDE)."""
    days = sessions()[dev_led.i0 : dev_led.i1 + 1]
    net = dev_led.net
    signs = []
    for lo, hi in SUBPERIODS:
        sel = np.array([lo <= d <= hi for d in days])
        signs.append(bool(sel.any() and net[sel].mean() > 0))
    ev = dev.get("event", {})
    t = dev["daily"].get("t_floored", math.nan)
    n = dev["events"]
    out: dict[str, Any] = {"subperiod_positive": signs}
    out["t_ge_2"] = bool(math.isfinite(t) and t >= T_GATE)
    out["subperiods_2_of_3"] = sum(signs) >= 2
    out["gross_ge_3x_rt"] = bool(ev and ev["gross_over_rt"] >= GROSS_MULTIPLE)
    if ev and n > 1:
        dev_years = (days[-1] - days[0]).days / 365.25
        vlo, vhi = WINDOWS["validation"]
        val_years = (vhi - vlo).days / 365.25
        exp_n = ev["n_eff"] * val_years / dev_years
        mde = 2.0 * ev["sd_net_bp"] / math.sqrt(exp_n)
        out["validation_mde_bp"] = mde
        out["mde_le_dev_mean"] = bool(mde <= ev["net_bp"])
    else:
        out["mde_le_dev_mean"] = False
    out["underpowered"] = n < MIN_EVENTS
    out["validation_events"] = val["events"]
    core = (out["t_ge_2"] and out["subperiods_2_of_3"] and out["gross_ge_3x_rt"]) and out[
        "mde_le_dev_mean"
    ]
    out["passes_l0"] = bool(core and not out["underpowered"])
    return out


def admission(st: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Ruling 8: batch 16 book admission plus recent net > 0 (batch 31)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]
    chk = {
        "dev_net_positive": dev["daily_net_sum_bp"] > 0,
        "val_net_positive": val["daily_net_sum_bp"] > 0,
        "dev_t_ge_1": bool(dev["daily"].get("t_floored", -math.inf) >= ADMIT_T),
        "dev_ex_best5_positive": bool(dev["daily_mean_ex_best5"] > 0),
        "val_ex_best5_positive": bool(val["daily_mean_ex_best5"] > 0),
        "dev_year_share_le_40pct": bool(dev.get("max_year_share", math.inf) <= SHARE_DEV),
        "val_year_share_le_60pct": bool(val.get("max_year_share", math.inf) <= SHARE_VAL),
        "eom1_corr_lt_0_3": bool(
            abs(dev.get("corr_eom1", 0.0)) < ADMIT_CORR
            and abs(val.get("corr_eom1", 0.0)) < ADMIT_CORR
        ),
        "recent_net_positive": rec["daily_net_sum_bp"] > 0,
    }
    return {"checks": chk, "book_candidate": all(chk.values())}


# ---------------------------------------------------------------------------------------------
# Signal rules (pure functions, tested)
# ---------------------------------------------------------------------------------------------


def ma_cross_sign(nb: Sequence[float]) -> int:
    """NBTIME-1: sign(MA5 - MA20) of the latest 20 values (oldest first); 0 if fewer."""
    if len(nb) < 20:
        return 0
    v = np.asarray(nb[-20:], dtype=float)
    return int(np.sign(v[-5:].mean() - v.mean()))


def quintile_side(history: Sequence[float], x: float) -> int:
    """ROLLPRES-1: +1 above the 80th percentile of the previous 12 rolls, -1 below the 20th."""
    if len(history) < 12 or not math.isfinite(x):
        return 0
    h = np.asarray(history[-12:], dtype=float)
    if x > np.quantile(h, 0.8):
        return 1
    if x < np.quantile(h, 0.2):
        return -1
    return 0


def xrun_triggers(settle: FloatArray, min_run: int = 8) -> dict[int, int]:
    """XRUN8-1 (ruling 28): {index: +1} at the first close below SMA5 after >= 8 above; mirror -1.

    The direction is the trend reading (long after a run above). NaN settlements break runs.
    """
    s = np.asarray(settle, dtype=float)
    n = len(s)
    sma = np.full(n, np.nan)
    for i in range(4, n):
        w = s[i - 4 : i + 1]
        if np.isfinite(w).all():
            sma[i] = w.mean()
    side = np.zeros(n, dtype=np.int64)
    ok = np.isfinite(sma) & np.isfinite(s)
    side[ok & (s > sma)] = 1
    side[ok & (s < sma)] = -1
    out: dict[int, int] = {}
    run = 0
    for i in range(n):
        if i > 0 and side[i] != 0 and side[i] == -side[i - 1] and run >= min_run:
            out[i] = int(side[i - 1])
        if side[i] != 0 and i > 0 and side[i] == side[i - 1]:
            run += 1
        else:
            run = 1 if side[i] != 0 else 0
    return out


def oiacc_side(h: Sequence[float], low: Sequence[float], oi: Sequence[float]) -> int:
    """OIACC-1 (ruling 25) from the last three values (d-2, d-1, d) of H, L and OI."""
    vals = [*h, *low, *oi]
    if len(h) != 3 or len(low) != 3 or len(oi) != 3 or not all(math.isfinite(v) for v in vals):
        return 0
    dh = (h[1] - h[0], h[2] - h[1])
    dl = (low[1] - low[0], low[2] - low[1])
    do = (oi[1] - oi[0], oi[2] - oi[1])
    if not (do[0] > 0 and do[1] > 0 and do[1] - do[0] > 0):
        return 0
    if dh[0] > 0 and dh[1] > 0 and dl[0] > 0 and dl[1] > 0 and dh[1] > dh[0] and dl[1] > dl[0]:
        return 1
    if dh[0] < 0 and dh[1] < 0 and dl[0] < 0 and dl[1] < 0 and dh[1] < dh[0] and dl[1] < dl[0]:
        return -1
    return 0


def oishock_side(
    vol: float,
    vol_hist: Sequence[float],
    move: float,
    move_hist: Sequence[float],
    keep_ratio: float,
) -> int:
    """OISHOCK-1 (rulings 20 and 22): direction of a confirmed window shock, else 0."""
    if len(vol_hist) < 20 or len(move_hist) < 60 or not math.isfinite(move) or move == 0:
        return 0
    med = float(np.median(np.asarray(vol_hist[-20:], dtype=float)))
    sd = float(np.std(np.asarray(move_hist[-60:], dtype=float), ddof=1))
    if med <= 0 or sd <= 0 or vol < 3 * med or abs(move) / sd < 2:
        return 0
    if not (math.isfinite(keep_ratio) and keep_ratio >= 0.5):
        return 0
    return int(np.sign(move))


def trading_day_numbers(days: Sequence[date]) -> list[int]:
    """TDM10-1: 1-based trading-day number of each session inside its calendar month."""
    out: list[int] = []
    for k, d in enumerate(days):
        same = k > 0 and (days[k - 1].year, days[k - 1].month) == (d.year, d.month)
        out.append(out[-1] + 1 if same else 1)
    return out


# ---------------------------------------------------------------------------------------------
# Event calendars
# ---------------------------------------------------------------------------------------------


@cache
def fomc_days(*, scheduled_only: bool) -> frozenset[date]:
    """FOMC statement dates before the seal."""
    f = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    if scheduled_only:
        f = f.loc[f["scheduled"] == 1]
    days = [d for d in pd.to_datetime(f["date"]).dt.date if d < SEAL]
    return frozenset(days)


@cache
def release_days() -> frozenset[date]:
    """Ruling 21: BLS 08:30 and listed 10:00 release dates."""
    a = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    b = pd.read_csv(CONFIG_DIR / "events" / "us_1000_rule_releases.csv")
    days = list(pd.to_datetime(a["date"]).dt.date) + list(pd.to_datetime(b["date"]).dt.date)
    return frozenset(d for d in days if d < SEAL)


@cache
def auction_days() -> frozenset[date]:
    """Ruling 21: nominal and TIPS note/bond auction dates (FRNs left out)."""
    a = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv")
    a = a.loc[a["floating_rate"].astype(str) != "Yes"]
    return frozenset(d for d in pd.to_datetime(a["auction_date"]).dt.date if d < SEAL)


# ---------------------------------------------------------------------------------------------
# One-minute bar aggregates (rulings 19 and 23)
# ---------------------------------------------------------------------------------------------


@cache
def bar_aggregates(root: str) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per (session, contract): px at 08:20, 08:50, 15:00 and RTH high/low; per session: volumes.

    px(T) is the close of the last bar starting in [T - 5 min, T) on the session's own date.
    """
    per_contract: list[pd.DataFrame] = []
    per_session: list[pd.DataFrame] = []
    cols = ["ts_event", "high", "low", "close", "volume", "symbol", "session_date"]
    for year in range(2010, SEAL.year):
        part = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / f"year={year}"
        files = sorted(part.glob("*.parquet"))
        if not files:
            continue
        t = pq.read_table(files, columns=cols, filters=[("session_date", "<", SEAL)]).to_pandas()
        t = t.loc[t["symbol"].str.fullmatch(rf"{root}[HMUZ]\d")]
        if t.empty:
            continue
        sd = pd.to_datetime(t["session_date"])
        note_loaded(sd.dt.date.unique(), f"ohlcv-1m {root}")
        ny = t["ts_event"].dt.tz_convert(NY)
        t = t.assign(
            mod=ny.dt.hour * 60 + ny.dt.minute,
            same=ny.dt.tz_localize(None).dt.normalize() == sd,
            sday=sd.dt.date,
        )
        t = t.loc[t["same"] & (t["mod"] >= 8 * 60 + 15) & (t["mod"] < 15 * 60)]
        t = t.sort_values("ts_event")
        g = t.groupby(["sday", "symbol"])
        frames = {}
        for name, lo in (("px0820", 500), ("px0850", 530), ("px1500", 900)):
            sel = t.loc[(t["mod"] >= lo - STALE_MIN) & (t["mod"] < lo)]
            frames[name] = sel.groupby(["sday", "symbol"])["close"].last()
        rth = t.loc[(t["mod"] >= 500) & (t["mod"] < 900)]
        gr = rth.groupby(["sday", "symbol"])
        frames["rth_high"] = gr["high"].max()
        frames["rth_low"] = gr["low"].min()
        pc_ = pd.DataFrame(frames).reindex(g.size().index).reset_index()
        per_contract.append(pc_)
        win = t.loc[(t["mod"] >= 500) & (t["mod"] < 530)]
        vol = win.groupby("sday")["volume"].sum().rename("vol_win")
        v830 = win.loc[win["mod"] == 510].groupby("sday")["volume"].sum().rename("vol_0830")
        pre = win.loc[win["mod"] < 510].groupby("sday")["volume"].sum().rename("vol_pre") / 10
        per_session.append(pd.concat([vol, v830, pre], axis=1).reset_index())
    pcf = pd.concat(per_contract, ignore_index=True)
    pcf["key"] = [symbol_key(s, d) for s, d in zip(pcf["symbol"], pcf["sday"], strict=True)]
    psf = pd.concat(per_session, ignore_index=True).fillna({"vol_0830": 0.0, "vol_pre": 0.0})
    return pcf, psf


def contract_field(pcf: pd.DataFrame, name: str) -> dict[int, FloatArray]:
    """Session-aligned arrays of one bar field per contract key."""
    days = sessions()
    pos = {d: k for k, d in enumerate(days)}
    out: dict[int, FloatArray] = {}
    sub = pcf.loc[pcf["sday"].isin(pos)]
    for key, g in sub.groupby("key"):
        arr = np.full(len(days), np.nan)
        arr[np.array([pos[d] for d in g["sday"]], dtype=np.int64)] = g[name].to_numpy(dtype=float)
        out[int(str(key))] = arr
    return out


# ---------------------------------------------------------------------------------------------
# NBTIME-1: net basis (rulings 11-15)
# ---------------------------------------------------------------------------------------------


def _rates() -> pd.DataFrame:
    """Ruling 11: EFFR before 2018-04-02 and SOFR after, relabelled SOFR, as published."""
    parts = []
    for year in range(2011, SEAL.year):
        r = pd.read_parquet(
            DATA_DIR / "funding" / "nyfed_rates" / f"year={year}" / "part.parquet",
            columns=["date", "available_at", "rate_type", "rate_pct"],
        )
        parts.append(r)
    r = pd.concat(parts, ignore_index=True)
    r = r.loc[r["available_at"] < pd.Timestamp(SEAL, tz="UTC")]
    d = r["date"].dt.tz_convert("UTC").dt.date
    note_loaded(d, "NY Fed rates")
    effr = r.loc[(r["rate_type"] == "EFFR") & (d < SOFR_START)]
    sofr = r.loc[(r["rate_type"] == "SOFR") & (d >= SOFR_START)]
    out = pd.concat([effr, sofr], ignore_index=True).assign(rate_type="SOFR")
    return out.sort_values("date", ignore_index=True)


@cache
def net_basis(root: str) -> pd.DataFrame:
    """Ruling 11: CTD net basis (32nds) per contract and day, front and next contract."""
    days = [d for d in sessions() if date(2011, 5, 1) <= d]
    con = traded_contract()
    t = daily_stats(root)
    look = {(d, k): (px, at) for d, k, px, at in t[["trade_date", "key", "settle_px", "settle_at"]]
            .itertuples(index=False, name=None)}  # fmt: skip
    rows = []
    for d in days:
        c = int(con[session_index(d)])
        for k in (c, c + 3):
            px, at = look.get((d, k), (math.nan, pd.NaT))
            if math.isfinite(px) and pd.notna(at):
                y, m = key_ym(k)
                rows.append((root, pd.Timestamp(y, m, 1), "eod", pd.Timestamp(d), px, at))
    marks = pd.DataFrame(
        rows,
        columns=["root", "contract_month", "snapshot", "session_date", "futures_px",
                 "futures_available_at"],
    )  # fmt: skip
    marks = marks.astype(
        {
            "contract_month": "datetime64[ns]",
            "session_date": "datetime64[ns]",
            "futures_available_at": "datetime64[ns, UTC]",
        }
    )
    prices = cash.prices(date(2011, 5, 1), date(2024, 12, 31))
    prices = prices.loc[prices["security_type"].isin(["note", "bond"]) & (prices["date"] < "2025")]
    note_loaded(prices["date"].dt.date.unique(), "FedInvest")
    prices = prices.loc[prices["eod_available_at"] < pd.Timestamp(SEAL, tz="UTC")]
    prices = prices[["date", "cusip", "buy_px", "buy_sell_available_at", "eod_px",
                     "eod_available_at"]].astype({"date": "datetime64[ns]"})  # fmt: skip
    sec = cash.securities()
    sec = sec.loc[sec["issue_date"] < pd.Timestamp(SEAL)]
    auc = cash.auctions()
    auc = auc.loc[auc["auction_date"] < pd.Timestamp(SEAL)]
    panel = basis.build_panel(marks, prices, sec, auc, _rates())
    ctd = panel.loc[panel["cusip"] == panel["ctd_cusip"]].copy()
    ctd["key"] = [key_of(m.year, m.month) for m in ctd["contract_month"]]
    ctd["day"] = ctd["session_date"].dt.date
    ctd["nb32"] = ctd["net_basis_sofr_pts"] * 32.0
    ctd = ctd.loc[np.isfinite(ctd["nb32"]) & ctd["available_at"].notna()]
    return ctd[["key", "day", "nb32", "ctd_cusip", "available_at"]].sort_values(["key", "day"])


def nbtime_signals(root: str, i0: int, i1: int) -> tuple[dict[int, int], dict[str, int]]:
    """Rulings 12-13: H1-orientation signal s per eligible session (H1 trades -s)."""
    nb = net_basis(root)
    by_key = {int(str(k)): g.reset_index(drop=True) for k, g in nb.groupby("key")}
    con = traded_contract()
    out: dict[int, int] = {}
    skipped = {"fnd10": 0, "history": 0, "ctd_switch": 0, "flat": 0}
    for i in range(i0, i1 + 1):
        d = sessions()[i]
        key = int(con[i])
        if i >= fnd_index(key) - 10:
            skipped["fnd10"] += 1
            continue
        g = by_key.get(key)
        if g is None:
            skipped["history"] += 1
            continue
        cut = ny_at(d, 15)
        usable = g.loc[(g["day"] < d) & (g["available_at"] <= cut)]
        if len(usable) < 20:
            skipped["history"] += 1
            continue
        last2 = usable["ctd_cusip"].iloc[-2:].tolist()
        if last2[0] != last2[1]:
            skipped["ctd_switch"] += 1
            continue
        s = ma_cross_sign(usable["nb32"].iloc[-20:].tolist())
        if s == 0:
            skipped["flat"] += 1
            continue
        out[i] = s
    return out, skipped


# ---------------------------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Arm:
    """One registered arm: its candidate id and a builder of its window ledger."""

    cid: str
    build: Callable[[str], Ledger]
    start: date | None = None


def eom_proxy(name: str) -> FloatArray:
    """Ruling 9: EOM-1 proxy daily net (long ZN from E-3 to E) in the window."""
    i0, i1 = window_bounds(name)
    days = sessions()
    trig: dict[int, int] = {}
    for i in range(i0, i1 + 1):
        if i + 3 < len(days) and (days[i + 3].month != days[i + 4].month if i + 4 < len(days)
                                  else True):  # fmt: skip
            trig[i] = 1
    return run_unit(market("ZN"), trig, 3, i0, i1).net


def nbtime_arm(roots: Sequence[str], sign: int) -> Callable[[str], Ledger]:
    """NBTIME-1 builder: tranches of 0.2 units, H1 direction -s (sign=-1) or S1 +s (sign=+1)."""

    def build(name: str) -> Ledger:
        i0, i1 = window_bounds(name, NB_DEV_START if name == "development" else None)
        led: Ledger | None = None
        for r in roots:
            sig, _ = nbtime_signals(r, i0, i1)
            one = run_tranches(
                market(r), {i: sign * s for i, s in sig.items()}, 5, 0.2, i0=i0, i1=i1
            )
            led = one if led is None else led + one
        if led is None:
            msg = "no roots"
            raise ValueError(msg)
        return led

    return build


@cache
def rollpres_table() -> pd.DataFrame:
    """Rulings 16 and 18: dSS, side and OI share per root and expiring contract."""
    rows = []
    days = sessions()
    for r in ROOTS:
        mk = market(r)
        oi = oi_by_contract(r)
        hist: list[float] = []
        share_hist: list[float] = []
        for key in contract_keys():
            f = fnd_index(key)
            if f - 15 < 0 or f >= len(days):
                continue
            a, b = mk.settle.get(key), mk.settle.get(key + 3)
            if a is None or b is None:
                continue
            ss15 = a[f - 15] - b[f - 15]
            ss5 = a[f - 5] - b[f - 5]
            dss = float(ss5 - ss15)
            share = oi_share(oi, key, days[f - 5])
            side = quintile_side(hist, dss)
            ahead = (
                int(share > float(np.median(share_hist[-12:])))
                if len(share_hist) >= 12 and math.isfinite(share)
                else -1
            )
            rows.append({"root": r, "key": key, "entry": f - 5, "dss": dss, "side": side,
                         "oi_ahead": ahead, "n_hist": len(hist)})  # fmt: skip
            if math.isfinite(dss):
                hist.append(dss)
            if math.isfinite(share):
                share_hist.append(share)
    return pd.DataFrame(rows)


def rollpres_arm(sign: int, *, delay: int = 0) -> Callable[[str], Ledger]:
    """ROLLPRES-1 builder (ruling 17): H1 sign=-1 (top -> short), S1 sign=+1."""

    def build(name: str) -> Ledger:
        i0, i1 = window_bounds(name)
        tab = rollpres_table()
        led = empty_ledger(i0, i1)
        for r in ROOTS:
            sub = tab.loc[(tab["root"] == r) & (tab["side"] != 0)]
            trig = {
                int(e) + delay: sign * int(s)
                for e, s in zip(sub["entry"], sub["side"], strict=True)
                if i0 <= int(e) <= i1
            }
            led = led + run_unit(market(r), trig, 10 - delay, i0, i1)
        return led

    return build


@cache
def oishock_triggers(root: str) -> dict[int, int]:
    """Rulings 19-22: OISHOCK-1 trigger directions per session index (all windows)."""
    pcf, psf = bar_aggregates(root)
    days = sessions()
    pos = {d: k for k, d in enumerate(days)}
    p20 = contract_field(pcf, "px0820")
    p50 = contract_field(pcf, "px0850")
    p15 = contract_field(pcf, "px1500")
    vol = np.full(len(days), np.nan)
    psf = psf.loc[psf["sday"].isin(pos)]
    vol[[pos[d] for d in psf["sday"]]] = psf["vol_win"].to_numpy(dtype=float)
    mk = market(root)
    con = traded_contract()
    excl = release_days() | fomc_days(scheduled_only=False) | auction_days()
    nan = np.full(len(days), np.nan)
    moves = np.full(len(days), np.nan)
    keep = np.full(len(days), np.nan)
    for i in range(len(days)):
        k = int(con[i])
        a, b, c = (p20.get(k, nan)[i], p50.get(k, nan)[i], p15.get(k, nan)[i])
        if math.isfinite(a) and math.isfinite(b):
            moves[i] = (b - a) * 100.0 / mk.dv01[i]
            if math.isfinite(c) and b != a:
                keep[i] = (c - a) / (b - a)
    out: dict[int, int] = {}
    vh: list[float] = []
    mh: list[float] = []
    for i, d in enumerate(days):
        if d not in excl and d.weekday() != 3:
            s = oishock_side(vol[i], vh, moves[i], mh, keep[i])
            if s != 0:
                out[i] = s
        if math.isfinite(vol[i]) and vol[i] > 0:
            vh.append(float(vol[i]))
        if math.isfinite(moves[i]):
            mh.append(float(moves[i]))
    return out


@cache
def spike_days(root: str) -> frozenset[int]:
    """Ruling 21 diagnostic: sessions whose 08:30 bar volume is >= 3x the 08:20-08:29 mean."""
    _, psf = bar_aggregates(root)
    pos = {d: k for k, d in enumerate(sessions())}
    sel = psf.loc[psf["sday"].isin(pos) & (psf["vol_0830"] >= 3 * psf["vol_pre"])]
    return frozenset(pos[d] for d in sel["sday"])


def oishock_arm(
    roots: Sequence[str], hold: int, spike: bool | None = None
) -> Callable[[str], Ledger]:
    """OISHOCK-1 builder; ``spike`` filters the reported 08:30-spike split."""

    def build(name: str) -> Ledger:
        i0, i1 = window_bounds(name)
        led = empty_ledger(i0, i1)
        for r in roots:
            trig = {i: s for i, s in oishock_triggers(r).items() if i0 <= i <= i1}
            if spike is not None:
                sp = spike_days(r)
                trig = {i: s for i, s in trig.items() if (i in sp) == spike}
            led = led + run_unit(market(r), trig, hold, i0, i1)
        return led

    return build


@cache
def oi_by_contract(root: str) -> pd.DataFrame:
    """OI rows with a value: trade date, contract key, OI and its latest receipt time."""
    t = daily_stats(root)
    t = t.loc[t["open_interest"].notna()]
    return t[["trade_date", "key", "open_interest", "open_interest_at"]]


def oi_share(oi: pd.DataFrame, key: int, decision_day: date) -> float:
    """Ruling 18: next-contract OI share on the latest trade date published by 15:00 of the day."""
    cut = ny_at(decision_day, 15)
    sub = oi.loc[(oi["trade_date"] < decision_day) & (oi["open_interest_at"] <= cut)]
    sub = sub.loc[sub["key"].isin([key, key + 3])]
    if sub.empty:
        return math.nan
    last = sub.loc[sub["trade_date"] == sub["trade_date"].max()]
    f = last.loc[last["key"] == key, "open_interest"].sum()
    n = last.loc[last["key"] == key + 3, "open_interest"].sum()
    return float(n / (f + n)) if f + n > 0 else math.nan


@cache
def aggregate_oi(root: str) -> tuple[FloatArray, list[pd.Timestamp], dict[int, set[int]]]:
    """Ruling 23: aggregate outright OI per session, its latest receipt, and the keys with OI."""
    days = sessions()
    pos = {d: k for k, d in enumerate(days)}
    oi = oi_by_contract(root)
    oi = oi.loc[oi["trade_date"].isin(pos)]
    total = np.full(len(days), np.nan)
    at: list[pd.Timestamp] = [pd.NaT] * len(days)
    keys: dict[int, set[int]] = {}
    for d, g in oi.groupby("trade_date"):
        i = pos[d]
        total[i] = float(g["open_interest"].sum())
        at[i] = g["open_interest_at"].max()
        keys[i] = {int(k) for k in g["key"]}
    return total, at, keys


def oiacc_decisions(root: str, *, simple: bool) -> tuple[dict[int, int], dict[str, int]]:
    """Rulings 23-27: decision directions per session index e (inputs through d = e - 1)."""
    days = sessions()
    mk = market(root)
    pcf, _ = bar_aggregates(root)
    hi = contract_field(pcf, "rth_high")
    lo = contract_field(pcf, "rth_low")
    total, at, keys = aggregate_oi(root)
    con = traded_contract()
    fomc = fomc_days(scheduled_only=True)
    fomc_weeks = {(d.isocalendar().year, d.isocalendar().week) for d in fomc}
    out: dict[int, int] = {}
    stats = {"late_oi": 0, "excluded": 0}
    nan = np.full(len(days), np.nan)
    for e in range(3, len(days)):
        de = days[e]
        k = int(con[e])
        near = min(contract_keys(), key=lambda c: abs(fnd_index(c) - e))
        f = fnd_index(near)
        iso = de.isocalendar()
        if f - 15 <= e <= f + 2 or (iso.year, iso.week) in fomc_weeks:
            stats["excluded"] += 1
            continue
        d = e - 1
        cut = ny_at(de, 15)
        need = (d - 2, d - 1, d) if not simple else (d - 1, d)
        if any(k not in keys.get(j, set()) or not (at[j] <= cut) for j in need):
            stats["late_oi"] += 1
            continue
        if simple:
            doi = total[d] - total[d - 1]
            p0, p1 = mk.px(k, d - 1), mk.px(k, d)
            if doi > 0 and math.isfinite(p0) and math.isfinite(p1) and p1 != p0:
                out[e] = int(np.sign(p1 - p0))
            continue
        hh = [hi.get(k, nan)[j] for j in (d - 2, d - 1, d)]
        ll = [lo.get(k, nan)[j] for j in (d - 2, d - 1, d)]
        oo = [total[j] for j in (d - 2, d - 1, d)]
        s = oiacc_side(hh, ll, oo)
        if s != 0:
            out[e] = s
    return out, stats


@cache
def _oiacc(root: str, simple: bool) -> dict[int, int]:
    """Cached OIACC-1 decisions."""
    return oiacc_decisions(root, simple=simple)[0]


def oiacc_arm(roots: Sequence[str], *, simple: bool) -> Callable[[str], Ledger]:
    """OIACC-1 builder: H1/S2 hold 3 sessions; S1 (simple) holds 1."""

    def build(name: str) -> Ledger:
        i0, i1 = window_bounds(name)
        led = empty_ledger(i0, i1)
        for r in roots:
            trig = {i: s for i, s in _oiacc(r, simple).items() if i0 <= i <= i1}
            led = led + run_unit(market(r), trig, 1 if simple else 3, i0, i1)
        return led

    return build


@cache
def xrun_by_root(root: str) -> dict[int, int]:
    """Ruling 28: trend-direction XRUN8-1 triggers on C(d)'s own settlement history."""
    mk = market(root)
    con = traded_contract()
    trig_by_key = {k: xrun_triggers(arr) for k, arr in mk.settle.items()}
    out: dict[int, int] = {}
    for i in range(len(sessions())):
        s = trig_by_key.get(int(con[i]), {}).get(i, 0)
        if s:
            out[i] = s
    return out


def xrun_arm(roots: Sequence[str], sign: int, *, delay: int = 0) -> Callable[[str], Ledger]:
    """XRUN8-1 builder: sign=+1 trend (H1/S2), -1 fade (S1)."""

    def build(name: str) -> Ledger:
        i0, i1 = window_bounds(name)
        led = empty_ledger(i0, i1)
        for r in roots:
            trig = {
                i + delay: sign * s for i, s in xrun_by_root(r).items() if i0 <= i + delay <= i1
            }
            led = led + run_unit(market(r), trig, 10 - delay, i0, i1)
        return led

    return build


def tdm_arm(root: str, *, skip: frozenset[int] = frozenset()) -> Callable[[str], Ledger]:
    """TDM10-1 builder (ruling 29): long from trading day 9 to trading day 12."""

    def build(name: str) -> Ledger:
        i0, i1 = window_bounds(name)
        days = sessions()
        tdm = trading_day_numbers(days)
        trig = {i: 1 for i in range(i0, i1 + 1) if tdm[i] == 9 and days[i].month not in skip}
        return run_unit(market(root), trig, 3, i0, i1)

    return build


CARDS: Final[dict[str, list[Arm]]] = {
    "NBTIME-1": [
        Arm(cid="NBTIME-1/H1/zn-short", build=nbtime_arm(("ZN",), -1)),
        Arm(cid="NBTIME-1/S1/zn-long", build=nbtime_arm(("ZN",), 1)),
        Arm(cid="NBTIME-1/S2/strip", build=nbtime_arm(("ZT", "ZF", "ZN", "ZB"), -1)),
    ],
    "ROLLPRES-1": [
        Arm(cid="ROLLPRES-1/H1/pool-short", build=rollpres_arm(-1)),
        Arm(cid="ROLLPRES-1/S1/pool-long", build=rollpres_arm(1)),
    ],
    "OISHOCK-1": [
        Arm(cid="OISHOCK-1/H1/zn-3d", build=oishock_arm(("ZN",), 3)),
        Arm(cid="OISHOCK-1/S1/zn-1d", build=oishock_arm(("ZN",), 1)),
        Arm(cid="OISHOCK-1/S2/zn-5d", build=oishock_arm(("ZN",), 5)),
        Arm(cid="OISHOCK-1/S3/pool", build=oishock_arm(("ZF", "ZN", "UB"), 3)),
    ],
    "OIACC-1": [
        Arm(cid="OIACC-1/H1/zn-3d", build=oiacc_arm(("ZN",), simple=False)),
        Arm(cid="OIACC-1/S1/zn-simple", build=oiacc_arm(("ZN",), simple=True)),
        Arm(cid="OIACC-1/S2/pool", build=oiacc_arm(ROOTS, simple=False)),
    ],
    "XRUN8-1": [
        Arm(cid="XRUN8-1/H1/pool-trend", build=xrun_arm(ROOTS, 1)),
        Arm(cid="XRUN8-1/S1/pool-fade", build=xrun_arm(ROOTS, -1)),
        Arm(cid="XRUN8-1/S2/zn-trend", build=xrun_arm(("ZN",), 1)),
    ],
    "TDM10-1": [
        Arm(cid="TDM10-1/H1/zn", build=tdm_arm("ZN")),
        Arm(cid="TDM10-1/S1/zb", build=tdm_arm("ZB")),
        Arm(cid="TDM10-1/S2/zn-nonrefund", build=tdm_arm("ZN", skip=frozenset({2, 5, 8, 11}))),
    ],
}

DIAGNOSTICS: Final[dict[str, list[tuple[str, Callable[[str], Ledger]]]]] = {
    "ROLLPRES-1": [("H1 one-session delay", rollpres_arm(-1, delay=1))],
    "XRUN8-1": [("H1 one-session delay", xrun_arm(ROOTS, 1, delay=1))],
    "OISHOCK-1": [
        ("H1 on 08:30-spike sessions", oishock_arm(("ZN",), 3, spike=True)),
        ("H1 on non-spike sessions", oishock_arm(("ZN",), 3, spike=False)),
    ],
}


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


def clean(obj: Any) -> Any:
    """JSON-ready copy without non-finite numbers (dropped) or numpy scalars."""
    if isinstance(obj, Mapping):
        out = {}
        for k, v in obj.items():
            c = clean(v)
            if c is not None:
                out[str(k)] = c
        return out
    if isinstance(obj, list | tuple):
        return [clean(v) for v in obj if clean(v) is not None]
    if isinstance(obj, bool | np.bool_):
        return bool(obj)
    if isinstance(obj, int | np.integer):
        return int(obj)
    if isinstance(obj, float | np.floating):
        return round(float(obj), 6) if math.isfinite(float(obj)) else None
    return obj


def code_hash() -> str:
    """sha256 of this script."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial_rows(cid: str, st: Mapping[str, Mapping[str, Any]], code: str) -> list[Row]:
    """Rows for ``trials.jsonl`` (finite values only)."""
    rows: list[Row] = []

    def add(sample: str, metric: str, value: Any, unit: str, n: int) -> None:
        if value is None or isinstance(value, bool):
            return
        v = float(value)
        if not math.isfinite(v):
            return
        rows.append({
            "candidate_id": cid, "run_id": RUN_ID, "sample": sample, "metric": metric,
            "value": round(v, 6), "unit": unit, "n_obs": int(n), "cost_id": COST_ID,
            "code": code, "status": "ok", "note": NOTE,
        })  # fmt: skip

    for sample, s in st.items():
        n = int(s["events"])
        add(sample, "n", n, "count", n)
        add(sample, "triggers", s["triggers"], "count", n)
        ev = s.get("event", {})
        for m, u in (
            ("gross_bp", "bp"), ("net_bp", "bp"), ("round_trip_bp", "bp"),
            ("gross_over_rt", "ratio"), ("stress_net_bp", "bp"), ("t", "t"),
            ("top5_share", "ratio"), ("hit_rate", "ratio"),
        ):  # fmt: skip
            add(sample, f"{m}_per_event" if u == "bp" else f"event_{m}", ev.get(m), u, n)
        add(sample, "gross_bp_per_event_register", ev.get("gross_bp"), "bp", n)
        dl = s["daily"]
        add(sample, "daily_net_mean_bp", dl.get("mean"), "bp", s["sessions"])
        add(sample, "daily_t_floored", dl.get("t_floored"), "t", s["sessions"])
        add(sample, "daily_t_nw21", dl.get("t_nw21"), "t", s["sessions"])
        add(sample, "gross_daily_t_floored", s["daily_gross"].get("t_floored"), "t", s["sessions"])
        add(sample, "corr_eom1", s.get("corr_eom1"), "corr", s["sessions"])
        for y, v in s["by_year"].items():
            add(sample, f"net_bp_per_event_{y}", v.get("net_bp_per_event"), "bp", v["events"])
    return rows


def run() -> dict[str, Any]:
    """Screen every arm in every window, write ``results.json`` and ``trials.jsonl``."""
    code = code_hash()
    eoms = {w: eom_proxy(w) for w in WINDOWS}
    eoms_nb = {
        "development": eom_proxy("development")[
            window_bounds("development", NB_DEV_START)[0] - window_bounds("development")[0] :
        ],
        "validation": eoms["validation"],
        "recent": eoms["recent"],
    }
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "desk_v2": "not reported (UST_DESK_V2_BP not set)"
        if not os.environ.get("UST_DESK_V2_BP")
        else "set but not used",
        "cards": {},
    }
    rows: list[Row] = []
    for card, arms in CARDS.items():
        res: dict[str, Any] = {"arms": {}}
        p_dev: dict[str, float] = {}
        for arm in arms:
            st: dict[str, Any] = {}
            leds: dict[str, Ledger] = {}
            for w in WINDOWS:
                led = arm.build(w)
                leds[w] = led
                e = eoms_nb[w] if card == "NBTIME-1" else eoms[w]
                st[w] = ledger_stats(led, e)
            gates = l0_gates(st["development"], st["validation"], leds["development"])
            adm = admission(st)
            p_dev[arm.cid] = p_two(st["development"]["daily"].get("t_floored", math.nan))
            res["arms"][arm.cid] = {"windows": st, "l0": gates, "admission": adm}
            rows += trial_rows(arm.cid, st, code)
            print(card, arm.cid, {w: (st[w]["events"], round(st[w].get("event", {}).get(
                "net_bp", math.nan), 3), round(st[w]["daily"].get("t_floored", math.nan), 2))
                for w in WINDOWS})  # fmt: skip
        res["holm_dev"] = holm(p_dev)
        diag: dict[str, Any] = {}
        for label, build in DIAGNOSTICS.get(card, []):
            diag[label] = {w: ledger_stats(build(w), eoms[w]) for w in WINDOWS}
        res["diagnostics"] = diag
        results["cards"][card] = res
    results["cards"]["NBTIME-1"]["skips"] = {
        r: {w: nbtime_signals(r, *window_bounds(w, NB_DEV_START if w == "development" else None))[1]
            for w in WINDOWS} for r in ("ZT", "ZF", "ZN", "ZB")
    }  # fmt: skip
    tab = rollpres_table()
    rp: dict[str, Any] = {}
    for w in WINDOWS:
        i0, i1 = window_bounds(w)
        sub = tab.loc[(tab["entry"] >= i0) & (tab["entry"] <= i1)]
        rp[w] = {
            "rolls": len(sub),
            "with_12_prior": int((sub["n_hist"] >= 12).sum()),
            "top": int((sub["side"] == 1).sum()),
            "bottom": int((sub["side"] == -1).sum()),
        }
    results["cards"]["ROLLPRES-1"]["roll_counts"] = rp
    results["cards"]["ROLLPRES-1"]["oi_pace_split"] = rollpres_oi_split()
    results["cards"]["OIACC-1"]["decision_counts"] = {
        r: oiacc_decisions(r, simple=False)[1] for r in ROOTS
    }
    results["sealed_max"] = max(SEALED_MAX).isoformat()
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1, sort_keys=True) + "\n")
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return results


def rollpres_oi_split() -> dict[str, Any]:
    """Ruling 18: ROLLPRES-1 H1 event net split by the OI-pace conditioner, per window."""
    tab = rollpres_table()
    out: dict[str, Any] = {}
    for w in WINDOWS:
        led = rollpres_arm(-1)(w)
        ahead = {
            (r, int(e)): int(a)
            for r, e, a in tab[["root", "entry", "oi_ahead"]].itertuples(index=False, name=None)
        }
        groups: dict[str, list[float]] = {"ahead": [], "behind": [], "unknown": []}
        for ev in led.events:
            a = ahead.get((ev.root, ev.entry), -1)
            groups["ahead" if a == 1 else "behind" if a == 0 else "unknown"].append(ev.net)
        out[w] = {
            g: {"events": len(v), "net_bp_per_event": float(np.mean(v)) if v else math.nan}
            for g, v in groups.items()
        }
    return out


if __name__ == "__main__":
    run()
