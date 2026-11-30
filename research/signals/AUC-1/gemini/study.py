"""AUC-1 independent study (Round 2): Treasury auction price pressure in CME futures.

Implements both:
1. Part A — Re-run of the pre-registered AUC-1 v1 study (``research/signals/AUC-1/README.md``
   including 2026-11-30 Amendments 1-5 and Round 2 conventions from ``review_r1.md``):
   - Rebuilt extract with FRN auctions (excluded from matched control days).
   - Small-value contingency test auctions (< USD 1B, specifically 2021-12-02 USD 25M 20y)
     excluded from eligible auctions and trailing conditioner histories.
   - Control days: +/- 7d same weekday stepped earlier/later, free of all note/bond auctions
     (nominal, TIPS, FRN), FOMC statements, early closes, degraded, and quality-excluded
     sessions, kept inside the auction's own window; per-auction mean of available controls.
   - Secondary family: 224 distinct grid cells + 4 conditioners = 228 tests; Holm-Bonferroni
     on 228 and Bailey-Lopez de Prado (2014) DSR with cross-sectional variance of the 228
     per-event Sharpes, N = 228, skew, and Pearson kurtosis.
   - Kill criterion 4: post-leg entry at T_c + 15m with exit unchanged at T_c + 185m (16:05 ET).
   - Conditioner histories: 2009 warm-up, trailing windows explicitly skip missing values,
     H-C1 expanding median within tenor.
   - FOMC minutes days: every headline table also reports results with minutes days dropped.
2. Part B — AUC-1b proposal (``core_duration_ub_fast_rebound``):
   - Selected strictly on the development window (2010-06-07..2018-12-31) from 49 pre-planned
     variants (<= 50 cap; every variant counted and stored in ``results.json``).
   - Single locked design evaluated once on validation (2019-01-01..2024-07-31; explicitly
     flagged as already seen in Round 1 and not clean out-of-sample evidence).

Usage:
    .venv/bin/python research/signals/AUC-1/gemini/study.py
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import logging
import math
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")

import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import numpy.typing as npt
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from ustalpha.studies import auc1
from ustalpha.units import spec

LOG = logging.getLogger("auc1_gemini")

OUT_DIR = Path(__file__).resolve().parent
NY_TZ = "America/New_York"
ROOTS: tuple[str, ...] = auc1.ROOTS

PRIMARY_TENORS: tuple[int, ...] = (5, 7, 10, 20, 30)
PRIMARY_TENOR_MAP: dict[int, str] = {
    2: "ZT",
    3: "ZT",
    5: "ZF",
    7: "ZN",
    10: "ZN",
    20: "ZB",
    30: "UB",
}
SECONDARY_TENOR_ROOTS: tuple[tuple[int, str], ...] = (
    (2, "ZT"),
    (3, "ZT"),
    (5, "ZF"),
    (7, "ZN"),
    (10, "ZN"),
    (10, "TN"),
    (30, "UB"),
    (30, "ZB"),
)
ALL_REPORT_TENOR_ROOTS: tuple[tuple[int, str], ...] = (
    (2, "ZT"),
    (3, "ZT"),
    (5, "ZF"),
    (7, "ZN"),
    (10, "ZN"),
    (10, "TN"),
    (20, "ZB"),
    (30, "UB"),
    (30, "ZB"),
)
DURATION_BY_ROOT: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}
FACE_USD_BY_ROOT: dict[str, float] = {
    "ZT": 200_000.0,
    "ZF": 100_000.0,
    "ZN": 100_000.0,
    "TN": 100_000.0,
    "ZB": 100_000.0,
    "UB": 100_000.0,
}

SECONDARY_LEGS: tuple[str, ...] = ("pre_only", "post_only", "both")
SECONDARY_WINDOWS_MIN: tuple[int, ...] = (30, 60, 120, 180)
SECONDARY_POST_STARTS_MIN: tuple[int, ...] = (2, 5, 10)
DECAY_POST_STARTS_MIN: tuple[int, ...] = (2, 5, 10, 15, 30)

PRIMARY_WINDOW_MIN = 180
PRIMARY_PRE_EXIT_OFFSET_MIN = 1
PRIMARY_POST_START_MIN = 5
FEE_USD_PER_LEG = 2.50
BASE_TICK_MULT = 1.0
STRESS_TICK_MULT = 1.5
TN_LAUNCH_DATE = dt.date(2016, 1, 12)
TWENTY_YEAR_LAUNCH_DATE = dt.date(2020, 5, 1)
ZT_ACTUAL_TICK_SWITCH_DATE = dt.date(2019, 1, 14)
SMALL_TEST_AUCTION_THRESHOLD_USD = 1_000_000_000
EULER_MASCHERONI = 0.5772156649015329
RANDOM_SEED = 42

AUC1B_TENORS: tuple[int, ...] = (5, 10, 20, 30)
AUC1B_ROOT = "UB"
AUC1B_PRE_WINDOW_MIN = 180
AUC1B_POST_START_MIN = 5
AUC1B_POST_EXIT_MIN = 55
AUC1B_INVVOL_TARGET_BP = 5.0
AUC1B_INVVOL_CLIP: tuple[float, float] = (0.5, 2.0)
AUC1B_SELECTED_VARIANT_ID = "core3_ub_b180_5_55_incl_min"

RESULT_FIELDS: tuple[str, ...] = (
    "total_tendered",
    "total_accepted",
    "bid_to_cover_ratio",
    "high_yield",
    "avg_med_yield",
    "low_yield",
    "int_rate",
    "primary_dealer_accepted",
    "direct_bidder_accepted",
    "indirect_bidder_accepted",
    "soma_accepted",
)

PATH_REL_MINUTES: npt.NDArray[np.int64] = np.arange(-180, 186, dtype=np.int64)

DayBars = tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], npt.NDArray[np.float64]]
BarCache = dict[str, dict[dt.date, DayBars]]


@dataclass(frozen=True, slots=True)
class StudyInputs:
    """Immutable metadata loaded once from the read-only AUC-1 extract."""

    manifest: dict[str, Any]
    auctions_all: pd.DataFrame
    fomc: pd.DataFrame
    fomc_statement_dates: frozenset[dt.date]
    fomc_minutes_dates: frozenset[dt.date]
    degraded_dates: frozenset[dt.date]
    quality: pd.DataFrame
    rolls: pd.DataFrame
    tick_lookup: dict[tuple[str, dt.date], float]
    zn_trading_dates: tuple[dt.date, ...]
    early_close_dates: frozenset[dt.date]
    root_trading_dates: dict[str, frozenset[dt.date]]
    last_bday_of_month: frozenset[dt.date]
    windows: dict[str, tuple[dt.date, dt.date]]
    all_auction_dates: frozenset[dt.date]


def _clean_float(val: float | None) -> float | None:
    if val is None or not math.isfinite(val):
        return None
    return float(val)


def load_quality_csv(path: Path) -> pd.DataFrame:
    """Parse ``quality.csv`` robustly around unquoted commas in trailing fields."""
    rows: list[dict[str, str]] = []
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        n_cols = len(header)
        for raw in reader:
            if not raw:
                continue
            if len(raw) > n_cols:
                fields = [*raw[: n_cols - 1], ",".join(raw[n_cols - 1 :])]
            elif len(raw) < n_cols:
                msg = f"malformed quality.csv row: {raw}"
                raise ValueError(msg)
            else:
                fields = raw
            rows.append(dict(zip(header, fields, strict=True)))
    return pd.DataFrame(rows)


def quality_action_dates(
    quality: pd.DataFrame,
    root: str,
    *,
    actions: tuple[str, ...] = ("exclude",),
) -> frozenset[dt.date]:
    """Return all calendar dates matching ``actions`` for ``root`` (or wildcard ``*``)."""
    out: set[dt.date] = set()
    sub = quality.loc[quality["action"].isin(actions)]
    for _, row in sub.iterrows():
        if row["root"] in ("*", root):
            for ts in pd.date_range(row["date_from"], row["date_to"]):
                out.add(ts.date())
    return frozenset(out)


def build_tick_size_lookup(
    rolls: pd.DataFrame,
    instruments: pd.DataFrame,
    quality: pd.DataFrame,
) -> dict[tuple[str, dt.date], float]:
    """Map ``(root, session_date)`` to ``min_price_increment`` (points).

    Matches ``rolls.parquet`` against ``instruments.parquet`` on ``root``,
    ``front_id == instrument_id``, ``front_symbol == raw_symbol``, and verifies that
    ``session_date`` lies within ``[first_seen, last_seen]``. Raises on any ambiguity or
    missing tick on non-separated dates.
    """
    inst = instruments.loc[
        instruments["root"].isin(ROOTS),
        [
            "root",
            "instrument_id",
            "raw_symbol",
            "min_price_increment",
            "first_seen",
            "last_seen",
        ],
    ].copy()
    inst["first_d"] = pd.to_datetime(inst["first_seen"]).dt.date
    inst["last_d"] = pd.to_datetime(inst["last_seen"]).dt.date

    lookup: dict[tuple[str, dt.date], float] = {}
    for root in ROOTS:
        sep = quality_action_dates(quality, root, actions=("separate",))
        sub_r = rolls.loc[(rolls["root"] == root) & (~rolls["sdate"].isin(sep))].copy()
        sub_i = inst.loc[inst["root"] == root]
        merged = sub_r.merge(
            sub_i,
            left_on=["front_id", "front_symbol"],
            right_on=["instrument_id", "raw_symbol"],
            how="left",
        )
        in_span = (merged["sdate"] >= merged["first_d"]) & (merged["sdate"] <= merged["last_d"])
        valid = merged.loc[in_span].drop_duplicates(subset=["sdate", "min_price_increment"])
        if len(valid) != len(sub_r):
            msg = f"tick join mismatch for {root}: expected {len(sub_r)}, got {len(valid)}"
            raise ValueError(msg)
        if valid["min_price_increment"].isna().any():
            msg = f"missing min_price_increment for {root}"
            raise ValueError(msg)
        for sdate, tick_val in zip(
            valid["sdate"].tolist(),
            valid["min_price_increment"].to_numpy(dtype=np.float64),
            strict=True,
        ):
            lookup[(root, sdate)] = float(tick_val)
    return lookup


def load_study_inputs() -> StudyInputs:
    """Load and validate all metadata tables from the read-only AUC-1 extract."""
    sd = auc1.study_dir()
    man = auc1.manifest()

    auctions = auc1.auctions().copy()
    auctions["auction_date"] = pd.to_datetime(auctions["auction_date"]).dt.date
    auctions["close_utc"] = pd.to_datetime(auctions["close_utc"], utc=True)
    auctions = auctions.sort_values(["close_utc", "tenor_years", "cusip"], ignore_index=True)

    fomc = auc1.fomc().copy()
    fomc["date"] = pd.to_datetime(fomc["date"]).dt.date
    fomc_stmt = frozenset(
        fomc.loc[fomc["kind"].isin(["statement", "unscheduled_statement"]), "date"]
    )
    fomc_min = frozenset(fomc.loc[fomc["kind"] == "minutes", "date"])

    dc = pd.read_parquet(sd / "dataset_condition.parquet")
    deg = frozenset(pd.to_datetime(dc.loc[dc["condition"] != "available", "date"]).dt.date)

    qual = load_quality_csv(sd / "quality.csv")
    rolls = pd.read_parquet(sd / "rolls.parquet")
    rolls["sdate"] = pd.to_datetime(rolls["session_date"]).dt.date
    instruments = pd.read_parquet(sd / "instruments.parquet")
    tick_lookup = build_tick_size_lookup(rolls, instruments, qual)

    zn1m = auc1.bars_1m("ZN").sort_values("ts", ignore_index=True)
    zn1m["sdate"] = pd.to_datetime(zn1m["session_date"]).dt.date
    zn1m["hhmm"] = zn1m["ts"].dt.tz_convert(NY_TZ).dt.strftime("%H:%M")
    last_zn = zn1m.groupby("sdate")["hhmm"].max()
    early_close = frozenset(last_zn.loc[last_zn <= "14:00"].index)
    zn_dates = tuple(sorted(last_zn.index))

    root_dates: dict[str, frozenset[dt.date]] = {}
    for root in ROOTS:
        b1m = auc1.bars_1m(root).sort_values("ts", ignore_index=True)
        sep = quality_action_dates(qual, root, actions=("separate",))
        ds = set(pd.to_datetime(b1m["session_date"]).dt.date) - sep
        root_dates[root] = frozenset(ds)

    ym_df = pd.DataFrame({"d": list(zn_dates), "ym": [d.year * 100 + d.month for d in zn_dates]})
    last_bday = frozenset(ym_df.groupby("ym")["d"].max().tolist())

    wins = {
        name: (dt.date.fromisoformat(bounds[0]), dt.date.fromisoformat(bounds[1]))
        for name, bounds in man["windows"].items()
        if name in ("development", "validation", "holdout")
    }
    all_auc_dates = frozenset(auctions["auction_date"].tolist())

    return StudyInputs(
        manifest=man,
        auctions_all=auctions,
        fomc=fomc,
        fomc_statement_dates=fomc_stmt,
        fomc_minutes_dates=fomc_min,
        degraded_dates=deg,
        quality=qual,
        rolls=rolls,
        tick_lookup=tick_lookup,
        zn_trading_dates=zn_dates,
        early_close_dates=early_close,
        root_trading_dates=root_dates,
        last_bday_of_month=last_bday,
        windows=wins,
        all_auction_dates=all_auc_dates,
    )


def parse_auctioned_tenor_years(security_term: str) -> int:
    """Parse actual auctioned remaining tenor from FiscalData ``security_term``.

    Maps standard reopenings (e.g. ``9-Year 10-Month`` -> 10, ``19-Year 11-Month`` -> 20,
    ``29-Year 10-Month`` -> 30) to their benchmark bucket while preserving short notes
    (``2-Year`` -> 2, ``3-Year`` -> 3, ``5-Year`` -> 5, ``7-Year`` -> 7) that reopened an
    older longer-original-term CUSIP.
    """
    m_yr = re.search(r"(\d+)-Year", security_term)
    if m_yr is None:
        msg = f"cannot parse years from security_term={security_term!r}"
        raise ValueError(msg)
    years = int(m_yr.group(1))
    m_mo = re.search(r"(\d+)-Month", security_term)
    months = int(m_mo.group(1)) if m_mo is not None else 0
    return years + (1 if months >= 6 else 0)


def assign_window(
    d: dt.date,
    windows: dict[str, tuple[dt.date, dt.date]],
) -> str | None:
    """Assign ``d`` to ``development``, ``validation``, or ``None`` if outside extract."""
    for name in ("development", "validation"):
        lo, hi = windows[name]
        if lo <= d <= hi:
            return name
    return None


def trailing_nonnull_stat(series: pd.Series, window: int, agg: str) -> pd.Series:
    """Strictly causal trailing mean/median of the last ``window`` finite prior values.

    Skips missing/NaN entries (Round 2 Convention 6): for position ``i``, collects the
    most recent ``window`` finite observations strictly before ``i`` and aggregates them,
    returning NaN until ``window`` finite prior observations exist.
    """
    arr = series.to_numpy(dtype=np.float64)
    out = np.full(len(arr), math.nan, dtype=np.float64)
    buf: list[float] = []
    for i, val in enumerate(arr):
        if len(buf) >= window:
            tail = buf[-window:]
            out[i] = float(np.mean(tail)) if agg == "mean" else float(np.median(tail))
        if math.isfinite(val):
            buf.append(float(val))
    return pd.Series(out, index=series.index, dtype=np.float64)


def expanding_nonnull_median(series: pd.Series) -> pd.Series:
    """Strictly causal expanding median over all strictly prior finite values."""
    arr = series.to_numpy(dtype=np.float64)
    out = np.full(len(arr), math.nan, dtype=np.float64)
    buf: list[float] = []
    for i, val in enumerate(arr):
        if buf:
            out[i] = float(np.median(buf))
        if math.isfinite(val):
            buf.append(float(val))
    return pd.Series(out, index=series.index, dtype=np.float64)


def compute_causal_auction_features(auctions_all: pd.DataFrame) -> pd.DataFrame:
    """Compute strictly causal pre-auction and post-close metadata features on nominal rows.

    Uses full nominal history starting 2009-01 (pure FiscalData calendar/results, zero
    futures prices) so June 2010+ auctions have complete warm-up. Small-value contingency
    test auctions (offering < USD 1B, e.g. 2019-06-21 and 2021-12-02) are masked out of
    trailing histories so they do not contaminate subsequent auctions, and trailing
    windows explicitly skip missing values (Round 2 Conventions 1 and 6):
    - ``dealer_share`` = primary_dealer_accepted / (total_accepted - soma_accepted)
      (RESULT field, available only at or after T_c + 5m).
    - ``hc1_trail6_dealer_share`` = mean of last 6 strictly prior non-null same-tenor
      ``dealer_share`` (known BEFORE the auction).
    - ``hc1_exp_med_dealer_share`` = expanding median of strictly prior non-null same-tenor
      ``hc1_trail6_dealer_share`` (known BEFORE the auction, within tenor).
    - ``hc1_high`` = ``hc1_trail6_dealer_share > hc1_exp_med_dealer_share`` (pre-auction).
    - ``hc3_prev6_med_dealer_share`` = median of last 6 strictly prior non-null same-tenor
      ``dealer_share`` (known BEFORE the auction; compared to this auction's
      ``dealer_share`` at T_c + 5m -> ``hc3_high``).
    - ``hc4_prev6_mean_offering`` = mean of last 6 strictly prior non-null same-tenor
      ``offering_amt`` (known BEFORE the auction; compared to this auction's
      ``offering_amt`` -> ``hc4_high``).
    """
    nom = (
        auctions_all.loc[auctions_all["kind"] == "nominal"]
        .sort_values(["close_utc", "tenor_years", "cusip"], ignore_index=True)
        .copy()
    )
    ex_soma = (nom["total_accepted"] - nom["soma_accepted"]).astype(np.float64)
    if (ex_soma <= 0.0).any():
        msg = "non-positive (total_accepted - soma_accepted) in nominal auctions"
        raise ValueError(msg)
    nom["dealer_share"] = nom["primary_dealer_accepted"].astype(np.float64) / ex_soma
    nom["auctioned_tenor_years"] = nom["security_term"].map(parse_auctioned_tenor_years)

    # Mask $25M contingency test auctions out of trailing supply histories (Amendment 1)
    is_real_supply = nom["offering_amt"] >= SMALL_TEST_AUCTION_THRESHOLD_USD
    nom["_ds_hist"] = nom["dealer_share"].where(is_real_supply, math.nan)
    nom["_off_hist"] = nom["offering_amt"].astype(np.float64).where(is_real_supply, math.nan)

    by_t = nom.groupby("tenor_years", sort=False)
    nom["hc1_trail6_dealer_share"] = by_t["_ds_hist"].transform(
        lambda s: trailing_nonnull_stat(s, 6, "mean")
    )
    nom["hc1_exp_med_dealer_share"] = by_t["hc1_trail6_dealer_share"].transform(
        expanding_nonnull_median
    )
    nom["hc1_high"] = nom["hc1_trail6_dealer_share"] > nom["hc1_exp_med_dealer_share"]
    nom["hc1_valid"] = (
        nom["hc1_trail6_dealer_share"].notna() & nom["hc1_exp_med_dealer_share"].notna()
    )

    nom["hc3_prev6_med_dealer_share"] = by_t["_ds_hist"].transform(
        lambda s: trailing_nonnull_stat(s, 6, "median")
    )
    nom["hc3_high"] = nom["dealer_share"] > nom["hc3_prev6_med_dealer_share"]
    nom["hc3_valid"] = nom["dealer_share"].notna() & nom["hc3_prev6_med_dealer_share"].notna()

    nom["hc4_prev6_mean_offering"] = by_t["_off_hist"].transform(
        lambda s: trailing_nonnull_stat(s, 6, "mean")
    )
    nom["hc4_high"] = nom["offering_amt"].astype(np.float64) > nom["hc4_prev6_mean_offering"]
    nom["hc4_valid"] = nom["hc4_prev6_mean_offering"].notna()
    return nom.drop(columns=["_ds_hist", "_off_hist"])


def filter_nominal_auctions(
    inputs: StudyInputs,
    nom_features: pd.DataFrame,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Apply pre-registered calendar/quality exclusions to 2010-06-07..2024-07-31 auctions."""
    dev_start = inputs.windows["development"][0]
    val_end = inputs.windows["validation"][1]
    in_span = nom_features.loc[
        (nom_features["auction_date"] >= dev_start) & (nom_features["auction_date"] <= val_end)
    ].copy()
    in_span["window"] = in_span["auction_date"].map(lambda d: assign_window(d, inputs.windows))
    in_span["in_primary_set"] = in_span["tenor_years"].isin(PRIMARY_TENORS)
    in_span["primary_root"] = in_span["tenor_years"].map(PRIMARY_TENOR_MAP)

    zn_set = frozenset(inputs.zn_trading_dates)
    global_excl = quality_action_dates(inputs.quality, "*", actions=("exclude",))

    eligible_idx: list[int] = []
    excluded: list[dict[str, Any]] = []
    for idx, row in in_span.iterrows():
        d: dt.date = row["auction_date"]
        root = str(row["primary_root"])
        root_excl = quality_action_dates(inputs.quality, root, actions=("exclude",))
        reasons: list[str] = []
        if str(row["close_et"]) != "13:00":
            reasons.append(f"close_et_not_1300 ({row['close_et']})")
        if int(row["offering_amt"]) < SMALL_TEST_AUCTION_THRESHOLD_USD:
            reasons.append("small_value_test_auction_lt_1b")
        if d in inputs.fomc_statement_dates:
            reasons.append("fomc_statement")
        if d in inputs.early_close_dates or d not in zn_set:
            reasons.append("early_close_or_no_zn_after_1400")
        if d in inputs.degraded_dates:
            reasons.append("databento_degraded")
        if d in global_excl or d in root_excl:
            reasons.append("quality_csv_exclude")

        if reasons:
            excluded.append(
                {
                    "auction_date": d.isoformat(),
                    "window": str(row["window"]),
                    "close_et": str(row["close_et"]),
                    "tenor_years": int(row["tenor_years"]),
                    "auctioned_tenor_years": int(row["auctioned_tenor_years"]),
                    "security_term": str(row["security_term"]),
                    "reopening": bool(row["reopening"]),
                    "in_primary_set": bool(row["in_primary_set"]),
                    "primary_root": root,
                    "offering_amt_usd": int(row["offering_amt"]),
                    "reasons": reasons,
                }
            )
        else:
            eligible_idx.append(int(str(idx)))

    elig = in_span.loc[eligible_idx].sort_values(["close_utc", "tenor_years"], ignore_index=True)
    elig["auction_id"] = np.arange(len(elig), dtype=np.int64)
    return elig, excluded


def audit_extract_hygiene(
    inputs: StudyInputs,
    nom_features: pd.DataFrame,
    eligible_df: pd.DataFrame,
) -> dict[str, Any]:
    """Summarize verifiable data anomalies found in the AUC-1 extract."""
    dev_start = inputs.windows["development"][0]
    val_end = inputs.windows["validation"][1]
    in_span = nom_features.loc[
        (nom_features["auction_date"] >= dev_start) & (nom_features["auction_date"] <= val_end)
    ]
    cross_reop = in_span.loc[in_span["tenor_years"] != in_span["auctioned_tenor_years"]]
    small_tests = in_span.loc[in_span["offering_amt"] < SMALL_TEST_AUCTION_THRESHOLD_USD]
    dual_1300 = in_span.loc[
        (in_span["close_et"] == "13:00")
        & in_span.duplicated(["auction_date", "close_et"], keep=False)
    ]
    zn_rolls_only = sorted(
        set(inputs.rolls.loc[inputs.rolls["root"] == "ZN", "sdate"]) - set(inputs.zn_trading_dates)
    )
    zt_zth9_pre_switch = eligible_df.loc[
        (eligible_df["primary_root"] == "ZT")
        & (eligible_df["auction_date"] >= dt.date(2018, 12, 3))
        & (eligible_df["auction_date"] < ZT_ACTUAL_TICK_SWITCH_DATE)
    ]

    kind_counts = {str(k): int(v) for k, v in inputs.auctions_all["kind"].value_counts().items()}
    return {
        "extract_auction_counts_by_kind": kind_counts,
        "n_cross_tenor_reopenings_in_span": len(cross_reop),
        "cross_tenor_reopenings": [
            {
                "auction_date": r["auction_date"].isoformat(),
                "original_tenor_years": int(r["tenor_years"]),
                "auctioned_tenor_years": int(r["auctioned_tenor_years"]),
                "security_term": str(r["security_term"]),
                "cusip": str(r["cusip"]),
            }
            for _, r in cross_reop.iterrows()
        ],
        "small_value_test_auctions_lt_1b": [
            {
                "auction_date": r["auction_date"].isoformat(),
                "close_et": str(r["close_et"]),
                "tenor_years": int(r["tenor_years"]),
                "offering_amt_usd": int(r["offering_amt"]),
                "cusip": str(r["cusip"]),
            }
            for _, r in small_tests.iterrows()
        ],
        "dual_1300_nominal_auctions": [
            {
                "auction_date": r["auction_date"].isoformat(),
                "tenor_years": int(r["tenor_years"]),
                "reopening": bool(r["reopening"]),
                "offering_amt_usd": int(r["offering_amt"]),
            }
            for _, r in dual_1300.iterrows()
        ],
        "phantom_rolls_dates_absent_from_bars_1m": [d.isoformat() for d in zn_rolls_only],
        "n_early_close_zn_sessions": len(inputs.early_close_dates),
        "zt_zth9_auctions_before_2019_01_14_actual_tick_switch": [
            {
                "auction_date": r["auction_date"].isoformat(),
                "tenor_years": int(r["tenor_years"]),
                "instruments_tick": inputs.tick_lookup.get(("ZT", r["auction_date"])),
                "actual_traded_tick": 1.0 / 128.0,
            }
            for _, r in zt_zth9_pre_switch.iterrows()
        ],
    }


def valid_control_dates_for_root(
    inputs: StudyInputs,
    root: str,
    window_bounds: tuple[dt.date, dt.date],
) -> tuple[dt.date, ...]:
    """Return sorted trading dates inside ``window_bounds`` eligible as control days.

    Excludes any date with a Treasury note/bond auction of any type (nominal, TIPS, FRN),
    FOMC statement day, early close, Databento degraded day, ``quality.csv`` exclude or
    separate dates, or missing trading session for ``root``.
    """
    lo, hi = window_bounds
    excl_q = quality_action_dates(inputs.quality, root, actions=("exclude", "separate"))
    root_days = inputs.root_trading_dates[root]
    out: list[dt.date] = []
    for d in inputs.zn_trading_dates:
        if d < lo or d > hi:
            continue
        if root == "TN" and d < TN_LAUNCH_DATE:
            continue
        if (
            d in inputs.all_auction_dates
            or d in inputs.fomc_statement_dates
            or d in inputs.early_close_dates
            or d in inputs.degraded_dates
            or d in excl_q
            or d not in root_days
        ):
            continue
        out.append(d)
    return tuple(out)


def match_control_days(
    eligible_df: pd.DataFrame,
    inputs: StudyInputs,
    *,
    root_col: str = "primary_root",
) -> pd.DataFrame:
    """Match each auction to one control day before (-7d) and one after (+7d) per SR 1188.

    For each auction on date ``d``, starts at ``d - 7`` (``d + 7``) and steps to the
    nearest earlier (later) valid control day inside the same window (never crossing
    into holdout or across the development/validation boundary).
    """
    cache: dict[tuple[str, str], tuple[dt.date, ...]] = {}
    records: list[dict[str, Any]] = []
    for _, row in eligible_df.iterrows():
        win = str(row["window"])
        root = str(row[root_col])
        key = (win, root)
        if key not in cache:
            cache[key] = valid_control_dates_for_root(inputs, root, inputs.windows[win])
        pool = cache[key]
        pool_arr = np.array([d.toordinal() for d in pool], dtype=np.int64)
        d: dt.date = row["auction_date"]
        d_before_target = (d - dt.timedelta(days=7)).toordinal()
        d_after_target = (d + dt.timedelta(days=7)).toordinal()

        pos_b = int(np.searchsorted(pool_arr, d_before_target, side="right")) - 1
        if pos_b >= 0:
            cd_b = pool[pos_b]
            tc_b = pd.Timestamp(f"{cd_b.isoformat()} 13:00:00", tz=NY_TZ).tz_convert("UTC")
            records.append(
                {
                    "auction_id": int(row["auction_id"]),
                    "auction_date": d,
                    "window": win,
                    "tenor_years": int(row["tenor_years"]),
                    "root": root,
                    "side": "before",
                    "control_date": cd_b,
                    "close_utc": tc_b,
                    "offset_days": (cd_b - d).days,
                }
            )
        pos_a = int(np.searchsorted(pool_arr, d_after_target, side="left"))
        if pos_a < len(pool_arr):
            cd_a = pool[pos_a]
            tc_a = pd.Timestamp(f"{cd_a.isoformat()} 13:00:00", tz=NY_TZ).tz_convert("UTC")
            records.append(
                {
                    "auction_id": int(row["auction_id"]),
                    "auction_date": d,
                    "window": win,
                    "tenor_years": int(row["tenor_years"]),
                    "root": root,
                    "side": "after",
                    "control_date": cd_a,
                    "close_utc": tc_a,
                    "offset_days": (cd_a - d).days,
                }
            )
    return pd.DataFrame(records)


def load_bars_for_dates(
    root: str,
    dates: list[dt.date],
    *,
    pre_min: int = 180,
    post_min: int = 215,
) -> dict[dt.date, DayBars]:
    """Load 1-second bars for unique dates of ``root`` in one DuckDB range join.

    Returns a dict mapping ``session_date`` to ``(rel_s, open_pts, close_pts)`` where
    ``rel_s`` is seconds relative to 13:00:00 America/New_York on that date.
    """
    unique_dates = sorted(set(dates))
    if not unique_dates:
        return {}
    tcs = [
        pd.Timestamp(f"{d.isoformat()} 13:00:00", tz=NY_TZ).tz_convert("UTC") for d in unique_dates
    ]
    wins = pd.DataFrame(
        {
            "key": np.arange(len(unique_dates), dtype=np.int64),
            "start": [tc - pd.Timedelta(minutes=pre_min) for tc in tcs],
            "end": [tc + pd.Timedelta(minutes=post_min) for tc in tcs],
        }
    )
    bars = auc1.bars_1s_windows(root, wins).sort_values(["key", "ts"], ignore_index=True)
    out: dict[dt.date, DayBars] = {}
    for k_val, grp in bars.groupby("key", sort=False):
        idx = int(str(k_val))
        d = unique_dates[idx]
        tc = tcs[idx]
        rel_s = np.asarray((grp["ts"] - tc).dt.total_seconds(), dtype=np.float64)
        opens = np.asarray(grp["open"], dtype=np.float64)
        closes = np.asarray(grp["close"], dtype=np.float64)
        out[d] = (rel_s, opens, closes)
    return out


def extract_leg_prices(
    rel_s: npt.NDArray[np.float64],
    opens: npt.NDArray[np.float64],
    closes: npt.NDArray[np.float64],
    start_s: float,
    end_s: float,
) -> tuple[float, float, float, float]:
    """Extract ``(p_entry_open, p_exit_close, entry_delay_s, exit_staleness_s)``.

    Strict convention:
    - Entry = ``open`` of first 1-second bar with ``rel_s >= start_s`` (and ``< end_s``).
    - Exit = ``close`` of last 1-second bar with ``rel_s < end_s`` (and ``>= start_s``).
    Returns NaNs if no trade falls in ``[start_s, end_s)``.
    """
    i0 = int(np.searchsorted(rel_s, start_s, side="left"))
    i1 = int(np.searchsorted(rel_s, end_s, side="left"))
    if i0 >= i1:
        return (math.nan, math.nan, math.nan, math.nan)
    return (
        float(opens[i0]),
        float(closes[i1 - 1]),
        float(rel_s[i0] - start_s),
        float(end_s - rel_s[i1 - 1]),
    )


def leg_cost_pbps(
    root: str,
    entry_price_pts: float,
    tick_pts: float,
    *,
    tick_mult: float = BASE_TICK_MULT,
    fee_usd: float = FEE_USD_PER_LEG,
) -> float:
    """Compute one-leg round-trip cost in bps of price at ``entry_price_pts``."""
    point_usd = FACE_USD_BY_ROOT[root] / 100.0
    cost_pts = tick_mult * tick_pts + fee_usd / point_usd
    return (cost_pts / entry_price_pts) * 1e4


def evaluate_event_trade(
    rel_s: npt.NDArray[np.float64],
    opens: npt.NDArray[np.float64],
    closes: npt.NDArray[np.float64],
    root: str,
    tick_pts: float,
    *,
    window_min: int = PRIMARY_WINDOW_MIN,
    post_start_min: int = PRIMARY_POST_START_MIN,
    post_fixed_exit_min: int | None = None,
    tick_mult: float = BASE_TICK_MULT,
) -> dict[str, float] | None:
    """Compute pre-leg, post-leg, and combined trade returns and costs for one day.

    Pre-leg: short 1 DV01 unit over ``[-window_min, -1 min)``.
    Post-leg: long 1 DV01 unit over ``[+post_start_min, +post_end_min)``, where
    ``post_end_min = post_fixed_exit_min`` if given else ``post_start_min + window_min``.
    Returns ``None`` if either leg lacks a trade in its window.
    """
    p_a, p_b, d_a, s_b = extract_leg_prices(
        rel_s, opens, closes, -60.0 * window_min, -60.0 * PRIMARY_PRE_EXIT_OFFSET_MIN
    )
    post_end_min = (
        post_fixed_exit_min if post_fixed_exit_min is not None else post_start_min + window_min
    )
    p_c, p_d, d_c, s_d = extract_leg_prices(
        rel_s, opens, closes, 60.0 * post_start_min, 60.0 * post_end_min
    )
    if not (
        math.isfinite(p_a) and math.isfinite(p_b) and math.isfinite(p_c) and math.isfinite(p_d)
    ):
        return None
    if p_a <= 0.0 or p_c <= 0.0:
        return None

    dur = DURATION_BY_ROOT[root]
    point_usd = FACE_USD_BY_ROOT[root] / 100.0

    r_pre_pbps = 1e4 * (p_b - p_a) / p_a
    r_post_pbps = 1e4 * (p_d - p_c) / p_c

    pre_gross_pbps = -r_pre_pbps
    post_gross_pbps = r_post_pbps
    gross_pbps = pre_gross_pbps + post_gross_pbps

    c_pre_pbps = leg_cost_pbps(root, p_a, tick_pts, tick_mult=tick_mult)
    c_post_pbps = leg_cost_pbps(root, p_c, tick_pts, tick_mult=tick_mult)
    cost_pbps = c_pre_pbps + c_post_pbps

    pre_leg_bp = pre_gross_pbps / dur
    post_leg_bp = post_gross_pbps / dur
    gross_bp = gross_pbps / dur
    c_pre_bp = c_pre_pbps / dur
    c_post_bp = c_post_pbps / dur
    cost_bp = c_pre_bp + c_post_bp

    pre_gross_usd = -(p_b - p_a) * point_usd
    post_gross_usd = (p_d - p_c) * point_usd
    gross_usd = pre_gross_usd + post_gross_usd
    leg_cost_usd = tick_mult * tick_pts * point_usd + FEE_USD_PER_LEG
    cost_usd = 2.0 * leg_cost_usd

    return {
        "p_a_pts": p_a,
        "p_b_pts": p_b,
        "p_c_pts": p_c,
        "p_d_pts": p_d,
        "delay_a_s": d_a,
        "stale_b_s": s_b,
        "delay_c_s": d_c,
        "stale_d_s": s_d,
        "tick_pts": tick_pts,
        "r_pre_pbps": r_pre_pbps,
        "r_post_pbps": r_post_pbps,
        "pre_gross_pbps": pre_gross_pbps,
        "post_gross_pbps": post_gross_pbps,
        "gross_pbps": gross_pbps,
        "cost_pre_pbps": c_pre_pbps,
        "cost_post_pbps": c_post_pbps,
        "cost_pbps": cost_pbps,
        "net_pbps": gross_pbps - cost_pbps,
        "pre_leg_bp": pre_leg_bp,
        "post_leg_bp": post_leg_bp,
        "gross_bp": gross_bp,
        "cost_pre_bp": c_pre_bp,
        "cost_post_bp": c_post_bp,
        "cost_bp": cost_bp,
        "net_pre_bp": pre_leg_bp - c_pre_bp,
        "net_post_bp": post_leg_bp - c_post_bp,
        "net_bp": gross_bp - cost_bp,
        "gross_usd": gross_usd,
        "cost_usd": cost_usd,
        "net_usd": gross_usd - cost_usd,
    }


def build_trade_panel(
    events_df: pd.DataFrame,
    bar_cache: BarCache,
    tick_lookup: dict[tuple[str, dt.date], float],
    *,
    date_col: str = "auction_date",
    root_col: str = "primary_root",
    window_min: int = PRIMARY_WINDOW_MIN,
    post_start_min: int = PRIMARY_POST_START_MIN,
    post_fixed_exit_min: int | None = None,
    tick_mult: float = BASE_TICK_MULT,
    use_actual_zt_tick: bool = False,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Attach trade prices, returns, and costs to ``events_df`` (pure function)."""
    rows: list[dict[str, Any]] = []
    missing_trade: list[dict[str, Any]] = []
    for _, erow in events_df.iterrows():
        d: dt.date = erow[date_col]
        root = str(erow[root_col])
        day_bars = bar_cache.get(root, {}).get(d)
        if day_bars is None:
            missing_trade.append({"date": d.isoformat(), "root": root, "reason": "no_bars_1s"})
            continue
        tick_pts = tick_lookup.get((root, d), float(spec(root).tick))
        if use_actual_zt_tick and root == "ZT" and d < ZT_ACTUAL_TICK_SWITCH_DATE:
            tick_pts = 1.0 / 128.0
        rel_s, opens, closes = day_bars
        res = evaluate_event_trade(
            rel_s,
            opens,
            closes,
            root,
            tick_pts,
            window_min=window_min,
            post_start_min=post_start_min,
            post_fixed_exit_min=post_fixed_exit_min,
            tick_mult=tick_mult,
        )
        if res is None:
            missing_trade.append(
                {"date": d.isoformat(), "root": root, "reason": "no_trade_in_price_window"}
            )
            continue
        merged: dict[str, Any] = {str(k): v for k, v in erow.to_dict().items()}
        merged.update(res)
        rows.append(merged)
    return pd.DataFrame(rows), missing_trade


def newey_west_lag(n: int) -> int:
    """SR 1188 Newey-West lag rule: ``floor(4 * (T / 100)^(2/9))``."""
    if n < 3:
        return 0
    raw: int = math.floor(4.0 * ((float(n) / 100.0) ** (2.0 / 9.0)))
    return min(max(0, raw), n - 2)


def newey_west_mean_t(values: npt.NDArray[np.float64]) -> tuple[float, int]:
    """Compute Bartlett-kernel Newey-West t-statistic of the sample mean and lag used."""
    arr = values[np.isfinite(values)]
    n = len(arr)
    lag = newey_west_lag(n)
    if n < 3 or float(np.std(arr, ddof=1)) == 0.0:
        return (math.nan, lag)
    fit = sm.OLS(arr, np.ones(n)).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    return (float(fit.tvalues[0]), lag)


def newey_west_diff_t(
    y: npt.NDArray[np.float64],
    indicator: npt.NDArray[np.float64],
) -> tuple[float, float, int]:
    """Estimate ``mean(y | ind=1) - mean(y | ind=0)`` and its Newey-West HAC t-stat."""
    valid = np.isfinite(y) & np.isfinite(indicator)
    yv = y[valid]
    iv = indicator[valid]
    n = len(yv)
    lag = newey_west_lag(n)
    if n < 5 or float(np.std(iv)) == 0.0 or float(np.std(yv, ddof=1)) == 0.0:
        return (math.nan, math.nan, lag)
    fit = sm.OLS(yv, sm.add_constant(iv)).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    return (float(fit.params[1]), float(fit.tvalues[1]), lag)


def span_years(start: dt.date, end: dt.date) -> float:
    """Inclusive calendar span in years (365.25 days/year)."""
    return max(((end - start).days + 1) / 365.25, 1.0 / 365.25)


def max_drawdown(series: npt.NDArray[np.float64]) -> float:
    """Maximum peak-to-trough cumulative P&L drawdown (non-positive, same units)."""
    if len(series) == 0:
        return math.nan
    cum = np.cumsum(series)
    peaks = np.maximum.accumulate(np.concatenate(([0.0], cum)))[1:]
    return float(np.min(cum - peaks))


def summarize_trades(
    df: pd.DataFrame,
    years: float,
    *,
    include_pbps_usd: bool = False,
) -> dict[str, Any]:
    """Compute required headline and diagnostic statistics for a trade panel."""
    n = len(df)
    if n == 0:
        out: dict[str, Any] = {
            "n_auctions": 0,
            "mean_net_bp": None,
            "median_net_bp": None,
            "nw_t": None,
            "hit_rate": None,
            "sharpe_ann": None,
            "mean_gross_bp": None,
            "gross_nw_t": None,
            "mean_pre_leg_bp": None,
            "pre_leg_nw_t": None,
            "mean_post_leg_bp": None,
            "post_leg_nw_t": None,
            "mean_cost_bp": None,
        }
        if include_pbps_usd:
            out.update(
                {
                    "mean_gross_pbps": None,
                    "mean_net_pbps": None,
                    "mean_cost_pbps": None,
                    "mean_gross_usd": None,
                    "mean_net_usd": None,
                    "mean_cost_usd": None,
                }
            )
        return out

    net = df["net_bp"].to_numpy(dtype=np.float64)
    gross = df["gross_bp"].to_numpy(dtype=np.float64)
    pre = df["pre_leg_bp"].to_numpy(dtype=np.float64)
    post = df["post_leg_bp"].to_numpy(dtype=np.float64)
    cost = df["cost_bp"].to_numpy(dtype=np.float64)

    net_t, lag = newey_west_mean_t(net)
    gross_t, _ = newey_west_mean_t(gross)
    pre_t, _ = newey_west_mean_t(pre)
    post_t, _ = newey_west_mean_t(post)

    sd_net = float(np.std(net, ddof=1)) if n > 1 else math.nan
    sd_gross = float(np.std(gross, ddof=1)) if n > 1 else math.nan
    auc_per_yr = n / years if years > 0.0 else math.nan
    sr_ann = (
        float(np.mean(net)) / sd_net * math.sqrt(auc_per_yr)
        if (n > 1 and sd_net > 0.0 and math.isfinite(auc_per_yr))
        else math.nan
    )
    sr_gross_ann = (
        float(np.mean(gross)) / sd_gross * math.sqrt(auc_per_yr)
        if (n > 1 and sd_gross > 0.0 and math.isfinite(auc_per_yr))
        else math.nan
    )

    out = {
        "n_auctions": int(n),
        "mean_net_bp": _clean_float(float(np.mean(net))),
        "median_net_bp": _clean_float(float(np.median(net))),
        "nw_t": _clean_float(net_t),
        "hit_rate": _clean_float(float(np.mean(net > 0.0))),
        "sharpe_ann": _clean_float(sr_ann),
        "mean_gross_bp": _clean_float(float(np.mean(gross))),
        "gross_nw_t": _clean_float(gross_t),
        "mean_pre_leg_bp": _clean_float(float(np.mean(pre))),
        "pre_leg_nw_t": _clean_float(pre_t),
        "mean_post_leg_bp": _clean_float(float(np.mean(post))),
        "post_leg_nw_t": _clean_float(post_t),
        "mean_cost_bp": _clean_float(float(np.mean(cost))),
        "nw_lag": int(lag),
        "auctions_per_year": _clean_float(auc_per_yr),
        "gross_sharpe_ann": _clean_float(sr_gross_ann),
        "gross_hit_rate": _clean_float(float(np.mean(gross > 0.0))),
        "pre_leg_hit_rate": _clean_float(float(np.mean(pre > 0.0))),
        "post_leg_hit_rate": _clean_float(float(np.mean(post > 0.0))),
        "std_net_bp": _clean_float(sd_net),
        "std_gross_bp": _clean_float(sd_gross),
        "max_drawdown_net_bp": _clean_float(max_drawdown(net)),
    }
    if include_pbps_usd:
        out.update(
            {
                "mean_gross_pbps": _clean_float(float(df["gross_pbps"].mean())),
                "mean_net_pbps": _clean_float(float(df["net_pbps"].mean())),
                "mean_pre_leg_pbps": _clean_float(float(df["pre_gross_pbps"].mean())),
                "mean_post_leg_pbps": _clean_float(float(df["post_gross_pbps"].mean())),
                "mean_cost_pbps": _clean_float(float(df["cost_pbps"].mean())),
                "mean_gross_usd": _clean_float(float(df["gross_usd"].mean())),
                "mean_net_usd": _clean_float(float(df["net_usd"].mean())),
                "mean_cost_usd": _clean_float(float(df["cost_usd"].mean())),
            }
        )
    return out


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Step-down Holm-Bonferroni adjusted p-values (preserving input order)."""
    m = len(p_values)
    if m == 0:
        return []
    order = np.argsort(np.asarray(p_values, dtype=np.float64))
    adj_sorted = np.empty(m, dtype=np.float64)
    running_max = 0.0
    for rank, idx in enumerate(order):
        p = p_values[int(idx)]
        val = 1.0 if not math.isfinite(p) else min(1.0, (m - rank) * p)
        running_max = max(running_max, val)
        adj_sorted[rank] = running_max
    out = [1.0] * m
    for rank, idx in enumerate(order):
        out[int(idx)] = float(adj_sorted[rank])
    return out


def deflated_sharpe_ratio(
    returns: npt.NDArray[np.float64],
    trial_per_obs_srs: list[float],
    n_trials: int,
) -> dict[str, float | int | None]:
    """Bailey & Lopez de Prado (2014) Deflated Sharpe Ratio on per-auction returns.

    Uses Pearson (raw) kurtosis ``kurtosis(x, fisher=False, bias=False)`` so Gaussian
    returns yield ``(gamma4 - 1) / 4 = 0.5``.
    """
    arr = returns[np.isfinite(returns)]
    t_obs = len(arr)
    sd = float(np.std(arr, ddof=1)) if t_obs > 1 else math.nan
    if t_obs < 4 or not math.isfinite(sd) or sd == 0.0 or n_trials < 1:
        return {"dsr": None, "sr_per_auction": None, "sr0_benchmark": None, "n_trials": n_trials}

    sr = float(np.mean(arr)) / sd
    skew = float(stats.skew(arr, bias=False))
    kurt_raw = float(stats.kurtosis(arr, fisher=False, bias=False))

    finite_srs = np.asarray([v for v in trial_per_obs_srs if math.isfinite(v)], dtype=np.float64)
    var_sr = float(np.var(finite_srs, ddof=1)) if len(finite_srs) > 1 else 0.0
    if n_trials == 1:
        sr0 = 0.0
    else:
        z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
        z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
        sr0 = math.sqrt(max(var_sr, 0.0)) * ((1.0 - EULER_MASCHERONI) * z1 + EULER_MASCHERONI * z2)

    denom_sq = 1.0 - skew * sr + ((kurt_raw - 1.0) / 4.0) * (sr**2)
    if denom_sq <= 0.0:
        return {"dsr": None, "sr_per_auction": sr, "sr0_benchmark": sr0, "n_trials": n_trials}
    z_stat = (sr - sr0) * math.sqrt(t_obs - 1) / math.sqrt(denom_sq)
    return {
        "dsr": _clean_float(float(stats.norm.cdf(z_stat))),
        "sr_per_auction": _clean_float(sr),
        "sr0_benchmark": _clean_float(sr0),
        "sr_cross_sectional_std": _clean_float(math.sqrt(max(var_sr, 0.0))),
        "skewness": _clean_float(skew),
        "kurtosis_pearson": _clean_float(kurt_raw),
        "n_obs": int(t_obs),
        "n_trials": int(n_trials),
    }


def _effective_span_years(
    window: str,
    tenor_years: int,
    root: str,
    windows: dict[str, tuple[dt.date, dt.date]],
) -> float:
    lo, hi = windows[window]
    if root == "TN":
        lo = max(lo, TN_LAUNCH_DATE)
    if tenor_years == 20:
        lo = max(lo, TWENTY_YEAR_LAUNCH_DATE)
    return span_years(lo, hi)


def compute_by_tenor(
    eligible_df: pd.DataFrame,
    bar_cache: BarCache,
    inputs: StudyInputs,
) -> dict[str, dict[str, Any]]:
    """Compute per-tenor/root summaries for development and validation separately."""
    out: dict[str, dict[str, Any]] = {"development": {}, "validation": {}}
    for win in ("development", "validation"):
        sub_w = eligible_df.loc[eligible_df["window"] == win]
        for tenor, root in ALL_REPORT_TENOR_ROOTS:
            sub = sub_w.loc[sub_w["tenor_years"] == tenor].copy()
            if root == "TN":
                sub = sub.loc[sub["auction_date"] >= TN_LAUNCH_DATE]
            label = f"{tenor}y_{root}"
            if sub.empty:
                out[win][label] = summarize_trades(pd.DataFrame(), 1.0, include_pbps_usd=True)
                continue
            sub["eval_root"] = root
            panel, _ = build_trade_panel(sub, bar_cache, inputs.tick_lookup, root_col="eval_root")
            yrs = _effective_span_years(win, tenor, root, inputs.windows)
            rec = summarize_trades(panel, yrs, include_pbps_usd=True)
            rec["tenor_years"] = int(tenor)
            rec["root"] = root
            rec["in_primary_set"] = bool(
                tenor in PRIMARY_TENORS and PRIMARY_TENOR_MAP[tenor] == root
            )
            ex_min_panel = panel.loc[~panel["auction_date"].isin(inputs.fomc_minutes_dates)]
            rec["ex_fomc_minutes"] = summarize_trades(ex_min_panel, yrs, include_pbps_usd=True)
            out[win][label] = rec
    return out


def compute_by_year(
    primary_panel: pd.DataFrame,
    inputs: StudyInputs,
) -> dict[str, dict[str, Any]]:
    """Compute primary-set P performance per calendar year within each window."""
    out: dict[str, dict[str, Any]] = {"development": {}, "validation": {}}
    for win in ("development", "validation"):
        lo, hi = inputs.windows[win]
        sub_w = primary_panel.loc[primary_panel["window"] == win].copy()
        sub_w["year"] = sub_w["auction_date"].map(lambda d: d.year)
        for yr in range(lo.year, hi.year + 1):
            y_lo = max(lo, dt.date(yr, 1, 1))
            y_hi = min(hi, dt.date(yr, 12, 31))
            sub_y = sub_w.loc[sub_w["year"] == yr]
            out[win][str(yr)] = summarize_trades(sub_y, span_years(y_lo, y_hi))
    return out


def compute_placebo(
    primary_panel: pd.DataFrame,
    bar_cache: BarCache,
    inputs: StudyInputs,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Compute SR 1188 control-day placebo and matched auction-minus-control difference."""
    ctrl_sched = match_control_days(primary_panel, inputs, root_col="primary_root")
    ctrl_panel, ctrl_missing = build_trade_panel(
        ctrl_sched,
        bar_cache,
        inputs.tick_lookup,
        date_col="control_date",
        root_col="root",
    )

    out: dict[str, Any] = {
        "n_missing_control_trades": len(ctrl_missing),
        "missing_control_trades": ctrl_missing,
    }
    for win in ("development", "validation"):
        lo, hi = inputs.windows[win]
        yrs = span_years(lo, hi)
        auc_w = primary_panel.loc[primary_panel["window"] == win].sort_values("close_utc").copy()
        ctl_w = ctrl_panel.loc[ctrl_panel["window"] == win].copy()

        matched_cols = ["pre_leg_bp", "post_leg_bp", "gross_bp", "cost_bp", "net_bp"]
        ctl_avg = ctl_w.groupby("auction_id")[matched_cols].mean()
        ctl_cnt = ctl_w.groupby("auction_id").size().rename("n_ctrl")
        paired = auc_w[
            [
                "auction_id",
                "auction_date",
                "close_utc",
                "tenor_years",
                "primary_root",
                *matched_cols,
            ]
        ]
        paired = paired.merge(ctl_avg, on="auction_id", how="inner", suffixes=("_auc", "_ctl"))
        paired = paired.merge(ctl_cnt, on="auction_id", how="left")
        paired = paired.sort_values(["close_utc", "tenor_years"], ignore_index=True)

        ctl_matched_df = pd.DataFrame(
            {
                "pre_leg_bp": paired["pre_leg_bp_ctl"],
                "post_leg_bp": paired["post_leg_bp_ctl"],
                "gross_bp": paired["gross_bp_ctl"],
                "cost_bp": paired["cost_bp_ctl"],
                "net_bp": paired["net_bp_ctl"],
            }
        )
        ctl_matched_sum = summarize_trades(ctl_matched_df, yrs)
        ctl_matched_sum["n_control_obs_total"] = len(ctl_w)
        ctl_matched_sum["n_single_sided_boundary"] = int((paired["n_ctrl"] == 1).sum())

        ctl_pooled_sorted = ctl_w.sort_values(["control_date", "auction_id"], ignore_index=True)
        ctl_pooled_sum = summarize_trades(ctl_pooled_sorted, yrs)

        diff_gross = (paired["gross_bp_auc"] - paired["gross_bp_ctl"]).to_numpy(dtype=np.float64)
        diff_net = (paired["net_bp_auc"] - paired["net_bp_ctl"]).to_numpy(dtype=np.float64)
        diff_pre = (paired["pre_leg_bp_auc"] - paired["pre_leg_bp_ctl"]).to_numpy(dtype=np.float64)
        diff_post = (paired["post_leg_bp_auc"] - paired["post_leg_bp_ctl"]).to_numpy(
            dtype=np.float64
        )
        dg_t, dg_lag = newey_west_mean_t(diff_gross)
        dn_t, _ = newey_west_mean_t(diff_net)
        dpre_t, _ = newey_west_mean_t(diff_pre)
        dpost_t, _ = newey_west_mean_t(diff_post)

        auc_g_mean = float(paired["gross_bp_auc"].mean())
        ctl_g_mean = float(paired["gross_bp_ctl"].mean())
        ratio = ctl_g_mean / auc_g_mean if auc_g_mean > 0.0 else math.nan

        by_tenor_pl: dict[str, Any] = {}
        for tenor in PRIMARY_TENORS:
            pt = paired.loc[paired["tenor_years"] == tenor]
            if pt.empty:
                continue
            dg_sub = (pt["gross_bp_auc"] - pt["gross_bp_ctl"]).to_numpy(dtype=np.float64)
            t_sub, _ = newey_west_mean_t(dg_sub)
            c_sub_t, _ = newey_west_mean_t(pt["gross_bp_ctl"].to_numpy(dtype=np.float64))
            by_tenor_pl[f"{tenor}y_{PRIMARY_TENOR_MAP[tenor]}"] = {
                "n_auctions": len(pt),
                "auction_mean_gross_bp": _clean_float(float(pt["gross_bp_auc"].mean())),
                "control_mean_gross_bp": _clean_float(float(pt["gross_bp_ctl"].mean())),
                "control_gross_nw_t": _clean_float(c_sub_t),
                "diff_mean_gross_bp": _clean_float(float(np.mean(dg_sub))),
                "diff_gross_nw_t": _clean_float(t_sub),
            }

        # Ex-FOMC-minutes slice (Round 2 Convention 7)
        paired_exm = paired.loc[~paired["auction_date"].isin(inputs.fomc_minutes_dates)]
        ctl_exm_df = pd.DataFrame(
            {
                "pre_leg_bp": paired_exm["pre_leg_bp_ctl"],
                "post_leg_bp": paired_exm["post_leg_bp_ctl"],
                "gross_bp": paired_exm["gross_bp_ctl"],
                "cost_bp": paired_exm["cost_bp_ctl"],
                "net_bp": paired_exm["net_bp_ctl"],
            }
        )
        exm_dg = (paired_exm["gross_bp_auc"] - paired_exm["gross_bp_ctl"]).to_numpy(
            dtype=np.float64
        )
        exm_dn = (paired_exm["net_bp_auc"] - paired_exm["net_bp_ctl"]).to_numpy(dtype=np.float64)
        exm_dg_t, exm_lag = newey_west_mean_t(exm_dg)
        exm_dn_t, _ = newey_west_mean_t(exm_dn)

        out[win] = {
            "control_matched": ctl_matched_sum,
            "control_pooled": ctl_pooled_sum,
            "auction_minus_control": {
                "n_auctions": len(paired),
                "nw_lag": int(dg_lag),
                "mean_gross_diff_bp": _clean_float(float(np.mean(diff_gross))),
                "gross_diff_nw_t": _clean_float(dg_t),
                "mean_net_diff_bp": _clean_float(float(np.mean(diff_net))),
                "net_diff_nw_t": _clean_float(dn_t),
                "mean_pre_diff_bp": _clean_float(float(np.mean(diff_pre))),
                "pre_diff_nw_t": _clean_float(dpre_t),
                "mean_post_diff_bp": _clean_float(float(np.mean(diff_post))),
                "post_diff_nw_t": _clean_float(dpost_t),
                "control_to_auction_gross_ratio": _clean_float(ratio),
            },
            "ex_fomc_minutes": {
                "control_matched": summarize_trades(ctl_exm_df, yrs),
                "auction_minus_control": {
                    "n_auctions": len(paired_exm),
                    "nw_lag": int(exm_lag),
                    "mean_gross_diff_bp": _clean_float(float(np.mean(exm_dg))),
                    "gross_diff_nw_t": _clean_float(exm_dg_t),
                    "mean_net_diff_bp": _clean_float(float(np.mean(exm_dn))),
                    "net_diff_nw_t": _clean_float(exm_dn_t),
                },
            },
            "by_tenor": by_tenor_pl,
        }
    return out, ctrl_panel


def _cell_leg_series(
    panel: pd.DataFrame,
    leg: str,
) -> tuple[
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
    npt.NDArray[np.float64],
]:
    if leg == "pre_only":
        return (
            panel["net_pre_bp"].to_numpy(dtype=np.float64),
            panel["pre_leg_bp"].to_numpy(dtype=np.float64),
            panel["cost_pre_bp"].to_numpy(dtype=np.float64),
            panel["pre_gross_pbps"].to_numpy(dtype=np.float64),
            (panel["pre_gross_pbps"] - panel["cost_pre_pbps"]).to_numpy(dtype=np.float64),
        )
    if leg == "post_only":
        return (
            panel["net_post_bp"].to_numpy(dtype=np.float64),
            panel["post_leg_bp"].to_numpy(dtype=np.float64),
            panel["cost_post_bp"].to_numpy(dtype=np.float64),
            panel["post_gross_pbps"].to_numpy(dtype=np.float64),
            (panel["post_gross_pbps"] - panel["cost_post_pbps"]).to_numpy(dtype=np.float64),
        )
    return (
        panel["net_bp"].to_numpy(dtype=np.float64),
        panel["gross_bp"].to_numpy(dtype=np.float64),
        panel["cost_bp"].to_numpy(dtype=np.float64),
        panel["gross_pbps"].to_numpy(dtype=np.float64),
        panel["net_pbps"].to_numpy(dtype=np.float64),
    )


def run_secondary_grid_dev(
    eligible_df: pd.DataFrame,
    bar_cache: BarCache,
    inputs: StudyInputs,
) -> tuple[list[dict[str, Any]], dict[str, npt.NDArray[np.float64]]]:
    """Evaluate the pre-registered secondary grid on development only.

    Produces 224 distinct cells (32 ``pre_only`` with ``post_start_min=None``, 96
    ``post_only``, and 96 ``both``; the Cartesian product 3x8x4x3=288 repeats ``pre_only``
    3x because ``post_start_min`` does not affect the pre-leg).
    """
    dev_elig = eligible_df.loc[eligible_df["window"] == "development"].copy()
    cells: list[dict[str, Any]] = []
    returns_by_id: dict[str, npt.NDArray[np.float64]] = {}

    for tenor, root in SECONDARY_TENOR_ROOTS:
        sub = dev_elig.loc[dev_elig["tenor_years"] == tenor].copy()
        if root == "TN":
            sub = sub.loc[sub["auction_date"] >= TN_LAUNCH_DATE]
        sub["eval_root"] = root
        yrs = _effective_span_years("development", tenor, root, inputs.windows)

        for w_min in SECONDARY_WINDOWS_MIN:
            for leg in SECONDARY_LEGS:
                starts: tuple[int | None, ...] = (
                    (None,) if leg == "pre_only" else SECONDARY_POST_STARTS_MIN
                )
                for p_start in starts:
                    ps_eval = PRIMARY_POST_START_MIN if p_start is None else p_start
                    panel, _ = build_trade_panel(
                        sub,
                        bar_cache,
                        inputs.tick_lookup,
                        root_col="eval_root",
                        window_min=w_min,
                        post_start_min=ps_eval,
                    )
                    net, gross, cost, gross_pbps, net_pbps = _cell_leg_series(panel, leg)
                    n = len(net)
                    net_t, lag = newey_west_mean_t(net)
                    gross_t, _ = newey_west_mean_t(gross)
                    sd_net = float(np.std(net, ddof=1)) if n > 1 else math.nan
                    sr_obs = float(np.mean(net)) / sd_net if (n > 1 and sd_net > 0.0) else math.nan
                    sr_ann = (
                        sr_obs * math.sqrt(n / yrs)
                        if (math.isfinite(sr_obs) and yrs > 0.0)
                        else math.nan
                    )
                    p_one = float(stats.t.sf(net_t, df=n - 1)) if math.isfinite(net_t) else 1.0
                    p_two = (
                        float(2.0 * stats.t.sf(abs(net_t), df=n - 1))
                        if math.isfinite(net_t)
                        else 1.0
                    )
                    gp_one = float(stats.t.sf(gross_t, df=n - 1)) if math.isfinite(gross_t) else 1.0
                    cell_id = f"{leg}_{tenor}y_{root}_w{w_min}_ps{p_start}"
                    returns_by_id[cell_id] = net
                    cells.append(
                        {
                            "cell_id": cell_id,
                            "leg": leg,
                            "tenor_years": int(tenor),
                            "root": root,
                            "window_min": int(w_min),
                            "post_start_min": p_start,
                            "n_auctions": int(n),
                            "nw_lag": int(lag),
                            "mean_net_bp": _clean_float(float(np.mean(net))),
                            "nw_t": _clean_float(net_t),
                            "hit_rate": _clean_float(float(np.mean(net > 0.0))),
                            "sharpe_ann": _clean_float(sr_ann),
                            "sr_per_auction": _clean_float(sr_obs),
                            "mean_gross_bp": _clean_float(float(np.mean(gross))),
                            "gross_nw_t": _clean_float(gross_t),
                            "mean_cost_bp": _clean_float(float(np.mean(cost))),
                            "mean_gross_pbps": _clean_float(float(np.mean(gross_pbps))),
                            "mean_net_pbps": _clean_float(float(np.mean(net_pbps))),
                            "p_one_sided": _clean_float(p_one),
                            "p_two_sided": _clean_float(p_two),
                            "gross_p_one_sided": _clean_float(gp_one),
                        }
                    )
    return cells, returns_by_id


def attach_hc2_concession_flag(primary_panel: pd.DataFrame) -> pd.DataFrame:
    """Attach strictly causal H-C2 flag: ``-r_pre > median of previous 12 same-tenor auctions``.

    Trailing window explicitly skips missing values (Round 2 Convention 6).
    """
    df = primary_panel.sort_values(["close_utc", "tenor_years"], ignore_index=True).copy()
    df["concession_pbps"] = -df["r_pre_pbps"]
    df["hc2_prev12_med_pbps"] = df.groupby("tenor_years", sort=False)["concession_pbps"].transform(
        lambda s: trailing_nonnull_stat(s, 12, "median")
    )
    df["hc2_valid"] = df["hc2_prev12_med_pbps"].notna()
    df["hc2_high"] = df["concession_pbps"] > df["hc2_prev12_med_pbps"]
    return df


def _summarize_conditioner_split(
    sub: pd.DataFrame,
    flag_col: str,
    gross_col: str,
    net_col: str,
    years: float,
) -> dict[str, Any]:
    """Summarize high vs low buckets, HAC difference, and conditioned strategy returns."""
    flag = sub[flag_col].to_numpy(dtype=bool)
    hi_df = sub.loc[flag]
    lo_df = sub.loc[~flag]
    g_all = sub[gross_col].to_numpy(dtype=np.float64)
    n_all = sub[net_col].to_numpy(dtype=np.float64)
    ind = flag.astype(np.float64)

    g_hi = hi_df[gross_col].to_numpy(dtype=np.float64)
    g_lo = lo_df[gross_col].to_numpy(dtype=np.float64)
    n_hi = hi_df[net_col].to_numpy(dtype=np.float64)
    n_lo = lo_df[net_col].to_numpy(dtype=np.float64)

    diff_g, diff_g_t, diff_lag = newey_west_diff_t(g_all, ind)
    diff_n, diff_n_t, _ = newey_west_diff_t(n_all, ind)
    g_hi_t, _ = newey_west_mean_t(g_hi)
    n_hi_t, _ = newey_west_mean_t(n_hi)
    g_lo_t, _ = newey_west_mean_t(g_lo)
    n_lo_t, _ = newey_west_mean_t(n_lo)

    cond_net_all = np.where(flag, n_all, 0.0)
    cond_gross_all = np.where(flag, g_all, 0.0)
    cond_net_t, _ = newey_west_mean_t(cond_net_all)
    cond_gross_t, _ = newey_west_mean_t(cond_gross_all)

    sd_hi = float(np.std(n_hi, ddof=1)) if len(n_hi) > 1 else math.nan
    sr_hi_obs = float(np.mean(n_hi)) / sd_hi if (len(n_hi) > 1 and sd_hi > 0.0) else math.nan
    sr_hi_ann = (
        sr_hi_obs * math.sqrt(len(n_hi) / years)
        if (math.isfinite(sr_hi_obs) and years > 0.0)
        else math.nan
    )
    p_hi_net_one = (
        float(stats.t.sf(n_hi_t, df=len(n_hi) - 1))
        if (len(n_hi) > 2 and math.isfinite(n_hi_t))
        else 1.0
    )
    p_diff_g_one = (
        float(stats.t.sf(diff_g_t, df=len(sub) - 2))
        if (len(sub) > 3 and math.isfinite(diff_g_t))
        else 1.0
    )

    return {
        "n_valid": len(sub),
        "n_high": len(hi_df),
        "n_low": len(lo_df),
        "high_share": _clean_float(len(hi_df) / len(sub)) if len(sub) > 0 else None,
        "high_mean_gross_bp": _clean_float(float(np.mean(g_hi))) if len(g_hi) else None,
        "high_gross_nw_t": _clean_float(g_hi_t),
        "high_mean_net_bp": _clean_float(float(np.mean(n_hi))) if len(n_hi) else None,
        "high_net_nw_t": _clean_float(n_hi_t),
        "high_net_hit_rate": _clean_float(float(np.mean(n_hi > 0.0))) if len(n_hi) else None,
        "high_net_sharpe_ann": _clean_float(sr_hi_ann),
        "high_net_sr_per_auction": _clean_float(sr_hi_obs),
        "low_mean_gross_bp": _clean_float(float(np.mean(g_lo))) if len(g_lo) else None,
        "low_gross_nw_t": _clean_float(g_lo_t),
        "low_mean_net_bp": _clean_float(float(np.mean(n_lo))) if len(n_lo) else None,
        "low_net_nw_t": _clean_float(n_lo_t),
        "high_minus_low_gross_bp": _clean_float(diff_g),
        "high_minus_low_gross_nw_t": _clean_float(diff_g_t),
        "high_minus_low_net_bp": _clean_float(diff_n),
        "high_minus_low_net_nw_t": _clean_float(diff_n_t),
        "nw_lag": int(diff_lag),
        "per_eligible_cond_mean_gross_bp": _clean_float(float(np.mean(cond_gross_all))),
        "per_eligible_cond_gross_nw_t": _clean_float(cond_gross_t),
        "per_eligible_cond_mean_net_bp": _clean_float(float(np.mean(cond_net_all))),
        "per_eligible_cond_net_nw_t": _clean_float(cond_net_t),
        "p_high_net_one_sided": _clean_float(p_hi_net_one),
        "p_diff_gross_one_sided": _clean_float(p_diff_g_one),
    }


def evaluate_conditioners(
    primary_hc2: pd.DataFrame,
    inputs: StudyInputs,
    window: str = "development",
) -> tuple[dict[str, Any], list[dict[str, Any]], dict[str, npt.NDArray[np.float64]]]:
    """Evaluate pre-registered conditioners H-C1..H-C4 on ``window`` (primary set P)."""
    lo, hi = inputs.windows[window]
    yrs = span_years(lo, hi)
    sub = primary_hc2.loc[primary_hc2["window"] == window].copy()

    hc1_df = sub.loc[sub["hc1_valid"]]
    hc1 = _summarize_conditioner_split(hc1_df, "hc1_high", "gross_bp", "net_bp", yrs)
    hc1["spec"] = (
        "trailing-6 same-tenor dealer share > causal expanding same-tenor median (both legs)"
    )

    hc2_df = sub.loc[sub["hc2_valid"]]
    hc2_all = _summarize_conditioner_split(hc2_df, "hc2_high", "post_leg_bp", "net_post_bp", yrs)
    hc2_new = _summarize_conditioner_split(
        hc2_df.loc[~hc2_df["reopening"]], "hc2_high", "post_leg_bp", "net_post_bp", yrs
    )
    hc2_reop = _summarize_conditioner_split(
        hc2_df.loc[hc2_df["reopening"]], "hc2_high", "post_leg_bp", "net_post_bp", yrs
    )
    hc2_long_df = hc2_df.loc[hc2_df["tenor_years"].isin([10, 20, 30])]
    hc2_long_new = _summarize_conditioner_split(
        hc2_long_df.loc[~hc2_long_df["reopening"]], "hc2_high", "post_leg_bp", "net_post_bp", yrs
    )
    hc2_long_reop = _summarize_conditioner_split(
        hc2_long_df.loc[hc2_long_df["reopening"]], "hc2_high", "post_leg_bp", "net_post_bp", yrs
    )
    hc2 = {
        "spec": "post-leg only when pre-leg concession -r_pre > trailing-12 same-tenor median",
        "all_P": hc2_all,
        "new_issue": hc2_new,
        "reopening": hc2_reop,
        "long_end_10y_20y_30y_new_issue": hc2_long_new,
        "long_end_10y_20y_30y_reopening": hc2_long_reop,
    }

    hc3_df = sub.loc[sub["hc3_valid"]]
    hc3 = _summarize_conditioner_split(hc3_df, "hc3_high", "post_leg_bp", "net_post_bp", yrs)
    hc3["spec"] = "post-leg only when this auction dealer share > trailing-6 same-tenor median"

    hc4_df = sub.loc[sub["hc4_valid"]]
    hc4 = _summarize_conditioner_split(hc4_df, "hc4_high", "gross_bp", "net_bp", yrs)
    hc4["spec"] = "offering size > trailing-6 same-tenor mean (both legs)"

    # Round 2 Convention 3 & Amendment 3: 4 pre-registered conditioners (one each for
    # H-C1..H-C4) join the 224 distinct secondary grid cells -> N = 228 tests.
    # H-C2 new_issue vs reopening sub-splits remain reported in conditioners["H-C2"].
    family_entries: list[dict[str, Any]] = []
    cond_returns: dict[str, npt.NDArray[np.float64]] = {}
    specs: list[tuple[str, pd.DataFrame, str, str, dict[str, Any]]] = [
        ("H-C1_dealer_share_trail6", hc1_df, "hc1_high", "net_bp", hc1),
        ("H-C2_concession_all_P", hc2_df, "hc2_high", "net_post_bp", hc2_all),
        ("H-C3_result_dealer_share", hc3_df, "hc3_high", "net_post_bp", hc3),
        ("H-C4_offering_size", hc4_df, "hc4_high", "net_bp", hc4),
    ]
    for cid, cdf, fcol, ncol, summary in specs:
        ret_hi = cdf.loc[cdf[fcol], ncol].to_numpy(dtype=np.float64)
        cond_returns[cid] = ret_hi
        t_val = summary["high_net_nw_t"]
        n_hi = int(summary["n_high"])
        p_one = float(summary["p_high_net_one_sided"])
        p_two = (
            float(2.0 * stats.t.sf(abs(t_val), df=n_hi - 1))
            if (t_val is not None and n_hi > 2)
            else 1.0
        )
        family_entries.append(
            {
                "id": cid,
                "n_high": n_hi,
                "mean_net_bp": summary["high_mean_net_bp"],
                "nw_t": t_val,
                "sr_per_auction": summary["high_net_sr_per_auction"],
                "sharpe_ann": summary["high_net_sharpe_ann"],
                "p_one_sided": p_one,
                "p_two_sided": p_two,
                "p_diff_gross_one_sided": summary["p_diff_gross_one_sided"],
            }
        )

    return {"H-C1": hc1, "H-C2": hc2, "H-C3": hc3, "H-C4": hc4}, family_entries, cond_returns


def _summarize_post_decay(
    p_w: pd.DataFrame,
    bar_cache: BarCache,
    inputs: StudyInputs,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Compute post-leg execution decay for T_c + {2, 5, 10, 15, 30} min."""
    base_cols = ["auction_id", "auction_date", "close_utc", "window", "tenor_years", "primary_root"]
    decay_fe: dict[str, Any] = {}
    decay_fh: dict[str, Any] = {}
    for d_min in DECAY_POST_STARTS_MIN:
        for dest, fixed_exit in (
            (decay_fe, PRIMARY_POST_START_MIN + PRIMARY_WINDOW_MIN),
            (decay_fh, None),
        ):
            dp, _ = build_trade_panel(
                p_w[base_cols],
                bar_cache,
                inputs.tick_lookup,
                post_start_min=d_min,
                post_fixed_exit_min=fixed_exit,
            )
            post_g = dp["post_leg_bp"].to_numpy(dtype=np.float64)
            post_n = dp["net_post_bp"].to_numpy(dtype=np.float64)
            pg_t, _ = newey_west_mean_t(post_g)
            pn_t, _ = newey_west_mean_t(post_n)
            dest[f"tc_plus_{d_min}m"] = {
                "n_auctions": len(dp),
                "mean_post_leg_bp": _clean_float(float(np.mean(post_g))),
                "post_leg_nw_t": _clean_float(pg_t),
                "mean_net_post_bp": _clean_float(float(np.mean(post_n))),
                "net_post_nw_t": _clean_float(pn_t),
            }
    return decay_fe, decay_fh


def _compute_hygiene_diagnostics(
    win: str,
    yrs: float,
    *,
    elig_w: pd.DataFrame,
    p_w: pd.DataFrame,
    bar_cache: BarCache,
    inputs: StudyInputs,
) -> dict[str, Any]:
    """Compute data-hygiene diagnostic checks (not counted as tuned strategy variants)."""
    remapped = elig_w.loc[elig_w["auctioned_tenor_years"].isin(PRIMARY_TENORS)].copy()
    remapped["remapped_root"] = remapped["auctioned_tenor_years"].map(PRIMARY_TENOR_MAP)
    remapped_panel, _ = build_trade_panel(
        remapped, bar_cache, inputs.tick_lookup, root_col="remapped_root"
    )
    remapped_sum = summarize_trades(remapped_panel, yrs)
    remapped_sum["n_dropped_short_reopenings_from_P"] = int(
        (~p_w["auctioned_tenor_years"].isin(PRIMARY_TENORS)).sum()
    )
    remapped_sum["n_remapped_within_P"] = int(
        (
            p_w["auctioned_tenor_years"].isin(PRIMARY_TENORS)
            & (p_w["auctioned_tenor_years"] != p_w["tenor_years"])
        ).sum()
    )

    no_small = p_w.loc[p_w["offering_amt"] >= SMALL_TEST_AUCTION_THRESHOLD_USD]
    no_small_sum = summarize_trades(no_small, yrs)
    no_small_sum["n_dropped"] = int(len(p_w) - len(no_small))

    no_dual = p_w.loc[p_w["auction_date"] != dt.date(2016, 9, 12)]
    no_dual_sum = summarize_trades(no_dual, yrs)
    no_dual_sum["n_dropped"] = int(len(p_w) - len(no_dual))

    zt_elig = elig_w.loc[elig_w["tenor_years"].isin([2, 3])].copy()
    zt_inst, _ = build_trade_panel(zt_elig, bar_cache, inputs.tick_lookup, use_actual_zt_tick=False)
    zt_actual, _ = build_trade_panel(
        zt_elig, bar_cache, inputs.tick_lookup, use_actual_zt_tick=True
    )

    # Apples-to-apples 10y -> ZN vs 10y -> TN on identical dates >= 2016-01-12
    e10_tn = elig_w.loc[
        (elig_w["tenor_years"] == 10) & (elig_w["auction_date"] >= TN_LAUNCH_DATE)
    ].copy()
    tn_yrs = _effective_span_years(win, 10, "TN", inputs.windows)
    e10_tn["r_zn"] = "ZN"
    e10_tn["r_tn"] = "TN"
    p_zn_16, _ = build_trade_panel(e10_tn, bar_cache, inputs.tick_lookup, root_col="r_zn")
    p_tn_16, _ = build_trade_panel(e10_tn, bar_cache, inputs.tick_lookup, root_col="r_tn")

    # Clean 7y (security_term == '7-Year') vs misclassified 7y reopenings
    clean_7y = p_w.loc[(p_w["tenor_years"] == 7) & (p_w["auctioned_tenor_years"] == 7)]

    # FOMC minutes auctions alone
    min_only = p_w.loc[p_w["auction_date"].isin(inputs.fomc_minutes_dates)]

    diag: dict[str, Any] = {
        "auctioned_tenor_from_security_term": remapped_sum,
        "drop_small_value_test_auctions": no_small_sum,
        "drop_2016_09_12_dual_1300_day": no_dual_sum,
        "zt_2y_3y_instruments_tick_mean_cost_bp": _clean_float(float(zt_inst["cost_bp"].mean())),
        "zt_2y_3y_actual_traded_tick_mean_cost_bp": _clean_float(
            float(zt_actual["cost_bp"].mean())
        ),
        "apples_to_apples_10y_post_2016": {
            "ZN": summarize_trades(p_zn_16, tn_yrs, include_pbps_usd=True),
            "TN": summarize_trades(p_tn_16, tn_yrs, include_pbps_usd=True),
        },
        "clean_7y_excluding_cross_tenor_reopenings": summarize_trades(clean_7y, yrs),
        "fomc_minutes_auctions_only": summarize_trades(min_only, yrs),
    }

    if win == "validation":
        no_mar20 = p_w.loc[
            ~(
                (p_w["auction_date"] >= dt.date(2020, 3, 1))
                & (p_w["auction_date"] <= dt.date(2020, 3, 31))
            )
        ]
        ex_m = summarize_trades(no_mar20, yrs)
        ex_m["n_dropped"] = int(len(p_w) - len(no_mar20))
        ex_m["note"] = "Post-hoc trim reported strictly as diagnostic sensitivity; never evidence."
        diag["ex_march_2020_covid_shock"] = ex_m

    return diag


def _extreme_auctions(p_w: pd.DataFrame, *, n: int = 5) -> dict[str, list[dict[str, Any]]]:
    cols = [
        "auction_date",
        "tenor_years",
        "primary_root",
        "reopening",
        "pre_leg_bp",
        "post_leg_bp",
        "gross_bp",
        "net_bp",
    ]

    def _pack(df_sub: pd.DataFrame) -> list[dict[str, Any]]:
        return [
            {
                "auction_date": r["auction_date"].isoformat(),
                "tenor_years": int(r["tenor_years"]),
                "root": str(r["primary_root"]),
                "reopening": bool(r["reopening"]),
                "pre_leg_bp": _clean_float(float(r["pre_leg_bp"])),
                "post_leg_bp": _clean_float(float(r["post_leg_bp"])),
                "gross_bp": _clean_float(float(r["gross_bp"])),
                "net_bp": _clean_float(float(r["net_bp"])),
            }
            for _, r in df_sub[cols].iterrows()
        ]

    return {
        "top_gross": _pack(p_w.nlargest(n, "gross_bp")),
        "bottom_gross": _pack(p_w.nsmallest(n, "gross_bp")),
    }


def run_robustness(
    eligible_df: pd.DataFrame,
    primary_panel: pd.DataFrame,
    bar_cache: BarCache,
    inputs: StudyInputs,
) -> dict[str, Any]:
    """Run all pre-registered robustness checks plus data-hygiene sensitivities."""
    out: dict[str, Any] = {}
    for win in ("development", "validation"):
        lo, hi = inputs.windows[win]
        yrs = span_years(lo, hi)
        p_w = primary_panel.loc[primary_panel["window"] == win].copy()
        elig_w = eligible_df.loc[eligible_df["window"] == win].copy()

        sp_defs = (
            [
                ("2010_2014", dt.date(2010, 6, 7), dt.date(2014, 12, 31)),
                ("2015_2018", dt.date(2015, 1, 1), dt.date(2018, 12, 31)),
            ]
            if win == "development"
            else [
                ("2019_2021", dt.date(2019, 1, 1), dt.date(2021, 12, 31)),
                ("2022_2024", dt.date(2022, 1, 1), dt.date(2024, 7, 31)),
            ]
        )
        subperiods = {
            label: summarize_trades(
                p_w.loc[(p_w["auction_date"] >= s_lo) & (p_w["auction_date"] <= s_hi)],
                span_years(s_lo, s_hi),
            )
            for label, s_lo, s_hi in sp_defs
        }

        long_p = p_w.loc[p_w["tenor_years"].isin([10, 20, 30])]
        new_vs_reop = {
            "all_P_new_issue": summarize_trades(p_w.loc[~p_w["reopening"]], yrs),
            "all_P_reopening": summarize_trades(p_w.loc[p_w["reopening"]], yrs),
            "long_10y_20y_30y_new_issue": summarize_trades(long_p.loc[~long_p["reopening"]], yrs),
            "long_10y_20y_30y_reopening": summarize_trades(long_p.loc[long_p["reopening"]], yrs),
        }

        is_min = p_w["auction_date"].isin(inputs.fomc_minutes_dates)
        minutes_dropped = summarize_trades(p_w.loc[~is_min], yrs)
        minutes_dropped["n_dropped"] = int(is_min.sum())

        is_me = p_w["auction_date"].isin(inputs.last_bday_of_month)
        month_end_dropped = summarize_trades(p_w.loc[~is_me], yrs)
        month_end_dropped["n_dropped"] = int(is_me.sum())

        stress_cols = [
            "auction_id",
            "auction_date",
            "close_utc",
            "window",
            "tenor_years",
            "primary_root",
        ]
        stress_panel, _ = build_trade_panel(
            p_w[stress_cols], bar_cache, inputs.tick_lookup, tick_mult=STRESS_TICK_MULT
        )
        cost_stress = summarize_trades(stress_panel, yrs)

        e10 = elig_w.loc[elig_w["tenor_years"] == 10].copy()
        spillover: dict[str, Any] = {}
        for s_root in ("ZF", "ZN", "ZB", "UB"):
            e10["eval_root"] = s_root
            sp_panel, _ = build_trade_panel(
                e10, bar_cache, inputs.tick_lookup, root_col="eval_root"
            )
            spillover[s_root] = summarize_trades(sp_panel, yrs, include_pbps_usd=True)

        decay_fe, decay_fh = _summarize_post_decay(p_w, bar_cache, inputs)
        hygiene_diag = _compute_hygiene_diagnostics(
            win, yrs, elig_w=elig_w, p_w=p_w, bar_cache=bar_cache, inputs=inputs
        )

        out[win] = {
            "subperiods": subperiods,
            "new_issue_vs_reopening": new_vs_reop,
            "minutes_dropped": minutes_dropped,
            "month_end_dropped": month_end_dropped,
            "cost_stress_1_5_ticks": cost_stress,
            "cross_curve_spillover_10y": spillover,
            "execution_decay_fixed_exit_1605": decay_fe,
            "execution_decay_fixed_180m_hold": decay_fh,
            "data_hygiene_diagnostics": hygiene_diag,
            "extreme_auctions": _extreme_auctions(p_w),
        }
    return out


def evaluate_kill_criteria(
    primary: dict[str, dict[str, Any]],
    placebo: dict[str, Any],
    robustness: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate all five pre-registered kill criteria and assign final status."""
    dev = primary["development"]
    val = primary["validation"]

    dev_n = dev["mean_net_bp"]
    dev_t = dev["nw_t"]
    kc1_fail = (dev_n is None or dev_n <= 0.0) or (dev_t is None or dev_t < 2.0)

    val_n = val["mean_net_bp"]
    kc2_fail = val_n is None or val_n <= 0.0

    dev_auc_g = dev["mean_gross_bp"]
    dev_ctl_g = placebo["development"]["control_matched"]["mean_gross_bp"]
    dev_ctl_t = placebo["development"]["control_matched"]["gross_nw_t"]
    dev_pool_g = placebo["development"]["control_pooled"]["mean_gross_bp"]
    dev_pool_t = placebo["development"]["control_pooled"]["gross_nw_t"]
    kc3_matched_fail = (
        dev_auc_g is not None
        and dev_auc_g > 0.0
        and dev_ctl_g is not None
        and dev_ctl_t is not None
        and dev_ctl_g >= 0.5 * dev_auc_g
        and dev_ctl_t >= 2.0
    )
    kc3_pooled_fail = (
        dev_auc_g is not None
        and dev_auc_g > 0.0
        and dev_pool_g is not None
        and dev_pool_t is not None
        and dev_pool_g >= 0.5 * dev_auc_g
        and dev_pool_t >= 2.0
    )
    kc3_fail = kc3_matched_fail or kc3_pooled_fail

    # Round 2 Convention 5 & Amendment 4: KC4 moves ONLY post-leg entry to T_c + 15m,
    # keeping exit unchanged at T_c + 185m (16:05 ET).
    dec_fe = robustness["development"]["execution_decay_fixed_exit_1605"]
    dec_fh = robustness["development"]["execution_decay_fixed_180m_hold"]
    base_post = dec_fe["tc_plus_5m"]["mean_post_leg_bp"]
    post_15_fe = dec_fe["tc_plus_15m"]["mean_post_leg_bp"]
    post_15_fh = dec_fh["tc_plus_15m"]["mean_post_leg_bp"]
    if base_post is None or base_post <= 0.0:
        kc4_verdict = "not_applicable"
        rem_fe = None
        rem_fh = None
    else:
        rem_fe = 1.0 - (post_15_fe / base_post) if post_15_fe is not None else None
        rem_fh = 1.0 - (post_15_fh / base_post) if post_15_fh is not None else None
        flagged = rem_fe is not None and rem_fe > 0.75
        kc4_verdict = "flag" if flagged else "pass"

    dev_g_t = dev["gross_nw_t"]
    existence_pass = (
        dev_auc_g is not None
        and dev_auc_g > 0.0
        and dev_g_t is not None
        and dev_g_t >= 2.0
        and not kc3_fail
    )

    if not kc1_fail and not kc2_fail and not kc3_fail:
        status = "research-pass"
        rationale = "Passed KC1, KC2, and KC3; eligible for one-shot holdout run by Claude."
    elif kc1_fail and existence_pass:
        status = "watch"
        rationale = (
            "Rejected as a stand-alone trade (KC1 and KC2 fired), but development gross effect "
            "is positive with NW t >= 2 and placebo KC3 did not fire -> watch as a supply-timing "
            "conditioner."
        )
    else:
        status = "rejected"
        rationale = "Failed stand-alone kill criteria and did not satisfy existence watch criteria."

    return {
        "KC1_development_net": {
            "rule": "dev mean_net_bp <= 0 or NW t < 2.0 -> reject as stand-alone trade",
            "verdict": "fail" if kc1_fail else "pass",
            "evidence": {
                "mean_net_bp": dev_n,
                "nw_t": dev_t,
                "n_auctions": dev["n_auctions"],
            },
        },
        "KC2_validation_net": {
            "rule": "val mean_net_bp <= 0 -> reject",
            "verdict": "fail" if kc2_fail else "pass",
            "evidence": {
                "mean_net_bp": val_n,
                "nw_t": val["nw_t"],
                "n_auctions": val["n_auctions"],
            },
        },
        "KC3_placebo": {
            "rule": (
                "control mean_gross_bp >= 50% of auction mean_gross_bp "
                "with control t >= 2 -> reject"
            ),
            "verdict": "fail" if kc3_fail else "pass",
            "evidence": {
                "dev_auction_mean_gross_bp": dev_auc_g,
                "dev_control_matched_mean_gross_bp": dev_ctl_g,
                "dev_control_matched_nw_t": dev_ctl_t,
                "dev_control_pooled_mean_gross_bp": dev_pool_g,
                "dev_control_pooled_nw_t": dev_pool_t,
                "val_auction_mean_gross_bp": val["mean_gross_bp"],
                "val_control_matched_mean_gross_bp": placebo["validation"]["control_matched"][
                    "mean_gross_bp"
                ],
                "val_control_matched_nw_t": placebo["validation"]["control_matched"]["gross_nw_t"],
            },
        },
        "KC4_execution_decay": {
            "rule": (
                "starting post-leg at T_c + 15m (exit unchanged at T_c + 185m / 16:05 ET) "
                "removes > 75% of post-leg gross -> flag (not a kill)"
            ),
            "verdict": kc4_verdict,
            "evidence": {
                "dev_post_5m_gross_bp": base_post,
                "dev_post_15m_fixed_exit_gross_bp": post_15_fe,
                "frac_removed_fixed_exit": _clean_float(rem_fe),
                "dev_post_15m_fixed_hold_info_only_bp": post_15_fh,
                "frac_removed_fixed_hold_info_only": _clean_float(rem_fh),
                "val_post_5m_gross_bp": robustness["validation"]["execution_decay_fixed_exit_1605"][
                    "tc_plus_5m"
                ]["mean_post_leg_bp"],
                "val_post_15m_fixed_exit_gross_bp": robustness["validation"][
                    "execution_decay_fixed_exit_1605"
                ]["tc_plus_15m"]["mean_post_leg_bp"],
            },
        },
        "KC5_holdout": {
            "rule": (
                "holdout (2024-08-01..2026-11-20) mean_net_bp <= 0 -> reject (run once by Claude)"
            ),
            "verdict": "not_run",
            "evidence": "Holdout data physically absent from study extract.",
        },
        "existence_test": {
            "pass": bool(existence_pass),
            "dev_mean_gross_bp": dev_auc_g,
            "dev_gross_nw_t": dev_g_t,
            "val_mean_gross_bp": val["mean_gross_bp"],
            "val_gross_nw_t": val["gross_nw_t"],
        },
        "overall_status": status,
        "rationale": rationale,
    }


def compute_intraday_yield_paths(
    primary_panel: pd.DataFrame,
    ctrl_panel: pd.DataFrame,
    bar_cache: BarCache,
    *,
    root_col: str = "primary_root",
) -> dict[str, dict[str, Any]]:
    """Compute minute-by-minute cumulative yield-equivalent path from T_c - 180 to +185 min.

    For each day, anchor ``P(-180)`` is ``open`` of the first bar at or after ``T_c - 180m``.
    For every minute ``m in -179..+185``, ``P(m)`` is ``close`` of the last bar strictly
    before ``T_c + m min`` (causal forward-fill from ``P(-180)`` if no bar precedes ``m``).
    Yield-equivalent change in bp = ``-1e4 * (P(m) - P(-180)) / P(-180) / D_root``
    (positive = yield up / price down, matching SR 1188 Figure 2's inverted V).
    """
    grid_s = PATH_REL_MINUTES.astype(np.float64) * 60.0

    def _day_path(root: str, d: dt.date) -> npt.NDArray[np.float64] | None:
        day_bars = bar_cache.get(root, {}).get(d)
        if day_bars is None:
            return None
        rel_s, opens, closes = day_bars
        i0 = int(np.searchsorted(rel_s, -180.0 * 60.0, side="left"))
        if i0 >= len(rel_s) or rel_s[i0] >= -60.0:
            return None
        p0 = float(opens[i0])
        if p0 <= 0.0:
            return None
        idx_before = np.searchsorted(rel_s, grid_s, side="left") - 1
        px = np.where(idx_before >= i0, closes[np.maximum(idx_before, 0)], p0)
        px[0] = p0
        return -1e4 * (px - p0) / p0 / DURATION_BY_ROOT[root]

    out: dict[str, dict[str, Any]] = {}
    for win in ("development", "validation"):
        auc_w = primary_panel.loc[primary_panel["window"] == win]
        ctl_w = ctrl_panel.loc[ctrl_panel["window"] == win]

        auc_paths: list[npt.NDArray[np.float64]] = []
        auc_ids: list[int] = []
        for _, row in auc_w.iterrows():
            p = _day_path(str(row[root_col]), row["auction_date"])
            if p is not None:
                auc_paths.append(p)
                auc_ids.append(int(row["auction_id"]))

        ctl_by_aid: dict[int, list[npt.NDArray[np.float64]]] = {}
        for _, row in ctl_w.iterrows():
            p = _day_path(str(row["root"]), row["control_date"])
            if p is not None:
                ctl_by_aid.setdefault(int(row["auction_id"]), []).append(p)

        ctl_matched_paths = [
            np.mean(np.vstack(ctl_by_aid[aid]), axis=0) for aid in auc_ids if aid in ctl_by_aid
        ]
        auc_mat = np.vstack(auc_paths)
        ctl_mat = np.vstack(ctl_matched_paths)
        out[win] = {
            "minutes": PATH_REL_MINUTES.tolist(),
            "n_auctions": int(auc_mat.shape[0]),
            "n_control_matched": int(ctl_mat.shape[0]),
            "auction_mean_bp": np.mean(auc_mat, axis=0).tolist(),
            "auction_se_bp": (
                np.std(auc_mat, axis=0, ddof=1) / math.sqrt(auc_mat.shape[0])
            ).tolist(),
            "control_mean_bp": np.mean(ctl_mat, axis=0).tolist(),
            "control_se_bp": (
                np.std(ctl_mat, axis=0, ddof=1) / math.sqrt(ctl_mat.shape[0])
            ).tolist(),
        }
    return out


def _check_bar_corruption_causality(
    primary_panel: pd.DataFrame,
    bar_cache: BarCache,
    rng: np.random.Generator,
) -> tuple[bool, bool, bool, int]:
    """Corrupt all bars (and entry-bar close) after each leg's entry; check invariance."""
    sample_df = primary_panel.iloc[
        np.linspace(0, len(primary_panel) - 1, min(40, len(primary_panel)), dtype=int)
    ]
    pre_ok = True
    post_ok = True
    hc2_ok = True

    for _, row in sample_df.iterrows():
        root = str(row["primary_root"])
        d: dt.date = row["auction_date"]
        rel_s, opens, closes = bar_cache[root][d]

        # Pre-leg entry: corrupt entry bar's close and all subsequent bars
        i_a = int(np.searchsorted(rel_s, -180.0 * 60.0, side="left"))
        opens_c1 = opens.copy()
        closes_c1 = closes.copy()
        closes_c1[i_a:] = closes_c1[i_a:] * 5.0 + rng.normal(0.0, 10.0, len(rel_s) - i_a)
        if i_a + 1 < len(rel_s):
            opens_c1[i_a + 1 :] = opens_c1[i_a + 1 :] * 5.0 + rng.normal(
                0.0, 10.0, len(rel_s) - i_a - 1
            )
        p_a_new, _, _, _ = extract_leg_prices(rel_s, opens_c1, closes_c1, -180.0 * 60.0, -60.0)
        if not math.isclose(p_a_new, float(row["p_a_pts"]), rel_tol=0.0, abs_tol=1e-12):
            pre_ok = False

        # Post-leg entry: corrupt post-entry bar's close and all subsequent bars
        i_c = int(np.searchsorted(rel_s, 5.0 * 60.0, side="left"))
        opens_c2 = opens.copy()
        closes_c2 = closes.copy()
        closes_c2[i_c:] = closes_c2[i_c:] * 5.0 + rng.normal(0.0, 10.0, len(rel_s) - i_c)
        if i_c + 1 < len(rel_s):
            opens_c2[i_c + 1 :] = opens_c2[i_c + 1 :] * 5.0 + rng.normal(
                0.0, 10.0, len(rel_s) - i_c - 1
            )
        p_a2, p_b2, _, _ = extract_leg_prices(rel_s, opens_c2, closes_c2, -180.0 * 60.0, -60.0)
        p_c2, _, _, _ = extract_leg_prices(rel_s, opens_c2, closes_c2, 5.0 * 60.0, 185.0 * 60.0)
        if not math.isclose(p_c2, float(row["p_c_pts"]), rel_tol=0.0, abs_tol=1e-12):
            post_ok = False
        r_pre_2 = 1e4 * (p_b2 - p_a2) / p_a2
        if not math.isclose(r_pre_2, float(row["r_pre_pbps"]), rel_tol=0.0, abs_tol=1e-12):
            hc2_ok = False
    return pre_ok, post_ok, hc2_ok, len(sample_df)


def _check_result_corruption_causality(
    inputs: StudyInputs,
    primary_panel: pd.DataFrame,
    bar_cache: BarCache,
    rng: np.random.Generator,
) -> tuple[bool, bool, bool]:
    """Corrupt auction result fields; verify primary trade, H-C4, and H-C1 invariance."""
    corrupted_auc = inputs.auctions_all.copy()
    n_rows = len(corrupted_auc)
    for col in RESULT_FIELDS:
        if col == "total_accepted":
            corrupted_auc[col] = rng.integers(50_000_000_000, 90_000_000_000, size=n_rows)
        elif col == "soma_accepted":
            corrupted_auc[col] = rng.integers(0, 5_000_000_000, size=n_rows)
        elif col == "primary_dealer_accepted":
            corrupted_auc[col] = rng.integers(1_000_000_000, 30_000_000_000, size=n_rows)
        else:
            corrupted_auc[col] = rng.uniform(1.0, 99.0, size=n_rows)

    nom_corr = compute_causal_auction_features(corrupted_auc)
    elig_corr, _ = filter_nominal_auctions(inputs, nom_corr)
    prim_elig_corr = elig_corr.loc[elig_corr["in_primary_set"]].reset_index(drop=True)
    prim_panel_corr, _ = build_trade_panel(prim_elig_corr, bar_cache, inputs.tick_lookup)

    check_cols = (
        "p_a_pts",
        "p_b_pts",
        "p_c_pts",
        "p_d_pts",
        "pre_leg_bp",
        "post_leg_bp",
        "gross_bp",
        "cost_bp",
        "net_bp",
    )
    primary_ok = len(prim_panel_corr) == len(primary_panel) and all(
        np.allclose(
            prim_panel_corr[col].to_numpy(dtype=np.float64),
            primary_panel[col].to_numpy(dtype=np.float64),
            atol=1e-12,
            equal_nan=True,
        )
        for col in check_cols
    )
    hc4_ok = bool(
        (prim_panel_corr["hc4_high"].to_numpy() == primary_panel["hc4_high"].to_numpy()).all()
    )

    base_nom = compute_causal_auction_features(inputs.auctions_all)
    hc1_self_ok = True
    for ti in np.linspace(100, len(base_nom) - 1, 10, dtype=int):
        one_corr = inputs.auctions_all.copy()
        mask = (one_corr["cusip"] == base_nom.loc[ti, "cusip"]) & (
            one_corr["auction_date"] == base_nom.loc[ti, "auction_date"]
        )
        one_corr.loc[mask, "primary_dealer_accepted"] = 1
        one_corr.loc[mask, "total_accepted"] = 999_999_999_999
        one_corr.loc[mask, "soma_accepted"] = 0
        recomp = compute_causal_auction_features(one_corr)
        if bool(recomp.loc[ti, "hc1_high"]) != bool(base_nom.loc[ti, "hc1_high"]):
            hc1_self_ok = False
            break
    return primary_ok, hc4_ok, hc1_self_ok


def _check_truncation_causality(
    inputs: StudyInputs,
    primary_panel: pd.DataFrame,
) -> bool:
    """Truncate history at multiple cut dates; verify H-C1..H-C4 decisions unchanged."""
    base_nom = compute_causal_auction_features(inputs.auctions_all)
    base_hc2 = attach_hc2_concession_flag(primary_panel)
    cuts = (
        dt.date(2013, 6, 1),
        dt.date(2016, 1, 1),
        dt.date(2018, 12, 31),
        dt.date(2022, 1, 1),
    )
    for cut in cuts:
        trunc_nom = compute_causal_auction_features(
            inputs.auctions_all.loc[inputs.auctions_all["auction_date"] <= cut].copy()
        )
        base_sub = base_nom.loc[base_nom["auction_date"] <= cut].reset_index(drop=True)
        for col in ("hc1_high", "hc3_high", "hc4_high"):
            if not (trunc_nom[col].to_numpy() == base_sub[col].to_numpy()).all():
                return False
        trunc_hc2 = attach_hc2_concession_flag(
            primary_panel.loc[primary_panel["auction_date"] <= cut].copy()
        )
        base_hc2_sub = base_hc2.loc[base_hc2["auction_date"] <= cut].reset_index(drop=True)
        if not (trunc_hc2["hc2_high"].to_numpy() == base_hc2_sub["hc2_high"].to_numpy()).all():
            return False
    return True


def _check_nan_skip_trailing_causality() -> bool:
    """Verify ``trailing_nonnull_stat`` skips missing values and stays strictly causal."""
    s = pd.Series([1.0, math.nan, 3.0, 5.0, math.nan, 9.0], dtype=np.float64)
    got = trailing_nonnull_stat(s, 2, "mean")
    # At idx 0..2 fewer than 2 prior finite values; idx 3 -> mean(1,3)=2; idx 4 -> mean(3,5)=4;
    # idx 5 -> mean(3,5)=4 (idx 4 was NaN, skipped!).
    expected = [math.nan, math.nan, math.nan, 2.0, 4.0, 4.0]
    for a, b in zip(got.tolist(), expected, strict=True):
        if math.isnan(b):
            if not math.isnan(a):
                return False
        elif not math.isclose(a, b, rel_tol=0.0, abs_tol=1e-12):
            return False
    # Corrupting tail value at idx 5 must leave indices 0..5 unchanged
    s2 = s.copy()
    s2.iloc[5] = 1e9
    got2 = trailing_nonnull_stat(s2, 2, "mean")
    return bool(np.allclose(got.to_numpy(), got2.to_numpy(), atol=1e-12, equal_nan=True))


def _check_auc1b_causality(
    inputs: StudyInputs,
    auc1b_panel: pd.DataFrame,
    bar_cache: BarCache,
    rng: np.random.Generator,
) -> tuple[bool, bool]:
    """Corrupt post-entry bars and all auction result fields; verify AUC-1b invariance."""
    sample_df = auc1b_panel.iloc[
        np.linspace(0, len(auc1b_panel) - 1, min(40, len(auc1b_panel)), dtype=int)
    ]
    bars_ok = True
    for _, row in sample_df.iterrows():
        rel_s, opens, closes = bar_cache[AUC1B_ROOT][row["auction_date"]]
        for start_s, end_s, col in (
            (-60.0 * AUC1B_PRE_WINDOW_MIN, -60.0 * PRIMARY_PRE_EXIT_OFFSET_MIN, "p_a_pts"),
            (60.0 * AUC1B_POST_START_MIN, 60.0 * AUC1B_POST_EXIT_MIN, "p_c_pts"),
        ):
            idx = int(np.searchsorted(rel_s, start_s, side="left"))
            o_c = opens.copy()
            c_c = closes.copy()
            c_c[idx:] = c_c[idx:] * 4.0 + rng.normal(0.0, 5.0, len(rel_s) - idx)
            if idx + 1 < len(rel_s):
                o_c[idx + 1 :] = o_c[idx + 1 :] * 4.0 + rng.normal(0.0, 5.0, len(rel_s) - idx - 1)
            p_new, _, _, _ = extract_leg_prices(rel_s, o_c, c_c, start_s, end_s)
            if not math.isclose(p_new, float(row[col]), rel_tol=0.0, abs_tol=1e-12):
                bars_ok = False

    corrupted_auc = inputs.auctions_all.copy()
    n_rows = len(corrupted_auc)
    for col in RESULT_FIELDS:
        if col == "total_accepted":
            corrupted_auc[col] = rng.integers(50_000_000_000, 90_000_000_000, size=n_rows)
        elif col == "soma_accepted":
            corrupted_auc[col] = rng.integers(0, 5_000_000_000, size=n_rows)
        elif col == "primary_dealer_accepted":
            corrupted_auc[col] = rng.integers(1_000_000_000, 30_000_000_000, size=n_rows)
        else:
            corrupted_auc[col] = rng.uniform(1.0, 99.0, size=n_rows)
    nom_corr = compute_causal_auction_features(corrupted_auc)
    elig_corr, _ = filter_nominal_auctions(inputs, nom_corr)
    sub_corr = elig_corr.loc[elig_corr["auctioned_tenor_years"].isin(AUC1B_TENORS)].copy()
    sub_corr["auc1b_root"] = AUC1B_ROOT
    panel_corr, _ = build_trade_panel(
        sub_corr,
        bar_cache,
        inputs.tick_lookup,
        root_col="auc1b_root",
        window_min=AUC1B_PRE_WINDOW_MIN,
        post_start_min=AUC1B_POST_START_MIN,
        post_fixed_exit_min=AUC1B_POST_EXIT_MIN,
    )
    res_ok = len(panel_corr) == len(auc1b_panel) and all(
        np.allclose(
            panel_corr[c].to_numpy(dtype=np.float64),
            auc1b_panel[c].to_numpy(dtype=np.float64),
            atol=1e-12,
            equal_nan=True,
        )
        for c in ("p_a_pts", "p_b_pts", "p_c_pts", "p_d_pts", "gross_bp", "cost_bp", "net_bp")
    )
    return bars_ok, res_ok


def run_causality_self_checks(
    inputs: StudyInputs,
    eligible_df: pd.DataFrame,
    primary_panel: pd.DataFrame,
    auc1b_panel: pd.DataFrame,
    bar_cache: BarCache,
) -> dict[str, Any]:
    """Run mandatory causality self-checks (bar corruption, result corruption, truncation)."""
    rng = np.random.default_rng(RANDOM_SEED)
    pre_ok, post_ok, hc2_ok, n_bars_checked = _check_bar_corruption_causality(
        primary_panel, bar_cache, rng
    )
    primary_ok, hc4_ok, hc1_self_ok = _check_result_corruption_causality(
        inputs, primary_panel, bar_cache, rng
    )
    trunc_ok = _check_truncation_causality(inputs, primary_panel)
    nan_skip_ok = _check_nan_skip_trailing_causality()
    auc1b_bars_ok, auc1b_res_ok = _check_auc1b_causality(inputs, auc1b_panel, bar_cache, rng)
    all_passed = all(
        [
            pre_ok,
            post_ok,
            hc2_ok,
            primary_ok,
            hc4_ok,
            hc1_self_ok,
            trunc_ok,
            nan_skip_ok,
            auc1b_bars_ok,
            auc1b_res_ok,
        ]
    )
    if not all_passed:
        msg = "Causality self-check FAILED!"
        raise AssertionError(msg)

    return {
        "all_passed": all_passed,
        "bar_corruption_after_pre_entry_unchanged": pre_ok,
        "bar_corruption_after_post_entry_unchanged": post_ok,
        "bar_corruption_after_post_entry_hc2_unchanged": hc2_ok,
        "result_fields_corruption_primary_trade_unchanged": primary_ok,
        "result_fields_corruption_hc4_unchanged": hc4_ok,
        "own_result_corruption_hc1_pre_auction_unchanged": hc1_self_ok,
        "truncation_causality_hc1_hc2_hc3_hc4_unchanged": trunc_ok,
        "trailing_window_nan_skip_causality_ok": nan_skip_ok,
        "auc1b_bar_corruption_after_entry_unchanged": auc1b_bars_ok,
        "auc1b_result_fields_corruption_unchanged": auc1b_res_ok,
        "n_auctions_spot_checked_bars": n_bars_checked,
        "n_eligible_checked_results": len(eligible_df),
        "n_auc1b_checked_results": len(auc1b_panel),
    }


def plot_intraday_path_figure(paths: dict[str, dict[str, Any]], out_path: Path) -> None:
    """Plot SR 1188 Figure 2 analogue: cumulative yield-equivalent bp path around auction."""
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 5.4), sharey=True)
    titles = {
        "development": "Development (2010-06 to 2018-12)",
        "validation": "Validation (2019-01 to 2024-07)",
    }
    for ax, win in zip(axes, ("development", "validation"), strict=True):
        d = paths[win]
        mins = np.asarray(d["minutes"], dtype=np.float64)
        a_m = np.asarray(d["auction_mean_bp"], dtype=np.float64)
        a_se = np.asarray(d["auction_se_bp"], dtype=np.float64)
        c_m = np.asarray(d["control_mean_bp"], dtype=np.float64)
        c_se = np.asarray(d["control_se_bp"], dtype=np.float64)

        ax.axhline(0.0, color="#666666", lw=0.8, ls=":")
        ax.axvline(-1.0, color="#999999", lw=0.9, ls="--", label="Pre-exit (-1m)")
        ax.axvline(0.0, color="#222222", lw=1.2, ls="-", label="Auction close (13:00 ET)")
        ax.axvline(5.0, color="#b03a2e", lw=0.9, ls="--", label="Post-entry (+5m)")

        ax.plot(mins, a_m, color="#1f4e79", lw=2.0, label=f"Auction days (n={d['n_auctions']})")
        ax.fill_between(mins, a_m - 1.96 * a_se, a_m + 1.96 * a_se, color="#1f4e79", alpha=0.16)
        ax.plot(mins, c_m, color="#7f8c8d", lw=1.6, ls="-.", label="Matched control days")
        ax.fill_between(mins, c_m - 1.96 * c_se, c_m + 1.96 * c_se, color="#7f8c8d", alpha=0.14)

        ax.set_title(titles[win], fontsize=11, fontweight="bold")
        ax.set_xlabel("Minutes relative to 13:00 ET competitive close")
        ax.set_xlim(-180, 185)
        ax.set_ylim(-0.52, 0.86)
        ax.grid(True, alpha=0.25)
        ax.legend(loc="upper left", fontsize=8.5, frameon=True, framealpha=0.92)

    axes[0].set_ylabel(
        "Cumulative yield-equivalent move from T_c - 180m (bp)\n(+ = yield up / price down)"
    )
    fig.suptitle(
        "AUC-1: Intraday Yield-Equivalent Path on Primary Set P "
        "(Mean & 95% CI, SR 1188 Fig. 2 Analogue)",
        fontsize=12.0,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.94))
    fig.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_cumulative_pnl_figure(primary_panel: pd.DataFrame, out_path: Path) -> None:
    """Plot cumulative gross and net P&L in yield-equivalent bp separately by window."""
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 4.9))
    titles = {
        "development": "Development (2010-06 to 2018-12)",
        "validation": "Validation (2019-01 to 2024-07)",
    }
    for ax, win in zip(axes, ("development", "validation"), strict=True):
        sub = primary_panel.loc[primary_panel["window"] == win].sort_values("close_utc")
        dates = pd.to_datetime(sub["auction_date"])
        cum_gross = np.cumsum(sub["gross_bp"].to_numpy(dtype=np.float64))
        cum_net = np.cumsum(sub["net_bp"].to_numpy(dtype=np.float64))
        cum_pre = np.cumsum(sub["pre_leg_bp"].to_numpy(dtype=np.float64))
        cum_post = np.cumsum(sub["post_leg_bp"].to_numpy(dtype=np.float64))

        ax.axhline(0.0, color="#666666", lw=0.8, ls=":")
        ax.plot(dates, cum_gross, color="#1f4e79", lw=2.0, label="Gross (pre + post)")
        ax.plot(dates, cum_net, color="#c0392b", lw=2.0, label="Net (1 tick + $2.50/leg)")
        ax.plot(dates, cum_pre, color="#2e86c1", lw=1.2, ls="--", alpha=0.85, label="Pre-leg gross")
        ax.plot(
            dates, cum_post, color="#27ae60", lw=1.2, ls="-.", alpha=0.85, label="Post-leg gross"
        )

        if win == "validation":
            mar_pos = int(np.argmin(sub["gross_bp"].to_numpy(dtype=np.float64)))
            mar_dt = dates.iloc[mar_pos]
            mar_y = cum_post[mar_pos]
            ax.annotate(
                "2020-03-12 UB\n(-21.8 bp post-leg)",
                xy=(mar_dt, mar_y),
                xytext=(mar_dt + pd.Timedelta(days=180), mar_y - 2.0),
                fontsize=8.2,
                color="#555555",
                arrowprops={"arrowstyle": "->", "color": "#555555", "lw": 0.9},
            )

        ax.set_title(f"{titles[win]} (n={len(sub)})", fontsize=11, fontweight="bold")
        ax.set_xlabel("Auction date")
        ax.set_ylabel("Cumulative P&L (yield-equivalent bp)")
        ax.xaxis.set_major_locator(mdates.YearLocator(base=2 if win == "development" else 1))
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax.grid(True, alpha=0.25)
        ax.legend(loc="upper left", fontsize=8.5, frameon=True, framealpha=0.92)

    fig.suptitle(
        "AUC-1: Cumulative Gross and Net P&L on Primary Set P (Windows Reported Separately)",
        fontsize=12.0,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.94))
    fig.savefig(out_path, dpi=160)
    plt.close(fig)


def plot_tenor_and_decay_figure(
    by_tenor: dict[str, dict[str, Any]],
    robustness: dict[str, Any],
    out_path: Path,
) -> None:
    """Plot cross-tenor gross vs net P&L and post-leg execution decay (Dev vs Val)."""
    fig, axes = plt.subplots(1, 2, figsize=(13.2, 4.8))

    # Left panel: Gross vs Net by tenor/root in Dev and Val
    ax0 = axes[0]
    keys = ["2y_ZT", "3y_ZT", "5y_ZF", "7y_ZN", "10y_ZN", "10y_TN", "20y_ZB", "30y_UB", "30y_ZB"]
    labels = [
        "2y\nZT",
        "3y\nZT",
        "5y*\nZF",
        "7y*\nZN",
        "10y*\nZN",
        "10y\nTN",
        "20y*\nZB",
        "30y*\nUB",
        "30y\nZB",
    ]
    x = np.arange(len(keys), dtype=np.float64)
    w = 0.20

    dev_g = [by_tenor["development"][k]["mean_gross_bp"] or 0.0 for k in keys]
    val_g = [by_tenor["validation"][k]["mean_gross_bp"] or 0.0 for k in keys]
    dev_n = [by_tenor["development"][k]["mean_net_bp"] or 0.0 for k in keys]
    val_n = [by_tenor["validation"][k]["mean_net_bp"] or 0.0 for k in keys]

    ax0.axhline(0.0, color="#444444", lw=0.9)
    ax0.bar(x - 1.5 * w, dev_g, width=w, color="#1f4e79", label="Dev gross")
    ax0.bar(x - 0.5 * w, dev_n, width=w, color="#7fb3d5", label="Dev net")
    ax0.bar(x + 0.5 * w, val_g, width=w, color="#a93226", label="Val gross")
    ax0.bar(x + 1.5 * w, val_n, width=w, color="#f1948a", label="Val net")
    ax0.set_xticks(x)
    ax0.set_xticklabels(labels, fontsize=8.5)
    ax0.set_ylabel("Mean P&L per auction (yield-equivalent bp)")
    ax0.set_ylim(-0.72, 1.12)
    ax0.set_title(
        "Gross vs Net by Tenor/Root (* = in Primary Set P)", fontsize=10.5, fontweight="bold"
    )
    ax0.grid(True, axis="y", alpha=0.25)
    ax0.legend(loc="upper left", fontsize=8.0, ncol=2, frameon=True, framealpha=0.95)

    # Right panel: Post-leg execution decay (fixed 16:05 exit)
    ax1 = axes[1]
    delays = list(DECAY_POST_STARTS_MIN)
    dev_dec = [
        robustness["development"]["execution_decay_fixed_exit_1605"][f"tc_plus_{m}m"][
            "mean_post_leg_bp"
        ]
        for m in delays
    ]
    val_dec = [
        robustness["validation"]["execution_decay_fixed_exit_1605"][f"tc_plus_{m}m"][
            "mean_post_leg_bp"
        ]
        for m in delays
    ]
    ax1.axhline(0.0, color="#444444", lw=0.9)
    ax1.axvline(5.0, color="#888888", lw=0.9, ls="--", label="Primary start (+5m)")
    ax1.axvline(15.0, color="#b03a2e", lw=0.9, ls=":", label="KC4 check (+15m)")
    ax1.plot(delays, dev_dec, marker="o", color="#1f4e79", lw=2.0, label="Dev post-leg gross")
    ax1.plot(delays, val_dec, marker="s", color="#a93226", lw=2.0, label="Val post-leg gross")
    ax1.set_xticks(delays)
    ax1.set_xticklabels([f"+{m}m" for m in delays])
    ax1.set_xlabel("Post-leg entry delay after 13:00 ET close (exit fixed 16:05 ET)")
    ax1.set_ylabel("Mean post-leg gross P&L (yield-equivalent bp)")
    ax1.set_title("Post-Leg Execution Decay on Primary Set P", fontsize=10.5, fontweight="bold")
    ax1.grid(True, alpha=0.25)
    ax1.legend(loc="upper right", fontsize=8.5, frameon=True)

    fig.suptitle(
        "AUC-1: Cross-Tenor Economics (CTD & Tick Effects) and Post-Auction Decay Speed",
        fontsize=12.0,
        fontweight="bold",
        y=0.98,
    )
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.94))
    fig.savefig(out_path, dpi=160)
    plt.close(fig)


def _collect_auction_dates_by_root(eligible_df: pd.DataFrame) -> dict[str, set[dt.date]]:
    """Collect required 1-second bar dates per futures root across Part A and Part B."""
    dates_by_root: dict[str, set[dt.date]] = {r: set() for r in ROOTS}
    for _, row in eligible_df.iterrows():
        d: dt.date = row["auction_date"]
        t = int(row["tenor_years"])
        at = int(row["auctioned_tenor_years"])
        dates_by_root[PRIMARY_TENOR_MAP[t]].add(d)
        if at in PRIMARY_TENOR_MAP:
            dates_by_root[PRIMARY_TENOR_MAP[at]].add(d)
        if t == 10 or at == 10 or (at in AUC1B_TENORS and str(row["window"]) == "development"):
            for r in ("ZF", "ZN", "ZB", "UB"):
                dates_by_root[r].add(d)
            if d >= TN_LAUNCH_DATE:
                dates_by_root["TN"].add(d)
        if t == 30 or at == 30:
            dates_by_root["ZB"].add(d)
        if at in AUC1B_TENORS:
            dates_by_root[AUC1B_ROOT].add(d)
    return dates_by_root


def load_all_needed_bars(
    eligible_df: pd.DataFrame,
    inputs: StudyInputs,
) -> BarCache:
    """Load 1-second bars for Part A, Part B (49 dev variants + AUC-1b), and controls."""
    dates_by_root = _collect_auction_dates_by_root(eligible_df)

    prim_elig = eligible_df.loc[eligible_df["in_primary_set"]]
    for _, row in match_control_days(prim_elig, inputs, root_col="primary_root").iterrows():
        dates_by_root[str(row["root"])].add(row["control_date"])

    auc1b_elig = eligible_df.loc[eligible_df["auctioned_tenor_years"].isin(AUC1B_TENORS)].copy()
    auc1b_elig["auc1b_root"] = AUC1B_ROOT
    for _, row in match_control_days(auc1b_elig, inputs, root_col="auc1b_root").iterrows():
        dates_by_root[str(row["root"])].add(row["control_date"])

    bar_cache: BarCache = {}
    for root in ROOTS:
        valid_dates = sorted(
            d
            for d in dates_by_root[root]
            if d in inputs.root_trading_dates[root] and (root != "TN" or d >= TN_LAUNCH_DATE)
        )
        LOG.info("Loading 1s bars for %s (%d dates)...", root, len(valid_dates))
        bar_cache[root] = load_bars_for_dates(root, valid_dates)
    return bar_cache


@dataclass(frozen=True, slots=True)
class Auc1bVariantSpec:
    """Immutable specification of one candidate variant in the Round 2 AUC-1b search."""

    variant_id: str
    block: str
    tenors: tuple[int, ...]
    mapping: str
    leg: str
    pre_window_min: int
    post_start_min: int | None
    post_exit_min: int | None
    reopening_only: bool = False
    inv_vol_sizing: bool = False
    exclude_fomc_minutes: bool = True


def compute_causal_ub_trail20_vol() -> dict[dt.date, float]:
    """Compute strictly causal prior-20-session UB intraday (10:00-16:05) return std (bp).

    Uses ``bars_1m("UB")`` sorted by ``ts`` and shifted by 1 session so session ``d``
    uses only sessions strictly earlier than ``d``.
    """
    ub1m = auc1.bars_1m(AUC1B_ROOT).sort_values("ts", ignore_index=True)
    ub1m["sdate"] = pd.to_datetime(ub1m["session_date"]).dt.date
    ub1m["hhmm"] = ub1m["ts"].dt.tz_convert(NY_TZ).dt.strftime("%H:%M")
    ub_win = ub1m.loc[(ub1m["hhmm"] >= "10:00") & (ub1m["hhmm"] <= "16:05")]
    day_oc = ub_win.groupby("sdate").agg(o=("open", "first"), c=("close", "last")).sort_index()
    day_ret_bp = -1e4 * (day_oc["c"] - day_oc["o"]) / day_oc["o"] / DURATION_BY_ROOT[AUC1B_ROOT]
    trail_std = day_ret_bp.shift(1).rolling(20, min_periods=10).std()
    return {
        d: float(v)
        for d, v in zip(trail_std.index.tolist(), trail_std.to_numpy(dtype=np.float64), strict=True)
        if math.isfinite(v)
    }


def _auc1b_roots_for_mapping(
    mapping: str,
    tenor: int,
    auction_date: dt.date,
) -> tuple[tuple[str, float], ...]:
    """Map an auction tenor and date to ``((root, dv01_weight), ...)``."""
    closest_map: dict[int, str] = {
        5: "ZF",
        10: "TN" if auction_date >= TN_LAUNCH_DATE else "ZN",
        20: "ZB",
        30: "UB",
    }
    dispatch: dict[str, tuple[tuple[str, float], ...]] = {
        "ub": (("UB", 1.0),),
        "closest": ((closest_map.get(tenor, "UB"), 1.0),),
        "zb_ub": ((("ZB" if tenor in (10, 20) else "UB"), 1.0),),
        "hybrid_zf_ub": ((("ZF" if tenor == 5 else "UB"), 1.0),),
        "basket_50zb_50ub": (("ZB", 0.5), ("UB", 0.5)),
    }
    if mapping not in dispatch:
        msg = f"unknown AUC-1b mapping: {mapping}"
        raise ValueError(msg)
    return dispatch[mapping]


def build_auc1b_variant_specs() -> list[Auc1bVariantSpec]:
    """Return the exact 49 pre-planned Round 2 AUC-1b development search specifications."""
    specs: list[Auc1bVariantSpec] = []
    long_t = (10, 20, 30)
    core_t = AUC1B_TENORS

    # Block 1 (18 variants): 6 auction-set / contract mappings x 3 post-leg exits (ex-minutes)
    b1_maps = (
        ("long_ub", long_t, "ub"),
        ("long_closest", long_t, "closest"),
        ("long_zb_ub", long_t, "zb_ub"),
        ("core3_ub", core_t, "ub"),
        ("core3_hybrid", core_t, "hybrid_zf_ub"),
        ("core3_closest", core_t, "closest"),
    )
    b1_clocks = (
        ("b180_5_185", 180, 5, 185),
        ("b180_5_120", 180, 5, 120),
        ("b180_5_55", 180, 5, 55),
    )
    for m_lbl, tens, m_code in b1_maps:
        for c_lbl, pw, ps, pe in b1_clocks:
            specs.append(
                Auc1bVariantSpec(
                    f"{m_lbl}_{c_lbl}", "block1_contract_exit", tens, m_code, "both", pw, ps, pe
                )
            )

    # Block 2 (12 variants): fast post-auction rebound & asymmetric clocks (ex-minutes)
    for c_lbl, pw, ps, pe in (
        ("b180_2_32", 180, 2, 32),
        ("b180_2_55", 180, 2, 55),
        ("b180_2_120", 180, 2, 120),
        ("b120_2_55", 120, 2, 55),
        ("b120_5_55", 120, 5, 55),
        ("b180_5_35", 180, 5, 35),
    ):
        specs.append(
            Auc1bVariantSpec(
                f"long_ub_{c_lbl}", "block2_fast_clocks", long_t, "ub", "both", pw, ps, pe
            )
        )
    for c_lbl, pw, ps, pe in (
        ("b180_2_32", 180, 2, 32),
        ("b180_2_55", 180, 2, 55),
        ("b180_2_120", 180, 2, 120),
        ("b120_2_55", 120, 2, 55),
    ):
        specs.append(
            Auc1bVariantSpec(
                f"core3_ub_{c_lbl}", "block2_fast_clocks", core_t, "ub", "both", pw, ps, pe
            )
        )
    for c_lbl, pw, ps, pe in (("b180_2_55", 180, 2, 55), ("b180_2_120", 180, 2, 120)):
        specs.append(
            Auc1bVariantSpec(
                f"core3_hybrid_{c_lbl}",
                "block2_fast_clocks",
                core_t,
                "hybrid_zf_ub",
                "both",
                pw,
                ps,
                pe,
            )
        )

    # Block 3 (10 variants): single-leg pre-only and post-only (half spread cost, ex-minutes)
    b3_defs: tuple[tuple[str, tuple[int, ...], str, str, int, int | None, int | None], ...] = (
        ("long_ub_pre180", long_t, "ub", "pre_only", 180, None, None),
        ("long_ub_pre120", long_t, "ub", "pre_only", 120, None, None),
        ("long_closest_pre180", long_t, "closest", "pre_only", 180, None, None),
        ("core3_ub_pre180", core_t, "ub", "pre_only", 180, None, None),
        ("core3_hybrid_pre180", core_t, "hybrid_zf_ub", "pre_only", 180, None, None),
        ("long_ub_post_2_32", long_t, "ub", "post_only", 180, 2, 32),
        ("long_ub_post_2_55", long_t, "ub", "post_only", 180, 2, 55),
        ("long_ub_post_5_55", long_t, "ub", "post_only", 180, 5, 55),
        ("long_ub_post_5_120", long_t, "ub", "post_only", 180, 5, 120),
        ("core3_ub_post_2_55", core_t, "ub", "post_only", 180, 2, 55),
    )
    for vid, tens, m_code, leg, pw, ps, pe in b3_defs:
        specs.append(Auc1bVariantSpec(vid, "block3_single_leg", tens, m_code, leg, pw, ps, pe))

    # Block 4 (8 variants): reopenings, causal inv-vol sizing, 50/50 ZB+UB basket (ex-minutes)
    specs.extend(
        [
            Auc1bVariantSpec(
                "long_ub_reop_b180_5_120",
                "block4_structure_sizing",
                long_t,
                "ub",
                "both",
                180,
                5,
                120,
                reopening_only=True,
            ),
            Auc1bVariantSpec(
                "long_ub_reop_b180_2_55",
                "block4_structure_sizing",
                long_t,
                "ub",
                "both",
                180,
                2,
                55,
                reopening_only=True,
            ),
            Auc1bVariantSpec(
                "long_ub_reop_b180_5_185",
                "block4_structure_sizing",
                long_t,
                "ub",
                "both",
                180,
                5,
                185,
                reopening_only=True,
            ),
            Auc1bVariantSpec(
                "long_ub_b180_5_120_invvol",
                "block4_structure_sizing",
                long_t,
                "ub",
                "both",
                180,
                5,
                120,
                inv_vol_sizing=True,
            ),
            Auc1bVariantSpec(
                "long_ub_b180_2_55_invvol",
                "block4_structure_sizing",
                long_t,
                "ub",
                "both",
                180,
                2,
                55,
                inv_vol_sizing=True,
            ),
            Auc1bVariantSpec(
                "core3_ub_b180_2_55_invvol",
                "block4_structure_sizing",
                core_t,
                "ub",
                "both",
                180,
                2,
                55,
                inv_vol_sizing=True,
            ),
            Auc1bVariantSpec(
                "long_50zb50ub_b180_5_120",
                "block4_structure_sizing",
                long_t,
                "basket_50zb_50ub",
                "both",
                180,
                5,
                120,
            ),
            Auc1bVariantSpec(
                "long_50zb50ub_b180_2_55",
                "block4_structure_sizing",
                long_t,
                "basket_50zb_50ub",
                "both",
                180,
                2,
                55,
            ),
        ]
    )

    # Variant 49: pre-14:00 exit (13:55 ET) retains FOMC minutes days (zero release overlap)
    specs.append(
        Auc1bVariantSpec(
            AUC1B_SELECTED_VARIANT_ID,
            "block5_pre1400_calendar",
            core_t,
            "ub",
            "both",
            AUC1B_PRE_WINDOW_MIN,
            AUC1B_POST_START_MIN,
            AUC1B_POST_EXIT_MIN,
            exclude_fomc_minutes=False,
        )
    )
    return specs


def _eval_auc1b_single_row(
    vspec: Auc1bVariantSpec,
    d: dt.date,
    tenor: int,
    *,
    bar_cache: BarCache,
    inputs: StudyInputs,
    vol_map: dict[dt.date, float],
) -> tuple[float, float, float] | None:
    """Evaluate ``(gross_bp, cost_bp, net_bp)`` for one auction under ``vspec``."""
    g_col, c_col, n_col = (
        ("pre_leg_bp", "cost_pre_bp", "net_pre_bp")
        if vspec.leg == "pre_only"
        else ("post_leg_bp", "cost_post_bp", "net_post_bp")
        if vspec.leg == "post_only"
        else ("gross_bp", "cost_bp", "net_bp")
    )
    post_s = vspec.post_start_min if vspec.post_start_min is not None else PRIMARY_POST_START_MIN
    post_e = (
        vspec.post_exit_min
        if vspec.post_exit_min is not None
        else PRIMARY_POST_START_MIN + PRIMARY_WINDOW_MIN
    )
    g_tot = 0.0
    c_tot = 0.0
    n_tot = 0.0
    for root, wt in _auc1b_roots_for_mapping(vspec.mapping, tenor, d):
        day_bars = bar_cache.get(root, {}).get(d)
        tick = inputs.tick_lookup.get((root, d))
        if day_bars is None or tick is None:
            return None
        res = evaluate_event_trade(
            *day_bars,
            root,
            tick,
            window_min=vspec.pre_window_min,
            post_start_min=post_s,
            post_fixed_exit_min=post_e,
        )
        if res is None:
            return None
        g_tot += wt * res[g_col]
        c_tot += wt * res[c_col]
        n_tot += wt * res[n_col]

    mult = 1.0
    if vspec.inv_vol_sizing:
        vol_d = vol_map.get(d, math.nan)
        if not math.isfinite(vol_d) or vol_d <= 0.0:
            return None
        lo_c, hi_c = AUC1B_INVVOL_CLIP
        mult = min(max(AUC1B_INVVOL_TARGET_BP / vol_d, lo_c), hi_c)
    return (mult * g_tot, mult * c_tot, mult * n_tot)


def _evaluate_one_auc1b_variant_dev(
    vspec: Auc1bVariantSpec,
    dev_elig: pd.DataFrame,
    bar_cache: BarCache,
    inputs: StudyInputs,
    vol_map: dict[dt.date, float],
) -> tuple[dict[str, Any], npt.NDArray[np.float64]]:
    """Evaluate a single AUC-1b candidate strictly on the development window."""
    sub = dev_elig.loc[dev_elig["auctioned_tenor_years"].isin(vspec.tenors)].copy()
    if vspec.exclude_fomc_minutes:
        sub = sub.loc[~sub["auction_date"].isin(inputs.fomc_minutes_dates)]
    if vspec.reopening_only:
        sub = sub.loc[sub["reopening"]]
    sub = sub.sort_values(["close_utc", "auctioned_tenor_years"], ignore_index=True)

    g_vals: list[float] = []
    c_vals: list[float] = []
    n_vals: list[float] = []
    for _, row in sub.iterrows():
        out_row = _eval_auc1b_single_row(
            vspec,
            row["auction_date"],
            int(row["auctioned_tenor_years"]),
            bar_cache=bar_cache,
            inputs=inputs,
            vol_map=vol_map,
        )
        if out_row is not None:
            g_vals.append(out_row[0])
            c_vals.append(out_row[1])
            n_vals.append(out_row[2])

    g_arr = np.asarray(g_vals, dtype=np.float64)
    c_arr = np.asarray(c_vals, dtype=np.float64)
    n_arr = np.asarray(n_vals, dtype=np.float64)
    n_obs = len(n_arr)
    gt, _ = newey_west_mean_t(g_arr)
    nt, lag = newey_west_mean_t(n_arr)
    sd_n = float(np.std(n_arr, ddof=1)) if n_obs > 1 else math.nan
    sr_obs = float(np.mean(n_arr)) / sd_n if (n_obs > 1 and sd_n > 0.0) else math.nan
    yrs = span_years(*inputs.windows["development"])
    sr_ann = sr_obs * math.sqrt(n_obs / yrs) if math.isfinite(sr_obs) else math.nan
    p_one = float(stats.t.sf(nt, df=n_obs - 1)) if (n_obs > 2 and math.isfinite(nt)) else 1.0

    rec: dict[str, Any] = {
        "variant_id": vspec.variant_id,
        "block": vspec.block,
        "tenors": list(vspec.tenors),
        "mapping": vspec.mapping,
        "leg": vspec.leg,
        "pre_window_min": vspec.pre_window_min,
        "post_start_min": vspec.post_start_min,
        "post_exit_min": vspec.post_exit_min,
        "reopening_only": vspec.reopening_only,
        "sizing": "causal_inv_vol_20d" if vspec.inv_vol_sizing else "equal_dv01",
        "exclude_fomc_minutes": vspec.exclude_fomc_minutes,
        "n_auctions": int(n_obs),
        "nw_lag": int(lag),
        "mean_gross_bp": _clean_float(float(np.mean(g_arr))) if n_obs else None,
        "gross_nw_t": _clean_float(gt),
        "mean_cost_bp": _clean_float(float(np.mean(c_arr))) if n_obs else None,
        "mean_net_bp": _clean_float(float(np.mean(n_arr))) if n_obs else None,
        "nw_t": _clean_float(nt),
        "sharpe_ann": _clean_float(sr_ann),
        "sr_per_auction": _clean_float(sr_obs),
        "hit_rate": _clean_float(float(np.mean(n_arr > 0.0))) if n_obs else None,
        "p_one_sided": _clean_float(p_one),
    }
    return rec, n_arr


def build_locked_auc1b_panel(
    eligible_df: pd.DataFrame,
    bar_cache: BarCache,
    inputs: StudyInputs,
    *,
    tick_mult: float = BASE_TICK_MULT,
) -> pd.DataFrame:
    """Build trade panel for locked AUC-1b ({5,10,20,30} -> UB, 10:00-12:59 & 13:05-13:55)."""
    sub = eligible_df.loc[eligible_df["auctioned_tenor_years"].isin(AUC1B_TENORS)].copy()
    sub = sub.sort_values(["close_utc", "auctioned_tenor_years"], ignore_index=True)
    sub["auc1b_root"] = AUC1B_ROOT
    panel, _ = build_trade_panel(
        sub,
        bar_cache,
        inputs.tick_lookup,
        root_col="auc1b_root",
        window_min=AUC1B_PRE_WINDOW_MIN,
        post_start_min=AUC1B_POST_START_MIN,
        post_fixed_exit_min=AUC1B_POST_EXIT_MIN,
        tick_mult=tick_mult,
    )
    return panel


def _summarize_auc1b_placebo_window(
    panel_w: pd.DataFrame,
    ctrl_panel_w: pd.DataFrame,
    inputs: StudyInputs,
    yrs: float,
) -> dict[str, Any]:
    """Compute matched control-day placebo and auction-minus-control diff for AUC-1b."""
    matched_cols = ["pre_leg_bp", "post_leg_bp", "gross_bp", "cost_bp", "net_bp"]
    cavg = ctrl_panel_w.groupby("auction_id")[matched_cols].mean()
    paired = panel_w[["auction_id", "auction_date", "close_utc", "tenor_years", *matched_cols]]
    paired = paired.merge(cavg, on="auction_id", how="inner", suffixes=("_auc", "_ctl"))
    paired = paired.sort_values(["close_utc", "tenor_years"], ignore_index=True)

    def _pack(df_p: pd.DataFrame) -> dict[str, Any]:
        ctl_df = pd.DataFrame(
            {
                "pre_leg_bp": df_p["pre_leg_bp_ctl"],
                "post_leg_bp": df_p["post_leg_bp_ctl"],
                "gross_bp": df_p["gross_bp_ctl"],
                "cost_bp": df_p["cost_bp_ctl"],
                "net_bp": df_p["net_bp_ctl"],
            }
        )
        dg = (df_p["gross_bp_auc"] - df_p["gross_bp_ctl"]).to_numpy(dtype=np.float64)
        dn = (df_p["net_bp_auc"] - df_p["net_bp_ctl"]).to_numpy(dtype=np.float64)
        dg_t, dg_lag = newey_west_mean_t(dg)
        dn_t, _ = newey_west_mean_t(dn)
        return {
            "control_matched": summarize_trades(ctl_df, yrs),
            "auction_minus_control": {
                "n_auctions": len(df_p),
                "nw_lag": int(dg_lag),
                "mean_gross_diff_bp": _clean_float(float(np.mean(dg))),
                "gross_diff_nw_t": _clean_float(dg_t),
                "mean_net_diff_bp": _clean_float(float(np.mean(dn))),
                "net_diff_nw_t": _clean_float(dn_t),
            },
        }

    out = _pack(paired)
    out["ex_fomc_minutes"] = _pack(
        paired.loc[~paired["auction_date"].isin(inputs.fomc_minutes_dates)]
    )
    return out


def _summarize_auc1b_window(
    panel_all: pd.DataFrame,
    panel_stress: pd.DataFrame,
    ctrl_panel: pd.DataFrame,
    inputs: StudyInputs,
    window: str,
) -> dict[str, Any]:
    """Compute required headline keys and full diagnostics for locked AUC-1b on one window."""
    lo, hi = inputs.windows[window]
    yrs = span_years(lo, hi)
    p_w = panel_all.loc[panel_all["window"] == window].copy()
    p_s = panel_stress.loc[panel_stress["window"] == window].copy()
    c_w = ctrl_panel.loc[ctrl_panel["window"] == window].copy()

    out = summarize_trades(p_w, yrs, include_pbps_usd=True)
    p_exm = p_w.loc[~p_w["auction_date"].isin(inputs.fomc_minutes_dates)]
    out["ex_fomc_minutes"] = summarize_trades(p_exm, yrs, include_pbps_usd=True)
    out["cost_stress_1_5_ticks"] = summarize_trades(p_s, yrs, include_pbps_usd=True)
    out["placebo"] = _summarize_auc1b_placebo_window(p_w, c_w, inputs, yrs)

    by_tenor: dict[str, Any] = {}
    for tenor in AUC1B_TENORS:
        sub_t = p_w.loc[p_w["auctioned_tenor_years"] == tenor]
        if sub_t.empty:
            continue
        t_yrs = _effective_span_years(window, tenor, AUC1B_ROOT, inputs.windows)
        t_rec = summarize_trades(sub_t, t_yrs, include_pbps_usd=True)
        t_rec["ex_fomc_minutes"] = summarize_trades(
            sub_t.loc[~sub_t["auction_date"].isin(inputs.fomc_minutes_dates)],
            t_yrs,
            include_pbps_usd=True,
        )
        by_tenor[f"{tenor}y_UB"] = t_rec
    out["by_tenor"] = by_tenor

    sp_defs = (
        (
            ("2010_2014", dt.date(2010, 6, 7), dt.date(2014, 12, 31)),
            ("2015_2018", dt.date(2015, 1, 1), dt.date(2018, 12, 31)),
        )
        if window == "development"
        else (
            ("2019_2021", dt.date(2019, 1, 1), dt.date(2021, 12, 31)),
            ("2022_2024", dt.date(2022, 1, 1), dt.date(2024, 7, 31)),
        )
    )
    out["subperiods"] = {
        lbl: summarize_trades(
            p_w.loc[(p_w["auction_date"] >= s_lo) & (p_w["auction_date"] <= s_hi)],
            span_years(s_lo, s_hi),
        )
        for lbl, s_lo, s_hi in sp_defs
    }
    out["new_issue_vs_reopening"] = {
        "new_issue": summarize_trades(p_w.loc[~p_w["reopening"]], yrs),
        "reopening": summarize_trades(p_w.loc[p_w["reopening"]], yrs),
    }

    p_yr = p_w.copy()
    p_yr["year"] = p_yr["auction_date"].map(lambda d: d.year)
    out["by_year"] = {
        str(yr): summarize_trades(
            p_yr.loc[p_yr["year"] == yr],
            span_years(max(lo, dt.date(yr, 1, 1)), min(hi, dt.date(yr, 12, 31))),
        )
        for yr in range(lo.year, hi.year + 1)
    }
    if window == "validation":
        out["already_seen_in_round1"] = True
        out["validation_caveat"] = (
            "Validation (2019-01-01..2024-07-31) was already inspected in Round 1 and is not "
            "clean out-of-sample evidence; only the untouched 2024-08-01..2026-11-20 holdout "
            "provides an out-of-sample test."
        )
    return out


def _auc1b_spec_and_kill_metadata() -> tuple[dict[str, Any], list[dict[str, str]], dict[str, Any]]:
    """Return machine-readable spec, falsifiable kill list, and post-2024 survival thesis."""
    spec_dict: dict[str, Any] = {
        "name": "AUC-1b",
        "code": "core_duration_ub_fast_rebound",
        "events": (
            "Nominal fixed-coupon Treasury note and bond auctions (kind == 'nominal') with "
            "close_et == '13:00' and parsed auctioned maturity (security_term) in {5, 10, 20, 30} "
            "years (20y enters automatically from May 2020; excludes 2y/3y and 7y)."
        ),
        "contract": (
            "Front-contract CME Ultra U.S. Treasury Bond (UB) for all included auctions, "
            "one contract per session (rolls never crossed)."
        ),
        "legs_and_clocks_ny": {
            "pre_leg": "short 1 DV01 unit; entry A = first trade >= 10:00:00 (T_c - 180m), "
            "exit B = last trade < 12:59:00 (T_c - 1m)",
            "post_leg": "long 1 DV01 unit; entry C = first trade >= 13:05:00 (T_c + 5m), "
            "exit D = last trade < 13:55:00 (T_c + 55m, 5 min prior to 14:00 FOMC minutes)",
        },
        "sizing": (
            "Fixed equal DV01 (1.0 unit per eligible auction; face USD 100,000; fixed D_UB = 18.5; "
            "zero estimated parameters; t-stats, Sharpe, and gross/cost are invariant to D_UB)."
        ),
        "costs": (
            "1.0 contract tick on that date (instruments.min_price_increment = 1/32 pt = USD 31.25 "
            "for UB) + USD 2.50 fee per contract per leg (USD 33.75/leg, USD 67.50 round-trip), "
            "converted at each leg's entry price and divided by D_UB = 18.5. Stress: 1.5 ticks."
        ),
        "exclusions": [
            "close_et != '13:00'",
            "small-value contingency test auctions (offering_amt < USD 1,000,000,000)",
            "FOMC statement days (scheduled and unscheduled)",
            "early-close / truncated sessions (no front-contract ZN trade after 14:00 ET)",
            "Databento degraded days and quality.csv exclude/separate dates for UB",
            "missing trade in either leg window",
            "FOMC minutes days are retained in baseline because exit 13:55 ET precedes the "
            "14:00 ET release; ex-FOMC-minutes is reported on every headline table",
        ],
    }

    kill_list: list[dict[str, str]] = [
        {
            "id": "H-K1",
            "metric": "Holdout mean_net_bp (2024-08-01..2026-11-20)",
            "rule": "mean_net_bp <= 0 -> REJECT immediately as standalone trade",
        },
        {
            "id": "H-K2",
            "metric": "Holdout net economic hurdle",
            "rule": "mean_net_bp < +0.15 bp OR nw_t < 1.0 -> DOWNGRADE to watch (conditioner only)",
        },
        {
            "id": "H-K3",
            "metric": "Holdout ex-FOMC-minutes net",
            "rule": "ex_fomc_minutes mean_net_bp <= 0 -> REJECT",
        },
        {
            "id": "H-K4",
            "metric": "Holdout matched control-day placebo",
            "rule": "control mean_gross_bp >= 50% of auction mean_gross_bp with control t >= 2.0, "
            "OR paired auction-minus-control gross diff <= 0 -> REJECT",
        },
        {
            "id": "H-K5",
            "metric": "Holdout pre-leg core mechanism",
            "rule": "mean_pre_leg_bp <= 0 -> REJECT (pre-auction concession thesis broken)",
        },
        {
            "id": "H-K6",
            "metric": "Holdout 1.5-tick stress / realized BBO spread (quotes from 2025-11-28+)",
            "rule": "1.5-tick stress mean_net_bp <= 0 OR realized BBO net <= 0 -> REJECT as "
            "crossing-the-spread trade (retain only as passive/conditioner signal)",
        },
        {
            "id": "H-K7",
            "metric": "20y tenor monitoring flag (diagnostic only, no retroactive holdout edit)",
            "rule": "If 20y -> UB holdout gross <= 0 while {5,10,30} stay positive, flag 20y for "
            "removal in any future v3 specification",
        },
    ]

    survival: dict[str, Any] = {
        "structural_reasons_to_survive": [
            "Record post-2024 Treasury nominal coupon issuance ($70B 5y, $42B 10y, $16B 20y, "
            "$25B 30y) against SLR-constrained primary dealer balance sheets keeps pre-auction "
            "duration hedging demand structurally elevated.",
            "UB's tick-cost advantage (~0.23 bp round-trip vs 0.39 bp in v1) comes from permanent "
            "CME contract geometry (1/32 tick on ~18.5 duration vs 1/64 on ZN 6.3 and 1/128 on "
            "ZF 4.1), not from an estimated parameter.",
            "Closing the post-leg at 13:55 ET (50-minute post-result hold) aligns with modern "
            "electronic dealer short-covering speed, eliminates 2+ hours of late-afternoon macro "
            "noise (and late-day dislocations like 2020-03-12), and avoids 14:00 ET FOMC minutes.",
            "Zero estimated parameters, zero rolling thresholds, and zero secular-drift "
            "conditioners (unlike H-C1 dealer share).",
        ],
        "honest_post_2024_risks": [
            "High-yield price-level cost inflation: at 4.5%-5.0% 30y yields (UB ~115-125 vs ~180 "
            "in 2015-2021), a fixed 1/32 tick rises to ~0.28-0.31 bp round-trip (already seen in "
            "2022-2024 cost rising from 0.187 to 0.265 bp), narrowing the net margin.",
            "Crowding and publication decay: FRBNY SR 1188 (2026) and desk awareness may compress "
            "gross pressure further (2024 Jan-Jul YTD was -0.37 bp net over 28 auctions).",
            "Realized UB top-of-book liquidity at 13:05 ET: UB depth is thinner than ZN/ZB and "
            "actual crossing spreads right after tailed auctions may exceed 1.0 tick (must be "
            "verified against post-2025-11-28 BBO quotes in holdout).",
            "20-year auction drag: 20y -> UB was -0.135 bp net (n=51) in validation and remains "
            "included by our locked rule rather than dropped post-hoc.",
        ],
    }
    return spec_dict, kill_list, survival


def run_round2_auc1b_proposal(
    eligible_df: pd.DataFrame,
    bar_cache: BarCache,
    inputs: StudyInputs,
    part_a_all_srs: list[float],
) -> tuple[dict[str, Any], pd.DataFrame, pd.DataFrame]:
    """Run the 49-variant dev-only AUC-1b search and evaluate the single locked proposal."""
    dev_elig = eligible_df.loc[eligible_df["window"] == "development"].copy()
    vol_map = compute_causal_ub_trail20_vol()
    variant_specs = build_auc1b_variant_specs()

    variants_out: list[dict[str, Any]] = []
    returns_by_vid: dict[str, npt.NDArray[np.float64]] = {}
    for vspec in variant_specs:
        rec, ret_arr = _evaluate_one_auc1b_variant_dev(vspec, dev_elig, bar_cache, inputs, vol_map)
        variants_out.append(rec)
        returns_by_vid[vspec.variant_id] = ret_arr

    p_ones = [float(v["p_one_sided"]) for v in variants_out]
    holm_49 = holm_bonferroni(p_ones)
    for rec, hp in zip(variants_out, holm_49, strict=True):
        rec["holm_p_49"] = _clean_float(hp)

    srs_49 = [float(v["sr_per_auction"]) for v in variants_out if v["sr_per_auction"] is not None]
    sel_ret = returns_by_vid[AUC1B_SELECTED_VARIANT_ID]
    dsr_49 = deflated_sharpe_ratio(sel_ret, srs_49, len(variants_out))
    combined_srs = part_a_all_srs + srs_49
    dsr_277 = deflated_sharpe_ratio(sel_ret, combined_srs, len(part_a_all_srs) + len(variants_out))

    auc1b_panel = build_locked_auc1b_panel(eligible_df, bar_cache, inputs, tick_mult=BASE_TICK_MULT)
    auc1b_stress = build_locked_auc1b_panel(
        eligible_df, bar_cache, inputs, tick_mult=STRESS_TICK_MULT
    )
    auc1b_ctrl_sched = match_control_days(auc1b_panel, inputs, root_col="auc1b_root")
    auc1b_ctrl_panel, _ = build_trade_panel(
        auc1b_ctrl_sched,
        bar_cache,
        inputs.tick_lookup,
        date_col="control_date",
        root_col="root",
        window_min=AUC1B_PRE_WINDOW_MIN,
        post_start_min=AUC1B_POST_START_MIN,
        post_fixed_exit_min=AUC1B_POST_EXIT_MIN,
    )

    dev_sum = _summarize_auc1b_window(
        auc1b_panel, auc1b_stress, auc1b_ctrl_panel, inputs, "development"
    )
    val_sum = _summarize_auc1b_window(
        auc1b_panel, auc1b_stress, auc1b_ctrl_panel, inputs, "validation"
    )
    spec_dict, kill_list, survival = _auc1b_spec_and_kill_metadata()

    dev_t = dev_sum["nw_t"]
    val_net = val_sum["mean_net_bp"]
    gate_pass = (dev_t is not None and dev_t >= 2.5) and (val_net is not None and val_net > 0.0)

    proposal: dict[str, Any] = {
        "name": "AUC-1b (core_duration_ub_fast_rebound)",
        "selected_variant_id": AUC1B_SELECTED_VARIANT_ID,
        "spec": spec_dict,
        "n_variants_searched": len(variants_out),
        "variants_searched": variants_out,
        "development": dev_sum,
        "validation": val_sum,
        "multiple_testing": {
            "n_variants_searched_round2": len(variants_out),
            "n_trials_combined_r1_plus_r2": len(part_a_all_srs) + len(variants_out),
            "selected_holm_p_49": next(
                v["holm_p_49"] for v in variants_out if v["variant_id"] == AUC1B_SELECTED_VARIANT_ID
            ),
            "dsr_within_49_variants": dsr_49,
            "dsr_combined_277_trials": dsr_277,
        },
        "holdout_gate_check": {
            "rule": "dev net NW t >= 2.5 and validation net > 0",
            "dev_nw_t": dev_t,
            "val_mean_net_bp": val_net,
            "dev_ex_fomc_minutes_nw_t": dev_sum["ex_fomc_minutes"]["nw_t"],
            "val_ex_fomc_minutes_mean_net_bp": val_sum["ex_fomc_minutes"]["mean_net_bp"],
            "passes_gate": bool(gate_pass),
        },
        "kill_list": kill_list,
        "why_it_should_survive_after_2024": survival,
    }
    return proposal, auc1b_panel, auc1b_ctrl_panel


def plot_auc1b_proposal_figure(
    primary_panel: pd.DataFrame,
    auc1b_panel: pd.DataFrame,
    auc1b_paths: dict[str, dict[str, Any]],
    fomc_minutes_dates: frozenset[dt.date],
    out_path: Path,
) -> None:
    """Plot AUC-1b vs AUC-1 v1 cumulative net P&L and AUC-1b intraday UB yield paths."""
    fig, axes = plt.subplots(2, 2, figsize=(13.4, 8.8))
    win_titles = {
        "development": "Development (2010-06 to 2018-12)",
        "validation": "Validation (2019-01 to 2024-07; seen in R1 — not clean OOS)",
    }

    for col_i, win in enumerate(("development", "validation")):
        ax_top = axes[0, col_i]
        v1_sub = primary_panel.loc[primary_panel["window"] == win].sort_values("close_utc")
        b_sub = auc1b_panel.loc[auc1b_panel["window"] == win].sort_values("close_utc")
        b_exm = b_sub.loc[~b_sub["auction_date"].isin(fomc_minutes_dates)]

        ax_top.axhline(0.0, color="#666666", lw=0.8, ls=":")
        ax_top.plot(
            pd.to_datetime(b_sub["auction_date"]),
            np.cumsum(b_sub["net_bp"].to_numpy(dtype=np.float64)),
            color="#1b7837",
            lw=2.2,
            label=f"AUC-1b net (n={len(b_sub)})",
        )
        ax_top.plot(
            pd.to_datetime(b_exm["auction_date"]),
            np.cumsum(b_exm["net_bp"].to_numpy(dtype=np.float64)),
            color="#5aae61",
            lw=1.5,
            ls="--",
            label=f"AUC-1b net ex-minutes (n={len(b_exm)})",
        )
        ax_top.plot(
            pd.to_datetime(v1_sub["auction_date"]),
            np.cumsum(v1_sub["net_bp"].to_numpy(dtype=np.float64)),
            color="#c0392b",
            lw=1.6,
            alpha=0.85,
            label=f"AUC-1 v1 net (n={len(v1_sub)})",
        )
        ax_top.set_title(win_titles[win], fontsize=10.5, fontweight="bold")
        ax_top.set_ylabel("Cumulative net P&L (yield-equiv bp)")
        ax_top.xaxis.set_major_locator(mdates.YearLocator(base=2 if win == "development" else 1))
        ax_top.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
        ax_top.grid(True, alpha=0.25)
        ax_top.legend(loc="upper left", fontsize=8.3, frameon=True, framealpha=0.92)

        ax_bot = axes[1, col_i]
        d = auc1b_paths[win]
        mins = np.asarray(d["minutes"], dtype=np.float64)
        a_m = np.asarray(d["auction_mean_bp"], dtype=np.float64)
        a_se = np.asarray(d["auction_se_bp"], dtype=np.float64)
        c_m = np.asarray(d["control_mean_bp"], dtype=np.float64)
        c_se = np.asarray(d["control_se_bp"], dtype=np.float64)

        ax_bot.axvspan(-180.0, -1.0, color="#d6eaf8", alpha=0.35, label="Short UB (-180 to -1m)")
        ax_bot.axvspan(5.0, 55.0, color="#d4efdf", alpha=0.45, label="Long UB (+5 to +55m)")
        ax_bot.axhline(0.0, color="#666666", lw=0.8, ls=":")
        ax_bot.axvline(0.0, color="#222222", lw=1.1, ls="-")
        ax_bot.axvline(60.0, color="#8e44ad", lw=1.0, ls=":", label="14:00 FOMC min (+60m)")
        ax_bot.plot(
            mins, a_m, color="#1f4e79", lw=2.0, label=f"AUC-1b UB path (n={d['n_auctions']})"
        )
        ax_bot.fill_between(mins, a_m - 1.96 * a_se, a_m + 1.96 * a_se, color="#1f4e79", alpha=0.14)
        ax_bot.plot(mins, c_m, color="#7f8c8d", lw=1.5, ls="-.", label="UB matched control")
        ax_bot.fill_between(mins, c_m - 1.96 * c_se, c_m + 1.96 * c_se, color="#7f8c8d", alpha=0.12)
        ax_bot.set_xlim(-180, 185)
        ax_bot.set_ylim(-0.55, 1.05)
        ax_bot.set_xlabel("Minutes relative to 13:00 ET competitive close")
        ax_bot.set_ylabel("UB cumulative yield-equiv move (bp)")
        ax_bot.grid(True, alpha=0.25)
        ax_bot.legend(loc="upper left", fontsize=7.8, ncol=2, frameon=True, framealpha=0.92)

    fig.suptitle(
        "AUC-1b Proposal ({5, 10, 20, 30}y -> UB; 10:00-12:59 Short, 13:05-13:55 Long)",
        fontsize=12.0,
        fontweight="bold",
        y=0.985,
    )
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.96))
    fig.savefig(out_path, dpi=160)
    plt.close(fig)


def finalize_multiple_testing(
    sec_cells: list[dict[str, Any]],
    sec_returns: dict[str, npt.NDArray[np.float64]],
    cond_entries: list[dict[str, Any]],
    cond_returns: dict[str, npt.NDArray[np.float64]],
) -> dict[str, Any]:
    """Apply Holm-Bonferroni across the combined family and compute DSR of the best cell."""
    p_one_all = [float(c["p_one_sided"]) for c in sec_cells] + [
        float(e["p_one_sided"]) for e in cond_entries
    ]
    p_two_all = [float(c["p_two_sided"]) for c in sec_cells] + [
        float(e["p_two_sided"]) for e in cond_entries
    ]
    gp_one_sec = [float(c["gross_p_one_sided"]) for c in sec_cells]

    holm_one = holm_bonferroni(p_one_all)
    holm_two = holm_bonferroni(p_two_all)
    holm_gross_sec = holm_bonferroni(gp_one_sec)

    n_sec = len(sec_cells)
    for i, cell in enumerate(sec_cells):
        cell["holm_p"] = _clean_float(holm_one[i])
        cell["holm_p_two_sided"] = _clean_float(holm_two[i])
        cell["gross_holm_p"] = _clean_float(holm_gross_sec[i])

    for j, entry in enumerate(cond_entries):
        entry["holm_p"] = _clean_float(holm_one[n_sec + j])
        entry["holm_p_two_sided"] = _clean_float(holm_two[n_sec + j])

    all_srs = [float(c["sr_per_auction"]) for c in sec_cells if c["sr_per_auction"] is not None] + [
        float(e["sr_per_auction"]) for e in cond_entries if e["sr_per_auction"] is not None
    ]
    n_family_unique = len(sec_cells) + len(cond_entries)
    n_family_cartesian = 288 + len(cond_entries)

    best_by_sr = max(
        sec_cells,
        key=lambda c: c["sr_per_auction"] if c["sr_per_auction"] is not None else -1e9,
    )
    best_by_t = max(
        sec_cells,
        key=lambda c: c["nw_t"] if c["nw_t"] is not None else -1e9,
    )
    dsr_unique = deflated_sharpe_ratio(sec_returns[best_by_sr["cell_id"]], all_srs, n_family_unique)
    dsr_cartesian = deflated_sharpe_ratio(
        sec_returns[best_by_sr["cell_id"]], all_srs, n_family_cartesian
    )

    # Sensitivity: DSR excluding ZT (whose high tick cost inflates cross-sectional Var(SR))
    no_zt_cells = [c for c in sec_cells if c["root"] != "ZT"]
    no_zt_srs = [float(c["sr_per_auction"]) for c in no_zt_cells if c["sr_per_auction"] is not None]
    best_no_zt = max(
        no_zt_cells,
        key=lambda c: c["sr_per_auction"] if c["sr_per_auction"] is not None else -1e9,
    )
    dsr_no_zt = deflated_sharpe_ratio(
        sec_returns[best_no_zt["cell_id"]], no_zt_srs, len(no_zt_cells)
    )

    best_overall_id = str(best_by_sr["cell_id"])
    best_overall_sr = float(best_by_sr["sr_per_auction"] or -1e9)
    best_overall_ret = sec_returns[best_overall_id]
    for e in cond_entries:
        sr_e = float(e["sr_per_auction"] if e["sr_per_auction"] is not None else -1e9)
        if sr_e > best_overall_sr:
            best_overall_sr = sr_e
            best_overall_id = str(e["id"])
            best_overall_ret = cond_returns[best_overall_id]
    dsr_overall = deflated_sharpe_ratio(best_overall_ret, all_srs, n_family_unique)

    n_holm_net_05 = sum(1 for p in holm_one if p < 0.05)
    n_holm_net_two_05 = sum(1 for p in holm_two if p < 0.05)
    n_holm_net_pos_two_05 = sum(
        1
        for i, p in enumerate(holm_two)
        if p < 0.05
        and (
            (i < n_sec and (sec_cells[i]["mean_net_bp"] or 0.0) > 0.0)
            or (i >= n_sec and (cond_entries[i - n_sec]["mean_net_bp"] or 0.0) > 0.0)
        )
    )
    n_holm_gross_05 = sum(1 for p in holm_gross_sec if p < 0.05)

    return {
        "n_secondary_grid_unique": n_sec,
        "n_secondary_grid_cartesian": 288,
        "n_conditioner_tests": len(cond_entries),
        "n_family_unique": n_family_unique,
        "n_family_cartesian": n_family_cartesian,
        "n_holm_net_one_sided_lt_005": int(n_holm_net_05),
        "n_holm_net_two_sided_lt_005": int(n_holm_net_two_05),
        "n_holm_net_two_sided_positive_lt_005": int(n_holm_net_pos_two_05),
        "n_holm_gross_sec_one_sided_lt_005": int(n_holm_gross_05),
        "best_secondary_by_sr": best_by_sr,
        "best_secondary_by_nw_t": best_by_t,
        "dsr_best_secondary_unique_family": dsr_unique,
        "dsr_best_secondary_cartesian_292": dsr_cartesian,
        "dsr_best_secondary_excl_zt": dsr_no_zt,
        "best_overall_family_id": best_overall_id,
        "dsr_best_overall_unique_family": dsr_overall,
        "conditioner_family_holm": cond_entries,
    }


def _extract_path_milestones(paths: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """Extract key relative-minute auction and control path levels for JSON reporting."""
    milestones: dict[str, dict[str, Any]] = {}
    for win in ("development", "validation"):
        d = paths[win]
        m_idx = {m: i for i, m in enumerate(d["minutes"])}
        milestones[win] = {
            f"t_{m:+d}m": {
                "auction_bp": _clean_float(d["auction_mean_bp"][m_idx[m]]),
                "control_bp": _clean_float(d["control_mean_bp"][m_idx[m]]),
            }
            for m in (-180, -120, -60, -30, -5, -1, 0, 2, 5, 10, 15, 30, 55, 60, 120, 185)
        }
    return milestones


def _summarize_primary_windows(
    primary_panel: pd.DataFrame,
    inputs: StudyInputs,
) -> dict[str, dict[str, Any]]:
    """Compute primary headline summaries with ex-FOMC-minutes slice per window."""
    out: dict[str, dict[str, Any]] = {}
    for win in ("development", "validation"):
        yrs = span_years(*inputs.windows[win])
        p_w = primary_panel.loc[primary_panel["window"] == win]
        rec = summarize_trades(p_w, yrs)
        rec["ex_fomc_minutes"] = summarize_trades(
            p_w.loc[~p_w["auction_date"].isin(inputs.fomc_minutes_dates)], yrs
        )
        out[win] = rec
    return out


def main() -> int:
    """Run Round 2 Part A (AUC-1 v1) and Part B (AUC-1b) and write outputs."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    inputs = load_study_inputs()
    nom_features = compute_causal_auction_features(inputs.auctions_all)
    eligible_df, excluded_list = filter_nominal_auctions(inputs, nom_features)
    data_audit = audit_extract_hygiene(inputs, nom_features, eligible_df)
    bar_cache = load_all_needed_bars(eligible_df, inputs)

    prim_elig = eligible_df.loc[eligible_df["in_primary_set"]].reset_index(drop=True)
    primary_panel, prim_missing_bars = build_trade_panel(prim_elig, bar_cache, inputs.tick_lookup)
    excluded_list.extend(
        {
            "auction_date": m["date"],
            "primary_root": m["root"],
            "in_primary_set": True,
            "reasons": [m["reason"]],
        }
        for m in prim_missing_bars
    )

    primary_hc2 = attach_hc2_concession_flag(primary_panel)
    primary_summary = _summarize_primary_windows(primary_panel, inputs)
    by_tenor = compute_by_tenor(eligible_df, bar_cache, inputs)
    by_year = compute_by_year(primary_panel, inputs)
    placebo, ctrl_panel = compute_placebo(primary_panel, bar_cache, inputs)
    sec_cells, sec_returns = run_secondary_grid_dev(eligible_df, bar_cache, inputs)
    cond_dev, cond_entries_dev, cond_returns_dev = evaluate_conditioners(
        primary_hc2, inputs, window="development"
    )
    cond_val, _, _ = evaluate_conditioners(primary_hc2, inputs, window="validation")
    mt_summary = finalize_multiple_testing(
        sec_cells, sec_returns, cond_entries_dev, cond_returns_dev
    )
    robustness = run_robustness(eligible_df, primary_panel, bar_cache, inputs)
    kill_criteria = evaluate_kill_criteria(primary_summary, placebo, robustness)

    part_a_all_srs = [
        float(c["sr_per_auction"]) for c in sec_cells if c["sr_per_auction"] is not None
    ] + [float(e["sr_per_auction"]) for e in cond_entries_dev if e["sr_per_auction"] is not None]
    round2_proposal, auc1b_panel, auc1b_ctrl_panel = run_round2_auc1b_proposal(
        eligible_df, bar_cache, inputs, part_a_all_srs
    )

    causality_report = run_causality_self_checks(
        inputs, eligible_df, primary_panel, auc1b_panel, bar_cache
    )
    LOG.info("Causality self-checks passed: %s", causality_report["all_passed"])

    paths = compute_intraday_yield_paths(primary_panel, ctrl_panel, bar_cache)
    auc1b_paths = compute_intraday_yield_paths(
        auc1b_panel, auc1b_ctrl_panel, bar_cache, root_col="auc1b_root"
    )
    plot_intraday_path_figure(paths, OUT_DIR / "fig1_intraday_yield_path.png")
    plot_cumulative_pnl_figure(primary_panel, OUT_DIR / "fig2_cumulative_pnl.png")
    plot_tenor_and_decay_figure(by_tenor, robustness, OUT_DIR / "fig3_tenor_and_decay.png")
    plot_auc1b_proposal_figure(
        primary_panel,
        auc1b_panel,
        auc1b_paths,
        inputs.fomc_minutes_dates,
        OUT_DIR / "fig4_auc1b_proposal.png",
    )

    results: dict[str, Any] = {
        "study": "AUC-1",
        "round": 2,
        "researcher": "gemini",
        "windows": {k: [v[0].isoformat(), v[1].isoformat()] for k, v in inputs.windows.items()},
        "primary": primary_summary,
        "by_tenor": by_tenor,
        "by_year": by_year,
        "placebo": placebo,
        "secondary": sec_cells,
        "conditioners": {
            "development": cond_dev,
            "validation_oos_check": cond_val,
        },
        "robustness": robustness,
        "kill_criteria": kill_criteria,
        "n_variants_evaluated": int(mt_summary["n_family_unique"]),
        "n_variants_evaluated_cartesian": int(mt_summary["n_family_cartesian"]),
        "deflated_sharpe_best": mt_summary["dsr_best_secondary_unique_family"],
        "multiple_testing": mt_summary,
        "intraday_path_milestones": _extract_path_milestones(paths),
        "data_audit": data_audit,
        "causality_self_check": causality_report,
        "excluded_auctions": excluded_list,
        "round2_proposal": round2_proposal,
    }

    out_json = OUT_DIR / "results.json"
    out_json.write_text(json.dumps(results, indent=2, sort_keys=False) + "\n", encoding="utf-8")
    LOG.info(
        "Wrote %s and 4 figures | v1 dev=%.3f (t=%.2f) val=%.3f (t=%.2f) | "
        "AUC-1b dev=%.3f (t=%.2f) val=%.3f (t=%.2f)",
        out_json.name,
        primary_summary["development"]["mean_net_bp"],
        primary_summary["development"]["nw_t"],
        primary_summary["validation"]["mean_net_bp"],
        primary_summary["validation"]["nw_t"],
        round2_proposal["development"]["mean_net_bp"],
        round2_proposal["development"]["nw_t"],
        round2_proposal["validation"]["mean_net_bp"],
        round2_proposal["validation"]["nw_t"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
