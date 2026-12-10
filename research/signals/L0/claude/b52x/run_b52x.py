# ruff: noqa: PLR0912, PLR0915
"""SLOTWF-1 build X (L0 batch 52): the frozen CLOCKWF-1 machine with month-end intraday slots.

Binding text: card SLOTWF-1 of ``research/signals/L0/batch_2026-12-10_b52_reaction.md`` and card A
of ``research/ideas/round52_2026-12-10/SCOUT_INTRADAY.md``; the rulings are ``RULINGS`` below and
in ``REPORT.md``. The frozen machine ``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is
imported unchanged (its sha256 is checked). Reused unchanged: the calendars and 21 clocks, the
master sessions, the six Treasury roots and the red pack (marks, DV01 units, desk-v1 / tick-v1
order costs), the 972 frozen cells (``build_cells``), the walk-forward choice (``select_year``:
n >= 30, automatic-lag NW t >= 2.5, both halves > 0, one argmax cell per clock), equal-risk sizing
(``size_year``), the OPS-1 footprint, ``book_legs``, ``period_stats`` and the 200 fake calendars
(``placebo_clocks``, seeds 20261209 + k). New here: five intraday slots S1-S5 of session D added to
the window menu of ``month_end`` and ``quarter_end`` (118 cells, 1,090 in all), their 1-minute
prices, and a copy of the frozen book ledger that also books slot orders (same netting rule).
Run from the repository root::

    uv run --locked python research/signals/L0/claude/b52x/run_b52x.py

Everything read is dated on or before 2024-12-31 (every input passes the frozen ``guard``). There
is no 2025-2026 read. Outputs are aggregates only (no price level, no trade ledger, no cost level):
``results.json`` and ``trials.jsonl`` in this folder.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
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

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"


def load_frozen() -> ModuleType:
    """Import ``clockwf1_frozen.py`` unchanged after checking its sha256."""
    digest = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if digest != FROZEN_SHA256:
        msg = f"frozen machine changed: sha256 {digest}"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b52x", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = load_frozen()

CARD: Final = "SLOTWF-1"
CANDIDATE: Final = "SLOTWF-1/H1/b52x"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1+tick-v1"
SEAL_END: Final = date(2024, 12, 31)
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
}
SUB_PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2019-2022": tuple(range(2019, 2023)),
    "2023-2024": (2023, 2024),
}
SAMPLE_OF: Final = {
    "2013-2018": "development",
    "2019-2022": "validation",
    "2023-2024": "recent",
}
DECISION: Final = "2019-2024"
FROZEN_REFERENCE: Final = {"2013-2018": 0.5792, "2019-2024": 1.0405}  # frozen default run
PASS_SHARPE_DECISION: Final = 1.14
PASS_SHARPE_EARLY: Final = 0.58
PASS_T: Final = 2.5
PASS_SLOT_YEARS: Final = 4
PASS_PLACEBO_PCT: Final = 90.0
N_PLACEBO: Final = 200
SHIFT: Final = 5

SLOT_CLOCKS: Final = ("month_end", "quarter_end")
SLOTS: Final = ("S1", "S2", "S3", "S4", "S5")
KIND_SLOT0: Final = 10  # slot k has kind 10 + k (frozen kinds are 0-2)
DAY: Final = int(F.DAY)
MARK: Final = int(F.MARK_MIN)  # 15:00 New York
M0820: Final = 8 * 60 + 20
M1429: Final = 14 * 60 + 29
M1430: Final = 14 * 60 + 30
M1615: Final = 16 * 60 + 15
STALE: Final = 60  # a slot price is the last close of bars starting in [b - 60, b - 1]
NY: Final = ZoneInfo("America/New_York")
LONDON: Final = ZoneInfo("Europe/London")
L_USUAL: Final = 11 * 60  # London 16:00 in New York when both are on summer or winter time
L_LATE: Final = 12 * 60  # US summer time, UK winter time
# Price points (boundary minute b of session D, New York): the close of the last 1-minute bar that
# starts in [b - STALE, b - 1], i.e. the last price known at b. L = London 16:00 in New York.
BOUNDARY: Final[dict[str, int]] = {
    "p0820": M0820,
    "pLm_660": L_USUAL - 1,
    "pLm_720": L_LATE - 1,
    "pLp_660": L_USUAL + 1,
    "pLp_720": L_LATE + 1,
    "p1429": M1429,
    "p1430": M1430,
    "p1615": M1615,
}
POINTS: Final[dict[str, tuple[int, int]]] = {k: (b - STALE, b - 1) for k, b in BOUNDARY.items()}

RULINGS: Final = (
    "R1 Seal. Test years 2013-2024 through the frozen make_config (a later year is refused before "
    "anything is read). Every input is cut at 2024-12-31: the frozen load_inputs (harness 15:00 "
    "marks via the public readers, sample 'recent'; calendar CSVs, GSW, buyback file) and this "
    "file's minute queries (session_date <= 2024-12-31 in the SQL, year partitions <= 2024); every "
    "frame passes the frozen guard() and the run fails if any input's latest date is later. No "
    "2025-2026 read exists in this script (card: none).",
    "R2 Slot prices. A price at boundary minute b of session D (New York wall clock, bars on the "
    "calendar date D) is the close of the last 1-minute bar starting in [b-60, b-1] (bars are "
    "stamped at their start, so that bar closes at or before b; the card's 'last close of bars "
    "starting before the boundary', with the frozen W2 60-minute look-back). No bar in the range "
    "= no price = the event is invalid for that instrument (not trained, not traded). The mark "
    "points are the harness 15:00 marks (Treasuries) and settlements (pack), as in the frozen "
    "machine. Boundaries: S1 exit 08:20; S2 08:20 -> L-1; S3 L+1 -> 14:29; S4 14:30 -> mark D; "
    "S5 mark D -> 16:15, so the S2 exit uses bars up to L-2 and the S3 entry the bar starting at "
    "L (it closes at L+1).",
    "R3 London. L = London 16:00 converted to New York on date D (zoneinfo): 11:00, or 12:00 when "
    "the US is on summer time and the UK is not (late March, late October / early November).",
    "R4 Contracts and units. S1-S4 trade the contract held into mark D (frozen 'into'); S1 enters "
    "at mark D-1 in the contract held after mark D-1 (frozen 'after', as the frozen W2) and its "
    "entry price is the harness prev_px of D (same contract); S1 is valid only when the root's "
    "previous marked session is the master session D-1 and both have marks. S5 trades the "
    "contract held after mark D (the frozen roll rule: on a roll session the new contract), entry "
    "= its 15:00 mark (mark_px, or the harness next_px on a roll session), exit = its 16:15 price "
    "(rates_1m panel for the front; norm/v1 ohlcv-1m for the new contract on roll sessions, which "
    "holds identical bars). Treasury P&L = price change x 100 / DV01, bp per USD 3k DV01 unit, "
    "DV01 at the previous mark for S1-S4 (frozen pre/post convention) and at mark D for S5. Pairs "
    "0.5 / 0.5 (frozen INSTRUMENTS); a pair needs both legs. Red pack (S2-S5 only; card: not in "
    "S1): the four GE/SR3 legs held into mark D (S2-S4; S4 exits at D's settlement) or after it "
    "(S5; entry at D's settlement), each leg's change / 0.01 in bp, averaged; all four legs "
    "needed.",
    "R5 Early closes. A slot is undefined on a session whose close (last ZN bar start + 1 minute "
    "on date D) is before the slot's exit boundary. Sessions closing before 15:00 have no mark and "
    "are not master sessions (frozen C1); the earliest close among master sessions is 16:15 "
    "(pre-holiday sessions), where S5 ends exactly at the close and is therefore defined. The "
    "count of such month-ends is reported.",
    "R6 Cells. 2 clocks x (S1: 11 instruments + S2-S5: 4 x 12) = 118 slot cells appended after "
    "the frozen 972 (1,090). Spans: S1 entry session D-1, all others D; exit session D. "
    "Walk-forward exactly as frozen: a slot event trains year Y if its exit session is before 1 "
    "January Y and is traded in the test year of its entry session; per clock the eligible cell "
    "(slot or daily) with the highest training t is held; ties keep the earlier cell (frozen "
    "cells come first). Training cost per event = one order at entry + one at exit per leg "
    "(unnetted), at the session of each order.",
    "R7 Book. One ledger books every held cell (frozen legs exactly as the frozen ledger, slot "
    "legs added) and nets orders of the same contract at the same minute before cost (frozen rule "
    "4). A slot's gross and its orders are booked on the session of its time code: S1's entry "
    "order on D-1, everything else on D (S5 included: its P&L is realised by 16:15 on D). With no "
    "slot cell the ledger reproduces the frozen book exactly (checked in the run).",
    "R8 Slot-held sub-book. The legs of the slot cells held in the real run, with their book "
    "sizes, through the same ledger on their own (netting among themselves only). Statistic: "
    "summed net 2019-2024 (bp per USD 3k DV01 unit). If no slot cell is held it is 0.",
    "R9 Placebo 1 (frozen fake calendars). The 200 frozen fake calendars (placebo_clocks, seeds "
    "20261209 + k, all 21 clocks redrawn); the slot windows are applied on the fake month-end and "
    "quarter-end dates; the whole machine (1,090 cells) is re-run on each; the placebo value is "
    "that run's slot-held sub-book 2019-2024 net (0 when the run holds no slot cell). Percentile "
    "= share of placebo values below the real one (ties half).",
    "R10 Placebo 2 (shift). Shifted clocks: each month-end (quarter-end) session D -> D-5 sessions,"
    " kept only when D-5 is no real date of any of the 21 clocks. Primary (the card's 'the same "
    "slot cells'): the slot cells held in the real run, with their signs, sizes and test years, "
    "applied to the shifted dates (OPS-1 rule applied) -> sub-book 2019-2024 net. One shift gives "
    "one value, so its 90th percentile is that value and the gate is real > shifted. Secondary "
    "(reported): the machine re-run with the two clocks replaced by their shifts (all their "
    "windows, slots included), other clocks real; its slot-held sub-book net.",
    "R11 Gates (decision 2019-2024; card unchanged): book Sharpe >= 1.14 on 2019-2024 and >= 0.58 "
    "on 2013-2018 (applied to the unrounded Sharpe; the frozen book itself is 0.5792 there); book "
    "NW t (lag 10, frozen ruling 8) >= 2.5 on 2019-2024; slot cells held in >= 4 of the 12 test "
    "years; slot-held sub-book net > 0 on 2019-2024 and above the 90th percentile of both "
    "placebos; both builds agree (pending). 'No change' when no slot cell is ever eligible "
    "(n >= 30, t >= 2.5, both halves > 0) in any test year.",
    "R12 Report items (descriptive). Training t paths: every slot cell's frozen training screen "
    "for each test year. Share of month-end gross: for the month-end cell held by the frozen run "
    "each year, its signed gross over that year's traded events split into W1, S1-S4, the two "
    "gaps (L-1 -> L+1, 14:29 -> 14:30) and S5, as shares of W1 + W2 (events where W1, W2 and "
    "S1-S4 are all valid). London check: S2 / S3 gross on month-ends with the fix at 12:00 New "
    "York versus 11:00, and with a naive fixed 11:00 boundary on the 12:00 days.",
)


# ------------------------------------------------------------------ minute prices


_POINT_SQL: Final = """
WITH bars AS (
    SELECT session_date, instrument_id, {ts} AS ts, close,
        60 * hour(timezone('America/New_York', {ts}))
            + minute(timezone('America/New_York', {ts})) AS m
    FROM read_parquet($path, hive_partitioning = true) {join}
    WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
        AND CAST(timezone('America/New_York', {ts}) AS DATE) = session_date
        AND hour(timezone('America/New_York', {ts})) BETWEEN $h0 AND $h1
)
SELECT b.session_date, b.instrument_id, p.point, arg_max(b.close, b.ts) AS px
FROM bars b JOIN pts p ON b.m BETWEEN p.lo AND p.hi
GROUP BY b.session_date, b.instrument_id, p.point
"""


def point_prices(
    path: Path, ts_col: str, end: date, need: pd.DataFrame | None = None
) -> pd.DataFrame:
    """Slot price points (R2) per (session, instrument), one column per point, through ``end``.

    Raises:
        SealError: a returned row is dated after ``end`` (the query cuts there).
    """
    pts = pd.DataFrame(
        {
            "point": list(POINTS),
            "lo": [lo for lo, _ in POINTS.values()],
            "hi": [hi for _, hi in POINTS.values()],
        }
    )
    params = {
        "path": str(path / "**" / "*.parquet"),
        "y1": end.year,
        "end": end,
        "h0": min(lo for lo, _ in POINTS.values()) // 60,
        "h1": max(hi for _, hi in POINTS.values()) // 60,
    }
    join = ""
    with F._connect() as con:
        con.register("pts", pts)
        if need is not None:
            con.register("need", need)
            join = "SEMI JOIN need USING (session_date, instrument_id)"
        long = con.execute(_POINT_SQL.format(ts=ts_col, join=join), params).df()
    cols = ["session_date", "instrument_id", *POINTS]
    if long.empty:
        return pd.DataFrame(columns=cols)
    long["session_date"] = pd.to_datetime(long["session_date"]).dt.date
    F.guard(f"slot:{path.name}", long["session_date"], end)
    wide = long.pivot_table(
        index=["session_date", "instrument_id"], columns="point", values="px", aggfunc="first"
    )
    wide = wide.reindex(columns=list(POINTS)).reset_index()
    wide.columns.name = None
    return wide.assign(instrument_id=wide["instrument_id"].astype(np.int64))[cols]


def london_minutes(days: Sequence[date]) -> IntArray:
    """London 16:00 in New York minutes of day on each date (R3)."""
    out = np.empty(len(days), dtype=np.int64)
    for i, d in enumerate(days):
        t = datetime(d.year, d.month, d.day, 16, 0, tzinfo=LONDON).astimezone(NY)
        if t.date() != d:
            msg = f"London 16:00 falls on another New York date on {d}"
            raise ValueError(msg)
        out[i] = t.hour * 60 + t.minute
    if not set(np.unique(out).tolist()) <= {L_USUAL, L_LATE}:
        msg = "unexpected London offset"
        raise ValueError(msg)
    return out


def pick_l(df: pd.DataFrame, lmin: npt.NDArray[Any], kind: str) -> FloatArray:
    """The L-1 (``kind='m'``) or L+1 (``'p'``) price of each row given its London minute."""
    late = np.asarray(lmin) == L_LATE
    a = df[f"pL{kind}_660"].to_numpy(dtype=float)
    b = df[f"pL{kind}_720"].to_numpy(dtype=float)
    return np.where(late, b, a)


# ------------------------------------------------------------------ slot bases


EXTRAS: Final = ("S2n", "S3n", "GAPL", "GAP1429")


@dataclass(frozen=True, slots=True, kw_only=True)
class SlotBase:
    """Slot P&L of one base instrument on the master sessions.

    ``ret[k, i]``: long P&L of slot k (0 = S1 .. 4 = S5) on session i, bp per USD 3k DV01 unit
    (NaN = undefined). ``extra[name][i]``: report-only pieces (naive 11:00 S2 / S3, the two gaps).
    ``side``, ``has_mark``, ``into``, ``after``: the frozen base's arrays.
    """

    name: str
    ret: FloatArray
    extra: dict[str, FloatArray]
    side: FloatArray
    has_mark: BoolArray
    into: IntArray
    after: IntArray


def _scatter(n: int, pos: IntArray, values: FloatArray) -> FloatArray:
    out = np.full(n, np.nan)
    out[pos] = values
    return out


def treasury_slot_base(
    root: str, fb: Any, tm: pd.DataFrame, px: pd.DataFrame, *, cal: Any, lmin: IntArray
) -> SlotBase:
    """Slot P&L of one Treasury root (R2-R4); ``px`` holds point prices per (session, contract)."""
    n = cal.n
    rows = tm.loc[tm["root"].eq(root)].sort_values("session_date").reset_index(drop=True)
    rows = rows.assign(
        prev_dv01=rows["dv01_bp"].shift(1),
        prev_day=rows["session_date"].shift(1),
        instrument_id=rows["instrument_id"].astype(np.int64),
        after_id=np.where(
            rows["roll_out"].to_numpy(dtype=bool),
            rows["next_instrument_id"].fillna(-1).to_numpy(dtype=float),
            rows["instrument_id"].to_numpy(dtype=float),
        ).astype(np.int64),
    )
    idx = rows["session_date"].map(cal.pos)
    rows = rows.loc[idx.notna()].assign(i=idx.dropna().astype(np.int64)).reset_index(drop=True)
    pos = rows["i"].to_numpy(dtype=np.int64)
    front = rows.merge(px, on=["session_date", "instrument_id"], how="left")
    after = rows[["session_date", "after_id"]].merge(
        px[["session_date", "instrument_id", "p1615"]].rename(
            columns={"instrument_id": "after_id"}
        ),
        on=["session_date", "after_id"],
        how="left",
    )
    lm = lmin[pos]
    sc = 100.0 / front["prev_dv01"].to_numpy(dtype=float)
    p0820 = front["p0820"].to_numpy(dtype=float)
    plm, plp = pick_l(front, lm, "m"), pick_l(front, lm, "p")
    p1429 = front["p1429"].to_numpy(dtype=float)
    p1430 = front["p1430"].to_numpy(dtype=float)
    mark = front["mark_px"].to_numpy(dtype=float)
    prev_px = front["prev_px"].to_numpy(dtype=float)
    prev_ok = np.array(
        [
            p >= 1 and pd.notna(d) and d == cal.days[p - 1]
            for p, d in zip(pos, rows["prev_day"], strict=True)
        ],
        dtype=bool,
    )
    s1 = np.where(prev_ok, (p0820 - prev_px) * sc, np.nan)
    s2 = (plm - p0820) * sc
    s3 = (p1429 - plp) * sc
    s4 = (mark - p1430) * sc
    rolled = rows["roll_out"].to_numpy(dtype=bool)
    entry5 = np.where(rolled, rows["next_px"].to_numpy(dtype=float), mark)
    s5 = (
        (after["p1615"].to_numpy(dtype=float) - entry5)
        * 100.0
        / rows["dv01_bp"].to_numpy(dtype=float)
    )
    ret = np.vstack([_scatter(n, pos, s) for s in (s1, s2, s3, s4, s5)])
    extra = {
        "S2n": _scatter(n, pos, (front["pLm_660"].to_numpy(dtype=float) - p0820) * sc),
        "S3n": _scatter(n, pos, (p1429 - front["pLp_660"].to_numpy(dtype=float)) * sc),
        "GAPL": _scatter(n, pos, (plp - plm) * sc),
        "GAP1429": _scatter(n, pos, (p1430 - p1429) * sc),
    }
    return SlotBase(
        name=root,
        ret=ret,
        extra=extra,
        side=fb.side,
        has_mark=fb.has_mark,
        into=fb.into,
        after=fb.after,
    )


def pack_slot_base(fb: Any, cal: Any, lmin: IntArray, end: date) -> SlotBase:
    """Red-pack slot P&L (S2-S5; R4): mean of the four legs, all four needed."""
    n = cal.n
    pk = F.marks.stir_pack_marks(F.PACK_POSITIONS, sample="recent")
    F.guard("stir_pack", pk["trade_date"], end)
    ge = F.read_stir_strip("GE", date(2010, 1, 1), F.STIR_SWITCH + timedelta(days=1))
    sr = F.read_stir_strip("SR3", date(2022, 1, 1), end + timedelta(days=1))
    strip = pd.concat([ge, sr], ignore_index=True)
    strip = strip.loc[strip["family"].eq("quarterly")].copy()
    strip["trade_date"] = pd.to_datetime(strip["trade_date"]).dt.date
    strip = strip.loc[strip["trade_date"] <= end]
    F.guard("stir_strip", strip["trade_date"], end)
    look = strip.set_index(["trade_date", "contract_key"])[["instrument_id", "settle_px"]]
    look = look[~look.index.duplicated()]
    pk = pk.assign(trade_date=pd.to_datetime(pk["trade_date"]).dt.date).reset_index(drop=True)
    legs_after = [str(x).split(",") for x in pk["legs"]]
    width = F.PACK_POSITIONS[1] - F.PACK_POSITIONS[0] + 1
    rows: list[tuple[date, int, str, str]] = []
    for j, d in enumerate(pk["trade_date"]):
        i = cal.pos.get(d)
        if i is None or j == 0:
            continue
        rows.extend((d, i, "into", k) for k in legs_after[j - 1])
        rows.extend((d, i, "after", k) for k in legs_after[j])
    need = pd.DataFrame(rows, columns=["session_date", "i", "which", "contract_key"])
    cur = look.reindex(pd.MultiIndex.from_arrays([need["session_date"], need["contract_key"]]))
    need = need.assign(
        instrument_id=cur["instrument_id"].to_numpy(), settle=cur["settle_px"].to_numpy(float)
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
    px = pd.concat(
        [point_prices(norm / f"root={rt}", "ts_event", end, pairs) for rt in ("GE", "SR3")],
        ignore_index=True,
    )
    m = need.merge(px, on=["session_date", "instrument_id"], how="left")
    lm = lmin[m["i"].to_numpy(dtype=np.int64)]
    plm, plp = pick_l(m, lm, "m"), pick_l(m, lm, "p")
    p0820 = m["p0820"].to_numpy(dtype=float)
    p1429 = m["p1429"].to_numpy(dtype=float)
    p1430 = m["p1430"].to_numpy(dtype=float)
    settle = m["settle"].to_numpy(dtype=float)
    into = m["which"].eq("into").to_numpy()
    pieces = {
        "S2": np.where(into, (plm - p0820) / 0.01, np.nan),
        "S3": np.where(into, (p1429 - plp) / 0.01, np.nan),
        "S4": np.where(into, (settle - p1430) / 0.01, np.nan),
        "S5": np.where(~into, (m["p1615"].to_numpy(dtype=float) - settle) / 0.01, np.nan),
        "S2n": np.where(into, (m["pLm_660"].to_numpy(dtype=float) - p0820) / 0.01, np.nan),
        "S3n": np.where(into, (p1429 - m["pLp_660"].to_numpy(dtype=float)) / 0.01, np.nan),
        "GAPL": np.where(into, (plp - plm) / 0.01, np.nan),
        "GAP1429": np.where(into, (p1430 - p1429) / 0.01, np.nan),
    }
    frame = pd.DataFrame({"i": m["i"].to_numpy(dtype=np.int64), **pieces})
    g = frame.groupby("i")
    full = g.mean().where(g.count() == width)
    ii = full.index.to_numpy(dtype=np.int64)

    def col(name: str) -> FloatArray:
        return _scatter(n, ii, full[name].to_numpy(dtype=float))

    ret = np.vstack([np.full(n, np.nan), *(col(s) for s in SLOTS[1:])])
    return SlotBase(
        name="PACK",
        ret=ret,
        extra={k: col(k) for k in EXTRAS},
        side=fb.side,
        has_mark=fb.has_mark,
        into=fb.into,
        after=fb.after,
    )


def session_close(cal: Any, end: date) -> IntArray:
    """Close of each master session: last ZN front bar start on date D + 1 (New York minutes)."""
    version = F.marks.store.latest_version("rates_1m", DATA_DIR)
    path = DATA_DIR / "panels" / "rates_1m" / str(version) / "root=ZN"
    sql = """
    SELECT session_date, max(60 * hour(timezone('America/New_York', ts))
        + minute(timezone('America/New_York', ts))) AS last_m
    FROM read_parquet($path, hive_partitioning = true)
    WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
        AND CAST(timezone('America/New_York', ts) AS DATE) = session_date
    GROUP BY session_date
    """
    with F._connect() as con:
        df = con.execute(sql, {"path": str(path / "**" / "*.parquet"), "y1": end.year, "end": end})
        df = df.df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    F.guard("close:ZN", df["session_date"], end)
    out = np.zeros(cal.n, dtype=np.int64)
    i = df["session_date"].map(cal.pos)
    ok = i.notna().to_numpy()
    out[i.to_numpy()[ok].astype(np.int64)] = df["last_m"].to_numpy(dtype=np.int64)[ok] + 1
    return out


# ------------------------------------------------------------------ slot cells


def slot_times(k: int, d: IntArray, lmin: IntArray) -> tuple[IntArray, IntArray, IntArray]:
    """Entry session, entry and exit time codes of slot k for event sessions ``d`` (R2, R6)."""
    lm = lmin[np.clip(d, 0, len(lmin) - 1)]
    match k:
        case 0:
            a, entry, exit_ = d - 1, (d - 1) * DAY + MARK, d * DAY + M0820
        case 1:
            a, entry, exit_ = d.copy(), d * DAY + M0820, d * DAY + lm - 1
        case 2:
            a, entry, exit_ = d.copy(), d * DAY + lm + 1, d * DAY + M1429
        case 3:
            a, entry, exit_ = d.copy(), d * DAY + M1430, d * DAY + MARK
        case 4:
            a, entry, exit_ = d.copy(), d * DAY + MARK, d * DAY + M1615
        case _:
            msg = f"unknown slot {k}"
            raise ValueError(msg)
    return a, entry, exit_


SLOT_EXIT_MIN: Final = (M0820, L_LATE - 1, M1429, MARK, M1615)  # latest exit minute per slot


def slot_spans(clock: Any, k: int, n: int, lmin: IntArray, close: IntArray) -> Any:
    """A frozen ``Spans`` of slot k (kind 10 + k; ``slot`` holds the event's London minute)."""
    d = clock.d
    a, entry, exit_ = slot_times(k, d, lmin)
    dc = np.clip(d, 0, n - 1)
    ok = (a >= 0) & (d < n) & (close[dc] >= exit_ - d * DAY)
    return F.Spans(
        kind=KIND_SLOT0 + k,
        a=a,
        b=d.copy(),
        d=d,
        slot=lmin[dc],
        ok=ok,
        entry_t=entry,
        exit_t=exit_,
    )


def slot_leg_stats(sb: SlotBase, k: int, sp: Any) -> tuple[FloatArray, FloatArray, BoolArray]:
    """Gross, standalone cost (entry + exit order) and validity of one unit long per event."""
    n = len(sb.side)
    a, d = np.clip(sp.a, 0, n - 1), np.clip(sp.d, 0, n - 1)
    gross = sb.ret[k, d]
    cost = sb.side[a] + sb.side[d]
    valid = sp.ok & sb.has_mark[a] & sb.has_mark[d]
    return gross, cost, valid & np.isfinite(gross) & np.isfinite(cost)


def build_slot_cells(
    clocks: Mapping[str, Any],
    sbases: Mapping[str, SlotBase],
    n: int,
    lmin: IntArray,
    close: IntArray,
) -> list[Any]:
    """The 118 slot cells of ``month_end`` and ``quarter_end`` (frozen ``Cell`` objects)."""
    cells: list[Any] = []
    for name in SLOT_CLOCKS:
        clock = clocks[name]
        for k, w in enumerate(SLOTS):
            sp = slot_spans(clock, k, n, lmin, close)
            per = {b: slot_leg_stats(sbases[b], k, sp) for b in F.BASES}
            for inst, legs in F.INSTRUMENTS.items():
                if k == 0 and inst == "PACK":
                    continue
                gross = np.zeros(len(clock.d))
                cost = np.zeros(len(clock.d))
                valid = sp.ok.copy()
                for b, f in legs:
                    g, c, v = per[b]
                    gross = gross + f * np.nan_to_num(g)
                    cost = cost + abs(f) * np.nan_to_num(c)
                    valid = valid & v
                cells.append(
                    F.Cell(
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


# ------------------------------------------------------------------ the book ledger


def ledger(
    bases: Sequence[Any], sbases: Sequence[SlotBase], legs: Any, n: int, slots: Any
) -> tuple[FloatArray, FloatArray]:
    """Daily gross and netted cost (bp per USD 3k DV01 unit): the frozen ledger plus slot legs.

    The frozen kinds are booked exactly as ``clockwf1_frozen.ledger``; slot legs (kind 10 + k)
    add their gross on the event session and one order at entry and one at exit (R4, R7). Orders
    of the same base, contract and minute are netted before cost.
    """
    gross = np.zeros(n)
    cost = np.zeros(n)
    tb: list[IntArray] = []
    tc: list[IntArray] = []
    tt: list[IntArray] = []
    tq: list[FloatArray] = []
    smin = slots.array

    def add(bi: int, contracts: IntArray, time_code: IntArray, qty: FloatArray) -> None:
        width = contracts.shape[1]
        for j in range(width):
            tb.append(np.full(len(time_code), bi, dtype=np.int64))
            tc.append(contracts[:, j])
            tt.append(time_code)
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
                    add(bi, base.into[j], j * DAY + MARK, -s[inner])
                    add(bi, base.after[j], j * DAY + MARK, s[inner])
            add(bi, base.after[a], a * DAY + MARK, s)
            add(bi, base.into[b], b * DAY + MARK, -s)
        pre = m & (legs.kind == F.KIND_PRE)
        if pre.any():
            a, d, sl, s = legs.a[pre], legs.d[pre], legs.slot[pre], legs.size[pre]
            np.add.at(gross, d, s * base.pre[sl, d])
            add(bi, base.after[a], a * DAY + MARK, s)
            add(bi, base.into[d], d * DAY + smin[sl] - 1, -s)
        post = m & (legs.kind == F.KIND_POST)
        if post.any():
            d, sl, s = legs.d[post], legs.slot[post], legs.size[post]
            np.add.at(gross, d, s * base.post[sl, d])
            add(bi, base.into[d], d * DAY + smin[sl] + 1, s)
            add(bi, base.into[d], d * DAY + MARK, -s)
        sb = sbases[bi]
        for k in range(len(SLOTS)):
            sk = m & (legs.kind == KIND_SLOT0 + k)
            if not sk.any():
                continue
            d, s = legs.d[sk], legs.size[sk]
            a, entry, exit_ = slot_times(k, d, legs_lmin(legs, sk))
            np.add.at(gross, d, s * sb.ret[k, d])
            c_in = base.after[a] if k in {0, 4} else base.into[d]
            c_out = base.after[d] if k == 4 else base.into[d]
            add(bi, c_in, entry, s)
            add(bi, c_out, exit_, -s)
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
        for bi, base in enumerate(bases):
            sel = bidx == bi
            side[sel] = base.side[sess[sel]]
        np.add.at(cost, sess, np.where(q > 1e-12, q * side, 0.0))
    return gross, cost


def legs_lmin(legs: Any, mask: BoolArray) -> IntArray:
    """London minutes of the selected slot legs, as a lookup array indexed by event session.

    ``slot_times`` reads ``lmin[d]``; slot legs carry the event's London minute in ``slot``, so a
    sparse array indexed by session is rebuilt here.
    """
    d = legs.d[mask]
    out = np.full(int(d.max()) + 1, L_USUAL, dtype=np.int64)
    out[d] = legs.slot[mask]
    return out


# ------------------------------------------------------------------ the machine


@dataclass(frozen=True, slots=True, kw_only=True)
class Run:
    """Held cells per test year, the daily book and the slot-held sub-book."""

    held: dict[int, list[Any]]
    net: FloatArray
    gross: FloatArray
    slot_net: FloatArray


def is_slot(h: Any) -> bool:
    """True for a held slot cell."""
    return h.cell.window in SLOTS


def book(
    held: Sequence[Any], bases: Sequence[Any], sbases: Sequence[SlotBase], n: int, slots: Any
) -> tuple[FloatArray, FloatArray]:
    """Daily net and gross of the held cells (one netted ledger)."""
    g, c = ledger(bases, sbases, F.book_legs(held), n, slots)
    return g - c, g


def run_machine(
    cells: Sequence[Any],
    bases: Sequence[Any],
    sbases: Sequence[SlotBase],
    cal: Any,
    *,
    slots: Any,
    years: Sequence[int],
    lag: Any,
    footprints: Sequence[tuple[int, int]],
) -> Run:
    """Frozen walk-forward selection and sizing per test year, then the netted books."""
    held = {y: F.select_year(cells, cal, y, lag, footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    net, gross = book(every, bases, sbases, cal.n, slots)
    slot_net, _ = book([h for h in every if is_slot(h)], bases, sbases, cal.n, slots)
    return Run(held=held, net=net, gross=gross, slot_net=slot_net)


def period_sum(x: FloatArray, cal: Any, years: Sequence[int]) -> float:
    """Summed daily values over the sessions of ``years``."""
    return float(x[np.isin(cal.year, list(years))].sum())


def pct(values: FloatArray, x: float) -> float:
    """Share of ``values`` below ``x`` (ties half), in percent."""
    return float(100.0 * ((values < x - 1e-12).mean() + 0.5 * (np.abs(values - x) <= 1e-12).mean()))


# ------------------------------------------------------------------ inputs


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    """Frozen inputs plus the slot bases, London minutes and session closes."""

    inp: Any
    sbases: dict[str, SlotBase]
    lmin: IntArray
    close: IntArray


def load_all(cfg: Any) -> Loaded:
    """Frozen inputs, then the slot prices of the six roots and the pack (all cut at the seal)."""
    inp = F.load_inputs(cfg)
    cal = inp.cal
    end = cfg.data_end
    tm = F.load_treasury_marks(cfg)
    lmin = london_minutes(cal.days)
    close = session_close(cal, end)
    version = F.marks.store.latest_version("rates_1m", DATA_DIR)
    sbases: dict[str, SlotBase] = {}
    for root in F.TREASURY:
        panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
        front = point_prices(panel, "ts", end)
        rows = tm.loc[tm["root"].eq(root) & tm["roll_out"].astype(bool)]
        need = pd.DataFrame(
            {
                "session_date": pd.to_datetime(rows["session_date"]),
                "instrument_id": rows["next_instrument_id"].astype(np.uint32),
            }
        )
        norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
        rolled = point_prices(norm, "ts_event", end, need)
        px = pd.concat([front, rolled], ignore_index=True)
        px = px.drop_duplicates(subset=["session_date", "instrument_id"], keep="first")
        sbases[root] = treasury_slot_base(root, inp.bases[root], tm, px, cal=cal, lmin=lmin)
    sbases["PACK"] = pack_slot_base(inp.bases["PACK"], cal, lmin, end)
    latest = max(F.LOADED.values())
    if latest > end.isoformat():
        msg = f"seal breached: {latest}"
        raise F.SealError(msg)
    return Loaded(inp=inp, sbases=sbases, lmin=lmin, close=close)


# ------------------------------------------------------------------ reports


def held_rows(run: Run, years: Sequence[int]) -> dict[str, list[dict[str, Any]]]:
    """Cells held per test year (sign, training t and n, relative weight, test events)."""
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
            for h in run.held[y]
        ]
        for y in years
    }


def t_paths(
    slot_cells: Sequence[Any], cal: Any, years: Sequence[int], lag: Any
) -> dict[str, dict[str, Any]]:
    """Every slot cell's frozen training screen per test year (R12)."""
    out: dict[str, dict[str, Any]] = {}
    for c in slot_cells:
        exit_year = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
        row: dict[str, Any] = {}
        for y in years:
            train = c.valid & (exit_year < y)
            k = int(train.sum())
            if k < 2:
                row[str(y)] = {"n": k}
                continue
            sign, t, sd, agree = F.train_screen(c.gross[train], c.cost[train], lag)
            ok = k >= F.MIN_TRAIN and math.isfinite(t) and t >= F.T_MIN and agree and sd > 0
            row[str(y)] = {
                "n": k,
                "t": round(float(t), 3) if math.isfinite(t) else None,
                "sign": sign,
                "halves": bool(agree),
                "eligible": bool(ok),
            }
        out[c.key] = row
    return out


def best_paths(paths: Mapping[str, Mapping[str, Any]], years: Sequence[int]) -> dict[str, Any]:
    """Per (clock, slot): the highest training t over instruments in each test year."""
    out: dict[str, Any] = {}
    for clock in SLOT_CLOCKS:
        for w in SLOTS:
            pre = f"{clock}/{w}/"
            row: dict[str, Any] = {}
            for y in years:
                cand = [
                    (v[str(y)]["t"], key[len(pre) :], v[str(y)]["n"])
                    for key, v in paths.items()
                    if key.startswith(pre) and v[str(y)].get("t") is not None
                ]
                if cand:
                    t, inst, k = max(cand)
                    row[str(y)] = {"best_t": t, "instrument": inst, "n": k}
            out[f"{clock}/{w}"] = row
    return out


def month_end_shares(
    frozen_held: Mapping[int, Sequence[Any]],
    cell_map: Mapping[str, Any],
    sbases: Mapping[str, SlotBase],
    cal: Any,
) -> dict[str, Any]:
    """Share of the held month-end cell's W1 + W2 gross that sits in each slot (R12)."""
    pieces = ("W1", "S1", "S2", "GAPL", "S3", "GAP1429", "S4", "S5")
    per_year: dict[str, Any] = {}
    sums: dict[str, dict[str, float]] = {p: dict.fromkeys(pieces, 0.0) for p in PERIODS}
    for y, hs in frozen_held.items():
        me = [h for h in hs if h.cell.clock == "month_end"]
        if not me:
            continue
        h = me[0]
        inst = h.cell.instrument
        d = h.cell.sp.d
        legs = F.INSTRUMENTS[inst]
        dc = np.clip(d, 0, cal.n - 1)

        def comb(arr_of: Any, legs: Any = legs, dc: IntArray = dc) -> FloatArray:
            return sum(f * arr_of(sbases[b])[dc] for b, f in legs)

        val: dict[str, FloatArray] = {
            "W1": cell_map[f"month_end/W1/{inst}"].gross,
            "W2": cell_map[f"month_end/W2/{inst}"].gross,
        }
        for k, s in enumerate(SLOTS):
            val[s] = comb(lambda sb, k=k: sb.ret[k])
        for e in ("GAPL", "GAP1429"):
            val[e] = comb(lambda sb, e=e: sb.extra[e])
        ev = (
            np.asarray(h.test)
            & cell_map[f"month_end/W1/{inst}"].valid
            & cell_map[f"month_end/W2/{inst}"].valid
        )
        for s in ("S1", "S2", "S3", "S4", "GAPL", "GAP1429"):
            ev &= np.isfinite(val[s])
        five = np.isfinite(val["S5"])
        tot = float(h.sign * (val["W1"][ev] + val["W2"][ev]).sum())
        sig = {
            p: float(h.sign * val[p][ev & five if p == "S5" else ev].sum())
            for p in pieces
            if p != "W1"
        }
        sig["W1"] = float(h.sign * val["W1"][ev].sum())
        per_year[str(y)] = {
            "cell": h.cell.key,
            "sign": h.sign,
            "events": int(ev.sum()),
            "share_of_w1_w2": {p: round(sig[p] / tot, 3) if tot else None for p in pieces},
        }
        for p, ys in PERIODS.items():
            if y in ys:
                for q in pieces:
                    sums[p][q] += sig[q]
                sums[p]["_tot"] = sums[p].get("_tot", 0.0) + tot
    agg = {
        p: {q: round(v[q] / v["_tot"], 3) for q in pieces} if v.get("_tot") else None
        for p, v in sums.items()
    }
    return {"by_year": per_year, "by_period": agg, "pieces": list(pieces)}


def london_check(
    clock: Any, sbases: Mapping[str, SlotBase], lmin: IntArray, cal: Any
) -> dict[str, Any]:
    """S2 / S3 gross on month-ends with the fix at 12:00 vs 11:00 New York (R12; descriptive)."""
    d = clock.d
    late = lmin[d] == L_LATE
    out: dict[str, Any] = {
        "events_fix_1100": int((~late).sum()),
        "events_fix_1200": int(late.sum()),
        "fix_1200_by_period": {
            "2010-2018": int((late & (cal.year[d] <= 2018)).sum()),
            "2019-2022": int((late & (cal.year[d] >= 2019) & (cal.year[d] <= 2022)).sum()),
            "2023-2024": int((late & (cal.year[d] >= 2023)).sum()),
        },
        "instruments": {},
    }
    for inst in ("ZT", "ZF", "ZN", "ZB", "UB", "ZF/ZN"):
        legs = F.INSTRUMENTS[inst]

        def series(get: Any, legs: Any = legs) -> FloatArray:
            return sum(f * get(sbases[b])[d] for b, f in legs)

        s2 = series(lambda sb: sb.ret[1])
        s3 = series(lambda sb: sb.ret[2])
        s2n = series(lambda sb: sb.extra["S2n"])
        s3n = series(lambda sb: sb.extra["S3n"])
        gap = series(lambda sb: sb.extra["GAPL"])

        def stat(x: FloatArray, m: BoolArray) -> dict[str, Any]:
            v = x[m & np.isfinite(x)]
            if len(v) < 2:
                return {"n": len(v)}
            t = float(v.mean() / (v.std(ddof=1) / math.sqrt(len(v)))) if v.std() > 0 else 0.0
            return {"n": len(v), "mean_bp": round(float(v.mean()), 3), "t": round(t, 2)}

        out["instruments"][inst] = {
            "fix_1100": {"S2": stat(s2, ~late), "S3": stat(s3, ~late), "gapL": stat(gap, ~late)},
            "fix_1200": {
                "S2": stat(s2, late),
                "S3": stat(s3, late),
                "gapL": stat(gap, late),
                "S2_naive_1100": stat(s2n, late),
                "S3_naive_1100": stat(s3n, late),
            },
        }
    return out


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


# ------------------------------------------------------------------ the run


def run(n_placebo: int = N_PLACEBO) -> dict[str, Any]:
    """Build, check the frozen reproduction, run the slot machine, placebos and report items."""
    t0 = time.time()
    cfg = F.make_config(TEST_YEARS, post_pass=False)
    ld = load_all(cfg)
    inp, sbases, lmin, close = ld.inp, ld.sbases, ld.lmin, ld.close
    cal, years = inp.cal, cfg.test_years
    base_list = [inp.bases[b] for b in F.BASES]
    sbase_list = [sbases[b] for b in F.BASES]
    common = {"slots": inp.slots, "years": years, "footprints": inp.footprints}
    frozen_cells = F.build_cells(inp.clocks, inp.bases, cal.n, inp.slots)
    slot_cells = build_slot_cells(inp.clocks, sbases, cal.n, lmin, close)
    cells = [*frozen_cells, *slot_cells]
    print(
        f"cells {len(frozen_cells)} + {len(slot_cells)} ({time.time() - t0:.0f}s)", file=sys.stderr
    )

    # Reproduction: no slot cells, this ledger vs the frozen run_machine.
    frozen = F.run_machine(
        inp.clocks, inp.bases, cal, lag=F.PRIMARY_LAG, books={"full": frozenset()}, **common
    )
    noslot = run_machine(frozen_cells, base_list, sbase_list, cal, lag=F.PRIMARY_LAG, **common)
    same = bool(np.array_equal(noslot.net, frozen.net["full"]))
    repro = {p: F.period_stats(noslot.net, cal, ys)["sharpe"] for p, ys in PERIODS.items()}
    if not same or any(round(repro[p], 4) != FROZEN_REFERENCE[p] for p in PERIODS):
        msg = f"frozen book not reproduced: identical={same}, {repro}"
        raise RuntimeError(msg)

    real = run_machine(cells, base_list, sbase_list, cal, lag=F.PRIMARY_LAG, **common)
    variant = run_machine(cells, base_list, sbase_list, cal, lag=F.VARIANT_LAG, **common)
    paths = t_paths(slot_cells, cal, years, F.PRIMARY_LAG)
    eligible = {y: sorted(k for k, v in paths.items() if v[str(y)].get("eligible")) for y in years}
    slot_held = {y: [h for h in real.held[y] if is_slot(h)] for y in years}
    slot_years = [y for y in years if slot_held[y]]
    real_sub = {p: period_sum(real.slot_net, cal, ys) for p, ys in PERIODS.items()}
    print(f"real run done ({time.time() - t0:.0f}s)", file=sys.stderr)

    # Placebo 1: the frozen fake calendars with the slots on the fake dates.
    pl_sub: list[float] = []
    pl_sharpe: dict[str, list[float]] = {p: [] for p in PERIODS}
    pl_slot_held = 0
    for k in range(n_placebo):
        fake, _ = F.placebo_clocks(inp.clocks, cal, np.random.default_rng(F.SEED + k))
        fc = [
            *F.build_cells(fake, inp.bases, cal.n, inp.slots),
            *build_slot_cells(fake, sbases, cal.n, lmin, close),
        ]
        m = run_machine(fc, base_list, sbase_list, cal, lag=F.PRIMARY_LAG, **common)
        pl_sub.append(period_sum(m.slot_net, cal, PERIODS[DECISION]))
        pl_slot_held += any(is_slot(h) for hs in m.held.values() for h in hs)
        for p, ys in PERIODS.items():
            pl_sharpe[p].append(F.sharpe(m.net[np.isin(cal.year, ys)]))
        if (k + 1) % 50 == 0:
            print(f"placebo {k + 1}/{n_placebo} ({time.time() - t0:.0f}s)", file=sys.stderr)
    pl_arr = np.array(pl_sub)

    # Placebo 2: five sessions earlier.
    used = np.zeros(cal.n, dtype=bool)
    for c in inp.clocks.values():
        used[c.d] = True
    shifted: dict[str, Any] = {}
    for name in SLOT_CLOCKS:
        d = inp.clocks[name].d - SHIFT
        d = d[(d >= 0) & ~used[np.clip(d, 0, cal.n - 1)]]
        shifted[name] = F.Clock(name=name, d=d, slot=np.full(len(d), -1, dtype=np.int64))
    shift_cells = {c.key: c for c in build_slot_cells(shifted, sbases, cal.n, lmin, close)}
    fixed: list[Any] = []
    for y in years:
        for h in slot_held[y]:
            c = shift_cells[h.cell.key]
            entry_year = cal.year[np.clip(c.sp.a, 0, cal.n - 1)]
            test = c.valid & (entry_year == y)
            if c.instrument != "PACK" and inp.footprints:
                test &= ~F.ops_excluded(c.sp, inp.footprints)
            fixed.append(replace(h, cell=c, test=test))
    shift_net, _ = book(fixed, base_list, sbase_list, cal.n, inp.slots)
    shift_fixed = {p: period_sum(shift_net, cal, ys) for p, ys in PERIODS.items()}
    clocks2 = {**inp.clocks, **shifted}
    rerun = run_machine(
        [
            *F.build_cells(clocks2, inp.bases, cal.n, inp.slots),
            *build_slot_cells(clocks2, sbases, cal.n, lmin, close),
        ],
        base_list,
        sbase_list,
        cal,
        lag=F.PRIMARY_LAG,
        **common,
    )
    shift_rerun = {p: period_sum(rerun.slot_net, cal, ys) for p, ys in PERIODS.items()}
    shift_rerun_held = {str(y): [h.cell.key for h in rerun.held[y] if is_slot(h)] for y in years}

    # Statistics and gates.
    stats = {p: F.period_stats(real.net, cal, ys) for p, ys in {**PERIODS, **SUB_PERIODS}.items()}
    stats_v = {p: F.period_stats(variant.net, cal, ys) for p, ys in PERIODS.items()}
    sub_stats = {p: F.period_stats(real.slot_net, cal, ys) for p, ys in PERIODS.items()}
    gross_stats = {
        p: round(F.sharpe(real.gross[np.isin(cal.year, ys)]), 4) for p, ys in PERIODS.items()
    }
    dec, early = stats[DECISION], stats["2013-2018"]
    pct_fake = pct(pl_arr, real_sub[DECISION])
    p90_fake = float(np.percentile(pl_arr, 90)) if n_placebo else math.nan
    gates = {
        "sharpe_2019_2024_ge_1.14": dec["sharpe"] >= PASS_SHARPE_DECISION,
        "sharpe_2013_2018_ge_0.58": early["sharpe"] >= PASS_SHARPE_EARLY,
        "nw_t_2019_2024_ge_2.5": dec["nw_t_lag10"] >= PASS_T,
        "slot_years_ge_4": len(slot_years) >= PASS_SLOT_YEARS,
        "slot_subbook_net_2019_2024_gt_0": real_sub[DECISION] > 0,
        "above_fake_calendar_p90": bool(n_placebo) and real_sub[DECISION] > p90_fake,
        "above_shift_placebo": real_sub[DECISION] > shift_fixed[DECISION],
    }
    any_eligible = any(eligible[y] for y in years)
    if not any_eligible:
        label = "no change"
    elif all(gates.values()):
        label = "pass (this build; both-builds gate pending)"
    elif not slot_years:
        label = "fail (slot cells eligible but never held: the book is CLOCKWF-1 unchanged)"
    else:
        label = "fail"
    slot_gross_ratio = {}
    for y in years:
        for h in slot_held[y]:
            m = h.test
            if m.any():
                slot_gross_ratio[f"{y}:{h.cell.key}"] = round(
                    float(h.sign * h.cell.gross[m].mean() / h.cell.cost[m].mean()), 2
                )
    month_end_clock = inp.clocks["month_end"]
    me_close = close[month_end_clock.d]
    results: dict[str, Any] = {
        "card": CARD,
        "candidate_id": CANDIDATE,
        "run_id": RUN_ID,
        "machine": "clockwf1_frozen.py",
        "frozen_sha256": FROZEN_SHA256,
        "code_sha256": code_hash(),
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(years),
            "data_end": cfg.data_end.isoformat(),
            "primary_training_lag": F.PRIMARY_LAG,
            "book_nw_lag": F.BOOK_NW_LAG,
            "n_placebo": n_placebo,
        },
        "seal": {"latest_date_loaded": dict(F.LOADED), "last_readable": cfg.data_end.isoformat()},
        "data": {
            "sessions": cal.n,
            "cells_frozen": len(frozen_cells),
            "cells_slot": len(slot_cells),
            "cells_total": len(cells),
            "month_end_events": len(month_end_clock.d),
            "quarter_end_events": len(inp.clocks["quarter_end"].d),
            "month_ends_fix_1200": int((lmin[month_end_clock.d] == L_LATE).sum()),
            "month_ends_close_before_1700": int((me_close < 17 * 60).sum()),
            "month_ends_close_1615": int((me_close == M1615).sum()),
            "earliest_master_close_min": int(close[close > 0].min()),
            "slot_valid_share_month_end": {
                c.key: round(float(c.valid.mean()), 3)
                for c in slot_cells
                if c.clock == "month_end" and c.instrument in {"ZN", "PACK", "TN"}
            },
            "shift_events": {k: len(v.d) for k, v in shifted.items()},
        },
        "reproduction": {
            "no_slot_ledger_identical_to_frozen": same,
            "no_slot_sharpe": repro,
            "frozen_reference": FROZEN_REFERENCE,
        },
        "book": {
            "periods": stats,
            "gross_sharpe": gross_stats,
            "years": {
                str(y): {
                    "net_bp": round(period_sum(real.net, cal, [y]), 2),
                    "net_bp_frozen": round(period_sum(noslot.net, cal, [y]), 2),
                    "sharpe": round(F.sharpe(real.net[cal.year == y]), 3),
                    "slot_subbook_net_bp": round(period_sum(real.slot_net, cal, [y]), 2),
                }
                for y in years
            },
            "variant_lag_10": stats_v,
        },
        "held": held_rows(real, years),
        "slot_cells_held": {str(y): [h.cell.key for h in slot_held[y]] for y in years},
        "slot_years_held": slot_years,
        "slot_cells_eligible": {str(y): eligible[y] for y in years},
        "slot_held_gross_over_round_trip": slot_gross_ratio,
        "variant_lag_10_slot_cells_held": {
            str(y): [h.cell.key for h in variant.held[y] if is_slot(h)] for y in years
        },
        "slot_subbook": {
            "net_bp": {p: round(v, 3) for p, v in real_sub.items()},
            "periods": sub_stats,
        },
        "placebo_fake_calendars": {
            "n": n_placebo,
            "runs_holding_a_slot_cell": pl_slot_held,
            "subbook_net_2019_2024": {
                "real": round(real_sub[DECISION], 3),
                "percentile": round(pct_fake, 2),
                "p50": round(float(np.percentile(pl_arr, 50)), 3) if n_placebo else None,
                "p90": round(p90_fake, 3) if n_placebo else None,
                "p95": round(float(np.percentile(pl_arr, 95)), 3) if n_placebo else None,
                "share_zero": round(float((np.abs(pl_arr) < 1e-12).mean()), 3)
                if n_placebo
                else None,
            },
            "book_sharpe": {
                p: {
                    "real": stats[p]["sharpe"],
                    "percentile": round(pct(np.array(v), stats[p]["sharpe"]), 2),
                    "p95": round(float(np.percentile(v, 95)), 4),
                }
                for p, v in pl_sharpe.items()
                if v
            },
        },
        "placebo_shift": {
            "fixed_cells_net_bp": {p: round(v, 3) for p, v in shift_fixed.items()},
            "rerun_slot_subbook_net_bp": {p: round(v, 3) for p, v in shift_rerun.items()},
            "rerun_slot_cells_held": shift_rerun_held,
        },
        "gates": gates,
        "any_slot_cell_eligible": any_eligible,
        "verdict": label,
        "report_items": {
            "t_paths_best": best_paths(paths, years),
            "t_paths": paths,
            "month_end_gross_shares": month_end_shares(
                frozen.held, {c.key: c for c in cells}, sbases, cal
            ),
            "london_check_month_end": london_check(month_end_clock, sbases, lmin, cal),
        },
        "runtime_s": round(time.time() - t0, 1),
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    write_trials(results)
    return results


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only), format of ``b51o/trials.jsonl``."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 52 build X (Claude), SLOTWF-1; rulings in L0/claude/b52x/REPORT.md"
    per = res["book"]["periods"]

    def row(sample: str, metric: str, value: float, unit: str, n_obs: int) -> None:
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

    for p, sample in SAMPLE_OF.items():
        st = per[p]
        row(sample, "sharpe", st["sharpe"], "ratio", st["sessions"])
        row(sample, "nw_t_lag10", st["nw_t_lag10"], "t", st["sessions"])
        row(sample, "mean_bp_per_session", st["mean_daily_net_bp"], "bp", st["sessions"])
        row(sample, "years_positive", st["years_positive"], "count", st["sessions"])
    dec = per[DECISION]
    n_dec = dec["sessions"]
    row("validation", "decision_2019_2024_sharpe", dec["sharpe"], "ratio", n_dec)
    row("validation", "decision_2019_2024_nw_t_lag10", dec["nw_t_lag10"], "t", n_dec)
    row(
        "validation",
        "decision_2019_2024_slot_subbook_net_bp",
        res["slot_subbook"]["net_bp"][DECISION],
        "bp",
        n_dec,
    )
    pf = res["placebo_fake_calendars"]["subbook_net_2019_2024"]
    if pf.get("percentile") is not None:
        row("validation", "decision_2019_2024_fake_calendar_pct", pf["percentile"], "pct", n_dec)
    row(
        "validation",
        "decision_2019_2024_shift_placebo_net_bp",
        res["placebo_shift"]["fixed_cells_net_bp"][DECISION],
        "bp",
        n_dec,
    )
    row(
        "validation",
        "slot_years_held",
        len(res["slot_years_held"]),
        "count",
        len(res["config"]["test_years"]),
    )
    row("validation", "l0_pass", float(res["verdict"].startswith("pass")), "bool", n_dec)
    return rows


def write_trials(res: Mapping[str, Any]) -> None:
    """Write ``trials.jsonl``."""
    text = "".join(json.dumps(r) + "\n" for r in trial_rows(res))
    (HERE / "trials.jsonl").write_text(text)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo`` (default 200)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    args = ap.parse_args(argv)
    res = run(args.placebo)
    show = {
        "verdict": res["verdict"],
        "gates": res["gates"],
        "book": {p: res["book"]["periods"][p] for p in PERIODS},
        "slot_cells_held": res["slot_cells_held"],
        "slot_subbook": res["slot_subbook"]["net_bp"],
        "placebo_fake": res["placebo_fake_calendars"]["subbook_net_2019_2024"],
        "placebo_shift": res["placebo_shift"]["fixed_cells_net_bp"],
        "runtime_s": res["runtime_s"],
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
