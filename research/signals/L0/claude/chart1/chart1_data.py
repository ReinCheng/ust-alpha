"""CHART-1 data layer: daily bars, the same-contract chain, JKX chart images, labels, statistics.

Card: ``research/signals/L0/batch_2026-12-07_ta3.md`` (lane B). This module has no torch import;
``chart1.py`` loads it, trains the networks and writes the results. Everything here is a pure
function of the extract ``l0b10`` (development sessions 2010-06-07..2018-12-31 only).

Clock (all New York time, ``zoneinfo``; bars are stamped at their UTC start):

- A session's bars run from the previous evening to 17:00 on ``session_date``. The **mark** of a
  contract on a session is the close of its last one-minute bar starting 14:00-14:59 on the
  session date (PROCESS 2b C1: the 14:59 bar, else the last bar of that hour). The **fill** is the
  close of its first bar starting 15:00-15:14 (one minute after the mark); if there is none the
  mark is used and counted. The **late fill** (execution stress) is the first bar 15:01-15:15.
- The **daily bar** of (contract, session): open = first bar of the session, high, low and volume
  over the bars starting before 15:00 on the session date (bars after the mark belong to no image
  of that session: no look-ahead), close = the mark.
- The **calendar** of a root is every session whose front contract (``rolls.parquet``, by volume)
  has a mark. Unmarked sessions are skipped (C1).
- The **chain** (card, "Data and clock"): the bar shown for session i is the front contract c_i's
  own bar; the close-to-close return into i is c_i's mark at i over c_i's mark at i-1 (one
  contract). The position held over (i, i+1] is in h_i = front(i+1): positions roll at the 15:00
  fill of the session before the front switches; the P&L of (i, i+1] is h_i's fill at i+1 over
  h_i's fill at i. A return never spans two contracts.

Units: yield bp per unit = (price ratio - 1) x 1e4 / duration (``ustalpha.ta.engine`` proxies;
ZT 1.9 as TREND-1). One unit = USD 3k DV01.

Images (Jiang, Kelly and Xiu 2023, "(Re-)Imag(in)ing Price Trends", 20-day format): 64 x 60 pixels,
black (0) and white (1); 3 pixels a day (open tick left, high-low bar centre, close tick right);
prices are the chain index P (P_i = P_{i-1} (1 + close-to-close return), so a roll never shows a
jump) with each day's open, high and low placed at P_i x (own price / own close); the 20-day
moving average of P drawn as a line through the centre columns; the top 51 rows hold prices
scaled to the window's min and max of low, high and the average; row 51 is blank; the bottom 12
rows hold volume bars scaled to the window's largest volume. Intraday variant: 60 five-minute bars
09:00-14:00 of the front contract (64 x 180, the same format with a 60-bar average).
"""

import math
import re
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha import units

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type ImageArray = npt.NDArray[np.uint8]

NY: Final = ZoneInfo("America/New_York")
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
TN_FROM: Final = date(2016, 1, 11)  # older TN contract before this date: dropped (card)
DURATION: Final[dict[str, float]] = {"ZT": 1.9, "ZF": 4.4, "ZN": 6.3, "TN": 8.0, "ZB": 15.0,
                                     "UB": 22.0}  # fmt: skip
TICK_POINTS: Final[dict[str, float]] = {r: units.spec(r).tick for r in ROOTS}
POINT_USD: Final[dict[str, float]] = {r: units.spec(r).point_usd for r in ROOTS}
FEE_USD_RT: Final = 2.50  # stress: USD per contract per round trip
MARK_FROM: Final = 14 * 60
MARK_TO: Final = 14 * 60 + 59
FILL_FROM: Final = 15 * 60
FILL_TO: Final = 15 * 60 + 14
WIN: Final = 20  # sessions in a daily image
MA_WIN: Final = 20
IMG_H: Final = 64
PRICE_ROWS: Final = 51
VOL_ROWS: Final = 12
INTRA_BARS: Final = 60  # five-minute bars 09:00-14:00
INTRA_FIRST: Final = 9 * 60 // 5  # bucket index of 09:00
INTRA_END: Final = 14 * 60 // 5  # bucket index of 14:00 (exclusive)
INTRA_MIN_BARS: Final = 40
_OUTRIGHT: Final = re.compile(r"^[A-Z]{2}[FGHJKMNQUVXZ]\d$")
_BAR_COLS: Final = ("ts", "session_date", "instrument_id", "symbol", "open", "high", "low",
                    "close", "volume")  # fmt: skip


# ---------------------------------------------------------------------------------------------
# Reading and daily bars
# ---------------------------------------------------------------------------------------------


def read_root(data_dir: Path, root: str) -> pd.DataFrame:
    """Outright one-minute bars of ``root`` in development (TN from 2016-01-11), with NY clock.

    Returns:
        Columns of the extract plus ``ny_date`` (date of the bar start in New York) and
        ``minute`` (New York minutes after midnight of the bar start), sorted by contract and time.
    """
    path = data_dir / "bars_1m" / f"root={root}" / "part.parquet"
    start = TN_FROM if root == "TN" else DEV_START
    filt = [("session_date", ">=", start), ("session_date", "<=", DEV_END)]
    b = pd.read_parquet(path, columns=list(_BAR_COLS), filters=filt)
    keep = b["symbol"].str.match(_OUTRIGHT) & b["symbol"].str.startswith(root)
    b = b.loc[keep].reset_index(drop=True)
    if b.empty:
        msg = f"no outright bars for {root}"
        raise ValueError(msg)
    ny = b["ts"].dt.tz_convert(NY)
    return b.assign(
        session_date=pd.to_datetime(b["session_date"]).dt.date,
        ny_date=ny.dt.date,
        minute=(ny.dt.hour * 60 + ny.dt.minute).astype(np.int64),
        volume=b["volume"].astype(np.float64),
    ).sort_values(["symbol", "instrument_id", "ts"], ignore_index=True)


def daily_table(b: pd.DataFrame) -> pd.DataFrame:
    """Daily bar, mark, fills and the 14:00 entry of every (contract, session).

    Args:
        b: output of ``read_root``.

    Returns:
        Index (symbol, instrument_id, session_date); columns open, high, low, volume (bars
        starting before 15:00 on the session date), mark, fill, fill_late, entry_1400 (close of
        the first bar starting 14:00-14:14), NaN where absent.
    """
    key = ["symbol", "instrument_id", "session_date"]
    on_day = b["ny_date"] == b["session_date"]
    pre = (b["ny_date"] < b["session_date"]) | (on_day & (b["minute"] < FILL_FROM))
    g = b.loc[pre].groupby(key, sort=True)
    out = pd.DataFrame({"open": g["open"].first(), "high": g["high"].max(),
                        "low": g["low"].min(), "volume": g["volume"].sum()})  # fmt: skip
    m = b["minute"]

    def pick(mask: pd.Series, how: str) -> pd.Series:
        gg = b.loc[on_day & mask].groupby(key, sort=True)["close"]
        return gg.last() if how == "last" else gg.first()

    out["mark"] = pick((m >= MARK_FROM) & (m <= MARK_TO), "last")
    out["fill"] = pick((m >= FILL_FROM) & (m <= FILL_TO), "first")
    out["fill_late"] = pick((m >= FILL_FROM + 1) & (m <= FILL_TO + 1), "first")
    out["entry_1400"] = pick((m >= MARK_FROM) & (m <= MARK_FROM + 14), "first")
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Chain:
    """One root's calendar and same-contract chain (arrays aligned on the calendar)."""

    root: str
    sessions: tuple[date, ...]
    front: tuple[str, ...]  # symbol of the front contract per session
    o: FloatArray  # front's daily bar (own prices)
    h: FloatArray
    lo: FloatArray
    c: FloatArray  # mark
    v: FloatArray
    ret_cc: FloatArray  # close-to-close return into i, same contract c_i (NaN at i = 0)
    r_bp: FloatArray  # P&L of (i, i+1] in yield bp per unit, held contract h_i (NaN at the end)
    r_bp_late: FloatArray  # same at the late fills (execution stress)
    switch: npt.NDArray[np.bool_]  # h_i differs from h_{i-1}: a roll trade at fill i
    fill_px: FloatArray  # h_i's fill at i (stress-cost denominator; never written out)
    fill_fallback: int  # fills replaced by the mark
    r_intra_bp: FloatArray  # 14:00 entry -> mark of front(i), yield bp (intraday label)


def build_chain(root: str, daily: pd.DataFrame, rolls: pd.DataFrame) -> Chain:
    """Calendar, chain prices and per-interval P&L of one root (see the module docstring)."""
    r = rolls.loc[rolls["root"] == root, ["session_date", "front_symbol", "front_id"]].dropna()
    r = r.assign(session_date=pd.to_datetime(r["session_date"]).dt.date,
                 front_id=r["front_id"].astype(np.int64))  # fmt: skip
    if root == "TN":
        r = r.loc[r["session_date"] >= TN_FROM]
    r = r.loc[(r["session_date"] >= DEV_START) & (r["session_date"] <= DEV_END)]
    d = daily.reset_index()
    d = d.assign(instrument_id=d["instrument_id"].astype(np.int64))
    j = r.merge(d, left_on=["front_symbol", "front_id", "session_date"],
                right_on=["symbol", "instrument_id", "session_date"], how="left")  # fmt: skip
    j = j.loc[np.isfinite(j["mark"].to_numpy(dtype=float))].sort_values("session_date")
    j = j.reset_index(drop=True)
    sess = list(j["session_date"])
    front = list(j["front_symbol"])
    fid = j["front_id"].to_numpy()
    keys = list(zip(d["symbol"], d["instrument_id"], d["session_date"], strict=True))
    table = {c: dict(zip(keys, d[c].to_numpy(dtype=float), strict=True))
             for c in ("mark", "fill", "fill_late")}  # fmt: skip
    marks = j["mark"].to_numpy(dtype=float)
    n = len(j)
    dur = DURATION[root]

    def val(sym: str, iid: int, day: date, col: str) -> float:
        return table[col].get((sym, iid, day), math.nan)

    ret_cc = np.full(n, np.nan)
    r_bp = np.full(n, np.nan)
    r_late = np.full(n, np.nan)
    fill_px = np.full(n, np.nan)
    switch = np.zeros(n, dtype=bool)
    fallback = 0
    for i in range(n):
        if i > 0:
            prev = val(front[i], int(fid[i]), sess[i - 1], "mark")
            ret_cc[i] = marks[i] / prev - 1.0
        if i + 1 < n:
            hs, hi = front[i + 1], int(fid[i + 1])
            switch[i] = i > 0 and hs != front[i]
            a, b = val(hs, hi, sess[i], "fill"), val(hs, hi, sess[i + 1], "fill")
            if not math.isfinite(a):
                a = val(hs, hi, sess[i], "mark")
                fallback += 1
            if not math.isfinite(b):
                b = val(hs, hi, sess[i + 1], "mark")
                fallback += 1
            r_bp[i] = (b / a - 1.0) * 1e4 / dur
            fill_px[i] = a
            al, bl = val(hs, hi, sess[i], "fill_late"), val(hs, hi, sess[i + 1], "fill_late")
            r_late[i] = (bl / al - 1.0) * 1e4 / dur
    r_intra = (j["mark"].to_numpy(dtype=float) / j["entry_1400"].to_numpy(dtype=float) - 1.0) * (
        1e4 / dur
    )
    return Chain(
        root=root, sessions=tuple(sess), front=tuple(front),
        o=j["open"].to_numpy(dtype=float), h=j["high"].to_numpy(dtype=float),
        lo=j["low"].to_numpy(dtype=float), c=j["mark"].to_numpy(dtype=float),
        v=j["volume"].to_numpy(dtype=float), ret_cc=ret_cc, r_bp=r_bp, r_bp_late=r_late,
        switch=switch, fill_px=fill_px, fill_fallback=fallback, r_intra_bp=r_intra,
    )  # fmt: skip


# ---------------------------------------------------------------------------------------------
# Images
# ---------------------------------------------------------------------------------------------


def _rows(x: FloatArray, lo: float, hi: float) -> IntArray:
    """Pixel rows (0 = top) of prices ``x`` in a ``PRICE_ROWS`` panel scaled to [lo, hi]."""
    y = np.rint((x - lo) / (hi - lo) * (PRICE_ROWS - 1))
    return (PRICE_ROWS - 1 - y).astype(np.int64)


def draw(*, o: FloatArray, h: FloatArray, lo: FloatArray, c: FloatArray, ma: FloatArray,
         v: FloatArray) -> ImageArray | None:  # fmt: skip
    """One JKX chart image (``IMG_H`` x 3n, 0 black / 1 white) of n bars, or None if degenerate.

    A bar with a non-finite high or low is left blank (JKX); a non-finite average is not drawn.
    """
    n = len(c)
    ok = np.isfinite(h) & np.isfinite(lo) & np.isfinite(o) & np.isfinite(c)
    vals = np.concatenate([h[ok], lo[ok], ma[np.isfinite(ma)]])
    if not ok.any() or vals.size == 0:
        return None
    pmin, pmax = float(vals.min()), float(vals.max())
    if not pmax > pmin:
        return None
    img = np.zeros((IMG_H, 3 * n), dtype=np.uint8)
    for i in np.flatnonzero(ok):
        rh, rl = _rows(h[i : i + 1], pmin, pmax)[0], _rows(lo[i : i + 1], pmin, pmax)[0]
        img[rh : rl + 1, 3 * i + 1] = 1
        img[_rows(o[i : i + 1], pmin, pmax)[0], 3 * i] = 1
        img[_rows(c[i : i + 1], pmin, pmax)[0], 3 * i + 2] = 1
    ma_ok = np.isfinite(ma)
    rows_ma = _rows(np.where(ma_ok, ma, pmin), pmin, pmax)
    for i in range(n):
        if not ma_ok[i]:
            continue
        img[rows_ma[i], 3 * i + 1] = 1
        if i + 1 < n and ma_ok[i + 1]:  # line to the next centre column
            for k in (1, 2):
                img[round(rows_ma[i] + (rows_ma[i + 1] - rows_ma[i]) * k / 3), 3 * i + 1 + k] = 1
    vv = np.where(np.isfinite(v), v, 0.0)
    vmax = float(vv.max())
    if vmax > 0:
        hgt = np.rint(vv / vmax * VOL_ROWS).astype(np.int64)
        for i in range(n):
            if hgt[i] > 0:
                img[IMG_H - hgt[i] :, 3 * i + 1] = 1
    return img


def daily_images(ch: Chain) -> tuple[ImageArray, IntArray, FloatArray]:
    """20-session images of a chain, the session index of each, and the benchmark vectors.

    The image of session i uses bars i-19..i and the 20-session average of the chain index over
    i-38..i: only data up to the mark of i. Sessions whose 39 returns are not all finite are
    skipped.

    Returns:
        (images (N, 64, 60) uint8, session index (N,), benchmark (N, 40): the 20 close-to-close
        returns divided by their own sd, then the 20 volumes divided by their own maximum).
    """
    n = len(ch.c)
    rc = np.nan_to_num(ch.ret_cc, nan=0.0)
    p = np.cumprod(1.0 + rc)
    good = np.isfinite(ch.ret_cc)
    good[0] = True  # the first session's missing return is the start of the chain
    bad_cum = np.concatenate([[0], np.cumsum(~good)])
    ma = pd.Series(p).rolling(MA_WIN).mean().to_numpy()
    imgs: list[ImageArray] = []
    idx: list[int] = []
    vecs: list[FloatArray] = []
    span = WIN + MA_WIN - 1
    for i in range(span - 1, n):
        a = i - span + 1
        if bad_cum[i + 1] - bad_cum[a + 1] > 0:  # a return inside i-37..i is missing
            continue
        w = slice(i - WIN + 1, i + 1)
        scale = p[w] / ch.c[w]
        img = draw(o=ch.o[w] * scale, h=ch.h[w] * scale, lo=ch.lo[w] * scale, c=p[w], ma=ma[w],
                   v=ch.v[w])  # fmt: skip
        if img is None:
            continue
        r = ch.ret_cc[w]
        sd = float(np.std(r, ddof=1))
        vmax = float(np.nanmax(ch.v[w]))
        if not (sd > 0 and vmax > 0):
            continue
        imgs.append(img)
        idx.append(i)
        vecs.append(np.concatenate([r / sd, ch.v[w] / vmax]))
    return np.stack(imgs), np.asarray(idx, dtype=np.int64), np.stack(vecs)


def intraday_images(b: pd.DataFrame, ch: Chain) -> tuple[ImageArray, IntArray, FloatArray]:
    """60 five-minute-bar images 09:00-14:00 of the front contract (64 x 180) per session.

    The average is over the last 60 five-minute closes (forward-filled) of the session date before
    14:00. Sessions with fewer than ``INTRA_MIN_BARS`` traded buckets in the window are skipped.

    Returns:
        (images (N, 64, 180), session index (N,), benchmark (N, 120): the 60 bucket returns divided
        by their sd, then the 60 volumes divided by their maximum).
    """
    pos = {(s, d): i for i, (s, d) in enumerate(zip(ch.front, ch.sessions, strict=True))}
    on = b.loc[(b["ny_date"] == b["session_date"]) & (b["minute"] < INTRA_END * 5)]
    key = list(zip(on["symbol"], on["session_date"], strict=True))
    row = np.fromiter((pos.get(k, -1) for k in key), dtype=np.int64, count=len(key))
    on = on.assign(row=row, bucket=on["minute"].to_numpy() // 5).loc[row >= 0]
    g = on.groupby(["row", "bucket"], sort=True)
    agg = pd.DataFrame({"o": g["open"].first(), "h": g["high"].max(), "l": g["low"].min(),
                        "c": g["close"].last(), "v": g["volume"].sum()})  # fmt: skip
    nb = INTRA_END
    imgs: list[ImageArray] = []
    idx: list[int] = []
    vecs: list[FloatArray] = []
    for r_i, grp in agg.groupby(level="row", sort=True):
        bk = grp.index.get_level_values("bucket").to_numpy()
        arr = {k: np.full(nb, np.nan) for k in ("o", "h", "l", "c", "v")}
        for k, a in arr.items():
            a[bk] = grp[k].to_numpy(dtype=float)
        w = slice(INTRA_FIRST, INTRA_END)
        if int(np.isfinite(arr["c"][w]).sum()) < INTRA_MIN_BARS:
            continue
        cf = pd.Series(arr["c"]).ffill()
        ma = cf.rolling(INTRA_BARS, min_periods=INTRA_BARS // 2).mean().to_numpy()
        img = draw(o=arr["o"][w], h=arr["h"][w], lo=arr["l"][w], c=arr["c"][w], ma=ma[w],
                   v=np.nan_to_num(arr["v"][w]))  # fmt: skip
        cw = cf.to_numpy()[INTRA_FIRST - 1 : INTRA_END]
        rr = np.diff(cw) / cw[:-1]
        rr = np.nan_to_num(rr, nan=0.0)
        sd = float(np.std(rr, ddof=1))
        vv = np.nan_to_num(arr["v"][w])
        if img is None or not (sd > 0 and vv.max() > 0):
            continue
        imgs.append(img)
        idx.append(int(r_i))
        vecs.append(np.concatenate([rr / sd, vv / vv.max()]))
    return np.stack(imgs), np.asarray(idx, dtype=np.int64), np.stack(vecs)


def forward_sum(x: FloatArray, horizon: int) -> FloatArray:
    """Sum of x[i..i+horizon-1] (NaN when any term is missing or past the end)."""
    n = len(x)
    out = np.full(n, np.nan)
    cs = np.concatenate([[0.0], np.cumsum(np.nan_to_num(x))])
    bad = np.concatenate([[0], np.cumsum(~np.isfinite(x))])
    for i in range(n - horizon + 1):
        if bad[i + horizon] - bad[i] == 0:
            out[i] = cs[i + horizon] - cs[i]
    return out


# ---------------------------------------------------------------------------------------------
# Trend reference (TREND-1 H1 forecast, README section 1) and statistics
# ---------------------------------------------------------------------------------------------

TREND_SPEEDS: Final = ((8, 32), (16, 64), (32, 128), (64, 256))


def trend1_forecast(r_bp: FloatArray) -> FloatArray:
    """TREND-1 H1 forecast F_t on mark-to-mark daily returns (yield bp) up to and including t.

    ``k_fs`` scales are fitted on the whole input (development only, as TREND-1 freezes them); only
    the sign is used here. NaN before 256 sessions.
    """
    x = pd.Series(np.nan_to_num(r_bp)).cumsum()
    sig = pd.Series(r_bp).ewm(span=36, adjust=False).std()
    floor = 0.5 * sig.rolling(252, min_periods=60).median()
    sig = np.maximum(sig, floor.fillna(0.0))
    fs = []
    for f, s in TREND_SPEEDS:
        raw = (x.ewm(span=f, adjust=False).mean() - x.ewm(span=s, adjust=False).mean()) / sig
        k = 1.0 / float(np.nanmean(np.abs(raw.to_numpy()[256:])))
        fs.append(np.clip(k * raw.to_numpy(), -2, 2))
    out = np.clip(1.2 * np.mean(fs, axis=0), -2, 2)
    out[:256] = np.nan
    return out


def nw_t(x: npt.ArrayLike, lag: int) -> float:
    """Newey-West t of the mean (Bartlett weights, fixed ``lag``); NaN under 10 observations."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 10:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, lag + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def spearman(a: FloatArray, b: FloatArray) -> float:
    """Spearman rank correlation of finite pairs."""
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 10:
        return math.nan
    ra = pd.Series(a[ok]).rank().to_numpy()
    rb = pd.Series(b[ok]).rank().to_numpy()
    return float(np.corrcoef(ra, rb)[0, 1])


def pearson(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation of finite pairs."""
    ok = np.isfinite(a) & np.isfinite(b)
    if ok.sum() < 10:
        return math.nan
    return float(np.corrcoef(a[ok], b[ok])[0, 1])


def year_of(sessions: tuple[date, ...], idx: IntArray) -> IntArray:
    """Calendar year of each session index."""
    return np.asarray([sessions[i].year for i in idx], dtype=np.int64)


def per_root_counts(chains: Mapping[str, Chain]) -> dict[str, dict[str, int]]:
    """Calendar sizes and fill fallbacks per root (data notes)."""
    return {r: {"sessions": len(c.sessions), "rolls": int(c.switch.sum()),
                "fill_fallbacks": c.fill_fallback} for r, c in chains.items()}  # fmt: skip
