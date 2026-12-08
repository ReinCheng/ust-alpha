# ruff: noqa: PD013, PLR0911, PLR0915, PLR0917
"""L0 batch 34 screen A (Claude): SETMOM-1 (futures) and DEMIN-1, DLVSTAT-1 (cash).

Binding: ``research/signals/L0/batch_2026-12-08_b34_setmom.md``; SETREV-1's signal in
``research/ideas/gap_scan_2026-12-08/CARDS.md`` (Rank 1); DEMIN-1 (Rank 8), DLVSTAT-1 (Rank 7) and
section 2 of ``CARDS_round2.md``; the common rules of ``batch_2026-12-08_b31_clocks.md``. The
numbered rulings (F, C, D, L) are in ``REPORT.md`` and were written before any return was
computed. Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b34a/run_b34a.py

Futures: ``data/norm/v1/ohlcv-1s`` (ZN, UB) for partition years up to 2024, filtered on
``session_date < 2025-01-01`` before loading. Cash: the ``ustalpha.cashrv`` readers per window.
Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only, no price level, no
trade ledger, no cost parameter.
"""

import hashlib
import json
import math
import tempfile
from bisect import bisect_left
from collections import Counter
from collections.abc import Callable, Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, time, timedelta
from functools import cache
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
from dateutil.easter import easter
from dateutil.relativedelta import relativedelta

from ustalpha.cashrv import cards, curve, events, financing, marks, pnl, windows
from ustalpha.cashrv.dated import read_delivery_state, read_survey_basis
from ustalpha.cashrv.windows import EARLY_CLOSES
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data import basis, cash
from ustalpha.eval import desk_cost
from ustalpha.screen.verdict import long_run_sd
from ustalpha.studies.roll2 import first_notice_day

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Row = dict[str, str | int | float]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)
LAST_YEAR: Final = 2024
FIRST_YEAR: Final = 2010
NOTE: Final = "L0 batch 34 screen A (Claude); rulings in L0/claude/b34a/REPORT.md"
SEALED_MAX: list[date] = []  # latest futures session loaded (seal evidence; checked by a test)

# ============================================================================== futures: SETMOM-1

DURATION: Final[dict[str, float]] = {"ZN": 6.3, "UB": 22.0}
TICK: Final[dict[str, float]] = {"ZN": 1 / 64, "UB": 1 / 32}
POINT_USD: Final = 1000.0
FEE_USD_SIDE: Final = 1.25
FUT_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
Z_N: Final = 60
Z_MIN: Final = 2.0
STALE_S: Final = 300
FILL_WAIT_S: Final = 60
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
BEST_N: Final = 5
SHARE_FIRST: Final = 0.40
SHARE_SECOND: Final = 0.60
ADMIT_CORR: Final = 0.30
NS: Final = 1_000_000_000
SPECIAL_EARLY: Final = frozenset({date(2012, 10, 29), date(2012, 10, 30), date(2018, 12, 5)})
DQ_GAPS: Final = frozenset(
    {date(2014, 10, 3), date(2020, 2, 27), date(2020, 2, 28), date(2020, 6, 30)}
)


def hms(text: str) -> int:
    """Seconds after New York midnight of ``"HH:MM"`` or ``"HH:MM:SS"``."""
    t = time.fromisoformat(text)
    return t.hour * 3600 + t.minute * 60 + t.second


CLOCKS: Final[dict[str, int]] = {
    k: hms(v)
    for k, v in {
        "0820": "08:20",
        "1455": "14:55",
        "145959": "14:59:59",
        "1500": "15:00",
        "150005": "15:00:05",
        "150030": "15:00:30",
        "1501": "15:01",
        "1515": "15:15",
        "1530": "15:30",
        "1600": "16:00",
        "1700": "17:00",
    }.items()
}
ENTRIES: Final[tuple[str, ...]] = ("150030", "150005", "1501")
EXITS: Final[dict[str, tuple[str, ...]]] = {
    "150030": ("1515", "1530", "1600"),
    "150005": ("1600",),
    "1501": ("1600",),
}


def _observed(h: date) -> date:
    """Federal observance of a fixed-date holiday (Saturday -> Friday, Sunday -> Monday)."""
    if h.weekday() == 5:
        return h - timedelta(days=1)
    if h.weekday() == 6:
        return h + timedelta(days=1)
    return h


def _last_weekday_before(h: date, skip: date) -> date:
    """The last weekday strictly before ``h`` that is not ``skip``."""
    d = h - timedelta(days=1)
    while d.weekday() >= 5 or d == skip:
        d -= timedelta(days=1)
    return d


def sifma_early_closes(year: int) -> set[date]:
    """SIFMA's recurring 14:00 early closes of one year (batch 31 screen A ruling 8b)."""
    out = {easter(year) - timedelta(days=3)}
    m = date(year, 5, 31)
    while m.weekday() != 0:
        m -= timedelta(days=1)
    out.add(m - timedelta(days=3))
    t = date(year, 11, 1)
    while t.weekday() != 3:
        t += timedelta(days=1)
    out.add(t + timedelta(days=22))
    for h in (date(year, 7, 4), date(year, 12, 25)):
        out.add(_last_weekday_before(h, _observed(h)))
    ny = date(year + 1, 1, 1)
    obs = ny + timedelta(days=1) if ny.weekday() == 6 else ny
    out.add(_last_weekday_before(ny, obs))
    return out


def early_close_list() -> frozenset[date]:
    """SIFMA early closes 2010-2024: rule for 2010-2017, the repository list for 2018-2024."""
    rule = {d for y in range(FIRST_YEAR, 2018) for d in sifma_early_closes(y) if d.year < 2018}
    listed = {d for d in EARLY_CLOSES if d.year <= LAST_YEAR}
    return frozenset(rule | listed | SPECIAL_EARLY)


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """Front-contract bars of one root sorted by start (``ts`` ns UTC, ``sess`` epoch days)."""

    ts: IntArray
    cl: FloatArray
    vol: FloatArray
    sess: IntArray


def day_num(d: date) -> int:
    """Epoch day number of a date."""
    return (d - date(1970, 1, 1)).days


def num_day(n: int) -> date:
    """Date of an epoch day number."""
    return date(1970, 1, 1) + timedelta(days=int(n))


def ny_ts(days: npt.ArrayLike, secs: npt.ArrayLike) -> IntArray:
    """UTC ns of New York wall-clock ``secs`` after midnight on epoch ``days`` (vectorised)."""
    d = np.asarray(days, dtype=np.int64)
    s = np.broadcast_to(np.asarray(secs, dtype=np.int64), d.shape)
    naive = pd.DatetimeIndex((d * 86400 + s) * NS)
    return np.asarray(naive.tz_localize(NY).tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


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


def front_map(root: str) -> dict[int, int]:
    """Session (epoch day) -> front instrument id from ``rolls_volume.parquet``."""
    r = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "rolls_volume.parquet", filters=[("root", "==", root)]
    )
    r = r[r["session_date"] < pd.Timestamp(SEAL)]
    return {
        day_num(pd.Timestamp(s).date()): int(f)
        for s, f in zip(r["session_date"], r["front_id"], strict=True)
        if pd.notna(f)
    }


def read_year(root: str, year: int, fronts: Mapping[int, int]) -> tuple[Tape, pd.DataFrame]:
    """One session-year of a root: the front tape and every instrument's last price before 15:00.

    Partitions after 2024 are never opened; rows are filtered on session year and the seal at read
    time (F1).
    """
    if year > LAST_YEAR:
        msg = f"year {year} is sealed"
        raise AssertionError(msg)
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1s" / f"root={root}"
    files = [
        str(p)
        for y in (year, year + 1)
        if y <= LAST_YEAR
        for p in sorted((base / f"year={y}").glob("*.parquet"))
    ]
    empty = Tape(
        ts=np.empty(0, np.int64), cl=np.empty(0), vol=np.empty(0), sess=np.empty(0, np.int64)
    )
    if not files:
        return empty, pd.DataFrame(columns=["sess", "iid", "px1500"])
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
    cl = np.asarray(tab["close"].to_numpy(), dtype=float)
    vol = np.asarray(tab["volume"].to_numpy(), dtype=float)
    order = np.lexsort((iid, ts))
    ts, iid, cl, vol, sess = ts[order], iid[order], cl[order], vol[order], sess[order]
    usess = np.unique(sess)
    pos = np.searchsorted(usess, sess)
    row_t = ny_ts(usess, CLOCKS["1500"])[pos]
    win = (ts < row_t) & (ts >= row_t - STALE_S * NS)
    p15 = (
        pd.DataFrame({"sess": sess[win], "iid": iid[win], "px1500": cl[win]})
        .groupby(["sess", "iid"], sort=True)
        .last()
        .reset_index()
    )
    want = np.array([fronts.get(int(s), -1) for s in usess], dtype=np.int64)[pos]
    keep = iid == want
    return Tape(ts=ts[keep], cl=cl[keep], vol=vol[keep], sess=sess[keep]), p15


def px_before(tape: Tape, q_sess: IntArray, q_ts: IntArray) -> tuple[FloatArray, IntArray]:
    """Close and start of the last bar starting before ``q_ts`` in session ``q_sess`` (F1)."""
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
    """Entry (F1): px(E) if printed at or after the decision, else the next trade within 60 s."""
    pb, tb = px_before(tape, q_sess, t_entry)
    pa_, ta = px_after(tape, q_sess, t_entry)
    use_b = (tb >= 0) & (tb >= t_dec)
    use_a = ~use_b & (ta >= 0) & (ta - t_entry <= FILL_WAIT_S * NS)
    px = np.where(use_b, pb, np.where(use_a, pa_, np.nan))
    te = np.where(use_b, tb, np.where(use_a, ta, -1))
    return np.asarray(px, dtype=float), np.asarray(te, dtype=np.int64)


def fill_exit(
    tape: Tape, q_sess: IntArray, t_exit: IntArray, px_in: FloatArray, t_in: IntArray
) -> FloatArray:
    """Exit price px(X); the entry price when no trade follows the entry bar (F1)."""
    pb, tb = px_before(tape, q_sess, t_exit)
    return np.asarray(np.where((tb > t_in) & np.isfinite(pb), pb, px_in), dtype=float)


@dataclass(slots=True, kw_only=True)
class RootDays:
    """Per-session values of one root, keyed by epoch day (sorted)."""

    root: str
    days: IntArray = field(default_factory=lambda: np.empty(0, np.int64))
    px: dict[str, FloatArray] = field(default_factory=dict)
    tb: dict[str, IntArray] = field(default_factory=dict)
    entry: dict[str, FloatArray] = field(default_factory=dict)
    exit_px: dict[str, FloatArray] = field(default_factory=dict)
    p15: pd.DataFrame = field(default_factory=pd.DataFrame)


def build_days(root: str, years: Iterable[int]) -> RootDays:
    """Clock prices and entry and exit fills for every session of a root (F1)."""
    fronts = front_map(root)
    out = RootDays(root=root)
    days_l: list[IntArray] = []
    px_l: dict[str, list[FloatArray]] = {k: [] for k in CLOCKS}
    tb_l: dict[str, list[IntArray]] = {k: [] for k in CLOCKS}
    en_l: dict[str, list[FloatArray]] = {}
    ex_l: dict[str, list[FloatArray]] = {}
    p15_l: list[pd.DataFrame] = []
    for y in years:
        tape, p15 = read_year(root, y, fronts)
        if len(tape.ts) == 0:
            continue
        days = np.unique(tape.sess)
        days_l.append(days)
        p15_l.append(p15)
        qt = {k: ny_ts(days, s) for k, s in CLOCKS.items()}
        for k in CLOCKS:
            p, tb = px_before(tape, days, qt[k])
            px_l[k].append(p)
            tb_l[k].append(tb)
        for ent in ENTRIES:
            p_in, t_in = fill_entry(tape, days, qt["1500"], qt[ent])
            en_l.setdefault(ent, []).append(p_in)
            for ex in EXITS[ent]:
                ex_l.setdefault(f"{ent}>{ex}", []).append(fill_exit(tape, days, qt[ex], p_in, t_in))
    out.days = np.concatenate(days_l) if days_l else np.empty(0, np.int64)
    for k in CLOCKS:
        tb = np.concatenate(tb_l[k])
        t_clock = ny_ts(out.days, CLOCKS[k])
        fresh = (tb >= 0) & (t_clock - tb <= STALE_S * NS)
        out.px[k] = np.where(fresh, np.concatenate(px_l[k]), np.nan)
        out.tb[k] = tb
    out.entry = {k: np.concatenate(v) for k, v in en_l.items()}
    out.exit_px = {k: np.concatenate(v) for k, v in ex_l.items()}
    out.p15 = pd.concat(p15_l, ignore_index=True) if p15_l else pd.DataFrame()
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionInfo:
    """Session list and the common exclusions (F1, F2)."""

    days: IntArray
    common_bad: frozenset[int]
    month_end: Mapping[int, int]  # session -> k where 0 = E, 1 = E-1, ...; only k <= 3
    reasons: Mapping[str, int]


def month_end_map(days: IntArray) -> dict[int, int]:
    """Session -> position from the month's last session (0 = E), for the last four (F2)."""
    ser = pd.Series(days, index=pd.to_datetime(days * 86400 * NS))
    out: dict[int, int] = {}
    for _, g in ser.groupby([ser.index.year, ser.index.month]):
        v = g.to_numpy()
        for k in range(min(4, len(v))):
            out[int(v[-1 - k])] = k
    return out


def session_info(zn: RootDays, fomc: Collection[date], early: Collection[date]) -> SessionInfo:
    """Trading sessions from ZN bars and the common exclusion set (batch 31 screen A rules)."""
    t0820 = ny_ts(zn.days, CLOCKS["0820"])
    t1500 = ny_ts(zn.days, CLOCKS["1500"])
    has_day = (zn.tb["1500"] >= t0820) & (zn.tb["1500"] < t1500)
    anyset = set(zn.days[has_day].tolist())
    early_bars = {
        int(d)
        for d, tb, t15 in zip(zn.days, zn.tb["1700"], t1500, strict=True)
        if int(d) in anyset and tb < t15
    }
    days = np.array(sorted(anyset - early_bars), dtype=np.int64)
    dayset = set(days.tolist())
    eves: set[int] = set()
    for d in days.tolist():
        nxt = num_day(d) + timedelta(days=1)
        while nxt.weekday() >= 5:
            nxt += timedelta(days=1)
        if day_num(nxt) not in anyset and nxt < SEAL:
            eves.add(d)
    f = {day_num(d) for d in fomc}
    s = {day_num(d) for d in early}
    dq = {day_num(d) for d in DQ_GAPS}
    bad = (f | s | early_bars | eves | dq) & dayset
    reasons = {
        "fomc": len(f & dayset),
        "sifma_early": len(s & dayset),
        "cme_early_bars": len(early_bars),
        "closure_eve": len(eves),
        "data_quality": len(dq & dayset),
        "excluded_total": len(bad),
        "sessions": len(days),
    }
    return SessionInfo(
        days=days, common_bad=frozenset(bad), month_end=month_end_map(days), reasons=reasons
    )


def rolling_sd_before(
    hist_days: IntArray, hist_vals: FloatArray, query_days: IntArray, n: int = Z_N
) -> FloatArray:
    """Sample sd of the ``n`` history values strictly before each query day (NaN if fewer)."""
    order = np.argsort(hist_days)
    hd, hv = hist_days[order], hist_vals[order]
    r = pd.Series(hv).rolling(n).std(ddof=1).to_numpy()
    k = np.searchsorted(hd, query_days, side="left") - 1
    out = np.full(len(query_days), np.nan)
    ok = k >= n - 1
    out[ok] = r[k[ok]]
    return out


def zscores(days: IntArray, s: FloatArray, hist_ok: BoolArray, trade_ok: BoolArray) -> FloatArray:
    """Z = s / sd of the previous 60 history sessions (F3); NaN outside ``trade_ok``."""
    h = hist_ok & np.isfinite(s)
    sd = rolling_sd_before(days[h], s[h], days)
    return np.where(trade_ok & np.isfinite(s) & (sd > 0), s / sd, np.nan)


def ybp(p1: FloatArray, p0: FloatArray, root: str) -> FloatArray:
    """Yield-bp equivalent of a price change (positive = price up): 1e4 (p1/p0 - 1) / D."""
    return np.asarray((p1 / p0 - 1.0) * 1e4 / DURATION[root], dtype=float)


def stress_bp(px: FloatArray, root: str) -> FloatArray:
    """One tick plus USD 1.25 per contract, each side, round trip, bp of yield (F4)."""
    tick = 2.0 * TICK[root] / px * 1e4 / DURATION[root]
    fee = 2.0 * FEE_USD_SIDE / (px * POINT_USD * DURATION[root] * 1e-4)
    return np.asarray(tick + fee, dtype=float)


def follow_trades(
    rd: RootDays,
    hist_ok: BoolArray,
    trade_ok: BoolArray,
    rt_bp: float,
    *,
    entry: str = "150030",
    exit_: str = "1600",
) -> pd.DataFrame:
    """SETMOM-1 trades: side = +sign(s) when |z| >= 2 (F3), with gross, cost and stress bp."""
    s = ybp(rd.px["145959"], rd.px["1455"], rd.root)
    z = zscores(rd.days, s, hist_ok, trade_ok)
    fire = np.isfinite(z) & (np.abs(z) >= Z_MIN) & (s != 0)
    side = np.where(fire, np.sign(s), np.nan)
    p_in = rd.entry[entry]
    gross = side * ybp(rd.exit_px[f"{entry}>{exit_}"], p_in, rd.root)
    ok = np.isfinite(gross) & np.isfinite(side)
    return pd.DataFrame(
        {
            "sess": rd.days[ok],
            "side": side[ok],
            "gross": gross[ok],
            "cost": np.full(int(ok.sum()), rt_bp),
            "stress": stress_bp(p_in, rd.root)[ok],
        }
    )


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
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (F5)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def iid_t(x: FloatArray) -> float:
    """Mean / (sd / sqrt(n)) of per-trade values."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(len(v)))) if sd > 0 else math.nan


def fut_window_days(all_days: IntArray, name: str) -> IntArray:
    """Sessions of a futures window."""
    lo, hi = FUT_WINDOWS[name]
    return all_days[(all_days >= day_num(lo)) & (all_days <= day_num(hi))]


def daily_series(tr: pd.DataFrame, days: IntArray, col: str = "net") -> FloatArray:
    """Per-session sum of ``col`` on ``days``, zero where no trade (F5)."""
    s = tr.groupby("sess")[col].sum() if len(tr) else pd.Series(dtype=float)
    return np.asarray(s.reindex(days, fill_value=0.0).to_numpy(), dtype=float)


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if np.isfinite(x) else math.nan


def fut_window_stats(tr: pd.DataFrame, days: IntArray) -> dict[str, Any]:
    """Every per-window statistic of one futures arm (aggregates only)."""
    tr = tr[np.isin(tr["sess"], days)].assign(
        net=lambda f: f["gross"] - f["cost"], net_stress=lambda f: f["gross"] - f["stress"]
    )
    n = len(tr)
    out: dict[str, Any] = {"trades": n, "sessions": len(days)}
    if n == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    daily = daily_series(tr, days)
    yrs = pd.to_datetime(tr["sess"] * 86400 * NS).dt.year.to_numpy()
    by_year = tr.groupby(yrs)["net"].agg(["size", "mean", "sum"])
    total = float(tr["net"].sum())
    srt = np.sort(daily)
    long_, short_ = tr["side"] > 0, tr["side"] < 0
    return out | {
        "gross": r4(tr["gross"].mean()),
        "round_trip": r4(tr["cost"].mean()),
        "net": r4(tr["net"].mean()),
        "net_stress": r4(tr["net_stress"].mean()),
        "t_floored": r4(floored_t(daily)),
        "t_floored_stress": r4(floored_t(daily_series(tr, days, "net_stress"))),
        "t_iid_trade": r4(iid_t(tr["net"].to_numpy())),
        "t_gross_floored": r4(floored_t(daily_series(tr, days, "gross"))),
        "hit_rate": r4((tr["net"] > 0).mean()),
        "net_sum": r4(total),
        "daily_mean": r4(daily.mean()),
        "daily_mean_ex_best5": r4(srt[: max(len(srt) - BEST_N, 0)].mean()),
        "top5_share": r4(srt[::-1][:BEST_N].sum() / total) if total > 0 else math.nan,
        "long": {"n": int(long_.sum()), "net": r4(tr.loc[long_, "net"].mean())},
        "short": {"n": int(short_.sum()), "net": r4(tr.loc[short_, "net"].mean())},
        "by_year": {
            str(y): {"n": int(r["size"]), "net": r4(r["mean"]), "share": r4(r["sum"] / total)}
            for y, r in by_year.iterrows()
        },
        "max_year_share": r4(float((by_year["sum"] / total).max())) if total > 0 else math.nan,
    }


def _pos(x: Any) -> bool:
    return bool(isinstance(x, float | int) and np.isfinite(x) and x > 0)


def setmom_pass(st: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """The batch-34 pass rule (F6) on validation and recent."""
    val, rec = st["validation"], st["recent"]
    g = {
        "val_net_gt_0": _pos(val.get("net", math.nan)),
        "val_t_floored_ge_2": bool(val.get("t_floored", math.nan) >= T_GATE),
        "recent_net_gt_0": _pos(rec.get("net", math.nan)),
        "val_gross_ge_3x_rt": bool(
            val.get("gross", math.nan) >= GROSS_MULTIPLE * val.get("round_trip", math.nan)
        ),
    }
    return {"gates": g, "pass": all(g.values())}


def admission_checks(
    first: Mapping[str, Any], second: Mapping[str, Any], corr: float, recent: Mapping[str, Any]
) -> dict[str, bool]:
    """Batch-16 admission on two windows (first as development) plus recent net > 0 (F7)."""
    return {
        "first_net_gt_0": _pos(first.get("net", math.nan)),
        "first_t_ge_1": bool(first.get("t_floored", math.nan) >= ADMIT_T),
        "first_ex_best5_gt_0": _pos(first.get("daily_mean_ex_best5", math.nan)),
        "first_year_share_le_40": bool(first.get("max_year_share", math.nan) <= SHARE_FIRST),
        "second_net_gt_0": _pos(second.get("net", math.nan)),
        "second_ex_best5_gt_0": _pos(second.get("daily_mean_ex_best5", math.nan)),
        "second_year_share_le_60": bool(second.get("max_year_share", math.nan) <= SHARE_SECOND),
        "eom_corr_lt_0p3": bool(np.isfinite(corr) and corr < ADMIT_CORR),
        "recent_net_gt_0": _pos(recent.get("net", math.nan)),
    }


def desk_round_trips() -> dict[str, float]:
    """desk-v1 round trip at USD 3k DV01 for ZN and UB (F4); never written out."""
    a = desk_cost.parse((DATA_DIR / "studies" / "l0b30" / "desk_cost.toml").read_text())
    b = desk_cost.parse((DATA_DIR / "studies" / "l0b11" / "desk_cost.toml").read_text())
    for r in set(a) & set(b):
        if a[r] != b[r]:
            msg = f"desk tables differ for {r}"
            raise AssertionError(msg)
    return {
        "ZN": float(a["ZN"].round_trip_bp(desk_cost.DECISION_K)),
        "UB": float(b["UB"].round_trip_bp(desk_cost.DECISION_K)),
    }


def fut_eom_proxy(zn: RootDays, info: SessionInfo) -> FloatArray:
    """EOM-1 proxy daily series on ``info.days`` (F8)."""
    fronts = front_map("ZN")
    p15 = zn.p15.set_index(["sess", "iid"])["px1500"]
    days = info.days
    out = np.zeros(len(days))
    for i in range(1, len(days)):
        d = int(days[i])
        if info.month_end.get(d, 9) > 2:
            continue
        f = fronts.get(d)
        a = p15.get((int(days[i - 1]), f), math.nan)
        b = p15.get((d, f), math.nan)
        if np.isfinite(a) and np.isfinite(b):
            out[i] = (b / a - 1.0) * 1e4 / DURATION["ZN"]
    return out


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


def run_setmom(code: str) -> tuple[dict[str, Any], list[Row]]:
    """SETMOM-1 H1, S1, S2 and the reported arms on the three futures windows."""
    fomc = frozenset(
        pd.to_datetime(
            pd.read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv")["date"]
        ).dt.date.tolist()
    )
    rt = desk_round_trips()
    years = range(FIRST_YEAR, LAST_YEAR + 1)
    rd = {r: build_days(r, years) for r in ("ZN", "UB")}
    info = session_info(rd["ZN"], fomc, early_close_list())
    sessions = set(info.days.tolist())
    lo = day_num(FUT_WINDOWS["development"][0])

    def ok_mask(r: RootDays, *, month_end: bool | None) -> BoolArray:
        """Common exclusions; month_end False = drop E-3..E, True = only E-3..E, None = keep."""
        out = np.zeros(len(r.days), dtype=bool)
        for i, d in enumerate(r.days.tolist()):
            me = info.month_end.get(d, 9) <= 3
            out[i] = (
                d in sessions
                and d not in info.common_bad
                and d >= lo
                and (month_end is None or me == month_end)
            )
        return out

    arms: dict[str, pd.DataFrame] = {}
    arm_rt: dict[str, float] = {}
    zn, ub = rd["ZN"], rd["UB"]
    h_zn, h_ub = ok_mask(zn, month_end=False), ok_mask(ub, month_end=False)
    arms["SETMOM-1/H1/zn1600"] = follow_trades(zn, h_zn, h_zn, rt["ZN"])
    arms["SETMOM-1/S1/zn1530"] = follow_trades(zn, h_zn, h_zn, rt["ZN"], exit_="1530")
    arms["SETMOM-1/S2/ub1600"] = follow_trades(ub, h_ub, h_ub, rt["UB"])
    arms["SETMOM-1/R/zn1515"] = follow_trades(zn, h_zn, h_zn, rt["ZN"], exit_="1515")
    arms["SETMOM-1/R/zn1600-lat5s"] = follow_trades(zn, h_zn, h_zn, rt["ZN"], entry="150005")
    arms["SETMOM-1/R/zn1600-lat60s"] = follow_trades(zn, h_zn, h_zn, rt["ZN"], entry="1501")
    me = ok_mask(zn, month_end=True)
    arms["SETMOM-1/R/zn1600-monthend"] = follow_trades(zn, h_zn, me, rt["ZN"])
    for k in arms:
        arm_rt[k] = rt["UB"] if "/ub" in k else rt["ZN"]

    eom = pd.Series(fut_eom_proxy(zn, info), index=info.days)
    wdays = {w: fut_window_days(info.days, w) for w in FUT_WINDOWS}
    stats = {n: {w: fut_window_stats(tr, wdays[w]) for w in FUT_WINDOWS} for n, tr in arms.items()}
    vr = np.concatenate([wdays["validation"], wdays["recent"]])
    dv = np.concatenate([wdays["development"], wdays["validation"]])
    verdict: dict[str, Any] = {}
    for n, tr in arms.items():
        tr2 = tr.assign(net=tr["gross"] - tr["cost"])

        def corr(days: IntArray, tr2: pd.DataFrame = tr2) -> float:
            d = daily_series(tr2, days)
            e = eom.reindex(days).to_numpy()
            return float(np.corrcoef(d, e)[0, 1]) if d.std() > 0 and e.std() > 0 else math.nan

        st = stats[n]
        c_vr, c_dv = corr(vr), corr(dv)
        adm = admission_checks(st["validation"], st["recent"], c_vr, st["recent"])
        lit = admission_checks(st["development"], st["validation"], c_dv, st["recent"])
        verdict[n] = {
            "pass_rule": setmom_pass(st),
            "admission_val_recent": {"checks": adm, "candidate": all(adm.values())},
            "admission_literal_dev_val": {"checks": lit, "candidate": all(lit.values())},
            "eom_corr_val_recent": r4(c_vr),
            "eom_corr_dev_val": r4(c_dv),
            "eom_corr_by_window": {w: r4(corr(wdays[w])) for w in FUT_WINDOWS},
            "round_trip_bp": r4(arm_rt[n]),
        }
    main = ["SETMOM-1/H1/zn1600", "SETMOM-1/S1/zn1530", "SETMOM-1/S2/ub1600"]
    holm_p = {
        w: holm({n: p_two(stats[n][w].get("t_floored", math.nan)) for n in main})
        for w in FUT_WINDOWS
    }
    results = {
        "max_session_loaded": max(SEALED_MAX).isoformat(),
        "sessions": info.reasons,
        "month_end_sessions_excluded": int(
            sum(1 for d in sessions if info.month_end.get(d, 9) <= 3)
        ),
        "stats": stats,
        "verdict": verdict,
        "holm_two_sided": holm_p,
    }
    rows: list[Row] = []
    metrics = (
        ("trades", "count"),
        ("gross", "bp"),
        ("net", "bp"),
        ("t_floored", "t"),
        ("t_iid_trade", "t"),
        ("net_stress", "bp"),
        ("top5_share", "ratio"),
    )
    for n, by_w in stats.items():
        for w, st in by_w.items():
            for key, unit in metrics:
                v = st.get(key, math.nan)
                if isinstance(v, float | int) and np.isfinite(v):
                    rows.append(_row(n, w, code, key, float(v), unit, int(st["trades"])))
        val_n, rec_n = int(by_w["validation"]["trades"]), int(by_w["recent"]["trades"])
        v = verdict[n]
        rows.append(
            _row(n, "validation", code, "pass_rule", float(v["pass_rule"]["pass"]), "pass", val_n)
        )
        rows.append(
            _row(
                n, "validation", code, "book_candidate",
                float(v["admission_val_recent"]["candidate"]), "pass", val_n,
            )
        )  # fmt: skip
        rows.append(
            _row(n, "recent", code, "recent_net_gt_0",
                 float(v["admission_val_recent"]["checks"]["recent_net_gt_0"]), "pass", rec_n)
        )  # fmt: skip
        rows.append(
            _row(n, "validation", code, "eom1_proxy_corr_val_recent",
                 float(v["eom_corr_val_recent"]), "corr", val_n + rec_n)
        )  # fmt: skip
    return results, [r for r in rows if np.isfinite(float(r["value"]))]


def _row(cid: str, sample: str, code: str, metric: str, value: float, unit: str, n: int) -> Row:
    """One trials.jsonl row (fields as the existing rows; no nulls)."""
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": round(float(value), 6),
        "unit": unit,
        "n_obs": int(n),
        "cost_id": COST_ID,
        "code": code,
        "status": "ok",
        "note": NOTE,
    }


# ============================================================================== cash: common

SAMPLES: Final = ("development", "validation", "recent")
PREVIOUS: Final = {"validation": "development", "recent": "validation"}
MIN_TRADES: Final = 100
EOM_TARGET_YEARS: Final = 5.0
DEMIN_LOOKBACK: Final = 10
DEMIN_HOLD: Final = 10
DEMIN_PAIR_HOLD: Final = 20
DEMIN_MIN_YEARS: Final = 2
DEMIN_GAP_PTS: Final = 0.5
DEMIN_RATE: Final = 0.25
DLV_ENTRY: Final = 12
DLV_ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
NOMINAL: Final = ("note", "bond")


@cache
def full_years(settle: date, maturity: date) -> int:
    """Complete calendar years from ``settle`` to ``maturity`` (D1; relativedelta)."""
    k = maturity.year - settle.year
    while k > 0 and settle + relativedelta(years=k) > maturity:
        k -= 1
    return max(k, 0)


def full_years_vec(settle: Iterable[Any], maturity: Iterable[Any]) -> IntArray:
    """Vectorised ``full_years`` over aligned date-likes."""
    return np.asarray(
        [
            full_years(pd.Timestamp(s).date(), pd.Timestamp(m).date())
            for s, m in zip(settle, maturity, strict=True)
        ],
        dtype=np.int64,
    )


def threshold(k: npt.ArrayLike) -> FloatArray:
    """De minimis threshold price 100 - 0.25 k (D1)."""
    return np.asarray(100.0 - DEMIN_RATE * np.asarray(k, dtype=float), dtype=float)


@dataclass(frozen=True, slots=True, kw_only=True)
class Context:
    """One cash window's market, survey universe, reference tables and fee schedule."""

    sample: str
    market: pnl.Market
    holidays: frozenset[date]
    survey: Mapping[date, pd.DataFrame]  # non-stale 13:00 rows by day
    universe: pd.DataFrame  # every 13:00 survey row (stale flagged)
    quoted: frozenset[tuple[date, str]]
    duration: Mapping[tuple[date, str], float]
    auctions: pd.DataFrame
    securities: pd.DataFrame
    basis_survey: pd.DataFrame
    fees: pd.DataFrame
    excluded: frozenset[tuple[date, str]]  # on-the-run, first off-the-run, when-issued
    full: frozenset[date]
    quotes: pd.DataFrame  # 13:00 nominal quotes incl. stale (date, cusip, buy_px, maturity, settle)
    last_read: dict[str, str]
    mode: str = "duration"  # bracket leg choice: C6 "duration" (decides) or "maturity"

    @property
    def sessions(self) -> tuple[date, ...]:
        """FedInvest price dates of the window."""
        return self.market.sessions


def assert_sealed(days: Iterable[Any], what: str) -> date:
    """Latest date read; raises if it is on or after the 2025-01-01 seal."""
    latest = max(pd.Timestamp(d).date() for d in days)
    if latest >= SEAL:
        msg = f"{what}: a date on or after {SEAL} was read ({latest})"
        raise AssertionError(msg)
    return latest


def read_auctions(end: date) -> pd.DataFrame:
    """Nominal note and bond auctions up to ``end`` (no CMBs)."""
    table = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        columns=[
            "cusip", "auction_date", "issue_date", "announcement_date", "maturity",
            "security_type", "security_term", "reopening", "cash_management_bill", "term_years",
            "results_at_utc", "coupon_pct", "high_yield_pct", "total_accepted_usd",
        ],
        filters=[("auction_date", "<=", pd.Timestamp(end))],
    )  # fmt: skip
    keep = table["security_type"].isin(NOMINAL) & ~table["cash_management_bill"].astype(bool)
    return table.loc[keep].reset_index(drop=True)


def nominal_quotes(prices: pd.DataFrame, holidays: Collection[date]) -> pd.DataFrame:
    """13:00 survey quotes of nominal non-callable coupons, stale or not, with settlement (D3)."""
    keep = (
        prices["type_raw"].isin(curve.NOMINAL_TYPES)
        & prices["call_date"].isna()
        & np.isfinite(prices["buy_px"])
        & prices["buy_px"].gt(0)
    )
    rows = prices.loc[keep, ["date", "cusip", "buy_px", "maturity", "buy_sell_available_at"]]
    days = pd.DatetimeIndex(rows["date"]).date
    rows = rows.loc[pd.DatetimeIndex(rows["buy_sell_available_at"]) <= windows.ny_clock(days, 13)]
    days = pd.DatetimeIndex(rows["date"]).date
    return pd.DataFrame(
        {
            "date": days,
            "cusip": rows["cusip"].astype(str).to_numpy(),
            "buy_px": rows["buy_px"].to_numpy(dtype=float),
            "maturity": pd.DatetimeIndex(rows["maturity"]).date,
            "settle": windows.settle_days(days, holidays).date,
        }
    )


def load(sample: str, models: Mapping[str, desk_cost.DeskCost]) -> Context:
    """Read one cash window and build its market, survey and fee schedule (no returns; C1)."""
    _, hi = windows.resolve_range(sample)
    prices = windows.read_cash_prices(sample=sample)
    sessions = curve.survey_calendar(prices, sample=sample)
    holidays = windows.settlement_holidays(sessions, sample=sample)
    rates = financing.read_rates(sample=sample)
    market = pnl.prepare_market(
        prices, {}, rates, pnl.OrderCosts(models=models), holidays, early=EARLY_CLOSES,
        sample=sample,
    )  # fmt: skip
    auctions = read_auctions(hi)
    state = windows.read_auction_state(sample=sample)
    morning = marks.read_futures_marks(sample=sample, morning=True)
    moves = marks.morning_moves(morning, sessions)
    universe = curve.survey_universe(
        prices, state, moves, holidays, sample=sample, exclude_on_the_run=False
    )
    with tempfile.TemporaryDirectory() as temp:
        lending = financing.read_seclending(sample=sample, scratch=Path(temp))
    fees = financing.soma_charges(lending, market.financing.nights, cutoff_hour=13)[5]
    securities, _ = read_delivery_state(sample=sample)
    bsv = read_survey_basis(sample=sample)
    quotes = nominal_quotes(prices, holidays)
    if sample in PREVIOUS:
        prev = PREVIOUS[sample]
        _, prev_hi = windows.resolve_range(prev)
        old = windows.read_cash_prices(sample=prev, start=prev_hi - timedelta(days=45), end=prev_hi)
        old_days = curve.survey_calendar(old, sample=prev)
        old_hol = windows.settlement_holidays(old_days, sample=prev)
        quotes = pd.concat([nominal_quotes(old, old_hol), quotes], ignore_index=True)
    clean = universe.loc[~universe["stale"].astype(bool)]
    last = {
        "fedinvest_prices": str(assert_sealed(quotes["date"], "prices")),
        "sofr_effr_rates": str(assert_sealed(pd.DatetimeIndex(rates["date"]).date, "rates")),
        "auctions": str(assert_sealed(auctions["auction_date"], "auctions")),
        "soma_lending": str(assert_sealed(lending["operation_date"], "seclending")),
        "futures_1130_marks": str(
            assert_sealed([d for f in morning.values() for d in f.index], "futures")
        ),
        "basis_survey": str(assert_sealed(bsv["session_date"], "basis")),
    }
    return Context(
        sample=sample,
        market=market,
        holidays=frozenset(holidays),
        survey={d: g for d, g in clean.groupby("date", sort=False)},  # noqa: C416
        universe=universe,
        quoted=frozenset(zip(universe["date"], universe["cusip"].astype(str), strict=True)),
        duration=dict(
            zip(
                zip(universe["date"], universe["cusip"].astype(str), strict=True),
                universe["mod_duration"].astype(float),
                strict=True,
            )
        ),
        auctions=auctions,
        securities=securities,
        basis_survey=bsv,
        fees=fees,
        excluded=frozenset(curve.excluded_issues(state, list(sessions))),
        full=frozenset(market.full_sessions),
        quotes=quotes,
        last_read=last,
    )


def entry_session(sessions: Sequence[date], full: Collection[date], day: date) -> date | None:
    """First full session on or after ``day`` inside the calendar (C3), else None."""
    if not sessions or day < sessions[0]:
        return None
    for i in range(bisect_left(sessions, day), len(sessions)):
        if sessions[i] in full:
            return sessions[i]
    return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One registered trade before pricing: traded CUSIP, side, dates and hedge legs."""

    key: str
    main: str
    side: int
    event_day: date
    entry: date
    due: date
    hedge: tuple[str, ...]
    style: str
    nearest: str = ""
    curve_end: bool = False
    label: str = ""
    step: bool = False


def pick_legs(
    pool: pd.DataFrame, *, target_dur: float, target_years: float, mode: str
) -> tuple[tuple[str, ...], str] | None:
    """Bracket legs from a pool (C6): nearest strictly lower and higher, or a curve-end single."""
    if pool.empty:
        return None
    column, target = (
        ("mod_duration", target_dur) if mode == "duration" else ("maturity_years", target_years)
    )
    lower = pool.loc[pool[column].lt(target)].sort_values(
        [column, "cusip"], ascending=[False, True]
    )
    higher = pool.loc[pool[column].gt(target)].sort_values([column, "cusip"])
    if lower.empty and higher.empty:
        return None
    if lower.empty or higher.empty:
        only = str((higher if lower.empty else lower)["cusip"].iloc[0])
        return (only,), only
    lo, hi = lower.iloc[0], higher.iloc[0]
    near = lo if target - float(lo[column]) <= float(hi[column]) - target else hi
    return (str(lo["cusip"]), str(hi["cusip"])), str(near["cusip"])


def base_pool(ctx: Context, day: date, main: str) -> pd.DataFrame:
    """C6 base pool: the day's clean survey minus the main and on-the-run/off-the-run/WI issues."""
    rows = ctx.survey.get(day)
    if rows is None:
        return pd.DataFrame()
    cus = rows["cusip"].astype(str)
    keep = cus.ne(main).to_numpy() & np.asarray(
        [(day, c) not in ctx.excluded for c in cus], dtype=bool
    )
    return rows.loc[keep]


def bracket_event(
    ctx: Context,
    *,
    key: str,
    main: str,
    side: int,
    event_day: date,
    hold: int | None,
    pool_filter: Callable[[pd.DataFrame, date], pd.DataFrame],
    due: date | None = None,
    label: str = "",
    step: bool = False,
) -> Event | str:
    """Schedule (C2, C3) and hedge (C6) one bracket-hedged event, or the drop reason."""
    s = ctx.sessions
    entry = entry_session(s, ctx.full, event_day)
    if entry is None:
        return "no full entry session in window"
    if due is None:
        j = bisect_left(s, entry) + (hold or 0)
        if j >= len(s):
            return "exit after window"
        due = s[j]
    if entry >= due:
        return "zero gap"
    if (entry, main) not in ctx.quoted:
        return "traded CUSIP has no 13:00 survey price"
    if main not in ctx.market.cash_marks:
        return "traded CUSIP has no FedInvest marks"
    pool = pool_filter(base_pool(ctx, entry, main), entry)
    maturity = pd.Timestamp(ctx.market.cash_marks[main]["maturity"].iloc[0]).date()
    years = float(curve.remaining_years(np.asarray([maturity]), np.asarray([entry]))[0])
    got = pick_legs(pool, target_dur=ctx.duration[(entry, main)], target_years=years, mode=ctx.mode)
    if got is None:
        return "no eligible bracket leg"
    legs, nearest = got
    return Event(
        key=key,
        main=main,
        side=side,
        event_day=event_day,
        entry=entry,
        due=due,
        hedge=legs,
        style="cash_bracket_strict" if len(legs) == 2 else "cash_single",
        nearest=nearest,
        curve_end=len(legs) == 1,
        label=label,
        step=step,
    )


def pair_event(
    ctx: Context, *, key: str, main: str, other: str, side: int, event_day: date, hold: int,
    label: str = "",
) -> Event | str:  # fmt: skip
    """Schedule one single-leg (twin) event, or the drop reason."""
    s = ctx.sessions
    entry = entry_session(s, ctx.full, event_day)
    if entry is None:
        return "no full entry session in window"
    j = bisect_left(s, entry) + hold
    if j >= len(s):
        return "exit after window"
    if (entry, main) not in ctx.quoted or (entry, other) not in ctx.quoted:
        return "a pair leg has no 13:00 survey price"
    return Event(
        key=key, main=main, side=side, event_day=event_day, entry=entry, due=s[j],
        hedge=(other,), style="cash_single", nearest=other, label=label,
    )  # fmt: skip


def record(
    out: dict[str, list[Event]], drops: dict[str, Counter[str]], key: str, item: Event | str
) -> None:
    """Keep an event or count its drop reason."""
    if isinstance(item, str):
        drops.setdefault(key, Counter())[item] += 1
    else:
        out.setdefault(key, []).append(item)


# ============================================================================== DEMIN-1


def oid_excluded_from(auctions: pd.DataFrame) -> dict[str, date]:
    """CUSIP -> first auction date with an issue price below the de minimis OID line (D2)."""
    rows = auctions.loc[
        np.isfinite(auctions["high_yield_pct"])
        & np.isfinite(auctions["coupon_pct"])
        & auctions["issue_date"].notna()
        & auctions["maturity"].notna()
    ]
    issue = pd.DatetimeIndex(rows["issue_date"]).to_numpy(dtype="datetime64[D]")
    mat = pd.DatetimeIndex(rows["maturity"]).to_numpy(dtype="datetime64[D]")
    px = cash.price_from_yield(
        rows["high_yield_pct"].to_numpy(dtype=float),
        rows["coupon_pct"].to_numpy(dtype=float),
        mat,
        issue,
    )
    k0 = full_years_vec(rows["issue_date"], rows["maturity"])
    bad = rows.loc[px < threshold(k0)]
    first = bad.groupby("cusip")["auction_date"].min()
    return {str(c): pd.Timestamp(d).date() for c, d in first.items()}


def side_panel(quotes: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Date x CUSIP matrices of buy_px, threshold T and side (+1 above, -1 at or below; D1, D3)."""
    k = full_years_vec(quotes["settle"], quotes["maturity"])
    q = quotes.assign(T=threshold(k))
    buy = q.pivot_table(index="date", columns="cusip", values="buy_px", aggfunc="last")
    thr = q.pivot_table(index="date", columns="cusip", values="T", aggfunc="last")
    side = pd.DataFrame(np.where(buy > thr, 1.0, -1.0), index=buy.index, columns=buy.columns)
    return buy, thr, side.where(buy.notna())


def crossings(buy: pd.DataFrame, thr: pd.DataFrame, side: pd.DataFrame, n: int) -> pd.DataFrame:
    """Crossings (D3): side on t differs from each of the previous ``n`` dates, all quoted.

    Returns rows ``date, cusip, side, step`` where ``step`` marks a crossing caused only by the
    threshold moving (the price would not have crossed at the previous date's threshold).
    """
    prev_sum = side.shift(1).rolling(n, min_periods=n).sum()
    hit = side.notna() & prev_sum.eq(-n * side)
    prev_thr = thr.shift(1)
    side_at_prev = pd.DataFrame(
        np.where(buy > prev_thr, 1.0, -1.0), index=buy.index, columns=buy.columns
    )
    step = thr.ne(prev_thr) & side_at_prev.eq(side.shift(1))
    stacked = hit.stack()
    keys = stacked[stacked].index
    if keys.empty:
        return pd.DataFrame(columns=["date", "cusip", "side", "step"])
    return pd.DataFrame(
        {
            "date": keys.get_level_values(0),
            "cusip": keys.get_level_values(1).astype(str),
            "side": side.stack().reindex(keys).to_numpy(dtype=int),
            "step": step.stack().reindex(keys).to_numpy(dtype=bool),
        }
    )


def maturity_bucket(years: float) -> str:
    """Remaining-maturity label for D7."""
    if years < 5:
        return "2-5y"
    return "5-10y" if years < 10 else "10y+"


def demin_events(ctx: Context) -> tuple[dict[str, list[Event]], dict[str, Counter[str]], dict]:
    """DEMIN-1 H1, S1 and S2 events of one window (D1-D6) and event counts."""
    out: dict[str, list[Event]] = {}
    drops: dict[str, Counter[str]] = {}
    oid = oid_excluded_from(ctx.auctions)
    buy, thr, side = side_panel(ctx.quotes)
    cross = crossings(buy, thr, side, DEMIN_LOOKBACK)
    in_win = set(ctx.sessions)
    cross = cross.loc[[d in in_win for d in cross["date"]]]

    def oid_out(cusip: str, day: date) -> bool:
        d = oid.get(cusip)
        return d is not None and d <= day

    def leg_filter(new_side: int) -> Callable[[pd.DataFrame, date], pd.DataFrame]:
        def f(pool: pd.DataFrame, day: date) -> pd.DataFrame:
            if pool.empty:
                return pool
            k = full_years_vec(pool["settle"], pool["maturity"])
            t = threshold(k)
            px = pool["buy_px"].to_numpy(dtype=float)
            ok = (k >= 1) & np.asarray(
                [not oid_out(str(c), day) for c in pool["cusip"]], dtype=bool
            )
            far = px >= t + DEMIN_GAP_PTS if new_side < 0 else px <= t - DEMIN_GAP_PTS
            return pool.loc[ok & far]

        return f

    counts: Counter[str] = Counter()
    for row in cross.sort_values(["date", "cusip"]).itertuples(index=False):
        day, cusip, sd, step = row.date, str(row.cusip), int(row.side), bool(row.step)
        counts["crossings"] += 1
        clean = ctx.survey.get(day)
        if clean is None or cusip not in set(clean["cusip"].astype(str)):
            counts["not in clean survey on the event day"] += 1
            continue
        r = clean.loc[clean["cusip"].astype(str).eq(cusip)].iloc[0]
        k = full_years(pd.Timestamp(r["settle"]).date(), pd.Timestamp(r["maturity"]).date())
        if k < DEMIN_MIN_YEARS:
            counts["fewer than 2 full years"] += 1
            continue
        if oid_out(cusip, day):
            counts["OID-excluded issue"] += 1
            continue
        label = maturity_bucket(float(r["maturity_years"]))
        ev = bracket_event(
            ctx, key="DEMIN-1/H1", main=cusip, side=sd, event_day=day, hold=DEMIN_HOLD,
            pool_filter=leg_filter(sd), label=label, step=step,
        )  # fmt: skip
        record(out, drops, "DEMIN-1/H1", ev)
        if sd > 0:
            record(
                out,
                drops,
                "DEMIN-1/S1",
                replace(ev, key="DEMIN-1/S1") if isinstance(ev, Event) else ev,
            )
    # S2: twin straddles (D6)
    prev_state: dict[date, bool] = {}
    s = ctx.sessions
    for i, day in enumerate(s):
        clean = ctx.survey.get(day)
        if clean is None:
            continue
        k = full_years_vec(clean["settle"], clean["maturity"])
        cus = clean["cusip"].astype(str).to_numpy()
        ok = (k >= DEMIN_MIN_YEARS) & np.asarray([not oid_out(c, day) for c in cus], dtype=bool)
        sub = clean.loc[ok].assign(T=threshold(k[ok]))
        state: dict[date, bool] = {}
        for mat, g in sub.groupby("maturity"):
            if len(g) < 2:
                continue
            below = g.loc[g["buy_px"] <= g["T"]]
            above = g.loc[g["buy_px"] > g["T"]]
            m = pd.Timestamp(mat).date()
            state[m] = not below.empty and not above.empty
            if state[m] and i > 0 and prev_state.get(m) is False:
                lo_ = below.sort_values(["buy_px", "cusip"], ascending=[False, True]).iloc[0]
                hi_ = above.sort_values(["buy_px", "cusip"]).iloc[0]
                ev2 = pair_event(
                    ctx, key="DEMIN-1/S2", main=str(lo_["cusip"]), other=str(hi_["cusip"]),
                    side=1, event_day=day, hold=DEMIN_PAIR_HOLD,
                    label=maturity_bucket(float(lo_["maturity_years"])),
                )  # fmt: skip
                record(out, drops, "DEMIN-1/S2", ev2)
                counts["twin straddle starts"] += 1
        prev_state = state
    return out, drops, dict(counts)


# ============================================================================== DLVSTAT-1

GRADE_MIN_MONTHS: Final = {"ZT": 21, "ZF": 50, "ZN": 78, "TN": 113, "ZB": 180, "UB": 300}


def admits(root: str, security_type: str, term_years: float) -> bool:
    """Whether a root's original-term and type rule can ever admit an issue (L4)."""
    if root in {"ZT", "ZF"}:
        return security_type == "note" and term_years <= 63 / 12 + 1e-9
    if root in {"ZN", "TN"}:
        return security_type == "note" and term_years <= 10 + 1e-9
    return security_type == "bond"


def never_deliverable(security_type: str, term_years: float, maturity: date, nxt: date) -> bool:
    """True if no admitting root's minimum term can be met at or after contract month ``nxt``."""
    month = pd.Timestamp(nxt)
    return all(
        pd.Timestamp(maturity) < month + pd.DateOffset(months=GRADE_MIN_MONTHS[r])
        for r in DLV_ROOTS
        if admits(r, security_type, term_years)
    )


def deliverable_sets(
    securities: pd.DataFrame, auctions: pd.DataFrame, month: date, entry: date
) -> set[str]:
    """CUSIPs issued by ``entry`` deliverable into some root's ``month`` contract (L1)."""
    out: set[str] = set()
    for root in DLV_ROOTS:
        out.update(basket_cache(root, month, entry, securities, auctions))
    return out


def ctd_set(bsv: pd.DataFrame, day: date) -> set[str]:
    """CTDs of every front and next contract in the day's 11:30 basis survey public by 13:00."""
    rows = bsv.loc[pd.DatetimeIndex(bsv["session_date"]).date == day]
    if rows.empty:
        return set()
    rows = events.known_survey(rows)
    return {str(c) for c in rows["ctd_cusip"].dropna()}


def accepted_par(auctions: pd.DataFrame, cusips: Collection[str], before: date) -> pd.Series:
    """Accepted par of each CUSIP's auctions issued before a date."""
    rows = auctions.loc[
        auctions["cusip"].isin(set(cusips)) & auctions["issue_date"].lt(pd.Timestamp(before))
    ]
    return rows.groupby("cusip")["total_accepted_usd"].sum()


def dlv_events(ctx: Context) -> tuple[dict[str, list[Event]], dict[str, Counter[str]], dict]:
    """DLVSTAT-1 H1, S1 and S2 events of one window (L1-L6) and per-roll counts."""
    out: dict[str, list[Event]] = {}
    drops: dict[str, Counter[str]] = {}
    s = ctx.sessions
    sec = ctx.securities
    info: dict[str, Any] = {}
    lo, hi = s[0], s[-1]
    months = [date(y, m, 1) for y in range(lo.year, hi.year + 2) for m in (3, 6, 9, 12)]
    terms = sec.set_index(sec["cusip"].astype(str))
    for month in months:
        fnd = first_notice_day(month.year, month.month)
        j = bisect_left(s, fnd)
        if j - DLV_ENTRY < 0 or j >= len(s) or j - 1 < 0:
            continue
        sched, due = s[j - DLV_ENTRY], s[j - 1]
        entry = entry_session(s, ctx.full, sched)
        if entry is None or entry >= due:
            continue
        nxt = (pd.Timestamp(month) + pd.DateOffset(months=3)).date()
        front = deliverable_sets(sec, ctx.auctions, month, entry)
        nexts = deliverable_sets(sec, ctx.auctions, nxt, entry)
        ctds = ctd_set(ctx.basis_survey, entry)
        entrants = sorted((nexts - front) - ctds)
        leavers = sorted((front - nexts) - ctds)
        rows = ctx.survey.get(entry, pd.DataFrame(columns=["cusip"]))
        nd = set()
        for c in rows["cusip"].astype(str):
            if c in front or c in nexts or c in ctds or c not in terms.index:
                continue
            t = terms.loc[c]
            if never_deliverable(
                str(t["security_type"]), float(t["term_years"]),
                pd.Timestamp(t["maturity"]).date(), nxt,
            ):  # fmt: skip
                nd.add(c)

        def nd_filter(pool: pd.DataFrame, _day: date, nd: set[str] = nd) -> pd.DataFrame:
            return pool.loc[pool["cusip"].astype(str).isin(nd)] if not pool.empty else pool

        def root_of(c: str, month: date = month, entry: date = entry) -> str:
            for root in DLV_ROOTS:
                for m in (month, (pd.Timestamp(month) + pd.DateOffset(months=3)).date()):
                    bk = basket_cache(root, m, entry, sec, ctx.auctions)
                    if c in bk:
                        return root
            return "?"

        info[str(month)] = {
            "fnd": str(fnd),
            "entry": str(entry),
            "due": str(due),
            "entrants": len(entrants),
            "leavers": len(leavers),
            "ctds_excluded": len(ctds),
            "never_deliverable_pool": len(nd),
        }
        for c in entrants:
            ev = bracket_event(
                ctx, key="DLVSTAT-1/H1", main=c, side=1, event_day=entry, hold=None,
                pool_filter=nd_filter, due=due, label=root_of(c),
            )  # fmt: skip
            record(out, drops, "DLVSTAT-1/H1", ev)
            mat = pd.Timestamp(terms.loc[c, "maturity"]).date() if c in terms.index else None
            twins = [
                x for x in nd
                if mat is not None and pd.Timestamp(terms.loc[x, "maturity"]).date() == mat
            ]  # fmt: skip
            if not twins:
                record(out, drops, "DLVSTAT-1/S1", "no never-deliverable twin")
                continue
            par = accepted_par(ctx.auctions, twins, entry)
            tw = min(twins, key=lambda x: (-float(par.get(x, 0.0)), x))
            ev1 = _due_pair(ctx, c, tw, entry, due, root_of(c))
            record(out, drops, "DLVSTAT-1/S1", ev1)
        for c in leavers:
            ev = bracket_event(
                ctx, key="DLVSTAT-1/S2", main=c, side=-1, event_day=entry, hold=None,
                pool_filter=nd_filter, due=due, label=root_of(c, entry=entry),
            )  # fmt: skip
            record(out, drops, "DLVSTAT-1/S2", ev)
    return out, drops, info


_BASKETS: dict[tuple[str, date, date], frozenset[str]] = {}


def basket_cache(
    root: str, month: date, entry: date, sec: pd.DataFrame, auc: pd.DataFrame
) -> frozenset[str]:
    """One root's basket (L1) as of ``entry``, cached."""
    key = (root, month, entry)
    if key not in _BASKETS:
        label = pd.Timestamp(entry)
        bk = basis.deliverable_basket(
            root, month, sec.loc[sec["issue_date"].le(label)],
            auc.loc[auc["announcement_date"].lt(label)],
        )  # fmt: skip
        last = pd.Timestamp(basis.last_delivery_date(root, month))
        _BASKETS[key] = frozenset(str(c) for c in bk.loc[bk["eligible_from"].le(last), "cusip"])
    return _BASKETS[key]


def _due_pair(
    ctx: Context, main: str, other: str, entry: date, due: date, label: str
) -> Event | str:
    """A single-twin DLVSTAT-1 S1 event with a fixed due date (L5)."""
    if entry >= due:
        return "zero gap"
    if (entry, main) not in ctx.quoted or (entry, other) not in ctx.quoted:
        return "a pair leg has no 13:00 survey price"
    return Event(
        key="DLVSTAT-1/S1", main=main, side=1, event_day=entry, entry=entry, due=due,
        hedge=(other,), style="cash_single", nearest=other, label=label,
    )  # fmt: skip


# ======================================================================= cash: pricing, stats


def to_entry(ev: Event) -> pnl.Entry:
    """Library instruction for one event."""
    if len(ev.hedge) == 2:
        fair = pnl.FairHedge(nearest=ev.nearest, shorter=ev.hedge[0], longer=ev.hedge[1])
    else:
        fair = pnl.FairHedge(nearest=ev.hedge[0])
    return pnl.Entry(
        cusip=ev.main, entry_day=ev.entry, due=ev.due, root=ev.label or "cash", style=ev.style,
        side=ev.side, fair=fair,
    )  # fmt: skip


def plan(market: pnl.Market, evs: Sequence[Event]) -> tuple[cards.Plan, list[Event]]:
    """Price events one by one; return the plan and the filled events in order."""
    orders: list[cards.PricedTrade] = []
    filled: list[Event] = []
    skipped: Counter[str] = Counter()
    for ev in evs:
        try:
            got = cards.plan_entries(market, [to_entry(ev)])
        except pnl.UnresolvedExitError:
            skipped["exit after window"] += 1
            continue
        except pnl.SizeOutsideFitError:
            skipped["leg order outside the desk-v1 fitted size range"] += 1
            continue
        orders.extend(got.orders)
        filled.extend([ev] * len(got.orders))
        skipped.update(got.skipped)
    return cards.Plan(orders=tuple(orders), skipped=dict(skipped)), filled


def cluster_stats(values: FloatArray, clusters: Sequence[object]) -> dict[str, float]:
    """Date-level mean and t (C8) and the per-trade mean with a CR1 cluster SE."""
    frame = pd.DataFrame({"v": values, "g": list(clusters)})
    by = frame.groupby("g", sort=True)["v"].mean()
    g = len(by)
    out = {
        "dates": float(g),
        "trades": float(len(frame)),
        "mean_per_event": float(by.mean()) if g else math.nan,
        "sd_dates": float(by.std(ddof=1)) if g > 1 else math.nan,
        "t_dates": math.nan,
        "mean_per_trade": float(frame["v"].mean()) if len(frame) else math.nan,
        "t_cr1": math.nan,
    }
    if g > 1 and out["sd_dates"] > 0:
        out["t_dates"] = out["mean_per_event"] / (out["sd_dates"] / math.sqrt(g))
        resid = frame["v"] - out["mean_per_trade"]
        sums = resid.groupby(frame["g"]).sum().to_numpy(dtype=float)
        se = math.sqrt(g / (g - 1) * float(sums @ sums)) / len(frame)
        out["t_cr1"] = out["mean_per_trade"] / se if se > 0 else math.nan
    return out


def daily_stats(net: pd.Series) -> dict[str, float]:
    """Floored t of a daily ledger and the mean without the five best days (C8)."""
    floor = cards.se_floor(net)
    values = net.to_numpy(dtype=float)
    nw10 = long_run_sd(values, lag=10) / math.sqrt(len(values))
    best5 = net.sort_values(ascending=False).index[:BEST_N]
    return {
        "sessions": float(len(net)),
        "net_mean_bp": floor.mean_bp,
        "t_floor": floor.t,
        "t_nw10": floor.mean_bp / nw10 if nw10 > 0 else math.nan,
        "net_mean_ex_best5_days_bp": float(net.drop(best5).sum()) / len(net),
    }


def correlation(card: pd.Series, ref: pd.Series) -> dict[str, float]:
    """Full-sample and joint-active-day daily correlations (C10)."""
    a = card.reindex(ref.index).fillna(0.0)
    out = {"full": float(np.corrcoef(a, ref)[0, 1]) if a.std() > 0 and ref.std() > 0 else math.nan}
    joint = a.ne(0) & ref.ne(0)
    out["joint_days"] = float(joint.sum())
    out["joint"] = float(np.corrcoef(a[joint], ref[joint])[0, 1]) if joint.sum() >= 20 else math.nan
    return out


def eom_cash_proxy(ctx: Context) -> tuple[pd.Series, int]:
    """EOM-1 cash proxy daily net ledger (C11) and its trade count."""
    s = ctx.sessions
    items: list[pnl.Entry] = []
    for i, day in enumerate(s):
        last = i == len(s) - 1 or s[i + 1].month != day.month
        if not last or i < 3 or s[i - 3] not in ctx.full:
            continue
        entry = s[i - 3]
        rows = ctx.survey.get(entry)
        if rows is None:
            continue
        pool = rows.loc[[(entry, str(c)) not in ctx.excluded for c in rows["cusip"]]]
        if pool.empty:
            continue
        pick = pool.assign(gap=(pool["maturity_years"] - EOM_TARGET_YEARS).abs()).sort_values(
            ["gap", "cusip"]
        )
        items.append(
            pnl.Entry(
                cusip=str(pick["cusip"].iloc[0]), entry_day=entry, due=day, root="eom",
                style="unhedged",
            )
        )  # fmt: skip
    orders: list[cards.PricedTrade] = []
    for item in items:
        try:
            orders.extend(cards.plan_entries(ctx.market, [item]).orders)
        except pnl.UnresolvedExitError:
            continue
    sim = cards.simulate(ctx.market, cards.Plan(orders=tuple(orders), skipped={}))
    return sim.daily["net_bp"], len(orders)


def yield_change(market: pnl.Market, sim: cards.Simulation) -> FloatArray:
    """-side x (dy_main - sum share x dy_leg) in bp between entry and exit EOD (D7)."""
    out = []
    for fill in sim.fills:
        t = fill.trade
        days = (t.entry.entry_day, t.exit)

        def dy(name: str, days: tuple[date, date] = days) -> float:
            f = market.cash_marks[name]
            return 100 * (float(f.loc[days[1], "yield_pct"]) - float(f.loc[days[0], "yield_pct"]))

        hedge = sum(leg.share * dy(leg.name) for leg in t.cash_legs)
        out.append(-t.entry.side * (dy(t.entry.cusip) - hedge))
    return np.asarray(out, dtype=float)


def _by(values: FloatArray, groups: Sequence[object], labels: Sequence[object]) -> dict[str, Any]:
    frame = pd.DataFrame({"v": values, "g": list(groups), "k": list(labels)})
    out: dict[str, Any] = {}
    for label, block in frame.groupby("k", sort=True):
        st = cluster_stats(block["v"].to_numpy(dtype=float), list(block["g"]))
        out[str(label)] = {
            "dates": st["dates"],
            "trades": st["trades"],
            "net_bp_per_event": st["mean_per_event"],
            "t_dates": st["t_dates"],
        }
    return out


def summarise(ctx: Context, evs: Sequence[Event], eom: pd.Series) -> dict[str, Any]:
    """Plan, simulate (GC, fee-charged, delayed) and summarise one variant in one window."""
    priced, filled = plan(ctx.market, evs)
    n = len(filled)
    if n == 0:
        return {"trades": 0, "skipped": priced.skipped}
    fee_carry = pnl.Carry(soma=ctx.fees)
    gc_sim = cards.simulate(ctx.market, priced)
    fee_sim = cards.simulate(ctx.market, priced, fee_carry)
    delayed = cards.simulate(ctx.market, cards.delayed_plan(ctx.market, priced), fee_carry)
    gc, fee = gc_sim.trades.reset_index(drop=True), fee_sim.trades.reset_index(drop=True)
    gross = gc["gross_bp"].to_numpy(dtype=float)
    cost = gc["cost_bp"].to_numpy(dtype=float)
    net_gc = gc["net_bp"].to_numpy(dtype=float)
    net = fee["net_bp"].to_numpy(dtype=float)
    groups = [e.entry for e in filled]
    daily = fee_sim.daily["net_bp"]
    idx = pd.DatetimeIndex(daily.index)
    total = float(daily.sum())
    years: dict[str, Any] = {}
    for year, st in _by(net, groups, [g.year for g in groups]).items():
        share = float(daily.loc[idx.year == int(year)].sum()) / total if total > 0 else math.nan
        years[year] = {**st, "daily_net_share_of_total": share}
    by_date = pd.Series(net).groupby(pd.Index(groups)).sum().sort_values(ascending=False)
    soma = fee["soma_bp"].to_numpy(dtype=float)
    return {
        "trades": n,
        "skipped": priced.skipped,
        "forced_exits": int(gc["forced"].sum()),
        "curve_end_single_hedge": int(sum(e.curve_end for e in filled)),
        "gross": cluster_stats(gross, groups),
        "net_gc": cluster_stats(net_gc, groups),
        "net": cluster_stats(net, groups),
        "net_cost2x": cluster_stats(net - cost, groups),
        "round_trip_bp_per_trade": float(cost.mean()),
        "gross_over_round_trip": float(gross.mean() / cost.mean()) if cost.mean() > 0 else math.nan,
        "cash_bp_per_trade": float(gc["cash_bp"].mean()),
        "hedge_bp_per_trade": float(gc["hedge_bp"].mean()),
        "hit_rate_net": float((net > 0).mean()),
        "daily": daily_stats(daily),
        "daily_gc": daily_stats(gc_sim.daily["net_bp"]),
        "by_year": years,
        "by_label": _by(net, groups, [e.label or "-" for e in filled]),
        "by_side": _by(net, groups, ["long" if e.side > 0 else "short" for e in filled]),
        "by_step": _by(net, groups, ["step" if e.step else "price" for e in filled]),
        "top5_dates_share": float(by_date.iloc[:BEST_N].sum()) / float(by_date.sum())
        if by_date.sum() > 0
        else math.nan,
        "delay_net_bp_per_trade": float(delayed.trades["net_bp"].mean())
        if len(delayed.trades)
        else math.nan,
        "delay_trades": len(delayed.trades),
        "soma_fee_bp_per_trade": float(soma.mean()),
        "yield_change_bp": cluster_stats(yield_change(ctx.market, fee_sim), groups),
        "eom1_corr": correlation(daily, eom),
        "_daily": daily,
    }


def t_min(s: Mapping[str, Any]) -> float:
    """The smaller of the event (date-clustered) t and the floored daily t (C9)."""
    return min(float(s["net"]["t_dates"]), float(s["daily"]["t_floor"]))


def l0_gates(dev: Mapping[str, Any], val_dates: float) -> dict[str, bool]:
    """C9 gates on development."""
    if not dev.get("trades"):
        return {"trades_at_least_100": False}
    mean = float(dev["net"]["mean_per_event"])
    years = [
        dev["by_year"].get(str(y), {}).get("net_bp_per_event", math.nan) for y in (2018, 2019, 2020)
    ]
    shares = [v["daily_net_share_of_total"] for v in dev["by_year"].values()]
    sd = float(dev["net"]["sd_dates"])
    mde = 2 * sd / math.sqrt(val_dates) if val_dates > 0 and math.isfinite(sd) else math.inf
    return {
        "t_at_least_2": bool(mean > 0 and t_min(dev) >= T_GATE),
        "power_t_at_least_2_45": bool(mean > 0 and t_min(dev) >= 2.45),
        "sign_and_year_share": bool(
            sum(v > 0 for v in years if math.isfinite(v)) >= 2
            and all(math.isfinite(x) and x <= SHARE_SECOND for x in shares)
        ),
        "gross_3x_round_trip": bool(dev["gross_over_round_trip"] >= GROSS_MULTIPLE),
        "delay_net_positive": bool(dev["delay_net_bp_per_trade"] > 0),
        "validation_mde": bool(mde <= mean),
        "trades_at_least_100": bool(dev["trades"] >= MIN_TRADES),
    }


def admission(res: Mapping[str, Mapping[str, Any]]) -> dict[str, bool]:
    """C10 book admission and the batch-31 recent check."""
    dev, val, rec = res["development"], res["validation"], res["recent"]
    if not (dev.get("trades") and val.get("trades")):
        return {"traded_in_development_and_validation": False}

    def year_cap(s: Mapping[str, Any], cap: float) -> bool:
        shares = [v["daily_net_share_of_total"] for v in s["by_year"].values()]
        return float(s["daily"]["net_mean_bp"]) > 0 and all(
            math.isfinite(x) and x <= cap for x in shares
        )

    def eom_ok(s: Mapping[str, Any]) -> bool:
        c = s["eom1_corr"]
        full, joint = c["full"], c["joint"]
        return bool(
            (not math.isfinite(full) or full < ADMIT_CORR)
            and (not math.isfinite(joint) or joint < ADMIT_CORR)
        )

    return {
        "net_dev_positive": bool(dev["net"]["mean_per_event"] > 0),
        "net_val_positive": bool(val["net"]["mean_per_event"] > 0),
        "dev_t_at_least_1": bool(t_min(dev) >= ADMIT_T),
        "ex_best5_days_positive_dev": bool(dev["daily"]["net_mean_ex_best5_days_bp"] > 0),
        "ex_best5_days_positive_val": bool(val["daily"]["net_mean_ex_best5_days_bp"] > 0),
        "year_share_dev_le_40pct": year_cap(dev, SHARE_FIRST),
        "year_share_val_le_60pct": year_cap(val, SHARE_SECOND),
        "eom1_corr_below_0_3_dev": eom_ok(dev),
        "eom1_corr_below_0_3_val": eom_ok(val),
        "recent_net_positive": bool(rec.get("trades") and rec["net"]["mean_per_event"] > 0),
    }


CASH_SPECS: Final = {
    "DEMIN-1/H1": "DEMIN-1/H1/cross10",
    "DEMIN-1/S1": "DEMIN-1/S1/up10",
    "DEMIN-1/S2": "DEMIN-1/S2/twin20",
    "DLVSTAT-1/H1": "DLVSTAT-1/H1/entrants",
    "DLVSTAT-1/S1": "DLVSTAT-1/S1/twin",
    "DLVSTAT-1/S2": "DLVSTAT-1/S2/leavers",
}
MAT_KEYS: Final = ("DEMIN-1/H1", "DLVSTAT-1/H1")


def cash_trial_rows(cid: str, sample: str, s: Mapping[str, Any], code: str) -> list[Row]:
    """Finite metrics of one cash variant and window (no nulls)."""
    if not s.get("trades"):
        return [_row(cid, sample, code, "trades", 0.0, "count", 0)]
    dates, trades = int(s["net"]["dates"]), int(s["trades"])
    days = int(s["daily"]["sessions"])
    items: list[tuple[str, float, str, int]] = [
        ("trades", trades, "count", trades),
        ("dates", dates, "count", dates),
        ("gross_bp_per_event", s["gross"]["mean_per_event"], "bp", dates),
        ("net_bp_per_event", s["net"]["mean_per_event"], "bp", dates),
        ("net_t_dates", s["net"]["t_dates"], "t", dates),
        ("net_t_cr1", s["net"]["t_cr1"], "t", trades),
        ("net_gc_bp_per_event", s["net_gc"]["mean_per_event"], "bp", dates),
        ("net_daily_t_floor", s["daily"]["t_floor"], "t", days),
        ("net_daily_bp", s["daily"]["net_mean_bp"], "bp", days),
        ("round_trip_bp_per_trade", s["round_trip_bp_per_trade"], "bp", trades),
        ("gross_over_round_trip", s["gross_over_round_trip"], "ratio", trades),
        ("net_cost2x_bp_per_event", s["net_cost2x"]["mean_per_event"], "bp", dates),
        ("top5_dates_share", s["top5_dates_share"], "ratio", dates),
        ("delay_net_bp_per_trade", s["delay_net_bp_per_trade"], "bp", int(s["delay_trades"])),
        ("eom1_cash_proxy_corr", s["eom1_corr"]["full"], "corr", days),
    ]
    items.extend(
        (f"net_bp_per_event_{y}", b["net_bp_per_event"], "bp", int(b["dates"]))
        for y, b in s["by_year"].items()
    )
    return [
        _row(cid, sample, code, m, float(v), u, n)
        for m, v, u, n in items
        if math.isfinite(float(v))
    ]


def run_cash(code: str) -> tuple[dict[str, Any], list[Row]]:
    """DEMIN-1 and DLVSTAT-1 on the three cash windows."""
    models = desk_cost.load()
    ctxs = {s: load(s, models) for s in SAMPLES}
    built: dict[str, dict[str, list[Event]]] = {}
    built_mat: dict[str, dict[str, list[Event]]] = {}
    counts: dict[str, Any] = {}
    for s, ctx in ctxs.items():
        ev, dr, cnt = demin_events(ctx)
        ev2, dr2, cnt2 = dlv_events(ctx)
        built[s] = {**ev, **ev2}
        counts[s] = {
            "demin_counts": cnt,
            "dlvstat_rolls": cnt2,
            "events": {k: len(v) for k, v in built[s].items()},
            "dropped": {k: dict(v) for k, v in {**dr, **dr2}.items()},
        }
        mctx = replace(ctx, mode="maturity")
        evm, _, _ = demin_events(mctx)
        evm2, _, _ = dlv_events(mctx)
        built_mat[s] = {k: v for k, v in {**evm, **evm2}.items() if k in MAT_KEYS}
    eom: dict[str, pd.Series] = {}
    eom_info: dict[str, Any] = {}
    for s, ctx in ctxs.items():
        series, n_eom = eom_cash_proxy(ctx)
        eom[s] = series
        eom_info[s] = {"trades": n_eom, **daily_stats(series)}
    results: dict[str, Any] = {
        "last_date_read": {s: c.last_read for s, c in ctxs.items()},
        "event_counts": counts,
        "eom1_cash_proxy": eom_info,
    }
    rows: list[Row] = []
    for variants, src, suffix in ((CASH_SPECS, built, ""), (
        {k: CASH_SPECS[k] for k in MAT_KEYS}, built_mat, "-matbracket"
    )):  # fmt: skip
        for key, cid0 in variants.items():
            cid = cid0 + suffix
            per: dict[str, Any] = {}
            for s, ctx in (
                (s, replace(c, mode="maturity") if suffix else c) for s, c in ctxs.items()
            ):
                per[s] = summarise(ctx, src[s].get(key, []), eom[s])
                per[s].pop("_daily", None)
                rows.extend(cash_trial_rows(cid, s, per[s], code))
            val_dates = float(per["validation"].get("net", {}).get("dates", 0.0))
            gates = l0_gates(per["development"], val_dates)
            adm = admission(per)
            dev_n = int(per["development"].get("trades", 0))
            for name, ok in {**gates, **adm}.items():
                smp = (
                    "recent" if name.startswith("recent")
                    else "validation" if "_val" in name else "development"
                )  # fmt: skip
                rows.append(_row(cid, smp, code, f"gate_{name}", float(ok), "pass", dev_n))
            rows.append(
                _row(cid, "development", code, "l0_pass", float(all(gates.values())), "pass", dev_n)
            )
            rows.append(
                _row(cid, "validation", code, "book_candidate", float(all(adm.values())),
                     "pass", int(per["validation"].get("trades", 0)))
            )  # fmt: skip
            results[cid] = {
                **per,
                "l0_gates": gates,
                "passes_l0": all(gates.values()),
                "book_admission": adm,
                "book_candidate": all(adm.values()),
                "p_one_sided_dev": NormalDist().cdf(-t_min(per["development"]))
                if per["development"].get("trades")
                else 1.0,
            }
    results["holm_secondaries_dev"] = {
        card: cards.holm_secondaries(
            {
                v: results[CASH_SPECS[f"{card}/{v}"]]["p_one_sided_dev"]
                for v in ("S1", "S2")
                if math.isfinite(results[CASH_SPECS[f"{card}/{v}"]]["p_one_sided_dev"])
            }
        )
        for card in ("DEMIN-1", "DLVSTAT-1")
    }
    return results, rows


# ============================================================================== outputs


def clean(x: Any) -> Any:
    """JSON-safe copy: NaN to None, numpy scalars and dates to Python."""
    if isinstance(x, Mapping):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, date):
        return x.isoformat()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def main() -> None:
    """Run every card; write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    fut, rows_f = run_setmom(code)
    cash_res, rows_c = run_cash(code)
    results = {
        "batch": "L0 batch 34 screen A: SETMOM-1, DEMIN-1, DLVSTAT-1",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "max_session_loaded": fut["max_session_loaded"],
        "setmom": fut,
        "cash": cash_res,
    }
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in [*rows_f, *rows_c])


if __name__ == "__main__":
    main()
