"""L0 batch 42 screen A (Claude): CLOCKWF-1, a walk-forward book over public clocks.

Binding: ``research/signals/L0/batch_2026-12-09_b42_breadth.md`` and the card's "Exact rule" in
``research/ideas/round42_2026-12-09/SCOUT_BREADTH.md`` (card 1), with the numbered rulings in
``REPORT.md`` next to this file (written before any return was computed). Run from the worktree
root::

    uv run --locked python research/signals/L0/claude/b42a/run_b42a.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only, no price level, no
desk-cost parameter. Nothing dated 2025-01-01 or later is read (``LOADED_MAX``, tested); the card's
post-pass 2025-2026 read is not part of this screen.

Units: P&L in yield bp (rate bp for the SOFR/Eurodollar pack) per USD 3k DV01 unit; a book's
daily P&L is the sum over its cells of units x window return, minus netted order costs.
"""

import argparse
import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen import marks as mk
from ustalpha.screen.verdict import newey_west_t

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Row = dict[str, Any]

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261209"
COST_ID: Final = "desk-v1+tick-v1"
NOTE: Final = "L0 batch 42 screen A (Claude); rulings in L0/claude/b42a/REPORT.md"
SEAL: Final = date(2025, 1, 1)
LAST_DAY: Final = date(2024, 12, 31)
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, int]]] = {
    "development": (2013, 2018),
    "validation": (2019, 2024),
}
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
PACK: Final = "RED"
LEGS: Final = (*ROOTS, PACK)
INSTRUMENTS: Final[dict[str, dict[str, float]]] = {
    **{r: {r: 1.0} for r in ROOTS},
    "ZT/ZF": {"ZT": 1.0, "ZF": -1.0},
    "ZF/ZN": {"ZF": 1.0, "ZN": -1.0},
    "ZN/ZB": {"ZN": 1.0, "ZB": -1.0},
    "ZB/UB": {"ZB": 1.0, "UB": -1.0},
    "ZT/ZN": {"ZT": 1.0, "ZN": -1.0},
    PACK: {PACK: 1.0},
}
WINDOWS: Final = ("W1", "W2", "W3", "W4")
CLOCKS: Final = (
    "month_end",
    "quarter_end",
    "mid_month_15th",
    "fomc_statement",
    "fomc_minutes",
    "nfp",
    "cpi",
    "ppi",
    "eci_import",
    "ism_mfg",
    "ism_svc",
    "cb_confidence",
    "auction_2y",
    "auction_3y",
    "auction_5y",
    "auction_7y",
    "auction_10y",
    "auction_20y",
    "auction_30y",
    "auction_tips",
    "refunding_statement",
)
MONTH_END_CLOCKS: Final = frozenset({"month_end", "quarter_end"})  # ruling 9: ex-month-end book
MARK_MIN: Final = 15 * 60  # 15:00 New York mark, minute of day
LOOKBACK_MIN: Final = 30  # an intraday price is the last trade within 30 minutes
MIN_TRAIN: Final = 30
T_MIN: Final = 2.5
NW_LAG: Final = 10  # ustalpha.screen.verdict default
ANNUAL: Final = 252.0
BUYBACK_FROM: Final = date(2024, 5, 1)
N_PLACEBO: Final = 200
SEED: Final = 20261209
MINUTES_SINCE_2005: Final = 14 * 60  # FOMC minutes are released at 14:00 New York (ruling 4)
AUCTION_TERMS: Final[dict[str, str]] = {
    "2-Year": "auction_2y",
    "3-Year": "auction_3y",
    "5-Year": "auction_5y",
    "7-Year": "auction_7y",
    "10-Year": "auction_10y",
    "20-Year": "auction_20y",
    "30-Year": "auction_30y",
}
BLS_CLOCK: Final = {
    "empsit": "nfp",
    "cpi": "cpi",
    "ppi": "ppi",
    "eci": "eci_import",
    "ximpim": "eci_import",
}
TEN_CLOCK: Final = {"ism_mfg": "ism_mfg", "ism_svc": "ism_svc", "cb_conf": "cb_confidence"}

LOADED_MAX: list[date] = []  # latest date of every dataset loaded (seal evidence; tested)


def note_loaded(days: Iterable[date], what: str) -> None:
    """Record the latest date a reader returned and refuse anything in the sealed holdout."""
    vals = list(days)
    if not vals:
        msg = f"{what}: no rows loaded"
        raise ValueError(msg)
    latest = max(vals)
    if latest >= SEAL:
        msg = f"{what} loaded a row dated {latest} (sealed from {SEAL})"
        raise ValueError(msg)
    LOADED_MAX.append(latest)


def hhmm(text: str) -> int:
    """Minute of day of '08:30', '13:00' or '01:00 PM' (New York)."""
    t = text.strip().upper()
    pm = t.endswith("PM")
    am = t.endswith("AM")
    hh, mm = (int(x) for x in t.removesuffix("PM").removesuffix("AM").strip().split(":"))
    if pm and hh != 12:
        hh += 12
    if am and hh == 12:
        hh = 0
    return hh * 60 + mm


# ------------------------------------------------------------------ market data


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One tradable leg on the common session calendar (index k = session)."""

    ret: FloatArray  # long return of +1 unit from mark k-1 to mark k (bp); NaN if unknown
    roll_f: FloatArray  # share of the position rolled at mark k (Treasury 0/1, pack reform share)
    c_mark: FloatArray  # cost of one order of one unit at mark k (bp; private, never written)
    c_intra: FloatArray  # cost of one intraday order of one unit on session k (bp)
    before: Mapping[int, FloatArray]  # minute M -> long return mark k-1 -> minute M of session k
    after: Mapping[int, FloatArray]  # minute M -> long return minute M+1 of session k -> mark k
    cum: FloatArray = field(init=False)
    bad: IntArray = field(init=False)

    def __post_init__(self) -> None:
        ok = np.isfinite(self.ret)
        object.__setattr__(self, "cum", np.cumsum(np.where(ok, self.ret, 0.0)))
        object.__setattr__(self, "bad", np.cumsum(~ok).astype(np.int64))

    def seg(self, a: IntArray, b: IntArray) -> FloatArray:
        """Long return from mark a to mark b (a < b), NaN when any session in (a, b] is unknown."""
        n = len(self.ret)
        ok = (a >= 0) & (b < n) & (a < b)
        aa, bb = np.clip(a, 0, n - 1), np.clip(b, 0, n - 1)
        ok &= self.bad[bb] == self.bad[aa]
        return np.where(ok, self.cum[bb] - self.cum[aa], np.nan)


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Common session calendar and its legs."""

    sessions: tuple[date, ...]
    legs: Mapping[str, Leg]
    buyback: BoolArray  # OPS-1 footprint: Treasury buyback days from 2024-05-01

    @property
    def index(self) -> dict[date, int]:
        """Session date -> calendar index."""
        return {d: i for i, d in enumerate(self.sessions)}


def align(
    leg_dates: Sequence[date], values: Mapping[str, npt.ArrayLike], sessions: Sequence[date]
) -> dict[str, FloatArray]:
    """Put a leg's per-row arrays on the calendar; ``ret`` is NaN after an off-calendar row.

    A leg row dated between two calendar sessions would make the calendar return span two rows;
    such sessions get ``ret`` NaN (ruling 7), so no window crosses them.
    """
    pos = {d: i for i, d in enumerate(sessions)}
    n = len(sessions)
    out = {k: np.full(n, np.nan) for k in values}
    cal = np.array(sessions, dtype="datetime64[D]")
    for j, d in enumerate(leg_dates):
        i = pos.get(d)
        if i is None:
            nxt = int(np.searchsorted(cal, np.datetime64(d), side="right"))
            if nxt < n:
                out["ret"][nxt] = np.nan
                out.setdefault("_poison", np.zeros(n))[nxt] = 1.0
            continue
        for k, v in values.items():
            out[k][i] = float(np.asarray(v)[j])
    if "_poison" in out:
        out["ret"] = np.where(out.pop("_poison") > 0, np.nan, out["ret"])
    return out


def _bars(
    paths: Sequence[str], minutes: Sequence[int], ids: Sequence[int] | None = None
) -> pd.DataFrame:
    """Closes of one-minute bars at the given New York minutes of day (bar start), same session."""
    id_sql = "" if ids is None else f"AND instrument_id IN ({','.join(str(int(i)) for i in ids)})"
    mins = ",".join(str(int(m)) for m in sorted(set(minutes)))
    ts = "ts"
    sql = f"""
        SELECT session_date, instrument_id, minute, arg_max(close, {ts}) AS close FROM (
            SELECT CAST(session_date AS DATE) AS session_date, instrument_id, close, {ts},
                hour(timezone('America/New_York', {ts})) * 60
                    + minute(timezone('America/New_York', {ts})) AS minute
            FROM read_parquet($paths, hive_partitioning = true, union_by_name = true)
            WHERE CAST(session_date AS DATE) <= $last
                AND CAST(timezone('America/New_York', {ts}) AS DATE) = CAST(session_date AS DATE)
                {id_sql}
        ) WHERE minute IN ({mins})
        GROUP BY session_date, instrument_id, minute
    """
    with connect_utc() as con:
        out = con.execute(sql, {"paths": list(paths), "last": LAST_DAY}).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    note_loaded(out["session_date"], "minute bars")
    return out


def _norm_bars(paths: Sequence[str], minutes: Sequence[int], ids: Sequence[int]) -> pd.DataFrame:
    """Like ``_bars`` for ``norm/v1/ohlcv-1m`` files (timestamp column ``ts_event``)."""
    id_sql = ",".join(str(int(i)) for i in ids)
    mins = ",".join(str(int(m)) for m in sorted(set(minutes)))
    sql = f"""
        SELECT session_date, instrument_id, minute, arg_max(close, ts_event) AS close FROM (
            SELECT CAST(session_date AS DATE) AS session_date, instrument_id, close, ts_event,
                hour(timezone('America/New_York', ts_event)) * 60
                    + minute(timezone('America/New_York', ts_event)) AS minute
            FROM read_parquet($paths, union_by_name = true)
            WHERE CAST(session_date AS DATE) <= $last AND instrument_id IN ({id_sql})
                AND CAST(timezone('America/New_York', ts_event) AS DATE)
                    = CAST(session_date AS DATE)
        ) WHERE minute IN ({mins})
        GROUP BY session_date, instrument_id, minute
    """
    with connect_utc() as con:
        out = con.execute(sql, {"paths": list(paths), "last": LAST_DAY}).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    note_loaded(out["session_date"], "STIR minute bars")
    return out


def query_minutes(event_minutes: Iterable[int]) -> list[int]:
    """Bar-start minutes needed for prices at each event minute: [M - 30, M]."""
    return sorted({m for e in event_minutes for m in range(e - LOOKBACK_MIN, e + 1)})


def last_close(wide: pd.DataFrame, lo: int, hi: int) -> pd.Series:
    """Last close among bar-start minutes lo..hi (inclusive) per row; NaN if none."""
    cols = [c for c in wide.columns if lo <= int(c) <= hi]
    if not cols:
        return pd.Series(np.nan, index=wide.index)
    return wide[sorted(cols)].ffill(axis=1).iloc[:, -1]


def price_before(wide: pd.DataFrame, m: int) -> pd.Series:
    """Price at minute m (before the release): last close of bars starting m-30..m-1."""
    return last_close(wide, m - LOOKBACK_MIN, m - 1)


def price_after(wide: pd.DataFrame, m: int) -> pd.Series:
    """Price at minute m+1 (after the release minute): last close of bars starting m-30..m."""
    return last_close(wide, m - LOOKBACK_MIN, m)


def treasury_legs(sessions: Sequence[date], event_minutes: Sequence[int]) -> dict[str, Leg]:
    """Treasury legs from the screen harness marks plus panel minute bars at the event minutes."""
    tm = mk.treasury_marks(list(ROOTS), sample="recent")
    note_loaded(tm["session_date"], "treasury marks")
    version = "v2"
    costs = desk_cost.load()
    legs: dict[str, Leg] = {}
    qmin = query_minutes(event_minutes)
    for root in ROOTS:
        m = tm.loc[tm["root"].eq(root)].reset_index(drop=True)
        prev_dv01 = m["dv01_bp"].shift(1)
        panel = DATA_DIR / "panels" / "rates_1m" / version / f"root={root}"
        bars = _bars([str(panel / "**" / "*.parquet")], qmin)
        by_day = m.set_index("session_date")
        bars = bars.loc[bars["session_date"].isin(by_day.index)]
        held = by_day["instrument_id"].astype(np.int64)
        bars = bars.loc[
            bars["instrument_id"].astype(np.int64).to_numpy()
            == held.reindex(bars["session_date"]).to_numpy()
        ]
        wide = bars.pivot_table(
            index="session_date", columns="minute", values="close", aggfunc="first"
        ).reindex(by_day.index)
        values: dict[str, npt.ArrayLike] = {
            "ret": m["long_ret_bp"].to_numpy(dtype=float),
            "roll_f": m["roll_out"].to_numpy(dtype=float),
        }
        for e in sorted(set(event_minutes)):
            pb = price_before(wide, e).to_numpy(dtype=float)
            pa = price_after(wide, e).to_numpy(dtype=float)
            values[f"b{e}"] = (pb - m["prev_px"].to_numpy(dtype=float)) * (
                100.0 / prev_dv01.to_numpy(dtype=float)
            )
            values[f"a{e}"] = (m["mark_px"].to_numpy(dtype=float) - pa) * (
                100.0 / m["dv01_bp"].to_numpy(dtype=float)
            )
        a = align(list(m["session_date"]), values, sessions)
        c = costs[root].order_cost_bp(desk_cost.DECISION_K)
        legs[root] = Leg(
            ret=a["ret"],
            roll_f=np.nan_to_num(a["roll_f"]),
            c_mark=np.full(len(sessions), c),
            c_intra=np.full(len(sessions), c),
            before={e: a[f"b{e}"] for e in set(event_minutes)},
            after={e: a[f"a{e}"] for e in set(event_minutes)},
        )
    return legs


def pack_leg(sessions: Sequence[date], event_minutes: Sequence[int]) -> Leg:
    """SOFR/Eurodollar red pack (positions 5-8, harness ``stir_pack_marks``) with minute prices.

    Intraday prices are the minute closes of the legs held into the session (the previous pack
    row's legs) from ``norm/v1/ohlcv-1m`` GE or SR3, against those legs' settlement rates.
    """
    p = mk.stir_pack_marks((5, 8), sample="recent")
    note_loaded(p["trade_date"], "stir pack")
    ge = read_stir_strip("GE", date(2010, 1, 1), mk.STIR_SWITCH + timedelta(days=1))
    sr = read_stir_strip("SR3", date(2022, 1, 1), SEAL)
    strip = pd.concat([ge, sr], ignore_index=True)
    strip = strip.loc[strip["family"].eq("quarterly") & strip["rate_pct"].notna()]
    strip = strip.assign(trade_date=pd.to_datetime(strip["trade_date"]).dt.date)
    note_loaded(strip["trade_date"], "stir strip")
    rate = {
        (d, str(k)): float(r)
        for d, k, r in zip(
            strip["trade_date"], strip["contract_key"], strip["rate_pct"], strict=True
        )
    }
    key_id = dict(
        zip(
            strip["contract_key"].astype(str), strip["instrument_id"].astype(np.int64), strict=False
        )
    )
    p = p.assign(trade_date=pd.to_datetime(p["trade_date"]).dt.date).reset_index(drop=True)
    held = [None, *list(p["legs"].str.split(","))[:-1]]
    prev_day = [None, *list(p["trade_date"])[:-1]]
    trade_days = list(p["trade_date"])
    ids = sorted({key_id[k] for legs in p["legs"].str.split(",") for k in legs})
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
    files = [
        str(f)
        for root in ("GE", "SR3")
        for y in range(2010, LAST_DAY.year + 1)
        for f in sorted((norm / f"root={root}" / f"year={y}").glob("*.parquet"))
    ]
    bars = _norm_bars(files, query_minutes(event_minutes), ids)
    wide = bars.pivot_table(
        index=["session_date", "instrument_id"], columns="minute", values="close", aggfunc="first"
    )
    values: dict[str, npt.ArrayLike] = {
        "ret": p["long_ret_bp"].to_numpy(dtype=float),
        "roll_f": p["reform_fraction"].to_numpy(dtype=float),
        "c": np.asarray(mk.stir_order_cost_bp(p["tick_bp"].to_numpy(dtype=float)), dtype=float),
    }
    n = len(p)
    for e in sorted(set(event_minutes)):
        pb_all = price_before(wide, e)
        pa_all = price_after(wide, e)
        bvals, avals = np.full(n, np.nan), np.full(n, np.nan)
        for i in range(1, n):
            legs_in, d0, d = held[i], prev_day[i], trade_days[i]
            if legs_in is None or d0 is None:
                continue
            r0 = np.array([rate.get((d0, k), np.nan) for k in legs_in])
            r1 = np.array([rate.get((d, k), np.nan) for k in legs_in])
            keys = [(d, key_id[k]) for k in legs_in]
            pb = np.array([pb_all.get(k, np.nan) for k in keys], dtype=float)
            pa = np.array([pa_all.get(k, np.nan) for k in keys], dtype=float)
            # rate bp; long futures gain when rates fall
            bvals[i] = -float(np.mean((100.0 - pb) - r0)) / mk.INDEX_POINTS_PER_BP
            avals[i] = -float(np.mean(r1 - (100.0 - pa))) / mk.INDEX_POINTS_PER_BP
        values[f"b{e}"] = bvals
        values[f"a{e}"] = avals
    a = align(list(p["trade_date"]), values, sessions)
    c_mark = a["c"]
    c_intra = np.concatenate([[np.nan], c_mark[:-1]])  # legs held into session k
    return Leg(
        ret=a["ret"],
        roll_f=np.nan_to_num(a["roll_f"]),
        c_mark=c_mark,
        c_intra=c_intra,
        before={e: a[f"b{e}"] for e in set(event_minutes)},
        after={e: a[f"a{e}"] for e in set(event_minutes)},
    )


def calendar() -> tuple[date, ...]:
    """Common session calendar: sessions with a ZN 15:00 mark, 2010-06 .. 2024-12-31."""
    z = mk.treasury_marks(["ZN"], sample="recent")
    days = tuple(sorted(set(z["session_date"])))
    note_loaded(days, "calendar")
    return days


def buyback_days() -> frozenset[date]:
    """OPS-1 footprint: Treasury buyback operation days 2024-05-01 .. 2024-12-31 (ruling 8)."""
    b = pd.read_csv(DATA_DIR / "ops" / "tsy_buybacks.csv", comment="#")
    days = pd.to_datetime(b["operation_date"]).dt.date
    return frozenset(d for d in days if BUYBACK_FROM <= d <= LAST_DAY)


# ------------------------------------------------------------------ clocks


@dataclass(frozen=True, slots=True, kw_only=True)
class Events:
    """Event sessions of one clock: calendar index and New York minute (-1 = untimed)."""

    k: IntArray
    minute: IntArray

    def __post_init__(self) -> None:
        if len(self.k) != len(self.minute):
            msg = "k and minute must have equal length"
            raise ValueError(msg)


def clock_dates(sessions: Sequence[date]) -> dict[str, list[tuple[date, int]]]:
    """Raw (date, minute) lists of the 21 clocks from the calendar files (ruling 1-5)."""
    out: dict[str, list[tuple[date, int]]] = {c: [] for c in CLOCKS}
    cal = pd.Series(list(sessions))
    month = cal.map(lambda d: (d.year, d.month))
    for _, g in cal.groupby(month):
        last = g.iloc[-1]
        out["month_end"].append((last, -1))
        if last.month in {3, 6, 9, 12}:
            out["quarter_end"].append((last, -1))
    arr = np.array(sessions, dtype="datetime64[D]")
    y, m = sessions[0].year, sessions[0].month
    while date(y, m, 15) <= sessions[-1]:
        i = int(np.searchsorted(arr, np.datetime64(date(y, m, 15)), side="left"))
        if i < len(sessions) and sessions[i].month == m:
            out["mid_month_15th"].append((sessions[i], -1))
        y, m = (y + 1, 1) if m == 12 else (y, m + 1)
    ev = CONFIG_DIR / "events"
    cals = CONFIG_DIR / "calendars"
    bls = pd.read_csv(ev / "us_bls_0830_2009_2026.csv")
    for e, d, t in zip(bls["event"], bls["date"], bls["time_et"], strict=True):
        if e in BLS_CLOCK:
            out[BLS_CLOCK[e]].append((date.fromisoformat(d), hhmm(t)))
    ten = pd.read_csv(ev / "us_1000_rule_releases.csv")
    for e, d, t in zip(ten["event"], ten["date"], ten["time_et"], strict=True):
        if e in TEN_CLOCK:
            out[TEN_CLOCK[e]].append((date.fromisoformat(d), hhmm(t)))
    fe = pd.read_csv(cals / "fomc_events.csv")
    fe = fe.loc[fe["scheduled"].eq(1)]
    out["fomc_statement"] = [
        (date.fromisoformat(d), hhmm(t))
        for d, t in zip(fe["date"], fe["statement_et"], strict=True)
    ]
    fd = pd.read_csv(cals / "fomc_dates.csv")
    out["fomc_minutes"] = [
        (date.fromisoformat(d), MINUTES_SINCE_2005)
        for d in fd.loc[fd["kind"].eq("minutes"), "date"]
    ]
    au = pd.read_csv(cals / "treasury_auctions_notes_bonds.csv", dtype=str)
    au = au.loc[au["floating_rate"].eq("No")]
    for d, term, tips, t in zip(
        au["auction_date"],
        au["original_security_term"],
        au["inflation_index_security"],
        au["closing_time_comp"],
        strict=True,
    ):
        if tips == "Yes":
            out["auction_tips"].append((date.fromisoformat(d), hhmm(t)))
        elif term in AUCTION_TERMS:
            out[AUCTION_TERMS[term]].append((date.fromisoformat(d), hhmm(t)))
    rf = pd.read_csv(cals / "treasury_refunding.csv", dtype=str)
    for d, t in zip(rf["statement_date"], rf["statement_time_et"], strict=True):
        out["refunding_statement"].append(
            (date.fromisoformat(d), hhmm("09:00" if t == "NOT STATED" else t))  # ruling 5
        )
    return out


def clock_events(
    raw: Mapping[str, Sequence[tuple[date, int]]], sessions: Sequence[date]
) -> tuple[dict[str, Events], dict[str, int]]:
    """Map clock dates onto the calendar; dates that are not marked sessions are dropped."""
    pos = {d: i for i, d in enumerate(sessions)}
    events: dict[str, Events] = {}
    dropped: dict[str, int] = {}
    for c in CLOCKS:
        seen: dict[int, int] = {}
        lost = 0
        for d, mnt in sorted(raw[c]):
            if d < sessions[0] or d > sessions[-1]:
                continue
            i = pos.get(d)
            if i is None:
                lost += 1
                continue
            seen.setdefault(i, mnt)
        ks = np.array(sorted(seen), dtype=np.int64)
        events[c] = Events(k=ks, minute=np.array([seen[k] for k in ks], dtype=np.int64))
        dropped[c] = lost
    return events, dropped


# ------------------------------------------------------------------ event windows


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowData:
    """Per-event window of one clock and window type (arrays over events)."""

    k_start: IntArray
    m_start: IntArray
    k_end: IntArray
    m_end: IntArray
    gross: Mapping[str, FloatArray]  # leg -> long return of +1 unit over the window (bp)
    cost: Mapping[str, FloatArray]  # leg -> unnetted round trip of one unit incl. rolls (bp)
    pieces: Mapping[str, tuple[tuple[IntArray, FloatArray], ...]]  # leg -> (session, P&L) parts


def _gather(arr: FloatArray, k: IntArray) -> FloatArray:
    n = len(arr)
    ok = (k >= 0) & (k < n)
    return np.where(ok, arr[np.clip(k, 0, n - 1)], np.nan)


def _by_minute(table: Mapping[int, FloatArray], k: IntArray, minute: IntArray) -> FloatArray:
    out = np.full(len(k), np.nan)
    for mnt in np.unique(minute):
        if mnt < 0:
            continue
        sel = minute == mnt
        out[sel] = _gather(table[int(mnt)], k[sel])
    return out


def window_data(market: Market, ev: Events, w: str) -> WindowData:
    """Windows of every event of one clock (card: W1 D-3..D-1, W2 D-1..event, W3, W4 D..D+2).

    Marks are 15:00 New York; ``m_*`` are New York minutes of day (``MARK_MIN`` for a mark). A
    window ends no later than the session whose mark or minute closes it, so a W1 or W2 window
    always ends before the event.
    """
    k, mnt = ev.k, ev.minute
    timed = mnt >= 0
    n = len(k)
    mark = np.full(n, MARK_MIN, dtype=np.int64)
    gross: dict[str, FloatArray] = {}
    cost: dict[str, FloatArray] = {}
    pieces: dict[str, tuple[tuple[IntArray, FloatArray], ...]] = {}
    match w:
        case "W1":
            ks, ms, ke, me = k - 3, mark, k - 1, mark
            inside: tuple[IntArray, ...] = (k - 2,)
        case "W2":
            ks, ms, ke = k - 1, mark, k
            me = np.where(timed, mnt, MARK_MIN)
            inside = ()
        case "W3":
            ks, ms, ke, me = k, np.where(timed, mnt + 1, MARK_MIN), k, mark
            inside = ()
        case "W4":
            ks, ms, ke, me = k, mark, k + 2, mark
            inside = (k + 1,)
        case _:
            msg = f"unknown window {w}"
            raise ValueError(msg)
    for name, leg in market.legs.items():
        match w:
            case "W1" | "W4":
                g = leg.seg(ks, ke)
                ok = np.isfinite(g)
                parts = tuple((j, np.where(ok, _gather(leg.ret, j), 0.0)) for j in (ks + 1, ks + 2))
            case "W2":
                g = np.where(timed, _by_minute(leg.before, k, mnt), leg.seg(ks, ke))
                ok = np.isfinite(g)
                parts = ((k, np.where(ok, g, 0.0)),)
            case _:  # W3: untimed clocks have no W3 (ruling 3)
                g = np.where(timed, _by_minute(leg.after, k, mnt), np.nan)
                ok = np.isfinite(g)
                parts = ((k, np.where(ok, g, 0.0)),)
        c_in = np.where(ms == MARK_MIN, _gather(leg.c_mark, ks), _gather(leg.c_intra, ks))
        c_out = np.where(me == MARK_MIN, _gather(leg.c_mark, ke), _gather(leg.c_intra, ke))
        c = c_in + c_out
        for j in inside:
            c = c + 2.0 * _gather(leg.roll_f, j) * np.nan_to_num(_gather(leg.c_mark, j))
        g = np.where(np.isfinite(c), g, np.nan)
        gross[name], cost[name], pieces[name] = g, c, parts
    return WindowData(
        k_start=ks, m_start=ms, k_end=ke, m_end=me, gross=gross, cost=cost, pieces=pieces
    )


# ------------------------------------------------------------------ cells and walk-forward


@dataclass(frozen=True, slots=True, kw_only=True)
class Cell:
    """One clock x window x instrument cell: per-event gross and unnetted cost of one base unit."""

    clock: str
    window: str
    instrument: str
    gross: FloatArray
    cost: FloatArray
    valid: BoolArray
    event_year: IntArray  # year of the event date D
    end_day: npt.NDArray[np.datetime64]  # date of the window's closing session

    @property
    def name(self) -> str:
        """Cell label ``clock|window|instrument``."""
        return f"{self.clock}|{self.window}|{self.instrument}"


def build_cells(
    market: Market, clocks: Mapping[str, Events]
) -> tuple[list[Cell], dict[tuple[str, str], WindowData]]:
    """All cells of all clocks (21 x 4 x 12, less undefined W3 cells of untimed clocks)."""
    cal = np.array(market.sessions, dtype="datetime64[D]")
    years = np.array([d.year for d in market.sessions], dtype=np.int64)
    bb_cum = np.cumsum(market.buyback.astype(np.int64))
    cells: list[Cell] = []
    wins: dict[tuple[str, str], WindowData] = {}
    n_cal = len(cal)
    for c in CLOCKS:
        ev = clocks[c]
        for w in WINDOWS:
            if w == "W3" and not (ev.minute >= 0).any():
                continue
            wd = window_data(market, ev, w)
            wins[(c, w)] = wd
            inrange = (wd.k_start >= 0) & (wd.k_end < n_cal)
            ks = np.clip(wd.k_start, 0, n_cal - 1)
            ke = np.clip(wd.k_end, 0, n_cal - 1)
            touches = (bb_cum[ke] - np.where(ks > 0, bb_cum[ks - 1], 0)) > 0
            for inst, wts in INSTRUMENTS.items():
                g = sum((wt * wd.gross[leg] for leg, wt in wts.items()), np.zeros(len(ev.k)))
                cst = sum((abs(wt) * wd.cost[leg] for leg, wt in wts.items()), np.zeros(len(ev.k)))
                valid = inrange & ~touches & np.isfinite(g) & np.isfinite(cst)
                cells.append(
                    Cell(
                        clock=c,
                        window=w,
                        instrument=inst,
                        gross=np.where(valid, g, np.nan),
                        cost=np.where(valid, cst, np.nan),
                        valid=valid,
                        event_year=years[np.clip(ev.k, 0, n_cal - 1)],
                        end_day=cal[ke],
                    )
                )
    return cells, wins


@dataclass(frozen=True, slots=True, kw_only=True)
class Pick:
    """A cell held in one test year, with its training statistics."""

    cell: Cell
    sign: float
    n: int
    t: float
    mean_net: float
    sd_net: float
    mean_gross: float


def train_stats(cell: Cell, year: int) -> Pick | None:
    """Training statistics of a cell for test year ``year`` (events whose window closed before it).

    Trade sign = sign of the training mean gross; net = sign x gross - unnetted round trip. Eligible
    when n >= 30, NW t of net >= 2.5 and net mean > 0 in both halves of the training events.
    Returns None when the cell is not eligible.
    """
    cut = np.datetime64(date(year, 1, 1))
    m = cell.valid & (cell.end_day < cut)
    n = int(m.sum())
    if n < MIN_TRAIN:
        return None
    g = cell.gross[m]
    sign = float(np.sign(g.mean()))
    if sign == 0.0:
        return None
    net = sign * g - cell.cost[m]
    h = n // 2
    if not (net[:h].mean() > 0 and net[h:].mean() > 0):
        return None
    t = newey_west_t(net, NW_LAG)
    if not (math.isfinite(t) and t >= T_MIN):
        return None
    return Pick(
        cell=cell,
        sign=sign,
        n=n,
        t=float(t),
        mean_net=float(net.mean()),
        sd_net=float(net.std(ddof=1)),
        mean_gross=float(sign * g.mean()),
    )


def select(cells: Sequence[Cell], year: int) -> tuple[list[Pick], int]:
    """Held cells for a test year: per clock the eligible cell with the highest training t."""
    best: dict[str, Pick] = {}
    n_elig = 0
    for cell in cells:
        p = train_stats(cell, year)
        if p is None:
            continue
        n_elig += 1
        cur = best.get(cell.clock)
        if cur is None or p.t > cur.t:
            best[cell.clock] = p
    return [best[c] for c in CLOCKS if c in best], n_elig


def walk_forward(cells: Sequence[Cell]) -> tuple[dict[int, list[Pick]], dict[int, int]]:
    """Held cells and eligible-cell counts for every test year."""
    held: dict[int, list[Pick]] = {}
    elig: dict[int, int] = {}
    for y in TEST_YEARS:
        held[y], elig[y] = select(cells, y)
    return held, elig


# ------------------------------------------------------------------ book


def units(picks: Sequence[Pick]) -> dict[str, float]:
    """Signed scale of each held cell's base position: equal risk, at most one unit per clock.

    Scale = r / training sd of net per event, with r the largest value that keeps every cell's
    summed absolute DV01 (scale x sum |leg weights|) at or below one USD 3k unit (ruling 6).
    """
    if not picks:
        return {}
    gross_w = {
        p.cell.name: sum(abs(v) for v in INSTRUMENTS[p.cell.instrument].values()) for p in picks
    }
    r = min(p.sd_net / gross_w[p.cell.name] for p in picks)
    return {p.cell.name: p.sign * r / p.sd_net for p in picks}


@dataclass(slots=True)
class Ledger:
    """Daily gross P&L and per-leg order lists of a book."""

    n: int
    gross: FloatArray = field(init=False)
    keys: dict[str, list[IntArray]] = field(default_factory=dict)
    deltas: dict[str, list[FloatArray]] = field(default_factory=dict)
    events: int = 0
    skipped_overlap: int = 0

    def __post_init__(self) -> None:
        self.gross = np.zeros(self.n)


def add_cell(
    led: Ledger, pick: Pick, scale: float, wd: WindowData, *, year: int, n_cal: int
) -> None:
    """Add the test-year events of one held cell to the ledger (overlapping events skipped)."""
    cell = pick.cell
    sel = np.flatnonzero(cell.valid & (cell.event_year == year))
    start = wd.k_start * 1440 + wd.m_start
    end = wd.k_end * 1440 + wd.m_end
    keep: list[int] = []
    last_end = -1
    for i in sel:
        if start[i] < last_end:
            led.skipped_overlap += 1
            continue
        keep.append(int(i))
        last_end = int(end[i])
    if not keep:
        return
    idx = np.array(keep, dtype=np.int64)
    led.events += len(idx)
    for leg, wt in INSTRUMENTS[cell.instrument].items():
        u = scale * wt
        for kk, val in wd.pieces[leg]:
            np.add.at(led.gross, kk[idx], u * val[idx])
        led.keys.setdefault(leg, []).extend([start[idx], end[idx]])
        led.deltas.setdefault(leg, []).extend([np.full(len(idx), u), np.full(len(idx), -u)])
    if (wd.k_end[idx] >= n_cal).any():
        msg = "a held window ends after the calendar"
        raise ValueError(msg)


def ledger_cost(led: Ledger, market: Market) -> FloatArray:
    """Daily cost of the netted orders: same leg, same minute nets before cost; rolls charged.

    At a mark with roll share f: c x (f (|u_prev| + |u_new|) + (1 - f) |u_new - u_prev|) (the
    harness engine's rule); intraday orders: c x |net order|.
    """
    cost = np.zeros(led.n)
    for leg, klist in led.keys.items():
        lg = market.legs[leg]
        rk = np.flatnonzero(lg.roll_f > 0) * 1440 + MARK_MIN
        keys = np.concatenate([*klist, rk])
        dl = np.concatenate([*led.deltas[leg], np.zeros(len(rk))])
        uk, inv = np.unique(keys, return_inverse=True)
        d = np.zeros(len(uk))
        np.add.at(d, inv, dl)
        u_new = np.cumsum(d)
        u_prev = u_new - d
        if abs(u_new[-1]) > 1e-9:
            msg = f"{leg}: the book does not end flat"
            raise ValueError(msg)
        k = uk // 1440
        is_mark = (uk % 1440) == MARK_MIN
        f = np.where(is_mark, lg.roll_f[k], 0.0)
        c = np.where(is_mark, lg.c_mark[k], lg.c_intra[k])
        active = (np.abs(u_prev) + np.abs(u_new)) > 1e-12
        if not np.isfinite(c[active]).all():
            msg = f"{leg}: order cost unknown at an active key"
            raise ValueError(msg)
        amt = f * (np.abs(u_prev) + np.abs(u_new)) + (1 - f) * np.abs(u_new - u_prev)
        np.add.at(cost, k[active], (c * amt)[active])
    return cost


def run_book(
    market: Market,
    held: Mapping[int, Sequence[Pick]],
    wins: Mapping[tuple[str, str], WindowData],
    drop: frozenset[str] = frozenset(),
) -> tuple[FloatArray, Ledger]:
    """Daily net P&L of the walk-forward book (``drop`` clocks removed, sizes unchanged)."""
    n = len(market.sessions)
    led = Ledger(n=n)
    for y in TEST_YEARS:
        picks = held.get(y, [])
        sc = units(picks)
        for p in picks:
            if p.cell.clock in drop:
                continue
            add_cell(led, p, sc[p.cell.name], wins[(p.cell.clock, p.cell.window)], year=y, n_cal=n)
    net = led.gross - ledger_cost(led, market)
    return net, led


# ------------------------------------------------------------------ statistics


def sharpe(x: FloatArray) -> float:
    """Annualised Sharpe of daily P&L (252 sessions), NaN when flat."""
    sd = float(np.std(x, ddof=1)) if len(x) > 1 else 0.0
    return float(np.mean(x) / sd * math.sqrt(ANNUAL)) if sd > 0 else math.nan


def period_stats(net: FloatArray, sessions: Sequence[date], y0: int, y1: int) -> dict[str, Any]:
    """Sharpe, NW t, mean and years positive of daily net P&L over test years y0..y1."""
    yrs = np.array([d.year for d in sessions])
    m = (yrs >= y0) & (yrs <= y1)
    x = net[m]
    annual = {y: float(net[yrs == y].sum()) for y in range(y0, y1 + 1)}
    return {
        "sharpe": sharpe(x),
        "nw_t_lag10": float(newey_west_t(x, NW_LAG)),
        "mean_bp_per_session": float(x.mean()),
        "sessions": int(m.sum()),
        "active_sessions": int((x != 0).sum()),
        "years_positive": int(sum(v > 0 for v in annual.values())),
        "years": y1 - y0 + 1,
    }


def year_table(
    net: FloatArray,
    sessions: Sequence[date],
    held: Mapping[int, Sequence[Pick]],
    drop: frozenset[str],
) -> list[Row]:
    """Per test year: cells held, Sharpe, net sum."""
    yrs = np.array([d.year for d in sessions])
    rows = []
    for y in TEST_YEARS:
        x = net[yrs == y]
        rows.append(
            {
                "year": y,
                "cells_held": [p.cell.name for p in held.get(y, []) if p.cell.clock not in drop],
                "n_cells": sum(p.cell.clock not in drop for p in held.get(y, [])),
                "sharpe": sharpe(x),
                "net_bp_sum": float(x.sum()),
            }
        )
    return rows


# ------------------------------------------------------------------ placebo


def nonclock_pool(
    sessions: Sequence[date], clocks: Mapping[str, Events]
) -> dict[tuple[int, int], IntArray]:
    """Calendar indices of sessions with no real clock event, by (year, weekday)."""
    used = set(np.concatenate([e.k for e in clocks.values()]).tolist())
    pool: dict[tuple[int, int], list[int]] = {}
    for i, d in enumerate(sessions):
        if i not in used:
            pool.setdefault((d.year, d.weekday()), []).append(i)
    return {k: np.array(v, dtype=np.int64) for k, v in pool.items()}


def fake_clocks(
    sessions: Sequence[date],
    clocks: Mapping[str, Events],
    pool: Mapping[tuple[int, int], IntArray],
    rng: np.random.Generator,
) -> tuple[dict[str, Events], int]:
    """One fake calendar: per clock, year and weekday the same count drawn from non-clock sessions.

    Each fake event keeps the minute of a real event of its group (drawn without replacement). If a
    (year, weekday) pool is too small, the rest are drawn from the year's other non-clock sessions
    (ruling 10); the number of such draws is returned.
    """
    by_year: dict[int, IntArray] = {}
    for (y, _), v in pool.items():
        by_year[y] = np.concatenate([by_year.get(y, np.zeros(0, dtype=np.int64)), v])
    out: dict[str, Events] = {}
    short = 0
    for c in CLOCKS:
        ev = clocks[c]
        groups: dict[tuple[int, int], list[int]] = {}
        for j, k in enumerate(ev.k):
            d = sessions[int(k)]
            groups.setdefault((d.year, d.weekday()), []).append(j)
        ks: list[int] = []
        ms: list[int] = []
        for (y, wd), js in sorted(groups.items()):
            cand = pool.get((y, wd), np.zeros(0, dtype=np.int64))
            n = len(js)
            take = list(rng.choice(cand, size=min(n, len(cand)), replace=False))
            if len(take) < n:
                rest = np.setdiff1d(by_year[y], np.array(take + ks, dtype=np.int64))
                extra = rng.choice(rest, size=n - len(take), replace=False)
                short += n - len(take)
                take += list(extra)
            ks += [int(t) for t in take]
            ms += [int(ev.minute[j]) for j in rng.permutation(js)]
        order = np.argsort(ks, kind="stable")
        out[c] = Events(
            k=np.array(ks, dtype=np.int64)[order], minute=np.array(ms, dtype=np.int64)[order]
        )
    return out, short


def placebo(
    market: Market, clocks: Mapping[str, Events], n_draws: int, seed: int = SEED
) -> dict[str, Any]:
    """Run ``n_draws`` fake calendars through the same machine; Sharpe by period, full and ex-ME."""
    rng = np.random.default_rng(seed)
    pool = nonclock_pool(market.sessions, clocks)
    res: dict[str, list[float]] = {
        f"{book}_{per}": [] for book in ("full", "ex_month_end") for per in PERIODS
    }
    shortfall = 0
    for _ in range(n_draws):
        fake, short = fake_clocks(market.sessions, clocks, pool, rng)
        shortfall += short
        cells, wins = build_cells(market, fake)
        held, _ = walk_forward(cells)
        for book, drop in (("full", frozenset()), ("ex_month_end", MONTH_END_CLOCKS)):
            net, _ = run_book(market, held, wins, drop)
            for per, (y0, y1) in PERIODS.items():
                s = period_stats(net, market.sessions, y0, y1)["sharpe"]
                res[f"{book}_{per}"].append(0.0 if not math.isfinite(s) else s)
    return {"draws": n_draws, "seed": seed, "weekday_shortfall_draws": shortfall, "sharpe": res}


def percentile_of(value: float, dist: Sequence[float]) -> float:
    """Share of the placebo distribution strictly below ``value`` (percent)."""
    d = np.asarray(dist, dtype=float)
    return float(100.0 * (d < value).mean()) if len(d) else math.nan


# ------------------------------------------------------------------ outputs


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial_row(cid: str, sample: str, metric: str, value: float, *, unit: str, n_obs: int) -> Row:
    """One trials.jsonl row (schema of L0/claude/b37a)."""
    if len(cid.split("/")) != 3:
        msg = f"candidate_id must have three parts: {cid}"
        raise ValueError(msg)
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": None if not math.isfinite(value) else round(float(value), 6),
        "unit": unit,
        "n_obs": int(n_obs),
        "cost_id": COST_ID,
        "code": code_hash(),
        "status": "ok",
        "note": NOTE,
    }


def load_market(minutes: Sequence[int]) -> Market:
    """Calendar, six Treasury legs, the red pack and the OPS-1 footprint."""
    sessions = calendar()
    legs: dict[str, Leg] = dict(treasury_legs(sessions, minutes))
    legs[PACK] = pack_leg(sessions, minutes)
    bb = buyback_days()
    return Market(
        sessions=sessions,
        legs=legs,
        buyback=np.array([d in bb for d in sessions], dtype=bool),
    )


def pick_summary(held: Mapping[int, Sequence[Pick]]) -> list[Row]:
    """Training statistics of every held cell, by test year."""
    return [
        {
            "year": y,
            "cell": p.cell.name,
            "sign": int(p.sign),
            "n_train": p.n,
            "t_train": round(p.t, 3),
            "mean_net_bp": round(p.mean_net, 4),
            "sd_net_bp": round(p.sd_net, 4),
            "mean_gross_bp": round(p.mean_gross, 4),
        }
        for y in TEST_YEARS
        for p in held.get(y, [])
    ]


def main(n_draws: int = N_PLACEBO) -> dict[str, Any]:
    """Run the screen and write results.json and trials.jsonl."""
    sessions_probe = calendar()
    raw = clock_dates(sessions_probe)
    minutes = sorted({m for v in raw.values() for _, m in v if m >= 0})
    market = load_market(minutes)
    clocks, dropped = clock_events(raw, market.sessions)
    cells, wins = build_cells(market, clocks)
    held, elig = walk_forward(cells)
    books = {
        "full": frozenset(),
        "ex_month_end": MONTH_END_CLOCKS,
        "ex_month_end_clock_only": frozenset({"month_end"}),
    }
    out: dict[str, Any] = {
        "card": "CLOCKWF-1",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "unit": "bp per USD 3k DV01 unit (yield bp; rate bp for the pack)",
        "max_date_loaded": max(LOADED_MAX).isoformat(),
        "sessions": [market.sessions[0].isoformat(), market.sessions[-1].isoformat()],
        "n_cells": len(cells),
        "clock_events": {
            c: {"n": len(clocks[c].k), "off_calendar_dropped": dropped[c]} for c in CLOCKS
        },
        "eligible_cells_by_year": elig,
        "books": {},
    }
    trials: list[Row] = []
    real_sharpe: dict[str, float] = {}
    for book, drop in books.items():
        net, led = run_book(market, held, wins, drop)
        per = {p: period_stats(net, market.sessions, *yy) for p, yy in PERIODS.items()}
        out["books"][book] = {
            "dropped_clocks": sorted(drop),
            "events_traded": led.events,
            "overlap_skipped": led.skipped_overlap,
            "periods": per,
            "years": year_table(net, market.sessions, held, drop),
        }
        cid = {"full": "CLOCKWF-1/H1/b42a", "ex_month_end": "CLOCKWF-1/S1-exME/b42a"}.get(
            book, "CLOCKWF-1/S2-exMEclock/b42a"
        )
        for sample, st in per.items():
            for metric, unit in (
                ("sharpe", "ratio"),
                ("nw_t_lag10", "t"),
                ("mean_bp_per_session", "bp"),
                ("years_positive", "count"),
            ):
                trials.append(
                    trial_row(cid, sample, metric, st[metric], unit=unit, n_obs=st["sessions"])
                )
        for yr in out["books"][book]["years"]:
            sample = "development" if yr["year"] <= 2018 else "validation"
            trials.append(
                trial_row(cid, sample, f"sharpe_{yr['year']}", yr["sharpe"], unit="ratio", n_obs=1)
            )
        real_sharpe[book] = per["validation"]["sharpe"]
        real_sharpe[f"{book}_dev"] = per["development"]["sharpe"]
    out["held_cells_training"] = pick_summary(held)
    counts: dict[str, int] = {}
    for y in TEST_YEARS:
        for p in held[y]:
            counts[p.cell.name] = counts.get(p.cell.name, 0) + 1
    out["cells_most_held"] = sorted(counts.items(), key=lambda kv: (-kv[1], kv[0]))[:15]
    pl = placebo(market, clocks, n_draws)
    q = (5, 50, 95, 99)
    pl_summary: dict[str, Any] = {"draws": pl["draws"], "seed": pl["seed"]}
    pl_summary["weekday_shortfall_draws"] = pl["weekday_shortfall_draws"]
    for key, dist in pl["sharpe"].items():
        book, per = key.rsplit("_", 1)
        real = real_sharpe[book] if per == "validation" else real_sharpe[f"{book}_dev"]
        pl_summary[key] = {
            **{f"p{p}": float(np.percentile(dist, p)) for p in q},
            "real_sharpe": real,
            "real_percentile": percentile_of(real, dist),
        }
        cid = "CLOCKWF-1/H1/b42a" if book == "full" else "CLOCKWF-1/S1-exME/b42a"
        trials.append(
            trial_row(
                cid,
                per,
                "placebo_percentile",
                percentile_of(real, dist),
                unit="pct",
                n_obs=len(dist),
            )
        )
        trials.append(
            trial_row(
                cid,
                per,
                "placebo_p95_sharpe",
                float(np.percentile(dist, 95)),
                unit="ratio",
                n_obs=len(dist),
            )
        )
    out["placebo"] = pl_summary
    v = out["books"]["full"]["periods"]["validation"]
    vx = out["books"]["ex_month_end"]["periods"]["validation"]
    pct = pl_summary["full_validation"]["real_percentile"]
    out["h1_pass"] = bool(
        v["sharpe"] >= 0.7 and v["nw_t_lag10"] >= 2.0 and v["years_positive"] >= 4 and pct > 95.0
    )
    out["ex_month_end_positive"] = bool(vx["mean_bp_per_session"] > 0)
    trials.append(
        trial_row(
            "CLOCKWF-1/H1/b42a",
            "validation",
            "h1_pass",
            float(out["h1_pass"]),
            unit="bool",
            n_obs=1,
        )
    )
    (OUT / "results.json").write_text(json.dumps(out, indent=1, default=str) + "\n")
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in trials))
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    args = ap.parse_args()
    res = main(args.placebo)
    print(json.dumps({"h1_pass": res["h1_pass"], "max_date_loaded": res["max_date_loaded"]}))
