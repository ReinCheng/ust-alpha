"""Rebuild the Codex GK-112 statistics, trial ledger and figures from the study extract."""

from __future__ import annotations

import csv
import json
import tomllib
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from itertools import product
from pathlib import Path
from typing import Any, Literal

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
from numpy.typing import NDArray
from scipy import stats

from ustalpha.config import CONFIG_DIR
from ustalpha.data.events import load_events
from ustalpha.studies import gk112

NY = "America/New_York"
NS = 10**9
PRICE_BPS = 10_000
BURN_IN = 24
FEE_USD = 2.50
MDP3_START = date(2015, 11, 20)
QUOTE_START = date(2025, 11, 28)
TRIAL_DATE = "2026-11-30"
PLACEBO_SEED = 112
N_SHUFFLES = 4096
PATH_MINUTES = np.arange(-5, 41)
WINDOW_NAMES = ("development", "validation", "seen")
EVENT_KINDS = ("empsit", "cpi", "ppi", "eci", "ximpim")
HORIZON_MINUTES = (5, 15, 30)
DELAYS_S = (1, 5, 60)
THRESHOLDS = (None, 0.5, 1.0, 2.0)
STRESS_EXTRA_SPREADS = 0.5

# Round 2 section 4B. Set before scoring the short-horizon grid.
CONTINUATION_HORIZONS_MIN = (1, 2, 3)
CONTINUATION_DELAYS_S = (1, 5)
CONTINUATION_THRESHOLDS = (0.5, 1.0, 2.0)
CONTINUATION_ENTRY_WINDOW_S = 5
CONTINUATION_MIN_TRADES = 50
CONTINUATION_SPREAD_TICKS = 1.0

type FloatArray = NDArray[np.float64]
type IntArray = NDArray[np.int64]
type Json = dict[str, Any]
type ReleaseFilter = Literal["all_bls", "cpi_or_empsit"]

CONTINUATION_FILTERS: tuple[ReleaseFilter, ...] = ("all_bls", "cpi_or_empsit")


@dataclass(frozen=True, slots=True)
class Window:
    """Inclusive study dates and their exposure in calendar years."""

    start: date
    end: date

    @property
    def years(self) -> float:
        """Return inclusive calendar days divided by the mean Gregorian year."""
        return ((self.end - self.start).days + 1) / 365.2425

    def mask(self, dates: pd.Series) -> pd.Series:
        """Select dates in the declared window, inclusive on both ends."""
        return dates.between(self.start, self.end)

    def select(self, frame: pd.DataFrame) -> pd.DataFrame:
        """Select this window without rearranging the event rows."""
        return frame.loc[self.mask(frame["session_date"])]


@dataclass(frozen=True, slots=True)
class Contract:
    """Pre-registered face value and approximate modified duration."""

    face_usd: int
    duration_years: float

    @property
    def point_usd(self) -> float:
        """Return the USD value of one price point for one contract."""
        return self.face_usd / 100


CONTRACTS = {
    "ZT": Contract(200_000, 1.9),
    "ZF": Contract(100_000, 4.1),
    "ZN": Contract(100_000, 6.3),
    "TN": Contract(100_000, 8.4),
    "ZB": Contract(100_000, 13.5),
    "UB": Contract(100_000, 18.5),
}


@dataclass(frozen=True, slots=True)
class Spec:
    """Root, horizon in minutes, delay in seconds, z threshold, direction and release set."""

    root: str
    horizon_min: int
    delay_s: int
    threshold: float | None
    continuation: bool = False
    release_filter: ReleaseFilter = "all_bls"

    @property
    def signal_form(self) -> str:
        """Return the registered name for the position rule."""
        return "continuous" if self.threshold is None else "threshold"

    def params(self) -> Json:
        """Return the parameters used to identify one grid cell."""
        params = asdict(self)
        params["signal_form"] = self.signal_form
        if self.continuation:
            params["entry_window_s"] = CONTINUATION_ENTRY_WINDOW_S
        return params


PRIMARY = Spec("ZN", 30, 1, None)


@dataclass(frozen=True, slots=True)
class Tape:
    """Trade-only seconds relative to an anchor, with first and last trade prices in points."""

    seconds: IntArray
    open_points: FloatArray
    close_points: FloatArray


@dataclass(frozen=True, slots=True)
class NwMean:
    """Mean, lag-one HAC standard error and t statistic in event order."""

    mean: float
    se: float
    t: float


@dataclass(frozen=True, slots=True)
class Trial:
    """One development-only grid cell with headline metrics and net returns for DSR."""

    spec: Spec
    summary: Json
    net_pbps: FloatArray
    per_trade: Json


@dataclass(frozen=True, slots=True)
class StudyData:
    """Extract inputs shared by all roots, with the holdout interval absent."""

    windows: dict[str, Window]
    holdout: Window
    events: pd.DataFrame
    schedule: pd.DataFrame
    quotes: pd.DataFrame
    rolls: pd.DataFrame
    degraded: set[date]
    rules: pd.DataFrame


def require_utc_ns(values: pd.Series) -> IntArray:
    """Return UTC nanoseconds, rejecting timezone-naive timestamps and missing times."""
    index = pd.DatetimeIndex(values)
    if str(index.tz) != "UTC" or index.hasnans:
        raise ValueError("Expected complete UTC timestamps")
    return index.as_unit("ns").asi8


def dates_of(values: pd.Series) -> pd.Series:
    """Normalize a column of session labels to Python dates."""
    return pd.to_datetime(values).dt.date


def iso_dates(values: Sequence[date]) -> list[str]:
    """Serialize a list of session dates for the audit."""
    return [value.isoformat() for value in values]


def checked_events(events: pd.DataFrame, schedule: pd.DataFrame, unseen: Window) -> pd.DataFrame:
    """Verify the extract's date, timestamp and release labels with the bundled calendar."""
    require_utc_ns(events["time_utc"])
    if unseen.mask(events["session_date"]).any():
        raise ValueError("Holdout rows found in the event extract")
    if events["session_date"].duplicated().any() or not events["time_utc"].is_monotonic_increasing:
        raise ValueError("Release mornings must be unique and ordered")
    local = schedule["time_utc"].dt.tz_convert(NY)
    registered = schedule.loc[
        local.dt.strftime("%H:%M").eq("08:30") & schedule["event"].isin(EVENT_KINDS)
    ]
    expected = registered.groupby("session_date", as_index=False).agg(
        time_utc=("time_utc", "first"), kinds=("event", lambda group: "+".join(sorted(set(group))))
    )
    pd.testing.assert_frame_equal(events, expected, check_dtype=False)
    return events


def quality_mask(rules: pd.DataFrame, root: str, dates: pd.Series, action: str) -> pd.Series:
    """Flag blacklisted or separately classified dates for this root's 1s/1m study."""
    bad = pd.Series(False, index=dates.index)
    for row in rules.itertuples(index=False):
        if (
            row.action == action
            and row.root in {"*", root}
            and row.schema in {"*", "ohlcv-1s", "ohlcv-1m", "bbo-1s"}
        ):
            bad |= dates.between(
                date.fromisoformat(str(row.date_from)), date.fromisoformat(str(row.date_to))
            )
    return bad


def eligible_sessions(
    mornings: pd.DataFrame,
    fronts: pd.DataFrame,
    degraded: set[date],
    rules: pd.DataFrame,
    root: str,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Apply release-day UTC data quality, contract availability and roll masks before returns."""
    days = mornings.merge(fronts, on="session_date", how="left", validate="one_to_one")
    dates = days["session_date"]
    old_contract = quality_mask(rules, root, dates, "separate")
    reasons = np.select(
        [
            days["time_utc"].dt.date.isin(degraded),
            quality_mask(rules, root, dates, "exclude"),
            old_contract,
            days["front_id"].isna(),
            days["rolled"].eq(True),
        ],
        [
            "degraded_utc_day",
            "blacklist",
            "previous_tn_contract",
            "no_front_reference",
            "roll_session",
        ],
        default="",
    )
    return days.loc[reasons == ""].copy(), days.assign(exclusion=reasons)


def request_windows(mornings: pd.DataFrame, end_s: int, before_s: int) -> pd.DataFrame:
    """Build one UTC half-open range-join window per session, keyed by ISO date."""
    return pd.DataFrame(
        {
            "key": mornings["session_date"].astype(str),
            "start": mornings["time_utc"] - pd.Timedelta(seconds=before_s),
            "end": mornings["time_utc"] + pd.Timedelta(seconds=end_s),
        }
    )


def session_tapes(raw: pd.DataFrame, mornings: pd.DataFrame) -> dict[str, Tape]:
    """Check one-second trade bars, then index them by date and seconds from the anchor."""
    ts_ns = require_utc_ns(raw["ts"])
    if (ts_ns % NS).any() or raw.duplicated(["key", "ts"]).any():
        raise ValueError("Non-second or duplicate timestamp in the 1s bars")
    prices = raw[["open", "high", "low", "close"]].to_numpy(dtype=np.float64)
    if not np.isfinite(prices).all() or (prices <= 0).any() or raw["volume"].le(0).any():
        raise ValueError("Invalid price or volume in the trade bars")
    del prices
    anchor_by_key = mornings.set_index(mornings["session_date"].astype(str))
    anchor_ns = raw["key"].map(
        pd.Series(require_utc_ns(anchor_by_key["time_utc"]), index=anchor_by_key.index)
    )
    if anchor_ns.isna().any() or not raw["key"].eq(raw["session_date"].astype(str)).all():
        raise ValueError("A trade window crosses a CME session or has an unknown key")
    if not raw["instrument_id"].eq(raw["key"].map(anchor_by_key["front_id"])).all():
        raise ValueError("A trade window crosses contracts or differs from the roll reference")
    seconds = (ts_ns - anchor_ns.to_numpy(dtype=np.int64)) // NS
    open_points = raw["open"].to_numpy(dtype=np.float64)
    close_points = raw["close"].to_numpy(dtype=np.float64)
    tapes = {}
    for key, idx in raw.groupby("key", sort=False).indices.items():
        s = seconds[idx]
        if (np.diff(s) <= 0).any():
            raise ValueError(f"Non-increasing seconds on {key}")
        tapes[str(key)] = Tape(s, open_points[idx], close_points[idx])
    return tapes


def first_minute(tape: Tape | None) -> tuple[float, float, float, float]:
    """Return P-, r1 in price bps and pre/first-minute seconds, using only seconds < 60."""
    if tape is not None:
        pre_start, release, feature_end = tape.seconds.searchsorted([-60, 0, 60])
        if pre_start < release:
            pre_points = float(tape.close_points[release - 1])
            pre_s = float(tape.seconds[release - 1])
            if release < feature_end:
                first_points = float(tape.close_points[feature_end - 1])
                first_s = float(tape.seconds[feature_end - 1])
                return (
                    pre_points,
                    PRICE_BPS * (first_points - pre_points) / pre_points,
                    pre_s,
                    first_s,
                )
            return pre_points, np.nan, pre_s, np.nan
    return np.nan, np.nan, np.nan, np.nan


def event_features(
    mornings: pd.DataFrame, tapes: dict[str, Tape], seen_start: date
) -> pd.DataFrame:
    """Build clipped scores from the completed first minute and 24 strictly earlier events."""
    ordered = mornings.sort_values("time_utc", ignore_index=True)
    moves = [first_minute(tapes.get(day.isoformat())) for day in ordered["session_date"]]
    points = pd.DataFrame(
        moves, columns=["pre_points", "r1_pbps", "pre_s", "first_s"], index=ordered.index
    )
    features = ordered.join(points).dropna(subset=["pre_points"]).copy()
    segment = features["session_date"].ge(seen_start)
    scale = (
        features["r1_pbps"]
        .abs()
        .groupby(segment)
        .transform(lambda moves: moves.rolling(BURN_IN, min_periods=BURN_IN).median().shift(1))
    )
    features["history_events"] = features.groupby(segment).cumcount()
    half_tick_pbps = 0.5 * PRICE_BPS * features["tick_points"] / features["pre_points"]
    features["scale_floor_used"] = scale.eq(0)
    features["scale_pbps"] = scale.mask(features["scale_floor_used"], half_tick_pbps)
    features["z1"] = (features["r1_pbps"] / features["scale_pbps"]).clip(-5, 5)
    return features


def next_release_offsets(mornings: pd.DataFrame, schedule: pd.DataFrame) -> dict[date, int]:
    """Return the next different release time that day in whole UTC seconds after the anchor."""
    later = mornings[["session_date", "time_utc"]].merge(
        schedule[["session_date", "time_utc"]], on="session_date", suffixes=("_anchor", "_calendar")
    )
    offset = (later["time_utc_calendar"] - later["time_utc_anchor"]).dt.total_seconds()
    minima = later.assign(offset_s=offset).loc[offset > 0].groupby("session_date")["offset_s"].min()
    return {date.fromisoformat(str(day)): int(seconds) for day, seconds in minima.items()}


def forward_prices(
    tape: Tape, horizon_min: int, delay_s: int, next_release_s: int | None
) -> tuple[float, float, float, float, int, bool]:
    """Return entry open and exit close in points, timestamps and deadline in anchor seconds."""
    decision_s = 60 + delay_s
    deadline_s = decision_s + 60 * horizon_min
    shortened = next_release_s is not None and decision_s <= next_release_s <= deadline_s
    if next_release_s is not None and shortened:
        deadline_s = next_release_s - 1
    lo = tape.seconds.searchsorted(decision_s, side="left")
    hi = tape.seconds.searchsorted(deadline_s, side="left") - 1
    if lo > hi:
        return np.nan, np.nan, np.nan, np.nan, deadline_s, shortened
    if lo == hi:
        return (
            float(tape.open_points[lo]),
            np.nan,
            float(tape.seconds[lo]),
            np.nan,
            deadline_s,
            shortened,
        )
    return (
        float(tape.open_points[lo]),
        float(tape.close_points[hi]),
        float(tape.seconds[lo]),
        float(tape.seconds[hi]),
        deadline_s,
        shortened,
    )


def event_labels(
    features: pd.DataFrame, tapes: dict[str, Tape], offsets: dict[date, int], spec: Spec
) -> pd.DataFrame:
    """Form same-contract post-decision labels with entry and exit timed from each anchor."""
    labels = [
        forward_prices(tapes[day.isoformat()], spec.horizon_min, spec.delay_s, offsets.get(day))
        for day in features["session_date"]
    ]
    prices = pd.DataFrame(
        labels,
        columns=["entry_points", "exit_points", "entry_s", "exit_s", "deadline_s", "shortened"],
        index=features.index,
    )
    prices["fwd_pbps"] = (
        PRICE_BPS * (prices["exit_points"] - prices["entry_points"]) / prices["entry_points"]
    )
    return features.join(prices)


def signal_position(z1: pd.Series, spec: Spec) -> pd.Series:
    """Return the signed size in contract units from the pre-decision score."""
    direction = z1 if spec.continuation else -z1
    if spec.threshold is None:
        return direction
    return np.sign(direction).where(direction.abs().ge(spec.threshold), 0.0)


def strategy_pnl(
    labels: pd.DataFrame, spec: Spec, spread_ticks: float, slippage_spreads: float = 0.0
) -> pd.DataFrame:
    """Apply size and event-specific costs in USD and price bps, including eligible flats."""
    scored = labels.dropna(subset=["z1"]).copy()
    if spec.continuation:
        have_entry = scored["entry_s"].lt(60 + spec.delay_s + CONTINUATION_ENTRY_WINDOW_S)
        fill_columns = ["entry_points", "exit_points", "entry_s", "exit_s", "fwd_pbps"]
        scored.loc[~have_entry, fill_columns] = np.nan
    else:
        scored = scored.dropna(subset=["fwd_pbps"])
    position = signal_position(scored["z1"], spec).where(scored["entry_s"].notna(), 0.0)
    contract = CONTRACTS[spec.root]
    cost_usd = (
        spread_ticks * (1 + slippage_spreads) * scored["tick_points"] * contract.point_usd + FEE_USD
    )
    cost_pbps = PRICE_BPS * cost_usd / (scored["entry_points"] * contract.point_usd)
    active = position.ne(0)
    gross_pbps = position * scored["fwd_pbps"]
    gross_usd = position * (scored["exit_points"] - scored["entry_points"]) * contract.point_usd
    return scored.assign(
        position=position,
        cost_pbps_roundtrip=cost_pbps,
        gross_pbps=gross_pbps.where(active, 0.0),
        net_pbps=(gross_pbps - position.abs() * cost_pbps).where(active, 0.0),
        gross_usd=gross_usd.where(active, 0.0),
        net_usd=(gross_usd - position.abs() * cost_usd).where(active, 0.0),
    )


def assert_causal_features(
    raw: pd.DataFrame, mornings: pd.DataFrame, seen_start: date, features: pd.DataFrame
) -> list[str]:
    """Change every future 1s bar and truncate at three real decisions, then rerun the feature."""
    ready = features.dropna(subset=["z1"])
    ready_pre_seen = ready.loc[ready["session_date"].lt(seen_start)]
    candidates = ready_pre_seen.iloc[[0, len(ready_pre_seen) // 2, -1]]
    candidates = pd.concat([candidates, ready.loc[ready["session_date"].ge(seen_start)].head(1)])
    rng = np.random.default_rng(0)
    for decision_date, release in candidates[["session_date", "time_utc"]].itertuples(
        index=False, name=None
    ):
        decision = release + pd.Timedelta(seconds=61)
        past = raw["ts"].lt(decision)
        prices = ["open", "high", "low", "close"]
        altered = raw.copy()
        factors = rng.uniform(2.0, 3.0, size=int((~past).sum()))
        altered.loc[~past, prices] = altered.loc[~past, prices].to_numpy() * factors[:, None]
        altered.loc[~past, "volume"] *= 7
        perturbed = event_features(mornings, session_tapes(altered, mornings), seen_start)
        future = features["session_date"].gt(decision_date)
        if future.any() and perturbed.loc[future, "r1_pbps"].equals(
            features.loc[future, "r1_pbps"]
        ):
            raise AssertionError("Corruption did not change any subsequent first-minute moves")
        expected = features.loc[
            features["session_date"].le(decision_date),
            ["r1_pbps", "scale_pbps", "scale_floor_used", "z1"],
        ]
        truncated = event_features(mornings, session_tapes(raw.loc[past], mornings), seen_start)
        for actual in (perturbed, truncated):
            pd.testing.assert_frame_equal(
                expected, actual.loc[expected.index, expected.columns], check_exact=True
            )
    return iso_dates(candidates["session_date"].tolist())


def nw_sum_squares(scores: FloatArray) -> float:
    """Return the lag-one Bartlett HAC sum with kernel weight 1/2 and no df correction."""
    return float(scores @ scores + scores[1:] @ scores[:-1])


def nw_mean(values: FloatArray) -> NwMean:
    """Return mean and NW(1) t for observations in chronological order."""
    if len(values) == 0 or not np.isfinite(values).all():
        return NwMean(np.nan, np.nan, np.nan)
    mean = float(np.mean(values))
    if len(values) < 2 or values.max() == values.min():
        return NwMean(mean, np.nan, np.nan)
    se = np.sqrt(nw_sum_squares(values - mean)) / len(values)
    return NwMean(mean, float(se), float(mean / se) if se > 0 else np.nan)


def rank_ic(signal: FloatArray, forward_pbps: FloatArray) -> tuple[float, float]:
    """Return Spearman IC and the NW(1) t of the event-level rank regression slope."""
    if len(signal) < 2 or signal.max() == signal.min() or forward_pbps.max() == forward_pbps.min():
        return np.nan, np.nan
    x, y = stats.rankdata(signal), stats.rankdata(forward_pbps)
    x, y = x - x.mean(), y - y.mean()
    xx = float(x @ x)
    xy = float(x @ y)
    slope = xy / xx
    se = np.sqrt(nw_sum_squares(x * (y - slope * x))) / xx
    return xy / np.sqrt(xx * (y @ y)), float(slope / se) if len(x) > 2 and se > 0 else np.nan


def sample_sharpe(values: FloatArray) -> float:
    """Return the unannualized mean divided by the event-level sample standard deviation."""
    if len(values) < 2 or values.max() == values.min():
        return np.nan
    return float(np.mean(values) / np.std(values, ddof=1))


def summarize(scored: pd.DataFrame, years: float) -> Json:
    """Return the eleven registered metrics, with zero-position events included."""
    n = len(scored)
    net_pbps = scored["net_pbps"].to_numpy(dtype=np.float64)
    paired = scored.dropna(subset=["fwd_pbps"])
    forward_pbps = paired["fwd_pbps"].to_numpy(dtype=np.float64)
    position = paired["position"].to_numpy(dtype=np.float64)
    r1_pbps = paired["r1_pbps"].to_numpy(dtype=np.float64)
    ic, ic_t = rank_ic(position, forward_pbps)
    mean_test = nw_mean(net_pbps)
    slope = np.nan
    if len(r1_pbps) > 1 and r1_pbps.max() > r1_pbps.min():
        centered = r1_pbps - r1_pbps.mean()
        slope = float(centered @ (forward_pbps - forward_pbps.mean()) / (centered @ centered))
    return {
        "n_events": n,
        "mean_net_pbps": mean_test.mean,
        "median_net_pbps": float(np.median(net_pbps)) if n else np.nan,
        "nw_t": mean_test.t,
        "hit_rate": float(np.mean(net_pbps > 0)) if np.isfinite(mean_test.mean) else np.nan,
        "sharpe_ann": sample_sharpe(net_pbps) * np.sqrt(n / years),
        "ic_spearman": ic,
        "ic_nw_t": ic_t,
        "slope_fwd_on_r1": slope,
        "mean_gross_pbps": scored["gross_pbps"].mean(skipna=False),
        "cost_pbps_roundtrip": scored["cost_pbps_roundtrip"].mean(),
    }


def per_trade_means(scored: pd.DataFrame) -> Json:
    """Report gross and net price-bp means over executed nonzero positions, at actual size."""
    active = scored.loc[scored["position"].ne(0)]
    return {
        "n_trades": len(active),
        "mean_gross_pbps": active["gross_pbps"].mean(skipna=False),
        "mean_net_pbps": active["net_pbps"].mean(skipna=False),
    }


def pnl_details(scored: pd.DataFrame, spec: Spec) -> Json:
    """Report tails, uncertainty, fill timing and mean size-adjusted USD and price-equivalent bp."""
    net_pbps = scored["net_pbps"].to_numpy(dtype=np.float64)
    test = nw_mean(net_pbps)
    worst_count = int(np.ceil(0.1 * len(scored)))
    entry_wait_s = scored["entry_s"] - (60 + spec.delay_s)
    exit_gap_s = scored["deadline_s"] - (scored["exit_s"] + 1)
    return {
        "n_active": int(scored["position"].ne(0).sum()),
        "per_trade": per_trade_means(scored),
        "worst_decile_mean_net_pbps": float(np.sort(net_pbps)[:worst_count].mean())
        if worst_count
        else np.nan,
        "net_pbps_p10": scored["net_pbps"].quantile(0.1),
        "mean_net_pbps_ci95": [test.mean - 1.96 * test.se, test.mean + 1.96 * test.se],
        "gross_nw_t": nw_mean(scored["gross_pbps"].to_numpy(dtype=np.float64)).t,
        "mean_gross_usd": scored["gross_usd"].mean(),
        "mean_net_usd": scored["net_usd"].mean(),
        "mean_net_yield_equivalent_bp": test.mean / CONTRACTS[spec.root].duration_years,
        "mean_weighted_cost_pbps": (
            scored["position"].abs() * scored["cost_pbps_roundtrip"]
        ).mean(),
        "n_entry_late": int(entry_wait_s.gt(0).sum()),
        "max_entry_wait_s": entry_wait_s.max(),
        "n_exit_stale": int(exit_gap_s.gt(0).sum()),
        "max_exit_gap_s": exit_gap_s.max(),
    }


def quote_sample(quotes: pd.DataFrame, mornings: pd.DataFrame, root: str) -> Json:
    """Estimate one full quoted spread per round trip and describe quoted size in contracts."""
    end = mornings["session_date"].max()
    q = quotes.loc[quotes["root"].eq(root) & quotes["session_date"].between(QUOTE_START, end)]
    q = q.merge(
        mornings[["session_date", "front_id", "tick_points"]],
        on="session_date",
        validate="many_to_one",
    )
    require_utc_ns(q["ts"])
    clock = q["ts"].dt.tz_convert(NY)
    if (
        not q["session_date"].eq(clock.dt.date).all()
        or not q["instrument_id"].eq(q["front_id"]).all()
    ):
        raise ValueError(f"Quote timestamps or contracts do not agree for {root}")
    local_sec = clock.dt.hour * 3600 + clock.dt.minute * 60 + clock.dt.second
    start_s = 8 * 3600 + 31 * 60
    end_s = 9 * 3600 + 60
    inside = local_sec.ge(start_s) & local_sec.lt(end_s)
    raw = q.assign(local_sec=local_sec).loc[inside]
    valid = raw["bid_px_00"].gt(0) & raw["ask_px_00"].ge(raw["bid_px_00"])
    valid &= raw["ask_sz_00"].gt(0) & raw["bid_sz_00"].gt(0)
    sample = raw.loc[valid]
    if sample.empty or sample["ts"].duplicated().any():
        raise ValueError(f"Missing or duplicated calibration quotes for {root}")
    spread_points = sample["ask_px_00"] - sample["bid_px_00"]
    ticks = spread_points / sample["tick_points"]
    two_sided_size = sample[["bid_sz_00", "ask_sz_00"]].min(axis=1)
    entry = sample["local_sec"].eq(start_s + 1)
    return {
        "median_spread_ticks": float(ticks.median()),
        "p90_spread_ticks": float(ticks.quantile(0.9)),
        "max_spread_ticks": float(ticks.max()),
        "n_quotes": len(sample),
        "n_dates": int(sample["session_date"].nunique()),
        "first_date": sample["session_date"].min().isoformat(),
        "last_date": sample["session_date"].max().isoformat(),
        "n_invalid": len(raw) - len(sample),
        "median_min_bid_ask_size_contracts": float(two_sided_size.median()),
        "entry_n_quotes": int(entry.sum()),
        "entry_median_spread_ticks": float(ticks.loc[entry].median()),
        "entry_median_min_bid_ask_size_contracts": float(two_sided_size.loc[entry].median()),
        "entry_p10_min_bid_ask_size_contracts": float(two_sided_size.loc[entry].quantile(0.1)),
    }


def audit_minutes(
    minute: pd.DataFrame,
    raw: pd.DataFrame,
    mornings: pd.DataFrame,
    fronts: pd.DataFrame,
    holdout: Window,
) -> Json:
    """Audit timing and roll metadata, and compare occupied 1s-derived and native trade minutes."""
    require_utc_ns(minute["ts"])
    require_utc_ns(minute["available_at"])
    if (
        minute["ts"].duplicated().any()
        or not (minute["available_at"] - minute["ts"]).eq(pd.Timedelta(minutes=1)).all()
    ):
        raise ValueError("Duplicate 1m bars or inconsistent availability times")
    flags = minute.groupby("session_date", as_index=False).agg(
        first_id=("instrument_id", "min"),
        last_id=("instrument_id", "max"),
        first_roll=("roll_session", "min"),
        last_roll=("roll_session", "max"),
    )
    if holdout.mask(flags["session_date"]).any():
        raise ValueError("Holdout rows found in the minute extract")
    flagged = flags.merge(fronts, on="session_date", how="left", validate="one_to_one")
    if not (
        flagged["first_id"].eq(flagged["front_id"])
        & flagged["last_id"].eq(flagged["front_id"])
        & flagged["first_roll"].eq(flagged["rolled"])
        & flagged["last_roll"].eq(flagged["rolled"])
    ).all():
        raise ValueError("1m instrument or roll flag differs from the roll reference")
    expected = (require_utc_ns(mornings["time_utc"])[:, None] + 60 * NS * np.arange(-5, 31)).ravel()
    minute_index = pd.to_datetime(expected, utc=True, unit="ns")
    assembled = raw.groupby(raw["ts"].dt.floor("min"), sort=False).agg(
        close=("close", "last"), volume=("volume", "sum")
    )
    one_sec = assembled.reindex(minute_index)
    native = minute.set_index("ts")[["close", "volume"]].reindex(minute_index)
    one_sec_present = one_sec["close"].notna()
    native_present = native["close"].notna()
    overlap = one_sec_present & native_present
    mismatch = overlap & one_sec["close"].ne(native["close"])
    volume_mismatch = overlap & one_sec["volume"].ne(native["volume"])
    return {
        "minute_rows": len(minute),
        "minute_raw_ts_sorted": bool(minute["ts"].is_monotonic_increasing),
        "observed_sessions": len(flags),
        "weekend_session_dates": iso_dates(
            sorted(day for day in flags["session_date"] if day.weekday() >= 5)
        ),
        "roll_flag_disagreements": 0,
        "expected_release_minutes_0825_to_0901": len(minute_index),
        "occupied_1s_derived_minutes": int(one_sec_present.sum()),
        "occupied_native_minutes": int(native_present.sum()),
        "missing_minutes_in_both": int((~one_sec_present & ~native_present).sum()),
        "first_missing_both_times_utc": [
            ts.isoformat() for ts in minute_index[~one_sec_present & ~native_present][:8]
        ],
        "n_overlapping_minutes": int(overlap.sum()),
        "close_disagreements": int(mismatch.sum()),
        "volume_disagreements": int(volume_mismatch.sum()),
        "first_close_disagreement_times_utc": [ts.isoformat() for ts in minute_index[mismatch][:8]],
    }


def daily_rv(minute: pd.DataFrame, fronts: pd.DataFrame, rules: pd.DataFrame) -> pd.DataFrame:
    """Sum squared consecutive within-session log returns, excluding quality flags and rolls."""
    panel = minute[
        ["ts", "available_at", "session_date", "instrument_id", "close", "degraded"]
    ].sort_values("ts")
    close_points = panel["close"].to_numpy(dtype=np.float64)
    if not np.isfinite(close_points).all() or (close_points <= 0).any():
        raise ValueError("Nonpositive or nonfinite native 1m close")
    contiguous = panel["ts"].diff().eq(pd.Timedelta(minutes=1))
    contiguous &= panel["session_date"].eq(panel["session_date"].shift())
    contiguous &= panel["instrument_id"].eq(panel["instrument_id"].shift())
    squared = np.log(panel["close"]).diff().pow(2).where(contiguous)
    daily = (
        panel.assign(squared=squared)
        .groupby("session_date", as_index=False)
        .agg(
            available_at=("available_at", "max"),
            degraded=("degraded", "any"),
            variance=("squared", lambda values: values.sum(min_count=1)),
        )
    )
    daily = daily.merge(
        fronts[["session_date", "rolled"]], on="session_date", validate="one_to_one"
    )
    keep = (
        ~daily["degraded"]
        & ~daily["rolled"]
        & ~quality_mask(rules, "ZN", daily["session_date"], "exclude")
        & daily["session_date"].map(date.weekday).lt(5)
    )
    return daily.loc[keep].dropna(subset=["variance"]).sort_values("session_date")


def causal_vol_regimes(
    features: pd.DataFrame, daily: pd.DataFrame, development: Window, seen_start: date
) -> tuple[pd.DataFrame, Json]:
    """Classify vol from completed sessions using two fixed development tercile cutoffs."""
    output = features.copy()
    output["vol_20d_pbps"] = np.nan
    for observed_after_gap in (False, True):
        history = daily.loc[daily["session_date"].ge(seen_start).eq(observed_after_gap)]
        past_days = output.loc[output["session_date"].ge(seen_start).eq(observed_after_gap)]
        if history.empty or past_days.empty:
            continue
        history = history.assign(
            vol_20d_pbps=PRICE_BPS * np.sqrt(history["variance"].rolling(20).mean())
        )
        prior = history["session_date"].searchsorted(past_days["session_date"], side="left") - 1
        matched = history.iloc[prior].set_axis(past_days.index)
        completed = (prior >= 0) & matched["available_at"].lt(past_days["time_utc"])
        output.loc[past_days.index, "vol_20d_pbps"] = matched["vol_20d_pbps"].where(completed)
    vol_pbps = output["vol_20d_pbps"]
    dev_vol = development.select(output).dropna(subset=["z1", "vol_20d_pbps"])["vol_20d_pbps"]
    if dev_vol.empty:
        raise ValueError("Cannot fit tercile cutoffs without any development volatility estimates")
    lower, upper = dev_vol.quantile([1 / 3, 2 / 3])
    valid = vol_pbps.notna()
    output["vol_tercile"] = np.select(
        [valid & vol_pbps.le(lower), valid & vol_pbps.le(upper), valid],
        ["low", "middle", "high"],
        default="unclassified",
    )
    return output, {
        "n_development_vol_estimates": len(dev_vol),
        "lower_pbps": lower,
        "upper_pbps": upper,
    }


def attrition(
    session_audit: pd.DataFrame,
    tapes: dict[str, Tape],
    features: pd.DataFrame,
    labels: pd.DataFrame,
    scored: pd.DataFrame,
    *,
    windows: dict[str, Window],
) -> Json:
    """Count release exclusions, feature gaps, burn-in and target losses."""
    out = {}
    for name, w in windows.items():
        cases, f, d = (w.select(frame) for frame in (session_audit, features, labels))
        s = w.select(scored)
        burn_in = f.loc[f["history_events"].lt(BURN_IN), "session_date"]
        base = cases.loc[cases["exclusion"].eq("")]
        with_bars = base["session_date"].astype(str).isin(tapes)
        no_pre = base.loc[~base["session_date"].isin(f["session_date"])]
        out[name] = {
            "n_calendar_mornings": len(cases),
            "session_exclusions": cases.loc[cases["exclusion"].ne(""), "exclusion"]
            .value_counts()
            .to_dict(),
            "degraded_dates": iso_dates(
                cases.loc[cases["exclusion"].eq("degraded_utc_day"), "session_date"].tolist()
            ),
            "roll_dates": iso_dates(
                cases.loc[cases["exclusion"].eq("roll_session"), "session_date"].tolist()
            ),
            "no_front_dates_preview": iso_dates(
                cases.loc[cases["exclusion"].eq("no_front_reference"), "session_date"]
                .head(8)
                .tolist()
            ),
            "n_no_1s_bars_in_window": int((~with_bars).sum()),
            "n_no_trade_0829_to_0830_with_bars": int(with_bars.sum() - len(f)),
            "first_no_pre_trade_dates": iso_dates(no_pre["session_date"].head(8).tolist()),
            "n_in_E": len(f),
            "n_no_first_minute_trade": int(f["r1_pbps"].isna().sum()),
            "n_burn_in": len(burn_in),
            "last_burn_in_date": burn_in.iloc[-1].isoformat() if len(burn_in) else None,
            "n_incomplete_scale_after_burn_in": int(
                (f["history_events"].ge(BURN_IN) & f["scale_pbps"].isna()).sum()
            ),
            "n_zero_scale": int(f["scale_floor_used"].sum()),
            "n_z1_ready": int(f["z1"].notna().sum()),
            "n_z1_ready_no_label": int((d["z1"].notna() & d["fwd_pbps"].isna()).sum()),
            "n_exit_shortened_for_release": int(d["shortened"].sum()),
            "n_scored": len(s),
            "first_scored_date": s["session_date"].iloc[0].isoformat() if len(s) else None,
        }
    return out


def summarize_windows(scored: pd.DataFrame, windows: dict[str, Window]) -> Json:
    """Summarize each named window independently in its own calendar years."""
    return {
        name: summarize(windows[name].select(scored), windows[name].years) for name in WINDOW_NAMES
    }


def by_subset(primary: pd.DataFrame, data: StudyData) -> Json:
    """Summarize the primary by exact release set, year, causal vol tercile and MDP era."""
    windows = data.windows
    by_kind = {
        str(kind): summarize_windows(primary.loc[primary["kinds"].eq(kind)], windows)
        for kind in sorted(data.events["kinds"].unique())
    }
    by_vol = {
        str(key): summarize_windows(rows, windows) for key, rows in primary.groupby("vol_tercile")
    }
    by_year = {}
    for year, rows in primary.groupby(primary["session_date"].map(lambda day: day.year)):
        window = next(
            window for window in windows.values() if window.mask(rows["session_date"]).all()
        )
        active = Window(max(window.start, date(year, 1, 1)), min(window.end, date(year, 12, 31)))
        by_year[str(year)] = summarize(rows, active.years)
    by_era: Json = {"MDP2": {}, "MDP3": {}}
    last_mdp2 = MDP3_START - timedelta(days=1)
    for name in WINDOW_NAMES:
        window = windows[name]
        for era, subwindow in (
            ("MDP2", Window(window.start, min(last_mdp2, window.end))),
            ("MDP3", Window(max(MDP3_START, window.start), window.end)),
        ):
            if subwindow.start <= subwindow.end:
                by_era[era][name] = summarize(subwindow.select(primary), subwindow.years)
    return {"by_kind": by_kind, "by_year": by_year, "by_vol_tercile": by_vol, "by_era": by_era}


def holm(p_values: FloatArray) -> FloatArray:
    """Apply Holm step-down to all preregistered cells, with untestable cells counted as p=1."""
    p = np.where(np.isfinite(p_values), p_values, 1.0)
    order = np.argsort(p, kind="stable")
    adjusted = np.empty_like(p)
    adjusted[order] = np.minimum(1.0, np.maximum.accumulate(p[order] * np.arange(len(p), 0, -1)))
    return adjusted


def family_results(trials: list[Trial]) -> tuple[list[Json], Json]:
    """Report full-family NW Holm tests and DSR for the top development net Sharpe."""
    ic_t = np.array([trial.summary["ic_nw_t"] for trial in trials], dtype=np.float64)
    net_t = np.array([trial.summary["nw_t"] for trial in trials], dtype=np.float64)
    p_ic = 2 * stats.norm.sf(np.abs(ic_t))
    p_net = stats.norm.sf(net_t)
    adjusted_ic, adjusted_net = holm(p_ic), holm(p_net)
    records = [
        {
            **trial.spec.params(),
            "window": "development",
            **trial.summary,
            "p_rank_ic_two_sided": p_ic[i],
            "holm_p_rank_ic": adjusted_ic[i],
            "p_net_one_sided": p_net[i],
            "holm_p_net": adjusted_net[i],
            "n_active": trial.per_trade["n_trades"],
            "per_trade": trial.per_trade,
        }
        for i, trial in enumerate(trials)
    ]
    best_index = max(range(len(trials)), key=lambda i: trials[i].summary["sharpe_ann"])
    best = trials[best_index]
    sr = sample_sharpe(best.net_pbps)
    cell_sharpes = np.array([sample_sharpe(trial.net_pbps) for trial in trials])
    dispersion = float(np.nanstd(cell_sharpes, ddof=1))
    n_cells = len(trials)
    expected_max = dispersion * (
        (1 - np.euler_gamma) * stats.norm.ppf(1 - 1 / n_cells)
        + np.euler_gamma * stats.norm.ppf(1 - 1 / (n_cells * np.e))
    )
    skew = stats.skew(best.net_pbps, bias=False)
    kurtosis = stats.kurtosis(best.net_pbps, fisher=False, bias=False)
    denominator = np.sqrt(1 - skew * sr + (kurtosis - 1) * sr**2 / 4)
    dsr = stats.norm.cdf((sr - expected_max) * np.sqrt(len(best.net_pbps) - 1) / denominator)
    return records, {
        "family_n": n_cells,
        "development_only": True,
        "n_holm_rank_ic_below_005": int(np.sum(adjusted_ic < 0.05)),
        "n_holm_positive_net_below_005": int(np.sum(adjusted_net < 0.05)),
        "min_holm_p_rank_ic": float(adjusted_ic.min()),
        "min_holm_p_net": float(adjusted_net.min()),
        "best_secondary_by_net_sharpe_ann": records[best_index],
        "best_sharpe_per_event": sr,
        "trial_sharpe_std_per_event": dispersion,
        "expected_null_max_sharpe_per_event": expected_max,
        "best_net_skew": skew,
        "best_net_pearson_kurtosis": kurtosis,
        "best_deflated_sharpe_probability": dsr,
    }


def placebo_anchors(
    events: pd.DataFrame, windows: dict[str, Window]
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Create all non-release weekdays at 08:30 and seeded pseudo-minutes on release days."""
    weekdays = pd.DatetimeIndex(
        np.concatenate(
            [pd.bdate_range(windows[name].start, windows[name].end) for name in WINDOW_NAMES]
        )
    )
    clock = weekdays[~np.isin(weekdays.date, events["session_date"])]
    same_clock = pd.DataFrame(
        {
            "session_date": clock.date,
            "time_utc": (clock + pd.Timedelta(hours=8, minutes=30))
            .tz_localize(NY)
            .tz_convert("UTC"),
        }
    )
    rng = np.random.default_rng(PLACEBO_SEED)
    offsets = rng.integers(60, 181, size=len(events))
    random_minute = events.assign(
        time_utc=events["time_utc"] + pd.to_timedelta(offsets, unit="min")
    )
    return same_clock, random_minute


def randomization_checks(primary: pd.DataFrame, years: float, seed: int) -> Json:
    """Check exact sign-flip identities and the conditional within-window shuffle null."""
    position = primary["position"].to_numpy(dtype=np.float64)
    forward_pbps = primary["fwd_pbps"].to_numpy(dtype=np.float64)
    unit_cost_pbps = primary["cost_pbps_roundtrip"].to_numpy(dtype=np.float64)
    original_gross_pbps = primary["gross_pbps"].to_numpy(dtype=np.float64)
    flip_gross_pbps = -position * forward_pbps
    flip = primary.assign(
        position=-position,
        gross_pbps=flip_gross_pbps,
        net_pbps=flip_gross_pbps - np.abs(position) * unit_cost_pbps,
    )
    observed_ic, _ = rank_ic(position, forward_pbps)
    flip_metrics = summarize(flip, years)
    np.testing.assert_allclose(original_gross_pbps + flip_gross_pbps, 0, atol=1e-12)
    np.testing.assert_allclose(observed_ic + flip_metrics["ic_spearman"], 0, atol=1e-12)
    np.testing.assert_allclose(
        flip["net_pbps"] + primary["net_pbps"] + 2 * np.abs(position) * unit_cost_pbps,
        0,
        atol=1e-12,
    )

    rng = np.random.default_rng(seed)
    n = len(position)
    x, y = stats.rankdata(position), stats.rankdata(forward_pbps)
    x, y = x - x.mean(), y - y.mean()
    rank_norm = np.sqrt((x @ x) * (y @ y))
    gross_pbps = np.empty(N_SHUFFLES)
    net_pbps = np.empty(N_SHUFFLES)
    rank_ic_draws = np.empty(N_SHUFFLES)
    for draw in range(N_SHUFFLES):
        permutation = rng.permutation(n)
        shuffled = position[permutation]
        gross_pbps[draw] = (shuffled @ forward_pbps) / n
        net_pbps[draw] = gross_pbps[draw] - (np.abs(shuffled) @ unit_cost_pbps) / n
        rank_ic_draws[draw] = (x[permutation] @ y) / rank_norm
    expected_gross_pbps = float(position.mean() * forward_pbps.mean())
    return {
        "sign_flip": flip_metrics,
        "paired_gross_mean_pbps": float((original_gross_pbps + flip_gross_pbps).mean() / 2),
        "sum_of_flip_and_observed_rank_ic": observed_ic + flip_metrics["ic_spearman"],
        "shuffled_event_signal": {
            "seed": seed,
            "n_draws": N_SHUFFLES,
            "expected_rank_ic": 0.0,
            "mean_rank_ic": rank_ic_draws.mean(),
            "rank_ic_interval95": np.quantile(rank_ic_draws, [0.025, 0.975]).tolist(),
            "rank_ic_p_one_sided": (1 + np.sum(rank_ic_draws >= observed_ic)) / (1 + N_SHUFFLES),
            "expected_gross_pbps": expected_gross_pbps,
            "expected_gross_excess_pbps": 0.0,
            "mean_gross_excess_pbps": float(gross_pbps.mean() - expected_gross_pbps),
            "expected_net_pbps": expected_gross_pbps
            - np.abs(position).mean() * unit_cost_pbps.mean(),
            "mean_net_pbps": net_pbps.mean(),
            "net_pbps_interval95": np.quantile(net_pbps, [0.025, 0.975]).tolist(),
        },
    }


def compute_placebos(
    data: StudyData,
    actual_e: pd.DataFrame,
    primary: pd.DataFrame,
    fronts: pd.DataFrame,
    spread_ticks: float,
) -> Json:
    """Evaluate registered clock, random-minute, sign-flip and shuffle controls for ZN."""
    windows = data.windows
    clock, random_minute = placebo_anchors(data.events, windows)
    randomized_e = random_minute.loc[random_minute["session_date"].isin(actual_e["session_date"])]
    controls = {
        "same_clock_nonrelease": eligible_sessions(clock, fronts, data.degraded, data.rules, "ZN")[
            0
        ],
        "random_minute_release_day": eligible_sessions(
            randomized_e, fronts, data.degraded, data.rules, "ZN"
        )[0],
    }
    all_controls = pd.concat(list(controls.values()), ignore_index=True)
    raw = gk112.bars_1s_windows("ZN", request_windows(all_controls, 1862, 300))
    tapes = session_tapes(raw, all_controls)
    summaries = {}
    for name, mornings in controls.items():
        offsets = next_release_offsets(mornings, data.schedule)
        features = event_features(mornings, tapes, windows["seen"].start)
        labels = event_labels(features, tapes, offsets, PRIMARY)
        scored = strategy_pnl(labels, PRIMARY, spread_ticks)
        summaries[name] = {
            **summarize_windows(scored, windows),
            "per_trade": {
                window_name: per_trade_means(window.select(scored))
                for window_name, window in windows.items()
            },
            "n_scored_with_zero_scale_floor": {
                window_name: int(window.select(scored)["scale_floor_used"].sum())
                for window_name, window in windows.items()
            },
            "gross_nw_t": {
                window_name: nw_mean(
                    window.select(scored)["gross_pbps"].to_numpy(dtype=np.float64)
                ).t
                for window_name, window in windows.items()
            },
            "n_pseudo_times_at_catalogued_release": len(
                mornings.merge(data.schedule, on=["session_date", "time_utc"]).drop_duplicates(
                    "session_date"
                )
            ),
            "n_labels_with_release_cap": int(labels["shortened"].sum()),
        }

    randomizations = {}
    for i, name in enumerate(WINDOW_NAMES):
        window = windows[name]
        randomizations[name] = randomization_checks(
            window.select(primary), window.years, PLACEBO_SEED + i
        )
    return {
        **summaries,
        "sign_flip": {name: randomizations[name]["sign_flip"] for name in WINDOW_NAMES},
        "sign_flip_identity": {
            name: {
                "paired_gross_mean_pbps": check["paired_gross_mean_pbps"],
                "sum_of_ics": check["sum_of_flip_and_observed_rank_ic"],
            }
            for name, check in randomizations.items()
        },
        "shuffled_event_signal": {
            name: randomizations[name]["shuffled_event_signal"] for name in WINDOW_NAMES
        },
    }


def delay_diagnostics(secondary: list[Json]) -> Json:
    """Summarize the three registered delays and the three horizon ICs in development."""
    matching_delays = [
        row
        for row in secondary
        if row["root"] == "ZN" and row["horizon_min"] == 30 and row["threshold"] is None
    ]
    base = next(row for row in matching_delays if row["delay_s"] == PRIMARY.delay_s)
    delays = {}
    for row in matching_delays:
        base_net = base["mean_net_pbps"]
        base_ic = base["ic_spearman"]
        delays[str(row["delay_s"])] = {
            **row,
            "net_retention_fraction": row["mean_net_pbps"] / base_net if base_net > 0 else None,
            "ic_retention_fraction": row["ic_spearman"] / base_ic if base_ic > 0 else None,
        }
    return {
        "development": delays,
        "horizon_ic_development": {
            str(row["horizon_min"]): {"ic_spearman": row["ic_spearman"], "ic_nw_t": row["ic_nw_t"]}
            for row in secondary
            if row["root"] == "ZN" and row["delay_s"] == 1 and row["threshold"] is None
        },
    }


def monthly_ic(scored: pd.DataFrame) -> Json:
    """Report IC sign across months with at least three nondegenerate event ranks."""
    months = scored["session_date"].map(lambda d: d.strftime("%Y-%m"))
    estimates = {}
    for month, rows in scored.groupby(months):
        if len(rows) >= 3:
            ic, _ = rank_ic(
                rows["position"].to_numpy(dtype=np.float64),
                rows["fwd_pbps"].to_numpy(dtype=np.float64),
            )
            if np.isfinite(ic):
                estimates[month] = ic
    n_positive = sum(ic > 0 for ic in estimates.values())
    return {
        "n_observed_months": int(months.nunique()),
        "n_estimable_months": len(estimates),
        "n_positive_months": int(n_positive),
        "fraction_positive": n_positive / len(estimates),
        "ic_by_month": estimates,
    }


def verdicts(result: Json) -> Json:
    """Evaluate the registered kill tests and G0-G4 using development and validation only."""
    dev, val = result["development"], result["validation"]
    pooled = result["diagnostics"]["pooled_development_validation"]
    by_delay = result["delay_decay"]["development"]
    nonrelease = result["placebos"]["same_clock_nonrelease"]["development"]
    dev_pbps = dev["mean_net_pbps"]
    delayed_net_pbps = by_delay["60"]["mean_net_pbps"]
    killed = {
        "1_development": dev_pbps <= 0 or dev["nw_t"] < 2.5,
        "2_validation": val["mean_net_pbps"] <= 0 or val["mean_net_pbps"] < dev_pbps / 3,
        "3_same_clock_nonrelease": nonrelease["mean_net_pbps"] > 0 and nonrelease["nw_t"] >= 2,
        "4_delay_60s": delayed_net_pbps < dev_pbps / 2 if dev_pbps > 0 else None,
        "5_holdout": None,
    }
    stress = result["diagnostics"]["cost_stress"]["pooled"]
    by_root = result["by_root"]
    net_positive_roots = [root for root, row in by_root.items() if row["mean_net_pbps"] > 0]
    positive_ic_roots = [root for root, row in by_root.items() if row["ic_spearman"] > 0]
    era_values = [by_era["development"] for by_era in result["by_era"].values()]
    g1 = pooled["ic_nw_t"] >= 3 and result["diagnostics"]["monthly_ic"]["fraction_positive"] >= 0.70
    g2 = (
        dev_pbps > 0
        and delayed_net_pbps >= 0.7 * dev_pbps
        and by_delay["5"]["mean_net_pbps"] >= 0.7 * dev_pbps
        and dev["ic_spearman"] > 0
        and by_delay["5"]["ic_spearman"] >= 0.7 * dev["ic_spearman"]
    )
    g3 = len(net_positive_roots) >= 4 and all(row["mean_net_pbps"] > 0 for row in era_values)
    g4 = stress["mean_net_pbps"] > 0 and stress["nw_t"] >= 2
    gates = {
        "G0": "unverified_independent_source_and_full_session_coverage",
        "G1": bool(g1),
        "G2": bool(g2),
        "G3": bool(g3),
        "G4": bool(g4),
        "G3_development_positive_net_roots": net_positive_roots,
        "G3_development_positive_ic_roots": positive_ic_roots,
    }
    return {
        "decision": "reject" if any(killed.values()) else "watch",
        "kill_triggered": killed,
        "kill_status": {
            "4_delay_60s": (
                "not_applicable"
                if dev_pbps <= 0
                else "triggered"
                if killed["4_delay_60s"]
                else "clear"
            ),
            "5_holdout": "pending",
        },
        "gates": gates,
    }


def extreme_events(primary: pd.DataFrame, raw: pd.DataFrame) -> Json:
    """Record the largest absolute feature moves and net contributions for the audit."""
    cols = [
        "session_date",
        "kinds",
        "front_symbol",
        "r1_pbps",
        "z1",
        "pre_points",
        "entry_points",
        "exit_points",
        "net_pbps",
    ]
    with_session = primary.assign(session_date=primary["session_date"].astype(str))
    extremes = {
        name: with_session.loc[with_session[name].abs().nlargest(8).index]
        for name in ("r1_pbps", "net_pbps")
    }
    days = pd.concat([rows["session_date"] for rows in extremes.values()])
    prints = raw.loc[raw["key"].isin(days)].set_index(["key", "ts"])[["close", "volume"]]
    output = {}
    for name, rows in extremes.items():
        details = rows[cols].copy()
        for stage in ("pre", "first", "entry", "exit"):
            times = rows["time_utc"] + pd.to_timedelta(rows[f"{stage}_s"], unit="s")
            bars = prints.reindex(pd.MultiIndex.from_arrays([rows["session_date"], times]))
            if bars["close"].isna().any():
                raise AssertionError(f"Missing {stage} bar in the event audit")
            details[f"{stage}_ts_utc"] = times.map(pd.Timestamp.isoformat)
            details[f"{stage}_bar_volume_contracts"] = bars["volume"].to_numpy(dtype=np.int64)
            if stage == "first":
                details["first_points"] = bars["close"].to_numpy(dtype=np.float64)
        output[name] = details.to_dict("records")
    return output


def price_paths(primary: pd.DataFrame, tapes: dict[str, Tape]) -> pd.DataFrame:
    """Get the last trade in the minute ending at each grid point, relative to P- in price bps."""
    rows = []
    boundary_s = 60 * PATH_MINUTES
    for day, pre_points in primary[["session_date", "pre_points"]].itertuples(
        index=False, name=None
    ):
        tape = tapes[day.isoformat()]
        indices = tape.seconds.searchsorted(boundary_s, side="left") - 1
        valid = (indices >= 0) & (tape.seconds[indices] >= boundary_s - 60)
        close_points = np.where(valid, tape.close_points[indices], np.nan)
        rows.append(PRICE_BPS * (close_points - pre_points) / pre_points)
    return pd.DataFrame(rows, index=primary.index, columns=PATH_MINUTES)


def save_figures(
    primary: pd.DataFrame, paths_pbps: pd.DataFrame, windows: dict[str, Window], output: Path
) -> Json:
    """Plot within-window cumulative P&L and sign-conditioned price paths with honest coverage."""
    colors = {"development": "#296080", "validation": "#a64723", "seen": "#7a7370"}
    fig, axes = plt.subplots(1, 3, figsize=(12, 3.7), sharey=False, layout="constrained")
    for name, axis in zip(WINDOW_NAMES, axes, strict=True):
        subset = windows[name].select(primary)
        axis.axhline(0, color="#787878", linewidth=0.7)
        axis.plot(
            subset["session_date"],
            subset["gross_pbps"].cumsum(),
            color="#666666",
            linestyle="--",
            label="Gross",
        )
        axis.plot(
            subset["session_date"], subset["net_pbps"].cumsum(), color=colors[name], label="Net"
        )
        axis.set_title(f"{name.title()} · {len(subset)} events")
        axis.set_xlabel("CME session date")
        axis.tick_params(axis="x", rotation=25)
        axis.legend(loc="best", frameon=False)
        axis.set_ylabel("Cumulative P&L (price bps)")
    fig.suptitle("ZN fade of the first-minute BLS move")
    fig.savefig(output / "cumulative_pnl.png", dpi=155)
    plt.close(fig)

    fig, axes = plt.subplots(
        2, 3, figsize=(12, 6.1), sharey="row", height_ratios=[2, 1], layout="constrained"
    )
    path_counts = {}
    early_minutes = [1, 2, 3, 4, 5]
    for name, axis, early_axis in zip(WINDOW_NAMES, axes[0], axes[1], strict=True):
        observed = windows[name].select(primary)
        axis.axvspan(1, 31, color="#e4ebee", alpha=0.65)
        axis.axvline(0, color="#686868", linewidth=0.7)
        axis.axhline(0, color="#686868", linewidth=0.7)
        axis.set_title(name.title())
        axis.set_xlabel("Minutes from 08:30 ET release")
        axis.set_xticks([-5, 0, 10, 20, 30, 40])
        early_axis.axhline(0, color="#686868", linewidth=0.7)
        early_axis.set_xlabel("Minutes from release")
        early_axis.set_xticks(early_minutes)
        all_groups = {}
        for sign, label, color in (
            (1, "First minute up", "#296080"),
            (-1, "First minute down", "#a64723"),
        ):
            group = observed.loc[np.sign(observed["r1_pbps"]).eq(sign)]
            paths = paths_pbps.loc[group.index]
            axis.plot(PATH_MINUTES, paths.mean(), color=color, label=f"{label} · {len(paths)}")
            signed_change = sign * paths[early_minutes].sub(paths[1], axis=0)
            signed_mean = signed_change.mean()
            early_axis.plot(early_minutes, signed_mean, color=color, marker=".", linewidth=1.5)
            all_groups[label] = {
                "n_events": len(paths),
                "min_points_covered": int(paths.count().min()),
                "mean_signed_change_from_minute_1_pbps": {
                    str(minute): float(signed_mean[minute]) for minute in early_minutes
                },
            }
        axis.legend(loc="best", frameon=False)
        path_counts[name] = all_groups
    axes[0, 0].set_ylabel("Relative to pre-release (price bps)")
    axes[1, 0].set_ylabel("Change from +1 min\nin first-move direction (price bps)")
    fig.suptitle("Average ZN price after BLS releases by direction of the first minute")
    fig.savefig(output / "release_price_path.png", dpi=155)
    plt.close(fig)
    return path_counts


def self_checks() -> None:
    """Check timing, the scale restart and floor, and known Holm and HAC arithmetic."""
    seconds = np.array([-301, -60, -1, 0, 59, 60, 61, 63, 360, 361, 362], dtype=np.int64)
    opens = 100 + np.arange(len(seconds), dtype=np.float64)
    tape = Tape(seconds, opens, opens + 0.5)
    pre, r1_pbps, pre_s, first_s = first_minute(tape)
    np.testing.assert_allclose(
        [pre, r1_pbps, pre_s, first_s], [102.5, 2 / 102.5 * PRICE_BPS, -1, 59]
    )
    np.testing.assert_allclose(forward_prices(tape, 5, 1, None), (106, 108.5, 61, 360, 361, False))
    np.testing.assert_allclose(forward_prices(tape, 5, 1, 360), (106, 107.5, 61, 63, 359, True))
    np.testing.assert_allclose(
        forward_prices(tape, 5, 1, 61), (np.nan, np.nan, np.nan, np.nan, 60, True)
    )
    late = Tape(seconds[-2:], opens[-2:], opens[-2:] + 0.5)
    np.testing.assert_allclose(
        forward_prices(late, 5, 1, None), (np.nan, np.nan, np.nan, np.nan, 361, False)
    )
    np.testing.assert_allclose(
        forward_prices(late, 15, 1, None), (109, 110.5, 361, 362, 961, False)
    )
    one_second = Tape(seconds[6:7], opens[6:7], opens[6:7] + 0.5)
    np.testing.assert_allclose(
        forward_prices(one_second, 5, 1, None), (106, np.nan, 61, np.nan, 361, False)
    )

    before = pd.date_range("2023-01-01", periods=25, tz="UTC")
    after = pd.date_range("2025-08-01", periods=25, tz="UTC")
    times = before.union(after)
    tick_points = 1 / 256
    mornings = pd.DataFrame(
        {"time_utc": times, "session_date": times.date, "tick_points": tick_points}
    )
    flat = Tape(np.array([-1, 59]), np.full(2, 100.0), np.full(2, 100.0))
    up = Tape(flat.seconds, flat.open_points, np.array([100, 100 + tick_points]))
    tapes = {day.isoformat(): flat for day in times.date}
    for day in (before[-1].date(), after[-1].date()):
        tapes[day.isoformat()] = up
    features = event_features(mornings, tapes, after[0].date())
    np.testing.assert_equal(features["z1"].dropna().to_numpy(), [2.0, 2.0])
    assert features["scale_floor_used"].sum() == 2
    assert features.iloc[25]["history_events"] == 0

    proposed = Spec("ZN", 1, 1, 1.0, continuation=True)
    labels = pd.DataFrame(
        {
            "z1": [1.0, 2.0, 0.99, -1.0],
            "tick_points": [1 / 64] * 4,
            "entry_s": [65, 66, 61, 61],
            "entry_points": [100.0] * 4,
            "exit_points": [100.03125, 100.03125, 100.03125, np.nan],
            "fwd_pbps": [3.125, 3.125, 3.125, np.nan],
        }
    )
    scored = strategy_pnl(labels, proposed, 1.0)
    np.testing.assert_equal(scored["position"].to_numpy(), [1.0, 0.0, 0.0, -1.0])
    np.testing.assert_allclose(scored["net_pbps"].to_numpy(), [1.3125, 0.0, 0.0, np.nan])

    np.testing.assert_allclose(holm(np.array([0.03, 0.01, 0.04, np.nan])), [0.09, 0.04, 0.09, 1])
    values = np.array([1.0, 1.0, 3.0, 3.0])
    np.testing.assert_allclose(nw_mean(values).t, 8 / np.sqrt(5))
    np.testing.assert_allclose(rank_ic(values, values[::-1])[0], -1)


def write_trial_ledger(reversal: list[Json], continuation: Json, output: Path) -> None:
    """Write a local merge-ready copy of all development trials in the desk ledger schema."""
    columns = (
        "date",
        "signal",
        "version",
        "params",
        "target",
        "h",
        "ic",
        "ic_t",
        "net_bp_per_trade",
        "sharpe",
        "n_obs",
        "gate_reached",
        "decision",
        "notes",
    )
    with (output / "trials.csv").open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, lineterminator="\n")
        writer.writerow(columns)
        for row in [*reversal, *continuation["development_grid"]]:
            params = (
                f"{row['root']}, delta={row['delay_s']}s, "
                f"{row['signal_form']}, k={row['threshold']}"
            )
            is_continuation = row["continuation"]
            if is_continuation:
                params += f", {row['release_filter']}, {row['entry_window_s']}s entry window"
                notes = (
                    f"Development, {continuation['n_variants_evaluated']}-cell "
                    "continuation family, "
                    f"Holm p(net)={row['holm_p_net']:.8g}, "
                    f"Holm p(stressed net)={row['holm_p_stressed_net']:.8g}"
                )
                decision = "exploratory proposal" if row["selected"] else "exploratory diagnostic"
            else:
                notes = (
                    f"Development, {len(reversal)}-cell reversal family, "
                    f"Holm p(IC)={row['holm_p_rank_ic']:.8g}, Holm p(net)={row['holm_p_net']:.8g}"
                )
                decision = (
                    "primary cell"
                    if all(row[k] == v for k, v in PRIMARY.params().items())
                    else "secondary diagnostic"
                )
            writer.writerow(
                (
                    TRIAL_DATE,
                    "GK-112C" if is_continuation else "GK-112",
                    "proposal-r2" if is_continuation else "v1-r2",
                    params,
                    "trade_fwd_pbps",
                    row["horizon_min"],
                    row["ic_spearman"],
                    row["ic_nw_t"],
                    row["per_trade"]["mean_net_pbps"],
                    row["sharpe_ann"],
                    row["n_events"],
                    "development grid",
                    decision,
                    f"{notes}, ledger net is size-adjusted price bps per executed trade",
                )
            )


def finite_json(value: Any) -> Any:
    """Encode undefined statistics as null and keep the result valid strict JSON."""
    if isinstance(value, dict):
        return {k: finite_json(v) for k, v in value.items()}
    if isinstance(value, list):
        return [finite_json(v) for v in value]
    if isinstance(value, np.generic):
        return finite_json(value.item())
    if isinstance(value, float) and not np.isfinite(value):
        return None
    return value


def grid_trials(
    root: str,
    features: pd.DataFrame,
    tapes: dict[str, Tape],
    offsets: dict[date, int],
    spread_ticks: float,
    *,
    dev: Window,
) -> list[Trial]:
    """Evaluate every registered combination for one root, on development events only."""
    development = dev.select(features)
    trials = []
    for h_min, delay_s in product(HORIZON_MINUTES, DELAYS_S):
        labels = event_labels(development, tapes, offsets, Spec(root, h_min, delay_s, None))
        for threshold in THRESHOLDS:
            spec = Spec(root, h_min, delay_s, threshold)
            scored = strategy_pnl(labels, spec, spread_ticks)
            trials.append(
                Trial(
                    spec,
                    summarize(scored, dev.years),
                    scored["net_pbps"].to_numpy(dtype=np.float64),
                    per_trade_means(scored),
                )
            )
    return trials


def continuation_window(
    features: pd.DataFrame,
    tapes: dict[str, Tape],
    offsets: dict[date, int],
    spec: Spec,
    window: Window,
) -> Json:
    """Score the specified continuation rule while counting canceled or unpriced fills."""
    sample = window.select(features).dropna(subset=["z1"])
    if spec.release_filter == "cpi_or_empsit":
        sample = sample.loc[sample["kinds"].str.contains(r"(?:^|\+)(?:cpi|empsit)(?:\+|$)")]
    deadline_s = 60 + spec.delay_s + 60 * spec.horizon_min
    conflicting_release = sample["session_date"].map(offsets).le(deadline_s)
    sample = sample.loc[~conflicting_release]
    labels = event_labels(sample, tapes, offsets, spec)
    base = strategy_pnl(labels, spec, CONTINUATION_SPREAD_TICKS)
    stress = strategy_pnl(labels, spec, CONTINUATION_SPREAD_TICKS, STRESS_EXTRA_SPREADS)
    intended = signal_position(sample["z1"], spec).ne(0)
    active = base.loc[base["position"].ne(0)]
    net = nw_mean(base["net_pbps"].to_numpy(dtype=np.float64))
    return {
        **summarize(base, window.years),
        "per_trade": per_trade_means(base),
        "mean_net_pbps_ci95": [net.mean - 1.96 * net.se, net.mean + 1.96 * net.se],
        "mean_net_usd_per_trade": active["net_usd"].mean(skipna=False),
        "n_events_excluded_for_second_release": int(conflicting_release.sum()),
        "n_entry_signals": int(intended.sum()),
        "n_entry_cancellations": int(intended.sum()) - len(active),
        "n_unpriced_trades": int(active["net_pbps"].isna().sum()),
        "max_entry_wait_s": (active["entry_s"] - (60 + spec.delay_s)).max(),
        "max_exit_gap_s": (active["deadline_s"] - (active["exit_s"] + 1)).max(),
        "spread_stress": {
            "mean_net_pbps": stress["net_pbps"].mean(skipna=False),
            "mean_net_pbps_per_trade": per_trade_means(stress)["mean_net_pbps"],
            "nw_t": nw_mean(stress["net_pbps"].to_numpy(dtype=np.float64)).t,
        },
    }


def continuation_study(
    features: pd.DataFrame,
    tapes: dict[str, Tape],
    offsets: dict[date, int],
    development: Window,
    validation: Window,
) -> Json:
    """Select from 36 development-only candidates and score only the winner on validation."""
    specs = [
        Spec("ZN", horizon, delay, threshold, continuation=True, release_filter=release_filter)
        for release_filter, horizon, delay, threshold in product(
            CONTINUATION_FILTERS,
            CONTINUATION_HORIZONS_MIN,
            CONTINUATION_DELAYS_S,
            CONTINUATION_THRESHOLDS,
        )
    ]
    candidates = [
        {**spec.params(), **continuation_window(features, tapes, offsets, spec, development)}
        for spec in specs
    ]
    base_p = stats.norm.sf(np.array([row["nw_t"] for row in candidates], dtype=np.float64))
    stress_t = np.array([row["spread_stress"]["nw_t"] for row in candidates], dtype=np.float64)
    adjusted_base, adjusted_stress = holm(base_p), holm(stats.norm.sf(stress_t))
    contenders = []
    for i, row in enumerate(candidates):
        row["holm_p_net"] = adjusted_base[i]
        row["holm_p_stressed_net"] = adjusted_stress[i]
        row["eligible_for_selection"] = bool(
            row["per_trade"]["n_trades"] >= CONTINUATION_MIN_TRADES
            and row["n_unpriced_trades"] == 0
            and np.isfinite(stress_t[i])
        )
        if row["eligible_for_selection"]:
            contenders.append(i)
    if not contenders:
        raise ValueError("No continuation candidate had enough priced trades for selection")
    best = max(contenders, key=lambda index: stress_t[index])
    for i, row in enumerate(candidates):
        row["selected"] = i == best

    chosen = specs[best]
    validation_result = continuation_window(features, tapes, offsets, chosen, validation)
    return {
        "selection_rule": "Largest development NW(1) t after 1.5x spread plus fees",
        "selection_min_trades": CONTINUATION_MIN_TRADES,
        "selection_tie_break": "First in grid order: release filter, horizon, delay, threshold",
        "n_variants_evaluated": len(specs),
        "n_eligible_for_selection": len(contenders),
        "exploratory": True,
        "validation_previously_seen": True,
        "base_spread_ticks": CONTINUATION_SPREAD_TICKS,
        "stress_spread_multiple": 1 + STRESS_EXTRA_SPREADS,
        "fee_usd_roundtrip": FEE_USD,
        "parameters": chosen.params(),
        "development": candidates[best],
        "validation": validation_result,
        "development_grid": candidates,
    }


def load_study_data() -> StudyData:
    """Read the calendar and shared quality, roll, spread and evaluation inputs."""
    extract = gk112.study_dir()
    manifest = gk112.manifest()
    with (CONFIG_DIR / "holdouts.toml").open("rb") as fh:
        registered = tomllib.load(fh)["gk112"]
    if manifest["windows"] != registered or tuple(manifest["roots"]) != gk112.ROOTS:
        raise ValueError("The extract manifest does not match the registered windows and roots")
    windows = {
        name: Window(*(date.fromisoformat(day) for day in manifest["windows"][name]))
        for name in WINDOW_NAMES
    }
    holdout = Window(*(date.fromisoformat(day) for day in manifest["windows"]["holdout"]))
    dev = windows["development"]
    span = Window(dev.start, windows["seen"].end)
    schedule = load_events()
    schedule["session_date"] = schedule["time_utc"].dt.tz_convert(NY).dt.date
    schedule = schedule.loc[
        span.mask(schedule["session_date"]) & ~holdout.mask(schedule["session_date"])
    ]
    events = checked_events(gk112.events(), schedule, holdout)
    quotes = gk112.spreads()
    rolls = pd.read_parquet(extract / "rolls.parquet")
    rolls["session_date"] = dates_of(rolls["session_date"])
    if holdout.mask(quotes["session_date"]).any() or holdout.mask(rolls["session_date"]).any():
        raise ValueError("Holdout rows found in quotes or roll data")
    definitions = pd.read_parquet(
        extract / "instruments.parquet",
        columns=["root", "instrument_id", "raw_symbol", "min_price_increment"],
    ).rename(
        columns={
            "instrument_id": "front_id",
            "raw_symbol": "front_symbol",
            "min_price_increment": "tick_points",
        }
    )
    rolls = rolls.merge(
        definitions, on=["root", "front_id", "front_symbol"], how="left", validate="many_to_one"
    )
    ticks = rolls["tick_points"]
    if not (ticks.gt(0) & np.isfinite(ticks)).all():
        raise ValueError("Missing or invalid min_price_increment for a dated front instrument")
    condition = pd.read_parquet(
        extract / "dataset_condition.parquet", columns=["date", "condition"]
    )
    degraded = set(dates_of(condition.loc[condition["condition"].ne("available"), "date"]))
    rules = pd.read_csv(CONFIG_DIR / "data_quality.csv", dtype=str)
    return StudyData(windows, holdout, events, schedule, quotes, rolls, degraded, rules)


def run(output: Path) -> Json:
    """Load the extract once per panel, execute the registered study and save both figures."""
    data = load_study_data()
    windows = data.windows
    dev = windows["development"]
    seen_start = windows["seen"].start
    pooled = Window(dev.start, windows["validation"].end)
    audits = {}
    trials = []
    spread_by_root = {}
    for root in gk112.ROOTS:
        print(f"Evaluating {root} release windows", flush=True)
        fronts = data.rolls.loc[
            data.rolls["root"].eq(root),
            ["session_date", "front_id", "front_symbol", "rolled", "tick_points"],
        ]
        eligible, exclusions = eligible_sessions(
            data.events, fronts, data.degraded, data.rules, root
        )
        spread = quote_sample(data.quotes, eligible, root)
        spread_by_root[root] = spread
        offsets = next_release_offsets(eligible, data.schedule)
        raw = gk112.bars_1s_windows(root, request_windows(eligible, 2400, 360))
        tapes = session_tapes(raw, eligible)
        features = event_features(eligible, tapes, seen_start)
        minute = gk112.bars_1m(root)
        qa = audit_minutes(minute, raw, eligible, fronts, data.holdout)
        trials.extend(
            grid_trials(root, features, tapes, offsets, spread["median_spread_ticks"], dev=dev)
        )
        if root == "ZN":
            causality_dates = assert_causal_features(raw, eligible, seen_start, features)
            actual_e = features
            continuation = continuation_study(features, tapes, offsets, dev, windows["validation"])
            features, vol_cutoffs = causal_vol_regimes(
                features, daily_rv(minute, fronts, data.rules), dev, seen_start
            )
            labels = event_labels(features, tapes, offsets, PRIMARY)
            primary = strategy_pnl(labels, PRIMARY, spread["median_spread_ticks"])
            stress = strategy_pnl(
                labels,
                PRIMARY,
                spread["median_spread_ticks"],
                slippage_spreads=STRESS_EXTRA_SPREADS,
            )
            paths_pbps = price_paths(primary, tapes)
            pooled_extremes = extreme_events(pooled.select(primary), raw)
            seen_extremes = extreme_events(windows["seen"].select(primary), raw)
            zn_fronts = fronts
            sample_audit = attrition(exclusions, tapes, features, labels, primary, windows=windows)
        else:
            comparison = Spec(root, PRIMARY.horizon_min, PRIMARY.delay_s, None)
            labels = event_labels(dev.select(features), tapes, offsets, comparison)
            scored = strategy_pnl(labels, comparison, spread["median_spread_ticks"])
            sample_audit = attrition(
                exclusions, tapes, features, labels, scored, windows={"development": dev}
            )
        audits[root] = {
            "sample": sample_audit,
            "bar_cross_check": qa,
            "front_ticks_by_period": {
                str(tick): {
                    "n_sessions": len(group),
                    "first_session": group["session_date"].min().isoformat(),
                    "last_session": group["session_date"].max().isoformat(),
                }
                for tick, group in fronts.groupby("tick_points")
            },
        }
        del minute, raw, tapes, features

    print("Evaluating ZN placebos and summarizing results", flush=True)
    secondary, family = family_results(trials)
    if len(secondary) != 216:
        raise AssertionError("The registered secondary family must contain 216 cells")
    base_spread = spread_by_root["ZN"]["median_spread_ticks"]
    result = {
        **summarize_windows(primary, windows),
        "secondary": secondary,
        "continuation": continuation,
        "placebos": compute_placebos(data, actual_e, primary, zn_fronts, base_spread),
        "delay_decay": delay_diagnostics(secondary),
        **by_subset(primary, data),
        "by_root": {
            trial.spec.root: trial.summary
            for trial in trials
            if trial.spec.horizon_min == 30
            and trial.spec.delay_s == 1
            and trial.spec.threshold is None
        },
        "n_variants_evaluated": len(secondary) + continuation["n_variants_evaluated"],
        "multiple_testing": family,
        "diagnostics": {
            "primary_parameters": PRIMARY.params(),
            "window_bounds": {
                name: [w.start.isoformat(), w.end.isoformat()] for name, w in windows.items()
            },
            "primary_details": {
                name: pnl_details(windows[name].select(primary), PRIMARY) for name in WINDOW_NAMES
            },
            "vol_tercile_development_cutoffs": vol_cutoffs,
            "pooled_development_validation": summarize(pooled.select(primary), pooled.years),
            "monthly_ic": monthly_ic(pooled.select(primary)),
            "cost_stress": {
                **summarize_windows(stress, windows),
                "pooled": summarize(pooled.select(stress), pooled.years),
            },
            "quoted_spreads_and_depth": spread_by_root,
            "data_audit_by_root": audits,
            "causality_decision_dates": causality_dates,
            "extreme_primary_events": pooled_extremes,
            "extreme_seen_events": seen_extremes,
            "figure_path_counts": save_figures(primary, paths_pbps, windows, output),
        },
    }
    if result["development"] != result["by_root"]["ZN"]:
        raise AssertionError("Primary development results differ from the registered ZN grid cell")
    result["verdict"] = verdicts(result)
    return result


def main() -> None:
    """Run synthetic checks and regenerate the strict JSON, trial ledger and two PNGs."""
    self_checks()
    output = Path(__file__).resolve().parent
    result = run(output)
    clean = finite_json(result)
    (output / "results.json").write_text(
        json.dumps(clean, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    write_trial_ledger(clean["secondary"], clean["continuation"], output)
    print(f"GK-112 decision: {result['verdict']['decision']}", flush=True)


if __name__ == "__main__":
    main()
