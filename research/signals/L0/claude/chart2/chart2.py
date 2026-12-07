"""L0 batch 11, card I1 (CHART-2): the whole strip's one-minute chart read by a small CNN.

Card: ``research/signals/L0/batch_2026-12-07_intraday.md`` (section "Card I1"). Method: Jiang,
Kelly and Xiu, "(Re-)Imag(in)ing Price Trends", Journal of Finance 78(6), 2023, extended to one
multi-channel image of the strip (ZT, ZF, ZN, ZB, ES and the Eurodollar reds).

Run (three stages; ``all`` runs them in order, the five walk-forward folds in parallel)::

    USTALPHA_DATA_DIR=<repo>/data/studies/l0b11 CHART2_CACHE=<scratch dir> \
        uv run --locked --with torch python research/signals/L0/claude/chart2/chart2.py all

PyTorch is a throwaway overlay (``--with torch``); ``pyproject.toml`` and ``uv.lock`` are unchanged.
``CHART2_CACHE`` holds the image tensors and predictions (local scratch, never committed). The
delivered files ``results.json`` and ``trials.jsonl`` hold aggregates only: no prices, no images, no
cost parameters.

Clock. Bars are stamped at their UTC start and read in New York time on the session's own date. A
bar is known at its close. Decisions at bar-close times tau = 08:30, 08:35, ..., 14:25 (72 a
session). The image covers the 60 bars starting tau-60 .. tau-1 (it ends at the decision bar's
close). The fill is the close of the bar starting tau (one minute later); the 30-minute exit is the
close of the bar starting tau+30 (15 minutes: tau+15). Minutes without a trade carry the last close
(volume 0) inside the session; a decision is dropped if ZN has no real bar at or after its exit
minute (early closes) or any channel has no real bar in the image window.

Images (64 x 60 x 6). One channel per instrument; column j = bar j; rows 0..50 price (top = the
window's highest high, row 50 = its lowest low, each instrument scaled to its own 60-minute range),
rows 51..63 volume (bar height proportional to the window's largest bar). With one pixel per bar the
OHLC bar is drawn with grey levels: the low-high span 1/3, the open pixel 2/3, the close pixel 1
(close wins where they coincide); volume pixels 1. The reds channel averages the open, high, low and
close of the 5th-8th quarterly Eurodollar contracts by expiry live that session (the average of
highs is not the high of the average: a stated approximation) and sums their volume.

Eurodollar contracts. Outright quarterly symbols ``GE[HMUZ]<digit>``; the decade is read from the
contract's last bar: the expiry year is the first year with that last digit whose last trading day
(the Monday before the third Wednesday) is no earlier than seven days before the last bar.

Model (card). JKX's CNN in reduced width so 25 trainings fit a CPU budget: three blocks of 5x3
convolution, batch norm, LeakyReLU(0.01) and 2x2 max-pooling (16, 32, 64 filters), dropout 0.5, a
linear head with two logits (sign of the 30-minute and of the 15-minute return; one trunk, two
heads, so the 15-minute numbers come from the same trainings). Xavier initialisation, Adam (learning
rate 1e-4), batch 128, binary cross-entropy summed over the two heads, at most 6 epochs, early
stopping on the 30-minute validation loss with patience 2 (best weights kept). Walk-forward by year:
for each predicted year y in 2014..2018 the model trains on sessions before y; the last 20% of those
sessions (by date) is the early-stopping set. **Training images are subsampled uniformly** (at most
40,000 a fold, one fixed draw per fold shared by the image model and the benchmark) to keep the run
under about 90 minutes; the early-stopping set and the predicted year are used in full. Five seeds,
probabilities averaged. The benchmark is the same pipeline on INTRA-1-style tabular inputs (log
returns over 5, 15, 30 and 60 minutes per channel, and the log of the last hour's volume over its
median at the same clock time in the prior 20 sessions): an MLP 30-64-32-2.

H1 (card). Long (short) one unit of ZN when the ensemble's p - 0.5 is positive (negative) and
|p - 0.5| exceeds its 90th percentile in the training years (read on the early-stopping set, whose
predictions are out of sample for the weights); hold 30 minutes; each signal is its own 1/6-unit
trade (JKX overlapping-portfolio form), so the daily P&L is the sum of trade P&L over six. Each
trade pays the ``desk-v1`` round trip at USD 3k DV01 per order; P&L in yield bp per unit with ZN's
duration proxy 6.3 (``ustalpha.ta.engine.DURATION``). The decision t is the Newey-West t (5 lags)
of the daily net P&L (sessions without a trade count as zero), as INTRA-1's money statistic.
"""

import argparse
import hashlib
import json
import math
import os
import subprocess
import sys
import time
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow.parquet as pq

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta.engine import DURATION

type FArr = npt.NDArray[np.float64]
type IArr = npt.NDArray[np.int64]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261207"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
TEST_YEARS: Final = (2014, 2015, 2016, 2017, 2018)
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2014-15": (2014, 2015),
    "2016-17": (2016, 2017),
    "2018": (2018, 2018),
}
ROOTS: Final = ("ZT", "ZF", "ZN", "ZB", "ES")
CHANNELS: Final = (*ROOTS, "REDS")
ZN_CH: Final = 2
DUR_ZN: Final = DURATION["ZN"]
DECISION_K: Final = 3.0
GRID_LO: Final = 7 * 60 + 29  # first bar start on the grid (New York minute of day)
GRID_HI: Final = 16 * 60  # exclusive
NGRID: Final = GRID_HI - GRID_LO
TAUS: Final = tuple(range(8 * 60 + 30, 14 * 60 + 25 + 1, 5))  # decision bar-close times
LOOKBACK: Final = 60
H_IMG: Final = 64
PRICE_ROWS: Final = 51
VOL_ROWS: Final = H_IMG - PRICE_ROWS
RET_LAGS: Final = (5, 15, 30, 60)
RELVOL_WIN: Final = 20
RELVOL_MIN: Final = 10
PATH_OFFSETS: Final = tuple(range(-60, 61, 5))
SEEDS: Final = (0, 1, 2, 3, 4)
N_TRAIN_MAX: Final = 40_000
VAL_FRAC: Final = 0.2
MAX_EPOCHS: Final = 6
PATIENCE: Final = 2
BATCH: Final = 128
LR: Final = 1e-4
TORCH_THREADS: Final = 3
Q_THRESHOLD: Final = 0.90
UNITS_PER_SIGNAL: Final = 1.0 / 6.0
NW_LAG: Final = 5
TRADE_NW_LAG: Final = 10
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
VALIDATION_YEARS: Final = 4.0
BOOT_DRAWS: Final = 2000
BOOT_BLOCK: Final = 5
ZN_TICK_POINTS: Final = 1.0 / 64.0
STRESS_FEE_USD: Final = 2.50  # per contract per round trip
ZN_POINT_USD: Final = 1000.0
QUARTER_MONTHS: Final[dict[str, int]] = {"H": 3, "M": 6, "U": 9, "Z": 12}
RED_RANKS: Final = (4, 5, 6, 7)  # 0-based: 5th..8th quarterly by expiry


def _cache() -> Path:
    raw = os.environ.get("CHART2_CACHE")
    if not raw:
        msg = "set CHART2_CACHE to a scratch directory outside the repository"
        raise RuntimeError(msg)
    p = Path(raw)
    p.mkdir(parents=True, exist_ok=True)
    return p


# ---------------------------------------------------------------------------------------------
# Bars -> per-session minute grids
# ---------------------------------------------------------------------------------------------


def _read(root: str, symbols: Sequence[str] | None = None) -> pd.DataFrame:
    path = DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet"
    filters: list[Any] = [("session_date", ">=", DEV_START), ("session_date", "<=", DEV_END)]
    if symbols is not None:
        filters.append(("symbol", "in", list(symbols)))
    cols = ["ts", "session_date", "instrument_id", "symbol", "open", "high", "low", "close",
            "volume"]  # fmt: skip
    df = pq.read_table(path, columns=cols, filters=filters).to_pandas()
    if df.empty:
        msg = f"no development bars for {root}"
        raise ValueError(msg)
    ny = df["ts"].dt.tz_convert(NY)
    return df.assign(
        ny_date=ny.dt.date,
        minute=(ny.dt.hour * 60 + ny.dt.minute).astype(np.int64),
        volume=df["volume"].astype(np.float64),
    ).sort_values(["session_date", "instrument_id", "ts"], ignore_index=True)


def grid_arrays(
    df: pd.DataFrame, sessions: Sequence[date], key: Sequence[str] = ("session_date",)
) -> tuple[FArr, npt.NDArray[np.bool_]]:
    """One minute grid per session (bar starts GRID_LO..GRID_HI-1, New York, session date).

    Args:
        df: bars of one contract per ``key`` (from ``_read``).
        sessions: sessions to return, in order.
        key: grouping columns that identify one series (session, or session and rank).

    Returns:
        ``ohlcv`` of shape (len(sessions), NGRID, 5) with missing minutes carrying the last close
        (volume 0; the last close before 07:29 of the session seeds the grid; NaN before any bar)
        and ``real`` (len(sessions), NGRID): a bar exists at that minute.
    """
    s_index = {d: i for i, d in enumerate(sessions)}
    on_day = df["ny_date"] == df["session_date"]
    in_grid = on_day & (df["minute"] >= GRID_LO) & (df["minute"] < GRID_HI)
    before = (~on_day | (df["minute"] < GRID_LO)) & (df["ny_date"] <= df["session_date"])
    g = df.loc[in_grid & df["session_date"].isin(s_index)]
    out = np.full((len(sessions), NGRID, 5), np.nan)
    real = np.zeros((len(sessions), NGRID), dtype=bool)
    si = np.asarray([s_index[d] for d in g["session_date"].tolist()], dtype=np.int64)
    mi = g["minute"].to_numpy(dtype=np.int64) - GRID_LO
    out[si, mi] = g[["open", "high", "low", "close", "volume"]].to_numpy(dtype=float)
    real[si, mi] = True
    seed = df.loc[before].groupby(list(key), sort=False)["close"].last()
    seed_arr = np.full(len(sessions), np.nan)
    for d, v in seed.items():
        k = d[0] if isinstance(d, tuple) else d
        if k in s_index:
            seed_arr[s_index[k]] = float(v)
    close = pd.DataFrame(np.column_stack([seed_arr, out[:, :, 3]])).ffill(axis=1).to_numpy()[:, 1:]
    miss = ~real
    for j in range(4):
        out[:, :, j] = np.where(miss, close, out[:, :, j])
    out[:, :, 4] = np.where(miss, 0.0, out[:, :, 4])
    return out, real


def _ltd(year: int, month: int) -> date:
    first = date(year, month, 1)
    third_wed = first + timedelta(days=(2 - first.weekday()) % 7 + 14)
    return third_wed - timedelta(days=2)


def eurodollar_contracts(df: pd.DataFrame) -> pd.DataFrame:
    """Decode each quarterly Eurodollar outright's expiry from its symbol and its last bar.

    Args:
        df: GE outright quarterly bars (symbols ``GE[HMUZ]<digit>``).

    Returns:
        One row per instrument: ``instrument_id``, ``symbol``, ``first``, ``last`` (session dates)
        and ``ltd`` (approximate last trading day: Monday before the third Wednesday).
    """
    span = df.groupby(["instrument_id", "symbol"])["session_date"].agg(["min", "max", "nunique"])
    if span.index.get_level_values(0).duplicated().any():
        msg = "a GE instrument id carries more than one symbol"
        raise ValueError(msg)
    rows = []
    for (iid, sym), r in span.iterrows():
        month, digit = QUARTER_MONTHS[sym[2]], int(sym[3])
        last = r["max"]
        year = next(y for y in range(last.year - 1, last.year + 11)
                    if y % 10 == digit and _ltd(y, month) >= last - timedelta(days=7))  # fmt: skip
        rows.append({"instrument_id": int(iid), "symbol": sym, "first": r["min"], "last": last,
                     "ltd": _ltd(year, month)})  # fmt: skip
    return pd.DataFrame(rows).sort_values("ltd", ignore_index=True)


def reds_grid(sessions: Sequence[date]) -> tuple[FArr, npt.NDArray[np.bool_], dict[str, Any]]:
    """Averaged OHLC (summed volume) of the 5th-8th live quarterly Eurodollar contracts.

    Returns:
        ``ohlcv`` (len(sessions), NGRID, 5), ``real`` (a bar of every one of the four contracts
        exists at that minute is not required: any of them) and a diagnostics dict.
    """
    syms = [f"GE{m}{d}" for m in QUARTER_MONTHS for d in range(10)]
    df = _read("GE", syms)
    con = eurodollar_contracts(df)
    have = df.groupby("session_date")["instrument_id"].agg(set)
    pick: dict[tuple[date, int], int] = {}
    missing = 0
    for d in sessions:
        live = con.loc[(con["ltd"] >= d) & (con["first"] <= d)]
        ids = live["instrument_id"].to_numpy()[list(RED_RANKS)]
        if not set(ids.tolist()) <= have.get(d, set()):
            missing += 1
            continue
        for rank, iid in zip(RED_RANKS, ids.tolist(), strict=True):
            pick[d, int(iid)] = rank
    picks = pd.DataFrame([(d, i, r) for (d, i), r in pick.items()],
                         columns=["session_date", "instrument_id", "rank"])  # fmt: skip
    sub = df.merge(picks.astype({"instrument_id": df["instrument_id"].dtype}),
                   on=["session_date", "instrument_id"], how="inner")  # fmt: skip
    parts, reals = [], []
    for rank in RED_RANKS:
        arr, real = grid_arrays(sub.loc[sub["rank"] == rank], sessions)
        parts.append(arr)
        reals.append(real)
    stack = np.stack(parts)  # (4, S, NGRID, 5)
    out = stack.mean(axis=0)
    out[:, :, 4] = stack[:, :, :, 4].sum(axis=0)
    real = np.any(np.stack(reals), axis=0)
    diag = {"sessions_without_all_four_reds": missing, "quarterly_contracts": len(con)}
    return out, real, diag


# ---------------------------------------------------------------------------------------------
# Images, features, labels
# ---------------------------------------------------------------------------------------------


def pixel_rows(ohlcv: FArr) -> npt.NDArray[np.uint8]:
    """Pixel rows of one window: open, high, low, close row and volume height per bar.

    Args:
        ohlcv: (..., LOOKBACK, 5) bars of one window, oldest first.

    Returns:
        uint8 (..., LOOKBACK, 5): rows 0..PRICE_ROWS-1 for O, H, L, C (0 = the window's highest
        high) and the volume bar height 0..VOL_ROWS (at least 1 for a bar with volume).
    """
    hi = ohlcv[..., 1].max(axis=-1, keepdims=True)
    lo = ohlcv[..., 2].min(axis=-1, keepdims=True)
    rng = hi - lo
    flat = ~(rng > 0)
    scale = np.where(flat, 0.0, (PRICE_ROWS - 1) / np.where(flat, 1.0, rng))
    out = np.empty((*ohlcv.shape[:-1], 5), dtype=np.uint8)
    for j in range(4):
        r = np.rint((hi - ohlcv[..., j]) * scale)
        r = np.where(flat, (PRICE_ROWS - 1) // 2, r)
        out[..., j] = np.clip(r, 0, PRICE_ROWS - 1).astype(np.uint8)
    v = ohlcv[..., 4]
    vmax = v.max(axis=-1, keepdims=True)
    h = np.where(vmax > 0, np.ceil(v / np.where(vmax > 0, vmax, 1.0) * VOL_ROWS), 0.0)
    out[..., 4] = np.clip(h, 0, VOL_ROWS).astype(np.uint8)
    return out


def render(rows: npt.NDArray[np.uint8]) -> npt.NDArray[np.float32]:
    """Images from pixel rows.

    Args:
        rows: (B, C, LOOKBACK, 5) from ``pixel_rows``.

    Returns:
        float32 (B, C, H_IMG, LOOKBACK): span 1/3, open 2/3, close 1, volume 1, else 0.
    """
    r = np.arange(H_IMG, dtype=np.int16)[None, None, :, None]
    o, h, lo, c, v = (rows[..., j].astype(np.int16)[:, :, None, :] for j in range(5))
    img = np.where((r >= h) & (r <= lo), np.float32(1 / 3), np.float32(0))
    img = np.where(r == o, np.float32(2 / 3), img)
    img = np.where(r == c, np.float32(1.0), img)
    img = np.where(r >= H_IMG - v, np.float32(1.0), img)
    return img.astype(np.float32)


def relvol(vol60: FArr) -> FArr:
    """Log of the last hour's volume over its median at the same clock in the prior sessions.

    Args:
        vol60: (S, T) last-hour volume per session and decision time.

    Returns:
        (S, T) log ratio; uses sessions s-RELVOL_WIN..s-1 only (NaN with fewer than RELVOL_MIN).
    """
    med = (pd.DataFrame(vol60).rolling(RELVOL_WIN, min_periods=RELVOL_MIN).median().shift(1)
           .to_numpy())  # fmt: skip
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.log(vol60 / med)
    return np.where(np.isfinite(out), out, np.nan)


def build() -> None:
    """Stage 1: grids -> pixel rows, tabular features, labels; saved to ``CHART2_CACHE``."""
    t0 = time.time()
    raw = {r: _read(r) for r in ROOTS}
    for r, df in raw.items():
        per = df.loc[df["ny_date"] == df["session_date"]].groupby("session_date")[
            "instrument_id"].nunique()  # fmt: skip
        if (per > 1).any():
            msg = f"{r}: more than one contract in a session"
            raise ValueError(msg)
    sess_sets = []
    for df in raw.values():
        m = ((df["ny_date"] == df["session_date"]) & (df["minute"] >= GRID_LO)
             & (df["minute"] < GRID_HI))  # fmt: skip
        sess_sets.append(set(df.loc[m, "session_date"].tolist()))
    zn_sessions = sess_sets[ZN_CH]
    sessions = sorted(set.intersection(*sess_sets))
    grids, reals = [], []
    for r in ROOTS:
        g, re_ = grid_arrays(raw[r], sessions)
        grids.append(g)
        reals.append(re_)
    del raw
    rg, rr, diag = reds_grid(sessions)
    grids.append(rg)
    reals.append(rr)
    ohlcv = np.stack(grids, axis=1)  # (S, C, NGRID, 5)
    real = np.stack(reals, axis=1)  # (S, C, NGRID)
    n_s = len(sessions)
    taus = np.asarray(TAUS, dtype=np.int64)
    last_bar = taus - 1 - GRID_LO  # grid index of the decision bar (bar starting tau-1)
    fill = taus - GRID_LO  # bar starting tau
    win = last_bar[:, None] - np.arange(LOOKBACK - 1, -1, -1)[None, :]  # (T, 60)
    # validity
    zn_real = real[:, ZN_CH]
    last_real = np.where(zn_real.any(axis=1), NGRID - 1 - np.argmax(zn_real[:, ::-1], axis=1), -1)
    ok_exit = last_real[:, None] >= (fill + 30)[None, :]
    ok_win = real[:, :, win].any(axis=3).all(axis=1)  # (S, T)
    ok_px = np.isfinite(ohlcv[:, :, win, :4]).all(axis=(1, 3, 4))
    lab = _labels_features(ohlcv, last_bar, fill)
    valid = ok_exit & ok_win & ok_px & np.isfinite(lab["r30"]) & np.isfinite(lab["r15"])
    si, ti = np.nonzero(valid)
    rows = np.empty((len(si), len(CHANNELS), LOOKBACK, 5), dtype=np.uint8)
    for a in range(0, len(si), 4096):
        b = slice(a, a + 4096)
        w = ohlcv[si[b][:, None, None], np.arange(len(CHANNELS))[None, :, None],
                  win[ti[b]][:, None]]  # fmt: skip
        rows[b] = pixel_rows(w)
    cache = _cache()
    np.save(cache / "rows.npy", rows)
    sess_ord = np.asarray([d.toordinal() for d in sessions], dtype=np.int64)
    np.savez(cache / "meta.npz", sess_ord=sess_ord[si], tau=taus[ti],
             **{k: v[si, ti] for k, v in lab.items()})  # fmt: skip
    info = {
        "sessions_with_all_channels": n_s,
        "zn_sessions": len(zn_sessions),
        "decisions_possible": int(n_s * len(TAUS)),
        "decisions_valid": len(si),
        "dropped_early_close_or_gap": int(n_s * len(TAUS) - len(si)),
        **diag,
        "build_seconds": round(time.time() - t0, 1),
    }
    (cache / "build_info.json").write_text(json.dumps(info, indent=2))
    print(json.dumps(info, indent=2))


def _labels_features(ohlcv: FArr, last_bar: IArr, fill: IArr) -> dict[str, FArr]:
    """Labels (ZN yield bp from the fill), impulse path, entry price and tabular inputs.

    Args:
        ohlcv: (S, C, NGRID, 5) grids.
        last_bar: grid index of each decision's last image bar (bar starting tau-1).
        fill: grid index of each decision's fill bar (bar starting tau).

    Returns:
        Arrays of shape (S, T, ...): ``r30``, ``r15``, ``r30_late``, ``path``, ``tab``,
        ``entry_px``. Inputs use bars up to ``last_bar`` only.
    """
    n_s = ohlcv.shape[0]
    close = ohlcv[:, :, :, 3]  # (S, C, NGRID)
    zc = close[:, ZN_CH]
    r30 = (zc[:, fill + 30] / zc[:, fill] - 1.0) * 1e4 / DUR_ZN
    r15 = (zc[:, fill + 15] / zc[:, fill] - 1.0) * 1e4 / DUR_ZN
    r30_late = (zc[:, fill + 31] / zc[:, fill + 1] - 1.0) * 1e4 / DUR_ZN
    path = np.stack([(zc[:, fill + k] / zc[:, fill] - 1.0) * 1e4 / DUR_ZN
                     if (fill + k).max() < NGRID else np.full((n_s, len(TAUS)), np.nan)
                     for k in PATH_OFFSETS], axis=-1)  # fmt: skip
    with np.errstate(divide="ignore", invalid="ignore"):
        feats = [np.log(close[:, c, last_bar] / close[:, c, last_bar - k]) * 1e4
                 for c in range(len(CHANNELS)) for k in RET_LAGS]  # fmt: skip
        vol = ohlcv[:, :, :, 4]
        csum = np.concatenate([np.zeros((n_s, len(CHANNELS), 1)), np.cumsum(vol, axis=2)], axis=2)
        for c in range(len(CHANNELS)):
            v60 = csum[:, c, last_bar + 1] - csum[:, c, last_bar + 1 - LOOKBACK]
            feats.append(relvol(v60))
    tab = np.stack(feats, axis=-1)  # (S, T, F)
    return {"r30": r30, "r15": r15, "r30_late": r30_late, "path": path, "tab": tab,
            "entry_px": zc[:, fill]}  # fmt: skip


# ---------------------------------------------------------------------------------------------
# Models (torch is imported only in the fold stage)
# ---------------------------------------------------------------------------------------------


def _load_meta() -> dict[str, npt.NDArray[Any]]:
    with np.load(_cache() / "meta.npz") as z:
        return {k: z[k] for k in z.files}


def _years(sess_ord: IArr) -> IArr:
    return np.asarray([date.fromordinal(int(o)).year for o in sess_ord], dtype=np.int64)


def split_fold(sess_ord: IArr, year: int) -> tuple[IArr, IArr, IArr]:
    """Indices of the training part, the early-stopping part and the predicted year.

    The training years are every session before 1 January ``year``; the last ``VAL_FRAC`` of those
    sessions (by date) is the early-stopping part. Never trains on the predicted year.
    """
    yrs = _years(sess_ord)
    tr_sess = np.unique(sess_ord[yrs < year])
    cut = tr_sess[int(len(tr_sess) * (1 - VAL_FRAC))]
    train = np.flatnonzero((yrs < year) & (sess_ord < cut))
    val = np.flatnonzero((yrs < year) & (sess_ord >= cut))
    test = np.flatnonzero(yrs == year)
    return train, val, test


def _make_model(kind: str, n_feat: int) -> Any:
    """The image CNN or the tabular MLP, Xavier-initialised (uses torch's global RNG)."""
    from torch import nn  # noqa: PLC0415 - throwaway overlay, only needed in the fold stage

    def block(i: int, o: int) -> list[nn.Module]:
        return [nn.Conv2d(i, o, (5, 3), padding=(2, 1)), nn.BatchNorm2d(o), nn.LeakyReLU(0.01),
                nn.MaxPool2d((2, 2))]  # fmt: skip

    if kind == "image":
        model: nn.Module = nn.Sequential(
            *block(len(CHANNELS), 16), *block(16, 32), *block(32, 64), nn.Flatten(),
            nn.Dropout(0.5), nn.Linear(64 * (H_IMG // 8) * (LOOKBACK // 8), 2),
        )  # fmt: skip
    else:
        model = nn.Sequential(nn.Linear(n_feat, 64), nn.LeakyReLU(0.01), nn.Dropout(0.5),
                              nn.Linear(64, 32), nn.LeakyReLU(0.01), nn.Dropout(0.5),
                              nn.Linear(32, 2))  # fmt: skip
    for mod in model.modules():
        if isinstance(mod, nn.Conv2d | nn.Linear):
            nn.init.xavier_uniform_(mod.weight)
            nn.init.zeros_(mod.bias)
    return model


def _inputs(kind: str, data: dict[str, Any]) -> Any:
    """Batch builder: rendered images, or tabular inputs standardised on the training part."""
    import torch  # noqa: PLC0415

    if kind == "image":
        rows = data["rows"]
        return lambda idx: torch.from_numpy(render(rows[np.sort(idx)]))
    tab, tr = data["tab"], data["train_sub"]
    mu = np.nanmean(tab[tr], axis=0)
    sd = np.nanstd(tab[tr], axis=0)
    z = np.clip(np.nan_to_num((tab - mu) / np.where(sd > 0, sd, 1.0)), -5, 5).astype(np.float32)
    return lambda idx: torch.from_numpy(z[np.sort(idx)])


def _fit_predict(kind: str, year: int, seed: int, data: dict[str, Any]) -> dict[str, Any]:
    import torch  # noqa: PLC0415 - throwaway overlay, only needed here
    from torch import nn  # noqa: PLC0415

    torch.manual_seed(seed)
    torch.use_deterministic_algorithms(True)
    tr, va, te = data["train_sub"], data["val"], data["test"]
    y30 = (data["r30"] > 0).astype(np.float32)
    y15 = (data["r15"] > 0).astype(np.float32)
    batch_x = _inputs(kind, data)
    model = _make_model(kind, data["tab"].shape[1])
    opt = torch.optim.Adam(model.parameters(), lr=LR)
    lossf = nn.BCEWithLogitsLoss()

    def predict(idx: IArr) -> FArr:
        model.eval()
        with torch.no_grad():
            out = [torch.sigmoid(model(batch_x(idx[a : a + 2048]))).numpy()
                   for a in range(0, len(idx), 2048)]  # fmt: skip
        return np.concatenate(out).astype(np.float64)

    def val_loss() -> float:
        p = np.clip(predict(va)[:, 0], 1e-7, 1 - 1e-7)
        yy = y30[va]
        return float(-np.mean(yy * np.log(p) + (1 - yy) * np.log(1 - p)))

    rng = np.random.default_rng(1000 * year + seed)
    best, best_state, bad, epochs = math.inf, None, 0, 0
    for _ in range(MAX_EPOCHS):
        model.train()
        perm = tr[rng.permutation(len(tr))]
        for a in range(0, len(perm), BATCH):
            idx = np.sort(perm[a : a + BATCH])
            xb = batch_x(idx)
            yb = torch.from_numpy(np.column_stack([y30[idx], y15[idx]]))
            opt.zero_grad()
            loss = lossf(model(xb), yb)
            loss.backward()
            opt.step()
        epochs += 1
        vl = val_loss()
        if vl < best - 1e-6:
            best, bad = vl, 0
            best_state = {k: v.clone() for k, v in model.state_dict().items()}
        else:
            bad += 1
            if bad >= PATIENCE:
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    return {"val": predict(va), "test": predict(te), "epochs": epochs, "best_val_loss": best}


def fold(year: int) -> None:
    """Stage 2: train 5 seeds of the image model and of the benchmark for one predicted year."""
    import torch  # noqa: PLC0415

    torch.set_num_threads(TORCH_THREADS)
    t0 = time.time()
    meta = _load_meta()
    rows = np.load(_cache() / "rows.npy", mmap_mode="r")
    train, val, test = split_fold(meta["sess_ord"], year)
    rng = np.random.default_rng(year)
    sub = np.sort(rng.choice(train, size=min(N_TRAIN_MAX, len(train)), replace=False))
    data = {"rows": rows, "tab": meta["tab"], "r30": meta["r30"], "r15": meta["r15"],
            "train_sub": sub, "val": val, "test": test}  # fmt: skip
    out: dict[str, Any] = {"val": val, "test": test}
    info: dict[str, Any] = {"year": year, "n_train_all": len(train), "n_train_used": len(sub),
                            "n_val": len(val), "n_test": len(test)}  # fmt: skip
    for kind in ("image", "tabular"):
        pv, pt, ep = [], [], []
        for s in SEEDS:
            r = _fit_predict(kind, year, s, data)
            pv.append(r["val"])
            pt.append(r["test"])
            ep.append(r["epochs"])
            print(f"{year} {kind} seed {s}: epochs {r['epochs']} val loss {r['best_val_loss']:.5f}"
                  f" ({time.time() - t0:.0f}s)", flush=True)  # fmt: skip
        out[f"{kind}_val"] = np.mean(pv, axis=0)
        out[f"{kind}_test"] = np.mean(pt, axis=0)
        info[f"{kind}_epochs"] = ep
    info["seconds"] = round(time.time() - t0, 1)
    np.savez(_cache() / f"fold_{year}.npz", **out)
    (_cache() / f"fold_{year}.json").write_text(json.dumps(info))


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def nw_t(x: npt.ArrayLike, lag: int) -> float:
    """Newey-West t of the mean (Bartlett weights, fixed ``lag``); NaN under 3 values."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    n = len(v)
    if n < 3:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def _rank(x: FArr) -> FArr:
    return pd.Series(x).rank().to_numpy(dtype=float)


def spearman(a: FArr, b: FArr) -> float:
    """Spearman correlation (average ranks)."""
    return float(np.corrcoef(_rank(a), _rank(b))[0, 1])


def ic_stats(score: FArr, ret: FArr, sess: IArr, seed: int = 7) -> dict[str, float]:
    """Spearman IC, its session-block bootstrap t (blocks of 5 sessions) and the hit rate."""
    ra, rb = _rank(score), _rank(ret)
    ic = float(np.corrcoef(ra, rb)[0, 1])
    us, inv = np.unique(sess, return_inverse=True)
    nb = math.ceil(len(us) / BOOT_BLOCK)
    blk = inv // BOOT_BLOCK
    order = np.argsort(blk, kind="stable")
    starts = np.searchsorted(blk[order], np.arange(nb + 1))
    rng = np.random.default_rng(seed)
    draws = np.empty(BOOT_DRAWS)
    for i in range(BOOT_DRAWS):
        pick = rng.integers(0, nb, size=nb)
        idx = np.concatenate([order[starts[p] : starts[p + 1]] for p in pick])
        draws[i] = np.corrcoef(ra[idx], rb[idx])[0, 1]
    se = float(draws.std(ddof=1))
    nz = ret != 0
    acc = float(np.mean(np.sign(score[nz]) == np.sign(ret[nz])))
    return {"ic": ic, "ic_se_boot": se, "ic_t_boot": ic / se if se > 0 else math.nan,
            "pearson": float(np.corrcoef(score, ret)[0, 1]), "accuracy": acc,
            "n": len(score)}  # fmt: skip


def _daily(sess: IArr, pnl: FArr, all_sess: IArr) -> FArr:
    s = pd.Series(pnl).groupby(sess).sum()
    return s.reindex(np.unique(all_sess), fill_value=0.0).to_numpy(dtype=float)


def trade_block(
    gross: FArr, net: FArr, sess: IArr, all_sess: IArr, per_year: float
) -> dict[str, float]:
    """Per-trade and daily statistics of one set of trades (bp of yield per unit)."""
    d_net = _daily(sess, net * UNITS_PER_SIGNAL, all_sess)
    d_gross = _daily(sess, gross * UNITS_PER_SIGNAL, all_sess)
    n = len(gross)
    if n == 0:
        return {"n_trades": 0}
    sd = float(net.std(ddof=1)) if n > 1 else math.nan
    t_iid = float(net.mean() / (sd / math.sqrt(n))) if sd > 0 else math.nan
    t_nw = nw_t(net, TRADE_NW_LAG)
    deff = (t_iid / t_nw) ** 2 if t_nw and math.isfinite(t_nw) and t_nw != 0 else math.nan
    mde = 2.0 * sd * math.sqrt(deff) / math.sqrt(VALIDATION_YEARS * per_year)
    return {
        "n_trades": n,
        "n_sessions": len(np.unique(all_sess)),
        "trades_per_session": n / len(np.unique(all_sess)),
        "gross_bp_per_trade": float(gross.mean()),
        "gross_trade_nw_t": nw_t(gross, TRADE_NW_LAG),
        "net_bp_per_trade": float(net.mean()),
        "net_trade_nw_t": t_nw,
        "hit_rate_gross": float((gross > 0).mean()),
        "daily_gross_bp": float(d_gross.mean()),
        "daily_gross_nw_t": nw_t(d_gross, NW_LAG),
        "daily_net_bp": float(d_net.mean()),
        "daily_net_nw_t": nw_t(d_net, NW_LAG),
        "daily_net_sharpe_annual": float(d_net.mean() / d_net.std(ddof=1) * math.sqrt(252))
        if d_net.std(ddof=1) > 0 else math.nan,
        "validation_mde_bp_per_trade": mde,
    }  # fmt: skip


def _jsonable(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_jsonable(v) for v in x]
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.floating | float):
        f = float(x)
        return round(f, 6) if math.isfinite(f) else None
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def evaluate_rule(
    p: FArr, thr: FArr, *, m: dict[str, Any], idx: IArr, rt_bp: float, years: IArr
) -> dict[str, Any]:
    """H1 trades on the predicted rows ``idx`` (|p - 0.5| above the row's threshold) and stats."""
    s = p - 0.5
    take = np.abs(s) > thr
    side = np.sign(s[take])
    sess_all = m["sess_ord"][idx]
    sess = sess_all[take]
    yrs = years[take]
    gross = side * m["r30"][idx][take]
    net = gross - rt_bp
    late = side * m["r30_late"][idx][take] - rt_bp
    px = m["entry_px"][idx][take]
    stress_bp = (ZN_TICK_POINTS + STRESS_FEE_USD / ZN_POINT_USD) / px * 1e4 / DUR_ZN
    n_years = len(np.unique(years))
    per_year = len(gross) / n_years if n_years else math.nan
    out: dict[str, Any] = {"all": trade_block(gross, net, sess, sess_all, per_year)}
    out["all"]["gross_over_round_trip"] = float(gross.mean() / rt_bp) if len(gross) else math.nan
    out["all"]["gross_ge_3x_round_trip"] = bool(out["all"]["gross_over_round_trip"]
                                                >= GROSS_MULTIPLE)  # fmt: skip
    out["entry_one_bar_later"] = {
        "net_bp_per_trade": float(late.mean()) if len(late) else None,
        "daily_net_nw_t": nw_t(_daily(sess, late / 6, sess_all), NW_LAG),
    }
    out["stress_tick_v1"] = {
        "net_bp_per_trade": float((gross - stress_bp).mean()) if len(gross) else None,
        "daily_net_nw_t": nw_t(_daily(sess, (gross - stress_bp) / 6, sess_all), NW_LAG),
    }
    out["by_year"] = {}
    for y in np.unique(years):
        a, k = years == y, yrs == y
        out["by_year"][int(y)] = trade_block(gross[k], net[k], sess[k], sess_all[a], k.sum())
    out["subperiods"] = {}
    for name, (y0, y1) in SUBPERIODS.items():
        a, k = (years >= y0) & (years <= y1), (yrs >= y0) & (yrs <= y1)
        out["subperiods"][name] = trade_block(gross[k], net[k], sess[k], sess_all[a],
                                              k.sum() / (y1 - y0 + 1))  # fmt: skip
    a, k = years >= 2016, yrs >= 2016
    out["subperiods"]["2016-18"] = trade_block(gross[k], net[k], sess[k], sess_all[a], k.sum() / 3)
    # concentration (PROCESS 2c item 4)
    d_net = pd.Series(net / 6).groupby(sess).sum()
    tot = float(d_net.sum())
    out["concentration"] = {
        "best_day_share_of_net": float(d_net.max() / tot) if tot != 0 else None,
        "net_bp_per_trade_without_best_1pct": float(np.sort(net)[: -max(1, len(net) // 100)]
                                                    .mean()) if len(net) > 100 else None,
        "leave_one_year_out_net_bp_per_trade": {
            int(y): float(net[yrs != y].mean()) for y in np.unique(years)},
        "net_bp_per_trade_by_hour": {
            f"{h:02d}": float(net[(m["tau"][idx][take] - 1) // 60 == h].mean())
            for h in range(8, 15) if ((m["tau"][idx][take] - 1) // 60 == h).any()},
        "long_share": float((side > 0).mean()) if len(side) else None,
        "gross_bp_long": float(gross[side > 0].mean()) if (side > 0).any() else None,
        "gross_bp_short": float(gross[side < 0].mean()) if (side < 0).any() else None,
    }  # fmt: skip
    # impulse path (PROCESS 2c item 1): signed ZN move around the fill, bp, mean and 2 se
    path = side[:, None] * m["path"][idx][take]
    out["impulse_path_bp"] = {}
    for label, sel in (("all", np.ones(len(side), bool)), ("2014-15", yrs <= 2015),
                       ("2016-18", yrs >= 2016)):  # fmt: skip
        pp = path[sel]
        cnt = np.isfinite(pp).sum(axis=0)
        mean = np.nanmean(pp, axis=0)
        se = np.nanstd(pp, axis=0, ddof=1) / np.sqrt(np.maximum(cnt, 1))
        out["impulse_path_bp"][label] = {
            f"{o:+d}": [float(mu), float(2 * e)]
            for o, mu, e in zip(PATH_OFFSETS, mean, se, strict=True)
        }
    return out


def report() -> None:
    """Stage 3: walk-forward predictions -> IC, accuracy, H1; writes results and trials."""
    m = _load_meta()
    years = _years(m["sess_ord"])
    rt_bp = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())["ZN"].round_trip_bp(
        DECISION_K)  # fmt: skip
    folds = {y: dict(np.load(_cache() / f"fold_{y}.npz")) for y in TEST_YEARS}
    finfo = {y: json.loads((_cache() / f"fold_{y}.json").read_text()) for y in TEST_YEARS}
    idx = np.concatenate([folds[y]["test"] for y in TEST_YEARS])
    res: dict[str, Any] = {
        "card": "CHART-2 (L0 batch 11, card I1)",
        "run_id": RUN_ID,
        "sample": "development, walk-forward out-of-sample 2014-2018 (training from 2010-06-07)",
        "build": json.loads((_cache() / "build_info.json").read_text()),
        "folds": finfo,
        "cost_id": COST_ID,
        "decision_size_dv01_usd": 3000,
        "model": "torch CNN (3 conv blocks 16/32/64, 2 heads), MLP benchmark; see module docstring",
    }
    for kind in ("image", "tabular"):
        p30 = np.concatenate([folds[y][f"{kind}_test"][:, 0] for y in TEST_YEARS])
        p15 = np.concatenate([folds[y][f"{kind}_test"][:, 1] for y in TEST_YEARS])
        blk: dict[str, Any] = {"ic": {}}
        for h, p, r in (("30m", p30, m["r30"][idx]), ("15m", p15, m["r15"][idx])):
            blk["ic"][h] = {"pooled": ic_stats(p - 0.5, r, m["sess_ord"][idx])}
            for y in TEST_YEARS:
                k = years[idx] == y
                blk["ic"][h][str(y)] = ic_stats(p[k] - 0.5, r[k], m["sess_ord"][idx][k])
        thr = {y: float(np.quantile(np.abs(folds[y][f"{kind}_val"][:, 0] - 0.5), Q_THRESHOLD))
               for y in TEST_YEARS}  # fmt: skip
        thr_row = np.concatenate([np.full(len(folds[y]["test"]), thr[y]) for y in TEST_YEARS])
        blk["threshold_abs_p_minus_half"] = thr
        blk["test_share_above_threshold"] = float(np.mean(np.abs(p30 - 0.5) > thr_row))
        blk["h1"] = evaluate_rule(p30, thr_row, m=m, idx=idx, rt_bp=rt_bp, years=years[idx])
        # Diagnostic added after the H1 result was seen (never decides): ties are labelled 0, so p
        # centres on the base rate (< 0.5) and the literal H1 is nearly all short. Centre each
        # year's p on the median p of its early-stopping set and re-read the threshold there.
        med = {y: float(np.median(folds[y][f"{kind}_val"][:, 0])) for y in TEST_YEARS}
        thr_c = {y: float(np.quantile(np.abs(folds[y][f"{kind}_val"][:, 0] - med[y]), Q_THRESHOLD))
                 for y in TEST_YEARS}  # fmt: skip
        med_row = np.concatenate([np.full(len(folds[y]["test"]), med[y]) for y in TEST_YEARS])
        thr_c_row = np.concatenate([np.full(len(folds[y]["test"]), thr_c[y]) for y in TEST_YEARS])
        blk["val_median_p30"] = med
        blk["accuracy_centred"] = {
            h: float(np.mean(np.sign(p[nz] - med_row[nz]) == np.sign(r[nz])))
            for h, p, r in (("30m", p30, m["r30"][idx]), ("15m", p15, m["r15"][idx]))
            for nz in [r != 0]}  # fmt: skip
        blk["h1_centred_diagnostic"] = evaluate_rule(
            p30 - med_row + 0.5, thr_c_row, m=m, idx=idx, rt_bp=rt_bp, years=years[idx]
        )
        res[kind] = blk
    # image minus benchmark IC per year (does the image add IC?)
    res["image_minus_tabular_ic"] = {
        h: {k: res["image"]["ic"][h][k]["ic"] - res["tabular"]["ic"][h][k]["ic"]
            for k in res["image"]["ic"][h]} for h in ("30m", "15m")}  # fmt: skip
    p_img = np.concatenate([folds[y]["image_test"][:, 0] for y in TEST_YEARS])
    p_tab = np.concatenate([folds[y]["tabular_test"][:, 0] for y in TEST_YEARS])
    res["corr_image_tabular_scores"] = spearman(p_img, p_tab)
    h1 = res["image"]["h1"]
    sub = h1["subperiods"]
    net_mean = h1["all"]["net_bp_per_trade"]
    signs = [np.sign(sub[k].get("net_bp_per_trade", 0.0)) for k in SUBPERIODS]
    gates = {
        "net_daily_nw_t_ge_2": bool(h1["all"]["daily_net_nw_t"] >= T_GATE),
        "same_sign_2_of_3_subperiods": bool(sum(s == np.sign(net_mean) for s in signs) >= 2
                                            and net_mean > 0),
        "positive_2016_18": bool(sub["2016-18"]["net_bp_per_trade"] > 0),
        "gross_ge_3x_round_trip": h1["all"]["gross_ge_3x_round_trip"],
        "validation_mde_le_dev_mean": bool(h1["all"]["validation_mde_bp_per_trade"] <= net_mean),
        "image_adds_ic_30m": bool(res["image_minus_tabular_ic"]["30m"]["pooled"] > 0),
    }  # fmt: skip
    gates["pass_to_l1"] = all(gates.values())
    res["gates"] = gates
    res["subperiod_mapping"] = (
        "batch sub-periods 2010-12 / 2013-15 / 2016-18; the walk-forward predicts 2014-2018 only,"
        " so 2010-12 has no out-of-sample data. Signs are read on 2014-15 (inside 2013-15), 2016-17"
        " and 2018 (2016-18 split in two); 2016-18 is also reported whole for the decay test."
    )
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    res["code_sha256"] = code
    (OUT / "results.json").write_text(json.dumps(_jsonable(res), indent=1) + "\n")
    _write_trials(res, code)
    print(json.dumps(_jsonable({"gates": gates, "image_ic": {
        h: res["image"]["ic"][h]["pooled"] for h in ("30m", "15m")}, "tab_ic": {
        h: res["tabular"]["ic"][h]["pooled"] for h in ("30m", "15m")}, "h1": h1["all"]}),
        indent=1))  # fmt: skip


def _write_trials(res: dict[str, Any], code: str) -> None:
    recs: list[dict[str, Any]] = []

    def rec(cid: str, metric: str, value: Any, unit: str, *, n: int, note: str = "",
            cost_id: str = COST_ID) -> None:  # fmt: skip
        v = _jsonable(value)
        recs.append({"candidate_id": cid, "run_id": RUN_ID, "sample": SAMPLE, "metric": metric,
                     "value": v, "unit": unit, "n_obs": int(n), "cost_id": cost_id, "code": code,
                     "status": "ok" if v is not None else "failed", "note": note})  # fmt: skip

    for kind, cid in (("image", "CHART-2/H1/zn30"), ("tabular", "CHART-2/B/tabular")):
        blk = res[kind]
        for h in ("30m", "15m"):
            ic = blk["ic"][h]["pooled"]
            n_ic = ic["n"]
            rec(cid, f"oos_ic_spearman_{h}", ic["ic"], "corr", n=n_ic, note="walk-forward 2014-18")
            rec(cid, f"oos_ic_boot_t_{h}", ic["ic_t_boot"], "t", n=n_ic, note="session blocks of 5")
            rec(cid, f"oos_accuracy_{h}", ic["accuracy"], "share", n=n_ic, note="nonzero returns")
            for y in TEST_YEARS:
                e = blk["ic"][h][str(y)]
                rec(cid, f"oos_ic_spearman_{h}_{y}", e["ic"], "corr", n=e["n"])
                rec(cid, f"oos_accuracy_{h}_{y}", e["accuracy"], "share", n=e["n"])
        a = blk["h1"]["all"]
        n = a["n_trades"]
        note = (
            "top-decile |p-0.5| rule, 30-minute hold, 1/6 unit per signal; image model"
            if kind == "image"
            else "same rule on the tabular benchmark (secondary)"
        )
        rec(cid, "gross_bp_per_trade", a["gross_bp_per_trade"], "bp", n=n, note=note)
        rec(cid, "gross_trade_nw_t", a["gross_trade_nw_t"], "t", n=n, note=f"lag {TRADE_NW_LAG}")
        rec(cid, "gross_over_round_trip", a["gross_over_round_trip"], "ratio", n=n)
        rec(cid, "net_bp_per_trade", a["net_bp_per_trade"], "bp", n=n)
        rec(cid, "net_trade_nw_t", a["net_trade_nw_t"], "t", n=n, note=f"lag {TRADE_NW_LAG}")
        rec(cid, "daily_net_bp", a["daily_net_bp"], "bp", n=a["n_sessions"])
        rec(cid, "daily_net_nw_t", a["daily_net_nw_t"], "t", n=a["n_sessions"],
            note="decision t, lag 5")  # fmt: skip
        rec(cid, "validation_mde_bp_per_trade", a["validation_mde_bp_per_trade"], "bp", n=n)
        for sp, b in blk["h1"]["subperiods"].items():
            k = b.get("n_trades", 0)
            rec(cid, f"net_bp_per_trade_{sp}", b.get("net_bp_per_trade"), "bp", n=k)
            rec(cid, f"gross_bp_per_trade_{sp}", b.get("gross_bp_per_trade"), "bp", n=k)
        for y, b in blk["h1"]["by_year"].items():
            k = b.get("n_trades", 0)
            rec(cid, f"gross_bp_per_trade_{y}", b.get("gross_bp_per_trade"), "bp", n=k)
            rec(cid, f"net_bp_per_trade_{y}", b.get("net_bp_per_trade"), "bp", n=k)
        st = blk["h1"]["stress_tick_v1"]
        rec(cid, "net_bp_per_trade_stress", st["net_bp_per_trade"], "bp", n=n, cost_id="tick-v1",
            note="one tick + USD 2.50 per contract per round trip")  # fmt: skip
        late = blk["h1"]["entry_one_bar_later"]
        rec(cid, "net_bp_per_trade_entry_one_bar_later", late["net_bp_per_trade"], "bp", n=n)
        for h, v in blk["accuracy_centred"].items():
            rec(cid, f"oos_accuracy_centred_{h}", v, "share", n=blk["ic"][h]["pooled"]["n"],
                note="sign of p minus early-stopping median p; diagnostic")  # fmt: skip
        dcid = "CHART-2/D1/centred" if kind == "image" else "CHART-2/D1/centred_tabular"
        dg = blk["h1_centred_diagnostic"]
        c = dg["all"]
        dnote = "diagnostic added after H1 was seen: p centred on the early-stopping median"
        for met, unit in (("gross_bp_per_trade", "bp"), ("gross_trade_nw_t", "t"),
                          ("gross_over_round_trip", "ratio"), ("net_bp_per_trade", "bp"),
                          ("daily_net_nw_t", "t")):  # fmt: skip
            rec(dcid, met, c[met], unit, n=c["n_trades"], note=dnote)
        rec(dcid, "long_share", dg["concentration"]["long_share"], "share", n=c["n_trades"])
        for sp, b in dg["subperiods"].items():
            rec(dcid, f"net_bp_per_trade_{sp}", b.get("net_bp_per_trade"), "bp",
                n=b.get("n_trades", 0))  # fmt: skip
            rec(dcid, f"gross_bp_per_trade_{sp}", b.get("gross_bp_per_trade"), "bp",
                n=b.get("n_trades", 0))  # fmt: skip
    n_h1 = res["image"]["h1"]["all"]["n_trades"]
    for k, v in res["gates"].items():
        rec("CHART-2/H1/zn30", f"rule_{k}", float(v), "pass", n=n_h1)
    with (OUT / "trials.jsonl").open("w") as f:
        f.writelines(json.dumps(r) + "\n" for r in recs)


# ---------------------------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------------------------


def run_all() -> None:
    """Build, run the five folds in parallel processes, then report."""
    build()
    procs = [subprocess.Popen([sys.executable, __file__, "fold", "--year", str(y)])
             for y in TEST_YEARS]  # fmt: skip
    codes = [p.wait() for p in procs]
    if any(codes):
        msg = f"fold processes failed: {codes}"
        raise RuntimeError(msg)
    report()


def main(argv: Sequence[str] | None = None) -> None:
    """Command line: ``build``, ``fold --year Y``, ``report`` or ``all``."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=["build", "fold", "report", "all"])
    ap.add_argument("--year", type=int)
    a = ap.parse_args(argv)
    match a.stage:
        case "build":
            build()
        case "fold":
            if a.year not in TEST_YEARS:
                msg = f"--year must be one of {TEST_YEARS}"
                raise SystemExit(msg)
            fold(a.year)
        case "report":
            report()
        case "all":
            run_all()


if __name__ == "__main__":
    main()
