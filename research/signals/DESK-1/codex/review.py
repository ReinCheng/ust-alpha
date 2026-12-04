"""Rebuild the DESK-1 results and variant ledger from the four isolated study extracts."""

from __future__ import annotations

import importlib.util
import json
import math
import os
import sys
import tomllib
from collections import defaultdict
from collections.abc import Sequence
from dataclasses import dataclass, replace
from datetime import date
from itertools import product
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import AbstractHolidayCalendar, GoodFriday, USFederalHolidayCalendar
from scipy import stats

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import auc1, eom1, fomc1, gk112

type Json = dict[str, Any]
type Floats = npt.NDArray[np.float64]
type Bools = npt.NDArray[np.bool_]

OUT = Path(__file__).resolve().parent
ROOTS = gk112.ROOTS
BASKET = ("ZF", "ZN", "ZB", "UB")
DURATION = dict(zip(ROOTS, (1.9, 4.1, 6.3, 8.4, 13.5, 18.5), strict=True))
NY = "America/New_York"
FEE_USD = 2.50
STRESS_TICKS = 1.5
REFERENCE_DV01_USD = 4_000
PRIMARY_DV01_USD = (1_000, 10_000)
MIN_DEVELOPMENT_TRADES = 20
DEPTH_SHARE = 0.10
DAILY = 15 * 60


@dataclass(frozen=True, slots=True)
class Span:
    """Inclusive market dates of one split."""

    start: date
    end: date

    def has(self, day: date) -> bool:
        """Check whether an event date belongs to this window."""
        return self.start <= day <= self.end

    @property
    def years(self) -> float:
        """Calendar-year exposure, including eligible flat events and gaps."""
        return ((self.end - self.start).days + 1) / 365.2425


@dataclass(frozen=True, slots=True)
class Leg:
    """One futures round trip in signed yield-equivalent bp and absolute DV01 share."""

    root: str
    gross_bp: float
    stress_bp: float
    share: float = 1.0
    liquidity: str = "normal"
    entry_s: int = 0
    exit_s: int = 0


@dataclass(frozen=True, slots=True)
class Episode:
    """One dated opportunity, with size determined by the information at its entry clock."""

    day: date
    legs: tuple[Leg, ...] = ()
    multiplier: float = 0.0
    delayed_legs: tuple[Leg, ...] = ()


@dataclass(frozen=True, slots=True)
class Variant:
    """One distinct policy and its ordered, priced opportunities (including flats)."""

    key: str
    params: Json
    rows: tuple[Episode, ...]
    source: str = "registered"
    continuous: bool = False
    basis_root: str | None = None
    excluded: int = 0
    timeouts: int = 0


@dataclass(frozen=True, slots=True)
class Family:
    """One search family with a single benchmark and development/seen-validation spans."""

    name: str
    primary: str
    spans: dict[str, Span]
    variants: tuple[Variant, ...]
    audit: Json


def import_study(study: str) -> ModuleType:
    """Import earlier Codex study helpers without executing their entry points."""
    sys.dont_write_bytecode = True
    name = f"desk1_source_{study.lower().replace('-', '_')}"
    path = OUT.parents[1] / study / "codex" / "study.py"
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(f"Could not load the prior {study} study")
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def study_spans(reader: ModuleType, name: str) -> dict[str, Span]:
    """Reject unexpected inputs before reading bars; only the declared redacted extracts qualify."""
    expected_dir = DATA_DIR / "studies" / reader.__name__.rsplit(".", 1)[-1]
    if reader.study_dir() != expected_dir or not (expected_dir / "MANIFEST.json").is_file():
        raise ValueError(f"Set USTALPHA_DATA_DIR to the isolated DESK-1 extracts for {name}")
    registration = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())
    registered = registration[expected_dir.name]
    manifest = reader.manifest()
    if registered != manifest["windows"] or manifest["study"] != name:
        raise ValueError(f"Mismatched holdout-redacted manifest for {name}")
    return {
        split: Span(*map(date.fromisoformat, registered[split]))
        for split in ("development", "validation")
    }


def leg_from_prices(
    root: str,
    entry_points: float,
    exit_points: float,
    tick_points: float,
    side: int,
    **kwargs: Any,
) -> Leg:
    """Convert a same-contract round trip to yield-equivalent bp using registered duration."""
    point_value_usd = 2_000 if root == "ZT" else 1_000
    factor = 10_000 / (entry_points * DURATION[root])
    return Leg(
        root,
        side * (exit_points - entry_points) * factor,
        (STRESS_TICKS * tick_points + FEE_USD / point_value_usd) * factor,
        **kwargs,
    )


@dataclass(frozen=True, slots=True)
class DepthSample:
    """Recent 08:30 payroll/CPI two-sided displayed depth in approximate USD DV01."""

    quotes: pd.DataFrame
    normal_dv01_usd: dict[str, float]

    def limit_usd(self, leg: Leg) -> float:
        """Apply the declared depth participation ceiling, using the weaker of both endpoints."""
        if leg.liquidity == "release":
            return DEPTH_SHARE * min(
                self.release_depth_usd(leg.root, leg.entry_s),
                self.release_depth_usd(leg.root, leg.exit_s),
            )
        multiplier = 0.25 if leg.liquidity == "urgent" else 0.50
        return DEPTH_SHARE * multiplier * self.normal_dv01_usd[leg.root]

    def release_depth_usd(self, root: str, clock_s: int) -> float:
        """Return tenth percentile around a release clock, ±15 seconds, in USD DV01."""
        mask = self.quotes["root"].eq(root) & self.quotes["clock_s"].between(
            clock_s - 15, clock_s + 14
        )
        values = self.quotes.loc[mask, "depth_dv01_usd"]
        if len(values) < 30:
            raise ValueError(f"Sparse depth calibration for {root} at release+{clock_s}s")
        return float(values.quantile(0.10))


def depth_sample(quotes: pd.DataFrame, events: pd.DataFrame) -> DepthSample:
    """Use GK quotes only for execution capacity, independent of the design ranking."""
    is_cpi_nfp = events["kinds"].str.contains(r"(?:^|\+)(?:cpi|empsit)(?:\+|$)")
    bid, ask = quotes["bid_px_00"], quotes["ask_px_00"]
    bids, asks = quotes["bid_sz_00"], quotes["ask_sz_00"]
    valid = (
        quotes["session_date"].isin(events.loc[is_cpi_nfp, "session_date"])
        & bid.gt(0)
        & ask.ge(bid)
        & bids.gt(0)
        & asks.gt(0)
    )
    frame = quotes.loc[valid, ["root", "ts", "session_date"]].copy()
    ny = frame["ts"].dt.tz_convert(NY)
    if not ny.dt.date.eq(frame["session_date"]).all() or frame.duplicated(["root", "ts"]).any():
        raise ValueError("Invalid release quote timestamps or duplicate quotes")
    frame["clock_s"] = ny.dt.hour * 3600 + ny.dt.minute * 60 + ny.dt.second - 30_600
    midpoint_points = (bid.loc[valid] + ask.loc[valid]) / 2
    point_value_usd = np.where(frame["root"].eq("ZT"), 2_000, 1_000)
    frame["depth_dv01_usd"] = (
        np.minimum(bids.loc[valid], asks.loc[valid])
        * midpoint_points
        * point_value_usd
        * frame["root"].map(DURATION)
        / 10_000
    )
    normal = (
        frame.loc[frame["clock_s"].between(-300, -61)]
        .groupby("root")["depth_dv01_usd"]
        .quantile(0.10)
    )
    if set(normal.index) != set(ROOTS) or not normal.gt(0).all():
        raise ValueError("Missing pre-release depth for at least one root")
    return DepthSample(frame, normal.to_dict())


@dataclass(frozen=True, slots=True)
class RiskTape:
    """Chronological leg and fit arrays. Private cost coefficients stay in memory."""

    dates: tuple[date, ...]
    multipliers: Floats
    shares: Floats
    gross_bp: Floats
    stress_bp: Floats
    lower_usd: Floats
    fit_upper_usd: Floats
    depth_upper_usd: Floats
    intercept_bp: Floats
    slope_bp_per_k: Floats

    def price(
        self, bases_usd: Floats, *, continuous: bool, depth_capped: bool, stress: bool = False
    ) -> tuple[Floats, Floats]:
        """Return episode net USD and executed position-base DV01 for each requested budget."""
        intended_usd = np.outer(bases_usd, self.multipliers)
        ceiling_usd = self.fit_upper_usd
        if depth_capped:
            ceiling_usd = np.minimum(ceiling_usd, self.depth_upper_usd)
        actual_usd = np.minimum(intended_usd, ceiling_usd) if continuous else intended_usd
        valid = (actual_usd <= ceiling_usd) & (actual_usd >= self.lower_usd) & (actual_usd > 0)
        actual_usd = np.where(valid, actual_usd, 0.0)
        if stress:
            net_bp = self.gross_bp - self.stress_bp
        else:
            # The in-range, floored desk_cost.order_cost_bp applied to actual per-leg order risk.
            order_dv01_k = actual_usd[:, :, None] * self.shares / 1_000
            order_bp = np.maximum(self.intercept_bp + self.slope_bp_per_k * order_dv01_k, 0)
            net_bp = self.gross_bp - 2 * np.sum(self.shares * order_bp, axis=2)
        return actual_usd * net_bp, actual_usd


def risk_tape(
    rows: Sequence[Episode], costs: dict[str, desk_cost.DeskCost], limits: dict[tuple, float]
) -> RiskTape:
    """Prepare per-round-trip costs and common feasibility limits for each event's legs."""
    n = len(rows)
    n_legs = max((len(row.legs) for row in rows), default=1)
    shares, c1, c2 = (np.zeros((n, n_legs)) for _ in range(3))
    lower_usd, high_usd, depth_usd = np.zeros(n), np.full(n, np.inf), np.full(n, np.inf)
    gross_bp, stress_bp = np.zeros(n), np.zeros(n)
    for i, row in enumerate(rows):
        for j, leg in enumerate(row.legs):
            cost = costs[leg.root]
            shares[i, j] = leg.share
            c1[i, j] = cost.c1_bp
            c2[i, j] = cost.c2_bp_per_k
            lower_usd[i] = max(lower_usd[i], 1_000 * cost.dv01_min_k / leg.share)
            high_usd[i] = min(high_usd[i], 1_000 * cost.dv01_max_k / leg.share)
            depth_usd[i] = min(depth_usd[i], limits[depth_key(leg)] / leg.share)
            gross_bp[i] += leg.share * leg.gross_bp
            stress_bp[i] += leg.share * leg.stress_bp
    return RiskTape(
        tuple(row.day for row in rows),
        np.array([row.multiplier if row.legs else 0.0 for row in rows]),
        shares,
        gross_bp,
        stress_bp,
        lower_usd,
        high_usd,
        depth_usd,
        c1,
        c2,
    )


def depth_key(leg: Leg) -> tuple[str, str, int, int]:
    """Build the capacity-cache key, shared across episodes at the same scheduled clocks."""
    return leg.root, leg.liquidity, leg.entry_s, leg.exit_s


def nw_mean(values: Floats, lag_one: bool) -> tuple[float, float]:
    """Return a mean's HAC t and standard error in the input units."""
    n = len(values)
    if n < 3:
        return math.nan, math.nan
    lag = min(n - 1, 1 if lag_one else math.floor(4 * (n / 100) ** (2 / 9)))
    centered = values - values.mean()
    variance = float(centered @ centered) / n
    for j in range(1, lag + 1):
        variance += 2 * (1 - j / (lag + 1)) * float(centered[j:] @ centered[:-j]) / n
    if variance <= 0:
        return math.nan, math.nan
    se = math.sqrt(variance / n)
    return float(values.mean()) / se, se


def summarize(
    tape: RiskTape,
    pnl_usd: Floats,
    actual_usd: Floats,
    basis_usd: float,
    span: Span,
    *,
    lag_one: bool,
) -> Json:
    """Summarize net USD, retaining zero P&L for eligible flat events."""
    traded = actual_usd > 0
    n_signals = int(np.count_nonzero(tape.multipliers))
    n_trades = int(traded.sum())
    n = len(pnl_usd)
    mean_usd = float(pnl_usd.mean()) if n else math.nan
    sd_usd = float(pnl_usd.std(ddof=1)) if n > 1 else math.nan
    # A duplicate date is one risk event for HAC. The primary extracts have distinct dates.
    unique = len(set(tape.dates)) == n
    totals_usd: dict[date, float] = defaultdict(float)
    if not unique:
        for day, value in zip(tape.dates, pnl_usd, strict=True):
            totals_usd[day] += float(value)
    scores = pnl_usd if unique else np.array(list(totals_usd.values()))
    t, se_usd = nw_mean(scores, lag_one)
    if not unique:
        se_usd *= len(scores) / n
    sr = mean_usd / sd_usd if sd_usd > 0 else math.nan
    if basis_usd > 0 and n_signals and not n_trades:
        mean_usd = math.nan
    return {
        "n_events": n,
        "n_signals_with_marks": n_signals,
        "n_trades": n_trades,
        "n_unfilled_at_size": n_signals - n_trades,
        "mean_net_usd_per_event": mean_usd,
        "mean_net_bp_per_event": mean_usd / basis_usd if basis_usd > 0 else math.nan,
        "mean_net_usd_per_trade": float(pnl_usd[traded].mean()) if n_trades else math.nan,
        "nw_t": t,
        "ci95_net_usd_per_event": [mean_usd - 1.96 * se_usd, mean_usd + 1.96 * se_usd],
        "sharpe_ann": sr * math.sqrt(n / span.years),
        "mean_pnl_usd_per_year": float(pnl_usd.sum()) / span.years
        if math.isfinite(mean_usd)
        else None,
    }


def add_risk_details(
    metrics: Json, tape: RiskTape, pnl_usd: Floats, actual_usd: Floats, span: Span
) -> None:
    """Add per-trade and realised full-calendar-year standard deviations and actual order sizes."""
    traded = actual_usd > 0
    trades_usd = pnl_usd[traded]
    full_years = {
        year: 0.0
        for year in range(span.start.year, span.end.year + 1)
        if span.has(date(year, 1, 1)) and span.has(date(year, 12, 31))
    }
    for day, value in zip(tape.dates, pnl_usd, strict=True):
        if day.year in full_years:
            full_years[day.year] += float(value)
    orders = (actual_usd[:, None] * tape.shares).ravel()
    orders = orders[orders > 0]
    metrics.update(
        {
            "sd_net_usd_per_trade": float(trades_usd.std(ddof=1)) if len(trades_usd) > 1 else None,
            "sd_pnl_usd_across_full_years": (
                float(np.std(list(full_years.values()), ddof=1)) if len(full_years) > 1 else None
            ),
            "n_full_years_for_sd": len(full_years),
            "min_order_dv01_usd": float(orders.min()) if len(orders) else None,
            "median_order_dv01_usd": float(np.median(orders)) if len(orders) else None,
            "max_order_dv01_usd": float(orders.max()) if len(orders) else None,
        }
    )


def optimize_size(
    tape: RiskTape, *, continuous: bool, depth_capped: bool, per_fill: bool = False
) -> tuple[int, str]:
    """Maximize development mean dollars per trigger or fill over whole USD DV01 and flat."""
    active = tape.multipliers > 0
    if not active.any():
        return 0, "no_priced_signals"
    ceiling_usd = tape.fit_upper_usd
    if depth_capped:
        ceiling_usd = np.minimum(ceiling_usd, tape.depth_upper_usd)
    lo = max(1, math.ceil(tape.lower_usd[active].max()))
    hi = math.floor(ceiling_usd[active].min())
    if hi < lo:
        return 0, "no_common_size_in_fit_and_depth" if depth_capped else "no_common_size_in_fit"
    # A continuous position clips each actual order, so lower base budgets are admissible.
    begin = 1 if continuous else lo
    best_usd, best_score_usd = 0, 0.0
    for start in range(begin, hi + 1, 256):
        amounts = np.arange(start, min(hi + 1, start + 256), dtype=float)
        pnl_usd, sizes_usd = tape.price(amounts, continuous=continuous, depth_capped=depth_capped)
        scores_usd = pnl_usd.sum(axis=1)
        if per_fill:
            n_fills = (sizes_usd > 0).sum(axis=1)
            np.divide(scores_usd, n_fills, out=scores_usd, where=n_fills > 0)
        index = int(scores_usd.argmax())
        if scores_usd[index] > best_score_usd:
            best_usd, best_score_usd = int(amounts[index]), float(scores_usd[index])
    if not best_usd:
        return 0, "flat_maximizes_development_pnl"
    return best_usd, "ceiling_binds" if best_usd == hi else "interior"


@dataclass(frozen=True, slots=True)
class ReleaseDesign:
    """Formation rule and seconds/minutes relative to the 08:30 BLS release."""

    roots: tuple[str, ...]
    hold_min: int
    delay_s: int
    threshold: float | None
    cpi_or_payrolls: bool = False

    @property
    def key(self) -> str:
        """Use a distinct key for each selected release rule."""
        size = "continuous" if self.threshold is None else str(self.threshold)
        release_set = "CPI-NFP" if self.cpi_or_payrolls else "all-BLS"
        return f"{'+'.join(self.roots)}/{self.hold_min}m/+{self.delay_s}s/{size}/{release_set}"


def release_designs() -> tuple[list[ReleaseDesign], dict[ReleaseDesign, str]]:
    """Enumerate all original fades and exactly the continuation designs declared in REPORT.md."""
    fades = [
        ReleaseDesign((root,), h, d, k)
        for root, h, d, k in product(ROOTS, (5, 15, 30), (1, 5, 60), (None, 0.5, 1.0, 2.0))
    ]
    prior = {
        ReleaseDesign(("ZN",), h, d, k, is_filtered)
        for h, d, k, is_filtered in product((1, 2, 3), (1, 5), (0.5, 1.0, 2.0), (False, True))
    }
    prior.update(
        ReleaseDesign((root,), h, 1, k)
        for root, h, k in product(BASKET, (2, 3, 5), (None, 1.0, 2.0))
    )
    prior.update(
        ReleaseDesign(("ZN",), h, d, k) for h, d, k in product((1, 2, 3), (1, 5), (None, 1.0))
    )
    prior.add(ReleaseDesign(BASKET, 30, 1, 2.0))
    added = [
        ReleaseDesign((root,), 3, 61, k) for root, k in product(("ZF", "ZN", "UB"), (1.0, 2.0))
    ]
    added.extend(
        ReleaseDesign((root,), hold, delay, 1.0)
        for root, hold, delay in product(("ZF", "ZN", "UB"), (3, 5), (240, 360))
    )
    assert len(fades) == 216
    assert len(prior) == 73
    assert len(set(added) - prior) == 18
    return fades, {
        **dict.fromkeys(sorted(prior, key=lambda cell: cell.key), "prior_round2"),
        **dict.fromkeys(added, "new"),
    }


def release_variant(
    design: ReleaseDesign,
    labels: dict[tuple[str, int, int], pd.DataFrame],
    next_release_s: dict[date, int],
    *,
    ride: bool,
    source: str,
) -> Variant:
    """Form directions at 08:31 and attach strictly post-decision, same-contract labels."""
    series = [labels[root, design.hold_min, design.delay_s] for root in design.roots]
    dates = sorted(set.intersection(*(set(frame.index) for frame in series)))
    rows: list[Episode] = []
    excluded, timeouts = 0, 0
    start_s = 60 + design.delay_s
    nominal_end_s = start_s + 60 * design.hold_min
    for day, cells in zip(
        dates, zip(*(frame.loc[dates].itertuples() for frame in series), strict=True), strict=True
    ):
        if design.cpi_or_payrolls and not {"cpi", "empsit"}.intersection(cells[0].kinds.split("+")):
            continue
        if ride and next_release_s.get(day, math.inf) <= nominal_end_s:
            continue
        signal = sum(cell.z1 for cell in cells) / len(cells)
        if not ride:
            signal *= -1
        if not ride and any(not math.isfinite(cell.fwd_pbps) for cell in cells):
            excluded += 1
            continue
        if signal == 0 or (design.threshold is not None and abs(signal) < design.threshold):
            rows.append(Episode(day))
            continue
        if ride and any(not math.isfinite(c.entry_s) or c.entry_s >= start_s + 5 for c in cells):
            timeouts += 1
            rows.append(Episode(day))
            continue
        if any(not math.isfinite(cell.fwd_pbps) for cell in cells):
            excluded += 1
            continue
        legs = tuple(
            leg_from_prices(
                root,
                cell.entry_points,
                cell.exit_points,
                cell.tick_points,
                1 if signal > 0 else -1,
                liquidity="release",
                share=1 / len(cells),
                entry_s=start_s,
                exit_s=int(cell.deadline_s),
            )
            for root, cell in zip(design.roots, cells, strict=True)
        )
        rows.append(Episode(day, legs, abs(signal) if design.threshold is None else 1.0))
    return Variant(
        design.key,
        {
            "roots": design.roots,
            "hold_min": design.hold_min,
            "delay_after_0831_s": design.delay_s,
            "threshold_abs_z1": design.threshold,
            "release_set": "CPI or Employment Situation" if design.cpi_or_payrolls else "all BLS",
            "entry_timeout_s": 5 if ride else None,
            "direction": "ride" if ride else "fade",
        },
        tuple(rows),
        source,
        design.threshold is None,
        design.roots[0] if len(design.roots) == 1 else None,
        excluded,
        timeouts,
    )


def load_release_families(spans: dict[str, Span]) -> tuple[Family, Family, DepthSample]:
    """Read one development/validation event range join per root and replay both directions."""
    study = import_study("GK-112")
    study.self_checks()
    data = study.load_study_data()
    source_audit: Json = {}
    fades, rides = release_designs()
    days = data.events["session_date"]
    mornings = data.events.loc[days.between(spans["development"].start, spans["validation"].end)]
    offsets = study.next_release_offsets(mornings, data.schedule)
    labels = {}
    for root in ROOTS:
        eligible, _ = study.eligible_sessions(
            mornings,
            data.rolls.loc[data.rolls["root"].eq(root)],
            data.degraded,
            data.rules,
            root,
        )
        times = {
            (design.hold_min, design.delay_s) for design in (*fades, *rides) if root in design.roots
        }
        last_s = max(60 + delay + 60 * horizon for horizon, delay in times)
        raw = gk112.bars_1s_windows(root, study.request_windows(eligible, last_s, before_s=300))
        tapes = study.session_tapes(raw, eligible)
        features = study.event_features(eligible, tapes, data.windows["seen"].start)
        study.assert_causal_features(raw, eligible, data.windows["seen"].start, features)
        features = features.dropna(subset=["z1"])
        source_audit[root] = {
            "n_eligible_before_feature_burn_in": len(eligible),
            "n_events_with_causal_score": len(features),
        }
        for hold, delay in sorted(times):
            marks = study.event_labels(
                features, tapes, offsets, study.Spec(root, hold, delay, None)
            )
            labels[root, hold, delay] = marks.set_index("session_date")
    return (
        Family(
            "GK-112",
            ReleaseDesign(("ZN",), 30, 1, None).key,
            spans,
            tuple(
                release_variant(cell, labels, offsets, ride=False, source="registered")
                for cell in fades
            ),
            source_audit,
        ),
        Family(
            "GK-112C",
            ReleaseDesign(("ZN",), 3, 1, None).key,
            spans,
            tuple(
                release_variant(cell, labels, offsets, ride=True, source=s)
                for cell, s in rides.items()
            ),
            source_audit,
        ),
        depth_sample(data.quotes, data.events),
    )


@dataclass(frozen=True, slots=True)
class AuctionDesign:
    """A fixed tenor-to-root schedule, with offsets in minutes from competitive close."""

    key: str
    mapping: dict[int, str]
    legs: tuple[Any, ...]
    coverage_legs: tuple[Any, ...]
    source: str = "registered"
    condition: str | None = None
    ex_minutes: bool = False
    offering_floor_usd: int = 0


def auction_designs(study: ModuleType) -> list[AuctionDesign]:
    """Enumerate the amended 228 tests, registered benchmarks and 18 new auction designs."""
    primary = AuctionDesign(
        "primary", study.PRIMARY_MAP, (study.PRE, study.POST), (study.PRE, study.POST)
    )
    variants = [primary]
    for (tenor, root), spec in product(study.GRID_MAPS, study.GRID):
        pre, post = spec.both_legs
        key = f"{tenor}y-{root}-{spec.leg}-{spec.length_min}m"
        if spec.leg != "pre":
            key += f"-plus{spec.post_start_min}m"
        active = {"pre": (pre,), "post": (post,), "both": (pre, post)}[spec.leg]
        variants.append(AuctionDesign(key, {tenor: root}, active, (pre, post)))
    for key in ("H-C1", "H-C2", "H-C3", "H-C4"):
        legs = (study.POST,) if key in ("H-C2", "H-C3") else primary.legs
        variants.append(replace(primary, key=key, legs=legs, condition=key))
    auc1b_legs = (study.PRE, study.Leg(5, 55, 1))
    variants.append(
        AuctionDesign(
            "AUC-1b",
            dict.fromkeys((5, 10, 20, 30), "UB"),
            auc1b_legs,
            auc1b_legs,
            source="prior_round2",
            offering_floor_usd=1_000_000_000,
        )
    )
    maps = ((5, "ZF"), (10, "ZN"), (30, "UB"))
    for (tenor, root), start, end in product(maps, (-60, -180), (-10, -1)):
        legs = (study.Leg(start, end, -1),)
        variants.append(
            AuctionDesign(
                f"new-{tenor}y-{root}-{start}:{end}-ex-minutes",
                {tenor: root},
                legs,
                legs,
                source="new",
                ex_minutes=True,
            )
        )
    for (tenor, root), start in product(maps[:2], (10, 15)):
        legs = (study.Leg(start, 30, 1),)
        variants.append(
            AuctionDesign(f"new-{tenor}y-{root}-post-{start}:30", {tenor: root}, legs, legs, "new")
        )
    for both in (False, True):
        legs = (
            (study.Leg(-180, -10, -1), study.Leg(10, 55, 1))
            if both
            else (study.Leg(-180, -10, -1),)
        )
        key = "new-pool-5y-10y-both" if both else "new-pool-5y-10y-pre"
        variants.append(
            AuctionDesign(key, dict(maps[:2]), legs, legs, source="new", ex_minutes=True)
        )
    assert len(variants) == 248
    assert len({cell.key for cell in variants}) == len(variants)
    return variants


def auction_variant(
    design: AuctionDesign, events: Sequence[Any], prices: dict, indicators: pd.DataFrame
) -> Variant:
    """Apply calendar and entry-known condition flags, then price each active auction leg."""
    rows = []
    excluded = 0
    for event in events:
        root = design.mapping[event.tenor_years]
        session = prices[root, event.day]
        if session.exclusions(design.coverage_legs):
            excluded += 1
            continue
        if design.condition is not None:
            flag = indicators.loc[event.key]
            if not flag[f"{design.condition}_value"] > flag[f"{design.condition}_cut"]:
                rows.append(Episode(event.day))
                continue
        legs = []
        for clock in design.legs:
            fill = session.fills[clock]
            assert fill is not None
            assert session.contract is not None
            if fill.entry.ts_ns >= fill.exit_ns:
                break
            urgent = (clock.position < 0 and clock.end_min >= -2) or (0 <= clock.start_min <= 5)
            legs.append(
                leg_from_prices(
                    root,
                    fill.entry.px,
                    fill.exit_px,
                    session.contract.tick_px,
                    clock.position,
                    liquidity="urgent" if urgent else "normal",
                )
            )
        if len(legs) == len(design.legs):
            rows.append(Episode(event.day, tuple(legs), 1.0))
        else:
            excluded += 1
    unique_roots = set(design.mapping.values())
    return Variant(
        design.key,
        {
            "tenor_to_root": design.mapping,
            "round_trips_minutes_from_close": [
                [c.start_min, c.end_min, c.position] for c in design.legs
            ],
            "excluded_fomc_minutes_days": design.ex_minutes,
            "conditioner": design.condition,
            "minimum_offering_usd": design.offering_floor_usd or None,
        },
        tuple(rows),
        design.source,
        basis_root=next(iter(unique_roots)) if len(unique_roots) == 1 else None,
        excluded=excluded,
    )


def load_auction_family(spans: dict[str, Span]) -> Family:
    """Price each auction session once and reuse earlier-only, same-tenor conditioner histories."""
    study = import_study("AUC-1")
    study.self_check()
    span = study.Window(spans["development"].start, spans["validation"].end)
    extract = auc1.study_dir()
    table = auc1.auctions()
    if table["auction_date"].max() > span.end:
        raise ValueError("Auction table contains dates outside the redacted window")
    table = table.loc[table["kind"].eq("nominal")]
    all_events = study.auction_calendar(table)
    events = [event for event in all_events if span.contains(event.day)]
    calendar, _ = study.read_calendar(extract, span)
    contracts, _ = study.read_contracts(extract, span)
    requested = defaultdict(set)
    designs = auction_designs(study)
    samples = {}
    allowed_offerings = dict(
        zip(
            (event.key for event in all_events),
            table.sort_values(["close_utc", "cusip"])["offering_amt"],
            strict=True,
        )
    )
    for design in designs:
        eligible, _ = study.screen_auctions(events, design.mapping, calendar)
        eligible = [
            event
            for event in eligible
            if (not design.ex_minutes or event.day not in calendar.minutes)
            and (
                not design.offering_floor_usd
                or allowed_offerings[event.key] >= design.offering_floor_usd
            )
        ]
        samples[design.key] = eligible
        for event in eligible:
            requested[design.mapping[event.tenor_years], event.day].update(design.coverage_legs)
    concessions = study.plan_history_concessions(all_events, span, calendar)
    for session, leg in concessions.values():
        requested[session].add(leg)
    prices, audit = study.fetch_prices(requested, contracts)
    indicators, history_audit = study.condition_history(table, concessions, prices, span.end)
    variants = tuple(
        auction_variant(cell, samples[cell.key], prices, indicators) for cell in designs
    )
    return Family(
        "AUC-1",
        "primary",
        spans,
        variants,
        {
            "batched_price_checks": dict(audit),
            "history_checks": history_audit,
            "auction_days_with_minutes": [d.isoformat() for d in sorted(calendar.minutes)],
        },
    )


@dataclass(frozen=True, slots=True)
class Holding:
    """Scheduled entry and exit days and New York minute clocks for one calendar trade."""

    day: date
    entry: date
    exit: date
    open_min: int
    close_min: int


def minute_books(
    reader: ModuleType,
    study: ModuleType,
    spans: dict[str, Span],
    clocks: dict[int, set[date] | None],
    next_open: dict[int, set[date]],
) -> tuple[dict, dict, Json]:
    """Read each one-minute panel once; retain strict pre-clock marks and requested opens."""
    extract = reader.study_dir()
    rolls = pd.read_parquet(extract / "rolls.parquet")
    roles = {root: study.parse_roles(rolls.loc[rolls["root"].eq(root)]) for root in ROOTS}
    terms = {
        contract
        for days in roles.values()
        for pair in days.values()
        for contract in (pair.front, pair.second)
        if contract is not None
    }
    instruments = pd.read_parquet(
        extract / "instruments.parquet",
        columns=[
            "instrument_id",
            "raw_symbol",
            "first_seen",
            "last_seen",
            "min_price_increment",
            "expiration",
        ],
    )
    joint_key = pd.MultiIndex.from_frame(instruments[["instrument_id", "raw_symbol"]])
    dated = study.parse_terms(instruments.loc[joint_key.isin(terms)])
    manifest = reader.manifest()
    books, opens, audit = {}, {}, {}
    for root in ROOTS:
        bars = reader.bars_1m(root)
        audit[root] = study.verify_bars(root, bars, roles[root], list(spans.values()))
        assert len(bars) == manifest["counts"][f"bars_1m/{root}"]
        books[root] = study.Book(root, roles[root], dated, study.clock_marks(bars, clocks))
        if not next_open:
            continue
        local_ts = bars["ts"].dt.tz_convert(NY)
        minute = local_ts.dt.hour * 60 + local_ts.dt.minute
        for clock, days in next_open.items():
            matches = bars.loc[minute.eq(clock) & bars["session_date"].isin(days)]
            columns = ["session_date", "instrument_id", "symbol", "open"]
            for day, ident, symbol, px in matches[columns].itertuples(index=False, name=None):
                opens[root, day, (ident, symbol), clock] = float(px)
    return books, opens, audit


def calendar_variant(
    key: str,
    params: Json,
    study: ModuleType,
    books: dict,
    holdings: Sequence[Holding],
    *,
    allocations: tuple[tuple[str, int], ...],
    gates: dict[date, bool] | None = None,
    source: str = "registered",
) -> Variant:
    """Form a calendar policy with same-contract holds and atomic entry for spread/basket legs."""
    rows = []
    excluded = 0
    for hold in holdings:
        if gates is not None and not gates.get(hold.day, False):
            rows.append(Episode(hold.day))
            continue
        legs = []
        for root, side in allocations:
            book = books[root]
            entry = study.enter(book, hold.entry, hold.exit, hold.open_min)
            if isinstance(entry, study.Missing):
                break
            end = study.price_at(book, hold.exit, entry.contract, hold.close_min, "exit")
            if isinstance(end, study.Missing) or end.ts <= entry.mark.ts:
                break
            legs.append(
                leg_from_prices(
                    root,
                    entry.mark.points,
                    end.points,
                    entry.tick_points,
                    side,
                    share=1 / len(allocations),
                )
            )
        if len(legs) == len(allocations):
            rows.append(Episode(hold.day, tuple(legs), 1.0))
        else:
            excluded += 1
    return Variant(
        key,
        {**params, "signed_equal_dv01_legs": allocations},
        tuple(rows),
        source,
        basis_root=allocations[0][0] if len(allocations) == 1 else None,
        excluded=excluded,
    )


def month_holdings(
    days: Sequence[date],
    months: Sequence[Any],
    start_offset: int,
    end_offset: int,
    clocks: tuple[int, int],
) -> tuple[Holding, ...]:
    """Translate fixed month-end session offsets to scheduled entry and exit clocks."""
    return tuple(
        Holding(days[m.end], days[m.end - start_offset], days[m.end - end_offset], *clocks)
        for m in months
        if m.end >= start_offset
    )


def month_end_family(spans: dict[str, Span], minute_study: ModuleType) -> Family:
    """Price the registered month-end families and the declared clock and curve variants."""
    study = import_study("EOM-1")
    business_day = pd.offsets.CustomBusinessDay(
        calendar=AbstractHolidayCalendar(rules=[*USFederalHolidayCalendar.rules, GoodFriday])
    )
    study.check_boundaries(business_day)
    days, months = study.regular_calendar(eom1.sessions())
    if not spans["development"].has(days[0]) or days[-1] != spans["validation"].end:
        raise ValueError("Month-end session calendar is outside its development/validation span")
    books, _, audit = minute_books(
        eom1, minute_study, spans, dict.fromkeys((885, 900, 905, 960)), {}
    )
    variants = []
    root_sets = [(root, ((root, 1),)) for root in ROOTS]
    root_sets.append(("basket", tuple((root, 1) for root in BASKET)))
    for (label, allocation), hold, clock in product(root_sets, range(1, 6), (900, 960)):
        variants.append(
            calendar_variant(
                f"{label}/{hold}d/{clock // 60:02}:00",
                {
                    "entry_offset_sessions": -hold,
                    "exit_offset_sessions": 0,
                    "entry_minute_ny": clock,
                    "exit_minute_ny": clock,
                },
                minute_study,
                books,
                month_holdings(days, months, hold, 0, (clock, clock)),
                allocations=allocation,
            )
        )

    primary_holds = month_holdings(days, months, 3, 0, (DAILY, DAILY))
    calendar = pd.read_csv(CONFIG_DIR / "calendars" / "treasury_auctions_notes_bonds.csv")
    calendar = calendar.loc[calendar["auction_date"].le(spans["validation"].end.isoformat())]
    issues, _ = study.issuance_features(
        study.nominal_auctions(calendar), days, months[-1].key, business_day
    )
    high_issue, _ = study.known_groups(issues, "issuance_dv01_usd", 12, "issuance_unavailable")
    vols = month_volatility(minute_study, books["ZN"], days, primary_holds)
    high_vol, _ = study.known_groups(vols, "vol_pbps", None, "trailing_volatility_unavailable")
    for key, description, gate in (
        ("H-E1", "E-5 through E+1 issuance DV01 above prior 12-month median", high_issue),
        ("H-E2", "quarter-end month", {m.key: days[m.end].month in (3, 6, 9, 12) for m in months}),
        (
            "H-E3",
            "20 prior daily same-contract returns: volatility above expanding median",
            high_vol,
        ),
    ):
        day_gates = {h.day: gate.get(h.day.isoformat()[:7], False) for h in primary_holds}
        variants.append(
            calendar_variant(
                key,
                {"conditioner": description, "parent": "ZN/3d/15:00"},
                minute_study,
                books,
                primary_holds,
                allocations=(("ZN", 1),),
                gates=day_gates,
            )
        )
    variants.append(
        calendar_variant(
            "H-E4",
            {"window": "15:00 to 16:00 on E"},
            minute_study,
            books,
            month_holdings(days, months, 0, 0, (900, 960)),
            allocations=(("ZN", 1),),
        )
    )
    for root, end_offset in product(("ZF", "ZN", "ZB"), (0, 1)):
        start, end = (885, 905) if end_offset == 0 else (900, 900)
        params = {
            "entry_offset_sessions": -3,
            "exit_offset_sessions": -end_offset,
            "entry_minute_ny": start,
            "exit_minute_ny": end,
        }
        variants.append(
            calendar_variant(
                f"new-{root}/E-3toE-{end_offset}/{start}:{end}",
                params,
                minute_study,
                books,
                month_holdings(days, months, 3, end_offset, (start, end)),
                allocations=((root, 1),),
                source="new",
            )
        )
    for (long, short), clock in product((("UB", "ZF"), ("ZN", "ZT")), (900, 960)):
        variants.append(
            calendar_variant(
                f"new-long{long}-short{short}/3d/{clock // 60:02}:00",
                {
                    "entry_offset_sessions": -3,
                    "exit_offset_sessions": 0,
                    "entry_minute_ny": clock,
                    "exit_minute_ny": clock,
                },
                minute_study,
                books,
                month_holdings(days, months, 3, 0, (clock, clock)),
                allocations=((long, 1), (short, -1)),
                source="new",
            )
        )
    assert len(variants) == 84
    return Family("EOM-1", "ZN/3d/15:00", spans, tuple(variants), {"panels": audit})


def month_volatility(
    study: ModuleType, book: Any, days: Sequence[date], holdings: Sequence[Holding]
) -> pd.DataFrame:
    """Read twenty same-contract links strictly before the entry day for the EOM volatility rule."""
    offsets = {day: i for i, day in enumerate(days)}
    rows = []
    for hold in holdings:
        entry = study.enter(book, hold.entry, hold.exit, DAILY)
        i = offsets[hold.entry]
        vol_pbps = math.nan
        if not isinstance(entry, study.Missing) and i >= 21:
            past = [book.marks.get((day, entry.contract, DAILY)) for day in days[i - 21 : i]]
            if all(mark is not None for mark in past):
                points = np.array([mark.points for mark in past])
                vol_pbps = float((10_000 * np.diff(points) / points[:-1]).std(ddof=1))
        rows.append((study.clock_utc(hold.entry, DAILY), hold.day.isoformat()[:7], vol_pbps))
    return pd.DataFrame(rows, columns=["entry_utc", "month", "vol_pbps"]).set_index("entry_utc")


def h1_holdings(
    study: ModuleType, calendar: Any, meetings: Sequence[Any], window: str
) -> tuple[Holding, ...]:
    """Translate pre-registered FOMC earned days to pre-clock calendar holdings."""
    holds = []
    for meeting in meetings:
        h = study.meeting_holding(calendar, meeting.day, window, DAILY)
        if not isinstance(h, study.Missing):
            holds.append(Holding(meeting.day, h.start, h.end, DAILY, DAILY))
    return tuple(holds)


def fomc_h1_family(
    spans: dict[str, Span],
    study: ModuleType,
    books: dict,
    calendar: Any,
    meetings: Sequence[Any],
    *,
    audit: Json,
) -> Family:
    """Build the 39 registered drift policies and nine earlier exits on scheduled meetings."""
    root_sets = [(root, ((root, 1),)) for root in ROOTS]
    root_sets.append(("basket", tuple((root, 1) for root in BASKET)))
    variants = []
    for (label, allocation), window in product(root_sets, study.H1_WINDOWS):
        holds = h1_holdings(study, calendar, meetings, window)
        variants.append(
            calendar_variant(
                f"{label}/{window}",
                {"earned_days": window, "clock_ny": "15:00"},
                study,
                books,
                holds,
                allocations=allocation,
            )
        )
    primary_holds = h1_holdings(study, calendar, meetings, study.PRIMARY_WINDOW)
    event_map = {meeting.day: meeting for meeting in meetings}
    trend, _ = study.zt_trend(books["ZT"], calendar, max(hold.entry for hold in primary_holds))
    flags = {
        "H-F1": ("scheduled SEP", {h.day: event_map[h.day].sep for h in primary_holds}),
        "H-F2": (
            "scheduled press conference, since 2011",
            {
                h.day: event_map[h.day].press is not None
                for h in primary_holds
                if h.day.year >= 2011
            },
        ),
        "H-F3": (
            "positive preceding 20 one-session ZT link returns",
            {h.day: trend[h.entry] > 0 for h in primary_holds},
        ),
        "H-F4": (
            "overlaps earned month-end window",
            {h.day: calendar.overlaps_eom(h.entry, h.exit) for h in primary_holds},
        ),
    }
    for key, (description, gate) in flags.items():
        variants.append(
            calendar_variant(
                key,
                {"conditioner": description, "parent": "ZN/T-1..T+1"},
                study,
                books,
                primary_holds,
                allocations=(("ZN", 1),),
                gates=gate,
            )
        )
    for root, (start, end_label) in product(
        ("ZF", "ZN", "ZB"), ((-2, "T-1"), (-1, "S-10m"), (-2, "S-10m"))
    ):
        holds = []
        for meeting in meetings:
            i = calendar.index.get(meeting.day)
            if i is None or i + start < 0:
                continue
            end = calendar.days[i - 1] if end_label == "T-1" else meeting.day
            end_min = DAILY if end_label == "T-1" else meeting.statement - 10
            holds.append(Holding(meeting.day, calendar.days[i + start], end, DAILY, end_min))
        variants.append(
            calendar_variant(
                f"new-{root}/T{start}-to-{end_label}",
                {"entry_offset_sessions": start, "entry_clock_ny": "15:00", "exit": end_label},
                study,
                books,
                holds,
                allocations=((root, 1),),
                source="new",
            )
        )
    assert len(variants) == 48
    return Family("FOMC-1 H1", "ZN/T-1..T+1", spans, tuple(variants), {"panels": audit})


def press_factor(frame: pd.DataFrame, study: ModuleType, lookback: int) -> pd.Series:
    """Compute the H2 trade sign before appending the current conference's P+60 outcome."""
    history = []
    side = []
    for move, target in frame.itertuples(index=False, name=None):
        side.append(
            study.press_decision(move, history, "regime", lookback).side
            if math.isfinite(move)
            else 0
        )
        history.append((move, target) if math.isfinite(move) and math.isfinite(target) else None)
    return pd.Series(side, index=frame.index)


def press_variant(
    study: ModuleType,
    root: str,
    observations: Sequence[Any],
    rule: str,
    *,
    hold: int,
    lookback: int,
    delayed_opens: dict,
) -> Variant:
    """Price original press-conference marks and store the next-minute fill sensitivity."""
    key = f"{root}/{rule}/{hold}m/{lookback}meetings"
    priced, exclusions = study.h2_events(root, observations, rule, hold, lookback, key=key)
    rows = []
    for event in priced:
        sample, trade, side = event.sample, event.trade, event.decision.side
        meeting = sample.event
        if side == 0:
            rows.append(Episode(meeting.day))
            continue
        leg = leg_from_prices(
            root,
            trade.entry.mark.points,
            trade.exit_mark.points,
            trade.entry.tick_points,
            side,
            liquidity="urgent",
        )
        delayed_entry = delayed_opens.get(
            (root, meeting.day, trade.entry.contract, meeting.press + 1)
        )
        delayed = ()
        if delayed_entry is not None:
            delayed_ts = study.clock_utc(meeting.day, meeting.press + 1)
            if trade.exit_mark.ts > delayed_ts:
                delayed = (
                    leg_from_prices(
                        root,
                        delayed_entry,
                        trade.exit_mark.points,
                        trade.entry.tick_points,
                        side,
                        liquidity="urgent",
                    ),
                )
        rows.append(Episode(meeting.day, (leg,), 1.0, delayed))
    return Variant(
        key,
        {
            "root": root,
            "rule": rule,
            "press_hold_min": hold,
            "history_meetings": lookback if rule == "regime" else None,
            "regime_target_min": 60 if rule == "regime" else None,
        },
        tuple(rows),
        basis_root=root,
        excluded=len(exclusions),
    )


def fomc_families(spans: dict[str, Span], study: ModuleType) -> tuple[Family, Family]:
    """Read the FOMC panel once and compute the two separately adjusted families."""
    study.synthetic_checks()
    study.synthetic_round2_checks()
    span = Span(spans["development"].start, spans["validation"].end)
    calendar = study.trading_calendar(fomc1.sessions())
    meetings = [
        m
        for m in study.meeting_calendar(CONFIG_DIR / "calendars" / "fomc_events.csv")
        if span.has(m.day) and m.scheduled
    ]
    press = [m for m in meetings if m.press is not None]
    assert all(span.has(day) for day in calendar.days)
    clocks = {**study.special_clocks(meetings), DAILY: None}
    open_requests = defaultdict(set)
    for meeting in press:
        open_requests[meeting.press + 1].add(meeting.day)
    books, delayed_opens, audit = minute_books(fomc1, study, spans, clocks, open_requests)
    h1 = fomc_h1_family(spans, study, books, calendar, meetings, audit=audit)
    roots = ("ZT", "ZF", "ZN", "ZB", "UB")
    variants = []
    for root in roots:
        samples = [study.observe_press(books[root], meeting, calendar) for meeting in press]
        times = pd.DatetimeIndex([study.clock_utc(m.day, m.press) for m in press])
        assert ((times[1:] - times[:-1]) > pd.Timedelta(minutes=60)).all()
        test = pd.DataFrame(
            [
                (
                    math.nan if isinstance(s.signal, study.Missing) else s.signal.statement_pbps,
                    math.nan if s.pair() is None else s.pair()[1],
                )
                for s in samples
            ],
            index=times,
        )
        lookbacks = (4, 8, 12) if root == "ZN" else (8,)
        for lookback in lookbacks:
            assert_causal(lambda frame, window=lookback: press_factor(frame, study, window), test)
        for rule, hold in product(("regime", "always_follow", "always_fade"), (30, 60, 90)):
            variants.append(
                press_variant(
                    study, root, samples, rule, hold=hold, lookback=8, delayed_opens=delayed_opens
                )
            )
        if root == "ZN":
            for lookback in (4, 12):
                variants.append(  # noqa: PERF401
                    press_variant(
                        study,
                        root,
                        samples,
                        "regime",
                        hold=60,
                        lookback=lookback,
                        delayed_opens=delayed_opens,
                    )
                )
    assert len(variants) == 47
    return h1, Family(
        "FOMC-1 H2",
        "ZN/regime/60m/8meetings",
        spans,
        tuple(variants),
        {"n_scheduled_press_conferences": len(press), "trailing_regime_causality": "passed"},
    )


def score_budget(
    tape: RiskTape,
    variant: Variant,
    family: Family,
    split: str,
    budget_usd: float,
    *,
    depth_capped: bool = False,
    stress: bool = False,
    detailed: bool = False,
) -> tuple[Json, Floats]:
    """Reprice and summarize a fixed reference, or a frozen development sizing policy."""
    pnl, sizes = tape.price(
        np.array([budget_usd]),
        continuous=variant.continuous,
        depth_capped=depth_capped,
        stress=stress,
    )
    span = family.spans[split]
    lag_one = family.name.startswith("GK-")
    metrics = summarize(tape, pnl[0], sizes[0], budget_usd, span, lag_one=lag_one)
    if variant.basis_root is not None:
        metrics["mean_net_pbps_per_event"] = (
            metrics["mean_net_bp_per_event"] * DURATION[variant.basis_root]
        )
    if detailed:
        add_risk_details(metrics, tape, pnl[0], sizes[0], span)
        metrics["n_clipped_positions"] = int(
            np.count_nonzero((sizes[0] > 0) & (sizes[0] < budget_usd * tape.multipliers))
        )
        if sizes[0].any():
            acted = sizes[0] > 0
            t_trade, _ = nw_mean(pnl[0][acted], lag_one)
            metrics["nw_t_per_trade"] = t_trade
            largest = int(pnl[0].argmax())
            without = np.delete(pnl[0], largest)
            metrics["largest_event"] = {"date": tape.dates[largest], "net_usd": pnl[0][largest]}
            metrics["without_largest_mean_net_usd_per_event"] = (
                without.mean() if len(without) else None
            )
            metrics["without_largest_nw_t"] = nw_mean(without, lag_one)[0]
    return metrics, pnl[0]


def variant_tapes(
    variant: Variant,
    family: Family,
    costs: dict[str, desk_cost.DeskCost],
    limits: dict[tuple, float],
    *,
    delayed: bool = False,
) -> dict[str, RiskTape]:
    """Split chronological episodes without transferring any outcome across splits."""
    rows = (
        tuple(replace(row, legs=row.delayed_legs) for row in variant.rows)
        if delayed
        else variant.rows
    )
    return {
        split: risk_tape([row for row in rows if period.has(row.day)], costs, limits)
        for split, period in family.spans.items()
    }


def fixed_prices(variant: Variant, family: Family, tapes: dict[str, RiskTape]) -> Json:
    """Reprice the named benchmark at both requested per-position DV01 units within the fit."""
    return {
        str(size): {
            "reference_dv01_usd": size,
            **{
                split: score_budget(tape, variant, family, split, size, detailed=True)[0]
                for split, tape in tapes.items()
            },
        }
        for size in PRIMARY_DV01_USD
    }


def holm(p_values: Floats) -> Floats:
    """Adjust one-sided positive-P&L p-values and count unavailable trials as p=1."""
    p_values = np.where(np.isfinite(p_values), p_values, 1.0)
    order = np.argsort(p_values, kind="stable")
    count = len(order)
    adjusted = np.empty(count)
    adjusted[order] = np.minimum(
        1.0, np.maximum.accumulate(p_values[order] * np.arange(count, 0, -1))
    )
    return adjusted


def sharpe(values: Floats) -> float:
    """Return per-episode Sharpe with zero-return flats and no annualization."""
    sd = float(values.std(ddof=1)) if len(values) > 1 else math.nan
    return float(values.mean()) / sd if sd > 0 else math.nan


def deflated_sharpe(values: Floats, trial_sharpes: Floats, n_trials: int) -> float:
    """Return the Bailey and López de Prado DSR on unannualized episode returns."""
    selected = sharpe(values)
    usable = trial_sharpes[np.isfinite(trial_sharpes)]
    if len(usable) < 2 or len(values) < 4 or not math.isfinite(selected):
        return math.nan
    gamma = 0.5772156649015329
    benchmark = float(usable.std(ddof=1)) * (
        (1 - gamma) * stats.norm.ppf(1 - 1 / n_trials)
        + gamma * stats.norm.ppf(1 - 1 / (math.e * n_trials))
    )
    skew = float(stats.skew(values, bias=False))
    kurtosis = float(stats.kurtosis(values, fisher=False, bias=False))
    variance = 1 - skew * selected + (kurtosis - 1) * selected**2 / 4
    return (
        float(stats.norm.cdf((selected - benchmark) * math.sqrt((len(values) - 1) / variance)))
        if variance > 0
        else math.nan
    )


def sizing_case(
    variant: Variant,
    family: Family,
    tapes: dict[str, RiskTape],
    *,
    depth_capped: bool,
    per_fill: bool = False,
) -> Json:
    """Freeze the development P&L optimum and evaluate both splits at that same order policy."""
    size, status = optimize_size(
        tapes["development"],
        continuous=variant.continuous,
        depth_capped=depth_capped,
        per_fill=per_fill,
    )
    return {
        "base_dv01_usd": size,
        "sizing_status": status,
        **{
            split: score_budget(
                tape, variant, family, split, size, depth_capped=depth_capped, detailed=True
            )[0]
            for split, tape in tapes.items()
        },
        "execution_stress": {
            split: score_budget(
                tape, variant, family, split, size, depth_capped=depth_capped, stress=True
            )[0]
            for split, tape in tapes.items()
        },
    }


def sizing(
    variant: Variant,
    family: Family,
    tapes: dict[str, RiskTape],
    costs: dict[str, desk_cost.DeskCost],
    limits: dict[tuple, float],
) -> Json:
    """Quantify depth-limited sizing, the fit-only scenario and an independent execution stress."""
    capped = sizing_case(variant, family, tapes, depth_capped=True)
    development = tapes["development"]
    depth_usd = development.depth_upper_usd[development.multipliers > 0]
    result = {
        "depth_capped": capped,
        "depth_ceiling_base_dv01_usd": float(depth_usd.min()) if len(depth_usd) else None,
        "fit_only": sizing_case(variant, family, tapes, depth_capped=False),
        "execution_stress_at_reference": {
            split: score_budget(tape, variant, family, split, REFERENCE_DV01_USD, stress=True)[0]
            for split, tape in tapes.items()
        },
    }
    if variant.continuous:
        result["depth_capped_optimum_per_fill"] = sizing_case(
            variant, family, tapes, depth_capped=True, per_fill=True
        )
    if family.name.endswith("H2"):
        later = variant_tapes(variant, family, costs, limits, delayed=True)
        budget = capped["base_dv01_usd"] or REFERENCE_DV01_USD
        result["execution_stress_with_entry_at_P_plus_1_min_open"] = {
            "base_dv01_usd": budget,
            "uses_depth_cap": capped["base_dv01_usd"] > 0,
            **{
                split: score_budget(
                    tape,
                    variant,
                    family,
                    split,
                    budget,
                    depth_capped=capped["base_dv01_usd"] > 0,
                    stress=True,
                )[0]
                for split, tape in later.items()
            },
        }
    return result


def check_preregistration(family: Family, primary: Variant) -> Json:
    """Cross-check counts and pre-cost means against the rounded public FINAL.md tables."""
    checks = {
        "GK-112": ((465, 207), (-3.22, -0.68), "pbps"),
        "AUC-1": ((386, 317), (0.441, 0.299), "bp"),
        "EOM-1": ((103, 41), (18.79, 17.24), "pbps"),
        "FOMC-1 H1": ((69, 31), (11.33, 12.54), "pbps"),
        "FOMC-1 H2": ((32, 31), None, "pbps"),
    }
    if family.name not in checks:
        return {"benchmark_type": "historical reference; no family-wide continuation primary"}
    counts, round_trip_gross, units = checks[family.name]
    observed = []
    for i, span in enumerate(family.spans.values()):
        rows = tuple(row for row in primary.rows if span.has(row.day))
        assert len(rows) == counts[i], (family.name, "primary event count", len(rows), counts[i])
        observed.append(len(rows))
        if round_trip_gross is not None:
            gross = np.mean(
                [row.multiplier * sum(leg.share * leg.gross_bp for leg in row.legs) for row in rows]
            )
            if units == "pbps":
                assert primary.basis_root is not None
                gross *= DURATION[primary.basis_root]
            tolerance = 0.0051 if units == "pbps" else 0.00051
            assert abs(gross - round_trip_gross[i]) < tolerance, (
                family.name,
                "primary gross replication",
            )
        if family.name == "FOMC-1 H2":
            assert sum(bool(row.legs) for row in rows) == (26, 31)[i]
    return {"matches_published_primary": True, "n_events_in_split_order": observed}


def verdict(
    family: Family, primary_sizing: Json, best: Json, best_sizing: Json, n_pass: int
) -> Json:
    """Judge viability using frozen validation, execution and the published study evidence."""
    primary = primary_sizing["execution_stress_at_reference"]
    chosen = best_sizing["execution_stress_at_reference"]
    best_net = best["validation"]["mean_net_usd_per_event"]
    best_stress = chosen["validation"]["mean_net_usd_per_event"]
    primary_positive = all(primary[split]["mean_net_usd_per_event"] > 0 for split in family.spans)
    valid_size = primary_sizing["depth_capped"]["base_dv01_usd"] > 0
    if family.name == "EOM-1":
        status = "yes" if primary_positive and valid_size and n_pass > 0 else "maybe"
        return {
            "desk_cost": status,
            "basis": (
                "Amended calendar primary and neighboring cells. The published holdout was "
                "weaker. Paper fills and duration-risk estimates can assess tradeability."
            ),
        }
    if family.name == "FOMC-1 H1":
        return {
            "desk_cost": "maybe" if primary_positive else "no",
            "basis": (
                "Pre-registered primary, with entry and exit away from the statement. "
                "A small published holdout is sensitive to individual meetings."
            ),
        }
    if family.name == "AUC-1":
        return {
            "desk_cost": "maybe"
            if max(best_net, primary["validation"]["mean_net_usd_per_event"]) > 0
            else "no",
            "basis": (
                "Conditional concession candidate. The underlying AUC-1b move faded on its "
                "published holdout. Confirmation requires new auctions and matching quotes."
            ),
        }
    if family.name == "GK-112C":
        qualified = (
            best["development"]["nw_t"] >= 2.5
            and best_net > 0
            and best_stress > 0
            and chosen["development"]["mean_net_usd_per_event"] > 0
            and best_sizing["depth_capped"]["base_dv01_usd"] > 0
            and (best["holm_p_development"] <= 0.05 or best["deflated_sharpe_development"] >= 0.95)
        )
        return {
            "desk_cost": "maybe" if primary_positive and best_net > 0 else "no",
            "meets_clean_holdout_referral_gate": qualified,
            "basis": (
                "Historical continuation. Release-window fills and missed trades drive "
                "viability. Claude controls access to the clean holdout."
            ),
        }
    if family.name == "GK-112":
        return {
            "desk_cost": "no",
            "meets_clean_holdout_referral_gate": False,
            "basis": "The registered fade failed. The development search offers weak support.",
        }
    return {
        "desk_cost": "no",
        "basis": (
            "The pre-registered H2 failed seen validation. New news-cycle data and fills "
            "would be needed to confirm a tuned press-conference result."
        ),
    }


def score_family(
    family: Family, costs: dict[str, desk_cost.DeskCost], limits: dict[tuple, float]
) -> Json:
    """Score all development variants, freeze the ranking, then attach validation outcomes."""
    records: list[Json] = []
    raw_p = []
    dev_pnl = []
    primary = next(cell for cell in family.variants if cell.key == family.primary)
    for cell in family.variants:
        rows = [row for row in cell.rows if family.spans["development"].has(row.day)]
        tape = risk_tape(rows, costs, limits)
        metrics, pnl_usd = score_budget(tape, cell, family, "development", REFERENCE_DV01_USD)
        enough = metrics["n_trades"] >= MIN_DEVELOPMENT_TRADES
        full = cell.continuous or metrics["n_unfilled_at_size"] == 0
        available = full and metrics["n_trades"] >= 3
        raw_p.append(float(stats.norm.sf(metrics["nw_t"])) if available else 1.0)
        dev_pnl.append(pnl_usd if available else np.empty(0))
        depth_score = None
        if enough and full:
            size, status = optimize_size(tape, continuous=cell.continuous, depth_capped=True)
            capped, _ = score_budget(tape, cell, family, "development", size, depth_capped=True)
            depth_score = {
                "base_dv01_usd": size,
                "sizing_status": status,
                "n_trades": capped["n_trades"],
                "mean_pnl_usd_per_year": capped["mean_pnl_usd_per_year"],
            }
        records.append(
            {
                "id": cell.key,
                "source": cell.source,
                "parameters": cell.params,
                "eligible_for_development_selection": enough and full,
                "development": metrics,
                "depth_capped_development_screen": depth_score,
                "n_missing_price_outcomes_both_splits": cell.excluded,
                "n_entry_timeouts_both_splits": cell.timeouts,
            }
        )
    n = len(records)
    assert len({record["id"] for record in records}) == n
    adjusted = holm(np.array(raw_p))
    sharpes = np.array([sharpe(x) for x in dev_pnl])
    for i, record in enumerate(records):
        record["holm_p_development"] = adjusted[i]
        record["deflated_sharpe_development"] = deflated_sharpe(dev_pnl[i], sharpes, n)
    ranked = sorted(
        (i for i in range(n) if records[i]["eligible_for_development_selection"]),
        key=lambda i: (
            -records[i]["development"]["mean_pnl_usd_per_year"],
            -records[i]["development"]["nw_t"],
            records[i]["id"],
        ),
    )
    if not ranked:
        raise ValueError(f"No development design meets coverage and trade count: {family.name}")
    winner = family.variants[ranked[0]]
    best = records[ranked[0]]
    capped_ranked = sorted(
        (
            i
            for i in ranked
            if records[i]["depth_capped_development_screen"]["n_trades"] >= MIN_DEVELOPMENT_TRADES
        ),
        key=lambda i: (
            -records[i]["depth_capped_development_screen"]["mean_pnl_usd_per_year"],
            records[i]["id"],
        ),
    )
    for cell, record in zip(family.variants, records, strict=True):
        valid_rows = [row for row in cell.rows if family.spans["validation"].has(row.day)]
        tape = risk_tape(valid_rows, costs, limits)
        record["validation"] = score_budget(tape, cell, family, "validation", REFERENCE_DV01_USD)[0]
    best_tapes = variant_tapes(winner, family, costs, limits)
    best_sizing = sizing(winner, family, best_tapes, costs, limits)
    primary_tapes = variant_tapes(primary, family, costs, limits)
    primary_sizing = (
        sizing(primary, family, primary_tapes, costs, limits) if winner != primary else best_sizing
    )
    capacity_best = None
    if capped_ranked:
        capped_winner = family.variants[capped_ranked[0]]
        if capped_winner == winner:
            capped_sizing = best_sizing
        elif capped_winner == primary:
            capped_sizing = primary_sizing
        else:
            capped_tapes = variant_tapes(capped_winner, family, costs, limits)
            capped_sizing = sizing(capped_winner, family, capped_tapes, costs, limits)
        capacity_best = {**records[capped_ranked[0]], "sizing": capped_sizing}
    n_pass = int(np.count_nonzero(adjusted <= 0.05))
    return {
        "n_variants": n,
        "n_new_variants": sum(c.source == "new" for c in family.variants),
        "n_holm_positive_at_0_05": n_pass,
        "n_development_selectable": len(ranked),
        "development": {
            "start": family.spans["development"].start,
            "end": family.spans["development"].end,
        },
        "validation": {
            "start": family.spans["validation"].start,
            "end": family.spans["validation"].end,
            "seen": True,
        },
        "primary": {
            "id": primary.key,
            "parameters": primary.params,
            "fixed_size_repricing": fixed_prices(primary, family, primary_tapes),
            "sizing": primary_sizing,
            "replication": check_preregistration(family, primary),
        },
        "best_design": {**best, "sizing": best_sizing},
        "best_design_at_depth": capacity_best,
        "top_five_ids_in_development_order": [records[i]["id"] for i in ranked[:5]],
        "verdict": verdict(family, primary_sizing, best, best_sizing, n_pass),
        "audit": family.audit,
        "variants": records,
    }


def synthetic_checks() -> None:
    """Test per-leg desk dollars, sequential ticket count, clipping, fit floor and size optima."""
    sample_date = date(2022, 1, 3)
    leg = Leg("ZN", 0.50, 0.25)
    synthetic_cost = desk_cost.DeskCost("synthetic", 0.05, 0.01, 1.0, 10.0)
    costs = {"ZN": synthetic_cost}
    limits = {depth_key(leg): 4_800.0}
    episode = Episode(sample_date, (leg,), 1.0)
    tape = risk_tape([episode], costs, limits)
    one, dv01_usd = tape.price(
        np.array([500.0, 2_000.0, 11_000.0]), continuous=False, depth_capped=False
    )
    np.testing.assert_allclose(one[:, 0], [0, synthetic_cost.trade_pnl_usd(0.5, 2.0), 0])
    np.testing.assert_allclose(dv01_usd[:, 0], [0, 2_000, 0])
    doubled = risk_tape([replace(episode, legs=(leg, leg))], costs, limits)
    four_order_usd, _ = doubled.price(np.array([2_000.0]), continuous=False, depth_capped=False)
    np.testing.assert_allclose(four_order_usd, one[1, 0] * 2)
    np.testing.assert_allclose(optimize_size(tape, continuous=False, depth_capped=False)[0], 10_000)
    assert optimize_size(tape, continuous=False, depth_capped=True) == (4_800, "ceiling_binds")
    clipped = risk_tape([replace(episode, multiplier=3.0)], costs, limits)
    _, actual = clipped.price(np.array([2_000.0]), continuous=True, depth_capped=True)
    np.testing.assert_allclose(actual, [[4_800.0]])
    shortfall = risk_tape([episode], costs, {depth_key(leg): 999.0})
    assert optimize_size(shortfall, continuous=False, depth_capped=True)[0] == 0
    half = replace(leg, share=0.5)
    basket = risk_tape([replace(episode, legs=(half, half))], costs, limits)
    spread_usd, _ = basket.price(np.array([4_000.0]), continuous=False, depth_capped=False)
    np.testing.assert_allclose(spread_usd, four_order_usd)
    np.testing.assert_allclose(holm(np.array([0.01, 0.04, 0.03, np.nan])), [0.04, 0.09, 0.09, 1])


def safe_json(value: Any) -> Any:
    """Serialize finite values with modest precision for P&L and statistics."""
    if isinstance(value, dict):
        return {key: safe_json(item) for key, item in value.items()}
    if isinstance(value, (tuple, list)):
        return [safe_json(item) for item in value]
    if isinstance(value, np.generic):
        return safe_json(value.item())
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, float):
        return round(value, 6) if math.isfinite(value) else None
    return value


def main() -> None:
    """Run the declared review with byte-reproducible output and no access to holdout prices."""
    sys.dont_write_bytecode = True
    scratch = OUT / ".scratch"
    scratch.mkdir(exist_ok=True)
    os.environ.setdefault("MPLCONFIGDIR", str(scratch / "matplotlib"))
    synthetic_checks()
    split_maps = {
        name: study_spans(reader, name)
        for name, reader in (("GK-112", gk112), ("AUC-1", auc1), ("EOM-1", eom1), ("FOMC-1", fomc1))
    }
    costs = desk_cost.load(DATA_DIR / "desk_cost.toml")
    if not set(ROOTS).issubset(costs):
        raise ValueError("The isolated desk cost table must cover every registered futures root")
    print("Preparing GK-112 fade and ride", flush=True)
    fade, ride, depth = load_release_families(split_maps["GK-112"])
    print("Preparing AUC-1", flush=True)
    auc = load_auction_family(split_maps["AUC-1"])
    minute_study = import_study("FOMC-1")
    print("Preparing EOM-1", flush=True)
    month = month_end_family(split_maps["EOM-1"], minute_study)
    print("Preparing FOMC-1 H1 and H2", flush=True)
    h1, h2 = fomc_families(split_maps["FOMC-1"], minute_study)
    families = (fade, ride, auc, month, h1, h2)
    unique_limits = {
        depth_key(leg): leg
        for family in families
        for cell in family.variants
        for row in cell.rows
        for leg in (*row.legs, *row.delayed_legs)
    }
    limits = {key: depth.limit_usd(leg) for key, leg in unique_limits.items()}
    results = {}
    for family in families:
        print(f"Scoring {family.name} ({len(family.variants)} distinct specifications)", flush=True)
        results[family.name] = score_family(family, costs, limits)
    quote_dates = depth.quotes["session_date"]
    result = {
        "review": "DESK-1",
        "n_variants": sum(r["n_variants"] for r in results.values()),
        "n_new_variants": sum(r["n_new_variants"] for r in results.values()),
        "selection": {
            "reference_dv01_usd": REFERENCE_DV01_USD,
            "min_development_trades": MIN_DEVELOPMENT_TRADES,
            "objective": "maximum annual net USD in development at the common DV01",
            "inference": (
                "Eligible-event Bartlett HAC with one-sided Holm and "
                "Bailey and López de Prado DSR within each family"
            ),
        },
        "depth_calibration": {
            "source": "GK-112 release BBO, CPI and payrolls only",
            "first_date": quote_dates.min(),
            "last_date": quote_dates.max(),
            "n_release_dates": quote_dates.nunique(),
            "depth_quantile": 0.1,
            "size_fraction_of_depth": DEPTH_SHARE,
            "normal_hours_proxy_fraction": 0.50,
            "urgent_hours_proxy_fraction": 0.25,
        },
        "signals": results,
    }
    destination = OUT / "results.json"
    # Compact variant ledger stays below the repository's 2 MB artifact limit.
    destination.write_text(
        json.dumps(safe_json(result), sort_keys=True, allow_nan=False, separators=(",", ":")) + "\n"
    )


if __name__ == "__main__":
    main()
