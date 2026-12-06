#!/usr/bin/env python3
"""Replay the frozen LIQ-1 development and validation study.

Run with ``USTALPHA_DATA_DIR`` set to the LIQ-1 extract using ``uv run --locked python``.
Decision dates are New York session labels. P&L is in yield bp per USD 3,000 DV01 unit.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import os
import subprocess
import sys
import warnings
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Literal, Protocol, TypedDict, cast

import numpy as np
import numpy.typing as npt
import pandas as pd
import statsmodels.api as sm
from scipy import stats

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import liq1, ofi1

HERE = Path(__file__).resolve().parent
SIGNALS = HERE.parents[1]
DATE = "session_date"
WINDOWS = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
}
LAST_DATE = WINDOWS["validation"][1]
UNIT_DV01_USD = 3000
COST_ID = "desk-v1"
RUN_ID = "codex-r1-20261205"
SEED = 20261205
LOOKBACK = 252
RV_LOOKBACK = 20
RV_MEDIAN_MIN = 60
BOOT_DRAWS = 2000
BLOCK_LENGTH = 20
ZN_DURATION = 6.3  # ONI-1 definition 5, also used for its C1 yield changes.
ZF_DURATION = 4.1  # OFI-1 definitions 7 and 8.
ZF_USD_PER_POINT = 1000.0
FEE_USD_PER_CONTRACT = 2.50
STATES = ("low", "mid", "high")
H1 = "LIQ-1/H1/vix-ratio"
EQUAL = "LIQ-1/B/unscaled"
OWN_VOL = "LIQ-1/B/rv-scaled"
INVERSE = "LIQ-1/B/inverse-vix"
H2 = "LIQ-1/H2/ofi1b"
SECONDARY = (
    "LIQ-1/S1/same-day",
    "LIQ-1/S2/gate",
    "LIQ-1/S3/vix-level",
    "LIQ-1/S4/long-only",
    "LIQ-1/S5/price-fade",
    "LIQ-1/S6/continuous",
)
ONI_H1 = "ONI-1/H1/base"
ONI_LONG = "ONI-1/S1/long-only"
ONI_PRICE = "ONI-1/B/price-fade"
ONI_CONTINUOUS = "ONI-1/S6/continuous"
TRADE_COLUMNS = ["position_units", "gross_bp", "net_bp", "stress_net_bp"]

type FloatArray = npt.NDArray[np.float64]
type DatesArray = npt.NDArray[np.datetime64]
type OFIVariant = tuple[str, str, int, float, int, str, str, float]


class ONISignals(Protocol):
    """Base replay functions published with ONI-1, plus its reporting calendar."""

    Inputs: Callable[..., object]
    Costs: Callable[..., object]

    def load_flows(self) -> dict[str, pd.DataFrame]:
        """Return one-minute tick-rule flow in contracts by root."""

    def load_bars(self, root: str) -> pd.DataFrame:
        """Return one-minute bars with UTC starts and New York clock offsets."""

    def session_dates(self) -> tuple[list[date], list[date]]:
        """Return valid New York session dates and weekend artifacts."""

    def build_signals(
        self, flows: dict[str, pd.DataFrame], zn: pd.DataFrame, sessions: list[date]
    ) -> pd.DataFrame:
        """Build the registered ONI features at 16:00 New York."""

    def build_night(self, zn: pd.DataFrame, sessions: list[date]) -> pd.DataFrame:
        """Find the next session's replay endpoints by decision date."""

    def tick_lookup(self, zn_front: pd.DataFrame) -> pd.DataFrame:
        """Find ticks in price points keyed by ZN symbol, id and date."""

    def expanding_z(self, x: pd.Series) -> pd.Series:
        """Scale each value by the standard deviation of earlier sessions."""

    def overnight_returns(self, inp: object, ticks: pd.DataFrame) -> pd.DataFrame:
        """Return overnight yield-bp P&L and stress costs per ZN DV01 unit."""

    def positions(self, sig: pd.DataFrame) -> dict[str, pd.Series]:
        """Compute signed positions in DV01 units from the 16:00 decision."""

    def scored_index(
        self, sig: pd.DataFrame, night: pd.DataFrame, sessions: list[date], weekend: list[date]
    ) -> tuple[dict[str, pd.Index], dict[str, dict[str, object]]]:
        """Return each window's daily score index and exclusion accounting."""

    def describe_scored(
        self, sig: pd.DataFrame, r: pd.DataFrame, night: pd.DataFrame, idx: pd.Index
    ) -> dict[str, object]:
        """Count fallback bars and list no-signal or incomplete-target dates."""

    def book(
        self,
        w: pd.Series,
        gross_unit: pd.Series,
        stress_unit: pd.Series,
        c: object,
        index: pd.Index,
    ) -> pd.DataFrame:
        """Build the immutable base book in yield bp and signed DV01 units."""


class OFIBase(Protocol):
    """OFI-1b calendar and contract selection used internally by its published variant."""

    def trading_days(self) -> list[date]:
        """Return the regular New York dates in the OFI extract."""

    def traded_contract(self, root: str, days: list[date]) -> pd.Series:
        """Return the OFI front or second contract id known for each trading day."""


class OFIGrid(Protocol):
    """Open prices used by the OFI-1b engine, indexed by session and minute."""

    open: FloatArray


class OFIPanel(Protocol):
    """Aligned days and decision minutes from the OFI-1b replay."""

    days: list[date]
    g: dict[str, OFIGrid]

    def fwd(self, unit: str, h: int) -> FloatArray:
        """Replay h-minute P&L in yield bp for every unit-long entry."""


class OFIRound2(Protocol):
    """Published OFI-1b implementation, called only for v01 at the decision cost."""

    st: OFIBase
    VARIANTS: list[OFIVariant]
    Panel: Callable[[list[date], str], OFIPanel]

    def positions(self, p: OFIPanel, v: OFIVariant, fomc: set[date]) -> FloatArray:
        """Return the faded signed unit positions after the FOMC and overlap blocks."""


class QuantStats(Protocol):
    """Tested skill calculations for the secondary family and mean inference."""

    def nw_t_mean(self, x: FloatArray, lags: int) -> float:
        """Return the Newey-West t for a sample mean."""

    def adjust_pvalues(self, p: Sequence[float], method: str) -> list[float]:
        """Adjust family p-values in their original order."""

    def dsr(self, r: FloatArray, n_trials: int, sr_trials_std: float) -> dict[str, float]:
        """Return DSR probability relative to the family's per-session Sharpe dispersion."""


@dataclass(frozen=True, slots=True, kw_only=True)
class Replay:
    """Scored date panels, audited exclusions and trades in chronological order."""

    index: dict[str, pd.Index]
    accounting: dict[str, dict[str, object]]
    trades: pd.DataFrame


@dataclass(frozen=True, slots=True, kw_only=True)
class ONIReplay:
    """Published replay inputs retained in memory for diagnostics and causality checks."""

    engine: ONISignals
    zn: pd.DataFrame
    flows: dict[str, pd.DataFrame]
    sessions: list[date]
    signal: pd.DataFrame
    returns: pd.DataFrame
    costs: object
    base: Replay


class ReproductionCheck(TypedDict):
    """One row of the required agreement check, before any use of VIX."""

    sessions: int
    trades: int
    expected_trades: int
    mean_metric: str
    mean_bp: float
    expected_mean_bp: float
    nw_t: float
    expected_nw_t: float
    passed: bool


@dataclass(frozen=True, slots=True, kw_only=True)
class VIXHistory:
    """Sorted New York observation dates and FRED closes, kept in memory."""

    dates: DatesArray
    closes: FloatArray


class MeanPnl(TypedDict):
    """Mean P&L in yield bp and USD at the fixed DV01 unit."""

    bp_per_trade: float | None
    bp_per_session: float
    usd_per_trade: float | None
    usd_per_session: float


class Performance(TypedDict):
    """Trade and date statistics for one view of a base or scaled book."""

    trades: int
    sessions: int
    gross: MeanPnl
    cost: MeanPnl
    net: MeanPnl
    nw_t: float | None
    nw_lag_sessions: int
    sharpe_annual: float | None
    hit_rate: float | None
    units_traded: float
    net_bp_per_unit_traded: float | None
    stress: MeanPnl
    stress_net_bp_per_unit_traded: float | None


class DeltaStats(TypedDict):
    """Timing uplift and concentration at the frozen window's mean weight."""

    mean_bp_per_session: float
    mean_bp_per_base_trade: float | None
    nw_t: float | None
    nw_lag_sessions: int
    by_year: dict[str, dict[str, int | float | None]]
    leave_one_year_out_mean_range_bp_per_session: list[float | None]
    leave_one_year_out_nw_t_range: list[float | None]
    largest_abs_session: dict[str, str | float]


@dataclass(frozen=True, slots=True, kw_only=True)
class Comparison:
    """Paired comparison with aligned daily series, including zero on inactive dates."""

    w_bar: float
    unscaled: Performance
    scaled: Performance
    normalized: Performance
    delta: DeltaStats
    delta_sharpe: float
    interval_90: list[float]
    daily: pd.DataFrame


def load_module(name: str, path: Path) -> ModuleType:
    """Import a published local study or calculation without running its CLI."""
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot import {name}"
        raise ImportError(msg)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def in_window(d: date, window: str) -> bool:
    """Whether New York date d lies in the registered window, inclusive."""
    start, end = WINDOWS[window]
    return start <= d <= end


def check_dates(dates: list[date]) -> None:
    """Fail closed on duplicate, unordered or post-2022 date labels."""
    if not dates or dates != sorted(set(dates)) or dates[-1] > LAST_DATE:
        msg = "expected unique, sorted pre-2023 dates"
        raise ValueError(msg)


def oni_trades(
    engine: ONISignals, pos: pd.Series, returns: pd.DataFrame, costs: object, index: pd.Index
) -> pd.DataFrame:
    """Extract the filled overnight trades in yield bp, indexed by decision date."""
    book = engine.book(pos, returns["full"], returns["stress"], costs, index)
    trades = book.loc[book["traded"], ["w", "gross", "net", "stress"]].set_axis(
        TRADE_COLUMNS, axis="columns"
    )
    if not np.isfinite(trades.to_numpy()).all():
        msg = "missing ONI-1 trade return or stress"
        raise ValueError(msg)
    return trades


def replay_oni() -> ONIReplay:
    """Replay published ONI-1 H1 from the LIQ-1 top level, without VIX."""
    engine = cast(ONISignals, load_module("oni1_published", SIGNALS / "ONI-1/claude/study.py"))
    sessions, weekends = engine.session_dates()
    check_dates(sorted(sessions + weekends))
    zn, flows = engine.load_bars("ZN"), engine.load_flows()
    signal = engine.build_signals(flows, zn, sessions)
    night = engine.build_night(zn, sessions)
    matched = night.dropna(subset=["symbol_e", "symbol_x"])
    assert matched["symbol_e"].eq(matched["symbol_x"]).all()
    assert matched["off_e"].between(-330, -315).all()
    assert matched["off_x"].between(164, 179).all()
    ticks = engine.tick_lookup(zn.loc[zn["is_front"]])
    unit_cost = desk_cost.load(liq1.study_dir() / "desk_cost.toml")["ZN"]
    costs = engine.Costs(desk_rt_bp=unit_cost.round_trip_bp(desk_cost.DECISION_K))
    returns = engine.overnight_returns(engine.Inputs(sig=signal, night=night), ticks)
    index, published = engine.scored_index(signal, night, sessions, weekends)
    position = engine.positions(signal)[ONI_H1]
    trades = pd.concat([oni_trades(engine, position, returns, costs, ix) for ix in index.values()])
    accounting = {
        window: published[window] | engine.describe_scored(signal, returns, night, ix)
        for window, ix in index.items()
    }
    for window, ix in index.items():
        exclusions = {d for d in sessions + weekends if in_window(d, window)} - set(ix)
        accounting[window]["excluded_dates"] = [d.isoformat() for d in sorted(exclusions)]
        assert len(ix) + len(exclusions) == published[window]["sessions_in_window"]
    return ONIReplay(
        engine=engine,
        zn=zn,
        flows=flows,
        sessions=sessions,
        signal=signal,
        returns=returns,
        costs=costs,
        base=Replay(index=index, accounting=accounting, trades=trades),
    )


def ofi_tick_lookup(days: list[date], traded: pd.Series) -> pd.Series:
    """Find ZF tick points per execution date by id, raw symbol and definition validity."""
    keys = ofi1.bars_1m("ZF")[[DATE, "instrument_id", "symbol"]].drop_duplicates()
    keys[DATE] = pd.to_datetime(keys[DATE]).dt.date
    keys = keys.loc[keys[DATE].isin(days) & (keys[DATE].map(traded) == keys["instrument_id"])]
    ins = pd.read_parquet(ofi1.study_dir() / "instruments.parquet")
    ins = ins.loc[ins["root"] == "ZF"]
    joined = keys.merge(
        ins, left_on=["instrument_id", "symbol"], right_on=["instrument_id", "raw_symbol"]
    )
    valid = joined.loc[
        (joined["first_seen"].dt.date <= joined[DATE])
        & (joined["last_seen"].dt.date >= joined[DATE])
    ]
    ticks = (
        valid[[DATE, "min_price_increment"]]
        .drop_duplicates()
        .set_index(DATE)["min_price_increment"]
    )
    ticks = ticks.reindex(days)
    if ticks.isna().any() or (ticks <= 0).any():
        msg = "a traded OFI-1b session has no valid ZF tick definition"
        raise ValueError(msg)
    return cast(pd.Series, ticks)


def ofi_child(fomc: set[date]) -> dict[str, object]:
    """Run published v01 on the sub-extract with its published fill and daily calendar."""
    module = load_module("ofi1b_published", SIGNALS / "OFI-1/claude/round2.py")
    engine = cast(OFIRound2, module)
    days = engine.st.trading_days()
    check_dates(days)
    variant = next(v for v in engine.VARIANTS if v[0] == "v01")
    _, root, _, _, horizon, _, _, order_k = variant
    assert root == "ZF"
    assert order_k == desk_cost.DECISION_K
    panel = engine.Panel(days, "tick")
    with warnings.catch_warnings():
        # The strip has no finite same-clock scores during its rolling warm-up.
        warnings.filterwarnings("ignore", message="Mean of empty slice", category=RuntimeWarning)
        pos = engine.positions(panel, variant, fomc)
    fwd = panel.fwd(root, horizon)
    row, minute = np.nonzero((pos != 0) & np.isfinite(fwd))
    executed_days = [panel.days[i] for i in sorted(set(row))]
    price = panel.g[root].open[row, minute]
    ticks = ofi_tick_lookup(executed_days, engine.st.traded_contract(root, days))
    trade_dates = [panel.days[i] for i in row]
    tick_points = ticks.reindex(trade_dates).to_numpy() + FEE_USD_PER_CONTRACT / ZF_USD_PER_POINT
    tick_bp = 1e4 * tick_points / (price * ZF_DURATION)
    position = pos[row, minute]
    gross = position * fwd[row, minute]
    cost = desk_cost.load(ofi1.study_dir() / "desk_cost.toml")[root].round_trip_bp(order_k)
    available = sorted(pd.to_datetime(ofi1.sessions()[DATE]).dt.date)
    check_dates(available)
    assert set(panel.days) <= set(days) <= set(available)
    missed = np.sum((pos != 0) & ~np.isfinite(fwd), axis=1)
    accounting = {
        w: {
            "sessions_in_window": sum(in_window(d, w) for d in available),
            "scored": sum(in_window(d, w) for d in panel.days),
            "non_regular_or_missing_1459": [
                d.isoformat() for d in sorted(set(available) - set(days)) if in_window(d, w)
            ],
            "no_tradable_zn_contract": [
                d.isoformat() for d in sorted(set(days) - set(panel.days)) if in_window(d, w)
            ],
            "scheduled_fomc_days_scored": sum(d in fomc and in_window(d, w) for d in panel.days),
            "entries_missing_fill": {
                d.isoformat(): int(n)
                for d, n in zip(panel.days, missed, strict=True)
                if n and in_window(d, w)
            },
        }
        for w in WINDOWS
    }
    return {
        "days": [d.isoformat() for d in panel.days],
        "accounting": accounting,
        "trades": {
            DATE: [d.isoformat() for d in trade_dates],
            "position_units": position.tolist(),
            "gross_bp": gross.tolist(),
            "net_bp": (gross - cost).tolist(),
            "stress_net_bp": (gross - tick_bp).tolist(),
        },
    }


def replay_ofi() -> Replay:
    """Read only the frozen scheduled FOMC dates and run v01 in a separate process."""
    events = liq1.fomc_events()
    dates = pd.to_datetime(events["date"]).dt.date
    check_dates(sorted(set(dates)))
    scheduled = sorted(set(dates.loc[pd.to_numeric(events["scheduled"]) == 1]))
    env = os.environ | {"USTALPHA_DATA_DIR": str(liq1.ofi1_dir())}
    child = subprocess.run(
        [sys.executable, "-B", str(Path(__file__).resolve()), "--ofi-child"],
        env=env,
        input=json.dumps([d.isoformat() for d in scheduled]),
        capture_output=True,
        text=True,
        check=False,
    )
    if child.returncode:
        sys.stderr.write(child.stderr)
        child.check_returncode()
    result = json.loads(child.stdout)
    days = [date.fromisoformat(d) for d in result["days"]]
    check_dates(days)
    index = {w: pd.Index([d for d in days if in_window(d, w)], name=DATE) for w in WINDOWS}
    accounting = result["accounting"]
    for w, ix in index.items():
        counts = accounting[w]
        excluded = sorted(counts["non_regular_or_missing_1459"] + counts["no_tradable_zn_contract"])
        counts["excluded_dates"] = excluded
        assert len(ix) + len(excluded) == counts["sessions_in_window"]
    trades = pd.DataFrame(result["trades"])
    trades[DATE] = pd.to_datetime(trades[DATE]).dt.date
    return Replay(index=index, accounting=accounting, trades=trades.set_index(DATE))


def nw_lag(n: int) -> int:
    """Registered Newey-West lag in sample periods."""
    return max(int(4 * (n / 100) ** (2 / 9)), 2)


def nw_t(qar: QuantStats, values: FloatArray) -> float | None:
    """Bartlett-kernel t for a mean on a regularly ordered series in yield bp."""
    return finite_number(qar.nw_t_mean(values, nw_lag(len(values))))


def daily_sum(trades: pd.Series, index: pd.Index) -> pd.Series:
    """Sum trades by New York date and retain scored flat sessions at zero."""
    return trades.groupby(level=0).sum().reindex(index, fill_value=0.0)


def reproduction_gate(
    qar: QuantStats, oni: Replay, ofi: Replay
) -> dict[str, dict[str, ReproductionCheck]]:
    """Print both base replays against the registered counts, means and daily NW t."""
    observed: dict[str, dict[str, ReproductionCheck]] = {}
    for name, replay, by_trade, expected in (
        ("ONI-1 H1", oni, True, ((387, 0.164, 2.18), (173, 0.209, 1.78))),
        ("OFI-1b v01", ofi, False, ((1438, 0.0556, 4.01), (588, 0.0128, 0.54))),
    ):
        comparison: dict[str, ReproductionCheck] = {}
        for (w, ix), (n_ref, mean_ref, t_ref) in zip(replay.index.items(), expected, strict=True):
            trade_net = replay.trades.loc[replay.trades.index.isin(ix), "net_bp"]
            daily = daily_sum(trade_net, ix).to_numpy(dtype=np.float64)
            mean = float(trade_net.mean() if by_trade else daily.mean())
            t = nw_t(qar, daily)
            assert t is not None
            passed = abs(len(trade_net) - n_ref) <= 1 and abs(mean - mean_ref) <= 0.002
            metric = "net_bp_per_trade" if by_trade else "net_bp_per_session"
            comparison[w] = {
                "sessions": len(ix),
                "trades": len(trade_net),
                "expected_trades": n_ref,
                "mean_metric": metric,
                "mean_bp": mean,
                "expected_mean_bp": mean_ref,
                "nw_t": t,
                "expected_nw_t": t_ref,
                "passed": passed,
            }
            print(
                f"{name} {w} | {len(ix):,} sessions | {len(trade_net):,} trades (ref {n_ref:,}) | "
                f"{metric} {mean:+.6f} (ref {mean_ref:+.4f}) | "
                f"daily NW t {t:+.4f} (ref {t_ref:+.2f}) | {'pass' if passed else 'FAIL'}",
                flush=True,
            )
        observed[name] = comparison
    return observed


def finite_number(value: float) -> float | None:
    """Encode statistics with undefined values as JSON null."""
    return float(value) if math.isfinite(value) else None


def vix_features(history: VIXHistory, dates: pd.Index, *, same_day: bool) -> pd.DataFrame:
    """Form V/M, sizing weight and state using 252 eligible New York closes per date."""
    cutoff: Literal["left", "right"] = "right" if same_day else "left"
    end = np.searchsorted(history.dates, np.asarray(dates, dtype="datetime64[D]"), side=cutoff)
    if (end < LOOKBACK).any():
        msg = "a scored decision has fewer than 252 eligible VIX closes"
        raise ValueError(msg)
    trailing = np.lib.stride_tricks.sliding_window_view(history.closes, LOOKBACK)[end - LOOKBACK]
    last = trailing[:, -1]
    k = last / np.median(trailing, axis=1)
    return pd.DataFrame(
        {
            "k": k,
            "w": k.clip(0.5, 2.0),
            "state": np.select((k <= 0.90, k <= 1.10), STATES[:2], default="high"),
            "level_weight": (last / 20).clip(0.5, 2.0),
            "vix_ge_30": last >= 30,
            "observation_date": history.dates[end - 1],
        },
        index=dates,
    )


def load_vix() -> VIXHistory:
    """Load only the frozen observation dates and positive finite VIX closes."""
    vix = liq1.vix().sort_values("date")
    check_dates(pd.to_datetime(vix["date"]).dt.date.to_list())
    closes = vix["vix"].to_numpy(dtype=np.float64)
    if not np.isfinite(closes).all() or (closes <= 0).any():
        msg = "invalid VIX close in the frozen extract"
        raise ValueError(msg)
    return VIXHistory(dates=vix["date"].to_numpy(dtype="datetime64[D]"), closes=closes)


def c1_marks(zn: pd.DataFrame) -> pd.DataFrame:
    """Take the 14:59 ZN front close or last front close from 14:00 through 14:59 NY."""
    c1 = zn.loc[
        zn["is_front"] & zn["off"].between(840, 899),
        [DATE, "instrument_id", "symbol", "close", "ts", "off"],
    ]
    latest = c1.sort_values("ts").drop_duplicates(DATE, keep="last")
    return latest.set_index(pd.DatetimeIndex(latest["ts"] + pd.Timedelta(minutes=1)))


def realized_vol(marks: pd.DataFrame) -> pd.DataFrame:
    """RMS yield bp and trailing median ratio at a completed ZN C1 mark."""
    prev = marks.shift(1)
    same = (marks["instrument_id"] == prev["instrument_id"]) & (marks["symbol"] == prev["symbol"])
    change_bp = (-1e4 * (marks["close"] / prev["close"] - 1) / ZN_DURATION).where(same)
    squared = change_bp.pow(2).rolling(RV_LOOKBACK, min_periods=1).mean()
    # The window counts marked sessions. A switch occupies a session but supplies no return.
    rv_bp = np.sqrt(squared.where(np.arange(len(marks)) >= RV_LOOKBACK - 1))
    median_bp = rv_bp.rolling(LOOKBACK, min_periods=RV_MEDIAN_MIN).median()
    return pd.DataFrame(
        {
            "rv_bp": rv_bp,
            "k_rv": rv_bp / median_bp,
            "same_contract_change": same,
            "changes_in_rv": change_bp.rolling(RV_LOOKBACK, min_periods=1).count(),
        },
        index=marks.index,
    )


def previous_mark_vol(marks: pd.DataFrame, rv: pd.DataFrame, dates: pd.Index) -> pd.DataFrame:
    """Use the last marked session strictly before each decision date, bridging missing marks."""
    mark_days = marks[DATE].to_numpy(dtype="datetime64[D]")
    decisions = np.asarray(dates, dtype="datetime64[D]")
    loc = np.searchsorted(mark_days, decisions, side="left") - 1
    metrics = ["rv_bp", "k_rv"]
    values = rv[metrics].to_numpy()[loc.clip(min=0)]
    values[loc < 0] = np.nan
    return pd.DataFrame(values, index=dates, columns=metrics)


def finite_range(values: Sequence[float | None]) -> list[float | None]:
    """Minimum and maximum across defined values."""
    finite = [v for v in values if v is not None]
    return [min(finite), max(finite)] if finite else [None, None]


def annual_sharpe(values: FloatArray) -> float | None:
    """Annualised Sharpe on the daily net series, with sample standard deviation."""
    sd = float(values.std(ddof=1)) if len(values) > 1 else 0.0
    return float(math.sqrt(252) * values.mean() / sd) if sd > 0 else None


def paired_sharpe_interval(unscaled: FloatArray, scaled: FloatArray) -> list[float]:
    """Percentile 90% CI for Sharpe(S)-Sharpe(U), using joint stationary blocks of sessions."""
    n = len(unscaled)
    rng = np.random.default_rng(SEED)
    index = rng.integers(n, size=(n, BOOT_DRAWS), dtype=np.int32)
    restart = rng.random(size=index.shape) < 1 / BLOCK_LENGTH
    for t in range(1, n):
        index[t] = np.where(restart[t], index[t], (index[t - 1] + 1) % n)

    def sharpes(x: FloatArray) -> FloatArray:
        sampled = x[index]
        sd = sampled.std(axis=0, ddof=1)
        return cast(FloatArray, np.sqrt(252) * sampled.mean(axis=0) / sd)

    delta = sharpes(scaled) - sharpes(unscaled)
    if not np.isfinite(delta).all():
        msg = "undefined Sharpe difference in the paired bootstrap"
        raise ValueError(msg)
    return [float(v) for v in np.quantile(delta, (0.05, 0.95))]


def mean_pnl(total_bp: float, n_trades: int, n_sessions: int) -> MeanPnl:
    """Convert a summed yield-bp amount into trade and session averages."""
    return {
        "bp_per_trade": total_bp / n_trades if n_trades else None,
        "bp_per_session": total_bp / n_sessions,
        "usd_per_trade": total_bp * UNIT_DV01_USD / n_trades if n_trades else None,
        "usd_per_session": total_bp * UNIT_DV01_USD / n_sessions,
    }


def performance(qar: QuantStats, trades: pd.DataFrame, day_net: pd.Series) -> Performance:
    """Net, cost, gross and stress at the registered per-unit cost, including scored flats."""
    filled = trades.loc[trades["position_units"] != 0]
    gross, net, stress = (float(filled[k].sum()) for k in TRADE_COLUMNS[1:])
    days, n = len(day_net), len(filled)
    units = float(filled["position_units"].abs().sum())
    x = day_net.to_numpy(dtype=np.float64)
    return {
        "trades": n,
        "sessions": days,
        "gross": mean_pnl(gross, n, days),
        "cost": mean_pnl(gross - net, n, days),
        "net": mean_pnl(net, n, days),
        "nw_t": nw_t(qar, x),
        "nw_lag_sessions": nw_lag(days),
        "sharpe_annual": annual_sharpe(x),
        "hit_rate": float((filled["net_bp"] > 0).mean()) if n else None,
        "units_traded": units,
        "net_bp_per_unit_traded": net / units if units else None,
        "stress": mean_pnl(stress, n, days),
        "stress_net_bp_per_unit_traded": stress / units if units else None,
    }


def delta_statistics(qar: QuantStats, delta: pd.Series, n_trades: int) -> DeltaStats:
    """Attribute daily yield-bp uplift and measure sensitivity holding window w_bar fixed."""
    years = np.array([d.year for d in delta.index])
    values = delta.to_numpy(dtype=np.float64)
    total = float(values.sum())
    by_year: dict[str, dict[str, int | float | None]] = {}
    for y in np.unique(years):
        this = years == y
        yr_sum = float(values[this].sum())
        omitted = values[~this]
        by_year[str(y)] = {
            "sessions": int(this.sum()),
            "sum_delta_bp": yr_sum,
            "mean_delta_bp_per_session": float(values[this].mean()),
            "share_of_window_delta": yr_sum / total if total else None,
            "leave_out_mean_bp_per_session": float(omitted.mean()) if omitted.size else None,
            "leave_out_nw_t": nw_t(qar, omitted) if omitted.size else None,
        }
    largest = int(np.argmax(np.abs(values)))
    return {
        "mean_bp_per_session": float(values.mean()),
        "mean_bp_per_base_trade": total / n_trades if n_trades else None,
        "nw_t": nw_t(qar, values),
        "nw_lag_sessions": nw_lag(len(delta)),
        "by_year": by_year,
        "leave_one_year_out_mean_range_bp_per_session": finite_range(
            [r["leave_out_mean_bp_per_session"] for r in by_year.values()]
        ),
        "leave_one_year_out_nw_t_range": finite_range(
            [r["leave_out_nw_t"] for r in by_year.values()]
        ),
        "largest_abs_session": {
            "date": str(delta.index[largest]),
            "delta_bp": float(values[largest]),
            "mean_without_bp_per_session": float(np.delete(values, largest).mean()),
        },
    }


def compare(
    qar: QuantStats, trades: pd.DataFrame, dates: pd.Index, session_weights: pd.Series
) -> Comparison:
    """Compare base and sized trades on the same sessions at the registered linear unit cost."""
    weights = session_weights.reindex(trades.index).to_numpy(dtype=np.float64)
    if not len(weights) or not np.isfinite(weights).all() or (weights < 0).any():
        msg = "comparison has no trades or invalid sizing weights"
        raise ValueError(msg)
    w_bar = float(weights.mean())
    if w_bar <= 0:
        msg = "all candidate weights are zero"
        raise ValueError(msg)
    scaled = trades.mul(weights, axis=0)
    raw_day = daily_sum(trades["net_bp"], dates)
    scaled_day = daily_sum(scaled["net_bp"], dates)
    normalized_day = scaled_day / w_bar
    delta = normalized_day - raw_day
    np.testing.assert_allclose(
        delta, daily_sum(trades["net_bp"] * (weights / w_bar - 1), dates), atol=1e-12
    )
    raw_stats = performance(qar, trades, raw_day)
    scaled_stats = performance(qar, scaled, scaled_day)
    raw_sr, scaled_sr = raw_stats["sharpe_annual"], scaled_stats["sharpe_annual"]
    assert raw_sr is not None
    assert scaled_sr is not None
    return Comparison(
        w_bar=w_bar,
        unscaled=raw_stats,
        scaled=scaled_stats,
        normalized=performance(qar, scaled / w_bar, normalized_day),
        delta=delta_statistics(qar, delta, len(trades)),
        delta_sharpe=scaled_sr - raw_sr,
        interval_90=paired_sharpe_interval(
            raw_day.to_numpy(dtype=np.float64), scaled_day.to_numpy(dtype=np.float64)
        ),
        daily=pd.DataFrame(
            {"U": raw_day, "S": scaled_day, "S_over_w_bar": normalized_day, "delta_bp": delta},
            index=dates,
        ),
    )


def window_trades(trades: pd.DataFrame, dates: pd.Index) -> pd.DataFrame:
    """Keep trades in a given chronological daily scoring panel."""
    return trades.loc[trades.index.isin(dates)]


def summarize(pair: Comparison) -> dict[str, object]:
    """Serialize a paired result without the underlying trade ledger."""
    return {
        "w_bar": pair.w_bar,
        "U": pair.unscaled,
        "S": pair.scaled,
        "S_over_w_bar": pair.normalized,
        "delta": pair.delta,
        "delta_sharpe_annual": pair.delta_sharpe,
        "delta_sharpe_90pct_interval": pair.interval_90,
    }


def state_table(trades: pd.DataFrame, features: pd.DataFrame) -> dict[str, object]:
    """Trade outcomes by lagged VIX state and the unadjusted high-minus-low Welch contrast."""
    by_trade = trades.join(features[["state", "rv_bp"]], how="left", validate="many_to_one")
    nets = {s: by_trade.loc[by_trade["state"] == s, "net_bp"] for s in STATES}
    by_state = {}
    for state, net in nets.items():
        subset = by_trade.loc[by_trade["state"] == state]
        state_days = features.index[features["state"].eq(state)]
        state_net = daily_sum(net, state_days).to_numpy(dtype=np.float64)
        mean = float(net.mean())
        sd = float(net.std(ddof=1))
        gross_over_vol = subset["gross_bp"] / subset["rv_bp"].where(subset["rv_bp"] > 0)
        by_state[state] = {
            "sessions": len(state_days),
            "trades": len(net),
            "mean_net_bp_per_trade": finite_number(mean),
            "sd_net_bp_per_trade": finite_number(sd),
            "net_mean_over_sd_per_trade": finite_number(mean / sd) if sd > 0 else None,
            "annual_sharpe_on_sessions_in_state": annual_sharpe(state_net),
            "hit_rate": float(net.gt(0).mean()) if len(net) else None,
            "mean_gross_over_rv": finite_number(float(gross_over_vol.mean())),
            "trades_with_rv": int(gross_over_vol.notna().sum()),
        }
    contrast = stats.ttest_ind(nets["high"], nets["low"], equal_var=False)
    return {
        "by_state": by_state,
        "high_minus_low": {
            "net_bp_per_trade": finite_number(float(nets["high"].mean() - nets["low"].mean())),
            "welch_t": finite_number(float(contrast.statistic)),
            "p_two_sided": finite_number(float(contrast.pvalue)),
        },
    }


def slope(trades: pd.DataFrame, features: pd.DataFrame, predictors: list[str]) -> dict[str, object]:
    """OLS in yield bp with Bartlett HAC errors over date-ordered trades."""
    x = features.loc[trades.index, predictors].to_numpy(dtype=np.float64)
    design = sm.add_constant(x, has_constant="add")
    lag = nw_lag(len(trades))
    model = sm.OLS(trades["net_bp"].to_numpy(), design, missing="raise").fit(
        cov_type="HAC", cov_kwds={"maxlags": lag}
    )
    effects = {
        name: {"coefficient_bp": float(beta), "nw_t": float(t)}
        for name, beta, t in zip(
            ["intercept", *predictors], model.params, model.tvalues, strict=True
        )
    }
    return {"trades": len(trades), "nw_lag_trades": lag, "effects": effects}


def by_state_side(trades: pd.DataFrame, features: pd.DataFrame) -> dict[str, object]:
    """ONI-1 trade counts and mean net bp for each lagged VIX state and side."""
    states = features["state"].reindex(trades.index)
    out: dict[str, object] = {}
    for state in STATES:
        side_rows = {}
        for side, sign in (("long", 1), ("short", -1)):
            n = trades.loc[(states == state) & (trades["position_units"] * sign > 0), "net_bp"]
            side_rows[side] = {"trades": len(n), "mean_net_bp_per_trade": finite_number(n.mean())}
        out[state] = side_rows
    return out


def diagnostics(
    qar: QuantStats,
    trades: pd.DataFrame,
    features: pd.DataFrame,
    signal: pd.DataFrame,
    w_bar: float,
) -> dict[str, object]:
    """Registered VIX, own-vol, signal-magnitude, side and gross-uplift diagnostics."""
    idx = features.index
    z_abs = signal.loc[idx, "z_h1"].abs()
    traded = features.loc[trades.index]
    stress_dates = idx[features["vix_ge_30"]]
    high = window_trades(trades, stress_dates)
    high_w = features.loc[high.index, "w"]
    high_raw = float(high["net_bp"].sum())
    high_scaled = float((high["net_bp"] * high_w).sum())
    high_uplift = high_scaled / float(high_w.mean()) - high_raw if len(high_w) else 0.0
    gross_delta = daily_sum(trades["gross_bp"] * (traded["w"] / w_bar - 1), idx)
    return {
        "correlation_k_w_rv_sessions": finite_number(features["k"].corr(features["w_rv"])),
        "correlation_k_abs_z_sessions": finite_number(features["k"].corr(z_abs)),
        "correlation_k_w_rv_trades": finite_number(traded["k"].corr(traded["w_rv"])),
        "correlation_k_abs_z_trades": finite_number(traded["k"].corr(z_abs.reindex(trades.index))),
        "vix_ge_30": {
            "sessions": len(stress_dates),
            "trades": len(high),
            "U": mean_pnl(high_raw, len(high), len(stress_dates)),
            "S": mean_pnl(high_scaled, len(high), len(stress_dates)),
            "delta_bp_per_high_vix_session_at_subgroup_w_bar": high_uplift / len(stress_dates),
        },
        "trades_by_state_and_side": by_state_side(trades, features),
        "gross_delta": delta_statistics(qar, gross_delta, len(trades)),
    }


def public_daily(
    pair: Comparison, trades: pd.DataFrame, features: pd.DataFrame
) -> dict[str, list[str] | list[float]]:
    """Release only dates, signed units, ratios, states and derived daily yield-bp returns."""
    units = daily_sum(trades["position_units"], features.index)
    return {
        DATE: [d.isoformat() for d in features.index],
        "base_signed_units": units.to_list(),
        "scaled_signed_units": (units * features["w"]).to_list(),
        "k": features["k"].to_list(),
        "w": features["w"].to_list(),
        "state": features["state"].to_list(),
        **{f"{name}_bp": pair.daily[name].to_list() for name in ("U", "S", "S_over_w_bar")},
        "delta_bp": pair.daily["delta_bp"].to_list(),
    }


def report_h1(
    qar: QuantStats,
    pair: Comparison,
    trades: pd.DataFrame,
    features: pd.DataFrame,
    signal: pd.DataFrame,
) -> dict[str, object]:
    """H1 comparison, states, HAC slope regressions and public daily table for one window."""
    return summarize(pair) | {
        "state_table": state_table(trades, features),
        "slopes": {
            "on_k": slope(trades, features, ["k"]),
            "on_k_and_k_rv": slope(trades, features, ["k", "k_rv"]),
        },
        "diagnostics": diagnostics(qar, trades, features, signal, pair.w_bar),
        "daily": public_daily(pair, trades, features),
    }


def secondaries(
    qar: QuantStats, oni: ONIReplay, features: pd.DataFrame, same_day: pd.Series
) -> dict[str, Comparison]:
    """Evaluate only the six registered development secondary contrasts."""
    idx = oni.base.index["development"]
    h1 = window_trades(oni.base.trades, idx)
    positions = oni.engine.positions(oni.signal)
    alternative_base = [
        oni_trades(oni.engine, positions[k], oni.returns, oni.costs, idx)
        for k in (ONI_LONG, ONI_PRICE, ONI_CONTINUOUS)
    ]
    w = features["w"]
    books = (h1, h1, h1, *alternative_base)
    weights = (same_day, features["k"].gt(1).astype(float), features["level_weight"], w, w, w)
    return {
        candidate: compare(qar, book, idx, weight)
        for candidate, book, weight in zip(SECONDARY, books, weights, strict=True)
    }


def multiple_testing(
    qar: QuantStats, primary: Comparison, secondary: dict[str, Comparison]
) -> tuple[dict[str, dict[str, object]], dict[str, object]]:
    """Holm for the six directional Delta tests and DSR on seven development scaled books."""
    pvals = []
    for v in secondary.values():
        t = v.delta["nw_t"]
        assert t is not None
        pvals.append(float(stats.norm.sf(t)))
    holm = qar.adjust_pvalues(pvals, method="holm")
    secondary_reports = {
        k: summarize(v) | {"p_one_sided": p, "p_holm": adj}
        for (k, v), p, adj in zip(secondary.items(), pvals, holm, strict=True)
    }
    scaled = {
        k: v.daily["S"].to_numpy(dtype=np.float64) for k, v in ({H1: primary} | secondary).items()
    }
    dispersion = float(np.std([r.mean() / r.std(ddof=1) for r in scaled.values()], ddof=1))
    dsr = {k: qar.dsr(v, len(scaled), dispersion) for k, v in scaled.items()}
    return secondary_reports, {
        "sample": "development",
        "target": "scaled daily net Sharpe",
        "trials": len(scaled),
        "results": dsr,
    }


def assert_vix_causal(
    history: VIXHistory, expected: pd.DataFrame, *, same_day: bool
) -> tuple[pd.Series, int]:
    """Perturb every disallowed VIX close for every decision and replay that date's weight."""
    decision_days = np.asarray(expected.index, dtype="datetime64[D]")
    cut = np.searchsorted(history.dates, decision_days, side="right" if same_day else "left")
    weights = np.empty(len(expected))
    for i, tail in enumerate(cut):
        modified = history.closes.copy()
        modified[tail:] = 2.5 * modified[tail:] + 17.0
        changed = VIXHistory(dates=history.dates, closes=modified)
        frame = vix_features(changed, expected.index[i : i + 1], same_day=same_day)
        weights[i] = frame["w"].iloc[0]
        np.testing.assert_array_equal(frame["k"], expected["k"].iloc[i : i + 1])
    np.testing.assert_array_equal(weights, expected["w"])
    source_dates = expected["observation_date"].to_numpy(dtype="datetime64[D]")
    assert np.all(source_dates <= decision_days if same_day else source_dates < decision_days)
    return pd.Series(weights, index=expected.index), int(np.sum(len(history.dates) - cut))


def replay_suffix_z(
    engine: ONISignals, original: pd.Series, changed: pd.Series, dates: pd.Index
) -> pd.Series:
    """Re-run each published expanding z with that decision's exact corrupt suffix."""
    positions = original.index.get_indexer(dates)
    assert (positions >= 0).all()
    original_values, corrupt_values = original.to_numpy(), changed.to_numpy()
    replayed = np.empty(len(dates))
    for i, loc in enumerate(positions):
        mixed = corrupt_values.copy()
        mixed[: loc + 1] = original_values[: loc + 1]
        replayed[i] = engine.expanding_z(pd.Series(mixed, index=original.index)).iloc[loc]
    return pd.Series(replayed, index=dates)


def assert_oni_causal(
    oni: ONIReplay, dates: pd.Index, w: pd.Series, replayed_w: pd.Series
) -> dict[str, object]:
    """Verify the ONI cutoff with raw input corruption and exact date-wise feature suffixes."""
    engine = oni.engine
    rng = np.random.default_rng(SEED)
    price_factor = rng.uniform(0.8, 1.2, size=len(oni.zn))
    zn = oni.zn.assign(open=oni.zn["open"] * price_factor, close=oni.zn["close"] * price_factor)
    price_only = engine.build_signals(oni.flows, zn, oni.sessions)
    np.testing.assert_array_equal(price_only["z_h1"], oni.signal["z_h1"])
    # The raw inputs actually used for each date must finish by its 16:00 cutoff. This
    # partitions the transformation of every future row from the history held fixed for d.
    for flow in oni.flows.values():
        relevant = flow.loc[flow["m"].between(780, 959), [DATE, "ts"]]
        assert relevant["ts"].dt.tz_convert("America/New_York").dt.date.eq(relevant[DATE]).all()
    corrupted_flow = {
        root: f.assign(
            buy_volume=f["buy_volume"] * 1.73 + 1, sell_volume=f["sell_volume"] * 1.31 + 2
        )
        for root, f in oni.flows.items()
    }
    corrupted = engine.build_signals(corrupted_flow, zn, oni.sessions)
    changed = oni.signal.loc[dates].copy()
    for raw, z in (("rsv_h1", "z_h1"), ("pm_bp", "z_pm")):
        changed[z] = replay_suffix_z(engine, oni.signal[raw], corrupted[raw], dates)
        np.testing.assert_array_equal(changed[z], oni.signal.loc[dates, z])
        assert (corrupted[raw] - oni.signal[raw]).abs().gt(1e-12).any()
    base_positions = engine.positions(oni.signal.loc[dates])
    new_positions = engine.positions(changed)
    for variant in (ONI_H1, ONI_LONG, ONI_PRICE, ONI_CONTINUOUS):
        np.testing.assert_array_equal(base_positions[variant], new_positions[variant])
        np.testing.assert_array_equal(
            base_positions[variant] * w, new_positions[variant] * replayed_w
        )
    return {
        "passed": True,
        "decisions_checked": len(dates),
        "price_rows_corrupted": len(zn),
        "flow_rows_corrupted_for_suffix_replay": sum(map(len, corrupted_flow.values())),
        "h1_price_cutoff_et": "15:00",
        "flow_and_price_fade_cutoff_et": "16:00",
        "signals_positions_and_weighted_positions_unchanged": True,
    }


def assert_factor_checks(history: VIXHistory, marks: pd.DataFrame) -> None:
    """Run the repository's truncation, perturbation and purity check on VIX and C1 RV."""
    frame = pd.DataFrame({"close": history.closes}, index=pd.to_datetime(history.dates, utc=True))

    def vix_at_its_close(obs: pd.DataFrame) -> pd.Series:
        index = pd.DatetimeIndex(obs.index)
        source = VIXHistory(
            dates=index.to_numpy(dtype="datetime64[D]"), closes=obs["close"].to_numpy(dtype=float)
        )
        available = index[LOOKBACK - 1 :]
        return vix_features(source, pd.Index(available.date), same_day=True)["w"].set_axis(
            available
        )

    assert_causal(vix_at_its_close, frame, seed=SEED)
    assert_causal(realized_vol, marks[["close", "instrument_id", "symbol"]], seed=SEED)


def known_answers() -> None:
    """Check exact VIX date, the missing-date case and C1/roll timing on toy prices."""
    start = np.datetime64("2020-01-01")
    when = np.arange(start, start + np.timedelta64(LOOKBACK + 1, "D"))
    history = VIXHistory(dates=when, closes=np.r_[np.full(LOOKBACK, 10.0), 30.0])
    event = date.fromisoformat(str(when[-1]))
    next_day = date.fromisoformat(str(when[-1] + np.timedelta64(1, "D")))
    ix = pd.Index([event, next_day])
    np.testing.assert_array_equal(vix_features(history, ix, same_day=False)["w"], (1.0, 2.0))
    np.testing.assert_array_equal(vix_features(history, ix, same_day=True)["w"], (2.0, 2.0))

    times = pd.date_range("2022-01-03 19:59", periods=90, freq="B", tz="UTC")
    roll = np.arange(len(times)) >= 70
    marks = pd.DataFrame(
        {
            DATE: times.date,
            "ts": times,
            "off": 899,
            "is_front": True,
            "close": 100 * 1.00063 ** np.arange(len(times)) * (1 + roll / 5),
            "instrument_id": np.where(roll, 2, 1),
            "symbol": np.where(roll, "B", "A"),
        }
    )
    one = marks.iloc[[10]]
    marks = pd.concat(
        [
            marks.drop(index=10),
            one.assign(off=895, ts=one["ts"] - pd.Timedelta(minutes=4)),
            one.assign(off=900, ts=one["ts"] + pd.Timedelta(minutes=1), close=999.0),
        ]
    )
    c1 = c1_marks(marks)
    assert c1.loc[c1[DATE] == times[10].date(), "off"].item() == 895
    rv = realized_vol(c1)
    assert rv["changes_in_rv"].iloc[70] == 19
    assert not rv["same_contract_change"].iloc[70]
    np.testing.assert_allclose(rv["rv_bp"].iloc[70], 1.0)
    lagged = previous_mark_vol(c1, rv, pd.Index([times[70].date()]))
    np.testing.assert_allclose(lagged["rv_bp"], rv["rv_bp"].iloc[69])


def scored_dates(oni: Replay, ofi: Replay) -> pd.Index:
    """All scored pre-2023 New York decisions across both base rules."""
    all_days: list[date] = sorted(
        {d for replay in (oni, ofi) for ix in replay.index.values() for d in ix}
    )
    check_dates(all_days)
    return pd.Index(all_days, name=DATE)


def prepare_features(
    oni: ONIReplay, ofi: Replay, history: VIXHistory
) -> tuple[pd.DataFrame, pd.Series, dict[str, object], dict[str, object]]:
    """Join the features only after reproduction and prove their decision clocks."""
    known_answers()
    dates = scored_dates(oni.base, ofi)
    lagged_vix = vix_features(history, dates, same_day=False)
    same_day = vix_features(history, oni.base.index["development"], same_day=True)
    corrupted_w, lagged_count = assert_vix_causal(history, lagged_vix, same_day=False)
    _, same_day_count = assert_vix_causal(history, same_day, same_day=True)
    oni_dates = oni.base.index["development"].append(oni.base.index["validation"])
    oni_checks = assert_oni_causal(
        oni, oni_dates, lagged_vix.loc[oni_dates, "w"], corrupted_w.loc[oni_dates]
    )
    marks = c1_marks(oni.zn)
    assert_factor_checks(history, marks)
    rv = realized_vol(marks)
    features = lagged_vix.join(previous_mark_vol(marks, rv, dates))
    features = features.assign(
        w_rv=features["k_rv"].clip(0.5, 2.0), w_inv=(1 / features["k"]).clip(0.5, 2.0)
    )
    assert features.loc[oni_dates, ["rv_bp", "w_rv"]].notna().all().all()
    data = {
        "vix_observations": len(history.dates),
        "vix_first_date": str(history.dates[0]),
        "vix_last_date": str(history.dates[-1]),
        "c1_marks": len(marks),
        "c1_fallback_marks": int(marks["off"].ne(899).sum()),
        "c1_same_contract_changes": int(rv["same_contract_change"].sum()),
        "c1_roll_changes_omitted": int((~rv["same_contract_change"]).sum()) - 1,
        "oni_scored_dates_without_c1_mark": sorted(
            str(d) for d in set(oni_dates) - set(marks[DATE])
        ),
        "h1_weights_clipped_upper_by_window": {
            k: int(lagged_vix.loc[ix, "k"].gt(2).sum()) for k, ix in oni.base.index.items()
        },
        "h1_weights_clipped_lower_by_window": {
            k: int(lagged_vix.loc[ix, "k"].lt(0.5).sum()) for k, ix in oni.base.index.items()
        },
    }
    causality = {
        "passed": True,
        "vix_lagged_decisions_checked": len(lagged_vix),
        "vix_lagged_disallowed_observations_corrupted": lagged_count,
        "vix_same_day_decisions_checked": len(same_day),
        "vix_same_day_disallowed_observations_corrupted": same_day_count,
        "vix_and_c1_assert_causal_passed": True,
        "known_answer_boundaries_passed": True,
        "oni": oni_checks,
    }
    return features, same_day["w"], causality, data


def kill_criteria(
    development: Comparison, validation: Comparison, own_vol: Comparison
) -> tuple[str, dict[str, dict[str, object]]]:
    """Apply the six registered kills, conditional on reproduction and clocks passing."""
    dev_bp = development.delta["mean_bp_per_session"]
    dev_t = development.delta["nw_t"]
    val_bp = validation.delta["mean_bp_per_session"]
    sr, own_sr = development.scaled["sharpe_annual"], own_vol.scaled["sharpe_annual"]
    min_mean = development.delta["leave_one_year_out_mean_range_bp_per_session"][0]
    stress = development.scaled["stress_net_bp_per_unit_traded"]
    assert dev_t is not None
    assert sr is not None
    assert own_sr is not None
    assert min_mean is not None
    assert stress is not None
    pass_1 = dev_bp > 0 and dev_t >= 1.5
    pass_2 = development.delta_sharpe > 0
    pass_3 = val_bp > 0
    eligible = pass_1 and pass_2 and pass_3
    criteria: dict[str, dict[str, object]] = {
        "1": {
            "criterion": "development Delta > 0 and NW t >= 1.5",
            "verdict": "pass" if pass_1 else "reject",
            "delta_bp_per_session": dev_bp,
            "nw_t": dev_t,
        },
        "2": {
            "criterion": "development SR(S) > SR(U)",
            "verdict": "pass" if pass_2 else "reject",
            "delta_sharpe_annual": development.delta_sharpe,
        },
        "3": {
            "criterion": "validation Delta > 0",
            "verdict": "pass" if pass_3 else "reject",
            "delta_bp_per_session": val_bp,
        },
        "4": {
            "criterion": "own-volatility cap if development SR(S) <= SR(own-vol)",
            "condition_observed": sr <= own_sr,
            "sharpe_scaled": sr,
            "sharpe_own_vol": own_sr,
        },
        "5": {
            "criterion": "concentration cap if any development leave-year-out Delta <= 0",
            "condition_observed": min_mean <= 0,
            "min_mean_bp_per_session": min_mean,
        },
        "6": {
            "criterion": "stress cap if development S stress net per unit <= 0",
            "condition_observed": stress <= 0,
            "stress_net_bp_per_unit_traded": stress,
        },
    }
    for k in ("4", "5", "6"):
        cap = criteria[k]
        if eligible:
            cap["verdict"] = "caps at watch" if cap["condition_observed"] else "pass"
        else:
            cap["verdict"] = "not applicable"
            cap["reason"] = "requires kills 1-3 to pass"
    return ("watch" if eligible else "rejected"), criteria


class Trial(TypedDict):
    """One registered candidate-window result using the repository's trial schema."""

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


def trial(
    candidate: str,
    window: str,
    metric: str,
    value: float | None,
    n: int,
    *,
    note: str,
    code: str,
    status: str = "ok",
) -> Trial:
    """Construct the public record for a registered evaluation or failed base replay."""
    return {
        "candidate_id": candidate,
        "run_id": RUN_ID,
        "sample": window,
        "metric": metric,
        "value": value,
        "unit": "bp",
        "n_obs": n,
        "cost_id": COST_ID,
        "code": code,
        "status": status,
        "note": note,
    }


def trial_records(comparisons: dict[str, dict[str, Comparison]], code: str) -> list[Trial]:
    """Record the primary statistic per evaluated rule and window; full metrics are in JSON."""
    rows = []
    for candidate, windows in comparisons.items():
        for window, pair in windows.items():
            if candidate == EQUAL:
                rows.append(
                    trial(
                        candidate,
                        window,
                        "net_bp_per_trade",
                        pair.unscaled["net"]["bp_per_trade"],
                        pair.unscaled["trades"],
                        note="Equal-size ONI-1 H1",
                        code=code,
                    )
                )
            else:
                note = (
                    "OFI-1b, exposed, reported"
                    if candidate == H2
                    else "Equal-average-size timing uplift"
                )
                rows.append(
                    trial(
                        candidate,
                        window,
                        "delta_bp_per_session",
                        pair.delta["mean_bp_per_session"],
                        pair.scaled["sessions"],
                        note=note,
                        code=code,
                    )
                )
    return rows


def evaluate_windows(
    qar: QuantStats, oni: ONIReplay, ofi: Replay, features: pd.DataFrame
) -> tuple[
    dict[str, dict[str, Comparison]], dict[str, dict[str, object]], dict[str, dict[str, object]]
]:
    """Score the two H1 windows, three benchmarks and the exposed OFI-1b windows."""
    comparisons: dict[str, dict[str, Comparison]] = {
        k: {} for k in (H1, EQUAL, OWN_VOL, INVERSE, H2)
    }
    primary = {}
    reported_ofi = {}
    for window in WINDOWS:
        ix = oni.base.index[window]
        trades = window_trades(oni.base.trades, ix)
        state = features.loc[ix]
        for candidate, weights in (
            (H1, state["w"]),
            (EQUAL, pd.Series(1.0, index=ix)),
            (OWN_VOL, state["w_rv"]),
            (INVERSE, state["w_inv"]),
        ):
            comparisons[candidate][window] = compare(qar, trades, ix, weights)
        primary[window] = report_h1(qar, comparisons[H1][window], trades, state, oni.signal)

        ofi_ix = ofi.index[window]
        ofi_trades = window_trades(ofi.trades, ofi_ix)
        ofi_state = features.loc[ofi_ix]
        pair = compare(qar, ofi_trades, ofi_ix, ofi_state["w"])
        comparisons[H2][window] = pair
        reported_ofi[window] = summarize(pair) | {
            "exposure": "exposed, reported",
            "state_table": state_table(ofi_trades, ofi_state),
            "daily": public_daily(pair, ofi_trades, ofi_state),
        }
    return comparisons, primary, reported_ofi


def evaluate(
    qar: QuantStats, oni: ONIReplay, ofi: Replay, meta: dict[str, object], code: str
) -> tuple[dict[str, object], list[Trial]]:
    """Run the frozen sizing study without opening any holdout or evaluating extra variants."""
    features, same_day, causality, data = prepare_features(oni, ofi, load_vix())
    comparisons, h1, h2 = evaluate_windows(qar, oni, ofi, features)
    secondary = secondaries(qar, oni, features, same_day)
    dev = comparisons[H1]["development"]
    secondary_details, dsr = multiple_testing(qar, dev, secondary)
    verdict, kills = kill_criteria(
        dev, comparisons[H1]["validation"], comparisons[OWN_VOL]["development"]
    )
    comparisons.update({k: {"development": v} for k, v in secondary.items()})
    trials = trial_records(comparisons, code)
    results = meta | {
        "verdict": verdict,
        "use": "none" if verdict == "rejected" else "research benchmark",
        "H1": h1,
        "benchmarks": {
            k: {w: summarize(v) for w, v in comparisons[k].items()}
            for k in (EQUAL, OWN_VOL, INVERSE)
        },
        "H2": h2,
        "window_availability": {
            "H1_holdout": "reserved for ONI-1's single holdout run",
            "H2_reused_holdout": "absent from this extract, reserved for the owner run",
            "forward": "unavailable in this extract",
        },
        "secondary": secondary_details,
        "deflated_sharpe": dsr,
        "causality": causality,
        "data_checks": data,
        "session_accounting": {"ONI-1 H1": oni.base.accounting, "OFI-1b v01": ofi.accounting},
        "kill_criteria": kills,
        "n_variants_evaluated": len(comparisons),
        "n_candidate_window_evaluations": len(trials),
        "n_development_family_trials": len(SECONDARY) + 1,
        "bootstrap": {
            "method": "paired stationary",
            "mean_block_sessions": BLOCK_LENGTH,
            "draws": BOOT_DRAWS,
            "seed": SEED,
            "confidence": 0.90,
        },
    }
    return results, trials


def write_results(results: dict[str, object], trials: list[Trial]) -> None:
    """Write aggregate results, derived daily series and the per-window trial ledger here."""
    artifacts = {
        "results.json": json.dumps(results, indent=1, allow_nan=False) + "\n",
        "trials.jsonl": "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials),
    }
    for name, body in artifacts.items():
        path = HERE / name
        staging = path.with_suffix(path.suffix + ".part")
        staging.write_text(body, encoding="utf-8")
        staging.replace(path)


def main() -> int:
    """Reproduce the frozen bases before accessing VIX or evaluating any timing rule."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--ofi-child", action="store_true", help=argparse.SUPPRESS)
    parser.add_argument(
        "--gate-only", action="store_true", help="Print base results without loading VIX"
    )
    args = parser.parse_args()
    if args.ofi_child:
        print(
            json.dumps(
                ofi_child({date.fromisoformat(d) for d in json.load(sys.stdin)}), allow_nan=False
            )
        )
        return 0
    if not os.environ.get("USTALPHA_DATA_DIR"):
        parser.error("set USTALPHA_DATA_DIR to the frozen LIQ-1 extract")
    qar = cast(
        QuantStats,
        load_module(
            "liq1_qar", HERE.parents[3] / ".claude/skills/quant-alpha-research/scripts/qar.py"
        ),
    )
    ofi = replay_ofi()
    oni = replay_oni()
    gate = reproduction_gate(qar, oni.base, ofi)
    passed = all(row["passed"] for windows in gate.values() for row in windows.values())
    if args.gate_only:
        return int(not passed)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    meta: dict[str, object] = {
        "study": "LIQ-1",
        "researcher": "codex",
        "run_id": RUN_ID,
        "code_sha256": code,
        "cost_id": COST_ID,
        "stress_cost_id": "tick-v1",
        "decision_unit_dv01_usd": UNIT_DV01_USD,
        "reproduction_gate": {"passed": passed, "compared_before_joining_vix": True, "bases": gate},
    }
    if not passed:
        trials = [
            trial(
                candidate,
                w,
                row["mean_metric"],
                row["mean_bp"],
                row["trades"] if base == "ONI-1 H1" else row["sessions"],
                note="Unscaled reproduction before VIX; sizing unevaluated",
                code=code,
                status="ok" if row["passed"] else "failed",
            )
            for base, candidate in (("ONI-1 H1", EQUAL), ("OFI-1b v01", H2))
            for w, row in gate[base].items()
        ]
        write_results(
            meta | {"verdict": "blocked at reproduction", "n_variants_evaluated": 0}, trials
        )
        return 1
    results, trials = evaluate(qar, oni, ofi, meta, code)
    write_results(results, trials)
    print(
        f"LIQ-1 {results['verdict']} | {len(trials)} registered candidate-window results",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
