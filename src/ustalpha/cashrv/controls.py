"""The pre-card C0 engine controls on the development sample."""

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from math import fsum, isclose, sqrt

import numpy as np
import pandas as pd

from ustalpha.cashrv.cards import Plan, plan_entries, simulate
from ustalpha.cashrv.curve import HEDGE_ROOTS
from ustalpha.cashrv.marks import CTD_YEARS
from ustalpha.cashrv.pnl import GC, Carry, Entry, Market, UnpricedTradeError, futures_path
from ustalpha.screen.verdict import newey_west_t

type ControlRows = list[dict[str, str | bool | int | float]]


def _nearest(frame: pd.DataFrame, column: str, term: float) -> pd.DataFrame:
    return (
        frame.assign(distance=(frame[column] - term).abs())
        .sort_values(["date", "distance", "cusip"])
        .drop_duplicates("date")
    )


def _corr(cash_bp: Sequence[float], future_bp: Sequence[float]) -> tuple[float, float]:
    if len(cash_bp) < 2 or np.std(cash_bp) <= 0 or np.std(future_bp) <= 0:
        return np.nan, np.nan
    corr = float(np.corrcoef(cash_bp, future_bp)[0, 1])
    beta = corr * float(np.std(cash_bp) / np.std(future_bp))
    return corr, beta


def _reconcile_entries(market: Market, eligible: pd.DataFrame, root: str) -> tuple[Entry, ...]:
    nearest = _nearest(eligible.loc[eligible["root"].eq(root)], "maturity_years", CTD_YEARS[root])
    picks = nearest.set_index("date")["cusip"]
    dates = market.futures_marks[root].index.intersection(list(market.full_sessions))
    return tuple(
        Entry(cusip=str(picks[day]), entry_day=day, due=due, root=root, style="future_single")
        for day, due in zip(market.sessions[:-1], market.sessions[1:], strict=True)
        if day in picks.index and day in dates and due in dates
    )


def reconcile_control(market: Market, eligible: pd.DataFrame) -> ControlRows:
    """C0.1 one-day cash-vs-futures correlation and cash-on-future beta per root."""
    results: ControlRows = []
    for root in HEDGE_ROOTS:
        entries = _reconcile_entries(market, eligible, root)
        # Reconciliation uses paired marks. The nearest eligible bond is chosen before
        # these checks and a missing or flagged pair never promotes a runner-up.
        quoted = [
            entry
            for entry in entries
            if market.cash_marks[entry.cusip]["checked"]
            .reindex([entry.entry_day, entry.due], fill_value=False)
            .all()
        ]
        priced = plan_entries(market, quoted)
        pair = Plan(
            orders=tuple(p for p in priced.orders if p.trade.exit == p.trade.entry.due),
            skipped=priced.skipped,
        )
        sim = simulate(market, pair)
        corr, beta = _corr(sim.trades["cash_bp"].to_list(), (-sim.trades["hedge_bp"]).to_list())
        results.append(
            {
                "root": root,
                "pairs": len(sim.fills),
                "attempts": len(entries),
                "correlation": corr,
                "slope": beta,
                "passed": corr >= 0.90 and 0.85 <= beta <= 1.15,
            }
        )
    return results


def placebo_control(
    market: Market, plan: Plan, carry: Carry = GC, *, max_gross_per_trade_bp: float = np.inf
) -> dict[str, str | bool | int | float]:
    """C0.4 gross mean and lag-10 daily t, cost identity and four-year daily MDE."""
    sim = simulate(market, plan, carry)
    gross, net = (sim.daily[name].to_numpy(dtype=float) for name in ("gross_bp", "net_bp"))
    t = newey_west_t(gross, lag=10)
    trade_mean = float(sim.trades["gross_bp"].mean())
    paid = fsum(sim.daily["order_bp"]) + fsum(sim.daily["roll_bp"])
    identity_error = (fsum(gross - net) - paid) / len(gross)
    sd = float(np.std(gross, ddof=1))
    return {
        "passed": (
            abs(t) < 2
            and trade_mean <= max_gross_per_trade_bp
            and isclose(identity_error, 0.0, abs_tol=1e-12)
        ),
        "trades": len(sim.fills),
        "days": len(gross),
        "gross_daily_bp": float(gross.mean()),
        "gross_bp_per_trade": trade_mean,
        "gross_daily_nw_t": t,
        "net_daily_bp": float(net.mean()),
        "mean_order_and_roll_cost_bp": paid / len(gross),
        "mean_cost_identity_error_bp": identity_error,
        "holdout_mde_daily_bp": 2 * sd / sqrt(4 * 252),
        "unpriced": sum(plan.skipped.values()),
    }


def _month_end_entries(market: Market, eligible: pd.DataFrame) -> Iterable[Entry]:
    calendar = pd.Series(market.sessions)
    groups = calendar.groupby(pd.DatetimeIndex(market.sessions).to_period("M"))
    picks = _nearest(eligible.loc[eligible["cash_bucket"].eq(5)], "maturity_years", 5)
    nearest = picks.set_index("date")["cusip"]
    full = frozenset(market.full_sessions)
    for _, month in groups:
        if len(month) < 4:
            continue
        entry, due = month.iloc[-4], month.iloc[-1]
        if entry in full and due <= market.full_sessions[-1] and entry in nearest.index:
            yield Entry(
                cusip=str(nearest[entry]), entry_day=entry, due=due, root="ZF", style="unhedged"
            )


@dataclass(frozen=True, slots=True, kw_only=True)
class EomPair:
    """Cash and ZF long-equivalent daily bp with both endpoint marks."""

    cash_bp: list[float]
    futures_bp: list[float]


def _eom_pairs(market: Market, plan: Plan) -> tuple[EomPair, ...]:
    pairs = []
    for fill in simulate(market, plan).fills:
        day = fill.trade.entry.entry_day
        marks = market.futures_marks["ZF"]
        dates = fill.daily.index
        observed = dates.isin(marks.index)
        cash_prices = market.cash_marks[fill.trade.entry.cusip]["checked"]
        observed &= cash_prices.reindex(dates, fill_value=False).to_numpy(dtype=bool)
        paired = observed & np.r_[False, observed[:-1]]
        try:
            future = futures_path(marks, dates)
        except UnpricedTradeError:
            continue
        if day not in market.full_sessions:
            msg = "Month-end control unexpectedly entered on a shortened session"
            raise AssertionError(msg)
        pairs.append(
            EomPair(
                cash_bp=fill.daily.loc[paired, "cash_bp"].tolist(),
                futures_bp=future[paired].tolist(),
            )
        )
    return tuple(pairs)


def eom_control(market: Market, eligible: pd.DataFrame) -> dict[str, str | bool | int | float]:
    """C0.5 compare the month-end five-year cash position with long ZF."""
    plan = plan_entries(market, _month_end_entries(market, eligible))
    pairs = _eom_pairs(market, plan)
    left = [bp for pair in pairs for bp in pair.cash_bp]
    right = [bp for pair in pairs for bp in pair.futures_bp]
    corr, slope = _corr(left, right)
    return {
        "passed": corr >= 0.80,
        "correlation": corr,
        "slope": slope,
        "pairs": len(left),
        "trades": len(plan.orders),
        "unpriced": sum(plan.skipped.values()),
    }
