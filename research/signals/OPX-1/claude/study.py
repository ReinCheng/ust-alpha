"""OPX-1 round 1 (claude): pinning of ZN to the largest open-interest strike on option expiry days.

Implements the pre-registration ``research/signals/OPX-1/README.md`` and the brief
``research/briefs/signal_opx1_study.md`` for development (2011-2018) and validation (2019-2022).
The holdout is absent from the extract and never touched.

Run (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/OPX-1/claude/study.py

Writes ``results.json``, ``trials.jsonl`` and ``days.csv`` next to this file. Deterministic (one
fixed seed, used only by the causality self-check). Times are America/New_York unless named.
Returns are bp of yield per unit (USD 3k DV01); distances and strikes are contract points.
Delivered files carry no raw prices, volumes or per-strike open interest.
"""

import bisect
import datetime as dt
import hashlib
import json
import math
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import opx1

OUT = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
CT = ZoneInfo("America/Chicago")
SEED = 20261205
RUN_ID = "claude-r1-20261205"
HOLDOUT_START = dt.date(2023, 1, 1)
BURN_IN_START = dt.date(2010, 6, 1)
WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2011, 1, 1), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
WINDOW_YEARS = {"development": 8.0, "validation": 4.0}
DURATION = {"ZN": 6.3, "ZF": 4.1}  # README item 8
ORDER_K = 3.0  # USD k DV01 per order (the only public desk-cost size)
EXIT_FACTOR = 2.0  # README item 9: the exit pays two times the desk cost
BAND_LO, BAND_HI = 1 / 32, 3 / 8  # README item 7, points
NEAR_P0, NEAR_SP = 1.0, 1.5  # README item 6, points
EPS = 1e-9
COMMISSION_USD = 2.5  # tick-v1: per contract per round trip
GROUPS = ("standard", "Friday", "Monday-Thursday")
# README item 3c: early closes (expiry 12:00 or 12:15 Chicago) and non-sessions, dated before 2023.
EARLY_CLOSE = frozenset(
    dt.date.fromisoformat(s)
    for s in ("2015-12-24", "2016-03-24", "2018-07-03", "2019-07-03", "2019-12-24", "2019-12-31")
)
NON_SESSION = frozenset({dt.date(2014, 10, 3), dt.date(2018, 12, 5)})
NO_SETTLE_SESSION = dt.date(2020, 6, 30)  # regular session without a futures settlement


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """Minute-of-day clock (New York) of decision, entry and exit bars."""

    decision: int = 9 * 60 + 59
    decision_from: int = 9 * 60 + 45
    entry_from: int = 10 * 60
    entry_to: int = 10 * 60 + 14
    exit_bar: int = 14 * 60 + 59
    exit_from: int = 14 * 60


H1_CLOCK = Clock()
NOON_CLOCK = Clock(
    decision=11 * 60 + 59, decision_from=11 * 60 + 45, entry_from=12 * 60, entry_to=12 * 60 + 14
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """One evaluated rule: pin choice, clock, event filter, groups and sizing."""

    name: str
    pin: str = "max_oi"  # max_oi | small_oi | oi_change
    clock: Clock = H1_CLOCK
    drop_events: bool = True
    groups: tuple[str, ...] = GROUPS
    sizing: str = "unit"  # unit | oi_size


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """One contract's 1-minute bars of one session (minute of day New York, open, close)."""

    minute: npt.NDArray[np.int64]
    open: npt.NDArray[np.float64]
    close: npt.NDArray[np.float64]

    def close_at(self, minute: int, fallback_from: int) -> float | None:
        """Close of the bar starting at ``minute``; else the last bar in [fallback_from, minute]."""
        hit = np.flatnonzero(self.minute == minute)
        if hit.size:
            return float(self.close[hit[0]])
        ok = np.flatnonzero((self.minute >= fallback_from) & (self.minute <= minute))
        return float(self.close[ok[-1]]) if ok.size else None

    def first_open(self, start: int, end: int) -> float | None:
        """Open of the first bar starting in [start, end]."""
        ok = np.flatnonzero((self.minute >= start) & (self.minute <= end))
        return float(self.open[ok[0]]) if ok.size else None


type BarIndex = dict[tuple[int, str, dt.date], Bars]


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Public calendars and session lists (all dated before 2023)."""

    bls: frozenset[dt.date]
    fomc_statement: frozenset[dt.date]
    fomc_minutes: frozenset[dt.date]
    auction_1300: frozenset[dt.date]
    roll_days: frozenset[dt.date]
    trading_days: tuple[dt.date, ...]
    panel_sessions: tuple[dt.date, ...]
    front_symbol: Mapping[dt.date, str]
    zn_expiry_days: frozenset[dt.date]
    front_volume: Mapping[dt.date, float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Everything one family's study reads (frames may be corrupted by the self-check)."""

    family: str
    oi: pd.DataFrame
    bars: BarIndex
    expiry_table: pd.DataFrame
    cal: Calendars
    cost_bp: float  # desk cost of one USD 3k DV01 order (never written out)
    tick: Mapping[tuple[int, str], float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Day:
    """Price-free facts of one expiry day known by 10:00 (open interest, exclusions, flags)."""

    date: dt.date
    series: tuple[str, ...]
    group: str
    events: tuple[str, ...]  # exclusions a-b
    hard: tuple[str, ...]  # exclusions c-d
    p: dt.date | None
    u_sym: str | None
    u_id: int | None
    s_p: float | None
    oi: dict[float, float] = field(default_factory=dict)
    oi_last: dict[float, float] = field(default_factory=dict)
    oi_change: dict[float, float] = field(default_factory=dict)
    series_oi: float = 0.0
    late_rows: int = 0
    one_side_strikes: int = 0
    n_strikes: int = 0
    flags: dict[str, bool] = field(default_factory=dict)


@dataclass(frozen=True, slots=True, kw_only=True)
class Result:
    """Outcome of one rule on one expiry day; ``k`` and prices stay in memory only."""

    date: dt.date
    group: str
    status: str  # traded | flat | excluded
    reasons: tuple[str, ...] = ()
    k: float | None = None
    p0: float | None = None
    dist: float | None = None
    side: int = 0
    weight: float = 0.0
    gross: float = 0.0
    net: float = 0.0
    stress: float = 0.0
    closer: bool | None = None
    dist_change: float | None = None


# --------------------------------------------------------------------------------------------
# Loading


def group_of(labels: Sequence[str]) -> str:
    """Group of an expiry day from its series' labels (standard, then Friday, then Mon-Thu)."""
    if any(lab in {"quarterly", "serial_monthly"} for lab in labels):
        return "standard"
    if "friday" in labels:
        return "Friday"
    return "Monday-Thursday"


def load_bars(family: str) -> BarIndex:
    """Index the series' own underlying 1-minute bars by (id, symbol, session)."""
    u = opx1.underlying_1m(family)
    ny = u["ts"].dt.tz_localize("UTC").dt.tz_convert(NY)
    u = u.assign(
        session=u["session_date"].dt.date,
        ny_date=ny.dt.date,
        minute=(ny.dt.hour * 60 + ny.dt.minute).astype(np.int64),
    )
    if not (u["ny_date"] == u["session"]).all():
        msg = "underlying bar outside its New York session date"
        raise ValueError(msg)
    if u["session"].max() >= HOLDOUT_START:
        msg = "holdout-dated bar in the extract"
        raise ValueError(msg)
    u = u.sort_values(["underlying_id", "underlying", "session", "minute"])
    return {
        (int(k[0]), str(k[1]), k[2]): Bars(
            minute=g["minute"].to_numpy(np.int64),
            open=g["open"].to_numpy(np.float64),
            close=g["close"].to_numpy(np.float64),
        )
        for k, g in u.groupby(["underlying_id", "underlying", "session"], sort=False)
    }


def load_oi(family: str) -> pd.DataFrame:
    """Open-interest rows with plain dates; checks the holdout is absent."""
    o = opx1.option_oi(family)
    o = o.assign(
        trade_date=pd.to_datetime(o["trade_date"]).dt.date,
        expiry_date=pd.to_datetime(o["expiry_date"]).dt.date,
    )
    if o["expiry_date"].max() >= HOLDOUT_START or o["available_at"].max() >= pd.Timestamp(
        HOLDOUT_START, tz="UTC"
    ):
        msg = "holdout-dated open interest in the extract"
        raise ValueError(msg)
    return pd.DataFrame(o)


def load_calendars(oi_frames: Sequence[pd.DataFrame]) -> Calendars:
    """Event calendars, trading days, panel sessions, rolls and ZN front volume."""
    bls = frozenset(opx1.bls_0830()["date"].dt.date)
    fe = frozenset(opx1.fomc_events()["date"].dt.date)
    fd = opx1.fomc_dates()
    minutes = frozenset(fd.loc[fd["kind"] == "minutes", "date"].dt.date)
    au = opx1.auctions()
    a1300 = frozenset(au.loc[au["closing_time_comp"] == "01:00 PM", "auction_date"].dt.date)
    ro = opx1.rolls()
    ro = ro[ro["root"] == "ZN"]
    rolls = frozenset(ro.loc[ro["rolled"], "session_date"].dt.date)
    front = dict(zip(ro["session_date"].dt.date, ro["front_symbol"], strict=True))
    se = opx1.sessions()
    sd = pd.to_datetime(se["session_date"]).dt.date
    last = se["last_bar_ny"]
    regular = (last.dt.date == sd) & (last.dt.hour >= 13)
    panel: set[dt.date] = {NO_SETTLE_SESSION}
    for o in oi_frames:
        panel |= set(o.loc[o["futures_session"], "trade_date"])
    trading = sorted({*sd[regular], *panel})
    zn_exp = frozenset(
        pd.to_datetime(opx1.expiries().query("family == 'ZN'")["expiry_date"]).dt.date
    )
    b = opx1.bars_1m("ZN")
    vol = b[b["is_front"]].groupby("session_date")["volume"].sum()
    front_volume = {pd.Timestamp(k).date(): float(v) for k, v in vol.items()}
    return Calendars(
        bls=bls,
        fomc_statement=fe,
        fomc_minutes=minutes,
        auction_1300=a1300,
        roll_days=rolls,
        trading_days=tuple(trading),
        panel_sessions=tuple(sorted(panel)),
        front_symbol=front,
        zn_expiry_days=zn_exp,
        front_volume=front_volume,
    )


def load_ticks(family: str, bars: BarIndex) -> dict[tuple[int, str], float]:
    """Tick (points) of each underlying by instrument id and symbol, checked on its dates."""
    keys = {(k[0], k[1]) for k in bars}
    dates: dict[tuple[int, str], list[dt.date]] = {}
    for k in bars:
        dates.setdefault((k[0], k[1]), []).append(k[2])
    ins = opx1.instruments()
    ins = ins[(ins["root"] == family) & (ins["instrument_class"] == "F")]
    out: dict[tuple[int, str], float] = {}
    for iid, sym in keys:
        m = ins[(ins["instrument_id"] == iid) & (ins["raw_symbol"] == sym)]
        lo, hi = min(dates[iid, sym]), max(dates[iid, sym])
        m = m[(m["first_seen"].dt.date <= lo) & (m["last_seen"].dt.date >= hi)]
        ticks = set(m["min_price_increment"].dropna())
        if len(ticks) != 1:
            msg = f"tick of {sym} ({iid}) not unique on its dates: {ticks}"
            raise ValueError(msg)
        out[iid, sym] = float(ticks.pop())
    return out


def load_inputs(family: str, cal: Calendars, oi: pd.DataFrame) -> Inputs:
    """Assemble one family's inputs; the desk cost comes from the extract's table at 3k."""
    table = desk_cost.load(opx1.study_dir() / "desk_cost.toml")
    bars = load_bars(family)
    e = opx1.expiries()
    e = e[e["family"] == family].assign(expiry_date=lambda x: pd.to_datetime(x["expiry_date"]))
    # A definition version with fewer than two listed strikes is not a series (OZNU1 dated
    # 2011-09-21: one strike, no open interest); it is dropped and listed in data_notes.
    e = e[e["listed_strikes"] >= 2].assign(expiry_date=e["expiry_date"].dt.date)
    return Inputs(
        family=family,
        oi=oi,
        bars=bars,
        expiry_table=e,
        cal=cal,
        cost_bp=table[family].order_cost_bp(ORDER_K),
        tick=load_ticks(family, bars),
    )


# --------------------------------------------------------------------------------------------
# Price-free day facts (known by 10:00 New York of the expiry day)


def cutoff_utc(d: dt.date, hhmm: tuple[int, int] = (10, 0)) -> pd.Timestamp:
    """10:00:00 New York of ``d`` as a UTC timestamp."""
    return pd.Timestamp(dt.datetime(d.year, d.month, d.day, *hhmm, tzinfo=NY)).tz_convert("UTC")


def prev_session(sessions: Sequence[dt.date], d: dt.date, back: int = 0) -> dt.date | None:
    """The last panel futures session before ``d`` (``back`` sessions further back)."""
    i = bisect.bisect_left(sessions, d) - 1 - back
    return sessions[i] if i >= 0 else None


def as_map(x: pd.Series) -> dict[float, float]:
    """A strike-indexed series as a plain {strike: value} dict."""
    return dict(zip(x.index.to_numpy(float).tolist(), x.to_numpy(float).tolist(), strict=True))


def strike_oi(rows: pd.DataFrame, cut: pd.Timestamp, *, use_last: bool = False) -> pd.Series:
    """Call plus put open interest by strike from the strike-sides known at ``cut``."""
    known = rows[rows["available_at"] <= cut]
    val = known["open_interest"].astype(float)
    if use_last:
        val = val.where(known["last_changed_at"] > cut, known["open_interest_last"].astype(float))
    return val.groupby(known["strike_px"]).sum()


def choose_underlying(rows: pd.DataFrame, front: str | None) -> tuple[str, int]:
    """README item 4: the underlying on more rows of p; ties: the one front on d."""
    counts = rows.groupby(["underlying", "underlying_id"]).size().sort_values(ascending=False)
    top = counts[counts == counts.iloc[0]]
    if len(top) > 1:
        pick = [k for k in top.index if k[0] == front]
        key = pick[0] if pick else top.index[0]
    else:
        key = top.index[0]
    return str(key[0]), int(key[1])


def oi_increase(level: pd.Series, rows5: pd.DataFrame) -> dict[float, float]:
    """Secondary 6: OI(K) at p minus OI(K) five sessions earlier (first values)."""
    if rows5.empty:  # the series had no rows then: the increase is the level
        return as_map(level)
    old = rows5["open_interest"].astype(float).groupby(rows5["strike_px"]).sum()
    both = level.index.intersection(old.index)
    return {float(k): float(level[k] - old[k]) for k in both}


def day_flags(d: dt.date, group: str, cal: Calendars) -> dict[str, bool]:
    """Diagnostic flags of an expiry day: month-end window, EOM-1 hold, minutes, auction, roll."""
    month = [t for t in cal.trading_days if (t.year, t.month) == (d.year, d.month)]
    eom = d in month[-4:]
    hold = d in month[-3:]
    monday = d - dt.timedelta(days=d.weekday())
    week = {monday + dt.timedelta(days=i) for i in range(5)}
    return {
        "eom_window": eom,
        "eom1_holding": hold,
        "fomc_minutes": d in cal.fomc_minutes,
        "auction_1300": d in cal.auction_1300,
        "roll_week": group == "standard" and bool(week & cal.roll_days),
    }


def build_day(inp: Inputs, d: dt.date, ex: pd.DataFrame, oi_d: pd.DataFrame) -> Day:
    """Collect the 10:00-known facts of expiry day ``d`` (README items 2-6)."""
    cal = inp.cal
    series = tuple(sorted(set(ex["series"])))
    group = group_of(list(ex["weekday_label"]))
    events = tuple(
        r
        for r, hit in (
            ("a: BLS 08:30 release", d in cal.bls),
            ("b: FOMC statement", d in cal.fomc_statement),
        )
        if hit
    )
    hard: list[str] = []
    ct_times = set(ex["expiry_at"].dt.tz_convert(CT).dt.strftime("%H:%M"))
    if d in EARLY_CLOSE or ct_times & {"12:00", "12:15"}:
        hard.append("c: early close")
    if d in NON_SESSION:
        hard.append("c: not a CME session")
    p = prev_session(cal.panel_sessions, d)
    flags = day_flags(d, group, cal)
    rows_p = oi_d[oi_d["trade_date"] == p] if p else oi_d.iloc[:0]
    if rows_p.empty:
        hard.append("d: no open interest of the series for the previous session")
        return Day(
            date=d,
            series=series,
            group=group,
            events=events,
            hard=tuple(hard),
            p=p,
            u_sym=None,
            u_id=None,
            s_p=None,
            flags=flags,
        )
    u_sym, u_id = choose_underlying(rows_p, cal.front_symbol.get(d))
    rows_u = rows_p[(rows_p["underlying"] == u_sym) & (rows_p["underlying_id"] == u_id)]
    cut = cutoff_utc(d)
    late = int((rows_u["available_at"] > cut).sum())
    level = strike_oi(rows_u, cut)
    if level.empty:
        hard.append("d: no open interest of the series received by 10:00")
    sides = rows_u[rows_u["available_at"] <= cut].groupby("strike_px")["side"].nunique()
    settle = rows_u["future_settle_px"].dropna().unique()
    if len(settle) > 1:
        msg = f"{d}: several settlements of {u_sym} on {p}"
        raise ValueError(msg)
    p5 = prev_session(cal.panel_sessions, d, back=5)
    rows5 = oi_d[(oi_d["trade_date"] == p5) & (oi_d["underlying"] == u_sym)]
    return Day(
        date=d,
        series=series,
        group=group,
        events=events,
        hard=tuple(hard),
        p=p,
        u_sym=u_sym,
        u_id=u_id,
        s_p=float(settle[0]) if len(settle) else None,
        oi=as_map(level),
        oi_last=as_map(strike_oi(rows_u, cut, use_last=True)),
        oi_change=oi_increase(level, rows5),
        series_oi=float(level.sum()),
        late_rows=late,
        one_side_strikes=int((sides < 2).sum()),
        n_strikes=len(level),
        flags=flags,
    )


def build_days(inp: Inputs) -> list[Day]:
    """Every expiry day of the family from the burn-in start to 2022 (one Day each)."""
    e = inp.expiry_table
    e = e[(e["expiry_date"] >= BURN_IN_START) & (e["expiry_date"] < HOLDOUT_START)]
    oi_by_exp = dict(list(inp.oi.groupby("expiry_date")))
    empty = inp.oi.iloc[:0]
    out = []
    for d, ex in e.groupby("expiry_date", sort=True):
        oi_d = oi_by_exp.get(d, empty)
        oi_d = oi_d[oi_d["series"].isin(set(ex["series"]))]
        out.append(build_day(inp, cast(dt.date, d), ex, oi_d))
    return out


# --------------------------------------------------------------------------------------------
# Rules


def candidates(day: Day, p0: float) -> dict[float, float]:
    """README item 6: strikes with known OI within 1.0 of P0 and 1.5 of S_p (if S_p is known)."""
    return {
        k: v
        for k, v in day.oi.items()
        if abs(k - p0) <= NEAR_P0 + EPS and (day.s_p is None or abs(k - day.s_p) <= NEAR_SP + EPS)
    }


def pin_max(values: Mapping[float, float], p0: float) -> float | None:
    """Largest value; ties: nearer P0, then lower strike."""
    if not values:
        return None
    return min(values, key=lambda k: (-values[k], abs(k - p0), k))


def pin_small(cand: Mapping[float, float], p0: float, k_star: float | None) -> float | None:
    """Benchmark (b): nearest P0 among the bottom third of candidate OI (K_s != K*)."""
    if not cand:
        return None
    q = float(np.quantile(np.array(list(cand.values())), 1 / 3))
    pool = {k: v for k, v in cand.items() if v <= q + EPS and k != k_star}
    if not pool:
        return None
    return min(pool, key=lambda k: (abs(k - p0), pool[k], k))


def pick_strike(
    day: Day, p0: float, pin: str, *, use_last: bool = False
) -> tuple[float | None, str]:
    """The rule's target strike or the reason for none."""
    oi_map = day.oi_last if use_last else day.oi
    cand = candidates(replace(day, oi=oi_map), p0)
    k_star = pin_max(cand, p0)
    match pin:
        case "max_oi":
            if k_star is None:
                return None, "flat: no candidate strike"
            if cand[k_star] <= 0:
                return None, "flat: OI(K*) = 0"
            return k_star, ""
        case "small_oi":
            k = pin_small(cand, p0, k_star)
            return (k, "") if k is not None else (None, "flat: no small-OI strike")
        case "oi_change":
            inc = {k: day.oi_change[k] for k in cand if day.oi_change.get(k, 0.0) > 0}
            k = pin_max(inc, p0)
            return (k, "") if k is not None else (None, "flat: no positive OI increase")
    msg = f"unknown pin {pin!r}"
    raise ValueError(msg)


def stress_bp(inp: Inputs, key: tuple[int, str], price: float) -> float:
    """tick-v1 stress per unit: one tick + USD 2.50 per contract round trip, plus one exit tick."""
    dur = DURATION[inp.family]
    tick_bp = 1e4 * inp.tick[key] / price / dur
    commission_bp = COMMISSION_USD / (0.1 * price * dur)  # USD per bp per contract = 0.1 P D
    return 2.0 * tick_bp + commission_bp


def run_trade(
    inp: Inputs, day: Day, bars: Bars, *, k: float, p0: float, clock: Clock, weight: float
) -> Result:
    """Hold -sign(P0 - K) x weight units from the entry bar's open to the exit bar's close."""
    dist = p0 - k
    base = Result(date=day.date, group=day.group, status="flat", k=k, p0=p0, dist=dist)
    if not BAND_LO - EPS <= abs(dist) <= BAND_HI + EPS:
        return replace(base, reasons=("flat: |P0 - K| outside 1/32..3/8",))
    entry = bars.first_open(clock.entry_from, clock.entry_to)
    exit_px = bars.close_at(clock.exit_bar, clock.exit_from)
    if entry is None or exit_px is None:
        return replace(base, status="excluded", reasons=("e: entry or exit bar missing",))
    side = -int(np.sign(dist))
    gross = weight * side * 1e4 * (exit_px - entry) / entry / DURATION[inp.family]
    cost = abs(weight) * (1.0 + EXIT_FACTOR) * inp.cost_bp
    key = (int(day.u_id or 0), str(day.u_sym))
    return replace(
        base,
        status="traded",
        side=side,
        weight=weight,
        gross=gross,
        net=gross - cost,
        stress=gross - abs(weight) * stress_bp(inp, key, entry),
        closer=abs(exit_px - k) < abs(dist),
        dist_change=abs(exit_px - k) - abs(dist),
    )


def evaluate(
    inp: Inputs, day: Day, rule: Rule, weight: float | None = 1.0, *, use_last: bool = False
) -> Result:
    """Apply ``rule`` to one expiry day (exclusions a-e, pin, band, trade)."""
    reasons = [*(day.events if rule.drop_events else ()), *day.hard]
    if day.group not in rule.groups:
        reasons.append("group not in rule")
    bars = inp.bars.get((int(day.u_id or 0), str(day.u_sym), day.date))
    p0 = bars.close_at(rule.clock.decision, rule.clock.decision_from) if bars else None
    if not reasons and (bars is None or p0 is None):
        reasons.append("e: decision bar missing")
    if (
        not reasons
        and bars is not None
        and (
            bars.first_open(rule.clock.entry_from, rule.clock.entry_to) is None
            or bars.close_at(rule.clock.exit_bar, rule.clock.exit_from) is None
        )
    ):
        reasons.append("e: entry or exit bar missing")
    if reasons:
        return Result(date=day.date, group=day.group, status="excluded", reasons=tuple(reasons))
    assert bars is not None
    assert p0 is not None
    k, why = pick_strike(day, p0, rule.pin, use_last=use_last)
    if k is None:
        return Result(date=day.date, group=day.group, status="flat", reasons=(why,), p0=p0)
    if weight is None:
        return Result(
            date=day.date,
            group=day.group,
            status="flat",
            k=k,
            p0=p0,
            reasons=("flat: fewer than 20 earlier expiries for the OI size",),
        )
    return run_trade(inp, day, bars, k=k, p0=p0, clock=rule.clock, weight=weight)


def oi_size_weights(inp: Inputs, days: Sequence[Day]) -> dict[dt.date, float | None]:
    """Secondary 2: w = x / median(x of >= 20 strictly earlier eligible expiries), in [0.25, 2]."""
    xs: list[tuple[dt.date, float]] = []
    out: dict[dt.date, float | None] = {}
    sessions = [t for t in inp.cal.trading_days if t in inp.cal.front_volume]
    for day in days:
        bars = inp.bars.get((int(day.u_id or 0), str(day.u_sym), day.date))
        p0 = bars.close_at(H1_CLOCK.decision, H1_CLOCK.decision_from) if bars else None
        if day.events or day.hard or p0 is None or day.p is None:
            out[day.date] = None
            continue
        i = bisect.bisect_right(sessions, day.p)
        v20 = float(np.mean([inp.cal.front_volume[t] for t in sessions[max(i - 20, 0) : i]]))
        x = sum(v for k, v in day.oi.items() if abs(k - p0) <= 0.5 + EPS) / v20
        earlier = [v for t, v in xs if t < day.date]
        out[day.date] = (
            float(np.clip(x / np.median(earlier), 0.25, 2.0)) if len(earlier) >= 20 else None
        )
        xs.append((day.date, x))
    return out


def run_rule(
    inp: Inputs, days: Sequence[Day], rule: Rule, weights: Mapping[dt.date, float | None] | None
) -> list[Result]:
    """Evaluate a rule on every day."""
    return [
        evaluate(inp, day, rule, weights.get(day.date) if weights is not None else 1.0)
        for day in days
    ]


# --------------------------------------------------------------------------------------------
# Statistics


def nw_lag(n: int) -> int:
    """Brief's Newey-West lag: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * float((n / 100) ** (2 / 9))), 2)


def nw_t(x: Sequence[float] | npt.NDArray[np.float64]) -> float:
    """Newey-West t of the mean (Bartlett, lag ``nw_lag``); NaN under 5 observations."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n < 5:
        return math.nan
    lag = min(nw_lag(n), n - 1)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def basic(x: npt.NDArray[np.float64], per_year: float) -> dict[str, Any]:
    """n, mean, NW t, hit rate, annualised Sharpe."""
    n = len(x)
    if n == 0:
        return {"n": 0}
    sd = float(x.std(ddof=1)) if n > 1 else math.nan
    return {
        "n": n,
        "mean": float(x.mean()),
        "nw_t": nw_t(x),
        "hit_rate": float((x > 0).mean()),
        "sharpe_annual": float(x.mean() / sd * math.sqrt(per_year)) if sd > 0 else math.nan,
    }


def concentration(net: npt.NDArray[np.float64], years: npt.NDArray[np.int64]) -> dict[str, Any]:
    """Best and worst trade, mean without each, leave-one-year-out t range."""
    if len(net) < 3:
        return {}
    ib, iw = int(np.argmax(net)), int(np.argmin(net))
    loyo = [nw_t(net[years != y]) for y in np.unique(years)]
    return {
        "best": float(net[ib]),
        "worst": float(net[iw]),
        "mean_without_best": float(np.delete(net, ib).mean()),
        "mean_without_worst": float(np.delete(net, iw).mean()),
        "loyo_t_min": float(np.nanmin(loyo)),
        "loyo_t_max": float(np.nanmax(loyo)),
    }


def trade_block(
    res: Sequence[Result], years_in_window: float, *, full: bool = True
) -> dict[str, Any]:
    """Per-trade statistics of the traded results (date order)."""
    tr = sorted((r for r in res if r.status == "traded"), key=lambda r: r.date)
    if not tr:
        return {"trades": 0}
    per_year = len(tr) / years_in_window
    net = np.array([r.net for r in tr])
    out: dict[str, Any] = {
        "trades": len(tr),
        "share_long": float(np.mean([r.side > 0 for r in tr])),
        "net": basic(net, per_year),
        "gross": basic(np.array([r.gross for r in tr]), per_year),
        "stress": basic(np.array([r.stress for r in tr]), per_year),
        "usd_per_trade": float(net.mean() * 1000 * ORDER_K),
        "usd_per_year": float(net.mean() * 1000 * ORDER_K * per_year),
    }
    if full:
        years = np.array([r.date.year for r in tr])
        out["concentration"] = concentration(net, years)
        out["by_year"] = {
            str(y): basic(net[years == y], float((years == y).sum())) for y in np.unique(years)
        }
        out["by_group"] = {
            g: basic(np.array([r.net for r in tr if r.group == g]), per_year) for g in GROUPS
        }
        out["long"] = basic(np.array([r.net for r in tr if r.side > 0]), per_year)
        out["short"] = basic(np.array([r.net for r in tr if r.side < 0]), per_year)
    return out


def in_window(r: Result | Day, w: str) -> bool:
    """Expiry date inside window ``w``."""
    lo, hi = WINDOWS[w]
    return lo <= r.date <= hi


def daily(res: Sequence[Result]) -> dict[dt.date, float]:
    """Daily net on eligible days (not excluded; zero when flat)."""
    return {r.date: (r.net if r.status == "traded" else 0.0) for r in res if r.status != "excluded"}


def daily_block(series: Mapping[dt.date, float]) -> dict[str, Any]:
    """Mean and NW t of a daily series in date order."""
    v = np.array([series[d] for d in sorted(series)])
    return {"n_days": len(v), "mean": float(v.mean()) if len(v) else math.nan, "nw_t": nw_t(v)}


# --------------------------------------------------------------------------------------------
# Benchmarks (c) and diagnostics


def placebo(inp: Inputs, days: Sequence[Day], h1: Sequence[Result]) -> list[tuple[Result, Result]]:
    """Benchmark (c): the H1 trade's K*, U, band, clock and costs on the next two clean sessions."""
    cal = inp.cal
    by_date = {d.date: d for d in days}
    out = []
    for r in h1:
        if r.status != "traded" or r.k is None:
            continue
        day = by_date[r.date]
        found = 0
        for t in cal.trading_days:
            if found == 2 or t > r.date + dt.timedelta(days=16):
                break
            bad = (
                t in cal.zn_expiry_days
                or t in cal.bls
                or t in cal.fomc_statement
                or t in EARLY_CLOSE
                or t in NON_SESSION
            )
            if t <= r.date or bad:
                continue
            bars = inp.bars.get((int(day.u_id or 0), str(day.u_sym), t))
            p0 = bars.close_at(H1_CLOCK.decision, H1_CLOCK.decision_from) if bars else None
            if bars is None or p0 is None:
                continue
            found += 1
            out.append(
                (
                    r,
                    run_trade(
                        inp, replace(day, date=t), bars, k=r.k, p0=p0, clock=H1_CLOCK, weight=1.0
                    ),
                )
            )
    return out


def binom_p(k: int, n: int) -> float:
    """Two-sided binomial p against one half."""
    return float(stats.binomtest(k, n, 0.5).pvalue) if n else math.nan


def sign_test(h1: Sequence[Result], b: Sequence[Result]) -> dict[str, Any]:
    """Diagnostic 3: share of trades ending closer to the target strike, H1 against (b)."""
    out: dict[str, Any] = {}
    counts = {}
    for name, res in (("h1", h1), ("b", b)):
        tr = [r for r in res if r.status == "traded"]
        closer = sum(bool(r.closer) for r in tr)
        ties = sum(r.dist_change == 0 for r in tr)
        counts[name] = (closer, len(tr))
        out[name] = {
            "trades": len(tr),
            "closer": closer,
            "share_closer": closer / len(tr) if tr else None,
            "ties_unchanged": ties,
            "binom_p_two_sided_vs_half": binom_p(closer, len(tr)),
            "mean_change_abs_dist_points": float(np.mean([r.dist_change for r in tr]))
            if tr
            else None,
        }
    (k1, n1), (k2, n2) = counts["h1"], counts["b"]
    if n1 and n2:
        pool = (k1 + k2) / (n1 + n2)
        se = math.sqrt(pool * (1 - pool) * (1 / n1 + 1 / n2))
        z = (k1 / n1 - k2 / n2) / se if se > 0 else math.nan
        out["h1_minus_b_share"] = k1 / n1 - k2 / n2
        out["two_proportion_z"] = z
        out["two_proportion_p_two_sided"] = float(2 * stats.norm.sf(abs(z)))
        out["note"] = "the two samples share days; the z treats them as independent"
    return out


def expanding_terciles(days: Sequence[Day], h1: Mapping[dt.date, Result]) -> dict[dt.date, int]:
    """Diagnostic 6: tercile of OI(K*) / series OI from strictly earlier eligible days (>= 20)."""
    hist: list[float] = []
    out: dict[dt.date, int] = {}
    for day in days:
        r = h1.get(day.date)
        if r is None or r.k is None or day.series_oi <= 0:
            continue
        share = day.oi[r.k] / day.series_oi
        if len(hist) >= 20:
            q1, q2 = np.quantile(hist, [1 / 3, 2 / 3])
            out[day.date] = int(share > q1) + int(share > q2)
        hist.append(share)
    return out


def dominance(day: Day, k: float) -> bool:
    """DR#18 subset: OI(K*) >= 50,000 and >= 2.5 x median OI of four strikes on each side."""
    ks = sorted(day.oi)
    i = ks.index(k)
    nb = [day.oi[x] for x in ks[max(i - 4, 0) : i] + ks[i + 1 : i + 5]]
    return day.oi[k] >= 50_000 and bool(nb) and day.oi[k] >= 2.5 * float(np.median(nb))


def subset(res: Sequence[Result], keep: Callable[[Result], bool], years: float) -> dict[str, Any]:
    """Trade statistics of the traded results that ``keep`` selects, and of the rest."""
    tr = [r for r in res if r.status == "traded"]
    a = [r for r in tr if keep(r)]
    b = [r for r in tr if not keep(r)]
    return {"in": trade_block(a, years, full=False), "out": trade_block(b, years, full=False)}


def month_end_split(
    h1: Sequence[Result],
    b: Sequence[Result],
    flags: Mapping[dt.date, dict[str, bool]],
    years: float,
) -> dict[str, Any]:
    """Diagnostic 2: H1 and (b) inside and outside E-3..E, long and short separately."""
    out: dict[str, Any] = {}
    for where, want in (("inside", True), ("outside", False)):
        hh = [r for r in h1 if flags[r.date]["eom_window"] == want]
        bb = [r for r in b if flags[r.date]["eom_window"] == want]
        tr = [r for r in hh if r.status == "traded"]
        out[where] = {
            "eligible_days": sum(r.status != "excluded" for r in hh),
            "h1": trade_block(hh, years, full=False),
            "b": trade_block(bb, years, full=False),
            "h1_long": trade_block([r for r in tr if r.side > 0], years, full=False),
            "h1_short": trade_block([r for r in tr if r.side < 0], years, full=False),
            "h1_minus_b_daily": daily_block(diff_daily(hh, bb)),
        }
    return out


def diff_daily(h1: Sequence[Result], b: Sequence[Result]) -> dict[dt.date, float]:
    """H1 minus (b) on eligible days (zero where a rule is flat)."""
    a, c = daily(h1), daily(b)
    return {d: a[d] - c.get(d, 0.0) for d in a}


def both_trade(h1: Sequence[Result], b: Sequence[Result], years: float) -> dict[str, Any]:
    """Both rules on the days where both trade."""
    bt = {r.date for r in b if r.status == "traded"}
    common = [r for r in h1 if r.status == "traded" and r.date in bt]
    cd = {r.date for r in common}
    return {
        "days": len(common),
        "h1": trade_block(common, years, full=False),
        "b": trade_block([r for r in b if r.date in cd], years, full=False),
        "same_side_share": float(
            np.mean(
                [
                    r.side == s.side
                    for r, s in zip(common, [r for r in b if r.date in cd], strict=True)
                ]
            )
        )
        if common
        else None,
    }


def revisions(days: Sequence[Day], h1: Mapping[dt.date, Result]) -> dict[str, Any]:
    """Diagnostic 5: K* with open_interest_last (known by 10:00); truncated candidate sets."""
    changed, n = 0, 0
    trunc_dates = set()
    for day in days:
        r = h1.get(day.date)
        if r is None or r.p0 is None or r.status == "excluded":
            continue
        n += 1
        k_last, _ = pick_strike(day, r.p0, "max_oi", use_last=True)
        k_first, _ = pick_strike(day, r.p0, "max_oi")
        changed += k_last != k_first
        if day.s_p is not None and abs(r.p0 - day.s_p) > 0.5:
            trunc_dates.add(day.date)
    return {
        "eligible_days": n,
        "k_star_changes_with_last_value": changed,
        "days_abs_p0_minus_settle_gt_half_point": len(trunc_dates),
        "_trunc": trunc_dates,
    }


def corr(a: Sequence[float], b: Sequence[float]) -> float | None:
    """Pearson correlation or None when undefined."""
    x, y = np.asarray(a, float), np.asarray(b, float)
    if len(x) < 3 or x.std() == 0 or y.std() == 0:
        return None
    return float(np.corrcoef(x, y)[0, 1])


def eom1_fit(inp: Inputs, days: Sequence[Day], h1: Sequence[Result]) -> dict[str, Any]:
    """Diagnostic 7: H1 against EOM-1's long held through 10:00-15:00 on E-2..E (same contract)."""
    by = {d.date: d for d in days}
    h_net, e_ret, h_pos, e_pos = [], [], [], []
    for r in h1:
        if r.status == "excluded":
            continue
        day = by[r.date]
        hold = day.flags["eom1_holding"]
        bars = inp.bars.get((int(day.u_id or 0), str(day.u_sym), day.date))
        g = 0.0
        if hold and bars is not None:
            a = bars.first_open(H1_CLOCK.entry_from, H1_CLOCK.entry_to)
            z = bars.close_at(H1_CLOCK.exit_bar, H1_CLOCK.exit_from)
            g = 1e4 * (z - a) / a / DURATION[inp.family] if a and z else 0.0
        h_net.append(r.net if r.status == "traded" else 0.0)
        h_pos.append(float(r.side) if r.status == "traded" else 0.0)
        e_ret.append(g)
        e_pos.append(1.0 if hold else 0.0)
    return {
        "days": len(h_net),
        "eom1_holding_days": int(sum(e_pos)),
        "corr_daily_pnl_with_eom1_long_10_15": corr(h_net, e_ret),
        "corr_position_with_eom1_position": corr(h_pos, e_pos),
        "ofi1b": "not computed: OFI-1b needs 10-minute tick-rule flow of ZT, ZF, ZN, ZB and UB, "
        "which this extract does not carry",
    }


# --------------------------------------------------------------------------------------------
# Study


@dataclass(frozen=True, slots=True, kw_only=True)
class Study:
    """Results of the main rules on one family."""

    days: list[Day]
    h1: list[Result]
    b: list[Result]


def run_core(inp: Inputs) -> Study:
    """H1 and benchmark (b) on every expiry day."""
    days = build_days(inp)
    return Study(
        days=days,
        h1=run_rule(inp, days, Rule(name="H1"), None),
        b=run_rule(inp, days, Rule(name="B", pin="small_oi"), None),
    )


def window_report(inp: Inputs, st: Study, w: str) -> dict[str, Any]:
    """H1, benchmarks and diagnostics for one window."""
    yrs = WINDOW_YEARS[w]
    days = [d for d in st.days if in_window(d, w)]
    h1 = [r for r in st.h1 if in_window(r, w)]
    b = [r for r in st.b if in_window(r, w)]
    flags = {d.date: d.flags for d in days}
    pl = placebo(inp, days, h1)
    per_trade: dict[dt.date, list[float]] = {}
    for r, q in pl:
        if q.status == "traded":
            per_trade.setdefault(r.date, []).append(q.net)
    h1_map = {r.date: r for r in h1}
    by_day = {d.date: d for d in days}
    terc = expanding_terciles(st.days, {r.date: r for r in st.h1})
    rev = revisions(days, h1_map)
    trunc = rev.pop("_trunc")
    return {
        "expiry_days": len(days),
        "expiry_sessions_excl_non_sessions": sum(d.date not in NON_SESSION for d in days),
        "expiry_sessions_by_group": {
            g: sum(d.group == g and d.date not in NON_SESSION for d in days) for g in GROUPS
        },
        "h1_eligible_a_to_c": sum(
            not d.events and not any(h.startswith("c") for h in d.hard) for d in days
        ),
        "h1_eligible_a_to_c_by_group": {
            g: sum(
                d.group == g and not d.events and not any(h.startswith("c") for h in d.hard)
                for d in days
            )
            for g in GROUPS
        },
        "eligible_days_a_to_e": sum(r.status != "excluded" for r in h1),
        "h1": trade_block(h1, yrs),
        "h1_daily": daily_block(daily(h1)),
        "benchmark_b": trade_block(b, yrs),
        "h1_minus_b_daily": daily_block(diff_daily(h1, b)),
        "both_trade_days": both_trade(h1, b, yrs),
        "benchmark_c": {
            "placebo_sessions_found": len(pl),
            "placebo_trades": trade_block([q for _, q in pl], yrs, full=False),
            "h1_trades_with_a_placebo_trade": len(per_trade),
            "mean_of_per_h1_trade_placebo_mean": float(
                np.mean([np.mean(v) for v in per_trade.values()])
            )
            if per_trade
            else None,
            "h1_minus_c_on_matched_trades": float(
                np.mean([h1_map[d].net - np.mean(v) for d, v in per_trade.items()])
            )
            if per_trade
            else None,
        },
        "diagnostics": {
            "d1_contrary_instruction_split": {
                g: {
                    "h1": trade_block([r for r in h1 if r.group == g], yrs, full=False),
                    "b": trade_block([r for r in b if r.group == g], yrs, full=False),
                    "h1_minus_b_daily": daily_block(
                        diff_daily([r for r in h1 if r.group == g], [r for r in b if r.group == g])
                    ),
                }
                for g in GROUPS
            },
            "d2_month_end": month_end_split(h1, b, flags, yrs),
            "d3_sign_test": sign_test(h1, b),
            "d4_fomc_minutes": subset(h1, lambda r: flags[r.date]["fomc_minutes"], yrs),
            "d4_auction_1300": subset(h1, lambda r: flags[r.date]["auction_1300"], yrs),
            "d4_standard_roll_week": subset(
                [r for r in h1 if r.group == "standard"], lambda r: flags[r.date]["roll_week"], yrs
            ),
            "d5_revisions": rev,
            "d5_truncated_candidate_sets": subset(h1, lambda r: r.date in trunc, yrs),
            "d6_dominance": subset(
                h1, lambda r: r.k is not None and dominance(by_day[r.date], r.k), yrs
            ),
            "d6_oi_share_terciles": {
                str(t): trade_block([r for r in h1 if terc.get(r.date) == t], yrs, full=False)
                for t in (0, 1, 2)
            }
            | {"unassigned_trades": sum(r.status == "traded" and r.date not in terc for r in h1)},
            "d7_portfolio_fit": eom1_fit(inp, days, h1),
        },
    }


# --------------------------------------------------------------------------------------------
# Secondary family (development only)


def secondary(inp_zn: Inputs, inp_zf: Inputs, st: Study) -> dict[str, Any]:
    """Six secondary tests on development with one-sided p and Holm adjustment."""
    yrs = WINDOW_YEARS["development"]
    w = oi_size_weights(inp_zn, st.days)
    zf_days = build_days(inp_zf)
    runs = {
        "OPX-1/S1/entry1200": run_rule(inp_zn, st.days, Rule(name="S1", clock=NOON_CLOCK), None),
        "OPX-1/S2/oi-size": run_rule(inp_zn, st.days, Rule(name="S2", sizing="oi_size"), w),
        "OPX-1/S3/events-in": run_rule(inp_zn, st.days, Rule(name="S3", drop_events=False), None),
        "OPX-1/S4/standard-only": run_rule(
            inp_zn, st.days, Rule(name="S4", groups=("standard",)), None
        ),
        "OPX-1/S5/zf": run_rule(inp_zf, zf_days, Rule(name="S5"), None),
        "OPX-1/S6/oi-change": run_rule(inp_zn, st.days, Rule(name="S6", pin="oi_change"), None),
    }
    out: dict[str, Any] = {}
    for cid, res in runs.items():
        dev = [r for r in res if in_window(r, "development")]
        blk = trade_block(dev, yrs)
        t = blk.get("net", {}).get("nw_t", math.nan) if blk["trades"] else math.nan
        out[cid] = {
            "result": blk,
            "p_one_sided": float(stats.norm.sf(t)) if np.isfinite(t) else 1.0,
            "eligible_days": sum(r.status != "excluded" for r in dev),
            "listed": reason_counts(dev),
        }
    order = sorted(out, key=lambda c: out[c]["p_one_sided"])
    running = 0.0
    for i, cid in enumerate(order):
        running = max(running, min(1.0, (len(order) - i) * out[cid]["p_one_sided"]))
        out[cid]["p_holm"] = running
    zf_dev = [d for d in zf_days if in_window(d, "development")]
    out["OPX-1/S5/zf"]["late_rows_on_previous_session"] = sum(d.late_rows for d in zf_dev)
    return out


def reason_counts(res: Sequence[Result]) -> dict[str, int]:
    """Count of listed reasons (first reason per day)."""
    c: dict[str, int] = {}
    for r in res:
        key = r.reasons[0] if r.reasons else r.status
        c[key] = c.get(key, 0) + 1
    return dict(sorted(c.items()))


# --------------------------------------------------------------------------------------------
# Causality self-check


def same_decisions(a: Sequence[Result], b: Sequence[Result]) -> bool:
    """K*, band decision and side identical day by day."""
    return all(
        (x.date, x.k, x.status, x.side, x.reasons) == (y.date, y.k, y.status, y.side, y.reasons)
        for x, y in zip(a, b, strict=True)
    )


def same_pnl(a: Sequence[Result], b: Sequence[Result]) -> bool:
    """Identical decisions and returns."""
    return same_decisions(a, b) and all(x.net == y.net for x, y in zip(a, b, strict=True))


def causality(inp: Inputs, st: Study) -> dict[str, Any]:
    """The brief's three corruption checks (H1 and benchmark (b))."""
    rng = np.random.default_rng(SEED)
    exp_days = {d.date for d in st.days}
    bars2 = {
        k: (
            replace(
                v,
                open=np.where(v.minute >= 600, v.open * rng.uniform(0.9, 1.1, v.open.size), v.open),
                close=np.where(
                    v.minute >= 600, v.close * rng.uniform(0.9, 1.1, v.close.size), v.close
                ),
            )
            if k[2] in exp_days
            else v
        )
        for k, v in inp.bars.items()
    }
    st1 = run_core(replace(inp, bars=bars2))
    o = inp.oi
    cut = o["expiry_date"].map(cutoff_utc)
    late = o["available_at"] > cut
    o2 = o.assign(open_interest=np.where(late, rng.integers(0, 10**6, len(o)), o["open_interest"]))
    st2 = run_core(replace(inp, oi=o2))
    p_of = {d.date: d.p for d in st.days}
    p_col = o["expiry_date"].map(p_of.get)
    on_or_after = o["trade_date"] >= o["expiry_date"]
    older = o["trade_date"] < p_col.fillna(dt.date(1900, 1, 1))
    bad = on_or_after | older
    o3 = o.assign(
        open_interest=np.where(bad, rng.integers(0, 10**6, len(o)), o["open_interest"]),
        future_settle_px=np.where(bad, rng.uniform(50, 200, len(o)), o["future_settle_px"]),
    )
    st3 = run_core(replace(inp, oi=o3))
    return {
        "1_prices_after_1000_corrupted": {
            "bars_corrupted_sessions": len(exp_days & {k[2] for k in inp.bars}),
            "h1_kstar_band_side_unchanged": same_decisions(st.h1, st1.h1),
            "b_kstar_band_side_unchanged": same_decisions(st.b, st1.b),
        },
        "2_oi_received_after_1000_corrupted": {
            "rows_corrupted": int(late.sum()),
            "h1_unchanged": same_pnl(st.h1, st2.h1),
            "b_unchanged": same_pnl(st.b, st2.b),
        },
        "3_oi_on_or_after_expiry_and_older_than_p_corrupted": {
            "rows_on_or_after_expiry": int(on_or_after.sum()),
            "rows_older_than_p": int(older.sum()),
            "h1_unchanged": same_pnl(st.h1, st3.h1),
            "b_unchanged": same_pnl(st.b, st3.b),
            "note": "secondary 6 reads rows five sessions before p and is not part of this check",
        },
    }


# --------------------------------------------------------------------------------------------
# Output


def exclusion_table(st: Study) -> list[dict[str, Any]]:
    """Every expiry day of both windows with its status and reasons (H1)."""
    by = {d.date: d for d in st.days}
    rows = []
    for r in st.h1:
        w = next((k for k in WINDOWS if in_window(r, k)), None)
        if w is None:
            continue
        rows.append(
            {
                "date": r.date.isoformat(),
                "window": w,
                "series": "+".join(by[r.date].series),
                "group": r.group,
                "status": r.status,
                "reasons": list(r.reasons),
            }
        )
    return rows


def account(st: Study) -> dict[str, Any]:
    """Assert expiry days = traded + flat + excluded per window, each non-trade with a reason."""
    out = {}
    for w in WINDOWS:
        res = [r for r in st.h1 if in_window(r, w)]
        n_days = sum(in_window(d, w) for d in st.days)
        c = {s: sum(r.status == s for r in res) for s in ("traded", "flat", "excluded")}
        if sum(c.values()) != n_days or any(not r.reasons for r in res if r.status != "traded"):
            msg = f"{w}: expiry days do not reconcile"
            raise AssertionError(msg)
        out[w] = {"expiry_days": n_days, **c, "by_first_reason": reason_counts(res)}
    return out


def r64(x: float | None) -> float | None:
    """Round a distance in points to 1/64."""
    return None if x is None else round(x * 64) / 64


def write_days(st: Study) -> None:
    """Daily table: dates, series, groups, sides, distances (1/64), positions, derived returns."""
    by_b = {r.date: r for r in st.b}
    by = {d.date: d for d in st.days}
    rows = []
    for r in st.h1:
        w = next((k for k in WINDOWS if in_window(r, k)), None)
        if w is None:
            continue
        b = by_b[r.date]
        rows.append(
            {
                "date": r.date.isoformat(),
                "window": w,
                "series": "+".join(by[r.date].series),
                "group": r.group,
                "h1_status": r.status,
                "h1_reason": "; ".join(r.reasons),
                "h1_dist_pts": r64(r.dist),
                "h1_position": r.side,
                "h1_gross_bp": round(r.gross, 4),
                "h1_net_bp": round(r.net, 4),
                "h1_stress_bp": round(r.stress, 4),
                "b_status": b.status,
                "b_dist_pts": r64(b.dist),
                "b_position": b.side,
                "b_net_bp": round(b.net, 4),
                "eom_window": by[r.date].flags["eom_window"],
            }
        )
    pd.DataFrame(rows).to_csv(OUT / "days.csv", index=False)


def clean(x: Any) -> Any:
    """JSON-safe copy: NaN to None, numpy scalars to Python."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def trial(
    key: tuple[str, str, str], value: Any, n: Any, code: str, note: str = ""
) -> dict[str, Any]:
    """One trials.jsonl record; ``key`` is (candidate_id, sample, metric)."""
    cid, sample, metric = key
    ok = value is not None and isinstance(value, float) and math.isfinite(value)
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": value if ok else None,
        "unit": "bp" if metric != "nw_t" else "t",
        "n_obs": n,
        "cost_id": "desk-v1",
        "code": code,
        "status": "ok" if ok else "failed",
        "note": note,
    }


def trials(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """Every evaluated variant and window."""
    out = []
    for w in WINDOWS:
        r = res["windows"][w]
        for cid, blk in (
            ("OPX-1/H1/base", r["h1"]),
            ("OPX-1/B/small-oi-strike", r["benchmark_b"]),
            ("OPX-1/C/non-expiry-days", r["benchmark_c"]["placebo_trades"]),
        ):
            n = blk.get("trades", 0)
            for metric, stat in (("net_bp_per_trade", "mean"), ("nw_t", "nw_t")):
                out.append(trial((cid, w, metric), blk["net"][stat] if n else None, n, code))
        h, hb = r["h1_daily"], r["h1_minus_b_daily"]
        note = "eligible days, zero when flat"
        out.append(
            trial(("OPX-1/H1/base", w, "net_bp_per_day"), h["mean"], h["n_days"], code, note)
        )
        note = "H1 minus (b) on eligible days, zero when flat"
        key = ("OPX-1/B/small-oi-strike", w, "net_bp_per_day")
        out.append(trial(key, hb["mean"], hb["n_days"], code, note))
    for cid, s in res["secondary"].items():
        blk = s["result"]
        n = blk.get("trades", 0)
        note = f"Holm p {s['p_holm']:.3f}; one-sided p {s['p_one_sided']:.3f}"
        for metric, stat in (("net_bp_per_trade", "mean"), ("nw_t", "nw_t")):
            val = blk["net"][stat] if n else None
            out.append(trial((cid, "development", metric), val, n, code, note))
    return out


def kill(res: Mapping[str, Any]) -> dict[str, Any]:
    """Section 7 kill criteria and the round-1 verdict."""
    dev, val = res["windows"]["development"], res["windows"]["validation"]
    m, t = dev["h1"]["net"]["mean"], dev["h1"]["net"]["nw_t"]
    k1 = m > 0 and t >= 1.5
    k2 = dev["h1_minus_b_daily"]["mean"] > 0
    k3 = val["h1"]["net"]["mean"] > 0
    me = dev["diagnostics"]["d2_month_end"]["outside"]["h1"]
    k4 = {
        "outside_eom_mean_net": me["net"]["mean"] if me["trades"] else None,
        "long_mean_net": dev["h1"]["long"].get("mean"),
        "short_mean_net": dev["h1"]["short"].get("mean"),
    }
    k4_pass = all(v is not None and v > 0 for v in k4.values())
    away = t <= -1.5 and dev["h1_minus_b_daily"]["mean"] < 0
    verdict = (
        "reject" if not (k1 and k2 and k3) else ("L2 (blind replication)" if k4_pass else "watch")
    )
    return {
        "1_development_mean_net_gt_0_and_t_ge_1.5": {"mean": m, "nw_t": t, "pass": k1},
        "2_development_h1_minus_b_daily_gt_0": {
            "mean": dev["h1_minus_b_daily"]["mean"],
            "nw_t": dev["h1_minus_b_daily"]["nw_t"],
            "pass": k2,
        },
        "3_validation_mean_net_gt_0": {
            "mean": val["h1"]["net"]["mean"],
            "nw_t": val["h1"]["net"]["nw_t"],
            "pass": k3,
        },
        "4_confounder": {**k4, "pass": k4_pass, "applies": k1 and k2 and k3},
        "5_L1_to_L2": {"applies": k1 and k2 and k3},
        "diagnostic_3_push_away_evidence": away,
        "verdict_round1": verdict,
    }


def price_checks(inp: Inputs) -> dict[str, int]:
    """Underlying bars against ``bars_1m`` where U is front or second (close and open)."""
    b = opx1.bars_1m(inp.family)
    b = b.assign(ts=b["ts"].dt.tz_convert("UTC").dt.tz_localize(None))
    u = opx1.underlying_1m(inp.family)
    m = u.merge(
        b,
        left_on=["ts", "underlying_id", "underlying"],
        right_on=["ts", "instrument_id", "symbol"],
        suffixes=("", "_b"),
    )
    return {
        "underlying_rows": len(u),
        "matched_in_bars_1m": len(m),
        "close_mismatch": int((m["close"] != m["close_b"]).sum()),
        "open_mismatch": int((m["open"] != m["open_b"]).sum()),
    }


def data_notes(inp: Inputs, st: Study) -> dict[str, Any]:
    """Counts behind the README's data statements for both windows."""
    win = [d for d in st.days if any(in_window(d, w) for w in WINDOWS)]
    elig = [d for d in win if not d.events and not d.hard]
    cal_prev = {d.date: prev_session(inp.cal.trading_days, d.date) for d in win}
    h1 = {r.date: r for r in st.h1}
    return {
        "late_rows_on_previous_session_eligible_days": sum(d.late_rows for d in elig),
        "strikes_with_one_side_only_eligible_days": sum(d.one_side_strikes for d in elig),
        "days_without_settlement_on_p": [d.date.isoformat() for d in elig if d.s_p is None],
        "days_p_differs_from_last_trading_day": [
            {
                "date": d.date.isoformat(),
                "sessions_without_any_oi_row_skipped": sum(
                    d.p < t < d.date for t in inp.cal.trading_days
                ),
                "h1_status": h1[d.date].status,
                "h1_net_bp": h1[d.date].net,
            }
            for d in win
            if d.p is not None and d.p != cal_prev[d.date]
        ],
        "dropped_definition_versions_with_fewer_than_2_strikes": sorted(
            str(x)
            for x in pd.to_datetime(
                opx1.expiries().query("family == @inp.family and listed_strikes < 2")["expiry_date"]
            ).dt.date
        ),
        "multi_series_days": [
            {"date": d.date.isoformat(), "series": list(d.series)} for d in win if len(d.series) > 1
        ],
        "median_strikes_with_oi_in_extract": float(np.median([d.n_strikes for d in elig])),
        "median_oi_share_of_kstar_in_extract": None,
    }


def main() -> None:
    """Run the study and write results.json, trials.jsonl and days.csv."""
    oi_zn, oi_zf = load_oi("ZN"), load_oi("ZF")
    cal = load_calendars([oi_zn, oi_zf])
    zn = load_inputs("ZN", cal, oi_zn)
    zf = load_inputs("ZF", cal, oi_zf)
    st = run_core(zn)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    shares = [
        d.oi[r.k] / d.series_oi
        for d, r in zip(st.days, st.h1, strict=True)
        if r.status == "traded" and r.k is not None and in_window(r, "development")
    ]
    notes = data_notes(zn, st) | {"median_oi_share_of_kstar_in_extract": float(np.median(shares))}
    res: dict[str, Any] = {
        "study": "OPX-1",
        "researcher": "claude",
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": "desk-v1 at USD 3k DV01 per order; exit two times; stress tick-v1 + exit tick",
        "windows": {w: window_report(zn, st, w) for w in WINDOWS},
        "secondary": secondary(zn, zf, st),
        "reconciliation": account(st),
        "causality": causality(zn, st),
        "causality_zf_secondary5": causality(zf, run_core(zf)),
        "price_checks": price_checks(zn),
        "data_notes": notes,
        "exclusion_table": exclusion_table(st),
    }
    res["kill_criteria"] = kill(res)
    res["n_variants_evaluated"] = 9
    res = clean(res)
    (OUT / "results.json").write_text(json.dumps(res, indent=1) + "\n")
    rows = trials(res, code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(clean(r)) + "\n" for r in rows))
    write_days(st)


if __name__ == "__main__":
    main()
