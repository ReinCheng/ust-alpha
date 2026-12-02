#!/usr/bin/env python3
"""Simulate target positions in one chronological sleeve and emit an auditable ledger."""

from __future__ import annotations

import argparse
import json
from collections.abc import Sequence
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Literal

import numpy as np
import pandas as pd
from accounting import build_ledger, performance_metrics, reconcile_ledger
from inputs import Instrument, numbers, prepare_bars, prepare_decisions, segment_starts
from numpy.typing import NDArray


@dataclass(frozen=True)
class Costs:
    """Per-unit and notional fees, plus adverse execution costs in price basis points."""

    fee_quote_per_unit: float = 0.0
    fee_pbps: float = 0.0
    half_spread_pbps: float = 0.0
    slippage_pbps: float = 0.0
    impact_pbps: float = 0.0

    def __post_init__(self) -> None:
        for value in (
            self.fee_quote_per_unit,
            self.fee_pbps,
            self.half_spread_pbps,
            self.slippage_pbps,
            self.impact_pbps,
        ):
            if not isfinite(value) or value < 0:
                raise ValueError("cost coefficients must be finite and nonnegative")


@dataclass(frozen=True)
class Backtest:
    """One accounting row per bar and one status row per decision."""

    ledger: pd.DataFrame
    orders: pd.DataFrame


def _schedule(bars: pd.DataFrame, orders: pd.DataFrame, latency: pd.Timedelta) -> NDArray[np.intp]:
    span = bars.groupby("segment", sort=False).agg(
        start=("bar_start", "first"), end=("bar_end", "last")
    )
    first = orders["segment"].map(span["start"])
    last = orders["segment"].map(span["end"])
    if (first.isna() | (orders["decision_ts"] < first) | (orders["decision_ts"] > last)).any():
        raise ValueError("each decision_ts must belong to its declared segment")

    orders["order_ts"] = orders["decision_ts"] + latency
    opens = pd.DatetimeIndex(bars["bar_start"]).asi8
    released = pd.DatetimeIndex(orders["order_ts"]).asi8
    candidate = np.searchsorted(opens, released, side="left")
    safe_candidate = candidate.clip(max=len(bars) - 1)
    starts = bars["bar_start"].iloc[safe_candidate].reset_index(drop=True)
    ends = bars["bar_end"].iloc[safe_candidate].reset_index(drop=True)
    segment = bars["segment"].to_numpy(dtype=str)[safe_candidate]
    valid = (candidate < len(bars)) & (segment == orders["segment"].to_numpy(dtype=str))
    orders["candidate_bar_start"] = starts.where(valid)
    orders["candidate_bar_end"] = ends.where(valid)

    replaced = valid & orders["candidate_bar_start"].duplicated(keep="last")
    deadline = orders["deadline_ts"]
    expired = (starts >= deadline) | (orders["fill_model"].ne("next-bar") & (ends > deadline))
    orders["status"] = np.select(
        [~valid, replaced.to_numpy(dtype=bool), expired.to_numpy(dtype=bool)],
        ["no_bar", "superseded", "expired"],
        default="scheduled",
    )
    orders["requested_units"] = np.nan
    return candidate


def _changes(positions: NDArray[np.float64], bars: pd.DataFrame) -> NDArray[np.float64]:
    prior = np.concatenate(([0.0], positions[:-1]))
    return positions - np.where(segment_starts(bars), 0.0, prior)


def _vectorized(
    bars: pd.DataFrame, orders: pd.DataFrame, candidate: NDArray[np.intp]
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    active = orders["status"].eq("scheduled").to_numpy(dtype=bool)
    slots = candidate[active]
    targets = np.full(len(bars), np.nan)
    targets[slots] = numbers(orders, "target_units")[active]
    held = pd.Series(targets).groupby(bars["segment"], sort=False).ffill().fillna(0.0)
    positions = np.asarray(held, dtype=np.float64)
    requested = _changes(positions, bars)[slots]
    orders.loc[active, "requested_units"] = requested
    orders.loc[active, "status"] = np.where(requested == 0, "unchanged", "filled")
    return positions, numbers(bars, "open_px")


def _match(
    bar: pd.Series,
    order: pd.Series,
    units: float,
    rng: np.random.Generator,
    *,
    limit_miss_rate: float,
    max_vwap_participation: float,
) -> tuple[str, float]:
    model = order["fill_model"]
    open_px = float(bar["open_px"])
    if units == 0:
        return "unchanged", open_px
    if model == "next-bar":
        return "filled", open_px
    if model == "vwap":
        fits = abs(units) <= max_vwap_participation * float(bar["volume_units"])
        return ("filled", float(bar["vwap_px"])) if fits else ("insufficient_volume", open_px)
    limit_px = float(order["limit_px"])
    through = float(bar["low_px"]) < limit_px if units > 0 else float(bar["high_px"]) > limit_px
    if not through:
        return "no_trade_through", open_px
    if rng.random() < limit_miss_rate:
        return "limit_miss", open_px
    return "filled", limit_px


def _event_loop(
    bars: pd.DataFrame,
    orders: pd.DataFrame,
    candidate: NDArray[np.intp],
    *,
    seed: int,
    limit_miss_rate: float,
    max_vwap_participation: float,
) -> tuple[NDArray[np.float64], NDArray[np.float64]]:
    rng = np.random.default_rng(seed)
    active = np.flatnonzero(orders["status"].eq("scheduled"))
    order_at_bar = np.full(len(bars), -1, dtype=np.intp)
    order_at_bar[candidate[active]] = active
    positions = np.zeros(len(bars))
    reference = numbers(bars, "open_px").copy()
    position = 0.0
    starts = segment_starts(bars)
    for i, order_id in enumerate(order_at_bar):
        if starts[i]:
            position = 0.0
        if order_id >= 0:
            order = orders.iloc[order_id]
            target = float(order["target_units"])
            requested = target - position
            status, reference[i] = _match(
                bars.iloc[i],
                order,
                requested,
                rng,
                limit_miss_rate=limit_miss_rate,
                max_vwap_participation=max_vwap_participation,
            )
            orders.loc[order_id, "requested_units"] = requested
            orders.loc[order_id, "status"] = status
            if status == "filled":
                position = target
        positions[i] = position
    return positions, reference


def _price_fills(
    bars: pd.DataFrame,
    orders: pd.DataFrame,
    candidate: NDArray[np.intp],
    units: NDArray[np.float64],
    reference: NDArray[np.float64],
    *,
    costs: Costs,
    kind: Instrument,
    multiplier: float,
) -> pd.DataFrame:
    filled = orders["status"].eq("filled")
    aggressive = filled & orders["fill_model"].ne("limit")
    market_bars = candidate[aggressive.to_numpy(dtype=bool)]
    impact_pbps = np.zeros(len(market_bars))
    if costs.impact_pbps and len(market_bars):
        liquidity = numbers(orders.loc[aggressive], "impact_liquidity_units")
        impact_pbps = costs.impact_pbps * np.sqrt(np.abs(units[market_bars]) / liquidity)

    fill_px = reference.copy()
    adverse_pbps = costs.half_spread_pbps + costs.slippage_pbps + impact_pbps
    fill_px[market_bars] += (
        np.sign(units[market_bars]) * np.abs(reference[market_bars]) * adverse_pbps / 10_000
    )
    accrual = numbers(bars, "accrued_open_px", 0.0)
    dirty_px = fill_px + accrual
    filled_bars = candidate[filled.to_numpy(dtype=bool)]
    if not np.isfinite(dirty_px[filled_bars]).all():
        raise ValueError("non-finite execution price")
    if kind != "futures" and (np.minimum(fill_px, dirty_px)[filled_bars] <= 0).any():
        raise ValueError("execution price must be positive for cash instruments")
    fee = np.abs(units) * (
        costs.fee_quote_per_unit + np.abs(dirty_px) * multiplier * costs.fee_pbps / 10_000
    )

    orders["fill_units"] = 0.0
    orders["reference_px"] = np.nan
    orders["fill_px"] = np.nan
    orders["accrued_fill_px"] = np.nan
    orders["fee_quote"] = 0.0
    orders.loc[filled, "fill_units"] = units[filled_bars]
    orders.loc[filled, "reference_px"] = reference[filled_bars]
    orders.loc[filled, "fill_px"] = fill_px[filled_bars]
    orders.loc[filled, "accrued_fill_px"] = accrual[filled_bars]
    orders.loc[filled, "fee_quote"] = fee[filled_bars]
    market = orders["fill_model"].eq("next-bar")
    orders["fill_ts"] = orders["candidate_bar_start"].where(market, orders["candidate_bar_end"])
    orders["fill_ts"] = orders["fill_ts"].where(filled)
    return pd.DataFrame(
        {
            "fill_units": units,
            "fill_px": fill_px,
            "reference_px": reference,
            "accrued_fill_px": accrual,
            "fee_quote": fee,
        }
    )


def _check_boundaries(
    bars: pd.DataFrame, positions: NDArray[np.float64], *, allow_open_end: bool
) -> None:
    ends = np.flatnonzero(np.concatenate((segment_starts(bars)[1:], [not allow_open_end])))
    open_ends = ends[positions[ends] != 0]
    if len(open_ends):
        segment = bars["segment"].iloc[open_ends[0]]
        raise ValueError(f"segment {segment} ends with an open position")


def simulate(
    bars: pd.DataFrame,
    decisions: pd.DataFrame,
    *,
    kind: Instrument,
    initial_cash_base: float,
    multiplier: float = 1.0,
    engine: Literal["vectorized", "event"] = "vectorized",
    latency: str | pd.Timedelta = "0s",
    costs: Costs = Costs(),
    limit_miss_rate: float = 0.0,
    max_vwap_participation: float = 1.0,
    seed: int = 0,
    allow_open_end: bool = False,
) -> Backtest:
    """Fill eligible target changes and mark positions in book currency at each bar end.

    Args:
        bars: Chronological half-open UTC intervals with executable prices and marks.
        decisions: Point-in-time, signed absolute unit targets with optional fill deadlines.
        kind: Instrument accounting convention for the sleeve.
        initial_cash_base: Capital before the first bar, denominated in book currency.
        multiplier: Quote currency per unit of position per quoted price point.
        engine: Vectorized next-open baseline or event loop with all three fill models.
        latency: Delay from decision to order release, including information processing.
        costs: Fee and adverse price coefficients. Zero-valued defaults are for reconciliation.
        limit_miss_rate: Probability of a miss conditional on an eligible trade-through.
        max_vwap_participation: Maximum fraction of observed window volume for a full fill.
        seed: Random generator seed for passive misses in chronological order.
        allow_open_end: Mark an open last segment without synthesizing a liquidation.

    Returns:
        Bar-level ledger and decision-level timestamps, fills and statuses.
    """
    delay = pd.Timedelta(latency)
    if pd.isna(delay) or delay < pd.Timedelta(0):
        raise ValueError("latency must be finite and nonnegative")
    if not isfinite(multiplier) or multiplier <= 0:
        raise ValueError("multiplier must be finite and positive")
    if not isfinite(initial_cash_base) or initial_cash_base <= 0:
        raise ValueError("initial_cash_base must be finite and positive")
    if not 0 <= limit_miss_rate <= 1 or not 0 < max_vwap_participation <= 1:
        raise ValueError("limit_miss_rate must be in [0, 1] and participation in (0, 1]")
    if kind not in ("futures", "bond", "fx", "equity"):
        raise ValueError(f"unknown instrument kind: {kind}")
    if engine not in ("vectorized", "event"):
        raise ValueError(f"unknown engine: {engine}")

    orders = prepare_decisions(decisions, kind, use_impact=costs.impact_pbps > 0)
    models = set(orders["fill_model"])
    if engine == "vectorized" and models - {"next-bar"}:
        raise ValueError("VWAP and limit fills require the event engine")
    bars = prepare_bars(bars, kind, models)
    candidate = _schedule(bars, orders, delay)
    if engine == "event":
        positions, reference = _event_loop(
            bars,
            orders,
            candidate,
            seed=seed,
            limit_miss_rate=limit_miss_rate,
            max_vwap_participation=max_vwap_participation,
        )
    else:
        positions, reference = _vectorized(bars, orders, candidate)
    _check_boundaries(bars, positions, allow_open_end=allow_open_end)
    units = _changes(positions, bars)
    fills = _price_fills(
        bars, orders, candidate, units, reference, costs=costs, kind=kind, multiplier=multiplier
    )
    ledger = build_ledger(
        bars,
        fills,
        positions,
        kind=kind,
        multiplier=multiplier,
        initial_cash_base=initial_cash_base,
    )
    return Backtest(ledger, orders)


def _cli_run(args: argparse.Namespace) -> dict[str, object]:
    costs = Costs(
        args.fee_quote_per_unit,
        args.fee_pbps,
        args.half_spread_pbps,
        args.slippage_pbps,
        args.impact_pbps,
    )
    result = simulate(
        pd.read_csv(args.bars, dtype={"segment": str, "contract": str}),
        pd.read_csv(args.decisions, dtype={"segment": str}),
        kind=args.kind,
        initial_cash_base=args.initial_cash_base,
        multiplier=args.multiplier,
        latency=args.latency,
        engine=args.engine,
        costs=costs,
        limit_miss_rate=args.limit_miss_rate,
        max_vwap_participation=args.max_vwap_participation,
        seed=args.seed,
        allow_open_end=args.allow_open_end,
    )
    attempted = int(result.orders["requested_units"].fillna(0).ne(0).sum())
    filled = int(result.orders["status"].eq("filled").sum())
    report = {
        "reconciliation": reconcile_ledger(
            result.ledger, args.initial_cash_base, atol_money=args.atol_money
        ),
        "metrics": performance_metrics(
            result.ledger,
            args.initial_cash_base,
            periods_per_year=args.periods_per_year,
            risk_free_per_period=args.risk_free_per_period,
        ),
        "pnl_attribution_base": {
            name: float(result.ledger[name].sum())
            for name in (
                "market_and_carry_pnl_base",
                "fx_pnl_base",
                "execution_cost_base",
                "fee_base",
            )
        },
        "order_summary": {
            "attempted": attempted,
            "filled": filled,
            "fill_rate": filled / attempted if attempted else None,
            "status_counts": result.orders["status"].value_counts().sort_index().to_dict(),
        },
    }
    args.out.mkdir(parents=True, exist_ok=True)
    result.ledger.to_csv(args.out / "ledger.csv", index=False)
    result.orders.to_csv(args.out / "orders.csv", index=False)
    (args.out / "summary.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    return report


def main(argv: Sequence[str] | None = None) -> int:
    """Run, reconcile or summarize a backtest using CSV inputs and JSON diagnostics."""
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    run = sub.add_parser("run", help="simulate bars and signed target orders")
    run.add_argument("bars", type=Path)
    run.add_argument("decisions", type=Path)
    run.add_argument("--kind", required=True, choices=("futures", "bond", "fx", "equity"))
    run.add_argument("--multiplier", type=float, default=1.0)
    run.add_argument("--engine", choices=("vectorized", "event"), default="vectorized")
    run.add_argument("--latency", default="0s", help="decision-to-order delay, e.g. 1s")
    for flag in (
        "fee-quote-per-unit",
        "fee-pbps",
        "half-spread-pbps",
        "slippage-pbps",
        "impact-pbps",
        "limit-miss-rate",
    ):
        run.add_argument(f"--{flag}", type=float, default=0.0)
    run.add_argument("--max-vwap-participation", type=float, default=1.0)
    run.add_argument("--seed", type=int, default=0)
    run.add_argument("--allow-open-end", action="store_true")
    run.add_argument("--out", type=Path, required=True)
    check = sub.add_parser("reconcile", help="verify ledger identities")
    metrics = sub.add_parser("metrics", help="summarize NAV and turnover")
    for cmd in (check, metrics):
        cmd.add_argument("ledger", type=Path)
    for cmd in (run, check, metrics):
        cmd.add_argument("--initial-cash-base", type=float, required=True)
    for cmd in (run, check):
        cmd.add_argument("--atol-money", type=float, default=1e-7)
    for cmd in (run, metrics):
        cmd.add_argument("--periods-per-year", type=float, help="use only with regular returns")
        cmd.add_argument("--risk-free-per-period", type=float, default=0.0)

    args = parser.parse_args(argv)
    try:
        if args.command == "run":
            print(json.dumps(_cli_run(args), allow_nan=False))
        else:
            ledger = pd.read_csv(args.ledger, dtype={"segment": str, "contract": str})
            result: dict[str, float] | dict[str, int | float | None]
            if args.command == "reconcile":
                result = reconcile_ledger(
                    ledger, args.initial_cash_base, atol_money=args.atol_money
                )
            else:
                result = performance_metrics(
                    ledger,
                    args.initial_cash_base,
                    periods_per_year=args.periods_per_year,
                    risk_free_per_period=args.risk_free_per_period,
                )
            print(json.dumps(result, allow_nan=False))
    except (ValueError, OSError, OverflowError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
