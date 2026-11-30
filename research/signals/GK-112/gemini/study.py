"""GK-112 independent study (Round 2 revision): post-release reversal & continuation.

Recomputes every pre-registered statistic under Round 2 fixed conventions:
- Data quality rules from ``quality.csv`` (excludes 2014-10-03 vendor gap and separates
  pre-Ultra-10Y TN before 2016-01-12; parsed robustly around unquoted source commas).
- Exit = close of last 1-second bar starting strictly before exit deadline; entry per
  horizon falls strictly before that horizon's exit.
- Rolling 24-event median scale restarts after the holdout gap (no 2023 moves in 2025
  scales), with a causal zero-scale floor of half a date-specific tick.
- Round-trip costs = 1 full quoted spread in ticks + USD 2.50, converted at each event's
  own entry price using the contract's date-specific ``min_price_increment`` from
  ``instruments.parquet``.
- Both per-eligible-event (headline, flats included) and per-trade means reported.
- Volatility terciles use cut points fixed strictly on development; ``rv20`` also
  restarts across the holdout gap.
- Kill criterion 4 is marked ``not_applicable`` when the delay-1s net mean is <= 0.

Round 2 Part B also executes a strictly development-only 48-variant continuation search
(cap <= 50) and evaluates ONE frozen continuation proposal (``GK-112C-Gemini``,
equal-DV01 liquid-curve basket ``ZF/ZN/ZB/UB``, ``|z_bar| >= 2.0``, ``h = 30m``,
``delta = 1s``) with full diagnostics, causality check, non-release placebo, and a
falsifiable kill list.

Usage:
    .venv/bin/python research/signals/GK-112/gemini/study.py

Outputs written under ``research/signals/GK-112/gemini/``:
    - ``results.json``: machine-readable Part A and Part B results.
    - ``fig1_cumulative_net_pnl.png``: cumulative gross and net P&L by window (ZN reversal).
    - ``fig2_event_price_path.png``: average ZN price path around 08:30 ET (-5m to +40m).
    - ``fig3_cross_root_and_placebos.png``: cross-tenor reversal P&L and ZN delay decay.
    - ``fig4_continuation_proposal.png``: GK-112C-Gemini cumulative P&L, legs, and decay.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import logging
import math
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

from ustalpha.studies import gk112
from ustalpha.units import spec

LOG = logging.getLogger("gk112_gemini")

OUT_DIR = Path(__file__).resolve().parent
ROOTS: tuple[str, ...] = gk112.ROOTS
BASKET_ROOTS: tuple[str, ...] = ("ZF", "ZN", "ZB", "UB")
PRIMARY_ROOT = "ZN"
PRIMARY_HORIZON_MIN = 30
PRIMARY_DELTA_S = 1

HORIZONS_MIN: tuple[int, ...] = (5, 15, 30)
DELTAS_S: tuple[int, ...] = (1, 5, 60)
DELAY_GRID_S: tuple[int, ...] = (1, 2, 5, 10, 15, 30, 60, 120, 300)
EXTRA_DELAYS_S: tuple[int, ...] = (2, 10, 15, 30, 120, 300)
CONT_HORIZONS_MIN: tuple[int, ...] = (1, 2, 3, 5, 15, 30, 60)
SIGNAL_SPECS: tuple[tuple[str, float | None], ...] = (
    ("continuous", None),
    ("threshold", 0.5),
    ("threshold", 1.0),
    ("threshold", 2.0),
)

# Pre-registered CTD-based approximate modified durations (reporting yield bp & equal-DV01).
MODIFIED_DURATION: dict[str, float] = {
    "ZT": 1.9,
    "ZF": 4.1,
    "ZN": 6.3,
    "TN": 8.4,
    "ZB": 13.5,
    "UB": 18.5,
}

FEE_USD_ROUNDTRIP = 2.50
G4_SLIPPAGE_MULT = 0.5
BURN_IN_EVENTS = 24
CLIP_Z = 5.0
MDP2_END_DATE = dt.date(2015, 11, 20)
EULER_MASCHERONI = 0.5772156649015329
RANDOM_SEED = 42
MC_RANDOM_MINUTE_DRAWS = 50
SHUFFLE_PERMS = 1000
NY_TZ = "America/New_York"

HEADLINE_KEYS: tuple[str, ...] = (
    "n_events",
    "mean_net_pbps",
    "median_net_pbps",
    "nw_t",
    "hit_rate",
    "sharpe_ann",
    "ic_spearman",
    "ic_nw_t",
    "slope_fwd_on_r1",
    "mean_gross_pbps",
    "cost_pbps_roundtrip",
)


@dataclass(frozen=True, slots=True)
class StudyInputs:
    """Immutable bundle of metadata tables loaded once from the study extract."""

    manifest: dict[str, Any]
    events: pd.DataFrame
    degraded_dates: frozenset[dt.date]
    quality: pd.DataFrame
    rolls: pd.DataFrame
    tick_lookup: dict[tuple[str, dt.date], float]
    spreads: pd.DataFrame
    windows: dict[str, tuple[dt.date, dt.date]]
    quality_csv_malformed_rows: int


def load_quality_csv(path: Path) -> tuple[pd.DataFrame, int]:
    """Parse ``quality.csv`` safely even when the trailing ``source`` column has commas.

    Args:
        path: Path to the CSV file in the study extract.

    Returns:
        Tuple of ``(quality_dataframe, n_overflow_rows_repaired)``.
    """
    rows: list[dict[str, str]] = []
    repaired = 0
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.reader(handle)
        header = next(reader)
        n_cols = len(header)
        for raw in reader:
            if not raw:
                continue
            if len(raw) > n_cols:
                fields = [*raw[: n_cols - 1], ",".join(raw[n_cols - 1 :])]
                repaired += 1
            elif len(raw) < n_cols:
                msg = f"malformed quality.csv row with {len(raw)} < {n_cols} columns: {raw}"
                raise ValueError(msg)
            else:
                fields = raw
            rows.append(dict(zip(header, fields, strict=True)))
    return pd.DataFrame(rows), repaired


def build_tick_size_lookup(
    rolls: pd.DataFrame,
    instruments: pd.DataFrame,
    quality: pd.DataFrame,
) -> dict[tuple[str, dt.date], float]:
    """Map ``(root, session_date)`` to front-contract ``min_price_increment`` (points).

    Matches each front contract in ``rolls.parquet`` to outright futures rows
    (``instrument_class == 'F'``) in ``instruments.parquet`` by
    ``(root, front_symbol == raw_symbol, front_id == instrument_id)``. Raises if any
    non-separated session lacks a unique tick size.
    """
    inst_f = (
        instruments.loc[
            (instruments["instrument_class"] == "F") & (instruments["root"].isin(ROOTS)),
            ["root", "raw_symbol", "instrument_id", "min_price_increment"],
        ]
        .drop_duplicates()
        .reset_index(drop=True)
    )
    lookup: dict[tuple[str, dt.date], float] = {}
    for root in ROOTS:
        sep = quality_action_dates(quality, root, actions=("separate",))
        sub_r = rolls.loc[(rolls["root"] == root) & (~rolls["sdate"].isin(sep))].copy()
        sub_i = inst_f.loc[inst_f["root"] == root]
        merged = sub_r.merge(
            sub_i,
            left_on=["front_symbol", "front_id"],
            right_on=["raw_symbol", "instrument_id"],
            how="left",
        )
        if len(merged) != len(sub_r):
            msg = f"non-unique instruments.parquet tick join for {root}"
            raise ValueError(msg)
        if merged["min_price_increment"].isna().any():
            n_miss = int(merged["min_price_increment"].isna().sum())
            msg = f"missing min_price_increment for {root}: {n_miss} sessions"
            raise ValueError(msg)
        for sdate, tick_val in zip(
            merged["sdate"].tolist(),
            merged["min_price_increment"].to_numpy(dtype=np.float64),
            strict=True,
        ):
            lookup[(root, sdate)] = float(tick_val)
    return lookup


def load_study_inputs() -> StudyInputs:
    """Load study metadata tables from the read-only GK-112 extract."""
    sd = gk112.study_dir()
    man = gk112.manifest()
    ev = gk112.events().reset_index(drop=True)
    ev["key"] = np.arange(len(ev), dtype=np.int64)

    dc = pd.read_parquet(sd / "dataset_condition.parquet")
    deg = frozenset(pd.to_datetime(dc.loc[dc["condition"] != "available", "date"]).dt.date)

    qual, n_repaired = load_quality_csv(sd / "quality.csv")
    rolls = pd.read_parquet(sd / "rolls.parquet")
    rolls["sdate"] = pd.to_datetime(rolls["session_date"]).dt.date

    instruments = pd.read_parquet(sd / "instruments.parquet")
    tick_lookup = build_tick_size_lookup(rolls, instruments, qual)

    spreads = gk112.spreads()
    wins = {
        name: (dt.date.fromisoformat(bounds[0]), dt.date.fromisoformat(bounds[1]))
        for name, bounds in man["windows"].items()
        if name in ("development", "validation", "holdout", "seen")
    }
    return StudyInputs(
        manifest=man,
        events=ev,
        degraded_dates=deg,
        quality=qual,
        rolls=rolls,
        tick_lookup=tick_lookup,
        spreads=spreads,
        windows=wins,
        quality_csv_malformed_rows=n_repaired,
    )


def quality_action_dates(
    quality: pd.DataFrame,
    root: str,
    *,
    actions: tuple[str, ...] = ("exclude",),
) -> frozenset[dt.date]:
    """Return session dates matching ``actions`` in ``quality.csv`` for ``root``."""
    out: set[dt.date] = set()
    rows = quality.loc[quality["action"].isin(actions)]
    for _, row in rows.iterrows():
        if row["root"] in ("*", root):
            for ts in pd.date_range(row["date_from"], row["date_to"]):
                out.add(ts.date())
    return frozenset(out)


def compute_spread_model(
    spreads: pd.DataFrame,
    degraded_dates: frozenset[dt.date],
    quality: pd.DataFrame,
) -> dict[str, dict[str, float]]:
    """Estimate median quoted spread (ticks) and top-of-book depth at 08:31-09:01 NY.

    Uses only valid (non-degraded, non-excluded) release days in ``spreads.parquet``
    (2025-11-28 onward). Units: ticks and contracts.
    """
    ny_hm = spreads["ts"].dt.tz_convert(NY_TZ).dt.strftime("%H:%M:%S")
    out: dict[str, dict[str, float]] = {}
    for root in ROOTS:
        excl = degraded_dates | quality_action_dates(quality, root, actions=("exclude",))
        mask = (
            (spreads["root"] == root)
            & (~spreads["session_date"].isin(excl))
            & (ny_hm >= "08:31:00")
            & (ny_hm <= "09:01:00")
        )
        sub = spreads.loc[mask]
        tk = spec(root).tick
        spread_ticks = (sub["ask_px_00"] - sub["bid_px_00"]) / tk
        valid = sub.loc[spread_ticks > 0]
        valid_ticks = spread_ticks.loc[spread_ticks > 0]

        entry_mask = mask & (ny_hm >= "08:31:00") & (ny_hm < "08:31:10")
        entry = spreads.loc[entry_mask]
        entry_ticks = (entry["ask_px_00"] - entry["bid_px_00"]) / tk
        out[root] = {
            "n_seconds": float(len(valid)),
            "n_days": float(valid["session_date"].nunique()),
            "median_spread_ticks": float(valid_ticks.median()),
            "mean_spread_ticks": float(valid_ticks.mean()),
            "p90_spread_ticks": float(valid_ticks.quantile(0.90)),
            "entry_10s_mean_spread_ticks": float(entry_ticks.loc[entry_ticks > 0].mean()),
            "median_tob_bid_sz": float(valid["bid_sz_00"].median()),
            "median_tob_ask_sz": float(valid["ask_sz_00"].median()),
            "entry_10s_median_tob_bid_sz": float(entry["bid_sz_00"].median()),
            "entry_10s_median_tob_ask_sz": float(entry["ask_sz_00"].median()),
        }
    return out


def roundtrip_cost_pbps(
    root: str,
    price_pts: npt.NDArray[np.float64],
    spread_ticks: float,
    tick_pts_arr: npt.NDArray[np.float64],
    *,
    slippage_mult: float = 0.0,
    fee_usd: float = FEE_USD_ROUNDTRIP,
) -> npt.NDArray[np.float64]:
    """Compute round-trip execution cost in bps of price (``_pbps``).

    Round trip = ``(1 + slippage_mult) * spread_ticks * tick_pts + fee_usd / point_usd``
    divided by each event's own entry price ``price_pts`` and multiplied by 1e4.
    """
    sp = spec(root)
    cost_pts = (1.0 + slippage_mult) * spread_ticks * tick_pts_arr + fee_usd / float(sp.point_usd)
    return np.asarray((cost_pts / price_pts) * 1e4, dtype=np.float64)


def _roll_lookup(rolls: pd.DataFrame, root: str) -> dict[dt.date, bool]:
    sub = rolls.loc[rolls["root"] == root]
    return dict(zip(sub["sdate"], sub["rolled"].astype(bool), strict=True))


def filter_candidate_events(
    inputs: StudyInputs,
    root: str,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Filter calendar events for ``root`` before checking 1-second trade presence.

    Excludes ``quality.csv`` ``separate`` dates (pre-Ultra-10Y TN), Databento degraded
    UTC days, ``quality.csv`` ``exclude`` dates (2014-10-03 vendor gap, 2025-11-28
    incident), and sessions where the front contract rolled.
    """
    ev = inputs.events.copy()
    sep = quality_action_dates(inputs.quality, root, actions=("separate",))
    excl = quality_action_dates(inputs.quality, root, actions=("exclude",))
    rolled_map = _roll_lookup(inputs.rolls, root)
    counts: dict[str, int] = {"raw_events": len(ev)}

    is_sep = ev["session_date"].isin(sep)
    counts["excluded_quality_separate"] = int(is_sep.sum())
    ev = ev.loc[~is_sep]

    is_deg = ev["session_date"].isin(inputs.degraded_dates)
    counts["excluded_degraded"] = int(is_deg.sum())
    ev = ev.loc[~is_deg]

    is_qexcl = ev["session_date"].isin(excl)
    counts["excluded_quality_exclude"] = int(is_qexcl.sum())
    ev = ev.loc[~is_qexcl]

    is_roll = ev["session_date"].map(lambda d: rolled_map.get(d, False))
    counts["excluded_roll_session"] = int(is_roll.sum())
    ev = ev.loc[~is_roll].reset_index(drop=True)
    counts["post_calendar_filter"] = len(ev)
    return ev, counts


def load_event_bars_1s(
    root: str,
    events_df: pd.DataFrame,
    *,
    pre_min: int = 5,
    post_min: int = 65,
) -> pd.DataFrame:
    """Load 1-second bars around every event in ``events_df`` in one DuckDB range join."""
    win = pd.DataFrame(
        {
            "key": events_df["key"].to_numpy(dtype=np.int64),
            "start": events_df["time_utc"] - pd.Timedelta(minutes=pre_min),
            "end": events_df["time_utc"] + pd.Timedelta(minutes=post_min),
        }
    )
    bars: pd.DataFrame = gk112.bars_1s_windows(root, win)
    return bars.sort_values(["key", "ts"], ignore_index=True)


def _extract_trade_pair(
    rel_s: npt.NDArray[np.float64],
    opens: npt.NDArray[np.float64],
    closes: npt.NDArray[np.float64],
    entry_s: float,
    exit_s: float,
) -> tuple[float, float, float, float]:
    """Extract (p_in_open, p_in_close, p_out_close, entry_delay_s) in [entry_s, exit_s).

    Enforces Convention 2: exit is the close of the last 1-second bar starting strictly
    before ``exit_s``; entry per horizon falls in ``[entry_s, exit_s)`` (strictly before
    the exit deadline).
    """
    i0 = int(np.searchsorted(rel_s, entry_s, side="left"))
    i1 = int(np.searchsorted(rel_s, exit_s, side="left"))
    if i0 >= i1:
        return (math.nan, math.nan, math.nan, math.nan)
    return (
        float(opens[i0]),
        float(closes[i0]),
        float(closes[i1 - 1]),
        float(rel_s[i0] - entry_s),
    )


def build_event_panel_from_bars(
    events_df: pd.DataFrame,
    bars_df: pd.DataFrame,
    root: str,
    tick_lookup: dict[tuple[str, dt.date], float],
    *,
    horizons_min: tuple[int, ...] = HORIZONS_MIN,
    deltas_s: tuple[int, ...] = DELTAS_S,
    include_extras: bool = False,
    include_cont_fields: bool = False,
) -> tuple[pd.DataFrame, dict[str, int]]:
    """Build per-event reference, entry, and exit prices from 1-second bars (pure, causal).

    Every timestamp check is strict:
    - ``p_pre_pts``: last bar ``close`` in ``[-300s, 0s)``, requiring >= 1 bar in ``[-60s, 0s)``.
    - ``p_1_pts``: last bar ``close`` in ``[0s, 60s)``.
    - ``p_in``: ``open`` of first bar with ``rel_s >= 60 + delta`` and ``rel_s < exit_s``.
    - ``p_out``: ``close`` of last bar with ``rel_s < 60 + delta + 60 * h``.
    - ``tick_pts``: contract's ``min_price_increment`` on ``session_date`` from
      ``instruments.parquet``.
    """
    bars = bars_df.sort_values(["key", "ts"], ignore_index=True)
    grouped: dict[int, pd.DataFrame] = {
        int(k): g for k, g in bars.groupby("key", sort=False) if isinstance(k, (int, np.integer))
    }
    stats_drop = {"no_bars": 0, "no_pre_1m_trade": 0, "no_m1_trade": 0}
    records: list[dict[str, Any]] = []
    default_tick = float(spec(root).tick)

    for _, erow in events_df.iterrows():
        k = int(erow["key"])
        t0 = pd.Timestamp(erow["time_utc"])
        sdate: dt.date = erow["session_date"]
        g = grouped.get(k)
        if g is None or g.empty:
            stats_drop["no_bars"] += 1
            continue
        rel_s = np.asarray((g["ts"] - t0).dt.total_seconds(), dtype=np.float64)
        opens = np.asarray(g["open"], dtype=np.float64)
        closes = np.asarray(g["close"], dtype=np.float64)

        pre1_i0 = int(np.searchsorted(rel_s, -60.0, side="left"))
        pre1_i1 = int(np.searchsorted(rel_s, 0.0, side="left"))
        if pre1_i0 >= pre1_i1:
            stats_drop["no_pre_1m_trade"] += 1
            continue
        p_pre = float(closes[pre1_i1 - 1])

        m1_i0 = pre1_i1
        m1_i1 = int(np.searchsorted(rel_s, 60.0, side="left"))
        if m1_i0 >= m1_i1:
            stats_drop["no_m1_trade"] += 1
            continue
        p_1 = float(closes[m1_i1 - 1])

        rec: dict[str, Any] = {
            "key": k,
            "session_date": sdate,
            "time_utc": t0,
            "kinds": str(erow["kinds"]),
            "tick_pts": tick_lookup.get((root, sdate), default_tick),
            "p_pre_pts": p_pre,
            "p_1_pts": p_1,
            "r1_pbps": 1e4 * (p_1 - p_pre) / p_pre,
        }
        _populate_horizon_prices(
            rec,
            rel_s,
            opens,
            closes,
            horizons_min=horizons_min,
            deltas_s=deltas_s,
            include_extras=include_extras,
        )
        if include_cont_fields:
            highs = np.asarray(g["high"], dtype=np.float64)
            lows = np.asarray(g["low"], dtype=np.float64)
            _populate_continuation_fields(
                rec,
                rel_s,
                opens=opens,
                highs=highs,
                lows=lows,
                closes=closes,
                pre1_i1=pre1_i1,
                m1_i1=m1_i1,
            )
        records.append(rec)

    panel = pd.DataFrame(records)
    if not panel.empty:
        panel = panel.sort_values("time_utc", ignore_index=True)
    return panel, stats_drop


def _populate_horizon_prices(
    rec: dict[str, Any],
    rel_s: npt.NDArray[np.float64],
    opens: npt.NDArray[np.float64],
    closes: npt.NDArray[np.float64],
    *,
    horizons_min: tuple[int, ...],
    deltas_s: tuple[int, ...],
    include_extras: bool,
) -> None:
    """Attach forward entry/exit prices and exploratory ZN fields to ``rec``."""
    for d_s in deltas_s:
        for h_m in horizons_min:
            p_in, p_in_c, p_out, lag_s = _extract_trade_pair(
                rel_s, opens, closes, 60.0 + d_s, 60.0 + d_s + 60.0 * h_m
            )
            tag = f"h{h_m}_d{d_s}"
            rec[f"p_in_{tag}_pts"] = p_in
            rec[f"p_out_{tag}_pts"] = p_out
            rec[f"fwd_{tag}_pbps"] = 1e4 * (p_out - p_in) / p_in if p_in > 0 else math.nan
            if h_m == PRIMARY_HORIZON_MIN and d_s == PRIMARY_DELTA_S:
                rec["p_in_close_primary_pts"] = p_in_c
                rec["fwd_close_primary_pbps"] = (
                    1e4 * (p_out - p_in_c) / p_in_c if p_in_c > 0 else math.nan
                )
                rec["entry_lag_primary_s"] = lag_s

    if include_extras:
        _populate_zn_extras(rec, rel_s, opens, closes)


def _populate_zn_extras(
    rec: dict[str, Any],
    rel_s: npt.NDArray[np.float64],
    opens: npt.NDArray[np.float64],
    closes: npt.NDArray[np.float64],
) -> None:
    """Populate pre-10s anchor, sub-minute 5s move, and extra delay-grid prices for ZN."""
    pre10_i1 = int(np.searchsorted(rel_s, -10.0, side="left"))
    p_pre10 = float(closes[pre10_i1 - 1]) if pre10_i1 > 0 else rec["p_pre_pts"]
    rec["r1_pre10_pbps"] = 1e4 * (rec["p_1_pts"] - p_pre10) / p_pre10

    m5_i0 = int(np.searchsorted(rel_s, 0.0, side="left"))
    m5_i1 = int(np.searchsorted(rel_s, 5.0, side="left"))
    p_5s = float(closes[m5_i1 - 1]) if m5_i0 < m5_i1 else math.nan
    rec["r5s_pbps"] = (
        1e4 * (p_5s - rec["p_pre_pts"]) / rec["p_pre_pts"] if math.isfinite(p_5s) else math.nan
    )
    for label, exit_s in (("to60s", 60.0), ("to5m", 306.0), ("to30m", 1806.0)):
        p_in, _, p_out, _ = _extract_trade_pair(rel_s, opens, closes, 6.0, exit_s)
        rec[f"p_in_sub5s_{label}_pts"] = p_in
        rec[f"fwd_sub5s_{label}_pbps"] = 1e4 * (p_out - p_in) / p_in if p_in > 0 else math.nan

    for d_s in EXTRA_DELAYS_S:
        p_in, _, p_out, _ = _extract_trade_pair(
            rel_s, opens, closes, 60.0 + d_s, 60.0 + d_s + 60.0 * PRIMARY_HORIZON_MIN
        )
        tag = f"h{PRIMARY_HORIZON_MIN}_d{d_s}"
        rec[f"p_in_{tag}_pts"] = p_in
        rec[f"p_out_{tag}_pts"] = p_out
        rec[f"fwd_{tag}_pbps"] = 1e4 * (p_out - p_in) / p_in if p_in > 0 else math.nan


def _populate_continuation_fields(
    rec: dict[str, Any],
    rel_s: npt.NDArray[np.float64],
    *,
    opens: npt.NDArray[np.float64],
    highs: npt.NDArray[np.float64],
    lows: npt.NDArray[np.float64],
    closes: npt.NDArray[np.float64],
    pre1_i1: int,
    m1_i1: int,
) -> None:
    """Populate extra horizons (1, 2, 3, 60m), efficiency, and 30s/120s formation prices."""
    p_pre = float(rec["p_pre_pts"])
    p_1 = float(rec["p_1_pts"])
    rng1 = float(np.max(highs[pre1_i1:m1_i1]) - np.min(lows[pre1_i1:m1_i1]))
    rec["eff1"] = abs(p_1 - p_pre) / rng1 if rng1 > 0.0 else 0.0

    for h_m in (1, 2, 3, 60):
        p_in, _, p_out, _ = _extract_trade_pair(rel_s, opens, closes, 61.0, 61.0 + 60.0 * h_m)
        rec[f"p_in_h{h_m}_d1_pts"] = p_in
        rec[f"fwd_h{h_m}_d1_pbps"] = 1e4 * (p_out - p_in) / p_in if p_in > 0 else math.nan

    m30 = int(np.searchsorted(rel_s, 30.0, side="left"))
    p_30 = float(closes[m30 - 1]) if m30 > pre1_i1 else math.nan
    rec["r30_pbps"] = 1e4 * (p_30 - p_pre) / p_pre if math.isfinite(p_30) else math.nan
    p_in30, _, p_out30, _ = _extract_trade_pair(rel_s, opens, closes, 31.0, 31.0 + 180.0)
    rec["p_in_f30_h3_pts"] = p_in30
    rec["fwd_f30_h3_pbps"] = 1e4 * (p_out30 - p_in30) / p_in30 if p_in30 > 0 else math.nan

    m120 = int(np.searchsorted(rel_s, 120.0, side="left"))
    p_120 = float(closes[m120 - 1]) if m120 > pre1_i1 else math.nan
    rec["r120_pbps"] = 1e4 * (p_120 - p_pre) / p_pre if math.isfinite(p_120) else math.nan
    p_in120, _, p_out120, _ = _extract_trade_pair(rel_s, opens, closes, 121.0, 121.0 + 180.0)
    rec["p_in_f120_h3_pts"] = p_in120
    rec["fwd_f120_h3_pbps"] = 1e4 * (p_out120 - p_in120) / p_in120 if p_in120 > 0 else math.nan


def compute_causal_signal(
    panel: pd.DataFrame,
    root: str,
    *,
    holdout_bounds: tuple[dt.date, dt.date],
    signal_form: str = "continuous",
    threshold_k: float | None = None,
    direction: float = -1.0,
    r1_col: str = "r1_pbps",
    scale_mode: str = "pooled24",
) -> pd.DataFrame:
    """Compute strictly causal scale ``sigma_pbps``, ``z1``, and ``signal`` (pure function).

    Enforces Convention 3:
    - Restarts the trailing 24-event rolling median independently after the holdout gap
      (segment 0: ``session_date < holdout_start``; segment 1: ``session_date > holdout_end``)
      so no pre-holdout moves enter post-holdout scales.
    - When trailing median ``sigma_raw == 0``, substitutes a strictly causal floor of half
      a date-specific contract tick in price bps at ``p_pre_pts``.
    """
    df = panel.sort_values("time_utc").copy()
    df = df.loc[df[r1_col].notna()].reset_index(drop=True)
    if df.empty:
        return df

    df["_seg"] = (df["session_date"] > holdout_bounds[1]).astype(np.int64)
    if scale_mode == "pooled24":
        sigma_raw = df.groupby("_seg", sort=False)[r1_col].transform(
            lambda s: s.abs().shift(1).rolling(BURN_IN_EVENTS, min_periods=BURN_IN_EVENTS).median()
        )
    elif scale_mode == "within_kind12":
        sigma_raw = df.groupby(["_seg", "kinds"], sort=False)[r1_col].transform(
            lambda s: s.abs().shift(1).rolling(12, min_periods=6).median()
        )
    else:
        msg = f"unknown scale_mode {scale_mode!r}"
        raise ValueError(msg)

    df["sigma_raw_pbps"] = sigma_raw
    df["zero_sigma_flagged"] = (sigma_raw == 0.0).fillna(False)
    df = df.dropna(subset=["sigma_raw_pbps"]).drop(columns=["_seg"]).reset_index(drop=True)

    tick_pts = (
        df["tick_pts"].to_numpy(dtype=np.float64)
        if "tick_pts" in df.columns
        else np.full(len(df), float(spec(root).tick), dtype=np.float64)
    )
    half_tick_pbps = 0.5 * tick_pts / df["p_pre_pts"].to_numpy(dtype=np.float64) * 1e4
    sigma_raw_arr = df["sigma_raw_pbps"].to_numpy(dtype=np.float64)
    sigma_eff = np.where(sigma_raw_arr > 0.0, sigma_raw_arr, half_tick_pbps)
    df["sigma_pbps"] = sigma_eff
    z1 = np.clip(df[r1_col].to_numpy(dtype=np.float64) / sigma_eff, -CLIP_Z, CLIP_Z)
    df["z1"] = z1

    if signal_form == "continuous":
        sig = direction * z1
    elif signal_form == "threshold":
        if threshold_k is None:
            msg = "threshold_k required for threshold signal"
            raise ValueError(msg)
        sig = direction * np.sign(z1) * (np.abs(z1) >= threshold_k).astype(np.float64)
    else:
        msg = f"unknown signal_form {signal_form!r}"
        raise ValueError(msg)
    df["signal"] = sig
    return df


def attach_pnl(
    df_sig: pd.DataFrame,
    root: str,
    spread_ticks: float,
    *,
    p_in_col: str,
    fwd_col: str,
    slippage_mult: float = 0.0,
) -> pd.DataFrame:
    """Attach gross P&L, date-specific round-trip cost, and net P&L (pbps, USD, yield bp)."""
    df = df_sig.dropna(subset=[p_in_col, fwd_col]).copy()
    p_in = df[p_in_col].to_numpy(dtype=np.float64)
    fwd = df[fwd_col].to_numpy(dtype=np.float64)
    sig = df["signal"].to_numpy(dtype=np.float64)
    tick_arr = (
        df["tick_pts"].to_numpy(dtype=np.float64)
        if "tick_pts" in df.columns
        else np.full(len(df), float(spec(root).tick), dtype=np.float64)
    )

    c_pbps = roundtrip_cost_pbps(root, p_in, spread_ticks, tick_arr, slippage_mult=slippage_mult)
    gross_pbps = sig * fwd
    net_pbps = gross_pbps - np.abs(sig) * c_pbps

    sp = spec(root)
    net_usd = net_pbps * 1e-4 * p_in * sp.point_usd
    net_bp = net_pbps / MODIFIED_DURATION[root]

    df["fwd_ret_pbps"] = fwd
    df["gross_pbps"] = gross_pbps
    df["cost_pbps_roundtrip"] = c_pbps
    df["net_pbps"] = net_pbps
    df["net_usd"] = net_usd
    df["net_bp_yield"] = net_bp
    return df


def _clean_float(val: float) -> float | None:
    return float(val) if math.isfinite(val) else None


def newey_west_mean_t(values: npt.NDArray[np.float64], maxlags: int = 1) -> float:
    """Newey-West HAC t-statistic of the sample mean with Bartlett kernel."""
    n = len(values)
    if n < 3 or float(np.std(values, ddof=1)) == 0.0:
        return math.nan
    fit = sm.OLS(values, np.ones(n)).fit(cov_type="HAC", cov_kwds={"maxlags": maxlags})
    return float(fit.tvalues[0])


def spearman_ic_and_nw_t(
    signal: npt.NDArray[np.float64],
    fwd_ret: npt.NDArray[np.float64],
    maxlags: int = 1,
) -> tuple[float, float]:
    """Spearman rank correlation and Newey-West lag-1 t-stat on standardized ranks."""
    n = len(signal)
    if n < 3 or float(np.std(signal)) == 0.0 or float(np.std(fwd_ret)) == 0.0:
        return (math.nan, math.nan)
    ic = float(stats.spearmanr(signal, fwd_ret).statistic)
    rs = stats.rankdata(signal)
    ry = stats.rankdata(fwd_ret)
    rs = (rs - rs.mean()) / rs.std(ddof=1)
    ry = (ry - ry.mean()) / ry.std(ddof=1)
    fit = sm.OLS(ry, sm.add_constant(rs)).fit(cov_type="HAC", cov_kwds={"maxlags": maxlags})
    return (ic, float(fit.tvalues[1]))


def ols_slope(x: npt.NDArray[np.float64], y: npt.NDArray[np.float64]) -> float:
    """OLS slope of ``y`` regressed on ``1 + x``."""
    if len(x) < 3 or float(np.std(x)) == 0.0:
        return math.nan
    fit = sm.OLS(y, sm.add_constant(x)).fit()
    return float(fit.params[1])


def summarize_window(
    df_win: pd.DataFrame,
    active_years: float,
    *,
    r1_col: str = "r1_pbps",
) -> dict[str, Any]:
    """Compute the exact 11 required headline metrics per eligible event (flats included)."""
    n = len(df_win)
    if n == 0:
        out: dict[str, Any] = {k: None for k in HEADLINE_KEYS}
        out["n_events"] = 0
        return out

    net = df_win["net_pbps"].to_numpy(dtype=np.float64)
    gross = df_win["gross_pbps"].to_numpy(dtype=np.float64)
    cost = df_win["cost_pbps_roundtrip"].to_numpy(dtype=np.float64)
    sig = df_win["signal"].to_numpy(dtype=np.float64)
    fwd = df_win["fwd_ret_pbps"].to_numpy(dtype=np.float64)
    r1 = df_win[r1_col].to_numpy(dtype=np.float64)

    sd = float(np.std(net, ddof=1)) if n > 1 else math.nan
    ev_per_yr = n / active_years if active_years > 0 else math.nan
    sharpe = (
        float(np.mean(net)) / sd * math.sqrt(ev_per_yr)
        if (n > 1 and sd > 0 and math.isfinite(ev_per_yr))
        else math.nan
    )
    ic, ic_t = spearman_ic_and_nw_t(sig, fwd, maxlags=1)

    return {
        "n_events": int(n),
        "mean_net_pbps": _clean_float(float(np.mean(net))),
        "median_net_pbps": _clean_float(float(np.median(net))),
        "nw_t": _clean_float(newey_west_mean_t(net, maxlags=1)),
        "hit_rate": _clean_float(float(np.mean(net > 0.0))),
        "sharpe_ann": _clean_float(sharpe),
        "ic_spearman": _clean_float(ic),
        "ic_nw_t": _clean_float(ic_t),
        "slope_fwd_on_r1": _clean_float(ols_slope(r1, fwd)),
        "mean_gross_pbps": _clean_float(float(np.mean(gross))),
        "cost_pbps_roundtrip": _clean_float(float(np.mean(cost))),
    }


def summarize_per_trade(df_win: pd.DataFrame) -> dict[str, Any]:
    """Compute per-trade summary metrics restricted to non-zero signals (Convention 5)."""
    n_elig = len(df_win)
    if n_elig == 0:
        return {"n_traded": 0, "trade_rate": None}
    sig = df_win["signal"].to_numpy(dtype=np.float64)
    traded = sig != 0.0
    n_tr = int(traded.sum())
    if n_tr == 0:
        return {
            "n_traded": 0,
            "trade_rate": 0.0,
            "mean_gross_pbps_per_trade": None,
            "mean_net_pbps_per_trade": None,
            "median_net_pbps_per_trade": None,
            "nw_t_per_trade": None,
            "hit_rate_per_trade": None,
            "mean_abs_signal_per_trade": None,
        }
    sub = df_win.loc[traded]
    net_tr = sub["net_pbps"].to_numpy(dtype=np.float64)
    gross_tr = sub["gross_pbps"].to_numpy(dtype=np.float64)
    sig_tr = sub["signal"].to_numpy(dtype=np.float64)
    out: dict[str, Any] = {
        "n_traded": n_tr,
        "trade_rate": _clean_float(n_tr / n_elig),
        "mean_gross_pbps_per_trade": _clean_float(float(np.mean(gross_tr))),
        "mean_net_pbps_per_trade": _clean_float(float(np.mean(net_tr))),
        "median_net_pbps_per_trade": _clean_float(float(np.median(net_tr))),
        "nw_t_per_trade": _clean_float(newey_west_mean_t(net_tr, maxlags=1)),
        "hit_rate_per_trade": _clean_float(float(np.mean(net_tr > 0.0))),
        "mean_abs_signal_per_trade": _clean_float(float(np.mean(np.abs(sig_tr)))),
    }
    if "net_usd" in sub.columns:
        out["mean_net_usd_per_trade"] = _clean_float(float(sub["net_usd"].mean()))
    if "net_bp_yield" in sub.columns:
        out["mean_net_bp_yield_per_trade"] = _clean_float(float(sub["net_bp_yield"].mean()))
    return out


def summarize_diagnostics(
    df_win: pd.DataFrame,
    root: str,
    spread_ticks: float,
    *,
    p_in_col: str,
    fwd_col: str,
) -> dict[str, Any]:
    """Compute supplemental economics, per-trade means, G4 stress, USD, and yield bp."""
    if df_win.empty:
        return {}
    net = df_win["net_pbps"].to_numpy(dtype=np.float64)
    gross = df_win["gross_pbps"].to_numpy(dtype=np.float64)
    sig = df_win["signal"].to_numpy(dtype=np.float64)

    stressed = attach_pnl(
        df_win,
        root,
        spread_ticks,
        p_in_col=p_in_col,
        fwd_col=fwd_col,
        slippage_mult=G4_SLIPPAGE_MULT,
    )
    s_net = stressed["net_pbps"].to_numpy(dtype=np.float64)
    per_tr = summarize_per_trade(df_win)
    return {
        "gross_nw_t": _clean_float(newey_west_mean_t(gross, maxlags=1)),
        "worst_decile_net_pbps": _clean_float(float(np.quantile(net, 0.10))),
        "mean_net_usd": _clean_float(float(df_win["net_usd"].mean())),
        "mean_net_bp_yield": _clean_float(float(df_win["net_bp_yield"].mean())),
        "mean_abs_signal": _clean_float(float(np.mean(np.abs(sig)))),
        "clip_rate_5": _clean_float(
            float(np.mean(np.abs(df_win["z1"].to_numpy()) >= CLIP_Z - 1e-9))
        ),
        "mean_cost_paid_pbps": _clean_float(float(np.mean(gross - net))),
        "g4_stress_mean_net_pbps": _clean_float(float(np.mean(s_net))),
        "g4_stress_nw_t": _clean_float(newey_west_mean_t(s_net, maxlags=1)),
        "g4_stress_cost_pbps_roundtrip": _clean_float(
            float(stressed["cost_pbps_roundtrip"].mean())
        ),
        "per_trade": per_tr,
    }


def window_active_years(
    df_win: pd.DataFrame,
    bounds: tuple[dt.date, dt.date],
    *,
    has_burnin: bool = False,
) -> float:
    """Compute active calendar years for Sharpe annualization.

    For windows that start with a 24-event burn-in (``development`` and restarted
    ``seen``), uses ``first_active_date..window_end``; for continuous post-burn-in
    windows (``validation``), uses the declared window bounds.
    """
    if df_win.empty:
        return 0.0
    start = df_win["session_date"].iloc[0] if has_burnin else bounds[0]
    days = (bounds[1] - start).days + 1
    return max(days / 365.25, 1.0 / 365.25)


def slice_window(
    df: pd.DataFrame,
    bounds: tuple[dt.date, dt.date],
) -> pd.DataFrame:
    """Filter ``df`` to ``bounds[0] <= session_date <= bounds[1]``."""
    mask = (df["session_date"] >= bounds[0]) & (df["session_date"] <= bounds[1])
    return df.loc[mask].reset_index(drop=True)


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
    trial_per_event_srs: list[float],
    n_trials: int,
) -> dict[str, float | int | None]:
    """Bailey & Lopez de Prado (2014) Deflated Sharpe Ratio on per-event returns.

    Uses Pearson (raw) kurtosis ``gamma4 = kurtosis(x, fisher=False)`` so Gaussian
    returns give ``(gamma4 - 1) / 4 = 0.5``.
    """
    t_obs = len(returns)
    sd = float(np.std(returns, ddof=1)) if t_obs > 1 else math.nan
    if t_obs < 4 or not math.isfinite(sd) or sd == 0.0 or n_trials < 1:
        return {"dsr": None, "sr_per_event": None, "sr0_benchmark": None, "n_trials": n_trials}

    sr = float(np.mean(returns)) / sd
    skew = float(stats.skew(returns, bias=False))
    kurt_raw = float(stats.kurtosis(returns, fisher=False, bias=False))

    finite_srs = np.asarray([v for v in trial_per_event_srs if math.isfinite(v)], dtype=np.float64)
    var_sr = float(np.var(finite_srs, ddof=1)) if len(finite_srs) > 1 else 0.0
    if n_trials == 1:
        sr0 = 0.0
    else:
        z1 = float(stats.norm.ppf(1.0 - 1.0 / n_trials))
        z2 = float(stats.norm.ppf(1.0 - 1.0 / (n_trials * math.e)))
        sr0 = math.sqrt(max(var_sr, 0.0)) * ((1.0 - EULER_MASCHERONI) * z1 + EULER_MASCHERONI * z2)

    denom_sq = 1.0 - skew * sr + ((kurt_raw - 1.0) / 4.0) * (sr**2)
    if denom_sq <= 0.0:
        return {"dsr": None, "sr_per_event": sr, "sr0_benchmark": sr0, "n_trials": n_trials}
    z_stat = (sr - sr0) * math.sqrt(t_obs - 1) / math.sqrt(denom_sq)
    return {
        "dsr": _clean_float(float(stats.norm.cdf(z_stat))),
        "sr_per_event": _clean_float(sr),
        "sr0_benchmark": _clean_float(sr0),
        "sr_cross_sectional_std": _clean_float(math.sqrt(max(var_sr, 0.0))),
        "skewness": _clean_float(skew),
        "kurtosis_pearson": _clean_float(kurt_raw),
        "n_obs": int(t_obs),
        "n_trials": int(n_trials),
    }


def compute_trailing_20d_rv(
    bars_1m: pd.DataFrame,
    excluded_dates: frozenset[dt.date],
    holdout_bounds: tuple[dt.date, dt.date],
) -> pd.Series:
    """Compute strictly causal trailing 20-session realized 1-minute volatility (``_pbps``/day).

    Sorts ``bars_1m`` by ``(session_date, ts)``, drops degraded/excluded sessions and
    1-bar phantom sessions, restarts the 20-session roll cleanly across the holdout gap,
    and shifts by 1 session so event day ``d`` uses only sessions strictly prior to ``d``.
    """
    m = bars_1m.sort_values(["session_date", "ts"], ignore_index=True)
    ok = (~m["degraded"]) & (~m["session_date"].isin(excluded_dates))
    m = m.loc[ok].reset_index(drop=True)
    same = (m["session_date"] == m["session_date"].shift(1)) & (
        m["instrument_id"] == m["instrument_id"].shift(1)
    )
    ret_pbps = 1e4 * (m["close"] / m["close"].shift(1) - 1.0)
    m["ret2"] = np.where(same, ret_pbps**2, np.nan)
    daily_var = m.groupby("session_date", sort=True)["ret2"].sum(min_count=1).dropna()

    dv_df = daily_var.to_frame("var")
    dv_df["seg"] = [1 if d > holdout_bounds[1] else 0 for d in dv_df.index]
    rv20_var = dv_df.groupby("seg", sort=False)["var"].transform(
        lambda s: s.shift(1).rolling(20, min_periods=20).mean()
    )
    rv20 = rv20_var.apply(lambda v: math.sqrt(v) if math.isfinite(v) else math.nan)
    rv20.name = "rv20_pbps"
    return rv20


def audit_clock_alignment(
    zn_events: pd.DataFrame,
    zn_bars: pd.DataFrame,
    holdout_bounds: tuple[dt.date, dt.date],
) -> dict[str, Any]:
    """Audit 1-second timestamp alignment on empsit/cpi mornings across MDP2 and MDP3.

    Directly verifies whether any systematic clock offset exists in either data era,
    and records exact bar timings for the 2015-03-06 payrolls anomaly.
    """
    sub_ev = zn_events.loc[
        zn_events["kinds"].isin(["empsit", "cpi"]) & (zn_events["session_date"] < holdout_bounds[0])
    ].reset_index(drop=True)
    grouped = {
        int(k): g.sort_values("ts")
        for k, g in zn_bars.groupby("key", sort=False)
        if isinstance(k, (int, np.integer))
    }
    tk = float(spec(PRIMARY_ROOT).tick)
    rows: list[dict[str, Any]] = []
    march2015: dict[str, Any] = {}

    for _, erow in sub_ev.iterrows():
        g = grouped.get(int(erow["key"]))
        if g is None or g.empty:
            continue
        t0 = pd.Timestamp(erow["time_utc"])
        rel = np.asarray((g["ts"] - t0).dt.total_seconds(), dtype=np.float64)
        cls = np.asarray(g["close"], dtype=np.float64)
        vol = np.asarray(g["volume"], dtype=np.float64)
        pre_i = int(np.searchsorted(rel, -10.0, side="left")) - 1
        if pre_i < 0:
            continue
        p0 = float(cls[pre_i])
        mask = (rel >= -10.0) & (rel < 120.0)
        rel_a, cls_a, vol_a = rel[mask], cls[mask], vol[mask]
        if len(rel_a) == 0:
            continue
        big = np.where(np.abs(cls_a - p0) >= 3.0 * tk)[0]
        first_3tk = float(rel_a[big[0]]) if len(big) > 0 else math.nan
        peak_v = float(rel_a[int(np.argmax(vol_a))])
        era = "MDP2" if erow["session_date"] < MDP2_END_DATE else "MDP3"
        rows.append({"era": era, "first_3tk_s": first_3tk, "peak_vol_s": peak_v})

        if erow["session_date"] == dt.date(2015, 3, 6):
            idx_m2 = np.where(rel == -2.0)[0]
            idx_p62 = np.where(rel == 62.0)[0]
            march2015 = {
                "first_3tk_s": first_3tk,
                "sec_minus2_vol": int(vol[idx_m2[0]]) if len(idx_m2) else None,
                "sec_minus2_close": float(cls[idx_m2[0]]) if len(idx_m2) else None,
                "sec_plus62_vol": int(vol[idx_p62[0]]) if len(idx_p62) else None,
                "sec_plus62_close": float(cls[idx_p62[0]]) if len(idx_p62) else None,
                "peak_vol_s": peak_v,
            }

    df = pd.DataFrame(rows)
    by_era: dict[str, Any] = {}
    for era, grp in df.groupby("era", sort=True):
        by_era[str(era)] = {
            "n_events": len(grp),
            "first_3tk_s_p25": _clean_float(float(grp["first_3tk_s"].quantile(0.25))),
            "first_3tk_s_median": _clean_float(float(grp["first_3tk_s"].median())),
            "first_3tk_s_p75": _clean_float(float(grp["first_3tk_s"].quantile(0.75))),
            "peak_vol_s_median": _clean_float(float(grp["peak_vol_s"].median())),
            "n_first_3tk_before_0s": int((grp["first_3tk_s"] < 0.0).sum()),
        }
    return {"empsit_cpi_dev_plus_val": by_era, "march_6_2015_zn": march2015}


def assert_signal_causal(
    zn_events: pd.DataFrame,
    zn_bars: pd.DataFrame,
    zn_bars_1m: pd.DataFrame,
    *,
    bad_dates: frozenset[dt.date],
    tick_lookup: dict[tuple[str, dt.date], float],
    holdout_bounds: tuple[dt.date, dt.date],
) -> dict[str, Any]:
    """Fail-closed causality proof: future corruption, truncation, and holdout isolation.

    Verifies:
    1. Purity: computing panel and causal signal does not mutate inputs.
    2. Future corruption & truncation across 8 interior cut events on development.
    3. Holdout-gap isolation: corrupting ALL pre-holdout bars (< 2024-01-01) leaves every
       post-holdout (``seen``) signal completely unchanged (Convention 3 proof).
    4. Realized-vol causality: corrupting ``bars_1m`` on/after 3 cut dates leaves
       ``rv20_pbps`` up to each cut date unchanged.
    """
    sub_events = zn_events.iloc[:120].copy().reset_index(drop=True)
    valid_keys = set(sub_events["key"].tolist())
    sub_bars = zn_bars.loc[zn_bars["key"].isin(valid_keys)].copy().reset_index(drop=True)

    bars_snap = sub_bars.copy(deep=True)
    ev_snap = sub_events.copy(deep=True)
    base_panel, _ = build_event_panel_from_bars(
        sub_events,
        sub_bars,
        PRIMARY_ROOT,
        tick_lookup,
        horizons_min=(PRIMARY_HORIZON_MIN,),
        deltas_s=(PRIMARY_DELTA_S,),
    )
    base_sig = compute_causal_signal(base_panel, PRIMARY_ROOT, holdout_bounds=holdout_bounds)
    if not sub_bars.equals(bars_snap) or not sub_events.equals(ev_snap):
        msg = "causality check failed: input DataFrame mutated"
        raise AssertionError(msg)

    rng = np.random.default_rng(RANDOM_SEED)
    cut_positions = np.linspace(30, len(base_sig) - 5, 8, dtype=int)
    checked_dates: list[str] = []

    for pos in cut_positions:
        row_cut = base_sig.iloc[int(pos)]
        t_cut = pd.Timestamp(row_cut["time_utc"]) + pd.Timedelta(seconds=60)
        checked_dates.append(str(row_cut["session_date"]))
        past_base = base_sig.iloc[: int(pos) + 1]

        corrupted = sub_bars.copy()
        fut = corrupted["ts"] >= t_cut
        n_fut = int(fut.sum())
        for col in ("open", "high", "low", "close"):
            corrupted.loc[fut, col] = corrupted.loc[fut, col].to_numpy() * 3.7 + rng.normal(
                0.0, 5.0, size=n_fut
            )
        corrupted.loc[fut, "volume"] = rng.permutation(corrupted.loc[fut, "volume"].to_numpy())

        corr_panel, _ = build_event_panel_from_bars(
            sub_events,
            corrupted,
            PRIMARY_ROOT,
            tick_lookup,
            horizons_min=(PRIMARY_HORIZON_MIN,),
            deltas_s=(PRIMARY_DELTA_S,),
        )
        corr_sig = compute_causal_signal(corr_panel, PRIMARY_ROOT, holdout_bounds=holdout_bounds)
        _assert_past_equal(past_base, corr_sig.iloc[: int(pos) + 1], f"corrupt@{t_cut}")

        trunc_ev = sub_events.loc[sub_events["time_utc"] <= row_cut["time_utc"]].reset_index(
            drop=True
        )
        trunc_bars = sub_bars.loc[sub_bars["ts"] < t_cut].reset_index(drop=True)
        trunc_panel, _ = build_event_panel_from_bars(
            trunc_ev,
            trunc_bars,
            PRIMARY_ROOT,
            tick_lookup,
            horizons_min=(PRIMARY_HORIZON_MIN,),
            deltas_s=(PRIMARY_DELTA_S,),
        )
        trunc_sig = compute_causal_signal(trunc_panel, PRIMARY_ROOT, holdout_bounds=holdout_bounds)
        _assert_past_equal(past_base, trunc_sig, f"truncate@{t_cut}")

    _assert_holdout_restart_isolated(zn_events, zn_bars, tick_lookup, holdout_bounds, rng)
    _assert_rv_causal(zn_bars_1m, bad_dates, holdout_bounds, rng)
    return {
        "passed": True,
        "n_cut_events_checked": len(checked_dates),
        "cut_event_dates": checked_dates,
        "holdout_restart_isolated": True,
        "rv20_causal_checked": True,
    }


def _assert_holdout_restart_isolated(
    zn_events: pd.DataFrame,
    zn_bars: pd.DataFrame,
    tick_lookup: dict[tuple[str, dt.date], float],
    holdout_bounds: tuple[dt.date, dt.date],
    rng: np.random.Generator,
) -> None:
    """Verify corrupting pre-holdout bars cannot alter post-holdout (seen) signals."""
    tail_ev = zn_events.tail(100).copy().reset_index(drop=True)
    tail_bars = zn_bars.loc[zn_bars["key"].isin(set(tail_ev["key"]))].copy().reset_index(drop=True)
    p_base, _ = build_event_panel_from_bars(
        tail_ev,
        tail_bars,
        PRIMARY_ROOT,
        tick_lookup,
        horizons_min=(PRIMARY_HORIZON_MIN,),
        deltas_s=(PRIMARY_DELTA_S,),
    )
    s_base = compute_causal_signal(p_base, PRIMARY_ROOT, holdout_bounds=holdout_bounds)
    seen_base = s_base.loc[s_base["session_date"] > holdout_bounds[1]].reset_index(drop=True)

    corr_bars = tail_bars.copy()
    pre = corr_bars["ts"] < pd.Timestamp(holdout_bounds[0], tz="UTC")
    corr_bars.loc[pre, "close"] = corr_bars.loc[pre, "close"].to_numpy() * 1.9 + rng.normal(
        0.0, 2.0, size=int(pre.sum())
    )
    p_corr, _ = build_event_panel_from_bars(
        tail_ev,
        corr_bars,
        PRIMARY_ROOT,
        tick_lookup,
        horizons_min=(PRIMARY_HORIZON_MIN,),
        deltas_s=(PRIMARY_DELTA_S,),
    )
    s_corr = compute_causal_signal(p_corr, PRIMARY_ROOT, holdout_bounds=holdout_bounds)
    seen_corr = s_corr.loc[s_corr["session_date"] > holdout_bounds[1]].reset_index(drop=True)
    _assert_past_equal(seen_base, seen_corr, "holdout_restart_isolation")


def _assert_past_equal(base: pd.DataFrame, other: pd.DataFrame, label: str) -> None:
    if len(base) != len(other):
        msg = f"causality violation ({label}): length changed {len(base)} vs {len(other)}"
        raise AssertionError(msg)
    for col in ("r1_pbps", "sigma_pbps", "z1", "signal"):
        a = base[col].to_numpy(dtype=np.float64)
        b = other[col].to_numpy(dtype=np.float64)
        if not np.allclose(a, b, atol=1e-12, rtol=0.0, equal_nan=True):
            msg = f"causality violation ({label}): column {col!r} changed"
            raise AssertionError(msg)


def _assert_rv_causal(
    bars_1m: pd.DataFrame,
    bad_dates: frozenset[dt.date],
    holdout_bounds: tuple[dt.date, dt.date],
    rng: np.random.Generator,
) -> None:
    """Verify trailing 20-day realized vol at date ``d`` ignores bars on/after ``d``."""
    sample = bars_1m.loc[bars_1m["session_date"] <= dt.date(2011, 6, 30)].copy()
    base_rv = compute_trailing_20d_rv(sample, bad_dates, holdout_bounds)
    for cut_d in (dt.date(2010, 10, 1), dt.date(2011, 1, 15), dt.date(2011, 4, 15)):
        corrupted = sample.copy()
        fut = corrupted["session_date"] >= cut_d
        corrupted.loc[fut, "close"] = corrupted.loc[fut, "close"].to_numpy() * 2.3 + rng.normal(
            0.0, 3.0, size=int(fut.sum())
        )
        corr_rv = compute_trailing_20d_rv(corrupted, bad_dates, holdout_bounds)
        a = base_rv.loc[base_rv.index <= cut_d].to_numpy(dtype=np.float64)
        b = corr_rv.loc[corr_rv.index <= cut_d].to_numpy(dtype=np.float64)
        if not np.allclose(a, b, atol=1e-12, rtol=0.0, equal_nan=True):
            msg = f"rv20 causality violation at {cut_d}"
            raise AssertionError(msg)


def run_secondary_family(
    panels: dict[str, pd.DataFrame],
    spread_model: dict[str, dict[str, float]],
    windows: dict[str, tuple[dt.date, dt.date]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Evaluate all 216 pre-registered variants and compute Holm + DSR on development."""
    variants: list[dict[str, Any]] = []
    dev_p_two: list[float] = []
    dev_p_pos: list[float] = []
    dev_per_event_srs: list[float] = []
    dev_net_series: list[npt.NDArray[np.float64]] = []
    h_bounds = windows["holdout"]

    for root in ROOTS:
        sp_ticks = spread_model[root]["median_spread_ticks"]
        for signal_form, k_val in SIGNAL_SPECS:
            df_sig = compute_causal_signal(
                panels[root],
                root,
                holdout_bounds=h_bounds,
                signal_form=signal_form,
                threshold_k=k_val,
                direction=-1.0,
            )
            for h_m in HORIZONS_MIN:
                for d_s in DELTAS_S:
                    tag = f"h{h_m}_d{d_s}"
                    df_pnl = attach_pnl(
                        df_sig,
                        root,
                        sp_ticks,
                        p_in_col=f"p_in_{tag}_pts",
                        fwd_col=f"fwd_{tag}_pbps",
                    )
                    entry = _build_variant_record(
                        df_pnl,
                        root=root,
                        h_m=h_m,
                        d_s=d_s,
                        signal_form=signal_form,
                        k_val=k_val,
                        windows=windows,
                    )
                    variants.append(entry)
                    _record_dev_testing_stats(
                        slice_window(df_pnl, windows["development"]),
                        entry["development"],
                        p_two=dev_p_two,
                        p_pos=dev_p_pos,
                        srs=dev_per_event_srs,
                        series_list=dev_net_series,
                    )

    adj_two = holm_bonferroni(dev_p_two)
    adj_pos = holm_bonferroni(dev_p_pos)
    for idx, var in enumerate(variants):
        var["dev_p_two_sided"] = _clean_float(dev_p_two[idx])
        var["dev_p_one_sided_pos"] = _clean_float(dev_p_pos[idx])
        var["dev_holm_p_two_sided"] = _clean_float(adj_two[idx])
        var["dev_holm_p_one_sided_pos"] = _clean_float(adj_pos[idx])

    best_idx = int(
        np.nanargmax(
            [
                v["development"]["sharpe_ann"]
                if v["development"]["sharpe_ann"] is not None
                else -1e9
                for v in variants
            ]
        )
    )
    best_var = variants[best_idx]
    dsr_216 = deflated_sharpe_ratio(dev_net_series[best_idx], dev_per_event_srs, len(variants))
    mt_info = {
        "secondary_family_size": len(variants),
        "n_positive_net_dev": sum(
            1 for v in variants if (v["development"]["mean_net_pbps"] or -1.0) > 0.0
        ),
        "n_surviving_holm_one_sided_pos_05": sum(1 for p in adj_pos if p < 0.05),
        "n_surviving_holm_two_sided_05": sum(1 for p in adj_two if p < 0.05),
        "n_surviving_holm_two_sided_pos_sign_05": sum(
            1
            for p, v in zip(adj_two, variants, strict=True)
            if p < 0.05 and (v["development"]["mean_net_pbps"] or -1.0) > 0.0
        ),
        "best_secondary_dev": {
            "root": best_var["root"],
            "horizon_min": best_var["horizon_min"],
            "delta_s": best_var["delta_s"],
            "signal_form": best_var["signal_form"],
            "threshold_k": best_var["threshold_k"],
            "development": best_var["development"],
            "validation": best_var["validation"],
            "seen": best_var["seen"],
            "per_trade": best_var["per_trade"],
            "dev_holm_p_one_sided_pos": best_var["dev_holm_p_one_sided_pos"],
            "dev_holm_p_two_sided": best_var["dev_holm_p_two_sided"],
            "dsr_n216": dsr_216,
        },
        "_dev_per_event_srs": dev_per_event_srs,
        "_best_dev_returns": dev_net_series[best_idx],
    }
    return variants, mt_info


def _build_variant_record(
    df_pnl: pd.DataFrame,
    *,
    root: str,
    h_m: int,
    d_s: int,
    signal_form: str,
    k_val: float | None,
    windows: dict[str, tuple[dt.date, dt.date]],
) -> dict[str, Any]:
    is_prim = (
        root == PRIMARY_ROOT
        and h_m == PRIMARY_HORIZON_MIN
        and d_s == PRIMARY_DELTA_S
        and signal_form == "continuous"
    )
    rec: dict[str, Any] = {
        "root": root,
        "horizon_min": h_m,
        "delta_s": d_s,
        "signal_form": signal_form,
        "threshold_k": k_val,
        "is_primary": is_prim,
        "per_trade": {},
    }
    for wname in ("development", "validation", "seen"):
        sub = slice_window(df_pnl, windows[wname])
        yrs = window_active_years(
            sub, windows[wname], has_burnin=(wname in ("development", "seen"))
        )
        rec[wname] = summarize_window(sub, yrs)
        rec["per_trade"][wname] = summarize_per_trade(sub)
    return rec


def _record_dev_testing_stats(
    sub_dev: pd.DataFrame,
    summary_dev: dict[str, Any],
    *,
    p_two: list[float],
    p_pos: list[float],
    srs: list[float],
    series_list: list[npt.NDArray[np.float64]],
) -> None:
    arr = sub_dev["net_pbps"].to_numpy(dtype=np.float64)
    series_list.append(arr)
    t_val = summary_dev["nw_t"]
    n_obs = int(summary_dev["n_events"])
    if t_val is not None and n_obs > 2:
        p_two.append(float(2.0 * stats.t.sf(abs(t_val), df=n_obs - 1)))
        p_pos.append(float(stats.t.sf(t_val, df=n_obs - 1)))
    else:
        p_two.append(1.0)
        p_pos.append(1.0)
    sd = float(np.std(arr, ddof=1)) if len(arr) > 1 else math.nan
    srs.append(float(np.mean(arr)) / sd if (len(arr) > 1 and sd > 0.0) else math.nan)


def run_exploratory_variants(
    panels: dict[str, pd.DataFrame],
    spread_model: dict[str, dict[str, float]],
    windows: dict[str, tuple[dt.date, dt.date]],
) -> tuple[list[dict[str, Any]], list[float], list[npt.NDArray[np.float64]]]:
    """Evaluate 11 clearly labelled Part-A EXPLORATORY mechanism diagnostics."""
    out: list[dict[str, Any]] = []
    dev_srs: list[float] = []
    dev_returns: list[npt.NDArray[np.float64]] = []
    h_bounds = windows["holdout"]

    def _add(
        name: str,
        description: str,
        root: str,
        df_pnl: pd.DataFrame,
        r1_col: str = "r1_pbps",
    ) -> None:
        rec: dict[str, Any] = {
            "name": name,
            "label": "EXPLORATORY",
            "description": description,
            "root": root,
            "per_trade": {},
        }
        for wname in ("development", "validation", "seen"):
            sub = slice_window(df_pnl, windows[wname])
            yrs = window_active_years(
                sub, windows[wname], has_burnin=(wname in ("development", "seen"))
            )
            rec[wname] = summarize_window(sub, yrs, r1_col=r1_col)
            rec["per_trade"][wname] = summarize_per_trade(sub)
        out.append(rec)
        arr = slice_window(df_pnl, windows["development"])["net_pbps"].to_numpy(dtype=np.float64)
        dev_returns.append(arr)
        sd = float(np.std(arr, ddof=1)) if len(arr) > 1 else math.nan
        dev_srs.append(float(np.mean(arr)) / sd if (len(arr) > 1 and sd > 0.0) else math.nan)

    # E1-E6: Continuation (+z1) across all 6 roots, h=30m, delta=1s.
    for root in ROOTS:
        sp_tk = spread_model[root]["median_spread_ticks"]
        sig = compute_causal_signal(panels[root], root, holdout_bounds=h_bounds, direction=1.0)
        pnl = attach_pnl(sig, root, sp_tk, p_in_col="p_in_h30_d1_pts", fwd_col="fwd_h30_d1_pbps")
        _add(
            f"continuation_{root}_h30_d1", f"Opposite-sign continuation (+z1) on {root}", root, pnl
        )

    zn_tk = spread_model[PRIMARY_ROOT]["median_spread_ticks"]
    # E7-E9: Sub-minute 5-second reversal on ZN.
    sig_5s = compute_causal_signal(
        panels[PRIMARY_ROOT],
        PRIMARY_ROOT,
        holdout_bounds=h_bounds,
        direction=-1.0,
        r1_col="r5s_pbps",
    )
    for label, desc in (
        ("to60s", "Sub-minute 5s reversal (08:30:06 -> 08:31:00)"),
        ("to5m", "Sub-minute 5s reversal (08:30:06 -> 08:35:06)"),
        ("to30m", "Sub-minute 5s reversal (08:30:06 -> 09:00:06)"),
    ):
        pnl = attach_pnl(
            sig_5s,
            PRIMARY_ROOT,
            zn_tk,
            p_in_col=f"p_in_sub5s_{label}_pts",
            fwd_col=f"fwd_sub5s_{label}_pbps",
        )
        _add(f"subminute_5s_rev_{label}", desc, PRIMARY_ROOT, pnl, r1_col="r5s_pbps")

    # E10: Pre-10s anchor reversal on ZN.
    sig_pre10 = compute_causal_signal(
        panels[PRIMARY_ROOT],
        PRIMARY_ROOT,
        holdout_bounds=h_bounds,
        direction=-1.0,
        r1_col="r1_pre10_pbps",
    )
    pnl_pre10 = attach_pnl(
        sig_pre10, PRIMARY_ROOT, zn_tk, p_in_col="p_in_h30_d1_pts", fwd_col="fwd_h30_d1_pbps"
    )
    _add(
        "zn_pre10s_anchor_rev",
        "Primary ZN reversal with P_- anchored strictly before 08:29:50",
        PRIMARY_ROOT,
        pnl_pre10,
        r1_col="r1_pre10_pbps",
    )

    # E11: Within-kind trailing 12-event median scaling on ZN.
    sig_kind = compute_causal_signal(
        panels[PRIMARY_ROOT],
        PRIMARY_ROOT,
        holdout_bounds=h_bounds,
        direction=-1.0,
        scale_mode="within_kind12",
    )
    pnl_kind = attach_pnl(
        sig_kind, PRIMARY_ROOT, zn_tk, p_in_col="p_in_h30_d1_pts", fwd_col="fwd_h30_d1_pbps"
    )
    _add(
        "zn_within_kind_scale_rev",
        "Primary ZN reversal scaled by within-kind trailing 12-event median |r1|",
        PRIMARY_ROOT,
        pnl_kind,
    )
    return out, dev_srs, dev_returns


def run_delay_decay(
    zn_panel: pd.DataFrame,
    zn_spread_ticks: float,
    windows: dict[str, tuple[dt.date, dt.date]],
) -> tuple[dict[str, dict[str, Any]], list[float]]:
    """Evaluate ZN continuous reversal across delta in [1, 2, 5, 10, 15, 30, 60, 120, 300]s."""
    sig = compute_causal_signal(
        zn_panel, PRIMARY_ROOT, holdout_bounds=windows["holdout"], direction=-1.0
    )
    out: dict[str, dict[str, Any]] = {w: {} for w in ("development", "validation", "seen")}
    extra_dev_srs: list[float] = []

    for d_s in DELAY_GRID_S:
        tag = f"h{PRIMARY_HORIZON_MIN}_d{d_s}"
        pnl = attach_pnl(
            sig,
            PRIMARY_ROOT,
            zn_spread_ticks,
            p_in_col=f"p_in_{tag}_pts",
            fwd_col=f"fwd_{tag}_pbps",
        )
        for wname in ("development", "validation", "seen"):
            sub = slice_window(pnl, windows[wname])
            yrs = window_active_years(
                sub, windows[wname], has_burnin=(wname in ("development", "seen"))
            )
            out[wname][str(d_s)] = summarize_window(sub, yrs)
        if d_s in EXTRA_DELAYS_S:
            arr = slice_window(pnl, windows["development"])["net_pbps"].to_numpy(dtype=np.float64)
            sd = float(np.std(arr, ddof=1)) if len(arr) > 1 else math.nan
            extra_dev_srs.append(float(np.mean(arr)) / sd if sd > 0 else math.nan)
    return out, extra_dev_srs


def _build_non_release_events_for_root(inputs: StudyInputs, root: str) -> pd.DataFrame:
    """Build candidate non-release weekday 08:30 ET event table for ``root``."""
    ev_dates = set(inputs.events["session_date"].tolist())
    excl = (
        inputs.degraded_dates
        | quality_action_dates(inputs.quality, root, actions=("exclude", "separate"))
        | ev_dates
    )
    sub_rolls = inputs.rolls.loc[inputs.rolls["root"] == root]
    nr = sub_rolls.loc[(~sub_rolls["sdate"].isin(excl)) & (~sub_rolls["rolled"])].sort_values(
        "sdate"
    )
    nr_dates = nr["sdate"].tolist()
    times_utc = (
        pd.to_datetime([f"{d} 08:30:00" for d in nr_dates]).tz_localize(NY_TZ).tz_convert("UTC")
    )
    return pd.DataFrame(
        {
            "key": np.arange(len(nr_dates), dtype=np.int64),
            "session_date": nr_dates,
            "time_utc": times_utc,
            "kinds": "non_release",
        }
    )


def run_non_release_placebo(
    inputs: StudyInputs,
    zn_spread_ticks: float,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Placebo 1: same 08:30/08:31 clock on non-release weekdays (ZN).

    Also returns the ZN non-release panel so Part B can reuse it without reloading.
    """
    nr_ev = _build_non_release_events_for_root(inputs, PRIMARY_ROOT)
    bars = load_event_bars_1s(PRIMARY_ROOT, nr_ev, pre_min=5, post_min=35)
    panel, drop_stats = build_event_panel_from_bars(
        nr_ev,
        bars,
        PRIMARY_ROOT,
        inputs.tick_lookup,
        horizons_min=(PRIMARY_HORIZON_MIN,),
        deltas_s=(PRIMARY_DELTA_S,),
    )
    sig = compute_causal_signal(
        panel, PRIMARY_ROOT, holdout_bounds=inputs.windows["holdout"], direction=-1.0
    )
    pnl = attach_pnl(
        sig, PRIMARY_ROOT, zn_spread_ticks, p_in_col="p_in_h30_d1_pts", fwd_col="fwd_h30_d1_pbps"
    )
    result: dict[str, Any] = {
        "drop_stats": drop_stats,
        "zero_sigma_count": int(pnl["zero_sigma_flagged"].sum()),
    }
    for wname in ("development", "validation", "seen"):
        sub = slice_window(pnl, inputs.windows[wname])
        yrs = window_active_years(
            sub, inputs.windows[wname], has_burnin=(wname in ("development", "seen"))
        )
        summary = summarize_window(sub, yrs)
        summary["gross_nw_t"] = _clean_float(
            newey_west_mean_t(sub["gross_pbps"].to_numpy(dtype=np.float64), maxlags=1)
        )
        result[wname] = summary

    dev = slice_window(pnl, inputs.windows["development"]).copy()
    dev["dow"] = pd.to_datetime(dev["session_date"]).dt.day_name()
    dev_yrs = window_active_years(dev, inputs.windows["development"], has_burnin=True)
    by_dow: dict[str, Any] = {}
    for dow in ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday"):
        sub_d = dev.loc[dev["dow"] == dow]
        s_dow = summarize_window(sub_d, dev_yrs)
        s_dow["gross_nw_t"] = _clean_float(
            newey_west_mean_t(sub_d["gross_pbps"].to_numpy(dtype=np.float64), maxlags=1)
        )
        s_dow["mean_abs_r1_pbps"] = _clean_float(float(sub_d["r1_pbps"].abs().mean()))
        by_dow[dow] = s_dow
    result["development_by_weekday"] = by_dow
    return result, panel


def run_random_minute_placebo(
    zn_events: pd.DataFrame,
    zn_spread_ticks: float,
    tick_lookup: dict[tuple[str, dt.date], float],
    windows: dict[str, tuple[dt.date, dt.date]],
) -> dict[str, Any]:
    """Placebo 2: release days with a random minute in [09:30, 11:30) NY instead of 08:30."""
    win = pd.DataFrame(
        {
            "key": zn_events["key"].to_numpy(dtype=np.int64),
            "start": zn_events["time_utc"] + pd.Timedelta(minutes=55),
            "end": zn_events["time_utc"] + pd.Timedelta(minutes=215),
        }
    )
    bars = gk112.bars_1s_windows(PRIMARY_ROOT, win).sort_values(["key", "ts"], ignore_index=True)
    grouped: dict[
        int, tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], npt.NDArray[np.float64]]
    ] = {}
    t_base_map = dict(zip(zn_events["key"], zn_events["time_utc"], strict=True))
    for k, g in bars.groupby("key", sort=False):
        if isinstance(k, (int, np.integer)):
            t0 = pd.Timestamp(t_base_map[int(k)])
            grouped[int(k)] = (
                (g["ts"] - t0).dt.total_seconds().to_numpy(dtype=np.float64),
                g["open"].to_numpy(dtype=np.float64),
                g["close"].to_numpy(dtype=np.float64),
            )

    rng = np.random.default_rng(RANDOM_SEED)
    first_draw: dict[str, Any] = {}
    mc_dev_net: list[float] = []
    mc_dev_gross: list[float] = []
    mc_dev_t: list[float] = []
    mc_dev_ic: list[float] = []

    for draw in range(MC_RANDOM_MINUTE_DRAWS):
        offsets_min = rng.integers(60, 180, size=len(zn_events))
        pnl = _eval_shifted_minutes(
            zn_events,
            grouped,
            offsets_min,
            zn_spread_ticks=zn_spread_ticks,
            tick_lookup=tick_lookup,
            holdout_bounds=windows["holdout"],
        )
        dev = slice_window(pnl, windows["development"])
        dev_yrs = window_active_years(dev, windows["development"], has_burnin=True)
        dev_sum = summarize_window(dev, dev_yrs)
        if draw == 0:
            for wname in ("development", "validation", "seen"):
                sub = slice_window(pnl, windows[wname])
                yrs = window_active_years(
                    sub, windows[wname], has_burnin=(wname in ("development", "seen"))
                )
                first_draw[wname] = summarize_window(sub, yrs)
        if dev_sum["mean_net_pbps"] is not None:
            mc_dev_net.append(float(dev_sum["mean_net_pbps"]))
        if dev_sum["mean_gross_pbps"] is not None:
            mc_dev_gross.append(float(dev_sum["mean_gross_pbps"]))
        if dev_sum["nw_t"] is not None:
            mc_dev_t.append(float(dev_sum["nw_t"]))
        if dev_sum["ic_spearman"] is not None:
            mc_dev_ic.append(float(dev_sum["ic_spearman"]))

    return {
        "single_draw_seed42": first_draw,
        "mc_development_summary": {
            "n_draws": MC_RANDOM_MINUTE_DRAWS,
            "mean_gross_pbps_avg": _clean_float(float(np.mean(mc_dev_gross))),
            "mean_net_pbps_avg": _clean_float(float(np.mean(mc_dev_net))),
            "nw_t_avg": _clean_float(float(np.mean(mc_dev_t))),
            "ic_spearman_avg": _clean_float(float(np.mean(mc_dev_ic))),
            "ic_spearman_p05": _clean_float(float(np.quantile(mc_dev_ic, 0.05))),
            "ic_spearman_p95": _clean_float(float(np.quantile(mc_dev_ic, 0.95))),
        },
    }


def _eval_shifted_minutes(
    zn_events: pd.DataFrame,
    grouped: dict[
        int, tuple[npt.NDArray[np.float64], npt.NDArray[np.float64], npt.NDArray[np.float64]]
    ],
    offsets_min: npt.NDArray[np.int64],
    *,
    zn_spread_ticks: float,
    tick_lookup: dict[tuple[str, dt.date], float],
    holdout_bounds: tuple[dt.date, dt.date],
) -> pd.DataFrame:
    default_tk = float(spec(PRIMARY_ROOT).tick)
    rows: list[dict[str, Any]] = []
    for pos, (_, erow) in enumerate(zn_events.iterrows()):
        k = int(erow["key"])
        arrs = grouped.get(k)
        if arrs is None:
            continue
        rel_s, opens, closes = arrs
        shift_s = float(offsets_min[pos]) * 60.0
        p1_i0 = int(np.searchsorted(rel_s, shift_s - 60.0, side="left"))
        p1_i1 = int(np.searchsorted(rel_s, shift_s, side="left"))
        m1_i1 = int(np.searchsorted(rel_s, shift_s + 60.0, side="left"))
        if p1_i0 >= p1_i1 or p1_i1 >= m1_i1:
            continue
        p_pre = float(closes[p1_i1 - 1])
        p_1 = float(closes[m1_i1 - 1])
        p_in, _, p_out, _ = _extract_trade_pair(
            rel_s, opens, closes, shift_s + 61.0, shift_s + 1861.0
        )
        if not (math.isfinite(p_in) and math.isfinite(p_out)):
            continue
        sdate = erow["session_date"]
        rows.append(
            {
                "key": k,
                "session_date": sdate,
                "time_utc": erow["time_utc"],
                "kinds": str(erow["kinds"]),
                "tick_pts": tick_lookup.get((PRIMARY_ROOT, sdate), default_tk),
                "p_pre_pts": p_pre,
                "p_1_pts": p_1,
                "r1_pbps": 1e4 * (p_1 - p_pre) / p_pre,
                "p_in_h30_d1_pts": p_in,
                "fwd_h30_d1_pbps": 1e4 * (p_out - p_in) / p_in,
            }
        )
    panel = pd.DataFrame(rows).sort_values("time_utc", ignore_index=True)
    sig = compute_causal_signal(panel, PRIMARY_ROOT, holdout_bounds=holdout_bounds, direction=-1.0)
    return attach_pnl(
        sig, PRIMARY_ROOT, zn_spread_ticks, p_in_col="p_in_h30_d1_pts", fwd_col="fwd_h30_d1_pbps"
    )


def run_sign_flip_and_shuffle(
    zn_primary_pnl: pd.DataFrame,
    windows: dict[str, tuple[dt.date, dt.date]],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Placebo 3: sign-flip pipeline symmetry check and 1,000-permutation event shuffle."""
    sign_flip: dict[str, Any] = {}
    shuffled: dict[str, Any] = {}
    rng = np.random.default_rng(RANDOM_SEED)

    for wname in ("development", "validation", "seen"):
        sub = slice_window(zn_primary_pnl, windows[wname])
        yrs = window_active_years(
            sub, windows[wname], has_burnin=(wname in ("development", "seen"))
        )
        flipped = sub.copy()
        flipped["signal"] = -flipped["signal"]
        flipped["gross_pbps"] = -flipped["gross_pbps"]
        flipped["net_pbps"] = (
            flipped["gross_pbps"] - flipped["signal"].abs() * flipped["cost_pbps_roundtrip"]
        )
        sign_flip[wname] = summarize_window(flipped, yrs)

        sig_arr = sub["signal"].to_numpy(dtype=np.float64)
        fwd_arr = sub["fwd_ret_pbps"].to_numpy(dtype=np.float64)
        cost_paid = np.abs(sig_arr) * sub["cost_pbps_roundtrip"].to_numpy(dtype=np.float64)
        obs_gross = float(np.mean(sig_arr * fwd_arr))
        obs_ic = float(stats.spearmanr(sig_arr, fwd_arr).statistic)

        perm_gross = np.empty(SHUFFLE_PERMS, dtype=np.float64)
        perm_net = np.empty(SHUFFLE_PERMS, dtype=np.float64)
        perm_ic = np.empty(SHUFFLE_PERMS, dtype=np.float64)
        for i in range(SHUFFLE_PERMS):
            idx = rng.permutation(len(sig_arr))
            ps = sig_arr[idx]
            pg = ps * fwd_arr
            perm_gross[i] = float(np.mean(pg))
            perm_net[i] = float(np.mean(pg - cost_paid[idx]))
            perm_ic[i] = float(stats.spearmanr(ps, fwd_arr).statistic)

        shuffled[wname] = {
            "n_permutations": SHUFFLE_PERMS,
            "mean_gross_pbps": _clean_float(float(np.mean(perm_gross))),
            "sd_gross_pbps": _clean_float(float(np.std(perm_gross, ddof=1))),
            "mean_net_pbps": _clean_float(float(np.mean(perm_net))),
            "mean_ic_spearman": _clean_float(float(np.mean(perm_ic))),
            "sd_ic_spearman": _clean_float(float(np.std(perm_ic, ddof=1))),
            "perm_p_two_sided_gross": _clean_float(
                float(np.mean(np.abs(perm_gross) >= abs(obs_gross)))
            ),
            "perm_p_two_sided_ic": _clean_float(float(np.mean(np.abs(perm_ic) >= abs(obs_ic)))),
        }
    return sign_flip, shuffled


def compute_bbo_mid_verification(
    inputs: StudyInputs,
    zn_events: pd.DataFrame,
    zn_bars: pd.DataFrame,
) -> dict[str, Any]:
    """Compare trade-price returns against BBO-1S mid and executable quotes on seen days."""
    sp = inputs.spreads
    excl = inputs.degraded_dates | quality_action_dates(
        inputs.quality, PRIMARY_ROOT, actions=("exclude",)
    )
    sp_zn = sp.loc[(sp["root"] == PRIMARY_ROOT) & (~sp["session_date"].isin(excl))].copy()
    sp_zn["mid"] = 0.5 * (sp_zn["bid_px_00"] + sp_zn["ask_px_00"])
    sp_dates = set(sp_zn["session_date"].unique())
    ev_sub = zn_events.loc[zn_events["session_date"].isin(sp_dates)].reset_index(drop=True)
    sp_map = {d: g.sort_values("ts") for d, g in sp_zn.groupby("session_date")}
    bar_map = {
        int(k): g.sort_values("ts")
        for k, g in zn_bars.groupby("key", sort=False)
        if isinstance(k, (int, np.integer))
    }
    tk = spec(PRIMARY_ROOT).tick
    rows: list[dict[str, float]] = []

    for _, erow in ev_sub.iterrows():
        k = int(erow["key"])
        t0 = pd.Timestamp(erow["time_utc"])
        bk = bar_map.get(k)
        sk = sp_map.get(erow["session_date"])
        if bk is None or sk is None:
            continue
        b_rel = np.asarray((bk["ts"] - t0).dt.total_seconds(), dtype=np.float64)
        s_rel = np.asarray((sk["ts"] - t0).dt.total_seconds(), dtype=np.float64)
        p_pre = float(bk["close"].to_numpy()[int(np.searchsorted(b_rel, 0.0)) - 1])
        p_1 = float(bk["close"].to_numpy()[int(np.searchsorted(b_rel, 60.0)) - 1])
        p_in, p_in_c, p_out, _ = _extract_trade_pair(
            b_rel,
            np.asarray(bk["open"], dtype=np.float64),
            np.asarray(bk["close"], dtype=np.float64),
            61.0,
            1861.0,
        )
        si0 = int(np.searchsorted(s_rel, 61.0, side="left"))
        si1 = int(np.searchsorted(s_rel, 1861.0, side="left")) - 1
        if si0 > si1 or not math.isfinite(p_in):
            continue
        m_in = float(sk["mid"].to_numpy()[si0])
        m_out = float(sk["mid"].to_numpy()[si1])
        bid_in = float(sk["bid_px_00"].to_numpy()[si0])
        ask_in = float(sk["ask_px_00"].to_numpy()[si0])
        bid_out = float(sk["bid_px_00"].to_numpy()[si1])
        ask_out = float(sk["ask_px_00"].to_numpy()[si1])

        r1 = 1e4 * (p_1 - p_pre) / p_pre
        sgn = -float(np.sign(r1))
        exec_ret = (
            1e4 * (bid_out - ask_in) / ask_in
            if sgn > 0
            else (1e4 * (bid_in - ask_out) / bid_in if sgn < 0 else 0.0)
        )
        rows.append(
            {
                "rev_trade_open_pbps": sgn * 1e4 * (p_out - p_in) / p_in,
                "rev_trade_close_pbps": sgn * 1e4 * (p_out - p_in_c) / p_in_c,
                "rev_mid_pbps": sgn * 1e4 * (m_out - m_in) / m_in,
                "rev_exec_bbo_pbps": exec_ret,
                "signed_entry_bias_ticks": float(np.sign(r1)) * (p_in - m_in) / tk,
            }
        )

    df = pd.DataFrame(rows)
    return {
        "n_events": len(df),
        "mean_rev_trade_open_pbps": _clean_float(float(df["rev_trade_open_pbps"].mean())),
        "mean_rev_trade_close_pbps": _clean_float(float(df["rev_trade_close_pbps"].mean())),
        "mean_rev_mid_pbps": _clean_float(float(df["rev_mid_pbps"].mean())),
        "mean_rev_exec_bbo_pbps": _clean_float(float(df["rev_exec_bbo_pbps"].mean())),
        "mean_trade_minus_mid_pbps": _clean_float(
            float((df["rev_trade_open_pbps"] - df["rev_mid_pbps"]).mean())
        ),
        "mean_signed_entry_bias_ticks": _clean_float(float(df["signed_entry_bias_ticks"].mean())),
    }


def compute_breakdowns(
    zn_pnl: pd.DataFrame,
    root_pnls: dict[str, pd.DataFrame],
    rv20: pd.Series,
    windows: dict[str, tuple[dt.date, dt.date]],
) -> dict[str, Any]:
    """Build by_kind, by_root (with per-trade sibling), by_year, by_vol_tercile, by_era."""
    by_kind: dict[str, dict[str, Any]] = {}
    by_root: dict[str, dict[str, Any]] = {}
    by_root_per_trade: dict[str, dict[str, Any]] = {}
    for wname in ("development", "validation", "seen"):
        sub_zn = slice_window(zn_pnl, windows[wname])
        has_bi = wname in ("development", "seen")
        yrs_zn = window_active_years(sub_zn, windows[wname], has_burnin=has_bi)
        by_kind[wname] = {
            str(k): summarize_window(g, yrs_zn) for k, g in sub_zn.groupby("kinds", sort=True)
        }
        by_root[wname] = {}
        by_root_per_trade[wname] = {}
        for root in ROOTS:
            sub_r = slice_window(root_pnls[root], windows[wname])
            yrs_r = window_active_years(sub_r, windows[wname], has_burnin=has_bi)
            by_root[wname][root] = summarize_window(sub_r, yrs_r)
            by_root_per_trade[wname][root] = summarize_per_trade(sub_r)

    by_year = _compute_by_year(zn_pnl, windows)
    by_vol = _compute_by_vol_tercile(zn_pnl, rv20, windows)
    by_era = _compute_by_era(zn_pnl, windows)
    return {
        "by_kind": by_kind,
        "by_root": by_root,
        "by_root_per_trade": by_root_per_trade,
        "by_year": by_year,
        "by_vol_tercile": by_vol,
        "by_era": by_era,
    }


def _compute_by_year(
    pnl_df: pd.DataFrame,
    windows: dict[str, tuple[dt.date, dt.date]],
    *,
    r1_col: str = "r1_pbps",
) -> dict[str, Any]:
    out: dict[str, Any] = {}
    df = pnl_df.copy()
    df["year"] = [d.year for d in df["session_date"]]
    for yr, grp in df.groupby("year", sort=True):
        if not isinstance(yr, (int, np.integer)):
            continue
        yr_int = int(yr)
        y_start = dt.date(yr_int, 1, 1)
        y_end = dt.date(yr_int, 12, 31)
        if yr_int == 2010:
            y_start = grp["session_date"].iloc[0]
        elif yr_int == 2026:
            y_start = grp["session_date"].iloc[0]
            y_end = windows["seen"][1]
        yrs = max(((y_end - y_start).days + 1) / 365.25, 1.0 / 365.25)
        out[str(yr_int)] = summarize_window(grp, yrs, r1_col=r1_col)
    return out


def _compute_by_vol_tercile(
    pnl_df: pd.DataFrame,
    rv20: pd.Series,
    windows: dict[str, tuple[dt.date, dt.date]],
    *,
    r1_col: str = "r1_pbps",
) -> dict[str, Any]:
    df = pnl_df.copy()
    df["rv20_pbps"] = df["session_date"].map(rv20.to_dict())
    dev = slice_window(df, windows["development"]).dropna(subset=["rv20_pbps"])
    q33 = float(dev["rv20_pbps"].quantile(1.0 / 3.0))
    q67 = float(dev["rv20_pbps"].quantile(2.0 / 3.0))

    def _bucket(val: float) -> str:
        if not math.isfinite(val):
            return "missing"
        if val <= q33:
            return "low"
        if val <= q67:
            return "mid"
        return "high"

    df["vol_tercile"] = [_bucket(float(v)) for v in df["rv20_pbps"]]
    out: dict[str, Any] = {
        "thresholds_dev_pbps_day": [round(q33, 4), round(q67, 4)],
        "missing_rv20_events": {
            w: int((slice_window(df, windows[w])["vol_tercile"] == "missing").sum())
            for w in ("development", "validation", "seen")
        },
    }
    for wname in ("development", "validation", "seen"):
        sub = slice_window(df, windows[wname])
        has_bi = wname in ("development", "seen")
        yrs = window_active_years(sub, windows[wname], has_burnin=has_bi)
        out[wname] = {
            tier: summarize_window(sub.loc[sub["vol_tercile"] == tier], yrs, r1_col=r1_col)
            for tier in ("low", "mid", "high")
        }
    return out


def _compute_by_era(
    pnl_df: pd.DataFrame,
    windows: dict[str, tuple[dt.date, dt.date]],
    *,
    r1_col: str = "r1_pbps",
) -> dict[str, Any]:
    dev = slice_window(pnl_df, windows["development"])
    val = slice_window(pnl_df, windows["validation"])
    seen = slice_window(pnl_df, windows["seen"])

    mdp2 = dev.loc[dev["session_date"] < MDP2_END_DATE]
    mdp3_dev = dev.loc[dev["session_date"] >= MDP2_END_DATE]
    mdp3_dv = pd.concat([mdp3_dev, val], ignore_index=True)

    mdp2_yrs = ((MDP2_END_DATE - mdp2["session_date"].iloc[0]).days) / 365.25
    mdp3_dev_yrs = ((windows["development"][1] - MDP2_END_DATE).days + 1) / 365.25
    val_yrs = window_active_years(val, windows["validation"], has_burnin=False)
    seen_yrs = window_active_years(seen, windows["seen"], has_burnin=True)
    return {
        "mdp2": summarize_window(mdp2, mdp2_yrs, r1_col=r1_col),
        "mdp3_dev": summarize_window(mdp3_dev, mdp3_dev_yrs, r1_col=r1_col),
        "mdp3_val": summarize_window(val, val_yrs, r1_col=r1_col),
        "mdp3_dev_plus_val": summarize_window(mdp3_dv, mdp3_dev_yrs + val_yrs, r1_col=r1_col),
        "mdp3_seen": summarize_window(seen, seen_yrs, r1_col=r1_col),
    }


def evaluate_kill_criteria_and_gates(
    *,
    primary_dev: dict[str, Any],
    primary_val: dict[str, Any],
    pooled_dv: dict[str, Any],
    placebo_nr_dev: dict[str, Any],
    delay_dev: dict[str, dict[str, Any]],
    by_root_dev: dict[str, dict[str, Any]],
    by_era: dict[str, Any],
    g4_dev: dict[str, Any],
) -> tuple[dict[str, Any], dict[str, Any]]:
    """Evaluate every pre-registered kill criterion (1-5) and gate (G0-G5).

    Enforces Convention 7: KC4 is ``not_applicable`` when the delay-1s net mean <= 0.
    """
    dev_net = float(primary_dev["mean_net_pbps"] or 0.0)
    dev_t = float(primary_dev["nw_t"] or 0.0)
    val_net = float(primary_val["mean_net_pbps"] or 0.0)
    nr_net = float(placebo_nr_dev["mean_net_pbps"] or 0.0)
    nr_gross = float(placebo_nr_dev["mean_gross_pbps"] or 0.0)
    nr_gross_t = float(placebo_nr_dev["gross_nw_t"] or 0.0)
    d1_net = float(delay_dev["1"]["mean_net_pbps"] or 0.0)
    d5_net = float(delay_dev["5"]["mean_net_pbps"] or 0.0)
    d60_net = float(delay_dev["60"]["mean_net_pbps"] or 0.0)

    kc1_triggered = (dev_net <= 0.0) or (dev_t < 2.5)
    kc2_triggered = (val_net <= 0.0) or (dev_net > 0.0 and val_net < dev_net / 3.0)
    kc3_triggered = (nr_net > 0.0) and (float(placebo_nr_dev["nw_t"] or 0.0) >= 2.0)

    if d1_net > 0.0:
        kc4_ratio: float | None = d60_net / d1_net
        kc4_triggered: bool | None = kc4_ratio < 0.5
        kc4_status = "triggered_reject" if kc4_triggered else "passed"
        kc4_note = f"60s/1s net retention ratio = {kc4_ratio:.3f}."
    else:
        kc4_ratio = None
        kc4_triggered = None
        kc4_status = "not_applicable"
        kc4_note = (
            f"Not applicable: baseline delta=1s net mean is non-positive ({d1_net:+.3f} pbps), "
            "so there is no positive reversal to decay."
        )

    kill_criteria = {
        "kc1_dev_positive_and_t_ge_2_5": {
            "status": "triggered_reject" if kc1_triggered else "passed",
            "triggered_reject": kc1_triggered,
            "dev_mean_net_pbps": dev_net,
            "dev_nw_t": dev_t,
        },
        "kc2_val_positive_and_ge_third_dev": {
            "status": "triggered_reject" if kc2_triggered else "passed",
            "triggered_reject": kc2_triggered,
            "val_mean_net_pbps": val_net,
            "one_third_dev": dev_net / 3.0,
        },
        "kc3_non_release_placebo_same_sign_t_ge_2": {
            "status": "triggered_reject" if kc3_triggered else "not_triggered",
            "triggered_reject": kc3_triggered,
            "non_release_dev_mean_gross_pbps": nr_gross,
            "non_release_dev_gross_nw_t": nr_gross_t,
            "non_release_dev_mean_net_pbps": nr_net,
            "non_release_dev_net_nw_t": placebo_nr_dev["nw_t"],
            "note": (
                f"No positive reversal on non-release days (gross {nr_gross:+.2f} pbps, "
                f"t={nr_gross_t:+.2f}); negative net is pure cost drag on noise."
            ),
        },
        "kc4_delay_60s_keeps_ge_50pct": {
            "status": kc4_status,
            "triggered_reject": kc4_triggered,
            "delta_1s_net_pbps": d1_net,
            "delta_5s_net_pbps": d5_net,
            "delta_60s_net_pbps": d60_net,
            "ratio_60s_to_1s": kc4_ratio,
            "note": kc4_note,
        },
        "kc5_holdout": {
            "status": "not_evaluated_holdout_absent",
            "triggered_reject": None,
        },
        "verdict": "reject",
    }

    n_pos_roots_dev = sum(1 for r in ROOTS if (by_root_dev[r]["mean_net_pbps"] or -1.0) > 0.0)
    gates = {
        "G0_data_trust": "pass_with_caveats",
        "G1_predictive_pooled_ic_nw_t_ge_3": {
            "pass": (pooled_dv["ic_nw_t"] or -99.0) >= 3.0,
            "pooled_ic_spearman": pooled_dv["ic_spearman"],
            "pooled_ic_nw_t": pooled_dv["ic_nw_t"],
        },
        "G2_delay_decay_70pct": {
            "pass": False,
            "reason": "Not applicable / fail: base 1s net mean is negative.",
        },
        "G3_robustness_4of6_roots_both_eras": {
            "pass": False,
            "positive_roots_dev": n_pos_roots_dev,
            "mdp2_mean_net_pbps": by_era["mdp2"]["mean_net_pbps"],
            "mdp3_dev_plus_val_mean_net_pbps": by_era["mdp3_dev_plus_val"]["mean_net_pbps"],
        },
        "G4_economics_stress_1_5x": {
            "pass": (g4_dev["g4_stress_mean_net_pbps"] or -99.0) > 0.0
            and (g4_dev["g4_stress_nw_t"] or -99.0) >= 2.0,
            "dev_stress_mean_net_pbps": g4_dev["g4_stress_mean_net_pbps"],
            "dev_stress_nw_t": g4_dev["g4_stress_nw_t"],
        },
        "decision_label": "reject",
    }
    return kill_criteria, gates


# ---------------------------------------------------------------------------
# Round 2 Part B: Development-only continuation search (48 variants <= 50)
# and frozen GK-112C-Gemini continuation proposal
# ---------------------------------------------------------------------------


def equal_dv01_weights(roots: tuple[str, ...] = BASKET_ROOTS) -> dict[str, float]:
    """Inverse-modified-duration price weights summing to 1.0 (equal DV01 per leg)."""
    raw = {r: 1.0 / MODIFIED_DURATION[r] for r in roots}
    total = sum(raw.values())
    return {r: raw[r] / total for r in roots}


def build_basket_frame(
    panels: dict[str, pd.DataFrame],
    holdout_bounds: tuple[dt.date, dt.date],
    *,
    horizons_min: tuple[int, ...] = (3, 30, 60),
    deltas_s: tuple[int, ...] = (1, 5, 60),
) -> pd.DataFrame:
    """Align causal ``z1`` and forward returns across ``BASKET_ROOTS`` on common dates."""
    sigs = {
        r: compute_causal_signal(
            panels[r], r, holdout_bounds=holdout_bounds, direction=1.0
        ).set_index("session_date")
        for r in BASKET_ROOTS
    }
    common_dates = sorted(set.intersection(*[set(sigs[r].index.tolist()) for r in BASKET_ROOTS]))
    bdf = pd.DataFrame({"session_date": common_dates})
    zn_ref = sigs["ZN"]
    bdf["time_utc"] = bdf["session_date"].map(zn_ref["time_utc"])
    bdf["kinds"] = bdf["session_date"].map(zn_ref["kinds"])

    for r in BASKET_ROOTS:
        sr = sigs[r]
        bdf[f"z_{r}"] = bdf["session_date"].map(sr["z1"])
        bdf[f"r1_{r}"] = bdf["session_date"].map(sr["r1_pbps"])
        bdf[f"tick_{r}"] = bdf["session_date"].map(sr["tick_pts"])
        for h_m in horizons_min:
            for d_s in deltas_s:
                col_pin = f"p_in_h{h_m}_d{d_s}_pts"
                col_fwd = f"fwd_h{h_m}_d{d_s}_pbps"
                if col_pin in sr.columns and col_fwd in sr.columns:
                    bdf[f"p_in_{r}_h{h_m}_d{d_s}"] = bdf["session_date"].map(sr[col_pin])
                    bdf[f"fwd_{r}_h{h_m}_d{d_s}"] = bdf["session_date"].map(sr[col_fwd])

    bdf["z_bar"] = bdf[[f"z_{r}" for r in BASKET_ROOTS]].mean(axis=1)
    bdf["r1_bar_pbps"] = bdf[[f"r1_{r}" for r in BASKET_ROOTS]].mean(axis=1)
    return bdf.sort_values("time_utc", ignore_index=True)


def attach_basket_pnl(
    bdf: pd.DataFrame,
    spread_model: dict[str, dict[str, float]],
    *,
    horizon_min: int,
    delta_s: int,
    signal_mode: str,
    threshold_k: float | None,
    dv01_weighted: bool = True,
    slippage_mult: float = 0.0,
) -> pd.DataFrame:
    """Compute causal basket signal and portfolio P&L in price bps, yield bp, and USD."""
    req_cols = [
        c
        for r in BASKET_ROOTS
        for c in (f"p_in_{r}_h{horizon_min}_d{delta_s}", f"fwd_{r}_h{horizon_min}_d{delta_s}")
    ]
    df = bdf.dropna(subset=req_cols).copy().reset_index(drop=True)
    zb = df["z_bar"].to_numpy(dtype=np.float64)
    if signal_mode == "continuous":
        sig = zb.copy()
    elif signal_mode == "threshold":
        if threshold_k is None:
            msg = "threshold_k required"
            raise ValueError(msg)
        sig = np.sign(zb) * (np.abs(zb) >= threshold_k).astype(np.float64)
    else:
        msg = f"unknown signal_mode {signal_mode!r}"
        raise ValueError(msg)

    ws = (
        equal_dv01_weights(BASKET_ROOTS)
        if dv01_weighted
        else {r: 1.0 / len(BASKET_ROOTS) for r in BASKET_ROOTS}
    )
    fwd_port = np.zeros(len(df), dtype=np.float64)
    cost_port = np.zeros(len(df), dtype=np.float64)
    gross_port = np.zeros(len(df), dtype=np.float64)
    net_port = np.zeros(len(df), dtype=np.float64)
    net_bp_port = np.zeros(len(df), dtype=np.float64)
    net_usd_100k = np.zeros(len(df), dtype=np.float64)

    for r in BASKET_ROOTS:
        pin = df[f"p_in_{r}_h{horizon_min}_d{delta_s}"].to_numpy(dtype=np.float64)
        fwd = df[f"fwd_{r}_h{horizon_min}_d{delta_s}"].to_numpy(dtype=np.float64)
        tk = df[f"tick_{r}"].to_numpy(dtype=np.float64)
        sp_tk = spread_model[r]["median_spread_ticks"]
        c_r = roundtrip_cost_pbps(r, pin, sp_tk, tk, slippage_mult=slippage_mult)
        g_r = sig * fwd
        n_r = g_r - np.abs(sig) * c_r
        w = ws[r]
        fwd_port += w * fwd
        cost_port += w * c_r
        gross_port += w * g_r
        net_port += w * n_r
        net_bp_port += (1.0 / len(BASKET_ROOTS)) * (n_r / MODIFIED_DURATION[r])
        # USD per $100k portfolio notional (w * $100k allocated to leg r).
        net_usd_100k += w * 100_000.0 * (n_r * 1e-4)
        df[f"leg_gross_{r}_pbps"] = g_r
        df[f"leg_net_{r}_pbps"] = n_r
        df[f"leg_cost_{r}_pbps"] = c_r

    df["signal"] = sig
    df["fwd_ret_pbps"] = fwd_port
    df["cost_pbps_roundtrip"] = cost_port
    df["gross_pbps"] = gross_port
    df["net_pbps"] = net_port
    df["net_bp_yield"] = net_bp_port
    df["net_usd"] = net_usd_100k
    return df


def _eval_single_cont_dev(
    name: str,
    panel: pd.DataFrame,
    root: str,
    spread_ticks: float,
    windows: dict[str, tuple[dt.date, dt.date]],
    *,
    p_in_col: str,
    fwd_col: str,
    r1_col: str = "r1_pbps",
    signal_form: str = "continuous",
    threshold_k: float | None = None,
    eff_min: float | None = None,
    tier1_only: bool = False,
) -> tuple[dict[str, Any], npt.NDArray[np.float64]]:
    """Evaluate one single-root continuation variant strictly on development."""
    dev_panel = slice_window(panel, windows["development"])
    sig_df = compute_causal_signal(
        dev_panel,
        root,
        holdout_bounds=windows["holdout"],
        signal_form=signal_form,
        threshold_k=threshold_k,
        direction=1.0,
        r1_col=r1_col,
    )
    if eff_min is not None:
        sig_df = sig_df.copy()
        sig_df["signal"] = np.where(sig_df["eff1"] >= eff_min, sig_df["signal"], 0.0)
    if tier1_only:
        sig_df = sig_df.copy()
        is_t1 = sig_df["kinds"].isin(["empsit", "cpi", "ppi"])
        sig_df["signal"] = np.where(is_t1, sig_df["signal"], 0.0)

    pnl = attach_pnl(sig_df, root, spread_ticks, p_in_col=p_in_col, fwd_col=fwd_col)
    pnl_st = attach_pnl(
        sig_df,
        root,
        spread_ticks,
        p_in_col=p_in_col,
        fwd_col=fwd_col,
        slippage_mult=G4_SLIPPAGE_MULT,
    )
    yrs = window_active_years(pnl, windows["development"], has_burnin=True)
    s_dev = summarize_window(pnl, yrs, r1_col=r1_col)
    pt_dev = summarize_per_trade(pnl)
    st_arr = pnl_st["net_pbps"].to_numpy(dtype=np.float64)
    rec = {
        "name": name,
        "root": root,
        "r1_col": r1_col,
        "fwd_col": fwd_col,
        "signal_form": signal_form,
        "threshold_k": threshold_k,
        "eff_min": eff_min,
        "tier1_only": tier1_only,
        "development": s_dev,
        "development_per_trade": pt_dev,
        "dev_g4_stress_net_pbps": _clean_float(float(np.mean(st_arr))),
        "dev_g4_stress_nw_t": _clean_float(newey_west_mean_t(st_arr, maxlags=1)),
    }
    return rec, pnl["net_pbps"].to_numpy(dtype=np.float64)


def run_dev_continuation_search(
    panels: dict[str, pd.DataFrame],
    bdf: pd.DataFrame,
    spread_model: dict[str, dict[str, float]],
    windows: dict[str, tuple[dt.date, dt.date]],
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Run the exact 48-variant continuation search strictly on development (cap <= 50)."""
    dev_bdf = slice_window(bdf, windows["development"])
    records: list[dict[str, Any]] = []
    ret_series: list[npt.NDArray[np.float64]] = []

    def _add_single(name: str, root: str, **kwargs: Any) -> None:
        rec, arr = _eval_single_cont_dev(
            name, panels[root], root, spread_model[root]["median_spread_ticks"], windows, **kwargs
        )
        records.append(rec)
        ret_series.append(arr)

    def _add_basket(name: str, h_m: int, mode: str, k_val: float | None, *, dv01_w: bool) -> None:
        pnl = attach_basket_pnl(
            dev_bdf,
            spread_model,
            horizon_min=h_m,
            delta_s=1,
            signal_mode=mode,
            threshold_k=k_val,
            dv01_weighted=dv01_w,
        )
        pnl_st = attach_basket_pnl(
            dev_bdf,
            spread_model,
            horizon_min=h_m,
            delta_s=1,
            signal_mode=mode,
            threshold_k=k_val,
            dv01_weighted=dv01_w,
            slippage_mult=G4_SLIPPAGE_MULT,
        )
        yrs = window_active_years(pnl, windows["development"], has_burnin=True)
        st_arr = pnl_st["net_pbps"].to_numpy(dtype=np.float64)
        records.append(
            {
                "name": name,
                "root": "BASKET(ZF,ZN,ZB,UB)",
                "horizon_min": h_m,
                "signal_form": mode,
                "threshold_k": k_val,
                "dv01_weighted": dv01_w,
                "development": summarize_window(pnl, yrs, r1_col="r1_bar_pbps"),
                "development_per_trade": summarize_per_trade(pnl),
                "dev_g4_stress_net_pbps": _clean_float(float(np.mean(st_arr))),
                "dev_g4_stress_nw_t": _clean_float(newey_west_mean_t(st_arr, maxlags=1)),
            }
        )
        ret_series.append(pnl["net_pbps"].to_numpy(dtype=np.float64))

    # Block 1 (15): ZN x {2, 3, 5, 15, 30}m x {cont, thr1, thr2}
    for h_m in (2, 3, 5, 15, 30):
        _add_single(
            f"ZN_h{h_m}_cont", "ZN", p_in_col=f"p_in_h{h_m}_d1_pts", fwd_col=f"fwd_h{h_m}_d1_pbps"
        )
        _add_single(
            f"ZN_h{h_m}_thr1",
            "ZN",
            p_in_col=f"p_in_h{h_m}_d1_pts",
            fwd_col=f"fwd_h{h_m}_d1_pbps",
            signal_form="threshold",
            threshold_k=1.0,
        )
        _add_single(
            f"ZN_h{h_m}_thr2",
            "ZN",
            p_in_col=f"p_in_h{h_m}_d1_pts",
            fwd_col=f"fwd_h{h_m}_d1_pbps",
            signal_form="threshold",
            threshold_k=2.0,
        )

    # Block 2 (12): {ZF, ZB, UB} x {3, 30}m x {cont, thr2}
    for r in ("ZF", "ZB", "UB"):
        for h_m in (3, 30):
            _add_single(
                f"{r}_h{h_m}_cont", r, p_in_col=f"p_in_h{h_m}_d1_pts", fwd_col=f"fwd_h{h_m}_d1_pbps"
            )
            _add_single(
                f"{r}_h{h_m}_thr2",
                r,
                p_in_col=f"p_in_h{h_m}_d1_pts",
                fwd_col=f"fwd_h{h_m}_d1_pbps",
                signal_form="threshold",
                threshold_k=2.0,
            )

    # Block 3 (13): Baskets, intermediate thresholds, filters, formation windows
    _add_basket("basket_eq_h3_thr1", 3, "threshold", 1.0, dv01_w=False)
    _add_basket("basket_eq_h3_thr2", 3, "threshold", 2.0, dv01_w=False)
    _add_basket("basket_eq_h30_thr2", 30, "threshold", 2.0, dv01_w=False)
    _add_basket("basket_dv01_h30_thr2", 30, "threshold", 2.0, dv01_w=True)
    _add_single(
        "ZN_h3_thr15",
        "ZN",
        p_in_col="p_in_h3_d1_pts",
        fwd_col="fwd_h3_d1_pbps",
        signal_form="threshold",
        threshold_k=1.5,
    )
    _add_single(
        "ZN_h30_thr15",
        "ZN",
        p_in_col="p_in_h30_d1_pts",
        fwd_col="fwd_h30_d1_pbps",
        signal_form="threshold",
        threshold_k=1.5,
    )
    _add_single(
        "ZN_h3_eff05_thr1",
        "ZN",
        p_in_col="p_in_h3_d1_pts",
        fwd_col="fwd_h3_d1_pbps",
        signal_form="threshold",
        threshold_k=1.0,
        eff_min=0.5,
    )
    _add_single(
        "ZN_h30_eff05_thr2",
        "ZN",
        p_in_col="p_in_h30_d1_pts",
        fwd_col="fwd_h30_d1_pbps",
        signal_form="threshold",
        threshold_k=2.0,
        eff_min=0.5,
    )
    _add_single(
        "ZN_h3_tier1_thr1",
        "ZN",
        p_in_col="p_in_h3_d1_pts",
        fwd_col="fwd_h3_d1_pbps",
        signal_form="threshold",
        threshold_k=1.0,
        tier1_only=True,
    )
    _add_single(
        "ZN_form30s_h3_thr2",
        "ZN",
        p_in_col="p_in_f30_h3_pts",
        fwd_col="fwd_f30_h3_pbps",
        r1_col="r30_pbps",
        signal_form="threshold",
        threshold_k=2.0,
    )
    _add_single(
        "ZN_form120s_h3_thr2",
        "ZN",
        p_in_col="p_in_f120_h3_pts",
        fwd_col="fwd_f120_h3_pbps",
        r1_col="r120_pbps",
        signal_form="threshold",
        threshold_k=2.0,
    )
    _add_single(
        "ZN_pre10s_h30_thr2",
        "ZN",
        p_in_col="p_in_h30_d1_pts",
        fwd_col="fwd_h30_d1_pbps",
        r1_col="r1_pre10_pbps",
        signal_form="threshold",
        threshold_k=2.0,
    )
    _add_single(
        "ZF_h30_thr15",
        "ZF",
        p_in_col="p_in_h30_d1_pts",
        fwd_col="fwd_h30_d1_pbps",
        signal_form="threshold",
        threshold_k=1.5,
    )

    # Block 4 (8): 1m burst, 60m hold, and basket threshold/continuous neighbors (total = 48 <= 50)
    _add_single(
        "ZN_h1_thr1",
        "ZN",
        p_in_col="p_in_h1_d1_pts",
        fwd_col="fwd_h1_d1_pbps",
        signal_form="threshold",
        threshold_k=1.0,
    )
    _add_single(
        "ZN_h60_thr2",
        "ZN",
        p_in_col="p_in_h60_d1_pts",
        fwd_col="fwd_h60_d1_pbps",
        signal_form="threshold",
        threshold_k=2.0,
    )
    _add_single(
        "ZF_h60_thr2",
        "ZF",
        p_in_col="p_in_h60_d1_pts",
        fwd_col="fwd_h60_d1_pbps",
        signal_form="threshold",
        threshold_k=2.0,
    )
    _add_single(
        "UB_h60_thr2",
        "UB",
        p_in_col="p_in_h60_d1_pts",
        fwd_col="fwd_h60_d1_pbps",
        signal_form="threshold",
        threshold_k=2.0,
    )
    _add_basket("basket_dv01_h60_thr2", 60, "threshold", 2.0, dv01_w=True)
    _add_basket("basket_eq_h60_thr2", 60, "threshold", 2.0, dv01_w=False)
    _add_basket("basket_dv01_h30_thr15", 30, "threshold", 1.5, dv01_w=True)
    _add_basket("basket_dv01_h30_cont", 30, "continuous", None, dv01_w=True)

    if len(records) > 50:
        msg = f"continuation search exceeded 50-variant cap: {len(records)}"
        raise AssertionError(msg)

    return records, _summarize_cont_search(records, ret_series)


def _summarize_cont_search(
    records: list[dict[str, Any]],
    ret_series: list[npt.NDArray[np.float64]],
) -> dict[str, Any]:
    """Attach one-sided Holm p-values and compute DSR over the continuation search family."""
    p_pos: list[float] = []
    srs: list[float] = []
    for rec, arr in zip(records, ret_series, strict=True):
        t_v = rec["development"]["nw_t"]
        n_v = int(rec["development"]["n_events"])
        p_pos.append(float(stats.t.sf(t_v, df=n_v - 1)) if (t_v is not None and n_v > 2) else 1.0)
        sd = float(np.std(arr, ddof=1)) if len(arr) > 1 else math.nan
        srs.append(float(np.mean(arr)) / sd if (len(arr) > 1 and sd > 0.0) else math.nan)

    holm_pos = holm_bonferroni(p_pos)
    for idx, rec in enumerate(records):
        rec["dev_p_one_sided_pos"] = _clean_float(p_pos[idx])
        rec["dev_holm_p_one_sided_pos"] = _clean_float(holm_pos[idx])

    prop_idx = next(i for i, r in enumerate(records) if r["name"] == "basket_dv01_h30_thr2")
    best_idx = int(
        np.nanargmax(
            [
                r["development"]["sharpe_ann"]
                if r["development"]["sharpe_ann"] is not None
                else -1e9
                for r in records
            ]
        )
    )
    return {
        "n_variants_searched": len(records),
        "cap": 50,
        "n_positive_net_dev": sum(
            1 for r in records if (r["development"]["mean_net_pbps"] or -1.0) > 0.0
        ),
        "n_surviving_holm_pos_05": sum(1 for p in holm_pos if p < 0.05),
        "best_in_search_dev_name": records[best_idx]["name"],
        "best_in_search_dev_dsr": deflated_sharpe_ratio(ret_series[best_idx], srs, len(records)),
        "proposed_variant_name": "basket_dv01_h30_thr2",
        "proposed_dev_holm_p_one_sided_pos": _clean_float(holm_pos[prop_idx]),
        "proposed_dev_dsr_n48": deflated_sharpe_ratio(ret_series[prop_idx], srs, len(records)),
    }


def run_continuation_non_release_placebo(
    inputs: StudyInputs,
    zn_nr_panel: pd.DataFrame,
    spread_model: dict[str, dict[str, float]],
) -> dict[str, Any]:
    """Run the exact GK-112C-Gemini basket rule on 08:30/08:31 non-release weekdays."""
    nr_panels: dict[str, pd.DataFrame] = {"ZN": zn_nr_panel}
    for root in ("ZF", "ZB", "UB"):
        nr_ev = _build_non_release_events_for_root(inputs, root)
        bars = load_event_bars_1s(root, nr_ev, pre_min=5, post_min=35)
        nr_panels[root], _ = build_event_panel_from_bars(
            nr_ev,
            bars,
            root,
            inputs.tick_lookup,
            horizons_min=(PRIMARY_HORIZON_MIN,),
            deltas_s=(PRIMARY_DELTA_S,),
        )
    nr_bdf = build_basket_frame(
        nr_panels, inputs.windows["holdout"], horizons_min=(30,), deltas_s=(1,)
    )
    nr_pnl = attach_basket_pnl(
        nr_bdf,
        spread_model,
        horizon_min=30,
        delta_s=1,
        signal_mode="threshold",
        threshold_k=2.0,
        dv01_weighted=True,
    )
    out: dict[str, Any] = {}
    for wname in ("development", "validation", "seen"):
        sub = slice_window(nr_pnl, inputs.windows[wname])
        yrs = window_active_years(
            sub, inputs.windows[wname], has_burnin=(wname in ("development", "seen"))
        )
        s = summarize_window(sub, yrs, r1_col="r1_bar_pbps")
        s["gross_nw_t"] = _clean_float(
            newey_west_mean_t(sub["gross_pbps"].to_numpy(dtype=np.float64), maxlags=1)
        )
        out[wname] = {"headline": s, "per_trade": summarize_per_trade(sub)}
    return out


def audit_continuation_bbo_spreads(
    inputs: StudyInputs,
    prop_pnl: pd.DataFrame,
) -> dict[str, Any]:
    """Check whether BBO-1S quoted spreads widen at 08:31 on |z_bar| >= 2.0 shock days."""
    sp = inputs.spreads
    excl = inputs.degraded_dates | quality_action_dates(inputs.quality, "*", actions=("exclude",))
    sp_ok = sp.loc[~sp["session_date"].isin(excl)].copy()
    ny_hm = sp_ok["ts"].dt.tz_convert(NY_TZ).dt.strftime("%H:%M:%S")
    entry_win = sp_ok.loc[(ny_hm >= "08:31:00") & (ny_hm < "08:31:15")].copy()

    traded_dates = set(prop_pnl.loc[prop_pnl["signal"] != 0.0, "session_date"].tolist())
    flat_dates = set(prop_pnl.loc[prop_pnl["signal"] == 0.0, "session_date"].tolist())
    out: dict[str, Any] = {
        "n_seen_traded_days_in_bbo": len(
            traded_dates.intersection(set(entry_win["session_date"].unique()))
        ),
        "n_seen_flat_days_in_bbo": len(
            flat_dates.intersection(set(entry_win["session_date"].unique()))
        ),
        "by_root": {},
    }
    for r in BASKET_ROOTS:
        sub = entry_win.loc[entry_win["root"] == r]
        tk = float(spec(r).tick)
        st = (sub["ask_px_00"] - sub["bid_px_00"]) / tk
        tr_m = sub["session_date"].isin(traded_dates) & (st > 0)
        fl_m = sub["session_date"].isin(flat_dates) & (st > 0)
        out["by_root"][r] = {
            "traded_entry15s_median_ticks": _clean_float(float(st.loc[tr_m].median()))
            if tr_m.any()
            else None,
            "traded_entry15s_mean_ticks": _clean_float(float(st.loc[tr_m].mean()))
            if tr_m.any()
            else None,
            "flat_entry15s_mean_ticks": _clean_float(float(st.loc[fl_m].mean()))
            if fl_m.any()
            else None,
            "traded_entry15s_median_tob_bid": _clean_float(
                float(sub.loc[tr_m, "bid_sz_00"].median())
            )
            if tr_m.any()
            else None,
        }
    return out


def assert_continuation_causal(
    panels: dict[str, pd.DataFrame],
    holdout_bounds: tuple[dt.date, dt.date],
) -> dict[str, Any]:
    """Verify basket continuation signal ``z_bar`` and ``signal`` have zero future leakage."""
    rng = np.random.default_rng(RANDOM_SEED + 7)
    base_bdf = build_basket_frame(panels, holdout_bounds, horizons_min=(30,), deltas_s=(1,))
    base_sig = np.sign(base_bdf["z_bar"].to_numpy()) * (np.abs(base_bdf["z_bar"].to_numpy()) >= 2.0)

    cut_dates = [dt.date(2013, 6, 7), dt.date(2016, 11, 4), dt.date(2022, 6, 10)]
    for cut_d in cut_dates:
        corr_panels: dict[str, pd.DataFrame] = {}
        for r in BASKET_ROOTS:
            p = panels[r].copy()
            fut = p["session_date"] > cut_d
            p.loc[fut, "r1_pbps"] = p.loc[fut, "r1_pbps"].to_numpy() * -4.2 + rng.normal(
                0.0, 25.0, size=int(fut.sum())
            )
            corr_panels[r] = p
        corr_bdf = build_basket_frame(
            corr_panels, holdout_bounds, horizons_min=(30,), deltas_s=(1,)
        )
        m_base = base_bdf["session_date"] <= cut_d
        m_corr = corr_bdf["session_date"] <= cut_d
        if not np.allclose(
            base_bdf.loc[m_base, "z_bar"].to_numpy(),
            corr_bdf.loc[m_corr, "z_bar"].to_numpy(),
            atol=1e-12,
        ):
            msg = f"continuation causality violated at cut_date={cut_d}"
            raise AssertionError(msg)

    # Also verify pre-holdout corruption cannot alter post-holdout seen z_bar.
    corr_pre_panels: dict[str, pd.DataFrame] = {}
    for r in BASKET_ROOTS:
        p = panels[r].copy()
        pre = p["session_date"] < holdout_bounds[0]
        p.loc[pre, "r1_pbps"] = p.loc[pre, "r1_pbps"].to_numpy() * 5.0 + 30.0
        corr_pre_panels[r] = p
    corr_pre_bdf = build_basket_frame(
        corr_pre_panels, holdout_bounds, horizons_min=(30,), deltas_s=(1,)
    )
    seen_m = base_bdf["session_date"] > holdout_bounds[1]
    seen_m2 = corr_pre_bdf["session_date"] > holdout_bounds[1]
    if not np.allclose(
        base_bdf.loc[seen_m, "z_bar"].to_numpy(),
        corr_pre_bdf.loc[seen_m2, "z_bar"].to_numpy(),
        atol=1e-12,
    ):
        msg = "continuation holdout restart isolation violated"
        raise AssertionError(msg)

    return {
        "passed": True,
        "cut_dates_checked": [str(d) for d in cut_dates],
        "holdout_restart_isolated": True,
        "n_active_total_events": len(base_sig),
    }


def evaluate_frozen_continuation_proposal(
    inputs: StudyInputs,
    panels: dict[str, pd.DataFrame],
    bdf: pd.DataFrame,
    *,
    zn_nr_panel: pd.DataFrame,
    spread_model: dict[str, dict[str, float]],
    rv20: pd.Series,
) -> tuple[dict[str, Any], pd.DataFrame]:
    """Evaluate frozen GK-112C-Gemini continuation proposal across windows and diagnostics."""
    windows = inputs.windows
    prop_pnl = attach_basket_pnl(
        bdf,
        spread_model,
        horizon_min=30,
        delta_s=1,
        signal_mode="threshold",
        threshold_k=2.0,
        dv01_weighted=True,
    )
    prop_stress = attach_basket_pnl(
        bdf,
        spread_model,
        horizon_min=30,
        delta_s=1,
        signal_mode="threshold",
        threshold_k=2.0,
        dv01_weighted=True,
        slippage_mult=G4_SLIPPAGE_MULT,
    )

    win_results: dict[str, Any] = {}
    for wname in ("development", "validation", "seen"):
        sub = slice_window(prop_pnl, windows[wname])
        sub_st = slice_window(prop_stress, windows[wname])
        has_bi = wname in ("development", "seen")
        yrs = window_active_years(sub, windows[wname], has_burnin=has_bi)
        st_arr = sub_st["net_pbps"].to_numpy(dtype=np.float64)
        st_tr = sub_st.loc[sub_st["signal"] != 0.0, "net_pbps"].to_numpy(dtype=np.float64)
        win_results[wname] = {
            "evidence_status": (
                "design_window"
                if wname == "development"
                else (
                    "already_seen_in_round1_not_clean_evidence"
                    if wname == "validation"
                    else "consumed_non_evidence"
                )
            ),
            "headline": summarize_window(sub, yrs, r1_col="r1_bar_pbps"),
            "per_trade": summarize_per_trade(sub),
            "mean_net_bp_yield": _clean_float(float(sub["net_bp_yield"].mean()))
            if not sub.empty
            else None,
            "mean_net_usd_per_100k": _clean_float(float(sub["net_usd"].mean()))
            if not sub.empty
            else None,
            "worst_decile_net_pbps": _clean_float(float(np.quantile(sub["net_pbps"], 0.10)))
            if not sub.empty
            else None,
            "g4_stress_mean_net_pbps": _clean_float(float(np.mean(st_arr)))
            if len(st_arr)
            else None,
            "g4_stress_nw_t": _clean_float(newey_west_mean_t(st_arr, maxlags=1)),
            "g4_stress_per_trade_net_pbps": _clean_float(float(np.mean(st_tr)))
            if len(st_tr)
            else None,
        }

    # Delay decay for delta in {1, 5, 60}s
    delay_out: dict[str, dict[str, Any]] = {w: {} for w in ("development", "validation", "seen")}
    for d_s in DELTAS_S:
        p_d = attach_basket_pnl(
            bdf,
            spread_model,
            horizon_min=30,
            delta_s=d_s,
            signal_mode="threshold",
            threshold_k=2.0,
            dv01_weighted=True,
        )
        for wname in ("development", "validation", "seen"):
            sub = slice_window(p_d, windows[wname])
            yrs = window_active_years(
                sub, windows[wname], has_burnin=(wname in ("development", "seen"))
            )
            delay_out[wname][str(d_s)] = {
                "headline": summarize_window(sub, yrs, r1_col="r1_bar_pbps"),
                "per_trade": summarize_per_trade(sub),
            }

    # Constituent leg attribution using shared z_bar signal
    by_leg: dict[str, dict[str, Any]] = {w: {} for w in ("development", "validation", "seen")}
    for wname in ("development", "validation", "seen"):
        sub = slice_window(prop_pnl, windows[wname])
        tr = sub["signal"] != 0.0
        for r in BASKET_ROOTS:
            n_arr = sub[f"leg_net_{r}_pbps"].to_numpy(dtype=np.float64)
            g_arr = sub[f"leg_gross_{r}_pbps"].to_numpy(dtype=np.float64)
            n_tr = n_arr[tr.to_numpy()]
            by_leg[wname][r] = {
                "mean_gross_pbps": _clean_float(float(np.mean(g_arr))) if len(g_arr) else None,
                "mean_net_pbps": _clean_float(float(np.mean(n_arr))) if len(n_arr) else None,
                "nw_t": _clean_float(newey_west_mean_t(n_arr, maxlags=1)),
                "per_trade_net_pbps": _clean_float(float(np.mean(n_tr))) if len(n_tr) else None,
                "mean_net_bp_yield": _clean_float(float(np.mean(n_arr)) / MODIFIED_DURATION[r])
                if len(n_arr)
                else None,
            }

    by_kind: dict[str, dict[str, Any]] = {}
    for wname in ("development", "validation", "seen"):
        sub = slice_window(prop_pnl, windows[wname])
        yrs = window_active_years(
            sub, windows[wname], has_burnin=(wname in ("development", "seen"))
        )
        by_kind[wname] = {
            str(k): {
                "headline": summarize_window(g, yrs, r1_col="r1_bar_pbps"),
                "per_trade": summarize_per_trade(g),
            }
            for k, g in sub.groupby("kinds", sort=True)
        }

    nr_placebo = run_continuation_non_release_placebo(inputs, zn_nr_panel, spread_model)
    bbo_shock_audit = audit_continuation_bbo_spreads(inputs, prop_pnl)
    cont_causal = assert_continuation_causal(panels, windows["holdout"])

    ws = equal_dv01_weights(BASKET_ROOTS)
    eff_dur = 4.0 / sum(1.0 / MODIFIED_DURATION[r] for r in BASKET_ROOTS)
    proposal = {
        "name": "GK-112C-Gemini",
        "variant_id": "basket_dv01_h30_thr2",
        "specification": {
            "universe_roots": list(BASKET_ROOTS),
            "event_set": (
                "All 08:30 ET BLS release mornings (empsit, cpi, ppi, eci, ximpim) valid "
                "across all four roots (non-degraded, non-excluded, non-roll, trades in "
                "[-60s, 0s) and [0s, 60s))."
            ),
            "formation_window": (
                "[08:30:00, 08:31:00) NY vs P_- = last trade in [08:25:00, 08:30:00)"
            ),
            "scale": (
                "Per-root trailing 24-event median |r1| (strictly prior dates, restarted "
                "after holdout gap, causal floor = 0.5 date-specific tick); z_r clipped to [-5, 5]."
            ),
            "signal": "z_bar = mean(z_ZF, z_ZN, z_ZB, z_UB); s = +sign(z_bar) * 1[|z_bar| >= 2.0]",
            "entry": "First trade at/after 08:31:01 ET (delta = 1 s) per leg, strictly before exit",
            "exit": "Last trade strictly before 09:01:01 ET (h = 30 min) per leg",
            "sizing": {
                "type": (
                    "Equal-DV01 binary unit risk (25% DV01 per leg when |z_bar| >= 2.0, else 0)"
                ),
                "price_notional_weights": {r: round(ws[r], 6) for r in BASKET_ROOTS},
                "effective_portfolio_duration_yr": round(eff_dur, 4),
            },
            "cost_model": (
                "1 full quoted spread in ticks (1.0 tick per leg from spreads.parquet) + "
                "USD 2.50 round-trip fee per leg, converted at each event's own entry price "
                "using instruments.parquet min_price_increment; G4 stress = 1.5x spread."
            ),
            "filters": (
                "No release-kind cherry-picking and no intraday path filters; selectivity is "
                "governed solely by the cross-curve shock threshold |z_bar| >= 2.0."
            ),
            "expected_landing_shape": (
                "Candidate standalone event alpha ONLY if untouched holdout clears KC1-KC7; "
                "otherwise adverse-selection / execution conditioner (avoid fading |z_bar| >= 2 "
                "BLS shocks for 30 minutes)."
            ),
        },
        "causal_check": cont_causal,
        "windows": win_results,
        "delay_decay": delay_out,
        "by_leg": by_leg,
        "by_kind": by_kind,
        "by_era": _compute_by_era(prop_pnl, windows, r1_col="r1_bar_pbps"),
        "by_vol_tercile": _compute_by_vol_tercile(prop_pnl, rv20, windows, r1_col="r1_bar_pbps"),
        "by_year": _compute_by_year(prop_pnl, windows, r1_col="r1_bar_pbps"),
        "non_release_placebo": nr_placebo,
        "bbo_shock_spread_audit_seen": bbo_shock_audit,
        "kill_list": [
            {
                "id": "KC1",
                "rule": (
                    "Reject if untouched holdout (2024-01-01..2025-07-31 + fresh post-2026-11-20 "
                    "releases) mean net P&L per eligible event <= 0 (or per-trade net <= 0)."
                ),
            },
            {
                "id": "KC2",
                "rule": (
                    "Reject if untouched holdout G4 stressed net P&L (1.5x spread + $2.50) <= 0, "
                    "or if pooled untouched OOS NW t < 1.5 once n_traded >= 40 (if n_traded < 15 "
                    "in holdout alone, hold in watch until fresh releases reach n_traded >= 40)."
                ),
            },
            {
                "id": "KC3",
                "rule": (
                    "Reject if fewer than 3 of 4 constituent legs (ZF, ZN, ZB, UB) show positive "
                    "net P&L on the untouched holdout."
                ),
            },
            {
                "id": "KC4",
                "rule": (
                    "Reject if delta = 5 s retains < 70% of delta = 1 s net mean, or delta = 60 s "
                    "retains < 50% (evaluated only when delta = 1 s net mean > 0)."
                ),
            },
            {
                "id": "KC5",
                "rule": (
                    "Reject if the identical 08:30/08:31 equal-DV01 basket rule on non-release "
                    "weekdays yields positive net P&L with NW t >= 2.0 (or gross > 50% of "
                    "release-day gross with t >= 2.0)."
                ),
            },
            {
                "id": "KC6",
                "rule": (
                    "Reject on execution realism if BBO-1S executable bid/ask net P&L on "
                    "|z_bar| >= 2.0 days lags the trade-price + 1-tick model by > 0.5 pbps/trade."
                ),
            },
            {
                "id": "KC7",
                "rule": (
                    "Promotion cap: do not promote to standalone Book A (research-pass) unless "
                    "pooled dev + untouched holdout G1 Spearman IC NW t >= 3.0 and G4 stressed "
                    "net NW t >= 2.0; otherwise cap landing shape as an execution conditioner."
                ),
            },
        ],
    }
    return proposal, prop_pnl


# ---------------------------------------------------------------------------
# Price Paths & Figures
# ---------------------------------------------------------------------------


def compute_minute_price_paths(
    zn_bars: pd.DataFrame,
    zn_pnl: pd.DataFrame,
) -> pd.DataFrame:
    """Compute minute-by-minute ZN price path from t=-5m to t=+40m relative to P_- (pbps)."""
    valid_keys = set(zn_pnl["key"].tolist())
    bars = zn_bars.loc[zn_bars["key"].isin(valid_keys)].sort_values(["key", "ts"])
    meta_map: dict[int, tuple[dt.date, pd.Timestamp, float, float]] = {
        int(row["key"]): (
            row["session_date"],
            pd.Timestamp(row["time_utc"]),
            float(row["p_pre_pts"]),
            float(row["r1_pbps"]),
        )
        for _, row in zn_pnl.iterrows()
    }
    offsets = list(range(-5, 41))
    rows: list[dict[str, Any]] = []

    for k, g in bars.groupby("key", sort=False):
        if not isinstance(k, (int, np.integer)) or int(k) not in meta_map:
            continue
        sdate, t0, p_pre, r1_val = meta_map[int(k)]
        rel_s = np.asarray((g["ts"] - t0).dt.total_seconds(), dtype=np.float64)
        closes = np.asarray(g["close"], dtype=np.float64)
        rec: dict[str, Any] = {
            "key": int(k),
            "session_date": sdate,
            "r1_pbps": r1_val,
        }
        for off in offsets:
            target_s = float(off) * 60.0
            pos = int(np.searchsorted(rel_s, target_s, side="left")) - 1
            if pos >= 0 and (target_s - rel_s[pos]) <= 120.0:
                rec[f"m_{off}"] = 1e4 * (float(closes[pos]) - p_pre) / p_pre
            else:
                rec[f"m_{off}"] = math.nan
        rows.append(rec)
    return pd.DataFrame(rows)


def plot_cumulative_net_pnl(
    zn_pnl: pd.DataFrame,
    windows: dict[str, tuple[dt.date, dt.date]],
    summaries: dict[str, dict[str, Any]],
    out_path: Path,
) -> None:
    """Plot cumulative gross and net P&L by window for the primary ZN reversal spec."""
    fig, ax = plt.subplots(figsize=(11, 5.2), dpi=160)
    colors = {"development": "#1f4e79", "validation": "#b85d19", "seen": "#2b7a4b"}
    labels = {
        "development": "Development (2010-2019)",
        "validation": "Validation (2020-2023)",
        "seen": "Seen (restarted, 2026)",
    }

    cum_net_offset = 0.0
    cum_gross_offset = 0.0
    for wname in ("development", "validation", "seen"):
        sub = slice_window(zn_pnl, windows[wname])
        dates = pd.to_datetime(sub["session_date"])
        c_net = cum_net_offset + sub["net_pbps"].cumsum().to_numpy()
        c_gross = cum_gross_offset + sub["gross_pbps"].cumsum().to_numpy()
        s = summaries[wname]
        lbl = (
            f"{labels[wname]}: n={s['n_events']}, "
            f"net={s['mean_net_pbps']:+.2f} pbps (t={s['nw_t']:+.2f}), "
            f"SR={s['sharpe_ann']:+.2f}"
        )
        ax.plot(dates, c_net, color=colors[wname], linewidth=2.0, label=lbl)
        ax.plot(dates, c_gross, color=colors[wname], linewidth=1.2, linestyle="--", alpha=0.6)
        cum_net_offset = float(c_net[-1])
        cum_gross_offset = float(c_gross[-1])

    h0 = float(mdates.date2num(pd.Timestamp(windows["holdout"][0])))
    h1 = float(mdates.date2num(pd.Timestamp(windows["holdout"][1])))
    ax.axvspan(h0, h1, color="#cccccc", alpha=0.45, label="Holdout (2024-01..2025-07, absent)")
    ax.axhline(0.0, color="black", linewidth=0.8, alpha=0.6)
    ax.set_title(
        "GK-112 Primary Spec (ZN, s = -z1, h = 30m, delta = 1s, Round 2 Conventions): "
        "Cumulative P&L (solid = net, dashed = gross)",
        fontsize=10.5,
        fontweight="bold",
    )
    ax.set_xlabel("Event Date (UTC)")
    ax.set_ylabel("Cumulative P&L (price bps per unit signal)")
    ax.grid(True, alpha=0.25)
    ax.xaxis.set_major_locator(mdates.YearLocator(2))
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.legend(loc="lower left", fontsize=8.5, framealpha=0.92)
    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def plot_event_price_path(
    paths_df: pd.DataFrame,
    windows: dict[str, tuple[dt.date, dt.date]],
    out_path: Path,
) -> None:
    """Plot average ZN price path (-5m to +40m) split by sign of first-minute move."""
    fig, axes = plt.subplots(1, 3, figsize=(13.5, 4.4), dpi=160, sharey=True)
    offsets = np.arange(-5, 41)
    cols = [f"m_{m}" for m in offsets]
    titles = {
        "development": "Development (2010-2019)",
        "validation": "Validation (2020-2023)",
        "seen": "Seen (restarted, 2026)",
    }

    for ax, wname in zip(axes, ("development", "validation", "seen"), strict=True):
        sub = slice_window(paths_df, windows[wname])
        pos = sub.loc[sub["r1_pbps"] > 0.0, cols]
        neg = sub.loc[sub["r1_pbps"] < 0.0, cols]

        for grp, color, lbl in (
            (pos, "#1b6ca8", f"r1 > 0 (rally, n={len(pos)})"),
            (neg, "#c0392b", f"r1 < 0 (sell-off, n={len(neg)})"),
        ):
            mean_v = grp.mean(axis=0).to_numpy(dtype=np.float64)
            se_v = grp.std(axis=0, ddof=1).to_numpy(dtype=np.float64) / np.sqrt(
                grp.notna().sum(axis=0).to_numpy(dtype=np.float64)
            )
            ax.plot(offsets, mean_v, color=color, linewidth=2.0, label=lbl)
            ax.fill_between(offsets, mean_v - se_v, mean_v + se_v, color=color, alpha=0.18)

        ax.axvline(
            0.0,
            color="black",
            linestyle=":",
            linewidth=1.0,
            label="08:30 release" if wname == "development" else None,
        )
        ax.axvline(
            1.0,
            color="#555555",
            linestyle="--",
            linewidth=1.0,
            label="08:31 entry" if wname == "development" else None,
        )
        ax.axvline(
            31.0,
            color="#555555",
            linestyle="-.",
            linewidth=1.0,
            label="09:01 exit" if wname == "development" else None,
        )
        ax.axhline(0.0, color="black", linewidth=0.6, alpha=0.5)
        ax.set_title(titles[wname], fontsize=10.5, fontweight="bold")
        ax.set_xlabel("Minutes from 08:30 ET release")
        ax.grid(True, alpha=0.25)
        ax.legend(loc="center right", fontsize=8.0, framealpha=0.92)

    axes[0].set_ylabel("Mean ZN price change vs P_- (price bps, +/- 1 SE)")
    fig.suptitle(
        "GK-112 Event-Time Price Path (ZN, Round 2): "
        "Post-Minute-1 Continuation in Dev/Val vs Small-Sample Seen",
        fontsize=11.5,
        fontweight="bold",
        y=1.01,
    )
    fig.tight_layout()
    fig.savefig(out_path, bbox_inches="tight")
    plt.close(fig)


def plot_cross_root_and_placebos(
    by_root: dict[str, dict[str, Any]],
    delay_decay: dict[str, dict[str, Any]],
    placebos: dict[str, Any],
    out_path: Path,
) -> None:
    """Plot cross-tenor P&L (all 6 roots) and ZN delay decay vs placebos on development."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(12.2, 4.5), dpi=160)

    x = np.arange(len(ROOTS))
    w = 0.25
    dev_g = [by_root["development"][r]["mean_gross_pbps"] for r in ROOTS]
    dev_n = [by_root["development"][r]["mean_net_pbps"] for r in ROOTS]
    val_n = [by_root["validation"][r]["mean_net_pbps"] for r in ROOTS]
    ax1.bar(x - w, dev_g, width=w, color="#6baed6", label="Dev gross (2010-2019)")
    ax1.bar(x, dev_n, width=w, color="#1f4e79", label="Dev net (2010-2019)")
    ax1.bar(x + w, val_n, width=w, color="#d95f02", label="Val net (2020-2023)")
    ax1.axhline(0.0, color="black", linewidth=0.8)
    ax1.set_xticks(x)
    ax1.set_xticklabels(ROOTS)
    ax1.set_ylabel("Mean P&L per event (price bps)")
    ax1.set_title(
        "Reversal (s = -z1, h = 30m, d = 1s) Across Tenors", fontsize=10.5, fontweight="bold"
    )
    ax1.grid(True, axis="y", alpha=0.25)
    ax1.legend(loc="lower left", fontsize=8.5)

    d_list = list(DELAY_GRID_S)
    d_pos = np.arange(len(d_list))
    dev_d_g = [delay_decay["development"][str(d)]["mean_gross_pbps"] for d in d_list]
    dev_d_n = [delay_decay["development"][str(d)]["mean_net_pbps"] for d in d_list]
    ax2.plot(
        d_pos, dev_d_g, marker="o", color="#6baed6", linewidth=2.0, label="Release days: gross"
    )
    ax2.plot(d_pos, dev_d_n, marker="s", color="#1f4e79", linewidth=2.0, label="Release days: net")
    nr_g = placebos["non_release_weekdays"]["development"]["mean_gross_pbps"]
    rm_g = placebos["random_minute_release_days"]["mc_development_summary"]["mean_gross_pbps_avg"]
    ax2.axhline(
        nr_g,
        color="#2b7a4b",
        linestyle="--",
        linewidth=1.4,
        label=f"Placebo non-release gross ({nr_g:+.2f})",
    )
    ax2.axhline(
        rm_g,
        color="#8e44ad",
        linestyle=":",
        linewidth=1.6,
        label=f"Placebo random-min gross ({rm_g:+.2f})",
    )
    ax2.axhline(0.0, color="black", linewidth=0.8)
    ax2.set_xticks(d_pos)
    ax2.set_xticklabels([f"{d}s" for d in d_list])
    ax2.set_xlabel("Entry delay delta after 08:31:00 ET")
    ax2.set_ylabel("Mean P&L per event (price bps)")
    ax2.set_title("ZN Development Delay Decay vs Placebos", fontsize=10.5, fontweight="bold")
    ax2.set_ylim(-6.0, 0.8)
    ax2.grid(True, alpha=0.25)
    ax2.legend(loc="center left", bbox_to_anchor=(0.01, 0.68), fontsize=8.0, framealpha=0.92)

    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


def plot_continuation_proposal(
    prop_pnl: pd.DataFrame,
    proposal: dict[str, Any],
    windows: dict[str, tuple[dt.date, dt.date]],
    out_path: Path,
) -> None:
    """Plot GK-112C-Gemini cumulative P&L by window and constituent-leg net P&L."""
    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(13.0, 4.7), dpi=160)
    colors = {"development": "#1f4e79", "validation": "#b85d19", "seen": "#2b7a4b"}
    labels = {
        "development": "Dev (design, 2010-2019)",
        "validation": "Val (seen in R1, 2020-2023)",
        "seen": "Seen (consumed, 2026)",
    }

    cum_net = 0.0
    cum_gross = 0.0
    for wname in ("development", "validation", "seen"):
        sub = slice_window(prop_pnl, windows[wname])
        if sub.empty:
            continue
        dates = pd.to_datetime(sub["session_date"])
        cn = cum_net + sub["net_pbps"].cumsum().to_numpy()
        cg = cum_gross + sub["gross_pbps"].cumsum().to_numpy()
        hd = proposal["windows"][wname]["headline"]
        pt = proposal["windows"][wname]["per_trade"]
        lbl = (
            f"{labels[wname]}: n={hd['n_events']} (tr={pt['n_traded']}), "
            f"net={hd['mean_net_pbps']:+.2f} (t={hd['nw_t']:+.2f})"
        )
        ax1.plot(dates, cn, color=colors[wname], linewidth=2.0, label=lbl)
        ax1.plot(dates, cg, color=colors[wname], linewidth=1.1, linestyle="--", alpha=0.55)
        cum_net = float(cn[-1])
        cum_gross = float(cg[-1])

    h0 = float(mdates.date2num(pd.Timestamp(windows["holdout"][0])))
    h1 = float(mdates.date2num(pd.Timestamp(windows["holdout"][1])))
    ax1.axvspan(h0, h1, color="#cccccc", alpha=0.45, label="Untouched holdout (absent)")
    ax1.axhline(0.0, color="black", linewidth=0.8, alpha=0.6)
    ax1.set_title(
        "GK-112C-Gemini (Equal-DV01 ZF/ZN/ZB/UB, |z_bar|>=2, h=30m)\n"
        "Cumulative P&L (solid = net, dashed = gross)",
        fontsize=10.0,
        fontweight="bold",
    )
    ax1.set_xlabel("Event Date (UTC)")
    ax1.set_ylabel("Cumulative Portfolio P&L (price bps)")
    ax1.grid(True, alpha=0.25)
    ax1.xaxis.set_major_locator(mdates.YearLocator(2))
    ax1.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax1.legend(loc="upper left", fontsize=7.8, framealpha=0.92)

    x = np.arange(len(BASKET_ROOTS))
    bw = 0.32
    dev_leg = [proposal["by_leg"]["development"][r]["per_trade_net_pbps"] for r in BASKET_ROOTS]
    val_leg = [proposal["by_leg"]["validation"][r]["per_trade_net_pbps"] for r in BASKET_ROOTS]
    ax2.bar(x - bw / 2, dev_leg, width=bw, color="#1f4e79", label="Dev per-trade net (design)")
    ax2.bar(x + bw / 2, val_leg, width=bw, color="#b85d19", label="Val per-trade net (seen in R1)")
    ax2.axhline(0.0, color="black", linewidth=0.8)
    ax2.set_xticks(x)
    ax2.set_xticklabels(BASKET_ROOTS)
    ax2.set_ylabel("Mean net P&L per trade (price bps)")
    ax2.set_title(
        "Constituent Leg Net P&L per Trade\n(Shared Cross-Curve Signal |z_bar| >= 2.0)",
        fontsize=10.0,
        fontweight="bold",
    )
    ax2.grid(True, axis="y", alpha=0.25)
    ax2.legend(loc="upper left", fontsize=8.3)

    fig.tight_layout()
    fig.savefig(out_path)
    plt.close(fig)


# ---------------------------------------------------------------------------
# Pipeline Orchestration
# ---------------------------------------------------------------------------


def _load_all_root_panels(
    inputs: StudyInputs,
    spread_model: dict[str, dict[str, float]],
) -> tuple[
    dict[str, pd.DataFrame],
    dict[str, pd.DataFrame],
    dict[str, dict[str, int]],
    pd.DataFrame,
    pd.DataFrame,
]:
    """Load 1-second event bars and build primary-spec P&L tables for all six roots."""
    panels: dict[str, pd.DataFrame] = {}
    root_pnls: dict[str, pd.DataFrame] = {}
    exclusion_audit: dict[str, dict[str, int]] = {}
    zn_events_filtered = pd.DataFrame()
    zn_bars_cache = pd.DataFrame()
    h_bounds = inputs.windows["holdout"]

    for root in ROOTS:
        LOG.info("Loading 1-second event bars for %s", root)
        cand_ev, cal_counts = filter_candidate_events(inputs, root)
        post_min = 65 if root in BASKET_ROOTS else 40
        bars = load_event_bars_1s(root, cand_ev, pre_min=5, post_min=post_min)
        panel, drop_counts = build_event_panel_from_bars(
            cand_ev,
            bars,
            root,
            inputs.tick_lookup,
            include_extras=(root == PRIMARY_ROOT),
            include_cont_fields=(root in BASKET_ROOTS),
        )
        panels[root] = panel
        exclusion_audit[root] = {**cal_counts, **drop_counts, "valid_pre_burnin": len(panel)}
        sig = compute_causal_signal(panel, root, holdout_bounds=h_bounds, direction=-1.0)
        exclusion_audit[root]["zero_sigma_events"] = int(sig["zero_sigma_flagged"].sum())
        exclusion_audit[root]["post_burnin_events"] = len(sig)
        root_pnls[root] = attach_pnl(
            sig,
            root,
            spread_model[root]["median_spread_ticks"],
            p_in_col="p_in_h30_d1_pts",
            fwd_col="fwd_h30_d1_pbps",
        )
        if root == PRIMARY_ROOT:
            zn_events_filtered = cand_ev
            zn_bars_cache = bars
    return panels, root_pnls, exclusion_audit, zn_events_filtered, zn_bars_cache


def _summarize_primary(
    zn_pnl: pd.DataFrame,
    zn_tk: float,
    windows: dict[str, tuple[dt.date, dt.date]],
) -> tuple[dict[str, dict[str, Any]], dict[str, dict[str, Any]]]:
    """Compute primary headline stats and supplemental diagnostics per window + pooled dev/val."""
    primary_windows: dict[str, dict[str, Any]] = {}
    primary_diag: dict[str, dict[str, Any]] = {}
    for wname in ("development", "validation", "seen"):
        sub = slice_window(zn_pnl, windows[wname])
        has_bi = wname in ("development", "seen")
        yrs = window_active_years(sub, windows[wname], has_burnin=has_bi)
        primary_windows[wname] = summarize_window(sub, yrs)
        primary_diag[wname] = summarize_diagnostics(
            sub, PRIMARY_ROOT, zn_tk, p_in_col="p_in_h30_d1_pts", fwd_col="fwd_h30_d1_pbps"
        )
        pnl_close = attach_pnl(
            sub,
            PRIMARY_ROOT,
            zn_tk,
            p_in_col="p_in_close_primary_pts",
            fwd_col="fwd_close_primary_pbps",
        )
        primary_diag[wname]["entry_close_mean_net_pbps"] = _clean_float(
            float(pnl_close["net_pbps"].mean())
        )
        primary_diag[wname]["entry_close_nw_t"] = _clean_float(
            newey_west_mean_t(pnl_close["net_pbps"].to_numpy(dtype=np.float64), maxlags=1)
        )

    dev_sub = slice_window(zn_pnl, windows["development"])
    val_sub = slice_window(zn_pnl, windows["validation"])
    pooled_dv = pd.concat([dev_sub, val_sub], ignore_index=True)
    pooled_yrs = window_active_years(
        dev_sub, windows["development"], has_burnin=True
    ) + window_active_years(val_sub, windows["validation"], has_burnin=False)
    primary_diag["dev_plus_val_pooled"] = summarize_window(pooled_dv, pooled_yrs)
    primary_diag["dev_plus_val_pooled_per_trade"] = summarize_per_trade(pooled_dv)
    return primary_windows, primary_diag


def _finalize_multiple_testing(
    secondary: list[dict[str, Any]],
    exploratory: list[dict[str, Any]],
    mt_info: dict[str, Any],
    *,
    extra_delay_srs: list[float],
    expl_srs: list[float],
    expl_returns: list[npt.NDArray[np.float64]],
    n_cont_searched: int,
) -> int:
    """Attach total-family DSR metrics to ``mt_info`` and return total variants evaluated."""
    all_part_a_srs = [*mt_info.pop("_dev_per_event_srs"), *extra_delay_srs, *expl_srs]
    best_sec_ret = mt_info.pop("_best_dev_returns")
    n_part_a = len(secondary) + len(EXTRA_DELAYS_S) + len(exploratory)
    mt_info["exploratory_variants_count"] = len(exploratory)
    mt_info["extra_delay_decay_count"] = len(EXTRA_DELAYS_S)
    mt_info["part_a_total_variants"] = n_part_a
    mt_info["part_b_continuation_variants_searched"] = n_cont_searched
    mt_info["total_variants_evaluated"] = n_part_a + n_cont_searched
    mt_info["best_secondary_dev"]["dsr_part_a_evaluated"] = deflated_sharpe_ratio(
        best_sec_ret, all_part_a_srs, n_part_a
    )
    best_expl_idx = int(np.nanargmax([s if math.isfinite(s) else -1e9 for s in expl_srs]))
    mt_info["best_exploratory_dev"] = {
        "name": exploratory[best_expl_idx]["name"],
        "development": exploratory[best_expl_idx]["development"],
        "validation": exploratory[best_expl_idx]["validation"],
        "seen": exploratory[best_expl_idx]["seen"],
        "dsr_part_a_evaluated": deflated_sharpe_ratio(
            expl_returns[best_expl_idx], all_part_a_srs, n_part_a
        ),
    }
    return n_part_a


def main() -> int:
    """Run the complete Round 2 GK-112 study (Part A + Part B) and write outputs."""
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(message)s")
    inputs = load_study_inputs()
    spread_model = compute_spread_model(inputs.spreads, inputs.degraded_dates, inputs.quality)
    panels, root_pnls, exclusion_audit, zn_ev, zn_bars = _load_all_root_panels(inputs, spread_model)

    zn_bars_1m = gk112.bars_1m(PRIMARY_ROOT)
    zn_bad = inputs.degraded_dates | quality_action_dates(
        inputs.quality, PRIMARY_ROOT, actions=("exclude", "separate")
    )
    rv20 = compute_trailing_20d_rv(zn_bars_1m, zn_bad, inputs.windows["holdout"])

    LOG.info("Running fail-closed causality check and clock alignment audit")
    causal_report = assert_signal_causal(
        zn_ev,
        zn_bars,
        zn_bars_1m,
        bad_dates=zn_bad,
        tick_lookup=inputs.tick_lookup,
        holdout_bounds=inputs.windows["holdout"],
    )
    clock_audit = audit_clock_alignment(zn_ev, zn_bars, inputs.windows["holdout"])

    zn_pnl = root_pnls[PRIMARY_ROOT]
    zn_tk = spread_model[PRIMARY_ROOT]["median_spread_ticks"]
    primary_windows, primary_diag = _summarize_primary(zn_pnl, zn_tk, inputs.windows)

    LOG.info("Evaluating Part A: 216-variant secondary family and exploratory variants")
    secondary, mt_info = run_secondary_family(panels, spread_model, inputs.windows)
    exploratory, expl_srs, expl_returns = run_exploratory_variants(
        panels, spread_model, inputs.windows
    )
    delay_decay, extra_delay_srs = run_delay_decay(panels[PRIMARY_ROOT], zn_tk, inputs.windows)

    LOG.info("Running Part A placebos and BBO mid-price verification")
    placebo_nr, zn_nr_panel = run_non_release_placebo(inputs, zn_tk)
    placebo_rm = run_random_minute_placebo(zn_ev, zn_tk, inputs.tick_lookup, inputs.windows)
    sign_flip, shuffled = run_sign_flip_and_shuffle(zn_pnl, inputs.windows)
    placebos = {
        "non_release_weekdays": placebo_nr,
        "random_minute_release_days": placebo_rm,
        "sign_flip": sign_flip,
        "shuffled_events": shuffled,
    }
    bbo_check = compute_bbo_mid_verification(inputs, zn_ev, zn_bars)
    breakdowns = compute_breakdowns(zn_pnl, root_pnls, rv20, inputs.windows)
    kill_criteria, gates = evaluate_kill_criteria_and_gates(
        primary_dev=primary_windows["development"],
        primary_val=primary_windows["validation"],
        pooled_dv=primary_diag["dev_plus_val_pooled"],
        placebo_nr_dev=placebo_nr["development"],
        delay_dev=delay_decay["development"],
        by_root_dev=breakdowns["by_root"]["development"],
        by_era=breakdowns["by_era"],
        g4_dev=primary_diag["development"],
    )

    LOG.info("Evaluating Part B: 48-variant dev-only continuation search and GK-112C-Gemini")
    bdf = build_basket_frame(panels, inputs.windows["holdout"])
    cont_search_variants, cont_search_summary = run_dev_continuation_search(
        panels, bdf, spread_model, inputs.windows
    )
    cont_proposal, prop_pnl = evaluate_frozen_continuation_proposal(
        inputs,
        panels,
        bdf,
        zn_nr_panel=zn_nr_panel,
        spread_model=spread_model,
        rv20=rv20,
    )

    n_part_a_variants = _finalize_multiple_testing(
        secondary,
        exploratory,
        mt_info,
        extra_delay_srs=extra_delay_srs,
        expl_srs=expl_srs,
        expl_returns=expl_returns,
        n_cont_searched=len(cont_search_variants),
    )

    results = {
        "metadata": {
            "signal": "GK-112",
            "round": 2,
            "researcher": "gemini",
            "conventions": {
                "exit_strictly_before_deadline": True,
                "scale_restarted_after_holdout": True,
                "zero_scale_floor_half_tick_date_specific": True,
                "cost_uses_instruments_min_price_increment": True,
                "headline_means_per_eligible_event_with_per_trade_alongside": True,
                "vol_terciles_fixed_on_development": True,
                "kc4_not_applicable_when_d1_nonpositive": True,
            },
            "primary_spec": {
                "root": PRIMARY_ROOT,
                "horizon_min": PRIMARY_HORIZON_MIN,
                "delta_s": PRIMARY_DELTA_S,
                "signal_form": "continuous",
                "threshold_k": None,
                "direction": "reversal",
            },
            "windows": inputs.manifest["windows"],
            "quality_csv_malformed_rows_repaired": inputs.quality_csv_malformed_rows,
            "causal_check": causal_report,
            "clock_alignment_audit": clock_audit,
            "spread_model": spread_model,
            "bbo_mid_verification_seen_zn": bbo_check,
            "exclusion_audit": exclusion_audit,
        },
        "development": primary_windows["development"],
        "validation": primary_windows["validation"],
        "seen": primary_windows["seen"],
        "primary_diagnostics": primary_diag,
        "kill_criteria": kill_criteria,
        "gates": gates,
        "n_variants_evaluated": n_part_a_variants + len(cont_search_variants),
        "multiple_testing": mt_info,
        "secondary": secondary,
        "exploratory": exploratory,
        "placebos": placebos,
        "delay_decay": delay_decay,
        "by_kind": breakdowns["by_kind"],
        "by_root": breakdowns["by_root"],
        "by_root_per_trade": breakdowns["by_root_per_trade"],
        "by_year": breakdowns["by_year"],
        "by_vol_tercile": breakdowns["by_vol_tercile"],
        "by_era": breakdowns["by_era"],
        "round2_continuation": {
            "search_summary": cont_search_summary,
            "search_variants": cont_search_variants,
            "proposal": cont_proposal,
        },
    }

    res_path = OUT_DIR / "results.json"
    res_path.write_text(json.dumps(results, indent=2, allow_nan=False) + "\n")
    LOG.info("Wrote %s", res_path)

    LOG.info("Generating PNG figures")
    paths_df = compute_minute_price_paths(zn_bars, zn_pnl)
    plot_cumulative_net_pnl(
        zn_pnl, inputs.windows, primary_windows, OUT_DIR / "fig1_cumulative_net_pnl.png"
    )
    plot_event_price_path(paths_df, inputs.windows, OUT_DIR / "fig2_event_price_path.png")
    plot_cross_root_and_placebos(
        breakdowns["by_root"], delay_decay, placebos, OUT_DIR / "fig3_cross_root_and_placebos.png"
    )
    plot_continuation_proposal(
        prop_pnl, cont_proposal, inputs.windows, OUT_DIR / "fig4_continuation_proposal.png"
    )
    LOG.info("Done.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
