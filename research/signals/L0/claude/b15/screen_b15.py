"""L0 batch 15 screen (Claude): cards L3 ECON-1 and L4 TFF-1.

Cards and fixed rules: ``research/signals/L0/batch_2026-12-07_b15_slow.md`` (binding). Run from the
worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b15/screen_b15.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file: no price
level, no trade ledger, no desk-cost parameter. Every reader filters at read time to data dated
before 2019-01-01 and the run asserts it; the last date read from each source is printed.

Rulings (written before any return was computed; the most literal reading where the card is open)
---------------------------------------------------------------------------------------------------
Common
- R1 Session calendar. A session is a CME session date in 2010-06-07..2018-12-31 on which ZN, ZF
  and ZT all have a 15:00 mark in ``rates_1m`` v2 (``ustalpha.data.store``). The mark is the close
  of the last one-minute bar starting 14:00-14:59 New York on the session date (PROCESS 2b C1: the
  close at or before 15:00); it is known at 15:00 New York. Sessions without all three marks are
  skipped (counted), so the next change spans them within one contract.
- R2 Entry clock. ``entry = first session whose 15:00 mark is strictly after the latest input's
  availability`` (``entry_index``). Inputs read at a decision are the as-of values with
  ``available_at`` (or the release time, or the 15:00 mark time) at or before the decision instant.
- R3 Rolls. A position lives in the contract that is front at its entry. When the panel's front
  changes before the scheduled exit, the trade exits at the last session on which its contract was
  still the front (the last 15:00 mark before the roll); for a two-leg trade the whole trade exits
  at the earliest such leg exit. A trade whose forced exit equals its entry is not placed (counted).
- R4 Window end. Nothing dated 2019 or later is read, so a trade whose scheduled exit lies after the
  last 2018 session (and that no roll closes earlier) is dropped and counted.
- R5 Units. Every leg carries USD 3k DV01 at entry. DV01 per contract is the library's
  ``ustalpha.risk.dv01.futures_dv01_bp_series`` (synthetic CTD on the GSW par curve) computed from
  the GSW rows whose ``available_at`` (ten weekdays after the curve date) is before the session or
  release date, so sizing is causal. A leg's yield change is ``-100 x (exit - entry) / dv01_bp``
  (``futures_yield_change_bp``) with the DV01 known at entry; P&L is yield bp per USD 3k DV01,
  positive when the position earns. Daily P&L marks every open leg at each session's 15:00 mark.
- R6 Costs. ``desk-v1`` per order at ``DECISION_K`` = USD 3k DV01 (``ustalpha.eval.desk_cost``,
  never printed); an order of a fraction ``f`` of USD 3k DV01 pays ``f`` x the 3k order cost (the
  per-order rate at the decision size). Entry orders are booked on the entry session, exit orders on
  the exit session. The card's round trip is two orders per leg at full size.
- R7 Statistics. The decision t is the Newey-West t (Bartlett, lag 10) of the mean daily net P&L
  over every calendar session of 2010-06-07..2018-12-31, flat sessions counted as zero. Sub-period
  signs use the sum of daily net P&L by session year. Per-trade numbers count a trade in the year of
  its entry. Validation MDE = 2.0 x sd(net per trade) / sqrt(4 x development trades per year), the
  rate over the span from the first entry to the last session (validation 2019-2022, four years).
  Secondaries: two-sided normal p of the daily net t, Holm inside the card over the three
  secondaries; H1 alone decides.
- R8 EOM-1. The book ledger's sleeve ``EOM-1`` (EOM-1 H1, ZN) development rows of
  ``data/book/v1/admission_streams.parquet`` (ledger v1.1 study-window view; trades booked on their
  exit session). The headline correlation is between that series and this screen's daily
  mark-to-market net on common sessions; the correlation of this screen's exit-booked net (the
  ledger convention) is shown beside it.

L3 ECON-1
- E1 Pillar inputs are sampled as of each session's 15:00 New York instant. (1) ``t5yifr_pct``
  (percent; its ``available_at`` is the next business day 17:15 New York, so a session sees the
  value dated two business days earlier). (2) and (3) HG, CL and ES are not in ``rates_1m`` v2 (it
  holds Treasury roots only); their 15:00 marks are built the same way from ``norm/v1/ohlcv-1m`` and
  the volume front of ``ref/v1/rolls_volume.parquet`` (the panel's own construction). (4) The GE
  quarterly strip (positions = ``forward_position`` 5-8, family quarterly; no SR3 before 2019), each
  trade date usable from its rows' ``available_at`` (next day about 13:00 New York).
- E2 "63-session change" is taken on the session calendar of R1. Futures pillars do not cross a
  roll (CONTRIBUTING section 3): each root's log price index is chained from daily log changes of
  the contract that is front on the later day (the new front's previous mark on a roll day); the red
  pack's rate (100 minus price, in bp) is chained the same way with the four contracts fixed as of
  the previous trade date. The breakeven is a level in percent and needs no chaining. Pillar (2) is
  the mean of the HG and CL 63-session log changes, standardised as one series.
- E3 ``z = change_63 / sd(last 252 values of change_63, ddof 1, the current one included)``; the
  change is not demeaned (the card divides the change itself); z is clipped to [-2, 2].
- E4 The first rebalance is the first session with all four pillars defined; then every tenth
  session. Position (futures DV01, long positive) = -clip(mean of the clipped pillars, -1, 1) x USD
  3k DV01, held until the next rebalance's entry; a rebalance trades only the change while the
  contract is unchanged. After a roll exit (R3) the position is flat until the next rebalance, which
  enters the full new position. The open position at the last kept rebalance is closed at the end
  of its period (exit order charged). A "trade" is one rebalance period; long and short are periods
  with a positive and a negative position.
- E5 Secondaries: (a) the same position in ZF; (b) signal = mean of clipped pillars (1) and (4);
  (c) monthly: the rebalance is the first session of each calendar month with all pillars defined.

L4 TFF-1
- T1 Report type: futures only (``report_type = futures_only``) for the whole screen; the traded
  instruments are futures and futures-only positions need no option delta.
- T2 L = [net DV01(ZT) + net DV01(ZF) - net DV01(ZB) - net DV01(UB)] / sum of open-interest DV01
  of ZT, ZF, ZB and UB, where net DV01 = (long - short) contracts x USD DV01 per contract at the
  release date (R5). Spread positions are excluded (they carry no net). A root not listed in a
  report contributes zero (UB before 2010-03; TWE is not in the CFTC Treasury codes in
  2006-2018). The asset-manager measure is the same with asset-manager positions.
- T3 Releases: ``available_at`` from the library (Friday 15:30 New York, the next federal business
  day in holiday weeks). Rows with ``release_estimated`` (2013 and 2018-19 shutdowns; the library
  dates them at an upper bound, not the true release) are dropped and listed; dropped reports enter
  neither trades nor the trailing windows.
- T4 Top decile: L >= the 0.9 quantile (linear interpolation) of the last 156 kept reports including
  the current one; bottom decile: L <= the 0.1 quantile. Reports from 2006-06 on fill the window.
- T5 Volatility: ZN's daily 15:00 changes in yield bp (DV01 known at the earlier session; a change
  spanning a roll is dropped); realised vol = sample sd (ddof 1) of the last 10 changes; condition =
  that vol is strictly above the median of the last 60 vols, both as of the last 15:00 mark before
  the release.
- T6 Flattener = long ZN, short ZT, each USD 3k DV01: P&L = dy(ZT) - dy(ZN). Steepener is the
  mirror. Hold 5 sessions (10 in secondary c) on the R1 calendar; trades may overlap (each is booked
  with its own orders). Secondary (b): asset-manager L, sign reversed (top decile -> steepener,
  bottom decile -> flattener), volatility condition kept.
"""

import hashlib
import itertools
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha import units
from ustalpha.book import ledger
from ustalpha.config import DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import connect_utc, sql_string_literal
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-r0-20261207"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
CUTOFF: Final = pd.Timestamp("2019-01-01", tz="UTC")
MARK_CLOCK: Final = time(15, 0)
NW_LAG: Final = 10
VAL_YEARS: Final = 4.0
GROSS_MULTIPLE: Final = 3.0
T_PASS: Final = 2.0
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
# ECON-1
CHANGE: Final = 63
SD_WINDOW: Final = 252
PILLAR_CLIP: Final = 2.0
REBAL_EVERY: Final = 10
# TFF-1
TFF_WINDOW: Final = 156
DECILE: Final = 0.1
VOL_N: Final = 10
VOL_MED_N: Final = 60
HOLD: Final = 5
HOLD_LONG: Final = 10
FRONT_ROOTS: Final = ("ZT", "ZF")
BACK_ROOTS: Final = ("ZB", "UB")
REPORT_TYPE: Final = "futures_only"
# colours
BLUE: Final = "#257de0"
ORANGE: Final = "#f47230"
AQUA: Final = "#00b894"
PURPLE: Final = "#8e44ad"
INK: Final = "#191919"
INK2: Final = "#666666"


# ---------------------------------------------------------------------------------------------
# Small pure helpers (tested)
# ---------------------------------------------------------------------------------------------


def ny_ns(days: Sequence[date] | pd.DatetimeIndex, clock: time = MARK_CLOCK) -> IntArray:
    """UTC nanoseconds of ``clock`` New York on each date."""
    idx = pd.DatetimeIndex(pd.to_datetime(list(days))).normalize()
    local = (idx + pd.Timedelta(hours=clock.hour, minutes=clock.minute)).tz_localize(NY)
    return np.asarray(local.tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


def utc_ns(s: pd.Series) -> IntArray:
    """Tz-aware timestamps as UTC nanoseconds (whatever the stored unit)."""
    ts = pd.to_datetime(s, utc=True)
    if ts.isna().any():
        msg = "missing timestamp"
        raise ValueError(msg)
    return np.asarray(ts.dt.as_unit("ns").astype("int64"), dtype=np.int64)


def entry_index(mark_ns: IntArray, available_ns: npt.ArrayLike) -> IntArray:
    """Index of the first 15:00 mark strictly after each availability time (len = none)."""
    return np.asarray(
        np.searchsorted(mark_ns, np.asarray(available_ns, dtype=np.int64), side="right"),
        dtype=np.int64,
    )


def asof_index(avail_ns: IntArray, query_ns: npt.ArrayLike) -> IntArray:
    """Index of the last row available at or before each query time (-1 = none)."""
    return np.asarray(
        np.searchsorted(avail_ns, np.asarray(query_ns, dtype=np.int64), side="right") - 1,
        dtype=np.int64,
    )


def pillar_z(
    x: npt.ArrayLike, *, change: int = CHANGE, window: int = SD_WINDOW, clip: float = PILLAR_CLIP
) -> FloatArray:
    """Clipped change / trailing sd of changes (ruling E3); NaN until both windows are full.

    ``x[t]`` uses data known at t only; ``z[t]`` depends on ``x[t - change - window + 1 .. t]``.
    """
    v = pd.Series(np.asarray(x, dtype=float))
    ch = v - v.shift(change)
    sd = ch.rolling(window, min_periods=window).std(ddof=1)
    z = (ch / sd).where(sd > 0)
    return np.asarray(z.clip(-clip, clip), dtype=float)


def crowding(
    long_c: Mapping[str, float],
    short_c: Mapping[str, float],
    oi_c: Mapping[str, float],
    dv01_usd: Mapping[str, float],
    *,
    front: Sequence[str] = FRONT_ROOTS,
    back: Sequence[str] = BACK_ROOTS,
) -> float:
    """DV01-weighted curve crowding L of one report (ruling T2); missing roots count zero.

    Returns (net DV01 front - net DV01 back) / open-interest DV01 of front and back roots.
    """

    def net(r: str) -> float:
        if r not in long_c:
            return 0.0
        return (long_c[r] - short_c[r]) * dv01_usd[r]

    num = sum(net(r) for r in front) - sum(net(r) for r in back)
    den = sum(oi_c[r] * dv01_usd[r] for r in (*front, *back) if r in oi_c)
    return num / den if den > 0 else math.nan


def decile_flags(
    values: npt.ArrayLike, window: int = TFF_WINDOW, q: float = DECILE
) -> tuple[BoolArray, BoolArray]:
    """Top / bottom decile of each value within its trailing ``window`` values (itself included)."""
    v = np.asarray(values, dtype=float)
    top = np.zeros(len(v), dtype=bool)
    bot = np.zeros(len(v), dtype=bool)
    if len(v) < window:
        return top, bot
    win = np.lib.stride_tricks.sliding_window_view(v, window)
    hi = np.quantile(win, 1.0 - q, axis=1)
    lo = np.quantile(win, q, axis=1)
    cur = v[window - 1 :]
    ok = np.isfinite(win).all(axis=1)
    top[window - 1 :] = ok & (cur >= hi)
    bot[window - 1 :] = ok & (cur <= lo)
    return top, bot


def yield_change_bp(p0: npt.ArrayLike, p1: npt.ArrayLike, dv01_bp: npt.ArrayLike) -> FloatArray:
    """Yield change (bp, positive = yields up) of a futures move ``p0 -> p1`` (points)."""
    return np.asarray(
        -100.0 * (np.asarray(p1, float) - np.asarray(p0, float)) / np.asarray(dv01_bp, float),
        dtype=float,
    )


def last_same_contract(inst: IntArray, start: int, end: int) -> int:
    """Last index in [start, end] before the contract held from ``start`` stops being the front."""
    seg = inst[start : end + 1]
    bad = np.flatnonzero(seg != inst[start])
    return start + int(bad[0]) - 1 if len(bad) else end


def nw_t(x: npt.ArrayLike, lag: int = NW_LAG) -> float:
    """Newey-West (Bartlett) t of the mean."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def holm(pvals: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(pvals.items(), key=lambda kv: kv[1])
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def p_two_sided(t: float) -> float:
    """Normal two-sided p of a t statistic (1 when undefined)."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else 1.0


# ---------------------------------------------------------------------------------------------
# Data
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """15:00 marks of one Treasury root on the session calendar."""

    root: str
    close: FloatArray
    inst: IntArray
    dv01_bp: FloatArray  # price bp of par per yield bp, known before the session (R5)


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Session calendar (R1)."""

    days: pd.DatetimeIndex  # naive session dates
    mark_ns: IntArray
    years: IntArray


def _mark_frame(raw: pd.DataFrame) -> pd.DataFrame:
    """Last bar starting 14:00-14:59 New York on its session date, per (session, instrument)."""
    ts = pd.to_datetime(raw["ts"])
    ts = ts.dt.tz_localize("UTC") if ts.dt.tz is None else ts.dt.tz_convert("UTC")
    ny = ts.dt.tz_convert(NY)
    sess = pd.to_datetime(raw["session_date"]).dt.normalize()
    keep = (ny.dt.hour == 14) & (ny.dt.tz_localize(None).dt.normalize() == sess)
    df = pd.DataFrame(
        {
            "session": sess[keep],
            "ts": ts[keep],
            "instrument_id": raw.loc[keep, "instrument_id"].astype(np.int64),
            "close": raw.loc[keep, "close"].astype(float),
        }
    )
    df = df.sort_values("ts").groupby(["session", "instrument_id"], as_index=False).last()
    return df.loc[df["session"] <= pd.Timestamp(DEV_END)]


def rates_marks(root: str) -> pd.DataFrame:
    """Front-contract 15:00 marks of a Treasury root from ``rates_1m`` v2 (one per session)."""
    con = store.connect(panel_version="v2")
    raw = con.execute(
        "SELECT session_date, ts, instrument_id, close FROM rates_1m "
        "WHERE root = ? AND ts < ? AND hour(ts) BETWEEN 17 AND 20",
        [root, CUTOFF.to_pydatetime()],
    ).df()
    m = _mark_frame(raw)
    if m["session"].duplicated().any():
        msg = f"{root}: more than one front contract in a session"
        raise ValueError(msg)
    return m.set_index("session")


def panel_sessions_without_mark(root: str, marked: pd.DatetimeIndex) -> list[str]:
    """Panel sessions in the window with no bar 14:00-14:59 New York (early closes, gaps)."""
    con = store.connect(panel_version="v2")
    got = con.execute(
        "SELECT DISTINCT session_date FROM rates_1m WHERE root = ? AND ts < ?",
        [root, CUTOFF.to_pydatetime()],
    ).df()
    days = pd.DatetimeIndex(pd.to_datetime(got["session_date"])).normalize()
    days = days[(days >= pd.Timestamp(DEV_START)) & (days <= pd.Timestamp(DEV_END))]
    return sorted(str(d.date()) for d in days.difference(marked))


def rolls_front(root: str) -> pd.DataFrame:
    """Volume front and second contract per session (2018 and earlier)."""
    path = DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
    r = pd.read_parquet(path, filters=[("root", "==", root)])
    r = r.assign(session=pd.to_datetime(r["session_date"]).dt.normalize())
    r = r.loc[r["session"] <= pd.Timestamp(DEV_END)]
    out = pd.DataFrame(
        {
            "front": r["front_id"].astype(np.int64).to_numpy(),
            "second": r["second_id"].fillna(-1).astype(np.int64).to_numpy(),
        },
        index=pd.DatetimeIndex(r["session"]),
    )
    return out.sort_index()


def norm_marks(root: str, fronts: pd.DataFrame) -> pd.DataFrame:
    """15:00 marks of every front or second contract of a non-Treasury root, 2010-2018."""
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    globs = [base / f"year={y}" / "*.parquet" for y in range(2010, 2019)]
    globs = [g for g in globs if any(g.parent.glob("*.parquet"))]
    ids = sorted({*fronts["front"].tolist(), *fronts["second"].tolist()} - {-1})
    con = connect_utc()
    files = "[" + ", ".join(sql_string_literal(g) for g in globs) + "]"
    con.execute(f"CREATE VIEW b AS SELECT * FROM read_parquet({files}, union_by_name = true)")
    con.register("ids", pd.DataFrame({"id": ids}))
    raw = con.execute(
        "SELECT session_date, ts_event AS ts, instrument_id, close FROM b "
        "WHERE ts_event < ? AND hour(ts_event) BETWEEN 17 AND 20 "
        "AND instrument_id IN (SELECT id FROM ids)",
        [CUTOFF.to_pydatetime()],
    ).df()
    return _mark_frame(raw)


def chained_log_index(marks: pd.DataFrame, fronts: pd.DataFrame) -> pd.Series:
    """Roll-free log price index on the root's own sessions (ruling E2)."""
    px = marks.pivot_table(index="session", columns="instrument_id", values="close")
    px = px.sort_index()
    ff = px.ffill()
    fr = fronts["front"].reindex(px.index)
    rows: list[tuple[pd.Timestamp, float]] = []
    prev: pd.Timestamp | None = None
    pos = {d: i for i, d in enumerate(px.index)}
    col = {c: j for j, c in enumerate(px.columns)}
    pxa, ffa = px.to_numpy(float), ff.to_numpy(float)
    for day, c in fr.dropna().astype(np.int64).items():
        if c not in col or not np.isfinite(pxa[pos[day], col[c]]):
            continue
        if prev is None:
            rows.append((day, 0.0))
        else:
            p0 = ffa[pos[prev], col[c]]
            p1 = pxa[pos[day], col[c]]
            rows.append((day, math.log(p1 / p0) if np.isfinite(p0) else 0.0))
        prev = day
    s = pd.Series(dict(rows), dtype=float).sort_index()
    return s.cumsum()


def red_pack_index() -> tuple[pd.Series, pd.Series, date]:
    """Chained red-pack rate (bp) per GE trade date and its availability (UTC ns)."""
    g = read_stir_strip("GE", end="2019-01-01")
    g = g.loc[g["family"].eq("quarterly")]
    last = max(g["trade_date"])
    if last > DEV_END:
        msg = "a GE row after 2018 was read"
        raise AssertionError(msg)
    g = g.assign(day=pd.to_datetime(g["trade_date"]))
    rate = g.pivot_table(index="day", columns="contract_key", values="settle_px")
    rate = ((100.0 - rate) * 100.0).sort_index()
    ff = rate.ffill()
    pack = g.loc[g["forward_position"].between(5, 8)].groupby("day")["contract_key"].agg(list)
    avail = pd.to_datetime(g.groupby("day")["available_at"].max(), utc=True)
    days = rate.index
    vals = [0.0]
    for d0, d1 in itertools.pairwise(days):
        keys = pack.get(d0, [])
        if len(keys) != 4:
            vals.append(0.0)
            continue
        ch = ff.loc[d1, keys].to_numpy(float) - ff.loc[d0, keys].to_numpy(float)
        vals.append(float(np.nanmean(ch)) if np.isfinite(ch).any() else 0.0)
    idx = pd.Series(np.cumsum(vals), index=days)
    av = pd.Series(utc_ns(avail.reindex(days)), index=days)
    return idx, av, last


def breakeven() -> tuple[pd.Series, IntArray, date]:
    """``t5yifr_pct`` by date with ``available_at`` (UTC ns), 2018 and earlier."""
    t = pd.read_parquet(
        DATA_DIR / "macro" / "tips_fred",
        filters=[("year", "<=", 2018)],
        columns=["date", "t5yifr_pct", "available_at"],
    )
    t = t.loc[t["t5yifr_pct"].notna()].sort_values("available_at")
    if t["date"].max() >= CUTOFF:
        msg = "a breakeven dated 2019 was read"
        raise AssertionError(msg)
    av = utc_ns(t["available_at"])
    return (
        pd.Series(t["t5yifr_pct"].to_numpy(float), index=pd.DatetimeIndex(t["date"])),
        av,
        t["date"].max().date(),
    )


def gsw_known() -> tuple[pd.DataFrame, date]:
    """GSW curve rows dated 2018 or earlier, relabelled by their availability date (R5)."""
    c = load_gsw_curve()
    c = c.loc[c["date"] < CUTOFF]
    last = c["date"].max().date()
    out = c.drop(columns=["date"]).rename(columns={"available_at": "date"})
    return out.sort_values("date", ignore_index=True), last


def dv01_bp(root: str, days: pd.DatetimeIndex, curve: pd.DataFrame) -> FloatArray:
    """Library DV01 (price bp per yield bp) from curves available before each date."""
    labels = pd.DatetimeIndex(days).normalize().tz_localize("UTC")
    return np.asarray(futures_dv01_bp_series(root, labels, curve=curve).to_numpy(), dtype=float)


def dv01_usd(root: str, dv: npt.ArrayLike) -> FloatArray:
    """USD per yield bp of one contract from the library DV01 (price bp per 100 par)."""
    return np.asarray(dv, dtype=float) / 100.0 * units.spec(root).point_usd


def tff_reports() -> tuple[pd.DataFrame, pd.DataFrame, date]:
    """Futures-only TFF rows of ZT, ZF, ZB, UB (kept) and the dropped release-estimated reports."""
    t = pd.read_parquet(
        DATA_DIR / "positioning" / "cftc_tff",
        filters=[("year", "<=", 2018), ("report_type", "==", REPORT_TYPE)],
    )
    last = t["report_date"].max().date()
    if last > DEV_END:
        msg = "a TFF report dated 2019 was read"
        raise AssertionError(msg)
    t = t.loc[t["contract"].isin([*FRONT_ROOTS, *BACK_ROOTS])]
    est = t["release_estimated"].astype(bool)
    dropped = (
        t.loc[est, ["report_date", "available_at"]]
        .drop_duplicates("report_date")
        .sort_values("report_date")
    )
    return t.loc[~est], dropped, last


def eom1_daily() -> pd.Series:
    """EOM-1 H1 development daily net (book ledger v1, study-window view)."""
    d = pd.read_parquet(
        DATA_DIR / "book" / "v1" / "admission_streams.parquet",
        filters=[("sleeve", "==", "EOM-1"), ("window", "==", ledger.DEVELOPMENT)],
    )
    s = pd.Series(
        d["net_bp"].to_numpy(float), index=pd.DatetimeIndex(pd.to_datetime(d["session_date"]))
    )
    return s.loc[s.index <= pd.Timestamp(DEV_END)].sort_index()


# ---------------------------------------------------------------------------------------------
# P&L engines
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Trades and daily series of one variant on the calendar."""

    trades: pd.DataFrame  # entry, exit (calendar idx), side, gross, cost, net, orders
    gross: FloatArray  # daily gross, yield bp per USD 3k DV01
    net: FloatArray  # daily net
    orders: float  # order DV01 traded, units of USD 3k DV01
    skipped: dict[str, int]
    rt: float  # card round trip at full size


def run_rebalance(
    *, leg: Leg, entries: IntArray, weights: FloatArray, order_bp: float, n: int
) -> Book:
    """ECON-1 positions held between rebalance entries (ruling E4)."""
    gross = np.zeros(n)
    cost = np.zeros(n)
    rows: list[dict[str, Any]] = []
    skipped = {"zero_length_roll": 0, "beyond_2018": 0}
    carry_w, carry_inst, carry_end = 0.0, -1, -1
    k_last = int(np.searchsorted(entries, n - 1, side="right"))  # entries[k] <= n - 1
    for k in range(k_last):
        s = int(entries[k])
        e = int(entries[k + 1]) if k + 1 < len(entries) else n + 10**6
        w = float(weights[k])
        x = last_same_contract(leg.inst, s, min(e, n - 1))
        if e > n - 1 and x == n - 1:
            skipped["beyond_2018"] += 1
            if carry_w != 0.0 and carry_end == s:
                cost[s] += abs(carry_w) * order_bp  # close the carried position
                rows[-1]["cost"] += abs(carry_w) * order_bp
            carry_w = 0.0
            continue
        same = carry_end == s and carry_inst == int(leg.inst[s])
        traded = abs(w - carry_w) if same else abs(w)
        if not same and carry_w != 0.0 and carry_end == s:
            cost[s] += abs(carry_w) * order_bp
            rows[-1]["cost"] += abs(carry_w) * order_bp
        if x == s:
            skipped["zero_length_roll"] += 1
            if same and carry_w != 0.0:
                cost[s] += abs(carry_w) * order_bp  # the carried position exits before the roll
                rows[-1]["cost"] += abs(carry_w) * order_bp
            carry_w = 0.0
            continue
        cost[s] += traded * order_bp
        dy = yield_change_bp(leg.close[s:x], leg.close[s + 1 : x + 1], leg.dv01_bp[s])
        gross[s + 1 : x + 1] += -w * dy
        forced = x < e
        nxt_dropped = k + 1 >= len(entries) or int(entries[k + 1]) > n - 1
        exit_cost = abs(w) * order_bp if forced else 0.0
        cost[x] += exit_cost
        rows.append(
            {
                "entry": s,
                "exit": x,
                "side": 1 if w > 0 else -1,
                "weight": w,
                "gross": float(-w * dy.sum()),
                "cost": traded * order_bp + exit_cost,
            }
        )
        carry_w, carry_inst, carry_end = (0.0, -1, -1) if forced else (w, int(leg.inst[s]), x)
        if nxt_dropped and not forced:
            cost[x] += abs(w) * order_bp
            rows[-1]["cost"] += abs(w) * order_bp
            carry_w = 0.0
    tr = pd.DataFrame(rows)
    tr = tr.assign(net=tr["gross"] - tr["cost"])
    return Book(
        trades=tr,
        gross=gross,
        net=gross - cost,
        orders=float(cost.sum() / order_bp),
        skipped=skipped,
        rt=2.0 * order_bp,
    )


def run_pairs(
    *,
    long_leg: Leg,
    short_leg: Leg,
    entries: IntArray,
    sides: npt.ArrayLike,
    hold: int,
    order_bp: Mapping[str, float],
    n: int,
) -> Book:
    """TFF-1 two-leg trades: side +1 = long ``long_leg`` and short ``short_leg`` (ruling T6)."""
    gross = np.zeros(n)
    cost = np.zeros(n)
    rows: list[dict[str, Any]] = []
    skipped = {"zero_length_roll": 0, "beyond_2018": 0}
    per_order = order_bp[long_leg.root] + order_bp[short_leg.root]
    for s_raw, side_raw in zip(entries, np.asarray(sides), strict=True):
        s, side = int(s_raw), int(side_raw)
        if s > n - 1:
            skipped["beyond_2018"] += 1
            continue
        e = s + hold
        x = min(
            last_same_contract(long_leg.inst, s, min(e, n - 1)),
            last_same_contract(short_leg.inst, s, min(e, n - 1)),
        )
        if e > n - 1 and x == n - 1:
            skipped["beyond_2018"] += 1
            continue
        if x == s:
            skipped["zero_length_roll"] += 1
            continue
        dy_l = yield_change_bp(
            long_leg.close[s:x], long_leg.close[s + 1 : x + 1], long_leg.dv01_bp[s]
        )
        dy_s = yield_change_bp(
            short_leg.close[s:x], short_leg.close[s + 1 : x + 1], short_leg.dv01_bp[s]
        )
        pnl = side * (dy_s - dy_l)
        gross[s + 1 : x + 1] += pnl
        cost[s] += per_order
        cost[x] += per_order
        rows.append(
            {
                "entry": s,
                "exit": x,
                "side": side,
                "weight": float(side),
                "gross": float(pnl.sum()),
                "cost": 2.0 * per_order,
            }
        )
    tr = pd.DataFrame(rows, columns=["entry", "exit", "side", "weight", "gross", "cost"])
    tr = tr.assign(net=tr["gross"] - tr["cost"])
    return Book(
        trades=tr,
        gross=gross,
        net=gross - cost,
        orders=float(4 * len(tr)),
        skipped=skipped,
        rt=2.0 * per_order,
    )


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def _mean(v: FloatArray) -> float:
    return float(v.mean()) if len(v) else math.nan


def _block(tr: pd.DataFrame) -> dict[str, Any]:
    g = tr["gross"].to_numpy(float)
    nt = tr["net"].to_numpy(float)
    return {
        "n": len(tr),
        "gross_bp": _mean(g),
        "net_bp": _mean(nt),
        "net_sum_bp": float(nt.sum()),
        "hit_rate": float((nt > 0).mean()) if len(nt) else math.nan,
    }


def concentration(tr: pd.DataFrame, net_daily: FloatArray, years: IntArray) -> dict[str, Any]:
    """PROCESS 2c concentration of the net P&L."""
    nt = tr["net"].to_numpy(float)
    total = float(nt.sum())
    srt = np.sort(nt)[::-1]
    top5 = float(srt[:5].sum())
    k1 = max(1, math.ceil(0.01 * len(nt)))
    tyears = years[tr["entry"].to_numpy(int)]
    loyo = {int(y): _mean(nt[tyears != y]) for y in np.unique(tyears) if (tyears != y).any()}
    pos_total = total > 0
    return {
        "total_net_bp": total,
        "top5_net_bp": top5,
        "top5_share_of_net": top5 / total if pos_total else math.nan,
        "best_trade_share_of_net": float(srt[0]) / total if pos_total and len(srt) else math.nan,
        "best_day_share_of_net": float(net_daily.max()) / float(net_daily.sum())
        if net_daily.sum() > 0
        else math.nan,
        "net_bp_per_trade_without_best_1pct": _mean(srt[k1:]),
        "leave_one_year_out_net_bp_per_trade": loyo,
        "min_leave_one_year_out": min(loyo.values()) if loyo else math.nan,
        "note": "shares undefined (null) when total net <= 0",
    }


def stats(book: Book, cal: Calendar, eom: pd.Series) -> dict[str, Any]:
    """Every reported number of one variant."""
    tr = book.trades
    n = len(tr)
    yrs = cal.years
    out: dict[str, Any] = {"trades": n, "skipped": book.skipped, "round_trip_bp": book.rt}
    if n == 0:
        out["pass_rule"] = {"all_pass": False}
        return out
    out |= _block(tr)
    out["gross_bp_per_trade"] = out.pop("gross_bp")
    out["net_bp_per_trade"] = out.pop("net_bp")
    out["net_t"] = nw_t(book.net)
    out["gross_t"] = nw_t(book.gross)
    out["daily_mean_net_bp"] = float(book.net.mean())
    out["daily_sd_net_bp"] = float(book.net.std(ddof=1))
    out["annualised_sharpe_daily"] = (
        float(book.net.mean() / book.net.std(ddof=1) * math.sqrt(252.0))
        if book.net.std() > 0
        else math.nan
    )
    out["gross_over_round_trip"] = out["gross_bp_per_trade"] / book.rt
    first = int(tr["entry"].min())
    span = (cal.days[-1] - cal.days[first]).days / 365.25
    per_year = n / span
    sd = float(tr["net"].std(ddof=1)) if n > 1 else math.nan
    out["trades_per_year"] = per_year
    out["net_sd_per_trade_bp"] = sd
    out["validation_mde_bp"] = 2.0 * sd / math.sqrt(per_year * VAL_YEARS)
    out["validation_mde_80pct_bp"] = 2.8 * sd / math.sqrt(per_year * VAL_YEARS)
    out["turnover"] = {
        "orders_usd3k_dv01_per_year": book.orders / span,
        "trades_per_year": per_year,
        "mean_sessions_held": float((tr["exit"] - tr["entry"]).mean()),
        "share_of_sessions_with_position": float(np.mean(_open_mask(tr, len(cal.days))[first:])),
    }
    ty = yrs[tr["entry"].to_numpy(int)]
    out["years"] = {
        int(y): _block(tr.loc[ty == y]) | {"daily_net_sum_bp": float(book.net[yrs == y].sum())}
        for y in np.unique(yrs)
    }
    subs: dict[str, Any] = {}
    for name, (a, b) in SUBPERIODS.items():
        m = (ty >= a) & (ty <= b)
        dm = (yrs >= a) & (yrs <= b)
        subs[name] = _block(tr.loc[m]) | {
            "daily_net_sum_bp": float(book.net[dm].sum()),
            "daily_gross_sum_bp": float(book.gross[dm].sum()),
            "daily_net_t": nw_t(book.net[dm]),
        }
    out["subperiods"] = subs
    out["sides"] = {
        "long_or_flattener": _block(tr.loc[tr["side"] > 0]),
        "short_or_steepener": _block(tr.loc[tr["side"] < 0]),
    }
    out["concentration"] = concentration(tr, book.net, yrs)
    out["corr_eom1"] = eom_corr(book, cal, eom)
    out["pass_rule"] = pass_rule(out)
    return out


def _open_mask(tr: pd.DataFrame, n: int) -> BoolArray:
    m = np.zeros(n, dtype=bool)
    for s, x in zip(tr["entry"].to_numpy(int), tr["exit"].to_numpy(int), strict=True):
        m[s + 1 : x + 1] = True
    return m


def eom_corr(book: Book, cal: Calendar, eom: pd.Series) -> dict[str, Any]:
    """Correlation of the daily net with EOM-1 H1's development daily net (ruling R8)."""
    mtm = pd.Series(book.net, index=cal.days)
    booked = np.zeros(len(cal.days))
    np.add.at(booked, book.trades["exit"].to_numpy(int), book.trades["net"].to_numpy(float))
    exitb = pd.Series(booked, index=cal.days)
    common = mtm.index.intersection(eom.index)
    a, b, e = mtm.loc[common], exitb.loc[common], eom.loc[common]
    return {
        "common_sessions": len(common),
        "corr_mtm_net": float(np.corrcoef(a, e)[0, 1]) if a.std() > 0 else math.nan,
        "corr_exit_booked_net": float(np.corrcoef(b, e)[0, 1]) if b.std() > 0 else math.nan,
    }


def pass_rule(st: Mapping[str, Any]) -> dict[str, Any]:
    """The four L0 gates (PROCESS section 1)."""
    signs = {k: v["daily_net_sum_bp"] > 0 for k, v in st["subperiods"].items()}
    out = {
        "net_t_ge_2": bool(st["net_t"] >= T_PASS),
        "sign_2_of_3_and_2016_18_positive": bool(sum(signs.values()) >= 2 and signs["2016-18"]),
        "gross_ge_3x_round_trip": bool(
            st["gross_bp_per_trade"] >= GROSS_MULTIPLE * st["round_trip_bp"]
        ),
        "validation_mde_le_dev_mean": bool(st["validation_mde_bp"] <= st["net_bp_per_trade"]),
    }
    out["all_pass"] = all(out.values())
    out["subperiod_positive"] = signs
    return out


# ---------------------------------------------------------------------------------------------
# Records
# ---------------------------------------------------------------------------------------------


class Trials:
    """Collects trials.jsonl rows."""

    def __init__(self, code: str) -> None:
        """Start an empty log for the code hash ``code``."""
        self.code = code
        self.rows: list[dict[str, Any]] = []

    def add(
        self, cand: str, metric: str, value: float, unit: str, *, n: int, note: str = ""
    ) -> None:
        """One number; a non-finite value is logged as status ``failed`` with value 0."""
        fin = math.isfinite(float(value))
        self.rows.append(
            {
                "candidate_id": cand,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": round(float(value), 6) if fin else 0.0,
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok" if fin else "failed",
                "note": note if fin else f"undefined value; {note}".rstrip("; "),
            }
        )

    def add_block(self, cand: str, st: Mapping[str, Any], note: str = "") -> None:
        """The decision numbers of one variant."""
        n = int(st["trades"])
        if n == 0:
            self.add(cand, "trades", 0.0, "count", n=0, note=note)
            return
        for key, metric, unit in (
            ("net_t", "nw_t", "t"),
            ("trades", "trades", "count"),
            ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
            ("net_bp_per_trade", "net_bp_per_trade", "bp"),
            ("gross_t", "gross_nw_t", "t"),
            ("gross_over_round_trip", "gross_over_round_trip", "ratio"),
            ("validation_mde_bp", "validation_mde_bp", "bp"),
            ("annualised_sharpe_daily", "sharpe_annual_daily_net", "ratio"),
        ):
            self.add(cand, metric, st[key], unit, n=n, note=note)
        for name, v in st["subperiods"].items():
            self.add(cand, f"sub_{name}_net_bp_per_trade", v["net_bp"], "bp", n=int(v["n"]))
            self.add(cand, f"sub_{name}_gross_bp_per_trade", v["gross_bp"], "bp", n=int(v["n"]))
            self.add(cand, f"sub_{name}_daily_net_sum", v["daily_net_sum_bp"], "bp", n=int(v["n"]))
        c = st["concentration"]
        self.add(cand, "top5_share_of_net", c["top5_share_of_net"], "ratio", n=n)
        self.add(cand, "corr_eom1_daily_net", st["corr_eom1"]["corr_mtm_net"], "corr", n=n)
        fails = ", ".join(k for k, v in st["pass_rule"].items() if v is False)
        self.add(cand, "rule_all_pass", float(st["pass_rule"]["all_pass"]), "pass", n=n, note=fails)


def clean(obj: Any) -> Any:
    """JSON-safe copy (NaN -> null, numpy scalars -> Python, floats rounded)."""
    if isinstance(obj, dict):
        return {str(k): clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [clean(v) for v in obj]
    if isinstance(obj, bool | np.bool_):
        return bool(obj)
    if isinstance(obj, int | np.integer):
        return int(obj)
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else round(float(obj), 5)
    return obj


# ---------------------------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Everything both cards read."""

    cal: Calendar
    legs: dict[str, Leg]
    curve: pd.DataFrame
    order_bp: dict[str, float]
    eom: pd.Series
    last_read: dict[str, str]
    excluded_sessions: dict[str, Any]


def load_market() -> Market:
    """Treasury marks, the calendar, DV01s, costs and the EOM-1 series."""
    marks = {r: rates_marks(r) for r in ("ZN", "ZF", "ZT")}
    common = marks["ZN"].index
    for r in ("ZF", "ZT"):
        common = common.intersection(marks[r].index)
    days = pd.DatetimeIndex(common[(common >= pd.Timestamp(DEV_START))]).sort_values()
    excluded: dict[str, Any] = {r: len(m.index.difference(days)) for r, m in marks.items()}
    excluded["ZN_panel_sessions_without_a_14h_bar"] = panel_sessions_without_mark("ZN", days)
    curve, gsw_last = gsw_known()
    legs = {
        r: Leg(
            root=r,
            close=marks[r]["close"].reindex(days).to_numpy(float),
            inst=marks[r]["instrument_id"].reindex(days).to_numpy(np.int64),
            dv01_bp=dv01_bp(r, days, curve),
        )
        for r in marks
    }
    costs = desk_cost.load()
    order = {r: costs[r].order_cost_bp(desk_cost.DECISION_K) for r in ("ZN", "ZF", "ZT")}
    cal = Calendar(days=days, mark_ns=ny_ns(days), years=np.asarray(days.year, dtype=np.int64))
    last = {
        **{f"rates_1m_{r}": str(m.index.max().date()) for r, m in marks.items()},
        "gsw_curve_date": str(gsw_last),
    }
    return Market(
        cal=cal,
        legs=legs,
        curve=curve,
        order_bp=order,
        eom=eom1_daily(),
        last_read=last,
        excluded_sessions=excluded,
    )


def econ_pillars(mk: Market) -> tuple[pd.DataFrame, IntArray, dict[str, str]]:
    """Clipped pillar z-scores on the calendar and the availability of the latest input (ns)."""
    cal = mk.cal
    q = cal.mark_ns
    be, be_av, be_last = breakeven()
    i1 = asof_index(be_av, q)
    x1 = np.where(i1 >= 0, be.to_numpy()[np.maximum(i1, 0)], np.nan)
    av1 = np.where(i1 >= 0, be_av[np.maximum(i1, 0)], 0)
    fut: dict[str, FloatArray] = {}
    fut_av: dict[str, IntArray] = {}
    last: dict[str, str] = {"tips_fred_t5yifr": str(be_last)}
    for r in ("HG", "CL", "ES"):
        fr = rolls_front(r)
        idx = chained_log_index(norm_marks(r, fr), fr)
        av = ny_ns(idx.index)
        j = asof_index(av, q)
        fut[r] = np.where(j >= 0, idx.to_numpy()[np.maximum(j, 0)], np.nan)
        fut_av[r] = np.where(j >= 0, av[np.maximum(j, 0)], 0)
        last[f"norm_ohlcv_1m_{r}"] = str(idx.index.max().date())
    pk, pk_av, pk_last = red_pack_index()
    pav = pk_av.to_numpy(np.int64)
    order = np.argsort(pav, kind="stable")
    j4 = asof_index(pav[order], q)
    x4 = np.where(j4 >= 0, pk.to_numpy()[order][np.maximum(j4, 0)], np.nan)
    av4 = np.where(j4 >= 0, pav[order][np.maximum(j4, 0)], 0)
    last["stir_strip_GE_trade_date"] = str(pk_last)
    z = pd.DataFrame(
        {
            "p1_breakeven": pillar_z(x1),
            "p2_hg_cl": pillar_z((fut["HG"] + fut["CL"]) / 2.0),
            "p3_es": pillar_z(fut["ES"]),
            "p4_redpack": pillar_z(x4),
        },
        index=cal.days,
    )
    latest = np.maximum.reduce([av1, fut_av["HG"], fut_av["CL"], fut_av["ES"], av4])
    return z, np.asarray(latest, dtype=np.int64), last


def econ_book(
    mk: Market,
    z: pd.DataFrame,
    latest: IntArray,
    *,
    root: str,
    cols: Sequence[str],
    monthly: bool,
) -> tuple[Book, dict[str, Any]]:
    """Rebalance schedule and positions of one ECON-1 variant."""
    sig = z.loc[:, list(cols)].mean(axis=1, skipna=False).to_numpy(float)
    ok = np.isfinite(sig)
    first = int(np.flatnonzero(ok)[0])
    if monthly:
        ym = mk.cal.days.year * 12 + mk.cal.days.month
        new_month = np.r_[True, np.diff(np.asarray(ym)) != 0]
        dec = np.flatnonzero(new_month & ok & (np.arange(len(ok)) >= first))
    else:
        dec = np.arange(first, len(ok), REBAL_EVERY)
    if not ok[dec].all():
        msg = "a rebalance session lacks a pillar"
        raise ValueError(msg)
    entries = entry_index(mk.cal.mark_ns, latest[dec])
    w = -np.clip(sig[dec], -1.0, 1.0)
    book = run_rebalance(
        leg=mk.legs[root],
        entries=entries,
        weights=w,
        order_bp=mk.order_bp[root],
        n=len(mk.cal.days),
    )
    info = {
        "first_decision": str(mk.cal.days[first].date()),
        "rebalances": len(dec),
        "entry_lag_sessions": {
            str(k): int(v)
            for k, v in zip(*np.unique(entries - dec, return_counts=True), strict=True)
        },
        "mean_abs_position": float(np.abs(w).mean()),
        "share_at_cap": float((np.abs(w) >= 1.0).mean()),
    }
    return book, info


def card_econ(mk: Market, log: Trials) -> dict[str, Any]:
    """L3 ECON-1."""
    z, latest, last = econ_pillars(mk)
    all4 = ["p1_breakeven", "p2_hg_cl", "p3_es", "p4_redpack"]
    rt_zn = 2.0 * mk.order_bp["ZN"]
    print(f"ECON-1 round trip (ZN, USD 3k DV01, desk-v1): {rt_zn:.4f} bp")  # before any mean
    variants = {
        "H1/l0b15": ("ZN", all4, False),
        "Sa/zf": ("ZF", all4, False),
        "Sb/pillars14": ("ZN", ["p1_breakeven", "p4_redpack"], False),
        "Sc/monthly": ("ZN", all4, True),
    }
    out: dict[str, Any] = {"round_trip_bp_ZN": rt_zn, "round_trip_bp_ZF": 2 * mk.order_bp["ZF"]}
    res: dict[str, Any] = {}
    books: dict[str, Book] = {}
    for key, (root, cols, monthly) in variants.items():
        book, info = econ_book(mk, z, latest, root=root, cols=cols, monthly=monthly)
        books[key] = book
        res[key] = stats(book, mk.cal, mk.eom) | {"schedule": info}
    pv = {k: p_two_sided(res[k]["net_t"]) for k in variants if not k.startswith("H1")}
    hp = holm(pv)
    for k, p in pv.items():
        res[k]["p_net"] = p
        res[k]["holm_p_net"] = hp[k]
    for k, st in res.items():
        log.add_block(f"ECON-1/{k}", st)
        if k in hp:
            log.add(f"ECON-1/{k}", "holm_p_net", hp[k], "p", n=int(st["trades"]))
    zc = z.dropna()
    out |= {
        "variants": res,
        "pillars": {
            "sessions_with_all": len(zc),
            "corr": zc.corr().round(3).to_dict(),
            "share_clipped": {c: float((zc[c].abs() >= PILLAR_CLIP).mean()) for c in zc},
            "signal_mean": float(zc.mean(axis=1).mean()),
            "signal_sd": float(zc.mean(axis=1).std()),
        },
        "last_read": last,
    }
    out["_daily"] = {k: b.net for k, b in books.items()}
    return out


def tff_measure(mk: Market) -> tuple[pd.DataFrame, pd.DataFrame, date]:
    """L and the asset-manager L per kept report, with release times (ruling T2/T3)."""
    t, dropped, last = tff_reports()
    rel = pd.to_datetime(t["available_at"], utc=True)
    t = t.assign(release=rel, rel_day=rel.dt.tz_convert(NY).dt.tz_localize(None).dt.normalize())
    rows: list[dict[str, Any]] = []
    roots = [*FRONT_ROOTS, *BACK_ROOTS]
    dv = {}
    days = pd.DatetimeIndex(sorted(t["rel_day"].unique()))
    for r in roots:
        dv[r] = pd.Series(dv01_usd(r, dv01_bp(r, days, mk.curve)), index=days)
    for (rd, rel_ts, rday), g in t.groupby(["report_date", "release", "rel_day"]):
        g2 = g.set_index("contract")
        if not set(FRONT_ROOTS).union({"ZB"}).issubset(g2.index):
            continue
        d = {r: float(dv[r].loc[rday]) for r in roots}
        oi = g2["open_interest_contracts"].to_dict()
        lev = crowding(
            g2["lev_money_long_contracts"].to_dict(),
            g2["lev_money_short_contracts"].to_dict(),
            oi,
            d,
        )
        am = crowding(
            g2["asset_mgr_long_contracts"].to_dict(),
            g2["asset_mgr_short_contracts"].to_dict(),
            oi,
            d,
        )
        rows.append({"report_date": rd, "release": rel_ts, "L_lev": lev, "L_am": am})
    rep = pd.DataFrame(rows).sort_values("release", ignore_index=True)
    return rep, dropped, last


def zn_vol_flag(mk: Market) -> BoolArray:
    """Per session: 10-change vol of ZN above the median of its last 60 values (ruling T5)."""
    zn = mk.legs["ZN"]
    dy = yield_change_bp(zn.close[:-1], zn.close[1:], zn.dv01_bp[:-1])
    same = zn.inst[1:] == zn.inst[:-1]
    ch = pd.Series(np.where(same, dy, np.nan), index=np.arange(1, len(zn.close)))
    valid = ch.dropna()
    vol = valid.rolling(VOL_N, min_periods=VOL_N).std(ddof=1)
    med = vol.rolling(VOL_MED_N, min_periods=VOL_MED_N).median()
    flag = (vol > med).reindex(np.arange(len(zn.close))).ffill()
    return np.asarray(flag.fillna(value=False).to_numpy(bool), dtype=bool)


def card_tff(mk: Market, log: Trials) -> dict[str, Any]:
    """L4 TFF-1."""
    rt = 2.0 * (mk.order_bp["ZN"] + mk.order_bp["ZT"])
    print(f"TFF-1 round trip (ZN + ZT legs, USD 3k DV01 each, desk-v1): {rt:.4f} bp")
    rep, dropped, last = tff_measure(mk)
    rel_ns = utc_ns(rep["release"])
    entries = entry_index(mk.cal.mark_ns, rel_ns)
    vol_at = asof_index(mk.cal.mark_ns, rel_ns)
    vflag = zn_vol_flag(mk)
    vol_ok = np.where(vol_at >= 0, vflag[np.maximum(vol_at, 0)], False)
    in_dev = rep["release"].ge(pd.Timestamp(DEV_START, tz=NY)).to_numpy() & (
        entries <= len(mk.cal.days) - 1
    )
    top, bot = decile_flags(rep["L_lev"].to_numpy(float))
    atop, abot = decile_flags(rep["L_am"].to_numpy(float))
    specs = {
        "H1/l0b15": (top, bot, True, HOLD, 1),
        "Sa/novol": (top, bot, False, HOLD, 1),
        "Sb/assetmgr": (atop, abot, True, HOLD, -1),
        "Sc/hold10": (top, bot, True, HOLD_LONG, 1),
    }
    res: dict[str, Any] = {}
    books: dict[str, Book] = {}
    n = len(mk.cal.days)
    for key, (tp, bt, use_vol, hold, sign) in specs.items():
        gate = in_dev & (vol_ok if use_vol else True)
        fire = gate & (tp | bt)
        side = np.where(tp, 1, -1) * sign
        book = run_pairs(
            long_leg=mk.legs["ZN"],
            short_leg=mk.legs["ZT"],
            entries=entries[fire],
            sides=side[fire],
            hold=hold,
            order_bp=mk.order_bp,
            n=n,
        )
        books[key] = book
        st = stats(book, mk.cal, mk.eom)
        st["signals"] = {
            "releases_in_window": int(in_dev.sum()),
            "fired": int(fire.sum()),
            "top_decile": int((gate & tp).sum()),
            "bottom_decile": int((gate & bt).sum()),
        }
        st["level_beta"] = level_beta(book, mk)
        res[key] = st
    pv = {k: p_two_sided(res[k].get("net_t", math.nan)) for k in specs if not k.startswith("H1")}
    hp = holm(pv)
    for k, p in pv.items():
        res[k]["p_net"] = p
        res[k]["holm_p_net"] = hp[k]
    for k, st in res.items():
        log.add_block(f"TFF-1/{k}", st)
        if k in hp:
            log.add(f"TFF-1/{k}", "holm_p_net", hp[k], "p", n=int(st["trades"]))
    lev = rep.loc[in_dev, "L_lev"]
    return {
        "report_type": REPORT_TYPE,
        "round_trip_bp": rt,
        "variants": res,
        "reports_kept": len(rep),
        "reports_in_window": int(in_dev.sum()),
        "first_release_in_window": str(rep.loc[in_dev, "release"].min()),
        "last_release_in_window": str(rep.loc[in_dev, "release"].max()),
        "dropped_release_estimated": [
            {"report_date": str(r.report_date.date()), "library_release_bound": str(r.available_at)}
            for r in dropped.itertuples()
        ],
        "L_lev_in_window": {"mean": float(lev.mean()), "sd": float(lev.std()), "n": len(lev)},
        "corr_L_lev_L_am": float(rep[["L_lev", "L_am"]].corr().iloc[0, 1]),
        "vol_condition_share_of_releases": float(vol_ok[in_dev].mean()),
        "last_read": {"cftc_tff_report_date": str(last)},
        "_daily": {k: b.net for k, b in books.items()},
    }


def level_beta(book: Book, mk: Market) -> dict[str, float]:
    """OLS beta of daily gross on ZN's daily yield change on sessions with an open trade (2c)."""
    zn = mk.legs["ZN"]
    dy = np.r_[np.nan, yield_change_bp(zn.close[:-1], zn.close[1:], zn.dv01_bp[:-1])]
    dy[1:][zn.inst[1:] != zn.inst[:-1]] = np.nan
    m = _open_mask(book.trades, len(dy)) & np.isfinite(dy)
    if m.sum() < 30:
        return {"beta": math.nan, "n": int(m.sum())}
    x, y = dy[m], book.gross[m]
    b = float(np.cov(x, y, ddof=1)[0, 1] / np.var(x, ddof=1))
    resid = y - b * x
    return {
        "beta_bp_per_bp_zn": b,
        "corr": float(np.corrcoef(x, y)[0, 1]),
        "n": int(m.sum()),
        "residual_mean_bp_per_day": float(resid.mean()),
    }


# ---------------------------------------------------------------------------------------------
# Figures and main
# ---------------------------------------------------------------------------------------------


def figures(cal: Calendar, econ: Mapping[str, Any], tff: Mapping[str, Any]) -> None:
    """Cumulative daily net per variant (figure 1) and H1 net by year (figure 2)."""
    import matplotlib as mpl  # noqa: PLC0415 - optional plotting dependency, loaded at the end

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK})
    colors = (BLUE, ORANGE, AQUA, PURPLE)
    fig, ax = plt.subplots(1, 2, figsize=(11, 3.9), constrained_layout=True)
    for a, card, title in ((ax[0], econ, "ECON-1"), (ax[1], tff, "TFF-1")):
        for (k, daily), c in zip(card["_daily"].items(), colors, strict=True):
            a.plot(
                cal.days, np.cumsum(daily), color=c, lw=2 if k.startswith("H1") else 1.1, label=k
            )
        a.axhline(0, color=INK2, lw=0.8)
        a.set_title(f"{title}: cumulative daily net (desk-v1), development", color=INK)
        a.set_ylabel("yield bp per USD 3k DV01 (sum)")
        a.legend(frameon=False, loc="upper left")
        a.spines[["top", "right"]].set_visible(False)
    fig.savefig(OUT / "fig1_cumulative_net.png", dpi=130)
    plt.close(fig)

    fig, ax = plt.subplots(1, 2, figsize=(11, 3.4), constrained_layout=True)
    for a, card, title in ((ax[0], econ, "ECON-1 H1 (ZN)"), (ax[1], tff, "TFF-1 H1 (ZN-ZT)")):
        yrs = card["variants"]["H1/l0b15"]["years"]
        ys = sorted(yrs)
        xs = np.arange(len(ys))
        a.bar(xs, [yrs[y]["daily_net_sum_bp"] for y in ys], 0.6, color=BLUE)
        a.set_xticks(xs, [f"{y}\nn={yrs[y]['n']}" for y in ys])
        a.axhline(0, color=INK2, lw=0.8)
        a.set_title(f"{title}: net P&L by year (trades by entry year)", color=INK)
        a.set_ylabel("yield bp per USD 3k DV01")
        a.spines[["top", "right"]].set_visible(False)
    fig.savefig(OUT / "fig2_net_by_year.png", dpi=130)
    plt.close(fig)


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def headline(name: str, st: Mapping[str, Any]) -> str:
    """One printable line (no prices, no cost parameters)."""
    if not st["trades"]:
        return f"{name:22s} no trades"
    subs = " / ".join(f"{v['daily_net_sum_bp']:+.1f}" for v in st["subperiods"].values())
    return (
        f"{name:22s} n={st['trades']:4d} gross={st['gross_bp_per_trade']:+.3f} "
        f"net={st['net_bp_per_trade']:+.3f} t={st['net_t']:+.2f} g/RT="
        f"{st['gross_over_round_trip']:.1f} subs(net sum)={subs} "
        f"mde={st['validation_mde_bp']:.2f} pass={st['pass_rule']['all_pass']}"
    )


def iter_rows(rows: Iterable[Mapping[str, Any]]) -> Iterable[str]:
    """JSON lines."""
    for r in rows:
        yield json.dumps(r) + "\n"


def main() -> int:
    """Run both cards and write the outputs."""
    mk = load_market()
    print("sessions:", len(mk.cal.days), mk.cal.days[0].date(), "..", mk.cal.days[-1].date())
    print(
        "excluded:",
        {k: v if isinstance(v, int) else len(v) for k, v in mk.excluded_sessions.items()},
    )
    log = Trials(code_hash())
    econ = card_econ(mk, log)
    tff = card_tff(mk, log)
    last = {**mk.last_read, **econ["last_read"], **tff["last_read"]}
    for k, v in last.items():
        if v > str(DEV_END):
            msg = f"{k}: a date after 2018 was read ({v})"
            raise AssertionError(msg)
    print("last date read per source:", last)
    res: dict[str, Any] = {
        "batch": "research/signals/L0/batch_2026-12-07_b15_slow.md",
        "cards": ["L3 ECON-1", "L4 TFF-1"],
        "run_id": RUN_ID,
        "sample": "development, decisions 2010-06-07..2018-12-31",
        "cost_id": COST_ID,
        "decision_size": "USD 3k DV01 per order and per leg (desk_cost.DECISION_K)",
        "units": "yield bp per USD 3k DV01; t = Newey-West lag 10 on daily net, flat days zero",
        "sessions": len(mk.cal.days),
        "sessions_excluded_no_common_mark": mk.excluded_sessions,
        "last_date_read": last,
        "ECON-1": {k: v for k, v in econ.items() if k != "_daily"},
        "TFF-1": {k: v for k, v in tff.items() if k != "_daily"},
    }
    (OUT / "results.json").write_text(json.dumps(clean(res), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(iter_rows(log.rows))
    figures(mk.cal, econ, tff)
    for card in ("ECON-1", "TFF-1"):
        for k, st in res[card]["variants"].items():
            print(headline(f"{card}/{k}", st))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
