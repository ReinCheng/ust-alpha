# ruff: noqa: PLR0911, PLR0912, PLR0915, PLR0917
"""L0 batch 32 screen B (Claude, second implementation): EXLIQ-1, BILLREOP-1 and MARGIN-1.

Binding rules: ``research/signals/L0/batch_2026-12-08_b32_flows.md`` (card sections Rank 5, 7 and 8
of ``research/ideas/gap_scan_2026-12-08/CARDS.md`` and the common rules of batch 31). The numbered
rulings are in ``REPORT.md`` and were written before any return was computed. Run from the worktree
root with the data tree::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b32b/run_b32b.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only (no price level, no
trade ledger, no cost parameter). Nothing dated 2025-01-01 or later is loaded (ruling 1).
"""

import hashlib
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow.dataset as ds
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.book import ledger
from ustalpha.cashrv.cards import se_floor
from ustalpha.cashrv.financing import financing_fractions, read_rates
from ustalpha.cashrv.windows import EARLY_CLOSES, read_cash_prices, settle_days, settlement_holidays
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.verdict import eom1_booked

NY: Final = ZoneInfo("America/New_York")
UTC: Final = ZoneInfo("UTC")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261208"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)
DECISION_K: Final = desk_cost.DECISION_K
USD_UNIT: Final = DECISION_K * 1_000
DURATION: Final[dict[str, float]] = {"ZT": 1.9, "ZF": 4.5, "ZN": 6.3, "ZB": 15.0, "UB": 22.0}
FUT_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
CASH_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2018, 1, 2), date(2020, 12, 31)),
    "validation": (date(2021, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
FUT_SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    "2010-12": (date(2010, 6, 7), date(2012, 12, 31)),
    "2013-15": (date(2013, 1, 1), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
}
CASH_SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    str(y): (date(y, 1, 1), date(y, 12, 31)) for y in (2018, 2019, 2020)
}
VAL_YEARS: Final[dict[str, float]] = {"futures": 4.0, "cash": 2.0}
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MDE_Z: Final = 2.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
CORR_MIN_OBS: Final = 250
FEE_USD_PER_SIDE: Final = 1.25
CONTRACT_POINT_USD: Final = 1_000.0  # every root here: USD 1,000 per price point
EXLIQ_MEDIAN_N: Final = 12
MARGIN_Z_N: Final = 60
MARGIN_Z: Final = 1.5
BILL_SPIKE_BP: Final = 10.0
BILL_EXIT_STEPS: Final = 3
BILL_MEDIAN_N: Final = 52
BILL_MEDIAN_MIN: Final = 26
BILL_NZ_MIN: Final = 5
LTD_BEFORE_LAST: Final[dict[str, int]] = {"ZT": 0, "ZF": 0, "ZN": 7, "ZB": 7, "UB": 7}
QUARTER_MONTHS: Final = (3, 6, 9, 12)
FRIDAY: Final = 4
LOADED: dict[str, date] = {}


# ---------------------------------------------------------------------------------------------
# Seal, clock and small pure helpers
# ---------------------------------------------------------------------------------------------


def guard(days: Iterable[date], what: str) -> None:
    """Raise if any loaded date is in the sealed years; record the latest date per dataset."""
    values = [d for d in days if d is not None and not (isinstance(d, float) and math.isnan(d))]
    if not values:
        return
    last = max(values)
    if last >= SEAL:
        msg = f"{what}: a row dated {last} is in the sealed years (>= {SEAL})"
        raise ValueError(msg)
    LOADED[what] = max(LOADED.get(what, last), last)


def ny_ts(day: date, hh: int, mm: int = 0, ss: int = 0) -> pd.Timestamp:
    """New York wall-clock time on ``day`` as a tz-aware UTC timestamp."""
    return pd.Timestamp(datetime.combine(day, time(hh, mm, ss), tzinfo=NY)).tz_convert(UTC)


def last_trade_before(
    bars: pd.DataFrame, before: pd.Timestamp, not_before: pd.Timestamp
) -> float | None:
    """Close of the last bar with volume starting in ``[not_before, before)``; None if absent.

    Args:
        bars: one contract's bars with ``ts`` (tz-aware UTC bar start), ``close``, ``volume``.
        before: "at or before T": the bar must start before T.
        not_before: the earliest admissible bar start (the signal's known time).
    """
    sel = bars.loc[(bars["ts"] < before) & (bars["ts"] >= not_before) & (bars["volume"] > 0)]
    if sel.empty:
        return None
    return float(sel.loc[sel["ts"].idxmax(), "close"])


def vwap_proxy(bars: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> float | None:
    """Volume-weighted mean close of bars starting in ``[start, end)`` (ruling 13)."""
    sel = bars.loc[(bars["ts"] >= start) & (bars["ts"] < end) & (bars["volume"] > 0)]
    if sel.empty:
        return None
    w = sel["volume"].to_numpy(dtype=float)
    return float((sel["close"].to_numpy(dtype=float) * w).sum() / w.sum())


def itm_exposure(options: pd.DataFrame, proxy: float, tick: float) -> float:
    """D = OI of in-the-money calls - OI of in-the-money puts (ruling 14).

    Args:
        options: ``cp`` ("C"/"P"), ``strike`` and ``oi`` (contracts) of one expiring series.
        proxy: settlement proxy of the underlying (price points).
        tick: one futures tick; strikes with |K - proxy| <= tick are dropped.
    """
    k = options["strike"].to_numpy(dtype=float)
    oi = options["oi"].to_numpy(dtype=float)
    far = np.abs(k - proxy) > tick + 1e-12
    call = options["cp"].to_numpy() == "C"
    calls = far & call & (k < proxy)
    puts = far & ~call & (k > proxy)
    return float(oi[calls].sum() - oi[puts].sum())


def previous_median(values: pd.Series, n: int, min_n: int | None = None) -> pd.Series:
    """Median of |value| over the previous ``n`` defined values (the current one excluded)."""
    need = n if min_n is None else min_n
    a = values.abs()
    return a.shift(1).rolling(n, min_periods=need).median()


def zscore_previous(x: pd.Series, eligible: pd.Series, n: int) -> pd.Series:
    """(x_d - mean) / sd over the previous ``n`` eligible defined values (ruling 29)."""
    out = pd.Series(np.nan, index=x.index)
    hist = x.where(eligible & x.notna())
    vals = hist.to_numpy(dtype=float)
    keep = np.flatnonzero(np.isfinite(vals))
    pos = np.searchsorted(keep, np.arange(len(x)))  # eligible obs strictly before i
    xv = x.to_numpy(dtype=float)
    res = np.full(len(x), np.nan)
    for i in range(len(x)):
        p = pos[i]
        if p < n or not math.isfinite(xv[i]):
            continue
        h = vals[keep[p - n : p]]
        sd = float(h.std(ddof=1))
        if sd > 0:
            res[i] = (xv[i] - float(h.mean())) / sd
    out[:] = res
    return out


def move_bp(p0: float, p1: float, duration: float) -> float:
    """Long P&L in yield bp per unit DV01 of a price move p0 -> p1 (ruling 4)."""
    return (p1 / p0 - 1.0) * 10_000.0 / duration


def tick_stress_bp(price: float, tick: float, duration: float) -> float:
    """One tick plus USD 1.25 per contract of one order, bp per USD 3k DV01 (ruling 5)."""
    tick_bp = tick / price * 10_000.0 / duration
    contracts = USD_UNIT / (0.1 * price * duration * CONTRACT_POINT_USD / 1_000.0)
    return tick_bp + FEE_USD_PER_SIDE * contracts / USD_UNIT


def bill_mmy(price: float | np.ndarray, days: float | np.ndarray) -> Any:
    """Money-market yield in percent of a bill price per 100 with ``days`` to maturity."""
    return (100.0 / np.asarray(price, dtype=float) - 1.0) * 360.0 / np.asarray(days) * 100.0


def bill_dv01(price: float, days: float) -> float:
    """Price points per 100 face per bp of money-market yield (ruling 21)."""
    return price * price * days / 3.6e8


def floored(daily: np.ndarray) -> dict[str, float]:
    """Mean and floored t of a daily ledger, SE = max(iid, NW10, NW21) (ruling 8)."""
    inf = se_floor(daily)
    return {"mean": inf.mean_bp, "se": inf.se_bp, "t": inf.t}


def event_t(net: np.ndarray) -> float:
    """Iid t of the mean of a per-event series."""
    if len(net) < 2:
        return math.nan
    sd = float(np.std(net, ddof=1))
    return float(np.mean(net)) / (sd / math.sqrt(len(net))) if sd > 0 else math.nan


# ---------------------------------------------------------------------------------------------
# Calendars
# ---------------------------------------------------------------------------------------------


def _good_friday(year: int) -> date:
    a, b, c = year % 19, year // 100, year % 100
    d, e = b // 4, b % 4
    f = (b + 8) // 25
    g = (b - f + 1) // 3
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    ll = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 22 * ll) // 451
    month = (h + ll - 7 * m + 114) // 31
    day = (h + ll - 7 * m + 114) % 31 + 1
    return date(year, month, day) - timedelta(days=2)


def sifma_early_closes(years: Iterable[int]) -> frozenset[date]:
    """Rule-generated SIFMA early closes (ruling 6)."""
    ys = sorted(set(years))
    observed = {
        d.date()
        for d in USFederalHolidayCalendar().holidays(
            date(ys[0] - 1, 1, 1), date(ys[-1] + 1, 12, 31)
        )
    }

    def eve(holiday: date, *, skip_observed: bool = True) -> date:
        d = holiday - timedelta(days=1)
        while d.weekday() >= 5 or (skip_observed and d in observed):
            d -= timedelta(days=1)
        return d

    out: set[date] = set()
    for y in ys:
        gf = _good_friday(y)
        out.add(eve(gf))
        memorial = max(d for d in observed if d.year == y and d.month == 5)
        out.add(eve(memorial))
        out.add(eve(date(y, 7, 4)))
        thanksgiving = max(d for d in observed if d.year == y and d.month == 11 and d.day >= 22)
        out.add(thanksgiving + timedelta(days=1))
        out.add(eve(date(y, 12, 25)))
        out.add(eve(date(y + 1, 1, 1), skip_observed=False))
    return frozenset(d for d in out if d.year in ys)


def fomc_days() -> frozenset[date]:
    """FOMC statement days (scheduled and unscheduled) before the seal."""
    f = pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_dates.csv")
    f = f.loc[f["kind"].isin(["statement", "unscheduled_statement"])]
    days = [date.fromisoformat(str(x)) for x in f["date"]]
    return frozenset(d for d in days if d < SEAL)


def bls_days() -> frozenset[date]:
    """BLS 08:30 release days to 2024 (ruling 7)."""
    base = pd.read_csv(DATA_DIR / "studies" / "l0b30" / "calendars" / "us_bls_0830.csv")
    ext = pd.read_csv(DATA_DIR / "studies" / "intra1_hb" / "calendars" / "us_bls_0830.csv")
    a = {date.fromisoformat(str(x)) for x in base.loc[base["time_et"] == "08:30", "date"]}
    b_all = {date.fromisoformat(str(x)) for x in ext.loc[ext["time_et"] == "08:30", "date"]}
    b = {d for d in b_all if d < SEAL}
    cut = max(a)
    if {d for d in a if d.year >= 2010} != {d for d in b if date(2010, 1, 1) <= d <= cut}:
        msg = "the two BLS calendars disagree before 2023"
        raise ValueError(msg)
    return frozenset(a | {d for d in b if d > cut})


# ---------------------------------------------------------------------------------------------
# Costs
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Costs:
    """desk-v1 per-order costs in bp of yield per unit DV01 (parameters never printed)."""

    models: Mapping[str, desk_cost.DeskCost] = field(repr=False)
    clamped: int = 0

    def order_bp(self, name: str, k: float) -> float:
        """Per-order cost (bp per unit DV01) of an order of ``k`` USD thousand DV01 (ruling 5)."""
        m = self.models[name]
        if k < m.dv01_min_k:
            self.clamped += 1
            return m.order_cost_bp(m.dv01_min_k)
        return m.order_cost_bp(k)

    def order_bp_per_unit(self, name: str, k: float) -> float:
        """Cost of one order of size ``k`` in bp per USD 3k DV01 unit."""
        return self.order_bp(name, k) * k / DECISION_K


def load_costs() -> Costs:
    """Desk-v1 table; its 3k per-order cost must equal the l0b30 fixed file (ruling 5)."""
    full = desk_cost.load()
    fixed = desk_cost.load(DATA_DIR / "studies" / "l0b30" / "desk_cost.toml")
    for root in ("ZT", "ZF", "ZN", "ZB"):
        if (
            abs(full[root].order_cost_bp(DECISION_K) - fixed[root].order_cost_bp(DECISION_K))
            > 1e-12
        ):
            msg = f"desk-v1 and the l0b30 file disagree at 3k for {root}"
            raise ValueError(msg)
    return Costs(models=full)


# ---------------------------------------------------------------------------------------------
# Futures readers (all sealed)
# ---------------------------------------------------------------------------------------------


def _years_of(days: Iterable[date]) -> list[int]:
    return sorted({d.year for d in days})


def read_bars(schema: str, root: str, days: Sequence[date], ids: Iterable[int]) -> pd.DataFrame:
    """Bars of ``root`` for the given CME session dates and instrument ids (sealed)."""
    days = sorted(set(days))
    if not days:
        return pd.DataFrame(columns=["ts", "instrument_id", "close", "volume", "session_date"])
    guard(days, f"{schema} {root} request")
    parts = []
    for y in _years_of(days):
        if y >= SEAL.year:
            continue
        base = DATA_DIR / "norm" / "v1" / schema / f"root={root}" / f"year={y}"
        dset = ds.dataset(base, format="parquet")
        flt = ds.field("session_date").isin([d for d in days if d.year in {y - 1, y, y + 1}])
        flt &= ds.field("instrument_id").isin(sorted({int(i) for i in ids}))
        flt &= ds.field("session_date") < SEAL
        t = dset.to_table(
            filter=flt, columns=["ts_event", "instrument_id", "close", "volume", "session_date"]
        )
        parts.append(t.to_pandas())
    out = pd.concat(parts, ignore_index=True).rename(columns={"ts_event": "ts"})
    out = out.assign(volume=out["volume"].astype(float))
    guard(out["session_date"], f"{schema} {root}")
    return out.sort_values("ts", kind="stable").reset_index(drop=True)


def read_rolls(root: str) -> pd.DataFrame:
    """Volume front per CME session date (sealed)."""
    t = ds.dataset(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet", format="parquet").to_table(
        filter=(ds.field("root") == root) & (ds.field("session_date") < pd.Timestamp(SEAL)),
        columns=["session_date", "front_id"],
    )
    r = t.to_pandas()
    r = r.assign(session_date=pd.DatetimeIndex(r["session_date"]).date)
    guard(r["session_date"], "rolls_volume")
    return r.dropna(subset=["front_id"]).assign(front_id=lambda f: f["front_id"].astype(np.int64))


def read_daily_stats(root: str) -> pd.DataFrame:
    """Settlement and open interest per contract and trade date (sealed)."""
    t = ds.dataset(
        DATA_DIR / "ref" / "v1" / "daily_stats" / f"root={root}", format="parquet"
    ).to_table(
        filter=ds.field("trade_date") < SEAL,
        columns=[
            "instrument_id",
            "symbol",
            "trade_date",
            "settle_px",
            "open_interest",
            "open_interest_at",
        ],
    )
    d = t.to_pandas()
    guard(d["trade_date"], f"daily_stats {root}")
    return d.loc[~d["symbol"].astype(str).str.contains("-", regex=False)].reset_index(drop=True)


def read_future_ticks(root: str, pairs: pd.DataFrame) -> dict[tuple[int, date], float]:
    """``min_price_increment`` of futures by (instrument id, session date) (PROCESS 2b ticks)."""
    days = sorted(set(pairs["day"]))
    out: dict[tuple[int, date], float] = {}
    if not days:
        return out
    guard(days, f"definition {root} request")
    ids = sorted({int(i) for i in pairs["iid"]})
    for y in _years_of(days):
        base = DATA_DIR / "norm" / "v1" / "definition" / f"root={root}" / f"year={y}"
        flt = (
            ds.field("instrument_id").isin(ids)
            & ds.field("session_date").isin([d for d in days if d.year == y])
            & (ds.field("instrument_class") == "F")
        )
        t = ds.dataset(base, format="parquet").to_table(
            filter=flt, columns=["instrument_id", "session_date", "min_price_increment"]
        )
        f = t.to_pandas()
        guard(f["session_date"], f"definition {root}")
        for iid, day, tick in f.drop_duplicates(["instrument_id", "session_date"]).itertuples(
            index=False
        ):
            out[int(iid), day] = float(tick)
    # a session missing from the definitions takes the contract's nearest earlier tick
    for iid, day in pairs.itertuples(index=False):
        if (int(iid), day) not in out:
            known = sorted((d, v) for (i, d), v in out.items() if i == int(iid) and d <= day)
            if known:
                out[int(iid), day] = known[-1][1]
    return out


# ---------------------------------------------------------------------------------------------
# Settlement sessions, z and roll windows (MARGIN-1; also the futures ledger calendar)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class RootDays:
    """Per settlement session of one root: front, settlement change, z, OI change and its time."""

    root: str
    frame: pd.DataFrame  # index session date


def settlement_days(root: str, early: frozenset[date]) -> RootDays:
    """Settlement sessions with x_d (bp), z, aggregate OI change and OI time (rulings 28-30)."""
    rolls = read_rolls(root).set_index("session_date")["front_id"]
    stats = read_daily_stats(root)
    settle = stats.dropna(subset=["settle_px"]).set_index(["instrument_id", "trade_date"])[
        "settle_px"
    ]
    settle = settle.loc[~settle.index.duplicated(keep="last")]
    days = sorted(d for d in rolls.index if d.weekday() < 5)
    rows = []
    for d in days:
        fid = int(rolls[d])
        if (fid, d) in settle.index:
            rows.append((d, fid, float(settle[fid, d])))
    f = pd.DataFrame(rows, columns=["day", "front", "settle"]).set_index("day")
    prev_day = pd.Series([None, *f.index[:-1]], index=f.index)
    x = []
    for d, fid in f["front"].items():
        p = prev_day[d]
        if p is not None and (int(fid), p) in settle.index:
            x.append(
                -move_bp(float(settle[int(fid), p]), float(f.loc[d, "settle"]), DURATION[root])
            )
        else:
            x.append(math.nan)
    f = f.assign(x_bp=x, prev=prev_day)
    eligible = pd.Series([d not in early for d in f.index], index=f.index)
    f = f.assign(z=zscore_previous(f["x_bp"], eligible, MARGIN_Z_N))
    # aggregate open interest (ruling 30)
    oi = stats.dropna(subset=["open_interest"])
    agg = oi.groupby("trade_date").agg(
        oi_sum=("open_interest", "sum"), oi_at=("open_interest_at", "max")
    )
    front_oi = oi.set_index(["instrument_id", "trade_date"])["open_interest"]
    front_oi = front_oi.loc[~front_oi.index.duplicated(keep="last")]
    has_front = [(int(fid), d) in front_oi.index for d, fid in f["front"].items()]
    f = f.assign(
        oi_sum=agg["oi_sum"].reindex(f.index).to_numpy(dtype=float),
        oi_at=agg["oi_at"].reindex(f.index).to_numpy(),
        front_oi_ok=has_front,
    )
    prev_ok = f["front_oi_ok"].shift(1, fill_value=False).astype(bool)
    d_oi = f["oi_sum"] - f["oi_sum"].shift(1)
    f = f.assign(d_oi=d_oi.where(f["front_oi_ok"] & prev_ok))
    return RootDays(root=root, frame=f)


def _last_bday(year: int, month: int, bdays: Sequence[date]) -> date | None:
    c = [d for d in bdays if d.year == year and d.month == month]
    return max(c) if c else None


def roll_windows(root: str, bdays: Sequence[date]) -> list[tuple[date, date]]:
    """[first notice - 10 business days, last trading day] per quarterly contract (ruling 32)."""
    out = []
    sb = sorted(bdays)
    idx = {d: i for i, d in enumerate(sb)}
    years = _years_of(sb)
    for y in [*years, years[-1] + 1]:
        for m in QUARTER_MONTHS:
            py, pm = (y, m - 1)
            fnd = _last_bday(py, pm, sb)
            last = _last_bday(y, m, sb)
            if fnd is None:
                continue
            start = sb[max(idx[fnd] - 10, 0)]
            end = sb[-1] if last is None else sb[max(idx[last] - LTD_BEFORE_LAST[root], 0)]
            out.append((start, end))
    return out


def in_windows(day: date, windows: Sequence[tuple[date, date]]) -> bool:
    """True when ``day`` lies in any closed window."""
    return any(a <= day <= b for a, b in windows)


def bars_early(bars: pd.DataFrame, day: date) -> bool:
    """True when the contract has no bar starting 14:00-14:59 New York on ``day`` (ruling 6)."""
    lo, hi = ny_ts(day, 14), ny_ts(day, 15)
    return not ((bars["ts"] >= lo) & (bars["ts"] < hi) & (bars["volume"] > 0)).any()


def first_minute_fill(bars: pd.DataFrame, t: pd.Timestamp, latest_start: pd.Timestamp) -> Any:
    """(fill price, bar start) of the first minute at or after ``t`` (ruling 3); None if absent."""
    start = t.ceil("min")
    sel = bars.loc[(bars["ts"] >= start) & (bars["ts"] < latest_start) & (bars["volume"] > 0)]
    if sel.empty:
        return None
    i = sel["ts"].idxmin()
    return float(sel.loc[i, "close"]), sel.loc[i, "ts"]


def mark_1500(bars: pd.DataFrame, day: date) -> float | None:
    """The 15:00 mark: close of the 14:59 bar, else the last bar starting 14:00-14:58."""
    sel = bars.loc[
        (bars["ts"] >= ny_ts(day, 14)) & (bars["ts"] < ny_ts(day, 15)) & (bars["volume"] > 0)
    ]
    if sel.empty:
        return None
    return float(sel.loc[sel["ts"].idxmax(), "close"])


# ---------------------------------------------------------------------------------------------
# Event bookkeeping and statistics
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class Events:
    """Per-event results of one variant: trade date, side, gross, net and stress (bp per 3k)."""

    rows: list[dict[str, Any]] = field(default_factory=list)
    daily: dict[date, float] = field(default_factory=dict)  # cash MTM ledger (net)
    skipped: dict[str, int] = field(default_factory=dict)

    def skip(self, why: str) -> None:
        """Count one event not traded."""
        self.skipped[why] = self.skipped.get(why, 0) + 1

    def frame(self) -> pd.DataFrame:
        """Events as a frame (empty frame with the columns when none)."""
        cols = ["day", "side", "gross", "cost", "net", "stress_net"]
        if not self.rows:
            return pd.DataFrame(columns=cols)
        return pd.DataFrame(self.rows)


def window_of(day: date, windows: Mapping[str, tuple[date, date]]) -> str | None:
    """Sample name of ``day``, None outside every window."""
    for name, (a, b) in windows.items():
        if a <= day <= b:
            return name
    return None


def _top5_share(net: np.ndarray) -> float:
    tot = float(net.sum())
    if len(net) == 0 or tot == 0:
        return math.nan
    return float(np.sort(net)[::-1][:5].sum()) / tot


def summarize(
    ev: pd.DataFrame,
    ledger_days: Sequence[date],
    daily_override: Mapping[date, float] | None = None,
) -> dict[str, Any]:
    """Event-level and daily-ledger statistics of one variant in one window (ruling 8)."""
    n = len(ev)
    out: dict[str, Any] = {"events": n, "ledger_sessions": len(ledger_days)}
    if daily_override is None:
        booked = ev.groupby("day")["net"].sum() if n else pd.Series(dtype=float)
    else:
        booked = pd.Series(daily_override, dtype=float)
    daily = booked.reindex(list(ledger_days), fill_value=0.0).astype(float)
    if n and abs(float(daily.sum()) - float(ev["net"].sum())) > 1e-6:
        msg = "daily ledger does not reconcile with the events"
        raise ValueError(msg)
    out["daily"] = daily
    if n == 0:
        return out
    net = ev["net"].to_numpy(dtype=float)
    gross = ev["gross"].to_numpy(dtype=float)
    fl = floored(daily.to_numpy(dtype=float))
    out |= {
        "gross_bp_per_event": float(gross.mean()),
        "cost_bp_per_event": float(ev["cost"].mean()),
        "net_bp_per_event": float(net.mean()),
        "stress_net_bp_per_event": float(ev["stress_net"].mean()),
        "net_sd_bp": float(np.std(net, ddof=1)) if n > 1 else math.nan,
        "event_t": event_t(net),
        "gross_event_t": event_t(gross),
        "daily_mean_bp": fl["mean"],
        "daily_floored_t": fl["t"],
        "daily_nw_t_ledger": ledger.nw_t(daily.to_numpy(dtype=float)),
        "hit_rate": float((net > 0).mean()),
        "top5_share": _top5_share(net),
        "net_ex_best5_bp_per_event": float(np.sort(net)[:-5].mean()) if n > 5 else math.nan,
        "total_net_bp": float(net.sum()),
        "usd_per_event_at_3k": float(net.mean()) * USD_UNIT,
    }
    years: dict[str, Any] = {}
    for y, g in ev.groupby([d.year for d in ev["day"]]):
        years[str(y)] = {"events": len(g), "net_bp_per_event": float(g["net"].mean())}
    out["by_year"] = years
    sides: dict[str, Any] = {}
    for label, sel in (("long", ev["side"] > 0), ("short", ev["side"] < 0)):
        g = ev.loc[sel]
        sides[label] = {
            "events": len(g),
            "gross_bp_per_event": float(g["gross"].mean()) if len(g) else math.nan,
            "net_bp_per_event": float(g["net"].mean()) if len(g) else math.nan,
        }
    out["long_short"] = sides
    return out


def l0_gates(dev: Mapping[str, Any], lane: str) -> dict[str, Any]:
    """PROCESS section 1 L0 gates on development (ruling 9)."""
    n = int(dev["events"])
    if n == 0:
        return {"pass": False, "reason": "no development events"}
    ev: pd.DataFrame = dev["events_frame"]
    subs = FUT_SUBPERIODS if lane == "futures" else CASH_SUBPERIODS
    signs = {}
    for name, (a, b) in subs.items():
        g = ev.loc[[a <= d <= b for d in ev["day"]], "net"]
        signs[name] = float(g.mean()) if len(g) else math.nan
    n_pos = sum(1 for v in signs.values() if math.isfinite(v) and v > 0)
    w0, w1 = (FUT_WINDOWS if lane == "futures" else CASH_WINDOWS)["development"]
    years = ((w1 - w0).days + 1) / 365.25
    n_eff = n / years * VAL_YEARS[lane]
    mde = MDE_Z * dev["net_sd_bp"] / math.sqrt(n_eff) if n > 1 else math.nan
    rt = float(dev["cost_bp_per_event"])
    checks = {
        "floored_t_ge_2": (dev["daily_floored_t"], dev["daily_floored_t"] >= T_GATE),
        "sign_2_of_3": (n_pos, n_pos >= 2),
        "gross_ge_3x_rt": (
            dev["gross_bp_per_event"] / rt if rt > 0 else math.nan,
            dev["gross_bp_per_event"] >= GROSS_MULTIPLE * rt,
        ),
        "val_mde_le_dev_mean": (mde, mde <= dev["net_bp_per_event"]),
        "dev_events_ge_100": (n, n >= UNDERPOWERED_N),
    }
    return {
        "pass": all(bool(ok) for _, ok in checks.values()),
        "checks": {k: {"value": float(v), "pass": bool(ok)} for k, (v, ok) in checks.items()},
        "subperiod_net_bp_per_event": signs,
        "val_mde_bp": mde,
    }


def _ex_best5(daily: pd.Series) -> float:
    v = np.sort(daily.to_numpy(dtype=float))[:-5]
    return float(v.mean()) if len(v) else math.nan


def _corr(a: pd.Series, b: pd.Series, min_obs: int = CORR_MIN_OBS) -> float:
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < min_obs or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan
    return float(j["a"].corr(j["b"]))


def _active_corr(a: pd.Series, b: pd.Series) -> tuple[float, int]:
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    j = j.loc[(j["a"] != 0) & (j["b"] != 0)]
    if len(j) < 10 or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan, len(j)
    return float(j["a"].corr(j["b"])), len(j)


def admission(
    res: Mapping[str, Mapping[str, Any]], eom_mtm: pd.Series, eom_book: pd.Series
) -> dict[str, Any]:
    """Batch-16 book admission on development and validation, plus recent net > 0 (ruling 10)."""
    dev, val, rec = res["development"], res["validation"], res["recent"]
    dn, vn = dev["daily"], val["daily"]
    pooled = pd.concat([dn, vn])
    dev_share, _ = ledger.year_share(dn)
    val_share, _ = ledger.year_share(vn)
    dev_t = ledger.nw_t(dn.to_numpy(dtype=float))
    booked = pooled  # trades open and close on one day (futures); cash: daily MTM ledger
    c_mtm = _corr(pooled, eom_mtm)
    c_book = _corr(booked, eom_book) if len(eom_book) else math.nan
    finite = [c for c in (c_mtm, c_book) if math.isfinite(c)]
    corr = max(finite) if finite else math.nan
    act, act_n = _active_corr(pooled, eom_mtm)
    rmean = float(rec["daily"].mean()) if len(rec["daily"]) else math.nan
    checks = {
        "dev_mean_net_gt_0": (float(dn.mean()), float(dn.mean()) > 0),
        "val_mean_net_gt_0": (float(vn.mean()), float(vn.mean()) > 0),
        "dev_nw_t_ge_1": (dev_t, dev_t >= ADMIT_T),
        "dev_ex_best5_gt_0": (_ex_best5(dn), _ex_best5(dn) > 0),
        "val_ex_best5_gt_0": (_ex_best5(vn), _ex_best5(vn) > 0),
        "dev_year_share_le_40pct": (dev_share, dev_share <= ADMIT_DEV_SHARE),
        "val_year_share_le_60pct": (val_share, val_share <= ADMIT_VAL_SHARE),
        "corr_eom1_lt_0.3": (corr, corr < ADMIT_CORR),
    }
    book = all(bool(ok) for _, ok in checks.values())
    return {
        "book_candidate_dev_val": book,
        "recent_net_gt_0": bool(math.isfinite(rmean) and rmean > 0),
        "book_candidate": bool(book and math.isfinite(rmean) and rmean > 0),
        "checks": {k: {"value": float(v), "pass": bool(ok)} for k, (v, ok) in checks.items()},
        "corr_eom1_mtm": c_mtm,
        "corr_eom1_booked": c_book,
        "corr_eom1_mtm_joint_active": act,
        "joint_active_days": act_n,
        "corr_eom1_mtm_by_window": {
            k: _corr(res[k]["daily"], eom_mtm, min_obs=100)
            for k in ("development", "validation", "recent")
        },
    }


# ---------------------------------------------------------------------------------------------
# EXLIQ-1
# ---------------------------------------------------------------------------------------------


def read_ozn_series() -> pd.DataFrame:
    """Standard OZN option instruments with expiry date, strike, side and underlying (ruling 11)."""
    parts = []
    for y in range(2010, SEAL.year):
        base = DATA_DIR / "norm" / "v1" / "definition" / "root=OZN" / f"year={y}"
        t = ds.dataset(base, format="parquet").to_table(
            filter=ds.field("instrument_class").isin(["C", "P"])
            & (ds.field("session_date") < SEAL),
            columns=[
                "ts_recv",
                "instrument_id",
                "raw_symbol",
                "instrument_class",
                "expiration",
                "underlying_id",
                "strike_price",
                "session_date",
            ],
        )
        parts.append(t.to_pandas())
    d = pd.concat(parts, ignore_index=True)
    guard(d["session_date"], "definition OZN")
    d = d.assign(
        expiry=pd.DatetimeIndex(d["expiration"]).tz_convert(NY).date,
        prefix=d["raw_symbol"].astype(str).str.split(" ").str[0],
    )
    d = d.loc[[e < SEAL for e in d["expiry"]]]
    d = d.sort_values("ts_recv", kind="stable").drop_duplicates(
        ["instrument_id", "raw_symbol", "expiry"], keep="last"
    )
    return d.rename(columns={"instrument_class": "cp", "strike_price": "strike"})[
        ["instrument_id", "raw_symbol", "cp", "strike", "expiry", "prefix", "underlying_id"]
    ].reset_index(drop=True)


def read_ozn_oi(days: Sequence[date]) -> pd.DataFrame:
    """Last OI record per instrument published before 15:00 New York on each day (ruling 12)."""
    parts = []
    for y in _years_of(days):
        base = DATA_DIR / "norm" / "v1" / "statistics" / "root=OZN" / f"year={y}"
        flt = (
            (ds.field("stat_type") == 9)
            & ds.field("session_date").isin([d for d in days if d.year == y])
            & (ds.field("update_action") == 1)
        )
        t = ds.dataset(base, format="parquet").to_table(
            filter=flt, columns=["ts_recv", "instrument_id", "quantity", "symbol", "session_date"]
        )
        parts.append(t.to_pandas())
    s = pd.concat(parts, ignore_index=True)
    guard(s["session_date"], "statistics OZN")
    cut = pd.DatetimeIndex([ny_ts(d, 15) for d in s["session_date"]])
    s = s.loc[pd.DatetimeIndex(s["ts_recv"]) < cut]
    s = s.sort_values("ts_recv", kind="stable").drop_duplicates(
        ["instrument_id", "session_date"], keep="last"
    )
    return s.rename(columns={"quantity": "oi", "session_date": "expiry"})[
        ["instrument_id", "symbol", "expiry", "oi"]
    ]


def s1_day(expiry: date, sessions: Sequence[date]) -> date | None:
    """First session after the expiry week's Friday (ruling 16)."""
    friday = expiry + timedelta(days=(FRIDAY - expiry.weekday()) % 7)
    later = [d for d in sessions if d > friday]
    return min(later) if later else None


def run_exliq(
    costs: Costs, zn_sessions: Sequence[date], early_rule: frozenset[date]
) -> dict[str, Any]:
    """EXLIQ-1 H1, S1 and S2 events per window (rulings 11-18)."""
    series = read_ozn_series()
    expiries = sorted({e for e in series["expiry"] if date(2010, 6, 1) <= e <= date(2024, 12, 31)})
    oi = read_ozn_oi(expiries)
    opt = series.merge(oi, on=["instrument_id", "expiry"], how="inner")
    bad_sym = (opt["symbol"].astype(str) != opt["raw_symbol"].astype(str)).sum()
    under = (
        series.loc[series["expiry"].isin(expiries)]
        .groupby("expiry")["underlying_id"]
        .agg(lambda s: int(s.mode().iloc[0]))
    )
    s1_days = {e: s1_day(e, zn_sessions) for e in expiries}
    bar_days = sorted(set(expiries) | {d for d in s1_days.values() if d is not None})
    bars = read_bars("ohlcv-1s", "ZN", bar_days, under.to_numpy())
    rolls = read_rolls("ZN").set_index("session_date")["front_id"]
    ticks = read_future_ticks(
        "ZN",
        pd.DataFrame({"iid": [int(under[e]) for e in expiries], "day": expiries}),
    )
    fomc = fomc_days()
    rows = []
    for e in expiries:
        uid = int(under[e])
        b = bars.loc[(bars["instrument_id"] == uid) & (bars["session_date"] == e)]
        proxy = vwap_proxy(b, ny_ts(e, 14, 59, 30), ny_ts(e, 15))
        tick = ticks.get((uid, e), math.nan)
        o = opt.loc[opt["expiry"] == e]
        d_val = (
            itm_exposure(o, proxy, tick)
            if proxy is not None and len(o) and math.isfinite(tick)
            else math.nan
        )
        rows.append(
            {
                "expiry": e,
                "uid": uid,
                "D": d_val,
                "n_opt_oi": len(o),
                "tick": tick,
                "front": int(rolls[e]) == uid if e in rolls.index else False,
                "early": e in early_rule or bars_early(b, e),
                "bars_early": bars_early(b, e),
                "fomc": e in fomc,
            }
        )
    ex = pd.DataFrame(rows).set_index("expiry")
    defined = ex["D"].dropna()
    med = previous_median(defined, EXLIQ_MEDIAN_N)
    ex = ex.assign(median_prev=med.reindex(ex.index))
    variants = {k: Events() for k in ("H1", "S1", "S2", "H1x")}
    for e, r in ex.iterrows():
        if window_of(e, FUT_WINDOWS) is None:
            continue
        if not math.isfinite(r["D"]) or not math.isfinite(r["median_prev"]):  # every variant
            for v in variants.values():
                v.skip("D or median undefined")
            continue
        if r["D"] == 0 or r["median_prev"] <= 0:
            for v in variants.values():
                v.skip("D zero")
            continue
        side = -1 if r["D"] > 0 else 1
        uid = int(r["uid"])
        h1_ok = abs(r["D"]) >= r["median_prev"]
        w = float(np.clip(abs(r["D"]) / r["median_prev"], 0.0, 2.0))
        # expiry-day trade (H1 and S2)
        b = bars.loc[(bars["instrument_id"] == uid) & (bars["session_date"] == e)]
        b = b.loc[pd.DatetimeIndex(b["ts"]).tz_convert(NY).date == e]
        excluded = bool(r["early"] or r["fomc"])
        excluded_x = bool(r["bars_early"] or r["fomc"])
        p0 = last_trade_before(b, ny_ts(e, 15, 1), ny_ts(e, 15))
        p1 = last_trade_before(b, ny_ts(e, 16, 55), ny_ts(e, 15, 1))
        for key, size in (("H1", 1.0), ("S2", w), ("H1x", 1.0)):
            if key in {"H1", "H1x"} and not h1_ok:
                variants[key].skip("|D| below median")
                continue
            if excluded if key != "H1x" else excluded_x:
                variants[key].skip("excluded session")
                continue
            if p0 is None or p1 is None:
                variants[key].skip("no fill")
                continue
            g = size * side * move_bp(p0, p1, DURATION["ZN"])
            c = 2 * costs.order_bp_per_unit("ZN", DECISION_K * size)
            st = 2 * size * tick_stress_bp(p0, float(r["tick"]), DURATION["ZN"])
            variants[key].rows.append(
                {
                    "day": e,
                    "side": side,
                    "gross": g,
                    "cost": c,
                    "net": g - c,
                    "stress_net": g - st,
                    "front": bool(r["front"]),
                    "size": size,
                }
            )
        # S1: the next week's first session, 07:00-10:00
        m = s1_days[e]
        if not h1_ok:
            variants["S1"].skip("|D| below median")
            continue
        if m is None or window_of(m, FUT_WINDOWS) is None:
            variants["S1"].skip("no S1 session")
            continue
        bm = bars.loc[(bars["instrument_id"] == uid) & (bars["session_date"] == m)]
        if m in fomc or m in early_rule or bars_early(bm, m):
            variants["S1"].skip("excluded session")
            continue
        q0 = last_trade_before(bm, ny_ts(m, 7), ny_ts(m, 0))
        q1 = last_trade_before(bm, ny_ts(m, 10), ny_ts(m, 7))
        if q0 is None or q1 is None:
            variants["S1"].skip("no fill")
            continue
        g = side * move_bp(q0, q1, DURATION["ZN"])
        c = 2 * costs.order_bp_per_unit("ZN", DECISION_K)
        tk = ticks.get((uid, e), float(r["tick"]))
        variants["S1"].rows.append(
            {
                "day": m,
                "side": side,
                "gross": g,
                "cost": c,
                "net": g - c,
                "stress_net": g - 2 * tick_stress_bp(q0, tk, DURATION["ZN"]),
                "front": bool(r["front"]),
                "size": 1.0,
            }
        )
    info = {
        "expiries_2010_06_to_2024": len(expiries),
        "expiries_with_D": int(ex["D"].notna().sum()),
        "option_symbol_mismatches": int(bad_sym),
        "expiry_weekdays": {
            str(k): int(v)
            for k, v in pd.Series([e.weekday() for e in expiries]).value_counts().items()
        },
        "underlying_not_volume_front": int((~ex["front"]).sum()),
        "early_close_expiries": int(ex["early"].sum()),
        "fomc_expiries": int(ex["fomc"].sum()),
    }
    return {"variants": variants, "info": info}


# ---------------------------------------------------------------------------------------------
# MARGIN-1
# ---------------------------------------------------------------------------------------------


def margin_root(
    rd: RootDays,
    costs: Costs,
    *,
    early_rule: frozenset[date],
    fomc: frozenset[date],
    bls: frozenset[date],
    follow: bool,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """One root's MARGIN-1 trades (H1: fade with falling OI; S1: follow with rising OI)."""
    f = rd.frame
    days = list(f.index)
    windows = roll_windows(rd.root, days)
    skipped: dict[str, int] = {}

    def skip(why: str) -> None:
        skipped[why] = skipped.get(why, 0) + 1

    cands = []
    for i, d in enumerate(days[:-1]):
        r = f.loc[d]
        if not (math.isfinite(r["z"]) and abs(r["z"]) >= MARGIN_Z and math.isfinite(r["d_oi"])):
            continue
        if (r["d_oi"] < 0) == follow or r["d_oi"] == 0:
            continue
        nxt = days[i + 1]
        if window_of(nxt, FUT_WINDOWS) is None:
            continue
        if int(f.loc[nxt, "front"]) != int(r["front"]):
            skip("front changes")
            continue
        if in_windows(d, windows) or in_windows(nxt, windows):
            skip("roll window")
            continue
        if d in fomc or nxt in fomc:
            skip("FOMC")
            continue
        if d in bls:
            skip("BLS on d")
            continue
        if nxt in early_rule:
            skip("early close d+1")
            continue
        if pd.isna(r["oi_at"]):
            skip("no OI time")
            continue
        cands.append((d, nxt, int(r["front"]), float(r["x_bp"]), pd.Timestamp(r["oi_at"])))
    bars = read_bars("ohlcv-1m", rd.root, [c[1] for c in cands], {c[2] for c in cands})
    ticks = read_future_ticks(
        rd.root, pd.DataFrame({"iid": [c[2] for c in cands], "day": [c[1] for c in cands]})
    )
    rows = []
    for d, nxt, fid, x_bp, oi_at in cands:
        b = bars.loc[(bars["instrument_id"] == fid) & (bars["session_date"] == nxt)]
        b = b.loc[pd.DatetimeIndex(b["ts"]).tz_convert(NY).date == nxt]
        if bars_early(b, nxt):
            skip("early close d+1 (bars)")
            continue
        t_in = max(oi_at, ny_ts(nxt, 10))
        fill = first_minute_fill(b, t_in, ny_ts(nxt, 14, 59))
        p1 = mark_1500(b, nxt)
        if fill is None or p1 is None:
            skip("no fill")
            continue
        p0, t0 = fill
        if t0 < oi_at:
            msg = "entry precedes the OI publication"
            raise AssertionError(msg)
        price_up = x_bp < 0  # yield fell = price rose
        side = (1 if price_up else -1) * (1 if follow else -1)
        g = side * move_bp(p0, p1, DURATION[rd.root])
        c = 2 * costs.order_bp_per_unit(rd.root, DECISION_K)
        tk = ticks.get((fid, nxt), math.nan)
        st = 2 * tick_stress_bp(p0, tk, DURATION[rd.root]) if math.isfinite(tk) else math.nan
        rows.append(
            {
                "day": nxt,
                "signal_day": d,
                "side": side,
                "gross": g,
                "cost": c,
                "net": g - c,
                "stress_net": g - st,
                "entry_after_oi_s": (t0 - oi_at).total_seconds(),
                "entry_minute_ny": t0.tz_convert(NY).strftime("%H:%M"),
                "root": rd.root,
            }
        )
    return pd.DataFrame(rows), skipped


def run_margin(
    costs: Costs, roots: Mapping[str, RootDays], early_rule: frozenset[date]
) -> dict[str, Any]:
    """MARGIN-1 H1, S1 (ZN) and S2 (five roots pooled per date) (rulings 28-33)."""
    fomc, bls = fomc_days(), bls_days()
    kw = {"early_rule": early_rule, "fomc": fomc, "bls": bls}
    h1, sk_h1 = margin_root(roots["ZN"], costs, follow=False, **kw)
    s1, sk_s1 = margin_root(roots["ZN"], costs, follow=True, **kw)
    per_root = {}
    skipped_s2: dict[str, dict[str, int]] = {}
    for r in ("ZT", "ZF", "ZN", "ZB", "UB"):
        if r == "ZN":
            per_root[r] = h1
            skipped_s2[r] = sk_h1
        else:
            per_root[r], skipped_s2[r] = margin_root(roots[r], costs, follow=False, **kw)
    allr = pd.concat([v for v in per_root.values() if len(v)], ignore_index=True)
    pooled = (
        allr.groupby("day")
        .agg(
            gross=("gross", "mean"),
            cost=("cost", "mean"),
            net=("net", "mean"),
            stress_net=("stress_net", "mean"),
            side=("side", "mean"),
            n_roots=("root", "size"),
        )
        .reset_index()
    )
    out: dict[str, Events] = {}
    for k, frame, sk in (("H1", h1, sk_h1), ("S1", s1, sk_s1), ("S2", pooled, {})):
        e = Events(skipped=dict(sk))
        e.rows = frame.to_dict("records") if len(frame) else []
        out[k] = e
    info = {
        "H1_entry_after_oi_s_min": float(h1["entry_after_oi_s"].min()) if len(h1) else math.nan,
        "H1_entry_minutes_after_10": int((h1["entry_minute_ny"] > "10:00").sum()) if len(h1) else 0,
        "S2_events_by_root": {r: len(v) for r, v in per_root.items()},
        "S2_skipped_by_root": skipped_s2,
        "S2_roots_per_event_mean": float(pooled["n_roots"].mean()) if len(pooled) else math.nan,
        "S2_net_bp_per_trade_by_root_all_windows": {
            r: float(v["net"].mean()) if len(v) else math.nan for r, v in per_root.items()
        },
    }
    return {"variants": out, "info": info}


# ---------------------------------------------------------------------------------------------
# BILLREOP-1
# ---------------------------------------------------------------------------------------------


def read_auctions() -> pd.DataFrame:
    """Bill auctions known by the end of 2024 (sealed)."""
    t = ds.dataset(
        DATA_DIR / "cash" / "securities" / "auctions.parquet", format="parquet"
    ).to_table(
        filter=(ds.field("auction_date") < pd.Timestamp(SEAL))
        & (ds.field("security_type") == "bill"),
        columns=[
            "cusip",
            "auction_date",
            "security_term",
            "reopening",
            "cash_management_bill",
            "issue_date",
            "maturity",
            "offering_amt_usd",
        ],
    )
    a = t.to_pandas()
    for c in ("auction_date", "issue_date", "maturity"):
        a[c] = pd.DatetimeIndex(a[c]).date
    guard(a["auction_date"], "auctions")
    return a


def bill_partner(maturity: date, universe: pd.DataFrame) -> str | None:
    """Regular bill maturing 7 days later, else 5-9 days nearest 7, ties earlier (ruling 20)."""
    gap = np.array([(m - maturity).days for m in universe["maturity"]])
    ok = (gap >= 5) & (gap <= 9)
    if not ok.any():
        return None
    cand = universe.loc[ok].assign(dist=np.abs(gap[ok] - 7), gap=gap[ok])
    cand = cand.sort_values(["dist", "gap", "cusip"], kind="stable")
    return str(cand.iloc[0]["cusip"])


@dataclass(frozen=True, slots=True, kw_only=True)
class CashMarket:
    """FedInvest bill marks of one cash window on its own survey calendar."""

    sessions: tuple[date, ...]
    settle: Mapping[date, date]
    eod: pd.DataFrame  # index date, columns CUSIP
    usable: pd.DataFrame  # bool, same shape
    maturity: Mapping[str, date]
    gc: pd.Series  # financing fraction of the interval ending at each session
    early: frozenset[date]


def cash_market(sample: str, cusips: Iterable[str]) -> CashMarket:
    """Read one window's bill marks, settlement calendar and GC financing (rulings 21-23)."""
    px = read_cash_prices(sample=sample)
    guard(pd.DatetimeIndex(px["date"]).date, f"fedinvest {sample}")
    px = px.loc[px["security_type"] == "bill"].assign(
        date=lambda f: pd.DatetimeIndex(f["date"]).date
    )
    sessions = tuple(sorted(set(px["date"])))
    holidays = settlement_holidays(sessions, sample=sample)
    settles = settle_days(sessions, holidays)
    settle = dict(zip(sessions, settles.date, strict=True))
    want = set(cusips)
    sub = px.loc[px["cusip"].isin(want)].copy()
    sub = sub.assign(maturity=pd.DatetimeIndex(sub["maturity"]).date)
    n_eod = np.array(
        [(m - settle[d]).days for m, d in zip(sub["maturity"], sub["date"], strict=True)]
    )
    n_buy = np.array([(m - d).days for m, d in zip(sub["maturity"], sub["date"], strict=True)])
    with np.errstate(divide="ignore", invalid="ignore"):
        y_eod = bill_mmy(sub["eod_px"].to_numpy(dtype=float), n_eod)
        y_buy = bill_mmy(sub["buy_px"].to_numpy(dtype=float), n_buy)
    ok = np.isfinite(y_eod) & np.isfinite(y_buy) & (np.abs(y_eod - y_buy) * 100 <= BILL_SPIKE_BP)
    ok &= n_eod > 0
    sub = sub.assign(usable=ok)
    eod = sub.pivot_table(index="date", columns="cusip", values="eod_px", aggfunc="first")
    usable = sub.pivot_table(index="date", columns="cusip", values="usable", aggfunc="first")
    eod = eod.reindex(list(sessions))
    usable = usable.reindex(list(sessions)).fillna(value=False).astype(bool)
    rates = read_rates(sample=sample)
    fin = financing_fractions(rates, sessions, [settle[d] for d in sessions])
    mats = dict(zip(sub["cusip"], sub["maturity"], strict=False))
    return CashMarket(
        sessions=sessions,
        settle=settle,
        eod=eod,
        usable=usable,
        maturity=mats,
        gc=fin.fractions["gc_fraction"],
        early=frozenset(EARLY_CLOSES),
    )


def bill_trade(
    mk: CashMarket,
    costs: Costs,
    long_c: str,
    short_c: str,
    i_in: int,
    i_exit: int,
    size: float,
    ev: Events,
    day_label: date,
) -> None:
    """Simulate one DV01-matched bill pair with daily MTM, carry and desk costs (rulings 21-24)."""
    s = mk.sessions
    if long_c not in mk.eod.columns or short_c not in mk.eod.columns:
        ev.skip("no prices")
        return
    if not (mk.usable.loc[s[i_in], long_c] and mk.usable.loc[s[i_in], short_c]):
        ev.skip("entry mark unusable")
        return
    j = None
    for k in range(i_exit, min(i_exit + BILL_EXIT_STEPS, len(s) - 1) + 1):
        if s[k] in mk.early:
            continue
        if mk.usable.loc[s[k], long_c] and mk.usable.loc[s[k], short_c]:
            j = k
            break
    forced = j is None
    if j is None:
        j = min(i_exit + BILL_EXIT_STEPS, len(s) - 1)
    legs = {}
    for name, c, sign in (("long", long_c, 1.0), ("short", short_c, -1.0)):
        p_in = float(mk.eod.loc[s[i_in], c])
        n_in = (mk.maturity[c] - mk.settle[s[i_in]]).days
        face = USD_UNIT * size * 100.0 / bill_dv01(p_in, n_in)
        marks = []
        last = p_in
        for k in range(i_in, j + 1):
            v = mk.eod.loc[s[k], c]
            if (k == j and math.isfinite(v)) or mk.usable.loc[s[k], c]:
                last = float(v)
            marks.append(last)
        n_out = (mk.maturity[c] - mk.settle[s[j]]).days
        k_out = face / 100.0 * bill_dv01(marks[-1], max(n_out, 1)) / 1_000.0
        legs[name] = {"sign": sign, "face": face, "p_in": p_in, "marks": marks, "k_out": k_out}
    daily = np.zeros(j - i_in + 1)
    leg_gross = {}
    for name, lg in legs.items():
        m = np.asarray(lg["marks"])
        dv = lg["sign"] * lg["face"] / 100.0 * np.diff(m)
        carry = -lg["sign"] * lg["face"] / 100.0 * lg["p_in"] * mk.gc.loc[list(s[i_in + 1 : j + 1])]
        usd = dv + carry.to_numpy(dtype=float)
        daily[1:] += usd / USD_UNIT
        leg_gross[name] = float(usd.sum()) / USD_UNIT
    gross = float(daily.sum())
    c_in = 2 * costs.order_bp_per_unit("UST2YR", DECISION_K * size)
    c_out = sum(costs.order_bp_per_unit("UST2YR", lg["k_out"]) for lg in legs.values())
    daily[0] -= c_in
    daily[-1] -= c_out
    for off, v in enumerate(daily):
        ev.daily[s[i_in + off]] = ev.daily.get(s[i_in + off], 0.0) + float(v)
    cost = c_in + c_out
    ev.rows.append(
        {
            "day": day_label,
            "side": 1,
            "gross": gross,
            "cost": cost,
            "net": gross - cost,
            "stress_net": gross - 2 * cost,
            "gross_long_leg": leg_gross["long"],
            "gross_short_leg": leg_gross["short"],
            "forced_exit": forced,
            "held_sessions": j - i_in,
            "size": size,
        }
    )


def run_billreop(costs: Costs) -> dict[str, Any]:
    """BILLREOP-1 H1, S1 and S2 per cash window (rulings 19-27)."""
    a = read_auctions()
    first = a.sort_values("auction_date", kind="stable").drop_duplicates("cusip", keep="first")
    regular = first.loc[~first["cash_management_bill"].astype(bool), ["cusip", "maturity"]]
    t13 = a.loc[(a["security_term"] == "13-Week") & ~a["cash_management_bill"].astype(bool)]
    t13 = t13.sort_values("auction_date", kind="stable").reset_index(drop=True)
    change = t13["offering_amt_usd"].astype(float).diff()
    scale = previous_median(change, BILL_MEDIAN_N, BILL_MEDIAN_MIN)
    # amendment A1 (S2a): the registered scale is zero in every week (most weeks repeat the size)
    nonzero = change.where(change != 0)
    scale_nz = nonzero.abs().shift(1).rolling(BILL_MEDIAN_N, min_periods=1).median()
    n_nz = nonzero.notna().astype(float).shift(1).rolling(BILL_MEDIAN_N, min_periods=1).sum()
    scale_nz = scale_nz.where(n_nz >= BILL_NZ_MIN)
    t13 = t13.assign(change=change, scale=scale, scale_nz=scale_nz)
    events = t13.loc[t13["reopening"].astype(bool)].copy()
    events = events.assign(
        partner=[
            bill_partner(m, regular.loc[regular["cusip"] != c])
            for c, m in zip(events["cusip"], events["maturity"], strict=True)
        ]
    )
    out: dict[str, dict[str, Events]] = {}
    info: dict[str, Any] = {}
    fomc = fomc_days()
    mats = dict(zip(regular["cusip"], regular["maturity"], strict=True))
    for sample, (w0, w1) in CASH_WINDOWS.items():
        ew = events.loc[[w0 <= d <= w1 for d in events["auction_date"]]]
        need = set(ew["cusip"]) | {p for p in ew["partner"] if p}
        mk = cash_market(sample, need)
        idx = {d: i for i, d in enumerate(mk.sessions)}
        res = {k: Events() for k in ("H1", "S1", "S2", "S2a")}
        orig = {"26-Week": 0, "52-Week": 0, "other": 0}
        for r in ew.itertuples(index=False):
            if r.partner is None:
                for v in res.values():
                    v.skip("no partner")
                continue
            if r.auction_date not in idx:
                for v in res.values():
                    v.skip("auction date not a FedInvest session")
                continue
            later = [i for d, i in idx.items() if d > r.issue_date]
            if not later:
                for v in res.values():
                    v.skip("exit beyond window")
                continue
            i_exit = min(later)
            if i_exit + BILL_EXIT_STEPS + 1 > len(mk.sessions) - 1:
                for v in res.values():
                    v.skip("exit beyond window")
                continue
            i_in = idx[r.auction_date]
            if mk.sessions[i_in] in mk.early:
                res["H1"].skip("early close entry")
                res["S2"].skip("early close entry")
            else:
                bill_trade(
                    mk, costs, r.cusip, r.partner, i_in, i_exit, 1.0, res["H1"], r.auction_date
                )
                w = (
                    float(np.clip(r.change / r.scale, -2.0, 2.0))
                    if math.isfinite(r.scale) and r.scale > 0 and math.isfinite(r.change)
                    else math.nan
                )
                if math.isfinite(w) and w > 0:
                    bill_trade(
                        mk, costs, r.cusip, r.partner, i_in, i_exit, w, res["S2"], r.auction_date
                    )
                else:
                    res["S2"].skip("w <= 0 or undefined")
                wa = (
                    float(np.clip(r.change / r.scale_nz, -2.0, 2.0))
                    if math.isfinite(r.scale_nz) and r.scale_nz > 0 and math.isfinite(r.change)
                    else math.nan
                )
                if math.isfinite(wa) and wa > 0:
                    bill_trade(
                        mk, costs, r.cusip, r.partner, i_in, i_exit, wa, res["S2a"], r.auction_date
                    )
                else:
                    res["S2a"].skip("w <= 0 or undefined")
            if i_in == 0 or mk.sessions[i_in - 1] in mk.early:
                res["S1"].skip("no previous session or early close")
            else:
                bill_trade(
                    mk,
                    costs,
                    r.cusip,
                    r.partner,
                    i_in - 1,
                    i_exit,
                    1.0,
                    res["S1"],
                    mk.sessions[i_in - 1],
                )
            if res["H1"].rows and res["H1"].rows[-1]["day"] == r.auction_date:
                m_p = mats[r.partner]
                res["H1"].rows[-1]["fomc_between"] = any(r.maturity < d <= m_p for d in fomc)
                o = first.loc[first["cusip"] == r.cusip, "security_term"]
                key = str(o.iloc[0]) if len(o) else "other"
                orig[key if key in orig else "other"] += 1
        out[sample] = res
        info[sample] = {
            "auction_events": len(ew),
            "reopened_original_term_traded_H1": orig,
            "sessions": len(mk.sessions),
            "forced_exits_H1": sum(1 for x in res["H1"].rows if x["forced_exit"]),
            "H1_by_fomc_between_maturities": {
                str(flag): {
                    "events": len(g),
                    "net_bp_per_event": float(np.mean([x["net"] for x in g])) if g else math.nan,
                }
                for flag in (True, False)
                for g in [[x for x in res["H1"].rows if x["fomc_between"] is flag]]
            },
            "H1_long_leg_gross_bp": float(np.mean([x["gross_long_leg"] for x in res["H1"].rows])),
            "H1_short_leg_gross_bp": float(np.mean([x["gross_short_leg"] for x in res["H1"].rows])),
        }
    return {"variants": out, "info": info}


# ---------------------------------------------------------------------------------------------
# Assembly
# ---------------------------------------------------------------------------------------------


def _jsonable(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_jsonable(v) for v in o]
    if isinstance(o, bool | np.bool_):
        return bool(o)
    if isinstance(o, int | np.integer):
        return int(o)
    if isinstance(o, float | np.floating):
        x = float(o)
        return round(x, 6) if math.isfinite(x) else None
    if isinstance(o, date):
        return o.isoformat()
    return o


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted((p, k) for k, p in pvals.items() if math.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def card_results(
    card: str,
    lane: str,
    per_window: Mapping[str, Mapping[str, Events]],
    calendars: Mapping[str, Sequence[date]],
    eom_mtm: pd.Series,
    eom_book: pd.Series,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Statistics, gates and trial rows of one card (H1 and secondaries)."""
    out: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    pv: dict[str, float] = {}
    for var in per_window["development"]:
        res: dict[str, Any] = {}
        for sample in ("development", "validation", "recent"):
            ev = per_window[sample][var]
            fr = ev.frame()
            override = ev.daily if lane == "cash" else None
            s = summarize(fr, calendars[sample], override)
            s["events_frame"] = fr
            s["skipped"] = dict(ev.skipped)
            if lane == "futures" and "front" in fr.columns:
                s["underlying_not_front"] = int((~fr["front"].astype(bool)).sum())
            res[sample] = s
        gates = l0_gates(res["development"], lane)
        adm = admission(res, eom_mtm, eom_book)
        dt = res["development"].get("daily_floored_t", math.nan)
        if var in {"H1", "S1", "S2"}:
            pv[var] = 2 * (1 - NormalDist().cdf(abs(dt))) if math.isfinite(dt) else math.nan
        cid = f"{card}/{var}/b32"
        for sample, s in res.items():
            for metric, unit in (
                ("events", "count"),
                ("gross_bp_per_event", "bp"),
                ("net_bp_per_event", "bp"),
                ("stress_net_bp_per_event", "bp"),
                ("event_t", "t"),
                ("daily_floored_t", "t"),
                ("daily_mean_bp", "bp"),
                ("top5_share", "share"),
            ):
                v = s.get(metric)
                if v is None or not math.isfinite(float(v)):
                    continue
                rows.append(_trial(cid, sample, metric, float(v), unit, int(s["events"])))
            rows.append(
                _trial(
                    cid,
                    sample,
                    "recent_net_gt_0" if sample == "recent" else "mean_net_gt_0",
                    float(s.get("net_bp_per_event", -1.0) > 0) if s["events"] else 0.0,
                    "pass",
                    int(s["events"]),
                )
            )
        nd = int(res["development"]["events"])
        rows.append(_trial(cid, "development", "l0_pass", float(gates["pass"]), "pass", nd))
        rows.append(
            _trial(
                cid,
                "validation",
                "book_candidate",
                float(adm["book_candidate"]),
                "pass",
                int(res["validation"]["events"]),
            )
        )
        for s in res.values():
            s.pop("events_frame")
            s.pop("daily")
        out[var] = {"windows": res, "l0": gates, "admission": adm}
    out["holm_dev_floored_t"] = holm(pv)
    return out, rows


CODE_HASH: Final = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def _trial(cid: str, sample: str, metric: str, value: float, unit: str, n: int) -> dict[str, Any]:
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": round(value, 6),
        "unit": unit,
        "n_obs": n,
        "cost_id": COST_ID,
        "code": CODE_HASH,
        "status": "ok",
        "note": "L0 batch 32 screen B (Claude); rulings in L0/claude/b32b/REPORT.md",
    }


def main() -> int:
    """Run the three cards and write results.json and trials.jsonl."""
    costs = load_costs()
    early_rule = sifma_early_closes(range(2009, 2025))
    roots = {r: settlement_days(r, early_rule) for r in ("ZT", "ZF", "ZN", "ZB", "UB")}
    zn_days = list(roots["ZN"].frame.index)
    fut_cal = {k: [d for d in zn_days if a <= d <= b] for k, (a, b) in FUT_WINDOWS.items()}
    eom_mtm = pd.concat([eom1_mtm(k) for k in FUT_WINDOWS])
    eom_book = pd.concat([eom1_booked(k) for k in FUT_WINDOWS])
    eom_mtm = eom_mtm.loc[[d < SEAL for d in eom_mtm.index]]
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": CODE_HASH,
        "early_close_rule_matches_cashrv_2018_2024": sorted(d for d in early_rule if d.year >= 2018)
        == sorted(EARLY_CLOSES),
    }
    trials: list[dict[str, Any]] = []

    # EXLIQ-1
    ex = run_exliq(costs, zn_days, early_rule)
    names = tuple(ex["variants"])
    per_w = {s: {k: Events() for k in names} for s in FUT_WINDOWS}
    for k, ev in ex["variants"].items():
        for row in ev.rows:
            w = window_of(row["day"], FUT_WINDOWS)
            if w is not None:
                per_w[w][k].rows.append(row)
        for s in FUT_WINDOWS:
            per_w[s][k].skipped = dict(ev.skipped) if s == "development" else {}
    res, rows = card_results("EXLIQ-1", "futures", per_w, fut_cal, eom_mtm, eom_book)
    res["info"] = ex["info"]
    res["note_skipped"] = "skip counts are over all windows and stored under development"
    results["EXLIQ-1"] = res
    trials += rows

    # MARGIN-1
    mg = run_margin(costs, roots, early_rule)
    names = tuple(mg["variants"])
    per_w = {s: {k: Events() for k in names} for s in FUT_WINDOWS}
    for k, ev in mg["variants"].items():
        for row in ev.rows:
            w = window_of(row["day"], FUT_WINDOWS)
            if w is not None:
                per_w[w][k].rows.append(row)
        per_w["development"][k].skipped = dict(ev.skipped)
    res, rows = card_results("MARGIN-1", "futures", per_w, fut_cal, eom_mtm, eom_book)
    res["info"] = mg["info"]
    res["note_skipped"] = "skip counts are over all windows and stored under development"
    zn = roots["ZN"].frame
    res["info"]["zn_dev_days_abs_z_ge_1_5"] = int(
        (
            (zn["z"].abs() >= MARGIN_Z)
            & np.array(
                [
                    FUT_WINDOWS["development"][0] <= d <= FUT_WINDOWS["development"][1]
                    for d in zn.index
                ]
            )
        ).sum()
    )
    results["MARGIN-1"] = res
    trials += rows

    # BILLREOP-1
    bl = run_billreop(costs)
    cash_cal: dict[str, list[date]] = {}
    for s in CASH_WINDOWS:
        px_days = read_cash_prices(sample=s)["date"]
        cash_cal[s] = sorted(set(pd.DatetimeIndex(px_days).date))
    res, rows = card_results("BILLREOP-1", "cash", bl["variants"], cash_cal, eom_mtm, eom_book)
    res["info"] = bl["info"]
    results["BILLREOP-1"] = res
    trials += rows

    results["desk_cost_clamped_orders"] = costs.clamped
    results["latest_date_loaded"] = {k: v.isoformat() for k, v in sorted(LOADED.items())}
    if any(v >= SEAL for v in LOADED.values()):
        msg = "sealed data was loaded"
        raise AssertionError(msg)
    (OUT / "results.json").write_text(json.dumps(_jsonable(results), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as fh:
        for r in trials:
            fh.write(json.dumps(r) + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
