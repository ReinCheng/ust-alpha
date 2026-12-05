"""Run the registered PRE-1 development and validation study on the frozen extract.

Run with USTALPHA_DATA_DIR pointing at the PRE-1 extract:
    uv run --locked python research/signals/PRE-1/codex/study.py
"""

import json
import math
import runpy
import tomllib
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC
from hashlib import sha256
from pathlib import Path
from typing import TypedDict, cast
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy import stats

from ustalpha.config import CONFIG_DIR, REPO_ROOT
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import pre1
from ustalpha.units import spec

NY = ZoneInfo("America/New_York")
RUN_ID = "codex-r1-20261205"
START_S = 9 * 3600 + 30 * 60
SHORT_START_S = 9 * 3600 + 45 * 60
DECISION_S = 9 * 3600 + 58 * 60
EXIT_S = 10 * 3600 + 5 * 60
LATE_EXIT_S = 10 * 3600 + 30 * 60
MARK_LOOKBACK_S = 5 * 60
ENTRY_WAIT_S = 60
HISTORY = 24
UNIT_DV01_USD = desk_cost.DECISION_K * 1000
DURATION = {"ZN": 6.3, "ZF": 4.1}
FEE_USD = 2.50
STRESS_TICKS = 2
RELEASES = ("ism_mfg", "ism_svc", "cb_conf")
PNL_COLUMNS = (("gross", "gross_bp"), ("desk_net", "net_bp"), ("stress", "stress_bp"))
WINDOWS = ("development", "validation")
FIRST_POST_PAPER = pd.Timestamp("2014-04-01", tz=UTC)
DRIFT = "drift_0930_pbps"
SHORT_DRIFT = "drift_0945_pbps"
CONTRACT_KEYS = ["date", "instrument_id", "symbol"]

type FloatArray = npt.NDArray[np.float64]
type JsonObject = dict[str, object]


@dataclass(frozen=True, slots=True, kw_only=True)
class Window:
    """Inclusive event-date bounds, with UTC midnight keys for New York dates."""

    start: pd.Timestamp
    end: pd.Timestamp

    @property
    def years(self) -> float:
        """Calendar duration, with partial years prorated."""
        return ((self.end - self.start).days + 1) / 365.2425


@dataclass(frozen=True, slots=True, kw_only=True)
class Rule:
    """One registered strategy or benchmark at the fixed DV01 decision size."""

    candidate_id: str
    root: str = "ZN"
    signal_root: str = "ZN"
    drift_key: str = DRIFT
    exit_s: int = EXIT_S
    exit_orders: int = 4
    direction: int = 1
    min_abs_z: float = 0.0
    ism_only: bool = False


BASE = Rule(candidate_id="PRE-1/H1/base")
BENCHMARK = Rule(candidate_id="PRE-1/B/non-release")
SECONDARIES = (
    Rule(candidate_id="PRE-1/S1/exit1030", exit_s=LATE_EXIT_S, exit_orders=1),
    Rule(candidate_id="PRE-1/S2/es-signal", signal_root="ES", direction=-1),
    Rule(candidate_id="PRE-1/S3/0945", drift_key=SHORT_DRIFT),
    Rule(candidate_id="PRE-1/S4/ism-only", ism_only=True),
    Rule(candidate_id="PRE-1/S5/zf", root="ZF", signal_root="ZF"),
    Rule(candidate_id="PRE-1/S6/z-ge-1", min_abs_z=1.0),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Replay:
    """Per-date inputs and feature replays under two raw-price perturbations."""

    actual: pd.DataFrame
    after_decision: pd.DataFrame
    all_prices: pd.DataFrame
    quality: JsonObject


class PnlStats(TypedDict):
    """Event and per-trade P&L in yield bp of the reference DV01."""

    mean_bp_per_event: float | None
    mean_bp_per_trade: float | None
    mean_usd_per_event: float | None
    mean_usd_per_trade: float | None
    sd_bp_per_event: float | None
    nw_lag: int
    nw_se_bp: float | None
    nw_t: float | None
    nw_ci95_bp: list[float] | None
    sharpe_annual: float | None
    hit_rate_per_event: float | None
    hit_rate_per_trade: float | None


class Summary(TypedDict):
    """Results for one date window, including flat realisations."""

    eligible_dates: int
    events: int
    trades: int
    events_per_year: float
    mean_abs_w: float | None
    long_share_of_trades: float | None
    short_share_of_trades: float | None
    gross: PnlStats
    desk_net: PnlStats
    stress: PnlStats
    correlation: JsonObject
    concentration: JsonObject
    by_year: dict[str, JsonObject]
    by_release: dict[str, JsonObject]
    exclusions: list[JsonObject]
    exclusion_counts: dict[str, int]
    coverage: JsonObject


@dataclass(frozen=True, slots=True, kw_only=True)
class Inference:
    """Load the repository's tested HAC and multiple-testing routines."""

    long_run_var: Callable[[FloatArray, int], float]
    dsr: Callable[[FloatArray, int, float | None], JsonObject]
    holm: Callable[[list[float], str], list[float]]

    @classmethod
    def load(cls) -> Inference:
        """Load the research toolkit from this checkout."""
        qar = runpy.run_path(str(REPO_ROOT / ".claude/skills/quant-alpha-research/scripts/qar.py"))
        return cls(long_run_var=qar["long_run_var"], dsr=qar["dsr"], holm=qar["adjust_pvalues"])


def study_windows() -> tuple[dict[str, Window], JsonObject]:
    """Verify the configured windows against the extract before opening market data."""
    meta = pre1.manifest()
    configured = tomllib.loads((CONFIG_DIR / "holdouts.toml").read_text())["pre1"]
    if meta["study"] != "PRE-1" or meta["windows"] != configured:
        raise ValueError("PRE-1 manifest and configured windows disagree")
    windows = {
        name: Window(
            start=pd.Timestamp(configured[name][0], tz=UTC),
            end=pd.Timestamp(configured[name][1], tz=UTC),
        )
        for name in WINDOWS
    }
    if configured["holdout"][0] != "2023-01-01" or meta["span"][1] != configured["holdout"][0]:
        raise ValueError("the PRE-1 extract must end before the declared holdout")
    provenance: JsonObject = {
        "windows": {name: configured[name] for name in WINDOWS},
        "holdout_start": configured["holdout"][0],
        "counts": meta["counts"],
    }
    return windows, provenance


def in_window(dates: pd.DatetimeIndex | pd.Series, window: Window) -> npt.NDArray[np.bool_]:
    """Return the inclusive window mask for event-date keys."""
    return np.asarray((dates >= window.start) & (dates <= window.end), dtype=np.bool_)


def calendar(
    window: Window, expected_count: int
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DatetimeIndex, JsonObject]:
    """Select one row per registered release or control date and count discarded calendar rows."""
    raw = pre1.events()
    dates = pd.to_datetime(raw["date"], utc=True)
    if (
        len(raw) != expected_count
        or (dates > window.end).any()
        or not raw["time_et"].eq("10:00").all()
        or not raw["event"].isin(RELEASES).all()
        or not raw["rule_status"].isin(["rule", "january_uncertain"]).all()
        or raw.duplicated(["date", "event"]).any()
    ):
        raise ValueError("unexpected PRE-1 release calendar schema or coverage")
    raw = raw.assign(date=dates)
    in_span = raw.loc[in_window(dates, window)]
    release_rows = in_span.loc[in_span["rule_status"].eq("rule")]
    releases = release_rows.groupby("date")["event"].agg(tuple).to_frame("releases")
    session_dates = pd.to_datetime(pre1.sessions()["session_date"], utc=True)
    sessions = pd.DatetimeIndex(session_dates).sort_values()
    if sessions.has_duplicates or (sessions > window.end).any():
        raise ValueError("unexpected session-date duplicates or rows beyond validation")
    week = sessions[in_window(sessions, window) & (sessions.day_of_week < 5)]
    controls = pd.DataFrame(index=week.difference(pd.DatetimeIndex(in_span["date"])))
    controls["releases"] = [()] * len(controls)
    audit: JsonObject = {
        "calendar_rows_before_development": int((dates < window.start).sum()),
        "january_ism_rows_excluded": int(in_span["rule_status"].eq("january_uncertain").sum()),
        "in_window_rule_rows": len(release_rows),
        "unique_rule_dates": len(releases),
        "multi_release_dates": int((releases["releases"].str.len() > 1).sum()),
        "weekday_cme_sessions": len(week),
        "eligible_non_release_sessions": len(controls),
        "rule_dates_without_session": [
            day.date().isoformat() for day in releases.index.difference(sessions)
        ],
    }
    return releases, controls, sessions, audit


def clock_s(ts: pd.Series) -> pd.Series:
    """New York seconds since local midnight of UTC bar starts."""
    local = ts.dt.tz_convert(NY)
    return cast("pd.Series", local.dt.hour * 3600 + local.dt.minute * 60 + local.dt.second)


def morning_bars(
    table: str,
    root: str,
    columns: list[str],
    window: Window,
    *,
    bar_s: int,
    expected_count: int,
) -> pd.DataFrame:
    """Project the extract columns and attach DST-aware clocks and date keys."""
    directory = pre1.study_dir() / table
    if table == "bars_1s":
        directory /= f"root={root}"
    bars = pd.read_parquet(
        directory / "part.parquet", columns=["ts_event", "session_date", *columns]
    )
    ts = pd.to_datetime(bars["ts_event"], utc=True)
    dates = pd.to_datetime(bars["session_date"], utc=True)
    seconds = clock_s(ts)
    local_date = ts.dt.tz_convert(NY).dt.tz_localize(None).dt.normalize().dt.tz_localize(UTC)
    if (
        len(bars) != expected_count
        or (dates > window.end).any()
        or not local_date.eq(dates).all()
        or not seconds.between(START_S - MARK_LOOKBACK_S, 10 * 3600 + 35 * 60 - 1).all()
        or not ts.eq(ts.dt.floor(f"{bar_s}s")).all()
        or not ts.is_monotonic_increasing
    ):
        raise ValueError(f"unexpected timestamps or row count in {table} {root}")
    return (
        bars.loc[in_window(dates, window), columns]
        .assign(date=dates, clock_s=seconds)
        .rename(columns={"open": "open_pts", "close": "close_pts"})
    )


def treasury_front(root: str, window: Window) -> pd.DataFrame:
    """Return the session front keyed by date, id and symbol at the 09:30 minute."""
    path = pre1.study_dir() / "bars_1m" / f"root={root}" / "part.parquet"
    bars = pd.read_parquet(
        path,
        columns=["ts", "session_date", "instrument_id", "symbol"],
        filters=[("is_front", "=", True)],
    )
    ts = pd.to_datetime(bars["ts"], utc=True)
    dates = pd.to_datetime(bars["session_date"], utc=True)
    if (dates > window.end).any():
        raise ValueError("minute fronts extend beyond validation")
    front = bars.loc[clock_s(ts).eq(START_S) & in_window(dates, window)].assign(date=dates)
    if front["date"].duplicated().any():
        raise ValueError(f"multiple {root} fronts at 09:30")
    return front[CONTRACT_KEYS]


def dated_ticks(front: pd.DataFrame, root: str) -> pd.Series:
    """Resolve positive price-point ticks by instrument ID, symbol and definition date."""
    definitions = pd.read_parquet(
        pre1.study_dir() / "instruments.parquet",
        columns=["instrument_id", "raw_symbol", "min_price_increment", "first_seen", "last_seen"],
        filters=[("root", "=", root), ("instrument_class", "=", "F")],
    ).rename(columns={"raw_symbol": "symbol"})
    proposals = front.merge(definitions, on=CONTRACT_KEYS[1:], how="left")
    first = pd.to_datetime(proposals["first_seen"], utc=True).dt.normalize()
    last = pd.to_datetime(proposals["last_seen"], utc=True).dt.normalize()
    matched = proposals.loc[proposals["date"].between(first, last)].set_index("date")
    ticks = matched["min_price_increment"]
    if (
        len(ticks) != len(front)
        or ticks.index.has_duplicates
        or not np.isfinite(ticks).all()
        or not ticks.gt(0).all()
    ):
        raise ValueError(f"missing, ambiguous or invalid dated tick for a {root} front")
    return ticks.rename("tick_pts")


def front_bars(bars: pd.DataFrame, front: pd.DataFrame) -> pd.DataFrame:
    """Select only the dated contract, with at most one trade bar per clock time."""
    selected = bars.merge(front, on=CONTRACT_KEYS, how="inner", validate="many_to_one")
    if selected.duplicated(["date", "clock_s"]).any():
        raise ValueError("ambiguous bar for the dated front contract")
    return selected.sort_values(["date", "clock_s"])


def bar_at(bars: pd.DataFrame, lower_s: int, upper_s: int, *, first: bool = False) -> pd.DataFrame:
    """Select the first or last usable bar start in the half-open clock interval."""
    return (
        bars.loc[bars["clock_s"].ge(lower_s) & bars["clock_s"].lt(upper_s)]
        .drop_duplicates("date", keep="first" if first else "last")
        .set_index("date")
    )


def drift_marks(bars: pd.DataFrame, front_dates: pd.DatetimeIndex, *, short: bool) -> pd.DataFrame:
    """Use completed pre-decision closes and return drift in price bp."""
    result = pd.DataFrame(index=front_dates)
    result["front_present"] = True
    starts = ((DRIFT, START_S), (SHORT_DRIFT, SHORT_START_S)) if short else ((DRIFT, START_S),)
    for clock in (DECISION_S, *(s for _, s in starts)):
        row = bar_at(bars, clock - MARK_LOOKBACK_S, clock)
        result[f"mark_{clock}_pts"] = row["close_pts"]
        result[f"mark_{clock}_s"] = row["clock_s"]
    end = result[f"mark_{DECISION_S}_pts"]
    for key, clock in starts:
        start = result[f"mark_{clock}_pts"]
        result[key] = 1e4 * (end - start) / start
    return result


def trade_marks(bars: pd.DataFrame, marks: pd.DataFrame, root: str) -> pd.DataFrame:
    """Add first eligible entry and final completed exit bars of the same dated contract."""
    entry = bar_at(bars, DECISION_S, DECISION_S + ENTRY_WAIT_S + 1, first=True)
    result = marks.assign(entry_pts=entry["open_pts"], entry_s=entry["clock_s"])
    for deadline_s in (EXIT_S, LATE_EXIT_S) if root == "ZN" else (EXIT_S,):
        exit_bar = bar_at(bars, DECISION_S, deadline_s).reindex(result.index)
        is_valid = exit_bar["clock_s"].ge(result["entry_s"])
        result[f"exit_{deadline_s}_pts"] = exit_bar["close_pts"].where(is_valid)
        result[f"exit_{deadline_s}_s"] = exit_bar["clock_s"].where(is_valid)
    return result


def corrupt_prices(bars: pd.DataFrame, mask: pd.Series, rng: np.random.Generator) -> pd.DataFrame:
    """Change all loaded price fields on masked rows without changing metadata."""
    altered = bars.copy(deep=False)
    for name in ("open_pts", "close_pts"):
        if name in altered:
            values = altered.loc[mask, name].to_numpy(dtype=float)
            altered.loc[mask, name] = values * rng.uniform(0.6, 1.4, len(values))
    return altered


def market_replay(
    bars: pd.DataFrame, front: pd.DataFrame, root: str, rng: np.random.Generator
) -> Replay:
    """Build the observed morning inputs and recompute features after raw-price corruption."""
    selected = front_bars(bars, front)
    prices = selected[[name for name in ("open_pts", "close_pts") if name in selected]]
    if not np.isfinite(prices).all().all() or not prices.gt(0).all().all():
        raise ValueError(f"invalid {root} front-contract trade-bar prices")
    has_short_mark = root == "ZN"
    front_dates = pd.DatetimeIndex(front["date"], name="date")
    actual = drift_marks(selected, front_dates, short=has_short_mark)
    if root != "ES":
        actual = trade_marks(selected, actual, root).assign(tick_pts=dated_ticks(front, root))
    late = bars["clock_s"].ge(DECISION_S)
    after_decision = drift_marks(
        front_bars(corrupt_prices(bars, late, rng), front), front_dates, short=has_short_mark
    )
    all_prices = drift_marks(
        front_bars(corrupt_prices(bars, bars["clock_s"].ge(0), rng), front),
        front_dates,
        short=has_short_mark,
    )
    keys = [DRIFT, SHORT_DRIFT] if has_short_mark else [DRIFT]
    pd.testing.assert_frame_equal(actual[keys], after_decision[keys], check_exact=True)
    if all_prices[keys].equals(actual[keys]):
        raise AssertionError("full price perturbation did not change any drift")
    return Replay(
        actual=actual,
        after_decision=after_decision,
        all_prices=all_prices,
        quality={
            "morning_bars": len(bars),
            "dated_front_bars": len(selected),
            "dated_front_sessions": len(front),
            "all_contract_bars_perturbed_at_or_after_0958": int(late.sum()),
            "all_contract_bars_perturbed_for_1500_suffix_replays": len(bars),
        },
    )


def es_front(bars: pd.DataFrame) -> pd.DataFrame:
    """Choose the maximum-volume ES outright per date with a deterministic tie break."""
    volume = bars.groupby(CONTRACT_KEYS)["volume"].sum().reset_index(name="volume")
    chosen = volume.sort_values(
        ["date", "volume", "symbol", "instrument_id"], ascending=[True, False, True, True]
    ).drop_duplicates("date")
    return chosen[CONTRACT_KEYS]


def es_replay(
    bars: pd.DataFrame, development_dates: pd.DatetimeIndex, rng: np.random.Generator
) -> tuple[Replay, JsonObject]:
    """Verify the prescribed ES front against the front known at the decision."""
    outright = bars["symbol"].str.fullmatch(r"ES[HMUZ]\d{1,2}", na=False)
    es = bars.loc[outright & bars["date"].isin(development_dates)]
    full = es_front(es)
    prefix = es_front(es.loc[es["clock_s"].lt(DECISION_S)])
    comparison = full.merge(prefix, on=CONTRACT_KEYS, how="outer", indicator=True)
    changed = comparison.loc[comparison["_merge"].ne("both"), "date"].drop_duplicates()
    audit: JsonObject = {
        "development_rule_dates": len(development_dates),
        "covered_event_dates": len(full),
        "full_vs_predecision_front_mismatches": [d.date().isoformat() for d in changed],
        "rows_excluded_as_nonoutright_in_extract_span": int((~outright).sum()),
    }
    if not changed.empty:
        raise ValueError("the prescribed ES front would require future volume on a release date")
    # Equal on all registered dates. Keep only the point-in-time front in the feature path.
    return market_replay(es, prefix, "ES", rng), audit


def positions(drift_pbps: pd.Series, rule: Rule) -> pd.DataFrame:
    """Make a decision from the current drift and 24 strictly earlier observed event drifts."""
    if not drift_pbps.index.is_unique or not drift_pbps.index.is_monotonic_increasing:
        raise ValueError("position inputs must contain one row per date in chronological order")
    observed = drift_pbps.dropna()
    history = observed.abs().shift(1).rolling(HISTORY, min_periods=HISTORY).median()
    scale = history.reindex(drift_pbps.index)
    z = (drift_pbps / scale.where(scale.gt(0))).clip(-2, 2)
    w = (rule.direction * z / 2).mask(z.abs().lt(rule.min_abs_z), 0.0)
    return pd.DataFrame({"drift_pbps": drift_pbps, "scale_pbps": scale, "z": z, "w": w})


def utc_clock(dates: pd.DatetimeIndex, seconds: int) -> pd.DatetimeIndex:
    """Translate date keys and a New York clock to physical UTC timestamps."""
    local = dates.tz_localize(None) + pd.Timedelta(seconds=seconds)
    return local.tz_localize(NY).tz_convert(UTC)


def check_positions(dates: pd.DatetimeIndex, replay: Replay, rule: Rule) -> JsonObject:
    """Compare all decisions under late-price corruption and every 15:00 suffix corruption."""
    original = replay.actual[rule.drift_key].reindex(dates)
    polluted = replay.after_decision[rule.drift_key].reindex(dates)
    future = replay.all_prices[rule.drift_key].reindex(dates)
    expected = positions(original, rule)
    pd.testing.assert_frame_equal(expected, positions(polluted, rule), check_exact=True)
    decisions = utc_clock(dates, DECISION_S)
    cuts = utc_clock(dates, 15 * 3600)
    # Morning reduction is date-local. Splicing the recomputed future marks reproduces
    # a raw-bar suffix perturbation without rescanning millions of bars per cut.
    for idx, cut in enumerate(cuts, start=1):
        replayed = positions(original.where(decisions <= cut, future), rule)
        np.testing.assert_array_equal(
            replayed.iloc[:idx].to_numpy(), expected.iloc[:idx].to_numpy()
        )
    assert_causal(
        lambda data: positions(data["drift_pbps"], rule),
        original.set_axis(decisions).to_frame("drift_pbps"),
    )
    return {
        "decision_rows_checked": len(dates),
        "1500_cut_points_checked": len(cuts),
        "post_0958_signals_and_positions_identical": True,
        "post_1500_earlier_signals_and_positions_identical": True,
        "assert_causal_corruption_and_truncation": True,
    }


def pnl(
    w: pd.Series,
    entry_pts: pd.Series,
    exit_pts: pd.Series,
    tick_pts: pd.Series,
    rule: Rule,
    *,
    one_order_bp: float,
) -> pd.DataFrame:
    """Book flat-to-flat gross, desk net, and two-tick-plus-fee stress in yield bp."""
    duration = DURATION[rule.root]
    post_pbps = 1e4 * (exit_pts - entry_pts) / entry_pts
    yield_change_bp = -post_pbps / duration
    gross_bp = -w * yield_change_bp
    desk_bp = w.abs() * (1 + rule.exit_orders) * one_order_bp
    point_usd = spec(rule.root).point_usd
    contract_dv01_usd = point_usd * entry_pts * duration / 1e4
    stress_usd = STRESS_TICKS * tick_pts * point_usd + FEE_USD
    return pd.DataFrame(
        {
            "post_pbps": post_pbps,
            "yield_change_bp": yield_change_bp,
            "gross_bp": gross_bp,
            "net_bp": gross_bp - desk_bp,
            "stress_bp": gross_bp - w.abs() * stress_usd / contract_dv01_usd,
        }
    )


def score(
    dates: pd.DataFrame,
    sessions: pd.DatetimeIndex,
    market: dict[str, Replay],
    rule: Rule,
    one_order_bp: float,
) -> pd.DataFrame:
    """Retain each eligible date, its decision, and any reason that prevents scoring."""
    index = pd.DatetimeIndex(dates.index)
    asset = market[rule.root].actual.reindex(index)
    feature = market[rule.signal_root].actual.reindex(index)
    decision = positions(feature[rule.drift_key], rule)
    entry = asset["entry_pts"]
    exit_mark = asset[f"exit_{rule.exit_s}_pts"]
    feature_start_s = SHORT_START_S if rule.drift_key == SHORT_DRIFT else START_S
    observed = feature[rule.drift_key].notna()
    before_count = observed.astype(int).cumsum().shift(1, fill_value=0)
    reasons = np.select(
        [
            ~index.isin(sessions),
            asset["front_present"].isna(),
            feature["front_present"].isna(),
            feature[f"mark_{feature_start_s}_pts"].isna(),
            feature[f"mark_{DECISION_S}_pts"].isna(),
            entry.isna(),
            exit_mark.isna(),
            before_count.lt(HISTORY),
            decision["scale_pbps"].le(0),
        ],
        [
            "no_cme_session",
            "no_treasury_front_at_0930",
            "no_signal_front",
            "no_start_close_within_5m",
            "no_preentry_close_within_5m",
            "no_entry_within_60s",
            "no_exit_on_or_after_entry_bar",
            "burn_in",
            "zero_scale",
        ],
        default="",
    )
    totals = pnl(
        decision["w"], entry, exit_mark, asset["tick_pts"], rule, one_order_bp=one_order_bp
    )
    ready = reasons == ""
    evaluated = pd.concat([decision, totals], axis=1)
    if not np.isfinite(evaluated.loc[ready]).all().all():
        raise AssertionError(f"nonfinite scored row for {rule.candidate_id}")
    return pd.concat([dates, evaluated], axis=1).assign(
        exclusion=reasons,
        start_age_s=feature_start_s - feature[f"mark_{feature_start_s}_s"],
        preentry_age_s=DECISION_S - feature[f"mark_{DECISION_S}_s"],
        entry_delay_s=asset["entry_s"] - DECISION_S,
        exit_bar_end_age_s=rule.exit_s - (asset[f"exit_{rule.exit_s}_s"] + 1),
    )


def finite(value: float) -> float | None:
    """Return a JSON number or null for an undefined statistic."""
    return float(value) if math.isfinite(value) else None


def nw(x: FloatArray, inference: Inference) -> tuple[int, float, float]:
    """Return Bartlett lag, HAC standard error in yield bp, and t of the event mean."""
    n = len(x)
    lag = max(math.floor(4 * (n / 100) ** (2 / 9)), 2)
    if n < 3:
        return lag, math.nan, math.nan
    lr = inference.long_run_var(x, lag)
    se = math.sqrt(lr / n) if lr > 0 else math.nan
    return lag, se, float(x.mean()) / se


def pnl_stats(
    x: FloatArray, trading: npt.NDArray[np.bool_], frequency: float, inf: Inference
) -> PnlStats:
    """Measure all-event moments, trade-only hit rate, and HAC mean uncertainty."""
    m = float(x.mean()) if len(x) else math.nan
    per_trade = x[trading]
    mt = float(per_trade.mean()) if len(per_trade) else math.nan
    sd = float(x.std(ddof=1)) if len(x) > 1 else math.nan
    lag, se, t_value = nw(x, inf)
    return {
        "mean_bp_per_event": finite(m),
        "mean_bp_per_trade": finite(mt),
        "mean_usd_per_event": finite(m * UNIT_DV01_USD),
        "mean_usd_per_trade": finite(mt * UNIT_DV01_USD),
        "sd_bp_per_event": finite(sd),
        "nw_lag": lag,
        "nw_se_bp": finite(se),
        "nw_t": finite(t_value),
        "nw_ci95_bp": [m - 1.96 * se, m + 1.96 * se] if math.isfinite(se) else None,
        "sharpe_annual": finite(m / sd * math.sqrt(frequency)) if sd > 0 else None,
        "hit_rate_per_event": float((x > 0).mean()) if len(x) else None,
        "hit_rate_per_trade": float((per_trade > 0).mean()) if len(per_trade) else None,
    }


def concentration(rows: pd.DataFrame, inf: Inference) -> JsonObject:
    """Show the worst and best dates and delete-one year sensitivity on desk net."""
    net = rows["net_bp"]
    trades = net.loc[rows["w"].ne(0)]
    years = pd.DatetimeIndex(rows.index).year
    loyo = {
        str(year): finite(nw(net.loc[years != year].to_numpy(dtype=float), inf)[2])
        for year in sorted(set(years))
    }
    t_values = [value for value in loyo.values() if value is not None]

    def extreme(values: pd.Series, *, best: bool) -> JsonObject | None:
        if values.empty:
            return None
        day = cast("pd.Timestamp", values.idxmax() if best else values.idxmin())
        value = float(values.loc[day])
        return {
            "date": day.date().isoformat(),
            "net_bp": value,
            "net_usd": value * UNIT_DV01_USD,
            "mean_without_event_bp": finite(float(net.drop(day).mean())),
        }

    return {
        "best_event": extreme(net, best=True),
        "worst_event": extreme(net, best=False),
        "best_trade": extreme(trades, best=True),
        "worst_trade": extreme(trades, best=False),
        "leave_one_year_out_nw_t": loyo,
        "leave_one_year_out_nw_t_range": [min(t_values), max(t_values)] if t_values else None,
    }


def scored(rows: pd.DataFrame) -> pd.DataFrame:
    """Retain evaluated events, including zero-P&L flat decisions."""
    return rows.loc[rows["exclusion"].eq("")]


def subgroup(rows: pd.DataFrame, years: float, inf: Inference) -> JsonObject:
    """Report subgroup coverage and event-weighted P&L at the decision size."""
    observations = scored(rows)
    trading = observations["w"].ne(0).to_numpy(dtype=bool)
    frequency = len(observations) / years
    return {
        "eligible_dates": len(rows),
        "events": len(observations),
        "trades": int(trading.sum()),
        **{
            label: pnl_stats(observations[key].to_numpy(dtype=float), trading, frequency, inf)
            for label, key in PNL_COLUMNS
        },
    }


def summary(table: pd.DataFrame, window: Window, inf: Inference) -> Summary:
    """Summarise one window without recalibrating from its realised returns."""
    part = table.loc[in_window(pd.DatetimeIndex(table.index), window)]
    rows = scored(part)
    trading = rows["w"].ne(0).to_numpy(dtype=bool)
    n_trade = int(trading.sum())
    frequency = len(rows) / window.years
    excluded = part.loc[part["exclusion"].ne(""), "exclusion"]
    if len(part) != len(rows) + len(excluded) or part.index.has_duplicates:
        raise AssertionError("eligible dates failed to reconcile to scored dates and exclusions")
    years = pd.DatetimeIndex(part.index).year
    corr = float(rows["drift_pbps"].corr(rows["post_pbps"])) if len(rows) > 1 else math.nan
    release_groups = {
        release: part.loc[part["releases"].map(lambda tags, name=release: name in tags)]
        for release in RELEASES
    }
    return {
        "eligible_dates": len(part),
        "events": len(rows),
        "trades": n_trade,
        "events_per_year": frequency,
        "mean_abs_w": finite(float(rows["w"].abs().mean())),
        "long_share_of_trades": float(rows["w"].gt(0).sum() / n_trade) if n_trade else None,
        "short_share_of_trades": float(rows["w"].lt(0).sum() / n_trade) if n_trade else None,
        "gross": pnl_stats(rows["gross_bp"].to_numpy(dtype=float), trading, frequency, inf),
        "desk_net": pnl_stats(rows["net_bp"].to_numpy(dtype=float), trading, frequency, inf),
        "stress": pnl_stats(rows["stress_bp"].to_numpy(dtype=float), trading, frequency, inf),
        "correlation": {
            "pearson_drift_vs_price_return": finite(corr),
            "pearson_drift_vs_yield_change": finite(-corr),
        },
        "concentration": concentration(rows, inf),
        "by_year": {
            str(year): subgroup(
                part.loc[years == year],
                Window(
                    start=max(window.start, pd.Timestamp(f"{year}-01-01", tz=UTC)),
                    end=min(window.end, pd.Timestamp(f"{year}-12-31", tz=UTC)),
                ).years,
                inf,
            )
            for year in sorted(set(years))
        },
        "by_release": {
            release: subgroup(group, window.years, inf)
            for release, group in release_groups.items()
            if not group.empty
        },
        "exclusions": [
            {"date": cast("pd.Timestamp", day).date().isoformat(), "reason": reason}
            for day, reason in excluded.items()
        ],
        "exclusion_counts": {str(k): int(v) for k, v in excluded.value_counts().items()},
        "coverage": {
            key: {
                "max": finite(float(rows[key].max())),
                "events_above_minimum": int(rows[key].gt(minimum).sum()),
            }
            for key, minimum in [
                ("start_age_s", 1),
                ("preentry_age_s", 1),
                ("entry_delay_s", 0),
                ("exit_bar_end_age_s", 0),
            ]
        },
    }


def event_net(table: pd.DataFrame, window: Window) -> FloatArray:
    """Return the chronological scored desk-net event series in yield bp."""
    selected = table.loc[in_window(pd.DatetimeIndex(table.index), window)]
    return scored(selected)["net_bp"].to_numpy(dtype=float)


def compare_control(h1: FloatArray, control: FloatArray) -> JsonObject:
    """Welch difference of event and control means, with two-sided descriptive uncertainty."""
    result = stats.ttest_ind(h1, control, equal_var=False)
    ci = result.confidence_interval()
    return {
        "difference_bp": finite(float(h1.mean() - control.mean())),
        "welch_t": finite(float(result.statistic)),
        "welch_df": finite(float(result.df)),
        "two_sided_p": finite(float(result.pvalue)),
        "welch_ci95_bp": [finite(float(ci.low)), finite(float(ci.high))],
        "h1_events": len(h1),
        "control_sessions": len(control),
    }


def gates(h1: dict[str, Summary], post: Summary, dev_spread: JsonObject) -> JsonObject:
    """Apply the registered gates in order, including the April 2014 split."""
    dev_net = h1["development"]["desk_net"]
    valid_mean = h1["validation"]["desk_net"]["mean_bp_per_event"]
    dev_mean = dev_net["mean_bp_per_event"]
    dev_t = dev_net["nw_t"]
    post_mean = post["desk_net"]["mean_bp_per_event"]
    development = {
        "positive_mean": dev_mean is not None and dev_mean > 0,
        "nw_t_at_least_1_5": dev_t is not None and dev_t >= 1.5,
        "positive_post_paper_mean": post_mean is not None and post_mean > 0,
    }
    dev_pass = all(development.values())
    val_pass = valid_mean is not None and valid_mean > 0
    difference = cast("float | None", dev_spread["difference_bp"])
    beats = difference is not None and difference > 0
    verdict = "rejected" if not (dev_pass and val_pass) else "watch"
    return {
        "development": {"pass": dev_pass, **development},
        "validation": {"pass": val_pass, "positive_mean": val_pass},
        "benchmark": {
            "applicable": dev_pass and val_pass,
            "beats_non_release": beats,
            "development_difference_bp": difference,
        },
        "holdout": {"status": "pending_owner", "evaluated": False},
        "round_1_verdict": verdict,
    }


def verify_boundaries() -> None:
    """Check exact bar bounds, DST, signed P&L, and a hand-calculated trailing scale."""
    dates = pd.DatetimeIndex(pd.to_datetime(["2018-03-09", "2018-03-12"], utc=True), name="date")
    decision_ts = utc_clock(dates, DECISION_S)
    assert list(decision_ts.hour) == [14, 13]
    tape = pd.DataFrame(
        {
            "date": [dates[0]] * 6 + [dates[1]] * 3,
            "clock_s": [
                START_S - 300,
                DECISION_S - 1,
                DECISION_S,
                EXIT_S - 1,
                EXIT_S,
                LATE_EXIT_S,
                START_S - 301,
                DECISION_S + 60,
                EXIT_S - 1,
            ],
            "open_pts": [100, 101, 100, 101, 999, 999, 100, 100, 101],
            "close_pts": [100, 102, 500, 101, 999, 999, 100, 100, 101],
        }
    )
    marks = trade_marks(tape, drift_marks(tape, dates, short=True), "ZN")
    assert marks.loc[dates[0], DRIFT] == 200.0
    assert pd.isna(marks[f"mark_{START_S}_pts"].iloc[1])
    assert marks.loc[dates[0], "entry_pts"] == 100
    assert marks.loc[dates[1], "entry_s"] == DECISION_S + 60
    assert marks.loc[dates[0], f"exit_{EXIT_S}_pts"] == 101
    assert marks.loc[dates[0], f"exit_{LATE_EXIT_S}_s"] == EXIT_S
    too_late = tape.assign(clock_s=tape["clock_s"].replace(DECISION_S + 60, DECISION_S + 61))
    entries = bar_at(too_late, DECISION_S, DECISION_S + ENTRY_WAIT_S + 1, first=True)
    assert entries.index.tolist() == [dates[0]]
    drift = pd.Series([*range(1, 25), math.nan, 6.25, 1e4, -1e4])
    signal = positions(drift, BASE)
    assert signal["w"].iloc[:25].isna().all()
    assert signal["w"].iloc[25] == 0.25
    np.testing.assert_array_equal(signal["w"].iloc[26:], [1, -1])
    assert positions(drift, SECONDARIES[-1])["w"].iloc[25] == 0
    assert positions(drift, SECONDARIES[1])["w"].iloc[25] == -0.25
    assert pd.isna(positions(pd.Series([0.0] * 24 + [1.0]), BASE)["w"].iloc[-1])
    trial = pnl(
        pd.Series([1.0, -1.0, 0.0]),
        pd.Series([100.0] * 3),
        pd.Series([101.0] * 3),
        pd.Series([1 / 64] * 3),
        BASE,
        one_order_bp=0.125,
    )
    expected = 100 / DURATION["ZN"]
    stress = (2 * 1000 / 64 + 2.50) / (10 * DURATION["ZN"])
    np.testing.assert_allclose(trial["net_bp"], [expected - 0.625, -expected - 0.625, 0])
    np.testing.assert_allclose(trial["stress_bp"], [expected - stress, -expected - stress, 0])

    # The old contract can have a better-timed bar on the switch date. Even a reused ID
    # must not let that bar supply the new front's signal or exit.
    switched = tape.assign(instrument_id=7, symbol="ZNM8")
    fronts = pd.DataFrame({"date": dates, "instrument_id": [7, 7], "symbol": ["ZNM8", "ZNU8"]})
    selected = front_bars(switched, fronts)
    assert selected["date"].eq(dates[0]).all()
    assert len(selected) == 6


def decision_order_cost(model: desk_cost.DeskCost) -> float:
    """Get the fixed-size order cost without exposing model parameters on failure."""
    try:
        return model.order_cost_bp(desk_cost.DECISION_K)
    except ValueError:
        raise ValueError("desk model unavailable at the registered DV01 unit") from None


def trial_record(candidate: str, sample: str, result: Summary, code: str) -> JsonObject:
    """Record one candidate-window evaluation using the registered primary metric."""
    net = result["desk_net"]
    t_value = net["nw_t"]
    status = "ok" if net["mean_bp_per_event"] is not None and t_value is not None else "failed"
    return {
        "candidate_id": candidate,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": "net_bp_per_event",
        "value": net["mean_bp_per_event"],
        "unit": "yield_bp",
        "n_obs": result["events"],
        "cost_id": "desk-v1",
        "code": code,
        "status": status,
        "note": f"USD 3k DV01 decision unit, Newey-West t = {t_value}",
    }


def main() -> None:
    """Check timing and compute and write only public, finite research statistics."""
    verify_boundaries()
    inf = Inference.load()
    windows, provenance = study_windows()
    dev, val = (windows[name] for name in WINDOWS)
    full = Window(start=dev.start, end=val.end)
    counts = cast("dict[str, int]", provenance["counts"])
    releases, controls, sessions, calendar_audit = calendar(full, counts["events"])
    dev_dates = pd.DatetimeIndex(releases.index[in_window(pd.DatetimeIndex(releases.index), dev)])
    rng = np.random.default_rng(20261204)
    market = {}
    for root in ("ZN", "ZF"):
        bars = morning_bars(
            "bars_1s",
            root,
            ["instrument_id", "symbol", "open", "close"],
            full,
            bar_s=1,
            expected_count=counts[f"bars_1s/{root}"],
        )
        market[root] = market_replay(bars, treasury_front(root, full), root, rng)
        del bars
    es_bars = morning_bars(
        "bars_es_1m",
        "ES",
        ["instrument_id", "symbol", "close", "volume"],
        full,
        bar_s=60,
        expected_count=counts["bars_es_1m"],
    )
    market["ES"], es_audit = es_replay(es_bars, dev_dates, rng)
    desk = desk_cost.load(pre1.study_dir() / "desk_cost.toml")
    rules = (BASE, *SECONDARIES, BENCHMARK)
    panels = {}
    checks = {}
    for rule in rules:
        dates = controls if rule == BENCHMARK else releases
        if rule in SECONDARIES:
            dates = dates.loc[dev_dates]
        if rule.ism_only:
            dates = dates.loc[
                dates["releases"].map(lambda tags: "ism_mfg" in tags or "ism_svc" in tags)
            ]
        checks[rule.candidate_id] = check_positions(
            pd.DatetimeIndex(dates.index), market[rule.signal_root], rule
        )
        panels[rule.candidate_id] = score(
            dates, sessions, market, rule, decision_order_cost(desk[rule.root])
        )
    h1 = {name: summary(panels[BASE.candidate_id], win, inf) for name, win in windows.items()}
    benchmark = {
        name: summary(panels[BENCHMARK.candidate_id], win, inf) for name, win in windows.items()
    }
    spreads = {
        name: compare_control(
            event_net(panels[BASE.candidate_id], win),
            event_net(panels[BENCHMARK.candidate_id], win),
        )
        for name, win in windows.items()
    }
    diagnostics = {
        "through_2014_03": summary(
            panels[BASE.candidate_id],
            Window(start=dev.start, end=FIRST_POST_PAPER - pd.Timedelta(days=1)),
            inf,
        ),
        "from_2014_04": summary(
            panels[BASE.candidate_id], Window(start=FIRST_POST_PAPER, end=dev.end), inf
        ),
    }
    secondary = {
        rule.candidate_id: summary(panels[rule.candidate_id], dev, inf) for rule in SECONDARIES
    }
    t_values = [item["desk_net"]["nw_t"] for item in secondary.values()]
    p_values = [
        float(stats.norm.sf(t_value)) if t_value is not None else 1.0 for t_value in t_values
    ]
    corrected = inf.holm(p_values, "holm")
    selectable = (BASE, *SECONDARIES)
    returns = {rule.candidate_id: event_net(panels[rule.candidate_id], dev) for rule in selectable}
    trial_sharpes = [
        float(x.mean() / x.std(ddof=1))
        for x in returns.values()
        if len(x) >= 3 and x.std(ddof=1) > 0
    ]
    dispersion = float(np.std(trial_sharpes, ddof=1)) if len(trial_sharpes) > 1 else None
    dsr = {
        candidate: {
            key: finite(value) if isinstance(value, float) else value
            for key, value in inf.dsr(x, len(selectable), dispersion).items()
        }
        for candidate, x in returns.items()
    }
    output = {
        "study": "PRE-1",
        "run_id": RUN_ID,
        "decision_dv01_usd": UNIT_DV01_USD,
        "cost_id": "desk-v1",
        "stress_cost_id": "tick-v1 + one exit tick",
        "extract": provenance,
        "data_quality": {
            "calendar": calendar_audit,
            "morning_inputs": {root: replay.quality for root, replay in market.items()},
            "es_front": es_audit,
        },
        "h1": h1,
        "benchmarks": {
            "zero": {
                name: {
                    "mean_bp_per_event": 0.0,
                    "h1_minus_zero_bp": item["desk_net"]["mean_bp_per_event"],
                    "h1_vs_zero_nw_t": item["desk_net"]["nw_t"],
                }
                for name, item in h1.items()
            },
            "non_release": benchmark,
            "h1_minus_non_release": spreads,
        },
        "diagnostics": diagnostics,
        "secondary": {
            candidate: {
                "summary": item,
                "one_sided_p": p,
                "holm_p": adj,
            }
            for (candidate, item), p, adj in zip(
                secondary.items(), p_values, corrected, strict=True
            )
        },
        "deflated_sharpe_development": dsr,
        "kill_criteria": gates(h1, diagnostics["from_2014_04"], spreads["development"]),
        "n_variants_evaluated": len(selectable),
        "n_secondary_tests": len(SECONDARIES),
        "n_benchmarks_with_evaluated_positions": 1,
        "causality": {"synthetic_boundaries": "passed", "replays": checks},
    }
    here = Path(__file__).resolve().parent
    code = sha256(Path(__file__).read_bytes()).hexdigest()
    records = [
        trial_record(candidate, sample, item, code)
        for candidate, summaries in [(BASE.candidate_id, h1), (BENCHMARK.candidate_id, benchmark)]
        for sample, item in summaries.items()
    ] + [
        trial_record(candidate, "development", item, code) for candidate, item in secondary.items()
    ]
    (here / "results.json").write_text(json.dumps(output, indent=2, allow_nan=False) + "\n")
    (here / "trials.jsonl").write_text(
        "".join(json.dumps(record, allow_nan=False) + "\n" for record in records)
    )


if __name__ == "__main__":
    main()
