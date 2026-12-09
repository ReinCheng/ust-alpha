"""PAT-2 part L, screener F: front-contract minutes, sessions and price levels in integer ticks.

Clock: New York wall time. A session runs 18:00 on the previous calendar day to 17:00 on its
session date; ``off`` is the number of wall minutes since that 18:00 anchor (08:20 = 860, 14:30 =
1230, 15:00 = 1260, 17:00 = 1380). A one-minute bar is stamped at its start and known at its close
(``off + 1``). Prices are integer ticks of the contract (ZN 1/64, ZF 1/128, ZB 1/32 of a point).
Only years 2010-2024 are read; every row is checked to be dated before 2025-01-01.
"""

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final

import numpy as np
import numpy.typing as npt
import pandas as pd

type I64 = npt.NDArray[np.int64]
type F64 = npt.NDArray[np.float64]

SEAL: Final = date(2025, 1, 1)
NY: Final = "America/New_York"
TICKS_PER_POINT: Final[dict[str, int]] = {"ZN": 64, "ZF": 128, "ZB": 32}
DURATION: Final[dict[str, float]] = {"ZF": 4.4, "ZN": 6.3, "ZB": 15.0}  # as ustalpha.ta.engine
L3_GRID_TICKS: Final[dict[str, int]] = {"ZN": 32, "ZF": 32, "ZB": 32}  # 1/2, 1/4, 1 point
OFF_RTH_LO: Final = 860  # 08:20
OFF_ENTRY_HI: Final = 1230  # 14:30
OFF_FLAT: Final = 1255  # 14:55
OFF_RTH_HI: Final = 1260  # 15:00
OFF_DAY_END: Final = 1380  # 17:00
OFF_LATE: Final = 1250  # 14:50: a full session has a minute starting at or after it
MIN_RTH_MINUTES: Final = 300
PRIOR_TYPES: Final = ("PRTH_H", "PRTH_L", "PGLX_H", "PGLX_L", "PWK_H", "PWK_L")
ON_TYPES: Final = ("ON_H", "ON_L")


def off_to_tod(off: int) -> int:
    """New York minute of day of a session offset (``off`` minutes after 18:00 the day before)."""
    return (1080 + off) % 1440


def tod_to_off(tod: int) -> int:
    """Session offset of a New York minute of day on the session date itself."""
    return tod + 360


@dataclass(frozen=True, slots=True, kw_only=True)
class Minutes:
    """Front-contract one-minute bars of one root, sorted by time, prices in ticks.

    ``key = sess * 4096 + off`` orders minutes inside and across sessions (``off`` < 1380).
    """

    root: str
    ts_ns: I64  # bar start, UTC ns
    o: I64
    h: I64
    lo: I64
    c: I64
    sess: I64  # index into ``dates``
    off: I64
    key: I64
    dates: tuple[date, ...]
    contract: I64  # per session: front instrument id
    seg: I64  # per session: contract segment number (increments at each roll)
    bounds: I64  # per session: (start, stop) minute index, shape (n_sessions, 2)


def _read_root(data_dir: Path, root: str, start: date, end: date) -> pd.DataFrame:
    if end >= SEAL:
        msg = f"end {end} is in the sealed holdout (>= {SEAL})"
        raise ValueError(msg)
    cols = ["ts_event", "instrument_id", "open", "high", "low", "close", "session_date"]
    parts = []
    for year in range(start.year, end.year + 1):
        path = data_dir / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / f"year={year}"
        if not path.is_dir():
            msg = f"missing one-minute data {path}"
            raise FileNotFoundError(msg)
        parts.append(pd.read_parquet(path, columns=cols))
    raw = pd.concat(parts, ignore_index=True)
    raw = raw.assign(session_date=pd.to_datetime(raw["session_date"]).dt.date)
    seal_ts = pd.Timestamp(SEAL, tz="UTC")
    keep = (
        (raw["session_date"] >= start) & (raw["session_date"] <= end) & (raw["ts_event"] < seal_ts)
    )
    return pd.DataFrame(raw.loc[keep])


def front_map(data_dir: Path, root: str) -> dict[date, int]:
    """Session date -> front instrument id from ``rolls_volume.parquet`` (dates before 2025)."""
    r = pd.read_parquet(data_dir / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[(r["root"] == root) & r["front_id"].notna()]
    days = pd.to_datetime(r["session_date"]).dt.date
    out = {d: int(f) for d, f in zip(days, r["front_id"], strict=True) if d < SEAL}
    if not out:
        msg = f"no front contracts for {root}"
        raise ValueError(msg)
    return out


def load_minutes(data_dir: Path, root: str, start: date, end: date) -> Minutes:
    """Front-contract minutes of ``root`` for sessions ``start..end`` (end before 2025-01-01).

    Raises:
        ValueError: holdout request, no rows, off-grid prices or a row dated 2025 or later.
    """
    raw = _read_root(data_dir, root, start, end)
    front = front_map(data_dir, root)
    want = raw["session_date"].map(front)
    keep = want.notna().to_numpy() & (
        raw["instrument_id"].to_numpy(dtype=np.int64) == want.fillna(-1).to_numpy(dtype=np.int64)
    )
    df = raw.loc[keep].sort_values("ts_event", kind="stable").reset_index(drop=True)
    if df.empty:
        msg = f"no front bars for {root} {start}..{end}"
        raise ValueError(msg)
    if df["ts_event"].max() >= pd.Timestamp(SEAL, tz="UTC"):
        msg = "a row is dated in the sealed holdout"
        raise ValueError(msg)
    ny = df["ts_event"].dt.tz_convert(NY)
    sd = pd.to_datetime(df["session_date"])
    anchor = sd - pd.Timedelta(days=1)
    off = (
        (ny.dt.tz_localize(None).dt.normalize() - anchor).dt.days * 1440
        + ny.dt.hour * 60
        + ny.dt.minute
        - 1080
    ).to_numpy(dtype=np.int64)
    ok = (off >= 0) & (off < OFF_DAY_END)
    df = df.loc[ok].reset_index(drop=True)
    off = off[ok]
    tpp = TICKS_PER_POINT[root]
    px = {}
    for col in ("open", "high", "low", "close"):
        v = df[col].to_numpy(dtype=float) * tpp
        r = np.rint(v)
        if np.abs(v - r).max() > 1e-6:
            msg = f"{root} {col} prices off the tick grid"
            raise ValueError(msg)
        px[col] = r.astype(np.int64)
    dates_arr = df["session_date"].to_numpy(dtype=object)
    change = np.ones(len(df), dtype=bool)
    change[1:] = dates_arr[1:] != dates_arr[:-1]
    sess = np.cumsum(change).astype(np.int64) - 1
    first = np.flatnonzero(change)
    stop = np.append(first[1:], len(df))
    dates = tuple(dates_arr[first])
    if len(set(dates)) != len(dates):
        msg = "a session's minutes are not contiguous in time"
        raise ValueError(msg)
    contract = df["instrument_id"].to_numpy(dtype=np.int64)[first]
    seg = np.cumsum(np.r_[True, contract[1:] != contract[:-1]]).astype(np.int64) - 1
    return Minutes(
        root=root,
        ts_ns=df["ts_event"].dt.as_unit("ns").astype("int64").to_numpy(dtype=np.int64),
        o=px["open"],
        h=px["high"],
        lo=px["low"],
        c=px["close"],
        sess=sess,
        off=off,
        key=sess * 4096 + off,
        dates=dates,
        contract=contract,
        seg=seg,
        bounds=np.stack([first, stop], axis=1).astype(np.int64),
    )


def _range_stat(m: Minutes, mask: npt.NDArray[np.bool_]) -> tuple[F64, F64, F64]:
    """Per-session max high, min low and count of the minutes in ``mask`` (NaN if none)."""
    n = len(m.dates)
    hi = np.full(n, np.nan)
    lo = np.full(n, np.nan)
    cnt = np.bincount(m.sess[mask], minlength=n).astype(float)
    np.fmax.at(hi, m.sess[mask], m.h[mask].astype(float))
    np.fmin.at(lo, m.sess[mask], m.lo[mask].astype(float))
    return hi, lo, cnt


def session_table(m: Minutes) -> pd.DataFrame:
    """Per-session facts and levels (ticks; NaN where undefined), in session order.

    Columns: ``date``, ``seg``, ``rth_hi``, ``rth_lo``, ``glx_hi``, ``glx_lo``, ``on_hi``,
    ``on_lo``,
    ``on_last`` (close of the last minute before 08:20), ``full`` (entries allowed: a minute at or
    after 14:50 and at least 300 RTH minutes), ``roll_skip`` (two sessions before a roll to the roll
    session), ``last_of_seg``, and the levels ``PRTH_H/L``, ``PGLX_H/L`` (prior session, same
    contract), ``PWK_H/L`` (prior ISO week's RTH range, every session of it on the same contract),
    ``ON_H/L`` (today's overnight range, known at 08:20).
    """
    n = len(m.dates)
    rth = (m.off >= OFF_RTH_LO) & (m.off < OFF_RTH_HI)
    rth_hi, rth_lo, n_rth = _range_stat(m, rth)
    glx_hi, glx_lo, _ = _range_stat(m, np.ones(len(m.off), dtype=bool))
    onm = m.off < OFF_RTH_LO
    on_hi, on_lo, n_on = _range_stat(m, onm)
    on_last = np.full(n, np.nan)
    idx_on = np.flatnonzero(onm)
    if len(idx_on):
        # last ON minute of each session: the index before a session change inside idx_on
        brk = np.flatnonzero(np.r_[m.sess[idx_on][1:] != m.sess[idx_on][:-1], True])
        last = idx_on[brk]
        on_last[m.sess[last]] = m.c[last]
    late = np.zeros(n, dtype=bool)
    late[np.unique(m.sess[m.off >= OFF_LATE])] = True
    seg = m.seg
    roll = np.r_[False, seg[1:] != seg[:-1]]
    roll_skip = roll.copy()
    for k in (1, 2):
        roll_skip[:-k] |= roll[k:]
    last_of_seg = np.r_[seg[1:] != seg[:-1], True]
    t = pd.DataFrame(
        {
            "date": list(m.dates),
            "seg": seg,
            "rth_hi": rth_hi,
            "rth_lo": rth_lo,
            "glx_hi": glx_hi,
            "glx_lo": glx_lo,
            "on_hi": on_hi,
            "on_lo": on_lo,
            "on_last": on_last,
            "n_on": n_on,
            "full": late & (n_rth >= MIN_RTH_MINUTES),
            "roll_skip": roll_skip,
            "last_of_seg": last_of_seg,
        }
    )
    same = np.r_[False, seg[1:] == seg[:-1]]
    for name, col in (
        ("PRTH_H", rth_hi),
        ("PRTH_L", rth_lo),
        ("PGLX_H", glx_hi),
        ("PGLX_L", glx_lo),
    ):
        prev = np.r_[np.nan, col[:-1]]
        t[name] = np.where(same, prev, np.nan)
    t["ON_H"] = np.where(n_on > 0, on_hi, np.nan)
    t["ON_L"] = np.where(n_on > 0, on_lo, np.nan)
    _weekly(t)
    return t


def _weekly(t: pd.DataFrame) -> None:
    """Add ``PWK_H``/``PWK_L``: the prior ISO week's RTH range, all of it on this contract."""
    iso = [d.isocalendar() for d in t["date"]]
    wk = np.array([y * 100 + w for y, w, _ in iso], dtype=np.int64)
    g = t.assign(wk=wk).groupby("wk", sort=True)
    whi = g["rth_hi"].max()
    wlo = g["rth_lo"].min()
    wseg_lo = g["seg"].min()
    wseg_hi = g["seg"].max()
    weeks = whi.index.to_numpy()
    pos = np.searchsorted(weeks, wk) - 1  # previous week present in the data
    hi = np.full(len(t), np.nan)
    lo = np.full(len(t), np.nan)
    seg = t["seg"].to_numpy()
    ok = pos >= 0
    p = np.where(ok, pos, 0)
    same = ok & (wseg_lo.to_numpy()[p] == seg) & (wseg_hi.to_numpy()[p] == seg)
    hi[same] = whi.to_numpy()[p][same]
    lo[same] = wlo.to_numpy()[p][same]
    t["PWK_H"] = hi
    t["PWK_L"] = lo


def calendars(config_dir: Path) -> tuple[dict[date, int], frozenset[date]]:
    """FOMC block start (New York minute of day) and coupon-auction days, dated before 2025.

    The FOMC block starts at min(13:30, statement - 30 minutes) as in ``ustalpha.ta.engine``.
    """
    f = pd.read_csv(config_dir / "calendars" / "fomc_events.csv", dtype=str)
    fb: dict[date, int] = {}
    for d, st in zip(f["date"], f["statement_et"], strict=True):
        day = date.fromisoformat(d)
        if day >= SEAL:
            continue
        hh, mm = (int(x) for x in st.strip().split(":"))
        start = min(13 * 60 + 30, hh * 60 + mm - 30)
        fb[day] = min(start, fb.get(day, 1440))
    a = pd.read_csv(config_dir / "calendars" / "treasury_auctions_notes_bonds.csv", dtype=str)
    auc = frozenset(d for d in (date.fromisoformat(x) for x in a["auction_date"]) if d < SEAL)
    return fb, auc


def blocked_offs(
    day: date, fomc: dict[date, int], auctions: frozenset[date]
) -> list[tuple[int, int]]:
    """Quiet-variant blocked windows of a session date as half-open session offsets."""
    w = [(8 * 60, 9 * 60), (9 * 60 + 30, 10 * 60 + 30)]
    if day in auctions:
        w.append((12 * 60 + 30, 13 * 60 + 30))
    if day in fomc:
        w.append((fomc[day], 24 * 60))
    return [(tod_to_off(a), tod_to_off(b)) for a, b in w]
