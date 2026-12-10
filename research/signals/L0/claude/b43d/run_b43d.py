# ruff: noqa: PLR0917
"""L0 batch 43 screen D (Claude, independent build): AUCSECT-1 and XSROOT-WF-1.

Binding text: ``research/signals/L0/batch_2026-12-09_b43_breadth2.md`` (common rules from
``batch_2026-12-08_b31_clocks.md``) and cards 4 and 7 of
``research/ideas/round42_2026-12-09/SCOUT_BREADTH.md``. The numbered rulings are in ``REPORT.md``
(written before any return was computed). Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b43d/run_b43d.py

Reads ZT, ZF, ZN, TN, ZB, UB one-minute bars (partitions ``year <= 2024``, sessions before
2025-01-01) and the inputs named in REPORT.md. Writes ``results.json`` and ``trials.jsonl`` next to
this file: aggregates only (no price level, no trade ledger, no desk-cost parameter).
"""

import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from itertools import pairwise
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.tree import DecisionTreeRegressor

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data.gsw import carry_rolldown_bp, load_gsw_curve
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series

type FloatArray = npt.NDArray[np.float64]
type Key = tuple[date, int, int]  # (session, clock minute, instrument id)

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261209"
TAG: Final = "b43d"
COST_ID: Final = "desk-v1"
NY: Final = ZoneInfo("America/New_York")
SEAL: Final = date(2025, 1, 1)
LAST_DAY: Final = date(2024, 12, 31)
FIRST_DAY: Final = date(2010, 6, 7)
K_UNIT: Final = 3.0  # USD k DV01 of one unit
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
TN_START: Final = date(2016, 1, 12)
BUYBACK_FROM: Final = date(2024, 5, 1)
DQ_EXCLUDE: Final = frozenset({date(2014, 10, 3)})
M1500: Final = 15 * 60
MARK_LOOKBACK: Final = 60  # minutes for the 15:00 mark (bars starting 14:00-14:59)
PRE_LOOKBACK: Final = 30
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (FIRST_DAY, date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), LAST_DAY),
}
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
DEV_YEARS: Final = ((date(2018, 12, 31) - FIRST_DAY).days + 1) / 365.25
VAL_YEARS: Final = 4.0
TICK: Final[dict[str, float]] = {
    "ZT": 1 / 128,
    "ZF": 1 / 128,
    "ZN": 1 / 64,
    "TN": 1 / 64,
    "ZB": 1 / 32,
    "UB": 1 / 32,
}
USD_PER_DV01BP: Final[dict[str, float]] = {r: (20.0 if r == "ZT" else 10.0) for r in ROOTS}
FEE_USD_SIDE: Final = 1.25
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MIN_DEV_TRADES: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5
CENTRE: Final[dict[str, str | None]] = {
    "2-Year": "ZT",
    "3-Year": None,
    "5-Year": "ZF",
    "7-Year": "ZN",
    "10-Year": "TN",
    "20-Year": "ZB",
    "30-Year": "UB",
}
# XSROOT-WF-1
GRADE_SHORT_MONTHS: Final[dict[str, int]] = {
    "ZT": 21,
    "ZF": 50,
    "ZN": 78,
    "TN": 113,
    "ZB": 180,
    "UB": 300,
}
TFF_CODE: Final[dict[str, str]] = {
    "ZT": "042601",
    "ZF": "044601",
    "ZN": "043602",
    "TN": "043607",
    "ZB": "020601",
    "UB": "020604",
}
FEATURES: Final = (
    "carry_roll",
    "value",
    "mom4",
    "mom13",
    "mom52",
    "auction_next",
    "oi_chg4",
    "tff_levnet",
    "irr_sofr",
    "ctd_switch",
)
EMBARGO_DAYS: Final = 35
HP_TRAIN_END: Final = date(2015, 1, 1)
HP_VAL_YEARS: Final = (2015, 2016)
TEST_YEARS: Final = tuple(range(2013, 2025))
DECISION_YEARS: Final = tuple(range(2019, 2025))
INFO_YEARS: Final = tuple(range(2013, 2019))
ALPHAS: Final = (1.0, 10.0, 100.0, 1000.0, 10000.0)
DEPTHS: Final = (1, 2, 3)
LEAVES: Final = (50, 100, 200)
N_PLACEBO: Final = 100
SEED: Final = 20261209
WF_SHARPE: Final = 0.7
WF_T: Final = 2.0
WF_YEARS_POS: Final = 4
CODE_HASH: Final = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
OUTRIGHT_RE: Final = "^{root}[FGHJKMNQUVXZ][0-9]$"


class SealError(AssertionError):
    """Raised when anything dated on or after 2025-01-01 would be used."""


def check_seal(days: Iterable[date | datetime | pd.Timestamp], what: str) -> date | None:
    """Raise when a date is on or after the seal; return the latest date (None if empty)."""
    latest: date | None = None
    for d in days:
        dd = d.date() if isinstance(d, (datetime, pd.Timestamp)) else d
        if dd >= SEAL:
            msg = f"{what}: {dd} is on or after the seal {SEAL}"
            raise SealError(msg)
        latest = dd if latest is None or dd > latest else latest
    return latest


def window_of(d: date) -> str | None:
    """Window name of a date (None outside every window)."""
    for name, (lo, hi) in WINDOWS.items():
        if lo <= d <= hi:
            return name
    return None


# ---------------------------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------------------------


def _con() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    return con


def load_rolls() -> pd.DataFrame:
    """Front contract per (root, session), 2010-06-07..2024-12-31 (R2, R4)."""
    sql = """
        SELECT root, CAST(session_date AS DATE) AS session_date, CAST(front_id AS BIGINT) AS iid
        FROM read_parquet($p) WHERE root IN ('ZT','ZF','ZN','TN','ZB','UB')
        AND session_date BETWEEN $d0 AND $d1 AND front_id IS NOT NULL
    """
    with _con() as con:
        df = con.execute(
            sql,
            {"p": str(DATA_DIR / "ref/v1/rolls_volume.parquet"), "d0": FIRST_DAY, "d1": LAST_DAY},
        ).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    df = df.loc[(df["root"] != "TN") | (df["session_date"] >= TN_START)]
    return df.reset_index(drop=True)


_MARK_SQL: Final = """
WITH b AS (
    SELECT session_date, instrument_id, ts_event, close,
        hour(timezone('America/New_York', ts_event)) * 60
            + minute(timezone('America/New_York', ts_event)) AS m
    FROM read_parquet($path, hive_partitioning = true)
    WHERE year BETWEEN 2010 AND 2024 AND session_date BETWEEN $d0 AND $d1 AND volume > 0
        AND regexp_matches(symbol, $re)
        AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
)
SELECT c.session_date, c.clock, CAST(b.instrument_id AS BIGINT) AS iid,
    arg_max(b.close, b.ts_event) AS px, max(b.ts_event) AS bar_ts
FROM b JOIN clocks c ON b.session_date = c.session_date AND b.m >= c.lo AND b.m < c.hi
GROUP BY ALL
"""


def load_marks(root: str, clocks: pd.DataFrame) -> pd.DataFrame:
    """Marks of every outright contract of ``root`` at the requested (session, clock) rows (R3).

    ``clocks`` has ``session_date`` (date), ``clock`` (minute of the NY day), ``lo`` and ``hi``
    (bar-start window, minutes, ``lo <= start < hi``).
    """
    path = DATA_DIR / "norm/v1/ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    with _con() as con:
        con.register("clocks", clocks)
        df = con.execute(
            _MARK_SQL,
            {
                "path": str(path),
                "d0": FIRST_DAY - timedelta(days=10),
                "d1": LAST_DAY,
                "re": OUTRIGHT_RE.format(root=root),
            },
        ).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    check_seal(df["session_date"], f"{root} marks")
    return df


def load_gsw() -> pd.DataFrame:
    """GSW curve rows dated before the seal (R1: cut right after parsing)."""
    g = load_gsw_curve()
    return g.loc[g["date"] < pd.Timestamp(SEAL, tz="UTC")].reset_index(drop=True)


def load_auctions() -> pd.DataFrame:
    """Nominal coupon auctions 2010-06-07..2024-12-31 with closing minute (A1, A3)."""
    a = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)
    a["auction_date"] = pd.to_datetime(a["auction_date"]).dt.date
    a = a.loc[a["auction_date"] < SEAL]
    a = a.loc[
        (a["inflation_index_security"] == "No")
        & (a["floating_rate"] == "No")
        & (a["auction_date"] >= FIRST_DAY)
    ]
    close = pd.to_datetime(a["closing_time_comp"], format="%I:%M %p")
    a = a.assign(close_min=(close.dt.hour * 60 + close.dt.minute).astype(int))
    return a[["auction_date", "original_security_term", "reopening", "close_min"]].reset_index(
        drop=True
    )


def load_fomc() -> list[date]:
    """Scheduled FOMC statement dates before the seal (A4)."""
    f = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    f["date"] = pd.to_datetime(f["date"]).dt.date
    return sorted(d for d, s in zip(f["date"], f["scheduled"], strict=True) if s == 1 and d < SEAL)


def load_buybacks() -> set[date]:
    """Buyback operation dates 2024-05-01..2024-12-31 (R7)."""
    b = pd.read_csv(DATA_DIR / "ops" / "tsy_buybacks.csv", comment="#")
    d = pd.to_datetime(b["operation_date"]).dt.date
    return {x for x in d if BUYBACK_FROM <= x < SEAL}


def load_costs() -> dict[str, desk_cost.DeskCost]:
    """desk-v1 per root (R6; never printed)."""
    table = desk_cost.load()
    return {r: table[r] for r in ROOTS}


@dataclass(slots=True)
class CostBook:
    """Per-order desk-v1 cost in bp of the 3k unit, with clip counts."""

    models: Mapping[str, desk_cost.DeskCost]
    clips: dict[str, int] = field(default_factory=lambda: defaultdict(int))

    def order_bp(self, root: str, share: float) -> float:
        """Cost of one order of DV01 share ``share`` (bp of the USD 3k unit)."""
        s = abs(share)
        if s == 0:
            return 0.0
        m = self.models[root]
        k = s * K_UNIT
        kc = min(max(k, m.dv01_min_k), m.dv01_max_k)
        if kc != k:
            self.clips[root] += 1
        return s * m.order_cost_bp(kc)


def stress_order_bp(root: str, share: float, dv01_bp: float) -> float:
    """One tick plus USD 1.25 per contract, one order of DV01 share ``share`` (bp of unit)."""
    s = abs(share)
    tick_bp = TICK[root] * 100.0 / dv01_bp
    fee_bp = FEE_USD_SIDE / (USD_PER_DV01BP[root] * dv01_bp)
    return s * (tick_bp + fee_bp)


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    x = np.asarray(x, dtype=float)
    t = x.size
    xc = x - x.mean()
    s = float(xc @ xc) / t
    for k in range(1, min(lag, t - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1.0)) * float(xc[k:] @ xc[:-k]) / t
    return math.sqrt(max(s, 0.0) / t)


def floored_t(x: FloatArray, lags: Sequence[int] = (10, 21)) -> float:
    """Mean / max(iid, NW lags) SE (R8)."""
    x = np.asarray(x, dtype=float)
    if x.size < 3 or not np.any(x):
        return float("nan")
    se = max(float(np.std(x, ddof=1)) / math.sqrt(x.size), *(nw_se(x, k) for k in lags))
    return float(x.mean() / se) if se > 0 else float("nan")


def sharpe(x: FloatArray, per_year: float) -> float:
    """Annualised Sharpe of a periodic series."""
    x = np.asarray(x, dtype=float)
    if x.size < 3:
        return float("nan")
    sd = float(np.std(x, ddof=1))
    return float(x.mean() / sd * math.sqrt(per_year)) if sd > 0 else float("nan")


def p_two(t: float) -> float:
    """Two-sided normal p-value."""
    if not math.isfinite(t):
        return float("nan")
    return 2.0 * (1.0 - NormalDist().cdf(abs(t)))


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted((p if math.isfinite(p) else 1.0, k) for k, p in ps.items())
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def fin(x: float | None) -> float | None:
    """Rounded float, None when missing or not finite."""
    if x is None:
        return None
    x = float(x)
    return round(x, 6) if math.isfinite(x) else None


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN if either is constant)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.size < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


# ---------------------------------------------------------------------------------------------
# Calendar helpers
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Calendar:
    """Session list with index lookup."""

    days: tuple[date, ...]

    def index(self, d: date) -> int | None:
        """Position of a session (None when it is not a session)."""
        i = int(np.searchsorted(np.array(self.days, dtype="datetime64[D]"), np.datetime64(d)))
        return i if i < len(self.days) and self.days[i] == d else None

    def month_end_last2(self) -> set[date]:
        """The last two sessions of every calendar month."""
        out: set[date] = set()
        by_month: dict[tuple[int, int], list[date]] = defaultdict(list)
        for d in self.days:
            by_month[d.year, d.month].append(d)
        for ds in by_month.values():
            out.update(ds[-2:])
        return out

    def around(self, events: Iterable[date], before: int, after: int) -> set[date]:
        """Sessions T-before..T+after of each event date that is a session."""
        out: set[date] = set()
        for e in events:
            i = self.index(e)
            if i is None:
                continue
            lo, hi = max(i - before, 0), min(i + after, len(self.days) - 1)
            out.update(self.days[lo : hi + 1])
        return out


# ---------------------------------------------------------------------------------------------
# Prices
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True)
class Prices:
    """Marks keyed by (session, clock, instrument), fronts and DV01 by (root, session)."""

    px: dict[Key, float]
    front: dict[tuple[str, date], int]
    dv01: dict[tuple[str, date], float]
    root_of: dict[int, str]

    def get(self, d: date, clock: int, iid: int) -> float | None:
        """Mark or None."""
        return self.px.get((d, clock, iid))


# ---------------------------------------------------------------------------------------------
# AUCSECT-1
# ---------------------------------------------------------------------------------------------


def listed_roots(entry: date) -> tuple[str, ...]:
    """Listed roots in curve order on the entry session (A2)."""
    return ROOTS if entry >= TN_START else tuple(r for r in ROOTS if r != "TN")


def centre_root(term: str, entry: date) -> str | None:
    """Centre root of an auction tenor (A1)."""
    c = CENTRE.get(term)
    if c == "TN" and entry < TN_START:
        return "ZN"
    return c


def fly_legs(centre: str, entry: date) -> list[tuple[str, float]]:
    """Signed DV01 shares of the H1 fly: short centre, long neighbours (A2)."""
    order = listed_roots(entry)
    i = order.index(centre)
    nbrs = [order[j] for j in (i - 1, i + 1) if 0 <= j < len(order)]
    w = 1.0 / len(nbrs)
    return [(centre, -1.0), *((n, w) for n in nbrs)]


@dataclass(frozen=True, slots=True, kw_only=True)
class EventSpec:
    """One auction event of one arm."""

    t: date
    term: str
    centre: str
    entry: tuple[date, int]
    exit: tuple[date, int]
    legs: tuple[tuple[str, float], ...]  # signed DV01 shares


def event_specs(
    auctions: pd.DataFrame, cal: Calendar, arm: str, counts: dict[str, int]
) -> list[EventSpec]:
    """Schedule every auction of ``arm`` (H1 pre or H2 post) on the calendar (A1-A3)."""
    out: list[EventSpec] = []
    for t, term, cmin in zip(
        auctions["auction_date"],
        auctions["original_security_term"],
        auctions["close_min"],
        strict=True,
    ):
        i = cal.index(t)
        if i is None:
            counts["auction_not_session"] += 1
            continue
        if arm == "H1":
            if i - 3 < 0:
                counts["outside_calendar"] += 1
                continue
            entry = (cal.days[i - 3], M1500)
            exit_ = (t, int(cmin) - 5)
        else:
            if i + 2 >= len(cal.days):
                counts["outside_calendar"] += 1
                continue
            entry = (t, int(cmin) + 5)
            exit_ = (cal.days[i + 2], M1500)
        c = centre_root(term, entry[0])
        if c is None:
            counts["skipped_3y"] += 1
            continue
        legs = fly_legs(c, entry[0])
        if arm == "H2":
            legs = [(r, -s) for r, s in legs]
        out.append(EventSpec(t=t, term=term, centre=c, entry=entry, exit=exit_, legs=tuple(legs)))
    return out


def excluded_reason(
    spec: EventSpec, cal: Calendar, month_end: set[date], fomc: set[date], buyback: set[date]
) -> str | None:
    """Reason an event is dropped (A4), else None."""
    i0, i1 = cal.index(spec.entry[0]), cal.index(spec.exit[0])
    if i0 is None or i1 is None:
        return "outside_calendar"
    span = set(cal.days[i0 : i1 + 1])
    if span & month_end:
        return "month_end"
    if span & fomc:
        return "fomc"
    if span & buyback:
        return "buyback"
    return None


@dataclass(slots=True)
class EventResult:
    """Per-event outcome with its daily bookings."""

    spec: EventSpec
    gross: float
    daily_gross: dict[date, float]
    orders: list[tuple[Key, str, float]]  # (key, root, signed share)
    stress: float
    cost: float = 0.0
    cost_rt_unnetted: float = 0.0
    cost_by_day: dict[date, float] = field(default_factory=dict)


def mark_points(spec: EventSpec, cal: Calendar) -> list[tuple[date, int]]:
    """Entry, every 15:00 mark strictly inside the hold, exit (A3)."""
    i0, i1 = cal.index(spec.entry[0]), cal.index(spec.exit[0])
    assert i0 is not None
    assert i1 is not None
    pts = [spec.entry]
    for d in cal.days[i0 : i1 + 1]:
        p = (d, M1500)
        if spec.entry < p < spec.exit:
            pts.append(p)
    pts.append(spec.exit)
    return pts


def evaluate_event(spec: EventSpec, cal: Calendar, prices: Prices) -> EventResult | None:
    """Gross P&L of one fly on the entry-front contracts (R4, R5), None if a mark is missing."""
    pts = mark_points(spec, cal)
    daily: dict[date, float] = defaultdict(float)
    orders: list[tuple[Key, str, float]] = []
    stress = 0.0
    total = 0.0
    for root, share in spec.legs:
        iid = prices.front.get((root, spec.entry[0]))
        dv = prices.dv01.get((root, spec.entry[0]))
        if iid is None or dv is None or not math.isfinite(dv):
            return None
        p0 = prices.get(spec.entry[0], spec.entry[1], iid)
        p1 = prices.get(spec.exit[0], spec.exit[1], iid)
        if p0 is None or p1 is None:
            return None
        last = p0
        for d, clk in pts[1:]:
            p = p1 if (d, clk) == spec.exit else prices.get(d, clk, iid)
            if p is None:
                continue  # intermediate mark missing: the move books on the next mark
            g = share * (p - last) * 100.0 / dv
            daily[d] += g
            total += g
            last = p
        orders.append(((spec.entry[0], spec.entry[1], iid), root, share))
        orders.append(((spec.exit[0], spec.exit[1], iid), root, -share))
        stress += 2.0 * stress_order_bp(root, share, dv)
    return EventResult(
        spec=spec, gross=total, daily_gross=dict(daily), orders=orders, stress=stress
    )


def apply_netted_costs(results: Sequence[EventResult], book: CostBook) -> None:
    """Net orders per (session, clock, contract), cost them, share costs back (A5)."""
    net: dict[Key, float] = defaultdict(float)
    gross_abs: dict[Key, float] = defaultdict(float)
    root_of: dict[Key, str] = {}
    for r in results:
        for key, root, s in r.orders:
            net[key] += s
            gross_abs[key] += abs(s)
            root_of[key] = root
    key_cost = {k: book.order_bp(root_of[k], v) for k, v in net.items()}
    for r in results:
        cost = 0.0
        by_day: dict[date, float] = defaultdict(float)
        rt = 0.0
        for key, root, s in r.orders:
            share = abs(s) / gross_abs[key] if gross_abs[key] > 0 else 0.0
            c = key_cost[key] * share
            cost += c
            by_day[key[0]] += c
            rt += book.order_bp(root, s)
        r.cost = cost
        r.cost_by_day = dict(by_day)
        r.cost_rt_unnetted = rt


def daily_array(results: Sequence[EventResult], days: Sequence[date], kind: str) -> FloatArray:
    """Daily gross or net P&L on ``days`` (R8)."""
    pos = {d: i for i, d in enumerate(days)}
    out = np.zeros(len(days))
    for r in results:
        for d, g in r.daily_gross.items():
            if d in pos:
                out[pos[d]] += g
        if kind == "net":
            for d, c in r.cost_by_day.items():
                if d in pos:
                    out[pos[d]] -= c
    return out


def daily_stress_array(results: Sequence[EventResult], days: Sequence[date]) -> FloatArray:
    """Daily P&L under the tick stress (half the stress on entry, half on exit)."""
    pos = {d: i for i, d in enumerate(days)}
    out = daily_array(results, days, "gross")
    for r in results:
        for d in (r.spec.entry[0], r.spec.exit[0]):
            if d in pos:
                out[pos[d]] -= r.stress / 2.0
    return out


def event_window_stats(
    results: Sequence[EventResult], days: Sequence[date], eom: FloatArray | None = None
) -> dict[str, Any]:
    """Every per-window aggregate of one arm (R8, A6)."""
    n = len(results)
    gross = np.array([r.gross for r in results])
    net = np.array([r.gross - r.cost for r in results])
    rt = np.array([r.cost_rt_unnetted for r in results])
    stress = np.array([r.gross - r.stress for r in results])
    dn = daily_array(results, days, "net")
    dg = daily_array(results, days, "gross")
    ds = daily_stress_array(results, days)
    years = np.array([r.spec.t.year for r in results])
    out: dict[str, Any] = {
        "events": n,
        "sessions": len(days),
        "gross_bp_per_event": fin(gross.mean()) if n else None,
        "net_bp_per_event": fin(net.mean()) if n else None,
        "net_sd_bp": fin(net.std(ddof=1)) if n > 1 else None,
        "gross_over_round_trip": fin(gross.mean() / rt.mean()) if n and rt.mean() > 0 else None,
        "netting_saving_share": fin(1.0 - sum(r.cost for r in results) / rt.sum())
        if n and rt.sum() > 0
        else None,
        "tick_stress_net_bp_per_event": fin(stress.mean()) if n else None,
        "daily_net_floored_t": fin(floored_t(dn)),
        "daily_gross_floored_t": fin(floored_t(dg)),
        "daily_stress_floored_t": fin(floored_t(ds)),
        "daily_net_sharpe_ann": fin(sharpe(dn, 252.0)),
        "event_net_iid_t": fin(net.mean() / (net.std(ddof=1) / math.sqrt(n))) if n > 2 else None,
        "hit_rate": fin(float(np.mean(net > 0))) if n else None,
        "net_sum_bp": fin(net.sum()),
    }
    total = float(net.sum())
    top5 = float(np.sort(net)[::-1][:BEST_N].sum()) if n else 0.0
    out["top5_event_share_of_net"] = fin(top5 / total) if n and total != 0 else None
    by_year: dict[str, Any] = {}
    for y in sorted(set(years.tolist())):
        m = years == y
        by_year[str(y)] = {
            "events": int(m.sum()),
            "net_bp_per_event": fin(net[m].mean()),
            "net_sum_bp": fin(net[m].sum()),
        }
    out["by_year"] = by_year
    shares = (
        [float(net[years == y].sum()) / total for y in set(years.tolist())] if total > 0 else []
    )
    out["max_year_share_of_net"] = fin(max(shares)) if shares else None
    order = np.argsort(dn)[::-1][:BEST_N]
    rest = np.delete(dn, order)
    out["net_ex_best5_sessions_sum_bp"] = fin(rest.sum())
    by_centre: dict[str, Any] = {}
    for c in ROOTS:
        m = np.array([r.spec.centre == c for r in results], dtype=bool)
        if m.any():
            by_centre[c] = {"events": int(m.sum()), "net_bp_per_event": fin(net[m].mean())}
    out["by_centre"] = by_centre
    if eom is not None:
        out["corr_eom1_proxy"] = fin(corr(dn, eom))
    return out


def subperiod_stats(results: Sequence[EventResult]) -> dict[str, Any]:
    """Development sub-period mean net per event."""
    out: dict[str, Any] = {}
    for name, (a, b) in SUBPERIODS.items():
        net = [r.gross - r.cost for r in results if a <= r.spec.t.year <= b]
        out[name] = {"events": len(net), "net_bp_per_event": fin(np.mean(net)) if net else None}
    return out


def l0_gate(dev: Mapping[str, Any], subs: Mapping[str, Any]) -> dict[str, Any]:
    """L0 gate on development (A6)."""
    n = int(dev["events"])
    net, sd, ratio, t = (
        dev["net_bp_per_event"],
        dev["net_sd_bp"],
        dev["gross_over_round_trip"],
        dev["daily_net_floored_t"],
    )
    n_val = n / DEV_YEARS * VAL_YEARS
    mde = 2.0 * sd / math.sqrt(n_val) if sd is not None and n_val > 0 else None
    pos_sub = sum(
        1 for v in subs.values() if v["net_bp_per_event"] is not None and v["net_bp_per_event"] > 0
    )
    rules = {
        "dev_events_ge_100": n >= MIN_DEV_TRADES,
        "floored_t_ge_2": t is not None and t >= T_GATE,
        "subperiods_2_of_3": pos_sub >= 2,
        "gross_ge_3x_round_trip": ratio is not None and ratio >= GROSS_MULTIPLE,
        "val_mde_le_dev_net": mde is not None and net is not None and mde <= net,
    }
    return {
        "rules": rules,
        "validation_mde_bp_per_event": fin(mde),
        "positive_subperiods": pos_sub,
        "pass": all(rules.values()),
    }


def admission(stats: Mapping[str, Mapping[str, Any]], corr_eom: float) -> dict[str, Any]:
    """Batch 16 book admission on development and validation plus recent net > 0 (A6)."""
    dev, val, rec = stats["development"], stats["validation"], stats["recent"]

    def pos(x: Any) -> bool:
        return x is not None and x > 0

    rules = {
        "dev_net_gt_0": pos(dev["net_bp_per_event"]),
        "val_net_gt_0": pos(val["net_bp_per_event"]),
        "dev_floored_t_ge_1": dev["daily_net_floored_t"] is not None
        and dev["daily_net_floored_t"] >= ADMIT_T,
        "dev_ex_best5_gt_0": pos(dev["net_ex_best5_sessions_sum_bp"]),
        "val_ex_best5_gt_0": pos(val["net_ex_best5_sessions_sum_bp"]),
        "dev_max_year_share_le_40pct": dev["max_year_share_of_net"] is not None
        and dev["max_year_share_of_net"] <= ADMIT_DEV_SHARE,
        "val_max_year_share_le_60pct": val["max_year_share_of_net"] is not None
        and val["max_year_share_of_net"] <= ADMIT_VAL_SHARE,
        "abs_corr_eom1_lt_0_3": math.isfinite(corr_eom) and abs(corr_eom) < ADMIT_CORR,
        "recent_net_gt_0": pos(rec["net_bp_per_event"]),
    }
    return {
        "rules": rules,
        "corr_eom1_dev_val": fin(corr_eom),
        "book_candidate": all(rules.values()),
    }


def eom_proxy(cal: Calendar, prices: Prices) -> FloatArray:
    """EOM-1 H1 proxy: long ZN (front at E-3) 15:00 E-3 to 15:00 E, daily gross (A6)."""
    out = np.zeros(len(cal.days))
    by_month: dict[tuple[int, int], list[int]] = defaultdict(list)
    for i, d in enumerate(cal.days):
        by_month[d.year, d.month].append(i)
    for idx in by_month.values():
        e = idx[-1]
        if e - 3 < 0:
            continue
        d0 = cal.days[e - 3]
        iid = prices.front.get(("ZN", d0))
        dv = prices.dv01.get(("ZN", d0))
        last = prices.get(d0, M1500, iid) if iid is not None else None
        if last is None or dv is None:
            continue
        for j in range(e - 2, e + 1):
            p = prices.get(cal.days[j], M1500, iid)
            if p is None:
                continue
            out[j] += (p - last) * 100.0 / dv
            last = p
    return out


def run_aucsect(
    auctions: pd.DataFrame,
    cal: Calendar,
    prices: Prices,
    book: CostBook,
    fomc_days: set[date],
    buyback: set[date],
) -> dict[str, Any]:
    """Both arms of AUCSECT-1 over the three windows."""
    month_end = cal.month_end_last2()
    eom = eom_proxy(cal, prices)
    out: dict[str, Any] = {}
    for arm in ("H1", "H2"):
        counts: dict[str, int] = defaultdict(int)
        specs = event_specs(auctions, cal, arm, counts)
        kept: list[EventResult] = []
        for s in specs:
            why = excluded_reason(s, cal, month_end, fomc_days, buyback)
            if why is not None:
                counts[why] += 1
                continue
            res = evaluate_event(s, cal, prices)
            if res is None:
                counts["missing_mark"] += 1
                continue
            kept.append(res)
        counts["scheduled"] = len(specs)
        counts["kept"] = len(kept)
        apply_netted_costs(kept, book)
        stats: dict[str, Any] = {}
        win_days: dict[str, list[int]] = {}
        for name, (lo, hi) in WINDOWS.items():
            idx = [i for i, d in enumerate(cal.days) if lo <= d <= hi]
            win_days[name] = idx
            days = [cal.days[i] for i in idx]
            sel = [r for r in kept if lo <= r.spec.t <= hi]
            stats[name] = event_window_stats(sel, days, eom[idx])
        dv_idx = win_days["development"] + win_days["validation"]
        dv_days = [cal.days[i] for i in dv_idx]
        dv_sel = [
            r for r in kept if WINDOWS["development"][0] <= r.spec.t <= WINDOWS["validation"][1]
        ]
        corr_eom = corr(daily_array(dv_sel, dv_days, "net"), eom[dv_idx])
        dev_sel = [r for r in kept if window_of(r.spec.t) == "development"]
        subs = subperiod_stats(dev_sel)
        out[arm] = {
            "counts": dict(sorted(counts.items())),
            "windows": stats,
            "subperiods": subs,
            "l0": l0_gate(stats["development"], subs),
            "admission": admission(stats, corr_eom),
        }
    p_h2 = p_two(out["H2"]["windows"]["development"]["daily_net_floored_t"] or float("nan"))
    out["H2"]["holm_p_dev"] = fin(holm({"H2": p_h2})["H2"])
    out["decision"] = {
        "l0_pass": out["H1"]["l0"]["pass"],
        "book_candidate": out["H1"]["admission"]["book_candidate"],
        "card_pass": out["H1"]["l0"]["pass"] and out["H1"]["admission"]["book_candidate"],
    }
    out["cost_clips"] = dict(book.clips)
    return out


# ---------------------------------------------------------------------------------------------
# XSROOT-WF-1: weekly panel
# ---------------------------------------------------------------------------------------------


def rebalance_dates(cal: Calendar, prices: Prices) -> list[date]:
    """Last session of each calendar week with a ZN front 15:00 mark (X1)."""
    by_week: dict[tuple[int, int], date] = {}
    for d in cal.days:
        iid = prices.front.get(("ZN", d))
        if iid is None or prices.get(d, M1500, iid) is None:
            continue
        by_week[d.isocalendar()[:2]] = d
    return sorted(by_week.values())


def weekly_returns(
    cal: Calendar, prices: Prices, rebal: Sequence[date], buyback: set[date]
) -> tuple[pd.DataFrame, pd.DataFrame, dict[str, int]]:
    """Weekly long returns per root (full, and with buyback sessions zeroed), indexed by entry.

    Row k = the week entered at ``rebal[k]`` and exited at ``rebal[k+1]`` (R4, R5, R7).
    """
    full = pd.DataFrame(np.nan, index=pd.Index(rebal[:-1], name="entry"), columns=list(ROOTS))
    traded = full.copy()
    counts: dict[str, int] = defaultdict(int)
    for k in range(len(rebal) - 1):
        d0, d1 = rebal[k], rebal[k + 1]
        i0, i1 = cal.index(d0), cal.index(d1)
        assert i0 is not None
        assert i1 is not None
        for root in ROOTS:
            if root == "TN" and d0 < TN_START:
                continue
            iid = prices.front.get((root, d0))
            dv = prices.dv01.get((root, d0))
            if iid is None or dv is None:
                counts["no_front"] += 1
                continue
            last = prices.get(d0, M1500, iid)
            p_exit = prices.get(d1, M1500, iid)
            if last is None or p_exit is None:
                counts[f"missing_mark_{root}"] += 1
                continue
            tot = 0.0
            trd = 0.0
            for d in cal.days[i0 + 1 : i1 + 1]:
                p = prices.get(d, M1500, iid)
                if p is None:
                    continue
                g = (p - last) * 100.0 / dv
                tot += g
                if d not in buyback:
                    trd += g
                else:
                    counts["buyback_session_zeroed"] += 1
                last = p
            full.loc[d0, root] = tot
            traded.loc[d0, root] = trd
    return full, traded, dict(counts)


def centred_rank(frame: pd.DataFrame) -> pd.DataFrame:
    """Cross-sectional centred rank in [-0.5, 0.5] per row; NaN -> 0 (X2)."""
    r = frame.rank(axis=1, method="average")
    m = frame.notna().sum(axis=1)
    denom = (m - 1).where(m > 1)
    out = r.sub(1.0).div(denom, axis=0).sub(0.5)
    return out.fillna(0.0)


def momentum(ret: pd.DataFrame, n: int) -> pd.DataFrame:
    """Sum of the last ``n`` weekly long returns known at each rebalance (all present).

    ``ret`` is indexed by exit date (the week's return is known at its exit's 15:00 mark).
    """
    return ret.rolling(n, min_periods=n).sum()


def value(ret: pd.DataFrame, n: int = 52, min_n: int = 26) -> pd.DataFrame:
    """Chained yield index minus its mean over the last ``n`` rebalances (X2.2).

    ``ret`` is indexed by exit date; the yield index is minus the cumulative long return.
    """
    y = -ret.fillna(0.0).cumsum().where(ret.notna())
    return y - y.rolling(n, min_periods=min_n).mean()


def cutoff_utc(d: date) -> pd.Timestamp:
    """15:00 New York of session ``d`` as a UTC timestamp."""
    return pd.Timestamp(datetime.combine(d, time(15, 0)), tz=NY).tz_convert("UTC")


def asof_values(
    known: pd.DataFrame, dates: Sequence[date], value_cols: Sequence[str]
) -> pd.DataFrame:
    """Latest row of ``known`` (columns ``known_at`` UTC, values) at or before each cutoff."""
    k = known.dropna(subset=["known_at"]).sort_values("known_at").reset_index(drop=True)
    k = k.assign(known_at=pd.to_datetime(k["known_at"], utc=True).astype("datetime64[ns, UTC]"))
    cut = pd.DataFrame({"cut": [cutoff_utc(d) for d in dates], "d": list(dates)})
    cut = cut.assign(cut=cut["cut"].astype("datetime64[ns, UTC]"))
    m = pd.merge_asof(
        cut.sort_values("cut"),
        k,
        left_on="cut",
        right_on="known_at",
        direction="backward",
        allow_exact_matches=True,
    )
    return m.set_index("d")[list(value_cols)]


def gsw_carry(gsw: pd.DataFrame, dates: Sequence[date]) -> pd.DataFrame:
    """Carry and roll-down per root from the latest GSW row available by the cutoff (X2.1)."""
    out = {}
    g = gsw.dropna(subset=["BETA0"]).reset_index(drop=True)
    for root, months in GRADE_SHORT_MONTHS.items():
        cr = carry_rolldown_bp(g, months / 12.0, 12.0 / 52.0)
        known = pd.DataFrame({"known_at": g["available_at"], "v": cr.to_numpy()})
        out[root] = asof_values(known, dates, ["v"])["v"]
    return pd.DataFrame(out)


def auction_next(auctions: pd.DataFrame, rebal: Sequence[date]) -> pd.DataFrame:
    """1 when an auction of the root's tenor falls in the coming hold week (X2.6)."""
    rows = []
    for k in range(len(rebal) - 1):
        d0, d1 = rebal[k], rebal[k + 1]
        win = auctions.loc[(auctions["auction_date"] > d0) & (auctions["auction_date"] <= d1)]
        hit = dict.fromkeys(ROOTS, 0.0)
        for term in win["original_security_term"]:
            c = CENTRE.get(term)
            if c is None:
                continue
            if c == "TN" and d0 < TN_START:
                c = "ZN"
            hit[c] = 1.0
        rows.append(hit)
    return pd.DataFrame(rows, index=list(rebal[:-1]))


def load_oi(dates: Sequence[date]) -> pd.DataFrame:
    """Total outright open interest per root known by each cutoff (X2.7)."""
    out = {}
    for root in ROOTS:
        sql = """
            SELECT trade_date, sum(open_interest) AS oi, max(open_interest_at) AS known_at
            FROM read_parquet($p)
            WHERE trade_date <= $d1 AND open_interest IS NOT NULL AND open_interest_at IS NOT NULL
                AND open_interest_at < $seal AND regexp_matches(symbol, $re)
            GROUP BY trade_date ORDER BY trade_date
        """
        with _con() as con:
            df = con.execute(
                sql,
                {
                    "p": str(DATA_DIR / "ref/v1/daily_stats" / f"root={root}" / "*.parquet"),
                    "d1": LAST_DAY,
                    "seal": pd.Timestamp(SEAL, tz="UTC").to_pydatetime(),
                    "re": OUTRIGHT_RE.format(root=root),
                },
            ).df()
        if root == "TN":
            df = df.loc[pd.to_datetime(df["trade_date"]).dt.date >= TN_START]
        check_seal(pd.to_datetime(df["trade_date"]).dt.date, f"{root} open interest")
        df["known_at"] = pd.to_datetime(df["known_at"], utc=True)
        out[root] = asof_values(df[["known_at", "oi"]], dates, ["oi"])["oi"]
    return pd.DataFrame(out)


def load_tff(dates: Sequence[date]) -> pd.DataFrame:
    """Leveraged-money net / OI per root, futures-only, known by each cutoff (X2.8)."""
    sql = """
        SELECT contract_code, report_date, available_at AS known_at,
            (lev_money_long_contracts - lev_money_short_contracts) / open_interest_contracts AS v
        FROM read_parquet($p, hive_partitioning = true)
        WHERE year <= 2024 AND report_type = 'futures_only' AND available_at < $seal
            AND report_date < $seal
    """
    with _con() as con:
        df = con.execute(
            sql,
            {
                "p": str(DATA_DIR / "positioning/cftc_tff/**/*.parquet"),
                "seal": pd.Timestamp(SEAL, tz="UTC").to_pydatetime(),
            },
        ).df()
    df["known_at"] = pd.to_datetime(df["known_at"], utc=True)
    check_seal(pd.to_datetime(df["known_at"]), "TFF")
    out = {}
    for root, code in TFF_CODE.items():
        sub = df.loc[df["contract_code"] == code, ["known_at", "v"]]
        out[root] = asof_values(sub, dates, ["v"])["v"]
    res = pd.DataFrame(out)
    tn_before = [d < TN_START for d in res.index]
    res.loc[tn_before, "TN"] = np.nan
    return res


def load_basis(dates: Sequence[date]) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Front CTD implied repo minus SOFR and a 5-session CTD-switch flag (X2.9, X2.10)."""
    sql = """
        SELECT root, CAST(session_date AS DATE) AS session_date, max(available_at) AS known_at,
            max(ctd_irr_minus_sofr_bp) AS irr, bool_or(coalesce(ctd_switch, false)) AS sw
        FROM read_parquet($p, hive_partitioning = true)
        WHERE year <= 2024 AND session_date <= $d1 AND contract_position = 'front'
            AND snapshot = 'eod' AND available_at < $seal
        GROUP BY ALL ORDER BY root, session_date
    """
    with _con() as con:
        df = con.execute(
            sql,
            {
                "p": str(DATA_DIR / "derived/basis/v1/*/*.parquet"),
                "d1": LAST_DAY,
                "seal": pd.Timestamp(SEAL, tz="UTC").to_pydatetime(),
            },
        ).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    check_seal(df["session_date"], "basis")
    df["known_at"] = pd.to_datetime(df["known_at"], utc=True)
    irr, sw = {}, {}
    for root in ROOTS:
        sub = df.loc[df["root"] == root].sort_values("session_date").reset_index(drop=True)
        sub = sub.assign(sw5=sub["sw"].astype(float).rolling(5, min_periods=1).max())
        irr[root] = asof_values(sub[["known_at", "irr"]], dates, ["irr"])["irr"]
        sw[root] = asof_values(sub[["known_at", "sw5"]], dates, ["sw5"])["sw5"]
    return pd.DataFrame(irr), pd.DataFrame(sw)


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """Long panel of the walk-forward: one row per (entry date, root)."""

    entry: npt.NDArray[np.object_]
    exit: npt.NDArray[np.object_]
    root: npt.NDArray[np.object_]
    x: FloatArray  # ranked features
    target: FloatArray  # long return minus the cross-root mean (full)
    ret_traded: FloatArray  # long return with buyback sessions zeroed (P&L)


def build_features(
    full: pd.DataFrame, raw: Mapping[str, pd.DataFrame], rebal: Sequence[date]
) -> dict[str, pd.DataFrame]:
    """Ranked features indexed by entry date (X2)."""
    entries = list(full.index)
    exits = rebal[1 : len(entries) + 1]
    by_exit = full.copy()
    by_exit.index = pd.Index(exits)
    # value / momentum are known at the rebalance whose 15:00 mark closes the week
    known = {
        "value": value(by_exit),
        "mom4": momentum(by_exit, 4),
        "mom13": momentum(by_exit, 13),
        "mom52": momentum(by_exit, 52),
    }
    feats: dict[str, pd.DataFrame] = {}
    for name, f in known.items():
        feats[name] = f.reindex(entries)
    for name, f in raw.items():
        feats[name] = f.reindex(entries)
    present = full.notna()
    return {name: centred_rank(feats[name][list(ROOTS)].where(present)) for name in FEATURES}


def make_panel(
    full: pd.DataFrame,
    traded: pd.DataFrame,
    feats: Mapping[str, pd.DataFrame],
    rebal: Sequence[date],
) -> Panel:
    """Stack the weekly frames into the long panel (rows with a return only)."""
    exit_of = dict(pairwise(rebal))
    demeaned = full.sub(full.mean(axis=1), axis=0)
    rows_e, rows_x, rows_r, xs, ys, ts = [], [], [], [], [], []
    for d in full.index:
        for root in ROOTS:
            v = full.loc[d, root]
            if not np.isfinite(v):
                continue
            rows_e.append(d)
            rows_x.append(exit_of[d])
            rows_r.append(root)
            xs.append([feats[f].loc[d, root] for f in FEATURES])
            ys.append(demeaned.loc[d, root])
            ts.append(traded.loc[d, root])
    return Panel(
        entry=np.array(rows_e, dtype=object),
        exit=np.array(rows_x, dtype=object),
        root=np.array(rows_r, dtype=object),
        x=np.asarray(xs, dtype=float),
        target=np.asarray(ys, dtype=float),
        ret_traded=np.asarray(ts, dtype=float),
    )


# ---------------------------------------------------------------------------------------------
# XSROOT-WF-1: model, walk-forward, book
# ---------------------------------------------------------------------------------------------


def train_mask(exits: npt.NDArray[np.object_], first_test_entry: date) -> npt.NDArray[np.bool_]:
    """Weeks whose exit is at least the embargo before the first test entry (X4)."""
    cut = first_test_entry - timedelta(days=EMBARGO_DAYS)
    return np.array([e <= cut for e in exits], dtype=bool)


def zscore_by_date(pred: FloatArray, entry: npt.NDArray[np.object_]) -> FloatArray:
    """Z-score of forecasts across the roots of each date (constant -> 0)."""
    s = pd.Series(pred)
    g = s.groupby(pd.Series(entry))
    mu = g.transform("mean")
    sd = g.transform(lambda v: v.std(ddof=0))
    z = (s - mu) / sd.where(sd > 1e-12)
    return z.fillna(0.0).to_numpy(dtype=float)


@dataclass(frozen=True, slots=True)
class Hyper:
    """Fixed hyperparameters (X3)."""

    alpha: float
    depth: int
    leaf: int


def fit_predict(
    x_tr: FloatArray,
    y_tr: FloatArray,
    x_te: FloatArray,
    entry_te: npt.NDArray[np.object_],
    hp: Hyper,
) -> FloatArray:
    """Combined forecast: mean of the date-z-scored ridge and tree forecasts (X3)."""
    ridge = Ridge(alpha=hp.alpha).fit(x_tr, y_tr)
    tree = DecisionTreeRegressor(max_depth=hp.depth, min_samples_leaf=hp.leaf, random_state=0)
    tree.fit(x_tr, y_tr)
    zr = zscore_by_date(ridge.predict(x_te), entry_te)
    zt = zscore_by_date(tree.predict(x_te), entry_te)
    return 0.5 * (zr + zt)


def date_ic(pred: FloatArray, y: FloatArray, entry: npt.NDArray[np.object_]) -> float:
    """Mean per-date Spearman correlation of forecast and target."""
    df = pd.DataFrame({"p": pred, "y": y, "d": entry})
    ics = []
    for _, g in df.groupby("d"):
        if len(g) < 3 or g["p"].nunique() < 2:
            ics.append(0.0)
            continue
        ics.append(float(g["p"].rank().corr(g["y"].rank())))
    return float(np.mean(ics)) if ics else float("nan")


def choose_hyper(panel: Panel) -> tuple[Hyper, dict[str, Any]]:
    """Fix hyperparameters on 2010-06..2014 with 2015-2016 inner validation (X3)."""
    tr = train_mask(panel.exit, HP_TRAIN_END)
    va = np.array([e.year in HP_VAL_YEARS for e in panel.entry], dtype=bool)
    x_tr, y_tr = panel.x[tr], panel.target[tr]
    x_va, y_va, e_va = panel.x[va], panel.target[va], panel.entry[va]
    ridge_ic = {}
    for a in ALPHAS:
        p = Ridge(alpha=a).fit(x_tr, y_tr).predict(x_va)
        ridge_ic[a] = date_ic(p, y_va, e_va)
    tree_ic = {}
    for dpt in DEPTHS:
        for leaf in LEAVES:
            m = DecisionTreeRegressor(max_depth=dpt, min_samples_leaf=leaf, random_state=0)
            p = m.fit(x_tr, y_tr).predict(x_va)
            tree_ic[dpt, leaf] = date_ic(p, y_va, e_va)
    # ties go to the more regularised setting: larger alpha, smaller depth, larger leaf
    best_a = max(ALPHAS, key=lambda a: (round(ridge_ic[a], 12), a))
    best_t = max(tree_ic, key=lambda k: (round(tree_ic[k], 12), -k[0], k[1]))
    hp = Hyper(alpha=best_a, depth=best_t[0], leaf=best_t[1])
    info = {
        "train_rows": int(tr.sum()),
        "inner_validation_rows": int(va.sum()),
        "ridge_ic": {str(a): fin(v) for a, v in ridge_ic.items()},
        "tree_ic": {f"d{k[0]}_l{k[1]}": fin(v) for k, v in tree_ic.items()},
        "chosen": {"alpha": best_a, "depth": best_t[0], "min_leaf": best_t[1]},
    }
    return hp, info


def walk_forward(
    panel: Panel, x: FloatArray, hp: Hyper, years: Sequence[int]
) -> tuple[FloatArray, dict[int, int]]:
    """Out-of-sample forecasts for every row entered in ``years`` (NaN elsewhere) (X4)."""
    pred = np.full(panel.target.size, np.nan)
    n_train: dict[int, int] = {}
    entry_years = np.array([e.year for e in panel.entry])
    for y in years:
        te = entry_years == y
        if not te.any():
            continue
        first = min(panel.entry[te])
        tr = train_mask(panel.exit, first)
        n_train[y] = int(tr.sum())
        pred[te] = fit_predict(x[tr], panel.target[tr], x[te], panel.entry[te], hp)
    return pred, n_train


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Weekly book outcome."""

    entry: list[date]
    gross: FloatArray
    net: FloatArray
    net_netted: FloatArray
    stress: FloatArray
    ic: FloatArray


def run_book(
    panel: Panel,
    pred: FloatArray,
    costs: CostBook,
    fronts: Mapping[tuple[str, date], int],
    dv01: Mapping[tuple[str, date], float],
) -> Book:
    """Long top two, short bottom two at share 1/2 each, weekly (X5)."""
    df = pd.DataFrame(
        {
            "entry": panel.entry,
            "root": panel.root,
            "pred": pred,
            "ret": panel.ret_traded,
            "y": panel.target,
        }
    ).dropna(subset=["pred"])
    order_rank = {r: i for i, r in enumerate(ROOTS)}
    entries: list[date] = []
    gross, net, net_n, stress, ic = [], [], [], [], []
    prev_w: dict[int, float] = {}
    prev_root: dict[int, str] = {}
    for d, g in df.groupby("entry", sort=True):
        if len(g) < 4:
            continue
        gs = g.assign(o=g["root"].map(order_rank)).sort_values(
            ["pred", "o"], ascending=[False, True], kind="stable"
        )
        longs, shorts = list(gs["root"].iloc[:2]), list(gs["root"].iloc[-2:])
        rets = dict(zip(gs["root"], gs["ret"], strict=True))
        gr = 0.5 * (rets[longs[0]] + rets[longs[1]]) - 0.5 * (rets[shorts[0]] + rets[shorts[1]])
        legs = [(r, 0.5) for r in longs] + [(r, -0.5) for r in shorts]
        c_full = sum(2.0 * costs.order_bp(r, s) for r, s in legs)
        c_stress = sum(2.0 * stress_order_bp(r, s, dv01[r, d]) for r, s in legs)
        # netted: trade only the change in contract weights (rolls close and reopen)
        w = {fronts[r, d]: s for r, s in legs}
        root_of = {fronts[r, d]: r for r, s in legs}
        c_net = 0.0
        for iid in set(w) | set(prev_w):
            delta = w.get(iid, 0.0) - prev_w.get(iid, 0.0)
            if delta != 0.0:
                c_net += costs.order_bp(root_of.get(iid, prev_root.get(iid, "")), delta)
        prev_w, prev_root = w, root_of
        entries.append(d)
        gross.append(gr)
        net.append(gr - c_full)
        net_n.append(gr - c_net)
        stress.append(gr - c_stress)
        ic.append(float(g["pred"].rank().corr(g["y"].rank())) if g["pred"].std() > 0 else 0.0)
    return Book(
        entry=entries,
        gross=np.asarray(gross),
        net=np.asarray(net),
        net_netted=np.asarray(net_n),
        stress=np.asarray(stress),
        ic=np.asarray(ic),
    )


def book_years(book: Book, years: Sequence[int], series: str = "net") -> FloatArray:
    """The weekly values of ``series`` entered in ``years``."""
    v = getattr(book, series)
    m = np.array([d.year in years for d in book.entry], dtype=bool)
    return v[m]


def book_stats(book: Book, years: Sequence[int]) -> dict[str, Any]:
    """Aggregates of the book over test ``years`` (X6)."""
    m = np.array([d.year in years for d in book.entry], dtype=bool)
    ent = [d for d, k in zip(book.entry, m, strict=True) if k]
    net, gross = book.net[m], book.gross[m]
    by_year = {}
    pos_years = 0
    for y in years:
        ym = np.array([d.year == y for d in ent], dtype=bool)
        s = float(net[ym].sum())
        pos_years += int(s > 0)
        by_year[str(y)] = {
            "weeks": int(ym.sum()),
            "net_sum_bp": fin(s),
            "net_sharpe_ann": fin(sharpe(net[ym], 52.0)),
            "mean_ic": fin(book.ic[m][ym].mean()) if ym.any() else None,
        }
    return {
        "weeks": int(m.sum()),
        "gross_bp_per_week": fin(gross.mean()) if m.any() else None,
        "net_bp_per_week": fin(net.mean()) if m.any() else None,
        "net_sd_bp": fin(net.std(ddof=1)) if m.sum() > 1 else None,
        "net_sharpe_ann": fin(sharpe(net, 52.0)),
        "gross_sharpe_ann": fin(sharpe(gross, 52.0)),
        "net_nw_floored_t": fin(floored_t(net, (4, 13))),
        "net_nw4_t": fin(net.mean() / nw_se(net, 4)) if m.sum() > 2 else None,
        "netted_cost_net_bp_per_week": fin(book.net_netted[m].mean()) if m.any() else None,
        "netted_cost_sharpe_ann": fin(sharpe(book.net_netted[m], 52.0)),
        "tick_stress_net_bp_per_week": fin(book.stress[m].mean()) if m.any() else None,
        "tick_stress_sharpe_ann": fin(sharpe(book.stress[m], 52.0)),
        "mean_ic": fin(book.ic[m].mean()) if m.any() else None,
        "years_positive": pos_years,
        "gross_over_round_trip": fin(gross.mean() / float((gross - net).mean()))
        if m.any() and float((gross - net).mean()) > 0
        else None,
        "by_year": by_year,
    }


def permute_within_dates(
    x: FloatArray, entry: npt.NDArray[np.object_], rng: np.random.Generator
) -> FloatArray:
    """Permute feature rows across the roots inside each date (X6 placebo)."""
    out = x.copy()
    codes, _ = pd.factorize(pd.Series(entry))
    for c in np.unique(codes):
        idx = np.flatnonzero(codes == c)
        out[idx] = x[rng.permutation(idx)]
    return out


def run_xsroot(
    cal: Calendar,
    prices: Prices,
    auctions: pd.DataFrame,
    gsw: pd.DataFrame,
    buyback: set[date],
    costs: CostBook,
) -> dict[str, Any]:
    """XSROOT-WF-1 end to end."""
    rebal = rebalance_dates(cal, prices)
    full, traded, counts = weekly_returns(cal, prices, rebal, buyback)
    entries = list(full.index)
    oi = load_oi(entries)
    oi_chg = np.log(oi).diff(4)  # four rebalances
    irr, sw = load_basis(entries)
    raw = {
        "carry_roll": gsw_carry(gsw, entries),
        "auction_next": auction_next(auctions, rebal),
        "oi_chg4": oi_chg,
        "tff_levnet": load_tff(entries),
        "irr_sofr": irr,
        "ctd_switch": sw,
    }
    feats = build_features(full, raw, rebal)
    panel = make_panel(full, traded, feats, rebal)
    coverage = {f: fin(float(np.mean(panel.x[:, j] != 0.0))) for j, f in enumerate(FEATURES)}
    hp, hp_info = choose_hyper(panel)
    pred, n_train = walk_forward(panel, panel.x, hp, TEST_YEARS)
    book = run_book(panel, pred, costs, prices.front, prices.dv01)
    dev = book_stats(book, INFO_YEARS)
    val = book_stats(book, DECISION_YEARS)
    # single-feature diagnostics on the decision years (information only)
    feat_ic = {}
    dec = np.array([e.year in DECISION_YEARS for e in panel.entry], dtype=bool)
    for j, f in enumerate(FEATURES):
        feat_ic[f] = fin(date_ic(panel.x[dec, j], panel.target[dec], panel.entry[dec]))
    rng = np.random.default_rng(SEED)
    placebo = []
    for _ in range(N_PLACEBO):
        xp = permute_within_dates(panel.x, panel.entry, rng)
        pp, _ = walk_forward(panel, xp, hp, DECISION_YEARS)
        bp = run_book(panel, pp, costs, prices.front, prices.dv01)
        placebo.append(sharpe(book_years(bp, DECISION_YEARS), 52.0))
    placebo_arr = np.asarray(placebo)
    p95 = float(np.nanpercentile(placebo_arr, 95))
    real = val["net_sharpe_ann"] if val["net_sharpe_ann"] is not None else float("nan")
    rules = {
        "sharpe_ge_0_7": real >= WF_SHARPE,
        "nw_t_ge_2": val["net_nw_floored_t"] is not None and val["net_nw_floored_t"] >= WF_T,
        "years_positive_ge_4": val["years_positive"] >= WF_YEARS_POS,
        "above_placebo_p95": real > p95,
    }
    return {
        "rebalances": len(rebal),
        "counts": counts,
        "panel_rows": int(panel.target.size),
        "feature_nonneutral_share": coverage,
        "hyperparameters": hp_info,
        "train_rows_by_test_year": {str(k): v for k, v in n_train.items()},
        "development_test_years_2013_2018": dev,
        "validation_test_years_2019_2024": val,
        "single_feature_ic_2019_2024": feat_ic,
        "placebo": {
            "runs": N_PLACEBO,
            "seed": SEED,
            "p95_sharpe": fin(p95),
            "median_sharpe": fin(float(np.nanmedian(placebo_arr))),
            "share_at_or_above_real": fin(float(np.mean(placebo_arr >= real))),
        },
        "decision": {"rules": rules, "pass": all(rules.values())},
    }


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def build_prices(
    cal: Calendar, rolls: pd.DataFrame, auctions: pd.DataFrame, gsw: pd.DataFrame
) -> Prices:
    """15:00 marks on every session and auction clocks on auction days for all six roots."""
    clocks = [
        {"session_date": d, "clock": M1500, "lo": M1500 - MARK_LOOKBACK, "hi": M1500}
        for d in cal.days
    ]
    for t, cmin in zip(auctions["auction_date"], auctions["close_min"], strict=True):
        pre, post = int(cmin) - 5, int(cmin) + 5
        clocks.append({"session_date": t, "clock": pre, "lo": pre - PRE_LOOKBACK, "hi": pre})
        clocks.append({"session_date": t, "clock": post, "lo": int(cmin), "hi": post})
    ck = pd.DataFrame(clocks).drop_duplicates(["session_date", "clock"])
    px: dict[Key, float] = {}
    root_of: dict[int, str] = {}
    for root in ROOTS:
        m = load_marks(root, ck)
        for d, c, iid, p in zip(m["session_date"], m["clock"], m["iid"], m["px"], strict=True):
            px[d, int(c), int(iid)] = float(p)
            root_of[int(iid)] = root
    front = {
        (r, d): int(i)
        for r, d, i in zip(rolls["root"], rolls["session_date"], rolls["iid"], strict=True)
    }
    curve = gsw
    dv01: dict[tuple[str, date], float] = {}
    for root in ROOTS:
        days = sorted(d for (r, d) in front if r == root)
        s = futures_dv01_bp_series(root, days, curve=curve)
        for d, v in zip(days, s.to_numpy(dtype=float), strict=True):
            dv01[root, d] = float(v)
    return Prices(px=px, front=front, dv01=dv01, root_of=root_of)


def trials_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Rows for trials.jsonl (schema of b41b1)."""
    rows: list[dict[str, Any]] = []

    def add(cid: str, sample: str, metric: str, value: Any, unit: str, n: int) -> None:
        if value is None:
            return
        v = float(value)
        if not math.isfinite(v):
            return
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(v, 6),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": CODE_HASH,
                "status": "ok",
                "note": f"L0 batch 43 screen D (Claude); rulings in L0/claude/{TAG}/REPORT.md; "
                + cid.split("/", maxsplit=1)[0],
            }
        )

    auc = res["AUCSECT-1"]
    for arm in ("H1", "H2"):
        cid = f"AUCSECT-1/{arm}/{TAG}"
        for sample, st in auc[arm]["windows"].items():
            n = st["events"]
            add(cid, sample, "events", n, "count", n)
            add(cid, sample, "gross_bp_per_event", st["gross_bp_per_event"], "bp", n)
            add(cid, sample, "net_bp_per_event", st["net_bp_per_event"], "bp", n)
            add(cid, sample, "daily_net_floored_t", st["daily_net_floored_t"], "t", st["sessions"])
            add(
                cid,
                sample,
                "gross_daily_floored_t",
                st["daily_gross_floored_t"],
                "t",
                st["sessions"],
            )
            add(cid, sample, "gross_over_round_trip", st["gross_over_round_trip"], "ratio", n)
            add(
                cid,
                sample,
                "tick_stress_net_bp_per_event",
                st["tick_stress_net_bp_per_event"],
                "bp",
                n,
            )
            add(
                cid,
                sample,
                "daily_net_sharpe_ann",
                st["daily_net_sharpe_ann"],
                "sharpe",
                st["sessions"],
            )
            add(cid, sample, "corr_eom1_proxy", st.get("corr_eom1_proxy"), "corr", st["sessions"])
        n_dev = auc[arm]["windows"]["development"]["events"]
        add(cid, "development", "l0_pass", auc[arm]["l0"]["pass"], "bool", n_dev)
        add(
            cid,
            "development",
            "book_candidate",
            auc[arm]["admission"]["book_candidate"],
            "bool",
            n_dev,
        )
        n_rec = auc[arm]["windows"]["recent"]["events"]
        add(
            cid,
            "recent",
            "recent_net_gt_0",
            auc[arm]["admission"]["rules"]["recent_net_gt_0"],
            "bool",
            n_rec,
        )
    add(
        f"AUCSECT-1/H2/{TAG}",
        "development",
        "holm_p",
        auc["H2"]["holm_p_dev"],
        "p",
        auc["H2"]["windows"]["development"]["events"],
    )

    xs = res["XSROOT-WF-1"]
    for arm, series_key in (("H1", "net"), ("NET", "netted")):
        cid = f"XSROOT-WF-1/{arm}/{TAG}"
        for sample, key in (
            ("development", "development_test_years_2013_2018"),
            ("validation", "validation_test_years_2019_2024"),
        ):
            st = xs[key]
            n = st["weeks"]
            add(cid, sample, "weeks", n, "count", n)
            add(cid, sample, "gross_bp_per_week", st["gross_bp_per_week"], "bp", n)
            if series_key == "net":
                add(cid, sample, "net_bp_per_week", st["net_bp_per_week"], "bp", n)
                add(cid, sample, "net_sharpe_ann", st["net_sharpe_ann"], "sharpe", n)
                add(cid, sample, "net_nw_floored_t", st["net_nw_floored_t"], "t", n)
                add(cid, sample, "years_positive", st["years_positive"], "count", n)
                add(
                    cid,
                    sample,
                    "tick_stress_net_bp_per_week",
                    st["tick_stress_net_bp_per_week"],
                    "bp",
                    n,
                )
                add(cid, sample, "mean_ic", st["mean_ic"], "corr", n)
            else:
                add(cid, sample, "net_bp_per_week", st["netted_cost_net_bp_per_week"], "bp", n)
                add(cid, sample, "net_sharpe_ann", st["netted_cost_sharpe_ann"], "sharpe", n)
        if arm == "H1":
            n = xs["validation_test_years_2019_2024"]["weeks"]
            add(cid, "validation", "placebo_p95_sharpe", xs["placebo"]["p95_sharpe"], "sharpe", n)
            add(
                cid,
                "validation",
                "placebo_share_ge_real",
                xs["placebo"]["share_at_or_above_real"],
                "share",
                n,
            )
            add(cid, "validation", "wf_pass", xs["decision"]["pass"], "bool", n)
    return rows


def run() -> dict[str, Any]:
    """Load everything once, run both cards, return the results dictionary."""
    rolls = load_rolls()
    zn_days = sorted(set(rolls.loc[rolls["root"] == "ZN", "session_date"]))
    cal = Calendar(days=tuple(d for d in zn_days if d not in DQ_EXCLUDE))
    auctions = load_auctions()
    fomc = load_fomc()
    buyback = load_buybacks()
    gsw = load_gsw()
    prices = build_prices(cal, rolls, auctions, gsw)
    loaded = {
        "sessions": check_seal(cal.days, "calendar"),
        "rolls": check_seal(rolls["session_date"], "rolls"),
        "marks": check_seal((k[0] for k in prices.px), "marks"),
        "auctions": check_seal(auctions["auction_date"], "auctions"),
        "fomc": check_seal(fomc, "fomc"),
        "buybacks": check_seal(buyback, "buybacks"),
        "gsw": check_seal(gsw["date"], "gsw"),
    }
    fomc_days = Calendar(days=cal.days).around(fomc, 2, 1)
    costs = CostBook(models=load_costs())
    auc = run_aucsect(auctions, cal, prices, costs, fomc_days, buyback)
    xs_costs = CostBook(models=load_costs())
    xs = run_xsroot(cal, prices, auctions, gsw, buyback, xs_costs)
    xs["cost_clips"] = dict(xs_costs.clips)
    return {
        "run_id": RUN_ID,
        "code_sha256": CODE_HASH,
        "cost_id": COST_ID,
        "dv01_k": K_UNIT,
        "rulings": "REPORT.md, section 'Data rulings' (written before any return was computed)",
        "loaded_through": {k: str(v) for k, v in loaded.items()},
        "AUCSECT-1": auc,
        "XSROOT-WF-1": xs,
    }


def main() -> None:
    """Run and write results.json and trials.jsonl."""
    res = run()
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    rows = trials_rows(res)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    a, x = res["AUCSECT-1"], res["XSROOT-WF-1"]
    for arm in ("H1", "H2"):
        for w, st in a[arm]["windows"].items():
            print(
                f"AUCSECT-1 {arm} {w}: n={st['events']} gross={st['gross_bp_per_event']} "
                f"net={st['net_bp_per_event']} t={st['daily_net_floored_t']}"
            )
    print("AUCSECT-1 decision", a["decision"])
    v = x["validation_test_years_2019_2024"]
    print(
        f"XSROOT-WF-1 2019-24: sharpe={v['net_sharpe_ann']} t={v['net_nw_floored_t']} "
        f"years+={v['years_positive']} p95={x['placebo']['p95_sharpe']} "
        f"pass={x['decision']['pass']}"
    )


if __name__ == "__main__":
    main()
