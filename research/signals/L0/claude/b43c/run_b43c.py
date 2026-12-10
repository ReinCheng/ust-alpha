"""L0 batch 43, screen C (Claude): AUCSECT-1 and XSROOT-WF-1.

Binding: ``research/signals/L0/batch_2026-12-09_b43_breadth2.md`` and the card sections 4 and 7 of
``research/ideas/round42_2026-12-09/SCOUT_BREADTH.md``. Rulings C1-C4, A1-A11 and X1-X8 are written
in ``REPORT.md`` (before any return was computed); the code cites them by number.

AUCSECT-1: around every nominal coupon auction, short the auctioned tenor's future against the
DV01-weighted average of its listed neighbours from the 15:00 mark of T-3 to five minutes before the
close on T (H1), and the reverse from five minutes after the close to the 15:00 mark of T+2 (H2).

XSROOT-WF-1: each week rank the six Treasury futures roots by a walk-forward ridge + shallow-tree
forecast of next week's level-free return; long the top two, short the bottom two.

Run: ``uv run --locked python research/signals/L0/claude/b43c/run_b43c.py``. Writes
``results.json`` and ``trials.jsonl`` next to this file. Nothing dated 2025-01-01 or later is read.
"""

import bisect
import hashlib
import json
import math
from collections import defaultdict
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from functools import cache
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from sklearn.linear_model import Ridge
from sklearn.tree import DecisionTreeRegressor

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.eval import desk_cost
from ustalpha.screen.marks import treasury_marks

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Row = dict[str, Any]

OUT: Final = Path(__file__).resolve().parent
REPO: Final = OUT.parents[4]
RUN_ID: Final = "claude-r0-20261209"
COST_ID: Final = "desk-v1"
BUILD: Final = "b43c"
NOTE: Final = "L0 batch 43 screen C (Claude); rulings in L0/claude/b43c/REPORT.md"

SEAL: Final = date(2025, 1, 1)
LAST_DAY: Final = date(2024, 12, 31)
NY: Final = ZoneInfo("America/New_York")
MIN_NS: Final = 60_000_000_000
DAY_NS: Final = 86_400_000_000_000

ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
TN_START: Final = date(2016, 1, 12)  # TN's first 15:00 mark (C1, A2)
TICK_PTS: Final = {
    "ZT": 1 / 128,
    "ZF": 1 / 128,
    "ZN": 1 / 64,
    "TN": 1 / 64,
    "ZB": 1 / 32,
    "UB": 1 / 32,
}
FACE_USD: Final = {"ZT": 200_000.0, "ZF": 1e5, "ZN": 1e5, "TN": 1e5, "ZB": 1e5, "UB": 1e5}
FEE_USD: Final = 1.25  # per contract per side (C3 stress)
UNIT_K: Final = desk_cost.DECISION_K  # USD 3k DV01 per unit

WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBPERIODS: Final = (
    (date(2010, 6, 7), date(2012, 12, 31)),
    (date(2013, 1, 1), date(2015, 12, 31)),
    (date(2016, 1, 1), date(2018, 12, 31)),
)
BUYBACK_FROM: Final = date(2024, 5, 1)
TENORS: Final = ("2-Year", "5-Year", "7-Year", "10-Year", "20-Year", "30-Year")

# XSROOT-WF-1
WF_YEARS: Final = tuple(range(2013, 2025))
DEV_YEARS: Final = tuple(range(2013, 2019))
VAL_YEARS: Final = tuple(range(2019, 2025))
EMBARGO_DAYS: Final = 35
TUNE_TRAIN_END: Final = date(2014, 12, 31)
TUNE_VAL: Final = (date(2015, 1, 1), date(2016, 12, 31))
RIDGE_ALPHAS: Final = (1000.0, 100.0, 10.0, 1.0, 0.1)  # simplest first (X5 tie rule)
TREE_GRID: Final = tuple((d, leaf) for d in (1, 2, 3) for leaf in (100, 50, 20))
N_PLACEBO: Final = 100
FEATURES: Final = (
    "carry", "value", "mom4", "mom13", "mom52",
    "auc_next", "auc_since", "oi_chg", "tff_am", "tff_lev",
)  # fmt: skip
TFF_CODE: Final = {
    "ZT": "042601", "ZF": "044601", "ZN": "043602", "TN": "043607", "ZB": "020601", "UB": "020604",
}  # fmt: skip
MOM_WINDOWS: Final = (20, 65, 260)
VALUE_WINDOW: Final = 260
OI_LAG: Final = 20
AUC_NEXT_CAP: Final = 10
AUC_SINCE_CAP: Final = 30
CARRY_FFILL: Final = 5

SEALED_MAX: dict[str, date] = {}


def note_read(name: str, latest: date | pd.Timestamp | None) -> None:
    """Record the latest date an input returned; refuse anything in the sealed holdout (C4)."""
    if latest is None or pd.isna(latest):
        return
    d = pd.Timestamp(latest).date()
    if d >= SEAL:
        msg = f"{name}: read a row dated {d}, inside the sealed holdout"
        raise ValueError(msg)
    SEALED_MAX[name] = max(SEALED_MAX.get(name, d), d)


# ================================================================== data


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """15:00 marks of the six roots on the C1 session calendar (arrays: session x root)."""

    days: tuple[date, ...]
    roots: tuple[str, ...]
    ret: FloatArray  # long_ret_bp into the session (NaN: unmarked or roll gap)
    mark_px: FloatArray
    prev_px: FloatArray
    dv01: FloatArray
    roll_out: BoolArray
    inst: IntArray  # -1 when the root has no mark
    mark_ns: IntArray  # 15:00 New York of the session, UTC ns

    def col(self, root: str) -> int:
        """Column of ``root``."""
        return self.roots.index(root)

    def pos(self, day: date) -> int:
        """Index of the session ``day`` (KeyError when it is not a session)."""
        i = bisect.bisect_left(self.days, day)
        if i == len(self.days) or self.days[i] != day:
            raise KeyError(day)
        return i

    def first_at_or_after(self, day: date) -> int:
        """Index of the first session on or after ``day``."""
        return bisect.bisect_left(self.days, day)


def ny_ns(day: date, at: time) -> int:
    """UTC nanoseconds of a New York wall-clock time."""
    return int(pd.Timestamp(datetime.combine(day, at), tz=NY).value)


def build_grid(marks: pd.DataFrame, roots: Sequence[str] = ROOTS) -> Grid:
    """Pivot ``treasury_marks`` output onto the ZN session calendar (C1)."""
    days = tuple(sorted(marks.loc[marks["root"] == "ZN", "session_date"].unique()))
    idx = pd.Index(days)

    def piv(col: str, fill: float = np.nan) -> FloatArray:
        p = marks.pivot_table(index="session_date", columns="root", values=col, aggfunc="first")
        p = p.reindex(index=idx, columns=list(roots))
        return p.to_numpy(dtype=float, na_value=fill)

    roll = piv("roll_out", 0.0) > 0.5
    inst = piv("instrument_id", -1.0).astype(np.int64)
    return Grid(
        days=days,
        roots=tuple(roots),
        ret=piv("long_ret_bp"),
        mark_px=piv("mark_px"),
        prev_px=piv("prev_px"),
        dv01=piv("dv01_bp"),
        roll_out=roll,
        inst=inst,
        mark_ns=np.array([ny_ns(d, time(15)) for d in days], dtype=np.int64),
    )


@cache
def load_grid() -> Grid:
    """C1 grid from ``treasury_marks`` (sample ``recent``: nothing after 2024-12-31)."""
    m = treasury_marks(ROOTS, sample="recent")
    m = m.assign(
        roll_out=m["roll_out"].astype(float), instrument_id=m["instrument_id"].astype(float)
    )
    note_read("treasury_marks", m["session_date"].max())
    return build_grid(m)


def _query(sql: str, params: Mapping[str, Any] | None = None) -> pd.DataFrame:
    with connect_utc() as con:
        return con.execute(sql, dict(params or {})).df()


@cache
def load_auctions() -> pd.DataFrame:
    """A1 nominal coupon auctions (calendar csv joined to the announcement dates)."""
    sql = """
    WITH c AS (
        SELECT CAST(auction_date AS DATE) AS auction_date, cusip, original_security_term AS tenor,
            closing_time_comp AS close_txt
        FROM read_csv($cal, header = true, all_varchar = true)
        WHERE CAST(auction_date AS DATE) BETWEEN DATE '2009-06-01' AND DATE '2024-12-31'
            AND inflation_index_security = 'No' AND floating_rate = 'No'
    ),
    a AS (
        SELECT cusip, CAST(auction_date AS DATE) AS auction_date,
            CAST(announcement_date AS DATE) AS announcement_date
        FROM read_parquet($sec)
        WHERE CAST(auction_date AS DATE) <= DATE '2024-12-31'
    )
    SELECT c.*, a.announcement_date FROM c
    LEFT JOIN a ON a.cusip = c.cusip AND a.auction_date = c.auction_date
    ORDER BY c.auction_date, c.tenor
    """
    df = _query(
        sql,
        {
            "cal": str(REPO / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv"),
            "sec": str(DATA_DIR / "cash" / "securities" / "auctions.parquet"),
        },
    )
    note_read("auctions", df["auction_date"].max())
    close = pd.to_datetime(df["close_txt"], format="%I:%M %p").dt.time
    return df.assign(
        auction_date=pd.to_datetime(df["auction_date"]).dt.date,
        announcement_date=pd.to_datetime(df["announcement_date"]).dt.date,
        close=close,
    )


@cache
def load_fomc() -> frozenset[date]:
    """Scheduled FOMC statement dates (A7b)."""
    df = _query(
        """SELECT CAST(date AS DATE) AS d FROM read_csv($p, header = true, all_varchar = true)
        WHERE scheduled = '1' AND CAST(date AS DATE) <= DATE '2024-12-31'""",
        {"p": str(REPO / "configs" / "calendars" / "fomc_events.csv")},
    )
    note_read("fomc", df["d"].max())
    return frozenset(pd.to_datetime(df["d"]).dt.date)


@cache
def load_buybacks() -> frozenset[date]:
    """Treasury buyback operation dates from 2024-05-01 (C4, OPS-1 footprint)."""
    df = _query(
        """SELECT CAST(operation_date AS DATE) AS d
        FROM read_csv($p, header = true, skip = 1, delim = ',', quote = '"', all_varchar = true,
            null_padding = true, strict_mode = false)
        WHERE CAST(operation_date AS DATE) BETWEEN DATE '2024-05-01' AND DATE '2024-12-31'""",
        {"p": str(DATA_DIR / "ops" / "tsy_buybacks.csv")},
    )
    note_read("buybacks", df["d"].max())
    return frozenset(pd.to_datetime(df["d"]).dt.date)


@cache
def load_intraday(
    root: str, days: tuple[date, ...]
) -> dict[date, tuple[IntArray, IntArray, FloatArray]]:
    """Front panel bars 09:00-13:59 New York of ``days`` (A5): ts ns, instrument, close."""
    if not days:
        return {}
    want = pd.DataFrame({"d": pd.to_datetime(list(days)).date})
    path = DATA_DIR / "panels" / "rates_1m" / "v2" / f"root={root}" / "**" / "*.parquet"
    with connect_utc() as con:
        con.register("want", want)
        df = con.execute(
            """SELECT session_date, instrument_id, ts, close
            FROM read_parquet($p, hive_partitioning = true)
            WHERE year BETWEEN 2010 AND 2024 AND session_date <= DATE '2024-12-31'
                AND session_date IN (SELECT d FROM want)
                AND hour(timezone('America/New_York', ts)) BETWEEN 9 AND 13
            ORDER BY session_date, ts""",
            {"p": str(path)},
        ).df()
    note_read(f"panel_{root}", df["session_date"].max() if len(df) else None)
    out: dict[date, tuple[IntArray, IntArray, FloatArray]] = {}
    ts = pd.to_datetime(df["ts"], utc=True).array.asi8
    for d, g in df.groupby("session_date", sort=False):
        ix = g.index.to_numpy()
        out[pd.Timestamp(d).date()] = (
            ts[ix].astype(np.int64),
            g["instrument_id"].to_numpy(dtype=np.int64),
            g["close"].to_numpy(dtype=float),
        )
    return out


@cache
def load_second_px(root: str) -> pd.DataFrame:
    """Second contract's last price in the 14:00 New York hour, per session (X3 carry)."""
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    rolls = DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
    df = _query(
        """WITH r AS (
            SELECT CAST(session_date AS DATE) AS session_date, CAST(second_id AS UINTEGER) AS iid
            FROM read_parquet($rolls)
            WHERE root = $root AND second_id IS NOT NULL
                AND CAST(session_date AS DATE) <= DATE '2024-12-31'
        ),
        b AS (
            SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
            FROM read_parquet($p, hive_partitioning = true)
            WHERE year BETWEEN 2010 AND 2024 AND session_date <= DATE '2024-12-31'
                AND hour(timezone('America/New_York', ts_event)) = 14
                AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
            GROUP BY session_date, instrument_id
        )
        SELECT r.session_date, b.px FROM r JOIN b
            ON b.session_date = r.session_date AND b.instrument_id = r.iid
        ORDER BY r.session_date""",
        {"p": str(path), "rolls": str(rolls), "root": root},
    )
    note_read(f"second_px_{root}", df["session_date"].max() if len(df) else None)
    return df.assign(session_date=pd.to_datetime(df["session_date"]).dt.date)


@cache
def load_oi(root: str) -> pd.DataFrame:
    """Total outright open interest of a root by trade date with its publication time (X3)."""
    start = date(2016, 1, 11) if root == "TN" else date(2010, 1, 1)
    df = _query(
        f"""SELECT CAST(trade_date AS DATE) AS trade_date, sum(open_interest) AS oi,
            max(open_interest_at) AS oi_at, count(*) AS n
        FROM read_parquet($p)
        WHERE CAST(trade_date AS DATE) BETWEEN $d0 AND DATE '2024-12-31'
            AND open_interest IS NOT NULL
            AND regexp_matches(symbol, '^{root}[FGHJKMNQUVXZ][0-9]{{1,2}}$')
        GROUP BY 1 ORDER BY 1""",
        {
            "p": str(DATA_DIR / "ref" / "v1" / "daily_stats" / f"root={root}" / "*.parquet"),
            "d0": start,
        },
    )
    note_read(f"oi_{root}", df["trade_date"].max() if len(df) else None)
    return df.assign(oi_at=pd.to_datetime(df["oi_at"], utc=True))


@cache
def load_tff() -> pd.DataFrame:
    """CFTC TFF futures-only rows of the six roots, published before 2025 (X3)."""
    parts = []
    for y in range(2009, 2025):
        p = DATA_DIR / "positioning" / "cftc_tff" / f"year={y}"
        if p.exists():
            parts.append(
                pd.read_parquet(
                    p,
                    columns=[
                        "report_date",
                        "report_type",
                        "contract_code",
                        "open_interest_contracts",
                        "asset_mgr_long_contracts",
                        "asset_mgr_short_contracts",
                        "lev_money_long_contracts",
                        "lev_money_short_contracts",
                        "available_at",
                    ],
                    filters=[("report_date", "<", pd.Timestamp(SEAL, tz="UTC"))],
                )
            )
    df = pd.concat(parts, ignore_index=True)
    keep = (
        df["report_type"].eq("futures_only")
        & df["contract_code"].isin(list(TFF_CODE.values()))
        & (df["available_at"] < pd.Timestamp(SEAL, tz="UTC"))
    )
    df = df.loc[keep].sort_values(["contract_code", "report_date"], ignore_index=True)
    note_read("tff", df["report_date"].max())
    return df


# ================================================================== costs


@cache
def desk_models() -> dict[str, desk_cost.DeskCost]:
    """desk-v1 models of the six roots (C3)."""
    m = desk_cost.load()
    return {r: m[r] for r in ROOTS}


def desk_order_bp(root: str, units: float) -> float:
    """C3: desk-v1 cost of an order of ``units`` (bp of one USD 3k DV01 unit)."""
    q = abs(units)
    if q == 0:
        return 0.0
    m = desk_models()[root]
    size = min(q * UNIT_K, m.dv01_max_k)
    return q * max(m.order_cost_bp(size), m.order_cost_bp(UNIT_K))


def stress_unit_bp(root: str, dv01_bp: float) -> float:
    """C3 stress: one tick plus the per-contract fee, bp of one unit per order side."""
    usd_per_bp = dv01_bp * FACE_USD[root] / 1e4  # one contract
    return TICK_PTS[root] * 100.0 / dv01_bp + FEE_USD / usd_per_bp


# ================================================================== AUCSECT-1


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One auction (A1-A4)."""

    eid: int
    day: date
    tenor: str
    close_ns: int
    centre: str
    wings: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """One leg order of one event (A8)."""

    eid: int
    ts: int
    root: str
    tag: str  # "old" closes the outgoing contract at a roll mark; "new" otherwise
    qty: float
    day: date
    roll: bool
    stress_unit: float


@dataclass(slots=True, kw_only=True)
class Booked:
    """Gross bookings and orders of one event in one arm."""

    eid: int
    day: date
    tenor: str
    centre: str
    gross: dict[date, float]
    segments: dict[str, float]
    orders: list[Order]
    cost: dict[date, float] = field(default_factory=dict)
    stress: dict[date, float] = field(default_factory=dict)

    @property
    def gross_total(self) -> float:
        """Sum of the gross bookings."""
        return float(sum(self.gross.values()))

    @property
    def round_trip(self) -> float:
        """Standalone entry plus exit desk cost (A8 gate; no netting, no roll orders)."""
        return float(sum(desk_order_bp(o.root, o.qty) for o in self.orders if not o.roll))


def tn_era(first_session: date) -> bool:
    """A2: TN is listed when the event's first session is on or after TN's first mark."""
    return first_session >= TN_START


def centre_and_wings(tenor: str, first_session: date) -> tuple[str, tuple[str, ...]] | None:
    """A2 centre root and listed neighbours; None for skipped tenors (3y)."""
    tn = tn_era(first_session)
    order = ["ZT", "ZF", "ZN", "TN", "ZB", "UB"] if tn else ["ZT", "ZF", "ZN", "ZB", "UB"]
    centre = {
        "2-Year": "ZT", "5-Year": "ZF", "7-Year": "ZN", "10-Year": "TN" if tn else "ZN",
        "20-Year": "ZB", "30-Year": "UB",
    }.get(tenor)  # fmt: skip
    if centre is None:
        return None
    i = order.index(centre)
    wings = tuple(order[j] for j in (i - 1, i + 1) if 0 <= j < len(order))
    return centre, wings


def fly_weights(centre: str, wings: Sequence[str]) -> dict[str, float]:
    """A3 H1 weights: centre -1, each neighbour +1/k (DV01-neutral)."""
    w = {centre: -1.0}
    for r in wings:
        w[r] = 1.0 / len(wings)
    return w


def build_events(auc: pd.DataFrame, g: Grid) -> tuple[list[Event], dict[str, int]]:
    """A1-A4 events on the C1 calendar, with counts of what was dropped and why."""
    lo = WINDOWS["development"][0]
    events: list[Event] = []
    dropped: dict[str, int] = defaultdict(int)
    for row in auc.itertuples(index=False):
        d = row.auction_date
        if d < lo:
            continue
        if row.tenor not in TENORS:
            dropped[f"skip_{row.tenor}"] += 1
            continue
        try:
            i = g.pos(d)
        except KeyError:
            dropped["not_a_session"] += 1
            continue
        first = g.days[max(i - 3, 0)]
        cw = centre_and_wings(row.tenor, first)
        if cw is None:  # pragma: no cover - TENORS already filtered
            continue
        events.append(
            Event(
                eid=len(events),
                day=d,
                tenor=row.tenor,
                close_ns=ny_ns(d, row.close),
                centre=cw[0],
                wings=cw[1],
            )
        )
    return events, dict(dropped)


type PriceBook = Mapping[tuple[str, date], tuple[IntArray, IntArray, FloatArray]]


def price_before(  # noqa: PLR0917
    book: PriceBook, root: str, day: date, inst: int, x_ns: int, lookback_ns: int
) -> float:
    """A5: close of the last bar of ``inst`` starting in [x - lookback, x); NaN if none."""
    bars = book.get((root, day))
    if bars is None:
        return math.nan
    ts, iid, px = bars
    ok = (iid == inst) & (ts < x_ns) & (ts >= x_ns - lookback_ns)
    if not ok.any():
        return math.nan
    return float(px[np.flatnonzero(ok)[-1]])


def price_after(  # noqa: PLR0917
    book: PriceBook, root: str, day: date, inst: int, x_ns: int, within_ns: int
) -> float:
    """A5: close of the first bar of ``inst`` starting in [x, x + within); NaN if none."""
    bars = book.get((root, day))
    if bars is None:
        return math.nan
    ts, iid, px = bars
    ok = (iid == inst) & (ts >= x_ns) & (ts < x_ns + within_ns)
    if not ok.any():
        return math.nan
    return float(px[np.flatnonzero(ok)[0]])


def pnl_sessions(g: Grid, i: int, arm: str) -> tuple[int, ...]:
    """Session indexes on which an event books P&L (A7)."""
    return (i - 2, i - 1, i) if arm.startswith("H1") else (i, i + 1, i + 2)


def book_event(  # noqa: PLR0912 (one branch per drop reason, two arms)
    g: Grid, ev: Event, arm: str, prices: PriceBook, excluded: frozenset[date]
) -> Booked | str:
    """Gross bookings and orders of one event (A3-A8); a string gives the drop reason."""
    i = g.pos(ev.day)
    pre = arm.startswith("H1")
    if (pre and i < 3) or (not pre and i + 2 >= len(g.days)):
        return "outside_grid"
    sess = pnl_sessions(g, i, arm)
    if any(g.days[k] in excluded for k in sess):
        return "excluded"
    w = fly_weights(ev.centre, ev.wings)
    if not pre:
        w = {r: -v for r, v in w.items()}
    gross: dict[date, float] = defaultdict(float)
    seg: dict[str, float] = defaultdict(float)
    orders: list[Order] = []

    def order(k: int, ts: int, root: str, tag: str, qty: float, *, roll: bool) -> Order:
        c = g.col(root)
        return Order(
            eid=ev.eid, ts=ts, root=root, tag=tag, qty=qty, day=g.days[k], roll=roll,
            stress_unit=stress_unit_bp(root, float(g.dv01[k, c])),
        )  # fmt: skip

    for r, wr in w.items():
        c = g.col(r)
        rows = range(i - 3, i + 1) if pre else range(i, i + 3)
        if any(g.inst[k, c] < 0 for k in rows):
            return "no_mark"
        days_ret = (i - 2, i - 1) if pre else (i + 1, i + 2)
        if not all(np.isfinite(g.ret[k, c]) for k in days_ret):
            return "roll_gap"
        for k in days_ret:
            gross[g.days[k]] += wr * float(g.ret[k, c])
            seg[f"T{k - i:+d}"] += wr * float(g.ret[k, c])
        inst = int(g.inst[i, c])
        if pre:
            x = ev.close_ns - 5 * MIN_NS
            px = price_before(prices, r, ev.day, inst, x, 15 * MIN_NS)
            stub = (px - g.prev_px[i, c]) * 100.0 / g.dv01[i - 1, c]
            orders.append(order(i - 3, int(g.mark_ns[i - 3]), r, "new", wr, roll=False))
            rolls = (i - 2, i - 1)
            exit_order = order(i, x, r, "new", -wr, roll=False)
            seg_name = "T_pre_close"
        else:
            x = ev.close_ns + 5 * MIN_NS
            px = price_before(prices, r, ev.day, inst, x, 5 * MIN_NS)
            if not math.isfinite(px):
                px = price_after(prices, r, ev.day, inst, x, 5 * MIN_NS)
            stub = (g.mark_px[i, c] - px) * 100.0 / g.dv01[i, c]
            orders.append(order(i, x, r, "new", wr, roll=False))
            rolls = (i, i + 1)
            k2 = i + 2
            tag = "old" if g.roll_out[k2, c] else "new"
            exit_order = order(k2, int(g.mark_ns[k2]), r, tag, -wr, roll=False)
            seg_name = "T_post_close"
        if not math.isfinite(stub):
            return "no_price"
        gross[ev.day] += wr * stub
        seg[seg_name] += wr * stub
        for k in rolls:
            if g.roll_out[k, c]:
                ts = int(g.mark_ns[k])
                orders.append(order(k, ts, r, "old", -wr, roll=True))
                orders.append(order(k, ts, r, "new", wr, roll=True))
        orders.append(exit_order)
    return Booked(
        eid=ev.eid, day=ev.day, tenor=ev.tenor, centre=ev.centre, gross=dict(gross),
        segments=dict(seg), orders=orders,
    )  # fmt: skip


def net_costs(
    books: Sequence[Booked], cost_fn: Callable[[str, float], float] = desk_order_bp
) -> None:
    """A8: net same-time orders per (root, contract), allocate the cost back by order size."""
    buckets: dict[tuple[int, str, str], list[tuple[Booked, Order]]] = defaultdict(list)
    for b in books:
        b.cost, b.stress = defaultdict(float), defaultdict(float)
        for o in b.orders:
            buckets[(o.ts, o.root, o.tag)].append((b, o))
    for (_, root, _), members in buckets.items():
        net = sum(o.qty for _, o in members)
        size = sum(abs(o.qty) for _, o in members)
        if size == 0:
            continue
        cost = cost_fn(root, abs(net))
        stress = abs(net) * members[0][1].stress_unit
        for b, o in members:
            share = abs(o.qty) / size
            b.cost[o.day] += cost * share
            b.stress[o.day] += stress * share
    for b in books:
        b.cost, b.stress = dict(b.cost), dict(b.stress)


def month_end_sessions(days: Sequence[date], last_n: int = 2) -> frozenset[date]:
    """The last ``last_n`` sessions of each calendar month (A7a)."""
    s = pd.Series(list(days))
    key = s.map(lambda d: (d.year, d.month))
    rank = s.groupby(key).cumcount(ascending=False)
    return frozenset(s[rank < last_n])


def fomc_sessions(days: Sequence[date], fomc: Iterable[date]) -> frozenset[date]:
    """Sessions F-2..F+1 around each scheduled FOMC statement F (A7b)."""
    out: set[date] = set()
    for f in fomc:
        i = bisect.bisect_left(days, f)
        if i == len(days) or days[i] != f:
            continue
        out.update(days[k] for k in range(max(i - 2, 0), min(i + 2, len(days))))
    return frozenset(out)


def eom_proxy(g: Grid) -> pd.Series:
    """A11: long ZN booked on E-2, E-1, E of every month (no cost)."""
    c = g.col("ZN")
    ends = sorted(month_end_sessions(g.days, 1))
    out = pd.Series(0.0, index=pd.Index(g.days))
    for e in ends:
        i = g.pos(e)
        for k in (i - 2, i - 1, i):
            if k >= 0 and np.isfinite(g.ret[k, c]):
                out.iloc[k] = float(g.ret[k, c])
    return out


# ------------------------------------------------------------------ statistics


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    n = len(x)
    e = x - x.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> float:
    """A9: mean over the largest of the iid, NW 10 and NW 21 standard errors."""
    x = np.asarray(x, dtype=float)
    if len(x) < 3 or not np.any(x):
        return math.nan
    se = max(float(x.std(ddof=1)) / math.sqrt(len(x)), nw_se(x, 10), nw_se(x, 21))
    return float(x.mean() / se) if se > 0 else math.nan


def iid_t(x: FloatArray) -> float:
    """Per-trade iid t."""
    x = np.asarray(x, dtype=float)
    if len(x) < 3:
        return math.nan
    sd = float(x.std(ddof=1))
    return float(x.mean() / (sd / math.sqrt(len(x)))) if sd > 0 else math.nan


def p_two(t: float) -> float:
    """Two-sided normal p of a t statistic."""
    return math.erfc(abs(t) / math.sqrt(2)) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(((p if math.isfinite(p) else 1.0, k) for k, p in ps.items()))
    m, out, run = len(items), {}, 0.0
    for j, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - j) * p))
        out[k] = run
    return out


def daily_series(books: Sequence[Booked], days: Sequence[date], what: str) -> pd.Series:
    """Per-session sum of gross, net or stress-net bookings over ``days`` (zero elsewhere)."""
    s: dict[date, float] = defaultdict(float)
    for b in books:
        for d, v in b.gross.items():
            s[d] += v
        if what == "net":
            for d, v in b.cost.items():
                s[d] -= v
        elif what == "stress":
            for d, v in b.stress.items():
                s[d] -= v
    return pd.Series([s.get(d, 0.0) for d in days], index=pd.Index(days), dtype=float)


def window_days(g: Grid, w: str) -> list[date]:
    """C1 sessions inside a window."""
    lo, hi = WINDOWS[w]
    return [d for d in g.days if lo <= d <= hi]


def trade_table(books: Sequence[Booked]) -> pd.DataFrame:
    """One row per event: day, tenor, centre, gross, cost, stress, round trip, net."""
    return pd.DataFrame(
        {
            "day": [b.day for b in books],
            "tenor": [b.tenor for b in books],
            "centre": [b.centre for b in books],
            "gross": [b.gross_total for b in books],
            "cost": [sum(b.cost.values()) for b in books],
            "stress_cost": [sum(b.stress.values()) for b in books],
            "rt": [b.round_trip for b in books],
        }
    ).assign(
        net=lambda t: t["gross"] - t["cost"], stress_net=lambda t: t["gross"] - t["stress_cost"]
    )


def window_stats(books: Sequence[Booked], g: Grid, w: str, eom: pd.Series) -> dict[str, Any]:
    """A9 statistics of one arm in one window."""
    lo, hi = WINDOWS[w]
    inw = [b for b in books if lo <= b.day <= hi]
    days = window_days(g, w)
    net = daily_series(books, days, "net")
    gross_d = daily_series(books, days, "gross")
    stress_d = daily_series(books, days, "stress")
    out: dict[str, Any] = {"trades": len(inw), "sessions": len(days)}
    if not inw:
        return out
    t = trade_table(inw)
    years = (hi - lo).days / 365.25 + 1 / 365.25
    total = float(net.sum())
    best5 = net.sort_values(ascending=False).iloc[:5]
    by_year = {
        int(y): {
            "trades": int((t["day"].map(lambda d: d.year) == y).sum()),
            "net_bp_per_trade": float(t.loc[t["day"].map(lambda d: d.year) == y, "net"].mean()),
            "daily_net_sum_bp": float(net[[d.year == y for d in net.index]].sum()),
        }
        for y in range(lo.year, hi.year + 1)
    }
    year_sums = {y: v["daily_net_sum_bp"] for y, v in by_year.items()}
    out |= {
        "trades_per_year": len(inw) / years,
        "trade": {
            "gross_bp": float(t["gross"].mean()),
            "net_bp": float(t["net"].mean()),
            "cost_bp": float(t["cost"].mean()),
            "round_trip_bp": float(t["rt"].mean()),
            "stress_net_bp": float(t["stress_net"].mean()),
            "gross_over_rt": float(t["gross"].mean() / t["rt"].mean()),
            "sd_net_bp": float(t["net"].std(ddof=1)) if len(t) > 1 else math.nan,
            "t": iid_t(t["net"].to_numpy()),
            "hit_rate": float((t["net"] > 0).mean()),
            "sharpe_annual": float(
                t["net"].mean() / t["net"].std(ddof=1) * math.sqrt(len(t) / years)
            )
            if len(t) > 2
            else math.nan,
        },
        "daily": {
            "mean": float(net.mean()),
            "t_floored": floored_t(net.to_numpy()),
            "t_nw21": float(net.mean() / nw_se(net.to_numpy(), 21)) if net.any() else math.nan,
            "ex_best5_mean": float(net.drop(best5.index).mean()),
            "top5_share": float(best5.sum() / total) if total > 0 else math.nan,
            "max_year_share": float(max(year_sums.values()) / total) if total > 0 else math.nan,
            "sharpe_annual": float(net.mean() / net.std(ddof=1) * math.sqrt(252))
            if net.std(ddof=1) > 0
            else math.nan,
        },
        "daily_gross": {"t_floored": floored_t(gross_d.to_numpy())},
        "daily_stress": {"t_floored": floored_t(stress_d.to_numpy())},
        "corr_eom1": float(np.corrcoef(net.to_numpy(), eom.reindex(net.index).to_numpy())[0, 1]),
        "by_year": by_year,
        "by_tenor": {
            str(k): {
                "trades": len(v),
                "gross_bp": float(v["gross"].mean()),
                "net_bp": float(v["net"].mean()),
            }
            for k, v in t.groupby("tenor")
        },
        "segments_gross_bp": {
            k: float(np.mean([b.segments.get(k, 0.0) for b in inw]))
            for k in sorted({k for b in inw for k in b.segments})
        },
    }
    return out


def l0_gates(books: Sequence[Booked], st: Mapping[str, Any]) -> dict[str, Any]:
    """A10 L0 gates on development."""
    dev = st["development"]
    t = trade_table(
        [b for b in books if WINDOWS["development"][0] <= b.day <= WINDOWS["development"][1]]
    )
    subs = [float(t.loc[[lo <= d <= hi for d in t["day"]], "net"].sum()) for lo, hi in SUBPERIODS]
    mean_net = dev["trade"]["net_bp"]
    mde = 2.0 * dev["trade"]["sd_net_bp"] / math.sqrt(4 * dev["trades_per_year"])
    checks = {
        "t_floored_ge_2": dev["daily"]["t_floored"] >= 2.0,
        "subperiods_2_of_3": sum(s > 0 for s in subs) >= 2,
        "gross_ge_3x_rt": dev["trade"]["gross_over_rt"] >= 3.0,
        "validation_mde_le_mean": mde <= mean_net,
    }
    return {
        "subperiod_net_sums_bp": subs,
        "validation_mde_bp": mde,
        "underpowered": dev["trades"] < 100,
        "checks": checks,
        "passes_l0": all(checks.values()),
    }


def admission(st: Mapping[str, Any], corr_pooled: float) -> dict[str, Any]:
    """A10 book admission."""
    dev, val, rec = st["development"], st["validation"], st["recent"]
    checks = {
        "net_gt0_dev": dev["daily"]["mean"] > 0,
        "net_gt0_val": val["daily"]["mean"] > 0,
        "dev_t_ge_1": dev["daily"]["t_floored"] >= 1.0,
        "ex_best5_gt0_dev": dev["daily"]["ex_best5_mean"] > 0,
        "ex_best5_gt0_val": val["daily"]["ex_best5_mean"] > 0,
        "year_cap_dev_40": dev["daily"]["max_year_share"] <= 0.40,
        "year_cap_val_60": val["daily"]["max_year_share"] <= 0.60,
        "eom1_corr_lt_0p3": abs(corr_pooled) < 0.3,
        "recent_net_gt0": rec.get("daily", {}).get("mean", math.nan) > 0,
    }
    return {
        "checks": checks,
        "corr_eom1_pooled": corr_pooled,
        "book_candidate": all(checks.values()),
    }


def run_aucsect() -> dict[str, Any]:
    """AUCSECT-1: every arm, window and gate."""
    g = load_grid()
    auc = load_auctions()
    events, dropped = build_events(auc, g)
    need: dict[str, set[date]] = defaultdict(set)
    for ev in events:
        for r in (ev.centre, *ev.wings):
            need[r].add(ev.day)
    prices: dict[tuple[str, date], tuple[IntArray, IntArray, FloatArray]] = {}
    for r, ds in need.items():
        for d, bars in load_intraday(r, tuple(sorted(ds))).items():
            prices[(r, d)] = bars
    me = month_end_sessions(g.days)
    fo = fomc_sessions(g.days, load_fomc())
    bb = load_buybacks()
    exclusions = {"H1": me | fo | bb, "H2": me | fo | bb, "H1all": bb}
    eom = eom_proxy(g)
    arms: dict[str, Any] = {}
    all_books: dict[str, list[Booked]] = {}
    for arm, excl in exclusions.items():
        books: list[Booked] = []
        reasons: dict[str, int] = defaultdict(int)
        for ev in events:
            res = book_event(g, ev, arm, prices, frozenset(excl))
            if isinstance(res, str):
                reasons[res] += 1
            else:
                books.append(res)
        net_costs(books)
        all_books[arm] = books
        st = {w: window_stats(books, g, w, eom) for w in WINDOWS}
        pooled_days = window_days(g, "development") + window_days(g, "validation")
        pooled = daily_series(books, pooled_days, "net")
        corr = float(np.corrcoef(pooled.to_numpy(), eom.reindex(pooled.index).to_numpy())[0, 1])
        arms[arm] = {
            "windows": st,
            "dropped": dict(reasons),
            "l0": l0_gates(books, st),
            "admission": admission(st, corr),
        }
    for w in WINDOWS:
        ps = {
            a: p_two(arms[a]["windows"][w].get("daily", {}).get("t_floored", math.nan))
            for a in ("H1", "H2")
        }
        for a, p in holm(ps).items():
            arms[a].setdefault("holm_p", {})[w] = p
            arms[a].setdefault("p_raw", {})[w] = ps[a]
    h1, h2 = all_books["H1"], all_books["H2"]
    pooled_days = window_days(g, "development") + window_days(g, "validation")
    corr_h1h2 = float(
        np.corrcoef(daily_series(h1, pooled_days, "net"), daily_series(h2, pooled_days, "net"))[
            0, 1
        ]
    )
    return {
        "events": len(events),
        "events_by_tenor": {k: sum(e.tenor == k for e in events) for k in TENORS},
        "dropped_before_arms": dropped,
        "excluded_sessions": {"month_end": len(me), "fomc": len(fo), "buyback": len(bb)},
        "close_times": {
            str(k): int(v)
            for k, v in pd.Series(
                [pd.Timestamp(e.close_ns, tz=NY).strftime("%H:%M") for e in events]
            )
            .value_counts()
            .items()
        },
        "arms": arms,
        "corr_h1_h2_daily_pooled": corr_h1h2,
    }


# ================================================================== XSROOT-WF-1


def weekly_index(days: Sequence[date]) -> list[int]:
    """X1: index of the last session of each ISO week."""
    keys = [d.isocalendar()[:2] for d in days]
    return [i for i in range(len(days)) if i == len(days) - 1 or keys[i + 1] != keys[i]]


def price_features(ret: pd.Series) -> pd.DataFrame:
    """X3 value and momentum from one root's daily ``long_ret_bp`` (marked sessions; causal).

    NaN returns (roll gaps) count as zero. Momentum at 20, 65, 260 sessions; value = cumulative
    return minus its 260-session mean.
    """
    r = ret.fillna(0.0)
    cum = r.cumsum()
    n4, n13, n52 = MOM_WINDOWS
    return pd.DataFrame(
        {
            "value": cum - cum.rolling(VALUE_WINDOW, min_periods=VALUE_WINDOW).mean(),
            "mom4": r.rolling(n4, min_periods=n4).sum(),
            "mom13": r.rolling(n13, min_periods=n13).sum(),
            "mom52": r.rolling(n52, min_periods=n52).sum(),
        },
        index=ret.index,
    )


def asof_value(times_ns: IntArray, values: FloatArray, at_ns: int) -> float:
    """Latest value with time strictly before ``at_ns``; NaN if none."""
    j = int(np.searchsorted(times_ns, at_ns, side="left")) - 1
    return float(values[j]) if j >= 0 else math.nan


def auction_days_by_root(auc: pd.DataFrame, g: Grid) -> dict[str, list[tuple[date, date]]]:
    """(auction day, announcement day) per root by the A2 centre map (X3 auction cycle)."""
    out: dict[str, list[tuple[date, date]]] = defaultdict(list)
    for row in auc.itertuples(index=False):
        if row.tenor not in TENORS:
            continue
        k = g.first_at_or_after(row.auction_date)
        first = g.days[max(min(k, len(g.days) - 1) - 3, 0)]
        cw = centre_and_wings(row.tenor, first)
        if cw is not None:
            ann = (
                row.announcement_date
                if isinstance(row.announcement_date, date)
                else row.auction_date
            )
            out[cw[0]].append((row.auction_date, ann))
    return {r: sorted(v) for r, v in out.items()}


def auction_cycle(
    g: Grid, f_idx: int, auctions: Sequence[tuple[date, date]]
) -> tuple[float, float]:
    """X3: sessions to the next announced auction (cap 10) and since the last (cap 30)."""
    f = g.days[f_idx]
    nxt = [a for a, ann in auctions if a > f and ann <= f]
    past = [a for a, _ in auctions if a <= f]
    to_next = float(AUC_NEXT_CAP)
    if nxt:
        to_next = float(min(g.first_at_or_after(min(nxt)) - f_idx, AUC_NEXT_CAP))
    since = float(AUC_SINCE_CAP)
    if past:
        since = float(min(f_idx - (g.first_at_or_after(max(past))), AUC_SINCE_CAP))
    return to_next, since


def rank_scale(x: FloatArray) -> FloatArray:
    """Cross-sectional rank scaled to [-1, 1]; missing -> 0 (X4)."""
    out = np.zeros(len(x))
    ok = np.isfinite(x)
    n = int(ok.sum())
    if n >= 2:
        r = pd.Series(x[ok]).rank(method="average").to_numpy()
        out[ok] = (r - 1) / (n - 1) * 2 - 1
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """Weekly rows (F, root): raw and ranked features, target, week returns (X1-X4)."""

    f_days: tuple[date, ...]
    end_days: tuple[date, ...]
    f_idx: tuple[int, ...]
    end_idx: tuple[int, ...]
    week: IntArray  # row -> week number
    root: IntArray  # row -> root column
    raw: FloatArray  # rows x features
    feat: FloatArray  # ranked
    y: FloatArray  # relative week return
    week_ret: FloatArray  # weeks x roots, absolute (NaN absent)
    first_row_week: int  # first week used for training (X4)


def week_returns(
    g: Grid, f_idx: Sequence[int], end_idx: Sequence[int], skip: frozenset[date]
) -> FloatArray:
    """X2: sum of ``long_ret_bp`` over (F, next F] per root; NaN when unmarked at F or next F."""
    out = np.full((len(f_idx), len(g.roots)), np.nan)
    keep = np.array([d not in skip for d in g.days])
    for j, (a, b) in enumerate(zip(f_idx, end_idx, strict=True)):
        if b <= a:
            continue
        present = (g.inst[a] >= 0) & (g.inst[b] >= 0)
        seg = np.where(np.isfinite(g.ret[a + 1 : b + 1]), g.ret[a + 1 : b + 1], 0.0)
        seg = seg * keep[a + 1 : b + 1, None]
        out[j] = np.where(present, seg.sum(axis=0), np.nan)
    return out


def raw_features(g: Grid, f_idx: Sequence[int]) -> FloatArray:
    """X3 raw features, weeks x roots x features."""
    auc = auction_days_by_root(load_auctions(), g)
    tff = load_tff()
    nf = len(FEATURES)
    out = np.full((len(f_idx), len(g.roots), nf), np.nan)
    fi = np.asarray(f_idx)
    for c, r in enumerate(g.roots):
        marked = g.inst[:, c] >= 0
        sel = np.flatnonzero(marked)
        ret = pd.Series(g.ret[sel, c], index=pd.DatetimeIndex(g.mark_ns[sel]).tz_localize("UTC"))
        pf = price_features(ret)
        full = pd.DataFrame(np.nan, index=range(len(g.days)), columns=pf.columns)
        full.iloc[sel] = pf.to_numpy()
        sp = load_second_px(r)
        second = pd.Series(sp["px"].to_numpy(dtype=float), index=sp["session_date"])
        px2 = second.reindex(pd.Index(g.days)).to_numpy(dtype=float)
        carry = (g.mark_px[:, c] - px2) * 100.0 / g.dv01[:, c]
        carry_s = pd.Series(np.where(marked, carry, np.nan))
        carry_s = carry_s.iloc[sel].ffill(limit=CARRY_FFILL).reindex(range(len(g.days)))
        oi = load_oi(r)
        oi_ns = oi["oi_at"].array.asi8.astype(np.int64)
        order = np.argsort(oi_ns, kind="stable")
        oi_ns, oi_v = oi_ns[order], oi["oi"].to_numpy(dtype=float)[order]
        oi_chg = np.log(oi_v / np.r_[np.full(OI_LAG, np.nan), oi_v[:-OI_LAG]])
        t = tff.loc[tff["contract_code"] == TFF_CODE[r]]
        oi_t = t["open_interest_contracts"].to_numpy(dtype=float)
        am = (t["asset_mgr_long_contracts"] - t["asset_mgr_short_contracts"]).to_numpy(
            dtype=float
        ) / oi_t
        lev = (t["lev_money_long_contracts"] - t["lev_money_short_contracts"]).to_numpy(
            dtype=float
        ) / oi_t
        am_chg = am - np.r_[np.full(4, np.nan), am[:-4]]
        lev_chg = lev - np.r_[np.full(4, np.nan), lev[:-4]]
        t_ns = t["available_at"].array.asi8.astype(np.int64)
        t_order = np.argsort(t_ns, kind="stable")
        for j, k in enumerate(fi):
            if not marked[k]:
                continue
            at = int(g.mark_ns[k])
            nxt, since = auction_cycle(g, int(k), auc.get(r, []))
            out[j, c] = [
                carry_s.iloc[k],
                full["value"].iloc[k],
                full["mom4"].iloc[k],
                full["mom13"].iloc[k],
                full["mom52"].iloc[k],
                nxt,
                since,
                asof_value(oi_ns, oi_chg, at),
                asof_value(t_ns[t_order], am_chg[t_order], at),
                asof_value(t_ns[t_order], lev_chg[t_order], at),
            ]
    return out


def build_panel(
    g: Grid, raw: FloatArray, f_idx: Sequence[int], end_idx: Sequence[int], skip: frozenset[date]
) -> Panel:
    """X1-X4 rows (only roots with a week return) with ranked features and relative target."""
    wr = week_returns(g, f_idx, end_idx, skip)
    weeks, roots, xs, raws, ys = [], [], [], [], []
    mom52 = FEATURES.index("mom52")
    first_week = next(j for j in range(len(f_idx)) if np.isfinite(raw[j, :, mom52]).sum() >= 5)
    for j in range(len(f_idx)):
        present = np.flatnonzero(np.isfinite(wr[j]))
        if len(present) < 4:
            continue
        ranked = np.column_stack([rank_scale(raw[j, present, f]) for f in range(len(FEATURES))])
        rel = wr[j, present] - wr[j, present].mean()
        for n, c in enumerate(present):
            weeks.append(j)
            roots.append(c)
            xs.append(ranked[n])
            raws.append(raw[j, c])
            ys.append(rel[n])
    return Panel(
        f_days=tuple(g.days[k] for k in f_idx),
        end_days=tuple(g.days[k] for k in end_idx),
        f_idx=tuple(f_idx),
        end_idx=tuple(end_idx),
        week=np.asarray(weeks, dtype=np.int64),
        root=np.asarray(roots, dtype=np.int64),
        raw=np.asarray(raws, dtype=float),
        feat=np.asarray(xs, dtype=float),
        y=np.asarray(ys, dtype=float),
        week_ret=wr,
        first_row_week=first_week,
    )


def permute_within_week(p: Panel, feat: FloatArray, rng: np.random.Generator) -> FloatArray:
    """X8 placebo: permute the feature vectors across the roots present in each week."""
    out = feat.copy()
    for j in np.unique(p.week):
        rows = np.flatnonzero(p.week == j)
        out[rows] = feat[rng.permutation(rows)]
    return out


def train_mask(p: Panel, first_test_day: date, *, since_week: int | None = None) -> BoolArray:
    """X6: rows whose week ended at least 35 days before ``first_test_day`` (past only)."""
    cutoff = first_test_day - timedelta(days=EMBARGO_DAYS)
    ends = np.array([p.end_days[j] <= cutoff for j in range(len(p.f_days))])
    start = p.first_row_week if since_week is None else since_week
    return ends[p.week] & (p.week >= start)


def fit_predict(  # noqa: PLR0917
    x_tr: FloatArray, y_tr: FloatArray, x_te: FloatArray, alpha: float, depth: int, leaf: int
) -> tuple[FloatArray, FloatArray]:
    """Ridge and tree predictions for ``x_te``."""
    ridge = Ridge(alpha=alpha).fit(x_tr, y_tr)
    tree = DecisionTreeRegressor(max_depth=depth, min_samples_leaf=leaf, random_state=0).fit(
        x_tr, y_tr
    )
    return ridge.predict(x_te), tree.predict(x_te)


def combine(p: Panel, rows: IntArray, ridge: FloatArray, tree: FloatArray) -> FloatArray:
    """X5: mean of the two models' cross-sectional rank scores; tiny ridge tie-break."""
    out = np.zeros(len(rows))
    wk = p.week[rows]
    for j in np.unique(wk):
        m = wk == j
        rr = rank_scale(ridge[m])
        rt = rank_scale(tree[m])
        out[m] = (rr + rt) / 2 + 1e-9 * rr
    return out


def weekly_ic(p: Panel, rows: IntArray, pred: FloatArray) -> float:
    """Mean weekly Spearman IC of ``pred`` against the target."""
    wk = p.week[rows]
    ics = []
    for j in np.unique(wk):
        m = wk == j
        a, b = rank_scale(pred[m]), rank_scale(p.y[rows][m])
        if a.std() > 0 and b.std() > 0:
            ics.append(float(np.corrcoef(a, b)[0, 1]))
    return float(np.mean(ics)) if ics else math.nan


def first_week_of(p: Panel, lo: date, hi: date) -> list[int]:
    """Weeks whose F lies in [lo, hi]."""
    return [j for j, d in enumerate(p.f_days) if lo <= d <= hi]


def tune(p: Panel, feat: FloatArray) -> dict[str, Any]:
    """X5: hyperparameters by inner-validation IC (2015-2016 after training on F <= 2014)."""
    val_weeks = first_week_of(p, *TUNE_VAL)
    first_val = p.f_days[val_weeks[0]]
    tr = train_mask(p, first_val) & np.array([p.f_days[j] <= TUNE_TRAIN_END for j in p.week])
    te = np.flatnonzero(np.isin(p.week, val_weeks))
    ridge_ic = {}
    for a in RIDGE_ALPHAS:
        pred = Ridge(alpha=a).fit(feat[tr], p.y[tr]).predict(feat[te])
        ridge_ic[a] = weekly_ic(p, te, pred)
    tree_ic = {}
    for d, leaf in TREE_GRID:
        m = DecisionTreeRegressor(max_depth=d, min_samples_leaf=leaf, random_state=0).fit(
            feat[tr], p.y[tr]
        )
        tree_ic[(d, leaf)] = weekly_ic(p, te, m.predict(feat[te]))
    best_a = max(RIDGE_ALPHAS, key=lambda a: (round(ridge_ic[a], 12), -RIDGE_ALPHAS.index(a)))
    best_t = max(TREE_GRID, key=lambda k: (round(tree_ic[k], 12), -TREE_GRID.index(k)))
    return {
        "alpha": best_a,
        "depth": best_t[0],
        "leaf": best_t[1],
        "ridge_ic": {str(k): v for k, v in ridge_ic.items()},
        "tree_ic": {f"d{k[0]}_leaf{k[1]}": v for k, v in tree_ic.items()},
        "train_rows": int(tr.sum()),
        "val_rows": len(te),
    }


def walk_forward(
    p: Panel, feat: FloatArray, hp: Mapping[str, Any]
) -> tuple[FloatArray, dict[int, int]]:
    """X6: forecast of every test-year row from a model fitted on earlier weeks only."""
    fc = np.full(len(p.y), np.nan)
    n_train: dict[int, int] = {}
    for y in WF_YEARS:
        weeks = first_week_of(p, date(y, 1, 1), date(y, 12, 31))
        if not weeks:
            continue
        tr = train_mask(p, p.f_days[weeks[0]])
        te = np.flatnonzero(np.isin(p.week, weeks))
        ridge, tree = fit_predict(feat[tr], p.y[tr], feat[te], hp["alpha"], hp["depth"], hp["leaf"])
        fc[te] = combine(p, te, ridge, tree)
        n_train[y] = int(tr.sum())
    return fc, n_train


def positions(p: Panel, fc: FloatArray) -> FloatArray:
    """X7: +1 on the top two, -1 on the bottom two forecasts per week (weeks x roots)."""
    pos = np.zeros((len(p.f_days), p.week_ret.shape[1]))
    for j in np.unique(p.week[np.isfinite(fc)]):
        rows = np.flatnonzero((p.week == j) & np.isfinite(fc))
        order = rows[np.argsort(fc[rows], kind="stable")]
        pos[j, p.root[order[-2:]]] = 1.0
        pos[j, p.root[order[:2]]] = -1.0
    return pos


def weekly_pnl(
    g: Grid, p: Panel, pos: FloatArray, skip: frozenset[date], weeks: Sequence[int]
) -> pd.DataFrame:
    """X7: gross, desk cost and stress cost per traded week (positions carry week to week)."""
    rows = []
    prev = np.zeros(pos.shape[1])
    weeks = sorted(weeks)
    for n, j in enumerate(weeks):
        a, b = p.f_idx[j], p.end_idx[j]
        cur = pos[j]
        gross = float(np.nansum(cur * np.where(np.isfinite(p.week_ret[j]), p.week_ret[j], 0.0)))
        cost = stress = 0.0
        for c, r in enumerate(g.roots):
            su = stress_unit_bp(r, float(g.dv01[a, c])) if np.isfinite(g.dv01[a, c]) else 0.0
            q = (abs(prev[c]), abs(cur[c])) if g.roll_out[a, c] else (abs(cur[c] - prev[c]),)
            cost += sum(desk_order_bp(r, v) for v in q)
            stress += su * sum(q)
            if cur[c] != 0:
                for k in range(a + 1, b):
                    if g.roll_out[k, c]:
                        cost += 2 * desk_order_bp(r, cur[c])
                        stress += 2 * abs(cur[c]) * stress_unit_bp(r, float(g.dv01[k, c]))
        last = n == len(weeks) - 1
        if last:  # close out at the end of the series
            for c, r in enumerate(g.roots):
                cost += desk_order_bp(r, cur[c])
                if cur[c]:
                    stress += abs(cur[c]) * stress_unit_bp(r, float(g.dv01[b, c]))
        rows.append(
            {"week": j, "f": p.f_days[j], "gross": gross, "cost": cost, "stress_cost": stress}
        )
        prev = cur
    df = pd.DataFrame(rows)
    return df.assign(net=df["gross"] - df["cost"], stress_net=df["gross"] - df["stress_cost"])


def sharpe(x: FloatArray, per_year: float = 52.0) -> float:
    """Annualised Sharpe of a weekly series."""
    x = np.asarray(x, dtype=float)
    sd = float(x.std(ddof=1)) if len(x) > 1 else math.nan
    return float(x.mean() / sd * math.sqrt(per_year)) if sd > 0 else math.nan


def wf_stats(pnl: pd.DataFrame, years: Sequence[int], p: Panel, fc: FloatArray) -> dict[str, Any]:
    """X8 statistics of the weeks whose F lies in ``years``."""
    sub = pnl.loc[pnl["f"].map(lambda d: d.year in years)]
    by_year = {
        int(y): float(v["net"].sum()) for y, v in sub.groupby(sub["f"].map(lambda d: d.year))
    }
    rows = np.flatnonzero(np.isin(p.week, sub["week"].to_numpy()) & np.isfinite(fc))
    return {
        "weeks": len(sub),
        "gross_bp_per_week": float(sub["gross"].mean()),
        "net_bp_per_week": float(sub["net"].mean()),
        "cost_bp_per_week": float(sub["cost"].mean()),
        "stress_net_bp_per_week": float(sub["stress_net"].mean()),
        "sd_net_bp": float(sub["net"].std(ddof=1)),
        "sharpe_net": sharpe(sub["net"].to_numpy()),
        "sharpe_gross": sharpe(sub["gross"].to_numpy()),
        "sharpe_stress": sharpe(sub["stress_net"].to_numpy()),
        "nw_t_net": desk_cost.nw_t(sub["net"].to_numpy()),
        "nw_t_gross": desk_cost.nw_t(sub["gross"].to_numpy()),
        "hit_rate": float((sub["net"] > 0).mean()),
        "net_by_year_bp": by_year,
        "years_positive": int(sum(v > 0 for v in by_year.values())),
        "ic_mean": weekly_ic(p, rows, fc[rows]),
        "gross_over_cost": float(sub["gross"].mean() / sub["cost"].mean())
        if sub["cost"].mean() > 0
        else math.nan,
    }


def wf_sharpe(
    g: Grid, p: Panel, feat: FloatArray, hp: Mapping[str, Any], skip: frozenset[date]
) -> tuple[float, float]:
    """Net Sharpe of 2019-2024 and 2013-2018 for one feature matrix (placebo runs)."""
    fc, _ = walk_forward(p, feat, hp)
    pos = positions(p, fc)
    weeks = [j for j, d in enumerate(p.f_days) if d.year in WF_YEARS]
    pnl = weekly_pnl(g, p, pos, skip, weeks)
    val = pnl.loc[pnl["f"].map(lambda d: d.year in VAL_YEARS), "net"].to_numpy()
    dev = pnl.loc[pnl["f"].map(lambda d: d.year in DEV_YEARS), "net"].to_numpy()
    return sharpe(val), sharpe(dev)


def run_xsroot(n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """XSROOT-WF-1: tune, walk forward, trade, placebo, decide."""
    g = load_grid()
    skip = load_buybacks()
    f_idx = weekly_index(g.days)
    end_idx = [*f_idx[1:], len(g.days) - 1]
    f_idx, end_idx = zip(
        *[(a, b) for a, b in zip(f_idx, end_idx, strict=True) if b > a], strict=True
    )
    raw = raw_features(g, f_idx)
    p = build_panel(g, raw, f_idx, end_idx, skip)
    hp = tune(p, p.feat)
    fc, n_train = walk_forward(p, p.feat, hp)
    pos = positions(p, fc)
    weeks = [j for j, d in enumerate(p.f_days) if d.year in WF_YEARS]
    pnl = weekly_pnl(g, p, pos, skip, weeks)
    st = {
        "development": wf_stats(pnl, DEV_YEARS, p, fc),
        "validation": wf_stats(pnl, VAL_YEARS, p, fc),
    }
    placebo_val, placebo_dev = [], []
    for k in range(n_placebo):
        xp = permute_within_week(p, p.feat, np.random.default_rng(k))
        sv, sd = wf_sharpe(g, p, xp, hp, skip)
        placebo_val.append(sv)
        placebo_dev.append(sd)
    pv = np.asarray(placebo_val)
    pd_ = np.asarray(placebo_dev)
    val = st["validation"]
    p95 = float(np.percentile(pv, 95)) if len(pv) else math.nan
    checks = {
        "sharpe_ge_0p7": val["sharpe_net"] >= 0.7,
        "nw_t_ge_2": val["nw_t_net"] >= 2.0,
        "years_pos_ge_4_of_6": val["years_positive"] >= 4,
        "above_placebo_p95": val["sharpe_net"] > p95,
    }
    for w, arr in (("validation", pv), ("development", pd_)):
        real = st[w]["sharpe_net"]
        st[w]["placebo"] = {
            "runs": len(arr),
            "p95_sharpe": float(np.percentile(arr, 95)) if len(arr) else math.nan,
            "mean_sharpe": float(arr.mean()) if len(arr) else math.nan,
            "share_ge_real": float((arr >= real).mean()) if len(arr) else math.nan,
        }
    coverage = {f: float(np.isfinite(p.raw[:, i]).mean()) for i, f in enumerate(FEATURES)}
    turnover = float(
        np.mean([np.abs(pos[j] - pos[weeks[n - 1]]).sum() for n, j in enumerate(weeks) if n > 0])
    )
    return {
        "rows": len(p.y),
        "weeks_total": len(p.f_days),
        "first_train_week": p.f_days[p.first_row_week].isoformat(),
        "hyperparameters": hp,
        "train_rows_by_year": n_train,
        "feature_coverage": coverage,
        "units_traded_per_week": turnover,
        "windows": st,
        "decision": {"checks": checks, "passes": all(checks.values())},
        "per_root_long_short_weeks": {
            r: {"long": int((pos[weeks, c] > 0).sum()), "short": int((pos[weeks, c] < 0).sum())}
            for c, r in enumerate(g.roots)
        },
    }


# ================================================================== outputs


def clean(obj: Any) -> Any:  # noqa: PLR0911
    """JSON-safe copy (finite floats rounded, dates as ISO strings)."""
    if isinstance(obj, Mapping):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [clean(v) for v in obj]
    if isinstance(obj, date):
        return obj.isoformat()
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


def check_candidate_id(cid: str) -> str:
    """Candidate ids are exactly ``<ID>/<arm>/<build>``."""
    parts = cid.split("/")
    if len(parts) != 3 or parts[2] != BUILD or not all(parts):
        msg = f"bad candidate id {cid!r}"
        raise ValueError(msg)
    return cid


def _adder(rows: list[Row], cid: str, code: str) -> Callable[[str, str, Any, str, int], None]:
    check_candidate_id(cid)

    def add(sample: str, metric: str, value: Any, unit: str, n: int) -> None:
        if value is None:
            return
        v = float(value)
        if not math.isfinite(v):
            return
        rows.append({
            "candidate_id": cid, "run_id": RUN_ID, "sample": sample, "metric": metric,
            "value": round(v, 6), "unit": unit, "n_obs": int(n), "cost_id": COST_ID,
            "code": code, "status": "ok", "note": NOTE,
        })  # fmt: skip

    return add


def auc_trial_rows(arm: str, a: Mapping[str, Any], code: str) -> list[Row]:
    """trials.jsonl rows of one AUCSECT-1 arm (schema of claude/b41a1)."""
    rows: list[Row] = []
    add = _adder(rows, f"AUCSECT-1/{arm}/{BUILD}", code)
    for sample, s in a["windows"].items():
        n = int(s["trades"])
        add(sample, "n", n, "count", n)
        if not n:
            continue
        tr = s["trade"]
        for m, u in (
            ("gross_bp", "bp"), ("net_bp", "bp"), ("round_trip_bp", "bp"), ("stress_net_bp", "bp"),
            ("gross_over_rt", "ratio"), ("t", "t"), ("hit_rate", "ratio"),
        ):  # fmt: skip
            add(sample, f"{m}_per_trade" if u == "bp" else f"trade_{m}", tr.get(m), u, n)
        dl = s["daily"]
        add(sample, "trade_top5_share", dl.get("top5_share"), "ratio", n)
        add(sample, "daily_net_mean_bp", dl.get("mean"), "bp", s["sessions"])
        add(sample, "daily_t_floored", dl.get("t_floored"), "t", s["sessions"])
        add(sample, "daily_t_nw21", dl.get("t_nw21"), "t", s["sessions"])
        add(sample, "gross_daily_t_floored", s["daily_gross"].get("t_floored"), "t", s["sessions"])
        add(
            sample, "stress_daily_t_floored", s["daily_stress"].get("t_floored"), "t", s["sessions"]
        )
        add(sample, "corr_eom1", s.get("corr_eom1"), "corr", s["sessions"])
        for y, v in s["by_year"].items():
            add(sample, f"net_bp_per_trade_{y}", v.get("net_bp_per_trade"), "bp", v["trades"])
        if arm in a.get("holm_p", {}) or "holm_p" in a:
            add(sample, "holm_p", a.get("holm_p", {}).get(sample), "p", n)
    dev_n = int(a["windows"]["development"]["trades"])
    add("development", "l0_pass", float(a["l0"]["passes_l0"]), "pass", dev_n)
    add("development", "validation_mde_bp_per_trade", a["l0"]["validation_mde_bp"], "bp", dev_n)
    val_n = int(a["windows"]["validation"]["trades"])
    add("validation", "book_candidate", float(a["admission"]["book_candidate"]), "pass", val_n)
    return rows


def xs_trial_rows(x: Mapping[str, Any], code: str) -> list[Row]:
    """trials.jsonl rows of XSROOT-WF-1 (development = 2013-2018 weeks, validation = 2019-2024)."""
    rows: list[Row] = []
    add = _adder(rows, f"XSROOT-WF-1/H1/{BUILD}", code)
    for sample, s in x["windows"].items():
        n = int(s["weeks"])
        add(sample, "n", n, "count", n)
        add(sample, "gross_bp_per_trade", s["gross_bp_per_week"], "bp", n)
        add(sample, "net_bp_per_trade", s["net_bp_per_week"], "bp", n)
        add(sample, "stress_net_bp_per_trade", s["stress_net_bp_per_week"], "bp", n)
        add(sample, "sharpe_annual", s["sharpe_net"], "sharpe", n)
        add(sample, "gross_sharpe_annual", s["sharpe_gross"], "sharpe", n)
        add(sample, "nw_t", s["nw_t_net"], "t", n)
        add(sample, "years_positive", s["years_positive"], "count", n)
        add(sample, "ic_mean", s["ic_mean"], "corr", n)
        add(sample, "placebo_p95_sharpe", s["placebo"]["p95_sharpe"], "sharpe", n)
        for y, v in s["net_by_year_bp"].items():
            add(sample, f"net_bp_sum_{y}", v, "bp", n)
    add(
        "validation",
        "wf_pass",
        float(x["decision"]["passes"]),
        "pass",
        int(x["windows"]["validation"]["weeks"]),
    )
    return rows


def run(n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """Screen both cards, write ``results.json`` and ``trials.jsonl``."""
    code = code_hash()
    auc = run_aucsect()
    xs = run_xsroot(n_placebo)
    rows: list[Row] = []
    for arm in ("H1", "H2", "H1all"):
        rows += auc_trial_rows(arm, auc["arms"][arm], code)
    rows += xs_trial_rows(xs, code)
    results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "unit": "bp of yield per USD 3k DV01 unit",
        "cards": {"AUCSECT-1": auc, "XSROOT-WF-1": xs},
        "sealed_max": {k: v.isoformat() for k, v in sorted(SEALED_MAX.items())},
        "code_sha256": code,
    }
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1, sort_keys=True) + "\n")
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return results


def summary(results: Mapping[str, Any]) -> str:
    """Headline lines (no price levels, no cost parameters)."""
    lines = []
    auc = results["cards"]["AUCSECT-1"]
    for arm, a in auc["arms"].items():
        parts = []
        for w, s in a["windows"].items():
            if not s["trades"]:
                parts.append(f"{w[:3]} n=0")
                continue
            tr = s["trade"]
            parts.append(
                f"{w[:3]} n={s['trades']} g={tr['gross_bp']:+.3f} net={tr['net_bp']:+.3f} "
                f"t={s['daily']['t_floored']:+.2f}"
            )
        lines.append(
            f"AUCSECT-1/{arm}: {'; '.join(parts)}; L0={a['l0']['passes_l0']} "
            f"book={a['admission']['book_candidate']}"
        )
    xs = results["cards"]["XSROOT-WF-1"]
    for w, s in xs["windows"].items():
        lines.append(
            f"XSROOT-WF-1 {w}: weeks={s['weeks']} g={s['gross_bp_per_week']:+.3f} "
            f"net={s['net_bp_per_week']:+.3f} "
            f"SR={s['sharpe_net']:+.2f} t={s['nw_t_net']:+.2f} yrs+={s['years_positive']} "
            f"p95={s['placebo']['p95_sharpe']:+.2f}"
        )
    lines.append(f"XSROOT-WF-1 decision: {xs['decision']}")
    return "\n".join(lines)


if __name__ == "__main__":
    print(summary(run()))
