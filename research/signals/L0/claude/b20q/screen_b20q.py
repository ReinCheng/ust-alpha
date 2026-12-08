"""L0 batch 20, cards E7 SECLEND-1 and E8 HUMP20-1, cash-lane development screen (Claude agent Q).

Pre-registration: ``research/signals/L0/batch_2026-12-08_b20_flows.md`` (shared cash rules and the
two cards) with the 18b rules it references. Development window 2018-01-02..2020-12-31 only; the
cash-lane readers refuse later dates. Costs are desk-v1 through ``ustalpha.eval.desk_cost``; the
parameters are never printed or written. The rulings below were written before any return was
computed and are saved to ``results.json`` before the first simulation.

Run from the repository root::

    USTALPHA_DATA_DIR=<data> uv run --locked python research/signals/L0/claude/b20q/screen_b20q.py
"""

import hashlib
import json
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from math import fsum, isclose, isfinite
from pathlib import Path
from typing import Any, Final, cast

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from numpy.typing import NDArray

from ustalpha.cashrv import cards, curve, diagnostics, financing, marks, pnl, windows
from ustalpha.config import DATA_DIR
from ustalpha.data import basis
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import quote_relative_duration

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DEV_END: Final = date(2020, 12, 31)
E7_ID: Final = "SECLEND-1/H1/surge5"
E8_ID: Final = "HUMP20-1/H1/z175"
E8_MIRROR_GC: Final = "HUMP20-1/D/mirror_short_gc"
E8_MIRROR_SOMA: Final = "HUMP20-1/D/mirror_short_soma"
DEMAND_MIN_USD: Final = 1e9
DEMAND_WINDOW: Final = 60
DEMAND_MIN_OBS: Final = 40
DEMAND_QUANTILE: Final = 0.9
E7_HOLD: Final = 5
SECTOR_YEARS: Final = (17.0, 22.0)
SECTOR_MIN_BONDS: Final = 3
Z_WINDOW: Final = 120
Z_MIN_OBS: Final = 80
Z_ENTRY: Final = 1.75
Z_EXIT: Final = 0.25
E8_HOLD: Final = 20
E8_ROOTS: Final = ("TN", "UB")
MIN_TRADES: Final = 100
STRESS_FUNDING_BP: Final = 10.0
type FloatArray = NDArray[np.float64]
type Row = dict[str, str | int | float]

RULINGS: Final = (
    "R1 Data and window. Only the cash-lane development window 2018-01-02..2020-12-31 is read: "
    "FedInvest prices and auction state through the cashrv readers, 11:30 and 15:00-15:30 "
    "futures marks, SOFR/EFFR, SOMA lending partitions 2018-2020, basis v1 partitions "
    "2018-2020 filtered to sessions on or before 2020-12-31, and EOM-1 ledger rows dated "
    "2018-01-02..2020-12-31. No pre-2018 warm-up: every lookback starts inside the window.",
    "R2 E7 universe. The 18b 13:00 eligibility (nominal fixed-coupon non-callable note or "
    "bond, 1.5-30 years, buy_px released by 13:00, 18b stale-quote filter) with the on-the-run, "
    "first off-the-run and when-issued exclusions removed, as the card says.",
    "R3 Lending demand. Demand of a CUSIP on session t = the sum of par_accepted_usd over the "
    "'Securities Lending' operations of operation date t whose available_at is at or before "
    "13:00 New York on t. Overnight extensions are not demand. Rows published after their own "
    "day's 13:00 never enter. A session with no lending row published by 13:00 has undefined "
    "demand for every CUSIP. Otherwise a CUSIP with a FedInvest price row that day and no "
    "lending row has demand 0; a CUSIP without a FedInvest row is undefined.",
    "R4 Surge. The CUSIP's 60-day 90th percentile is the linear-interpolation 0.9 quantile of "
    "its defined demand on the previous 60 survey sessions (day t excluded), needing 40 defined "
    "values. Signal when demand_t is strictly above it and demand_t >= USD 1 billion.",
    "R5 E7 orders. All signalled eligible CUSIPs are bought at day t's eod_px in CUSIP order; no "
    "daily cap (none registered). A CUSIP already held, including on its exit session, is "
    "skipped. Hold 5 survey sessions; an exit due on an early close moves to the next full "
    "session; no entries on early closes; a trade whose scheduled exit falls after 2020-12-31 "
    "is not entered. Entry and exit spike rules, settlement, financing and daily marking are "
    "the 18b rules as coded in ustalpha.cashrv.",
    "R6 Hedge DV01. Each 15:30 futures mark's DV01 is replaced by the basis v1 CTD futures DV01 "
    "of the dated contract held into the next session (the next contract on a roll session): "
    "the EOD snapshot of that session, else the same session's 11:30 snapshot, else the last "
    "earlier session of the same dated contract; converted to price bp per 100 par as "
    "USD DV01 / contract face x 10,000. The 11:30 marks used only by the 18b stale-quote "
    "filter keep the library DV01 (unchanged 18b universe). E7 uses the 18b two-future bracket "
    "(library code; the neighbour side is still chosen from the library CTD maturity map) with "
    "the CTD-based DV01 and duration; fallback to the bucket future as in 18b, logged.",
    "R7 Costs. desk-v1 per order through ustalpha.cashrv OrderCosts: cash bucket nearest "
    "remaining maturity (bonds under 1.5 years would use the 2-year bucket; none are eligible), "
    "hedge orders at their own size, two orders per interior futures roll. Round trips are "
    "recorded per card before any return. E8 basket bonds: each bond carries 3k/N DV01; each of "
    "its orders is charged max(cost of a 3k order, cost at its own size when that size is inside "
    "the fitted range) in its bucket, weighted 1/N (never extrapolated, never below the 3k rate).",
    "R8 Cost stress (shared gate 5). Every order and roll cost doubled on all dates and long "
    "cash funded at SOFR + 10 bp (shorts unchanged); passes when the stressed daily mean is > 0.",
    "R9 Gates. (1) daily net mean > 0 and t >= 2.0 with SE = max(iid, NW lag 10, NW lag 21) over "
    "every development survey session including flat days; (2) net (sum of daily net) positive "
    "in at least two of 2018, 2019, 2020 and positive without March-April 2020; (3) mean gross "
    "per trade >= 3x the mean realised round trip (orders plus rolls); (4) the same trades "
    "shifted one survey session (entry and exit, same instruments and DV01 shares; a shifted "
    "trade that cannot fill counts zero) keep a positive mean gross per original trade, and the "
    "mean session-one gross is at most 50% of the mean full-hold gross (undefined, so failed, "
    "when the full-hold gross is not positive); (5) R8. Under 100 trades: 'underpowered', cannot "
    "pass L0 on t alone.",
    "R10 Book track. Flag when gate 1 fails only on t, t >= 1.0, gates 2-5 pass and "
    "|corr(daily net, EOM-1 H1 daily net)| < 0.3 on common sessions (EOM-1 = ledger sleeve "
    "EOM-1, rows on survey sessions; missing EOM-1 rows on a survey session count as 0).",
    "R11 E8 sector residual. 18b NSS dirty-price fit (ustalpha.cashrv.curve.fit_surveys on the "
    "18b universe: on-the-run, first off-the-run, when-issued and stale rows out). Sector "
    "residual on t = equal-weight mean residual_bp of fitted bonds with 17 <= remaining years "
    "<= 22 (positive = cheap); undefined with fewer than 3 bonds.",
    "R12 E8 z-score. z_t = (x_t - mean of x over the previous 120 survey sessions) / their "
    "sample sd, needing 80 defined values; day t excluded.",
    "R13 E8 entry. On a full session with no open E8 trade, z_t >= 1.75 buys an equal-DV01 basket "
    "of that day's sector bonds at day t's eod_px, USD 3k DV01 in total. A bond whose entry eod "
    "fails the 18b spike check is dropped and the rest reweighted; fewer than 3 left, no trade.",
    "R14 E8 exit. The first later session s with z_s <= 0.25 (known at 13:00 on s, exit at s's "
    "eod) or the 20th survey session after entry, whichever comes first, moved to the next full "
    "session; the 18b joint exit-mark rule across all basket bonds and both futures. Undefined "
    "z never exits early. A trade whose 20-session deadline falls after 2020-12-31 is not "
    "entered. One E8 trade at a time; no re-entry on the exit session.",
    "R15 E8 hedge. Short TN and UB with DV01 shares that match the basket's total DV01 and its "
    "DV01-weighted modified duration (eod durations) against the two futures' CTD-based "
    "quote-relative durations; fixed at entry. If the basket duration is outside the TN-UB "
    "range or a hedge order is outside desk-v1's fitted range, no trade (logged).",
    "R16 E8 mirror short (diagnostic only). z_t <= -1.75 sells the basket at general collateral "
    "(upper bound) and buys TN/UB; exit z_s >= -0.25 or 20 sessions. Reported again with the "
    "SOMA lending fee above 5 bp (published by 13:00) charged on the short bonds.",
    "R17 Units. P&L in yield bp per unit of the card's USD 3k main DV01; USD per day = daily bp "
    "x 3,000. Trade summaries by entry date, daily and regime numbers by P&L date.",
)


# ------------------------------------------------------------------------------- pure signals


def lending_demand(
    details: pd.DataFrame,
    sessions: Sequence[date],
    outstanding: pd.DataFrame,
    *,
    cutoff: tuple[int, int] = (13, 0),
) -> pd.DataFrame:
    """Return par lent (USD) per survey session and CUSIP as known at 13:00 New York that day.

    Args:
        details: SOMA lending rows with ``operation_date`` (UTC midnight), ``operation_type``,
            ``cusip``, ``par_accepted_usd`` and UTC ``available_at``.
        sessions: ascending survey dates.
        outstanding: ``date`` and ``cusip`` of FedInvest price rows (CUSIPs that exist that day).
        cutoff: New York wall clock of the decision.

    Returns:
        Wide frame (sessions x CUSIPs) of USD par; NaN where demand is undefined (R3). The value
        on day t uses only rows of operation date t published by the cutoff on t.
    """
    days = pd.DatetimeIndex(details["operation_date"]).tz_localize(None).date
    available = pd.DatetimeIndex(details["available_at"])
    if available.tz is None:
        msg = "SOMA availability must be timezone-aware"
        raise ValueError(msg)
    published = (available <= windows.ny_clock(days, *cutoff)) & details["operation_type"].eq(
        "Securities Lending"
    ).to_numpy(dtype=bool)
    rows = details.loc[published, ["cusip", "par_accepted_usd"]].assign(date=days[published])
    calendar = pd.Index(list(sessions), name="date")
    lent = rows.pivot_table(
        index="date", columns="cusip", values="par_accepted_usd", aggfunc="sum"
    ).reindex(calendar)
    exists = (
        outstanding.assign(flag=1.0)
        .pivot_table(index="date", columns="cusip", values="flag", aggfunc="max")
        .reindex(calendar)
    )
    names = exists.columns.union(lent.columns)
    lent, exists = lent.reindex(columns=names), exists.reindex(columns=names)
    operated = pd.Series(calendar.isin(rows["date"].unique()), index=calendar)
    demand = lent.fillna(0.0).where(exists.eq(1.0))
    return demand.where(operated, axis=0)


def surge_signal(demand: pd.DataFrame) -> pd.DataFrame:
    """Flag demand strictly above the CUSIP's prior-60-session 90th percentile and >= USD 1bn.

    The quantile uses sessions t-60..t-1 only (``shift(1)``) with at least 40 defined values.
    """
    history = demand.shift(1).rolling(DEMAND_WINDOW, min_periods=DEMAND_MIN_OBS)
    p90 = history.quantile(DEMAND_QUANTILE, interpolation="linear")
    return demand.gt(p90) & demand.ge(DEMAND_MIN_USD)


def sector_residual(panel: pd.DataFrame, sessions: Sequence[date]) -> pd.Series:
    """Equal-weight mean NSS residual (yield bp, positive = cheap) of 17-22 year bonds per date."""
    lo, hi = SECTOR_YEARS
    inside = panel.loc[
        panel["maturity_years"].between(lo, hi) & np.isfinite(panel["residual_bp"]),
        ["date", "residual_bp"],
    ]
    grouped = inside.groupby("date")["residual_bp"].agg(["mean", "size"])
    mean = grouped["mean"].where(grouped["size"].ge(SECTOR_MIN_BONDS))
    return mean.reindex(pd.Index(list(sessions), name="date")).rename("sector_bp")


def rolling_z(values: pd.Series, window: int = Z_WINDOW, min_obs: int = Z_MIN_OBS) -> pd.Series:
    """Z-score of each value against the previous ``window`` values (current value excluded)."""
    history = values.shift(1).rolling(window, min_periods=min_obs)
    sd = history.std(ddof=1)
    return ((values - history.mean()) / sd.where(sd.gt(0))).rename("z")


def futures_dv01_bp(usd: float | FloatArray, root: str) -> float | FloatArray:
    """Convert one contract's USD DV01 to price bp per 100 par per yield bp."""
    return usd / basis.CONTRACT_FACE_USD[root] * 10_000


def held_ctd_dv01(frame: pd.DataFrame, table: pd.DataFrame, root: str) -> tuple[pd.Series, Row]:
    """Return CTD-based DV01 (price bp) of the contract held into the next session, per mark.

    Args:
        frame: one root's 15:30 marks indexed by session date with ``symbol``, ``roll_out`` and
            ``next_symbol``.
        table: basis rows with ``root``, ``session_date`` (date), ``symbol``, ``snapshot`` and
            ``futures_dv01_usd`` (unique per key).
        root: CME root.

    Returns:
        DV01 per session (R6) and counts of the source used.
    """
    held = frame["next_symbol"].where(frame["roll_out"], frame["symbol"]).astype(str)
    mine = table.loc[table["root"].eq(root)]
    lookup = {
        snap: mine.loc[mine["snapshot"].eq(snap)].set_index(["session_date", "symbol"])[
            "futures_dv01_usd"
        ]
        for snap in ("eod", "survey")
    }
    keys = pd.MultiIndex.from_arrays([list(frame.index), held.to_list()])
    eod = lookup["eod"].reindex(keys).to_numpy(dtype=float)
    survey = lookup["survey"].reindex(keys).to_numpy(dtype=float)
    value = np.where(np.isfinite(eod), eod, survey)
    carried = (
        pd.Series(value, index=frame.index).groupby(held.to_numpy()).ffill().to_numpy(dtype=float)
    )
    counts: Row = {
        "eod": int(np.isfinite(eod).sum()),
        "survey_fallback": int((~np.isfinite(eod) & np.isfinite(survey)).sum()),
        "carried": int((~np.isfinite(value) & np.isfinite(carried)).sum()),
        "missing": int((~np.isfinite(carried)).sum()),
    }
    return pd.Series(futures_dv01_bp(carried, root), index=frame.index, name="dv01_bp"), counts


def future_duration(mark: pd.Series) -> float:
    """Quote-relative duration of the contract held into the next session (as cashrv.pnl)."""
    px = mark["next_px"] if mark["roll_out"] else mark["mark_px"]
    return float(quote_relative_duration(px, mark["dv01_bp"]))


def hedge_shares(target: float, durations: Mapping[str, float]) -> tuple[pnl.Leg, ...] | None:
    """DV01 shares of two futures matching total DV01 and DV01-weighted duration (R15)."""
    (low, d_low), (high, d_high) = sorted(durations.items(), key=lambda kv: kv[1])
    weights = pnl.bracket_weights(target, d_low, d_high)
    if weights is None:
        return None
    return (pnl.Leg(name=low, share=weights[0]), pnl.Leg(name=high, share=weights[1]))


# ------------------------------------------------------------------------------ inputs


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Development inputs shared by both cards."""

    market: pnl.Market
    survey18b: pd.DataFrame
    universe_e7: pd.DataFrame
    fits: curve.SurveyFits
    lending: pd.DataFrame
    otr_keys: pd.MultiIndex
    last_read: dict[str, str]
    dv01_sources: dict[str, Row]


def _read_basis_dv01() -> pd.DataFrame:
    cols = ["root", "session_date", "symbol", "snapshot", "futures_dv01_usd"]
    frames = [
        pd.read_parquet(
            basis.BASIS_PATH / f"year={year}" / "part.parquet",
            columns=cols,
            filters=[("session_date", "<=", pd.Timestamp(DEV_END))],
        )
        for year in (2018, 2019, 2020)
    ]
    table = pd.concat(frames, ignore_index=True).drop_duplicates(
        ["root", "session_date", "symbol", "snapshot"]
    )
    if table["session_date"].max() > pd.Timestamp(DEV_END):
        msg = "a basis row after the development window was read"
        raise AssertionError(msg)
    return table.assign(session_date=pd.DatetimeIndex(table["session_date"]).date)


def load_inputs() -> Inputs:
    """Read every development input and build the market (no returns are computed here)."""
    prices = windows.read_cash_prices(sample=SAMPLE)
    auctions = windows.read_auction_state(sample=SAMPLE)
    holidays = windows.development_holidays()
    sessions = curve.survey_calendar(prices, sample=SAMPLE)
    morning = marks.read_futures_marks(sample=SAMPLE, morning=True)
    moves = marks.morning_moves(morning, sessions)
    survey18b = curve.survey_universe(prices, auctions, moves, holidays, sample=SAMPLE)
    every = curve.survey_universe(prices, auctions.iloc[0:0], moves, holidays, sample=SAMPLE)
    otr_keys = curve.excluded_issues(auctions, sessions)
    futures = marks.read_futures_marks(sample=SAMPLE)
    table = _read_basis_dv01()
    sources: dict[str, Row] = {}
    replaced: dict[str, pd.DataFrame] = {}
    for root, frame in futures.items():
        dv01, counts = held_ctd_dv01(frame, table, root)
        replaced[root] = frame.assign(dv01_bp=dv01)
        sources[root] = counts
    rates = financing.read_rates(sample=SAMPLE)
    market = pnl.prepare_market(
        prices,
        replaced,
        rates,
        pnl.OrderCosts(models=desk_cost.load()),
        holidays,
        early=windows.EARLY_CLOSES,
        sample=SAMPLE,
    )
    lending = financing.read_seclending(sample=SAMPLE, scratch=OUT)
    fits = curve.fit_surveys(survey18b, sessions, sample=SAMPLE)
    last = {
        "fedinvest_prices": str(pd.DatetimeIndex(prices["date"]).max().date()),
        "auctions_auction_date": str(pd.DatetimeIndex(auctions["auction_date"]).max().date()),
        "futures_15_30_marks": str(max(max(f.index) for f in futures.values())),
        "futures_11_30_marks": str(max(max(f.index) for f in morning.values())),
        "basis_v1": str(max(table["session_date"])),
        "sofr_effr_rates": str(pd.DatetimeIndex(rates["date"]).max().date()),
        "soma_lending": str(pd.DatetimeIndex(lending["operation_date"]).max().date()),
    }
    return Inputs(
        market=market,
        survey18b=survey18b,
        universe_e7=every.loc[~every["stale"]].reset_index(drop=True),
        fits=fits,
        lending=lending,
        otr_keys=otr_keys,
        last_read=last,
        dv01_sources=sources,
    )


def eom1_daily(sessions: Sequence[date]) -> tuple[pd.Series, str]:
    """EOM-1 H1 daily net bp from the book ledger, rows dated inside development only (R10)."""
    frame = pd.read_parquet(
        DATA_DIR / "book" / "v1" / "admission_streams.parquet",
        columns=["session_date", "net_bp", "sleeve"],
        filters=[
            ("sleeve", "==", "EOM-1"),
            ("session_date", ">=", date(2018, 1, 2)),
            ("session_date", "<=", DEV_END),
        ],
    )
    days = pd.DatetimeIndex(pd.to_datetime(frame["session_date"])).date
    if max(days) > DEV_END:
        msg = "an EOM-1 row after 2020 was read"
        raise AssertionError(msg)
    series = pd.Series(frame["net_bp"].to_numpy(dtype=float), index=days).groupby(level=0).sum()
    return series.reindex(list(sessions), fill_value=0.0), str(max(days))


# ------------------------------------------------------------------------------ E7 engine


def _due(market: pnl.Market, position: int, hold: int) -> date | None:
    if position + hold >= len(market.sessions):
        return None
    scheduled = market.sessions[position + hold]
    later = [day for day in market.full_sessions if day >= scheduled]
    return later[0] if later else None


def seclend_signals(inputs: Inputs) -> pd.DataFrame:
    """Return the 13:00 E7 signal rows (date, CUSIP, hedge root) on the E7 universe."""
    market = inputs.market
    outstanding = pd.DataFrame(
        [(day, name) for name, rows in market.cash_marks.items() for day in rows.index],
        columns=["date", "cusip"],
    )
    demand = lending_demand(inputs.lending, market.sessions, outstanding)
    flags = surge_signal(demand)
    melted = (
        flags.rename_axis(index="date", columns="cusip")
        .reset_index()
        .melt(id_vars="date", var_name="cusip", value_name="hit")
    )
    level = (
        demand.rename_axis(index="date", columns="cusip")
        .reset_index()
        .melt(id_vars="date", var_name="cusip", value_name="demand_usd")
    )
    hits = melted.loc[melted["hit"].eq(True), ["date", "cusip"]].merge(
        level, on=["date", "cusip"], validate="one_to_one"
    )
    roots = inputs.universe_e7[["date", "cusip", "root", "maturity_years"]]
    return hits.merge(roots, on=["date", "cusip"], how="inner", validate="one_to_one")


def seclend_plan(market: pnl.Market, signals: pd.DataFrame) -> cards.Plan:
    """Price the E7 order stream in survey-date order with one open trade per CUSIP (R5)."""
    by_day = {
        cast("date", day): rows.sort_values("cusip")
        for day, rows in signals.groupby("date", sort=True)
    }
    full = frozenset(market.full_sessions)
    live: list[pnl.Trade] = []
    orders: list[cards.PricedTrade] = []
    skipped: Counter[str] = Counter()
    for position, day in enumerate(market.sessions):
        live = [trade for trade in live if trade.exit >= day]
        rows = by_day.get(day)
        if rows is None:
            continue
        if day not in full:
            skipped["early close: no entry"] += len(rows)
            continue
        held = {trade.entry.cusip for trade in live}
        fresh = rows.loc[~rows["cusip"].isin(held)]
        skipped["already held"] += len(rows) - len(fresh)
        due = _due(market, position, E7_HOLD)
        if due is None:
            skipped["no in-window scheduled exit"] += len(fresh)
            continue
        entries = [
            pnl.Entry(
                cusip=str(row.cusip),
                entry_day=day,
                due=due,
                root=str(row.root),
                style="future_bracket",
            )
            for row in fresh.itertuples(index=False)
        ]
        plan = cards.plan_entries(market, entries)
        orders.extend(plan.orders)
        live.extend(order.trade for order in plan.orders)
        skipped.update(plan.skipped)
    return cards.Plan(orders=tuple(orders), skipped=dict(skipped))


# ------------------------------------------------------------------------------ E8 engine


@dataclass(frozen=True, slots=True, kw_only=True)
class Basket:
    """A sector basket trade: equal-DV01 bonds and a fixed two-future hedge."""

    entry_day: date
    due: date
    exit: date
    side: int
    bonds: tuple[str, ...]
    futures: tuple[pnl.Leg, ...]
    forced: bool = False


def hump_plan(
    market: pnl.Market, panel: pd.DataFrame, z: pd.Series, side: int
) -> tuple[tuple[Basket, ...], dict[str, int]]:
    """Select E8 baskets (R13-R15) in date order, one trade at a time; side +1 cheap, -1 rich."""
    sessions = market.sessions
    full = frozenset(market.full_sessions)
    by_day = dict(iter(panel.groupby("date", sort=False)))
    zs = z.reindex(list(sessions)).to_numpy(dtype=float)
    lo, hi = SECTOR_YEARS
    baskets: list[Basket] = []
    skipped: Counter[str] = Counter()
    open_exit: date | None = None
    for position, day in enumerate(sessions):
        if open_exit is not None and day <= open_exit:
            continue
        if day not in full or not isfinite(zs[position]) or side * zs[position] < Z_ENTRY:
            continue
        if position + E8_HOLD >= len(sessions):
            skipped["deadline after window end"] += 1
            continue
        path = zs[position + 1 : position + E8_HOLD + 1]
        early = np.flatnonzero(np.isfinite(path) & (side * path <= Z_EXIT))
        scheduled = sessions[position + 1 + int(early[0]) if len(early) else position + E8_HOLD]
        later = [d for d in market.full_sessions if d >= scheduled]
        if not later:
            skipped["no full exit session"] += 1
            continue
        rows = by_day[day]
        sector = rows.loc[rows["maturity_years"].between(lo, hi), "cusip"].astype(str)
        bonds = tuple(
            name
            for name in sorted(sector)
            if name in market.cash_marks
            and day in market.cash_marks[name].index
            and bool(market.cash_marks[name].loc[day, "checked"])
        )
        skipped["bond dropped at entry spike check"] += len(sector) - len(bonds)
        if len(bonds) < SECTOR_MIN_BONDS:
            skipped["fewer than 3 priced bonds"] += 1
            continue
        try:
            durations = {
                root: future_duration(market.futures_marks[root].loc[day]) for root in E8_ROOTS
            }
        except KeyError:
            skipped["missing futures entry mark"] += 1
            continue
        target = float(np.mean([market.cash_marks[b].loc[day, "mod_duration"] for b in bonds]))
        legs = hedge_shares(target, durations)
        if legs is None:
            skipped["duration outside TN-UB"] += 1
            continue
        try:
            for leg in legs:
                market.costs.per_order_bp(leg.name, leg.share)
        except pnl.SizeOutsideFitError:
            skipped["hedge order outside fitted range"] += 1
            continue
        exit_day, forced = pnl._exit_marks(market, later[0], bonds, E8_ROOTS)
        baskets.append(
            Basket(
                entry_day=day,
                due=later[0],
                exit=exit_day,
                side=side,
                bonds=bonds,
                futures=legs,
                forced=forced,
            )
        )
        open_exit = exit_day
    return tuple(baskets), dict(skipped)


def _cash_order_bp(market: pnl.Market, name: str, day: date, n: int) -> float:
    bucket = int(market.cash_marks[name].loc[day, "cash_bucket"])
    model = f"UST{bucket}YR"
    full = market.costs.per_order_bp(model, 1.0)
    try:
        small = market.costs.per_order_bp(model, 1.0 / n)
    except pnl.SizeOutsideFitError:
        small = full
    return max(full, small)


def basket_charges(market: pnl.Market, basket: Basket, days: pd.Index) -> pnl.Charges:
    """Order and roll costs (bp of the 3k main DV01) for a basket, before any return (R7)."""
    order, roll = np.zeros(len(days)), np.zeros(len(days))
    n = len(basket.bonds)
    for name in basket.bonds:
        for i in (0, -1):
            order[i] += _cash_order_bp(market, name, days[i], n) / n
    for leg in basket.futures:
        during = market.futures_marks[leg.name].loc[days[0] : days[-1]]
        cost = leg.share * market.costs.per_order_bp(leg.name, leg.share)
        order[[0, -1]] += cost
        inner = during.iloc[1:-1]
        switches = inner.index[inner["roll_out"].to_numpy(dtype=bool)]
        np.add.at(roll, days.searchsorted(switches), 2 * cost)
    return pnl.Charges(order=order, roll=roll, stressed=2 * (order + roll))


def basket_daily(
    market: pnl.Market, basket: Basket, charges: pnl.Charges, carry: pnl.Carry
) -> pd.DataFrame:
    """Daily marked P&L of one basket in bp per unit of its 3k DV01 (18b accounting per bond)."""
    days = market.settlement.loc[basket.entry_day : basket.exit].index
    zero = np.zeros(len(days))
    blank = pnl.Charges(order=zero, roll=zero, stressed=zero)
    n = len(basket.bonds)
    cash, soma = np.zeros(len(days)), np.zeros(len(days))
    for name in basket.bonds:
        entry = pnl.Entry(
            cusip=name,
            entry_day=basket.entry_day,
            due=basket.due,
            root="ZB",
            style="unhedged",
            side=basket.side,
        )
        fill = pnl.execute(market, pnl.Trade(entry=entry, exit=basket.exit), blank, carry)
        cash += fill.daily["cash_bp"].to_numpy(dtype=float) / n
        soma += fill.daily["soma_bp"].to_numpy(dtype=float) / n
    hedge = np.zeros(len(days))
    for leg in basket.futures:
        hedge -= basket.side * leg.share * pnl.futures_path(market.futures_marks[leg.name], days)
    gross = cash + hedge
    cost = charges.order + charges.roll
    return pd.DataFrame(
        {
            "cash_bp": cash,
            "hedge_bp": hedge,
            "gross_bp": gross,
            "order_bp": charges.order,
            "roll_bp": charges.roll,
            "cost_bp": cost,
            "net_bp": gross - cost,
            "stress_net_bp": gross - charges.stressed,
            "soma_bp": soma,
            "net_usd": (gross - cost) * pnl.DV01_USD,
        },
        index=days,
    )


def shift_basket(market: pnl.Market, basket: Basket) -> Basket | None:
    """The same basket entered and exited one survey session later, or None if it cannot fill."""
    pos = {day: i for i, day in enumerate(market.sessions)}
    i, j = pos[basket.entry_day] + 1, pos[basket.exit] + 1
    if j >= len(market.sessions):
        return None
    day = market.sessions[i]
    if day not in market.full_sessions:
        return None
    for name in basket.bonds:
        rows = market.cash_marks[name]
        if day not in rows.index or not bool(rows.loc[day, "checked"]):
            return None
    for leg in basket.futures:
        if day not in market.futures_marks[leg.name].index:
            return None
    try:
        exit_day, forced = pnl._exit_marks(
            market, market.sessions[j], basket.bonds, [leg.name for leg in basket.futures]
        )
    except pnl.UnresolvedExitError:
        return None
    return replace(basket, entry_day=day, due=market.sessions[j], exit=exit_day, forced=forced)


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Per-trade and daily P&L of a card on the development survey calendar."""

    daily: pd.DataFrame
    trades: pd.DataFrame
    session_one_bp: FloatArray


def book_from_frames(
    sessions: Sequence[date], frames: Sequence[pd.DataFrame], entries: Sequence[date]
) -> Book:
    """Aggregate per-trade daily frames into a daily ledger and check conservation."""
    cols = ["cash_bp", "hedge_bp", "gross_bp", "order_bp", "roll_bp", "cost_bp", "net_bp"]
    cols += ["stress_net_bp", "soma_bp", "net_usd"]
    if frames:
        daily = (
            pd.concat(frames).groupby(level=0).sum().reindex(list(sessions), fill_value=0.0)[cols]
        )
    else:
        daily = pd.DataFrame(0.0, index=pd.Index(list(sessions)), columns=cols)
    trades = pd.DataFrame(
        [
            {**frame[cols].sum().to_dict(), "entry": day}
            for frame, day in zip(frames, entries, strict=True)
        ],
        columns=[*cols, "entry"],
    )
    for col in ("gross_bp", "cost_bp", "net_bp"):
        if not isclose(fsum(daily[col]), fsum(trades[col]), rel_tol=0, abs_tol=1e-9):
            msg = f"daily and trade P&L do not conserve in {col}"
            raise AssertionError(msg)
    first = np.asarray(
        [float(frame["gross_bp"].iloc[1]) if len(frame) > 1 else 0.0 for frame in frames]
    )
    return Book(daily=daily, trades=trades, session_one_bp=first)


def run_baskets(
    market: pnl.Market, baskets: Sequence[Basket], carry: pnl.Carry
) -> tuple[Book, list[pnl.Charges]]:
    """Mark every basket and aggregate (costs computed by ``basket_charges``)."""
    charges = [
        basket_charges(market, b, market.settlement.loc[b.entry_day : b.exit].index)
        for b in baskets
    ]
    frames = [basket_daily(market, b, c, carry) for b, c in zip(baskets, charges, strict=True)]
    return book_from_frames(market.sessions, frames, [b.entry_day for b in baskets]), charges


def book_from_sim(sim: cards.Simulation) -> Book:
    """Wrap a cashrv simulation as a Book."""
    first = np.asarray(
        [float(f.daily["gross_bp"].iloc[1]) if len(f.daily) > 1 else 0.0 for f in sim.fills]
    )
    return Book(daily=sim.daily, trades=sim.trades, session_one_bp=first)


def as_simulation(book: Book) -> cards.Simulation:
    """Wrap a Book for the cashrv diagnostics that read only daily and trade frames."""
    return cards.Simulation(
        plan=cards.Plan(orders=(), skipped={}), fills=(), daily=book.daily, trades=book.trades
    )


# ------------------------------------------------------------------------------ scoring


def score(
    book: Book, delayed_gross_total: float, stress_daily: pd.Series, *, hold: int
) -> tuple[dict[str, float | int], dict[str, bool]]:
    """Apply the five shared gates (R9) and return metrics and pass flags."""
    daily, trades = book.daily, book.trades
    n = len(trades)
    info = cards.se_floor(daily["net_bp"])
    idx = pd.DatetimeIndex(daily.index)
    spring = (idx >= pd.Timestamp(pnl.SPRING_2020[0])) & (idx <= pd.Timestamp(pnl.SPRING_2020[1]))
    net = daily["net_bp"].to_numpy(dtype=float)
    years = {year: float(net[idx.year == year].sum()) for year in (2018, 2019, 2020)}
    ex_spring = float(net[~spring].sum())
    gross = float(trades["gross_bp"].mean()) if n else np.nan
    cost = float(trades["cost_bp"].mean()) if n else np.nan
    delay = delayed_gross_total / n if n else np.nan
    first = float(book.session_one_bp.mean()) if n else np.nan
    share = first / gross if n and gross > 0 else np.nan
    stressed = float(stress_daily.mean())
    gates = {
        "g1_net_and_t": bool(info.mean_bp > 0 and info.t >= 2.0),
        "g2_regime": bool(sum(v > 0 for v in years.values()) >= 2 and ex_spring > 0),
        "g3_gross_3x_cost": bool(n > 0 and gross >= 3 * cost),
        "g4_delay_and_session_one": bool(
            delay > 0 and (hold <= 1 or (isfinite(share) and share <= 0.5))
        ),
        "g5_cost_stress": bool(stressed > 0),
    }
    metrics: dict[str, float | int] = {
        "trades": n,
        "sessions": len(daily),
        "active_sessions": int(daily["net_bp"].ne(0).sum()),
        "gross_bp_per_trade": gross,
        "round_trip_bp_per_trade": cost,
        "net_bp_per_trade": float(trades["net_bp"].mean()) if n else np.nan,
        "gross_over_round_trip": gross / cost if n and cost > 0 else np.nan,
        "net_daily_bp": info.mean_bp,
        "net_daily_usd_3k": info.mean_bp * pnl.DV01_USD,
        "net_iid_se_bp": info.iid_se_bp,
        "net_nw10_se_bp": info.nw10_se_bp,
        "net_nw21_se_bp": info.nw21_se_bp,
        "net_floor_se_bp": info.se_bp,
        "net_daily_t": info.t,
        "gross_daily_bp": float(daily["gross_bp"].mean()),
        "gross_daily_t": cards.se_floor(daily["gross_bp"]).t,
        "net_2018_bp": years[2018],
        "net_2019_bp": years[2019],
        "net_2020_bp": years[2020],
        "net_ex_march_april_2020_bp": ex_spring,
        "net_march_april_2020_bp": float(net[spring].sum()),
        "shifted_gross_bp_per_trade": delay,
        "session_1_gross_bp_per_trade": first,
        "session_1_gross_share": share,
        "stress_net_daily_bp": stressed,
        "hit_rate": float(trades["net_bp"].gt(0).mean()) if n else np.nan,
    }
    return metrics, gates


def verdict(
    metrics: Mapping[str, float | int], gates: Mapping[str, bool], corr_eom: float
) -> dict[str, Any]:
    """L0 verdict, underpowered mark and book-track flag (R9, R10)."""
    n = int(metrics["trades"])
    underpowered = n < MIN_TRADES
    others = all(v for k, v in gates.items() if k != "g1_net_and_t")
    t = float(metrics["net_daily_t"])
    passed = all(gates.values()) and not underpowered
    fails_only_t = others and not gates["g1_net_and_t"] and float(metrics["net_daily_bp"]) > 0
    book = bool(
        fails_only_t and isfinite(t) and t >= 1.0 and isfinite(corr_eom) and abs(corr_eom) < 0.3
    )
    label = "development pass pending review" if passed else "rejected at L0"
    if all(gates.values()) and underpowered:
        label = "all gates passed but underpowered: cannot pass L0 on t alone"
    return {
        "verdict": label,
        "underpowered": underpowered,
        "book_track_flag": book,
        "failed_gates": [k for k, v in gates.items() if not v],
        "corr_eom1_daily_net": corr_eom,
    }


def correlation(a: pd.Series, b: pd.Series) -> tuple[float, float, int]:
    """Full-sample and joint-active-day correlation of two daily series on common dates."""
    common = a.index.intersection(b.index)
    x, y = a.loc[common].astype(float), b.loc[common].astype(float)
    full = float(x.corr(y)) if x.std() > 0 and y.std() > 0 else np.nan
    joint = x.ne(0) & y.ne(0)
    both = (
        float(x[joint].corr(y[joint]))
        if joint.sum() > 2 and x[joint].std() > 0 and y[joint].std() > 0
        else np.nan
    )
    return full, both, int(joint.sum())


# ------------------------------------------------------------------------------ output


def finite(value: Any) -> Any:
    """Recursively replace non-finite floats with None for strict JSON."""
    if isinstance(value, dict):
        return {str(k): finite(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [finite(v) for v in value]
    if isinstance(value, (bool, np.bool_)):
        return bool(value)
    if isinstance(value, (int, np.integer)):
        return int(value)
    if isinstance(value, (float, np.floating)):
        return float(value) if isfinite(float(value)) else None
    return value


@dataclass(slots=True, kw_only=True)
class Output:
    """Results document and trial rows."""

    code: str
    results: dict[str, Any]
    trials: list[Row]

    def record(
        self, candidate: str, metric: str, value: float, n_obs: int, *, unit: str, note: str = ""
    ) -> None:
        """Append one finite trial row."""
        if isinstance(value, (bool, np.bool_)):
            value = int(value)
        if not isfinite(float(value)):
            return
        self.trials.append(
            {
                "candidate_id": candidate,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": float(value),
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok",
                "note": note,
            }
        )

    def save(self) -> None:
        """Write results.json and trials.jsonl."""
        head = {"run_id": RUN_ID, "cost_id": COST_ID, "sample": SAMPLE, "code": self.code}
        (OUT / "results.json").write_text(
            json.dumps(finite(head | self.results), indent=2, allow_nan=False) + "\n"
        )
        (OUT / "trials.jsonl").write_text(
            "".join(json.dumps(row, allow_nan=False) + "\n" for row in self.trials)
        )


def _unit(name: str) -> str:
    if name.endswith(("_usd_3k", "_usd")):
        return "usd"
    if "_bp" in name:
        return "bp"
    if name in {"trades", "sessions", "active_sessions"}:
        return "count"
    return "ratio"


def record_card(out: Output, candidate: str, metrics: Mapping[str, float | int]) -> None:
    """Write a card's metrics as trial rows (daily metrics count sessions, others trades)."""
    n, days = int(metrics["trades"]), int(metrics["sessions"])
    for name, value in metrics.items():
        out.record(candidate, name, float(value), days if "daily" in name else n, unit=_unit(name))


def round_trip_table(costs: Sequence[tuple[str, float, float]]) -> dict[str, Row]:
    """Mean order and roll cost per trade grouped by a label, bp of the 3k main DV01."""
    frame = pd.DataFrame(costs, columns=["group", "orders_bp", "rolls_bp"])
    out: dict[str, Row] = {}
    for key, rows in frame.groupby("group"):
        out[str(key)] = {
            "trades": len(rows),
            "orders_bp": float(rows["orders_bp"].mean()),
            "rolls_bp": float(rows["rolls_bp"].mean()),
            "round_trip_bp": float((rows["orders_bp"] + rows["rolls_bp"]).mean()),
        }
    if len(frame):
        out["all"] = {
            "trades": len(frame),
            "orders_bp": float(frame["orders_bp"].mean()),
            "rolls_bp": float(frame["rolls_bp"].mean()),
            "round_trip_bp": float((frame["orders_bp"] + frame["rolls_bp"]).mean()),
        }
    return out


def by_year(book: Book) -> dict[str, dict[str, float | int]]:
    """Daily-net totals, means and floored t per calendar year (P&L date)."""
    idx = pd.DatetimeIndex(book.daily.index)
    entries = (
        pd.DatetimeIndex(pd.to_datetime(book.trades["entry"])) if len(book.trades) else idx[:0]
    )
    out: dict[str, dict[str, float | int]] = {}
    for year in (2018, 2019, 2020):
        values = book.daily.loc[idx.year == year, "net_bp"]
        info = cards.se_floor(values)
        chosen = book.trades.loc[entries.year == year] if len(book.trades) else book.trades
        out[str(year)] = {
            "sessions": len(values),
            "trades_entered": len(chosen),
            "net_total_bp": float(values.sum()),
            "net_daily_bp": info.mean_bp,
            "net_daily_t": info.t,
            "gross_bp_per_trade": float(chosen["gross_bp"].mean()) if len(chosen) else np.nan,
            "net_bp_per_trade": float(chosen["net_bp"].mean()) if len(chosen) else np.nan,
        }
    return out


def gross_path(frames: Sequence[pd.DataFrame], horizon: int) -> list[dict[str, float | int]]:
    """Mean cumulative gross bp by session from entry (trades still open at that session)."""
    rows = []
    for h in range(horizon + 1):
        values = [float(f["gross_bp"].iloc[: h + 1].sum()) for f in frames if len(f) > h]
        if values:
            arr = np.asarray(values)
            se = float(arr.std(ddof=1) / np.sqrt(len(arr))) if len(arr) > 1 else np.nan
            rows.append(
                {"session": h, "trades": len(arr), "mean_gross_bp": float(arr.mean()), "se_bp": se}
            )
    return rows


# ------------------------------------------------------------------------------ cards


def screen_e7(out: Output, inputs: Inputs, eom: pd.Series, future_yield: pd.DataFrame) -> Book:
    """SECLEND-1 H1: plan, round trips first, then returns, gates and diagnostics."""
    market = inputs.market
    signals = seclend_signals(inputs)
    plan = seclend_plan(market, signals)
    otr = set(map(tuple, inputs.otr_keys.to_frame(index=False).itertuples(index=False, name=None)))
    groups = [
        (
            o.trade.entry.root,
            float(o.charges.order.sum()),
            float(o.charges.roll.sum()),
        )
        for o in plan.orders
    ]
    out.results["round_trips_before_returns"][E7_ID] = {
        "by_hedge_bucket": round_trip_table(groups),
        "signals": len(signals),
        "orders": len(plan.orders),
        "skipped": dict(plan.skipped),
    }
    out.save()
    for key, row in out.results["round_trips_before_returns"][E7_ID]["by_hedge_bucket"].items():
        out.record(
            E7_ID,
            "round_trip_bp_before_returns",
            float(row["round_trip_bp"]),
            int(row["trades"]),
            unit="bp",
            note=f"bucket {key}",
        )
    # ---- returns from here on
    sim = cards.simulate(market, plan)
    delayed = cards.simulate(market, cards.delayed_plan(market, plan))
    stress_sim = cards.simulate(market, plan, pnl.Carry(add_sofr_bp=STRESS_FUNDING_BP))
    stress_daily = stress_sim.daily["gross_bp"] - 2 * stress_sim.daily["cost_bp"]
    book = book_from_sim(sim)
    metrics, gates = score(book, float(delayed.daily["gross_bp"].sum()), stress_daily, hold=E7_HOLD)
    corr, joint, joint_days = correlation(book.daily["net_bp"], eom)
    decision = verdict(metrics, gates, corr)
    is_otr = np.asarray(
        [(f.trade.entry.entry_day, f.trade.entry.cusip) in otr for f in sim.fills], dtype=bool
    )
    split = {}
    for label, mask in (("otr_group", is_otr), ("off_the_run", ~is_otr)):
        chosen = sim.trades.loc[mask]
        split[label] = {
            "trades": int(mask.sum()),
            "gross_bp_per_trade": float(chosen["gross_bp"].mean()) if len(chosen) else np.nan,
            "net_bp_per_trade": float(chosen["net_bp"].mean()) if len(chosen) else np.nan,
        }
    proxy = diagnostics.basis_proxy(
        market, inputs.survey18b.loc[~inputs.survey18b["stale"]], future_yield
    )
    sim_view = as_simulation(book)
    out.results["cards"][E7_ID] = {
        "metrics": metrics,
        "gates": gates,
        **decision,
        "corr_eom1_joint_active": joint,
        "corr_eom1_joint_days": joint_days,
        "by_year": by_year(book),
        "otr_split": split,
        "signal_demand_usd_median": float(signals["demand_usd"].median()),
        "delay_trades": len(delayed.trades),
        "delay_skips": dict(delayed.plan.skipped),
        "level_slope": diagnostics.level_slope(sim, market, future_yield),
        "basis_proxy_corr": float(book.daily["net_bp"].corr(proxy)),
        "concentration": diagnostics.concentration(sim_view),
        **diagnostics.summarize(sim, market),
        "gross_impulse_bp": diagnostics.impulse_paths(sim, market, pnl.GC),
    }
    record_card(out, E7_ID, metrics)
    for gate, ok in gates.items():
        out.record(E7_ID, f"gate_{gate}", float(ok), len(book.daily), unit="flag")
    out.record(E7_ID, "corr_eom1_daily_net", corr, len(book.daily), unit="ratio")
    out.record(
        E7_ID, "book_track_flag", float(decision["book_track_flag"]), len(book.trades), unit="flag"
    )
    for name, value in out.results["cards"][E7_ID]["level_slope"].items():
        out.record(E7_ID, f"diag_{name}", float(value), len(book.daily), unit=_unit(name))
    out.save()
    return book


def sector_path(
    sector: pd.Series, z: pd.Series, starts: Sequence[int]
) -> list[dict[str, float | int]]:
    """Mean sector residual and z from 10 sessions before to 30 after each entry position."""
    sector_values = sector.to_numpy(dtype=float)
    z_values = z.to_numpy(dtype=float)
    path = []
    for h in range(-10, 31):
        picks = [s + h for s in starts if 0 <= s + h < len(sector_values)]
        sec = sector_values[picks] if picks else np.asarray([])
        zz = z_values[picks] if picks else np.asarray([])
        path.append(
            {
                "session": h,
                "n": int(np.isfinite(sec).sum()),
                "mean_sector_residual_bp": float(np.nanmean(sec))
                if np.isfinite(sec).any()
                else np.nan,
                "mean_z": float(np.nanmean(zz)) if np.isfinite(zz).any() else np.nan,
            }
        )
    return path


def mirror_e8(out: Output, inputs: Inputs, short_baskets: Sequence[Basket]) -> dict[str, Any]:
    """R16 mirror short at general collateral and with the SOMA fee above 5 bp (diagnostic)."""
    market = inputs.market
    fees = financing.soma_charges(inputs.lending, market.financing.nights, cutoff_hour=13)
    mirror: dict[str, Any] = {}
    for candidate, carry in ((E8_MIRROR_GC, pnl.GC), (E8_MIRROR_SOMA, pnl.Carry(soma=fees[5]))):
        mbook, _ = run_baskets(market, short_baskets, carry)
        info = cards.se_floor(mbook.daily["net_bp"])
        values = {
            "trades": len(mbook.trades),
            "sessions": len(mbook.daily),
            "gross_bp_per_trade": float(mbook.trades["gross_bp"].mean())
            if len(mbook.trades)
            else np.nan,
            "net_bp_per_trade": float(mbook.trades["net_bp"].mean())
            if len(mbook.trades)
            else np.nan,
            "net_daily_bp": info.mean_bp,
            "net_daily_t": info.t,
            "soma_fee_bp_per_trade": float(mbook.trades["soma_bp"].mean())
            if len(mbook.trades)
            else np.nan,
        }
        mirror[candidate] = values
        record_card(out, candidate, values)
    return mirror


def screen_e8(
    out: Output, inputs: Inputs, eom: pd.Series, future_yield: pd.DataFrame
) -> dict[str, Any]:
    """HUMP20-1 H1 and the mirror-short diagnostic."""
    market = inputs.market
    sector = sector_residual(inputs.fits.panel, market.sessions)
    z = rolling_z(sector)
    long_baskets, long_skips = hump_plan(market, inputs.fits.panel, z, side=1)
    short_baskets, short_skips = hump_plan(market, inputs.fits.panel, z, side=-1)
    pre = []
    for b in long_baskets:
        days = market.settlement.loc[b.entry_day : b.exit].index
        c = basket_charges(market, b, days)
        pre.append(("all", float(c.order.sum()), float(c.roll.sum())))
    mirror_pre = []
    for b in short_baskets:
        days = market.settlement.loc[b.entry_day : b.exit].index
        c = basket_charges(market, b, days)
        mirror_pre.append(("all", float(c.order.sum()), float(c.roll.sum())))
    out.results["round_trips_before_returns"][E8_ID] = {
        "basket": round_trip_table(pre),
        "trades": len(long_baskets),
        "mean_bonds_per_basket": float(np.mean([len(b.bonds) for b in long_baskets]))
        if long_baskets
        else np.nan,
        "mean_hedge_share_tn": float(np.mean([b.futures[0].share for b in long_baskets]))
        if long_baskets
        else np.nan,
        "skipped": long_skips,
        "sector_days_defined": int(sector.notna().sum()),
        "z_days_defined": int(z.notna().sum()),
    }
    out.results["round_trips_before_returns"][E8_MIRROR_GC] = {
        "basket": round_trip_table(mirror_pre),
        "trades": len(short_baskets),
        "skipped": short_skips,
    }
    out.save()
    for key, rows in ((E8_ID, pre), (E8_MIRROR_GC, mirror_pre)):
        table = round_trip_table(rows)
        if "all" in table:
            out.record(
                key,
                "round_trip_bp_before_returns",
                float(table["all"]["round_trip_bp"]),
                int(table["all"]["trades"]),
                unit="bp",
            )
    # ---- returns from here on
    book, _ = run_baskets(market, long_baskets, pnl.GC)
    shifted = [s for b in long_baskets if (s := shift_basket(market, b)) is not None]
    delayed, _ = run_baskets(market, shifted, pnl.GC)
    stressed, _ = run_baskets(market, long_baskets, pnl.Carry(add_sofr_bp=STRESS_FUNDING_BP))
    stress_daily = stressed.daily["stress_net_bp"]
    metrics, gates = score(book, float(delayed.daily["gross_bp"].sum()), stress_daily, hold=E8_HOLD)
    corr, joint, joint_days = correlation(book.daily["net_bp"], eom)
    decision = verdict(metrics, gates, corr)
    sim_view = as_simulation(book)
    frames = [
        basket_daily(
            market,
            b,
            basket_charges(market, b, market.settlement.loc[b.entry_day : b.exit].index),
            pnl.GC,
        )
        for b in long_baskets
    ]
    positions = {d: i for i, d in enumerate(market.sessions)}
    path = sector_path(sector, z, [positions[b.entry_day] for b in long_baskets])
    holds = [len(market.settlement.loc[b.entry_day : b.exit]) - 1 for b in long_baskets]
    out.results["cards"][E8_ID] = {
        "metrics": metrics,
        "gates": gates,
        **decision,
        "corr_eom1_joint_active": joint,
        "corr_eom1_joint_days": joint_days,
        "by_year": by_year(book),
        "mean_hold_sessions": float(np.mean(holds)) if holds else np.nan,
        "early_z_exits": sum(
            b.exit
            < market.sessions[min(positions[b.entry_day] + E8_HOLD, len(market.sessions) - 1)]
            for b in long_baskets
        ),
        "forced_exits": sum(b.forced for b in long_baskets),
        "delay_trades": len(shifted),
        "cash_leg_bp_per_trade": float(book.trades["cash_bp"].mean())
        if len(book.trades)
        else np.nan,
        "hedge_leg_bp_per_trade": float(book.trades["hedge_bp"].mean())
        if len(book.trades)
        else np.nan,
        "level_slope": diagnostics.level_slope(sim_view, market, future_yield),
        "concentration": diagnostics.concentration(sim_view) if len(book.trades) else {},
        "sector_path_around_entry": path,
        "gross_path_bp": gross_path(frames, E8_HOLD),
        "sector_residual_summary_bp": {
            "mean": float(sector.mean()),
            "sd": float(sector.std()),
            "z_days_ge_1_75": int(z.ge(Z_ENTRY).sum()),
            "z_days_le_minus_1_75": int(z.le(-Z_ENTRY).sum()),
        },
    }
    record_card(out, E8_ID, metrics)
    for gate, ok in gates.items():
        out.record(E8_ID, f"gate_{gate}", float(ok), len(book.daily), unit="flag")
    out.record(E8_ID, "corr_eom1_daily_net", corr, len(book.daily), unit="ratio")
    out.record(
        E8_ID, "book_track_flag", float(decision["book_track_flag"]), len(book.trades), unit="flag"
    )
    out.results["cards"][E8_ID]["mirror_short_diagnostic"] = mirror_e8(out, inputs, short_baskets)
    for name, value in out.results["cards"][E8_ID]["level_slope"].items():
        out.record(E8_ID, f"diag_{name}", float(value), len(book.daily), unit=_unit(name))
    out.save()
    return {"path": path, "gross": out.results["cards"][E8_ID]["gross_path_bp"]}


def figures(out: Output, e8: Mapping[str, Any]) -> None:
    """Two aggregate figures: E7 gross impulse path; E8 sector z path and gross path."""
    fig = Figure(figsize=(6.5, 4), layout="constrained")
    FigureCanvasAgg(fig)
    ax = fig.subplots()
    rows = pd.DataFrame(out.results["cards"][E7_ID]["gross_impulse_bp"].get("development", []))
    if not rows.empty:
        rows = rows.loc[rows["session"].le(E7_HOLD + 5)]
        x = rows["session"].to_numpy(dtype=float)
        ax.plot(x, rows["mean_gross_bp"].to_numpy(dtype=float), color="#26364e")
        ax.fill_between(
            x,
            rows["lower_95_bp"].to_numpy(dtype=float),
            rows["upper_95_bp"].to_numpy(dtype=float),
            color="#26364e",
            alpha=0.15,
        )
    ax.axhline(0, color="#a0a8b1", linewidth=0.8)
    ax.axvline(0, color="#a0a8b1", linewidth=0.8, linestyle="--")
    ax.axvline(E7_HOLD, color="#a0a8b1", linewidth=0.8, linestyle=":")
    ax.set(
        title="SECLEND-1 H1: mean cumulative gross (95% NW band)",
        xlabel="Survey sessions from entry",
        ylabel="bp per trade (3k DV01)",
    )
    fig.savefig(OUT / "fig1_e7_gross_path.png", dpi=150)
    fig2 = Figure(figsize=(10, 4), layout="constrained")
    FigureCanvasAgg(fig2)
    left, right = fig2.subplots(1, 2)
    path = pd.DataFrame(e8["path"])
    if not path.empty:
        left.plot(path["session"], path["mean_sector_residual_bp"], color="#24867c")
    left.axvline(0, color="#a0a8b1", linewidth=0.8, linestyle="--")
    left.set(
        title="HUMP20-1: mean 17-22y sector residual around entry",
        xlabel="Survey sessions from entry",
        ylabel="bp (positive = cheap)",
    )
    gross = pd.DataFrame(e8["gross"])
    if not gross.empty:
        right.plot(gross["session"], gross["mean_gross_bp"], color="#ac5f2e")
        right.fill_between(
            gross["session"],
            gross["mean_gross_bp"] - 1.96 * gross["se_bp"].fillna(0),
            gross["mean_gross_bp"] + 1.96 * gross["se_bp"].fillna(0),
            color="#ac5f2e",
            alpha=0.15,
        )
    right.axhline(0, color="#a0a8b1", linewidth=0.8)
    right.set(
        title="HUMP20-1 H1: mean cumulative gross (open trades)",
        xlabel="Survey sessions from entry",
        ylabel="bp per trade (3k DV01)",
    )
    fig2.savefig(OUT / "fig2_e8_sector_and_gross.png", dpi=150)


def main() -> int:
    """Run the screen: rulings and round trips are saved before any return is computed."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    out = Output(
        code=code,
        results={"rulings": list(RULINGS), "round_trips_before_returns": {}, "cards": {}},
        trials=[],
    )
    out.save()
    inputs = load_inputs()
    eom, eom_last = eom1_daily(inputs.market.sessions)
    out.results["last_date_read"] = inputs.last_read | {"eom1_ledger": eom_last}
    out.results["futures_dv01_source_counts"] = inputs.dv01_sources
    out.save()
    future_yield = diagnostics.daily_future_yield(inputs.market)
    screen_e7(out, inputs, eom, future_yield)
    e8 = screen_e8(out, inputs, eom, future_yield)
    figures(out, e8)
    out.save()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
