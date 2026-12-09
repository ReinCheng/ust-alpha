# ruff: noqa: PLR0915
"""L0 batch 41 screen A2 (Claude): SEMI-1 (1-second drift-burst fade) and ZQZT-1 (08:30 ZT vs ZQ).

Binding: ``research/signals/L0/batch_2026-12-09_b41_closure.md`` (common rules from batch 31) and
the card text of Rank 11 and Rank 12 in ``research/ideas/gap_scan_2026-12-07/GAP_SCAN.md``. The
numbered rulings, including the drift-burst formula, are in ``REPORT.md`` and were written before
any return was computed. Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b41a2/run_b41a2.py

Reads ``data/norm/v1/ohlcv-1s`` (ZN, UB), ``data/panels/rates_1m/v1`` (ZT) and
``data/norm/v1/ohlcv-1m`` (ZQ outrights) for partition years up to 2024 only, filtered on
``session_date < 2025-01-01`` at read time. Writes ``results.json`` and ``trials.jsonl`` next to
this file: aggregates only, no price level, no trade ledger, no cost parameter.
"""

import calendar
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

from ustalpha.book.mtm_sources import DURATION as LIB_DURATION
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data.stir_strip import USD_PER_BP as STIR_USD_PER_BP
from ustalpha.eval import desk_cost

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261209"
TAG: Final = "b41a2"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)
FIRST_YEAR: Final = 2010
LAST_YEAR: Final = 2024
DECISION_K: Final = 3.0
NS: Final = 1_000_000_000
DURATION: Final[dict[str, float]] = {r: float(LIB_DURATION[r]) for r in ("ZT", "ZN", "UB")}
POINT_USD: Final[dict[str, float]] = {"ZT": 2000.0, "ZN": 1000.0, "UB": 1000.0}
FEE_USD_SIDE: Final = 1.25
ZQ_FEE_USD_RT: Final = 2.50
ZQ_USD_PER_BP: Final = float(STIR_USD_PER_BP["ZQ"])
ZQ_STRESS_TICKS: Final = 1.5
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
DQ_DAYS: Final = frozenset(
    {date(2014, 10, 3), date(2020, 2, 27), date(2020, 2, 28), date(2020, 6, 30)}
)
FILL_WAIT_S: Final = 60
# SEMI-1
HAC_LAG: Final = 30
WIN_S: Final = 900
HOLD_S: Final = 900
T_MIN: Final = 4.0
RSA_MIN: Final = 0.5
VOL_MULT: Final = 2.5
VOL_HIST: Final = 20
BLOCK_PRE_S: Final = 300
BLOCK_POST_S: Final = 1200
SUB_K: Final = 300  # ruling 12b, report-only variant
# ZQZT-1
EVT_HIST: Final = 24
ZT_STALE_S: Final = 300
ZQ_LOOKBACK_DAYS: Final = 5
MIN_POST_MEETING_DAYS: Final = 7
# gates
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
BEST_N: Final = 5
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
SEALED_MAX: list[date] = []  # latest session date returned by every loader (seal evidence)


def hms(text: str) -> int:
    """Seconds after New York midnight of ``"HH:MM"`` or ``"HH:MM:SS"``."""
    t = time.fromisoformat(text)
    return t.hour * 3600 + t.minute * 60 + t.second


LOAD0: Final = hms("08:00")
GRID0: Final = hms("08:40")
DAY_END: Final = hms("15:00")
CLOCKS: Final[IntArray] = np.arange(hms("09:00"), hms("14:30") + 1, 60, dtype=np.int64)


# ---------------------------------------------------------------------------------------------
# Dates, seal, reading
# ---------------------------------------------------------------------------------------------


def day_num(d: date) -> int:
    """Epoch day number of a date."""
    return (d - date(1970, 1, 1)).days


def num_day(n: int) -> date:
    """Date of an epoch day number."""
    return date(1970, 1, 1) + timedelta(days=int(n))


def check_seal(sess_days: npt.ArrayLike) -> None:
    """Fail if any session date loaded is on or after 2025-01-01 (ruling 11); record the latest."""
    v = np.asarray(sess_days, dtype=np.int64)
    if len(v) == 0:
        return
    last = num_day(int(v.max()))
    if last >= SEAL:
        msg = f"sealed data loaded: session {last}"
        raise AssertionError(msg)
    SEALED_MAX.append(last)


def ny_clock(ts_ns: IntArray) -> tuple[IntArray, IntArray]:
    """New York calendar day (epoch days) and seconds after midnight of UTC ns timestamps."""
    idx = pd.DatetimeIndex(np.asarray(ts_ns, dtype="datetime64[ns]")).tz_localize("UTC")
    loc = idx.tz_convert(NY).tz_localize(None)
    ns = np.asarray(loc.as_unit("ns").asi8, dtype=np.int64)
    day = ns // (86400 * NS)
    return day, (ns - day * 86400 * NS) // NS


def ny_ts(days: npt.ArrayLike, secs: npt.ArrayLike) -> IntArray:
    """UTC ns of New York wall-clock ``secs`` after midnight on epoch ``days``."""
    d = np.asarray(days, dtype=np.int64)
    s = np.broadcast_to(np.asarray(secs, dtype=np.int64), d.shape)
    naive = pd.DatetimeIndex((d * 86400 + s) * NS)
    return np.asarray(naive.tz_localize(NY).tz_convert("UTC").as_unit("ns").asi8, dtype=np.int64)


def _date32(d: date) -> pa.Scalar:
    return pa.scalar(d, pa.date32())


def read_rows(
    base: Path,
    years: Iterable[int],
    columns: Sequence[str],
    *,
    ts_col: str = "ts_event",
    ids: Sequence[int] | None = None,
    sessions: Sequence[date] | None = None,
) -> pd.DataFrame:
    """Rows of the year partitions under ``base`` (years <= 2024), session date sealed at read.

    Adds ``sess`` (epoch day of ``session_date``) and ``ts`` (UTC ns); records the seal.
    """
    files: list[str] = []
    for y in sorted(set(years)):
        if y > LAST_YEAR:
            msg = f"year {y} is sealed"
            raise AssertionError(msg)
        files.extend(str(p) for p in sorted((base / f"year={y}").glob("*.parquet")))
    if not files:
        return pd.DataFrame(columns=[*columns, "sess", "ts"])
    sd = ds.field("session_date")
    flt = sd < _date32(SEAL)
    if ids is not None:
        flt &= ds.field("instrument_id").isin(pa.array(list(ids), pa.uint32()))
    if sessions is not None:
        flt &= sd.isin(pa.array(sorted(set(sessions)), pa.date32()))
    cols = list(dict.fromkeys([*columns, ts_col, "session_date", "instrument_id"]))
    tab = ds.dataset(files, format="parquet").to_table(columns=cols, filter=flt)
    sess = np.asarray(pc.cast(tab["session_date"], pa.int32()).to_numpy(), dtype=np.int64)
    check_seal(sess)
    ts = np.asarray(pc.cast(tab[ts_col], pa.int64()).to_numpy(), dtype=np.int64)
    out = pd.DataFrame({c: tab[c].to_numpy() for c in cols if c not in {ts_col, "session_date"}})
    out["sess"] = sess
    out["ts"] = ts
    return out


def fronts(root: str) -> pd.DataFrame:
    """Session (epoch day) -> front and second instrument id (rolls file, sealed)."""
    r = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "rolls_volume.parquet", filters=[("root", "==", root)]
    )
    r = r[r["session_date"] < pd.Timestamp(SEAL)].dropna(subset=["front_id"])
    return pd.DataFrame(
        {
            "sess": [day_num(pd.Timestamp(s).date()) for s in r["session_date"]],
            "front": r["front_id"].astype("int64").to_numpy(),
            "second": r["second_id"].fillna(-1).astype("int64").to_numpy(),
        }
    ).set_index("sess")


def instrument_table(root: str) -> pd.DataFrame:
    """Outright futures of a root: id, raw symbol, expiration, tick (``instruments.parquet``)."""
    d = pd.read_parquet(DATA_DIR / "ref" / "v1" / "instruments.parquet")
    d = d[(d["root"] == root) & (d["leg_count"] == 0) & (d["instrument_class"] == "F")]
    return d[["instrument_id", "raw_symbol", "expiration", "min_price_increment"]].reset_index(
        drop=True
    )


# ---------------------------------------------------------------------------------------------
# Generic fill on one session's bars (seconds after New York midnight)
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """One instrument's bars of one session, sorted by start (``sec`` = NY seconds of day)."""

    sec: IntArray
    op: FloatArray
    cl: FloatArray
    vol: FloatArray


def px_before(b: Bars, t: IntArray) -> tuple[FloatArray, IntArray]:
    """Close and start of the last bar starting before ``t`` (NaN, -1 where none)."""
    i = np.searchsorted(b.sec, t, side="left") - 1
    ok = i >= 0
    j = np.maximum(i, 0)
    if len(b.sec) == 0:
        return np.full(len(t), np.nan), np.full(len(t), -1, np.int64)
    return (
        np.where(ok, b.cl[j], np.nan).astype(float),
        np.where(ok, b.sec[j], -1).astype(np.int64),
    )


def fill(
    b: Bars, t_dec: IntArray, t_in: IntArray, t_out: IntArray
) -> tuple[FloatArray, IntArray, FloatArray]:
    """Entry and exit under ruling 2.

    Entry: px(E) if its bar starts at or after the decision; else the open of the first bar
    starting at or after E within 60 s; else NaN. Exit: px(X), or the entry price when the exit bar
    is not later than the entry bar.

    Returns:
        Entry price, entry bar start (-1 if none) and exit price.
    """
    n = len(b.sec)
    pb, sb = px_before(b, t_in)
    use_b = (sb >= 0) & (sb >= t_dec)
    j = np.searchsorted(b.sec, t_in, side="left")
    jj = np.minimum(j, max(n - 1, 0))
    has_a = (j < n) & ((b.sec[jj] - t_in) <= FILL_WAIT_S) if n else np.zeros(len(t_in), bool)
    use_a = ~use_b & has_a
    p_in = np.where(use_b, pb, np.where(use_a, b.op[jj] if n else np.nan, np.nan))
    s_in = np.where(use_b, sb, np.where(use_a, b.sec[jj] if n else -1, -1)).astype(np.int64)
    px_x, sx = px_before(b, t_out)
    p_out = np.where((sx > s_in) & np.isfinite(px_x), px_x, p_in)
    return np.asarray(p_in, dtype=float), s_in, np.asarray(p_out, dtype=float)


# ---------------------------------------------------------------------------------------------
# SEMI-1 features (rulings 12-14)
# ---------------------------------------------------------------------------------------------


def dense_second_grid(
    b: Bars, start: int = GRID0, end: int = DAY_END
) -> tuple[FloatArray, FloatArray]:
    """Last-trade price at the end of each second in [start, end) and that second's volume.

    The price is NaN before the first trade at or after ``start`` (bars before ``start`` are not
    used on the grid).
    """
    n = end - start
    px = np.full(n, np.nan)
    vol = np.zeros(n)
    m = (b.sec >= start) & (b.sec < end)
    k = b.sec[m] - start
    px[k] = b.cl[m]
    vol[k] = b.vol[m]
    idx = np.where(np.isfinite(px), np.arange(n), -1)
    np.maximum.accumulate(idx, out=idx)
    filled = np.where(idx >= 0, px[np.maximum(idx, 0)], np.nan)
    return np.asarray(filled, dtype=float), vol


@dataclass(frozen=True, slots=True, kw_only=True)
class Burst:
    """SEMI-1 features at each clock (arrays aligned with the clocks)."""

    mu: FloatArray
    sigma2: FloatArray
    tdb: FloatArray
    rsa: FloatArray
    v15: FloatArray


def burst_features(
    px: FloatArray,
    vol: FloatArray,
    clocks: IntArray,
    *,
    start: int = GRID0,
    lag: int = HAC_LAG,
    win: int = WIN_S,
) -> Burst:
    """Drift-burst t, semivariance asymmetry and 15-minute volume at each clock (rulings 12-14).

    ``px[k]`` is the last-trade price at the end of second ``start + k``. For clock t the window is
    the 900 one-second returns of seconds t-900..t-1, i.e. only bars starting before t.
    """
    lp = np.log(px)
    r = np.zeros(len(px))
    r[1:] = np.diff(lp)
    r = np.where(np.isfinite(r), r, 0.0)
    k = np.asarray(clocks - start, dtype=np.int64)
    lo = k - win
    if (lo < 0).any() or (k > len(px)).any():
        msg = "clock window outside the grid"
        raise ValueError(msg)

    def wsum(x: FloatArray, a: IntArray, b: IntArray) -> FloatArray:
        c = np.concatenate([[0.0], np.cumsum(x)])
        return np.asarray(c[b] - c[a], dtype=float)

    mu = wsum(r, lo, k)
    r2 = r * r
    g0 = wsum(r2, lo, k)
    sig2 = g0.copy()
    for ell in range(1, lag + 1):
        p = r[ell:] * r[:-ell]  # p[j] pairs seconds j+ell and j
        gl = wsum(p, lo, np.maximum(k - ell, lo))
        sig2 += 2.0 * (1.0 - ell / (lag + 1)) * gl
    rp = wsum(np.where(r > 0, r2, 0.0), lo, k)
    rm = wsum(np.where(r < 0, r2, 0.0), lo, k)
    with np.errstate(invalid="ignore", divide="ignore"):
        tdb = np.where(sig2 > 0, mu / np.sqrt(np.where(sig2 > 0, sig2, 1.0)), np.nan)
        rsa = np.where(rp + rm > 0, (rp - rm) / np.where(rp + rm > 0, rp + rm, 1.0), np.nan)
    return Burst(mu=mu, sigma2=sig2, tdb=tdb, rsa=rsa, v15=wsum(vol, lo, k))


def subsampled_features(
    px: FloatArray,
    vol: FloatArray,
    clocks: IntArray,
    *,
    start: int = GRID0,
    k: int = SUB_K,
    win: int = WIN_S,
) -> Burst:
    """Noise-robust variant (ruling 12b): subsample-averaged k-second realized variance.

    mu_t is the 15-minute log return (as ruling 12). The k-second log returns ending at seconds
    t-901+k .. t-1 (all inside the window) give sigma2_t = (win / n_k) (1/k) sum d^2 and the
    semivariances RS+ and RS-.
    """
    lp = np.log(px)
    kk = np.asarray(clocks - start, dtype=np.int64)
    if (kk - win - 1 < 0).any() or (kk > len(px)).any():
        msg = "clock window outside the grid"
        raise ValueError(msg)
    d = np.full(len(lp), np.nan)
    d[k:] = lp[k:] - lp[:-k]  # d[s]: return over seconds s-k+1 .. s
    d = np.where(np.isfinite(d), d, 0.0)
    r1 = np.zeros(len(lp))
    r1[1:] = np.diff(lp)
    r1 = np.where(np.isfinite(r1), r1, 0.0)

    def wsum(x: FloatArray, a: IntArray, b: IntArray) -> FloatArray:
        c = np.concatenate([[0.0], np.cumsum(x)])
        return np.asarray(c[b] - c[a], dtype=float)

    a = kk - win + k - 1
    n_k = win - k + 1
    d2 = d * d
    sig2 = wsum(d2, a, kk) / k * (win / n_k)
    mu = wsum(r1, kk - win, kk)
    rp = wsum(np.where(d > 0, d2, 0.0), a, kk)
    rm = wsum(np.where(d < 0, d2, 0.0), a, kk)
    with np.errstate(invalid="ignore", divide="ignore"):
        tdb = np.where(sig2 > 0, mu / np.sqrt(np.where(sig2 > 0, sig2, 1.0)), np.nan)
        rsa = np.where(rp + rm > 0, (rp - rm) / np.where(rp + rm > 0, rp + rm, 1.0), np.nan)
    return Burst(mu=mu, sigma2=sig2, tdb=tdb, rsa=rsa, v15=wsum(vol, kk - win, kk))


def eligible_clocks(clocks: IntArray, events: Iterable[int]) -> BoolArray:
    """Clocks whose look-back and hold [t-15m, t+15m] avoid every [E-5m, E+20m) block (16)."""
    ok = np.ones(len(clocks), dtype=bool)
    for e in events:
        hit = (clocks - WIN_S < e + BLOCK_POST_S) & (clocks + HOLD_S >= e - BLOCK_PRE_S)
        ok &= ~hit
    return ok


def trailing_median(vals: FloatArray, hist_ok: BoolArray, n: int = VOL_HIST) -> FloatArray:
    """Row-wise median over the previous ``n`` history rows (strictly before; NaN if fewer)."""
    out = np.full(vals.shape, np.nan)
    hist_idx = np.flatnonzero(hist_ok)
    for i in range(vals.shape[0]):
        prev = hist_idx[hist_idx < i]
        if len(prev) >= n:
            out[i] = np.median(vals[prev[-n:]], axis=0)
    return out


def semi_triggers(
    burst: Burst, med: FloatArray, elig: BoolArray, entry_ok: BoolArray, clocks: IntArray
) -> list[int]:
    """Clock indices that open a trade, one position at a time (rulings 17-18)."""
    fire = (
        elig
        & entry_ok
        & np.isfinite(burst.tdb)
        & (np.abs(burst.tdb) > T_MIN)
        & np.isfinite(burst.rsa)
        & (np.abs(burst.rsa) > RSA_MIN)
        & np.isfinite(med)
        & (burst.v15 > VOL_MULT * med)
        & (burst.mu != 0)
    )
    out: list[int] = []
    free_at = -1
    for i in np.flatnonzero(fire).tolist():
        if clocks[i] >= free_at:
            out.append(i)
            free_at = int(clocks[i]) + HOLD_S
    return out


# ---------------------------------------------------------------------------------------------
# Calendars
# ---------------------------------------------------------------------------------------------


def _hm(text: str) -> int:
    s = str(text).strip()
    if s.endswith(("AM", "PM")):
        hh, rest = s.split(":")
        mm, ap = rest.split()
        h = int(hh) % 12 + (12 if ap == "PM" else 0)
        return h * 3600 + int(mm) * 60
    return hms(s)


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Calendars cut at 2024-12-31."""

    fomc_all: frozenset[date]
    fomc_sched: tuple[date, ...]
    minutes: frozenset[date]
    auctions: Mapping[date, tuple[int, ...]]
    bls: tuple[date, ...]


def load_calendars() -> Calendars:
    """Read the calendars named in the cards (rulings 16, 19, 21)."""
    cal = REPO_ROOT / "configs" / "calendars"
    fe = pd.read_csv(cal / "fomc_events.csv", parse_dates=["date"])
    fe = fe[fe["date"] < pd.Timestamp(SEAL)]
    fd = pd.read_csv(cal / "fomc_dates.csv", parse_dates=["date"])
    fd = fd[(fd["date"] < pd.Timestamp(SEAL)) & (fd["kind"] == "minutes")]
    au = pd.read_csv(cal / "treasury_auctions_notes_bonds.csv", parse_dates=["auction_date"])
    au = au[(au["auction_date"] < pd.Timestamp(SEAL)) & au["closing_time_comp"].notna()]
    auctions: dict[date, list[int]] = {}
    for d, t in zip(au["auction_date"], au["closing_time_comp"], strict=True):
        auctions.setdefault(d.date(), []).append(_hm(t))
    ev = pd.read_csv(REPO_ROOT / "configs" / "events" / "us_bls_0830_2009_2026.csv")
    ev = ev[ev["name"].str.contains("Consumer Price Index|Employment Situation", regex=True)]
    ev_d = pd.to_datetime(ev["date"])
    ev_d = ev_d[(ev_d >= pd.Timestamp(FIRST_YEAR, 1, 1)) & (ev_d < pd.Timestamp(SEAL))]
    bls = tuple(sorted({d.date() for d in ev_d} - DQ_DAYS))
    return Calendars(
        fomc_all=frozenset(d.date() for d in fe["date"]),
        fomc_sched=tuple(sorted(d.date() for d in fe.loc[fe["scheduled"] == 1, "date"])),
        minutes=frozenset(d.date() for d in fd["date"]),
        auctions={k: tuple(sorted(v)) for k, v in auctions.items()},
        bls=bls,
    )


def session_events(d: date, cal: Calendars) -> list[int]:
    """Blocked event times of a session (ruling 16), seconds after New York midnight."""
    ev = [hms("08:30"), hms("10:00"), *cal.auctions.get(d, ())]
    if d in cal.minutes:
        ev.append(hms("14:00"))
    return ev


# ---------------------------------------------------------------------------------------------
# SEMI-1 per root
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SemiOut:
    """SEMI-1 trades and per-session info of one root."""

    trades: pd.DataFrame  # sess, side, gross, cost, stress
    trades_sub: pd.DataFrame  # ruling 12b variant
    sessions: IntArray  # root sessions (ruling 15) not excluded whole
    px1500: pd.DataFrame  # sess, iid, px (front and second contract, last trade before 15:00)
    all_sessions: IntArray  # root sessions before whole-day exclusions
    info: dict[str, Any]


def stress_bp(px: FloatArray, tick: FloatArray, root: str) -> FloatArray:
    """One tick per side plus USD 1.25 per contract per side, round trip, bp of yield (5)."""
    tick_bp = 2.0 * tick / px * 1e4 / DURATION[root]
    fee_bp = 2.0 * FEE_USD_SIDE / (px * POINT_USD[root] * DURATION[root] * 1e-4)
    return np.asarray(tick_bp + fee_bp, dtype=float)


def ybp(p1: FloatArray, p0: FloatArray, root: str) -> FloatArray:
    """Long-price return in bp of yield: 1e4 (p1/p0 - 1) / D."""
    return np.asarray((p1 / p0 - 1.0) * 1e4 / DURATION[root], dtype=float)


def semi_root(root: str, cal: Calendars, rt_bp: float, ticks: Mapping[int, float]) -> SemiOut:
    """Every SEMI-1 trade of one root, 2010-2024."""
    fr = fronts(root)
    base = DATA_DIR / "norm" / "v1" / "ohlcv-1s" / f"root={root}"
    sess_l: list[int] = []
    feats: list[Burst] = []
    feats_sub: list[Burst] = []
    fills: list[tuple[FloatArray, IntArray, FloatArray, FloatArray]] = []
    p15: list[pd.DataFrame] = []
    for y in range(FIRST_YEAR, LAST_YEAR + 1):
        df = read_rows(
            base,
            [y, y + 1] if y < LAST_YEAR else [y],
            ["open", "close", "volume"],
        )
        df = df[(df["sess"] >= day_num(date(y, 1, 1))) & (df["sess"] <= day_num(date(y, 12, 31)))]
        if df.empty:
            continue
        nyd, sec = ny_clock(df["ts"].to_numpy())
        keep = (nyd == df["sess"].to_numpy()) & (sec >= LOAD0) & (sec < DAY_END)
        df = df.loc[keep].assign(sec=sec[keep])
        f = fr.reindex(df["sess"].to_numpy())
        iid = df["instrument_id"].to_numpy().astype(np.int64)
        is_front = iid == f["front"].to_numpy()
        is_second = iid == f["second"].to_numpy()
        # last trade before 15:00 within 300 s, front and second contract (EOM proxy)
        late = (is_front | is_second) & (df["sec"].to_numpy() >= DAY_END - 300)
        p15.append(
            df.loc[late]
            .sort_values(["sess", "instrument_id", "ts"])
            .groupby(["sess", "instrument_id"])["close"]
            .last()
            .rename("px")
            .reset_index()
            .rename(columns={"instrument_id": "iid"})
        )
        fd = df.loc[is_front].sort_values(["sess", "ts"])
        s_arr = fd["sess"].to_numpy()
        bounds = np.flatnonzero(np.diff(s_arr)) + 1
        starts = np.concatenate([[0], bounds])
        ends = np.concatenate([bounds, [len(s_arr)]])
        secs = fd["sec"].to_numpy().astype(np.int64)
        ops = fd["open"].to_numpy().astype(float)
        cls = fd["close"].to_numpy().astype(float)
        vols = fd["volume"].to_numpy().astype(float)
        for a, b in zip(starts.tolist(), ends.tolist(), strict=True):
            if b - a < 2:
                continue
            sv = secs[a:b]
            if not ((sv < hms("09:00")).any() and (sv >= hms("14:45")).any()):
                continue
            bars = Bars(sec=sv, op=ops[a:b], cl=cls[a:b], vol=vols[a:b])
            px, vol = dense_second_grid(bars)
            feats.append(burst_features(px, vol, CLOCKS))
            feats_sub.append(subsampled_features(px, vol, CLOCKS))
            p_in, s_in, p_out = fill(bars, CLOCKS, CLOCKS + 1, CLOCKS + HOLD_S)
            tick = ticks.get(int(fd["instrument_id"].iloc[a]), math.nan)
            fills.append((p_in, s_in, p_out, np.full(len(CLOCKS), tick)))
            sess_l.append(int(s_arr[a]))
    all_days = np.asarray(sess_l, dtype=np.int64)
    whole_out = {day_num(d) for d in cal.fomc_all | DQ_DAYS}
    hist_ok = np.array([d not in whole_out for d in all_days.tolist()], dtype=bool)
    v15 = np.vstack([f.v15 for f in feats])
    med = trailing_median(v15, hist_ok)
    lo = day_num(WINDOWS["development"][0])
    trades_by: dict[str, pd.DataFrame] = {}
    info: dict[str, Any] = {
        "sessions_loaded": len(all_days),
        "sessions_excluded_whole": int((~hist_ok).sum()),
    }
    for variant, fl in (("ruled", feats), ("sub300", feats_sub)):
        rows: list[tuple[int, float, float, float, float]] = []
        n_disagree = 0
        n_t4 = 0
        n_clocks = 0
        t_max = 0.0
        for i, d in enumerate(all_days.tolist()):
            if not hist_ok[i] or d < lo:
                continue
            elig = eligible_clocks(CLOCKS, session_events(num_day(d), cal))
            p_in, _, p_out, tk = fills[i]
            bu = fl[i]
            at = np.abs(bu.tdb[elig])
            n_clocks += int(elig.sum())
            n_t4 += int(np.sum(at > T_MIN))
            if np.isfinite(at).any():
                t_max = max(t_max, float(np.nanmax(at)))
            trig = semi_triggers(bu, med[i], elig, np.isfinite(p_in), CLOCKS)
            for k in trig:
                side = -float(np.sign(bu.mu[k]))
                n_disagree += int(np.sign(bu.rsa[k]) != np.sign(bu.tdb[k]))
                g = side * float(ybp(p_out[k : k + 1], p_in[k : k + 1], root)[0])
                st = float(stress_bp(p_in[k : k + 1], tk[k : k + 1], root)[0])
                rows.append((d, side, g, rt_bp, st))
        trades_by[variant] = pd.DataFrame(rows, columns=["sess", "side", "gross", "cost", "stress"])
        info[variant] = {
            "eligible_clocks": n_clocks,
            "clocks_abs_t_gt_4": n_t4,
            "max_abs_t": round(t_max, 3),
            "trades": len(rows),
            "rsasym_sign_disagree": n_disagree,
        }
    return SemiOut(
        trades=trades_by["ruled"],
        trades_sub=trades_by["sub300"],
        sessions=all_days[hist_ok],
        px1500=pd.concat(p15, ignore_index=True),
        all_sessions=all_days,
        info=info,
    )


# ---------------------------------------------------------------------------------------------
# ZQZT-1
# ---------------------------------------------------------------------------------------------


def zq_contract(meeting: date) -> tuple[int, int, float]:
    """Contract month (year, month) and weight w of the next meeting (ruling 21)."""
    n = calendar.monthrange(meeting.year, meeting.month)[1]
    after = n - meeting.day
    if after >= MIN_POST_MEETING_DAYS:
        return meeting.year, meeting.month, n / after
    nxt = date(meeting.year, meeting.month, 1) + timedelta(days=32)
    return nxt.year, nxt.month, 1.0


def next_meeting(d: date, sched: Sequence[date]) -> date | None:
    """First scheduled FOMC decision date on or after ``d``."""
    i = int(np.searchsorted(np.array(sched, dtype="datetime64[D]"), np.datetime64(d, "D")))
    return sched[i] if i < len(sched) else None


@dataclass(frozen=True, slots=True, kw_only=True)
class EventRow:
    """Per-event inputs (no price levels leave the run)."""

    d: date
    dzt: float
    dzq: float
    w: float
    zt_in: float
    zt_out: float
    zt_tick: float
    zq_rate_hold: float  # ZQ rate change over the hold (bp, contract's own rate), 0 if no trade
    zq_tick_bp: float


def residual_rule(dzt: FloatArray, dzq: FloatArray) -> tuple[FloatArray, FloatArray, BoolArray]:
    """Trailing no-intercept beta, residual e and the trade flag (ruling 22).

    Inputs are the valued events in date order. Returns beta, e and ``trade``.
    """
    n = len(dzt)
    beta = np.full(n, np.nan)
    e = np.full(n, np.nan)
    trade = np.zeros(n, dtype=bool)
    for i in range(n):
        if i < EVT_HIST:
            continue
        x, y = dzq[i - EVT_HIST : i], dzt[i - EVT_HIST : i]
        sxx = float(x @ x)
        beta[i] = float(x @ y) / sxx if sxx > 0 else 0.0
        e[i] = dzt[i] - beta[i] * dzq[i]
    for i in range(2 * EVT_HIST, n):
        prev = np.abs(e[i - EVT_HIST : i])  # the 24 previous residuals, each with its own beta
        trade[i] = bool(abs(e[i]) > np.median(prev) and dzq[i] != 0)
    return beta, e, trade


def zqzt(cal: Calendars, rt_zt: float, zt_ticks: Mapping[int, float]) -> dict[str, Any]:
    """ZQZT-1 H1 and S1 trades plus data notes."""
    events = [d for d in cal.bls if d.year >= FIRST_YEAR]
    ev_days = [day_num(d) for d in events]
    # ZT 1-minute panel
    zt = read_rows(
        DATA_DIR / "panels" / "rates_1m" / "v1" / "root=ZT",
        range(FIRST_YEAR, LAST_YEAR + 1),
        ["open", "close"],
        ts_col="ts",
    )
    nyd, sec = ny_clock(zt["ts"].to_numpy())
    on_day = nyd == zt["sess"].to_numpy()
    zt_sessions = np.unique(zt.loc[on_day & (sec >= LOAD0) & (sec < DAY_END), "sess"].to_numpy())
    fr = fronts("ZT")
    match = fr["front"].reindex(zt["sess"].to_numpy()).to_numpy() == zt["instrument_id"].to_numpy()
    zt = zt.assign(sec=sec)[on_day & np.isin(zt["sess"].to_numpy(), ev_days)]
    zt_front_match = float(np.mean(match))
    # ZQ outrights
    inst = instrument_table("ZQ")
    inst = inst.assign(
        ym=inst["expiration"].dt.year * 100 + inst["expiration"].dt.month,
    )
    tick_of = dict(zip(inst["instrument_id"].astype(int), inst["min_price_increment"], strict=True))
    want_sess = sorted({d - timedelta(days=k) for d in events for k in range(ZQ_LOOKBACK_DAYS + 1)})
    zq = read_rows(
        DATA_DIR / "norm" / "v1" / "ohlcv-1m" / "root=ZQ",
        range(FIRST_YEAR, LAST_YEAR + 1),
        ["open", "close"],
        ids=inst["instrument_id"].astype(int).tolist(),
        sessions=want_sess,
    )
    zq = zq.merge(inst[["instrument_id", "ym"]], on="instrument_id", how="left")
    zq = zq.sort_values("ts").reset_index(drop=True)
    zq_by_ym = {int(k): g for k, g in zq.groupby("ym")}
    zt_by_sess = {int(k): g.sort_values("ts") for k, g in zt.groupby("sess")}
    rows: list[EventRow] = []
    notes = {"events": len(events), "no_zt": 0, "no_meeting": 0, "no_zq": 0}
    for d in events:
        dn = day_num(d)
        g = zt_by_sess.get(dn)
        if g is None or g.empty:
            notes["no_zt"] += 1
            continue
        bars = Bars(
            sec=g["sec"].to_numpy().astype(np.int64),
            op=g["open"].to_numpy().astype(float),
            cl=g["close"].to_numpy().astype(float),
            vol=np.zeros(len(g)),
        )
        t29, t32, t33, t900 = hms("08:29"), hms("08:32"), hms("08:33"), hms("09:00")
        p, s = px_before(bars, np.array([t29, t32], dtype=np.int64))
        if not (np.isfinite(p).all() and (s[0] >= t29 - ZT_STALE_S) and (s[1] >= t32 - ZT_STALE_S)):
            notes["no_zt"] += 1
            continue
        dzt = -1e4 * (p[1] / p[0] - 1.0) / DURATION["ZT"]
        p_in, _, p_out = fill(bars, np.array([t32]), np.array([t33]), np.array([t900]))
        iid = int(g["instrument_id"].iloc[0])
        mt = next_meeting(d, cal.fomc_sched)
        if mt is None:
            notes["no_meeting"] += 1
            continue
        cy, cm, w = zq_contract(mt)
        q = zq_by_ym.get(cy * 100 + cm)
        if q is None:
            notes["no_zq"] += 1
            continue
        qts = q["ts"].to_numpy()
        qcl = q["close"].to_numpy().astype(float)
        qop = q["open"].to_numpy().astype(float)
        qid = q["instrument_id"].to_numpy().astype(np.int64)
        tt = ny_ts([dn] * 5, [t29, t32, t33, t900, t32]).tolist()
        floor_ns = tt[0] - ZQ_LOOKBACK_DAYS * 86400 * NS

        def last_before(t_ns: int, qts: IntArray = qts, floor_ns: int = floor_ns) -> int:
            i = int(np.searchsorted(qts, t_ns, side="left")) - 1
            return i if i >= 0 and qts[i] >= floor_ns else -1

        i29, i32 = last_before(tt[0]), last_before(tt[1])
        if i29 < 0:
            notes["no_zq"] += 1
            continue
        traded = i32 >= 0 and qts[i32] >= tt[0]
        dzq = w * (-100.0 * (qcl[i32] - qcl[i29])) if traded else 0.0
        # ZQ hold leg (ruling 25): fill after the decision, else keep the last price
        i33 = last_before(tt[2])
        j = int(np.searchsorted(qts, tt[2], side="left"))
        if i33 >= 0 and qts[i33] >= tt[1]:
            zq_in, k_in = qcl[i33], i33
        elif j < len(qts) and qts[j] - tt[2] <= FILL_WAIT_S * NS:
            zq_in, k_in = qop[j], j
        else:
            zq_in, k_in = qcl[i33] if i33 >= 0 else math.nan, i33
        i_x = last_before(tt[3])
        zq_out = qcl[i_x] if i_x >= 0 and k_in >= 0 and qts[i_x] > qts[k_in] else zq_in
        tick_q = tick_of.get(int(qid[k_in]) if k_in >= 0 else -1, math.nan)
        rows.append(
            EventRow(
                d=d,
                dzt=float(dzt),
                dzq=float(dzq),
                w=float(w),
                zt_in=float(p_in[0]),
                zt_out=float(p_out[0]),
                zt_tick=float(zt_ticks.get(iid, math.nan)),
                zq_rate_hold=float(-100.0 * (zq_out - zq_in)) if np.isfinite(zq_in) else 0.0,
                zq_tick_bp=float(tick_q * 100.0),
            )
        )
    dzt_a = np.array([r.dzt for r in rows])
    dzq_a = np.array([r.dzq for r in rows])
    beta, e, trade = residual_rule(dzt_a, dzq_a)
    lo = WINDOWS["development"][0]
    h1: list[tuple[int, float, float, float, float]] = []
    s1: list[tuple[int, float, float, float, float]] = []
    for i, r in enumerate(rows):
        if not trade[i] or r.d < lo or not np.isfinite(r.zt_in):
            continue
        side = -float(np.sign(e[i]))  # price side: yields-up residual -> short ZT (ruling 23)
        g = side * float(ybp(np.array([r.zt_out]), np.array([r.zt_in]), "ZT")[0])
        st = float(stress_bp(np.array([r.zt_in]), np.array([r.zt_tick]), "ZT")[0])
        h1.append((day_num(r.d), side, g, rt_zt, st))
        # S1: sign(e) x (dy_ZT - beta dZQ_w); dy_ZT x sign(e) == g
        hedge = -float(np.sign(e[i])) * beta[i] * r.w * r.zq_rate_hold
        scale = abs(beta[i]) * r.w
        zq_rt = r.zq_tick_bp + ZQ_FEE_USD_RT / ZQ_USD_PER_BP
        zq_st = ZQ_STRESS_TICKS * r.zq_tick_bp + ZQ_FEE_USD_RT / ZQ_USD_PER_BP
        s1.append((day_num(r.d), side, g + hedge, rt_zt + scale * zq_rt, st + scale * zq_st))
    cols = ["sess", "side", "gross", "cost", "stress"]
    valued = [r.d for r in rows]
    dev_lo, dev_hi = WINDOWS["development"]
    in_dev = np.array([dev_lo <= d <= dev_hi for d in valued], dtype=bool)
    notes |= {
        "valued_events": len(rows),
        "dzq_zero_share_dev": float(np.mean(dzq_a[in_dev] == 0)) if in_dev.any() else math.nan,
        "dzq_zero_share_all": float(np.mean(dzq_a == 0)) if rows else math.nan,
        "zt_panel_front_match": zt_front_match,
        "next_month_contract_share": float(np.mean([r.w == 1.0 for r in rows])),
        "median_abs_beta_traded": float(np.nanmedian(np.abs(beta[trade])))
        if trade.any()
        else math.nan,
        "median_w_traded": float(np.median([rows[i].w for i in np.flatnonzero(trade)]))
        if trade.any()
        else math.nan,
    }
    return {
        "H1": pd.DataFrame(h1, columns=cols),
        "S1": pd.DataFrame(s1, columns=cols),
        "sessions": zt_sessions,
        "notes": notes,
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
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (ruling 7)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def window_days(days: IntArray, name: str) -> IntArray:
    """Sessions of a window."""
    lo, hi = WINDOWS[name]
    return days[(days >= day_num(lo)) & (days <= day_num(hi))]


def daily_series(tr: pd.DataFrame, days: IntArray, col: str) -> FloatArray:
    """Per-session sum of ``col`` on ``days``, zero where no trade."""
    s = tr.groupby("sess")[col].sum() if len(tr) else pd.Series(dtype=float)
    return np.asarray(s.reindex(days, fill_value=0.0).to_numpy(), dtype=float)


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if np.isfinite(x) else math.nan


def window_stats(tr: pd.DataFrame, days: IntArray) -> dict[str, Any]:
    """Per-window aggregates of one arm."""
    tr = tr[np.isin(tr["sess"], days)].assign(
        net=lambda f: f["gross"] - f["cost"], net_stress=lambda f: f["gross"] - f["stress"]
    )
    n = len(tr)
    out: dict[str, Any] = {"trades": n, "sessions": len(days)}
    if n == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    daily = daily_series(tr, days, "net")
    yrs = pd.to_datetime(tr["sess"] * 86400 * NS).dt.year.to_numpy()
    by_year = tr.groupby(yrs)["net"].agg(["size", "mean", "sum"])
    total = float(tr["net"].sum())
    srt = np.sort(daily)
    cost_mean = float(tr["cost"].mean())
    return out | {
        "gross": r4(tr["gross"].mean()),
        "net": r4(tr["net"].mean()),
        "net_stress": r4(tr["net_stress"].mean()),
        "gross_over_rt": r4(tr["gross"].mean() / cost_mean) if cost_mean > 0 else math.nan,
        "t_floored": r4(floored_t(daily)),
        "t_floored_gross": r4(floored_t(daily_series(tr, days, "gross"))),
        "t_floored_stress": r4(floored_t(daily_series(tr, days, "net_stress"))),
        "sd_net_trade": r4(tr["net"].std(ddof=1)) if n > 1 else math.nan,
        "hit_rate": r4((tr["net"] > 0).mean()),
        "daily_mean": r4(daily.mean()),
        "daily_mean_ex_best5": r4(srt[: max(len(srt) - BEST_N, 0)].mean())
        if len(srt) > BEST_N
        else math.nan,
        "top5_share": r4(srt[::-1][:BEST_N].sum() / total) if total > 0 else math.nan,
        "long": {"n": int((tr["side"] > 0).sum()), "net": r4(tr.loc[tr["side"] > 0, "net"].mean())},
        "short": {
            "n": int((tr["side"] < 0).sum()),
            "net": r4(tr.loc[tr["side"] < 0, "net"].mean()),
        },
        "by_year": {
            str(y): {"n": int(r["size"]), "net": r4(r["mean"])} for y, r in by_year.iterrows()
        },
        "max_year_share": r4(float((by_year["sum"] / total).max())) if total > 0 else math.nan,
        "trades_per_year": r4(n / (len(days) / 252.0)),
    }


def l0_gates(dev: Mapping[str, Any], tr_dev: pd.DataFrame) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling 8)."""
    if dev["trades"] == 0:
        return {"pass": False, "underpowered": True, "verdict": "no trades", "subperiod_net": {}}
    net = (tr_dev["gross"] - tr_dev["cost"]).to_numpy()
    yrs = pd.to_datetime(tr_dev["sess"] * 86400 * NS).dt.year.to_numpy()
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
    return {
        "gates": g,
        "subperiod_net": sub,
        "val_mde": r4(mde),
        "underpowered": under,
        "pass": ok and not under,
        "verdict": ("pass, underpowered: review" if under else "pass") if ok else "fail",
    }


def book_checks(st: Mapping[str, Mapping[str, Any]], eom_corr: float) -> dict[str, Any]:
    """Batch 16 admission on development and validation, plus recent net > 0 (ruling 9)."""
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
        "eom_corr_lt_0p3": bool(np.isfinite(eom_corr) and eom_corr < ADMIT_CORR),
    }
    admit = all(c.values())
    recent = pos(rec.get("net", math.nan))
    return {
        "checks": c,
        "batch16_admission": admit,
        "recent_net_gt_0": recent,
        "candidate": admit and recent,
        "eom_corr_devval": r4(eom_corr),
    }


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


# ---------------------------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------------------------


def desk_round_trips() -> dict[str, float]:
    """desk-v1 round trip at USD 3k DV01 per root (ruling 5); never written out."""
    a = desk_cost.parse((DATA_DIR / "studies" / "l0b11" / "desk_cost.toml").read_text())
    b = desk_cost.parse((DATA_DIR / "studies" / "l0b30" / "desk_cost.toml").read_text())
    for r in ("ZT", "ZN"):
        if a[r] != b[r]:
            msg = f"desk tables differ for {r}"
            raise AssertionError(msg)
    return {r: float(a[r].round_trip_bp(DECISION_K)) for r in ("ZT", "ZN", "UB")}


def eom_proxy(zn: SemiOut) -> pd.Series:
    """EOM-1 proxy daily series on the ZN sessions (ruling 9)."""
    days = zn.all_sessions
    fr = fronts("ZN")
    p15 = zn.px1500.set_index(["sess", "iid"])["px"]
    ser = pd.Series(days, index=pd.to_datetime(days * 86400 * NS))
    tail: set[int] = set()
    for _, g in ser.groupby([ser.index.year, ser.index.month]):
        tail.update(int(x) for x in g.to_numpy()[-3:])
    out = np.zeros(len(days))
    for i in range(1, len(days)):
        d = int(days[i])
        if d not in tail:
            continue
        f = int(fr["front"].get(d, -1))
        a = p15.get((int(days[i - 1]), f), math.nan)
        b = p15.get((d, f), math.nan)
        if np.isfinite(a) and np.isfinite(b):
            out[i] = (b / a - 1.0) * 1e4 / DURATION["ZN"]
    return pd.Series(out, index=days)


def tick_map(root: str) -> dict[int, float]:
    """Instrument id -> minimum price increment."""
    t = instrument_table(root)
    return dict(
        zip(t["instrument_id"].astype(int), t["min_price_increment"].astype(float), strict=True)
    )


def main() -> None:
    """Run every arm and write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cal = load_calendars()
    rt = desk_round_trips()
    semi = {r: semi_root(r, cal, rt[r], tick_map(r)) for r in ("ZN", "UB")}
    zz = zqzt(cal, rt["ZT"], tick_map("ZT"))
    arms: dict[str, tuple[pd.DataFrame, IntArray, float]] = {
        f"SEMI-1/H1/{TAG}": (semi["ZN"].trades, semi["ZN"].sessions, rt["ZN"]),
        f"SEMI-1/S1/{TAG}": (semi["UB"].trades, semi["UB"].sessions, rt["UB"]),
        f"SEMI-1/R/sub300-zn/{TAG}": (semi["ZN"].trades_sub, semi["ZN"].sessions, rt["ZN"]),
        f"SEMI-1/R/sub300-ub/{TAG}": (semi["UB"].trades_sub, semi["UB"].sessions, rt["UB"]),
        f"ZQZT-1/H1/{TAG}": (zz["H1"], zz["sessions"], rt["ZT"]),
        f"ZQZT-1/S1/{TAG}": (zz["S1"], zz["sessions"], rt["ZT"]),
    }
    eom = eom_proxy(semi["ZN"])
    stats: dict[str, dict[str, Any]] = {}
    gates: dict[str, Any] = {}
    book: dict[str, Any] = {}
    for name, (tr, days, _rt) in arms.items():
        stats[name] = {w: window_stats(tr, window_days(days, w)) for w in WINDOWS}
        dev_days = window_days(days, "development")
        gates[name] = l0_gates(stats[name]["development"], tr[np.isin(tr["sess"], dev_days)])
        dv = np.concatenate([dev_days, window_days(days, "validation")])
        dv = dv[np.isin(dv, eom.index.to_numpy())]
        d = daily_series(tr.assign(net=tr["gross"] - tr["cost"]), dv, "net")
        e = eom.reindex(dv).to_numpy()
        c = float(np.corrcoef(d, e)[0, 1]) if d.std() > 0 and e.std() > 0 else math.nan
        book[name] = book_checks(stats[name], c)
    holm_p = {
        card: {
            w: holm(
                {
                    n: p_two(stats[n][w].get("t_floored", math.nan))
                    for n in arms
                    if n.startswith(card) and "/R/" not in n
                }
            )
            for w in WINDOWS
        }
        for card in ("SEMI-1", "ZQZT-1")
    }
    results = {
        "run_id": RUN_ID,
        "cost_id": {"SEMI-1": COST_ID, "ZQZT-1/H1": COST_ID, "ZQZT-1/S1": f"{COST_ID}+tick-v1"},
        "code_sha256": code,
        "max_session_loaded": max(SEALED_MAX).isoformat(),
        "semi_info": {r: s.info for r, s in semi.items()},
        "zqzt_notes": zz["notes"],
        "stats": stats,
        "l0": gates,
        "book": book,
        "holm": holm_p,
    }
    (OUT / "results.json").write_text(json.dumps(clean(results), indent=1) + "\n")
    write_trials(stats, gates, book, code)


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
    code: str,
) -> None:
    """One row per arm x sample x metric (no nulls), schema as batch 37."""
    note = f"L0 batch 41 screen A2 (Claude); rulings in L0/claude/{TAG}/REPORT.md"
    metrics: Sequence[tuple[str, str]] = (
        ("trades", "count"),
        ("gross", "bp"),
        ("net", "bp"),
        ("t_floored", "t"),
        ("net_stress", "bp"),
        ("gross_over_rt", "ratio"),
    )
    rows: list[dict[str, Any]] = []

    def row(name: str, sample: str, metric: str, *, value: float, unit: str, n: int) -> None:
        cost = f"{COST_ID}+tick-v1" if name.startswith("ZQZT-1/S1") else COST_ID
        rows.append(
            {
                "candidate_id": name, "run_id": RUN_ID, "sample": sample, "metric": metric,
                "value": round(float(value), 6), "unit": unit, "n_obs": n, "cost_id": cost,
                "code": code, "status": "ok", "note": note,
            }
        )  # fmt: skip

    for name, by_w in stats.items():
        for w, st in by_w.items():
            n = int(st["trades"])
            for key, unit in metrics:
                v = st.get(key, math.nan)
                if np.isfinite(v):
                    row(name, w, key, value=v, unit=unit, n=n)
        n_dev = int(by_w["development"]["trades"])
        row(name, "development", "l0_pass", value=float(gates[name]["pass"]), unit="pass", n=n_dev)
        row(
            name, "validation", "book_admission", value=float(book[name]["batch16_admission"]),
            unit="pass", n=int(by_w["validation"]["trades"]),
        )  # fmt: skip
        row(
            name, "recent", "recent_net_gt_0", value=float(book[name]["recent_net_gt_0"]),
            unit="pass", n=int(by_w["recent"]["trades"]),
        )  # fmt: skip
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
