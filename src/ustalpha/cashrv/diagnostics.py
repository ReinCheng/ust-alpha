"""Aggregate cash RV costs, residual paths, concentration and hedge exposures."""

from collections import Counter
from collections.abc import Mapping
from dataclasses import replace
from datetime import date
from math import isfinite, sqrt
from typing import cast

import numpy as np
import pandas as pd

from ustalpha.cashrv.cards import Simulation, se_floor
from ustalpha.cashrv.curve import SurveyFits
from ustalpha.cashrv.pnl import (
    DV01_USD,
    SPRING_2020,
    Carry,
    Market,
    UnpricedTradeError,
    execute,
    prepare_trade,
    trade_costs,
    trade_sessions,
)
from ustalpha.cashrv.windows import ny_clock
from ustalpha.risk.exposure import rolling_exposure
from ustalpha.risk.pca import factor_returns, rolling_pca
from ustalpha.screen.verdict import long_run_sd

type Numbers = dict[str, float | int]


def finite(values: Numbers) -> Numbers:
    """Keep defined aggregate metrics, with no raw observations."""
    return {name: value for name, value in values.items() if isfinite(value)}


def _trade_groups(trades: pd.DataFrame, keys: pd.Series) -> dict[str, Numbers]:
    return {
        str(key): finite(
            {
                "trades": len(rows),
                "cash_bp_per_trade": float(rows["cash_bp"].mean()),
                "hedge_bp_per_trade": float(rows["hedge_bp"].mean()),
                "gross_bp_per_trade": float(rows["gross_bp"].mean()),
                "round_trip_bp": float(rows["cost_bp"].mean()),
                "net_bp_per_trade": float(rows["net_bp"].mean()),
                "net_total_usd": float(rows["net_bp"].sum()) * DV01_USD,
            }
        )
        for key, rows in trades.groupby(keys)
    }


def breakdowns(sim: Simulation) -> dict[str, dict[str, Numbers]]:
    """Report gross, net and cost by entry year, cash bucket, hedge bucket and cash side."""
    trades = sim.trades
    if trades.empty:
        return {}
    return {
        "entry_year": _trade_groups(trades, pd.to_datetime(trades["entry"]).dt.year),
        "cash_bucket": _trade_groups(trades, trades["cash_bucket"]),
        "hedge_bucket": _trade_groups(trades, trades["root"]),
        "side": _trade_groups(trades, trades["side"].map({1: "long", -1: "short"})),
    }


def concentration(sim: Simulation) -> Numbers:
    """Daily P&L shares, hit rate, top-day/trade exclusions and leave-one-year-out."""
    daily, trades = sim.daily["net_bp"], sim.trades
    years = pd.DatetimeIndex(daily.index).year
    before, after = (pd.Timestamp(day) for day in SPRING_2020)
    days = pd.DatetimeIndex(daily.index)
    spring = (days >= before) & (days <= after)
    total = float(daily.sum())
    best = trades.groupby("entry")["net_bp"].sum().max()
    trimmed = trades["net_bp"].nsmallest(len(trades) - int(np.ceil(0.01 * len(trades))))
    values: Numbers = {
        "net_total_bp": total,
        "net_total_usd": total * DV01_USD,
        "net_without_best_5_days_bp": total - float(daily.nlargest(5).sum()),
        "best_day_share": float(daily.max() / total) if total > 0 else np.nan,
        "best_entry_cohort_share": float(best / total) if total > 0 else np.nan,
        "march_april_2020_net_bp": float(daily.loc[spring].sum()),
        "march_april_2020_share": float(daily.loc[spring].sum() / total) if total != 0 else np.nan,
        "net_bp_per_trade_without_top_1pct": float(trimmed.mean()),
        "hit_rate": float(trades["net_bp"].gt(0).mean()),
    }
    for omitted in sorted(set(years)):
        info = se_floor(daily.loc[years != omitted])
        values[f"net_daily_t_without_{omitted}"] = info.t
        values[f"net_daily_bp_without_{omitted}"] = info.mean_bp
    return finite(values)


def _regime_sessions(dates: pd.Index) -> dict[str, pd.Index]:
    years = pd.DatetimeIndex(dates).year
    return {
        f"{start}-{end % 100:02d}": block
        for start, end in ((2010, 2015), (2016, 2018), (2019, 2021), (2022, 2023), (2024, 2026))
        if len(block := dates[(years >= start) & (years <= end)])
    }


def regime_table(sim: Simulation) -> dict[str, Numbers]:
    """Daily P&L date splits for each year and for intersecting PROCESS regimes."""
    days = sim.daily.index
    years = pd.DatetimeIndex(days).year
    groups = {str(year): days[years == year] for year in sorted(set(years))}
    return {
        label: finite(
            {
                "days": len(values),
                "net_daily_bp": se_floor(values).mean_bp,
                "net_total_bp": float(values.sum()),
                "net_daily_t": se_floor(values).t,
            }
        )
        for label, dates in (groups | _regime_sessions(days)).items()
        if len(values := sim.daily.loc[dates, "net_bp"])
    }


def execution_summary(sim: Simulation, market: Market) -> Numbers:
    """Trace fallback, deferral, specialness and stale-quote exposure counts."""
    fills = sim.fills
    shorts = sum((f.trade.entry.side < 0) + len(f.trade.cash_legs) for f in fills)
    charged = sum(fill.charged_shorts for fill in fills)
    positions = {day: i for i, day in enumerate(market.sessions)}
    gross_inventory = np.zeros(len(market.sessions), dtype=int)
    for fill in fills:
        trade = fill.trade
        gross_inventory[positions[trade.entry.entry_day] : positions[trade.exit] + 1] += 1 + bool(
            trade.futures or trade.cash_legs
        )
    fallbacks = sum(bool(f.trade.fallback) for f in fills)
    data: Numbers = {
        "short_legs": shorts,
        "soma_charged_short_legs": charged,
        "soma_charged_short_share": charged / shorts if shorts else np.nan,
        "soma_total_bp": float(sim.daily["soma_bp"].sum()),
        "fallbacks": fallbacks,
        "fallback_share": fallbacks / len(fills) if fills else np.nan,
        "forced_exits": sum(f.trade.forced for f in fills),
        "deferred_exits": sum(f.trade.exit != f.trade.entry.due for f in fills),
        "max_gross_dv01_usd": float(gross_inventory.max()) * DV01_USD,
    }
    return finite(data)


def residual_paths(
    sim: Simulation,
    surveys: SurveyFits,
    market: Market,
    *,
    before: int = 0,
) -> dict[str, list[Numbers] | Numbers]:
    """Observed buy-survey residuals and same-day EOD price-source change in yield bp."""
    dates = pd.Index(market.sessions)
    cols = surveys.panel.set_index(["date", "cusip"])
    filled = [(f.trade.entry.entry_day, f.trade.entry.cusip) for f in sim.fills]
    hedge = [(f.trade.entry.entry_day, leg.name) for f in sim.fills for leg in f.trade.cash_legs]
    result: dict[str, list[Numbers] | Numbers] = {}
    for name, samples in (("main", filled), ("cash_hedges", hedge)):
        path: list[Numbers] = []
        if not samples:
            continue
        entry = dates.get_indexer(pd.Index([day for day, _ in samples]))
        cusip = np.asarray([bond for _, bond in samples], dtype=str)
        for h in range(-before, 21):
            offsets = entry + h
            valid = (offsets >= 0) & (offsets < len(dates))
            keys = pd.MultiIndex.from_arrays([dates.take(offsets[valid]), cusip[valid]])
            values = cols["residual_bp"].reindex(keys)
            path.append(
                finite(
                    {
                        "session": h,
                        "observations": int(values.count()),
                        "mean_r_bp": float(values.mean()),
                    }
                )
            )
        result[f"{name}_residual_decay"] = path
    if filled:
        keys = pd.MultiIndex.from_tuples(filled)
        selected = cols.reindex(keys)
        eod = np.asarray(
            [market.cash_marks[name]["eod_px"].reindex([day]).iloc[0] for day, name in filled],
            dtype=float,
        )
        diff = (selected["buy_px"].to_numpy(dtype=float) - eod) / selected[
            "dv01_usd_per_100"
        ].to_numpy(dtype=float)
        taus = pd.Series({day: (fit.tau1, fit.tau2) for day, fit in surveys.fits.items()})
        changed = taus.ne(taus.shift()).iloc[1:]
        jumps = changed.reindex(pd.Index([day for day, _ in filled]), fill_value=False)
        result["entry_clock_and_tau"] = finite(
            {
                "mean_eod_minus_survey_residual_bp": float(diff.mean()),
                "mean_absolute_eod_minus_survey_residual_bp": float(np.abs(diff).mean()),
                "entry_tau_change_count": int(jumps.sum()),
                "entry_tau_change_share": float(jumps.mean()),
                "tau_change_sessions": int(changed.sum()),
                "entries": len(filled),
            }
        )
    return result


def daily_future_yield(market: Market) -> pd.DataFrame:
    """Return adjacent-survey-session changes in yield bp using dated futures contracts."""
    dates = pd.Index(market.sessions)
    changes = {}
    for root, marks in market.futures_marks.items():
        prev_day = marks.index.to_series().shift(1).reindex(dates)
        adjacent = prev_day.eq(dates.to_series().shift(1))
        dy = -100 * (marks["mark_px"] - marks["prev_px"]) / marks["dv01_bp"].shift()
        changes[root] = dy.reindex(dates).where(adjacent).to_numpy(dtype=float)
    return pd.DataFrame(changes, index=dates)


def basis_proxy(market: Market, survey: pd.DataFrame, future_yield: pd.DataFrame) -> pd.Series:
    """Daily mean eligible matched-bond funded return minus its long future in yield bp."""
    cash_fields = ["dirty_px", "dv01_usd_per_100", "coupons_left", "checked"]
    marked = pd.concat(
        [
            rows[cash_fields].rename_axis("date").assign(cusip=name).reset_index()
            for name, rows in market.cash_marks.items()
        ],
        ignore_index=True,
    )
    cols = ["date", "cusip", "coupon_pct", "root"]
    eligible = survey[cols].merge(
        marked.loc[marked["checked"]], on=["date", "cusip"], validate="one_to_one"
    )
    dates = pd.Index(market.sessions)
    next_day = pd.Series(dates[1:], index=dates[:-1])
    prior_fields = ["dirty_px", "dv01_usd_per_100", "coupons_left"]
    lag = (
        eligible[["date", "cusip", *prior_fields]]
        .assign(date=lambda rows: next_day.reindex(rows["date"]).to_numpy())
        .dropna(subset=["date"])
    )
    pairs = eligible.merge(
        lag, on=["date", "cusip"], suffixes=("", "_prior"), validate="one_to_one"
    )
    gc = market.financing.fractions["gc_fraction"].reindex(pairs["date"]).to_numpy(dtype=float)
    cash_px = (
        pairs["dirty_px"]
        - pairs["dirty_px_prior"]
        + (pairs["coupons_left_prior"] - pairs["coupons_left"]) * pairs["coupon_pct"] / 2
        - pairs["dirty_px_prior"] * gc
    )
    long = (
        future_yield.rename_axis(index="date")
        .reset_index()
        .melt(id_vars="date", var_name="root", value_name="future_yield_bp")
    )
    future = long.set_index(["date", "root"])["future_yield_bp"]
    dy = future.reindex(pd.MultiIndex.from_frame(pairs[["date", "root"]])).to_numpy(dtype=float)
    spread = cash_px / pairs["dv01_usd_per_100_prior"] + dy
    daily: pd.Series = spread.groupby(pairs["date"]).mean().reindex(dates)
    return daily


def level_slope(sim: Simulation, market: Market, future_yield: pd.DataFrame) -> Numbers:
    """Estimate causal PCA exposure and report both level and joint residual net P&L."""
    frame = future_yield.set_axis(ny_clock(market.sessions, 15, 30))
    factors = factor_returns(frame, rolling_pca(frame, window=120))
    joined = factors.assign(
        net_bp=sim.daily["net_bp"].to_numpy(dtype=float), entry_at=factors.index.to_series().shift()
    ).iloc[1:]
    exposure = rolling_exposure(joined, window=120, min_observations=60)
    result: Numbers = {
        "matched_days": int(exposure["net_ex_pc12_bp"].count()),
        "mean_beta_level": float(exposure["beta_pc1"].mean()),
        "mean_beta_slope": float(exposure["beta_pc2"].mean()),
    }
    for label, column in (("level", "net_ex_pc1_bp"), ("level_and_slope", "net_ex_pc12_bp")):
        series = exposure[column].dropna()
        result[f"net_ex_{label}_daily_bp"] = float(series.mean())
        result[f"net_ex_{label}_daily_t"] = se_floor(series).t
    return finite(result)


def _portfolio_paths(
    sim: Simulation,
    market: Market,
    carry: Carry,
) -> list[tuple[date, int, float]]:
    # Hold the same names and original DV01 weights in the pre/post-exit diagnostic.
    positions = {day: i for i, day in enumerate(market.sessions)}
    rows: list[tuple[date, int, float]] = []
    for fill in sim.fills:
        trade = fill.trade
        entry = positions[trade.entry.entry_day]
        exit_pos = positions[trade.exit]
        core = fill.daily["gross_bp"].cumsum()
        rows.extend(
            (trade.entry.entry_day, i - entry, float(bp)) for i, bp in enumerate(core, start=entry)
        )
        for start, stop in (
            (max(0, entry - 5), entry),
            (exit_pos, min(exit_pos + 5, len(positions) - 1)),
        ):
            if start == stop:
                continue
            before = stop == entry
            patch = replace(
                trade.entry, entry_day=market.sessions[start], due=market.sessions[stop]
            )
            try:
                fixed = prepare_trade(market, patch, shifted_from=trade)
                fees = trade_costs(market, fixed, trade_sessions(market, fixed))
                path = execute(market, fixed, fees, carry).daily["gross_bp"].cumsum()
            except UnpricedTradeError:
                continue
            if fixed.exit != patch.due:
                continue
            anchor = -float(path.iloc[-1]) if before else float(core.iloc[-1])
            rows.extend(
                (trade.entry.entry_day, i - entry, float(bp) + anchor)
                for i, bp in enumerate(path, start=start)
                if i not in (entry, exit_pos)
            )
    return rows


def impulse_paths(sim: Simulation, market: Market, carry: Carry) -> dict[str, list[Numbers]]:
    """Gross impulse paths with NW bands, from five sessions before entry to five past exit."""
    rows = pd.DataFrame(_portfolio_paths(sim, market, carry), columns=["entry", "session", "bp"])
    dates = pd.Index(market.sessions)
    groups = {market.sample: dates} | _regime_sessions(dates)
    output: dict[str, list[Numbers]] = {}
    for label, calendar in groups.items():
        selected = rows.loc[rows["entry"].isin(calendar)]
        result: list[Numbers] = []
        for session, block in selected.groupby("session"):
            n = len(block)
            mean = float(block["bp"].mean())
            by_date = (
                block.groupby("entry")["bp"].agg(["sum", "size"]).reindex(calendar, fill_value=0)
            )
            influence = by_date["sum"] - mean * by_date["size"]
            se = long_run_sd(influence.to_numpy(dtype=float), lag=10) * sqrt(len(calendar)) / n
            result.append(
                finite(
                    {
                        "session": int(cast("int", session)),
                        "trades": n,
                        "mean_gross_bp": mean,
                        "lower_95_bp": mean - 1.96 * se,
                        "upper_95_bp": mean + 1.96 * se,
                    }
                )
            )
        output[label] = result
    return output


def summarize(sim: Simulation, market: Market) -> Mapping[str, object]:
    """Return aggregate execution coverage, price impact on P&L, and group metrics."""
    return {
        "breakdowns": breakdowns(sim),
        "concentration": concentration(sim),
        "regimes": regime_table(sim),
        "execution": execution_summary(sim, market),
        "fallback_reasons": dict(Counter(f.trade.fallback for f in sim.fills if f.trade.fallback)),
        "unpriced": dict(sim.plan.skipped),
    }
