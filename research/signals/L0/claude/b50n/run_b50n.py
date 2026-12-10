"""L0 batch 50 screen N: SR3CVX-1 (SR3 deferred slope against the GSW forward slope, net of C).

Binding text: card SR3CVX-1 and the common rules of
``research/signals/L0/batch_2026-12-10_b50_advisers2.md`` and the common rules of
``batch_2026-12-08_b31_clocks.md``. Where the text is silent or self-contradictory the numbered
``RULINGS`` below decide (written into ``REPORT.md`` before any result). Run from the repo root::

    uv run --locked python research/signals/L0/claude/b50n/run_b50n.py

Default: every input is cut at 2024-12-31 (development 2010-06-07..2018-12-31, validation
2019-2022, recent 2023-2024) and the CLOCKWF-1 2019-2024 book is rebuilt with the frozen machine
for the correlation. ``--post-pass-read`` is the card's single later read (Claude only): it is
refused unless ``results.json`` records an H1 pass; it loads through 2026-11-30 and reports
2025-01-01..2026-11-30 only. Outputs are aggregates (no price level, no trade ledger).
"""

import argparse
import hashlib
import importlib.util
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

from ustalpha.config import DATA_DIR
from ustalpha.data.gsw import load_gsw_curve
from ustalpha.screen import marks

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
CARD: Final = "SR3CVX-1"
RUN_ID: Final = "claude-r1-20261210"
VARIANT: Final = "b50n"
COST_ID: Final = "tick-v1"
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
DATA_FIRST: Final = date(2010, 6, 7)

# Gates (PROCESS section 1; batch 16 admission; batch 31 recent rule)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5
VAL_YEARS: Final = 4.0

# STIR data and costs
STRIP_DIR: Final = DATA_DIR / "features" / "v1" / "stir_strip"
IV_DIR: Final = DATA_DIR / "features" / "v1" / "zn_option_iv" / "constant_maturity"
STIR_SWITCH: Final = marks.STIR_SWITCH  # 2022-06-06: first SR3 signal session (ruling R2)
BP_PER_PCT: Final = 100.0
FEE_BP_RT: Final = marks.STIR_FEE_USD_RT / marks.STIR_USD_PER_BP  # USD 2.50 / USD 25 per bp
FRONT: Final = (5, 6, 7, 8)
DEFERRED: Final = tuple(range(13, 21))
USED: Final = FRONT + DEFERRED
NY: Final = "America/New_York"

# Card parameters
Z_LOOKBACK: Final = 252
MAX_HOLD: Final = 20
IV_TARGET_DAYS: Final = 30.0
IV_MAX_AGE_DAYS: Final = 7
PAR_YEARS: Final = 7
YEAR_DAYS: Final = 365.25

FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"


@dataclass(frozen=True, slots=True, kw_only=True)
class ArmSpec:
    """One evaluated rule: signal variant, thresholds, execution delay and leg direction."""

    signal: str  # key of the residual / z table
    entry: float
    exit: float
    delay: int = 1
    direction: int = 1  # +1 = the fade (ruling R7); -1 = the card's literal leg words
    in_holm: bool = True
    note: str = ""


ARMS: Final[dict[str, ArmSpec]] = {
    "H1": ArmSpec(signal="main", entry=1.5, exit=0.5, note="H1"),
    "S1": ArmSpec(signal="main", entry=2.0, exit=0.5, note="S1 thresholds 2.0/0.5"),
    "S2": ArmSpec(signal="noC", entry=1.5, exit=0.5, note="S2 no convexity term"),
    "XLEGS": ArmSpec(
        signal="main",
        entry=1.5,
        exit=0.5,
        direction=-1,
        in_holm=False,
        note="sensitivity: the card's literal leg words (sell deferred, buy front on z > 1.5)",
    ),
    "XSAME": ArmSpec(
        signal="main",
        entry=1.5,
        exit=0.5,
        delay=0,
        in_holm=False,
        note="sensitivity: execution at the same 15:00 settlement as the signal",
    ),
    "XLIT": ArmSpec(
        signal="literal",
        entry=1.5,
        exit=0.5,
        in_holm=False,
        note="sensitivity: sigma = price IV x 7y par yield (literal product)",
    ),
    "XGSWLAG": ArmSpec(
        signal="gswlag",
        entry=1.5,
        exit=0.5,
        in_holm=False,
        note="sensitivity: GSW row by its publication lag (available_at <= 15:00 of the session)",
    ),
}

RULINGS: Final = (
    "R1 data and seal: STIR strip (features/v1/stir_strip, quarterly family) and ZN implied vol "
    "(zn_option_iv/constant_maturity) are read only from year partitions up to the run's last "
    "year and cut at 2024-12-31; the GSW CSV (one file) is cut at 2024-12-31 straight after "
    "parsing. The latest date of every input is recorded and the run fails if one is 2025-01-01 "
    "or later. --post-pass-read is refused unless results.json records an H1 pass; it loads to "
    "2026-11-30 and reports 2025-01-01..2026-11-30 only.",
    "R2 calendar and root: master sessions are the strip's marked sessions of the signal root: "
    "Eurodollar (GE) for sessions before 2022-06-06 and SR3 from 2022-06-06 (the repo's "
    "STIR_SWITCH, the cleared-volume crossover; the card says 'Eurodollar before 2022-06-06'). "
    "Development trading starts once z exists (252 earlier residuals: about mid-2011).",
    "R3 the 15:00 mark: F_k is the CME daily settlement (set at 14:00 Chicago = 15:00 New York) "
    "of the contract, rate = 100 - settlement (percent). The strip publishes a session's "
    "settlement on the next calendar day (available_at 17:00 UTC, before the next 15:00 "
    "settlement; asserted). So the signal of session d is acted on at the settlement of the next "
    "master session (batch 13 precedent; the harness clock). Exits decided on session d by "
    "|z_d| < exit are also executed at the next settlement. Same-mark execution is the XSAME "
    "sensitivity.",
    "R4 quarterly index k: k = the strip's forward_position on the session (quarterly contracts "
    "whose reference period has not started, marked that day; 1 = nearest), so GE position k "
    "and SR3 forward_position k cover the same quarter at the switch and the accruing SR3 stub is "
    "never counted. k rolls at each quarterly expiry; the signal of a session always uses that "
    "session's k. A trade's legs are the dated contracts at k = 5..8 and 13..20 of the decision "
    "session, fixed from entry to exit (no roll is needed: the nearest leg is more than a year "
    "from expiry and a hold is at most 20 sessions). A GE trade is held in GE contracts to its "
    "exit even after the switch. If any of the 12 contracts lacks a settlement on a session, e "
    "is missing that session.",
    "R5 forward windows: contract k's window is its reference period [reference_start, "
    "reference_end) from the strip (third Wednesday to third Wednesday). S_fwd uses the GSW row "
    "dated strictly before the session (the latest such row with finite Svensson parameters and "
    "a 7-year par yield; holiday rows are blank). T1, T2 = (reference_start, reference_end - the "
    "GSW row's date) / 365.25 years; the forward rate of the window is the average instantaneous "
    "Svensson forward over [T1, T2] = (T2 y(T2) - T1 y(T1)) / (T2 - T1), y = Svensson zero "
    "(continuously compounded percent, from BETA0..BETA3, TAU1, TAU2). S_fut and S_fwd = mean "
    "over k = 13..20 minus mean over k = 5..8, in bp. The compounding and day-count gap between "
    "futures rates (simple ACT/360) and the cc curve, and the LIBOR / SOFR basis, are left in e "
    "(the 252-session z removes slow levels).",
    "R6 convexity: C = 0.5 sigma^2 (mean T1 T2 over k = 13..20 - mean T1 T2 over k = 5..8) x "
    "1e4 bp, T1, T2 = (reference_start, reference_end - session date) / 365.25 years. The ZN "
    "implied vol on disk is a Black-76 PRICE vol of the futures (decimal, annual), so the card's "
    "literal product 'implied vol times the 7-year yield' is not a rate vol (it would be about "
    "0.1% a year and make C about zero). Ruling: sigma (decimal rate vol a year) = price IV / "
    "D_mod, where D_mod is the modified duration of a 7-year semiannual par bond at the GSW "
    "7-year par yield y7 (the card's named yield proxy): D_mod = (1 - (1 + y7/2)^-14) / y7 (about "
    "6.3 at 2.5%). IV = the 30-day constant-maturity ATM IV of the latest valuation with "
    "available_at at or before 15:00 New York of the session (the previous session's valuation), "
    "at most 7 calendar days old; y7 from the same GSW row as S_fwd. The literal product is the "
    "XLIT sensitivity.",
    "R7 trade direction: the card's rule is a fade of e ('fade |z| > 1.5', 'futures slope too "
    "steep', exit when |z| < 0.5), but its leg words ('sell the deferred pack and buy the front "
    "pack' on z > 1.5) would profit only if the futures slope steepens further: selling deferred "
    "futures gains when deferred rates rise. The two cannot both hold. Ruling: H1 and the "
    "secondaries trade the fade: z > 1.5 -> buy the deferred pack (k = 13..20) and sell the "
    "front pack (k = 5..8); z < -1.5 the opposite. The literal leg words are the XLEGS "
    "sensitivity (its gross is minus H1's).",
    "R8 sizing and P&L: each pack is one leg of USD 3k DV01 (equal contracts per leg: 15 per "
    "deferred contract, 30 per front contract at USD 25 per bp; DV01-neutral). Leg P&L = side x "
    "-(mean rate change of its contracts) in rate bp per USD 3k DV01; a trade's P&L is the sum of "
    "its two legs (bp per USD 3k DV01 per leg). Marked to market at each master session where "
    "all 12 legs settle; a session with a missing leg is spanned by the next complete one.",
    "R9 state machine: one position at a time. Flat on decision session d with |z_d| > entry "
    "-> enter at the next master session where all 12 legs settle (up to 5 sessions). Held: exit "
    "at the next settlement after the first session m >= entry with finite |z_m| < exit, or at the "
    "20th master session after entry (time stop), whichever is first; an opposite-sign z beyond "
    "the entry threshold does not close or reverse the trade (counted). After an exit at x a new "
    "decision may come from session x on. A trade whose exit would fall after the last readable "
    "date is dropped and counted.",
    "R10 z: z_d = (e_d - mean) / sd of the previous 252 finite residuals (sessions strictly "
    "before d, ddof 1), whatever the source root (the GE -> SR3 switch is not restarted; the "
    "residual gap between roots before the switch is reported).",
    "R11 costs: tick-v1 per contract on every leg: one tick of the contract on the order date "
    "plus USD 2.50 per contract per round trip, half per order side; a pack's cost is the mean "
    "over its contracts, in rate bp per USD 3k DV01 per leg. Stress: one full tick per side plus "
    "the same fee. Cost booked half at the entry settlement and half at the exit settlement.",
    "R12 statistics: trades belong to the window of their entry session; a window's daily series "
    "covers its sessions plus its trades' exit sessions (flat = 0). Floored daily t = mean / "
    "max(iid SE, Newey-West lag 10 SE, lag 21 SE). Holm within the card across H1, S1, S2 per "
    "window (two-sided normal p of the floored t); sensitivities X* are not arms of the card and "
    "are not in Holm.",
    "R13 gates: L0 on development (floored t >= 2, 2 of 3 sub-periods 2010-12 / 2013-15 / 2016-18 "
    "with net > 0, gross >= 3x round trip, validation MDE = 2 x sd per trade / sqrt(4 x dev "
    "trades per year) <= development mean net, at least 100 trades); batch 16 admission (dev and "
    "val net > 0, dev floored t >= 1, daily mean without the 5 best days > 0 in both, top "
    "calendar-year share <= 40% dev and <= 60% val, daily correlation with the EOM-1 proxy "
    "(long ZN into the last three sessions of each month, harness 15:00 marks) < 0.3 on pooled "
    "dev + val); recent net > 0; daily correlation with CLOCKWF-1's 2019-2024 full book (frozen "
    "machine, sha256 checked) < 0.3. The card passes only if H1 passes all of them.",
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


def post_pass_allowed(results_path: Path) -> bool:
    """True only when the sealed run's ``results.json`` records an H1 pass of the card."""
    if not results_path.is_file():
        return False
    res = json.loads(results_path.read_text())
    if res.get("post_pass_read"):
        return False
    h1 = res.get("cards", {}).get(CARD, {}).get("H1", {})
    return bool(h1.get("all_gates_pass") is True and res.get("loaded_max_date", "9") < "2025")


# ------------------------------------------------------------------ readers


def partition_files(root_dir: Path, end: date) -> list[Path]:
    """``year=*/part.parquet`` files with a year at or before ``end``'s year (seal by path)."""
    out = []
    for p in sorted(root_dir.glob("year=*/part.parquet")):
        year = int(p.parent.name.removeprefix("year="))
        if year <= end.year:
            out.append(p)
    if not out:
        msg = f"no partitions under {root_dir.name} up to {end.year}"
        raise FileNotFoundError(msg)
    return out


STRIP_COLS: Final = (
    "trade_date",
    "family",
    "contract_key",
    "forward_position",
    "rate_pct",
    "tick_px",
    "reference_start",
    "reference_end",
    "available_at",
)


def load_strip(root: str, end: date) -> pd.DataFrame:
    """Quarterly rows of one root, trade dates at or before ``end`` (ruling R1)."""
    files = partition_files(STRIP_DIR / f"root={root}", end)
    s = pd.concat([pd.read_parquet(f, columns=list(STRIP_COLS)) for f in files], ignore_index=True)
    s = s.loc[s["family"].eq("quarterly")].drop(columns="family")
    s = s.assign(
        trade_date=pd.to_datetime(s["trade_date"]).dt.date,
        reference_start=pd.to_datetime(s["reference_start"]).dt.date,
        reference_end=pd.to_datetime(s["reference_end"]).dt.date,
    )
    s = s.loc[s["trade_date"] <= end].reset_index(drop=True)
    guard(f"strip:{root}", s["trade_date"], end)
    return s


def load_iv(end: date) -> pd.DataFrame:
    """30-day constant-maturity ZN ATM price IV with ``available_at`` (ruling R6)."""
    files = partition_files(IV_DIR, end)
    cols = ["trade_date", "available_at", "target_days", "atm_iv_ann"]
    iv = pd.concat([pd.read_parquet(f, columns=cols) for f in files], ignore_index=True)
    iv = iv.assign(trade_date=pd.to_datetime(iv["trade_date"]).dt.date)
    iv = iv.loc[(iv["trade_date"] <= end) & iv["target_days"].eq(IV_TARGET_DAYS)]
    iv = iv.loc[np.isfinite(iv["atm_iv_ann"].to_numpy(dtype=float))]
    guard("zn_iv_30d", iv["trade_date"], end)
    return iv.sort_values("available_at").reset_index(drop=True)


def load_gsw(end: date) -> pd.DataFrame:
    """GSW rows dated at or before ``end`` with finite parameters and 7-year par yield."""
    g = load_gsw_curve()
    g = g.loc[g["date"] < pd.Timestamp(end + timedelta(days=1), tz="UTC")]
    guard("gsw", g["date"], end)
    need = ["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2", f"SVENPY{PAR_YEARS:02d}"]
    g = g.dropna(subset=need)
    return g.assign(day=g["date"].dt.date).reset_index(drop=True)


# ------------------------------------------------------------------ curve maths (pure)


def svensson_zero(params: FloatArray, m: FloatArray) -> FloatArray:
    """Svensson zero yield (cc percent) for rows of ``params`` and a matrix of maturities.

    Args:
        params: shape (n, 6): BETA0, BETA1, BETA2, BETA3 (percent), TAU1, TAU2 (years).
        m: shape (n, j) maturities in years (> 0).

    Returns:
        Shape (n, j) continuously compounded zero yields in percent (GSW 2007 eq. 22; a zero
        BETA3 uses TAU2 = 1, as ``ustalpha.data.gsw.zero_yield``).
    """
    b0, b1, b2, b3, t1, t2 = (params[:, i : i + 1] for i in range(6))
    t2 = np.where(b3 == 0, 1.0, t2)
    x1 = m / t1
    x2 = m / t2
    l1 = -np.expm1(-x1) / x1
    l2 = -np.expm1(-x2) / x2
    return b0 + b1 * l1 + b2 * (l1 - np.exp(-x1)) + b3 * (l2 - np.exp(-x2))


def window_forward(params: FloatArray, t1: FloatArray, t2: FloatArray) -> FloatArray:
    """Average instantaneous forward over [t1, t2] (cc percent) = (t2 y2 - t1 y1) / (t2 - t1)."""
    y1 = svensson_zero(params, t1)
    y2 = svensson_zero(params, t2)
    return (t2 * y2 - t1 * y1) / (t2 - t1)


def par_mod_duration(y_pct: FloatArray | float, years: int = PAR_YEARS) -> FloatArray:
    """Modified duration of a semiannual par bond at yield ``y_pct`` (percent)."""
    y = np.asarray(y_pct, dtype=float) / 100.0
    return (1.0 - (1.0 + y / 2.0) ** (-2 * years)) / y


def convexity_bp(sigma: FloatArray, tt_def: FloatArray, tt_front: FloatArray) -> FloatArray:
    """C = 0.5 sigma^2 (mean T1 T2 deferred - mean T1 T2 front), bp (sigma decimal a year)."""
    return 0.5 * sigma**2 * (tt_def - tt_front) * 1e4


def rolling_prev_z(e: FloatArray, lookback: int = Z_LOOKBACK) -> FloatArray:
    """Z of each finite e against the previous ``lookback`` finite values (ddof 1; ruling R10)."""
    out = np.full(len(e), np.nan)
    idx = np.flatnonzero(np.isfinite(e))
    vals = e[idx]
    for j in range(lookback, len(vals)):
        prev = vals[j - lookback : j]
        sd = float(prev.std(ddof=1))
        if sd > 0:
            out[idx[j]] = (vals[j] - float(prev.mean())) / sd
    return out


def gsw_row_index(gsw_days: Sequence[date], session: date) -> int:
    """Index of the latest GSW row dated strictly before ``session`` (-1 if none)."""
    days = np.array(gsw_days, dtype="datetime64[D]")
    return int(np.searchsorted(days, np.datetime64(session), side="left")) - 1


# ------------------------------------------------------------------ calendar and signal


@dataclass(frozen=True, slots=True, kw_only=True)
class Calendar:
    """Master sessions (ruling R2), ascending, with the signal root of each."""

    days: tuple[date, ...]
    root: tuple[str, ...]
    pos: dict[date, int] = field(repr=False)

    @property
    def n(self) -> int:
        """Number of sessions."""
        return len(self.days)


def make_calendar(ge_days: Iterable[date], sr3_days: Iterable[date], end: date) -> Calendar:
    """GE sessions before the switch, SR3 sessions from it, from ``DATA_FIRST`` to ``end``."""
    a = sorted({d for d in ge_days if DATA_FIRST <= d < STIR_SWITCH})
    b = sorted({d for d in sr3_days if STIR_SWITCH <= d <= end})
    days = tuple(a + b)
    roots = tuple(["GE"] * len(a) + ["SR3"] * len(b))
    return Calendar(days=days, root=roots, pos={d: i for i, d in enumerate(days)})


@dataclass(frozen=True, slots=True, kw_only=True)
class RootBook:
    """One root's settlements: rate (percent) and tick (points) by date x contract key."""

    rate: pd.DataFrame
    tick: pd.DataFrame
    keys_by_k: pd.DataFrame  # date x forward_position (1..20) -> contract key
    ref_start: dict[str, date]
    ref_end: dict[str, date]
    avail: pd.Series  # date -> latest available_at


def root_book(strip: pd.DataFrame) -> RootBook:
    """Pivot one root's strip (pure)."""
    rate = strip.pivot_table(
        index="trade_date", columns="contract_key", values="rate_pct", aggfunc="first"
    )
    tick = strip.pivot_table(
        index="trade_date", columns="contract_key", values="tick_px", aggfunc="first"
    )
    ranked = strip.loc[strip["forward_position"].between(1, 20) & strip["rate_pct"].notna()]
    if ranked.duplicated(["trade_date", "forward_position"]).any():
        msg = "duplicate forward_position in one session"
        raise ValueError(msg)
    keys = ranked.pivot_table(
        index="trade_date", columns="forward_position", values="contract_key", aggfunc="first"
    )
    keys.columns = [int(c) for c in keys.columns]
    refs = strip.drop_duplicates("contract_key").set_index("contract_key")
    if strip.groupby("contract_key")["reference_start"].nunique().max() > 1:
        msg = "a contract with two reference periods"
        raise ValueError(msg)
    return RootBook(
        rate=rate,
        tick=tick,
        keys_by_k=keys,
        ref_start=refs["reference_start"].to_dict(),
        ref_end=refs["reference_end"].to_dict(),
        avail=strip.groupby("trade_date")["available_at"].max(),
    )


def mark_at(day: date) -> pd.Timestamp:
    """15:00 New York of ``day`` in UTC."""
    return pd.Timestamp(day.isoformat() + " 15:00").tz_localize(NY).tz_convert("UTC")


@dataclass(frozen=True, slots=True, kw_only=True)
class Signal:
    """Per-session residual pieces for one root (bp; NaN where undefined)."""

    s_fut: FloatArray
    s_fwd: FloatArray
    s_fwd_lag: FloatArray
    c: FloatArray
    c_lit: FloatArray
    legs: list[tuple[str, ...] | None]


def iv_asof(iv: pd.DataFrame, days: Sequence[date]) -> FloatArray:
    """Latest 30-day IV with available_at <= 15:00 New York of each day, <= 7 days old (R6)."""
    t = pd.DatetimeIndex([mark_at(d) for d in days])
    av = pd.DatetimeIndex(iv["available_at"])
    j = np.searchsorted(av.asi8, t.asi8, side="right") - 1
    out = np.full(len(days), np.nan)
    vals = iv["atm_iv_ann"].to_numpy(dtype=float)
    vday = list(iv["trade_date"])
    for i, (d, jj) in enumerate(zip(days, j, strict=True)):
        if jj >= 0 and (d - vday[jj]).days <= IV_MAX_AGE_DAYS:
            out[i] = vals[jj]
    return out


def gsw_lag_index(gsw: pd.DataFrame, days: Sequence[date]) -> IntArray:
    """XGSWLAG: latest GSW row with available_at <= 15:00 New York of each day (-1 if none)."""
    av = pd.DatetimeIndex(gsw["available_at"]).asi8
    order = np.argsort(av, kind="stable")
    t = pd.DatetimeIndex([mark_at(d) for d in days]).asi8
    j = np.searchsorted(av[order], t, side="right") - 1
    return np.where(j >= 0, order[np.clip(j, 0, None)], -1).astype(np.int64)


def build_signal(book: RootBook, days: Sequence[date], gsw: pd.DataFrame, iv: FloatArray) -> Signal:
    """Residual pieces of one root on ``days`` (rulings R4-R6)."""
    n = len(days)
    params_all = gsw[["BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2"]].to_numpy(dtype=float)
    y7_all = gsw[f"SVENPY{PAR_YEARS:02d}"].to_numpy(dtype=float)
    gdays = list(gsw["day"])
    g_idx = np.array([gsw_row_index(gdays, d) for d in days], dtype=np.int64)
    g_lag = gsw_lag_index(gsw, days)
    s_fut = np.full(n, np.nan)
    s_fwd = np.full(n, np.nan)
    s_fwd_lag = np.full(n, np.nan)
    c = np.full(n, np.nan)
    c_lit = np.full(n, np.nan)
    legs: list[tuple[str, ...] | None] = [None] * n
    nf = len(FRONT)
    for i, d in enumerate(days):
        if d not in book.keys_by_k.index:
            continue
        row = book.keys_by_k.loc[d]
        keys = [row.get(k) for k in USED]
        if any(not isinstance(k, str) for k in keys):
            continue
        ks = tuple(str(k) for k in keys)
        rates = book.rate.loc[d, list(ks)].to_numpy(dtype=float)
        if not np.isfinite(rates).all():
            continue
        legs[i] = ks
        s_fut[i] = (rates[nf:].mean() - rates[:nf].mean()) * BP_PER_PCT
        rs = np.array([(book.ref_start[k] - d).days for k in ks], dtype=float) / YEAR_DAYS
        re = np.array([(book.ref_end[k] - d).days for k in ks], dtype=float) / YEAR_DAYS
        tt = rs * re
        dtt = tt[nf:].mean() - tt[:nf].mean()
        for gi, target in ((g_idx[i], s_fwd), (g_lag[i], s_fwd_lag)):
            if gi < 0:
                continue
            shift = (d - gdays[gi]).days / YEAR_DAYS
            f = window_forward(
                params_all[gi : gi + 1], (rs + shift)[None, :], (re + shift)[None, :]
            )
            target[i] = (f[0, nf:].mean() - f[0, :nf].mean()) * BP_PER_PCT
        gi = g_idx[i]
        if gi >= 0 and np.isfinite(iv[i]):
            y7 = y7_all[gi]
            sigma = iv[i] / float(par_mod_duration(y7))
            c[i] = float(convexity_bp(np.array(sigma), np.array(dtt), np.array(0.0)))
            sig_lit = iv[i] * y7 / 100.0
            c_lit[i] = float(convexity_bp(np.array(sig_lit), np.array(dtt), np.array(0.0)))
    return Signal(s_fut=s_fut, s_fwd=s_fwd, s_fwd_lag=s_fwd_lag, c=c, c_lit=c_lit, legs=legs)


def residuals(sig: Signal) -> dict[str, FloatArray]:
    """Residual variants (bp) by signal key."""
    return {
        "main": sig.s_fut - sig.s_fwd - sig.c,
        "noC": sig.s_fut - sig.s_fwd,
        "literal": sig.s_fut - sig.s_fwd - sig.c_lit,
        "gswlag": sig.s_fut - sig.s_fwd_lag - sig.c,
    }


# ------------------------------------------------------------------ trades


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One round trip of the two-pack spread (bp per USD 3k DV01 per leg)."""

    decision_idx: int
    entry_idx: int
    exit_idx: int
    side: int  # +1 = long deferred futures / short front futures
    gross: float
    cost: float
    stress: float
    pnl: dict[int, float]  # session index -> mark-to-market gross
    exit_reason: str
    opposite_sessions: int


def leg_mean_rate(book: RootBook, day: date, keys: Sequence[str]) -> float:
    """Mean rate (percent) of the contracts on ``day``; NaN if any is unmarked."""
    if day not in book.rate.index:
        return math.nan
    v = book.rate.loc[day, list(keys)].to_numpy(dtype=float)
    return float(v.mean()) if np.isfinite(v).all() else math.nan


def side_cost(book: RootBook, day: date, keys: Sequence[str], tick_mult: float) -> float:
    """One order side of a pack, rate bp per USD 3k DV01 (tick-v1 or the stress; R11)."""
    tick_bp = book.tick.loc[day, list(keys)].to_numpy(dtype=float) * BP_PER_PCT
    if not np.isfinite(tick_bp).all():
        msg = f"missing tick on {day}"
        raise ValueError(msg)
    return float(np.mean(tick_mult * tick_bp + 0.5 * FEE_BP_RT))


def complete(book: RootBook, day: date, keys: Sequence[str]) -> bool:
    """All contracts settle on ``day``."""
    return math.isfinite(leg_mean_rate(book, day, keys))


def mark_to_market(
    book: RootBook, cal: Calendar, legs: Sequence[str], entry: int, exit_idx: int, *, side: int
) -> tuple[dict[int, float], float]:
    """Daily gross of the two-pack spread from entry to exit and its total (ruling R8).

    Long deferred futures gain when deferred rates fall; short front futures gain when front
    rates rise; ``side`` +1 is that position. A session with a missing leg is spanned.
    """
    nf = len(FRONT)
    front, deferred = legs[:nf], legs[nf:]
    pnl: dict[int, float] = {}
    prev_f = leg_mean_rate(book, cal.days[entry], front)
    prev_d = leg_mean_rate(book, cal.days[entry], deferred)
    first_f, first_d = prev_f, prev_d
    for j in range(entry + 1, exit_idx + 1):
        rf = leg_mean_rate(book, cal.days[j], front)
        rd = leg_mean_rate(book, cal.days[j], deferred)
        if not (math.isfinite(rf) and math.isfinite(rd)):
            continue
        pnl[j] = side * ((rf - prev_f) - (rd - prev_d)) * BP_PER_PCT
        prev_f, prev_d = rf, rd
    return pnl, side * ((prev_f - first_f) - (prev_d - first_d)) * BP_PER_PCT


def simulate(
    z: FloatArray,
    legs: Sequence[tuple[str, ...] | None],
    cal: Calendar,
    books: Mapping[str, RootBook],
    spec: ArmSpec,
) -> tuple[list[Trade], dict[str, int]]:
    """Run the state machine of ruling R9 on the master calendar."""
    trades: list[Trade] = []
    counts = {"dropped_after_data_end": 0, "entry_not_found": 0}
    nf = len(FRONT)
    i = 0
    while i < cal.n:
        zi = z[i]
        legs_i = legs[i]
        if not (math.isfinite(zi) and abs(zi) > spec.entry and legs_i is not None):
            i += 1
            continue
        book = books[cal.root[i]]
        front, deferred = legs_i[:nf], legs_i[nf:]
        entry = next(
            (
                j
                for j in range(i + spec.delay, min(i + spec.delay + 6, cal.n))
                if complete(book, cal.days[j], legs_i)
            ),
            None,
        )
        if entry is None:
            counts["entry_not_found"] += 1
            i += 1
            continue
        side = (1 if zi > 0 else -1) * spec.direction
        stop = entry + MAX_HOLD
        exit_idx: int | None = None
        reason = "time"
        opposite = 0
        for m in range(entry + 1 - spec.delay, min(stop, cal.n)):
            zm = z[m]
            if math.isfinite(zm) and np.sign(zm) != np.sign(zi) and abs(zm) > spec.entry:
                opposite += 1
            if math.isfinite(zm) and abs(zm) < spec.exit:
                cand = m + spec.delay
                if cand < stop:
                    exit_idx, reason = cand, "z"
                break
        if exit_idx is None:
            exit_idx = stop
        while exit_idx < cal.n and not complete(book, cal.days[exit_idx], legs_i):
            exit_idx += 1
        if exit_idx >= cal.n:
            counts["dropped_after_data_end"] += 1
            break
        pnl, gross = mark_to_market(book, cal, legs_i, entry, exit_idx, side=side)
        d_in, d_out = cal.days[entry], cal.days[exit_idx]
        cost = sum(side_cost(book, d, k, 0.5) for d in (d_in, d_out) for k in (front, deferred))
        stress = sum(side_cost(book, d, k, 1.0) for d in (d_in, d_out) for k in (front, deferred))
        trades.append(
            Trade(
                decision_idx=i,
                entry_idx=entry,
                exit_idx=exit_idx,
                side=side,
                gross=gross,
                cost=cost,
                stress=stress,
                pnl=pnl,
                exit_reason=reason,
                opposite_sessions=opposite,
            )
        )
        i = exit_idx if spec.delay > 0 else exit_idx + 1
    return trades, counts


def booked(trade: Trade, cost_kind: str) -> dict[int, float]:
    """Daily pieces of a trade: MTM gross less half the round trip at entry and exit (R12)."""
    c = {"cost": trade.cost, "stress": trade.stress, "none": 0.0}[cost_kind]
    out = dict(trade.pnl)
    out[trade.entry_idx] = out.get(trade.entry_idx, 0.0) - c / 2
    out[trade.exit_idx] = out.get(trade.exit_idx, 0.0) - c / 2
    return out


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
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (ruling R12)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def r4(x: float) -> float:
    """Round for JSON (NaN kept; written as null)."""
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


def daily_series(trades: Sequence[Trade], sessions: IntArray, n: int, cost_kind: str) -> FloatArray:
    """Window daily series: its sessions plus its trades' exit sessions (ruling R12)."""
    full = np.zeros(n)
    used = np.zeros(n, dtype=bool)
    used[sessions] = True
    for t in trades:
        for j, v in booked(t, cost_kind).items():
            full[j] += v
            used[j] = True
    return full[np.flatnonzero(used)]


def full_daily(trades: Sequence[Trade], n: int) -> FloatArray:
    """Net daily series of all trades on the whole calendar."""
    out = np.zeros(n)
    for t in trades:
        for j, v in booked(t, "cost").items():
            out[j] += v
    return out


def window_stats(trades: Sequence[Trade], cal: Calendar, lo: date, hi: date) -> dict[str, Any]:
    """Per-window statistics of one arm (aggregates only)."""
    sess = window_idx(cal, lo, hi)
    tr = [t for t in trades if lo <= cal.days[t.entry_idx] <= hi]
    n = len(tr)
    out: dict[str, Any] = {"trades": n, "sessions": len(sess)}
    if n == 0 or len(sess) == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    gross = np.array([t.gross for t in tr])
    cost = np.array([t.cost for t in tr])
    stress = np.array([t.stress for t in tr])
    hold = np.array([t.exit_idx - t.entry_idx for t in tr], dtype=float)
    net = gross - cost
    daily = daily_series(tr, sess, cal.n, "cost")
    years = np.array([cal.days[t.entry_idx].year for t in tr])
    total = float(net.sum())
    shares = (
        [float(net[years == y].sum()) / total for y in set(years.tolist())] if total > 0 else []
    )
    srt = np.sort(daily)
    ex5 = srt[: max(len(srt) - BEST_N, 0)]
    side = np.array([t.side for t in tr])
    sd_d = float(daily.std(ddof=1)) if len(daily) > 1 else math.nan
    return out | {
        "mean_hold_sessions": r4(float(hold.mean())),
        "exit_by_z_share": r4(float(np.mean([t.exit_reason == "z" for t in tr]))),
        "trades_with_opposite_z": int(sum(t.opposite_sessions > 0 for t in tr)),
        "gross": r4(float(gross.mean())),
        "net": r4(float(net.mean())),
        "round_trip": r4(float(cost.mean())),
        "gross_over_rt": r4(float(gross.mean() / cost.mean())),
        "net_stress": r4(float((gross - stress).mean())),
        "t_floored": r4(floored_t(daily)),
        "t_floored_gross": r4(floored_t(daily_series(tr, sess, cal.n, "none"))),
        "t_floored_stress": r4(floored_t(daily_series(tr, sess, cal.n, "stress"))),
        "sd_net_trade": r4(float(net.std(ddof=1))) if n > 1 else math.nan,
        "hit_rate": r4(float((net > 0).mean())),
        "daily_sessions": len(daily),
        "daily_mean_ex_best5": r4(float(ex5.mean())) if len(ex5) else math.nan,
        "sharpe_annual": r4(float(daily.mean()) / sd_d * math.sqrt(252)) if sd_d > 0 else math.nan,
        "trades_per_year": r4(n / (len(sess) / 252.0)),
        "max_year_share": r4(max(shares)) if shares else math.nan,
        "by_year": {
            str(y): {"n": int((years == y).sum()), "net": r4(float(net[years == y].mean()))}
            for y in sorted(set(years.tolist()))
        },
        "steepener_fade": {  # z < -threshold: sell deferred futures, buy front
            "n": int((side < 0).sum()),
            "net": r4(float(net[side < 0].mean())) if (side < 0).any() else math.nan,
        },
        "flattener_fade": {
            "n": int((side > 0).sum()),
            "net": r4(float(net[side > 0].mean())) if (side > 0).any() else math.nan,
        },
    }


def subperiods(trades: Sequence[Trade], cal: Calendar) -> dict[str, float]:
    """Development net per trade by sub-period (entry date)."""
    out: dict[str, float] = {}
    for k, (a, b) in SUBPERIODS.items():
        v = [t.gross - t.cost for t in trades if a <= cal.days[t.entry_idx] <= b]
        out[k] = r4(float(np.mean(v))) if v else math.nan
    return out


def l0_gates(dev: Mapping[str, Any], sub: Mapping[str, float]) -> dict[str, Any]:
    """PROCESS section 1 gates on development (ruling R13)."""
    if dev["trades"] == 0:
        return {"pass": False, "gates": {}, "val_mde": math.nan}
    pos = sum(1 for v in sub.values() if math.isfinite(v) and v > 0)
    tpy = dev["trades_per_year"]
    sd = dev.get("sd_net_trade", math.nan)
    mde = 2.0 * sd / math.sqrt(VAL_YEARS * tpy) if tpy and math.isfinite(sd) else math.nan
    g = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_mean": bool(math.isfinite(mde) and mde <= dev["net"]),
        "trades_ge_100": dev["trades"] >= UNDERPOWERED_N,
    }
    return {"gates": g, "val_mde": r4(mde), "pass": all(g.values())}


def _pos(x: Any) -> bool:
    return bool(isinstance(x, float | int) and math.isfinite(x) and x > 0)


def _le(x: Any, cap: float) -> bool:
    return bool(isinstance(x, float | int) and math.isfinite(x) and x <= cap)


def admission(st: Mapping[str, Mapping[str, Any]], eom_corr: float) -> dict[str, Any]:
    """Batch 16 admission plus the recent check (ruling R13)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]
    c = {
        "dev_net_gt_0": _pos(dev.get("net")),
        "val_net_gt_0": _pos(val.get("net")),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": _pos(dev.get("daily_mean_ex_best5")),
        "val_ex_best5_gt_0": _pos(val.get("daily_mean_ex_best5")),
        "dev_year_share_le_40": _le(dev.get("max_year_share"), ADMIT_DEV_SHARE),
        "val_year_share_le_60": _le(val.get("max_year_share"), ADMIT_VAL_SHARE),
        "eom_corr_lt_0p3": bool(math.isfinite(eom_corr) and eom_corr < ADMIT_CORR),
    }
    return {
        "checks": c,
        "batch16_admitted": all(c.values()),
        "recent_net_gt_0": _pos(rec.get("net")),
        "eom_corr_devval": r4(eom_corr),
    }


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN when either is constant)."""
    if len(a) < 3 or a.std() == 0 or b.std() == 0:
        return math.nan
    return float(np.corrcoef(a, b)[0, 1])


def eom_proxy(cal: Calendar, end: date) -> FloatArray:
    """EOM-1 proxy on the master calendar: long ZN into the last 3 ZN sessions of each month."""
    gsw = load_gsw_curve()
    gsw = gsw.loc[gsw["date"] < pd.Timestamp(end + timedelta(days=1), tz="UTC")]
    guard("gsw", gsw["date"], end)
    marks._gsw = lambda: gsw  # DV01s only from the cut curve (R1)
    zn = marks.treasury_marks(["ZN"], sample="recent")
    zn = zn.loc[zn["session_date"] <= end].reset_index(drop=True)
    guard("marks:ZN", zn["session_date"], end)
    month = pd.Series([d.year * 12 + d.month for d in zn["session_date"]])
    rank = month.groupby(month).cumcount(ascending=False).to_numpy()
    r = zn["long_ret_bp"].to_numpy(dtype=float)
    r = np.where(np.isfinite(r) & (rank <= 2), r, 0.0)
    s = pd.Series(r, index=list(zn["session_date"]))
    return s.reindex(list(cal.days)).fillna(0.0).to_numpy(dtype=float)


# ------------------------------------------------------------------ CLOCKWF-1


def _load_frozen() -> ModuleType:
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b50n", FROZEN_PATH)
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


def diag_stats(x: FloatArray, cal: Calendar, lo: date, hi: date) -> dict[str, float]:
    """Mean, sd and count of a per-session series inside a window (finite values)."""
    idx = window_idx(cal, lo, hi)
    v = x[idx]
    v = v[np.isfinite(v)]
    if len(v) < 2:
        return {"n": len(v), "mean": math.nan, "sd": math.nan}
    return {"n": len(v), "mean": r4(float(v.mean())), "sd": r4(float(v.std(ddof=1)))}


@dataclass(frozen=True, slots=True, kw_only=True)
class Built:
    """Everything the arms need."""

    cal: Calendar
    books: dict[str, RootBook]
    sig: Signal
    res: dict[str, FloatArray]
    z: dict[str, FloatArray]
    info: dict[str, Any]


def build(cfg: Config) -> Built:
    """Load the inputs and compute the per-session residuals and z (rulings R1-R6, R10)."""
    ge_end = min(cfg.end, date(2023, 12, 31))
    strips = {"GE": load_strip("GE", ge_end), "SR3": load_strip("SR3", cfg.end)}
    books = {r: root_book(s) for r, s in strips.items()}
    cal = make_calendar(books["GE"].rate.index, books["SR3"].rate.index, cfg.end)
    # publication: a session's settlement is public before the next master session's 15:00
    for i in range(cal.n - 1):
        av = books[cal.root[i]].avail.get(cal.days[i])
        if av is not None and av > mark_at(cal.days[i + 1]):
            msg = f"settlement of {cal.days[i]} not public by the next 15:00 settlement"
            raise ValueError(msg)
    gsw = load_gsw(cfg.end)
    iv = iv_asof(load_iv(cfg.end), cal.days)
    sigs = {}
    for root in ("GE", "SR3"):
        sigs[root] = build_signal(books[root], cal.days, gsw, iv)
    use_ge = np.array([r == "GE" for r in cal.root])

    def pick(name: str) -> FloatArray:
        return np.where(use_ge, getattr(sigs["GE"], name), getattr(sigs["SR3"], name))

    sig = Signal(
        s_fut=pick("s_fut"),
        s_fwd=pick("s_fwd"),
        s_fwd_lag=pick("s_fwd_lag"),
        c=pick("c"),
        c_lit=pick("c_lit"),
        legs=[sigs[r].legs[i] for i, r in enumerate(cal.root)],
    )
    res = residuals(sig)
    z = {k: rolling_prev_z(v) for k, v in res.items()}
    # residual gap between roots over the 60 GE sessions before the switch (R10 diagnostic)
    pre = [i for i, d in enumerate(cal.days) if d < STIR_SWITCH][-60:]
    gap = residuals(sigs["SR3"])["main"][pre] - residuals(sigs["GE"])["main"][pre]
    gap = gap[np.isfinite(gap)]
    first_z = next((cal.days[i] for i in range(cal.n) if math.isfinite(z["main"][i])), None)
    info = {
        "sessions": cal.n,
        "sessions_ge": int(use_ge.sum()),
        "sessions_sr3": int((~use_ge).sum()),
        "sessions_with_e": int(np.isfinite(res["main"]).sum()),
        "sessions_without_iv": int((~np.isfinite(iv)).sum()),
        "first_z_session": first_z.isoformat() if first_z else None,
        "switch_gap_sr3_minus_ge_e_bp": {
            "n": len(gap),
            "mean": r4(float(gap.mean())) if len(gap) else math.nan,
            "sd": r4(float(gap.std(ddof=1))) if len(gap) > 1 else math.nan,
        },
    }
    return Built(cal=cal, books=books, sig=sig, res=res, z=z, info=info)


def run(cfg: Config) -> dict[str, Any]:
    """The screen (default sealed run or the post-pass read)."""
    b = build(cfg)
    cal = b.cal
    eom = None if cfg.post_pass else eom_proxy(cal, cfg.end)
    cw = None if cfg.post_pass else clockwf1_book()
    diag = {
        w: {
            "e_bp": diag_stats(b.res["main"], cal, lo, hi),
            "C_bp": diag_stats(b.sig.c, cal, lo, hi),
            "e_noC_bp": diag_stats(b.res["noC"], cal, lo, hi),
            "C_literal_bp": diag_stats(b.sig.c_lit, cal, lo, hi),
            "S_fut_minus_S_fwd_daily_change_bp": diag_stats(
                np.diff(b.res["noC"], prepend=np.nan), cal, lo, hi
            ),
            "share_abs_z_gt_1p5": r4(
                float(
                    np.mean(np.abs(b.z["main"][window_idx(cal, lo, hi)]) > 1.5)  # NaN -> False
                )
            ),
        }
        for w, (lo, hi) in cfg.windows.items()
    }
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cost_id": COST_ID,
        "unit": "rate bp per USD 3k DV01 per leg (two legs per trade)",
        "post_pass_read": cfg.post_pass,
        "rulings": list(RULINGS),
        "data": b.info,
        "diagnostics": diag,
        "cards": {},
        "sensitivities": {},
    }
    card: dict[str, Any] = {}
    sens: dict[str, Any] = {}
    for arm, spec in ARMS.items():
        trades, counts = simulate(b.z[spec.signal], b.sig.legs, cal, b.books, spec)
        st = {w: window_stats(trades, cal, lo, hi) for w, (lo, hi) in cfg.windows.items()}
        a: dict[str, Any] = {"note": spec.note, "windows": st, "counts": counts}
        if not cfg.post_pass:
            assert eom is not None
            assert cw is not None
            full = full_daily(trades, cal.n)
            sub = subperiods(trades, cal)
            a["subperiods_dev"] = sub
            a["l0"] = l0_gates(st["development"], sub)
            dv = np.array(
                [WINDOWS["development"][0] <= d <= WINDOWS["validation"][1] for d in cal.days]
            )
            a["admission"] = admission(st, corr(full[dv], eom[dv]))
            mine = pd.Series(full, index=list(cal.days)).reindex(cw.index).fillna(0.0)
            c = corr(mine.to_numpy(dtype=float), cw.to_numpy(dtype=float))
            a["clockwf1_corr_2019_2024"] = r4(c)
            a["all_gates_pass"] = bool(
                a["l0"]["pass"]
                and a["admission"]["batch16_admitted"]
                and a["admission"]["recent_net_gt_0"]
                and math.isfinite(c)
                and c < ADMIT_CORR
            )
        (card if spec.in_holm else sens)[arm] = a
    for w in cfg.windows:
        ps = {arm: p_two(card[arm]["windows"][w].get("t_floored", math.nan)) for arm in card}
        adj = holm(ps)
        for arm in card:
            card[arm]["windows"][w]["holm_p"] = adj.get(arm, math.nan)
    if not cfg.post_pass:
        card["card_pass"] = bool(card["H1"]["all_gates_pass"])  # H1 alone decides (R13)
    results["cards"][CARD] = card
    results["sensitivities"] = sens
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
    ("gross", "bp", "mean gross bp/trade per USD 3k DV01 per leg"),
    ("net", "bp", "mean net bp/trade tick-v1"),
    ("t_floored", "t", "net daily t, SE max(iid, NW10, NW21)"),
    ("gross_over_rt", "ratio", "mean gross / mean tick-v1 round trip"),
    ("net_stress", "bp", "mean net bp/trade, one tick per side stress"),
    ("mean_hold_sessions", "sessions", "mean holding period"),
    ("sharpe_annual", "ratio", "annualised Sharpe of the daily net"),
)


def trial_rows(results: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only, status ok)."""
    rows: list[dict[str, Any]] = []
    groups = [(results["cards"][CARD], ""), (results["sensitivities"], "sensitivity, ")]
    for arms, tag in groups:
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
                            "candidate_id": f"{CARD}/{arm}/{VARIANT}",
                            "run_id": RUN_ID,
                            "sample": w,
                            "metric": metric,
                            "value": float(v),
                            "unit": unit,
                            "n_obs": int(st["trades"]),
                            "cost_id": COST_ID,
                            "code": code,
                            "status": "ok",
                            "note": f"L0 batch 50 screen N: {tag}{note}",
                        }
                    )
    return rows


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Command line: ``--post-pass-read`` (default off)."""
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single later read (2025-01-01..2026-11-30); only after an H1 pass",
    )
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None) -> int:
    """Run the default screen, or the post-pass read when allowed and asked for."""
    args = parse_args(argv)
    if args.post_pass_read and not post_pass_allowed(HERE / OUT_DEFAULT):
        msg = "refused: results.json does not record an H1 pass of SR3CVX-1"
        raise SystemExit(msg)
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
