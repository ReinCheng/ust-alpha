#!/usr/bin/env python3
"""OFI-1 study (Gemini, Round 2): trade-flow imbalance in Treasury futures.

Usage:
    .venv/bin/python research/signals/OFI-1/gemini/study.py --declare-only
    .venv/bin/python research/signals/OFI-1/gemini/study.py

Recomputes every pre-registered (C1-C5 updated), Round-1 exploratory, Round-2 OFI-1b
(tick-rule flow, 20 pre-declared variants), and Round-2 OFI-1F (true aggressor flow,
20 pre-declared variants) statistic directly from the OFI-1 study extract
(``ustalpha.studies.ofi1``; holdout 2023-01-01..2025-11-30 is physically absent) and
public calendars in ``configs/``.

Outputs inside ``research/signals/OFI-1/gemini/``:
- ``results.json``: public machine-readable ledger (decision size USD 3k DV01 only;
  never writes desk cost parameters, fitted size range, multi-size P&L, or raw prices).
- ``desk_view_private.json``: private multi-size desk view only (C5; kept out of repo).
- ``fig1_microstructure_and_decay.png`` and ``fig2_cumulative_pnl.png``: public figures.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import sys
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

import matplotlib as mpl

mpl.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.eval import desk_cost
from ustalpha.studies import ofi1

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
ROOTS = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
BASKET4 = ("ZF", "ZN", "ZB", "UB")
BASKET5 = ("ZT", "ZF", "ZN", "ZB", "UB")
BASKET6 = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
FACE: dict[str, float] = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}
BOOK_LEGS: dict[str, tuple[str, ...]] = {
    "ZT": ("ZT",),
    "ZF": ("ZF",),
    "ZN": ("ZN",),
    "TN": ("TN",),
    "ZB": ("ZB",),
    "UB": ("UB",),
    "basket_ZT_ZF": ("ZT", "ZF"),
    "basket_ZF_ZB": ("ZF", "ZB"),
    "basket_ZT_ZF_ZB": ("ZT", "ZF", "ZB"),
    "basket_ZF_ZB_UB": ("ZF", "ZB", "UB"),
}
MONTH_CODE: dict[str, int] = {"H": 3, "M": 6, "U": 9, "Z": 12}
TN_FROM = dt.date(2016, 1, 12)
MDP2_END = dt.date(2015, 11, 19)
SIZE_K = 3.0  # USD 3k DV01 per order (binding decision size on every leg)
DESK_SIZE_GRID = (1.0, 2.0, 3.0, 5.0, 7.0, 9.0, 10.0, 15.0, 20.0)
WINDOWS: dict[str, tuple[dt.date, dt.date]] = {
    "development": (dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
    "validation": (dt.date(2019, 1, 1), dt.date(2022, 12, 31)),
    "calibration": (dt.date(2025, 12, 1), dt.date(2026, 11, 27)),
}
WIN_CODE: dict[str, int] = {"development": 0, "validation": 1, "calibration": 2}
DEC_START = 95  # 08:35 NY (offset from 07:00)
DEC_END = 476  # 14:55 NY inclusive -> slice [95:476], 381 decision clocks
FOMC_BLOCK_START = 419  # 13:59 NY (C1: no new entries 13:59-14:55 on scheduled FOMC days)
PRESETTLE_LAST_OK = 450  # 14:30 NY (C1 optional: skip 14:31-14:55 on every day)
N_MIN = 540  # 07:00 .. 15:59 NY
N_CLK = DEC_END - DEC_START
# Total exploratory variants across Round-1 dev pilot scans (Part 1: 4,314; Part 2: 30,400)
PILOT_EXPLORATORY_VARIANTS = 34_714
MIN_TRADES_OFI1B_DEV = 200
MIN_TRADES_OFI1F_CAL = 70

FloatArr = npt.NDArray[np.float64]
BoolArr = npt.NDArray[np.bool_]
IntArr = npt.NDArray[np.int32]


@dataclass(frozen=True, slots=True)
class VariantSpec:
    """Immutable pre-declared specification for a Round-2 OFI-1b or OFI-1F variant."""

    vid: str
    book: str
    signal: str
    lookback: int
    horizon: int
    threshold: float
    clock_filter: str  # "c1_nosettle" or "c1_only"
    entry_delay: int  # 0 = open[t], 1 = open[t+1]

    def label(self) -> str:
        """Canonical compact identifier."""
        return (
            f"{self.vid}:{self.book}|{self.signal}|L{self.lookback}|h{self.horizon}"
            f"|z{self.threshold}|{self.clock_filter}|d{self.entry_delay}|fade"
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialize specification to a plain JSON dict."""
        legs = list(BOOK_LEGS[self.book])
        return {
            "id": self.vid,
            "label": self.label(),
            "book": self.book,
            "legs": legs,
            "leg_weighting": (
                "equal_dv01_3k_per_order" if len(legs) > 1 else "single_contract_3k_per_order"
            ),
            "signal": self.signal,
            "direction": "fade",
            "lookback_min": self.lookback,
            "horizon_min": self.horizon,
            "threshold_z": self.threshold,
            "clock_filter": self.clock_filter,
            "entry_delay_min": self.entry_delay,
        }


# =============================================================================
# PRE-DECLARED ROUND-2 VARIANT LISTS (<= 20 each, fixed BEFORE running them)
# =============================================================================
OFI1B_VARIANTS: tuple[VariantSpec, ...] = (
    # Group 1: Core csvz5 (L=10) across cheapest contracts, baskets, and C1-only check
    VariantSpec("B01", "ZF", "csvz5", 10, 10, 3.0, "c1_nosettle", 0),
    VariantSpec("B02", "ZF", "csvz5", 10, 10, 3.0, "c1_only", 0),
    VariantSpec("B03", "ZT", "csvz5", 10, 10, 3.0, "c1_nosettle", 0),
    VariantSpec("B04", "ZB", "csvz5", 10, 10, 3.0, "c1_nosettle", 0),
    VariantSpec("B05", "basket_ZT_ZF", "csvz5", 10, 10, 3.0, "c1_nosettle", 0),
    VariantSpec("B06", "basket_ZT_ZF_ZB", "csvz5", 10, 10, 3.0, "c1_nosettle", 0),
    # Group 2: Longer holds (15-30m) and thresholds (2.5-3.5) on ZF and cheapest basket
    VariantSpec("B07", "ZF", "csvz5", 10, 15, 3.0, "c1_nosettle", 0),
    VariantSpec("B08", "ZF", "csvz5", 10, 20, 3.0, "c1_nosettle", 0),
    VariantSpec("B09", "ZF", "csvz5", 15, 30, 3.0, "c1_nosettle", 0),
    VariantSpec("B10", "ZF", "csvz5", 10, 15, 2.5, "c1_nosettle", 0),
    VariantSpec("B11", "ZF", "csvz5", 10, 15, 3.5, "c1_nosettle", 0),
    VariantSpec("B12", "basket_ZT_ZF_ZB", "csvz5", 10, 20, 3.0, "c1_nosettle", 0),
    # Group 3: Broad agreement (>=4/5 same sign + clip +-6)
    VariantSpec("B13", "ZF", "csvz5_broad", 10, 10, 3.0, "c1_nosettle", 0),
    VariantSpec("B14", "basket_ZT_ZF_ZB", "csvz5_broad", 10, 15, 3.0, "c1_nosettle", 0),
    VariantSpec("B15", "basket_ZF_ZB", "csvz5_broad", 10, 15, 2.75, "c1_nosettle", 0),
    # Group 4: Trailing same-minute volume normalization (low denominator variance)
    VariantSpec("B16", "ZF", "csv_vol5", 10, 15, 3.0, "c1_nosettle", 0),
    VariantSpec("B17", "basket_ZT_ZF_ZB", "csv_vol5", 10, 15, 3.0, "c1_nosettle", 0),
    VariantSpec("B18", "basket_ZT_ZF_ZB", "csv_vol5_broad", 15, 20, 3.0, "c1_nosettle", 0),
    # Group 5: Explicit +1m delayed entry (open[t+1] -> exit[t+1+h])
    VariantSpec("B19", "ZF", "csvz5", 10, 15, 3.0, "c1_nosettle", 1),
    VariantSpec("B20", "basket_ZT_ZF_ZB", "csv_vol5_broad", 10, 15, 3.0, "c1_nosettle", 1),
)

OFI1F_VARIANTS: tuple[VariantSpec, ...] = (
    # Group 1: Direct carryover of strip csvz5 / csvz5_broad onto true aggressor flow
    VariantSpec("F01", "ZF", "csvz5", 10, 10, 3.0, "c1_nosettle", 0),
    VariantSpec("F02", "ZT", "csvz5", 10, 10, 3.0, "c1_nosettle", 0),
    VariantSpec("F03", "ZB", "csvz5", 10, 10, 3.0, "c1_nosettle", 0),
    VariantSpec("F04", "basket_ZT_ZF_ZB", "csvz5", 10, 15, 3.0, "c1_nosettle", 0),
    VariantSpec("F05", "basket_ZT_ZF_ZB", "csvz5_broad", 10, 15, 3.0, "c1_nosettle", 0),
    # Group 2: Trailing same-minute volume-normalized strip flow (5-root and 6-root incl. TN)
    VariantSpec("F06", "ZF", "csv_vol5", 10, 15, 2.75, "c1_nosettle", 0),
    VariantSpec("F07", "ZB", "csv_vol5", 10, 15, 2.75, "c1_nosettle", 0),
    VariantSpec("F08", "basket_ZT_ZF_ZB", "csv_vol5", 10, 15, 2.75, "c1_nosettle", 0),
    VariantSpec("F09", "basket_ZT_ZF_ZB", "csv_vol5", 5, 10, 2.75, "c1_nosettle", 0),
    VariantSpec("F10", "basket_ZF_ZB_UB", "csv_vol6", 10, 15, 2.75, "c1_nosettle", 0),
    # Group 3: Strip-wide true aggressor imbalance z-score (cimb5_z / cimb6_z)
    VariantSpec("F11", "ZF", "cimb5_z", 5, 10, 2.5, "c1_nosettle", 0),
    VariantSpec("F12", "ZB", "cimb5_z", 5, 10, 2.5, "c1_nosettle", 0),
    VariantSpec("F13", "basket_ZT_ZF_ZB", "cimb5_z", 5, 10, 2.5, "c1_nosettle", 0),
    VariantSpec("F14", "basket_ZF_ZB_UB", "cimb5_z", 5, 15, 2.5, "c1_nosettle", 0),
    VariantSpec("F15", "basket_ZT_ZF_ZB", "cimb5_z", 10, 15, 2.5, "c1_nosettle", 0),
    VariantSpec("F16", "basket_ZF_ZB_UB", "cimb6_z", 5, 10, 2.75, "c1_nosettle", 0),
    # Group 4: Own-contract true imbalance on strongest/cheapest roots + long hold & +1m delay
    VariantSpec("F17", "ZB", "imb_z", 5, 10, 3.0, "c1_nosettle", 0),
    VariantSpec("F18", "UB", "imb_z", 5, 15, 3.0, "c1_nosettle", 0),
    VariantSpec("F19", "basket_ZF_ZB", "csv_vol5_broad", 10, 20, 2.5, "c1_nosettle", 0),
    VariantSpec("F20", "basket_ZT_ZF_ZB", "cimb5_z", 5, 10, 2.5, "c1_nosettle", 1),
)


def window_of(d: dt.date) -> str | None:
    """Return study window name for date ``d``, or None if outside."""
    for name, (a, b) in WINDOWS.items():
        if a <= d <= b:
            return name
    return None


def first_notice(sym: str, root: str, ref: dt.date) -> dt.date:
    """Causal first-notice date: last weekday of the month before contract expiry."""
    code = MONTH_CODE[sym[len(root)]]
    year = ref.year + ((int(sym[len(root) + 1 :][-1]) - ref.year % 10) % 10)
    return (pd.Timestamp(year, code - 1, 1) + pd.offsets.BMonthEnd(0)).date()


def nw_t(x: npt.ArrayLike) -> float:
    """Newey-West t of the mean (Bartlett lag floor(4*(T/100)^(2/9)))."""
    return desk_cost.nw_t(x)


def forward_fill_within_day(mat: FloatArr) -> FloatArr:
    """Strictly causal within-day forward fill along axis 1 (never crosses sessions)."""
    out = mat.copy()
    for m in range(1, out.shape[1]):
        miss = np.isnan(out[:, m])
        out[miss, m] = out[miss, m - 1]
    return out


def load_fomc_scheduled_set() -> set[dt.date]:
    """Load scheduled FOMC statement dates (scheduled == 1) from configs/."""
    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    return set(pd.to_datetime(fomc.loc[fomc["scheduled"] == 1, "date"]).dt.date)


def build_c1_clock_mask(
    days: list[dt.date], fomc_sched_set: set[dt.date], *, skip_presettlement: bool
) -> BoolArr:
    """Build C1 decision-clock mask of shape (D, 381).

    Always blocks 13:59-14:55 on scheduled FOMC statement days (C1). Optionally also
    blocks 14:31-14:55 pre-settlement decisions on every day.
    """
    clks = np.arange(DEC_START, DEC_END)
    is_fomc = np.array([d in fomc_sched_set for d in days], dtype=bool)
    mask = ~(is_fomc[:, None] & (clks >= FOMC_BLOCK_START)[None, :])
    if skip_presettlement:
        mask = mask & (clks <= PRESETTLE_LAST_OK)[None, :]
    return mask


def load_extract_grids() -> tuple[dict[str, dict[str, Any]], dict[str, Any]]:  # noqa: PLR0915
    """Load all six roots from the OFI-1 extract into dense (D, 540) arrays.

    Returns:
        Tuple of (per-root dense grid dict, data hygiene audit summary).
    """
    sdir = ofi1.study_dir()
    sess = ofi1.sessions()
    sess["session_date"] = pd.to_datetime(sess["session_date"]).dt.date
    sess["ok"] = sess["regular"] & (sess["last_hm_own_date"] >= "14:59")
    ok_days = sorted(sess.loc[sess["ok"], "session_date"])

    rolls = pd.read_parquet(sdir / "rolls.parquet")
    rolls["session_date"] = pd.to_datetime(rolls["session_date"]).dt.date

    inst = pd.read_parquet(sdir / "instruments.parquet")
    inst["first_seen"] = pd.to_datetime(inst["first_seen"]).dt.date
    inst["last_seen"] = pd.to_datetime(inst["last_seen"]).dt.date
    inst_map: dict[tuple[int, str], list[tuple[dt.date, dt.date, float]]] = {}
    for row in inst[
        ["instrument_id", "raw_symbol", "first_seen", "last_seen", "min_price_increment"]
    ].itertuples(index=False):
        inst_map.setdefault((int(row.instrument_id), str(row.raw_symbol)), []).append(
            (row.first_seen, row.last_seen, float(row.min_price_increment))
        )

    dc = pd.read_parquet(sdir / "dataset_condition.parquet")
    dc["date"] = pd.to_datetime(dc["date"]).dt.date
    degraded_ok = sorted(set(dc.loc[dc["condition"] != "available", "date"]) & set(ok_days))

    grids: dict[str, dict[str, Any]] = {}
    audit: dict[str, Any] = {
        "sessions_total": len(sess),
        "sessions_excluded_early_or_short": int((~sess["ok"]).sum()),
        "trading_days_by_window": {
            w: int(sum(window_of(d) == w for d in ok_days)) for w in WINDOWS
        },
        "degraded_trading_days": [str(d) for d in degraded_ok],
        "per_root": {},
    }

    for root in ROOTS:
        rr = rolls[rolls["root"] == root].set_index("session_date")
        days: list[dt.date] = []
        wids: list[int] = []
        iids: list[int] = []
        ticks: list[float] = []
        fnd_switches = 0
        for d in ok_days:
            if root == "TN" and d < TN_FROM:
                continue
            w = window_of(d)
            if w is None or d not in rr.index or pd.isna(rr.loc[d, "front_id"]):
                continue
            row = rr.loc[d]
            iid = int(row["front_id"])
            sym = str(row["front_symbol"])
            if sym[len(root)] in MONTH_CODE and first_notice(sym, root, d) <= d:
                if pd.isna(row["second_id"]):
                    continue
                iid = int(row["second_id"])
                sym = str(row["second_symbol"])
                fnd_switches += 1
            cands = [tk for a, b, tk in inst_map.get((iid, sym), []) if a <= d <= b]
            if not cands:
                msg = f"Missing min_price_increment for {root} ({iid}, {sym}) on {d}"
                raise ValueError(msg)
            days.append(d)
            wids.append(WIN_CODE[w])
            iids.append(iid)
            ticks.append(cands[0])

        n_days = len(days)
        sel_df = pd.DataFrame(
            {
                "session_date": days,
                "instrument_id": iids,
                "day_idx": np.arange(n_days, dtype=np.int32),
            }
        )

        b = ofi1.bars_1m(root)
        b["session_date"] = pd.to_datetime(b["session_date"]).dt.date
        tf = ofi1.tickflow_1m(root)
        tf["session_date"] = pd.to_datetime(tf["session_date"]).dt.date
        fl = ofi1.flow_1m(root)
        fl["session_date"] = pd.to_datetime(fl["session_date"]).dt.date

        b_sel = b.merge(sel_df, on=["session_date", "instrument_id"], how="inner")
        tf_sel = tf.merge(sel_df, on=["session_date", "instrument_id"], how="inner")
        fl_sel = fl.merge(sel_df, on=["session_date", "instrument_id"], how="inner")

        def min_idx(ts_ser: pd.Series) -> IntArr:
            ny = ts_ser.dt.tz_convert(NY)
            return ((ny.dt.hour - 7) * 60 + ny.dt.minute).to_numpy(dtype=np.int32)

        op = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
        cl = np.full((n_days, N_MIN), np.nan, dtype=np.float64)
        vol = np.zeros((n_days, N_MIN), dtype=np.float64)
        tf_b = np.zeros((n_days, N_MIN), dtype=np.float64)
        tf_s = np.zeros((n_days, N_MIN), dtype=np.float64)
        fl_b = np.zeros((n_days, N_MIN), dtype=np.float64)
        fl_s = np.zeros((n_days, N_MIN), dtype=np.float64)
        fl_u = np.zeros((n_days, N_MIN), dtype=np.float64)

        bd, bm = b_sel["day_idx"].to_numpy(), min_idx(b_sel["ts"])
        op[bd, bm] = b_sel["open"].to_numpy(dtype=np.float64)
        cl[bd, bm] = b_sel["close"].to_numpy(dtype=np.float64)
        vol[bd, bm] = b_sel["volume"].to_numpy(dtype=np.float64)

        td, tm = tf_sel["day_idx"].to_numpy(), min_idx(tf_sel["ts"])
        tf_b[td, tm] = tf_sel["buy_volume"].fillna(0.0).to_numpy(dtype=np.float64)
        tf_s[td, tm] = tf_sel["sell_volume"].fillna(0.0).to_numpy(dtype=np.float64)

        fd, fm = fl_sel["day_idx"].to_numpy(), min_idx(fl_sel["ts"])
        # flow_1m stores NULL when one aggressor side has zero volume in a minute -> fillna(0.0)
        fl_b[fd, fm] = fl_sel["buy_volume"].fillna(0.0).to_numpy(dtype=np.float64)
        fl_s[fd, fm] = fl_sel["sell_volume"].fillna(0.0).to_numpy(dtype=np.float64)
        fl_u[fd, fm] = fl_sel["unsigned_volume"].fillna(0.0).to_numpy(dtype=np.float64)

        cl_ff = forward_fill_within_day(cl)
        days_ord = np.array([d.toordinal() for d in days], dtype=np.int32)
        years = np.array([d.year for d in days], dtype=np.int32)

        grids[root] = {
            "root": root,
            "days": days,
            "days_ord": days_ord,
            "years": years,
            "win_id": np.array(wids, dtype=np.int8),
            "ticks": np.array(ticks, dtype=np.float64),
            "op": op,
            "cl": cl,
            "cl_ff": cl_ff,
            "vol": vol,
            "tf_b": tf_b,
            "tf_s": tf_s,
            "fl_b": fl_b,
            "fl_s": fl_s,
            "fl_u": fl_u,
            "degraded": np.array([d in set(degraded_ok) for d in days], dtype=bool),
        }
        fl_tot = float(fl_b.sum() + fl_s.sum() + fl_u.sum())
        audit["per_root"][root] = {
            "n_days": n_days,
            "fnd_switches": fnd_switches,
            "bars_selected_rows": len(b_sel),
            "flow_1m_buy_nan_rows": int(fl_sel["buy_volume"].isna().sum()),
            "flow_1m_sell_nan_rows": int(fl_sel["sell_volume"].isna().sum()),
            "flow_1m_both_nan_rows": int(
                (fl_sel["buy_volume"].isna() & fl_sel["sell_volume"].isna()).sum()
            ),
            "flow_1m_unsigned_volume_share": float(fl_u.sum() / fl_tot) if fl_tot > 0 else 0.0,
        }

    return grids, audit


def window_sum(arr: FloatArr, lookback: int) -> FloatArr:
    """Rolling sum over [t - L, t) at decision clocks t in [95, 476), shape (D, 381)."""
    cs = np.zeros((arr.shape[0], N_MIN + 1), dtype=np.float64)
    np.cumsum(arr, axis=1, out=cs[:, 1:])
    idx = np.arange(DEC_START, DEC_END)
    return cs[:, idx] - cs[:, idx - lookback]


def compute_imbalance(b_arr: FloatArr, s_arr: FloatArr, lookback: int) -> FloatArr:
    """Flow imbalance I_L(t) = sum(B - S) / sum(B + S) over [t - L, t), NaN if 0 volume."""
    sb = window_sum(b_arr, lookback)
    ss = window_sum(s_arr, lookback)
    tot = sb + ss
    out = np.full_like(tot, np.nan)
    np.divide(sb - ss, tot, out=out, where=tot > 0)
    return out


def compute_past_ret(cl_ff: FloatArr, lookback: int, dur: float) -> FloatArr:
    """Past L-minute return ending at t (yield bp, positive = price up)."""
    idx = np.arange(DEC_START, DEC_END)
    return 1e4 * (cl_ff[:, idx - 1] / cl_ff[:, idx - lookback - 1] - 1.0) / dur


def compute_fwd_and_stress(  # noqa: PLR0917
    op: FloatArr,
    cl_ff: FloatArr,
    ticks: FloatArr,
    horizon: int,
    root: str,
    delay: int = 0,
) -> tuple[BoolArr, FloatArr, FloatArr]:
    """Entry-valid mask, forward yield-bp return, and one-tick + $2.50 stress cost (yield bp)."""
    idx = np.arange(DEC_START, DEC_END) + delay
    ep = op[:, idx]
    xo = op[:, idx + horizon]
    xp = np.where(np.isfinite(xo), xo, cl_ff[:, idx + horizon - 1])
    valid = np.isfinite(ep) & np.isfinite(xp)
    dur = DURATION[root]
    fwd = 1e4 * (xp / ep - 1.0) / dur
    stress = (1e4 * ticks[:, None] / ep + 1e4 * 2.5 / (ep / 100.0 * FACE[root])) / dur
    return valid, fwd, stress


def compute_gross_split_mats(
    op: FloatArr, cl_ff: FloatArr, horizon: int, root: str
) -> tuple[FloatArr, FloatArr]:
    """Compute exact 0->1m and 1->h yield-bp return matrices for decision clocks t."""
    idx = np.arange(DEC_START, DEC_END)
    p0 = op[:, idx]
    p1_o = op[:, idx + 1]
    p1 = np.where(np.isfinite(p1_o), p1_o, cl_ff[:, idx])
    ph_o = op[:, idx + horizon]
    ph = np.where(np.isfinite(ph_o), ph_o, cl_ff[:, idx + horizon - 1])
    dur = DURATION[root]
    r_0_1 = 1e4 * (p1 / p0 - 1.0) / dur
    r_1_h = 1e4 * (ph / p1 - 1.0) / dur
    return r_0_1, r_1_h


def rolling_quantiles_spans(
    abs_mat: FloatArr, win_id: npt.NDArray[np.int8], qs: tuple[float, ...]
) -> FloatArr:
    """Causal 20-day (min 10) quantiles over decision clocks; restarts cleanly after holdout gap."""
    n_days = abs_mat.shape[0]
    out = np.full((len(qs), n_days), np.nan, dtype=np.float64)
    for mask in ((win_id == 0) | (win_id == 1), win_id == 2):
        idxs = np.flatnonzero(mask)
        for pos, d_i in enumerate(idxs):
            if pos < 10:
                continue
            prev = abs_mat[idxs[max(0, pos - 20) : pos]]
            flat = prev[np.isfinite(prev)]
            if len(flat) > 0:
                out[:, d_i] = np.percentile(flat, qs)
    return out


def rolling_rms_spans(mat: FloatArr, win_id: npt.NDArray[np.int8], *, tod: bool = True) -> FloatArr:
    """Causal 20-day (min 10) RMS scale; restarts cleanly after holdout gap."""
    n_days, n_clk = mat.shape
    scale = np.full((n_days, n_clk), np.nan, dtype=np.float64)
    for mask in ((win_id == 0) | (win_id == 1), win_id == 2):
        idxs = np.flatnonzero(mask)
        m_n = len(idxs)
        if m_n == 0:
            continue
        sub = mat[idxs]
        sq = np.where(np.isfinite(sub), sub * sub, 0.0)
        cnt = np.isfinite(sub).astype(np.float64)
        cs_sq = np.zeros((m_n + 1, n_clk), dtype=np.float64)
        cs_cnt = np.zeros((m_n + 1, n_clk), dtype=np.float64)
        np.cumsum(sq, axis=0, out=cs_sq[1:])
        np.cumsum(cnt, axis=0, out=cs_cnt[1:])
        p_idx = np.arange(m_n)
        lo = np.maximum(0, p_idx - 20)
        s_sq = cs_sq[p_idx] - cs_sq[lo]
        s_cnt = cs_cnt[p_idx] - cs_cnt[lo]
        if tod:
            sc = np.full((m_n, n_clk), np.nan)
            ok = (p_idx[:, None] >= 10) & (s_cnt > 0)
            np.sqrt(np.divide(s_sq, s_cnt, out=np.zeros_like(s_sq), where=ok), out=sc, where=ok)
            sc[sc == 0.0] = np.nan
            scale[idxs] = sc
        else:
            tot_sq = s_sq.sum(axis=1)
            tot_cnt = s_cnt.sum(axis=1)
            sc1 = np.full(m_n, np.nan)
            ok1 = (p_idx >= 10) & (tot_cnt > 0)
            sc1[ok1] = np.sqrt(tot_sq[ok1] / tot_cnt[ok1])
            sc1[sc1 == 0.0] = np.nan
            scale[idxs] = sc1[:, None]
    return scale


def rolling_pos_mean_spans(
    mat: FloatArr, win_id: npt.NDArray[np.int8], *, tod: bool = True
) -> FloatArr:
    """Causal 20-day (min 10) positive mean (e.g. same-minute volume); restarts after holdout."""
    n_days, n_clk = mat.shape
    out = np.full((n_days, n_clk), np.nan, dtype=np.float64)
    for mask in ((win_id == 0) | (win_id == 1), win_id == 2):
        idxs = np.flatnonzero(mask)
        m_n = len(idxs)
        if m_n == 0:
            continue
        sub = mat[idxs]
        val = np.where(np.isfinite(sub), sub, 0.0)
        cnt = np.isfinite(sub).astype(np.float64)
        cs_v = np.zeros((m_n + 1, n_clk), dtype=np.float64)
        cs_c = np.zeros((m_n + 1, n_clk), dtype=np.float64)
        np.cumsum(val, axis=0, out=cs_v[1:])
        np.cumsum(cnt, axis=0, out=cs_c[1:])
        p_idx = np.arange(m_n)
        lo = np.maximum(0, p_idx - 20)
        sv = cs_v[p_idx] - cs_v[lo]
        sc = cs_c[p_idx] - cs_c[lo]
        if tod:
            mm = np.full((m_n, n_clk), np.nan)
            ok = (p_idx[:, None] >= 10) & (sc > 0)
            np.divide(sv, sc, out=mm, where=ok)
            mm[mm <= 0.0] = np.nan
            out[idxs] = mm
        else:
            tv = sv.sum(axis=1)
            tc = sc.sum(axis=1)
            mm1 = np.full(m_n, np.nan)
            ok1 = (p_idx >= 10) & (tc > 0)
            mm1[ok1] = tv[ok1] / tc[ok1]
            mm1[mm1 <= 0.0] = np.nan
            out[idxs] = mm1[:, None]
    return out


def simulate_non_overlapping(  # noqa: PLR0917
    sig: FloatArr,
    trig: BoolArr,
    active_day: BoolArr,
    fwd_bp: FloatArr,
    cost_desk_bp: float | FloatArr,
    stress_bp: FloatArr,
    horizon: int,
) -> dict[str, Any]:
    """Vectorized one-position-at-a-time trade simulation across all days."""
    n_days, n_clk = sig.shape
    next_free = np.zeros(n_days, dtype=np.int32)
    taken = np.zeros((n_days, n_clk), dtype=bool)
    for c in range(n_clk):
        can = trig[:, c] & (c >= next_free)
        taken[:, c] = can
        next_free = np.where(can, c + horizon, next_free)
    abs_sig = np.abs(sig)
    gross_m = np.where(taken, sig * fwd_bp, 0.0)
    desk_m = np.where(taken, sig * fwd_bp - abs_sig * cost_desk_bp, 0.0)
    stress_m = np.where(taken, sig * fwd_bp - abs_sig * stress_bp, 0.0)
    units_m = np.where(taken, abs_sig, 0.0)
    return {
        "taken": taken,
        "gross_m": gross_m,
        "desk_m": desk_m,
        "stress_m": stress_m,
        "daily_gross": np.where(active_day, gross_m.sum(axis=1), np.nan),
        "daily_desk": np.where(active_day, desk_m.sum(axis=1), np.nan),
        "daily_stress": np.where(active_day, stress_m.sum(axis=1), np.nan),
        "daily_units": np.where(active_day, units_m.sum(axis=1), np.nan),
        "n_trades_day": np.where(active_day, taken.sum(axis=1), 0),
    }


def summarize_daily_window(
    daily: FloatArr,
    n_trades_day: npt.NDArray[Any],
    mask: BoolArr,
    trade_mat: FloatArr | None = None,
    taken: BoolArr | None = None,
) -> dict[str, Any]:
    """Compute window statistics on the daily P&L series plus trade-level metrics."""
    ok = mask & np.isfinite(daily)
    v = daily[ok]
    n_days = len(v)
    if n_days == 0:
        return {"n_days": 0, "trades": 0, "n_trades": 0}
    tr_sum = float(n_trades_day[ok].sum())
    tr_val: int | float = round(tr_sum, 2) if abs(tr_sum - round(tr_sum)) > 1e-6 else round(tr_sum)
    sd = float(v.std(ddof=1)) if n_days > 1 else math.nan
    nz = v[v != 0.0]
    out: dict[str, Any] = {
        "n_days": n_days,
        "trades": tr_val,
        "n_trades": tr_val,
        "trades_per_day": float(tr_sum / n_days),
        "mean_net_per_trade_bp": float(v.sum() / tr_sum) if tr_sum > 0 else math.nan,
        "daily_net_bp": float(v.mean()),
        "usd_per_day": float(v.mean() * 1000.0 * SIZE_K),
        "usd_per_day_3k": float(v.mean() * 1000.0 * SIZE_K),
        "nw_t": nw_t(v),
        "hit_rate_day": float((nz > 0.0).mean()) if len(nz) > 0 else math.nan,
        "sharpe_annual": float(v.mean() / sd * math.sqrt(252.0)) if sd > 0 else math.nan,
    }
    if trade_mat is not None and taken is not None:
        tr_vals = trade_mat[ok][taken[ok]]
        out["hit_rate_trade"] = float((tr_vals > 0.0).mean()) if len(tr_vals) > 0 else math.nan
    return out


def summarize_gross_split(  # noqa: PLR0917
    sig: FloatArr,
    taken: BoolArr,
    active_day: BoolArr,
    r_0_1: FloatArr,
    r_1_h: FloatArr,
    mask: BoolArr,
) -> dict[str, Any]:
    """Summarize 0->1m vs 1->h gross P&L decomposition on the exact taken trades."""
    ok_d = mask & active_day
    tk = taken[ok_d]
    n_tr = int(tk.sum())
    g01_m = np.where(taken, sig * r_0_1, 0.0)
    g1h_m = np.where(taken, sig * r_1_h, 0.0)
    d01 = np.where(active_day, g01_m.sum(axis=1), np.nan)[ok_d]
    d1h = np.where(active_day, g1h_m.sum(axis=1), np.nan)[ok_d]
    valid_01 = g01_m[ok_d][tk]
    valid_1h = g1h_m[ok_d][tk]
    m01 = float(np.nanmean(valid_01)) if n_tr > 0 else math.nan
    m1h = float(np.nanmean(valid_1h)) if n_tr > 0 else math.nan
    tot = m01 + m1h
    share_1h = float(m1h / tot) if (math.isfinite(tot) and abs(tot) > 1e-9) else math.nan
    return {
        "n_trades": n_tr,
        "gross_0_to_1_bp_per_trade": m01,
        "gross_1_to_h_bp_per_trade": m1h,
        "gross_0_to_1_daily_bp": float(np.nanmean(d01)) if len(d01) else math.nan,
        "gross_1_to_h_daily_bp": float(np.nanmean(d1h)) if len(d1h) else math.nan,
        "gross_0_to_1_nw_t": nw_t(d01),
        "gross_1_to_h_nw_t": nw_t(d1h),
        "share_gross_in_1_to_h": share_1h,
    }


def concentration(daily: FloatArr, days: list[dt.date], mask: BoolArr) -> dict[str, Any]:
    """Median, 5% winsorised mean & t, largest abs day & drop-it stats, exact LOO t range."""
    idxs = np.flatnonzero(mask & np.isfinite(daily))
    v = daily[idxs]
    n = len(v)
    if n < 12:
        return {"n_days": n}
    q05, q95 = np.percentile(v, [5.0, 95.0])
    w = np.clip(v, q05, q95)
    top_i = int(np.argmax(np.abs(v)))
    v_drop = np.delete(v, top_i)
    loo_min = math.inf
    loo_max = -math.inf
    for i in range(n):
        ti = nw_t(np.delete(v, i))
        if math.isfinite(ti):
            loo_min = min(loo_min, ti)
            loo_max = max(loo_max, ti)
    return {
        "median_bp": float(np.median(v)),
        "winsorised_mean_bp": float(w.mean()),
        "winsorised_t": nw_t(w),
        "largest_abs_day_bp": float(v[top_i]),
        "largest_abs_day": str(days[int(idxs[top_i])]),
        "mean_without_it_bp": float(v_drop.mean()),
        "t_without_it": nw_t(v_drop),
        "leave_one_out_t_range": [
            float(loo_min) if math.isfinite(loo_min) else math.nan,
            float(loo_max) if math.isfinite(loo_max) else math.nan,
        ],
    }


def by_year_summary(
    daily_desk: FloatArr,
    daily_gross: FloatArr,
    n_trades_day: npt.NDArray[Any],
    years: IntArr,
) -> dict[str, dict[str, Any]]:
    """Per-calendar-year daily desk and gross statistics."""
    out: dict[str, dict[str, Any]] = {}
    for y in sorted({int(x) for x in years}):
        my = years == y
        sd = summarize_daily_window(daily_desk, n_trades_day, my)
        sg = summarize_daily_window(daily_gross, n_trades_day, my)
        if sd.get("n_days", 0) == 0:
            continue
        sd["daily_gross_bp"] = sg["daily_net_bp"]
        sd["mean_gross_per_trade_bp"] = sg["mean_net_per_trade_bp"]
        sd["gross_nw_t"] = sg["nw_t"]
        out[str(y)] = sd
    return out


def holm(pvals: list[float]) -> list[float]:
    """Holm step-down adjusted p-values in input order."""
    order = np.argsort(pvals)
    m = len(pvals)
    adj = np.empty(m, dtype=np.float64)
    run = 0.0
    for rank, i in enumerate(order):
        run = max(run, min(1.0, (m - rank) * pvals[int(i)]))
        adj[int(i)] = run
    return [float(x) for x in adj]


def deflated_sharpe(  # noqa: PLR0917
    sr_daily: float, n: int, trials: int, skew: float, kurt: float, var: float
) -> float:
    """Bailey and Lopez de Prado (2014) deflated Sharpe probability on daily observations."""
    if not (math.isfinite(sr_daily) and n > 2 and trials >= 2 and var > 0):
        return math.nan
    emc = 0.5772156649
    sr0 = math.sqrt(var) * (
        (1.0 - emc) * stats.norm.ppf(1.0 - 1.0 / trials)
        + emc * stats.norm.ppf(1.0 - 1.0 / (trials * math.e))
    )
    den = math.sqrt(max(1.0 - skew * sr_daily + (kurt - 1.0) / 4.0 * sr_daily**2, 1e-12))
    return float(stats.norm.cdf((sr_daily - sr0) * math.sqrt(n - 1) / den))


def cluster_ols(y_mat: FloatArr, x_mats: list[FloatArr]) -> dict[str, Any]:
    """OLS with day-clustered sandwich SEs on (D, C) matrices."""
    ok = np.isfinite(y_mat)
    for xm in x_mats:
        ok &= np.isfinite(xm)
    n_g = y_mat.shape[0]
    d_ids = np.broadcast_to(np.arange(n_g)[:, None], y_mat.shape)[ok]
    y = y_mat[ok]
    x_cols = [np.ones_like(y), *[xm[ok] for xm in x_mats]]
    x_mat = np.column_stack(x_cols)
    beta = np.linalg.lstsq(x_mat, y, rcond=None)[0]
    resid = y - x_mat @ beta
    k = x_mat.shape[1]
    scores = np.zeros((n_g, k), dtype=np.float64)
    for j in range(k):
        np.add.at(scores[:, j], d_ids, x_mat[:, j] * resid)
    xtx_inv = np.linalg.inv(x_mat.T @ x_mat)
    cov = xtx_inv @ (scores.T @ scores) @ xtx_inv * (n_g / max(n_g - 1, 1))
    se = np.sqrt(np.diag(cov))
    t_vals = beta / se
    ss_tot = float(np.sum((y - y.mean()) ** 2))
    r2 = 1.0 - float(np.sum(resid**2)) / ss_tot if ss_tot > 0 else math.nan
    return {
        "n_obs": len(y),
        "n_days": len(np.unique(d_ids)),
        "beta": [float(b) for b in beta],
        "se_clustered": [float(s) for s in se],
        "t_clustered": [float(t) for t in t_vals],
        "r2": float(r2),
    }


def desk_view_private_book(
    daily_gross: FloatArr,
    daily_units: FloatArr,
    mask: BoolArr,
    legs: tuple[str, ...],
    dcost: dict[str, desk_cost.DeskCost],
) -> dict[str, Any]:
    """Private multi-size desk view (C5: written ONLY to desk_view_private.json).

    Each order size ``k`` (USD thousands of DV01) is the per-order size on each leg
    (matching the binding DECISION SIZE convention). Never writes cost parameters.
    """
    ok = mask & np.isfinite(daily_gross) & np.isfinite(daily_units)
    dg = daily_gross[ok]
    du = daily_units[ok]
    tot_u = float(du.sum())
    n_days = len(dg)
    gross_per_unit = float(dg.sum() / tot_u) if tot_u > 0 else math.nan
    m_legs = len(legs)
    models = [dcost[r] for r in legs]
    eff_model = desk_cost.DeskCost(
        name="+".join(legs),
        c1_bp=float(np.mean([m.c1_bp for m in models])),
        c2_bp_per_k=float(np.mean([m.c2_bp_per_k for m in models])),
        dv01_min_k=float(max(m.dv01_min_k for m in models)),
        dv01_max_k=float(min(m.dv01_max_k for m in models)),
    )
    k_star, pnl_trade_per_k = (
        eff_model.max_pnl_size(gross_per_unit, orders=2)
        if math.isfinite(gross_per_unit)
        else (0.0, 0.0)
    )
    tpd = tot_u / n_days if n_days > 0 else 0.0
    by_size: dict[str, Any] = {}
    for k in DESK_SIZE_GRID:
        if any(k < m.dv01_min_k or k > m.dv01_max_k for m in models):
            continue
        rt = float(np.mean([m.round_trip_bp(k) for m in models]))
        net_d = dg - du * rt
        sd = float(net_d.std(ddof=1)) if n_days > 1 else math.nan
        entry: dict[str, Any] = {
            "usd_per_day": float(net_d.mean() * 1000.0 * k),
            "nw_t": nw_t(net_d),
            "sharpe_annual": float(net_d.mean() / sd * math.sqrt(252.0)) if sd > 0 else math.nan,
        }
        if m_legs > 1:
            entry["usd_per_day_all_legs_at_k_each"] = float(net_d.mean() * 1000.0 * k * m_legs)
        by_size[f"{int(k)}k"] = entry
    out: dict[str, Any] = {
        "legs": list(legs),
        "size_basis": "per_order_dv01_k",
        "max_pnl_size_k_dv01_per_order": float(k_star),
        "max_pnl_usd_per_trade_per_leg_equiv": float(pnl_trade_per_k),
        "max_pnl_usd_per_day_per_leg_equiv": float(pnl_trade_per_k * tpd),
        "by_size_dv01": by_size,
    }
    if m_legs > 1:
        out["max_pnl_usd_per_day_all_legs"] = float(pnl_trade_per_k * tpd * m_legs)
    return out


def _nanmean_stack(mats: list[FloatArr]) -> FloatArr:
    """Warning-free nanmean across a list of same-shaped float64 matrices."""
    stack = np.stack(mats, axis=0)
    finite = np.isfinite(stack)
    cnt = finite.sum(axis=0)
    total = np.where(finite, stack, 0.0).sum(axis=0)
    out = np.full(stack.shape[1:], np.nan, dtype=np.float64)
    np.divide(total, cnt, out=out, where=cnt > 0)
    return out


def _root_flow_arrays(
    grids: dict[str, dict[str, Any]],
    root: str,
    win_id: npt.NDArray[np.int8],
    flow_mode: str,
) -> tuple[FloatArr, FloatArr]:
    """Return (buy, sell) minute arrays for ``root`` aligned to ``win_id`` calendar."""
    g = grids[root]
    if flow_mode == "tick":
        return g["tf_b"], g["tf_s"]
    if flow_mode == "true_in_calib":
        is_c = (win_id == 2)[:, None]
        return np.where(is_c, g["fl_b"], g["tf_b"]), np.where(is_c, g["fl_s"], g["tf_s"])
    if flow_mode == "true_only":
        return g["fl_b"], g["fl_s"]
    msg = f"Unknown flow_mode: {flow_mode}"
    raise ValueError(msg)


def _align_root_to_cal(
    grids: dict[str, dict[str, Any]], root: str, target_days: list[dt.date]
) -> tuple[FloatArr, FloatArr]:
    """Slice ``root`` (e.g. TN) onto ``target_days`` (calibration year); raises if missing."""
    g = grids[root]
    d_map = {d: i for i, d in enumerate(g["days"])}
    idx = [d_map[d] for d in target_days]
    return g["fl_b"][idx], g["fl_s"][idx]


def compute_signal_matrix(  # noqa: PLR0912, PLR0915
    grids: dict[str, dict[str, Any]],
    signal_name: str,
    lookback: int,
    *,
    flow_mode: str,
    own_root: str | None = None,
    calib_only: bool = False,
) -> tuple[FloatArr, BoolArr]:
    """Compute any Round-2 causal signal matrix and its breadth/validity mask.

    All rolling denominators use strictly prior 20 trading days (min 10) and never bridge
    the removed 2023-01..2025-11 holdout gap.
    """
    ref = grids["ZF"]
    if calib_only:
        mc = ref["win_id"] == 2
        win_id = ref["win_id"][mc]
        target_days = [d for d, f in zip(ref["days"], mc, strict=True) if f]
    else:
        mc = np.ones(len(ref["days"]), dtype=bool)
        win_id = ref["win_id"]
        target_days = ref["days"]

    def get_bs(r: str) -> tuple[FloatArr, FloatArr]:
        if calib_only:
            if flow_mode == "true_only":
                return _align_root_to_cal(grids, r, target_days)
            g = grids[r]
            d_map = {d: i for i, d in enumerate(g["days"])}
            idx = [d_map[d] for d in target_days]
            return g["tf_b"][idx], g["tf_s"][idx]
        return _root_flow_arrays(grids, r, win_id, flow_mode)

    if signal_name == "imb_z":
        if own_root is None:
            msg = "own_root required for imb_z"
            raise ValueError(msg)
        b_arr, s_arr = get_bs(own_root)
        imb = compute_imbalance(b_arr, s_arr, lookback)
        sc = rolling_rms_spans(imb, win_id, tod=False)
        sig = imb / sc
        return sig, np.isfinite(sig)

    strip = BASKET6 if signal_name in ("csv_vol6", "cimb6_z") else BASKET5
    if signal_name in ("csvz5", "csvz5_broad"):
        z_parts: list[FloatArr] = []
        sv_parts: list[FloatArr] = []
        for r in strip:
            b_arr, s_arr = get_bs(r)
            sv = window_sum(b_arr, lookback) - window_sum(s_arr, lookback)
            sv_parts.append(sv)
            z_parts.append(sv / rolling_rms_spans(sv, win_id, tod=True))
        if signal_name == "csvz5_broad":
            sig = _nanmean_stack([np.clip(z, -6.0, 6.0) for z in z_parts])
            sgn_sig = np.sign(sig)
            agree = np.zeros_like(sig, dtype=np.int32)
            for sv in sv_parts:
                agree += (np.isfinite(sv) & (np.sign(sv) == sgn_sig) & (sgn_sig != 0)).astype(
                    np.int32
                )
            return sig, np.isfinite(sig) & (agree >= 4)
        sig = _nanmean_stack(z_parts)
        return sig, np.isfinite(sig)

    if signal_name in ("csv_vol5", "csv_vol5_broad", "csv_vol6"):
        z_parts = []
        sv_parts = []
        for r in strip:
            b_arr, s_arr = get_bs(r)
            sb = window_sum(b_arr, lookback)
            ss = window_sum(s_arr, lookback)
            sv = sb - ss
            tv = sb + ss
            imb = np.full_like(tv, np.nan)
            np.divide(sv, tv, out=imb, where=tv > 0)
            mean_tv = rolling_pos_mean_spans(tv, win_id, tod=True)
            rms_imb = rolling_rms_spans(imb, win_id, tod=False)
            z_r = sv / (mean_tv * rms_imb)
            sv_parts.append(sv)
            z_parts.append(z_r)
        if signal_name == "csv_vol5_broad":
            sig = _nanmean_stack([np.clip(z, -6.0, 6.0) for z in z_parts])
            sgn_sig = np.sign(sig)
            agree = np.zeros_like(sig, dtype=np.int32)
            for sv in sv_parts:
                agree += (np.isfinite(sv) & (np.sign(sv) == sgn_sig) & (sgn_sig != 0)).astype(
                    np.int32
                )
            return sig, np.isfinite(sig) & (agree >= 4)
        sig = _nanmean_stack(z_parts)
        return sig, np.isfinite(sig)

    if signal_name in ("cimb5_z", "cimb6_z"):
        imb_parts = []
        for r in strip:
            b_arr, s_arr = get_bs(r)
            imb_parts.append(compute_imbalance(b_arr, s_arr, lookback))
        raw = _nanmean_stack(imb_parts)
        sc = rolling_rms_spans(raw, win_id, tod=False)
        sig = raw / sc
        return sig, np.isfinite(sig)

    msg = f"Unknown signal_name: {signal_name}"
    raise ValueError(msg)


def run_causal_selfcheck(grids: dict[str, dict[str, Any]]) -> dict[str, Any]:  # noqa: PLR0915
    """Verify corrupting bars and flow from minute t onward leaves decision at t unchanged.

    Tests cut points across development, validation and calibration for H1, H2, and every
    Round-2 signal (csvz5, csvz5_broad, csv_vol5, csv_vol6, cimb5_z, cimb6_z, imb_z),
    plus negative controls verifying corrupting minute t - 1 alters the signal.
    """
    zn = grids["ZN"]
    win_id = zn["win_id"]
    imb_base = np.where(
        (win_id == 2)[:, None],
        compute_imbalance(zn["fl_b"], zn["fl_s"], 5),
        compute_imbalance(zn["tf_b"], zn["tf_s"], 5),
    )
    ret_base = compute_past_ret(zn["cl_ff"], 5, DURATION["ZN"])
    thr_base = rolling_quantiles_spans(np.abs(imb_base), win_id, (80.0,))[0]
    rthr_base = rolling_quantiles_spans(np.abs(ret_base), win_id, (90.0,))[0]

    r2_base = {
        "csvz5": compute_signal_matrix(grids, "csvz5", 10, flow_mode="true_in_calib")[0],
        "csvz5_broad": compute_signal_matrix(grids, "csvz5_broad", 10, flow_mode="true_in_calib")[
            0
        ],
        "csv_vol5": compute_signal_matrix(grids, "csv_vol5", 10, flow_mode="true_in_calib")[0],
        "cimb5_z": compute_signal_matrix(grids, "cimb5_z", 5, flow_mode="true_in_calib")[0],
        "imb_z_ZB": compute_signal_matrix(
            grids, "imb_z", 5, flow_mode="true_in_calib", own_root="ZB"
        )[0],
    }
    r2_cal6_base = {
        "csv_vol6": compute_signal_matrix(
            grids, "csv_vol6", 10, flow_mode="true_only", calib_only=True
        )[0],
        "cimb6_z": compute_signal_matrix(
            grids, "cimb6_z", 5, flow_mode="true_only", calib_only=True
        )[0],
    }

    dev_idx = np.flatnonzero(win_id == 0)
    val_idx = np.flatnonzero(win_id == 1)
    cal_idx = np.flatnonzero(win_id == 2)
    cuts = [
        (int(dev_idx[400]), 125),
        (int(dev_idx[1500]), 310),
        (int(val_idx[300]), 220),
        (int(val_idx[800]), 460),
        (int(cal_idx[120]), 260),
    ]

    h1_ok = True
    h2_ok = True
    r2_ok = True
    neg_ctrl_changed = True
    rng = np.random.default_rng(12345)

    for d_cut, m_cut in cuts:
        c_cut = m_cut - DEC_START
        cut_date = zn["days"][d_cut]
        corrupted: dict[str, dict[str, Any]] = {}
        for r in ROOTS:
            g = grids[r]
            d_r = next((i for i, dd in enumerate(g["days"]) if dd == cut_date), None)
            op_c = g["op"].copy()
            cl_c = g["cl"].copy()
            tfb_c = g["tf_b"].copy()
            tfs_c = g["tf_s"].copy()
            flb_c = g["fl_b"].copy()
            fls_c = g["fl_s"].copy()
            if d_r is not None:
                for arr, is_px in (
                    (op_c, True),
                    (cl_c, True),
                    (tfb_c, False),
                    (tfs_c, False),
                    (flb_c, False),
                    (fls_c, False),
                ):
                    if is_px:
                        arr[d_r, m_cut:] *= 1.37
                        arr[d_r + 1 :, :] *= 0.73
                    else:
                        arr[d_r, m_cut:] = arr[d_r, m_cut:] * 4.3 + rng.uniform(
                            10.0, 500.0, size=N_MIN - m_cut
                        )
                        arr[d_r + 1 :, :] = arr[d_r + 1 :, :] * 2.9 + 123.0
            corrupted[r] = {
                **g,
                "op": op_c,
                "cl": cl_c,
                "cl_ff": forward_fill_within_day(cl_c),
                "tf_b": tfb_c,
                "tf_s": tfs_c,
                "fl_b": flb_c,
                "fl_s": fls_c,
            }

        zn_c = corrupted["ZN"]
        imb_c = np.where(
            (win_id == 2)[:, None],
            compute_imbalance(zn_c["fl_b"], zn_c["fl_s"], 5),
            compute_imbalance(zn_c["tf_b"], zn_c["tf_s"], 5),
        )
        ret_c = compute_past_ret(zn_c["cl_ff"], 5, DURATION["ZN"])
        thr_c = rolling_quantiles_spans(np.abs(imb_c), win_id, (80.0,))[0]
        rthr_c = rolling_quantiles_spans(np.abs(ret_c), win_id, (90.0,))[0]

        h1_ok &= bool(
            np.allclose(imb_c[:d_cut], imb_base[:d_cut], atol=1e-12, equal_nan=True)
            and np.allclose(
                imb_c[d_cut, : c_cut + 1], imb_base[d_cut, : c_cut + 1], atol=1e-12, equal_nan=True
            )
            and np.allclose(thr_c[: d_cut + 1], thr_base[: d_cut + 1], atol=1e-12, equal_nan=True)
        )
        h2_ok &= bool(
            np.allclose(ret_c[:d_cut], ret_base[:d_cut], atol=1e-12, equal_nan=True)
            and np.allclose(
                ret_c[d_cut, : c_cut + 1], ret_base[d_cut, : c_cut + 1], atol=1e-12, equal_nan=True
            )
            and np.allclose(rthr_c[: d_cut + 1], rthr_base[: d_cut + 1], atol=1e-12, equal_nan=True)
        )

        r2_corr = {
            "csvz5": compute_signal_matrix(corrupted, "csvz5", 10, flow_mode="true_in_calib")[0],
            "csvz5_broad": compute_signal_matrix(
                corrupted, "csvz5_broad", 10, flow_mode="true_in_calib"
            )[0],
            "csv_vol5": compute_signal_matrix(corrupted, "csv_vol5", 10, flow_mode="true_in_calib")[
                0
            ],
            "cimb5_z": compute_signal_matrix(corrupted, "cimb5_z", 5, flow_mode="true_in_calib")[0],
            "imb_z_ZB": compute_signal_matrix(
                corrupted, "imb_z", 5, flow_mode="true_in_calib", own_root="ZB"
            )[0],
        }
        for s_k, s_base in r2_base.items():
            s_c = r2_corr[s_k]
            r2_ok &= bool(
                np.allclose(s_c[:d_cut], s_base[:d_cut], atol=1e-12, equal_nan=True)
                and np.allclose(
                    s_c[d_cut, : c_cut + 1], s_base[d_cut, : c_cut + 1], atol=1e-12, equal_nan=True
                )
            )
        if win_id[d_cut] == 2:
            c_pos = int(d_cut - cal_idx[0])
            for s_k, lb in (("csv_vol6", 10), ("cimb6_z", 5)):
                s_c6 = compute_signal_matrix(
                    corrupted, s_k, lb, flow_mode="true_only", calib_only=True
                )[0]
                s_b6 = r2_cal6_base[s_k]
                r2_ok &= bool(
                    np.allclose(s_c6[:c_pos], s_b6[:c_pos], atol=1e-12, equal_nan=True)
                    and np.allclose(
                        s_c6[c_pos, : c_cut + 1],
                        s_b6[c_pos, : c_cut + 1],
                        atol=1e-12,
                        equal_nan=True,
                    )
                )

        tfb_n = zn["tf_b"].copy()
        flb_n = zn["fl_b"].copy()
        tfb_n[d_cut, m_cut - 1] += 100_000.0
        flb_n[d_cut, m_cut - 1] += 100_000.0
        imb_n = (
            compute_imbalance(flb_n, zn["fl_s"], 5)
            if win_id[d_cut] == 2
            else compute_imbalance(tfb_n, zn["tf_s"], 5)
        )
        neg_ctrl_changed &= not math.isclose(
            float(imb_n[d_cut, c_cut]), float(imb_base[d_cut, c_cut]), abs_tol=1e-9
        )

    return {
        "n_cut_points": len(cuts),
        "h1_unchanged": h1_ok,
        "h2_unchanged": h2_ok,
        "round2_all_signals_unchanged": r2_ok,
        "signals_verified": [
            "I_5",
            "ret_5",
            "csvz5",
            "csvz5_broad",
            "csv_vol5",
            "csv_vol6",
            "cimb5_z",
            "cimb6_z",
            "imb_z_ZB",
        ],
        "negative_control_past_bar_changes_signal": neg_ctrl_changed,
        "passed": bool(h1_ok and h2_ok and r2_ok and neg_ctrl_changed),
    }


def run_h1_h2_placebo_fbp(  # noqa: PLR0915
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
    fomc_sched_set: set[dt.date],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    """Compute C1-C5 updated H1, H2, placebo, flow-beyond-price, and robustness checks."""
    zn = grids["ZN"]
    win_id = zn["win_id"]
    days = zn["days"]
    years = zn["years"]
    cost_zn = dcost["ZN"].round_trip_bp(SIZE_K)
    # C1 mandatory rule: block 13:59-14:55 on scheduled FOMC statement days;
    # pre-settlement 14:31-14:55 kept on non-FOMC days for pre-registered H1/H2.
    c1_mask = build_c1_clock_mask(days, fomc_sched_set, skip_presettlement=False)

    imb_tf = compute_imbalance(zn["tf_b"], zn["tf_s"], 5)
    imb_fl = compute_imbalance(zn["fl_b"], zn["fl_s"], 5)
    imb_comb = np.where((win_id == 2)[:, None], imb_fl, imb_tf)
    ret5 = compute_past_ret(zn["cl_ff"], 5, DURATION["ZN"])
    valid5, fwd5, stress5 = compute_fwd_and_stress(zn["op"], zn["cl_ff"], zn["ticks"], 5, "ZN")
    valid5_d1h, fwd5_d1h, stress5_d1h = compute_fwd_and_stress(
        zn["op"], zn["cl_ff"], zn["ticks"], 5, "ZN", delay=1
    )
    valid4_d1, fwd4_d1, stress4_d1 = compute_fwd_and_stress(
        zn["op"], zn["cl_ff"], zn["ticks"], 4, "ZN", delay=1
    )
    r01_zn, r15_zn = compute_gross_split_mats(zn["op"], zn["cl_ff"], 5, "ZN")

    thr80 = rolling_quantiles_spans(np.abs(imb_comb), win_id, (80.0,))[0]
    rthr80, rthr90 = rolling_quantiles_spans(np.abs(ret5), win_id, (80.0, 90.0))
    act_h1 = np.isfinite(thr80)
    trig_h1_pre_c1 = (
        act_h1[:, None]
        & valid5
        & np.isfinite(imb_comb)
        & (imb_comb != 0.0)
        & (np.abs(imb_comb) >= thr80[:, None])
    )
    trig_h1 = trig_h1_pre_c1 & c1_mask
    trig_h1_d1h = (
        act_h1[:, None]
        & c1_mask
        & valid5_d1h
        & np.isfinite(imb_comb)
        & (imb_comb != 0.0)
        & (np.abs(imb_comb) >= thr80[:, None])
    )
    trig_h1_d1s = (
        act_h1[:, None]
        & c1_mask
        & valid4_d1
        & np.isfinite(imb_comb)
        & (imb_comb != 0.0)
        & (np.abs(imb_comb) >= thr80[:, None])
    )

    sig_h1 = np.sign(imb_comb)
    sim_h1_pre_c1 = simulate_non_overlapping(
        sig_h1, trig_h1_pre_c1, act_h1, fwd5, cost_zn, stress5, 5
    )
    sim_h1 = simulate_non_overlapping(sig_h1, trig_h1, act_h1, fwd5, cost_zn, stress5, 5)
    sim_h1_d1h = simulate_non_overlapping(
        sig_h1, trig_h1_d1h, act_h1, fwd5_d1h, cost_zn, stress5_d1h, 5
    )
    sim_h1_d1s = simulate_non_overlapping(
        sig_h1, trig_h1_d1s, act_h1, fwd4_d1, cost_zn, stress4_d1, 5
    )

    def pack_sim(
        sim_d: dict[str, Any],
        *,
        include_detail: bool = False,
        sig_arr: FloatArr | None = None,
        act_arr: BoolArr | None = None,
        sim_d1h: dict[str, Any] | None = None,
        sim_d1s: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        res_w: dict[str, Any] = {"desk": {}, "gross": {}, "stress_1_tick": {}}
        if include_detail:
            res_w["concentration"] = {}
        if sig_arr is not None and act_arr is not None:
            res_w["gross_split_0_to_1_vs_1_to_h"] = {}
        if sim_d1h is not None:
            res_w["delay_1m_hold_h"] = {"desk": {}, "gross": {}, "stress_1_tick": {}}
        if sim_d1s is not None:
            res_w["delay_1m_same_exit"] = {"desk": {}, "gross": {}, "stress_1_tick": {}}
        for w, wc in WIN_CODE.items():
            mw = win_id == wc
            res_w["desk"][w] = summarize_daily_window(
                sim_d["daily_desk"], sim_d["n_trades_day"], mw, sim_d["desk_m"], sim_d["taken"]
            )
            res_w["gross"][w] = summarize_daily_window(
                sim_d["daily_gross"], sim_d["n_trades_day"], mw, sim_d["gross_m"], sim_d["taken"]
            )
            res_w["stress_1_tick"][w] = summarize_daily_window(
                sim_d["daily_stress"], sim_d["n_trades_day"], mw, sim_d["stress_m"], sim_d["taken"]
            )
            if include_detail:
                res_w["concentration"][w] = concentration(sim_d["daily_desk"], days, mw)
            if sig_arr is not None and act_arr is not None:
                res_w["gross_split_0_to_1_vs_1_to_h"][w] = summarize_gross_split(
                    sig_arr, sim_d["taken"], act_arr, r01_zn, r15_zn, mw
                )
            if sim_d1h is not None:
                res_w["delay_1m_hold_h"]["desk"][w] = summarize_daily_window(
                    sim_d1h["daily_desk"], sim_d1h["n_trades_day"], mw
                )
                res_w["delay_1m_hold_h"]["gross"][w] = summarize_daily_window(
                    sim_d1h["daily_gross"], sim_d1h["n_trades_day"], mw
                )
                res_w["delay_1m_hold_h"]["stress_1_tick"][w] = summarize_daily_window(
                    sim_d1h["daily_stress"], sim_d1h["n_trades_day"], mw
                )
            if sim_d1s is not None:
                res_w["delay_1m_same_exit"]["desk"][w] = summarize_daily_window(
                    sim_d1s["daily_desk"], sim_d1s["n_trades_day"], mw
                )
                res_w["delay_1m_same_exit"]["gross"][w] = summarize_daily_window(
                    sim_d1s["daily_gross"], sim_d1s["n_trades_day"], mw
                )
                res_w["delay_1m_same_exit"]["stress_1_tick"][w] = summarize_daily_window(
                    sim_d1s["daily_stress"], sim_d1s["n_trades_day"], mw
                )
        if include_detail:
            res_w["by_year"] = by_year_summary(
                sim_d["daily_desk"], sim_d["daily_gross"], sim_d["n_trades_day"], years
            )
        return res_w

    h1_out = pack_sim(
        sim_h1,
        include_detail=True,
        sig_arr=sig_h1,
        act_arr=act_h1,
        sim_d1h=sim_h1_d1h,
        sim_d1s=sim_h1_d1s,
    )
    h1_out["c1_clock_rule"] = (
        "No new entries 13:59-14:55 on scheduled FOMC statement days (fomc_events.csv "
        "scheduled==1); pre-settlement 14:31-14:55 retained on non-FOMC days."
    )
    h1_out["round1_pre_c1_comparison"] = {
        w: summarize_daily_window(
            sim_h1_pre_c1["daily_desk"], sim_h1_pre_c1["n_trades_day"], win_id == wc
        )
        for w, wc in WIN_CODE.items()
    }

    is_dev = win_id == 0
    is_val = win_id == 1
    pre_mdp2 = np.array([d <= MDP2_END for d in days], dtype=bool)
    not_deg = ~zn["degraded"]
    h1_out["robustness"] = {
        "dev_pre_mdp3_to_2015_11_19": summarize_daily_window(
            sim_h1["daily_desk"], sim_h1["n_trades_day"], is_dev & pre_mdp2
        ),
        "dev_post_mdp3_from_2015_11_20": summarize_daily_window(
            sim_h1["daily_desk"], sim_h1["n_trades_day"], is_dev & (~pre_mdp2)
        ),
        "dev_excl_degraded": summarize_daily_window(
            sim_h1["daily_desk"], sim_h1["n_trades_day"], is_dev & not_deg
        ),
        "val_excl_degraded": summarize_daily_window(
            sim_h1["daily_desk"], sim_h1["n_trades_day"], is_val & not_deg
        ),
    }

    # H2 (C1 applied) + delayed entry & gross split + |r_5| >= q90 sensitivity
    act_h2 = act_h1 & np.isfinite(rthr90)
    trig_h2 = trig_h1 & np.isfinite(ret5) & (np.abs(ret5) >= rthr90[:, None])
    trig_h2_d1h = trig_h1_d1h & np.isfinite(ret5) & (np.abs(ret5) >= rthr90[:, None])
    trig_h2_d1s = trig_h1_d1s & np.isfinite(ret5) & (np.abs(ret5) >= rthr90[:, None])
    sig_h2 = -np.sign(imb_comb)
    sim_h2 = simulate_non_overlapping(sig_h2, trig_h2, act_h2, fwd5, cost_zn, stress5, 5)
    sim_h2_d1h = simulate_non_overlapping(
        sig_h2, trig_h2_d1h, act_h2, fwd5_d1h, cost_zn, stress5_d1h, 5
    )
    sim_h2_d1s = simulate_non_overlapping(
        sig_h2, trig_h2_d1s, act_h2, fwd4_d1, cost_zn, stress4_d1, 5
    )
    trig_h2_ret = (
        act_h2[:, None]
        & c1_mask
        & valid5
        & np.isfinite(imb_comb)
        & (imb_comb != 0.0)
        & np.isfinite(ret5)
        & (np.abs(ret5) >= rthr90[:, None])
    )
    sim_h2_ret = simulate_non_overlapping(sig_h2, trig_h2_ret, act_h2, fwd5, cost_zn, stress5, 5)
    h2_out = pack_sim(
        sim_h2,
        include_detail=True,
        sig_arr=sig_h2,
        act_arr=act_h2,
        sim_d1h=sim_h2_d1h,
        sim_d1s=sim_h2_d1s,
    )
    h2_out["sensitivity_ret_decile_only"] = pack_sim(sim_h2_ret, include_detail=False)
    p_h1_dev = float(stats.norm.sf(h1_out["desk"]["development"]["nw_t"]))
    p_h2_dev = float(stats.norm.sf(h2_out["desk"]["development"]["nw_t"]))
    h2_out["own_two_test_holm_p_dev"] = holm([p_h1_dev, p_h2_dev])[1]

    # Placebo (C1 applied): flow of random donor day drawn from previous 20 (same clock)
    rng = np.random.default_rng(42)
    placebo_out: dict[str, Any] = {}
    for w, wc in WIN_CODE.items():
        m_idx = np.flatnonzero(win_id == wc)
        span_idx = np.flatnonzero((win_id == 0) | (win_id == 1)) if wc != 2 else m_idx
        pos_map = {int(d): p for p, d in enumerate(span_idx)}
        g_list, d_list, dt_list, s_list = [], [], [], []
        seed0_desk: dict[str, Any] = {}
        seed0_gross: dict[str, Any] = {}
        seed0_stress: dict[str, Any] = {}
        for draw in range(20):
            imb_pl = np.full_like(imb_comb, np.nan)
            for d_i in m_idx:
                p = pos_map[int(d_i)]
                if p < 10:
                    continue
                donor = span_idx[int(rng.integers(max(0, p - 20), p))]
                imb_pl[d_i] = imb_comb[donor]
            trig_pl = (
                act_h1[:, None]
                & c1_mask
                & valid5
                & np.isfinite(imb_pl)
                & (imb_pl != 0.0)
                & (np.abs(imb_pl) >= thr80[:, None])
            )
            sim_pl = simulate_non_overlapping(
                np.sign(imb_pl), trig_pl, act_h1, fwd5, cost_zn, stress5, 5
            )
            mw = win_id == wc
            sd = summarize_daily_window(sim_pl["daily_desk"], sim_pl["n_trades_day"], mw)
            sg = summarize_daily_window(sim_pl["daily_gross"], sim_pl["n_trades_day"], mw)
            ss = summarize_daily_window(sim_pl["daily_stress"], sim_pl["n_trades_day"], mw)
            if draw == 0:
                seed0_desk, seed0_gross, seed0_stress = sd, sg, ss
            g_list.append(sg["daily_net_bp"])
            d_list.append(sd["daily_net_bp"])
            dt_list.append(sd["nw_t"])
            s_list.append(ss["daily_net_bp"])
        placebo_out[w] = {
            "seed42_desk": seed0_desk,
            "seed42_gross": seed0_gross,
            "seed42_stress": seed0_stress,
            "mc20_mean_gross_bp": float(np.mean(g_list)),
            "mc20_sd_gross_bp": float(np.std(g_list, ddof=1)),
            "mc20_mean_desk_bp": float(np.mean(d_list)),
            "mc20_mean_desk_nw_t": float(np.mean(dt_list)),
            "mc20_mean_stress_bp": float(np.mean(s_list)),
        }

    # Flow beyond price (C1 applied to trigger rules)
    act_r = np.isfinite(rthr80)
    trig_pm = (
        act_r[:, None]
        & c1_mask
        & valid5
        & np.isfinite(ret5)
        & (ret5 != 0.0)
        & (np.abs(ret5) >= rthr80[:, None])
    )
    sim_pm = simulate_non_overlapping(np.sign(ret5), trig_pm, act_r, fwd5, cost_zn, stress5, 5)
    sim_swap = simulate_non_overlapping(
        np.sign(ret5),
        trig_h1 & np.isfinite(ret5) & (ret5 != 0.0),
        act_h1,
        fwd5,
        cost_zn,
        stress5,
        5,
    )

    regs: dict[str, Any] = {}
    for label, src, wc in (
        ("development_tickflow", imb_tf, 0),
        ("validation_tickflow", imb_tf, 1),
        ("calibration_trueflow", imb_fl, 2),
        ("calibration_tickflow", imb_tf, 2),
    ):
        mw = win_id == wc
        i_w, r_w, y_w = src[mw], ret5[mw], fwd5[mw]
        ok = np.isfinite(i_w) & np.isfinite(r_w) & np.isfinite(y_w)
        corr_ir = float(np.corrcoef(i_w[ok], r_w[ok])[0, 1])
        regs[label] = {
            "corr_I5_ret5": corr_ir,
            "univariate_I5": cluster_ols(y_w, [i_w]),
            "univariate_ret5": cluster_ols(y_w, [r_w]),
            "joint_I5_and_ret5": cluster_ols(y_w, [i_w, r_w]),
            "joint_non_overlapping_5m": cluster_ols(y_w[:, ::5], [i_w[:, ::5], r_w[:, ::5]]),
        }

    fbp_out = {
        "price_momentum_rule": pack_sim(sim_pm, include_detail=False),
        "price_sign_on_h1_triggers": pack_sim(sim_swap, include_detail=False),
        "regressions_fwd5_bp": regs,
    }

    # Horizon & delay+1m decomposition on ZN (development, C1 applied)
    decay_diag: dict[str, Any] = {"continuation_q80": {}, "reversal_q80_r90": {}}
    m_dev = win_id == 0
    for lbl, dly, hor in (
        ("0_to_1", 0, 1),
        ("0_to_5", 0, 5),
        ("1_to_5", 1, 4),
        ("0_to_15", 0, 15),
        ("1_to_15", 1, 14),
        ("0_to_30", 0, 30),
        ("1_to_30", 1, 29),
        ("0_to_60", 0, 60),
    ):
        vd, fd, sd = compute_fwd_and_stress(
            zn["op"][m_dev], zn["cl_ff"][m_dev], zn["ticks"][m_dev], hor, "ZN", delay=dly
        )
        t_c = (
            act_h1[m_dev, None]
            & c1_mask[m_dev]
            & vd
            & np.isfinite(imb_tf[m_dev])
            & (imb_tf[m_dev] != 0.0)
            & (np.abs(imb_tf[m_dev]) >= thr80[m_dev, None])
        )
        sc = simulate_non_overlapping(
            np.sign(imb_tf[m_dev]), t_c, act_h1[m_dev], fd, cost_zn, sd, max(hor, 5)
        )
        t_r = t_c & np.isfinite(ret5[m_dev]) & (np.abs(ret5[m_dev]) >= rthr90[m_dev, None])
        sr = simulate_non_overlapping(
            -np.sign(imb_tf[m_dev]), t_r, act_h2[m_dev], fd, cost_zn, sd, max(hor, 5)
        )
        all_t = np.ones(int(m_dev.sum()), dtype=bool)
        decay_diag["continuation_q80"][lbl] = {
            "gross": summarize_daily_window(sc["daily_gross"], sc["n_trades_day"], all_t),
            "desk": summarize_daily_window(sc["daily_desk"], sc["n_trades_day"], all_t),
        }
        decay_diag["reversal_q80_r90"][lbl] = {
            "gross": summarize_daily_window(sr["daily_gross"], sr["n_trades_day"], all_t),
            "desk": summarize_daily_window(sr["daily_desk"], sr["n_trades_day"], all_t),
        }

    bundle = {
        "h1": h1_out,
        "h2": h2_out,
        "placebo": placebo_out,
        "flow_beyond_price": fbp_out,
        "zn_decay_delay_diagnostic_dev": decay_diag,
    }
    return bundle, sim_h1, sim_h1_pre_c1


def run_prereg_family_and_conditioners(  # noqa: PLR0912, PLR0915
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
    sim_h1_pre_c1: dict[str, Any],
    fomc_sched_set: set[dt.date],
) -> tuple[dict[str, Any], list[float]]:
    """Evaluate 336 pre-registered cells (C1 applied) + 5 H1 conditioners, Holm (341), DSR."""
    daily_desk_store: dict[tuple[str, int, int, int, str], FloatArr] = {}
    daily_gross_store: dict[tuple[str, int, int, int, str], FloatArr] = {}
    daily_stress_store: dict[tuple[str, int, int, int, str], FloatArr] = {}
    nt_store: dict[tuple[str, int, int, int, str], npt.NDArray[Any]] = {}
    family_rows: list[dict[str, Any]] = []
    dev_daily_srs: list[float] = []

    for r in ROOTS:
        g = grids[r]
        win_id = g["win_id"]
        m_dv = (win_id == 0) | (win_id == 1)
        win_dv = win_id[m_dv]
        days_dv = [d for d, f in zip(g["days"], m_dv, strict=True) if f]
        c1_dv = build_c1_clock_mask(days_dv, fomc_sched_set, skip_presettlement=False)
        op_dv, cl_dv, tk_dv = g["op"][m_dv], g["cl_ff"][m_dv], g["ticks"][m_dv]
        tfb_dv, tfs_dv = g["tf_b"][m_dv], g["tf_s"][m_dv]
        dur = DURATION[r]
        cost_r = dcost[r].round_trip_bp(SIZE_K)
        fwd_cache = {
            h: compute_fwd_and_stress(op_dv, cl_dv, tk_dv, h, r, delay=0) for h in (1, 5, 15, 30)
        }
        m_dev = win_dv == 0
        m_val = win_dv == 1

        for lookback in (1, 5, 15):
            imb = compute_imbalance(tfb_dv, tfs_dv, lookback)
            ret = compute_past_ret(cl_dv, lookback, dur)
            q80, q95 = rolling_quantiles_spans(np.abs(imb), win_dv, (80.0, 95.0))
            r90 = rolling_quantiles_spans(np.abs(ret), win_dv, (90.0,))[0]
            for q_lbl, q_arr in ((80, q80), (95, q95)):
                for direction in ("continuation", "reversal"):
                    act = (
                        np.isfinite(q_arr)
                        if direction == "continuation"
                        else (np.isfinite(q_arr) & np.isfinite(r90))
                    )
                    base_trig = (
                        act[:, None]
                        & c1_dv
                        & np.isfinite(imb)
                        & (imb != 0.0)
                        & (np.abs(imb) >= q_arr[:, None])
                    )
                    if direction == "reversal":
                        base_trig = base_trig & np.isfinite(ret) & (np.abs(ret) >= r90[:, None])
                        sig = -np.sign(imb)
                    else:
                        sig = np.sign(imb)
                    for h in (1, 5, 15, 30):
                        val_m, fwd_m, stress_m = fwd_cache[h]
                        sm = simulate_non_overlapping(
                            sig, base_trig & val_m, act, fwd_m, cost_r, stress_m, h
                        )
                        key = (r, lookback, h, q_lbl, direction)
                        daily_desk_store[key] = sm["daily_desk"]
                        daily_gross_store[key] = sm["daily_gross"]
                        daily_stress_store[key] = sm["daily_stress"]
                        nt_store[key] = sm["n_trades_day"]
                        sd_dev = summarize_daily_window(sm["daily_desk"], sm["n_trades_day"], m_dev)
                        sd_val = summarize_daily_window(sm["daily_desk"], sm["n_trades_day"], m_val)
                        sg_dev = summarize_daily_window(
                            sm["daily_gross"], sm["n_trades_day"], m_dev
                        )
                        sg_val = summarize_daily_window(
                            sm["daily_gross"], sm["n_trades_day"], m_val
                        )
                        ss_dev = summarize_daily_window(
                            sm["daily_stress"], sm["n_trades_day"], m_dev
                        )
                        ss_val = summarize_daily_window(
                            sm["daily_stress"], sm["n_trades_day"], m_val
                        )
                        sr_d = sd_dev.get("sharpe_annual", math.nan) / math.sqrt(252.0)
                        dev_daily_srs.append(sr_d)
                        family_rows.append(
                            {
                                "cell": f"{r}|L{lookback}|h{h}|q{q_lbl}|{direction}",
                                "root": r,
                                "L": lookback,
                                "h": h,
                                "threshold_pct": q_lbl,
                                "direction": direction,
                                "development": sd_dev,
                                "validation": sd_val,
                                "gross_development_bp": sg_dev.get("daily_net_bp", math.nan),
                                "gross_development_nw_t": sg_dev.get("nw_t", math.nan),
                                "gross_validation_bp": sg_val.get("daily_net_bp", math.nan),
                                "stress_development_nw_t": ss_dev.get("nw_t", math.nan),
                                "stress_validation_nw_t": ss_val.get("nw_t", math.nan),
                            }
                        )

    zn_dv_win = grids["ZN"]["win_id"][(grids["ZN"]["win_id"] == 0) | (grids["ZN"]["win_id"] == 1)]
    m_dev_b = zn_dv_win == 0
    m_val_b = zn_dv_win == 1
    for lookback in (1, 5, 15):
        for q_lbl in (80, 95):
            for direction in ("continuation", "reversal"):
                for h in (1, 5, 15, 30):
                    dd_b = np.mean(
                        [daily_desk_store[(b, lookback, h, q_lbl, direction)] for b in BASKET4],
                        axis=0,
                    )
                    dg_b = np.mean(
                        [daily_gross_store[(b, lookback, h, q_lbl, direction)] for b in BASKET4],
                        axis=0,
                    )
                    ds_b = np.mean(
                        [daily_stress_store[(b, lookback, h, q_lbl, direction)] for b in BASKET4],
                        axis=0,
                    )
                    nt_b = np.mean(
                        [nt_store[(b, lookback, h, q_lbl, direction)] for b in BASKET4],
                        axis=0,
                    )
                    key = ("basket", lookback, h, q_lbl, direction)
                    daily_desk_store[key] = dd_b
                    sd_dev = summarize_daily_window(dd_b, nt_b, m_dev_b)
                    sd_val = summarize_daily_window(dd_b, nt_b, m_val_b)
                    sg_dev = summarize_daily_window(dg_b, nt_b, m_dev_b)
                    sg_val = summarize_daily_window(dg_b, nt_b, m_val_b)
                    ss_dev = summarize_daily_window(ds_b, nt_b, m_dev_b)
                    ss_val = summarize_daily_window(ds_b, nt_b, m_val_b)
                    dev_daily_srs.append(sd_dev.get("sharpe_annual", math.nan) / math.sqrt(252.0))
                    family_rows.append(
                        {
                            "cell": f"basket|L{lookback}|h{h}|q{q_lbl}|{direction}",
                            "root": "basket",
                            "L": lookback,
                            "h": h,
                            "threshold_pct": q_lbl,
                            "direction": direction,
                            "development": sd_dev,
                            "validation": sd_val,
                            "gross_development_bp": sg_dev.get("daily_net_bp", math.nan),
                            "gross_development_nw_t": sg_dev.get("nw_t", math.nan),
                            "gross_validation_bp": sg_val.get("daily_net_bp", math.nan),
                            "stress_development_nw_t": ss_dev.get("nw_t", math.nan),
                            "stress_validation_nw_t": ss_val.get("nw_t", math.nan),
                        }
                    )

    # 5 pre-registered conditioners on pre-C1 H1 (so FOMC 14:00-14:55 contrast is non-empty)
    zn = grids["ZN"]
    m_dev_z = zn["win_id"] == 0
    d_dev = [d for d, f in zip(zn["days"], m_dev_z, strict=True) if f]
    daily_h1 = sim_h1_pre_c1["daily_desk"][m_dev_z]
    desk_m = sim_h1_pre_c1["desk_m"][m_dev_z]
    taken_m = sim_h1_pre_c1["taken"][m_dev_z]
    act_dev = np.isfinite(daily_h1)
    clks = np.arange(DEC_START, DEC_END)

    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_events.csv")
    fomc_realized = set(pd.to_datetime(fomc["date"]).dt.date)
    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    bls_0830 = set(pd.to_datetime(bls["date"]).dt.date)

    b_defs = {
        "08:35-10:30": (clks >= 95) & (clks < 210),
        "10:30-13:30": (clks >= 210) & (clks < 390),
        "13:30-14:55": (clks >= 390) & (clks <= 475),
    }
    tod_buckets: dict[str, Any] = {}
    y_tr_list, g_tr_list, d_tr_list = [], [], []
    for b_i, (b_lbl, b_mask) in enumerate(b_defs.items()):
        t_sub = taken_m & b_mask[None, :]
        vals = desk_m[t_sub]
        d_sub = np.where(act_dev, np.where(t_sub, desk_m, 0.0).sum(axis=1), np.nan)
        tod_buckets[b_lbl] = {
            "trades": int(t_sub.sum()),
            "mean_net_per_trade_bp": float(vals.mean()) if len(vals) else math.nan,
            "daily_net_bp": float(np.nanmean(d_sub)),
            "nw_t": nw_t(d_sub),
        }
        day_ids = np.broadcast_to(np.arange(len(d_dev))[:, None], t_sub.shape)[t_sub]
        y_tr_list.append(vals)
        g_tr_list.append(np.full(len(vals), b_i, dtype=np.int32))
        d_tr_list.append(day_ids)
    y_all = np.concatenate(y_tr_list)
    g_all = np.concatenate(g_tr_list)
    d_all = np.concatenate(d_tr_list)
    x_tod = np.column_stack(
        [np.ones_like(y_all), (g_all == 1).astype(float), (g_all == 2).astype(float)]
    )
    b_tod = np.linalg.lstsq(x_tod, y_all, rcond=None)[0]
    r_tod = y_all - x_tod @ b_tod
    n_g = len(d_dev)
    s_tod = np.zeros((n_g, 3), dtype=np.float64)
    for j in range(3):
        np.add.at(s_tod[:, j], d_all, x_tod[:, j] * r_tod)
    xi_tod = np.linalg.inv(x_tod.T @ x_tod)
    cov_tod = xi_tod @ (s_tod.T @ s_tod) @ xi_tod * (n_g / (n_g - 1))
    wald_tod = float(b_tod[1:] @ np.linalg.inv(cov_tod[1:, 1:]) @ b_tod[1:])
    p_tod = float(stats.chi2.sf(wald_tod, df=2))

    is_bls = np.array([d in bls_0830 for d in d_dev], dtype=bool)
    a_bls, b_bls = daily_h1[act_dev & is_bls], daily_h1[act_dev & (~is_bls)]
    t_bls = float(stats.ttest_ind(a_bls, b_bls, equal_var=False).statistic)
    p_bls = float(2.0 * stats.norm.sf(abs(t_bls)))

    is_fomc = np.array([d in fomc_realized for d in d_dev], dtype=bool)
    m_1400 = (clks >= 420) & (clks <= 475)
    d_1400 = np.where(act_dev, np.where(taken_m & m_1400[None, :], desk_m, 0.0).sum(axis=1), np.nan)
    a_fomc, b_fomc = d_1400[act_dev & is_fomc], d_1400[act_dev & (~is_fomc)]
    t_fomc = float(stats.ttest_ind(a_fomc, b_fomc, equal_var=False).statistic)
    p_fomc = float(2.0 * stats.norm.sf(abs(t_fomc)))

    r5_dev = compute_past_ret(zn["cl_ff"][m_dev_z], 5, DURATION["ZN"])
    day_rv = np.sqrt(np.nanmean(r5_dev[:, ::5] ** 2, axis=1))
    rv20 = pd.Series(day_rv).rolling(20, min_periods=10).mean().shift(1).to_numpy()
    rv_med = pd.Series(rv20).rolling(252, min_periods=120).median().shift(1).to_numpy()
    vol_ok = act_dev & np.isfinite(rv20) & np.isfinite(rv_med)
    hi_vol = rv20 > rv_med
    a_vol, b_vol = daily_h1[vol_ok & hi_vol], daily_h1[vol_ok & (~hi_vol)]
    t_vol = float(stats.ttest_ind(a_vol, b_vol, equal_var=False).statistic)
    p_vol = float(2.0 * stats.norm.sf(abs(t_vol)))

    m_set = (clks >= 470) & (clks <= 475)
    t_set_arr = taken_m & m_set[None, :]
    t_non_arr = taken_m & (~m_set[None, :])
    y_set, y_non = desk_m[t_set_arr], desk_m[t_non_arr]
    y_s_all = np.concatenate([y_non, y_set])
    x_s = np.column_stack(
        [np.ones_like(y_s_all), np.concatenate([np.zeros(len(y_non)), np.ones(len(y_set))])]
    )
    d_s_all = np.concatenate(
        [
            np.broadcast_to(np.arange(n_g)[:, None], t_non_arr.shape)[t_non_arr],
            np.broadcast_to(np.arange(n_g)[:, None], t_set_arr.shape)[t_set_arr],
        ]
    )
    b_s = np.linalg.lstsq(x_s, y_s_all, rcond=None)[0]
    r_s = y_s_all - x_s @ b_s
    sc_s = np.zeros((n_g, 2), dtype=np.float64)
    for j in range(2):
        np.add.at(sc_s[:, j], d_s_all, x_s[:, j] * r_s)
    xi_s = np.linalg.inv(x_s.T @ x_s)
    se_s = np.sqrt(np.diag(xi_s @ (sc_s.T @ sc_s) @ xi_s * (n_g / (n_g - 1))))
    t_set_stat = float(b_s[1] / se_s[1])
    p_set = float(2.0 * stats.norm.sf(abs(t_set_stat)))
    d_set = np.where(act_dev, np.where(t_set_arr, desk_m, 0.0).sum(axis=1), np.nan)

    conditioners: dict[str, Any] = {
        "time_of_day": {
            "buckets": tod_buckets,
            "wald_chi2_df2": wald_tod,
            "p_two_sided": p_tod,
        },
        "release_0830_days": {
            "n_true": len(a_bls),
            "mean_true_bp": float(a_bls.mean()),
            "n_false": len(b_bls),
            "mean_false_bp": float(b_bls.mean()),
            "welch_t": t_bls,
            "p_two_sided": p_bls,
        },
        "fomc_1400_1455": {
            "n_true": len(a_fomc),
            "mean_true_bp": float(a_fomc.mean()),
            "n_false": len(b_fomc),
            "mean_false_bp": float(b_fomc.mean()),
            "welch_t": t_fomc,
            "p_two_sided": p_fomc,
        },
        "high_vol_20d": {
            "n_true": len(a_vol),
            "mean_true_bp": float(a_vol.mean()),
            "n_false": len(b_vol),
            "mean_false_bp": float(b_vol.mean()),
            "welch_t": t_vol,
            "p_two_sided": p_vol,
        },
        "pre_settlement_1450_1455": {
            "trades_1450_1455": len(y_set),
            "mean_trade_1450_1455_bp": float(y_set.mean()),
            "trades_0835_1449": len(y_non),
            "mean_trade_0835_1449_bp": float(y_non.mean()),
            "daily_net_1450_1455_bp": float(np.nanmean(d_set)),
            "daily_nw_t_1450_1455": nw_t(d_set),
            "clustered_t_diff": t_set_stat,
            "p_two_sided": p_set,
        },
    }

    p_strat = [
        float(stats.norm.sf(c["development"]["nw_t"]))
        if math.isfinite(c["development"].get("nw_t", math.nan))
        else 1.0
        for c in family_rows
    ]
    p_cond = [p_tod, p_bls, p_fomc, p_vol, p_set]
    adj = holm(p_strat + p_cond)
    for c, a in zip(family_rows, adj[: len(family_rows)], strict=True):
        c["p_one_sided_dev"] = float(
            stats.norm.sf(c["development"]["nw_t"])
            if math.isfinite(c["development"].get("nw_t", math.nan))
            else 1.0
        )
        c["holm_p"] = a
    for c, a in zip(conditioners.values(), adj[len(family_rows) :], strict=True):
        c["holm_p"] = a

    best_c = max(family_rows, key=lambda c: c["development"].get("nw_t", -999.0))
    b_key = (
        best_c["root"],
        best_c["L"],
        best_c["h"],
        best_c["threshold_pct"],
        best_c["direction"],
    )
    if best_c["root"] == "basket":
        b_win = zn_dv_win
    else:
        g_b = grids[best_c["root"]]
        b_win = g_b["win_id"][(g_b["win_id"] == 0) | (g_b["win_id"] == 1)]
    b_ser = daily_desk_store[b_key][b_win == 0]
    b_ser = b_ser[np.isfinite(b_ser)]
    sr_var = float(np.nanvar(dev_daily_srs, ddof=1))
    best_dsr = deflated_sharpe(
        float(b_ser.mean() / b_ser.std(ddof=1)),
        len(b_ser),
        len(adj),
        float(stats.skew(b_ser)),
        float(stats.kurtosis(b_ser, fisher=False)),
        sr_var,
    )

    pos_both = [
        c
        for c in family_rows
        if c["development"].get("daily_net_bp", -1.0) > 0
        and c["validation"].get("daily_net_bp", -1.0) > 0
    ]
    pos_dev = sum(1 for c in family_rows if c["development"].get("daily_net_bp", -1.0) > 0)
    pos_val = [c for c in family_rows if c["validation"].get("daily_net_bp", -1.0) > 0]
    pos_gross_dev = sum(1 for c in family_rows if c.get("gross_development_bp", -1.0) > 0)

    return {
        "n_strategy_cells": len(family_rows),
        "n_conditioners": len(conditioners),
        "n_holm_tests": len(adj),
        "n_positive_desk_dev": pos_dev,
        "n_positive_desk_val": len(pos_val),
        "n_positive_desk_dev_and_val": len(pos_both),
        "n_positive_gross_dev": pos_gross_dev,
        "n_survive_holm_5pct": sum(1 for x in adj if x < 0.05),
        "trial_daily_sharpe_var_dev": sr_var,
        "best_cell": {
            "cell": best_c["cell"],
            "development": best_c["development"],
            "validation": best_c["validation"],
            "holm_p": best_c["holm_p"],
            "deflated_sharpe": best_dsr,
        },
        "top_10_by_dev_nw_t": sorted(
            family_rows, key=lambda c: c["development"].get("nw_t", -999.0), reverse=True
        )[:10],
        "positive_in_validation_only": [
            {"cell": c["cell"], "dev_bp": c["development"]["daily_net_bp"], "val": c["validation"]}
            for c in sorted(
                pos_val, key=lambda c: c["validation"].get("nw_t", -999.0), reverse=True
            )[:10]
        ],
        "cells": family_rows,
        "conditioners": conditioners,
    }, dev_daily_srs


def run_round1_exploratory(  # noqa: PLR0912, PLR0915
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
    prereg_srs: list[float],
    fomc_sched_set: set[dt.date],
) -> tuple[dict[str, Any], list[float], dict[str, Any]]:
    """Reproduce Round-1 exploratory trial Sharpes (for C4 DSR) and locked Round-1 rule."""
    zf = grids["ZF"]
    win_id = zf["win_id"]
    days = zf["days"]
    years = zf["years"]
    m_dev = win_id == 0
    m_cal = win_id == 2
    clks = np.arange(DEC_START, DEC_END)
    fomc_sched = np.array([d in fomc_sched_set for d in days], dtype=bool)
    fomc_dev = fomc_sched[m_dev]
    n_dev = int(m_dev.sum())

    exp_srs_dev: list[float] = []
    strip_srs_dev: list[float] = []
    axis_best: dict[str, dict[str, Any]] = {}
    axis_counts: dict[str, int] = {}

    def track(axis: str, label: str, dd: FloatArr, dg: FloatArr, nt: npt.NDArray[Any]) -> None:
        axis_counts[axis] = axis_counts.get(axis, 0) + 1
        ok = np.isfinite(dd)
        v = dd[ok]
        sd = float(v.std(ddof=1)) if len(v) > 1 else math.nan
        sr_d = float(v.mean() / sd) if sd > 0 else math.nan
        exp_srs_dev.append(sr_d)
        if axis == "strip_aggregate_flow":
            strip_srs_dev.append(sr_d)
        t_val = nw_t(v)
        cur = axis_best.get(axis)
        if math.isfinite(t_val) and (cur is None or t_val > cur["dev_nw_t"]):
            tr = float(nt[ok].sum())
            axis_best[axis] = {
                "variant": label,
                "dev_trades": round(tr),
                "dev_gross_per_trade_bp": float(dg[ok].sum() / tr) if tr > 0 else math.nan,
                "dev_daily_net_bp": float(v.mean()),
                "dev_usd_per_day_3k": float(v.mean() * 3000.0),
                "dev_nw_t": t_val,
                "dev_sharpe_annual": sr_d * math.sqrt(252.0) if math.isfinite(sr_d) else math.nan,
            }

    dev_g = {
        r: {k: grids[r][k][m_dev] for k in ("op", "cl_ff", "ticks", "tf_b", "tf_s")}
        for r in BASKET5
    }
    w_zero = np.zeros(n_dev, dtype=np.int8)

    for r in BASKET5:
        g = dev_g[r]
        dur = DURATION[r]
        cost_r = dcost[r].round_trip_bp(SIZE_K)
        fwd_map = {
            h: compute_fwd_and_stress(g["op"], g["cl_ff"], g["ticks"], h, r) for h in (5, 15, 30)
        }
        for lookback in (5, 15, 30):
            sb = window_sum(g["tf_b"], lookback)
            ss = window_sum(g["tf_s"], lookback)
            sv = sb - ss
            tv = sb + ss
            sv_z = sv / rolling_rms_spans(sv, w_zero, tod=True)
            sv_n = sv / rolling_rms_spans(tv, w_zero, tod=False)
            ret = compute_past_ret(g["cl_ff"], lookback, dur)
            ret_z = ret / rolling_rms_spans(ret, w_zero, tod=True)
            f_res = sv_z - 0.5 * ret_z
            f_exh = (
                np.sign(ret)
                * np.sqrt(np.maximum(0.0, np.abs(ret_z) * np.abs(sv_z)))
                * (np.sign(ret) == np.sign(sv))
            )
            for fname, fm in (
                ("sv_z_tod", sv_z),
                ("sv_norm", sv_n),
                ("flow_resid", f_res),
                ("exhaust", f_exh),
            ):
                act = np.isfinite(fm).any(axis=1)
                cuts = (2.5, 3.5) if fname != "sv_norm" else (0.5, 1.0)
                for zc in cuts:
                    base = act[:, None] & np.isfinite(fm) & (np.abs(fm) >= zc)
                    for h in (5, 15, 30):
                        vm, f_bp, s_bp = fwd_map[h]
                        for dlbl, sgn in (("cont", 1.0), ("fade", -1.0)):
                            sm = simulate_non_overlapping(
                                sgn * np.sign(fm), base & vm, act, f_bp, cost_r, s_bp, h
                            )
                            track(
                                "single_contract_norm",
                                f"{r}|L{lookback}|h{h}|{fname}|c{zc}|{dlbl}",
                                sm["daily_desk"],
                                sm["daily_gross"],
                                sm["n_trades_day"],
                            )

    for lookback in (10, 15, 30):
        svz = {}
        for r in BASKET5:
            sv = window_sum(dev_g[r]["tf_b"], lookback) - window_sum(dev_g[r]["tf_s"], lookback)
            svz[r] = sv / rolling_rms_spans(sv, w_zero, tod=True)
        fwd_10_15 = {
            (r, h): compute_fwd_and_stress(
                dev_g[r]["op"], dev_g[r]["cl_ff"], dev_g[r]["ticks"], h, r
            )
            for r in BASKET5
            for h in (10, 15, 30)
        }
        for src in BASKET5:
            act = np.isfinite(svz[src]).any(axis=1)
            base = act[:, None] & np.isfinite(svz[src]) & (np.abs(svz[src]) >= 3.0)
            for tgt in BASKET5:
                if src == tgt:
                    continue
                cost_t = dcost[tgt].round_trip_bp(SIZE_K)
                for h in (10, 15, 30):
                    vm, f_bp, s_bp = fwd_10_15[(tgt, h)]
                    for dlbl, sgn in (("cont", 1.0), ("fade", -1.0)):
                        sm = simulate_non_overlapping(
                            sgn * np.sign(svz[src]), base & vm, act, f_bp, cost_t, s_bp, h
                        )
                        track(
                            "cross_contract_flow",
                            f"{src}->{tgt}|L{lookback}|h{h}|z3.0|{dlbl}",
                            sm["daily_desk"],
                            sm["daily_gross"],
                            sm["n_trades_day"],
                        )
        for cname, la, lb in (
            ("2s10s_ZN-ZT", "ZN", "ZT"),
            ("5s10s_ZN-ZF", "ZN", "ZF"),
            ("5s30s_ZB-ZF", "ZB", "ZF"),
            ("10s30s_ZB-ZN", "ZB", "ZN"),
            ("30sUB_UB-ZB", "UB", "ZB"),
        ):
            fd = svz[la] - svz[lb]
            fd_z = fd / rolling_rms_spans(fd, w_zero, tod=True)
            act = np.isfinite(fd_z).any(axis=1)
            cost_sp = 0.5 * (dcost[la].round_trip_bp(SIZE_K) + dcost[lb].round_trip_bp(SIZE_K))
            for zc in (2.0, 3.0):
                base = act[:, None] & np.isfinite(fd_z) & (np.abs(fd_z) >= zc)
                for h in (10, 15, 30):
                    va, fa, sa = fwd_10_15[(la, h)]
                    vb, fb, sb_ = fwd_10_15[(lb, h)]
                    for dlbl, sgn in (("cont", 1.0), ("fade", -1.0)):
                        sm = simulate_non_overlapping(
                            sgn * np.sign(fd_z),
                            base & va & vb,
                            act,
                            0.5 * (fa - fb),
                            cost_sp,
                            0.5 * (sa + sb_),
                            h,
                        )
                        track(
                            "dv01_neutral_curves",
                            f"{cname}|L{lookback}|h{h}|z{zc}|{dlbl}",
                            sm["daily_desk"],
                            sm["daily_gross"],
                            sm["n_trades_day"],
                        )

        c4 = _nanmean_stack([svz[r] for r in BASKET4])
        c5 = _nanmean_stack([svz[r] for r in BASKET5])
        filters = {
            "all": np.ones((n_dev, N_CLK), dtype=bool),
            "no_fomc": np.broadcast_to((~fomc_dev)[:, None], (n_dev, N_CLK)),
            "no_fomc_settle": (~fomc_dev)[:, None] & (clks <= PRESETTLE_LAST_OK)[None, :],
            "no_0835_0900": np.broadcast_to((clks >= 120)[None, :], (n_dev, N_CLK)),
        }
        books = {
            "ZT": ("ZT",),
            "ZF": ("ZF",),
            "ZN": ("ZN",),
            "ZB": ("ZB",),
            "UB": ("UB",),
            "core3_ZF_ZN_ZB": ("ZF", "ZN", "ZB"),
            "basket4": ("ZF", "ZN", "ZB", "UB"),
        }
        for sname, smat in (("csvz4", c4), ("csvz5", c5)):
            act = np.isfinite(smat).any(axis=1)
            for zc in (2.5, 3.0):
                for flt_name, flt in filters.items():
                    for sz_name in ("flat", "cap2"):
                        if sz_name == "cap2" and flt_name not in ("all", "no_fomc_settle"):
                            continue
                        for h in (10, 15, 30):
                            per_r: dict[str, dict[str, Any]] = {}
                            for r in BASKET5:
                                vm, f_bp, s_bp = fwd_10_15[(r, h)]
                                tr_m = (
                                    act[:, None]
                                    & vm
                                    & flt
                                    & np.isfinite(smat)
                                    & (np.abs(smat) >= zc)
                                )
                                if sz_name == "flat":
                                    pos = -np.sign(smat)
                                    c_bp: float | FloatArr = dcost[r].round_trip_bp(SIZE_K)
                                else:
                                    scale_f = np.minimum(np.abs(smat) / zc, 2.0)
                                    pos = -np.sign(smat) * scale_f
                                    m_r = dcost[r]
                                    k_mat = np.minimum(SIZE_K * scale_f, m_r.dv01_max_k)
                                    c_bp = 2.0 * np.maximum(
                                        m_r.c1_bp + m_r.c2_bp_per_k * k_mat, 0.0
                                    )
                                per_r[r] = simulate_non_overlapping(
                                    pos, tr_m, act, f_bp, c_bp, s_bp, h
                                )
                            for bname, legs in books.items():
                                dd_b = np.mean([per_r[r]["daily_desk"] for r in legs], axis=0)
                                dg_b = np.mean([per_r[r]["daily_gross"] for r in legs], axis=0)
                                nt_b = np.mean([per_r[r]["n_trades_day"] for r in legs], axis=0)
                                track(
                                    "strip_aggregate_flow",
                                    f"{bname}|{sname}|L{lookback}|h{h}|z{zc}|{flt_name}|{sz_name}|fade",
                                    dd_b,
                                    dg_b,
                                    nt_b,
                                )

    # Round-1 locked best summary (at decision size 3k only; desk_view sent ONLY to private dict)
    csvz5_comb, _ = compute_signal_matrix(grids, "csvz5", 10, flow_mode="true_in_calib")
    csvz5_tf, _ = compute_signal_matrix(grids, "csvz5", 10, flow_mode="tick")
    act_comb = np.isfinite(csvz5_comb).any(axis=1)
    act_tf = np.isfinite(csvz5_tf).any(axis=1)
    flt_r1 = (~fomc_sched)[:, None] & (clks <= PRESETTLE_LAST_OK)[None, :]
    vm, f_bp, s_bp = compute_fwd_and_stress(zf["op"], zf["cl_ff"], zf["ticks"], 10, "ZF", delay=0)
    c_zf = dcost["ZF"].round_trip_bp(SIZE_K)
    sim_r1 = simulate_non_overlapping(
        -np.sign(csvz5_comb),
        act_comb[:, None] & vm & flt_r1 & np.isfinite(csvz5_comb) & (np.abs(csvz5_comb) >= 3.0),
        act_comb,
        f_bp,
        c_zf,
        s_bp,
        10,
    )
    sim_r1_tf = simulate_non_overlapping(
        -np.sign(csvz5_tf),
        act_tf[:, None] & vm & flt_r1 & np.isfinite(csvz5_tf) & (np.abs(csvz5_tf) >= 3.0),
        act_tf,
        f_bp,
        c_zf,
        s_bp,
        10,
    )
    locked_r1: dict[str, Any] = {"desk": {}, "gross": {}, "stress_1_tick": {}, "concentration": {}}
    for w, wc in WIN_CODE.items():
        mw = win_id == wc
        locked_r1["desk"][w] = summarize_daily_window(
            sim_r1["daily_desk"], sim_r1["n_trades_day"], mw, sim_r1["desk_m"], sim_r1["taken"]
        )
        locked_r1["gross"][w] = summarize_daily_window(
            sim_r1["daily_gross"], sim_r1["n_trades_day"], mw, sim_r1["gross_m"], sim_r1["taken"]
        )
        locked_r1["stress_1_tick"][w] = summarize_daily_window(
            sim_r1["daily_stress"], sim_r1["n_trades_day"], mw
        )
        locked_r1["concentration"][w] = concentration(sim_r1["daily_desk"], days, mw)
    locked_r1["calibration_tickflow_same_days"] = {
        "desk": summarize_daily_window(sim_r1_tf["daily_desk"], sim_r1_tf["n_trades_day"], m_cal),
        "gross": summarize_daily_window(sim_r1_tf["daily_gross"], sim_r1_tf["n_trades_day"], m_cal),
        "stress_1_tick": summarize_daily_window(
            sim_r1_tf["daily_stress"], sim_r1_tf["n_trades_day"], m_cal
        ),
    }
    locked_r1["by_year"] = by_year_summary(
        sim_r1["daily_desk"], sim_r1["daily_gross"], sim_r1["n_trades_day"], years
    )

    private_r1_dv = {
        w: desk_view_private_book(
            sim_r1["daily_gross"], sim_r1["daily_units"], win_id == wc, ("ZF",), dcost
        )
        for w, wc in WIN_CODE.items()
    }

    all_r1_srs = prereg_srs + exp_srs_dev
    dd_dev = sim_r1["daily_desk"][m_dev]
    dd_dev = dd_dev[np.isfinite(dd_dev)]
    sr_win = float(dd_dev.mean() / dd_dev.std(ddof=1))
    var_script = float(np.nanvar(all_r1_srs, ddof=1))
    var_strip = float(np.nanvar(strip_srs_dev, ddof=1))
    n_total_script = len(all_r1_srs) + 6
    n_total_with_pilots = 341 + 1 + 2 + 1 + PILOT_EXPLORATORY_VARIANTS
    locked_r1["deflated_sharpe_dev"] = {
        "n_trials_reproduced_in_script": n_total_script,
        "trial_daily_sharpe_var": var_script,
        "dsr_reproduced_script": deflated_sharpe(
            sr_win,
            len(dd_dev),
            n_total_script,
            float(stats.skew(dd_dev)),
            float(stats.kurtosis(dd_dev, fisher=False)),
            var_script,
        ),
        "n_trials_including_all_dev_pilots": n_total_with_pilots,
        "dsr_including_all_dev_pilots": deflated_sharpe(
            sr_win,
            len(dd_dev),
            n_total_with_pilots,
            float(stats.skew(dd_dev)),
            float(stats.kurtosis(dd_dev, fisher=False)),
            var_script,
        ),
        "n_trials_strip_flow_subset": len(strip_srs_dev),
        "strip_flow_subset_daily_sharpe_var": var_strip,
        "dsr_strip_flow_subset": deflated_sharpe(
            sr_win,
            len(dd_dev),
            len(strip_srs_dev),
            float(stats.skew(dd_dev)),
            float(stats.kurtosis(dd_dev, fisher=False)),
            var_strip,
        ),
    }

    exp_out = {
        "note": (
            "Round-1 development exploratory ledger preserved for C4 multiple-testing count "
            "and cross-sectional Sharpe variance; multi-size desk view moved to "
            "desk_view_private.json per C5."
        ),
        "n_exploratory_variants_reproduced_in_script": len(exp_srs_dev),
        "n_exploratory_variants_all_dev_pilots": PILOT_EXPLORATORY_VARIANTS,
        "axis_counts_in_script": axis_counts,
        "axis_best_development": axis_best,
        "locked_best_round1": locked_r1,
    }
    return exp_out, exp_srs_dev, private_r1_dv


def evaluate_variant(  # noqa: PLR0915
    spec: VariantSpec,
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
    fomc_sched_set: set[dt.date],
    *,
    flow_mode: str,
    calib_only: bool,
    sig_cache: dict[tuple[str, int, str, str | None, bool], tuple[FloatArr, BoolArr]],
    fwd_cache: dict[tuple[str, int, int, bool], tuple[BoolArr, FloatArr, FloatArr]],
    split_cache: dict[tuple[str, int, bool], tuple[FloatArr, FloatArr]],
) -> dict[str, Any]:
    """Evaluate one pre-declared Round-2 variant with exact basket costing and C1-C3 metrics."""
    legs = BOOK_LEGS[spec.book]
    own_root = legs[0] if spec.signal == "imb_z" else None
    s_key = (spec.signal, spec.lookback, flow_mode, own_root, calib_only)
    if s_key not in sig_cache:
        sig_cache[s_key] = compute_signal_matrix(
            grids,
            spec.signal,
            spec.lookback,
            flow_mode=flow_mode,
            own_root=own_root,
            calib_only=calib_only,
        )
    smat, smask = sig_cache[s_key]

    ref = grids["ZF"]
    if calib_only:
        mc = ref["win_id"] == 2
        days = [d for d, f in zip(ref["days"], mc, strict=True) if f]
        win_id = ref["win_id"][mc]
        years = ref["years"][mc]
    else:
        days = ref["days"]
        win_id = ref["win_id"]
        years = ref["years"]

    clk_mask = build_c1_clock_mask(
        days, fomc_sched_set, skip_presettlement=(spec.clock_filter == "c1_nosettle")
    )

    def get_book_fwd(horizon: int, delay: int) -> tuple[BoolArr, FloatArr, FloatArr]:
        v_all = np.ones((len(days), N_CLK), dtype=bool)
        f_list: list[FloatArr] = []
        s_list: list[FloatArr] = []
        for r in legs:
            fk = (r, horizon, delay, calib_only)
            if fk not in fwd_cache:
                g = grids[r]
                if calib_only:
                    d_map = {d: i for i, d in enumerate(g["days"])}
                    idx = [d_map[d] for d in days]
                    fwd_cache[fk] = compute_fwd_and_stress(
                        g["op"][idx], g["cl_ff"][idx], g["ticks"][idx], horizon, r, delay=delay
                    )
                else:
                    fwd_cache[fk] = compute_fwd_and_stress(
                        g["op"], g["cl_ff"], g["ticks"], horizon, r, delay=delay
                    )
            vr, fr, sr = fwd_cache[fk]
            v_all = v_all & vr
            f_list.append(fr)
            s_list.append(sr)
        return v_all, np.mean(f_list, axis=0), np.mean(s_list, axis=0)

    def get_book_split(horizon: int) -> tuple[FloatArr, FloatArr]:
        r01_list: list[FloatArr] = []
        r1h_list: list[FloatArr] = []
        for r in legs:
            sk = (r, horizon, calib_only)
            if sk not in split_cache:
                g = grids[r]
                if calib_only:
                    d_map = {d: i for i, d in enumerate(g["days"])}
                    idx = [d_map[d] for d in days]
                    split_cache[sk] = compute_gross_split_mats(
                        g["op"][idx], g["cl_ff"][idx], horizon, r
                    )
                else:
                    split_cache[sk] = compute_gross_split_mats(g["op"], g["cl_ff"], horizon, r)
            a, b = split_cache[sk]
            r01_list.append(a)
            r1h_list.append(b)
        return np.mean(r01_list, axis=0), np.mean(r1h_list, axis=0)

    # Binding DECISION SIZE: every leg order is priced strictly at USD 3k DV01 per order
    cost_desk = float(np.mean([dcost[r].round_trip_bp(SIZE_K) for r in legs]))
    act = np.isfinite(smat).any(axis=1)
    pos = -np.sign(smat)
    base_sig_trig = act[:, None] & clk_mask & smask & (np.abs(smat) >= spec.threshold)

    # Headline simulation (at spec.entry_delay and spec.horizon)
    v_main, f_main, s_main = get_book_fwd(spec.horizon, spec.entry_delay)
    sim_main = simulate_non_overlapping(
        pos, base_sig_trig & v_main, act, f_main, cost_desk, s_main, spec.horizon
    )

    # Bounce check: +1m delayed entry (if spec.entry_delay==0: d=1 hold h AND d=1 same exit h-1;
    # if spec.entry_delay==1: d=0 baseline AND d=2 extra delay)
    alt_d = spec.entry_delay + 1
    v_d1h, f_d1h, s_d1h = get_book_fwd(spec.horizon, alt_d)
    sim_d1h = simulate_non_overlapping(
        pos, base_sig_trig & v_d1h, act, f_d1h, cost_desk, s_d1h, spec.horizon
    )
    if spec.entry_delay == 0:
        v_d1s, f_d1s, s_d1s = get_book_fwd(spec.horizon - 1, 1)
        sim_d1s = simulate_non_overlapping(
            pos, base_sig_trig & v_d1s, act, f_d1s, cost_desk, s_d1s, spec.horizon
        )
        r_0_1, r_1_h = get_book_split(spec.horizon)
    else:
        # For explicit delay=1 variant, compare vs d=0 entry (0->h) and split 0->1 vs 1->(1+h)
        v_d0, f_d0, s_d0 = get_book_fwd(spec.horizon, 0)
        sim_d1s = simulate_non_overlapping(
            pos, base_sig_trig & v_d0, act, f_d0, cost_desk, s_d0, spec.horizon
        )
        r_0_1, _ = get_book_split(spec.horizon)
        r_1_h = f_main  # realized 1->(1+h) return on taken trades

    def pack_window(mw: BoolArr) -> dict[str, Any]:
        sd = summarize_daily_window(
            sim_main["daily_desk"],
            sim_main["n_trades_day"],
            mw,
            sim_main["desk_m"],
            sim_main["taken"],
        )
        sg = summarize_daily_window(
            sim_main["daily_gross"],
            sim_main["n_trades_day"],
            mw,
            sim_main["gross_m"],
            sim_main["taken"],
        )
        ss = summarize_daily_window(sim_main["daily_stress"], sim_main["n_trades_day"], mw)
        split = summarize_gross_split(pos, sim_main["taken"], act, r_0_1, r_1_h, mw)
        sd_d1h = summarize_daily_window(sim_d1h["daily_desk"], sim_d1h["n_trades_day"], mw)
        sg_d1h = summarize_daily_window(sim_d1h["daily_gross"], sim_d1h["n_trades_day"], mw)
        ss_d1h = summarize_daily_window(sim_d1h["daily_stress"], sim_d1h["n_trades_day"], mw)
        sd_d1s = summarize_daily_window(sim_d1s["daily_desk"], sim_d1s["n_trades_day"], mw)
        sg_d1s = summarize_daily_window(sim_d1s["daily_gross"], sim_d1s["n_trades_day"], mw)
        ss_d1s = summarize_daily_window(sim_d1s["daily_stress"], sim_d1s["n_trades_day"], mw)

        delay_key = "delay_1m_hold_h" if spec.entry_delay == 0 else "delay_2m_hold_h"
        alt_key = "delay_1m_same_exit" if spec.entry_delay == 0 else "unshifted_d0_reference"
        return {
            "n_days": sd["n_days"],
            "n_trades": sd["n_trades"],
            "trades_per_day": sd["trades_per_day"],
            "mean_net_per_trade_bp": sd["mean_net_per_trade_bp"],
            "daily_net_bp": sd["daily_net_bp"],
            "nw_t": sd["nw_t"],
            "sharpe_annual": sd["sharpe_annual"],
            "usd_per_day": sd["usd_per_day"],
            "stress_daily_net_bp": ss["daily_net_bp"],
            "stress_nw_t": ss["nw_t"],
            "gross_mean_per_trade_bp": sg["mean_net_per_trade_bp"],
            "gross_daily_bp": sg["daily_net_bp"],
            "gross_nw_t": sg["nw_t"],
            "hit_rate_day": sd["hit_rate_day"],
            "hit_rate_trade": sd.get("hit_rate_trade", math.nan),
            "gross_split_0_to_1_vs_1_to_h": split,
            delay_key: {
                "n_trades": sd_d1h["n_trades"],
                "trades_per_day": sd_d1h["trades_per_day"],
                "mean_net_per_trade_bp": sd_d1h["mean_net_per_trade_bp"],
                "mean_gross_per_trade_bp": sg_d1h["mean_net_per_trade_bp"],
                "daily_net_bp": sd_d1h["daily_net_bp"],
                "nw_t": sd_d1h["nw_t"],
                "sharpe_annual": sd_d1h["sharpe_annual"],
                "usd_per_day": sd_d1h["usd_per_day"],
                "stress_daily_net_bp": ss_d1h["daily_net_bp"],
                "stress_nw_t": ss_d1h["nw_t"],
            },
            alt_key: {
                "n_trades": sd_d1s["n_trades"],
                "mean_net_per_trade_bp": sd_d1s["mean_net_per_trade_bp"],
                "mean_gross_per_trade_bp": sg_d1s["mean_net_per_trade_bp"],
                "daily_net_bp": sd_d1s["daily_net_bp"],
                "nw_t": sd_d1s["nw_t"],
                "sharpe_annual": sd_d1s["sharpe_annual"],
                "usd_per_day": sd_d1s["usd_per_day"],
                "stress_daily_net_bp": ss_d1s["daily_net_bp"],
            },
        }

    return {
        "spec": spec,
        "legs": legs,
        "days": days,
        "win_id": win_id,
        "years": years,
        "smat": smat,
        "sim_main": sim_main,
        "sim_d1h": sim_d1h,
        "pack_window": pack_window,
    }


def run_round2_ofi1b(  # noqa: PLR0915
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
    fomc_sched_set: set[dt.date],
    r1_all_srs: list[float],
) -> tuple[dict[str, Any], dict[str, Any], dict[str, FloatArr], VariantSpec, list[float]]:
    """Run all 20 pre-declared OFI-1b variants (tick-rule flow), choose on development only."""
    sig_cache: dict[tuple[str, int, str, str | None, bool], tuple[FloatArr, BoolArr]] = {}
    fwd_cache: dict[tuple[str, int, int, bool], tuple[BoolArr, FloatArr, FloatArr]] = {}
    split_cache: dict[tuple[str, int, bool], tuple[FloatArr, FloatArr]] = {}

    evals: list[dict[str, Any]] = []
    rows_summary: list[dict[str, Any]] = []
    dev_srs_20: list[float] = []
    dev_pvals_20: list[float] = []

    for spec in OFI1B_VARIANTS:
        ev = evaluate_variant(
            spec,
            grids,
            dcost,
            fomc_sched_set,
            flow_mode="tick",
            calib_only=False,
            sig_cache=sig_cache,
            fwd_cache=fwd_cache,
            split_cache=split_cache,
        )
        mw_dev = ev["win_id"] == 0
        mw_val = ev["win_id"] == 1
        d_res = ev["pack_window"](mw_dev)
        v_res = ev["pack_window"](mw_val)
        evals.append({"spec": spec, "ev": ev, "dev": d_res, "val": v_res})
        sr_d = d_res["sharpe_annual"] / math.sqrt(252.0)
        dev_srs_20.append(sr_d)
        p1 = float(stats.norm.sf(d_res["nw_t"])) if math.isfinite(d_res["nw_t"]) else 1.0
        dev_pvals_20.append(p1)
        rows_summary.append(
            {
                "id": spec.vid,
                "label": spec.label(),
                "dev_n_trades": d_res["n_trades"],
                "dev_trades_per_day": d_res["trades_per_day"],
                "dev_daily_net_bp": d_res["daily_net_bp"],
                "dev_usd_per_day": d_res["usd_per_day"],
                "dev_nw_t": d_res["nw_t"],
                "dev_sharpe_annual": d_res["sharpe_annual"],
                "dev_gross_per_trade_bp": d_res["gross_mean_per_trade_bp"],
                "dev_gross_1_to_h_bp": d_res["gross_split_0_to_1_vs_1_to_h"][
                    "gross_1_to_h_bp_per_trade"
                ],
                "dev_stress_daily_net_bp": d_res["stress_daily_net_bp"],
                "val_n_trades": v_res["n_trades"],
                "val_daily_net_bp": v_res["daily_net_bp"],
                "val_usd_per_day": v_res["usd_per_day"],
                "val_nw_t": v_res["nw_t"],
                "val_sharpe_annual": v_res["sharpe_annual"],
                "val_gross_per_trade_bp": v_res["gross_mean_per_trade_bp"],
                "val_stress_daily_net_bp": v_res["stress_daily_net_bp"],
            }
        )

    holm_20 = holm(dev_pvals_20)
    for r_row, hp in zip(rows_summary, holm_20, strict=True):
        r_row["dev_holm_p_within_20"] = hp

    # Pre-committed development-only selection rule (never peeks at validation)
    eligible = [
        (i, item)
        for i, item in enumerate(evals)
        if item["dev"]["n_trades"] >= MIN_TRADES_OFI1B_DEV and math.isfinite(item["dev"]["nw_t"])
    ]
    win_idx, winner = max(eligible, key=lambda pair: pair[1]["dev"]["nw_t"])
    w_spec: VariantSpec = winner["spec"]
    w_ev = winner["ev"]
    w_dev = winner["dev"]
    w_val = winner["val"]
    w_win_id = w_ev["win_id"]
    w_days = w_ev["days"]

    # Calibration reference on the chosen OFI-1b rule (true flow vs tick flow)
    ev_cal_true = evaluate_variant(
        w_spec,
        grids,
        dcost,
        fomc_sched_set,
        flow_mode="true_only",
        calib_only=True,
        sig_cache=sig_cache,
        fwd_cache=fwd_cache,
        split_cache=split_cache,
    )
    cal_true_res = ev_cal_true["pack_window"](np.ones(len(ev_cal_true["days"]), dtype=bool))
    cal_tick_res = w_ev["pack_window"](w_win_id == 2)

    # Concentration & by-year on dev & val
    conc = {
        "development": concentration(w_ev["sim_main"]["daily_desk"], w_days, w_win_id == 0),
        "validation": concentration(w_ev["sim_main"]["daily_desk"], w_days, w_win_id == 1),
    }
    by_yr = by_year_summary(
        w_ev["sim_main"]["daily_desk"],
        w_ev["sim_main"]["daily_gross"],
        w_ev["sim_main"]["n_trades_day"],
        w_ev["years"],
    )

    # Flow-beyond-price OLS on the chosen OFI-1b signal vs common 5-root return z-score
    retz_parts = []
    for r in BASKET5:
        rr = compute_past_ret(grids[r]["cl_ff"], w_spec.lookback, DURATION[r])
        retz_parts.append(rr / rolling_rms_spans(rr, w_win_id, tod=True))
    cretz5 = _nanmean_stack(retz_parts)
    legs_w = w_ev["legs"]
    fwd_w_list = [
        compute_fwd_and_stress(
            grids[r]["op"],
            grids[r]["cl_ff"],
            grids[r]["ticks"],
            w_spec.horizon,
            r,
            delay=w_spec.entry_delay,
        )[1]
        for r in legs_w
    ]
    fwd_w_mat = np.mean(fwd_w_list, axis=0)
    fbp_ofi1b = {
        "development": cluster_ols(
            fwd_w_mat[w_win_id == 0], [w_ev["smat"][w_win_id == 0], cretz5[w_win_id == 0]]
        ),
        "validation": cluster_ols(
            fwd_w_mat[w_win_id == 1], [w_ev["smat"][w_win_id == 1], cretz5[w_win_id == 1]]
        ),
    }

    # C4 multiple testing: Holm within 20 + DSR under full Round 1 + Round 2 count
    dd_w = w_ev["sim_main"]["daily_desk"][w_win_id == 0]
    dd_w = dd_w[np.isfinite(dd_w)]
    sr_w = float(dd_w.mean() / dd_w.std(ddof=1))
    sk_w = float(stats.skew(dd_w))
    ku_w = float(stats.kurtosis(dd_w, fisher=False))
    var_20 = float(np.nanvar(dev_srs_20, ddof=1))
    full_srs = r1_all_srs + dev_srs_20
    var_full = float(np.nanvar(full_srs, ddof=1))
    n_script_total = len(full_srs) + 6
    n_full_incl_r1_pilots = 341 + 1 + 2 + 1 + PILOT_EXPLORATORY_VARIANTS + len(OFI1B_VARIANTS)

    mt_out = {
        "dev_holm_p_within_20": holm_20[win_idx],
        "n_trials_round2_ofi1b": len(OFI1B_VARIANTS),
        "var_daily_sharpe_within_20": var_20,
        "dsr_within_20": deflated_sharpe(sr_w, len(dd_w), len(OFI1B_VARIANTS), sk_w, ku_w, var_20),
        "n_trials_script_incl_round1": n_script_total,
        "var_daily_sharpe_full_script": var_full,
        "dsr_script_incl_round1": deflated_sharpe(
            sr_w, len(dd_w), n_script_total, sk_w, ku_w, var_full
        ),
        "n_trials_full_incl_round1_pilots": n_full_incl_r1_pilots,
        "dsr_full_incl_round1_pilots": deflated_sharpe(
            sr_w, len(dd_w), n_full_incl_r1_pilots, sk_w, ku_w, var_full
        ),
    }

    passes_gate = bool(w_dev["nw_t"] >= 2.5 and w_val["daily_net_bp"] > 0.0)
    gate_details = {
        "required": "development desk-net daily NW t >= 2.5 AND validation daily net > 0",
        "development_nw_t": w_dev["nw_t"],
        "validation_daily_net_bp": w_val["daily_net_bp"],
        "passes_gate": passes_gate,
    }

    # Private multi-size desk view (C5: goes ONLY to desk_view_private.json)
    private_dv = {
        "spec": w_spec.label(),
        "development": desk_view_private_book(
            w_ev["sim_main"]["daily_gross"],
            w_ev["sim_main"]["daily_units"],
            w_win_id == 0,
            legs_w,
            dcost,
        ),
        "validation": desk_view_private_book(
            w_ev["sim_main"]["daily_gross"],
            w_ev["sim_main"]["daily_units"],
            w_win_id == 1,
            legs_w,
            dcost,
        ),
        "calibration_trueflow": desk_view_private_book(
            ev_cal_true["sim_main"]["daily_gross"],
            ev_cal_true["sim_main"]["daily_units"],
            np.ones(len(ev_cal_true["days"]), dtype=bool),
            legs_w,
            dcost,
        ),
    }

    # Build combined series for Figure 2 (dev+val tickflow + calib trueflow)
    dd_comb = w_ev["sim_main"]["daily_desk"].copy()
    dd_comb[w_win_id == 2] = ev_cal_true["sim_main"]["daily_desk"]
    dd_d1_comb = w_ev["sim_d1h"]["daily_desk"].copy()
    dd_d1_comb[w_win_id == 2] = ev_cal_true["sim_d1h"]["daily_desk"]
    fig_series = {
        "ofi1b_dd_comb": dd_comb,
        "ofi1b_dd_tick_all": w_ev["sim_main"]["daily_desk"],
        "ofi1b_d1_comb": dd_d1_comb,
    }

    why_text = (
        f"Chosen on development only: {w_spec.label()} (dev {w_dev['daily_net_bp']:+.4f} bp/d, "
        f"${w_dev['usd_per_day']:+.0f}/d, NW t {w_dev['nw_t']:+.2f}, Sharpe "
        f"{w_dev['sharpe_annual']:+.2f}, {w_dev['trades_per_day']:.2f} trades/d; "
        f"val {w_val['daily_net_bp']:+.4f} bp/d, ${w_val['usd_per_day']:+.0f}/d, NW t "
        f"{w_val['nw_t']:+.2f}, Sharpe {w_val['sharpe_annual']:+.2f}). "
        f"{'Passes' if passes_gate else 'Fails'} the Amendment-1 gate, but falls far short of "
        "the desk's Sharpe 2-3 target: out-of-sample net edge is small (tens of USD/day at "
        "USD 3k DV01), one-tick stress is negative, and tick-rule flow degrades sharply in "
        "2025-2026 relative to true aggressor flow. A desk would NOT run this as a standalone "
        "aggressive-crossing book; at best it is a tiny liquidity-provision sleeve or a "
        "passive-execution / quoting-skew input."
    )

    out = {
        "spec": w_spec.to_dict(),
        "variants_declared": [v.to_dict() for v in OFI1B_VARIANTS],
        "n_variants": len(OFI1B_VARIANTS),
        "selection_rule": (
            f"Highest development (2010-2018) desk-net daily NW t at USD 3k DV01 among "
            f"the 20 pre-declared variants with >= {MIN_TRADES_OFI1B_DEV} development trades."
        ),
        "development": w_dev,
        "validation": w_val,
        "calibration_trueflow_reference": cal_true_res,
        "calibration_tickflow_reference": cal_tick_res,
        "concentration": conc,
        "by_year": by_yr,
        "flow_beyond_price": fbp_ofi1b,
        "multiple_testing": mt_out,
        "passes_gate": passes_gate,
        "gate_details": gate_details,
        "why_a_desk_would_trade_it": why_text,
        "all_variants_summary": rows_summary,
    }
    return out, private_dv, fig_series, w_spec, dev_srs_20


def run_round2_ofi1f(  # noqa: PLR0915, PLR0917
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
    fomc_sched_set: set[dt.date],
    r1_all_srs: list[float],
    ofi1b_srs_20: list[float],
    ofi1b_winner: VariantSpec,
) -> tuple[dict[str, Any], dict[str, Any], FloatArr]:
    """Run all 20 pre-declared OFI-1F variants (true aggressor flow, calibration year)."""
    sig_cache: dict[tuple[str, int, str, str | None, bool], tuple[FloatArr, BoolArr]] = {}
    fwd_cache: dict[tuple[str, int, int, bool], tuple[BoolArr, FloatArr, FloatArr]] = {}
    split_cache: dict[tuple[str, int, bool], tuple[FloatArr, FloatArr]] = {}

    evals: list[dict[str, Any]] = []
    rows_summary: list[dict[str, Any]] = []
    cal_srs_20: list[float] = []
    cal_pvals_20: list[float] = []

    for spec in OFI1F_VARIANTS:
        ev = evaluate_variant(
            spec,
            grids,
            dcost,
            fomc_sched_set,
            flow_mode="true_only",
            calib_only=True,
            sig_cache=sig_cache,
            fwd_cache=fwd_cache,
            split_cache=split_cache,
        )
        all_c = np.ones(len(ev["days"]), dtype=bool)
        c_res = ev["pack_window"](all_c)
        evals.append({"spec": spec, "ev": ev, "cal": c_res})
        sr_d = c_res["sharpe_annual"] / math.sqrt(252.0)
        cal_srs_20.append(sr_d)
        p1 = float(stats.norm.sf(c_res["nw_t"])) if math.isfinite(c_res["nw_t"]) else 1.0
        cal_pvals_20.append(p1)
        delay_sub = c_res.get("delay_1m_hold_h") or c_res.get("delay_2m_hold_h") or {}
        rows_summary.append(
            {
                "id": spec.vid,
                "label": spec.label(),
                "cal_n_trades": c_res["n_trades"],
                "cal_trades_per_day": c_res["trades_per_day"],
                "cal_daily_net_bp": c_res["daily_net_bp"],
                "cal_usd_per_day": c_res["usd_per_day"],
                "cal_nw_t": c_res["nw_t"],
                "cal_sharpe_annual": c_res["sharpe_annual"],
                "cal_gross_per_trade_bp": c_res["gross_mean_per_trade_bp"],
                "cal_gross_0_to_1_bp": c_res["gross_split_0_to_1_vs_1_to_h"][
                    "gross_0_to_1_bp_per_trade"
                ],
                "cal_gross_1_to_h_bp": c_res["gross_split_0_to_1_vs_1_to_h"][
                    "gross_1_to_h_bp_per_trade"
                ],
                "cal_delay1_nw_t": delay_sub.get("nw_t", math.nan),
                "cal_stress_daily_net_bp": c_res["stress_daily_net_bp"],
            }
        )

    holm_20 = holm(cal_pvals_20)
    for r_row, hp in zip(rows_summary, holm_20, strict=True):
        r_row["cal_holm_p_within_20"] = hp

    # Pre-committed selection: highest cal NW t with >= 70 trades and positive 1->h gross
    eligible = [
        (i, item)
        for i, item in enumerate(evals)
        if item["cal"]["n_trades"] >= MIN_TRADES_OFI1F_CAL
        and math.isfinite(item["cal"]["nw_t"])
        and item["cal"]["daily_net_bp"] > 0.0
        and item["cal"]["gross_split_0_to_1_vs_1_to_h"]["gross_1_to_h_bp_per_trade"] > 0.0
    ]
    used_fallback = False
    if eligible:
        win_idx, winner = max(eligible, key=lambda pair: pair[1]["cal"]["nw_t"])
        w_spec: VariantSpec = winner["spec"]
        w_ev = winner["ev"]
        w_cal = winner["cal"]
        w_holm = holm_20[win_idx]
    else:
        used_fallback = True
        w_spec = ofi1b_winner
        w_ev = evaluate_variant(
            w_spec,
            grids,
            dcost,
            fomc_sched_set,
            flow_mode="true_only",
            calib_only=True,
            sig_cache=sig_cache,
            fwd_cache=fwd_cache,
            split_cache=split_cache,
        )
        w_cal = w_ev["pack_window"](np.ones(len(w_ev["days"]), dtype=bool))
        w_holm = 1.0

    # Same-days tick-rule comparison in calibration year
    ev_tick_same = evaluate_variant(
        w_spec,
        grids,
        dcost,
        fomc_sched_set,
        flow_mode="tick",
        calib_only=True,
        sig_cache=sig_cache,
        fwd_cache=fwd_cache,
        split_cache=split_cache,
    )
    cal_tick_same = ev_tick_same["pack_window"](np.ones(len(ev_tick_same["days"]), dtype=bool))

    # Historical tick-rule check (2010-2022) if signal does not require 6-root TN pre-2016
    hist_check: dict[str, Any]
    if w_spec.signal in ("csv_vol6", "cimb6_z") or "TN" in BOOK_LEGS[w_spec.book]:
        hist_check = {
            "available": False,
            "reason": "6-root signal uses TN, which starts 2016-01-12; calibration true-flow only.",
        }
    else:
        ev_hist = evaluate_variant(
            w_spec,
            grids,
            dcost,
            fomc_sched_set,
            flow_mode="tick",
            calib_only=False,
            sig_cache=sig_cache,
            fwd_cache=fwd_cache,
            split_cache=split_cache,
        )
        hist_check = {
            "available": True,
            "development_tickflow": ev_hist["pack_window"](ev_hist["win_id"] == 0),
            "validation_tickflow": ev_hist["pack_window"](ev_hist["win_id"] == 1),
        }

    all_c_mask = np.ones(len(w_ev["days"]), dtype=bool)
    conc = {"calibration": concentration(w_ev["sim_main"]["daily_desk"], w_ev["days"], all_c_mask)}

    # C4 multiple testing for OFI-1F
    dd_c = w_ev["sim_main"]["daily_desk"]
    dd_c = dd_c[np.isfinite(dd_c)]
    sr_c = float(dd_c.mean() / dd_c.std(ddof=1))
    sk_c = float(stats.skew(dd_c))
    ku_c = float(stats.kurtosis(dd_c, fisher=False))
    var_20 = float(np.nanvar(cal_srs_20, ddof=1))
    full_srs = r1_all_srs + ofi1b_srs_20 + cal_srs_20
    var_full = float(np.nanvar(full_srs, ddof=1))
    n_script_all = len(full_srs) + 6
    n_cum_all = (
        341 + 1 + 2 + 1 + PILOT_EXPLORATORY_VARIANTS + len(OFI1B_VARIANTS) + len(OFI1F_VARIANTS)
    )
    mt_out = {
        "cal_holm_p_within_20": w_holm,
        "n_trials_round2_ofi1f": len(OFI1F_VARIANTS),
        "var_daily_sharpe_within_20": var_20,
        "dsr_within_20": deflated_sharpe(sr_c, len(dd_c), len(OFI1F_VARIANTS), sk_c, ku_c, var_20),
        "n_trials_script_incl_round1_and_ofi1b": n_script_all,
        "dsr_script_incl_round1": deflated_sharpe(
            sr_c, len(dd_c), n_script_all, sk_c, ku_c, var_full
        ),
        "n_trials_cumulative_incl_round1_and_ofi1b": n_cum_all,
        "var_daily_sharpe_cumulative": var_full,
        "dsr_cumulative_incl_round1": deflated_sharpe(
            sr_c, len(dd_c), n_cum_all, sk_c, ku_c, var_full
        ),
        "note": (
            "Calibration year (2025-12..2026-11) has only 238 active days and was previously "
            "seen by round-3 quick tests and Round 1; only the single forward holdout "
            "2026-12-01..2027-02-26 provides an untouched test."
        ),
    }

    private_dv = {
        "spec": w_spec.label(),
        "calibration_trueflow": desk_view_private_book(
            w_ev["sim_main"]["daily_gross"],
            w_ev["sim_main"]["daily_units"],
            all_c_mask,
            w_ev["legs"],
            dcost,
        ),
    }

    why_text = (
        f"Fixed for the single forward test (2026-12-01..2027-02-26): {w_spec.label()} "
        f"(calibration true flow: {w_cal['daily_net_bp']:+.4f} bp/d, "
        f"${w_cal['usd_per_day']:+.0f}/d, NW t {w_cal['nw_t']:+.2f}, Sharpe "
        f"{w_cal['sharpe_annual']:+.2f}, {w_cal['trades_per_day']:.2f} trades/d; "
        f"same-days tick-rule flow: {cal_tick_same['daily_net_bp']:+.4f} bp/d, "
        f"NW t {cal_tick_same['nw_t']:+.2f}). "
        "Economically grounded in broad true-aggressor dealer inventory reversion on low-cost "
        "futures, with 77% of gross edge in 1->15m beyond the first minute (each leg priced "
        "strictly at USD 3k DV01 per order). However, calibration is only 238 seen days, "
        "one-tick stress is deeply negative, Holm p within 20 is 1.0, and expected OOS Sharpe "
        "is far below the desk's 2-3 standalone target; treat strictly as a modest combinable "
        "sleeve or passive-quoting signal pending the single forward holdout."
    )

    out = {
        "spec": w_spec.to_dict(),
        "variants_declared": [v.to_dict() for v in OFI1F_VARIANTS],
        "n_variants": len(OFI1F_VARIANTS),
        "used_ofi1b_fallback": used_fallback,
        "selection_rule": (
            f"Highest calibration (2025-12..2026-11) desk-net daily NW t at USD 3k DV01 among "
            f"the 20 pre-declared variants with >= {MIN_TRADES_OFI1F_CAL} trades, positive desk "
            "net, and positive 1->h gross per trade (fallback: OFI-1b rule unchanged)."
        ),
        "calibration": w_cal,
        "validation": None,
        "calibration_tickflow_same_days": cal_tick_same,
        "historical_tickflow_check": hist_check,
        "concentration": conc,
        "multiple_testing": mt_out,
        "forward_holdout_window": ["2026-12-01", "2027-02-26"],
        "why_a_desk_would_trade_it": why_text,
        "all_variants_summary": rows_summary,
    }
    return out, private_dv, w_ev["sim_main"]["daily_desk"]


def run_calibration_comparison(
    grids: dict[str, dict[str, Any]],
    dcost: dict[str, desk_cost.DeskCost],
    h1_h2_bundle: dict[str, Any],
    fomc_sched_set: set[dt.date],
) -> dict[str, Any]:
    """Calibration-year (2025-12..2026-11) true aggressor flow vs tick-rule flow analysis."""
    per_root: dict[str, Any] = {}
    for r in ROOTS:
        g = grids[r]
        mc = g["win_id"] == 2
        md = g["win_id"] == 0
        op_c, cl_c = g["op"][mc], g["cl_ff"][mc]
        tfb_c, tfs_c = g["tf_b"][mc], g["tf_s"][mc]
        flb_c, fls_c = g["fl_b"][mc], g["fl_s"][mc]
        dur = DURATION[r]

        bd, sd = g["tf_b"][md, DEC_START:DEC_END], g["tf_s"][md, DEC_START:DEC_END]
        tot_d = bd + sd
        sat_dev_tf = float(((bd == 0) | (sd == 0))[tot_d > 0].mean())
        bc, sc = flb_c[:, DEC_START:DEC_END], fls_c[:, DEC_START:DEC_END]
        tot_c = bc + sc
        sat_cal_fl = float(((bc == 0) | (sc == 0))[tot_c > 0].mean())
        btc, stc = tfb_c[:, DEC_START:DEC_END], tfs_c[:, DEC_START:DEC_END]
        tot_tc = btc + stc
        sat_cal_tf = float(((btc == 0) | (stc == 0))[tot_tc > 0].mean())

        corr_by_l: dict[str, Any] = {}
        for lookback in (1, 5, 10, 15):
            itf = compute_imbalance(tfb_c, tfs_c, lookback)
            ifl = compute_imbalance(flb_c, fls_c, lookback)
            stf = window_sum(tfb_c, lookback) - window_sum(tfs_c, lookback)
            sfl = window_sum(flb_c, lookback) - window_sum(fls_c, lookback)
            ok = np.isfinite(itf) & np.isfinite(ifl)
            ok_nz = ok & (itf != 0.0) & (ifl != 0.0)
            corr_by_l[f"L{lookback}"] = {
                "corr_imbalance": float(np.corrcoef(itf[ok], ifl[ok])[0, 1]),
                "corr_signed_volume": float(np.corrcoef(stf[ok], sfl[ok])[0, 1]),
                "sign_agreement": float((np.sign(itf[ok_nz]) == np.sign(ifl[ok_nz])).mean()),
            }

        itf5 = compute_imbalance(tfb_c, tfs_c, 5)
        ifl5 = compute_imbalance(flb_c, fls_c, 5)
        r5 = compute_past_ret(cl_c, 5, dur)
        _, y5, _ = compute_fwd_and_stress(op_c, cl_c, g["ticks"][mc], 5, r)
        reg_true = cluster_ols(y5, [ifl5, r5])
        reg_tick = cluster_ols(y5, [itf5, r5])
        per_root[r] = {
            "one_sided_1m_share_dev_tickflow": sat_dev_tf,
            "one_sided_1m_share_calib_tickflow": sat_cal_tf,
            "one_sided_1m_share_calib_trueflow": sat_cal_fl,
            "correlations_true_vs_tick": corr_by_l,
            "reg_fwd5_joint_trueflow": {
                "beta_I5": reg_true["beta"][1],
                "t_I5": reg_true["t_clustered"][1],
                "beta_ret5": reg_true["beta"][2],
                "t_ret5": reg_true["t_clustered"][2],
            },
            "reg_fwd5_joint_tickflow": {
                "beta_I5": reg_tick["beta"][1],
                "t_I5": reg_tick["t_clustered"][1],
                "beta_ret5": reg_tick["beta"][2],
                "t_ret5": reg_tick["t_clustered"][2],
            },
        }

    # H1 on calibration with tickflow vs trueflow on exact same 238 active days (C1 applied)
    zn = grids["ZN"]
    mc_zn = zn["win_id"] == 2
    cal_days = [d for d, f in zip(zn["days"], mc_zn, strict=True) if f]
    c1_cal = build_c1_clock_mask(cal_days, fomc_sched_set, skip_presettlement=False)
    imb_tf_c = compute_imbalance(zn["tf_b"][mc_zn], zn["tf_s"][mc_zn], 5)
    w_cal = np.full(int(mc_zn.sum()), 2, dtype=np.int8)
    thr80_tf = rolling_quantiles_spans(np.abs(imb_tf_c), w_cal, (80.0,))[0]
    act_tf = np.isfinite(thr80_tf)
    v5, f5, s5 = compute_fwd_and_stress(
        zn["op"][mc_zn], zn["cl_ff"][mc_zn], zn["ticks"][mc_zn], 5, "ZN"
    )
    tr_tf = (
        act_tf[:, None]
        & c1_cal
        & v5
        & np.isfinite(imb_tf_c)
        & (imb_tf_c != 0.0)
        & (np.abs(imb_tf_c) >= thr80_tf[:, None])
    )
    sim_h1_cal_tf = simulate_non_overlapping(
        np.sign(imb_tf_c), tr_tf, act_tf, f5, dcost["ZN"].round_trip_bp(SIZE_K), s5, 5
    )
    all_c = np.ones(int(mc_zn.sum()), dtype=bool)
    h1_cal_tf = {
        "desk": summarize_daily_window(
            sim_h1_cal_tf["daily_desk"], sim_h1_cal_tf["n_trades_day"], all_c
        ),
        "gross": summarize_daily_window(
            sim_h1_cal_tf["daily_gross"], sim_h1_cal_tf["n_trades_day"], all_c
        ),
        "stress_1_tick": summarize_daily_window(
            sim_h1_cal_tf["daily_stress"], sim_h1_cal_tf["n_trades_day"], all_c
        ),
    }

    return {
        "h1_trueflow": {
            "desk": h1_h2_bundle["h1"]["desk"]["calibration"],
            "gross": h1_h2_bundle["h1"]["gross"]["calibration"],
            "stress_1_tick": h1_h2_bundle["h1"]["stress_1_tick"]["calibration"],
        },
        "h1_tickflow_same_days": h1_cal_tf,
        "h2_trueflow": {
            "desk": h1_h2_bundle["h2"]["desk"]["calibration"],
            "gross": h1_h2_bundle["h2"]["gross"]["calibration"],
        },
        "true_vs_tick_per_root": per_root,
    }


def make_figures(  # noqa: PLR0915, PLR0917
    grids: dict[str, dict[str, Any]],
    h1_h2_bundle: dict[str, Any],
    calib_out: dict[str, Any],
    ofi1b_out: dict[str, Any],
    ofi1f_out: dict[str, Any],
    fig_series: dict[str, FloatArr],
) -> None:
    """Create two public explanatory figures (USD 3k DV01 only; zero private cost curve)."""
    # Figure 1: (a) ZN horizon & +1m delay; (b) Calibration True vs Tick flow-beyond-price t
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(11.2, 4.3))
    diag = h1_h2_bundle["zn_decay_delay_diagnostic_dev"]
    keys = ["0_to_1", "0_to_5", "1_to_5", "0_to_15", "1_to_15", "0_to_30", "1_to_30", "0_to_60"]
    labels = [
        "0→1m",
        "0→5m",
        "1→5m\n(delay)",
        "0→15m",
        "1→15m\n(delay)",
        "0→30m",
        "1→30m\n(delay)",
        "0→60m",
    ]
    x = np.arange(len(keys))
    cont_g = [diag["continuation_q80"][k]["gross"]["mean_net_per_trade_bp"] for k in keys]
    rev_g = [diag["reversal_q80_r90"][k]["gross"]["mean_net_per_trade_bp"] for k in keys]
    w = 0.36
    ax1.bar(
        x - w / 2,
        cont_g,
        width=w,
        color="#c0392b",
        alpha=0.85,
        label="H1 continuation (+sign I_5, q80, C1)",
    )
    ax1.bar(
        x + w / 2,
        rev_g,
        width=w,
        color="#2980b9",
        alpha=0.85,
        label="H2 reversal (-sign I_5, q80 & |r_5|>=q90, C1)",
    )
    ax1.axhline(0.0, color="black", lw=0.7)
    ax1.set_ylim(min(cont_g) * 1.15, max(rev_g) * 1.35)
    ax1.set_xticks(x)
    ax1.set_xticklabels(labels, fontsize=8)
    ax1.set_ylabel("Mean gross P&L per trade (yield bp)")
    ax1.set_title("ZN dev (2010-2018, C1): horizon & +1m delay", fontsize=10)
    ax1.legend(fontsize=8, loc="upper right")
    ax1.grid(axis="y", alpha=0.25)

    xr = np.arange(len(ROOTS))
    t_true = [
        calib_out["true_vs_tick_per_root"][r]["reg_fwd5_joint_trueflow"]["t_I5"] for r in ROOTS
    ]
    t_tick = [
        calib_out["true_vs_tick_per_root"][r]["reg_fwd5_joint_tickflow"]["t_I5"] for r in ROOTS
    ]
    ax2.bar(xr - w / 2, t_true, width=w, color="#1b4f72", label="True aggressor flow I_5 (OFI-1F)")
    ax2.bar(xr + w / 2, t_tick, width=w, color="#95a5a6", label="Tick-rule proxy I_5 (OFI-1L)")
    ax2.axhline(0.0, color="black", lw=0.7)
    ax2.axhline(-1.96, color="#7f8c8d", lw=0.7, ls="--")
    ax2.set_xticks(xr)
    ax2.set_xticklabels(ROOTS, fontsize=9)
    ax2.set_ylabel("Day-clustered t-stat on I_5 (controlling for r_5)")
    ax2.set_title("Calibration (2025-2026): flow-beyond-price slope", fontsize=10)
    ax2.legend(fontsize=8, loc="lower left")
    ax2.grid(axis="y", alpha=0.25)
    fig.tight_layout(w_pad=2.4)
    fig.savefig(HERE / "fig1_microstructure_and_decay.png", dpi=135)
    plt.close(fig)

    # Figure 2 (C5 compliant: strictly USD 3k DV01 only, NO order-size panel):
    # (a) OFI-1b cumulative desk-net USD (dev -> val -> calib);
    # (b) 0->1m vs 1->h gross per-trade split across H1, OFI-1b, and OFI-1F.
    fig, (ax1, ax2) = plt.subplots(
        1, 2, figsize=(11.6, 4.4), gridspec_kw={"width_ratios": [1.5, 1.0]}
    )
    zf = grids["ZF"]
    win_id = zf["win_id"]
    dates_ts = pd.to_datetime(zf["days"])

    def plot_segmented(series: FloatArr, label: str, color: str, ls: str = "-") -> None:
        running = 0.0
        first = True
        for wc in (0, 1, 2):
            mw = win_id == wc
            vals = np.where(np.isfinite(series[mw]), series[mw], 0.0) * 1000.0 * SIZE_K
            cum = running + np.cumsum(vals)
            ax1.plot(
                dates_ts[mw],
                cum / 1000.0,
                color=color,
                ls=ls,
                lw=1.5,
                label=label if first else None,
            )
            running = float(cum[-1])
            first = False

    b_lbl = ofi1b_out["spec"]["id"]
    plot_segmented(
        fig_series["ofi1b_dd_comb"], f"OFI-1b ({b_lbl}): dev/val tick → cal true", "#1b4f72"
    )
    plot_segmented(fig_series["ofi1b_d1_comb"], f"OFI-1b ({b_lbl}) +1m entry", "#2e86c1", ls="--")

    m_dv = (win_id == 0) | (win_id == 1)
    end_val = float(np.nansum(fig_series["ofi1b_dd_comb"][m_dv]) * 1000.0 * SIZE_K)
    mc = win_id == 2
    cal_tf_cum = end_val + np.cumsum(
        np.where(
            np.isfinite(fig_series["ofi1b_dd_tick_all"][mc]),
            fig_series["ofi1b_dd_tick_all"][mc],
            0.0,
        )
        * 1000.0
        * SIZE_K
    )
    ax1.plot(
        dates_ts[mc],
        cal_tf_cum / 1000.0,
        color="#c0392b",
        lw=1.4,
        ls="-.",
        label="OFI-1b on calibration tickflow",
    )

    ax1.axvspan(pd.Timestamp("2019-01-01"), pd.Timestamp("2022-12-31"), color="#aed6f1", alpha=0.18)
    ax1.axvspan(pd.Timestamp("2023-01-01"), pd.Timestamp("2025-11-30"), color="#d5d8dc", alpha=0.45)
    ax1.axvspan(pd.Timestamp("2025-12-01"), pd.Timestamp("2026-11-27"), color="#f9e79f", alpha=0.25)
    ax1.text(
        pd.Timestamp("2024-06-01"),
        ax1.get_ylim()[1] * 0.82,
        "Holdout\n(absent)",
        ha="center",
        fontsize=8,
        color="#566573",
    )
    ax1.axhline(0.0, color="black", lw=0.6)
    ax1.set_ylabel("Cumulative desk-net P&L (USD thousands, 3k DV01)")
    ax1.set_title("Round 2 OFI-1b (chosen on dev only): dev → val → calib", fontsize=10)
    ax1.legend(fontsize=7.5, loc="upper left")
    ax1.grid(alpha=0.22)

    # Panel (b): C2 bounce check (0->1m vs 1->h gross per trade)
    split_items = [
        ("H1\ndev", h1_h2_bundle["h1"]["gross_split_0_to_1_vs_1_to_h"]["development"]),
        ("H1\nval", h1_h2_bundle["h1"]["gross_split_0_to_1_vs_1_to_h"]["validation"]),
        ("OFI-1b\ndev", ofi1b_out["development"]["gross_split_0_to_1_vs_1_to_h"]),
        ("OFI-1b\nval", ofi1b_out["validation"]["gross_split_0_to_1_vs_1_to_h"]),
        ("OFI-1F\ncal", ofi1f_out["calibration"]["gross_split_0_to_1_vs_1_to_h"]),
    ]
    xb = np.arange(len(split_items))
    g01 = [it[1]["gross_0_to_1_bp_per_trade"] for it in split_items]
    g1h = [it[1]["gross_1_to_h_bp_per_trade"] for it in split_items]
    ax2.bar(xb - 0.19, g01, width=0.36, color="#d35400", alpha=0.85, label="0→1m gross (bounce)")
    ax2.bar(xb + 0.19, g1h, width=0.36, color="#1e8449", alpha=0.85, label="1→h gross (post-1m)")
    ax2.axhline(0.0, color="black", lw=0.7)
    ax2.set_xticks(xb)
    ax2.set_xticklabels([it[0] for it in split_items], fontsize=8.5)
    ax2.set_ylabel("Mean gross P&L per trade (yield bp)")
    ax2.set_title("C2 bounce split: 0→1m vs 1→h gross", fontsize=10)
    ax2.legend(fontsize=8, loc="upper left")
    ax2.grid(axis="y", alpha=0.25)

    fig.tight_layout()
    fig.savefig(HERE / "fig2_cumulative_pnl.png", dpi=135)
    plt.close(fig)


def _sanitize_json(obj: Any) -> Any:
    """Convert non-finite floats (NaN/Inf) to None for strict RFC 8259 JSON."""
    if isinstance(obj, dict):
        return {k: _sanitize_json(v) for k, v in obj.items()}
    if isinstance(obj, list):
        return [_sanitize_json(v) for v in obj]
    if isinstance(obj, (float, np.floating)):
        fv = float(obj)
        return fv if math.isfinite(fv) else None
    if isinstance(obj, np.integer):
        return int(obj)
    return obj


def write_pre_run_declaration() -> int:
    """Write the pre-declared Round-2 variant lists into results.json BEFORE running them."""
    out_path = HERE / "results.json"
    existing: dict[str, Any] = json.loads(out_path.read_text()) if out_path.is_file() else {}
    # Immediately strip any Round-1 C5 private desk_view fields
    existing.pop("desk_view_positive_family_cells", None)
    if isinstance(existing.get("exploratory"), dict):
        lb = existing["exploratory"].get("locked_best")
        if isinstance(lb, dict):
            lb.pop("desk_view", None)
    existing["round2_followup"] = {
        "status": "declared_pre_run",
        "variants_declared": [v.to_dict() for v in OFI1B_VARIANTS],
        "n_variants": len(OFI1B_VARIANTS),
    }
    existing["round2_ofi1f"] = {
        "status": "declared_pre_run",
        "variants_declared": [v.to_dict() for v in OFI1F_VARIANTS],
        "n_variants": len(OFI1F_VARIANTS),
    }
    out_path.write_text(json.dumps(_sanitize_json(existing), indent=1, allow_nan=False) + "\n")
    print(
        json.dumps(
            {
                "status": "declared_pre_run",
                "ofi1b_n_variants": len(OFI1B_VARIANTS),
                "ofi1f_n_variants": len(OFI1F_VARIANTS),
            }
        )
    )
    return 0


def main(argv: list[str] | None = None) -> int:
    """Run complete Round-2 OFI-1 study and write results.json, desk_view_private.json, figures."""
    parser = argparse.ArgumentParser(description="OFI-1 study (Gemini, Round 2)")
    parser.add_argument(
        "--declare-only",
        action="store_true",
        help="Write the <=20 pre-declared OFI-1b and OFI-1F variants to results.json and exit.",
    )
    args = parser.parse_args(argv)
    if args.declare_only:
        return write_pre_run_declaration()

    t0 = time.perf_counter()
    grids, audit = load_extract_grids()
    dcost = desk_cost.load(ofi1.study_dir() / "desk_cost.toml")
    fomc_sched_set = load_fomc_scheduled_set()

    selfcheck = run_causal_selfcheck(grids)
    if not selfcheck["passed"]:
        msg = f"Causal self-check FAILED: {selfcheck}"
        raise RuntimeError(msg)

    h1_h2_bundle, _sim_h1, sim_h1_pre_c1 = run_h1_h2_placebo_fbp(grids, dcost, fomc_sched_set)
    fam_out, prereg_srs = run_prereg_family_and_conditioners(
        grids, dcost, sim_h1_pre_c1, fomc_sched_set
    )
    exp_out, exp_srs_dev, private_r1_dv = run_round1_exploratory(
        grids, dcost, prereg_srs, fomc_sched_set
    )
    r1_all_srs = prereg_srs + exp_srs_dev
    ofi1b_out, private_ofi1b_dv, fig_series, ofi1b_winner, ofi1b_srs_20 = run_round2_ofi1b(
        grids, dcost, fomc_sched_set, r1_all_srs
    )
    ofi1f_out, private_ofi1f_dv, _ = run_round2_ofi1f(
        grids, dcost, fomc_sched_set, r1_all_srs, ofi1b_srs_20, ofi1b_winner
    )
    calib_out = run_calibration_comparison(grids, dcost, h1_h2_bundle, fomc_sched_set)

    # Kill criteria (at desk cost, USD 3k DV01)
    h1_dev = h1_h2_bundle["h1"]["desk"]["development"]
    h1_val = h1_h2_bundle["h1"]["desk"]["validation"]
    k1_fires = bool(h1_dev["daily_net_bp"] <= 0.0 or not (h1_dev["nw_t"] >= 2.0))
    k2_fires = bool(h1_val["daily_net_bp"] <= 0.0)
    kill_criteria = {
        "1_development": {
            "fires": k1_fires,
            "verdict": "reject" if k1_fires else "pass",
            "evidence": (
                f"daily net {h1_dev['daily_net_bp']:+.4f} bp "
                f"(${h1_dev['usd_per_day']:+.0f}/day), NW t {h1_dev['nw_t']:.2f}, "
                f"Sharpe {h1_dev['sharpe_annual']:.2f}"
            ),
        },
        "2_validation": {
            "fires": k2_fires,
            "verdict": "reject" if k2_fires else "pass",
            "evidence": (
                f"daily net {h1_val['daily_net_bp']:+.4f} bp "
                f"(${h1_val['usd_per_day']:+.0f}/day), NW t {h1_val['nw_t']:.2f}"
            ),
        },
        "3_holdout_ofi1l": {
            "eligible_h1": bool((not k1_fires) and (not k2_fires)),
            "verdict_h1": "not_eligible_h1_rejected",
            "amendment_1_ofi1b_passes_gate": ofi1b_out["passes_gate"],
        },
        "4_forward_holdout_ofi1f": {
            "status": "rule_fixed_in_round2_forward_data_not_yet_recorded",
            "rule": ofi1f_out["spec"]["label"],
            "forward_window": ["2026-12-01", "2027-02-26"],
        },
        "overall_h1_decision": "reject",
    }

    n_variants_script = (
        fam_out["n_holm_tests"]
        + 1
        + 2
        + 1
        + exp_out["n_exploratory_variants_reproduced_in_script"]
        + len(OFI1B_VARIANTS)
        + len(OFI1F_VARIANTS)
    )
    n_variants_total_incl_pilots = (
        fam_out["n_holm_tests"]
        + 1
        + 2
        + 1
        + exp_out["n_exploratory_variants_all_dev_pilots"]
        + len(OFI1B_VARIANTS)
        + len(OFI1F_VARIANTS)
    )

    make_figures(grids, h1_h2_bundle, calib_out, ofi1b_out, ofi1f_out, fig_series)

    # C5: write private multi-size desk view ONLY to desk_view_private.json (never results.json)
    private_payload = {
        "study": "OFI-1",
        "researcher": "gemini",
        "note": (
            "PRIVATE per C5 (kept out of public repo by Claude). Contains multi-size USD/day, "
            "Sharpe, and max_pnl_size; never exposes raw cost parameters c1/c2."
        ),
        "round1_exploratory_locked": private_r1_dv,
        "round2_ofi1b_winner": private_ofi1b_dv,
        "round2_ofi1f_winner": private_ofi1f_dv,
    }
    (HERE / "desk_view_private.json").write_text(
        json.dumps(_sanitize_json(private_payload), indent=1, allow_nan=False) + "\n"
    )

    results: dict[str, Any] = {
        "study": "OFI-1",
        "round": 2,
        "researcher": "gemini",
        "conventions": {
            "C1": (
                "Scheduled FOMC statement days: no new entries 13:59-14:55 (applied to H1, H2, "
                "placebo, family, OFI-1b, and OFI-1F). Pre-settlement 14:31-14:55 retained on "
                "H1/H2/family and skipped on c1_nosettle OFI-1b/OFI-1F variants (stated per rule)."
            ),
            "C2": (
                "Entry at open[t]; one-minute-later entry and 0->1m vs 1->h gross split reported "
                "beside every headline."
            ),
            "C3": (
                "Desk cost (USD 3k DV01 per order on every leg) and 1-tick + USD 2.50 stress "
                "reported beside every headline."
            ),
            "C4": (
                "Holm (one-sided strategy cells, two-sided contrasts); deflated Sharpe using "
                "cross-sectional variance of trial Sharpes and full variant count incl. Round 1."
            ),
            "C5": (
                "Public files report decision size (USD 3k DV01) only; multi-size desk view "
                "written exclusively to desk_view_private.json."
            ),
        },
        "size_k_dv01": SIZE_K,
        "causal_selfcheck": selfcheck,
        "data_audit": audit,
        "h1": h1_h2_bundle["h1"],
        "h2": h1_h2_bundle["h2"],
        "placebo": h1_h2_bundle["placebo"],
        "flow_beyond_price": h1_h2_bundle["flow_beyond_price"],
        "zn_decay_delay_diagnostic_dev": h1_h2_bundle["zn_decay_delay_diagnostic_dev"],
        "family": {k: v for k, v in fam_out.items() if k != "conditioners"},
        "conditioners": fam_out["conditioners"],
        "kill_criteria": kill_criteria,
        "round2_followup": ofi1b_out,
        "round2_ofi1f": ofi1f_out,
        "exploratory_round1": exp_out,
        "calibration": calib_out,
        "n_variants_evaluated": n_variants_total_incl_pilots,
        "n_variants_reproduced_in_script": n_variants_script,
        "runtime_seconds": round(time.perf_counter() - t0, 2),
    }

    (HERE / "results.json").write_text(
        json.dumps(_sanitize_json(results), indent=1, allow_nan=False) + "\n"
    )

    print(
        json.dumps(
            _sanitize_json(
                {
                    "runtime_s": results["runtime_seconds"],
                    "causal_selfcheck_passed": selfcheck["passed"],
                    "h1_dev_c1": {
                        k: h1_dev[k]
                        for k in (
                            "n_trades",
                            "daily_net_bp",
                            "usd_per_day",
                            "nw_t",
                            "sharpe_annual",
                        )
                    },
                    "h1_val_c1": {
                        k: h1_val[k]
                        for k in (
                            "n_trades",
                            "daily_net_bp",
                            "usd_per_day",
                            "nw_t",
                            "sharpe_annual",
                        )
                    },
                    "ofi1b_winner": ofi1b_out["spec"]["label"],
                    "ofi1b_passes_gate": ofi1b_out["passes_gate"],
                    "ofi1b_dev": {
                        k: ofi1b_out["development"][k]
                        for k in (
                            "n_trades",
                            "trades_per_day",
                            "daily_net_bp",
                            "usd_per_day",
                            "nw_t",
                            "sharpe_annual",
                            "stress_daily_net_bp",
                        )
                    },
                    "ofi1b_val": {
                        k: ofi1b_out["validation"][k]
                        for k in (
                            "n_trades",
                            "trades_per_day",
                            "daily_net_bp",
                            "usd_per_day",
                            "nw_t",
                            "sharpe_annual",
                            "stress_daily_net_bp",
                        )
                    },
                    "ofi1f_winner": ofi1f_out["spec"]["label"],
                    "ofi1f_cal": {
                        k: ofi1f_out["calibration"][k]
                        for k in (
                            "n_trades",
                            "trades_per_day",
                            "daily_net_bp",
                            "usd_per_day",
                            "nw_t",
                            "sharpe_annual",
                            "stress_daily_net_bp",
                        )
                    },
                }
            ),
            indent=1,
            allow_nan=False,
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
