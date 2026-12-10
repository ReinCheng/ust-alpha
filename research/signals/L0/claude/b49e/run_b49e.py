"""L0 batch 49 screen E: REBALTH-1 (60/40 threshold rebalancing) and FOMCSIGN-1 (signed shocks).

Binding text: ``research/signals/L0/batch_2026-12-10_b49_advisers.md`` (cards REBALTH-1 and
FOMCSIGN-1, common rules) and the common rules of ``batch_2026-12-08_b31_clocks.md``. Where the
text is silent the numbered ``RULINGS`` below decide (written into ``REPORT.md`` before results).
Run from the repo root::

    uv run --locked python research/signals/L0/claude/b49e/run_b49e.py

Default: every input is cut at 2024-12-31 (development 2010-06-07..2018-12-31, validation
2019-2022, recent 2023-2024) and the CLOCKWF-1 2019-2024 book is rebuilt with the frozen machine
for the correlation. ``--post-pass-read`` is the card's single later read (Claude only, after a
pass): it loads through 2026-11-30 and reports 2025-01-01..2026-11-30 only. Outputs are aggregates
(no price level, no trade ledger, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import itertools
import json
import math
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen import marks

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261210"
VARIANT: Final = "b49e"
COST_ID: Final = "desk-v1"
OUT_DEFAULT: Final = "results.json"
OUT_POSTPASS: Final = "results_postpass.json"
TRIALS: Final = "trials.jsonl"

SEAL_END: Final = date(2024, 12, 31)
POSTPASS_END: Final = date(2026, 11, 30)
WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
POSTPASS_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "postpass": (date(2025, 1, 1), POSTPASS_END),
}
SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    "2010-12": (date(2010, 6, 7), date(2012, 12, 31)),
    "2013-15": (date(2013, 1, 1), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
}
CORR_YEARS: Final = tuple(range(2019, 2025))

# Gates (PROCESS section 1; batch 16 admission; batch 31 recent rule)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5

# Instruments and costs
K_DV01: Final = desk_cost.DECISION_K  # USD 3k DV01 per order
POINT_USD: Final[dict[str, float]] = {"ZT": 2000.0, "ZF": 1000.0, "ZN": 1000.0, "ZB": 1000.0}
TICK: Final[dict[str, float]] = {"ZT": 1 / 256, "ZF": 1 / 128, "ZN": 1 / 64, "ZB": 1 / 32}
ZT_OLD_TICK: Final = 1 / 128
ZT_TICK_CHANGE: Final = date(2019, 1, 14)  # first 1/256 ZT price in the data (ruling 7)
FEE_USD_SIDE: Final = 1.25
TRADED: Final = ("ZT", "ZF", "ZN", "ZB")

# REBALTH-1
W_STAR: Final = 0.60
DELTAS: Final = (0.015, 0.020, 0.025)
NO_TRIGGER_LAST: Final = 3  # no trigger on the last three sessions of the month

# FOMCSIGN-1
PRE_MIN: Final = 10
POST_MIN: Final = 20
ENTRY_MIN: Final = 21
EXCL_AFTER: Final = 25
STALE_MIN: Final = 60
DAY_START: Final = 8 * 60
DAY_END: Final = 15 * 60  # t0 < 15:00
MARK_MIN: Final = 15 * 60
SIZE_LOOKBACK: Final = 20
SIZE_MIN_PRIOR: Final = 8
PACK_N: Final = 4
STIR_SWITCH: Final = marks.STIR_SWITCH
HOLD_H1: Final = 5
HOLD_S1: Final = 10

SENS_CARD: Final = "FOMCSIGN-1 roll-through sensitivity"  # reported, not an arm, not in Holm
CARDS: Final[dict[str, tuple[str, ...]]] = {
    "REBALTH-1": ("H1", "S1", "S2"),
    "FOMCSIGN-1": ("H1", "S1", "S2", "S3"),
}

FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"

RULINGS: Final = (
    "R1 calendar: master sessions are the sessions with a ZN 15:00 New York mark (harness "
    "marks.treasury_marks; the CLOCKWF-1 calendar). 'Next session', 'five sessions later' and "
    "month-end ranks count master sessions. Data begin 2010-06-08.",
    "R2 REBALTH marks: ZN = harness 15:00 mark; R_ZN = mark / previous mark of the held contract "
    "- 1 (never two contracts). ES = the same rule on ES 1-minute bars (close of the last bar "
    "starting 14:00-14:59 New York on the session date) of the front = previous session's ES "
    "volume leader, carried at the roll mark as the harness does. A master session without an ES "
    "mark has R_ES = 0 (the next ES return runs from the previous ES mark); a NaN return counts 0.",
    "R3 REBALTH state: w = 0.60 on the first session. Each session: update w; on the last "
    "session of the month reset w to 0.60 (no trigger); on the second- and third-last sessions "
    "no trigger (w keeps drifting); otherwise a trigger fires when |w - 0.60| > delta (strict), "
    "the trade sign is sign(w - 0.60) and w resets to 0.60. Each delta has its own state.",
    "R4 REBALTH book: three sub-books, each trade USD 3k DV01 per order at its own desk-v1 cost "
    "(sub-books are not netted); the book daily P&L is the mean of the sub-books'; per-trade "
    "numbers are over sub-book trades.",
    "R5 REBALTH S2: the same triggers (ES and ZN weights), only the traded contract is ZB.",
    "R6 P&L: leg P&L = side x (exit mark - entry price) x 100 / DV01 of the entry session "
    "(harness RISK-1 DV01, price bp per yield bp), yield bp per USD 3k DV01 per leg, marked to "
    "market at each 15:00 mark. No trade across a roll: a trade whose held contract changes "
    "before its exit mark is skipped and counted. A trade whose exit is after the data end is "
    "dropped (seal).",
    "R7 costs: desk-v1 round trip per leg at USD 3k DV01 (ustalpha.eval.desk_cost, never "
    "printed). Stress: one tick per side plus USD 1.25 per contract per side, converted with the "
    "entry DV01; ticks ZT 1/128 point before 2019-01-14 and 1/256 from then (first 1/256 ZT "
    "price in the data), ZF 1/128, ZN 1/64, ZB 1/32.",
    "R8 daily series: mark-to-market pieces on mark sessions; half the round trip at the first "
    "mark at or after entry, half at the exit mark. Trades belong to the window of their entry "
    "session; a window's series covers its sessions and its trades' exit sessions; flat = 0.",
    "R9 floored daily t = mean / max(iid SE, Newey-West lag 10 SE, lag 21 SE) of the daily net.",
    "R10 FOMCSIGN events: scheduled FOMC statements (configs/calendars/fomc_events.csv, "
    "scheduled = 1) at statement_et; Chair events: role == Chair, time_usable, not in_blackout, "
    "not prerecorded (speech and testimony), t0 = time_et. 08:00 <= t0 < 15:00 New York, on a "
    "master session; a duplicate (date, t0) is kept once.",
    "R11 release exclusion uses the calendars held: BLS 08:30 (employment, CPI, PPI, import "
    "prices, ECI), 10:00 ISM manufacturing, ISM services and Conference Board, Treasury coupon "
    "and TIPS auction closes (closing_time_comp, nearly all 13:00), FOMC statements (any) and "
    "minutes (14:00). Excluded if a release r has t0 - 10m <= r <= t0 + 25m (the event's own FOMC "
    "statement excepted). Weekly claims and other unlisted releases are not held: Chair events "
    "near 08:30 and 10:00 are counted in the report.",
    "R12 shock prices: price at T = close of the last 1-minute bar (labelled by start) ending at "
    "or before T, same session date, starting at or after T - 60m; otherwise missing. "
    "T = t0 - 10m and t0 + 20m; no bar starting after t0 + 19m is read by the signal. ES uses "
    "the previous session's ES volume leader.",
    "R13 pack: the front-year pack is the first four quarterly contracts by forward_position in "
    "the STIR strip of the previous strip date (contract identities only), skipping a contract "
    "whose last trade date is on or before the event date. GE through 2022-06-06 (the repo's "
    "STIR_SWITCH, where SR3 cleared volume overtook GE), SR3 after: 'before SR3 trades' is read "
    "as 'before SR3 is the traded front-end contract' (SR3 listed in 2018 but was thin). "
    "dR = mean of the four legs' rate changes (100 - price) in bp; all four legs required.",
    "R14 classes: pure dovish dR < 0 and dE > 0; pure hawkish dR > 0 and dE < 0; information "
    "same nonzero sign; a zero dR or dE is unclassified; only pure shocks trade.",
    "R15 size filter: kinds = FOMC statement and Chair (speech and testimony pooled). Threshold "
    "= median |dR| of the previous (strictly earlier) up to 20 events of the kind, all classes; "
    "at least 8 previous events are required (the data begin in 2010-06: twenty would remove "
    "2010-2012 for FOMC). Traded when |dR| >= threshold.",
    "R16 FOMCSIGN trade: entry at t0 + 21m = close of the last bar ending at or before t0 + 21m "
    "of the panel front (the contract of that session's 15:00 mark); dovish +1 ZF; hawkish -1 ZT "
    "+1 ZN (USD 3k DV01 each, DV01-neutral); exit at the 15:00 mark of the fifth (S1 tenth) "
    "master session after the event session; an entry after 15:00 is first marked at the next "
    "session. Overlapping trades are all held.",
    "R17 admission (batch 16): development and validation net per trade > 0, development floored "
    "t >= 1, daily mean without the five best days > 0 in both, top calendar-year share <= 40% "
    "(development) and <= 60% (validation), correlation with the EOM-1 proxy (long ZN into the "
    "last three sessions of each month) < 0.3 on pooled development + validation; plus recent "
    "net > 0 (batch 31).",
    "R18 card pass = L0 gates on development (floored t >= 2, 2 of 3 sub-periods positive, gross "
    ">= 3x round trip, validation MDE <= development mean, at least 100 trades) and admission "
    "and CLOCKWF-1 daily correlation < 0.3 (2019-2024, frozen machine full book, test years "
    "2019-2024). Holm within each card across its arms per window (two-sided normal p of the "
    "floored t); a secondary never passes the card on its own.",
    "R19 seal: every reader is cut at 2024-12-31 (the GSW curve too, before any DV01) and the "
    "latest date loaded is recorded; --post-pass-read loads to 2026-11-30 and reports "
    "2025-01-01..2026-11-30 only.",
)

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """A row dated after the run's last readable date was loaded."""


def guard(name: str, days: Iterable[Any], end: date) -> None:
    """Raise ``SealError`` on a date after ``end``; record the latest date per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        return
    latest = max(vals)
    if latest > end:
        msg = f"{name}: row dated {latest} after the last readable date {end}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


@dataclass(frozen=True, slots=True, kw_only=True)
class Config:
    """Last readable date and the windows reported."""

    end: date
    windows: dict[str, tuple[date, date]]
    post_pass: bool
    out_name: str


def make_config(*, post_pass: bool = False) -> Config:
    """Default sealed run, or the post-pass read (only with the explicit flag)."""
    if post_pass:
        return Config(
            end=POSTPASS_END, windows=dict(POSTPASS_WINDOWS), post_pass=True, out_name=OUT_POSTPASS
        )
    return Config(end=SEAL_END, windows=dict(WINDOWS), post_pass=False, out_name=OUT_DEFAULT)


# ------------------------------------------------------------------ calendar and marks


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Master sessions (ZN 15:00 marks), ascending."""

    days: tuple[date, ...]
    pos: dict[date, int] = field(repr=False)
    month_rank: IntArray  # 0 = last session of its month, 1 = second-last, ...

    @property
    def n(self) -> int:
        """Number of sessions."""
        return len(self.days)


def make_calendar(days: Sequence[date]) -> Calendar:
    """Calendar with month-end ranks from ascending unique dates."""
    ds = tuple(days)
    if any(b <= a for a, b in itertools.pairwise(ds)):
        msg = "sessions must be ascending and unique"
        raise ValueError(msg)
    month = np.array([d.year * 12 + d.month for d in ds], dtype=np.int64)
    rank = np.zeros(len(ds), dtype=np.int64)
    for i in range(len(ds) - 2, -1, -1):
        rank[i] = rank[i + 1] + 1 if month[i] == month[i + 1] else 0
    return Calendar(days=ds, pos={d: i for i, d in enumerate(ds)}, month_rank=rank)


@dataclass(frozen=True, slots=True, kw_only=True)
class RootMarks:
    """One root's 15:00 marks on the master calendar (NaN / -1 where absent)."""

    root: str
    has: BoolArray
    inst: IntArray
    mark: FloatArray
    prev: FloatArray
    roll_out: BoolArray
    next_inst: IntArray
    next_px: FloatArray
    dv01: FloatArray


def root_marks(rows: pd.DataFrame, cal: Calendar, root: str) -> RootMarks:
    """Align marks of one root (harness columns) to the master calendar."""
    n = cal.n
    out = {
        "has": np.zeros(n, dtype=bool),
        "inst": np.full(n, -1, dtype=np.int64),
        "mark": np.full(n, np.nan),
        "prev": np.full(n, np.nan),
        "roll_out": np.zeros(n, dtype=bool),
        "next_inst": np.full(n, -1, dtype=np.int64),
        "next_px": np.full(n, np.nan),
        "dv01": np.full(n, np.nan),
    }
    idx = rows["session_date"].map(cal.pos)
    on = idx.notna().to_numpy()
    i = idx.to_numpy()[on].astype(np.int64)
    r = rows.loc[on]
    out["has"][i] = True
    out["inst"][i] = r["instrument_id"].to_numpy(dtype=np.int64)
    out["mark"][i] = r["mark_px"].to_numpy(dtype=float)
    out["prev"][i] = r["prev_px"].to_numpy(dtype=float)
    out["roll_out"][i] = r["roll_out"].to_numpy(dtype=bool)
    out["next_inst"][i] = r["next_instrument_id"].fillna(-1).to_numpy(dtype=np.int64)
    out["next_px"][i] = r["next_px"].to_numpy(dtype=float)
    if "dv01_bp" in r:
        out["dv01"][i] = r["dv01_bp"].to_numpy(dtype=float)
    return RootMarks(root=root, **out)


def returns_on_calendar(rm: RootMarks) -> FloatArray:
    """Price return into each master session (0 where absent or a roll gap; ruling R2)."""
    r = rm.mark / rm.prev - 1.0
    return np.where(rm.has & np.isfinite(r), r, 0.0)


def load_treasury(cfg: Config) -> dict[str, pd.DataFrame]:
    """Harness 15:00 marks of the traded roots, GSW curve cut at the data end first (R19)."""
    gsw = load_gsw_curve()
    cut = pd.Timestamp(cfg.end + timedelta(days=1), tz="UTC")
    gsw = gsw.loc[pd.to_datetime(gsw["date"], utc=True) < cut]
    guard("gsw", gsw["date"], cfg.end)
    marks._gsw = lambda: gsw  # DV01s only from the cut curve
    version = marks.store.latest_version("rates_1m", DATA_DIR)
    out: dict[str, pd.DataFrame] = {}
    for root in TRADED:
        if cfg.post_pass:
            tm = marks._treasury_root(root, cfg.end, str(version))
        else:
            tm = marks.treasury_marks([root], sample="recent")
        tm = tm.loc[tm["session_date"] <= cfg.end].reset_index(drop=True)
        guard(f"marks:{root}", tm["session_date"], cfg.end)
        out[root] = tm
    return out


_ES_BARS_SQL: Final = """
SELECT session_date, instrument_id, sum(volume) AS vol,
    arg_max(close, ts_event) FILTER (
        WHERE hour(timezone('America/New_York', ts_event)) = 14
            AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
    ) AS px14
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN 2010 AND $y1 AND session_date <= $end
GROUP BY session_date, instrument_id
"""


def front_by_volume(daily: pd.DataFrame) -> pd.Series:
    """Front of each session = the previous session's volume leader (first: same day)."""
    lead = (
        daily.sort_values(["session_date", "vol", "instrument_id"], ascending=[True, False, True])
        .drop_duplicates("session_date")
        .set_index("session_date")["instrument_id"]
        .sort_index()
    )
    front = lead.shift(1)
    front.iloc[0] = lead.iloc[0]
    return front.astype(np.int64)


def load_es(cfg: Config) -> tuple[pd.DataFrame, pd.Series]:
    """ES 15:00 marks (held-contract returns, harness roll rule) and the front per session."""
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / "root=ES" / "**" / "*.parquet"
    with connect_utc() as con:
        df = con.execute(_ES_BARS_SQL, {"path": str(path), "y1": cfg.end.year, "end": cfg.end}).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    guard("es_1m", df["session_date"], cfg.end)
    front = front_by_volume(df)
    px = df.dropna(subset=["px14"])
    key = pd.MultiIndex.from_arrays([px["session_date"], px["instrument_id"].astype(np.int64)])
    lookup = pd.Series(px["px14"].to_numpy(dtype=float), index=key)
    rows = pd.DataFrame({"session_date": front.index, "instrument_id": front.to_numpy()})
    rows["mark_px"] = lookup.reindex(
        pd.MultiIndex.from_arrays([rows["session_date"], rows["instrument_id"]])
    ).to_numpy()
    rows = rows.dropna(subset=["mark_px"]).reset_index(drop=True)
    rows["symbol"] = ""
    es = marks.held_contract_returns(rows, lookup)
    return es, front


# ------------------------------------------------------------------ trade arithmetic


@dataclass(frozen=True, slots=True, kw_only=True)
class Leg:
    """One leg of one trade: side, MTM pieces by session index, costs."""

    root: str
    side: float
    pieces: dict[int, float]  # session index -> gross bp (signed)
    first_mark: int
    exit_idx: int
    cost: float
    stress: float


def tick_points(root: str, day: date) -> float:
    """Minimum tick in price points on ``day`` (ruling R7)."""
    if root == "ZT" and day < ZT_TICK_CHANGE:
        return ZT_OLD_TICK
    return TICK[root]


def stress_rt(root: str, day: date, dv01_bp: float) -> float:
    """One tick plus USD 1.25 per contract, each side, round trip, yield bp (ruling R7)."""
    per_side_points = tick_points(root, day) + FEE_USD_SIDE / POINT_USD[root]
    return 2.0 * per_side_points * 100.0 / dv01_bp


def mtm_leg(
    rm: RootMarks,
    *,
    side: float,
    entry_inst: int,
    entry_px: float,
    dv01_bp: float,
    first_mark: int,
    exit_idx: int,
    roll_through: bool = False,
) -> tuple[dict[int, float], int] | None:
    """MTM pieces from entry to the exit mark and the number of rolls; None if not tradable.

    Primary rule (R6): one contract, so a roll before the exit makes the leg untradable. The
    reported roll-through sensitivity instead carries the leg into the next contract at the roll
    session's 15:00 mark (the harness rule) and the caller charges one more round trip per roll.
    """
    n = len(rm.has)
    if not (math.isfinite(entry_px) and math.isfinite(dv01_bp) and dv01_bp > 0):
        return None
    if exit_idx >= n or first_mark > exit_idx:
        return None
    pieces: dict[int, float] = {}
    prev, inst, rolls = entry_px, entry_inst, 0
    for j in range(first_mark, exit_idx + 1):
        if not rm.has[j] or rm.inst[j] != inst:
            return None
        pieces[j] = side * (rm.mark[j] - prev) * 100.0 / dv01_bp
        prev = rm.mark[j]
        if j < exit_idx and rm.roll_out[j]:
            if not roll_through or not math.isfinite(rm.next_px[j]):
                return None
            prev, inst, rolls = float(rm.next_px[j]), int(rm.next_inst[j]), rolls + 1
    return pieces, rolls


def leg_from_mark(
    rm: RootMarks, i: int, hold: int, side: float, *, cal: Calendar, rt: float
) -> Leg | None:
    """A leg entered at the 15:00 mark of session ``i`` and exited ``hold`` sessions later."""
    if not rm.has[i]:
        return None
    rolled = bool(rm.roll_out[i])
    inst = int(rm.next_inst[i]) if rolled else int(rm.inst[i])
    px = float(rm.next_px[i]) if rolled else float(rm.mark[i])
    dv = float(rm.dv01[i])
    p = mtm_leg(
        rm, side=side, entry_inst=inst, entry_px=px, dv01_bp=dv, first_mark=i + 1, exit_idx=i + hold
    )
    if p is None:
        return None
    return Leg(
        root=rm.root,
        side=side,
        pieces=p[0],
        first_mark=i,
        exit_idx=i + hold,
        cost=rt,
        stress=stress_rt(rm.root, cal.days[i], dv),
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One trade (one or two legs); book weight for the daily series."""

    entry_idx: int
    side: int  # +1 / -1 (REBALTH: long/short ZN; FOMCSIGN: +1 dovish, -1 hawkish)
    legs: tuple[Leg, ...]
    weight: float = 1.0
    tag: str = ""

    @property
    def gross(self) -> float:
        """Gross yield bp (sum of legs)."""
        return float(sum(sum(leg.pieces.values()) for leg in self.legs))

    @property
    def cost(self) -> float:
        """desk-v1 round trip, all legs."""
        return float(sum(leg.cost for leg in self.legs))

    @property
    def stress(self) -> float:
        """Stress round trip, all legs."""
        return float(sum(leg.stress for leg in self.legs))

    @property
    def exit_idx(self) -> int:
        """Exit mark session."""
        return max(leg.exit_idx for leg in self.legs)


def booked(trade: Trade, cost_col: str = "cost") -> dict[int, float]:
    """Daily net of one trade by session index (ruling R8), times the book weight."""
    out: dict[int, float] = {}
    for leg in trade.legs:
        c = leg.cost if cost_col == "cost" else leg.stress if cost_col == "stress" else 0.0
        for j, v in leg.pieces.items():
            out[j] = out.get(j, 0.0) + v
        out[leg.first_mark] = out.get(leg.first_mark, 0.0) - c / 2
        out[leg.exit_idx] = out.get(leg.exit_idx, 0.0) - c / 2
    return {k: trade.weight * v for k, v in out.items()}


# ------------------------------------------------------------------ REBALTH-1


def rebal_triggers(
    r_es: FloatArray, r_bond: FloatArray, month_rank: IntArray, delta: float, w_star: float = W_STAR
) -> tuple[FloatArray, IntArray]:
    """Drifted weight before any reset, and the trigger sign per session (ruling R3).

    ``r_es`` and ``r_bond`` are the 15:00-to-15:00 price returns into each session. Returns
    ``w`` (the drifted equity weight at the session's mark, before the reset) and ``sign``
    (+1: equities outperformed, rebalancers buy bonds -> long; -1 short; 0 no trigger).
    """
    n = len(r_es)
    w_pre = np.full(n, np.nan)
    sign = np.zeros(n, dtype=np.int64)
    w = w_star
    for i in range(n):
        if i > 0:
            e = w * (1.0 + r_es[i])
            b = (1.0 - w) * (1.0 + r_bond[i])
            w = e / (e + b)
        w_pre[i] = w
        if month_rank[i] == 0:
            w = w_star
        elif month_rank[i] >= NO_TRIGGER_LAST and abs(w - w_star) > delta:
            sign[i] = 1 if w > w_star else -1
            w = w_star
    return w_pre, sign


def rebal_trades(
    cal: Calendar,
    r_es: FloatArray,
    zn: RootMarks,
    traded: RootMarks,
    *,
    hold: int,
    rt: float,
    last_idx: int,
) -> tuple[list[Trade], dict[str, int]]:
    """Sub-book trades of the three thresholds (book weight 1/3 each; ruling R4)."""
    r_zn = returns_on_calendar(zn)
    trades: list[Trade] = []
    counts = {"triggers": 0, "skipped_roll_or_gap": 0, "dropped_after_data_end": 0}
    for delta in DELTAS:
        _, sign = rebal_triggers(r_es, r_zn, cal.month_rank, delta)
        for i in np.flatnonzero(sign):
            counts["triggers"] += 1
            if i + hold > last_idx:
                counts["dropped_after_data_end"] += 1
                continue
            leg = leg_from_mark(traded, int(i), hold, float(sign[i]), cal=cal, rt=rt)
            if leg is None:
                counts["skipped_roll_or_gap"] += 1
                continue
            trades.append(
                Trade(
                    entry_idx=int(i),
                    side=int(sign[i]),
                    legs=(leg,),
                    weight=1.0 / len(DELTAS),
                    tag=f"d{delta:.3f}",
                )
            )
    return trades, counts


# ------------------------------------------------------------------ FOMCSIGN-1 events


def _hhmm(text: str) -> int:
    t = str(text).strip().upper()
    if t.endswith(("AM", "PM")):
        hm, ampm = t[:-2].strip(), t[-2:]
        h, m = (int(x) for x in hm.split(":"))
        return (h % 12 + (12 if ampm == "PM" else 0)) * 60 + m
    h, m = (int(x) for x in t.split(":"))
    return h * 60 + m


def _read_csv(path: Path, date_col: str, end: date, *, skip_source: bool = False) -> pd.DataFrame:
    if skip_source:
        first = path.read_text().split("\n", 1)[0]
        if not first.startswith("# source"):
            msg = f"{path.name}: expected a '# source' first line"
            raise ValueError(msg)
        df = pd.read_csv(path, skiprows=1, dtype=str)
    else:
        df = pd.read_csv(path, dtype=str)
    df[date_col] = pd.to_datetime(df[date_col]).dt.date
    df = df.loc[df[date_col] <= end].reset_index(drop=True)
    guard(f"csv:{path.name}", df[date_col], end)
    return df


def release_times(end: date) -> tuple[dict[date, list[int]], dict[date, list[int]]]:
    """Release minutes per date (ruling R11) and the FOMC statement minutes per date."""
    cal_dir, ev_dir = REPO_ROOT / "configs" / "calendars", REPO_ROOT / "configs" / "events"
    rel: dict[date, list[int]] = {}

    def add(d: date, m: int) -> None:
        rel.setdefault(d, []).append(m)

    bls = _read_csv(ev_dir / "us_bls_0830_2009_2026.csv", "date", end)
    for d, t in zip(bls["date"], bls["time_et"], strict=True):
        add(d, _hhmm(t))
    ten = _read_csv(ev_dir / "us_1000_rule_releases.csv", "date", end)
    for d, t in zip(ten["date"], ten["time_et"], strict=True):
        add(d, _hhmm(t))
    auc = _read_csv(cal_dir / "treasury_auctions_notes_bonds.csv", "auction_date", end)
    auc = auc.loc[auc["floating_rate"].eq("No") & auc["closing_time_comp"].notna()]
    for d, t in zip(auc["auction_date"], auc["closing_time_comp"], strict=True):
        add(d, _hhmm(t))
    fe = _read_csv(cal_dir / "fomc_events.csv", "date", end)
    stmt: dict[date, list[int]] = {}
    for d, t in zip(fe["date"], fe["statement_et"], strict=True):
        add(d, _hhmm(t))
        stmt.setdefault(d, []).append(_hhmm(t))
    fd = _read_csv(cal_dir / "fomc_dates.csv", "date", end)
    for d in fd.loc[fd["kind"].eq("minutes"), "date"]:
        add(d, 14 * 60)
    return rel, stmt


def excluded(day: date, t0: int, rel: Mapping[date, Sequence[int]], own: int | None) -> bool:
    """A release in [t0 - 10m, t0 + 25m] other than the event's own statement (ruling R11)."""
    for r in rel.get(day, ()):
        if own is not None and r == own:
            continue
        if t0 - PRE_MIN <= r <= t0 + EXCL_AFTER:
            return True
    return False


def event_list(cfg: Config, cal: Calendar) -> tuple[pd.DataFrame, dict[str, int]]:
    """Eligible FOMC statement and Chair events (rulings R10, R11)."""
    rel, _ = release_times(cfg.end)
    counts: dict[str, int] = {}
    rows: list[dict[str, Any]] = []
    fe = _read_csv(REPO_ROOT / "configs" / "calendars" / "fomc_events.csv", "date", cfg.end)
    fe = fe.loc[fe["scheduled"].eq("1")]
    counts["fomc_scheduled"] = len(fe)
    for d, t in zip(fe["date"], fe["statement_et"], strict=True):
        t0 = _hhmm(t)
        if d not in cal.pos:
            counts["fomc_not_session"] = counts.get("fomc_not_session", 0) + 1
            continue
        if not DAY_START <= t0 < DAY_END:
            counts["fomc_outside_hours"] = counts.get("fomc_outside_hours", 0) + 1
            continue
        if excluded(d, t0, rel, own=t0):
            counts["fomc_release_excluded"] = counts.get("fomc_release_excluded", 0) + 1
            continue
        rows.append({"day": d, "t0": t0, "kind": "fomc"})
    sp = _read_csv(
        DATA_DIR / "speeches" / "fed_board_speeches.csv", "date", cfg.end, skip_source=True
    )
    sp = sp.loc[sp["role"].eq("Chair")]
    counts["chair_rows"] = len(sp)
    ok = (
        sp["time_usable"].eq("True") & sp["in_blackout"].eq("False") & sp["prerecorded"].eq("False")
    )
    counts["chair_flag_excluded"] = int((~ok).sum())
    sp = sp.loc[ok]
    seen: set[tuple[date, int]] = set()
    near = 0
    for d, t in zip(sp["date"], sp["time_et"], strict=True):
        t0 = _hhmm(t)
        if (d, t0) in seen:
            counts["chair_duplicate"] = counts.get("chair_duplicate", 0) + 1
            continue
        seen.add((d, t0))
        if d not in cal.pos:
            counts["chair_not_session"] = counts.get("chair_not_session", 0) + 1
            continue
        if not DAY_START <= t0 < DAY_END:
            counts["chair_outside_hours"] = counts.get("chair_outside_hours", 0) + 1
            continue
        if excluded(d, t0, rel, own=None):
            counts["chair_release_excluded"] = counts.get("chair_release_excluded", 0) + 1
            continue
        if 8 * 60 + 5 <= t0 <= 8 * 60 + 40 or 9 * 60 + 35 <= t0 <= 10 * 60 + 10:
            near += 1
        rows.append({"day": d, "t0": t0, "kind": "chair"})
    counts["chair_kept_near_0830_or_1000"] = near
    ev = pd.DataFrame(rows).sort_values(["day", "t0"], kind="stable").reset_index(drop=True)
    return ev, counts


@dataclass(frozen=True, slots=True, kw_only=True)
class Bars:
    """1-minute bars of one root keyed by (session date, instrument): bar-start minute, close."""

    data: dict[tuple[date, int], tuple[IntArray, FloatArray]]


_BARS_SQL: Final = """
SELECT b.session_date, b.instrument_id,
    60 * hour(timezone('America/New_York', b.{ts})) + minute(timezone('America/New_York', b.{ts}))
        AS m,
    b.close
FROM read_parquet($path, hive_partitioning = true) b
SEMI JOIN need USING (session_date, instrument_id)
WHERE b.year BETWEEN 2010 AND $y1 AND b.session_date <= $end
    AND CAST(timezone('America/New_York', b.{ts}) AS DATE) = b.session_date
    AND hour(timezone('America/New_York', b.{ts})) BETWEEN 6 AND 16
"""


def load_bars(path: Path, ts: str, need: pd.DataFrame, end: date) -> Bars:
    """Bars of the (session_date, instrument_id) pairs in ``need`` (06:00-16:59 New York)."""
    need = need.assign(instrument_id=need["instrument_id"].astype(np.uint32)).drop_duplicates()
    with connect_utc() as con:
        con.register("need", need)
        df = con.execute(
            _BARS_SQL.format(ts=ts),
            {"path": str(path / "**" / "*.parquet"), "y1": end.year, "end": end},
        ).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    guard(f"bars:{path.name}", df["session_date"], end)
    df = df.sort_values(["session_date", "instrument_id", "m"], kind="stable")
    data: dict[tuple[date, int], tuple[IntArray, FloatArray]] = {}
    for (d, i), g in df.groupby(["session_date", "instrument_id"], sort=False):
        data[(d, int(i))] = (g["m"].to_numpy(dtype=np.int64), g["close"].to_numpy(dtype=float))
    return Bars(data=data)


def price_at(bars: Bars, day: date, inst: int, t: int) -> tuple[float, int]:
    """Close of the last bar ending at or before ``t`` (start <= t - 1), not older than 60 min.

    Returns ``(price, bar_start_minute)``; ``(nan, -1)`` when missing (ruling R12).
    """
    got = bars.data.get((day, inst))
    if got is None:
        return math.nan, -1
    m, c = got
    k = int(np.searchsorted(m, t - 1, side="right")) - 1
    if k < 0 or m[k] < t - STALE_MIN:
        return math.nan, -1
    return float(c[k]), int(m[k])


@dataclass(frozen=True, slots=True, kw_only=True)
class Shock:
    """Signal inputs of one event (no prices kept beyond the changes)."""

    d_r_bp: float
    d_e: float
    last_bar_start: int  # latest bar start the signal read (minute of the New York day)


def shock(es: Bars, pack: Bars, day: date, t0: int, *, es_inst: int, legs: Sequence[int]) -> Shock:
    """Pack rate change dR (bp) and ES return dE, t0 - 10m to t0 + 20m (rulings R12, R13)."""
    pre, post = t0 - PRE_MIN, t0 + POST_MIN
    e0, s0 = price_at(es, day, es_inst, pre)
    e1, s1 = price_at(es, day, es_inst, post)
    starts = [s0, s1]
    changes: list[float] = []
    for leg in legs:
        p0, a = price_at(pack, day, leg, pre)
        p1, b = price_at(pack, day, leg, post)
        starts += [a, b]
        changes.append(-(p1 - p0) * 100.0)  # rate = 100 - price, percent -> bp
    d_r = float(np.mean(changes)) if len(legs) == PACK_N else math.nan
    d_e = e1 / e0 - 1.0 if e0 > 0 else math.nan
    return Shock(d_r_bp=d_r, d_e=d_e, last_bar_start=max(starts))


def classify(d_r: float, d_e: float) -> str:
    """Pure dovish / pure hawkish / information / none (ruling R14)."""
    if not (math.isfinite(d_r) and math.isfinite(d_e)) or d_r == 0 or d_e == 0:
        return "none"
    if d_r < 0 < d_e:
        return "dovish"
    if d_r > 0 > d_e:
        return "hawkish"
    return "information"


def size_pass(abs_dr: Sequence[float]) -> list[bool | None]:
    """Per event: |dR| >= median of the previous up to 20 (None: fewer than 8 earlier; R15)."""
    out: list[bool | None] = []
    for i, x in enumerate(abs_dr):
        prior = abs_dr[max(0, i - SIZE_LOOKBACK) : i]
        out.append(None if len(prior) < SIZE_MIN_PRIOR else bool(x >= float(np.median(prior))))
    return out


def pack_legs_for(strips: pd.DataFrame, days: Sequence[date]) -> dict[date, tuple[str, list[int]]]:
    """Front-year pack (root, instrument ids) per event date from the previous strip date (R13)."""
    out: dict[date, tuple[str, list[int]]] = {}
    for d in days:
        root = "GE" if d <= STIR_SWITCH else "SR3"
        s = strips.loc[strips["root"].eq(root) & (strips["trade_date"] < d)]
        if s.empty:
            continue
        prev = s["trade_date"].max()
        q = s.loc[
            s["trade_date"].eq(prev)
            & s["forward_position"].notna()
            & (s["last_trade_date"].isna() | (s["last_trade_date"] > d))
        ].sort_values("forward_position")
        ids = q["instrument_id"].astype(np.int64).tolist()[:PACK_N]
        if len(ids) == PACK_N:
            out[d] = (root, ids)
    return out


def load_strips(cfg: Config) -> pd.DataFrame:
    """Quarterly GE / SR3 strip rows (identities) through the data end."""
    parts = []
    for root, a, b in (
        ("GE", date(2010, 1, 1), STIR_SWITCH + timedelta(days=1)),
        ("SR3", date(2022, 1, 1), cfg.end + timedelta(days=1)),
    ):
        s = read_stir_strip(root, a, b)
        s = s.loc[s["family"].eq("quarterly")].copy()
        s["trade_date"] = pd.to_datetime(s["trade_date"]).dt.date
        s["last_trade_date"] = pd.to_datetime(s["last_trade_date"]).dt.date
        s = s.loc[s["trade_date"] <= cfg.end]
        guard(f"strip:{root}", s["trade_date"], cfg.end)
        parts.append(
            s[["trade_date", "instrument_id", "forward_position", "last_trade_date"]].assign(
                root=root
            )
        )
    return pd.concat(parts, ignore_index=True)


@dataclass(frozen=True, slots=True, kw_only=True)
class EventTable:
    """Events with their shock, class, size flag and entry prices of the traded fronts."""

    frame: pd.DataFrame


def build_events(
    cfg: Config, cal: Calendar, tm: Mapping[str, RootMarks], es_front: pd.Series
) -> tuple[EventTable, dict[str, int]]:
    """Events, shocks and entry prices (all signal reads end at t0 + 20m)."""
    ev, counts = event_list(cfg, cal)
    strips = load_strips(cfg)
    legs = pack_legs_for(strips, sorted(set(ev["day"])))
    es_need = pd.DataFrame(
        {
            "session_date": ev["day"],
            "instrument_id": [int(es_front.get(d, -1)) for d in ev["day"]],
        }
    )
    es = load_bars(DATA_DIR / "norm" / "v1" / "ohlcv-1m" / "root=ES", "ts_event", es_need, cfg.end)
    pack_bars: dict[str, Bars] = {}
    for root in ("GE", "SR3"):
        rows = [(d, i) for d, (r, ids) in legs.items() if r == root for i in ids]
        need = pd.DataFrame(rows, columns=["session_date", "instrument_id"])
        pack_bars[root] = load_bars(
            DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}", "ts_event", need, cfg.end
        )
    version = marks.store.latest_version("rates_1m", DATA_DIR)
    entry_bars: dict[str, Bars] = {}
    for root in ("ZT", "ZF", "ZN"):
        rm = tm[root]
        need = pd.DataFrame(
            {
                "session_date": ev["day"],
                "instrument_id": [int(rm.inst[cal.pos[d]]) for d in ev["day"]],
            }
        )
        entry_bars[root] = load_bars(
            DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}", "ts", need, cfg.end
        )
    out: list[dict[str, Any]] = []
    for d, t0, kind in zip(ev["day"], ev["t0"], ev["kind"], strict=True):
        row: dict[str, Any] = {"day": d, "t0": int(t0), "kind": kind, "idx": cal.pos[d]}
        if d not in legs:
            row |= {"d_r": math.nan, "d_e": math.nan, "last_bar": -1, "pack_root": ""}
        else:
            root, ids = legs[d]
            s = shock(es, pack_bars[root], d, int(t0), es_inst=int(es_front.get(d, -1)), legs=ids)
            row |= {"d_r": s.d_r_bp, "d_e": s.d_e, "last_bar": s.last_bar_start, "pack_root": root}
        for root in ("ZT", "ZF", "ZN"):
            px, _ = price_at(entry_bars[root], d, int(tm[root].inst[cal.pos[d]]), t0 + ENTRY_MIN)
            row[f"entry_{root}"] = px
        out.append(row)
    frame = pd.DataFrame(out)
    frame["cls"] = [classify(a, b) for a, b in zip(frame["d_r"], frame["d_e"], strict=True)]
    frame["size_ok"] = None
    for kind in ("fomc", "chair"):
        sel = frame["kind"].eq(kind) & np.isfinite(frame["d_r"]) & np.isfinite(frame["d_e"])
        flags = size_pass(frame.loc[sel, "d_r"].abs().tolist())
        frame.loc[sel, "size_ok"] = pd.Series(flags, index=frame.index[sel], dtype=object)
    counts["events_without_shock"] = int((~np.isfinite(frame["d_r"] + frame["d_e"])).sum())
    return EventTable(frame=frame), counts


def fomc_trades(
    events: EventTable,
    cal: Calendar,
    tm: Mapping[str, RootMarks],
    rts: Mapping[str, float],
    *,
    hold: int,
    kinds: Sequence[str],
    last_idx: int,
    roll_through: bool = False,
) -> tuple[list[Trade], dict[str, int]]:
    """Trades of pure shocks that pass the size filter (ruling R16)."""
    trades: list[Trade] = []
    counts = {"signals": 0, "skipped_roll_or_gap": 0, "dropped_after_data_end": 0}
    f = events.frame
    sel = f["kind"].isin(kinds) & f["cls"].isin(["dovish", "hawkish"]) & f["size_ok"].eq(True)
    for _, e in f.loc[sel].iterrows():
        counts["signals"] += 1
        i = int(e["idx"])
        exit_idx = i + hold
        if exit_idx > last_idx:
            counts["dropped_after_data_end"] += 1
            continue
        first = i if int(e["t0"]) + ENTRY_MIN <= MARK_MIN else i + 1
        spec = [("ZF", 1.0)] if e["cls"] == "dovish" else [("ZT", -1.0), ("ZN", 1.0)]
        legs: list[Leg] = []
        for root, side in spec:
            rm = tm[root]
            px = float(e[f"entry_{root}"])
            dv = float(rm.dv01[i])
            p = mtm_leg(
                rm,
                side=side,
                entry_inst=int(rm.inst[i]),
                entry_px=px,
                dv01_bp=dv,
                first_mark=first,
                exit_idx=exit_idx,
                roll_through=roll_through,
            )
            if p is None:
                break
            counts["rolled_legs"] = counts.get("rolled_legs", 0) + p[1]
            legs.append(
                Leg(
                    root=root,
                    side=side,
                    pieces=p[0],
                    first_mark=first,
                    exit_idx=exit_idx,
                    cost=rts[root] * (1 + p[1]),
                    stress=stress_rt(root, cal.days[i], dv) * (1 + p[1]),
                )
            )
        if len(legs) != len(spec):
            counts["skipped_roll_or_gap"] += 1
            continue
        trades.append(
            Trade(
                entry_idx=i,
                side=1 if e["cls"] == "dovish" else -1,
                legs=tuple(legs),
                tag=str(e["kind"]),
            )
        )
    return trades, counts


# ------------------------------------------------------------------ statistics


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    v = np.asarray(x, dtype=float)
    n = len(v)
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> float:
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (ruling R9)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def r4(x: float) -> float:
    """Round for JSON (NaN kept as NaN; written as null)."""
    return round(float(x), 4) if math.isfinite(float(x)) else math.nan


def p_two(t: float) -> float:
    """Two-sided normal p of a t."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values (finite inputs only)."""
    items = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = r4(run)
    return out


def window_idx(cal: Calendar, lo: date, hi: date) -> IntArray:
    """Session indices of a window."""
    return np.array([i for i, d in enumerate(cal.days) if lo <= d <= hi], dtype=np.int64)


def daily_net(
    trades: Sequence[Trade], sessions: IntArray, n: int, cost_col: str = "cost"
) -> tuple[FloatArray, IntArray]:
    """Daily series of the trades on ``sessions`` plus their exit sessions (ruling R8)."""
    full = np.zeros(n)
    used = np.zeros(n, dtype=bool)
    used[sessions] = True
    for t in trades:
        for j, v in booked(t, cost_col).items():
            full[j] += v
            used[j] = True
    idx = np.flatnonzero(used).astype(np.int64)
    return full[idx], idx


def full_daily(trades: Sequence[Trade], n: int, cost_col: str = "cost") -> FloatArray:
    """Daily series of all trades on the whole calendar."""
    out = np.zeros(n)
    for t in trades:
        for j, v in booked(t, cost_col).items():
            out[j] += v
    return out


def window_stats(trades: Sequence[Trade], cal: Calendar, lo: date, hi: date) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only)."""
    sess = window_idx(cal, lo, hi)
    tr = [t for t in trades if lo <= cal.days[t.entry_idx] <= hi]
    n = len(tr)
    out: dict[str, Any] = {"trades": n, "sessions": len(sess)}
    if n == 0 or len(sess) == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    gross = np.array([t.gross for t in tr])
    cost = np.array([t.cost for t in tr])
    stress = np.array([t.stress for t in tr])
    net = gross - cost
    daily, _ = daily_net(tr, sess, cal.n)
    daily_s, _ = daily_net(tr, sess, cal.n, "stress")
    daily_g, _ = daily_net(tr, sess, cal.n, "none")
    years = np.array([cal.days[t.entry_idx].year for t in tr])
    total = float(net.sum())
    by_year = {
        str(y): {
            "n": int((years == y).sum()),
            "net": r4(float(net[years == y].mean())),
            "share": r4(float(net[years == y].sum()) / total) if total > 0 else math.nan,
        }
        for y in sorted(set(years.tolist()))
    }
    shares = (
        [float(net[years == y].sum()) / total for y in set(years.tolist())] if total > 0 else []
    )
    srt = np.sort(daily)
    ex5 = srt[: max(len(srt) - BEST_N, 0)]
    side = np.array([t.side for t in tr])
    out |= {
        "gross": r4(float(gross.mean())),
        "net": r4(float(net.mean())),
        "gross_over_rt": r4(float(gross.mean() / cost.mean())),
        "net_stress": r4(float((gross - stress).mean())),
        "stress_round_trip": r4(float(stress.mean())),
        "t_floored": r4(floored_t(daily)),
        "t_floored_gross": r4(floored_t(daily_g)),
        "t_floored_stress": r4(floored_t(daily_s)),
        "sd_net_trade": r4(float(net.std(ddof=1))) if n > 1 else math.nan,
        "hit_rate": r4(float((net > 0).mean())),
        "daily_sessions": len(daily),
        "daily_mean": r4(float(daily.mean())),
        "daily_mean_ex_best5": r4(float(ex5.mean())) if len(ex5) else math.nan,
        "sharpe_annual": r4(float(daily.mean() / daily.std(ddof=1) * math.sqrt(252)))
        if daily.std(ddof=1) > 0
        else math.nan,
        "trades_per_year": r4(n / (len(sess) / 252.0)),
        "max_year_share": r4(max(shares)) if shares else math.nan,
        "by_year": by_year,
        "long": {
            "n": int((side > 0).sum()),
            "net": r4(float(net[side > 0].mean())) if (side > 0).any() else math.nan,
        },
        "short": {
            "n": int((side < 0).sum()),
            "net": r4(float(net[side < 0].mean())) if (side < 0).any() else math.nan,
        },
    }
    return out


def subperiods(trades: Sequence[Trade], cal: Calendar) -> dict[str, float]:
    """Development net per trade by sub-period (entry date)."""
    out: dict[str, float] = {}
    for k, (a, b) in SUBPERIODS.items():
        v = [t.gross - t.cost for t in trades if a <= cal.days[t.entry_idx] <= b]
        out[k] = r4(float(np.mean(v))) if v else math.nan
    return out


def l0_gates(dev: Mapping[str, Any], sub: Mapping[str, float]) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling R18)."""
    if dev["trades"] == 0:
        return {"pass": False, "verdict": "no trades", "gates": {}}
    pos = sum(1 for v in sub.values() if math.isfinite(v) and v > 0)
    tpy = dev["trades_per_year"]
    sd = dev.get("sd_net_trade", math.nan)
    mde = 2.0 * sd / math.sqrt(4.0 * tpy) if tpy and math.isfinite(sd) else math.nan
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= dev["net"]),
        "trades_ge_100": dev["trades"] >= UNDERPOWERED_N,
    }
    ok = all(g.values())
    return {"gates": g, "val_mde": r4(mde), "pass": ok, "verdict": "pass" if ok else "fail"}


def admission(st: Mapping[str, Mapping[str, Any]], eom_corr: float) -> dict[str, Any]:
    """Batch 16 admission plus the recent check (ruling R17)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return bool(isinstance(x, float | int) and math.isfinite(x) and x > 0)

    def le(x: Any, cap: float) -> bool:
        return bool(isinstance(x, float | int) and math.isfinite(x) and x <= cap)

    c = {
        "dev_net_gt_0": pos(dev.get("net")),
        "val_net_gt_0": pos(val.get("net")),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5")),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5")),
        "dev_year_share_le_40": le(dev.get("max_year_share"), ADMIT_DEV_SHARE),
        "val_year_share_le_60": le(val.get("max_year_share"), ADMIT_VAL_SHARE),
        "eom_corr_lt_0p3": bool(math.isfinite(eom_corr) and eom_corr < ADMIT_CORR),
    }
    return {
        "checks": c,
        "batch16_admitted": all(c.values()),
        "recent_net_gt_0": pos(rec.get("net")),
        "eom_corr_devval": r4(eom_corr),
    }


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN when either is constant)."""
    if len(a) < 3 or a.std() == 0 or b.std() == 0:
        return math.nan
    return float(np.corrcoef(a, b)[0, 1])


def eom_proxy(cal: Calendar, zn: RootMarks) -> FloatArray:
    """EOM-1 proxy: long ZN return into the last three sessions of each month (ruling R17)."""
    r = np.where(zn.has, (zn.mark - zn.prev) * 100.0 / np.roll(zn.dv01, 1), 0.0)
    r = np.where(np.isfinite(r), r, 0.0)
    r[0] = 0.0
    return np.where(cal.month_rank <= 2, r, 0.0)


# ------------------------------------------------------------------ CLOCKWF-1


def _load_frozen() -> ModuleType:
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b49e", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> pd.Series:
    """CLOCKWF-1 full-book daily net, test years 2019-2024, frozen machine (sealed run)."""
    if hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest() != FROZEN_SHA:
        msg = "the frozen CLOCKWF-1 machine changed"
        raise RuntimeError(msg)
    f = _load_frozen()
    cfg = f.make_config(CORR_YEARS, post_pass=False)
    inp = f.load_inputs(cfg)
    m = f.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=CORR_YEARS,
        lag=f.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    for k, v in f.LOADED.items():
        LOADED[f"clockwf1:{k}"] = v
    s = pd.Series(m.net["full"], index=list(inp.cal.days))
    return s.loc[[d.year in CORR_YEARS for d in s.index]]


# ------------------------------------------------------------------ run


def arm_trades(
    cfg: Config,
) -> tuple[Calendar, dict[str, dict[str, list[Trade]]], dict[str, Any], RootMarks]:
    """Load everything and build the trades of every arm."""
    raw = load_treasury(cfg)
    cal = make_calendar(sorted(set(raw["ZN"]["session_date"])))
    tm = {r: root_marks(raw[r], cal, r) for r in TRADED}
    es_rows, es_front = load_es(cfg)
    es = root_marks(es_rows.assign(dv01_bp=np.nan), cal, "ES")
    r_es = returns_on_calendar(es)
    desk = desk_cost.load()
    rts = {r: float(desk[r].round_trip_bp(K_DV01)) for r in TRADED}
    last = cal.n - 1
    info: dict[str, Any] = {"sessions": cal.n, "es_sessions_with_mark": int(es.has.sum())}
    arms: dict[str, dict[str, list[Trade]]] = {"REBALTH-1": {}, "FOMCSIGN-1": {}, SENS_CARD: {}}
    rb_counts: dict[str, Any] = {}
    for arm, root, hold in (("H1", "ZN", 1), ("S1", "ZN", 3), ("S2", "ZB", 1)):
        tr, c = rebal_trades(cal, r_es, tm["ZN"], tm[root], hold=hold, rt=rts[root], last_idx=last)
        arms["REBALTH-1"][arm] = tr
        rb_counts[arm] = c
    info["rebalth_counts"] = rb_counts
    events, ev_counts = build_events(cfg, cal, tm, es_front)
    f = events.frame
    if (f["last_bar"] > f["t0"] + POST_MIN - 1).any():
        msg = "a signal read a bar starting after t0 + 19m"
        raise AssertionError(msg)
    info["event_filters"] = ev_counts
    info["event_classes"] = event_class_counts(f, cal, cfg.windows)
    fs_counts: dict[str, Any] = {}
    for arm, hold, kinds in (
        ("H1", HOLD_H1, ("fomc", "chair")),
        ("S1", HOLD_S1, ("fomc", "chair")),
        ("S2", HOLD_H1, ("fomc",)),
        ("S3", HOLD_H1, ("chair",)),
    ):
        tr, c = fomc_trades(events, cal, tm, rts, hold=hold, kinds=kinds, last_idx=last)
        arms["FOMCSIGN-1"][arm] = tr
        fs_counts[arm] = c
        tr, c = fomc_trades(
            events, cal, tm, rts, hold=hold, kinds=kinds, last_idx=last, roll_through=True
        )
        arms[SENS_CARD][f"{arm}roll"] = tr
        fs_counts[f"{arm}roll"] = c
    info["fomcsign_counts"] = fs_counts
    return cal, arms, info, tm["ZN"]


def event_class_counts(
    f: pd.DataFrame, cal: Calendar, windows: Mapping[str, tuple[date, date]]
) -> dict[str, Any]:
    """Event counts by kind and class per window, and traded (size filter) counts."""
    out: dict[str, Any] = {}
    for w, (lo, hi) in windows.items():
        sub = f.loc[[lo <= d <= hi for d in f["day"]]]
        out[w] = {}
        for kind in ("fomc", "chair"):
            k = sub.loc[sub["kind"].eq(kind)]
            cls = {c: int(k["cls"].eq(c).sum()) for c in ("dovish", "hawkish", "information")}
            cls["unclassified"] = int(k["cls"].eq("none").sum())
            pure = k["cls"].isin(["dovish", "hawkish"])
            cls["pure_passing_size"] = int((pure & k["size_ok"].eq(True)).sum())
            cls["size_warmup"] = int(k["size_ok"].isna().sum())
            cls["events"] = len(k)
            out[w][kind] = cls
    del cal
    return out


def run(cfg: Config) -> dict[str, Any]:
    """The screen (default sealed run or the post-pass read)."""
    cal, arms, info, zn = arm_trades(cfg)
    eom = eom_proxy(cal, zn)
    cw = None if cfg.post_pass else clockwf1_book()
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cost_id": COST_ID,
        "unit": "yield bp per USD 3k DV01 per leg; book daily = sub-book mean (REBALTH-1)",
        "post_pass_read": cfg.post_pass,
        "rulings": list(RULINGS),
        "data": info,
        "cards": {},
    }
    for card, arm_map in arms.items():
        cres: dict[str, Any] = {}
        for arm, trades in arm_map.items():
            st = {w: window_stats(trades, cal, lo, hi) for w, (lo, hi) in cfg.windows.items()}
            a: dict[str, Any] = {"windows": st}
            full = full_daily(trades, cal.n)
            if not cfg.post_pass:
                sub = subperiods(trades, cal)
                a["subperiods_dev"] = sub
                a["l0"] = l0_gates(st["development"], sub)
                dv = np.array([d <= WINDOWS["validation"][1] for d in cal.days])
                dv &= np.array([d >= WINDOWS["development"][0] for d in cal.days])
                a["admission"] = admission(st, corr(full[dv], eom[dv]))
                assert cw is not None
                mine = pd.Series(full, index=list(cal.days)).reindex(cw.index).fillna(0.0)
                c = corr(mine.to_numpy(), cw.to_numpy(dtype=float))
                a["clockwf1_corr_2019_2024"] = r4(c)
                a["all_gates_pass"] = bool(
                    a["l0"]["pass"]
                    and a["admission"]["batch16_admitted"]
                    and a["admission"]["recent_net_gt_0"]
                    and math.isfinite(c)
                    and c < ADMIT_CORR
                )
            cres[arm] = a
        if card == SENS_CARD:
            results["sensitivity"] = cres
            continue
        for w in cfg.windows:
            ps = {arm: p_two(cres[arm]["windows"][w].get("t_floored", math.nan)) for arm in cres}
            adj = holm(ps)
            for arm in cres:
                cres[arm]["windows"][w]["holm_p"] = adj.get(arm, math.nan)
        if not cfg.post_pass:
            cres["card_pass"] = bool(cres["H1"]["all_gates_pass"])  # H1 alone decides (R18)
        results["cards"][card] = cres
    results["loaded_max_date"] = max(LOADED.values())
    results["loaded"] = dict(sorted(LOADED.items()))
    if not cfg.post_pass and results["loaded_max_date"] >= "2025-01-01":
        msg = "seal breached"
        raise SealError(msg)
    return results


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float | np.floating):
        return None if not math.isfinite(float(obj)) else float(obj)
    if isinstance(obj, np.integer | np.bool_):
        return obj.item()
    return obj


TRIAL_METRICS: Final = (
    ("trades", "count", "trades"),
    ("gross", "bp", "mean gross bp/trade"),
    ("net", "bp", "mean net bp/trade desk-v1 3k"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("gross_over_rt", "ratio", "mean gross / mean desk-v1 round trip"),
    ("net_stress", "bp", "mean net bp/trade, one tick + USD 1.25 per side stress"),
    ("sharpe_annual", "ratio", "annualised Sharpe of the daily net"),
)


def trial_rows(results: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only, status ok); sensitivity rows say so in the note."""
    rows: list[dict[str, Any]] = []
    groups = [(c, a, "") for c, a in results["cards"].items()]
    if "sensitivity" in results:
        groups.append(("FOMCSIGN-1", results["sensitivity"], "roll-through sensitivity, "))
    for card, arms, tag in groups:
        for arm, a in arms.items():
            if not isinstance(a, dict):
                continue
            for w, st in a["windows"].items():
                for metric, unit, note in TRIAL_METRICS:
                    v = st.get(metric)
                    if v is None or not math.isfinite(float(v)):
                        continue
                    rows.append(
                        {
                            "candidate_id": f"{card}/{arm}/{VARIANT}",
                            "run_id": RUN_ID,
                            "sample": w,
                            "metric": metric,
                            "value": float(v),
                            "unit": unit,
                            "n_obs": int(st["trades"]),
                            "cost_id": COST_ID,
                            "code": code,
                            "status": "ok",
                            "note": f"L0 batch 49 screen E: {tag}{note}",
                        }
                    )
    return rows


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Command line: ``--post-pass-read`` (default off)."""
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single later read (2025-01-01..2026-11-30); Claude only, after a pass",
    )
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the default screen, or the post-pass read when its flag is given."""
    args = parse_args(argv)
    cfg = make_config(post_pass=args.post_pass_read)
    results = _clean(run(cfg))
    (HERE / cfg.out_name).write_text(json.dumps(results, indent=1) + "\n")
    if not cfg.post_pass:
        rows = trial_rows(results, results["code_sha256"])
        (HERE / TRIALS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {cfg.out_name}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
