#!/usr/bin/env python3
# ruff: noqa: E501, PLR0912, PLR0915, PLR0917
"""OPS-1 study (Gemini, round 1): official purchase operations and the purchased sector.

Usage (from the worktree root)::

    .venv/bin/python research/signals/OPS-1/gemini/study.py

Implements ``research/signals/OPS-1/README.md`` with Amendments 1, 2 and 3, and
``research/signals/PROCESS.md`` sections 2b and 3. Reads only ``ustalpha.studies.ops1``,
``ustalpha.eval.desk_cost`` and SUP-1's public monthly series (for the section 3 diagnostic).

Writes ``results.json`` and ``trials.jsonl`` next to this file. No raw prices, volumes,
cost parameters, non-decision order sizes or local paths are written or printed.
"""

import datetime as dt
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.studies import ops1

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

HERE: Final = Path(__file__).resolve().parent
REPO_ROOT: Final = Path(__file__).resolve().parents[4]
NY: Final = ZoneInfo("America/New_York")

ROOTS: Final[tuple[str, ...]] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
TN_LAUNCH: Final = dt.date(2016, 1, 11)
MIN_PAR_USD: Final = 100_000_000.0
DECISION_K: Final = 3.0  # USD k DV01 per order per leg: the only public desk size
USD_PER_BP: Final = 1000.0 * DECISION_K
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
SEED: Final = 20261206
RUN_ID: Final = "gemini-r1-20261206"
COST_ID: Final = "desk-v1"

DURATION: Final[dict[str, float]] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
FACE_USD: Final[dict[str, float]] = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
MIN_TERM_MONTHS: Final[dict[str, int]] = {
    "ZT": 21,  # 1y9m
    "ZF": 50,  # 4y2m
    "ZN": 78,  # 6y6m
    "TN": 113,  # 9y5m
    "ZB": 180,  # 15y
    "UB": 300,  # 25y
}
MONTH_CODE: Final[dict[str, int]] = {
    "F": 1,
    "G": 2,
    "H": 3,
    "J": 4,
    "K": 5,
    "M": 6,
    "N": 7,
    "Q": 8,
    "U": 9,
    "V": 10,
    "X": 11,
    "Z": 12,
}
WINDOWS: Final[dict[str, tuple[dt.date, dt.date]]] = {
    "development": (dt.date(2010, 8, 1), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
}
AMBS_DEV_START: Final = dt.date(2013, 12, 1)
COVID_STRESS_SPAN: Final = (dt.date(2020, 3, 12), dt.date(2020, 4, 30))
MATCH_OFFSETS: Final[tuple[int, ...]] = (-14, -7, 7, 14)

MARK_1500_LO: Final = 14 * 60
MARK_1500_HI: Final = 14 * 60 + 59
MARK_0859_LO: Final = 8 * 60 + 45
MARK_0859_HI: Final = 8 * 60 + 59
MARK_0844_LO: Final = 8 * 60 + 30
MARK_0844_HI: Final = 8 * 60 + 44
EXIT_FB_MIN: Final = 15

PATH_OFFSETS_MIN: Final[tuple[int, ...]] = (-60, -30, -15, 0, 15, 30, 60, 120)


# ----------------------------------------------------------------------------------- data models
@dataclass(frozen=True, slots=True, kw_only=True)
class RollEntry:
    """Front contract metadata for one (root, session_date)."""

    front_id: int
    front_symbol: str
    rolled: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class TickBook:
    """Minimum price increment (points) and live window per (instrument_id, raw_symbol)."""

    table: dict[tuple[int, str], tuple[float, dt.date, dt.date]]

    def tick(self, instrument_id: int, symbol: str, day: dt.date) -> float:
        """Look up tick size by instrument id, symbol and date together (PROCESS 2b)."""
        row = self.table.get((instrument_id, symbol))
        if row is None:
            msg = f"missing instrument definition for {symbol} ({instrument_id})"
            raise KeyError(msg)
        inc, start, end = row
        if not start <= day <= end:
            msg = f"{symbol} ({instrument_id}) not active on {day} (live {start}..{end})"
            raise ValueError(msg)
        return inc


@dataclass(frozen=True, slots=True, kw_only=True)
class BarMark:
    """Single 1-minute bar close and its New York minute-of-day."""

    price: float
    ny_hm: int
    ts_utc: pd.Timestamp


@dataclass(frozen=True, slots=True, kw_only=True)
class DayBars:
    """Compact per-(session_date, instrument_id) intraday bar arrays (NY calendar day == session)."""

    ny_hm: IntArray
    close: FloatArray
    ts_ns: IntArray


@dataclass(frozen=True, slots=True, kw_only=True)
class MarketData:
    """All pre-indexed bar, roll, tick and desk-cost lookups for the study."""

    rolls: dict[tuple[str, dt.date], RollEntry]
    marked_sessions: dict[str, list[dt.date]]
    marks_1500: dict[str, dict[tuple[dt.date, int], BarMark]]
    day_bars: dict[str, dict[tuple[dt.date, int], DayBars]]
    ticks: TickBook
    desk_rt_bp: dict[str, float]  # round-trip desk cost at DECISION_K per root (never printed)
    hygiene: dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class CandidatePair:
    """One mapped (date, F, G) pair before bar pricing."""

    window: str
    op_date: dt.date
    f_root: str
    g_root: str
    direction: int
    exit_hm: int
    exit_time_str: str
    n_ops: int
    par_accepted_usd: float


@dataclass(frozen=True, slots=True, kw_only=True)
class PricedPair:
    """One fully priced H1 trade pair with derived returns, costs and flags (no raw prices)."""

    window: str
    op_date: dt.date
    prev_session: dt.date
    f_root: str
    g_root: str
    f_symbol: str
    g_symbol: str
    f_id: int
    g_id: int
    direction: int
    exit_hm: int
    exit_time_str: str
    n_ops: int
    par_accepted_usd: float
    rolled_on_day: bool
    entry_was_second: bool
    entry_fallback: bool
    exit_fallback: bool
    exit_ts_ns: int
    r_f_bp: float
    r_g_bp: float
    gross_bp: float
    desk_cost_bp: float
    net_bp: float
    stress_cost_bp: float
    net_stress_bp: float
    outright_gross_bp: float
    outright_net_bp: float
    outright_net_stress_bp: float
    overnight_bp: float | None
    intraday_bp: float | None
    split_0859_fallback: bool
    s2_gross_bp: float | None
    s2_net_bp: float | None
    s2_net_stress_bp: float | None
    s2_fallback: bool
    s3_gross_bp: float | None
    s3_net_bp: float | None
    s3_net_stress_bp: float | None
    s3_skip_reason: str | None
    path_gross_bp: dict[str, float | None]


# ----------------------------------------------------------------------------------- utilities
def parse_hm(clock: str) -> int:
    """Convert ``HH:MM`` New York clock string to minutes since midnight."""
    parts = clock.strip().split(":")
    if len(parts) < 2:
        msg = f"unexpected clock string {clock!r}"
        raise ValueError(msg)
    return int(parts[0]) * 60 + int(parts[1])


def parse_delivery_first(symbol: str, session_day: dt.date) -> dt.date:
    """First calendar day of delivery month from a CME futures symbol and session date."""
    code = symbol[2]
    yr_str = symbol[3:]
    month = MONTH_CODE[code]
    if len(yr_str) == 1:
        digit = int(yr_str)
        sess_ym = session_day.year * 12 + session_day.month
        cands = [y for y in range(session_day.year - 1, session_day.year + 10) if y % 10 == digit]
        year = min(cands, key=lambda y: abs((y * 12 + month) - sess_ym))
    elif len(yr_str) == 2:
        year = 2000 + int(yr_str)
    else:
        msg = f"unexpected CME symbol format {symbol!r}"
        raise ValueError(msg)
    return dt.date(year, month, 1)


def add_months(day: dt.date, months: int) -> dt.date:
    """Add an integer number of calendar months to the first day of a month."""
    total = (day.year * 12 + (day.month - 1)) + months
    return dt.date(total // 12, total % 12 + 1, day.day)


def active_roots_on(day: dt.date) -> tuple[str, ...]:
    """Futures roots eligible on ``day`` (TN enters on 2016-01-11)."""
    if day >= TN_LAUNCH:
        return ROOTS
    return tuple(r for r in ROOTS if r != "TN")


def nearest_hedge(f_root: str, uncovered: Sequence[str]) -> str:
    """Nearest uncovered root by ``|m_G - m_F|``, breaking ties toward the shorter term."""
    mf = MIN_TERM_MONTHS[f_root]
    return min(uncovered, key=lambda g: (abs(MIN_TERM_MONTHS[g] - mf), MIN_TERM_MONTHS[g]))


def canonical_hedge(f_root: str, day: dt.date) -> str:
    """Default nearest neighbour of ``f_root`` among all other active roots on ``day``."""
    others = [r for r in active_roots_on(day) if r != f_root]
    return nearest_hedge(f_root, others)


def window_of(day: dt.date) -> str | None:
    """Return ``'development'``, ``'validation'`` or ``None`` for ``day``."""
    for name, (d0, d1) in WINDOWS.items():
        if d0 <= day <= d1:
            return name
    return None


def prev_marked_session(sessions: Sequence[dt.date], day: dt.date) -> dt.date | None:
    """Last marked session strictly before ``day`` via binary search."""
    lo, hi = 0, len(sessions)
    while lo < hi:
        mid = (lo + hi) // 2
        if sessions[mid] < day:
            lo = mid + 1
        else:
            hi = mid
    return sessions[lo - 1] if lo > 0 else None


def next_marked_session(sessions: Sequence[dt.date], day: dt.date) -> dt.date | None:
    """First marked session strictly after ``day`` via binary search."""
    lo, hi = 0, len(sessions)
    while lo < hi:
        mid = (lo + hi) // 2
        if sessions[mid] <= day:
            lo = mid + 1
        else:
            hi = mid
    return sessions[lo] if lo < len(sessions) else None


def lookup_bar_window(
    bars: DayBars | None, lo_hm: int, hi_hm: int
) -> tuple[float, int, int] | None:
    """Last bar in ``[lo_hm, hi_hm]`` NY minutes on the session's calendar day."""
    if bars is None or len(bars.ny_hm) == 0:
        return None
    idx = int(np.searchsorted(bars.ny_hm, hi_hm, side="right")) - 1
    if idx < 0 or int(bars.ny_hm[idx]) < lo_hm:
        return None
    return float(bars.close[idx]), int(bars.ny_hm[idx]), int(bars.ts_ns[idx])


def leg_return_bp(entry_price: float, exit_price: float, root: str) -> float:
    """Long leg P&L in yield bp per unit DV01 (Amendment 1: long gains when price rises)."""
    return 1e4 * (exit_price / entry_price - 1.0) / DURATION[root]


def leg_stress_rt_bp(tick: float, entry_price: float, root: str) -> float:
    """One tick + USD 2.50 per contract per round trip, expressed in yield bp per unit DV01."""
    price_term = tick / entry_price
    fee_term = STRESS_FEE_USD / ((entry_price / 100.0) * FACE_USD[root])
    return 1e4 * (price_term + fee_term) / DURATION[root]


# ----------------------------------------------------------------------------------- data loader
def load_ticks() -> TickBook:
    """Load class-F futures instrument definitions for the six study roots."""
    cols = [
        "instrument_id",
        "raw_symbol",
        "activation",
        "expiration",
        "min_price_increment",
    ]
    inst = pd.read_parquet(
        ops1.study_dir() / "instruments.parquet",
        columns=cols,
        filters=[("root", "in", list(ROOTS)), ("instrument_class", "==", "F")],
    )
    if inst.duplicated(["instrument_id", "raw_symbol"]).any():
        msg = "duplicate (instrument_id, raw_symbol) in instruments.parquet"
        raise ValueError(msg)
    table = {
        (int(iid), str(sym)): (float(inc), act.date(), exp.date())
        for iid, sym, act, exp, inc in zip(
            inst["instrument_id"],
            inst["raw_symbol"],
            inst["activation"],
            inst["expiration"],
            inst["min_price_increment"],
            strict=True,
        )
    }
    return TickBook(table=table)


def load_rolls() -> dict[tuple[str, dt.date], RollEntry]:
    """Load front-contract schedule per (root, session_date), excluding pre-launch TN rows."""
    df = ops1.rolls()
    out: dict[tuple[str, dt.date], RollEntry] = {}
    for root, sdate, fid, fsym, rolled in zip(
        df["root"],
        df["session_date"],
        df["front_id"],
        df["front_symbol"],
        df["rolled"],
        strict=True,
    ):
        r = str(root)
        d = sdate.date()
        if r == "TN" and d < TN_LAUNCH:
            continue
        out[(r, d)] = RollEntry(front_id=int(fid), front_symbol=str(fsym), rolled=bool(rolled))
    return out


def load_market_data(needed_intraday_dates: set[dt.date]) -> MarketData:
    """Load rolls, ticks, desk costs and 1-minute bars with full data-hygiene checks."""
    rolls = load_rolls()
    ticks = load_ticks()
    dc_map = desk_cost.load(ops1.study_dir() / "desk_cost.toml")
    desk_rt = {r: dc_map[r].round_trip_bp(DECISION_K) for r in ROOTS}

    marks_1500: dict[str, dict[tuple[dt.date, int], BarMark]] = {}
    marked_sessions: dict[str, list[dt.date]] = {}
    day_bars: dict[str, dict[tuple[dt.date, int], DayBars]] = {}
    per_root_hygiene: dict[str, dict[str, object]] = {}

    for root in ROOTS:
        df = ops1.bars_1m(root)
        n_dups = int(df.duplicated(["ts", "instrument_id"]).sum())
        n_nonpos = int((df["close"] <= 0).sum())
        is_mono = bool(df["ts"].is_monotonic_increasing)
        if n_dups > 0 or n_nonpos > 0:
            msg = f"{root}: bar hygiene violation (dups={n_dups}, nonpos={n_nonpos})"
            raise ValueError(msg)
        if not is_mono:
            df = df.sort_values("ts")

        sdate_series = pd.to_datetime(df["session_date"]).dt.date
        ny_ts = df["ts"].dt.tz_convert(NY)
        ny_date = ny_ts.dt.date
        ny_hm = (ny_ts.dt.hour * 60 + ny_ts.dt.minute).to_numpy(dtype=np.int64)
        same_day = (ny_date == sdate_series).to_numpy(dtype=bool)

        # 15:00 marks (C1: close of 14:59 NY bar, fallback last bar in 14:00..14:59)
        m_mask = same_day & (ny_hm >= MARK_1500_LO) & (ny_hm <= MARK_1500_HI)
        m_df = df.loc[m_mask, ["instrument_id", "close", "ts"]].assign(
            sdate=sdate_series.loc[m_mask].to_numpy(),
            ny_hm=ny_hm[m_mask],
        )
        m_last = m_df.groupby(["sdate", "instrument_id"], sort=False).last()
        root_marks = {
            (key[0], int(key[1])): BarMark(
                price=float(close), ny_hm=int(hm), ts_utc=pd.Timestamp(ts)
            )
            for key, close, hm, ts in zip(
                m_last.index,
                m_last["close"],
                m_last["ny_hm"],
                m_last["ts"],
                strict=True,
            )
        }
        marks_1500[root] = root_marks

        # Sessions where this root's front contract has a 15:00 mark
        root_roll_dates = sorted(d for (r, d) in rolls if r == root)
        valid_s = [d for d in root_roll_dates if (d, rolls[(root, d)].front_id) in root_marks]
        marked_sessions[root] = valid_s

        # Intraday bars on NY calendar day == session_date for dates needed by ops / benchmarks / paths
        keep_mask = same_day & sdate_series.isin(needed_intraday_dates).to_numpy(dtype=bool)
        sub = df.loc[keep_mask, ["instrument_id", "close", "ts"]].assign(
            sdate=sdate_series.loc[keep_mask].to_numpy(),
            ny_hm=ny_hm[keep_mask],
        )
        root_day_bars: dict[tuple[dt.date, int], DayBars] = {}
        for (sd, iid), grp in sub.groupby(["sdate", "instrument_id"], sort=False):
            ts_arr = grp["ts"].astype("int64").to_numpy(dtype=np.int64)
            root_day_bars[(sd, int(iid))] = DayBars(
                ny_hm=grp["ny_hm"].to_numpy(dtype=np.int64),
                close=grp["close"].to_numpy(dtype=np.float64),
                ts_ns=ts_arr,
            )
        day_bars[root] = root_day_bars

        per_root_hygiene[root] = {
            "n_bars": len(df),
            "duplicates": n_dups,
            "non_positive_close": n_nonpos,
            "monotonic_ts": is_mono,
            "roll_sessions": len(root_roll_dates),
            "front_marked_sessions": len(valid_s),
            "unmarked_roll_sessions": len(root_roll_dates) - len(valid_s),
        }

    # Check degraded dates from dataset_condition.parquet
    dc_df = pd.read_parquet(ops1.study_dir() / "dataset_condition.parquet")
    degraded = sorted(
        d.date().isoformat()
        for d in pd.to_datetime(dc_df.loc[dc_df["condition"] != "available", "date"])
        if d.year <= 2022
    )
    hygiene: dict[str, object] = {
        "per_root": per_root_hygiene,
        "degraded_dates_pre_2023": degraded,
    }
    return MarketData(
        rolls=rolls,
        marked_sessions=marked_sessions,
        marks_1500=marks_1500,
        day_bars=day_bars,
        ticks=ticks,
        desk_rt_bp=desk_rt,
        hygiene=hygiene,
    )


# ----------------------------------------------------------------------------------- ops mapping
def map_treasury_operations(
    tsy_df: pd.DataFrame,
    rolls: Mapping[tuple[str, dt.date], RollEntry],
) -> tuple[
    dict[str, list[dt.date]],
    list[CandidatePair],
    dict[str, object],
    dict[dt.date, tuple[int, int, set[str]]],
    set[dt.date],
]:
    """Filter and map every row of ``fed_tsy_ops`` with zero silent drops.

    Returns:
        - eligible operation days per window (764 dev, 405 val)
        - candidate (date, F, G) pairs before bar pricing
        - complete exclusion and accounting table
        - per-day summary ``day -> (latest_purchase_close_hm, n_purchases, all_covered_roots)``
        - set of ALL dates with any coupon operation of ANY size (for benchmark b)
    """
    df = tsy_df.copy()
    df["par_usd"] = pd.to_numeric(df["totalParAmtAccepted"], errors="raise")
    df["op_date"] = df["operationDate"].map(dt.date.fromisoformat)

    coupon_types = {"Outright Coupon Purchase", "Outright Coupon Sale"}
    all_coupon_dates: set[dt.date] = set(df.loc[df["operationType"].isin(coupon_types), "op_date"])

    excluded_ops: dict[str, int] = {
        "non_coupon_type": 0,
        "par_below_100m": 0,
        "outside_study_windows": 0,
        "no_future_covered": 0,
    }
    non_coupon_breakdown: dict[str, int] = {}
    small_coupon_rows: list[dict[str, object]] = []
    unmapped_by_window: dict[str, int] = {"development": 0, "validation": 0}
    eligible_rows: list[dict[str, object]] = []

    for row in df.itertuples(index=False):
        op_type = str(row.operationType)
        op_date: dt.date = row.op_date
        par_usd = float(row.par_usd)
        if op_type not in coupon_types:
            excluded_ops["non_coupon_type"] += 1
            non_coupon_breakdown[op_type] = non_coupon_breakdown.get(op_type, 0) + 1
            continue
        if par_usd < MIN_PAR_USD:
            excluded_ops["par_below_100m"] += 1
            small_coupon_rows.append(
                {
                    "date": op_date.isoformat(),
                    "operation_id": str(row.operationId),
                    "type": op_type,
                    "par_accepted_usd": par_usd,
                }
            )
            continue
        win = window_of(op_date)
        if win is None:
            excluded_ops["outside_study_windows"] += 1
            continue
        eligible_rows.append(
            {
                "window": win,
                "op_date": op_date,
                "op_id": str(row.operationId),
                "direction": 1 if op_type == "Outright Coupon Purchase" else -1,
                "close_time": str(row.closeTime),
                "close_hm": parse_hm(str(row.closeTime)),
                "m_start": dt.date.fromisoformat(str(row.maturityRangeStart)),
                "m_end": dt.date.fromisoformat(str(row.maturityRangeEnd)),
                "par_usd": par_usd,
            }
        )

    elig_df = pd.DataFrame(eligible_rows)
    op_days_by_window: dict[str, list[dt.date]] = {
        w: sorted(elig_df.loc[elig_df["window"] == w, "op_date"].unique().tolist()) for w in WINDOWS
    }

    candidates: list[CandidatePair] = []
    mapped_op_count = 0
    skipped_mixed: list[dict[str, object]] = []
    skipped_no_hedge: list[dict[str, object]] = []
    day_purchase_info: dict[dt.date, tuple[int, int, set[str]]] = {}

    for op_date, day_grp in elig_df.groupby("op_date", sort=True):
        win = str(day_grp["window"].iloc[0])
        active = active_roots_on(op_date)
        sf_map: dict[str, dt.date] = {}
        for r in active:
            entry = rolls.get((r, op_date))
            if entry is None:
                msg = f"missing roll entry for ({r}, {op_date})"
                raise KeyError(msg)
            deliv = parse_delivery_first(entry.front_symbol, op_date)
            sf_map[r] = add_months(deliv, MIN_TERM_MONTHS[r])

        covered_by_f: dict[str, list[dict[str, object]]] = {r: [] for r in active}
        for op in day_grp.to_dict("records"):
            hits = [r for r, sf_d in sf_map.items() if op["m_start"] <= sf_d <= op["m_end"]]
            if hits:
                mapped_op_count += 1
                for r in hits:
                    covered_by_f[r].append(op)
            else:
                excluded_ops["no_future_covered"] += 1
                unmapped_by_window[win] += 1

        all_covered = {r for r, lst in covered_by_f.items() if lst}
        uncovered = [r for r in active if r not in all_covered]

        purch_ops = day_grp.loc[day_grp["direction"] == 1]
        if not purch_ops.empty:
            day_purchase_info[op_date] = (
                int(purch_ops["close_hm"].max()),
                len(purch_ops),
                all_covered,
            )

        for f_root in active:
            ops_f = covered_by_f[f_root]
            if not ops_f:
                continue
            dirs = {int(o["direction"]) for o in ops_f}
            if len(dirs) > 1:
                skipped_mixed.append({"window": win, "date": op_date.isoformat(), "future": f_root})
                continue
            if not uncovered:
                skipped_no_hedge.append(
                    {"window": win, "date": op_date.isoformat(), "future": f_root}
                )
                continue
            g_root = nearest_hedge(f_root, uncovered)
            latest_op = max(ops_f, key=lambda o: int(o["close_hm"]))
            candidates.append(
                CandidatePair(
                    window=win,
                    op_date=op_date,
                    f_root=f_root,
                    g_root=g_root,
                    direction=next(iter(dirs)),
                    exit_hm=int(latest_op["close_hm"]),
                    exit_time_str=str(latest_op["close_time"]),
                    n_ops=len(ops_f),
                    par_accepted_usd=float(sum(float(o["par_usd"]) for o in ops_f)),
                )
            )

    # Hard accounting assertion: zero silent drops at operation level
    total_accounted = mapped_op_count + sum(excluded_ops.values())
    if total_accounted != len(df):
        msg = f"operation accounting mismatch: {total_accounted} != {len(df)}"
        raise AssertionError(msg)

    audit: dict[str, object] = {
        "total_fed_tsy_ops_rows": len(df),
        "eligible_coupon_ops_total": len(elig_df),
        "eligible_coupon_ops_by_window": {w: int((elig_df["window"] == w).sum()) for w in WINDOWS},
        "eligible_op_days_by_window": {w: len(ds) for w, ds in op_days_by_window.items()},
        "mapped_eligible_ops": mapped_op_count,
        "excluded_ops_counts": excluded_ops,
        "non_coupon_type_breakdown": non_coupon_breakdown,
        "unmapped_eligible_ops_by_window": unmapped_by_window,
        "small_coupon_ops_excluded": small_coupon_rows,
        "candidate_pairs_mapped": len(candidates) + len(skipped_mixed) + len(skipped_no_hedge),
        "skipped_mixed_direction_pairs": len(skipped_mixed),
        "skipped_no_hedge_pairs": len(skipped_no_hedge),
        "skipped_no_hedge_dates": sorted({str(x["date"]) for x in skipped_no_hedge}),
        "accounting_check_passed": total_accounted == len(df),
    }
    return op_days_by_window, candidates, audit, day_purchase_info, all_coupon_dates


# ----------------------------------------------------------------------------------- pricing
def price_single_pair_window(
    mkt: MarketData,
    day: dt.date,
    f_root: str,
    g_root: str,
    direction: int,
    exit_hm: int,
) -> tuple[float, float, float, float, dt.date, bool, bool, int] | None:
    """Price one (F, G) pair from prior 15:00 mark to ``exit_hm`` on ``day``.

    Returns ``(r_f, r_g, desk_cost_bp, stress_cost_bp, prev_sess, entry_fb, exit_fb, exit_ts_ns)``
    or ``None`` if entry or exit bar is absent.
    """
    f_roll = mkt.rolls.get((f_root, day))
    g_roll = mkt.rolls.get((g_root, day))
    if f_roll is None or g_roll is None:
        return None
    f_prev = prev_marked_session(mkt.marked_sessions[f_root], day)
    g_prev = prev_marked_session(mkt.marked_sessions[g_root], day)
    if f_prev is None or g_prev is None or f_prev != g_prev:
        return None

    f_ent = mkt.marks_1500[f_root].get((f_prev, f_roll.front_id))
    g_ent = mkt.marks_1500[g_root].get((g_prev, g_roll.front_id))
    if f_ent is None or g_ent is None:
        return None

    f_ex = lookup_bar_window(
        mkt.day_bars[f_root].get((day, f_roll.front_id)), exit_hm - EXIT_FB_MIN, exit_hm - 1
    )
    g_ex = lookup_bar_window(
        mkt.day_bars[g_root].get((day, g_roll.front_id)), exit_hm - EXIT_FB_MIN, exit_hm - 1
    )
    if f_ex is None or g_ex is None:
        return None

    r_f = leg_return_bp(f_ent.price, f_ex[0], f_root)
    r_g = leg_return_bp(g_ent.price, g_ex[0], g_root)
    cost_desk = mkt.desk_rt_bp[f_root] + mkt.desk_rt_bp[g_root]
    f_tick = mkt.ticks.tick(f_roll.front_id, f_roll.front_symbol, day)
    g_tick = mkt.ticks.tick(g_roll.front_id, g_roll.front_symbol, day)
    cost_stress = leg_stress_rt_bp(f_tick, f_ent.price, f_root) + leg_stress_rt_bp(
        g_tick, g_ent.price, g_root
    )
    entry_fb = (f_ent.ny_hm != MARK_1500_HI) or (g_ent.ny_hm != MARK_1500_HI)
    exit_fb = (f_ex[1] != exit_hm - 1) or (g_ex[1] != exit_hm - 1)
    exit_ts_ns = max(f_ex[2], g_ex[2])
    _ = direction
    return r_f, r_g, cost_desk, cost_stress, f_prev, entry_fb, exit_fb, exit_ts_ns


def compute_cumulative_path(
    mkt: MarketData,
    cand: CandidatePair,
    f_ent_price: float,
    g_ent_price: float,
    f_roll: RollEntry,
    g_roll: RollEntry,
) -> dict[str, float | None]:
    """Cumulative gross pair P&L (bp) from entry through close to next-session 15:00."""
    day = cand.op_date
    d_sign = float(cand.direction)
    f_bars = mkt.day_bars[cand.f_root].get((day, f_roll.front_id))
    g_bars = mkt.day_bars[cand.g_root].get((day, g_roll.front_id))

    def cum_at(lo_hm: int, hi_hm: int) -> float | None:
        fb = lookup_bar_window(f_bars, lo_hm, hi_hm)
        gb = lookup_bar_window(g_bars, lo_hm, hi_hm)
        if fb is None or gb is None:
            return None
        rf = leg_return_bp(f_ent_price, fb[0], cand.f_root)
        rg = leg_return_bp(g_ent_price, gb[0], cand.g_root)
        return d_sign * (rf - rg)

    path: dict[str, float | None] = {
        "entry_prev_1500": 0.0,
        "d_0845": cum_at(MARK_0844_LO, MARK_0844_HI),
        "d_0859": cum_at(MARK_0859_LO, MARK_0859_HI),
    }
    for off in PATH_OFFSETS_MIN:
        label = "close" if off == 0 else f"close_{off:+d}m"
        target_end = cand.exit_hm + off - 1
        lo = target_end - (EXIT_FB_MIN - 1)
        if off > 0 and target_end > MARK_1500_HI:
            path[label] = None
        else:
            path[label] = cum_at(lo, target_end)

    # Day d 15:00 mark on same front_id(d)
    f_d15 = mkt.marks_1500[cand.f_root].get((day, f_roll.front_id))
    g_d15 = mkt.marks_1500[cand.g_root].get((day, g_roll.front_id))
    day_d_1500: float | None = None
    if f_d15 is not None and g_d15 is not None:
        day_d_1500 = d_sign * (
            leg_return_bp(f_ent_price, f_d15.price, cand.f_root)
            - leg_return_bp(g_ent_price, g_d15.price, cand.g_root)
        )
    path["day_d_1500"] = day_d_1500

    # Next marked session 15:00 (roll-free: link from day d 15:00 using front_id(d_next) on both)
    next_cum: float | None = None
    if day_d_1500 is not None:
        f_next = next_marked_session(mkt.marked_sessions[cand.f_root], day)
        g_next = next_marked_session(mkt.marked_sessions[cand.g_root], day)
        if f_next is not None and f_next == g_next:
            fn_roll = mkt.rolls.get((cand.f_root, f_next))
            gn_roll = mkt.rolls.get((cand.g_root, g_next))
            if fn_roll is not None and gn_roll is not None:
                f_d0 = mkt.marks_1500[cand.f_root].get((day, fn_roll.front_id))
                f_d1 = mkt.marks_1500[cand.f_root].get((f_next, fn_roll.front_id))
                g_d0 = mkt.marks_1500[cand.g_root].get((day, gn_roll.front_id))
                g_d1 = mkt.marks_1500[cand.g_root].get((g_next, gn_roll.front_id))
                if all(x is not None for x in (f_d0, f_d1, g_d0, g_d1)):
                    assert f_d0 is not None
                    assert f_d1 is not None
                    assert g_d0 is not None
                    assert g_d1 is not None
                    step = d_sign * (
                        leg_return_bp(f_d0.price, f_d1.price, cand.f_root)
                        - leg_return_bp(g_d0.price, g_d1.price, cand.g_root)
                    )
                    next_cum = day_d_1500 + step
    path["next_session_1500"] = next_cum
    return path


def price_h1_candidates(
    mkt: MarketData,
    candidates: Sequence[CandidatePair],
) -> tuple[list[PricedPair], list[dict[str, object]]]:
    """Price every candidate H1 pair, logging any missing entry or exit bar."""
    priced: list[PricedPair] = []
    dropped: list[dict[str, object]] = []

    for cand in candidates:
        day = cand.op_date
        f_roll = mkt.rolls[(cand.f_root, day)]
        g_roll = mkt.rolls[(cand.g_root, day)]
        res = price_single_pair_window(
            mkt, day, cand.f_root, cand.g_root, cand.direction, cand.exit_hm
        )
        if res is None:
            dropped.append(
                {
                    "window": cand.window,
                    "date": day.isoformat(),
                    "f_root": cand.f_root,
                    "g_root": cand.g_root,
                    "exit_time": cand.exit_time_str,
                    "reason": "missing_entry_or_exit_bar",
                }
            )
            continue
        r_f, r_g, cost_desk, cost_stress, prev_s, ent_fb, ex_fb, exit_ts_ns = res
        d_sign = float(cand.direction)
        gross = d_sign * (r_f - r_g)
        out_gross = d_sign * r_f
        out_desk = mkt.desk_rt_bp[cand.f_root]

        f_ent = mkt.marks_1500[cand.f_root][(prev_s, f_roll.front_id)]
        g_ent = mkt.marks_1500[cand.g_root][(prev_s, g_roll.front_id)]
        f_tick = mkt.ticks.tick(f_roll.front_id, f_roll.front_symbol, day)
        out_stress = leg_stress_rt_bp(f_tick, f_ent.price, cand.f_root)

        f_prev_front = mkt.rolls[(cand.f_root, prev_s)].front_id
        g_prev_front = mkt.rolls[(cand.g_root, prev_s)].front_id
        entry_was_second = (f_roll.front_id != f_prev_front) or (g_roll.front_id != g_prev_front)
        rolled_on_day = f_roll.rolled or g_roll.rolled

        # Overnight / intraday split at 08:59 (fallback 08:45..08:58; Amendment 2.3)
        f_bars = mkt.day_bars[cand.f_root].get((day, f_roll.front_id))
        g_bars = mkt.day_bars[cand.g_root].get((day, g_roll.front_id))
        f_ex = lookup_bar_window(f_bars, cand.exit_hm - EXIT_FB_MIN, cand.exit_hm - 1)
        g_ex = lookup_bar_window(g_bars, cand.exit_hm - EXIT_FB_MIN, cand.exit_hm - 1)
        assert f_ex is not None
        assert g_ex is not None

        f_859 = lookup_bar_window(f_bars, MARK_0859_LO, MARK_0859_HI)
        g_859 = lookup_bar_window(g_bars, MARK_0859_LO, MARK_0859_HI)
        ov_bp: float | None = None
        in_bp: float | None = None
        fb_859 = False
        if f_859 is not None and g_859 is not None:
            ov_bp = d_sign * (
                leg_return_bp(f_ent.price, f_859[0], cand.f_root)
                - leg_return_bp(g_ent.price, g_859[0], cand.g_root)
            )
            in_bp = d_sign * (
                leg_return_bp(f_859[0], f_ex[0], cand.f_root)
                - leg_return_bp(g_859[0], g_ex[0], cand.g_root)
            )
            fb_859 = (f_859[1] != MARK_0859_HI) or (g_859[1] != MARK_0859_HI)

        # Secondary 2: entry at close of 08:44 bar (fallback 08:30..08:44)
        f_844 = lookup_bar_window(f_bars, MARK_0844_LO, MARK_0844_HI)
        g_844 = lookup_bar_window(g_bars, MARK_0844_LO, MARK_0844_HI)
        s2_gross: float | None = None
        s2_net: float | None = None
        s2_stress: float | None = None
        s2_fb = False
        if f_844 is not None and g_844 is not None:
            s2_gross = d_sign * (
                leg_return_bp(f_844[0], f_ex[0], cand.f_root)
                - leg_return_bp(g_844[0], g_ex[0], cand.g_root)
            )
            g_tick = mkt.ticks.tick(g_roll.front_id, g_roll.front_symbol, day)
            s2_cost_st = leg_stress_rt_bp(f_tick, f_844[0], cand.f_root) + leg_stress_rt_bp(
                g_tick, g_844[0], cand.g_root
            )
            s2_net = s2_gross - cost_desk
            s2_stress = s2_gross - s2_cost_st
            s2_fb = (f_844[1] != MARK_0844_HI) or (g_844[1] != MARK_0844_HI)

        # Secondary 3: exit to 15:00 mark of day d, reversed (-direction)
        s3_gross: float | None = None
        s3_net: float | None = None
        s3_stress: float | None = None
        s3_reason: str | None = None
        if cand.exit_hm >= 15 * 60:
            s3_reason = "exit_at_or_after_1500"
        else:
            f_d15 = mkt.marks_1500[cand.f_root].get((day, f_roll.front_id))
            g_d15 = mkt.marks_1500[cand.g_root].get((day, g_roll.front_id))
            if f_d15 is None or g_d15 is None:
                s3_reason = "missing_day_d_1500_mark"
            else:
                s3_gross = -d_sign * (
                    leg_return_bp(f_ex[0], f_d15.price, cand.f_root)
                    - leg_return_bp(g_ex[0], g_d15.price, cand.g_root)
                )
                g_tick = mkt.ticks.tick(g_roll.front_id, g_roll.front_symbol, day)
                s3_cost_st = leg_stress_rt_bp(f_tick, f_ex[0], cand.f_root) + leg_stress_rt_bp(
                    g_tick, g_ex[0], cand.g_root
                )
                s3_net = s3_gross - cost_desk
                s3_stress = s3_gross - s3_cost_st

        path = compute_cumulative_path(mkt, cand, f_ent.price, g_ent.price, f_roll, g_roll)

        priced.append(
            PricedPair(
                window=cand.window,
                op_date=day,
                prev_session=prev_s,
                f_root=cand.f_root,
                g_root=cand.g_root,
                f_symbol=f_roll.front_symbol,
                g_symbol=g_roll.front_symbol,
                f_id=f_roll.front_id,
                g_id=g_roll.front_id,
                direction=cand.direction,
                exit_hm=cand.exit_hm,
                exit_time_str=cand.exit_time_str,
                n_ops=cand.n_ops,
                par_accepted_usd=cand.par_accepted_usd,
                rolled_on_day=rolled_on_day,
                entry_was_second=entry_was_second,
                entry_fallback=ent_fb,
                exit_fallback=ex_fb,
                exit_ts_ns=exit_ts_ns,
                r_f_bp=r_f,
                r_g_bp=r_g,
                gross_bp=gross,
                desk_cost_bp=cost_desk,
                net_bp=gross - cost_desk,
                stress_cost_bp=cost_stress,
                net_stress_bp=gross - cost_stress,
                outright_gross_bp=out_gross,
                outright_net_bp=out_gross - out_desk,
                outright_net_stress_bp=out_gross - out_stress,
                overnight_bp=ov_bp,
                intraday_bp=in_bp,
                split_0859_fallback=fb_859,
                s2_gross_bp=s2_gross,
                s2_net_bp=s2_net,
                s2_net_stress_bp=s2_stress,
                s2_fallback=s2_fb,
                s3_gross_bp=s3_gross,
                s3_net_bp=s3_net,
                s3_net_stress_bp=s3_stress,
                s3_skip_reason=s3_reason,
                path_gross_bp=path,
            )
        )

    return priced, dropped


# ----------------------------------------------------------------------------------- statistics
def nw_lag(n: int) -> int:
    """Pre-registered Newey-West lag: max(floor(4 * (T / 100)^(2/9)), 2)."""
    return max(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)), 2)


def nw_t(x: FloatArray) -> float:
    """Newey-West (Bartlett kernel) t-statistic of the mean; NaN under 6 obs."""
    v = np.asarray(x, dtype=np.float64)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 6:
        return math.nan
    lag = min(nw_lag(n), n - 1)
    e = v - float(v.mean())
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def holm_one_sided(t_stats: Sequence[float]) -> tuple[list[float], list[float]]:
    """One-sided upper-tail normal p-values and Holm step-down adjusted p-values."""
    raw = [float(stats.norm.sf(t)) if math.isfinite(t) else 1.0 for t in t_stats]
    m = len(raw)
    order = np.argsort(raw)
    adj = [1.0] * m
    running = 0.0
    for rank, idx in enumerate(order):
        running = max(running, min(1.0, (m - rank) * raw[int(idx)]))
        adj[int(idx)] = running
    return raw, adj


def deflated_sharpe(daily_net: FloatArray, trial_daily_srs: Sequence[float]) -> dict[str, float]:
    """Bailey and Lopez de Prado (2014) Deflated Sharpe Ratio on H1's daily net series."""
    v = np.asarray(daily_net, dtype=np.float64)
    n = len(v)
    trials = len(trial_daily_srs)
    sd = float(np.std(v, ddof=1))
    sr = float(v.mean()) / sd if sd > 0 else math.nan
    sd_trials = float(np.std(trial_daily_srs, ddof=1)) if trials > 1 else 0.0
    emc = 0.5772156649015329
    sr0 = sd_trials * (
        (1.0 - emc) * float(stats.norm.ppf(1.0 - 1.0 / trials))
        + emc * float(stats.norm.ppf(1.0 - 1.0 / (trials * math.e)))
    )
    sk = float(stats.skew(v))
    ku = float(stats.kurtosis(v, fisher=False))
    denom = math.sqrt(max(1.0 - sk * sr + (ku - 1.0) / 4.0 * sr**2, 1e-12))
    z = (sr - sr0) * math.sqrt(n - 1) / denom
    return {
        "sr_daily": sr,
        "sr0_daily": sr0,
        "skewness": sk,
        "kurtosis": ku,
        "n_days": n,
        "n_trials": trials,
        "dsr": float(stats.norm.cdf(z)),
    }


def window_years(window: str) -> float:
    """Calendar length of ``window`` in years."""
    d0, d1 = WINDOWS[window]
    return ((d1 - d0).days + 1) / 365.25


def summarize_daily_and_pairs(
    op_days: Sequence[dt.date],
    pair_dates: Sequence[dt.date],
    pair_gross: FloatArray,
    pair_net: FloatArray,
    pair_stress: FloatArray,
    years_span: float,
    pair_directions: IntArray | None = None,
) -> dict[str, object]:
    """Compute headline daily (all eligible op days; no pair = 0) and per-pair statistics."""
    n_days = len(op_days)
    n_pairs = len(pair_dates)
    day_idx = {d: i for i, d in enumerate(op_days)}
    d_gross = np.zeros(n_days, dtype=np.float64)
    d_net = np.zeros(n_days, dtype=np.float64)
    d_stress = np.zeros(n_days, dtype=np.float64)
    d_cnt = np.zeros(n_days, dtype=np.int64)

    for d, g, nt, st in zip(pair_dates, pair_gross, pair_net, pair_stress, strict=True):
        idx = day_idx[d]
        d_gross[idx] += g
        d_net[idx] += nt
        d_stress[idx] += st
        d_cnt[idx] += 1

    active_mask = d_cnt > 0
    n_active_days = int(active_mask.sum())
    op_days_per_year = n_days / years_span if years_span > 0 else math.nan

    mean_p_gross = float(pair_gross.mean()) if n_pairs else math.nan
    mean_p_net = float(pair_net.mean()) if n_pairs else math.nan
    mean_p_stress = float(pair_stress.mean()) if n_pairs else math.nan
    sd_p_net = float(np.std(pair_net, ddof=1)) if n_pairs > 1 else math.nan

    mean_d_gross = float(d_gross.mean()) if n_days else math.nan
    mean_d_net = float(d_net.mean()) if n_days else math.nan
    mean_d_stress = float(d_stress.mean()) if n_days else math.nan
    sd_d_gross = float(np.std(d_gross, ddof=1)) if n_days > 1 else math.nan
    sd_d_net = float(np.std(d_net, ddof=1)) if n_days > 1 else math.nan

    sr_daily_net = mean_d_net / sd_d_net if sd_d_net > 0 else math.nan
    sr_ann_net = (
        sr_daily_net * math.sqrt(op_days_per_year) if math.isfinite(sr_daily_net) else math.nan
    )
    sr_ann_gross = (
        (mean_d_gross / sd_d_gross) * math.sqrt(op_days_per_year) if sd_d_gross > 0 else math.nan
    )

    # Concentration on daily series
    years_arr = np.array([d.year for d in op_days], dtype=np.int64)
    i_best = int(np.argmax(d_net)) if n_days else 0
    i_worst = int(np.argmin(d_net)) if n_days else 0
    mean_wo_best = float(np.delete(d_net, i_best).mean()) if n_days > 1 else math.nan
    mean_wo_worst = float(np.delete(d_net, i_worst).mean()) if n_days > 1 else math.nan

    loyo_map: dict[str, float] = {}
    for yr in np.unique(years_arr):
        rem = d_net[years_arr != yr]
        loyo_map[str(int(yr))] = nw_t(rem)
    loyo_vals = [v for v in loyo_map.values() if math.isfinite(v)]

    # By calendar year
    by_year: dict[str, dict[str, object]] = {}
    p_years = np.array([d.year for d in pair_dates], dtype=np.int64)
    for yr in np.unique(years_arr):
        ym = years_arr == yr
        pm = p_years == yr
        dn_y = d_net[ym]
        pn_y = pair_net[pm]
        pg_y = pair_gross[pm]
        ps_y = pair_stress[pm]
        by_year[str(int(yr))] = {
            "op_days": int(ym.sum()),
            "active_days": int((d_cnt[ym] > 0).sum()),
            "pairs": int(pm.sum()),
            "mean_gross_bp_per_pair": float(pg_y.mean()) if pm.any() else None,
            "mean_net_bp_per_pair": float(pn_y.mean()) if pm.any() else None,
            "mean_stress_bp_per_pair": float(ps_y.mean()) if pm.any() else None,
            "mean_net_bp_per_day": float(dn_y.mean()),
            "nw_t_daily_net": nw_t(dn_y),
            "hit_rate_pairs": float((pn_y > 0).mean()) if pm.any() else None,
        }

    share_sales = (
        float((pair_directions == -1).mean())
        if pair_directions is not None and n_pairs > 0
        else 0.0
    )

    return {
        "op_days": n_days,
        "active_days": n_active_days,
        "zero_pair_op_days": n_days - n_active_days,
        "pairs": n_pairs,
        "share_of_sales": share_sales,
        "years_in_window": years_span,
        "op_days_per_year": op_days_per_year,
        "mean_gross_bp_per_pair": mean_p_gross,
        "mean_net_bp_per_pair": mean_p_net,
        "sd_net_bp_per_pair": sd_p_net,
        "mean_stress_bp_per_pair": mean_p_stress,
        "usd_net_per_pair_3k": mean_p_net * USD_PER_BP if math.isfinite(mean_p_net) else math.nan,
        "mean_gross_bp_per_day": mean_d_gross,
        "mean_net_bp_per_day": mean_d_net,
        "sd_net_bp_per_day": sd_d_net,
        "mean_stress_bp_per_day": mean_d_stress,
        "usd_net_per_day_3k": mean_d_net * USD_PER_BP if math.isfinite(mean_d_net) else math.nan,
        "nw_lag": nw_lag(n_days) if n_days >= 6 else 0,
        "nw_t_daily_gross": nw_t(d_gross),
        "nw_t_daily_net": nw_t(d_net),
        "nw_t_daily_stress": nw_t(d_stress),
        "nw_t_pair_net": nw_t(pair_net),
        "sharpe_daily_net": sr_daily_net,
        "sharpe_annual_gross": sr_ann_gross,
        "sharpe_annual_net": sr_ann_net,
        "hit_rate_pairs": float((pair_net > 0).mean()) if n_pairs else math.nan,
        "hit_rate_active_days": float((d_net[active_mask] > 0).mean())
        if n_active_days
        else math.nan,
        "hit_rate_all_op_days": float((d_net > 0).mean()) if n_days else math.nan,
        "concentration": {
            "best_day_date": op_days[i_best].isoformat() if n_days else None,
            "best_day_net_bp": float(d_net[i_best]) if n_days else math.nan,
            "mean_daily_net_without_best_bp": mean_wo_best,
            "worst_day_date": op_days[i_worst].isoformat() if n_days else None,
            "worst_day_net_bp": float(d_net[i_worst]) if n_days else math.nan,
            "mean_daily_net_without_worst_bp": mean_wo_worst,
            "loyo_nw_t": loyo_map,
            "loyo_nw_t_range": [min(loyo_vals), max(loyo_vals)]
            if loyo_vals
            else [math.nan, math.nan],
        },
        "by_year": by_year,
    }


def summarize_h1_window(
    window: str,
    op_days: Sequence[dt.date],
    pairs: Sequence[PricedPair],
) -> dict[str, object]:
    """Full section 3 + Amendment 3 report for H1 on one window."""
    sub = [p for p in pairs if p.window == window]
    p_dates = [p.op_date for p in sub]
    p_gross = np.array([p.gross_bp for p in sub], dtype=np.float64)
    p_net = np.array([p.net_bp for p in sub], dtype=np.float64)
    p_stress = np.array([p.net_stress_bp for p in sub], dtype=np.float64)
    p_dirs = np.array([p.direction for p in sub], dtype=np.int64)

    rep = summarize_daily_and_pairs(
        op_days, p_dates, p_gross, p_net, p_stress, window_years(window), p_dirs
    )

    # By purchased future F (section 3 + Amendment 3.1)
    total_net_bp = float(p_net.sum()) if len(p_net) else 0.0
    by_future: dict[str, dict[str, object]] = {}
    for root in ROOTS:
        rf = [p for p in sub if p.f_root == root]
        if not rf:
            continue
        rf_g = np.array([p.gross_bp for p in rf], dtype=np.float64)
        rf_n = np.array([p.net_bp for p in rf], dtype=np.float64)
        rf_s = np.array([p.net_stress_bp for p in rf], dtype=np.float64)
        by_future[root] = {
            "pairs": len(rf),
            "share_of_pairs": len(rf) / len(sub),
            "share_of_total_net_bp": float(rf_n.sum()) / total_net_bp
            if total_net_bp != 0
            else math.nan,
            "total_net_bp": float(rf_n.sum()),
            "mean_gross_bp_per_pair": float(rf_g.mean()),
            "mean_net_bp_per_pair": float(rf_n.mean()),
            "mean_stress_bp_per_pair": float(rf_s.mean()),
            "nw_t_net": nw_t(rf_n),
            "hit_rate_net": float((rf_n > 0).mean()),
            "hedges": dict(pd.Series([p.g_root for p in rf]).value_counts().to_dict()),
        }
    rep["by_future"] = by_future

    # Purchases vs sales separately
    by_dir: dict[str, dict[str, object]] = {}
    for label, d_val in (("purchases", 1), ("sales", -1)):
        rd = [p for p in sub if p.direction == d_val]
        if not rd:
            by_dir[label] = {"pairs": 0}
            continue
        rd_g = np.array([p.gross_bp for p in rd], dtype=np.float64)
        rd_n = np.array([p.net_bp for p in rd], dtype=np.float64)
        rd_s = np.array([p.net_stress_bp for p in rd], dtype=np.float64)
        by_dir[label] = {
            "pairs": len(rd),
            "days": len({p.op_date for p in rd}),
            "mean_gross_bp_per_pair": float(rd_g.mean()),
            "mean_net_bp_per_pair": float(rd_n.mean()),
            "mean_stress_bp_per_pair": float(rd_s.mean()),
            "nw_t_pair_net": nw_t(rd_n),
            "hit_rate_net": float((rd_n > 0).mean()),
        }
    rep["by_direction"] = by_dir

    # Overnight (entry -> 08:59) vs intraday (08:59 -> exit) split (Amendment 2.3)
    with_split = [p for p in sub if p.overnight_bp is not None and p.intraday_bp is not None]
    ov_arr = np.array([p.overnight_bp for p in with_split], dtype=np.float64)
    in_arr = np.array([p.intraday_bp for p in with_split], dtype=np.float64)
    tot_arr = np.array([p.gross_bp for p in with_split], dtype=np.float64)
    rep["overnight_intraday_split"] = {
        "n_pairs": len(with_split),
        "n_missing_0859": len(sub) - len(with_split),
        "n_0859_fallbacks": sum(1 for p in with_split if p.split_0859_fallback),
        "overnight_mean_gross_bp": float(ov_arr.mean()) if len(ov_arr) else math.nan,
        "overnight_sd_bp": float(np.std(ov_arr, ddof=1)) if len(ov_arr) > 1 else math.nan,
        "overnight_nw_t": nw_t(ov_arr),
        "intraday_mean_gross_bp": float(in_arr.mean()) if len(in_arr) else math.nan,
        "intraday_sd_bp": float(np.std(in_arr, ddof=1)) if len(in_arr) > 1 else math.nan,
        "intraday_nw_t": nw_t(in_arr),
        "total_mean_gross_bp": float(tot_arr.mean()) if len(tot_arr) else math.nan,
        "compounding_residual_bp": float((tot_arr - (ov_arr + in_arr)).mean())
        if len(tot_arr)
        else math.nan,
    }
    return rep


# ----------------------------------------------------------------------------------- benchmarks
def compute_benchmark_b(
    mkt: MarketData,
    op_days_by_window: Mapping[str, Sequence[dt.date]],
    pairs: Sequence[PricedPair],
    all_coupon_dates: set[dt.date],
) -> dict[str, dict[str, object]]:
    """Benchmark (b): same (F, G, direction, exit_time) on matched non-operation days."""
    out: dict[str, dict[str, object]] = {}
    for window, op_days in op_days_by_window.items():
        sub = [p for p in pairs if p.window == window]
        matched_dates: list[dt.date] = []
        b_gross_list: list[float] = []
        b_net_list: list[float] = []
        b_stress_list: list[float] = []
        diff_list: list[float] = []
        n_matched_days_per_pair: list[int] = []
        n_unmatched = 0

        for p in sub:
            m_g: list[float] = []
            m_n: list[float] = []
            m_s: list[float] = []
            for off in MATCH_OFFSETS:
                m_day = p.op_date + dt.timedelta(days=off)
                if m_day in all_coupon_dates:
                    continue
                if (p.f_root, m_day) not in mkt.rolls or (p.g_root, m_day) not in mkt.rolls:
                    continue
                res = price_single_pair_window(
                    mkt, m_day, p.f_root, p.g_root, p.direction, p.exit_hm
                )
                if res is None:
                    continue
                rf, rg, c_desk, c_st, _, _, _, _ = res
                gross_m = float(p.direction) * (rf - rg)
                m_g.append(gross_m)
                m_n.append(gross_m - c_desk)
                m_s.append(gross_m - c_st)
            if not m_g:
                n_unmatched += 1
                continue
            bg = float(np.mean(m_g))
            bn = float(np.mean(m_n))
            bs = float(np.mean(m_s))
            matched_dates.append(p.op_date)
            b_gross_list.append(bg)
            b_net_list.append(bn)
            b_stress_list.append(bs)
            diff_list.append(p.net_bp - bn)
            n_matched_days_per_pair.append(len(m_g))

        bg_arr = np.array(b_gross_list, dtype=np.float64)
        bn_arr = np.array(b_net_list, dtype=np.float64)
        bs_arr = np.array(b_stress_list, dtype=np.float64)
        df_arr = np.array(diff_list, dtype=np.float64)

        b_rep = summarize_daily_and_pairs(
            op_days, matched_dates, bg_arr, bn_arr, bs_arr, window_years(window)
        )
        # Daily H1 minus (b) on all eligible operation days (0 if no matched pair) and on matched days
        day_idx = {d: i for i, d in enumerate(op_days)}
        daily_diff = np.zeros(len(op_days), dtype=np.float64)
        daily_has = np.zeros(len(op_days), dtype=bool)
        for d, val in zip(matched_dates, df_arr, strict=True):
            daily_diff[day_idx[d]] += val
            daily_has[day_idx[d]] = True

        out[window] = {
            "benchmark_b": b_rep,
            "matched_pairs": len(matched_dates),
            "unmatched_pairs": n_unmatched,
            "mean_matched_dates_per_pair": float(np.mean(n_matched_days_per_pair))
            if n_matched_days_per_pair
            else 0.0,
            "h1_minus_b_mean_bp_per_pair": float(df_arr.mean()) if len(df_arr) else math.nan,
            "h1_minus_b_nw_t_pair": nw_t(df_arr),
            "h1_minus_b_mean_bp_per_day_all_op_days": float(daily_diff.mean()),
            "h1_minus_b_nw_t_daily_all_op_days": nw_t(daily_diff),
            "h1_minus_b_mean_bp_per_day_matched_days": float(daily_diff[daily_has].mean())
            if daily_has.any()
            else math.nan,
            "h1_minus_b_nw_t_daily_matched_days": nw_t(daily_diff[daily_has]),
            "matched_op_days": int(daily_has.sum()),
        }
    return out


# ----------------------------------------------------------------------------------- diagnostics
def compute_other_sector_control(
    mkt: MarketData,
    op_days_by_window: Mapping[str, Sequence[dt.date]],
    day_purchase_info: Mapping[dt.date, tuple[int, int, set[str]]],
) -> dict[str, dict[str, dict[str, object]]]:
    """Amendment 3.2: same canonical (F, G) pair on days the Fed bought a DIFFERENT sector."""
    out: dict[str, dict[str, dict[str, object]]] = {}
    for window, op_days in op_days_by_window.items():
        per_f: dict[str, dict[str, object]] = {}
        for f_root in ROOTS:
            gross_vals: list[float] = []
            net_vals: list[float] = []
            stress_vals: list[float] = []
            hedges_used: dict[str, int] = {}
            for d in op_days:
                if f_root == "TN" and d < TN_LAUNCH:
                    continue
                info = day_purchase_info.get(d)
                if info is None:
                    continue
                exit_hm, _, covered = info
                if not covered:
                    continue
                g_root = canonical_hedge(f_root, d)
                # Control: Fed bought a different sector; neither F nor G was covered on day d
                if f_root in covered or g_root in covered:
                    continue
                res = price_single_pair_window(mkt, d, f_root, g_root, 1, exit_hm)
                if res is None:
                    continue
                rf, rg, c_desk, c_st, _, _, _, _ = res
                g_bp = rf - rg
                gross_vals.append(g_bp)
                net_vals.append(g_bp - c_desk)
                stress_vals.append(g_bp - c_st)
                hedges_used[g_root] = hedges_used.get(g_root, 0) + 1
            if not gross_vals:
                continue
            ga = np.array(gross_vals, dtype=np.float64)
            na = np.array(net_vals, dtype=np.float64)
            sa = np.array(stress_vals, dtype=np.float64)
            per_f[f_root] = {
                "control_days": len(gross_vals),
                "hedges": hedges_used,
                "mean_gross_bp": float(ga.mean()),
                "mean_net_bp": float(na.mean()),
                "mean_stress_bp": float(sa.mean()),
                "nw_t_gross": nw_t(ga),
                "nw_t_net": nw_t(na),
                "hit_rate_net": float((na > 0).mean()),
            }
        out[window] = per_f
    return out


def compute_cumulative_path_summary(
    pairs: Sequence[PricedPair],
) -> dict[str, dict[str, dict[str, dict[str, float | int]]]]:
    """Amendment 3.3: mean cumulative gross pair path from entry to next session 15:00."""
    keys = [
        "entry_prev_1500",
        "d_0845",
        "d_0859",
        *[("close" if off == 0 else f"close_{off:+d}m") for off in PATH_OFFSETS_MIN],
        "day_d_1500",
        "next_session_1500",
    ]
    out: dict[str, dict[str, dict[str, dict[str, float | int]]]] = {}
    for window in WINDOWS:
        w_pairs = [p for p in pairs if p.window == window]
        groups: dict[str, list[PricedPair]] = {
            "all_pairs": w_pairs,
            "UB_only": [p for p in w_pairs if p.f_root == "UB"],
            "non_UB": [p for p in w_pairs if p.f_root != "UB"],
        }
        for root in ROOTS:
            sub = [p for p in w_pairs if p.f_root == root]
            if sub:
                groups[f"future_{root}"] = sub

        w_out: dict[str, dict[str, dict[str, float | int]]] = {}
        for gname, plist in groups.items():
            g_out: dict[str, dict[str, float | int]] = {}
            for k in keys:
                vals = np.array(
                    [v for p in plist if (v := p.path_gross_bp.get(k)) is not None],
                    dtype=np.float64,
                )
                n = len(vals)
                mean_v = float(vals.mean()) if n else math.nan
                se_v = float(np.std(vals, ddof=1) / math.sqrt(n)) if n > 1 else math.nan
                g_out[k] = {"n": n, "mean_gross_bp": mean_v, "se_bp": se_v}
            w_out[gname] = g_out
        out[window] = w_out
    return out


def compute_sup1_correlation(pairs: Sequence[PricedPair]) -> dict[str, object]:
    """Section 3 diagnostic: monthly correlation of H1 position with SUP-1's monthly signal."""
    sup_path = REPO_ROOT / "research" / "signals" / "SUP-1" / "claude" / "results.json"
    if not sup_path.is_file():
        return {"available": False, "reason": "SUP-1 claude results.json not found"}
    sup_data = json.loads(sup_path.read_text())
    h1_months = sup_data.get("h1_months", [])
    if not h1_months:
        return {"available": False, "reason": "h1_months absent from SUP-1 results.json"}

    # Aggregate OPS-1 pairs by calendar month YYYY-MM
    by_ym: dict[str, list[PricedPair]] = {}
    for p in pairs:
        ym = f"{p.op_date.year:04d}-{p.op_date.month:02d}"
        by_ym.setdefault(ym, []).append(p)

    res: dict[str, object] = {
        "available": True,
        "source": "research/signals/SUP-1/claude/results.json",
    }
    for window in WINDOWS:
        d0, d1 = WINDOWS[window]
        rows_all: list[tuple[float, float, float, float, float]] = []
        rows_active: list[tuple[float, float, float, float, float]] = []
        for m in h1_months:
            dec_d = dt.date.fromisoformat(str(m["decision"]))
            if not (d0 <= dec_d <= d1):
                continue
            ym = str(m["decision"])[:7]
            sup_w = float(m["held_w"])
            sup_z = float(m["z"])
            plist = by_ym.get(ym, [])
            # Curve-flattening exposure of OPS-1: +1 when long longer-maturity future vs shorter
            slope_sum = sum(
                float(p.direction)
                * (1.0 if MIN_TERM_MONTHS[p.f_root] > MIN_TERM_MONTHS[p.g_root] else -1.0)
                for p in plist
            )
            dir_sum = sum(float(p.direction) for p in plist)
            net_sum = sum(p.net_bp for p in plist)
            rec = (sup_w, sup_z, slope_sum, dir_sum, net_sum)
            rows_all.append(rec)
            if plist:
                rows_active.append(rec)

        def corr_pair(
            rows: list[tuple[float, float, float, float, float]], i: int, j: int
        ) -> float:
            if len(rows) < 3:
                return math.nan
            a = np.array([r[i] for r in rows], dtype=np.float64)
            b = np.array([r[j] for r in rows], dtype=np.float64)
            if float(np.std(a)) == 0.0 or float(np.std(b)) == 0.0:
                return math.nan
            return float(np.corrcoef(a, b)[0, 1])

        res[window] = {
            "n_months_all": len(rows_all),
            "n_months_active_ops": len(rows_active),
            "corr_sup1_held_w_vs_ops1_slope_pos_all_months": corr_pair(rows_all, 0, 2),
            "corr_sup1_held_w_vs_ops1_dir_pos_all_months": corr_pair(rows_all, 0, 3),
            "corr_sup1_z_vs_ops1_slope_pos_all_months": corr_pair(rows_all, 1, 2),
            "corr_sup1_held_w_vs_ops1_net_pnl_all_months": corr_pair(rows_all, 0, 4),
            "corr_sup1_held_w_vs_ops1_slope_pos_active_months": corr_pair(rows_active, 0, 2),
            "corr_sup1_held_w_vs_ops1_dir_pos_active_months": corr_pair(rows_active, 0, 3),
        }
    return res


# ----------------------------------------------------------------------------------- secondaries
def evaluate_secondary_family(
    mkt: MarketData,
    dev_op_days: Sequence[dt.date],
    dev_pairs: Sequence[PricedPair],
    ambs_df: pd.DataFrame,
) -> tuple[dict[str, dict[str, object]], list[float]]:
    """Evaluate the six pre-registered secondary tests on development with Holm one-sided p."""
    dev_years = window_years("development")
    p_dates = [p.op_date for p in dev_pairs]
    p_dirs = np.array([p.direction for p in dev_pairs], dtype=np.int64)

    # S1: Outright purchased future (no hedge leg)
    s1 = summarize_daily_and_pairs(
        dev_op_days,
        p_dates,
        np.array([p.outright_gross_bp for p in dev_pairs], dtype=np.float64),
        np.array([p.outright_net_bp for p in dev_pairs], dtype=np.float64),
        np.array([p.outright_net_stress_bp for p in dev_pairs], dtype=np.float64),
        dev_years,
        p_dirs,
    )

    # S2: Entry at close of 08:44 bar of day d (fallback 08:30..08:44)
    s2_pairs = [p for p in dev_pairs if p.s2_net_bp is not None]
    s2 = summarize_daily_and_pairs(
        dev_op_days,
        [p.op_date for p in s2_pairs],
        np.array([p.s2_gross_bp for p in s2_pairs], dtype=np.float64),
        np.array([p.s2_net_bp for p in s2_pairs], dtype=np.float64),
        np.array([p.s2_net_stress_bp for p in s2_pairs], dtype=np.float64),
        dev_years,
        np.array([p.direction for p in s2_pairs], dtype=np.int64),
    )
    s2["n_fallbacks_0844"] = sum(1 for p in s2_pairs if p.s2_fallback)
    s2["n_dropped_missing_0844"] = len(dev_pairs) - len(s2_pairs)

    # S3: Post-operation reversed (exit to 15:00 of day d)
    s3_pairs = [p for p in dev_pairs if p.s3_net_bp is not None]
    s3_skips = [
        {"date": p.op_date.isoformat(), "f_root": p.f_root, "reason": p.s3_skip_reason}
        for p in dev_pairs
        if p.s3_net_bp is None
    ]
    s3 = summarize_daily_and_pairs(
        dev_op_days,
        [p.op_date for p in s3_pairs],
        np.array([p.s3_gross_bp for p in s3_pairs], dtype=np.float64),
        np.array([p.s3_net_bp for p in s3_pairs], dtype=np.float64),
        np.array([p.s3_net_stress_bp for p in s3_pairs], dtype=np.float64),
        dev_years,
        np.array([p.direction for p in s3_pairs], dtype=np.int64),
    )
    s3["skipped_pairs"] = s3_skips

    # S4: Size by par accepted / median of strictly earlier ops covering same F (>= 10), clip [0.25, 2]
    # Labelled diagnostic per Amendment 1; still counted in Holm
    history_by_f: dict[str, list[tuple[dt.date, float]]] = {r: [] for r in ROOTS}
    s4_dates: list[dt.date] = []
    s4_gross: list[float] = []
    s4_net: list[float] = []
    s4_stress: list[float] = []
    s4_weights: list[float] = []
    s4_dirs: list[int] = []
    s4_burnin = 0
    for p in sorted(dev_pairs, key=lambda x: (x.op_date, x.f_root)):
        prior = [amt for d0, amt in history_by_f[p.f_root] if d0 < p.op_date]
        if len(prior) >= 10:
            med = float(np.median(prior))
            w = min(max(p.par_accepted_usd / med, 0.25), 2.0)
            s4_dates.append(p.op_date)
            s4_gross.append(w * p.gross_bp)
            s4_net.append(w * p.net_bp)  # 4|w| orders at USD 3k DV01 per order
            s4_stress.append(w * p.net_stress_bp)
            s4_weights.append(w)
            s4_dirs.append(p.direction)
        else:
            s4_burnin += 1
        history_by_f[p.f_root].append((p.op_date, p.par_accepted_usd))

    s4 = summarize_daily_and_pairs(
        dev_op_days,
        s4_dates,
        np.array(s4_gross, dtype=np.float64),
        np.array(s4_net, dtype=np.float64),
        np.array(s4_stress, dtype=np.float64),
        dev_years,
        np.array(s4_dirs, dtype=np.int64),
    )
    s4["diagnostic_only_note"] = (
        "Amendment 1: par accepted is published after close, so S4 is a diagnostic of size, "
        "not a tradable entry rule; counted in Holm."
    )
    s4["burnin_pairs_dropped"] = s4_burnin
    s4["mean_weight"] = float(np.mean(s4_weights)) if s4_weights else math.nan

    # S5: Agency MBS TBA purchases >= 100M (2013-12..2018-12), long ZN short ZF
    s5 = evaluate_ambs_s5(mkt, ambs_df)

    # S6: Purchases only (sales dropped)
    s6_pairs = [p for p in dev_pairs if p.direction == 1]
    purch_days = sorted({p.op_date for p in s6_pairs})
    # Also include eligible purchase days with 0 mapped pairs!
    # Wait: pass all eligible purchase op days from caller via dev_op_days minus sale-only days.
    s6 = summarize_daily_and_pairs(
        purch_days,
        [p.op_date for p in s6_pairs],
        np.array([p.gross_bp for p in s6_pairs], dtype=np.float64),
        np.array([p.net_bp for p in s6_pairs], dtype=np.float64),
        np.array([p.net_stress_bp for p in s6_pairs], dtype=np.float64),
        dev_years,
        np.array([p.direction for p in s6_pairs], dtype=np.int64),
    )
    s6["note"] = (
        "Daily series over purchase-pair days (see s6_all_purch_op_days for zero-pair days)"
    )

    # Recompute S6 also on all 764 dev op days for reference; primary S6 uses all eligible purchase op days
    sec_map: dict[str, dict[str, object]] = {
        "S1_outright": s1,
        "S2_entry0845": s2,
        "S3_post_op": s3,
        "S4_size": s4,
        "S5_mbs": s5,
        "S6_purchases_only": s6,
    }
    return sec_map, []


def evaluate_ambs_s5(mkt: MarketData, ambs_df: pd.DataFrame) -> dict[str, object]:
    """Secondary 5: Agency MBS TBA purchases >= 100M in development (2013-12..2018-12), ZN vs ZF."""
    df = ambs_df.copy()
    df["par_usd"] = pd.to_numeric(df["totalAmtAcceptedPar"], errors="raise")
    df["op_date"] = df["operationDate"].map(dt.date.fromisoformat)
    d_end = WINDOWS["development"][1]
    elig = df[
        (df["operationType"] == "Outright TBA Purchase")
        & (df["par_usd"] >= MIN_PAR_USD)
        & (df["op_date"] >= AMBS_DEV_START)
        & (df["op_date"] <= d_end)
    ].copy()
    elig["close_hm"] = elig["closeTime"].map(parse_hm)

    op_days = sorted(elig["op_date"].unique().tolist())
    traded_dates: list[dt.date] = []
    gross_list: list[float] = []
    net_list: list[float] = []
    stress_list: list[float] = []
    dropped: list[dict[str, str]] = []

    for d, grp in elig.groupby("op_date", sort=True):
        exit_hm = int(grp["close_hm"].max())
        res = price_single_pair_window(mkt, d, "ZN", "ZF", 1, exit_hm)
        if res is None:
            dropped.append({"date": d.isoformat(), "reason": "missing_session_or_bar"})
            continue
        rf, rg, c_desk, c_st, _, _, _, _ = res
        g_bp = rf - rg
        traded_dates.append(d)
        gross_list.append(g_bp)
        net_list.append(g_bp - c_desk)
        stress_list.append(g_bp - c_st)

    span_years = ((d_end - AMBS_DEV_START).days + 1) / 365.25
    rep = summarize_daily_and_pairs(
        op_days,
        traded_dates,
        np.array(gross_list, dtype=np.float64),
        np.array(net_list, dtype=np.float64),
        np.array(stress_list, dtype=np.float64),
        span_years,
    )
    rep["eligible_tba_ops"] = len(elig)
    rep["dropped_days"] = dropped
    return rep


# ----------------------------------------------------------------------------------- causality
def run_causality_checks(
    mkt: MarketData,
    tsy_df: pd.DataFrame,
    candidates: Sequence[CandidatePair],
    baseline_pairs: Sequence[PricedPair],
) -> dict[str, object]:
    """Verify (1) post-exit price corruption leaves H1 unchanged, (2) amount corruption leaves H1 unchanged."""
    # Check 1: Corrupt every bar strictly AFTER each pair's exit timestamp on every traded day
    # Build per-(root, day, cid) max exit_ts_ns across all pairs trading that contract on that day
    rng = np.random.default_rng(SEED)
    max_exit_ts: dict[tuple[str, dt.date, int], int] = {}
    for p in baseline_pairs:
        for r, cid in ((p.f_root, p.f_id), (p.g_root, p.g_id)):
            key = (r, p.op_date, cid)
            max_exit_ts[key] = max(max_exit_ts.get(key, 0), p.exit_ts_ns)

    corrupted_day_bars: dict[str, dict[tuple[dt.date, int], DayBars]] = {
        r: dict(dmap) for r, dmap in mkt.day_bars.items()
    }
    n_bars_corrupted = 0
    for (r, day, cid), cutoff_ns in max_exit_ts.items():
        db = mkt.day_bars[r].get((day, cid))
        if db is None:
            continue
        after = db.ts_ns > cutoff_ns
        if after.any():
            new_close = db.close.copy()
            new_close[after] = rng.uniform(1.0, 500.0, size=int(after.sum()))
            corrupted_day_bars[r][(day, cid)] = DayBars(
                ny_hm=db.ny_hm, close=new_close, ts_ns=db.ts_ns
            )
            n_bars_corrupted += int(after.sum())

    # Also corrupt 15:00 marks on dates strictly after each traded pair's op_date?
    # Wait: later pairs use those 15:00 marks as entry! So to test post-exit corruption globally
    # without breaking later trades' entries, we ALSO test sequential date cutoffs (2012-06-30,
    # 2014-06-30, 2020-06-30, 2021-06-30) corrupting ALL bars and marks strictly after each cutoff.
    corrupted_mkt_same_day = MarketData(
        rolls=mkt.rolls,
        marked_sessions=mkt.marked_sessions,
        marks_1500=mkt.marks_1500,
        day_bars=corrupted_day_bars,
        ticks=mkt.ticks,
        desk_rt_bp=mkt.desk_rt_bp,
        hygiene=mkt.hygiene,
    )
    re_same_day, _ = price_h1_candidates(corrupted_mkt_same_day, candidates)
    same_day_ok = len(re_same_day) == len(baseline_pairs) and all(
        a.op_date == b.op_date
        and a.f_root == b.f_root
        and a.g_root == b.g_root
        and a.direction == b.direction
        and a.f_id == b.f_id
        and a.g_id == b.g_id
        and math.isclose(a.gross_bp, b.gross_bp, rel_tol=0.0, abs_tol=1e-12)
        and math.isclose(a.net_bp, b.net_bp, rel_tol=0.0, abs_tol=1e-12)
        for a, b in zip(baseline_pairs, re_same_day, strict=True)
    )
    if not same_day_ok:
        msg = "causality check failed: post-exit intraday bar corruption altered H1"
        raise AssertionError(msg)

    # Sequential cutoff check: corrupt ALL marks and bars on dates > cutoff
    cutoffs = (
        dt.date(2012, 6, 30),
        dt.date(2014, 6, 30),
        dt.date(2020, 6, 30),
        dt.date(2021, 6, 30),
    )
    cutoff_ok = True
    cutoff_checked_pairs = 0
    for cut in cutoffs:
        c_marks: dict[str, dict[tuple[dt.date, int], BarMark]] = {}
        c_bars: dict[str, dict[tuple[dt.date, int], DayBars]] = {}
        for r in ROOTS:
            c_marks[r] = {
                (d, cid): (BarMark(price=999.0, ny_hm=m.ny_hm, ts_utc=m.ts_utc) if d > cut else m)
                for (d, cid), m in mkt.marks_1500[r].items()
            }
            c_bars[r] = {
                (d, cid): (
                    DayBars(ny_hm=db.ny_hm, close=np.full_like(db.close, 999.0), ts_ns=db.ts_ns)
                    if d > cut
                    else db
                )
                for (d, cid), db in mkt.day_bars[r].items()
            }
        cmkt = MarketData(
            rolls=mkt.rolls,
            marked_sessions=mkt.marked_sessions,
            marks_1500=c_marks,
            day_bars=c_bars,
            ticks=mkt.ticks,
            desk_rt_bp=mkt.desk_rt_bp,
            hygiene=mkt.hygiene,
        )
        sub_cands = [c for c in candidates if c.op_date <= cut]
        sub_base = [p for p in baseline_pairs if p.op_date <= cut]
        re_cut, _ = price_h1_candidates(cmkt, sub_cands)
        cutoff_checked_pairs += len(sub_base)
        if len(re_cut) != len(sub_base) or not all(
            math.isclose(a.net_bp, b.net_bp, rel_tol=0.0, abs_tol=1e-12)
            and a.direction == b.direction
            for a, b in zip(sub_base, re_cut, strict=True)
        ):
            cutoff_ok = False
    if not cutoff_ok:
        msg = "causality check failed: future-date corruption altered earlier H1 trades"
        raise AssertionError(msg)

    # Check 2: Corrupt totalParAmtAccepted on every eligible (>= 100M) operation
    corrupted_tsy = tsy_df.copy()
    par_num = pd.to_numeric(corrupted_tsy["totalParAmtAccepted"], errors="raise")
    elig_mask = par_num >= MIN_PAR_USD
    factors = rng.uniform(1.1, 5.0, size=int(elig_mask.sum()))
    new_par = par_num.to_numpy(dtype=np.float64).copy()
    new_par[elig_mask.to_numpy()] *= factors
    corrupted_tsy["totalParAmtAccepted"] = [f"{v:.0f}" for v in new_par]

    _, corr_cands, _, _, _ = map_treasury_operations(corrupted_tsy, mkt.rolls)
    re_amt, _ = price_h1_candidates(mkt, corr_cands)
    amt_h1_unchanged = len(re_amt) == len(baseline_pairs) and all(
        a.op_date == b.op_date
        and a.f_root == b.f_root
        and a.g_root == b.g_root
        and a.direction == b.direction
        and math.isclose(a.net_bp, b.net_bp, rel_tol=0.0, abs_tol=1e-12)
        for a, b in zip(baseline_pairs, re_amt, strict=True)
    )
    if not amt_h1_unchanged:
        msg = "causality check failed: par-accepted corruption altered H1"
        raise AssertionError(msg)

    # Verify S4 DOES change when par accepted is corrupted
    dev_base = [p for p in baseline_pairs if p.window == "development"]
    dev_corr = [p for p in re_amt if p.window == "development"]
    s4_differs = any(
        not math.isclose(a.par_accepted_usd, b.par_accepted_usd)
        for a, b in zip(dev_base, dev_corr, strict=True)
    )

    # Check 3: Single-contract roll integrity on every priced leg
    roll_clean = all(
        (p.prev_session, p.f_id) in mkt.marks_1500[p.f_root]
        and (p.prev_session, p.g_id) in mkt.marks_1500[p.g_root]
        and p.f_id == mkt.rolls[(p.f_root, p.op_date)].front_id
        and p.g_id == mkt.rolls[(p.g_root, p.op_date)].front_id
        for p in baseline_pairs
    )
    if not roll_clean:
        msg = "roll integrity violation detected"
        raise AssertionError(msg)

    return {
        "post_exit_intraday_corruption_bars": n_bars_corrupted,
        "post_exit_intraday_h1_unchanged": same_day_ok,
        "future_date_cutoffs": [c.isoformat() for c in cutoffs],
        "future_date_pairs_checked": cutoff_checked_pairs,
        "future_date_h1_unchanged": cutoff_ok,
        "amount_accepted_corrupted_ops": int(elig_mask.sum()),
        "amount_accepted_h1_unchanged": amt_h1_unchanged,
        "amount_accepted_s4_sensitive": s4_differs,
        "single_contract_no_roll_crossing_all_pairs": roll_clean,
        "passed": same_day_ok and cutoff_ok and amt_h1_unchanged and s4_differs and roll_clean,
    }


# ----------------------------------------------------------------------------------- trials log
def build_trials_records(
    code_sha: str,
    h1_res: Mapping[str, Mapping[str, object]],
    bench_b: Mapping[str, Mapping[str, object]],
    secondaries: Mapping[str, Mapping[str, object]],
) -> list[dict[str, object]]:
    """Build structured JSONL trial records for every evaluated candidate and window."""
    records: list[dict[str, object]] = []

    def add_variant(
        cid: str, sample: str, stats_dict: Mapping[str, object], note: str = ""
    ) -> None:
        n_pairs = int(stats_dict["pairs"])  # type: ignore[arg-type]
        n_days = int(stats_dict["op_days"])  # type: ignore[arg-type]
        for metric, key, unit, n_obs in (
            ("net_bp_per_pair", "mean_net_bp_per_pair", "bp", n_pairs),
            ("net_bp_per_day", "mean_net_bp_per_day", "bp", n_days),
            ("nw_t", "nw_t_daily_net", "t", n_days),
        ):
            val = float(stats_dict[key])  # type: ignore[arg-type]
            records.append(
                {
                    "candidate_id": cid,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": None if not math.isfinite(val) else round(val, 6),
                    "unit": unit,
                    "n_obs": n_obs,
                    "cost_id": COST_ID,
                    "code": code_sha,
                    "status": "ok" if math.isfinite(val) else "failed",
                    "note": note,
                }
            )

    for sample in ("development", "validation"):
        add_variant("OPS-1/H1/base", sample, h1_res[sample], "H1 primary DV01-neutral pair")
        add_variant(
            "OPS-1/B/matched-days",
            sample,
            bench_b[sample]["benchmark_b"],  # type: ignore[arg-type]
            "Benchmark (b) matched non-operation days {d-14,d-7,d+7,d+14}",
        )

    sec_ids = (
        ("S1_outright", "OPS-1/S1/outright", "Outright purchased future, no hedge"),
        ("S2_entry0845", "OPS-1/S2/entry0845", "08:44 NY entry (no overnight)"),
        ("S3_post_op", "OPS-1/S3/post-op", "Post-operation reversed to 15:00"),
        ("S4_size", "OPS-1/S4/size", "Diagnostic only (Amendment 1): size by par accepted"),
        ("S5_mbs", "OPS-1/S5/mbs", "Agency MBS TBA purchases >=100M, long ZN short ZF"),
        ("S6_purchases_only", "OPS-1/S6/purchases-only", "Purchases only (sales dropped)"),
    )
    for key, cid, note in sec_ids:
        add_variant(cid, "development", secondaries[key], note)

    return records


def json_clean(obj: object) -> object:
    """Recursively convert NaN/Inf floats to None for strict RFC-8259 JSON."""
    match obj:
        case dict():
            return {str(k): json_clean(v) for k, v in obj.items()}
        case list() | tuple():
            return [json_clean(v) for v in obj]
        case float():
            return None if not math.isfinite(obj) else obj
        case np.floating():
            v = float(obj)
            return None if not math.isfinite(v) else v
        case np.integer():
            return int(obj)
        case _:
            return obj


# ----------------------------------------------------------------------------------- main
def main() -> int:
    """Run the complete OPS-1 round-1 study and write results.json and trials.jsonl."""
    code_sha = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    tsy_df = ops1.fed_tsy_ops()
    ambs_df = ops1.fed_ambs_ops()
    rolls = load_rolls()

    op_days_by_window, candidates, op_audit, day_purchase_info, all_coupon_dates = (
        map_treasury_operations(tsy_df, rolls)
    )

    # Collect all dates needing intraday bars (op dates, benchmark offsets, AMBS dev dates)
    needed_dates: set[dt.date] = set()
    for ds in op_days_by_window.values():
        for d in ds:
            needed_dates.add(d)
            for off in MATCH_OFFSETS:
                needed_dates.add(d + dt.timedelta(days=off))
    ambs_dates = pd.to_datetime(ambs_df["operationDate"]).dt.date
    needed_dates.update(d for d in ambs_dates if AMBS_DEV_START <= d <= WINDOWS["development"][1])

    mkt = load_market_data(needed_dates)

    # Price H1 candidates
    priced, dropped_bar_pairs = price_h1_candidates(mkt, candidates)
    if len(priced) + len(dropped_bar_pairs) != len(candidates):
        msg = "candidate pair accounting mismatch"
        raise AssertionError(msg)

    # Headline H1 per window
    h1_res = {w: summarize_h1_window(w, op_days_by_window[w], priced) for w in WINDOWS}

    # Benchmark (b)
    bench_b = compute_benchmark_b(mkt, op_days_by_window, priced, all_coupon_dates)

    # Additional diagnostics: Amendment 2.4 & section 3
    # 1. Validation without 2020-03-12..2020-04-30
    c0, c1 = COVID_STRESS_SPAN
    val_days_no_covid = [d for d in op_days_by_window["validation"] if not (c0 <= d <= c1)]
    val_pairs_no_covid = [
        p for p in priced if p.window == "validation" and not (c0 <= p.op_date <= c1)
    ]
    val_no_covid = summarize_h1_window("validation", val_days_no_covid, val_pairs_no_covid)

    # 2. H1 without the 18 front-switch pairs (rolled_on_day == True)
    front_switch_18 = [p for p in priced if p.rolled_on_day]
    h1_no_front_switch_18 = {
        w: summarize_h1_window(
            w, op_days_by_window[w], [p for p in priced if p.window == w and not p.rolled_on_day]
        )
        for w in WINDOWS
    }
    # 2b. Stricter check: H1 without all pairs where entry contract was second on prev_session
    entry_second_pairs = [p for p in priced if p.entry_was_second]
    h1_no_entry_second = {
        w: summarize_h1_window(
            w,
            op_days_by_window[w],
            [p for p in priced if p.window == w and not p.entry_was_second],
        )
        for w in WINDOWS
    }

    # 3. Amendment 3.2: other-sector control
    other_sector_control = compute_other_sector_control(mkt, op_days_by_window, day_purchase_info)

    # 4. Amendment 3.3: cumulative pair path
    cumulative_path = compute_cumulative_path_summary(priced)

    # 5. SUP-1 monthly correlation
    sup1_corr = compute_sup1_correlation(priced)

    # Secondary family (development only, 6 tests + Holm one-sided)
    dev_pairs = [p for p in priced if p.window == "development"]
    secondaries, _ = evaluate_secondary_family(
        mkt, op_days_by_window["development"], dev_pairs, ambs_df
    )

    # Fix S6 daily series to include all eligible purchase operation days (even 0-pair purchase days)
    tsy_copy = tsy_df.copy()
    tsy_copy["par_usd"] = pd.to_numeric(tsy_copy["totalParAmtAccepted"], errors="raise")
    tsy_copy["op_date"] = tsy_copy["operationDate"].map(dt.date.fromisoformat)
    dev_d0, dev_d1 = WINDOWS["development"]
    dev_purch_op_days = sorted(
        tsy_copy.loc[
            (tsy_copy["operationType"] == "Outright Coupon Purchase")
            & (tsy_copy["par_usd"] >= MIN_PAR_USD)
            & (tsy_copy["op_date"] >= dev_d0)
            & (tsy_copy["op_date"] <= dev_d1),
            "op_date",
        ]
        .unique()
        .tolist()
    )
    s6_pairs = [p for p in dev_pairs if p.direction == 1]
    secondaries["S6_purchases_only"] = summarize_daily_and_pairs(
        dev_purch_op_days,
        [p.op_date for p in s6_pairs],
        np.array([p.gross_bp for p in s6_pairs], dtype=np.float64),
        np.array([p.net_bp for p in s6_pairs], dtype=np.float64),
        np.array([p.net_stress_bp for p in s6_pairs], dtype=np.float64),
        window_years("development"),
        np.array([p.direction for p in s6_pairs], dtype=np.int64),
    )

    sec_keys = (
        "S1_outright",
        "S2_entry0845",
        "S3_post_op",
        "S4_size",
        "S5_mbs",
        "S6_purchases_only",
    )
    sec_ts = [float(secondaries[k]["nw_t_daily_net"]) for k in sec_keys]  # type: ignore[arg-type]
    raw_ps, holm_ps = holm_one_sided(sec_ts)
    for k, rp, hp in zip(sec_keys, raw_ps, holm_ps, strict=True):
        secondaries[k]["p_one_sided_raw"] = rp
        secondaries[k]["p_one_sided_holm"] = hp

    # Deflated Sharpe across all 7 evaluated variants (H1 + S1..S6) in development
    dev_op_days = op_days_by_window["development"]
    day_idx = {d: i for i, d in enumerate(dev_op_days)}
    h1_dev_daily = np.zeros(len(dev_op_days), dtype=np.float64)
    for p in dev_pairs:
        h1_dev_daily[day_idx[p.op_date]] += p.net_bp
    trial_daily_srs = [
        float(h1_res["development"]["sharpe_daily_net"]),  # type: ignore[arg-type]
        *[float(secondaries[k]["sharpe_daily_net"]) for k in sec_keys],  # type: ignore[arg-type]
    ]
    dsr_dev = deflated_sharpe(h1_dev_daily, trial_daily_srs)

    # Kill criteria (section 7)
    dev_mean_pair = float(h1_res["development"]["mean_net_bp_per_pair"])  # type: ignore[arg-type]
    dev_nw_t = float(h1_res["development"]["nw_t_daily_net"])  # type: ignore[arg-type]
    val_mean_pair = float(h1_res["validation"]["mean_net_bp_per_pair"])  # type: ignore[arg-type]
    dev_diff_b = float(bench_b["development"]["h1_minus_b_mean_bp_per_pair"])  # type: ignore[arg-type]

    kc1_pass = dev_mean_pair > 0.0 and dev_nw_t >= 1.5
    kc2_pass = val_mean_pair > 0.0
    kc3_exceeds_b = dev_diff_b > 0.0
    if not kc1_pass or not kc2_pass:
        overall_verdict = "reject"
    elif not kc3_exceeds_b:
        overall_verdict = "watch"
    else:
        overall_verdict = "pass_to_holdout"

    kill_criteria = {
        "1_development": {
            "rule": "mean net per pair > 0 AND daily NW t >= 1.5",
            "mean_net_bp_per_pair": dev_mean_pair,
            "nw_t_daily_net": dev_nw_t,
            "passed": kc1_pass,
        },
        "2_validation": {
            "rule": "mean net per pair > 0",
            "mean_net_bp_per_pair": val_mean_pair,
            "nw_t_daily_net": float(h1_res["validation"]["nw_t_daily_net"]),  # type: ignore[arg-type]
            "passed": kc2_pass,
        },
        "3_benchmark_b": {
            "rule": "H1 exceeds benchmark (b) in development (otherwise capped at watch)",
            "h1_minus_b_bp_per_pair_dev": dev_diff_b,
            "h1_minus_b_nw_t_daily_dev": float(
                bench_b["development"]["h1_minus_b_nw_t_daily_all_op_days"]  # type: ignore[arg-type]
            ),
            "exceeds_benchmark_b": kc3_exceeds_b,
        },
        "4_l1_to_l2_holdout": {
            "rule": "if 1-2 pass, L2 blind studies complete, then one holdout run on buybacks",
            "ready_for_holdout": kc1_pass and kc2_pass,
        },
        "overall_verdict": overall_verdict,
    }

    # Causality self-checks
    causality = run_causality_checks(mkt, tsy_df, candidates, priced)

    # Exclusion table (complete accounting from fed_tsy_ops -> candidate pairs -> traded pairs)
    exclusion_table = {
        **op_audit,
        "dropped_missing_bar_pairs": dropped_bar_pairs,
        "traded_pairs_total": len(priced),
        "traded_pairs_by_window": {w: sum(1 for p in priced if p.window == w) for w in WINDOWS},
        "entry_fallbacks_count": sum(1 for p in priced if p.entry_fallback),
        "exit_fallbacks_count": sum(1 for p in priced if p.exit_fallback),
        "exit_fallback_pairs": [
            {
                "window": p.window,
                "date": p.op_date.isoformat(),
                "f_root": p.f_root,
                "g_root": p.g_root,
                "exit_time": p.exit_time_str,
            }
            for p in priced
            if p.exit_fallback
        ],
        "front_switch_18_pairs": [
            {
                "window": p.window,
                "date": p.op_date.isoformat(),
                "f_root": p.f_root,
                "g_root": p.g_root,
            }
            for p in front_switch_18
        ],
        "extra_entry_second_contract_pairs": [
            {
                "window": p.window,
                "date": p.op_date.isoformat(),
                "f_root": p.f_root,
                "g_root": p.g_root,
                "prev_session": p.prev_session.isoformat(),
            }
            for p in entry_second_pairs
            if not p.rolled_on_day
        ],
    }

    # Public pair-level table (dates, futures, directions, derived returns only — NO raw prices)
    pair_rows = [
        {
            "window": p.window,
            "date": p.op_date.isoformat(),
            "prev_session": p.prev_session.isoformat(),
            "f_root": p.f_root,
            "g_root": p.g_root,
            "direction": p.direction,
            "exit_time": p.exit_time_str,
            "rolled_on_day": p.rolled_on_day,
            "entry_was_second": p.entry_was_second,
            "gross_bp": round(p.gross_bp, 6),
            "net_bp": round(p.net_bp, 6),
            "net_stress_bp": round(p.net_stress_bp, 6),
            "overnight_bp": None if p.overnight_bp is None else round(p.overnight_bp, 6),
            "intraday_bp": None if p.intraday_bp is None else round(p.intraday_bp, 6),
        }
        for p in priced
    ]

    results = {
        "study": "OPS-1",
        "researcher": "gemini",
        "round": 1,
        "run_id": RUN_ID,
        "code_sha256": code_sha,
        "cost_id": COST_ID,
        "stress_id": "tick-v1",
        "decision_size_dv01_usd": 3000,
        "units": "P&L in yield bp per unit (USD 3k DV01 per leg); USD at one unit (3000 * bp)",
        "n_variants_evaluated": 7,
        "h1": h1_res,
        "benchmark_a_zero": {"mean_bp": 0.0},
        "benchmark_b": bench_b,
        "diagnostics": {
            "validation_without_2020_03_12_to_04_30": val_no_covid,
            "h1_without_18_front_switch_pairs": h1_no_front_switch_18,
            "h1_without_23_entry_second_contract_pairs": h1_no_entry_second,
            "sup1_monthly_correlation": sup1_corr,
            "amendment3_other_sector_control": other_sector_control,
            "amendment3_cumulative_path": cumulative_path,
        },
        "secondary_development": secondaries,
        "deflated_sharpe_h1_development": dsr_dev,
        "kill_criteria": kill_criteria,
        "exclusion_table": exclusion_table,
        "causality_check": causality,
        "data_hygiene": mkt.hygiene,
        "h1_pairs": pair_rows,
    }

    (HERE / "results.json").write_text(
        json.dumps(json_clean(results), indent=2, ensure_ascii=False) + "\n"
    )

    trials = build_trials_records(code_sha, h1_res, bench_b, secondaries)
    (HERE / "trials.jsonl").write_text(
        "\n".join(json.dumps(json_clean(r), ensure_ascii=False) for r in trials) + "\n"
    )

    # Brief public-safe summary to stdout (no raw prices, no cost parameters)
    print(
        f"OPS-1 Gemini R1 complete | verdict={overall_verdict} | "
        f"dev net/pair={dev_mean_pair:+.4f} bp (NW t={dev_nw_t:+.2f}, n={len(dev_pairs)}) | "
        f"val net/pair={val_mean_pair:+.4f} bp "
        f"(NW t={float(h1_res['validation']['nw_t_daily_net']):+.2f}, "  # type: ignore[arg-type]
        f"n={len(priced) - len(dev_pairs)}) | "
        f"causality_passed={causality['passed']}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
