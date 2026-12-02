"""Cash, mark-to-market, and performance calculations for a backtest sleeve."""

from __future__ import annotations

from math import isfinite, sqrt

import numpy as np
import pandas as pd
from inputs import Instrument, numbers, require_columns, segment_starts
from numpy.typing import NDArray


def build_ledger(
    bars: pd.DataFrame,
    fills: pd.DataFrame,
    position_units: NDArray[np.float64],
    *,
    kind: Instrument,
    multiplier: float,
    initial_cash_base: float,
) -> pd.DataFrame:
    """Book bar-end marks and fills in quote currency, then translate NAV to book currency.

    Args:
        bars: Validated bars, with cash flows per unit held before the bar opened.
        fills: One row per bar, including signed units, dirty accrual at fill, and fees.
        position_units: End-of-bar units after fills, starting flat in each segment.
        kind: Futures for variation cash accounting. Bond, equity, and FX trade principal.
        multiplier: Quote currency per unit per quoted price point.
        initial_cash_base: Initial NAV in book currency, held in book currency.
    """
    start = segment_starts(bars)
    prior = np.where(start, 0.0, np.r_[0.0, position_units[:-1]])
    delta = numbers(fills, "fill_units")
    mark = (numbers(bars, "close_px") + numbers(bars, "accrued_close_px", 0.0)) * multiplier
    prior_mark = np.where(start, mark, np.r_[mark[0], mark[:-1]])
    accrual = numbers(fills, "accrued_fill_px")
    fill_value = (numbers(fills, "fill_px") + accrual) * multiplier
    reference_value = (numbers(fills, "reference_px") + accrual) * multiplier
    holding_quote = prior * (mark - prior_mark)
    carry_quote = prior * numbers(bars, "cash_flow_quote_per_unit", 0.0)
    fee_quote = numbers(fills, "fee_quote")
    fx = numbers(bars, "fx_to_base", 1.0)

    if kind == "futures":
        variation_quote = holding_quote + delta * (mark - fill_value)
        principal_quote = np.zeros(len(bars))
        inventory_quote = np.zeros(len(bars))
    else:
        variation_quote = np.zeros(len(bars))
        principal_quote = -delta * fill_value
        inventory_quote = position_units * mark
    cash_quote = np.cumsum(variation_quote + principal_quote + carry_quote - fee_quote)
    equity_quote = cash_quote + inventory_quote
    equity_base = initial_cash_base + equity_quote * fx
    fx_pnl_base = np.r_[0.0, equity_quote[:-1]] * np.diff(fx, prepend=fx[0])

    ledger = bars[["bar_start", "bar_end", "segment", "close_px"]].copy()
    if "contract" in bars:
        ledger["contract"] = bars["contract"]
    ledger["position_units"] = position_units
    ledger["fill_units"] = delta
    ledger["mark_quote_per_unit"] = mark
    ledger["principal_quote"] = principal_quote
    ledger["variation_quote"] = variation_quote
    ledger["inventory_quote"] = inventory_quote
    ledger["carry_quote"] = carry_quote
    ledger["cash_quote"] = cash_quote
    ledger["fx_to_base"] = fx
    ledger["equity_base"] = equity_base
    ledger["market_and_carry_pnl_base"] = (
        holding_quote + delta * (mark - reference_value) + carry_quote
    ) * fx
    ledger["execution_cost_base"] = delta * (fill_value - reference_value) * fx
    ledger["fee_quote"] = fee_quote
    ledger["fee_base"] = fee_quote * fx
    ledger["fx_pnl_base"] = fx_pnl_base
    ledger["net_pnl_base"] = np.diff(equity_base, prepend=initial_cash_base)
    ledger["turnover_base"] = np.abs(delta * fill_value) * fx
    if "dv01_quote_per_unit" in bars:
        ledger["position_dv01_base"] = position_units * numbers(bars, "dv01_quote_per_unit") * fx
    return ledger


def reconcile_ledger(
    ledger: pd.DataFrame, initial_cash_base: float, *, atol_money: float = 1e-7
) -> dict[str, float]:
    """Check position, cash, NAV and P&L bridges, returning their largest absolute errors.

    Args:
        ledger: Chronological bar ledger as produced by the engine.
        initial_cash_base: Initial capital in book currency.
        atol_money: Absolute tolerance in the currency of each cash or NAV bridge.

    Raises:
        ValueError: A required value is invalid or a bridge fails.
    """
    if ledger.empty or not isfinite(initial_cash_base) or initial_cash_base <= 0:
        raise ValueError("a nonempty ledger and positive finite initial cash are required")
    if not isfinite(atol_money) or atol_money < 0:
        raise ValueError("atol_money must be finite and nonnegative")
    require_columns(ledger, ["segment"])
    position = numbers(ledger, "position_units")
    prior = np.r_[0.0, position[:-1]]
    if (prior[segment_starts(ledger)] != 0).any():
        raise ValueError("a position crossed a segment boundary")
    cash = numbers(ledger, "cash_quote")
    equity = numbers(ledger, "equity_base")
    net = numbers(ledger, "net_pnl_base")
    fx = numbers(ledger, "fx_to_base")
    fx_pnl = numbers(ledger, "fx_pnl_base")
    quote_equity = cash + numbers(ledger, "inventory_quote")
    fee_quote = numbers(ledger, "fee_quote")
    fee_base = numbers(ledger, "fee_base")
    if (fx <= 0).any() or (fee_quote < 0).any():
        raise ValueError("reconciliation requires positive FX rates and nonnegative fees")
    bridges = {
        "position_units": position - prior - numbers(ledger, "fill_units"),
        "cash_quote": np.diff(cash, prepend=0.0)
        - numbers(ledger, "principal_quote")
        - numbers(ledger, "variation_quote")
        - numbers(ledger, "carry_quote")
        + fee_quote,
        "equity_base": equity - initial_cash_base - quote_equity * fx,
        "fee_base": fee_base - fee_quote * fx,
        "fx_pnl_base": fx_pnl - np.r_[0.0, quote_equity[:-1]] * np.diff(fx, prepend=fx[0]),
        "net_pnl_base": net - np.diff(equity, prepend=initial_cash_base),
        "attribution_base": net
        - numbers(ledger, "market_and_carry_pnl_base")
        + numbers(ledger, "execution_cost_base")
        + fee_base
        - fx_pnl,
    }
    errors = {name: float(np.max(np.abs(residual))) for name, residual in bridges.items()}
    for name, error in errors.items():
        tolerance = 1e-9 if name == "position_units" else atol_money
        if not isfinite(error) or error > tolerance:
            raise ValueError(f"reconciliation failed for {name}: error {error:g} > {tolerance:g}")
    return errors


def performance_metrics(
    ledger: pd.DataFrame,
    initial_cash_base: float,
    *,
    periods_per_year: float | None = None,
    risk_free_per_period: float = 0.0,
) -> dict[str, int | float | None]:
    """Summarize flow-free book-currency NAV, including the first bar and both trade sides.

    Args:
        ledger: One NAV mark per selected period, plus total turnover within each period.
        initial_cash_base: NAV just before the first period.
        periods_per_year: Sampling frequency for an equally spaced return series.
        risk_free_per_period: Decimal return on the risk-free benchmark per period.

    Returns:
        Decimal returns, peak-to-trough loss, turnover ratios, and descriptive risk metrics.
    """
    if ledger.empty or not isfinite(initial_cash_base) or initial_cash_base <= 0:
        raise ValueError("a nonempty ledger and positive finite initial cash are required")
    if periods_per_year is not None and (not isfinite(periods_per_year) or periods_per_year <= 0):
        raise ValueError("periods_per_year must be positive and finite")
    if not isfinite(risk_free_per_period):
        raise ValueError("risk_free_per_period must be finite")
    equity = numbers(ledger, "equity_base")
    turnover = numbers(ledger, "turnover_base")
    if (equity <= 0).any() or (turnover < 0).any():
        raise ValueError("metrics require positive equity and nonnegative turnover")
    nav = np.r_[initial_cash_base, equity]
    returns = nav[1:] / nav[:-1] - 1
    volatility = float(returns.std(ddof=1)) if len(returns) > 1 else None
    growth = float(equity[-1] / initial_cash_base)
    total_return = growth - 1.0
    return {
        "periods": len(returns),
        "net_pnl_base": float(equity[-1] - initial_cash_base),
        "total_return": total_return,
        "max_drawdown": float(np.max(1 - nav / np.maximum.accumulate(nav))),
        "turnover_base": float(turnover.sum()),
        "turnover_over_prior_nav": float((turnover / nav[:-1]).sum()),
        "cagr": None
        if periods_per_year is None
        else growth ** (periods_per_year / len(returns)) - 1,
        "annualized_volatility": (
            volatility * sqrt(periods_per_year)
            if volatility is not None and periods_per_year is not None
            else None
        ),
        "annualized_sharpe": (
            float((returns.mean() - risk_free_per_period) / volatility * sqrt(periods_per_year))
            if volatility and periods_per_year is not None
            else None
        ),
    }
