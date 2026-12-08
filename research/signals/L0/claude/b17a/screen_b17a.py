"""L0 batch 17 screen (Claude agent C): cards N1 FLYPCA-1 to N5 AUCRES-1, sleeve track.

Cards and fixed rules: ``research/signals/L0/batch_2026-12-07_b17_sleeves.md`` and the sleeve-track
section of ``research/signals/L0/batch_2026-12-07_b16_sleeves.md`` (binding). Run from the worktree
root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b17a/screen_b17a.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file: no price
level, no trade ledger, no desk-cost parameter. Every reader filters at read time to rows dated
before 2023-01-01, the run asserts it and prints the last date read per source.

Rulings (written before any return was computed; the most literal reading where a card is open)
---------------------------------------------------------------------------------------------------
Common
- R1 Calendar. A session is a CME session date from 2010-06-07 to 2022-12-31 on which ZT, ZF, ZN,
  ZB and UB all have a 15:00 mark in ``rates_1m`` v2. The mark is the close of the last one-minute
  bar starting 14:00-14:59 New York on the session date (PROCESS 2b C1); it is known at 15:00 New
  York. Sessions without all five marks are skipped (counted); the next change spans them within
  one contract. STIR legs use the settlement of the same trade date (GE, SR3 and ZQ settle on the
  13:59-14:00 Chicago window, i.e. the 15:00 New York mark); a missing settlement is carried
  forward.
- R2 Entry clock. ``entry = first session whose 15:00 mark is strictly after the latest input's
  public time`` (``entry_index``). A signal computed from a session's own 15:00 mark is public at
  that mark, so it enters at the NEXT session's mark. This binds N2 and N3, whose card text says
  "from that day's 15:00 mark": the batch-16 rule (execution strictly after the input is public)
  decides, so N2 enters at the first mark after the statement day and N3 at the first mark after
  the Friday. Inputs with an ``available_at`` (STIR settlements, auction results) use it.
- R3 Rolls. A position lives in the contracts that are front at its entry. If any leg's front
  changes before the scheduled exit, the whole trade exits at the last 15:00 mark at which every
  leg still holds its entry contract. A trade whose forced exit equals its entry is not placed
  (counted). Signal series built from changes (N1 PCA input, N2 ZT change) drop a change that spans
  two contracts.
- R4 Window end. Nothing dated 2023 or later is read, so a trade whose scheduled exit lies after
  the last 2022 session (and that no roll closes earlier) is dropped and counted.
- R5 Units. Every leg is USD 3k DV01 per unit at entry (a fly's wings carry |weight| units). DV01
  per contract is ``ustalpha.risk.dv01.futures_dv01_bp_series`` from GSW curves whose
  ``available_at`` precedes the session. A leg's yield change is ``-100 x (exit - entry) /
  dv01_bp`` with the DV01 known at entry; P&L is yield bp per USD 3k DV01, positive when the
  position earns, summed over legs. Daily P&L marks every open leg at each session's mark.
- R6 Costs. Treasury legs ``desk-v1`` per order at USD 3k DV01 (``desk_cost.DECISION_K``, never
  printed); a leg of |w| units pays |w| x the 3k order cost. Entry orders are booked on the entry
  session, exit orders on the exit session. STIR legs ``tick-v1``: a USD 3k DV01 pack is 120
  contracts (USD 25 per bp each), 30 per quarterly leg; each order pays half of each leg's
  definition tick (rate bp, weight 1/4 per leg) plus USD 1.25 per contract (0.05 bp per order),
  the batch-13 convention.
- R7 Windows. Each trade belongs to the window of its decision (signal) date (ledger v1.1
  study-window view): development 2010-06-07..2018-12-31, validation 2019-01-01..2022-12-31. A
  window's daily series is the mark-to-market net of its own trades on the window's sessions plus
  any later sessions on which one of its trades is still open (a development trade can run into
  January 2019). Both windows are computed in one run per card.
- R8 Statistics. Daily NW t: Bartlett lag 10 on the window's daily net, flat sessions as zero.
  Sharpe = mean / sd x sqrt(252) of the same series. Per-trade numbers count a trade in its
  decision year. Sub-periods (development only) are sums of daily net by session year. Top-5 share
  = net of the five best trades / total net (undefined if total <= 0). Validation MDE = 2.0 x
  sd(development net per trade) / sqrt(4 x development trades per year).
- R9 L0 gates (PROCESS section 1, development only): net NW t >= 2.0; sign positive in at least 2
  of the 3 sub-periods 2010-12, 2013-15, 2016-18 (the 2016-18 sign is shown beside it); mean gross
  per trade >= 3 x the mean round trip per trade (two orders per leg at full size); validation
  MDE <= development net per trade.
- R10 Book admission (BOOK sections 2 and 7b as listed in batch 16): daily mean net > 0 in
  development and in validation; development NW t >= 1.0; mean daily net without the five best
  days > 0 in each window; no session year above 40% of development net or 60% of validation net
  (NaN when the window total is <= 0, which fails); correlation of daily net with EOM-1 H1 below
  0.3 on the pooled development + validation sessions common to both (each window shown).
  Mechanism review and a second implementation are outside this screen (marked pending).
- R11 EOM-1 H1 is the ledger sleeve ``EOM-1`` of ``data/book/v1/admission_streams.parquet``,
  windows development and validation (validation rows end 2022-06-30, where EOM-1's spent holdout
  starts).
- R12 Secondaries: two-sided normal p of the development daily net t, Holm inside the card; H1
  alone decides. Each variant is logged for both samples.

N1 FLYPCA-1
- F1 Inputs: daily 15:00 yield changes (bp) of ZF, ZN and UB (H1; ZT, ZF, ZN in the secondary),
  change at session t = mark t-1 -> t with the DV01 known at t-1, NaN across a roll.
- F2 PCA at session t: covariance (ddof 1) of the rows among sessions t-251..t with all three
  changes defined (at least 200 rows); the third component is the eigenvector of the smallest
  eigenvalue, scaled so the belly (ZN in H1, ZF in the secondary) weight is +1. If the belly's raw
  loading is below 0.1 in absolute value the session has no signal.
- F3 Score: with the weights w of session t, the fly's daily change is w . dy (NaN changes count
  zero); its cumulative level over sessions t-125..t; z = (level_t - mean) / sd (ddof 1) of those
  126 levels.
- F4 Trades: one position at a time. Flat at decision t (and t at or after the previous exit):
  z >= +1.75 -> buy the belly (position side x w per leg, side +1: long belly, wings short by the
  weights); z <= -1.75 -> sell the belly (side -1). Entry at t+1, weights frozen. At each mark u
  from the entry on, z is recomputed with the frozen weights (F3 on the trailing 126 sessions);
  |z| <= 0.25 or |z| >= 3.5 -> exit at u+1; the time stop exits at entry + 20 sessions; a roll
  exits at the last same-contract mark (R3), checked first. P&L = -side x w . dy per session.
  "Long" in the long/short split = buy the belly.

N2 FOMCCRV-1
- C1 Events: scheduled statements (``configs/calendars/fomc_dates.csv`` kind ``statement``;
  unscheduled statements and minutes excluded) whose date is a calendar session. Signal = ZT yield
  change from the previous session's mark to the statement day's mark (same contract; else the
  event is skipped and counted).
- C2 >= +3 bp: 5s30s flattener = long ZB, short ZF, one unit each (side +1); <= -3 bp: steepener
  (side -1). Entry at the first mark after the statement day's mark (R2), held 19 sessions.
  Secondary: threshold 6 bp. P&L flattener = dy(ZF) - dy(ZB).

N3 EQDD-1
- Q1 ES: 15:00 marks of the volume-front ES contract (``norm/v1/ohlcv-1m``, front from
  ``ref/v1/rolls_volume.parquet``), chained in log price across rolls as in batch 15 E2; sampled
  as of each calendar session's mark. Return over 21 calendar sessions = exp(index_t -
  index_{t-21}) - 1.
- Q2 Decision: the last calendar session of each ISO week. Return <= -5% -> 2s10s steepener (long
  ZT, short ZN, one unit each) entered at the next session's mark, held 20 sessions. A signal whose
  entry is at or before the open trade's exit session is ignored (no stacking, no extension).
  P&L = dy(ZN) - dy(ZT).
- Q3 Secondary (a): the same with the gate EFFR >= 1.00%, EFFR (FRED, ``data/macro/effr.csv``) of
  the latest date strictly before the decision date (published the next business day 09:00).
- Q4 Secondary (b): long the red pack instead: the four quarterly contracts at forward positions
  5-8 at entry (GE through the strip's switch session 2022-06-06, SR3 forward positions 5-8 after),
  fixed for the trade, weight 1/4 each, P&L = -mean of their rate changes (bp), cost tick-v1 (R6).

N4 LIBOIS-1
- L1 Spread at GE trade date d: front GE quarterly (``position`` 1, settlement known) implied rate
  (100 - settle) minus the mean implied rate of three ZQ monthly contracts. Month mapping: the
  three calendar months with the most days inside the GE reference period [reference_start,
  reference_end) (ties to the later month); for the standard IMM period this is contract month +1,
  +2, +3 (tested). A missing ZQ settlement makes the day undefined.
- L2 Public at the latest ``available_at`` of the rows used; z = (s - mean) / sd (ddof 1) of the
  last 252 defined spreads, current included.
- L3 z >= +2 -> ZN long 10 sessions (no stacking, as Q2); secondary z >= +1.5. Last decision date
  2022-06-06 (GE through the switch). Validation is then 2019-01-02..2022-06-06 plus the open
  trades' sessions (3.4 years, so validation is judged normally).

N5 AUCRES-1
- A1 Auctions: the Fiscal Data auction records (``data/raw/fedinvest/securities/<snapshot>/
  fiscaldata_auctions_*.json.gz``), auction date < 2023-01-01, read through
  ``ustalpha.data.fiscal_auctions.tidy_auctions``; nominal Note/Bond (not FRN, not TIPS) with
  ``original_security_term`` 2-Year, 5-Year, 10-Year or 30-Year (new issues and reopenings). Dealer
  share = primary dealer accepted / (total accepted - SOMA accepted) (``dealer_share``).
- A2 z = (share - mean) / sd (ddof 1) of the same tenor's previous 12 auctions (current excluded;
  auctions from 2009 fill the window). Results public at ``results_at_utc`` (competitive close + 2
  minutes; 13:00 New York if missing).
- A3 z >= +1 -> short the tenor's future (2y ZT, 5y ZF, 10y ZN, 30y ZB), z <= -1 -> long, entered at
  the first mark after the results (the auction day's mark) for 5 sessions (secondary 10).
  Trades of different auctions may overlap; each is booked on its own.

Post-run notes (added after the first run; no ruling changed)
- L1: the "+1, +2, +3" parenthetical holds on 82% of GE trade days; on 18% (573 of 3,161) the
  contract month itself has more reference days than month +3 (third Wednesday on the 15th or
  16th and an early end), so the rule as written picks M, M+1, M+2 there.
- A3 / C1: two auctions (2018-12-24, 2019-12-24) fall on Christmas Eve early closes with no
  14:xx bar; those sessions are not on the calendar, so their trades enter at the next mark.
"""

import gzip
import hashlib
import json
import math
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, time
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.book import ledger
from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data import store
from ustalpha.data._duckdb import connect_utc, sql_string_literal
from ustalpha.data.fiscal_auctions import tidy_auctions
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Legs = tuple[tuple[str, float], ...]

OUT: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-c-r0-20261207"
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
VAL_START: Final = date(2019, 1, 1)
VAL_END: Final = date(2022, 12, 31)
CUTOFF: Final = pd.Timestamp("2023-01-01", tz="UTC")
CUTOFF_DATE: Final = date(2023, 1, 1)
MARK_CLOCK: Final = time(15, 0)
NW_LAG: Final = 10
VAL_YEARS: Final = 4.0
GROSS_MULTIPLE: Final = 3.0
T_PASS: Final = 2.0
ADMIT_T: Final = 1.0
DEV_YEAR_SHARE: Final = 0.40
VAL_YEAR_SHARE: Final = 0.60
MAX_CORR: Final = 0.30
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB", "UB")
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (DEV_START, DEV_END),
    "validation": (VAL_START, VAL_END),
}
# N1
PCA_N: Final = 252
PCA_MIN_ROWS: Final = 200
Z_N: Final = 126
Z_IN: Final = 1.75
Z_OUT: Final = 0.25
Z_STOP: Final = 3.5
FLY_HOLD: Final = 20
MIN_BELLY_LOADING: Final = 0.1
# N2
FOMC_HOLD: Final = 19
FOMC_BP: Final = 3.0
FOMC_BP_SEC: Final = 6.0
# N3
ES_LOOKBACK: Final = 21
ES_DRAWDOWN: Final = -0.05
EQ_HOLD: Final = 20
EFFR_GATE_PCT: Final = 1.0
STIR_SWITCH: Final = date(
    2022, 6, 6
)  # GE through this session (research/data_reports/stir_strip.md)
STIR_USD_PER_BP: Final = 25.0
STIR_FEE_PER_CONTRACT_ORDER: Final = 1.25
UNIT_USD_PER_BP: Final = 3000.0
RED_POSITIONS: Final = (5, 6, 7, 8)
# N4
LIB_Z_N: Final = 252
LIB_Z: Final = 2.0
LIB_Z_SEC: Final = 1.5
LIB_HOLD: Final = 10
# N5
AUC_PREV: Final = 12
AUC_Z: Final = 1.0
AUC_HOLD: Final = 5
AUC_HOLD_SEC: Final = 10
AUC_TERMS: Final[dict[str, str]] = {
    "2-Year": "ZT",
    "5-Year": "ZF",
    "10-Year": "ZN",
    "30-Year": "ZB",
}
AUCTION_SNAPSHOT_GLOB: Final = "fiscaldata_auctions_*.json.gz"
# colours
BLUE: Final = "#257de0"
ORANGE: Final = "#f47230"
AQUA: Final = "#00b894"
PURPLE: Final = "#8e44ad"
RED: Final = "#d63031"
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


def yield_change_bp(p0: npt.ArrayLike, p1: npt.ArrayLike, dv01_bp: npt.ArrayLike) -> FloatArray:
    """Yield change (bp, positive = yields up) of a futures move ``p0 -> p1`` (points)."""
    return np.asarray(
        -100.0 * (np.asarray(p1, float) - np.asarray(p0, float)) / np.asarray(dv01_bp, float),
        dtype=float,
    )


def daily_changes(close: FloatArray, inst: IntArray, dv01_bp: FloatArray) -> FloatArray:
    """Yield change at t = mark t-1 -> t (DV01 at t-1); NaN at t = 0 and across a roll (F1)."""
    out = np.full(len(close), np.nan)
    dy = yield_change_bp(close[:-1], close[1:], dv01_bp[:-1])
    same = inst[1:] == inst[:-1]
    out[1:] = np.where(same, dy, np.nan)
    return out


def last_same_contract(inst: IntArray, start: int, end: int) -> int:
    """Last index in [start, end] before the contract held from ``start`` stops being the front."""
    seg = inst[start : end + 1]
    bad = np.flatnonzero(seg != inst[start])
    return start + int(bad[0]) - 1 if len(bad) else end


def pca_fly_weights(dy: FloatArray, belly: int, min_rows: int = PCA_MIN_ROWS) -> FloatArray:
    """Third principal component of the change rows, scaled so the belly weight is +1 (F2).

    ``dy`` is (rows, 3) in yield bp; rows with any NaN are dropped. Returns NaNs if fewer than
    ``min_rows`` complete rows remain or the belly's unit-vector loading is below 0.1 in size.
    """
    x = dy[np.isfinite(dy).all(axis=1)]
    if len(x) < min_rows:
        return np.full(dy.shape[1], np.nan)
    cov = np.cov(x, rowvar=False, ddof=1)
    _, vecs = np.linalg.eigh(cov)
    v = vecs[:, 0]  # eigh sorts eigenvalues ascending: column 0 is the third component
    if abs(v[belly]) < MIN_BELLY_LOADING:
        return np.full(dy.shape[1], np.nan)
    return np.asarray(v / v[belly], dtype=float)


def fly_z(dy: FloatArray, w: FloatArray) -> float:
    """Z-score of the last cumulative fly level within the window (F3); NaN changes count zero."""
    lvl = np.cumsum(np.nan_to_num(dy, nan=0.0) @ w)
    sd = float(lvl.std(ddof=1))
    return float((lvl[-1] - lvl.mean()) / sd) if sd > 0 else math.nan


@dataclass(frozen=True, slots=True, kw_only=True)
class FlyTrade:
    """One N1 trade: decision, entry and exit indices, side, frozen weights, exit reason."""

    decision: int
    entry: int
    exit: int
    side: int
    weights: tuple[float, float, float]
    reason: str


def flypca_trades(
    dy: FloatArray,
    inst: IntArray,
    *,
    belly: int,
    first_decision: int = 0,
    last_decision: int | None = None,
    pca_n: int = PCA_N,
    z_n: int = Z_N,
    min_rows: int = PCA_MIN_ROWS,
) -> tuple[list[FlyTrade], dict[str, int]]:
    """N1 state machine (F2-F4) on (n, 3) changes ``dy`` and contract ids ``inst``.

    The decision at session t uses ``dy[: t + 1]`` only; entry is t + 1; a z exit decided at mark
    u executes at u + 1; a roll exits at the last mark before any leg's contract changes.
    """
    n = len(dy)
    last = n - 1 if last_decision is None else min(last_decision, n - 1)
    trades: list[FlyTrade] = []
    counts = {"signals_ignored_open": 0, "zero_length_roll": 0, "beyond_data": 0}
    free_from = max(first_decision, pca_n - 1)
    t = free_from
    while t <= last:
        w = pca_fly_weights(dy[t - pca_n + 1 : t + 1], belly, min_rows)
        z = fly_z(dy[t - z_n + 1 : t + 1], w) if np.isfinite(w).all() else math.nan
        if not (math.isfinite(z) and abs(z) >= Z_IN):
            t += 1
            continue
        side = 1 if z > 0 else -1
        s = t + 1
        if s > n - 1:
            counts["beyond_data"] += 1
            break
        x: int | None = None
        reason = ""
        for u in range(s, s + FLY_HOLD + 1):
            if u == s + FLY_HOLD:
                x, reason = u, "time"
                break
            if u + 1 > n - 1:
                break
            if (inst[u + 1] != inst[s]).any():
                x, reason = u, "roll"
                break
            ze = fly_z(dy[u - z_n + 1 : u + 1], w)
            if math.isfinite(ze) and (abs(ze) <= Z_OUT or abs(ze) >= Z_STOP):
                x, reason = u + 1, ("stop" if abs(ze) >= Z_STOP else "target")
                break
        if x is None or x > n - 1:
            counts["beyond_data"] += 1
            break
        if x == s:
            counts["zero_length_roll"] += 1
            t = s
            continue
        trades.append(
            FlyTrade(
                decision=t,
                entry=s,
                exit=x,
                side=side,
                weights=(float(w[0]), float(w[1]), float(w[2])),
                reason=reason,
            )
        )
        t = x
    return trades, counts


def last_session_of_week(days: pd.DatetimeIndex) -> BoolArray:
    """True on the last calendar session of each ISO week."""
    iso = days.isocalendar()
    key = (iso["year"].astype(np.int64) * 100 + iso["week"].astype(np.int64)).to_numpy()
    out = np.ones(len(days), dtype=bool)
    out[:-1] = key[1:] != key[:-1]
    return out


def no_stack(entries: Sequence[int], exits: Sequence[int]) -> list[int]:
    """Positions of the kept signals: a signal entering at or before the open exit is ignored."""
    kept: list[int] = []
    open_exit = -1
    for k, (s, x) in enumerate(zip(entries, exits, strict=True)):
        if s <= open_exit:
            continue
        kept.append(k)
        open_exit = x
    return kept


def reference_months(ref_start: date, ref_end: date) -> list[date]:
    """First days of the three calendar months with most days in [ref_start, ref_end) (L1)."""
    days = pd.date_range(ref_start, ref_end - pd.Timedelta(days=1), freq="D")
    counts = pd.Series(1, index=days).groupby(days.to_period("M")).sum()
    order = sorted(counts.items(), key=lambda kv: (kv[1], kv[0]), reverse=True)[:3]
    return sorted(p.to_timestamp().date() for p, _ in order)


def z_including(x: npt.ArrayLike, window: int) -> FloatArray:
    """(x - mean) / sd (ddof 1) of the last ``window`` values, current included; NaN until full."""
    v = pd.Series(np.asarray(x, dtype=float))
    m = v.rolling(window, min_periods=window).mean()
    sd = v.rolling(window, min_periods=window).std(ddof=1)
    return np.asarray(((v - m) / sd).where(sd > 0), dtype=float)


def z_previous(x: npt.ArrayLike, window: int) -> FloatArray:
    """(x - mean) / sd (ddof 1) of the previous ``window`` values, current excluded."""
    v = pd.Series(np.asarray(x, dtype=float))
    prev = v.shift(1)
    m = prev.rolling(window, min_periods=window).mean()
    sd = prev.rolling(window, min_periods=window).std(ddof=1)
    return np.asarray(((v - m) / sd).where(sd > 0), dtype=float)


def stir_order_bp(ticks_px: Sequence[float]) -> float:
    """tick-v1 cost of one order of a USD 3k DV01 equal-weight STIR structure (R6), rate bp."""
    legs = len(ticks_px)
    contracts = UNIT_USD_PER_BP / STIR_USD_PER_BP
    tick_term = sum(0.5 * t * 100.0 / legs for t in ticks_px)
    return tick_term + contracts * STIR_FEE_PER_CONTRACT_ORDER / UNIT_USD_PER_BP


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


def year_share(net: pd.Series) -> tuple[float, int | None]:
    """Largest share of a positive total net from one session year (NaN if total <= 0)."""
    by = net.groupby(net.index.year).sum()
    total = float(by.sum())
    if total <= 0 or by.empty:
        return math.nan, None
    k = int(np.argmax(by.to_numpy(float)))
    return float(by.iloc[k]) / total, int(by.index[k])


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

    def index_of(self, d: date) -> int:
        """Position of a session date (-1 if not a session)."""
        k = int(self.days.searchsorted(pd.Timestamp(d)))
        return k if k < len(self.days) and self.days[k].date() == d else -1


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
    return df.loc[df["session"] <= pd.Timestamp(VAL_END)]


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


def rolls_front(root: str) -> pd.DataFrame:
    """Volume front and second contract per session (2022 and earlier)."""
    path = DATA_DIR / "ref" / "v1" / "rolls_volume.parquet"
    r = pd.read_parquet(
        path,
        filters=[("root", "==", root), ("session_date", "<", pd.Timestamp(CUTOFF_DATE))],
    )
    r = r.assign(session=pd.to_datetime(r["session_date"]).dt.normalize())
    if r["session"].max() >= pd.Timestamp(CUTOFF_DATE):
        msg = "a roll row dated 2023 was read"
        raise AssertionError(msg)
    return pd.DataFrame(
        {
            "front": r["front_id"].astype(np.int64).to_numpy(),
            "second": r["second_id"].fillna(-1).astype(np.int64).to_numpy(),
        },
        index=pd.DatetimeIndex(r["session"]),
    ).sort_index()


def norm_marks(root: str, fronts: pd.DataFrame) -> pd.DataFrame:
    """15:00 marks of every front or second contract of a non-Treasury root, 2010-2022."""
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    globs = [base / f"year={y}" / "*.parquet" for y in range(2010, 2023)]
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
    """Roll-free log price index on the root's own sessions (batch 15 E2)."""
    px = marks.pivot_table(index="session", columns="instrument_id", values="close").sort_index()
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


def gsw_known() -> tuple[pd.DataFrame, date]:
    """GSW curve rows dated 2022 or earlier, relabelled by their availability date (R5)."""
    c = load_gsw_curve()
    c = c.loc[c["date"] < CUTOFF]
    last = c["date"].max().date()
    out = c.drop(columns=["date"]).rename(columns={"available_at": "date"})
    return out.sort_values("date", ignore_index=True), last


def dv01_bp(root: str, days: pd.DatetimeIndex, curve: pd.DataFrame) -> FloatArray:
    """Library DV01 (price bp per yield bp) from curves available before each date."""
    labels = pd.DatetimeIndex(days).normalize().tz_localize("UTC")
    return np.asarray(futures_dv01_bp_series(root, labels, curve=curve).to_numpy(), dtype=float)


def eom1_daily() -> pd.Series:
    """EOM-1 H1 daily net, development and validation rows of the ledger (R11)."""
    d = pd.read_parquet(
        DATA_DIR / "book" / "v1" / "admission_streams.parquet",
        filters=[
            ("sleeve", "==", "EOM-1"),
            ("window", "in", [ledger.DEVELOPMENT, ledger.VALIDATION]),
        ],
    )
    s = pd.Series(
        d["net_bp"].to_numpy(float), index=pd.DatetimeIndex(pd.to_datetime(d["session_date"]))
    ).sort_index()
    if s.index.max() >= pd.Timestamp(CUTOFF_DATE):
        msg = "an EOM-1 row dated 2023 was read"
        raise AssertionError(msg)
    return s


def fomc_statement_days() -> tuple[list[date], date]:
    """Scheduled FOMC statement dates before 2023 (C1)."""
    path = CONFIG_DIR / "calendars" / "fomc_dates.csv"
    f = pd.read_csv(path, dtype=str)
    f = f.loc[(f["kind"] == "statement") & (f["date"] < str(CUTOFF_DATE))]
    days = sorted({date.fromisoformat(x) for x in f["date"]})
    return days, days[-1]


def effr_series() -> tuple[pd.Series, date]:
    """EFFR (percent) by date, rows dated before 2023 only (lines after are never parsed)."""
    path = DATA_DIR / "macro" / "effr.csv"
    rows: list[tuple[date, float]] = []
    with path.open() as fh:
        for line in fh:
            if line.startswith(("#", "date")):
                continue
            d_s, v_s = line.strip().split(",")[:2]
            d = date.fromisoformat(d_s)
            if d >= CUTOFF_DATE:
                break
            if v_s not in {"", "."}:
                rows.append((d, float(v_s)))
    s = pd.Series(dict(rows), dtype=float).sort_index()
    s.index = pd.DatetimeIndex(s.index)
    return s, s.index.max().date()


def stir_rows(root: str) -> pd.DataFrame:
    """Quarterly (GE, SR3) or monthly (ZQ) strip rows traded before 2023."""
    g = read_stir_strip(root, end=str(CUTOFF_DATE))
    if len(g) and max(g["trade_date"]) >= CUTOFF_DATE:
        msg = f"a {root} row dated 2023 was read"
        raise AssertionError(msg)
    return g.loc[g["settle_px"].notna()]


def auction_records() -> tuple[pd.DataFrame, date]:
    """Nominal 2/5/10/30-year auctions before 2023 with dealer share and results time (A1)."""
    snaps = sorted((DATA_DIR / "raw" / "fedinvest" / "securities").iterdir())
    files = sorted(snaps[-1].glob(AUCTION_SNAPSHOT_GLOB))
    if not files:
        msg = "no Fiscal Data auction file"
        raise FileNotFoundError(msg)
    raw: list[dict[str, Any]] = []
    for fp in files:
        with gzip.open(fp, "rt") as fh:
            data = json.load(fh)["data"]
        raw += [
            r
            for r in data
            if r["auction_date"] < str(CUTOFF_DATE)
            and r["security_type"] in {"Note", "Bond"}
            and r.get("floating_rate") != "Yes"
            and r.get("inflation_index_security") != "Yes"
            and r.get("original_security_term") in AUC_TERMS
        ]
    term = {(r["cusip"], r["auction_date"]): r["original_security_term"] for r in raw}
    t = tidy_auctions(raw)
    t = t.assign(
        term=[
            term[(c, d.strftime("%Y-%m-%d"))]
            for c, d in zip(t["cusip"], t["auction_date"], strict=True)
        ]
    )
    fallback = (
        (pd.to_datetime(t["auction_date"]) + pd.Timedelta(hours=13))
        .dt.tz_localize(NY)
        .dt.tz_convert("UTC")
    )
    t = t.assign(results_at_utc=t["results_at_utc"].fillna(fallback))
    t = t.sort_values(["term", "auction_date"], ignore_index=True)
    last = t["auction_date"].max().date()
    if last >= CUTOFF_DATE:
        msg = "an auction dated 2023 was read"
        raise AssertionError(msg)
    return t, last


# ---------------------------------------------------------------------------------------------
# P&L engines
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Spec:
    """A trade to book: decision and entry index, scheduled exit index, side and leg positions."""

    decision: int
    entry: int
    exit: int
    side: int
    legs: Legs  # (root, position in units of USD 3k DV01; long positive)


@dataclass(slots=True, kw_only=True)
class Book:
    """Trades and daily series of one variant in one window."""

    trades: pd.DataFrame  # decision, entry, exit (calendar idx), side, gross, cost, net, rt
    gross: FloatArray
    net: FloatArray
    orders: float  # order DV01 traded, units of USD 3k DV01
    skipped: dict[str, int] = field(default_factory=dict)


TRADE_COLS: Final = ("decision", "entry", "exit", "side", "gross", "cost", "net", "rt")


def run_legs(
    specs: Iterable[Spec], legs: Mapping[str, Leg], order_bp: Mapping[str, float], n: int
) -> Book:
    """Book multi-leg futures trades on the calendar (R3-R6)."""
    gross = np.zeros(n)
    cost = np.zeros(n)
    rows: list[dict[str, Any]] = []
    skipped = {"zero_length_roll": 0, "beyond_data": 0}
    orders = 0.0
    for sp in specs:
        s, e = sp.entry, sp.exit
        if s > n - 1:
            skipped["beyond_data"] += 1
            continue
        x = min(last_same_contract(legs[r].inst, s, min(e, n - 1)) for r, _ in sp.legs)
        if e > n - 1 and x == n - 1:
            skipped["beyond_data"] += 1
            continue
        if x == s:
            skipped["zero_length_roll"] += 1
            continue
        pnl = np.zeros(x - s)
        per_order = 0.0
        for r, pos in sp.legs:
            lg = legs[r]
            dy = yield_change_bp(lg.close[s:x], lg.close[s + 1 : x + 1], lg.dv01_bp[s])
            pnl += -pos * dy
            per_order += abs(pos) * order_bp[r]
            orders += 2.0 * abs(pos)
        gross[s + 1 : x + 1] += pnl
        cost[s] += per_order
        cost[x] += per_order
        rows.append(
            {
                "decision": sp.decision,
                "entry": s,
                "exit": x,
                "side": sp.side,
                "gross": float(pnl.sum()),
                "cost": 2.0 * per_order,
                "rt": 2.0 * per_order,
            }
        )
    tr = pd.DataFrame(rows, columns=[c for c in TRADE_COLS if c != "net"])
    tr = tr.assign(net=tr["gross"] - tr["cost"])
    return Book(trades=tr, gross=gross, net=gross - cost, orders=orders, skipped=skipped)


@dataclass(frozen=True, slots=True, kw_only=True)
class Strip:
    """Settlements of quarterly STIR contracts on the calendar (rate bp, carried forward)."""

    rate_bp: pd.DataFrame  # calendar days x contract_key
    tick_px: pd.DataFrame  # definition tick (index points), carried forward
    red: dict[int, tuple[str, ...]]  # calendar idx -> the four red-pack contract keys


def run_stir(
    specs: Iterable[Spec], strip: Strip, n: int
) -> Book:  # long-pack trades (side +1) on settlements
    """Book long red-pack trades (Q4): P&L = -mean rate change of the frozen four contracts."""
    gross = np.zeros(n)
    cost = np.zeros(n)
    rows: list[dict[str, Any]] = []
    skipped = {"zero_length_roll": 0, "beyond_data": 0, "pack_missing": 0}
    orders = 0.0
    rate = strip.rate_bp.to_numpy(float)
    ticks = strip.tick_px.to_numpy(float)
    col = {k: j for j, k in enumerate(strip.rate_bp.columns)}
    for sp in specs:
        s, x = sp.entry, sp.exit
        if x > n - 1:
            skipped["beyond_data"] += 1
            continue
        keys = strip.red.get(s)
        if keys is None or len(keys) != len(RED_POSITIONS):
            skipped["pack_missing"] += 1
            continue
        j = [col[k] for k in keys]
        path = rate[s : x + 1][:, j]
        if not np.isfinite(path).all():
            skipped["pack_missing"] += 1
            continue
        pnl = -np.diff(path, axis=0).mean(axis=1) * sp.side
        c_in = stir_order_bp(ticks[s, j].tolist())
        c_out = stir_order_bp(ticks[x, j].tolist())
        gross[s + 1 : x + 1] += pnl
        cost[s] += c_in
        cost[x] += c_out
        orders += 2.0
        rows.append(
            {
                "decision": sp.decision,
                "entry": s,
                "exit": x,
                "side": sp.side,
                "gross": float(pnl.sum()),
                "cost": c_in + c_out,
                "rt": c_in + c_out,
            }
        )
    tr = pd.DataFrame(rows, columns=[c for c in TRADE_COLS if c != "net"])
    tr = tr.assign(net=tr["gross"] - tr["cost"])
    return Book(trades=tr, gross=gross, net=gross - cost, orders=orders, skipped=skipped)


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


def _open_mask(tr: pd.DataFrame, n: int) -> BoolArray:
    m = np.zeros(n, dtype=bool)
    for s, x in zip(tr["entry"].to_numpy(int), tr["exit"].to_numpy(int), strict=True):
        m[s + 1 : x + 1] = True
    return m


def window_mask(cal: Calendar, tr: pd.DataFrame, start: date, end: date) -> BoolArray:
    """Sessions of a window plus later sessions while one of its trades is open (R7)."""
    d = cal.days
    m = np.asarray((d >= pd.Timestamp(start)) & (d <= pd.Timestamp(end)), dtype=bool)
    if len(tr):
        last_exit = int(tr["exit"].max())
        m |= np.asarray((d > pd.Timestamp(end)), dtype=bool) & (np.arange(len(d)) <= last_exit)
    return m


def window_stats(
    book: Book, cal: Calendar, mask: BoolArray, eom: pd.Series, *, dev: bool
) -> dict[str, Any]:
    """Every reported number of one variant in one window."""
    tr = book.trades
    n = len(tr)
    net = pd.Series(book.net[mask], index=cal.days[mask])
    gross = pd.Series(book.gross[mask], index=cal.days[mask])
    out: dict[str, Any] = {
        "trades": n,
        "sessions": int(mask.sum()),
        "first_session": str(cal.days[mask][0].date()),
        "last_session": str(cal.days[mask][-1].date()),
        "skipped": book.skipped,
    }
    if n == 0:
        out["empty"] = True
        return out
    out |= _block(tr)
    out["gross_bp_per_trade"] = out.pop("gross_bp")
    out["net_bp_per_trade"] = out.pop("net_bp")
    out["round_trip_bp_mean"] = float(tr["rt"].mean())
    out["gross_over_round_trip"] = out["gross_bp_per_trade"] / out["round_trip_bp_mean"]
    out["net_t"] = nw_t(net.to_numpy())
    out["gross_t"] = nw_t(gross.to_numpy())
    out["net_t_ledger_lag"] = ledger.nw_t(net.to_numpy())
    out["daily_mean_net_bp"] = float(net.mean())
    out["daily_sd_net_bp"] = float(net.std(ddof=1))
    sd = float(net.std(ddof=1))
    out["sharpe"] = float(net.mean() / sd * math.sqrt(252.0)) if sd > 0 else math.nan
    srt_days = np.sort(net.to_numpy())
    out["mean_ex_best5_days_bp"] = float(srt_days[:-5].mean())
    share, top = year_share(net)
    out["max_year_share"] = share
    out["max_year"] = top
    years_span = (cal.days[mask][-1] - cal.days[int(tr["entry"].min())]).days / 365.25
    per_year = n / years_span if years_span > 0 else math.nan
    out["trades_per_year"] = per_year
    out["turnover"] = {
        "orders_usd3k_dv01_per_year": book.orders / years_span if years_span > 0 else math.nan,
        "trades_per_year": per_year,
        "mean_sessions_held": float((tr["exit"] - tr["entry"]).mean()),
        "share_of_sessions_with_position": float(_open_mask(tr, len(cal.days))[mask].mean()),
    }
    dyears = cal.years[tr["decision"].to_numpy(int)]
    yrs = sorted(set(net.index.year))
    out["years"] = {
        int(y): _block(tr.loc[dyears == y])
        | {"daily_net_sum_bp": float(net[net.index.year == y].sum())}
        for y in yrs
    }
    out["sides"] = {
        "long_or_flattener": _block(tr.loc[tr["side"] > 0]),
        "short_or_steepener": _block(tr.loc[tr["side"] < 0]),
    }
    nt = tr["net"].to_numpy(float)
    total = float(nt.sum())
    srt = np.sort(nt)[::-1]
    out["top5_trades_net_bp"] = float(srt[:5].sum())
    out["top5_share_of_net"] = float(srt[:5].sum()) / total if total > 0 else math.nan
    k1 = max(1, math.ceil(0.01 * n))
    out["net_bp_per_trade_without_best_1pct"] = _mean(srt[k1:])
    out["exit_reasons"] = tr["reason"].value_counts().to_dict() if "reason" in tr.columns else None
    common = net.index.intersection(eom.index)
    a, e = net.loc[common], eom.loc[common]
    out["corr_eom1"] = {
        "common_sessions": len(common),
        "corr_daily_net": float(np.corrcoef(a, e)[0, 1]) if a.std() > 0 else math.nan,
    }
    if dev:
        out |= dev_extras(tr, net, gross, dyears, per_year)
    return out


def dev_extras(
    tr: pd.DataFrame, net: pd.Series, gross: pd.Series, dyears: IntArray, per_year: float
) -> dict[str, Any]:
    """Sub-periods (by session year) and the validation MDE of the development window (R8)."""
    subs: dict[str, Any] = {}
    for name, (y0, y1) in SUBPERIODS.items():
        m = (dyears >= y0) & (dyears <= y1)
        dm = (net.index.year >= y0) & (net.index.year <= y1)
        subs[name] = _block(tr.loc[m]) | {
            "daily_net_sum_bp": float(net[dm].sum()),
            "daily_gross_sum_bp": float(gross[dm].sum()),
            "daily_net_t": nw_t(net[dm].to_numpy()),
        }
    sd_t = float(tr["net"].std(ddof=1)) if len(tr) > 1 else math.nan
    return {
        "subperiods": subs,
        "net_sd_per_trade_bp": sd_t,
        "validation_mde_bp": 2.0 * sd_t / math.sqrt(per_year * VAL_YEARS),
    }


def l0_gates(dev: Mapping[str, Any]) -> dict[str, Any]:
    """The four L0 gates (R9)."""
    if dev.get("empty"):
        return {"all_pass": False, "note": "no development trades"}
    signs = {k: v["daily_net_sum_bp"] > 0 for k, v in dev["subperiods"].items()}
    out: dict[str, Any] = {
        "net_t_ge_2": bool(dev["net_t"] >= T_PASS),
        "sign_2_of_3_subperiods": bool(sum(signs.values()) >= 2),
        "gross_ge_3x_round_trip": bool(dev["gross_over_round_trip"] >= GROSS_MULTIPLE),
        "validation_mde_le_dev_mean": bool(dev["validation_mde_bp"] <= dev["net_bp_per_trade"]),
    }
    out["all_pass"] = all(out.values())
    out["subperiod_positive"] = signs
    out["sign_2016_18_positive"] = signs["2016-18"]
    return out


def pooled_corr(dev_net: pd.Series, val_net: pd.Series, eom: pd.Series) -> dict[str, Any]:
    """Correlation with EOM-1 on pooled development + validation sessions (R10)."""
    both = pd.concat([dev_net, val_net]).groupby(level=0).sum()
    common = both.index.intersection(eom.index)
    a, e = both.loc[common], eom.loc[common]
    return {
        "common_sessions": len(common),
        "corr": float(np.corrcoef(a, e)[0, 1]) if a.std() > 0 else math.nan,
    }


def admission(dev: Mapping[str, Any], val: Mapping[str, Any], corr: float) -> dict[str, Any]:
    """Book admission checks (R10)."""
    if dev.get("empty") or val.get("empty"):
        return {"all_pass": False, "note": "a window has no trades"}

    def le(x: float | None, lim: float) -> bool:
        return x is not None and math.isfinite(x) and x <= lim

    out: dict[str, Any] = {
        "dev_mean_gt_0": bool(dev["daily_mean_net_bp"] > 0),
        "val_mean_gt_0": bool(val["daily_mean_net_bp"] > 0),
        "dev_nw_t_ge_1": bool(dev["net_t"] >= ADMIT_T),
        "dev_mean_ex_best5_gt_0": bool(dev["mean_ex_best5_days_bp"] > 0),
        "val_mean_ex_best5_gt_0": bool(val["mean_ex_best5_days_bp"] > 0),
        "dev_year_share_le_40pct": le(dev["max_year_share"], DEV_YEAR_SHARE),
        "val_year_share_le_60pct": le(val["max_year_share"], VAL_YEAR_SHARE),
        "corr_eom1_lt_0_3": bool(math.isfinite(corr) and corr < MAX_CORR),
    }
    out["all_pass"] = all(out.values())
    out["pending_outside_screen"] = ["mechanism review", "independent second implementation"]
    return out


def level_beta(book: Book, legs: Mapping[str, Leg], mask: BoolArray) -> dict[str, float]:
    """OLS beta of daily gross on ZN's daily yield change on open sessions (PROCESS 2c item 3)."""
    zn = legs["ZN"]
    dy = daily_changes(zn.close, zn.inst, zn.dv01_bp)
    m = _open_mask(book.trades, len(dy)) & np.isfinite(dy) & mask
    if m.sum() < 30:
        return {"beta_bp_per_bp_zn": math.nan, "n": int(m.sum())}
    x, y = dy[m], book.gross[m]
    b = float(np.cov(x, y, ddof=1)[0, 1] / np.var(x, ddof=1))
    resid = y - b * x
    return {
        "beta_bp_per_bp_zn": b,
        "corr": float(np.corrcoef(x, y)[0, 1]),
        "n": int(m.sum()),
        "level_residual_mean_bp_per_open_day": float(resid.mean()),
        "gross_mean_bp_per_open_day": float(y.mean()),
    }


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
        self,
        key: tuple[str, str, str],
        metric: str,
        value: float,
        unit: str,
        *,
        n: int,
        note: str = "",
    ) -> None:
        """One number for (candidate, sample, cost id); a non-finite value is logged as failed."""
        cand, sample, cost_id = key
        fin = value is not None and math.isfinite(float(value))
        self.rows.append(
            {
                "candidate_id": cand,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(float(value), 6) if fin else 0.0,
                "unit": unit,
                "n_obs": int(n),
                "cost_id": cost_id,
                "code": self.code,
                "status": "ok" if fin else "failed",
                "note": note if fin else f"undefined value; {note}".rstrip("; "),
            }
        )

    def add_block(self, cand: str, sample: str, cost_id: str, st: Mapping[str, Any]) -> None:
        """The decision numbers of one variant in one sample."""
        tag = (cand, sample, cost_id)
        n = int(st["trades"])
        if n == 0:
            self.add(tag, "trades", 0.0, "count", n=0)
            return
        for key, metric, unit in (
            ("net_t", "nw_t", "t"),
            ("trades", "trades", "count"),
            ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
            ("net_bp_per_trade", "net_bp_per_trade", "bp"),
            ("gross_t", "gross_nw_t", "t"),
            ("gross_over_round_trip", "gross_over_round_trip", "ratio"),
            ("sharpe", "sharpe_annual_daily_net", "ratio"),
            ("daily_mean_net_bp", "daily_mean_net_bp", "bp"),
            ("mean_ex_best5_days_bp", "daily_mean_net_ex_best5_bp", "bp"),
            ("max_year_share", "max_year_share_of_net", "ratio"),
            ("top5_share_of_net", "top5_share_of_net", "ratio"),
        ):
            self.add(tag, metric, st[key], unit, n=n)
        self.add(
            tag,
            "corr_eom1_daily_net",
            st["corr_eom1"]["corr_daily_net"],
            "corr",
            n=int(st["corr_eom1"]["common_sessions"]),
        )
        if "subperiods" in st:
            for name, v in st["subperiods"].items():
                self.add(
                    tag,
                    f"sub_{name}_daily_net_sum",
                    v["daily_net_sum_bp"],
                    "bp",
                    n=int(v["n"]),
                )
            self.add(tag, "validation_mde_bp", st["validation_mde_bp"], "bp", n=n)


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
# Market
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Market:
    """Everything the cards share."""

    cal: Calendar
    legs: dict[str, Leg]
    order_bp: dict[str, float]
    eom: pd.Series
    last_read: dict[str, str]
    excluded_sessions: dict[str, int]


def load_market() -> Market:
    """Treasury marks, the calendar, DV01s, costs and the EOM-1 series."""
    marks = {r: rates_marks(r) for r in ROOTS}
    common = marks["ZN"].index
    for r in ROOTS[1:]:
        common = common.intersection(marks[r].index)
    days = pd.DatetimeIndex(common[common >= pd.Timestamp(DEV_START)]).sort_values()
    lo = pd.Timestamp(DEV_START)
    excluded = {r: int((m.index[m.index >= lo]).difference(days).size) for r, m in marks.items()}
    curve, gsw_last = gsw_known()
    legs = {
        r: Leg(
            root=r,
            close=marks[r]["close"].reindex(days).to_numpy(float),
            inst=marks[r]["instrument_id"].reindex(days).to_numpy(np.int64),
            dv01_bp=dv01_bp(r, days, curve),
        )
        for r in ROOTS
    }
    costs = desk_cost.load()
    order = {r: costs[r].order_cost_bp(desk_cost.DECISION_K) for r in ROOTS}
    cal = Calendar(days=days, mark_ns=ny_ns(days), years=np.asarray(days.year, dtype=np.int64))
    eom = eom1_daily()
    last = {
        **{f"rates_1m_{r}": str(m.index.max().date()) for r, m in marks.items()},
        "gsw_curve_date": str(gsw_last),
        "book_admission_streams_EOM-1": str(eom.index.max().date()),
    }
    return Market(
        cal=cal, legs=legs, order_bp=order, eom=eom, last_read=last, excluded_sessions=excluded
    )


def window_of(cal: Calendar, decision: int) -> str:
    """Window name of a decision session (R7)."""
    d = cal.days[decision].date()
    return "development" if d <= DEV_END else "validation"


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated rule: its specs, cost id and an optional validation end (N4)."""

    key: str
    specs: list[Spec]
    cost_id: str = "desk-v1"
    val_end: date = VAL_END
    stir: Strip | None = None
    extra: dict[str, Any] = field(default_factory=dict)
    reasons: dict[int, str] = field(default_factory=dict)  # entry idx -> exit reason (N1)


def evaluate_card(
    card: str, mk: Market, variants: Sequence[Variant], log: Trials
) -> tuple[dict[str, Any], dict[str, dict[str, FloatArray]]]:
    """Both windows of every variant, gates, admission, Holm and trials rows."""
    n = len(mk.cal.days)
    res: dict[str, Any] = {}
    daily: dict[str, dict[str, FloatArray]] = {}
    for v in variants:
        per: dict[str, Any] = {}
        nets: dict[str, pd.Series] = {}
        daily[v.key] = {}
        for wname, (w0, w1) in WINDOWS.items():
            end = v.val_end if wname == "validation" else w1
            specs = [
                s
                for s in v.specs
                if window_of(mk.cal, s.decision) == wname and mk.cal.days[s.decision].date() <= end
            ]
            book = (
                run_stir(specs, v.stir, n)
                if v.stir is not None
                else run_legs(specs, mk.legs, mk.order_bp, n)
            )
            if v.reasons and len(book.trades):
                book.trades = book.trades.assign(
                    reason=[v.reasons.get(int(e), "") for e in book.trades["entry"]]
                )
            mask = window_mask(mk.cal, book.trades, w0, end)
            st = window_stats(book, mk.cal, mask, mk.eom, dev=wname == "development")
            if v.stir is None and len(book.trades):
                st["level_exposure"] = level_beta(book, mk.legs, mask)
            per[wname] = st
            nets[wname] = pd.Series(book.net[mask], index=mk.cal.days[mask])
            daily[v.key][wname] = np.where(mask, book.net, 0.0)
            log.add_block(f"{card}/{v.key}", wname, v.cost_id, st)
        pc = pooled_corr(nets["development"], nets["validation"], mk.eom)
        per["corr_eom1_pooled"] = pc
        per["l0_gates"] = l0_gates(per["development"])
        per["book_admission"] = admission(per["development"], per["validation"], pc["corr"])
        per["l0_verdict"] = "pass" if per["l0_gates"]["all_pass"] else "fail"
        per["book_candidate"] = bool(per["book_admission"]["all_pass"])
        per["cost_id"] = v.cost_id
        per |= v.extra
        res[v.key] = per
        ntr = int(per["development"]["trades"])
        log.add(
            (f"{card}/{v.key}", "development", v.cost_id),
            "l0_all_pass",
            float(per["l0_gates"]["all_pass"]),
            "pass",
            n=ntr,
            note=", ".join(k for k, x in per["l0_gates"].items() if x is False),
        )
        log.add(
            (f"{card}/{v.key}", "validation", v.cost_id),
            "book_admission_all_pass",
            float(per["book_admission"]["all_pass"]),
            "pass",
            n=int(per["validation"]["trades"]),
            note=", ".join(k for k, x in per["book_admission"].items() if x is False),
        )
        log.add(
            (f"{card}/{v.key}", "validation", v.cost_id),
            "corr_eom1_pooled_dev_val",
            pc["corr"],
            "corr",
            n=int(pc["common_sessions"]),
        )
    sec = [v.key for v in variants if not v.key.startswith("H1")]
    pv = {k: p_two_sided(res[k]["development"].get("net_t", math.nan)) for k in sec}
    hp = holm(pv)
    for k in sec:
        res[k]["p_dev_net"] = pv[k]
        res[k]["holm_p_dev_net"] = hp[k]
        cost_id = res[k]["cost_id"]
        ntr = int(res[k]["development"]["trades"])
        log.add((f"{card}/{k}", "development", cost_id), "holm_p_net", hp[k], "p", n=ntr)
    return res, daily


# ---------------------------------------------------------------------------------------------
# Cards
# ---------------------------------------------------------------------------------------------


def last_decision_index(cal: Calendar, last: date) -> int:
    """Index of the last session on or before ``last``."""
    return int(cal.days.searchsorted(pd.Timestamp(last), side="right")) - 1


def card_flypca(mk: Market, log: Trials) -> tuple[dict[str, Any], dict[str, Any]]:
    """N1 FLYPCA-1."""
    out: dict[str, Any] = {}
    variants: list[Variant] = []
    for key, roots, belly in (
        ("H1/l0b17", ("ZF", "ZN", "UB"), 1),
        ("Sa/2s5s10s", ("ZT", "ZF", "ZN"), 1),
    ):
        lg = [mk.legs[r] for r in roots]
        dy = np.column_stack([daily_changes(x.close, x.inst, x.dv01_bp) for x in lg])
        inst = np.column_stack([x.inst for x in lg])
        trades, counts = flypca_trades(dy, inst, belly=belly)
        specs = [
            Spec(
                decision=t.decision,
                entry=t.entry,
                exit=t.exit,
                side=t.side,
                legs=tuple((r, t.side * w) for r, w in zip(roots, t.weights, strict=True)),
            )
            for t in trades
        ]
        wts = np.array([t.weights for t in trades]) if trades else np.zeros((0, 3))
        extra = {
            "legs": list(roots),
            "signal_counts": counts,
            "first_decision": str(mk.cal.days[trades[0].decision].date()) if trades else None,
            "weights_at_entry": {
                r: {
                    "median": float(np.median(wts[:, i])),
                    "p10": float(np.quantile(wts[:, i], 0.1)),
                    "p90": float(np.quantile(wts[:, i], 0.9)),
                }
                for i, r in enumerate(roots)
            }
            if len(wts)
            else {},
        }
        variants.append(
            Variant(
                key=key,
                specs=specs,
                extra=extra,
                reasons={t.entry: t.reason for t in trades},
            )
        )
    res, daily = evaluate_card("FLYPCA-1", mk, variants, log)
    out["variants"] = res
    return out, daily


def card_fomccrv(mk: Market, log: Trials) -> tuple[dict[str, Any], dict[str, Any], date]:
    """N2 FOMCCRV-1."""
    days, last = fomc_statement_days()
    zt = mk.legs["ZT"]
    rows: list[tuple[int, float]] = []
    skipped = {"not_a_session": 0, "roll_between": 0, "before_calendar": 0}
    for d in days:
        if d < DEV_START:
            skipped["before_calendar"] += 1
            continue
        i = mk.cal.index_of(d)
        if i < 1:
            skipped["not_a_session"] += 1
            continue
        if zt.inst[i] != zt.inst[i - 1]:
            skipped["roll_between"] += 1
            continue
        dy = float(yield_change_bp(zt.close[i - 1], zt.close[i], zt.dv01_bp[i - 1]))
        rows.append((i, dy))
    idx = np.array([r[0] for r in rows], dtype=np.int64)
    chg = np.array([r[1] for r in rows])
    entries = entry_index(mk.cal.mark_ns, mk.cal.mark_ns[idx])
    variants: list[Variant] = []
    for key, thr in (("H1/l0b17", FOMC_BP), ("Sa/thr6", FOMC_BP_SEC)):
        fire = np.abs(chg) >= thr
        specs = [
            Spec(
                decision=int(i),
                entry=int(s),
                exit=int(s) + FOMC_HOLD,
                side=1 if c > 0 else -1,
                legs=(("ZB", 1.0), ("ZF", -1.0)) if c > 0 else (("ZB", -1.0), ("ZF", 1.0)),
            )
            for i, s, c in zip(idx[fire], entries[fire], chg[fire], strict=True)
        ]
        extra = {
            "events": len(idx),
            "fired": int(fire.sum()),
            "hawkish": int((fire & (chg > 0)).sum()),
            "dovish": int((fire & (chg < 0)).sum()),
            "events_skipped": skipped,
            "entry_lag_sessions": sorted({int(x) for x in (entries - idx)}),
        }
        variants.append(Variant(key=key, specs=specs, extra=extra))
    res, daily = evaluate_card("FOMCCRV-1", mk, variants, log)
    zt_abs = np.abs(chg)
    return (
        {
            "variants": res,
            "zt_change_on_statement_days_bp": {
                "n": len(chg),
                "mean": float(chg.mean()),
                "sd": float(chg.std(ddof=1)),
                "share_abs_ge_3": float((zt_abs >= FOMC_BP).mean()),
                "share_abs_ge_6": float((zt_abs >= FOMC_BP_SEC).mean()),
            },
        },
        daily,
        last,
    )


def build_red_strip(cal: Calendar) -> tuple[Strip, dict[str, str]]:
    """GE (through the switch) and SR3 (after) quarterly settlements on the calendar (Q4)."""
    ge = stir_rows("GE")
    sr = stir_rows("SR3")
    ge = ge.loc[ge["family"] == "quarterly"]
    sr = sr.loc[sr["family"] == "quarterly"]
    both = pd.concat([ge, sr], ignore_index=True)
    both = both.assign(day=pd.to_datetime(both["trade_date"]))
    rate = both.pivot_table(index="day", columns="contract_key", values="rate_pct") * 100.0
    tick = both.pivot_table(index="day", columns="contract_key", values="tick_px")
    rate = rate.reindex(cal.days.union(rate.index)).ffill().reindex(cal.days)
    tick = tick.reindex(cal.days.union(tick.index)).ffill().reindex(cal.days)
    red: dict[int, tuple[str, ...]] = {}
    pos = {d: i for i, d in enumerate(cal.days)}
    for (day, root), g in both.groupby(["day", "root"]):
        if day not in pos:
            continue
        use_root = "GE" if day.date() <= STIR_SWITCH else "SR3"
        if root != use_root:
            continue
        keys = g.loc[g["forward_position"].isin(RED_POSITIONS)].sort_values("forward_position")
        red[pos[day]] = tuple(keys["contract_key"].tolist())
    last = {
        "stir_strip_GE_trade_date": str(max(ge["trade_date"])),
        "stir_strip_SR3_trade_date": str(max(sr["trade_date"])),
    }
    return Strip(rate_bp=rate, tick_px=tick, red=red), last


def card_eqdd(mk: Market, log: Trials) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    """N3 EQDD-1."""
    cal = mk.cal
    fr = rolls_front("ES")
    idx = chained_log_index(norm_marks("ES", fr), fr)
    es_av = ny_ns(idx.index)
    j = asof_index(es_av, cal.mark_ns)
    lvl = np.where(j >= 0, idx.to_numpy()[np.maximum(j, 0)], np.nan)
    avail = np.where(j >= 0, es_av[np.maximum(j, 0)], 0)
    ret = np.full(len(lvl), np.nan)
    ret[ES_LOOKBACK:] = np.exp(lvl[ES_LOOKBACK:] - lvl[:-ES_LOOKBACK]) - 1.0
    fri = last_session_of_week(cal.days)
    dec = np.flatnonzero(fri & np.isfinite(ret) & (ret <= ES_DRAWDOWN))
    entries = entry_index(cal.mark_ns, avail[dec])
    effr, effr_last = effr_series()
    e_ix = asof_index(
        np.asarray(effr.index.as_unit("ns").asi8, dtype=np.int64),
        np.asarray(cal.days[dec].as_unit("ns").asi8, dtype=np.int64) - 1,
    )
    effr_at = np.where(e_ix >= 0, effr.to_numpy()[np.maximum(e_ix, 0)], np.nan)
    strip, last_stir = build_red_strip(cal)

    def specs_for(keep_mask: BoolArray, legs: Legs) -> list[Spec]:
        d_k, s_k = dec[keep_mask], entries[keep_mask]
        kept = no_stack(s_k.tolist(), (s_k + EQ_HOLD).tolist())
        return [
            Spec(
                decision=int(d_k[k]),
                entry=int(s_k[k]),
                exit=int(s_k[k]) + EQ_HOLD,
                side=-1 if legs else 1,
                legs=legs,
            )
            for k in kept
        ]

    steep: Legs = (("ZT", 1.0), ("ZN", -1.0))
    all_sig = np.ones(len(dec), dtype=bool)
    gate = np.isfinite(effr_at) & (effr_at >= EFFR_GATE_PCT)
    h1 = specs_for(all_sig, steep)
    sa = specs_for(gate, steep)
    sb = specs_for(all_sig, ())
    weeks = int(fri.sum())
    variants = [
        Variant(key="H1/l0b17", specs=h1, extra={"signal_weeks": len(dec), "kept": len(h1)}),
        Variant(
            key="Sa/effr1",
            specs=sa,
            extra={"signal_weeks_gated": int(gate.sum()), "kept": len(sa)},
        ),
        Variant(
            key="Sb/redpack",
            specs=sb,
            cost_id="tick-v1",
            stir=strip,
            extra={"kept": len(sb), "note": "long the red pack (GE 5-8, SR3 5-8 after 2022-06-06)"},
        ),
    ]
    res, daily = evaluate_card("EQDD-1", mk, variants, log)
    yrs = cal.years[dec]
    out = {
        "variants": res,
        "decision_weeks": weeks,
        "signal_weeks_by_year": {int(y): int((yrs == y).sum()) for y in np.unique(yrs)},
        "effr_ge_1pct_share_of_signals": float(gate.mean()) if len(gate) else math.nan,
        "red_pack_round_trip_bp_example": stir_order_bp([0.005] * 4) * 2,
    }
    last = {
        "norm_ohlcv_1m_ES": str(idx.index.max().date()),
        "fred_effr": str(effr_last),
        **last_stir,
    }
    return out, daily, last


def libois_spread(cal: Calendar) -> tuple[pd.DataFrame, dict[str, Any], dict[str, str]]:
    """Front-ED minus ZQ spread by GE trade date with its availability (L1-L2)."""
    ge = stir_rows("GE")
    ge = ge.loc[(ge["family"] == "quarterly") & (ge["position"] == 1)]
    zq = stir_rows("ZQ")
    zq = zq.loc[zq["family"] == "monthly"]
    zq_rate = {
        (d, m): (r, a)
        for d, m, r, a in zip(
            zq["trade_date"], zq["contract_month"], zq["rate_pct"], zq["available_at"], strict=True
        )
    }
    rows: list[dict[str, Any]] = []
    mapping_counts: dict[str, int] = {}
    for g in ge.itertuples():
        months = reference_months(g.reference_start, g.reference_end)
        lag = (months[0].year - g.contract_month.year) * 12 + months[0].month
        lag -= g.contract_month.month
        mapping_counts[f"first_month_plus_{lag}"] = mapping_counts.get(f"first_month_plus_{lag}", 0)
        mapping_counts[f"first_month_plus_{lag}"] += 1
        got = [zq_rate.get((g.trade_date, m)) for m in months]
        if any(x is None for x in got):
            continue
        zq_mean = float(np.mean([x[0] for x in got]))
        av = max([g.available_at, *[x[1] for x in got]])
        rows.append(
            {
                "trade_date": g.trade_date,
                "spread_bp": (g.rate_pct - zq_mean) * 100.0,
                "available_at": av,
            }
        )
    sp = pd.DataFrame(rows).sort_values("trade_date", ignore_index=True)
    sp = sp.loc[sp["trade_date"] <= STIR_SWITCH].reset_index(drop=True)
    info = {
        "ge_front_days": len(ge),
        "spread_days": len(sp),
        "month_mapping": mapping_counts,
        "spread_bp": {
            "mean": float(sp["spread_bp"].mean()),
            "sd": float(sp["spread_bp"].std()),
            "p99": float(sp["spread_bp"].quantile(0.99)),
        },
    }
    last = {
        "stir_strip_GE_trade_date_N4": str(max(ge["trade_date"])),
        "stir_strip_ZQ_trade_date": str(max(zq["trade_date"])),
    }
    return sp, info, last


def card_libois(mk: Market, log: Trials) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    """N4 LIBOIS-1."""
    cal = mk.cal
    sp, info, last = libois_spread(cal)
    z = z_including(sp["spread_bp"].to_numpy(), LIB_Z_N)
    av = utc_ns(sp["available_at"])
    entries = entry_index(cal.mark_ns, av)
    dec_day = pd.DatetimeIndex(pd.to_datetime(sp["trade_date"]))
    dec_idx = np.asarray(cal.days.searchsorted(dec_day, side="right") - 1, dtype=np.int64)
    in_cal = (dec_idx >= 0) & (dec_day >= pd.Timestamp(DEV_START))
    variants: list[Variant] = []
    for key, thr in (("H1/l0b17", LIB_Z), ("Sa/z1p5", LIB_Z_SEC)):
        fire = np.flatnonzero(in_cal & np.isfinite(z) & (z >= thr))
        kept = no_stack(entries[fire].tolist(), (entries[fire] + LIB_HOLD).tolist())
        specs = [
            Spec(
                decision=int(dec_idx[fire[k]]),
                entry=int(entries[fire[k]]),
                exit=int(entries[fire[k]]) + LIB_HOLD,
                side=1,
                legs=(("ZN", 1.0),),
            )
            for k in kept
        ]
        extra = {
            "signal_days": len(fire),
            "kept": len(specs),
            "entry_lag_sessions": sorted(
                {int(x) for x in entries[fire] - dec_idx[fire]} if len(fire) else set()
            ),
        }
        variants.append(Variant(key=key, specs=specs, val_end=STIR_SWITCH, extra=extra))
    res, daily = evaluate_card("LIBOIS-1", mk, variants, log)
    zf = z[np.isfinite(z)]
    info["z"] = {"n": len(zf), "share_ge_2": float((zf >= LIB_Z).mean())}
    info["first_z_date"] = str(sp["trade_date"].iloc[int(np.flatnonzero(np.isfinite(z))[0])])
    return {"variants": res, "spread": info}, daily, last


def card_aucres(mk: Market, log: Trials) -> tuple[dict[str, Any], dict[str, Any], date]:
    """N5 AUCRES-1."""
    cal = mk.cal
    auc, last = auction_records()
    parts = []
    for term, g in auc.groupby("term"):
        g2 = g.sort_values("auction_date")
        parts.append(g2.assign(z=z_previous(g2["dealer_share"].to_numpy(), AUC_PREV), term=term))
    a = pd.concat(parts).sort_values("results_at_utc", ignore_index=True)
    a = a.loc[pd.to_datetime(a["auction_date"]) >= pd.Timestamp(DEV_START)].reset_index(drop=True)
    entries = entry_index(cal.mark_ns, utc_ns(a["results_at_utc"]))
    dec_idx = np.asarray(
        cal.days.searchsorted(pd.DatetimeIndex(a["auction_date"]), side="right") - 1,
        dtype=np.int64,
    )
    z = a["z"].to_numpy(float)
    variants: list[Variant] = []
    for key, hold in (("H1/l0b17", AUC_HOLD), ("Sa/hold10", AUC_HOLD_SEC)):
        fire = np.flatnonzero(np.isfinite(z) & (np.abs(z) >= AUC_Z))
        specs = [
            Spec(
                decision=int(dec_idx[k]),
                entry=int(entries[k]),
                exit=int(entries[k]) + hold,
                side=-1 if z[k] > 0 else 1,
                legs=((AUC_TERMS[a["term"].iloc[k]], -1.0 if z[k] > 0 else 1.0),),
            )
            for k in fire
        ]
        terms = a["term"].to_numpy()
        extra = {
            "auctions_in_window": len(a),
            "fired": len(fire),
            "short_signals": int((z[fire] > 0).sum()),
            "long_signals": int((z[fire] < 0).sum()),
            "fired_by_term": {t: int((terms[fire] == t).sum()) for t in AUC_TERMS},
            "entry_lag_sessions": sorted({int(x) for x in entries[fire] - dec_idx[fire]}),
        }
        variants.append(Variant(key=key, specs=specs, extra=extra))
    res, daily = evaluate_card("AUCRES-1", mk, variants, log)
    by_term = {
        t: {
            "n": int((a["term"] == t).sum()),
            "share_mean": float(a.loc[a["term"] == t, "dealer_share"].mean()),
        }
        for t in AUC_TERMS
    }
    res_by_term = {}
    for t, r in AUC_TERMS.items():
        fire = np.flatnonzero(np.isfinite(z) & (np.abs(z) >= AUC_Z) & (a["term"] == t).to_numpy())
        specs = [
            Spec(
                decision=int(dec_idx[k]),
                entry=int(entries[k]),
                exit=int(entries[k]) + AUC_HOLD,
                side=-1 if z[k] > 0 else 1,
                legs=((r, -1.0 if z[k] > 0 else 1.0),),
            )
            for k in fire
            if window_of(cal, int(dec_idx[k])) == "development"
        ]
        bk = run_legs(specs, mk.legs, mk.order_bp, len(cal.days))
        res_by_term[t] = _block(bk.trades) if len(bk.trades) else {"n": 0}
    return (
        {
            "variants": res,
            "auctions": by_term,
            "h1_development_by_term_info_only": res_by_term,
        },
        daily,
        last,
    )


# ---------------------------------------------------------------------------------------------
# Figures and main
# ---------------------------------------------------------------------------------------------


def figures(cal: Calendar, cards: Mapping[str, Mapping[str, Any]]) -> None:
    """Cumulative H1 daily net (figure 1) and H1 net by session year (figure 2)."""
    import matplotlib as mpl  # noqa: PLC0415 - optional plotting dependency, loaded at the end

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    plt.rcParams.update({"font.size": 9, "axes.edgecolor": INK2, "axes.labelcolor": INK})
    colors = (BLUE, ORANGE, AQUA, PURPLE, RED)
    fig, ax = plt.subplots(figsize=(10, 4.2), constrained_layout=True)
    for (name, card), c in zip(cards.items(), colors, strict=True):
        d = card["_daily"]["H1/l0b17"]
        tot = d["development"] + d["validation"]
        ax.plot(cal.days, np.cumsum(tot), color=c, lw=1.6, label=name)
    ax.axvline(pd.Timestamp(VAL_START), color=INK2, lw=0.8, ls="--")
    ax.text(pd.Timestamp(VAL_START), ax.get_ylim()[1], " validation", color=INK2, va="top")
    ax.axhline(0, color=INK2, lw=0.8)
    ax.set_title("Batch 17 N1-N5, H1: cumulative daily net (USD 3k DV01 per leg)", color=INK)
    ax.set_ylabel("yield bp per USD 3k DV01 unit (sum)")
    ax.legend(frameon=False, loc="upper left", ncols=5)
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(OUT / "fig1_cumulative_net.png", dpi=130)
    plt.close(fig)

    years = list(range(2010, 2023))
    fig, ax = plt.subplots(figsize=(10, 3.8), constrained_layout=True)
    width = 0.16
    xs = np.arange(len(years))
    for k, ((name, card), c) in enumerate(zip(cards.items(), colors, strict=True)):
        d = card["_daily"]["H1/l0b17"]
        tot = pd.Series(d["development"] + d["validation"], index=cal.days)
        by = tot.groupby(tot.index.year).sum().reindex(years, fill_value=0.0)
        ax.bar(xs + (k - 2) * width, by.to_numpy(), width, color=c, label=name)
    ax.set_xticks(xs, [str(y) for y in years])
    ax.axhline(0, color=INK2, lw=0.8)
    ax.axvline(8.5, color=INK2, lw=0.8, ls="--")
    ax.set_title("Batch 17 N1-N5, H1: net P&L by session year", color=INK)
    ax.set_ylabel("yield bp per USD 3k DV01 unit")
    ax.legend(frameon=False, ncols=5, loc="lower left")
    ax.spines[["top", "right"]].set_visible(False)
    fig.savefig(OUT / "fig2_net_by_year.png", dpi=130)
    plt.close(fig)


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def headline(name: str, v: Mapping[str, Any]) -> str:
    """One printable line per variant (no prices, no cost parameters)."""
    parts = [f"{name:24s}"]
    for w in ("development", "validation"):
        st = v[w]
        if st.get("empty"):
            parts.append(f"{w[:3]}: no trades")
            continue
        parts.append(
            f"{w[:3]}: n={st['trades']:4d} gross={st['gross_bp_per_trade']:+.3f} "
            f"net={st['net_bp_per_trade']:+.3f} t={st['net_t']:+.2f} SR={st['sharpe']:+.2f}"
        )
    parts.append(f"L0={v['l0_verdict']} book={v['book_candidate']}")
    return " | ".join(parts)


def iter_rows(rows: Iterable[Mapping[str, Any]]) -> Iterable[str]:
    """JSON lines."""
    for r in rows:
        yield json.dumps(r) + "\n"


def round_trips(mk: Market) -> dict[str, float]:
    """Card round trips at USD 3k DV01 per leg (two orders per leg; N1 at unit wings)."""
    o = mk.order_bp
    return {
        "N1_fly_unit_weights_ZF_ZN_UB": 2.0 * (o["ZF"] + o["ZN"] + o["UB"]),
        "N2_ZB_ZF": 2.0 * (o["ZB"] + o["ZF"]),
        "N3_ZT_ZN": 2.0 * (o["ZT"] + o["ZN"]),
        "N3b_red_pack_tick_v1": 2.0 * stir_order_bp([0.005] * 4),
        "N4_ZN": 2.0 * o["ZN"],
        "N5_ZT": 2.0 * o["ZT"],
        "N5_ZF": 2.0 * o["ZF"],
        "N5_ZN": 2.0 * o["ZN"],
        "N5_ZB": 2.0 * o["ZB"],
    }


def main() -> int:
    """Run the five cards and write the outputs."""
    mk = load_market()
    cal = mk.cal
    print("sessions:", len(cal.days), cal.days[0].date(), "..", cal.days[-1].date())
    print("excluded (no common mark):", mk.excluded_sessions)
    rts = round_trips(mk)
    print("round trips at USD 3k DV01 (bp):", {k: round(v, 4) for k, v in rts.items()})
    log = Trials(code_hash())
    cards: dict[str, dict[str, Any]] = {}
    last = dict(mk.last_read)
    fly, d1 = card_flypca(mk, log)
    cards["FLYPCA-1"] = fly | {"_daily": d1}
    fomc, d2, fomc_last = card_fomccrv(mk, log)
    cards["FOMCCRV-1"] = fomc | {"_daily": d2}
    last["fomc_calendar"] = str(fomc_last)
    eq, d3, eq_last = card_eqdd(mk, log)
    cards["EQDD-1"] = eq | {"_daily": d3}
    last |= eq_last
    lib, d4, lib_last = card_libois(mk, log)
    cards["LIBOIS-1"] = lib | {"_daily": d4}
    last |= lib_last
    auc, d5, auc_last = card_aucres(mk, log)
    cards["AUCRES-1"] = auc | {"_daily": d5}
    last["fiscaldata_auction_date"] = str(auc_last)
    for k, v in last.items():
        if v >= str(CUTOFF_DATE):
            msg = f"{k}: a date in 2023 or later was read ({v})"
            raise AssertionError(msg)
    print("last date read per source:", last)
    res: dict[str, Any] = {
        "batch": "research/signals/L0/batch_2026-12-07_b17_sleeves.md",
        "cards": ["N1 FLYPCA-1", "N2 FOMCCRV-1", "N3 EQDD-1", "N4 LIBOIS-1", "N5 AUCRES-1"],
        "run_id": RUN_ID,
        "windows": {k: [str(a), str(b)] for k, (a, b) in WINDOWS.items()},
        "cost_ids": "desk-v1 per order (Treasury legs); tick-v1 (STIR, N3 Sb)",
        "decision_size": "USD 3k DV01 per order and per leg unit (desk_cost.DECISION_K)",
        "units": "yield bp per USD 3k DV01 unit; t = Newey-West lag 10 on daily net, flat zero",
        "sessions": len(cal.days),
        "sessions_excluded_no_common_mark": mk.excluded_sessions,
        "round_trips_bp": rts,
        "last_date_read": last,
        **{k: {kk: vv for kk, vv in v.items() if kk != "_daily"} for k, v in cards.items()},
    }
    (OUT / "results.json").write_text(json.dumps(clean(res), indent=1) + "\n")
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(iter_rows(log.rows))
    figures(cal, cards)
    for card, v in cards.items():
        for k, st in v["variants"].items():
            print(headline(f"{card}/{k}", st))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
