# ruff: noqa: PLR0915, PLR0917
"""SLOTWF-1 build W: the frozen CLOCKWF-1 machine with five intraday month-end slots (batch 52).

Binding text: card SLOTWF-1 of ``research/signals/L0/batch_2026-12-10_b52_reaction.md`` and its
rule ``research/ideas/round52_2026-12-10/SCOUT_INTRADAY.md`` (card A); the rulings are ``RULINGS``
below and in ``REPORT.md``. The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (sha256 checked)
for the calendar, clocks, the six Treasury roots and the red pack (marks, DV01 units, desk-v1 /
tick-v1 costs), its 972 cells, the walk-forward selection (``select_year``), equal-risk sizing,
the OPS-1 footprint, the fake-calendar placebo and the statistics. New here: five slot windows
S1-S5 of the ``month_end`` and ``quarter_end`` clocks (118 cells), their prices, and a ledger that
is the frozen ledger plus slot legs (orders still net per contract and minute before cost).
Run from the repo root::

    uv run --locked python research/signals/L0/claude/b52w/run_b52w.py

Nothing dated 2025-01-01 or later is read (the frozen guard checks every input). Writes
``results.json`` and ``trials.jsonl``. No 2025-2026 read exists for this card. Outputs are
aggregates only (no price level, no trade ledger, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, datetime, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.screen import marks

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
L0_CLAUDE: Final = HERE.parent
FROZEN_PATH: Final = L0_CLAUDE / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
FROZEN_RESULTS: Final = L0_CLAUDE / "b42_recon" / "clockwf1_frozen_results.json"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


if hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest() != FROZEN_SHA:
    _msg = "clockwf1_frozen.py changed: its sha256 no longer matches the frozen machine"
    raise RuntimeError(_msg)
F: Final = _load_module("clockwf1_frozen_b52w", FROZEN_PATH)

CARD: Final = "SLOTWF-1"
CANDIDATE: Final = "SLOTWF-1/H1/b52w"
RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1+tick-v1"
SEAL_END: Final = date(2024, 12, 31)
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
}
SAMPLE_PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "development": tuple(range(2013, 2019)),
    "validation": tuple(range(2019, 2023)),
    "recent": (2023, 2024),
}
DECISION: Final = "2019-2024"
DEV: Final = "2013-2018"

SLOT_CLOCKS: Final = ("month_end", "quarter_end")
SLOT_NAMES: Final = ("S1", "S2", "S3", "S4", "S5")
KIND_SLOT0: Final = 10  # legs of slot k have kind KIND_SLOT0 + k
NO_PACK_SLOTS: Final = frozenset({"S1"})
LOOKBACK: Final = 60  # minutes searched back from a boundary for the last bar close
B_0820: Final = 8 * 60 + 20
B_1429: Final = 14 * 60 + 29
B_1430: Final = 14 * 60 + 30
B_1615: Final = 16 * 60 + 15
LONDON_FIX: Final = (16, 0)  # 16:00 Europe/London
L_CHOICES: Final = (660, 720)  # 11:00 or 12:00 New York
BOUNDS: Final = (B_0820, 659, 661, 719, 721, B_1429, B_1430, B_1615)
SHIFT: Final = 5  # shift placebo: the session five before the clock date

PASS_SHARPE_DEC: Final = 1.14
PASS_T_DEC: Final = 2.5
PASS_SLOT_YEARS: Final = 4
PASS_PLACEBO_PCT: Final = 90.0

RULINGS: Final = (
    "1 Machine: clockwf1_frozen.py imported unchanged (sha256 checked); its 972 cells, "
    "select_year, size_year, ops_excluded, placebo_clocks, period statistics and seal guard are "
    "called as they are. The 118 slot cells are appended after the frozen cells (a tie in "
    "training t keeps the earlier cell, as in the frozen loop). Selection, sizing and the "
    "one-cell-per-clock "
    "rule are unchanged: a slot cell competes with W1, W2 and W4 of its clock.",
    "2 Boundary price: the price at boundary B (New York minute of session D) is the close of the "
    "last 1-minute bar whose start minute lies in [B - 60, B - 1] (bars of the New York date D; "
    "the frozen W2 convention, 60-minute lookback); none in that range = unknown (the event is "
    "invalid in that instrument). The 15:00 points are the harness marks (Treasury roots) and the "
    "settlements (red pack), exactly as the frozen machine uses them.",
    "3 Slots on session D: S1 mark D-1 to 08:20; S2 08:20 to L-1; S3 L+1 to 14:29; S4 14:30 to "
    "mark D; S5 mark D to 16:15. L = 16:00 Europe/London in New York time on D (zoneinfo): 11:00, "
    "or 12:00 in DST-mismatch sessions. The minutes L-1..L+1 and 14:29..14:30 belong to no slot.",
    "4 Contracts: S1-S4 trade the contract held into the mark of D (the panel front of D; S1 "
    "enters it at mark D-1 at the same price the frozen machine carries, prev_px). S5 trades the "
    "contract held after the mark of D: on a roll session it enters the next contract at its own "
    "14:00-14:59 mark (next_px) and exits at that contract's 16:15 price from norm/v1/ohlcv-1m; "
    "otherwise the front's panel bars. Red pack: S2-S4 use the legs held into D (fixed at the "
    "D-1 settlement), S5 the legs held after the D settlement; each leg's price is its own minute "
    "bar, the pack return is the mean over the four legs and unknown unless all four are known "
    "(the frozen rule).",
    "5 Units: one USD 3k DV01 unit as in the frozen machine. S1-S4 use the DV01 of the previous "
    "mark (prev_dv01, the frozen W2/W3 convention); S5 uses the DV01 of mark D (entry). Pack: "
    "price change / 0.01 (rate bp), as the frozen pack. S1 is valid only when the root's previous "
    "marked session is session D-1 of the master calendar.",
    "6 Validity and cost: an event is valid when D has a mark (S1 also D-1), the slot's prices are "
    "known and the exit lies inside the data. Training cost of one event = one entry and one exit "
    "order at the desk-v1 (Treasury) or tick-v1 (pack) cost of that session; no roll is crossed.",
    "7 Early closes: the session close = one minute after the last ZN bar start of the New York "
    "date; a slot whose end boundary is after that close is undefined on that session. On "
    "2010-2024 master sessions the earliest close is 16:15 (Friday before Labor Day and similar), "
    "so no month-end or quarter-end slot is undefined; the rule is applied on fake and shifted "
    "dates too.",
    "8 Ledger (daily, 15:00 to 15:00): the frozen ledger code for W1-W4 legs plus slot legs. S1-S4 "
    "P&L is booked on session D (inside mark D-1 to mark D); S5 P&L on session D+1 (after mark D), "
    "so an S5 event needs D+1 in the data. Orders: S1 at (D-1, 15:00) and (D, 08:20); S2 at "
    "08:20 and L-1; S3 at L+1 and 14:29; S4 at 14:30 and the 15:00 mark; S5 at the 15:00 mark and "
    "16:15. Orders of one contract at one minute net across all cells before cost (the frozen "
    "rule), so an S4 exit nets against a W4 entry at mark D, etc. Costs are booked on the session "
    "of the order (frozen convention).",
    "9 Walk-forward years: an event's training exit session is D (S5 exits at 16:15 on D) and its "
    "test year is the year of its entry session (D-1 for S1). Eligibility exactly as frozen (n >= "
    "30, automatic-lag NW t >= 2.5, both halves > 0, sign of the training mean gross).",
    "10 Slot-held sub-book: the legs of the held slot cells only, with their full-book weights, "
    "netted among themselves and costed the same way; its statistic is the summed daily net "
    "(bp per unit) over 2019-2024.",
    "11 Fake-calendar placebo: the frozen 200 calendars (placebo_clocks, seed 20261209 + k), the "
    "slot windows applied on the fake month-end and quarter-end dates, the whole machine re-run "
    "(1,090 cells). Percentile = share of placebo slot-sub-book nets below the real one (ties "
    "half; the frozen _pct), and the gate is percentile > 90 (frozen convention).",
    "12 Shift placebo (gate): the held slot cells (same cell, year, sign and weight) traded on the "
    "session five before each month-end / quarter-end date, dropped when that session is any "
    "real clock's date (all 21 clocks) or the OPS-1 footprint; one number. The 90th percentile of "
    "a one-point distribution is that point, so the gate reads: real sub-book net > shift net. "
    "Reported beside it: the machine re-run with the slot windows anchored on the shifted dates "
    "(selection included).",
    "13 Gate 1 on 2013-2018: the card's '>= 0.58' is the frozen 2013-2018 Sharpe (0.5792) rounded; "
    "its text says 2013-2018 'must not fall', so the gate is Sharpe >= 0.5792 (frozen value, four "
    "decimals). The literal '>= 0.58' reading is reported beside it. 2019-2024: Sharpe >= 1.14 "
    "literally. NW t = the frozen book convention (daily net, lag 10).",
    "14 Gate 3: a test year counts when at least one slot cell is held in it (whether or not an "
    "event of it was traded). Gate 5 (two builds agree) is decided at intake; this build reports "
    "it as pending.",
    "15 Verdict: if no slot cell is eligible in any test year 2013-2024, the result is 'no change' "
    "(card). Otherwise 'pass' if gates 1-4 hold (gate 5 at intake) and 'fail' if not.",
    "16 Seal: every input is cut at 2024-12-31 and checked by the frozen guard; no 2025-2026 read.",
)


# ------------------------------------------------------------------ clocks of the day


def london_fix_et(days: Sequence[date]) -> IntArray:
    """16:00 Europe/London in New York minutes of each date (660 or 720)."""
    ldn, ny = ZoneInfo("Europe/London"), ZoneInfo("America/New_York")
    out = np.empty(len(days), dtype=np.int64)
    for i, d in enumerate(days):
        t = datetime(d.year, d.month, d.day, *LONDON_FIX, tzinfo=ldn).astimezone(ny)
        out[i] = t.hour * 60 + t.minute
    if not set(np.unique(out).tolist()) <= set(L_CHOICES):
        msg = f"unexpected London 16:00 in New York minutes: {sorted(set(out.tolist()))}"
        raise ValueError(msg)
    return out


def slot_minutes(k: int, lmin: IntArray) -> tuple[IntArray, IntArray]:
    """Entry and exit New York minutes of slot k (S1 entry is the mark of the previous session)."""
    n = len(lmin)
    match k:
        case 0:
            return np.full(n, F.MARK_MIN), np.full(n, B_0820)
        case 1:
            return np.full(n, B_0820), lmin - 1
        case 2:
            return lmin + 1, np.full(n, B_1429)
        case 3:
            return np.full(n, B_1430), np.full(n, F.MARK_MIN)
        case 4:
            return np.full(n, F.MARK_MIN), np.full(n, B_1615)
        case _:
            msg = f"unknown slot {k}"
            raise ValueError(msg)


def slot_times(k: int, d: IntArray, lmin: IntArray) -> tuple[IntArray, IntArray]:
    """Entry and exit time codes (session * DAY + minute) of slot k on event sessions ``d``."""
    m0, m1 = slot_minutes(k, lmin[d])
    first = d - 1 if k == 0 else d
    return first * F.DAY + m0, d * F.DAY + m1


# ------------------------------------------------------------------ boundary prices

_BOUND_SQL: Final = """
WITH bars AS (
    SELECT session_date, instrument_id, {ts} AS ts, close,
        60 * hour(timezone('America/New_York', {ts}))
            + minute(timezone('America/New_York', {ts})) AS m
    FROM read_parquet($path, hive_partitioning = true) {join}
    WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
        AND CAST(timezone('America/New_York', {ts}) AS DATE) = session_date
        AND hour(timezone('America/New_York', {ts})) BETWEEN $h0 AND $h1
),
bounds AS (SELECT unnest($bounds) AS bound)
SELECT session_date, instrument_id, bound, arg_max(close, ts) AS px, max(m) AS bar_m
FROM bars JOIN bounds ON m BETWEEN bound - $lookback AND bound - 1
GROUP BY session_date, instrument_id, bound
"""

_CLOSE_SQL: Final = """
SELECT session_date,
    max(60 * hour(timezone('America/New_York', ts)) + minute(timezone('America/New_York', ts)))
        + 1 AS close_m
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
    AND CAST(timezone('America/New_York', ts) AS DATE) = session_date
GROUP BY session_date
"""


def boundary_prices(
    path: Path,
    ts_col: str,
    end: date,
    bounds: Sequence[int] = BOUNDS,
    need: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Close of the last bar starting in [B - 60, B - 1] for each boundary B, per contract and day.

    Returns columns ``session_date`` (date), ``instrument_id`` (int64), ``bound``, ``px`` and
    ``bar_m`` (start minute of the bar used, always < ``bound``). A price at B is known at B.
    """
    params = {
        "path": str(path / "**" / "*.parquet"),
        "bounds": [int(b) for b in bounds],
        "y1": end.year,
        "end": end,
        "h0": (min(bounds) - LOOKBACK) // 60,
        "h1": (max(bounds) - 1) // 60,
        "lookback": LOOKBACK,
    }
    join = ""
    with F._connect() as con:
        if need is not None:
            con.register("need", need)
            join = "SEMI JOIN need USING (session_date, instrument_id)"
        out = con.execute(_BOUND_SQL.format(ts=ts_col, join=join), params).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    out["instrument_id"] = out["instrument_id"].astype(np.int64)
    if len(out):
        F.guard(f"slots:{path.name}", out["session_date"], end)
    return out


def session_close(cal: Any, end: date) -> IntArray:
    """Close minute (New York) of each master session: one minute after the last ZN bar start."""
    version = marks.store.latest_version("rates_1m", DATA_DIR)
    panel = DATA_DIR / "panels" / "rates_1m" / str(version) / "root=ZN"
    with F._connect() as con:
        df = con.execute(
            _CLOSE_SQL, {"path": str(panel / "**" / "*.parquet"), "y1": end.year, "end": end}
        ).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    F.guard("session_close:ZN", df["session_date"], end)
    out = np.full(cal.n, -1, dtype=np.int64)
    i = df["session_date"].map(cal.pos)
    ok = i.notna().to_numpy()
    out[i.to_numpy()[ok].astype(np.int64)] = df["close_m"].to_numpy(dtype=np.int64)[ok]
    if (out < 0).any():
        msg = "a master session has no ZN bar"
        raise ValueError(msg)
    return out


def _pick(px: Mapping[int, FloatArray], minute: IntArray) -> FloatArray:
    """Per-row price at a row-dependent boundary minute."""
    out = np.full(len(minute), np.nan)
    for b in np.unique(minute):
        sel = minute == b
        out[sel] = px[int(b)][sel]
    return out


def _end_ok(k: int, lmin: IntArray, close_m: IntArray) -> BoolArray:
    """Slot k is defined on a session when its exit minute is not after the session close."""
    _, m1 = slot_minutes(k, lmin)
    return m1 <= close_m


def treasury_slot_returns(
    root: str,
    tm: pd.DataFrame,
    front_px: pd.DataFrame,
    next_px: pd.DataFrame,
    cal: Any,
    lmin: IntArray,
    close_m: IntArray,
) -> FloatArray:
    """Long P&L (bp per USD 3k DV01 unit) of slots S1-S5 on every master session, shape (5, n)."""
    n = cal.n
    rows = tm.loc[tm["root"].eq(root)].sort_values("session_date").reset_index(drop=True)
    rows = rows.assign(prev_dv01=rows["dv01_bp"].shift(1), prev_date=rows["session_date"].shift(1))
    idx = rows["session_date"].map(cal.pos)
    rows = rows.loc[idx.notna()].assign(i=idx[idx.notna()].astype(np.int64))
    rows = rows.assign(instrument_id=rows["instrument_id"].astype(np.int64))
    i = rows["i"].to_numpy(dtype=np.int64)
    wide = front_px.pivot_table(
        index=["session_date", "instrument_id"], columns="bound", values="px", aggfunc="first"
    )
    key = pd.MultiIndex.from_arrays([rows["session_date"], rows["instrument_id"]])
    px = {
        b: wide[b].reindex(key).to_numpy(dtype=float) if b in wide else np.full(len(rows), np.nan)
        for b in BOUNDS
    }
    nxt = next_px.loc[next_px["bound"].eq(B_1615)].set_index(["session_date", "instrument_id"])
    nxt = nxt[~nxt.index.duplicated()]["px"]
    nkey = pd.MultiIndex.from_arrays(
        [rows["session_date"], rows["next_instrument_id"].fillna(-1).astype(np.int64)]
    )
    after_1615 = nxt.reindex(nkey).to_numpy(dtype=float)
    roll = rows["roll_out"].to_numpy(dtype=bool)
    mark = rows["mark_px"].to_numpy(dtype=float)
    prev = rows["prev_px"].to_numpy(dtype=float)
    unit_prev = 100.0 / rows["prev_dv01"].to_numpy(dtype=float)
    unit_now = 100.0 / rows["dv01_bp"].to_numpy(dtype=float)
    lm = lmin[i]
    days = np.array(cal.days, dtype=object)
    prev_is_d1 = np.array(
        [p == (days[j - 1] if j > 0 else None) for p, j in zip(rows["prev_date"], i, strict=True)]
    )
    s1 = np.where(prev_is_d1, (px[B_0820] - prev) * unit_prev, np.nan)
    s2 = (_pick(px, lm - 1) - px[B_0820]) * unit_prev
    s3 = (px[B_1429] - _pick(px, lm + 1)) * unit_prev
    s4 = (mark - px[B_1430]) * unit_prev
    entry5 = np.where(roll, rows["next_px"].to_numpy(dtype=float), mark)
    exit5 = np.where(roll, after_1615, px[B_1615])
    s5 = (exit5 - entry5) * unit_now
    out = np.full((len(SLOT_NAMES), n), np.nan)
    for k, s in enumerate((s1, s2, s3, s4, s5)):
        out[k, i] = s
        out[k, ~_end_ok(k, lmin, close_m)] = np.nan
    return out


def pack_slot_returns(cal: Any, lmin: IntArray, close_m: IntArray) -> FloatArray:
    """Long P&L (rate bp) of the red pack in slots S2-S5 (S1 unused: NaN), shape (5, n).

    Legs as the frozen ``load_pack``: S2-S4 the legs held into D, S5 the legs held after D's
    settlement; prices from each leg's own 1-minute bars and settlements.
    """
    n = cal.n
    pk = marks.stir_pack_marks(F.PACK_POSITIONS, sample="recent")
    F.guard("stir_pack", pk["trade_date"], SEAL_END)
    ge = read_stir_strip("GE", date(2010, 1, 1), F.STIR_SWITCH + timedelta(days=1))
    sr = read_stir_strip("SR3", date(2022, 1, 1), SEAL_END + timedelta(days=1))
    strip = pd.concat([ge, sr], ignore_index=True)
    strip = strip.loc[strip["family"].eq("quarterly")].copy()
    strip["trade_date"] = pd.to_datetime(strip["trade_date"]).dt.date
    strip = strip.loc[strip["trade_date"] <= SEAL_END]
    F.guard("stir_strip", strip["trade_date"], SEAL_END)
    look = strip.set_index(["trade_date", "contract_key"])[["instrument_id", "settle_px"]]
    look = look[~look.index.duplicated()]
    pk = pk.assign(trade_date=pd.to_datetime(pk["trade_date"]).dt.date).reset_index(drop=True)
    legs_after = [str(x).split(",") for x in pk["legs"]]
    legs_into: list[list[str] | None] = [None, *legs_after[:-1]]
    width = F.PACK_POSITIONS[1] - F.PACK_POSITIONS[0] + 1
    rows: list[tuple[int, date, str, str]] = []
    for j, day in enumerate(pk["trade_date"]):
        i = cal.pos.get(day)
        if i is None:
            continue
        rows.extend((i, day, "after", k) for k in legs_after[j])
        held = legs_into[j]
        if held is not None:
            rows.extend((i, day, "into", k) for k in held)
    need = pd.DataFrame(rows, columns=["i", "session_date", "role", "contract_key"])
    got = look.reindex(pd.MultiIndex.from_arrays([need["session_date"], need["contract_key"]]))
    need = need.assign(
        instrument_id=got["instrument_id"].to_numpy(), settle=got["settle_px"].to_numpy(float)
    )
    need = need.dropna(subset=["instrument_id"]).assign(
        instrument_id=lambda f: f["instrument_id"].astype(np.int64)
    )
    pairs = need[["session_date", "instrument_id"]].drop_duplicates()
    pairs = pairs.assign(
        instrument_id=pairs["instrument_id"].astype(np.uint32),
        session_date=pd.to_datetime(pairs["session_date"]),
    )
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
    intr = pd.concat(
        [
            boundary_prices(norm / f"root={rt}", "ts_event", SEAL_END, need=pairs)
            for rt in ("GE", "SR3")
        ],
        ignore_index=True,
    )
    wide = intr.pivot_table(
        index=["session_date", "instrument_id"], columns="bound", values="px", aggfunc="first"
    )
    key = pd.MultiIndex.from_arrays([need["session_date"], need["instrument_id"]])
    px = {
        b: wide[b].reindex(key).to_numpy(dtype=float) if b in wide else np.full(len(need), np.nan)
        for b in BOUNDS
    }
    lm = lmin[need["i"].to_numpy(dtype=np.int64)]
    settle = need["settle"].to_numpy(dtype=float)
    into = need["role"].eq("into").to_numpy()
    per = {
        1: np.where(into, (_pick(px, lm - 1) - px[B_0820]) / 0.01, np.nan),
        2: np.where(into, (px[B_1429] - _pick(px, lm + 1)) / 0.01, np.nan),
        3: np.where(into, (settle - px[B_1430]) / 0.01, np.nan),
        4: np.where(~into, (px[B_1615] - settle) / 0.01, np.nan),
    }
    out = np.full((len(SLOT_NAMES), n), np.nan)
    for k, v in per.items():
        role = "into" if k < 4 else "after"
        frame = pd.DataFrame({"i": need["i"].to_numpy(), "v": v}).loc[
            need["role"].eq(role).to_numpy()
        ]
        agg = frame.groupby("i")["v"].agg(["mean", "count"])
        full = agg.loc[agg["count"] == width]
        out[k, full.index.to_numpy(dtype=np.int64)] = full["mean"].to_numpy(dtype=float)
        out[k, ~_end_ok(k, lmin, close_m)] = np.nan
    return out


# ------------------------------------------------------------------ inputs


@dataclass(frozen=True, slots=True, kw_only=True)
class World:
    """Frozen inputs plus the slot returns, the London clock and the session close."""

    inp: Any
    gslot: dict[str, FloatArray]  # base -> (5, n) long P&L per slot
    lmin: IntArray
    close_m: IntArray
    gslot_11: dict[str, FloatArray]  # the same with the London clock fixed at 11:00 (report)


def load_world() -> World:
    """Every input, cut at 2024-12-31."""
    cfg = F.make_config(TEST_YEARS, post_pass=False)
    inp = F.load_inputs(cfg)
    cal = inp.cal
    lmin = london_fix_et(cal.days)
    close_m = session_close(cal, SEAL_END)
    tm = F.load_treasury_marks(cfg)
    version = marks.store.latest_version("rates_1m", DATA_DIR)
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m"
    gslot: dict[str, FloatArray] = {}
    gslot_11: dict[str, FloatArray] = {}
    fixed11 = np.full(cal.n, L_CHOICES[0], dtype=np.int64)
    for root in F.TREASURY:
        panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
        front = boundary_prices(panel, "ts", SEAL_END)
        r = tm.loc[tm["root"].eq(root) & tm["roll_out"]]
        need = pd.DataFrame(
            {
                "session_date": pd.to_datetime(r["session_date"]),
                "instrument_id": r["next_instrument_id"].astype(np.int64).astype(np.uint32),
            }
        )
        nxt = boundary_prices(norm / f"root={root}", "ts_event", SEAL_END, (B_1615,), need)
        gslot[root] = treasury_slot_returns(root, tm, front, nxt, cal, lmin, close_m)
        gslot_11[root] = treasury_slot_returns(root, tm, front, nxt, cal, fixed11, close_m)
    gslot["PACK"] = pack_slot_returns(cal, lmin, close_m)
    gslot_11["PACK"] = gslot["PACK"]
    if max(F.LOADED.values()) > SEAL_END.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)
    return World(inp=inp, gslot=gslot, lmin=lmin, close_m=close_m, gslot_11=gslot_11)


# ------------------------------------------------------------------ cells


def slot_spans(clock: Any, k: int, n: int, lmin: IntArray) -> Any:
    """Spans of slot k of every event of ``clock`` (frozen ``Spans`` with kind KIND_SLOT0 + k)."""
    d = clock.d
    a = d - 1 if k == 0 else d.copy()
    b = d.copy()
    book_last = d + 1 if k == 4 else d  # S5 P&L is booked on D + 1
    ok = (a >= 0) & (book_last < n) & (d >= 0)
    dc = np.clip(d, 0, n - 1)
    entry_t, exit_t = slot_times(k, dc, lmin)
    return F.Spans(
        kind=KIND_SLOT0 + k,
        a=a,
        b=b,
        d=d,
        slot=np.full(len(d), -1, dtype=np.int64),
        ok=ok,
        entry_t=entry_t,
        exit_t=exit_t,
    )


def slot_leg_stats(
    base: Any, g: FloatArray, sp: Any, k: int
) -> tuple[FloatArray, FloatArray, BoolArray]:
    """Gross P&L, standalone cost (entry + exit order) and validity of one unit long in slot k."""
    n = len(base.r)
    a, d = np.clip(sp.a, 0, n - 1), np.clip(sp.d, 0, n - 1)
    gross = g[k, d]
    cost = base.side[a] + base.side[d]
    valid = sp.ok & base.has_mark[d]
    if k == 0:
        valid = valid & base.has_mark[a]
    return gross, cost, valid & np.isfinite(gross) & np.isfinite(cost)


def slot_cells(clocks: Mapping[str, Any], w: World) -> list[Any]:
    """The 118 slot cells of the month-end and quarter-end clocks in ``clocks``."""
    n = w.inp.cal.n
    out: list[Any] = []
    for name in SLOT_CLOCKS:
        clock = clocks[name]
        for k, sname in enumerate(SLOT_NAMES):
            sp = slot_spans(clock, k, n, w.lmin)
            per_base = {
                b: slot_leg_stats(w.inp.bases[b], w.gslot[b], sp, k)
                for b in F.BASES
                if not (b == "PACK" and sname in NO_PACK_SLOTS)
            }
            for inst, legs in F.INSTRUMENTS.items():
                if inst == "PACK" and sname in NO_PACK_SLOTS:
                    continue
                gross = np.zeros(len(clock.d))
                cost = np.zeros(len(clock.d))
                valid = sp.ok.copy()
                for b, f in legs:
                    g, c, v = per_base[b]
                    gross = gross + f * np.nan_to_num(g)
                    cost = cost + abs(f) * np.nan_to_num(c)
                    valid = valid & v
                out.append(
                    F.Cell(
                        clock=name,
                        window=sname,
                        instrument=inst,
                        sp=sp,
                        gross=gross,
                        cost=cost,
                        valid=valid,
                    )
                )
    return out


# ------------------------------------------------------------------ ledger


def ledger(
    bases: Sequence[Any],
    gslot: Sequence[FloatArray],
    legs: Any,
    n: int,
    slots: Any,
    lmin: IntArray,
) -> tuple[FloatArray, FloatArray]:
    """Daily gross P&L and netted cost: the frozen ``ledger`` code plus slot legs (ruling 8)."""
    gross = np.zeros(n)
    cost = np.zeros(n)
    tb: list[IntArray] = []
    tc: list[IntArray] = []
    tt: list[IntArray] = []
    tq: list[FloatArray] = []
    smin = slots.array

    def add(bi: int, contracts: IntArray, time: IntArray, qty: FloatArray) -> None:
        width = contracts.shape[1]
        for j in range(width):
            tb.append(np.full(len(time), bi, dtype=np.int64))
            tc.append(contracts[:, j])
            tt.append(time)
            tq.append(qty / width)

    for bi, base in enumerate(bases):
        m = legs.base == bi
        if not m.any():
            continue
        r0 = np.nan_to_num(base.r)
        mm = m & (legs.kind == F.KIND_MM)
        if mm.any():
            a, b, s = legs.a[mm], legs.b[mm], legs.size[mm]
            for off in range(1, int((b - a).max()) + 1):
                keep = a + off <= b
                np.add.at(gross, (a + off)[keep], s[keep] * r0[(a + off)[keep]])
                inner = keep & (a + off < b)
                inner &= base.has_mark[np.minimum(a + off, n - 1)]
                if inner.any():
                    j = (a + off)[inner]
                    add(bi, base.into[j], j * F.DAY + F.MARK_MIN, -s[inner])
                    add(bi, base.after[j], j * F.DAY + F.MARK_MIN, s[inner])
            add(bi, base.after[a], a * F.DAY + F.MARK_MIN, s)
            add(bi, base.into[b], b * F.DAY + F.MARK_MIN, -s)
        pre = m & (legs.kind == F.KIND_PRE)
        if pre.any():
            a, d, sl, s = legs.a[pre], legs.d[pre], legs.slot[pre], legs.size[pre]
            np.add.at(gross, d, s * base.pre[sl, d])
            add(bi, base.after[a], a * F.DAY + F.MARK_MIN, s)
            add(bi, base.into[d], d * F.DAY + smin[sl] - 1, -s)
        post = m & (legs.kind == F.KIND_POST)
        if post.any():
            d, sl, s = legs.d[post], legs.slot[post], legs.size[post]
            np.add.at(gross, d, s * base.post[sl, d])
            add(bi, base.into[d], d * F.DAY + smin[sl] + 1, s)
            add(bi, base.into[d], d * F.DAY + F.MARK_MIN, -s)
        for k in range(len(SLOT_NAMES)):
            sm = m & (legs.kind == KIND_SLOT0 + k)
            if not sm.any():
                continue
            d, s = legs.d[sm], legs.size[sm]
            np.add.at(gross, d + 1 if k == 4 else d, s * gslot[bi][k, d])
            t0, t1 = slot_times(k, d, lmin)
            c_in = base.after[d - 1] if k == 0 else (base.after[d] if k == 4 else base.into[d])
            c_out = base.after[d] if k == 4 else base.into[d]
            add(bi, c_in, t0, s)
            add(bi, c_out, t1, -s)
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
        sess = (net["time"].to_numpy() // F.DAY).astype(np.int64)
        bidx = net["base"].to_numpy()
        side = np.empty(len(net))
        for bi, base in enumerate(bases):
            sel = bidx == bi
            side[sel] = base.side[sess[sel]]
        np.add.at(cost, sess, np.where(q > 1e-12, q * side, 0.0))
    return gross, cost


# ------------------------------------------------------------------ the machine


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine:
    """One run: held cells per year, the full daily book and the slot-held sub-book."""

    held: dict[int, list[Any]]
    full: FloatArray
    slot_sub: FloatArray
    cells: list[Any]


def is_slot(h: Any) -> bool:
    """True when a held cell is a slot cell."""
    return h.cell.window in SLOT_NAMES


def book_net(w: World, held: Sequence[Any]) -> FloatArray:
    """Daily net of the given held cells (one netted ledger)."""
    legs = F.book_legs(held)
    bases = [w.inp.bases[b] for b in F.BASES]
    gs = [w.gslot[b] for b in F.BASES]
    g, c = ledger(bases, gs, legs, w.inp.cal.n, w.inp.slots, w.lmin)
    return g - c


def run_machine(
    clocks: Mapping[str, Any],
    w: World,
    *,
    years: Sequence[int] = TEST_YEARS,
    lag: Any = F.PRIMARY_LAG,
    with_slots: bool = True,
    slot_clocks: Mapping[str, Any] | None = None,
) -> Machine:
    """Frozen cells (+ slot cells), frozen walk-forward selection and sizing, netted books."""
    cal = w.inp.cal
    cells = F.build_cells(clocks, w.inp.bases, cal.n, w.inp.slots)
    if with_slots:
        cells = cells + slot_cells(slot_clocks if slot_clocks is not None else clocks, w)
    held = {y: F.select_year(cells, cal, y, lag, w.inp.footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    full = book_net(w, every)
    slot_sub = book_net(w, [h for h in every if is_slot(h)])
    return Machine(held=held, full=full, slot_sub=slot_sub, cells=cells)


def shifted_clocks(clocks: Mapping[str, Any], cal: Any, shift: int = SHIFT) -> dict[str, Any]:
    """Month-end and quarter-end clocks moved ``shift`` sessions earlier, off every real date."""
    used = np.zeros(cal.n, dtype=bool)
    for c in clocks.values():
        used[c.d] = True
    out: dict[str, Any] = {}
    for name in SLOT_CLOCKS:
        d = clocks[name].d - shift
        d = d[(d >= 0)]
        d = d[~used[d]]
        out[name] = F.Clock(name=name, d=d, slot=np.full(len(d), -1, dtype=np.int64))
    return out


def fixed_cell_book(w: World, real: Machine, moved: Mapping[str, Any]) -> FloatArray:
    """The real held slot cells (cell, year, sign, weight) traded on the moved clock dates."""
    cal = w.inp.cal
    cells = {c.key: c for c in slot_cells(moved, w)}
    out: list[Any] = []
    for y, hs in real.held.items():
        for h in hs:
            if not is_slot(h):
                continue
            c = cells[h.cell.key]
            entry_year = cal.year[np.clip(c.sp.a, 0, cal.n - 1)]
            test = c.valid & (entry_year == y)
            if c.instrument != "PACK" and w.inp.footprints:
                test = test & ~F.ops_excluded(c.sp, w.inp.footprints)
            out.append(replace(h, cell=c, test=test))
    return book_net(w, out)


# ------------------------------------------------------------------ statistics


def period_net(x: FloatArray, cal: Any, years: Sequence[int]) -> float:
    """Summed daily net over the sessions of ``years``."""
    return float(x[np.isin(cal.year, list(years))].sum())


def period_sharpe(x: FloatArray, cal: Any, years: Sequence[int]) -> float:
    """Annualised Sharpe of the daily series over ``years``."""
    return float(F.sharpe(x[np.isin(cal.year, list(years))]))


def _round(x: float, k: int = 4) -> float:
    return round(float(x), k) if math.isfinite(x) else 0.0


def training_paths(cells: Sequence[Any], cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Per slot cell and test year: training n, NW t, halves, eligibility, gross / round trip."""
    out: dict[str, Any] = {}
    for c in cells:
        if c.window not in SLOT_NAMES:
            continue
        exit_year = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
        row: dict[str, Any] = {}
        for y in years:
            train = c.valid & (exit_year < y)
            k = int(train.sum())
            if k < F.MIN_TRAIN:
                row[str(y)] = {"n": k, "t": None, "halves": None, "eligible": False}
                continue
            sign, t, sd, agree = F.train_screen(c.gross[train], c.cost[train], F.PRIMARY_LAG)
            ok = math.isfinite(t) and t >= F.T_MIN and agree and sd > 0
            row[str(y)] = {
                "n": k,
                "sign": sign,
                "t": _round(t, 3),
                "halves": bool(agree),
                "eligible": bool(ok),
                "gross_over_round_trip": _round(
                    sign * float(c.gross[train].mean()) / float(c.cost[train].mean()), 3
                ),
            }
        out[c.key] = row
    return out


def slot_t_summary(paths: Mapping[str, Any], years: Sequence[int]) -> dict[str, Any]:
    """Per (clock, slot) and year: the highest training t over instruments and its cell."""
    out: dict[str, Any] = {}
    for clock in SLOT_CLOCKS:
        for s in SLOT_NAMES:
            row: dict[str, Any] = {}
            for y in years:
                best: tuple[float, str, bool] | None = None
                for key, p in paths.items():
                    c, w_, inst = key.split("/", 2)
                    if c != clock or w_ != s:
                        continue
                    t = p[str(y)]["t"]
                    if t is None:
                        continue
                    if best is None or t > best[0]:
                        best = (t, inst, p[str(y)]["eligible"])
                row[str(y)] = (
                    None
                    if best is None
                    else {"max_t": best[0], "instrument": best[1], "eligible": best[2]}
                )
            out[f"{clock}/{s}"] = row
    return out


def gross_shares(w: World, mach: Machine) -> dict[str, Any]:
    """Held month-end cells: share of the signed W1 + W2 gross in each part of the two days.

    Parts: W1 (mark D-3 to D-1), S1-S4, the two gaps (L-1..L+1 and 14:29..14:30), and S5 (after
    mark D, outside W1 + W2, given as a ratio to the same denominator). Events of the held cell's
    test years where every part is valid; sign = the held sign.
    """
    cal = w.inp.cal
    keyed = {c.key: c for c in mach.cells}
    acc: dict[str, dict[str, float]] = {}
    counts: dict[str, int] = {}
    for y, hs in mach.held.items():
        for h in hs:
            if h.cell.clock != "month_end":
                continue
            inst = h.cell.instrument
            if inst == "PACK":
                continue
            parts = {
                "W1": keyed[f"month_end/W1/{inst}"],
                "W2": keyed[f"month_end/W2/{inst}"],
                **{s: keyed[f"month_end/{s}/{inst}"] for s in SLOT_NAMES},
            }
            yrs = cal.year[np.clip(parts["W2"].sp.d, 0, cal.n - 1)]
            ok = yrs == y
            for c in parts.values():
                ok = ok & c.valid
            period = period_of(y)
            a = acc.setdefault(period, dict.fromkeys((*parts, "gap"), 0.0))
            for k, c in parts.items():
                a[k] += float(h.sign * c.gross[ok].sum())
            a["gap"] += float(
                h.sign
                * (
                    parts["W2"].gross[ok]
                    - sum(parts[s].gross[ok] for s in ("S1", "S2", "S3", "S4"))
                ).sum()
            )
            counts[period] = counts.get(period, 0) + int(ok.sum())
    out: dict[str, Any] = {}
    for p, a in acc.items():
        den = a["W1"] + a["W2"]
        out[p] = {
            "events": counts[p],
            "signed_gross_w1_plus_w2_bp": _round(den, 2),
            "share": {
                k: _round(a[k] / den, 3) if den != 0 else None
                for k in ("W1", "S1", "S2", "S3", "S4", "gap", "S5")
            },
        }
    return out


def period_of(y: int) -> str:
    """Period label of a test year."""
    return DECISION if y >= 2019 else DEV


def london_check(w: World, mach: Machine) -> dict[str, Any]:
    """S2 and S3 on the month-ends whose London fix is at 12:00 New York (report item).

    Under the London clock and under a fixed 11:00 clock, signed by the held month-end cell's sign
    (its instrument and ZN), test years only.
    """
    cal = w.inp.cal
    me = w.inp.clocks["month_end"].d
    noon = w.lmin[me] == L_CHOICES[1]
    by_period = {
        p: int((noon & np.isin(cal.year[me], list(ys))).sum()) for p, ys in PERIODS.items()
    }
    dev_years = cal.year[me] < 2013
    by_period["2010-2012"] = int((noon & dev_years).sum())
    rows: dict[str, Any] = {}
    for y, hs in mach.held.items():
        for h in hs:
            if h.cell.clock != "month_end":
                continue
            ev = me[(cal.year[me] == y) & noon]
            for inst in sorted({h.cell.instrument, "ZN"} - {"PACK"}):
                legs = F.INSTRUMENTS[inst]
                for label, g in (("london", w.gslot), ("fixed_1100", w.gslot_11)):
                    for k, s in ((1, "S2"), (2, "S3")):
                        v = sum(f * g[b][k, ev] for b, f in legs)
                        v = h.sign * np.asarray(v, dtype=float)
                        r = rows.setdefault(
                            f"{inst}/{s}/{label}", {"events": 0, "signed_gross_sum_bp": 0.0}
                        )
                        fin = np.isfinite(v)
                        r["events"] += int(fin.sum())
                        r["signed_gross_sum_bp"] += float(v[fin].sum())
    for r in rows.values():
        r["signed_gross_mean_bp"] = (
            _round(r["signed_gross_sum_bp"] / r["events"], 3) if r["events"] else None
        )
        r["signed_gross_sum_bp"] = _round(r["signed_gross_sum_bp"], 3)
    return {"noon_fix_month_ends": by_period, "test_years_held_sign": rows}


def gross_to_round_trip(w: World, mach: Machine) -> dict[str, Any]:
    """Held slot cells: mean |signed gross| per traded event over the mean round trip (ratio)."""
    out: dict[str, Any] = {}
    for y, hs in mach.held.items():
        for h in hs:
            if not is_slot(h) or not h.test.any():
                continue
            g = h.sign * h.cell.gross[h.test]
            c = h.cell.cost[h.test]
            out[f"{y}:{h.cell.key}"] = _round(float(g.mean()) / float(c.mean()), 3)
    return out


# ------------------------------------------------------------------ run


def held_table(mach: Machine) -> dict[str, Any]:
    """Cells held per test year (all clocks) with slot cells flagged."""
    return {
        str(y): [
            {
                "cell": h.cell.key,
                "slot": is_slot(h),
                "sign": h.sign,
                "train_t": round(h.t, 3),
                "train_n": h.n_train,
                "relative_weight": round(h.weight, 4),
                "test_events": int(h.test.sum()),
            }
            for h in hs
        ]
        for y, hs in mach.held.items()
    }


def _pct(values: FloatArray, x: float) -> float:
    return float(F._pct(values, x))


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def run(n_placebo: int = F.N_PLACEBO) -> dict[str, Any]:
    """The screen: real machine, frozen comparison, placebos, gates; writes results and trials."""
    w = load_world()
    cal, clocks = w.inp.cal, w.inp.clocks
    real = run_machine(clocks, w)
    base = run_machine(clocks, w, with_slots=False)
    frozen = F.run_machine(
        clocks,
        w.inp.bases,
        cal,
        slots=w.inp.slots,
        years=TEST_YEARS,
        lag=F.PRIMARY_LAG,
        footprints=w.inp.footprints,
        books={"full": frozenset()},
    )
    frozen_net = frozen.net["full"]
    if not np.array_equal(base.full, frozen_net):
        msg = "slots removed, the build does not reproduce the frozen book exactly"
        raise RuntimeError(msg)

    periods: dict[str, Any] = {}
    for p, ys in PERIODS.items():
        st = F.period_stats(real.full, cal, ys)
        st_f = F.period_stats(frozen_net, cal, ys)
        m = np.isin(cal.year, list(ys))
        periods[p] = {
            "book": st,
            "frozen_clockwf1": st_f,
            "slot_sub_book": {
                "net_bp": _round(period_net(real.slot_sub, cal, ys), 3),
                "sharpe": _round(period_sharpe(real.slot_sub, cal, ys)),
                "active_sessions": int((real.slot_sub[m] != 0).sum()),
            },
            "daily_corr_with_frozen": _round(float(np.corrcoef(real.full[m], frozen_net[m])[0, 1]))
            if real.full[m].std() > 0
            else 0.0,
        }
    samples = {s: F.period_stats(real.full, cal, ys) for s, ys in SAMPLE_PERIODS.items()}
    years = {
        str(y): {
            "net_bp": _round(float(real.full[cal.year == y].sum()), 3),
            "net_bp_frozen": _round(float(frozen_net[cal.year == y].sum()), 3),
            "net_bp_slot_sub": _round(float(real.slot_sub[cal.year == y].sum()), 3),
            "sharpe": _round(float(F.sharpe(real.full[cal.year == y])), 3),
        }
        for y in TEST_YEARS
    }
    held = held_table(real)
    slot_years = {str(y): [h.cell.key for h in hs if is_slot(h)] for y, hs in real.held.items()}
    n_slot_years = sum(bool(v) for v in slot_years.values())
    paths = training_paths(real.cells, cal, TEST_YEARS)
    ever_eligible = sorted({k for k, row in paths.items() for v in row.values() if v["eligible"]})

    # placebo 1: the frozen 200 fake calendars, slot windows on the fake dates
    fake_sub = {p: [] for p in PERIODS}
    fake_book = {p: [] for p in PERIODS}
    fake_slot_years: list[int] = []
    for k in range(n_placebo):
        fake, _ = F.placebo_clocks(clocks, cal, np.random.default_rng(F.SEED + k))
        m = run_machine(fake, w)
        for p, ys in PERIODS.items():
            fake_sub[p].append(period_net(m.slot_sub, cal, ys))
            fake_book[p].append(period_sharpe(m.full, cal, ys))
        fake_slot_years.append(sum(any(is_slot(h) for h in hs) for hs in m.held.values()))
        if (k + 1) % 50 == 0:
            print(f"placebo {k + 1}/{n_placebo}", file=sys.stderr)

    # placebo 2: five sessions earlier
    moved = shifted_clocks(clocks, cal)
    shift_fixed = fixed_cell_book(w, real, moved)
    shift_rerun = run_machine(clocks, w, slot_clocks={**clocks, **moved})
    placebo: dict[str, Any] = {
        "fake_calendar": {
            "n": n_placebo,
            "slot_years_held_mean": _round(float(np.mean(fake_slot_years)), 3)
            if n_placebo
            else None,
        },
        "shift_5": {
            "events_month_end": len(moved["month_end"].d),
            "events_quarter_end": len(moved["quarter_end"].d),
        },
    }
    for p, ys in PERIODS.items():
        real_sub = period_net(real.slot_sub, cal, ys)
        entry: dict[str, Any] = {"real_slot_sub_net_bp": _round(real_sub, 3)}
        if n_placebo:
            v = np.array(fake_sub[p])
            b = np.array(fake_book[p])
            entry |= {
                "slot_sub_percentile": _pct(v, real_sub),
                "slot_sub_p50_bp": _round(float(np.percentile(v, 50)), 3),
                "slot_sub_p90_bp": _round(float(np.percentile(v, 90)), 3),
                "slot_sub_share_zero": _round(float((v == 0).mean()), 3),
                "book_sharpe_percentile": _pct(b, period_sharpe(real.full, cal, ys)),
                "book_sharpe_p95": _round(float(np.percentile(b, 95))),
            }
        placebo["fake_calendar"][p] = entry
        placebo["shift_5"][p] = {
            "fixed_cells_net_bp": _round(period_net(shift_fixed, cal, ys), 3),
            "reselected_slot_sub_net_bp": _round(period_net(shift_rerun.slot_sub, cal, ys), 3),
            "reselected_slot_years": sum(any(is_slot(h) for h in shift_rerun.held[y]) for y in ys),
        }

    dec, dev = periods[DECISION]["book"], periods[DEV]["book"]
    frozen_dev = periods[DEV]["frozen_clockwf1"]["sharpe"]
    real_sub_dec = period_net(real.slot_sub, cal, PERIODS[DECISION])
    fk = placebo["fake_calendar"][DECISION]
    gates = {
        "1_sharpe_2019_2024_ge_1.14": dec["sharpe"] >= PASS_SHARPE_DEC,
        "1_sharpe_2013_2018_not_below_frozen": dev["sharpe"] >= frozen_dev,
        "2_nw_t_2019_2024_ge_2.5": dec["nw_t_lag10"] >= PASS_T_DEC,
        "3_slot_cells_held_ge_4_years": n_slot_years >= PASS_SLOT_YEARS,
        "4a_slot_sub_net_2019_2024_gt_0": real_sub_dec > 0,
        "4b_above_fake_calendar_p90": bool(n_placebo)
        and fk.get("slot_sub_percentile", 0.0) > PASS_PLACEBO_PCT,
        "4c_above_shift_placebo": real_sub_dec > period_net(shift_fixed, cal, PERIODS[DECISION]),
    }
    if not ever_eligible:
        verdict = "no change"
    elif all(gates.values()):
        verdict = "pass (pending build X agreement)"
    else:
        verdict = "fail"
    results: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "build": "b52w",
        "code_sha256": code_hash(),
        "frozen_sha256": FROZEN_SHA,
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(TEST_YEARS),
            "data_end": SEAL_END.isoformat(),
            "post_pass_read": False,
            "cost_id": COST_ID,
            "training_lag": F.PRIMARY_LAG,
            "book_nw_lag": F.BOOK_NW_LAG,
        },
        "seal": {"latest_date_loaded": max(F.LOADED.values()), "per_input": dict(F.LOADED)},
        "data": {
            "sessions": cal.n,
            "cells_frozen": len(base.cells),
            "cells_added": len(real.cells) - len(base.cells),
            "cells_total": len(real.cells),
            "events": {c: len(clocks[c].d) for c in SLOT_CLOCKS},
            "noon_london_fix_sessions_month_end": int(
                (w.lmin[clocks["month_end"].d] == L_CHOICES[1]).sum()
            ),
            "earliest_session_close_minute_ny": int(w.close_m.min()),
            "valid_events_by_slot_cell": {
                c.key: int(c.valid.sum()) for c in real.cells if c.window in SLOT_NAMES
            },
        },
        "periods": periods,
        "samples": samples,
        "years": years,
        "held": held,
        "slot_cells_held_by_year": slot_years,
        "slot_years_held": n_slot_years,
        "slot_cells_ever_eligible": ever_eligible,
        "placebo": placebo,
        "gates": gates,
        "gate_5_builds_agree": "pending (build X, intake)",
        "verdict": verdict,
        "book_identical_to_frozen": bool(np.array_equal(real.full, frozen_net)),
        "report": {
            "training_t_by_slot": slot_t_summary(paths, TEST_YEARS),
            "training_t_paths": paths,
            "held_month_end_gross_shares": gross_shares(w, real),
            "london_noon_fix_check": london_check(w, real),
            "held_slot_gross_over_round_trip": gross_to_round_trip(w, real),
        },
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    write_trials(results)
    return results


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only)."""
    note = "L0 batch 52 build W (Claude), SLOTWF-1; rulings in L0/claude/b52w/REPORT.md"
    rows: list[dict[str, Any]] = []

    def put(sample: str, metric: str, value: float, unit: str, n_obs: int) -> None:
        v = float(value)
        if not math.isfinite(v):
            msg = f"non-finite trial value {metric}"
            raise ValueError(msg)
        rows.append(
            {
                "candidate_id": CANDIDATE,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": v,
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": res["code_sha256"],
                "status": "ok",
                "note": note,
            }
        )

    for sample, st in res["samples"].items():
        n = st["sessions"]
        put(sample, "sharpe", st["sharpe"], "ratio", n)
        put(sample, "nw_t_lag10", st["nw_t_lag10"], "t", n)
        put(sample, "mean_bp_per_session", st["mean_daily_net_bp"], "bp", n)
        put(sample, "years_positive", st["years_positive"], "count", n)
    for p, sample, tag in ((DEV, "development", ""), (DECISION, "validation", "_2019_2024")):
        per = res["periods"][p]
        n = per["book"]["sessions"]
        if tag:
            put(sample, f"sharpe{tag}", per["book"]["sharpe"], "ratio", n)
            put(sample, f"nw_t_lag10{tag}", per["book"]["nw_t_lag10"], "t", n)
        put(sample, f"clockwf1_sharpe{tag}", per["frozen_clockwf1"]["sharpe"], "ratio", n)
        put(sample, f"slot_sub_net_bp{tag}", per["slot_sub_book"]["net_bp"], "bp", n)
        fk = res["placebo"]["fake_calendar"][p]
        if "slot_sub_percentile" in fk:
            put(sample, f"slot_sub_placebo_percentile{tag}", fk["slot_sub_percentile"], "pct", n)
        put(
            sample,
            f"shift5_fixed_net_bp{tag}",
            res["placebo"]["shift_5"][p]["fixed_cells_net_bp"],
            "bp",
            n,
        )
    n = res["periods"][DECISION]["book"]["sessions"]
    put("validation", "slot_years_held", res["slot_years_held"], "count", n)
    put("validation", "l0_pass", float(res["verdict"].startswith("pass")), "bool", n)
    return rows


def write_trials(res: Mapping[str, Any]) -> None:
    """Write ``trials.jsonl``."""
    text = "".join(json.dumps(r) + "\n" for r in trial_rows(res))
    (HERE / "trials.jsonl").write_text(text)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo`` (default 200)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=F.N_PLACEBO)
    args = ap.parse_args(argv)
    res = run(args.placebo)
    show = {
        "periods": res["periods"],
        "slot_cells_held_by_year": res["slot_cells_held_by_year"],
        "ever_eligible": res["slot_cells_ever_eligible"],
        "placebo": res["placebo"],
        "gates": res["gates"],
        "verdict": res["verdict"],
        "latest_date_loaded": res["seal"]["latest_date_loaded"],
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
