#!/usr/bin/env python3
"""INTL-1 study (Claude, round 1): the US-foreign 10-year spread and next-week ZN, per the README.

Usage (from the worktree root)::

    USTALPHA_DATA_DIR=<extract> .venv/bin/python research/signals/INTL-1/claude/study.py

Reads only ``ustalpha.studies.intl1`` (nothing after 2022-12-31 exists in the extract) and, for the
event-hour diagnostic, ``configs/events/us_bls_0830_2009_2026.csv`` and
``configs/calendars/fomc_events.csv``. Steps:

1. Marks: per root, session and contract, the close of the last 1-minute bar starting between
   14:00 and 14:59 New York on the session's own calendar day (normally the 14:59 bar, which
   completes at 15:00). Grid = sessions whose front contract has a mark. The contract held over
   (a, next grid session] is the next session's front, so positions roll at 15:00 on the session
   before the extract's front switches; no return spans two contracts. Returns in yield bp per
   unit long DV01: ``1e4 (P1 / P0 - 1) / D`` with D = 1.9 (ZT), 4.1 (ZF), 6.3 (ZN).
2. Decisions: the last ZN grid session of each ISO week from 2010-06-07; burn-in decisions
   2000-01 .. 2010-06-04 are the last Federal Reserve business day of each ISO week.
3. Inputs at each decision t (15:00 New York): the GSW row with the latest ``available_at`` <= t
   (rows with missing parameters skipped), its 10-year zero (``zero_yield``); Bund, Gilt and JGB
   10-year yields dated d, usable from 15:00 New York on the next Federal Reserve business day after
   d; GDP weights of year Y - 2 for decisions in year Y. S_t = y_US - sum_c w_c y_c (bp).
4. Forecast: OLS of dy_k = y_US(k) - y_US(k - 1) on S_(k-1) over every pair k <= t from the first
   decision of 2000; f_t = a + b S_t; target w = clip(-f_t / sd(fitted values), -1, 1); the held
   position moves to the target only when |target - held| >= 0.25.
5. Costs: ``desk-v1`` at USD 3k DV01 per order (|dw| orders at a trade, |w_old| + |w_new| at a
   roll, i.e. 2|w| when unchanged); stress ``tick-v1`` (one tick + USD 2.50 per contract per round
   trip, half per order).
6. Statistics per week (development and validation apart), the always-long benchmark, diagnostics
   (yield-level correlation, event-hour P&L), the five development-only secondary tests with Holm,
   the deflated Sharpe, kill criteria, and a causality self-check. Writes ``results.json``,
   ``weeks.csv`` and ``trials.jsonl`` next to this file. Never writes the desk-cost parameters,
   results at another order size, raw prices or yield levels.
"""

import datetime as dt
import hashlib
import itertools
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.parquet as pq
from pandas.tseries.holiday import USFederalHolidayCalendar
from scipy import stats

from ustalpha.data.gsw import zero_yield
from ustalpha.eval import desk_cost
from ustalpha.studies import intl1

HERE: Final = Path(__file__).resolve().parent
REPO: Final = HERE.parents[3]
NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZT", "ZF", "ZN")
DURATION: Final = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3}  # pre-registered fixed duration proxies
FACE: Final = {"ZT": 200_000, "ZF": 100_000, "ZN": 100_000}  # contract face value, USD
SIZE_K: Final = 3.0  # USD k DV01 per order: the only order size whose desk results are written
USD_PER_BP: Final = 1000 * SIZE_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
MARK_FIRST_MINUTE: Final = 14 * 60
MARK_LAST_MINUTE: Final = 14 * 60 + 59  # the bar starting 14:59 completes at 15:00
DECISION_MINUTE: Final = 15 * 60
WINDOWS: Final = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
BURN_IN_START: Final = dt.date(2000, 1, 1)
THRESHOLD: Final = 0.25
Z_WEEKS: Final = 156
COUNTRIES: Final = {"DEU": "bund10", "GBR": "gilt10", "JPN": "jgb10"}
PARAMS: Final = ("BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2")
RUN_ID: Final = "claude-r1-20261204"
COST_ID: Final = "desk-v1"
SEED: Final = 20261204
HOLIDAYS: Final = (
    USFederalHolidayCalendar().holidays("1995-01-01", "2024-12-31").to_numpy("datetime64[D]")
)
SECONDARY: Final = ("S1_zscore", "S2_zf", "S3_equalweights", "S4_dewgb", "S5_curve")


def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag: max(floor(4 (T/100)^(2/9)), 2)."""
    return max(math.floor(4 * (n / 100) ** (2 / 9)), 2)


# ----------------------------------------------------------------------------------------- bars
@dataclass(frozen=True, slots=True, kw_only=True)
class RootSeries:
    """One root on its grid of marked sessions (index = grid session)."""

    root: str
    grid: list[dt.date]
    front: pd.Series  # front symbol at each grid session
    ret_fwd_bp: pd.Series  # return over (a, next grid session] of the contract held from a
    held: pd.Series  # contract held from a's mark to the next grid mark
    roll: pd.Series  # bool: the position changes contract at a's mark
    span: pd.Series  # calendar sessions covered by the return ending at a (2+ = skipped session)
    stress_order_bp: pd.Series  # half of one tick + USD 2.50 per contract, bp per unit DV01
    tick: pd.Series  # minimum price increment (points) of the held contract
    no_mark: list[dt.date]  # calendar sessions whose front has no 14:00-14:59 bar


def prepare_bars(root: str) -> pd.DataFrame:
    """Read ``root``'s bars and add the mark-window flag (from timestamps only, never prices)."""
    raw = intl1.bars_1m(root)
    ny = raw["ts"].dt.tz_convert(NY)
    minute = (ny.dt.hour * 60 + ny.dt.minute).to_numpy()
    same_day = ny.dt.date.to_numpy() == raw["session_date"].to_numpy()
    frame = pd.DataFrame(
        {
            "session": raw["session_date"].to_numpy(),
            "symbol": raw["symbol"].astype("str").to_numpy(),
            "instrument_id": raw["instrument_id"].to_numpy(),
            "close": raw["close"].to_numpy(dtype=float),
            "is_front": raw["is_front"].to_numpy(),
            "ts": raw["ts"].dt.tz_convert("UTC").dt.tz_localize(None).to_numpy("datetime64[ns]"),
            "minute": minute,
            "in_window": same_day & (minute >= MARK_FIRST_MINUTE) & (minute <= MARK_LAST_MINUTE),
        }
    )
    if not frame["ts"].is_monotonic_increasing:
        msg = f"{root}: bars are not sorted by time"
        raise ValueError(msg)
    return frame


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

    Databento reuses instrument ids and CME reuses symbols a decade apart, so a tick is looked up
    by id, symbol and date together (``tick_of``), never by id alone.
    """
    table = pq.read_table(
        intl1.study_dir() / "instruments.parquet",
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
    """Grid, single-contract returns, held contract, rolls and stress cost of one root."""
    close: dict[tuple[dt.date, str], float] = marks["close"].to_dict()
    iid: dict[tuple[dt.date, str], int] = marks["instrument_id"].to_dict()
    front = fronts.to_dict()
    grid = [s for s in calendar if s in front and (s, front[s]) in close]
    on_grid = set(grid)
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
            stress[i] = 1e4 * (tick / p + STRESS_FEE_USD / (p / 100 * FACE[root])) / dur / 2
    idx = pd.Index(grid)
    return RootSeries(
        root=root,
        grid=grid,
        front=pd.Series(f, index=idx),
        ret_fwd_bp=pd.Series([*r[1:], np.nan], index=idx),
        held=pd.Series(held, index=idx),
        roll=pd.Series([held[i] != f[i] for i in range(n)], index=idx),
        span=pd.Series(span, index=idx),
        stress_order_bp=pd.Series(stress, index=idx),
        tick=pd.Series(ticks_held, index=idx),
        no_mark=[s for s in calendar if s not in on_grid],
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Schedule:
    """Decision dates: burn-in (Fed business days), then study (last ZN grid session, ISO week)."""

    burn_in: list[dt.date]
    study: list[dt.date]
    weeks_without_mark: list[str]

    @property
    def all(self) -> list[dt.date]:
        """Burn-in and study decisions in time order."""
        return [*self.burn_in, *self.study]


def last_per_iso_week(days: Sequence[dt.date]) -> list[dt.date]:
    """The last date of each ISO week among ``days``."""
    s = pd.Series(pd.to_datetime([str(d) for d in days]))
    iso = s.dt.isocalendar()
    return sorted(s.groupby([iso["year"], iso["week"]]).max().dt.date.tolist())


def make_schedule(grid: Sequence[dt.date], calendar: Sequence[dt.date]) -> Schedule:
    """Study decisions on the ZN grid; burn-in decisions on Federal Reserve business days."""
    study = last_per_iso_week(grid)
    bdays = pd.bdate_range(
        BURN_IN_START,
        grid[0] - dt.timedelta(days=grid[0].weekday() + 1),  # before the first study ISO week
        freq="C",
        holidays=list(HOLIDAYS),
    )
    burn = last_per_iso_week(bdays.date.tolist())
    iso_of = lambda ds: {(d.isocalendar()[0], d.isocalendar()[1]) for d in ds}  # noqa: E731
    missing = sorted(f"{a}-W{b:02d}" for a, b in iso_of(calendar) - iso_of(grid))
    if iso_of(burn) & iso_of(study):
        msg = "burn-in and study weeks overlap"
        raise AssertionError(msg)
    return Schedule(burn_in=burn, study=study, weeks_without_mark=missing)


# --------------------------------------------------------------------------------------- inputs
@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Signal inputs with the time each value becomes usable (UTC)."""

    gsw: pd.DataFrame  # date, available_at, Svensson parameters
    foreign: dict[str, pd.DataFrame]  # country -> date, value (percent), usable_at
    gdp: pd.DataFrame  # index year, columns DEU GBR JPN (current USD)


def ny_utc(days: Sequence[dt.date] | np.ndarray, minute: int) -> pd.DatetimeIndex:
    """``minute`` (after midnight New York) on each day, as tz-aware UTC (ns)."""
    local = pd.to_datetime([str(d)[:10] for d in days]) + pd.Timedelta(minutes=minute)
    return local.tz_localize(NY).tz_convert("UTC").as_unit("ns")


def foreign_usable_at(dates: pd.Series) -> pd.DatetimeIndex:
    """15:00 New York on the next Federal Reserve business day after each date (UTC)."""
    d = dates.to_numpy("datetime64[D]")
    nxt = np.busday_offset(d, 1, roll="backward", holidays=HOLIDAYS)
    return ny_utc(nxt.astype("str"), DECISION_MINUTE)


def load_inputs() -> Inputs:
    """Read GSW, the three foreign yields and GDP from the extract."""
    g = intl1.gsw().loc[:, ["date", "available_at", *PARAMS]]
    g = g.assign(available_at=g["available_at"].dt.tz_convert("UTC").dt.as_unit("ns"))
    foreign = {}
    for c, name in COUNTRIES.items():
        f = intl1.foreign_yield(name).rename(columns={name: "value"}).dropna(subset=["value"])
        foreign[c] = f.assign(usable_at=foreign_usable_at(f["date"])).reset_index(drop=True)
    raw = intl1.gdp_usd()
    if raw.duplicated(subset=["year", "country"]).any():
        msg = "duplicate GDP rows"
        raise ValueError(msg)
    gdp = raw.pivot_table(index="year", columns="country", values="gdp_usd", aggfunc="first")
    return Inputs(gsw=g, foreign=foreign, gdp=gdp.loc[:, list(COUNTRIES)])


def spread_table(dates: Sequence[dt.date], inp: Inputs) -> pd.DataFrame:
    """y_US and the three spread definitions (bp) at each decision, from usable inputs only.

    Columns: date, y_us, S_gdp (H1), S_eq (S3), S_degb (S4), gsw_age_days, age_<country>_days and
    the GDP weights. Raises if any input is missing at a decision.
    """
    left = pd.DataFrame({"date": list(dates), "ts": ny_utc(dates, DECISION_MINUTE)})
    g = inp.gsw.dropna(subset=list(PARAMS)).sort_values("available_at", ignore_index=True)
    cur = pd.merge_asof(
        left, g.rename(columns={"date": "gsw_date"}), left_on="ts", right_on="available_at"
    )
    day = pd.to_datetime([str(d) for d in dates])
    out = pd.DataFrame(
        {
            "date": list(dates),
            "y_us": 100 * zero_yield(cur, 10.0).to_numpy(),
            "gsw_age_days": (day - cur["gsw_date"].dt.tz_localize(None).to_numpy()).days,
        }
    )
    for c, f in inp.foreign.items():
        fr = f.sort_values("usable_at", ignore_index=True).rename(columns={"date": "fdate"})
        m = pd.merge_asof(left, fr, left_on="ts", right_on="usable_at")
        out[f"y_{c}"] = 100 * m["value"].to_numpy()
        out[f"age_{c}_days"] = (day - m["fdate"].to_numpy()).days
    years = np.array([d.year - 2 for d in dates])
    gdp = inp.gdp.reindex(years).to_numpy(dtype=float)
    if not np.isfinite(gdp).all():
        msg = "GDP of year Y - 2 missing at a decision"
        raise ValueError(msg)
    y_f = out[[f"y_{c}" for c in COUNTRIES]].to_numpy()
    w_gdp = gdp / gdp.sum(axis=1, keepdims=True)
    w_degb = gdp[:, :2] / gdp[:, :2].sum(axis=1, keepdims=True)
    y = out["y_us"].to_numpy()
    out = out.assign(
        S_gdp=y - (w_gdp * y_f).sum(axis=1),
        S_eq=y - y_f.mean(axis=1),
        S_degb=y - (w_degb * y_f[:, :2]).sum(axis=1),
        **{f"w_{c}": w_gdp[:, i] for i, c in enumerate(COUNTRIES)},
    )
    cols = ["y_us", "S_gdp", "S_eq", "S_degb"]
    if not np.isfinite(out[cols].to_numpy()).all():
        msg = "an input is missing at a decision"
        raise ValueError(msg)
    return out


# --------------------------------------------------------------------------------------- signal
@dataclass(frozen=True, slots=True, kw_only=True)
class Regression:
    """Expanding OLS of dy_k on S_(k-1) at each decision (NaN where fewer than 3 pairs)."""

    alpha: np.ndarray
    beta: np.ndarray
    sd_fit: np.ndarray
    n_pairs: np.ndarray
    forecast: np.ndarray  # alpha + beta S_t, bp of US 10-year yield over the next week


def expanding_ols(s: np.ndarray, y: np.ndarray) -> Regression:
    """At decision i, OLS on pairs k = 1..i of (S_(k-1), y_k - y_(k-1)); uses data <= i only.

    Running sums on x centred at its first value (exact up to rounding).
    """
    n_all = len(s)
    x = s[:-1] - s[0]
    dy = np.diff(y)
    n = np.arange(1, n_all, dtype=float)
    cx, cy = np.cumsum(x), np.cumsum(dy)
    sxx = np.cumsum(x * x) - cx**2 / n
    sxy = np.cumsum(x * dy) - cx * cy / n
    with np.errstate(divide="ignore", invalid="ignore"):
        beta = np.where(n >= 3, sxy / sxx, np.nan)
        alpha_c = (cy - beta * cx) / n
        sd_fit = np.abs(beta) * np.sqrt(sxx / (n - 1))
    alpha = alpha_c - beta * s[0]
    pad = lambda a: np.concatenate([[np.nan], a])  # noqa: E731
    a, b = pad(alpha), pad(beta)
    return Regression(
        alpha=a,
        beta=b,
        sd_fit=pad(sd_fit),
        n_pairs=np.concatenate([[0.0], n]),
        forecast=a + b * s,
    )


def ols_nw(x: np.ndarray, dy: np.ndarray, lag: int) -> dict[str, float]:
    """OLS dy = a + b x with Newey-West (Bartlett) standard errors at ``lag``."""
    xm = np.column_stack([np.ones_like(x), x])
    coef, *_ = np.linalg.lstsq(xm, dy, rcond=None)
    e = dy - xm @ coef
    u = xm * e[:, None]
    s = u.T @ u
    for j in range(1, lag + 1):
        g = u[j:].T @ u[:-j]
        s += (1 - j / (lag + 1)) * (g + g.T)
    inv = np.linalg.inv(xm.T @ xm)
    v = inv @ s @ inv
    r2 = 1 - float(e @ e) / float(((dy - dy.mean()) ** 2).sum())
    return {
        "alpha_bp": float(coef[0]),
        "beta_bp_per_100bp": float(coef[1] * 100),
        "nw_t_beta": float(coef[1] / math.sqrt(v[1, 1])),
        "r2_pct": 100 * r2,
        "pairs": len(dy),
        "nw_lag": lag,
    }


def apply_threshold(target: np.ndarray) -> np.ndarray:
    """Held position: move to the target only when |target - held| >= 0.25 (flat before)."""
    held = np.empty_like(target)
    h = 0.0
    for i, t in enumerate(target):
        if abs(t - h) >= THRESHOLD - 1e-12:
            h = float(t)
        held[i] = h
    return held


@dataclass(frozen=True, slots=True, kw_only=True)
class Signals:
    """Spread table, H1 regression and every variant's target and held weights (study decisions)."""

    table: pd.DataFrame  # all decisions (burn-in and study)
    reg: dict[str, Regression]  # per spread definition, all decisions
    n_burn: int
    target: dict[str, np.ndarray]  # study decisions
    held: dict[str, np.ndarray]
    spread_z: np.ndarray  # H1 spread z on strictly earlier decisions (reporting), study decisions


def compute_signals(sch: Schedule, inp: Inputs) -> Signals:
    """Targets of H1 and the secondary variants at every study decision (inputs usable at t)."""
    tab = spread_table(sch.all, inp)
    y = tab["y_us"].to_numpy()
    nb = len(sch.burn_in)
    reg: dict[str, Regression] = {}
    tgt: dict[str, np.ndarray] = {}
    for name, col in (("H1", "S_gdp"), ("S3_equalweights", "S_eq"), ("S4_dewgb", "S_degb")):
        r = expanding_ols(tab[col].to_numpy(), y)
        reg[col] = r
        tgt[name] = np.clip(-r.forecast / r.sd_fit, -1.0, 1.0)[nb:]
    s = tab["S_gdp"]
    prior = s.shift(1).rolling(Z_WEEKS, min_periods=Z_WEEKS)
    tgt["S1_zscore"] = ((s - prior.mean()) / prior.std(ddof=1)).clip(-1.0, 1.0).to_numpy()[nb:]
    tgt["S2_zf"] = tgt["H1"]
    tgt["S5_curve"] = tgt["H1"]
    for k, v in tgt.items():
        if not np.isfinite(v).all():
            msg = f"{k}: target undefined at a study decision"
            raise ValueError(msg)
    ez = (s - s.expanding(min_periods=2).mean().shift(1)) / s.expanding(min_periods=3).std(
        ddof=1
    ).shift(1)
    return Signals(
        table=tab,
        reg=reg,
        n_burn=nb,
        target=tgt,
        held={k: apply_threshold(v) for k, v in tgt.items()},
        spread_z=ez.to_numpy()[nb:],
    )


# ------------------------------------------------------------------------------------ simulation
@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule: legs (root, sign) holding the same weight series."""

    name: str
    candidate_id: str
    legs: tuple[tuple[str, float], ...]
    held: np.ndarray  # held weight at each study decision (units of USD 3k DV01 per leg)
    target: np.ndarray


def leg_path(
    rs: RootSeries,
    decisions: Sequence[dt.date],
    held: np.ndarray,
    sign: float,
    order_cost_bp: float,
    *,
    event_ret: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Grid-level path of one leg: weight over (a, next a], gross, orders and costs charged at a."""
    on_grid = set(rs.grid)
    if missing := [d for d in decisions if d not in on_grid]:
        msg = f"{rs.root}: decisions without a mark {missing[:3]}"
        raise ValueError(msg)
    w = pd.Series(np.nan, index=pd.Index(rs.grid))
    w.loc[list(decisions)] = sign * held
    first = rs.grid.index(decisions[0])
    w.iloc[:first] = 0.0
    w = w.ffill()
    w.iloc[-1] = 0.0  # closed at the last grid session (no next mark)
    prev = w.shift(1, fill_value=0.0)
    roll = rs.roll.to_numpy()
    n = np.where(roll, prev.abs() + w.abs(), (w - prev).abs())
    pnl = w.to_numpy() * rs.ret_fwd_bp.to_numpy()
    if ((w.to_numpy() != 0) & ~np.isfinite(pnl)).any():
        msg = f"{rs.root}: a held interval has no return"
        raise ValueError(msg)
    stress = n * rs.stress_order_bp.to_numpy()
    if not np.isfinite(stress[n > 0]).all():
        msg = f"{rs.root}: an order has no stress price"
        raise ValueError(msg)
    out = pd.DataFrame(
        {
            "w": w.to_numpy(),
            "gross": np.nan_to_num(pnl),
            "orders": n,
            "roll_orders": np.where(roll, n, 0.0),
            "desk": n * order_cost_bp,
            "stress": np.where(n > 0, stress, 0.0),
            f"ret_{rs.root}": rs.ret_fwd_bp.fillna(0.0).to_numpy(),
        },
        index=rs.ret_fwd_bp.index,
    )
    if event_ret is not None:
        ev = event_ret.reindex(out.index).fillna(0.0)
        for c in ev.columns:
            out[f"gross_{c}"] = out["w"].to_numpy() * ev[c].to_numpy()
    return out


def window_of(d: dt.date) -> str:
    """Window of a decision date."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    msg = f"decision {d} outside the windows"
    raise ValueError(msg)


def weekly(
    paths: Sequence[pd.DataFrame],
    decisions: Sequence[dt.date],
    v: Variant,
    calendar: Sequence[dt.date],
) -> pd.DataFrame:
    """Aggregate leg paths into decision weeks [D_k, D_k+1); the last decision is listed.

    The orders that close the position at the last decision's mark are charged to the week before.
    """
    dec = np.array(decisions, dtype="datetime64[D]")
    parts = []
    for p in paths:
        k = np.searchsorted(dec, np.array(p.index, dtype="datetime64[D]"), side="right") - 1
        parts.append(p.drop(columns="w").assign(k=k).loc[k >= 0])
    agg = pd.concat(parts).fillna(0.0).groupby("k").sum()
    out = pd.DataFrame({"decision": list(decisions), "weight": v.held, "target": v.target})
    out = out.join(agg).fillna(0.0)
    last = len(out) - 1
    for col in ("desk", "stress", "orders", "roll_orders"):
        out.loc[last - 1, col] += out.loc[last, col]
    out = out.assign(
        prev_weight=out["weight"].shift(1, fill_value=0.0),
        next_decision=[*decisions[1:], None],
    ).iloc[:last]
    cal = np.array(calendar, dtype="datetime64[D]")
    a = np.searchsorted(cal, np.array(out["decision"], dtype="datetime64[D]"), side="right")
    b = np.searchsorted(cal, np.array(out["next_decision"], dtype="datetime64[D]"), side="right")
    return out.assign(
        net=out["gross"] - out["desk"],
        net_stress=out["gross"] - out["stress"],
        sessions=b - a,
        window=[window_of(d) for d in out["decision"]],
        year=[d.year for d in out["decision"]],
    ).reset_index(drop=True)


# ------------------------------------------------------------------------------------ statistics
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
    """Best and worst week, mean without each, leave-one-year-out NW t range."""
    i_best, i_worst = int(np.argmax(x)), int(np.argmin(x))
    loyo = [nw_t(x[years != y]) for y in np.unique(years)]
    return {
        "best_week_bp": float(x[i_best]),
        "worst_week_bp": float(x[i_worst]),
        "mean_without_best_bp": float(np.delete(x, i_best).mean()),
        "mean_without_worst_bp": float(np.delete(x, i_worst).mean()),
        "loyo_nw_t_min": float(np.nanmin(loyo)),
        "loyo_nw_t_max": float(np.nanmax(loyo)),
    }


def summarize(p: pd.DataFrame) -> dict[str, object]:
    """Headline weekly statistics of one window (net at desk-v1, USD 3k DV01 per order)."""
    net, gross, ns = (p[c].to_numpy(dtype=float) for c in ("net", "gross", "net_stress"))
    m, sd = float(net.mean()), float(net.std(ddof=1))
    w, pw = p["weight"].to_numpy(), p["prev_weight"].to_numpy()
    long_, short_, flat = w > 0, w < 0, w == 0
    side = {}
    for name, sel in (("long", long_), ("short", short_)):
        side[name] = {
            "weeks": int(sel.sum()),
            "mean_net_bp": float(net[sel].mean()) if sel.any() else math.nan,
            "nw_t_net": nw_t(net[sel]),
        }
    by_year = {}
    for y, g in p.groupby("year"):
        gw = g["weight"].to_numpy()
        by_year[str(y)] = {
            "weeks": len(g),
            "mean_net_bp": float(g["net"].mean()),
            "mean_gross_bp": float(g["gross"].mean()),
            "nw_t_net": nw_t(g["net"].to_numpy()),
            "mean_weight": float(gw.mean()),
            "share_long": float((gw > 0).mean()),
            "share_short": float((gw < 0).mean()),
        }
    trade_orders = p["orders"].to_numpy() - p["roll_orders"].to_numpy()
    usd = m * USD_PER_BP
    return {
        "weeks": len(p),
        "mean_abs_w": float(np.abs(w).mean()),
        "mean_w": float(w.mean()),
        "share_long": float(long_.mean()),
        "share_short": float(short_.mean()),
        "share_flat": float(flat.mean()),
        "trades": int((w != pw).sum()),
        "reversals": int((np.sign(w) * np.sign(pw) < 0).sum()),
        "turnover_trade_units_per_week": float(trade_orders.mean()),
        "turnover_roll_units_per_week": float(p["roll_orders"].mean()),
        "turnover_trade_units_per_year": float(trade_orders.mean() * 52),
        "mean_gross_bp": float(gross.mean()),
        "nw_t_gross": nw_t(gross),
        "mean_net_bp": m,
        "nw_t_net": nw_t(net),
        "nw_lag": nw_lag(len(net)),
        "sd_net_bp": sd,
        "sharpe_annual_net": m / sd * math.sqrt(52) if sd > 0 else math.nan,
        "hit_rate_net": float((net > 0).mean()),
        "mean_net_stress_bp": float(ns.mean()),
        "nw_t_net_stress": nw_t(ns),
        "usd_per_week_one_unit": usd,
        "usd_per_day_one_unit": usd / float(p["sessions"].mean()),
        **concentration(net, p["year"].to_numpy()),
        "by_side": side,
        "by_year": by_year,
    }


def per_window(p: pd.DataFrame) -> dict[str, dict[str, object]]:
    """``summarize`` per window (never pooled)."""
    return {w: summarize(p.loc[p["window"] == w]) for w in WINDOWS}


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
    """Root series, schedule, signals and variants."""

    series: dict[str, RootSeries]
    sch: Schedule
    sig: Signals
    variants: dict[str, Variant]


def build_variants(sig: Signals) -> dict[str, Variant]:
    """H1 and the five secondary rules (the benchmark is built after the development mean |w|)."""
    spec = {
        "H1": ("INTL-1/H1/base", (("ZN", 1.0),)),
        "S1_zscore": ("INTL-1/S1/zscore", (("ZN", 1.0),)),
        "S2_zf": ("INTL-1/S2/zf", (("ZF", 1.0),)),
        "S3_equalweights": ("INTL-1/S3/equalweights", (("ZN", 1.0),)),
        "S4_dewgb": ("INTL-1/S4/dewgb", (("ZN", 1.0),)),
        "S5_curve": ("INTL-1/S5/curve", (("ZN", 1.0), ("ZT", -1.0))),
    }
    return {
        k: Variant(name=k, candidate_id=c, legs=legs, held=sig.held[k], target=sig.target[k])
        for k, (c, legs) in spec.items()
    }


def run_pipeline(
    bars: Mapping[str, pd.DataFrame], calendar: Sequence[dt.date], ticks: TickBook, inp: Inputs
) -> Pipeline:
    """Marks -> grids -> schedule -> signals -> target and held weights."""
    series = {
        r: build_root(r, marks_of(bars[r]), fronts_of(bars[r]), calendar, ticks) for r in ROOTS
    }
    sch = make_schedule(series["ZN"].grid, calendar)
    sig = compute_signals(sch, inp)
    return Pipeline(series=series, sch=sch, sig=sig, variants=build_variants(sig))


def simulate_variant(
    pipe: Pipeline,
    v: Variant,
    cost: Mapping[str, float],
    calendar: Sequence[dt.date],
    event_ret: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Weekly P&L of a variant (legs summed)."""
    paths = [
        leg_path(
            pipe.series[r],
            pipe.sch.study,
            v.held,
            sgn,
            cost[r],
            event_ret=event_ret if r == "ZN" else None,
        )
        for r, sgn in v.legs
    ]
    return weekly(paths, pipe.sch.study, v, calendar)


# ----------------------------------------------------------------------------------- causality
def corrupt_inputs(inp: Inputs, cut: pd.Timestamp, rng: np.random.Generator) -> Inputs:
    """Random values for every GSW row, foreign yield and GDP year not usable at ``cut``."""
    g = inp.gsw.copy()
    bad = (g["available_at"] > cut).to_numpy()
    g.loc[bad, list(PARAMS)] = rng.uniform(0.1, 9.0, size=(int(bad.sum()), len(PARAMS)))
    foreign = {}
    for c, f in inp.foreign.items():
        bad_f = (f["usable_at"] > cut).to_numpy()
        val = f["value"].to_numpy().copy()
        val[bad_f] = rng.uniform(-2.0, 12.0, size=int(bad_f.sum()))
        foreign[c] = f.assign(value=val)
    gdp = inp.gdp.copy()
    late = gdp.index > cut.tz_convert(NY).year - 2
    gdp.loc[late, :] = rng.uniform(1e11, 1e14, size=(int(late.sum()), gdp.shape[1]))
    return Inputs(gsw=g, foreign=foreign, gdp=gdp)


def corrupt_bars(
    bars: Mapping[str, pd.DataFrame], cut: np.datetime64, rng: np.random.Generator
) -> dict[str, pd.DataFrame]:
    """Copies of the bar frames whose close is random for every bar starting at or after cut."""
    out = {}
    for r, fr in bars.items():
        after = fr["ts"].to_numpy() >= cut
        close = fr["close"].to_numpy().copy()
        close[after] = rng.uniform(50.0, 200.0, size=int(after.sum()))
        out[r] = fr.assign(close=close)
    return out


def same_upto(base: Signals, new: Signals, k: int) -> bool:
    """Whether every variant's target and held weights agree on the first ``k`` study decisions."""
    return all(
        np.array_equal(base.target[n][:k], new.target[n][:k])
        and np.array_equal(base.held[n][:k], new.held[n][:k])
        for n in base.target
    )


def causality_check(
    bars: Mapping[str, pd.DataFrame],
    calendar: Sequence[dt.date],
    ticks: TickBook,
    inp: Inputs,
    base: Pipeline,
    *,
    bar_step: int = 26,
) -> dict[str, object]:
    """Corrupt every input not usable at each study decision; earlier signals must not change.

    (1) At every study decision: GSW rows with ``available_at`` after 15:00 NY, foreign yields
    usable after it and GDP years after Y - 2 get random values; the signal pipeline reruns from
    the schedule; every variant's target and held weight up to the cutoff must be identical.
    (2) Every ``bar_step``-th decision: also every bar starting at or after 15:00 NY gets a random
    close and the whole pipeline (marks, grid, schedule, signals) reruns. (3) Positive controls: the
    GSW row and the foreign values used at a cutoff are corrupted and S must change there.
    """
    rng = np.random.default_rng(SEED)
    sch = base.sch
    cuts = ny_utc(sch.study, DECISION_MINUTE)
    n_cmp = 0
    for i, cut in enumerate(cuts):
        new = compute_signals(sch, corrupt_inputs(inp, cut, rng))
        if not same_upto(base.sig, new, i + 1):
            msg = f"causality violated (inputs) at {sch.study[i]}"
            raise AssertionError(msg)
        n_cmp += (i + 1) * len(new.target)
    n_bar = 0
    for i in range(0, len(cuts), bar_step):
        cut = cuts[i]
        cb = corrupt_bars(bars, cut.tz_localize(None).to_datetime64(), rng)
        new_p = run_pipeline(cb, calendar, ticks, corrupt_inputs(inp, cut, rng))
        if new_p.sch.study[: i + 1] != sch.study[: i + 1] or not same_upto(
            base.sig, new_p.sig, i + 1
        ):
            msg = f"causality violated (bars) at {sch.study[i]}"
            raise AssertionError(msg)
        n_bar += 1
    controls = 0
    tab = base.sig.table
    for i in range(0, len(cuts), 52):
        cut = cuts[i]
        j = base.sig.n_burn + i
        g = inp.gsw.dropna(subset=list(PARAMS))
        used = g.loc[g["available_at"] <= cut, "available_at"].max()
        g2 = inp.gsw.copy()
        g2.loc[g2["available_at"] == used, "BETA0"] += 1.0
        t2 = spread_table(sch.all, Inputs(gsw=g2, foreign=inp.foreign, gdp=inp.gdp))
        f2 = {
            c: f.assign(value=np.where(f["usable_at"] <= cut, f["value"] + 1.0, f["value"]))
            for c, f in inp.foreign.items()
        }
        t3 = spread_table(sch.all, Inputs(gsw=inp.gsw, foreign=f2, gdp=inp.gdp))
        if (
            t2["S_gdp"].iloc[j] == tab["S_gdp"].iloc[j]
            or t3["S_gdp"].iloc[j] == tab["S_gdp"].iloc[j]
        ):
            msg = f"positive control failed at {sch.study[i]}"
            raise AssertionError(msg)
        controls += 1
    return {
        "input_cutoffs": len(cuts),
        "weights_compared": n_cmp,
        "bar_cutoffs": n_bar,
        "positive_control_cutoffs": controls,
        "passed": True,
        "corrupted": "GSW rows with available_at after 15:00 NY on the cutoff, foreign yields "
        "usable after it, GDP years after Y - 2 (every study decision); plus every ZT, ZF and ZN "
        "bar starting at or after 15:00 NY (every 26th decision, full pipeline rerun)",
        "positive_control": "corrupting the GSW row and foreign values used at the cutoff changes "
        "S there: passed",
    }


# ---------------------------------------------------------------------------------- diagnostics
def event_windows(calendar: Sequence[dt.date]) -> pd.DataFrame:
    """Event hours per session: 08:30 (BLS release days), 10:00 (every session), 14:00 (FOMC).

    No 10:00 release calendar for 2010-2022 exists in ``configs/``, so the 10:00 hour is taken on
    every session (ISM, new home sales, JOLTS, consumer sentiment and others cluster there).
    FOMC: from the statement time (14:00-14:30) for 60 minutes, ending at 15:00 at the latest.
    """
    bls = pd.read_csv(REPO / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    bls_days = set(pd.to_datetime(bls.loc[bls["time_et"] == "08:30", "date"]).dt.date)
    fomc = pd.read_csv(REPO / "configs" / "calendars" / "fomc_events.csv").dropna(
        subset=["statement_et"]
    )
    fomc_t = {}
    for d, t in zip(pd.to_datetime(fomc["date"]).dt.date, fomc["statement_et"], strict=True):
        h, m = (int(x) for x in str(t).split(":"))
        if 14 * 60 <= h * 60 + m <= 14 * 60 + 30:
            fomc_t[d] = h * 60 + m
    rows = []
    for d in calendar:
        if d in bls_days:
            rows.append((d, 8 * 60 + 30, 9 * 60 + 30, "ev_0830"))
        rows.append((d, 10 * 60, 11 * 60, "ev_1000"))
        if d in fomc_t:
            rows.append((d, fomc_t[d], min(fomc_t[d] + 60, DECISION_MINUTE), "ev_1400"))
    return pd.DataFrame(rows, columns=["session", "start", "end", "kind"])


def event_returns(bars: pd.DataFrame, rs: RootSeries, win: pd.DataFrame) -> pd.DataFrame:
    """Per grid interval (a, next a]: yield bp per unit long DV01 earned in each event hour.

    The event hour on session d (next grid session after a) is priced in the contract held from a:
    the close of the last bar starting before the window start and before its end, same session.
    """
    nxt = dict(itertools.pairwise(rs.grid))
    held = rs.held.to_dict()
    prev_of = {b: a for a, b in nxt.items()}
    win = win.loc[win["session"].isin(list(prev_of))].reset_index(drop=True)
    a_of = [prev_of[d] for d in win["session"]]
    sym = np.array([held[a] for a in a_of], dtype=object)
    t0 = ny_utc(win["session"].tolist(), 0).tz_localize(None).to_numpy("datetime64[ns]")
    start = t0 + (win["start"].to_numpy() * 60_000_000_000).astype("timedelta64[ns]")
    end = t0 + (win["end"].to_numpy() * 60_000_000_000).astype("timedelta64[ns]")
    p0 = np.full(len(win), np.nan)
    p1 = np.full(len(win), np.nan)
    for s in np.unique(sym):
        b = bars.loc[bars["symbol"] == s]
        ts, cl, sess = b["ts"].to_numpy(), b["close"].to_numpy(), b["session"].to_numpy()
        sel = np.flatnonzero(sym == s)
        for arr, t in ((p0, start[sel]), (p1, end[sel])):
            j = np.searchsorted(ts, t, side="left") - 1  # last bar starting before t
            ok = j >= 0
            jj = np.where(ok, j, 0)
            same = ok & (sess[jj] == win["session"].to_numpy()[sel])
            arr[sel] = np.where(same, cl[jj], np.nan)
    ret = 1e4 * (p1 / p0 - 1) / DURATION[rs.root]
    df = pd.DataFrame({"a": a_of, "kind": win["kind"], "ret": ret})
    missing = int(df["ret"].isna().sum())
    out = df.dropna().pivot_table(index="a", columns="kind", values="ret", aggfunc="sum")
    out.attrs["missing_windows"] = missing
    out.attrs["windows"] = len(df)
    return out


def diagnostics(h1: pd.DataFrame, sig: Signals, decisions: Sequence[dt.date]) -> dict[str, object]:
    """Yield-level correlation, event-hour P&L split and forecast-vs-realized, per window."""
    tab = sig.table
    y = tab["y_us"]
    gap = (y - y.expanding().mean().shift(1)).to_numpy()[sig.n_burn :]
    gap_of = dict(zip(decisions, gap, strict=True))
    out: dict[str, object] = {}
    ev_cols = [c for c in h1.columns if c.startswith("gross_ev_")]
    for w in WINDOWS:
        p = h1.loc[h1["window"] == w]
        g = np.array([gap_of[d] for d in p["decision"]])
        gross = p["gross"].to_numpy()
        ev = p[ev_cols].sum(axis=1).to_numpy()
        rest = gross - ev
        dy = -p["ret_ZN"].to_numpy()
        out[w] = {
            "corr_held_w_vs_yield_level_gap": float(np.corrcoef(p["weight"], g)[0, 1]),
            "corr_target_w_vs_yield_level_gap": float(np.corrcoef(p["target"], g)[0, 1]),
            "corr_target_w_vs_next_week_zn_yield_change_proxy": float(
                np.corrcoef(p["target"], dy)[0, 1]
            ),
            "event_hours": {
                "mean_gross_event_bp": float(ev.mean()),
                "nw_t_event": nw_t(ev),
                "mean_gross_rest_bp": float(rest.mean()),
                "nw_t_rest": nw_t(rest),
                "share_of_gross_in_event_hours": float(ev.sum() / gross.sum()),
                "by_kind_mean_bp": {c[6:]: float(p[c].mean()) for c in ev_cols},
                "by_kind_nw_t": {c[6:]: nw_t(p[c].to_numpy()) for c in ev_cols},
            },
        }
    return out


def beta_path(sig: Signals, sch: Schedule) -> dict[str, dict[str, object]]:
    """H1 regression at each year-end decision (beta in bp per 100 bp, NW t, R-squared).

    NW t at the pre-registered lag and at the paper's 52 lags.
    """
    s = sig.table["S_gdp"].to_numpy()
    y = sig.table["y_us"].to_numpy()
    dates = sch.all
    out = {}
    for yr in sorted({d.year for d in dates}):
        i = max(j for j, d in enumerate(dates) if d.year == yr)
        x, dy = s[:i], np.diff(y[: i + 1])
        r: dict[str, object] = {"decision": str(dates[i]), **ols_nw(x, dy, nw_lag(len(dy)))}
        r["nw_t_beta_lag52"] = ols_nw(x, dy, 52)["nw_t_beta"]
        out[str(yr)] = r
    return out


def paper_alignment(inp: Inputs, sig: Signals, sch: Schedule) -> dict[str, object]:
    """Diagnostic for the literature comparison only (ex post, never traded, not a trial).

    The paper pairs same-date US and foreign yields. Here every GSW row and foreign value is used
    on its own observation date (no publication lag), weekly on the last Federal Reserve business
    day of each ISO week, and dy_(t+1) is regressed on S_t over fixed samples (full-sample OLS,
    NW t at 52 lags as in the paper and at the pre-registered lag). The tradable construction
    (GSW row about 14 days old, foreign values 1 day old) is shown on the same samples beside it.
    """
    sync = Inputs(
        gsw=inp.gsw.assign(available_at=inp.gsw["date"].dt.tz_convert("UTC").dt.as_unit("ns")),
        foreign={
            c: f.assign(usable_at=pd.to_datetime(f["date"]).dt.tz_localize("UTC").dt.as_unit("ns"))
            for c, f in inp.foreign.items()
        },
        gdp=inp.gdp,
    )
    bd = pd.bdate_range("2000-01-01", "2022-12-31", freq="C", holidays=list(HOLIDAYS))
    days = last_per_iso_week(bd.date.tolist())
    tab = spread_table(days, sync)
    samples = {
        "paper_2000_2019": (dt.date(2000, 1, 1), dt.date(2019, 12, 31)),
        "development_2010_06_2018": WINDOWS["development"],
        "validation_2019_2022": WINDOWS["validation"],
    }
    lag_tab = sig.table
    out: dict[str, object] = {}
    for name, (a, b) in samples.items():
        row: dict[str, object] = {}
        for label, t, col_dates in (
            ("synchronized_ex_post", tab, days),
            ("tradable_preregistered", lag_tab, sch.all),
        ):
            sel = np.array([a <= d <= b for d in col_dates])
            y = t["y_us"].to_numpy()[sel]
            for sname, col in (("gdp", "S_gdp"), ("equal", "S_eq")):
                s = t[col].to_numpy()[sel]
                r = ols_nw(s[:-1], np.diff(y), 52)
                r["nw_t_beta_prereg_lag"] = ols_nw(s[:-1], np.diff(y), nw_lag(len(y) - 1))[
                    "nw_t_beta"
                ]
                r["spread_ar1"] = float(np.corrcoef(s[:-1], s[1:])[0, 1])
                row[f"{label}_{sname}"] = r
        out[name] = row
    sel = np.array([d <= dt.date(2019, 12, 31) for d in days])
    y_us = tab["y_us"].to_numpy()[sel]
    y_f = (
        tab[[f"w_{c}" for c in COUNTRIES]].to_numpy()
        * tab[[f"y_{c}" for c in COUNTRIES]].to_numpy()
    ).sum(axis=1)[sel]
    out["corr_weekly_changes_us_vs_foreign_2000_2019"] = float(
        np.corrcoef(np.diff(y_us), np.diff(y_f))[0, 1]
    )
    return out


def secondary_tests(per: Mapping[str, pd.DataFrame]) -> dict[str, dict[str, object]]:
    """The five development-only tests: one-sided NW p of mean net > 0, Holm across the five."""
    out: dict[str, dict[str, object]] = {}
    for name in SECONDARY:
        p = per[name].loc[per[name]["window"] == "development"]
        s = summarize(p)
        s.pop("by_year")
        s["p_one_sided"] = float(1 - stats.norm.cdf(num(s, "nw_t_net")))
        out[name] = s
    adj = holm([num(v, "p_one_sided") for v in out.values()])
    for v, a in zip(out.values(), adj, strict=True):
        v["holm_p"] = a
        v["pass_holm_5pct"] = bool(a < 0.05 and num(v, "mean_net_bp") > 0)
    return out


NOTES: Final = {
    "H1": "weekly ZN position clip(-f / sd fitted, -1, 1) from the expanding regression on the "
    "GDP-weighted US-foreign 10y spread; 0.25 trade threshold; desk net at USD 3k DV01 per order",
    "B_always_long": "benchmark, not a test: always long ZN at the development mean |w| of H1",
    "S1_zscore": "w = clip((S - mean of previous 156 weeks) / sd, -1, 1); 0.25 threshold",
    "S2_zf": "H1 weights traded in ZF (D = 4.1)",
    "S3_equalweights": "equal country weights in the foreign yield; own expanding regression",
    "S4_dewgb": "Germany and UK only (GDP weights); own expanding regression",
    "S5_curve": "H1 weights as a DV01-neutral flattener: long ZN, short ZT, USD 3k DV01 per leg",
}


def trial_rows(per: Mapping[str, pd.DataFrame], code: str) -> list[dict[str, object]]:
    """One record per evaluated candidate, window and metric (``trials.jsonl``)."""
    cid = {
        "H1": "INTL-1/H1/base",
        "B_always_long": "INTL-1/B/always-long",
        "S1_zscore": "INTL-1/S1/zscore",
        "S2_zf": "INTL-1/S2/zf",
        "S3_equalweights": "INTL-1/S3/equalweights",
        "S4_dewgb": "INTL-1/S4/dewgb",
        "S5_curve": "INTL-1/S5/curve",
    }
    rows: list[dict[str, object]] = []
    for name, candidate in cid.items():
        wins = (
            ("development", "validation") if name in {"H1", "B_always_long"} else ("development",)
        )
        for w in wins:
            x = per[name].loc[per[name]["window"] == w, "net"].to_numpy()
            for metric, value, unit in (("net_bp_per_week", float(x.mean()), "bp"),
                                        ("nw_t", nw_t(x), "t")):  # fmt: skip
                rows.append(
                    {
                        "candidate_id": candidate,
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": metric,
                        "value": value,
                        "unit": unit,
                        "n_obs": len(x),
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": NOTES[name],
                    }
                )
    return rows


def weeks_table(per: Mapping[str, pd.DataFrame], sig: Signals) -> pd.DataFrame:
    """Weekly H1 table: dates, positions, signal sign and z, derived returns only (no prices)."""
    h1 = per["H1"]
    n = len(h1)
    out = pd.DataFrame(
        {
            "decision_date": h1["decision"].astype("str"),
            "next_decision_date": h1["next_decision"].astype("str"),
            "window": h1["window"],
            "h1_target_w": h1["target"].round(3),
            "h1_held_w": h1["weight"].round(3),
            "forecast_sign": -np.sign(h1["target"]).astype(int),
            "spread_z_expanding": np.round(sig.spread_z[:n], 2),
            "zn_yield_change_proxy_bp": (-h1["ret_ZN"]).round(3),
            "h1_gross_bp": h1["gross"].round(3),
            "h1_event_hours_gross_bp": h1[[c for c in h1.columns if c.startswith("gross_ev_")]]
            .sum(axis=1)
            .round(3),
            "h1_net_bp": h1["net"].round(3),
            "h1_net_stress_bp": h1["net_stress"].round(3),
            "roll_in_week": per["B_always_long"]["roll_orders"].to_numpy() > 0,
        }
    )
    for name in ("B_always_long", *SECONDARY):
        out[f"{name}_net_bp"] = per[name]["net"].round(3).to_numpy()
    return out


# ---------------------------------------------------------------------------------------- main
def data_checks(
    pipe: Pipeline,
    per: Mapping[str, pd.DataFrame],
    calendar: Sequence[dt.date],
    bars: Mapping[str, pd.DataFrame],
) -> dict[str, object]:
    """Week identity, listed exclusions, rolls, input ages and mark timing."""
    sch, sig = pipe.sch, pipe.sig
    h1 = per["H1"]
    n_cal_weeks = len({d.isocalendar()[:2] for d in calendar})
    listed = 1 + len(sch.weeks_without_mark)
    if n_cal_weeks != len(h1) + listed or len(sch.study) != len(h1) + 1:
        msg = "a week was dropped silently"
        raise AssertionError(msg)
    zn = pipe.series["ZN"]
    mins = marks_of(bars["ZN"])["minute"].to_dict()
    tab = sig.table.iloc[sig.n_burn :]
    gdp_w = sig.table.assign(year=[d.year for d in sig.table["date"]]).groupby("year")[
        [f"w_{c}" for c in COUNTRIES]
    ]
    return {
        "calendar_sessions": len(calendar),
        "weeks_identity": f"{n_cal_weeks} calendar weeks = {len(h1)} scored + 1 last decision "
        f"(no next mark) + {len(sch.weeks_without_mark)} weeks without a ZN mark",
        "weeks_listed": {
            "last_decision_no_next_mark_in_extract": [str(sch.study[-1])],
            "calendar_weeks_without_zn_mark": sch.weeks_without_mark,
        },
        "burn_in_decisions": len(sch.burn_in),
        "first_burn_in_decision": str(sch.burn_in[0]),
        "regression_pairs_at_first_study_decision": int(sig.reg["S_gdp"].n_pairs[sig.n_burn]),
        "sessions_without_mark": {r: len(pipe.series[r].no_mark) for r in ROOTS},
        "returns_spanning_an_unmarked_session": {
            r: int((pipe.series[r].span > 1).sum()) for r in ROOTS
        },
        "rolls": {r: int(pipe.series[r].roll.sum()) for r in ROOTS},
        "zn_decision_marks_not_14_59": [
            str(d) for d in sch.study if mins[d, zn.front[d]] != MARK_LAST_MINUTE
        ],
        "decisions_not_friday": [str(d) for d in sch.study if d.weekday() != 4],
        "max_gsw_row_age_days_at_study_decision": int(tab["gsw_age_days"].max()),
        "median_gsw_row_age_days_at_study_decision": float(tab["gsw_age_days"].median()),
        "max_foreign_age_days_at_study_decision": {
            c: int(tab[f"age_{c}_days"].max()) for c in COUNTRIES
        },
        "min_foreign_age_days_at_study_decision": {
            c: int(tab[f"age_{c}_days"].min()) for c in COUNTRIES
        },
        "gdp_weights_by_decision_year": {
            str(y): {c: round(float(v), 4) for c, v in row.items()}
            for y, row in gdp_w.mean().iterrows()
        },
        "ticks_used_32nds": {
            r: sorted({round(float(t) * 32, 4) for t in pipe.series[r].tick.dropna()})
            for r in ROOTS
        },
    }


def main() -> None:
    """Run the study and write results.json, weeks.csv and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    calendar = sorted(intl1.sessions()["session_date"].tolist())
    bars = {r: prepare_bars(r) for r in ROOTS}
    ids = {int(i) for b in bars.values() for i in b["instrument_id"].unique()}
    ticks = load_ticks(ids)
    inp = load_inputs()
    table = desk_cost.load(intl1.study_dir() / "desk_cost.toml")
    cost = {r: table[r].order_cost_bp(SIZE_K) for r in ROOTS}  # never written out
    pipe = run_pipeline(bars, calendar, ticks, inp)

    ev_ret = event_returns(bars["ZN"], pipe.series["ZN"], event_windows(calendar))
    per: dict[str, pd.DataFrame] = {}
    for name, v in pipe.variants.items():
        per[name] = simulate_variant(pipe, v, cost, calendar, ev_ret if name == "H1" else None)
    h1 = per["H1"]
    dev_abs = float(h1.loc[h1["window"] == "development", "weight"].abs().mean())
    n_dec = len(pipe.sch.study)
    bench = Variant(
        name="B_always_long",
        candidate_id="INTL-1/B/always-long",
        legs=(("ZN", 1.0),),
        held=np.full(n_dec, dev_abs),
        target=np.full(n_dec, dev_abs),
    )
    per["B_always_long"] = simulate_variant(pipe, bench, cost, calendar)
    b = per["B_always_long"]
    if h1["decision"].tolist() != b["decision"].tolist():
        msg = "benchmark weeks differ from H1 weeks"
        raise AssertionError(msg)
    diff = {}
    for w in WINDOWS:
        m = h1["window"] == w
        d = (h1.loc[m, "net"] - b.loc[m, "net"]).to_numpy()
        diff[w] = {
            "weeks": len(d),
            "mean_bp": float(d.mean()),
            "nw_t": nw_t(d),
            "usd_per_week_one_unit": float(d.mean()) * USD_PER_BP,
            "corr_h1_vs_benchmark": float(np.corrcoef(h1.loc[m, "net"], b.loc[m, "net"])[0, 1]),
        }

    h1_rep = per_window(h1)
    sec = secondary_tests(per)
    dev = (h1["window"] == "development").to_numpy()
    trial_srs = [float(h1.loc[dev, "net"].mean() / h1.loc[dev, "net"].std(ddof=1))]
    trial_srs += [num(s, "sharpe_annual_net") / math.sqrt(52) for s in sec.values()]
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
        "3_l1_to_l2": "applies only if 1 and 2 pass: Grok and Antigravity blind studies, then one "
        "holdout run by Claude" + (" (triggered)" if k1 and k2 else " (not triggered)"),
        "overall": "reject" if not (k1 and k2) else "pass development and validation (L1 -> L2)",
    }

    causal = causality_check(bars, calendar, ticks, inp, pipe)
    results = {
        "study": "INTL-1",
        "researcher": "claude",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "units": "per decision week: yield bp per unit (one unit = USD 3k DV01 per leg; x 3,000 = "
        "USD); net = gross - desk-v1 cost at USD 3k DV01 per order",
        "h1": h1_rep,
        "beta_path_year_end": beta_path(pipe.sig, pipe.sch),
        "paper_comparison": paper_alignment(inp, pipe.sig, pipe.sch),
        "benchmark_always_long": {"weight": dev_abs, **per_window(b)},
        "h1_minus_benchmark": diff,
        "diagnostics": diagnostics(h1, pipe.sig, pipe.sch.study)
        | {
            "event_windows_priced": ev_ret.attrs["windows"],
            "event_windows_missing_bar": ev_ret.attrs["missing_windows"],
        },
        "secondary_development": sec,
        "deflated_sharpe_h1_development": dsr,
        "kill_criteria": kill,
        "n_variants_evaluated": 1 + len(sec),
        "causality_check": causal,
        "data_checks": data_checks(pipe, per, calendar, bars),
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=float) + "\n")
    weeks_table(per, pipe.sig).to_csv(HERE / "weeks.csv", index=False)
    rows = trial_rows(per, code)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    keys = ("weeks", "mean_abs_w", "share_long", "share_short", "mean_gross_bp", "mean_net_bp",
            "nw_t_net", "trades")  # fmt: skip
    brief = {
        "h1": {w: {k: h1_rep[w][k] for k in keys} for w in WINDOWS},
        "benchmark_weight": dev_abs,
        "minus_benchmark": diff,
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
