# ruff: noqa: PLR0915
"""CLOCKCASH-1 (L0 batch 45, screen I): the frozen CLOCKWF-1 machine on 12 cash Treasury spreads.

Pre-registration: ``research/signals/L0/batch_2026-12-09_b45_clockcash.md``. The machine is
``research/signals/L0/claude/b42_recon/clockwf1_frozen.py`` (imported unchanged; its sha256 is
asserted): calendar and clock code, ``leg_stats``, ``select_year`` (walk-forward choice, training NW
t with the automatic lag), ``size_year`` (equal risk, one scale a year), ``ledger`` (netting),
``period_stats`` and ``placebo_clocks``. This file adds only what the card changes: the cash
instruments on FedInvest end-of-day prices, the daily windows W1, W2, W4, W5, carry (accrual,
coupons, financing, SOMA fee on shorts) and the comparison with CLOCKWF-1's 2019-2024 book.

Run from the repository root::

    uv run --locked python research/signals/L0/claude/b45i/run_b45i.py

Everything read is dated on or before 2024-12-31 (``SEAL_END``); every input passes the frozen
``guard`` and the run fails if any input is later. Outputs are aggregates only (no price level, no
cost parameter): ``results.json`` and ``trials.jsonl`` in this folder.
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import tempfile
import time
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date
from pathlib import Path
from types import ModuleType
from typing import Any, Final

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.cashrv import financing, pnl, windows
from ustalpha.cashrv.marks import _published_par_curve
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data import cash, funding, store
from ustalpha.eval import desk_cost
from ustalpha.risk.dv01 import futures_dv01_bp_series
from ustalpha.screen.marks import held_contract_returns

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
FROZEN_PATH: Final = OUT.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
CARD: Final = "CLOCKCASH-1"
CANDIDATE: Final = "CLOCKCASH-1/H1/b45i"
RUN_ID: Final = "claude-r0-20261209"
COST_ID: Final = "desk-v1"
DATA_START: Final = date(2011, 7, 1)  # FedInvest history starts here
SEAL_END: Final = date(2024, 12, 31)  # last readable date (seal 2025-01-01)
TEST_YEARS: Final = tuple(range(2014, 2025))
PERIODS: Final[dict[str, tuple[int, ...]]] = {
    "2014-2018": tuple(range(2014, 2019)),
    "2019-2024": tuple(range(2019, 2025)),
}
SAMPLE_OF_PERIOD: Final = {"2014-2018": "development", "2019-2024": "validation"}
DECISION: Final = "2019-2024"
CW1_YEARS: Final = tuple(range(2019, 2025))
CW1_SHARPE_2019_2024: Final = 1.0405  # published: frozen default run (test years 2013-2024)
CASH_MARK_MIN: Final = 15 * 60 + 30  # FedInvest eod and the futures bar, about 15:30 New York
FUT_SQL_START: Final = date(2011, 6, 1)
CASH_SAMPLES: Final = ("presample", "development", "validation", "recent")
SOMA_FLOOR_BP: Final = 5  # fee above 5 bp (batch 18c, as b40a R13)
SOMA_CUTOFF_HOUR: Final = 13
PASS_CORR: Final = 0.3

TENORS: Final = (2, 5, 10, 30)
FUTURE_OF: Final = {2: "ZT", 5: "ZF", 10: "ZN", 30: "UB"}
FUTURES: Final = tuple(FUTURE_OF.values())
BASES: Final = (
    *(f"OTR{t}" for t in TENORS),
    *(f"OFF{t}" for t in TENORS),
    *FUTURES,
)
BASE_INDEX: Final = {b: i for i, b in enumerate(BASES)}
# +1 unit = USD 3k DV01; every instrument's legs sum to one unit of absolute DV01 (DV01-neutral)
INSTRUMENTS: Final[dict[str, tuple[tuple[str, float], ...]]] = {
    **{f"OTRvOFF{t}": ((f"OTR{t}", 0.5), (f"OFF{t}", -0.5)) for t in TENORS},
    **{f"BASIS{t}": ((f"OTR{t}", 0.5), (FUTURE_OF[t], -0.5)) for t in TENORS},
    "FLY2s5s10s": (("OTR2", 0.25), ("OTR5", -0.5), ("OTR10", 0.25)),
    "FLY5s10s30s": (("OTR5", 0.25), ("OTR10", -0.5), ("OTR30", 0.25)),
    "STEEP2s10s": (("OTR2", 0.5), ("OTR10", -0.5)),
    "STEEP10s30s": (("OTR10", 0.5), ("OTR30", -0.5)),
}
WINDOWS: Final[dict[str, tuple[int, int]]] = {  # (entry, exit) in sessions relative to D
    "W1": (-3, -1),
    "W2": (-1, 0),
    "W4": (0, 2),
    "W5": (2, 5),
}

DATA_RULINGS: Final = (
    "D1 Seal and reads. Every input is cut at 2024-12-31 at read time and passes the frozen "
    "guard(): FedInvest year partitions 2011-2024 (cash.prices to 2024-12-31), the auction file "
    "read with a pyarrow filter auction_date <= 2024-12-31, futures minute bars with "
    "session_date <= 2024-12-31, SOFR/EFFR partitions 2011-2024 filtered to date <= 2024-12-31, "
    "SOMA lending through the library's per-sample readers (2011-07-01..2024-12-31), the GSW par "
    "curve streamed by the cash library and stopped at its last row for 2024-12-31. The frozen "
    "calendar CSVs and the OPS-1 buyback file are parsed whole and cut on load (the frozen code, "
    "unchanged). The CLOCKWF-1 comparison book is the frozen loader's own sealed read (test years "
    "2019-2024). No post-pass read.",
    "D2 Sessions. Master sessions = FedInvest price dates 2011-07-01..2024-12-31 on which nominal "
    "coupon securities carry an end-of-day price (eod_px). FedInvest dates that a bond-holiday "
    "list marks closed (NFP Good Fridays, two Veterans Day Fridays, 2021-06-18, 2021-12-31) are "
    "kept: the card's windows are on FedInvest eod. Weekdays without eod prices (2012-10-30, "
    "2014-09-12, 2014-11-21, 2018-12-05) are not sessions; a return spans them. Session "
    "arithmetic (D-3, D+5, month end, the 15th) is on this calendar; a clock date that is not a "
    "session is dropped (counted).",
    "D3 On-the-run. For each tenor (2, 5, 10, 30 years) the issues are the original new issues of "
    "that original term in the auction file (reopenings never start an issue; notes and bonds "
    "pooled; 30 = terms that round to 30, as cash.on_the_run_history). The tradable on-the-run on "
    "session i is the newest such issue whose first FedInvest eod price is on or before i. "
    "FedInvest prices no when-issued security, so the switch date is the new issue's first price "
    "date, which is its issue date for every issue of 2011-2024 (census); between auction and "
    "issue the previous issue stays on the run. First off-the-run = the new issue auctioned just "
    "before the current on-the-run. On a switch session the position rolls at that eod: the leg "
    "held into the mark is sold and the new identity bought (two cash orders, like a futures "
    "roll), so the 'as of each date' status is followed inside a window.",
    "D4 Missing legs. A leg's price on a session is usable only if eod_px exists and passes the "
    "cash library's mark check (pnl._cash_marks: the 11:15-11:45 survey was public by 15:30 and "
    "the "
    "eod yield is within 10 bp of the survey mid yield). An unusable price makes the leg's return "
    "into and out of that session unknown; an event whose window has an unknown return or an "
    "unusable entry/exit price on any leg is not valid (it is neither trained on nor traded). A "
    "missing first off-the-run is treated the same way (no substitute issue).",
    "D5 Futures. ZT, ZF, ZN and UB; mark = close of the last one-minute bar starting 15:00-15:29 "
    "New York (the bar that closes at 15:30) of the rates_1m panel's front contract on each master "
    "session. Marks on non-sessions are ignored; a session without such a bar has no mark and the "
    "next return spans it in one contract. Rolls follow the panel's front: on the last session "
    "before the front changes, the position moves to the next contract at that session's 15:30 "
    "bar of the next contract (norm ohlcv-1m), screen.marks.held_contract_returns; a return never "
    "spans two contracts and a roll without the next contract's bar is a roll gap (unknown "
    "return). "
    "Two futures orders per roll. Futures DV01: ustalpha.risk.dv01 synthetic CTD from the GSW par "
    "curve published by the session (the cash library's convention), at the previous mark.",
    "D6 The 30-year leg. The 30-year on-the-run bond is hedged with UB (Ultra Bond), as the card "
    "fixes: the OTR 30-year is deliverable into UB, whose CTD sits near 25 years, while ZB's "
    "basket is 15-25 years. ZB is not used.",
    "D7 Returns, carry and accrual. Long P&L of one unit (USD 3k DV01) of a cash issue from the "
    "previous session's eod to this one, in yield bp: (clean + accrued at T+1 settlement + coupons "
    "paid between the two settlement dates - previous dirty price - previous dirty price x "
    "financing) / previous DV01, with DV01 per 100 par from the cash library (cash_risk, street "
    "yield). Financing ACT/360 over the nights between the two settlement dates at SOFR from "
    "2018-04-02 and EFFR before (cashrv.financing.financing_fractions); long legs pay it, short "
    "legs earn it. Short cash legs also pay the SOMA securities lending weighted-average fee above "
    "5 bp on nights the issue was lent in a SOMA operation published by 13:00 (cashrv.financing "
    "soma_charges, floor 5), in yield bp via the previous dirty price and DV01. P&L is measured "
    "per unit of DV01 at the previous mark for every leg (the frozen machine's convention), so "
    "pairs, flies and the cash-futures hedge stay DV01-neutral (1:-1, 1:-2:1) at every mark. "
    "Specialness beyond the SOMA fee is not modelled.",
    "D8 Costs. desk-v1 per order at USD 3k DV01 (ustalpha.eval.desk_cost, never written): a cash "
    "leg at its remaining-maturity bucket (UST2YR..UST30YR, cashrv.curve.cash_bucket), a futures "
    "leg at its root. Training uses each cell's unnetted entry + exit + roll costs plus the SOMA "
    "fee of the legs that are short under the training direction. The book nets orders of the "
    "same leg at the same mark before cost (frozen ledger); the SOMA fee is charged per short leg "
    "event, not netted. Net at 2x cost (pass item 3): the decision book's holdings with every "
    "order and roll cost doubled (the fee is carry, not doubled); a full re-run of the machine "
    "at 2x is reported beside.",
    "D9 Windows. W1 eod D-3 to eod D-1; W2 eod D-1 to eod D; W4 eod D to eod D+2; W5 eod D+2 to "
    "eod D+5; all mark to mark on the master sessions (the frozen KIND_MM path). An event belongs "
    "to the test year of its entry session and trains year Y only if its exit session is before 1 "
    "January Y (frozen ruling 6). 21 clocks x 4 windows x 12 instruments = 1,008 cells.",
    "D10 Machine. Frozen, unchanged: direction = sign of the training mean gross; eligible when "
    "n >= 30, NW t (automatic lag) >= 2.5 and the net mean > 0 in both halves; per clock the "
    "highest training t; equal risk with one scale a year; netting; daily book on every session; "
    "book NW t at lag 10. OPS-1 footprint (frozen ruling 9, configs/holdouts.toml [ops1]): an "
    "event "
    "whose holding interval overlaps [15:00 of the session before a buyback operation from "
    "2024-05-01, operation close] is not traded, for every instrument (cash legs are what "
    "buybacks touch). Placebo: 200 fake calendars (frozen placebo_clocks, seeds 20261209 + k) "
    "through the same machine.",
    "D11 Comparison with CLOCKWF-1. Its 2019-2024 daily book is recomputed by the frozen script's "
    "own functions (load_inputs, run_machine; test years 2019-2024, primary lag, OPS-1 "
    "footprint; its sessions are ZN 15:00-mark days). Correlation = Pearson of the two daily nets "
    "on sessions both calendars hold. Equal-risk sum: each book divided by its own 2019-2024 daily "
    "sd, summed on the union of sessions (a book absent on a session counts 0); its Sharpe is "
    "compared with CLOCKWF-1 alone on the same union calendar.",
)


# ------------------------------------------------------------------ the frozen machine


def load_frozen() -> ModuleType:
    """Import ``clockwf1_frozen.py`` unchanged after checking its sha256."""
    digest = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if digest != FROZEN_SHA256:
        msg = f"frozen machine changed: sha256 {digest}"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b45i", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


FROZEN: Final = load_frozen()
NO_SLOTS: Final = FROZEN.Slots(())


def guard(name: str, days: Any) -> None:
    """The frozen seal guard at 2024-12-31."""
    FROZEN.guard(name, days, SEAL_END)


# ------------------------------------------------------------------ windows and cells


def cash_spans(clock: Any, window: str, n: int) -> Any:
    """Mark-to-mark window of every event of ``clock`` on the master sessions."""
    lo, hi = WINDOWS[window]
    d = clock.d
    a, b = d + lo, d + hi
    return FROZEN.Spans(
        kind=FROZEN.KIND_MM,
        a=a,
        b=b,
        d=d,
        slot=np.full(len(d), -1, dtype=np.int64),
        ok=(a >= 0) & (b < n),
        entry_t=a * FROZEN.DAY + CASH_MARK_MIN,
        exit_t=b * FROZEN.DAY + CASH_MARK_MIN,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class CashCell:
    """A frozen ``Cell`` plus the SOMA fee per event when the direction is +1 / -1."""

    cell: Any
    fee_pos: FloatArray
    fee_neg: FloatArray


def held_fee(cum_fee: FloatArray, sp: Any) -> FloatArray:
    """Fee of one unit short over sessions a+1..b of each event."""
    n = len(cum_fee)
    a, b = np.clip(sp.a, 0, n - 1), np.clip(sp.b, 0, n - 1)
    return np.asarray(cum_fee[b] - cum_fee[a], dtype=float)


def build_cells(
    clocks: Mapping[str, Any], bases: Mapping[str, Any], fees: Mapping[str, FloatArray], n: int
) -> list[CashCell]:
    """Every (clock, window, instrument) cell, as the frozen ``build_cells`` with these lists."""
    cum_fee = {b: np.cumsum(fees[b]) for b in BASES}
    cells: list[CashCell] = []
    for name, clock in clocks.items():
        for w in WINDOWS:
            sp = cash_spans(clock, w, n)
            per_base = {b: FROZEN.leg_stats(bases[b], sp) for b in BASES}
            fee_base = {b: held_fee(cum_fee[b], sp) for b in BASES}
            for inst, legs in INSTRUMENTS.items():
                k = len(clock.d)
                gross, cost = np.zeros(k), np.zeros(k)
                fee_pos, fee_neg = np.zeros(k), np.zeros(k)
                valid = sp.ok.copy()
                for b, f in legs:
                    g, c, v = per_base[b]
                    gross = gross + f * np.nan_to_num(g)
                    cost = cost + abs(f) * np.nan_to_num(c)
                    valid = valid & v
                    if f < 0:
                        fee_pos = fee_pos + abs(f) * fee_base[b]
                    else:
                        fee_neg = fee_neg + abs(f) * fee_base[b]
                cell = FROZEN.Cell(
                    clock=name,
                    window=w,
                    instrument=inst,
                    sp=sp,
                    gross=gross,
                    cost=cost,
                    valid=valid,
                )
                cells.append(CashCell(cell=cell, fee_pos=fee_pos, fee_neg=fee_neg))
    return cells


def training_sign(cell: Any, cal: Any, year: int) -> int | None:
    """The frozen training direction for ``year`` (None when fewer than 30 training events)."""
    exit_year = cal.year[np.clip(cell.sp.b, 0, cal.n - 1)]
    train = cell.valid & (exit_year < year)
    if int(train.sum()) < FROZEN.MIN_TRAIN:
        return None
    return 1 if float(cell.gross[train].mean()) >= 0 else -1


def select_year(
    cells: Sequence[CashCell],
    cal: Any,
    year: int,
    lag: Any,
    footprints: Sequence[tuple[int, int]],
) -> list[Any]:
    """Frozen ``select_year`` on cells whose training cost includes the direction's SOMA fee.

    Cells with fewer than 30 training events are left out (the frozen function skips them).
    """
    adjusted = []
    for cc in cells:
        sign = training_sign(cc.cell, cal, year)
        if sign is None:
            continue
        fee = cc.fee_pos if sign > 0 else cc.fee_neg
        adjusted.append(replace(cc.cell, cost=cc.cell.cost + fee))
    return list(FROZEN.select_year(adjusted, cal, year, lag, footprints))


# ------------------------------------------------------------------ book


def book_legs(held: Sequence[Any]) -> Any:
    """Legs of every traded event (the frozen ``book_legs`` with this card's instrument list)."""
    names = ("base", "kind", "a", "b", "d", "slot", "size")
    parts: dict[str, list[npt.NDArray[Any]]] = {k: [] for k in names}
    for h in held:
        if not h.test.any():
            continue
        sp, m = h.cell.sp, h.test
        k = int(m.sum())
        for b, f in INSTRUMENTS[h.cell.instrument]:
            parts["base"].append(np.full(k, BASE_INDEX[b], dtype=np.int64))
            parts["kind"].append(np.full(k, sp.kind, dtype=np.int64))
            parts["a"].append(sp.a[m])
            parts["b"].append(sp.b[m])
            parts["d"].append(sp.d[m])
            parts["slot"].append(sp.slot[m])
            parts["size"].append(np.full(k, h.sign * h.weight * f, dtype=float))
    if not parts["base"]:
        ei, ef = np.zeros(0, dtype=np.int64), np.zeros(0)
        return FROZEN.LegEvents(base=ei, kind=ei, a=ei, b=ei, d=ei, slot=ei, size=ef)
    return FROZEN.LegEvents(**{k: np.concatenate(v) for k, v in parts.items()})


def fee_ledger(legs: Any, fees: Mapping[str, FloatArray], n: int) -> FloatArray:
    """Daily SOMA fee of the short cash legs (sessions a+1..b of each event)."""
    out = np.zeros(n)
    short = legs.size < 0
    if not short.any():
        return out
    for bi, b in enumerate(BASES):
        m = short & (legs.base == bi)
        if not m.any() or not fees[b].any():
            continue
        a, e, s = legs.a[m], legs.b[m], -legs.size[m]
        for off in range(1, int((e - a).max()) + 1):
            keep = a + off <= e
            j = (a + off)[keep]
            np.add.at(out, j, s[keep] * fees[b][j])
    return out


@dataclass(frozen=True, slots=True, kw_only=True)
class Book:
    """Held cells per test year and the daily book's parts."""

    held: dict[int, list[Any]]
    gross: FloatArray
    cost: FloatArray
    fee: FloatArray

    @property
    def net(self) -> FloatArray:
        """Daily net (gross - netted cost - SOMA fee)."""
        return self.gross - self.cost - self.fee

    def net_at(self, cost_multiple: float) -> FloatArray:
        """Daily net with every order and roll cost multiplied."""
        return self.gross - cost_multiple * self.cost - self.fee


def run_book(
    cells: Sequence[CashCell],
    bases: Mapping[str, Any],
    fees: Mapping[str, FloatArray],
    cal: Any,
    *,
    years: Sequence[int],
    lag: Any,
    footprints: Sequence[tuple[int, int]],
) -> Book:
    """Walk-forward selection, sizing and the netted daily book."""
    held = {y: select_year(cells, cal, y, lag, footprints) for y in years}
    every = [h for hs in held.values() for h in hs]
    legs = book_legs(every)
    gross, cost = FROZEN.ledger([bases[b] for b in BASES], legs, cal.n, NO_SLOTS)
    return Book(held=held, gross=gross, cost=cost, fee=fee_ledger(legs, fees, cal.n))


# ------------------------------------------------------------------ data: cash


def read_auctions() -> pd.DataFrame:
    """Auction file rows dated on or before the seal end (filtered at read)."""
    a = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        filters=[("auction_date", "<=", pd.Timestamp(SEAL_END))],
    )
    guard("auctions", a["auction_date"])
    return a


def read_cash() -> pd.DataFrame:
    """FedInvest nominal coupon prices 2011-07-01..2024-12-31."""
    px = cash.prices(DATA_START, SEAL_END)
    guard("fedinvest", px["date"])
    return px.loc[px["type_raw"].isin(("MARKET BASED NOTE", "MARKET BASED BOND"))].reset_index(
        drop=True
    )


def master_sessions(px: pd.DataFrame) -> list[date]:
    """FedInvest price dates with nominal eod prices."""
    d = pd.DatetimeIndex(px.loc[px["eod_px"].notna(), "date"]).unique().sort_values()
    return list(d.date)


def settlement_calendar(days: Sequence[date]) -> pd.Series:
    """T+1 settlement on the bond-market calendar (library holidays per cash sample)."""
    holidays: set[date] = set()
    for s in CASH_SAMPLES:
        lo, hi = windows.resolve_range(s)
        inside = [d for d in days if lo <= d <= hi]
        holidays |= set(windows.settlement_holidays(inside, sample=s))
    settles = windows.settle_days(days, holidays)
    return pd.Series(settles, index=pd.Index(list(days)))


def read_rates() -> pd.DataFrame:
    """SOFR and EFFR 2011-2024 (partitions to 2024, rows to 2024-12-31)."""
    terms = [
        ("date", ">=", pd.Timestamp(date(2011, 6, 1), tz="UTC")),
        ("date", "<=", pd.Timestamp(SEAL_END, tz="UTC")),
        ("rate_type", "in", ["EFFR", "SOFR"]),
    ]
    rates = pd.concat(
        [
            pd.read_parquet(
                funding.RATES_DIR / f"year={y}" / "part.parquet",
                columns=["date", "available_at", "rate_type", "rate_pct"],
                filters=terms,
            )
            for y in range(2011, SEAL_END.year + 1)
        ],
        ignore_index=True,
    )
    guard("rates", rates["date"])
    return rates


def read_lending() -> pd.DataFrame:
    """SOMA securities lending results, 2011-07-01..2024-12-31 (library per-sample readers)."""
    with tempfile.TemporaryDirectory() as tmp:
        parts = [financing.read_seclending(sample=s, scratch=Path(tmp)) for s in CASH_SAMPLES]
    out = pd.concat(parts, ignore_index=True)
    guard("soma_lending", out["operation_date"])
    return out


def new_issues(auctions: pd.DataFrame, tenor: int) -> pd.DataFrame:
    """Original new issues of one tenor in auction order (cash.on_the_run_history)."""
    h = cash.on_the_run_history(float(tenor), auction_table=auctions)
    return h.sort_values("auction_date", kind="stable").reset_index(drop=True)


def identity_paths(
    issues: Sequence[str], first_price: Mapping[str, date], days: Sequence[date]
) -> tuple[list[str | None], list[str | None]]:
    """On-the-run and first off-the-run CUSIP on each session.

    ``issues`` are the new issues in auction order; an issue is on the run from its first
    FedInvest price date until the next issue's first price date. The first off-the-run is the
    issue just before it in auction order (None if there is none).
    """
    starts = [(first_price[c], k) for k, c in enumerate(issues) if c in first_price]
    starts.sort()
    otr: list[str | None] = []
    off: list[str | None] = []
    j, cur = 0, -1
    for d in days:
        while j < len(starts) and starts[j][0] <= d:
            cur = max(cur, starts[j][1])
            j += 1
        otr.append(issues[cur] if cur >= 0 else None)
        off.append(issues[cur - 1] if cur >= 1 else None)
    return otr, off


@dataclass(frozen=True, slots=True, kw_only=True)
class IssueMarks:
    """Per-session arrays of one cash issue on the master calendar (NaN = unusable)."""

    total: FloatArray  # clean + accrued + coupons paid since the first session (per 100)
    dirty: FloatArray
    dv01: FloatArray  # USD per 100 par per bp
    bucket: IntArray


def issue_marks(
    marks: pd.DataFrame, pos: Mapping[date, int], n: int, settle: pd.Series
) -> IssueMarks:
    """Arrays of one issue from the cash library's checked marks."""
    good = marks.loc[marks["checked"].eq(True)]
    idx = np.array([pos[d] for d in good.index], dtype=np.int64)
    total = np.full(n, np.nan)
    dirty = np.full(n, np.nan)
    dv01 = np.full(n, np.nan)
    bucket = np.zeros(n, dtype=np.int64)
    if len(idx):
        maturity = np.full(n, good["maturity"].iloc[0], dtype="datetime64[D]")
        stl = settle.to_numpy(dtype="datetime64[D]")
        _, _, left = cash.coupon_period(stl, maturity)
        half = float(good["coupon_pct"].iloc[0]) / 2
        paid = half * (left[0] - left)  # coupons paid between settlement dates
        dp = good["dirty_px"].to_numpy(dtype=float)
        total[idx] = dp + paid[idx]
        dirty[idx] = dp
        dv01[idx] = good["dv01_usd_per_100"].to_numpy(dtype=float)
        bucket[idx] = good["cash_bucket"].to_numpy(dtype=np.int64)
    return IssueMarks(total=total, dirty=dirty, dv01=dv01, bucket=bucket)


def issue_return(
    m: IssueMarks, gc: FloatArray, fee_frac: FloatArray
) -> tuple[FloatArray, FloatArray]:
    """Long P&L into each session (yield bp per unit DV01) and the short fee (yield bp)."""
    prev_dirty = np.r_[np.nan, m.dirty[:-1]]
    prev_dv01 = np.r_[np.nan, m.dv01[:-1]]
    prev_total = np.r_[np.nan, m.total[:-1]]
    r = (m.total - prev_total - prev_dirty * gc) / prev_dv01
    fee = fee_frac * prev_dirty / prev_dv01
    return r, np.nan_to_num(fee)


@dataclass(frozen=True, slots=True, kw_only=True)
class CashData:
    """Cash bases, fees and census."""

    bases: dict[str, Any]
    fees: dict[str, FloatArray]
    census: dict[str, Any]


def cash_base(
    name: str,
    ids: Sequence[str | None],
    *,
    ret: Mapping[str, FloatArray],
    usable: Mapping[str, BoolArray],
    fee: Mapping[str, FloatArray],
    bucket: Mapping[str, IntArray],
    codes: dict[str, int],
    side_of: Mapping[int, float],
) -> tuple[Any, FloatArray, dict[str, int]]:
    """Frozen ``Base`` of a continuous cash identity (on-the-run or first off-the-run)."""
    n = len(ids)
    r = np.full(n, np.nan)
    has = np.zeros(n, dtype=bool)
    side = np.full(n, np.nan)
    roll = np.zeros(n)
    into = np.full((n, 1), -1, dtype=np.int64)
    after = np.full((n, 1), -1, dtype=np.int64)
    fee_short = np.zeros(n)
    switches = missing = 0
    never = np.zeros(n, dtype=bool)
    nan = np.full(n, np.nan)
    for i in range(n):
        cur = ids[i]
        prev = ids[i - 1] if i else cur
        if cur is None or prev is None:
            missing += 1
            continue
        into[i, 0] = codes.setdefault(prev, len(codes))
        after[i, 0] = codes.setdefault(cur, len(codes))
        ok = bool(usable.get(cur, never)[i]) and bool(usable.get(prev, never)[i])
        has[i] = ok
        missing += int(not ok)
        if i:
            r[i] = ret.get(prev, nan)[i]
            fee_short[i] = fee.get(prev, nan)[i] if prev in fee else 0.0
        b = int(
            bucket.get(cur, never.astype(np.int64))[i]
            or bucket.get(prev, never.astype(np.int64))[i]
        )
        side[i] = side_of.get(b, np.nan)
        if prev != cur:
            switches += 1
            roll[i] = 2.0 * side[i]
    side = pd.Series(side).ffill().bfill().to_numpy(dtype=float)
    base = FROZEN.make_base(
        name,
        r=r,
        has_mark=has,
        side=side,
        roll_unit=roll,
        into=into,
        after=after,
        pre=np.zeros((0, n)),
        post=np.zeros((0, n)),
    )
    return base, fee_short, {"switches": switches, "sessions_unusable_or_missing": missing}


def load_cash(cal: Any, px: pd.DataFrame, desk: Mapping[str, Any]) -> CashData:
    """Cash bases OTR2..OTR30 and OFF2..OFF30 with carry, SOMA fees and costs."""
    days = list(cal.days)
    n = cal.n
    settle = settlement_calendar(days)
    auctions = read_auctions()
    issues = {t: new_issues(auctions, t) for t in TENORS}
    need = sorted({c for t in TENORS for c in issues[t]["cusip"]})
    sub = px.loc[px["cusip"].isin(need)]
    marks = pnl._cash_marks(sub, settle)
    pos = cal.pos
    rates = read_rates()
    fin = financing.financing_fractions(rates, days, list(settle.dt.date))
    gc = fin.fractions["gc_fraction"].reindex(days).to_numpy(dtype=float)
    lending = read_lending()
    soma = financing.soma_charges(lending, fin.nights, cutoff_hour=SOMA_CUTOFF_HOUR)[SOMA_FLOOR_BP]
    soma = soma.reindex(days).fillna(0.0)
    ret: dict[str, FloatArray] = {}
    fee: dict[str, FloatArray] = {}
    usable: dict[str, BoolArray] = {}
    bucket: dict[str, IntArray] = {}
    first_price: dict[str, date] = {}
    unchecked = 0
    for c in need:
        if c not in marks:
            continue
        mk = marks[c]
        mk = mk.loc[[d in pos for d in mk.index]]
        if mk.empty:
            continue
        first_price[c] = min(mk.index)
        unchecked += int((~mk["checked"].eq(True)).sum())
        im = issue_marks(mk, pos, n, settle)
        frac = soma[c].to_numpy(dtype=float) if c in soma.columns else np.zeros(n)
        ret[c], fee[c] = issue_return(im, gc, frac)
        usable[c] = np.isfinite(im.total) & np.isfinite(im.dv01)
        bucket[c] = im.bucket
    side_of = {
        b: float(desk[f"UST{b}YR"].order_cost_bp(desk_cost.DECISION_K))
        for b in (2, 3, 5, 7, 10, 20, 30)
    }
    codes: dict[str, int] = {}
    bases: dict[str, Any] = {}
    fees: dict[str, FloatArray] = {}
    census: dict[str, Any] = {"cash_prices_failing_check": unchecked}
    issue_dates = (
        auctions.sort_values("auction_date")
        .drop_duplicates("cusip")
        .set_index("cusip")["issue_date"]
    )
    for t in TENORS:
        cus = list(issues[t]["cusip"])
        otr, off = identity_paths(cus, first_price, days)
        late = sum(
            1
            for c in cus
            if c in first_price
            and first_price[c] > DATA_START
            and first_price[c] != pd.Timestamp(issue_dates[c]).date()
        )
        for kind, ids in (("OTR", otr), ("OFF", off)):
            name = f"{kind}{t}"
            bases[name], fees[name], cen = cash_base(
                name,
                ids,
                ret=ret,
                usable=usable,
                fee=fee,
                bucket=bucket,
                codes=codes,
                side_of=side_of,
            )
            census[name] = cen
        census[f"OTR{t}_first_price_not_issue_date"] = late
    census["soma_lending_operation_dates"] = int(
        pd.DatetimeIndex(lending["operation_date"]).normalize().nunique()
    )
    census["soma_charged_issue_sessions"] = int(sum((f > 0).sum() for f in fee.values()))
    return CashData(bases=bases, fees=fees, census=census)


# ------------------------------------------------------------------ data: futures


_FRONT_SQL: Final = """
SELECT session_date, arg_max(instrument_id, ts) AS instrument_id, arg_max(symbol, ts) AS symbol,
    arg_max(close, ts) AS mark_px, count(DISTINCT instrument_id) AS n_contracts
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN $y0 AND $y1 AND session_date BETWEEN $d0 AND $d1
    AND hour(timezone('America/New_York', ts)) = 15
    AND minute(timezone('America/New_York', ts)) < 30
    AND CAST(timezone('America/New_York', ts) AS DATE) = session_date
GROUP BY session_date ORDER BY session_date
"""
_OTHERS_SQL: Final = """
SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN $y0 AND $y1 AND session_date BETWEEN $d0 AND $d1
    AND hour(timezone('America/New_York', ts_event)) = 15
    AND minute(timezone('America/New_York', ts_event)) < 30
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
GROUP BY session_date, instrument_id
"""


def futures_marks(root: str) -> tuple[pd.DataFrame, pd.Series]:
    """Front 15:30 marks of one root and every contract's 15:30 price (sealed queries)."""
    version = store.latest_version("rates_1m", DATA_DIR)
    panel = DATA_DIR / "panels" / "rates_1m" / str(version) / f"root={root}"
    norm = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
    params = {"y0": FUT_SQL_START.year, "y1": SEAL_END.year, "d0": FUT_SQL_START, "d1": SEAL_END}
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        front = con.execute(_FRONT_SQL, {**params, "path": str(panel / "**" / "*.parquet")}).df()
        others = con.execute(_OTHERS_SQL, {**params, "path": str(norm / "**" / "*.parquet")}).df()
    front["session_date"] = pd.to_datetime(front["session_date"]).dt.date
    others["session_date"] = pd.to_datetime(others["session_date"]).dt.date
    guard(f"futures_front:{root}", front["session_date"])
    guard(f"futures_all:{root}", others["session_date"])
    if int(front["n_contracts"].max()) > 1:
        msg = f"{root}: two contracts in one session's 15:00-15:29 front bars"
        raise ValueError(msg)
    nxt = pd.Series(
        others["px"].to_numpy(dtype=float),
        index=pd.MultiIndex.from_arrays(
            [others["session_date"], others["instrument_id"].astype(np.int64)]
        ),
    )
    return front.drop(columns="n_contracts"), nxt


def futures_base(root: str, cal: Any, par: pd.DataFrame, side: float) -> tuple[Any, dict[str, int]]:
    """Frozen ``Base`` of one futures root at the 15:30 bar on the master sessions."""
    front, nxt = futures_marks(root)
    front = front.loc[front["session_date"].isin(list(cal.pos))].reset_index(drop=True)
    out = held_contract_returns(front, nxt)
    days = pd.DatetimeIndex(pd.to_datetime(out["session_date"]), tz="UTC")
    dv01 = futures_dv01_bp_series(root, days + pd.Timedelta(days=1), curve=par).to_numpy(float)
    prev_dv01 = np.r_[np.nan, dv01[:-1]]
    long_ret = (out["mark_px"].to_numpy(float) - out["prev_px"].to_numpy(float)) * 100 / prev_dv01
    n = cal.n
    pos = out["session_date"].map(cal.pos).to_numpy(dtype=np.int64)
    r = np.zeros(n)
    has = np.zeros(n, dtype=bool)
    into = np.full((n, 1), -1, dtype=np.int64)
    after = np.full((n, 1), -1, dtype=np.int64)
    roll = np.zeros(n)
    r[pos] = long_ret
    has[pos] = True
    inst = out["instrument_id"].to_numpy(dtype=np.int64)
    rolled = out["roll_out"].to_numpy(dtype=bool)
    nid = out["next_instrument_id"].fillna(-1).to_numpy(dtype=np.int64)
    into[pos, 0] = inst
    after[pos, 0] = np.where(rolled, nid, inst)
    roll[pos] = np.where(rolled, 2.0 * side, 0.0)
    if len(pos):
        r[pos[0]] = np.nan  # no previous mark inside the data
    base = FROZEN.make_base(
        root,
        r=r,
        has_mark=has,
        side=np.full(n, side),
        roll_unit=roll,
        into=into,
        after=after,
        pre=np.zeros((0, n)),
        post=np.zeros((0, n)),
    )
    census = {
        "sessions_without_1530_mark": int(n - has.sum()),
        "rolls": int(rolled.sum()),
        "roll_gaps": int((rolled & out["next_px"].isna().to_numpy()).sum()),
    }
    return base, census


# ------------------------------------------------------------------ statistics


def stats(net: FloatArray, cal: Any, years: Sequence[int]) -> dict[str, Any]:
    """Frozen period statistics plus the year sums."""
    out = dict(FROZEN.period_stats(net, cal, years))
    out["net_bp_by_year"] = {str(y): round(float(net[cal.year == y].sum()), 3) for y in years}
    return out


def placebo_pct(values: Sequence[float], real: float) -> float:
    """Share of placebo Sharpes below the real one (ties half): the frozen ``_pct``."""
    return float(FROZEN._pct(np.asarray(values, dtype=float), real))


def held_summary(book: Book) -> dict[str, Any]:
    """Cells held per year and the most often held cells per period."""
    per_year = {
        str(y): [
            {
                "cell": h.cell.key,
                "sign": h.sign,
                "train_t": round(float(h.t), 3),
                "train_n": h.n_train,
                "relative_weight": round(float(h.weight), 4),
                "test_events": int(h.test.sum()),
            }
            for h in hs
        ]
        for y, hs in book.held.items()
    }
    most = {}
    for p, ys in PERIODS.items():
        cnt = Counter(h.cell.key for y in ys for h in book.held.get(y, []))
        most[p] = [{"cell": k, "years_held": v} for k, v in cnt.most_common(12)]
    cnt_all = Counter(h.cell.key for hs in book.held.values() for h in hs)
    most["all"] = [{"cell": k, "years_held": v} for k, v in cnt_all.most_common(15)]
    inst = Counter(h.cell.instrument for hs in book.held.values() for h in hs)
    win = Counter(h.cell.window for hs in book.held.values() for h in hs)
    return {
        "per_year": per_year,
        "n_cells_per_year": {str(y): len(hs) for y, hs in book.held.items()},
        "most_held": most,
        "instrument_years": dict(inst.most_common()),
        "window_years": dict(win.most_common()),
    }


def contribution(book: Book, cal: Any, years: Sequence[int]) -> dict[str, float]:
    """Net bp per clock over ``years`` (each held cell's own legs, cost unnetted share)."""
    m = np.isin(cal.year, list(years))
    out: dict[str, float] = {}
    for y in years:
        for h in book.held.get(y, []):
            legs = book_legs([h])
            g, c = FROZEN.ledger([BASES_CACHE[b] for b in BASES], legs, cal.n, NO_SLOTS)
            f = fee_ledger(legs, FEES_CACHE, cal.n)
            out[h.cell.clock] = out.get(h.cell.clock, 0.0) + float((g - c - f)[m].sum())
    return {k: round(v, 2) for k, v in sorted(out.items(), key=lambda kv: -kv[1])}


BASES_CACHE: dict[str, Any] = {}
FEES_CACHE: dict[str, FloatArray] = {}


# ------------------------------------------------------------------ CLOCKWF-1 comparison


def clockwf1_book(test_years: Sequence[int] = CW1_YEARS) -> pd.Series:
    """CLOCKWF-1's 2019-2024 daily net from the frozen script's own functions.

    ``test_years`` are the frozen run's test years (the brief: 2019-2024 only). The frozen
    default run (2013-2024) also books December 2018 events on early-2019 sessions.
    """
    cfg = FROZEN.make_config(test_years, post_pass=False)
    inp = FROZEN.load_inputs(cfg)
    m = FROZEN.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=cfg.test_years,
        lag=FROZEN.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    net = pd.Series(m.net["full"], index=pd.Index(inp.cal.days))
    return net.loc[[d.year in CW1_YEARS for d in net.index]]


def compare(cash_net: pd.Series, cw1: pd.Series) -> dict[str, Any]:
    """Daily correlation and the equal-risk sum of the two 2019-2024 books."""
    a = cash_net.loc[[d.year in CW1_YEARS for d in cash_net.index]]
    both = a.index.intersection(cw1.index)
    corr = float(np.corrcoef(a.loc[both], cw1.loc[both])[0, 1])
    union = a.index.union(cw1.index).sort_values()
    za = (a / a.std(ddof=1)).reindex(union, fill_value=0.0)
    zc = (cw1 / cw1.std(ddof=1)).reindex(union, fill_value=0.0)
    s = (za + zc).to_numpy(dtype=float)
    sh_sum = float(FROZEN.sharpe(s))
    sh_cw1_union = float(FROZEN.sharpe(zc.to_numpy(dtype=float)))
    sh_cw1_own = float(FROZEN.sharpe(cw1.to_numpy(dtype=float)))
    by_year = {
        str(y): round(float(FROZEN.sharpe(s[np.array([d.year == y for d in union])])), 3)
        for y in CW1_YEARS
    }
    return {
        "sessions_common": len(both),
        "sessions_union": len(union),
        "daily_correlation": round(corr, 4),
        "clockwf1_sharpe_own_calendar": round(sh_cw1_own, 4),
        "clockwf1_sharpe_union_calendar": round(sh_cw1_union, 4),
        "equal_risk_sum_sharpe": round(sh_sum, 4),
        "equal_risk_sum_sharpe_by_year": by_year,
        "sum_beats_clockwf1": sh_sum > sh_cw1_union,
    }


def compare_short(comp: Mapping[str, Any]) -> dict[str, Any]:
    """The correlation and sum figures of ``compare``."""
    keys = ("daily_correlation", "equal_risk_sum_sharpe", "clockwf1_sharpe_union_calendar")
    return {k: comp[k] for k in keys}


# ------------------------------------------------------------------ run


def run(n_placebo: int) -> dict[str, Any]:
    """Load, run the machine, the placebo and the comparison; write results and trials."""
    t0 = time.time()
    px = read_cash()
    cal = FROZEN.make_calendar(master_sessions(px))
    desk = desk_cost.load()
    cdata = load_cash(cal, px, desk)
    par = _published_par_curve(FUT_SQL_START, SEAL_END)
    guard("gsw_par_published", par["date"])
    bases: dict[str, Any] = dict(cdata.bases)
    fees: dict[str, FloatArray] = dict(cdata.fees)
    census: dict[str, Any] = {"cash": cdata.census}
    for root in FUTURES:
        bases[root], census[root] = futures_base(
            root, cal, par, float(desk[root].order_cost_bp(desk_cost.DECISION_K))
        )
        fees[root] = np.zeros(cal.n)
    BASES_CACHE.update(bases)
    FEES_CACHE.update(fees)
    raw = FROZEN.raw_calendars(REPO_ROOT, SEAL_END)
    slots = FROZEN.slots_of(raw)
    clocks, dropped = FROZEN.build_clocks(cal, raw, slots)
    fp_cfg = FROZEN.make_config(TEST_YEARS, post_pass=False)
    footprints, n_ops = FROZEN.load_footprints(cal, fp_cfg)
    print(f"loaded in {time.time() - t0:.0f}s", file=sys.stderr)

    cells = build_cells(clocks, bases, fees, cal.n)
    common = {"years": TEST_YEARS, "footprints": footprints}
    book = run_book(cells, bases, fees, cal, lag=FROZEN.PRIMARY_LAG, **common)
    variant = run_book(cells, bases, fees, cal, lag=FROZEN.VARIANT_LAG, **common)
    double = {
        b: replace(x, side=2 * x.side, roll_unit=2 * x.roll_unit, cum_roll=2 * x.cum_roll)
        for b, x in bases.items()
    }
    cells2 = build_cells(clocks, double, fees, cal.n)
    rerun2 = run_book(cells2, double, fees, cal, lag=FROZEN.PRIMARY_LAG, **common)

    pl: dict[str, list[float]] = {p: [] for p in PERIODS}
    shortfall = 0
    for k in range(n_placebo):
        fake, sf = FROZEN.placebo_clocks(clocks, cal, np.random.default_rng(FROZEN.SEED + k))
        shortfall += sf
        pb = run_book(
            build_cells(fake, bases, fees, cal.n),
            bases,
            fees,
            cal,
            lag=FROZEN.PRIMARY_LAG,
            **common,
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
    cost2 = {p: stats(book.net_at(2.0), cal, ys) for p, ys in PERIODS.items()}
    rerun2_stats = {p: stats(rerun2.net, cal, ys) for p, ys in PERIODS.items()}
    gross_only = {p: stats(book.gross, cal, ys) for p, ys in PERIODS.items()}
    variant_stats = {p: stats(variant.net, cal, ys) for p, ys in PERIODS.items()}

    cash_net = pd.Series(book.net, index=pd.Index(cal.days))
    cw1 = clockwf1_book()
    cw1_sharpe = float(FROZEN.sharpe(cw1.to_numpy(dtype=float)))
    cw1_full = clockwf1_book(FROZEN.DEFAULT_YEARS)
    cw1_full_sharpe = float(FROZEN.sharpe(cw1_full.to_numpy(dtype=float)))
    if not math.isclose(cw1_full_sharpe, CW1_SHARPE_2019_2024, abs_tol=5e-4):
        msg = f"CLOCKWF-1 default run gives {cw1_full_sharpe:.4f}, not {CW1_SHARPE_2019_2024}"
        raise RuntimeError(msg)
    comp = compare(cash_net, cw1)
    comp_full = compare(cash_net, cw1_full)

    dec = periods[DECISION]
    gates = {
        "sharpe_ge_0.7": dec["sharpe"] >= FROZEN.PASS_SHARPE,
        "nw_t_ge_2": dec["nw_t_lag10"] >= FROZEN.PASS_T,
        "years_positive_ge_4": dec["years_positive"] >= FROZEN.PASS_YEARS,
        "above_placebo_p95": bool(n_placebo)
        and placebo[DECISION]["percentile"] > FROZEN.PASS_PLACEBO_PCT,
        "corr_with_clockwf1_lt_0.3": comp["daily_correlation"] < PASS_CORR,
        "equal_risk_sum_beats_clockwf1": comp["sum_beats_clockwf1"],
        "net_gt_0_at_2x_cost": cost2[DECISION]["mean_daily_net_bp"] > 0,
    }
    seal = {
        "latest_date_loaded": dict(FROZEN.LOADED),
        "last_readable": SEAL_END.isoformat(),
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
            "test_years": list(TEST_YEARS),
            "periods": {p: list(ys) for p, ys in PERIODS.items()},
            "decision": DECISION,
            "training_lag": FROZEN.PRIMARY_LAG,
            "book_nw_lag": FROZEN.BOOK_NW_LAG,
            "windows": {w: list(v) for w, v in WINDOWS.items()},
            "instruments": {k: [[b, f] for b, f in v] for k, v in INSTRUMENTS.items()},
        },
        "seal": seal,
        "data": {
            "sessions": cal.n,
            "first_session": cal.days[0].isoformat(),
            "last_session": cal.days[-1].isoformat(),
            "cells_defined": len(cells),
            "ops1_operations": n_ops,
            "ops1_footprints": len(footprints),
            "census": census,
        },
        "clocks": {
            name: {
                "events": len(c.d),
                "dropped_not_a_session": dropped[name],
                "per_test_year": {str(y): int((cal.year[c.d] == y).sum()) for y in TEST_YEARS},
            }
            for name, c in clocks.items()
        },
        "book": {
            "periods": periods,
            "sharpe_by_year": {
                str(y): round(float(FROZEN.sharpe(book.net[cal.year == y])), 3) for y in TEST_YEARS
            },
            "gross_only": gross_only,
            "net_2x_cost_same_holdings": cost2,
            "net_2x_cost_rerun": rerun2_stats,
            "variant_training_lag_10": variant_stats,
            "soma_fee_bp_total": round(float(book.fee.sum()), 3),
            "cost_bp_total": round(float(book.cost.sum()), 3),
            "gross_bp_total": round(float(book.gross.sum()), 3),
            "net_bp_by_clock_2019_2024": contribution(book, cal, PERIODS[DECISION]),
        },
        "held": held_summary(book),
        "placebo": placebo,
        "clockwf1_comparison": {
            "clockwf1_test_years": list(CW1_YEARS),
            "clockwf1_recomputed_sharpe_2019_2024": round(cw1_sharpe, 4),
            "check_frozen_default_run_2013_2024": {
                "clockwf1_sharpe_2019_2024": round(cw1_full_sharpe, 4),
                **compare_short(comp_full),
            },
            **comp,
        },
        "verdict": {"gates": gates, "pass_screen_i": all(gates.values())},
        "runtime_s": round(time.time() - t0, 1),
    }
    (OUT / "results.json").write_text(json.dumps(results, indent=1, default=str) + "\n")
    write_trials(results)
    return results


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def trial_rows(results: Mapping[str, Any]) -> list[dict[str, Any]]:
    """Trial log rows: development = 2014-2018 test years, validation = 2019-2024."""
    rows: list[dict[str, Any]] = []
    note = (
        "L0 batch 45 screen I (Claude): CLOCKCASH-1, frozen CLOCKWF-1 machine on 12 cash spreads "
        "(FedInvest eod); rulings in L0/claude/b45i/REPORT.md"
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
            (
                "sharpe_2x_cost",
                book["net_2x_cost_same_holdings"][period]["sharpe"],
                "annualised",
                st["sessions"],
            ),
            (
                "mean_daily_net_bp_2x_cost",
                book["net_2x_cost_same_holdings"][period]["mean_daily_net_bp"],
                "bp",
                st["sessions"],
            ),
        ]
        pl = results["placebo"].get(period)
        if pl:
            metrics.append(("placebo_percentile", pl["percentile"], "pct", results["placebo"]["n"]))
        if period == DECISION:
            metrics += [
                ("corr_clockwf1", comp["daily_correlation"], "corr", comp["sessions_common"]),
                (
                    "equal_risk_sum_sharpe",
                    comp["equal_risk_sum_sharpe"],
                    "annualised",
                    comp["sessions_union"],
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
    text = "".join(json.dumps(r) + "\n" for r in rows)
    (OUT / "trials.jsonl").write_text(text)


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--placebo`` (default 200)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--placebo", type=int, default=FROZEN.N_PLACEBO)
    args = ap.parse_args(argv)
    res = run(args.placebo)
    show = {
        "decision": res["book"]["periods"][DECISION],
        "development": res["book"]["periods"]["2014-2018"],
        "placebo": res["placebo"],
        "comparison": res["clockwf1_comparison"],
        "verdict": res["verdict"],
        "latest_date_loaded": max(FROZEN.LOADED.values()),
    }
    print(json.dumps(show, indent=1, default=str))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
