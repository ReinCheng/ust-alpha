"""ICS-1 development screen on the frozen l0b11 extract. No tape leaves this process."""

import hashlib
import json
import math
import os
from collections.abc import Sequence
from dataclasses import asdict, dataclass
from datetime import date, time, timedelta
from pathlib import Path
from typing import Final, TypedDict

import numpy as np
import numpy.typing as npt
import pandas as pd
from pandas.tseries.holiday import (
    GoodFriday,
    Holiday,
    USLaborDay,
    USMartinLutherKingJr,
    USMemorialDay,
    USPresidentsDay,
    USThanksgivingDay,
    nearest_workday,
)
from scipy.stats import norm

from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal
from ustalpha.risk.pca import rolling_pca
from ustalpha.ta import bars as ta_bars
from ustalpha.ta import stats as ta_stats
from ustalpha.ta.engine import DURATION

type Floats = npt.NDArray[np.float64]
type Ints = npt.NDArray[np.int64]
type Mask = npt.NDArray[np.bool_]

START: Final = date(2010, 6, 7)
STOP: Final = date(2019, 1, 1)
TN_START: Final = date(2016, 1, 11)
RUN_ID: Final = "codex-r0-20261207"
MINUTE: Final = pd.Timedelta(minutes=1)
FIRST: Final = 7 * 60
LAST: Final = 17 * 60
OPEN: Final = 9 * 60
LAST_DECISION: Final = 14 * 60 + 55
FLAT: Final = 15 * 60
LOOKBACK: Final = 60
SD_SESSIONS: Final = 20
SD_MIN: Final = 10
MAX_AGE: Final = 5
MIN_PACKS: Final = 2
GRID: Final = 4096
LAGS: Final = (10, 20)
DOLLARS_PER_BP: Final = desk_cost.DECISION_K * 1000
VALIDATION_SESSIONS: Final = 4 * 252
PCA_ROOTS: Final = ("ZF", "ZN", "ZB", "UB")
CLOCKS: Final = np.arange(FIRST, LAST + 1, dtype=np.int64)
DECISION_CLOCKS: Final = np.arange(OPEN, LAST_DECISION + 1, dtype=np.int64)
YEARS: Final = tuple(range(2010, 2019))
OHLC: Final = ["open", "high", "low", "close"]
BASE_COLUMNS: Final = ["ts", "session_date", "instrument_id", "symbol", "close", "volume"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Pair:
    """A listed contract buys the short-maturity future and sells the long one."""

    root: str
    short: str
    long: str


PAIRS: Final = (
    Pair(root="FYT", short="ZF", long="ZN"),
    Pair(root="NOB", short="ZN", long="ZB"),
    Pair(root="BOB", short="ZB", long="UB"),
    Pair(root="TUF", short="ZT", long="ZF"),
    Pair(root="TUT", short="ZT", long="ZN"),
    Pair(root="NON", short="ZN", long="TN"),
)
PRIMARY_ROOTS: Final = tuple(p.root for p in PAIRS[:3])


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """Fixed controls for one entry and exit rule, in New York close minutes."""

    key: str
    threshold: float = 2.0
    hold: int = 60
    lag: int = 1
    passive: bool = False
    legged: bool = False


H1: Final = Variant(key="H1/pooled")
SECONDARIES: Final = (
    Variant(key="S1/thr1.5", threshold=1.5),
    Variant(key="S1/thr2.5", threshold=2.5),
    Variant(key="S2/hold30", hold=30),
    Variant(key="S2/hold120", hold=120),
    Variant(key="S3/passive", passive=True),
    Variant(key="S4/legged_desk", legged=True),
)
DELAY: Final = Variant(key="entry_plus_one_minute", lag=2)


@dataclass(frozen=True, slots=True, kw_only=True)
class Sessions:
    """Session dates, hard close clocks, and prohibited entry minutes."""

    days: tuple[date, ...]
    flat: Ints
    end: Ints
    blocked: Mask


@dataclass(frozen=True, slots=True, kw_only=True)
class Outright:
    """One front per session with a point-in-time outright tick and raw close grid."""

    maturity: npt.NDArray[np.str_]
    close: Floats
    tick_points: Floats


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """Selected spread with quotes in front-leg price points and volume in spread packs."""

    pair: Pair
    q_short: Ints
    q_long: Ints
    short: Outright
    long: Outright
    short_matches: Mask
    long_matches: Mask
    tick_points: Floats
    close: Floats
    high: Floats
    low: Floats
    volume: Ints


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """All decision-time ingredients, indexed by session and NY decision clock."""

    z: Floats
    bp_per_point: Floats
    packs: Floats
    short_weight: Floats
    long_price: Floats
    short_price: Floats


type Snapshot = tuple[Floats, Floats, Floats, Floats, Floats, Floats]


class Trade(TypedDict):
    """In-memory fill result. Clocks are NY minute ends, returns are yield bp."""

    day: int
    root: str
    side: int
    entry: int
    exit: int
    hold_min: int
    exit_stale_min: int
    gross_bp: float
    rt_bp: float
    stress_rt_bp: float
    desk_rt_bp: float
    bp_per_point: float
    short_weight: float
    entry_price: float
    entry_volume_multiple: float
    shortened_at_close: bool


def _multiplier(root: str) -> float:
    return 2000.0 if root == "ZT" else 1000.0


def _index(days: Sequence[date], values: pd.Series) -> Ints:
    indices = pd.Index(days).get_indexer(pd.Index(values)).astype(np.int64)
    if (indices < 0).any():
        msg = "An input bar has no session in the frozen ZN roll calendar"
        raise ValueError(msg)
    return indices


def _clock(text: str) -> int:
    t = time.fromisoformat(text)
    return t.hour * 60 + t.minute


def _scheduled_end(days: tuple[date, ...], bls: pd.DataFrame) -> Ints:
    # Date rules can be evaluated before the session. Sandy's emergency close is a fixed exception.
    july4 = Holiday("Independence Day", month=7, day=4, observance=nearest_workday)
    federal = (USMartinLutherKingJr, USPresidentsDay, USMemorialDay, july4, USLaborDay)
    holidays = {d.date() for holiday in federal for d in holiday.dates(START, STOP)}
    thanksgivings = set(USThanksgivingDay.dates(START, STOP).date)
    black_fridays = {d + timedelta(days=1) for d in thanksgivings}
    employment = set(bls.loc[bls["event"].eq("empsit"), "date"])
    end = np.full(len(days), LAST, dtype=np.int64)
    for i, day in enumerate(days):
        md = (day.month, day.day)
        if day in holidays or day in thanksgivings:
            end[i] = 13 * 60
        elif day in black_fridays or md == (12, 24) or day == date(2010, 12, 31):
            end[i] = 13 * 60 + 15
        elif day == date(2012, 10, 29):
            end[i] = 12 * 60
        elif day in employment and day in _GOOD_FRIDAYS:
            end[i] = 11 * 60 + 15
    return end


_GOOD_FRIDAYS: Final = frozenset(GoodFriday.dates(START, STOP).date)


def _sessions(path: Path, rolls: pd.DataFrame) -> Sessions:
    folder = path / "calendars"
    raw_bls = pd.read_csv(folder / "us_bls_0830.csv")
    bls = raw_bls.assign(date=pd.to_datetime(raw_bls["date"]).dt.date)
    fomc = pd.read_csv(folder / "fomc_events.csv")
    auctions = pd.read_csv(folder / "coupon_auctions_to_2018.csv")
    # The first day of the extract has listed prints and no prior-volume outright roll.
    days = tuple(sorted({START, *rolls.loc[rolls["root"].eq("ZN"), "session_date"].unique()}))
    lookup = {d: i for i, d in enumerate(days)}
    blocked = np.zeros((len(days), len(CLOCKS)), dtype=bool)
    blocked[:, 600 - FIRST : 610 - FIRST] = True  # No 10:00 release calendar in the extract.
    early_bls = bls.loc[bls["time_et"].eq("08:30"), "date"]
    coupon_13 = auctions.loc[auctions["closing_time_comp"].eq("01:00 PM"), "auction_date"]
    events = [
        *((day, 510) for day in early_bls.unique()),
        *((date.fromisoformat(str(day)), 780) for day in coupon_13.unique()),
        *(
            (date.fromisoformat(str(day)), _clock(str(cl)))
            for day, cl in zip(fomc["date"], fomc["statement_et"], strict=True)
        ),
    ]
    for day, minute in events:
        if day in lookup:
            blocked[lookup[day]] |= (minute <= CLOCKS) & (minute + 10 > CLOCKS)
    end = _scheduled_end(days, bls)
    return Sessions(days=days, flat=np.minimum(end, FLAT), end=end, blocked=blocked)


def _bars(path: Path, root: str, *, spread: bool = False) -> pd.DataFrame:
    start = TN_START if root == "TN" else START
    columns = [*BASE_COLUMNS, "open", "high", "low"] if spread else BASE_COLUMNS
    df = pd.read_parquet(
        path / "bars_1m" / f"root={root}" / "part.parquet",
        columns=columns,
        filters=[("session_date", ">=", start), ("session_date", "<", STOP)],
    )
    ts = pd.DatetimeIndex(df["ts"])
    if df.empty or str(ts.tz) != "UTC" or ts.hasnans or not ts.is_monotonic_increasing:
        msg = f"{root} needs nonempty ordered UTC one-minute bars"
        raise ValueError(msg)
    if df.duplicated(["ts", "session_date", "instrument_id", "symbol"]).any():
        msg = f"{root} has duplicate instrument minutes"
        raise ValueError(msg)
    close_at = (ts + MINUTE).tz_convert(ta_bars.NY)
    ny_day = close_at.date
    clock = np.asarray(close_at.hour * 60 + close_at.minute, dtype=np.int64)
    own = ny_day == df["session_date"].to_numpy()
    past = (ny_day < df["session_date"].to_numpy()) | (own & (clock <= OPEN))
    px = df[OHLC if spread else ["close"]].to_numpy(dtype=float)
    if not np.isfinite(px).all() or (df["volume"] <= 0).any() or (not spread and (px <= 0).any()):
        msg = f"{root} has invalid prices or volumes"
        raise ValueError(msg)
    if spread and (
        (px[:, 1] < px[:, [0, 2, 3]].max(axis=1)).any()
        or (px[:, 2] > px[:, [0, 1, 3]].min(axis=1)).any()
    ):
        msg = f"{root} has invalid OHLC"
        raise ValueError(msg)
    if np.max(np.abs(px * GRID - np.rint(px * GRID))) > 1e-4:
        msg = f"{root} is off the binary grid used to infer its tick"
        raise ValueError(msg)
    units = np.gcd.reduce(np.rint(px * GRID).astype(np.int64), axis=1)
    return df.assign(clock=clock, own=own, through_open=past, grid_units=units)


def _front(df: pd.DataFrame) -> pd.DataFrame:
    """Choose one spread contract at 09:00 from volume in known bars of this session."""
    keys = ["session_date", "instrument_id", "symbol"]
    volume = df.loc[df["through_open"].eq(True)].groupby(keys)["volume"].sum().reset_index()
    return volume.sort_values(
        ["session_date", "volume", "symbol", "instrument_id"],
        ascending=[True, False, True, True],
    ).drop_duplicates("session_date")


def _daily_grid(df: pd.DataFrame, days: tuple[date, ...], *, early: bool) -> Ints:
    known = df.loc[df["through_open"].eq(True)] if early else df
    groups = known.groupby("session_date")["grid_units"].agg(
        lambda v: int(np.gcd.reduce(v.to_numpy(dtype=np.int64)))
    )
    return np.asarray(groups.reindex(days, fill_value=0), dtype=np.int64)


def _ticks(df: pd.DataFrame, days: tuple[date, ...]) -> Floats:
    # The rolling input is the 09:00 prefix of each date, including today.
    grid = np.pad(_daily_grid(df, days, early=True), (SD_SESSIONS - 1, 0))
    history = np.lib.stride_tricks.sliding_window_view(grid, SD_SESSIONS)
    observed = np.gcd.reduce(history, axis=1)
    return np.where(observed > 0, observed / GRID, np.nan)


def _regular_rows(df: pd.DataFrame) -> pd.DataFrame:
    return df.loc[df["own"].eq(True) & df["clock"].between(FIRST, LAST)]


def _dense(df: pd.DataFrame, days: tuple[date, ...], columns: Sequence[str]) -> dict[str, Floats]:
    rows = _index(days, df["session_date"])
    clocks = df["clock"].to_numpy(dtype=np.int64) - FIRST
    if df.duplicated(["session_date", "clock"]).any():
        msg = "An instrument selection yields multiple bars for a clock"
        raise ValueError(msg)
    output = {col: np.full((len(days), len(CLOCKS)), np.nan) for col in columns}
    for col, values in output.items():
        values[rows, clocks] = df[col].to_numpy(dtype=float)
    return output


def _maturity(frame: pd.DataFrame, days: tuple[date, ...]) -> npt.NDArray[np.str_]:
    sym = frame.set_index("session_date")["symbol"].reindex(days)
    return np.asarray(sym.fillna("").str[-2:].to_list(), dtype=str)


def _outright(path: Path, root: str, rolls: pd.DataFrame, days: tuple[date, ...]) -> Outright:
    raw = _bars(path, root)
    front = rolls.loc[rolls["root"].eq(root), ["session_date", "front_id", "front_symbol"]].rename(
        columns={"front_id": "instrument_id", "front_symbol": "symbol"}
    )
    keys = ["session_date", "instrument_id", "symbol"]
    if len(raw.merge(front, on=keys, how="inner", validate="many_to_one")) != len(raw):
        msg = f"{root} front bars disagree with the prior-volume roll map"
        raise ValueError(msg)
    return Outright(
        maturity=_maturity(front, days),
        close=_dense(_regular_rows(raw), days, ("close",))["close"],
        tick_points=_ticks(raw, days),
    )


def _parse_spread(df: pd.DataFrame, pair: Pair) -> pd.DataFrame:
    fields = df["symbol"].str.extract(rf"^{pair.root} (\d{{2}})-(\d{{2}}) ([HMUZ]\d)$")
    if fields.isna().any().any() or (fields[[0, 1]].astype(int) <= 0).any().any():
        msg = f"{pair.root}: spread symbol has an unknown or invalid contract ratio"
        raise ValueError(msg)
    return df.assign(
        q_short=fields[0].astype(int), q_long=fields[1].astype(int), maturity=fields[2]
    )


def _at(values: Floats, offset: Ints, *, age: int = MAX_AGE) -> Floats:
    """Last finite value at each requested minute column, with a fixed staleness limit."""
    pool = np.lib.stride_tricks.sliding_window_view(
        np.pad(values, ((0, 0), (age, 0)), constant_values=np.nan), age + 1, axis=1
    )[:, offset, ::-1]
    present = np.isfinite(pool)
    picked = np.take_along_axis(pool, present.argmax(axis=2)[..., None], axis=2)[..., 0]
    return np.asarray(picked, dtype=np.float64)


def _last_indices(values: Floats) -> Ints:
    return np.maximum.accumulate(np.where(np.isfinite(values), np.arange(values.shape[1]), -1), 1)


def _quote_factor(pair: Pair, q_short: Ints, q_long: Ints) -> Floats:
    return (q_long * _multiplier(pair.long)) / (q_short * _multiplier(pair.short))


def _report_dates(days: Sequence[date]) -> Ints:
    return np.asarray([d.year for d in days], dtype=np.int64)


def _trade_coverage(
    df: pd.DataFrame, tape: Tape, sessions: Sessions, year: int, year_mask: Mask
) -> dict[str, int | float | None]:
    # Measure minutes starting at 09:00 through the scheduled RTH close.
    active = year_mask[:, None] & (CLOCKS > OPEN) & (sessions.flat[:, None] >= CLOCKS)
    if tape.pair.root == "NON":
        active &= np.asarray([d >= TN_START for d in sessions.days], dtype=bool)[:, None]
    window = df.loc[
        df["own"].eq(True) & df["clock"].between(OPEN + 1, FLAT), ["session_date", "clock"]
    ]
    unique = window.drop_duplicates()
    rows = _index(sessions.days, unique["session_date"])
    seen_any = int(active[rows, unique["clock"].to_numpy(dtype=np.int64) - FIRST].sum())
    total = int(active.sum())
    traded = int((active & (tape.volume > 0)).sum())
    return {
        "year": year,
        "minutes": total,
        "front_trade_minutes": traded,
        "no_front_trade_share": (total - traded) / total if total else None,
        "no_listed_trade_share": (total - seen_any) / total if total else None,
        "front_trade_minutes_below_2_packs": int((active & (tape.volume == 1)).sum()),
        "front_sessions": int((year_mask & (tape.q_short > 0)).sum()),
        "front_sessions_with_both_outright_maturities": int(
            (year_mask & tape.short_matches & tape.long_matches).sum()
        ),
    }


def _ratio_audit(df: pd.DataFrame, tape: Tape, sessions: Sessions) -> pd.DataFrame:
    # Check simultaneous prints in the same maturity; the raw quote has a daily reset.
    rows = df.loc[df["own"].eq(True) & df["clock"].between(480, FLAT)]
    i = _index(sessions.days, rows["session_date"])
    minute = rows["clock"].to_numpy(dtype=np.int64) - FIRST
    maturity = rows["maturity"].to_numpy()
    short = tape.short.close[i, minute]
    long = tape.long.close[i, minute]
    matched = (
        (maturity == tape.short.maturity[i])
        & (maturity == tape.long.maturity[i])
        & np.isfinite(short)
        & np.isfinite(long)
    )
    ratio = _quote_factor(tape.pair, rows["q_short"].to_numpy(), rows["q_long"].to_numpy())
    calc = short - ratio * long
    aligned = pd.DataFrame(rows.assign(synthetic=calc).loc[matched]).sort_values("ts")
    anchor = aligned.groupby(["session_date", "instrument_id", "symbol"])[
        ["close", "synthetic"]
    ].transform("first")
    actual_change = aligned["close"] - anchor["close"]
    synthetic_change = aligned["synthetic"] - anchor["synthetic"]
    return aligned.assign(
        day_error=(actual_change - synthetic_change).abs(),
        level_error=(aligned["close"] - aligned["synthetic"]).abs(),
        actual_change=actual_change,
        synthetic_change=synthetic_change,
    )


def _market_audit(
    df: pd.DataFrame, tape: Tape, sessions: Sessions, early_check: bool
) -> dict[str, object]:
    years = _report_dates(sessions.days)
    audit = _ratio_audit(df, tape, sessions)
    aligned_years = pd.to_datetime(audit["session_date"]).dt.year
    df_years = pd.to_datetime(df["session_date"]).dt.year
    daily = _daily_grid(df, sessions.days, early=False)
    by_year: dict[str, object] = {}
    for year in sorted(set(df_years)):
        group = audit.loc[aligned_years.eq(year)]
        year_mask = years == year
        day_lattices, counts = np.unique(daily[year_mask & (daily > 0)], return_counts=True)
        source = df.loc[df_years.eq(year)]
        grid = source["grid_units"].to_numpy(dtype=np.int64)
        quantities = source.groupby(["q_short", "q_long"]).size()
        corr = group["actual_change"].corr(group["synthetic_change"]) if len(group) > 1 else None
        by_year[str(year)] = {
            **_trade_coverage(df, tape, sessions, int(year), year_mask),
            "ratio_counts_all_bars": {
                f"{short}:{long}": int(n)
                for short, long, n in zip(
                    quantities.index.get_level_values(0),
                    quantities.index.get_level_values(1),
                    quantities,
                    strict=True,
                )
            },
            "grid_points": float(np.gcd.reduce(grid) / GRID),
            "daily_grid_point_counts": {
                str(v / GRID): int(n) for v, n in zip(day_lattices, counts, strict=True)
            },
            "aligned_prints": len(group),
            "median_unreset_level_abs_error_points": _finite(group["level_error"].median()),
            "median_within_session_abs_error_points": _finite(group["day_error"].median()),
            "within_session_move_correlation": _finite(corr),
        }
    observed = (tape.q_short > 0) & (daily > 0)
    return {
        "by_year": by_year,
        "daily_prefix_ticks_checked": int(observed.sum()),
        "prefix_tick_differs_from_full_day_gcd": int(
            (observed & (tape.tick_points != daily / GRID)).sum()
        ),
        "foreknowledge_check_front_and_ticks": early_check,
        "input_rows": len(df),
    }


def _poison_front(df: pd.DataFrame, front: pd.DataFrame, days: tuple[date, ...]) -> None:
    # Since each volume election is isolated to its own 09:00 prefix, poison every afternoon.
    future = ~df["through_open"].to_numpy(dtype=bool)
    changed = df.assign(
        volume=np.where(future, 10**9, df["volume"]),
        symbol=np.where(future, "corrupted future symbol", df["symbol"]),
        instrument_id=np.where(future, 2**31, df["instrument_id"]),
        grid_units=np.where(future, 1, df["grid_units"]),
        **{col: np.where(future, -1234.123, df[col]) for col in OHLC},
    )
    pd.testing.assert_frame_equal(_front(changed), front)
    np.testing.assert_array_equal(_ticks(changed, days), _ticks(df, days))


def _load_spread(
    path: Path, pair: Pair, outright: dict[str, Outright], sessions: Sessions
) -> tuple[Tape, dict[str, object]]:
    df = _parse_spread(_bars(path, pair.root, spread=True), pair)
    front = _front(df)
    _poison_front(df, front, sessions.days)
    keys = ["session_date", "instrument_id", "symbol"]
    selected = _regular_rows(df).merge(front[keys], on=keys, how="inner", validate="many_to_one")
    values = _dense(selected, sessions.days, ("close", "high", "low", "volume"))
    ratio = _parse_spread(front, pair).set_index("session_date").reindex(sessions.days)
    maturity = ratio["maturity"].fillna("").to_numpy()
    short = outright[pair.short]
    long = outright[pair.long]
    tape = Tape(
        pair=pair,
        q_short=ratio["q_short"].fillna(0).to_numpy(dtype=np.int64),
        q_long=ratio["q_long"].fillna(0).to_numpy(dtype=np.int64),
        short=short,
        long=long,
        short_matches=(maturity != "") & (short.maturity == maturity),
        long_matches=(maturity != "") & (long.maturity == maturity),
        tick_points=_ticks(df, sessions.days),
        close=values["close"],
        high=values["high"],
        low=values["low"],
        volume=np.nan_to_num(values["volume"]).astype(np.int64),
    )
    return tape, _market_audit(df, tape, sessions, early_check=True)


def _snapshot(
    pair: Pair,
    raw: tuple[Floats, Floats, Floats],
    q_short: Ints,
    q_long: Ints,
    matches: tuple[Mask, Mask],
    *,
    clocks: Ints,
) -> Snapshot:
    """Decision-time t and t-60 marks, conversion, contract size and outright marks."""
    quotes, short, long = raw
    offsets = clocks - FIRST
    s_px = np.where(matches[0][:, None], _at(short, offsets), np.nan)
    l_px = np.where(matches[1][:, None], _at(long, offsets), np.nan)
    dv01_long = q_long[:, None] * _multiplier(pair.long) * l_px * DURATION[pair.long] / 10000
    dv01_short = q_short[:, None] * _multiplier(pair.short) * s_px * DURATION[pair.short] / 10000
    with np.errstate(invalid="ignore", divide="ignore"):
        packs = DOLLARS_PER_BP / dv01_long
        conv = q_short[:, None] * _multiplier(pair.short) / dv01_long
        weight = dv01_short / dv01_long
    move = (_at(quotes, offsets) - _at(quotes, offsets - LOOKBACK)) * conv
    return move, conv, packs, weight, l_px, s_px


def _prior_sigma(moves: Floats, day: int) -> Floats:
    past = moves[max(0, day - SD_SESSIONS) : day]
    count = np.isfinite(past).sum(axis=0)
    mean = np.nansum(past, axis=0) / np.maximum(count, 1)
    ss = np.nansum(np.square(past - mean), axis=0)
    return np.where(count >= SD_MIN, np.sqrt(ss / np.maximum(count - 1, 1)), np.nan)


def _scores(moves: Floats, sigma: Floats) -> Floats:
    return np.divide(moves, sigma, out=np.full_like(moves, np.nan), where=sigma > 0)


def _decision_side(z: Floats, volume: Ints, threshold: float) -> Ints:
    return np.where((np.abs(z) > threshold) & (volume >= MIN_PACKS), -np.sign(z), 0).astype(
        np.int64
    )


def _signal(tape: Tape) -> Signal:
    trade_inputs = (tape.close, tape.short.close, tape.long.close)
    matches = (tape.short_matches, tape.long_matches)
    snapshot = _snapshot(
        tape.pair, trade_inputs, tape.q_short, tape.q_long, matches, clocks=DECISION_CLOCKS
    )
    move, conv, packs, weight, lp, sp = snapshot
    sigma = np.stack([_prior_sigma(move, day) for day in range(len(move))])
    z = _scores(move, sigma)
    _poison_decisions(tape, snapshot, sigma, z)
    return Signal(
        z=z, bp_per_point=conv, packs=packs, short_weight=weight, long_price=lp, short_price=sp
    )


def _poison_decisions(
    tape: Tape,
    snapshot: Snapshot,
    sigma: Floats,
    z: Floats,
) -> None:
    """Corrupt all strictly later input bars for every session/minute, stage by stage."""
    rng = np.random.default_rng(20261207)
    clean = (tape.close, tape.short.close, tape.long.close)
    poisoned = tuple(rng.uniform(20.0, 300.0, a.shape) for a in clean)
    volume = rng.integers(0, 500, size=tape.volume.shape, dtype=np.int64)
    restore = OPEN - FIRST + 1
    for j, clock in enumerate(DECISION_CLOCKS):
        end = int(clock) - FIRST + 1
        begin = 0 if j == 0 else restore
        for corrupted, original in zip(poisoned, clean, strict=True):
            corrupted[:, begin:end] = original[:, begin:end]
        volume[:, begin:end] = tape.volume[:, begin:end]
        restore = end
        checked = _snapshot(
            tape.pair,
            (poisoned[0], poisoned[1], poisoned[2]),
            tape.q_short,
            tape.q_long,
            (tape.short_matches, tape.long_matches),
            clocks=DECISION_CLOCKS[j : j + 1],
        )
        for actual, expected in zip(checked, snapshot, strict=True):
            np.testing.assert_array_equal(actual[:, 0], expected[:, j])
        for cut in (1.5, 2.0, 2.5):
            np.testing.assert_array_equal(
                _decision_side(_scores(checked[0][:, 0], sigma[:, j]), volume[:, end - 1], cut),
                _decision_side(z[:, j], tape.volume[:, end - 1], cut),
            )
    # Today's whole panel and every later session are adversarial until that date is past.
    moves = snapshot[0]
    corrupted_moves = rng.normal(10.0, 4.0, size=moves.shape)
    for day in range(len(moves)):
        np.testing.assert_array_equal(_prior_sigma(corrupted_moves, day), sigma[day])
        corrupted_moves[day] = moves[day]


@dataclass(frozen=True, slots=True, kw_only=True)
class Fills:
    """Rule fills and counts, all kept in memory until aggregated."""

    trades: pd.DataFrame
    attempted: int
    eligible_triggers: int
    missing_entry_print_or_volume: int
    passive_no_through: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """One spread or two-leg order released after the decision close."""

    day: int
    column: int
    side: int
    minute: int
    deadline: int


def _listed_costs(
    ticks_points: float, packs: float, q_short: int, q_long: int, short_point_value_usd: float
) -> tuple[float, float]:
    n_contracts = packs * (q_short + q_long)
    tick_usd = ticks_points * packs * q_short * short_point_value_usd
    per_order_usd = tick_usd / 2 + 1.25 * n_contracts
    stress_usd = tick_usd + 2.50 * n_contracts
    return 2 * per_order_usd / DOLLARS_PER_BP, stress_usd / DOLLARS_PER_BP


def _legged_cash(
    tape: Tape, signal: Signal, order: Order, short_last: Ints, long_last: Ints
) -> tuple[float, float, int]:
    row, col, minute = order.day, order.column, order.minute - FIRST
    deadline = order.deadline - FIRST
    s_mark, l_mark = int(short_last[row, deadline]), int(long_last[row, deadline])
    s_px, l_px = signal.short_price[row, col], signal.long_price[row, col]
    s_dur, l_dur = DURATION[tape.pair.short], DURATION[tape.pair.long]
    s_conv, l_conv = 10000 / (s_px * s_dur), 10000 / (l_px * l_dur)
    s_bp = (tape.short.close[row, s_mark] - tape.short.close[row, minute]) * s_conv
    l_bp = (tape.long.close[row, l_mark] - tape.long.close[row, minute]) * l_conv
    one_tick_bp = tape.short.tick_points[row] * s_conv + tape.long.tick_points[row] * l_conv
    fee_bp = 2.5 * (s_conv / _multiplier(tape.pair.short) + l_conv / _multiplier(tape.pair.long))
    return (
        float(order.side * (s_bp - l_bp)),
        float(one_tick_bp + fee_bp),
        deadline - min(s_mark, l_mark),
    )


def _sides(tape: Tape, signal: Signal, sessions: Sessions, variant: Variant) -> Ints:
    offsets = DECISION_CLOCKS - FIRST
    fills = DECISION_CLOCKS + variant.lag
    allowed = (
        ~sessions.blocked[:, offsets]
        & ~sessions.blocked[:, fills - FIRST]
        & (fills < sessions.flat[:, None])
        & np.isfinite(signal.short_price)
        & np.isfinite(signal.long_price)
        & np.isfinite(tape.tick_points[:, None])
    )
    return np.where(
        allowed,
        _decision_side(signal.z, tape.volume[:, offsets], variant.threshold),
        0,
    ).astype(np.int64)


def _submit(tape: Tape, order: Order, variant: Variant) -> tuple[float, str]:
    d, i = order.day, order.minute - FIRST
    if variant.legged:
        both = np.isfinite(tape.short.close[d, i]) and np.isfinite(tape.long.close[d, i])
        return 0.0, "" if both else "missing"
    if tape.volume[d, i] < MIN_PACKS:
        return math.nan, "missing"
    if variant.passive:
        # The last decision-minute trade is a touch proxy. The extract has no spread BBO.
        limit = float(tape.close[d, DECISION_CLOCKS[order.column] - FIRST])
        through = tape.low[d, i] < limit if order.side > 0 else tape.high[d, i] > limit
        return limit, "" if through else "passive_no_through"
    return float(tape.close[d, i]), ""


def _book_trade(
    tape: Tape,
    signal: Signal,
    order: Order,
    variant: Variant,
    price: float,
    *,
    last_indices: tuple[Ints, Ints, Ints],
    desk_rt_bp: float,
    flat: int,
) -> Trade:
    d, c, e = order.day, order.column, order.minute - FIRST
    last_spread, last_short, last_long = last_indices
    packs = float(signal.packs[d, c])
    conv = float(signal.bp_per_point[d, c])
    if variant.legged:
        gross, stress, stale = _legged_cash(tape, signal, order, last_short, last_long)
        rt = desk_rt_bp
        multiple = math.nan
    else:
        deadline = order.deadline - FIRST
        last = int(last_spread[d, deadline])
        if not e <= last <= deadline:
            msg = "An exit mark is outside its live session or after its deadline"
            raise AssertionError(msg)
        gross = float(order.side * (tape.close[d, last] - price) * conv)
        rt, stress = _listed_costs(
            float(tape.tick_points[d]),
            packs,
            int(tape.q_short[d]),
            int(tape.q_long[d]),
            _multiplier(tape.pair.short),
        )
        stale = deadline - last
        multiple = tape.volume[d, e] / packs
    return Trade(
        day=d,
        root=tape.pair.root,
        side=order.side,
        entry=order.minute,
        exit=order.deadline,
        hold_min=order.deadline - order.minute,
        exit_stale_min=stale,
        gross_bp=gross,
        rt_bp=rt,
        stress_rt_bp=stress,
        desk_rt_bp=desk_rt_bp,
        bp_per_point=conv,
        short_weight=float(signal.short_weight[d, c]),
        entry_price=price,
        entry_volume_multiple=float(multiple),
        shortened_at_close=(order.deadline == flat and order.minute + variant.hold > flat),
    )


def _simulate(
    tape: Tape,
    signal: Signal,
    sessions: Sessions,
    variant: Variant,
    desk_rt_bp: float,
) -> Fills:
    sides = _sides(tape, signal, sessions, variant)
    last_indices = (
        _last_indices(tape.close),
        _last_indices(tape.short.close),
        _last_indices(tape.long.close),
    )
    attempted = missed = not_through = 0
    trades: list[Trade] = []
    next_free = np.zeros(len(sessions.days), dtype=np.int64)
    day_ids, clock_ids = np.nonzero(sides)
    for raw_d, raw_c in zip(day_ids.tolist(), clock_ids.tolist(), strict=True):
        d, c = int(raw_d), int(raw_c)
        clock = int(DECISION_CLOCKS[c])
        if clock < next_free[d]:
            continue
        entry = clock + variant.lag
        flat = int(sessions.flat[d])
        order = Order(
            day=d,
            column=c,
            side=int(sides[d, c]),
            minute=entry,
            deadline=min(entry + variant.hold, flat),
        )
        attempted += 1
        price, reason = _submit(tape, order, variant)
        # Pending until the entry bar closes, then either flat or committed to the fixed exit.
        next_free[d] = entry if reason else order.deadline
        missed += reason == "missing"
        not_through += reason == "passive_no_through"
        if not reason:
            trades.append(
                _book_trade(
                    tape,
                    signal,
                    order,
                    variant,
                    price,
                    last_indices=last_indices,
                    desk_rt_bp=desk_rt_bp,
                    flat=flat,
                )
            )
    frame = pd.DataFrame.from_records(trades, columns=list(Trade.__annotations__))
    assert attempted == len(frame) + missed + not_through
    return Fills(
        trades=frame,
        attempted=attempted,
        eligible_triggers=len(day_ids),
        missing_entry_print_or_volume=missed,
        passive_no_through=not_through,
    )


def _pool(fills: Sequence[Fills]) -> Fills:
    return Fills(
        trades=pd.concat([f.trades for f in fills], ignore_index=True),
        attempted=sum(f.attempted for f in fills),
        eligible_triggers=sum(f.eligible_triggers for f in fills),
        missing_entry_print_or_volume=sum(f.missing_entry_print_or_volume for f in fills),
        passive_no_through=sum(f.passive_no_through for f in fills),
    )


def _finite(x: object) -> float | None:
    if isinstance(x, (int, float, np.number)) and math.isfinite(float(x)):
        return float(x)
    return None


def _mean(x: Floats) -> float | None:
    return float(x.mean()) if len(x) else None


def _daily(day_ids: Ints, values: Floats, n: int) -> Floats:
    return np.asarray(np.bincount(day_ids, weights=values, minlength=n), dtype=np.float64)


@dataclass(frozen=True, slots=True, kw_only=True)
class Performance:
    """Per-trade and zero-filled per-session results in yield bp per 3k DV01."""

    mean_bp_per_trade: float | None
    mean_bp_per_session: float | None
    nw_t_lag_10: float | None
    nw_t_lag_20: float | None
    total_bp: float


def _performance(values: Floats, daily: Floats) -> Performance:
    t10, t20 = (_finite(ta_stats.nw_t(daily, lag)) for lag in LAGS)
    return Performance(
        mean_bp_per_trade=_mean(values),
        mean_bp_per_session=_mean(daily),
        nw_t_lag_10=t10,
        nw_t_lag_20=t20,
        total_bp=float(daily.sum()),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class MDE:
    """Projection under development activity and daily long-run variance."""

    validation_projected_trades: float
    validation_projected_effective_sessions: float | None
    validation_mde_bp_per_session: float | None
    validation_mde_bp_per_trade: float | None
    development_mde_bp_per_trade: float | None


def _mde(daily: Floats, n_trades: int) -> MDE:
    n = len(daily)
    rate = n_trades / n if n else 0.0
    se = ta_stats.nw_se(daily, LAGS[0])
    daily_sd = float(daily.std(ddof=1)) if n > 1 else math.nan
    eff = min(float(n), (daily_sd / se) ** 2) if se > 0 else math.nan
    expected_eff = eff * VALIDATION_SESSIONS / n if n else math.nan
    mde_day = 2 * daily_sd / math.sqrt(expected_eff) if expected_eff > 0 else math.nan
    mde_dev_day = 2 * daily_sd / math.sqrt(eff) if eff > 0 else math.nan
    return MDE(
        validation_projected_trades=rate * VALIDATION_SESSIONS,
        validation_projected_effective_sessions=_finite(expected_eff),
        validation_mde_bp_per_session=_finite(mde_day),
        validation_mde_bp_per_trade=_finite(mde_day / rate) if rate else None,
        development_mde_bp_per_trade=_finite(mde_dev_day / rate) if rate else None,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Summary:
    """Every cost view is at the fixed public risk unit."""

    sessions: int
    traded_sessions: int
    trades: int
    gross: Performance
    net: Performance
    stress_net: Performance
    desk_cost_comparison_net: Performance
    mean_decision_rt_bp: float | None
    mean_desk_rt_bp: float | None
    mean_stress_rt_bp: float | None
    gross_over_cost: float | None
    validation: MDE
    median_hold_min: float | None
    shortened_at_close: int
    stale_exit_marks: int
    exit_staler_than_5min: int
    exit_staler_than_15min: int
    median_stale_exit_min: float | None
    entry_minutes_below_order_pack_volume: int


def _summary(trades: pd.DataFrame, day_mask: Mask) -> Summary:
    n = len(day_mask)
    d = trades["day"].to_numpy(dtype=np.int64)
    g = trades["gross_bp"].to_numpy(dtype=float)
    rt = trades["rt_bp"].to_numpy(dtype=float)
    stress_rt = trades["stress_rt_bp"].to_numpy(dtype=float)
    desk_rt = trades["desk_rt_bp"].to_numpy(dtype=float)
    gross = _performance(g, _daily(d, g, n)[day_mask])
    net_daily = _daily(d, g - rt, n)[day_mask]
    cost = _mean(rt)
    gross_mean = gross.mean_bp_per_trade
    stale = trades["exit_stale_min"]
    return Summary(
        sessions=int(day_mask.sum()),
        traded_sessions=len(np.unique(d)),
        trades=len(g),
        gross=gross,
        net=_performance(g - rt, net_daily),
        stress_net=_performance(g - stress_rt, _daily(d, g - stress_rt, n)[day_mask]),
        desk_cost_comparison_net=_performance(g - desk_rt, _daily(d, g - desk_rt, n)[day_mask]),
        mean_decision_rt_bp=cost,
        mean_desk_rt_bp=_mean(desk_rt),
        mean_stress_rt_bp=_mean(stress_rt),
        gross_over_cost=gross_mean / cost if gross_mean is not None and cost else None,
        validation=_mde(net_daily, len(g)),
        median_hold_min=_finite(trades["hold_min"].median()),
        shortened_at_close=int(trades["shortened_at_close"].sum()),
        stale_exit_marks=int(stale.gt(0).sum()),
        exit_staler_than_5min=int(stale.gt(5).sum()),
        exit_staler_than_15min=int(stale.gt(15).sum()),
        median_stale_exit_min=_finite(stale.loc[stale.gt(0)].median()),
        entry_minutes_below_order_pack_volume=int(trades["entry_volume_multiple"].lt(1).sum()),
    )


def _window_masks(years: Ints) -> dict[str, Mask]:
    return {
        "development": np.ones(len(years), dtype=bool),
        **{label: (years >= lo) & (years <= hi) for label, (lo, hi) in ta_stats.SUBPERIODS.items()},
        "2010-15": (years >= 2010) & (years <= 2015),
        **{str(y): years == y for y in YEARS},
    }


def _window_stats(fills: Fills, windows: dict[str, Mask]) -> dict[str, Summary]:
    d = fills.trades["day"].to_numpy(dtype=np.int64)
    return {label: _summary(fills.trades.loc[mask[d]], mask) for label, mask in windows.items()}


def _gate(summaries: dict[str, Summary]) -> dict[str, bool]:
    dev = summaries["development"]
    signs = [summaries[k].net.mean_bp_per_session for k in ta_stats.SUBPERIODS]
    stat = dev.net.nw_t_lag_10
    mde = dev.validation.validation_mde_bp_per_trade
    net = dev.net.mean_bp_per_trade
    return {
        "net_nw_t_at_least_2": stat is not None and stat >= 2,
        "net_positive_in_two_of_three": sum(s is not None and s > 0 for s in signs) >= 2,
        "net_positive_in_2016_18": signs[-1] is not None and signs[-1] > 0,
        "gross_at_least_three_round_trips": (
            dev.gross_over_cost is not None and dev.gross_over_cost >= 3
        ),
        "validation_mde_at_most_development_net": mde is not None
        and net is not None
        and mde <= net,
    }


def _holm(summaries: Sequence[Summary]) -> list[tuple[float, float]]:
    p = np.array(
        [norm.sf(s.net.nw_t_lag_10) if s.net.nw_t_lag_10 is not None else 1.0 for s in summaries]
    )
    order = np.argsort(p, kind="stable")
    adjusted = np.empty(len(p))
    adjusted[order] = np.minimum(1.0, np.maximum.accumulate(p[order] * np.arange(len(p), 0, -1)))
    return [(float(raw), float(adj)) for raw, adj in zip(p, adjusted, strict=True)]


def _concentration(trades: pd.DataFrame, years: Ints) -> dict[str, object]:
    d = trades["day"].to_numpy(dtype=np.int64)
    net = trades["gross_bp"].to_numpy(dtype=float) - trades["rt_bp"].to_numpy(dtype=float)
    if not len(net):
        return {"available": False}
    daily = _daily(d, net, len(years))
    denom = abs(float(net.sum()))
    top_count = math.ceil(len(net) * 0.01)
    top = np.argsort(net, kind="stable")[-top_count:]
    keep = np.ones(len(net), dtype=bool)
    keep[top] = False
    # The best event here is a filled signal. Absolute total is the share denominator.
    return {
        "best_day_net_bp": float(daily.max()),
        "best_day_signed_share_of_absolute_net": float(daily.max()) / denom if denom else None,
        "best_event_net_bp": float(net.max()),
        "best_event_signed_share_of_absolute_net": float(net.max()) / denom if denom else None,
        "removed_best_trades": top_count,
        "without_best_1pct": asdict(
            _performance(net[keep], _daily(d[keep], net[keep], len(years)))
        ),
        "leave_one_year_out": {
            str(y): asdict(_performance(net[years[d] != y], daily[years != y])) for y in YEARS
        },
    }


def _pc2_loadings(outright: dict[str, Outright], sessions: Sessions) -> Floats:
    deadline = np.array([FLAT - FIRST], dtype=np.int64)
    raw = np.column_stack([_at(outright[root].close, deadline, age=59)[:, 0] for root in PCA_ROOTS])
    valid = np.flatnonzero(np.isfinite(raw).all(axis=1))
    px = raw[valid]
    symbols = np.column_stack([outright[root].maturity[valid] for root in PCA_ROOTS])
    dur = np.array([DURATION[root] for root in PCA_ROOTS])
    same = (symbols[1:] == symbols[:-1]) & (symbols[1:] != "")
    change = np.full_like(raw, np.nan)
    change[valid[1:]] = np.where(same, -(px[1:] / px[:-1] - 1) * 10000 / dur, np.nan)
    idx = (pd.DatetimeIndex(sessions.days) + pd.Timedelta(hours=15)).tz_localize(ta_bars.NY)
    frame = pd.DataFrame(change, index=idx.tz_convert("UTC"), columns=list(PCA_ROOTS))
    fit = rolling_pca(frame, window=250)
    return (
        fit.loadings.xs("PC2", axis=1, level="component")
        .loc[:, list(PCA_ROOTS)]
        .to_numpy(dtype=float)
    )


def _exposure(
    trades: pd.DataFrame, outright: dict[str, Outright], pc2: Floats, mask: Mask
) -> dict[str, object]:
    d = trades["day"].to_numpy(dtype=np.int64)
    entry = trades["entry"].to_numpy(dtype=np.int64) - FIRST
    exit_ = trades["exit"].to_numpy(dtype=np.int64) - FIRST
    side = trades["side"].to_numpy(dtype=float)
    ratio = trades["short_weight"].to_numpy(dtype=float)
    g = trades["gross_bp"].to_numpy(dtype=float)
    n = len(mask)
    net = g - trades["rt_bp"].to_numpy(dtype=float)
    changes = np.column_stack(
        [
            _trade_yield_moves(outright[root].close, d, entry, exit_, DURATION[root])
            for root in PCA_ROOTS
        ]
    )
    level = changes[:, PCA_ROOTS.index("ZN")] * side
    slope = np.einsum("ij,ij->i", changes, pc2[d]) * side
    # Signed cash return on an up-1bp parallel shift = side * (1 - relative short-leg DV01).
    parallel_bp = (1 - ratio) * level
    level_ok = np.isfinite(parallel_bp)
    slope_ok = np.isfinite(level) & np.isfinite(slope)
    res_net = net[level_ok] - parallel_bp[level_ok]
    res_gross = g[level_ok] - parallel_bp[level_ok]
    out = {
        "level_coverage_trades": int(level_ok.sum()),
        "pc2_coverage_trades": int(slope_ok.sum()),
        "matched_raw_net": asdict(
            _performance(net[level_ok], _daily(d[level_ok], net[level_ok], n)[mask])
        ),
        "level_residual_gross": asdict(
            _performance(res_gross, _daily(d[level_ok], res_gross, n)[mask])
        ),
        "level_residual_net": asdict(_performance(res_net, _daily(d[level_ok], res_net, n)[mask])),
        "median_dv01_short_to_long": _finite(np.median(ratio)) if ratio.size else None,
        "mean_model_absolute_level_loading": _mean(abs(ratio - 1)),
    }
    out.update(_betas(d, g, level, slope, n))
    return out


def _trade_yield_moves(
    prices: Floats, days: Ints, entries: Ints, exits: Ints, dur: float
) -> Floats:
    selected = np.r_[entries, exits]
    # Form the full causal mark grid once. Advanced indexing selects one mark per trade.
    at = _at(prices, np.arange(prices.shape[1], dtype=np.int64))
    start, end = at[np.tile(days, 2), selected].reshape(2, len(days))
    return np.asarray(-(end / start - 1) * 10000 / dur, dtype=np.float64)


def _betas(d: Ints, g: Floats, level: Floats, slope: Floats, n: int) -> dict[str, object]:
    # Regress daily realized gross on signed factor moves on matched trade days with an intercept.
    coverage = np.isfinite(level) & np.isfinite(slope)
    active = np.unique(d[coverage])
    predictors = np.column_stack(
        [
            np.ones(len(active)),
            *(_daily(d[coverage], p[coverage], n)[active] for p in (level, slope)),
        ]
    )
    target = _daily(d[coverage], g[coverage], n)[active]
    if len(active) < 3:
        return {"joint_beta_sessions": len(active), "beta_zn_level": None, "beta_pc2_slope": None}
    betas, _, rank, _ = np.linalg.lstsq(predictors, target, rcond=None)
    return {
        "joint_beta_sessions": len(active),
        "beta_zn_level": float(betas[1]) if rank == 3 else None,
        "beta_pc2_slope": float(betas[2]) if rank == 3 else None,
    }


def _fill_reconciliation(trades: pd.DataFrame, tape: Tape) -> dict[str, object]:
    d = trades["day"].to_numpy(dtype=np.int64)
    e = trades["entry"].to_numpy(dtype=np.int64) - FIRST
    x = trades["exit"].to_numpy(dtype=np.int64) - trades["exit_stale_min"].to_numpy(dtype=np.int64)
    x -= FIRST
    actual = trades["gross_bp"].to_numpy(dtype=float)
    calc = (tape.short.close[d, x] - tape.short.close[d, e]) - _quote_factor(
        tape.pair, tape.q_short[d], tape.q_long[d]
    ) * (tape.long.close[d, x] - tape.long.close[d, e])
    calc *= trades["side"].to_numpy(dtype=float) * trades["bp_per_point"].to_numpy(dtype=float)
    ok = np.isfinite(calc)
    error = abs(actual - calc)
    net = actual - trades["rt_bp"].to_numpy(dtype=float)
    best = np.argsort(net, kind="stable")[-max(3, math.ceil(len(net) * 0.01)) :]
    paired_best = best[ok[best]]
    return {
        "exact_two_leg_matches_at_both_spread_prints": int(ok.sum()),
        "median_abs_gross_difference_bp": _finite(np.median(error[ok])) if ok.any() else None,
        "gross_outright_vs_listed_correlation": (
            _finite(np.corrcoef(actual[ok], calc[ok])[0, 1]) if ok.sum() >= 2 else None
        ),
        "top_net_tail_matched_trades": len(paired_best),
        "top_net_tail_mean_gross_listed_bp": _mean(actual[paired_best]),
        "top_net_tail_mean_gross_reconstructed_bp": _mean(calc[paired_best]),
    }


def _impulse_path(
    trades: pd.DataFrame, tapes: dict[str, Tape], sessions: Sessions, windows: dict[str, Mask]
) -> dict[str, object]:
    offsets = np.arange(-120, 121, dtype=np.int64)
    d = trades["day"].to_numpy(dtype=np.int64)
    marks = np.full((len(d), len(offsets)), np.nan)
    for root, tape in tapes.items():
        select = trades["root"].eq(root).to_numpy(dtype=bool)
        frame = trades.loc[select]
        day = d[select]
        minutes = frame["entry"].to_numpy(dtype=np.int64)[:, None] + offsets
        available = (minutes >= FIRST) & (minutes <= sessions.end[day, None])
        at = _at(tape.close, CLOCKS - FIRST)
        value = at[day[:, None], np.clip(minutes, FIRST, LAST) - FIRST]
        entry = frame["entry_price"].to_numpy(dtype=float)[:, None]
        side = frame["side"].to_numpy(dtype=float)[:, None]
        conv = frame["bp_per_point"].to_numpy(dtype=float)[:, None]
        marks[select] = np.where(available, (value - entry) * side * conv, np.nan)
    focus = ("development", "2010-15", "2016-18")
    return {
        "minutes_relative_to_entry": offsets.tolist(),
        "by_regime": {
            label: _path_stats(marks[windows[label][d]], d[windows[label][d]], windows[label])
            for label in focus
        },
    }


def _path_stats(values: Floats, days: Ints, mask: Mask) -> dict[str, object]:
    finite = np.isfinite(values)
    count = np.zeros((len(mask), values.shape[1]))
    summed = np.zeros_like(count)
    np.add.at(count, days, finite)
    np.add.at(summed, days, np.where(finite, values, 0))
    n = count.sum(axis=0)
    mean = summed.sum(axis=0) / np.where(n > 0, n, np.nan)
    score = summed[mask] - count[mask] * mean
    se = ta_stats.nw_se_columns(score, LAGS[0]) * int(mask.sum()) / np.where(n > 0, n, np.nan)
    se = np.where((n > 0) & (score == 0).all(axis=0), 0.0, se)
    return {
        "trades": n.astype(int).tolist(),
        "mean_bp": [_finite(x) for x in mean],
        "lower_95_bp": [_finite(x) for x in mean - 1.96 * se],
        "upper_95_bp": [_finite(x) for x in mean + 1.96 * se],
    }


def _plot_impulse(path: Path, impulse: dict[str, object]) -> None:
    from matplotlib import pyplot as plt  # noqa: PLC0415 - only the figure needs pyplot

    clock = np.asarray(impulse["minutes_relative_to_entry"], dtype=float)
    by_regime = impulse["by_regime"]
    assert isinstance(by_regime, dict)
    fig, (ax, coverage) = plt.subplots(
        2, 1, sharex=True, figsize=(8.8, 5.8), height_ratios=(4, 1), layout="constrained"
    )
    colors = {"development": "#20343f", "2010-15": "#a45029", "2016-18": "#16736f"}
    label = {"development": "Pooled development", "2010-15": "2010-15", "2016-18": "2016-18"}
    for key, stats in by_regime.items():
        m, lo, hi = (
            np.asarray(stats[k], dtype=float) for k in ("mean_bp", "lower_95_bp", "upper_95_bp")
        )
        ax.plot(clock, m, label=label[key], color=colors[key], lw=1.6)
        ax.fill_between(clock, lo, hi, color=colors[key], alpha=0.10, linewidth=0)
        coverage.plot(clock, stats["trades"], color=colors[key], lw=1.35)
    for panel in (ax, coverage):
        panel.axvline(0, color="#687579", lw=0.9)
        panel.axvline(60, color="#687579", lw=0.8, ls="--")
        panel.spines[["top", "right"]].set_visible(False)
    ax.axhline(0, color="#b5bec1", zorder=0, lw=0.85)
    ax.set_title("ICS-1 · move in the direction of the H1 trade")
    ax.set_ylabel("Yield bp per USD 3k DV01")
    ax.legend(frameon=False, loc="upper right")
    coverage.set_ylabel("Marks")
    coverage.set_xlabel("Minutes from modeled entry")
    fig.savefig(path, dpi=155)
    plt.close(fig)


def _execution(fills: Fills) -> dict[str, float | int | None]:
    return {
        "eligible_trigger_minutes": fills.eligible_triggers,
        "submitted": fills.attempted,
        "filled": len(fills.trades),
        "fill_rate": len(fills.trades) / fills.attempted if fills.attempted else None,
        "missed_volume_or_print": fills.missing_entry_print_or_volume,
        "passive_no_through": fills.passive_no_through,
    }


def _data_calendar_audit(
    outright: dict[str, Outright], sessions: Sessions, tapes: dict[str, Tape]
) -> dict[str, object]:
    last = np.column_stack(
        [_last_indices(outright[root].close)[:, -1] + FIRST for root in PCA_ROOTS]
    )
    shared = (last >= OPEN).all(axis=1)
    observed = last.max(axis=1)
    early = shared & (observed < FLAT)
    scheduled = sessions.end < FLAT
    return {
        "session_dates": len(sessions.days),
        "point_in_time_short_schedule_days": int(scheduled.sum()),
        "all_outrights_stop_before_1500_days": int(early.sum()),
        "unscheduled_early_stop_days": int((early & ~scheduled).sum()),
        "scheduled_short_days_where_any_outright_prints_2min_later": int(
            (scheduled & (observed > sessions.end + 1)).sum()
        ),
        "scheduled_short_days_with_any_post_close_spread_prints": {
            root: int(
                (
                    np.isfinite(tape.close) & scheduled[:, None] & (sessions.end[:, None] < CLOCKS)
                ).sum()
            )
            for root, tape in tapes.items()
        },
    }


def _payload_metrics(summary: Summary) -> dict[str, dict[str, float | int | str | None]]:
    metrics: dict[str, dict[str, float | int | str | None]] = {}
    for name, stat in (
        ("gross", summary.gross),
        ("net", summary.net),
        ("stress_net", summary.stress_net),
    ):
        metrics |= {
            f"{name}_bp_per_trade": {
                "value": stat.mean_bp_per_trade,
                "unit": "yield_bp_per_trade",
                "n_obs": summary.trades,
            },
            f"{name}_nw_t_lag10": {
                "value": stat.nw_t_lag_10,
                "unit": "t",
                "n_obs": summary.sessions,
            },
            f"{name}_nw_t_lag20": {
                "value": stat.nw_t_lag_20,
                "unit": "t",
                "n_obs": summary.sessions,
            },
        }
    metrics["gross_over_cost"] = {
        "value": summary.gross_over_cost,
        "unit": "ratio",
        "n_obs": summary.trades,
    }
    metrics["validation_mde_bp_per_trade"] = {
        "value": summary.validation.validation_mde_bp_per_trade,
        "unit": "yield_bp_per_trade",
        "n_obs": summary.sessions,
    }
    return metrics


def _trials(
    all_stats: dict[str, dict[str, Summary]], delay: dict[str, Summary], code: str
) -> list[dict[str, object]]:
    return [
        {
            "candidate_id": f"ICS-1/{key}",
            "run_id": RUN_ID,
            "sample": "development",
            "window": window,
            "metric": "gross_mean_bp_per_trade",
            "value": stats.gross.mean_bp_per_trade,
            "unit": "yield_bp_per_trade",
            "n_obs": stats.trades,
            "cost_id": "desk-v1" if key == "S4/legged_desk" else "ics-v1",
            "code": code,
            "status": "ok" if stats.trades else "failed",
            "note": (
                "OHLC trade-through using last-trade touch proxy."
                if key == "S3/passive"
                else "L0 batch 11 rule or registered variant on this development window."
            ),
            "metrics": {
                **_payload_metrics(stats),
                **(
                    {
                        f"lag2_{metric}": fields
                        for metric, fields in _payload_metrics(delay[window]).items()
                    }
                    if key == H1.key
                    else {}
                ),
            },
        }
        for key, windows in all_stats.items()
        for window, stats in windows.items()
    ]


def _study(path: Path, output: Path) -> None:
    manifest_file = path / "MANIFEST.json"
    manifest = json.loads(manifest_file.read_text())
    if manifest.get("span") != [START.isoformat(), STOP.isoformat()]:
        msg = "ICS-1 expects the frozen l0b11 development-only manifest"
        raise ValueError(msg)
    rolls = pd.read_parquet(path / "rolls.parquet")
    rolls = rolls.assign(session_date=pd.to_datetime(rolls["session_date"]).dt.date)
    if not rolls["session_date"].between(START, STOP, inclusive="left").all():
        msg = "Unexpected session dates in the development-only roll map"
        raise ValueError(msg)
    sessions = _sessions(path, rolls)
    roots = sorted({r for p in PAIRS for r in (p.short, p.long)})
    outright = {root: _outright(path, root, rolls, sessions.days) for root in roots}
    loaded = {pair.root: _load_spread(path, pair, outright, sessions) for pair in PAIRS}
    tapes = {r: loaded[r][0] for r in PRIMARY_ROOTS}
    factors = {r: _signal(t) for r, t in tapes.items()}
    desk = desk_cost.load(path / "desk_cost.toml")
    rates = {
        r: desk[t.pair.short].round_trip_bp(desk_cost.DECISION_K)
        + desk[t.pair.long].round_trip_bp(desk_cost.DECISION_K)
        for r, t in tapes.items()
    }
    variants = (H1, *SECONDARIES, DELAY)
    fills = {
        v.key: {r: _simulate(t, factors[r], sessions, v, rates[r]) for r, t in tapes.items()}
        for v in variants
    }
    _write_results(output, manifest_file, sessions, outright, loaded, factors=factors, fills=fills)


def _write_results(
    output: Path,
    manifest: Path,
    sessions: Sessions,
    outright: dict[str, Outright],
    loaded: dict[str, tuple[Tape, dict[str, object]]],
    *,
    factors: dict[str, Signal],
    fills: dict[str, dict[str, Fills]],
) -> None:
    years = _report_dates(sessions.days)
    windows = _window_masks(years)
    pooled = {key: _pool(list(leg_fills.values())) for key, leg_fills in fills.items()}
    by_spread = {
        key: {root: _window_stats(f, windows) for root, f in leg_fills.items()}
        for key, leg_fills in fills.items()
    }
    stats = {key: _window_stats(f, windows) for key, f in pooled.items() if key != DELAY.key}
    h1 = pooled[H1.key].trades
    trial_stats = {
        H1.key: stats[H1.key],
        **{f"H1/{r.lower()}": by_spread[H1.key][r] for r in PRIMARY_ROOTS},
        **{v.key: stats[v.key] for v in SECONDARIES},
    }
    gates = _gate(stats[H1.key])
    infer = _holm([stats[v.key]["development"] for v in SECONDARIES])
    pc2 = _pc2_loadings(outright, sessions)
    tapes = {r: loaded[r][0] for r in PRIMARY_ROOTS}
    impulse = _impulse_path(h1, tapes, sessions, windows)
    delay = _window_stats(pooled[DELAY.key], windows)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    result = {
        "study": "ICS-1",
        "run_id": RUN_ID,
        "code": code,
        "manifest_sha256": hashlib.sha256(manifest.read_bytes()).hexdigest(),
        "development_dates": [START.isoformat(), (STOP - pd.Timedelta(days=1)).isoformat()],
        "fixed_dv01_per_order_usd": DOLLARS_PER_BP,
        "decision_cost_id": "ics-v1",
        "gate": gates,
        "pass_to_l1": all(gates.values()),
        "coverage": {r: info for r, (_, info) in loaded.items()},
        "calendars": {
            **_data_calendar_audit(outright, sessions, tapes),
            "ten_am_release_calendar": "10:00-10:10 blocked every session (calendar absent)",
            "validation_projection_sessions": VALIDATION_SESSIONS,
            "later_regimes": {
                "2019-21": "outside extract",
                "2022-23": "outside extract",
                "2024-26": "outside extract",
            },
        },
        "causality": {
            "decision_cells_compared_after_suffix_corruption": sum(
                v.z.size for v in factors.values()
            ),
            "decision_thresholds_checked": [1.5, 2, 2.5],
            "front_and_tick_suffix_checks": len(loaded),
            "normalizer_date_suffix_checks": len(sessions.days) * len(factors),
            "library_assert_causal_on_order_features": "passed",
            "synthetic_fill_boundaries_and_cost_reconciliation": "passed",
        },
        "variants": {
            key: {w: asdict(s) for w, s in reports.items()} for key, reports in stats.items()
        },
        "by_spread": {
            key: {r: {w: asdict(s) for w, s in report.items()} for r, report in by_root.items()}
            for key, by_root in by_spread.items()
            if key != DELAY.key
        },
        "secondary_holm": {
            variant.key: {"p_one_sided": p, "p_holm": adj}
            for variant, (p, adj) in zip(SECONDARIES, infer, strict=True)
        },
        "execution": {
            key: {
                "pooled": _execution(pooled[key]),
                "by_spread": {r: _execution(f) for r, f in leg_fills.items()},
            }
            for key, leg_fills in fills.items()
        },
        "h1_entry_one_minute_later": {
            "pooled": {w: asdict(s) for w, s in delay.items()},
            "by_spread": {r: asdict(s["development"]) for r, s in by_spread[DELAY.key].items()},
        },
        "h1_concentration": {
            "pooled": _concentration(h1, years),
            **{r: _concentration(f.trades, years) for r, f in fills[H1.key].items()},
        },
        "h1_exposure": {
            "pooled": _exposure(h1, outright, pc2, windows["development"]),
            **{
                r: _exposure(f.trades, outright, pc2, windows["development"])
                for r, f in fills[H1.key].items()
            },
        },
        "h1_fill_reconciliation": {
            r: _fill_reconciliation(f.trades, tapes[r]) for r, f in fills[H1.key].items()
        },
        "h1_impulse": impulse,
    }
    (output / "results.json").write_text(json.dumps(result, indent=2, allow_nan=False) + "\n")
    with (output / "trials.jsonl").open("w", encoding="utf-8") as stream:
        for row in _trials(trial_stats, delay, code):
            stream.write(json.dumps(row, allow_nan=False) + "\n")
    _plot_impulse(output / "impulse.png", impulse)


def _assert_causal_fixture() -> None:
    """Exercise the same snapshot, 20-session normalizer and order-side code on corruptible data."""
    dates = pd.date_range("2017-11-01", periods=25, freq="B", tz=ta_bars.NY)
    index = pd.DatetimeIndex(
        [day + pd.Timedelta(minutes=int(clock)) for day in dates for clock in CLOCKS[:145]]
    ).tz_convert("UTC")
    rng = np.random.default_rng(32)
    short = np.full(len(index), 110.0)
    fixture = pd.DataFrame(
        {
            "quote": rng.normal(size=len(index)) / 50,
            "short": short,
            "long": short + 10,
            "volume": 5.0,
        },
        index=index,
    )
    n = len(dates)
    matches = np.ones(n, dtype=bool)
    clocks = CLOCKS[60:145]

    def order_features(frame: pd.DataFrame) -> pd.DataFrame:
        values = frame.reindex(index)
        dense = values.to_numpy(dtype=float).reshape(n, 145, 4)
        snapshot = _snapshot(
            PAIRS[0],
            (dense[..., 0], dense[..., 1], dense[..., 2]),
            np.full(n, 3),
            np.full(n, 2),
            (matches, matches),
            clocks=clocks,
        )
        moves = snapshot[0]
        sd = np.stack([_prior_sigma(moves, day) for day in range(n)])
        z = _scores(moves, sd)
        side = _decision_side(z, np.nan_to_num(dense[:, clocks - FIRST, 3]).astype(np.int64), 2.0)
        shape = (n, 145)
        z_out, side_out = np.full(shape, np.nan), np.zeros(shape, dtype=np.int64)
        z_out[:, clocks - FIRST] = z
        side_out[:, clocks - FIRST] = side
        return pd.DataFrame({"z": z_out.ravel(), "side": side_out.ravel()}, index=index).loc[
            frame.index
        ]

    assert_causal(order_features, fixture, seed=25, cut_points=17)


def _assert_timing_fixture() -> None:
    """Check actual filled trade accounting, hard close, next-bar timing and passive ties."""
    curve = np.zeros((1, len(CLOCKS)))
    low = curve.copy()
    high = curve.copy()
    volume = np.full_like(curve, 20, dtype=np.int64)
    cutoff = LAST_DECISION - FIRST
    curve[0, cutoff + 1] = 0.02
    curve[0, FLAT - FIRST] = -0.03
    curve[0, FLAT - FIRST + 1] = 50.0
    # Close time 15:00 corresponds to the bar starting at 14:59.
    shape = (1, len(DECISION_CLOCKS))
    z = np.zeros(shape)
    z[0, -1] = 2.1
    out = Outright(
        maturity=np.array(["H7"]),
        close=np.full_like(curve, 125),
        tick_points=np.array([1 / 64]),
    )
    tape = Tape(
        pair=PAIRS[0],
        q_short=np.array([3], dtype=np.int64),
        q_long=np.array([2], dtype=np.int64),
        short=out,
        long=out,
        short_matches=np.array([True]),
        long_matches=np.array([True]),
        tick_points=np.array([1 / 128]),
        close=curve,
        high=high,
        low=low,
        volume=volume,
    )
    signal = Signal(
        z=z,
        bp_per_point=np.full(shape, 20.0),
        packs=np.full(shape, 20.0),
        short_weight=np.full(shape, 1.1),
        long_price=np.full(shape, 125.0),
        short_price=np.full(shape, 125.0),
    )
    session = Sessions(
        days=(date(2017, 1, 4),),
        flat=np.array([FLAT]),
        end=np.array([LAST]),
        blocked=np.zeros_like(curve, dtype=bool),
    )
    filled = _simulate(tape, signal, session, H1, 0.15)
    row = filled.trades.iloc[0]
    assert row["side"] == -1
    assert row["entry"] == 896
    assert row["exit"] == FLAT
    assert math.isclose(float(row["gross_bp"]), 1.0)
    assert math.isclose(float(row["rt_bp"]), 718.75 / DOLLARS_PER_BP)
    assert math.isclose(float(row["rt_bp"]), float(row["stress_rt_bp"]))
    fixture_order = Order(
        day=0, column=len(DECISION_CLOCKS) - 1, side=-1, minute=896, deadline=FLAT
    )
    passive = SECONDARIES[4]
    assert _submit(tape, fixture_order, passive)[1] == "passive_no_through"
    high[0, 896 - FIRST] = 1 / 128
    assert _submit(tape, fixture_order, passive) == (0.0, "")
    volume[0, 896 - FIRST] = 1
    assert _simulate(tape, signal, session, H1, 0.15).missing_entry_print_or_volume == 1
    session.blocked[0, 896 - FIRST] = True
    assert _simulate(tape, signal, session, H1, 0.15).attempted == 0


def main() -> None:
    """Run the known answers, development study and aggregate-only export."""
    _assert_causal_fixture()
    _assert_timing_fixture()
    path = os.environ.get("USTALPHA_DATA_DIR")
    if path is None:
        msg = "USTALPHA_DATA_DIR must point to data/studies/l0b11"
        raise ValueError(msg)
    _study(Path(path), Path(__file__).resolve().parent)


if __name__ == "__main__":
    main()
