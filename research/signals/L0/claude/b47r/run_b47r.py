"""CLOCKMIN-1 (L0 batch 47, screen R): the frozen CLOCKWF-1 machine on intraday minute windows.

Pre-registration: ``research/signals/L0/batch_2026-12-10_b47_clockplus.md`` (card CLOCKMIN-1). The
machine is ``research/signals/L0/claude/b42_recon/clockwf1_frozen.py``, imported unchanged (its
sha256 is asserted). Reused unchanged: the calendars (event sessions and release minutes,
``raw_calendars`` / ``build_clocks``), the master sessions, the six Treasury roots and the red pack
(``load_inputs``: contracts held, DV01, desk-v1 / tick-v1 order costs), ``select_year``
(walk-forward choice, training NW t with the automatic lag), ``size_year`` (equal risk, one scale
a year), the book's netting rule (orders of one contract at one minute are netted before cost),
``period_stats``, ``placebo_clocks`` and the OPS-1 footprint. This file replaces only the cells:
18 timed clocks x five minute windows (M1-M5) x the 12 instruments, on one-minute bar closes.

Run from the repository root::

    uv run --locked python research/signals/L0/claude/b47r/run_b47r.py

Everything read is dated on or before 2024-12-31; every input passes the frozen ``guard`` and the
run fails if any input is later. Outputs are aggregates only (no price level, no cost parameter):
``results.json`` and ``trials.jsonl`` in this folder.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = OUT.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
CARD: Final = "CLOCKMIN-1"
CANDIDATE: Final = "CLOCKMIN-1/H1/b47r"
RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1"
SEAL_END: Final = date(2024, 12, 31)  # last readable date (seal 2025-01-01)
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
}
SAMPLE_OF_PERIOD: Final = {"2013-2018": "development", "2019-2024": "validation"}
DECISION: Final = "2019-2024"
CW1_YEARS: Final = tuple(range(2019, 2025))
CW1_SHARPE_2019_2024: Final = 1.0405  # published: frozen default run (test years 2013-2024)
PASS_CORR: Final = 0.5
UNTIMED: Final = frozenset({"month_end", "quarter_end", "coupon15"})
STALE_MIN: Final = 15  # a price may be at most 15 minutes old
KIND_MIN: Final = 3  # an intraday window inside one session (new kind; frozen kinds are 0-2)

# Windows: (entry, exit) in minutes relative to the release minute T (card CLOCKMIN-1).
WINDOWS: Final[dict[str, tuple[int, int]]] = {
    "M1": (-60, -1),
    "M2": (-15, -1),
    "M3": (1, 15),
    "M4": (15, 60),
    "M5": (60, 180),
}
WINDOW_INDEX: Final = {w: i for i, w in enumerate(WINDOWS)}
CUT_WINDOW: Final = "M5"  # its exit is cut at the 15:00 mark
# Price points: name -> (first, last bar-start offset from T, which bar). A price "at minute tau"
# is the close of a bar that starts at tau - 1 or earlier (that bar closes at or before tau).
POINTS: Final[dict[str, tuple[int, int, str]]] = {
    "m60": (-60 - STALE_MIN, -61, "last"),  # price at T-60
    "m15": (-15 - STALE_MIN, -16, "last"),  # price at T-15
    "m1": (-1 - STALE_MIN, -2, "last"),  # price at T-1 (never the bar that starts at T-1)
    "p1": (0, 13, "first"),  # first price after the release minute (frozen W3 rule)
    "p15": (0, 14, "last"),  # price at T+15; never a bar from before the release
    "p60": (60 - STALE_MIN, 59, "last"),  # price at T+60
}
END_POINT: Final = "end"  # price at min(T+180, 15:00): bars [e-15, e-1]
WINDOW_POINTS: Final[dict[str, tuple[str, str]]] = {
    "M1": ("m60", "m1"),
    "M2": ("m15", "m1"),
    "M3": ("p1", "p15"),
    "M4": ("p15", "p60"),
    "M5": ("p60", END_POINT),
}

DATA_RULINGS: Final = (
    "R1 Seal. Test years 2013-2024 through the frozen make_config (any later year is refused). "
    "Every read is cut at 2024-12-31: the frozen load_inputs (harness 15:00 marks via the public "
    "readers, sample 'recent'; calendar CSVs, GSW and the buyback file cut on load) and this "
    "file's minute query (session_date <= 2024-12-31 inside the SQL, partitions year <= 2024); "
    "every frame passes the frozen guard(), which raises on a later row; the run fails if any "
    "input's latest date is after 2024-12-31. No post-pass read; 2025-2026 is never read.",
    "R2 Clocks and minutes. The 18 timed clocks of the frozen calendars (FOMC statement, FOMC "
    "minutes at 14:00, NFP, CPI, PPI, ECI + import prices, ISM manufacturing, ISM services, "
    "Conference Board, 2/3/5/7/10/20/30-year nominal auctions, TIPS auctions, refunding), with "
    "the frozen event sessions and release minutes T unchanged. Auctions: T = the competitive "
    "close (closing_time_comp, 11:30 or 13:00), as in the frozen machine; results are published "
    "a few minutes after the close, so they fall inside M3, and M1-M2 end before the close.",
    "R3 Bar timing. Bars are one-minute bars stamped at their start (rates_1m panel 'ts', "
    "norm/v1 'ts_event'); a bar that starts at minute m closes at m+1. The price at minute tau "
    "is the close of the last bar starting in [tau-15, tau-1] (so it is known at tau). Points: "
    "T-60 = bars T-75..T-61; T-15 = bars T-30..T-16; T-1 = bars T-16..T-2 (the bar starting at "
    "T-1, which may hold release trades, is never used: frozen W2 rule); T+15 = bars T..T+14; "
    "T+60 = bars T+45..T+59; the M5 exit e = min(T+180, 15:00) = bars e-15..e-1. M3 entry = the "
    "close of the first bar starting T..T+13 (the frozen W3 forward rule: the first price after "
    "the release minute, never a pre-release bar). A post-release price never uses a bar that "
    "starts before T. Minutes are New York wall-clock minutes of the session date.",
    "R4 Missing minutes. No bar in a point's range = no price; the event is then invalid for that "
    "instrument (neither trained on nor traded) and no other bar or contract is substituted. A "
    "price up to 15 minutes old is used as is (an unchanged price is a zero return). The event "
    "also needs the session's 15:00 mark row (frozen has_mark, which carries the contract and "
    "DV01) and a finite cost.",
    "R5 Windows. M1 T-60 -> T-1; M2 T-15 -> T-1; M3 T+1 -> T+15; M4 T+15 -> T+60; M5 T+60 -> "
    "min(T+180, 15:00). M5 is undefined (invalid) when T+60 >= 15:00 (FOMC statements and "
    "minutes at 14:00 or 14:15). Only M5 is cut: M4 of a 14:15 statement (2010-2012) runs to "
    "15:15. Every window lies inside one session and uses the contract held into that "
    "session's 15:00 mark (frozen 'into'), so no roll is crossed. Each window is traded in the "
    "test year of its session; it trains year Y if its session is before 1 January Y. 18 clocks "
    "x 5 windows x 12 instruments = 1,080 cells.",
    "R6 Returns. Treasury outrights: (exit price - entry price) x 100 / DV01 at the previous "
    "15:00 mark (the frozen pre/post convention), bp per USD 3k DV01 unit. DV01-neutral pairs "
    "0.5 unit long / 0.5 short of two outrights at the same minutes (frozen INSTRUMENTS); a pair "
    "is valid only when both legs have both prices. Red pack: the four GE/SR3 legs (positions "
    "5-8) held into the session's mark (frozen pack legs); each leg's (exit - entry) / 0.01 in bp, "
    "averaged; valid only if all four legs have both prices at the minute level.",
    "R7 Costs. desk-v1 per order at USD 3k DV01 for Treasury legs, tick-v1 for the pack (the "
    "frozen bases' per-session order cost); never written. Training charges each event two "
    "orders per leg (entry and exit, unnetted). The book nets orders of the same contract at the "
    "same minute before cost (frozen ledger rule): e.g. an M3 exit and an M4 entry at T+15 of "
    "two clocks on one day.",
    "R8 Machine (frozen, unchanged). n >= 30, training NW t (automatic lag) >= 2.5, both halves "
    "positive; one cell per clock with the highest t; equal risk with one scale per test year "
    "(no clock above one unit); OPS-1 buyback footprint (holding interval overlaps [mark before "
    "the operation, operation close], from 2024-05-01) excluded for Treasury cells; daily book "
    "on every master session (flat = 0), Sharpe x sqrt(252), book NW t at lag 10; lag-10 "
    "training variant reported only.",
    "R9 Placebo. 200 fake calendars from the frozen placebo_clocks (seeds 20261209 + k) applied "
    "to all 21 real clocks (so fake dates avoid every real clock date, month-end included); the "
    "18 timed fake clocks keep each year's real release minutes, shuffled, and go through the "
    "same machine. Percentile = share of placebo Sharpes below the real one (ties half).",
    "R10 CLOCKWF-1 comparison. Its daily book is recomputed by the frozen run_machine on the same "
    "loaded inputs with test years 2019-2024 only (primary lag, full book). Both books are on "
    "the same master sessions. Correlation = Pearson on the 2019-2024 daily nets; equal-risk "
    "sum = each book divided by its own 2019-2024 daily sd, summed; compared with CLOCKWF-1 "
    "alone. The frozen default run (test years 2013-2024) is checked against its published "
    "1.0405.",
)


# ------------------------------------------------------------------ the frozen machine


def load_frozen() -> ModuleType:
    """Import ``clockwf1_frozen.py`` unchanged after checking its sha256."""
    digest = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if digest != FROZEN_SHA256:
        msg = f"frozen machine changed: sha256 {digest}"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b47r", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


FROZEN: Final = load_frozen()
TIMED: Final = tuple(c for c in FROZEN.CLOCKS if c not in UNTIMED)
BASES: Final = FROZEN.BASES
BASE_INDEX: Final = FROZEN.BASE_INDEX
INSTRUMENTS: Final = FROZEN.INSTRUMENTS
CUT_MIN: Final = int(FROZEN.MARK_MIN)  # 15:00 New York
DAY: Final = int(FROZEN.DAY)


# ------------------------------------------------------------------ minute prices


def price_sql(ts: str, join: str = "") -> str:
    """DuckDB query: every price point of every (session, instrument, release minute)."""
    cols = []
    for name, (lo, hi, which) in POINTS.items():
        agg = "arg_max" if which == "last" else "arg_min"
        rng = f"m BETWEEN slot + ({lo}) AND slot + ({hi})"
        cols.append(f"{agg}(close, ts) FILTER (WHERE {rng}) AS px_{name}")
    e = f"least(slot + {WINDOWS[CUT_WINDOW][1]}, {CUT_MIN})"
    cols.append(
        f"arg_max(close, ts) FILTER (WHERE slot + {WINDOWS[CUT_WINDOW][0]} < {CUT_MIN} "
        f"AND m BETWEEN {e} - {STALE_MIN} AND {e} - 1) AS px_{END_POINT}"
    )
    lo_all = min(lo for lo, _, _ in POINTS.values())
    hi_all = WINDOWS[CUT_WINDOW][1] - 1
    return f"""
WITH bars AS (
    SELECT session_date, instrument_id, {ts} AS ts, close,
        60 * hour(timezone('America/New_York', {ts}))
            + minute(timezone('America/New_York', {ts})) AS m
    FROM read_parquet($path, hive_partitioning = true) {join}
    WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
        AND CAST(timezone('America/New_York', {ts}) AS DATE) = session_date
        AND hour(timezone('America/New_York', {ts})) BETWEEN $h0 AND $h1
),
slots AS (SELECT unnest($slots) AS slot)
SELECT session_date, instrument_id, slot,
    {", ".join(cols)}
FROM bars JOIN slots ON m BETWEEN slot + ({lo_all}) AND slot + ({hi_all})
GROUP BY session_date, instrument_id, slot
"""


def minute_prices(
    path: Path, ts_col: str, minutes: Sequence[int], end: date, need: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Price points (R3) of every (session, instrument, release minute) on or before ``end``.

    Raises:
        SealError: a returned row is dated after ``end`` (cannot happen: the query cuts there).
    """
    lo_all = min(lo for lo, _, _ in POINTS.values())
    hi_last = max(max(minutes) + max(hi for _, hi, _ in POINTS.values()), CUT_MIN - 1)
    params = {
        "path": str(path / "**" / "*.parquet"),
        "slots": list(minutes),
        "y1": end.year,
        "end": end,
        "h0": (min(minutes) + lo_all) // 60,
        "h1": hi_last // 60,
    }
    join = ""
    with FROZEN._connect() as con:
        if need is not None:
            con.register("need", need)
            join = "SEMI JOIN need USING (session_date, instrument_id)"
        out = con.execute(price_sql(ts_col, join), params).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    FROZEN.guard(f"minute:{path.name}", out["session_date"], end)
    return out


def window_returns(
    px: pd.DataFrame, scale: pd.Series, pos: Mapping[date, int], n: int, minutes: Sequence[int]
) -> FloatArray:
    """(window, slot, session) matrix of ``(exit - entry) x scale`` from one row per leg-slot.

    ``scale`` is aligned with ``px`` rows (100 / DV01 for Treasuries, 1 / 0.01 for pack legs).
    """
    out = np.full((len(WINDOWS), len(minutes), n), np.nan)
    if px.empty:
        return out
    sidx = {m: i for i, m in enumerate(minutes)}
    i = px["session_date"].map(pos)
    ok = i.notna().to_numpy()
    ii = i.to_numpy()[ok].astype(np.int64)
    ss = px["slot"].map(sidx).to_numpy()[ok].astype(np.int64)
    sc = scale.to_numpy(dtype=float)[ok]
    for w, (a, b) in WINDOW_POINTS.items():
        r = (px[f"px_{b}"].to_numpy(dtype=float) - px[f"px_{a}"].to_numpy(dtype=float))[ok] * sc
        out[WINDOW_INDEX[w], ss, ii] = r
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class MinBase:
    """One base instrument: minute-window returns and the frozen contract and cost arrays.

    ``ret[w, s, i]``: long P&L (bp per USD 3k DV01 unit) of window w at release minute s on
    session i (NaN = invalid). ``into[i]``: contracts held into the 15:00 mark of i. ``side[i]``:
    cost of one order of one unit on session i (never written out).
    """

    name: str
    ret: FloatArray
    has_mark: BoolArray
    side: FloatArray
    into: IntArray


def treasury_min_base(
    root: str,
    frozen_base: Any,
    *,
    tm: pd.DataFrame,
    px: pd.DataFrame,
    cal: Any,
    minutes: Sequence[int],
) -> MinBase:
    """Minute-window returns of one root on the contract held into each session's mark."""
    rows = tm.loc[tm["root"].eq(root)].sort_values("session_date").reset_index(drop=True)
    rows = rows.assign(prev_dv01=rows["dv01_bp"].shift(1))[
        ["session_date", "instrument_id", "prev_dv01"]
    ]
    px = px.assign(instrument_id=px["instrument_id"].astype(np.int64))
    rows = rows.assign(instrument_id=rows["instrument_id"].astype(np.int64))
    m = px.merge(rows, on=["session_date", "instrument_id"], how="inner")
    ret = window_returns(m, 100.0 / m["prev_dv01"], cal.pos, cal.n, minutes)
    return MinBase(
        name=root,
        ret=ret,
        has_mark=frozen_base.has_mark,
        side=frozen_base.side,
        into=frozen_base.into,
    )


def pack_min_base(
    frozen_pack: Any, pairs: pd.DataFrame, cal: Any, minutes: Sequence[int]
) -> MinBase:
    """Red-pack minute returns: the mean of the four legs held into the mark (all four needed)."""
    width = int(frozen_pack.into.shape[1])
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
    px = pd.concat(
        [
            minute_prices(norm / f"root={rt}", "ts_event", minutes, SEAL_END, pairs)
            for rt in ("GE", "SR3")
        ],
        ignore_index=True,
    )
    legs = pairs.assign(
        session_date=pd.to_datetime(pairs["session_date"]).dt.date,
        instrument_id=pairs["instrument_id"].astype(np.int64),
    ).drop_duplicates()
    n_legs = legs.groupby("session_date").size()
    px = px.assign(instrument_id=px["instrument_id"].astype(np.int64))
    px = px.merge(legs, on=["session_date", "instrument_id"], how="inner")
    g = window_returns_long(px).groupby(["session_date", "slot"])[list(WINDOWS)]
    full = g.mean().where(g.count() == width).reset_index()
    full = full.loc[full["session_date"].map(n_legs).eq(width)]
    ret = np.full((len(WINDOWS), len(minutes), cal.n), np.nan)
    if len(full):
        ii = full["session_date"].map(cal.pos)
        ok = ii.notna().to_numpy()
        sidx = {m: i for i, m in enumerate(minutes)}
        ss = full["slot"].map(sidx).to_numpy()[ok].astype(np.int64)
        for w in WINDOWS:
            ret[WINDOW_INDEX[w], ss, ii.to_numpy()[ok].astype(np.int64)] = full[w].to_numpy(
                dtype=float
            )[ok]
    return MinBase(
        name="PACK",
        ret=ret,
        has_mark=frozen_pack.has_mark,
        side=frozen_pack.side,
        into=frozen_pack.into,
    )


def window_returns_long(px: pd.DataFrame) -> pd.DataFrame:
    """Per pack leg and slot: each window's (exit - entry) / 0.01 in bp (long frame)."""
    data = {
        w: (px[f"px_{b}"].to_numpy(dtype=float) - px[f"px_{a}"].to_numpy(dtype=float)) / 0.01
        for w, (a, b) in WINDOW_POINTS.items()
    }
    return pd.DataFrame({"session_date": px["session_date"], "slot": px["slot"], **data})


# ------------------------------------------------------------------ windows, cells and the book


def min_spans(clock: Any, window: str, n: int, minutes: Sequence[int]) -> Any:
    """Entry and exit time codes of one clock's events in one minute window (a frozen ``Spans``)."""
    d = clock.d
    arr = np.asarray(minutes, dtype=np.int64)
    t = arr[np.clip(clock.slot, 0, None)] if len(arr) else np.zeros_like(d)
    lo, hi = WINDOWS[window]
    entry = t + lo
    exit_ = np.minimum(t + hi, CUT_MIN) if window == CUT_WINDOW else t + hi
    ok = (d >= 0) & (d < n) & (clock.slot >= 0) & (exit_ > entry)
    return FROZEN.Spans(
        kind=KIND_MIN,
        a=d.copy(),
        b=d.copy(),
        d=d,
        slot=clock.slot,
        ok=ok,
        entry_t=d * DAY + entry,
        exit_t=d * DAY + exit_,
    )


def base_stats(base: MinBase, window: str, sp: Any) -> tuple[FloatArray, FloatArray, BoolArray]:
    """Gross, standalone cost (two orders) and validity of one unit long, per event."""
    n = len(base.side)
    d = np.clip(sp.d, 0, n - 1)
    s = np.clip(sp.slot, 0, None)
    gross = base.ret[WINDOW_INDEX[window], s, d]
    cost = 2.0 * base.side[d]
    valid = sp.ok & base.has_mark[d] & np.isfinite(gross) & np.isfinite(cost)
    return gross, cost, valid


def build_cells(
    clocks: Mapping[str, Any], bases: Mapping[str, MinBase], n: int, minutes: Sequence[int]
) -> list[Any]:
    """Every (timed clock, window, instrument) cell as a frozen ``Cell`` (1,080 cells)."""
    cells: list[Any] = []
    for name in TIMED:
        clock = clocks[name]
        for w in WINDOWS:
            sp = min_spans(clock, w, n, minutes)
            per = {b: base_stats(bases[b], w, sp) for b in BASES}
            for inst, legs in INSTRUMENTS.items():
                gross = np.zeros(len(clock.d))
                cost = np.zeros(len(clock.d))
                valid = sp.ok.copy()
                for b, f in legs:
                    g, c, v = per[b]
                    gross = gross + f * np.nan_to_num(g)
                    cost = cost + abs(f) * np.nan_to_num(c)
                    valid = valid & v
                cells.append(
                    FROZEN.Cell(
                        clock=name,
                        window=w,
                        instrument=inst,
                        sp=sp,
                        gross=gross,
                        cost=cost,
                        valid=valid,
                    )
                )
    return cells


def ledger(
    bases: Mapping[str, MinBase], held: Sequence[Any], n: int
) -> tuple[FloatArray, FloatArray]:
    """Daily gross and netted cost of the held cells' traded events (frozen netting rule).

    Orders of the same base, contract and minute (time code) are summed before cost; cost =
    |net quantity| x the session's order cost.
    """
    gross = np.zeros(n)
    cost = np.zeros(n)
    tb: list[IntArray] = []
    tc: list[IntArray] = []
    tt: list[IntArray] = []
    tq: list[FloatArray] = []
    for h in held:
        m = h.test
        if not m.any():
            continue
        sp = h.cell.sp
        w = WINDOW_INDEX[h.cell.window]
        d, s = sp.d[m], sp.slot[m]
        for b, f in INSTRUMENTS[h.cell.instrument]:
            base = bases[b]
            size = h.sign * h.weight * f
            np.add.at(gross, d, size * base.ret[w, s, d])
            width = base.into.shape[1]
            for j in range(width):
                for time_code, q in ((sp.entry_t[m], size), (sp.exit_t[m], -size)):
                    tb.append(np.full(len(d), BASE_INDEX[b], dtype=np.int64))
                    tc.append(base.into[d, j])
                    tt.append(time_code)
                    tq.append(np.full(len(d), q / width))
    if tb:
        trades = pd.DataFrame(
            {
                "base": np.concatenate(tb),
                "contract": np.concatenate(tc),
                "time": np.concatenate(tt),
                "qty": np.concatenate(tq),
            }
        )
        net = trades.groupby(["base", "contract", "time"], sort=False)["qty"].sum().reset_index()
        q = net["qty"].abs().to_numpy()
        sess = (net["time"].to_numpy() // DAY).astype(np.int64)
        bidx = net["base"].to_numpy()
        side = np.empty(len(net))
        for b, bi in BASE_INDEX.items():
            sel = bidx == bi
            side[sel] = bases[b].side[sess[sel]]
        np.add.at(cost, sess, np.where(q > 1e-12, q * side, 0.0))
    return gross, cost


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Held cells per test year and the daily book."""

    held: dict[int, list[Any]]
    gross: FloatArray
    cost: FloatArray

    @property
    def net(self) -> FloatArray:
        """Daily net (bp per USD 3k DV01 unit)."""
        return self.gross - self.cost


def run_book(
    cells: Sequence[Any],
    bases: Mapping[str, MinBase],
    cal: Any,
    *,
    years: Sequence[int],
    lag: Any,
    footprints: Sequence[tuple[int, int]],
) -> Book:
    """Frozen walk-forward selection and sizing per test year, then the netted daily book."""
    held = {y: FROZEN.select_year(cells, cal, y, lag, footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    gross, cost = ledger(bases, every, cal.n)
    return Book(held=held, gross=gross, cost=cost)


# ------------------------------------------------------------------ loading


@contextmanager
def capture_frozen_loads() -> Iterator[dict[str, Any]]:
    """Run the frozen ``load_inputs`` while keeping its Treasury marks and pack leg ids.

    The frozen functions run unchanged; thin wrappers only record their inputs/outputs.
    """
    got: dict[str, Any] = {}
    orig_tm: Callable[..., pd.DataFrame] = FROZEN.load_treasury_marks
    orig_sp: Callable[..., pd.DataFrame] = FROZEN.slot_prices

    def tm_wrap(cfg: Any) -> pd.DataFrame:
        got["tm"] = out = orig_tm(cfg)
        return out

    def sp_wrap(
        path: Path, ts_col: str, slots: Any, end: date, need: pd.DataFrame | None = None
    ) -> pd.DataFrame:
        if need is not None:
            got.setdefault("pack_pairs", need.copy())
        return orig_sp(path, ts_col, slots, end, need)

    FROZEN.load_treasury_marks = tm_wrap
    FROZEN.slot_prices = sp_wrap
    try:
        yield got
    finally:
        FROZEN.load_treasury_marks = orig_tm
        FROZEN.slot_prices = orig_sp


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    """Frozen inputs plus the minute bases."""

    inp: Any
    bases: dict[str, MinBase]
    minutes: tuple[int, ...]
    census: dict[str, Any]


def load_all(cfg: Any) -> Loaded:
    """Frozen inputs (sealed) and minute-window returns of the six roots and the pack."""
    with capture_frozen_loads() as got:
        inp = FROZEN.load_inputs(cfg)
    minutes = tuple(int(m) for m in inp.slots.minutes)
    cal = inp.cal
    version = FROZEN.marks.store.latest_version("rates_1m", DATA_DIR)
    bases: dict[str, MinBase] = {}
    for root in FROZEN.TREASURY:
        panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
        px = minute_prices(panel, "ts", minutes, cfg.data_end)
        bases[root] = treasury_min_base(
            root, inp.bases[root], tm=got["tm"], px=px, cal=cal, minutes=minutes
        )
    bases["PACK"] = pack_min_base(inp.bases["PACK"], got["pack_pairs"], cal, minutes)
    census = coverage(inp.clocks, bases, cal.n, minutes)
    return Loaded(inp=inp, bases=bases, minutes=minutes, census=census)


def coverage(
    clocks: Mapping[str, Any], bases: Mapping[str, MinBase], n: int, minutes: Sequence[int]
) -> dict[str, Any]:
    """Share of real timed events with a valid return, per base and window (all years)."""
    out: dict[str, Any] = {}
    for b in BASES:
        out[b] = {}
        for w in WINDOWS:
            ok = tot = 0
            for name in TIMED:
                sp = min_spans(clocks[name], w, n, minutes)
                _, _, v = base_stats(bases[b], w, sp)
                ok += int(v.sum())
                tot += len(sp.d)
            out[b][w] = round(ok / tot, 4) if tot else 0.0
    return out


# ------------------------------------------------------------------ summaries


def stats(net: FloatArray, cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Frozen ``period_stats`` of one period."""
    return dict(FROZEN.period_stats(net, cal, list(years)))


def placebo_pct(values: Sequence[float], real: float) -> float:
    """Share of placebo Sharpes below the real one (ties half): the frozen ``_pct``."""
    return float(FROZEN._pct(np.asarray(values, dtype=float), real))


def held_summary(book: Book) -> dict[str, Any]:
    """Cells most often held (all test years and 2019-2024), by window and by instrument."""
    all_c: Counter[str] = Counter()
    dec_c: Counter[str] = Counter()
    by_w: Counter[str] = Counter()
    by_i: Counter[str] = Counter()
    per_year: dict[str, Any] = {}
    for y, hs in book.held.items():
        per_year[str(y)] = {
            "n_cells": len(hs),
            "cells": [
                {
                    "cell": h.cell.key,
                    "sign": h.sign,
                    "train_t": round(float(h.t), 3),
                    "train_n": h.n_train,
                    "relative_weight": round(float(h.weight), 4),
                    "test_events": int(h.test.sum()),
                }
                for h in hs
            ],
        }
        for h in hs:
            all_c[h.cell.key] += 1
            by_w[h.cell.window] += 1
            by_i[h.cell.instrument] += 1
            if y in PERIODS[DECISION]:
                dec_c[h.cell.key] += 1
    return {
        "most_held_all_years": all_c.most_common(12),
        "most_held_2019_2024": dec_c.most_common(12),
        "cell_years_by_window": dict(by_w.most_common()),
        "cell_years_by_instrument": dict(by_i.most_common()),
        "per_year": per_year,
    }


def contribution(book: Book, bases: Mapping[str, MinBase], cal: Any) -> dict[str, float]:
    """2019-2024 net bp by clock (each clock's cells alone, netted within the clock)."""
    m = np.isin(cal.year, PERIODS[DECISION])
    out: dict[str, float] = {}
    for name in TIMED:
        hs = [h for y, hy in book.held.items() for h in hy if h.cell.clock == name]
        if not hs:
            continue
        g, c = ledger(bases, hs, cal.n)
        out[name] = round(float((g - c)[m].sum()), 2)
    return dict(sorted(out.items(), key=lambda kv: kv[1]))


def clockwf1_book(inp: Any, years: Sequence[int]) -> pd.Series:
    """CLOCKWF-1's daily net from the frozen ``run_machine`` on the loaded inputs."""
    m = FROZEN.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=list(years),
        lag=FROZEN.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    return pd.Series(m.net["full"], index=pd.Index(inp.cal.days))


def compare(a_net: pd.Series, cw1: pd.Series, years: Sequence[int]) -> dict[str, Any]:
    """Daily correlation and the equal-risk sum of the two books over ``years``."""
    sel = [d.year in years for d in a_net.index]
    a = a_net.loc[sel]
    c = cw1.loc[sel]
    corr = float(np.corrcoef(a, c)[0, 1])
    s = (a / a.std(ddof=1) + c / c.std(ddof=1)).to_numpy(dtype=float)
    sh_sum = float(FROZEN.sharpe(s))
    sh_cw1 = float(FROZEN.sharpe(c.to_numpy(dtype=float)))
    sh_a = float(FROZEN.sharpe(a.to_numpy(dtype=float)))
    yr = np.array([d.year for d in a.index])
    return {
        "sessions": len(a),
        "daily_correlation": round(corr, 4),
        "clockmin1_sharpe": round(sh_a, 4),
        "clockwf1_sharpe": round(sh_cw1, 4),
        "equal_risk_sum_sharpe": round(sh_sum, 4),
        "equal_risk_sum_sharpe_by_year": {
            str(y): round(float(FROZEN.sharpe(s[yr == y])), 3) for y in years
        },
        "sum_beats_clockwf1": sh_sum > sh_cw1,
    }


# ------------------------------------------------------------------ run


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def run(n_placebo: int, test_years: Sequence[int] = TEST_YEARS) -> dict[str, Any]:
    """Load, run the machine, the placebo and the comparison; write results and trials."""
    t0 = time.time()
    cfg = FROZEN.make_config(list(test_years), post_pass=False)  # refuses any year after 2024
    if cfg.data_end != SEAL_END:
        msg = f"data end {cfg.data_end} is not the seal {SEAL_END}"
        raise FROZEN.SealError(msg)
    years = cfg.test_years
    ld = load_all(cfg)
    inp, bases, minutes = ld.inp, ld.bases, ld.minutes
    cal = inp.cal
    print(f"loaded in {time.time() - t0:.0f}s", file=sys.stderr)

    cells = build_cells(inp.clocks, bases, cal.n, minutes)
    common = {"years": years, "footprints": inp.footprints}
    book = run_book(cells, bases, cal, lag=FROZEN.PRIMARY_LAG, **common)
    variant = run_book(cells, bases, cal, lag=FROZEN.VARIANT_LAG, **common)

    pl: dict[str, list[float]] = {p: [] for p in PERIODS}
    shortfall = 0
    for k in range(n_placebo):
        fake, sf = FROZEN.placebo_clocks(inp.clocks, cal, np.random.default_rng(FROZEN.SEED + k))
        shortfall += sf
        pb = run_book(
            build_cells(fake, bases, cal.n, minutes), bases, cal, lag=FROZEN.PRIMARY_LAG, **common
        )
        for p, ys in PERIODS.items():
            pl[p].append(float(FROZEN.sharpe(pb.net[np.isin(cal.year, ys)])))
        if (k + 1) % 25 == 0:
            print(f"placebo {k + 1}/{n_placebo} {time.time() - t0:.0f}s", file=sys.stderr)

    periods = {p: stats(book.net, cal, ys) for p, ys in PERIODS.items()}
    placebo: dict[str, Any] = {"n": n_placebo, "fake_dates_off_weekday": shortfall}
    for p, ys in PERIODS.items():
        if n_placebo:
            v = np.array(pl[p])
            real = float(FROZEN.sharpe(book.net[np.isin(cal.year, ys)]))
            placebo[p] = {
                "percentile": placebo_pct(v, real),
                "p50": round(float(np.percentile(v, 50)), 4),
                "p95": round(float(np.percentile(v, 95)), 4),
                "p99": round(float(np.percentile(v, 99)), 4),
            }

    net = pd.Series(book.net, index=pd.Index(cal.days))
    cw1 = clockwf1_book(inp, CW1_YEARS)
    cw1_default = clockwf1_book(inp, FROZEN.DEFAULT_YEARS)
    cw1_default_sh = float(
        FROZEN.sharpe(cw1_default.loc[[d.year in CW1_YEARS for d in cw1_default.index]].to_numpy())
    )
    if not math.isclose(cw1_default_sh, CW1_SHARPE_2019_2024, abs_tol=5e-4):
        msg = f"CLOCKWF-1 default run gives {cw1_default_sh:.4f}, not {CW1_SHARPE_2019_2024}"
        raise RuntimeError(msg)
    comp = compare(net, cw1, CW1_YEARS)
    comp_default = compare(net, cw1_default, CW1_YEARS)
    comp_dev = compare(net, cw1_default, PERIODS["2013-2018"])

    dec = periods[DECISION]
    gates = {
        "sharpe_ge_0.7": dec["sharpe"] >= FROZEN.PASS_SHARPE,
        "nw_t_ge_2": dec["nw_t_lag10"] >= FROZEN.PASS_T,
        "years_positive_ge_4": dec["years_positive"] >= FROZEN.PASS_YEARS,
        "above_placebo_p95": bool(n_placebo)
        and placebo[DECISION]["percentile"] > FROZEN.PASS_PLACEBO_PCT,
        "corr_with_clockwf1_lt_0.5": comp["daily_correlation"] < PASS_CORR,
        "equal_risk_sum_beats_clockwf1": comp["sum_beats_clockwf1"],
    }
    if max(FROZEN.LOADED.values()) > SEAL_END.isoformat():
        msg = "seal breached"
        raise FROZEN.SealError(msg)
    results: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code_hash(),
        "frozen_machine_sha256": FROZEN_SHA256,
        "data_rulings": list(DATA_RULINGS),
        "frozen_rulings": list(FROZEN.RULINGS),
        "config": {
            "test_years": list(years),
            "periods": {p: list(ys) for p, ys in PERIODS.items()},
            "decision": DECISION,
            "training_lag": FROZEN.PRIMARY_LAG,
            "book_nw_lag": FROZEN.BOOK_NW_LAG,
            "windows_min_from_release": {w: list(v) for w, v in WINDOWS.items()},
            "price_points_bar_start_offsets": {k: list(v) for k, v in POINTS.items()},
            "clocks": list(TIMED),
            "instruments": list(INSTRUMENTS),
        },
        "seal": {
            "latest_date_loaded": dict(FROZEN.LOADED),
            "last_readable": SEAL_END.isoformat(),
        },
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "release_minutes": list(minutes),
            "cells_defined": len(cells),
            "ops1_operations": inp.n_ops,
            "valid_share_of_real_events": ld.census,
        },
        "clocks": {
            name: {
                "events": len(inp.clocks[name].d),
                "dropped_no_mark": inp.dropped[name],
                "per_test_year": {
                    str(y): int((cal.year[inp.clocks[name].d] == y).sum()) for y in years
                },
            }
            for name in TIMED
        },
        "book": {
            "periods": periods,
            "sharpe_by_year": {
                str(y): round(float(FROZEN.sharpe(book.net[cal.year == y])), 3) for y in years
            },
            "gross_only": {p: stats(book.gross, cal, ys) for p, ys in PERIODS.items()},
            "cost_share_of_gross": round(float(book.cost.sum() / book.gross.sum()), 4)
            if book.gross.sum() > 0
            else None,
            "variant_training_lag_10": {
                p: stats(variant.net, cal, ys) for p, ys in PERIODS.items()
            },
            "net_bp_by_clock_2019_2024": contribution(book, bases, cal),
        },
        "held": held_summary(book),
        "placebo": placebo,
        "clockwf1_comparison": {
            "clockwf1_test_years": list(CW1_YEARS),
            **comp,
            "check_frozen_default_run_2013_2024": {
                "clockwf1_sharpe_2019_2024": round(cw1_default_sh, 4),
                "daily_correlation": comp_default["daily_correlation"],
                "equal_risk_sum_sharpe": comp_default["equal_risk_sum_sharpe"],
            },
            "information_2013_2018_vs_default_run": {
                k: comp_dev[k]
                for k in (
                    "daily_correlation",
                    "clockmin1_sharpe",
                    "clockwf1_sharpe",
                    "equal_risk_sum_sharpe",
                )
            },
        },
        "verdict": {
            "gates": gates,
            "pass_screen_r": all(gates.values()),
            "both_builds_agree": "pending screen S",
        },
        "runtime_s": round(time.time() - t0, 1),
    }
    (OUT / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    write_trials(results)
    return results


def trial_rows(results: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Trial log rows: development = 2013-2018 test years, validation = 2019-2024."""
    rows: list[dict[str, Any]] = []
    note = (
        "L0 batch 47 screen R (Claude): CLOCKMIN-1, frozen CLOCKWF-1 machine on 18 timed clocks x "
        "5 minute windows x 12 instruments; rulings in L0/claude/b47r/REPORT.md"
    )
    book = results["book"]
    comp = results["clockwf1_comparison"]
    for period, sample in SAMPLE_OF_PERIOD.items():
        st = book["periods"][period]
        metrics: list[tuple[str, float, str, int]] = [
            ("sharpe", st["sharpe"], "annualised", st["sessions"]),
            ("nw_t_lag10", st["nw_t_lag10"], "t", st["sessions"]),
            ("years_positive", float(st["years_positive"]), "count", len(st["years"])),
            ("mean_daily_net_bp", st["mean_daily_net_bp"], "bp", st["sessions"]),
        ]
        pl = results["placebo"].get(period)
        if pl:
            metrics.append(("placebo_percentile", pl["percentile"], "pct", results["placebo"]["n"]))
        if period == DECISION:
            metrics += [
                ("corr_clockwf1", comp["daily_correlation"], "corr", comp["sessions"]),
                (
                    "equal_risk_sum_sharpe",
                    comp["equal_risk_sum_sharpe"],
                    "annualised",
                    comp["sessions"],
                ),
            ]
        for metric, value, unit, n_obs in metrics:
            v = float(value)
            rows.append(
                {
                    "candidate_id": CANDIDATE,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": round(v, 6),
                    "unit": unit,
                    "n_obs": int(n_obs),
                    "cost_id": COST_ID,
                    "code": results["code_sha256"],
                    "status": "ok" if math.isfinite(v) else "error",
                    "note": f"{note} | test years {period}",
                }
            )
    return rows


def write_trials(results: Mapping[str, Any]) -> None:
    """Write ``trials.jsonl`` (finite values only)."""
    rows = trial_rows(results)
    if any(r["status"] != "ok" for r in rows):
        msg = "non-finite trial value"
        raise ValueError(msg)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo`` (default 200)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=FROZEN.N_PLACEBO)
    args = ap.parse_args(argv)
    res = run(args.placebo)
    show = {
        "decision": res["book"]["periods"][DECISION],
        "development": res["book"]["periods"]["2013-2018"],
        "placebo": res["placebo"],
        "comparison": {k: v for k, v in res["clockwf1_comparison"].items() if "by_year" not in k},
        "verdict": res["verdict"],
        "latest_date_loaded": max(FROZEN.LOADED.values()),
    }
    print(json.dumps(show, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
