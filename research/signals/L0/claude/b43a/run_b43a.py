"""L0 batch 43 screen A (Claude): XFLOW-1 and EVBETA-1 on 1-second front bars.

Binding: ``research/signals/L0/batch_2026-12-09_b43_breadth2.md`` and the "Exact rule" sections of
cards 2 and 5 of ``research/ideas/round42_2026-12-09/SCOUT_BREADTH.md``. The numbered rulings are in
``REPORT.md`` (written before any return was computed). Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b43a/run_b43a.py

Reads ``data/norm/v1/ohlcv-1s`` (ZT, ZF, ZN, TN, ZB, UB) for partition years up to 2024 only,
filtered on ``session_date < 2025-01-01`` at read time. Writes ``results.json`` and
``trials.jsonl`` next to this file: aggregates only, no price level, no trade ledger and no cost
parameter.
"""

import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds

from ustalpha.book.mtm_sources import DURATION
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261209"
BUILD: Final = "b43a"
COST_ID: Final = "desk-v1"
NOTE: Final = "L0 batch 43 screen A (Claude); rulings in L0/claude/b43a/REPORT.md"
SEAL: Final = date(2025, 1, 1)
FIRST_YEAR: Final = 2010
LAST_YEAR: Final = 2024
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
FACE_USD: Final[dict[str, float]] = {r: 200_000.0 if r == "ZT" else 100_000.0 for r in ROOTS}
TICK_GRID: Final = (1 / 32, 1 / 64, 1 / 128, 1 / 256)
FEE_USD_SIDE: Final = 1.25
TN_START: Final = date(2016, 1, 12)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
NS: Final = 1_000_000_000
STALE_S: Final = 600
FILL_WAIT_S: Final = 60
DAY_FROM_S: Final = 7 * 3600
DAY_TO_S: Final = 16 * 3600
DECISION_K: Final = 3.0
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
BEST_N: Final = 5
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
SEALED_MAX: list[date] = []  # latest session date loaded (seal evidence; checked by a test)


def hms(text: str) -> int:
    """Seconds after New York midnight of ``"HH:MM"`` or ``"HH:MM:SS"``."""
    t = time.fromisoformat(text)
    return t.hour * 3600 + t.minute * 60 + t.second


# XFLOW-1 constants (rulings 15-21)
GRID: Final = tuple(hms("08:40") + 600 * i for i in range(37))
GRID_BLOCK: Final = np.minimum(np.arange(37) // 6, 5).astype(np.int64)
XF_LOOKBACK: Final = 600
XF_HIST: Final = 20
XF_Z: Final = 3.0
XF_MIN_BLOCK: Final = 10
XF_MIN_FIT: Final = 100
XF_LAT: Final = 60
XF_HOLD: Final[dict[str, int]] = {"H1": 600, "S1": 1800}
# EVBETA-1 constants (rulings 22-25)
EV_RELEASE: Final[dict[str, int]] = {"0830": hms("08:30"), "1000": hms("10:00")}
EV_HIST: Final = 40
EV_CLIP: Final = 2.0
EV_PAIRS: Final = ("ZT", "ZN", "ZB", "UB")
EV_EXIT: Final[dict[str, str]] = {"H1": "1500", "S1": "r90"}

PRICE_CLOCKS: Final = tuple(
    sorted(
        {hms("08:30"), *GRID}
        | {t + XF_LAT + h for t in GRID for h in XF_HOLD.values()}
        | {r + d for r in EV_RELEASE.values() for d in (0, 300, 5400)}
        | {hms("15:00"), hms("16:00")}
    )
)
# entry clock -> decision clock
ENTRY_CLOCKS: Final[dict[int, int]] = {t + XF_LAT: t for t in GRID} | {
    r + 360: r + 300 for r in EV_RELEASE.values()
}


# ---------------------------------------------------------------------------------------------
# Dates and calendars
# ---------------------------------------------------------------------------------------------


def day_num(d: date) -> int:
    """Epoch day number of a date."""
    return (d - date(1970, 1, 1)).days


def num_day(n: int) -> date:
    """Date of an epoch day number."""
    return date(1970, 1, 1) + timedelta(days=int(n))


def ny_ts(days: npt.ArrayLike, secs: npt.ArrayLike) -> IntArray:
    """UTC ns of New York wall-clock ``secs`` after midnight on epoch ``days`` (broadcast)."""
    d, s = np.broadcast_arrays(np.asarray(days, dtype=np.int64), np.asarray(secs, dtype=np.int64))
    naive = pd.DatetimeIndex((d.ravel() * 86400 + s.ravel()) * NS)
    out = naive.tz_localize(NY).tz_convert("UTC").as_unit("ns").asi8
    return np.asarray(out, dtype=np.int64).reshape(d.shape)


def check_seal(sess_days: npt.ArrayLike) -> None:
    """Fail if any session date loaded is on or after 2025-01-01 (the batch seal)."""
    v = np.asarray(sess_days, dtype=np.int64)
    if len(v) == 0:
        return
    last = num_day(int(v.max()))
    if last >= SEAL:
        msg = f"sealed data loaded: session {last}"
        raise AssertionError(msg)
    SEALED_MAX.append(last)


def _csv_dates(path: Path, col: str, **kw: Any) -> frozenset[date]:
    """Dates of one CSV column, cut at the seal."""
    df = pd.read_csv(path, **kw)
    return frozenset(d for d in pd.to_datetime(df[col]).dt.date if d < SEAL)


def _hm_text(text: str) -> int:
    """Seconds after midnight of ``"HH:MM AM/PM"`` or ``"HH:MM"``."""
    s = str(text).strip()
    if s.endswith(("AM", "PM")):
        return hms(pd.Timestamp(f"2000-01-01 {s}").strftime("%H:%M"))
    return hms(s)


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Event calendars (New York dates; all cut at 2024-12-31)."""

    bls: frozenset[date]
    rel1000: frozenset[date]
    rel1000_uncertain: int
    fomc: frozenset[date]
    auctions: Mapping[date, tuple[int, ...]]  # coupon auction date -> closing times (s)
    buybacks_2024: frozenset[date]
    data_quality: frozenset[date]


def load_calendars() -> Calendars:
    """Read every calendar the rulings name (rulings 4, 16, 22)."""
    ev = REPO_ROOT / "configs" / "events"
    cal = REPO_ROOT / "configs" / "calendars"
    t10 = pd.read_csv(ev / "us_1000_rule_releases.csv")
    t10 = t10[pd.to_datetime(t10["date"]).dt.date < SEAL]
    auc = pd.read_csv(cal / "treasury_auctions_notes_bonds.csv")
    times: dict[date, list[int]] = {}
    for d, t in zip(
        pd.to_datetime(auc["auction_date"]).dt.date, auc["closing_time_comp"], strict=True
    ):
        if d < SEAL and isinstance(t, str) and t.strip():
            times.setdefault(d, []).append(_hm_text(t))
    bb = pd.read_csv(DATA_DIR / "ops" / "tsy_buybacks.csv", comment="#")
    bbd = frozenset(
        d for d in pd.to_datetime(bb["operation_date"]).dt.date if date(2024, 5, 1) <= d < SEAL
    )
    dq = pd.read_csv(REPO_ROOT / "configs" / "data_quality.csv")
    bad: set[date] = set()
    for _, r in dq.iterrows():
        if not (r["action"] == "exclude" or "vendor gap" in str(r["reason"])):
            continue
        if r["root"] not in {"*", *ROOTS}:
            continue
        for d in pd.date_range(r["date_from"], r["date_to"]).date:
            if d < SEAL:
                bad.add(d)
    return Calendars(
        bls=_csv_dates(ev / "us_bls_0830_2009_2026.csv", "date"),
        rel1000=frozenset(pd.to_datetime(t10["date"]).dt.date),
        rel1000_uncertain=int(
            pd.to_datetime(t10.loc[t10["rule_status"] == "january_uncertain", "date"]).nunique()
        ),
        fomc=_csv_dates(cal / "fomc_events.csv", "date"),
        auctions={d: tuple(sorted(set(v))) for d, v in times.items()},
        buybacks_2024=bbd,
        data_quality=frozenset(bad),
    )


def front_table(root: str) -> pd.DataFrame:
    """Session (epoch day) -> front id and rolled flag from ``rolls_volume.parquet``."""
    r = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "rolls_volume.parquet", filters=[("root", "==", root)]
    )
    r = r[(r["session_date"] < pd.Timestamp(SEAL)) & r["front_id"].notna()]
    return pd.DataFrame(
        {
            "front": r["front_id"].astype(np.int64).to_numpy(),
            "rolled": r["rolled"].astype(bool).to_numpy(),
        },
        index=pd.Index([day_num(d) for d in pd.to_datetime(r["session_date"]).dt.date]),
    )


# ---------------------------------------------------------------------------------------------
# One-second tape -> per-session clock values
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """Front bars of one root on the session's New York day, 07:00-16:00, sorted by start."""

    ts: IntArray  # bar start, ns UTC
    cl: FloatArray
    vol: FloatArray
    sess: IntArray  # epoch day of the CME session


def tick_signs(cl: FloatArray, sess: IntArray) -> FloatArray:
    """Tick-rule sign per bar (ruling 17): sign of the close change, zero keeps the last sign."""
    n = len(cl)
    if n == 0:
        return np.empty(0)
    d = np.diff(cl, prepend=np.nan)
    first = np.r_[True, sess[1:] != sess[:-1]]
    sg = np.sign(d)
    sg[first | (d == 0) | ~np.isfinite(d)] = np.nan
    filled = pd.Series(sg).groupby(sess).ffill().fillna(0.0)
    return np.asarray(filled.to_numpy(), dtype=float)


def dv01_contract_usd(px: npt.ArrayLike, root: str) -> FloatArray:
    """Contract DV01 in USD per bp at price ``px`` with the fixed duration (ruling 17)."""
    return np.asarray(np.asarray(px, dtype=float) * FACE_USD[root] / 100.0 * DURATION[root] * 1e-4)


def window_flow(tape: Tape, root: str, t_end: IntArray, lookback_s: int) -> FloatArray:
    """Signed DV01 flow (USD k per bp) of the bars starting in [t_end - lookback, t_end)."""
    w = tick_signs(tape.cl, tape.sess) * tape.vol * dv01_contract_usd(tape.cl, root) / 1000.0
    cum = np.r_[0.0, np.cumsum(w)]
    hi = np.searchsorted(tape.ts, t_end, side="left")
    lo = np.searchsorted(tape.ts, t_end - lookback_s * NS, side="left")
    return np.asarray(cum[hi] - cum[lo], dtype=float)


def px_before(tape: Tape, q_sess: IntArray, q_ts: IntArray) -> tuple[FloatArray, IntArray]:
    """Close and start of the last bar starting before ``q_ts`` in session ``q_sess``."""
    n = len(tape.ts)
    if n == 0:
        return np.full(len(q_ts), np.nan), np.full(len(q_ts), -1, np.int64)
    i = np.searchsorted(tape.ts, q_ts, side="left") - 1
    j = np.maximum(i, 0)
    ok = (i >= 0) & (tape.sess[j] == q_sess)
    return (
        np.asarray(np.where(ok, tape.cl[j], np.nan), dtype=float),
        np.asarray(np.where(ok, tape.ts[j], -1), dtype=np.int64),
    )


def px_after(tape: Tape, q_sess: IntArray, q_ts: IntArray) -> tuple[FloatArray, IntArray]:
    """Close and start of the first bar starting at or after ``q_ts`` in session ``q_sess``."""
    n = len(tape.ts)
    if n == 0:
        return np.full(len(q_ts), np.nan), np.full(len(q_ts), -1, np.int64)
    i = np.searchsorted(tape.ts, q_ts, side="left")
    j = np.minimum(i, n - 1)
    ok = (i < n) & (tape.sess[j] == q_sess)
    return (
        np.asarray(np.where(ok, tape.cl[j], np.nan), dtype=float),
        np.asarray(np.where(ok, tape.ts[j], -1), dtype=np.int64),
    )


def fill_entry(
    tape: Tape, q_sess: IntArray, t_dec: IntArray, t_entry: IntArray
) -> tuple[FloatArray, IntArray]:
    """Entry under ruling 7: px(E) if printed at or after the decision, else next trade <= 60 s."""
    pb, tb = px_before(tape, q_sess, t_entry)
    pa_, ta = px_after(tape, q_sess, t_entry)
    use_b = (tb >= 0) & (tb >= t_dec)
    use_a = ~use_b & (ta >= 0) & (ta - t_entry <= FILL_WAIT_S * NS)
    px = np.where(use_b, pb, np.where(use_a, pa_, np.nan))
    te = np.where(use_b, tb, np.where(use_a, ta, -1))
    return np.asarray(px, dtype=float), np.asarray(te, dtype=np.int64)


def infer_tick(cl: FloatArray, sess: IntArray) -> float:
    """Price tick of the tape (ruling 8): the largest CME grid step every close change is on."""
    d = np.abs(np.diff(cl))
    d = d[(sess[1:] == sess[:-1]) & (d > 1e-9)]
    if len(d) == 0:
        return math.nan
    for g in TICK_GRID:
        r = d / g
        if np.mean(np.abs(r - np.round(r)) < 1e-6) >= 0.999:
            return g
    return math.nan


def read_tape(root: str, year: int, fronts: pd.DataFrame) -> Tape:
    """Front bars of one root and session year, New York session day 07:00-16:00 (rulings 1-3).

    Partitions after 2024 are never opened; rows are filtered on session year and the seal at
    read time.
    """
    if year > LAST_YEAR:
        msg = f"year {year} is sealed"
        raise AssertionError(msg)
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1s" / f"root={root}" / f"year={year}"
    files = [str(p) for p in sorted(base.glob("*.parquet"))]
    empty = Tape(
        ts=np.empty(0, np.int64), cl=np.empty(0), vol=np.empty(0), sess=np.empty(0, np.int64)
    )
    if not files:
        return empty
    lo, hi = date(year, 1, 1), min(date(year, 12, 31), SEAL - timedelta(days=1))
    sd = ds.field("session_date")
    tab = ds.dataset(files, format="parquet").to_table(
        columns=["ts_event", "instrument_id", "close", "volume", "session_date"],
        filter=(sd >= pa.scalar(lo, pa.date32())) & (sd <= pa.scalar(hi, pa.date32())),
    )
    sess = np.asarray(pc.cast(tab["session_date"], pa.int32()).to_numpy(), dtype=np.int64)
    check_seal(sess)
    ts = np.asarray(pc.cast(tab["ts_event"], pa.int64()).to_numpy(), dtype=np.int64)
    iid = np.asarray(tab["instrument_id"].to_numpy(), dtype=np.int64)
    fr = fronts["front"].reindex(sess).to_numpy(dtype=float, na_value=-1.0).astype(np.int64)
    keep = iid == fr
    ts, sess = ts[keep], sess[keep]
    cl = np.asarray(tab["close"].to_numpy(), dtype=float)[keep]
    vol = np.asarray(tab["volume"].to_numpy(), dtype=float)[keep]
    local = pd.DatetimeIndex(ts).tz_localize("UTC").tz_convert(NY).tz_localize(None).asi8 // NS
    nyday, tod = np.divmod(np.asarray(local, dtype=np.int64), 86400)
    keep = (nyday == sess) & (tod >= DAY_FROM_S) & (tod < DAY_TO_S)
    order = np.argsort(ts[keep], kind="stable")
    return Tape(
        ts=ts[keep][order], cl=cl[keep][order], vol=vol[keep][order], sess=sess[keep][order]
    )


@dataclass(slots=True, kw_only=True)
class RootDays:
    """Per-session clock values of one root (rows = ``days``)."""

    root: str
    days: IntArray
    px: dict[int, FloatArray]  # stale-filtered px(T) per clock (s after midnight)
    raw: dict[int, FloatArray]  # px(T) without the staleness limit (exits)
    tb: dict[int, IntArray]  # bar start behind px(T)
    entry: dict[int, FloatArray]  # entry fills keyed by entry clock
    tentry: dict[int, IntArray]
    flow: FloatArray  # (days, 37) signed DV01 flow, USD k per bp
    front: IntArray
    ticks: dict[int, float]
    tick_day: FloatArray


def build_root(root: str, years: Iterable[int]) -> RootDays:
    """Clock prices, entry fills and grid flows of every session of a root (rulings 1-8, 17)."""
    fronts = front_table(root)
    acc: dict[str, list[Any]] = {"days": [], "flow": [], "tick": []}
    px_l: dict[int, list[FloatArray]] = {c: [] for c in PRICE_CLOCKS}
    tb_l: dict[int, list[IntArray]] = {c: [] for c in PRICE_CLOCKS}
    en_l: dict[int, list[FloatArray]] = {c: [] for c in ENTRY_CLOCKS}
    te_l: dict[int, list[IntArray]] = {c: [] for c in ENTRY_CLOCKS}
    ticks: dict[int, float] = {}
    for y in years:
        tape = read_tape(root, y, fronts)
        if len(tape.ts) == 0:
            continue
        if root == "TN":
            keep = tape.sess >= day_num(TN_START)
            tape = Tape(
                ts=tape.ts[keep], cl=tape.cl[keep], vol=tape.vol[keep], sess=tape.sess[keep]
            )
            if len(tape.ts) == 0:
                continue
        days = np.unique(tape.sess)
        ticks[y] = infer_tick(tape.cl, tape.sess)
        acc["days"].append(days)
        acc["tick"].append(np.full(len(days), ticks[y]))
        tg = ny_ts(days[:, None], np.asarray(GRID)[None, :])
        acc["flow"].append(
            window_flow(tape, root, tg.ravel(), XF_LOOKBACK).reshape(len(days), len(GRID))
        )
        for c in PRICE_CLOCKS:
            p, tb = px_before(tape, days, ny_ts(days, c))
            px_l[c].append(p)
            tb_l[c].append(tb)
        for e, dec in ENTRY_CLOCKS.items():
            p, te = fill_entry(tape, days, ny_ts(days, dec), ny_ts(days, e))
            en_l[e].append(p)
            te_l[e].append(te)
    days = np.concatenate(acc["days"]) if acc["days"] else np.empty(0, np.int64)
    px: dict[int, FloatArray] = {}
    raw: dict[int, FloatArray] = {}
    tbd: dict[int, IntArray] = {}
    for c in PRICE_CLOCKS:
        p = np.concatenate(px_l[c]) if px_l[c] else np.empty(0)
        tb = np.concatenate(tb_l[c]) if tb_l[c] else np.empty(0, np.int64)
        fresh = (tb >= 0) & (ny_ts(days, c) - tb <= STALE_S * NS)
        raw[c] = p
        px[c] = np.where(fresh, p, np.nan)
        tbd[c] = tb
    return RootDays(
        root=root,
        days=days,
        px=px,
        raw=raw,
        tb=tbd,
        entry={e: np.concatenate(v) if v else np.empty(0) for e, v in en_l.items()},
        tentry={e: np.concatenate(v) if v else np.empty(0, np.int64) for e, v in te_l.items()},
        flow=np.concatenate(acc["flow"]) if acc["flow"] else np.empty((0, len(GRID))),
        front=fronts["front"].reindex(days).to_numpy(dtype=float, na_value=-1.0).astype(np.int64),
        ticks=ticks,
        tick_day=np.concatenate(acc["tick"]) if acc["tick"] else np.empty(0),
    )


def dy_bp(p1: npt.ArrayLike, p0: npt.ArrayLike, root: str) -> FloatArray:
    """Yield change in bp (positive = yield up) of a price move p0 -> p1 (ruling 6)."""
    a, b = np.asarray(p0, dtype=float), np.asarray(p1, dtype=float)
    return np.asarray(-(b / a - 1.0) * 1e4 / DURATION[root], dtype=float)


def stress_rt_bp(px: npt.ArrayLike, tick: npt.ArrayLike, root: str) -> FloatArray:
    """One tick plus USD 1.25 per contract, each side, round trip, bp of yield (ruling 8)."""
    p = np.asarray(px, dtype=float)
    tick_bp = np.asarray(tick, dtype=float) / p * 1e4 / DURATION[root]
    fee_bp = FEE_USD_SIDE / dv01_contract_usd(p, root)
    return np.asarray(2.0 * (tick_bp + fee_bp), dtype=float)


def leg_change(rd: RootDays, rows: IntArray, entry_clock: int, exit_clock: int) -> FloatArray:
    """Yield change of one leg from its entry fill to px(exit); zero if no later trade."""
    p_in = rd.entry[entry_clock][rows]
    t_in = rd.tentry[entry_clock][rows]
    p_out = rd.raw[exit_clock][rows]
    t_out = rd.tb[exit_clock][rows]
    later = (t_out > t_in) & np.isfinite(p_out)
    out = np.where(later, dy_bp(np.where(later, p_out, p_in), p_in, rd.root), 0.0)
    return np.asarray(np.where(np.isfinite(p_in), out, np.nan), dtype=float)


# ---------------------------------------------------------------------------------------------
# Session list (ruling 4) and exclusion windows (ruling 16)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Sessions:
    """Session list, the whole-session exclusions and month ends."""

    base: IntArray  # ruling 4 list
    days: IntArray  # after the whole-session exclusions (the daily-series calendar)
    month_last: frozenset[int]
    month_end_k: Mapping[int, int]  # 0 = E, 1 = E-1, 2 = E-2, 3 = E-3
    counts: Mapping[str, int]


def session_list(zn: RootDays, cal: Calendars) -> Sessions:
    """Ruling 4: ZN sessions with a front bar in [08:20, 15:00) and one in [15:00, 16:00)."""
    t0820 = ny_ts(zn.days, hms("08:20"))
    t1500 = ny_ts(zn.days, hms("15:00"))
    tb15, tb16 = zn.tb[hms("15:00")], zn.tb[hms("16:00")]
    ok = (tb15 >= t0820) & (tb16 >= t1500)
    base = zn.days[ok]
    dq = {day_num(d) for d in cal.data_quality}
    bb = {day_num(d) for d in cal.buybacks_2024}
    keep = ~np.isin(base, list(dq | bb))
    ser = pd.Series(base, index=pd.to_datetime(base * 86400 * NS))
    last: set[int] = set()
    mk: dict[int, int] = {}
    for _, g in ser.groupby([ser.index.year, ser.index.month]):
        v = g.to_numpy()
        last.add(int(v[-1]))
        for k in range(min(4, len(v))):
            mk[int(v[-1 - k])] = k
    counts = {
        "zn_session_days": len(zn.days),
        "sessions_ruling4": len(base),
        "excluded_data_quality": int(np.isin(base, list(dq)).sum()),
        "excluded_buyback_2024": int(np.isin(base, list(bb)).sum()),
        "sessions_used": int(keep.sum()),
    }
    return Sessions(
        base=base, days=base[keep], month_last=frozenset(last), month_end_k=mk, counts=counts
    )


def exclusion_windows(day: date, cal: Calendars, month_last: bool) -> list[tuple[int, int]]:
    """XFLOW-1 exclusion windows of one session date, seconds after New York midnight."""
    w: list[tuple[int, int]] = [(hms("14:45"), hms("15:05"))]
    if day in cal.bls:
        w.append((hms("08:25"), hms("08:50")))
    if day in cal.rel1000:
        w.append((hms("09:55"), hms("10:20")))
    if day in cal.auctions:
        w.append((hms("12:55"), hms("13:20")))
        w.extend((c - 300, c + 1200) for c in cal.auctions[day] if c != hms("13:00"))
    if day in cal.fomc:
        w.append((hms("13:55"), hms("17:00")))
    if month_last:
        w.append((hms("14:30"), hms("17:00")))
    return w


def grid_masks(
    days: IntArray, cal: Calendars, month_last: frozenset[int]
) -> tuple[BoolArray, dict[str, BoolArray]]:
    """History mask (T in no window) and trade masks per arm ([T, exit] meets no window)."""
    g = np.asarray(GRID, dtype=np.int64)
    hist = np.ones((len(days), len(g)), dtype=bool)
    trade = {a: np.ones((len(days), len(g)), dtype=bool) for a in XF_HOLD}
    for i, d in enumerate(days.tolist()):
        for lo, hi in exclusion_windows(num_day(d), cal, d in month_last):
            hist[i] &= ~((g >= lo) & (g <= hi))
            for a, h in XF_HOLD.items():
                end = g + XF_LAT + h
                trade[a][i] &= ~((g <= hi) & (end >= lo))
    return hist, trade


# ---------------------------------------------------------------------------------------------
# XFLOW-1 signal (pure, causal; tested)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class XflowSignal:
    """z, e and sd(e) per session x grid x root; NaN where no value."""

    z: FloatArray
    e: FloatArray
    sd_e: FloatArray  # (sessions, roots)
    root_set: BoolArray  # (sessions, roots)


def xflow_signals(
    flow: FloatArray, dy: FloatArray, hist_ok: BoolArray, present: BoolArray
) -> XflowSignal:
    """Rulings 18-19 on arrays ``flow``/``dy`` (sessions, grid, roots) of the clean sessions.

    Every fit of session i uses sessions i-20..i-1 only; session i's own values enter only its
    own z and e.
    """
    n, g, r = flow.shape
    z = np.full((n, g, r), np.nan)
    e = np.full((n, g, r), np.nan)
    sd_e = np.full((n, r), np.nan)
    rset = np.zeros((n, r), dtype=bool)
    for i in range(XF_HIST, n):
        rs = present[i - XF_HIST : i + 1].all(axis=0)
        rset[i] = rs
        idx = np.flatnonzero(rs)
        if len(idx) < 2:
            continue
        fh = flow[i - XF_HIST : i][:, :, idx]
        yh = dy[i - XF_HIST : i][:, :, idx]
        okh = hist_ok[i - XF_HIST : i] & np.isfinite(yh).all(axis=2) & np.isfinite(fh).all(axis=2)
        if okh.sum() < XF_MIN_FIT:
            continue
        blk = np.broadcast_to(GRID_BLOCK, okh.shape)[okh]
        fh, yh = fh[okh], yh[okh]
        sh = fh.sum(axis=1)
        ft, yt = flow[i][:, idx], dy[i][:, idx]
        okt = np.isfinite(yt).all(axis=1) & np.isfinite(ft).all(axis=1)
        st = ft.sum(axis=1)
        for j, rr in enumerate(idx.tolist()):
            den = float(sh @ sh)
            if den <= 0:
                continue
            beta = float(fh[:, j] @ sh) / den
            ih = fh[:, j] - beta * sh
            sd_blk = np.full(int(GRID_BLOCK.max()) + 1, np.nan)
            for b in range(len(sd_blk)):
                v = ih[blk == b]
                if len(v) >= XF_MIN_BLOCK:
                    sd_blk[b] = float(np.std(v, ddof=1))
            others = [k for k in range(len(idx)) if k != j]
            coef, *_ = np.linalg.lstsq(yh[:, others], yh[:, j], rcond=None)
            res = yh[:, j] - yh[:, others] @ coef
            sd_e[i, rr] = float(np.std(res, ddof=1))
            it = ft[:, j] - beta * st
            sdb = sd_blk[GRID_BLOCK]
            zz = np.where(sdb > 0, it / sdb, np.nan)
            ee = yt[:, j] - yt[:, others] @ coef
            z[i, :, rr] = np.where(okt, zz, np.nan)
            e[i, :, rr] = np.where(okt, ee, np.nan)
    return XflowSignal(z=z, e=e, sd_e=sd_e, root_set=rset)


def xflow_triggers(sig: XflowSignal) -> BoolArray:
    """Ruling 20: |z| >= 3, e opposite to the flow push, |e| >= sd(e)."""
    z, e = sig.z, sig.e
    sd = sig.sd_e[:, None, :]
    with np.errstate(invalid="ignore"):
        return np.asarray(
            np.isfinite(z)
            & np.isfinite(e)
            & (np.abs(z) >= XF_Z)
            & (e != 0)
            & (np.sign(e) == -np.sign(z))
            & (np.abs(e) >= sd),
            dtype=bool,
        )


def neighbours(root: str, root_set: Sequence[str]) -> list[str]:
    """Adjacent roots in maturity order inside the session's root set (ruling 21)."""
    order = [r for r in ROOTS if r in root_set]
    k = order.index(root)
    return [order[j] for j in (k - 1, k + 1) if 0 <= j < len(order)]


# ---------------------------------------------------------------------------------------------
# EVBETA-1 signal (pure, causal; tested)
# ---------------------------------------------------------------------------------------------


def evbeta_gaps(
    m: FloatArray, dy5: FloatArray, d15: FloatArray
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """Rulings 23-24 for one group and pair, events in date order (dates unique).

    Returns ``(u, sd_u, b)``; event j uses the previous 40 events with valid m, dy5 and d15.
    """
    n = len(m)
    u, sdu, b = np.full(n, np.nan), np.full(n, np.nan), np.full(n, np.nan)
    valid = np.isfinite(m) & np.isfinite(dy5) & np.isfinite(d15)
    hist: list[int] = []
    for j in range(n):
        if len(hist) >= EV_HIST and np.isfinite(m[j]) and np.isfinite(dy5[j]):
            h = np.asarray(hist[-EV_HIST:])
            x, y = m[h], d15[h]
            if np.ptp(x) > 0:
                slope = float(np.polyfit(x, y, 1)[0])
                gh = dy5[h] - slope * x
                b[j] = slope
                sdu[j] = float(np.std(gh, ddof=1))
                u[j] = dy5[j] - slope * m[j]
        if valid[j]:
            hist.append(j)
    return u, sdu, b


# ---------------------------------------------------------------------------------------------
# Trades
# ---------------------------------------------------------------------------------------------

TRADE_COLS: Final = ["sess", "side", "w", "gross", "cost", "stress"]


def empty_trades() -> pd.DataFrame:
    """A trade table with no rows."""
    return pd.DataFrame({c: pd.Series(dtype=float) for c in TRADE_COLS})


def row_index(rd: RootDays, days: IntArray) -> IntArray:
    """Row of each day in ``rd.days`` (-1 if absent)."""
    pos = np.searchsorted(rd.days, days)
    pos = np.minimum(pos, max(len(rd.days) - 1, 0))
    ok = (len(rd.days) > 0) & (rd.days[pos] == days) if len(rd.days) else np.zeros(len(days), bool)
    return np.asarray(np.where(ok, pos, -1), dtype=np.int64)


def xflow_trades(
    rds: Mapping[str, RootDays],
    days: IntArray,
    sig: XflowSignal,
    trig: BoolArray,
    *,
    trade_ok: BoolArray,
    hold: int,
    rt: Mapping[str, float],
) -> tuple[pd.DataFrame, int]:
    """Ruling 21 trades of one arm; returns the trade table and the eligible trigger count."""
    rows = {r: row_index(rds[r], days) for r in ROOTS}
    out: list[tuple[int, str, float, float, float, float, float]] = []
    n_elig = 0
    for i in range(len(days)):
        if not trig[i].any():
            continue
        rset = [ROOTS[k] for k in np.flatnonzero(sig.root_set[i])]
        open_until: dict[str, int] = {}
        for gi, t in enumerate(GRID):
            if not trade_ok[i, gi]:
                continue
            for k in np.flatnonzero(trig[i, gi]).tolist():
                r = ROOTS[k]
                n_elig += 1
                ent = t + XF_LAT
                if open_until.get(r, -1) > ent:
                    continue
                legs = [r, *neighbours(r, rset)]
                rr = [int(rows[x][i]) for x in legs]
                if min(rr) < 0:
                    continue
                ch = [
                    float(leg_change(rds[x], np.array([q]), ent, ent + hold)[0])
                    for x, q in zip(legs, rr, strict=True)
                ]
                if not all(np.isfinite(ch)):
                    continue
                side = float(np.sign(sig.e[i, gi, k]))  # +1 = long the main leg's price
                hedge = float(np.mean(ch[1:]))
                gross = -side * (ch[0] - hedge)
                cost = rt[r] + float(np.mean([rt[x] for x in legs[1:]]))
                st = [
                    float(stress_rt_bp(rds[x].entry[ent][q], rds[x].tick_day[q], x))
                    for x, q in zip(legs, rr, strict=True)
                ]
                stress = st[0] + float(np.mean(st[1:]))
                out.append((int(days[i]), r, side, 1.0, gross, cost, stress))
                open_until[r] = ent + hold
    if not out:
        return empty_trades().assign(root=pd.Series(dtype=str)), n_elig
    df = pd.DataFrame(out, columns=["sess", "root", "side", "w", "gross", "cost", "stress"])
    return df, n_elig


@dataclass(frozen=True, slots=True, kw_only=True)
class EventValues:
    """Per-event clock values of one group (rows = event dates)."""

    days: IntArray
    m: FloatArray
    dy5: dict[str, FloatArray]
    d15: dict[str, FloatArray]


def event_values(rds: Mapping[str, RootDays], days: IntArray, rel: int) -> EventValues:
    """m, dy5_k and D_k (ruling 23) on event ``days``."""

    def mv(root: str, a: int, b: int) -> FloatArray:
        rd = rds[root]
        q = row_index(rd, days)
        ok = q >= 0
        p0 = np.where(ok, rd.px[a][q], np.nan)
        p1 = np.where(ok, rd.px[b][q], np.nan)
        return dy_bp(p1, p0, root)

    return EventValues(
        days=days,
        m=mv("ZF", rel, rel + 300),
        dy5={k: mv(k, rel, rel + 300) for k in EV_PAIRS},
        d15={k: mv(k, rel, hms("15:00")) for k in EV_PAIRS},
    )


def evbeta_trades(
    rds: Mapping[str, RootDays], ev: EventValues, rel: int, rt: Mapping[str, float]
) -> dict[str, pd.DataFrame]:
    """Ruling 25 trades of one group for H1 (exit 15:00) and S1 (exit R + 90 min)."""
    ent = rel + 360
    exits = {"H1": hms("15:00"), "S1": rel + 5400}
    out: dict[str, list[tuple[int, str, float, float, float, float, float]]] = {
        a: [] for a in exits
    }
    zf_rows = row_index(rds["ZF"], ev.days)
    for k in EV_PAIRS:
        u, sdu, _ = evbeta_gaps(ev.m, ev.dy5[k], ev.d15[k])
        k_rows = row_index(rds[k], ev.days)
        for j in range(len(ev.days)):
            if not (np.isfinite(u[j]) and np.isfinite(sdu[j]) and sdu[j] > 0 and u[j] != 0):
                continue
            qk, qf = int(k_rows[j]), int(zf_rows[j])
            if qk < 0 or qf < 0:
                continue
            w = float(np.clip(abs(u[j]) / sdu[j], 0.0, EV_CLIP))
            side = float(np.sign(u[j]))  # +1 = long k's price (its yield ran ahead upward)
            stk = float(stress_rt_bp(rds[k].entry[ent][qk], rds[k].tick_day[qk], k))
            stf = float(stress_rt_bp(rds["ZF"].entry[ent][qf], rds["ZF"].tick_day[qf], "ZF"))
            for arm, x in exits.items():
                ck = float(leg_change(rds[k], np.array([qk]), ent, x)[0])
                cf = float(leg_change(rds["ZF"], np.array([qf]), ent, x)[0])
                if not (np.isfinite(ck) and np.isfinite(cf)):
                    continue
                out[arm].append(
                    (
                        int(ev.days[j]),
                        k,
                        side,
                        w,
                        w * -side * (ck - cf),
                        w * (rt[k] + rt["ZF"]),
                        w * (stk + stf),
                    )
                )
    return {
        a: pd.DataFrame(v, columns=["sess", "root", "side", "w", "gross", "cost", "stress"])
        if v
        else empty_trades().assign(root=pd.Series(dtype=str))
        for a, v in out.items()
    }


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> float:
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (ruling 9)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def nw21_t(x: FloatArray) -> float:
    """Mean / NW lag 21 SE."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = nw_se(v, 21)
    return float(v.mean() / se) if se > 0 else math.nan


def iid_t(x: FloatArray) -> float:
    """Mean / (sd / sqrt(n))."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else math.nan


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if np.isfinite(x) else math.nan


def window_days(all_days: IntArray, name: str) -> IntArray:
    """Sessions of a window."""
    lo, hi = WINDOWS[name]
    return all_days[(all_days >= day_num(lo)) & (all_days <= day_num(hi))]


def daily_series(tr: pd.DataFrame, days: IntArray, col: str = "net") -> FloatArray:
    """Per-session sum of ``col`` on ``days``, zero where no trade."""
    s = tr.groupby("sess")[col].sum() if len(tr) else pd.Series(dtype=float)
    return np.asarray(s.reindex(days, fill_value=0.0).to_numpy(), dtype=float)


def years_of(sess: npt.ArrayLike) -> IntArray:
    """Calendar year of epoch days."""
    return np.asarray(
        pd.to_datetime(np.asarray(sess, dtype=np.int64) * 86400 * NS).year, dtype=np.int64
    )


def window_stats(tr_all: pd.DataFrame, days: IntArray, eom: pd.Series) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only)."""
    tr = tr_all[np.isin(tr_all["sess"], days)].copy()
    tr["net"] = tr["gross"] - tr["cost"]
    tr["net_stress"] = tr["gross"] - tr["stress"]
    n = len(tr)
    out: dict[str, Any] = {"trades": n, "sessions": len(days)}
    if n == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    daily = daily_series(tr, days)
    yrs = years_of(tr["sess"])
    by_year = tr.groupby(yrs)["net"].agg(["size", "mean", "sum"])
    total = float(tr["net"].sum())
    srt = np.sort(daily)
    ex5 = srt[: max(len(daily) - BEST_N, 0)]
    eom_v = eom.reindex(days).fillna(0.0).to_numpy()
    corr = (
        float(np.corrcoef(daily, eom_v)[0, 1]) if daily.std() > 0 and eom_v.std() > 0 else math.nan
    )
    gsum, csum = float(tr["gross"].mean()), float(tr["cost"].mean())
    lo, sh = tr["side"] > 0, tr["side"] < 0
    out |= {
        "gross": r4(gsum),
        "net": r4(tr["net"].mean()),
        "net_stress": r4(tr["net_stress"].mean()),
        "gross_over_rt": r4(gsum / csum) if csum > 0 else math.nan,
        "mean_size": r4(tr["w"].mean()),
        "gross_per_unit": r4(tr["gross"].sum() / tr["w"].sum()),
        "t_floored": r4(floored_t(daily)),
        "t_nw21": r4(nw21_t(daily)),
        "t_floored_gross": r4(floored_t(daily_series(tr, days, "gross"))),
        "t_floored_stress": r4(floored_t(daily_series(tr, days, "net_stress"))),
        "t_iid_trade": r4(iid_t(tr["net"].to_numpy())),
        "sd_net_trade": r4(tr["net"].std(ddof=1)) if n > 1 else math.nan,
        "hit_rate": r4((tr["net"] > 0).mean()),
        "daily_mean": r4(daily.mean()),
        "daily_mean_ex_best5": r4(ex5.mean()) if len(ex5) else math.nan,
        "top5_share": r4(srt[::-1][:BEST_N].sum() / total) if total > 0 else math.nan,
        "corr_eom1": r4(corr),
        "long": {"n": int(lo.sum()), "net": r4(tr.loc[lo, "net"].mean()) if lo.any() else math.nan},
        "short": {
            "n": int(sh.sum()),
            "net": r4(tr.loc[sh, "net"].mean()) if sh.any() else math.nan,
        },
        "by_root": {
            str(k): {"n": len(g), "net": r4(g["net"].mean())} for k, g in tr.groupby("root")
        },
        "by_year": {
            str(y): {"n": int(r["size"]), "net": r4(r["mean"]), "share": r4(r["sum"] / total)}
            for y, r in by_year.iterrows()
        },
        "max_year_share": r4(float((by_year["sum"] / total).max())) if total > 0 else math.nan,
        "trades_per_year": r4(n / (len(days) / 252.0)),
    }
    return out


def l0_gates(dev: Mapping[str, Any], tr_dev: pd.DataFrame) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling 10)."""
    if dev["trades"] == 0:
        return {"pass": False, "underpowered": True, "verdict": "no trades"}
    net = (tr_dev["gross"] - tr_dev["cost"]).to_numpy()
    yrs = years_of(tr_dev["sess"])
    sub = {
        k: r4(float(net[(yrs >= a) & (yrs <= b)].mean()))
        if ((yrs >= a) & (yrs <= b)).any()
        else math.nan
        for k, (a, b) in SUBPERIODS.items()
    }
    pos = sum(1 for v in sub.values() if np.isfinite(v) and v > 0)
    sd = float(np.std(net, ddof=1)) if len(net) > 1 else math.nan
    tpy = dev["trades_per_year"]
    mde = 2.0 * sd / math.sqrt(4.0 * tpy) if tpy else math.nan
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_mean": bool(np.isfinite(mde) and mde <= dev["net"]),
    }
    under = dev["trades"] < UNDERPOWERED_N
    ok = all(g.values())
    verdict = ("pass, underpowered: review" if under else "pass") if ok else "fail"
    return {
        "gates": g,
        "subperiod_net": sub,
        "val_mde": r4(mde),
        "underpowered": under,
        "pass": ok and not under,
        "verdict": verdict,
    }


def book_checks(st: Mapping[str, Mapping[str, Any]], corr_dv: float) -> dict[str, Any]:
    """Batch 16 admission plus the recent check (ruling 11)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return bool(np.isfinite(x) and x > 0)

    c = {
        "dev_net_gt_0": pos(dev.get("net", math.nan)),
        "val_net_gt_0": pos(val.get("net", math.nan)),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5", math.nan)),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5", math.nan)),
        "dev_year_share_le_40": bool(dev.get("max_year_share", math.nan) <= ADMIT_DEV_SHARE),
        "val_year_share_le_60": bool(val.get("max_year_share", math.nan) <= ADMIT_VAL_SHARE),
        "eom_corr_lt_0p3": bool(np.isfinite(corr_dv) and corr_dv < ADMIT_CORR),
        "recent_net_gt_0": pos(rec.get("net", math.nan)),
    }
    return {"checks": c, "candidate": all(c.values()), "eom_corr_devval": r4(corr_dv)}


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted((p, k) for k, p in ps.items() if np.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = r4(run)
    return out


def p_two(t: float) -> float:
    """Two-sided normal p of a t."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if np.isfinite(t) else math.nan


def eom_proxy(zn: RootDays, ses: Sessions) -> pd.Series:
    """EOM-1 proxy daily series on ``ses.base`` (ruling 12)."""
    q = row_index(zn, ses.base)
    p = np.where(q >= 0, zn.px[hms("15:00")][q], np.nan)
    f = np.where(q >= 0, zn.front[q], -1)
    out = np.zeros(len(ses.base))
    for i in range(1, len(ses.base)):
        if ses.month_end_k.get(int(ses.base[i]), 9) > 2 or f[i] != f[i - 1]:
            continue
        if np.isfinite(p[i]) and np.isfinite(p[i - 1]):
            out[i] = -float(dy_bp(p[i], p[i - 1], "ZN"))
    return pd.Series(out, index=ses.base)


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def desk_round_trips() -> dict[str, float]:
    """desk-v1 round trip at USD 3k DV01 per root (ruling 8); never written out."""
    tab = desk_cost.load()
    return {r: float(tab[r].round_trip_bp(DECISION_K)) for r in ROOTS}


def xflow_roll_sessions(days: IntArray) -> frozenset[int]:
    """Ruling 15: sessions flagged ``rolled`` for any root and the session before each."""
    rolled: set[int] = set()
    for r in ROOTS:
        ft = front_table(r)
        rolled |= set(ft.index[ft["rolled"].to_numpy()].tolist())
    pos = {int(d): i for i, d in enumerate(days.tolist())}
    out: set[int] = set()
    for d in rolled:
        if d in pos:
            out.add(d)
            if pos[d] > 0:
                out.add(int(days[pos[d] - 1]))
    return frozenset(out)


def run_xflow(
    rds: Mapping[str, RootDays], ses: Sessions, cal: Calendars, rt: Mapping[str, float]
) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """XFLOW-1 H1, S1, S2 trades and data counts."""
    rolls = xflow_roll_sessions(ses.days)
    clean = np.array([d for d in ses.days.tolist() if d not in rolls], dtype=np.int64)
    n, g = len(clean), len(GRID)
    flow = np.full((n, g, len(ROOTS)), np.nan)
    dy = np.full((n, g, len(ROOTS)), np.nan)
    present = np.zeros((n, len(ROOTS)), dtype=bool)
    starts = (hms("08:30"), *GRID[:-1])
    for k, r in enumerate(ROOTS):
        rd = rds[r]
        q = row_index(rd, clean)
        ok = q >= 0
        present[:, k] = ok
        qq = np.where(ok, q, 0)
        flow[:, :, k] = np.where(ok[:, None], rd.flow[qq], np.nan)
        p_end = np.stack([rd.px[t][qq] for t in GRID], axis=1)
        p_beg = np.stack([rd.px[t][qq] for t in starts], axis=1)
        dy[:, :, k] = np.where(ok[:, None], dy_bp(p_end, p_beg, r), np.nan)
    month_last = frozenset(d for d in ses.month_last)
    hist_ok, trade_ok = grid_masks(clean, cal, month_last)
    sig = xflow_signals(flow, dy, hist_ok, present)
    trig = xflow_triggers(sig)
    arms: dict[str, pd.DataFrame] = {}
    info: dict[str, Any] = {
        "roll_sessions_removed": len(rolls),
        "clean_sessions": n,
        "grid_points_history_eligible_share": r4(float(hist_ok.mean())),
        "triggers_all": int(trig.sum()),
        "triggers_by_root": {r: int(trig[:, :, k].sum()) for k, r in enumerate(ROOTS)},
        "triggers_by_year": {
            str(y): int(trig[years_of(clean) == y].sum()) for y in range(FIRST_YEAR, LAST_YEAR + 1)
        },
        "sessions_with_signal": int(np.isfinite(sig.sd_e).any(axis=1).sum()),
    }
    for arm, hold in XF_HOLD.items():
        tr, n_el = xflow_trades(rds, clean, sig, trig, trade_ok=trade_ok[arm], hold=hold, rt=rt)
        arms[f"XFLOW-1/{arm}/{BUILD}"] = tr
        info[f"triggers_trade_eligible_{arm}"] = n_el
    h1 = arms[f"XFLOW-1/H1/{BUILD}"]
    arms[f"XFLOW-1/S2/{BUILD}"] = h1[h1["root"] == "ZN"].reset_index(drop=True)
    return arms, info


def run_evbeta(
    rds: Mapping[str, RootDays], ses: Sessions, cal: Calendars, rt: Mapping[str, float]
) -> tuple[dict[str, pd.DataFrame], dict[str, Any]]:
    """EVBETA-1 H1 and S1 trades (both groups pooled) and data counts."""
    pieces: dict[str, list[pd.DataFrame]] = {"H1": [], "S1": []}
    info: dict[str, Any] = {}
    sess_set = set(ses.days.tolist())
    for grp, dates in (("0830", cal.bls), ("1000", cal.rel1000)):
        rel = EV_RELEASE[grp]
        days = np.array(sorted(d for d in (day_num(x) for x in dates) if d in sess_set), np.int64)
        ev = event_values(rds, days, rel)
        tr = evbeta_trades(rds, ev, rel, rt)
        for a, lst in pieces.items():
            lst.append(tr[a])
        info[grp] = {
            "event_sessions": len(days),
            "events_listed_to_2024": len(dates),
            "valid_history_events": {
                k: int((np.isfinite(ev.m) & np.isfinite(ev.dy5[k]) & np.isfinite(ev.d15[k])).sum())
                for k in EV_PAIRS
            },
        }
    info["rel1000_january_uncertain_dates"] = cal.rel1000_uncertain
    arms = {
        f"EVBETA-1/{a}/{BUILD}": pd.concat(v, ignore_index=True).sort_values("sess", kind="stable")
        for a, v in pieces.items()
    }
    return arms, info


def main() -> None:
    """Run both cards and write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cal = load_calendars()
    rt = desk_round_trips()
    years = range(FIRST_YEAR, LAST_YEAR + 1)
    rds = {
        r: build_root(r, years if r != "TN" else range(TN_START.year, LAST_YEAR + 1)) for r in ROOTS
    }
    ses = session_list(rds["ZN"], cal)
    eom = eom_proxy(rds["ZN"], ses)
    xf_arms, xf_info = run_xflow(rds, ses, cal, rt)
    ev_arms, ev_info = run_evbeta(rds, ses, cal, rt)
    arms = xf_arms | ev_arms
    stats = {
        n: {w: window_stats(tr, window_days(ses.days, w), eom) for w in WINDOWS}
        for n, tr in arms.items()
    }
    dv = np.concatenate([window_days(ses.days, "development"), window_days(ses.days, "validation")])
    eom_dv = eom.reindex(dv).fillna(0.0).to_numpy()
    gates: dict[str, Any] = {}
    book: dict[str, Any] = {}
    for name, tr in arms.items():
        tr_dev = tr[np.isin(tr["sess"], window_days(ses.days, "development"))]
        gates[name] = l0_gates(stats[name]["development"], tr_dev)
        d = daily_series(tr.assign(net=tr["gross"] - tr["cost"]), dv)
        c = float(np.corrcoef(d, eom_dv)[0, 1]) if d.std() > 0 else math.nan
        book[name] = book_checks(stats[name], c)
    holm_p = {
        card: {
            w: holm(
                {
                    n: p_two(stats[n][w].get("t_floored", math.nan))
                    for n in arms
                    if n.startswith(card)
                }
            )
            for w in WINDOWS
        }
        for card in ("XFLOW-1", "EVBETA-1")
    }
    results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "max_session_loaded": max(SEALED_MAX).isoformat(),
        "sessions": dict(ses.counts),
        "ticks": {r: {str(y): t for y, t in rds[r].ticks.items()} for r in ROOTS},
        "xflow_data": xf_info,
        "evbeta_data": ev_info,
        "stats": stats,
        "l0": gates,
        "book": book,
        "holm": holm_p,
    }
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")
    write_trials(stats, gates, book, holm_p, code)


def clean(x: Any) -> Any:
    """JSON-safe copy: NaN to None, numpy scalars to Python."""
    if isinstance(x, Mapping):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def write_trials(
    stats: Mapping[str, Mapping[str, Mapping[str, Any]]],
    gates: Mapping[str, Mapping[str, Any]],
    book: Mapping[str, Mapping[str, Any]],
    holm_p: Mapping[str, Mapping[str, Mapping[str, float]]],
    code: str,
) -> None:
    """One row per arm x sample x metric (no nulls; no cost parameter)."""
    metrics: Sequence[tuple[str, str, str]] = (
        ("trades", "n", "count"),
        ("gross", "gross_bp_per_trade", "bp"),
        ("net", "net_bp_per_trade", "bp"),
        ("net_stress", "stress_net_bp_per_trade", "bp"),
        ("gross_over_rt", "trade_gross_over_rt", "ratio"),
        ("t_iid_trade", "trade_t", "t"),
        ("hit_rate", "trade_hit_rate", "ratio"),
        ("daily_mean", "daily_net_mean_bp", "bp"),
        ("t_floored", "daily_t_floored", "t"),
        ("t_nw21", "daily_t_nw21", "t"),
        ("t_floored_gross", "gross_daily_t_floored", "t"),
        ("t_floored_stress", "stress_daily_t_floored", "t"),
        ("corr_eom1", "corr_eom1", "corr"),
        ("top5_share", "trade_top5_share", "ratio"),
    )
    rows: list[dict[str, Any]] = []

    def row(key: tuple[str, str], metric: str, value: float, unit: str, n: int) -> None:
        name, sample = key
        if np.isfinite(value):
            rows.append(
                {
                    "candidate_id": name, "run_id": RUN_ID, "sample": sample, "metric": metric,
                    "value": round(float(value), 6), "unit": unit, "n_obs": n,
                    "cost_id": COST_ID, "code": code, "status": "ok", "note": NOTE,
                }
            )  # fmt: skip

    for name, by_w in stats.items():
        card = name.split("/")[0]
        for w, st in by_w.items():
            n = int(st["trades"])
            for key, metric, unit in metrics:
                row((name, w), metric, float(st.get(key, math.nan)), unit, n)
            for k in ("long", "short"):
                if k in st:
                    row((name, w), f"{k}_net_bp_per_trade", float(st[k]["net"]), "bp", st[k]["n"])
            for y, v in st.get("by_year", {}).items():
                row((name, w), f"net_bp_per_trade_{y}", float(v["net"]), "bp", int(v["n"]))
            row((name, w), "holm_p", float(holm_p[card][w].get(name, math.nan)), "p", n)
        dev_n = int(by_w["development"]["trades"])
        row((name, "development"), "l0_pass", float(gates[name]["pass"]), "pass", dev_n)
        mde = float(gates[name].get("val_mde", math.nan))
        row((name, "development"), "validation_mde_bp_per_trade", mde, "bp", dev_n)
        val_n = int(by_w["validation"]["trades"])
        row((name, "validation"), "book_candidate", float(book[name]["candidate"]), "pass", val_n)
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
