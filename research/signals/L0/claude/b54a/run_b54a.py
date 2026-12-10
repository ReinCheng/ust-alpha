"""ETFWF-1 build A: the frozen CLOCKWF-1 machine on Treasury ETF flow clocks (batch 54).

Binding text: card ETFWF-1 of ``research/signals/L0/batch_2026-12-10_b54_etfecb.md``; the numbered
rulings are ``RULINGS`` below. The frozen machine ``research/signals/L0/claude/b42_recon/
clockwf1_frozen.py`` (sha checked) supplies the calendar, the 12 instruments (marks, DV01 units,
desk-v1 / tick-v1 costs), the event validity and per-event cost rule (``leg_stats``), the training
statistic (``train_screen``), equal-risk sizing (``size_year``), the OPS-1 footprint, the netted
ledger (``ledger``), the statistics and the seal guard. The RULEWF-1 build O script
(``claude/b51o/run_b51o.py``, sha checked) supplies the overlapping-event averaging
(``averaged_positions``), the one-session ledger pieces (``book_legs``) and the equal-risk sum.
New here: the ETF flow series, the six flow clocks, windows V1-V3, the per-segment circular-shift
placebo and the report rows. Run from the repo root::

    uv run --locked python research/signals/L0/claude/b54a/run_b54a.py

Nothing dated 2025-01-01 or later is read (every input is cut and guarded at 2024-12-31). Writes
``results.json`` and ``trials.jsonl``: aggregates only (no ETF value, no price level, no trade
ledger, no cost parameter; the gross edge is written only as a multiple of the round trip).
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

from ustalpha.config import DATA_DIR

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type DayArray = npt.NDArray[np.datetime64]

HERE: Final = Path(__file__).resolve().parent
L0_CLAUDE: Final = HERE.parent
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
B51O_PATH: Final = L0_CLAUDE / "b51o" / "run_b51o.py"
B51O_SHA: Final = "aae87e95d5e824d0d7b0a78c10c996791ea73d2542c91e35017f423a9403f6cb"


def _load_module(name: str, path: Path, sha: str) -> ModuleType:
    if hashlib.sha256(path.read_bytes()).hexdigest() != sha:
        msg = f"{path.name} changed (sha256 mismatch)"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R: Final = _load_module("run_b51o_for_b54a", B51O_PATH, B51O_SHA)
F: Final = R.F  # the frozen CLOCKWF-1 machine (one instance; its sha is checked in run())

CARD: Final = "ETFWF-1"
BUILD: Final = "b54a"
RUN_ID: Final = "claude-r0-20261210"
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
SAMPLE_OF: Final = {"2013-2018": "development", "2019-2022": "validation", "2023-2024": "recent"}
ETF_PATH: Final = DATA_DIR / "derived" / "etf_shares" / "v1" / "etf_shares.parquet"

# fund -> (segment, fixed duration D_f in years, family); card ETFWF-1 "Flow" and "Segments"
FUNDS: Final[dict[str, tuple[str, float, str]]] = {
    "TLT": ("LONG", 17.0, "ishares"),
    "TLH": ("LONG", 11.5, "ishares"),
    "SPTL": ("LONG", 16.0, "spdr"),
    "TBT": ("LONG", -34.0, "proshares"),
    "IEF": ("MID", 7.5, "ishares"),
    "IEI": ("MID", 4.5, "ishares"),
    "GOVT": ("MID", 6.0, "ishares"),
    "SPTI": ("MID", 5.0, "spdr"),
    "SHY": ("SHORT", 1.9, "ishares"),
    "SPTS": ("SHORT", 1.9, "spdr"),
    "SHV": ("SHORT", 0.3, "ishares"),
    "SGOV": ("SHORT", 0.1, "ishares"),
}
SEGMENTS: Final = ("LONG", "MID", "SHORT")
CLOCK_NAMES: Final = tuple(f"{s}_{seg}" for seg in SEGMENTS for s in ("IN", "OUT"))
WINDOWS: Final[dict[str, int]] = {"V1": 1, "V2": 3, "V3": 5}  # exit = mark D + k
INSTRUMENT_NAMES: Final = tuple(F.INSTRUMENTS)
JOIN_OBS: Final = 250
SD_WINDOW: Final = 250
THRESHOLD: Final = 1.5
R2_THRESHOLDS: Final = (1.0, 2.0)
N_PLACEBO: Final = 200
SEED: Final = 20261254
PLACEBO_MIN_SHIFT: Final = 250
PASS_CORR: Final = 0.3
PASS_GROSS_RT: Final = 3.0
R1_LOOKBACK: Final = 5

RULINGS: Final = (
    "1 Data: data/derived/etf_shares/v1/etf_shares.parquet, the 12 carded funds (TIP excluded), "
    "rows dated <= 2024-12-31 only (cut before any computation and guarded). A fund's dated "
    "observations are its rows with a non-null shares_out_split_adj (the qa_flag nulls, including "
    "weekend and off-calendar rows without shares, are missing). Rows that carry shares on a "
    "weekend or an off-calendar date are kept as observations (the card says 'dated').",
    "2 Flow: dDV01_f,t = (S_t - S_prev) x NAV_prev x D_f x 1e-4 with S = shares_out_split_adj, "
    "prev = the fund's previous observation (so a missing date contributes 0 and the next "
    "difference spans the gap). NAV is put on the split-adjusted share basis (nav / "
    "split_factor_to_current): the file's NAV is not split-adjusted (it halves at the SPTL 2017 "
    "and SPTI 2019 2-for-1 splits), and the product must be USD per bp. A previous NAV that is "
    "null gives flow 0.",
    "3 Join: a fund's flow enters its segment's F_t from the first date on which it has at least "
    "250 earlier observations (the card's 'join when they have 250 observations', applied to every "
    "fund alike; for the iShares 2007 funds this is early 2008, as the card says).",
    "4 Segment series: F_t = sum of the joined funds' flows on the segment's date grid (every date "
    "on which any of its four funds has an observation), from the first date with a joined fund. "
    "z_t = F_t / sd(F over the previous 250 grid observations, ending at t-1; ddof 1), not "
    "demeaned (the card's formula); undefined before 250 prior observations or when that sd is 0. "
    "IN_seg fires when z_t >= threshold, OUT_seg when z_t <= -threshold.",
    "5 Event day: D = the first master session (frozen calendar: days with a ZN 15:00 mark) "
    "strictly after the date t. Several dates t mapping to one D give one event (the frozen "
    "clock_from_dates keeps a session once). An event whose D is beyond the loaded sessions is "
    "dropped.",
    "6 Windows: V1 mark D to mark D+1, V2 mark D to mark D+3, V3 mark D to mark D+5 (master "
    "sessions; frozen KIND_MM spans and leg_stats validity: marks at both ends, no unknown return "
    "inside, exit inside the data). 6 clocks x 3 windows x 12 instruments = 216 cells.",
    "7 Training statistic (card: 'CLOCKWF-1 unchanged'): per event, the frozen train_screen on "
    "the event's unit gross and its standalone cost (entry + exit + roll; desk-v1 at USD 3k DV01, "
    "tick-v1 for the pack): direction = sign of the training mean gross, NW t of the directional "
    "net with the automatic lag floor(4 (n/100)^(2/9)) >= 2.5, net mean > 0 in both halves (first "
    "floor(n/2) events, rest), >= 30 events. Training for test year Y = valid events whose exit "
    "session is before 1 January Y; per clock the eligible cell with the highest t is held. The "
    "card does not say 'daily P&L' (RULEWF-1's scout did), so the per-event statistic stands.",
    "8 Averaging and size: overlapping events of one held cell are averaged (RULEWF-1): after each "
    "mark the cell holds sign x weight x (mean over open test events of 1), i.e. one unit while "
    "any event is open. Frozen size_year with c = 1 (the averaged position never exceeds one "
    "unit): weight = r_Y / sd, sd = training sd of the per-event net, r_Y = min over held cells "
    "of sd. Equal risk, one scale a year.",
    "9 Book: test year Y trades the valid events whose entry session is in Y, outside the OPS-1 "
    "footprint for Treasury legs (frozen ruling 9); the averaged path is fed to the frozen ledger "
    "as one-session pieces so same-contract orders at one minute net across cells before cost and "
    "rolls are charged. Daily net on every session (flat = 0), Sharpe x sqrt(252), NW t lag 10, a "
    "year is positive when its summed net > 0. Test years 2013-2024; decision 2019-2024.",
    "10 Placebo: 200 runs (seed 20261254 + k); in each, each segment's z series is shifted "
    "circularly over its defined span (first defined z to 2024-12-31) by its own offset drawn "
    "uniformly from [250, span - 250] observations, in the order LONG, MID, SHORT; dates, "
    "thresholds, clocks and machine unchanged. Percentile = share of placebo Sharpes below the "
    "real one (ties half); pass = percentile > 95 (frozen convention).",
    "11 Comparison: CLOCKWF-1 = the frozen run_machine on the same inputs (primary lag, full book, "
    "test years 2013-2024), recomputed here; its 2019-2024 Sharpe must equal 1.0405. Daily "
    "Pearson correlation on every 2019-2024 session (flat days included). Equal-risk sum = each "
    "daily book divided by its own sd over the period (b51o combined()).",
    "12 Gross per held event: over the test events of the held cells in the period, mean of sign x "
    "unit gross divided by the mean round trip of the same events (entry + exit orders of every "
    "leg, desk-v1 at USD 3k DV01, tick-v1 for the pack; rolls excluded). Only the ratio is "
    "written.",
    "13 R1: Pearson correlation of each segment's F_t (and z_t) with the ZN and ZB unit long "
    "return over the 5 sessions ending at the 15:00 mark of the last session on or before t (mark "
    "s-5 to mark s; no unknown return inside), on dates with z defined from the first master "
    "session to 2024-12-31. Reported for 2010-2018, 2019-2024 and all.",
    "14 R2: the whole machine with thresholds 1.0 and 2.0 (same placebo, 200 runs). R3: iShares "
    "funds only (TLT, TLH; IEF, IEI, GOVT; SHY, SHV, SGOV), threshold 1.5, same placebo. Report "
    "rows never decide.",
    "15 Trials: development = test years 2013-2018, validation = 2019-2022, recent = 2023-2024; "
    "the decision-period (2019-2024) statistics and gates are written with sample 'validation' "
    "and a '_2019_2024' metric suffix (the period spans validation and recent).",
    "16 Seal: data_end 2024-12-31 for every input (frozen make_config and guard); a test year "
    "2024 event whose exit falls after the last loaded session is not traded (frozen ruling 8).",
    "17 Sensitivity S1 (not carded, never decides; for reconciliation with build B): the same "
    "clocks, cells, book and sizing with RULEWF-1's daily training statistic (b51o rule 10: NW t "
    "of the cell's daily net of the averaged position, training from the first master session, "
    "halves by session count, sd of the daily net on holding sessions). Also written: per test "
    "year and clock, the highest training t over cells with >= 30 events (diagnostic).",
)


# ------------------------------------------------------------------ ETF data and flows (pure)


def load_etf(path: Path = ETF_PATH, end: date = SEAL_END) -> pd.DataFrame:
    """The 12 carded funds' observations dated <= ``end`` (rule 1).

    Returns columns ``date`` (datetime64[D]), ``ticker``, ``shares`` (split-adjusted) and ``nav``
    (on the split-adjusted basis). Rows with a null share count are dropped (qa_flag nulls).
    """
    raw = pd.read_parquet(
        path, columns=["date", "ticker", "nav", "split_factor_to_current", "shares_out_split_adj"]
    )
    raw = raw.assign(date=pd.to_datetime(raw["date"]).dt.date)
    raw = raw.loc[raw["ticker"].isin(list(FUNDS)) & (raw["date"] <= end)]
    F.guard("etf_shares", raw["date"], end)
    raw = raw.loc[raw["shares_out_split_adj"].notna()]
    out = pd.DataFrame(
        {
            "date": pd.to_datetime(raw["date"]).to_numpy(dtype="datetime64[D]"),
            "ticker": raw["ticker"].astype(str).to_numpy(),
            "shares": raw["shares_out_split_adj"].to_numpy(dtype=float),
            "nav": (raw["nav"] / raw["split_factor_to_current"]).to_numpy(dtype=float),
        }
    )
    if out.duplicated(["ticker", "date"]).any():
        msg = "duplicate (ticker, date) rows in the ETF table"
        raise ValueError(msg)
    return out.sort_values(["ticker", "date"], kind="stable").reset_index(drop=True)


def fund_flow(
    shares: FloatArray, nav: FloatArray, duration: float, join_obs: int = JOIN_OBS
) -> tuple[FloatArray, BoolArray]:
    """Flow in USD per bp of one fund's consecutive observations, and its joined flag (rules 2-3).

    ``flow[k]`` = (shares[k] - shares[k-1]) x nav[k-1] x duration x 1e-4 uses observations k and
    k-1 only (both dated <= the date of k); ``flow[0]`` = 0. ``joined[k]`` = k >= ``join_obs``
    (at least that many earlier observations).
    """
    n = len(shares)
    flow = np.zeros(n)
    if n > 1:
        prev_nav = np.nan_to_num(nav[:-1], nan=0.0)
        flow[1:] = (shares[1:] - shares[:-1]) * prev_nav * duration * 1e-4
    joined = np.arange(n) >= join_obs
    return flow, joined


@dataclass(frozen=True, slots=True, kw_only=True)
class Segment:
    """One segment's flow series on its date grid (USD per bp) and its z (rule 4)."""

    name: str
    dates: DayArray
    flow: FloatArray
    z: FloatArray


def trailing_z(flow: FloatArray, window: int = SD_WINDOW) -> FloatArray:
    """z[i] = flow[i] / sd(flow[i-window .. i-1], ddof 1); NaN before ``window`` priors or sd 0."""
    n = len(flow)
    z = np.full(n, np.nan)
    if n <= window:
        return z
    win = np.lib.stride_tricks.sliding_window_view(flow, window)[:-1]  # rows end at i-1
    sd = win.std(axis=1, ddof=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        z[window:] = np.where(sd > 0, flow[window:] / sd, np.nan)
    return z


def segment_series(etf: pd.DataFrame, segment: str, funds: Sequence[str]) -> Segment:
    """F_t and z_t of one segment from the funds listed (rule 4)."""
    members = [f for f in funds if FUNDS[f][0] == segment]
    sub = etf.loc[etf["ticker"].isin(members)]
    if sub.empty:
        msg = f"no observations for segment {segment}"
        raise ValueError(msg)
    grid = np.unique(sub["date"].to_numpy(dtype="datetime64[D]"))
    total = np.zeros(len(grid))
    any_joined = np.zeros(len(grid), dtype=bool)
    for f in members:
        rows = sub.loc[sub["ticker"].eq(f)]
        if rows.empty:
            continue
        flow, joined = fund_flow(
            rows["shares"].to_numpy(dtype=float), rows["nav"].to_numpy(dtype=float), FUNDS[f][1]
        )
        pos = np.searchsorted(grid, rows["date"].to_numpy(dtype="datetime64[D]"))
        np.add.at(total, pos[joined], flow[joined])
        any_joined[pos[joined]] = True
    if not any_joined.any():
        msg = f"segment {segment}: no fund has {JOIN_OBS} observations"
        raise ValueError(msg)
    start = int(np.argmax(any_joined))
    flow = total[start:]
    return Segment(name=segment, dates=grid[start:], flow=flow, z=trailing_z(flow))


def event_days(dates: DayArray, fire: BoolArray, sessions: DayArray) -> IntArray:
    """Unique master-session index D of the first session strictly after each firing date (5)."""
    d = np.searchsorted(sessions, dates[fire], side="right")
    return np.unique(d[d < len(sessions)]).astype(np.int64)


def clocks_from(
    segs: Mapping[str, Segment], sessions: DayArray, threshold: float, z: Mapping[str, FloatArray]
) -> dict[str, IntArray]:
    """The six flow clocks (event session indices) from each segment's z (rule 4)."""
    out: dict[str, IntArray] = {}
    for seg in SEGMENTS:
        zz = z[seg]
        ok = np.isfinite(zz)
        with np.errstate(invalid="ignore"):
            out[f"IN_{seg}"] = event_days(segs[seg].dates, ok & (zz >= threshold), sessions)
            out[f"OUT_{seg}"] = event_days(segs[seg].dates, ok & (zz <= -threshold), sessions)
    return {c: out[c] for c in CLOCK_NAMES}


def circular_shift_z(z: FloatArray, rng: np.random.Generator) -> tuple[FloatArray, int]:
    """Shift the defined span of ``z`` circularly by an offset in [250, span - 250] (rule 10)."""
    ok = np.flatnonzero(np.isfinite(z))
    if len(ok) == 0:
        msg = "z has no defined value"
        raise ValueError(msg)
    i0 = int(ok[0])
    span = len(z) - i0
    if span < 2 * PLACEBO_MIN_SHIFT + 1:
        msg = f"span {span} too short for a shift of at least {PLACEBO_MIN_SHIFT}"
        raise ValueError(msg)
    k = int(rng.integers(PLACEBO_MIN_SHIFT, span - PLACEBO_MIN_SHIFT + 1))
    out = z.copy()
    out[i0:] = np.roll(z[i0:], k)
    return out, k


# ------------------------------------------------------------------ cells and the machine


def window_spans(d: IntArray, k: int, n: int) -> Any:
    """Frozen mark-to-mark spans from mark D to mark D + k (rule 6)."""
    a, b = d.copy(), d + k
    return F.Spans(
        kind=F.KIND_MM,
        a=a,
        b=b,
        d=d,
        slot=np.full(len(d), -1, dtype=np.int64),
        ok=(a >= 0) & (b < n),
        entry_t=a * F.DAY + F.MARK_MIN,
        exit_t=b * F.DAY + F.MARK_MIN,
    )


def build_cells(clocks: Mapping[str, IntArray], bases: Mapping[str, Any], n: int) -> list[Any]:
    """Every (clock, window, instrument) cell as a frozen ``Cell`` (as F.build_cells, V windows)."""
    cells: list[Any] = []
    for name, d in clocks.items():
        for w, k in WINDOWS.items():
            sp = window_spans(d, k, n)
            per_base = {b: F.leg_stats(bases[b], sp) for b in F.BASES}
            for inst, legs in F.INSTRUMENTS.items():
                gross = np.zeros(len(d))
                cost = np.zeros(len(d))
                valid = sp.ok.copy()
                for b, f in legs:
                    g, c, v = per_base[b]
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


def select_year(
    cells: Sequence[Any], cal: Any, year: int, footprints: Sequence[tuple[int, int]]
) -> list[Any]:
    """Held cells of test ``year`` (frozen train_screen on earlier events; rules 7-8), sized."""
    best: dict[str, Any] = {}
    for c in cells:
        if len(c.valid) == 0:
            continue
        exit_year = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
        train = c.valid & (exit_year < year)
        k = int(train.sum())
        if k < F.MIN_TRAIN:
            continue
        sign, t, sd, agree = F.train_screen(c.gross[train], c.cost[train], F.PRIMARY_LAG)
        if not (math.isfinite(t) and t >= F.T_MIN and agree and sd > 0):
            continue
        prev = best.get(c.clock)
        if prev is not None and prev.t >= t:
            continue
        entry_year = cal.year[np.clip(c.sp.a, 0, cal.n - 1)]
        test = c.valid & (entry_year == year)
        if c.instrument != "PACK" and footprints:
            test = test & ~F.ops_excluded(c.sp, footprints)
        best[c.clock] = F.Held(
            cell=c, year=year, sign=sign, t=t, n_train=k, sd=sd, conc=1, weight=math.nan, test=test
        )
    return F.size_year([best[k] for k in CLOCK_NAMES if k in best])


def cell_path(h: Any, n: int) -> FloatArray:
    """Averaged position (before sign and weight) of a held cell's test events (rule 8)."""
    sp = h.cell.sp
    ones = np.ones(len(sp.d), dtype=np.int64)
    return R.averaged_positions(sp.a, sp.b, ones, h.test[None, :], n)[0]


@dataclass(frozen=True, slots=True, kw_only=True)
class Machine:
    """Held cells per test year and the netted daily book (bp per USD 3k DV01 unit)."""

    held: dict[int, list[Any]]
    net: FloatArray
    gross: FloatArray
    cost: FloatArray


def run_machine(
    clocks: Mapping[str, IntArray],
    *,
    bases: Mapping[str, Any],
    cal: Any,
    slots: Any,
    years: Sequence[int],
    footprints: Sequence[tuple[int, int]],
) -> Machine:
    """Cells, walk-forward selection, sizing and the netted daily book (rules 6-9)."""
    cells = build_cells(clocks, bases, cal.n)
    held = {y: select_year(cells, cal, y, footprints) for y in years}
    pieces = [
        R.HeldCell(held=h, window=h.cell.window, path=cell_path(h, cal.n))
        for hs in held.values()
        for h in hs
    ]
    gross, cost = F.ledger([bases[b] for b in F.BASES], R.book_legs(pieces), cal.n, slots)
    return Machine(held=held, net=gross - cost, gross=gross, cost=cost)


def best_training(cells: Sequence[Any], cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Per test year and clock: the highest training t over cells with >= 30 events (diagnostic).

    Also whether that cell passes the halves rule; eligibility needs t >= 2.5 and the halves.
    """
    out: dict[str, Any] = {}
    for y in years:
        row: dict[str, Any] = {}
        for c in cells:
            exit_year = cal.year[np.clip(c.sp.b, 0, cal.n - 1)]
            train = c.valid & (exit_year < y)
            if int(train.sum()) < F.MIN_TRAIN:
                continue
            _, t, _, agree = F.train_screen(c.gross[train], c.cost[train], F.PRIMARY_LAG)
            prev = row.get(c.clock)
            if math.isfinite(t) and (prev is None or t > prev["t"]):
                row[c.clock] = {"cell": c.key, "t": _round(t, 3), "halves_agree": bool(agree)}
        out[str(y)] = {k: row[k] for k in CLOCK_NAMES if k in row}
    return out


def run_daily_training(
    clocks: Mapping[str, IntArray],
    *,
    bases: Mapping[str, Any],
    cal: Any,
    slots: Any,
    years: Sequence[int],
    footprints: Sequence[tuple[int, int]],
) -> Machine:
    """Sensitivity S1 (rule 17): RULEWF-1's daily training statistic (b51o select / train_year).

    Training = the cell's daily P&L of the averaged position from the first master session to the
    session before 1 January Y (b51o rule 10); sd = sd of the daily net on holding sessions;
    everything else (book, sizing with c = 1, netting) as H1.
    """
    n = cal.n
    prep = R.prepare(bases, n)
    cells: list[Any] = []
    for name, d in clocks.items():
        for w, k in WINDOWS.items():
            sp = window_spans(d, k, n)
            per_base = {b: F.leg_stats(bases[b], sp)[2] for b in F.BASES}
            valid = np.zeros((len(INSTRUMENT_NAMES), len(d)), dtype=bool)
            for i, inst in enumerate(INSTRUMENT_NAMES):
                v = sp.ok.copy()
                for leg, _ in F.INSTRUMENTS[inst]:
                    v &= per_base[leg]
                valid[i] = v
            dirs = np.ones(len(d), dtype=np.int64)
            cells.append(R.EventCell(trigger=name, window=w, sp=sp, direction=dirs, valid=valid))
    best = R.select(cells, prep, cal, years, 0)
    held: dict[int, list[Any]] = {}
    for y in years:
        raw: list[Any] = []
        for clock in CLOCK_NAMES:
            c = best[y].get(clock)
            if c is None:
                continue
            ec = cells[c.cell]
            inst = INSTRUMENT_NAMES[c.inst]
            entry_year = cal.year[np.clip(ec.sp.a, 0, n - 1)]
            test = ec.valid[c.inst] & (entry_year == y)
            if inst != "PACK" and footprints:
                test &= ~F.ops_excluded(ec.sp, footprints)
            cell = F.Cell(
                clock=clock,
                window=ec.window,
                instrument=inst,
                sp=ec.sp,
                gross=np.zeros(len(test)),
                cost=np.zeros(len(test)),
                valid=ec.valid[c.inst],
            )
            raw.append(
                F.Held(
                    cell=cell,
                    year=y,
                    sign=c.sign,
                    t=c.t,
                    n_train=c.n_events,
                    sd=c.sd,
                    conc=1,
                    weight=math.nan,
                    test=test,
                )
            )
        held[y] = F.size_year(raw)
    pieces = [
        R.HeldCell(held=h, window=h.cell.window, path=cell_path(h, n))
        for hs in held.values()
        for h in hs
    ]
    gross, cost = F.ledger([bases[b] for b in F.BASES], R.book_legs(pieces), n, slots)
    return Machine(held=held, net=gross - cost, gross=gross, cost=cost)


def round_trip(h: Any, bases: Mapping[str, Any]) -> FloatArray:
    """Entry + exit order cost of each event of a held cell, rolls excluded (rule 12)."""
    sp = h.cell.sp
    n = len(bases["ZN"].r)
    a, b = np.clip(sp.a, 0, n - 1), np.clip(sp.b, 0, n - 1)
    rt = np.zeros(len(sp.d))
    for leg, f in F.INSTRUMENTS[h.cell.instrument]:
        side = bases[leg].side
        rt = rt + abs(f) * (np.nan_to_num(side[a]) + np.nan_to_num(side[b]))
    return rt


def gross_over_rt(mach: Machine, bases: Mapping[str, Any], years: Sequence[int]) -> dict[str, Any]:
    """Mean gross per held test event as a multiple of the mean round trip (rule 12)."""
    g: list[FloatArray] = []
    rt: list[FloatArray] = []
    for y in years:
        for h in mach.held[y]:
            g.append(h.sign * h.cell.gross[h.test])
            rt.append(round_trip(h, bases)[h.test])
    if not g or not np.concatenate(g).size:
        return {"events": 0, "gross_over_round_trip": 0.0}
    gg, rr = np.concatenate(g), np.concatenate(rt)
    return {
        "events": len(gg),
        "gross_over_round_trip": _round(float(gg.mean()) / float(rr.mean()), 3),
        "share_events_gross_positive": _round(float((gg > 0).mean()), 3),
    }


# ------------------------------------------------------------------ report rows


def ret_k(base: Any, sessions: IntArray, k: int) -> FloatArray:
    """Unit long return from mark s-k to mark s (NaN if unknown inside or before the data)."""
    out = np.full(len(sessions), np.nan)
    ok = sessions >= k
    s = sessions[ok]
    clean = (base.cum_nan[s] - base.cum_nan[s - k]) == 0
    clean &= base.has_mark[s] & base.has_mark[s - k]
    out[ok] = np.where(clean, base.cum_r[s] - base.cum_r[s - k], np.nan)
    return out


def r1_rows(segs: Mapping[str, Segment], bases: Mapping[str, Any], sessions: DayArray) -> dict:
    """R1: correlation of F_t and z_t with the prior 5-session ZN / ZB return (rule 13)."""
    out: dict[str, Any] = {}
    spans = {"2010-2018": (2010, 2018), "2019-2024": (2019, 2024), "all": (2010, 2024)}
    for seg in SEGMENTS:
        sg = segs[seg]
        s = np.searchsorted(sessions, sg.dates, side="right") - 1
        inside = (s >= 0) & (sg.dates >= sessions[0])
        year = sg.dates.astype("datetime64[Y]").astype(int) + 1970
        for root in ("ZN", "ZB"):
            r = np.full(len(s), np.nan)
            r[inside] = ret_k(bases[root], s[inside].astype(np.int64), R1_LOOKBACK)
            for label, (y0, y1) in spans.items():
                m = inside & np.isfinite(r) & np.isfinite(sg.z) & (year >= y0) & (year <= y1)
                key = f"{seg}_{root}_{label}"
                if m.sum() < 30:
                    out[key] = {"n": int(m.sum())}
                    continue
                out[key] = {
                    "n": int(m.sum()),
                    "corr_flow": _round(float(np.corrcoef(sg.flow[m], r[m])[0, 1])),
                    "corr_z": _round(float(np.corrcoef(sg.z[m], r[m])[0, 1])),
                    "corr_flow_rank": _round(
                        float(pd.Series(sg.flow[m]).corr(pd.Series(r[m]), method="spearman"))
                    ),
                }
    return out


# ------------------------------------------------------------------ outputs


def _pct(values: FloatArray, x: float) -> float:
    return float(100.0 * ((values < x).mean() + 0.5 * (values == x).mean()))


def _round(x: float, k: int = 4) -> float:
    return round(float(x), k) if math.isfinite(x) else 0.0


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def event_counts(clocks: Mapping[str, IntArray], cal: Any) -> dict[str, Any]:
    """Events per clock: total and per calendar year (counts only)."""
    years = range(int(cal.year.min()), int(cal.year.max()) + 1)
    return {
        c: {
            "total": len(d),
            "per_year": {str(y): int((cal.year[d] == y).sum()) for y in years},
        }
        for c, d in clocks.items()
    }


def years_table(mach: Machine, cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Per-year Sharpe, summed net and the cells held."""
    out: dict[str, Any] = {}
    for yr in years:
        hs = mach.held[yr]
        out[str(yr)] = {
            "sharpe": _round(F.sharpe(mach.net[cal.year == yr]), 3),
            "net_bp": _round(float(mach.net[cal.year == yr].sum()), 2),
            "n_cells": len(hs),
            "cells_held": [
                {
                    "cell": h.cell.key,
                    "sign": h.sign,
                    "train_t": _round(h.t, 3),
                    "train_events": h.n_train,
                    "relative_weight": _round(h.weight),
                    "test_events": int(h.test.sum()),
                }
                for h in hs
            ],
        }
    return out


def held_counts(held: Mapping[int, Sequence[Any]], years: Sequence[int]) -> dict[str, Any]:
    """Clocks, windows, instruments and signs held over ``years``."""
    hs = [h for y in years for h in held[y]]
    return {
        "clock_years": len(hs),
        "cells": dict(
            Counter(f"{h.cell.key}/{'cont' if h.sign > 0 else 'rev'}" for h in hs).most_common(15)
        ),
        "clocks": dict(Counter(h.cell.clock for h in hs).most_common()),
        "windows": dict(Counter(h.cell.window for h in hs).most_common()),
        "instruments": dict(Counter(h.cell.instrument for h in hs).most_common()),
        "continuation": sum(h.sign > 0 for h in hs),
    }


@dataclass(frozen=True, slots=True, kw_only=True)
class Loaded:
    """Frozen inputs and the ETF segment series, all cut at 2024-12-31."""

    inp: Any
    sessions: DayArray
    segs: dict[str, Segment]
    segs_ishares: dict[str, Segment]


def load_all(cfg: Any) -> Loaded:
    """Frozen machine inputs and the segment series (H1 funds and iShares only)."""
    inp = F.load_inputs(cfg)
    etf = load_etf(ETF_PATH, cfg.data_end)
    sessions = np.array(inp.cal.days, dtype="datetime64[D]")
    ishares = [f for f, v in FUNDS.items() if v[2] == "ishares"]
    segs = {s: segment_series(etf, s, list(FUNDS)) for s in SEGMENTS}
    segs_i = {s: segment_series(etf, s, ishares) for s in SEGMENTS}
    if max(F.LOADED.values()) > SEAL_END.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)
    return Loaded(inp=inp, sessions=sessions, segs=segs, segs_ishares=segs_i)


def segment_info(segs: Mapping[str, Segment]) -> dict[str, Any]:
    """Grid sizes and first dates (no flow values)."""
    out: dict[str, Any] = {}
    for s, sg in segs.items():
        ok = np.flatnonzero(np.isfinite(sg.z))
        out[s] = {
            "grid_observations": len(sg.dates),
            "first_flow_date": str(sg.dates[0]),
            "first_z_date": str(sg.dates[ok[0]]) if len(ok) else "",
            "share_abs_z_ge_1.5": _round(float((np.abs(sg.z[ok]) >= THRESHOLD).mean()), 4),
            "max_abs_z": _round(float(np.abs(sg.z[ok]).max()), 2),
        }
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One machine run (real) with its placebo Sharpes per period."""

    mach: Machine
    clocks: dict[str, IntArray]
    placebo: dict[str, list[float]]
    shift_min: int


def run_arm(
    segs: Mapping[str, Segment],
    threshold: float,
    ld: Loaded,
    n_placebo: int,
    label: str,
) -> Arm:
    """Real machine and its circular-shift placebo for one set of segments and threshold."""
    inp = ld.inp
    common = {
        "bases": inp.bases,
        "cal": inp.cal,
        "slots": inp.slots,
        "years": TEST_YEARS,
        "footprints": inp.footprints,
    }
    z0 = {s: segs[s].z for s in SEGMENTS}
    clocks = clocks_from(segs, ld.sessions, threshold, z0)
    real = run_machine(clocks, **common)
    pl: dict[str, list[float]] = {p: [] for p in PERIODS}
    shifts: list[int] = []
    for k in range(n_placebo):
        rng = np.random.default_rng(SEED + k)
        zs: dict[str, FloatArray] = {}
        for s in SEGMENTS:
            zs[s], off = circular_shift_z(segs[s].z, rng)
            shifts.append(off)
        m = run_machine(clocks_from(segs, ld.sessions, threshold, zs), **common)
        for p, ys in PERIODS.items():
            pl[p].append(F.sharpe(m.net[np.isin(inp.cal.year, ys)]))
        if (k + 1) % 50 == 0:
            print(f"{label}: placebo {k + 1}/{n_placebo}", file=sys.stderr)
    return Arm(mach=real, clocks=clocks, placebo=pl, shift_min=min(shifts) if shifts else 0)


def arm_periods(arm: Arm, cal: Any, clock: FloatArray, bases: Mapping[str, Any]) -> dict:
    """Period statistics, placebo, comparison with CLOCKWF-1 and gross / round trip."""
    out: dict[str, Any] = {}
    for p, ys in PERIODS.items():
        sel = np.isin(cal.year, ys)
        x, c = arm.mach.net[sel], clock[sel]
        st = F.period_stats(arm.mach.net, cal, ys)
        st["net_bp_by_year"] = {
            str(y): _round(float(arm.mach.net[cal.year == y].sum()), 2) for y in ys
        }
        st["sessions_with_position"] = int((arm.mach.gross[sel] != 0).sum())
        if arm.placebo[p]:
            v = np.array(arm.placebo[p])
            st["placebo"] = {
                "n": len(v),
                "percentile": _round(_pct(v, F.sharpe(x)), 2),
                "p50": _round(float(np.percentile(v, 50))),
                "p95": _round(float(np.percentile(v, 95))),
                "p99": _round(float(np.percentile(v, 99))),
            }
        active = x.std() > 0
        both = R.combined(x, c) if active else c / float(c.std(ddof=1))
        st["vs_clockwf1"] = {
            "clockwf1_sharpe": _round(F.sharpe(c)),
            "daily_corr": _round(float(np.corrcoef(x, c)[0, 1])) if active else 0.0,
            "equal_risk_sum_sharpe": _round(F.sharpe(both)),
            "equal_risk_sum_nw_t_lag10": _round(F.newey_west_t(both, F.BOOK_NW_LAG)),
        }
        st["gross_per_held_event"] = gross_over_rt(arm.mach, bases, ys)
        out[p] = st
    return out


def gates_of(per: Mapping[str, Any]) -> dict[str, bool]:
    """The card's pass gates on 2019-2024 (both-builds agreement is decided at intake)."""
    d = per[DECISION]
    return {
        "sharpe_ge_0.7": d["sharpe"] >= F.PASS_SHARPE,
        "nw_t_lag10_ge_2": d["nw_t_lag10"] >= F.PASS_T,
        "years_positive_ge_4": d["years_positive"] >= F.PASS_YEARS,
        "above_placebo_p95": "placebo" in d and d["placebo"]["percentile"] > F.PASS_PLACEBO_PCT,
        "corr_clockwf1_lt_0.3": d["vs_clockwf1"]["daily_corr"] < PASS_CORR,
        "equal_risk_sum_above_clockwf1": d["vs_clockwf1"]["equal_risk_sum_sharpe"]
        > d["vs_clockwf1"]["clockwf1_sharpe"],
        "gross_ge_3x_round_trip": d["gross_per_held_event"]["gross_over_round_trip"]
        >= PASS_GROSS_RT,
    }


def run(n_placebo: int = N_PLACEBO, n_placebo_rows: int = N_PLACEBO) -> dict[str, Any]:
    """The screen: H1, CLOCKWF-1 comparison, report rows R1-R3 and placebos (sealed run)."""
    if F.code_hash() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    cfg = F.make_config(TEST_YEARS, post_pass=False)
    ld = load_all(cfg)
    inp, cal = ld.inp, ld.inp.cal
    clock = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=inp.slots,
        years=TEST_YEARS,
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    ).net["full"]

    h1 = run_arm(ld.segs, THRESHOLD, ld, n_placebo, "H1")
    per = arm_periods(h1, cal, clock, inp.bases)
    gates = gates_of(per)
    dec_sel = np.isin(cal.year, PERIODS[DECISION])
    best_t = best_training(build_cells(h1.clocks, inp.bases, cal.n), cal, TEST_YEARS)

    rows: dict[str, Any] = {
        "R1_flow_vs_prior_5_session_return": r1_rows(ld.segs, inp.bases, ld.sessions)
    }
    arms = {f"R2_threshold_{t:.1f}": (ld.segs, t) for t in R2_THRESHOLDS}
    arms["R3_ishares_only"] = (ld.segs_ishares, THRESHOLD)
    for name, (segs, thr) in arms.items():
        arm = run_arm(segs, thr, ld, n_placebo_rows, name)
        rp = arm_periods(arm, cal, clock, inp.bases)
        rows[name] = {
            "periods": {p: rp[p] for p in ("2013-2018", DECISION)},
            "gates_if_it_were_h1": gates_of(rp),
            "held_2019_2024": held_counts(arm.mach.held, PERIODS[DECISION]),
            "event_counts": {c: len(d) for c, d in arm.clocks.items()},
        }
    common = {
        "bases": inp.bases,
        "cal": cal,
        "slots": inp.slots,
        "years": TEST_YEARS,
        "footprints": inp.footprints,
    }
    s1 = run_daily_training(h1.clocks, **common)
    rows["S1_daily_training_sensitivity"] = {
        "periods": {p: F.period_stats(s1.net, cal, PERIODS[p]) for p in ("2013-2018", DECISION)},
        "corr_clockwf1_2019_2024": _round(float(np.corrcoef(s1.net[dec_sel], clock[dec_sel])[0, 1]))
        if s1.net[dec_sel].std() > 0
        else 0.0,
        "years": {
            str(y): [f"{h.cell.key}/{'cont' if h.sign > 0 else 'rev'}" for h in s1.held[y]]
            for y in TEST_YEARS
        },
    }
    if max(F.LOADED.values()) > SEAL_END.isoformat():
        msg = "seal breached"
        raise F.SealError(msg)

    results: dict[str, Any] = {
        "card": CARD,
        "candidate_id": f"{CARD}/H1/{BUILD}",
        "run_id": RUN_ID,
        "code_sha256": code_hash(),
        "frozen_machine_sha256": FROZEN_SHA,
        "b51o_helpers_sha256": B51O_SHA,
        "rulings": list(RULINGS),
        "config": {
            "test_years": list(TEST_YEARS),
            "decision": DECISION,
            "data_end": cfg.data_end.isoformat(),
            "post_pass_read": False,
            "threshold": THRESHOLD,
            "windows_mark_offsets": dict(WINDOWS),
            "durations": {f: v[1] for f, v in FUNDS.items()},
            "join_observations": JOIN_OBS,
            "sd_window": SD_WINDOW,
            "training_t_min": F.T_MIN,
            "training_nw_lag": "auto floor(4 (n/100)^(2/9))",
            "min_training_events": F.MIN_TRAIN,
            "book_nw_lag": F.BOOK_NW_LAG,
            "n_placebo": n_placebo,
            "n_placebo_report_rows": n_placebo_rows,
            "placebo_seed": SEED,
            "placebo_min_shift": PLACEBO_MIN_SHIFT,
            "placebo_shift_min_drawn": h1.shift_min,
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
            "clocks": len(CLOCK_NAMES),
            "cells_defined": len(CLOCK_NAMES) * len(WINDOWS) * len(INSTRUMENT_NAMES),
            "ops1_operations": inp.n_ops,
            "segments": segment_info(ld.segs),
            "segments_ishares": segment_info(ld.segs_ishares),
        },
        "event_counts": event_counts(h1.clocks, cal),
        "periods": per,
        "years": years_table(h1.mach, cal, TEST_YEARS),
        "best_training_t_by_year_and_clock": best_t,
        "held_2013_2018": held_counts(h1.mach.held, PERIODS["2013-2018"]),
        "held_2019_2024": held_counts(h1.mach.held, PERIODS[DECISION]),
        "report_rows": rows,
        "verdict": {
            "gates": gates,
            "pass_this_build": all(gates.values()),
            "both_builds_agree": "pending reconciliation with build B (b54b)",
        },
    }
    (HERE / "results.json").write_text(json.dumps(results, indent=1) + "\n")
    write_trials(results)
    return results


# ------------------------------------------------------------------ trials


def _row(  # noqa: PLR0917 (one trials.jsonl record: every field is positional by design)
    cid: str, sample: str, metric: str, value: float, unit: str, n: int, code: str
) -> dict:
    v = float(value)
    if not math.isfinite(v):
        msg = f"non-finite trial value {metric}"
        raise ValueError(msg)
    return {
        "candidate_id": cid,
        "run_id": RUN_ID,
        "sample": sample,
        "metric": metric,
        "value": v,
        "unit": unit,
        "n_obs": int(n),
        "cost_id": COST_ID,
        "code": code,
        "status": "ok",
        "note": f"L0 batch 54 build A (Claude), {CARD}; rulings in run_{BUILD}.py",
    }


def _period_rows(cid: str, per: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for p, sample in SAMPLE_OF.items():
        st = per[p]
        n = st["sessions"]
        rows += [
            _row(cid, sample, "sharpe", st["sharpe"], "ratio", n, code),
            _row(cid, sample, "nw_t_lag10", st["nw_t_lag10"], "t", n, code),
            _row(cid, sample, "mean_bp_per_session", st["mean_daily_net_bp"], "bp", n, code),
            _row(cid, sample, "years_positive", st["years_positive"], "count", n, code),
            _row(
                cid,
                sample,
                "corr_clockwf1_daily",
                st["vs_clockwf1"]["daily_corr"],
                "ratio",
                n,
                code,
            ),
        ]
        if "placebo" in st:
            rows.append(
                _row(cid, sample, "placebo_percentile", st["placebo"]["percentile"], "pct", n, code)
            )
        g = st["gross_per_held_event"]
        rows.append(
            _row(
                cid,
                sample,
                "gross_over_round_trip",
                g["gross_over_round_trip"],
                "ratio",
                g["events"],
                code,
            )
        )
    d = per[DECISION]
    n = d["sessions"]
    sfx = "_2019_2024"
    rows += [
        _row(cid, "validation", f"sharpe{sfx}", d["sharpe"], "ratio", n, code),
        _row(cid, "validation", f"nw_t_lag10{sfx}", d["nw_t_lag10"], "t", n, code),
        _row(cid, "validation", f"years_positive{sfx}", d["years_positive"], "count", n, code),
        _row(
            cid,
            "validation",
            f"corr_clockwf1_daily{sfx}",
            d["vs_clockwf1"]["daily_corr"],
            "ratio",
            n,
            code,
        ),
        _row(
            cid,
            "validation",
            f"equal_risk_sum_clockwf1_sharpe{sfx}",
            d["vs_clockwf1"]["equal_risk_sum_sharpe"],
            "ratio",
            n,
            code,
        ),
        _row(
            cid,
            "validation",
            f"clockwf1_sharpe{sfx}",
            d["vs_clockwf1"]["clockwf1_sharpe"],
            "ratio",
            n,
            code,
        ),
        _row(
            cid,
            "validation",
            f"gross_over_round_trip{sfx}",
            d["gross_per_held_event"]["gross_over_round_trip"],
            "ratio",
            d["gross_per_held_event"]["events"],
            code,
        ),
    ]
    if "placebo" in d:
        rows.append(
            _row(
                cid,
                "validation",
                f"placebo_percentile{sfx}",
                d["placebo"]["percentile"],
                "pct",
                n,
                code,
            )
        )
    return rows


def trial_rows(res: Mapping[str, Any]) -> list[dict[str, Any]]:
    """trials.jsonl rows: H1, R2 (two thresholds), R3 and R1 (finite values only)."""
    code = res["code_sha256"]
    h1 = f"{CARD}/H1/{BUILD}"
    rows = _period_rows(h1, res["periods"], code)
    n = res["periods"][DECISION]["sessions"]
    rows.append(
        _row(
            h1,
            "validation",
            "l0_pass_2019_2024",
            float(res["verdict"]["pass_this_build"]),
            "bool",
            n,
            code,
        )
    )
    rr = res["report_rows"]
    arm_ids = {
        "R2_threshold_1.0": "R2th10",
        "R2_threshold_2.0": "R2th20",
        "R3_ishares_only": "R3ishares",
    }
    for name, arm in arm_ids.items():
        cid = f"{CARD}/{arm}/{BUILD}"
        per = rr[name]["periods"]
        for p, sample in (("2013-2018", "development"), (DECISION, "validation")):
            st = per[p]
            sfx = "" if p == "2013-2018" else "_2019_2024"
            k = st["sessions"]
            rows += [
                _row(cid, sample, f"sharpe{sfx}", st["sharpe"], "ratio", k, code),
                _row(cid, sample, f"nw_t_lag10{sfx}", st["nw_t_lag10"], "t", k, code),
                _row(
                    cid,
                    sample,
                    f"corr_clockwf1_daily{sfx}",
                    st["vs_clockwf1"]["daily_corr"],
                    "ratio",
                    k,
                    code,
                ),
            ]
            if "placebo" in st:
                rows.append(
                    _row(
                        cid,
                        sample,
                        f"placebo_percentile{sfx}",
                        st["placebo"]["percentile"],
                        "pct",
                        k,
                        code,
                    )
                )
    r1 = rr["R1_flow_vs_prior_5_session_return"]
    for key, v in r1.items():
        if "corr_flow" not in v or not key.endswith(("2010-2018", "2019-2024")):
            continue
        sample = "development" if key.endswith("2010-2018") else "validation"
        metric = "corr_flow_ret5_" + key.rsplit("_", 1)[0].lower()
        if sample == "validation":
            metric += "_2019_2024"
        rows.append(
            _row(f"{CARD}/R1/{BUILD}", sample, metric, v["corr_flow"], "ratio", v["n"], code)
        )
    return rows


def write_trials(res: Mapping[str, Any]) -> None:
    """Write ``trials.jsonl``."""
    text = "".join(json.dumps(r) + "\n" for r in trial_rows(res))
    (HERE / "trials.jsonl").write_text(text)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo``, ``--placebo-rows`` and ``--counts-only`` (no returns)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=N_PLACEBO)
    ap.add_argument("--placebo-rows", type=int, default=N_PLACEBO)
    ap.add_argument("--counts-only", action="store_true", help="event counts only, then stop")
    args = ap.parse_args(argv)
    if args.counts_only:
        ld = load_all(F.make_config(TEST_YEARS, post_pass=False))
        z0 = {s: ld.segs[s].z for s in SEGMENTS}
        clocks = clocks_from(ld.segs, ld.sessions, THRESHOLD, z0)
        show = {"segments": segment_info(ld.segs), "events": event_counts(clocks, ld.inp.cal)}
        print(json.dumps(show, indent=1))
        return 0
    res = run(args.placebo, args.placebo_rows)
    show = {
        "periods": {
            p: {k: v for k, v in st.items() if k != "net_bp_by_year"}
            for p, st in res["periods"].items()
        },
        "verdict": res["verdict"],
        "latest_date_loaded": res["seal"]["latest_date_loaded"],
    }
    print(json.dumps(show, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
