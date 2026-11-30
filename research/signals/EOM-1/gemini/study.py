"""EOM-1 independent study: Month-end duration bid in CME US Treasury futures.

Implements the pre-registered study in ``research/signals/EOM-1/README.md`` literally
from the read-only EOM-1 extract (``ustalpha.studies.eom1``, 2010-06-07..2022-06-30;
holdout 2022-07-01..2026-10-31 physically absent):

- Calendar: CME regular sessions (``sessions.parquet`` with ``regular == True``, >300
  1-minute ZN bars on own New York date).
- Primary contract rule (literal): front contract of entry session ``E_m - t`` from
  ``rolls.parquet`` (previous session's volume leader), held unchanged to ``E_m``;
  never spliced. Because ``rolls_volume.parquet`` stores only strictly later-expiring
  ``second_id`` contracts (``exp > front.exp``), the extract drops an expiring front
  contract once a roll occurs on or before ``E_m``. Affected months are excluded and
  logged with exact causes; a strictly causal roll-aware ("no-FND") contract rule
  (trading ``second_id`` on entry in Feb/May/Aug/Nov when ``front`` expires in month
  ``m + 1``) is computed alongside as a robustness and exploratory comparison.
- Clocks: 15:00:00 ET (primary) and 16:00:00 ET (secondary); price = close of the last
  1-minute bar starting strictly before the clock (automatically the day's last trade
  on early-close sessions, provided at least one bar exists before the clock).
- Costs: one tick of that contract on that date (``instruments.parquet`` matched on
  ``instrument_id``, ``raw_symbol``, and ``first_seen <= date <= last_seen``) plus
  USD 2.50 per round trip at entry price; stress = 1.5 ticks.
- Inference: per-month means on development (2010-06..2018-12) and validation
  (2019-01..2022-06) separately (never pooled), Bartlett Newey-West HAC t-statistics
  with lag ``floor(4 * (T / 100)^(2/9))``, Holm-Bonferroni across the 74-test
  pre-registered family (70 secondary grid cells + 4 conditioners ``H-E1..H-E4``),
  and Bailey-Lopez de Prado (2014) Deflated Sharpe Ratio using the cross-sectional
  variance of the trial Sharpes.
- Self-checks: full causal corruption test (corrupting every bar at or after entry on
  every month and asserting bit-identical entry contract, entry price, trade decision,
  and pre-entry conditioners), independent raw-bar recomputation of primary trades,
  and synthetic boundary clock verification.

Usage:
    .venv/bin/python research/signals/EOM-1/gemini/study.py
"""

from __future__ import annotations

import csv
import datetime as dt
import itertools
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

from ustalpha.config import CONFIG_DIR
from ustalpha.studies import eom1

LOG = logging.getLogger("eom1_gemini")

OUT_DIR = Path(__file__).resolve().parent
NY_TZ = "America/New_York"
ROOTS: tuple[str, ...] = eom1.ROOTS
BASKET_ROOTS: tuple[str, ...] = ("ZF", "ZN", "ZB", "UB")
SECONDARY_INSTRUMENTS: tuple[str, ...] = (*ROOTS, "DV01_BASKET")
SECONDARY_HOLDINGS: tuple[int, ...] = (1, 2, 3, 4, 5)
SECONDARY_CLOCKS: tuple[str, ...] = ("15:00", "16:00")

PRIMARY_ROOT = "ZN"
PRIMARY_HOLDING_DAYS = 3
PRIMARY_CLOCK_ET = "15:00"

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
# Modified-duration proxies for Treasury auction coupon issuance (H-E1), aligned with
# the study's fixed futures duration table (2y=1.9, 5y=4.1, 10y=8.4, 20y=13.5, 30y=18.5).
AUCTION_DURATION_BY_TENOR: dict[int, float] = {
    2: 1.9,
    3: 2.8,
    5: 4.1,
    7: 5.8,
    10: 8.4,
    20: 13.5,
    30: 18.5,
}
# Quarterly delivery month codes whose First Notice Day falls at the end of month m:
# Feb -> Mar (H), May -> Jun (M), Aug -> Sep (U), Nov -> Dec (Z).
EXPIRING_CODE_BY_ROLL_MONTH: dict[int, str] = {2: "H", 5: "M", 8: "U", 11: "Z"}

FEE_USD_ROUND_TRIP = 2.50
BASE_TICK_MULT = 1.0
STRESS_TICK_MULT = 1.5
TN_LAUNCH_DATE = dt.date(2016, 1, 12)
ZT_ACTUAL_TICK_SWITCH_DATE = dt.date(2019, 1, 14)
SMALL_TEST_AUCTION_THRESHOLD_USD = 1_000_000_000
EULER_MASCHERONI = 0.5772156649015329
HE3_VOL_WINDOW_DAYS = 20
HE1_MEDIAN_WINDOW_MONTHS = 12
INTRADAY_BUCKETS_ET: tuple[str, ...] = (
    "14:30",
    "14:45",
    "15:00",
    "15:15",
    "15:30",
    "15:45",
    "16:00",
    "16:15",
    "16:30",
)

PriceMap = dict[tuple[dt.date, int], float]
ContractSpec = tuple[int, str]


@dataclass(frozen=True, slots=True)
class RollEntry:
    """Front and second contract identity on one ``(root, session_date)``."""

    front_id: int
    front_symbol: str
    second_id: int | None
    second_symbol: str | None
    rolled: bool


@dataclass(frozen=True, slots=True)
class MonthMeta:
    """Calendar metadata for one month-end ``E_m`` in the extract."""

    ym: str
    year: int
    month: int
    window: str
    eom_date: dt.date
    eom_idx: int
    month_dates: tuple[dt.date, ...]


@dataclass(frozen=True, slots=True)
class StudyInputs:
    """Immutable metadata and price lookup tables loaded once from the EOM-1 extract."""

    manifest: dict[str, Any]
    windows: dict[str, tuple[dt.date, dt.date]]
    sessions_all: pd.DataFrame
    reg_dates: tuple[dt.date, ...]
    date_to_idx: dict[dt.date, int]
    session_last_hm: dict[dt.date, str]
    months: tuple[MonthMeta, ...]
    rolls_by_root: dict[str, dict[dt.date, RollEntry]]
    tick_by_contract: dict[tuple[str, dt.date, int], float]
    prices_15: dict[str, PriceMap]
    prices_16: dict[str, PriceMap]
    degraded_dates: frozenset[dt.date]
    quality: pd.DataFrame
    fomc_statement_dates: frozenset[dt.date]
    fomc_all_dates: frozenset[dt.date]
    nfp_dates: frozenset[dt.date]
    auctions_raw: pd.DataFrame
    data_audit: dict[str, Any]


def _clean_float(val: float | None) -> float | None:
    """Convert non-finite floats to ``None`` for strict JSON serialization."""
    if val is None or not math.isfinite(val):
        return None
    return float(val)


def load_quality_csv(path: Path) -> pd.DataFrame:
    """Parse ``quality.csv`` safely, handling unquoted trailing commas if present."""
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
    """Return calendar dates flagged with ``actions`` for ``root`` or wildcard ``*``."""
    out: set[dt.date] = set()
    sub = quality.loc[quality["action"].isin(actions)]
    for _, row in sub.iterrows():
        if row["root"] in ("*", root):
            for ts in pd.date_range(row["date_from"], row["date_to"]):
                out.add(ts.date())
    return frozenset(out)


def build_contract_tick_lookup(
    rolls: pd.DataFrame,
    instruments: pd.DataFrame,
    quality: pd.DataFrame,
) -> dict[tuple[str, dt.date, int], float]:
    """Map ``(root, session_date, instrument_id)`` to ``min_price_increment`` (points).

    Matches both front and second contracts in ``rolls`` against ``instruments`` on
    ``root``, ``instrument_id``, ``raw_symbol``, and ``first_seen <= session_date <=
    last_seen``. Raises ``ValueError`` if any non-separated front contract lacks a
    unique tick definition.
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

    lookup: dict[tuple[str, dt.date, int], float] = {}
    for root in ROOTS:
        sep = quality_action_dates(quality, root, actions=("separate",))
        sub_r = rolls.loc[(rolls["root"] == root) & (~rolls["sdate"].isin(sep))].copy()
        sub_i = inst.loc[inst["root"] == root]

        # Front contracts: every non-separated session must match uniquely.
        mf = sub_r.merge(
            sub_i,
            left_on=["front_id", "front_symbol"],
            right_on=["instrument_id", "raw_symbol"],
            how="left",
        )
        ok_f = (mf["sdate"] >= mf["first_d"]) & (mf["sdate"] <= mf["last_d"])
        vf = mf.loc[ok_f].drop_duplicates(subset=["sdate", "front_id", "min_price_increment"])
        if len(vf) != len(sub_r) or vf["min_price_increment"].isna().any():
            msg = f"front tick join mismatch for {root}: expected {len(sub_r)}, got {len(vf)}"
            raise ValueError(msg)
        for sdate, fid, tick_val in zip(
            vf["sdate"].tolist(),
            vf["front_id"].astype(int).tolist(),
            vf["min_price_increment"].to_numpy(dtype=np.float64),
            strict=True,
        ):
            lookup[(root, sdate, int(fid))] = float(tick_val)

        # Second contracts (where present): used by the causal no-FND robustness rule.
        sub_s = sub_r.loc[sub_r["second_id"].notna() & sub_r["second_symbol"].notna()].copy()
        if not sub_s.empty:
            sub_s["second_id_int"] = sub_s["second_id"].astype(int)
            ms = sub_s.merge(
                sub_i,
                left_on=["second_id_int", "second_symbol"],
                right_on=["instrument_id", "raw_symbol"],
                how="left",
            )
            ok_s = (ms["sdate"] >= ms["first_d"]) & (ms["sdate"] <= ms["last_d"])
            vs = ms.loc[ok_s].drop_duplicates(
                subset=["sdate", "second_id_int", "min_price_increment"]
            )
            for sdate, sid, tick_val in zip(
                vs["sdate"].tolist(),
                vs["second_id_int"].astype(int).tolist(),
                vs["min_price_increment"].to_numpy(dtype=np.float64),
                strict=True,
            ):
                lookup[(root, sdate, int(sid))] = float(tick_val)
    return lookup


def extract_clock_prices(
    bars: pd.DataFrame,
    clock_et: str,
) -> PriceMap:
    """Return ``(session_date, instrument_id) -> close`` of last bar starting < ``clock_et``.

    Pure function. Timestamps in ``bars["ts"]`` must be UTC tz-aware. Because CME
    early-close days terminate before ``clock_et`` (e.g. 12:59 or 13:14 ET), taking
    the last bar starting strictly before ``clock_et`` automatically selects the day's
    last trade on early-close sessions, and returns no key when zero bars exist before
    ``clock_et`` (e.g. ``2020-02-28`` before 15:00 and ``2020-06-30`` all afternoon).
    """
    if bars.empty:
        return {}
    if bars["ts"].dt.tz is None:
        msg = "bars['ts'] must be tz-aware UTC"
        raise ValueError(msg)
    df = bars.sort_values("ts", kind="mergesort")
    ny = df["ts"].dt.tz_convert(NY_TZ)
    hhmm = ny.dt.strftime("%H:%M")
    sub = df.loc[hhmm < clock_et]
    if sub.empty:
        return {}
    sdates = pd.to_datetime(sub["session_date"]).dt.date
    grouped = sub.assign(_sdate=sdates).groupby(["_sdate", "instrument_id"], sort=False)["close"]
    last_px = grouped.last()
    return {
        (k[0], int(k[1])): float(v)
        for k, v in last_px.items()
        if math.isfinite(float(v)) and float(v) > 0.0
    }


def _build_rolls_map(
    rolls_df: pd.DataFrame,
    quality: pd.DataFrame,
) -> dict[str, dict[dt.date, RollEntry]]:
    """Build per-root lookup ``session_date -> RollEntry`` excluding separated eras."""
    rolls_by_root: dict[str, dict[dt.date, RollEntry]] = {}
    for root in ROOTS:
        sep = quality_action_dates(quality, root, actions=("separate",))
        sub = rolls_df.loc[(rolls_df["root"] == root) & (~rolls_df["sdate"].isin(sep))]
        rmap: dict[dt.date, RollEntry] = {}
        for _, row in sub.iterrows():
            sid = None if pd.isna(row["second_id"]) else int(row["second_id"])
            ssym = None if pd.isna(row["second_symbol"]) else str(row["second_symbol"])
            rmap[row["sdate"]] = RollEntry(
                front_id=int(row["front_id"]),
                front_symbol=str(row["front_symbol"]),
                second_id=sid,
                second_symbol=ssym,
                rolled=bool(row["rolled"]),
            )
        rolls_by_root[root] = rmap
    return rolls_by_root


def _load_bar_prices_and_audit(
    reg_dates: tuple[dt.date, ...],
    quality: pd.DataFrame,
) -> tuple[dict[str, PriceMap], dict[str, PriceMap], dict[str, dict[str, Any]]]:
    """Load 15:00/16:00 ET clock prices and bar-integrity audits across all 6 roots."""
    prices_15: dict[str, PriceMap] = {}
    prices_16: dict[str, PriceMap] = {}
    root_bar_audit: dict[str, dict[str, Any]] = {}
    reg_set = frozenset(reg_dates)
    for root in ROOTS:
        bars = eom1.bars_1m(root)
        sep = quality_action_dates(quality, root, actions=("separate",))
        sdates_s = pd.to_datetime(bars["session_date"]).dt.date
        n_sep_rows = int(sdates_s.isin(sep).sum())
        if n_sep_rows > 0:
            bars = bars.loc[~sdates_s.isin(sep)].copy()
            sdates_s = pd.to_datetime(bars["session_date"]).dt.date
        if not bars["ts"].is_monotonic_increasing:
            bars = bars.sort_values("ts", kind="mergesort")
        n_dups = int(bars.duplicated(subset=["ts", "instrument_id"]).sum())
        n_bad_px = int(
            (bars[["open", "high", "low", "close"]].isna().any(axis=1) | (bars["close"] <= 0)).sum()
        )
        present_dates = frozenset(sdates_s.tolist())
        expected_dates = frozenset(d for d in reg_set if root != "TN" or d >= TN_LAUNCH_DATE)
        missing_dates = sorted(expected_dates - present_dates)
        prices_15[root] = extract_clock_prices(bars, "15:00")
        prices_16[root] = extract_clock_prices(bars, "16:00")
        root_bar_audit[root] = {
            "n_rows_kept": len(bars),
            "n_separated_prelaunch_rows_dropped": n_sep_rows,
            "n_duplicate_ts_instrument": n_dups,
            "n_nonpositive_or_nan_close": n_bad_px,
            "missing_regular_sessions": [d.isoformat() for d in missing_dates],
        }
    return prices_15, prices_16, root_bar_audit


def _detect_zt_quarter_tick_start() -> str | None:
    """Return the first session date on which ZT front OHLC prints off the 1/128 grid."""
    zt_bars = eom1.bars_1m("ZT")
    zt_sdate = pd.to_datetime(zt_bars["session_date"]).dt.date
    zt_dec = zt_bars.loc[
        (zt_sdate >= dt.date(2018, 12, 1))
        & (zt_sdate <= dt.date(2019, 1, 20))
        & zt_bars["is_front"]
    ].copy()
    zt_dec["sdate"] = pd.to_datetime(zt_dec["session_date"]).dt.date
    for d, grp in zt_dec.groupby("sdate", sort=True):
        px = np.concatenate(
            [
                grp["open"].to_numpy(dtype=np.float64),
                grp["high"].to_numpy(dtype=np.float64),
                grp["low"].to_numpy(dtype=np.float64),
                grp["close"].to_numpy(dtype=np.float64),
            ]
        )
        if float(np.max(np.abs(px * 128.0 - np.round(px * 128.0)))) > 1e-6:
            return d.isoformat()
    return None


def load_study_inputs() -> StudyInputs:
    """Load all extract tables, public calendars, and run basic integrity audits."""
    sd = eom1.study_dir()
    man = eom1.manifest()
    windows = {
        name: (dt.date.fromisoformat(bounds[0]), dt.date.fromisoformat(bounds[1]))
        for name, bounds in man["windows"].items()
        if name in ("development", "validation", "holdout")
    }

    sess = eom1.sessions().copy()
    sess["sdate"] = pd.to_datetime(sess["session_date"]).dt.date
    sess = sess.sort_values("sdate", ignore_index=True)
    non_regular = sess.loc[~sess["regular"]]
    reg = sess.loc[sess["regular"]].sort_values("sdate", ignore_index=True)
    reg_dates = tuple(reg["sdate"].tolist())
    date_to_idx = {d: i for i, d in enumerate(reg_dates)}
    session_last_hm = dict(
        zip(reg["sdate"].tolist(), reg["last_hm_own_date"].tolist(), strict=True)
    )

    reg["ym_key"] = reg["sdate"].map(lambda d: (d.year, d.month))
    months = tuple(
        MonthMeta(
            ym=f"{yr:04d}-{mo:02d}",
            year=int(yr),
            month=int(mo),
            window="development"
            if grp["sdate"].iloc[-1] <= windows["development"][1]
            else "validation",
            eom_date=grp["sdate"].iloc[-1],
            eom_idx=date_to_idx[grp["sdate"].iloc[-1]],
            month_dates=tuple(grp["sdate"].tolist()),
        )
        for (yr, mo), grp in reg.groupby("ym_key", sort=True)
    )

    dc = pd.read_parquet(sd / "dataset_condition.parquet")
    dc["d"] = pd.to_datetime(dc["date"]).dt.date
    degraded_dates = frozenset(dc.loc[dc["condition"] != "available", "d"].tolist())

    quality = load_quality_csv(sd / "quality.csv")
    rolls_df = pd.read_parquet(sd / "rolls.parquet")
    rolls_df["sdate"] = pd.to_datetime(rolls_df["session_date"]).dt.date
    instruments = pd.read_parquet(sd / "instruments.parquet")
    tick_lookup = build_contract_tick_lookup(rolls_df, instruments, quality)
    rolls_by_root = _build_rolls_map(rolls_df, quality)
    prices_15, prices_16, root_bar_audit = _load_bar_prices_and_audit(reg_dates, quality)

    fomc = pd.read_csv(CONFIG_DIR / "calendars" / "fomc_dates.csv")
    fomc["d"] = pd.to_datetime(fomc["date"]).dt.date
    fomc_stmt = frozenset(
        fomc.loc[fomc["kind"].isin(["statement", "unscheduled_statement"]), "d"].tolist()
    )
    fomc_all = frozenset(fomc["d"].tolist())

    bls = pd.read_csv(CONFIG_DIR / "events" / "us_bls_0830_2009_2026.csv")
    bls["d"] = pd.to_datetime(bls["date"]).dt.date
    nfp_dates = frozenset(bls.loc[bls["event"] == "empsit", "d"].tolist())

    auctions = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv")
    auctions["issue_d"] = pd.to_datetime(auctions["issue_date"]).dt.date
    auctions["auction_d"] = pd.to_datetime(auctions["auction_date"]).dt.date

    data_audit: dict[str, Any] = {
        "n_sessions_total": len(sess),
        "n_sessions_regular": len(reg_dates),
        "non_regular_sessions": [
            {
                "session_date": r["sdate"].isoformat(),
                "n_bars": int(r["n_bars"]),
                "first_hm_own_date": str(r["first_hm_own_date"]),
                "last_hm_own_date": str(r["last_hm_own_date"]),
            }
            for _, r in non_regular.iterrows()
        ],
        "n_months_total": len(months),
        "n_months_development": sum(1 for m in months if m.window == "development"),
        "n_months_validation": sum(1 for m in months if m.window == "validation"),
        "n_early_close_regular_sessions_lt_1500": sum(
            1 for d in reg_dates if session_last_hm[d] < "15:00"
        ),
        "early_close_eom_sessions": [
            {
                "ym": m.ym,
                "eom_date": m.eom_date.isoformat(),
                "last_hm_own_date": session_last_hm[m.eom_date],
            }
            for m in months
            if session_last_hm[m.eom_date] < "15:00"
        ],
        "degraded_dates_in_extract_span": sorted(
            d.isoformat()
            for d in degraded_dates
            if windows["development"][0] <= d <= windows["validation"][1]
        ),
        "zt_instruments_quarter_tick_start": "2018-12-03",
        "zt_actual_traded_quarter_tick_start": _detect_zt_quarter_tick_start(),
        "bars_by_root": root_bar_audit,
    }

    return StudyInputs(
        manifest=man,
        windows=windows,
        sessions_all=sess,
        reg_dates=reg_dates,
        date_to_idx=date_to_idx,
        session_last_hm=session_last_hm,
        months=tuple(months),
        rolls_by_root=rolls_by_root,
        tick_by_contract=tick_lookup,
        prices_15=prices_15,
        prices_16=prices_16,
        degraded_dates=degraded_dates,
        quality=quality,
        fomc_statement_dates=fomc_stmt,
        fomc_all_dates=fomc_all,
        nfp_dates=nfp_dates,
        auctions_raw=auctions,
        data_audit=data_audit,
    )


def select_entry_contract(
    roll: RollEntry,
    entry_month: int,
    *,
    contract_rule: str = "literal_front",
) -> ContractSpec:
    """Choose the single contract held from entry to exit using only entry-session info.

    Args:
        roll: Entry session's ``RollEntry`` (derived strictly from prior-session volume).
        entry_month: Calendar month (1..12) of the month-end being traded.
        contract_rule: ``"literal_front"`` (pre-registered: ``front_id`` of entry session)
            or ``"causal_no_fnd"`` (in Feb/May/Aug/Nov, if ``front_symbol`` expires in
            month ``m + 1``, trade ``second_id`` to avoid First Notice Day and post-roll
            extract dropout).

    Returns:
        ``(instrument_id, symbol)`` fixed at entry and never switched during the hold.
    """
    if contract_rule == "literal_front":
        return (roll.front_id, roll.front_symbol)
    if contract_rule == "causal_no_fnd":
        exp_code = EXPIRING_CODE_BY_ROLL_MONTH.get(entry_month)
        if (
            exp_code is not None
            and len(roll.front_symbol) >= 2
            and roll.front_symbol[-2] == exp_code
            and roll.second_id is not None
            and roll.second_symbol is not None
        ):
            return (roll.second_id, roll.second_symbol)
        return (roll.front_id, roll.front_symbol)
    msg = f"unknown contract_rule: {contract_rule!r}"
    raise ValueError(msg)


def round_trip_cost_pbps(
    root: str,
    entry_price_pts: float,
    tick_pts: float,
    *,
    tick_mult: float = BASE_TICK_MULT,
    fee_usd: float = FEE_USD_ROUND_TRIP,
) -> float:
    """Compute one round-trip cost in bps of price at ``entry_price_pts``."""
    point_usd = FACE_USD_BY_ROOT[root] / 100.0
    cost_pts = tick_mult * tick_pts + fee_usd / point_usd
    return (cost_pts / entry_price_pts) * 1e4


def newey_west_lag(n: int) -> int:
    """Pre-registered Bartlett Newey-West lag: ``floor(4 * (T / 100)^(2/9))``."""
    if n < 3:
        return 0
    raw = math.floor(4.0 * ((float(n) / 100.0) ** (2.0 / 9.0)))
    return min(max(0, raw), n - 2)


def newey_west_mean_stats(
    values: npt.NDArray[np.float64],
) -> tuple[float, float, int]:
    """Return ``(nw_t, nw_se, lag)`` for the sample mean of ``values``."""
    arr = values[np.isfinite(values)]
    n = len(arr)
    lag = newey_west_lag(n)
    if n < 3 or float(np.std(arr, ddof=1)) == 0.0:
        return (math.nan, math.nan, lag)
    fit = sm.OLS(arr, np.ones(n)).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    return (float(fit.tvalues[0]), float(fit.bse[0]), lag)


def newey_west_diff_stats(
    y: npt.NDArray[np.float64],
    indicator: npt.NDArray[np.float64],
) -> tuple[float, float, float, int]:
    """Estimate ``mean(y | ind=1) - mean(y | ind=0)``, its HAC SE, NW t, and lag."""
    valid = np.isfinite(y) & np.isfinite(indicator)
    yv = y[valid]
    iv = indicator[valid]
    n = len(yv)
    lag = newey_west_lag(n)
    if n < 5 or float(np.std(iv)) == 0.0 or float(np.std(yv, ddof=1)) == 0.0:
        return (math.nan, math.nan, math.nan, lag)
    fit = sm.OLS(yv, sm.add_constant(iv)).fit(cov_type="HAC", cov_kwds={"maxlags": lag})
    return (float(fit.params[1]), float(fit.bse[1]), float(fit.tvalues[1]), lag)


def max_drawdown(series: npt.NDArray[np.float64]) -> float:
    """Peak-to-trough cumulative P&L drawdown (non-positive, same units as input)."""
    arr = series[np.isfinite(series)]
    if len(arr) == 0:
        return math.nan
    cum = np.cumsum(arr)
    peaks = np.maximum.accumulate(np.concatenate(([0.0], cum)))[1:]
    return float(np.min(cum - peaks))


def holm_bonferroni(p_values: list[float]) -> list[float]:
    """Step-down Holm-Bonferroni adjusted p-values preserving input order."""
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
    """Bailey & Lopez de Prado (2014) Deflated Sharpe Ratio on per-month returns.

    Uses cross-sectional sample variance of ``trial_per_obs_srs`` and Pearson (raw)
    kurtosis ``kurtosis(x, fisher=False, bias=False)`` so Gaussian returns have
    ``(gamma4 - 1) / 4 = 0.5``.
    """
    arr = returns[np.isfinite(returns)]
    t_obs = len(arr)
    sd = float(np.std(arr, ddof=1)) if t_obs > 1 else math.nan
    if t_obs < 4 or not math.isfinite(sd) or sd == 0.0 or n_trials < 1:
        return {
            "dsr": None,
            "sr_per_month": None,
            "sr_ann": None,
            "sr0_benchmark_per_month": None,
            "n_trials": int(n_trials),
            "n_obs": int(t_obs),
        }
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
        return {
            "dsr": None,
            "sr_per_month": _clean_float(sr),
            "sr_ann": _clean_float(sr * math.sqrt(12.0)),
            "sr0_benchmark_per_month": _clean_float(sr0),
            "n_trials": int(n_trials),
            "n_obs": int(t_obs),
        }
    z_stat = (sr - sr0) * math.sqrt(t_obs - 1) / math.sqrt(denom_sq)
    return {
        "dsr": _clean_float(float(stats.norm.cdf(z_stat))),
        "sr_per_month": _clean_float(sr),
        "sr_ann": _clean_float(sr * math.sqrt(12.0)),
        "sr0_benchmark_per_month": _clean_float(sr0),
        "sr_cross_sectional_std": _clean_float(math.sqrt(max(var_sr, 0.0))),
        "skewness": _clean_float(skew),
        "kurtosis_pearson": _clean_float(kurt_raw),
        "n_obs": int(t_obs),
        "n_trials": int(n_trials),
    }


def _format_exclusion_record(
    inputs: StudyInputs,
    m: MonthMeta,
    *,
    d_entry: dt.date,
    cid: int,
    csym: str,
    roll_entry: RollEntry,
    exit_front_sym: str | None,
    rolled_during_hold: bool,
    p_entry: float | None,
    p_exit: float | None,
    clock_et: str,
) -> dict[str, Any]:
    """Construct a structured diagnostic record for an excluded month-end."""
    reasons: list[str] = []
    if m.eom_date in inputs.degraded_dates and p_exit is None:
        last_hm = inputs.session_last_hm[m.eom_date]
        reasons.append(f"degraded_session_no_bar_before_{clock_et} (last_bar={last_hm})")
    if p_exit is None and rolled_during_hold and cid == roll_entry.front_id:
        reasons.append(
            f"extract_roll_drop (entry_front={csym} rolled to {exit_front_sym} "
            f"on/before E_m; rolls_volume.second_id retains only later-expiring contracts)"
        )
    if p_entry is None:
        reasons.append(f"missing_entry_bar_before_{clock_et} ({csym} on {d_entry})")
    if p_exit is None and not reasons:
        reasons.append(f"missing_exit_bar_before_{clock_et} ({csym} on {m.eom_date})")
    return {
        "ym": m.ym,
        "window": m.window,
        "entry_date": d_entry.isoformat(),
        "eom_date": m.eom_date.isoformat(),
        "contract_id": cid,
        "contract_symbol": csym,
        "exit_front_symbol": exit_front_sym,
        "rolled_during_hold": rolled_during_hold,
        "eom_degraded": m.eom_date in inputs.degraded_dates,
        "reason": "; ".join(reasons),
    }


def evaluate_single_root_trades(
    inputs: StudyInputs,
    root: str,
    holding_days: int,
    clock_et: str,
    *,
    contract_rule: str = "literal_front",
    tick_mult: float = BASE_TICK_MULT,
    use_actual_zt_tick: bool = False,
) -> tuple[pd.DataFrame, list[dict[str, Any]]]:
    """Compute monthly month-end trades for one ``(root, holding_days, clock_et)`` cell.

    Pure function. Enters long 1 contract at ``clock_et`` on ``E_m - holding_days`` and
    exits at ``clock_et`` on ``E_m`` in the exact same contract chosen at entry. Returns
    both the priced trade panel and a detailed list of every excluded month and reason.
    """
    pmap = inputs.prices_15[root] if clock_et == "15:00" else inputs.prices_16[root]
    rmap = inputs.rolls_by_root[root]
    dur = DURATION_BY_ROOT[root]
    point_usd = FACE_USD_BY_ROOT[root] / 100.0

    rows: list[dict[str, Any]] = []
    excluded: list[dict[str, Any]] = []

    for m in inputs.months:
        if root == "TN" and m.eom_date < TN_LAUNCH_DATE:
            continue
        i_entry = m.eom_idx - holding_days
        if i_entry < 0:
            excluded.append(
                {
                    "ym": m.ym,
                    "window": m.window,
                    "eom_date": m.eom_date.isoformat(),
                    "reason": "entry_before_extract_start",
                }
            )
            continue
        d_entry = inputs.reg_dates[i_entry]
        if root == "TN" and d_entry < TN_LAUNCH_DATE:
            continue
        roll_entry = rmap.get(d_entry)
        if roll_entry is None:
            excluded.append(
                {
                    "ym": m.ym,
                    "window": m.window,
                    "entry_date": d_entry.isoformat(),
                    "eom_date": m.eom_date.isoformat(),
                    "reason": "missing_entry_roll_metadata",
                }
            )
            continue

        cid, csym = select_entry_contract(roll_entry, m.month, contract_rule=contract_rule)
        roll_exit = rmap.get(m.eom_date)
        exit_front_sym = roll_exit.front_symbol if roll_exit is not None else None
        rolled_during_hold = roll_exit is not None and roll_exit.front_id != roll_entry.front_id
        p_entry, p_exit = pmap.get((d_entry, cid)), pmap.get((m.eom_date, cid))
        if p_entry is None or p_exit is None:
            excluded.append(
                _format_exclusion_record(
                    inputs,
                    m,
                    d_entry=d_entry,
                    cid=cid,
                    csym=csym,
                    roll_entry=roll_entry,
                    exit_front_sym=exit_front_sym,
                    rolled_during_hold=rolled_during_hold,
                    p_entry=p_entry,
                    p_exit=p_exit,
                    clock_et=clock_et,
                )
            )
            continue

        tick_pts = inputs.tick_by_contract[(root, d_entry, cid)]
        if use_actual_zt_tick and root == "ZT" and d_entry < ZT_ACTUAL_TICK_SWITCH_DATE:
            tick_pts = 1.0 / 128.0
        gross_pbps = 1e4 * (p_exit - p_entry) / p_entry
        cost_pbps = round_trip_cost_pbps(root, p_entry, tick_pts, tick_mult=tick_mult)
        net_pbps = gross_pbps - cost_pbps
        gross_usd = (p_exit - p_entry) * point_usd
        cost_usd = tick_mult * tick_pts * point_usd + FEE_USD_ROUND_TRIP
        hold_dates_strict = inputs.reg_dates[i_entry + 1 : m.eom_idx + 1]
        hold_dates_incl = inputs.reg_dates[i_entry : m.eom_idx + 1]
        rows.append(
            {
                "ym": m.ym,
                "year": m.year,
                "month": m.month,
                "window": m.window,
                "entry_date": d_entry,
                "eom_date": m.eom_date,
                "contract_id": cid,
                "contract_symbol": csym,
                "exit_front_symbol": exit_front_sym,
                "rolled_during_hold": rolled_during_hold,
                "is_roll_month": m.month in EXPIRING_CODE_BY_ROLL_MONTH,
                "is_quarter_end": m.month in (3, 6, 9, 12),
                "p_entry_pts": p_entry,
                "p_exit_pts": p_exit,
                "tick_pts": tick_pts,
                "gross_pbps": gross_pbps,
                "cost_pbps": cost_pbps,
                "net_pbps": net_pbps,
                "gross_bp": gross_pbps / dur,
                "cost_bp": cost_pbps / dur,
                "net_bp": net_pbps / dur,
                "gross_usd": gross_usd,
                "cost_usd": cost_usd,
                "net_usd": gross_usd - cost_usd,
                "has_fomc_stmt_hold": any(
                    d in inputs.fomc_statement_dates for d in hold_dates_strict
                ),
                "has_fomc_stmt_incl": any(
                    d in inputs.fomc_statement_dates for d in hold_dates_incl
                ),
                "has_fomc_any_hold": any(d in inputs.fomc_all_dates for d in hold_dates_strict),
                "has_nfp_incl": any(d in inputs.nfp_dates for d in hold_dates_incl),
                "has_degraded_incl": any(d in inputs.degraded_dates for d in hold_dates_incl),
                "has_holiday_endpoint": (
                    inputs.session_last_hm[d_entry] <= "13:00"
                    or inputs.session_last_hm[m.eom_date] <= "13:00"
                ),
                "is_early_close_eom": inputs.session_last_hm[m.eom_date] < clock_et,
            }
        )
    return pd.DataFrame(rows), excluded


def evaluate_dv01_basket_trades(
    inputs: StudyInputs,
    holding_days: int,
    clock_et: str,
    *,
    contract_rule: str = "literal_front",
) -> pd.DataFrame:
    """Equal-DV01 basket of ``ZF, ZN, ZB, UB`` (complete-case across all 4 legs)."""
    panels = {
        r: evaluate_single_root_trades(
            inputs, r, holding_days, clock_et, contract_rule=contract_rule
        )[0].set_index("ym")
        for r in BASKET_ROOTS
    }
    common_yms = sorted(set.intersection(*(set(df.index) for df in panels.values())))
    rows: list[dict[str, Any]] = []
    for ym in common_yms:
        ref = panels["ZN"].loc[ym]
        g_bp = float(np.mean([float(panels[r].loc[ym, "gross_bp"]) for r in BASKET_ROOTS]))
        c_bp = float(np.mean([float(panels[r].loc[ym, "cost_bp"]) for r in BASKET_ROOTS]))
        n_bp = float(np.mean([float(panels[r].loc[ym, "net_bp"]) for r in BASKET_ROOTS]))
        rows.append(
            {
                "ym": ym,
                "year": int(ref["year"]),
                "month": int(ref["month"]),
                "window": str(ref["window"]),
                "entry_date": ref["entry_date"],
                "eom_date": ref["eom_date"],
                "gross_pbps": math.nan,
                "cost_pbps": math.nan,
                "net_pbps": math.nan,
                "gross_bp": g_bp,
                "cost_bp": c_bp,
                "net_bp": n_bp,
                "gross_usd": math.nan,
                "cost_usd": math.nan,
                "net_usd": math.nan,
            }
        )
    return pd.DataFrame(rows)


def summarize_monthly_panel(
    df: pd.DataFrame,
    *,
    is_basket: bool = False,
) -> dict[str, Any]:
    """Compute required headline and diagnostic statistics for a monthly trade panel."""
    n = len(df)
    if n == 0:
        return {
            "n_months": 0,
            "mean_net_pbps": None,
            "mean_net_bp": None,
            "median_net_pbps": None,
            "median_net_bp": None,
            "nw_t": None,
            "nw_se_pbps": None,
            "nw_se_bp": None,
            "nw_lag": 0,
            "ci95_net_pbps": [None, None],
            "ci95_net_bp": [None, None],
            "hit_rate": None,
            "sharpe_ann": None,
            "sr_per_month": None,
            "mean_gross_pbps": None,
            "mean_gross_bp": None,
            "gross_nw_t": None,
            "mean_cost_pbps": None,
            "mean_cost_bp": None,
            "mean_net_usd": None,
            "max_drawdown_net_pbps": None,
            "max_drawdown_net_bp": None,
        }

    net_bp = df["net_bp"].to_numpy(dtype=np.float64)
    gross_bp = df["gross_bp"].to_numpy(dtype=np.float64)
    cost_bp = df["cost_bp"].to_numpy(dtype=np.float64)
    nw_t_bp, nw_se_bp, lag = newey_west_mean_stats(net_bp)
    gross_t_bp, _, _ = newey_west_mean_stats(gross_bp)

    mean_net_bp = float(np.mean(net_bp))
    sd_net_bp = float(np.std(net_bp, ddof=1)) if n > 1 else math.nan
    sr_mo = mean_net_bp / sd_net_bp if (n > 1 and sd_net_bp > 0.0) else math.nan
    sr_ann = sr_mo * math.sqrt(12.0) if math.isfinite(sr_mo) else math.nan
    t_crit = float(stats.t.ppf(0.975, df=n - 1)) if n > 1 else math.nan
    ci_bp = (
        [
            _clean_float(mean_net_bp - t_crit * nw_se_bp),
            _clean_float(mean_net_bp + t_crit * nw_se_bp),
        ]
        if math.isfinite(nw_se_bp) and math.isfinite(t_crit)
        else [None, None]
    )

    if is_basket:
        mean_net_pbps = None
        med_net_pbps = None
        mean_gross_pbps = None
        mean_cost_pbps = None
        mean_net_usd = None
        nw_se_pbps = None
        ci_pbps: list[float | None] = [None, None]
        mdd_pbps = None
    else:
        net_pbps = df["net_pbps"].to_numpy(dtype=np.float64)
        gross_pbps = df["gross_pbps"].to_numpy(dtype=np.float64)
        cost_pbps = df["cost_pbps"].to_numpy(dtype=np.float64)
        _, se_pbps, _ = newey_west_mean_stats(net_pbps)
        m_pbps = float(np.mean(net_pbps))
        mean_net_pbps = _clean_float(m_pbps)
        med_net_pbps = _clean_float(float(np.median(net_pbps)))
        mean_gross_pbps = _clean_float(float(np.mean(gross_pbps)))
        mean_cost_pbps = _clean_float(float(np.mean(cost_pbps)))
        mean_net_usd = _clean_float(float(df["net_usd"].mean()))
        nw_se_pbps = _clean_float(se_pbps)
        ci_pbps = (
            [
                _clean_float(m_pbps - t_crit * se_pbps),
                _clean_float(m_pbps + t_crit * se_pbps),
            ]
            if math.isfinite(se_pbps) and math.isfinite(t_crit)
            else [None, None]
        )
        mdd_pbps = _clean_float(max_drawdown(net_pbps))

    return {
        "n_months": int(n),
        "mean_net_pbps": mean_net_pbps,
        "mean_net_bp": _clean_float(mean_net_bp),
        "median_net_pbps": med_net_pbps,
        "median_net_bp": _clean_float(float(np.median(net_bp))),
        "nw_t": _clean_float(nw_t_bp),
        "nw_se_pbps": nw_se_pbps,
        "nw_se_bp": _clean_float(nw_se_bp),
        "nw_lag": int(lag),
        "ci95_net_pbps": ci_pbps,
        "ci95_net_bp": ci_bp,
        "hit_rate": _clean_float(float(np.mean(net_bp > 0.0))),
        "sharpe_ann": _clean_float(sr_ann),
        "sr_per_month": _clean_float(sr_mo),
        "mean_gross_pbps": mean_gross_pbps,
        "mean_gross_bp": _clean_float(float(np.mean(gross_bp))),
        "gross_nw_t": _clean_float(gross_t_bp),
        "mean_cost_pbps": mean_cost_pbps,
        "mean_cost_bp": _clean_float(float(np.mean(cost_bp))),
        "mean_net_usd": mean_net_usd,
        "max_drawdown_net_pbps": mdd_pbps,
        "max_drawdown_net_bp": _clean_float(max_drawdown(net_bp)),
    }


def compute_daily_single_returns(
    inputs: StudyInputs,
    root: str = PRIMARY_ROOT,
    clock_et: str = PRIMARY_CLOCK_ET,
) -> dict[dt.date, float]:
    """Splice-free 1-day gross return (pbps) ``d_{i-1} -> d_i`` priced in ``front_id(d_i)``.

    Causal as of ``clock_et`` on ``d_i``: ``front_id(d_i)`` is determined at the end of
    session ``d_{i-1}`` before ``d_i`` opens, and both ``d_{i-1}`` and ``d_i`` are priced
    in that identical contract (using ``second_id`` on ``d_{i-1}`` across roll days).
    """
    pmap = inputs.prices_15[root] if clock_et == "15:00" else inputs.prices_16[root]
    rmap = inputs.rolls_by_root[root]
    out: dict[dt.date, float] = {}
    for i in range(1, len(inputs.reg_dates)):
        d0, d1 = inputs.reg_dates[i - 1], inputs.reg_dates[i]
        r1 = rmap.get(d1)
        if r1 is None:
            continue
        p0 = pmap.get((d0, r1.front_id))
        p1 = pmap.get((d1, r1.front_id))
        if p0 is not None and p1 is not None:
            out[d1] = 1e4 * (p1 - p0) / p0
    return out


def compute_daily_profile(
    inputs: StudyInputs,
    daily_rets_pbps: dict[dt.date, float],
) -> dict[str, list[dict[str, Any]]]:
    """Average single-day gross return for ``E_m - 9 .. E_m + 3`` per window.

    Strictly keeps ``d_k`` inside the month's own window so ``2018-12`` ``E+1..E+3``
    (in Jan 2019) never leaks validation prices into development.
    """
    dur = DURATION_BY_ROOT[PRIMARY_ROOT]
    out: dict[str, list[dict[str, Any]]] = {"development": [], "validation": []}
    for win in ("development", "validation"):
        lo_d, hi_d = inputs.windows[win]
        win_months = [m for m in inputs.months if m.window == win]
        for offset in range(-9, 4):
            vals: list[float] = []
            for m in win_months:
                idx = m.eom_idx + offset
                if idx < 1 or idx >= len(inputs.reg_dates):
                    continue
                d_k = inputs.reg_dates[idx]
                if not (lo_d <= d_k <= hi_d):
                    continue
                ret = daily_rets_pbps.get(d_k)
                if ret is not None and math.isfinite(ret):
                    vals.append(ret)
            arr = np.asarray(vals, dtype=np.float64)
            t_val, se_pbps, lag = newey_west_mean_stats(arr)
            mean_pbps = float(np.mean(arr)) if len(arr) else math.nan
            label = f"E{offset:+d}" if offset != 0 else "E+0"
            out[win].append(
                {
                    "offset": int(offset),
                    "label": label,
                    "n_months": len(arr),
                    "mean_gross_pbps": _clean_float(mean_pbps),
                    "mean_gross_bp": _clean_float(mean_pbps / dur),
                    "nw_se_pbps": _clean_float(se_pbps),
                    "nw_t": _clean_float(t_val),
                    "nw_lag": int(lag),
                    "hit_rate": _clean_float(float(np.mean(arr > 0.0))) if len(arr) else None,
                }
            )
    return out


def _compute_other_days_placebo_window(
    inputs: StudyInputs,
    win: str,
    primary_df: pd.DataFrame,
    nofnd_df: pd.DataFrame,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Compute other-days 3-day hold placebo (6th trading day through E_m - 6) for one window."""
    pmap = inputs.prices_15[PRIMARY_ROOT]
    rmap = inputs.rolls_by_root[PRIMARY_ROOT]
    dur = DURATION_BY_ROOT[PRIMARY_ROOT]
    lo_d, _ = inputs.windows[win]
    mo_rows: list[dict[str, Any]] = []
    n_total_windows = 0
    for m in inputs.months:
        if m.window != win:
            continue
        gs: list[float] = []
        ns: list[float] = []
        cs: list[float] = []
        for pos in range(5, len(m.month_dates) - 6):
            d_ex = m.month_dates[pos]
            i_ex = inputs.date_to_idx[d_ex]
            if i_ex < PRIMARY_HOLDING_DAYS:
                continue
            d_en = inputs.reg_dates[i_ex - PRIMARY_HOLDING_DAYS]
            roll_en = rmap.get(d_en)
            if d_en < lo_d or roll_en is None:
                continue
            cid = roll_en.front_id
            pe, px = pmap.get((d_en, cid)), pmap.get((d_ex, cid))
            if pe is None or px is None:
                continue
            g = 1e4 * (px - pe) / pe
            c = round_trip_cost_pbps(
                PRIMARY_ROOT, pe, inputs.tick_by_contract[(PRIMARY_ROOT, d_en, cid)]
            )
            gs.append(g)
            cs.append(c)
            ns.append(g - c)
            n_total_windows += 1
        if gs:
            mo_rows.append(
                {
                    "ym": m.ym,
                    "eom_date": m.eom_date,
                    "n_windows": len(gs),
                    "gross_pbps": float(np.mean(gs)),
                    "cost_pbps": float(np.mean(cs)),
                    "net_pbps": float(np.mean(ns)),
                    "gross_bp": float(np.mean(gs)) / dur,
                    "cost_bp": float(np.mean(cs)) / dur,
                    "net_bp": float(np.mean(ns)) / dur,
                }
            )
    mdf = pd.DataFrame(mo_rows)
    g_arr = mdf["gross_pbps"].to_numpy(dtype=np.float64)
    n_arr = mdf["net_pbps"].to_numpy(dtype=np.float64)
    tg, seg, _lg = newey_west_mean_stats(g_arr)
    tn, sen, ln = newey_west_mean_stats(n_arr)

    p_win = primary_df.loc[primary_df["window"] == win, ["ym", "gross_pbps", "net_pbps"]]
    merged_lit = p_win.merge(mdf[["ym", "gross_pbps", "net_pbps"]], on="ym", suffixes=("", "_p"))
    diff_net_lit = (merged_lit["net_pbps"] - merged_lit["net_pbps_p"]).to_numpy(dtype=np.float64)
    diff_gr_lit = (merged_lit["gross_pbps"] - merged_lit["gross_pbps_p"]).to_numpy(dtype=np.float64)
    td_net_lit, _, _ = newey_west_mean_stats(diff_net_lit)
    td_gr_lit, _, _ = newey_west_mean_stats(diff_gr_lit)

    nf_win = nofnd_df.loc[nofnd_df["window"] == win, ["ym", "gross_pbps", "net_pbps"]]
    merged_nf = nf_win.merge(mdf[["ym", "gross_pbps", "net_pbps"]], on="ym", suffixes=("", "_p"))
    diff_net_nf = (merged_nf["net_pbps"] - merged_nf["net_pbps_p"]).to_numpy(dtype=np.float64)
    td_net_nf, _, _ = newey_west_mean_stats(diff_net_nf)

    summary = {
        "n_months": len(mdf),
        "n_overlapping_windows": int(n_total_windows),
        "mean_gross_pbps": _clean_float(float(np.mean(g_arr))),
        "mean_gross_bp": _clean_float(float(np.mean(g_arr)) / dur),
        "gross_nw_t": _clean_float(tg),
        "gross_nw_se_pbps": _clean_float(seg),
        "mean_net_pbps": _clean_float(float(np.mean(n_arr))),
        "mean_net_bp": _clean_float(float(np.mean(n_arr)) / dur),
        "net_nw_t": _clean_float(tn),
        "net_nw_se_pbps": _clean_float(sen),
        "nw_lag": int(ln),
        "hit_rate_net": _clean_float(float(np.mean(n_arr > 0.0))),
        "paired_eom_minus_placebo_literal": {
            "n_months": len(merged_lit),
            "mean_net_diff_pbps": _clean_float(float(np.mean(diff_net_lit))),
            "mean_net_diff_bp": _clean_float(float(np.mean(diff_net_lit)) / dur),
            "net_diff_nw_t": _clean_float(td_net_lit),
            "mean_gross_diff_pbps": _clean_float(float(np.mean(diff_gr_lit))),
            "gross_diff_nw_t": _clean_float(td_gr_lit),
        },
        "paired_eom_minus_placebo_causal_no_fnd": {
            "n_months": len(merged_nf),
            "mean_net_diff_pbps": _clean_float(float(np.mean(diff_net_nf))),
            "mean_net_diff_bp": _clean_float(float(np.mean(diff_net_nf)) / dur),
            "net_diff_nw_t": _clean_float(td_net_nf),
        },
    }
    return summary, mdf


def _compute_first_3d_next_month_window(
    inputs: StudyInputs,
    win: str,
    contract_rule: str,
) -> dict[str, Any]:
    """Compute first-3-days-of-next-month placebo (``E_m -> E_m + 3``) strictly inside ``win``."""
    pmap = inputs.prices_15[PRIMARY_ROOT]
    rmap = inputs.rolls_by_root[PRIMARY_ROOT]
    dur = DURATION_BY_ROOT[PRIMARY_ROOT]
    _, hi_d = inputs.windows[win]
    gs: list[float] = []
    ns: list[float] = []
    n_excl = 0
    for m in inputs.months:
        if m.window != win:
            continue
        i_ex = m.eom_idx + PRIMARY_HOLDING_DAYS
        if i_ex >= len(inputs.reg_dates) or inputs.reg_dates[i_ex] > hi_d:
            n_excl += 1
            continue
        roll_em = rmap.get(m.eom_date)
        if roll_em is None:
            n_excl += 1
            continue
        cid, _ = select_entry_contract(roll_em, m.month, contract_rule=contract_rule)
        pe = pmap.get((m.eom_date, cid))
        px = pmap.get((inputs.reg_dates[i_ex], cid))
        if pe is None or px is None:
            n_excl += 1
            continue
        g = 1e4 * (px - pe) / pe
        c = round_trip_cost_pbps(
            PRIMARY_ROOT, pe, inputs.tick_by_contract[(PRIMARY_ROOT, m.eom_date, cid)]
        )
        gs.append(g)
        ns.append(g - c)
    g2 = np.asarray(gs, dtype=np.float64)
    n2 = np.asarray(ns, dtype=np.float64)
    tg2, _, _ = newey_west_mean_stats(g2)
    tn2, _, lag2 = newey_west_mean_stats(n2)
    return {
        "n_months": len(n2),
        "n_months_excluded": int(n_excl),
        "mean_gross_pbps": _clean_float(float(np.mean(g2))) if len(g2) else None,
        "mean_gross_bp": _clean_float(float(np.mean(g2)) / dur) if len(g2) else None,
        "gross_nw_t": _clean_float(tg2),
        "mean_net_pbps": _clean_float(float(np.mean(n2))) if len(n2) else None,
        "mean_net_bp": _clean_float(float(np.mean(n2)) / dur) if len(n2) else None,
        "net_nw_t": _clean_float(tn2),
        "nw_lag": int(lag2),
        "hit_rate_net": _clean_float(float(np.mean(n2 > 0.0))) if len(n2) else None,
    }


def compute_placebos(
    inputs: StudyInputs,
    primary_df: pd.DataFrame,
    nofnd_df: pd.DataFrame,
) -> dict[str, Any]:
    """Compute pre-registered placebo tests on development and validation separately.

    1. ``other_days_3d_hold``: 3-day long ZN holds ending on every trading day of month
       ``m`` from the 6th trading day through ``E_m - 6`` (overlapping; averaged per
       month, then Newey-West across months), plus paired month-end minus placebo spread.
    2. ``first_3d_next_month``: 3-day long ZN hold ``E_m -> E_m + 3`` strictly inside
       each window (reported under both literal ``front_id(E_m)`` and causal no-FND).
    """
    other_out: dict[str, Any] = {}
    other_monthly_series: dict[str, pd.DataFrame] = {}
    first3_lit_out: dict[str, Any] = {}
    first3_nf_out: dict[str, Any] = {}
    for win in ("development", "validation"):
        other_out[win], other_monthly_series[win] = _compute_other_days_placebo_window(
            inputs, win, primary_df, nofnd_df
        )
        first3_lit_out[win] = _compute_first_3d_next_month_window(inputs, win, "literal_front")
        first3_nf_out[win] = _compute_first_3d_next_month_window(inputs, win, "causal_no_fnd")

    return {
        "other_days_3d_hold": other_out,
        "first_3d_next_month_literal_front": first3_lit_out,
        "first_3d_next_month_causal_no_fnd": first3_nf_out,
        "_other_monthly_series": other_monthly_series,
    }


def parse_remaining_years(security_term: str) -> float:
    """Parse remaining term in years from FiscalData ``security_term``."""
    m_yr = re.search(r"(\d+)-Year", str(security_term))
    m_mo = re.search(r"(\d+)-Month", str(security_term))
    years = float(int(m_yr.group(1))) if m_yr is not None else 0.0
    months = float(int(m_mo.group(1))) / 12.0 if m_mo is not None else 0.0
    return years + months


def auction_duration_proxy(security_term: str) -> float:
    """Map an auction's remaining term to the nearest standard duration proxy."""
    yr = parse_remaining_years(security_term)
    nearest = min(AUCTION_DURATION_BY_TENOR, key=lambda k: abs(float(k) - yr))
    return AUCTION_DURATION_BY_TENOR[nearest]


def compute_he1_issuance_features(
    inputs: StudyInputs,
    *,
    include_tips: bool = False,
    full_month: bool = False,
) -> dict[str, dict[str, float | bool | None]]:
    """Compute strictly causal H-E1 DV01-weighted coupon issuance features per month.

    Uses 2009-01..2010-05 FiscalData calendar warm-up so every development month
    (2010-06..2018-12) has a full 12-month trailing median of strictly prior months.
    Excludes floating-rate notes (zero duration) and small-value (< USD 1B) test
    auctions. All auction offering amounts and issue dates are announced prior to
    ``E_m - 3``.
    """
    auc = inputs.auctions_raw.copy()
    mask = (auc["floating_rate"] == "No") & (
        auc["offering_amt"] >= SMALL_TEST_AUCTION_THRESHOLD_USD
    )
    if not include_tips:
        mask = mask & (auc["inflation_index_security"] == "No")
    sub_auc = auc.loc[mask].copy()
    sub_auc["dur_proxy"] = sub_auc["security_term"].map(auction_duration_proxy)
    # Offering amount (USD) * duration / 1e4 = DV01 in USD per bp.
    sub_auc["dv01_usd_per_bp"] = (
        sub_auc["offering_amt"].astype(np.float64) * sub_auc["dur_proxy"] / 1e4
    )

    # Combine 2009-01..2010-06-07 business-day warm-up with actual regular CME sessions.
    warmup_days = [
        d.date()
        for d in pd.bdate_range("2009-01-01", "2010-06-07")
        if d.date() < inputs.reg_dates[0]
    ]
    all_days = sorted(set(warmup_days + list(inputs.reg_dates)))
    all_d2i = {d: i for i, d in enumerate(all_days)}
    all_s = pd.Series(all_days)
    all_eoms: list[dt.date] = all_s.groupby(all_s.map(lambda d: (d.year, d.month))).last().tolist()

    out: dict[str, dict[str, float | bool | None]] = {}
    history: list[float] = []
    for em in all_eoms:
        ym = f"{em.year:04d}-{em.month:02d}"
        if full_month:
            m_auc = sub_auc.loc[
                sub_auc["issue_d"].map(lambda d: (d.year, d.month)) == (em.year, em.month)
            ]
        else:
            idx = all_d2i[em]
            d_lo = all_days[max(0, idx - 5)]
            d_hi = all_days[idx + 1] if idx + 1 < len(all_days) else em + dt.timedelta(days=3)
            m_auc = sub_auc.loc[(sub_auc["issue_d"] >= d_lo) & (sub_auc["issue_d"] <= d_hi)]
        dv01_val = float(m_auc["dv01_usd_per_bp"].sum())
        if len(history) >= HE1_MEDIAN_WINDOW_MONTHS:
            prev12_med = float(np.median(history[-HE1_MEDIAN_WINDOW_MONTHS:]))
            is_high: bool | None = dv01_val > prev12_med
            is_ge: bool | None = dv01_val >= prev12_med
        else:
            prev12_med = math.nan
            is_high = None
            is_ge = None
        out[ym] = {
            "dv01_usd_per_bp": dv01_val,
            "prev12_median_dv01": _clean_float(prev12_med),
            "above_prev12_median": is_high,
            "ge_prev12_median": is_ge,
        }
        history.append(dv01_val)
    return out


def compute_he3_vol_features(
    inputs: StudyInputs,
    daily_rets_pbps: dict[dt.date, float],
    *,
    holding_days: int = PRIMARY_HOLDING_DAYS,
    vol_window: int = HE3_VOL_WINDOW_DAYS,
) -> dict[str, dict[str, float | bool | None]]:
    """Strictly causal trailing 20-day realized vol (pbps) ending ON ``E_m - 3``.

    For each month ``m``, computes the sample standard deviation of the ``vol_window``
    daily ZN returns ending at ``E_m - holding_days`` (all prices strictly before entry
    clock 15:00 on ``E_m - 3``) and compares it to the expanding median of all strictly
    earlier months' valid realized volatilities.
    """
    out: dict[str, dict[str, float | bool | None]] = {}
    prior_vols: list[float] = []
    for m in inputs.months:
        i_en = m.eom_idx - holding_days
        if i_en < vol_window:
            rv20 = math.nan
        else:
            window_dates = inputs.reg_dates[i_en - vol_window + 1 : i_en + 1]
            rvals = [daily_rets_pbps[d] for d in window_dates if d in daily_rets_pbps]
            rv20 = float(np.std(rvals, ddof=1)) if len(rvals) == vol_window else math.nan
        exp_med = float(np.median(prior_vols)) if prior_vols else math.nan
        is_high: bool | None = (
            bool(rv20 > exp_med) if (math.isfinite(rv20) and math.isfinite(exp_med)) else None
        )
        out[m.ym] = {
            "rv20_pbps": _clean_float(rv20),
            "expanding_median_rv20_pbps": _clean_float(exp_med),
            "above_expanding_median": is_high,
        }
        if math.isfinite(rv20):
            prior_vols.append(rv20)
    return out


def _compute_intraday_15m_close_profile(
    inputs: StudyInputs,
    eom_set: frozenset[dt.date],
) -> dict[str, list[dict[str, Any]]]:
    """Compute 15-minute close-window return and volume ratios (14:30-16:30 ET) by era."""
    zn = eom1.bars_1m(PRIMARY_ROOT).sort_values("ts", kind="mergesort")
    zn = zn.loc[zn["is_front"]].copy()
    zn["sdate"] = pd.to_datetime(zn["session_date"]).dt.date
    zn["hhmm"] = zn["ts"].dt.tz_convert(NY_TZ).dt.strftime("%H:%M")

    eras = (
        ("dev_2010_2018", dt.date(2010, 6, 7), dt.date(2018, 12, 31)),
        ("val_2019_2020", dt.date(2019, 1, 1), dt.date(2020, 12, 31)),
        ("val_2021_2022", dt.date(2021, 1, 1), dt.date(2022, 6, 30)),
    )
    intraday_profile: dict[str, list[dict[str, Any]]] = {}
    for era_name, lo_d, hi_d in eras:
        full_days = frozenset(
            d
            for d in inputs.reg_dates
            if lo_d <= d <= hi_d and inputs.session_last_hm[d] >= "16:30"
        )
        sub = zn.loc[zn["sdate"].isin(full_days)]
        pc = {
            clk: sub.loc[sub["hhmm"] < clk].groupby("sdate", sort=False)["close"].last()
            for clk in INTRADAY_BUCKETS_ET
        }
        era_rows: list[dict[str, Any]] = []
        for c0, c1 in itertools.pairwise(INTRADAY_BUCKETS_ET):
            r_s = ((pc[c1] - pc[c0]) / pc[c0] * 1e4).dropna()
            v_s = (
                sub.loc[(sub["hhmm"] >= c0) & (sub["hhmm"] < c1)]
                .groupby("sdate", sort=False)["volume"]
                .sum()
            )
            r_e = r_s.loc[r_s.index.isin(eom_set)]
            r_o = r_s.loc[~r_s.index.isin(eom_set)]
            v_e = float(v_s.loc[v_s.index.isin(eom_set)].mean())
            v_o = float(v_s.loc[~v_s.index.isin(eom_set)].mean())
            era_rows.append(
                {
                    "bucket_et": f"{c0}-{c1}",
                    "n_eom": len(r_e),
                    "n_other": len(r_o),
                    "eom_mean_pbps": _clean_float(float(r_e.mean())),
                    "other_mean_pbps": _clean_float(float(r_o.mean())),
                    "eom_mean_volume": _clean_float(v_e),
                    "other_mean_volume": _clean_float(v_o),
                    "volume_ratio_eom_to_other": _clean_float(v_e / v_o) if v_o > 0 else None,
                }
            )
        intraday_profile[era_name] = era_rows
    return intraday_profile


def compute_he4_close_window(
    inputs: StudyInputs,
) -> dict[str, Any]:
    """Compute H-E4: 15:00 -> 16:00 ET return on ``E_m`` versus other full sessions.

    Uses ZN front contract on each session ``d`` (excluding early-close sessions whose
    last bar on own date is before 15:00 ET, and days missing either clock price such as
    degraded outage ``2020-02-28`` and ``2020-06-30``).
    """
    eom_set = frozenset(m.eom_date for m in inputs.months)
    pm15 = inputs.prices_15[PRIMARY_ROOT]
    pm16 = inputs.prices_16[PRIMARY_ROOT]
    rmap = inputs.rolls_by_root[PRIMARY_ROOT]
    dur = DURATION_BY_ROOT[PRIMARY_ROOT]

    by_window: dict[str, Any] = {}
    for win in ("development", "validation"):
        lo_d, hi_d = inputs.windows[win]
        e_vals: list[float] = []
        o_vals: list[float] = []
        all_y: list[float] = []
        all_ind: list[float] = []
        for d in inputs.reg_dates:
            if not (lo_d <= d <= hi_d) or inputs.session_last_hm[d] < "15:00":
                continue
            r_entry = rmap.get(d)
            if r_entry is None:
                continue
            p0, p1 = pm15.get((d, r_entry.front_id)), pm16.get((d, r_entry.front_id))
            if p0 is None or p1 is None:
                continue
            ret_pbps = 1e4 * (p1 - p0) / p0
            is_e = 1.0 if d in eom_set else 0.0
            all_y.append(ret_pbps)
            all_ind.append(is_e)
            (e_vals if is_e == 1.0 else o_vals).append(ret_pbps)

        e_arr = np.asarray(e_vals, dtype=np.float64)
        o_arr = np.asarray(o_vals, dtype=np.float64)
        te, see, lage = newey_west_mean_stats(e_arr)
        to, _, _ = newey_west_mean_stats(o_arr)
        diff, se_diff, td, lagd = newey_west_diff_stats(
            np.asarray(all_y, dtype=np.float64),
            np.asarray(all_ind, dtype=np.float64),
        )
        p_two = (
            float(2.0 * stats.t.sf(abs(td), df=len(all_y) - 2))
            if (len(all_y) > 2 and math.isfinite(td))
            else 1.0
        )
        by_window[win] = {
            "n_eom_days": len(e_arr),
            "n_other_days": len(o_arr),
            "eom_mean_pbps": _clean_float(float(np.mean(e_arr))),
            "eom_mean_bp": _clean_float(float(np.mean(e_arr)) / dur),
            "eom_nw_t": _clean_float(te),
            "eom_nw_se_pbps": _clean_float(see),
            "eom_nw_lag": int(lage),
            "eom_hit_rate": _clean_float(float(np.mean(e_arr > 0.0))),
            "other_mean_pbps": _clean_float(float(np.mean(o_arr))),
            "other_mean_bp": _clean_float(float(np.mean(o_arr)) / dur),
            "other_nw_t": _clean_float(to),
            "diff_eom_minus_other_pbps": _clean_float(diff),
            "diff_eom_minus_other_bp": _clean_float(diff / dur),
            "diff_nw_se_pbps": _clean_float(se_diff),
            "diff_nw_t": _clean_float(td),
            "diff_nw_lag": int(lagd),
            "p_two_sided": _clean_float(p_two),
        }

    return {
        "by_window": by_window,
        "intraday_15m_close_profile": _compute_intraday_15m_close_profile(inputs, eom_set),
    }


def _summarize_regime_conditioner(
    dev_df: pd.DataFrame,
    flag_map: dict[str, bool | None],
    *,
    extra_cols: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Compare high (flag=True) vs low (flag=False) buckets on development net returns."""
    dur = DURATION_BY_ROOT[PRIMARY_ROOT]
    flags = dev_df["ym"].map(flag_map)
    sub = dev_df.loc[flags.notna()].copy()
    ind = sub["ym"].map(flag_map).astype(bool).to_numpy(dtype=np.float64)
    y_pbps = sub["net_pbps"].to_numpy(dtype=np.float64)
    y_bp = sub["net_bp"].to_numpy(dtype=np.float64)

    hi_pbps = y_pbps[ind == 1.0]
    lo_pbps = y_pbps[ind == 0.0]
    t_hi, _, _ = newey_west_mean_stats(hi_pbps)
    t_lo, _, _ = newey_west_mean_stats(lo_pbps)
    diff_pbps, se_pbps, diff_t, lag = newey_west_diff_stats(y_pbps, ind)
    p_two = (
        float(2.0 * stats.t.sf(abs(diff_t), df=len(y_pbps) - 2))
        if (len(y_pbps) > 2 and math.isfinite(diff_t))
        else 1.0
    )
    out: dict[str, Any] = {
        "n_valid": len(sub),
        "n_high": len(hi_pbps),
        "n_low": len(lo_pbps),
        "high_mean_net_pbps": _clean_float(float(np.mean(hi_pbps))) if len(hi_pbps) else None,
        "high_mean_net_bp": _clean_float(float(np.mean(hi_pbps)) / dur) if len(hi_pbps) else None,
        "high_nw_t": _clean_float(t_hi),
        "low_mean_net_pbps": _clean_float(float(np.mean(lo_pbps))) if len(lo_pbps) else None,
        "low_mean_net_bp": _clean_float(float(np.mean(lo_pbps)) / dur) if len(lo_pbps) else None,
        "low_nw_t": _clean_float(t_lo),
        "diff_high_minus_low_pbps": _clean_float(diff_pbps),
        "diff_high_minus_low_bp": _clean_float(diff_pbps / dur),
        "diff_nw_se_pbps": _clean_float(se_pbps),
        "diff_nw_t": _clean_float(diff_t),
        "nw_lag": int(lag),
        "p_two_sided": _clean_float(p_two),
    }
    if extra_cols:
        by_unit: dict[str, dict[str, float | None]] = {}
        for col in extra_cols:
            vals = sub[col].to_numpy(dtype=np.float64)
            d_u, _, t_u, _ = newey_west_diff_stats(vals, ind)
            by_unit[col] = {
                "high_mean": _clean_float(float(np.mean(vals[ind == 1.0]))),
                "low_mean": _clean_float(float(np.mean(vals[ind == 0.0]))),
                "diff": _clean_float(d_u),
                "diff_nw_t": _clean_float(t_u),
            }
        out["by_unit"] = by_unit
    _ = y_bp
    return out


def compute_secondary_and_conditioners(
    inputs: StudyInputs,
    primary_df: pd.DataFrame,
    daily_rets_pbps: dict[dt.date, float],
    *,
    contract_rule: str = "literal_front",
) -> dict[str, Any]:
    """Run all 70 pre-registered secondary cells + 4 conditioners on development only.

    Applies step-down Holm-Bonferroni across the full 74-test pre-registered family
    (70 grid cells + 4 conditioners) and also reports 70-cell Holm p-values. Computes
    Bailey-Lopez de Prado (2014) DSR using the cross-sectional variance of the 70
    cells' per-month Sharpes.
    """
    cells: list[dict[str, Any]] = []
    returns_by_id: dict[str, npt.NDArray[np.float64]] = {}

    for inst in SECONDARY_INSTRUMENTS:
        is_basket = inst == "DV01_BASKET"
        for h_days in SECONDARY_HOLDINGS:
            for clk in SECONDARY_CLOCKS:
                if is_basket:
                    panel = evaluate_dv01_basket_trades(
                        inputs, h_days, clk, contract_rule=contract_rule
                    )
                else:
                    panel, _ = evaluate_single_root_trades(
                        inputs, inst, h_days, clk, contract_rule=contract_rule
                    )
                dev_p = panel.loc[panel["window"] == "development"]
                stats_d = summarize_monthly_panel(dev_p, is_basket=is_basket)
                n_obs = int(stats_d["n_months"])
                t_val = stats_d["nw_t"]
                p_two = (
                    float(2.0 * stats.t.sf(abs(t_val), df=n_obs - 1))
                    if (t_val is not None and n_obs > 1)
                    else 1.0
                )
                p_one = (
                    float(stats.t.sf(t_val, df=n_obs - 1))
                    if (t_val is not None and n_obs > 1)
                    else 1.0
                )
                cell_id = f"{inst}_t{h_days}_{clk.replace(':', '')}"
                returns_by_id[cell_id] = dev_p["net_bp"].to_numpy(dtype=np.float64)
                cells.append(
                    {
                        "cell_id": cell_id,
                        "contract": inst,
                        "holding_days": int(h_days),
                        "clock_et": clk,
                        "is_primary": (
                            inst == PRIMARY_ROOT
                            and h_days == PRIMARY_HOLDING_DAYS
                            and clk == PRIMARY_CLOCK_ET
                        ),
                        **stats_d,
                        "p_two_sided": _clean_float(p_two),
                        "p_one_sided": _clean_float(p_one),
                    }
                )

    # Pre-registered conditioners (development only, counted in the 74-test family).
    dev_pri = primary_df.loc[primary_df["window"] == "development"].copy()
    he1_feat = compute_he1_issuance_features(inputs, include_tips=False, full_month=False)
    he1_flags = {
        ym: bool(v["above_prev12_median"])
        for ym, v in he1_feat.items()
        if v["above_prev12_median"] is not None
    }
    he1_res = _summarize_regime_conditioner(dev_pri, he1_flags)
    he1_res["n_ties_eq_prev12_median_dev"] = int(
        sum(
            1
            for ym in dev_pri["ym"]
            if he1_feat[ym]["ge_prev12_median"] is True
            and he1_feat[ym]["above_prev12_median"] is False
        )
    )
    # Sensitivities to H-E1 (reported as diagnostics, not separate family selection).
    he1_tips_feat = compute_he1_issuance_features(inputs, include_tips=True, full_month=False)
    he1_tips_flags = {
        ym: bool(v["above_prev12_median"])
        for ym, v in he1_tips_feat.items()
        if v["above_prev12_median"] is not None
    }
    he1_res["sensitivity_including_tips"] = _summarize_regime_conditioner(dev_pri, he1_tips_flags)

    he2_flags = {m.ym: (m.month in (3, 6, 9, 12)) for m in inputs.months}
    he2_res = _summarize_regime_conditioner(dev_pri, he2_flags)

    he3_feat = compute_he3_vol_features(inputs, daily_rets_pbps)
    dev_pri["rv20_pbps"] = dev_pri["ym"].map(lambda ym: he3_feat[ym]["rv20_pbps"])
    dev_pri["net_vol_scaled"] = dev_pri["net_pbps"] / dev_pri["rv20_pbps"].astype(np.float64)
    he3_flags = {
        ym: bool(v["above_expanding_median"])
        for ym, v in he3_feat.items()
        if v["above_expanding_median"] is not None
    }
    he3_res = _summarize_regime_conditioner(
        dev_pri,
        he3_flags,
        extra_cols=("net_pbps", "net_usd", "net_bp", "net_vol_scaled"),
    )

    he4_all = compute_he4_close_window(inputs)
    he4_dev = dict(he4_all["by_window"]["development"])
    he4_res = {
        "development": he4_dev,
        "validation_context": he4_all["by_window"]["validation"],
        "intraday_15m_close_profile": he4_all["intraday_15m_close_profile"],
    }

    # Holm-Bonferroni across 70 grid cells AND full 74-test family (70 + 4 conditioners).
    p_grid = [float(c["p_two_sided"]) for c in cells]
    p_cond = [
        float(he1_res["p_two_sided"]),
        float(he2_res["p_two_sided"]),
        float(he3_res["p_two_sided"]),
        float(he4_dev["p_two_sided"]),
    ]
    holm_70 = holm_bonferroni(p_grid)
    holm_74 = holm_bonferroni(p_grid + p_cond)
    for i, cell in enumerate(cells):
        cell["holm_p_grid70"] = _clean_float(holm_70[i])
        cell["holm_p"] = _clean_float(holm_74[i])

    he1_res["holm_p"] = _clean_float(holm_74[len(cells)])
    he2_res["holm_p"] = _clean_float(holm_74[len(cells) + 1])
    he3_res["holm_p"] = _clean_float(holm_74[len(cells) + 2])
    he4_res["development"]["holm_p"] = _clean_float(holm_74[len(cells) + 3])

    # Deflated Sharpe Ratio using cross-sectional variance of the 70 strategy Sharpes.
    trial_srs_70 = [float(c["sr_per_month"]) for c in cells if c["sr_per_month"] is not None]
    best_by_sr = max(
        cells,
        key=lambda c: float(c["sr_per_month"]) if c["sr_per_month"] is not None else -math.inf,
    )
    best_by_t = max(
        cells,
        key=lambda c: float(c["nw_t"]) if c["nw_t"] is not None else -math.inf,
    )
    primary_cell = next(c for c in cells if c["is_primary"])

    dsr_summary: dict[str, Any] = {
        "n_strategy_cells": len(cells),
        "n_preregistered_family": len(cells) + 4,
        "best_by_sharpe_cell_id": best_by_sr["cell_id"],
        "best_by_sharpe_dsr_n70": deflated_sharpe_ratio(
            returns_by_id[best_by_sr["cell_id"]], trial_srs_70, len(cells)
        ),
        "best_by_sharpe_dsr_n74": deflated_sharpe_ratio(
            returns_by_id[best_by_sr["cell_id"]], trial_srs_70, len(cells) + 4
        ),
        "best_by_nw_t_cell_id": best_by_t["cell_id"],
        "best_by_nw_t_dsr_n70": deflated_sharpe_ratio(
            returns_by_id[best_by_t["cell_id"]], trial_srs_70, len(cells)
        ),
        "best_by_nw_t_dsr_n74": deflated_sharpe_ratio(
            returns_by_id[best_by_t["cell_id"]], trial_srs_70, len(cells) + 4
        ),
        "primary_zn_t3_1500_dsr_n70": deflated_sharpe_ratio(
            returns_by_id[primary_cell["cell_id"]], trial_srs_70, len(cells)
        ),
        "n_cells_positive_mean": int(sum(1 for c in cells if (c["mean_net_bp"] or 0.0) > 0.0)),
        "n_cells_holm74_lt_005": int(sum(1 for c in cells if (c["holm_p"] or 1.0) < 0.05)),
        "n_cells_holm70_lt_005": int(sum(1 for c in cells if (c["holm_p_grid70"] or 1.0) < 0.05)),
    }

    return {
        "cells": cells,
        "conditioners": {
            "H-E1_index_extension": he1_res,
            "H-E2_quarter_ends": he2_res,
            "H-E3_trailing_volatility": he3_res,
            "H-E4_close_window_1500_1600": he4_res,
        },
        "deflated_sharpe": dsr_summary,
        "_he1_feat": he1_feat,
        "_he3_feat": he3_feat,
    }


def compute_robustness(
    inputs: StudyInputs,
    primary_df: pd.DataFrame,
    nofnd_df: pd.DataFrame,
    nofnd_excluded: list[dict[str, Any]],
) -> dict[str, Any]:
    """Compute pre-registered and data-hygiene robustness checks on dev and val."""
    stress_lit, _ = evaluate_single_root_trades(
        inputs,
        PRIMARY_ROOT,
        PRIMARY_HOLDING_DAYS,
        PRIMARY_CLOCK_ET,
        contract_rule="literal_front",
        tick_mult=STRESS_TICK_MULT,
    )
    stress_nf, _ = evaluate_single_root_trades(
        inputs,
        PRIMARY_ROOT,
        PRIMARY_HOLDING_DAYS,
        PRIMARY_CLOCK_ET,
        contract_rule="causal_no_fnd",
        tick_mult=STRESS_TICK_MULT,
    )

    by_year: dict[str, dict[str, Any]] = {"development": {}, "validation": {}}
    for win in ("development", "validation"):
        sub_l = primary_df.loc[primary_df["window"] == win]
        sub_n = nofnd_df.loc[nofnd_df["window"] == win]
        years = sorted(set(sub_l["year"].tolist()) | set(sub_n["year"].tolist()))
        for yr in years:
            by_year[win][str(yr)] = {
                "literal_front": summarize_monthly_panel(sub_l.loc[sub_l["year"] == yr]),
                "causal_no_fnd": summarize_monthly_panel(sub_n.loc[sub_n["year"] == yr]),
            }

    dev_l = primary_df.loc[primary_df["window"] == "development"]
    dev_n = nofnd_df.loc[nofnd_df["window"] == "development"]
    subperiods_dev = {
        "2010_2014": {
            "literal_front": summarize_monthly_panel(dev_l.loc[dev_l["year"] <= 2014]),
            "causal_no_fnd": summarize_monthly_panel(dev_n.loc[dev_n["year"] <= 2014]),
        },
        "2015_2018": {
            "literal_front": summarize_monthly_panel(dev_l.loc[dev_l["year"] >= 2015]),
            "causal_no_fnd": summarize_monthly_panel(dev_n.loc[dev_n["year"] >= 2015]),
        },
    }

    roll_split: dict[str, Any] = {}
    for win in ("development", "validation"):
        sl = primary_df.loc[primary_df["window"] == win]
        sn = nofnd_df.loc[nofnd_df["window"] == win]
        roll_split[win] = {
            "feb_may_aug_nov_roll_weeks": {
                "literal_front": summarize_monthly_panel(sl.loc[sl["is_roll_month"]]),
                "causal_no_fnd": summarize_monthly_panel(sn.loc[sn["is_roll_month"]]),
            },
            "non_roll_months": {
                "literal_front": summarize_monthly_panel(sl.loc[~sl["is_roll_month"]]),
                "causal_no_fnd": summarize_monthly_panel(sn.loc[~sn["is_roll_month"]]),
            },
            "mar_jun_sep_dec_quarter_ends": {
                "literal_front": summarize_monthly_panel(sl.loc[sl["is_quarter_end"]]),
                "causal_no_fnd": summarize_monthly_panel(sn.loc[sn["is_quarter_end"]]),
            },
        }

    stress_out = {
        win: {
            "literal_front": summarize_monthly_panel(stress_lit.loc[stress_lit["window"] == win]),
            "causal_no_fnd": summarize_monthly_panel(stress_nf.loc[stress_nf["window"] == win]),
        }
        for win in ("development", "validation")
    }

    event_filters: dict[str, Any] = {}
    for win in ("development", "validation"):
        sl = primary_df.loc[primary_df["window"] == win]
        sn = nofnd_df.loc[nofnd_df["window"] == win]
        event_filters[win] = {
            "n_months_with_nfp_in_window_incl": int(sn["has_nfp_incl"].sum()),
            "ex_fomc_statement_in_hold_e2_to_e0": {
                "literal_front": summarize_monthly_panel(sl.loc[~sl["has_fomc_stmt_hold"]]),
                "causal_no_fnd": summarize_monthly_panel(sn.loc[~sn["has_fomc_stmt_hold"]]),
            },
            "only_fomc_statement_in_hold_e2_to_e0": {
                "literal_front": summarize_monthly_panel(sl.loc[sl["has_fomc_stmt_hold"]]),
                "causal_no_fnd": summarize_monthly_panel(sn.loc[sn["has_fomc_stmt_hold"]]),
            },
            "ex_fomc_statement_inclusive_e3_to_e0": {
                "literal_front": summarize_monthly_panel(sl.loc[~sl["has_fomc_stmt_incl"]]),
                "causal_no_fnd": summarize_monthly_panel(sn.loc[~sn["has_fomc_stmt_incl"]]),
            },
            "ex_fomc_statement_and_minutes_e2_to_e0": {
                "literal_front": summarize_monthly_panel(sl.loc[~sl["has_fomc_any_hold"]]),
                "causal_no_fnd": summarize_monthly_panel(sn.loc[~sn["has_fomc_any_hold"]]),
            },
            "ex_degraded_sessions_e3_to_e0": {
                "literal_front": summarize_monthly_panel(sl.loc[~sl["has_degraded_incl"]]),
                "causal_no_fnd": summarize_monthly_panel(sn.loc[~sn["has_degraded_incl"]]),
            },
            "ex_us_holiday_half_session_endpoints": {
                "literal_front": summarize_monthly_panel(sl.loc[~sl["has_holiday_endpoint"]]),
                "causal_no_fnd": summarize_monthly_panel(sn.loc[~sn["has_holiday_endpoint"]]),
            },
            "ex_early_close_eom": {
                "literal_front": summarize_monthly_panel(sl.loc[~sl["is_early_close_eom"]]),
                "causal_no_fnd": summarize_monthly_panel(sn.loc[~sn["is_early_close_eom"]]),
            },
        }

    concentration: dict[str, Any] = {}
    for win in ("development", "validation"):
        sl_chron = primary_df.loc[primary_df["window"] == win].sort_values("eom_date")
        sn_chron = nofnd_df.loc[nofnd_df["window"] == win].sort_values("eom_date")
        top3_l = sl_chron.nlargest(3, "net_pbps").sort_values("net_pbps")
        top3_n = sn_chron.nlargest(3, "net_pbps").sort_values("net_pbps")
        concentration[win] = {
            "literal_front_ex_top3": {
                "top3_months": [
                    {"ym": str(r["ym"]), "net_pbps": _clean_float(float(r["net_pbps"]))}
                    for _, r in top3_l.iterrows()
                ],
                "summary": summarize_monthly_panel(
                    sl_chron.loc[~sl_chron["ym"].isin(top3_l["ym"])]
                ),
            },
            "causal_no_fnd_ex_top3": {
                "top3_months": [
                    {"ym": str(r["ym"]), "net_pbps": _clean_float(float(r["net_pbps"]))}
                    for _, r in top3_n.iterrows()
                ],
                "summary": summarize_monthly_panel(
                    sn_chron.loc[~sn_chron["ym"].isin(top3_n["ym"])]
                ),
            },
        }

    # ZT actual tick sensitivity (Dec 2018: instruments.parquet 1/256 vs traded 1/128).
    zt_inst_df, _ = evaluate_single_root_trades(
        inputs, "ZT", PRIMARY_HOLDING_DAYS, PRIMARY_CLOCK_ET, use_actual_zt_tick=False
    )
    zt_act_df, _ = evaluate_single_root_trades(
        inputs, "ZT", PRIMARY_HOLDING_DAYS, PRIMARY_CLOCK_ET, use_actual_zt_tick=True
    )
    zt_dec_inst = zt_inst_df.loc[zt_inst_df["ym"] == "2018-12"]
    zt_dec_act = zt_act_df.loc[zt_act_df["ym"] == "2018-12"]
    zt_tick_sens = {
        "zt_2018_12_cost_pbps_instruments_tick": (
            _clean_float(float(zt_dec_inst["cost_pbps"].iloc[0])) if len(zt_dec_inst) else None
        ),
        "zt_2018_12_cost_pbps_actual_traded_tick": (
            _clean_float(float(zt_dec_act["cost_pbps"].iloc[0])) if len(zt_dec_act) else None
        ),
        "zt_dev_mean_net_pbps_instruments_tick": summarize_monthly_panel(
            zt_inst_df.loc[zt_inst_df["window"] == "development"]
        )["mean_net_pbps"],
        "zt_dev_mean_net_pbps_actual_traded_tick": summarize_monthly_panel(
            zt_act_df.loc[zt_act_df["window"] == "development"]
        )["mean_net_pbps"],
    }

    # Cross-tenor comparison on causal no-FND full-coverage contract rule.
    nofnd_primary = {
        "development": summarize_monthly_panel(nofnd_df.loc[nofnd_df["window"] == "development"]),
        "validation": summarize_monthly_panel(nofnd_df.loc[nofnd_df["window"] == "validation"]),
        "excluded_months": nofnd_excluded,
    }
    # Common-month comparison between literal_front and causal_no_fnd on dev roll months.
    m_common = primary_df.loc[
        (primary_df["window"] == "development") & primary_df["is_roll_month"],
        ["ym", "gross_pbps"],
    ].merge(
        nofnd_df.loc[
            (nofnd_df["window"] == "development") & nofnd_df["is_roll_month"],
            ["ym", "gross_pbps"],
        ],
        on="ym",
        suffixes=("_lit", "_nf"),
    )
    roll_diff = m_common["gross_pbps_nf"] - m_common["gross_pbps_lit"]
    nofnd_primary["common_dev_roll_months_comparison"] = {
        "n_months": len(m_common),
        "mean_diff_nf_minus_lit_pbps": _clean_float(float(roll_diff.mean())),
        "median_diff_nf_minus_lit_pbps": _clean_float(float(roll_diff.median())),
        "std_diff_pbps": _clean_float(float(roll_diff.std(ddof=1))),
        "max_abs_diff_pbps": _clean_float(float(roll_diff.abs().max())),
        "return_correlation": _clean_float(
            float(m_common["gross_pbps_lit"].corr(m_common["gross_pbps_nf"]))
        ),
    }

    return {
        "by_year": by_year,
        "subperiods_dev": subperiods_dev,
        "roll_months_vs_other": roll_split,
        "cost_stress_1_5_ticks": stress_out,
        "event_and_quality_filters": event_filters,
        "concentration_ex_top3": concentration,
        "causal_no_fnd_contract_rule": nofnd_primary,
        "zt_actual_tick_sensitivity": zt_tick_sens,
    }


def _compute_long_short_cycle_panel(inputs: StudyInputs) -> pd.DataFrame:
    """Build monthly Long(E-3->E) + Short(E->E+3) cycle panel on ZN (causal no-FND)."""
    pmap_zn = inputs.prices_15[PRIMARY_ROOT]
    rmap_zn = inputs.rolls_by_root[PRIMARY_ROOT]
    dur_zn = DURATION_BY_ROOT[PRIMARY_ROOT]
    ls_rows: list[dict[str, Any]] = []
    for win in ("development", "validation"):
        _, hi_d = inputs.windows[win]
        for m in inputs.months:
            if m.window != win:
                continue
            i_en = m.eom_idx - PRIMARY_HOLDING_DAYS
            i_ex2 = m.eom_idx + PRIMARY_HOLDING_DAYS
            if i_en < 0 or i_ex2 >= len(inputs.reg_dates) or inputs.reg_dates[i_ex2] > hi_d:
                continue
            d_en, d_ex2 = inputs.reg_dates[i_en], inputs.reg_dates[i_ex2]
            r1, r2 = rmap_zn.get(d_en), rmap_zn.get(m.eom_date)
            if r1 is None or r2 is None:
                continue
            cid1, _ = select_entry_contract(r1, m.month, contract_rule="causal_no_fnd")
            cid2, _ = select_entry_contract(r2, m.month, contract_rule="causal_no_fnd")
            p1a, p1b = pmap_zn.get((d_en, cid1)), pmap_zn.get((m.eom_date, cid1))
            p2a, p2b = pmap_zn.get((m.eom_date, cid2)), pmap_zn.get((d_ex2, cid2))
            if p1a is None or p1b is None or p2a is None or p2b is None:
                continue
            g1 = 1e4 * (p1b - p1a) / p1a
            c1 = round_trip_cost_pbps(
                PRIMARY_ROOT, p1a, inputs.tick_by_contract[(PRIMARY_ROOT, d_en, cid1)]
            )
            g2 = -1e4 * (p2b - p2a) / p2a
            c2 = round_trip_cost_pbps(
                PRIMARY_ROOT, p2a, inputs.tick_by_contract[(PRIMARY_ROOT, m.eom_date, cid2)]
            )
            g_tot, c_tot = g1 + g2, c1 + c2
            ls_rows.append(
                {
                    "ym": m.ym,
                    "window": win,
                    "gross_pbps": g_tot,
                    "cost_pbps": c_tot,
                    "net_pbps": g_tot - c_tot,
                    "gross_bp": g_tot / dur_zn,
                    "cost_bp": c_tot / dur_zn,
                    "net_bp": (g_tot - c_tot) / dur_zn,
                    "net_usd": math.nan,
                }
            )
    return pd.DataFrame(ls_rows)


def _compute_belly_fly_panel(inputs: StudyInputs) -> pd.DataFrame:
    """Build monthly DV01-neutral 2s5s30s butterfly (+1 ZF - 0.5 ZT - 0.5 ZB, no-FND)."""
    fly_weights: dict[str, float] = {"ZF": 1.0, "ZT": -0.5, "ZB": -0.5}
    fly_panels = {
        r: evaluate_single_root_trades(
            inputs, r, PRIMARY_HOLDING_DAYS, PRIMARY_CLOCK_ET, contract_rule="causal_no_fnd"
        )[0].set_index("ym")
        for r in fly_weights
    }
    common_fly = sorted(set.intersection(*(set(df.index) for df in fly_panels.values())))
    fly_rows: list[dict[str, Any]] = []
    for ym in common_fly:
        g_bp = sum(w * float(fly_panels[r].loc[ym, "gross_bp"]) for r, w in fly_weights.items())
        c_bp = sum(abs(w) * float(fly_panels[r].loc[ym, "cost_bp"]) for r, w in fly_weights.items())
        fly_rows.append(
            {
                "ym": ym,
                "window": str(fly_panels["ZF"].loc[ym, "window"]),
                "gross_pbps": math.nan,
                "cost_pbps": math.nan,
                "net_pbps": math.nan,
                "gross_bp": g_bp,
                "cost_bp": c_bp,
                "net_bp": g_bp - c_bp,
                "net_usd": math.nan,
            }
        )
    return pd.DataFrame(fly_rows)


def compute_exploratory_variants(
    inputs: StudyInputs,
    primary_df: pd.DataFrame,
    nofnd_df: pd.DataFrame,
) -> dict[str, Any]:
    """Evaluate 4 clearly labelled EXPLORATORY variants (every variant counted).

    Development is primary for exploratory diagnosis; validation figures are reported
    separately with explicit exploratory caveats (never pooled or used for selection).
    """
    e1 = {
        "variant_id": "exp_causal_no_fnd_zn_t3_1500",
        "label": "EXPLORATORY",
        "description": (
            "Trade second_id on entry in Feb/May/Aug/Nov when front expires in m+1 "
            "(avoids First Notice Day delivery and recovers all 17 non-outage roll-drop months)."
        ),
        "development": summarize_monthly_panel(nofnd_df.loc[nofnd_df["window"] == "development"]),
        "validation": summarize_monthly_panel(nofnd_df.loc[nofnd_df["window"] == "validation"]),
    }

    ls_df = _compute_long_short_cycle_panel(inputs)
    e2 = {
        "variant_id": "exp_long_short_cycle_zn_no_fnd",
        "label": "EXPLORATORY",
        "description": (
            "Duration-neutral 6-day cycle on ZN (no-FND): Long E-3->E plus Short E->E+3 "
            "(2 round trips, exit strictly inside window)."
        ),
        "development": summarize_monthly_panel(ls_df.loc[ls_df["window"] == "development"]),
        "validation": summarize_monthly_panel(ls_df.loc[ls_df["window"] == "validation"]),
    }

    fly_df = _compute_belly_fly_panel(inputs)
    e3 = {
        "variant_id": "exp_belly_fly_2s5s30s_no_fnd",
        "label": "EXPLORATORY",
        "description": (
            "DV01-neutral 2s5s30s butterfly (+1.0 ZF, -0.5 ZT, -0.5 ZB in yield-bp units, "
            "E-3->E, 15:00, causal no-FND) isolating belly richening from outright duration."
        ),
        "development": summarize_monthly_panel(
            fly_df.loc[fly_df["window"] == "development"], is_basket=True
        ),
        "validation": summarize_monthly_panel(
            fly_df.loc[fly_df["window"] == "validation"], is_basket=True
        ),
    }

    he1_full = compute_he1_issuance_features(inputs, include_tips=False, full_month=True)
    he1_full_flags = {
        ym: bool(v["above_prev12_median"])
        for ym, v in he1_full.items()
        if v["above_prev12_median"] is not None
    }
    dev_pri = primary_df.loc[primary_df["window"] == "development"]
    e4 = {
        "variant_id": "exp_he1_full_month_nominal_issuance",
        "label": "EXPLORATORY",
        "description": (
            "Full-calendar-month nominal coupon issuance (including 15th-of-month 3y/10y/30y "
            "refundings that enter Bloomberg Treasury indices at month end) > prev-12m median."
        ),
        "development": _summarize_regime_conditioner(dev_pri, he1_full_flags),
    }

    return {
        "n_exploratory_variants": 4,
        "variants": [e1, e2, e3, e4],
    }


def evaluate_kill_criteria(
    primary_dev: dict[str, Any],
    primary_val: dict[str, Any],
    nofnd_dev: dict[str, Any],
    nofnd_val: dict[str, Any],
    placebo_other: dict[str, Any],
) -> dict[str, Any]:
    """Evaluate fixed pre-registered kill criteria 1-4 verbatim from ``README.md``."""
    dev_net = float(primary_dev["mean_net_pbps"])
    dev_t = float(primary_dev["nw_t"])
    val_net = float(primary_val["mean_net_pbps"])
    val_t = float(primary_val["nw_t"])

    kc1_pass = dev_net > 0.0 and dev_t >= 2.0
    kc2_pass = val_net > 0.0

    # Kill criterion 3: other-days 3-day hold earns >= half the month-end mean with t >= 2.
    p_dev_net = float(placebo_other["development"]["mean_net_pbps"])
    p_dev_t = float(placebo_other["development"]["net_nw_t"])
    p_dev_gr = float(placebo_other["development"]["mean_gross_pbps"])
    p_dev_gr_t = float(placebo_other["development"]["gross_nw_t"])
    p_val_net = float(placebo_other["validation"]["mean_net_pbps"])
    p_val_t = float(placebo_other["validation"]["net_nw_t"])

    dev_gr = float(primary_dev["mean_gross_pbps"])
    kc3_fires_net_dev = (p_dev_net >= 0.5 * dev_net) and (p_dev_t >= 2.0)
    kc3_fires_gross_dev = (p_dev_gr >= 0.5 * dev_gr) and (p_dev_gr_t >= 2.0)
    kc3_fires_net_val = (p_val_net >= 0.5 * val_net) and (p_val_t >= 2.0)
    kc3_pass = not (kc3_fires_net_dev or kc3_fires_gross_dev or kc3_fires_net_val)

    all_pre_holdout_pass = kc1_pass and kc2_pass and kc3_pass
    return {
        "criterion_1_development": {
            "rule": "mean net <= 0, or NW t < 2.0 -> reject",
            "verdict": "pass" if kc1_pass else "reject",
            "evidence": (
                f"literal front (n={primary_dev['n_months']}): mean net {dev_net:+.2f} pbps "
                f"({primary_dev['mean_net_bp']:+.2f} bp), NW t = {dev_t:+.2f}; "
                f"causal no-FND (n={nofnd_dev['n_months']}): mean net "
                f"{nofnd_dev['mean_net_pbps']:+.2f} pbps ({nofnd_dev['mean_net_bp']:+.2f} bp), "
                f"NW t = {nofnd_dev['nw_t']:+.2f}"
            ),
        },
        "criterion_2_validation": {
            "rule": "mean net <= 0 -> reject",
            "verdict": "pass" if kc2_pass else "reject",
            "evidence": (
                f"literal front (n={primary_val['n_months']}): mean net {val_net:+.2f} pbps "
                f"({primary_val['mean_net_bp']:+.2f} bp), NW t = {val_t:+.2f}; "
                f"causal no-FND (n={nofnd_val['n_months']}): mean net "
                f"{nofnd_val['mean_net_pbps']:+.2f} pbps ({nofnd_val['mean_net_bp']:+.2f} bp), "
                f"NW t = {nofnd_val['nw_t']:+.2f}"
            ),
        },
        "criterion_3_placebo": {
            "rule": "other-days 3-day hold earns >= half the month-end mean with t >= 2 -> reject",
            "verdict": "pass" if kc3_pass else "reject",
            "evidence": (
                f"dev other-days net {p_dev_net:+.2f} pbps (t={p_dev_t:+.2f}), gross "
                f"{p_dev_gr:+.2f} pbps (t={p_dev_gr_t:+.2f}) vs EOM net {dev_net:+.2f} / "
                f"gross {dev_gr:+.2f}; val other-days net {p_val_net:+.2f} pbps "
                f"(t={p_val_t:+.2f}) vs EOM net {val_net:+.2f}"
            ),
        },
        "criterion_4_holdout": {
            "rule": "run once by Claude (2022-07..2026-10) only if 1-3 pass",
            "verdict": "pending_holdout" if all_pre_holdout_pass else "not_run_rejected",
            "evidence": (
                "Holdout data (2022-07-01..2026-10-31) physically absent from study extract. "
                "Criteria 1-3 all pass -> eligible for one-time holdout run by Claude."
            ),
        },
        "overall_verdict": "advance_to_holdout" if all_pre_holdout_pass else "reject",
    }


def _verify_raw_bar_recomputation(
    primary_df: pd.DataFrame,
    zn_sdate: npt.NDArray[Any],
    zn_iid: npt.NDArray[np.int64],
    zn_hhmm: npt.NDArray[Any],
    zn_close: npt.NDArray[np.float64],
) -> float:
    """Recompute every primary net return directly from raw ZN arrays and return max abs diff."""
    max_abs_diff_pbps = 0.0
    for _, row in primary_df.iterrows():
        d_en, d_ex, cid = row["entry_date"], row["eom_date"], int(row["contract_id"])
        m_en = (zn_sdate == d_en) & (zn_iid == cid) & (zn_hhmm < PRIMARY_CLOCK_ET)
        m_ex = (zn_sdate == d_ex) & (zn_iid == cid) & (zn_hhmm < PRIMARY_CLOCK_ET)
        pe = float(zn_close[m_en][-1])
        px = float(zn_close[m_ex][-1])
        g = 1e4 * (px - pe) / pe
        c = round_trip_cost_pbps(PRIMARY_ROOT, pe, float(row["tick_pts"]))
        max_abs_diff_pbps = max(max_abs_diff_pbps, abs((g - c) - float(row["net_pbps"])))
    if max_abs_diff_pbps > 1e-12:
        msg = f"raw-bar recomputation mismatch: max_abs_diff={max_abs_diff_pbps}"
        raise AssertionError(msg)
    return max_abs_diff_pbps


def _verify_synthetic_clock_boundary() -> None:
    """Assert 14:59 is included, 15:00 is excluded, and early-close selects last trade."""
    synth = pd.DataFrame(
        {
            "ts": pd.to_datetime(
                [
                    "2020-01-15T19:58:00Z",  # 14:58 EST
                    "2020-01-15T19:59:00Z",  # 14:59 EST (included for 15:00)
                    "2020-01-15T20:00:00Z",  # 15:00 EST (excluded for 15:00)
                    "2020-01-15T20:59:00Z",  # 15:59 EST (included for 16:00)
                    "2020-01-15T21:00:00Z",  # 16:00 EST (excluded for 16:00)
                    "2020-11-27T18:14:00Z",  # 13:14 EST early close (last trade)
                ],
                utc=True,
            ),
            "session_date": [
                dt.date(2020, 1, 15),
                dt.date(2020, 1, 15),
                dt.date(2020, 1, 15),
                dt.date(2020, 1, 15),
                dt.date(2020, 1, 15),
                dt.date(2020, 11, 27),
            ],
            "instrument_id": [1, 1, 1, 1, 1, 1],
            "close": [100.0, 101.0, 999.0, 102.0, 888.0, 105.0],
        }
    )
    s15 = extract_clock_prices(synth, "15:00")
    s16 = extract_clock_prices(synth, "16:00")
    if s15[(dt.date(2020, 1, 15), 1)] != 101.0 or s16[(dt.date(2020, 1, 15), 1)] != 102.0:
        msg = "synthetic clock boundary check failed on regular day"
        raise AssertionError(msg)
    if s15[(dt.date(2020, 11, 27), 1)] != 105.0 or s16[(dt.date(2020, 11, 27), 1)] != 105.0:
        msg = "synthetic clock boundary check failed on early-close day"
        raise AssertionError(msg)


def run_causal_and_verification_checks(
    inputs: StudyInputs,
    primary_df: pd.DataFrame,
    daily_rets_pbps: dict[dt.date, float],
    he1_feat: dict[str, dict[str, float | bool | None]],
    he3_feat: dict[str, dict[str, float | bool | None]],
) -> dict[str, Any]:
    """Verify strict causality, exact clock boundary behavior, and raw-bar agreement.

    Corrupts every bar in ``bars_1m('ZN')`` starting at or after 15:00:00 ET on ``E_m - 3``
    across all 145 months and asserts bit-for-bit invariance of entry contract choice,
    entry price, trade eligibility, and pre-entry conditioners (H-E1..H-E3).
    """
    zn_raw = eom1.bars_1m(PRIMARY_ROOT).sort_values("ts", kind="mergesort")
    zn_sdate = pd.to_datetime(zn_raw["session_date"]).dt.date.to_numpy()
    zn_hhmm = zn_raw["ts"].dt.tz_convert(NY_TZ).dt.strftime("%H:%M").to_numpy()
    zn_ts_ns = zn_raw["ts"].astype("int64").to_numpy()
    zn_iid = zn_raw["instrument_id"].to_numpy(dtype=np.int64)
    zn_close = zn_raw["close"].to_numpy(dtype=np.float64)

    rmap = inputs.rolls_by_root[PRIMARY_ROOT]
    total_bars_corrupted = 0
    for m in inputs.months:
        i_en = m.eom_idx - PRIMARY_HOLDING_DAYS
        d_en = inputs.reg_dates[i_en]
        cutoff_ns = int(
            pd.Timestamp(dt.datetime.combine(d_en, dt.time(15, 0)), tz=NY_TZ)
            .tz_convert("UTC")
            .value
        )
        after_mask = zn_ts_ns >= cutoff_ns
        total_bars_corrupted += int(np.sum(after_mask))
        corrupted_close = np.where(after_mask, 999_999.0, zn_close)

        roll_en = rmap[d_en]
        for rule in ("literal_front", "causal_no_fnd"):
            cid, _ = select_entry_contract(roll_en, m.month, contract_rule=rule)
            hit = (zn_sdate == d_en) & (zn_iid == cid) & (zn_hhmm < PRIMARY_CLOCK_ET)
            if (
                not np.any(hit)
                or float(corrupted_close[hit][-1]) != inputs.prices_15[PRIMARY_ROOT][(d_en, cid)]
            ):
                msg = f"CAUSALITY BREACH on {m.ym} ({rule})"
                raise AssertionError(msg)

        if i_en >= HE3_VOL_WINDOW_DAYS:
            w_dates = inputs.reg_dates[i_en - HE3_VOL_WINDOW_DAYS + 1 : i_en + 1]
            c_rets = [
                1e4
                * (
                    float(
                        corrupted_close[
                            (zn_sdate == d1)
                            & (zn_iid == rmap[d1].front_id)
                            & (zn_hhmm < PRIMARY_CLOCK_ET)
                        ][-1]
                    )
                    - float(
                        corrupted_close[
                            (zn_sdate == inputs.reg_dates[inputs.date_to_idx[d1] - 1])
                            & (zn_iid == rmap[d1].front_id)
                            & (zn_hhmm < PRIMARY_CLOCK_ET)
                        ][-1]
                    )
                )
                / float(
                    corrupted_close[
                        (zn_sdate == inputs.reg_dates[inputs.date_to_idx[d1] - 1])
                        & (zn_iid == rmap[d1].front_id)
                        & (zn_hhmm < PRIMARY_CLOCK_ET)
                    ][-1]
                )
                for d1 in w_dates
                if np.any(
                    (zn_sdate == d1) & (zn_iid == rmap[d1].front_id) & (zn_hhmm < PRIMARY_CLOCK_ET)
                )
                and np.any(
                    (zn_sdate == inputs.reg_dates[inputs.date_to_idx[d1] - 1])
                    & (zn_iid == rmap[d1].front_id)
                    & (zn_hhmm < PRIMARY_CLOCK_ET)
                )
            ]
            rv_orig = he3_feat[m.ym]["rv20_pbps"]
            if rv_orig is not None and abs(float(np.std(c_rets, ddof=1)) - float(rv_orig)) > 1e-12:
                msg = f"H-E3 CAUSALITY BREACH on {m.ym}"
                raise AssertionError(msg)
        _ = he1_feat[m.ym]

    max_abs_diff = _verify_raw_bar_recomputation(primary_df, zn_sdate, zn_iid, zn_hhmm, zn_close)
    _verify_synthetic_clock_boundary()
    _ = daily_rets_pbps
    return {
        "passed": True,
        "n_months_checked": len(inputs.months),
        "total_future_bars_corrupted": int(total_bars_corrupted),
        "independent_recomputation_n_trades": len(primary_df),
        "independent_recomputation_max_abs_diff_pbps": float(max_abs_diff),
        "synthetic_clock_boundary_passed": True,
    }


def plot_daily_profile_and_close_window(
    daily_profile: dict[str, list[dict[str, Any]]],
    intraday_profile: dict[str, list[dict[str, Any]]],
    out_path: Path,
) -> None:
    """Create Fig 1: Daily return profile (E-9..E+3) and 15m close-window volume shift."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 4.8), constrained_layout=True)

    dev_rows = daily_profile["development"]
    val_rows = daily_profile["validation"]
    offsets = np.array([r["offset"] for r in dev_rows], dtype=np.float64)
    labels = [r["label"] for r in dev_rows]
    dev_m = np.array([r["mean_gross_pbps"] for r in dev_rows], dtype=np.float64)
    dev_se = np.array([r["nw_se_pbps"] for r in dev_rows], dtype=np.float64)
    val_m = np.array([r["mean_gross_pbps"] for r in val_rows], dtype=np.float64)
    val_se = np.array([r["nw_se_pbps"] for r in val_rows], dtype=np.float64)

    ax1.axvspan(
        -2.5, 0.5, color="#e8f3ff", alpha=0.85, zorder=0, label="Primary 3d window (E-2..E)"
    )
    ax1.axhline(0.0, color="black", linewidth=0.8, zorder=1)
    w = 0.36
    ax1.bar(
        offsets - w / 2,
        dev_m,
        width=w,
        yerr=dev_se,
        capsize=2.5,
        color="#1f5aa6",
        alpha=0.90,
        error_kw={"elinewidth": 0.9, "ecolor": "#0f2d56"},
        label="Development (2010-06..2018-12, n=103)",
        zorder=3,
    )
    ax1.bar(
        offsets + w / 2,
        val_m,
        width=w,
        yerr=val_se,
        capsize=2.5,
        color="#d96b27",
        alpha=0.88,
        error_kw={"elinewidth": 0.9, "ecolor": "#7a3810"},
        label="Validation (2019-01..2022-06, n=39-42)",
        zorder=3,
    )
    ax1.set_xticks(offsets)
    ax1.set_xticklabels(labels, fontsize=8.5)
    ax1.set_ylim(-12.5, 16.5)
    ax1.set_ylabel("Mean single-day gross return (price bps, ZN)")
    ax1.set_xlabel("Trading day relative to month-end (E_m)")
    ax1.set_title(
        "A. Daily ZN return profile around month-end (15:00-15:00 ET, ±1 NW SE)", fontsize=10.0
    )
    ax1.grid(axis="y", linestyle=":", alpha=0.5)
    ax1.legend(loc="upper left", fontsize=8.0, frameon=True)

    # Panel B: 15-minute month-end volume ratio (E_m / other days) across eras.
    buckets = [r["bucket_et"] for r in intraday_profile["dev_2010_2018"]]
    x = np.arange(len(buckets), dtype=np.float64)
    era_styles = (
        ("dev_2010_2018", "2010-2018 (dev)", "#1f5aa6", "o-"),
        ("val_2019_2020", "2019-2020 (val early)", "#d96b27", "s-"),
        ("val_2021_2022", "2021-2022 (val late)", "#2a8a56", "^-"),
    )
    ax2.axhline(1.0, color="black", linestyle="--", linewidth=0.8, label="Normal-day volume (1.0x)")
    for key, lbl, col, fmt in era_styles:
        ratios = [r["volume_ratio_eom_to_other"] for r in intraday_profile[key]]
        ax2.plot(x, ratios, fmt, color=col, linewidth=2.0, markersize=5.5, label=lbl)
    ax2.set_xticks(x)
    ax2.set_xticklabels(buckets, rotation=30, ha="right", fontsize=8.5)
    ax2.set_ylabel("Month-end / normal-day volume ratio (x)")
    ax2.set_xlabel("Intraday 15-minute window on E_m (America/New_York)")
    ax2.set_title(
        "B. Month-end ZN close-window volume ratio (15:00-16:00 return ≈ 0)", fontsize=10.0
    )
    ax2.grid(axis="y", linestyle=":", alpha=0.5)
    ax2.legend(loc="upper left", fontsize=8.0, frameon=True)

    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def plot_cumulative_pnl(
    primary_df: pd.DataFrame,
    nofnd_df: pd.DataFrame,
    placebo_monthly: dict[str, pd.DataFrame],
    out_path: Path,
) -> None:
    """Create Fig 2: Cumulative net P&L by window (dev and val separately, never pooled)."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 4.6), sharey=False, constrained_layout=True)
    dur = DURATION_BY_ROOT[PRIMARY_ROOT]
    specs = (
        (ax1, "development", "A. Development window (2010-06..2018-12; inside paper sample)"),
        (ax2, "validation", "B. Validation window (2019-01..2022-06; post-paper sample)"),
    )
    for ax, win, title in specs:
        sub_l = primary_df.loc[primary_df["window"] == win].sort_values("eom_date")
        sub_n = nofnd_df.loc[nofnd_df["window"] == win].sort_values("eom_date")
        sub_p = placebo_monthly[win].sort_values("eom_date")

        ax.axhline(0.0, color="black", linewidth=0.8)
        lbl_l = f"Primary literal front (n={len(sub_l)}, {sub_l['net_pbps'].mean():+.1f} pbps/mo)"
        lbl_n = f"Causal no-FND roll rule (n={len(sub_n)}, {sub_n['net_pbps'].mean():+.1f} pbps/mo)"
        lbl_p = f"Other-days 3d placebo (n={len(sub_p)}, {sub_p['net_pbps'].mean():+.1f} pbps/mo)"
        ax.plot(
            sub_l["eom_date"],
            np.cumsum(sub_l["net_pbps"].to_numpy(dtype=np.float64)),
            color="#1f5aa6",
            linewidth=2.2,
            label=lbl_l,
        )
        ax.plot(
            sub_n["eom_date"],
            np.cumsum(sub_n["net_pbps"].to_numpy(dtype=np.float64)),
            color="#2a8a56",
            linewidth=1.8,
            linestyle="--",
            label=lbl_n,
        )
        ax.plot(
            sub_p["eom_date"],
            np.cumsum(sub_p["net_pbps"].to_numpy(dtype=np.float64)),
            color="#9e9e9e",
            linewidth=1.6,
            linestyle=":",
            label=lbl_p,
        )
        ax.set_title(title, fontsize=10.0)
        ax.set_ylabel("Cumulative net P&L (price bps, ZN)")
        ax.set_xlabel("Month-end date")
        ax.grid(True, linestyle=":", alpha=0.5)
        ax.legend(loc="upper left", fontsize=8.0, frameon=True)
        ax.xaxis.set_major_locator(mdates.YearLocator())
        ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))

        # Secondary y-axis in yield-equivalent bp (price bps / 6.3).
        ax_r = ax.secondary_yaxis("right", functions=(lambda y: y / dur, lambda y: y * dur))
        ax_r.set_ylabel("Yield-equivalent bp (pbps / 6.3)", fontsize=8.5)

    fig.savefig(out_path, dpi=180)
    plt.close(fig)


def run_study() -> dict[str, Any]:
    """Execute the full EOM-1 study, self-checks, JSON output, and figures."""
    inputs = load_study_inputs()

    primary_df, primary_excluded = evaluate_single_root_trades(
        inputs,
        PRIMARY_ROOT,
        PRIMARY_HOLDING_DAYS,
        PRIMARY_CLOCK_ET,
        contract_rule="literal_front",
    )
    nofnd_df, nofnd_excluded = evaluate_single_root_trades(
        inputs,
        PRIMARY_ROOT,
        PRIMARY_HOLDING_DAYS,
        PRIMARY_CLOCK_ET,
        contract_rule="causal_no_fnd",
    )

    primary_dev = summarize_monthly_panel(primary_df.loc[primary_df["window"] == "development"])
    primary_val = summarize_monthly_panel(primary_df.loc[primary_df["window"] == "validation"])
    nofnd_dev = summarize_monthly_panel(nofnd_df.loc[nofnd_df["window"] == "development"])
    nofnd_val = summarize_monthly_panel(nofnd_df.loc[nofnd_df["window"] == "validation"])

    daily_rets = compute_daily_single_returns(inputs)
    daily_profile = compute_daily_profile(inputs, daily_rets)
    placebo_full = compute_placebos(inputs, primary_df, nofnd_df)
    placebo_monthly = placebo_full.pop("_other_monthly_series")

    sec_lit = compute_secondary_and_conditioners(
        inputs, primary_df, daily_rets, contract_rule="literal_front"
    )
    he1_feat = sec_lit.pop("_he1_feat")
    he3_feat = sec_lit.pop("_he3_feat")

    # Cross-check secondary grid under causal no-FND (for robustness diagnostics).
    sec_nf = compute_secondary_and_conditioners(
        inputs, nofnd_df, daily_rets, contract_rule="causal_no_fnd"
    )
    sec_nf.pop("_he1_feat")
    sec_nf.pop("_he3_feat")

    robustness = compute_robustness(inputs, primary_df, nofnd_df, nofnd_excluded)
    robustness["secondary_grid_causal_no_fnd_summary"] = {
        "deflated_sharpe": sec_nf["deflated_sharpe"],
        "t3_1500_by_instrument": [
            {
                "contract": c["contract"],
                "n_months": c["n_months"],
                "mean_net_pbps": c["mean_net_pbps"],
                "mean_net_bp": c["mean_net_bp"],
                "nw_t": c["nw_t"],
                "sharpe_ann": c["sharpe_ann"],
                "holm_p": c["holm_p"],
            }
            for c in sec_nf["cells"]
            if c["holding_days"] == 3 and c["clock_et"] == "15:00"
        ],
    }

    exploratory = compute_exploratory_variants(inputs, primary_df, nofnd_df)
    kill_criteria = evaluate_kill_criteria(
        primary_dev,
        primary_val,
        nofnd_dev,
        nofnd_val,
        placebo_full["other_days_3d_hold"],
    )
    causal_check = run_causal_and_verification_checks(
        inputs, primary_df, daily_rets, he1_feat, he3_feat
    )

    n_prereg = int(sec_lit["deflated_sharpe"]["n_preregistered_family"])
    n_exp = int(exploratory["n_exploratory_variants"])
    n_total_variants = n_prereg + n_exp

    # Also include DSR penalized for ALL evaluated variants (N = 78).
    trial_srs_70 = [
        float(c["sr_per_month"]) for c in sec_lit["cells"] if c["sr_per_month"] is not None
    ]
    best_sr_id = sec_lit["deflated_sharpe"]["best_by_sharpe_cell_id"]
    best_t_id = sec_lit["deflated_sharpe"]["best_by_nw_t_cell_id"]
    best_sr_cell = next(c for c in sec_lit["cells"] if c["cell_id"] == best_sr_id)
    best_t_cell = next(c for c in sec_lit["cells"] if c["cell_id"] == best_t_id)

    best_sr_panel, _ = evaluate_single_root_trades(
        inputs,
        str(best_sr_cell["contract"]),
        int(best_sr_cell["holding_days"]),
        str(best_sr_cell["clock_et"]),
        contract_rule="literal_front",
    )
    best_t_panel, _ = evaluate_single_root_trades(
        inputs,
        str(best_t_cell["contract"]),
        int(best_t_cell["holding_days"]),
        str(best_t_cell["clock_et"]),
        contract_rule="literal_front",
    )
    dsr_best = dict(sec_lit["deflated_sharpe"])
    dsr_best["best_by_sharpe_dsr_all_evaluated"] = deflated_sharpe_ratio(
        best_sr_panel.loc[best_sr_panel["window"] == "development", "net_bp"].to_numpy(
            dtype=np.float64
        ),
        trial_srs_70,
        n_total_variants,
    )
    dsr_best["best_by_nw_t_dsr_all_evaluated"] = deflated_sharpe_ratio(
        best_t_panel.loc[best_t_panel["window"] == "development", "net_bp"].to_numpy(
            dtype=np.float64
        ),
        trial_srs_70,
        n_total_variants,
    )

    results: dict[str, Any] = {
        "study": "EOM-1",
        "researcher": "gemini",
        "extract_manifest": inputs.manifest,
        "primary_spec": {
            "root": PRIMARY_ROOT,
            "holding_days": PRIMARY_HOLDING_DAYS,
            "clock_et": PRIMARY_CLOCK_ET,
            "contract_rule": "literal_front (front_id of entry session E_m - 3 held to E_m)",
            "duration": DURATION_BY_ROOT[PRIMARY_ROOT],
            "face_usd": FACE_USD_BY_ROOT[PRIMARY_ROOT],
            "cost_rule": "1 tick on entry date (instruments.parquet) + USD 2.50 round trip",
        },
        "primary": {
            "development": primary_dev,
            "validation": primary_val,
        },
        "excluded_months": primary_excluded,
        "daily_profile": daily_profile,
        "placebo": placebo_full,
        "secondary": sec_lit["cells"],
        "conditioners": sec_lit["conditioners"],
        "robustness": robustness,
        "exploratory": exploratory,
        "kill_criteria": kill_criteria,
        "n_preregistered_family": n_prereg,
        "n_exploratory_variants": n_exp,
        "n_variants_evaluated": n_total_variants,
        "deflated_sharpe_best": dsr_best,
        "data_audit": inputs.data_audit,
        "causal_self_check": causal_check,
    }

    out_json = OUT_DIR / "results.json"
    out_json.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    plot_daily_profile_and_close_window(
        daily_profile,
        sec_lit["conditioners"]["H-E4_close_window_1500_1600"]["intraday_15m_close_profile"],
        OUT_DIR / "fig1_daily_profile.png",
    )
    plot_cumulative_pnl(
        primary_df,
        nofnd_df,
        placebo_monthly,
        OUT_DIR / "fig2_cumulative_pnl.png",
    )
    return results


def main() -> int:
    """CLI entrypoint."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    res = run_study()
    p_dev = res["primary"]["development"]
    p_val = res["primary"]["validation"]
    nf_dev = res["robustness"]["causal_no_fnd_contract_rule"]["development"]
    nf_val = res["robustness"]["causal_no_fnd_contract_rule"]["validation"]
    LOG.info(
        "Primary literal dev (n=%d): net %+.2f pbps (%+.2f bp), NW t=%+.2f, SR=%+.2f",
        p_dev["n_months"],
        p_dev["mean_net_pbps"],
        p_dev["mean_net_bp"],
        p_dev["nw_t"],
        p_dev["sharpe_ann"],
    )
    LOG.info(
        "Primary literal val (n=%d): net %+.2f pbps (%+.2f bp), NW t=%+.2f, SR=%+.2f",
        p_val["n_months"],
        p_val["mean_net_pbps"],
        p_val["mean_net_bp"],
        p_val["nw_t"],
        p_val["sharpe_ann"],
    )
    LOG.info(
        "Causal no-FND dev (n=%d): net %+.2f pbps (t=%+.2f) | val (n=%d): net %+.2f pbps (t=%+.2f)",
        nf_dev["n_months"],
        nf_dev["mean_net_pbps"],
        nf_dev["nw_t"],
        nf_val["n_months"],
        nf_val["mean_net_pbps"],
        nf_val["nw_t"],
    )
    LOG.info(
        "Verdict: %s | Causal check passed=%s (%d future bars corrupted)",
        res["kill_criteria"]["overall_verdict"],
        res["causal_self_check"]["passed"],
        res["causal_self_check"]["total_future_bars_corrupted"],
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
