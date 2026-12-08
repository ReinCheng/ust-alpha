# ruff: noqa: PLR0911, PLR0912, PLR0915, PLR0917
"""L0 batch 32 screen A (Claude): EXLIQ-1, BILLREOP-1 and MARGIN-1.

Binding text: ``research/signals/L0/batch_2026-12-08_b32_flows.md`` (cards Rank 5, 7 and 8 of
``research/ideas/gap_scan_2026-12-08/CARDS.md``, common rules of
``batch_2026-12-08_b31_clocks.md``).
The numbered rulings are in ``REPORT.md`` and were written before any return was computed. Run
from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b32a/run_b32a.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only, no price level, no
trade ledger, no cost parameter. Nothing dated 2025-01-01 or later is read (ruling 1).
"""

import hashlib
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from pathlib import Path
from runpy import run_path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.dataset as ds

from ustalpha.cashrv import financing as cfin
from ustalpha.cashrv import windows as cwin
from ustalpha.config import CONFIG_DIR, DATA_DIR, REPO_ROOT
from ustalpha.data import cash
from ustalpha.eval import desk_cost
from ustalpha.screen.reference import eom1_mtm
from ustalpha.screen.windows import index_dates

NY: Final = ZoneInfo("America/New_York")
UTC: Final = ZoneInfo("UTC")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)
DECISION_K: Final = desk_cost.DECISION_K
DURATION: Final[dict[str, float]] = {"ZT": 1.9, "ZF": 4.5, "ZN": 6.3, "ZB": 15.0, "UB": 22.0}
POINT_USD: Final[dict[str, float]] = {
    "ZT": 2000.0,
    "ZF": 1000.0,
    "ZN": 1000.0,
    "ZB": 1000.0,
    "UB": 1000.0,
}
FEE_RT_USD: Final = 2.50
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
FUT_SUB: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
CASH_SUB: Final[dict[str, tuple[int, int]]] = {
    "2018": (2018, 2018),
    "2019": (2019, 2019),
    "2020": (2020, 2020),
}
STALE: Final = timedelta(minutes=10)
T_GATE: Final = 2.0
GROSS_MULT: Final = 3.0
UNDERPOWERED: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5
EXLIQ_HIST: Final = 12
EXLIQ_OI_DAYS: Final = 7
BILL_SPIKE_BP: Final = 10.0
BILL_HIST: Final = 52
MARGIN_Z: Final = 1.5
MARGIN_N: Final = 60
ROLL_PRE: Final = 10
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB", "UB")

type Day = date


class SealError(ValueError):
    """A read returned a row dated in the sealed holdout (2025-01-01 or later)."""


def check_seal(days: Iterable[Day], what: str) -> None:
    """Ruling 1: raise when any date read is on or after 2025-01-01."""
    last = max(days, default=None)
    if last is not None and last >= SEAL:
        msg = f"{what}: read a row dated {last} (sealed from {SEAL})"
        raise SealError(msg)


def year_dirs(root: Path) -> list[Path]:
    """Hive ``year=YYYY`` partitions before the seal year (ruling 1)."""
    out = [p for p in root.glob("year=*") if int(p.name.split("=", 1)[1]) < SEAL.year]
    return sorted(out)


def ny(ts: pd.Series) -> pd.Series:
    """New York wall clock of a tz-aware UTC series."""
    if getattr(ts.dt, "tz", None) is None:
        msg = "timestamps must be tz-aware"
        raise ValueError(msg)
    return ts.dt.tz_convert(NY)


def at_ny(day: Day, hh: int, mm: int = 0, ss: int = 0) -> pd.Timestamp:
    """UTC timestamp of a New York wall-clock time on ``day``."""
    return pd.Timestamp(datetime.combine(day, time(hh, mm, ss), tzinfo=NY)).tz_convert(UTC)


def window_of(day: Day, windows: Mapping[str, tuple[Day, Day]]) -> str | None:
    """Name of the window that holds ``day``."""
    for name, (a, b) in windows.items():
        if a <= day <= b:
            return name
    return None


# ---------------------------------------------------------------------------------------------
# Calendars (rulings 6, 7)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Excluded days of the intraday futures cards."""

    fomc: frozenset[Day]
    bls: frozenset[Day]
    early: frozenset[Day]
    eves: frozenset[Day]
    quality: frozenset[Day]

    def excluded(self, day: Day) -> str | None:
        """Ruling 6 reason for a trade session, else None."""
        if day in self.fomc:
            return "fomc"
        if day in self.early:
            return "early_close"
        if day in self.eves:
            return "closure_eve"
        if day in self.quality:
            return "data_quality"
        return None


def _prev_bday(day: Day, holidays: set[Day]) -> Day:
    d = day - timedelta(days=1)
    while d.weekday() >= 5 or d in holidays:
        d -= timedelta(days=1)
    return d


def sifma_early(years: Iterable[int], bond_holidays: Any, good_friday: Any) -> set[Day]:
    """Ruling 6 rule list of SIFMA early closes."""
    out: set[Day] = set()
    for y in years:
        hol = set(bond_holidays(y)) | set(bond_holidays(y + 1))
        out.add(_prev_bday(good_friday(y), hol))
        may31 = date(y, 5, 31)
        memorial = may31 - timedelta(days=may31.weekday())
        out.add(_prev_bday(memorial, hol))
        for d in sorted(hol):
            if d.year == y and d.month == 7 and d.day in {3, 4, 5}:
                out.add(_prev_bday(d, hol))
            if d.year == y and d.month == 12 and d.day in {24, 25, 26}:
                out.add(_prev_bday(d, hol))
            if (d.year == y + 1 and d.month == 1 and d.day in {1, 2}) or (
                d.year == y and d.month == 12 and d.day == 31
            ):
                out.add(_prev_bday(d, hol))
        nov1 = date(y, 11, 1)
        thanks = nov1 + timedelta(days=(3 - nov1.weekday()) % 7 + 21)
        out.add(thanks + timedelta(days=1))
    return out


def load_calendars() -> Calendars:
    """FOMC, BLS, SIFMA early closes, closure eves and data-quality exclusions (rulings 6-7)."""
    micro = run_path(
        str(REPO_ROOT / ".claude/skills/ust-market-microstructure/scripts/ust_micro.py")
    )
    bond_holidays, good_friday = micro["bond_holidays"], micro["good_friday"]
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc_days = frozenset(
        d for d in pd.to_datetime(fomc.loc[fomc["scheduled"].eq(1), "date"]).dt.date if d < SEAL
    )
    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    bls = bls.loc[bls["time_et"].eq("08:30")]
    bls_days = frozenset(d for d in pd.to_datetime(bls["date"]).dt.date if d < SEAL)
    years = range(2009, 2025)
    early = sifma_early(years, bond_holidays, good_friday) | set(cwin.EARLY_CLOSES)
    hol = {d for y in range(2009, 2026) for d in bond_holidays(y)}
    eves = set()
    for y in years:
        d = date(y, 1, 1)
        while d.year == y:
            nxt = d + timedelta(days=1)
            while nxt.weekday() >= 5:
                nxt += timedelta(days=1)
            if d.weekday() < 5 and d not in hol and nxt in hol:
                eves.add(d)
            d += timedelta(days=1)
    q = pd.read_csv(CONFIG_DIR / "data_quality.csv")
    q = q.loc[q["action"].eq("exclude") & q["root"].isin(["*", "ZN", "ZT", "ZF", "ZB", "UB"])]
    quality = set()
    for a, b in zip(q["date_from"], q["date_to"], strict=True):
        for d in pd.date_range(a, b).date:
            if d < SEAL:
                quality.add(d)
    return Calendars(
        fomc=fomc_days,
        bls=bls_days,
        early=frozenset(early),
        eves=frozenset(eves),
        quality=frozenset(quality),
    )


# ---------------------------------------------------------------------------------------------
# Costs (ruling 5)
# ---------------------------------------------------------------------------------------------


def cost_models() -> dict[str, desk_cost.DeskCost]:
    """desk-v1 per root (extract copy where it has the root) and the cash 2-year bucket."""
    ext = desk_cost.load(DATA_DIR / "studies" / "l0b30" / "desk_cost.toml")
    full = desk_cost.load()
    out = {r: ext[r] for r in ("ZT", "ZF", "ZN", "ZB")}
    out["UB"] = full["UB"]
    out["CASH2Y"] = full["UST2YR"]
    return out


def order_bp(model: desk_cost.DeskCost, size_k: float) -> float:
    """One order of ``size_k`` (USD k DV01) in bp of the 3k DV01 unit; clamped to the fit."""
    s = min(max(size_k, model.dv01_min_k), model.dv01_max_k)
    return model.order_cost_bp(s) * size_k / DECISION_K


def tick_stress_bp(root: str, price: float, tick: float, weight: float = 1.0) -> float:
    """Ruling 5 stress: one tick per order (two) plus USD 2.50 per contract per round trip."""
    dur = DURATION[root]
    tick_bp = 1e4 * tick / price / dur
    contract_dv01 = price * POINT_USD[root] * dur * 1e-4
    contracts = weight * DECISION_K * 1000 / contract_dv01
    return weight * 2 * tick_bp + FEE_RT_USD * contracts / (DECISION_K * 1000)


def yield_bp(root: str, side: float, p0: float, p1: float) -> float:
    """Ruling 4: side x 10^4 x return / duration proxy."""
    return side * 1e4 * (p1 / p0 - 1.0) / DURATION[root]


# ---------------------------------------------------------------------------------------------
# Futures data
# ---------------------------------------------------------------------------------------------


def read_bars(schema: str, root: str, wanted: Mapping[Day, set[str]]) -> pd.DataFrame:
    """Bars of ``schema`` for the (session, symbol) pairs in ``wanted``; sealed by year and date.

    Returns:
        ``ts`` (UTC bar start), ``ts_ny``, ``symbol``, ``session_date``, ``open``, ``close``,
        ``volume``.
    """
    frames = []
    base = DATA_DIR / "norm" / "v1" / schema / f"root={root}"
    for ydir in year_dirs(base):
        y = int(ydir.name.split("=", 1)[1])
        days = [
            d for d in wanted if d.year == y or (d.year == y + 1 and d.month == 1 and d.day <= 7)
        ]
        if not days:
            continue
        syms = sorted({s for d in days for s in wanted[d]})
        dset = ds.dataset(sorted(str(p) for p in ydir.glob("*.parquet")), format="parquet")
        flt = (
            ds.field("session_date").isin(pa.array(days, type=pa.date32()))
            & ds.field("symbol").isin(pa.array(syms))
            & (ds.field("ts_event") < pa.scalar(pd.Timestamp(SEAL, tz="UTC")))
            & (ds.field("session_date") < pa.scalar(SEAL))
        )
        cols = ["ts_event", "symbol", "session_date", "open", "close", "volume"]
        t = dset.to_table(filter=flt, columns=cols).to_pandas()
        frames.append(t)
    if not frames:
        return pd.DataFrame(
            columns=["ts", "ts_ny", "symbol", "session_date", "open", "close", "volume"]
        )
    b = pd.concat(frames, ignore_index=True).drop_duplicates(["ts_event", "symbol"])
    b = b.assign(session_date=pd.to_datetime(b["session_date"]).dt.date)
    keep = [s in wanted.get(d, set()) for d, s in zip(b["session_date"], b["symbol"], strict=True)]
    b = b.loc[keep].rename(columns={"ts_event": "ts"})
    check_seal(b["session_date"], f"{schema}/{root}")
    check_seal(b["ts"].dt.tz_convert(NY).dt.date, f"{schema}/{root} ts")
    b = b.assign(ts_ny=ny(b["ts"])).sort_values(["symbol", "ts"], kind="stable")
    return b.reset_index(drop=True)


def last_trade(bars: pd.DataFrame, before: pd.Timestamp) -> tuple[float, pd.Timestamp] | None:
    """Ruling 3: close of the last bar with volume starting before ``before`` (not stale)."""
    sel = bars.loc[(bars["ts"] < before) & (bars["volume"] > 0)]
    if sel.empty:
        return None
    row = sel.iloc[-1]
    if before - row["ts"] > STALE:
        return None
    return float(row["close"]), row["ts"]


def read_stats_table(path: Path, cols: list[str], first: Day, *, require_oi: bool) -> pd.DataFrame:
    """Daily statistics with trade dates first..2024 and no OI published on or after the seal.

    Rows whose ``open_interest_at`` is 2025-01-01 or later are filtered out in the scan (ruling 1),
    so a value published in the sealed period is never loaded.
    """
    seal_ts = pa.scalar(pd.Timestamp(SEAL, tz="UTC"), type=pa.timestamp("ns", tz="UTC"))
    pub = ds.field("open_interest_at")
    flt = (ds.field("trade_date") >= pa.scalar(first)) & (ds.field("trade_date") < pa.scalar(SEAL))
    if require_oi:
        flt &= pub.is_valid() & (pub < seal_ts) & ds.field("open_interest").is_valid()
    else:
        flt &= ~pub.is_valid() | (pub < seal_ts)
    return ds.dataset(str(path), format="parquet").to_table(filter=flt, columns=cols).to_pandas()


def read_daily_stats(root: str) -> pd.DataFrame:
    """Outright rows of ``ref/v1/daily_stats/root=<root>`` before the seal."""
    d = read_stats_table(
        DATA_DIR / "ref" / "v1" / "daily_stats" / f"root={root}" / "data_0.parquet",
        ["symbol", "trade_date", "settle_px", "open_interest", "open_interest_at"],
        date(2009, 1, 1),
        require_oi=False,
    )
    d = d.loc[(d["symbol"].str.len() == 4) & ~d["symbol"].str.contains("-", regex=False)]
    d = d.assign(trade_date=pd.to_datetime(d["trade_date"]).dt.date)
    check_seal(d["trade_date"], f"daily_stats/{root}")
    oi_days = d.loc[d["open_interest_at"].notna(), "open_interest_at"].dt.tz_convert(NY).dt.date
    check_seal(oi_days, f"daily_stats/{root} OI publication")
    return d.reset_index(drop=True)


def read_rolls(root: str) -> pd.Series:
    """Volume front symbol by session date (``rolls_volume.parquet``)."""
    r = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "rolls_volume.parquet",
        columns=["root", "session_date", "front_symbol"],
        filters=[("root", "==", root), ("session_date", "<", pd.Timestamp(SEAL))],
    )
    r = r.assign(session_date=pd.to_datetime(r["session_date"]).dt.date)
    check_seal(r["session_date"], f"rolls/{root}")
    return r.set_index("session_date")["front_symbol"].sort_index()


def read_futures_defs() -> pd.DataFrame:
    """Outright futures of the five roots: symbol, root, last trading day, tick."""
    i = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "instruments.parquet",
        columns=["raw_symbol", "root", "instrument_class", "expiration", "min_price_increment"],
        filters=[("root", "in", list(ROOTS)), ("instrument_class", "==", "F")],
    )
    i = i.loc[i["raw_symbol"].str.len() == 4]
    exp = pd.to_datetime(i["expiration"])
    if exp.dt.tz is None:
        exp = exp.dt.tz_localize("UTC")
    i = i.assign(ltd=exp.dt.tz_convert(NY).dt.date)
    return i.drop_duplicates("raw_symbol").set_index("raw_symbol")


def roll_windows(root: str, defs: pd.DataFrame, sessions: Sequence[Day]) -> frozenset[Day]:
    """Ruling 34: sessions from 10 before the delivery month's first session to the LTD."""
    s = np.array(sessions, dtype="datetime64[D]")
    out: set[Day] = set()
    for ltd in defs.loc[defs["root"].eq(root), "ltd"]:
        if ltd >= SEAL + timedelta(days=400):
            continue
        first = date(ltd.year, ltd.month, 1)
        j = int(np.searchsorted(s, np.datetime64(first)))
        k = int(np.searchsorted(s, np.datetime64(ltd), side="right"))
        if j >= len(s):
            continue
        lo = max(j - ROLL_PRE, 0)
        out.update(sessions[lo:k])
    return frozenset(out)


# ---------------------------------------------------------------------------------------------
# Events and statistics
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One trade in bp of yield per USD 3k DV01 (net = gross - cost)."""

    window: str
    day: Day
    side: float
    gross_bp: float
    cost_bp: float
    stress_bp: float
    info: Mapping[str, Any] = field(default_factory=dict)

    @property
    def net_bp(self) -> float:
        """Net of desk-v1."""
        return self.gross_bp - self.cost_bp


def iid_t(x: np.ndarray) -> float:
    """Mean over its iid standard error; NaN under 3 values or zero variance."""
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
    """Ruling 8: mean / max(iid SE, NW10 SE, NW21 SE)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def _mean(v: np.ndarray) -> float:
    return float(np.mean(v)) if len(v) else math.nan


def ex_best(v: np.ndarray, k: int = BEST_N) -> float:
    """Mean without the ``k`` largest values."""
    s = np.sort(np.asarray(v, dtype=float))
    return _mean(s[:-k]) if len(s) > k else math.nan


def top_share(v: np.ndarray, k: int = BEST_N) -> float:
    """Share of the total from the ``k`` largest values (NaN when the total is not positive)."""
    v = np.asarray(v, dtype=float)
    tot = float(v.sum())
    return float(np.sort(v)[::-1][:k].sum() / tot) if tot > 0 else math.nan


def year_share(s: pd.Series) -> tuple[float, int | None]:
    """Largest calendar-year share of a positive daily total."""
    if s.empty:
        return math.nan, None
    by = s.groupby([d.year for d in s.index]).sum()
    tot = float(by.sum())
    if tot <= 0:
        return math.nan, None
    i = int(np.argmax(by.to_numpy()))
    return float(by.iloc[i] / tot), int(by.index[i])


def holm(ts: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted two-sided normal p values."""
    p = {
        k: 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else 1.0
        for k, t in ts.items()
    }
    out: dict[str, float] = {}
    run = 0.0
    for i, k in enumerate(sorted(p, key=p.__getitem__)):
        run = max(run, min(1.0, (len(p) - i) * p[k]))
        out[k] = run
    return out


def ledger_from_events(events: Sequence[Event], sessions: Sequence[Day]) -> pd.Series:
    """Futures daily ledger: event net on its session, zero elsewhere (ruling 8)."""
    s = pd.Series(0.0, index=pd.Index(sorted(set(sessions))))
    for e in events:
        if e.day not in s.index:
            msg = f"event day {e.day} is not a ledger session"
            raise ValueError(msg)
        s.loc[e.day] += e.net_bp
    return s


def window_stats(
    events: Sequence[Event],
    ledger: pd.Series,
    *,
    window: tuple[Day, Day],
    subperiods: Mapping[str, tuple[int, int]],
    val_years: float,
) -> dict[str, Any]:
    """Per-window statistics of one candidate (yield bp per USD 3k DV01)."""
    ev = sorted(events, key=lambda e: e.day)
    g = np.array([e.gross_bp for e in ev], dtype=float)
    c = np.array([e.cost_bp for e in ev], dtype=float)
    st = np.array([e.stress_bp for e in ev], dtype=float)
    net = g - c
    side = np.array([e.side for e in ev], dtype=float)
    years = np.array([e.day.year for e in ev], dtype=int)
    n = len(ev)
    span = ((window[1] - window[0]).days + 1) / 365.25
    by_year = {
        str(y): {
            "n": int((years == y).sum()),
            "net_bp": _mean(net[years == y]),
            "sum_net_bp": float(net[years == y].sum()),
        }
        for y in sorted(set(years.tolist()))
    }
    sides = {
        lab: {
            "n": int((side * sv > 0).sum()),
            "gross_bp": _mean(g[side * sv > 0]),
            "net_bp": _mean(net[side * sv > 0]),
            "t_net": iid_t(net[side * sv > 0]),
        }
        for lab, sv in (("long", 1.0), ("short", -1.0))
    }
    sub = {
        lab: {
            "n": int(((years >= a) & (years <= b)).sum()),
            "net_bp": _mean(net[(years >= a) & (years <= b)]),
        }
        for lab, (a, b) in subperiods.items()
    }
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    n_val = n / span * val_years
    led = ledger.to_numpy(dtype=float)
    t_ev, t_day = iid_t(net), floored_t(led)
    fin = [t for t in (t_ev, t_day) if math.isfinite(t)]
    return {
        "events": n,
        "events_per_year": n / span,
        "gross_bp": _mean(g),
        "t_gross_event": iid_t(g),
        "round_trip_bp": _mean(c),
        "net_bp": _mean(net),
        "t_net_event": t_ev,
        "t_net_daily_floored": t_day,
        "t_gate": min(fin) if len(fin) == 2 else math.nan,
        "sd_net_bp": sd,
        "hit_rate": float((net > 0).mean()) if n else math.nan,
        "stress_net_bp": _mean(g - st),
        "t_stress_event": iid_t(g - st),
        "gross_over_rt": _mean(g) / _mean(c) if n and _mean(c) > 0 else math.nan,
        "top5_share": top_share(net),
        "net_ex_best5_bp": ex_best(net),
        "daily_sessions": len(led),
        "daily_mean_bp": _mean(led),
        "daily_ex_best5_bp": ex_best(led),
        "usd_per_day": _mean(led) * DECISION_K * 1000,
        "sharpe_daily_ann": (
            float(led.mean() / led.std(ddof=1) * math.sqrt(252))
            if len(led) > 1 and led.std(ddof=1) > 0
            else math.nan
        ),
        "by_year": by_year,
        "sides": sides,
        "subperiods": sub,
        "val_mde_bp": 2.0 * sd / math.sqrt(n_val) if n > 1 and n_val > 0 else math.nan,
    }


def l0_gates(st: Mapping[str, Any]) -> dict[str, Any]:
    """Ruling 9 on the development statistics."""
    pos = sum(1 for v in st["subperiods"].values() if v["n"] and v["net_bp"] > 0)
    t, mde, net = st["t_gate"], st["val_mde_bp"], st["net_bp"]
    g = {
        "t_ge_2": bool(math.isfinite(t) and t >= T_GATE),
        "subperiods_positive": pos,
        "sign_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(st["events"] and st["gross_bp"] >= GROSS_MULT * st["round_trip_bp"]),
        "val_mde_le_dev_net": bool(math.isfinite(mde) and mde <= net),
        "underpowered": st["events"] < UNDERPOWERED,
    }
    every = all(g[k] for k in ("t_ge_2", "sign_2_of_3", "gross_ge_3x_rt", "val_mde_le_dev_net"))
    g["verdict"] = (
        ("pass, underpowered: review" if g["underpowered"] else "pass") if every else "fail"
    )
    return g


def _corr(a: pd.Series, b: pd.Series) -> float:
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < 30 or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan
    return float(j["a"].corr(j["b"]))


def admission(
    stats: Mapping[str, Mapping[str, Any]], ledgers: Mapping[str, pd.Series], eom: pd.Series
) -> dict[str, Any]:
    """Ruling 10 (batch 16 plus recent net > 0)."""
    dev, val, rec = (ledgers[k] for k in ("development", "validation", "recent"))
    dsh, dy = year_share(dev)
    vsh, vy = year_share(val)
    pooled = pd.concat([dev, val])
    corr = _corr(pooled, eom)
    t_dev = stats["development"]["t_gate"]
    checks = {
        "dev_net_gt_0": stats["development"]["net_bp"] > 0,
        "val_net_gt_0": stats["validation"]["net_bp"] > 0,
        "dev_t_ge_1": math.isfinite(t_dev) and t_dev >= ADMIT_T,
        "dev_ex_best5_days_gt_0": ex_best(dev.to_numpy()) > 0,
        "val_ex_best5_days_gt_0": ex_best(val.to_numpy()) > 0,
        "dev_year_share_le_40": math.isfinite(dsh) and dsh <= ADMIT_DEV_SHARE,
        "val_year_share_le_60": math.isfinite(vsh) and vsh <= ADMIT_VAL_SHARE,
        "corr_eom1_lt_0.3": math.isfinite(corr) and corr < ADMIT_CORR,
        "recent_net_gt_0": stats["recent"]["net_bp"] > 0,
    }
    return {
        "checks": {k: bool(v) for k, v in checks.items()},
        "values": {
            "dev_year_share": dsh,
            "dev_top_year": dy,
            "val_year_share": vsh,
            "val_top_year": vy,
            "corr_eom1_dev_val": corr,
            "corr_eom1_by_window": {k: _corr(v, eom) for k, v in ledgers.items()},
            "recent_ex_best5_days_bp": ex_best(rec.to_numpy()),
        },
        "book_candidate": all(checks.values()),
    }


def eom1_series() -> pd.Series:
    """Ruling 11: EOM-1 proxy daily net across the three futures windows (session dates)."""
    parts = []
    for s in FUT_WINDOWS:
        ser = eom1_mtm(s).copy()
        ser.index = index_dates(ser.index)
        parts.append(ser)
    out = pd.concat(parts).groupby(level=0).sum()
    check_seal(out.index, "EOM-1 proxy")
    return out


# ---------------------------------------------------------------------------------------------
# EXLIQ-1 (rulings 14-21)
# ---------------------------------------------------------------------------------------------


def read_ozn_options() -> pd.DataFrame:
    """Standard OZN calls and puts: symbol, class, strike, expiry (New York), underlying."""
    i = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "instruments.parquet",
        columns=[
            "raw_symbol",
            "root",
            "instrument_class",
            "expiration",
            "strike_price",
            "underlying",
        ],
        filters=[("root", "==", "OZN"), ("instrument_class", "in", ["C", "P"])],
    )
    exp = pd.to_datetime(i["expiration"])
    if exp.dt.tz is None:
        exp = exp.dt.tz_localize("UTC")
    exp_ny = exp.dt.tz_convert(NY)
    i = i.assign(expiry=exp_ny.dt.date, exp_hour=exp_ny.dt.hour + exp_ny.dt.minute / 60)
    i = i.loc[i["expiry"] < SEAL].drop_duplicates(["raw_symbol", "expiry"])
    return i.reset_index(drop=True)


def read_ozn_oi(first: Day) -> pd.DataFrame:
    """OZN open interest with publication times (ruling 15), trade dates first..2024."""
    d = read_stats_table(
        DATA_DIR / "ref" / "v1" / "daily_stats" / "root=OZN" / "data_0.parquet",
        ["symbol", "trade_date", "open_interest", "open_interest_at"],
        first,
        require_oi=True,
    )
    d = d.assign(trade_date=pd.to_datetime(d["trade_date"]).dt.date)
    check_seal(d["trade_date"], "OZN OI")
    return d.reset_index(drop=True)


def exliq_d(
    opts: pd.DataFrame, oi: pd.DataFrame, proxy: float, tick: float, expiry: Day
) -> tuple[float, dict[str, Any]]:
    """Rulings 15-16: D = ITM call OI - ITM put OI at the proxy, OI published before 15:00."""
    cutoff = at_ny(expiry, 15)
    sel = oi.loc[
        oi["symbol"].isin(set(opts["raw_symbol"]))
        & (oi["trade_date"] >= expiry - timedelta(days=EXLIQ_OI_DAYS))
        & (oi["trade_date"] <= expiry)
        & (oi["open_interest_at"] < cutoff)
    ]
    if sel.empty:
        return math.nan, {"oi_rows": 0}
    last = sel.sort_values("open_interest_at", kind="stable").groupby("symbol").tail(1)
    m = last.merge(
        opts[["raw_symbol", "instrument_class", "strike_price"]],
        left_on="symbol",
        right_on="raw_symbol",
    )
    k = m["strike_price"].to_numpy(dtype=float)
    q = m["open_interest"].to_numpy(dtype=float)
    call = m["instrument_class"].eq("C").to_numpy()
    far = np.abs(k - proxy) > tick + 1e-12
    itm_c = call & far & (k < proxy)
    itm_p = ~call & far & (k > proxy)
    d = float(q[itm_c].sum() - q[itm_p].sum())
    info = {
        "oi_rows": len(m),
        "oi_max_published": last["open_interest_at"].max(),
        "oi_trade_dates": sorted(set(last["trade_date"])),
        "itm_call_oi": float(q[itm_c].sum()),
        "itm_put_oi": float(q[itm_p].sum()),
    }
    return d, info


def settle_proxy(bars: pd.DataFrame, day: Day) -> float:
    """Ruling 16: VWAP of 14:59:30-14:59:59 bars, else the last trade before 15:00."""
    a, b = at_ny(day, 14, 59, 30), at_ny(day, 15)
    w = bars.loc[(bars["ts"] >= a) & (bars["ts"] < b) & (bars["volume"] > 0)]
    if not w.empty:
        v = w["volume"].to_numpy(dtype=float)
        return float((w["close"].to_numpy(dtype=float) * v).sum() / v.sum())
    lt = last_trade(bars, b)
    return lt[0] if lt else math.nan


def run_exliq(
    cal: Calendars, costs: Mapping[str, desk_cost.DeskCost], defs: pd.DataFrame
) -> dict[str, Any]:
    """EXLIQ-1 H1, S1 and S2 events plus diagnostics."""
    opts = read_ozn_options()
    exp_list = sorted(set(opts["expiry"]))
    oi = read_ozn_oi(exp_list[0] - timedelta(days=EXLIQ_OI_DAYS))
    rolls = read_rolls("ZN")
    sessions = list(rolls.index)
    counts: dict[str, int] = {}

    def bump(k: str) -> None:
        counts[k] = counts.get(k, 0) + 1

    under: dict[Day, str] = {}
    for e in exp_list:
        u = opts.loc[opts["expiry"].eq(e), "underlying"].value_counts()
        under[e] = str(u.index[0])
        if len(u) > 1:
            bump("expiry_multiple_underlyings")
    s_idx = np.array(sessions, dtype="datetime64[D]")
    monday: dict[Day, Day | None] = {}
    for e in exp_list:
        j = int(np.searchsorted(s_idx, np.datetime64(e), side="right"))
        nxt = None
        while j < len(sessions):
            cand = sessions[j]
            if cand.weekday() < 5 and cal.excluded(cand) is None and cand not in cal.eves:
                nxt = cand
                break
            j += 1
        monday[e] = nxt
    wanted: dict[Day, set[str]] = {}
    for e in exp_list:
        wanted.setdefault(e, set()).add(under[e])
        if monday[e] is not None:
            wanted.setdefault(monday[e], set()).add(under[e])
    bars = read_bars("ohlcv-1s", "ZN", wanted)
    by_key = {k: g for k, g in bars.groupby(["session_date", "symbol"], sort=False)}  # noqa: C416 (dict(groupby) breaks)
    tick = float(defs.loc[defs["root"].eq("ZN"), "min_price_increment"].iloc[0])

    rows = []
    for e in exp_list:
        u = under[e]
        b = by_key.get((e, u))
        row: dict[str, Any] = {"expiry": e, "underlying": u, "D": math.nan}
        early = float(opts.loc[opts["expiry"].eq(e), "exp_hour"].min()) < 15.0
        row["early_expiry"] = early
        if b is None or b.empty:
            row["proxy"] = math.nan
            rows.append(row)
            continue
        row["proxy"] = settle_proxy(b, e)
        if math.isfinite(row["proxy"]):
            d, info = exliq_d(opts.loc[opts["expiry"].eq(e)], oi, row["proxy"], tick, e)
            row["D"] = d
            row["oi_info"] = info
        rows.append(row)
    dtab = pd.DataFrame(rows)
    absd = dtab["D"].abs()
    med = [
        float(np.median(absd.iloc[:i].dropna().to_numpy()[-EXLIQ_HIST:]))
        if absd.iloc[:i].notna().sum() >= EXLIQ_HIST
        else math.nan
        for i in range(len(dtab))
    ]
    dtab = dtab.assign(median_prev12=med)

    zn = costs["ZN"]
    rt3 = 2 * order_bp(zn, DECISION_K)
    out: dict[str, list[Event]] = {"H1": [], "S1": [], "S2": []}
    oi_check: list[bool] = []
    paths: dict[str, list[list[float]]] = {w: [] for w in FUT_WINDOWS}
    for _, r in dtab.iterrows():
        e = r["expiry"]
        w = window_of(e, FUT_WINDOWS)
        if w is None:
            continue
        bump(f"{w}_expiries")
        if r["early_expiry"]:
            bump(f"{w}_excluded_early_expiry")
            continue
        why = cal.excluded(e)
        if why is not None:
            bump(f"{w}_excluded_{why}")
            continue
        if not math.isfinite(r["D"]) or not math.isfinite(r["median_prev12"]):
            bump(f"{w}_no_D_or_median")
            continue
        info = r["oi_info"]
        oi_check.append(bool(info["oi_max_published"] < at_ny(e, 15)))
        if r["D"] == 0:
            bump(f"{w}_D_zero")
            continue
        side = exliq_side(r["D"])
        b = by_key[(e, r["underlying"])]
        ent = last_trade(b, at_ny(e, 15, 1))
        ext = last_trade(b, at_ny(e, 16, 55))
        front = rolls.get(e)
        u_front = bool(front == r["underlying"])
        if ent is None or ext is None:
            bump(f"{w}_stale_or_missing_price")
            continue
        g = yield_bp("ZN", side, ent[0], ext[0])
        stress = tick_stress_bp("ZN", ent[0], tick)
        wgt = (
            float(np.clip(abs(r["D"]) / r["median_prev12"], 0.0, 2.0))
            if r["median_prev12"] > 0
            else 0.0
        )
        base_info = {"D": float(r["D"]), "underlying_is_front": u_front}
        if wgt > 0:
            out["S2"].append(
                Event(
                    window=w,
                    day=e,
                    side=side,
                    gross_bp=wgt * g,
                    cost_bp=2 * order_bp(zn, wgt * DECISION_K),
                    stress_bp=tick_stress_bp("ZN", ent[0], tick, wgt),
                    info=base_info,
                )
            )
        if abs(r["D"]) < r["median_prev12"]:
            bump(f"{w}_below_median")
            continue
        out["H1"].append(
            Event(
                window=w,
                day=e,
                side=side,
                gross_bp=g,
                cost_bp=rt3,
                stress_bp=stress,
                info=base_info,
            )
        )
        path = []
        for hh, mm in ((15, 30), (16, 0), (16, 30), (16, 55)):
            lt = last_trade(b, at_ny(e, hh, mm))
            path.append(yield_bp("ZN", side, ent[0], lt[0]) if lt else math.nan)
        paths[w].append(path)
        mon = monday[e]
        if mon is None or window_of(mon, FUT_WINDOWS) is None:
            bump(f"{w}_s1_no_monday")
            continue
        bm = by_key.get((mon, r["underlying"]))
        if bm is None:
            bump(f"{w}_s1_no_bars")
            continue
        e1 = last_trade(bm, at_ny(mon, 7))
        x1 = last_trade(bm, at_ny(mon, 10))
        if e1 is None or x1 is None:
            bump(f"{w}_s1_stale")
            continue
        w1 = window_of(mon, FUT_WINDOWS)
        if w1 is None:
            continue
        out["S1"].append(
            Event(
                window=w1,
                day=mon,
                side=side,
                gross_bp=yield_bp("ZN", side, e1[0], x1[0]),
                cost_bp=rt3,
                stress_bp=tick_stress_bp("ZN", e1[0], tick),
                info=base_info,
            )
        )
    if not all(oi_check):
        msg = "EXLIQ-1: an OI value was published at or after 15:00 on expiry day"
        raise AssertionError(msg)
    diag = {
        "counts": counts,
        "expiries_total": len(dtab),
        "oi_published_before_1500_checked": len(oi_check),
        "underlying_is_front_share_h1": _mean(
            np.array([e.info["underlying_is_front"] for e in out["H1"]], dtype=float)
        ),
        "d_positive_share_h1": _mean(np.array([e.info["D"] > 0 for e in out["H1"]], dtype=float)),
        "path_bp_15_30_16_00_16_30_16_55": {
            w: np.nanmean(np.array(p, dtype=float), axis=0).tolist() if p else []
            for w, p in paths.items()
        },
        "oi_trade_date_lag_days": pd.Series(
            [
                (r["expiry"] - max(r["oi_info"]["oi_trade_dates"])).days
                for _, r in dtab.iterrows()
                if isinstance(r.get("oi_info"), dict) and r["oi_info"].get("oi_trade_dates")
            ]
        )
        .value_counts()
        .sort_index()
        .to_dict(),
    }
    return {"events": out, "diag": diag, "sessions": sessions}


# ---------------------------------------------------------------------------------------------
# MARGIN-1 (rulings 31-37)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class MarginDay:
    """Inputs of one candidate day d for one root."""

    root: str
    d: Day
    d1: Day
    dy_bp: float
    z: float
    doi: float
    pub: pd.Timestamp
    front: str


def exliq_side(d: float) -> float:
    """Ruling 17: trade against the exercised deltas, side = -sign(D) (0 when D = 0)."""
    return 0.0 if d == 0 or not math.isfinite(d) else -math.copysign(1.0, d)


def margin_side(dy_bp: float, doi: float) -> float:
    """Ruling 35: OI fell -> fade d's price move; OI rose -> follow it (price up = yield down)."""
    price_sign = -math.copysign(1.0, dy_bp)
    return -price_sign if doi < 0 else price_sign


def margin_entry_time(pub: pd.Timestamp, d1: Day) -> tuple[pd.Timestamp | None, str]:
    """Ruling 33: entry time max(publication, 10:00 New York on d+1), or None and a reason."""
    if pub.tz_convert(NY).date() != d1:
        return None, "oi_not_on_d1"
    t = max(pub, at_ny(d1, 10))
    if t >= at_ny(d1, 14, 59):
        return None, "oi_too_late"
    return t, ""


def first_bar_at_or_after(bars: pd.DataFrame, t: pd.Timestamp, end: pd.Timestamp) -> Any:
    """First bar with volume starting at or after ``t`` and before ``end`` (None if none)."""
    sel = bars.loc[(bars["ts"] >= t) & (bars["volume"] > 0) & (bars["ts"] < end)]
    return None if sel.empty else sel.iloc[0]


def margin_inputs(root: str, defs: pd.DataFrame) -> tuple[list[MarginDay], list[Day]]:
    """Settlement z, aggregate OI change and publication time per settled session (31-32)."""
    st = read_daily_stats(root)
    rolls = read_rolls(root)
    settle = st.loc[st["settle_px"] > 0].pivot_table(
        index="trade_date", columns="symbol", values="settle_px", aggfunc="last"
    )
    sess = [d for d in settle.index if d in rolls.index]
    settle = settle.reindex(sess)
    dy = []
    for i, d in enumerate(sess):
        if i == 0:
            dy.append(math.nan)
            continue
        f = rolls.loc[d]
        if f not in settle.columns:
            dy.append(math.nan)
            continue
        p0, p1 = settle[f].iloc[i - 1], settle[f].iloc[i]
        dy.append(-1e4 * (p1 / p0 - 1.0) / DURATION[root] if p0 > 0 and p1 > 0 else math.nan)
    chg = pd.Series(dy, index=pd.Index(sess))
    valid = chg.dropna()
    mu = valid.shift(1).rolling(MARGIN_N, min_periods=MARGIN_N).mean()
    sd = valid.shift(1).rolling(MARGIN_N, min_periods=MARGIN_N).std(ddof=1)
    z = ((valid - mu) / sd).reindex(chg.index)
    oi_rows = st.loc[st["open_interest"].notna() & st["open_interest_at"].notna()]
    oi = oi_rows.pivot_table(
        index="trade_date", columns="symbol", values="open_interest", aggfunc="last"
    ).sort_index()
    pub = oi_rows.groupby("trade_date")["open_interest_at"].max()
    prev = oi.shift(1)
    rep = oi.notna()
    doi = ((oi - prev.fillna(0.0)).where(rep)).sum(axis=1, min_count=1)
    out = []
    for i, d in enumerate(sess[:-1]):
        d1 = sess[i + 1]
        if not math.isfinite(z.loc[d]) or d not in doi.index or not math.isfinite(doi.loc[d]):
            continue
        out.append(
            MarginDay(
                root=root,
                d=d,
                d1=d1,
                dy_bp=float(chg.loc[d]),
                z=float(z.loc[d]),
                doi=float(doi.loc[d]),
                pub=pub.loc[d],
                front=str(rolls.loc[d1]),
            )
        )
    return out, sess


def run_margin(
    cal: Calendars, costs: Mapping[str, desk_cost.DeskCost], defs: pd.DataFrame
) -> dict[str, Any]:
    """MARGIN-1 H1, S1 (ZN) and S2 (five roots pooled)."""
    counts: dict[str, int] = {}

    def bump(k: str) -> None:
        counts[k] = counts.get(k, 0) + 1

    cands: dict[str, list[tuple[str, MarginDay, float]]] = {"H1": [], "S1": [], "S2": []}
    sessions_zn: list[Day] = []
    for root in ROOTS:
        days, sess = margin_inputs(root, defs)
        if root == "ZN":
            sessions_zn = sess
        rw = roll_windows(root, defs, sess)
        for m in days:
            w = window_of(m.d1, FUT_WINDOWS)
            if w is None or abs(m.z) < MARGIN_Z or m.doi == 0:
                continue
            tag = f"{root}_{w}"
            bump(f"{tag}_big_days")
            if m.d in rw or m.d1 in rw:
                bump(f"{tag}_excluded_roll")
                continue
            if m.d in cal.fomc or m.d1 in cal.fomc:
                bump(f"{tag}_excluded_fomc")
                continue
            if m.d in cal.bls:
                bump(f"{tag}_excluded_bls_d")
                continue
            why = cal.excluded(m.d1)
            if why is not None:
                bump(f"{tag}_excluded_{why}")
                continue
            if m.d in cal.quality:
                bump(f"{tag}_excluded_data_quality")
                continue
            side = margin_side(m.dy_bp, m.doi)
            if m.doi < 0:
                if root == "ZN":
                    cands["H1"].append((root, m, side))
                cands["S2"].append((root, m, side))
            elif root == "ZN":
                cands["S1"].append((root, m, side))
    wanted: dict[str, dict[Day, set[str]]] = {}
    for lst in cands.values():
        for root, m, _ in lst:
            wanted.setdefault(root, {}).setdefault(m.d1, set()).add(m.front)
    bars = {root: read_bars("ohlcv-1m", root, wanted[root]) for root in wanted}
    keyed = {
        root: {k: g for k, g in b.groupby(["session_date", "symbol"], sort=False)}  # noqa: C416
        for root, b in bars.items()
    }
    entry_ok: list[bool] = []
    paths: dict[str, list[list[float]]] = {w: [] for w in FUT_WINDOWS}

    def trade(root: str, m: MarginDay, side: float, arm: str) -> Event | None:
        w = window_of(m.d1, FUT_WINDOWS)
        if w is None:
            return None
        t, why = margin_entry_time(m.pub, m.d1)
        if t is None:
            bump(f"{arm}_{root}_{w}_{why}")
            return None
        b = keyed.get(root, {}).get((m.d1, m.front))
        if b is None:
            bump(f"{arm}_{root}_{w}_no_bars")
            return None
        day_b = b.loc[b["ts_ny"].dt.date == m.d1]
        e_row = first_bar_at_or_after(day_b, t, at_ny(m.d1, 14, 59))
        ex = day_b.loc[(day_b["ts"] >= at_ny(m.d1, 14)) & (day_b["ts"] <= at_ny(m.d1, 14, 59))]
        if e_row is None or ex.empty:
            bump(f"{arm}_{root}_{w}_missing_bar")
            return None
        x_row = ex.iloc[-1]
        if e_row["ts"] - t > STALE:
            bump(f"{arm}_{root}_{w}_stale_entry")
            return None
        entry_ok.append(bool(e_row["ts"] >= m.pub))
        p0, p1 = float(e_row["open"]), float(x_row["close"])
        g = yield_bp(root, side, p0, p1)
        tick = float(defs.loc[m.front, "min_price_increment"])
        if arm == "H1":
            path = []
            for hh in (11, 12, 13, 14):
                sel = day_b.loc[day_b["ts"] <= at_ny(m.d1, hh - 1, 59)]
                path.append(
                    yield_bp(root, side, p0, float(sel.iloc[-1]["close"])) if len(sel) else math.nan
                )
            path.append(g)
            paths[w].append(path)
        return Event(
            window=w,
            day=m.d1,
            side=side,
            gross_bp=g,
            cost_bp=2 * order_bp(costs[root], DECISION_K),
            stress_bp=tick_stress_bp(root, p0, tick),
            info={"root": root, "z": m.z, "doi": m.doi},
        )

    out: dict[str, list[Event]] = {"H1": [], "S1": [], "S2": []}
    for arm in ("H1", "S1"):
        for root, m, side in cands[arm]:
            ev = trade(root, m, side, arm)
            if ev is not None:
                out[arm].append(ev)
    pooled: dict[Day, list[Event]] = {}
    for root, m, side in cands["S2"]:
        ev = trade(root, m, side, "S2")
        if ev is not None:
            pooled.setdefault(ev.day, []).append(ev)
    for day, evs in sorted(pooled.items()):
        out["S2"].append(
            Event(
                window=evs[0].window,
                day=day,
                side=float(np.mean([e.side for e in evs])),
                gross_bp=float(np.mean([e.gross_bp for e in evs])),
                cost_bp=float(np.mean([e.cost_bp for e in evs])),
                stress_bp=float(np.mean([e.stress_bp for e in evs])),
                info={"roots": [e.info["root"] for e in evs]},
            )
        )
    if not all(entry_ok):
        msg = "MARGIN-1: an entry bar starts before the OI publication"
        raise AssertionError(msg)
    # ruling 37: month-end subset (d+1 among the last three ZN sessions of its month)
    s = pd.Series(sessions_zn)
    ranks = s.groupby(pd.Series([d.year * 100 + d.month for d in s])).cumcount(ascending=False)
    last3 = set(s[ranks.to_numpy() <= 2])
    month_end = {
        w: [e.net_bp for e in out["H1"] if e.window == w and e.day in last3] for w in FUT_WINDOWS
    }
    diag = {
        "counts": counts,
        "entries_checked_after_publication": len(entry_ok),
        "h1_month_end_subset": {
            w: {"n": len(v), "net_bp": _mean(np.array(v)), "t": iid_t(np.array(v))}
            for w, v in month_end.items()
        },
        "h1_without_month_end": {
            w: {
                "n": len(
                    v := [e.net_bp for e in out["H1"] if e.window == w and e.day not in last3]
                ),
                "net_bp": _mean(np.array(v)),
                "t": iid_t(np.array(v)),
            }
            for w in FUT_WINDOWS
        },
        "path_bp_11_12_13_14_15": {
            w: np.nanmean(np.array(p, dtype=float), axis=0).tolist() if p else []
            for w, p in paths.items()
        },
        "s2_roots_per_event": {
            w: _mean(
                np.array([len(e.info["roots"]) for e in out["S2"] if e.window == w], dtype=float)
            )
            for w in FUT_WINDOWS
        },
    }
    return {"events": out, "diag": diag, "sessions": sessions_zn}


# ---------------------------------------------------------------------------------------------
# BILLREOP-1 (rulings 22-30)
# ---------------------------------------------------------------------------------------------


def mmy_pct(price: Any, days: Any) -> np.ndarray:
    """Money-market (ACT/360) yield in percent."""
    p = np.asarray(price, dtype=float)
    n = np.asarray(days, dtype=float)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = 100.0 * (100.0 / p - 1.0) * 360.0 / n
    return np.where((n > 0) & (p > 0), out, np.nan)


def bill_dv01(price: Any, days: Any) -> np.ndarray:
    """Price change per 100 for one bp of money-market yield: P^2 n / 36,000 x 1e-4."""
    p = np.asarray(price, dtype=float)
    n = np.asarray(days, dtype=float)
    return p * p * n / 36_000.0 * 1e-4


@dataclass(frozen=True, slots=True, kw_only=True)
class BillPanel:
    """Bill marks of one cash window on the FedInvest calendar."""

    sample: str
    sessions: tuple[Day, ...]
    eod: pd.DataFrame
    buy: pd.DataFrame
    days_eod: pd.DataFrame
    days_buy: pd.DataFrame
    usable: pd.DataFrame
    maturity: pd.Series
    gc: np.ndarray
    convention: Mapping[str, Any]


def load_bill_panel(sample: str) -> BillPanel:
    """Rulings 24-27 for one cash window."""
    prices = cwin.read_cash_prices(sample=sample)
    dates = pd.DatetimeIndex(prices["date"]).date
    check_seal(dates, f"FedInvest {sample}")
    sessions = tuple(sorted(set(dates)))
    bills = prices.loc[prices["security_type"].eq("bill")].assign(
        date=lambda f: pd.DatetimeIndex(f["date"]).date
    )
    idx = pd.Index(sessions)
    eod = bills.pivot_table(index="date", columns="cusip", values="eod_px", aggfunc="first")
    eod = eod.reindex(idx)
    buy = bills.pivot_table(index="date", columns="cusip", values="buy_px", aggfunc="first")
    buy = buy.reindex(index=idx, columns=eod.columns)
    mat = bills.groupby("cusip")["maturity"].first().reindex(eod.columns)
    m64 = pd.DatetimeIndex(mat).to_numpy(dtype="datetime64[D]")
    d64 = np.asarray(sessions, dtype="datetime64[D]")
    left = pd.DataFrame(
        (m64[None, :] - d64[:, None]).astype(np.int64).astype(float), index=idx, columns=eod.columns
    )
    left = left.where(left > 0)
    hol = cwin.settlement_holidays(sessions, sample=sample)
    settles = cwin.settle_days(sessions, hol)
    lag = (settles.to_numpy(dtype="datetime64[D]") - d64).astype(np.int64)
    short = (left >= 3) & (left <= 30)
    y_buy = mmy_pct(buy.where(short), left)
    g0 = 100 * (mmy_pct(eod.where(short), left) - y_buy)
    g1 = 100 * (mmy_pct(eod.where(short), left.sub(lag, axis=0)) - y_buy)
    m0, m1 = float(np.nanmedian(g0)), float(np.nanmedian(g1))
    t1 = abs(m1) < abs(m0)
    days_eod = left.sub(lag if t1 else 0 * lag, axis=0)
    days_eod = days_eod.where(days_eod > 0)
    gap = 100 * (mmy_pct(eod, days_eod) - mmy_pct(buy, left))
    usable = pd.DataFrame(
        np.isfinite(gap) & (np.abs(gap) <= BILL_SPIKE_BP + 1e-9), index=idx, columns=eod.columns
    )
    rates = cfin.read_rates(sample=sample)
    check_seal(pd.DatetimeIndex(rates["date"]).date, f"rates {sample}")
    fin = cfin.financing_fractions(rates, list(sessions), list(settles.date))
    return BillPanel(
        sample=sample,
        sessions=sessions,
        eod=eod,
        buy=buy,
        days_eod=days_eod,
        days_buy=left,
        usable=usable,
        maturity=pd.Series(pd.DatetimeIndex(mat).date, index=eod.columns),
        gc=fin.fractions["gc_fraction"].to_numpy(dtype=float),
        convention={"median_gap_bp_t0": m0, "median_gap_bp_t1": m1, "eod_t_plus_one": t1},
    )


def read_bill_auctions() -> pd.DataFrame:
    """13-week bill auctions before 2025 (auction metadata only)."""
    a = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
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
        filters=[("security_type", "==", "bill"), ("auction_date", "<", pd.Timestamp(SEAL))],
    )
    a = a.loc[a["security_term"].eq("13-Week")].sort_values("auction_date", kind="stable")
    a = a.assign(
        auction_date=pd.to_datetime(a["auction_date"]).dt.date,
        issue_date=pd.to_datetime(a["issue_date"]).dt.date,
        maturity=pd.to_datetime(a["maturity"]).dt.date,
    )
    check_seal(a["auction_date"], "bill auctions")
    chg = a["offering_amt_usd"].diff()
    scale = [
        float(np.median(np.abs(nz)))
        if len(nz := chg.iloc[max(0, i - BILL_HIST) : i].dropna().loc[lambda s: s != 0].to_numpy())
        else math.nan
        for i in range(len(a))
    ]
    return a.assign(offer_change=chg, change_scale=scale).reset_index(drop=True)


def cmb_at_issue() -> set[str]:
    """Ruling 23a: bills whose first auction was a cash-management bill.

    The security master flags a CUSIP as a CMB if any of its auctions was one, so a regular 26- or
    52-week bill later reopened as a CMB would count as a CMB. A bill is "regular" here when its
    first auction (before 2025) was not a CMB.
    """
    a = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        columns=["cusip", "auction_date", "cash_management_bill"],
        filters=[("security_type", "==", "bill"), ("auction_date", "<", pd.Timestamp(SEAL))],
    )
    first = a.sort_values("auction_date", kind="stable").groupby("cusip").head(1)
    return set(first.loc[first["cash_management_bill"].fillna(False).astype(bool), "cusip"])


def bill_leg_path(p: BillPanel, cusip: str, a: int, b: int, side: float) -> np.ndarray:
    """Daily bp of one leg held at USD 3k DV01 from session a to b (ruling 25, 27)."""
    px = p.eod[cusip].to_numpy(dtype=float)[a : b + 1]
    n0 = float(p.days_eod[cusip].iloc[a])
    dv = float(bill_dv01(px[0], n0))
    gc = p.gc[a : b + 1].copy()
    gc[0] = 0.0
    if not (np.isfinite(px).all() and np.isfinite(gc).all() and dv > 0):
        return np.full(b - a + 1, np.nan)
    return side * np.r_[0.0, np.diff(px)] / dv - side * px[0] * gc / dv


def level_beta(pairs: Sequence[tuple[float, float]]) -> dict[str, float]:
    """OLS slope and correlation of event gross (bp) on the legs' mean yield change (bp)."""
    x = np.array([a for a, _ in pairs], dtype=float)
    y = np.array([b for _, b in pairs], dtype=float)
    ok = np.isfinite(x) & np.isfinite(y)
    x, y = x[ok], y[ok]
    if len(x) < 10 or x.std() == 0:
        return {"n": float(len(x)), "beta": math.nan, "corr": math.nan}
    beta = float(np.cov(x, y, ddof=1)[0, 1] / x.var(ddof=1))
    resid = y - beta * (x - x.mean())
    return {
        "n": float(len(x)),
        "beta": beta,
        "corr": float(np.corrcoef(x, y)[0, 1]),
        "resid_mean_bp": float(resid.mean()),
        "resid_t": iid_t(resid),
    }


def run_billreop(costs: Mapping[str, desk_cost.DeskCost]) -> dict[str, Any]:
    """BILLREOP-1 H1, S1 and S2 by cash window, with daily ledgers."""
    auctions = read_bill_auctions()
    cmb = cmb_at_issue()
    model = costs["CASH2Y"]
    counts: dict[str, int] = {}

    def bump(k: str) -> None:
        counts[k] = counts.get(k, 0) + 1

    events: dict[str, list[Event]] = {"H1": [], "S1": [], "S2": []}
    ledgers: dict[str, dict[str, pd.Series]] = {k: {} for k in events}
    conventions: dict[str, Any] = {}
    spreads: dict[str, list[float]] = {}
    level: dict[str, list[tuple[float, float]]] = {}
    for sample, (lo, hi) in CASH_WINDOWS.items():
        p = load_bill_panel(sample)
        conventions[sample] = p.convention
        led = {k: pd.Series(0.0, index=pd.Index(p.sessions)) for k in events}
        pos = {d: i for i, d in enumerate(p.sessions)}
        sel = auctions.loc[(auctions["auction_date"] >= lo) & (auctions["auction_date"] <= hi)]
        for _, r in sel.iterrows():
            bump(f"{sample}_auctions")
            if not r["reopening"] or r["cash_management_bill"]:
                bump(f"{sample}_not_regular_reopening")
                continue
            c, auc = str(r["cusip"]), r["auction_date"]
            if auc not in pos or c not in p.eod.columns:
                bump(f"{sample}_no_auction_day_mark")
                continue
            i = pos[auc]
            after = [d for d in p.sessions if d > r["issue_date"]]
            if not after:
                bump(f"{sample}_exit_outside_window")
                continue
            j = pos[after[0]]
            if (after[0] - r["issue_date"]).days > 7:
                bump(f"{sample}_exit_gap")
                continue
            m = r["maturity"]
            row = p.eod.iloc[i]
            pool = [
                (abs((p.maturity[k] - m).days - 7), str(k))
                for k in p.eod.columns
                if np.isfinite(row[k])
                and str(k) != c
                and str(k) not in cmb
                and 6 <= (p.maturity[k] - m).days <= 8
            ]
            if not pool:
                bump(f"{sample}_no_short_bill")
                continue
            short = min(pool)[1]
            for arm, a in (("H1", i), ("S1", i - 1)):
                if a < 0:
                    bump(f"{sample}_{arm}_entry_outside_window")
                    continue
                if not (
                    p.usable[c].iloc[a]
                    and p.usable[short].iloc[a]
                    and p.usable[c].iloc[j]
                    and p.usable[short].iloc[j]
                ):
                    bump(f"{sample}_{arm}_spike_or_missing")
                    continue
                path = bill_leg_path(p, c, a, j, 1.0) + bill_leg_path(p, short, a, j, -1.0)
                if not np.isfinite(path).all():
                    bump(f"{sample}_{arm}_unpriced")
                    continue
                if arm == "H1":
                    y = mmy_pct(
                        [p.buy[c].iloc[a], p.buy[short].iloc[a]],
                        [p.days_buy[c].iloc[a], p.days_buy[short].iloc[a]],
                    )
                    spreads.setdefault(sample, []).append(float(100 * (y[0] - y[1])))
                    ye = [
                        mmy_pct(p.eod[k].iloc[t], p.days_eod[k].iloc[t])
                        for k in (c, short)
                        for t in (a, j)
                    ]
                    lvl = 50 * float(ye[1] - ye[0] + ye[3] - ye[2])
                    level.setdefault(sample, []).append((lvl, float(path.sum())))
                arms = [(arm, 1.0)]
                if arm == "H1":
                    sc = r["change_scale"]
                    wgt = (
                        float(np.clip(r["offer_change"] / sc, -2.0, 2.0))
                        if math.isfinite(sc) and sc > 0 and math.isfinite(r["offer_change"])
                        else math.nan
                    )
                    if math.isfinite(wgt) and wgt > 0:
                        arms.append(("S2", wgt))
                for name, wgt in arms:
                    cst = 4 * order_bp(model, wgt * DECISION_K)
                    stress = 2 * cst
                    events[name].append(
                        Event(
                            window=sample,
                            day=p.sessions[a],
                            side=1.0,
                            gross_bp=wgt * float(path.sum()),
                            cost_bp=cst,
                            stress_bp=stress,
                            info={"hold": j - a, "exit": p.sessions[j]},
                        )
                    )
                    led[name].iloc[a : j + 1] += wgt * path
                    led[name].iloc[a] -= cst / 2
                    led[name].iloc[j] -= cst / 2
        for k, evs in events.items():
            tot = math.fsum(e.net_bp for e in evs if e.window == sample)
            if not math.isclose(math.fsum(led[k].to_numpy()), tot, rel_tol=0, abs_tol=1e-9):
                msg = f"BILLREOP-1 {k} {sample}: daily and trade sums differ"
                raise AssertionError(msg)
            ledgers[k][sample] = led[k]
    diag = {
        "counts": counts,
        "eod_convention": conventions,
        "entry_spread_long_minus_short_bp_mean": {
            k: _mean(np.array(v)) for k, v in spreads.items()
        },
        "round_trip_bp_at_3k": 4 * order_bp(model, DECISION_K),
        "h1_gross_on_leg_average_yield_change": {k: level_beta(v) for k, v in level.items()},
    }
    return {"events": events, "ledgers": ledgers, "diag": diag}


# ---------------------------------------------------------------------------------------------
# Output
# ---------------------------------------------------------------------------------------------


def clean(x: Any) -> Any:
    """JSON-safe copy (NaN -> None, numpy scalars -> Python, dates -> ISO)."""
    if isinstance(x, Mapping):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, (list, tuple)):
        return [clean(v) for v in x]
    if isinstance(x, (np.floating, float)):
        return float(x) if math.isfinite(float(x)) else None
    if isinstance(x, (np.integer,)):
        return int(x)
    if isinstance(x, (np.bool_,)):
        return bool(x)
    if isinstance(x, (date, pd.Timestamp)):
        return x.isoformat()
    return x


TRIAL_METRICS: Final[tuple[tuple[str, str], ...]] = (
    ("events", "count"),
    ("gross_bp", "bp_per_event"),
    ("t_gross_event", "t"),
    ("round_trip_bp", "bp_per_event"),
    ("net_bp", "bp_per_event"),
    ("t_net_event", "t"),
    ("t_net_daily_floored", "t"),
    ("t_gate", "t"),
    ("stress_net_bp", "bp_per_event"),
    ("gross_over_rt", "ratio"),
    ("top5_share", "share"),
    ("net_ex_best5_bp", "bp_per_event"),
    ("daily_mean_bp", "bp_per_day"),
    ("usd_per_day", "usd_per_day"),
    ("sharpe_daily_ann", "sharpe"),
    ("val_mde_bp", "bp_per_event"),
)


def trial_rows(cid: str, card: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """Rows for ``trials.jsonl`` (finite values only, ruling 13)."""
    rows = []

    def add(sample: str, metric: str, value: Any, unit: str, n: int, note: str) -> None:
        v = float(value)
        if math.isfinite(v):
            rows.append(
                {
                    "candidate_id": cid,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": v,
                    "unit": unit,
                    "n_obs": int(n),
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok",
                    "note": note,
                }
            )

    for sample, st in card["stats"].items():
        for metric, unit in TRIAL_METRICS:
            v = st[metric]
            if v is None:
                continue
            add(sample, metric, v, unit, st["events"], f"{sample} window, USD 3k DV01, desk-v1")
    gates = card["l0"]
    for k in ("t_ge_2", "sign_2_of_3", "gross_ge_3x_rt", "val_mde_le_dev_net"):
        add(
            "development",
            f"l0_{k}",
            float(gates[k]),
            "pass",
            card["stats"]["development"]["events"],
            "L0 gate (PROCESS section 1)",
        )
    add(
        "development",
        "l0_pass",
        float(gates["verdict"].startswith("pass")),
        "pass",
        card["stats"]["development"]["events"],
        f"L0 verdict: {gates['verdict']}",
    )
    adm = card["admission"]
    for k, v in adm["checks"].items():
        smp = (
            "recent"
            if k.startswith("recent")
            else ("validation" if k.startswith("val") else "development")
        )
        add(
            smp,
            f"admit_{k}",
            float(v),
            "pass",
            card["stats"][smp]["events"],
            "book admission check",
        )
    add(
        "validation",
        "book_candidate",
        float(adm["book_candidate"]),
        "pass",
        card["stats"]["validation"]["events"],
        "book admission overall (batch 16 + recent net > 0)",
    )
    corr = adm["values"]["corr_eom1_dev_val"]
    if corr is not None:
        add(
            "validation",
            "corr_eom1_daily",
            corr,
            "corr",
            card["stats"]["development"]["events"] + card["stats"]["validation"]["events"],
            "daily ledger vs EOM-1 proxy, development and validation pooled",
        )
    return rows


def assemble(
    cid: str,
    events: Sequence[Event],
    ledgers: Mapping[str, pd.Series],
    windows: Mapping[str, tuple[Day, Day]],
    subperiods: Mapping[str, tuple[int, int]],
    val_years: float,
    eom: pd.Series,
) -> dict[str, Any]:
    """Statistics, L0 gates and admission of one candidate."""
    stats = {
        w: window_stats(
            [e for e in events if e.window == w],
            ledgers[w],
            window=windows[w],
            subperiods=subperiods,
            val_years=val_years,
        )
        for w in windows
    }
    return {
        "candidate_id": cid,
        "stats": stats,
        "l0": l0_gates(stats["development"]),
        "admission": admission(stats, ledgers, eom),
    }


def fut_ledgers(events: Sequence[Event], sessions: Sequence[Day]) -> dict[str, pd.Series]:
    """Futures daily ledgers per window on the root's settled sessions."""
    out = {}
    for w, (a, b) in FUT_WINDOWS.items():
        days = [d for d in sessions if a <= d <= b]
        out[w] = ledger_from_events([e for e in events if e.window == w], days)
    return out


def main() -> None:
    """Run the three cards and write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cal = load_calendars()
    costs = cost_models()
    defs = read_futures_defs()
    eom = eom1_series()
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "seal": SEAL.isoformat(),
        "cards": {},
        "diagnostics": {},
    }

    ex = run_exliq(cal, costs, defs)
    results["diagnostics"]["EXLIQ-1"] = ex["diag"]
    for arm, cid in (
        ("H1", "EXLIQ-1/H1/base"),
        ("S1", "EXLIQ-1/S1/monday"),
        ("S2", "EXLIQ-1/S2/sized"),
    ):
        evs = ex["events"][arm]
        results["cards"][cid] = assemble(
            cid, evs, fut_ledgers(evs, ex["sessions"]), FUT_WINDOWS, FUT_SUB, 4.0, eom
        )
    print("EXLIQ-1 done", flush=True)

    mg = run_margin(cal, costs, defs)
    results["diagnostics"]["MARGIN-1"] = mg["diag"]
    for arm, cid in (
        ("H1", "MARGIN-1/H1/oifall"),
        ("S1", "MARGIN-1/S1/oirise"),
        ("S2", "MARGIN-1/S2/pooled"),
    ):
        evs = mg["events"][arm]
        results["cards"][cid] = assemble(
            cid, evs, fut_ledgers(evs, mg["sessions"]), FUT_WINDOWS, FUT_SUB, 4.0, eom
        )
    print("MARGIN-1 done", flush=True)

    bl = run_billreop(costs)
    results["diagnostics"]["BILLREOP-1"] = bl["diag"]
    for arm, cid in (
        ("H1", "BILLREOP-1/H1/base"),
        ("S1", "BILLREOP-1/S1/preauction"),
        ("S2", "BILLREOP-1/S2/sized"),
    ):
        results["cards"][cid] = assemble(
            cid, bl["events"][arm], bl["ledgers"][arm], CASH_WINDOWS, CASH_SUB, 2.0, eom
        )
    print("BILLREOP-1 done", flush=True)

    for card in ("EXLIQ-1", "MARGIN-1", "BILLREOP-1"):
        ts = {
            cid: c["stats"]["development"]["t_gate"]
            for cid, c in results["cards"].items()
            if cid.startswith(card)
        }
        results["diagnostics"][card]["holm_dev"] = holm(ts)

    rows = []
    for cid, c in results["cards"].items():
        rows.extend(trial_rows(cid, c, code))
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {len(rows)} trial rows", flush=True)


if __name__ == "__main__":
    sys.exit(main())
