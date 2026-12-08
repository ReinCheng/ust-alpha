"""Development-bounded futures clock profiles and continuous same-contract marks."""

import csv
from collections.abc import Mapping, Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Final, cast

import pandas as pd

from ustalpha.cashrv.windows import (
    EARLY_CLOSES,
    NY,
    check_dates,
    market_closures,
    ny_clock,
    resolve_range,
)
from ustalpha.config import DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.frames import utc_frame
from ustalpha.data.gsw import GSW_PATH, PUBLICATION_LAG_WEEKDAYS
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.marks import held_contract_returns

CTD_YEARS: Final = {
    "ZT": 21 / 12,
    "ZF": 50 / 12,
    "ZN": 78 / 12,
    "TN": 113 / 12,
    "ZB": 180 / 12,
    "UB": 300 / 12,
}
_FRONT: Final = """
SELECT session_date, instrument_id, symbol, ts, close AS mark_px
FROM read_parquet($paths, hive_partitioning = false)
WHERE session_date BETWEEN $lo AND $hi
  AND CAST(timezone('America/New_York', ts) AS TIME) BETWEEN $first AND $last
QUALIFY row_number() OVER (PARTITION BY session_date ORDER BY ts DESC) = 1
ORDER BY session_date
"""
_NEXT: Final = """
SELECT n.session_date, n.instrument_id, n.symbol, n.ts_event AS ts, n.close AS mark_px
FROM read_parquet($paths, hive_partitioning = false) n
JOIN wanted_rolls w USING (session_date, instrument_id, symbol)
WHERE n.session_date BETWEEN $lo AND $hi
  AND CAST(timezone('America/New_York', n.ts_event) AS TIME) BETWEEN $first AND $last
QUALIFY row_number() OVER (
    PARTITION BY n.session_date, n.instrument_id, n.symbol ORDER BY n.ts_event DESC
) = 1
"""
_PROFILE: Final = """
SELECT ts, instrument_id, close
FROM read_parquet($paths, hive_partitioning = false)
WHERE session_date BETWEEN $lo AND $hi AND ts >= $start_at AND ts < $end_at
ORDER BY ts
"""
_SCHEDULE: Final = """
SELECT DISTINCT session_date, instrument_id, symbol
FROM read_parquet($paths, hive_partitioning = false)
WHERE session_date BETWEEN $lo AND $hi
ORDER BY session_date
"""


def _year_parts(root: Path, lo: date, hi: date) -> list[str]:
    paths = [
        str(path)
        for year in range(lo.year, hi.year + 1)
        for path in sorted((root / f"year={year}").glob("*.parquet"))
    ]
    if not paths:
        msg = f"No local parquet partitions for {root.name} in {lo}..{hi}"
        raise FileNotFoundError(msg)
    return paths


def _panel(root: str) -> Path:
    version = store.latest_version("rates_1m", DATA_DIR)
    if version is None or root not in CTD_YEARS:
        msg = f"Missing or unsupported Treasury futures panel for {root}"
        raise ValueError(msg)
    return DATA_DIR / "panels" / "rates_1m" / version / f"root={root}"


def read_profile_bars(root: str, *, sample: str) -> pd.DataFrame:
    """Read one root's development minute closes and bar-start UTC timestamps."""
    lo, hi = resolve_range(sample)
    start, end = ny_clock([lo, hi + timedelta(days=1)], 0)
    with connect_utc() as con:
        result: pd.DataFrame = utc_frame(
            con.execute(
                _PROFILE,
                {
                    "paths": _year_parts(_panel(root), lo, hi),
                    "lo": lo,
                    "hi": hi,
                    "start_at": start,
                    "end_at": end,
                },
            ).df()
        )
    return result


def _published_par_curve(start: date, end: date) -> pd.DataFrame:
    # Prior GSW observations supply only the initial, already published reference state.
    cols = [f"SVENPY{i:02d}" for i in range(1, 31)]
    first = start - timedelta(days=45)
    weekday = pd.offsets.BDay().rollback(pd.Timestamp(end))
    last = (weekday - pd.offsets.BDay(PUBLICATION_LAG_WEEKDAYS)).date()
    with GSW_PATH.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.reader(source)
        header = next(row for row in rows if row and row[0].strip().upper() == "DATE")
        labels = [item.strip().upper() for item in header]
        positions = [labels.index(column) for column in cols]
        values = []
        for row in rows:
            day = date.fromisoformat(row[0])
            if day > last:
                break
            if day >= first:
                values.append((day, *(row[i].strip() for i in positions)))
            if day == last:
                break
    frame = pd.DataFrame(values, columns=["date", *cols])
    publication = pd.to_datetime(frame["date"], utc=True) + pd.offsets.BDay(
        PUBLICATION_LAG_WEEKDAYS
    )
    par = frame[cols].apply(pd.to_numeric, errors="coerce")
    out: pd.DataFrame = par.assign(date=publication).loc[
        publication.le(pd.Timestamp(end, tz="UTC"))
    ]
    return out


def _clock_marks(root: str, lo: date, hi: date, *, morning: bool, sample: str) -> pd.DataFrame:
    span = ("11:29:00", "11:29:00") if morning else ("14:59:00", "15:29:00")
    args = {"lo": lo, "hi": hi, "first": span[0], "last": span[1]}
    with connect_utc() as con:
        paths = _year_parts(_panel(root), lo, hi)
        front = utc_frame(con.execute(_FRONT, {**args, "paths": paths}).df())
        if front.empty:
            msg = f"No eligible minute marks for {root}"
            raise ValueError(msg)
        check_dates(pd.DatetimeIndex(front["session_date"]).date, sample)
        schedule = (
            front if morning else con.execute(_SCHEDULE, {"lo": lo, "hi": hi, "paths": paths}).df()
        )
        next_id = schedule["instrument_id"].shift(-1)
        roll = next_id.notna() & next_id.ne(schedule["instrument_id"])
        rolls = schedule.loc[roll, ["session_date", "instrument_id", "symbol"]].assign(
            next_day=schedule["session_date"].shift(-1).loc[roll],
            next_id=next_id.loc[roll].astype(int),
            next_symbol=schedule["symbol"].shift(-1).loc[roll],
        )
        if not morning:
            closed = market_closures(sample) | EARLY_CLOSES
            available = set(pd.DatetimeIndex(front["session_date"]).date)
            dates = pd.DatetimeIndex(schedule["session_date"])
            full = dates[[day not in closed for day in dates.date]]
            if sample == "development":
                # Audited rule: a roll on an unmarked closure moves back to the last full session.
                rolls = rolls.assign(
                    session_date=[
                        full[full < day][-1] if day.date() in closed - available else day
                        for day in pd.DatetimeIndex(rolls["session_date"])
                    ]
                )
            else:
                # Later samples: an unmarked closure after the roll defers the joint close to the
                # next full session (e.g. Thanksgiving followed by an early close).
                rolls = rolls.assign(
                    next_day=[
                        full[full > day][0] if day.date() in closed - available else day
                        for day in pd.DatetimeIndex(rolls["next_day"])
                    ]
                )
        empty_index = pd.MultiIndex.from_arrays([[], []])
        other = pd.Series(dtype=float, index=empty_index)
        if not rolls.empty:
            keys = ["session_date", "instrument_id", "symbol"]
            initial = rolls[["session_date", "next_id", "next_symbol"]].set_axis(keys, axis=1)
            deferred = [
                rolls[["next_day", "instrument_id", "symbol"]].set_axis(keys, axis=1),
                rolls[["next_day", "next_id", "next_symbol"]].set_axis(keys, axis=1),
            ]
            wanted = initial if morning else pd.concat([initial, *deferred]).drop_duplicates()
            con.register("wanted_rolls", wanted)
            norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
            table = utc_frame(con.execute(_NEXT, {**args, "paths": _year_parts(norm, lo, hi)}).df())
            front, other = _roll_marks(front, rolls, table, morning=morning, root=root)
        labelled = front.assign(
            session_date=pd.DatetimeIndex(front["session_date"]).date,
            mark_at=front["ts"] + pd.Timedelta(minutes=1),
        )
    out = held_contract_returns(labelled, other)
    if not morning and out.loc[out["roll_out"], "next_px"].isna().any():
        msg = f"{root} is missing a required second contract mark on a roll session"
        raise ValueError(msg)
    return out


def _roll_marks(
    front: pd.DataFrame,
    rolls: pd.DataFrame,
    other: pd.DataFrame,
    *,
    morning: bool,
    root: str,
) -> tuple[pd.DataFrame, pd.Series]:
    by_day = front.assign(session_date=pd.DatetimeIndex(front["session_date"]).date).set_index(
        "session_date"
    )
    priced = other.assign(session_date=pd.DatetimeIndex(other["session_date"]).date).set_index(
        ["session_date", "instrument_id"]
    )
    dated = rolls.assign(
        session_date=pd.DatetimeIndex(rolls["session_date"]).date,
        next_day=pd.DatetimeIndex(rolls["next_day"]).date,
    )
    incoming: dict[tuple[date, int], float] = {}
    for trade in dated.itertuples(index=False):
        day = cast("date", trade.session_date)
        next_day = cast("date", trade.next_day)
        next_id = cast("int", trade.next_id)
        old_id = cast("int", trade.instrument_id)
        original = (day, next_id)
        if day in by_day.index and original in priced.index:
            incoming[original] = cast("float", priced.loc[original, "mark_px"])
            continue
        if morning:
            continue
        old, new = (next_day, old_id), (next_day, next_id)
        if next_day not in by_day.index or old not in priced.index or new not in priced.index:
            msg = f"{root} has no jointly marked roll close from {day}"
            raise ValueError(msg)
        values: dict[str, int | str | pd.Timestamp | float] = {
            "instrument_id": old_id,
            "symbol": cast("str", trade.symbol),
            "ts": cast("pd.Timestamp", priced.loc[old, "ts"]),
            "mark_px": cast("float", priced.loc[old, "mark_px"]),
        }
        selected = by_day.index == next_day
        for col, value in values.items():
            by_day.loc[selected, col] = value
        incoming[new] = cast("float", priced.loc[new, "mark_px"])
    index = (
        pd.MultiIndex.from_tuples(list(incoming))
        if incoming
        else pd.MultiIndex.from_arrays([[], []])
    )
    return by_day.reset_index(), pd.Series(list(incoming.values()), index=index, dtype=float)


def read_futures_marks(
    *, sample: str, morning: bool = False, roots: Sequence[str] = tuple(CTD_YEARS)
) -> dict[str, pd.DataFrame]:
    """Read 11:30 or last 15:00-15:30 New York futures closes in points and DV01 in price bp."""
    lo, hi = resolve_range(sample)
    curve = _published_par_curve(lo, hi)
    results = {}
    for root in roots:
        marks = _clock_marks(root, lo, hi, morning=morning, sample=sample)
        days = pd.DatetimeIndex(marks["session_date"], tz="UTC")
        dv01 = futures_dv01_bp_series(root, days + pd.Timedelta(days=1), curve=curve)
        results[root] = marks.assign(dv01_bp=dv01.to_numpy()).set_index("session_date")
    return results


def morning_moves(marks: Mapping[str, pd.DataFrame], sessions: Sequence[date]) -> pd.DataFrame:
    """Absolute 11:30 same-contract moves in yield bp between adjacent survey dates."""
    calendar = pd.Index(list(sessions), name="date")
    previous_day = calendar.to_series().shift(1)
    frames = []
    for root, source in marks.items():
        starts = pd.DatetimeIndex(source["mark_at"]).tz_convert(NY)
        if not ((starts.hour == 11) & (starts.minute == 30)).all():
            msg = "Stale quote checks require completed 11:30 New York marks"
            raise ValueError(msg)
        moves = 100 * (source["mark_px"] - source["prev_px"]).abs() / source["dv01_bp"].shift(1)
        consecutive = source.index.to_series().shift(1).reindex(calendar).eq(previous_day)
        frames.append(
            moves.reindex(calendar)
            .where(consecutive)
            .rename("future_move_bp")
            .reset_index()
            .assign(root=root)
        )
    return pd.concat(frames, ignore_index=True)
