# ruff: noqa: PLR0917
"""L0 batch 41 screen B1 (Claude, independent build): MBS-1 and SPK-2 closure screens.

Binding rules: ``research/signals/L0/batch_2026-12-09_b41_closure.md``, the card text in
``research/ideas/gap_scan_2026-12-07/GAP_SCAN.md`` (Rank 8 MBS-1, Rank 9 SPK-2, "Exact L0 rule")
and the common rules of batch 31. The numbered rulings are ``RULINGS`` below (also written to
``results.json`` and ``REPORT.md``); they were fixed before any return was computed. Run from the
worktree root::

    uv run --locked python research/signals/L0/claude/b41b1/run_b41b1.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only (no price level,
no trade ledger, no cost parameter). Nothing dated 2025-01-01 or later is loaded.
"""

import csv
import hashlib
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.book.ledger import year_share
from ustalpha.cashrv.cards import se_floor
from ustalpha.config import DATA_DIR
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261209"
COST_ID: Final = "desk-v1"
PANEL_VERSION: Final = "v2"
SEAL: Final = date(2025, 1, 1)
LAST_DAY: Final = date(2024, 12, 31)
K_DV01: Final = desk_cost.DECISION_K
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    "2010-12": (date(2010, 6, 7), date(2012, 12, 31)),
    "2013-15": (date(2013, 1, 1), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
}
EXCLUDED_SESSIONS: Final = frozenset({date(2014, 10, 3)})  # configs/data_quality.csv "exclude"
TICK_POINTS: Final[dict[str, float]] = {"ZN": 1 / 64, "ZF": 1 / 128}  # CME specs; test checks
USD_PER_POINT: Final[dict[str, float]] = {"ZN": 1000.0, "ZF": 1000.0}
FEE_USD_SIDE: Final = 1.25
VAL_YEARS: Final = 4.0
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
CORR_MIN_OBS: Final = 250
# MBS-1
MBS_MOVE_BP: Final = 8.0
MBS_LOOKBACK: Final = 20
# SPK-2
SPK_ROLES: Final = frozenset({"Vice Chair", "Vice Chair for Supervision", "Governor"})
SPK_FIRST: Final = time(8, 0)
SPK_LAST: Final = time(14, 45)
RELEASE_CLOCKS: Final = (time(8, 30), time(10, 0), time(13, 0), time(14, 0))
RELEASE_BEFORE_MIN: Final = 5
RELEASE_AFTER_MIN: Final = 16
SIGNAL_MIN: Final = 15
ENTRY_MIN: Final = 16
EXIT_MIN: Final = 120
STALE_MIN: Final = 10

CODE_HASH: Final = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
LOADED: dict[str, date] = {}

RULINGS: Final = (
    "1 Seal: every read filters year partitions and session dates to <= 2024-12-31 before loading "
    "(1-minute panel and norm bars); the speech CSV is filtered row by row while streaming; the "
    "GSW "
    "curve CSV (unpartitioned) is cut to dates < 2025-01-01 right after parsing. A guard raises on "
    "any later row and records the latest date per input (results.json loaded_through).",
    "2 Windows: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024, one "
    "run, reported apart. An event belongs to the window of its entry session; its daily P&L is "
    "booked on the sessions it spans. An event whose exit would need a session after the last "
    "loaded session (2024-12-31) is dropped and counted. Lookback inputs may precede a window.",
    "3 Data: front-contract 1-minute bars of the rates_1m panel v2 (front = the previous "
    "session's volume leader, data/ref/v1/rolls_volume.parquet; the panel's symbol is checked "
    "against it); bars are labelled by start (available one minute later). Sessions in "
    "configs/data_quality.csv 'exclude' rows (2014-10-03) are dropped; 'flag' rows are kept.",
    "4 Marks (PROCESS 2b C1): the 15:00 mark of session d is the close of the front contract's "
    "last bar starting 14:00-14:59 New York on d; a session without one is skipped (the next "
    "return spans it inside one contract). Rolls: the position rolls at the 15:00 mark of the "
    "last session before the front switches, priced from the next contract's own 14:00-14:59 bar "
    "(norm/v1/ohlcv-1m); a return never spans two contracts. A roll inside a hold costs two "
    "orders. If the next contract has no bar there the return is missing and an event needing it "
    "is dropped (counted).",
    "5 Yield units: return of +1 unit (USD 3k DV01 long) from mark d' to mark d = (P(d) - P(d')) "
    "x 100 / dv01_bp(d'), dv01_bp from ustalpha.risk.dv01.futures_dv01_bp_series (GSW strictly "
    "before the session, RISK-1). The 15:00-to-15:00 ZN yield change dy(d) = minus that return.",
    "6 MBS-1 yield path: Y = cumulative sum of dy over marked sessions (a missing dy counts 0 in "
    "Y and fires no event at its own session). Trigger at d: |dy(d)| > 8 bp; up-break: dy(d) > 0, "
    "Y(d) > max Y(d-20..d-1) and Y(d-1) - Y(d-21) > 0; down-break mirror (Y(d) < min, trend < 0). "
    "The trailing 20-session change ends at d-1 because one that includes d is implied by the "
    "break and would make the card's third condition empty. Position: yield up-break -> short ZN, "
    "down-break -> long ZN (the break's direction), entered at d's 15:00 mark (the mark that "
    "completes the signal, as the card states), exit at the mark 1 (H1) or 3 (S1) marked "
    "sessions later. Overlapping S1 events stack as separate positions.",
    "7 MBS-1 S2 (FRED MORTGAGE30US gate): the series is not on disk (searched data/ by name); S2 "
    "is not run, as the batch file prescribes.",
    "8 SPK-2 events: data/speeches/fed_board_speeches.csv rows (speech or testimony) with role "
    "Vice Chair, Vice Chair for Supervision or Governor, in_blackout False, time_source 'pdf', "
    "time_usable True; S = ts_utc; 08:00 <= S <= 14:45 New York; excluded when any of the clocks "
    "08:30, 10:00, 13:00, 14:00 New York lies in [S-5m, S+16m] on that day (a clock rule: the "
    "local 08:30 and 10:00 calendars miss many releases - retail sales, GDP, housing, sentiment - "
    "so every such clock is treated as a scheduled release; it only removes events). "
    "Pre-recorded items are kept (their posting time is when the text becomes public). Items at "
    "an identical S are one event. Sessions without bars (weekends, holidays) have no event.",
    "9 SPK-2 prices: P(T) = close of the last bar with volume starting before T on the session, "
    "and no older than 10 minutes (else the event is dropped, counted). Signal = sign(P(S+15m) - "
    "P(S)) (0 = no trade); entry at P(S+16m), exit at P(S+120m), same contract (one session). "
    "Gross = sign x (P(S+120m) - P(S+16m)) x 100 / dv01_bp(session). H1 ZN, S1 ZF (own signal "
    "and prices). Events on one day stack.",
    "10 Costs: desk-v1 per order at USD 3k DV01 (ustalpha.eval.desk_cost, never written); entry "
    "cost on the entry session, exit cost on the exit session. Stress: one tick per side (ZN "
    "1/64, ZF 1/128 of a point, checked against the instrument definitions) plus USD 1.25 per "
    "contract per side, converted with dv01_bp of the order's session, in place of desk-v1.",
    "11 Statistics: event t = iid t of per-event net; floored daily t = mean / max(iid, NW10, "
    "NW21) SE of the daily net ledger over every marked session of the window including flat "
    "ones, plus spill-over sessions of holds that end after it (ustalpha.cashrv.cards.se_floor); "
    "gross / round trip = mean gross per event over mean desk-v1 round trip per event.",
    "12 L0 (development): floored daily t >= 2.0; net per event > 0 in at least 2 of 2010-12, "
    "2013-15, 2016-18; gross >= 3x round trip; validation MDE = 2 x sd(dev net per event) / "
    "sqrt(dev events per year x 4) <= dev mean net. Under 100 development events = underpowered "
    "(cannot pass L0); the four gates are still reported.",
    "13 Book admission (batch 16 + batch 31): daily mean net > 0 in development and validation; "
    "development floored daily t >= 1.0; daily mean without the five best days > 0 in each; "
    "largest calendar-year share of summed daily net <= 40% development, <= 60% validation "
    "(ustalpha.book.ledger.year_share); correlation with an EOM-1 proxy < 0.3 in development, "
    "validation and both pooled (at least 250 common sessions); recent net per event > 0. Only H1 "
    "can be a book candidate; secondaries are reported.",
    "14 EOM-1 proxy (own build): long ZN from the 15:00 mark of the fourth-last marked session of "
    "each month to the mark of the last (three returns), same marks, rolls and costs as MBS-1.",
    "15 Holm: two-sided normal p of each arm's development floored daily t, Holm-adjusted over the "
    "card's arms that were run (MBS-1: H1, S1; SPK-2: H1, S1).",
)


# ------------------------------------------------------------------ seal


def guard(dates: Iterable[date], what: str) -> None:
    """Raise if any date is on or after the seal; record the latest date loaded for ``what``."""
    ds = [d for d in dates if d is not None]
    if not ds:
        return
    latest = max(ds)
    if latest >= SEAL:
        msg = f"{what}: row dated {latest} is in the sealed period (>= {SEAL})"
        raise ValueError(msg)
    LOADED[what] = max(latest, LOADED.get(what, latest))


def _dates(values: Iterable[Any]) -> list[date]:
    return [pd.Timestamp(v).date() for v in values]


# ------------------------------------------------------------------ loaders


def _con() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    return con


_MARK_SQL: Final = """
SELECT session_date, arg_max(instrument_id, ts) AS iid, arg_max(symbol, ts) AS symbol,
    arg_max(close, ts) AS px, count(DISTINCT instrument_id) AS n_iid
FROM read_parquet($path, hive_partitioning = true)
WHERE year <= $y1 AND session_date <= $d1 AND volume > 0
    AND hour(timezone('America/New_York', ts)) = 14
    AND CAST(timezone('America/New_York', ts) AS DATE) = session_date
GROUP BY session_date ORDER BY session_date
"""

_NORM_SQL: Final = """
SELECT session_date, instrument_id AS iid, arg_max(close, ts_event) AS px
FROM read_parquet($path, hive_partitioning = true)
WHERE year <= $y1 AND session_date <= $d1 AND volume > 0
    AND hour(timezone('America/New_York', ts_event)) = 14
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
GROUP BY session_date, instrument_id
"""

_ROLLS_SQL: Final = """
SELECT CAST(session_date AS DATE) AS session_date, front_symbol
FROM read_parquet($path) WHERE root = $root AND CAST(session_date AS DATE) <= $d1
"""

_BARS_SQL: Final = """
SELECT ts, session_date, instrument_id AS iid, close, volume
FROM read_parquet($path, hive_partitioning = true)
WHERE year IN (SELECT UNNEST($years)) AND session_date IN (SELECT UNNEST($days))
    AND session_date <= $d1 AND volume > 0
ORDER BY ts
"""


@dataclass(frozen=True, slots=True, kw_only=True)
class Marks:
    """15:00 marks of one root's front contract, one row per marked session."""

    days: list[date]
    iid: IntArray  # front contract of the session (held into it)
    long_ret_bp: FloatArray  # +1 unit return from the previous mark to this one (NaN unknown)
    dv01_bp: FloatArray  # dv01_bp of the session (GSW strictly before it)
    rolls_mismatch: int
    roll_gaps: int


def load_gsw() -> pd.DataFrame:
    """GSW curve cut to dates before the seal (unpartitioned CSV, filtered right after parsing)."""
    gsw = load_gsw_curve()
    gsw = gsw.loc[pd.to_datetime(gsw["date"], utc=True) < pd.Timestamp(SEAL, tz="UTC")]
    guard(_dates(gsw["date"]), "gsw")
    return gsw


def prev_prices(
    days: Sequence[date], iid: IntArray, px: FloatArray, other: Mapping[tuple[date, int], float]
) -> FloatArray:
    """Previous marked session's price of the contract held into each session (pure).

    Args:
        days: marked sessions, ascending.
        iid: front contract of each session.
        px: its 15:00 mark.
        other: 15:00 marks of any contract keyed by (session, instrument id).

    Returns:
        NaN on the first row; the previous mark when the contract is unchanged; else the new
        contract's own mark on the previous session (NaN when it has none: a roll gap).
    """
    out = np.full(len(days), np.nan)
    for i in range(1, len(days)):
        if iid[i] == iid[i - 1]:
            out[i] = px[i - 1]
        else:
            out[i] = other.get((days[i - 1], int(iid[i])), np.nan)
    return out


def load_marks(root: str, gsw: pd.DataFrame) -> Marks:
    """15:00 marks, roll-safe returns and DV01 of ``root`` through 2024-12-31."""
    panel = DATA_DIR / "panels" / "rates_1m" / PANEL_VERSION / f"root={root}" / "**" / "*.parquet"
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    rolls_path = DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
    params = {"y1": LAST_DAY.year, "d1": LAST_DAY}
    with _con() as con:
        front = con.execute(_MARK_SQL, {**params, "path": str(panel)}).df()
        others = con.execute(_NORM_SQL, {**params, "path": str(norm)}).df()
        rolls = con.execute(
            _ROLLS_SQL, {"path": str(rolls_path), "root": root, "d1": LAST_DAY}
        ).df()
    front["session_date"] = _dates(front["session_date"])
    others["session_date"] = _dates(others["session_date"])
    rolls["session_date"] = _dates(rolls["session_date"])
    guard(front["session_date"], f"rates_1m {PANEL_VERSION} {root}")
    guard(others["session_date"], f"norm ohlcv-1m {root}")
    guard(rolls["session_date"], f"rolls_volume {root}")
    if int(front["n_iid"].max()) > 1:
        msg = f"{root}: two contracts in one session's 14:00 hour of the front panel"
        raise ValueError(msg)
    front = front.loc[~front["session_date"].isin(EXCLUDED_SESSIONS)].reset_index(drop=True)
    roll_front = dict(zip(rolls["session_date"], rolls["front_symbol"], strict=True))
    mismatch = sum(
        1
        for d, s in zip(front["session_date"], front["symbol"], strict=True)
        if d in roll_front and roll_front[d] != s
    )
    other = {
        (d, int(i)): float(p)
        for d, i, p in zip(others["session_date"], others["iid"], others["px"], strict=True)
    }
    days = list(front["session_date"])
    iid = front["iid"].to_numpy(dtype=np.int64)
    px = front["px"].to_numpy(dtype=float)
    prev = prev_prices(days, iid, px, other)
    dv01 = futures_dv01_bp_series(root, days, curve=gsw).to_numpy(dtype=float)
    dv01_prev = np.concatenate([[np.nan], dv01[:-1]])
    long_ret = (px - prev) * 100.0 / dv01_prev
    gaps = int(np.isnan(prev[1:]).sum())
    return Marks(
        days=days,
        iid=iid,
        long_ret_bp=long_ret,
        dv01_bp=dv01,
        rolls_mismatch=mismatch,
        roll_gaps=gaps,
    )


def load_speeches(path: Path | None = None) -> pd.DataFrame:
    """Speech rows dated before the seal (filtered while streaming; comment lines skipped)."""
    src = path or DATA_DIR / "speeches" / "fed_board_speeches.csv"
    with src.open(encoding="utf-8", newline="") as fh:
        lines = (line for line in fh if not line.startswith("#"))
        rows = [r for r in csv.DictReader(lines) if date.fromisoformat(r["date"]) < SEAL]
    out = pd.DataFrame(rows)
    guard([date.fromisoformat(d) for d in out["date"]], "fed_board_speeches")
    return out


def load_bars(root: str, days: Sequence[date]) -> pd.DataFrame:
    """Front-panel 1-minute bars of ``root`` on the given sessions (none after 2024-12-31)."""
    if any(d > LAST_DAY for d in days):
        msg = "requested a session after 2024-12-31"
        raise ValueError(msg)
    panel = DATA_DIR / "panels" / "rates_1m" / PANEL_VERSION / f"root={root}" / "**" / "*.parquet"
    years = sorted({d.year for d in days} | {d.year - 1 for d in days})
    with _con() as con:
        bars = con.execute(
            _BARS_SQL,
            {"path": str(panel), "years": years, "days": sorted(set(days)), "d1": LAST_DAY},
        ).df()
    bars["session_date"] = _dates(bars["session_date"])
    guard(bars["session_date"], f"rates_1m {PANEL_VERSION} {root} bars")
    bars["ts"] = pd.to_datetime(bars["ts"], utc=True)
    return bars


def order_cost_bp(root: str) -> float:
    """desk-v1 cost of one order of one USD 3k DV01 unit (never written or printed)."""
    return desk_cost.load()[root].order_cost_bp(K_DV01)


def stress_order_bp(root: str, dv01_bp: float | FloatArray) -> float | FloatArray:
    """One tick plus USD 1.25 per contract, one side, in yield bp per USD 3k DV01 unit."""
    tick_bp = TICK_POINTS[root] * 100.0 / dv01_bp
    contract_dv01_usd = dv01_bp / 100.0 * USD_PER_POINT[root]
    return tick_bp + FEE_USD_SIDE / contract_dv01_usd


# ------------------------------------------------------------------ MBS-1


def mbs_signal(dy: FloatArray, move_bp: float = MBS_MOVE_BP, n: int = MBS_LOOKBACK) -> IntArray:
    """MBS-1 futures direction at each marked session (+1 long ZN, -1 short, 0 none).

    Value at i uses dy[0..i] only (ruling 6). Needs n + 1 earlier sessions.
    """
    y = np.cumsum(np.nan_to_num(dy, nan=0.0))
    out = np.zeros(len(dy), dtype=np.int64)
    for i in range(n + 1, len(dy)):
        d = dy[i]
        if not np.isfinite(d) or abs(d) <= move_bp:
            continue
        past = y[i - n : i]
        trend = y[i - 1] - y[i - 1 - n]
        if d > 0 and y[i] > past.max() and trend > 0:
            out[i] = -1  # yields break up: short futures
        elif d < 0 and y[i] < past.min() and trend < 0:
            out[i] = 1
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Booked:
    """Per-event results and the daily ledger contributions (session index -> bp)."""

    events: pd.DataFrame  # entry_day, exit_day, direction, gross, cost, stress, rolls
    daily_gross: dict[int, float]
    daily_cost: dict[int, float]
    dropped_gap: int
    dropped_end: int


def book_mark_events(
    entries: Sequence[tuple[int, int]],
    hold: int,
    marks: Marks,
    order_bp: float,
    stress_bp: FloatArray,
) -> Booked:
    """Book events entered at a session's 15:00 mark and held ``hold`` marked sessions (pure).

    Args:
        entries: (session index, direction) pairs.
        hold: marked sessions held.
        marks: the root's marks (returns already roll-safe).
        order_bp: desk-v1 cost of one order (one unit).
        stress_bp: stress cost of one order at each session.
    """
    rows: list[dict[str, Any]] = []
    gross_d: dict[int, float] = {}
    cost_d: dict[int, float] = {}
    gaps = ends = 0
    n = len(marks.days)
    for i, direction in entries:
        j = i + hold
        if j >= n:
            ends += 1
            continue
        rets = marks.long_ret_bp[i + 1 : j + 1]
        if not np.isfinite(rets).all():
            gaps += 1
            continue
        roll_at = [k for k in range(i + 1, j) if marks.iid[k + 1] != marks.iid[k]]
        cost = order_bp * (2 + 2 * len(roll_at))
        stress = stress_bp[i] + stress_bp[j] + sum(2 * stress_bp[k] for k in roll_at)
        for k, r in zip(range(i + 1, j + 1), rets, strict=True):
            gross_d[k] = gross_d.get(k, 0.0) + direction * float(r)
        cost_d[i] = cost_d.get(i, 0.0) + order_bp
        cost_d[j] = cost_d.get(j, 0.0) + order_bp
        for k in roll_at:
            cost_d[k] = cost_d.get(k, 0.0) + 2 * order_bp
        rows.append(
            {
                "entry_day": marks.days[i],
                "exit_day": marks.days[j],
                "direction": direction,
                "gross": direction * float(rets.sum()),
                "cost": cost,
                "stress": float(stress),
                "rolls": len(roll_at),
            }
        )
    return Booked(
        events=pd.DataFrame(rows, columns=EVENT_COLUMNS),
        daily_gross=gross_d,
        daily_cost=cost_d,
        dropped_gap=gaps,
        dropped_end=ends,
    )


EVENT_COLUMNS: Final = ("entry_day", "exit_day", "direction", "gross", "cost", "stress", "rolls")


def eom_entries(days: Sequence[date], n_ret: int = 3) -> list[tuple[int, int]]:
    """EOM-1 proxy entries: the (n_ret + 1)-th last marked session of each month, long."""
    s = pd.Series(range(len(days)), index=pd.Index([d.year * 12 + d.month for d in days]))
    out = []
    for _, idx in s.groupby(level=0):
        v = idx.to_numpy()
        if len(v) > n_ret:
            out.append((int(v[-1 - n_ret]), 1))
    return sorted(out)


# ------------------------------------------------------------------ SPK-2


def spk_candidates(speeches: pd.DataFrame) -> tuple[pd.DataFrame, dict[str, int]]:
    """SPK-2 speech times after the card's filters (ruling 8); returns (events, filter counts)."""
    s = speeches
    counts: dict[str, int] = {"rows": len(s)}
    keep = s["role"].isin(SPK_ROLES) & s["kind"].isin({"speech", "testimony"})
    counts["non_chair_board"] = int(keep.sum())
    keep &= s["in_blackout"].eq("False")
    counts["outside_blackout"] = int(keep.sum())
    keep &= s["time_source"].eq("pdf") & s["time_usable"].eq("True")
    counts["pdf_time"] = int(keep.sum())
    sub = s.loc[keep].copy()
    sub["S"] = pd.to_datetime(sub["ts_utc"], utc=True)
    local = sub["S"].dt.tz_convert(NY)
    clock = local.dt.time
    in_hours = (clock >= SPK_FIRST) & (clock <= SPK_LAST)
    sub = sub.loc[in_hours]
    counts["in_0800_1445"] = len(sub)
    clear = [release_clear(t) for t in sub["S"]]
    sub = sub.loc[clear]
    counts["no_release_clock"] = len(sub)
    sub = sub.drop_duplicates("S").sort_values("S")
    counts["distinct_times"] = len(sub)
    sub = sub.assign(session=[t.tz_convert(NY).date() for t in sub["S"]])
    sub = sub.loc[~sub["session"].isin(EXCLUDED_SESSIONS)]
    return sub[["S", "session", "role", "kind", "prerecorded"]].reset_index(drop=True), counts


def release_clear(s: pd.Timestamp) -> bool:
    """True when no release clock (08:30, 10:00, 13:00, 14:00 New York) is in [S-5m, S+16m]."""
    local = s.tz_convert(NY)
    lo = local - pd.Timedelta(minutes=RELEASE_BEFORE_MIN)
    hi = local + pd.Timedelta(minutes=RELEASE_AFTER_MIN)
    for c in RELEASE_CLOCKS:
        t = pd.Timestamp(datetime.combine(local.date(), c), tz=NY)
        if lo <= t <= hi:
            return False
    return True


def price_before(ts_ns: IntArray, close: FloatArray, t: pd.Timestamp) -> float:
    """Close of the last bar starting strictly before ``t``, no older than 10 minutes (pure)."""
    t_ns = t.value
    k = int(np.searchsorted(ts_ns, t_ns, side="left")) - 1
    if k < 0 or ts_ns[k] < t_ns - STALE_MIN * 60 * 1_000_000_000:
        return math.nan
    return float(close[k])


def spk_trade(ts_ns: IntArray, close: FloatArray, s: pd.Timestamp) -> tuple[int, float, str]:
    """SPK-2 trade of one event: (direction, price change entry->exit in points, status)."""
    p0 = price_before(ts_ns, close, s)
    p15 = price_before(ts_ns, close, s + pd.Timedelta(minutes=SIGNAL_MIN))
    pin = price_before(ts_ns, close, s + pd.Timedelta(minutes=ENTRY_MIN))
    pout = price_before(ts_ns, close, s + pd.Timedelta(minutes=EXIT_MIN))
    if not all(np.isfinite([p0, p15, pin, pout])):
        return 0, math.nan, "stale_or_missing"
    direction = int(np.sign(p15 - p0))
    if direction == 0:
        return 0, math.nan, "flat_signal"
    return direction, pout - pin, "ok"


def book_spk(
    cands: pd.DataFrame, bars: pd.DataFrame, marks: Marks, root: str, order_bp: float
) -> tuple[Booked, dict[str, int]]:
    """Book SPK-2 events of ``root`` (ledger keys: positions in ``marks.days``)."""
    by_day: dict[date, pd.DataFrame] = dict(list(bars.groupby("session_date")))
    dv01_by_day = dict(zip(marks.days, marks.dv01_bp, strict=True))
    status: dict[str, int] = {}
    rows: list[dict[str, Any]] = []
    for s, d in zip(cands["S"], cands["session"], strict=True):
        g = by_day.get(d)
        if g is None or d not in dv01_by_day:
            status["no_session"] = status.get("no_session", 0) + 1
            continue
        ts_ns = g["ts"].dt.as_unit("ns").astype("int64").to_numpy(dtype=np.int64)
        direction, dpx, st = spk_trade(ts_ns, g["close"].to_numpy(dtype=float), s)
        status[st] = status.get(st, 0) + 1
        if st != "ok":
            continue
        dv01 = float(dv01_by_day[d])
        rows.append(
            {
                "entry_day": d,
                "exit_day": d,
                "direction": direction,
                "gross": direction * dpx * 100.0 / dv01,
                "cost": 2 * order_bp,
                "stress": 2 * float(stress_order_bp(root, dv01)),
                "rolls": 0,
            }
        )
    ev = pd.DataFrame(rows, columns=EVENT_COLUMNS)
    pos = {d: i for i, d in enumerate(marks.days)}
    gross_d: dict[int, float] = {}
    cost_d: dict[int, float] = {}
    for d, g, c in zip(ev["entry_day"], ev["gross"], ev["cost"], strict=True):
        gross_d[pos[d]] = gross_d.get(pos[d], 0.0) + float(g)
        cost_d[pos[d]] = cost_d.get(pos[d], 0.0) + float(c)
    booked = Booked(events=ev, daily_gross=gross_d, daily_cost=cost_d, dropped_gap=0, dropped_end=0)
    return booked, status


# ------------------------------------------------------------------ statistics


def holm(pvals: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values (NaN kept as NaN)."""
    idx = [i for i, p in enumerate(pvals) if np.isfinite(p)]
    order = sorted(idx, key=lambda i: pvals[i])
    m = len(order)
    out = [math.nan] * len(pvals)
    running = 0.0
    for rank, i in enumerate(order):
        running = max(running, min(1.0, (m - rank) * pvals[i]))
        out[i] = running
    return out


def two_sided_p(t: float) -> float:
    """Two-sided normal p of a t statistic."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if np.isfinite(t) else math.nan


def corr_common(a: pd.Series, b: pd.Series) -> float:
    """Pearson correlation on common index (NaN under 250 common sessions or zero variance)."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < CORR_MIN_OBS or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan
    return float(j["a"].corr(j["b"]))


def _f(x: float) -> float | None:
    return float(x) if x is not None and np.isfinite(x) else None


def window_stats(ev: pd.DataFrame, daily: pd.Series, sample: str) -> dict[str, Any]:
    """Per-window aggregates of one arm."""
    lo, hi = WINDOWS[sample]
    e = ev.loc[(ev["entry_day"] >= lo) & (ev["entry_day"] <= hi)]
    n = len(e)
    net = (e["gross"] - e["cost"]).to_numpy(dtype=float)
    gross = e["gross"].to_numpy(dtype=float)
    out: dict[str, Any] = {"events": n, "long": int((e["direction"] > 0).sum())}
    out["gross_bp_per_event"] = _f(gross.mean()) if n else None
    out["net_bp_per_event"] = _f(net.mean()) if n else None
    rt = float(e["cost"].mean()) if n else math.nan
    out["gross_over_round_trip"] = _f(gross.mean() / rt) if n and rt > 0 else None
    out["tick_stress_net_bp_per_event"] = (
        _f(float((e["gross"] - e["stress"]).mean())) if n else None
    )
    out["event_t"] = _f(net.mean() / (net.std(ddof=1) / math.sqrt(n))) if n > 2 else None
    out["net_sd_bp"] = _f(net.std(ddof=1)) if n > 2 else None
    inf = se_floor(daily.to_numpy(dtype=float)) if len(daily) > 1 else None
    out["daily_sessions"] = len(daily)
    out["daily_mean_net_bp"] = _f(inf.mean_bp) if inf else None
    out["daily_net_floored_t"] = _f(inf.t) if inf else None
    if len(daily) > 5:
        best5 = daily.sort_values(ascending=False).iloc[:5]
        rest = daily.drop(best5.index[:5]) if daily.index.is_unique else daily
        out["mean_without_best5_days_bp"] = _f(float(rest.mean()))
        tot = float(daily.sum())
        out["top5_share"] = _f(float(best5.sum()) / tot) if tot > 0 else None
    share, year = year_share(daily.set_axis(pd.DatetimeIndex(pd.to_datetime(daily.index))))
    out["max_year_share"] = _f(share)
    out["max_year"] = year
    sub: dict[str, Any] = {}
    if sample == "development":
        for name, (a, b) in SUBPERIODS.items():
            m = (e["entry_day"] >= a) & (e["entry_day"] <= b)
            k = int(m.sum())
            sub[name] = {
                "events": k,
                "net_bp_per_event": _f(float(net[m.to_numpy()].mean())) if k else None,
            }
        out["subperiods"] = sub
    years = pd.Series(net, index=[d.year for d in e["entry_day"]]) if n else pd.Series()
    out["by_year_net_bp_per_event"] = {
        str(y): round(float(v), 4) for y, v in years.groupby(level=0).mean().items()
    }
    return out


def l0_gates(dev: Mapping[str, Any]) -> dict[str, Any]:
    """L0 gates on development (ruling 12)."""
    n = dev["events"]
    mean = dev["net_bp_per_event"]
    t = dev["daily_net_floored_t"]
    subs = [v["net_bp_per_event"] for v in dev["subperiods"].values()]
    pos = sum(1 for v in subs if v is not None and v > 0)
    per_year = n / ((WINDOWS["development"][1] - WINDOWS["development"][0]).days / 365.25 + 1e-12)
    n_val = per_year * VAL_YEARS
    sd = dev["net_sd_bp"]
    mde = 2.0 * sd / math.sqrt(n_val) if sd is not None and n_val > 0 else math.nan
    gates = {
        "t_ge_2": t is not None and t >= T_GATE,
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": (dev["gross_over_round_trip"] or -math.inf) >= GROSS_MULTIPLE,
        "mde_le_mean": mean is not None and np.isfinite(mde) and mde <= mean,
    }
    under = n < UNDERPOWERED_N
    return {
        "gates": gates,
        "gates_met": sum(gates.values()),
        "positive_subperiods": pos,
        "validation_mde_bp": _f(mde),
        "underpowered": under,
        "l0_pass": all(gates.values()) and not under,
    }


def admission(
    stats: Mapping[str, Mapping[str, Any]], corrs: Mapping[str, float | None]
) -> dict[str, Any]:
    """Book admission checks (ruling 13)."""
    dev, val, rec = stats["development"], stats["validation"], stats["recent"]

    def pos(x: float | None) -> bool:
        return x is not None and x > 0

    def le(x: float | None, cap: float) -> bool:
        return x is not None and x <= cap

    checks = {
        "dev_daily_mean_gt_0": pos(dev["daily_mean_net_bp"]),
        "val_daily_mean_gt_0": pos(val["daily_mean_net_bp"]),
        "dev_floored_t_ge_1": (dev["daily_net_floored_t"] or -math.inf) >= ADMIT_T,
        "dev_without_best5_gt_0": pos(dev.get("mean_without_best5_days_bp")),
        "val_without_best5_gt_0": pos(val.get("mean_without_best5_days_bp")),
        "dev_year_share_le_40": le(dev["max_year_share"], ADMIT_DEV_SHARE),
        "val_year_share_le_60": le(val["max_year_share"], ADMIT_VAL_SHARE),
        "corr_eom1_lt_0_3": all(v is None or v < ADMIT_CORR for v in corrs.values()),
        "recent_net_gt_0": pos(rec["net_bp_per_event"]),
    }
    return {"checks": checks, "admitted": all(checks.values())}


# ------------------------------------------------------------------ arms


def daily_ledger(
    entries: Sequence[tuple[int, int]],
    hold: int | None,
    marks: Marks,
    sample: str,
    booked_all: Booked,
    order_bp: float,
    stress: FloatArray,
) -> pd.DataFrame:
    """Daily ledger (gross, cost, net bp) of events entered in ``sample``, flat days included."""
    lo, hi = WINDOWS[sample]
    if hold is not None:
        sel = [(i, d) for i, d in entries if lo <= marks.days[i] <= hi]
        b = book_mark_events(sel, hold, marks, order_bp, stress)
    else:
        ev = booked_all.events
        keep = (ev["entry_day"] >= lo) & (ev["entry_day"] <= hi)
        pos = {d: i for i, d in enumerate(marks.days)}
        g: dict[int, float] = {}
        c: dict[int, float] = {}
        for d, gr, co in zip(
            ev.loc[keep, "entry_day"], ev.loc[keep, "gross"], ev.loc[keep, "cost"], strict=True
        ):
            g[pos[d]] = g.get(pos[d], 0.0) + float(gr)
            c[pos[d]] = c.get(pos[d], 0.0) + float(co)
        b = Booked(events=ev.loc[keep], daily_gross=g, daily_cost=c, dropped_gap=0, dropped_end=0)
    last = max([hi, *b.events["exit_day"]]) if len(b.events) else hi
    idx = [i for i, d in enumerate(marks.days) if lo <= d <= last]
    gross = np.array([b.daily_gross.get(i, 0.0) for i in idx], dtype=float)
    cost = np.array([b.daily_cost.get(i, 0.0) for i in idx], dtype=float)
    return pd.DataFrame(
        {"gross": gross, "cost": cost, "net": gross - cost},
        index=pd.Index([marks.days[i] for i in idx]),
    )


def run() -> dict[str, Any]:
    """Run both cards in one pass and return the results document."""
    gsw = load_gsw()
    zn = load_marks("ZN", gsw)
    zf = load_marks("ZF", gsw)
    cost = {r: order_cost_bp(r) for r in ("ZN", "ZF")}
    stress = {r: np.asarray(stress_order_bp(r, m.dv01_bp)) for r, m in (("ZN", zn), ("ZF", zf))}

    # EOM-1 proxy
    eom_e = eom_entries(zn.days)
    eom_all = book_mark_events(eom_e, 3, zn, cost["ZN"], stress["ZN"])
    eom = {s: daily_ledger(eom_e, 3, zn, s, eom_all, cost["ZN"], stress["ZN"]) for s in WINDOWS}

    arms: list[dict[str, Any]] = []
    data_notes: dict[str, Any] = {
        "panel_version": PANEL_VERSION,
        "zn_marked_sessions": len(zn.days),
        "zf_marked_sessions": len(zf.days),
        "zn_symbol_vs_rolls_volume_mismatch": zn.rolls_mismatch,
        "zf_symbol_vs_rolls_volume_mismatch": zf.rolls_mismatch,
        "zn_roll_gaps": zn.roll_gaps,
        "zf_roll_gaps": zf.roll_gaps,
        "mortgage30us_on_disk": False,
        "eom1_proxy_events": len(eom_all.events),
        "eom1_proxy_daily_mean_net_bp": {k: _f(float(v["net"].mean())) for k, v in eom.items()},
        "eom1_proxy_floored_t": {k: _f(se_floor(v["net"].to_numpy()).t) for k, v in eom.items()},
    }

    # MBS-1
    dy = -zn.long_ret_bp
    sig = mbs_signal(dy)
    entries = [(i, int(s)) for i, s in enumerate(sig) if s != 0]
    data_notes["mbs1_triggers"] = len(entries)
    for arm, hold in (("H1", 1), ("S1", 3)):
        b = book_mark_events(entries, hold, zn, cost["ZN"], stress["ZN"])
        daily = {
            s: daily_ledger(entries, hold, zn, s, b, cost["ZN"], stress["ZN"]) for s in WINDOWS
        }
        arms.append(
            _arm_result(
                "MBS-1",
                arm,
                f"zn-{hold}d",
                b,
                daily,
                eom,
                {"dropped_roll_gap": b.dropped_gap, "dropped_seal_end": b.dropped_end},
            )
        )

    # SPK-2
    cands, counts = spk_candidates(load_speeches())
    data_notes["spk2_filter_counts"] = counts
    data_notes["spk2_prerecorded_kept"] = int(cands["prerecorded"].eq("True").sum())
    for arm, root, m in (("H1", "ZN", zn), ("S1", "ZF", zf)):
        bars = load_bars(root, sorted(set(cands["session"])))
        b, status = book_spk(cands, bars, m, root, cost[root])
        daily = {s: daily_ledger([], None, m, s, b, cost[root], stress[root]) for s in WINDOWS}
        arms.append(
            _arm_result("SPK-2", arm, root.lower(), b, daily, eom, {"event_status": status})
        )

    # Holm within card
    for card in ("MBS-1", "SPK-2"):
        sel = [a for a in arms if a["card"] == card]
        ps = [
            two_sided_p(a["windows"]["development"]["daily_net_floored_t"] or math.nan) for a in sel
        ]
        for a, p, h in zip(sel, ps, holm(ps), strict=True):
            a["dev_p"] = _f(p)
            a["holm_p"] = _f(h)

    return {
        "run_id": RUN_ID,
        "code_sha256": CODE_HASH,
        "cost_id": COST_ID,
        "dv01_k": K_DV01,
        "rulings": list(RULINGS),
        "loaded_through": {k: v.isoformat() for k, v in sorted(LOADED.items())},
        "data_notes": data_notes,
        "arms": arms,
        "not_run": [{"candidate_id": "MBS-1/S2/b41b1", "reason": "FRED MORTGAGE30US not on disk"}],
    }


def _arm_result(
    card: str,
    arm: str,
    label: str,
    b: Booked,
    daily: Mapping[str, pd.DataFrame],
    eom: Mapping[str, pd.DataFrame],
    notes: dict[str, Any],
) -> dict[str, Any]:
    stats = {s: window_stats(b.events, daily[s]["net"], s) for s in WINDOWS}
    corrs = {s: corr_common(daily[s]["net"], eom[s]["net"]) for s in WINDOWS}

    def pooled(x: Mapping[str, pd.DataFrame]) -> pd.Series:
        both = pd.concat([x["development"]["net"], x["validation"]["net"]])
        return both.groupby(level=0).sum()  # a spill-over session of both windows is summed

    corrs["dev_val_pooled"] = corr_common(pooled(daily), pooled(eom))
    for s in WINDOWS:
        stats[s]["corr_eom1_proxy"] = _f(corrs[s])
        g = daily[s]["gross"].to_numpy(dtype=float)
        stats[s]["gross_daily_floored_t"] = _f(se_floor(g).t) if len(g) > 1 else None
    l0 = l0_gates(stats["development"])
    adm = admission(stats, {k: _f(v) for k, v in corrs.items() if k != "recent"})
    return {
        "card": card,
        "arm": arm,
        "candidate_id": f"{card}/{arm}/b41b1",
        "label": label,
        "windows": stats,
        "corr_eom1_dev_val_pooled": _f(corrs["dev_val_pooled"]),
        "l0": l0,
        "admission": adm,
        "book_candidate": arm == "H1" and adm["admitted"],
        "notes": notes,
    }


# ------------------------------------------------------------------ outputs


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Rows for trials.jsonl (schema of L0/claude/b37b/trials.jsonl); non-finite values skipped."""
    metrics = (
        ("events", "count"),
        ("gross_bp_per_event", "bp"),
        ("net_bp_per_event", "bp"),
        ("gross_over_round_trip", "ratio"),
        ("daily_net_floored_t", "t"),
        ("gross_daily_floored_t", "t"),
        ("tick_stress_net_bp_per_event", "bp"),
        ("daily_mean_net_bp", "bp"),
        ("event_t", "t"),
        ("corr_eom1_proxy", "corr"),
    )
    rows: list[dict[str, Any]] = []
    for a in res["arms"]:
        note = f"L0 batch 41 screen B1 (Claude); rulings in L0/claude/b41b1/REPORT.md; {a['card']}"

        def add(
            sample: str,
            metric: str,
            unit: str,
            value: Any,
            n_obs: int,
            a: Any = a,
            note: str = note,
        ) -> None:
            if value is None or (isinstance(value, float) and not math.isfinite(value)):
                return
            rows.append(
                {
                    "candidate_id": a["candidate_id"],
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": round(float(value), 6),
                    "unit": unit,
                    "n_obs": n_obs,
                    "cost_id": COST_ID,
                    "code": CODE_HASH,
                    "status": "ok",
                    "note": note,
                }
            )

        for s in WINDOWS:
            st = a["windows"][s]
            for metric, unit in metrics:
                add(s, metric, unit, st.get(metric), st["events"])
        dev = a["windows"]["development"]
        add("development", "top5_share", "ratio", dev.get("top5_share"), dev["events"])
        add("development", "holm_p", "p", a.get("holm_p"), dev["events"])
        add("development", "l0_pass", "bool", float(a["l0"]["l0_pass"]), dev["events"])
        if a["arm"] == "H1":
            add("validation", "book_candidate", "bool", float(a["book_candidate"]), dev["events"])
            rec = a["windows"]["recent"]
            add(
                "recent",
                "recent_net_gt_0",
                "bool",
                float(a["admission"]["checks"]["recent_net_gt_0"]),
                rec["events"],
            )
    return rows


def main() -> None:
    """Run, write results.json and trials.jsonl, print a short aggregate table."""
    res = run()
    (OUT / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    rows = trial_rows(res)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    for a in res["arms"]:
        cells = []
        for s in WINDOWS:
            st = a["windows"][s]
            cells.append(
                f"{s[:3]} n={st['events']} net={st['net_bp_per_event']} "
                f"t={st['daily_net_floored_t']}"
            )
        sys.stdout.write(
            f"{a['candidate_id']}: {' | '.join(cells)} L0={a['l0']['l0_pass']} "
            f"book={a['book_candidate']}\n"
        )


if __name__ == "__main__":
    main()
