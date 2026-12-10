# ruff: noqa: PLR0915
"""RXWF-1 and JSRX-1, build V (L0 batch 52): the frozen CLOCKWF-1 machine, reaction-signed.

Binding text: card RXWF-1 (with its JSRX-1 arm) of
``research/signals/L0/batch_2026-12-10_b52_reaction.md`` and cards 1 and 2 of
``research/ideas/round52_2026-12-10/SCOUT_REACTION.md`` (section 2). The machine is
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py``, imported unchanged after a sha256
check. Reused unchanged: calendars, clocks and release minutes, master sessions, the six Treasury
roots and the red pack (contracts, DV01, desk-v1 / tick-v1 order costs), ``slot_prices``,
``treasury_base`` and ``load_pack`` (called with release minutes shifted by five for the R3 entry),
``spans`` / ``leg_stats`` (W4 = R4), ``train_screen``, ``max_concurrency``, ``ops_excluded``,
``size_year``, ``ledger`` (netting before cost), ``period_stats``, ``placebo_clocks``. This build
adds the reaction signs, the signed cells, the added eligibility rule, the permutation placebos and
the secondaries. The rulings are ``RULINGS`` below (also in ``REPORT.md``). Run from the repo root::

    uv run --locked python research/signals/L0/claude/b52v/run_b52v.py

Test years 2013-2024; every input is cut at 2024-12-31 and passes the frozen ``guard``; no
post-pass read exists in this file. Writes ``results.json`` and ``trials.jsonl``: aggregates only
(no price level, no trade ledger, no cost level).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.decisions import validate_trial

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = OUT.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
BUILD: Final = "b52v"
RUN_ID: Final = "claude-r1-20261210"
COST_ID: Final = "desk-v1+tick-v1"
SEAL_END: Final = date(2024, 12, 31)
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
    "2019-2022": tuple(range(2019, 2023)),
    "2023-2024": (2023, 2024),
}
DECISION: Final = "2019-2024"
DEV: Final = "2013-2018"
SAMPLE_OF_PERIOD: Final = {
    "2013-2018": "development",
    "2019-2022": "validation",
    "2023-2024": "recent",
}
CW1_SHARPE_2019_2024: Final = 1.0405  # published frozen default run (test years 2013-2024)
R3_SHIFT: Final = 5  # R3 entry: the first bar starting T+5 .. T+34 (frozen W3 rule, shifted)
PRE_LO, PRE_HI = -60, -2  # P_pre: last close of bars starting T-60..T-2 (frozen W2 end)
P5_LO, P5_HI = 0, 4  # P_5: last close of bars starting T..T+4 (= the close of the T+4 bar)
PASS_CORR_CW1: Final = 0.3
PASS_CORR_RX: Final = 0.5
PASS_GROSS_RT: Final = 3.0
N_PERM: Final = 200
PERM_SEED: Final = 20261210
S2_LOOKBACK: Final = 24
UNTIMED: Final = frozenset({"month_end", "quarter_end", "coupon15"})
DATA_CLOCKS: Final = ("nfp", "cpi", "ppi", "eci_import", "ism_mfg", "ism_svc", "cb_conf")
WINDOWS: Final = ("R3", "R4")
FROZEN_WINDOW: Final = {"R3": "W3", "R4": "W4"}
CLASSES: Final = (1, -1)

RULINGS: Final = (
    "B52V-1 Seal. Test years 2013-2024 through the frozen make_config (no post-pass flag in "
    "this file). Every read ends 2024-12-31: the frozen load_inputs (public readers, sample "
    "'recent'), the frozen slot_prices / load_pack calls with shifted minutes, and this file's "
    "reaction and ES-volume queries (session_date <= 2024-12-31 and partitions year <= 2024 "
    "inside the SQL). Every frame passes the frozen guard(); the run fails if any input is "
    "dated later.",
    "B52V-2 Clocks. The 18 timed clocks of the frozen calendars, event sessions and release "
    "minutes T unchanged (auctions: T = the competitive close). JSRX-1 uses the 7 data clocks "
    "nfp, cpi, ppi, eci_import, ism_mfg, ism_svc, cb_conf.",
    "B52V-3 Reaction s5. ZN front contract = the contract of the harness ZN 15:00 mark row of "
    "the event session (frozen 'into', the contract every ZN cell trades). P_pre = last close "
    "of the rates_1m bars starting T-60..T-2 (frozen W2 end); P_5 = last close of the bars "
    "starting T..T+4, which is the close of the bar starting T+4 when that bar exists (the "
    "price at T+5:00) and never a pre-release bar. s5 = sign(P_5 - P_pre); s5 = 0 or either "
    "price missing = no trade (the event is invalid for the signed cell, in training and test)."
    " Minutes are New York wall-clock minutes of the session date; bars are stamped at their "
    "start.",
    "B52V-4 ES e5 (JSRX-1). ES front = the outright ES contract (no calendar spread) with the "
    "highest summed one-minute volume on the previous ES session (known before the event; the "
    "first session has none). e5 = sign of that contract's P_5 - P_pre with the B52V-3 bar "
    "rules on norm/v1 ohlcv-1m ES bars. Class c = s5 x e5 (+1 same price direction, -1 "
    "opposite); c = 0 or undefined = the event is in no class.",
    "B52V-4b One more data reading: the S2 move and the S1 sign also use the ZN marked "
    "contract: move_bp = (P_5 - P_pre) x 100 / DV01 at the previous 15:00 mark (frozen pre/post"
    " convention); S1 sign = sign(mark D - P_pre).",
    "B52V-5 R3. Entry = the first close of bars starting T+5..T+34 (the frozen W3 forward rule "
    "with T replaced by T+5: frozen slot_prices / treasury_base / load_pack called with every "
    "release minute shifted by +5), exit = the D 15:00 mark (Treasuries) or settlement (pack "
    "legs, all four needed), contract held into mark D, bp per USD 3k DV01 at the previous "
    "mark's DV01. Order time codes: entry T+6 (frozen W3 code with shifted minutes), exit the D"
    " mark. R4 = the frozen W4 (mark D to mark D+2, rolls and roll costs as frozen).",
    "B52V-6 Cells. RXWF-1: 18 clocks x {R3, R4} x 12 frozen instruments = 432. Cell gross per "
    "event = s5 x one-unit-long gross; direction d = sign of the training mean of that (frozen "
    "train_screen); net = d x s5 x gross - cost (standalone entry + exit + rolls, frozen). "
    "JSRX-1: 7 clocks x 2 classes x 2 windows x 12 = 336; an event outside the cell's class is "
    "invalid for the cell; position sign d x s5 within the class.",
    "B52V-7 Eligibility (frozen plus the added rule). n >= 30 training events (valid, signed, "
    "exit session before 1 January of the test year), automatic-lag NW t of the net >= 2.5, net"
    " mean > 0 in both halves, sd > 0; added: the conditional training t must be strictly above"
    " the training t of the same clock/window/instrument held unconditionally, computed by "
    "frozen train_screen on that cell's own valid training events (all valid events, any s5: "
    "the CLOCKWF-1-style cell; for R4 this is CLOCKWF-1's W4 cell). JSRX-1 must also beat card "
    "1's unclassed s5 cell of the same clock/window/instrument (its own training events, all s5"
    " != 0). A comparison t that is not finite counts as minus infinity. Highest-t eligible "
    "cell per clock is held (frozen tie rule: first in build order).",
    "B52V-8 Book (frozen). Equal risk, one scale per test year (frozen size_year; concurrency "
    "from the test events that trade, s5 != 0); OPS-1 footprint excludes Treasury events from "
    "2024-05-01 (frozen ops_excluded on the R3/R4 time codes); each event's legs carry d x s5 x"
    " weight and go through the frozen ledger, which nets orders of one contract at one time "
    "code before cost; daily net on every master session (flat = 0); Sharpe x sqrt(252); book "
    "NW t at lag 10; a year is positive when its summed net > 0. Training starts with the first"
    " session (2010-06-08).",
    "B52V-9 Placebo (primary). 200 runs (seed 20261210 + k): within each clock and calendar "
    "year of the event session, the defined s5 values (zeros included) are permuted across that"
    " clock-year's events; the same permuted s5 serves both windows and all 12 instruments; the"
    " whole machine reruns (training and test; the unconditional comparison t is unchanged). "
    "JSRX-1: the defined class values are permuted the same way, s5 kept. Percentile = share of"
    " placebo Sharpes below the real one (ties half, frozen _pct); pass = percentile > 95.",
    "B52V-10 Secondary placebo (RXWF-1, reported only): CLOCKWF-1's 200 fake calendars (frozen "
    "placebo_clocks, seed 20261209 + k, all 21 clocks so fake dates avoid every real date), the"
    " 18 timed fake clocks with s5 and R3 measured at the fake time; the unconditional "
    "comparison is recomputed on the fake cells.",
    "B52V-11 CLOCKWF-1 comparison. CLOCKWF-1's daily book = frozen run_machine on the frozen "
    "inputs, test years 2013-2024 (the published default run, asserted 1.0405 on 2019-2024), "
    "full book; correlation = Pearson on 2019-2024 daily nets; equal-risk sum = each book "
    "divided by its own 2019-2024 daily sd, summed; gate: sum Sharpe > CLOCKWF-1 alone. The "
    "same on 2013-2018 is reported. JSRX-1 vs RXWF-1: Pearson on 2019-2024 daily nets.",
    "B52V-12 Gross vs round trip. Over every held test event of the period, per unit: mean of d"
    " x s5 x gross divided by the mean standalone round-trip cost (entry + exit + rolls, "
    "unnetted) of the same events; the ratio only is written. Gate: 2019-2024 ratio >= 3. A "
    "weight-weighted ratio is reported beside it.",
    "B52V-13 Secondaries (reported, never deciding). S1: the R4 cells only (18 x 12 = 216), "
    "signed by sign(mark D - P_pre) of ZN instead of s5 (known at the R4 entry mark itself); "
    "added rule vs the unconditional cell. S2: the 432 RXWF-1 cells, an event traded only when "
    "|move_bp| >= the median |move_bp| of the clock's previous 24 events with a defined move "
    "(fewer than 24 = not traded), in training and test. No placebo for the secondaries.",
    "B52V-14 Trials. development = test years 2013-2018, validation = 2019-2022, recent = "
    "2023-2024; the decision rows (2019-2024) are written under 'validation' with metric names "
    "ending '_2019_2024'. cost_id desk-v1+tick-v1.",
)


# ------------------------------------------------------------------ the frozen machine


def load_frozen(path: Path = FROZEN_PATH, sha256: str = FROZEN_SHA256) -> ModuleType:
    """Import the frozen CLOCKWF-1 machine after checking its hash.

    Raises:
        ValueError: the file on disk is not the frozen one.
        ImportError: the module cannot be loaded.
    """
    got = hashlib.sha256(path.read_bytes()).hexdigest()
    if got != sha256:
        msg = f"{path.name}: sha256 {got[:8]}... is not the frozen {sha256[:8]}..."
        raise ValueError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b52v", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


F: Final = load_frozen()
TIMED: Final = tuple(c for c in F.CLOCKS if c not in UNTIMED)
BASES: Final = F.BASES
BASE_INDEX: Final = F.BASE_INDEX
INSTRUMENTS: Final = F.INSTRUMENTS


def make_config(test_years: Sequence[int] = TEST_YEARS) -> Any:
    """Frozen run config through 2024-12-31 (any year after 2024 is refused by the frozen code).

    Raises:
        ValueError: a test year after 2024 (frozen make_config).
        SealError: the config would read past 2024-12-31.
    """
    cfg = F.make_config(list(test_years), post_pass=False)
    if cfg.data_end != SEAL_END:
        msg = f"data end {cfg.data_end} is not the seal {SEAL_END}"
        raise F.SealError(msg)
    return cfg


# ------------------------------------------------------------------ reaction prices (s5, e5)

_REACT_SQL: Final = """
WITH bars AS (
    SELECT CAST(session_date AS DATE) AS session_date, instrument_id, symbol, {ts} AS ts, close,
        60 * hour(timezone('America/New_York', {ts}))
            + minute(timezone('America/New_York', {ts})) AS m
    FROM read_parquet($path, hive_partitioning = true)
    WHERE year BETWEEN 2010 AND $y1 AND CAST(session_date AS DATE) <= $end
        AND CAST(timezone('America/New_York', {ts}) AS DATE) = CAST(session_date AS DATE)
        AND hour(timezone('America/New_York', {ts})) BETWEEN $h0 AND $h1
        {where}
),
slots AS (SELECT unnest($slots) AS slot)
SELECT session_date, instrument_id, symbol, slot,
    arg_max(close, ts) FILTER (WHERE m BETWEEN slot + ({pre_lo}) AND slot + ({pre_hi})) AS pre_px,
    arg_max(close, ts) FILTER (WHERE m BETWEEN slot + ({p5_lo}) AND slot + ({p5_hi})) AS p5_px
FROM bars JOIN slots ON m BETWEEN slot + ({pre_lo}) AND slot + ({p5_hi})
GROUP BY session_date, instrument_id, symbol, slot
"""

_VOLUME_SQL: Final = """
SELECT CAST(session_date AS DATE) AS session_date, symbol, sum(volume) AS volume
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN 2010 AND $y1 AND CAST(session_date AS DATE) <= $end
    AND position('-' IN symbol) = 0
GROUP BY 1, 2
"""


def reaction_prices(
    path: Path, ts_col: str, minutes: Sequence[int], end: date, *, outrights_only: bool = False
) -> pd.DataFrame:
    """P_pre and P_5 (B52V-3) of every (session, contract, release minute) on or before ``end``.

    ``pre_px`` = last close of bars starting T-60..T-2; ``p5_px`` = last close of bars starting
    T..T+4 (known at T+5:00). Bars are stamped at their start, minutes are New York minutes.

    Raises:
        SealError: a returned row is dated after ``end``.
    """
    params = {
        "path": str(path / "**" / "*.parquet"),
        "slots": [int(m) for m in minutes],
        "y1": end.year,
        "end": end,
        "h0": (min(minutes) + PRE_LO) // 60,
        "h1": (max(minutes) + P5_HI) // 60,
    }
    sql = _REACT_SQL.format(
        ts=ts_col,
        where="AND position('-' IN symbol) = 0" if outrights_only else "",
        pre_lo=PRE_LO,
        pre_hi=PRE_HI,
        p5_lo=P5_LO,
        p5_hi=P5_HI,
    )
    with F._connect() as con:
        out = con.execute(sql, params).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    F.guard(f"reaction:{path.name}", out["session_date"], end)
    return out


def front_by_previous_volume(vol: pd.DataFrame) -> pd.DataFrame:
    """Front contract of each session = highest-volume outright of the PREVIOUS session (B52V-4).

    Args:
        vol: rows (session_date, symbol, volume).

    Returns:
        Frame (session_date, symbol); the first session has no front and is omitted.
    """
    v = vol.sort_values(["session_date", "volume", "symbol"], ascending=[True, False, True])
    top = v.drop_duplicates("session_date", keep="first").reset_index(drop=True)
    return pd.DataFrame(
        {
            "session_date": top["session_date"].iloc[1:].to_numpy(),
            "symbol": top["symbol"].iloc[:-1].to_numpy(),
        }
    )


def es_volume(path: Path, end: date) -> pd.DataFrame:
    """Summed one-minute volume per ES session and outright contract, on or before ``end``."""
    params = {"path": str(path / "**" / "*.parquet"), "y1": end.year, "end": end}
    with F._connect() as con:
        out = con.execute(_VOLUME_SQL, params).df()
    out["session_date"] = pd.to_datetime(out["session_date"]).dt.date
    F.guard(f"volume:{path.name}", out["session_date"], end)
    return out


def to_matrix(
    df: pd.DataFrame, col: str, pos: Mapping[date, int], n: int, minutes: Sequence[int]
) -> FloatArray:
    """(slot, session) matrix of ``col`` (NaN where absent)."""
    out = np.full((len(minutes), n), np.nan)
    if df.empty:
        return out
    sidx = {m: i for i, m in enumerate(minutes)}
    i = df["session_date"].map(pos)
    ok = i.notna().to_numpy() & df["slot"].isin(list(sidx)).to_numpy()
    s = df["slot"].map(sidx).to_numpy()[ok].astype(np.int64)
    out[s, i.to_numpy()[ok].astype(np.int64)] = df[col].to_numpy(dtype=float)[ok]
    return out


def sign_of(x: FloatArray) -> FloatArray:
    """np.sign keeping NaN."""
    return np.where(np.isfinite(x), np.sign(x), np.nan)


@dataclass(frozen=True, slots=True, kw_only=True)
class Reaction:
    """(slot, session) matrices: s5, e5, class c, S2 move in bp, S1 sign."""

    s5: FloatArray
    e5: FloatArray
    cls: FloatArray
    move_bp: FloatArray
    s1: FloatArray


def zn_reaction(
    rx: pd.DataFrame, tm: pd.DataFrame, cal: Any, minutes: Sequence[int]
) -> tuple[FloatArray, FloatArray, FloatArray]:
    """s5, move_bp and the S1 sign on the ZN contract of each session's mark row (B52V-3, 4b)."""
    rows = tm.loc[tm["root"].eq("ZN")].sort_values("session_date").reset_index(drop=True)
    rows = rows.assign(
        prev_dv01=rows["dv01_bp"].shift(1), instrument_id=rows["instrument_id"].astype(np.int64)
    )
    m = rx.assign(instrument_id=rx["instrument_id"].astype(np.int64)).merge(
        rows[["session_date", "instrument_id", "mark_px", "prev_dv01"]],
        on=["session_date", "instrument_id"],
        how="inner",
    )
    m = m.assign(
        d5=m["p5_px"] - m["pre_px"],
        move_bp=(m["p5_px"] - m["pre_px"]) * 100.0 / m["prev_dv01"],
        dday=m["mark_px"] - m["pre_px"],
    )
    s5 = sign_of(to_matrix(m, "d5", cal.pos, cal.n, minutes))
    move = to_matrix(m, "move_bp", cal.pos, cal.n, minutes)
    s1 = sign_of(to_matrix(m, "dday", cal.pos, cal.n, minutes))
    return s5, move, s1


def es_reaction(
    rx: pd.DataFrame, front: pd.DataFrame, cal: Any, minutes: Sequence[int]
) -> FloatArray:
    """e5 on the ES front contract chosen by the previous session's volume (B52V-4)."""
    m = rx.merge(front, on=["session_date", "symbol"], how="inner")
    m = m.assign(d5=m["p5_px"] - m["pre_px"])
    return sign_of(to_matrix(m, "d5", cal.pos, cal.n, minutes))


# ------------------------------------------------------------------ loading


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    """Frozen inputs, the R3-capable bases, shifted slots and the reaction matrices."""

    inp: Any
    bases: dict[str, Any]  # frozen bases with post = the R3 return (shifted minutes)
    slots_r3: Any
    rx: Reaction


def load_all(cfg: Any) -> Loaded:
    """Frozen inputs plus R3 returns, s5, e5 and the secondaries' inputs (all sealed)."""
    inp = F.load_inputs(cfg)
    cal = inp.cal
    minutes = tuple(int(m) for m in inp.slots.minutes)
    slots_r3 = F.Slots(tuple(m + R3_SHIFT for m in minutes))
    tm = F.load_treasury_marks(cfg)
    version = F.marks.store.latest_version("rates_1m", DATA_DIR)
    bases: dict[str, Any] = {}
    for root in F.TREASURY:
        panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
        intr = F.slot_prices(panel, "ts", slots_r3, cfg.data_end)
        orig = inp.bases[root]
        shifted = F.treasury_base(
            root, tm, intr, cal, cost_side=float(orig.side[0]), slots=slots_r3
        )
        bases[root] = replace(orig, pre=shifted.pre, post=shifted.post)
    pk = F.load_pack(cal, cfg, slots_r3)
    bases["PACK"] = replace(inp.bases["PACK"], pre=pk.pre, post=pk.post)
    zn_panel = DATA_DIR / "panels" / "rates_1m" / str(version) / "root=ZN"
    s5, move, s1 = zn_reaction(
        reaction_prices(zn_panel, "ts", minutes, cfg.data_end), tm, cal, minutes
    )
    es_path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / "root=ES"
    front = front_by_previous_volume(es_volume(es_path, cfg.data_end))
    es_rx = reaction_prices(es_path, "ts_event", minutes, cfg.data_end, outrights_only=True)
    e5 = es_reaction(es_rx, front, cal, minutes)
    rx = Reaction(s5=s5, e5=e5, cls=s5 * e5, move_bp=move, s1=s1)
    if max(F.LOADED.values()) > SEAL_END.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)
    return Loaded(inp=inp, bases=bases, slots_r3=slots_r3, rx=rx)


# ------------------------------------------------------------------ cells


@dataclass(frozen=True, slots=True, kw_only=True)
class Cand:
    """A signed cell: frozen ``Cell`` with gross = sig x one-unit-long gross, and its rule.

    ``sig``: per-event position multiplier (+1 / -1; 0 = flat). ``group``: at most one held cell
    per group (the clock). ``beat``: keys of comparison cells whose training t must be exceeded.
    """

    cell: Any
    sig: FloatArray
    group: str
    beat: tuple[str, ...]


def base_cells(
    clocks: Mapping[str, Any], bases: Mapping[str, Any], n: int, slots_r3: Any, names: Sequence[str]
) -> dict[str, Any]:
    """Unconditional one-unit-long cells ``clock/R3|R4/instrument`` (frozen leg_stats)."""
    out: dict[str, Any] = {}
    for name in names:
        clock = clocks[name]
        for w in WINDOWS:
            sp = F.spans(clock, FROZEN_WINDOW[w], n, slots_r3)
            per = {b: F.leg_stats(bases[b], sp) for b in BASES}
            for inst, legs in INSTRUMENTS.items():
                gross = np.zeros(len(clock.d))
                cost = np.zeros(len(clock.d))
                valid = sp.ok.copy()
                for b, f in legs:
                    g, c, v = per[b]
                    gross = gross + f * np.nan_to_num(g)
                    cost = cost + abs(f) * np.nan_to_num(c)
                    valid = valid & v
                out[f"{name}/{w}/{inst}"] = F.Cell(
                    clock=name,
                    window=w,
                    instrument=inst,
                    sp=sp,
                    gross=gross,
                    cost=cost,
                    valid=valid,
                )
    return out


def event_values(clock: Any, mat: FloatArray) -> FloatArray:
    """Per event of ``clock``: ``mat[slot, session]``."""
    n = mat.shape[1]
    return mat[np.clip(clock.slot, 0, None), np.clip(clock.d, 0, n - 1)]


def signed(cell: Any, sig: FloatArray, window: str) -> Any:
    """Frozen ``Cell`` with gross x sig; events with sig not +-1 are invalid (flat)."""
    ok = np.isfinite(sig) & (sig != 0)
    s = np.where(ok, sig, 0.0)
    return F.Cell(
        clock=cell.clock,
        window=window,
        instrument=cell.instrument,
        sp=cell.sp,
        gross=s * cell.gross,
        cost=cell.cost,
        valid=cell.valid & ok,
    )


def rx_cands(
    ucells: Mapping[str, Any],
    sig_by_clock: Mapping[str, FloatArray],
    names: Sequence[str],
    windows: Sequence[str] = WINDOWS,
) -> list[Cand]:
    """RXWF-1 signed cells (or a secondary with another per-event sign), build order."""
    out: list[Cand] = []
    for name in names:
        sig = sig_by_clock[name]
        for w in windows:
            for inst in INSTRUMENTS:
                key = f"{name}/{w}/{inst}"
                cell = signed(ucells[key], sig, w)
                out.append(
                    Cand(
                        cell=cell,
                        sig=np.where(cell.valid, sig, 0.0),
                        group=name,
                        beat=(f"U:{key}",),
                    )
                )
    return out


def js_cands(
    ucells: Mapping[str, Any],
    s5_by_clock: Mapping[str, FloatArray],
    cls_by_clock: Mapping[str, FloatArray],
) -> list[Cand]:
    """JSRX-1 cells: clock x class x window x instrument (336), sign s5 within the class."""
    out: list[Cand] = []
    for name in DATA_CLOCKS:
        s5, c = s5_by_clock[name], cls_by_clock[name]
        for k in CLASSES:
            sig = np.where(c == k, s5, np.nan)
            for w in WINDOWS:
                for inst in INSTRUMENTS:
                    key = f"{name}/{w}/{inst}"
                    cell = signed(ucells[key], sig, f"{w}.c{k:+d}")
                    out.append(
                        Cand(
                            cell=cell,
                            sig=np.where(cell.valid, sig, 0.0),
                            group=name,
                            beat=(f"U:{key}", f"RX:{key}"),
                        )
                    )
    return out


# ------------------------------------------------------------------ selection and the book


def train_t(cell: Any, cal: Any, years: Sequence[int], lag: Any) -> dict[int, float]:
    """Training NW t (frozen train_screen) of a cell per test year; -inf when not computable."""
    exit_year = cal.year[np.clip(cell.sp.b, 0, cal.n - 1)]
    out: dict[int, float] = {}
    for y in years:
        train = cell.valid & (exit_year < y)
        if int(train.sum()) < 3:
            out[y] = -math.inf
            continue
        _, t, _, _ = F.train_screen(cell.gross[train], cell.cost[train], lag)
        out[y] = float(t) if math.isfinite(t) else -math.inf
    return out


def t_table(
    cells: Mapping[str, Any], prefix: str, cal: Any, years: Sequence[int], lag: Any
) -> dict[str, dict[int, float]]:
    """Comparison t of every cell and year, keyed ``prefix:key``."""
    return {f"{prefix}:{k}": train_t(c, cal, years, lag) for k, c in cells.items()}


def select_year(
    cands: Sequence[Cand],
    ttab: Mapping[str, Mapping[int, float]],
    cal: Any,
    year: int,
    lag: Any,
    *,
    footprints: Sequence[tuple[int, int]],
) -> list[Any]:
    """Frozen ``select_year`` plus the added rule (B52V-7); returns sized frozen ``Held``."""
    best: dict[str, Any] = {}
    order: list[str] = []
    excl: dict[int, BoolArray] = {}
    for cd in cands:
        c = cd.cell
        exit_year = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
        train = c.valid & (exit_year < year)
        k = int(train.sum())
        if k < F.MIN_TRAIN:
            continue
        sign, t, sd, agree = F.train_screen(c.gross[train], c.cost[train], lag)
        if not (math.isfinite(t) and t >= F.T_MIN and agree and sd > 0):
            continue
        if not all(t > ttab[b][year] for b in cd.beat):
            continue
        prev = best.get(cd.group)
        if prev is not None and prev.t >= t:
            continue
        entry_year = cal.year[np.clip(c.sp.a, 0, cal.n - 1)]
        test = c.valid & (entry_year == year)
        if c.instrument != "PACK" and footprints:
            key = id(c.sp)
            if key not in excl:
                excl[key] = F.ops_excluded(c.sp, footprints)
            test = test & ~excl[key]
        conc = max(F.max_concurrency(c.sp.entry_t[test], c.sp.exit_t[test]), 1)
        if cd.group not in order:
            order.append(cd.group)
        best[cd.group] = F.Held(
            cell=c,
            year=year,
            sign=sign,
            t=t,
            n_train=k,
            sd=sd,
            conc=conc,
            weight=math.nan,
            test=test,
        )
    return F.size_year([best[g] for g in order if g in best])


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Held cells per test year, their per-event signs and the daily book."""

    held: dict[int, list[Any]]
    sig: dict[str, FloatArray]
    gross: FloatArray
    cost: FloatArray

    @property
    def net(self) -> FloatArray:
        """Daily net (bp per USD 3k DV01 unit)."""
        return self.gross - self.cost


def book_legs(held: Sequence[Any], sig: Mapping[str, FloatArray]) -> Any:
    """Frozen ``LegEvents`` of every traded event; size = d x s5 x weight x leg factor."""
    names = ("base", "kind", "a", "b", "d", "slot", "size")
    parts: dict[str, list[npt.NDArray[Any]]] = {k: [] for k in names}
    for h in held:
        m = h.test
        if not m.any():
            continue
        sp, k = h.cell.sp, int(m.sum())
        s = sig[h.cell.key][m]
        for b, f in INSTRUMENTS[h.cell.instrument]:
            parts["base"].append(np.full(k, BASE_INDEX[b], dtype=np.int64))
            parts["kind"].append(np.full(k, sp.kind, dtype=np.int64))
            parts["a"].append(sp.a[m])
            parts["b"].append(sp.b[m])
            parts["d"].append(sp.d[m])
            parts["slot"].append(sp.slot[m])
            parts["size"].append(h.sign * h.weight * f * s)
    if not parts["base"]:
        ei, ef = np.zeros(0, dtype=np.int64), np.zeros(0)
        return F.LegEvents(base=ei, kind=ei, a=ei, b=ei, d=ei, slot=ei, size=ef)
    return F.LegEvents(**{k: np.concatenate(v) for k, v in parts.items()})


def run_book(
    cands: Sequence[Cand],
    ttab: Mapping[str, Mapping[int, float]],
    bases: Mapping[str, Any],
    cal: Any,
    slots_r3: Any,
    *,
    years: Sequence[int],
    lag: Any,
    footprints: Sequence[tuple[int, int]],
) -> Book:
    """Walk-forward selection per test year, then the netted daily book (frozen ledger)."""
    held = {y: select_year(cands, ttab, cal, y, lag, footprints=footprints) for y in years}
    sig = {cd.cell.key: cd.sig for cd in cands}
    every = [h for hs in held.values() for h in hs]
    gross, cost = F.ledger([bases[b] for b in BASES], book_legs(every, sig), cal.n, slots_r3)
    return Book(held=held, sig=sig, gross=gross, cost=cost)


# ------------------------------------------------------------------ placebos


def permute_within(values: FloatArray, groups: IntArray, rng: np.random.Generator) -> FloatArray:
    """Permute the finite entries of ``values`` among themselves inside each group."""
    out = values.copy()
    for g in np.unique(groups):
        idx = np.flatnonzero((groups == g) & np.isfinite(values))
        if len(idx) > 1:
            out[idx] = values[rng.permutation(idx)]
    return out


def clock_years(clocks: Mapping[str, Any], cal: Any, names: Sequence[str]) -> dict[str, IntArray]:
    """Calendar year of each event session, per clock."""
    return {c: cal.year[clocks[c].d] for c in names}


def s2_filter(move: FloatArray, lookback: int = S2_LOOKBACK) -> BoolArray:
    """Per event (time order): |move| >= median |move| of the previous ``lookback`` defined moves.

    Events with fewer than ``lookback`` earlier defined moves, or no move, are False. Uses only
    earlier events of the clock (each known at its own T+5).
    """
    a = np.abs(move)
    keep = np.zeros(len(a), dtype=bool)
    hist: list[float] = []
    for i, x in enumerate(a):
        if len(hist) >= lookback and math.isfinite(x):
            keep[i] = x >= float(np.median(hist[-lookback:]))
        if math.isfinite(x):
            hist.append(float(x))
    return keep


# ------------------------------------------------------------------ summaries


def pstats(net: FloatArray, cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Frozen ``period_stats`` plus the summed net of the period."""
    st = dict(F.period_stats(net, cal, list(years)))
    st["net_bp"] = round(float(net[np.isin(cal.year, list(years))].sum()), 3)
    return st


def gross_rt(book: Book, years: Sequence[int]) -> dict[str, Any]:
    """Mean directional gross per held test event as a multiple of its round trip (B52V-12)."""
    g: list[FloatArray] = []
    c: list[FloatArray] = []
    w: list[FloatArray] = []
    for y in years:
        for h in book.held.get(y, []):
            m = h.test
            g.append(h.sign * h.cell.gross[m])
            c.append(h.cell.cost[m])
            w.append(np.full(int(m.sum()), h.weight))
    if not g or not sum(len(x) for x in g):
        return {"events": 0, "gross_over_rt": None, "gross_over_rt_weighted": None}
    gg, cc, ww = np.concatenate(g), np.concatenate(c), np.concatenate(w)
    return {
        "events": len(gg),
        "gross_over_rt": round(float(gg.mean() / cc.mean()), 3),
        "gross_over_rt_weighted": round(float((ww * gg).sum() / (ww * cc).sum()), 3),
    }


def compare(a: pd.Series, b: pd.Series, years: Sequence[int]) -> dict[str, Any]:
    """Daily Pearson correlation and the equal-risk sum (each book / its own sd) over ``years``."""
    sel = np.array([d.year in years for d in a.index])
    x = a.to_numpy(dtype=float)[sel]
    z = b.to_numpy(dtype=float)[sel]
    if x.std() == 0 or z.std() == 0:
        return {
            "sessions": int(sel.sum()),
            "daily_correlation": 0.0,
            "book_sharpe": 0.0,
            "other_sharpe": round(float(F.sharpe(z)), 4),
            "equal_risk_sum_sharpe": round(float(F.sharpe(z)), 4),
            "sum_beats_other": False,
        }
    s = x / x.std(ddof=1) + z / z.std(ddof=1)
    return {
        "sessions": int(sel.sum()),
        "daily_correlation": round(float(np.corrcoef(x, z)[0, 1]), 4),
        "book_sharpe": round(float(F.sharpe(x)), 4),
        "other_sharpe": round(float(F.sharpe(z)), 4),
        "equal_risk_sum_sharpe": round(float(F.sharpe(s)), 4),
        "sum_beats_other": bool(F.sharpe(s) > F.sharpe(z)),
    }


def held_summary(book: Book) -> dict[str, Any]:
    """Held cells per year and the most-held cells."""
    per_year: dict[str, Any] = {}
    counts: Counter[str] = Counter()
    for y, hs in book.held.items():
        per_year[str(y)] = {
            "n_cells": len(hs),
            "test_events": int(sum(int(h.test.sum()) for h in hs)),
            "cells": [
                {
                    "cell": h.cell.key,
                    "direction": h.sign,
                    "train_t": round(float(h.t), 3),
                    "train_n": h.n_train,
                    "relative_weight": round(float(h.weight), 4),
                    "test_events": int(h.test.sum()),
                }
                for h in hs
            ],
        }
        counts.update(h.cell.key for h in hs)
    return {"most_held": counts.most_common(10), "per_year": per_year}


def describe(book: Book, cal: Any, years: Sequence[int], cw1: pd.Series) -> dict[str, Any]:
    """Period statistics, per-year net, held cells, gross/RT and the CLOCKWF-1 comparison."""
    net = pd.Series(book.net, index=pd.Index(cal.days))
    return {
        "periods": {p: pstats(book.net, cal, ys) for p, ys in PERIODS.items()},
        "by_year": {
            str(y): {
                "net_bp": round(float(book.net[cal.year == y].sum()), 3),
                "sharpe": round(float(F.sharpe(book.net[cal.year == y])), 3),
                "n_cells": len(book.held.get(y, [])),
            }
            for y in years
        },
        "gross_vs_round_trip": {p: gross_rt(book, PERIODS[p]) for p in (DEV, DECISION)},
        "vs_clockwf1": {p: compare(net, cw1, PERIODS[p]) for p in (DECISION, DEV)},
        "held": held_summary(book),
    }


def eligibility_census(
    cands: Sequence[Cand],
    ttab: Mapping[str, Mapping[int, float]],
    cal: Any,
    years: Sequence[int],
    lag: Any,
) -> dict[str, Any]:
    """Per test year: cells passing the frozen rules, and those the added rule removes (report)."""
    out: dict[str, Any] = {}
    for y in years:
        frozen_ok = removed = 0
        clocks: set[str] = set()
        for cd in cands:
            c = cd.cell
            train = c.valid & (cal.year[np.clip(c.sp.b, 0, cal.n - 1)] < y)
            if int(train.sum()) < F.MIN_TRAIN:
                continue
            _, t, sd, agree = F.train_screen(c.gross[train], c.cost[train], lag)
            if not (math.isfinite(t) and t >= F.T_MIN and agree and sd > 0):
                continue
            frozen_ok += 1
            if all(t > ttab[b][y] for b in cd.beat):
                clocks.add(cd.group)
            else:
                removed += 1
        out[str(y)] = {
            "frozen_eligible_cells": frozen_ok,
            "removed_by_added_rule": removed,
            "clocks_with_an_eligible_cell": len(clocks),
        }
    return out


def placebo_summary(values: Sequence[float], real: float) -> dict[str, Any]:
    """Frozen percentile (ties half) and quantiles of placebo Sharpes."""
    v = np.asarray(values, dtype=float)
    if not len(v):
        return {"n": 0}
    return {
        "n": len(v),
        "real_sharpe": round(real, 4),
        "percentile": float(F._pct(v, real)),
        "p50": round(float(np.percentile(v, 50)), 4),
        "p95": round(float(np.percentile(v, 95)), 4),
        "p99": round(float(np.percentile(v, 99)), 4),
    }


def period_sharpe(net: FloatArray, cal: Any, years: Sequence[int]) -> float:
    """Sharpe of the sessions in ``years``."""
    return float(F.sharpe(net[np.isin(cal.year, list(years))]))


# ------------------------------------------------------------------ run


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def run(n_perm: int = N_PERM, n_fake: int = N_PERM) -> dict[str, Any]:
    """Load, build both cards, the secondaries, the placebos and the comparisons; write outputs."""
    t0 = time.time()
    cfg = make_config()
    years = cfg.test_years
    ld = load_all(cfg)
    inp, bases, sl3, rx = ld.inp, ld.bases, ld.slots_r3, ld.rx
    cal = inp.cal
    lag, fp = F.PRIMARY_LAG, inp.footprints
    common: dict[str, Any] = {"years": years, "lag": lag, "footprints": fp}
    print(f"loaded {time.time() - t0:.0f}s", file=sys.stderr)

    # CLOCKWF-1 (frozen default run) and its reproduction check
    cw1m = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=inp.slots,
        years=list(years),
        lag=lag,
        footprints=fp,
        books={"full": frozenset()},
    )
    cw1 = pd.Series(cw1m.net["full"], index=pd.Index(cal.days))
    cw1_sh = period_sharpe(cw1m.net["full"], cal, PERIODS[DECISION])
    if not math.isclose(cw1_sh, CW1_SHARPE_2019_2024, abs_tol=5e-4):
        msg = f"CLOCKWF-1 frozen default run gives {cw1_sh:.4f}, not {CW1_SHARPE_2019_2024}"
        raise RuntimeError(msg)

    # cells
    ucells = base_cells(inp.clocks, bases, cal.n, sl3, TIMED)
    s5c = {c: event_values(inp.clocks[c], rx.s5) for c in TIMED}
    clsc = {c: event_values(inp.clocks[c], rx.cls) for c in DATA_CLOCKS}
    yrs = clock_years(inp.clocks, cal, TIMED)
    ttab = t_table(ucells, "U", cal, years, lag)
    rx_c = rx_cands(ucells, s5c, TIMED)
    ttab_rx = {**ttab, **t_table({cd.cell.key: cd.cell for cd in rx_c}, "RX", cal, years, lag)}
    rx_book = run_book(rx_c, ttab, bases, cal, sl3, **common)
    js_c = js_cands(ucells, s5c, clsc)
    js_book = run_book(js_c, ttab_rx, bases, cal, sl3, **common)
    rx_lag10 = run_book(
        rx_c,
        t_table(ucells, "U", cal, years, 10),
        bases,
        cal,
        sl3,
        years=years,
        lag=10,
        footprints=fp,
    )

    # secondaries
    s1c = {c: event_values(inp.clocks[c], rx.s1) for c in TIMED}
    s1_book = run_book(
        rx_cands(ucells, s1c, TIMED, windows=("R4",)), ttab, bases, cal, sl3, **common
    )
    s2c = {
        c: np.where(s2_filter(event_values(inp.clocks[c], rx.move_bp)), s5c[c], np.nan)
        for c in TIMED
    }
    s2_book = run_book(rx_cands(ucells, s2c, TIMED), ttab, bases, cal, sl3, **common)
    print(f"books {time.time() - t0:.0f}s", file=sys.stderr)

    # primary placebos
    pl_rx: dict[str, list[float]] = {p: [] for p in (DEV, DECISION)}
    pl_js: dict[str, list[float]] = {p: [] for p in (DEV, DECISION)}
    for k in range(n_perm):
        rng = np.random.default_rng(PERM_SEED + k)
        perm = {c: permute_within(s5c[c], yrs[c], rng) for c in TIMED}
        b = run_book(rx_cands(ucells, perm, TIMED), ttab, bases, cal, sl3, **common)
        permc = {c: permute_within(clsc[c], yrs[c], rng) for c in DATA_CLOCKS}
        bj = run_book(js_cands(ucells, s5c, permc), ttab_rx, bases, cal, sl3, **common)
        for p, vals in pl_rx.items():
            vals.append(period_sharpe(b.net, cal, PERIODS[p]))
            pl_js[p].append(period_sharpe(bj.net, cal, PERIODS[p]))
        if (k + 1) % 25 == 0:
            print(f"permutation {k + 1}/{n_perm} {time.time() - t0:.0f}s", file=sys.stderr)

    # secondary placebo: fake calendars, s5 and R3 at the fake time (reported only)
    pl_fake: dict[str, list[float]] = {p: [] for p in (DEV, DECISION)}
    for k in range(n_fake):
        fake, _ = F.placebo_clocks(inp.clocks, cal, np.random.default_rng(F.SEED + k))
        fu = base_cells(fake, bases, cal.n, sl3, TIMED)
        fs5 = {c: event_values(fake[c], rx.s5) for c in TIMED}
        b = run_book(
            rx_cands(fu, fs5, TIMED), t_table(fu, "U", cal, years, lag), bases, cal, sl3, **common
        )
        for p, vals in pl_fake.items():
            vals.append(period_sharpe(b.net, cal, PERIODS[p]))
        if (k + 1) % 25 == 0:
            print(f"fake calendar {k + 1}/{n_fake} {time.time() - t0:.0f}s", file=sys.stderr)

    # summaries
    rx_d = describe(rx_book, cal, years, cw1)
    js_d = describe(js_book, cal, years, cw1)
    rx_d["placebo_s5_permutation"] = {
        p: placebo_summary(pl_rx[p], period_sharpe(rx_book.net, cal, PERIODS[p])) for p in pl_rx
    }
    rx_d["placebo_fake_calendar_secondary"] = {
        p: placebo_summary(pl_fake[p], period_sharpe(rx_book.net, cal, PERIODS[p])) for p in pl_fake
    }
    js_d["placebo_class_permutation"] = {
        p: placebo_summary(pl_js[p], period_sharpe(js_book.net, cal, PERIODS[p])) for p in pl_js
    }
    rxs = pd.Series(rx_book.net, index=pd.Index(cal.days))
    jss = pd.Series(js_book.net, index=pd.Index(cal.days))
    js_d["vs_rxwf1"] = {p: compare(jss, rxs, PERIODS[p]) for p in (DECISION, DEV)}
    rx_d["variant_training_lag_10"] = {
        p: pstats(rx_lag10.net, cal, PERIODS[p]) for p in (DEV, DECISION)
    }
    rx_d["eligibility_census"] = eligibility_census(rx_c, ttab, cal, years, lag)
    js_d["eligibility_census"] = eligibility_census(js_c, ttab_rx, cal, years, lag)
    no_rule = run_book([replace(cd, beat=()) for cd in rx_c], ttab, bases, cal, sl3, **common)
    rx_d["diagnostic_without_added_rule"] = {
        p: pstats(no_rule.net, cal, PERIODS[p]) for p in (DEV, DECISION)
    }
    s1_d = describe(s1_book, cal, years, cw1)
    s2_d = describe(s2_book, cal, years, cw1)

    def gates(d: Mapping[str, Any], placebo_key: str) -> dict[str, bool]:
        dec = d["periods"][DECISION]
        ratio = d["gross_vs_round_trip"][DECISION]["gross_over_rt"]
        comp = d["vs_clockwf1"][DECISION]
        return {
            "sharpe_ge_0.7": dec["sharpe"] >= F.PASS_SHARPE,
            "nw_t_lag10_ge_2": dec["nw_t_lag10"] >= F.PASS_T,
            "years_positive_ge_4_of_6": dec["years_positive"] >= F.PASS_YEARS,
            "above_placebo_p95": bool(n_perm)
            and d[placebo_key][DECISION]["percentile"] > F.PASS_PLACEBO_PCT,
            "corr_clockwf1_lt_0.3": comp["daily_correlation"] < PASS_CORR_CW1,
            "equal_risk_sum_beats_clockwf1": bool(comp["sum_beats_other"]),
            "gross_ge_3x_round_trip": ratio is not None and ratio >= PASS_GROSS_RT,
        }

    g_rx = gates(rx_d, "placebo_s5_permutation")
    g_js = {
        **gates(js_d, "placebo_class_permutation"),
        "corr_rxwf1_lt_0.5": js_d["vs_rxwf1"][DECISION]["daily_correlation"] < PASS_CORR_RX,
    }
    if max(F.LOADED.values()) > SEAL_END.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)
    census = {
        c: {
            "events": len(inp.clocks[c].d),
            "s5_defined": int(np.isfinite(s5c[c]).sum()),
            "s5_zero": int((s5c[c] == 0).sum()),
            "s5_up_share": round(
                float((s5c[c] > 0).sum() / max(int((np.abs(s5c[c]) == 1).sum()), 1)), 4
            ),
        }
        for c in TIMED
    }
    for c in DATA_CLOCKS:
        census[c] |= {
            "class_plus": int((clsc[c] == 1).sum()),
            "class_minus": int((clsc[c] == -1).sum()),
            "class_undefined": int((~np.isfinite(clsc[c]) | (clsc[c] == 0)).sum()),
        }
    results: dict[str, Any] = {
        "cards": ["RXWF-1", "JSRX-1"],
        "build": BUILD,
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code_hash(),
        "frozen_machine_sha256": FROZEN_SHA256,
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(years),
            "data_end": cfg.data_end.isoformat(),
            "post_pass_read": False,
            "periods": {p: list(v) for p, v in PERIODS.items()},
            "decision": DECISION,
            "training_lag": lag,
            "book_nw_lag": F.BOOK_NW_LAG,
            "release_minutes": list(inp.slots.minutes),
            "r3_entry_minutes": list(sl3.minutes),
            "n_permutations": n_perm,
            "n_fake_calendars": n_fake,
        },
        "seal": {"latest_date_loaded": max(F.LOADED.values()), "per_input": dict(F.LOADED)},
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "cells_rxwf1": len(rx_c),
            "cells_jsrx1": len(js_c),
            "ops1_operations": inp.n_ops,
            "events": census,
        },
        "clockwf1_check": {
            "sharpe_2019_2024": round(cw1_sh, 4),
            "published": CW1_SHARPE_2019_2024,
            "sharpe_2013_2018": round(period_sharpe(cw1m.net["full"], cal, PERIODS[DEV]), 4),
        },
        "RXWF-1": {**rx_d, "gates": g_rx, "pass_build_v": all(g_rx.values())},
        "JSRX-1": {**js_d, "gates": g_js, "pass_build_v": all(g_js.values())},
        "RXWF-1_S1": s1_d,
        "RXWF-1_S2": s2_d,
        "both_builds_agree": "pending build U",
        "runtime_s": round(time.time() - t0, 1),
    }
    (OUT / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    write_trials(results)
    return results


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows of the four candidates (B52V-14)."""
    rows: list[dict[str, Any]] = []
    note = "L0 batch 52 build V (Claude), {card}; rulings in L0/claude/b52v/REPORT.md"
    specs: list[tuple[str, str, Mapping[str, Any], str | None]] = [
        ("RXWF-1/H1/b52v", "RXWF-1", res["RXWF-1"], "placebo_s5_permutation"),
        ("RXWF-1/S1/b52v", "RXWF-1 S1", res["RXWF-1_S1"], None),
        ("RXWF-1/S2/b52v", "RXWF-1 S2", res["RXWF-1_S2"], None),
        ("JSRX-1/H1/b52v", "JSRX-1", res["JSRX-1"], "placebo_class_permutation"),
    ]

    def row(  # noqa: PLR0917 (one trial row, eight plain fields)
        cid: str, card: str, sample: str, metric: str, value: float, unit: str, n: int, extra: str
    ) -> None:
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(float(value), 6),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID,
                "code": res["code_sha256"],
                "status": "ok",
                "note": note.format(card=card) + extra,
            }
        )

    for cid, card, d, pk in specs:
        for period, sample in SAMPLE_OF_PERIOD.items():
            st = d["periods"][period]
            n = st["sessions"]
            row(cid, card, sample, "sharpe", st["sharpe"], "ratio", n, f" | test years {period}")
            row(
                cid, card, sample, "nw_t_lag10", st["nw_t_lag10"], "t", n, f" | test years {period}"
            )
            row(
                cid,
                card,
                sample,
                "mean_bp_per_session",
                st["mean_daily_net_bp"],
                "bp",
                n,
                f" | test years {period}",
            )
            row(
                cid,
                card,
                sample,
                "years_positive",
                st["years_positive"],
                "count",
                n,
                f" | test years {period}",
            )
        st = d["periods"][DECISION]
        n = st["sessions"]
        ex = " | decision test years 2019-2024 (validation + recent)"
        row(cid, card, "validation", "sharpe_2019_2024", st["sharpe"], "ratio", n, ex)
        row(cid, card, "validation", "nw_t_lag10_2019_2024", st["nw_t_lag10"], "t", n, ex)
        row(
            cid,
            card,
            "validation",
            "years_positive_2019_2024",
            st["years_positive"],
            "count",
            n,
            ex,
        )
        comp = d["vs_clockwf1"][DECISION]
        row(
            cid,
            card,
            "validation",
            "corr_clockwf1_daily_2019_2024",
            comp["daily_correlation"],
            "ratio",
            n,
            ex,
        )
        row(
            cid,
            card,
            "validation",
            "equal_risk_sum_clockwf1_sharpe_2019_2024",
            comp["equal_risk_sum_sharpe"],
            "ratio",
            n,
            ex,
        )
        ratio = d["gross_vs_round_trip"][DECISION]
        if ratio["gross_over_rt"] is not None:
            row(
                cid,
                card,
                "validation",
                "gross_over_round_trip_2019_2024",
                ratio["gross_over_rt"],
                "ratio",
                ratio["events"],
                ex,
            )
        if pk is not None:
            pl = d[pk]
            for period, sample in ((DEV, "development"), (DECISION, "validation")):
                if pl[period].get("n"):
                    metric = "placebo_percentile" + ("_2019_2024" if period == DECISION else "")
                    row(
                        cid,
                        card,
                        sample,
                        metric,
                        pl[period]["percentile"],
                        "pct",
                        pl[period]["n"],
                        f" | test years {period}",
                    )
            gates = d["gates"]
            row(
                cid,
                card,
                "validation",
                "l0_pass_build_v_2019_2024",
                float(all(gates.values())),
                "bool",
                n,
                ex,
            )
        if cid.startswith("JSRX"):
            c = d["vs_rxwf1"][DECISION]
            row(
                cid,
                card,
                "validation",
                "corr_rxwf1_daily_2019_2024",
                c["daily_correlation"],
                "ratio",
                n,
                ex,
            )
    return rows


def write_trials(res: Mapping[str, Any]) -> None:
    """Validate each row with ``ustalpha.decisions.validate_trial`` and write ``trials.jsonl``.

    Raises:
        ValueError: a row fails validation.
    """
    rows = trial_rows(res)
    for r in rows:
        problems = validate_trial(r)
        if problems:
            msg = f"invalid trial row {r['candidate_id']} {r['metric']}: {problems}"
            raise ValueError(msg)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--permutations`` and ``--fake-calendars`` (default 200 each)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--permutations", type=int, default=N_PERM)
    ap.add_argument("--fake-calendars", type=int, default=N_PERM)
    args = ap.parse_args(argv)
    res = run(args.permutations, args.fake_calendars)
    show: dict[str, Any] = {"clockwf1_check": res["clockwf1_check"]}
    for card in ("RXWF-1", "JSRX-1", "RXWF-1_S1", "RXWF-1_S2"):
        d = res[card]
        show[card] = {
            "periods": {p: d["periods"][p] for p in (DEV, DECISION)},
            "vs_clockwf1": d["vs_clockwf1"][DECISION],
            "gross_vs_round_trip": d["gross_vs_round_trip"],
            "cells_per_year": {y: v["n_cells"] for y, v in d["by_year"].items()},
            **{
                k: d[k]
                for k in (
                    "gates",
                    "placebo_s5_permutation",
                    "placebo_class_permutation",
                    "placebo_fake_calendar_secondary",
                    "vs_rxwf1",
                )
                if k in d
            },
        }
    print(json.dumps(show, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
