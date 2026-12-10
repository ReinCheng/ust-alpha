# ruff: noqa: PLR0915
"""RXWF-1 (+ JSRX-1 arm) build U: the CLOCKWF-1 machine with reaction-signed positions (batch 52).

Binding text: card RXWF-1 of ``research/signals/L0/batch_2026-12-10_b52_reaction.md`` and cards 1
and 2 of ``research/ideas/round52_2026-12-10/SCOUT_REACTION.md`` (section 2); the rulings are
``RULINGS`` below (also in ``REPORT.md``). The frozen machine
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` is imported unchanged (its sha256 is
checked) for the calendar, the clocks and release minutes, the six Treasury roots and the red pack
(15:00 marks, DV01 units, desk-v1 / tick-v1 costs), the event spans and validity rule
(``spans``, ``leg_stats``), the training statistic (``train_screen``), the OPS-1 footprint,
equal-risk sizing (``size_year``), the netted ledger (``ledger``), the book statistics and the seal
guard. New here: the reaction signs s5 (ZN) and e5 (ES), the R3 window entered after T+5, the
signed cells, the added eligibility rules, the permutation placebos and the comparison books.
Run from the repo root::

    uv run --locked python research/signals/L0/claude/b52u/run_b52u.py

Test years 2013-2024; nothing dated 2025-01-01 or later is read. Writes ``results.json`` and
``trials.jsonl`` (aggregates only: no price level, no trade ledger, no cost level). There is no
2025-2026 read in this file: the pre-registration reserves it for Claude after a pass.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT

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


F: Final = _load_module("clockwf1_frozen_b52u", FROZEN_PATH)

RUN_ID: Final = "claude-r0-20261210"
COST_ID: Final = "desk-v1+tick-v1"
BUILD: Final = "b52u"
SEAL_END: Final = date(2024, 12, 31)
TEST_YEARS: Final = tuple(range(2013, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2013-2018": tuple(range(2013, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
    "2019-2022": tuple(range(2019, 2023)),
    "2023-2024": (2023, 2024),
}
PLACEBO_PERIODS: Final = ("2013-2018", "2019-2024")
DECISION: Final = "2019-2024"
CLOCKWF1_DECISION_SHARPE: Final = 1.0405

UNTIMED: Final = ("month_end", "quarter_end", "coupon15")
TIMED: Final = tuple(c for c in F.CLOCKS if c not in UNTIMED)
DATA_CLOCKS: Final = ("nfp", "cpi", "ppi", "eci_import", "ism_mfg", "ism_svc", "cb_conf")
R_WINDOWS: Final = ("R3", "R4")
INSTRUMENT_NAMES: Final = tuple(F.INSTRUMENTS)
CLASSES: Final = (1, -1)
R3_OFFSET: Final = 5  # R3 entry: first close of bars starting T+5..T+34 (normally the T+5 bar)
P5_OFFSET: Final = 6  # P5: last close of bars starting T-54..T+4 (the frozen pre query at T+6)
S2_LOOKBACK: Final = 24
N_PLACEBO: Final = 200
SEED: Final = 20261252
STREAM_RX: Final = 1
STREAM_JS: Final = 2
PASS_CORR_CLOCK: Final = 0.3
PASS_CORR_RX: Final = 0.5
PASS_GROSS_RT: Final = 3.0

RULINGS: Final = (
    "1 Clocks and inputs: the 18 timed clocks of the frozen machine (its calendars, release "
    "minutes and master sessions = days with a ZN 15:00 mark); month-end, quarter-end and the 15th "
    "are excluded. JSRX-1 uses the 7 data clocks nfp, cpi, ppi, eci_import, ism_mfg, ism_svc, "
    "cb_conf. All frozen inputs are loaded once with the union of the release minutes T, T+5 and "
    "T+6 in the frozen 1-minute query (per-minute results are independent, so the T values equal "
    "the frozen ones; asserted by reproducing CLOCKWF-1's 2019-2024 Sharpe 1.0405).",
    "2 s5: sign of P5 - P_pre on the ZN contract held into the D 15:00 mark (the frozen 'front'). "
    "P_pre = the frozen W2 end (last close of bars starting T-60..T-2); P5 = the frozen pre query "
    "evaluated at minute T+6, i.e. the last close of bars starting T-54..T+4 (the close of the bar "
    "starting T+4 whenever that bar traded), known at T+5:00 New York. Computed as the difference "
    "of the frozen pre returns at T+6 and T (same contract, same previous mark and DV01). A "
    "missing price (no bar, roll gap) or a zero change gives s5 = 0: no trade in any cell.",
    "3 e5 (JSRX-1): the same two prices on the ES front (ref rolls_volume front_id of the session, "
    "norm ohlcv-1m bars), e5 = sign(P5 - P_pre), missing = 0; class c = s5 x e5 (+1 stocks and "
    "bonds moved the same price direction, -1 opposite, 0 unclassified = flat in every JSRX cell).",
    "4 Windows: R3 = from the first close of bars starting T+5..T+34 (the frozen post query at "
    "minute T+5; time code T+6, one minute after the T+5 decision) to the D 15:00 mark, cost = "
    "two orders at D (frozen W3 rule); R4 = the frozen W4 (mark D to mark D+2, rolls charged). "
    "Event validity = the frozen leg_stats rule for every leg, and s5 != 0.",
    "5 Cells: RXWF-1 18 clocks x 2 windows x 12 frozen instruments = 432; JSRX-1 7 clocks x 2 "
    "classes x 2 windows x 12 = 336 (events outside the class are flat). Per-event P&L of one unit "
    "= s5 x gross (frozen units: bp per USD 3k DV01).",
    "6 Training (frozen train_screen, automatic NW lag): events whose exit session is before 1 "
    "January Y; d = sign of the training mean of s5 x gross (follow +1, fade -1; mean 0 -> +1 as "
    "frozen); net = d x s5 x gross - unnetted cost; eligible when n >= 30, NW t >= 2.5, net mean > "
    "0 in both halves (time order), sd > 0, and t > the training t of the same clock/window/"
    "instrument held unconditionally (the frozen statistic on every valid event, s5 = 0 events "
    "included; for R4 this is CLOCKWF-1's W4 cell). JSRX-1 adds t > the training t of the "
    "unclassed RXWF-1 cell (same clock/window/instrument, same year); a comparison t that is "
    "not finite does not block (it cannot happen when the cell itself has 30 events). "
    "Highest-t eligible cell per clock is held (ties keep the first in clock/window/"
    "instrument order, as frozen).",
    "7 Size and book: frozen size_year (equal risk, weight = r_Y / sd, one scale a year, c = most "
    "test events of the cell open at one time); event size = d x s5 x weight x leg factor; the "
    "frozen ledger nets orders of one contract at one minute across cells before cost; OPS-1 "
    "footprint (frozen ruling 9) removes Treasury-leg test events. Daily net on every session, "
    "Sharpe x sqrt(252), NW t lag 10, a year is positive when its summed net > 0.",
    "8 Placebo RXWF-1 (primary): 200 runs; in each the s5 values (+1, -1 and 0) of every clock are "
    "permuted across that clock's events of the same calendar year (event session year), in "
    "training and test years alike; the whole machine reruns (unconditional t unchanged). Seed "
    "(20261252, 1, k). Percentile = share of placebo Sharpes below the real one (ties half); the "
    "gate is percentile > 95 (as frozen).",
    "9 Placebo JSRX-1: 200 runs permuting c across the events with s5 != 0 of each clock-year "
    "(s5 kept; unclassified c = 0 values take part), seed (20261252, 2, k); the unconditional and "
    "unclassed comparison t are fixed (they do not depend on c).",
    "10 Secondary placebo (reported only): CLOCKWF-1's 200 fake calendars (frozen placebo_clocks, "
    "seed 20261209 + k, all 21 real clocks mark the used sessions), timed fakes only, with s5 and "
    "the unconditional t measured at the fake date and minute.",
    "11 Comparison: CLOCKWF-1 = the frozen run_machine (primary lag, full book) on the same "
    "inputs; daily correlation over all sessions of the period (flat days included); equal-risk "
    "sum = each daily book divided by its own sd over the period, then added. JSRX-1's correlation "
    "with RXWF-1 is the same statistic against build U's RXWF-1 book.",
    "12 Gross per held event / round trip: over the held cells' test events of the period, mean "
    "of d x s5 x gross per unit divided by the mean unnetted round-trip cost per unit of the same "
    "events (entry + exit + rolls, desk-v1 at USD 3k DV01, tick-v1 for the pack); only the ratio "
    "is written. A risk-weighted version (weights = cell weight) is reported beside it.",
    "13 S1 (report only): R4 cells signed by the release-day move sign(mark D - P_pre) on the same "
    "ZN contract (known at the R4 entry mark), with the RXWF-1 machine and the unconditional-t "
    "rule. S2 (report only): RXWF-1 with an event traded only when |P5 - P_pre| (bp per unit) >= "
    "the median of the clock's previous 24 events with a measured move (fewer than 24: not "
    "traded), in training and test.",
    "14 Seal: every input is cut at 2024-12-31 and the frozen guard raises on a later row; the "
    "run refuses to write if any input reached 2025-01-01. No post-pass read is implemented here.",
)


# ------------------------------------------------------------------ reaction signs (pure)


def shift_slots(slots: Any, k: int) -> Any:
    """Frozen ``Slots`` with every release minute moved by ``k`` minutes (order kept)."""
    return F.Slots(tuple(m + k for m in slots.minutes))


def union_slots(slots: Any, offsets: Sequence[int]) -> Any:
    """Frozen ``Slots`` holding every minute ``T + k`` for T in ``slots`` and k in ``offsets``."""
    return F.Slots(tuple(sorted({m + k for m in slots.minutes for k in offsets})))


def decision_time(d: IntArray, minute: IntArray) -> IntArray:
    """Time code at which s5 and e5 are known: T+5:00 New York of session ``d``."""
    return d * F.DAY + minute + R3_OFFSET


def reaction_sign(pre_t: FloatArray, pre_p5: FloatArray) -> IntArray:
    """Sign of the move from P_pre to P5 (inputs on any common affine price scale); NaN -> 0."""
    diff = pre_p5 - pre_t
    return np.where(np.isfinite(diff), np.sign(np.nan_to_num(diff)), 0.0).astype(np.int64)


def event_values(mat: FloatArray, clock: Any) -> FloatArray:
    """Value of a (slot, session) matrix at each event of ``clock``."""
    return mat[np.clip(clock.slot, 0, None), clock.d]


def permute_within(
    values: IntArray, groups: IntArray, rng: np.random.Generator, eligible: BoolArray | None = None
) -> IntArray:
    """Permute ``values`` within each group (only among ``eligible`` positions; others kept)."""
    out = values.copy()
    ok = np.ones(len(values), dtype=bool) if eligible is None else eligible
    for g in np.unique(groups):
        idx = np.flatnonzero((groups == g) & ok)
        if len(idx) > 1:
            out[idx] = values[rng.permutation(idx)]
    return out


def prior_median_keep(move: FloatArray, k: int = S2_LOOKBACK) -> BoolArray:
    """S2 filter: |move_i| >= median |move| of the previous ``k`` events with a measured move."""
    keep = np.zeros(len(move), dtype=bool)
    known = np.flatnonzero(np.isfinite(move))
    absm = np.abs(move)
    for j, i in enumerate(known):
        if j < k:
            continue
        prev = absm[known[j - k : j]]
        keep[i] = absm[i] >= float(np.median(prev))
    return keep


# ------------------------------------------------------------------ data


def subset_base(base: Any, union: Any, sub: Any) -> Any:
    """A frozen ``Base`` whose pre/post rows are the ``sub`` minutes of a ``union`` load."""
    idx = [union.index[m] for m in sub.minutes]
    return F.make_base(
        base.name,
        r=base.r,
        has_mark=base.has_mark,
        side=base.side,
        roll_unit=base.roll_unit,
        into=base.into,
        after=base.after,
        pre=base.pre[idx],
        post=base.post[idx],
    )


def es_pre_prices(cal: Any, union: Any, end: date) -> FloatArray:
    """ES front price one minute before each union minute (frozen pre query), (slots, n)."""
    rsql = """
        SELECT CAST(session_date AS DATE) AS session_date, CAST(front_id AS BIGINT) AS front_id
        FROM read_parquet($rolls) WHERE root = 'ES' AND front_id IS NOT NULL
            AND CAST(session_date AS DATE) <= $end
    """
    rolls = str(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    with F._connect() as con:
        fr = con.execute(rsql, {"rolls": rolls, "end": end}).df()
    fr["session_date"] = pd.to_datetime(fr["session_date"]).dt.date
    F.guard("rolls:ES", fr["session_date"], end)
    fr = fr.loc[fr["session_date"].isin(cal.pos)]
    need = pd.DataFrame(
        {
            "session_date": pd.to_datetime(fr["session_date"]),
            "instrument_id": fr["front_id"].astype(np.uint32),
        }
    )
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / "root=ES"
    px = F.slot_prices(path, "ts_event", union, end, need)
    return F._slot_matrix(px, "pre_px", cal.pos, cal.n, union)


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    """Frozen inputs (two minute sets) and the reaction matrices, cut at 2024-12-31."""

    cal: Any
    slots0: Any  # release minutes T
    slots5: Any  # T+5 (R3 entry)
    bases0: dict[str, Any]
    bases5: dict[str, Any]
    clocks: dict[str, Any]  # all 21 (CLOCKWF-1)
    footprints: list[tuple[int, int]]
    n_ops: int
    move5: FloatArray  # (slots0, n) ZN P5 - P_pre, bp per unit (long)
    day_move: FloatArray  # (slots0, n) ZN mark D - P_pre, bp per unit (long)
    es_s: IntArray  # (slots0, n) e5


def load_all(cfg: Any) -> Loaded:
    """Calendar, clocks, bases at T and T+5, ZN and ES reaction matrices (frozen loaders)."""
    tm = F.load_treasury_marks(cfg)
    cal = F.make_calendar(sorted(set(tm.loc[tm["root"].eq("ZN"), "session_date"])))
    raw = F.raw_calendars(REPO_ROOT, cfg.data_end)
    slots0 = F.slots_of(raw)
    slots5 = shift_slots(slots0, R3_OFFSET)
    slots6 = shift_slots(slots0, P5_OFFSET)
    union = union_slots(slots0, (0, R3_OFFSET, P5_OFFSET))
    desk = F.desk_cost.load()
    version = F.marks.store.latest_version("rates_1m", DATA_DIR)
    bases_u: dict[str, Any] = {}
    for root in F.TREASURY:
        panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
        intr = F.slot_prices(panel, "ts", union, cfg.data_end)
        side = desk[root].order_cost_bp(F.K_DV01)
        bases_u[root] = F.treasury_base(root, tm, intr, cal, cost_side=side, slots=union)
    bases_u["PACK"] = F.load_pack(cal, cfg, union)
    footprints, n_ops = F.load_footprints(cal, cfg)
    clocks, _ = F.build_clocks(cal, raw, slots0)
    bases0 = {b: subset_base(v, union, slots0) for b, v in bases_u.items()}
    bases5 = {b: subset_base(v, union, slots5) for b, v in bases_u.items()}
    zn6 = subset_base(bases_u["ZN"], union, slots6)
    zn0 = bases0["ZN"]
    move5 = zn6.pre - zn0.pre
    with np.errstate(invalid="ignore"):
        day_move = np.where(zn0.has_mark[None, :], zn0.r[None, :] - zn0.pre, np.nan)
    es = es_pre_prices(cal, union, cfg.data_end)
    i0 = [union.index[m] for m in slots0.minutes]
    i6 = [union.index[m] for m in slots6.minutes]
    es_s = reaction_sign(es[i0], es[i6])
    if max(F.LOADED.values()) > cfg.data_end.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)
    return Loaded(
        cal=cal,
        slots0=slots0,
        slots5=slots5,
        bases0=bases0,
        bases5=bases5,
        clocks=clocks,
        footprints=footprints,
        n_ops=n_ops,
        move5=move5,
        day_move=day_move,
        es_s=es_s,
    )


# ------------------------------------------------------------------ cells


@dataclass(frozen=True, slots=True, kw_only=True)
class RCell:
    """One (clock, window, instrument) with per-event unit gross, cost and validity."""

    clock: str
    window: str
    instrument: str
    sp: Any
    gross: FloatArray
    cost: FloatArray
    valid: BoolArray
    exit_year: IntArray
    entry_year: IntArray
    ops: BoolArray  # event overlaps an OPS-1 footprint

    @property
    def key(self) -> str:
        """Cell label."""
        return f"{self.clock}/{self.window}/{self.instrument}"


def r_spans(clock: Any, window: str, n: int, slots0: Any, slots5: Any) -> Any:
    """R3 = frozen W3 spans at minute T+5 (entry time code T+6); R4 = frozen W4."""
    match window:
        case "R3":
            return F.spans(clock, "W3", n, slots5)
        case "R4":
            return F.spans(clock, "W4", n, slots0)
        case _:
            msg = f"unknown window {window}"
            raise ValueError(msg)


def build_rcells(
    clocks: Mapping[str, Any],
    bases5: Mapping[str, Any],
    cal: Any,
    slots0: Any,
    slots5: Any,
    *,
    footprints: Sequence[tuple[int, int]],
    windows: Sequence[str] = R_WINDOWS,
) -> list[RCell]:
    """Every (clock, window, instrument) cell of the given clocks (frozen leg_stats)."""
    out: list[RCell] = []
    n = cal.n
    for name, clock in clocks.items():
        for w in windows:
            sp = r_spans(clock, w, n, slots0, slots5)
            per_base = {b: F.leg_stats(bases5[b], sp) for b in F.BASES}
            exit_year = cal.year[np.clip(sp.b, 0, n - 1)]
            entry_year = cal.year[np.clip(sp.a, 0, n - 1)]
            ops = F.ops_excluded(sp, footprints) if footprints else np.zeros(len(sp.d), bool)
            for inst, legs in F.INSTRUMENTS.items():
                gross = np.zeros(len(clock.d))
                cost = np.zeros(len(clock.d))
                valid = sp.ok.copy()
                for b, f in legs:
                    g, c, v = per_base[b]
                    gross = gross + f * np.nan_to_num(g)
                    cost = cost + abs(f) * np.nan_to_num(c)
                    valid = valid & v
                out.append(
                    RCell(
                        clock=name,
                        window=w,
                        instrument=inst,
                        sp=sp,
                        gross=gross,
                        cost=cost,
                        valid=valid,
                        exit_year=exit_year,
                        entry_year=entry_year,
                        ops=ops,
                    )
                )
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Spec:
    """A cell with its per-event position sign (0 = flat); ``label`` names it in the output."""

    cell: RCell
    label: str
    pos: IntArray


@dataclass(frozen=True, slots=True, kw_only=True)
class Train:
    """Training statistics of one spec for one test year."""

    k: int
    sign: int
    t: float
    sd: float
    agree: bool


def train_stats(spec: Spec, year: int) -> Train:
    """Frozen ``train_screen`` on the spec's valid, non-flat events that exit before ``year``."""
    c = spec.cell
    m = c.valid & (spec.pos != 0) & (c.exit_year < year)
    k = int(m.sum())
    if k < F.MIN_TRAIN:
        return Train(k=k, sign=1, t=math.nan, sd=math.nan, agree=False)
    sign, t, sd, agree = F.train_screen(spec.pos[m] * c.gross[m], c.cost[m], F.PRIMARY_LAG)
    return Train(k=k, sign=sign, t=float(t), sd=float(sd), agree=bool(agree))


type TTable = dict[tuple[str, int], float]


def t_table(specs: Sequence[Spec], years: Sequence[int]) -> TTable:
    """Training t of every spec and year keyed by (cell key, year) (NaN when n < 30)."""
    out: TTable = {}
    for s in specs:
        for y in years:
            m = s.cell.valid & (s.pos != 0) & (s.cell.exit_year < y)
            k = int(m.sum())
            if k < 10:
                out[s.cell.key, y] = math.nan
                continue
            _, t, _, _ = F.train_screen(s.pos[m] * s.cell.gross[m], s.cell.cost[m], F.PRIMARY_LAG)
            out[s.cell.key, y] = float(t)
    return out


def unconditional_specs(cells: Sequence[RCell]) -> list[Spec]:
    """Every cell held unconditionally (position +1 on every event)."""
    return [Spec(cell=c, label=c.key, pos=np.ones(len(c.valid), dtype=np.int64)) for c in cells]


@dataclass(frozen=True, slots=True, kw_only=True)
class HeldR:
    """A held spec in one test year: the frozen ``Held`` (sized) and the spec."""

    held: Any
    spec: Spec


def _beats(t: float, key: str, year: int, tables: Sequence[TTable]) -> bool:
    for tab in tables:
        ref = tab.get((key, year), math.nan)
        if math.isfinite(ref) and not t > ref:
            return False
    return True


def select(
    specs: Sequence[Spec],
    years: Sequence[int],
    beats: Sequence[TTable],
) -> tuple[dict[int, list[HeldR]], TTable]:
    """Per year and clock, the eligible spec with the highest training t; sized (frozen)."""
    held: dict[int, list[HeldR]] = {}
    table: TTable = {}
    for y in years:
        best: dict[str, tuple[Train, Spec]] = {}
        for s in specs:
            tr = train_stats(s, y)
            table[s.label, y] = tr.t
            ok = (
                tr.k >= F.MIN_TRAIN
                and math.isfinite(tr.t)
                and tr.t >= F.T_MIN
                and tr.agree
                and tr.sd > 0
                and _beats(tr.t, s.cell.key, y, beats)
            )
            if not ok:
                continue
            prev = best.get(s.cell.clock)
            if prev is not None and prev[0].t >= tr.t:
                continue
            best[s.cell.clock] = (tr, s)
        raw: list[tuple[Any, Spec]] = []
        for clock in F.CLOCKS:
            if clock not in best:
                continue
            tr, s = best[clock]
            c = s.cell
            test = c.valid & (s.pos != 0) & (c.entry_year == y)
            if c.instrument != "PACK":
                test = test & ~c.ops
            conc = max(F.max_concurrency(c.sp.entry_t[test], c.sp.exit_t[test]), 1)
            fc = F.Cell(
                clock=c.clock,
                window=c.window,
                instrument=c.instrument,
                sp=c.sp,
                gross=c.gross,
                cost=c.cost,
                valid=c.valid,
            )
            h = F.Held(
                cell=fc,
                year=y,
                sign=tr.sign,
                t=tr.t,
                n_train=tr.k,
                sd=tr.sd,
                conc=conc,
                weight=math.nan,
                test=test,
            )
            raw.append((h, s))
        sized = F.size_year([h for h, _ in raw])
        held[y] = [HeldR(held=h, spec=s) for h, (_, s) in zip(sized, raw, strict=True)]
    return held, table


# ------------------------------------------------------------------ book


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Held specs, netted daily book and per-event figures of the traded events."""

    held: dict[int, list[HeldR]]
    table: TTable
    net: FloatArray
    gross: FloatArray
    cost: FloatArray
    ev_year: IntArray
    ev_gross: FloatArray  # d x s5 x gross per unit
    ev_cost: FloatArray  # unnetted round trip per unit
    ev_weight: FloatArray


def book_legs(held: Sequence[HeldR]) -> Any:
    """Frozen ``LegEvents`` of every held spec's test events, size = d x s x weight x leg."""
    names = ("base", "kind", "a", "b", "d", "slot", "size")
    parts: dict[str, list[npt.NDArray[Any]]] = {k: [] for k in names}
    for hr in held:
        h, sp = hr.held, hr.spec.cell.sp
        m = h.test
        k = int(m.sum())
        if k == 0:
            continue
        pos = hr.spec.pos[m].astype(float)
        for leg, f in F.INSTRUMENTS[hr.spec.cell.instrument]:
            parts["base"].append(np.full(k, F.BASE_INDEX[leg], dtype=np.int64))
            parts["kind"].append(np.full(k, sp.kind, dtype=np.int64))
            parts["a"].append(sp.a[m])
            parts["b"].append(sp.b[m])
            parts["d"].append(sp.d[m])
            parts["slot"].append(sp.slot[m])
            parts["size"].append(h.sign * h.weight * f * pos)
    if not parts["base"]:
        ei, ef = np.zeros(0, dtype=np.int64), np.zeros(0)
        return F.LegEvents(base=ei, kind=ei, a=ei, b=ei, d=ei, slot=ei, size=ef)
    return F.LegEvents(**{k: np.concatenate(v) for k, v in parts.items()})


def run_book(
    specs: Sequence[Spec],
    beats: Sequence[TTable],
    *,
    bases5: Mapping[str, Any],
    cal: Any,
    slots5: Any,
    years: Sequence[int] = TEST_YEARS,
) -> Book:
    """Walk-forward selection, sizing and the netted daily book (frozen ledger)."""
    held, table = select(specs, years, beats)
    every = [h for hs in held.values() for h in hs]
    gross, cost = F.ledger([bases5[b] for b in F.BASES], book_legs(every), cal.n, slots5)
    ey: list[IntArray] = []
    eg: list[FloatArray] = []
    ec: list[FloatArray] = []
    ew: list[FloatArray] = []
    for hr in every:
        m = hr.held.test
        c = hr.spec.cell
        ey.append(c.entry_year[m])
        eg.append(hr.held.sign * hr.spec.pos[m] * c.gross[m])
        ec.append(c.cost[m])
        ew.append(np.full(int(m.sum()), hr.held.weight))
    return Book(
        held=held,
        table=table,
        net=gross - cost,
        gross=gross,
        cost=cost,
        ev_year=np.concatenate(ey) if ey else np.zeros(0, dtype=np.int64),
        ev_gross=np.concatenate(eg) if eg else np.zeros(0),
        ev_cost=np.concatenate(ec) if ec else np.zeros(0),
        ev_weight=np.concatenate(ew) if ew else np.zeros(0),
    )


# ------------------------------------------------------------------ signs per clock


def clock_signs(ld: Loaded, clocks: Mapping[str, Any]) -> dict[str, dict[str, Any]]:
    """Per clock: s5, e5, class c, |move| and the release-day sign at each event."""
    out: dict[str, dict[str, Any]] = {}
    for name, clk in clocks.items():
        mv = event_values(ld.move5, clk)
        s5 = np.where(np.isfinite(mv), np.sign(np.nan_to_num(mv)), 0).astype(np.int64)
        e5 = event_values(ld.es_s.astype(float), clk).astype(np.int64)
        dm = event_values(ld.day_move, clk)
        s1 = np.where(np.isfinite(dm), np.sign(np.nan_to_num(dm)), 0).astype(np.int64)
        out[name] = {
            "s5": s5,
            "e5": e5,
            "c": s5 * e5,
            "move": mv,
            "s1": s1,
            "year": ld.cal.year[clk.d],
        }
    return out


def rx_specs(cells: Sequence[RCell], s5: Mapping[str, IntArray]) -> list[Spec]:
    """RXWF-1 specs: position = s5 of the cell's clock."""
    return [Spec(cell=c, label=c.key, pos=s5[c.clock]) for c in cells]


def js_specs(
    cells: Sequence[RCell], s5: Mapping[str, IntArray], cls: Mapping[str, IntArray]
) -> list[Spec]:
    """JSRX-1 specs: per class k, position = s5 on events with c = k, flat otherwise."""
    out: list[Spec] = []
    for k in CLASSES:
        tag = "c+1" if k > 0 else "c-1"
        for c in cells:
            if c.clock not in DATA_CLOCKS:
                continue
            pos = np.where(cls[c.clock] == k, s5[c.clock], 0).astype(np.int64)
            label = f"{c.clock}/{tag}/{c.window}/{c.instrument}"
            out.append(Spec(cell=c, label=label, pos=pos))
    return out


# ------------------------------------------------------------------ outputs


def _round(x: float, k: int = 4) -> float:
    return round(float(x), k) if math.isfinite(x) else 0.0


def _pct(values: FloatArray, x: float) -> float:
    return float(100.0 * ((values < x).mean() + 0.5 * (values == x).mean()))


def combined(a: FloatArray, b: FloatArray) -> FloatArray:
    """Equal-risk sum of two daily books (each divided by its own sd over the same sessions)."""
    sa, sb = float(a.std(ddof=1)), float(b.std(ddof=1))
    return (a / sa if sa > 0 else 0.0 * a) + (b / sb if sb > 0 else 0.0 * b)


def gross_rt(bk: Book, years: Sequence[int]) -> dict[str, Any]:
    """Mean gross per held event over the mean round trip (ratio only), plain and risk-weighted."""
    m = np.isin(bk.ev_year, list(years))
    n = int(m.sum())
    if n == 0 or float(bk.ev_cost[m].mean()) <= 0:
        return {"events": n, "gross_over_rt": 0.0, "gross_over_rt_risk_weighted": 0.0}
    w = bk.ev_weight[m]
    return {
        "events": n,
        "gross_over_rt": _round(float(bk.ev_gross[m].mean() / bk.ev_cost[m].mean()), 3),
        "gross_over_rt_risk_weighted": _round(
            float((w * bk.ev_gross[m]).sum() / (w * bk.ev_cost[m]).sum()), 3
        ),
        "share_events_gross_positive": _round(float((bk.ev_gross[m] > 0).mean()), 3),
    }


def period_block(bk: Book, cal: Any, clock: FloatArray, rx: FloatArray | None) -> dict[str, Any]:
    """Statistics, gross/RT and comparisons of a book for every reported period."""
    out: dict[str, Any] = {}
    for p, ys in PERIODS.items():
        st = F.period_stats(bk.net, cal, ys)
        sel = np.isin(cal.year, list(ys))
        x, c = bk.net[sel], clock[sel]
        both = combined(x, c)
        g = float(bk.gross[sel].sum())
        st["gross_mean_daily_bp"] = _round(float(bk.gross[sel].mean()), 5)
        st["cost_share_of_gross"] = _round(float(bk.cost[sel].sum()) / abs(g) if g else 0.0)
        st["sessions_with_position"] = int((bk.gross[sel] != 0).sum())
        st["net_bp_by_year"] = {str(y): _round(float(bk.net[cal.year == y].sum()), 2) for y in ys}
        st["gross_per_event"] = gross_rt(bk, ys)
        st["clockwf1_sharpe"] = _round(F.sharpe(c))
        st["daily_corr_clockwf1"] = _round(float(np.corrcoef(x, c)[0, 1])) if x.std() > 0 else 0.0
        st["equal_risk_sum_clockwf1_sharpe"] = _round(F.sharpe(both))
        st["equal_risk_sum_clockwf1_nw_t_lag10"] = _round(F.newey_west_t(both, F.BOOK_NW_LAG))
        if rx is not None:
            r = rx[sel]
            ok = x.std() > 0 and r.std() > 0
            st["daily_corr_rxwf1"] = _round(float(np.corrcoef(x, r)[0, 1])) if ok else 0.0
        out[p] = st
    return out


def years_table(bk: Book, cal: Any) -> dict[str, Any]:
    """Per test year: Sharpe, summed net, held cells."""
    out: dict[str, Any] = {}
    for y in TEST_YEARS:
        hs = bk.held[y]
        out[str(y)] = {
            "sharpe": _round(F.sharpe(bk.net[cal.year == y]), 3),
            "net_bp": _round(float(bk.net[cal.year == y].sum()), 2),
            "n_cells": len(hs),
            "cells_held": [
                {
                    "cell": h.spec.label,
                    "d": "follow" if h.held.sign > 0 else "fade",
                    "train_t": _round(h.held.t, 3),
                    "train_n": h.held.n_train,
                    "relative_weight": _round(h.held.weight),
                    "test_events": int(h.held.test.sum()),
                }
                for h in hs
            ],
        }
    return out


def held_counts(bk: Book, years: Sequence[int]) -> dict[str, Any]:
    """Cell-years, windows, instruments and follow/fade of the held cells over ``years``."""
    hs = [h for y in years for h in bk.held[y]]
    return {
        "cell_years": len(hs),
        "held_per_year": {str(y): len(bk.held[y]) for y in years},
        "cells": dict(
            Counter(
                f"{h.spec.label}/{'follow' if h.held.sign > 0 else 'fade'}" for h in hs
            ).most_common(20)
        ),
        "clocks": dict(Counter(h.spec.cell.clock for h in hs).most_common()),
        "windows": dict(Counter(h.spec.cell.window for h in hs).most_common()),
        "instruments": dict(Counter(h.spec.cell.instrument for h in hs).most_common()),
        "follow": sum(h.held.sign > 0 for h in hs),
        "fade": sum(h.held.sign < 0 for h in hs),
    }


def placebo_block(real: FloatArray, sharpes: Mapping[str, list[float]], cal: Any) -> dict[str, Any]:
    """Percentile of the real Sharpe among placebo Sharpes, per placebo period."""
    out: dict[str, Any] = {}
    for p, v in sharpes.items():
        if not v:
            continue
        arr = np.array(v)
        x = F.sharpe(real[np.isin(cal.year, list(PERIODS[p]))])
        out[p] = {
            "n": len(arr),
            "percentile": _round(_pct(arr, x), 2),
            "p50": _round(float(np.percentile(arr, 50))),
            "p95": _round(float(np.percentile(arr, 95))),
            "p99": _round(float(np.percentile(arr, 99))),
        }
    return out


def gates_of(per: Mapping[str, Any], placebo: Mapping[str, Any], *, js: bool) -> dict[str, bool]:
    """Pass gates of the decision period (card 1; card 2 adds the RXWF-1 correlation)."""
    d = per[DECISION]
    g = {
        "sharpe_ge_0.7": d["sharpe"] >= F.PASS_SHARPE,
        "nw_t_lag10_ge_2": d["nw_t_lag10"] >= F.PASS_T,
        "years_positive_ge_4_of_6": d["years_positive"] >= F.PASS_YEARS,
        "above_permutation_p95": DECISION in placebo
        and placebo[DECISION]["percentile"] > F.PASS_PLACEBO_PCT,
        "corr_clockwf1_lt_0.3": d["daily_corr_clockwf1"] < PASS_CORR_CLOCK,
        "equal_risk_sum_above_clockwf1": d["equal_risk_sum_clockwf1_sharpe"] > d["clockwf1_sharpe"],
        "gross_per_event_ge_3x_rt": d["gross_per_event"]["gross_over_rt"] >= PASS_GROSS_RT,
    }
    if js:
        g["corr_rxwf1_lt_0.5"] = d["daily_corr_rxwf1"] < PASS_CORR_RX
    return g


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def event_counts(sg: Mapping[str, Mapping[str, Any]]) -> dict[str, Any]:
    """Events, s5 and class balance per clock (signs only; no return)."""
    out: dict[str, Any] = {}
    for name, v in sg.items():
        y = v["year"]
        out[name] = {
            "events": len(y),
            "events_2010_2018": int((y <= 2018).sum()),
            "events_2019_2024": int((y >= 2019).sum()),
            "s5_up": int((v["s5"] > 0).sum()),
            "s5_down": int((v["s5"] < 0).sum()),
            "s5_zero_or_missing": int((v["s5"] == 0).sum()),
            "class_same_direction": int((v["c"] > 0).sum()),
            "class_opposite": int((v["c"] < 0).sum()),
            "class_unclassified": int((v["c"] == 0).sum()),
        }
    return out


# ------------------------------------------------------------------ the run


def run(n_placebo: int = N_PLACEBO, n_fake: int = N_PLACEBO) -> dict[str, Any]:
    """Both cards, comparison books, secondaries and placebos (sealed run); writes the outputs."""
    if F.code_hash() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    cfg = F.make_config(TEST_YEARS, post_pass=False)
    ld = load_all(cfg)
    cal = ld.cal

    clock_net = F.run_machine(
        ld.clocks,
        ld.bases0,
        cal,
        slots=ld.slots0,
        years=TEST_YEARS,
        lag=F.PRIMARY_LAG,
        footprints=ld.footprints,
        books={"full": frozenset()},
    ).net["full"]
    clock_dec = F.sharpe(clock_net[np.isin(cal.year, list(PERIODS[DECISION]))])
    if abs(clock_dec - CLOCKWF1_DECISION_SHARPE) > 5e-5:
        msg = f"CLOCKWF-1 not reproduced: {clock_dec:.5f}"
        raise RuntimeError(msg)

    timed = {c: ld.clocks[c] for c in TIMED}
    cells = build_rcells(timed, ld.bases5, cal, ld.slots0, ld.slots5, footprints=ld.footprints)
    sg = clock_signs(ld, timed)
    s5 = {c: v["s5"] for c, v in sg.items()}
    cls = {c: v["c"] for c, v in sg.items()}
    groups = {c: v["year"] for c, v in sg.items()}
    common = {"bases5": ld.bases5, "cal": cal, "slots5": ld.slots5}

    uncond = t_table(unconditional_specs(cells), TEST_YEARS)
    rx = run_book(rx_specs(cells, s5), [uncond], **common)
    js = run_book(js_specs(cells, s5, cls), [uncond, rx.table], **common)

    # secondaries (report only)
    r4 = [c for c in cells if c.window == "R4"]
    s1 = run_book(rx_specs(r4, {c: v["s1"] for c, v in sg.items()}), [uncond], **common)
    s2_pos = {c: np.where(prior_median_keep(v["move"]), v["s5"], 0) for c, v in sg.items()}
    s2 = run_book(rx_specs(cells, s2_pos), [uncond], **common)

    # primary placebos
    pl_rx: dict[str, list[float]] = {p: [] for p in PLACEBO_PERIODS}
    pl_js: dict[str, list[float]] = {p: [] for p in PLACEBO_PERIODS}
    for k in range(n_placebo):
        rng = np.random.default_rng((SEED, STREAM_RX, k))
        fake = {c: permute_within(s5[c], groups[c], rng) for c in TIMED}
        m = run_book(rx_specs(cells, fake), [uncond], **common)
        rng_j = np.random.default_rng((SEED, STREAM_JS, k))
        fcls = {c: permute_within(cls[c], groups[c], rng_j, s5[c] != 0) for c in TIMED}
        mj = run_book(js_specs(cells, s5, fcls), [uncond, rx.table], **common)
        for p in PLACEBO_PERIODS:
            sel = np.isin(cal.year, list(PERIODS[p]))
            pl_rx[p].append(F.sharpe(m.net[sel]))
            pl_js[p].append(F.sharpe(mj.net[sel]))
        if (k + 1) % 25 == 0:
            print(f"permutation placebo {k + 1}/{n_placebo}", file=sys.stderr)

    # secondary placebo: CLOCKWF-1's fake calendars, s5 measured at the fake time
    pl_fake: dict[str, list[float]] = {p: [] for p in PLACEBO_PERIODS}
    for k in range(n_fake):
        fake_clocks, _ = F.placebo_clocks(ld.clocks, cal, np.random.default_rng(F.SEED + k))
        ft = {c: fake_clocks[c] for c in TIMED}
        fcells = build_rcells(ft, ld.bases5, cal, ld.slots0, ld.slots5, footprints=ld.footprints)
        fsg = clock_signs(ld, ft)
        fun = t_table(unconditional_specs(fcells), TEST_YEARS)
        m = run_book(rx_specs(fcells, {c: v["s5"] for c, v in fsg.items()}), [fun], **common)
        for p in PLACEBO_PERIODS:
            pl_fake[p].append(F.sharpe(m.net[np.isin(cal.year, list(PERIODS[p]))]))
        if (k + 1) % 25 == 0:
            print(f"fake-calendar placebo {k + 1}/{n_fake}", file=sys.stderr)

    if max(F.LOADED.values()) > SEAL_END.isoformat():
        msg = f"seal breached: {max(F.LOADED.values())}"
        raise F.SealError(msg)

    rx_per = period_block(rx, cal, clock_net, None)
    js_per = period_block(js, cal, clock_net, rx.net)
    rx_pl = placebo_block(rx.net, pl_rx, cal)
    js_pl = placebo_block(js.net, pl_js, cal)
    rx_g = gates_of(rx_per, rx_pl, js=False)
    js_g = gates_of(js_per, js_pl, js=True)
    clock_per = {p: F.period_stats(clock_net, cal, ys) for p, ys in PERIODS.items()}

    def card(bk: Book, per: Mapping[str, Any], pl: Mapping[str, Any]) -> dict[str, Any]:
        return {
            "periods": per,
            "placebo_permutation": pl,
            "years": years_table(bk, cal),
            "held_2013_2024": held_counts(bk, TEST_YEARS),
            "held_2019_2024": held_counts(bk, PERIODS[DECISION]),
        }

    results: dict[str, Any] = {
        "cards": ["RXWF-1", "JSRX-1"],
        "build": BUILD,
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_machine_sha256": FROZEN_SHA,
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(TEST_YEARS),
            "decision": DECISION,
            "data_end": cfg.data_end.isoformat(),
            "r3_entry_minute_offset": R3_OFFSET,
            "p5_query_minute_offset": P5_OFFSET,
            "training_t_min": F.T_MIN,
            "training_nw_lag": "auto floor(4 (n/100)^(2/9))",
            "min_training_events": F.MIN_TRAIN,
            "book_nw_lag": F.BOOK_NW_LAG,
            "n_placebo_permutation": n_placebo,
            "n_placebo_fake_calendar": n_fake,
            "placebo_seed": SEED,
            "s2_lookback_events": S2_LOOKBACK,
        },
        "seal": {
            "latest_date_loaded": max(F.LOADED.values()),
            "per_input": dict(F.LOADED),
            "last_readable": SEAL_END.isoformat(),
        },
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "release_minutes": list(ld.slots0.minutes),
            "ops1_operations": ld.n_ops,
            "cells_rxwf1": len(rx_specs(cells, s5)),
            "cells_jsrx1": len(js_specs(cells, s5, cls)),
        },
        "event_counts": event_counts(sg),
        "clockwf1_reproduced": {
            "sharpe_2019_2024": _round(clock_dec, 4),
            "frozen_recorded": CLOCKWF1_DECISION_SHARPE,
            "periods": clock_per,
        },
        "RXWF-1": {
            **card(rx, rx_per, rx_pl),
            "placebo_fake_calendar_secondary": placebo_block(rx.net, pl_fake, cal),
            "gates": rx_g,
            "pass_this_build": all(rx_g.values()),
        },
        "JSRX-1": {
            **card(js, js_per, js_pl),
            "gates": js_g,
            "pass_this_build": all(js_g.values()),
        },
        "secondaries": {
            "S1_r4_signed_by_release_day_move": card(
                s1, period_block(s1, cal, clock_net, rx.net), {}
            ),
            "S2_reaction_size_filter": card(s2, period_block(s2, cal, clock_net, rx.net), {}),
        },
        "verdict": {
            "RXWF-1": "pass (this build)" if all(rx_g.values()) else "fail",
            "JSRX-1": "pass (this build)" if all(js_g.values()) else "fail",
            "both_builds_agree": "pending reconciliation with build V",
        },
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    write_trials(results)
    return results


# ------------------------------------------------------------------ trials

SAMPLE_OF: Final = {
    "2013-2018": "development",
    "2019-2022": "validation",
    "2023-2024": "recent",
    "2019-2024": "validation",
}


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only)."""
    rows: list[dict[str, Any]] = []
    blocks = {
        "RXWF-1/H1/b52u": (res["RXWF-1"], "RXWF-1"),
        "JSRX-1/H1/b52u": (res["JSRX-1"], "JSRX-1"),
        "RXWF-1/S1/b52u": (res["secondaries"]["S1_r4_signed_by_release_day_move"], None),
        "RXWF-1/S2/b52u": (res["secondaries"]["S2_reaction_size_filter"], None),
    }
    for cid, (blk, card) in blocks.items():
        for p, sample in SAMPLE_OF.items():
            st = blk["periods"][p]
            suffix = "_2019_2024" if p == DECISION else ""
            note = (
                f"L0 batch 52 build U (Claude), {cid.split('/')[0]}; period {p}"
                f"{' (validation + recent, decision)' if p == DECISION else ''}; "
                "rulings in L0/claude/b52u/REPORT.md"
            )
            metrics: list[tuple[str, float, str]] = [
                ("sharpe", st["sharpe"], "ratio"),
                ("nw_t_lag10", st["nw_t_lag10"], "t"),
                ("mean_bp_per_session", st["mean_daily_net_bp"], "bp"),
                ("years_positive", st["years_positive"], "count"),
                ("gross_mean_bp_per_session", st["gross_mean_daily_bp"], "bp"),
                ("gross_over_rt_per_event", st["gross_per_event"]["gross_over_rt"], "ratio"),
                ("corr_clockwf1_daily", st["daily_corr_clockwf1"], "ratio"),
                ("equal_risk_sum_clockwf1_sharpe", st["equal_risk_sum_clockwf1_sharpe"], "ratio"),
            ]
            if "daily_corr_rxwf1" in st and card == "JSRX-1":
                metrics.append(("corr_rxwf1_daily", st["daily_corr_rxwf1"], "ratio"))
            pl = blk.get("placebo_permutation", {})
            if p in pl:
                metrics.append(("placebo_percentile", pl[p]["percentile"], "pct"))
            if p == DECISION and card is not None:
                metrics.append(("l0_pass", float(res[card]["pass_this_build"]), "bool"))
            for metric, value, unit in metrics:
                v = float(value)
                if not math.isfinite(v):
                    msg = f"non-finite trial value {metric}"
                    raise ValueError(msg)
                rows.append(
                    {
                        "candidate_id": cid,
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": metric + suffix,
                        "value": v,
                        "unit": unit,
                        "n_obs": int(st["sessions"]),
                        "cost_id": COST_ID,
                        "code": res["code_sha256"],
                        "status": "ok",
                        "note": note,
                    }
                )
    return rows


def write_trials(res: Mapping[str, Any]) -> None:
    """Write ``trials.jsonl`` (each row validated by ``ustalpha.decisions.validate_trial``)."""
    from ustalpha.decisions import validate_trial  # noqa: PLC0415

    rows = trial_rows(res)
    for r in rows:
        problems = validate_trial(r)
        if problems:
            msg = f"invalid trial {r['candidate_id']} {r['metric']}: {problems}"
            raise ValueError(msg)
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo`` and ``--fake`` (runs of each placebo, default 200)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    ap.add_argument("--fake", type=int, default=N_PLACEBO)
    args = ap.parse_args(argv)
    res = run(args.placebo, args.fake)
    show = {
        "verdict": res["verdict"],
        "RXWF-1": {"gates": res["RXWF-1"]["gates"], "decision": res["RXWF-1"]["periods"][DECISION]},
        "JSRX-1": {"gates": res["JSRX-1"]["gates"], "decision": res["JSRX-1"]["periods"][DECISION]},
        "latest_date_loaded": res["seal"]["latest_date_loaded"],
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
