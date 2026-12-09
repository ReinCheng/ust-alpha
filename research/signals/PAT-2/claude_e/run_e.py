"""PAT-2 part L, screener E (Claude, run ``claude-r0-20261208``): price levels and CP21/CP22.

Pre-registration: ``research/signals/PAT-2/README.md`` part L. Rule text:
``research/lit/technical_analysis/pattern_rules_catalogue_2026-12-08.md`` sections 1, CP21, CP22
and 3. Evidence: ``chart_patterns_review_2026-12-08.md`` (Osler 2000, 2002). The rulings in
``RULINGS`` were written before any return was computed; they are saved to ``results.json`` with
the event counts before the first outcome statistic.

- L1: bounce rate 15 and 30 minutes after a touch within one tick, real levels against arbitrary
  (random) levels from the same session and price band.
- L2: the move in the crossing direction 15 minutes to 2 hours after a crossing, real against
  arbitrary levels.
- L3: CP21 key-level breakout and CP22 failed breakout, H1 (the catalogue trade) and H2 (the
  opposite trade); stage 1 on development with Romano-Wolf, stage 2 on 2019-2024 read once for
  the stage-2 settings only. Decision cost desk-v1 at USD 3k DV01 per order; desk-v2 reported.

Data: 1-minute bars of ZN (decides), ZF and ZB (replicate), year partitions 2010-2024 only, rows
after 2024-12-31 dropped on read (the shared seal is 2025-01-01). Actual front-contract prices,
never back-adjusted. Costs through ``ustalpha.eval.desk_cost``; no cost figure is printed or
written. Run from the repository root::

    USTALPHA_DATA_DIR=<data> PAT2_DESK_V2_ORDER_BP=<owner figure> \
        uv run --locked python research/signals/PAT-2/claude_e/run_e.py
"""

import hashlib
import json
import logging
import math
import os
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import norm

from ustalpha.eval import desk_cost
from ustalpha.ta import indicators
from ustalpha.ta import stats as tastats
from ustalpha.units import TREASURY_FUTURES

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type Json = dict[str, Any]

LOG: Final = logging.getLogger("pat2e")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
SEAL: Final = date(2025, 1, 1)
LAST_DAY: Final = date(2024, 12, 31)
FIRST_YEAR: Final = 2010
DATA_ENV: Final = "USTALPHA_DATA_DIR"
V2_ENV: Final = "PAT2_DESK_V2_ORDER_BP"  # desk-v2 per-order cost (bp of yield), never written
ROOTS: Final = ("ZN", "ZF", "ZB")
DECIDE: Final = "ZN"
GRID: Final[dict[str, float]] = {"ZT": 1 / 8, "ZF": 0.25, "ZN": 0.5, "ZB": 1.0, "UB": 1.0}
DURATION: Final[dict[str, float]] = {"ZF": 4.4, "ZN": 6.3, "ZB": 15.0}  # as ustalpha.ta.engine
DECISION_K: Final = 3.0  # USD k DV01 per order
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
STAGE2: Final = (date(2019, 1, 1), date(2024, 12, 31))


def mi(hh: int, mm: int) -> int:
    """Minute index inside a Globex session (0 = 18:00 New York the evening before)."""
    return (hh * 60 + mm - 18 * 60) % 1440


N_MIN: Final = 1380  # 18:00 .. 17:00
RTH_LO: Final = mi(8, 20)
RTH_HI: Final = mi(15, 0)  # exclusive
OPEN_HI: Final = mi(14, 30)  # last decision time (inclusive)
FLAT_AT: Final = mi(14, 55)
DAILY_BLOCKS: Final = ((mi(8, 0), mi(9, 0)), (mi(9, 30), mi(10, 30)))
AUCTION_BLOCK: Final = (mi(12, 30), mi(13, 30))
FOMC_FROM: Final = mi(13, 30)
FOMC_LEAD: Final = 30
SEP: Final = 30  # minutes without contact (crossing) before a counted touch (crossing)
H_L1: Final = (15, 30)
H_L2: Final = (15, 30, 60, 120)
QUIET_SPAN: Final = 30  # an event is quiet if minutes t..t+30 meet no blocked window
RANGE_N: Final = 20
CALM_N: Final = 250
CALM_MIN: Final = 60
N_PLACEBO: Final = 1000
SEED: Final = 20261208
NAMED: Final = (
    "prior_rth_high",
    "prior_rth_low",
    "prior_globex_high",
    "prior_globex_low",
    "prior_week_high",
    "prior_week_low",
    "on_high",
    "on_low",
)
L_TYPES: Final = (*NAMED, "round", "round_whole", "round_frac")
SIZES: Final = (5, 15, 30, 60)
VARIANTS: Final = ("quiet", "all")
HYPS: Final = ("H1", "H2")
PATTERNS: Final = ("CP21", "CP22")
ATR_N: Final = 14
K_ZZ: Final = 2.0
CP21_STOP_A: Final = 1.0
CP21_TARGET_R: Final = 2.0
TIME_STOP: Final = 12
RISK_CAP_A: Final = 3.0
CP22_EXC_A: Final = 1.0
CP22_K: Final = 3
CP22_AGE: Final = 5
CP22_TARGET_R: Final = 2.0
RW_DRAWS: Final = 2000
TOP_N: Final = 5
T_GATE: Final = 2.0
GROSS_X: Final = 3.0
MONTH_LAG: Final = 3
REGIMES: Final[dict[str, tuple[int, int]]] = {
    "2010-15": (2010, 2015),
    "2016-18": (2016, 2018),
    "2019-21": (2019, 2021),
    "2022-23": (2022, 2023),
    "2024": (2024, 2024),
}

RULINGS: Final = (
    "R1 Data and seal: 1-minute bars, year partitions 2010-2024 only; rows with a session date "
    "after 2024-12-31 or a time on or after 2025-01-01 are dropped as they are read and the "
    "maximum is asserted. Front contract per session from rolls_volume.parquet (actual prices).",
    "R2 Clock: a Globex session runs 18:00-17:00 New York on a 1,380-minute grid; RTH 08:20-15:00; "
    "overnight 18:00-08:19. A session is regular if it trades in 08:20-08:59 and at or after "
    "14:55; other sessions (holidays, early closes) carry no event and no entry and are left out "
    "of every daily series.",
    "R3 Levels (CP21 list): prior RTH high/low (the previous session in the data), prior "
    "Globex-day high/low, prior week RTH high/low (the previous ISO week, all its sessions), "
    "overnight high/low (known at 08:20), round numbers on the contract grid (ZN 1/2, ZF "
    "1/4, ZB 1 point). A level whose source window traded a different contract than "
    "today's front is undefined (no level across a roll).",
    "R4 Ticks from ustalpha.units (ZN 1/64, ZF 1/128, ZB 1/32); prices are exact binary "
    "fractions, so level comparisons are exact.",
    "R5 L1 touch: a minute whose range reaches within one tick of the level (low <= X + tick and "
    "high >= X - tick) after 30 minutes with no such contact; side from the last close before the "
    "minute (above X + tick: a support test, below X - tick: a resistance test). Touch minutes "
    "08:20-14:59 New York.",
    "R6 Bounce at h = 15, 30 minutes: the close of the minute starting t + h (last trade carried "
    "forward in the session) is not beyond the level (>= X for support, <= X for resistance).",
    "R7 L2 crossing: last close <= X then a minute close >= X + tick (up; mirror down), with no "
    "crossing of X in the previous 30 minutes; minutes 08:20-14:59. Move = price change in the "
    "crossing direction from that close to the close h = 15, 30, 60, 120 minutes later, in yield "
    "bp at the fixed duration (ZN 6.3, ZF 4.4, ZB 15); the absolute move is reported beside it.",
    "R8 Control: the session band = RTH open +/- the median RTH range of the prior 20 regular "
    "sessions (causal). Arbitrary levels = every tick-grid price in the band more than one tick "
    "from a multiple of half the round grid (ZN quarters, ZF eighths, ZB halves) and from that "
    "day's named levels. The control rate is the expectation of the random sets below (each "
    "session's exhaustive control sums weighted by k/n: k real levels, n control levels; "
    "amendment A1 after the first run, which had left the weight out); Osler's random-set test "
    "uses "
    "1,000 sets, each drawing per session as many arbitrary levels (uniform, with replacement) as "
    "the real type has that session; p = share of sets at or above the real rate. Round levels "
    "are taken inside the band; named levels wherever they lie (an in-band subset is reported).",
    "R9 Quiet (primary for L1/L2): an event counts if minutes t..t+30 meet no blocked window "
    "(08:00-09:00, 09:30-10:30; coupon-auction days 12:30-13:30; FOMC days from min(13:30, "
    "statement - 30 minutes) to the session end). 'all' is reported beside it.",
    "R10 L1/L2 inference: monthly excess (real minus exhaustive control) with a Newey-West t over "
    "months (lag 3), the random-set p, a time-of-day-matched control (control rates by New York "
    "hour reweighted to the real events' hours), Holm across level types in development, and a "
    "calm/volatile split (band width over price against its median of the prior 250 sessions).",
    "R11 L3 bars: 5, 15, 30 minutes on RTH only, anchored at 08:20 (the 15- and 30-minute grids "
    "end with a 14:50-15:00 stub); 60 minutes on all hours anchored at 18:00. Empty bars are "
    "dropped. Wilder ATR(14) on the bar series within one contract run; a decision at bar t uses "
    "ATR at t-1. The 2-hour, 4-hour and daily bars are not part of this screen.",
    "R12 CP21: highs break only upward, lows only downward, round levels both ways; the first bar "
    "close in the RTH session at least one tick beyond; none if the RTH open is already a tick "
    "beyond (a gap); one per level per session; several levels on one bar: the one nearest the "
    "close; opposite breaks on one bar: no trade. Stop 1.0 ATR back through the level; R = "
    "|close - stop|; target close +/- 2R; time stop 12 bars; skip if R > 3 ATR. Volume filter off.",
    "R13 CP22: levels = the CP21 levels plus the last confirmed zigzag swing high and low (k = 2.0 "
    "ATR, known by bar t-1, pivot bar at least 5 bars before the poke). A setup is the first poke "
    "of a level in the session (bar high a tick beyond while all earlier RTH highs and the open "
    "were not; for a pivot, the first bar beyond it after confirmation). Void once the excursion "
    "exceeds 1.0 ATR (ATR at the poke bar's t-1). Confirmation: a close back inside by one tick "
    "on the poke bar or the next 3 bars. Fade; stop one tick beyond the excursion extreme reached "
    "by the confirmation bar; target the last confirmed opposite swing pivot if it lies beyond "
    "the confirmation close, else 2R; time stop 12 bars; skip if R > 3 ATR; nearest-level "
    "precedence; opposite setups on one bar: no trade.",
    "R14 Zigzag: at bar t the low (high) is first tested against the running extreme up to t-1; a "
    "confirmed pivot keeps its extreme bar and its confirmation bar; pivots reset at the roll.",
    "R15 H1 is the catalogue trade (CP21 follow the break; CP22 fade the failed poke). H2 is the "
    "opposite side at the same fill with the stop and target distances (from the confirmation "
    "close) mirrored.",
    "R16 Fills: decision at the bar close tau, fill at the close of the minute starting at tau; "
    "stops on 1-minute bars at the worse of the stop and the minute's open, plus one tick; "
    "targets fill at the target when a minute trades through it by one tick; stop first if both "
    "in one minute; time stop at the close of the minute starting at the end of bar t+12; flat "
    "at the close of the minute ending 14:55; quiet: no entry with tau in a blocked window and "
    "flat at the close of the minute ending at each window start. One position at a time per "
    "setting; a level consumed while a position is open gives no trade.",
    "R17 Entries only at 08:20 <= tau <= 14:30 on regular sessions, never from two sessions before "
    "a roll through the roll session.",
    "R18 P&L: gross yield bp = side x (exit/entry - 1) x 1e4 / duration; desk-v1 two orders at USD "
    "3k DV01 (ustalpha.eval.desk_cost); desk-v2 two orders at the owner's flat per-order figure, "
    "read from the environment and never written.",
    "R19 Daily series: every regular session of the window (no trade = 0).",
    "R20 Stage 1: 32 settings (CP21, CP22 x H1, H2 x 5/15/30/60 minutes x quiet/all) on ZN "
    "development; Romano-Wolf stepdown (2,000 stationary-bootstrap draws, mean block 5, fixed "
    "seed), Hansen SPA, BH q on the desk-v1 daily net. This screen holds part L only; the README "
    "family is all of PAT-2, which can only raise these adjusted p-values.",
    "R21 Stage 2: the Romano-Wolf rejections plus the five best by development net t; 2019-2024 "
    "read once for those only. 'Floored daily t' = daily mean over the larger of the Newey-West "
    "(lag 5) and iid standard errors. Pass: pooled 2019-2024 mean > 0 with Holm across the stage-2 "
    "settings at the one-sided p of t = 2.0, positive in 2019-2022 and in 2023-2024, pooled "
    "gross per trade >= 3x the desk-v1 round trip, and ZF or ZB with a positive pooled 2019-2024 "
    "desk-v1 daily mean.",
    "R22 Replication: L1/L2 on ZF and ZB with their own grids in all windows; L3 on ZF and ZB only "
    "for the stage-2 settings.",
)


# =============================================================================================
# Data
# =============================================================================================


def data_dir() -> Path:
    """The local data tree (``USTALPHA_DATA_DIR``)."""
    v = os.environ.get(DATA_ENV)
    if not v:
        msg = f"set {DATA_ENV} to the data tree"
        raise RuntimeError(msg)
    return Path(v)


def assert_sealed(days: Iterable[date], what: str) -> None:
    """Raise if any date is on or after the 2025-01-01 seal."""
    late = [d for d in days if d >= SEAL]
    if late:
        msg = f"{what}: {len(late)} rows dated on or after {SEAL}"
        raise AssertionError(msg)


def read_minutes(root: str, data: Path) -> pd.DataFrame:
    """One root's 1-minute bars from the 2010-2024 year partitions, filtered to the seal first.

    Returns:
        Columns ts (UTC), session_date (date), instrument_id, open, high, low, close.
    """
    base = data / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    cols = ["ts_event", "instrument_id", "open", "high", "low", "close", "session_date"]
    parts = [base / f"year={y}" for y in range(FIRST_YEAR, SEAL.year)]
    frames = [pd.read_parquet(p, columns=cols) for p in parts if p.is_dir()]
    if not frames:
        msg = f"no 1-minute bars for {root} under {base}"
        raise FileNotFoundError(msg)
    df = pd.concat(frames, ignore_index=True)
    df = df.loc[df["ts_event"] < pd.Timestamp(SEAL, tz="UTC")]
    df = df.loc[np.asarray([d <= LAST_DAY for d in df["session_date"]], dtype=bool)]
    df = df.rename(columns={"ts_event": "ts"}).reset_index(drop=True)
    assert_sealed(df["session_date"], f"{root} 1m")
    return df


def read_fronts(root: str, data: Path) -> dict[date, int]:
    """Session date -> front instrument id, 2024-12-31 at the latest."""
    r = pd.read_parquet(data / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[(r["root"] == root) & r["front_id"].notna()]
    out = {
        d.date(): int(i)
        for d, i in zip(r["session_date"], r["front_id"], strict=True)
        if d.date() <= LAST_DAY
    }
    if not out:
        msg = f"no front contracts for {root}"
        raise ValueError(msg)
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Event days: FOMC block start (minute index) and coupon-auction days."""

    fomc_from: Mapping[date, int]
    auction_days: frozenset[date]


def load_calendars(config: Path) -> Calendars:
    """FOMC statements and coupon auctions from ``configs/calendars`` (to 2024-12-31)."""
    f = pd.read_csv(config / "calendars" / "fomc_events.csv", dtype=str)
    fomc: dict[date, int] = {}
    for d, st in zip(f["date"], f["statement_et"], strict=True):
        day = date.fromisoformat(d)
        if day > LAST_DAY:
            continue
        hh, mm = (int(x) for x in st.strip().split(":"))
        start = min(FOMC_FROM, mi(hh, mm) - FOMC_LEAD)
        fomc[day] = min(start, fomc.get(day, N_MIN))
    a = pd.read_csv(config / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)
    auc = frozenset(
        dd for dd in (date.fromisoformat(x) for x in a["auction_date"]) if dd <= LAST_DAY
    )
    return Calendars(fomc_from=fomc, auction_days=auc)


def blocked_windows(day: date, cal: Calendars) -> tuple[tuple[int, int], ...]:
    """Quiet-variant blocked windows of a session, minute indexes, half-open."""
    out = list(DAILY_BLOCKS)
    if day in cal.auction_days:
        out.append(AUCTION_BLOCK)
    if day in cal.fomc_from:
        out.append((cal.fomc_from[day], N_MIN))
    return tuple(out)


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """One root's front-contract minutes on a (session x minute) grid (NaN = no trade)."""

    root: str
    tick: float
    days: tuple[date, ...]
    contract: IntArray
    o: FloatArray
    h: FloatArray
    lo: FloatArray
    c: FloatArray
    cf: FloatArray  # close carried forward inside the session
    regular: BoolArray
    blocked: tuple[tuple[tuple[int, int], ...], ...]
    quiet: BoolArray  # (session, minute): event minute t is quiet (R9)


def minute_index(ts: pd.Series, session_date: pd.Series) -> IntArray:
    """Minute index of each bar start inside its Globex session (18:00 NY the evening before)."""
    local = pd.DatetimeIndex(ts).tz_convert("America/New_York").tz_localize(None)
    start = pd.to_datetime(pd.Series(session_date).astype(str)).to_numpy() - np.timedelta64(6, "h")
    delta = (local.to_numpy() - start) // np.timedelta64(1, "m")
    return np.asarray(delta, dtype=np.int64)


def quiet_minutes(blocked: Sequence[tuple[int, int]]) -> BoolArray:
    """Per minute t: True when minutes t..t+QUIET_SPAN meet no blocked window."""
    t = np.arange(N_MIN)
    ok = np.ones(N_MIN, dtype=bool)
    for lo, hi in blocked:
        ok &= ~((lo <= t + QUIET_SPAN) & (hi > t))
    return ok


def build_grid(raw: pd.DataFrame, front: Mapping[date, int], root: str, cal: Calendars) -> Grid:
    """Front-contract minutes of one root on the session grid.

    Args:
        raw: ``read_minutes`` output.
        front: session -> front instrument id.
        root: CME root.
        cal: event calendars.

    Returns:
        ``Grid``; sessions without a front contract are dropped.
    """
    want = raw["session_date"].map(front)
    keep = want.notna().to_numpy() & (
        raw["instrument_id"].to_numpy(dtype=np.int64) == want.fillna(-1).to_numpy(dtype=np.int64)
    )
    df = raw.loc[keep].reset_index(drop=True)
    if df.empty:
        msg = f"{root}: no front-contract minutes"
        raise ValueError(msg)
    m = minute_index(df["ts"], df["session_date"])
    ok = (m >= 0) & (m < N_MIN)
    df, m = df.loc[ok].reset_index(drop=True), m[ok]
    days = tuple(sorted(set(df["session_date"])))
    pos = {d: i for i, d in enumerate(days)}
    s = np.asarray([pos[d] for d in df["session_date"]], dtype=np.int64)
    flat = s * N_MIN + m
    if len(np.unique(flat)) != len(flat):
        msg = f"{root}: two front bars share a session minute"
        raise ValueError(msg)
    arrays = {}
    for col in ("open", "high", "low", "close"):
        a = np.full(len(days) * N_MIN, np.nan)
        a[flat] = df[col].to_numpy(dtype=float)
        arrays[col] = a.reshape(len(days), N_MIN)
    cf = pd.DataFrame(arrays["close"]).ffill(axis=1).to_numpy(dtype=float)
    fin = np.isfinite(arrays["close"])
    last = np.where(fin.any(axis=1), N_MIN - 1 - np.argmax(fin[:, ::-1], axis=1), -1)
    regular = fin[:, RTH_LO : mi(9, 0)].any(axis=1) & (last >= FLAT_AT)
    blocked = tuple(blocked_windows(d, cal) for d in days)
    quiet = np.stack([quiet_minutes(b) for b in blocked])
    return Grid(
        root=root,
        tick=TREASURY_FUTURES[root].tick,
        days=days,
        contract=np.asarray([front[d] for d in days], dtype=np.int64),
        o=arrays["open"],
        h=arrays["high"],
        lo=arrays["low"],
        c=arrays["close"],
        cf=cf,
        regular=regular,
        blocked=blocked,
        quiet=quiet,
    )


# =============================================================================================
# Levels (R3, R8)
# =============================================================================================


def _nanmax(a: FloatArray) -> FloatArray:
    return np.asarray(np.fmax.reduce(a, axis=1), dtype=float)


def _nanmin(a: FloatArray) -> FloatArray:
    return np.asarray(np.fmin.reduce(a, axis=1), dtype=float)


def session_levels(g: Grid) -> pd.DataFrame:
    """Per session: RTH open, band, calm flag and the named levels known before RTH (R3, R8).

    Every value of row s uses only minutes of sessions before s, except the overnight levels,
    which use session s's minutes before 08:20 and are used only from 08:20.

    Returns:
        Frame indexed by session position with ``p_ref``, ``band``, ``calm`` and ``NAMED``.
    """
    n = len(g.days)
    rth_hi, rth_lo = _nanmax(g.h[:, RTH_LO:RTH_HI]), _nanmin(g.lo[:, RTH_LO:RTH_HI])
    glob_hi, glob_lo = _nanmax(g.h), _nanmin(g.lo)
    on_hi, on_lo = _nanmax(g.h[:, :RTH_LO]), _nanmin(g.lo[:, :RTH_LO])
    fin = np.isfinite(g.o[:, RTH_LO:RTH_HI])
    first = np.argmax(fin, axis=1)
    p_ref = np.where(fin.any(axis=1), g.o[np.arange(n), RTH_LO + first], np.nan)
    same_prev = np.zeros(n, dtype=bool)
    same_prev[1:] = g.contract[1:] == g.contract[:-1]

    def prev(x: FloatArray) -> FloatArray:
        out = np.full(n, np.nan)
        out[1:] = x[:-1]
        return np.where(same_prev, out, np.nan)

    # prior ISO week: RTH high/low over all its sessions, defined if they all traded today's front
    week = [d - timedelta(days=d.weekday()) for d in g.days]
    wk = pd.DataFrame({"week": week, "hi": rth_hi, "lo": rth_lo, "c": g.contract})
    agg = wk.groupby("week").agg(
        hi=("hi", "max"), lo=("lo", "min"), c0=("c", "min"), c1=("c", "max")
    )
    pw_hi = np.full(n, np.nan)
    pw_lo = np.full(n, np.nan)
    for i, w in enumerate(week):
        pw = w - timedelta(days=7)
        if pw in agg.index:
            row = agg.loc[pw]
            if row["c0"] == row["c1"] == g.contract[i]:
                pw_hi[i], pw_lo[i] = row["hi"], row["lo"]
    rng_rth = pd.Series(np.where(g.regular, rth_hi - rth_lo, np.nan))
    band = (
        rng_rth.rolling(10_000, min_periods=1)
        .apply(lambda x: _last_n_median(x, RANGE_N), raw=True)
        .shift(1)
        .to_numpy(dtype=float)
    )
    rv = pd.Series(band / p_ref)
    rv_med = rv.rolling(CALM_N, min_periods=CALM_MIN).median().shift(1).to_numpy(dtype=float)
    calm = np.where(np.isfinite(rv_med) & np.isfinite(rv), (rv <= rv_med).astype(float), np.nan)
    return pd.DataFrame(
        {
            "p_ref": p_ref,
            "band": band,
            "calm": calm,
            "prior_rth_high": prev(rth_hi),
            "prior_rth_low": prev(rth_lo),
            "prior_globex_high": prev(glob_hi),
            "prior_globex_low": prev(glob_lo),
            "prior_week_high": pw_hi,
            "prior_week_low": pw_lo,
            "on_high": on_hi,
            "on_low": on_lo,
        }
    )


def _last_n_median(x: FloatArray, n: int) -> float:
    v = x[np.isfinite(x)]
    return float(np.median(v[-n:])) if len(v) >= n else math.nan


def round_levels(p_ref: float, band: float, grid: float) -> FloatArray:
    """Round-grid levels inside [p_ref - band, p_ref + band]."""
    k0, k1 = math.ceil((p_ref - band) / grid), math.floor((p_ref + band) / grid)
    return np.arange(k0, k1 + 1, dtype=float) * grid


def arbitrary_levels(
    p_ref: float, band: float, tick: float, grid: float, named: Sequence[float]
) -> FloatArray:
    """Control levels: tick prices in the band away from round numbers and named levels (R8)."""
    j = math.floor(band / tick + 1e-9)
    x = p_ref + np.arange(-j, j + 1, dtype=float) * tick
    half = grid / 2.0
    dist = np.abs(x - np.round(x / half) * half)
    keep = dist > tick + 1e-12
    for v in named:
        if math.isfinite(v):
            keep &= np.abs(x - v) > tick + 1e-12
    return x[keep]


# =============================================================================================
# L1 / L2 events (R5-R7)
# =============================================================================================


@dataclass(frozen=True, slots=True, kw_only=True)
class LevelEvents:
    """Touches and crossings of a set of levels in one session (index = level position)."""

    t_lev: IntArray
    t_min: IntArray
    t_side: IntArray  # +1 approached from above (support test), -1 from below
    t_bounce: npt.NDArray[np.bool_]  # (n, len(H_L1))
    c_lev: IntArray
    c_min: IntArray
    c_dir: IntArray  # +1 up, -1 down
    c_move: FloatArray  # (n, len(H_L2)) price points in the crossing direction


def level_events(
    lo: FloatArray,
    hi: FloatArray,
    cl: FloatArray,
    clf: FloatArray,
    levels: FloatArray,
    *,
    tick: float,
) -> LevelEvents:
    """Touches (R5, R6) and crossings (R7) of ``levels`` in one session's minutes.

    Args:
        lo: the session's minute lows (NaN = no trade), length ``N_MIN``.
        hi: minute highs.
        cl: minute closes.
        clf: closes carried forward.
        levels: level prices.
        tick: contract tick.

    Returns:
        ``LevelEvents`` for event minutes ``RTH_LO..RTH_HI-1``; outcomes read minutes up to
        t + 120 (inside the session).
    """
    a = RTH_LO - SEP - 1
    x = np.asarray(levels, dtype=float)[:, None]
    with np.errstate(invalid="ignore"):
        lw, hw = lo[a:RTH_HI][None, :], hi[a:RTH_HI][None, :]
        contact = (lw <= x + tick) & (hw >= x - tick)
        prevc = clf[a - 1 : RTH_HI - 1][None, :]
        clw = cl[a:RTH_HI][None, :]
        up = (prevc <= x) & (clw >= x + tick)
        dn = (prevc >= x) & (clw <= x - tick)
    t_cols = np.arange(SEP + 1, RTH_HI - a)
    cs = np.cumsum(contact, axis=1)
    fresh = (cs[:, t_cols - 1] - cs[:, t_cols - SEP - 1]) == 0
    prev = clf[a + t_cols - 1][None, :]
    above, below = prev > x + tick, prev < x - tick
    touch = contact[:, t_cols] & fresh & (above | below)
    li, ki = np.nonzero(touch)
    tmin = (a + t_cols[ki]).astype(np.int64)
    side = np.where(above[li, ki], 1, -1).astype(np.int64)
    lev = x[li, 0]
    bounce = np.stack(
        [np.where(side > 0, clf[tmin + h] >= lev, clf[tmin + h] <= lev) for h in H_L1], axis=1
    ).reshape(len(li), len(H_L1))
    cross = up | dn
    ccs = np.cumsum(cross, axis=1)
    cfresh = (ccs[:, t_cols - 1] - ccs[:, t_cols - SEP - 1]) == 0
    cev = cross[:, t_cols] & cfresh
    cli, cki = np.nonzero(cev)
    cmin = (a + t_cols[cki]).astype(np.int64)
    cdir = np.where(up[cli, t_cols[cki]], 1, -1).astype(np.int64)
    base = cl[cmin]
    move = np.stack([cdir * (clf[cmin + h] - base) for h in H_L2], axis=1).reshape(
        len(cli), len(H_L2)
    )
    return LevelEvents(
        t_lev=li.astype(np.int64),
        t_min=tmin,
        t_side=side,
        t_bounce=bounce,
        c_lev=cli.astype(np.int64),
        c_min=cmin,
        c_dir=cdir,
        c_move=move,
    )


def hour_bucket(minute: IntArray) -> IntArray:
    """New York hour minus 8 (08:20-08:59 -> 0, ..., 14:xx -> 6)."""
    return ((minute + 18 * 60) // 60 % 24 - 8).astype(np.int64)


N_HOUR: Final = 7
# control metrics per (session, variant, hour): touches, bounces at H_L1, crossings,
# signed moves at H_L2 (bp), absolute moves at H_L2 (bp)
CM_T: Final = 0
CM_B: Final = 1
CM_C: Final = CM_B + len(H_L1)
CM_M: Final = CM_C + 1
CM_A: Final = CM_M + len(H_L2)
N_CM: Final = CM_A + len(H_L2)


@dataclass(frozen=True, slots=True, kw_only=True)
class LevelData:
    """L1/L2 events of one root: real events (event rows) and control aggregates."""

    root: str
    touches: pd.DataFrame
    crossings: pd.DataFrame
    ctrl_hour: FloatArray  # (session, 2 variants [all, quiet], hour, N_CM)
    ctrl_off: IntArray  # per session: first row in ctrl_lev
    ctrl_n: IntArray  # per session: number of control levels
    ctrl_lev: FloatArray  # (rows, 2 variants, N_CM) per control level
    k_real: pd.DataFrame  # per session: number of real levels by type (placebo set sizes)
    sessions: IntArray  # sessions with a band (the L1/L2 sample)


def _bp(move: FloatArray, price: FloatArray, duration: float) -> FloatArray:
    return np.asarray(move / price * 1e4 / duration, dtype=float)


def _ctrl_rows(ev: LevelEvents, n_lev: int, cl: FloatArray, q: BoolArray, dur: float) -> FloatArray:
    """Control metrics per level (n_lev, 2, N_CM) and their per-hour sums are built from these."""
    out = np.zeros((n_lev, 2, N_CM))
    tq = q[ev.t_min]
    cq = q[ev.c_min]
    mbp = _bp(ev.c_move, cl[ev.c_min][:, None], dur)
    for v, mask_t, mask_c in ((0, np.ones_like(tq), np.ones_like(cq)), (1, tq, cq)):
        li, lc = ev.t_lev[mask_t], ev.c_lev[mask_c]
        out[:, v, CM_T] = np.bincount(li, minlength=n_lev)
        for k in range(len(H_L1)):
            out[:, v, CM_B + k] = np.bincount(li, weights=ev.t_bounce[mask_t, k], minlength=n_lev)
        out[:, v, CM_C] = np.bincount(lc, minlength=n_lev)
        for k in range(len(H_L2)):
            m = mbp[mask_c, k]
            out[:, v, CM_M + k] = np.bincount(lc, weights=m, minlength=n_lev)
            out[:, v, CM_A + k] = np.bincount(lc, weights=np.abs(m), minlength=n_lev)
    return out


def _ctrl_hours(ev: LevelEvents, cl: FloatArray, q: BoolArray, dur: float) -> FloatArray:
    out = np.zeros((2, N_HOUR, N_CM))
    th, ch = hour_bucket(ev.t_min), hour_bucket(ev.c_min)
    tq, cq = q[ev.t_min], q[ev.c_min]
    mbp = _bp(ev.c_move, cl[ev.c_min][:, None], dur)
    for v, mask_t, mask_c in ((0, np.ones_like(tq), np.ones_like(cq)), (1, tq, cq)):
        hh, hc = th[mask_t], ch[mask_c]
        out[v, :, CM_T] = np.bincount(hh, minlength=N_HOUR)
        for k in range(len(H_L1)):
            out[v, :, CM_B + k] = np.bincount(hh, weights=ev.t_bounce[mask_t, k], minlength=N_HOUR)
        out[v, :, CM_C] = np.bincount(hc, minlength=N_HOUR)
        for k in range(len(H_L2)):
            m = mbp[mask_c, k]
            out[v, :, CM_M + k] = np.bincount(hc, weights=m, minlength=N_HOUR)
            out[v, :, CM_A + k] = np.bincount(hc, weights=np.abs(m), minlength=N_HOUR)
    return out


def real_levels(lv: pd.Series, grid: float) -> tuple[FloatArray, list[str], FloatArray]:
    """Real levels of one session: prices, types and the 'whole number' flag (round only)."""
    prices: list[float] = []
    types: list[str] = []
    for name in NAMED:
        v = float(lv[name])
        if math.isfinite(v):
            prices.append(v)
            types.append(name)
    rl = round_levels(float(lv["p_ref"]), float(lv["band"]), grid)
    prices.extend(rl.tolist())
    types.extend(["round"] * len(rl))
    p = np.asarray(prices, dtype=float)
    whole = np.asarray(
        [t == "round" and float(v).is_integer() for t, v in zip(types, p, strict=True)]
    )
    return p, types, whole.astype(float)


def extract_levels(g: Grid, lvl: pd.DataFrame) -> LevelData:
    """L1/L2 events of every regular session with a band (real and control levels)."""
    grid, dur = GRID[g.root], DURATION[g.root]
    t_rows: list[pd.DataFrame] = []
    c_rows: list[pd.DataFrame] = []
    ctrl_hour = np.zeros((len(g.days), 2, N_HOUR, N_CM))
    lev_parts: list[FloatArray] = []
    off = np.zeros(len(g.days), dtype=np.int64)
    cnt = np.zeros(len(g.days), dtype=np.int64)
    k_real: dict[str, list[int]] = {t: [] for t in L_TYPES}
    sessions: list[int] = []
    pos = 0
    for s in range(len(g.days)):
        row = lvl.iloc[s]
        if not (g.regular[s] and math.isfinite(row["band"]) and math.isfinite(row["p_ref"])):
            off[s] = pos
            for t in L_TYPES:
                k_real[t].append(0)
            continue
        sessions.append(s)
        lo, hi, cl, clf, q = g.lo[s], g.h[s], g.c[s], g.cf[s], g.quiet[s]
        prices, types, whole = real_levels(row, grid)
        ev = level_events(lo, hi, cl, clf, prices, tick=g.tick)
        in_band = np.abs(prices - row["p_ref"]) <= row["band"]
        t_rows.append(
            pd.DataFrame(
                {
                    "sess": s,
                    "type": np.asarray(types, dtype=object)[ev.t_lev],
                    "whole": whole[ev.t_lev] > 0,
                    "in_band": in_band[ev.t_lev],
                    "minute": ev.t_min,
                    "side": ev.t_side,
                    **{f"b{h}": ev.t_bounce[:, k] for k, h in enumerate(H_L1)},
                    "quiet": q[ev.t_min],
                }
            )
        )
        mbp = _bp(ev.c_move, cl[ev.c_min][:, None], dur)
        c_rows.append(
            pd.DataFrame(
                {
                    "sess": s,
                    "type": np.asarray(types, dtype=object)[ev.c_lev],
                    "whole": whole[ev.c_lev] > 0,
                    "in_band": in_band[ev.c_lev],
                    "minute": ev.c_min,
                    "dir": ev.c_dir,
                    **{f"m{h}": mbp[:, k] for k, h in enumerate(H_L2)},
                    "quiet": q[ev.c_min],
                }
            )
        )
        named = [float(row[n]) for n in NAMED]
        ctrl = arbitrary_levels(float(row["p_ref"]), float(row["band"]), g.tick, grid, named)
        cev = level_events(lo, hi, cl, clf, ctrl, tick=g.tick)
        lev_parts.append(_ctrl_rows(cev, len(ctrl), cl, q, dur))
        ctrl_hour[s] = _ctrl_hours(cev, cl, q, dur)
        off[s], cnt[s] = pos, len(ctrl)
        pos += len(ctrl)
        tt = np.asarray(types, dtype=object)
        for t in NAMED:
            k_real[t].append(int((tt == t).sum()))
        is_round = tt == "round"
        k_real["round"].append(int(is_round.sum()))
        k_real["round_whole"].append(int((is_round & (whole > 0)).sum()))
        k_real["round_frac"].append(int((is_round & (whole == 0)).sum()))
    return LevelData(
        root=g.root,
        touches=pd.concat(t_rows, ignore_index=True),
        crossings=pd.concat(c_rows, ignore_index=True),
        ctrl_hour=ctrl_hour,
        ctrl_off=off,
        ctrl_n=cnt,
        ctrl_lev=np.concatenate(lev_parts, axis=0),
        k_real=pd.DataFrame(k_real),
        sessions=np.asarray(sessions, dtype=np.int64),
    )


# =============================================================================================
# L1 / L2 statistics (R8-R10)
# =============================================================================================


def select_type(df: pd.DataFrame, ltype: str) -> pd.DataFrame:
    """Rows of one level type (round_whole / round_frac are subsets of round)."""
    match ltype:
        case "round_whole":
            return df.loc[(df["type"] == "round") & df["whole"]]
        case "round_frac":
            return df.loc[(df["type"] == "round") & ~df["whole"]]
        case _:
            return df.loc[df["type"] == ltype]


def window_sessions(days: Sequence[date], window: tuple[date, date]) -> BoolArray:
    """Per session position: inside the window."""
    return np.asarray([window[0] <= d <= window[1] for d in days], dtype=bool)


def nw_t_lag(x: FloatArray, lag: int) -> float:
    """Newey-West t of the mean with a fixed lag (NaN under 6 values)."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) < 6:
        return math.nan
    return tastats.nw_t(v, lag)


def placebo_sets(
    ld: LevelData, sess: IntArray, k: IntArray, cols: Sequence[int], *, var: int, seed: int
) -> FloatArray:
    """Sums of control metrics over random level sets (N_PLACEBO, len(cols)) (R8).

    Each set draws, per session, ``k`` levels uniformly (with replacement) from that session's
    control levels.
    """
    use = (k > 0) & (ld.ctrl_n[sess] > 0)
    sess, k = sess[use], k[use]
    out = np.zeros((N_PLACEBO, len(cols)))
    if not len(sess):
        return out
    rng = np.random.default_rng(seed)
    kmax = int(k.max())
    vals = ld.ctrl_lev[:, var, :][:, list(cols)]
    chunk = 400
    for a in range(0, len(sess), chunk):
        ss, kk = sess[a : a + chunk], k[a : a + chunk]
        u = rng.random((len(ss), kmax, N_PLACEBO), dtype=np.float32)
        idx = ld.ctrl_off[ss][:, None, None] + (u * ld.ctrl_n[ss][:, None, None]).astype(np.int64)
        idx = np.minimum(idx, (ld.ctrl_off[ss] + ld.ctrl_n[ss] - 1)[:, None, None])
        mask = (np.arange(kmax)[None, :, None] < kk[:, None, None]).astype(float)
        for j in range(len(cols)):
            out[:, j] += (vals[idx, j] * mask).sum(axis=(0, 1))
    return out


def weighted_ctrl(ld: LevelData, sess: IntArray, k: IntArray, var: int) -> FloatArray:
    """Control sums per (session, hour, metric) weighted to the random-set expectation (R8).

    A random set draws ``k`` of the session's ``n`` control levels, so the expected contribution
    of a session is ``k / n`` times its exhaustive sums; without the weight, sessions with wide
    bands (many control levels) would dominate the control rate.
    """
    n = ld.ctrl_n[sess].astype(float)
    w = np.where(n > 0, k / np.where(n > 0, n, 1.0), 0.0)
    return np.asarray(ld.ctrl_hour[sess, var] * w[:, None, None], dtype=float)


def _months(days: Sequence[date], sess: IntArray) -> npt.NDArray[np.int64]:
    return np.asarray([days[s].year * 100 + days[s].month for s in sess], dtype=np.int64)


def l1_stats(
    ld: LevelData,
    days: Sequence[date],
    ltype: str,
    window: tuple[date, date],
    *,
    var: str,
    seed: int,
) -> Json:
    """L1 statistics of one level type, window and variant (R6, R8-R10)."""
    v = 1 if var == "quiet" else 0
    inwin = window_sessions(days, window)
    t = select_type(ld.touches, ltype)
    t = t.loc[inwin[t["sess"].to_numpy()]]
    if var == "quiet":
        t = t.loc[t["quiet"]]
    k = ld.k_real[ltype].to_numpy(dtype=np.int64)
    defined = np.flatnonzero(inwin & (k > 0))
    out: Json = {"touches": len(t), "sessions_defined": len(defined)}
    if not len(t) or not len(defined):
        return out
    ch = weighted_ctrl(ld, defined, k[defined], v)  # (n, hour, N_CM)
    hours = np.bincount(hour_bucket(t["minute"].to_numpy()), minlength=N_HOUR).astype(float)
    w = hours / hours.sum()
    pl = placebo_sets(
        ld, defined, k[defined], [CM_T, *[CM_B + i for i in range(len(H_L1))]], var=v, seed=seed
    )
    months_real = _months(days, t["sess"].to_numpy())
    months_ctrl = _months(days, defined)
    for i, h in enumerate(H_L1):
        real = float(t[f"b{h}"].mean())
        c_t, c_b = ch[:, :, CM_T].sum(), ch[:, :, CM_B + i].sum()
        ctrl = float(c_b / c_t) if c_t else math.nan
        by_h = ch[:, :, CM_B + i].sum(axis=0) / np.where(
            ch[:, :, CM_T].sum(axis=0) > 0, ch[:, :, CM_T].sum(axis=0), np.nan
        )
        okh = np.isfinite(by_h) & (w > 0)
        tod = float((w[okh] * by_h[okh]).sum() / w[okh].sum()) if okh.any() else math.nan
        rates = pl[:, 1 + i] / np.where(pl[:, 0] > 0, pl[:, 0], np.nan)
        mreal = pd.Series(t[f"b{h}"].to_numpy(dtype=float)).groupby(months_real).mean()
        mct = pd.DataFrame({"m": months_ctrl, "t": ch[:, :, CM_T].sum(axis=1),
                            "b": ch[:, :, CM_B + i].sum(axis=1)}).groupby("m").sum()  # fmt: skip
        mctrl = mct["b"] / mct["t"].where(mct["t"] > 0)
        diff = (mreal - mctrl.reindex(mreal.index)).dropna()
        out[f"h{h}"] = {
            "rate_real": real,
            "rate_ctrl": ctrl,
            "excess_pp": 100 * (real - ctrl),
            "excess_tod_pp": 100 * (real - tod),
            "placebo_p": float(np.nanmean(rates >= real)),
            "placebo_mean": float(np.nanmean(rates)),
            "months": len(diff),
            "month_mean_pp": 100 * float(diff.mean()) if len(diff) else math.nan,
            "month_t": nw_t_lag(diff.to_numpy(dtype=float), MONTH_LAG),
            "months_positive": float((diff > 0).mean()) if len(diff) else math.nan,
        }
    if ltype in NAMED:
        tb = t.loc[t["in_band"]]
        out["in_band"] = {
            "touches": len(tb),
            "excess_pp_h15": 100 * (float(tb["b15"].mean()) - out["h15"]["rate_ctrl"])
            if len(tb)
            else math.nan,
        }
    out["support_share"] = float((t["side"] > 0).mean())
    return out


def l2_stats(
    ld: LevelData,
    days: Sequence[date],
    ltype: str,
    window: tuple[date, date],
    *,
    var: str,
    seed: int,
) -> Json:
    """L2 statistics of one level type, window and variant (R7-R10)."""
    v = 1 if var == "quiet" else 0
    inwin = window_sessions(days, window)
    c = select_type(ld.crossings, ltype)
    c = c.loc[inwin[c["sess"].to_numpy()]]
    if var == "quiet":
        c = c.loc[c["quiet"]]
    k = ld.k_real[ltype].to_numpy(dtype=np.int64)
    defined = np.flatnonzero(inwin & (k > 0))
    out: Json = {"crossings": len(c), "sessions_defined": len(defined)}
    if not len(c) or not len(defined):
        return out
    ch = weighted_ctrl(ld, defined, k[defined], v)
    pl = placebo_sets(
        ld, defined, k[defined], [CM_C, *[CM_M + i for i in range(len(H_L2))]], var=v, seed=seed
    )
    months_real = _months(days, c["sess"].to_numpy())
    months_ctrl = _months(days, defined)
    n_ctrl = ch[:, :, CM_C].sum()
    for i, h in enumerate(H_L2):
        col = c[f"m{h}"].to_numpy(dtype=float)
        real = float(np.nanmean(col))
        ctrl = float(ch[:, :, CM_M + i].sum() / n_ctrl) if n_ctrl else math.nan
        real_abs = float(np.nanmean(np.abs(col)))
        ctrl_abs = float(ch[:, :, CM_A + i].sum() / n_ctrl) if n_ctrl else math.nan
        sets = pl[:, 1 + i] / np.where(pl[:, 0] > 0, pl[:, 0], np.nan)
        mreal = pd.Series(col).groupby(months_real).mean()
        mct = pd.DataFrame({"m": months_ctrl, "n": ch[:, :, CM_C].sum(axis=1),
                            "s": ch[:, :, CM_M + i].sum(axis=1)}).groupby("m").sum()  # fmt: skip
        mctrl = mct["s"] / mct["n"].where(mct["n"] > 0)
        diff = (mreal - mctrl.reindex(mreal.index)).dropna()
        out[f"h{h}"] = {
            "move_real_bp": real,
            "move_ctrl_bp": ctrl,
            "excess_bp": real - ctrl,
            "abs_real_bp": real_abs,
            "abs_ctrl_bp": ctrl_abs,
            "abs_excess_bp": real_abs - ctrl_abs,
            "placebo_p": float(np.nanmean(sets >= real)),
            "months": len(diff),
            "month_t": nw_t_lag(diff.to_numpy(dtype=float), MONTH_LAG),
            "months_positive": float((diff > 0).mean()) if len(diff) else math.nan,
        }
    return out


def calm_split(
    ld: LevelData, lvl: pd.DataFrame, days: Sequence[date], ltype: str, window: tuple[date, date]
) -> Json:
    """L1 quiet excess at 15 minutes in calm and volatile sessions (R10)."""
    inwin = window_sessions(days, window)
    calm = lvl["calm"].to_numpy(dtype=float)
    t = select_type(ld.touches, ltype)
    t = t.loc[inwin[t["sess"].to_numpy()] & t["quiet"]]
    k = ld.k_real[ltype].to_numpy(dtype=np.int64)
    out: Json = {}
    for name, flag in (("calm", 1.0), ("volatile", 0.0)):
        tt = t.loc[calm[t["sess"].to_numpy()] == flag]
        sess = np.flatnonzero(inwin & (k > 0) & (calm == flag))
        ch = weighted_ctrl(ld, sess, k[sess], 1)
        ct = ch[:, :, CM_T].sum()
        ctrl = float(ch[:, :, CM_B].sum() / ct) if ct else math.nan
        real = float(tt["b15"].mean()) if len(tt) else math.nan
        out[name] = {"touches": len(tt), "excess_pp_h15": 100 * (real - ctrl)}
    return out


# =============================================================================================
# L3 bars, ATR, zigzag (R11, R14)
# =============================================================================================


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """Bars of one size in time order (session, then bar)."""

    size: int
    sess: IntArray
    end: IntArray  # minute index of the bar end (decision time tau)
    o: FloatArray
    h: FloatArray
    lo: FloatArray
    c: FloatArray
    atr_prev: FloatArray  # ATR(14) at the previous bar of the same contract run
    seg: IntArray


def _first_finite(x: FloatArray) -> FloatArray:
    fin = np.isfinite(x)
    i = np.argmax(fin, axis=-1)
    return np.take_along_axis(x, i[..., None], axis=-1)[..., 0]


def _last_finite(x: FloatArray) -> FloatArray:
    return _first_finite(x[..., ::-1])


def build_bars(g: Grid, size: int) -> Bars:
    """Bars of ``size`` minutes (R11): RTH anchored at 08:20, or all hours for 60 minutes."""
    lo_m, hi_m = (0, N_MIN) if size == 60 else (RTH_LO, RTH_HI)
    width = hi_m - lo_m
    nb = math.ceil(width / size)
    pad = nb * size - width

    def blk(a: FloatArray) -> FloatArray:
        x = a[:, lo_m:hi_m]
        if pad:
            x = np.concatenate([x, np.full((x.shape[0], pad), np.nan)], axis=1)
        return x.reshape(x.shape[0], nb, size)

    o, h, lo, c = blk(g.o), blk(g.h), blk(g.lo), blk(g.c)
    has = np.isfinite(c).any(axis=2)
    oo, cc = _first_finite(o), _last_finite(c)
    hh, ll = np.fmax.reduce(h, axis=2), np.fmin.reduce(lo, axis=2)
    end = np.minimum(lo_m + (np.arange(nb) + 1) * size, hi_m)
    sess = np.repeat(np.arange(len(g.days)), nb).reshape(len(g.days), nb)
    ends = np.broadcast_to(end, (len(g.days), nb))
    keep = has.ravel()
    s = sess.ravel()[keep].astype(np.int64)
    contract = g.contract[s]
    seg = np.concatenate([[0], np.cumsum(contract[1:] != contract[:-1])]).astype(np.int64)
    hv, lv, cv = hh.ravel()[keep], ll.ravel()[keep], cc.ravel()[keep]
    atr_prev = np.full(len(s), np.nan)
    for k in np.unique(seg):
        idx = np.flatnonzero(seg == k)
        a = indicators.atr(hv[idx], lv[idx], cv[idx], ATR_N)
        atr_prev[idx[1:]] = a[:-1]
    return Bars(
        size=size,
        sess=s,
        end=ends.ravel()[keep].astype(np.int64),
        o=oo.ravel()[keep],
        h=hv,
        lo=lv,
        c=cv,
        atr_prev=atr_prev,
        seg=seg,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Pivot:
    """A confirmed swing point."""

    kind: int  # +1 swing high, -1 swing low
    price: float
    t_pivot: int  # bar of the extreme
    t_known: int  # bar of confirmation


def zigzag(high: FloatArray, low: FloatArray, thr: FloatArray) -> list[Pivot]:
    """ATR zigzag (R14): pivots confirmed when price moves ``thr`` away from the running extreme.

    Args:
        high: bar highs of one contract run.
        low: bar lows.
        thr: threshold per bar (k x ATR at t-1); NaN means no confirmation at that bar.

    Returns:
        Pivots in confirmation order; a pivot is usable from its ``t_known`` bar on.
    """
    out: list[Pivot] = []
    if not len(high):
        return out
    mode = 0
    hi_x, hi_t, lo_x, lo_t = high[0], 0, low[0], 0
    for t in range(1, len(high)):
        th = thr[t]
        ok = math.isfinite(th)
        if mode >= 0 and ok and low[t] <= hi_x - th:
            out.append(Pivot(kind=1, price=float(hi_x), t_pivot=hi_t, t_known=t))
            mode, lo_x, lo_t = -1, low[t], t
            continue
        if mode <= 0 and ok and high[t] >= lo_x + th:
            out.append(Pivot(kind=-1, price=float(lo_x), t_pivot=lo_t, t_known=t))
            mode, hi_x, hi_t = 1, high[t], t
            continue
        if mode >= 0 and high[t] > hi_x:
            hi_x, hi_t = high[t], t
        if mode <= 0 and low[t] < lo_x:
            lo_x, lo_t = low[t], t
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Swings:
    """Per bar: the last swing high and low confirmed at or before the bar (NaN if none)."""

    sh: FloatArray
    sh_t: IntArray
    sh_id: IntArray
    sl: FloatArray
    sl_t: IntArray
    sl_id: IntArray


def swings(b: Bars) -> Swings:
    """Last confirmed swing high/low per bar, per contract run (R14)."""
    n = len(b.c)
    sh, sl = np.full(n, np.nan), np.full(n, np.nan)
    sh_t, sl_t = np.full(n, -1, dtype=np.int64), np.full(n, -1, dtype=np.int64)
    sh_id, sl_id = np.full(n, -1, dtype=np.int64), np.full(n, -1, dtype=np.int64)
    pid = 0
    for k in np.unique(b.seg):
        idx = np.flatnonzero(b.seg == k)
        piv = zigzag(b.h[idx], b.lo[idx], K_ZZ * b.atr_prev[idx])
        for p in piv:
            pid += 1
            a = idx[p.t_known]
            sel = slice(a, idx[-1] + 1)
            if p.kind > 0:
                sh[sel], sh_t[sel], sh_id[sel] = p.price, idx[p.t_pivot], pid
            else:
                sl[sel], sl_t[sel], sl_id[sel] = p.price, idx[p.t_pivot], pid
    return Swings(sh=sh, sh_t=sh_t, sh_id=sh_id, sl=sl, sl_t=sl_t, sl_id=sl_id)


# =============================================================================================
# L3 detection (R12, R13)
# =============================================================================================

SIG_COLS: Final = ("sess", "bar", "tau", "side", "close", "risk", "tgt", "ts_min", "ltype", "level")


def session_slices(b: Bars, n_sess: int) -> list[IntArray]:
    """Per session: bar indices whose close lies in RTH (08:20 < tau <= 15:00)."""
    starts = np.searchsorted(b.sess, np.arange(n_sess), side="left")
    stops = np.searchsorted(b.sess, np.arange(n_sess), side="right")
    out = []
    for a, z in zip(starts, stops, strict=True):
        idx = np.arange(a, z)
        out.append(idx[(b.end[idx] > RTH_LO) & (b.end[idx] <= RTH_HI)])
    return out


def _time_stop(b: Bars, i: int) -> int:
    j = i + TIME_STOP
    if j < len(b.sess) and b.sess[j] == b.sess[i]:
        return int(b.end[j])
    return -1


def cp21_breaks(c: FloatArray, p_ref: float, levels: Mapping[str, float], grid: float,
                tick: float) -> list[tuple[int, int, float, str]]:  # fmt: skip
    """First RTH closes beyond fresh levels in one session (R12): (bar, side, level, type)."""
    ev: list[tuple[int, int, float, str]] = []
    for name, x in levels.items():
        if not math.isfinite(x):
            continue
        if name.endswith("_high"):
            if p_ref >= x + tick:
                continue
            hit = np.flatnonzero(c >= x + tick)
            if len(hit):
                ev.append((int(hit[0]), 1, x, name))
        else:
            if p_ref <= x - tick:
                continue
            hit = np.flatnonzero(c <= x - tick)
            if len(hit):
                ev.append((int(hit[0]), -1, x, name))
    mx = np.maximum.accumulate(np.concatenate([[p_ref], c]))[:-1]
    mn = np.minimum.accumulate(np.concatenate([[p_ref], c]))[:-1]
    xu = np.floor((c - tick) / grid) * grid
    xd = np.ceil((c + tick) / grid) * grid
    ev.extend((int(i), 1, float(xu[i]), "round") for i in np.flatnonzero(xu + tick > mx))
    ev.extend((int(i), -1, float(xd[i]), "round") for i in np.flatnonzero(xd - tick < mn))
    return ev


def detect_cp21(b: Bars, g: Grid, lvl: pd.DataFrame) -> tuple[pd.DataFrame, Json]:
    """CP21 confirmations (R12) with stops and targets; also detection counts."""
    grid, tick = GRID[g.root], g.tick
    rows: list[tuple[Any, ...]] = []
    n = {"breaks": 0, "conflict": 0, "no_atr": 0, "risk_cap": 0}
    for s, idx in enumerate(session_slices(b, len(g.days))):
        if not g.regular[s] or not len(idx):
            continue
        row = lvl.iloc[s]
        c = b.c[idx]
        ev = cp21_breaks(c, float(row["p_ref"]), {k: float(row[k]) for k in NAMED}, grid, tick)
        by_bar: dict[int, list[tuple[int, float, str]]] = {}
        for i, side, x, name in ev:
            by_bar.setdefault(i, []).append((side, x, name))
        for i in sorted(by_bar):
            n["breaks"] += 1
            cand = by_bar[i]
            sides = {sd for sd, _, _ in cand}
            if len(sides) > 1:
                n["conflict"] += 1
                continue
            side = sides.pop()
            close = float(c[i])
            side_v, x, name = min(cand, key=lambda e: abs(close - e[1]))
            bi = int(idx[i])
            atr = float(b.atr_prev[bi])
            if not math.isfinite(atr):
                n["no_atr"] += 1
                continue
            stop = x - side * CP21_STOP_A * atr
            risk = side * (close - stop)
            if risk > RISK_CAP_A * atr:
                n["risk_cap"] += 1
                continue
            rows.append((s, bi, int(b.end[bi]), side_v, close, risk, CP21_TARGET_R * risk,
                         _time_stop(b, bi), name, x))  # fmt: skip
    return pd.DataFrame(rows, columns=list(SIG_COLS)), n


@dataclass(slots=True)
class Setup:
    """An armed CP22 setup (mutable while it waits for confirmation)."""

    level: float
    side: int  # fade side: -1 after a poke above, +1 after a poke below
    t_p: int
    atr: float
    ext: float
    name: str


def _pivot_pokes(b: Bars, sw: Swings, tick: float) -> dict[int, list[tuple[float, int, str]]]:
    """Bar -> [(pivot price, fade side, type)] for first pokes of the last swing pivots (R13)."""
    out: dict[int, list[tuple[float, int, str]]] = {}
    for kind, price, pid, tpiv in ((1, sw.sh, sw.sh_id, sw.sh_t), (-1, sw.sl, sw.sl_id, sw.sl_t)):
        # pivot known by bar t-1: shift one bar inside the contract run
        prev_id = np.concatenate([[-1], pid[:-1]])
        prev_p = np.concatenate([[np.nan], price[:-1]])
        prev_t = np.concatenate([[-1], tpiv[:-1]])
        same = np.concatenate([[False], b.seg[1:] == b.seg[:-1]])
        with np.errstate(invalid="ignore"):
            hit = (b.h >= prev_p + tick) if kind > 0 else (b.lo <= prev_p - tick)
        hit &= same & (prev_id >= 0)
        seen: set[int] = set()
        for i in np.flatnonzero(hit):
            p = int(prev_id[i])
            if p in seen:
                continue
            seen.add(p)
            if i - prev_t[i] >= CP22_AGE:
                name = "swing_high" if kind > 0 else "swing_low"
                out.setdefault(int(i), []).append((float(prev_p[i]), -kind, name))
    return out


def _new_pokes(h: float, lo: float, hmax: float, lmin: float, levels: Mapping[str, float],
               *, grid: float, tick: float) -> list[tuple[float, int, str]]:  # fmt: skip
    """Levels poked for the first time in the session by this bar (R13)."""
    out: list[tuple[float, int, str]] = []
    for name, x in levels.items():
        if not math.isfinite(x):
            continue
        if name.endswith("_high"):
            if hmax < x + tick <= h:
                out.append((x, -1, name))
        elif lmin > x - tick >= lo:
            out.append((x, 1, name))
    k0, k1 = math.floor((hmax - tick) / grid) + 1, math.floor((h - tick) / grid)
    out.extend((k * grid, -1, "round") for k in range(k0, k1 + 1))
    k0, k1 = math.ceil((lo + tick) / grid), math.ceil((lmin + tick) / grid) - 1
    out.extend((k * grid, 1, "round") for k in range(k0, k1 + 1))
    return out


def detect_cp22(b: Bars, g: Grid, lvl: pd.DataFrame, sw: Swings) -> tuple[pd.DataFrame, Json]:
    """CP22 confirmations (R13) with stops and targets; also setup counts."""
    grid, tick = GRID[g.root], g.tick
    piv = _pivot_pokes(b, sw, tick)
    rows: list[tuple[Any, ...]] = []
    n = {"setups": 0, "void": 0, "expired": 0, "confirmed": 0, "conflict": 0, "risk_cap": 0}
    for s, idx in enumerate(session_slices(b, len(g.days))):
        if not g.regular[s] or not len(idx):
            continue
        row = lvl.iloc[s]
        levels = {k: float(row[k]) for k in NAMED}
        hmax = lmin = float(row["p_ref"])
        armed: list[Setup] = []
        for bi in idx.tolist():
            h, lo, c = float(b.h[bi]), float(b.lo[bi]), float(b.c[bi])
            atr = float(b.atr_prev[bi])
            pokes = _new_pokes(h, lo, hmax, lmin, levels, grid=grid, tick=tick) + piv.get(bi, [])
            if math.isfinite(atr):
                for x, side, name in pokes:
                    ext = h if side < 0 else lo
                    armed.append(Setup(level=x, side=side, t_p=bi, atr=atr, ext=ext, name=name))
                    n["setups"] += 1
            conf: list[Setup] = []
            keep: list[Setup] = []
            for st in armed:
                st.ext = max(st.ext, h) if st.side < 0 else min(st.ext, lo)
                if abs(st.ext - st.level) > CP22_EXC_A * st.atr:
                    n["void"] += 1
                    continue
                back = c <= st.level - tick if st.side < 0 else c >= st.level + tick
                if back:
                    conf.append(st)
                elif bi - st.t_p < CP22_K:
                    keep.append(st)
                else:
                    n["expired"] += 1
            armed = keep
            hmax, lmin = max(hmax, h), min(lmin, lo)
            if conf:
                n["confirmed"] += 1
                sig = _cp22_signal(conf, b, sw, s=s, bi=bi, c=c, tick=tick, n=n)
                if sig is not None:
                    rows.append(sig)
    return pd.DataFrame(rows, columns=list(SIG_COLS)), n


def _cp22_signal(conf: list[Setup], b: Bars, sw: Swings, *, s: int, bi: int, c: float,
                 tick: float, n: dict[str, int]) -> tuple[Any, ...] | None:  # fmt: skip
    sides = {st.side for st in conf}
    if len(sides) > 1:
        n["conflict"] += 1
        return None
    st = min(conf, key=lambda e: abs(c - e.level))
    side = st.side
    stop = st.ext + tick if side < 0 else st.ext - tick
    risk = side * (c - stop)
    atr = float(b.atr_prev[bi])
    if not math.isfinite(atr) or risk > RISK_CAP_A * atr or risk <= 0:
        n["risk_cap"] += 1
        return None
    opp = sw.sl[bi] if side < 0 else sw.sh[bi]
    same_run = (sw.sl_t[bi] if side < 0 else sw.sh_t[bi]) >= 0
    if same_run and math.isfinite(opp) and side * (opp - c) > 0:
        tgt = side * (opp - c)
    else:
        tgt = CP22_TARGET_R * risk
    return (s, bi, int(b.end[bi]), side, c, risk, tgt, _time_stop(b, bi), st.name, st.level)


# =============================================================================================
# L3 simulation (R15-R19)
# =============================================================================================


def roll_skip(g: Grid) -> BoolArray:
    """Sessions from two sessions before a roll through the roll session (R17)."""
    skip = np.zeros(len(g.days), dtype=bool)
    for r in np.flatnonzero(g.contract[1:] != g.contract[:-1]) + 1:
        skip[max(0, r - 2) : r + 1] = True
    return skip


def exit_trade(
    g: Grid, s: int, j0: int, side: int, *, stop: float, target: float, ts: int, f: int
) -> tuple[int, float, str]:
    """Exit minute, price and reason of one trade entered at the close of minute ``j0`` (R16).

    Args:
        g: grid.
        s: session.
        j0: entry minute (filled at its close).
        side: +1 long, -1 short.
        stop: stop price.
        target: target price.
        ts: time-stop minute (fill at its close) or -1.
        f: forced-flat time (fill at the close of minute f - 1).
    """
    tick = g.tick
    timed = 0 <= ts < f
    last = ts if timed else f - 1
    seg = slice(j0 + 1, last + 1)
    hi, lo = g.h[s, seg], g.lo[s, seg]
    with np.errstate(invalid="ignore"):
        st = lo <= stop if side > 0 else hi >= stop
        tg = hi >= target + tick if side > 0 else lo <= target - tick
    i_st = int(np.argmax(st)) if st.any() else 10**9
    i_tg = int(np.argmax(tg)) if tg.any() else 10**9
    if i_st < 10**9 and i_st <= i_tg:
        j = j0 + 1 + i_st
        op = g.o[s, j]
        px = min(stop, op) - tick if side > 0 else max(stop, op) + tick
        return j, float(px), "stop"
    if i_tg < 10**9:
        return j0 + 1 + i_tg, float(target), "target"
    if timed:
        return ts, float(g.cf[s, ts]), "time"
    return f - 1, float(g.cf[s, f - 1]), "flat"


def simulate(
    sig: pd.DataFrame,
    g: Grid,
    *,
    hyp: str,
    variant: str,
    window: tuple[date, date],
    delay: int = 0,
) -> pd.DataFrame:
    """Trades of one setting (R15-R17); gross in yield bp.

    Args:
        sig: detection output.
        g: grid.
        hyp: "H1" (catalogue side) or "H2" (mirror).
        variant: "quiet" or "all".
        window: entry sessions allowed.
        delay: extra minutes before the fill (execution sensitivity).

    Returns:
        One row per trade: sess, tau, entry_min, exit_min, side, gross_bp, reason, ltype.
    """
    skip = roll_skip(g)
    inwin = window_sessions(g.days, window)
    dur = DURATION[g.root]
    rows: list[tuple[Any, ...]] = []
    busy_s, busy_until = -1, -1
    for r in sig.sort_values(["sess", "tau"], kind="stable").itertuples(index=False):
        s, tau = int(r.sess), int(r.tau)
        if not (inwin[s] and g.regular[s]) or skip[s] or not RTH_LO <= tau <= OPEN_HI:
            continue
        blocked = g.blocked[s] if variant == "quiet" else ()
        if any(lo <= tau < hi for lo, hi in blocked):
            continue
        j0 = tau + delay
        if s == busy_s and j0 <= busy_until:
            continue
        entry = float(g.cf[s, j0])
        if not math.isfinite(entry):
            continue
        side = int(r.side) if hyp == "H1" else -int(r.side)
        stop = float(r.close) - side * float(r.risk)
        target = float(r.close) + side * float(r.tgt)
        f = min([FLAT_AT, *[lo for lo, _ in blocked if lo > j0 and lo >= RTH_LO]])
        j, px, why = exit_trade(g, s, j0, side, stop=stop, target=target, ts=int(r.ts_min), f=f)
        gross = side * (px / entry - 1.0) * 1e4 / dur
        rows.append((s, tau, j0, j, side, gross, why, r.ltype))
        busy_s, busy_until = s, j
    cols = ["sess", "tau", "entry_min", "exit_min", "side", "gross_bp", "reason", "ltype"]
    return pd.DataFrame(rows, columns=cols)


def daily(trades: pd.DataFrame, g: Grid, window: tuple[date, date], cost_rt: float) -> pd.Series:
    """Daily net (gross minus ``cost_rt`` per trade) over the regular sessions of the window."""
    sess = np.flatnonzero(window_sessions(g.days, window) & g.regular)
    out = pd.Series(0.0, index=sess)
    if len(trades):
        net = (trades["gross_bp"] - cost_rt).groupby(trades["sess"]).sum()
        net = net.loc[net.index.isin(out.index)]
        out.loc[net.index] = net.to_numpy(dtype=float)
    return out


def floored_t(x: FloatArray) -> float:
    """Daily mean over max(Newey-West lag-5 SE, iid SE) (R21)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 10:
        return math.nan
    se = max(tastats.nw_se(v, tastats.NW_LAG), float(v.std(ddof=1)) / math.sqrt(len(v)))
    return float(v.mean() / se) if se > 0 else math.nan


def holm(p: Sequence[float]) -> list[float]:
    """Holm step-down adjusted p-values."""
    pv = np.asarray(p, dtype=float)
    m = len(pv)
    order = np.argsort(pv, kind="stable")
    adj = np.empty(m)
    run = 0.0
    for r, i in enumerate(order):
        run = max(run, min(1.0, (m - r) * pv[i]))
        adj[i] = run
    return adj.tolist()


def setting_stats(
    trades: pd.DataFrame, g: Grid, window: tuple[date, date], rt1: float, rt2: float
) -> Json:
    """Per-setting statistics at desk-v1 (decision) and desk-v2 (reported)."""
    d1 = daily(trades, g, window, rt1)
    d2 = daily(trades, g, window, rt2)
    dg = daily(trades, g, window, 0.0)
    n = len(trades)
    gross = trades["gross_bp"].to_numpy(dtype=float)
    days = [g.days[s] for s in d1.index]
    out: Json = {
        "trades": n,
        "sessions": len(d1),
        "trades_per_day": n / len(d1) if len(d1) else math.nan,
        "gross_bp_per_trade": float(gross.mean()) if n else math.nan,
        "gross_over_round_trip": float(gross.mean() / rt1) if n else math.nan,
        "net_bp_per_trade": float(gross.mean() - rt1) if n else math.nan,
        "net_v2_bp_per_trade": float(gross.mean() - rt2) if n else math.nan,
        "hit_rate_net": float(((gross - rt1) > 0).mean()) if n else math.nan,
        "daily_net_mean_bp": float(d1.mean()),
        "daily_net_nw_t": tastats.nw_t(d1.to_numpy()),
        "daily_net_floored_t": floored_t(d1.to_numpy()),
        "daily_gross_nw_t": tastats.nw_t(dg.to_numpy()),
        "daily_net_v2_mean_bp": float(d2.mean()),
        "daily_net_v2_nw_t": tastats.nw_t(d2.to_numpy()),
        "usd_per_day": float(d1.mean()) * 1000 * DECISION_K,
        "usd_per_day_v2": float(d2.mean()) * 1000 * DECISION_K,
        "reasons": trades["reason"].value_counts().to_dict() if n else {},
    }
    if window == WINDOWS["development"]:
        out["subperiods"] = tastats.subperiods(days, d1.to_numpy())
        out["validation_mde_daily_bp"] = tastats.validation_mde(days, d1.to_numpy())
    return out


def by_level_type(trades: pd.DataFrame, rt1: float) -> Json:
    """Gross and desk-v1 net per trade by level type (descriptive)."""
    if trades.empty:
        return {}
    grp = trades.groupby("ltype")["gross_bp"]
    return {
        str(k): {
            "trades": int(v.size),
            "gross_bp": float(v.mean()),
            "net_bp": float(v.mean() - rt1),
        }
        for k, v in grp
    }


def concentration(trades: pd.DataFrame, g: Grid, window: tuple[date, date], rt1: float) -> Json:
    """Best-day share, net without the best 1% of trades, leave-one-year-out (PROCESS 2c)."""
    d = daily(trades, g, window, rt1)
    if trades.empty:
        return {}
    net = (trades["gross_bp"] - rt1).to_numpy(dtype=float)
    top = np.sort(net)[::-1]
    cut = max(1, len(net) // 100)
    years = np.asarray([g.days[s].year for s in d.index])
    loyo = {int(y): float(d[years != y].mean()) for y in np.unique(years)}
    total = float(d.sum())
    return {
        "best_day_share": float(d.max() / total) if total > 0 else math.nan,
        "net_bp_per_trade_without_top1pct": float(top[cut:].mean()) if len(top) > cut else math.nan,
        "leave_one_year_out_min_daily_bp": min(loyo.values()),
    }


def regime_table(trades: pd.DataFrame, g: Grid, rt1: float, last: date) -> Json:
    """Daily net mean and t by regime (PROCESS 2c), up to ``last``."""
    out: Json = {}
    for name, (y0, y1) in REGIMES.items():
        w = (max(date(y0, 1, 1), WINDOWS["development"][0]), min(date(y1, 12, 31), last))
        if w[0] > w[1]:
            continue
        d = daily(trades, g, w, rt1)
        out[name] = {"daily_net_mean_bp": float(d.mean()), "t": tastats.nw_t(d.to_numpy())}
    return out


def impulse_path(sig: pd.DataFrame, g: Grid, window: tuple[date, date]) -> Json:
    """Mean move in the H1 direction around confirmations, yield bp (PROCESS 2c)."""
    lags = (-30, -15, -5, 0, 5, 15, 30, 60, 120)
    inwin = window_sessions(g.days, window)
    sel = sig.loc[inwin[sig["sess"].to_numpy()] & sig["tau"].between(RTH_LO, OPEN_HI)]
    if sel.empty:
        return {}
    s, tau = sel["sess"].to_numpy(), sel["tau"].to_numpy()
    side = sel["side"].to_numpy(dtype=float)
    base = g.cf[s, tau]
    out: Json = {"n": len(sel)}
    for k in lags:
        j = np.clip(tau + k, 0, N_MIN - 1)
        mv = side * (g.cf[s, j] / base - 1.0) * 1e4 / DURATION[g.root]
        out[str(k)] = float(np.nanmean(mv))
    return out


# =============================================================================================
# Settings, stage 1 and stage 2 (R20, R21)
# =============================================================================================


def setting_id(pattern: str, hyp: str, root: str, size: int, variant: str) -> str:
    """Candidate id, three parts (e.g. ``PAT-2/CP21-H1/zn-5m-quiet``)."""
    return f"PAT-2/{pattern}-{hyp}/{root.lower()}-{size}m-{variant}"


@dataclass(frozen=True, slots=True, kw_only=True)
class Setting:
    """One L3 setting."""

    pattern: str
    hyp: str
    size: int
    variant: str

    def cid(self, root: str) -> str:
        """Candidate id on ``root``."""
        return setting_id(self.pattern, self.hyp, root, self.size, self.variant)


SETTINGS: Final = tuple(
    Setting(pattern=p, hyp=h, size=s, variant=v)
    for p in PATTERNS
    for s in SIZES
    for v in VARIANTS
    for h in HYPS
)


@dataclass(frozen=True, slots=True, kw_only=True)
class RootL3:
    """A root's grid, levels and detections per (pattern, size)."""

    grid: Grid
    lvl: pd.DataFrame
    signals: Mapping[tuple[str, int], pd.DataFrame]
    counts: Mapping[tuple[str, int], Json]


def detect_root(g: Grid, lvl: pd.DataFrame) -> RootL3:
    """CP21 and CP22 detections on every bar size."""
    sigs: dict[tuple[str, int], pd.DataFrame] = {}
    counts: dict[tuple[str, int], Json] = {}
    for size in SIZES:
        b = build_bars(g, size)
        sw = swings(b)
        sigs["CP21", size], counts["CP21", size] = detect_cp21(b, g, lvl)
        sigs["CP22", size], counts["CP22", size] = detect_cp22(b, g, lvl, sw)
    return RootL3(grid=g, lvl=lvl, signals=sigs, counts=counts)


def run_setting(r: RootL3, st: Setting, window: tuple[date, date], delay: int = 0) -> pd.DataFrame:
    """Trades of one setting on one root and window."""
    return simulate(r.signals[st.pattern, st.size], r.grid, hyp=st.hyp, variant=st.variant,
                    window=window, delay=delay)  # fmt: skip


def stage1(r: RootL3, rt1: float, rt2: float) -> tuple[list[Json], tastats.FamilyTest]:
    """Every setting on ZN development; Romano-Wolf, SPA and BH on the desk-v1 daily net."""
    w = WINDOWS["development"]
    rows: list[Json] = []
    cols: list[FloatArray] = []
    for st in SETTINGS:
        tr = run_setting(r, st, w)
        res = setting_stats(tr, r.grid, w, rt1, rt2)
        res["by_level_type"] = by_level_type(tr, rt1)
        rows.append({"setting": st.cid(r.grid.root), **res})
        cols.append(daily(tr, r.grid, w, rt1).to_numpy(dtype=float))
    ft = tastats.family_test(np.column_stack(cols), draws=RW_DRAWS, seed=SEED)
    for i, row in enumerate(rows):
        row["rw_p"] = float(ft.rw_p[i])
        row["rw_reject"] = bool(ft.rw_reject[i])
        row["q_bh"] = float(ft.q_bh[i])
    return rows, ft


def pick_stage2(rows: Sequence[Json], ft: tastats.FamilyTest) -> list[int]:
    """Romano-Wolf rejections plus the five best by development net t (R21)."""
    t = np.asarray([r["daily_net_nw_t"] for r in rows], dtype=float)
    best = [int(i) for i in np.argsort(-np.nan_to_num(t, nan=-np.inf), kind="stable")[:TOP_N]]
    rej = [int(i) for i in np.flatnonzero(ft.rw_reject)]
    return sorted(set(best) | set(rej))


def stage2(
    roots: Mapping[str, RootL3], picks: Sequence[int], rt1: Mapping[str, float], rt2: float
) -> list[Json]:
    """Validation, recent and pooled 2019-2024 for the stage-2 settings; replication; gates."""
    zn = roots[DECIDE]
    out: list[Json] = []
    for i in picks:
        st = SETTINGS[i]
        rec: Json = {"setting": st.cid(DECIDE)}
        tr = run_setting(zn, st, (WINDOWS["development"][0], STAGE2[1]))
        for name in ("validation", "recent"):
            w = WINDOWS[name]
            sub = tr.loc[window_sessions(zn.grid.days, w)[tr["sess"].to_numpy()]]
            rec[name] = setting_stats(sub, zn.grid, w, rt1[DECIDE], rt2)
        pooled = tr.loc[window_sessions(zn.grid.days, STAGE2)[tr["sess"].to_numpy()]]
        rec["pooled_2019_2024"] = setting_stats(pooled, zn.grid, STAGE2, rt1[DECIDE], rt2)
        dev = tr.loc[window_sessions(zn.grid.days, WINDOWS["development"])[tr["sess"].to_numpy()]]
        rec["concentration_development"] = concentration(dev, zn.grid, WINDOWS["development"],
                                                         rt1[DECIDE])  # fmt: skip
        rec["concentration_2019_2024"] = concentration(pooled, zn.grid, STAGE2, rt1[DECIDE])
        rec["regimes"] = regime_table(tr, zn.grid, rt1[DECIDE], STAGE2[1])
        late = run_setting(zn, st, WINDOWS["development"], delay=st.size)
        rec["entry_one_bar_later_development"] = setting_stats(
            late, zn.grid, WINDOWS["development"], rt1[DECIDE], rt2
        )
        rep: Json = {}
        for root in ROOTS:
            if root == DECIDE:
                continue
            rr = roots[root]
            trr = run_setting(rr, st, STAGE2)
            rep[root] = {
                "pooled_2019_2024": setting_stats(trr, rr.grid, STAGE2, rt1[root], rt2),
                "development": setting_stats(
                    run_setting(rr, st, WINDOWS["development"]),
                    rr.grid,
                    WINDOWS["development"],
                    rt1[root],
                    rt2,
                ),
            }
        rec["replication"] = rep
        out.append(rec)
    p = [float(norm.sf(r["pooled_2019_2024"]["daily_net_floored_t"])) if math.isfinite(
        r["pooled_2019_2024"]["daily_net_floored_t"]) else 1.0 for r in out]  # fmt: skip
    p_gate = float(norm.sf(T_GATE))
    for r, ph in zip(out, holm(p), strict=True):
        pooled = r["pooled_2019_2024"]
        gates = {
            "pooled_mean_positive": pooled["daily_net_mean_bp"] > 0,
            "holm_p": ph,
            "holm_pass": ph <= p_gate,
            "validation_positive": r["validation"]["daily_net_mean_bp"] > 0,
            "recent_positive": r["recent"]["daily_net_mean_bp"] > 0,
            "gross_3x": bool(pooled["gross_over_round_trip"] >= GROSS_X),
            "replication_same_sign": any(
                v["pooled_2019_2024"]["daily_net_mean_bp"] > 0 for v in r["replication"].values()
            ),
        }
        gates["pass"] = all(v for k, v in gates.items() if k != "holm_p")
        r["gates"] = gates
    return out


# =============================================================================================
# Counts (before returns), outputs
# =============================================================================================


def level_counts(ld: LevelData, lvl: pd.DataFrame, days: Sequence[date]) -> Json:
    """Level availability, touches and crossings per type and window (no outcome)."""
    out: Json = {}
    for wname, w in WINDOWS.items():
        inwin = window_sessions(days, w)
        rows: Json = {"sessions_l1_l2": int(inwin[ld.sessions].sum())}
        ctrl = ld.ctrl_hour[inwin]
        rows["control"] = {
            "levels_per_session": float(ld.ctrl_n[inwin & (ld.ctrl_n > 0)].mean()),
            "touches_quiet": int(ctrl[:, 1, :, CM_T].sum()),
            "crossings_quiet": int(ctrl[:, 1, :, CM_C].sum()),
            "touches_all": int(ctrl[:, 0, :, CM_T].sum()),
            "crossings_all": int(ctrl[:, 0, :, CM_C].sum()),
        }
        for t in L_TYPES:
            k = ld.k_real[t].to_numpy()
            tt = select_type(ld.touches, t)
            tt = tt.loc[inwin[tt["sess"].to_numpy()]]
            cc = select_type(ld.crossings, t)
            cc = cc.loc[inwin[cc["sess"].to_numpy()]]
            rows[t] = {
                "sessions_with_level": int(((k > 0) & inwin).sum()),
                "levels": int(k[inwin].sum()),
                "touches_quiet": int(tt["quiet"].sum()),
                "touches_all": len(tt),
                "crossings_quiet": int(cc["quiet"].sum()),
                "crossings_all": len(cc),
            }
        out[wname] = rows
    del lvl
    return out


def l3_counts(r: RootL3) -> Json:
    """Detected and confirmed CP21/CP22 per bar size, development (before returns)."""
    w = WINDOWS["development"]
    inwin = window_sessions(r.grid.days, w)
    out: Json = {}
    for (pat, size), sig in r.signals.items():
        sel = sig.loc[inwin[sig["sess"].to_numpy()]] if len(sig) else sig
        in_hours = sel.loc[sel["tau"].between(RTH_LO, OPEN_HI)] if len(sel) else sel
        out[f"{pat}/{size}m"] = {
            "detection_counts_all_years": r.counts[pat, size],
            "confirmed_development": len(sel),
            "confirmed_development_entry_hours": len(in_hours),
            "by_level_type": sel["ltype"].value_counts().to_dict() if len(sel) else {},
            "per_day_development": len(sel) / max(1, int((inwin & r.grid.regular).sum())),
        }
    return out


def geometry_sample(r: RootL3, pattern: str, size: int, n: int, seed: int) -> list[Json]:
    """Sampled confirmations in ticks relative to the level (no raw prices)."""
    sig = r.signals[pattern, size]
    inwin = window_sessions(r.grid.days, WINDOWS["development"])
    sel = sig.loc[inwin[sig["sess"].to_numpy()] & sig["tau"].between(RTH_LO, OPEN_HI)]
    if sel.empty:
        return []
    rng = np.random.default_rng(seed)
    pick = sel.iloc[np.sort(rng.choice(len(sel), size=min(n, len(sel)), replace=False))]
    tick = r.grid.tick
    return [
        {
            "date": str(r.grid.days[int(row.sess)]),
            "tau_ny": _ny(int(row.tau)),
            "type": row.ltype,
            "side_h1": int(row.side),
            "close_vs_level_ticks": round((row.close - row.level) / tick, 2),
            "stop_vs_level_ticks": round((row.close - row.side * row.risk - row.level) / tick, 2),
            "target_vs_level_ticks": round((row.close + row.side * row.tgt - row.level) / tick, 2),
        }
        for row in pick.itertuples(index=False)
    ]


def _ny(minute: int) -> str:
    m = (minute + 18 * 60) % 1440
    return f"{m // 60:02d}:{m % 60:02d}"


def plot_geometry(r: RootL3, pattern: str, size: int, path: Path, seed: int) -> None:
    """Ten sampled confirmations: 1-minute closes in ticks from the level, stop and target."""
    import matplotlib as mpl  # noqa: PLC0415 (optional plotting dependency)

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    sig = r.signals[pattern, size]
    inwin = window_sessions(r.grid.days, WINDOWS["development"])
    sel = sig.loc[inwin[sig["sess"].to_numpy()] & sig["tau"].between(RTH_LO, OPEN_HI)]
    rng = np.random.default_rng(seed)
    pick = sel.iloc[np.sort(rng.choice(len(sel), size=min(10, len(sel)), replace=False))]
    fig, axes = plt.subplots(2, 5, figsize=(16, 6), sharey=False)
    tick = r.grid.tick
    for ax, row in zip(axes.ravel(), pick.itertuples(index=False), strict=False):
        s, tau = int(row.sess), int(row.tau)
        lo, hi = max(0, tau - 12 * size), min(N_MIN, tau + 12 * size)
        x = np.arange(lo, hi) - tau
        y = (r.grid.cf[s, lo:hi] - row.level) / tick
        ax.plot(x, y, lw=0.8, color="0.2")
        ax.axhline(0, color="tab:blue", lw=0.8, label="level")
        ax.axhline((row.close - row.side * row.risk - row.level) / tick, color="tab:red", lw=0.8,
                   ls="--", label="stop")  # fmt: skip
        ax.axhline((row.close + row.side * row.tgt - row.level) / tick, color="tab:green",
                   lw=0.8, ls="--", label="target")  # fmt: skip
        ax.axvline(0, color="0.5", lw=0.6)
        ax.set_title(f"{row.ltype}, H1 {'long' if row.side > 0 else 'short'}", fontsize=8)
        ax.tick_params(labelsize=7)
    axes[0, 0].legend(fontsize=6)
    fig.suptitle(f"{r.grid.root} {pattern} {size}m: sampled development confirmations "
                 "(x: minutes from decision, y: ticks from level)", fontsize=10)  # fmt: skip
    fig.tight_layout()
    fig.savefig(path, dpi=70)
    plt.close(fig)


def clean(x: Any) -> Any:
    """JSON-safe copy: numpy scalars to Python, NaN/inf to None."""
    if isinstance(x, dict):
        return {str(k): clean(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [clean(v) for v in x]
    if isinstance(x, np.generic):
        x = x.item()
    if isinstance(x, float) and not math.isfinite(x):
        return None
    return x


def write_json(path: Path, obj: Json) -> None:
    """Write ``obj`` as indented JSON."""
    path.write_text(json.dumps(clean(obj), indent=1, sort_keys=False) + "\n")


@dataclass(frozen=True, slots=True, kw_only=True)
class Trial:
    """One trials.jsonl row."""

    candidate_id: str
    sample: str
    metric: str
    value: float
    unit: str
    n_obs: int
    cost_id: str
    note: str


def trial_rows(trials: Iterable[Trial], code: str) -> list[Json]:
    """Rows with the shared fields; NaN values are left out (no nulls)."""
    out = []
    for t in trials:
        if not math.isfinite(t.value):
            continue
        out.append({"candidate_id": t.candidate_id, "run_id": RUN_ID, "sample": t.sample,
                    "metric": t.metric, "value": round(float(t.value), 6), "unit": t.unit,
                    "n_obs": int(t.n_obs), "cost_id": t.cost_id, "code": code, "status": "ok",
                    "note": t.note})  # fmt: skip
    return out


NOTE_L: Final = "PAT-2 L screener E; no cost (predictability)"
NOTE_3: Final = "PAT-2 L screener E; L3 rule"


def level_trials(root: str, res: Json) -> list[Trial]:
    """Trials of L1 and L2 (key metrics)."""
    out: list[Trial] = []
    for kind in ("L1", "L2"):
        for ltype, by_w in res[kind].items():
            for wname, by_v in by_w.items():
                for var, st in by_v.items():
                    var_tag = "" if var == "quiet" else "-all"
                    cid = f"PAT-2/{kind}-{ltype.replace('_', '-')}/{root.lower()}-1m{var_tag}"
                    out.extend(_level_metric_rows(kind, cid, wname, st))
    return out


def _level_metric_rows(kind: str, cid: str, wname: str, st: Json) -> list[Trial]:
    out: list[Trial] = []

    def add(metric: str, value: float | None, unit: str, n: int) -> None:
        if value is not None:
            out.append(Trial(candidate_id=cid, sample=wname, metric=metric, value=float(value),
                             unit=unit, n_obs=n, cost_id="desk-v1", note=NOTE_L))  # fmt: skip

    if kind == "L1":
        n = int(st.get("touches", 0))
        add("touches", n, "count", n)
        for h in H_L1:
            r = st.get(f"h{h}")
            if not r:
                continue
            add(f"bounce_rate_{h}m", r["rate_real"], "share", n)
            add(f"excess_bounce_{h}m", r["excess_pp"], "pp", n)
            add(f"month_t_{h}m", r["month_t"], "t", int(r["months"]))
            add(f"placebo_p_{h}m", r["placebo_p"], "p", n)
    else:
        n = int(st.get("crossings", 0))
        add("crossings", n, "count", n)
        for h in H_L2:
            r = st.get(f"h{h}")
            if not r:
                continue
            add(f"excess_move_{h}m", r["excess_bp"], "bp", n)
            if h in {H_L2[0], H_L2[-1]}:  # the rest is in results.json (trials file size)
                add(f"month_t_{h}m", r["month_t"], "t", int(r["months"]))
                add(f"placebo_p_{h}m", r["placebo_p"], "p", n)
    return out


def l3_trials(rows: Sequence[Json], sample: str) -> list[Trial]:
    """Trials of L3 settings (decision cost desk-v1, desk-v2 beside it)."""
    out: list[Trial] = []
    for r in rows:
        cid, n = r["setting"], int(r["trades"])
        v1 = (("trades", n, "count"), ("trades_per_day", r["trades_per_day"], "count"),
              ("gross_bp_per_trade", r["gross_bp_per_trade"], "bp"),
              ("gross_over_round_trip", r["gross_over_round_trip"], "ratio"),
              ("net_bp_per_trade", r["net_bp_per_trade"], "bp"),
              ("daily_net_mean_bp", r["daily_net_mean_bp"], "bp"),
              ("daily_net_nw_t", r["daily_net_nw_t"], "t"),
              ("gross_daily_nw_t", r["daily_gross_nw_t"], "t"),
              ("usd_per_day", r["usd_per_day"], "usd"))  # fmt: skip
        extra = [(k, r[k], u) for k, u in (("rw_p", "p"), ("q_bh", "q")) if k in r]
        if "daily_net_floored_t" in r and sample != "development":
            extra.append(("daily_net_floored_t", r["daily_net_floored_t"], "t"))
        for metric, value, unit in (*v1, *extra):
            out.append(Trial(candidate_id=cid, sample=sample, metric=metric,
                             value=float(value), unit=unit, n_obs=n, cost_id="desk-v1",
                             note=NOTE_3))  # fmt: skip
        for metric, key in (("net_bp_per_trade", "net_v2_bp_per_trade"),
                            ("daily_net_mean_bp", "daily_net_v2_mean_bp"),
                            ("daily_net_nw_t", "daily_net_v2_nw_t")):  # fmt: skip
            out.append(Trial(candidate_id=cid, sample=sample, metric=metric, value=float(r[key]),
                             unit="t" if metric.endswith("_t") else "bp", n_obs=n,
                             cost_id="desk-v2", note=NOTE_3))  # fmt: skip
    return out


# =============================================================================================
# Main
# =============================================================================================


def level_results(ld: LevelData, lvl: pd.DataFrame, days: Sequence[date], root_i: int) -> Json:
    """L1 and L2 statistics for every type, window and variant; Holm across types (dev)."""
    res: Json = {"L1": {}, "L2": {}, "calm_split_quiet_h15": {}}
    for ti, t in enumerate(L_TYPES):
        if int(ld.k_real[t].sum()) == 0:
            continue
        res["L1"][t], res["L2"][t], res["calm_split_quiet_h15"][t] = {}, {}, {}
        for wi, (wname, w) in enumerate(WINDOWS.items()):
            res["L1"][t][wname], res["L2"][t][wname] = {}, {}
            for vi, var in enumerate(VARIANTS):
                seed = SEED + 10_000 * root_i + 100 * ti + 10 * wi + vi
                res["L1"][t][wname][var] = l1_stats(ld, days, t, w, var=var, seed=seed)
                res["L2"][t][wname][var] = l2_stats(ld, days, t, w, var=var, seed=seed + 5)
            res["calm_split_quiet_h15"][t][wname] = calm_split(ld, lvl, days, t, w)
    res["holm_development_quiet"] = _holm_types(res)
    return res


def _holm_types(res: Json) -> Json:
    out: Json = {}
    for kind, h in (("L1", 15), ("L1", 30), ("L2", 15), ("L2", 120)):
        names, p = [], []
        for t, by_w in res[kind].items():
            if t in {"round_whole", "round_frac"}:
                continue
            st = by_w["development"]["quiet"].get(f"h{h}")
            if st and math.isfinite(st["month_t"]):
                names.append(t)
                p.append(float(norm.sf(st["month_t"])))
        out[f"{kind}_h{h}"] = dict(zip(names, holm(p), strict=True)) if p else {}
    return out


def phase_counts(
    data: Path, cal: Calendars, results: Json
) -> tuple[dict[str, Grid], dict[str, pd.DataFrame], dict[str, LevelData], dict[str, RootL3]]:
    """Phase A: grids, levels, events and detections of every root; counts and geometry only."""
    grids: dict[str, Grid] = {}
    lvls: dict[str, pd.DataFrame] = {}
    lds: dict[str, LevelData] = {}
    l3: dict[str, RootL3] = {}
    counts: Json = {}
    for root in ROOTS:
        LOG.info("%s: reading", root)
        g = build_grid(read_minutes(root, data), read_fronts(root, data), root, cal)
        assert_sealed(g.days, f"{root} grid")
        lvl = session_levels(g)
        LOG.info("%s: level events", root)
        ld = extract_levels(g, lvl)
        LOG.info("%s: detections", root)
        rl3 = detect_root(g, lvl)
        grids[root], lvls[root], lds[root], l3[root] = g, lvl, ld, rl3
        counts[root] = {
            "sessions": {
                w: int((window_sessions(g.days, WINDOWS[w]) & g.regular).sum()) for w in WINDOWS
            },
            "levels": level_counts(ld, lvl, g.days),
            "l3_detection": l3_counts(rl3),
        }
    results["counts"] = counts
    results["geometry_samples"] = {
        f"{p}/5m": geometry_sample(l3[DECIDE], p, 5, 10, SEED + i) for i, p in enumerate(PATTERNS)
    }
    for i, p in enumerate(PATTERNS):
        plot_geometry(l3[DECIDE], p, 5, OUT / f"geometry_{p.lower()}_zn_5m.png", SEED + i)
    return grids, lvls, lds, l3


def main() -> None:
    """Run the screen and write results.json, trials.jsonl and the geometry plots."""
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s")
    data = data_dir()
    config = Path(__file__).resolve().parents[4] / "configs"
    table = desk_cost.load(data / "private" / "execution_cost_desk.toml")
    v2_txt = os.environ.get(V2_ENV)
    if not v2_txt:
        msg = f"set {V2_ENV} (desk-v2 per-order cost, bp of yield)"
        raise RuntimeError(msg)
    rt2 = 2.0 * float(v2_txt)
    rt1 = {r: table[r].round_trip_bp(DECISION_K) for r in ROOTS}
    cal = load_calendars(config)
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    results: Json = {"run_id": RUN_ID, "code_sha256": code, "rulings": list(RULINGS),
                     "phase": "counts (written before any outcome statistic)"}  # fmt: skip

    # ---- phase A: data, levels, events and detections; counts only
    grids, lvls, lds, l3 = phase_counts(data, cal, results)
    write_json(OUT / "results.json", results)
    LOG.info("counts written")

    # ---- phase B: L1 / L2 (all windows; not trading rules)
    results["phase"] = "complete"
    results["levels"] = {}
    trials: list[Trial] = []
    for ri, root in enumerate(ROOTS):
        LOG.info("%s: L1/L2 statistics", root)
        res = level_results(lds[root], lvls[root], grids[root].days, ri)
        results["levels"][root] = res
        trials.extend(level_trials(root, res))

    # ---- phase C: L3 stage 1 (ZN development only)
    LOG.info("L3 stage 1")
    rows, ft = stage1(l3[DECIDE], rt1[DECIDE], rt2)
    results["l3_stage1"] = {
        "settings": rows,
        "spa_p": ft.spa_p,
        "spa_best": SETTINGS[ft.spa_best].cid(DECIDE) if ft.spa_best >= 0 else None,
        "rw_rejections": int(ft.rw_reject.sum()),
        "bh_q_le_0.10": int((ft.q_bh <= 0.10).sum()),
        "impulse_path_development": {
            f"{p}/{s}m": impulse_path(l3[DECIDE].signals[p, s], grids[DECIDE],
                                      WINDOWS["development"])
            for p in PATTERNS for s in SIZES
        },
    }  # fmt: skip
    trials.extend(l3_trials(rows, "development"))
    picks = pick_stage2(rows, ft)
    results["l3_stage2_settings"] = [SETTINGS[i].cid(DECIDE) for i in picks]
    write_json(OUT / "results.json", results)

    # ---- phase D: L3 stage 2 (2019-2024 read once, stage-2 settings only)
    LOG.info("L3 stage 2: %s", results["l3_stage2_settings"])
    s2 = stage2(l3, picks, rt1, rt2)
    results["l3_stage2"] = s2
    for r in s2:
        for name in ("validation", "recent"):
            trials.extend(l3_trials([{"setting": r["setting"], **r[name]}], name))
    results["l3_pass"] = [r["setting"] for r in s2 if r["gates"]["pass"]]
    write_json(OUT / "results.json", results)
    rows_out = trial_rows(trials, code)
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows_out)
    LOG.info("done: %d trial rows", len(rows_out))


if __name__ == "__main__":
    main()
