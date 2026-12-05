"""Replay the registered SUP-1 monthly rules on the frozen L1 extract."""

import importlib.util
import json
import sys
import tomllib
from dataclasses import dataclass
from datetime import UTC
from functools import cache
from hashlib import sha256
from itertools import pairwise
from math import erfc, floor, sqrt
from pathlib import Path
from typing import Literal, Protocol, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.eval.desk_cost import DECISION_K, load
from ustalpha.eval.lookahead import assert_causal
from ustalpha.factors.supply import gdp_publication, soma_publication
from ustalpha.studies import sup1
from ustalpha.units import spec

type Floats = npt.NDArray[np.float64]
type Sample = Literal["development", "validation"]
type Feature = Literal["private_change", "private_level", "bill_share", "gross_change"]

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = ZoneInfo("America/New_York")
ONE_MINUTE = pd.Timedelta(minutes=1)
STOP = pd.Timestamp("2023-01-01", tz=UTC)
ZT_FINE_TICK = pd.Timestamp("2019-01-14", tz=UTC)  # Session label, checked in TSM-1.
DURATION = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 11.5}
DV01_USD = 1000 * DECISION_K
RUN_ID = "codex-r1-20261204"
IDENTITY = ["instrument_id", "symbol"]
PRICES = ["open", "high", "low", "close"]
SUPPLY = ["ratio_private", "ratio_gross", "bills_private", "coupons_private_par"]
SIGNALS = ["private_change", "private_level", "bill_share", "gross_change"]
SAMPLES: tuple[Sample, ...] = ("development", "validation")


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """A target transform and signed DV01 legs for one unit of position."""

    candidate: str
    feature: Feature | None
    legs: tuple[tuple[str, int], ...] = (("ZT", -1), ("ZN", 1))


H1 = Rule(candidate="SUP-1/H1/base", feature="private_change")
SECONDARY = (
    Rule(candidate="SUP-1/S1/zn", feature="private_change", legs=(("ZN", 1),)),
    Rule(candidate="SUP-1/S2/level", feature="private_level"),
    Rule(candidate="SUP-1/S3/bill-share", feature="bill_share"),
    Rule(candidate="SUP-1/S4/zfzb", feature="private_change", legs=(("ZF", -1), ("ZB", 1))),
    Rule(candidate="SUP-1/S5/gross", feature="gross_change"),
)
STATIC = Rule(candidate="SUP-1/B/static-curve", feature=None)


class Statistics(Protocol):
    """Subset of the repository's tested quantitative research toolkit."""

    def long_run_var(self, x: Floats, lags: int) -> float:
        """Return Bartlett-kernel long-run variance in squared input units."""
        ...

    def dsr(self, r: Floats, n_trials: int, sr_trials_std: float) -> dict[str, float | bool]:
        """Return deflated Sharpe using per-month net P&L and Sharpe dispersion."""
        ...

    def adjust_pvalues(self, p: list[float], method: str) -> list[float]:
        """Return family-adjusted p-values in the original candidate order."""
        ...


@cache
def statistics() -> Statistics:
    """Load the in-repository inference routines without modifying the import path."""
    path = REPO / ".claude/skills/quant-alpha-research/scripts/qar.py"
    module_spec = importlib.util.spec_from_file_location("sup1_qar", path)
    if module_spec is None or module_spec.loader is None:
        msg = "Cannot load the repository statistics toolkit"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_spec.name] = module
    module_spec.loader.exec_module(module)
    return cast("Statistics", module)


def require(condition: bool | np.bool_, message: str) -> None:
    """Fail on missing data or a reconciliation error, including under python -O."""
    if not condition:
        raise ValueError(message)


def ny_at_15(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    """Convert midnight session-date labels to actual 15:00 New York UTC instants."""
    return (dates.tz_localize(None) + pd.Timedelta(hours=15)).tz_localize(NY).tz_convert(UTC)


def day(at: pd.Timestamp) -> str:
    """Return the New York calendar date of a UTC event timestamp."""
    return at.tz_convert(NY).date().isoformat()


def months(times: pd.DatetimeIndex) -> pd.PeriodIndex:
    """Return calendar-month labels from UTC instants at the New York clock."""
    return times.tz_convert(NY).tz_localize(None).to_period("M")


def decision_clock(sessions: pd.DataFrame) -> tuple[pd.DatetimeIndex, pd.DatetimeIndex]:
    """Return weekday CME session marks and the last session of each month, both in UTC."""
    labels = pd.DatetimeIndex(sessions["session_date"])
    require(labels.is_monotonic_increasing and labels.is_unique, "Session calendar out of order")
    require(bool(len(labels)) and not labels.hasnans, "Empty or invalid session calendar")
    daily = ny_at_15(labels[labels.day_of_week < 5])
    decisions = daily[~months(daily).duplicated(keep="last")]
    require(daily[-1] < STOP, "Session calendar reaches the holdout")
    require(
        months(decisions).equals(pd.period_range("2010-06", "2022-12", freq="M")),
        "Expected a decision in every registered month through December 2022",
    )
    return daily, decisions


def verify_extract() -> dict[Sample, tuple[str, str]]:
    """Return the registered decision-date windows after checking the extract manifest."""
    windows = tomllib.loads((REPO / "configs/holdouts.toml").read_text())["sup1"]
    manifest = sup1.manifest()
    require(manifest["study"] == "SUP-1" and manifest["windows"] == windows, "Wrong SUP-1 extract")
    require(manifest["span"][1] == STOP.date().isoformat(), "Extract does not seal the holdout")
    return {sample: (windows[sample][0], windows[sample][1]) for sample in SAMPLES}


def validate_supply(raw: pd.DataFrame, clock: pd.DatetimeIndex) -> pd.DataFrame:
    """Verify point-in-time provenance and index supply inputs by release time."""
    labels = pd.DatetimeIndex(raw["e"])
    published = pd.DatetimeIndex(raw["mspd_published"])
    require(labels.tz is not None and published.tz is not None, "Supply clock must be tz-aware")
    require(
        labels.tz_localize(None)
        .to_period("M")
        .equals(pd.period_range("2003-07", "2022-11", freq="M"))
        and published.is_unique
        and published.is_monotonic_increasing
        and (labels < published).all()
        and (published < STOP).all(),
        "Unexpected supply coverage or publication ordering",
    )
    require(
        months(published).equals(labels.tz_localize(None).to_period("M") + 1),
        "MSPD release month differs from the registered convention",
    )
    latest = published.searchsorted(clock, side="right") - 1
    require(
        (latest >= 0).all()
        and labels[latest].tz_localize(None).to_period("M").equals(months(clock) - 1),
        "A decision cannot see its previous-month statement",
    )
    soma = pd.DatetimeIndex(raw["soma_asof"])
    gdp_quarters = pd.DatetimeIndex(raw["gdp_quarter"])
    gdp_ready = pd.DatetimeIndex([gdp_publication(q) for q in gdp_quarters.date])
    next_gdp_ready = pd.DatetimeIndex(
        [gdp_publication(q.date()) for q in gdp_quarters + pd.offsets.QuarterEnd()]
    )
    gsw_rows = sup1.gsw().set_index("date")["available_at"]
    require((gsw_rows < STOP).all(), "GSW extract reaches the holdout")
    gsw = gsw_rows.reindex(raw["gsw_curve_date"])
    require(
        gsw.notna().all()
        and (pd.DatetimeIndex(gsw) <= published).all()
        and (soma <= labels).all()
        and (pd.DatetimeIndex([soma_publication(d) for d in soma.date]) <= published).all()
        and (gdp_ready <= published).all()
        and (next_gdp_ready[latest] > clock).all(),
        "SOMA, GSW or GDP provenance disagrees with the registered availability clocks",
    )
    require(
        np.isfinite(raw[SUPPLY].to_numpy()).all()
        and (raw[SUPPLY] > 0).all().all()
        and (raw["ratio_private"] <= raw["ratio_gross"]).all(),
        "Invalid supply ratios or private par amounts",
    )
    for suffix in ("private", "gross"):
        np.testing.assert_allclose(raw[f"ratio_{suffix}"], raw[f"tye_{suffix}"] / raw["gdp_usd"])
    return raw.set_index("mspd_published")


def expand_sd(series: pd.Series) -> pd.Series:
    """Sample standard deviation of at least 36 strictly earlier decision values."""
    return series.expanding(min_periods=36).std(ddof=1).shift()


def features(releases: pd.DataFrame, clock: pd.DatetimeIndex) -> pd.DataFrame:
    """Construct the four registered z-scores using data published by each UTC decision."""
    known = releases[SUPPLY].reindex(clock, method="ffill")
    private = known["ratio_private"]
    private_change = private.diff(12)
    gross_change = known["ratio_gross"].diff(12)
    bills = known["bills_private"]
    bill_share_change = -(bills / (bills + known["coupons_private_par"])).diff(12)
    return pd.DataFrame(
        {
            "private_change": private_change / expand_sd(private_change),
            "private_level": (private - private.expanding(min_periods=36).mean().shift())
            / expand_sd(private),
            "bill_share": bill_share_change / expand_sd(bill_share_change),
            "gross_change": gross_change / expand_sd(gross_change),
            "gross_component": gross_change,
            "soma_component": private_change - gross_change,
            "x": private_change,
        },
        index=clock,
    )


def positions(z: pd.Series) -> pd.Series:
    """Hold units from flat until a clipped target differs by at least 0.25 units."""
    require(np.isfinite(z).all(), "Signal unavailable after the expanding burn-in")
    target = z.clip(-1, 1).to_numpy(dtype=np.float64)
    held = np.empty_like(target)
    previous = 0.0
    for i, desired in enumerate(target):
        if abs(desired - previous) >= 0.25:
            previous = float(desired)
        held[i] = previous
    return pd.Series(held, index=z.index, name="position")


def position_path(panel: pd.DataFrame, decisions: pd.DatetimeIndex) -> pd.DataFrame:
    """Map each dynamic z-score to a chronological position path from the study start."""
    return panel.loc[decisions, SIGNALS].apply(positions)


def audit_supply(
    releases: pd.DataFrame,
    clock: pd.DatetimeIndex,
    decisions: pd.DatetimeIndex,
    panel: pd.DataFrame,
) -> int:
    """Perturb every unpublished supply payload at every decision and compare prior z and units."""

    def target_rows(df: pd.DataFrame) -> pd.DataFrame:
        fitted = features(df, clock)
        return fitted.join(position_path(fitted, decisions).add_suffix("_position"))

    assert_causal(target_rows, releases[SUPPLY])
    base_position = position_path(panel, decisions)
    value_cols = list(releases.select_dtypes(include="number").columns)
    counts = 0
    for at in decisions:
        future = releases.index > at
        altered = releases.copy()
        altered[value_cols] = altered[value_cols].astype(float)
        altered.loc[future, value_cols] = altered.loc[future, value_cols].to_numpy() * np.linspace(
            2, 4, len(value_cols)
        )
        replay = features(altered, clock)
        pd.testing.assert_frame_equal(replay.loc[:at], panel.loc[:at], check_exact=True)
        pd.testing.assert_frame_equal(
            position_path(replay, decisions).loc[:at], base_position.loc[:at], check_exact=True
        )
        counts += int(future.sum())
    return counts


def marked_rows(bars: pd.DataFrame, daily: pd.DatetimeIndex) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Select C1 marks by UTC clock and dated contract, retaining raw row offsets for replay."""
    starts = pd.DatetimeIndex(bars["ts"])
    require(
        bool(len(starts))
        and starts.tz is not None
        and not starts.hasnans
        and starts.is_monotonic_increasing
        and starts.floor("min").equals(starts)
        and starts[-1] + ONE_MINUTE <= STOP,
        "Bar starts must be sorted UTC minutes wholly before the holdout",
    )
    require(not bars.duplicated(["ts", *IDENTITY]).any(), "Duplicate dated-contract bar")
    day_labels = daily.tz_convert(NY).date
    front = bars.loc[bars["is_front"], ["session_date", *IDENTITY]].drop_duplicates()
    front = front.loc[front["session_date"].isin(day_labels)]
    require(front["session_date"].is_unique, "Multiple front contracts in a session")
    front = front.set_axis(ny_at_15(pd.DatetimeIndex(front["session_date"]))).sort_index()[IDENTITY]
    local = starts.tz_convert(NY)
    offsets = np.flatnonzero(local.hour == 14)
    selected = bars.iloc[offsets][["session_date", *IDENTITY]].assign(
        row=offsets, bar_end=starts[offsets] + ONE_MINUTE
    )
    at = starts[offsets].floor("h") + pd.Timedelta(hours=1)
    in_session = (at.tz_convert(NY).date == selected["session_date"].to_numpy()) & at.isin(daily)
    selected = selected.loc[in_session].assign(at=at[in_session])
    keys = ["at", *IDENTITY]
    return front, selected.drop_duplicates(keys, keep="last").set_index(keys)


def roll_times(front: pd.DataFrame, marks: pd.DataFrame) -> pd.DatetimeIndex:
    """Find the last 15:00 with both contract marks before each observed front switch."""
    regimes = front.loc[front.ne(front.shift()).any(axis=1)]
    marks_by_contract = {
        contract: pd.DatetimeIndex(frame.index.get_level_values("at"))
        for contract, frame in marks.groupby(level=IDENTITY, sort=False)
    }
    times: list[pd.Timestamp] = []
    for old, new in pairwise(regimes.itertuples(name=None)):
        entered, *old_key = old
        switched, *new_key = new
        common = marks_by_contract[tuple(old_key)].intersection(marks_by_contract[tuple(new_key)])
        eligible = common[(common >= entered) & (common < switched)]
        require(bool(len(eligible)), f"No dual mark before scheduled switch {day(switched)}")
        times.append(eligible[-1])
    return pd.DatetimeIndex(times, tz=UTC)


def mark_selection(front: pd.DataFrame, marks: pd.DataFrame) -> pd.DataFrame:
    """Select the contract held before and after each mark, skipping unmarked sessions."""
    require(not front.empty, "No dated fronts on the permitted calendar")
    regimes = front.loc[front.ne(front.shift()).any(axis=1)]
    rolled_at = roll_times(front, marks)
    at = pd.DatetimeIndex(front.index.union(marks.index.get_level_values("at").unique()))
    at = at[at >= front.index[0]]
    pre = regimes.take(rolled_at.searchsorted(at, side="left")).set_axis(at)
    post = regimes.take(rolled_at.searchsorted(at, side="right")).set_axis(at)
    sides = (("pre", pre), ("post", post))
    quotes = pd.concat(
        [
            frame.join(
                marks.reindex(
                    pd.MultiIndex.from_arrays([at, frame["instrument_id"], frame["symbol"]])
                ).set_axis(at)
            ).add_prefix(f"{name}_")
            for name, frame in sides
        ],
        axis=1,
    ).dropna(subset=["pre_row", "post_row"])
    require(rolled_at.isin(quotes.index).all(), "A roll is missing an executable mark")
    for key in IDENTITY:
        require(
            (quotes[f"post_{key}"].to_numpy()[:-1] == quotes[f"pre_{key}"].to_numpy()[1:]).all(),
            "Consecutive marked returns would cross a dated-contract boundary",
        )
    return quotes.assign(roll=quotes.index.isin(rolled_at))


def ticks_at(root: str, quotes: pd.DataFrame) -> pd.Series:
    """Match minimum price increments by root, instrument ID, symbol and active session date."""
    reference = pd.read_parquet(
        sup1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "activation", "expiration", "min_price_increment"],
        filters=[
            ("root", "=", root),
            ("instrument_class", "=", "F"),
            ("first_seen", "<", STOP.tz_localize(None)),
        ],
    ).rename(columns={"raw_symbol": "symbol"})
    joined = (
        quotes[IDENTITY]
        .assign(row=np.arange(len(quotes)), date=pd.DatetimeIndex(quotes.index).tz_convert(NY).date)
        .merge(reference, on=IDENTITY, how="left")
    )
    valid = joined["activation"].dt.date.le(joined["date"]) & joined["expiration"].dt.date.ge(
        joined["date"]
    )
    matched = joined.loc[valid].sort_values("row")
    require(
        len(matched) == len(quotes) and matched["row"].is_unique,
        f"{root}: missing or ambiguous tick by ID, symbol and date",
    )
    ticks: pd.Series = matched["min_price_increment"].set_axis(quotes.index)
    require(np.isfinite(ticks).all() and ticks.gt(0).all(), f"{root}: invalid tick")
    # The reference keeps the last definition over a contract's life. ZTH9 was already
    # trading under the coarser outright tick before the January 2019 intracontract change.
    if root == "ZT":
        coarse = pd.DatetimeIndex(quotes.index).tz_convert(NY).tz_localize(None).normalize()
        fine_tick = spec(root).tick
        require(ticks.isin([fine_tick, 2 * fine_tick]).all(), "Unexpected ZT outright tick")
        ticks.loc[coarse < ZT_FINE_TICK.tz_localize(None)] = 2 * fine_tick
    return ticks


def quote_prices(selection: pd.DataFrame, bar_closes: Floats) -> pd.DataFrame:
    """Project raw close prices onto the chosen pre- and post-roll mark rows."""
    return pd.DataFrame(
        {
            f"{side}_close": bar_closes[selection[f"{side}_row"].to_numpy(dtype=np.intp)]
            for side in ("pre", "post")
        },
        index=selection.index,
    )


def audit_prices(
    bars: pd.DataFrame, selection: pd.DataFrame, decisions: pd.DatetimeIndex
) -> tuple[pd.DataFrame, int]:
    """Corrupt all future OHLC rows at each 15:00 cut and replay the actual mark projection."""
    prices = bars[PRICES].to_numpy(dtype=np.float64, copy=True)
    require(np.isfinite(prices).all() and (prices > 0).all(), "Invalid OHLC prices in extract")
    closes = PRICES.index("close")
    baseline = quote_prices(selection, prices[:, closes])
    starts = pd.DatetimeIndex(bars["ts"])
    cuts = starts.searchsorted(decisions - ONE_MINUTE, side="right")
    altered = prices.copy()
    # Restore the incremental prefix for each later decision; every suffix remains corrupted.
    altered[cuts[0] :] *= 3.7
    previous = cuts[0]
    for at, cut in zip(decisions, cuts, strict=True):
        altered[previous:cut] = prices[previous:cut]
        projected = quote_prices(selection, altered[:, closes])
        pd.testing.assert_frame_equal(projected.loc[:at], baseline.loc[:at], check_exact=True)
        previous = cut
    return baseline, int((len(prices) - cuts).sum())


def roll_volume_lag(bars: pd.DataFrame, quotes: pd.DataFrame) -> int:
    """Count rolls whose incoming contract had yet to lead session volume at the roll mark."""
    rolls = quotes.loc[quotes["roll"]]
    clock = pd.DatetimeIndex(rolls.index)
    dates = clock.tz_convert(NY).date
    time_by_date = pd.Series(clock, index=dates)
    selected = bars.loc[bars["session_date"].isin(dates)]
    past = selected["ts"] + ONE_MINUTE <= selected["session_date"].map(time_by_date)
    volume = selected.loc[past].groupby(["session_date", *IDENTITY])["volume"].sum()
    pre, post = (
        volume.reindex(
            pd.MultiIndex.from_arrays(
                [dates, rolls[f"{side}_instrument_id"], rolls[f"{side}_symbol"]]
            ),
            fill_value=0,
        ).to_numpy()
        for side in ("pre", "post")
    )
    return int((post <= pre).sum())


def market(root: str, daily: pd.DatetimeIndex, decisions: pd.DatetimeIndex) -> pd.DataFrame:
    """Build cumulative same-contract yield-bp P&L and stress order charges at 15:00."""
    bars = sup1.bars_1m(root)
    front, marks = marked_rows(bars, daily)
    selection = mark_selection(front, marks)
    prices, corruptions = audit_prices(bars, selection, decisions)
    quotes = selection.join(prices)
    leg_return_bp = (quotes["pre_close"] / quotes["post_close"].shift() - 1) * 1e4 / DURATION[root]
    prices_off_grid: dict[str, int] = {}
    for side in ("pre", "post"):
        dated_contract = quotes[[f"{side}_{key}" for key in IDENTITY]].set_axis(IDENTITY, axis=1)
        ticks = ticks_at(root, dated_contract)
        price = quotes[f"{side}_close"]
        contract_dv01 = price * 1e-4 * spec(root).point_usd * DURATION[root]
        quotes[f"{side}_stress_bp"] = (ticks * spec(root).point_usd + 2.50) / (2 * contract_dv01)
        on_grid = np.isclose(price / ticks, np.rint(price / ticks), rtol=0, atol=1e-6)
        prices_off_grid[side] = int((~on_grid).sum())
    quotes = quotes.assign(cumulative_bp=leg_return_bp.fillna(0).cumsum())
    marks_at = pd.DatetimeIndex(quotes.index)
    fallback = quotes["pre_bar_end"].lt(marks_at) | quotes["post_bar_end"].lt(marks_at)
    quotes.attrs.update(
        bar_rows=len(bars),
        future_bar_row_corruptions=corruptions,
        unmarked_sessions=[day(at) for at in daily.difference(marks_at)],
        fallback_mark_sessions=[day(at) for at in marks_at[fallback]],
        rolls=int(quotes["roll"].sum()),
        rolls_incoming_volume_not_ahead_by_mark=roll_volume_lag(bars, quotes),
        off_outright_tick_grid_mark_counts=prices_off_grid,
    )
    return quotes


def execution_clock(decisions: pd.DatetimeIndex, marks: pd.DatetimeIndex) -> pd.DataFrame:
    """Keep scheduled decisions and use the first joint C1 mark at or after each decision."""
    fills = pd.Series(marks, index=marks).reindex(decisions, method="bfill")
    observed = fills.dropna()
    require(observed.is_unique and observed.is_monotonic_increasing, "Colliding monthly executions")
    return pd.DataFrame({"fill_at": fills, "exit_at": fills.shift(-1)}, index=decisions)


def leg_pnl(
    clock: pd.DataFrame, units: pd.Series, quotes: pd.DataFrame, order_bp: float, side: int
) -> pd.DataFrame:
    """Book one leg in yield bp per unit, with roll-before-rebalance at shared marks."""
    starts = pd.DatetimeIndex(clock["fill_at"])
    ends = pd.DatetimeIndex(clock["exit_at"])
    at_start = quotes.loc[starts].set_axis(clock.index)
    at_end = quotes.loc[ends].set_axis(clock.index)
    old = units.shift(fill_value=0)
    change = (units - old).abs()
    rolls = quotes["roll"].astype(int)
    roll_stress = (quotes["pre_stress_bp"] + quotes["post_stress_bp"]) * rolls
    count = rolls.cumsum()
    stress = roll_stress.cumsum()
    interior_count = count.shift(fill_value=0).loc[ends].to_numpy() - count.loc[starts].to_numpy()
    interior_stress = (
        stress.shift(fill_value=0).loc[ends].to_numpy() - stress.loc[starts].to_numpy()
    )
    start_roll = at_start["roll"] * old.abs()
    leg_bp = at_end["cumulative_bp"] - at_start["cumulative_bp"]
    orders = change + 2 * (start_roll + interior_count * units.abs())
    stress_bp = (
        change * at_start["post_stress_bp"]
        + start_roll * (at_start["pre_stress_bp"] + at_start["post_stress_bp"])
        + units.abs() * interior_stress
    )
    require((interior_count >= 0).all() and (orders >= 0).all(), "Invalid monthly roll accounting")
    return pd.DataFrame(
        {
            "unweighted_long_bp": leg_bp,
            "gross_bp": side * units * leg_bp,
            "desk_charge_bp": orders * order_bp,
            "stress_charge_bp": stress_bp,
            "active_leg_rolls": start_roll.gt(0).astype(int) + interior_count * units.ne(0),
            "order_units": orders,
        },
        index=clock.index,
    )


def score(
    rule: Rule,
    weights: pd.Series,
    clock: pd.DataFrame,
    markets: dict[str, pd.DataFrame],
    desk: dict[str, float],
) -> pd.DataFrame:
    """Return derived monthly P&L, position and execution dates for a registered rule."""
    complete = clock.notna().all(axis=1)
    scored_clock = clock.loc[complete]
    require(
        complete.equals(pd.Series(np.arange(len(clock)) < complete.sum(), index=clock.index)),
        "A month with a missing mark is interrupted by a later scorable month",
    )
    units = weights.loc[scored_clock.index]
    legs = {
        root: leg_pnl(scored_clock, units, markets[root], desk[root], side)
        for root, side in rule.legs
    }
    total = pd.concat(legs.values()).groupby(level=0).sum()
    return scored_clock.assign(
        position=units,
        rebalance_units=units.diff().fillna(units).abs(),
        active_leg_rolls=total["active_leg_rolls"],
        order_units=total["order_units"],
        gross_bp=total["gross_bp"],
        net_bp=total["gross_bp"] - total["desk_charge_bp"],
        stress_bp=total["gross_bp"] - total["stress_charge_bp"],
        **{f"{root.lower()}_long_bp": pnl["unweighted_long_bp"] for root, pnl in legs.items()},
    )


def sample_rows(frame: pd.DataFrame, dates: tuple[str, str]) -> pd.DataFrame:
    """Select by local decision date, regardless of when the holding period ends."""
    local_days = pd.DatetimeIndex(frame.index).tz_convert(NY).strftime("%Y-%m-%d")
    return frame.loc[(local_days >= dates[0]) & (local_days <= dates[1])]


def years(series: pd.Series | pd.DataFrame) -> npt.NDArray[np.int64]:
    """Return local decision years in row order."""
    return pd.DatetimeIndex(series.index).tz_convert(NY).year.to_numpy(dtype=np.int64)


def hac(values: pd.Series) -> tuple[int, float | None, float | None]:
    """Return monthly Newey-West lag, standard error in yield bp, and t of the mean."""
    n = len(values)
    lag = max(floor(4 * (n / 100) ** (2 / 9)), 2)
    if n < 3 or values.eq(values.iloc[0]).all():
        return lag, None, None
    grid = months(pd.DatetimeIndex(values.index))
    centered = (values - values.mean()).set_axis(grid)
    # Keep calendar distances when the middle of the series is removed for leave-one-year-out.
    calendar = pd.period_range(grid[0], grid[-1], freq="M")
    scores = centered.reindex(calendar, fill_value=0).to_numpy(dtype=np.float64)
    lrv = statistics().long_run_var(scores, lag) * len(scores) / n
    require(lrv > 0, "Nonpositive HAC variance for a nonconstant series")
    se = sqrt(lrv / n)
    return lag, se, float(values.mean()) / se


def summary(values: pd.Series) -> dict[str, float | int | None]:
    """Give yield bp and USD per scored month, HAC inference and monthly hit rate."""
    require(len(values) > 0 and np.isfinite(values).all(), "Empty or nonfinite scored sample")
    lag, se, t_stat = hac(values)
    mean = float(values.mean())
    sd = float(values.std(ddof=1))
    return {
        "n_obs": len(values),
        "mean_bp": mean,
        "usd_per_month": mean * DV01_USD,
        "nw_lag": lag,
        "nw_se_bp": se,
        "nw_t": t_stat,
        "nw_95ci_low_bp": mean - 1.96 * se if se is not None else None,
        "nw_95ci_high_bp": mean + 1.96 * se if se is not None else None,
        "annual_sharpe": mean / sd * sqrt(12) if sd > 0 else None,
        "hit_rate": float(values.gt(0).mean()),
    }


def performance(values: pd.Series) -> dict[str, object]:
    """Add extremes, means without extremes and per-year / leave-one-year-out inference."""
    y_labels = years(values)
    per_year = {str(y): summary(group) for y, group in values.groupby(y_labels)}
    leave_out = {str(y): hac(values.loc[y_labels != y])[2] for y in np.unique(y_labels)}
    leave_t = [t for t in leave_out.values() if t is not None]
    dates = pd.DatetimeIndex(values.index)
    extremes = {
        name: {
            "decision_date": day(dates[row]),
            "pnl_bp": float(values.iloc[row]),
            "mean_without_bp": float(values.drop(dates[row]).mean()),
        }
        for name, row in (("best", int(values.argmax())), ("worst", int(values.argmin())))
    }
    return {
        **summary(values),
        "concentration": {
            **extremes,
            "leave_year_out_nw_t": leave_out,
            "leave_year_out_nw_t_range": [min(leave_t), max(leave_t)] if leave_t else None,
        },
        "by_year": per_year,
    }


def describe(frame: pd.DataFrame) -> dict[str, object]:
    """Summarize positions, turnover and monthly P&L under the two registered costs."""
    w = frame["position"]
    return {
        "months": len(frame),
        "mean_abs_w": float(w.abs().mean()),
        "share_long": float(w.gt(0).mean()),
        "share_short": float(w.lt(0).mean()),
        "share_flat": float(w.eq(0).mean()),
        "rebalance_count": int(frame["rebalance_units"].gt(0).sum()),
        "rebalance_units_total": float(frame["rebalance_units"].sum()),
        "rebalance_units_per_month": float(frame["rebalance_units"].mean()),
        "active_leg_rolls": int(frame["active_leg_rolls"].sum()),
        "order_units_total_including_rolls": float(frame["order_units"].sum()),
        **{
            label: performance(frame[column])
            for label, column in (
                ("gross", "gross_bp"),
                ("desk_net", "net_bp"),
                ("stress_net", "stress_bp"),
            )
        },
    }


def source_attribution(panel: pd.DataFrame) -> dict[str, object]:
    """Decompose supply growth into gross supply and the negative change in SOMA TYE/GDP."""
    gross, soma, total = panel["gross_component"], panel["soma_component"], panel["x"]
    np.testing.assert_allclose(gross + soma, total, atol=1e-14, rtol=0)
    soma_abs_share = float(soma.abs().sum() / (soma.abs().sum() + gross.abs().sum()))
    signed_share = float(soma.sum() / total.sum()) if abs(total.sum()) > 1e-14 else None
    return {
        "months": len(panel),
        "mean_x_pct_points_of_gdp": 100 * float(total.mean()),
        "mean_gross_component_pct_points_of_gdp": 100 * float(gross.mean()),
        "mean_soma_component_pct_points_of_gdp": 100 * float(soma.mean()),
        "soma_signed_share_of_summed_x": signed_share,
        "gross_signed_share_of_summed_x": 1 - signed_share if signed_share is not None else None,
        "soma_share_of_absolute_component_moves": soma_abs_share,
        "gross_share_of_absolute_component_moves": 1 - soma_abs_share,
        "share_of_months_components_oppose": float((gross * soma < 0).mean()),
    }


def coverage(clock: pd.DataFrame, pnl: pd.DataFrame, dates: tuple[str, str]) -> dict[str, object]:
    """Reconcile every scheduled month to a scored return or a named exclusion."""
    eligible = sample_rows(clock, dates)
    observed = sample_rows(pnl, dates)
    excluded = eligible.loc[~eligible.index.isin(observed.index)]
    require(len(eligible) == len(observed) + len(excluded), "Monthly coverage fails to reconcile")
    require(excluded["exit_at"].isna().all(), "An executable month was excluded")
    fills = eligible["fill_at"].dropna()
    return {
        "scheduled": len(eligible),
        "scored": len(observed),
        "excluded": [
            {"decision_date": day(at), "reason": "next monthly exit outside extract"}
            for at in pd.DatetimeIndex(excluded.index)
        ],
        "deferred_fills": [
            {"decision_date": day(at), "fill_date": day(fill)}
            for at, fill in zip(pd.DatetimeIndex(fills.index), pd.DatetimeIndex(fills), strict=True)
            if fill > at
        ],
    }


def paired_results(base: pd.DataFrame, other: pd.DataFrame) -> dict[str, object]:
    """Compare desk-net P&L month by month on identical execution and exit timestamps."""
    pd.testing.assert_frame_equal(base[["fill_at", "exit_at"]], other[["fill_at", "exit_at"]])
    return performance(base["net_bp"] - other["net_bp"])


def public_months(
    main: pd.DataFrame, panel: pd.DataFrame, static: pd.DataFrame, gross: pd.DataFrame
) -> list[dict[str, object]]:
    """Return auditable monthly rows containing dates, positions, z-scores and derived P&L."""
    display = main[
        [
            "fill_at",
            "exit_at",
            "position",
            "gross_bp",
            "net_bp",
            "stress_bp",
            "zt_long_bp",
            "zn_long_bp",
        ]
    ].assign(
        decision_date=[day(at) for at in main.index],
        z=panel.loc[main.index, "private_change"],
        fill_at=main["fill_at"].map(day),
        exit_at=main["exit_at"].map(day),
        static_net_bp=static["net_bp"],
        gross_supply_net_bp=gross["net_bp"],
    )
    return [
        {str(key): value for key, value in row.items()} for row in display.to_dict(orient="records")
    ]


def trial_rows(
    scored: dict[str, pd.DataFrame], windows: dict[Sample, tuple[str, str]]
) -> list[dict[str, object]]:
    """Log both metrics per evaluated candidate-window, including descriptive static runs."""
    code = sha256(Path(__file__).read_bytes()).hexdigest()
    shared = {H1.candidate, SECONDARY[-1].candidate, STATIC.candidate}
    return [
        {
            "candidate_id": candidate,
            "run_id": RUN_ID,
            "sample": sample,
            "metric": metric,
            "value": value,
            "unit": unit,
            "n_obs": len(frame),
            "cost_id": "desk-v1",
            "code": code,
            "status": "ok" if value is not None else "failed",
            "note": "reported benchmark only"
            if candidate == STATIC.candidate
            or (candidate == SECONDARY[-1].candidate and sample == "validation")
            else "registered rule",
        }
        for candidate, series in scored.items()
        for sample, dates in windows.items()
        if sample == "development" or candidate in shared
        for frame in (sample_rows(series, dates),)
        for metric, value, unit in (
            ("net_bp_per_month", float(frame["net_bp"].mean()), "bp"),
            ("nw_t", hac(frame["net_bp"])[2], "t"),
        )
    ]


def secondary_results(dev: dict[str, pd.DataFrame]) -> dict[str, object]:
    """Adjust five one-sided asymptotic HAC p-values by Holm in development only."""
    p_values: list[float] = []
    for rule in SECONDARY:
        t_stat = hac(dev[rule.candidate]["net_bp"])[2]
        p_values.append(erfc(t_stat / sqrt(2)) / 2 if t_stat is not None else 1.0)
    corrected = statistics().adjust_pvalues(p_values, "holm")
    return {
        rule.candidate: {"p_one_sided": p, "p_holm": adjusted, **describe(dev[rule.candidate])}
        for rule, p, adjusted in zip(SECONDARY, p_values, corrected, strict=True)
    }


def deflated_sharpe(dev: dict[str, pd.DataFrame], main: pd.DataFrame) -> dict[str, object]:
    """Deflate H1's Sharpe on each window using development-only trial dispersion."""
    trial_sharpes = {
        candidate: float(frame["net_bp"].mean() / frame["net_bp"].std(ddof=1))
        for candidate, frame in dev.items()
    }
    all_sd = float(np.std(list(trial_sharpes.values()), ddof=1))
    signal_sd = float(
        np.std([s for key, s in trial_sharpes.items() if key != STATIC.candidate], ddof=1)
    )
    r = main["net_bp"].to_numpy(dtype=np.float64)
    return {
        "all_logged_rules": statistics().dsr(r, len(trial_sharpes), all_sd),
        "hypothesis_variants_only": statistics().dsr(r, len(trial_sharpes) - 1, signal_sd),
        "dispersion_sample": "development",
    }


def check_known_answers() -> None:
    """Check exact mark/delta boundaries, a missing session and a two-contract hand ledger."""
    dates = ny_at_15(pd.date_range("2020-02-26", periods=5, freq="B"))
    expected = [0.0, 0.25, 0.25, -0.25, -1.0]
    np.testing.assert_array_equal(positions(pd.Series([0.24, 0.25, 0.49, -0.25, -2.0])), expected)
    first, roll, missing, switch, end = dates
    times = pd.DatetimeIndex([first, first, roll, roll, missing, switch, end])
    records = pd.DataFrame(
        {
            "ts": times - pd.to_timedelta([1, 0, 1, 3, 70, 1, 1], unit="min"),
            "session_date": times.tz_convert(NY).date,
            "instrument_id": [1, 1, 1, 2, 1, 2, 2],
            "symbol": ["A", "A", "A", "B", "A", "B", "B"],
            "is_front": [True, True, True, False, True, True, True],
            "close": [100.0, 110.0, 101.0, 200.0, 190.0, 202.0, 204.0],
        }
    ).sort_values("ts", ignore_index=True)
    front, marks = marked_rows(records, dates)
    selection = mark_selection(front, marks)
    require(bool(selection.loc[roll, "roll"]) and missing not in selection.index, "C1 roll clock")
    quotes = selection.join(quote_prices(selection, records["close"].to_numpy(dtype=np.float64)))
    np.testing.assert_equal(quotes.loc[first, "pre_close"], 100.0, "Bar starting at 15:00")
    np.testing.assert_equal(quotes.loc[roll, "post_close"], 200.0, "Incoming roll C1 fallback")
    leg = (quotes["pre_close"] / quotes["post_close"].shift() - 1) * 1e4 / 5
    quotes = quotes.assign(
        cumulative_bp=leg.fillna(0).cumsum(), pre_stress_bp=1.0, post_stress_bp=2.0
    )
    clock = execution_clock(pd.DatetimeIndex([first, roll, end]), pd.DatetimeIndex(quotes.index))
    filled = execution_clock(pd.DatetimeIndex([missing, end]), pd.DatetimeIndex(quotes.index))
    require(filled.iloc[0]["fill_at"] == switch, "Unmarked decision must fill on next mark")
    units = pd.Series([1.0, -1.0], index=clock.index[:2])
    pnl = leg_pnl(clock.iloc[:2], units, quotes, 1.0, 1)
    np.testing.assert_allclose(pnl["gross_bp"], [20, -20 - 2 / 202 * 2_000])
    np.testing.assert_allclose(pnl["desk_charge_bp"], [1, 4])
    np.testing.assert_allclose(pnl["stress_charge_bp"], [2, 7])


def main() -> None:
    """Replay SUP-1, perform the causal audits and write only public study artifacts."""
    check_known_answers()
    windows = verify_extract()
    calendar, decisions = decision_clock(sup1.sessions())
    warmup = ny_at_15(pd.date_range("2003-08-31", "2010-05-31", freq="ME"))
    feature_clock = pd.DatetimeIndex(warmup.append(decisions))
    releases = validate_supply(sup1.supply(), feature_clock)
    panel = features(releases, feature_clock)
    weights = position_path(panel, decisions)
    corrupted_supply = audit_supply(releases, feature_clock, decisions, panel)
    markets = {root: market(root, calendar, decisions) for root in DURATION}
    try:
        cost_table = load(sup1.study_dir() / "desk_cost.toml")
        desk = {root: cost_table[root].order_cost_bp(DECISION_K) for root in DURATION}
    except KeyError, ValueError:
        msg = "The extract cannot supply all registered USD 3k DV01 desk costs"
        raise ValueError(msg) from None
    shared_marks = pd.DatetimeIndex(markets["ZT"].index.intersection(markets["ZN"].index))
    clock = execution_clock(decisions, shared_marks)
    primary = score(H1, weights["private_change"], clock, markets, desk)
    dev_units = float(sample_rows(primary, windows["development"])["position"].abs().mean())
    static = score(STATIC, pd.Series(dev_units, index=decisions), clock, markets, desk)
    gross = score(SECONDARY[-1], weights["gross_change"], clock, markets, desk)
    trials = {H1.candidate: primary, STATIC.candidate: static, SECONDARY[-1].candidate: gross}
    dev_months = sample_rows(primary, windows["development"]).index
    for rule in SECONDARY[:-1]:
        marks = pd.DatetimeIndex(markets[rule.legs[0][0]].index)
        for root, _ in rule.legs[1:]:
            marks = marks.intersection(pd.DatetimeIndex(markets[root].index))
        rule_clock = sample_rows(execution_clock(decisions, marks), windows["development"])
        require(rule.feature is not None, "Secondary rule has no registered feature")
        trials[rule.candidate] = score(rule, weights[rule.feature], rule_clock, markets, desk)
        pd.testing.assert_index_equal(trials[rule.candidate].index, dev_months)

    results = assemble_results(windows, clock, panel, trials)
    results.update(
        study="SUP-1",
        run_id=RUN_ID,
        cost_id="desk-v1",
        stress_cost_id="tick-v1",
        decision_dv01_usd=DV01_USD,
        registration_sha256=sha256((HERE.parent / "README.md").read_bytes()).hexdigest(),
        n_variants_evaluated=1 + len(SECONDARY),
        n_logged_candidate_ids=len(trials),
        data_audit={root: quotes.attrs for root, quotes in markets.items()},
        causality={
            "decision_cuts": len(decisions),
            "unavailable_supply_row_corruptions": corrupted_supply,
            "price_fields_corrupted_per_future_bar_row": len(PRICES),
            "past_marks_signals_and_units_changed": 0,
            "library_truncation_and_purity_check": "passed",
            "known_answer_ledger": "passed",
        },
        monthly=public_months(primary, panel, static, gross),
    )
    results_text = json.dumps(results, indent=2, allow_nan=False) + "\n"
    trials_text = "".join(
        json.dumps(row, allow_nan=False) + "\n" for row in trial_rows(trials, windows)
    )
    (HERE / "results.json").write_text(results_text)
    (HERE / "trials.jsonl").write_text(trials_text)


def assemble_results(
    windows: dict[Sample, tuple[str, str]],
    clock: pd.DataFrame,
    panel: pd.DataFrame,
    trials: dict[str, pd.DataFrame],
) -> dict[str, object]:
    """Apply the registered gates and assemble per-window statistics and diagnostics."""
    development = {
        key: sample_rows(series, windows["development"]) for key, series in trials.items()
    }
    by_sample: dict[str, object] = {}
    gates: dict[str, object] = {}
    failed = []
    for sample, dates in windows.items():
        main = sample_rows(trials[H1.candidate], dates)
        static = sample_rows(trials[STATIC.candidate], dates)
        gross = sample_rows(trials[SECONDARY[-1].candidate], dates)
        flat = main["zt_long_bp"].abs().lt(1)
        by_sample[sample] = {
            "coverage": coverage(clock, trials[H1.candidate], dates),
            "H1": describe(main),
            "benchmarks": {
                "zero": {"mean_bp": 0.0, "h1_minus_zero": performance(main["net_bp"])},
                "static_curve": {**describe(static), "h1_minus": paired_results(main, static)},
                "gross_supply": {**describe(gross), "h1_minus": paired_results(main, gross)},
            },
            "diagnostics": {
                "supply_attribution": source_attribution(panel.loc[main.index]),
                "zt_abs_move_lt_1bp_by_year": {
                    str(y): {"months": len(g), "count": int(g.sum()), "share": float(g.mean())}
                    for y, g in flat.groupby(years(flat))
                },
            },
            "deflated_sharpe": deflated_sharpe(development, main),
        }
        mean = float(main["net_bp"].mean())
        t_stat = hac(main["net_bp"])[2]
        reject = mean <= 0 or (sample == "development" and (t_stat is None or t_stat < 1.5))
        gates[sample] = {
            "status": "reject" if reject else "pass",
            "net_bp_per_month": mean,
            "nw_t": t_stat,
            "threshold": "mean > 0 and NW t >= 1.5" if sample == "development" else "mean > 0",
        }
        failed.append(reject)
    gates["l1_to_l2"] = {
        "status": "not eligible" if any(failed) else "eligible for blind L2",
        "holdout_scored": False,
    }
    return {
        "windows": by_sample,
        "secondary_development": secondary_results(development),
        "diagnostics": {
            "pol1_position_correlation": {
                "value": None,
                "status": "not computable",
                "reason": "EPU is absent from the SUP-1 extract",
            }
        },
        "kill_criteria": gates,
        "verdict": "reject" if any(failed) else "L2 eligible",
    }


if __name__ == "__main__":
    main()
