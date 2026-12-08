# ruff: noqa: PLR0912, PLR0915
"""L0 batch 31 screen A (Claude): SETREV-1, CLOSE16-1, LDNFIX-1 and SWEEP-1 on 1-second bars.

Binding cards: ``research/signals/L0/batch_2026-12-08_b31_clocks.md`` and the card sections Rank 1,
2, 4 and 6 of ``research/ideas/gap_scan_2026-12-08/CARDS.md``. The numbered rulings are in
``REPORT.md`` (written before any return was computed). Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b31a/run_b31a.py

Reads ``data/norm/v1/ohlcv-1s`` (ZN, UB, ZF, ZB, TN) and ``ohlcv-1m`` (ES) for partition years up
to 2024 only, filtered on ``session_date < 2025-01-01`` before loading. Writes ``results.json`` and
``trials.jsonl`` next to this file: aggregates only, no price level, no trade ledger, no cost
parameter.
"""

import hashlib
import json
import math
from collections import deque
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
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
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.cashrv.windows import EARLY_CLOSES
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.eval import desk_cost

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
LONDON: Final = ZoneInfo("Europe/London")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
SEAL: Final = date(2025, 1, 1)
LAST_YEAR: Final = 2024
FIRST_YEAR: Final = 2010
DECISION_K: Final = 3.0
DURATION: Final[dict[str, float]] = {"ZF": 4.5, "ZN": 6.3, "TN": 8.4, "ZB": 15.0, "UB": 22.0}
TICK: Final[dict[str, float]] = {
    "ZF": 1 / 128,
    "ZN": 1 / 64,
    "TN": 1 / 64,
    "ZB": 1 / 32,
    "UB": 1 / 32,
}
POINT_USD: Final = 1000.0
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
Z_N: Final = 60
Z_MIN: Final = 2.0
STALE_S: Final = 300
FILL_WAIT_S: Final = 60
S2_FIT_N: Final = 250
SWEEP_HIST: Final = 20
SWEEP_Q: Final = 0.999
SWEEP_GAP_S: Final = 30 * 60
SWEEP_HOLD_S: Final = 600
SWEEP_LAST_S: Final = 16 * 3600 + 50 * 60
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
BEST_N: Final = 5
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
NS: Final = 1_000_000_000
SPECIAL_EARLY: Final = frozenset({date(2012, 10, 29), date(2012, 10, 30), date(2018, 12, 5)})
DQ_GAPS: Final = frozenset(
    {date(2014, 10, 3), date(2020, 2, 27), date(2020, 2, 28), date(2020, 6, 30)}
)
SEALED_MAX: list[date] = []  # latest session date loaded (seal evidence; checked by a test)


def hms(text: str) -> int:
    """Seconds after New York midnight of ``"HH:MM"`` or ``"HH:MM:SS"``."""
    t = time.fromisoformat(text)
    return t.hour * 3600 + t.minute * 60 + t.second


CLOCKS: Final[dict[str, int]] = {
    name: hms(text)
    for name, text in {
        "0820": "08:20",
        "1055": "10:55",
        "1100": "11:00",
        "110030": "11:00:30",
        "1130": "11:30",
        "1155": "11:55",
        "1200": "12:00",
        "120030": "12:00:30",
        "1230": "12:30",
        "1455": "14:55",
        "145959": "14:59:59",
        "1500": "15:00",
        "150005": "15:00:05",
        "150030": "15:00:30",
        "1501": "15:01",
        "1505": "15:05",
        "1515": "15:15",
        "1530": "15:30",
        "1555": "15:55",
        "155959": "15:59:59",
        "1600": "16:00",
        "160030": "16:00:30",
        "1615": "16:15",
        "1645": "16:45",
        "1659": "16:59",
        "1700": "17:00",
    }.items()
}


# ---------------------------------------------------------------------------------------------
# Calendars
# ---------------------------------------------------------------------------------------------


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
    """SIFMA's recurring 14:00 early closes of one year (ruling 8b).

    Thursday before Good Friday, Friday before Memorial Day, the day after Thanksgiving and the
    last weekday before the observed July 4, Christmas and New Year holidays (a Saturday New Year is
    not observed on the Friday).
    """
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
    rule = set().union(*(sifma_early_closes(y) for y in range(FIRST_YEAR, 2018)))
    rule = {d for d in rule if d.year < 2018}
    listed = {d for d in EARLY_CLOSES if d.year <= LAST_YEAR}
    return frozenset(rule | listed | SPECIAL_EARLY)


def option_expiry_fridays(first: int, last: int) -> frozenset[date]:
    """Monthly Treasury option expiries (ruling 13): last Friday >= 2 business days before LBD."""
    hol = USFederalHolidayCalendar().holidays(f"{first}-01-01", f"{last + 1}-12-31")
    hdays = np.array(hol.to_numpy().astype("datetime64[D]"))
    out: set[date] = set()
    for y in range(first, last + 1):
        for m in range(1, 13):
            end = np.datetime64(date(y, m, 1) + pd.offsets.MonthEnd(0), "D")
            lbd = np.busday_offset(end, 0, roll="backward", holidays=hdays)
            d = lbd
            while True:
                d = d - np.timedelta64(1, "D")
                dd = pd.Timestamp(d).date()
                if dd.weekday() == 4 and np.busday_count(d, lbd, holidays=hdays) >= 2:
                    out.add(dd)
                    break
    return frozenset(out)


def _hm_text(text: str) -> int:
    """Seconds after midnight of ``"HH:MM"`` or ``"HH:MM AM/PM"``."""
    s = str(text).strip()
    if s.endswith(("AM", "PM")):
        return hms(datetime.strptime(s, "%I:%M %p").strftime("%H:%M"))
    return hms(s)


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendars:
    """Event calendars read once (dates are New York calendar dates)."""

    fomc: frozenset[date]
    early: frozenset[date]
    expiry: frozenset[date]
    fed_ops: Mapping[date, tuple[int, ...]]  # operation date -> close times (s after midnight)
    buybacks: Mapping[date, tuple[int, ...]]
    auctions: Mapping[date, tuple[int, ...]]  # note/bond auction date -> closing times
    coupon_announce: frozenset[date]


def _times_by_date(dates: Iterable[Any], times: Iterable[Any]) -> dict[date, tuple[int, ...]]:
    """Group parsed close times by date."""
    out: dict[date, list[int]] = {}
    for d, t in zip(dates, times, strict=True):
        if pd.isna(t) or str(t).strip() in {"", "null"}:
            continue
        out.setdefault(pd.Timestamp(d).date(), []).append(_hm_text(str(t)))
    return {k: tuple(v) for k, v in out.items()}


def load_calendars() -> Calendars:
    """Read the calendars named in the cards (rulings 8, 13, 16, 17, 19)."""
    cal = REPO_ROOT / "configs" / "calendars"
    fomc = pd.read_csv(cal / "fomc_events.csv")
    ops = pd.read_csv(DATA_DIR / "ops" / "fed_tsy_ops.csv", comment="#")
    bb = pd.read_csv(DATA_DIR / "ops" / "tsy_buybacks.csv", comment="#")
    auc = pd.read_csv(cal / "treasury_auctions_notes_bonds.csv")
    sec = pd.read_parquet(DATA_DIR / "cash" / "securities" / "auctions.parquet")
    coupon = sec[sec["security_type"].isin(["note", "bond", "tips", "frn"])]
    return Calendars(
        fomc=frozenset(pd.to_datetime(fomc["date"]).dt.date),
        early=early_close_list(),
        expiry=option_expiry_fridays(FIRST_YEAR, LAST_YEAR),
        fed_ops=_times_by_date(ops["operationDate"], ops["closeTime"]),
        buybacks=_times_by_date(bb["operation_date"], bb["operation_close_time_est"]),
        auctions=_times_by_date(auc["auction_date"], auc["closing_time_comp"]),
        coupon_announce=frozenset(pd.to_datetime(coupon["announcement_date"]).dt.date),
    )


# ---------------------------------------------------------------------------------------------
# One-second tape
# ---------------------------------------------------------------------------------------------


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


def read_year(
    root: str, year: int, fronts: Mapping[int, int], *, schema: str = "ohlcv-1s"
) -> tuple[Tape, pd.DataFrame]:
    """One session-year of a root: front tape and all-instrument 14:55-15:00 last prices.

    Partitions after 2024 are never opened; rows are filtered on session year and the seal at
    read time (ruling: seal).

    Returns:
        The front-contract tape and a frame ``sess, iid, px1500`` (last close before 15:00:00 New
        York, bar within 300 s) of every instrument.
    """
    if year > LAST_YEAR:
        msg = f"year {year} is sealed"
        raise AssertionError(msg)
    base = DATA_DIR / "norm" / "v1" / schema / f"root={root}"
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
    # all-instrument 15:00 prices (for same-contract previous-session returns)
    usess = np.unique(sess)
    t1500 = dict(zip(usess.tolist(), ny_ts(usess, CLOCKS["1500"]).tolist(), strict=True))
    row_t = np.array([t1500[s] for s in usess], dtype=np.int64)[np.searchsorted(usess, sess)]
    win = (ts < row_t) & (ts >= row_t - STALE_S * NS)
    p15 = (
        pd.DataFrame({"sess": sess[win], "iid": iid[win], "px1500": cl[win]})
        .groupby(["sess", "iid"], sort=True)
        .last()
        .reset_index()
    )
    want = np.array([fronts.get(int(s), -1) for s in usess], dtype=np.int64)[
        np.searchsorted(usess, sess)
    ]
    keep = iid == want
    tape = Tape(ts=ts[keep], cl=cl[keep], vol=vol[keep], sess=sess[keep])
    return tape, p15


def px_before(tape: Tape, q_sess: IntArray, q_ts: IntArray) -> tuple[FloatArray, IntArray]:
    """Close and start of the last bar starting before ``q_ts`` in session ``q_sess`` (ruling 1).

    Returns NaN and -1 where the session has no such bar.
    """
    i = np.searchsorted(tape.ts, q_ts, side="left") - 1
    j = np.maximum(i, 0)
    ok = (i >= 0) & (tape.sess[j] == q_sess) if len(tape.ts) else np.zeros(len(q_ts), bool)
    px = np.where(ok, tape.cl[j] if len(tape.ts) else np.nan, np.nan)
    tb = np.where(ok, tape.ts[j] if len(tape.ts) else -1, -1)
    return np.asarray(px, dtype=float), np.asarray(tb, dtype=np.int64)


def px_after(tape: Tape, q_sess: IntArray, q_ts: IntArray) -> tuple[FloatArray, IntArray]:
    """Close and start of the first bar starting at or after ``q_ts`` in session ``q_sess``."""
    n = len(tape.ts)
    i = np.searchsorted(tape.ts, q_ts, side="left")
    j = np.minimum(i, max(n - 1, 0))
    ok = (i < n) & (tape.sess[j] == q_sess) if n else np.zeros(len(q_ts), bool)
    px = np.where(ok, tape.cl[j] if n else np.nan, np.nan)
    ta = np.where(ok, tape.ts[j] if n else -1, -1)
    return np.asarray(px, dtype=float), np.asarray(ta, dtype=np.int64)


def fill_entry(
    tape: Tape, q_sess: IntArray, t_dec: IntArray, t_entry: IntArray
) -> tuple[FloatArray, IntArray]:
    """Entry under ruling 4: px(E) if printed at or after the decision, else next trade <= 60 s."""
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
    """Exit price px(X); the entry price when no trade follows the entry bar (ruling 4)."""
    pb, tb = px_before(tape, q_sess, t_exit)
    return np.asarray(np.where((tb > t_in) & np.isfinite(pb), pb, px_in), dtype=float)


# ---------------------------------------------------------------------------------------------
# Per-session clock table
# ---------------------------------------------------------------------------------------------


@dataclass(slots=True, kw_only=True)
class RootDays:
    """Per-session values of one root, keyed by epoch day (sorted)."""

    root: str
    days: IntArray = field(default_factory=lambda: np.empty(0, np.int64))
    px: dict[str, FloatArray] = field(default_factory=dict)  # px(T) per clock, NaN if stale
    tb: dict[str, IntArray] = field(default_factory=dict)  # bar start of px(T)
    entry: dict[str, FloatArray] = field(default_factory=dict)  # entry fills keyed "dec>entry"
    tentry: dict[str, IntArray] = field(default_factory=dict)
    exit_px: dict[str, FloatArray] = field(default_factory=dict)  # keyed "dec>entry>exit"
    p15: pd.DataFrame = field(default_factory=pd.DataFrame)


ENTRIES: Final[tuple[tuple[str, str], ...]] = (
    ("1500", "150030"),
    ("1500", "150005"),
    ("1500", "1501"),
    ("1600", "160030"),
    ("1100", "110030"),
    ("1200", "120030"),
)
EXITS: Final[dict[str, tuple[str, ...]]] = {
    "1500>150030": ("1505", "1515", "1530", "1600"),
    "1500>150005": ("1515",),
    "1500>1501": ("1515",),
    "1600>160030": ("1615", "1645", "1659"),
    "1100>110030": ("1130",),
    "1200>120030": ("1230",),
}


def build_days(root: str, years: Iterable[int]) -> RootDays:
    """Clock prices, entry and exit fills for every session of a root (rulings 1-4)."""
    fronts = front_map(root)
    out = RootDays(root=root)
    days_l: list[IntArray] = []
    px_l: dict[str, list[FloatArray]] = {k: [] for k in CLOCKS}
    tb_l: dict[str, list[IntArray]] = {k: [] for k in CLOCKS}
    en_l: dict[str, list[FloatArray]] = {}
    te_l: dict[str, list[IntArray]] = {}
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
        for dec, ent in ENTRIES:
            key = f"{dec}>{ent}"
            p_in, t_in = fill_entry(tape, days, qt[dec], qt[ent])
            en_l.setdefault(key, []).append(p_in)
            te_l.setdefault(key, []).append(t_in)
            for ex in EXITS[key]:
                ex_l.setdefault(f"{key}>{ex}", []).append(fill_exit(tape, days, qt[ex], p_in, t_in))
    out.days = np.concatenate(days_l) if days_l else np.empty(0, np.int64)
    for k in CLOCKS:
        tb = np.concatenate(tb_l[k])
        p = np.concatenate(px_l[k])
        t_clock = ny_ts(out.days, CLOCKS[k])
        fresh = (tb >= 0) & (t_clock - tb <= STALE_S * NS)
        out.px[k] = np.where(fresh, p, np.nan)
        out.tb[k] = tb
    out.entry = {k: np.concatenate(v) for k, v in en_l.items()}
    out.tentry = {k: np.concatenate(v) for k, v in te_l.items()}
    out.exit_px = {k: np.concatenate(v) for k, v in ex_l.items()}
    out.p15 = pd.concat(p15_l, ignore_index=True) if p15_l else pd.DataFrame()
    return out


def es_days(years: Iterable[int]) -> pd.Series:
    """ES front log change px(16:00) / px(15:50) per session from 1-minute bars (ruling 16)."""
    fronts = front_map("ES")
    vals: dict[int, float] = {}
    for y in years:
        tape, _ = read_year("ES", y, fronts, schema="ohlcv-1m")
        if len(tape.ts) == 0:
            continue
        days = np.unique(tape.sess)
        t50, t60 = ny_ts(days, hms("15:50")), ny_ts(days, hms("16:00"))
        p50, b50 = px_before(tape, days, t50)
        p60, b60 = px_before(tape, days, t60)
        ok = (b50 >= 0) & (b60 >= 0) & (t50 - b50 <= STALE_S * NS) & (t60 - b60 <= STALE_S * NS)
        for d, a, b, o in zip(days, p50, p60, ok, strict=True):
            if o and a > 0 and b > 0:
                vals[int(d)] = math.log(b / a) * 1e4
    return pd.Series(vals, dtype=float)


# ---------------------------------------------------------------------------------------------
# Sessions, exclusions, z
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionInfo:
    """Session list (ruling 7) and the common exclusions (ruling 8)."""

    days: IntArray  # trading sessions (epoch days), sorted
    common_bad: frozenset[int]
    month_end: Mapping[int, int]  # session -> k where 0 = E, 1 = E-1, ...; only k <= 3
    month_first: frozenset[int]
    reasons: Mapping[str, int]


def session_info(zn: RootDays, cal: Calendars) -> SessionInfo:
    """Trading sessions from ZN bars and the common exclusion set."""
    t0820 = ny_ts(zn.days, CLOCKS["0820"])
    t1500 = ny_ts(zn.days, CLOCKS["1500"])
    # a bar in [08:20, 15:00): px_before(15:00) exists with start >= 08:20
    has_day = (zn.tb["1500"] >= t0820) & (zn.tb["1500"] < t1500)
    anyset = set(zn.days[has_day].tolist())
    # CME holiday and early-close sessions: the last bar before 17:00 starts before 15:00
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
    fomc = {day_num(d) for d in cal.fomc}
    sifma = {day_num(d) for d in cal.early}
    dq = {day_num(d) for d in DQ_GAPS}
    bad = (fomc | sifma | early_bars | eves | dq) & dayset
    ser = pd.Series(days, index=pd.to_datetime(days * 86400 * NS))
    month_end: dict[int, int] = {}
    first: set[int] = set()
    for _, g in ser.groupby([ser.index.year, ser.index.month]):
        v = g.to_numpy()
        first.add(int(v[0]))
        for k in range(4):
            if len(v) > k:
                month_end[int(v[-1 - k])] = k
    reasons = {
        "fomc": len(fomc & dayset),
        "sifma_early": len(sifma & dayset),
        "cme_early_bars": len(early_bars),
        "closure_eve": len(eves),
        "data_quality": len(dq & dayset),
        "excluded_total": len(bad),
        "sessions": len(days),
    }
    return SessionInfo(
        days=days,
        common_bad=frozenset(bad),
        month_end=month_end,
        month_first=frozenset(first),
        reasons=reasons,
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
    """Z = s / sd of the previous 60 history sessions (ruling 9); NaN outside ``trade_ok``."""
    h = hist_ok & np.isfinite(s)
    sd = rolling_sd_before(days[h], s[h], days)
    z = s / sd
    return np.where(trade_ok & np.isfinite(s) & (sd > 0), z, np.nan)


def ybp(p1: FloatArray, p0: FloatArray, root: str) -> FloatArray:
    """Yield-bp equivalent of a price change (positive = price up): 1e4 (p1/p0 - 1) / D."""
    return np.asarray((p1 / p0 - 1.0) * 1e4 / DURATION[root], dtype=float)


def stress_bp(px: FloatArray, root: str) -> FloatArray:
    """One tick plus USD 1.25 per contract, each side, round trip, bp of yield (ruling 11)."""
    tick = 2.0 * TICK[root] / px * 1e4 / DURATION[root]
    fee = 2.0 * FEE_USD_SIDE / (px * POINT_USD * DURATION[root] * 1e-4)
    return np.asarray(tick + fee, dtype=float)


# ---------------------------------------------------------------------------------------------
# Trades
# ---------------------------------------------------------------------------------------------

TRADE_COLS: Final = ["sess", "side", "gross", "cost", "stress"]


def trades_frame(
    sess: IntArray, side: FloatArray, gross: FloatArray, cost: FloatArray, stress: FloatArray
) -> pd.DataFrame:
    """Trade table (no prices): session, side, gross bp, desk cost bp, stress cost bp."""
    ok = np.isfinite(gross) & np.isfinite(side) & (side != 0)
    return pd.DataFrame(
        {
            "sess": sess[ok],
            "side": side[ok],
            "gross": gross[ok],
            "cost": cost[ok],
            "stress": stress[ok],
        }
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class ClockSpec:
    """One clock-card arm on one root."""

    root: str
    s_from: str
    s_to: str
    entry: str  # key "dec>entry"
    exit: str


def clock_arm(
    rd: RootDays,
    spec: ClockSpec,
    hist_ok: BoolArray,
    trade_ok: BoolArray,
    rt_bp: float,
    *,
    s_override: FloatArray | None = None,
    extra_ok: BoolArray | None = None,
) -> pd.DataFrame:
    """Trades of a fade-the-push clock rule: side = -sign(s) when |z| >= 2 (rulings 1-4, 9)."""
    s = ybp(rd.px[spec.s_to], rd.px[spec.s_from], spec.root) if s_override is None else s_override
    z = zscores(rd.days, s, hist_ok, trade_ok)
    fire = np.isfinite(z) & (np.abs(z) >= Z_MIN) & (s != 0)
    if extra_ok is not None:
        fire &= extra_ok
    side = np.where(fire, -np.sign(s), np.nan)
    p_in = rd.entry[spec.entry]
    p_out = rd.exit_px[f"{spec.entry}>{spec.exit}"]
    gross = side * ybp(p_out, p_in, spec.root)
    return trades_frame(rd.days, side, gross, np.full(len(s), rt_bp), stress_bp(p_in, spec.root))


def align(rd: RootDays, days: IntArray, arr: FloatArray) -> FloatArray:
    """Values of ``arr`` (indexed like ``rd.days``) on ``days`` (NaN where absent)."""
    m = pd.Series(arr, index=rd.days)
    return np.asarray(m.reindex(days).to_numpy(), dtype=float)


def london_secs(d: int) -> int:
    """New York seconds after midnight of 16:00 London on epoch day ``d`` (ruling 17)."""
    dt = datetime.combine(num_day(d), time(16, 0), tzinfo=LONDON).astimezone(NY)
    return dt.hour * 3600 + dt.minute * 60


def mask_days(days: IntArray, good: Callable[[int], bool]) -> BoolArray:
    """Boolean mask of ``days`` for a predicate."""
    return np.array([good(int(d)) for d in days], dtype=bool)


# ---------------------------------------------------------------------------------------------
# SWEEP-1
# ---------------------------------------------------------------------------------------------


def sweep_bad_windows(day: date, cal: Calendars) -> list[tuple[int, int]]:
    """Excluded event windows of a session date in New York seconds (ruling 19, daytime part)."""
    w = [
        (hms("08:25"), hms("08:35")),
        (hms("09:55"), hms("10:05")),
        (hms("14:55"), hms("15:05")),
    ]
    w.extend((c - 300, c + 420) for c in cal.auctions.get(day, ()))
    w.extend((c - 300, c + 300) for c in cal.fed_ops.get(day, ()))
    w.extend((c - 300, c + 300) for c in cal.buybacks.get(day, ()))
    return w


def sweep_root(
    root: str,
    years: Iterable[int],
    eligible: frozenset[int],
    cal: Calendars,
    rt_bp: float,
) -> dict[str, pd.DataFrame]:
    """SWEEP-1 trades (H1 entry t+6 s; S2 entry t+61 s) for one root (rulings 6, 18, 19)."""
    fronts = front_map(root)
    hist: deque[dict[int, FloatArray]] = deque(maxlen=SWEEP_HIST)
    rows: dict[str, list[pd.DataFrame]] = {"t6": [], "t61": []}
    tick2 = 2.0 * TICK[root] - 1e-9
    n_cand = 0
    for y in years:
        tape, _ = read_year(root, y, fronts)
        if len(tape.ts) == 0:
            continue
        ny = pd.DatetimeIndex(tape.ts).tz_localize("UTC").tz_convert(NY)
        tod = np.asarray(ny.hour * 3600 + ny.minute * 60 + ny.second, dtype=np.int64)
        hour = np.asarray(ny.hour, dtype=np.int64)
        nyday = np.asarray(
            ny.tz_localize(None).normalize().as_unit("s").asi8 // 86400, dtype=np.int64
        )
        # ruling 6: keep bars from 18:00 of the previous day to 17:00 of the session date
        own = ((nyday == tape.sess) & (tod < hms("17:00"))) | (
            (nyday == tape.sess - 1) & (tod >= hms("18:00"))
        )
        bounds = np.flatnonzero(np.diff(tape.sess)) + 1
        starts = np.concatenate([[0], bounds])
        ends = np.concatenate([bounds, [len(tape.sess)]])
        for a, b in zip(starts, ends, strict=True):
            d = int(tape.sess[a])
            idx = np.arange(a, b)[own[a:b]]
            if len(idx) < 2:
                continue
            ts, cl, vol = tape.ts[idx], tape.cl[idx], tape.vol[idx]
            hr, td, nd = hour[idx], tod[idx], nyday[idx]
            if d in eligible and len(hist) == SWEEP_HIST:
                dp = np.concatenate([[np.nan], np.diff(cl)])
                cand = np.flatnonzero(np.abs(dp) >= tick2)
                n_cand += len(cand)
                if len(cand):
                    thr: dict[int, float] = {}
                    for h in np.unique(hr[cand]).tolist():
                        pool = [hh[h] for hh in hist if h in hh]
                        thr[h] = (
                            float(np.quantile(np.concatenate(pool), SWEEP_Q)) if pool else np.inf
                        )
                    bad = sweep_bad_windows(num_day(d), cal)
                    last_t = -(10**18)
                    ev: list[int] = []
                    for i in cand.tolist():
                        if vol[i] < thr[int(hr[i])]:
                            continue
                        t_s = int(td[i])
                        if nd[i] == d:
                            if t_s >= SWEEP_LAST_S or any(lo <= t_s <= hi for lo, hi in bad):
                                continue
                        elif t_s < hms("18:05"):  # 18:00-18:05 reopen (previous day evening)
                            continue
                        if ts[i] - last_t < SWEEP_GAP_S * NS:
                            continue
                        ev.append(i)
                        last_t = int(ts[i])
                    if ev:
                        sub = Tape(ts=ts, cl=cl, vol=vol, sess=np.full(len(ts), d, np.int64))
                        e = np.asarray(ev, dtype=np.int64)
                        t0 = ts[e]
                        q = np.full(len(e), d, np.int64)
                        side = -np.sign(dp[e])
                        for key, lag in (("t6", 6), ("t61", 61)):
                            p_in, t_in = fill_entry(sub, q, t0 + NS, t0 + lag * NS)
                            p_out = fill_exit(sub, q, t0 + SWEEP_HOLD_S * NS, p_in, t_in)
                            gross = side * ybp(p_out, p_in, root)
                            rows[key].append(
                                trades_frame(
                                    q, side, gross, np.full(len(e), rt_bp), stress_bp(p_in, root)
                                )
                            )
            if d in eligible:
                hist.append({int(h): vol[hr == h] for h in np.unique(hr)})
    out = {
        k: pd.concat(v, ignore_index=True) if v else pd.DataFrame(columns=TRADE_COLS)
        for k, v in rows.items()
    }
    out["_n_cand"] = pd.DataFrame({"n": [n_cand]})
    return out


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
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (ruling 20)."""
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


def window_days(all_days: IntArray, name: str) -> IntArray:
    """Sessions of a window."""
    lo, hi = WINDOWS[name]
    return all_days[(all_days >= day_num(lo)) & (all_days <= day_num(hi))]


def daily_series(tr: pd.DataFrame, days: IntArray, col: str = "net") -> FloatArray:
    """Per-session sum of ``col`` on ``days``, zero where no trade (ruling 20)."""
    s = tr.groupby("sess")[col].sum() if len(tr) else pd.Series(dtype=float)
    return np.asarray(s.reindex(days, fill_value=0.0).to_numpy(), dtype=float)


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if np.isfinite(x) else math.nan


def window_stats(tr: pd.DataFrame, days: IntArray) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only)."""
    tr = tr[np.isin(tr["sess"], days)].copy()
    tr["net"] = tr["gross"] - tr["cost"]
    tr["net_stress"] = tr["gross"] - tr["stress"]
    n = len(tr)
    daily = daily_series(tr, days)
    out: dict[str, Any] = {"trades": n, "sessions": len(days)}
    if n == 0:
        out |= {"gross": math.nan, "net": math.nan, "t_floored": math.nan, "t_iid_trade": math.nan}
        return out
    yrs = pd.to_datetime(tr["sess"] * 86400 * NS).dt.year
    by_year = tr.groupby(yrs.to_numpy())["net"].agg(["size", "mean", "sum"])
    total = float(tr["net"].sum())
    best = np.sort(daily)[::-1]
    ex5 = np.sort(daily)[: max(len(daily) - BEST_N, 0)]
    out |= {
        "gross": r4(tr["gross"].mean()),
        "net": r4(tr["net"].mean()),
        "net_stress": r4(tr["net_stress"].mean()),
        "t_floored": r4(floored_t(daily)),
        "t_floored_stress": r4(floored_t(daily_series(tr, days, "net_stress"))),
        "t_iid_trade": r4(iid_t(tr["net"].to_numpy())),
        "t_gross_floored": r4(floored_t(daily_series(tr, days, "gross"))),
        "sd_net_trade": r4(tr["net"].std(ddof=1)) if n > 1 else math.nan,
        "hit_rate": r4((tr["net"] > 0).mean()),
        "net_sum": r4(total),
        "daily_mean": r4(daily.mean()),
        "daily_mean_ex_best5": r4(ex5.mean()) if len(ex5) else math.nan,
        "top5_share": r4(best[:BEST_N].sum() / total) if total > 0 else math.nan,
        "long": {
            "n": int((tr["side"] > 0).sum()),
            "net": r4(tr.loc[tr["side"] > 0, "net"].mean()) if (tr["side"] > 0).any() else math.nan,
        },
        "short": {
            "n": int((tr["side"] < 0).sum()),
            "net": r4(tr.loc[tr["side"] < 0, "net"].mean()) if (tr["side"] < 0).any() else math.nan,
        },
        "by_year": {
            str(y): {"n": int(r["size"]), "net": r4(r["mean"]), "share": r4(r["sum"] / total)}
            for y, r in by_year.iterrows()
        },
        "max_year_share": r4(float((by_year["sum"] / total).max())) if total > 0 else math.nan,
        "trades_per_year": r4(n / (len(days) / 252.0)),
    }
    return out


def l0_gates(dev: Mapping[str, Any], tr_dev: pd.DataFrame, rt_bp: float) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling 21)."""
    if dev["trades"] == 0:
        return {"pass": False, "underpowered": True, "verdict": "no trades"}
    net = tr_dev["gross"] - tr_dev["cost"]
    yrs = pd.to_datetime(tr_dev["sess"] * 86400 * NS).dt.year.to_numpy()
    sub = {
        k: r4(float(net[(yrs >= a) & (yrs <= b)].mean()))
        if ((yrs >= a) & (yrs <= b)).any()
        else math.nan
        for k, (a, b) in SUBPERIODS.items()
    }
    pos = sum(1 for v in sub.values() if np.isfinite(v) and v > 0)
    sd = float(net.std(ddof=1)) if len(net) > 1 else math.nan
    mde = 2.0 * sd / math.sqrt(4.0 * dev["trades_per_year"]) if dev["trades_per_year"] else math.nan
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross"] >= GROSS_MULTIPLE * rt_bp),
        "val_mde_le_dev_mean": bool(np.isfinite(mde) and mde <= dev["net"]),
    }
    under = dev["trades"] < UNDERPOWERED_N
    ok = all(g.values())
    verdict = ("pass, underpowered: review" if under else "pass") if ok else "fail"
    return {
        "gates": g,
        "subperiod_net": sub,
        "val_mde": r4(mde),
        "gross_over_rt": r4(dev["gross"] / rt_bp),
        "underpowered": under,
        "pass": ok and not under,
        "verdict": verdict,
    }


def book_checks(st: Mapping[str, Mapping[str, Any]], eom_corr: float) -> dict[str, Any]:
    """Batch 16 admission plus the recent check (ruling 22)."""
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
        "recent_net_gt_0": pos(rec.get("net", math.nan)),
    }
    return {"checks": c, "candidate": all(c.values()), "eom_corr_devval": r4(eom_corr)}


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
    """desk-v1 round trip at USD 3k DV01 per root (ruling 11); never written out."""
    a = desk_cost.parse((DATA_DIR / "studies" / "l0b30" / "desk_cost.toml").read_text())
    b = desk_cost.parse((DATA_DIR / "studies" / "l0b11" / "desk_cost.toml").read_text())
    for r in ("ZF", "ZN", "ZB"):
        if a[r] != b[r]:
            msg = f"desk tables differ for {r}"
            raise AssertionError(msg)
    src = {"ZF": a, "ZN": a, "ZB": a, "UB": b, "TN": b}
    return {r: float(t[r].round_trip_bp(DECISION_K)) for r, t in src.items()}


def eom_proxy(zn: RootDays, info: SessionInfo) -> FloatArray:
    """EOM-1 proxy daily series on ``info.days`` (ruling 23)."""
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


def prev_same_contract(rd: RootDays, info: SessionInfo) -> FloatArray:
    """Previous session's px(15:00:00) of this session's front (NaN if absent), on ``rd.days``."""
    fronts = front_map(rd.root)
    p15 = rd.p15.set_index(["sess", "iid"])["px1500"]
    pos = np.searchsorted(info.days, rd.days, side="left") - 1
    out = np.full(len(rd.days), np.nan)
    for i, (d, k) in enumerate(zip(rd.days.tolist(), pos.tolist(), strict=True)):
        if k >= 0:
            out[i] = p15.get((int(info.days[k]), fronts.get(d)), math.nan)
    return out


def s2_residual(days: IntArray, s: FloatArray, dm: FloatArray, ok: BoolArray) -> FloatArray:
    """SETREV-1 S2 z of the residual of s on the day's move (ruling 14); NaN where none."""
    good = ok & np.isfinite(s) & np.isfinite(dm)
    gi = np.flatnonzero(good)
    z = np.full(len(days), np.nan)
    for j, i in enumerate(gi.tolist()):
        if j < S2_FIT_N:
            continue
        fit = gi[j - S2_FIT_N : j]
        x, y = dm[fit], s[fit]
        b, a = np.polyfit(x, y, 1)
        prev = gi[j - Z_N : j]
        res_prev = s[prev] - (a + b * dm[prev])
        sd = float(np.std(res_prev, ddof=1))
        res = s[i] - (a + b * dm[i])
        z[i] = res / sd if sd > 0 else np.nan
    return z


def main() -> None:
    """Run every arm and write ``results.json`` and ``trials.jsonl``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    cal = load_calendars()
    rt = desk_round_trips()
    years = range(FIRST_YEAR, LAST_YEAR + 1)
    rd = {r: build_days(r, years) for r in ("ZN", "UB", "ZF", "ZB")}
    rd["TN"] = build_days("TN", range(TN_START.year, LAST_YEAR + 1))
    info = session_info(rd["ZN"], cal)
    sessions = set(info.days.tolist())

    def base_ok(r: RootDays, extra: Callable[[int], bool] | None = None) -> BoolArray:
        lo = day_num(WINDOWS["development"][0])
        return mask_days(
            r.days,
            lambda d: (
                d in sessions
                and d not in info.common_bad
                and d >= lo
                and (extra is None or extra(d))
            ),
        )

    arms: dict[str, pd.DataFrame] = {}
    arm_rt: dict[str, float] = {}

    # ---- SETREV-1
    def setrev(root: str, entry: str = "1500>150030", exit_: str = "1515") -> ClockSpec:
        return ClockSpec(root=root, s_from="1455", s_to="145959", entry=entry, exit=exit_)

    for root, name in (("ZN", "SETREV-1/H1/zn"), ("UB", "SETREV-1/S1/ub")):
        r = rd[root]
        ok = base_ok(r)
        arms[name] = clock_arm(r, setrev(root), ok, ok, rt[root])
        arm_rt[name] = rt[root]
    zn = rd["ZN"]
    ok_zn = base_ok(zn)
    for ex in ("1505", "1530", "1600"):
        k = f"SETREV-1/R/exit{ex}"
        arms[k] = clock_arm(zn, setrev("ZN", exit_=ex), ok_zn, ok_zn, rt["ZN"])
        arm_rt[k] = rt["ZN"]
    for ent, lab in (("1500>150005", "lat5s"), ("1500>1501", "lat60s")):
        k = f"SETREV-1/R/{lab}"
        arms[k] = clock_arm(zn, setrev("ZN", entry=ent), ok_zn, ok_zn, rt["ZN"])
        arm_rt[k] = rt["ZN"]
    me = mask_days(zn.days, lambda d: info.month_end.get(d, 9) <= 3)
    exp = mask_days(zn.days, lambda d: num_day(d) in cal.expiry)
    arms["SETREV-1/R/monthend"] = clock_arm(zn, setrev("ZN"), ok_zn, ok_zn & me, rt["ZN"])
    arms["SETREV-1/R/ex_monthend"] = clock_arm(zn, setrev("ZN"), ok_zn, ok_zn & ~me, rt["ZN"])
    arms["SETREV-1/R/expiry_fri"] = clock_arm(zn, setrev("ZN"), ok_zn, ok_zn & exp, rt["ZN"])
    for k in ("SETREV-1/R/monthend", "SETREV-1/R/ex_monthend", "SETREV-1/R/expiry_fri"):
        arm_rt[k] = rt["ZN"]
    # S2 residual on the day's move
    s_zn = ybp(zn.px["145959"], zn.px["1455"], "ZN")
    prev15 = prev_same_contract(zn, info)
    dm = ybp(zn.px["1455"], prev15, "ZN")
    z2 = s2_residual(zn.days, s_zn, dm, ok_zn)
    fire = np.isfinite(z2) & (np.abs(z2) >= Z_MIN)
    side2 = np.where(fire, -np.sign(z2), np.nan)
    p_in = zn.entry["1500>150030"]
    g2 = side2 * ybp(zn.exit_px["1500>150030>1515"], p_in, "ZN")
    arms["SETREV-1/S2/resid"] = trades_frame(
        zn.days, side2, g2, np.full(len(zn.days), rt["ZN"]), stress_bp(p_in, "ZN")
    )
    arm_rt["SETREV-1/S2/resid"] = rt["ZN"]
    # spreads UB-ZB and TN-ZN
    for a_root, b_root in (("UB", "ZB"), ("TN", "ZN")):
        ra, rb = rd[a_root], rd[b_root]
        days = np.intersect1d(ra.days, rb.days)
        if a_root == "TN":
            days = days[days >= day_num(TN_START)]

        def al(r: RootDays, arr: FloatArray, days: IntArray = days) -> FloatArray:
            return align(r, days, arr)

        s_sp = al(ra, ybp(ra.px["145959"], ra.px["1455"], a_root)) - al(
            rb, ybp(rb.px["145959"], rb.px["1455"], b_root)
        )
        oks = base_ok(RootDays(root=a_root, days=days))
        z = zscores(days, s_sp, oks, oks)
        fire = np.isfinite(z) & (np.abs(z) >= Z_MIN) & (s_sp != 0)
        side = np.where(fire, -np.sign(s_sp), np.nan)
        ga = ybp(al(ra, ra.exit_px["1500>150030>1515"]), al(ra, ra.entry["1500>150030"]), a_root)
        gb = ybp(al(rb, rb.exit_px["1500>150030>1515"]), al(rb, rb.entry["1500>150030"]), b_root)
        st = al(ra, stress_bp(ra.entry["1500>150030"], a_root)) + al(
            rb, stress_bp(rb.entry["1500>150030"], b_root)
        )
        k = f"SETREV-1/R/spread_{a_root.lower()}{b_root.lower()}"
        cost2 = rt[a_root] + rt[b_root]
        arms[k] = trades_frame(days, side, side * (ga - gb), np.full(len(days), cost2), st)
        arm_rt[k] = cost2

    # ---- CLOSE16-1
    def late_op(d: int) -> bool:
        dd = num_day(d)
        return any(t > hms("15:30") for t in (*cal.fed_ops.get(dd, ()), *cal.buybacks.get(dd, ())))

    def c16_month(d: int) -> bool:
        return info.month_end.get(d, 9) <= 1 or d in info.month_first

    def c16_spec(root: str, exit_: str = "1645") -> ClockSpec:
        return ClockSpec(root=root, s_from="1555", s_to="155959", entry="1600>160030", exit=exit_)

    n_late_ops = sum(1 for d in sessions if late_op(d))
    es = es_days(years)
    for root, name in (("ZN", "CLOSE16-1/H1/zn"), ("UB", "CLOSE16-1/S2/ub")):
        r = rd[root]
        ok = base_ok(r, lambda d: not c16_month(d) and not late_op(d))
        arms[name] = clock_arm(r, c16_spec(root), ok, ok, rt[root])
        arm_rt[name] = rt[root]
    ok_c16 = base_ok(zn, lambda d: not c16_month(d) and not late_op(d))
    for ex in ("1615", "1659"):
        k = f"CLOSE16-1/R/exit{ex}"
        arms[k] = clock_arm(zn, c16_spec("ZN", ex), ok_c16, ok_c16, rt["ZN"])
        arm_rt[k] = rt["ZN"]
    mo = mask_days(zn.days, c16_month) & base_ok(zn, lambda d: not late_op(d))
    arms["CLOSE16-1/R/monthend"] = clock_arm(zn, c16_spec("ZN"), ok_c16, mo, rt["ZN"])
    arm_rt["CLOSE16-1/R/monthend"] = rt["ZN"]
    s_es = np.asarray(es.reindex(zn.days).to_numpy(), dtype=float)
    z_es = zscores(zn.days, s_es, ok_c16, ok_c16)
    es_ok = np.isfinite(z_es) & (np.abs(z_es) >= Z_MIN)
    arms["CLOSE16-1/S1/es"] = clock_arm(
        zn, c16_spec("ZN"), ok_c16, ok_c16, rt["ZN"], extra_ok=es_ok
    )
    arm_rt["CLOSE16-1/S1/es"] = rt["ZN"]

    # ---- LDNFIX-1
    def ldn_ok(clock_s: int) -> Callable[[int], bool]:
        def f(d: int) -> bool:
            dd = num_day(d)
            if info.month_end.get(d, 9) <= 1 or d in info.month_first:
                return False
            if any(abs(t - clock_s) <= 600 for t in cal.fed_ops.get(dd, ())):
                return False
            if dd in cal.coupon_announce:
                return False
            return not (dd >= date(2024, 5, 1) and dd in cal.buybacks)

        return f

    ldn_n_mismatch: dict[str, int] = {}
    for root, name in (("ZN", "LDNFIX-1/H1/zn"), ("ZF", "LDNFIX-1/S1/zf")):
        r = rd[root]
        lsec = np.array([london_secs(int(d)) for d in r.days])
        if not set(np.unique(lsec).tolist()) <= {hms("11:00"), hms("12:00")}:
            msg = "London 16:00 is not 11:00 or 12:00 New York"
            raise AssertionError(msg)
        noon = lsec == hms("12:00")
        ldn_n_mismatch[root] = int(noon.sum())

        def pick(a11: FloatArray, a12: FloatArray, noon: BoolArray = noon) -> FloatArray:
            return np.where(noon, a12, a11)

        s = pick(ybp(r.px["1100"], r.px["1055"], root), ybp(r.px["1200"], r.px["1155"], root))
        okl = base_ok(r) & mask_days(r.days, lambda d: ldn_ok(london_secs(d))(d))
        z = zscores(r.days, s, okl, okl)
        fire = np.isfinite(z) & (np.abs(z) >= Z_MIN) & (s != 0)
        side = np.where(fire, -np.sign(s), np.nan)
        p_in = pick(r.entry["1100>110030"], r.entry["1200>120030"])
        p_out = pick(r.exit_px["1100>110030>1130"], r.exit_px["1200>120030>1230"])
        arms[name] = trades_frame(
            r.days, side, side * ybp(p_out, p_in, root), np.full(len(s), rt[root]),
            stress_bp(p_in, root),
        )  # fmt: skip
        arm_rt[name] = rt[root]
        if root == "ZN":
            h1 = arms[name]
            noon_days = set(r.days[noon].tolist())
            arms["LDNFIX-1/S2/mismatch12"] = h1[h1["sess"].isin(noon_days)].reset_index(drop=True)
            ok11 = base_ok(r) & mask_days(r.days, ldn_ok(hms("11:00")))
            spec11 = ClockSpec(
                root="ZN", s_from="1055", s_to="1100", entry="1100>110030", exit="1130"
            )
            arms["LDNFIX-1/S2/mismatch11"] = clock_arm(r, spec11, ok11, ok11 & noon, rt["ZN"])
            arm_rt["LDNFIX-1/S2/mismatch12"] = arm_rt["LDNFIX-1/S2/mismatch11"] = rt["ZN"]

    # ---- SWEEP-1
    elig = frozenset(d for d in sessions if d not in info.common_bad)
    sweep_cands: dict[str, int] = {}
    for root, h_name, s2_name in (
        ("ZN", "SWEEP-1/H1/zn", "SWEEP-1/S2/lat60"),
        ("ZF", "SWEEP-1/S1/zf", None),
    ):
        res = sweep_root(root, years, elig, cal, rt[root])
        sweep_cands[root] = int(res["_n_cand"]["n"].iloc[0])
        arms[h_name] = res["t6"]
        arm_rt[h_name] = rt[root]
        if s2_name:
            arms[s2_name] = res["t61"]
            arm_rt[s2_name] = rt[root]

    # ---- statistics
    eom = eom_proxy(zn, info)
    eom_s = pd.Series(eom, index=info.days)
    stats: dict[str, dict[str, Any]] = {}
    for name, tr in arms.items():
        stats[name] = {w: window_stats(tr, window_days(info.days, w)) for w in WINDOWS}
    dv = np.concatenate(
        [window_days(info.days, "development"), window_days(info.days, "validation")]
    )
    eom_dv = eom_s.reindex(dv).to_numpy()
    gates: dict[str, Any] = {}
    book: dict[str, Any] = {}
    for name, tr in arms.items():
        dev_days = window_days(info.days, "development")
        tr_dev = tr[np.isin(tr["sess"], dev_days)]
        gates[name] = l0_gates(stats[name]["development"], tr_dev, arm_rt[name])
        tr2 = tr.assign(net=tr["gross"] - tr["cost"])
        d = daily_series(tr2, dv)
        c = float(np.corrcoef(d, eom_dv)[0, 1]) if d.std() > 0 else math.nan
        book[name] = book_checks(stats[name], c)
    holm_p: dict[str, dict[str, float]] = {}
    for card in ("SETREV-1", "CLOSE16-1", "LDNFIX-1", "SWEEP-1"):
        names = [
            n
            for n in arms
            if n.startswith(card)
            and n.split("/")[1] in {"H1", "S1", "S2"}
            and "mismatch11" not in n
        ]
        holm_p[card] = {
            w: holm({n: p_two(stats[n][w].get("t_floored", math.nan)) for n in names})
            for w in WINDOWS
        }
    # correlations among the clock H1s, SWEEP H1 and EOM proxy
    main_arms = ["SETREV-1/H1/zn", "CLOSE16-1/H1/zn", "LDNFIX-1/H1/zn", "SWEEP-1/H1/zn"]
    corr: dict[str, Any] = {}
    for w, days in [(w, window_days(info.days, w)) for w in WINDOWS] + [("dev+val", dv)]:
        mat = {
            n: daily_series(arms[n].assign(net=arms[n]["gross"] - arms[n]["cost"]), days)
            for n in main_arms
        }
        mat["EOM-1 proxy"] = eom_s.reindex(days).to_numpy()
        df = pd.DataFrame(mat)
        cm = df.corr()
        both = {
            f"{a} & {b}": int(((df[a] != 0) & (df[b] != 0)).sum())
            for i, a in enumerate(main_arms[:3])
            for b in main_arms[i + 1 : 3]
        }
        corr[w] = {
            "matrix": {a: {b: r4(cm.loc[a, b]) for b in cm.columns} for a in cm.index},
            "shared_trade_days": both,
        }
    family = [n for n in main_arms[:3] if book[n]["candidate"]]
    family_pick = (
        max(family, key=lambda n: stats[n]["development"]["t_floored"]) if family else None
    )
    results = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "max_session_loaded": max(SEALED_MAX).isoformat(),
        "sessions": info.reasons,
        "late_ops_close16": n_late_ops,
        "ldn_mismatch_sessions": ldn_n_mismatch,
        "sweep_candidates_2tick": sweep_cands,
        "stats": stats,
        "l0": gates,
        "book": book,
        "family_candidate": family_pick,
        "holm": holm_p,
        "correlations": corr,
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
    """One row per evaluated variant x sample x metric (no nulls)."""
    rows: list[dict[str, Any]] = []
    metrics: Sequence[tuple[str, str, str]] = (
        ("trades", "count", "trades"),
        ("gross", "bp", "mean gross bp/trade"),
        ("net", "bp", "mean net bp/trade desk-v1 3k"),
        ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
        ("t_iid_trade", "t", "net per-trade iid t"),
        ("net_stress", "bp", "mean net bp/trade, one tick per side + fees"),
    )
    for name, by_w in stats.items():
        for w, st in by_w.items():
            n = int(st["trades"])
            for key, unit, note in metrics:
                v = st.get(key, math.nan)
                if not np.isfinite(v):
                    continue
                rows.append(
                    {
                        "candidate_id": name,
                        "run_id": RUN_ID,
                        "sample": w,
                        "metric": key,
                        "value": round(float(v), 6),
                        "unit": unit,
                        "n_obs": n,
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": f"L0 batch 31 screen A: {note}",
                    }
                )
        dev_n = int(by_w["development"]["trades"])
        rows.append(
            {
                "candidate_id": name, "run_id": RUN_ID, "sample": "development",
                "metric": "l0_pass", "value": float(gates[name]["pass"]), "unit": "pass",
                "n_obs": dev_n, "cost_id": COST_ID, "code": code, "status": "ok",
                "note": f"L0 batch 31 screen A: L0 verdict {gates[name]['verdict']}",
            }
        )  # fmt: skip
        rows.append(
            {
                "candidate_id": name, "run_id": RUN_ID, "sample": "validation",
                "metric": "book_candidate", "value": float(book[name]["candidate"]),
                "unit": "pass", "n_obs": int(by_w["validation"]["trades"]), "cost_id": COST_ID,
                "code": code, "status": "ok",
                "note": "L0 batch 31 screen A: book admission incl. recent net > 0",
            }
        )  # fmt: skip
    with (OUT / "trials.jsonl").open("w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)


if __name__ == "__main__":
    main()
