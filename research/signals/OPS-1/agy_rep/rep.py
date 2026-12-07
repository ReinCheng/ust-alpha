"""Independent blind replication of OPS-1 (H1 and R1 Long End).

Implemented solely from:
- ``research/signals/OPS-1/README.md`` (including Amendments 1-4)
- ``research/signals/PROCESS.md`` (sections 2b and 3)
- ``src/ustalpha/studies/ops1.py`` (data readers)

Outputs written to ``research/signals/OPS-1/agy_rep/``:
- ``results.json``: aggregate statistics, diagnostics, alternatives, audit, causality check
- ``trials.jsonl``: structured trial records (one JSON object per variant, window, metric)

Privacy: never prints or writes raw prices, volumes, desk cost parameters, other sizes,
or local filesystem paths.
"""

import hashlib
import json
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.eval import desk_cost
from ustalpha.studies import ops1

# Registered constants from research/signals/OPS-1/README.md
ROOTS: tuple[str, ...] = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
MIN_DELIV_MONTHS: dict[str, int] = {
    "ZT": 21,  # 1y9m
    "ZF": 50,  # 4y2m
    "ZN": 78,  # 6y6m
    "TN": 113,  # 9y5m
    "ZB": 180,  # 15y
    "UB": 300,  # 25y
}
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
TN_LAUNCH_DATE = date(2016, 1, 11)
MIN_PAR_ACCEPTED_USD = 100_000_000.0
DECISION_DV01_K = 3.0
USD_PER_BP_AT_DECISION = 1000.0 * DECISION_DV01_K
TICK_V1_FEE_USD = 2.50
ELIGIBLE_OP_DIRECTIONS: dict[str, int] = {
    "Outright Coupon Purchase": 1,
    "Outright Coupon Sale": -1,
}
WINDOWS: dict[str, tuple[date, date]] = {
    "development": (date(2010, 8, 1), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
}
COVID_STRESS_START = date(2020, 3, 12)
COVID_STRESS_END = date(2020, 4, 30)
NY_TZ = ZoneInfo("America/New_York")
MONTH_CODES: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}

RUN_ID = "agy-rep-20261207"
OUT_DIR = Path(__file__).resolve().parent

type EligibleOpTuple = tuple[str, date, str, int, str, date, date, str]
type SplitReturn = tuple[float | None, float | None, float | None]


@dataclass(frozen=True, slots=True, kw_only=True)
class ContractSpec:
    """Front contract specification on a CME session date."""

    root: str
    session_date: date
    instrument_id: int
    symbol: str
    delivery_first: date
    sector_date: date
    rolled: bool
    tick_size: float
    unit_of_measure_qty: float


@dataclass(frozen=True, slots=True, kw_only=True)
class OperationAudit:
    """Audit record proving every operation row is mapped or excluded with a reason."""

    operation_id: str
    operation_date: str
    operation_type: str
    window: str | None
    status: str  # "mapped" or "excluded"
    reason: str
    covered_roots: tuple[str, ...]
    traded_roots: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class PlannedPair:
    """Pair position determined purely from schedule and front-contract metadata (no prices)."""

    window: str
    operation_date: date
    purchased_root: str
    hedge_root: str
    direction: int
    exit_time: str
    exit_hm_ny: int
    f_contract: ContractSpec
    g_contract: ContractSpec
    is_front_switch: bool
    covering_op_ids: tuple[str, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class TradedPair:
    """Priced pair with returns and costs in yield bp per unit (USD 3k DV01 per leg)."""

    planned: PlannedPair
    entry_session_date: date
    entry_bar_hm_f: int
    entry_bar_hm_g: int
    exit_bar_hm_f: int
    exit_bar_hm_g: int
    exit_bar_ts_utc: pd.Timestamp
    gross_bp: float
    desk_net_bp: float
    tick_net_bp: float
    on_0820_bp: float | None
    id_0820_bp: float | None
    id_0820_standalone_bp: float | None
    on_0820_bar_bp: float | None
    on_0859_bp: float | None
    id_0859_bp: float | None
    id_0859_standalone_bp: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class BarsIndex:
    """Indexed 15:00 marks (all sessions) and minute bars (target operation sessions)."""

    marks_1500: dict[str, dict[int, list[tuple[date, int, float]]]]
    op_minute_bars: dict[str, dict[tuple[date, int], dict[int, tuple[float, pd.Timestamp]]]]


def add_months_first_of_month(base_first: date, months: int) -> date:
    """Add integer calendar months to the first calendar day of a delivery month."""
    if base_first.day != 1:
        msg = f"Expected first calendar day of month, got {base_first}"
        raise ValueError(msg)
    total_months = base_first.year * 12 + (base_first.month - 1) + months
    year, month_zero = divmod(total_months, 12)
    return date(year, month_zero + 1, 1)


def parse_clock_hm(clock_str: str) -> int:
    """Convert ``HH:MM`` string to minutes since midnight."""
    parts = clock_str.strip().split(":")
    if len(parts) != 2:
        msg = f"Invalid HH:MM clock time: {clock_str!r}"
        raise ValueError(msg)
    hour, minute = int(parts[0]), int(parts[1])
    if not (0 <= hour <= 23 and 0 <= minute <= 59):
        msg = f"Out-of-range HH:MM clock time: {clock_str!r}"
        raise ValueError(msg)
    return hour * 60 + minute


def window_for_date(op_date: date) -> str | None:
    """Return 'development', 'validation', or None for an operation date."""
    for name, (start, end) in WINDOWS.items():
        if start <= op_date <= end:
            return name
    return None


def leg_return_bp(entry_price: float, exit_price: float, duration: float) -> float:
    """Return of one unit long a future in yield bp: +(price bps) / D (Amendment 1)."""
    if entry_price <= 0 or duration <= 0:
        msg = f"entry_price and duration must be positive, got {entry_price}, {duration}"
        raise ValueError(msg)
    return 10_000.0 * (exit_price - entry_price) / (entry_price * duration)


def tick_v1_leg_cost_bp(
    tick_size: float,
    unit_of_measure_qty: float,
    entry_price: float,
    duration: float,
) -> float:
    """Stress cost ``tick-v1`` per leg in yield bp: (1 tick + USD 2.50) per contract round trip.

    Consistent with definition 7 (1 bp yield = D * 1e-4 * P_entry * point_value_usd per contract):
    cost_bp = 10_000 * (tick_size + 2.50 / point_value_usd) / (entry_price * duration).
    """
    if tick_size <= 0 or unit_of_measure_qty <= 0 or entry_price <= 0 or duration <= 0:
        msg = "Tick cost inputs must be strictly positive"
        raise ValueError(msg)
    point_value_usd = unit_of_measure_qty / 100.0
    rt_points = tick_size + TICK_V1_FEE_USD / point_value_usd
    return 10_000.0 * rt_points / (entry_price * duration)


def select_hedge_root(purchased_root: str, unpurchased_roots: Sequence[str]) -> str | None:
    """Nearest unpurchased future by |m_G - m_F|, breaking ties toward shorter m_G."""
    if not unpurchased_roots:
        return None
    m_f = MIN_DELIV_MONTHS[purchased_root]
    return min(
        unpurchased_roots,
        key=lambda g: (abs(MIN_DELIV_MONTHS[g] - m_f), MIN_DELIV_MONTHS[g]),
    )


def newey_west_t(values: Sequence[float] | npt.NDArray[np.float64]) -> float:
    """Newey-West t-statistic of the mean, Bartlett kernel, lag max(floor(4*(T/100)^(2/9)), 2)."""
    arr = np.asarray(values, dtype=np.float64)
    arr = arr[np.isfinite(arr)]
    n = len(arr)
    if n < 10:
        return math.nan
    lag = max(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)), 2)
    mean = float(arr.mean())
    resid = arr - mean
    long_run_var = float(resid @ resid) / n
    for k in range(1, lag + 1):
        weight = 1.0 - k / (lag + 1)
        cov_k = float(resid[k:] @ resid[:-k]) / n
        long_run_var += 2.0 * weight * cov_k
    if long_run_var <= 0.0:
        return math.nan
    return float(mean / math.sqrt(long_run_var / n))


def _build_instrument_index(
    instruments_df: pd.DataFrame,
) -> dict[tuple[str, int, str], list[tuple[pd.Timestamp, pd.Timestamp, date, float, float]]]:
    """Index outright futures instruments by ``(root, instrument_id, raw_symbol)``."""
    fut = instruments_df[
        instruments_df["root"].isin(ROOTS) & (instruments_df["instrument_class"] == "F")
    ]
    inst_by_key: dict[
        tuple[str, int, str],
        list[tuple[pd.Timestamp, pd.Timestamp, date, float, float]],
    ] = {}
    for root, iid, sym, exp, fseen, lseen, tick, qty in zip(
        fut["root"].astype(str).tolist(),
        fut["instrument_id"].astype(int).tolist(),
        fut["raw_symbol"].astype(str).tolist(),
        pd.to_datetime(fut["expiration"]).tolist(),
        pd.to_datetime(fut["first_seen"]).tolist(),
        pd.to_datetime(fut["last_seen"]).tolist(),
        fut["min_price_increment"].astype(float).tolist(),
        fut["unit_of_measure_qty"].astype(float).tolist(),
        strict=True,
    ):
        deliv_first = date(exp.year, exp.month, 1)
        inst_by_key.setdefault((root, iid, sym), []).append(
            (pd.Timestamp(fseen), pd.Timestamp(lseen), deliv_first, tick, qty)
        )
    return inst_by_key


def build_contract_lookup(
    rolls_df: pd.DataFrame,
    instruments_df: pd.DataFrame,
) -> dict[tuple[str, date], ContractSpec]:
    """Build ``(root, session_date) -> ContractSpec`` with exact (id, symbol, date) tick lookup."""
    inst_by_key = _build_instrument_index(instruments_df)
    lookup: dict[tuple[str, date], ContractSpec] = {}
    for root, sd_raw, fid_raw, sym, rolled in zip(
        rolls_df["root"].astype(str).tolist(),
        pd.to_datetime(rolls_df["session_date"]).tolist(),
        rolls_df["front_id"].astype(int).tolist(),
        rolls_df["front_symbol"].astype(str).tolist(),
        rolls_df["rolled"].astype(bool).tolist(),
        strict=True,
    ):
        if root not in MIN_DELIV_MONTHS:
            continue
        sd_ts = pd.Timestamp(sd_raw)
        sd = sd_ts.date()
        if root == "TN" and sd < TN_LAUNCH_DATE:
            continue
        key = (root, fid_raw, sym)
        cands = inst_by_key.get(key)
        if not cands:
            msg = f"Missing instrument metadata for {key} on {sd}"
            raise KeyError(msg)
        if len(cands) == 1:
            _, _, deliv_first, tick, qty = cands[0]
        else:
            matched = [
                c
                for c in cands
                if c[0] <= sd_ts + pd.Timedelta(days=1) and c[1] >= sd_ts - pd.Timedelta(days=1)
            ]
            if len(matched) != 1:
                msg = f"Ambiguous instrument match ({len(matched)}) for {key} on {sd}"
                raise ValueError(msg)
            _, _, deliv_first, tick, qty = matched[0]
        if MONTH_CODES.get(sym[-2]) != deliv_first.month:
            msg = f"Symbol {sym} month disagrees with expiration {deliv_first}"
            raise ValueError(msg)
        sector_date = add_months_first_of_month(deliv_first, MIN_DELIV_MONTHS[root])
        lookup[(root, sd)] = ContractSpec(
            root=root,
            session_date=sd,
            instrument_id=fid_raw,
            symbol=sym,
            delivery_first=deliv_first,
            sector_date=sector_date,
            rolled=rolled,
            tick_size=tick,
            unit_of_measure_qty=qty,
        )
    return lookup


def _filter_eligible_operations(
    ops_df: pd.DataFrame,
) -> tuple[dict[str, OperationAudit], list[EligibleOpTuple]]:
    """Separate excluded non-coupon/test/out-of-window rows from eligible coupon operations."""
    audits: dict[str, OperationAudit] = {}
    eligible_rows: list[EligibleOpTuple] = []
    par_series = pd.to_numeric(ops_df["totalParAmtAccepted"], errors="coerce").tolist()

    for op_id, op_date_str, op_type, close_time, ms_str, me_str, par in zip(
        ops_df["operationId"].astype(str).tolist(),
        ops_df["operationDate"].astype(str).tolist(),
        ops_df["operationType"].astype(str).tolist(),
        ops_df["closeTime"].astype(str).tolist(),
        ops_df["maturityRangeStart"].astype(str).tolist(),
        ops_df["maturityRangeEnd"].astype(str).tolist(),
        par_series,
        strict=True,
    ):
        op_date = date.fromisoformat(op_date_str)
        win = window_for_date(op_date)
        direction = ELIGIBLE_OP_DIRECTIONS.get(op_type)
        if direction is None:
            reason = f"non_coupon_type:{op_type}"
        elif pd.isna(par) or float(par) < MIN_PAR_ACCEPTED_USD:
            reason = "par_below_100m_test_op"
        elif win is None:
            reason = "outside_study_windows"
        else:
            eligible_rows.append(
                (
                    op_id,
                    op_date,
                    op_type,
                    direction,
                    close_time.strip(),
                    date.fromisoformat(ms_str),
                    date.fromisoformat(me_str),
                    win,
                )
            )
            continue

        audits[op_id] = OperationAudit(
            operation_id=op_id,
            operation_date=op_date_str,
            operation_type=op_type,
            window=win,
            status="excluded",
            reason=reason,
            covered_roots=(),
            traded_roots=(),
        )
    return audits, eligible_rows


def _plan_day_pairs(
    op_date: date,
    day_ops: Sequence[EligibleOpTuple],
    contracts: Mapping[tuple[str, date], ContractSpec],
) -> tuple[list[PlannedPair], dict[str, OperationAudit]]:
    """Map one eligible operation date's operations to covered futures, hedges, and audits."""
    win = day_ops[0][7]
    avail_roots = [r for r in ROOTS if (r, op_date) in contracts]
    if not avail_roots:
        msg = f"No front contract metadata on eligible operation date {op_date}"
        raise ValueError(msg)

    cov_by_root: dict[str, list[tuple[str, int, str]]] = {r: [] for r in avail_roots}
    cov_by_op: dict[str, tuple[str, ...]] = {}
    for op_id, _, _, direction, close_time, ms, me, _ in day_ops:
        hit_list: list[str] = []
        for r in avail_roots:
            if ms <= contracts[(r, op_date)].sector_date <= me:
                cov_by_root[r].append((op_id, direction, close_time))
                hit_list.append(r)
        cov_by_op[op_id] = tuple(hit_list)

    covered_any = {r for r, lst in cov_by_root.items() if lst}
    unpurchased = [r for r in avail_roots if r not in covered_any]

    day_pairs: list[PlannedPair] = []
    root_outcome: dict[str, str] = {}
    for r in avail_roots:
        lst = cov_by_root[r]
        if not lst:
            continue
        dirs = {x[1] for x in lst}
        if len(dirs) > 1:
            root_outcome[r] = "mixed_direction"
            continue
        hedge_root = select_hedge_root(r, unpurchased)
        if hedge_root is None:
            root_outcome[r] = "no_unpurchased_hedge"
            continue
        exit_time = max(x[2] for x in lst)
        f_spec = contracts[(r, op_date)]
        g_spec = contracts[(hedge_root, op_date)]
        day_pairs.append(
            PlannedPair(
                window=win,
                operation_date=op_date,
                purchased_root=r,
                hedge_root=hedge_root,
                direction=next(iter(dirs)),
                exit_time=exit_time,
                exit_hm_ny=parse_clock_hm(exit_time),
                f_contract=f_spec,
                g_contract=g_spec,
                is_front_switch=f_spec.rolled or g_spec.rolled,
                covering_op_ids=tuple(x[0] for x in lst),
            )
        )
        root_outcome[r] = "planned"

    day_audits: dict[str, OperationAudit] = {}
    for op_id, _, op_type, _, _, _, _, _ in day_ops:
        covered_tuple = cov_by_op[op_id]
        planned_roots = tuple(r for r in covered_tuple if root_outcome[r] == "planned")
        if not covered_tuple:
            status, reason = "excluded", "covers_no_future"
        elif planned_roots:
            status, reason = "mapped", "mapped_to_pair"
        else:
            status = "excluded"
            reason = "+".join(sorted({root_outcome[r] for r in covered_tuple}))
        day_audits[op_id] = OperationAudit(
            operation_id=op_id,
            operation_date=op_date.isoformat(),
            operation_type=op_type,
            window=win,
            status=status,
            reason=reason,
            covered_roots=covered_tuple,
            traded_roots=planned_roots,
        )
    return day_pairs, day_audits


def plan_operations_and_pairs(
    ops_df: pd.DataFrame,
    contracts: Mapping[tuple[str, date], ContractSpec],
) -> tuple[dict[str, OperationAudit], list[PlannedPair], dict[str, list[date]]]:
    """Map every operation row to a reason/status and produce planned H1 pairs (no prices read)."""
    audits, eligible_rows = _filter_eligible_operations(ops_df)
    eligible_days_sets: dict[str, set[date]] = {w: set() for w in WINDOWS}
    by_date: dict[date, list[EligibleOpTuple]] = {}
    for item in eligible_rows:
        eligible_days_sets[item[7]].add(item[1])
        by_date.setdefault(item[1], []).append(item)

    planned_pairs: list[PlannedPair] = []
    for op_date in sorted(by_date):
        day_pairs, day_audits = _plan_day_pairs(op_date, by_date[op_date], contracts)
        planned_pairs.extend(day_pairs)
        audits.update(day_audits)

    if len(audits) != len(ops_df):
        msg = f"Operation audit mismatch: {len(audits)} audits for {len(ops_df)} rows"
        raise AssertionError(msg)

    eligible_days = {w: sorted(ds) for w, ds in eligible_days_sets.items()}
    return audits, planned_pairs, eligible_days


def _to_utc_timestamp(ts_val: Any) -> pd.Timestamp:
    """Coerce a timestamp scalar into a tz-aware UTC ``pd.Timestamp``."""
    ts = pd.Timestamp(ts_val)
    return ts.tz_localize("UTC") if ts.tzinfo is None else ts.tz_convert("UTC")


def index_bars(
    bars_by_root: Mapping[str, pd.DataFrame],
    target_dates: set[date],
) -> BarsIndex:
    """Index 15:00 marks (14:00-14:59 NY) and operation-day 1-minute bars (tz-aware UTC -> NY)."""
    marks_1500: dict[str, dict[int, list[tuple[date, int, float]]]] = {}
    op_minute_bars: dict[str, dict[tuple[date, int], dict[int, tuple[float, pd.Timestamp]]]] = {}

    for root, raw_df in bars_by_root.items():
        if raw_df.empty:
            marks_1500[root] = {}
            op_minute_bars[root] = {}
            continue
        ts_ny = raw_df["ts"].dt.tz_convert(NY_TZ)
        ny_hm = (ts_ny.dt.hour * 60 + ts_ny.dt.minute).to_numpy()
        sd_dates = pd.to_datetime(raw_df["session_date"]).dt.date

        # 15:00 marks: close of 14:59 bar (899), fallback last bar in 14:00-14:59 (840..899)
        m14_mask = (ny_hm >= 840) & (ny_hm <= 899)
        m14 = pd.DataFrame(
            {
                "instrument_id": raw_df.loc[m14_mask, "instrument_id"].to_numpy(),
                "sd": sd_dates.loc[m14_mask].to_numpy(),
                "ts": raw_df.loc[m14_mask, "ts"].to_numpy(),
                "ny_hm": ny_hm[m14_mask],
                "close": raw_df.loc[m14_mask, "close"].astype(float).to_numpy(),
            }
        ).sort_values("ts")
        last14 = m14.groupby(["instrument_id", "sd"], as_index=False).last()
        by_iid: dict[int, list[tuple[date, int, float]]] = {}
        for iid_key, grp in last14.groupby("instrument_id"):
            iid_int = int(str(iid_key))
            grp_sorted = grp.sort_values("sd")
            by_iid[iid_int] = list(
                zip(
                    grp_sorted["sd"].tolist(),
                    grp_sorted["ny_hm"].astype(int).tolist(),
                    grp_sorted["close"].astype(float).tolist(),
                    strict=True,
                )
            )
        marks_1500[root] = by_iid

        # Operation-day bars (daytime bars where ts_ny calendar date == session_date)
        op_mask = sd_dates.isin(target_dates) & (ts_ny.dt.hour < 17)
        op_sub = pd.DataFrame(
            {
                "sd": sd_dates.loc[op_mask].to_numpy(),
                "instrument_id": raw_df.loc[op_mask, "instrument_id"].to_numpy(),
                "ny_hm": ny_hm[op_mask],
                "close": raw_df.loc[op_mask, "close"].astype(float).to_numpy(),
                "ts": raw_df.loc[op_mask, "ts"].to_numpy(),
            }
        )
        op_map: dict[tuple[date, int], dict[int, tuple[float, pd.Timestamp]]] = {}
        for (sd_key, op_iid_key), grp in op_sub.groupby(["sd", "instrument_id"]):
            if not isinstance(sd_key, date):
                msg = f"Expected date key, got {type(sd_key)}"
                raise TypeError(msg)
            iid_int = int(str(op_iid_key))
            op_map[(sd_key, iid_int)] = {
                int(hm): (float(px), _to_utc_timestamp(ts_val))
                for hm, px, ts_val in zip(
                    grp["ny_hm"].tolist(),
                    grp["close"].tolist(),
                    grp["ts"].tolist(),
                    strict=True,
                )
            }
        op_minute_bars[root] = op_map

    return BarsIndex(marks_1500=marks_1500, op_minute_bars=op_minute_bars)


def _lookup_prev_1500(
    bars_idx: BarsIndex,
    root: str,
    instrument_id: int,
    op_date: date,
) -> tuple[date, int, float] | None:
    """Return ``(prev_session_date, bar_hm, close)`` for the latest session < op_date."""
    entries = bars_idx.marks_1500.get(root, {}).get(instrument_id, [])
    best: tuple[date, int, float] | None = None
    for sd, hm, px in entries:
        if sd < op_date and math.isfinite(px):
            best = (sd, hm, px)
        elif sd >= op_date:
            break
    return best


def _lookup_bar_fallback(
    bars_idx: BarsIndex,
    root: str,
    op_date: date,
    instrument_id: int,
    *,
    target_hm: int,
    earliest_hm: int,
) -> tuple[int, float, pd.Timestamp] | None:
    """Return ``(bar_hm, close, ts_utc)`` for latest valid bar in ``[earliest_hm, target_hm]``."""
    minute_map = bars_idx.op_minute_bars.get(root, {}).get((op_date, instrument_id))
    if not minute_map:
        return None
    for hm in range(target_hm, earliest_hm - 1, -1):
        val = minute_map.get(hm)
        if val is not None and math.isfinite(val[0]):
            return (hm, val[0], val[1])
    return None


def _compute_split_returns(
    plan: PlannedPair,
    bars_idx: BarsIndex,
    *,
    f_p0: float,
    g_p0: float,
    f_p1: float,
    g_p1: float,
    gross_bp: float,
    target_hm: int,
    earliest_hm: int,
) -> SplitReturn:
    """Compute (overnight_bp, intraday_additive_bp, intraday_standalone_bp) for one split clock."""
    f_root, g_root = plan.purchased_root, plan.hedge_root
    f_mid = _lookup_bar_fallback(
        bars_idx,
        f_root,
        plan.operation_date,
        plan.f_contract.instrument_id,
        target_hm=target_hm,
        earliest_hm=earliest_hm,
    )
    g_mid = _lookup_bar_fallback(
        bars_idx,
        g_root,
        plan.operation_date,
        plan.g_contract.instrument_id,
        target_hm=target_hm,
        earliest_hm=earliest_hm,
    )
    if f_mid is None or g_mid is None:
        return (None, None, None)
    d_f, d_g = DURATION[f_root], DURATION[g_root]
    on_bp = plan.direction * (
        leg_return_bp(f_p0, f_mid[1], d_f) - leg_return_bp(g_p0, g_mid[1], d_g)
    )
    id_add_bp = gross_bp - on_bp
    id_standalone_bp = plan.direction * (
        leg_return_bp(f_mid[1], f_p1, d_f) - leg_return_bp(g_mid[1], g_p1, d_g)
    )
    return (on_bp, id_add_bp, id_standalone_bp)


def _price_single_pair(
    plan: PlannedPair,
    bars_idx: BarsIndex,
    desk_costs: Mapping[str, desk_cost.DeskCost],
) -> tuple[TradedPair | None, str | None]:
    """Price one planned pair; return ``(TradedPair, None)`` or ``(None, drop_reason)``."""
    f_root, g_root = plan.purchased_root, plan.hedge_root
    f_id, g_id = plan.f_contract.instrument_id, plan.g_contract.instrument_id

    f_ent = _lookup_prev_1500(bars_idx, f_root, f_id, plan.operation_date)
    g_ent = _lookup_prev_1500(bars_idx, g_root, g_id, plan.operation_date)
    if f_ent is None or g_ent is None:
        return None, "missing_entry_mark"

    f_ex = _lookup_bar_fallback(
        bars_idx,
        f_root,
        plan.operation_date,
        f_id,
        target_hm=plan.exit_hm_ny - 1,
        earliest_hm=plan.exit_hm_ny - 15,
    )
    g_ex = _lookup_bar_fallback(
        bars_idx,
        g_root,
        plan.operation_date,
        g_id,
        target_hm=plan.exit_hm_ny - 1,
        earliest_hm=plan.exit_hm_ny - 15,
    )
    if f_ex is None or g_ex is None:
        return None, "missing_exit_bar"

    if f_ent[0] != g_ent[0]:
        msg = (
            f"Entry session mismatch on {plan.operation_date}: "
            f"{f_root}={f_ent[0]} vs {g_root}={g_ent[0]}"
        )
        raise ValueError(msg)

    f_p0, g_p0 = f_ent[2], g_ent[2]
    f_p1, g_p1 = f_ex[1], g_ex[1]
    d_f, d_g = DURATION[f_root], DURATION[g_root]

    gross_bp = plan.direction * (leg_return_bp(f_p0, f_p1, d_f) - leg_return_bp(g_p0, g_p1, d_g))
    pair_desk_cost_bp = desk_costs[f_root].round_trip_bp(DECISION_DV01_K) + desk_costs[
        g_root
    ].round_trip_bp(DECISION_DV01_K)
    pair_tick_cost_bp = tick_v1_leg_cost_bp(
        plan.f_contract.tick_size, plan.f_contract.unit_of_measure_qty, f_p0, d_f
    ) + tick_v1_leg_cost_bp(
        plan.g_contract.tick_size, plan.g_contract.unit_of_measure_qty, g_p0, d_g
    )

    on_0820, id_0820, id_0820_st = _compute_split_returns(
        plan,
        bars_idx,
        f_p0=f_p0,
        g_p0=g_p0,
        f_p1=f_p1,
        g_p1=g_p1,
        gross_bp=gross_bp,
        target_hm=499,
        earliest_hm=485,
    )
    on_0820_bar, _, _ = _compute_split_returns(
        plan,
        bars_idx,
        f_p0=f_p0,
        g_p0=g_p0,
        f_p1=f_p1,
        g_p1=g_p1,
        gross_bp=gross_bp,
        target_hm=500,
        earliest_hm=485,
    )
    on_0859, id_0859, id_0859_st = _compute_split_returns(
        plan,
        bars_idx,
        f_p0=f_p0,
        g_p0=g_p0,
        f_p1=f_p1,
        g_p1=g_p1,
        gross_bp=gross_bp,
        target_hm=539,
        earliest_hm=525,
    )

    tp = TradedPair(
        planned=plan,
        entry_session_date=f_ent[0],
        entry_bar_hm_f=f_ent[1],
        entry_bar_hm_g=g_ent[1],
        exit_bar_hm_f=f_ex[0],
        exit_bar_hm_g=g_ex[0],
        exit_bar_ts_utc=max(f_ex[2], g_ex[2]),
        gross_bp=gross_bp,
        desk_net_bp=gross_bp - pair_desk_cost_bp,
        tick_net_bp=gross_bp - pair_tick_cost_bp,
        on_0820_bp=on_0820,
        id_0820_bp=id_0820,
        id_0820_standalone_bp=id_0820_st,
        on_0820_bar_bp=on_0820_bar,
        on_0859_bp=on_0859,
        id_0859_bp=id_0859,
        id_0859_standalone_bp=id_0859_st,
    )
    return tp, None


def _finalize_operation_audits(
    initial_audits: Mapping[str, OperationAudit],
    traded_roots_by_op: Mapping[str, set[str]],
    drop_reason_by_op: Mapping[str, set[str]],
) -> dict[str, OperationAudit]:
    """Produce final post-pricing operation audits and assert complete coverage."""
    final_audits: dict[str, OperationAudit] = {}
    for op_id, aud in initial_audits.items():
        if aud.status == "excluded":
            final_audits[op_id] = aud
            continue
        t_roots = tuple(sorted(traded_roots_by_op.get(op_id, set())))
        if t_roots:
            final_audits[op_id] = OperationAudit(
                operation_id=aud.operation_id,
                operation_date=aud.operation_date,
                operation_type=aud.operation_type,
                window=aud.window,
                status="mapped",
                reason="mapped_to_traded_pair",
                covered_roots=aud.covered_roots,
                traded_roots=t_roots,
            )
        else:
            drop_reasons = sorted(drop_reason_by_op.get(op_id, {"unknown_drop"}))
            final_audits[op_id] = OperationAudit(
                operation_id=aud.operation_id,
                operation_date=aud.operation_date,
                operation_type=aud.operation_type,
                window=aud.window,
                status="excluded",
                reason="+".join(drop_reasons),
                covered_roots=aud.covered_roots,
                traded_roots=(),
            )

    for op_id, aud in final_audits.items():
        if aud.status not in {"mapped", "excluded"} or not aud.reason:
            msg = f"Invalid audit entry for {op_id}: {aud}"
            raise AssertionError(msg)
        if aud.status == "mapped" and not aud.traded_roots:
            msg = f"Mapped operation {op_id} has no traded roots"
            raise AssertionError(msg)
    return final_audits


def price_pairs(
    planned_pairs: Sequence[PlannedPair],
    bars_idx: BarsIndex,
    desk_costs: Mapping[str, desk_cost.DeskCost],
    initial_audits: Mapping[str, OperationAudit],
) -> tuple[list[TradedPair], dict[str, OperationAudit], list[dict[str, str]]]:
    """Price planned pairs from indexed bars, updating operation audits for missing marks."""
    traded: list[TradedPair] = []
    dropped_marks: list[dict[str, str]] = []
    traded_roots_by_op: dict[str, set[str]] = {}
    drop_reason_by_op: dict[str, set[str]] = {}

    for plan in planned_pairs:
        tp, drop_reason = _price_single_pair(plan, bars_idx, desk_costs)
        if tp is None:
            reason_str = drop_reason or "unknown_drop"
            dropped_marks.append(
                {
                    "date": plan.operation_date.isoformat(),
                    "purchased_root": plan.purchased_root,
                    "hedge_root": plan.hedge_root,
                    "exit_time": plan.exit_time,
                    "reason": reason_str,
                }
            )
            for op_id in plan.covering_op_ids:
                drop_reason_by_op.setdefault(op_id, set()).add(reason_str)
            continue
        traded.append(tp)
        for op_id in plan.covering_op_ids:
            traded_roots_by_op.setdefault(op_id, set()).add(plan.purchased_root)

    final_audits = _finalize_operation_audits(initial_audits, traded_roots_by_op, drop_reason_by_op)
    return traded, final_audits, dropped_marks


def _split_summary(
    on_vals: Sequence[float],
    id_vals: Sequence[float],
    tot_vals: Sequence[float],
    id_standalone_vals: Sequence[float],
) -> dict[str, Any]:
    """Summarize overnight vs intraday gross means and shares."""
    tot_sum = float(np.sum(tot_vals))
    on_sum = float(np.sum(on_vals))
    id_sum = float(np.sum(id_vals))
    id_st_sum = float(np.sum(id_standalone_vals))
    return {
        "n_obs": len(tot_vals),
        "overnight_gross_bp": float(np.mean(on_vals)) if on_vals else math.nan,
        "intraday_gross_bp": float(np.mean(id_vals)) if id_vals else math.nan,
        "total_gross_bp": float(np.mean(tot_vals)) if tot_vals else math.nan,
        "overnight_gross_share": on_sum / tot_sum if tot_sum != 0.0 else math.nan,
        "intraday_gross_share": id_sum / tot_sum if tot_sum != 0.0 else math.nan,
        "intraday_standalone_gross_bp": float(np.mean(id_standalone_vals))
        if id_standalone_vals
        else math.nan,
        "intraday_standalone_share": id_st_sum / tot_sum if tot_sum != 0.0 else math.nan,
    }


def _compute_split_diagnostics(pairs: Sequence[TradedPair]) -> dict[str, Any]:
    """Compute 08:20 (prompt), 08:20-bar-start alternative, and 08:59 (Amendment 2) splits."""
    on_820: list[float] = []
    id_820: list[float] = []
    tot_820: list[float] = []
    id_820_st: list[float] = []
    for p in pairs:
        if (
            p.on_0820_bp is not None
            and p.id_0820_bp is not None
            and p.id_0820_standalone_bp is not None
        ):
            on_820.append(p.on_0820_bp)
            id_820.append(p.id_0820_bp)
            tot_820.append(p.gross_bp)
            id_820_st.append(p.id_0820_standalone_bp)

    on_820b = [p.on_0820_bar_bp for p in pairs if p.on_0820_bar_bp is not None]
    tot_820b = [p.gross_bp for p in pairs if p.on_0820_bar_bp is not None]
    tot_820b_sum = float(np.sum(tot_820b))
    split_820b = {
        "n_obs": len(on_820b),
        "overnight_gross_bp": float(np.mean(on_820b)) if on_820b else math.nan,
        "overnight_gross_share": float(np.sum(on_820b) / tot_820b_sum)
        if tot_820b_sum != 0.0
        else math.nan,
    }

    on_859: list[float] = []
    id_859: list[float] = []
    tot_859: list[float] = []
    id_859_st: list[float] = []
    for p in pairs:
        if (
            p.on_0859_bp is not None
            and p.id_0859_bp is not None
            and p.id_0859_standalone_bp is not None
        ):
            on_859.append(p.on_0859_bp)
            id_859.append(p.id_0859_bp)
            tot_859.append(p.gross_bp)
            id_859_st.append(p.id_0859_standalone_bp)

    return {
        "overnight_intraday_0820": _split_summary(on_820, id_820, tot_820, id_820_st),
        "overnight_intraday_0820_bar_start_alt": split_820b,
        "overnight_intraday_0859_amendment2": _split_summary(on_859, id_859, tot_859, id_859_st),
    }


def _compute_breakdown_diagnostics(
    pairs: Sequence[TradedPair],
    eligible_days: Sequence[date],
    desk_by_day: Mapping[date, float],
    window: str,
) -> dict[str, Any]:
    """Compute by-future, by-year, purchase-vs-sale, ex-front-switch, and ex-Mar/Apr-2020 stats."""
    elig_years = sorted({d.year for d in eligible_days})
    by_purchased = {
        root: {
            "n_pairs": len(sub),
            "gross_bp_per_pair": float(np.mean([p.gross_bp for p in sub])),
            "desk_net_bp_per_pair": float(np.mean([p.desk_net_bp for p in sub])),
            "tick_net_bp_per_pair": float(np.mean([p.tick_net_bp for p in sub])),
        }
        for root in ROOTS
        if (sub := [p for p in pairs if p.planned.purchased_root == root])
    }
    by_hedge = dict(sorted(Counter(p.planned.hedge_root for p in pairs).items()))

    by_year: dict[str, dict[str, Any]] = {}
    for yr in elig_years:
        yr_days = [d for d in eligible_days if d.year == yr]
        yr_pairs = [p for p in pairs if p.planned.operation_date.year == yr]
        by_year[str(yr)] = {
            "n_eligible_days": len(yr_days),
            "n_pairs": len(yr_pairs),
            "gross_bp_per_pair": float(np.mean([p.gross_bp for p in yr_pairs]))
            if yr_pairs
            else None,
            "desk_net_bp_per_pair": float(np.mean([p.desk_net_bp for p in yr_pairs]))
            if yr_pairs
            else None,
            "desk_net_bp_per_day": float(np.mean([desk_by_day[d] for d in yr_days])),
        }

    purchases = [p for p in pairs if p.planned.direction == 1]
    sales = [p for p in pairs if p.planned.direction == -1]
    pairs_no_roll = [p for p in pairs if not p.planned.is_front_switch]
    desk_no_roll: dict[date, float] = dict.fromkeys(eligible_days, 0.0)
    for p in pairs_no_roll:
        desk_no_roll[p.planned.operation_date] += p.desk_net_bp
    daily_no_roll = np.array([desk_no_roll[d] for d in eligible_days], dtype=np.float64)

    ex_covid: dict[str, Any] | None = None
    if window == "validation":
        ed_nc = [d for d in eligible_days if not (COVID_STRESS_START <= d <= COVID_STRESS_END)]
        p_nc = [
            p
            for p in pairs
            if not (COVID_STRESS_START <= p.planned.operation_date <= COVID_STRESS_END)
        ]
        dd_nc = np.array([desk_by_day[d] for d in ed_nc], dtype=np.float64)
        ex_covid = {
            "n_eligible_days": len(ed_nc),
            "n_pairs": len(p_nc),
            "gross_bp_per_pair": float(np.mean([p.gross_bp for p in p_nc])) if p_nc else math.nan,
            "desk_net_bp_per_pair": float(np.mean([p.desk_net_bp for p in p_nc]))
            if p_nc
            else math.nan,
            "desk_net_bp_per_day": float(dd_nc.mean()),
            "desk_nw_t_daily": newey_west_t(dd_nc),
        }

    return {
        "pairs_by_hedge_future": by_hedge,
        "by_purchased_future": by_purchased,
        "by_year": by_year,
        "purchases_vs_sales": {
            "purchases": {
                "n_pairs": len(purchases),
                "gross_bp_per_pair": float(np.mean([p.gross_bp for p in purchases]))
                if purchases
                else None,
                "desk_net_bp_per_pair": float(np.mean([p.desk_net_bp for p in purchases]))
                if purchases
                else None,
            },
            "sales": {
                "n_pairs": len(sales),
                "gross_bp_per_pair": float(np.mean([p.gross_bp for p in sales])) if sales else None,
                "desk_net_bp_per_pair": float(np.mean([p.desk_net_bp for p in sales]))
                if sales
                else None,
            },
        },
        "ex_front_switch": {
            "n_pairs": len(pairs_no_roll),
            "desk_net_bp_per_pair": float(np.mean([p.desk_net_bp for p in pairs_no_roll]))
            if pairs_no_roll
            else math.nan,
            "desk_net_bp_per_day": float(daily_no_roll.mean()),
            "desk_nw_t_daily": newey_west_t(daily_no_roll),
        },
        "ex_mar_apr_2020": ex_covid,
    }


def compute_window_stats(
    pairs: Sequence[TradedPair],
    eligible_days: Sequence[date],
    window: str,
) -> dict[str, Any]:
    """Compute all required metrics and diagnostics for one variant and window."""
    n_pairs = len(pairs)
    n_elig_days = len(eligible_days)
    if n_elig_days == 0:
        msg = f"No eligible operation days in window {window}"
        raise ValueError(msg)

    desk_by_day: dict[date, float] = dict.fromkeys(eligible_days, 0.0)
    tick_by_day: dict[date, float] = dict.fromkeys(eligible_days, 0.0)
    active_days_set: set[date] = set()
    for p in pairs:
        d = p.planned.operation_date
        desk_by_day[d] += p.desk_net_bp
        tick_by_day[d] += p.tick_net_bp
        active_days_set.add(d)

    daily_desk = np.array([desk_by_day[d] for d in eligible_days], dtype=np.float64)
    daily_tick = np.array([tick_by_day[d] for d in eligible_days], dtype=np.float64)
    gross_arr = np.array([p.gross_bp for p in pairs], dtype=np.float64)
    desk_arr = np.array([p.desk_net_bp for p in pairs], dtype=np.float64)
    tick_arr = np.array([p.tick_net_bp for p in pairs], dtype=np.float64)

    active_days_sorted = sorted(active_days_set)
    active_daily_desk = np.array([desk_by_day[d] for d in active_days_sorted], dtype=np.float64)

    ranked_days = sorted(eligible_days, key=lambda d: desk_by_day[d], reverse=True)
    best5_days = set(ranked_days[:5])
    daily_desk_ex_best5 = np.array(
        [desk_by_day[d] for d in eligible_days if d not in best5_days], dtype=np.float64
    )
    daily_desk_zeroed_best5 = np.array(
        [0.0 if d in best5_days else desk_by_day[d] for d in eligible_days], dtype=np.float64
    )
    pairs_ex_best5 = [p.desk_net_bp for p in pairs if p.planned.operation_date not in best5_days]

    elig_years = sorted({d.year for d in eligible_days})
    loyo_by_year = {
        str(yr): newey_west_t([desk_by_day[d] for d in eligible_days if d.year != yr])
        for yr in elig_years
    }
    loyo_min_yr = min(loyo_by_year, key=lambda y: loyo_by_year[y])
    loyo_max_yr = max(loyo_by_year, key=lambda y: loyo_by_year[y])

    n_sales = sum(1 for p in pairs if p.planned.direction == -1)
    lag_daily = max(math.floor(4.0 * (n_elig_days / 100.0) ** (2.0 / 9.0)), 2)

    stats: dict[str, Any] = {
        "window": window,
        "n_eligible_op_days": n_elig_days,
        "n_active_days": len(active_days_sorted),
        "n_pairs": n_pairs,
        "n_front_switch_pairs": sum(1 for p in pairs if p.planned.is_front_switch),
        "share_of_sales": n_sales / n_pairs if n_pairs else 0.0,
        "nw_lag_daily": lag_daily,
        "gross_bp_per_pair": float(gross_arr.mean()) if n_pairs else math.nan,
        "desk_net_bp_per_pair": float(desk_arr.mean()) if n_pairs else math.nan,
        "desk_net_bp_per_day": float(daily_desk.mean()),
        "desk_nw_t_daily": newey_west_t(daily_desk),
        "desk_net_usd_per_pair": float(desk_arr.mean() * USD_PER_BP_AT_DECISION)
        if n_pairs
        else math.nan,
        "desk_net_usd_per_day": float(daily_desk.mean() * USD_PER_BP_AT_DECISION),
        "desk_active_days_alt": {
            "n_active_days": len(active_days_sorted),
            "desk_net_bp_per_active_day": float(active_daily_desk.mean())
            if len(active_daily_desk)
            else math.nan,
            "desk_nw_t_active_days": newey_west_t(active_daily_desk),
        },
        "tick_v1_net_bp_per_pair": float(tick_arr.mean()) if n_pairs else math.nan,
        "tick_v1_net_bp_per_day": float(daily_tick.mean()),
        "tick_v1_nw_t_daily": newey_west_t(daily_tick),
        "tick_v1_nw_t_pair_alt": newey_west_t(tick_arr),
        "hit_rate_pair_desk_net": float(np.mean(desk_arr > 0.0)) if n_pairs else math.nan,
        "hit_rate_active_day_desk_net": float(np.mean(active_daily_desk > 0.0))
        if len(active_daily_desk)
        else math.nan,
        "ex_best_5_days": {
            "best_5_dates": [d.isoformat() for d in ranked_days[:5]],
            "desk_net_bp_per_day_drop5": float(daily_desk_ex_best5.mean()),
            "desk_net_bp_per_day_zeroed5_alt": float(daily_desk_zeroed_best5.mean()),
            "desk_net_bp_per_pair_ex_best5": float(np.mean(pairs_ex_best5))
            if pairs_ex_best5
            else math.nan,
            "n_pairs_ex_best5": len(pairs_ex_best5),
        },
        "leave_one_year_out": {
            "min_t": loyo_by_year[loyo_min_yr],
            "min_t_dropped_year": loyo_min_yr,
            "max_t": loyo_by_year[loyo_max_yr],
            "max_t_dropped_year": loyo_max_yr,
            "by_dropped_year": loyo_by_year,
        },
    }
    stats.update(_compute_split_diagnostics(pairs))
    stats.update(_compute_breakdown_diagnostics(pairs, eligible_days, desk_by_day, window))
    return stats


def _check_per_pair_post_exit_corruption(
    traded_pairs: Sequence[TradedPair],
    bars_by_root: Mapping[str, pd.DataFrame],
    desk_costs: Mapping[str, desk_cost.DeskCost],
    initial_audits: Mapping[str, OperationAudit],
) -> tuple[int, float, float, float]:
    """Corrupt all OHLC prices after each pair's exit and verify zero position or P&L change."""
    grouped_slices: dict[tuple[str, date], pd.DataFrame] = {}
    for root, df in bars_by_root.items():
        sd_dates = pd.to_datetime(df["session_date"]).dt.date
        for sd_val, grp in df.groupby(sd_dates, sort=False):
            if isinstance(sd_val, date):
                grouped_slices[(root, sd_val)] = grp

    max_gross = 0.0
    max_desk = 0.0
    max_tick = 0.0
    for tp in traded_pairs:
        plan = tp.planned
        relevant_dates = sorted({tp.entry_session_date, plan.operation_date})
        corrupted_subset: dict[str, pd.DataFrame] = {}
        for root in {plan.purchased_root, plan.hedge_root}:
            cat = pd.concat([grouped_slices[(root, d)] for d in relevant_dates], ignore_index=True)
            after_mask = cat["ts"] > tp.exit_bar_ts_utc
            if bool(after_mask.any()):
                cat.loc[after_mask, ["open", "high", "low", "close"]] = -999_999.0
            corrupted_subset[root] = cat

        sub_idx = index_bars(corrupted_subset, {plan.operation_date})
        sub_traded, _, _ = price_pairs([plan], sub_idx, desk_costs, initial_audits)
        if len(sub_traded) != 1 or sub_traded[0].planned != tp.planned:
            msg = f"Causality failure on {plan.operation_date} {plan.purchased_root}"
            raise AssertionError(msg)
        tp2 = sub_traded[0]
        if tp2.entry_session_date != tp.entry_session_date:
            msg = f"Causality entry shift on {plan.operation_date}"
            raise AssertionError(msg)
        max_gross = max(max_gross, abs(tp2.gross_bp - tp.gross_bp))
        max_desk = max(max_desk, abs(tp2.desk_net_bp - tp.desk_net_bp))
        max_tick = max(max_tick, abs(tp2.tick_net_bp - tp.tick_net_bp))
    return len(traded_pairs), max_gross, max_desk, max_tick


def _check_full_pipeline_nan_cutoffs(
    planned_pairs: Sequence[PlannedPair],
    traded_pairs: Sequence[TradedPair],
    bars_by_root: Mapping[str, pd.DataFrame],
    desk_costs: Mapping[str, desk_cost.DeskCost],
    initial_audits: Mapping[str, OperationAudit],
) -> list[dict[str, Any]]:
    """Corrupt full bar tables with NaN after multiple cutoffs and verify pre-cutoff invariance."""
    cutoffs = (
        pd.Timestamp("2011-12-31 23:59:59+00:00"),
        pd.Timestamp("2014-12-31 23:59:59+00:00"),
        pd.Timestamp("2020-06-30 23:59:59+00:00"),
        pd.Timestamp("2021-12-31 23:59:59+00:00"),
    )
    all_op_dates = {p.operation_date for p in planned_pairs}
    cutoff_results: list[dict[str, Any]] = []
    for cutoff in cutoffs:
        corrupted_full: dict[str, pd.DataFrame] = {}
        for root, df in bars_by_root.items():
            c_df = df.copy()
            c_df.loc[c_df["ts"] > cutoff, ["open", "high", "low", "close"]] = np.nan
            corrupted_full[root] = c_df
        c_idx = index_bars(corrupted_full, all_op_dates)
        c_traded, _, _ = price_pairs(planned_pairs, c_idx, desk_costs, initial_audits)
        before_orig = [p for p in traded_pairs if p.exit_bar_ts_utc <= cutoff]
        before_corr = [p for p in c_traded if p.exit_bar_ts_utc <= cutoff]
        if len(before_orig) != len(before_corr):
            msg = (
                f"Full-pipeline causality count mismatch at {cutoff}: "
                f"{len(before_orig)} vs {len(before_corr)}"
            )
            raise AssertionError(msg)
        for p1, p2 in zip(before_orig, before_corr, strict=True):
            if (
                p1.planned != p2.planned
                or p1.gross_bp != p2.gross_bp
                or p1.desk_net_bp != p2.desk_net_bp
                or p1.tick_net_bp != p2.tick_net_bp
            ):
                msg = f"Full-pipeline causality drift at {cutoff} on {p1.planned.operation_date}"
                raise AssertionError(msg)
        cutoff_results.append(
            {
                "cutoff_utc": cutoff.isoformat(),
                "n_pairs_verified": len(before_orig),
                "identical": True,
            }
        )
    return cutoff_results


def run_causality_self_check(
    planned_pairs: Sequence[PlannedPair],
    traded_pairs: Sequence[TradedPair],
    bars_by_root: Mapping[str, pd.DataFrame],
    desk_costs: Mapping[str, desk_cost.DeskCost],
    initial_audits: Mapping[str, OperationAudit],
) -> dict[str, Any]:
    """Verify strict causality by corrupting all prices after each pair's exit."""
    n_checked, max_gross, max_desk, max_tick = _check_per_pair_post_exit_corruption(
        traded_pairs, bars_by_root, desk_costs, initial_audits
    )
    cutoff_results = _check_full_pipeline_nan_cutoffs(
        planned_pairs, traded_pairs, bars_by_root, desk_costs, initial_audits
    )
    if max_gross != 0.0 or max_desk != 0.0 or max_tick != 0.0:
        msg = f"Non-zero causality diff: gross={max_gross}, desk={max_desk}, tick={max_tick}"
        raise AssertionError(msg)
    return {
        "passed": True,
        "n_pairs_individually_corrupted_after_exit": n_checked,
        "max_abs_diff_gross_bp": max_gross,
        "max_abs_diff_desk_net_bp": max_desk,
        "max_abs_diff_tick_net_bp": max_tick,
        "full_pipeline_nan_cutoffs": cutoff_results,
    }


def _trial_entries_for_window(st: Mapping[str, Any]) -> list[tuple[str, float, str, int, str, str]]:
    """Build metric tuples for one variant-window cell."""
    n_pairs = int(st["n_pairs"])
    n_days = int(st["n_eligible_op_days"])
    lag = st["nw_lag_daily"]
    ex5 = st["ex_best_5_days"]
    loyo = st["leave_one_year_out"]
    s820 = st["overnight_intraday_0820"]
    s859 = st["overnight_intraday_0859_amendment2"]
    return [
        ("gross_bp_per_pair", st["gross_bp_per_pair"], "bp", n_pairs, "desk-v1", "Gross per pair"),
        (
            "desk_net_bp_per_pair",
            st["desk_net_bp_per_pair"],
            "bp",
            n_pairs,
            "desk-v1",
            "USD 3k DV01 per leg, 4 orders",
        ),
        (
            "desk_net_bp_per_day",
            st["desk_net_bp_per_day"],
            "bp",
            n_days,
            "desk-v1",
            "Daily series of eligible op days, flat=0",
        ),
        ("desk_nw_t_daily", st["desk_nw_t_daily"], "t", n_days, "desk-v1", f"NW lag={lag}, flat=0"),
        (
            "tick_net_bp_per_pair",
            st["tick_v1_net_bp_per_pair"],
            "bp",
            n_pairs,
            "tick-v1",
            "1 tick + USD 2.50 RT both legs",
        ),
        (
            "tick_nw_t_daily",
            st["tick_v1_nw_t_daily"],
            "t",
            n_days,
            "tick-v1",
            f"NW lag={lag}, flat=0",
        ),
        (
            "desk_net_bp_per_day_ex_best5",
            ex5["desk_net_bp_per_day_drop5"],
            "bp",
            n_days - 5,
            "desk-v1",
            "Excluding 5 highest daily desk-net days",
        ),
        (
            "desk_net_bp_per_pair_ex_best5",
            ex5["desk_net_bp_per_pair_ex_best5"],
            "bp",
            int(ex5["n_pairs_ex_best5"]),
            "desk-v1",
            "Pairs excluding 5 best days",
        ),
        (
            "loyo_nw_t_min",
            loyo["min_t"],
            "t",
            n_days,
            "desk-v1",
            f"Drop {loyo['min_t_dropped_year']}",
        ),
        (
            "loyo_nw_t_max",
            loyo["max_t"],
            "t",
            n_days,
            "desk-v1",
            f"Drop {loyo['max_t_dropped_year']}",
        ),
        (
            "overnight_gross_share_0820",
            s820["overnight_gross_share"],
            "share",
            int(s820["n_obs"]),
            "desk-v1",
            "15:00 prev to 08:19 bar close (08:20 NY)",
        ),
        (
            "intraday_gross_share_0820",
            s820["intraday_gross_share"],
            "share",
            int(s820["n_obs"]),
            "desk-v1",
            "08:19 bar close (08:20 NY) to op exit",
        ),
        (
            "overnight_gross_share_0859",
            s859["overnight_gross_share"],
            "share",
            int(s859["n_obs"]),
            "desk-v1",
            "Amendment 2: 15:00 prev to 08:59 bar close",
        ),
        (
            "intraday_gross_share_0859",
            s859["intraday_gross_share"],
            "share",
            int(s859["n_obs"]),
            "desk-v1",
            "Amendment 2: 08:59 bar close to op exit",
        ),
    ]


def build_trial_records(
    results: Mapping[str, Any],
    script_sha256: str,
) -> list[dict[str, Any]]:
    """Build structured JSONL trial records for H1 and R1 across development and validation."""
    candidate_map = {"H1": "OPS-1/H1/base", "R1": "OPS-1/R1/long-end"}
    return [
        {
            "candidate_id": cand_id,
            "run_id": RUN_ID,
            "sample": sample,
            "metric": metric,
            "value": round(float(val), 6),
            "unit": unit,
            "n_obs": n_obs,
            "cost_id": cost_id,
            "code": script_sha256,
            "status": "ok",
            "note": note,
        }
        for var_key, cand_id in candidate_map.items()
        for sample in ("development", "validation")
        for metric, val, unit, n_obs, cost_id, note in _trial_entries_for_window(
            results[var_key][sample]
        )
    ]


def run_replication() -> dict[str, Any]:
    """Execute the full blind replication and write results.json and trials.jsonl."""
    script_path = Path(__file__).resolve()
    script_sha256 = hashlib.sha256(script_path.read_bytes()).hexdigest()

    ops_df = ops1.fed_tsy_ops()
    rolls_df = ops1.rolls()
    instruments_df = ops1.instruments()
    desk_costs = desk_cost.load(ops1.study_dir() / "desk_cost.toml")

    contracts = build_contract_lookup(rolls_df, instruments_df)
    initial_audits, planned_pairs, eligible_days = plan_operations_and_pairs(ops_df, contracts)

    bars_by_root = {root: ops1.bars_1m(root) for root in ROOTS}
    target_dates = {p.operation_date for p in planned_pairs}
    bars_idx = index_bars(bars_by_root, target_dates)

    traded_pairs, final_audits, dropped_marks = price_pairs(
        planned_pairs, bars_idx, desk_costs, initial_audits
    )

    audit_counts = Counter((a.status, a.reason) for a in final_audits.values())
    audit_summary = {
        "total_fed_tsy_ops_rows": len(ops_df),
        "total_audited_rows": len(final_audits),
        "all_rows_accounted_for": len(final_audits) == len(ops_df),
        "breakdown": [
            {"status": status, "reason": reason, "count": count}
            for (status, reason), count in sorted(audit_counts.items())
        ],
        "dropped_for_missing_marks": dropped_marks,
    }

    h1_pairs_by_win = {w: [p for p in traded_pairs if p.planned.window == w] for w in WINDOWS}
    r1_pairs_by_win = {
        w: [p for p in h1_pairs_by_win[w] if p.planned.purchased_root == "UB"] for w in WINDOWS
    }

    causality_report = run_causality_self_check(
        planned_pairs, traded_pairs, bars_by_root, desk_costs, initial_audits
    )

    results: dict[str, Any] = {
        "study": "OPS-1",
        "role": "blind_replicator",
        "agent": "agy",
        "run_id": RUN_ID,
        "code_sha256": script_sha256,
        "decision_size_dv01_usd": int(USD_PER_BP_AT_DECISION),
        "cost_models": {"decision": "desk-v1", "stress": "tick-v1"},
        "windows": {k: [v[0].isoformat(), v[1].isoformat()] for k, v in WINDOWS.items()},
        "operation_audit": audit_summary,
        "causality_self_check": causality_report,
        "H1": {w: compute_window_stats(h1_pairs_by_win[w], eligible_days[w], w) for w in WINDOWS},
        "R1": {w: compute_window_stats(r1_pairs_by_win[w], eligible_days[w], w) for w in WINDOWS},
    }

    results_path = OUT_DIR / "results.json"
    results_path.write_text(json.dumps(results, indent=2, sort_keys=False) + "\n", encoding="utf-8")

    trial_records = build_trial_records(results, script_sha256)
    trials_path = OUT_DIR / "trials.jsonl"
    trials_path.write_text(
        "\n".join(json.dumps(rec, sort_keys=False) for rec in trial_records) + "\n",
        encoding="utf-8",
    )

    return results


def main() -> None:
    """CLI entry point."""
    res = run_replication()
    for var in ("H1", "R1"):
        for win in ("development", "validation"):
            st = res[var][win]
            print(
                f"{var} [{win}] pairs={st['n_pairs']} "
                f"gross={st['gross_bp_per_pair']:.4f}bp "
                f"desk_net/pair={st['desk_net_bp_per_pair']:.4f}bp "
                f"desk_net/day={st['desk_net_bp_per_day']:.4f}bp "
                f"nw_t={st['desk_nw_t_daily']:.3f} "
                f"tick_net/pair={st['tick_v1_net_bp_per_pair']:.4f}bp "
                f"tick_t={st['tick_v1_nw_t_daily']:.3f}"
            )
    print(
        f"Audit: {res['operation_audit']['total_audited_rows']}/"
        f"{res['operation_audit']['total_fed_tsy_ops_rows']} ops accounted for; "
        f"Causality passed={res['causality_self_check']['passed']} "
        f"({res['causality_self_check']['n_pairs_individually_corrupted_after_exit']} pairs)"
    )


if __name__ == "__main__":
    main()
