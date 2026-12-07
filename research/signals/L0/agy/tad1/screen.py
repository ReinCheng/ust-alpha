"""TAD-1 Phase 2: daily and weekly technical-analysis catalogue screen on CME Treasury futures.

Pre-registration: ``research/signals/L0/batch_2026-12-07_ta3.md`` (Card C, ``TAD-1``).
Frozen Phase-1 settings and adapter: ``settings.csv`` (148 settings: 78 daily, 70 weekly),
``PHASE1.md``, and ``daily_adapter.py`` (used unchanged along with ``src/ustalpha/ta/``).

Development sessions only (``2010-06-07..2018-12-31``; ``TN`` from ``2016-01-11``) read from
``USTALPHA_DATA_DIR`` (``data/studies/l0b10``). Decision contract: ``ZN``; replication contracts:
``ZF``, ``TN``, ``ZB``, ``UB``. Decision cost: ``desk-v1`` at USD 3k DV01 per order (loaded via
``ustalpha.eval.desk_cost``; cost parameters are never printed or written). Stress cost:
``tick-v1`` (one tick plus USD 2.50 per contract per round trip).

Run from the repository root with ``USTALPHA_DATA_DIR=data/studies/l0b10``::

    uv run --locked python research/signals/L0/agy/tad1/screen.py
"""

import argparse
import csv
import hashlib
import importlib.util
import json
import math
import os
import re
import sys
from collections.abc import Callable, Mapping, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import matplotlib
import numpy as np
import numpy.typing as npt
import pandas as pd
from numpy.lib.stride_tricks import sliding_window_view

from ustalpha.config import DATA_DIR
from ustalpha.ta import engine as eng
from ustalpha.ta import families_a
from ustalpha.ta import stats as tst
from ustalpha.ta.families_b import _core as fb_core
from ustalpha.ta.families_b import candles as fb_candles
from ustalpha.ta.families_b import levels as fb_levels
from ustalpha.ta.families_b import multitf as fb_multitf
from ustalpha.ta.families_b import patterns as fb_patterns
from ustalpha.ta.signals import state_machine

matplotlib.use("Agg")
import matplotlib.pyplot as plt

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT_DIR: Final = Path(__file__).resolve().parent
SETTINGS_PATH: Final = OUT_DIR / "settings.csv"
ROOTS: Final = ("ZF", "ZN", "TN", "ZB", "UB")
DECISION_ROOT: Final = "ZN"
RUN_ID: Final = "agy-r0-20261207"
SAMPLE: Final = "development"
COST_ID: Final = "desk-v1"
DECISION_K: Final = 3.0
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)

NW_LAG: Final = 10
DRAWS: Final = 2000
MEAN_BLOCK: Final = 10.0
SEED: Final = 20261207
ALPHA: Final = 0.05
FDR: Final = 0.10
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0

ROUND_STEP: Final = 0.50
ROUND_TARGET_TICKS: Final = 8
ROUND_MAX_BARS: Final = 6
ROUND_CONFIRM_TICKS: Final = 2
FIB_LOOKBACK: Final = 60
FIB_MIN_ATR: Final = 2.0
WEEKEND_GAP_HOLD: Final = 4
IB_SESSIONS: Final = 5
CANDIDATE_RE: Final = re.compile(r"^[A-Z0-9]+-[0-9A-Za-z]+/[A-Za-z0-9]+/[A-Za-z0-9_.-]+$")

SUBPERIODS: Final[tuple[tuple[str, int, int], ...]] = (
    ("2010-12", 2010, 2012),
    ("2013-15", 2013, 2015),
    ("2016-18", 2016, 2018),
)
FAMILY_ORDER: Final = (
    "trend",
    "oscillators",
    "volatility",
    "levels",
    "volume",
    "candlesticks",
    "patterns",
    "multi_timeframe",
)


def _load_daily_adapter() -> ModuleType:
    """Import sibling ``daily_adapter.py`` cleanly without mutating ``sys.path``."""
    name = "tad1_daily_adapter"
    if name in sys.modules:
        return sys.modules[name]
    path = OUT_DIR / "daily_adapter.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"could not load {path}"
        raise RuntimeError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


DA: Final = _load_daily_adapter()


@dataclass(frozen=True, slots=True, kw_only=True)
class SettingMeta:
    """One frozen row from ``settings.csv``."""

    setting_id: str
    family: str
    catalogue_id: str
    horizon: str
    max_hold: int
    duplicates_trend1: bool


def load_settings(path: Path = SETTINGS_PATH) -> tuple[SettingMeta, ...]:
    """Load and validate the 148 frozen settings from ``settings.csv``."""
    with path.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    out = tuple(
        SettingMeta(
            setting_id=r["setting_id"].strip(),
            family=r["family"].strip(),
            catalogue_id=r["catalogue_id"].strip(),
            horizon=r["horizon"].strip(),
            max_hold=int(r["max_hold"]),
            duplicates_trend1=r["duplicates_trend1"].strip().lower() == "true",
        )
        for r in rows
    )
    if len(out) != 148:
        msg = f"expected 148 frozen settings, found {len(out)}"
        raise ValueError(msg)
    return out


def candidate_id_for(setting_id: str, root: str) -> str:
    """Build ``TAD-1/<settingid>/<root>`` matching ``CANDIDATE_RE`` (non-alphanumerics stripped)."""
    cleaned = re.sub(r"[^A-Za-z0-9]", "", setting_id)
    cid = f"TAD-1/{cleaned}/{root}"
    if not CANDIDATE_RE.match(cid):
        msg = f"invalid candidate_id {cid!r}"
        raise ValueError(msg)
    return cid


def _is_last_weekday_of_month(d: date) -> bool:
    """True when ``d`` is the last weekday (Mon-Fri) of its calendar month (strictly causal)."""
    step = 3 if d.weekday() == 4 else 1
    return (d + timedelta(days=step)).month != d.month


def _iso_keys(dates: Sequence[date]) -> list[tuple[int, int]]:
    return [(int(iso[0]), int(iso[1])) for iso in (d.isocalendar() for d in dates)]


def _month_keys(dates: Sequence[date]) -> list[tuple[int, int]]:
    return [(d.year, d.month) for d in dates]


def _prior_period_ohlc(
    bars: pd.DataFrame, keys: Sequence[tuple[int, int]]
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Causal prior completed period (H, L, C) for each bar (NaN during the first period)."""
    n = len(bars)
    h = bars["high"].to_numpy(dtype=float)
    lo = bars["low"].to_numpy(dtype=float)
    c = bars["close"].to_numpy(dtype=float)
    ph = np.full(n, np.nan)
    pl = np.full(n, np.nan)
    pc = np.full(n, np.nan)
    prev_k: tuple[int, int] | None = None
    cur_h = cur_l = cur_c = math.nan
    last_h = last_l = last_c = math.nan
    for i, k in enumerate(keys):
        if prev_k is None:
            cur_h, cur_l, cur_c = float(h[i]), float(lo[i]), float(c[i])
            prev_k = k
        elif k != prev_k:
            last_h, last_l, last_c = cur_h, cur_l, cur_c
            cur_h, cur_l, cur_c = float(h[i]), float(lo[i]), float(c[i])
            prev_k = k
        else:
            cur_h = max(cur_h, float(h[i]))
            cur_l = min(cur_l, float(lo[i]))
            cur_c = float(c[i])
        ph[i], pl[i], pc[i] = last_h, last_l, last_c
    return ph, pl, pc


def _prior_month_ohlc_from_monthly(
    bars: pd.DataFrame, monthly_bars: pd.DataFrame
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Exact causal prior completed calendar month (H, L, C) aligned to daily or weekly bars."""
    m_keys = _month_keys(monthly_bars["session_date"].tolist())
    m_h = monthly_bars["high"].to_numpy(dtype=float)
    m_l = monthly_bars["low"].to_numpy(dtype=float)
    m_c = monthly_bars["close"].to_numpy(dtype=float)
    by_month = {
        k: (float(mh), float(ml), float(mc))
        for k, mh, ml, mc in zip(m_keys, m_h, m_l, m_c, strict=True)
    }
    sorted_m = sorted(by_month)
    n = len(bars)
    ph = np.full(n, np.nan)
    pl = np.full(n, np.nan)
    pc = np.full(n, np.nan)
    b_keys = _month_keys(bars["session_date"].tolist())
    ptr = -1
    for i, k in enumerate(b_keys):
        while ptr + 1 < len(sorted_m) and sorted_m[ptr + 1] < k:
            ptr += 1
        if ptr >= 0:
            ph[i], pl[i], pc[i] = by_month[sorted_m[ptr]]
    return ph, pl, pc


def build_weekly_value_area(
    raw: pd.DataFrame, market: Any
) -> dict[tuple[int, int], tuple[float, float]]:
    """Build causal weekly 70% Market Profile Value Area (VAL, VAH) from continuous-scaled 1m bars.

    Uses strictly one-minute bars of the front contract on marked sessions closing at or before
    15:00:00 New York, scaled by each session's causal ``scale_factor``.
    """
    daily = market.daily_bars
    if raw.empty or daily.empty:
        return {}
    meta = pd.DataFrame(
        {
            "session_date": daily["session_date"].to_numpy(dtype=object),
            "instrument_id": daily["front_instrument_id"].to_numpy(dtype=np.int64),
            "scale_factor": daily["scale_factor"].to_numpy(dtype=float),
        }
    )
    sd_raw = DA._as_date_array(raw["session_date"])
    work = pd.DataFrame(
        {
            "ts": pd.DatetimeIndex(raw["ts"]).as_unit("ns"),
            "session_date": sd_raw,
            "instrument_id": raw["instrument_id"].to_numpy(dtype=np.int64),
            "high": raw["high"].to_numpy(dtype=float),
            "low": raw["low"].to_numpy(dtype=float),
            "volume": raw["volume"].to_numpy(dtype=float),
        }
    )
    merged = work.merge(meta, on=["session_date", "instrument_id"], how="inner")
    if merged.empty:
        return {}
    ny = pd.DatetimeIndex(merged["ts"]).tz_convert(DA.NY)
    ny_day = np.asarray(ny.tz_localize(None).normalize().date, dtype=object)
    tod_start = np.asarray(ny.hour * 60 + ny.minute, dtype=np.int64)
    sd = merged["session_date"].to_numpy(dtype=object)
    keep = (ny_day < sd) | ((ny_day == sd) & (tod_start <= DA.MARK_BAR_START_MIN))
    sub = merged.loc[keep].copy()
    if sub.empty:
        return {}
    sf = sub["scale_factor"].to_numpy(dtype=float)
    iso = [d.isocalendar() for d in sub["session_date"].tolist()]
    sub = sub.assign(
        _low=sub["low"].to_numpy(dtype=float) * sf,
        _high=sub["high"].to_numpy(dtype=float) * sf,
        _iy=[int(x[0]) for x in iso],
        _iw=[int(x[1]) for x in iso],
    )
    out: dict[tuple[int, int], tuple[float, float]] = {}
    for (iy, iw), grp in sub.groupby(["_iy", "_iw"], sort=True):
        val, vah = fb_levels.value_area(
            grp["_low"].to_numpy(dtype=float),
            grp["_high"].to_numpy(dtype=float),
            grp["volume"].to_numpy(dtype=float),
            tick=float(market.tick),
            share=fb_levels.VALUE_AREA_SHARE,
        )
        out[int(iy), int(iw)] = (float(val), float(vah))
    return out


# ---------------------------------------------------------------------------------------------
# Family 4 (S01-S17 daily and weekly analogues) and Family 9 (X01-X03)
# ---------------------------------------------------------------------------------------------


def _s01_daily(bars: pd.DataFrame) -> FloatArray:
    """Weekly opening-range breakout: first session of week sets range; exit opposite or Friday."""
    dates: list[date] = bars["session_date"].tolist()
    h = bars["high"].to_numpy(dtype=float)
    lo = bars["low"].to_numpy(dtype=float)
    c = bars["close"].to_numpy(dtype=float)
    wks = _iso_keys(dates)
    out = np.zeros(len(bars), dtype=float)
    prev_wk: tuple[int, int] | None = None
    or_hi = or_lo = math.nan
    pos, entered = 0, False
    for i, (d, wk) in enumerate(zip(dates, wks, strict=True)):
        if wk != prev_wk:
            prev_wk = wk
            or_hi, or_lo = float(h[i]), float(lo[i])
            pos, entered = 0, False
            out[i] = 0.0
            continue
        if (pos == 1 and c[i] < or_lo) or (pos == -1 and c[i] > or_hi):
            pos = 0
        if not entered:
            if c[i] > or_hi:
                pos, entered = 1, True
            elif c[i] < or_lo:
                pos, entered = -1, True
        if d.weekday() == 4:
            pos = 0
        out[i] = float(pos)
    return out


def _s03_daily(bars: pd.DataFrame) -> FloatArray:
    """Monthly initial balance (first 5 sessions of month); exit back inside IB or month end."""
    dates: list[date] = bars["session_date"].tolist()
    h = bars["high"].to_numpy(dtype=float)
    lo = bars["low"].to_numpy(dtype=float)
    c = bars["close"].to_numpy(dtype=float)
    months = _month_keys(dates)
    out = np.zeros(len(bars), dtype=float)
    prev_m: tuple[int, int] | None = None
    count = 0
    ib_hi, ib_lo = -math.inf, math.inf
    pos, entered = 0, False
    for i, (d, m) in enumerate(zip(dates, months, strict=True)):
        if m != prev_m:
            prev_m = m
            count = 0
            ib_hi, ib_lo = -math.inf, math.inf
            pos, entered = 0, False
        count += 1
        if count <= IB_SESSIONS:
            ib_hi = max(ib_hi, float(h[i]))
            ib_lo = min(ib_lo, float(lo[i]))
            out[i] = 0.0
            continue
        if (pos == 1 and c[i] <= ib_hi) or (pos == -1 and c[i] >= ib_lo):
            pos = 0
        if not entered:
            if c[i] > ib_hi:
                pos, entered = 1, True
            elif c[i] < ib_lo:
                pos, entered = -1, True
        if _is_last_weekday_of_month(d):
            pos = 0
        out[i] = float(pos)
    return out


def _prior_breakout(c: FloatArray, ph: FloatArray, pl: FloatArray) -> FloatArray:
    """S04: close beyond prior completed period high/low; exit 25% back inside prior range."""
    out = np.zeros(len(c), dtype=float)
    pos = 0
    exit_lvl = math.nan
    for i in range(len(c)):
        hi, lo, px = float(ph[i]), float(pl[i]), float(c[i])
        if (pos == 1 and px < exit_lvl) or (pos == -1 and px > exit_lvl):
            pos = 0
        if not (math.isnan(hi) or math.isnan(lo)):
            rng = hi - lo
            if px > hi:
                pos, exit_lvl = 1, hi - 0.25 * rng
            elif px < lo:
                pos, exit_lvl = -1, lo + 0.25 * rng
        out[i] = float(pos)
    return out


def _prior_rejection(
    bars: pd.DataFrame,
    *,
    ph: FloatArray,
    pl: FloatArray,
    period_keys: Sequence[tuple[int, int]],
) -> FloatArray:
    """S05: excursion beyond prior period high/low then close back inside; exit at opposite."""
    h = bars["high"].to_numpy(dtype=float)
    lo = bars["low"].to_numpy(dtype=float)
    c = bars["close"].to_numpy(dtype=float)
    out = np.zeros(len(c), dtype=float)
    pos = 0
    tgt = math.nan
    arm_hi = arm_lo = False
    prev_k: tuple[int, int] | None = None
    for i, k in enumerate(period_keys):
        if k != prev_k:
            prev_k = k
            arm_hi = arm_lo = False
        if (pos == -1 and lo[i] <= tgt) or (pos == 1 and h[i] >= tgt):
            pos = 0
        hi_p, lo_p = float(ph[i]), float(pl[i])
        if not (math.isnan(hi_p) or math.isnan(lo_p)):
            arm_hi |= bool(h[i] > hi_p)
            arm_lo |= bool(lo[i] < lo_p)
            if arm_hi and c[i] < hi_p:
                pos, tgt, arm_hi = -1, lo_p, False
            elif arm_lo and c[i] > lo_p:
                pos, tgt, arm_lo = 1, hi_p, False
        out[i] = float(pos)
    return out


def _pivot_fade(
    h: FloatArray,
    lo: FloatArray,
    ph: FloatArray,
    pl: FloatArray,
    pc: FloatArray,
) -> FloatArray:
    """S07: floor pivots fade (touch R1/S1 without reaching P -> fade to P)."""
    out = np.zeros(len(h), dtype=float)
    pos = 0
    tgt = math.nan
    for i in range(len(h)):
        if (pos == 1 and h[i] >= tgt) or (pos == -1 and lo[i] <= tgt):
            pos = 0
        if pos == 0 and not (math.isnan(ph[i]) or math.isnan(pl[i]) or math.isnan(pc[i])):
            p = (float(ph[i]) + float(pl[i]) + float(pc[i])) / 3.0
            r1 = 2.0 * p - float(pl[i])
            s1 = 2.0 * p - float(ph[i])
            at_r1 = lo[i] <= r1 <= h[i] and lo[i] > p
            at_s1 = lo[i] <= s1 <= h[i] and h[i] < p
            if at_r1 and not at_s1:
                pos, tgt = -1, p
            elif at_s1 and not at_r1:
                pos, tgt = 1, p
        out[i] = float(pos)
    return out


def _pivot_breakout(c: FloatArray, ph: FloatArray, pl: FloatArray, pc: FloatArray) -> FloatArray:
    """S08: floor pivots breakout (close > R1 long / < S1 short; exit close back through P)."""
    out = np.zeros(len(c), dtype=float)
    pos = 0
    tgt = math.nan
    for i in range(len(c)):
        px = float(c[i])
        if (pos == 1 and px < tgt) or (pos == -1 and px > tgt):
            pos = 0
        if not (math.isnan(ph[i]) or math.isnan(pl[i]) or math.isnan(pc[i])):
            p = (float(ph[i]) + float(pl[i]) + float(pc[i])) / 3.0
            r1 = 2.0 * p - float(pl[i])
            s1 = 2.0 * p - float(ph[i])
            if px > r1:
                pos, tgt = 1, p
            elif px < s1:
                pos, tgt = -1, p
        out[i] = float(pos)
    return out


def _anchored_vwap(
    bars: pd.DataFrame, anchor_keys: Sequence[object]
) -> tuple[FloatArray, FloatArray]:
    """Causal anchored VWAP and volume-weighted sd resetting on each new ``anchor_keys`` group."""
    tp = (
        bars["high"].to_numpy(dtype=float)
        + bars["low"].to_numpy(dtype=float)
        + bars["close"].to_numpy(dtype=float)
    ) / 3.0
    vol = bars["volume"].to_numpy(dtype=float)
    n = len(bars)
    vwap = np.full(n, np.nan)
    sd = np.full(n, np.nan)
    prev_k: object = None
    cv = cpv = cp2v = 0.0
    for i, k in enumerate(anchor_keys):
        if k != prev_k:
            prev_k = k
            cv = cpv = cp2v = 0.0
        v_i = float(vol[i])
        p_i = float(tp[i])
        cv += v_i
        cpv += p_i * v_i
        cp2v += p_i * p_i * v_i
        if cv > 0.0:
            m = cpv / cv
            var = max(cp2v / cv - m * m, 0.0)
            vwap[i] = m
            sd[i] = math.sqrt(var)
    return vwap, sd


def _vwap_trend(c: FloatArray, vwap: FloatArray) -> FloatArray:
    """S09: long above anchored VWAP, short below (tie keeps side)."""
    out = np.zeros(len(c), dtype=float)
    pos = 0
    for i in range(len(c)):
        m = float(vwap[i])
        if not math.isnan(m):
            if c[i] > m:
                pos = 1
            elif c[i] < m:
                pos = -1
        out[i] = float(pos)
    return out


def _vwap_band_fade(c: FloatArray, vwap: FloatArray, sd: FloatArray) -> FloatArray:
    """S10: fade close beyond anchored VWAP +/- 2 sd; exit close at or through VWAP."""
    out = np.zeros(len(c), dtype=float)
    pos = 0
    for i in range(len(c)):
        m, s, px = float(vwap[i]), float(sd[i]), float(c[i])
        if not math.isnan(m):
            if (pos == 1 and px >= m) or (pos == -1 and px <= m):
                pos = 0
            if s > 0.0 and px > m + 2.0 * s:
                pos = -1
            elif s > 0.0 and px < m - 2.0 * s:
                pos = 1
        out[i] = float(pos)
    return out


def _round_touch_fade(
    bars: pd.DataFrame, tick: float, reset_keys: Sequence[tuple[int, int]], *, is_weekly: bool
) -> FloatArray:
    """S11: round-number (0.50 pt) first-touch fade on raw front prices (literal 8-tick exit)."""
    step = round(ROUND_STEP / tick)
    hi_t = np.rint(bars["raw_high"].to_numpy(dtype=float) / tick).astype(np.int64)
    lo_t = np.rint(bars["raw_low"].to_numpy(dtype=float) / tick).astype(np.int64)
    c_t = np.rint(bars["raw_close"].to_numpy(dtype=float) / tick).astype(np.int64)
    inst = bars["front_instrument_id"].to_numpy(dtype=np.int64)
    mid_roll = (
        bars["period_has_roll"].to_numpy(dtype=bool)
        if is_weekly and "period_has_roll" in bars.columns
        else np.zeros(len(bars), dtype=bool)
    )
    out = np.zeros(len(bars), dtype=float)
    touched: set[int] = set()
    prev_k: tuple[int, int] | None = None
    pos = level = held = 0
    for i, k in enumerate(reset_keys):
        if k != prev_k:
            prev_k = k
            touched = set()
        switched = (i > 0 and inst[i] != inst[i - 1]) or bool(mid_roll[i])
        if switched:
            pos = held = 0
            touched = set()
            out[i] = 0.0
            continue
        if pos != 0:
            held += 1
            if abs(int(c_t[i]) - level) >= ROUND_TARGET_TICKS or held >= ROUND_MAX_BARS:
                pos = 0
        if i == 0:
            out[i] = 0.0
            continue
        prev = int(c_t[i - 1])
        first = -(-int(lo_t[i]) // step) * step
        fresh = [lvl for lvl in range(first, int(hi_t[i]) + 1, step) if lvl not in touched]
        touched.update(fresh)
        fresh = [lvl for lvl in fresh if lvl != prev]
        if pos == 0 and fresh:
            level = min(fresh, key=lambda lvl: abs(lvl - prev))
            pos, held = (-1 if prev < level else 1), 0
        out[i] = float(pos)
    return out


def _round_break_follow(bars: pd.DataFrame, tick: float, *, is_weekly: bool) -> FloatArray:
    """S12: round-number (0.50 pt) breakout follow by >= 2 ticks on raw front prices."""
    step = round(ROUND_STEP / tick)
    m = ROUND_CONFIRM_TICKS
    c_t = np.rint(bars["raw_close"].to_numpy(dtype=float) / tick).astype(np.int64)
    inst = bars["front_instrument_id"].to_numpy(dtype=np.int64)
    mid_roll = (
        bars["period_has_roll"].to_numpy(dtype=bool)
        if is_weekly and "period_has_roll" in bars.columns
        else np.zeros(len(bars), dtype=bool)
    )
    rem = c_t % step
    defined = (rem >= m) & ((step - rem) >= m)
    cell = c_t // step
    out = np.zeros(len(bars), dtype=float)
    pos = level = 0
    last_cell: int | None = None
    for i in range(len(bars)):
        switched = (i > 0 and inst[i] != inst[i - 1]) or bool(mid_roll[i])
        if switched:
            pos = 0
            last_cell = int(cell[i]) if (defined[i] and not mid_roll[i]) else None
            out[i] = 0.0
            continue
        ci = int(c_t[i])
        if (pos == 1 and ci < level) or (pos == -1 and ci > level):
            pos = 0
        if defined[i]:
            k = int(cell[i])
            if last_cell is not None:
                if k > last_cell:
                    pos, level = 1, k * step
                elif k < last_cell:
                    pos, level = -1, (k + 1) * step
            last_cell = k
        out[i] = float(pos)
    return out


def _s13_daily(
    bars: pd.DataFrame, weekly_va: Mapping[tuple[int, int], tuple[float, float]]
) -> FloatArray:
    """Weekly Market Profile 80% rule: week opens outside prior VA, 2 daily closes inside."""
    o = bars["open"].to_numpy(dtype=float)
    h = bars["high"].to_numpy(dtype=float)
    lo = bars["low"].to_numpy(dtype=float)
    c = bars["close"].to_numpy(dtype=float)
    wks = _iso_keys(bars["session_date"].tolist())
    out = np.zeros(len(bars), dtype=float)
    prev_wk: tuple[int, int] | None = None
    prior_va: tuple[float, float] | None = None
    wk_side = 0
    wk_run = 0
    wk_entered = False
    wk_val = wk_vah = math.nan
    pos = 0
    act_val = act_vah = math.nan
    for i, wk in enumerate(wks):
        if wk != prev_wk:
            if prev_wk is not None:
                prior_va = weekly_va.get(prev_wk)
            prev_wk = wk
            wk_side, wk_run, wk_entered = 0, 0, False
            if prior_va is not None and not (math.isnan(prior_va[0]) or math.isnan(prior_va[1])):
                wk_val, wk_vah = prior_va
                wk_side = 1 if o[i] > wk_vah else (-1 if o[i] < wk_val else 0)
        if (pos == -1 and (lo[i] <= act_val or c[i] > act_vah)) or (
            pos == 1 and (h[i] >= act_vah or c[i] < act_val)
        ):
            pos = 0
        if wk_side != 0:
            wk_run = wk_run + 1 if wk_val <= c[i] <= wk_vah else 0
            if pos == 0 and not wk_entered and wk_run >= 2:
                pos, wk_entered = -wk_side, True
                act_val, act_vah = wk_val, wk_vah
        out[i] = float(pos)
    return out


def _s14_daily(
    bars: pd.DataFrame, weekly_va: Mapping[tuple[int, int], tuple[float, float]]
) -> FloatArray:
    """Weekly value-area open-outside follow: week opens and closes outside prior VA."""
    o = bars["open"].to_numpy(dtype=float)
    c = bars["close"].to_numpy(dtype=float)
    wks = _iso_keys(bars["session_date"].tolist())
    out = np.zeros(len(bars), dtype=float)
    prev_wk: tuple[int, int] | None = None
    prior_va: tuple[float, float] | None = None
    pos = 0
    act_val = act_vah = math.nan
    for i, wk in enumerate(wks):
        is_new_wk = wk != prev_wk
        if is_new_wk:
            if prev_wk is not None:
                prior_va = weekly_va.get(prev_wk)
            prev_wk = wk
        if pos != 0:
            still_out = (pos == 1 and c[i] > act_vah) or (pos == -1 and c[i] < act_val)
            if not still_out:
                pos = 0
        if is_new_wk and prior_va is not None:
            val, vah = prior_va
            if not (math.isnan(val) or math.isnan(vah)):
                side = 1 if o[i] > vah else (-1 if o[i] < val else 0)
                if side == 1 and c[i] > vah:
                    pos, act_val, act_vah = 1, val, vah
                elif side == -1 and c[i] < val:
                    pos, act_val, act_vah = -1, val, vah
        out[i] = float(pos)
    return out


def _s15_daily(bars: pd.DataFrame) -> FloatArray:
    """Weekend gap fade: Monday open vs prior Friday close; exit touching prior close or Friday."""
    dates: list[date] = bars["session_date"].tolist()
    o = bars["open"].to_numpy(dtype=float)
    h = bars["high"].to_numpy(dtype=float)
    lo = bars["low"].to_numpy(dtype=float)
    c = bars["close"].to_numpy(dtype=float)
    wks = _iso_keys(dates)
    out = np.zeros(len(bars), dtype=float)
    prev_wk: tuple[int, int] | None = None
    pos = held = 0
    tgt_pc = math.nan
    for i, (d, wk) in enumerate(zip(dates, wks, strict=True)):
        if wk != prev_wk:
            had_prev = prev_wk is not None
            prev_wk = wk
            pos = held = 0
            if had_prev:
                pc = float(c[i - 1])
                side = -1 if o[i] > pc else (1 if o[i] < pc else 0)
                filled = (
                    (lo[i] <= pc <= h[i])
                    or (side == -1 and c[i] <= pc)
                    or (side == 1 and c[i] >= pc)
                )
                if side != 0 and not filled:
                    pos, tgt_pc, held = side, pc, 0
            out[i] = float(pos)
            continue
        if pos != 0:
            held += 1
            filled = (
                (lo[i] <= tgt_pc <= h[i])
                or (pos == -1 and c[i] <= tgt_pc)
                or (pos == 1 and c[i] >= tgt_pc)
            )
            if filled or held >= WEEKEND_GAP_HOLD or d.weekday() == 4:
                pos = 0
        out[i] = float(pos)
    return out


def _s16_fib(bars: pd.DataFrame) -> FloatArray:
    """S16: 60-bar Fibonacci pullback (>= 2x ATR(14), 38.2-61.8% zone, 78.6% invalidation)."""
    o = bars["open"].to_numpy(dtype=float)
    h = bars["high"].to_numpy(dtype=float)
    lo = bars["low"].to_numpy(dtype=float)
    c = bars["close"].to_numpy(dtype=float)
    n = len(c)
    out = np.zeros(n, dtype=float)
    if n <= FIB_LOOKBACK:
        return out
    atr = fb_core.wilder_atr(bars, 14).to_numpy(dtype=float)
    win_h = sliding_window_view(h, FIB_LOOKBACK)[:-1]
    win_l = sliding_window_view(lo, FIB_LOOKBACK)[:-1]
    arg_h = np.argmax(win_h, axis=1)
    arg_l = np.argmin(win_l, axis=1)
    swing_h = win_h[np.arange(len(arg_h)), arg_h]
    swing_l = win_l[np.arange(len(arg_l)), arg_l]
    pos = 0
    tgt = stop = 0.0
    for i in range(n):
        if (pos == 1 and (h[i] >= tgt or c[i] <= stop)) or (
            pos == -1 and (lo[i] <= tgt or c[i] >= stop)
        ):
            pos = 0
        if pos == 0 and i >= FIB_LOOKBACK and not np.isnan(atr[i - 1]):
            r = i - FIB_LOOKBACK
            hh, ll = float(swing_h[r]), float(swing_l[r])
            rng = hh - ll
            if rng > 0.0 and rng >= FIB_MIN_ATR * float(atr[i - 1]):
                a_h, a_l = int(arg_h[r]) + r, int(arg_l[r]) + r
                if a_l < a_h:
                    deepest = float(lo[a_h + 1 : i + 1].min())
                    if (
                        hh - 0.618 * rng <= lo[i] <= hh - 0.382 * rng
                        and deepest >= hh - 0.618 * rng
                        and h[i] < hh
                        and c[i] > o[i]
                    ):
                        pos, tgt, stop = 1, hh, hh - 0.786 * rng
                elif a_h < a_l:
                    highest = float(h[a_l + 1 : i + 1].max())
                    if (
                        ll + 0.382 * rng <= h[i] <= ll + 0.618 * rng
                        and highest <= ll + 0.618 * rng
                        and lo[i] > ll
                        and c[i] < o[i]
                    ):
                        pos, tgt, stop = -1, ll, ll + 0.786 * rng
        out[i] = float(pos)
    return out


def _s17_52w(bars: pd.DataFrame, entry_n: int, exit_n: int) -> FloatArray:
    """S17: 52-week high/low Donchian breakout (252/20 daily, 52/12 weekly)."""
    c = bars["close"].to_numpy(dtype=float)
    hi_in = bars["high"].rolling(entry_n, min_periods=entry_n).max().shift(1).to_numpy(dtype=float)
    lo_in = bars["low"].rolling(entry_n, min_periods=entry_n).min().shift(1).to_numpy(dtype=float)
    lo_out = bars["low"].rolling(exit_n, min_periods=exit_n).min().shift(1).to_numpy(dtype=float)
    hi_out = bars["high"].rolling(exit_n, min_periods=exit_n).max().shift(1).to_numpy(dtype=float)
    with np.errstate(invalid="ignore"):
        return np.asarray(state_machine(c > hi_in, c < lo_in, c < lo_out, c > hi_out), dtype=float)


def _x01_rule(lower: pd.DataFrame, higher: pd.DataFrame) -> FloatArray:
    """X01: higher-TF SMA(20) trend + lower-TF RSI(2) 10/90 pullback; exit lower-TF SMA(5)."""
    close = lower["close"].astype(float)
    trend = fb_multitf.higher_tf(pd.DatetimeIndex(lower.index), higher, 20)
    r2 = fb_core.rsi(close, 2).to_numpy(dtype=float)
    m5 = fb_core.sma(close, 5).to_numpy(dtype=float)
    c = close.to_numpy(dtype=float)
    with np.errstate(invalid="ignore"):
        tgt = fb_multitf.entry_exit(
            (trend > 0) & (r2 < 10), (trend < 0) & (r2 > 90), c > m5, c < m5
        )
    return tgt.astype(float)


def _x02_rule(lower: pd.DataFrame, higher: pd.DataFrame) -> FloatArray:
    """X02: higher-TF SMA(20) trend + lower-TF Donchian(20/10) breakout."""
    trend = fb_multitf.higher_tf(pd.DatetimeIndex(lower.index), higher, 20)
    c = lower["close"].to_numpy(dtype=float)
    hi20 = lower["high"].rolling(20, min_periods=20).max().shift(1).to_numpy(dtype=float)
    lo20 = lower["low"].rolling(20, min_periods=20).min().shift(1).to_numpy(dtype=float)
    lo10 = lower["low"].rolling(10, min_periods=10).min().shift(1).to_numpy(dtype=float)
    hi10 = lower["high"].rolling(10, min_periods=10).max().shift(1).to_numpy(dtype=float)
    with np.errstate(invalid="ignore"):
        tgt = fb_multitf.entry_exit(
            (trend > 0) & (c > hi20), (trend < 0) & (c < lo20), c < lo10, c > hi10
        )
    return tgt.astype(float)


def _x03_daily(daily: pd.DataFrame, weekly: pd.DataFrame, monthly: pd.DataFrame) -> FloatArray:
    """X03: C vs SMA(20) aligned across daily, completed weekly, and completed monthly bars."""
    idx = pd.DatetimeIndex(daily.index)
    sd = fb_multitf.sma_side(daily, 20).to_numpy(dtype=float)
    sw = fb_multitf.higher_tf(idx, weekly, 20)
    sm = fb_multitf.higher_tf(idx, monthly, 20)
    agree = (sd == sw) & (sd == sm) & (sd != 0.0)
    return np.where(agree, sd, 0.0).astype(float)


type _CustomFn = Callable[[Any, Mapping[tuple[int, int], tuple[float, float]]], FloatArray]


def _prior_for_bars(
    bars: pd.DataFrame, monthly_bars: pd.DataFrame, *, monthly: bool
) -> tuple[FloatArray, FloatArray, FloatArray, list[tuple[int, int]]]:
    if monthly:
        ph, pl, pc = _prior_month_ohlc_from_monthly(bars, monthly_bars)
        return ph, pl, pc, _month_keys(bars["session_date"].tolist())
    keys = _iso_keys(bars["session_date"].tolist())
    ph, pl, pc = _prior_period_ohlc(bars, keys)
    return ph, pl, pc, keys


def _s04_for(m: Any, *, weekly: bool, monthly_lvl: bool) -> FloatArray:
    bars = m.weekly_bars if weekly else m.daily_bars
    ph, pl, _, _ = _prior_for_bars(bars, m.monthly_bars, monthly=monthly_lvl)
    return _prior_breakout(bars["close"].to_numpy(dtype=float), ph, pl)


def _s05_for(m: Any, *, weekly: bool, monthly_lvl: bool) -> FloatArray:
    bars = m.weekly_bars if weekly else m.daily_bars
    ph, pl, _, keys = _prior_for_bars(bars, m.monthly_bars, monthly=monthly_lvl)
    return _prior_rejection(bars, ph=ph, pl=pl, period_keys=keys)


def _s07_for(m: Any, *, weekly: bool) -> FloatArray:
    bars = m.weekly_bars if weekly else m.daily_bars
    ph, pl, pc, _ = _prior_for_bars(bars, m.monthly_bars, monthly=weekly)
    return _pivot_fade(
        bars["high"].to_numpy(dtype=float), bars["low"].to_numpy(dtype=float), ph, pl, pc
    )


def _s08_for(m: Any, *, weekly: bool) -> FloatArray:
    bars = m.weekly_bars if weekly else m.daily_bars
    ph, pl, pc, _ = _prior_for_bars(bars, m.monthly_bars, monthly=weekly)
    return _pivot_breakout(bars["close"].to_numpy(dtype=float), ph, pl, pc)


def _s09_for(m: Any, *, weekly: bool) -> FloatArray:
    bars = m.weekly_bars if weekly else m.daily_bars
    keys: Sequence[object] = (
        [d.year for d in bars["session_date"].tolist()]
        if weekly
        else _month_keys(bars["session_date"].tolist())
    )
    vw, _ = _anchored_vwap(bars, keys)
    return _vwap_trend(bars["close"].to_numpy(dtype=float), vw)


def _s10_for(m: Any, *, weekly: bool) -> FloatArray:
    bars = m.weekly_bars if weekly else m.daily_bars
    keys: Sequence[object] = (
        [d.year for d in bars["session_date"].tolist()]
        if weekly
        else _month_keys(bars["session_date"].tolist())
    )
    vw, sd = _anchored_vwap(bars, keys)
    return _vwap_band_fade(bars["close"].to_numpy(dtype=float), vw, sd)


CUSTOM_DISPATCH: Final[dict[str, _CustomFn]] = {
    "S01_daily": lambda m, _va: _s01_daily(m.daily_bars),
    "S03_daily": lambda m, _va: _s03_daily(m.daily_bars),
    "S04w_daily": lambda m, _va: _s04_for(m, weekly=False, monthly_lvl=False),
    "S04m_daily": lambda m, _va: _s04_for(m, weekly=False, monthly_lvl=True),
    "S04_weekly": lambda m, _va: _s04_for(m, weekly=True, monthly_lvl=True),
    "S05w_daily": lambda m, _va: _s05_for(m, weekly=False, monthly_lvl=False),
    "S05m_daily": lambda m, _va: _s05_for(m, weekly=False, monthly_lvl=True),
    "S05_weekly": lambda m, _va: _s05_for(m, weekly=True, monthly_lvl=True),
    "S07_daily": lambda m, _va: _s07_for(m, weekly=False),
    "S07_weekly": lambda m, _va: _s07_for(m, weekly=True),
    "S08_daily": lambda m, _va: _s08_for(m, weekly=False),
    "S08_weekly": lambda m, _va: _s08_for(m, weekly=True),
    "S09_daily": lambda m, _va: _s09_for(m, weekly=False),
    "S09_weekly": lambda m, _va: _s09_for(m, weekly=True),
    "S10_daily": lambda m, _va: _s10_for(m, weekly=False),
    "S10_weekly": lambda m, _va: _s10_for(m, weekly=True),
    "S11_daily": lambda m, _va: _round_touch_fade(
        m.daily_bars,
        float(m.tick),
        _iso_keys(m.daily_bars["session_date"].tolist()),
        is_weekly=False,
    ),
    "S11_weekly": lambda m, _va: _round_touch_fade(
        m.weekly_bars,
        float(m.tick),
        _month_keys(m.weekly_bars["session_date"].tolist()),
        is_weekly=True,
    ),
    "S12_daily": lambda m, _va: _round_break_follow(m.daily_bars, float(m.tick), is_weekly=False),
    "S12_weekly": lambda m, _va: _round_break_follow(m.weekly_bars, float(m.tick), is_weekly=True),
    "S13_daily": lambda m, va: _s13_daily(m.daily_bars, va),
    "S14_daily": lambda m, va: _s14_daily(m.daily_bars, va),
    "S15_daily": lambda m, _va: _s15_daily(m.daily_bars),
    "S16_daily": lambda m, _va: _s16_fib(m.daily_bars),
    "S16_weekly": lambda m, _va: _s16_fib(m.weekly_bars),
    "S17_daily": lambda m, _va: _s17_52w(m.daily_bars, 252, 20),
    "S17_weekly": lambda m, _va: _s17_52w(m.weekly_bars, 52, 12),
    "X01_daily": lambda m, _va: _x01_rule(m.daily_bars, m.weekly_bars),
    "X01_weekly": lambda m, _va: _x01_rule(m.weekly_bars, m.monthly_bars),
    "X02_daily": lambda m, _va: _x02_rule(m.daily_bars, m.weekly_bars),
    "X02_weekly": lambda m, _va: _x02_rule(m.weekly_bars, m.monthly_bars),
    "X03_daily": lambda m, _va: _x03_daily(m.daily_bars, m.weekly_bars, m.monthly_bars),
}


def _custom_native_target(
    meta: SettingMeta,
    market: Any,
    weekly_va: Mapping[tuple[int, int], tuple[float, float]],
) -> FloatArray:
    """Compute native-horizon uncapped target array for Family 4 (S) and Family 9 (X) settings."""
    fn = CUSTOM_DISPATCH.get(meta.setting_id)
    if fn is None:
        msg = f"unhandled custom setting {meta.setting_id!r}"
        raise ValueError(msg)
    return fn(market, weekly_va)


def _ta_spec(catalogue_id: str) -> eng.RuleSpec | None:
    """Return ``ustalpha.ta`` ``RuleSpec`` for T/R/V/U/K/P rules, or None for S/X."""
    if catalogue_id in families_a.RULES:
        return families_a.RULES[catalogue_id]
    if catalogue_id in fb_candles.RULE_FNS:
        return eng.RuleSpec(
            id=catalogue_id,
            bar_sizes=(DA.DAILY_BAR_MINUTES,),
            fn=fb_candles.RULE_FNS[catalogue_id],
        )
    if catalogue_id in fb_patterns.RULE_FNS:
        return eng.RuleSpec(
            id=catalogue_id,
            bar_sizes=(DA.DAILY_BAR_MINUTES,),
            fn=fb_patterns.RULE_FNS[catalogue_id],
        )
    return None


def compute_setting_target(
    meta: SettingMeta,
    market: Any,
    weekly_va: Mapping[tuple[int, int], tuple[float, float]],
) -> FloatArray:
    """Return the daily-aligned target path in ``{-1, 0, +1}`` for one frozen TAD-1 setting."""
    spec = _ta_spec(meta.catalogue_id)
    horizon = DA.Horizon.DAILY if meta.horizon == "daily" else DA.Horizon.WEEKLY
    if spec is not None:
        return np.asarray(
            DA.rule_targets(spec, market, horizon, max_hold=meta.max_hold), dtype=float
        )
    raw_tgt = _custom_native_target(meta, market, weekly_va)
    if np.isnan(raw_tgt).any() or not np.isin(raw_tgt, (-1.0, 0.0, 1.0)).all():
        msg = f"{meta.setting_id}: invalid target values"
        raise ValueError(msg)
    capped = DA.cap_hold(raw_tgt, meta.max_hold)
    if horizon is DA.Horizon.WEEKLY:
        wk_series = pd.Series(capped, index=market.weekly_bars.index)
        return np.asarray(DA.expand_weekly_target(wk_series, market.daily_bars), dtype=float)
    return np.asarray(capped, dtype=float)


# ---------------------------------------------------------------------------------------------
# Statistics, concentration, and multiple testing
# ---------------------------------------------------------------------------------------------


def subperiods_lag(days: Sequence[date], daily: npt.ArrayLike, lag: int = NW_LAG) -> dict[str, Any]:
    """Daily net mean (bp) and NW t (fixed ``lag``) for 2010-12, 2013-15, and 2016-18."""
    years = np.array([d.year for d in days], dtype=np.int64)
    v = np.asarray(daily, dtype=float)
    out: dict[str, Any] = {}
    for label, y0, y1 in SUBPERIODS:
        sel = (years >= y0) & (years <= y1)
        out[label] = {
            "days": int(sel.sum()),
            "mean_bp": float(v[sel].mean()) if sel.any() else math.nan,
            "nw_t": float(tst.nw_t(v[sel], lag=lag)) if sel.any() else math.nan,
        }
    return out


def concentration_stats(res: Any) -> dict[str, Any]:
    """PROCESS 2c concentration diagnostics: best-day share, leave-one-year-out, ex-top-1%."""
    dn = res.daily_net_bp.to_numpy(dtype=float)
    days: list[date] = list(res.daily_net_bp.index)
    tr = res.trades
    total_net = float(dn.sum())
    abs_total = abs(total_net)
    best_day_bp = float(dn.max()) if len(dn) else math.nan
    worst_day_bp = float(dn.min()) if len(dn) else math.nan
    best_day_share = float(best_day_bp / total_net) if abs_total > 1e-12 else math.nan

    years = np.array([d.year for d in days], dtype=np.int64)
    loyo_means: dict[str, float] = {}
    loyo_ts: dict[str, float] = {}
    for yr in sorted({int(y) for y in years.tolist()}):
        keep = years != yr
        if keep.any():
            loyo_means[str(yr)] = float(dn[keep].mean())
            loyo_ts[str(yr)] = float(tst.nw_t(dn[keep], lag=NW_LAG))

    nt = len(tr)
    ex_top1_mean = math.nan
    if nt > 1:
        k_drop = max(1, math.ceil(0.01 * nt))
        sorted_net = np.sort(tr["net_bp"].to_numpy(dtype=float))
        ex_top1_mean = float(sorted_net[:-k_drop].mean()) if k_drop < nt else math.nan

    finite_t = [v for v in loyo_ts.values() if math.isfinite(v)]
    return {
        "best_day_bp": best_day_bp,
        "worst_day_bp": worst_day_bp,
        "best_day_share_of_total_net": best_day_share,
        "loyo_min_nw_t": min(finite_t) if finite_t else math.nan,
        "loyo_max_nw_t": max(finite_t) if finite_t else math.nan,
        "loyo_nw_t_by_dropped_year": loyo_ts,
        "ex_top_1pct_trades_mean_net_bp": ex_top1_mean,
    }


def setting_metrics(
    meta: SettingMeta,
    market: Any,
    target: FloatArray,
    res: Any,
) -> dict[str, Any]:
    """Compute all Card C and PROCESS 2c aggregates for one setting on one contract."""
    tr = res.trades
    nt = len(tr)
    days: list[date] = list(res.daily_net_bp.index)
    dn = res.daily_net_bp.to_numpy(dtype=float)
    dg = res.daily_gross_bp.to_numpy(dtype=float)
    ds = res.daily_stress_net_bp.to_numpy(dtype=float)

    g_tr = tr["gross_bp"].to_numpy(dtype=float)
    n_tr = tr["net_bp"].to_numpy(dtype=float)
    s_tr = tr["stress_net_bp"].to_numpy(dtype=float)
    mean_g = float(g_tr.mean()) if nt else math.nan
    mean_n = float(n_tr.mean()) if nt else math.nan
    mean_s = float(s_tr.mean()) if nt else math.nan
    mean_hold = float(tr["hold_sessions"].mean()) if nt else math.nan
    total_rolls = int(tr["n_rolls"].sum()) if nt else 0
    rt_bp = 2.0 * float(market.order_cost_bp)
    g_over_rt = float(mean_g / rt_bp) if nt and rt_bp > 0 else math.nan

    res_long = DA.simulate_daily(market, np.maximum(target, 0.0))
    res_short = DA.simulate_daily(market, np.minimum(target, 0.0))
    ltr, str_ = res_long.trades, res_short.trades
    ldn = res_long.daily_net_bp.to_numpy(dtype=float)
    sdn = res_short.daily_net_bp.to_numpy(dtype=float)

    sub = subperiods_lag(days, dn, lag=NW_LAG)
    sub_pos = sum(1 for v in sub.values() if v["days"] > 0 and v["mean_bp"] > 0.0)
    sub_active = sum(1 for v in sub.values() if v["days"] > 0)

    return {
        "root": market.root,
        "setting_id": meta.setting_id,
        "family": meta.family,
        "catalogue_id": meta.catalogue_id,
        "horizon": meta.horizon,
        "duplicates_trend1": meta.duplicates_trend1,
        "sessions": len(days),
        "trades": nt,
        "mean_hold_sessions": mean_hold,
        "total_rolls": total_rolls,
        "hit_rate_net": float((n_tr > 0.0).mean()) if nt else math.nan,
        "gross_per_trade_bp": mean_g,
        "net_per_trade_bp": mean_n,
        "stress_net_per_trade_bp": mean_s,
        "gross_over_round_trip": g_over_rt,
        "gross_ge_3x": bool(math.isfinite(g_over_rt) and g_over_rt >= GROSS_MULTIPLE),
        "daily_gross_mean_bp": float(dg.mean()),
        "daily_gross_nw_t": float(tst.nw_t(dg, lag=NW_LAG)),
        "daily_net_mean_bp": float(dn.mean()),
        "daily_net_nw_t": float(tst.nw_t(dn, lag=NW_LAG)),
        "daily_stress_net_mean_bp": float(ds.mean()),
        "daily_stress_net_nw_t": float(tst.nw_t(ds, lag=NW_LAG)),
        "usd_per_day_3k": float(dn.mean()) * 1000.0 * DECISION_K,
        "val_mde_daily_bp": float(tst.validation_mde(days, dn, years=4.0)),
        "sub": sub,
        "subperiods_positive": sub_pos,
        "subperiods_active": sub_active,
        "long_trades": len(ltr),
        "long_gross_per_trade_bp": float(ltr["gross_bp"].mean()) if len(ltr) else math.nan,
        "long_net_per_trade_bp": float(ltr["net_bp"].mean()) if len(ltr) else math.nan,
        "long_daily_net_mean_bp": float(ldn.mean()),
        "long_daily_net_nw_t": float(tst.nw_t(ldn, lag=NW_LAG)),
        "short_trades": len(str_),
        "short_gross_per_trade_bp": float(str_["gross_bp"].mean()) if len(str_) else math.nan,
        "short_net_per_trade_bp": float(str_["net_bp"].mean()) if len(str_) else math.nan,
        "short_daily_net_mean_bp": float(sdn.mean()),
        "short_daily_net_nw_t": float(tst.nw_t(sdn, lag=NW_LAG)),
    }


def _summarize_ft(ft: tst.FamilyTest, ids: Sequence[str]) -> dict[str, Any]:
    best_id = ids[ft.spa_best] if ft.spa_best >= 0 else None
    best_t = float(ft.t[ft.spa_best]) if ft.spa_best >= 0 else math.nan
    return {
        "n_settings": len(ids),
        "n_tested": int(ft.n_tested),
        "rw_rejections": int(ft.rw_reject.sum()),
        "bh_q_le_010": int(np.nansum(ft.q_bh <= FDR)),
        "spa_p": float(ft.spa_p),
        "spa_best_setting": best_id,
        "best_daily_net_nw_t": best_t,
    }


def _apply_family_tests(
    mat: FloatArray,
    settings: Sequence[SettingMeta],
    stats_by_id: Mapping[str, dict[str, Any]],
) -> dict[str, dict[str, Any]]:
    """Run joint 148-setting and daily-only/weekly-only family tests and attach p/q/gates."""
    sids = [m.setting_id for m in settings]
    ft_joint = tst.family_test(
        mat, draws=DRAWS, mean_block=MEAN_BLOCK, seed=SEED, alpha=ALPHA, lag=NW_LAG
    )
    daily_idx = [i for i, m in enumerate(settings) if m.horizon == "daily"]
    weekly_idx = [i for i, m in enumerate(settings) if m.horizon == "weekly"]
    ft_daily = tst.family_test(
        mat[:, daily_idx], draws=DRAWS, mean_block=MEAN_BLOCK, seed=SEED, alpha=ALPHA, lag=NW_LAG
    )
    ft_weekly = tst.family_test(
        mat[:, weekly_idx], draws=DRAWS, mean_block=MEAN_BLOCK, seed=SEED, alpha=ALPHA, lag=NW_LAG
    )
    h_rw = {
        **{sids[orig]: float(ft_daily.rw_p[pos]) for pos, orig in enumerate(daily_idx)},
        **{sids[orig]: float(ft_weekly.rw_p[pos]) for pos, orig in enumerate(weekly_idx)},
    }
    h_q = {
        **{sids[orig]: float(ft_daily.q_bh[pos]) for pos, orig in enumerate(daily_idx)},
        **{sids[orig]: float(ft_weekly.q_bh[pos]) for pos, orig in enumerate(weekly_idx)},
    }
    for j, sid in enumerate(sids):
        st = stats_by_id[sid]
        st["rw_p"] = float(ft_joint.rw_p[j])
        st["rw_reject"] = bool(ft_joint.rw_reject[j])
        st["q_bh"] = float(ft_joint.q_bh[j])
        st["rw_p_horizon"] = h_rw[sid]
        st["q_bh_horizon"] = h_q[sid]
        t_val = st["daily_net_nw_t"]
        t_ok = bool(math.isfinite(t_val) and t_val >= T_GATE)
        sub_ok = bool(st["subperiods_positive"] >= 2)
        st["passes_l1"] = bool(st["rw_reject"] and t_ok and sub_ok and st["gross_ge_3x"])
    return {
        "joint": _summarize_ft(ft_joint, sids),
        "daily_only": _summarize_ft(ft_daily, [sids[i] for i in daily_idx]),
        "weekly_only": _summarize_ft(ft_weekly, [sids[i] for i in weekly_idx]),
    }


def run_root(extract_dir: Path, root: str, settings: Sequence[SettingMeta]) -> dict[str, Any]:
    """Evaluate all 148 frozen settings and joint + horizon-split family tests on one contract."""
    raw_full = pd.read_parquet(extract_dir / "bars_1m" / f"root={root}" / "part.parquet")
    raw_rows_initial = len(raw_full)
    sd_check = DA._as_date_array(raw_full["session_date"])
    if sd_check.min() < DEV_START or sd_check.max() > DEV_END:
        msg = f"{root}: sessions outside development in extract"
        raise ValueError(msg)
    tn_dropped = 0
    if root == "TN":
        keep = sd_check >= DA.TN_START_DATE
        tn_dropped = int((~keep).sum())
        raw = raw_full.loc[keep].reset_index(drop=True)
    else:
        raw = raw_full

    rolls = pd.read_parquet(extract_dir / "rolls.parquet")
    front = DA.load_front_map(rolls, root)
    order_cost = DA.load_order_cost_bp(extract_dir, root)
    market = DA.build_daily_market(root, raw, front, order_cost, strict_rolls=True)
    weekly_va = build_weekly_value_area(raw, market)

    stats_by_id: dict[str, dict[str, Any]] = {}
    conc_by_id: dict[str, dict[str, Any]] = {}
    cols: list[FloatArray] = []
    for meta in settings:
        tgt = compute_setting_target(meta, market, weekly_va)
        res = DA.simulate_daily(market, tgt)
        stats_by_id[meta.setting_id] = setting_metrics(meta, market, tgt, res)
        if root == DECISION_ROOT:
            conc_by_id[meta.setting_id] = concentration_stats(res)
        cols.append(res.daily_net_bp.to_numpy(dtype=float))

    family_tests = _apply_family_tests(np.column_stack(cols), settings, stats_by_id)
    daily_df, weekly_df = market.daily_bars, market.weekly_bars
    audit = {
        "raw_rows_initial": raw_rows_initial,
        "tn_pre_launch_rows_dropped": tn_dropped,
        "front_roll_sessions": len(front),
        "marked_sessions": len(market.sessions),
        "unmarked_sessions_skipped": len(front) - len(market.sessions),
        "first_session": market.sessions[0].isoformat(),
        "last_session": market.sessions[-1].isoformat(),
        "weekly_bars": len(weekly_df),
        "monthly_bars": len(market.monthly_bars),
        "rolls": int(daily_df["rolled_from_prev"].sum()),
        "mark_fallbacks": int(daily_df["mark_is_fallback"].sum()),
        "fill_fallbacks": int(daily_df["fill_is_fallback"].sum()),
        "weeks_with_mid_roll": int(weekly_df["period_has_roll"].sum()),
        "zero_trade_settings": sorted(
            sid for sid, st in stats_by_id.items() if int(st["trades"]) == 0
        ),
    }
    top5_ids = sorted(
        stats_by_id,
        key=lambda k: (
            -stats_by_id[k]["daily_net_nw_t"]
            if math.isfinite(stats_by_id[k]["daily_net_nw_t"])
            else math.inf
        ),
    )[:5]
    top5 = [
        {**stats_by_id[k], "concentration": conc_by_id[k]}
        for k in top5_ids
        if root == DECISION_ROOT
    ]
    return {
        "root": root,
        "audit": audit,
        "family_tests": family_tests,
        "settings": stats_by_id,
        "top5": top5,
    }


# ---------------------------------------------------------------------------------------------
# Aggregation, serialization, and plotting
# ---------------------------------------------------------------------------------------------


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        f = float(obj)
        return None if not math.isfinite(f) else round(f, 6)
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    return obj


def build_gross_map(by_root: Mapping[str, Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Trade-weighted and equal-weighted mean gross per trade (bp) by family x horizon x root."""
    rows: list[dict[str, Any]] = []
    for fam in FAMILY_ORDER:
        for horizon in ("daily", "weekly"):
            rec: dict[str, Any] = {"family": fam, "horizon": horizon}
            for root in ROOTS:
                sts = [
                    st
                    for st in by_root[root]["settings"].values()
                    if st["family"] == fam and st["horizon"] == horizon
                ]
                tot_trades = sum(int(s["trades"]) for s in sts)
                if tot_trades > 0:
                    tw_g = (
                        sum(
                            float(s["gross_per_trade_bp"]) * int(s["trades"])
                            for s in sts
                            if int(s["trades"]) > 0
                        )
                        / tot_trades
                    )
                    eq_vals = [float(s["gross_per_trade_bp"]) for s in sts if int(s["trades"]) > 0]
                    ew_g = float(np.mean(eq_vals))
                else:
                    tw_g = ew_g = math.nan
                rec[f"{root}_tw_gross_bp"] = tw_g
                rec[f"{root}_ew_gross_bp"] = ew_g
                rec[f"{root}_trades"] = tot_trades
            rows.append(rec)
    return rows


def write_results_csv(
    by_root: Mapping[str, Mapping[str, Any]], settings: Sequence[SettingMeta], path: Path
) -> None:
    """Write ``results_by_setting.csv`` (one row per setting x contract)."""
    fieldnames = [
        "root",
        "setting_id",
        "family",
        "catalogue_id",
        "horizon",
        "duplicates_trend1",
        "sessions",
        "trades",
        "mean_hold_sessions",
        "total_rolls",
        "hit_rate_net",
        "gross_per_trade_bp",
        "net_per_trade_bp",
        "stress_net_per_trade_bp",
        "gross_over_round_trip",
        "gross_ge_3x",
        "daily_gross_mean_bp",
        "daily_gross_nw_t",
        "daily_net_mean_bp",
        "daily_net_nw_t",
        "daily_stress_net_mean_bp",
        "daily_stress_net_nw_t",
        "usd_per_day_3k",
        "val_mde_daily_bp",
        "sub_2010_12_mean_bp",
        "sub_2010_12_nw_t",
        "sub_2013_15_mean_bp",
        "sub_2013_15_nw_t",
        "sub_2016_18_mean_bp",
        "sub_2016_18_nw_t",
        "subperiods_positive",
        "long_trades",
        "long_gross_per_trade_bp",
        "long_net_per_trade_bp",
        "long_daily_net_mean_bp",
        "long_daily_net_nw_t",
        "short_trades",
        "short_gross_per_trade_bp",
        "short_net_per_trade_bp",
        "short_daily_net_mean_bp",
        "short_daily_net_nw_t",
        "rw_p",
        "rw_reject",
        "q_bh",
        "rw_p_horizon",
        "q_bh_horizon",
        "passes_l1",
    ]

    def _cell(v: Any) -> Any:
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, float):
            return "" if not math.isfinite(v) else f"{v:.6f}"
        return v

    with path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=fieldnames)
        writer.writeheader()
        for root in ROOTS:
            sts = by_root[root]["settings"]
            for meta in settings:
                st = sts[meta.setting_id]
                sub = st["sub"]
                row = {k: _cell(st[k]) for k in fieldnames if k in st}
                row["sub_2010_12_mean_bp"] = _cell(sub["2010-12"]["mean_bp"])
                row["sub_2010_12_nw_t"] = _cell(sub["2010-12"]["nw_t"])
                row["sub_2013_15_mean_bp"] = _cell(sub["2013-15"]["mean_bp"])
                row["sub_2013_15_nw_t"] = _cell(sub["2013-15"]["nw_t"])
                row["sub_2016_18_mean_bp"] = _cell(sub["2016-18"]["mean_bp"])
                row["sub_2016_18_nw_t"] = _cell(sub["2016-18"]["nw_t"])
                writer.writerow(row)


def write_trials_jsonl(
    by_root: Mapping[str, Mapping[str, Any]],
    settings: Sequence[SettingMeta],
    code_sha: str,
    path: Path,
) -> int:
    """Write ``trials.jsonl`` (one row per setting x contract x metric; 9 metrics)."""
    metric_specs = (
        ("trades", "trades", "count", True),
        ("gross_bp_per_trade", "gross_per_trade_bp", "bp", False),
        ("net_bp_per_trade", "net_per_trade_bp", "bp", False),
        ("gross_over_round_trip", "gross_over_round_trip", "ratio", False),
        ("gross_daily_nw_t", "daily_gross_nw_t", "t", True),
        ("daily_net_nw_t", "daily_net_nw_t", "t", True),
        ("usd_per_day", "usd_per_day_3k", "USD", True),
        ("rw_p", "rw_p", "p", True),
        ("q_bh", "q_bh", "q", True),
    )
    lines: list[str] = []
    for root in ROOTS:
        sts = by_root[root]["settings"]
        for meta in settings:
            st = sts[meta.setting_id]
            cid = candidate_id_for(meta.setting_id, root)
            dup_note = "duplicates_trend1" if meta.duplicates_trend1 else ""
            for m_name, key, unit, use_sessions in metric_specs:
                raw_v = st[key]
                f_val = float(raw_v) if raw_v is not None else math.nan
                ok = math.isfinite(f_val)
                n_obs = int(st["sessions"]) if use_sessions else int(st["trades"])
                note = dup_note if ok else "no trades or zero variance"
                rec = {
                    "candidate_id": cid,
                    "run_id": RUN_ID,
                    "sample": SAMPLE,
                    "metric": m_name,
                    "value": round(f_val, 6) if ok else None,
                    "unit": unit,
                    "n_obs": n_obs,
                    "cost_id": COST_ID,
                    "code": code_sha,
                    "status": "ok" if ok else "failed",
                    "note": note,
                }
                lines.append(json.dumps(rec, separators=(",", ":"), allow_nan=False) + "\n")
    path.write_text("".join(lines), encoding="utf-8")
    return len(lines)


def _make_fig1_gross_map(gross_map: Sequence[Mapping[str, Any]], out_dir: Path) -> Path:
    """Save Figure 1: trade-weighted mean gross per trade (bp) by family x horizon x contract."""
    labels = [f"{r['family']} ({r['horizon'][0].upper()})" for r in gross_map]
    mat = np.array(
        [[float(r[f"{root}_tw_gross_bp"]) for root in ROOTS] for r in gross_map], dtype=float
    )
    fig1, ax1 = plt.subplots(figsize=(8.6, 6.8), dpi=160)
    vmax = max(1.0, float(np.nanpercentile(np.abs(mat), 95)))
    im = ax1.imshow(mat, cmap="RdBu_r", vmin=-vmax, vmax=vmax, aspect="auto")
    ax1.set_xticks(range(len(ROOTS)), labels=list(ROOTS))
    ax1.set_yticks(range(len(labels)), labels=labels, fontsize=8.5)
    for i in range(mat.shape[0]):
        for j in range(mat.shape[1]):
            val = mat[i, j]
            txt = "n/a" if not math.isfinite(val) else f"{val:+.2f}"
            color = "white" if math.isfinite(val) and abs(val) > 0.62 * vmax else "black"
            ax1.text(j, i, txt, ha="center", va="center", fontsize=7.8, color=color)
    cbar = fig1.colorbar(im, ax=ax1, shrink=0.85, pad=0.02)
    cbar.set_label("Trade-weighted mean gross per trade (yield bp)")
    ax1.set_title(
        "TAD-1 Gross Edge Map by Family and Horizon (Development 2010-2018; TN 2016-2018)",
        fontsize=10.5,
        pad=10,
    )
    ax1.set_xlabel("CME Treasury Futures Contract (ZN = decision)")
    fig1.tight_layout()
    p1 = out_dir / "fig1_gross_map.png"
    fig1.savefig(p1)
    plt.close(fig1)
    return p1


def _make_fig2_zn_screen(by_root: Mapping[str, Mapping[str, Any]], out_dir: Path) -> Path:
    """Save Figure 2: ZN NW t distribution across 148 settings + cross-contract check of top 5."""
    zn_sts = by_root[DECISION_ROOT]["settings"]
    fig2, (ax_l, ax_r) = plt.subplots(1, 2, figsize=(11.4, 5.2), dpi=160)
    fam_y = {fam: idx for idx, fam in enumerate(FAMILY_ORDER)}
    for horizon, marker, offset, color in (
        ("daily", "o", -0.15, "#1f5a99"),
        ("weekly", "s", 0.15, "#c95b1e"),
    ):
        xs = [
            float(st["daily_net_nw_t"])
            for st in zn_sts.values()
            if st["horizon"] == horizon and math.isfinite(st["daily_net_nw_t"])
        ]
        ys = [
            fam_y[st["family"]] + offset
            for st in zn_sts.values()
            if st["horizon"] == horizon and math.isfinite(st["daily_net_nw_t"])
        ]
        ax_l.scatter(xs, ys, marker=marker, s=30, alpha=0.82, color=color, label=horizon.title())
    ax_l.axvline(0.0, color="#666666", lw=0.8, ls=":")
    ax_l.axvline(T_GATE, color="#b22222", lw=1.1, ls="--", label="NW t = 2.0 gate")
    ax_l.set_yticks(range(len(FAMILY_ORDER)), labels=list(FAMILY_ORDER), fontsize=8.5)
    ax_l.invert_yaxis()
    ax_l.set_xlabel("ZN daily net NW t (lag 10, desk-v1 at USD 3k DV01)")
    ax_l.set_title("ZN Distribution Across 148 Frozen Settings", fontsize=10)
    ax_l.legend(loc="lower right", fontsize=8)
    ax_l.grid(axis="x", alpha=0.25)

    top5 = by_root[DECISION_ROOT]["top5"]
    top_ids = [r["setting_id"] for r in top5]
    x_pos = np.arange(len(top_ids))
    width = 0.15
    root_colors = {
        "ZF": "#7f8c8d",
        "ZN": "#1f5a99",
        "TN": "#2e8b57",
        "ZB": "#c95b1e",
        "UB": "#6c3483",
    }
    for k, root in enumerate(ROOTS):
        vals = [
            float(by_root[root]["settings"][sid]["daily_net_nw_t"])
            if math.isfinite(by_root[root]["settings"][sid]["daily_net_nw_t"])
            else 0.0
            for sid in top_ids
        ]
        ax_r.bar(
            x_pos + (k - 2) * width,
            vals,
            width=width,
            label=root,
            color=root_colors[root],
            alpha=0.9,
        )
    ax_r.axhline(0.0, color="#444444", lw=0.8)
    ax_r.axhline(T_GATE, color="#b22222", lw=1.0, ls="--")
    all_vals = [
        float(by_root[root]["settings"][sid]["daily_net_nw_t"])
        for root in ROOTS
        for sid in top_ids
        if math.isfinite(by_root[root]["settings"][sid]["daily_net_nw_t"])
    ]
    lo_y = min(-0.75, min(all_vals, default=0.0) - 0.15)
    hi_y = max(3.35, max(all_vals, default=2.5) + 0.55)
    ax_r.set_ylim(lo_y, hi_y)
    ax_r.set_xticks(x_pos, labels=top_ids, rotation=20, ha="right", fontsize=8.5)
    ax_r.set_ylabel("Daily net NW t (lag 10)")
    ax_r.set_title("Top 5 ZN Settings: Cross-Contract Replication", fontsize=10)
    ax_r.legend(ncol=5, fontsize=7.5, loc="upper center", frameon=True)
    ax_r.grid(axis="y", alpha=0.25)

    fig2.tight_layout()
    p2 = out_dir / "fig2_zn_screen.png"
    fig2.savefig(p2)
    plt.close(fig2)
    return p2


def make_figures(
    by_root: Mapping[str, Mapping[str, Any]],
    gross_map: Sequence[Mapping[str, Any]],
    out_dir: Path,
) -> tuple[Path, Path]:
    """Create the two summary figures for TAD-1 (<= 2 figures per brief)."""
    return _make_fig1_gross_map(gross_map, out_dir), _make_fig2_zn_screen(by_root, out_dir)


def screen_sha256() -> str:
    """Return the hex SHA-256 hash of ``screen.py``."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def resolve_extract_dir(cli_dir: Path | None) -> Path:
    """Resolve the ``l0b10`` extract directory from CLI flag, ``USTALPHA_DATA_DIR``, or config."""
    if cli_dir is not None:
        return cli_dir
    env = os.environ.get("USTALPHA_DATA_DIR")
    if env:
        return Path(env)
    return DATA_DIR


def main() -> int:
    """Run the full 148-setting x 5-contract TAD-1 Phase 2 screen and write all deliverables."""
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--data-dir", type=Path, default=None, help="Path to l0b10 extract directory.")
    ap.add_argument("--workers", type=int, default=5, help="Parallel worker processes (1-5).")
    ap.add_argument("--no-plots", action="store_true", help="Skip generating PNG figures.")
    args = ap.parse_args()

    extract_dir = resolve_extract_dir(args.data_dir)
    settings = load_settings()
    code_sha = screen_sha256()

    if args.workers > 1:
        with ProcessPoolExecutor(max_workers=min(args.workers, len(ROOTS))) as ex:
            futs = {r: ex.submit(run_root, extract_dir, r, settings) for r in ROOTS}
            by_root = {r: futs[r].result() for r in ROOTS}
    else:
        by_root = {r: run_root(extract_dir, r, settings) for r in ROOTS}

    zn_sts = by_root[DECISION_ROOT]["settings"]
    passed_zn = sorted(sid for sid, st in zn_sts.items() if st["passes_l1"])
    passed_zn_dup = [sid for sid in passed_zn if zn_sts[sid]["duplicates_trend1"]]
    passed_zn_new = [sid for sid in passed_zn if not zn_sts[sid]["duplicates_trend1"]]

    leads_rw: list[str] = []
    leads_all: list[str] = []
    for meta in settings:
        sid = meta.setting_id
        if zn_sts[sid]["passes_l1"]:
            continue
        other_rw = sum(
            1 for r in ROOTS if r != DECISION_ROOT and by_root[r]["settings"][sid]["rw_reject"]
        )
        other_all = sum(
            1 for r in ROOTS if r != DECISION_ROOT and by_root[r]["settings"][sid]["passes_l1"]
        )
        if other_rw >= 2:
            leads_rw.append(sid)
        if other_all >= 2:
            leads_all.append(sid)

    zn_rw_n = by_root[DECISION_ROOT]["family_tests"]["joint"]["rw_rejections"]
    zn_spa_p = by_root[DECISION_ROOT]["family_tests"]["joint"]["spa_p"]
    if passed_zn_new:
        decision_text = (
            f"{len(passed_zn_new)} non-duplicate ZN setting(s) pass to L1: "
            f"{', '.join(passed_zn_new)}."
        )
    elif passed_zn_dup:
        decision_text = (
            f"Only TREND-1 duplicate setting(s) passed ({', '.join(passed_zn_dup)}); "
            "TREND-1 decides on them and TAD-1 adds no new L1 candidate."
        )
    else:
        decision_text = (
            f"No ZN setting passes to L1; TAD-1 stops at L0 "
            f"(joint Romano-Wolf rejections = {zn_rw_n}/148, Hansen SPA p = {zn_spa_p:.4f})."
        )

    gross_map = build_gross_map(by_root)
    payload = _clean(
        {
            "study": "TAD-1",
            "run_id": RUN_ID,
            "sample": SAMPLE,
            "window": [DEV_START.isoformat(), DEV_END.isoformat()],
            "tn_start": DA.TN_START_DATE.isoformat(),
            "cost_id": COST_ID,
            "decision_size_dv01_usd": int(DECISION_K * 1000),
            "stress_cost_id": "tick-v1",
            "code_sha256": code_sha,
            "n_settings": len(settings),
            "n_daily": sum(1 for m in settings if m.horizon == "daily"),
            "n_weekly": sum(1 for m in settings if m.horizon == "weekly"),
            "multiple_testing": {
                "draws": DRAWS,
                "mean_block_sessions": MEAN_BLOCK,
                "seed": SEED,
                "alpha": ALPHA,
                "fdr": FDR,
                "nw_lag": NW_LAG,
                "t_gate": T_GATE,
                "gross_multiple_gate": GROSS_MULTIPLE,
            },
            "units": "yield bp per trade or per day at USD 3k DV01 per order; USD/day = 3000 x bp",
            "decision": {
                "text": decision_text,
                "passed_zn": passed_zn,
                "passed_zn_non_duplicate": passed_zn_new,
                "passed_zn_duplicates_trend1": passed_zn_dup,
                "leads_2_other_rw": sorted(leads_rw),
                "leads_2_other_all_gates": sorted(leads_all),
            },
            "gross_map": gross_map,
            "top5_zn": by_root[DECISION_ROOT]["top5"],
            "by_root": {
                r: {
                    "root": rr["root"],
                    "audit": rr["audit"],
                    "family_tests": rr["family_tests"],
                    "settings": rr["settings"],
                }
                for r, rr in by_root.items()
            },
        }
    )

    (OUT_DIR / "results.json").write_text(
        json.dumps(payload, separators=(",", ":"), allow_nan=False) + "\n", encoding="utf-8"
    )
    write_results_csv(by_root, settings, OUT_DIR / "results_by_setting.csv")
    n_trials = write_trials_jsonl(by_root, settings, code_sha, OUT_DIR / "trials.jsonl")
    if not args.no_plots:
        make_figures(by_root, gross_map, OUT_DIR)

    sys.stdout.write(f"{decision_text} (wrote {n_trials} trial rows)\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
