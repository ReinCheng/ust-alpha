"""Aggregate B18 paths, concentration and curve exposures."""

from collections.abc import Sequence
from dataclasses import replace
from datetime import date
from math import isfinite, sqrt
from typing import cast

import numpy as np
import pandas as pd

from ustalpha.cashrv.cards import NW_LAG, Simulation
from ustalpha.cashrv.pnl import DV01_USD, Market, UnpricedTradeError, execute
from ustalpha.cashrv.windows import ny_clock
from ustalpha.risk.exposure import rolling_exposure
from ustalpha.risk.pca import factor_returns, rolling_pca
from ustalpha.screen.verdict import long_run_sd, newey_west_t

type Numbers = dict[str, float | int]


def finite(values: Numbers) -> Numbers:
    """Remove undefined values from an aggregate record for JSON output."""
    return {k: v for k, v in values.items() if isfinite(v)}


def _trade_groups(trades: pd.DataFrame, key: pd.Series) -> dict[str, Numbers]:
    return {
        str(group): finite(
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
        for group, rows in trades.groupby(key)
    }


def breakdowns(sim: Simulation) -> dict[str, dict[str, Numbers]]:
    """Return aggregate trade stats by entry year, cash bucket, hedge bucket and side."""
    trades = sim.trades
    return {
        "entry_year": _trade_groups(trades, pd.to_datetime(trades["entry"]).dt.year),
        "cash_bucket": _trade_groups(trades, trades["cash_bucket"]),
        "hedge_root": _trade_groups(trades, trades["root"]),
        "cash_side": _trade_groups(trades, trades["side"].map({1: "long", -1: "short"})),
    }


def concentration(sim: Simulation) -> Numbers:
    """Daily and entry-cohort concentration, best-1% exclusion and leave-one-year-out."""
    daily, trades = sim.daily["net_bp"], sim.trades
    total = float(daily.sum())
    by_cohort = trades.groupby("entry")["net_bp"].sum()
    trimmed = trades["net_bp"].nsmallest(len(trades) - int(np.ceil(0.01 * len(trades))))
    year = pd.DatetimeIndex(daily.index).year
    values: Numbers = {
        "best_day_share": float(daily.max() / total) if total > 0 else np.nan,
        "best_entry_cohort_share": float(by_cohort.max() / total) if total > 0 else np.nan,
        "net_bp_per_trade_without_top_1pct": float(trimmed.mean()),
    }
    for omitted in year.unique():
        remaining = daily.loc[year != omitted]
        values[f"daily_net_t_without_{omitted}"] = newey_west_t(remaining, lag=NW_LAG)
        values[f"daily_net_bp_without_{omitted}"] = float(remaining.mean())
    return finite(values)


def residual_path(sim: Simulation, panel: pd.DataFrame, sessions: Sequence[date]) -> list[Numbers]:
    """Mean observed survey residual in bp and sample count at entry through +20."""
    calendar = pd.Index(list(sessions))
    residuals = panel.set_index(["date", "cusip"])["residual_bp"]
    entry = calendar.get_indexer(pd.Index([fill.order.entry for fill in sim.fills]))
    cusips = np.asarray([fill.order.cusip for fill in sim.fills], dtype=str)
    data = []
    for h in range(21):
        offsets = entry + h
        valid = offsets < len(calendar)
        keys = pd.MultiIndex.from_arrays([calendar.take(offsets[valid]), cusips[valid]])
        values = residuals.reindex(keys)
        data.append(
            finite(
                {
                    "session": h,
                    "observations": int(values.count()),
                    "mean_r_bp": float(values.mean()),
                }
            )
        )
    return data


def _path_rows(sim: Simulation, market: Market, hold: int) -> pd.DataFrame:
    positions = {day: i for i, day in enumerate(market.sessions)}
    rows: list[tuple[date, int, float]] = []
    for fill in sim.fills:
        order = fill.order
        entry = positions[order.entry]
        exit_pos = entry + hold
        first, last = max(0, entry - 5), min(len(market.sessions) - 1, exit_pos + 5)
        for lo, hi, anchor in (
            (first, entry, entry),
            (entry, exit_pos, entry),
            (exit_pos, last, exit_pos),
        ):
            if lo >= hi:
                continue
            if lo == entry:
                path = fill
            else:
                padded = replace(order, entry=market.sessions[lo], exit=market.sessions[hi])
                try:
                    path = execute(market, padded)
                except UnpricedTradeError:
                    continue
            gross = path.daily["gross_bp"].cumsum()
            offset = float(gross.loc[market.sessions[anchor]])
            if anchor == exit_pos:
                offset -= float(fill.daily["gross_bp"].sum())
            rows.extend(
                (order.entry, i - entry, float(value) - offset)
                for i, value in enumerate(gross, start=lo)
                if (lo == entry or i != anchor)
            )
    return pd.DataFrame(rows, columns=["entry", "session", "gross_bp"])


def impulse_path(sim: Simulation, market: Market, hold: int) -> dict[str, list[Numbers]]:
    """Gross cumulative yield-bp paths, with lag-10 cohort SE, pooled and by regime."""
    rows = _path_rows(sim, market, hold)
    regimes = {
        "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
        "2019-21": (date(2019, 1, 1), date(2021, 12, 31)),
    }
    samples = {
        "development": list(market.sessions),
        **{
            name: [day for day in market.sessions if lo <= day <= hi]
            for name, (lo, hi) in regimes.items()
        },
    }
    result: dict[str, list[Numbers]] = {}
    for name, calendar in samples.items():
        path = []
        selected = rows.loc[rows["entry"].isin(calendar)]
        for session, block in selected.groupby("session"):
            count = len(block)
            mean = float(block["gross_bp"].mean())
            daily = (
                block.groupby("entry")["gross_bp"]
                .agg(["sum", "size"])
                .reindex(calendar, fill_value=0)
            )
            score = (daily["sum"] - mean * daily["size"]).to_numpy(dtype=float)
            se = long_run_sd(score, NW_LAG) * sqrt(len(calendar)) / count
            path.append(
                finite(
                    {
                        "session": cast("int", session),
                        "trades": count,
                        "mean_gross_bp": mean,
                        "se_bp": se,
                    }
                )
            )
        result[name] = path
    return result


def curve_factors(market: Market) -> pd.DataFrame:
    """Causal level and slope changes in bp from the same 15:30 futures marks."""
    idx = pd.Index(market.sessions)
    returns = {}
    for root, marks in market.futures_marks.items():
        prior = pd.Series(marks.index, index=marks.index).shift(1).reindex(idx)
        common = prior.eq(pd.Series(idx, index=idx).shift(1))
        change = -100 * (marks["mark_px"] - marks["prev_px"]) / marks["dv01_bp"].shift(1)
        returns[root] = change.reindex(idx).where(common).to_numpy(dtype=float)
    frame = pd.DataFrame(returns, index=ny_clock(market.sessions, 15, 30))
    return factor_returns(frame, rolling_pca(frame, window=120))


def level_slope(sim: Simulation, factors: pd.DataFrame) -> Numbers:
    """Summarize trailing level and slope betas and level-residual daily P&L."""
    net = sim.daily["net_bp"].to_numpy(dtype=float)
    joined = factors.assign(net_bp=net, entry_at=factors.index.to_series().shift(1)).iloc[1:]
    exposures = rolling_exposure(joined, window=120, min_observations=60)
    resid = exposures["net_ex_pc1_bp"].dropna()
    return finite(
        {
            "n_days": len(resid),
            "mean_beta_level": float(exposures["beta_pc1"].mean()),
            "mean_beta_slope": float(exposures["beta_pc2"].mean()),
            "level_residual_daily_net_bp": float(resid.mean()),
            "level_residual_daily_nw_t": newey_west_t(resid, lag=NW_LAG),
        }
    )


def regime_table(sim: Simulation) -> dict[str, Numbers]:
    """Report the two process regimes intersecting development with daily net statistics."""
    days = pd.DatetimeIndex(sim.daily.index)
    return {
        label: finite(
            {
                "days": len(values),
                "mean_daily_net_bp": float(values.mean()),
                "net_total_bp": float(values.sum()),
                "net_daily_nw_t": newey_west_t(values, lag=NW_LAG),
            }
        )
        for label, mask in (("2016-18", days.year <= 2018), ("2019-21", days.year >= 2019))
        if len(values := sim.daily.loc[mask, "net_bp"])
    }
