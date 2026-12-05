#!/usr/bin/env python3
"""Run the preregistered ONI-1 L1 study against the frozen pre-2023 extract.

Use ``uv run --locked python research/signals/ONI-1/codex/study.py`` with
``USTALPHA_DATA_DIR`` pointing at the extract. Outputs are aggregate JSON and the trial log.
"""

import hashlib
import importlib.util
import json
import math
import sys
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol, TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import oni1
from ustalpha.units import spec

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")
DATE = "session_date"
KEY = ["instrument_id", "symbol"]
OHLC = ["open", "high", "low", "close"]
VOLUME = ["buy_volume", "sell_volume", "unsigned_volume"]
DV01_WEIGHT_USD = {"ZT": 40, "ZF": 48, "ZN": 70, "ZB": 150, "UB": 230}
UNIT_DV01_USD = int(1_000 * desk_cost.DECISION_K)
ZN_DURATION = 6.3  # ONI-1 pre-registration. OFI-1 uses 4.1 for ZF.
WARMUP = 250
THRESHOLD = 1.28
FALLBACK_MINUTES = 15
FEE_USD = 2.50
RUN_ID = "codex-r1-20261204"
WINDOWS = ("development", "validation")
FLOW_SIGNALS = ("strip", "zn", "pre_settlement")
SIGNALS = (*FLOW_SIGNALS, "price")
VIEWS = ("gross", "desk_net", "stress")

type FloatArray = npt.NDArray[np.float64]
type DateWindows = dict[str, tuple[pd.Timestamp, pd.Timestamp]]


class Statistics(Protocol):
    """The project's tested quantitative alpha research calculations."""

    def long_run_var(self, x: FloatArray, lags: int) -> float:
        """Return the Bartlett-kernel long-run variance."""

    def dsr(self, r: FloatArray, n_trials: int, sr_trials_std: float) -> dict[str, float]:
        """Return deflated Sharpe probability and its inputs in daily units."""

    def adjust_pvalues(self, p: Sequence[float], method: str) -> list[float]:
        """Adjust p-values in their original order."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Endpoint:
    """Inclusive New York bar-start interval for one front-contract endpoint."""

    day_offset: int
    start_minute: int
    end_minute: int
    price_field: Literal["open", "close"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """A registered target, its execution window, and the samples it can score."""

    candidate_id: str
    signal: str
    position: str
    path: str = "overnight"
    samples: tuple[str, ...] = WINDOWS


VARIANTS = (
    Variant(candidate_id="ONI-1/H1/base", signal="strip", position="strip"),
    Variant(candidate_id="ONI-1/B/price-fade", signal="price", position="price"),
    Variant(candidate_id="ONI-1/B/always-long", signal="strip", position="always_long"),
    Variant(
        candidate_id="ONI-1/S1/long-only",
        signal="strip",
        position="long_only",
        samples=("development",),
    ),
    Variant(
        candidate_id="ONI-1/S2/0200-0300",
        signal="strip",
        position="strip",
        path="europe",
        samples=("development",),
    ),
    Variant(
        candidate_id="ONI-1/S3/exit0800",
        signal="strip",
        position="strip",
        path="late",
        samples=("development",),
    ),
    Variant(candidate_id="ONI-1/S4/zn-flow", signal="zn", position="zn", samples=("development",)),
    Variant(
        candidate_id="ONI-1/S5/1400-1500",
        signal="pre_settlement",
        position="pre_settlement",
        samples=("development",),
    ),
    Variant(
        candidate_id="ONI-1/S6/continuous",
        signal="strip",
        position="continuous",
        samples=("development",),
    ),
)
H1_ID, PRICE_ID, LONG_ID = (rule.candidate_id for rule in VARIANTS[:3])


@dataclass(frozen=True, slots=True, kw_only=True)
class Prices:
    """Front-contract endpoints keyed by CME date, with UTC bar timestamps."""

    contracts: pd.DataFrame
    endpoints: dict[str, pd.DataFrame]
    afternoon_yield_bp: pd.Series


@dataclass(frozen=True, slots=True, kw_only=True)
class Evaluation:
    """Scored daily P&L in bp per base DV01 and the audited non-scored dates."""

    daily: pd.DataFrame
    excluded_dates: dict[str, list[str]]
    missed_fill_dates: dict[str, list[str]]


class Concentration(TypedDict):
    """P&L sensitivity to individual trades and calendar years."""

    best_trade: dict[str, str | float | None] | None
    worst_trade: dict[str, str | float | None] | None
    leave_one_year_out_nw_t: dict[str, float | None]
    leave_one_year_out_nw_t_range: list[float]


class Performance(TypedDict):
    """One cost view in yield bp per base DV01 and equivalent dollars."""

    bp_per_session: float | None
    bp_per_trade: float | None
    usd_per_session: float | None
    usd_per_trade: float | None
    nw_lag: int
    nw_se_bp_per_session: float | None
    nw_t: float | None
    nw_95_ci_bp_per_session: list[float] | None
    daily_sharpe: float | None
    annualized_sharpe: float | None
    trade_hit_rate: float | None


def _require(condition: bool | np.bool_, message: str) -> None:
    if not condition:
        raise ValueError(message)


def _toolkit() -> Statistics:
    path = REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"
    module_spec = importlib.util.spec_from_file_location("oni1_qar", path)
    if module_spec is None or module_spec.loader is None:
        raise ImportError("Could not load the quantitative alpha research statistics")
    module = importlib.util.module_from_spec(module_spec)
    sys.modules[module_spec.name] = module
    module_spec.loader.exec_module(module)
    return cast("Statistics", module)


def _registered_windows(manifest: dict[str, object]) -> DateWindows:
    config = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["oni1"]
    _require(manifest["study"] == "ONI-1", "Expected the frozen ONI-1 extract")
    _require(manifest["windows"] == config, "Extract windows disagree with the registration")
    dev, val, holdout = (config[name] for name in (*WINDOWS, "holdout"))
    _require(dev[0] <= dev[1] < val[0] <= val[1] < holdout[0], "Window bounds overlap")
    return {
        name: (pd.Timestamp(lo), pd.Timestamp(hi))
        for name, (lo, hi) in zip(WINDOWS, (dev, val), strict=True)
    }


def _calendar(sessions: pd.DataFrame, windows: DateWindows) -> pd.DataFrame:
    # A naive midnight is a calendar label here. All observation times remain UTC-aware.
    days = pd.DatetimeIndex(pd.to_datetime(sessions[DATE]), name=DATE)
    _require(days.is_unique and len(days) > 0, "Expected a nonempty, unique session calendar")
    lo, hi = windows["development"][0], windows["validation"][1]
    _require(days.min() >= lo and days.max() <= hi, "Unexpected dates in the extract calendar")
    calendar = sessions.set_axis(days).sort_index()
    calendar["weekday"] = pd.DatetimeIndex(calendar.index).day_of_week < 5
    last_bar = pd.to_datetime(calendar["last_bar_ny"])
    last_start_minute = last_bar.dt.hour * 60 + last_bar.dt.minute
    calendar["early_end"] = last_start_minute.lt(15 * 60 + 59)
    weekdays = calendar.index[calendar["weekday"]]
    calendar["next_session"] = pd.Series(weekdays, index=weekdays).shift(-1)
    return calendar


def _observations(raw: pd.DataFrame, days: pd.DatetimeIndex) -> pd.DataFrame:
    _require(isinstance(raw["ts"].dtype, pd.DatetimeTZDtype), "Expected UTC-aware minute starts")
    dates = pd.to_datetime(raw[DATE])
    _require(dates.isin(days).all(), "Minute observations have a date outside the extract calendar")
    local = raw["ts"].dt.tz_convert(NY)
    offset = (local.dt.tz_localize(None).dt.normalize() - dates).dt.days
    return raw.assign(**{DATE: dates}, minute=local.dt.hour * 60 + local.dt.minute, offset=offset)


def _check_keys(frame: pd.DataFrame, label: str) -> None:
    _require(not frame.duplicated(["ts", *KEY]).any(), f"Duplicate minute/contract keys in {label}")
    _require(
        frame[[DATE, "ts", *KEY, "is_front"]].notna().all().all(),
        f"Missing minute, session date or contract in {label}",
    )


def _validate_bars(bars: pd.DataFrame) -> None:
    _check_keys(bars, "ZN bars")
    op, hi, lo, cl = (bars[field].to_numpy(dtype=float) for field in OHLC)
    _require(np.isfinite(np.column_stack((op, hi, lo, cl))).all(), "Nonfinite ZN price")
    _require(
        ((lo > 0) & (lo <= np.minimum(op, cl)) & (hi >= np.maximum(op, cl))).all(),
        "Invalid ZN OHLC bar",
    )
    _require(bars["ts"].is_monotonic_increasing, "ZN bars are out of time order")


def _pick(front: pd.DataFrame, endpoint: Endpoint, days: pd.DatetimeIndex) -> pd.DataFrame:
    within = front["offset"].eq(endpoint.day_offset) & front["minute"].between(
        endpoint.start_minute, endpoint.end_minute
    )
    opening = endpoint.price_field == "open"
    bars = front.loc[within, [DATE, "ts", *KEY, "minute", endpoint.price_field]]
    picked = bars.drop_duplicates(DATE, keep="first" if opening else "last").set_index(DATE)
    target = endpoint.start_minute if opening else endpoint.end_minute
    return (
        picked.rename(columns={endpoint.price_field: "price"})
        .assign(fallback_minutes=lambda frame: (frame["minute"] - target).abs())
        .reindex(days)
    )


def _yield_move_bp(entry: pd.Series, exit_price: pd.Series) -> pd.Series:
    return -(exit_price - entry) * 10_000.0 / (entry * ZN_DURATION)


def _zn_prices(front: pd.DataFrame, days: pd.DatetimeIndex) -> Prices:
    def opening(minute: int, day_offset: int = 0, fallback: int = 0) -> Endpoint:
        return Endpoint(
            day_offset=day_offset,
            start_minute=minute,
            end_minute=minute + fallback,
            price_field="open",
        )

    def closing(minute: int, fallback: int = 0) -> Endpoint:
        return Endpoint(
            day_offset=0, start_minute=minute - fallback, end_minute=minute, price_field="close"
        )

    specs = {
        "entry": opening(18 * 60 + 30, day_offset=-1, fallback=FALLBACK_MINUTES),
        "europe_entry": opening(2 * 60, fallback=FALLBACK_MINUTES),
        "exit": closing(2 * 60 + 59, fallback=FALLBACK_MINUTES),
        "late_exit": closing(7 * 60 + 59, fallback=FALLBACK_MINUTES),
        "afternoon_open": opening(13 * 60),
        "afternoon_close": closing(15 * 60 + 59),
        "mark": closing(14 * 60 + 59, fallback=59),
    }
    contracts = front[[DATE, *KEY]].drop_duplicates().set_index(DATE)
    _require(contracts.index.is_unique, "Multiple ZN fronts within one CME session")
    endpoints = {name: _pick(front, endpoint, days) for name, endpoint in specs.items()}
    return Prices(
        contracts=contracts.reindex(days),
        endpoints=endpoints,
        afternoon_yield_bp=_yield_move_bp(
            endpoints["afternoon_open"]["price"], endpoints["afternoon_close"]["price"]
        ),
    )


def _dated_ticks(contracts: pd.DataFrame, last_date: pd.Timestamp) -> pd.Series:
    definitions = pd.read_parquet(
        oni1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "first_seen", "last_seen", "min_price_increment"],
        filters=[
            ("root", "==", "ZN"),
            ("security_type", "==", "FUT"),
            ("first_seen", "<", last_date + pd.Timedelta(days=1)),
        ],
    ).rename(columns={"raw_symbol": "symbol"})
    joined = contracts.dropna().reset_index().merge(definitions, on=KEY, how="left")
    active = joined.loc[
        joined[DATE].between(
            joined["first_seen"].dt.normalize(), joined["last_seen"].dt.normalize()
        )
    ]
    ticks = active[[DATE, "min_price_increment"]].drop_duplicates().set_index(DATE)
    _require(ticks.index.is_unique, "Conflicting dated tick definitions for ZN")
    tick = ticks["min_price_increment"].reindex(contracts.index)
    expected = contracts["instrument_id"].notna()
    _require(
        (tick.loc[expected].gt(0) & np.isfinite(tick.loc[expected])).all(),
        "Missing dated tick for a ZN front contract",
    )
    return tick


def _paired_path(entry: pd.DataFrame, exit_bar: pd.DataFrame, tick: pd.Series) -> pd.DataFrame:
    priced = entry["ts"].notna() & exit_bar["ts"].notna()
    _require(
        entry.loc[priced, KEY].eq(exit_bar.loc[priced, KEY]).all().all(),
        "An overnight path crosses a dated contract",
    )
    _require(
        (entry.loc[priced, "ts"] < exit_bar.loc[priced, "ts"]).all(), "Reversed overnight path"
    )
    stress_bp = (tick + FEE_USD / spec("ZN").point_usd) * 10_000.0 / (entry["price"] * ZN_DURATION)
    _require(np.isfinite(stress_bp.loc[priced]).all(), "Missing dated tick stress on a priced path")
    return pd.DataFrame(
        {
            "yield_move_bp": _yield_move_bp(entry["price"], exit_bar["price"]),
            "stress_bp": stress_bp,
            "entry_available": entry["ts"].notna(),
            "exit_available": exit_bar["ts"].notna(),
            "entry_fallback_minutes": entry["fallback_minutes"],
            "exit_fallback_minutes": exit_bar["fallback_minutes"],
        }
    )


def _trade_paths(
    prices: Prices, tick: pd.Series, calendar: pd.DataFrame
) -> dict[str, pd.DataFrame]:
    endpoints = prices.endpoints
    legs = {
        "overnight": ("entry", "exit"),
        "europe": ("europe_entry", "exit"),
        "late": ("entry", "late_exit"),
    }
    next_session = calendar["next_session"]
    return {
        path: _paired_path(endpoints[start], endpoints[end], tick)
        .reindex(next_session)
        .set_axis(calendar.index)
        for path, (start, end) in legs.items()
    }


def _flow_sums(flow: pd.DataFrame, first: int, end: int) -> pd.DataFrame:
    eligible = flow["offset"].eq(0) & flow["minute"].ge(first) & flow["minute"].lt(end)
    sums = flow.loc[eligible].groupby(DATE)[VOLUME[:2]].sum()
    return pd.DataFrame(
        {
            "signed": sums["buy_volume"] - sums["sell_volume"],
            "classified": sums["buy_volume"] + sums["sell_volume"],
        }
    )


def _ratio(sums: pd.DataFrame) -> pd.Series:
    return sums["signed"] / sums["classified"].where(sums["classified"].gt(0))


def _flow_features(
    afternoon: dict[str, pd.DataFrame],
    settlement: dict[str, pd.DataFrame],
    calendar: pd.DataFrame,
) -> pd.DataFrame:
    def strip(parts: dict[str, pd.DataFrame]) -> pd.Series:
        weighted = pd.concat({r: sums * DV01_WEIGHT_USD[r] for r, sums in parts.items()})
        return _ratio(weighted.groupby(level=DATE).sum())

    late_enough = calendar["weekday"] & ~calendar["early_end"]
    return (
        pd.DataFrame(
            {
                "strip": strip(afternoon),
                "zn": _ratio(afternoon["ZN"]),
                "pre_settlement": strip(settlement),
            }
        )
        .reindex(calendar.index)
        .where(late_enough, axis=0)
    )


def _scale(features: pd.DataFrame) -> pd.DataFrame:
    historical_sd = features.shift(1).expanding(min_periods=WARMUP).std(ddof=1)
    return features / historical_sd.where(historical_sd.gt(0))


def _positions(z: pd.DataFrame) -> pd.DataFrame:
    flow = z[list(FLOW_SIGNALS)]
    signs = pd.DataFrame(
        np.sign(flow.to_numpy(dtype=float)), index=flow.index, columns=flow.columns
    )
    faded = (-signs).where(flow.abs().ge(THRESHOLD), 0.0).where(flow.notna())
    price = z["price"]  # Yield increases imply falling futures prices and thus a long fade.
    price_sign = pd.Series(np.sign(price.to_numpy(dtype=float)), index=price.index)
    return faded.assign(
        price=price_sign.where(price.abs().ge(THRESHOLD), 0.0).where(price.notna()),
        long_only=faded["strip"].clip(lower=0.0),
        continuous=(-z["strip"] / 2.0).clip(-1.0, 1.0),
        always_long=z["strip"].where(z["strip"].isna(), 1.0),
    )


def _date_strings(dates: pd.Index) -> list[str]:
    return pd.DatetimeIndex(dates).strftime("%Y-%m-%d").tolist()


def _exclusion_reasons(
    signal: str, raw: pd.Series, z: pd.Series, calendar: pd.DataFrame
) -> pd.Series:
    prior = raw.notna().cumsum().shift(fill_value=0)
    missing = "missing_price_endpoint" if signal == "price" else "no_classified_flow"
    reasons = np.select(
        [
            ~calendar["weekday"],
            calendar["early_end"],
            calendar["next_session"].isna(),
            raw.isna(),
            prior.lt(WARMUP),
            z.isna(),
        ],
        [
            "non_cme_weekend_row",
            "observed_end_before_1600",
            "next_session_outside_extract",
            missing,
            "fewer_than_250_prior_observations",
            "undefined_expanding_sd",
        ],
        default="",
    )
    return pd.Series(reasons, index=calendar.index, dtype="str")


def _trade_ledger(target: pd.Series, paths: pd.DataFrame, rt_desk_bp: float) -> pd.DataFrame:
    available = paths["yield_move_bp"].notna()
    position = target.where(available, 0.0)
    traded = position.ne(0)
    # Flat -> position -> flat. Every unit transacts twice at the fixed decision order cost.
    gross_bp = (-position * paths["yield_move_bp"]).where(traded, 0.0)
    return pd.DataFrame(
        {
            "position": position,
            "gross_bp": gross_bp,
            "desk_net_bp": gross_bp - position.abs() * rt_desk_bp,
            "stress_bp": gross_bp - (position.abs() * paths["stress_bp"]).where(traded, 0.0),
        }
    )


def _evaluate(
    target: pd.Series, reasons: pd.Series, paths: pd.DataFrame, rt_desk_bp: float
) -> Evaluation:
    scored = reasons.eq("")
    excluded = {
        str(reason): _date_strings(group.index)
        for reason, group in reasons[~scored].groupby(reasons)
    }
    _require(
        len(reasons) == int(scored.sum()) + sum(map(len, excluded.values())),
        "Calendar does not reconcile with scored sessions and listed exclusions",
    )
    target = target.loc[scored]
    _require(target.notna().all(), "Undefined order target on a scored session")
    paths = paths.loc[scored]
    traded = _trade_ledger(target, paths, rt_desk_bp)
    entry = paths["entry_available"].eq(True)
    exit_bar = paths["exit_available"].eq(True)
    missing = {
        "entry": ~entry & exit_bar,
        "exit": entry & ~exit_bar,
        "entry_and_exit": ~entry & ~exit_bar,
    }
    missed = {
        key: _date_strings(target.index[target.ne(0) & mask]) for key, mask in missing.items()
    }
    _require(
        int(target.ne(0).sum())
        == int(traded["position"].ne(0).sum()) + sum(map(len, missed.values())),
        "Attempted orders do not reconcile with fills",
    )
    _require(np.isfinite(traded.to_numpy(dtype=float)).all(), "Nonfinite scored P&L")
    return Evaluation(daily=traded, excluded_dates=excluded, missed_fill_dates=missed)


def _known_answers() -> None:
    # Friday before the American DST change. The Sunday entry is on EDT, not Friday's EST.
    index = pd.DatetimeIndex(["2021-03-12", "2021-03-14", "2021-03-15", "2021-03-16"], name=DATE)
    calendar = _calendar(
        pd.DataFrame({DATE: index, "last_bar_ny": index + pd.Timedelta(hours=16)}),
        {"development": (index[0], index[0]), "validation": (index[1], index[-1])},
    )
    _require(calendar["next_session"].iloc[0] == index[2], "Friday did not map to Monday")
    cases = [
        ("2021-03-12", "2021-03-12 14:58", 1, "ZNH1", 115.0, True),
        ("2021-03-15", "2021-03-14 18:29", 2, "ZNM1", 80.0, True),
        ("2021-03-15", "2021-03-14 18:30", 1, "ZNH1", 90.0, False),
        ("2021-03-15", "2021-03-14 18:45", 2, "ZNM1", 100.0, True),
        ("2021-03-15", "2021-03-15 02:00", 2, "ZNM1", 100.5, True),
        ("2021-03-15", "2021-03-15 02:43", 2, "ZNM1", 110.0, True),
        ("2021-03-15", "2021-03-15 02:44", 2, "ZNM1", 101.0, True),
        ("2021-03-15", "2021-03-15 03:00", 2, "ZNM1", 130.0, True),
        ("2021-03-16", "2021-03-15 18:46", 2, "ZNM1", 99.0, True),
        ("2021-03-16", "2021-03-16 02:59", 2, "ZNM1", 111.0, True),
    ]
    bars = pd.DataFrame(cases, columns=[DATE, "ts", *KEY, "open", "is_front"])
    bars["ts"] = pd.DatetimeIndex(bars["ts"]).tz_localize(NY).tz_convert("UTC")
    bars["close"] = bars["open"]
    front = _observations(bars.loc[bars["is_front"]], index)
    prices = _zn_prices(front, index)
    tick = pd.Series(1 / 64, index=index)
    path = _trade_paths(prices, tick, calendar)["overnight"]
    _require(
        prices.endpoints["entry"]["ts"].iloc[2] == pd.Timestamp("2021-03-14 22:45Z"),
        "The inclusive entry fallback or the DST return clock moved",
    )
    _require(
        prices.endpoints["mark"]["fallback_minutes"].iloc[0] == 1,
        "The 15:00 coverage mark did not fall back inside its hour",
    )
    _require(pd.isna(path["yield_move_bp"].iloc[2]), "A bar 16 minutes late filled")
    expected_bp = 100.0 / ZN_DURATION
    np.testing.assert_allclose(path["yield_move_bp"].to_numpy(dtype=float)[0], -expected_bp)
    rt_desk_bp = 0.2  # Synthetic round trip for this fixture only.
    long = _trade_ledger(pd.Series(1.0, index=index), path, rt_desk_bp)
    short = _trade_ledger(pd.Series(-0.5, index=index), path, rt_desk_bp)
    np.testing.assert_allclose(long["desk_net_bp"].iloc[0], expected_bp - rt_desk_bp)
    np.testing.assert_allclose(short["desk_net_bp"].iloc[0], -0.5 * (expected_bp + rt_desk_bp))
    np.testing.assert_allclose(
        long["stress_bp"].iloc[0], expected_bp - (1 / 64 + 0.0025) * 100 / ZN_DURATION
    )
    _require(
        long["position"].iloc[2] == long["desk_net_bp"].iloc[2] == 0,
        "Missing-window positions must score flat",
    )

    flow = pd.DataFrame(
        {
            DATE: [index[0]] * 6,
            "offset": [0] * 6,
            "minute": [779, 780, 899, 900, 959, 960],
            "buy_volume": [100.0, 1.0, 2.0, 4.0, 8.0, 100.0],
            "sell_volume": 1.0,
        }
    )
    np.testing.assert_allclose(_ratio(_flow_sums(flow, 780, 960)).iloc[0], 11.0 / 19.0)
    np.testing.assert_allclose(_ratio(_flow_sums(flow, 840, 900)).iloc[0], 1.0 / 3.0)
    z = _scale(pd.DataFrame({"strip": np.tile([-1.0, 1.0], 126)}))
    _require(z.iloc[:WARMUP].isna().all().all(), "Insufficient observations passed the warm-up")
    np.testing.assert_allclose(z["strip"].iloc[WARMUP], -1 / np.sqrt(250 / 249))
    z = pd.DataFrame({name: [-THRESHOLD, THRESHOLD, 0.0] for name in SIGNALS})
    positions = _positions(z)
    np.testing.assert_array_equal(positions["strip"].to_numpy(dtype=float), [1.0, -1.0, 0.0])
    np.testing.assert_array_equal(positions["price"].to_numpy(dtype=float), [-1.0, 1.0, 0.0])


def _causal_check(features: pd.DataFrame, corrupted: pd.DataFrame) -> int:
    def decisions(frame: pd.DataFrame) -> pd.DataFrame:
        z = _scale(frame)
        return pd.concat({"z": z, "position": _positions(z)}, axis=1)

    timestamps = (pd.DatetimeIndex(features.index) + pd.Timedelta(hours=16)).tz_localize(NY)
    assert_causal(decisions, features.set_axis(timestamps.tz_convert("UTC")))
    original = decisions(features).to_numpy(dtype=float)
    # Each reducer is independent by session date. Replacing its outputs for the suffix is
    # exactly the same as replacing all the underlying price and flow rows of that suffix.
    contaminated = features.copy()
    for i in reversed(range(len(features))):
        actual = decisions(contaminated).iloc[i].to_numpy(dtype=float)
        np.testing.assert_allclose(actual, original[i], rtol=0, atol=0, equal_nan=True)
        contaminated.iloc[i, :] = corrupted.iloc[i, :]
    return len(features)


def _corrupt_prices(bars: pd.DataFrame, mask: pd.Series | None = None) -> pd.DataFrame:
    # Distinct row scaling changes open-to-close changes while preserving OHLC ordering.
    row_scale = 1.2 + (np.arange(len(bars)) % 31) / 71.0
    factor = row_scale if mask is None else np.where(mask, row_scale, 1.0)
    return bars.assign(**{field: bars[field] * factor for field in OHLC})


def _check_price_independence(
    bars: pd.DataFrame,
    calendar: pd.DataFrame,
    features: pd.DataFrame,
    *,
    prices: Prices,
    paths: dict[str, pd.DataFrame],
    tick: pd.Series,
    rt_desk_bp: float,
) -> pd.Series:
    days = pd.DatetimeIndex(calendar.index)
    changed_bars = _corrupt_prices(bars)
    changed = _zn_prices(changed_bars.loc[changed_bars["is_front"]], days)
    changed_paths = _trade_paths(changed, tick, calendar)
    z = _scale(features)
    changed_features = features.assign(
        price=changed.afternoon_yield_bp.where(features["price"].notna())
    )
    after = _scale(changed_features)
    pd.testing.assert_frame_equal(z[list(FLOW_SIGNALS)], after[list(FLOW_SIGNALS)])
    targets, changed_targets = _positions(z), _positions(after)
    for rule in VARIANTS:
        if rule.signal == "price":
            continue
        target, changed_target = targets[rule.position], changed_targets[rule.position]
        pd.testing.assert_series_equal(target, changed_target)
        booked = _trade_ledger(target.fillna(0.0), paths[rule.path], rt_desk_bp)
        tested = _trade_ledger(changed_target.fillna(0.0), changed_paths[rule.path], rt_desk_bp)
        pd.testing.assert_series_equal(booked["position"], tested["position"])
    _require(
        not changed_paths["overnight"]["yield_move_bp"].equals(paths["overnight"]["yield_move_bp"]),
        "Price corruption was vacuous",
    )

    after_late_close = bars["offset"].ne(0) | bars["minute"].ge(16 * 60)
    late_changed = _corrupt_prices(bars, after_late_close)
    benchmark = _zn_prices(late_changed.loc[late_changed["is_front"]], days)
    pd.testing.assert_series_equal(prices.afternoon_yield_bp, benchmark.afternoon_yield_bp)
    return changed_features["price"]


def _ofi_days(front: pd.DataFrame) -> pd.DatetimeIndex:
    own = front.loc[front["offset"].eq(0)]
    coverage = own.groupby(DATE)["minute"].agg(["size", "max"])
    return pd.DatetimeIndex(coverage.index[coverage["size"].gt(300) & coverage["max"].ge(899)])


def _past_first_notice(symbol: str, root: str, day: pd.Timestamp) -> bool:
    # OFI-1b's published weekday approximation, used only for the diagnostic replay.
    delivery_month = {"H": 3, "M": 6, "U": 9, "Z": 12}.get(symbol[len(root) : len(root) + 1])
    if delivery_month is None:
        return False
    year = day.year + (int(symbol[-1]) - day.year % 10) % 10
    return bool(day >= pd.Timestamp(year, delivery_month - 1, 1) + pd.offsets.BMonthEnd(0))


def _ofi_contract(
    root: str, days: pd.DatetimeIndex, rolls: pd.DataFrame, flow: pd.DataFrame
) -> pd.DataFrame:
    if root == "UB":
        # The UB price panel and rolls were not copied. Tick flow keeps the same volume-rank flags.
        pairs = flow[[DATE, "is_front", *KEY]].drop_duplicates()
        _require(not pairs.duplicated([DATE, "is_front"]).any(), "Ambiguous UB flow contract rank")
        ranks = {
            flag: pairs.loc[pairs["is_front"].eq(flag)].set_index(DATE)[KEY].reindex(days)
            for flag in (True, False)
        }
        front, second = ranks[True], ranks[False]
    else:
        by_root = rolls.loc[rolls["root"].eq(root)].set_index(DATE).reindex(days)
        front, second = (
            by_root[[f"{rank}_id", f"{rank}_symbol"]].set_axis(KEY, axis=1)
            for rank in ("front", "second")
        )
    switch = pd.Series(
        [
            _past_first_notice(str(symbol), root, day)
            for day, symbol in zip(days, front["symbol"], strict=True)
        ],
        index=days,
    )
    return front.where(~switch, second, axis=0)


def _ofi_minutes(frame: pd.DataFrame, selected: pd.DataFrame) -> pd.DataFrame:
    use = frame["offset"].eq(0) & frame["minute"].between(420, 959)
    return frame.loc[use].merge(selected.dropna().reset_index(), on=[DATE, *KEY], how="inner")


def _minute_grid(
    frame: pd.DataFrame, values: pd.Series, days: pd.DatetimeIndex, *, missing: float
) -> FloatArray:
    day_index = days.get_indexer(pd.DatetimeIndex(frame[DATE]))
    _require((day_index >= 0).all(), "Intraday replay contains an unlisted session")
    _require(not frame.duplicated([DATE, "minute"]).any(), "Duplicate OFI-1b intraday clocks")
    grid = np.full((len(days), 540), missing)
    grid[day_index, frame["minute"].to_numpy(dtype=int) - 420] = values.to_numpy(dtype=float)
    return grid


def _ofi_score_by_root(flow: pd.DataFrame, selected: pd.DataFrame, root: str) -> FloatArray:
    all_days = pd.DatetimeIndex(selected.index)
    selected_flow = _ofi_minutes(flow, selected)
    available = selected["instrument_id"].notna()
    if root == "UB":
        # The common extract starts with one bar-covered day with no flow in any root.
        available = available | (all_days == pd.Timestamp("2010-06-07"))
    days = all_days[available]
    grid = _minute_grid(
        selected_flow, selected_flow["buy_volume"] - selected_flow["sell_volume"], days, missing=0.0
    )
    clock = np.arange(grid.shape[1])
    cumulative = np.pad(grid, ((0, 0), (1, 0))).cumsum(axis=1)
    signed = cumulative[:, clock] - cumulative[:, np.maximum(clock - 10, 0)]
    signed[:, :10] = np.nan
    rms = np.sqrt(pd.DataFrame(signed**2).shift(1).rolling(20, min_periods=10).mean().to_numpy())
    result = np.full((len(all_days), grid.shape[1]), np.nan)
    result[available] = np.divide(signed, rms, out=np.full_like(signed, np.nan), where=rms > 0)
    return result


def _ofi1b_daily(
    root_scores: list[FloatArray],
    zf_bars: pd.DataFrame,
    zf_contract: pd.DataFrame,
    days: pd.DatetimeIndex,
    rt_desk_bp: float,
) -> pd.DataFrame:
    score_cube = np.stack(root_scores)
    n = np.isfinite(score_cube).sum(axis=0)
    score = np.divide(np.nansum(score_cube, axis=0), n, out=np.full(n.shape, np.nan), where=n >= 4)
    intraday = _ofi_minutes(zf_bars, zf_contract)
    opens = _minute_grid(intraday, intraday["open"], days, missing=math.nan)
    closes = _minute_grid(intraday, intraday["close"], days, missing=math.nan)
    known_close = pd.DataFrame(closes).ffill(axis=1).to_numpy(dtype=float)
    fomc = pd.read_csv(CONFIG_DIR / "calendars/fomc_events.csv", usecols=["date", "scheduled"])
    scheduled = days.isin(pd.to_datetime(fomc.loc[fomc["scheduled"].eq(1), "date"]))
    clock_start, clock_end, fomc_cutoff, horizon = 95, 475, 419, 10  # minutes after 07:00 ET
    score[:, :clock_start] = np.nan
    score[:, clock_end + 1 :] = np.nan
    score[scheduled, fomc_cutoff:] = np.nan
    daily_net_bp = np.zeros(len(days))
    trades = np.zeros(len(days), dtype=int)
    for row in range(len(days)):
        next_entry = clock_start
        for selected_minute in np.flatnonzero(np.abs(score[row]) >= 3.0):
            minute = int(selected_minute)
            if minute < next_entry:
                continue
            next_entry = minute + horizon
            entry = opens[row, minute]
            exit_price = opens[row, next_entry]
            if np.isnan(exit_price):
                exit_price = known_close[row, next_entry - 1]
            if np.isfinite(entry) and np.isfinite(exit_price):
                gross_bp = -np.sign(score[row, minute]) * (exit_price / entry - 1.0) * 10_000 / 4.1
                daily_net_bp[row] += gross_bp - rt_desk_bp
                trades[row] += 1
    return pd.DataFrame({"desk_net_bp": daily_net_bp, "trades": trades}, index=days)


def _nw_lag(n: int) -> int:
    return max(int(4 * (n / 100) ** (2 / 9)), 2)


def _nw_mean(series: pd.Series, toolkit: Statistics) -> tuple[float | None, float | None]:
    n = len(series)
    if n < 3:
        return None, None
    long_run_var = toolkit.long_run_var(series.to_numpy(dtype=float), _nw_lag(n))
    if not long_run_var > 0:
        return None, None
    se = math.sqrt(long_run_var / n)
    return float(series.mean()) / se, se


def _mean(series: pd.Series) -> float | None:
    return float(series.mean()) if len(series) else None


def _usd(bp: float | None) -> float | None:
    return bp * UNIT_DV01_USD if bp is not None else None


def _performance(series: pd.Series, active: pd.Series, toolkit: Statistics) -> Performance:
    trades = series.loc[active]
    bp, per_trade = _mean(series), _mean(trades)
    nw_t, se = _nw_mean(series, toolkit)
    sd = float(series.std(ddof=1))
    sharpe = bp / sd if bp is not None and sd > 0 else None
    ci = [bp - 1.96 * se, bp + 1.96 * se] if bp is not None and se is not None else None
    return Performance(
        bp_per_session=bp,
        bp_per_trade=per_trade,
        usd_per_session=_usd(bp),
        usd_per_trade=_usd(per_trade),
        nw_lag=_nw_lag(len(series)),
        nw_se_bp_per_session=se,
        nw_t=nw_t,
        nw_95_ci_bp_per_session=ci,
        daily_sharpe=sharpe,
        annualized_sharpe=sharpe * math.sqrt(252) if sharpe is not None else None,
        trade_hit_rate=float(trades.gt(0).mean()) if len(trades) else None,
    )


def _concentration(series: pd.Series, active: pd.Series, toolkit: Statistics) -> Concentration:
    trades = series.loc[active]
    years = pd.DatetimeIndex(series.index).year
    without_year = {
        str(year): _nw_mean(series.loc[years != year], toolkit)[0] for year in years.unique()
    }
    finite = [value for value in without_year.values() if value is not None]

    def omit(day: pd.Timestamp) -> dict[str, str | float | None]:
        return {
            "signal_date": day.date().isoformat(),
            "trade_bp": float(trades.loc[day]),
            "bp_per_trade_without": _mean(trades.drop(index=day)),
            "bp_per_session_without": _mean(series.drop(index=day)),
        }

    return Concentration(
        best_trade=omit(cast("pd.Timestamp", trades.idxmax())) if len(trades) else None,
        worst_trade=omit(cast("pd.Timestamp", trades.idxmin())) if len(trades) else None,
        leave_one_year_out_nw_t=without_year,
        leave_one_year_out_nw_t_range=[min(finite), max(finite)] if finite else [],
    )


def _year_row(daily: pd.DataFrame, toolkit: Statistics) -> dict[str, object]:
    active = daily["position"].ne(0)
    return {
        "sessions": len(daily),
        "trades": int(active.sum()),
        "long_trades": int(daily["position"].gt(0).sum()),
        **{name: _performance(daily[f"{name}_bp"], active, toolkit) for name in VIEWS},
    }


def _summary(daily: pd.DataFrame, toolkit: Statistics) -> dict[str, object]:
    active = daily["position"].ne(0)
    n = int(active.sum())
    long = int(daily["position"].gt(0).sum())
    return {
        "sessions": len(daily),
        "trades": n,
        "long_trades": long,
        "short_trades": n - long,
        "share_long": long / n if n else None,
        "share_short": (n - long) / n if n else None,
        **{name: _performance(daily[f"{name}_bp"], active, toolkit) for name in VIEWS},
        "concentration": {
            name: _concentration(daily[f"{name}_bp"], active, toolkit) for name in VIEWS
        },
        "by_year": {
            str(year): _year_row(g, toolkit)
            for year, g in daily.groupby(pd.DatetimeIndex(daily.index).year)
        },
    }


def _track_audit(
    evaluation: Evaluation, paths: pd.DataFrame, calendar: pd.DataFrame
) -> dict[str, object]:
    filled = evaluation.daily.index[evaluation.daily["position"].ne(0)]
    chosen = paths.reindex(filled)
    return {
        "input_sessions": len(evaluation.daily) + sum(map(len, evaluation.excluded_dates.values())),
        "excluded_dates": evaluation.excluded_dates,
        "missed_fill_dates_scored_zero": evaluation.missed_fill_dates,
        "entry_fallback_dates": _date_strings(filled[chosen["entry_fallback_minutes"].gt(0)]),
        "exit_fallback_dates": _date_strings(filled[chosen["exit_fallback_minutes"].gt(0)]),
        "friday_to_sunday_trades": int(
            (
                (pd.DatetimeIndex(filled).day_of_week == 4)
                & calendar.loc[filled, "next_session"].dt.day_of_week.eq(0)
            ).sum()
        ),
    }


def _side_summary(daily: pd.DataFrame, toolkit: Statistics) -> dict[str, dict[str, object]]:
    return {
        side: _summary(daily.where(mask, 0.0, axis=0), toolkit)
        for side, mask in (("long", daily["position"].gt(0)), ("short", daily["position"].lt(0)))
    }


def _correlation(x: pd.Series, y: pd.Series) -> dict[str, float | int | None]:
    paired = pd.concat([x, y], axis=1, join="inner").dropna()
    rho = float(paired.iloc[:, 0].corr(paired.iloc[:, 1])) if len(paired) > 1 else math.nan
    return {"pearson_r": rho if math.isfinite(rho) else None, "paired_sessions": len(paired)}


def _europe_share(daily: pd.DataFrame, prices: Prices, calendar: pd.DataFrame) -> dict[str, object]:
    trades = daily.loc[daily["position"].ne(0)]
    execution = calendar.loc[trades.index, "next_session"]
    euro = prices.endpoints["europe_entry"]
    exact_euro = euro["price"].where(euro["fallback_minutes"].eq(0))
    # Use H1's opening price/DV01 as the denominator for an additive gross attribution.
    leg_bp = (
        (prices.endpoints["exit"]["price"] - exact_euro)
        * 10_000.0
        / (prices.endpoints["entry"]["price"] * ZN_DURATION)
    )
    leg_bp = leg_bp.reindex(execution).set_axis(trades.index) * trades["position"]
    attribution = leg_bp.dropna()
    full = trades.loc[attribution.index, "gross_bp"]
    baseline = float(full.sum())
    return {
        "h1_trades": len(trades),
        "matched_trades": len(full),
        "gross_europe_bp_per_matched_trade": _mean(attribution),
        "gross_full_path_bp_per_matched_trade": _mean(full),
        "signed_share_of_gross": float(attribution.sum()) / baseline if baseline else None,
    }


def _slice(frame: pd.DataFrame, bounds: tuple[pd.Timestamp, pd.Timestamp]) -> pd.DataFrame:
    return frame.loc[bounds[0] : bounds[1]]


def _ofi_diagnostic(
    ofi_daily: pd.DataFrame, h1: dict[str, Evaluation], windows: DateWindows, toolkit: Statistics
) -> dict[str, object]:
    reference = REPO_ROOT / "research/signals/OFI-1/claude/round2.json"
    v01 = json.loads(reference.read_text())["variants"]["v01"]
    findings: dict[str, object] = {}
    for sample, bounds in windows.items():
        replay = _slice(ofi_daily, bounds)
        net = replay["desk_net_bp"]
        count = int(replay["trades"].sum())
        nw_t, _ = _nw_mean(net, toolkit)
        ref = v01[sample]
        verified = (
            len(net) == ref["n_days"]
            and count == ref["n_trades"]
            and math.isclose(float(net.mean()), ref["daily_net_bp"], abs_tol=5e-11)
            and nw_t is not None
            and math.isclose(nw_t, ref["nw_t"], abs_tol=5e-9)
        )
        findings[sample] = {
            "status": "published_aggregates_reproduced" if verified else "unavailable",
            "replay_sessions": len(net),
            "replay_trades": count,
            "correlation": _correlation(h1[sample].daily["desk_net_bp"], net) if verified else None,
        }
    return findings


def _deflated_sharpes(
    evaluations: dict[str, dict[str, Evaluation]],
    toolkit: Statistics,
) -> dict[str, object]:
    dev = {cid: samples["development"].daily["desk_net_bp"] for cid, samples in evaluations.items()}

    def estimate(candidate_ids: list[str]) -> dict[str, object]:
        dispersion = float(
            np.std([dev[cid].mean() / dev[cid].std(ddof=1) for cid in candidate_ids], ddof=1)
        )
        return {
            "n_distinct_candidates": len(candidate_ids),
            "development_daily_trial_sharpe_sd": dispersion,
            "by_candidate": {
                cid: {
                    sample: toolkit.dsr(
                        result.daily["desk_net_bp"].to_numpy(dtype=float),
                        len(candidate_ids),
                        dispersion,
                    )
                    for sample, result in evaluations[cid].items()
                }
                for cid in candidate_ids
            },
        }

    return {
        "all_logged_candidates": estimate(list(dev)),
        "registered_rules_only": estimate([cid for cid in dev if not cid.startswith("ONI-1/B/")]),
    }


def _gates(h1: dict[str, Evaluation], toolkit: Statistics) -> tuple[str, dict[str, object]]:
    dev, val = (h1[sample].daily for sample in WINDOWS)
    dev_active, val_active = dev["position"].ne(0), val["position"].ne(0)
    dev_trade = _mean(dev.loc[dev_active, "desk_net_bp"])
    val_trade = _mean(val.loc[val_active, "desk_net_bp"])
    dev_t, _ = _nw_mean(dev["desk_net_bp"], toolkit)
    stress = _mean(dev.loc[dev_active, "stress_bp"])
    dev_pass = dev_trade is not None and dev_trade > 0 and dev_t is not None and dev_t >= 1.5
    val_pass = val_trade is not None and val_trade > 0
    both = dev_pass and val_pass
    stress_pass = stress is not None and stress > 0
    verdict = "rejected" if not both else "watch" if not stress_pass else "eligible_for_l2"
    gates = {
        "development": {
            "status": "pass" if dev_pass else "triggered",
            "net_bp_per_trade": dev_trade,
            "nw_t": dev_t,
            "required_nw_t": 1.5,
        },
        "validation": {
            "status": "pass" if val_pass else "triggered",
            "net_bp_per_trade": val_trade,
        },
        "stress": {
            "status": ("pass" if stress_pass else "triggered") if both else "not_applicable",
            "development_stress_bp_per_trade": stress,
        },
        "l1_to_l2": {
            "status": "eligible_for_blind_replication" if both else "not_applicable",
            "holdout_executed": False,
        },
    }
    return verdict, gates


def _jsonable(value: object) -> object:
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(item) for item in value]
    if isinstance(value, float | np.floating):
        return float(value) if math.isfinite(value) else None
    if isinstance(value, np.integer):
        return int(value)
    if isinstance(value, np.bool_):
        return bool(value)
    return value


def _trials(evaluations: dict[str, dict[str, Evaluation]], code_hash: str) -> str:
    return "".join(
        json.dumps(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": "net_bp_per_session",
                "value": _mean(evaluation.daily["desk_net_bp"]),
                "unit": "bp",
                "n_obs": len(evaluation.daily),
                "cost_id": "desk-v1",
                "code": code_hash,
                "status": "ok" if len(evaluation.daily) else "failed",
                "note": f"{int(evaluation.daily['position'].ne(0).sum())} priced trades. "
                "See results.json for per-trade P&L, Newey-West t and session reconciliation.",
            },
            allow_nan=False,
        )
        + "\n"
        for cid, samples in evaluations.items()
        for sample, evaluation in samples.items()
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class FlowInputs:
    """Session-local signal inputs and the intraday diagnostic score."""

    features: pd.DataFrame
    fully_corrupted_features: pd.DataFrame
    after_1500_settlement_feature: pd.Series
    classified_root_count: pd.Series
    row_counts: dict[str, int]
    ofi_scores: list[FloatArray]
    zf_contract: pd.DataFrame


def _read_flows(
    calendar: pd.DataFrame, ofi_days: pd.DatetimeIndex, counts: dict[str, int]
) -> FlowInputs:
    rolls = pd.read_parquet(oni1.study_dir() / "rolls.parquet")
    rolls[DATE] = pd.to_datetime(rolls[DATE])
    days = pd.DatetimeIndex(calendar.index)
    afternoon, settlement, corrupted_afternoon, corrupted_settlement = {}, {}, {}, {}
    after_1500, row_counts = {}, {}
    ofi_scores = []
    zf_contract = pd.DataFrame()
    for root in oni1.FLOW_ROOTS:
        flow = _observations(oni1.tickflow_1m(root), days)
        _require(
            len(flow) == counts[f"tickflow_1m/{root}"], f"Manifest flow count mismatch for {root}"
        )
        _check_keys(flow, f"{root} flow")
        _require(
            flow["offset"].eq(0).all() and flow["minute"].between(420, 959).all(),
            f"{root} flow falls outside its own date or the 07:00-16:00 export",
        )
        volumes = flow[VOLUME].to_numpy(dtype=float)
        _require(
            (np.isfinite(volumes) & (volumes >= 0)).all(), f"Invalid classified flow in {root}"
        )
        row_counts[root] = len(flow)
        afternoon[root] = _flow_sums(flow, 780, 960)
        settlement[root] = _flow_sums(flow, 840, 900)
        altered = flow.assign(
            buy_volume=flow["sell_volume"] * 2.5 + 1.0,
            sell_volume=flow["buy_volume"] * 5.0 + 2.0,
            unsigned_volume=flow["unsigned_volume"] * 7.0 + 3.0,
        )
        corrupted_afternoon[root] = _flow_sums(altered, 780, 960)
        corrupted_settlement[root] = _flow_sums(altered, 840, 900)
        later = flow["minute"].ge(900)
        changed_late = flow.assign(**{col: altered[col].where(later, flow[col]) for col in VOLUME})
        after_1500[root] = _flow_sums(changed_late, 840, 900)
        chosen = _ofi_contract(root, ofi_days, rolls, flow)
        ofi_scores.append(_ofi_score_by_root(flow, chosen, root))
        if root == "ZF":
            zf_contract = chosen

    root_count = (
        pd.concat(
            {root: frame["classified"].gt(0) for root, frame in afternoon.items()},
            axis=1,
            sort=True,
        )
        .reindex(calendar.index)
        .eq(True)
        .sum(axis=1)
    )
    return FlowInputs(
        features=_flow_features(afternoon, settlement, calendar),
        fully_corrupted_features=_flow_features(
            corrupted_afternoon, corrupted_settlement, calendar
        ),
        after_1500_settlement_feature=_flow_features(afternoon, after_1500, calendar)[
            "pre_settlement"
        ],
        classified_root_count=root_count,
        row_counts=row_counts,
        ofi_scores=ofi_scores,
        zf_contract=zf_contract,
    )


def _score_rules(
    features: pd.DataFrame,
    paths: dict[str, pd.DataFrame],
    calendar: pd.DataFrame,
    windows: DateWindows,
    rt_desk_bp: float,
) -> dict[str, dict[str, Evaluation]]:
    z = _scale(features)
    positions = _positions(z)
    evaluations: dict[str, dict[str, Evaluation]] = {}
    for rule in VARIANTS:
        reasons = _exclusion_reasons(rule.signal, features[rule.signal], z[rule.signal], calendar)
        evaluations[rule.candidate_id] = {
            sample: _evaluate(
                positions.loc[lo:hi, rule.position],
                reasons.loc[lo:hi],
                paths[rule.path].loc[lo:hi],
                rt_desk_bp,
            )
            for sample in rule.samples
            for lo, hi in [windows[sample]]
        }
    return evaluations


def _evaluate_ofi(
    flows: FlowInputs, ofi_days: pd.DatetimeIndex, days: pd.DatetimeIndex, rt_desk_bp: float
) -> pd.DataFrame:
    bars = _observations(oni1.bars_1m("ZF")[[DATE, "ts", *KEY, "open", "close"]], days)
    return _ofi1b_daily(flows.ofi_scores, bars, flows.zf_contract, ofi_days, rt_desk_bp)


def _diagnostics(
    h1: dict[str, Evaluation],
    features: pd.DataFrame,
    *,
    prices: Prices,
    flows: FlowInputs,
    calendar: pd.DataFrame,
    paths: dict[str, pd.DataFrame],
    ofi_daily: pd.DataFrame,
    windows: DateWindows,
    toolkit: Statistics,
) -> dict[str, object]:
    next_session = calendar["next_session"]
    symbols = prices.contracts["symbol"]
    next_symbol = symbols.reindex(next_session).set_axis(symbols.index)
    rolls = symbols.ne(next_symbol) & symbols.notna() & next_symbol.notna()
    data: dict[str, object] = {}
    flow_price, share = {}, {}
    for sample, bounds in windows.items():
        dates = _slice(calendar, bounds).index
        scored = h1[sample].daily
        active = scored["position"].ne(0)
        mark = prices.endpoints["mark"].loc[dates]
        scored_mark = mark.reindex(scored.index)
        eligible = features.loc[dates]
        flow_price[sample] = _correlation(eligible["strip"], eligible["price"])
        share[sample] = _europe_share(scored, prices, calendar)
        _, se = _nw_mean(scored["desk_net_bp"], toolkit)
        coverage = flows.classified_root_count.loc[eligible.index[eligible["strip"].notna()]]
        data[sample] = {
            "missing_c1_mark_dates": _date_strings(mark.index[mark["ts"].isna()]),
            "fallback_c1_mark_dates": _date_strings(mark.index[mark["fallback_minutes"].gt(0)]),
            "scored_sessions_without_c1_mark": int(scored_mark["ts"].isna().sum()),
            "trades_without_c1_mark": int(scored_mark.loc[active, "ts"].isna().sum()),
            "root_count_on_valid_rsv_days": {
                str(k): int(v) for k, v in coverage.value_counts().items()
            },
            "h1_trades_on_new_front": int(rolls.reindex(scored.index).loc[active].sum()),
            "scored_next_sessions_outside_signal_window": _date_strings(
                scored.index[next_session.reindex(scored.index).gt(bounds[1])]
            ),
            "mean_net_bp_per_trade_for_nw_t_1_5_at_observed_noise": 1.5 * se / float(active.mean())
            if se is not None and active.any()
            else None,
            "unconditional_overnight_yield_sd_bp_on_h1_sessions": float(
                paths["overnight"]["yield_move_bp"].reindex(scored.index).std(ddof=1)
            ),
        }
    return {
        "rsv_vs_1300_1600_zn_yield_move": flow_price,
        "ofi1b_daily_desk_net_correlation": _ofi_diagnostic(ofi_daily, h1, windows, toolkit),
        "share_of_h1_gross_0200_0300": share,
        "data": data,
    }


def _report_results(
    evaluations: dict[str, dict[str, Evaluation]],
    paths: dict[str, pd.DataFrame],
    calendar: pd.DataFrame,
    toolkit: Statistics,
) -> dict[str, object]:
    def summarize(rule: Variant) -> dict[str, object]:
        return {
            sample: {
                **_summary(evaluation.daily, toolkit),
                "audit": _track_audit(evaluation, paths[rule.path], calendar),
            }
            for sample, evaluation in evaluations[rule.candidate_id].items()
        }

    h1 = evaluations[H1_ID]
    zero, contrast = {}, {}
    for sample, evaluation in h1.items():
        daily = evaluation.daily
        zero[sample] = _summary(daily.assign(**dict.fromkeys(daily.columns, 0.0)), toolkit)
        both = daily.join(evaluations[PRICE_ID][sample].daily.add_suffix("_price"), how="inner")
        difference = both["desk_net_bp"] - both["desk_net_bp_price"]
        spread_active = both["position"].ne(0) | both["position_price"].ne(0)
        contrast[sample] = {
            "common_sessions": len(both),
            "h1_desk_net_bp_per_common_session": _mean(both["desk_net_bp"]),
            "price_fade_desk_net_bp_per_common_session": _mean(both["desk_net_bp_price"]),
            "difference": _performance(difference, spread_active, toolkit),
            "concentration": _concentration(difference, spread_active, toolkit),
            "by_year_net_bp_per_session": {
                str(year): float(subset.mean())
                for year, subset in difference.groupby(pd.DatetimeIndex(difference.index).year)
            },
        }
    secondaries = VARIANTS[3:]
    t_values = [
        _nw_mean(evaluations[r.candidate_id]["development"].daily["desk_net_bp"], toolkit)[0]
        for r in secondaries
    ]
    p_values = [float(stats.norm.sf(t)) if t is not None else 1.0 for t in t_values]
    adjusted = toolkit.adjust_pvalues(p_values, "holm")
    verdict, gates = _gates(h1, toolkit)
    return {
        "verdict": verdict,
        "kill_criteria": gates,
        "n_variants_evaluated": 1 + len(secondaries),
        "n_logged_distinct_candidates": len(evaluations),
        "n_trial_records": sum(map(len, evaluations.values())),
        "h1": {
            sample: {
                **_summary(evaluation.daily, toolkit),
                "audit": _track_audit(evaluation, paths["overnight"], calendar),
                "by_side": _side_summary(evaluation.daily, toolkit),
            }
            for sample, evaluation in h1.items()
        },
        "benchmarks": {
            "zero": zero,
            "price_fade": summarize(VARIANTS[1]),
            "always_long": summarize(VARIANTS[2]),
            "h1_minus_price_fade": contrast,
        },
        "secondary": {
            rule.candidate_id: {**summarize(rule), "p_one_sided": p, "holm_p": adj}
            for rule, p, adj in zip(secondaries, p_values, adjusted, strict=True)
        },
        "deflated_sharpe": _deflated_sharpes(evaluations, toolkit),
    }


def main() -> int:
    """Validate inputs and write fixed-unit P&L for the two registered study windows."""
    _known_answers()
    if sys.argv[1:] == ["--self-check"]:
        return 0
    _require(len(sys.argv) == 1, "Expected no arguments or --self-check")
    manifest = oni1.manifest()
    windows = _registered_windows(manifest)
    calendar = _calendar(oni1.sessions(), windows)
    days = pd.DatetimeIndex(calendar.index)
    bars = _observations(oni1.bars_1m("ZN")[[DATE, "ts", *KEY, *OHLC, "is_front"]], days)
    counts = manifest["counts"]
    _require(len(bars) == counts["bars_1m/ZN"], "Manifest ZN minute bar count mismatch")
    _validate_bars(bars)
    front = bars.loc[bars["is_front"]]
    prices = _zn_prices(front, days)
    tick = _dated_ticks(prices.contracts, days.max())
    paths = _trade_paths(prices, tick, calendar)
    costs = desk_cost.load(oni1.study_dir() / "desk_cost.toml")
    rt_desk_bp = costs["ZN"].round_trip_bp(desk_cost.DECISION_K)

    ofi_days = _ofi_days(front)
    flows = _read_flows(calendar, ofi_days, counts)
    price_move = prices.afternoon_yield_bp.where(calendar["weekday"] & ~calendar["early_end"])
    features = flows.features.assign(price=price_move)
    pd.testing.assert_series_equal(features["pre_settlement"], flows.after_1500_settlement_feature)
    corrupted_price = _check_price_independence(
        bars, calendar, features, prices=prices, paths=paths, tick=tick, rt_desk_bp=rt_desk_bp
    )
    _require(
        not flows.fully_corrupted_features.equals(flows.features), "Flow corruption was vacuous"
    )
    checked = _causal_check(features, flows.fully_corrupted_features.assign(price=corrupted_price))

    toolkit = _toolkit()
    evaluations = _score_rules(features, paths, calendar, windows, rt_desk_bp)
    ofi = _evaluate_ofi(flows, ofi_days, days, costs["ZF"].round_trip_bp(desk_cost.DECISION_K))
    diagnostics = _diagnostics(
        evaluations[H1_ID],
        features,
        prices=prices,
        flows=flows,
        calendar=calendar,
        paths=paths,
        ofi_daily=ofi,
        windows=windows,
        toolkit=toolkit,
    )
    code_hash = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    manifest_hash = hashlib.sha256((oni1.study_dir() / "MANIFEST.json").read_bytes()).hexdigest()
    results = {
        "study": "ONI-1",
        "run_id": RUN_ID,
        "code_sha256": code_hash,
        "extract_manifest_sha256": manifest_hash,
        "decision_cost_id": "desk-v1",
        "stress_cost_id": "tick-v1",
        "decision_dv01_usd": UNIT_DV01_USD,
        "windows": {
            sample: _date_strings(pd.DatetimeIndex(bounds)) for sample, bounds in windows.items()
        },
        **_report_results(evaluations, paths, calendar, toolkit),
        "diagnostics": {
            **diagnostics,
            "causality": {
                "status": "passed",
                "known_answer_checks_passed": True,
                "session_suffix_perturbation_cutoffs": checked,
                "zn_ohlc_rows_perturbed": len(bars),
                "tick_flow_rows_perturbed_by_root": flows.row_counts,
                "post_1600_flow_rows_on_own_date": 0,
            },
        },
    }
    (HERE / "results.json").write_text(
        json.dumps(_jsonable(results), indent=2, allow_nan=False) + "\n"
    )
    (HERE / "trials.jsonl").write_text(_trials(evaluations, code_hash))
    return 0


if __name__ == "__main__":
    sys.exit(main())
