"""L0 batch 39 screen B (Claude, second implementation): ISSLOCK-1, corporate supply and rate locks.

Binding rules: ``research/signals/L0/batch_2026-12-09_b39_isslock.md``, the common rules of
``research/signals/L0/batch_2026-12-08_b31_clocks.md`` and book admission of
``batch_2026-12-07_b16_sleeves.md``. The numbered rulings are in ``REPORT.md`` (fixed before any
count or return was computed) and ``RULINGS`` below. Run from the worktree root::

    uv run --locked python research/signals/L0/claude/b39b/run_b39b.py

Writes ``results.json`` and ``trials.jsonl`` next to this file: aggregates only (no price level, no
trade ledger, no company name, no cost parameter). Nothing dated 2025-01-01 or later is read.
"""

import hashlib
import json
import math
import os
import re
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost

type FloatArray = np.ndarray[Any, np.dtype[np.float64]]
type IntArray = np.ndarray[Any, np.dtype[np.int64]]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261209"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)
K_DV01: Final = 3.0
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-2012": (2010, 2012),
    "2013-2015": (2013, 2015),
    "2016-2018": (2016, 2018),
}
DEV_YEARS: Final = (WINDOWS["development"][1] - WINDOWS["development"][0]).days / 365.25
DURATION: Final[dict[str, float]] = {"ZN": 6.3, "ZF": 4.5}
TICK: Final[dict[str, float]] = {"ZN": 1 / 64, "ZF": 1 / 128}
POINT_USD: Final = 1000.0
FEE_USD_SIDE: Final = 1.25
KEPT_FORMS: Final = frozenset({"424B2", "424B3", "424B5", "FWP"})
SHELF_DAYS: Final = 91
SHELF_MAX: Final = 50
RANK_N: Final = 250
HEAVY_P: Final = 0.8
STALE_S: Final = 300
NW_LAGS: Final = (10, 21)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MIN_DEV_EVENTS: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.4
ADMIT_VAL_SHARE: Final = 0.6
ADMIT_CORR: Final = 0.3
BEST_N: Final = 5
# CME full closures before the rolls calendar starts (ruling 5)
PRE_CLOSURES: Final = frozenset(
    {date(2009, 4, 10), date(2009, 12, 25), date(2010, 1, 1), date(2010, 4, 2)}
)
CLOCKS: Final[dict[str, time]] = {
    "0825": time(8, 25),
    "0835": time(8, 35),
    "1030": time(10, 30),
    "1230": time(12, 30),
    "1400": time(14, 0),
    "1500": time(15, 0),
}
EDGAR: Final = DATA_DIR / "supply" / "edgar_prospectus_filings.csv"
FOMC: Final = REPO_ROOT / "configs" / "calendars" / "fomc_events.csv"
AUCTIONS: Final = REPO_ROOT / "configs" / "calendars" / "treasury_auctions_notes_bonds.csv"
DATE_RE: Final = re.compile(r"^\d{4}-\d{2}-\d{2}$")


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One registered arm: root, side and the entry and exit clocks on D+1."""

    cid: str
    root: str
    side: int
    entry: str
    exit: str


ARMS: Final = (
    Arm(cid="ISSLOCK-1/H1/zn-pre", root="ZN", side=-1, entry="1030", exit="1230"),
    Arm(cid="ISSLOCK-1/S1/zn-post", root="ZN", side=1, entry="1400", exit="1500"),
    Arm(cid="ISSLOCK-1/S2/zf-pre", root="ZF", side=-1, entry="1030", exit="1230"),
    Arm(cid="ISSLOCK-1/S3/zn-day", root="ZN", side=-1, entry="0825", exit="1500"),
)
DIAG_S3_0835: Final = Arm(cid="ISSLOCK-1/S3/zn-day", root="ZN", side=-1, entry="0835", exit="1500")
H1_ID: Final = ARMS[0].cid

RULINGS: Final = (
    "1 Seal: EDGAR rows with date_filed >= 2025-01-01 dropped per chunk before use; YYYY-MM-DD "
    "enforced; calendars cut; 1-second partitions <= 2024 filtered on session_date; guard raises.",
    "2 Filings: '#' line skipped; forms 424B2/424B3/424B5/FWP only; exact duplicate (form, "
    "file_name) rows dropped; a filing under several CIKs counts once per CIK.",
    "3 Shelf: CIK excluded on D if > 50 kept-form rows dated D-91..D-1 (any calendar day); C "
    "defined from 2009-04-03.",
    "4 C(D) = distinct non-excluded CIKs with an FWP dated D; filings on non-business days never "
    "enter C (counted).",
    "5 Business days = ZN sessions in rolls_volume (from 2010-06-08); before that weekdays minus "
    "2009-04-10, 2009-12-25, 2010-01-01, 2010-04-02; EDGAR-closed business days have C = 0.",
    "6 Heavy: p = (#prev250 < C + 0.5 #equal)/250 >= 0.8 and C > 0; all 250 previous C required.",
    "7 Trading day D+1 = next business day; window by D+1.",
    "8 Exclusions on D+1: any fomc_events.csv date; any auction_date of "
    "treasury_auctions_notes_bonds.csv (notes, bonds, TIPS, FRNs).",
    "9 S3 traded from 08:25 as written (it spans 08:30); diagnostic entry 08:35, outside Holm.",
    "10 Clock: close of the last 1-second bar with volume of the contract on session D+1 starting "
    "strictly before T (NY); older than 300 s -> missing, not traded.",
    "11 Contract: front of session D+1 (rolls_volume); entry and exit same contract and session.",
    "12 Units: gross = side 1e4 (exit/entry - 1)/Dur, Dur ZN 6.3, ZF 4.5; H1, S2, S3 short, S1 "
    "long.",
    "13 Costs: desk-v1 two orders at 3k DV01 (l0b30 extract); stress one tick per side plus USD "
    "1.25 per contract per side; desk-v2 only from the environment, never written.",
    "14 Stats: P&L booked on D+1; ledger = all business days of the window; floored t = mean / "
    "max(iid, NW10, NW21); event t iid; top-5 share undefined when total net <= 0.",
    "15 Holm over the four arms' development floored t (two-sided normal); H1 decides.",
    "16 L0 gate on development: >= 100 events, floored t >= 2, net > 0 in 2 of 3 sub-periods "
    "(2010-12, 2013-15, 2016-18), gross >= 3x round trip, validation MDE <= dev net.",
    "17 Admission: net > 0 dev and val; dev floored t >= 1; ex best five sessions > 0 in dev and "
    "val; max year share <= 40% dev, 60% val; |corr EOM-1 proxy| < 0.3 on dev+val; recent net > 0.",
    "18 EOM-1 proxy: long ZN 15:00 E-3 to 15:00 E booked daily on E-2, E-1, E (front of the day vs "
    "its previous-session 15:00 mark; missing -> 0); gross.",
    "19 Diagnostics: persistence by window of D; same-day oracle on heavy D (short 10:30-12:30, "
    "long 14:00-15:00, gross, not tradable) vs non-heavy; shelf exclusion counts and FWP share.",
)

CODE_HASH: Final = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
LOADED: dict[str, date] = {}


# ---------------------------------------------------------------------------------------------
# Seal
# ---------------------------------------------------------------------------------------------


class SealError(AssertionError):
    """A read touched a date on or after the seal."""


def guard(days: Iterable[date], what: str) -> None:
    """Raise if any date is on or after the seal; record the latest date per input."""
    values = list(days)
    if not values:
        return
    last = max(values)
    if last >= SEAL:
        msg = f"{what}: a row dated {last} is sealed (>= {SEAL})"
        raise SealError(msg)
    LOADED[what] = max(LOADED.get(what, last), last)


# ---------------------------------------------------------------------------------------------
# Filings
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Filings:
    """Kept filing rows (day as epoch day) and load counts."""

    cik: IntArray
    day: IntArray
    fwp: np.ndarray[Any, np.dtype[np.bool_]]
    counts: Mapping[str, int]


def eday(d: date) -> int:
    """Epoch day of a date."""
    return (d - date(1970, 1, 1)).days


def from_eday(k: int) -> date:
    """Date of an epoch day."""
    return date(1970, 1, 1) + timedelta(days=int(k))


def read_filings(path: Path, chunk: int = 250_000) -> Filings:
    """EDGAR rows before the seal, deduplicated on (form, file_name) (rulings 1-2)."""
    with path.open() as fh:
        first = fh.readline()
    if not first.startswith("#"):
        msg = "EDGAR file: first line is not a '#' comment"
        raise ValueError(msg)
    seal = SEAL.isoformat()
    parts = []
    n_read = n_sealed = 0
    for ch in pd.read_csv(
        path, skiprows=1, dtype=str, keep_default_na=False, chunksize=chunk
    ):  # each chunk is cut at the seal before anything else touches it
        n_read += len(ch)
        keep = ch["date_filed"] < seal
        n_sealed += int((~keep).sum())
        parts.append(ch.loc[keep, ["form", "cik", "date_filed", "file_name"]])
    f = pd.concat(parts, ignore_index=True)
    if not f["date_filed"].map(lambda s: bool(DATE_RE.match(s))).all():
        msg = "EDGAR file: a date_filed is not YYYY-MM-DD"
        raise ValueError(msg)
    bad = set(f["form"]) - KEPT_FORMS
    if bad:
        msg = f"EDGAR file: unexpected forms {sorted(bad)}"
        raise ValueError(msg)
    dup = f.duplicated(subset=["form", "file_name"], keep="first")
    dup_full = f.duplicated(keep="first")
    f = f.loc[~dup]
    days = pd.to_datetime(f["date_filed"], format="%Y-%m-%d").dt.date
    guard(days, "edgar")
    counts = {
        "rows_read": n_read,
        "rows_sealed_dropped": n_sealed,
        "duplicate_form_file_rows_dropped": int(dup.sum()),
        "duplicates_differing_in_another_field": int(dup.sum() - dup_full.sum()),
        "rows_kept": len(f),
    }
    counts |= {f"rows_{k}": int(v) for k, v in sorted(Counter(f["form"]).items())}
    return Filings(
        cik=f["cik"].astype(np.int64).to_numpy(),
        day=np.array([eday(d) for d in days], dtype=np.int64),
        fwp=(f["form"] == "FWP").to_numpy(),
        counts=counts,
    )


# ---------------------------------------------------------------------------------------------
# Supply count and heavy days (pure)
# ---------------------------------------------------------------------------------------------


KEY_MULT: Final = 1_000_000  # epoch days < 1e6


def shelf_counts(
    cik: IntArray, day: IntArray, q_cik: IntArray, q_day: IntArray, look: int = SHELF_DAYS
) -> IntArray:
    """Rows of each queried CIK dated q_day-look .. q_day-1 (ruling 3)."""
    keys = np.sort(cik * KEY_MULT + day)
    hi = np.searchsorted(keys, q_cik * KEY_MULT + q_day, side="left")
    lo = np.searchsorted(keys, q_cik * KEY_MULT + q_day - look, side="left")
    return (hi - lo).astype(np.int64)


@dataclass(frozen=True, slots=True, kw_only=True)
class Supply:
    """Per calendar day (epoch day): C and the shelf diagnostics."""

    c: Mapping[int, int]
    excluded_filers: Mapping[int, int]  # FWP filers excluded that day
    fwp_rows: Mapping[int, int]
    fwp_rows_excluded: Mapping[int, int]
    excluded_ciks: Mapping[int, frozenset[int]]
    any_filing_days: frozenset[int]
    first_defined: int


def supply_count(f: Filings, look: int = SHELF_DAYS, cap: int = SHELF_MAX) -> Supply:
    """C(D) for every calendar day with filings (rulings 3-4)."""
    first_defined = int(f.day.min()) + look
    fc, fd = f.cik[f.fwp], f.day[f.fwp]
    rows = pd.DataFrame({"cik": fc, "day": fd})
    per_day_rows = rows.groupby("day").size()
    pairs = rows.drop_duplicates()
    n = shelf_counts(f.cik, f.day, pairs["cik"].to_numpy(), pairs["day"].to_numpy(), look)
    pairs = pairs.assign(excl=n > cap)
    excl_pairs = pairs.loc[pairs["excl"]]
    rows_x = rows.merge(excl_pairs[["cik", "day"]], on=["cik", "day"], how="inner")
    c = pairs.loc[~pairs["excl"]].groupby("day").size()
    days = sorted({int(x) for x in fd})
    return Supply(
        c={d: int(c.get(d, 0)) for d in days if d >= first_defined},
        excluded_filers={
            int(d): int(v)
            for d, v in excl_pairs.groupby("day").size().items()
            if d >= first_defined
        },
        fwp_rows={int(d): int(v) for d, v in per_day_rows.items()},
        fwp_rows_excluded={int(d): int(v) for d, v in rows_x.groupby("day").size().items()},
        excluded_ciks={
            int(d): frozenset(int(x) for x in g["cik"]) for d, g in excl_pairs.groupby("day")
        },
        any_filing_days=frozenset(int(x) for x in f.day),
        first_defined=first_defined,
    )


def business_days(sessions: Sequence[date], first: date) -> list[date]:
    """Weekdays from ``first`` up to the first session, then the sessions (ruling 5)."""
    s0 = min(sessions)
    pre = []
    d = first
    while d < s0:
        if d.weekday() < 5 and d not in PRE_CLOSURES:
            pre.append(d)
        d += timedelta(days=1)
    return pre + sorted(sessions)


def rank_heavy(c: Sequence[float], n: int = RANK_N) -> tuple[FloatArray, np.ndarray]:
    """Mid-rank p of C_i among the ``n`` previous values and the heavy flag (ruling 6)."""
    cv = np.asarray(c, dtype=float)
    p = np.full(cv.size, np.nan)
    for i in range(n, cv.size):
        prev = cv[i - n : i]
        if not np.isfinite(cv[i]) or not np.isfinite(prev).all():
            continue
        p[i] = (float((prev < cv[i]).sum()) + 0.5 * float((prev == cv[i]).sum())) / n
    heavy = np.isfinite(p) & (p >= HEAVY_P) & (cv > 0)
    return p, heavy


@dataclass(frozen=True, slots=True, kw_only=True)
class Day:
    """One business day D with its supply state and the next business day."""

    d: date
    c: float
    p: float
    heavy: bool
    nxt: date | None


def build_days(bdays: Sequence[date], sup: Supply) -> list[Day]:
    """Supply state on every business day (rulings 4-7)."""
    c = [float(sup.c.get(eday(d), 0)) if eday(d) >= sup.first_defined else math.nan for d in bdays]
    p, heavy = rank_heavy(c)
    return [
        Day(
            d=d,
            c=c[i],
            p=float(p[i]),
            heavy=bool(heavy[i]),
            nxt=bdays[i + 1] if i + 1 < len(bdays) else None,
        )
        for i, d in enumerate(bdays)
    ]


def window_of(day: date) -> str | None:
    """Window name of a date."""
    for name, (lo, hi) in WINDOWS.items():
        if lo <= day <= hi:
            return name
    return None


# ---------------------------------------------------------------------------------------------
# Calendars
# ---------------------------------------------------------------------------------------------


def load_exclusions() -> tuple[frozenset[date], frozenset[date]]:
    """FOMC statement days and coupon-auction days before the seal (ruling 8)."""
    fomc = pd.read_csv(FOMC, dtype=str)
    fd = [d for d in pd.to_datetime(fomc["date"]).dt.date if d < SEAL]
    auc = pd.read_csv(AUCTIONS, dtype=str)
    ad = [d for d in pd.to_datetime(auc["auction_date"]).dt.date if d < SEAL]
    guard(fd, "fomc calendar")
    guard(ad, "auction calendar")
    return frozenset(fd), frozenset(ad)


def load_rolls(root: str) -> pd.Series:
    """Front instrument per session date before the seal."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[r["root"] == root, ["session_date", "front_id"]].dropna()
    r = r.assign(session_date=pd.to_datetime(r["session_date"]).dt.date)
    r = r.loc[r["session_date"] < SEAL]
    guard(r["session_date"], f"rolls {root}")
    return pd.Series(
        r["front_id"].astype(np.int64).to_numpy(),
        index=pd.Index(r["session_date"].to_numpy(), name="session"),
    ).sort_index()


# ---------------------------------------------------------------------------------------------
# Bars and marks
# ---------------------------------------------------------------------------------------------


def ny_ns(day: date, clock: time) -> int:
    """UTC epoch ns of a New York wall-clock time on ``day``."""
    return int(pd.Timestamp(datetime.combine(day, clock), tz=NY).tz_convert("UTC").value)


def marks_from_bars(frame: pd.DataFrame, clocks: Mapping[str, time]) -> pd.DataFrame:
    """Marks per (session, iid): close of the last traded bar in [T - 300 s, T) (ruling 10).

    ``frame`` has columns ``ts`` (int ns), ``iid``, ``close``, ``volume``, ``session`` (date).
    """
    f = frame.loc[frame["volume"] > 0].sort_values("ts", kind="stable")
    sessions = sorted(set(f["session"]))
    out = []
    for name, clock in clocks.items():
        t_of = pd.Series({s: ny_ns(s, clock) for s in sessions}, dtype=np.int64)
        t = f["session"].map(t_of).to_numpy(np.int64)
        ts = f["ts"].to_numpy(np.int64)
        m = (ts < t) & (ts >= t - STALE_S * 1_000_000_000)
        last = f.loc[m].groupby(["session", "iid"], sort=True)["close"].last()
        out.append(last.rename(name))
    res = pd.concat(out, axis=1)
    res.index = res.index.set_names(["session", "iid"])
    return res


def read_marks(root: str, wanted: Mapping[date, set[int]]) -> pd.DataFrame:
    """Marks of the wanted (session, instrument) pairs from sealed 1-second bars (ruling 1)."""
    out = []
    for year in sorted({d.year for d in wanted}):
        if year >= SEAL.year:
            msg = f"partition year={year} is sealed"
            raise SealError(msg)
        days = sorted(d for d in wanted if d.year == year)
        ids = sorted({i for d in days for i in wanted[d]})
        path = DATA_DIR / "norm" / "v1" / "ohlcv-1s" / f"root={root}" / f"year={year}"
        flt = (
            pc.field("session_date").isin(pa.array(days, pa.date32()))
            & pc.field("instrument_id").isin(pa.array(ids, pa.uint32()))
            & (pc.field("session_date") < pa.scalar(SEAL, pa.date32()))
        )
        tbl = ds.dataset(path, format="parquet").to_table(
            columns=["ts_event", "instrument_id", "close", "volume", "session_date"], filter=flt
        )
        frame = pd.DataFrame(
            {
                "ts": pc.cast(tbl["ts_event"], pa.int64()).to_numpy(),
                "iid": tbl["instrument_id"].to_numpy().astype(np.int64),
                "close": tbl["close"].to_numpy(),
                "volume": tbl["volume"].to_numpy().astype(np.int64),
                "session": pd.to_datetime(tbl["session_date"].to_pandas()).dt.date.to_numpy(),
            }
        )
        guard(frame["session"], f"bars {root}")
        pairs = pd.DataFrame(
            [(d, i) for d in days for i in wanted[d]], columns=["session", "iid"]
        ).astype({"iid": np.int64})
        frame = frame.merge(pairs, on=["session", "iid"], how="inner")
        out.append(marks_from_bars(frame, CLOCKS))
    return pd.concat(out).sort_index()


def mark(marks: pd.DataFrame, session: date, iid: int, clock: str) -> float:
    """One mark or NaN."""
    key = (session, iid)
    if key not in marks.index:
        return math.nan
    v = marks.loc[key, clock]
    return float(v) if v is not None and np.isfinite(v) else math.nan


# ---------------------------------------------------------------------------------------------
# Trades and costs
# ---------------------------------------------------------------------------------------------


def yield_bp(p_from: float, p_to: float, dur: float) -> float:
    """Yield-bp P&L of a long from ``p_from`` to ``p_to`` per 3k DV01 (ruling 12)."""
    return (p_to / p_from - 1.0) * 1e4 / dur


def tick_stress_bp(root: str, px: float) -> float:
    """Round trip of one tick per side plus USD 1.25 per contract per side, bp (ruling 13)."""
    dur = DURATION[root]
    tick_bp = TICK[root] / px * 1e4 / dur
    fee_bp = FEE_USD_SIDE / (px * POINT_USD * dur * 1e-4)
    return 2.0 * (tick_bp + fee_bp)


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One booked trade (aggregated only; never written out)."""

    day: date  # D+1, the booking day
    gross: float
    stress_rt: float
    side: int


def arm_trades(
    arm: Arm,
    days: Sequence[Day],
    marks: pd.DataFrame,
    front: pd.Series,
    excl: Mapping[str, frozenset[date]],
) -> tuple[list[Trade], Counter[tuple[str, str]]]:
    """Trades of one arm and per-window reasons for heavy days not traded (rulings 7-12)."""
    out: list[Trade] = []
    skipped: Counter[tuple[str, str]] = Counter()
    for dd in days:
        if not dd.heavy or dd.nxt is None:
            continue
        t = dd.nxt
        w = window_of(t)
        if w is None:
            continue
        reason = None
        if t in excl["fomc"]:
            reason = "fomc"
        elif t in excl["auction"]:
            reason = "coupon_auction"
        elif t not in front.index:
            reason = "no_front"
        if reason:
            skipped[(w, reason)] += 1
            continue
        iid = int(front.loc[t])
        p0 = mark(marks, t, iid, arm.entry)
        p1 = mark(marks, t, iid, arm.exit)
        if not (np.isfinite(p0) and np.isfinite(p1)):
            skipped[(w, "missing_mark")] += 1
            continue
        out.append(
            Trade(
                day=t,
                gross=arm.side * yield_bp(p0, p1, DURATION[arm.root]),
                stress_rt=tick_stress_bp(arm.root, p0),
                side=arm.side,
            )
        )
    return out, skipped


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = v.size
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1.0)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> float:
    """Mean over max(iid, NW10, NW21) standard error (ruling 14)."""
    v = np.asarray(x, dtype=float)
    if v.size < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(v.size), *(nw_se(v, k) for k in NW_LAGS))
    return float(v.mean() / se) if se > 0 else math.nan


def iid_t(x: FloatArray) -> float:
    """T of the mean with the iid standard error."""
    v = np.asarray(x, dtype=float)
    if v.size < 3:
        return math.nan
    sd = float(v.std(ddof=1))
    return float(v.mean() / (sd / math.sqrt(v.size))) if sd > 0 else math.nan


def p_two(t: float) -> float:
    """Two-sided normal p-value."""
    if not math.isfinite(t):
        return 1.0
    return 2.0 * (1.0 - NormalDist().cdf(abs(t)))


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted((p, k) for k, p in ps.items())
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def top_share(net: FloatArray, k: int = BEST_N) -> float:
    """Share of total net from the ``k`` best events (NaN when total net <= 0)."""
    v = np.asarray(net, dtype=float)
    tot = float(v.sum())
    return float(np.sort(v)[::-1][:k].sum() / tot) if tot > 0 else math.nan


def ledger(trades: Sequence[Trade], sessions: Sequence[date], values: FloatArray) -> FloatArray:
    """Daily series over ``sessions`` with each trade's value on its booking day."""
    idx = {d: i for i, d in enumerate(sessions)}
    out = np.zeros(len(sessions))
    for t, v in zip(trades, values, strict=True):
        if t.day not in idx:
            msg = f"booking day {t.day} not in the ledger calendar"
            raise ValueError(msg)
        out[idx[t.day]] += v
    return out


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN if either is constant)."""
    av, bv = np.asarray(a, dtype=float), np.asarray(b, dtype=float)
    if av.size < 3 or np.std(av) == 0 or np.std(bv) == 0:
        return math.nan
    return float(np.corrcoef(av, bv)[0, 1])


def fin(x: float | None) -> float | None:
    """JSON-safe float."""
    return round(float(x), 6) if x is not None and np.isfinite(x) else None


def v2_round_trip() -> float:
    """desk-v2 round trip from the environment (never written)."""
    return 2.0 * float(os.environ["UST_DESK_V2_BP"])


def window_stats(trades: Sequence[Trade], sessions: Sequence[date], rt: float) -> dict[str, Any]:
    """Every per-window aggregate of one arm (yield bp per USD 3k DV01)."""
    n = len(trades)
    out: dict[str, Any] = {"events": n, "ledger_sessions": len(sessions)}
    if n == 0:
        return out
    g = np.array([t.gross for t in trades])
    net = g - rt
    stress = g - np.array([t.stress_rt for t in trades])
    total = float(net.sum())
    years = np.array([t.day.year for t in trades])
    out |= {
        "gross_bp_per_event": fin(g.mean()),
        "net_bp_per_event": fin(net.mean()),
        "net_sum_bp": fin(total),
        "net_sd_bp": fin(float(net.std(ddof=1))) if n > 1 else None,
        "event_t_net": fin(iid_t(net)),
        "event_t_gross": fin(iid_t(g)),
        "daily_floored_t_net": fin(floored_t(ledger(trades, sessions, net))),
        "daily_floored_t_gross": fin(floored_t(ledger(trades, sessions, g))),
        "hit_rate_net": fin(float((net > 0).mean())),
        "top5_share": fin(top_share(net)),
        "gross_over_round_trip": fin(g.mean() / rt),
        "stress_net_bp_per_event": fin(stress.mean()),
        "stress_daily_floored_t": fin(floored_t(ledger(trades, sessions, stress))),
    }
    out["by_year"] = {
        str(y): {
            "events": int((years == y).sum()),
            "net_bp_per_event": fin(net[years == y].mean()),
            "net_sum_bp": fin(net[years == y].sum()),
        }
        for y in sorted(set(years.tolist()))
    }
    shares = (
        [float(net[years == y].sum()) / total for y in set(years.tolist())] if total > 0 else []
    )
    out["max_year_share_of_net"] = fin(max(shares)) if shares else None
    dsum = pd.Series(net).groupby([t.day for t in trades]).sum()
    best = set(dsum.sort_values(ascending=False).index[:BEST_N])
    rest = np.array([t.day not in best for t in trades])
    out["net_ex_best5_sessions_sum_bp"] = fin(float(net[rest].sum()))
    if os.environ.get("UST_DESK_V2_BP"):
        v2 = g - v2_round_trip()
        out["desk_v2_net_bp_per_event"] = fin(v2.mean())
        out["desk_v2_daily_floored_t"] = fin(floored_t(ledger(trades, sessions, v2)))
    return out


def subperiods(trades: Sequence[Trade], rt: float) -> dict[str, Any]:
    """Development sub-period means (ruling 16)."""
    out = {}
    hi = WINDOWS["development"][1]
    for name, (a, b) in SUBPERIODS.items():
        v = np.array([t.gross - rt for t in trades if a <= t.day.year <= b and t.day <= hi])
        out[name] = {"events": int(v.size), "net_bp_per_event": fin(v.mean()) if v.size else None}
    return out


def l0_gate(dev: Mapping[str, Any], subs: Mapping[str, Any]) -> dict[str, Any]:
    """L0 gate on development (ruling 16)."""
    n = int(dev["events"])
    net, sd, t = dev.get("net_bp_per_event"), dev.get("net_sd_bp"), dev.get("daily_floored_t_net")
    ratio = dev.get("gross_over_round_trip")
    n_val = n / DEV_YEARS * 4.0
    mde = 2.0 * sd / math.sqrt(n_val) if (sd is not None and n_val > 0) else None
    pos_sub = sum(
        1 for v in subs.values() if v["net_bp_per_event"] is not None and v["net_bp_per_event"] > 0
    )
    rules = {
        "dev_events_ge_100": n >= MIN_DEV_EVENTS,
        "floored_t_ge_2": t is not None and t >= T_GATE,
        "subperiods_2_of_3_positive": pos_sub >= 2,
        "gross_ge_3x_round_trip": ratio is not None and ratio >= GROSS_MULTIPLE,
        "val_mde_le_dev_net": mde is not None and net is not None and mde <= net,
    }
    return {
        "rules": rules,
        "validation_mde_bp": fin(mde),
        "positive_subperiods": pos_sub,
        "pass": all(rules.values()),
    }


def admission(stats: Mapping[str, Mapping[str, Any]], corr_eom: float) -> dict[str, Any]:
    """Book admission (ruling 17)."""
    dev, val, rec = stats["development"], stats["validation"], stats["recent"]

    def pos(x: Any) -> bool:
        return x is not None and x > 0

    def share_ok(s: Mapping[str, Any], cap: float) -> bool:
        x = s.get("max_year_share_of_net")
        return x is not None and x <= cap

    rules = {
        "dev_net_gt_0": pos(dev.get("net_bp_per_event")),
        "val_net_gt_0": pos(val.get("net_bp_per_event")),
        "dev_floored_t_ge_1": (dev.get("daily_floored_t_net") or -math.inf) >= ADMIT_T,
        "dev_ex_best5_gt_0": pos(dev.get("net_ex_best5_sessions_sum_bp")),
        "val_ex_best5_gt_0": pos(val.get("net_ex_best5_sessions_sum_bp")),
        "dev_max_year_share_le_40pct": share_ok(dev, ADMIT_DEV_SHARE),
        "val_max_year_share_le_60pct": share_ok(val, ADMIT_VAL_SHARE),
        "abs_corr_eom1_lt_0_3": math.isfinite(corr_eom) and abs(corr_eom) < ADMIT_CORR,
        "recent_net_gt_0": pos(rec.get("net_bp_per_event")),
    }
    return {
        "rules": rules,
        "corr_eom1_dev_val": fin(corr_eom),
        "book_candidate": all(rules.values()),
    }


# ---------------------------------------------------------------------------------------------
# EOM-1 proxy and diagnostics
# ---------------------------------------------------------------------------------------------


def eom_proxy(sessions: Sequence[date], front: pd.Series, marks: pd.DataFrame) -> FloatArray:
    """EOM-1 proxy daily gross bp over ``sessions`` (ruling 18)."""
    s = list(sessions)
    month = [(d.year, d.month) for d in s]
    out = np.zeros(len(s))
    for i in range(1, len(s)):
        # sessions left in the month after i
        j = i
        while j + 1 < len(s) and month[j + 1] == month[i]:
            j += 1
        if j - i > 2:  # not E-2, E-1 or E
            continue
        if s[i] not in front.index:
            continue
        iid = int(front.loc[s[i]])
        p0 = mark(marks, s[i - 1], iid, "1500")
        p1 = mark(marks, s[i], iid, "1500")
        if np.isfinite(p0) and np.isfinite(p1):
            out[i] = yield_bp(p0, p1, DURATION["ZN"])
    return out


def persistence(days: Sequence[Day]) -> dict[str, Any]:
    """P(D+1 heavy | D heavy) vs the unconditional heavy share, by window of D (diagnostic 1)."""
    pos = {d.d: i for i, d in enumerate(days)}
    out: dict[str, Any] = {}
    for name, (lo, hi) in WINDOWS.items():
        ranked = [d for d in days if lo <= d.d <= hi and np.isfinite(d.p)]
        pairs = [
            (d.heavy, days[pos[d.nxt]].heavy)
            for d in ranked
            if d.nxt is not None and np.isfinite(days[pos[d.nxt]].p)
        ]
        n_h = sum(1 for a, _ in pairs if a)
        hh = sum(1 for a, b in pairs if a and b)
        base = float(np.mean([d.heavy for d in ranked])) if ranked else math.nan
        cond = hh / n_h if n_h else math.nan
        z = (cond - base) / math.sqrt(base * (1 - base) / n_h) if n_h and 0 < base < 1 else math.nan
        out[name] = {
            "ranked_days": len(ranked),
            "heavy_days": sum(d.heavy for d in ranked),
            "heavy_share": fin(base),
            "pairs_heavy_D": n_h,
            "p_next_heavy_given_heavy": fin(cond),
            "p_next_heavy_given_not_heavy": fin(
                sum(1 for a, b in pairs if not a and b) / max(1, len(pairs) - n_h)
            ),
            "z_vs_unconditional": fin(z),
        }
    return out


def oracle(
    days: Sequence[Day],
    marks: pd.DataFrame,
    front: pd.Series,
    excl: Mapping[str, frozenset[date]],
) -> dict[str, Any]:
    """Same-day moves on heavy and non-heavy D (diagnostic 2, not tradable)."""
    rows = []
    for dd in days:
        w = window_of(dd.d)
        if w is None or not np.isfinite(dd.p) or dd.d not in front.index:
            continue
        if dd.d in excl["fomc"] or dd.d in excl["auction"]:
            continue
        iid = int(front.loc[dd.d])
        a0, a1 = mark(marks, dd.d, iid, "1030"), mark(marks, dd.d, iid, "1230")
        b0, b1 = mark(marks, dd.d, iid, "1400"), mark(marks, dd.d, iid, "1500")
        pre = -yield_bp(a0, a1, DURATION["ZN"]) if np.isfinite(a0) and np.isfinite(a1) else None
        post = yield_bp(b0, b1, DURATION["ZN"]) if np.isfinite(b0) and np.isfinite(b1) else None
        rows.append((w, dd.heavy, pre, post))
    out: dict[str, Any] = {}
    for name in WINDOWS:
        res: dict[str, Any] = {}
        for label, flag in (("heavy", True), ("not_heavy", False)):
            for leg, k in (("short_1030_1230", 2), ("long_1400_1500", 3)):
                v = np.array(
                    [r[k] for r in rows if r[0] == name and r[1] == flag and r[k] is not None]
                )
                res[f"{label}_{leg}"] = {
                    "days": int(v.size),
                    "gross_bp_per_day": fin(v.mean()) if v.size else None,
                    "iid_t": fin(iid_t(v)),
                }
        for leg in ("short_1030_1230", "long_1400_1500"):
            a = [r for r in rows if r[0] == name]
            k = 2 if leg.startswith("short") else 3
            h = np.array([r[k] for r in a if r[1] and r[k] is not None])
            o = np.array([r[k] for r in a if not r[1] and r[k] is not None])
            if h.size > 2 and o.size > 2:
                se = math.sqrt(h.var(ddof=1) / h.size + o.var(ddof=1) / o.size)
                res[f"diff_t_{leg}"] = fin((h.mean() - o.mean()) / se) if se > 0 else None
        out[name] = res
    return out


def shelf_diag(days: Sequence[Day], sup: Supply) -> dict[str, Any]:
    """Excluded shelf CIKs and their FWP share per window of D (diagnostic 3)."""
    out: dict[str, Any] = {}
    for name, (lo, hi) in WINDOWS.items():
        ks = [eday(d.d) for d in days if lo <= d.d <= hi]
        ciks: set[int] = set()
        for k in ks:
            ciks |= sup.excluded_ciks.get(k, frozenset())
        rows = sum(sup.fwp_rows.get(k, 0) for k in ks)
        rows_x = sum(sup.fwp_rows_excluded.get(k, 0) for k in ks)
        cs = np.array([d.c for d in days if lo <= d.d <= hi and np.isfinite(d.c)])
        heavy_c = np.array([d.c for d in days if lo <= d.d <= hi and d.heavy])
        out[name] = {
            "business_days": len(ks),
            "distinct_excluded_ciks": len(ciks),
            "mean_excluded_fwp_filers_per_day": fin(
                float(np.mean([sup.excluded_filers.get(k, 0) for k in ks])) if ks else math.nan
            ),
            "fwp_rows_on_business_days": rows,
            "share_fwp_rows_by_excluded": fin(rows_x / rows if rows else math.nan),
            "business_days_without_any_filing": sum(1 for k in ks if k not in sup.any_filing_days),
            "c_mean": fin(float(cs.mean())) if cs.size else None,
            "c_median": fin(float(np.median(cs))) if cs.size else None,
            "c_mean_heavy": fin(float(heavy_c.mean())) if heavy_c.size else None,
        }
    return out


# ---------------------------------------------------------------------------------------------
# Run
# ---------------------------------------------------------------------------------------------


def sessions_in(sessions: Sequence[date], lo: date, hi: date) -> list[date]:
    """Sessions inside a closed interval."""
    return [d for d in sessions if lo <= d <= hi]


def load_costs() -> dict[str, float]:
    """desk-v1 round trip at 3k DV01 per root (never printed)."""
    table = desk_cost.load(DATA_DIR / "studies" / "l0b30" / "desk_cost.toml")
    return {r: table[r].round_trip_bp(K_DV01) for r in DURATION}


def by_window(
    trades: Sequence[Trade], sessions: Sequence[date], rt: float
) -> dict[str, dict[str, Any]]:
    """Window statistics of one arm."""
    return {
        name: window_stats(
            [t for t in trades if lo <= t.day <= hi], sessions_in(sessions, lo, hi), rt
        )
        for name, (lo, hi) in WINDOWS.items()
    }


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Rows for ``trials.jsonl`` (no nulls)."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 39 screen B (Claude); rulings in L0/claude/b39b/REPORT.md; ISSLOCK-1"

    def add(cid: str, sample: str, metric: str, value: Any, unit: str, *, n_obs: int) -> None:
        if value is None or isinstance(value, dict | list):
            return
        if isinstance(value, float) and not math.isfinite(value):
            return
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": float(value),
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": CODE_HASH,
                "status": "ok",
                "note": note,
            }
        )

    metrics = (
        ("events", "count"),
        ("gross_bp_per_event", "bp"),
        ("net_bp_per_event", "bp"),
        ("event_t_net", "t"),
        ("daily_floored_t_net", "t"),
        ("top5_share", "share"),
        ("gross_over_round_trip", "ratio"),
        ("stress_net_bp_per_event", "bp"),
        ("stress_daily_floored_t", "t"),
        ("corr_eom1_proxy", "corr"),
    )
    for arm in ARMS:
        for w, st in res["arms"][arm.cid]["windows"].items():
            for m, unit in metrics:
                add(arm.cid, w, m, st.get(m), unit, n_obs=st["events"])
        a = res["arms"][arm.cid]
        n_dev = a["windows"]["development"]["events"]
        add(arm.cid, "development", "holm_p", a["holm_p_dev"], "p", n_obs=n_dev)
        add(arm.cid, "development", "l0_pass", float(a["l0_gate"]["pass"]), "bool", n_obs=n_dev)
        add(
            arm.cid,
            "development",
            "book_candidate",
            float(a["admission"]["book_candidate"]),
            "bool",
            n_obs=n_dev,
        )
    for w, st in res["diagnostic_s3_entry_0835"].items():
        for m, unit in metrics[:5]:
            add(ARMS[3].cid, w, f"diag_entry0835_{m}", st.get(m), unit, n_obs=st["events"])
    for w, st in res["diagnostics"]["persistence"].items():
        n = st["pairs_heavy_D"]
        add(H1_ID, w, "diag_heavy_share", st["heavy_share"], "share", n_obs=st["ranked_days"])
        add(H1_ID, w, "diag_p_next_heavy_given_heavy", st["p_next_heavy_given_heavy"], "p", n_obs=n)
    for w, st in res["diagnostics"]["same_day_oracle_not_tradable"].items():
        for leg in ("heavy_short_1030_1230", "heavy_long_1400_1500"):
            x = st[leg]
            add(
                H1_ID,
                w,
                f"diag_oracle_{leg}_gross_bp",
                x["gross_bp_per_day"],
                "bp",
                n_obs=x["days"],
            )
            add(H1_ID, w, f"diag_oracle_{leg}_t", x["iid_t"], "t", n_obs=x["days"])
    for w, st in res["diagnostics"]["shelf_exclusion"].items():
        n = st["business_days"]
        add(H1_ID, w, "diag_excluded_ciks", st["distinct_excluded_ciks"], "count", n_obs=n)
        add(H1_ID, w, "diag_excluded_fwp_share", st["share_fwp_rows_by_excluded"], "share", n_obs=n)
    return rows


def run_arms(
    days: Sequence[Day],
    *,
    marks: Mapping[str, pd.DataFrame],
    fronts: Mapping[str, pd.Series],
    excl: Mapping[str, frozenset[date]],
    costs: Mapping[str, float],
    zn_proxy: FloatArray,
) -> dict[str, Any]:
    """Statistics, gates and Holm of the four registered arms (rulings 14-17)."""
    sessions = list(fronts["ZN"].index)
    arms: dict[str, Any] = {}
    dv_lo, dv_hi = WINDOWS["development"][0], WINDOWS["validation"][1]
    dv_mask = np.array([dv_lo <= d <= dv_hi for d in sessions])
    ps: dict[str, float] = {}
    for arm in ARMS:
        trades, skipped = arm_trades(arm, days, marks[arm.root], fronts[arm.root], excl)
        rt = costs[arm.root]
        stats = by_window(trades, sessions, rt)
        net_all = ledger(trades, sessions, np.array([t.gross - rt for t in trades]))
        for name, (lo, hi) in WINDOWS.items():
            m = np.array([lo <= d <= hi for d in sessions])
            stats[name]["corr_eom1_proxy"] = fin(corr(net_all[m], zn_proxy[m]))
        c_dv = corr(net_all[dv_mask], zn_proxy[dv_mask])
        subs = subperiods(trades, rt)
        arms[arm.cid] = {
            "windows": stats,
            "subperiods_dev": subs,
            "heavy_days_not_traded": {
                w: {k[1]: v for k, v in skipped.items() if k[0] == w} for w in WINDOWS
            },
            "l0_gate": l0_gate(stats["development"], subs),
            "admission": admission(stats, c_dv),
        }
        t_dev = stats["development"].get("daily_floored_t_net")
        ps[arm.cid] = p_two(math.nan if t_dev is None else t_dev)
    for cid, p in holm(ps).items():
        arms[cid]["p_two_dev"] = fin(ps[cid])
        arms[cid]["holm_p_dev"] = fin(p)
    return arms


def main() -> int:
    """Run the screen and write results.json and trials.jsonl."""
    filings = read_filings(EDGAR)
    sup = supply_count(filings)
    fronts = {r: load_rolls(r) for r in DURATION}
    sessions = list(fronts["ZN"].index)
    if list(fronts["ZF"].index) != sessions:
        msg = "ZF and ZN session calendars differ"
        raise ValueError(msg)
    bdays = business_days(sessions, from_eday(int(filings.day.min())))
    days = build_days(bdays, sup)
    bset = {eday(d) for d in bdays}
    fomc, auction = load_exclusions()
    excl = {"fomc": fomc, "auction": auction}
    costs = load_costs()

    # wanted (session, contract) pairs: trade days, oracle days, EOM-1 proxy days
    wanted: dict[str, dict[date, set[int]]] = {r: {} for r in DURATION}
    sess_pos = {d: i for i, d in enumerate(sessions)}
    for dd in days:
        for t in (dd.d, dd.nxt) if dd.heavy else (dd.d,):
            if t is not None and t in sess_pos and window_of(t) is not None:
                for r in DURATION:
                    wanted[r].setdefault(t, set()).add(int(fronts[r].loc[t]))
    for i, d in enumerate(sessions):  # 15:00 marks for the proxy (today and previous session)
        if i > 0:
            iid = int(fronts["ZN"].loc[d])
            wanted["ZN"].setdefault(d, set()).add(iid)
            wanted["ZN"].setdefault(sessions[i - 1], set()).add(iid)
    marks = {r: read_marks(r, wanted[r]) for r in DURATION}

    res: dict[str, Any] = {
        "batch": "L0 batch 39 (ISSLOCK-1), screen B",
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": CODE_HASH,
        "rulings": list(RULINGS),
        "units": "yield bp per USD 3k DV01 per event; desk-v1 two orders at 3k",
        "desk_v2": "reported" if os.environ.get("UST_DESK_V2_BP") else "not set; not reported",
        "data_checks": {
            "filings": dict(filings.counts),
            "first_filing_day": from_eday(int(filings.day.min())).isoformat(),
            "c_first_defined": from_eday(sup.first_defined).isoformat(),
            "first_ranked_day": min(d.d for d in days if np.isfinite(d.p)).isoformat(),
            "fwp_rows_on_non_business_days": sum(
                v for k, v in sup.fwp_rows.items() if k not in bset
            ),
            "zn_sessions": len(sessions),
            "business_days_total": len(bdays),
            "latest_loaded": {k: v.isoformat() for k, v in sorted(LOADED.items())},
        },
        "arms": {},
    }

    zn_proxy = eom_proxy(sessions, fronts["ZN"], marks["ZN"])
    res["arms"] = run_arms(
        days, marks=marks, fronts=fronts, excl=excl, costs=costs, zn_proxy=zn_proxy
    )
    d_tr, _ = arm_trades(DIAG_S3_0835, days, marks["ZN"], fronts["ZN"], excl)
    res["diagnostic_s3_entry_0835"] = by_window(d_tr, sessions, costs["ZN"])
    res["diagnostics"] = {
        "persistence": persistence(days),
        "same_day_oracle_not_tradable": oracle(days, marks["ZN"], fronts["ZN"], excl),
        "shelf_exclusion": shelf_diag(days, sup),
    }
    res["eom1_proxy_mean_bp_per_session"] = {
        name: fin(float(zn_proxy[[lo <= d <= hi for d in sessions]].mean()))
        for name, (lo, hi) in WINDOWS.items()
    }
    h1 = res["arms"][H1_ID]
    res["verdict"] = {
        "h1_l0_pass": h1["l0_gate"]["pass"],
        "h1_book_candidate": h1["admission"]["book_candidate"],
    }
    for what, last in LOADED.items():
        if last >= SEAL:
            msg = f"{what} loaded {last}"
            raise SealError(msg)
    res["data_checks"]["latest_loaded"] = {k: v.isoformat() for k, v in sorted(LOADED.items())}

    (OUT / "results.json").write_text(json.dumps(res, indent=2, default=str) + "\n")
    rows = trial_rows(res)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(json.dumps({"verdict": res["verdict"], "trial_rows": len(rows)}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
