"""Run the registered VVR-1 development and validation study on its frozen extract."""

import importlib
import json
import math
import sys
from dataclasses import dataclass
from datetime import UTC, date
from hashlib import sha256
from pathlib import Path
from typing import Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import norm

from ustalpha.eval.desk_cost import DECISION_K, load
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import vvr1
from ustalpha.units import spec

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[3]
NY = ZoneInfo("America/New_York")
MINUTE = pd.Timedelta(minutes=1)
DV01_USD = 1000.0 * DECISION_K
DURATION = {"ZF": 4.1, "ZN": 6.3, "ZT": 1.9}
MULTIPLIER = {"ES": 50, "MES": 5, "NQ": 20, "YM": 5, "RTY": 50}
DEVELOPMENT = ("2010-06-07", "2018-12-31")
VALIDATION = ("2019-01-01", "2022-12-31")
MES_START = date(2019, 5, 6)
FIRST_SIGNAL = pd.Period("2011-07", freq="M")
RUN_ID = "codex-r1-20261204"
OHLC = ["open", "high", "low", "close"]
CONTRACT = ["instrument_id", "symbol"]
H1 = "VVR-1/H1/base"
ALWAYS = "VVR-1/B/always-long"
VOL = "VVR-1/B/vol-only"
SECONDARY = {
    "VVR-1/S1/three-index": ("three_index", "ZF"),
    "VVR-1/S2/zscore": ("zscore", "ZF"),
    "VVR-1/S3/one-month": ("one_month", "ZF"),
    "VVR-1/S4/zn": ("h1", "ZN"),
    "VVR-1/S5/zt": ("h1", "ZT"),
}

type FloatArray = npt.NDArray[np.float64]
type Json = bool | int | float | str | list[Json] | dict[str, Json] | None


class Statistics(Protocol):
    """Deterministic methods supplied by the repository's quant-alpha-research toolkit."""

    def nw_t_mean(self, x: FloatArray, lags: int) -> float:
        """Compute the Bartlett HAC t-statistic of the mean."""

    def long_run_var(self, x: FloatArray, lags: int) -> float:
        """Compute the Bartlett long-run variance at the given monthly lag."""

    def adjust_pvalues(self, p: list[float], method: str) -> list[float]:
        """Return multiplicity-adjusted probabilities in input order."""

    def dsr(self, r: FloatArray, n_trials: int, sr_trials_std: float) -> dict[str, float]:
        """Compute deflated Sharpe using the dispersion of per-month trial Sharpes."""


class Performance(TypedDict):
    """Performance of a monthly return series at the registered DV01."""

    bp_per_month: float
    usd_per_month: float
    nw_lag: int
    nw_t: float | None
    nw_t_lag12: float | None
    annualized_sharpe: float | None
    hit_rate: float
    concentration: dict[str, Json]


class MonthlyRow(TypedDict):
    """Public month row with positions and return-derived numbers."""

    month: str
    decision_ts: str
    fill_date: str
    signal_sign_or_clipped_z: float
    target_w: float
    mean_marked_w: float
    gross_bp: float
    net_bp: float
    stress_bp: float


class Result(TypedDict):
    """Statistics and position coverage for one candidate-window evaluation."""

    months: int
    calendar_months: int
    excluded_months: list[dict[str, str]]
    mean_abs_w: float
    long_share: float
    short_share: float
    flat_share: float
    net: Performance
    gross: Performance
    stress: Performance
    by_year: dict[str, dict[str, int | float]]
    monthly: list[MonthlyRow]


class Trial(TypedDict):
    """One scalar in the structured trial log."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Session dates and scheduled month-end decision times, local dates and UTC instants."""

    days: pd.DatetimeIndex
    decisions: pd.Series


@dataclass(frozen=True, slots=True, kw_only=True)
class TreasuryMarket:
    """C1 day marks and same-contract returns, with a one-order stress for each roll leg."""

    marks: pd.DataFrame
    fills: pd.Series
    returns: pd.DataFrame
    coverage: dict[str, Json]


def _require(condition: bool | np.bool_, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _ny_mark(dates: pd.DatetimeIndex) -> pd.DatetimeIndex:
    return (dates + pd.Timedelta(hours=15)).tz_localize(NY).tz_convert(UTC)


def _calendar(sessions: pd.DataFrame) -> Calendar:
    days = pd.DatetimeIndex(pd.to_datetime(sessions["session_date"])).sort_values()
    _require(days.is_unique and not days.hasnans, "Duplicate or missing extract session dates")
    months = days.to_period("M")
    last = days.to_series(index=months).groupby(level=0).max()
    expected = pd.period_range(DEVELOPMENT[0], VALIDATION[1], freq="M")
    _require(last.index.equals(expected), "The extract is missing or adds a calendar month")
    _require(
        days[0].date().isoformat() == DEVELOPMENT[0] and days[-1].date() <= date(2022, 12, 31),
        "Sessions extend outside the registered extract",
    )
    decisions = pd.Series(_ny_mark(pd.DatetimeIndex(last)), index=expected, name="decision_ts")
    return Calendar(days=days, decisions=decisions)


def _check_equity(table: pd.DataFrame, root: str) -> None:
    _require(
        table["session_date"].is_unique and table["available_at"].is_monotonic_increasing,
        f"{root} has ambiguous equity-session timing",
    )
    _require(
        isinstance(table["available_at"].dtype, pd.DatetimeTZDtype)
        and str(table["available_at"].dt.tz) == "UTC"
        and table["available_at"].lt(pd.Timestamp("2023-01-01", tz=UTC)).all(),
        f"{root} equity availability is outside the UTC extract",
    )
    for price, clock in (("close", "mark_ts"), ("prev_close", "prev_mark_ts")):
        valid = table[price].notna()
        _require(
            np.isfinite(table.loc[valid, price]).all()
            and table.loc[valid, price].gt(0).all()
            and (table.loc[valid, clock] + MINUTE).le(table.loc[valid, "available_at"]).all(),
            f"{root} has invalid or late {price} observations",
        )
    both = table["close"].notna() & table["prev_close"].notna()
    _require(
        table.loc[both, "prev_mark_ts"].lt(table.loc[both, "mark_ts"]).all()
        and table.loc[both, "prev_session_date"].lt(table.loc[both, "session_date"]).all(),
        f"{root} equity return endpoints are out of order",
    )
    _require(
        table["contract_multiplier"].eq(MULTIPLIER[root]).all()
        and table["volume_contracts"].dropna().gt(0).all(),
        f"{root} has invalid volume units",
    )


def _daily_inputs(table: pd.DataFrame) -> pd.DataFrame:
    # Both closes in each extract row are for that row's front symbol, including on switch days.
    return table.set_index("session_date").assign(
        log_return=np.log(table["close"].to_numpy() / table["prev_close"].to_numpy()),
        dollar_volume_usd=(
            table["volume_contracts"] * table["close"] * table["contract_multiplier"]
        ).to_numpy(dtype=float),
    )


def _month_bins(rows: pd.DataFrame, decisions: pd.Series) -> npt.NDArray[np.intp]:
    # The first decision strictly after availability gets the row, including prior month-end rows.
    return pd.DatetimeIndex(decisions).searchsorted(rows["available_at"], side="right")


def _monthly_inputs(rows: pd.DataFrame, decisions: pd.Series) -> pd.DataFrame:
    bins = _month_bins(rows, decisions)
    vol = rows["dollar_volume_usd"]
    absolute = rows["log_return"].abs().where(vol.notna())
    features = pd.DataFrame(
        {"absolute": absolute, "dollar_volume_usd": vol.where(absolute.notna())},
        index=rows.index,
    ).groupby(bins)
    result = features.mean().reindex(range(len(decisions))).set_axis(decisions.index)
    return result.assign(
        n_pairs=features["absolute"]
        .count()
        .reindex(
            range(len(decisions)),
            fill_value=0,
        )
        .to_numpy()
    )


def _equity_features(
    equity: dict[str, pd.DataFrame],
    decisions: pd.Series,
) -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    daily = {root: _daily_inputs(rows) for root, rows in equity.items()}
    es = daily["ES"]
    mes = daily.pop("MES").reindex(es.index)
    _require(
        mes["available_at"].dropna().le(es.loc[mes["available_at"].notna(), "available_at"]).all(),
        "MES has a later availability clock than the matched ES row",
    )
    mes_usd = mes["dollar_volume_usd"].where(es.index >= MES_START, 0.0)
    daily["ES"] = es.assign(dollar_volume_usd=es["dollar_volume_usd"] + mes_usd)
    monthly = {root: _monthly_inputs(rows, decisions) for root, rows in daily.items()}
    # June 2010 is partial and cannot be a year-on-year baseline.
    full_month = decisions.index >= pd.Period("2010-07", freq="M")
    abs_es = monthly["ES"]["absolute"].where(full_month)
    volume_es = monthly["ES"]["dollar_volume_usd"].where(full_month)
    log_vvr = cast(pd.Series, np.log(abs_es / volume_es))
    log_vol = np.log(abs_es)
    log_volume = np.log(volume_es)
    per_root = {
        root: frame["absolute"].where(full_month) / frame["dollar_volume_usd"]
        for root, frame in monthly.items()
    }
    core = pd.DataFrame({root: per_root[root] for root in ("ES", "NQ", "YM")})
    complete = core.notna().all(axis=1)
    basket = (core.assign(RTY=per_root["RTY"]) if "RTY" in per_root else core).mean(axis=1)
    log_basket = cast(pd.Series, np.log(basket.where(complete)))

    # The diagnostic uses only the available 15:59 same-contract ES return links.
    es_log = es["log_return"].groupby(_month_bins(es, decisions)).sum(min_count=1)
    es_log = es_log.reindex(range(len(decisions))).set_axis(decisions.index).where(full_month)
    xmom_proxy = np.sign(es_log.rolling(12, min_periods=12).sum())
    return pd.DataFrame(
        {
            "h1_signal": log_vvr.diff(12),
            "vol_signal": log_vol.diff(12),
            "volume_contribution": -log_volume.diff(12),
            "three_index_signal": log_basket.diff(12),
            "xmom_proxy_sign": xmom_proxy,
        },
        index=decisions.index,
    ), monthly


def _targets(features: pd.DataFrame) -> pd.DataFrame:
    main = np.sign(features["h1_signal"])
    # Standard z score using only earlier signals for both the centre and sample scale.
    past = features["h1_signal"].shift(1).expanding(min_periods=24)
    sd = past.std(ddof=1)
    z = (features["h1_signal"] - past.mean()) / sd.where(sd.gt(0))
    tranche_h1 = main.fillna(0).rolling(12, min_periods=1).sum() / 12
    vol_sign = np.sign(features["vol_signal"])
    three_sign = np.sign(features["three_index_signal"])
    z = z.clip(-1, 1)
    return pd.DataFrame(
        {
            "h1": tranche_h1.where(main.notna()),
            "always_long": pd.Series(1.0, index=main.index).where(main.notna()),
            "vol_only": (vol_sign.fillna(0).rolling(12, min_periods=1).sum() / 12).where(
                vol_sign.notna()
            ),
            "three_index": (three_sign.fillna(0).rolling(12, min_periods=1).sum() / 12).where(
                three_sign.notna()
            ),
            "zscore": (z.fillna(0).rolling(12, min_periods=1).sum() / 12).where(z.notna()),
            "one_month": main,
            "clipped_z": z,
        }
    )


def _c1_candidates(bars: pd.DataFrame) -> pd.DataFrame:
    ts = pd.DatetimeIndex(bars["ts"])
    _require(
        str(ts.tz) == "UTC" and ts.is_monotonic_increasing and not ts.hasnans,
        "Treasury bars must have sorted UTC minute starts",
    )
    _require(bars.index.equals(pd.RangeIndex(len(bars))), "Expected positional bar indices")
    local = ts.tz_convert(NY)
    eligible = local.hour == 14
    candidates = bars.loc[eligible, ["ts", "session_date", *CONTRACT, "is_front"]]
    candidates = candidates.assign(
        day=pd.to_datetime(candidates["session_date"]),
        bar_row=candidates.index.to_numpy(),
    )
    _require(
        np.array_equal(
            candidates["day"].to_numpy(dtype="datetime64[ns]"),
            local[eligible].tz_localize(None).normalize().to_numpy(dtype="datetime64[ns]"),
        ),
        "A candidate mark falls outside its Treasury session",
    )
    _require(
        not candidates.duplicated(["ts", *CONTRACT]).any()
        and not candidates["is_front"].isna().any(),
        "Duplicate Treasury marks or missing front flags",
    )
    return candidates.drop_duplicates(["day", *CONTRACT], keep="last")


def _roll_legs(
    front: pd.DataFrame,
    candidates: pd.DataFrame,
    reference: pd.DataFrame,
) -> pd.DataFrame:
    ref = reference.rename(columns={"front_id": "instrument_id", "front_symbol": "symbol"})
    ref = ref.assign(day=pd.to_datetime(ref["session_date"])).set_index("day").sort_index()
    _require(ref.index.is_unique, "Ambiguous dated Treasury front")
    expected = ref.reindex(front.index)[CONTRACT]
    _require(front[CONTRACT].eq(expected).all().all(), "Front marks disagree with the roll map")
    changed = ref[CONTRACT].ne(ref[CONTRACT].shift()).any(axis=1)
    switches = ref.loc[changed, CONTRACT].iloc[1:].reset_index()
    anchors = front.index.searchsorted(switches["day"], side="left") - 1
    _require(bool((anchors >= 0).all()), "An extract roll has no preceding front mark")
    next_keys = switches.assign(day=front.index.take(anchors))
    legs = next_keys.merge(candidates, on=["day", *CONTRACT], how="left", validate="one_to_one")
    _require(legs["bar_row"].notna().all(), "An incoming contract has no C1 roll mark")
    _require(legs["day"].is_unique, "Two roll switches share a single C1 anchor")
    return legs.set_index("day")


def _tick_points(marks: pd.DataFrame, definitions: pd.DataFrame) -> pd.Series:
    match = marks.reset_index().merge(definitions, on=CONTRACT, how="left")
    qualified = match.loc[
        match["day"].ge(match["first_seen"].dt.normalize())
        & match["day"].le(match["last_seen"].dt.normalize())
    ].set_index("day")
    _require(qualified.index.is_unique, "Dated contract matches two tick definitions")
    ticks = qualified["min_price_increment"].reindex(marks.index)
    _require(ticks.gt(0).all() and np.isfinite(ticks).all(), "Missing dated contract tick")
    return ticks


def _mark_schedule(
    bars: pd.DataFrame,
    reference: pd.DataFrame,
    definitions: pd.DataFrame,
    calendar: Calendar,
) -> pd.DataFrame:
    candidates = _c1_candidates(bars)
    front = candidates.loc[candidates["is_front"]].set_index("day").sort_index()
    _require(front.index.is_unique and len(front) > 1, "Invalid C1 front mark schedule")
    _require(front.index.isin(calendar.days).all(), "A C1 mark is outside the extract calendar")
    legs = _roll_legs(front, candidates, reference).reindex(front.index)
    has_roll = legs["bar_row"].notna()
    after_roll = legs[["bar_row", "ts", *CONTRACT]].where(has_roll, front)
    for key in CONTRACT:
        _require(
            front[key].iloc[1:].eq(after_roll[key].shift().iloc[1:]).all(),
            "A Treasury return would cross contracts",
        )
    return pd.DataFrame(
        {
            "mark_ts": _ny_mark(pd.DatetimeIndex(front.index)),
            "front_bar_ts": front["ts"],
            "before_mark_row": front["bar_row"],
            "after_mark_row": after_roll["bar_row"].astype(int),
            "before_tick_points": _tick_points(front, definitions),
            "after_tick_points": _tick_points(after_roll, definitions),
            "roll": has_roll,
        },
        index=front.index,
    )


def _fill_days(marks: pd.DataFrame, decisions: pd.Series) -> pd.Series:
    ix = pd.DatetimeIndex(marks["mark_ts"]).searchsorted(decisions, side="left")
    kept = ix < len(marks)
    scheduled = pd.Series(pd.NaT, index=decisions.index, dtype="datetime64[ns]")
    scheduled.loc[kept] = marks.index.take(ix[kept]).to_numpy(dtype="datetime64[ns]")
    _require(scheduled.dropna().is_unique, "Decisions share a delayed Treasury fill")
    return scheduled


def _market_returns(
    marks: pd.DataFrame,
    close: FloatArray,
    duration: float,
    point_usd: float,
) -> pd.DataFrame:
    before = close[marks["before_mark_row"].to_numpy(dtype=int)]
    after = close[marks["after_mark_row"].to_numpy(dtype=int)]
    _require(
        bool(
            np.isfinite(before).all()
            and np.isfinite(after).all()
            and (before > 0).all()
            and (after > 0).all()
        ),
        "Invalid Treasury C1 prices",
    )
    scale = 10_000 / duration
    return_bp = np.r_[0.0, (before[1:] / after[:-1] - 1) * scale]
    # One tick and USD 2.50 round trip, charged half per native contract order.
    fee_points = 2.50 / point_usd
    return pd.DataFrame(
        {
            "return_bp": return_bp,
            "old_contract_stress_bp": (marks["before_tick_points"] + fee_points)
            * scale
            / (2 * before),
            "held_contract_stress_bp": (marks["after_tick_points"] + fee_points)
            * scale
            / (2 * after),
        },
        index=marks.index,
    )


def _replay(
    returns: pd.DataFrame,
    rolls: pd.Series,
    fills: pd.Series,
    targets: pd.Series,
    order_bp: float,
) -> pd.DataFrame:
    active = targets.dropna()
    dates = fills.reindex(active.index)
    _require(not dates.isna().any(), "A required target has no mark before the extract ends")
    scheduled = active.set_axis(pd.DatetimeIndex(dates))
    after = scheduled.reindex(returns.index).ffill().fillna(0.0)
    before = after.shift(fill_value=0.0)
    change = (after - before).abs()
    rolled = before.abs().where(rolls, 0)
    gross_bp = before * returns["return_bp"]
    # Roll carried inventory first. A coincident target change trades the new contract.
    desk_bp = (change + 2 * rolled) * order_bp
    stress_bp = (
        rolled * returns["old_contract_stress_bp"]
        + (rolled + change) * returns["held_contract_stress_bp"]
    )
    _require(desk_bp.ge(0).all() and stress_bp.ge(0).all(), "Invalid booking of execution costs")
    return pd.DataFrame(
        {
            "before_w": before,
            "after_w": after,
            "gross_bp": gross_bp,
            "net_bp": gross_bp - desk_bp,
            "stress_bp": gross_bp - stress_bp,
        }
    )


def _market(
    root: str,
    bars: pd.DataFrame,
    reference: pd.DataFrame,
    definitions: pd.DataFrame,
    calendar: Calendar,
) -> TreasuryMarket:
    ts = pd.DatetimeIndex(bars["ts"])
    _require(ts[-1] < pd.Timestamp("2023-01-01", tz=UTC), "Treasury observation inside holdout")
    marks = _mark_schedule(bars, reference, definitions, calendar)
    fills = _fill_days(marks, calendar.decisions)
    nominal = calendar.decisions.dt.tz_convert(NY).dt.tz_localize(None).dt.normalize()
    delayed = fills.ne(nominal)
    coverage: dict[str, Json] = {
        "input_bars": len(bars),
        "marked_sessions": len(marks),
        "unmarked_sessions": len(calendar.days) - len(marks),
        "front_fallback_marks": int(marks["front_bar_ts"].dt.minute.ne(59).sum()),
        "rolls": int(marks["roll"].sum()),
        "delayed_decisions": {
            str(month): cast(
                Json,
                {
                    "scheduled": nominal.loc[month].date().isoformat(),
                    "filled": stamp.date().isoformat() if pd.notna(stamp) else None,
                },
            )
            for month, stamp in fills.loc[delayed].items()
        },
    }
    returns = _market_returns(
        marks, bars["close"].to_numpy(dtype=float), DURATION[root], spec(root).point_usd
    )
    return TreasuryMarket(marks=marks, fills=fills, returns=returns, coverage=coverage)


def _same_past(expected: pd.DataFrame, actual: pd.DataFrame, cutoff: object) -> None:
    if not expected.equals(actual):
        message = f"Future input perturbation changed a past result at {cutoff}"
        raise AssertionError(message)


def _equity_audit(
    equity: dict[str, pd.DataFrame],
    decisions: pd.Series,
    features: pd.DataFrame,
    targets: pd.DataFrame,
) -> dict[str, Json]:
    elastic = ["close", "prev_close", "volume_contracts", "contract_multiplier"]
    changes = {
        root: rows[elastic].astype(float).fillna(19.0) * 2.7 + np.arange(1, len(elastic) + 1)
        for root, rows in equity.items()
    }
    count = 0
    # The shared check also tests purity and truncation of the monthly target function.
    assert_causal(_targets, features.set_axis(pd.DatetimeIndex(decisions)))
    for month, cutoff in decisions.items():
        changed = {}
        for root, original in equity.items():
            future = original["available_at"].gt(cutoff)
            count += int(future.sum())
            changed[root] = original.assign(
                **{
                    column: original[column].astype(float).where(~future, changes[root][column])
                    for column in elastic
                }
            )
        past, _ = _equity_features(changed, decisions.loc[:month])
        _same_past(features.loc[:month], past, cutoff)
        _same_past(targets.loc[:month], _targets(past), cutoff)
    return {"cutoffs": len(decisions), "future_equity_rows_perturbed_across_cutoffs": count}


def _treasury_audit(
    bars: pd.DataFrame,
    market: TreasuryMarket,
    root: str,
    decisions: pd.Series,
    targets: pd.Series,
) -> dict[str, Json]:
    # Eligible row indices depend on clock and frozen contract flags only. Perturb every OHLC cell
    # beyond each cutoff in a shadow of the raw tape, then gather the C1 prices from that shadow.
    # Move the cutoff forward by restoring newly known rows. Each suffix remains fully perturbed.
    ts = pd.DatetimeIndex(bars["ts"])
    original = bars[OHLC].to_numpy(dtype=float)
    shadow = original * 1.37 + 17.0
    duration, point_usd = DURATION[root], spec(root).point_usd
    # Zero desk charge suffices for this separate causal check; holdings are independent of costs.
    baseline = _replay(market.returns, market.marks["roll"], market.fills, targets, 0.0)
    count = previous = 0
    for cutoff in decisions:
        boundary = int(ts.searchsorted(cutoff - MINUTE, side="right"))
        count += len(bars) - boundary
        shadow[previous:boundary] = original[previous:boundary]
        previous = boundary
        adjusted = _market_returns(market.marks, shadow[:, 3], duration, point_usd)
        replay = _replay(adjusted, market.marks["roll"], market.fills, targets, 0.0)
        past = market.marks["mark_ts"].le(cutoff)
        _same_past(baseline.loc[past], replay.loc[past], cutoff)
    return {
        "cutoffs": len(decisions),
        "future_treasury_bar_rows_perturbed_across_cutoffs": count,
        "future_treasury_ohlc_cells_perturbed_across_cutoffs": count * len(OHLC),
    }


def _known_answers() -> None:
    # A synthetic old contract goes 100 -> 101. On the roll mark the new is 200, then 202.
    # The roll gap is unrelated to P&L. One position change coincides with the roll.
    days = pd.DatetimeIndex(["2018-12-28", "2018-12-31", "2019-01-02"])
    marks = pd.DataFrame(
        {
            "mark_ts": _ny_mark(days),
            "before_mark_row": [0, 1, 3],
            "after_mark_row": [0, 2, 3],
            "before_tick_points": [0.01, 0.01, 0.025],
            "after_tick_points": [0.01, 0.025, 0.025],
            "roll": [False, True, False],
        },
        index=days,
    )
    returns = _market_returns(marks, np.array([100.0, 101.0, 200.0, 202.0]), 2.0, 1000.0)
    active = pd.Series([1.0, -0.5], index=days[:2])
    fills = pd.Series(days[:2], index=days[:2])
    replay = _replay(returns, marks["roll"], fills, active, 0.2)
    np.testing.assert_allclose(replay["gross_bp"], [0, 50, -25])
    np.testing.assert_allclose(replay["net_bp"], [-0.2, 49.3, -25])
    stress_expected = [0.3125, 31.25 / 101 + 2.5 * 68.75 / 200, 0]
    np.testing.assert_allclose(replay["gross_bp"] - replay["stress_bp"], stress_expected)
    # At 15:00 the minute starting precisely there is ineligible. The 14:57 close is the fallback.
    ts = pd.DatetimeIndex(["2018-12-31T19:57:00Z", "2018-12-31T20:00:00Z"])
    tiny = pd.DataFrame(
        {
            "ts": ts,
            "session_date": [days[1].date()] * 2,
            "instrument_id": [10, 10],
            "symbol": ["ZFH9", "ZFH9"],
            "is_front": [True, True],
        }
    )
    _require(_c1_candidates(tiny)["bar_row"].tolist() == [0], "C1 cutoff fixture failed")
    delayed = _fill_days(marks, pd.Series(_ny_mark(pd.DatetimeIndex(["2019-01-01"]))))
    _require(delayed.iloc[0] == days[2], "Missing C1 mark did not delay a synthetic fill")
    later = _ny_mark(pd.DatetimeIndex(["2018-12-31", "2019-01-31"]))
    avail = pd.DataFrame({"available_at": [later[0] - MINUTE, later[0], later[0] + 2 * MINUTE]})
    np.testing.assert_array_equal(_month_bins(avail, pd.Series(later)), [0, 1, 1])
    periods = pd.period_range("2011-07", periods=25, freq="M")
    prior = np.arange(24, dtype=float) / 25
    current = float(prior.mean() + 0.5 * prior.std(ddof=1))
    feature = pd.DataFrame(
        {
            "h1_signal": np.r_[prior, current],
            "vol_signal": 1.0,
            "three_index_signal": 1.0,
        },
        index=periods,
    )
    weights = _targets(feature)
    _require(weights["zscore"].first_valid_index() == periods[-1], "S2 warm-up fixture failed")
    np.testing.assert_allclose(weights["h1"].iloc[[0, 1, 11, 12]], [0, 1 / 12, 11 / 12, 1])
    np.testing.assert_allclose(weights["zscore"].iloc[-1], 0.5 / 12)
    single_tranche = feature.assign(h1_signal=np.r_[1.0, np.zeros(24)])
    np.testing.assert_allclose(
        _targets(single_tranche)["h1"].iloc[[0, 11, 12]], [1 / 12, 1 / 12, 0]
    )


def _lag(n: int) -> int:
    rule_of_thumb = math.floor(4 * math.pow(n / 100, 2 / 9))
    return max(rule_of_thumb, 2)


def _finite(value: float) -> float | None:
    return float(value) if math.isfinite(value) else None


def _nw_monthly(series: pd.Series, lags: int, stats: Statistics) -> float:
    values = series.to_numpy(dtype=float)
    if np.isfinite(values).all():
        return stats.nw_t_mean(values, lags)
    # Keep elapsed calendar lags in leave-one-year-out calculations. A deleted observation
    # contributes zero to the demeaned score, and the denominator is the retained count.
    observed = np.isfinite(values)
    sample = values[observed]
    if len(sample) < 3:
        return math.nan
    mean = float(sample.mean())
    residuals = np.where(observed, values - mean, 0)
    lrv = stats.long_run_var(residuals, lags) * len(values) / len(sample)
    return mean / math.sqrt(lrv / len(sample)) if lrv > 0 else math.nan


def _concentration(series: pd.Series, stats: Statistics) -> dict[str, Json]:
    best, worst = cast(pd.Period, series.idxmax()), cast(pd.Period, series.idxmin())
    years = pd.PeriodIndex(series.index, freq="M").year
    leave_year = {str(year): series.where(years != year) for year in sorted(set(years))}
    standard = {
        year: _finite(_nw_monthly(left, _lag(int(left.count())), stats))
        for year, left in leave_year.items()
    }
    lag12 = {year: _finite(_nw_monthly(left, 12, stats)) for year, left in leave_year.items()}
    regular = [value for value in standard.values() if value is not None]
    long = [value for value in lag12.values() if value is not None]
    return {
        "best_month": str(best),
        "best_bp": float(series.loc[str(best)]),
        "mean_without_best_bp": float(series.drop(best).mean()),
        "worst_month": str(worst),
        "worst_bp": float(series.loc[str(worst)]),
        "mean_without_worst_bp": float(series.drop(worst).mean()),
        "leave_one_year_out_nw_t": dict(standard),
        "leave_one_year_out_nw_t_range": [min(regular), max(regular)] if regular else None,
        "leave_one_year_out_nw_t_lag12": dict(lag12),
        "leave_one_year_out_nw_t_lag12_range": [min(long), max(long)] if long else None,
    }


def _performance(series: pd.Series, stats: Statistics) -> Performance:
    _require(bool(np.isfinite(series).all()), "Non-finite return in a scored month")
    mean = float(series.mean())
    sd = float(series.std(ddof=1))
    lag = _lag(len(series))
    return {
        "bp_per_month": mean,
        "usd_per_month": mean * DV01_USD,
        "nw_lag": lag,
        "nw_t": _finite(_nw_monthly(series, lag, stats)),
        "nw_t_lag12": _finite(_nw_monthly(series, 12, stats)),
        "annualized_sharpe": mean / sd * math.sqrt(12) if sd > 0 else None,
        "hit_rate": float(series.gt(0).mean()),
        "concentration": _concentration(series, stats),
    }


def _monthly_book(
    market: TreasuryMarket,
    targets: pd.Series,
    order_bp: float,
    end: str,
) -> pd.DataFrame:
    daily = _replay(
        market.returns.loc[:end],
        market.marks.loc[:end, "roll"],
        market.fills,
        targets.loc[: pd.Period(end, freq="M")],
        order_bp,
    )
    monthly = daily.groupby(pd.DatetimeIndex(daily.index).to_period("M")).agg(
        gross_bp=("gross_bp", "sum"),
        net_bp=("net_bp", "sum"),
        stress_bp=("stress_bp", "sum"),
        mean_marked_w=("before_w", "mean"),
    )
    return monthly.assign(target_w=targets.reindex(monthly.index))


def _score(
    monthly: pd.DataFrame,
    window: tuple[str, str],
    *,
    first: pd.Period,
    calendar: Calendar,
    market: TreasuryMarket,
    choice: pd.Series,
    stats: Statistics,
) -> Result:
    months = pd.period_range(*window, freq="M")
    excluded = months[months < first]
    eligible = months[months >= first]
    data = monthly.loc[eligible]
    _require(
        len(months) == len(data) + len(excluded) and data["target_w"].notna().all(),
        "A calendar month was unscored without a declared reason",
    )
    by_year = {
        str(year): {
            "months": len(group),
            "gross_bp_per_month": float(group["gross_bp"].mean()),
            "net_bp_per_month": float(group["net_bp"].mean()),
            "stress_bp_per_month": float(group["stress_bp"].mean()),
        }
        for year, group in data.groupby(eligible.year)
    }
    numeric = data[["target_w", "mean_marked_w", "gross_bp", "net_bp", "stress_bp"]]
    rows: list[MonthlyRow] = [
        {
            "month": str(month),
            "decision_ts": calendar.decisions.loc[str(month)].isoformat(),
            "fill_date": market.fills.loc[str(month)].date().isoformat(),
            "signal_sign_or_clipped_z": float(choice.loc[str(month)]),
            "target_w": float(target_w),
            "mean_marked_w": float(mean_marked_w),
            "gross_bp": float(gross_bp),
            "net_bp": float(net_bp),
            "stress_bp": float(stress_bp),
        }
        for month, (target_w, mean_marked_w, gross_bp, net_bp, stress_bp) in zip(
            eligible, numeric.to_numpy(dtype=float), strict=True
        )
    ]
    w = data["target_w"]
    return {
        "calendar_months": len(months),
        "months": len(data),
        "excluded_months": [
            {"month": str(month), "reason": "insufficient causal lookback"} for month in excluded
        ],
        "mean_abs_w": float(w.abs().mean()),
        "long_share": float(w.gt(0).mean()),
        "short_share": float(w.lt(0).mean()),
        "flat_share": float(w.eq(0).mean()),
        "net": _performance(data["net_bp"], stats),
        "gross": _performance(data["gross_bp"], stats),
        "stress": _performance(data["stress_bp"], stats),
        "by_year": by_year,
        "monthly": rows,
    }


def _report_diagnostics(
    features: pd.DataFrame,
    targets: pd.DataFrame,
    results: dict[str, dict[str, Result]],
    stats: Statistics,
) -> dict[str, Json]:
    diagnostics: dict[str, Json] = {}
    for sample, base in results[H1].items():
        left = base["monthly"]
        right = results[VOL][sample]["monthly"]
        months = pd.PeriodIndex([row["month"] for row in left], freq="M")
        _require(
            [row["month"] for row in left] == [row["month"] for row in right],
            "Volatility benchmark does not align with H1 by calendar month",
        )
        net = pd.Series([row["net_bp"] for row in left], index=months, dtype=float)
        difference = net - np.asarray([row["net_bp"] for row in right], dtype=float)
        used = features.loc[months]
        same = np.sign(used["vol_signal"]).eq(np.sign(used["volume_contribution"]))
        components = used["vol_signal"].ne(0) & used["volume_contribution"].ne(0)
        _require(bool(used.notna().all().all()), "Missing feature in scored diagnostics")
        diagnostics[sample] = {
            "h1_minus_vol_only_net": cast(Json, _performance(difference, stats)),
            "h1_minus_vol_only_net_bp_per_month_by_year": {
                str(year): float(group.mean()) for year, group in difference.groupby(months.year)
            },
            "h1_xmom_es_sign_proxy_correlation": _finite(
                float(targets.loc[months, "h1"].corr(used["xmom_proxy_sign"]))
            ),
            "xmom_proxy_months": len(used),
            "opposing_raw_changes_same_signed_contributions_months": int((same & components).sum()),
            "same_signed_contributions_share": float((same & components).mean()),
            "same_raw_changes_share": float((~same & components).mean()),
            "zero_component_months": int((~components).sum()),
        }
    return diagnostics


def _secondary_inference(
    results: dict[str, dict[str, Result]], stats: Statistics
) -> dict[str, Json]:
    inference = {}
    for label in ("nw_t", "nw_t_lag12"):
        t_values = [results[candidate]["development"]["net"][label] for candidate in SECONDARY]
        p_values = [float(norm.sf(t)) if t is not None else 1.0 for t in t_values]
        holm = stats.adjust_pvalues(p_values, "holm")
        columns = {
            candidate: {"one_sided_p": p, "holm_p": adj}
            for candidate, p, adj in zip(SECONDARY, p_values, holm, strict=True)
        }
        inference[label] = columns
    return cast(dict[str, Json], inference)


def _dsr(results: dict[str, dict[str, Result]], stats: Statistics) -> dict[str, Json]:
    panel = pd.DataFrame(
        {
            candidate: pd.Series(
                {row["month"]: row["net_bp"] for row in record["development"]["monthly"]},
                dtype=float,
            )
            for candidate, record in results.items()
        }
    ).dropna()
    common_sr = panel.mean() / panel.std(ddof=1)
    selection = [H1, *SECONDARY]
    output: dict[str, Json] = {
        "dispersion_first_month": str(panel.index.min()),
        "dispersion_last_month": str(panel.index.max()),
    }
    for label, candidates in (
        ("all_evaluated_rules", list(results)),
        ("hypotheses_excluding_benchmarks", selection),
    ):
        sd = float(common_sr.loc[candidates].std(ddof=1))
        scores = {
            candidate: {
                sample: _dsr_score(result, stats, len(candidates), sd)
                for sample, result in windows.items()
            }
            for candidate, windows in results.items()
            if candidate in candidates
        }
        output[label] = {
            "distinct_rules": len(candidates),
            "development_sharpe_sd": sd,
            "scores": cast(Json, scores),
        }
    return output


def _dsr_score(result: Result, stats: Statistics, trials: int, sd: float) -> dict[str, Json]:
    net = np.asarray([row["net_bp"] for row in result["monthly"]], dtype=float)
    info = stats.dsr(net, trials, sd)
    return {
        "probability": _finite(info["dsr"]),
        "reference_monthly_sharpe": _finite(info["sr0"]),
        "months": result["months"],
    }


def _gates(results: dict[str, dict[str, Result]]) -> dict[str, Json]:
    dev, val = (results[H1][key]["net"] for key in ("development", "validation"))
    t, t12 = dev["nw_t"], dev["nw_t_lag12"]
    first = dev["bp_per_month"] > 0 and t is not None and t >= 1.5 and t12 is not None and t12 >= 1
    second = val["bp_per_month"] > 0
    return {
        "development": {
            "status": "pass" if first else "reject",
            "net_bp_per_month": dev["bp_per_month"],
            "nw_t": t,
            "nw_t_lag12": t12,
            "required": "net > 0, automatic-lag t >= 1.5, lag-12 t >= 1.0",
        },
        "validation": {
            "status": "pass" if second else "reject",
            "net_bp_per_month": val["bp_per_month"],
            "required": "net > 0",
        },
        "l1_to_l2": {
            "status": "eligible_for_blind_replication" if first and second else "not_triggered",
            "holdout": "unrun",
            "tail1_merge": "conditional_on_both_passing",
        },
        "verdict": "eligible_for_blind_replication" if first and second else "rejected",
    }


def _equity_coverage(
    equity: dict[str, pd.DataFrame],
    monthly: dict[str, pd.DataFrame],
    decisions: pd.Series,
) -> dict[str, Json]:
    es = equity["ES"]
    mes = equity["MES"].set_index("session_date").reindex(es["session_date"])
    not_usable_mes = mes["close"].isna() | mes["volume_contracts"].isna()
    es_pairs = es["close"].notna() & es["prev_close"].notna() & es["volume_contracts"].notna()
    es_without_mes = es_pairs & es["session_date"].ge(MES_START) & not_usable_mes.to_numpy()
    covered: dict[str, Json] = {}
    for root, table in equity.items():
        details: dict[str, Json] = {
            "session_rows": len(table),
            "same_contract_close_pairs": int(
                (table["close"].notna() & table["prev_close"].notna()).sum()
            ),
            "shortened_session_flags": int(table["holiday_shortened"].sum()),
            "current_fallbacks": int(table["used_fallback"].sum()),
            "previous_fallbacks": int(table["prev_used_fallback"].sum()),
            "rows_available_after_last_decision": int(
                table["available_at"].gt(decisions.iloc[-1]).sum()
            ),
        }
        if root in monthly:
            pairs = monthly[root]["n_pairs"]
            span = pairs.iloc[1:].loc[pairs.iloc[1:].gt(0)]
            details["decision_input_pairs"] = int(pairs.sum())
            details["min_pairs_in_covered_full_month"] = int(span.min())
            details["first_full_month_with_pairs"] = str(span.index[0])
        covered[root] = details
    covered["es_pairs_without_usable_post_launch_mes"] = [
        day.isoformat() for day in es.loc[es_without_mes, "session_date"]
    ]
    return covered


def _evaluate(
    weights: pd.DataFrame,
    features: pd.DataFrame,
    *,
    markets: dict[str, TreasuryMarket],
    calendar: Calendar,
    desk_order_bp: dict[str, float],
    stats: Statistics,
) -> dict[str, dict[str, Result]]:
    configuration = {
        H1: ("h1", "ZF"),
        ALWAYS: ("always_long", "ZF"),
        VOL: ("vol_only", "ZF"),
        **SECONDARY,
    }
    indicators = {
        "h1": np.sign(features["h1_signal"]),
        "always_long": weights["always_long"],
        "vol_only": np.sign(features["vol_signal"]),
        "three_index": np.sign(features["three_index_signal"]),
        "zscore": weights["clipped_z"],
        "one_month": np.sign(features["h1_signal"]),
    }
    results: dict[str, dict[str, Result]] = {}
    for candidate, (weight, root) in configuration.items():
        windows = {"development": DEVELOPMENT}
        if candidate not in SECONDARY:
            windows["validation"] = VALIDATION
        market = markets[root]
        end = VALIDATION[1] if "validation" in windows else DEVELOPMENT[1]
        monthly = _monthly_book(market, weights[weight], desk_order_bp[root], end)
        first = FIRST_SIGNAL + 24 if weight == "zscore" else FIRST_SIGNAL
        results[candidate] = {
            sample: _score(
                monthly,
                window,
                first=first,
                calendar=calendar,
                market=market,
                choice=indicators[weight],
                stats=stats,
            )
            for sample, window in windows.items()
        }
    return results


def _trial_rows(results: dict[str, dict[str, Result]], code: str) -> list[Trial]:
    rows: list[Trial] = []
    for candidate, windows in results.items():
        for sample, result in windows.items():
            use = "Benchmark" if candidate in (ALWAYS, VOL) else "Registered rule"
            metrics = (
                ("net_bp_per_month", result["net"]["bp_per_month"], "bp"),
                ("nw_t", result["net"]["nw_t"], "unitless"),
            )
            for metric, value, unit in metrics:
                row: Trial = {
                    "candidate_id": candidate,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": value,
                    "unit": unit,
                    "n_obs": result["months"],
                    "cost_id": "desk-v1",
                    "code": code,
                    "status": "ok" if value is not None else "failed",
                    "note": f"{use}. USD 3,000 DV01, calendar months of P&L.",
                }
                rows.append(row)
    return rows


def _toolkit() -> Statistics:
    skill_scripts = REPO / ".claude" / "skills" / "quant-alpha-research" / "scripts"
    sys.path.insert(0, str(skill_scripts))
    try:
        return cast(Statistics, importlib.import_module("qar"))
    finally:
        sys.path.pop(0)


def _load_markets(
    counts: dict[str, int],
    calendar: Calendar,
    targets: pd.Series,
) -> tuple[dict[str, TreasuryMarket], dict[str, Json]]:
    directory = vvr1.study_dir()
    reference = pd.read_parquet(
        directory / "rolls.parquet", filters=[("root", "in", list(DURATION))]
    )
    definitions = pd.read_parquet(
        directory / "instruments.parquet",
        filters=[("root", "in", list(DURATION)), ("instrument_class", "=", "F")],
        columns=[
            "root",
            "instrument_id",
            "raw_symbol",
            "first_seen",
            "last_seen",
            "min_price_increment",
        ],
    ).rename(columns={"raw_symbol": "symbol"})
    markets = {}
    audits: dict[str, Json] = {}
    for root in DURATION:
        bars = vvr1.bars_1m(root)
        _require(len(bars) == counts[f"bars_1m/{root}"], f"{root} differs from the frozen count")
        _require(
            pd.to_datetime(bars["session_date"]).lt(pd.Timestamp("2023-01-01")).all(),
            f"{root} has an out-of-window session",
        )
        market = _market(
            root,
            bars,
            reference.loc[reference["root"].eq(root)],
            definitions.loc[definitions["root"].eq(root)],
            calendar,
        )
        decisions = calendar.decisions if root == "ZF" else calendar.decisions.loc[:"2018-12"]
        audits[root] = _treasury_audit(bars, market, root, decisions, targets)
        markets[root] = market
        del bars
    return markets, audits


def main() -> None:
    """Run only the frozen pre-2023 samples and write public-safe results beside this script."""
    _known_answers()
    stats = _toolkit()
    manifest = vvr1.manifest()
    _require(
        manifest["study"] == "VVR-1" and manifest["source_extract"] == "carry1",
        "Expected the frozen VVR-1 extract",
    )
    _require(
        tuple(manifest["windows"]["development"]) == DEVELOPMENT
        and tuple(manifest["windows"]["validation"]) == VALIDATION
        and manifest["windows"]["holdout"][0] == "2023-01-01",
        "Extract windows differ from this registration",
    )
    calendar = _calendar(vvr1.sessions())
    equity = {root: vvr1.equity_daily(root) for root in manifest["equity_roots"]}
    _require(
        sum(map(len, equity.values())) == manifest["counts"]["equity/daily"],
        "Equity tables differ from the frozen count",
    )
    for root, table in equity.items():
        _check_equity(table, root)
    features, monthly_equity = _equity_features(equity, calendar.decisions)
    target = _targets(features)
    _require(
        features["h1_signal"].first_valid_index() == FIRST_SIGNAL, "Unexpected first VVR decision"
    )
    equity_audit = _equity_audit(equity, calendar.decisions, features, target)
    markets, treasury_audits = _load_markets(manifest["counts"], calendar, target["h1"])
    private = load(vvr1.study_dir() / "desk_cost.toml")
    order_bp = {root: private[root].order_cost_bp(DECISION_K) for root in DURATION}
    results = _evaluate(
        target, features, markets=markets, calendar=calendar, desk_order_bp=order_bp, stats=stats
    )
    digest = sha256(Path(__file__).read_bytes()).hexdigest()
    rows = _trial_rows(results, digest)
    output = {
        "id": "VVR-1",
        "run_id": RUN_ID,
        "code": digest,
        "cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "decision_size_dv01_usd": DV01_USD,
        "n_variants_evaluated": len(results),
        "n_hypotheses_evaluated": 1 + len(SECONDARY),
        "n_secondary_tests": len(SECONDARY),
        "n_candidate_window_evaluations": sum(map(len, results.values())),
        "calendar": {
            "development": DEVELOPMENT,
            "validation": VALIDATION,
            "holdout": manifest["windows"]["holdout"],
            "holdout_run": False,
        },
        "h1": results[H1],
        "benchmarks": {key: results[key] for key in (ALWAYS, VOL)},
        "secondary": {candidate: results[candidate]["development"] for candidate in SECONDARY},
        "secondary_inference": _secondary_inference(results, stats),
        "diagnostics": _report_diagnostics(features, target, results, stats),
        "deflated_sharpe": _dsr(results, stats),
        "kill_criteria": _gates(results),
        "coverage": {
            "treasury": {root: market.coverage for root, market in markets.items()},
            "equity": _equity_coverage(equity, monthly_equity, calendar.decisions),
        },
        "causality": {
            "equity": equity_audit,
            "treasury": treasury_audits,
            "synthetic_known_answers": "passed",
        },
    }
    content = json.dumps(output, indent=2, allow_nan=False) + "\n"
    log = "".join(json.dumps(row, allow_nan=False) + "\n" for row in rows)
    (HERE / "results.json").write_text(content, encoding="utf-8")
    (HERE / "trials.jsonl").write_text(log, encoding="utf-8")


if __name__ == "__main__":
    main()
