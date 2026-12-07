"""FPUT-1 round 1 (Claude): long the ZT front for 60 Treasury sessions after an ES drawdown.

Pre-registration: ``research/signals/FPUT-1/README.md`` (binding). Development and validation only;
the extract behind ``USTALPHA_DATA_DIR`` ends 2021-12-31.

Rule (README section 1, with the readings written in ``REPORT.md`` section 2):

- ES daily mark = close of the 14:59 New York bar of the front contract (fallback: the last bar
  14:00-14:59 of the session; a session without one has no mark and is skipped, PROCESS 2b C1).
  Daily log return between consecutive marks, NaN when the two marks are on different contracts.
  ``r20`` = sum of the last 20 returns (at least 18 present); ``z = (r20 - mean) / sd`` with mean
  and sample sd of ``r20`` over the 252 marked sessions ending the session before (at least 200).
- Trigger on session ``d`` with ``z(d) < -1.5`` when no position is open; long the Treasury front at
  the close of the 15:00 New York bar of ``d`` (fallback: last bar 14:00-15:00), exit at the same
  clock on the 60th marked Treasury session after ``d``. A trigger on the exit session is ignored
  (the position is still open at the 14:59 trigger mark).
- A front change during the hold is a roll (two orders). The extract holds only the front contract,
  so the return from the old contract's last mark to the new contract's first mark is not observed
  and counts zero (PROCESS 2b: a return never spans two contracts).
- P&L in yield bp per unit DV01: segment return x 1e4 / duration, daily pieces
  ``(P_t - P_{t-1}) / P_segment_start`` so the daily marks sum exactly to the trade.

Run: ``USTALPHA_DATA_DIR=<extract> uv run --locked python fput1.py`` (writes ``trades.csv``,
``results.json``, ``trials.jsonl`` beside this file). The desk cost per order is read from the
extract and never printed.
"""

import csv
import json
import math
import os
import tomllib
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field
from datetime import date
from pathlib import Path
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

type Arr = npt.NDArray[np.float64]

NY: Final = ZoneInfo("America/New_York")
HERE: Final = Path(__file__).resolve().parent
REPO: Final = HERE.parents[3]
FOMC_FILE: Final = REPO / "configs" / "calendars" / "fomc_events.csv"

TRIGGER_CLOCK: Final = 14 * 60 + 59  # ES mark, minutes after New York midnight
TRADE_CLOCK: Final = 15 * 60  # Treasury fill and mark
FALLBACK_FROM: Final = 14 * 60  # C1 fallback window starts 14:00
Z_ENTRY: Final = -1.5
HOLD: Final = 60
R_WINDOW: Final = 20
R_MIN: Final = 18
Z_WINDOW: Final = 252
Z_MIN: Final = 200
NW_LAG: Final = 20
DV01_K: Final = 3.0
# Fixed durations (years). ZT 1.9 is registered; ZF 4.1 is the project table that carries ZT 1.9
# (``ustalpha.studies.roll2.DURATION``); the README does not give one for the ZF secondary.
DURATION: Final[dict[str, float]] = {"ZT": 1.9, "ZF": 4.1}
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2017, 12, 31)),
    "validation": (date(2018, 1, 1), date(2021, 12, 31)),
}
DATA_END: Final = date(2021, 12, 31)
SR3_START: Final = date(2018, 6, 1)
# tick-v1 for SR3 (PROCESS 3): one tick (0.005 = 0.5 bp of rate for every contract but the nearest)
# plus USD 2.50 per contract per round trip on a USD 25 per bp contract (0.1 bp).
SR3_ROUND_TRIP_BP: Final = 0.5 + 2.5 / 25.0
SR3_LEGS: Final = (3, 4, 5, 6)
REGIMES: Final[dict[str, tuple[int, int]]] = {
    "2010-15": (2010, 2015),
    "2016-18": (2016, 2018),
    "2019-21": (2019, 2021),
}
MONTH_CODE: Final[dict[str, int]] = {"H": 3, "M": 6, "U": 9, "Z": 12}


# ---------------------------------------------------------------------------------------- data


def data_dir() -> Path:
    """The FPUT-1 extract (``USTALPHA_DATA_DIR``); refuses anything that is not that extract."""
    raw = os.environ.get("USTALPHA_DATA_DIR")
    if not raw:
        msg = "set USTALPHA_DATA_DIR to the fput1 study extract"
        raise RuntimeError(msg)
    d = Path(raw)
    man = json.loads((d / "MANIFEST.json").read_text())
    if man["span"][1] > "2022-01-01":
        msg = f"extract ends {man['span'][1]}: refusing data after 2021-12-31"
        raise RuntimeError(msg)
    return d


def load_bars(root: str, d: Path) -> pd.DataFrame:
    """One-minute bars of ``root``: ts (UTC bar start), session, instrument_id, symbol, close."""
    df = pd.read_parquet(
        d / "bars_1m" / f"root={root}" / "part.parquet",
        columns=["ts", "session_date", "instrument_id", "symbol", "close"],
    )
    df = df.assign(session=pd.to_datetime(df["session_date"]).dt.date).drop(columns="session_date")
    if max(df["session"]) > DATA_END:
        msg = f"{root}: bars after {DATA_END}"
        raise RuntimeError(msg)
    return df


def order_cost_bp(root: str, d: Path) -> float:
    """desk-v1 cost of one order at USD 3k DV01 (positive, yield bp). Never printed."""
    cfg = tomllib.loads((d / "desk_cost.toml").read_text())
    inst = cfg["instruments"][root]
    return float(-(inst["cost1"] + inst["cost2"] * DV01_K))


def minute_of_day(ts: pd.Series) -> pd.Series:
    """Minutes after New York midnight of UTC bar starts."""
    loc = ts.dt.tz_convert(NY)
    out: pd.Series = loc.dt.hour * 60 + loc.dt.minute
    return out


def daily_marks(bars: pd.DataFrame, clock: int) -> pd.DataFrame:
    """Close of the bar starting at ``clock`` (New York); fallback the last bar 14:00..clock.

    Returns one row per session that has a mark: index session (date), columns price,
    instrument_id, exact (the bar at ``clock`` itself traded).
    """
    mod = minute_of_day(bars["ts"])
    sel = bars.loc[(mod >= FALLBACK_FROM) & (mod <= clock)].assign(mod=mod)
    last = sel.sort_values("ts").groupby("session", sort=True).tail(1).set_index("session")
    return pd.DataFrame(
        {
            "price": last["close"].astype(float),
            "instrument_id": last["instrument_id"].astype(np.int64),
            "exact": last["mod"] == clock,
        }
    ).sort_index()


def fomc_dates(path: Path = FOMC_FILE) -> list[date]:
    """Scheduled FOMC statement dates (``scheduled == 1``)."""
    ev = pd.read_csv(path, comment="#")
    ev = ev.loc[ev["scheduled"] == 1]
    return sorted(pd.to_datetime(ev["date"]).dt.date)


# ------------------------------------------------------------------------------------- trigger


def trigger_frame(es: pd.DataFrame) -> pd.DataFrame:
    """Daily log return, r20 and z on the ES marked sessions (causal: z at d uses marks <= d).

    Args:
        es: ``daily_marks`` output for ES (index session; price, instrument_id).
    """
    p = es["price"].to_numpy(dtype=float)
    ids = es["instrument_id"].to_numpy()
    ret = np.full(len(p), np.nan)
    same = ids[1:] == ids[:-1]
    ret[1:] = np.where(same, np.log(p[1:] / p[:-1]), np.nan)
    r = pd.Series(ret, index=es.index)
    r20 = r.rolling(R_WINDOW, min_periods=R_MIN).sum()
    past = r20.shift(1).rolling(Z_WINDOW, min_periods=Z_MIN)
    z = (r20 - past.mean()) / past.std(ddof=1)
    return pd.DataFrame({"ret": r, "r20": r20, "z": z})


# --------------------------------------------------------------------------------------- trades


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One executed trade; P&L in yield bp per unit DV01 (no price levels)."""

    window: str
    trigger: date
    z: float
    entry: date
    exit: date
    rolls: int
    gross_bp: float
    net_bp: float
    fomc_bp: float
    outside_bp: float
    sessions: tuple[date, ...]  # entry .. exit (marked sessions)
    daily_net_bp: tuple[float, ...]  # one value per session in ``sessions``


@dataclass(slots=True, kw_only=True)
class SimResult:
    """Trades plus the bookkeeping of triggers that did not trade."""

    trades: list[Trade] = field(default_factory=list)
    dropped: list[date] = field(default_factory=list)  # validation triggers whose exit > data end
    dropped_sessions: int = 0  # every z < -1.5 session after the first dropped one
    blocked: int = 0  # z < -1.5 sessions while a position was open
    unfilled: list[date] = field(default_factory=list)  # trigger session without a Treasury mark


def hold_path(
    prices: Arr, ids: npt.NDArray[np.int64], i: int, j: int, duration: float
) -> tuple[Arr, int]:
    """Gross daily P&L (yield bp) of a long held from mark ``i`` to mark ``j``, and the roll count.

    Element ``k - i`` (k = i..j) is the P&L of the return ending at mark ``k``; element 0 is zero.
    A contract change between ``k - 1`` and ``k`` is a roll: that return is not observed (0).
    """
    out = np.zeros(j - i + 1)
    rolls = 0
    base = prices[i]
    for k in range(i + 1, j + 1):
        if ids[k] != ids[k - 1]:
            rolls += 1
            base = prices[k]
            continue
        out[k - i] = (prices[k] - prices[k - 1]) / base * 1e4 / duration
    return out, rolls


def window_of(d: date, windows: dict[str, tuple[date, date]]) -> str | None:
    """Name of the window containing trigger session ``d``."""
    return next((w for w, (a, b) in windows.items() if a <= d <= b), None)


def fomc_sessions(calendar: Sequence[date], dates: Iterable[date]) -> set[date]:
    """Marked sessions whose return lies in 15:00 T-2 .. 15:00 T+1 (returns ending T-1, T, T+1)."""
    idx = pd.Index(calendar)
    out: set[date] = set()
    for t in dates:
        k = int(idx.searchsorted(t))  # T itself, or the next marked session if T has no mark
        if k >= len(idx):
            continue
        out.update(idx[m] for m in (k - 1, k, k + 1) if 0 <= m < len(idx))
    return out


def simulate(
    z: pd.Series,
    marks: pd.DataFrame,
    *,
    duration: float,
    cost_order_bp: float,
    windows: dict[str, tuple[date, date]],
    fomc: set[date],
    z_entry: float = Z_ENTRY,
    above: bool = False,
    hold: int = HOLD,
    allow_exit_day: bool = False,
) -> SimResult:
    """Run the one-position-at-a-time rule over every trigger session in ``windows``.

    Args:
        z: trigger z by session (ES marked sessions).
        marks: Treasury marks (index session; price, instrument_id); its index is the session
            calendar for the hold count.
        duration: fixed duration of the contract (years).
        cost_order_bp: cost of one order (yield bp).
        windows: trigger windows by name.
        fomc: sessions whose return is inside the FOMC window.
        z_entry: trigger threshold.
        above: trigger on ``z > z_entry`` (placebo) instead of ``z < z_entry``.
        hold: sessions held.
        allow_exit_day: let a trigger on an exit session open the next trade (sensitivity; the
            registered reading ignores it because the position is open at the 14:59 mark).
    """
    cal = list(marks.index)
    pos = {d: n for n, d in enumerate(cal)}
    prices = marks["price"].to_numpy(dtype=float)
    ids = marks["instrument_id"].to_numpy(dtype=np.int64)
    hit = (z > z_entry) if above else (z < z_entry)
    res = SimResult()
    busy_until: date | None = None
    dropped_open = False
    for d in sorted(z.index[hit.fillna(False).to_numpy(dtype=bool)]):
        w = window_of(d, windows)
        if w is None:
            continue
        if dropped_open:
            res.dropped_sessions += 1
            continue
        if busy_until is not None and (d < busy_until or (d == busy_until and not allow_exit_day)):
            res.blocked += 1
            continue
        if d not in pos:
            res.unfilled.append(d)
            continue
        i = pos[d]
        j = i + hold
        if j >= len(cal):  # exit after the last session of the extract (2021-12-31)
            res.dropped.append(d)
            res.dropped_sessions += 1
            dropped_open = True
            continue
        gross, rolls = hold_path(prices, ids, i, j, duration)
        sess = tuple(cal[i : j + 1])
        net = gross.copy()
        net[0] -= cost_order_bp
        net[-1] -= cost_order_bp
        for k in range(1, len(sess)):
            if ids[i + k] != ids[i + k - 1]:
                net[k] -= 2.0 * cost_order_bp
        in_fomc = np.array([s in fomc for s in sess])
        res.trades.append(
            Trade(
                window=w,
                trigger=d,
                z=float(z.loc[d]),
                entry=cal[i],
                exit=cal[j],
                rolls=rolls,
                gross_bp=float(gross.sum()),
                net_bp=float(net.sum()),
                fomc_bp=float(gross[in_fomc].sum()),
                outside_bp=float(gross[~in_fomc].sum()),
                sessions=sess,
                daily_net_bp=tuple(float(x) for x in net),
            )
        )
        busy_until = cal[j]
    return res


# ------------------------------------------------------------------------------------------ SR3


def sr3_expiry(symbol: str, first_seen: date) -> date | None:
    """Last trading day proxy of an SR3 outright: third Wednesday three months after its month.

    The one-digit year is the first year >= ``first_seen.year - 1`` with that last digit.
    """
    if len(symbol) != 5 or symbol[3] not in MONTH_CODE or not symbol[4].isdigit():
        return None
    digit = int(symbol[4])
    year = first_seen.year - 1
    while year % 10 != digit:
        year += 1
    month = MONTH_CODE[symbol[3]] + 3
    if month > 12:
        month, year = month - 12, year + 1
    first = date(year, month, 1)
    wed = 1 + (2 - first.weekday()) % 7
    return date(year, month, wed + 14)


def sr3_panel(bars: pd.DataFrame, clock: int) -> tuple[pd.DataFrame, pd.Series, pd.DataFrame]:
    """SR3 outright marks (sessions x instrument_id): forward-filled, expiries, and unfilled.

    Mark = last close at or before the ``clock`` bar within the session (any earlier minute of the
    session counts); sessions without a trade carry the last mark (stale).
    """
    out = bars.loc[bars["symbol"].str.fullmatch(r"SR3[HMUZ]\d")]
    mod = minute_of_day(out["ts"])
    out = out.loc[mod <= clock].sort_values("ts")
    last = out.groupby(["session", "instrument_id"], sort=True).tail(1)
    panel = last.pivot_table(
        index="session", columns="instrument_id", values="close", aggfunc="last"
    )
    first = out.groupby("instrument_id").agg(symbol=("symbol", "first"), first=("session", "min"))
    exp = pd.Series(
        {iid: sr3_expiry(r.symbol, r.first) for iid, r in first.iterrows()}, dtype=object
    )
    panel = panel.sort_index()
    return panel.ffill(), exp.dropna(), panel


def sr3_stale(trades: Sequence[Trade], raw: pd.DataFrame, expiry: pd.Series) -> dict[str, int]:
    """Legs whose entry or exit mark is carried from an earlier session (no trade that session)."""
    filled = raw.ffill()
    n_entry = n_exit = 0
    for t in trades:
        legs = sr3_strip(filled, expiry, t.entry)
        n_entry += int(raw.reindex(index=[t.entry], columns=legs).isna().to_numpy().sum())
        n_exit += int(raw.reindex(index=[t.exit], columns=legs).isna().to_numpy().sum())
    return {"legs": 4 * len(trades), "stale_at_entry": n_entry, "stale_at_exit": n_exit}


def sr3_strip(panel: pd.DataFrame, expiry: pd.Series, d: date) -> list[int]:
    """Instrument ids of the 3rd-6th unexpired SR3 quarterlies at session ``d`` (1st = front)."""
    live = expiry[(expiry > d)]
    row = panel.loc[d]
    live = live[[iid for iid in live.index if bool(np.isfinite(row[iid]))]]
    order = live.sort_values().index.tolist()
    return [int(order[n - 1]) for n in SR3_LEGS if n - 1 < len(order)]


def simulate_sr3(
    z: pd.Series,
    calendar: Sequence[date],
    panel: pd.DataFrame,
    expiry: pd.Series,
    *,
    fomc: set[date],
    window: tuple[date, date],
) -> SimResult:
    """The rule on the SR3 strip 3rd-6th (equal DV01, same four contracts held 60 sessions)."""
    pos = {d: n for n, d in enumerate(calendar)}
    res = SimResult()
    busy_until: date | None = None
    dropped_open = False
    for d in sorted(z.index[(z < Z_ENTRY).fillna(False).to_numpy(dtype=bool)]):
        if not window[0] <= d <= window[1]:
            continue
        if dropped_open:
            res.dropped_sessions += 1
            continue
        if busy_until is not None and d <= busy_until:
            res.blocked += 1
            continue
        if d not in pos or d not in panel.index:
            res.unfilled.append(d)
            continue
        i = pos[d]
        j = i + HOLD
        if j >= len(calendar):
            res.dropped.append(d)
            res.dropped_sessions += 1
            dropped_open = True
            continue
        legs = sr3_strip(panel, expiry, d)
        if len(legs) < len(SR3_LEGS):
            res.unfilled.append(d)
            continue
        sess = tuple(calendar[i : j + 1])
        px = panel.reindex(index=list(sess), columns=legs).ffill().to_numpy(dtype=float)
        # long SR3 earns +100 x price change in bp of rate; equal DV01: mean over legs
        gross = np.zeros(len(sess))
        gross[1:] = np.nanmean(np.diff(px, axis=0) * 100.0, axis=1)
        net = gross.copy()
        net[0] -= SR3_ROUND_TRIP_BP / 2.0
        net[-1] -= SR3_ROUND_TRIP_BP / 2.0
        in_fomc = np.array([s in fomc for s in sess])
        res.trades.append(
            Trade(
                window="validation",
                trigger=d,
                z=float(z.loc[d]),
                entry=sess[0],
                exit=sess[-1],
                rolls=0,
                gross_bp=float(gross.sum()),
                net_bp=float(net.sum()),
                fomc_bp=float(gross[in_fomc].sum()),
                outside_bp=float(gross[~in_fomc].sum()),
                sessions=sess,
                daily_net_bp=tuple(float(x) for x in net),
            )
        )
        busy_until = sess[-1]
    return res


# ------------------------------------------------------------------------------------ statistics


def nw_t(x: npt.ArrayLike, lag: int = NW_LAG) -> float:
    """Newey-West (Bartlett, fixed lag) t of the mean; NaN if undefined."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    if n < 3:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return float(v.mean() / math.sqrt(s / n)) if s > 0 else math.nan


def simple_t(x: npt.ArrayLike) -> float:
    """Mean over its standard error (sample sd); NaN under two values."""
    v = np.asarray(x, dtype=float)
    if len(v) < 2 or float(v.std(ddof=1)) == 0.0:
        return math.nan
    return float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v))))


def daily_series(
    trades: Sequence[Trade], calendar: Sequence[date], start: date, end: date
) -> pd.Series:
    """Net daily marked P&L of ``trades`` on ``calendar`` from ``start`` to max(end, last exit)."""
    last = max([end, *(t.exit for t in trades)])
    days = [d for d in calendar if start <= d <= last]
    pos = {d: n for n, d in enumerate(days)}
    v = np.zeros(len(days))
    for t in trades:
        for d, x in zip(t.sessions, t.daily_net_bp, strict=True):
            v[pos[d]] += x
    return pd.Series(v, index=pd.Index(days))


def _nan_to_none(x: float) -> float | None:
    return None if not math.isfinite(x) else round(x, 4)


def summary(trades: Sequence[Trade], daily: pd.Series | None) -> dict[str, Any]:
    """README section 3 statistics for one set of trades."""
    net = np.array([t.net_bp for t in trades])
    gross = np.array([t.gross_bp for t in trades])
    if len(net) == 0:
        return {"n": 0}
    out: dict[str, Any] = {
        "n": len(net),
        "mean_net_bp": float(net.mean()),
        "sd_net_bp": float(net.std(ddof=1)) if len(net) > 1 else math.nan,
        "t_simple": simple_t(net),
        "mean_gross_bp": float(gross.mean()),
        "gross_t_simple": simple_t(gross),
        "hit_rate": float((net > 0).mean()),
        "mean_net_without_best_bp": float(np.sort(net)[:-1].mean()) if len(net) > 1 else math.nan,
        "sum_net_bp": float(net.sum()),
        "mean_fomc_part_bp": float(np.mean([t.fomc_bp for t in trades])),
        "mean_outside_part_bp": float(np.mean([t.outside_bp for t in trades])),
        "rolls": int(sum(t.rolls for t in trades)),
    }
    if daily is not None:
        out |= {
            "nw_t_daily": nw_t(daily.to_numpy()),
            "daily_days": len(daily),
            "daily_mean_net_bp": float(daily.mean()),
        }
    return {k: (_nan_to_none(v) if isinstance(v, float) else v) for k, v in out.items()}


def benchmark(
    marks: pd.DataFrame,
    *,
    duration: float,
    cost_order_bp: float,
    window: tuple[date, date],
    eligible: set[date] | None = None,
) -> dict[str, Any]:
    """Benchmark (b): long 60 sessions from every marked session in ``window`` (overlapping)."""
    cal = list(marks.index)
    prices = marks["price"].to_numpy(dtype=float)
    ids = marks["instrument_id"].to_numpy(dtype=np.int64)
    gross, net = [], []
    for i, d in enumerate(cal):
        if not window[0] <= d <= window[1] or i + HOLD >= len(cal):
            continue
        if eligible is not None and d not in eligible:
            continue
        g, rolls = hold_path(prices, ids, i, i + HOLD, duration)
        gross.append(float(g.sum()))
        net.append(float(g.sum()) - (2 + 2 * rolls) * cost_order_bp)
    return {
        "n_starts": len(net),
        "mean_gross_bp": _nan_to_none(float(np.mean(gross))) if gross else None,
        "mean_net_bp": _nan_to_none(float(np.mean(net))) if net else None,
    }


def impulse(
    marks: pd.DataFrame, triggers: Sequence[date], duration: float, lo: int = -20, hi: int = 80
) -> dict[str, dict[str, float | None]]:
    """Mean cumulative long-ZT P&L (bp) from the trigger mark, sessions ``lo..hi``, with 2 se."""
    cal = list(marks.index)
    pos = {d: n for n, d in enumerate(cal)}
    p = marks["price"].to_numpy(dtype=float)
    ids = marks["instrument_id"].to_numpy(dtype=np.int64)
    r = np.zeros(len(p))
    same = ids[1:] == ids[:-1]
    r[1:] = np.where(same, (p[1:] / p[:-1] - 1.0) * 1e4 / duration, 0.0)
    cum = np.cumsum(r)
    out: dict[str, dict[str, float | None]] = {}
    for h in (lo, -10, -5, 0, 5, 10, 20, 30, 40, 50, 60, hi):
        vals = [
            cum[pos[d] + h] - cum[pos[d]]
            for d in triggers
            if d in pos and 0 <= pos[d] + h < len(cal)
        ]
        v = np.asarray(vals)
        se = float(v.std(ddof=1) / math.sqrt(len(v))) if len(v) > 1 else math.nan
        out[str(h)] = {
            "n": float(len(v)),
            "mean_bp": _nan_to_none(float(v.mean())) if len(v) else None,
            "band2se_bp": _nan_to_none(2.0 * se),
        }
    return out


def concentration(trades: Sequence[Trade], daily: pd.Series) -> dict[str, Any]:
    """Best-trade and best-day shares, leave-one-year-out, book admission diagnostics."""
    net = np.array([t.net_bp for t in trades])
    total = float(net.sum())
    years = sorted({t.trigger.year for t in trades})
    by_year = {y: float(sum(t.net_bp for t in trades if t.trigger.year == y)) for y in years}
    loyo = {
        str(y): _nan_to_none(float(np.mean([t.net_bp for t in trades if t.trigger.year != y])))
        for y in years
    }
    best5 = float(daily.sort_values().iloc[:-5].mean()) if len(daily) > 5 else math.nan
    return {
        "best_trade_share_of_net": _nan_to_none(float(net.max() / total)) if total else None,
        "best_day_share_of_net": _nan_to_none(float(daily.max() / total)) if total else None,
        "net_by_trigger_year_bp": {str(y): round(v, 4) for y, v in by_year.items()},
        "max_year_share_of_net": (
            _nan_to_none(max(by_year.values()) / total) if total > 0 else None
        ),
        "leave_one_year_out_mean_net_bp": loyo,
        "daily_mean_without_five_best_days_bp": _nan_to_none(best5),
    }


def regime_table(trades: Sequence[Trade]) -> dict[str, Any]:
    """H1 statistics by the trigger's regime (PROCESS 2c item 5)."""
    out: dict[str, Any] = {}
    for name, (a, b) in REGIMES.items():
        sel = [t for t in trades if a <= t.trigger.year <= b]
        out[name] = summary(sel, None)
    return out


# --------------------------------------------------------------------------------------- output


def trade_rows(trades: Sequence[Trade], rule: str) -> list[dict[str, Any]]:
    """Rows of ``trades.csv`` (no prices)."""
    return [
        {
            "rule": rule,
            "window": t.window,
            "trigger_session": t.trigger.isoformat(),
            "trigger_z": round(t.z, 4),
            "entry_session": t.entry.isoformat(),
            "exit_session": t.exit.isoformat(),
            "rolls": t.rolls,
            # per-trade gross omitted: with rolls it would reveal the desk cost per order
            "net_bp": round(t.net_bp, 4),
            "fomc_part_gross_bp": round(t.fomc_bp, 4),
            "outside_part_gross_bp": round(t.outside_bp, 4),
        }
        for t in trades
    ]


def rule_block(
    res: SimResult, calendar: Sequence[date], windows: dict[str, tuple[date, date]]
) -> dict[str, Any]:
    """Per-window statistics of one rule (daily series from the window start)."""
    out: dict[str, Any] = {}
    for w, (a, b) in windows.items():
        tr = [t for t in res.trades if t.window == w]
        daily = daily_series(tr, calendar, a, b) if tr else None
        out[w] = summary(tr, daily)
    out["dropped_validation_triggers"] = [d.isoformat() for d in res.dropped]
    out["dropped_trigger_sessions"] = res.dropped_sessions
    out["blocked_trigger_sessions"] = res.blocked
    out["unfilled_triggers"] = [d.isoformat() for d in res.unfilled]
    return out


def gates(block: dict[str, Any]) -> dict[str, Any]:
    """README section 5 (development and validation)."""
    dev, val = block["development"], block["validation"]
    dev_mean = dev.get("mean_net_bp") or 0.0
    dev_nw = dev.get("nw_t_daily") or 0.0
    dev_simple = dev.get("t_simple") or 0.0
    val_mean = val.get("mean_net_bp") or 0.0
    return {
        "development_pass_nw_t": bool(dev_mean > 0 and dev_nw >= 1.0),
        "development_pass_simple_t": bool(dev_mean > 0 and dev_simple >= 1.0),
        "validation_pass": bool(val_mean > 0),
        "verdict": (
            "passes development and validation"
            if dev_mean > 0 and dev_nw >= 1.0 and val_mean > 0
            else "rejected"
        ),
    }


def trial_lines(rule: str, role: str, block: dict[str, Any], cost_id: str) -> list[dict[str, Any]]:
    """One ``trials.jsonl`` line per window."""
    lines = []
    for w in ("development", "validation"):
        s = block.get(w)
        if s is None:
            continue
        lines.append(
            {
                "study": "FPUT-1",
                "agent": "claude",
                "round": 1,
                "rule": rule,
                "role": role,
                "window": w,
                "cost_id": cost_id,
                "size_dv01_usd": 3000,
                "n": s.get("n", 0),
                "mean_net_bp": s.get("mean_net_bp"),
                "t_simple": s.get("t_simple"),
                "nw_t_daily": s.get("nw_t_daily"),
                "hit_rate": s.get("hit_rate"),
                "gross_mean_bp": s.get("mean_gross_bp"),
                "gross_t_simple": s.get("gross_t_simple"),
            }
        )
    return lines


def main() -> None:
    """Run H1, the secondaries and the diagnostics; write trades.csv, results.json, trials.jsonl."""
    d = data_dir()
    es = daily_marks(load_bars("ES", d), TRIGGER_CLOCK)
    trig = trigger_frame(es)
    z = trig["z"]
    fomc_all = fomc_dates()
    zt_bars = load_bars("ZT", d)
    zt = daily_marks(zt_bars, TRADE_CLOCK)
    zt_cal = list(zt.index)
    fomc_zt = fomc_sessions(zt_cal, fomc_all)
    c_zt = order_cost_bp("ZT", d)

    def run_zt(marks: pd.DataFrame, **extra: Any) -> SimResult:
        return simulate(
            z,
            marks,
            duration=DURATION["ZT"],
            cost_order_bp=c_zt,
            windows=WINDOWS,
            fomc=fomc_sessions(list(marks.index), fomc_all),
            **extra,
        )

    h1 = run_zt(zt)
    h1_block = rule_block(h1, zt_cal, WINDOWS)

    # secondaries
    zf = daily_marks(load_bars("ZF", d), TRADE_CLOCK)
    zf_res = simulate(
        z,
        zf,
        duration=DURATION["ZF"],
        cost_order_bp=order_cost_bp("ZF", d),
        windows=WINDOWS,
        fomc=fomc_sessions(list(zf.index), fomc_all),
    )
    zf_block = rule_block(zf_res, list(zf.index), WINDOWS)
    panel, expiry, panel_raw = sr3_panel(load_bars("SR3", d), TRADE_CLOCK)
    sr3_res = simulate_sr3(z, zt_cal, panel, expiry, fomc=fomc_zt, window=(SR3_START, DATA_END))
    sr3_tr = sr3_res.trades
    sr3_block: dict[str, Any] = {
        "validation": summary(sr3_tr, daily_series(sr3_tr, zt_cal, SR3_START, DATA_END)),
        "dropped_validation_triggers": [x.isoformat() for x in sr3_res.dropped],
        "unfilled_triggers": [x.isoformat() for x in sr3_res.unfilled],
        "window": [SR3_START.isoformat(), DATA_END.isoformat()],
    }

    # diagnostics (reported, never deciding)
    eligible = set(z.dropna().index)
    bench = {
        w: {
            "all_sessions": benchmark(zt, duration=DURATION["ZT"], cost_order_bp=c_zt, window=win),
            "z_defined_sessions": benchmark(
                zt, duration=DURATION["ZT"], cost_order_bp=c_zt, window=win, eligible=eligible
            ),
        }
        for w, win in WINDOWS.items()
    }
    late = daily_marks(zt_bars, TRADE_CLOCK + 1)
    late_res = run_zt(late)
    placebo = run_zt(zt, z_entry=1.5, above=True)
    exit_day = run_zt(zt, allow_exit_day=True)
    all_sessions = sorted(set(zt_bars["session"]))
    zt_all_cal = zt.reindex(all_sessions).ffill()  # unmarked sessions carry the last mark
    zt_all_cal = zt_all_cal.assign(instrument_id=zt_all_cal["instrument_id"].astype(np.int64))
    all_cal = run_zt(zt_all_cal)
    used = {s for t in h1.trades for s in (t.entry, t.exit)}
    deep = {
        w: {
            "z_le_-2": summary([t for t in h1.trades if t.window == w and t.z <= -2.0], None),
            "z_-2_to_-1.5": summary([t for t in h1.trades if t.window == w and t.z > -2.0], None),
        }
        for w in WINDOWS
    }
    trig_dates = [t.trigger for t in h1.trades]
    imp = {
        "all": impulse(zt, trig_dates, DURATION["ZT"]),
        **{
            name: impulse(zt, [x for x in trig_dates if a <= x.year <= b], DURATION["ZT"])
            for name, (a, b) in REGIMES.items()
        },
    }
    conc = {
        w: concentration(
            [t for t in h1.trades if t.window == w],
            daily_series([t for t in h1.trades if t.window == w], zt_cal, *WINDOWS[w]),
        )
        for w in WINDOWS
        if any(t.window == w for t in h1.trades)
    }
    coverage = {
        "es_marked_sessions": len(es),
        "es_exact_1459": int(es["exact"].sum()),
        "zt_marked_sessions": len(zt),
        "zt_exact_1500": int(zt["exact"].sum()),
        "zf_marked_sessions": len(zf),
        "es_roll_returns_dropped": int(
            (es["instrument_id"].to_numpy()[1:] != es["instrument_id"].to_numpy()[:-1]).sum()
        ),
        "first_z_session": str(z.first_valid_index()),
        "h1_entry_exit_marks_on_fallback_bar": int((~zt["exact"].reindex(sorted(used))).sum()),
        "fomc_scheduled_meetings_used": len(fomc_all),
    }
    below = z[z < Z_ENTRY]
    trig_list = [
        {"session": x.isoformat(), "z": round(float(v), 4)}
        for x, v in zip(list(below.index), below.to_numpy(), strict=True)
        if window_of(x, WINDOWS) is not None
    ]
    late_block = rule_block(late_res, list(late.index), WINDOWS)
    placebo_block = rule_block(placebo, zt_cal, WINDOWS)
    results: dict[str, Any] = {
        "study": "FPUT-1",
        "agent": "claude",
        "round": 1,
        "cost": {"H1_ZT": "desk-v1 at USD 3k DV01", "ZF": "desk-v1", "SR3": "tick-v1"},
        "coverage": coverage,
        "H1_ZT": h1_block,
        "gates_H1": gates(h1_block),
        "secondary_ZF": zf_block,
        "secondary_SR3_strip_3_6": sr3_block,
        "benchmark_b_ZT": bench,
        "regimes_H1": regime_table(h1.trades),
        "concentration_H1": conc,
        "impulse_H1_cum_bp": imp,
        "z_depth_H1": deep,
        "entry_one_bar_later_H1": late_block,
        "placebo_z_gt_1.5_long_ZT": placebo_block,
        "sensitivity_trigger_on_exit_day_H1": {
            **rule_block(exit_day, zt_cal, WINDOWS),
            "trades": trade_rows(exit_day.trades, "H1_ZT_exit_day_trigger"),
        },
        "sensitivity_all_extract_sessions_calendar_H1": {
            **rule_block(all_cal, list(zt_all_cal.index), WINDOWS),
            "trades": trade_rows(all_cal.trades, "H1_ZT_all_sessions"),
        },
        "sr3_stale_leg_marks_at_entry_or_exit": sr3_stale(sr3_tr, panel_raw, expiry),
        "sessions_with_z_below_-1.5": trig_list,
    }
    rows = (
        trade_rows(h1.trades, "H1_ZT")
        + trade_rows(zf_res.trades, "secondary_ZF")
        + trade_rows(sr3_tr, "secondary_SR3_strip_3_6")
    )
    trials = (
        trial_lines("H1_ZT", "primary", h1_block, "desk-v1")
        + trial_lines("secondary_ZF", "secondary", zf_block, "desk-v1")
        + trial_lines("secondary_SR3_strip_3_6", "secondary", sr3_block, "tick-v1")
        + trial_lines("H1_ZT_entry_15:01", "diagnostic", late_block, "desk-v1")
        + trial_lines("placebo_z_gt_1.5_long_ZT", "diagnostic", placebo_block, "desk-v1")
        + trial_lines(
            "H1_ZT_trigger_on_exit_day",
            "reading_sensitivity",
            results["sensitivity_trigger_on_exit_day_H1"],
            "desk-v1",
        )
        + trial_lines(
            "H1_ZT_all_extract_sessions_calendar",
            "reading_sensitivity",
            results["sensitivity_all_extract_sessions_calendar_H1"],
            "desk-v1",
        )
    )
    write_outputs(results, rows, trials)
    print(json.dumps({"H1": h1_block, "gates": results["gates_H1"]}, indent=1, default=str))


def write_outputs(
    results: dict[str, Any], rows: list[dict[str, Any]], trials: list[dict[str, Any]]
) -> None:
    """Write results.json, trades.csv and trials.jsonl beside this file."""
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    with (HERE / "trades.csv").open("w", newline="") as fh:
        wr = csv.DictWriter(fh, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(x) + "\n" for x in trials))


if __name__ == "__main__":
    main()
