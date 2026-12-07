"""Independent second screen of L0 batch 12 card J4 (EVCRV-1, Amendment 1).

Fades the first five minutes of curve steepening/flattening after 08:30 New York BLS releases
using 1-minute front-contract Treasury futures bars from the development-only extract
``data/studies/l0b11`` (2010-06-07..2018-12-31).

Timing convention (America/New_York):
    A 1-minute bar stamped at ``ts`` (UTC start) is known at its close ``ts + 1 minute``.
    Signal ``c5`` uses the close of the 08:29 bar to the close of the 08:35 bar (known at 08:36).
    Entry is the close of the 08:36 bar (known at 08:37); exit is the close of the 10:00 bar
    (11:30 bar for secondary Saa). Rolling thresholds use strictly prior release dates with
    defined, non-zero ``c5`` (Amendment 1).
"""

import argparse
import hashlib
import json
import math
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import norm
from scipy.stats import t as t_dist

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta.stats import NW_LAG, SUBPERIODS, nw_se, nw_t

type FloatArray = npt.NDArray[np.float64]

NY: Final = ZoneInfo("America/New_York")
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
DEV_YEARS: Final = ((DEV_END - DEV_START).days + 1) / 365.25
VAL_YEARS: Final = 4.0
DECISION_DV01_K: Final = 3.0
FEE_USD_PER_CONTRACT_RT: Final = 2.50
WARMUP_EVENTS: Final = 40
ZERO_TOL: Final = 1e-12
NFP_CPI_EVENTS: Final = frozenset({"empsit", "cpi"})
RUN_ID: Final = "agy-r0-20261207"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
OUT_DIR: Final = Path(__file__).resolve().parent

# Duration proxies (years): src/ustalpha/ta/engine.py plus ZT = 1.9 per batch 12 card rules.
DURATION: Final[dict[str, float]] = {
    "ZT": 1.9,
    "ZF": 4.4,
    "ZN": 6.3,
    "TN": 8.0,
    "ZB": 15.0,
    "UB": 22.0,
}

# USD per 1 price point of one CME Treasury futures contract.
USD_PER_POINT: Final[dict[str, float]] = {
    "ZT": 2000.0,
    "ZF": 1000.0,
    "ZN": 1000.0,
    "TN": 1000.0,
    "ZB": 1000.0,
    "UB": 1000.0,
}

# Historical CME minimum price ticks: ZT halved from 1/128 to 1/256 on 2019-01-14.
ZT_TICK_CHANGE_DATE: Final = date(2019, 1, 14)

# 15-minute impulse path offsets from entry (08:36) to 10:00 (+84m) and 11:30 (+174m).
PATH_OFFSETS_1000: Final[tuple[int, ...]] = (0, 15, 30, 45, 60, 75, 84)
PATH_OFFSETS_1130: Final[tuple[int, ...]] = (
    0,
    15,
    30,
    45,
    60,
    75,
    84,
    90,
    105,
    120,
    135,
    150,
    165,
    174,
)


def contract_tick(root: str, trade_date: date) -> float:
    """Return the CME minimum price tick (points) for ``root`` on ``trade_date``."""
    match root:
        case "ZT":
            return 1.0 / 256.0 if trade_date >= ZT_TICK_CHANGE_DATE else 1.0 / 128.0
        case "ZF":
            return 1.0 / 128.0
        case "ZN" | "TN":
            return 1.0 / 64.0
        case "ZB" | "UB":
            return 1.0 / 32.0
        case _:
            msg = f"unsupported root {root!r}"
            raise ValueError(msg)


def hm_to_tod(hm: tuple[int, int]) -> int:
    """Convert ``(hour, minute)`` to minutes since midnight."""
    return hm[0] * 60 + hm[1]


def tod_to_hm_str(tod: int) -> str:
    """Format minutes since midnight as ``HH:MM``."""
    return f"{tod // 60:02d}:{tod % 60:02d}"


def yield_change_bp(price_start: float, price_end: float, duration: float) -> float:
    """Approximate yield change in bp from ``price_start`` to ``price_end`` (+ = yield up)."""
    return -(price_end / price_start - 1.0) * 1e4 / duration


def stress_leg_cost_bp(root: str, entry_price: float, trade_date: date) -> float:
    """Stress cost (bp of yield) for one leg: 1 tick on ``trade_date`` + USD 2.50/contract RT."""
    tick = contract_tick(root, trade_date)
    fee_pts = FEE_USD_PER_CONTRACT_RT / USD_PER_POINT[root]
    return 1e4 * (tick + fee_pts) / (entry_price * DURATION[root])


@dataclass(frozen=True, slots=True, kw_only=True)
class VariantSpec:
    """Specification of one EVCRV-1 candidate variant."""

    key: str
    candidate_id: str
    label: str
    short_root: str
    long_root: str
    entry_hm: tuple[int, int] = (8, 36)
    exit_hm: tuple[int, int] = (10, 0)
    use_size_filter: bool = True
    nfp_cpi_only: bool = False
    nfp_cpi_own_history: bool = False
    is_secondary: bool = False


PRIMARY_SPEC: Final = VariantSpec(
    key="H1a",
    candidate_id="EVCRV-1/H1a/agy2s10s",
    label="H1a: 2s10s (ZN-ZT), 08:36->10:00, median-40 filter",
    short_root="ZT",
    long_root="ZN",
)

SECONDARY_SPECS: Final[tuple[VariantSpec, ...]] = (
    VariantSpec(
        key="Saa",
        candidate_id="EVCRV-1/Saa/agyexit1130",
        label="Saa: 2s10s (ZN-ZT), exit 11:30, median-40 filter",
        short_root="ZT",
        long_root="ZN",
        exit_hm=(11, 30),
        is_secondary=True,
    ),
    VariantSpec(
        key="Sba",
        candidate_id="EVCRV-1/Sba/agy5s30s",
        label="Sba: 5s30s (ZB-ZF), 08:36->10:00, median-40 filter",
        short_root="ZF",
        long_root="ZB",
        is_secondary=True,
    ),
    VariantSpec(
        key="Sca",
        candidate_id="EVCRV-1/Sca/agynofilter",
        label="Sca: 2s10s (ZN-ZT), 08:36->10:00, no size filter",
        short_root="ZT",
        long_root="ZN",
        use_size_filter=False,
        is_secondary=True,
    ),
    VariantSpec(
        key="Sda",
        candidate_id="EVCRV-1/Sda/agynfpcpi",
        label="Sda: 2s10s (ZN-ZT), NFP & CPI only, 08:36->10:00, median-40 filter",
        short_root="ZT",
        long_root="ZN",
        nfp_cpi_only=True,
        nfp_cpi_own_history=False,
        is_secondary=True,
    ),
)

ALL_SPECS: Final[tuple[VariantSpec, ...]] = (PRIMARY_SPEC, *SECONDARY_SPECS)


@dataclass(frozen=True, slots=True, kw_only=True)
class CalendarEvent:
    """One deduplicated 08:30 BLS release date in the development window."""

    release_date: date
    events: tuple[str, ...]

    @property
    def is_nfp_cpi(self) -> bool:
        """Whether NFP (``empsit``) or CPI (``cpi``) is released on this date."""
        return bool(NFP_CPI_EVENTS.intersection(self.events))


@dataclass(frozen=True, slots=True, kw_only=True)
class EventDecision:
    """Causal signal and decision state for one event date (known at 08:36 NY)."""

    release_date: date
    events: tuple[str, ...]
    c5_bp: float | None
    threshold_bp: float | None
    side: int  # +1 flattener, -1 steepener, 0 no trade
    decision_skip: str | None  # None if selected to trade


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeRecord:
    """One executed EVCRV-1 trade (kept in memory only; never serialized per row)."""

    release_date: date
    events: tuple[str, ...]
    c5_bp: float
    threshold_bp: float | None
    side: int
    gross_bp: float
    net_bp: float
    stress_net_bp: float
    level_dy_bp: float
    short_dy_bp: float
    long_dy_bp: float


@dataclass(frozen=True, slots=True, kw_only=True)
class VariantRun:
    """Full in-memory result of running one ``VariantSpec``."""

    spec: VariantSpec
    decisions: list[EventDecision]
    trades: list[TradeRecord]
    skips: dict[str, int]
    missing_leg_detail: dict[str, int]
    desk_rt_bp: float
    total_calendar_events: int
    impulse_path: list[dict[str, Any]]
    impulse_path_by_subperiod: dict[str, list[dict[str, Any]]]


# ---------------------------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------------------------


def load_calendar(data_dir: Path) -> list[CalendarEvent]:
    """Load and deduplicate ``calendars/us_bls_0830.csv`` inside the development span.

    Raises:
        ValueError: if any row has a release time other than 08:30 ET.
    """
    path = data_dir / "calendars" / "us_bls_0830.csv"
    df = pd.read_csv(path)
    times = set(df["time_et"].astype(str).str.strip())
    if times != {"08:30"}:
        msg = f"unexpected release times in {path}: {sorted(times)}"
        raise ValueError(msg)
    df = df.assign(release_date=pd.to_datetime(df["date"]).dt.date)
    in_dev = df.loc[
        (df["release_date"] >= DEV_START) & (df["release_date"] <= DEV_END)
    ].sort_values(["release_date", "event"], kind="stable")
    grouped: dict[date, list[str]] = {}
    for d, ev in zip(in_dev["release_date"], in_dev["event"], strict=True):
        grouped.setdefault(d, []).append(str(ev).strip())
    return [
        CalendarEvent(release_date=d, events=tuple(dict.fromkeys(evs)))
        for d, evs in sorted(grouped.items())
    ]


def load_rolls(data_dir: Path) -> dict[tuple[str, date], int]:
    """Load ``rolls.parquet`` mapping ``(root, session_date) -> front_id``."""
    df = pd.read_parquet(data_dir / "rolls.parquet")
    sd = pd.to_datetime(df["session_date"]).dt.date
    return {(str(r), d): int(fid) for r, d, fid in zip(df["root"], sd, df["front_id"], strict=True)}


def load_bars_ny(
    data_dir: Path,
    root: str,
    rolls: Mapping[tuple[str, date], int],
    *,
    release_dates: frozenset[date] | None = None,
) -> pd.DataFrame:
    """Load 1-minute front-contract bars for ``root`` with NY clock columns.

    Bars are stamped at their UTC start ``ts`` and known at ``ts + 1 minute``.
    Only on-day bars matching ``rolls[(root, session_date)]`` are kept.
    """
    path = data_dir / "bars_1m" / f"root={root}" / "part.parquet"
    df = pd.read_parquet(path)
    if str(df["ts"].dt.tz) != "UTC":
        msg = f"{root}: ts must be tz-aware UTC"
        raise ValueError(msg)
    sd = pd.to_datetime(df["session_date"]).dt.date
    df = df.assign(session_date=sd)
    df = df.loc[(df["session_date"] >= DEV_START) & (df["session_date"] <= DEV_END)]
    if release_dates is not None:
        df = df.loc[df["session_date"].isin(release_dates)]
    front_ids = [rolls.get((root, d), -1) for d in df["session_date"]]
    keep_front = df["instrument_id"].to_numpy(dtype=np.int64) == np.asarray(
        front_ids, dtype=np.int64
    )
    df = df.loc[keep_front].sort_values("ts", kind="stable").reset_index(drop=True)
    ts_ny = pd.DatetimeIndex(df["ts"]).tz_convert(NY)
    ny_dates = ts_ny.tz_localize(None).normalize().date
    on_day = ny_dates == df["session_date"].to_numpy(dtype=object)
    df = df.assign(
        ny_tod=(ts_ny.hour * 60 + ts_ny.minute).to_numpy(dtype=np.int64),
        on_day=on_day,
    )
    out = df.loc[df["on_day"]].reset_index(drop=True)
    if out.duplicated(subset=["session_date", "ny_tod"]).any():
        msg = f"{root}: duplicate (session_date, ny_tod) bars found"
        raise ValueError(msg)
    return out


def index_bars(df: pd.DataFrame) -> dict[tuple[date, int], tuple[float, int]]:
    """Index ``(session_date, ny_tod) -> (close, instrument_id)`` for O(1) lookup."""
    return {
        (d, int(tod)): (float(c), int(iid))
        for d, tod, c, iid in zip(
            df["session_date"],
            df["ny_tod"],
            df["close"],
            df["instrument_id"],
            strict=True,
        )
    }


def index_session_series(df: pd.DataFrame) -> dict[date, tuple[npt.NDArray[np.int64], FloatArray]]:
    """Index ``session_date -> (sorted ny_tod array, close array)`` for causal as-of path marks."""
    out: dict[date, tuple[npt.NDArray[np.int64], FloatArray]] = {}
    for d, grp in df.groupby("session_date", sort=False):
        assert isinstance(d, date)
        g = grp.sort_values("ny_tod", kind="stable")
        out[d] = (
            g["ny_tod"].to_numpy(dtype=np.int64),
            g["close"].to_numpy(dtype=np.float64),
        )
    return out


# ---------------------------------------------------------------------------------------------
# Pure signal, trade simulation, and impulse path
# ---------------------------------------------------------------------------------------------


def _extract_c5(
    d: date,
    short_lookup: Mapping[tuple[date, int], tuple[float, int]],
    long_lookup: Mapping[tuple[date, int], tuple[float, int]],
    spec: VariantSpec,
) -> tuple[float | None, str | None, list[str]]:
    """Compute ``c5`` for one release date using strictly 08:29 and 08:35 bars."""
    tod_0829 = hm_to_tod((8, 29))
    tod_0835 = hm_to_tod((8, 35))
    s29 = short_lookup.get((d, tod_0829))
    s35 = short_lookup.get((d, tod_0835))
    l29 = long_lookup.get((d, tod_0829))
    l35 = long_lookup.get((d, tod_0835))
    missing = [
        label
        for label, val in (
            (f"{spec.short_root}_0829", s29),
            (f"{spec.short_root}_0835", s35),
            (f"{spec.long_root}_0829", l29),
            (f"{spec.long_root}_0835", l35),
        )
        if val is None
    ]
    if missing or s29 is None or s35 is None or l29 is None or l35 is None:
        return None, "missing_signal_bar", missing
    if s29[1] != s35[1] or l29[1] != l35[1] or min(s29[0], s35[0], l29[0], l35[0]) <= 0.0:
        return None, "signal_contract_or_price_invalid", []
    dy_short = yield_change_bp(s29[0], s35[0], DURATION[spec.short_root])
    dy_long = yield_change_bp(l29[0], l35[0], DURATION[spec.long_root])
    c5 = dy_long - dy_short
    if abs(c5) <= ZERO_TOL:
        return 0.0, "zero_c5", []
    return c5, None, []


def _select_side(
    c5: float, history: Sequence[float], *, use_size_filter: bool
) -> tuple[int, float | None, str | None]:
    """Choose trade direction from ``c5`` and strictly prior ``history``."""
    if not use_size_filter:
        return (1 if c5 > 0.0 else -1), None, None
    if len(history) < WARMUP_EVENTS:
        return 0, None, "warmup_lt_40"
    threshold = float(np.median(history[-WARMUP_EVENTS:]))
    if abs(c5) < threshold:
        return 0, threshold, "below_threshold"
    return (1 if c5 > 0.0 else -1), threshold, None


def compute_decisions(
    events: Sequence[CalendarEvent],
    short_lookup: Mapping[tuple[date, int], tuple[float, int]],
    long_lookup: Mapping[tuple[date, int], tuple[float, int]],
    spec: VariantSpec,
) -> tuple[list[EventDecision], dict[str, int]]:
    """Compute strictly causal decisions (using only 08:29 and 08:35 bars) for each event date.

    Returns ``(decisions, missing_signal_leg_counts)``.
    """
    eval_events = [e for e in events if e.is_nfp_cpi] if spec.nfp_cpi_own_history else list(events)
    history: list[float] = []
    decisions: list[EventDecision] = []
    missing_detail: dict[str, int] = {}

    for ev in eval_events:
        d = ev.release_date
        keep_row = (not spec.nfp_cpi_only) or ev.is_nfp_cpi
        c5, err, missing_labels = _extract_c5(d, short_lookup, long_lookup, spec)
        if err is not None or c5 is None:
            if keep_row:
                for label in missing_labels:
                    missing_detail[label] = missing_detail.get(label, 0) + 1
                decisions.append(
                    EventDecision(
                        release_date=d,
                        events=ev.events,
                        c5_bp=c5,
                        threshold_bp=None,
                        side=0,
                        decision_skip=err,
                    )
                )
            continue

        # Strictly causal threshold: computed BEFORE appending current |c5| to history.
        side, threshold, skip_reason = _select_side(
            c5, history, use_size_filter=spec.use_size_filter
        )
        history.append(abs(c5))
        if keep_row:
            decisions.append(
                EventDecision(
                    release_date=d,
                    events=ev.events,
                    c5_bp=c5,
                    threshold_bp=threshold,
                    side=side,
                    decision_skip=skip_reason,
                )
            )

    return decisions, missing_detail


def _asof_close(
    series: tuple[npt.NDArray[np.int64], FloatArray] | None, target_tod: int
) -> float | None:
    if series is None:
        return None
    tods, closes = series
    idx = int(np.searchsorted(tods, target_tod, side="right")) - 1
    if idx < 0:
        return None
    return float(closes[idx])


def _compute_impulse_path(
    trades: Sequence[TradeRecord],
    *,
    short_lookup: Mapping[tuple[date, int], tuple[float, int]],
    long_lookup: Mapping[tuple[date, int], tuple[float, int]],
    short_series: Mapping[date, tuple[npt.NDArray[np.int64], FloatArray]],
    long_series: Mapping[date, tuple[npt.NDArray[np.int64], FloatArray]],
    spec: VariantSpec,
) -> list[dict[str, Any]]:
    entry_tod = hm_to_tod(spec.entry_hm)
    offsets = PATH_OFFSETS_1130 if spec.exit_hm == (11, 30) else PATH_OFFSETS_1000
    d_short = DURATION[spec.short_root]
    d_long = DURATION[spec.long_root]
    out: list[dict[str, Any]] = []
    for off in offsets:
        target_tod = entry_tod + off
        vals: list[float] = []
        exact_n = 0
        for tr in trades:
            d = tr.release_date
            se = short_lookup.get((d, entry_tod))
            le = long_lookup.get((d, entry_tod))
            if se is None or le is None:
                continue
            sx_exact = short_lookup.get((d, target_tod))
            lx_exact = long_lookup.get((d, target_tod))
            if sx_exact is not None and lx_exact is not None:
                exact_n += 1
                ps, pl = sx_exact[0], lx_exact[0]
            else:
                ps_opt = _asof_close(short_series.get(d), target_tod)
                pl_opt = _asof_close(long_series.get(d), target_tod)
                if ps_opt is None or pl_opt is None:
                    continue
                ps, pl = ps_opt, pl_opt
            dy_s = yield_change_bp(se[0], ps, d_short)
            dy_l = yield_change_bp(le[0], pl, d_long)
            vals.append(tr.side * (dy_s - dy_l))
        arr = np.asarray(vals, dtype=float)
        n = len(arr)
        mean = float(arr.mean()) if n > 0 else math.nan
        se_val = float(arr.std(ddof=1) / math.sqrt(n)) if n > 1 else math.nan
        out.append(
            {
                "offset_min": off,
                "clock_ny": tod_to_hm_str(target_tod),
                "n": n,
                "n_exact_bars": exact_n,
                "mean_gross_bp": _round_opt(mean),
                "se_bp": _round_opt(se_val),
                "ci95_lo_bp": _round_opt(mean - 1.96 * se_val) if math.isfinite(se_val) else None,
                "ci95_hi_bp": _round_opt(mean + 1.96 * se_val) if math.isfinite(se_val) else None,
            }
        )
    return out


def _execute_decision(
    dec: EventDecision,
    *,
    short_lookup: Mapping[tuple[date, int], tuple[float, int]],
    long_lookup: Mapping[tuple[date, int], tuple[float, int]],
    desk_rt: float,
    spec: VariantSpec,
) -> tuple[TradeRecord | None, str | None, list[str]]:
    """Fill one selected decision at entry and exit bars, returning trade or skip reason."""
    d = dec.release_date
    entry_tod = hm_to_tod(spec.entry_hm)
    exit_tod = hm_to_tod(spec.exit_hm)
    sig_tod = hm_to_tod((8, 35))

    s_en = short_lookup.get((d, entry_tod))
    l_en = long_lookup.get((d, entry_tod))
    if s_en is None or l_en is None:
        miss: list[str] = []
        if s_en is None:
            miss.append(f"{spec.short_root}_entry_{tod_to_hm_str(entry_tod)}")
        if l_en is None:
            miss.append(f"{spec.long_root}_entry_{tod_to_hm_str(entry_tod)}")
        return None, "missing_entry_bar", miss

    s_ex = short_lookup.get((d, exit_tod))
    l_ex = long_lookup.get((d, exit_tod))
    if s_ex is None or l_ex is None:
        miss_ex: list[str] = []
        if s_ex is None:
            miss_ex.append(f"{spec.short_root}_exit_{tod_to_hm_str(exit_tod)}")
        if l_ex is None:
            miss_ex.append(f"{spec.long_root}_exit_{tod_to_hm_str(exit_tod)}")
        return None, "missing_exit_bar", miss_ex

    s_sig = short_lookup[(d, sig_tod)]
    l_sig = long_lookup[(d, sig_tod)]
    if not (s_sig[1] == s_en[1] == s_ex[1] and l_sig[1] == l_en[1] == l_ex[1]):
        return None, "contract_mismatch", []

    dy_short = yield_change_bp(s_en[0], s_ex[0], DURATION[spec.short_root])
    dy_long = yield_change_bp(l_en[0], l_ex[0], DURATION[spec.long_root])
    # Flattener (side=+1): long long_root (-dy_long), short short_root (+dy_short).
    gross_bp = dec.side * (dy_short - dy_long)
    net_bp = gross_bp - desk_rt
    stress_rt = stress_leg_cost_bp(spec.short_root, s_en[0], d) + stress_leg_cost_bp(
        spec.long_root, l_en[0], d
    )
    assert dec.c5_bp is not None
    trade = TradeRecord(
        release_date=d,
        events=dec.events,
        c5_bp=dec.c5_bp,
        threshold_bp=dec.threshold_bp,
        side=dec.side,
        gross_bp=gross_bp,
        net_bp=net_bp,
        stress_net_bp=gross_bp - stress_rt,
        level_dy_bp=dy_long,
        short_dy_bp=dy_short,
        long_dy_bp=dy_long,
    )
    return trade, None, []


def run_variant(
    events: Sequence[CalendarEvent],
    bars_by_root: Mapping[str, pd.DataFrame],
    desk_models: Mapping[str, desk_cost.DeskCost],
    spec: VariantSpec,
) -> VariantRun:
    """Execute one EVCRV-1 variant from raw on-day bars and calendar events."""
    short_df = bars_by_root[spec.short_root]
    long_df = bars_by_root[spec.long_root]
    short_lookup = index_bars(short_df)
    long_lookup = index_bars(long_df)
    short_series = index_session_series(short_df)
    long_series = index_session_series(long_df)

    decisions, missing_detail = compute_decisions(events, short_lookup, long_lookup, spec)
    desk_rt = desk_models[spec.long_root].round_trip_bp(DECISION_DV01_K) + desk_models[
        spec.short_root
    ].round_trip_bp(DECISION_DV01_K)

    skips: dict[str, int] = {}
    trades: list[TradeRecord] = []

    for dec in decisions:
        if dec.decision_skip is not None:
            skips[dec.decision_skip] = skips.get(dec.decision_skip, 0) + 1
            continue
        trade, skip_reason, miss_labels = _execute_decision(
            dec,
            short_lookup=short_lookup,
            long_lookup=long_lookup,
            desk_rt=desk_rt,
            spec=spec,
        )
        if skip_reason is not None or trade is None:
            key = skip_reason or "execution_error"
            skips[key] = skips.get(key, 0) + 1
            for label in miss_labels:
                missing_detail[label] = missing_detail.get(label, 0) + 1
            continue
        trades.append(trade)

    total_cal = len(decisions)
    if len(trades) + sum(skips.values()) != total_cal:
        msg = f"{spec.key}: trade + skip count mismatch"
        raise RuntimeError(msg)

    path_all = _compute_impulse_path(
        trades,
        short_lookup=short_lookup,
        long_lookup=long_lookup,
        short_series=short_series,
        long_series=long_series,
        spec=spec,
    )
    path_sub = {
        sp_name: _compute_impulse_path(
            [t for t in trades if y0 <= t.release_date.year <= y1],
            short_lookup=short_lookup,
            long_lookup=long_lookup,
            short_series=short_series,
            long_series=long_series,
            spec=spec,
        )
        for sp_name, (y0, y1) in SUBPERIODS.items()
    }

    return VariantRun(
        spec=spec,
        decisions=decisions,
        trades=trades,
        skips=skips,
        missing_leg_detail=dict(sorted(missing_detail.items())),
        desk_rt_bp=desk_rt,
        total_calendar_events=total_cal,
        impulse_path=path_all,
        impulse_path_by_subperiod=path_sub,
    )


# ---------------------------------------------------------------------------------------------
# Statistics & aggregation
# ---------------------------------------------------------------------------------------------


def _round_opt(x: float | None, ndigits: int = 4) -> float | None:
    if x is None or not math.isfinite(x):
        return None
    return round(float(x), ndigits)


def ols_t(x: FloatArray) -> float:
    """Standard iid t-statistic of the mean; NaN under 2 observations."""
    n = len(x)
    if n < 2:
        return math.nan
    sd = float(x.std(ddof=1))
    return float(x.mean() / (sd / math.sqrt(n))) if sd > 0 else math.nan


def holm_adjust(p_values: Sequence[float]) -> list[float]:
    """Holm-Bonferroni step-down adjusted p-values (preserving input order)."""
    m = len(p_values)
    if m == 0:
        return []
    indexed = sorted(enumerate(p_values), key=lambda kv: (math.isnan(kv[1]), kv[1]))
    adj = [math.nan] * m
    running_max = 0.0
    valid_indices = [(i, p) for i, p in indexed if math.isfinite(p)]
    m_valid = len(valid_indices)
    for rank, (orig_idx, p) in enumerate(valid_indices):
        candidate = min(1.0, (m_valid - rank) * p)
        running_max = max(running_max, candidate)
        adj[orig_idx] = running_max
    return adj


def _slice_stats(trades: Sequence[TradeRecord]) -> dict[str, Any]:
    n = len(trades)
    if n == 0:
        return {
            "n": 0,
            "gross_mean_bp": None,
            "gross_nw_t": None,
            "net_mean_bp": None,
            "net_nw_t": None,
            "stress_net_mean_bp": None,
            "stress_net_nw_t": None,
            "hit_rate_net": None,
        }
    g = np.asarray([t.gross_bp for t in trades], dtype=float)
    net = np.asarray([t.net_bp for t in trades], dtype=float)
    st = np.asarray([t.stress_net_bp for t in trades], dtype=float)
    return {
        "n": n,
        "gross_mean_bp": _round_opt(float(g.mean())),
        "gross_nw_t": _round_opt(nw_t(g, lag=NW_LAG)),
        "net_mean_bp": _round_opt(float(net.mean())),
        "net_nw_t": _round_opt(nw_t(net, lag=NW_LAG)),
        "stress_net_mean_bp": _round_opt(float(st.mean())),
        "stress_net_nw_t": _round_opt(nw_t(st, lag=NW_LAG)),
        "hit_rate_net": _round_opt(float((net > 0.0).mean())),
    }


def _exposure_stats(trades: Sequence[TradeRecord], desk_rt_bp: float) -> dict[str, Any]:
    """Level exposure of trade P&L to long-leg yield changes (PROCESS 2c item 3)."""
    n = len(trades)
    if n < 5:
        return {
            "beta_to_level": None,
            "corr_with_level": None,
            "r_squared": None,
            "level_resid_net_mean_bp": None,
            "level_resid_net_nw_t": None,
        }
    g = np.asarray([t.gross_bp for t in trades], dtype=float)
    lvl = np.asarray([t.level_dy_bp for t in trades], dtype=float)
    x = np.column_stack([np.ones(n), lvl])
    coef, *_ = np.linalg.lstsq(x, g, rcond=None)
    beta = float(coef[1])
    corr = float(np.corrcoef(lvl, g)[0, 1]) if lvl.std(ddof=1) > 0 and g.std(ddof=1) > 0 else 0.0
    resid_net = (g - beta * lvl) - desk_rt_bp
    return {
        "beta_to_level": _round_opt(beta),
        "corr_with_level": _round_opt(corr),
        "r_squared": _round_opt(corr * corr),
        "level_resid_net_mean_bp": _round_opt(float(resid_net.mean())),
        "level_resid_net_nw_t": _round_opt(nw_t(resid_net, lag=NW_LAG)),
    }


def _concentration_stats(trades: Sequence[TradeRecord]) -> dict[str, Any]:
    """Top-5 share, best day share, leave-one-year-out, without-best-year, without-best-1%."""
    n = len(trades)
    if n == 0:
        return {}
    net = np.asarray([t.net_bp for t in trades], dtype=float)
    total_net = float(net.sum())
    desc = np.sort(net)[::-1]
    top5_sum = float(desc[: min(5, n)].sum())
    best_sum = float(desc[0])

    top5_share = top5_sum / total_net if total_net > 0 else math.nan
    best_share = best_sum / total_net if total_net > 0 else math.nan

    by_year_sum: dict[int, float] = {}
    for t in trades:
        y = t.release_date.year
        by_year_sum[y] = by_year_sum.get(y, 0.0) + t.net_bp
    best_year = max(by_year_sum, key=lambda y: by_year_sum[y])
    wo_best_yr = [t for t in trades if t.release_date.year != best_year]
    wo_best_yr_net = np.asarray([t.net_bp for t in wo_best_yr], dtype=float)

    k_1pct = max(1, math.ceil(0.01 * n))
    order_desc = np.argsort(-net, kind="stable")
    drop_mask = np.zeros(n, dtype=bool)
    drop_mask[order_desc[:k_1pct]] = True
    trimmed = net[~drop_mask]

    loyo: dict[str, dict[str, Any]] = {}
    for y in sorted(by_year_sum):
        rem = np.asarray([t.net_bp for t in trades if t.release_date.year != y], dtype=float)
        loyo[str(y)] = {
            "n": len(rem),
            "net_mean_bp": _round_opt(float(rem.mean())) if len(rem) > 0 else None,
            "net_nw_t": _round_opt(nw_t(rem, lag=NW_LAG)),
        }

    return {
        "total_net_bp": _round_opt(total_net),
        "top5_net_sum_bp": _round_opt(top5_sum),
        "top5_share_of_net": _round_opt(top5_share),
        "best_trade_net_bp": _round_opt(best_sum),
        "best_trade_share_of_net": _round_opt(best_share),
        "best_year": best_year,
        "best_year_total_net_bp": _round_opt(by_year_sum[best_year]),
        "without_best_year": {
            "dropped_year": best_year,
            "n": len(wo_best_yr),
            "net_mean_bp": (
                _round_opt(float(wo_best_yr_net.mean())) if len(wo_best_yr) > 0 else None
            ),
            "net_nw_t": _round_opt(nw_t(wo_best_yr_net, lag=NW_LAG)),
        },
        "without_best_1pct": {
            "n_dropped": k_1pct,
            "n": len(trimmed),
            "net_mean_bp": _round_opt(float(trimmed.mean())) if len(trimmed) > 0 else None,
            "net_nw_t": _round_opt(nw_t(trimmed, lag=NW_LAG)),
        },
        "leave_one_year_out": loyo,
    }


def summarize_variant(run: VariantRun) -> dict[str, Any]:
    """Build aggregate-only summary dictionary for one ``VariantRun``."""
    trades = run.trades
    n = len(trades)
    g = np.asarray([t.gross_bp for t in trades], dtype=float)
    net = np.asarray([t.net_bp for t in trades], dtype=float)
    st = np.asarray([t.stress_net_bp for t in trades], dtype=float)

    g_mean = float(g.mean()) if n > 0 else math.nan
    g_sd = float(g.std(ddof=1)) if n > 1 else math.nan
    g_nw_t = nw_t(g, lag=NW_LAG)
    g_ols_t = ols_t(g)

    n_mean = float(net.mean()) if n > 0 else math.nan
    n_sd = float(net.std(ddof=1)) if n > 1 else math.nan
    n_nw_se = nw_se(net, lag=NW_LAG)
    n_nw_t = nw_t(net, lag=NW_LAG)
    n_ols_t = ols_t(net)
    p_two_norm = float(2.0 * norm.sf(abs(n_nw_t))) if math.isfinite(n_nw_t) else math.nan
    p_one_norm = float(norm.sf(n_nw_t)) if math.isfinite(n_nw_t) else math.nan
    p_two_t = (
        float(2.0 * t_dist.sf(abs(n_nw_t), df=n - 1))
        if math.isfinite(n_nw_t) and n > 1
        else math.nan
    )

    st_mean = float(st.mean()) if n > 0 else math.nan
    st_nw_t = nw_t(st, lag=NW_LAG)
    gross_over_rt = g_mean / run.desk_rt_bp if run.desk_rt_bp > 0 else math.nan

    # Validation MDE (4-year validation window 2019-2022) at full development rate.
    trades_per_year = n / DEV_YEARS
    val_expected_n = VAL_YEARS * trades_per_year
    val_mde_bp = (
        2.0 * n_sd / math.sqrt(val_expected_n)
        if val_expected_n > 0 and math.isfinite(n_sd)
        else math.nan
    )
    val_mde_80pct_bp = (
        2.8016 * n_sd / math.sqrt(val_expected_n)
        if val_expected_n > 0 and math.isfinite(n_sd)
        else math.nan
    )

    # Also compute post-warmup projected count (since validation starts with full 40-event history).
    if trades and run.spec.use_size_filter:
        first_post_warmup = next(
            (
                dec.release_date
                for dec in run.decisions
                if dec.decision_skip != "warmup_lt_40"
                and dec.c5_bp is not None
                and abs(dec.c5_bp) > ZERO_TOL
            ),
            trades[0].release_date,
        )
        active_years = ((DEV_END - first_post_warmup).days + 1) / 365.25
        val_expected_n_post_warmup = (
            VAL_YEARS * (n / active_years) if active_years > 0 else math.nan
        )
        val_mde_post_warmup_bp = (
            2.0 * n_sd / math.sqrt(val_expected_n_post_warmup)
            if val_expected_n_post_warmup > 0 and math.isfinite(n_sd)
            else math.nan
        )
    else:
        active_years = DEV_YEARS
        val_expected_n_post_warmup = val_expected_n
        val_mde_post_warmup_bp = val_mde_bp

    subperiod_stats: dict[str, dict[str, Any]] = {}
    for sp_name, (y0, y1) in SUBPERIODS.items():
        subperiod_stats[sp_name] = _slice_stats(
            [t for t in trades if y0 <= t.release_date.year <= y1]
        )

    yearly_stats: dict[str, dict[str, Any]] = {}
    for y in range(DEV_START.year, DEV_END.year + 1):
        yearly_stats[str(y)] = _slice_stats([t for t in trades if t.release_date.year == y])

    by_release: dict[str, dict[str, Any]] = {}
    for code in ("empsit", "cpi", "ppi", "eci", "ximpim"):
        by_release[code] = _slice_stats([t for t in trades if code in t.events])

    n_sub_pos = sum(
        1
        for sp in subperiod_stats.values()
        if sp["net_mean_bp"] is not None and sp["net_mean_bp"] > 0.0
    )
    pos_2016_18 = (
        subperiod_stats["2016-18"]["net_mean_bp"] is not None
        and subperiod_stats["2016-18"]["net_mean_bp"] > 0.0
    )

    gate = {
        "net_nw_t_ge_2": bool(math.isfinite(n_nw_t) and n_nw_t >= 2.0),
        "subperiods_positive_count": n_sub_pos,
        "subperiods_ge_2_and_2016_18_pos": bool(n_sub_pos >= 2 and pos_2016_18),
        "gross_ge_3x_round_trip": bool(math.isfinite(gross_over_rt) and gross_over_rt >= 3.0),
        "val_mde_le_dev_net_mean": bool(
            math.isfinite(val_mde_bp) and math.isfinite(n_mean) and val_mde_bp <= n_mean
        ),
        "val_mde_le_dev_gross_mean": bool(
            math.isfinite(val_mde_bp) and math.isfinite(g_mean) and val_mde_bp <= g_mean
        ),
    }
    gate["all_pass"] = bool(
        gate["net_nw_t_ge_2"]
        and gate["subperiods_ge_2_and_2016_18_pos"]
        and gate["gross_ge_3x_round_trip"]
        and gate["val_mde_le_dev_net_mean"]
    )

    return {
        "key": run.spec.key,
        "candidate_id": run.spec.candidate_id,
        "label": run.spec.label,
        "short_root": run.spec.short_root,
        "long_root": run.spec.long_root,
        "entry_ny": tod_to_hm_str(hm_to_tod(run.spec.entry_hm)),
        "exit_ny": tod_to_hm_str(hm_to_tod(run.spec.exit_hm)),
        "decision_size_dv01_usd": int(DECISION_DV01_K * 1000),
        "total_calendar_events": run.total_calendar_events,
        "n": n,
        "trades_per_year": _round_opt(trades_per_year),
        "skips": run.skips,
        "missing_leg_detail": run.missing_leg_detail,
        "gross_mean_bp": _round_opt(g_mean),
        "gross_sd_bp": _round_opt(g_sd),
        "gross_ols_t": _round_opt(g_ols_t),
        "gross_nw_t": _round_opt(g_nw_t),
        "net_mean_bp": _round_opt(n_mean),
        "net_sd_bp": _round_opt(n_sd),
        "net_nw_se_bp": _round_opt(n_nw_se),
        "net_ols_t": _round_opt(n_ols_t),
        "net_nw_t": _round_opt(n_nw_t),
        "p_two_sided_norm": _round_opt(p_two_norm, 6),
        "p_one_sided_norm": _round_opt(p_one_norm, 6),
        "p_two_sided_t": _round_opt(p_two_t, 6),
        "stress_net_mean_bp": _round_opt(st_mean),
        "stress_net_nw_t": _round_opt(st_nw_t),
        "gross_over_round_trip": _round_opt(gross_over_rt),
        "hit_rate_gross": _round_opt(float((g > 0.0).mean())) if n > 0 else None,
        "hit_rate_net": _round_opt(float((net > 0.0).mean())) if n > 0 else None,
        "usd_per_trade_net": _round_opt(n_mean * 1000.0 * DECISION_DV01_K, 2),
        "usd_per_year_net": _round_opt(n_mean * 1000.0 * DECISION_DV01_K * trades_per_year, 2),
        "validation_mde": {
            "validation_years": VAL_YEARS,
            "dev_years": _round_opt(DEV_YEARS),
            "projected_n_full_dev_rate": _round_opt(val_expected_n, 2),
            "mde_2sd_bp": _round_opt(val_mde_bp),
            "mde_80pct_power_bp": _round_opt(val_mde_80pct_bp),
            "active_post_warmup_years": _round_opt(active_years),
            "projected_n_post_warmup_rate": _round_opt(val_expected_n_post_warmup, 2),
            "mde_2sd_post_warmup_bp": _round_opt(val_mde_post_warmup_bp),
        },
        "subperiods": subperiod_stats,
        "yearly": yearly_stats,
        "by_release": by_release,
        "concentration": _concentration_stats(trades),
        "exposure": _exposure_stats(trades, run.desk_rt_bp),
        "impulse_path": run.impulse_path,
        "impulse_path_by_subperiod": run.impulse_path_by_subperiod,
        "pass_gate": gate,
    }


# ---------------------------------------------------------------------------------------------
# Causality verification
# ---------------------------------------------------------------------------------------------


def corrupt_bars_after(
    bars_by_root: Mapping[str, pd.DataFrame],
    *,
    cutoff_hm: tuple[int, int],
    seed: int = 20261207,
) -> dict[str, pd.DataFrame]:
    """Return a copy of ``bars_by_root`` with all bars strictly after ``cutoff_hm`` corrupted."""
    rng = np.random.default_rng(seed)
    cutoff_tod = hm_to_tod(cutoff_hm)
    corrupted: dict[str, pd.DataFrame] = {}
    for root, df in bars_by_root.items():
        mask = df["ny_tod"].to_numpy(dtype=np.int64) > cutoff_tod
        n_bad = int(mask.sum())
        out = df.copy()
        if n_bad > 0:
            noise = rng.uniform(50.0, 250.0, size=n_bad)
            out.loc[mask, "open"] = noise
            out.loc[mask, "high"] = noise + 5.0
            out.loc[mask, "low"] = np.maximum(1.0, noise - 5.0)
            out.loc[mask, "close"] = noise
            out.loc[mask, "volume"] = rng.integers(1, 10000, size=n_bad)
        corrupted[root] = out
    return corrupted


def verify_causality(
    events: Sequence[CalendarEvent],
    bars_by_root: Mapping[str, pd.DataFrame],
    desk_models: Mapping[str, desk_cost.DeskCost],
    specs: Sequence[VariantSpec],
) -> dict[str, Any]:
    """Verify decisions are unchanged when bars after 08:36 (and after 08:35) are corrupted."""
    checks: dict[str, Any] = {}
    for label, cutoff in (("after_0836", (8, 36)), ("after_0835", (8, 35))):
        bad_bars = corrupt_bars_after(bars_by_root, cutoff_hm=cutoff)
        per_variant: dict[str, bool] = {}
        for spec in specs:
            clean_run = run_variant(events, bars_by_root, desk_models, spec)
            bad_run = run_variant(events, bad_bars, desk_models, spec)
            decisions_equal = clean_run.decisions == bad_run.decisions
            if cutoff == (8, 36):
                # Entry bars (08:36) are also untouched, so traded dates and sides must match too.
                clean_entries = [(t.release_date, t.side, t.c5_bp) for t in clean_run.trades]
                bad_entries = [(t.release_date, t.side, t.c5_bp) for t in bad_run.trades]
                per_variant[spec.key] = decisions_equal and (clean_entries == bad_entries)
            else:
                per_variant[spec.key] = decisions_equal
        checks[label] = {
            "cutoff_ny": tod_to_hm_str(hm_to_tod(cutoff)),
            "all_unchanged": all(per_variant.values()),
            "by_variant": per_variant,
        }
    return checks


# ---------------------------------------------------------------------------------------------
# Trials JSONL export
# ---------------------------------------------------------------------------------------------


def _script_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build_trial_records(
    summaries: Sequence[Mapping[str, Any]],
    *,
    code_hash: str,
) -> list[dict[str, Any]]:
    """Build structured ``trials.jsonl`` records matching ``research/signals/L0/trials.jsonl``."""
    records: list[dict[str, Any]] = []

    def add(
        cid: str,
        metric: str,
        value: float | None,
        *,
        unit: str,
        n_obs: int,
        note: str = "",
    ) -> None:
        ok = value is not None and math.isfinite(value)
        records.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": float(value) if ok else None,
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": code_hash,
                "status": "ok" if ok else "failed",
                "note": note if ok else (note or "undefined"),
            }
        )

    for s in summaries:
        cid = str(s["candidate_id"])
        n = int(s["n"])
        add(cid, "n", float(n), unit="count", n_obs=n)
        add(cid, "trades_per_year", s["trades_per_year"], unit="count", n_obs=n)
        add(cid, "gross_bp_per_trade", s["gross_mean_bp"], unit="bp", n_obs=n)
        add(cid, "net_bp_per_trade", s["net_mean_bp"], unit="bp", n_obs=n)
        add(cid, "sd_net_bp", s["net_sd_bp"], unit="bp", n_obs=n)
        add(cid, "gross_nw_t", s["gross_nw_t"], unit="t", n_obs=n)
        add(cid, "nw_t", s["net_nw_t"], unit="t", n_obs=n)
        add(cid, "stress_net_bp_per_trade", s["stress_net_mean_bp"], unit="bp", n_obs=n)
        add(cid, "stress_net_nw_t", s["stress_net_nw_t"], unit="t", n_obs=n)
        add(cid, "hit_rate_net", s["hit_rate_net"], unit="share", n_obs=n)
        add(cid, "gross_over_round_trip", s["gross_over_round_trip"], unit="ratio", n_obs=n)
        add(cid, "usd_per_trade_net", s["usd_per_trade_net"], unit="USD", n_obs=n)
        add(
            cid,
            "top5_share_net",
            s["concentration"].get("top5_share_of_net"),
            unit="share",
            n_obs=n,
        )
        wo_yr = s["concentration"].get("without_best_year", {})
        add(
            cid,
            "without_best_year_net_bp",
            wo_yr.get("net_mean_bp"),
            unit="bp",
            n_obs=int(wo_yr.get("n", 0)),
        )
        add(
            cid,
            "without_best_year_nw_t",
            wo_yr.get("net_nw_t"),
            unit="t",
            n_obs=int(wo_yr.get("n", 0)),
        )
        for sp_name, sp in s["subperiods"].items():
            sp_n = int(sp["n"])
            add(cid, f"sub_{sp_name}_n", float(sp_n), unit="count", n_obs=sp_n)
            add(cid, f"sub_{sp_name}_mean_gross_bp", sp["gross_mean_bp"], unit="bp", n_obs=sp_n)
            add(cid, f"sub_{sp_name}_mean_net_bp", sp["net_mean_bp"], unit="bp", n_obs=sp_n)
            add(cid, f"sub_{sp_name}_nw_t_net", sp["net_nw_t"], unit="t", n_obs=sp_n)
        vm = s["validation_mde"]
        add(
            cid,
            "val_2019-2022_expected_n",
            vm["projected_n_full_dev_rate"],
            unit="count",
            n_obs=n,
        )
        add(cid, "val_2019-2022_mde_bp", vm["mde_2sd_bp"], unit="bp", n_obs=n)
        if "holm_p_two_sided" in s:
            add(cid, "holm_p_two_sided", s["holm_p_two_sided"], unit="p", n_obs=n)
        gate = s["pass_gate"]
        add(cid, "rule_net_t_ge_2", float(gate["net_nw_t_ge_2"]), unit="pass", n_obs=n)
        add(
            cid,
            "rule_subperiods_ge_2_and_2016_18_pos",
            float(gate["subperiods_ge_2_and_2016_18_pos"]),
            unit="pass",
            n_obs=n,
        )
        add(
            cid,
            "rule_gross_ge_3x_round_trip",
            float(gate["gross_ge_3x_round_trip"]),
            unit="pass",
            n_obs=n,
        )
        add(
            cid,
            "rule_validation_mde_le_dev_mean",
            float(gate["val_mde_le_dev_net_mean"]),
            unit="pass",
            n_obs=n,
        )
        add(cid, "rule_all_pass", float(gate["all_pass"]), unit="pass", n_obs=n)
    return records


# ---------------------------------------------------------------------------------------------
# Full screen orchestration
# ---------------------------------------------------------------------------------------------


def run_screen(data_dir: Path, out_dir: Path, *, write_files: bool = True) -> dict[str, Any]:
    """Run the full EVCRV-1 Amendment 1 independent second screen."""
    events = load_calendar(data_dir)
    rolls = load_rolls(data_dir)
    rel_dates = frozenset(e.release_date for e in events)
    roots = ("ZT", "ZF", "ZN", "ZB")
    bars_by_root = {r: load_bars_ny(data_dir, r, rolls, release_dates=rel_dates) for r in roots}
    desk_models = desk_cost.load(data_dir / "desk_cost.toml")

    runs = [run_variant(events, bars_by_root, desk_models, spec) for spec in ALL_SPECS]
    summaries = [summarize_variant(r) for r in runs]

    # Holm-Bonferroni across the 4 secondaries (two-sided and one-sided).
    sec_indices = [i for i, spec in enumerate(ALL_SPECS) if spec.is_secondary]
    raw_p_two = [
        float(summaries[i]["p_two_sided_norm"])
        if summaries[i]["p_two_sided_norm"] is not None
        else math.nan
        for i in sec_indices
    ]
    raw_p_one = [
        float(summaries[i]["p_one_sided_norm"])
        if summaries[i]["p_one_sided_norm"] is not None
        else math.nan
        for i in sec_indices
    ]
    holm_two = holm_adjust(raw_p_two)
    holm_one = holm_adjust(raw_p_one)
    for idx, hp2, hp1 in zip(sec_indices, holm_two, holm_one, strict=True):
        summaries[idx]["holm_p_two_sided"] = _round_opt(hp2, 6)
        summaries[idx]["holm_p_one_sided"] = _round_opt(hp1, 6)
        summaries[idx]["holm_pass_05_two_sided"] = bool(math.isfinite(hp2) and hp2 <= 0.05)

    # Sensitivity checks (descriptive diagnostics; never alter the card verdict):
    # 1. Execution latency: entry 1 bar later (08:37 close instead of 08:36 close).
    h1a_delay_spec = VariantSpec(
        key="H1a_delay1m",
        candidate_id="EVCRV-1/H1a/agydelay0837",
        label="Diagnostic: H1a entry 1 bar later (08:37 -> 10:00)",
        short_root="ZT",
        long_root="ZN",
        entry_hm=(8, 37),
        exit_hm=(10, 0),
    )
    h1a_delay = summarize_variant(run_variant(events, bars_by_root, desk_models, h1a_delay_spec))

    # 2. Sda alternative threshold reading: 40-event median over NFP & CPI dates only.
    sda_own_spec = VariantSpec(
        key="Sda_own_history",
        candidate_id="EVCRV-1/Sda/agynfpcpihistory",
        label="Diagnostic: Sda with 40-event median over NFP & CPI dates only",
        short_root="ZT",
        long_root="ZN",
        nfp_cpi_only=True,
        nfp_cpi_own_history=True,
    )
    sda_own = summarize_variant(run_variant(events, bars_by_root, desk_models, sda_own_spec))

    causality = verify_causality(events, bars_by_root, desk_models, ALL_SPECS)

    # Check which calendar dates have missing ZN bars (extract-wide gaps).
    zn_dates = set(bars_by_root["ZN"]["session_date"])
    missing_zn_dates = sorted(str(e.release_date) for e in events if e.release_date not in zn_dates)

    payload: dict[str, Any] = {
        "card": "J4 EVCRV-1 (Amendment 1)",
        "run_id": RUN_ID,
        "sample": SAMPLE,
        "span": [str(DEV_START), str(DEV_END)],
        "cost_id": COST_ID,
        "decision_size_dv01_usd": int(DECISION_DV01_K * 1000),
        "stress_cost_definition": (
            "1 historical CME tick per leg on trade date (ZT 1/128 in 2010-18, ZF 1/128, "
            "ZN 1/64, ZB 1/32) + USD 2.50 per contract per round trip"
        ),
        "durations": {k: DURATION[k] for k in ("ZT", "ZF", "ZN", "ZB")},
        "nw_lags": NW_LAG,
        "calendar_summary": {
            "unique_dev_release_dates": len(events),
            "nfp_cpi_dev_dates": sum(1 for e in events if e.is_nfp_cpi),
            "missing_all_bars_dates": missing_zn_dates,
        },
        "variants": {s["key"]: s for s in summaries},
        "holm_secondaries": {
            summaries[i]["key"]: {
                "candidate_id": summaries[i]["candidate_id"],
                "n": summaries[i]["n"],
                "net_nw_t": summaries[i]["net_nw_t"],
                "p_two_sided": summaries[i]["p_two_sided_norm"],
                "holm_p_two_sided": summaries[i]["holm_p_two_sided"],
                "holm_pass_05_two_sided": summaries[i]["holm_pass_05_two_sided"],
                "p_one_sided": summaries[i]["p_one_sided_norm"],
                "holm_p_one_sided": summaries[i]["holm_p_one_sided"],
            }
            for i in sec_indices
        },
        "diagnostics": {
            "h1a_entry_0837": {
                "n": h1a_delay["n"],
                "gross_mean_bp": h1a_delay["gross_mean_bp"],
                "net_mean_bp": h1a_delay["net_mean_bp"],
                "net_nw_t": h1a_delay["net_nw_t"],
                "stress_net_mean_bp": h1a_delay["stress_net_mean_bp"],
                "gross_over_round_trip": h1a_delay["gross_over_round_trip"],
            },
            "sda_nfp_cpi_own_40_history": {
                "n": sda_own["n"],
                "skips": sda_own["skips"],
                "gross_mean_bp": sda_own["gross_mean_bp"],
                "gross_nw_t": sda_own["gross_nw_t"],
                "net_mean_bp": sda_own["net_mean_bp"],
                "net_nw_t": sda_own["net_nw_t"],
                "stress_net_mean_bp": sda_own["stress_net_mean_bp"],
                "gross_over_round_trip": sda_own["gross_over_round_trip"],
                "subperiods": sda_own["subperiods"],
            },
        },
        "causality": causality,
    }

    if write_files:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "results.json").write_text(json.dumps(payload, indent=2) + "\n")
        code_hash = _script_sha256(Path(__file__).resolve())
        trials = build_trial_records(summaries, code_hash=code_hash)
        lines = [json.dumps(r) for r in trials]
        (out_dir / "trials.jsonl").write_text("\n".join(lines) + "\n")

    return payload


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Parse CLI arguments."""
    p = argparse.ArgumentParser(description="EVCRV-1 Amendment 1 independent second screen.")
    p.add_argument("--data-dir", type=Path, default=DATA_DIR)
    p.add_argument("--out-dir", type=Path, default=OUT_DIR)
    p.add_argument("--dry-run", action="store_true", help="Compute without writing output files.")
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """CLI entry point."""
    args = parse_args(argv)
    payload = run_screen(args.data_dir, args.out_dir, write_files=not args.dry_run)
    for key, s in payload["variants"].items():
        print(
            f"{key:4s} n={s['n']:3d} gross={s['gross_mean_bp']:+.4f} "
            f"(nw_t={s['gross_nw_t']:+.2f}, {s['gross_over_round_trip']:.2f}x) "
            f"net={s['net_mean_bp']:+.4f} (nw_t={s['net_nw_t']:+.2f}) "
            f"stress={s['stress_net_mean_bp']:+.4f} "
            f"mde={s['validation_mde']['mde_2sd_bp']:.4f} "
            f"pass={s['pass_gate']['all_pass']}"
        )
    print("Causality:", payload["causality"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
