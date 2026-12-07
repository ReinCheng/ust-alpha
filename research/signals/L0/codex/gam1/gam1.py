"""Run the frozen GAM-1 ZN gamma-regime screen on its development extract."""

import csv
import fcntl
import hashlib
import json
import math
import os
import sys
from collections.abc import Collection, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time
from enum import StrEnum
from pathlib import Path
from tempfile import TemporaryDirectory
from typing import TypedDict
from zoneinfo import ZoneInfo

import matplotlib
import numpy as np
import pandas as pd
from matplotlib import pyplot as plt
from numpy.lib.stride_tricks import sliding_window_view
from numpy.typing import NDArray
from statsmodels.stats.sandwich_covariance import S_hac_simple

from ustalpha.data._duckdb import connect_utc
from ustalpha.eval import desk_cost

NY = ZoneInfo("America/New_York")
START = date(2010, 6, 7)
STOP = date(2019, 1, 1)
WINDOWS = {
    "development": (START, STOP),
    "2011-12": (date(2011, 1, 1), date(2013, 1, 1)),
    "2013-15": (date(2013, 1, 1), date(2016, 1, 1)),
    "2016-18": (date(2016, 1, 1), STOP),
}
RUN_ID = "codex-gam1-20261207"
COST_ID = "desk-v1"
CARD_REV = "51dd860947df88675a52ad987714e54240be20ba"
CLOCKS = (11 * 60, 12 * 60, 13 * 60, 14 * 60)
MARK_1500 = 15 * 60
HOLD_MIN = 60
PATH_MIN = 120
MAX_MISSING_MIN = 5
YIELD_BP_PER_LOG_POINT = -10_000.0 / 6.3
DAILY_LAG = 5
BOOTSTRAP_DRAWS = 2_000
BOOTSTRAP_SEED = 20261207
VALIDATION_SCALE = 4.0 / ((STOP - START).days / 365.2425)
CHAIN_KEY = ["option_root", "series", "expiry_at", "underlying", "underlying_id"]
STRIKE_KEY = [*CHAIN_KEY, "strike_px"]
OI_KEY = [*STRIKE_KEY, "side"]
UNDERLYING_KEY = ["underlying", "underlying_id"]
TRADES_COLUMNS = ["session", "clock", "regime", "r60_sign", "net_bp", "rule"]
REPO = Path(__file__).resolve().parents[5]


class Rule(StrEnum):
    """The card's three trade rules. S2 is a difference of means."""

    HIGH_FADE = "H1"
    LOW_FOLLOW = "S1"
    BENCHMARK = "benchmark"


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """One row per UTC-labelled session with ZN prices indexed by NY bar-end minute."""

    front_id: pd.Series
    close_px: NDArray[np.float64]


@dataclass(frozen=True, slots=True, kw_only=True)
class GammaDay:
    """Morning chain coverage and unsigned dollar gamma per 1% move."""

    gamma_usd: float = math.nan
    series: int = 0
    weekly_series: int = 0
    strikes: int = 0
    series_strikes: int = 0
    option_rows: int = 0
    rows_without_settle: int = 0
    oldest_oi_calendar_days: int | None = None


@dataclass(frozen=True, slots=True, kw_only=True)
class RuleTrades:
    """Realized trades and their aligned gross directional path in yield bp."""

    ledger: pd.DataFrame
    path_bp: NDArray[np.float64]


@dataclass(frozen=True, slots=True, kw_only=True)
class Summary:
    """Means in yield bp per trade, with trade and session-grid inference."""

    n: int
    n_eff: float | None
    gross_bp_per_trade: float | None
    net_bp_per_trade: float | None
    nw_t_trade_lag0: float | None
    nw_t_daily_lag5: float | None
    largest_day_share: float | None


class PathPoint(TypedDict):
    """One minute of the gross impulse path and its pointwise 95% band in yield bp."""

    minute: int
    n: int
    mean_bp: float | None
    lo_bp: float | None
    hi_bp: float | None


class MechanismPoint(PathPoint):
    """One minute of the high-minus-low gross fade path."""

    n_high: int
    n_low: int


@dataclass(frozen=True, slots=True, kw_only=True)
class TradeResult:
    """Full and split-window statistics for a traded rule."""

    windows: dict[str, Summary]
    impulse_path: list[PathPoint]
    expected_validation_n: float
    expected_validation_n_eff: float | None
    validation_mde_bp: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Contrast:
    """Inference about high-minus-low fade payoffs, in yield bp."""

    summary: Summary
    n_high: int
    n_low: int
    se_trade_bp: float | None
    se_daily_bp: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Bootstrap:
    """Percentile interval for a contrast resampled by session."""

    lo_bp: float | None
    hi_bp: float | None
    valid_draws: int


@dataclass(frozen=True, slots=True, kw_only=True)
class MechanismWindow:
    """S2 point estimate, counts and interval for one development window."""

    summary: Summary
    n_high: int
    n_low: int
    bootstrap: Bootstrap


@dataclass(frozen=True, slots=True, kw_only=True)
class MechanismResult:
    """Full and split-window statistics for the S2 diagnostic."""

    windows: dict[str, MechanismWindow]
    impulse_path: list[MechanismPoint]
    expected_validation_n: float
    expected_validation_n_eff: float | None
    validation_mde_bp: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class ScreenResult:
    """All reportable GAM-1 results with no underlying prices or cost inputs."""

    run_id: str
    code: str
    sample: str
    cost_id: str
    rules: dict[Rule, TradeResult]
    s2: MechanismResult
    coverage: dict[str, object]
    gates: dict[str, bool]
    h1_beats_benchmark: bool
    pass_to_l1: bool


class Trial(TypedDict):
    """Existing shared L0 ledger format."""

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


def read_extract(data: Path) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Read only bounded development observations from the frozen extract."""
    manifest = json.loads((data / "MANIFEST.json").read_text())
    if (
        manifest["span"] != [START.isoformat(), STOP.isoformat()]
        or manifest["roots"] != ["ZN"]
        or manifest["all_contracts"]
    ):
        raise ValueError("GAM-1 requires the frozen, development-only ZN front extract")
    cutoff = datetime.combine(STOP, time(), tzinfo=UTC)
    with connect_utc() as con:
        bars = con.execute(
            """
            SELECT ts, session_date, instrument_id, close
            FROM read_parquet(?)
            WHERE session_date >= ? AND session_date < ? AND ts < ?
            """,
            [str(data / "bars_1m/root=ZN/part.parquet"), START, STOP, cutoff],
        ).df()
        rolls = con.execute(
            """
            SELECT session_date, front_id FROM read_parquet(?)
            WHERE root = 'ZN' AND session_date >= ? AND session_date < ?
            ORDER BY session_date
            """,
            [str(data / "rolls.parquet"), START, STOP],
        ).df()
        options = con.execute(
            """
            SELECT trade_date, available_at, option_root, series, expiry_at, underlying,
                underlying_id, strike_px, side, open_interest, future_settle_px, future_settle_at
            FROM read_parquet(?)
            WHERE family = 'ZN' AND trade_date < ? AND available_at < ?
            """,
            [str(data / "option_oi/part.parquet"), STOP, cutoff],
        ).df()
    if (
        len(bars) != manifest["counts"]["ZN"]
        or len(options) != manifest["counts"]["option_oi/ZN"]
        or min(len(bars), len(rolls), len(options)) == 0
    ):
        raise ValueError("GAM-1 development row counts do not match the extract manifest")
    return bars, rolls, options


def event_days(path: Path, *, scheduled_fomc: bool) -> frozenset[date]:
    """Read event dates from the repository's date-ordered calendars through 2018."""
    days: set[date] = set()
    with path.open(newline="") as stream:
        header = next(csv.reader(stream))
        if header[0] != ("date" if scheduled_fomc else "auction_date"):
            raise ValueError("calendar must have event date in its first column")
        scheduled_col = header.index("scheduled") if scheduled_fomc else None
        for line in stream:
            day = date.fromisoformat(line.partition(",")[0])
            if day >= STOP:
                break
            if day >= START and (
                scheduled_col is None or next(csv.reader([line]))[scheduled_col] == "1"
            ):
                days.add(day)
    return frozenset(days)


def build_tape(bars: pd.DataFrame, rolls: pd.DataFrame) -> Tape:
    """Align bar closes (points) to the exact NY minute at which each is observable."""
    sessions = pd.DatetimeIndex(rolls["session_date"], tz=UTC, name="session")
    front = pd.Series(rolls["front_id"].to_numpy(), index=sessions, name="front_id")
    if not sessions.is_unique or not sessions.is_monotonic_increasing or front.isna().any():
        raise ValueError("rolls need unique, sorted sessions with one front id each")
    session_labels = pd.DatetimeIndex(bars["session_date"], tz=UTC)
    slots = sessions.get_indexer(session_labels)
    local = pd.DatetimeIndex(pd.to_datetime(bars["ts"], utc=True)).tz_convert(NY)
    prices = bars["close"].to_numpy(dtype=np.float64)
    if (
        (slots < 0).any()
        or not np.array_equal(front.to_numpy()[slots], bars["instrument_id"].to_numpy())
        or (local != local.floor("min")).any()
        or not (np.isfinite(prices) & (prices > 0)).all()
    ):
        raise ValueError("bars must have positive prices, start on minutes and match the front id")
    same_day = local.date == session_labels.date
    minutes = local.hour.to_numpy() * 60 + local.minute.to_numpy() + 1
    day_slots, ends = slots[same_day], minutes[same_day]
    if pd.MultiIndex.from_arrays([day_slots, ends]).has_duplicates:
        raise ValueError("duplicate front-contract minute closes")
    tape = np.full((len(sessions), 24 * 60 + 1), np.nan)
    tape[day_slots, ends] = prices[same_day]
    return Tape(front_id=front, close_px=tape)


def prior_volatility(tape: Tape) -> pd.Series:
    """Annualized sample volatility from the 20 sessions before each 08:00 NY decision."""
    marks = pd.Series(np.log(tape.close_px[:, MARK_1500]), index=tape.front_id.index)
    same_contract = tape.front_id.eq(tape.front_id.shift())
    returns = marks.diff().where(same_contract)
    vol = returns.shift().rolling(20, min_periods=2).std() * math.sqrt(252.0)
    return vol.where((np.arange(len(vol)) >= 20) & vol.gt(0)).rename("sigma_ann")


def black76_gamma(
    future_px: NDArray[np.float64],
    strike_px: NDArray[np.float64],
    expiry_years: NDArray[np.float64],
    sigma_ann: float,
) -> NDArray[np.float64]:
    """Undiscounted Black-76 call/put gamma in option points per squared futures point."""
    scale = sigma_ann * np.sqrt(expiry_years)
    d1 = np.log(future_px / strike_px) / scale + 0.5 * scale
    density = np.exp(-0.5 * d1**2) / math.sqrt(2.0 * math.pi)
    return density / (future_px * scale)


def _settlement_updates(options: pd.DataFrame) -> pd.DataFrame:
    priced = options.loc[
        options["future_settle_at"].notna()
        & np.isfinite(options["future_settle_px"])
        & options["future_settle_px"].gt(0)
    ]
    settle_key = [*UNDERLYING_KEY, "trade_date", "future_settle_at", "future_settle_px"]
    updates: pd.DataFrame = priced.groupby(settle_key, as_index=False, sort=False).agg(
        available_at=("available_at", "min")
    )
    known_at = updates["available_at"].where(
        updates["available_at"].gt(updates["future_settle_at"]), updates["future_settle_at"]
    )
    return updates.assign(known_at=known_at).sort_values("known_at", ignore_index=True)


def _morning_snapshot(
    options: pd.DataFrame,
    updates: pd.DataFrame,
    cutoff: pd.Timestamp,
    session: pd.Timestamp,
    sigma_ann: float,
) -> GammaDay:
    eligible = options.loc[options["available_at"].lt(cutoff)]
    if eligible.empty:
        return GammaDay()
    latest = eligible.sort_values(["trade_date", "available_at"]).drop_duplicates(
        OI_KEY, keep="last"
    )
    known = updates.sort_values(["trade_date", "future_settle_at"]).drop_duplicates(
        UNDERLYING_KEY, keep="last"
    )
    snapshot = latest.merge(
        known[[*UNDERLYING_KEY, "future_settle_px"]],
        on=UNDERLYING_KEY,
        how="left",
        validate="many_to_one",
    )
    usable = snapshot.loc[snapshot["future_settle_px"].notna()]
    mass_usd = math.nan
    if not usable.empty and math.isfinite(sigma_ann) and sigma_ann > 0:
        f_px = usable["future_settle_px"].to_numpy(dtype=np.float64)
        k_px = usable["strike_px"].to_numpy(dtype=np.float64)
        seconds = (usable["expiry_at"] - cutoff).dt.total_seconds().to_numpy(dtype=np.float64)
        years = np.asarray(seconds / (365.0 * 86_400), dtype=np.float64)
        gamma = black76_gamma(f_px, k_px, years, sigma_ann)
        mass_usd = float(
            np.sum(usable["open_interest"].to_numpy() * gamma * 1_000.0 * f_px**2 / 100)
        )
    return GammaDay(
        gamma_usd=mass_usd if mass_usd > 0 and math.isfinite(mass_usd) else math.nan,
        series=len(usable[CHAIN_KEY].drop_duplicates()),
        weekly_series=len(usable.loc[usable["option_root"].ne("OZN"), CHAIN_KEY].drop_duplicates()),
        strikes=int(usable["strike_px"].nunique()),
        series_strikes=len(usable[STRIKE_KEY].drop_duplicates()),
        option_rows=len(usable),
        rows_without_settle=len(snapshot) - len(usable),
        oldest_oi_calendar_days=(
            session.date() - pd.Timestamp(usable["trade_date"].min()).date()
        ).days
        if not usable.empty
        else None,
    )


def morning_gamma(options: pd.DataFrame, sigma_ann: pd.Series) -> pd.DataFrame:
    """Compute daily unsigned dollar gamma using input receipts strictly before 08:00 NY."""
    opts = options.assign(
        available_at=pd.to_datetime(options["available_at"], utc=True),
        expiry_at=pd.to_datetime(options["expiry_at"], utc=True),
        future_settle_at=pd.to_datetime(options["future_settle_at"], utc=True),
    )
    required = [*OI_KEY, "trade_date", "available_at", "open_interest"]
    if (
        opts[required].isna().any().any()
        or not opts["side"].isin(("C", "P")).all()
        or not (np.isfinite(opts["strike_px"]) & opts["strike_px"].gt(0)).all()
        or not (np.isfinite(opts["open_interest"]) & opts["open_interest"].ge(0)).all()
        or opts.duplicated([*OI_KEY, "trade_date", "available_at"]).any()
    ):
        raise ValueError("invalid ZN option keys, open interest, strikes or availability")
    updates = _settlement_updates(opts)
    known_times = pd.DatetimeIndex(updates["known_at"])
    opts = opts.sort_values("expiry_at").drop(columns=["future_settle_px", "future_settle_at"])
    expiries = (
        pd.DatetimeIndex(opts["expiry_at"])
        .tz_convert(NY)
        .tz_localize(None)
        .normalize()
        .tz_localize(UTC)
    )
    rows: list[GammaDay] = []
    sessions = pd.DatetimeIndex(sigma_ann.index)
    for session, vol in zip(sessions, sigma_ann.to_numpy(dtype=np.float64), strict=True):
        local_cutoff = datetime.combine(session.date(), time(8), tzinfo=NY)
        cutoff = pd.Timestamp(local_cutoff).tz_convert(UTC)
        lo = int(expiries.searchsorted(session + pd.Timedelta(days=1)))
        hi = int(expiries.searchsorted(session + pd.Timedelta(days=45), side="right"))
        known = int(known_times.searchsorted(cutoff, side="left"))
        rows.append(
            _morning_snapshot(opts.iloc[lo:hi], updates.iloc[:known], cutoff, session, float(vol))
        )
    return pd.DataFrame([asdict(row) for row in rows], index=sigma_ann.index)


def gamma_rank(gamma_usd: pd.Series) -> pd.Series:
    """Rank current log gamma against strictly prior valid sessions, up to 250."""
    good = gamma_usd.loc[gamma_usd.gt(0) & np.isfinite(gamma_usd)]
    logs = np.log(good.to_numpy(dtype=np.float64))
    ranks = [
        float(np.mean(logs[max(0, i - 250) : i] <= value)) if i >= 200 else math.nan
        for i, value in enumerate(logs)
    ]
    return pd.Series(ranks, index=good.index, dtype=float).reindex(gamma_usd.index)


def large_move_threshold(r60_bp: pd.Series) -> pd.Series:
    """Twice the median absolute yield-bp move of the same clock's prior 60 sessions."""
    return 2.0 * r60_bp.abs().shift().rolling(60, min_periods=40).median()


def valid_closes(prices: NDArray[np.float64]) -> NDArray[np.bool_]:
    """For each minute, require exact endpoints and at most five missing minutes in a row."""
    seen = np.isfinite(prices)
    gap = np.zeros_like(seen)
    width = MAX_MISSING_MIN + 1
    if seen.shape[1] >= width:
        gap[:, width - 1 :] = sliding_window_view(~seen, width, axis=1).all(axis=-1)
    return seen & seen[:, :1] & ~np.maximum.accumulate(gap, axis=1)


def decisions(
    tape: Tape,
    ranks: pd.Series,
    fomc: Collection[date],
    auctions: Collection[date],
) -> pd.DataFrame:
    """Build the fixed clock signals and flags, with fill/exit validity kept separate."""
    sessions = pd.DatetimeIndex(tape.front_id.index)
    ranks = ranks.reindex(sessions)
    regime = np.select(
        [ranks.ge(0.7), ranks.le(0.3), ranks.notna()], ["high", "low", "middle"], default="unranked"
    )
    previous_front = tape.front_id.shift()
    roll = (previous_front.notna() & tape.front_id.ne(previous_front)).to_numpy()
    early = ~np.isfinite(tape.close_px[:, MARK_1500 : 17 * 60 + 16]).any(axis=1)
    is_fomc = np.array([day in fomc for day in sessions.date], dtype=bool)
    is_auction = np.array([day in auctions for day in sessions.date], dtype=bool)
    frames = []
    for clock in CLOCKS:
        px = tape.close_px[:, clock - 60 : clock + HOLD_MIN + 2]
        valid = valid_closes(px)
        r60 = pd.Series(
            np.log(px[:, 60] / px[:, 0]) * YIELD_BP_PER_LOG_POINT, index=sessions
        ).where(valid[:, 60])
        threshold = large_move_threshold(r60)
        auction_block = is_auction & (clock >= 13 * 60)
        frames.append(
            pd.DataFrame(
                {
                    "session": sessions,
                    "slot": np.arange(len(sessions)),
                    "clock_minute": clock,
                    "regime": regime,
                    "r60_bp": r60.to_numpy(),
                    "threshold_bp": threshold.to_numpy(),
                    "large": (r60.ne(0) & r60.abs().ge(threshold)).to_numpy(),
                    "is_fomc": is_fomc,
                    "auction_block": auction_block,
                    "early_close": early,
                    "roll": roll,
                    "entry_valid": valid[:, 61],
                    "outcome_valid": valid[:, -1],
                }
            )
        )
    return pd.concat(frames).sort_values(["slot", "clock_minute"], ignore_index=True)


def _position_rows(candidates: pd.DataFrame) -> list[int]:
    busy_until: dict[int, int] = {}
    entered: list[int] = []
    for slot, clock, row in candidates[["slot", "clock_minute", "row_no"]].to_numpy(dtype=np.int64):
        if clock >= busy_until.get(int(slot), 0):
            busy_until[int(slot)] = int(clock) + 1 + HOLD_MIN
            entered.append(int(row))
    return entered


def execute(tape: Tape, signals: pd.DataFrame, rule: Rule, round_trip_bp: float) -> RuleTrades:
    """Simulate non-overlapping c+1 to c+61 fills; return P&L and paths in yield bp."""
    allowed = ~(
        signals["is_fomc"] | signals["auction_block"] | signals["early_close"] | signals["roll"]
    )
    if rule is Rule.HIGH_FADE:
        allowed &= signals["regime"].eq("high")
    elif rule is Rule.LOW_FOLLOW:
        allowed &= signals["regime"].eq("low")
    eligible = signals.loc[
        allowed & signals["large"] & signals["entry_valid"], ["slot", "clock_minute"]
    ]
    entered = _position_rows(eligible.assign(row_no=eligible.index))
    trades = signals.loc[
        entered, ["session", "slot", "clock_minute", "regime", "r60_bp", "outcome_valid"]
    ]
    trades = trades.loc[trades["outcome_valid"]].drop(columns="outcome_valid")
    start = trades["clock_minute"].to_numpy(dtype=np.int64) + 1
    offsets = np.arange(PATH_MIN + 1, dtype=np.int64)
    price_paths = tape.close_px[
        trades["slot"].to_numpy(dtype=np.int64)[:, None], start[:, None] + offsets
    ]
    move_sign = np.sign(trades["r60_bp"].to_numpy()).astype(np.int64)
    direction = move_sign if rule is Rule.LOW_FOLLOW else -move_sign
    paths = direction[:, None] * YIELD_BP_PER_LOG_POINT * np.log(price_paths / price_paths[:, :1])
    paths = np.where(valid_closes(price_paths), paths, np.nan)
    gross = paths[:, HOLD_MIN]
    if not np.isfinite(gross).all():
        raise ValueError("eligible trade is missing the registered entry-to-exit path")
    return RuleTrades(
        ledger=trades.assign(
            r60_sign=move_sign, gross_bp=gross, net_bp=gross - round_trip_bp, rule=rule.value
        ),
        path_bp=paths,
    )


def _hac_norm(values: NDArray[np.float64], lag: int) -> float:
    scores = values - values.mean()
    covariance = float(S_hac_simple(scores[:, None], nlags=min(lag, len(scores) - 1))[0, 0])
    return math.sqrt(max(covariance, 0.0))


def _daily(
    values: NDArray[np.float64], slots: NDArray[np.int64], window: range
) -> NDArray[np.float64]:
    return np.bincount(slots - window.start, weights=values, minlength=len(window))


def _largest_share(daily: NDArray[np.float64]) -> float | None:
    total = float(daily.sum())
    return float((daily / total).max()) if total else None


def _divide(num: float | None, den: float | None) -> float | None:
    return num / den if num is not None and den else None


def _trade_summary(ledger: pd.DataFrame, window: range) -> tuple[Summary, float | None]:
    n = len(ledger)
    gross = float(ledger["gross_bp"].mean()) if n else None
    net = ledger["net_bp"].to_numpy(dtype=np.float64)
    mean_net = float(net.mean()) if n else None
    daily = _daily(net, ledger["slot"].to_numpy(dtype=np.int64), window)
    sd_bp = float(net.std(ddof=1)) if n > 1 else None
    se_trade_bp = _hac_norm(net, 0) / n if n > 1 else None
    se_daily_bp = _hac_norm(daily, DAILY_LAG) / n if n > 1 else None
    eff = min(float(n), (sd_bp / se_daily_bp) ** 2) if sd_bp and se_daily_bp else None
    return Summary(
        n=n,
        n_eff=eff,
        gross_bp_per_trade=gross,
        net_bp_per_trade=mean_net,
        nw_t_trade_lag0=_divide(mean_net, se_trade_bp),
        nw_t_daily_lag5=_divide(mean_net, se_daily_bp),
        largest_day_share=_largest_share(daily),
    ), sd_bp


def _path_point(
    at: int, values: NDArray[np.float64], slots: NDArray[np.int64], window: range
) -> PathPoint:
    include = np.isfinite(values)
    n = int(include.sum())
    mean = float(values[include].mean()) if n else None
    daily = _daily(values[include], slots[include], window)
    half_band = 1.96 * _hac_norm(daily, DAILY_LAG) / n if n > 1 else None
    return {
        "minute": at,
        "n": n,
        "mean_bp": mean,
        "lo_bp": mean - half_band if mean is not None and half_band is not None else None,
        "hi_bp": mean + half_band if mean is not None and half_band is not None else None,
    }


def _window_trades(trades: RuleTrades, window: range) -> RuleTrades:
    include = trades.ledger["slot"].between(window.start, window.stop, inclusive="left")
    return RuleTrades(ledger=trades.ledger.loc[include], path_bp=trades.path_bp[include.to_numpy()])


def summarize_rule(trades: RuleTrades, windows: dict[str, range]) -> TradeResult:
    """Summarize net trades and gross paths on the fixed development session grids."""
    dev = windows["development"]
    full, sd_bp = _trade_summary(trades.ledger, dev)
    eff_val = full.n_eff * VALIDATION_SCALE if full.n_eff is not None else None
    slots = trades.ledger["slot"].to_numpy(dtype=np.int64)
    return TradeResult(
        windows={
            name: full
            if name == "development"
            else _trade_summary(_window_trades(trades, window).ledger, window)[0]
            for name, window in windows.items()
        },
        impulse_path=[
            _path_point(i, trades.path_bp[:, i], slots, dev) for i in range(PATH_MIN + 1)
        ],
        expected_validation_n=full.n * VALIDATION_SCALE,
        expected_validation_n_eff=eff_val,
        validation_mde_bp=2.0 * sd_bp / math.sqrt(eff_val)
        if sd_bp is not None and eff_val
        else None,
    )


def _contrast(
    high_bp: NDArray[np.float64],
    low_bp: NDArray[np.float64],
    high_slots: NDArray[np.int64],
    low_slots: NDArray[np.int64],
    window: range,
) -> Contrast:
    hi, lo = high_bp[np.isfinite(high_bp)], low_bp[np.isfinite(low_bp)]
    n_high, n_low = len(hi), len(lo)
    n = n_high + n_low
    estimate_bp = se_trade_bp = se_daily_bp = eff = largest_share = None
    if n_high and n_low:
        hi_mean, lo_mean = float(hi.mean()), float(lo.mean())
        estimate_bp = hi_mean - lo_mean
        hi_slots = high_slots[np.isfinite(high_bp)]
        lo_slots = low_slots[np.isfinite(low_bp)]
        daily = _daily(hi / n_high, hi_slots, window) - _daily(lo / n_low, lo_slots, window)
        largest_share = _largest_share(daily)
        if n_high > 1 and n_low > 1:
            hi_resid, lo_resid = (hi - hi_mean) / n_high, (lo - lo_mean) / n_low
            influence = _daily(hi_resid, hi_slots, window) - _daily(lo_resid, lo_slots, window)
            se_trade_bp = math.sqrt(float(hi_resid @ hi_resid + lo_resid @ lo_resid))
            se_daily_bp = _hac_norm(influence, DAILY_LAG)
            eff = min(float(n), n * (se_trade_bp / se_daily_bp) ** 2) if se_daily_bp else None
    return Contrast(
        summary=Summary(
            n=n,
            n_eff=eff,
            gross_bp_per_trade=estimate_bp,
            net_bp_per_trade=estimate_bp,
            nw_t_trade_lag0=_divide(estimate_bp, se_trade_bp),
            nw_t_daily_lag5=_divide(estimate_bp, se_daily_bp),
            largest_day_share=largest_share,
        ),
        n_high=n_high,
        n_low=n_low,
        se_trade_bp=se_trade_bp,
        se_daily_bp=se_daily_bp,
    )


def _bootstrap_contrast(
    high_bp: NDArray[np.float64],
    low_bp: NDArray[np.float64],
    high_slots: NDArray[np.int64],
    low_slots: NDArray[np.int64],
    window: range,
) -> Bootstrap:
    if not len(high_bp) or not len(low_bp):
        return Bootstrap(lo_bp=None, hi_bp=None, valid_draws=0)
    rng = np.random.default_rng(BOOTSTRAP_SEED)
    size = len(window)
    sample = rng.integers(0, size, size=(BOOTSTRAP_DRAWS, size))
    hi_day = _daily(high_bp, high_slots, window)
    lo_day = _daily(low_bp, low_slots, window)
    hi_n = np.bincount(high_slots - window.start, minlength=size)[sample].sum(axis=1)
    lo_n = np.bincount(low_slots - window.start, minlength=size)[sample].sum(axis=1)
    valid = (hi_n > 0) & (lo_n > 0)
    hi_sum = hi_day[sample].sum(axis=1)
    lo_sum = lo_day[sample].sum(axis=1)
    draws = hi_sum[valid] / hi_n[valid] - lo_sum[valid] / lo_n[valid]
    if not draws.size:
        return Bootstrap(lo_bp=None, hi_bp=None, valid_draws=0)
    lo, hi = np.quantile(draws, [0.025, 0.975])
    return Bootstrap(lo_bp=float(lo), hi_bp=float(hi), valid_draws=len(draws))


def _mechanism_point(
    at: int,
    point: Contrast,
) -> MechanismPoint:
    mean = point.summary.gross_bp_per_trade
    half_band = 1.96 * point.se_daily_bp if point.se_daily_bp is not None else None
    return {
        "minute": at,
        "n": point.summary.n,
        "n_high": point.n_high,
        "n_low": point.n_low,
        "mean_bp": mean,
        "lo_bp": mean - half_band if mean is not None and half_band is not None else None,
        "hi_bp": mean + half_band if mean is not None and half_band is not None else None,
    }


def summarize_mechanism(
    high_fade: RuleTrades, low_follow: RuleTrades, windows: dict[str, range]
) -> MechanismResult:
    """Compare high and low gamma fades using the matched declared trade schedules."""
    hi_slots = high_fade.ledger["slot"].to_numpy(dtype=np.int64)
    lo_slots = low_follow.ledger["slot"].to_numpy(dtype=np.int64)
    hi = high_fade.path_bp
    lo = -low_follow.path_bp
    dev = windows["development"]
    hold = _contrast(hi[:, HOLD_MIN], lo[:, HOLD_MIN], hi_slots, lo_slots, dev)
    summaries: dict[str, MechanismWindow] = {}
    for name, window in windows.items():
        hi_in = (hi_slots >= window.start) & (hi_slots < window.stop)
        lo_in = (lo_slots >= window.start) & (lo_slots < window.stop)
        h, low = hi[hi_in, HOLD_MIN], lo[lo_in, HOLD_MIN]
        hs, ls = hi_slots[hi_in], lo_slots[lo_in]
        point = hold if name == "development" else _contrast(h, low, hs, ls, window)
        summaries[name] = MechanismWindow(
            summary=point.summary,
            n_high=point.n_high,
            n_low=point.n_low,
            bootstrap=_bootstrap_contrast(h, low, hs, ls, window),
        )
    eff = hold.summary.n_eff
    se_trade, se_daily = hold.se_trade_bp, hold.se_daily_bp
    return MechanismResult(
        windows=summaries,
        impulse_path=[
            _mechanism_point(i, _contrast(hi[:, i], lo[:, i], hi_slots, lo_slots, dev))
            for i in range(PATH_MIN + 1)
        ],
        expected_validation_n=hold.summary.n * VALIDATION_SCALE,
        expected_validation_n_eff=eff * VALIDATION_SCALE if eff is not None else None,
        validation_mde_bp=2.0 * max(se_trade, se_daily) / math.sqrt(VALIDATION_SCALE)
        if se_trade is not None and se_daily is not None
        else None,
    )


def _windows(index: pd.Index) -> dict[str, range]:
    sessions = pd.DatetimeIndex(index)
    return {
        name: range(
            int(sessions.searchsorted(pd.Timestamp(start, tz=UTC))),
            int(sessions.searchsorted(pd.Timestamp(stop, tz=UTC))),
        )
        for name, (start, stop) in WINDOWS.items()
    }


def _stats(values: pd.Series) -> dict[str, float | None]:
    values = values.dropna()
    return {
        "min": float(values.min()) if len(values) else None,
        "median": float(values.median()) if len(values) else None,
        "max": float(values.max()) if len(values) else None,
    }


def _coverage(gamma: pd.DataFrame, ranks: pd.Series, signals: pd.DataFrame) -> dict[str, object]:
    has_gamma = gamma["gamma_usd"].notna()
    measured = gamma.loc[has_gamma]
    days = signals.loc[signals["clock_minute"].eq(CLOCKS[0])]
    per_session = gamma.drop(columns=["gamma_usd", "oldest_oi_calendar_days"]).assign(
        session=pd.DatetimeIndex(gamma.index).strftime("%Y-%m-%d"),
        has_gamma=has_gamma,
        has_rank=ranks.notna(),
    )
    return {
        "sessions": len(gamma),
        "first_session": pd.Timestamp(gamma.index[0]).date().isoformat(),
        "last_session": pd.Timestamp(gamma.index[-1]).date().isoformat(),
        "sessions_with_gamma": int(has_gamma.sum()),
        "sessions_with_rank": int(ranks.notna().sum()),
        "sessions_with_positive_gamma_and_no_weekly_series": int(
            measured["weekly_series"].eq(0).sum()
        ),
        "sessions_with_chain_and_no_weekly_series": int(
            (gamma["series"].gt(0) & gamma["weekly_series"].eq(0)).sum()
        ),
        "sessions_with_no_usable_chain": int(gamma["series"].eq(0).sum()),
        "series_per_gamma_session": _stats(measured["series"]),
        "strike_levels_per_gamma_session": _stats(measured["strikes"]),
        "chain_strikes_per_gamma_session": _stats(measured["series_strikes"]),
        "weekly_series_per_gamma_session": _stats(measured["weekly_series"]),
        "oldest_oi_age_calendar_days_per_gamma_session": _stats(
            measured["oldest_oi_calendar_days"]
        ),
        "sessions_with_gamma_and_oi_older_than_week": int(
            measured["oldest_oi_calendar_days"].gt(7).sum()
        ),
        "sessions_with_missing_underlying_settlement_rows": int(
            gamma["rows_without_settle"].gt(0).sum()
        ),
        "scheduled_fomc_sessions": int(days["is_fomc"].sum()),
        "coupon_auction_clock_exclusions": int(signals["auction_block"].sum()),
        "early_close_or_truncated_sessions": int(days["early_close"].sum()),
        "front_change_sessions": int(days["roll"].sum()),
        "decision_clocks_with_r60": int(signals["r60_bp"].notna().sum()),
        "decision_clocks_with_threshold": int(signals["threshold_bp"].notna().sum()),
        "large_moves_before_trade_exclusions": int(signals["large"].sum()),
        "by_session": per_session.to_dict(orient="records"),
    }


def _gates(
    h1: TradeResult, benchmark: TradeResult, s2: MechanismResult, round_trip_bp: float
) -> tuple[dict[str, bool], bool]:
    high = h1.windows["development"]
    benchmark_mean = benchmark.windows["development"].net_bp_per_trade
    same_sign = sum(
        window.net_bp_per_trade is not None and window.net_bp_per_trade > 0
        for name, window in h1.windows.items()
        if name != "development"
    )
    s2_bp = s2.windows["development"].summary.gross_bp_per_trade
    mde = h1.validation_mde_bp
    net = high.net_bp_per_trade
    gates = {
        "h1_net_daily_nw_t_ge_2": high.nw_t_daily_lag5 is not None and high.nw_t_daily_lag5 >= 2.0,
        "h1_positive_net_in_at_least_two_subperiods": same_sign >= 2,
        "h1_gross_ge_three_desk_round_trips": high.gross_bp_per_trade is not None
        and high.gross_bp_per_trade >= 3.0 * round_trip_bp,
        "h1_validation_mde_le_dev_net": mde is not None and net is not None and mde <= net,
        "s2_gross_difference_positive": s2_bp is not None and s2_bp > 0,
    }
    return gates, net is not None and benchmark_mean is not None and net > benchmark_mean


def _number(value: float | None, decimals: int = 3) -> str:
    return "—" if value is None else f"{value:.{decimals}f}"


def _stats_text(summary: Summary) -> str:
    share = "—" if summary.largest_day_share is None else f"{summary.largest_day_share:.1%}"
    return (
        f"{summary.n} | {_number(summary.n_eff, 1)} | "
        f"{_number(summary.gross_bp_per_trade)} | {_number(summary.net_bp_per_trade)} | "
        f"{_number(summary.nw_t_trade_lag0, 2)} | {_number(summary.nw_t_daily_lag5, 2)} | {share}"
    )


def _report(
    result: ScreenResult,
    manifest_hash: str,
) -> str:
    verdict = "Pass to L1" if result.pass_to_l1 else "Stop at L0"
    main = result.rules[Rule.HIGH_FADE].windows["development"]
    basic_url = f"https://github.com/ReinCheng/ust-alpha/blob/{CARD_REV}"
    lines = [
        "# GAM-1 ZN option gamma regime",
        "",
        f"**{verdict}.** The high-gamma fade earned {_number(main.net_bp_per_trade)} yield bp net "
        f"per trade over {main.n} development trades. Its daily Newey-West t was "
        f"{_number(main.nw_t_daily_lag5, 2)}.",
        "",
        "## Returns and inference",
        "",
        "| Window | Rule | N | N_eff | Gross yield bp | Net yield bp | Trade NW t (0) | "
        "Daily NW t (5) | Largest day share |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for window in WINDOWS:
        lines += [
            f"| {window} | {rule} | {_stats_text(outcome.windows[window])} |"
            for rule, outcome in result.rules.items()
        ]
        lines.append(f"| {window} | S2 | {_stats_text(result.s2.windows[window].summary)} |")
    lines += [
        "",
        "S2 is the difference between high- and low-gamma fade means, in yield bp. Its N counts "
        "both groups. Each fade pays the same round trip, which cancels in the contrast.",
        "",
        "| Window | High N | Low N | S2 gross difference | Session bootstrap 95% interval | "
        "Valid draws |",
        "| --- | ---: | ---: | ---: | ---: | ---: |",
    ]
    for window, outcome in result.s2.windows.items():
        interval = f"[{_number(outcome.bootstrap.lo_bp)}, {_number(outcome.bootstrap.hi_bp)}]"
        lines.append(
            f"| {window} | {outcome.n_high} | {outcome.n_low} | "
            f"{_number(outcome.summary.gross_bp_per_trade)} | {interval} | "
            f"{outcome.bootstrap.valid_draws} |"
        )
    lines += [
        "",
        "## Impulse path",
        "",
        "Gross cumulative yield bp in the trade direction from the entry close. The vertical line "
        "marks the registered exit at +60 minutes. Bands are pointwise 95% intervals. S2 plots "
        "the high-minus-low fade path. Each minute's observation count is in the results.",
        "",
        "![GAM-1 development impulse paths and 95% intervals](impulse.png)",
        "",
        "## Validation power projection and L0 gates",
        "",
        "| Rule | Expected validation N | Expected validation N_eff | MDE, yield bp |",
        "| --- | ---: | ---: | ---: |",
    ]
    power_rows: list[tuple[str, TradeResult | MechanismResult]] = [
        *result.rules.items(),
        ("S2", result.s2),
    ]
    lines += [
        f"| {rule} | {power.expected_validation_n:.1f} | "
        f"{_number(power.expected_validation_n_eff, 1)} | {_number(power.validation_mde_bp)} |"
        for rule, power in power_rows
    ]
    labels = (
        "H1 net daily NW t ≥ 2.0",
        "H1 positive net mean in at least two of three sub-periods",
        "H1 gross mean at least three desk round trips",
        "H1 validation MDE at most the development net mean",
        "S2 high-minus-low gross fade mean > 0",
    )
    lines += [
        "",
        "| Registered gate | Result |",
        "| --- | --- |",
        *(
            f"| {label} | {'Pass' if passed else 'Fail'} |"
            for label, passed in zip(labels, result.gates.values(), strict=True)
        ),
        "| H1 mean net above the unconditional fade | "
        f"{'Pass' if result.h1_beats_benchmark else 'Fail'} |",
        "",
        "## Gamma coverage",
        "",
        f"The extract has {result.coverage['sessions']} sessions from "
        f"{result.coverage['first_session']} through {result.coverage['last_session']}. "
        f"{result.coverage['sessions_with_gamma']} have positive gamma mass and "
        f"{result.coverage['sessions_with_rank']} have enough rank history. "
        f"{result.coverage['sessions_with_positive_gamma_and_no_weekly_series']} gamma sessions "
        f"have no weekly series, and {result.coverage['sessions_with_no_usable_chain']} sessions "
        "have no usable chain.",
        "",
        "| Per session with gamma mass | Min | Median | Max |",
        "| --- | ---: | ---: | ---: |",
    ]
    for key, label in (
        ("series_per_gamma_session", "Series"),
        ("strike_levels_per_gamma_session", "Distinct strike levels"),
        ("chain_strikes_per_gamma_session", "Distinct series-strike pairs"),
        ("weekly_series_per_gamma_session", "Weekly series"),
        ("oldest_oi_age_calendar_days_per_gamma_session", "Age of oldest OI in calendar days"),
    ):
        stats = result.coverage[key]
        if isinstance(stats, dict):
            lines.append(
                f"| {label} | {_number(stats['min'], 0)} | {_number(stats['median'], 1)} | "
                f"{_number(stats['max'], 0)} |"
            )
    lines += [
        "",
        f"Gamma snapshots on {result.coverage['sessions_with_gamma_and_oi_older_than_week']} "
        "sessions include an OI observation more than seven calendar days old. "
        f"{result.coverage['sessions_with_missing_underlying_settlement_rows']} sessions have "
        "at least one selected strike-side with no known underlying settlement.",
        "",
        "The tape and calendars flag "
        f"{result.coverage['scheduled_fomc_sessions']} scheduled FOMC sessions, "
        f"{result.coverage['coupon_auction_clock_exclusions']} coupon-auction clocks, "
        f"{result.coverage['early_close_or_truncated_sessions']} early-close or truncated sessions "
        f"and {result.coverage['front_change_sessions']} front changes. These counts can overlap.",
        "",
        "## Judgment calls and doubts",
        "",
        "| Item | Implementation and uncertainty |",
        "| --- | --- |",
        "| Card precedence | The fixed 14:00 decision exits at 15:01 NY. The overview says holds "
        "end by 15:00. The fixed c+61 fill takes precedence. The card also sets the first reported "
        "split to 2011-12, projects validation to 2019-22 and uses a minute impulse path. The full "
        "development statistic includes 2010. |",
        "| Point-in-time OI | Each series, expiry, underlying, strike and side uses its latest "
        "reference-date OI whose first receipt precedes 08:00 NY. A missing update can carry an "
        "older strike forward. The archive alone cannot distinguish stale OI from unchanged OI. |",
        "| Underlying marks | Use the most recent reference-date settlement for each dated "
        "underlying, with settlement publication and the source row's OI receipt both strictly "
        "before 08:00. Skip strike-sides without a known settlement. |",
        "| Gamma | Apply the inclusive 1 to 45 NY calendar-date filter and ACT/365 time to "
        "the exact expiry timestamp. Use zero discounting because the card supplies no rate. "
        "Calls and puts both add and every eligible strike enters the sum. The mass is unsigned "
        "and does not identify dealer positioning. |",
        "| Realized volatility | Annualize the sample standard deviation of prior exact "
        "15:00 close returns in 20 trailing sessions by the square root of 252. Omit "
        "unavailable marks and returns "
        "across front changes. After a 20-session warm-up the sample can contain fewer than "
        "20 returns and needs at least two. |",
        "| Rank and large moves | Use the share of past log gamma observations at or below the "
        "current value. The move median uses the last 60 sessions at that clock, including "
        "otherwise excluded events where the same-contract r60 is observable. A zero r60 gives "
        "no direction. |",
        "| Session exclusions | Exclude every scheduled-statement day, and the afternoon "
        "clocks on all note and bond auction dates in the supplied calendar. Infer short or "
        "truncated sessions from the absence of a daytime close between 15:00 and 17:15 NY. "
        "This tape proxy can conflate early closure and missing data. The first session has no "
        "previous front id in the extract. |",
        "| Gaps and fills | Require the exact signal, entry and exit closes. Six or more "
        "consecutive absent minute bars invalidate the relevant span. A filled entry reserves "
        "the position through c+61 even if its subsequent outcome is discarded for a gap. "
        "The minute closes assume executable prices plus desk-v1 at USD 3k DV01 per order. |",
        "| Benchmark and S2 | The unconditional fade includes middle and unranked sessions. "
        "High and low regimes are fixed by session, so H1 and the sign-reversed gross S1 path "
        "give S2's two fades on the corresponding benchmark schedules. The benchmark comparison "
        "uses mean net per trade and is shown alongside the card's five enumerated gates. |",
        "| Inference and concentration | H1 uses daily NW lag 5 for the t gate. Daily t uses "
        "session P&L sums including zero-trade sessions. N_eff matches the daily-HAC mean "
        "variance to trade variance, capped at N. Largest day share is the biggest signed "
        "contribution in the total's direction divided by that total. Offsetting days can "
        "make the share exceed 100%. S2 uses session sums of the two groups' centered "
        "contributions for HAC and gross payoff contributions for the largest share. |",
        "| Bands | The impulse path uses the available same-session marks at each minute with "
        "no interpolation or crossing a long gap. Its pointwise bands use daily NW lag 5. "
        "S2's endpoint also has a 2,000-draw percentile session bootstrap that preserves "
        "within-session trades and does not preserve serial dependence. |",
        "| Validation MDE | Project development N and N_eff to four years at the observed "
        "rate across the full extract, including warm-up. Use observed development volatility "
        "and compare the H1 MDE to the net mean. For S2 use the contrast's larger trade or "
        "daily standard error scaled to four years. These projections depend on stable trade "
        "rates and dispersion. |",
        "",
        "## Reproduction",
        "",
        f"Run `{RUN_ID}` used the ZN development-only extract. Manifest SHA-256 `{manifest_hash}`. "
        f"Script SHA-256 `{result.code}`.",
        "",
        "```sh",
        "uv run --locked python research/signals/L0/codex/gam1/gam1.py",
        "```",
        "",
        "Set `USTALPHA_DATA_DIR` to the frozen GAM-1 extract for that command. The results file "
        "contains every impulse minute and per-session chain counts. "
        "[Results](results.json) · [Net trade ledger](trades.csv) · "
        "[Trial log](../../trials.jsonl)",
        "",
        f"[GAM-1 card]({basic_url}/research/signals/L0/batch_2026-12-07_gam.md) · "
        f"[Batch conventions]({basic_url}/research/signals/L0/batch_2026-12-06.md) · "
        f"[Extract builder]({basic_url}/scripts/study_extract_gam1.py) · "
        f"[Option OI builder]({basic_url}/scripts/build_option_oi.py)",
        "",
        "[FOMC calendar source](https://www.frbsf.org/research-and-insights/data-and-indicators/"
        "us-monetary-policy-event-study-database/) · "
        "[Coupon auction calendar source](https://fiscaldata.treasury.gov/datasets/"
        "treasury-securities-auctions-data/)",
        "",
    ]
    return "\n".join(lines)


def _plot(result: ScreenResult, output: Path) -> None:
    matplotlib.use("Agg")
    fig, grid = plt.subplots(2, 2, figsize=(10, 6.6), sharex=True, layout="constrained")
    panels: tuple[tuple[str, Sequence[PathPoint | MechanismPoint], str], ...] = (
        ("H1 · High gamma fade", result.rules[Rule.HIGH_FADE].impulse_path, "#245d74"),
        ("S1 · Low gamma follow", result.rules[Rule.LOW_FOLLOW].impulse_path, "#a7563d"),
        ("S2 · High minus low fade", result.s2.impulse_path, "#4c566a"),
        ("Benchmark · Unconditional fade", result.rules[Rule.BENCHMARK].impulse_path, "#367667"),
    )
    for ax, (title, path, color) in zip(grid.flat, panels, strict=True):
        minutes = [p["minute"] for p in path]
        mean = np.array([p["mean_bp"] for p in path], dtype=np.float64)
        lo = np.array([p["lo_bp"] for p in path], dtype=np.float64)
        hi = np.array([p["hi_bp"] for p in path], dtype=np.float64)
        ax.axhline(0, color="#aaaeb4", linewidth=0.8)
        ax.axvline(HOLD_MIN, color="#6c7177", linewidth=0.8, linestyle="--")
        ax.fill_between(minutes, lo, hi, color=color, alpha=0.18, linewidth=0)
        ax.plot(minutes, mean, color=color, linewidth=1.7)
        ax.set(title=title, xlim=(0, PATH_MIN), xticks=(0, 30, 60, 90, 120))
        ax.spines[["top", "right"]].set_visible(False)
    fig.supxlabel("Minutes from entry")
    fig.supylabel("Gross cumulative yield bp")
    fig.savefig(output, dpi=150)
    plt.close(fig)


def _trial_rows(result: ScreenResult) -> list[Trial]:
    rows: list[Trial] = []
    all_rules: list[tuple[str, TradeResult | MechanismResult]] = [
        *result.rules.items(),
        ("S2", result.s2),
    ]
    for rule, outcome in all_rules:
        for window in WINDOWS:
            details: dict[str, object] = {"window": window, **asdict(outcome.windows[window])}
            if isinstance(outcome, MechanismResult):
                metric = "gross_fade_difference_bp"
                summary = outcome.windows[window].summary
                value = summary.gross_bp_per_trade
                unit = "bp"
            else:
                metric = "nw_t"
                summary = outcome.windows[window]
                value = summary.nw_t_daily_lag5
                unit = "t"
            if window == "development":
                details.update(
                    impulse_path=outcome.impulse_path,
                    expected_validation_n=outcome.expected_validation_n,
                    expected_validation_n_eff=outcome.expected_validation_n_eff,
                    validation_mde_bp=outcome.validation_mde_bp,
                )
                if rule == Rule.HIGH_FADE:
                    details.update(
                        coverage=result.coverage,
                        gates=result.gates,
                        pass_to_l1=result.pass_to_l1,
                        h1_beats_benchmark=result.h1_beats_benchmark,
                    )
            rows.append(
                {
                    "candidate_id": f"GAM-1/{rule}/l0gam",
                    "run_id": RUN_ID,
                    "sample": "development",
                    "metric": metric,
                    "value": value,
                    "unit": unit,
                    "n_obs": summary.n,
                    "cost_id": COST_ID,
                    "code": result.code,
                    "status": "ok" if value is not None else "failed",
                    "note": json.dumps(details, allow_nan=False, separators=(",", ":")),
                }
            )
    return rows


def _append_trials(path: Path, trials: list[Trial]) -> None:
    payload = "".join(json.dumps(row, allow_nan=False) + "\n" for row in trials)
    with path.open("a+", encoding="utf-8") as stream:
        fcntl.flock(stream, fcntl.LOCK_EX)
        stream.seek(0)
        original = stream.read()
        already_logged = [json.loads(line) for line in original.splitlines() if RUN_ID in line]
        if already_logged and already_logged != trials:
            raise ValueError(f"trial ledger already contains different records for {RUN_ID}")
        if not already_logged:
            leader = "\n" if original and not original.endswith("\n") else ""
            stream.write(leader + payload)


def _write_outputs(
    folder: Path,
    result: ScreenResult,
    trades: dict[Rule, RuleTrades],
    manifest_hash: str,
) -> None:
    with TemporaryDirectory(dir=folder, prefix=".gam1-") as staging:
        out = Path(staging)
        ledger = pd.concat([trades[rule].ledger for rule in Rule]).sort_values(
            ["session", "clock_minute", "rule"]
        )
        ledger = ledger.assign(
            session=pd.DatetimeIndex(ledger["session"]).strftime("%Y-%m-%d"),
            clock=[f"{c // 60:02d}:{c % 60:02d}" for c in ledger["clock_minute"]],
        )
        ledger[TRADES_COLUMNS].to_csv(out / "trades.csv", index=False, float_format="%.8f")
        (out / "results.json").write_text(
            json.dumps(asdict(result), indent=2, allow_nan=False) + "\n"
        )
        (out / "REPORT.md").write_text(_report(result, manifest_hash))
        _plot(result, out / "impulse.png")
        for file in out.iterdir():
            file.replace(folder / file.name)


def main(args: Sequence[str]) -> None:
    """Run the registered screen and optionally append its development trials."""
    if list(args) not in ([], ["--log-trials"]):
        raise SystemExit("usage: gam1.py [--log-trials]")
    data = Path(os.environ["USTALPHA_DATA_DIR"])
    bars, rolls, options = read_extract(data)
    tape = build_tape(bars, rolls)
    gamma = morning_gamma(options, prior_volatility(tape))
    ranks = gamma_rank(gamma["gamma_usd"])
    calendars = REPO / "configs/calendars"
    fomc = event_days(calendars / "fomc_events.csv", scheduled_fomc=True)
    auctions = event_days(calendars / "treasury_auctions_notes_bonds.csv", scheduled_fomc=False)
    signals = decisions(tape, ranks, fomc, auctions)
    cost = desk_cost.parse((data / "desk_cost.toml").read_text())["ZN"]
    round_trip_bp = cost.round_trip_bp(desk_cost.DECISION_K)
    if not math.isfinite(round_trip_bp) or not round_trip_bp > 0:
        raise ValueError("GAM-1 requires a valid fixed-size ZN desk cost")
    trades = {rule: execute(tape, signals, rule, round_trip_bp) for rule in Rule}
    windows = _windows(tape.front_id.index)
    rules = {rule: summarize_rule(ledger, windows) for rule, ledger in trades.items()}
    s2 = summarize_mechanism(trades[Rule.HIGH_FADE], trades[Rule.LOW_FOLLOW], windows)
    gates, beats_benchmark = _gates(rules[Rule.HIGH_FADE], rules[Rule.BENCHMARK], s2, round_trip_bp)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result = ScreenResult(
        run_id=RUN_ID,
        code=code,
        sample="development",
        cost_id=COST_ID,
        rules=rules,
        s2=s2,
        coverage=_coverage(gamma, ranks, signals),
        gates=gates,
        h1_beats_benchmark=beats_benchmark,
        pass_to_l1=all(gates.values()) and beats_benchmark,
    )
    folder = Path(__file__).resolve().parent
    manifest_hash = hashlib.sha256((data / "MANIFEST.json").read_bytes()).hexdigest()
    _write_outputs(folder, result, trades, manifest_hash)
    if args:
        _append_trials(REPO / "research/signals/L0/trials.jsonl", _trial_rows(result))


if __name__ == "__main__":
    main(sys.argv[1:])
