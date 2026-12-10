"""L0 batch 50 screen M: SR3CVX-1 (STIR deferred slope against the Treasury forward slope).

Binding text: ``research/signals/L0/batch_2026-12-10_b50_advisers2.md`` (card SR3CVX-1 and the
common rules) and the common rules of ``batch_2026-12-08_b31_clocks.md``. Where the text is silent
or contradicts itself the numbered ``RULINGS`` below decide (written into ``REPORT.md`` before any
return was computed). Run from the repository root::

    uv run --locked python research/signals/L0/claude/b50m/run_b50m.py

Default: every input is cut at 2024-12-31 (development 2010-06-07..2018-12-31, validation
2019-2022, recent 2023-2024), and the CLOCKWF-1 2019-2024 book is rebuilt with the frozen machine
for the correlation. ``--post-pass-read`` is the card's single later read (Claude only): it is
refused unless ``results.json`` records an H1 pass; it loads through 2026-11-30 and reports
2025-01-01..2026-11-30 only. Outputs are aggregates (no price level, no ledger, no cost parameter).
"""

import argparse
import hashlib
import importlib.util
import json
import math
import sys
import tempfile
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data._duckdb import connect_utc
from ustalpha.data.gsw import GSW_PATH, load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.screen import marks

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]

HERE: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261210"
VARIANT: Final = "b50m"
CARD: Final = "SR3CVX-1"
COST_ID: Final = "tick-v1"
OUT_DEFAULT: Final = "results.json"
OUT_POSTPASS: Final = "results_postpass.json"
TRIALS: Final = "trials.jsonl"
NY: Final = ZoneInfo("America/New_York")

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

# Card
FRONT: Final = (5, 6, 7, 8)
BACK: Final = tuple(range(13, 21))
Z_WINDOW: Final = 252
MAX_HOLD: Final = 20
STIR_SWITCH: Final = marks.STIR_SWITCH  # signal sessions before it use GE, from it SR3
BP_PER_POINT: Final = 100.0  # rate bp per IMM index point
DAYS_PER_YEAR: Final = 365.25
PAR_TENOR_YEARS: Final = 7
GSW_PARAMS: Final = ("BETA0", "BETA1", "BETA2", "BETA3", "TAU1", "TAU2")


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One evaluated rule: thresholds, convexity variant, timing, direction, GSW timing."""

    enter: float
    exit: float
    convexity: str  # "normal" (ruling R7), "literal" (card text), "none" (C = 0)
    lag: int = 1  # sessions from the signal settlement to the entry settlement
    direction: int = 1  # +1 fade (ruling R10); -1 the literal leg wording
    gsw_lag: bool = False  # GSW row by publication time instead of by date


ARMS: Final[dict[str, Arm]] = {
    "H1": Arm(enter=1.5, exit=0.5, convexity="normal"),
    "S1": Arm(enter=2.0, exit=0.5, convexity="normal"),
    "S2": Arm(enter=1.5, exit=0.5, convexity="none"),
}
SENSITIVITIES: Final[dict[str, Arm]] = {
    "H1siglit": Arm(enter=1.5, exit=0.5, convexity="literal"),
    "H1legslit": Arm(enter=1.5, exit=0.5, convexity="normal", direction=-1),
    "H1samemark": Arm(enter=1.5, exit=0.5, convexity="normal", lag=0),
    "H1gswlag": Arm(enter=1.5, exit=0.5, convexity="normal", gsw_lag=True),
}

FROZEN_PATH: Final = HERE.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"

RULINGS: Final = (
    "R1 seal and windows: nothing dated 2025-01-01 or later is read. The STIR strip and the ZN "
    "option-IV table are filtered on trade date (and hive year) inside the query; the GSW CSV is "
    "streamed line by line and rows dated after 2024-12-31 are dropped before parsing; the ZN "
    "marks (EOM proxy) are read through the harness cut at the recent window's end. Every input "
    "passes guard() and results.json records the latest date loaded. Windows by the trade's "
    "signal session: development 2010-06-07..2018-12-31, validation 2019-2022, recent 2023-2024.",
    "R2 roots and sessions: the signal session calendar is the GE quarterly settlement dates "
    "before 2022-06-06 and the SR3 quarterly settlement dates from 2022-06-06 (the card's switch; "
    "the repo's STIR_SWITCH). 'Sessions' (z window, 20-session stop) count this calendar.",
    "R3 15:00 mark: the CME daily settlement of each contract (strip settle_px, as rate_pct = "
    "100 - price); GE and SR3 settle on the trade at 14:00 Chicago = 15:00 New York, the "
    "harness's STIR mark. A settlement is public only from the strip's available_at (17:00 UTC "
    "the next calendar day), so the signal of session d is traded at the settlement of the next "
    "session d+1 (batch 16 engine: the first 15:00 mark strictly after the input is public). "
    "Exits use the same one-session lag. Entering at the signal's own settlement is reported as "
    "a sensitivity (H1samemark), not implementable.",
    "R4 contract index k: k = the strip's forward_position (live quarterly contracts whose "
    "reference period has not started, ranked nearest first; this excludes the accruing SR3 stub "
    "and aligns GE k with SR3 k at the switch). k is re-ranked every session, so after a "
    "quarterly expiry the contract that was k becomes k-1. The signal of session d uses d's "
    "ranking; a trade holds the 12 contracts (k = 5-8 and 13-20 on the signal session) fixed by "
    "contract key until exit and is never re-ranked or rolled. A session where any of the 12 "
    "has no settlement has no e (no entry, no exit test; the stop still counts).",
    "R5 maturities: on session d, T1 and T2 of contract k = (reference_start - d) and "
    "(reference_end - d) in days / 365.25 (strip reference dates, third Wednesday to third "
    "Wednesday).",
    "R6 forward windows: GSW row g = the latest row dated strictly before d with all six "
    "Svensson parameters finite (the card: 'the previous session'; no publication lag; the "
    "sensitivity H1gswlag takes the latest row with available_at <= 15:00 New York on d, i.e. "
    "ten weekdays later). For contract k with reference window [rs, re], tau1 = (rs - g) / "
    "365.25, tau2 = (re - g) / 365.25 and the forward = (tau2 z(tau2) - tau1 z(tau1)) / (tau2 - "
    "tau1), the mean of the GSW instantaneous forward over the contract's own window "
    "(Svensson zero z, continuously compounded). S_fwd = mean over k = 13-20 minus mean over "
    "k = 5-8, the same contracts as S_fut. No compounding or day-count conversion to the "
    "futures convention (a near-constant offset; z removes the rolling mean).",
    "R7 sigma: IV = the 30-day constant-maturity ZN ATM implied vol (atm_iv_ann) of the latest "
    "valuation with available_at <= 15:00 New York on d (normally d-1's). That IV is a Black-76 "
    "futures-price vol, so the card's 'implied vol times the yield level' would give a rate vol "
    "only for a lognormal yield vol and makes C about one twentieth of its size. Ruling: the "
    "card's stated object, a normal vol in rate terms, is sigma_N = IV / D, D = modified "
    "duration of a 7-year semiannual par bond at the GSW 7-year par yield y7 (SVENPY07 of the R6 "
    "row): D = (1 - (1 + y7/2)^-14) / y7. The literal sigma = IV x y7 is the sensitivity "
    "H1siglit.",
    "R8 convexity: C = 0.5 sigma_N^2 (mean over k = 13-20 of T1 T2 - mean over k = 5-8 of T1 "
    "T2), in rate bp (sigma in rate units per year, T in years).",
    "R9 residual and z: S_fut = mean F_13..20 - mean F_5..8 (F = 100 - price, in bp); e = "
    "S_fut - S_fwd - C (bp). z_d = (e_d - mean) / sd (ddof 1) of e over the previous 252 "
    "sessions with an e (strictly before d); no z until 252 earlier values exist, so the first "
    "signals are in mid-2011. The z window runs across the GE->SR3 switch.",
    "R10 direction: the card says 'fade' and defines F as a rate, so a too-steep futures slope "
    "(z > 1.5) is faded by a futures flattener: BUY the deferred pack (13-20) and SELL the front "
    "pack (5-8); z < -1.5 the opposite. The card's leg wording ('sell the deferred pack and buy "
    "the front pack' when z > 1.5) is that trade's mirror and would follow the move; it is "
    "reported as the sensitivity H1legslit (gross is exactly H1's with the sign flipped).",
    "R11 size and P&L: each pack carries USD 3k DV01 (front 4 contracts, back 8, equal contract "
    "counts per pack, USD 25 per bp per contract): DV01-neutral. Leg P&L = side x (minus the "
    "mean rate change of its contracts, bp); a trade's gross = front leg + back leg, in bp per "
    "USD 3k DV01 per leg (USD / 3,000). Marked to market at each settlement; a held contract "
    "without a settlement keeps its last one until it has one again.",
    "R12 entry and exit: one position at a time per arm. Flat on session s with |z_s| > enter "
    "(H1 1.5, S1 2.0, S2 1.5 with C = 0): enter at the settlement of s+1 (all 12 contracts "
    "marked there, else no trade). Holding, on each session j from entry with |z_j| < 0.5 "
    "(strict): exit at the settlement of j+1; otherwise exit at the settlement 20 sessions after "
    "entry. After an exit at session x, z_x may open the next trade (entry at x+1). A trade "
    "whose exit would fall after the data end is dropped (seal) and counted. Hold = sessions "
    "from entry to exit.",
    "R13 the switch: a GE trade keeps its GE contracts to its exit (GE settles to 2023-06); "
    "trades signalled from 2022-06-06 use SR3 contracts.",
    "R14 costs: tick-v1 per contract per leg (PROCESS 3): each order side of a leg = mean over "
    "its contracts of half (one tick of that contract on the order date + USD 2.50 / USD 25), "
    "via ustalpha.screen.marks.stir_outright_order_cost_bp; never printed. Round trip = entry "
    "and exit sides of both legs. Stress: one extra tick per side (tick_multiple 2).",
    "R15 daily series and statistics: the daily net is booked on calendar sessions (MTM pieces, "
    "entry-side cost on the entry session, exit-side cost on the exit session); a trade belongs "
    "to the window of its signal session; a window's series covers its sessions plus its "
    "trades' later sessions; flat = 0. Floored t = mean / max(iid SE, Newey-West lag 10, lag 21) "
    "of the daily net. Validation MDE = 2 sd(net per trade) / sqrt(4 x development trades per "
    "year).",
    "R16 L0 pass (H1, development): floored t >= 2, net > 0 in 2 of 3 sub-periods (2010-12, "
    "2013-15, 2016-18, by signal date), mean gross >= 3x mean round trip, validation MDE <= "
    "development net, at least 100 trades (batch 31).",
    "R17 batch 16 admission: development and validation net per trade > 0, development floored "
    "t >= 1, daily mean without the five best days > 0 in both, top calendar-year share <= 40% "
    "(development) and <= 60% (validation), daily correlation with the EOM-1 proxy (long ZN "
    "into the last three sessions of each month, harness 15:00 marks) < 0.3 on development + "
    "validation pooled (ZN calendar, flat = 0); plus recent net > 0 (batch 31).",
    "R18 CLOCKWF-1: daily correlation of each arm's full daily net with the CLOCKWF-1 full-book "
    "daily net, test years 2019-2024, rebuilt by the frozen machine (b42_recon, sha-checked), on "
    "the CLOCKWF-1 calendar (my series reindexed, flat = 0). A pass needs < 0.3.",
    "R19 Holm within the card across H1, S1, S2 per window (two-sided normal p of the floored "
    "t). H1 alone decides; sensitivities are reported, logged, not in Holm.",
    "R20 post-pass: --post-pass-read is refused unless results.json records an H1 pass "
    "(all_gates_pass); it loads to 2026-11-30 and reports 2025-01-01..2026-11-30 only.",
)

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """A row dated after the run's last readable date was loaded."""


class PostPassRefusedError(RuntimeError):
    """The post-pass read was requested without a recorded H1 pass."""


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
    """True only if the sealed run's results file records an H1 pass of the card (R20)."""
    if not results_path.is_file():
        return False
    try:
        res = json.loads(results_path.read_text())
        return res["cards"][CARD]["H1"]["all_gates_pass"] is True
    except KeyError, TypeError, json.JSONDecodeError:
        return False


# ------------------------------------------------------------------ loaders (I/O)


def load_gsw_sealed(end: date, path: Path = GSW_PATH) -> pd.DataFrame:
    """GSW curve with rows dated after ``end`` dropped before parsing (R1).

    The CSV is streamed line by line; the kept text is parsed by the library loader
    (``load_gsw_curve``) from a temporary copy, so the frame matches the library's format.
    """
    keep: list[str] = []
    header_seen = False
    cut = end.isoformat()
    with path.open(encoding="utf-8-sig", newline="") as src:
        for line in src:
            if not header_seen:
                keep.append(line)
                header_seen = line.strip().upper().startswith("DATE,")
                continue
            stamp = line[:10]
            if len(stamp) == 10 and stamp[4] == "-" and stamp <= cut:
                keep.append(line)
    if not header_seen:
        msg = f"no Date header in {path.name}"
        raise ValueError(msg)
    with tempfile.TemporaryDirectory() as tmp:
        cut_path = Path(tmp) / "gsw_sealed.csv"
        cut_path.write_text("".join(keep), encoding="utf-8")
        frame = load_gsw_curve(cut_path)
    guard("gsw", frame["date"], end)
    return frame


def load_strip(end: date) -> pd.DataFrame:
    """Quarterly GE and SR3 strip rows up to ``end`` (GE to its last session, SR3 from 2022)."""
    parts = []
    for root, lo in (("GE", date(2010, 1, 1)), ("SR3", date(2022, 1, 1))):
        s = read_stir_strip(root, lo, end + timedelta(days=1))
        s = s.loc[s["family"].eq("quarterly")]
        parts.append(
            s[
                [
                    "root",
                    "trade_date",
                    "contract_key",
                    "forward_position",
                    "rate_pct",
                    "tick_px",
                    "reference_start",
                    "reference_end",
                ]
            ]
        )
    q = pd.concat(parts, ignore_index=True)
    q["trade_date"] = [pd.Timestamp(str(d)).date() for d in q["trade_date"]]
    for root in ("GE", "SR3"):
        guard(f"stir_strip:{root}", q.loc[q["root"].eq(root), "trade_date"], end)
    return q


_IV_SQL: Final = """
SELECT trade_date, available_at, atm_iv_ann
FROM read_parquet($path, hive_partitioning = true)
WHERE year <= $y1 AND CAST(trade_date AS DATE) <= $end AND target_days = 30
ORDER BY trade_date
"""


def load_iv(end: date) -> pd.DataFrame:
    """ZN 30-day constant-maturity ATM IV (Black-76 price vol, annual) with ``available_at``."""
    path = DATA_DIR / "features" / "v1" / "zn_option_iv" / "constant_maturity" / "year=*"
    with connect_utc() as con:
        df = con.execute(
            _IV_SQL, {"path": str(path / "part.parquet"), "y1": end.year, "end": end}
        ).df()
    df["trade_date"] = pd.to_datetime(df["trade_date"]).dt.date
    df["available_at"] = pd.to_datetime(df["available_at"], utc=True)
    guard("zn_option_iv", df["trade_date"], end)
    return df.dropna(subset=["atm_iv_ann"]).reset_index(drop=True)


def load_zn(cfg: Config, gsw: pd.DataFrame) -> pd.DataFrame:
    """ZN harness 15:00 marks (EOM proxy), DV01 from the sealed GSW curve (R17)."""
    marks._gsw = lambda: gsw  # DV01s only from the cut curve
    if cfg.post_pass:
        version = marks.store.latest_version("rates_1m", DATA_DIR)
        zn = marks._treasury_root("ZN", cfg.end, str(version))
    else:
        zn = marks.treasury_marks(["ZN"], sample="recent")
    zn = zn.loc[zn["session_date"] <= cfg.end].reset_index(drop=True)
    guard("marks:ZN", zn["session_date"], cfg.end)
    return zn


# ------------------------------------------------------------------ curve arithmetic (pure)


def svensson_zero_pct(params: FloatArray, tau: FloatArray) -> FloatArray:
    """Svensson zero yield (continuously compounded percent) row by row.

    Args:
        params: shape (n, 6): BETA0..BETA3 (percent), TAU1, TAU2 (years).
        tau: shape (n, m) maturities in years (> 0).

    Returns:
        Shape (n, m) zero yields in percent (GSW 2007 eq. 22; BETA3 = 0 rows ignore TAU2).
    """
    b0, b1, b2, b3, t1, t2 = (params[:, i : i + 1] for i in range(6))
    t2 = np.where(b3 == 0, 1.0, t2)
    x1 = tau / t1
    x2 = tau / t2
    s1 = -np.expm1(-x1) / x1
    s2 = -np.expm1(-x2) / x2
    return b0 + b1 * s1 + b2 * (s1 - np.exp(-x1)) + b3 * (s2 - np.exp(-x2))


def window_forward_bp(params: FloatArray, tau1: FloatArray, tau2: FloatArray) -> FloatArray:
    """Mean instantaneous forward over [tau1, tau2] (years), continuously compounded, in bp."""
    z1 = svensson_zero_pct(params, tau1)
    z2 = svensson_zero_pct(params, tau2)
    return 100.0 * (tau2 * z2 - tau1 * z1) / (tau2 - tau1)


def par_mod_duration(y_pct: FloatArray, years: int = PAR_TENOR_YEARS) -> FloatArray:
    """Modified duration (years) of a semiannual par bond at par yield ``y_pct`` percent."""
    y = np.asarray(y_pct, dtype=float) / 100.0
    small = np.abs(y) < 1e-9
    safe = np.where(small, 1.0, y)
    d = (1.0 - (1.0 + safe / 2.0) ** (-2 * years)) / safe
    return np.where(small, float(years), d)


def sigma_normal(iv: FloatArray, y7_pct: FloatArray) -> FloatArray:
    """Normal rate vol (decimal per year) from a futures-price vol and the 7y par yield (R7)."""
    return np.asarray(iv, dtype=float) / par_mod_duration(y7_pct)


def sigma_literal(iv: FloatArray, y7_pct: FloatArray) -> FloatArray:
    """The card's literal recipe: IV x the 7-year par yield (decimal) (sensitivity)."""
    return np.asarray(iv, dtype=float) * np.asarray(y7_pct, dtype=float) / 100.0


def convexity_bp(sigma: FloatArray, t1t2_back: FloatArray, t1t2_front: FloatArray) -> FloatArray:
    """C = 0.5 sigma^2 (mean T1T2 back - mean T1T2 front), rate bp (sigma decimal / year)."""
    s = np.asarray(sigma, dtype=float)
    return 0.5 * s * s * (np.asarray(t1t2_back) - np.asarray(t1t2_front)) * 1e4


def rolling_z(e: FloatArray, n: int = Z_WINDOW) -> FloatArray:
    """Return z against the previous ``n`` finite values (strictly earlier; R9)."""
    v = np.asarray(e, dtype=float)
    out = np.full(len(v), np.nan)
    hist: list[float] = []
    for i, x in enumerate(v):
        if not math.isfinite(x):
            continue
        if len(hist) >= n:
            w = np.array(hist[-n:])
            sd = float(w.std(ddof=1))
            if sd > 0:
                out[i] = (x - float(w.mean())) / sd
        hist.append(float(x))
    return out


def gsw_row_before(
    gsw_dates: Sequence[date], ok: Sequence[bool], sessions: Sequence[date]
) -> IntArray:
    """Index of the latest GSW row dated strictly before each session with ``ok`` params (R6)."""
    d = np.array([np.datetime64(x) for x in gsw_dates])
    valid = np.flatnonzero(np.asarray(ok, dtype=bool))
    vd = d[valid]
    s = np.array([np.datetime64(x) for x in sessions])
    pos = np.searchsorted(vd, s, side="left") - 1
    return np.where(pos >= 0, valid[np.clip(pos, 0, None)], -1).astype(np.int64)


def gsw_row_published(
    available_at: pd.Series, ok: Sequence[bool], decision_at: pd.Series
) -> IntArray:
    """Index of the latest GSW row with ``available_at <= decision_at`` (sensitivity)."""
    av = pd.to_datetime(available_at, utc=True).to_numpy(dtype="datetime64[ns]")
    valid = np.flatnonzero(np.asarray(ok, dtype=bool))
    order = valid[np.argsort(av[valid], kind="stable")]
    at = pd.to_datetime(decision_at, utc=True).to_numpy(dtype="datetime64[ns]")
    pos = np.searchsorted(av[order], at, side="right") - 1
    return np.where(pos >= 0, order[np.clip(pos, 0, None)], -1).astype(np.int64)


def mark_at_utc(days: Sequence[date]) -> pd.Series:
    """15:00 New York of each date, UTC."""
    return pd.Series(
        [datetime.combine(d, time(15, 0), tzinfo=NY).astimezone(ZoneInfo("UTC")) for d in days]
    )


# ------------------------------------------------------------------ the signal panel


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """Per signal session: the 12 contract keys and every term of e (NaN where undefined)."""

    days: tuple[date, ...]
    root: tuple[str, ...]
    keys: tuple[tuple[str, ...] | None, ...]  # FRONT then BACK keys on the signal session
    s_fut: FloatArray
    s_fwd: FloatArray
    s_fwd_lag: FloatArray
    c_normal: FloatArray
    c_literal: FloatArray
    sigma_n: FloatArray
    rates: pd.DataFrame  # trade_date x contract_key, rate bp (all GE and SR3 quarterlies)
    ticks: pd.DataFrame  # trade_date x contract_key, tick in rate bp
    key_root: dict[str, str]


def session_days(q: pd.DataFrame) -> list[date]:
    """Signal sessions: GE dates before the switch, SR3 dates from it (R2)."""
    marked = q.loc[q["rate_pct"].notna() & q["forward_position"].notna()]
    ge = {d for d in marked.loc[marked["root"].eq("GE"), "trade_date"] if d < STIR_SWITCH}
    sr = {d for d in marked.loc[marked["root"].eq("SR3"), "trade_date"] if d >= STIR_SWITCH}
    return sorted(ge | sr)


@dataclass(frozen=True, slots=True, kw_only=True)
class Grid:
    """The 12 contracts (k = 5-8 then 13-20) per signal session (R4); NaN / NaT where absent."""

    keys: tuple[tuple[str, ...] | None, ...]
    rate_bp: FloatArray  # (n, 12) F_k in rate bp
    ref_start: npt.NDArray[np.datetime64]  # (n, 12) reference_start
    ref_end: npt.NDArray[np.datetime64]  # (n, 12) reference_end


def contract_grid(q: pd.DataFrame, days: Sequence[date]) -> Grid:
    """Contracts at k = 5-8 and 13-20 of the signal root on each session (R2, R4)."""
    need = (*FRONT, *BACK)
    sel = q.loc[q["forward_position"].isin(need) & q["rate_pct"].notna()]
    sel = sel.assign(k=sel["forward_position"].astype(int))
    by = {(r, d): g for (r, d), g in sel.groupby(["root", "trade_date"], sort=False)}
    n, m = len(days), len(need)
    f_bp = np.full((n, m), np.nan)
    rs = np.full((n, m), np.datetime64("NaT", "D"), dtype="datetime64[D]")
    re_ = np.full((n, m), np.datetime64("NaT", "D"), dtype="datetime64[D]")
    keys: list[tuple[str, ...] | None] = []
    for i, d in enumerate(days):
        g = by.get(("GE" if d < STIR_SWITCH else "SR3", d))
        if g is None or set(g["k"]) != set(need) or g["k"].duplicated().any():
            keys.append(None)
            continue
        g = g.set_index("k").loc[list(need)]
        keys.append(tuple(str(k) for k in g["contract_key"]))
        f_bp[i] = g["rate_pct"].to_numpy(dtype=float) * 100.0
        rs[i] = np.array([np.datetime64(x) for x in g["reference_start"]], dtype="datetime64[D]")
        re_[i] = np.array([np.datetime64(x) for x in g["reference_end"]], dtype="datetime64[D]")
    return Grid(keys=tuple(keys), rate_bp=f_bp, ref_start=rs, ref_end=re_)


def years_between(
    later: npt.NDArray[np.datetime64], earlier: npt.NDArray[np.datetime64]
) -> FloatArray:
    """(later - earlier) in days / 365.25 (R5)."""
    return (later.astype("datetime64[D]") - earlier.astype("datetime64[D]")).astype(
        float
    ) / DAYS_PER_YEAR


def t1t2_means(grid: Grid, days: Sequence[date]) -> tuple[FloatArray, FloatArray]:
    """Mean T1 T2 over k = 13-20 and over k = 5-8, T measured from the session (R5, R8)."""
    d = np.array([np.datetime64(x) for x in days], dtype="datetime64[D]")[:, None]
    tt = years_between(grid.ref_start, d) * years_between(grid.ref_end, d)
    nf = len(FRONT)
    return tt[:, nf:].mean(axis=1), tt[:, :nf].mean(axis=1)


def slope_fwd(grid: Grid, params: FloatArray, gdates: Sequence[date], rows: IntArray) -> FloatArray:
    """S_fwd from the GSW row ``rows[i]`` of each session over the contracts' windows (R6)."""
    n = len(grid.keys)
    out = np.full(n, np.nan)
    has = (rows >= 0) & np.array([k is not None for k in grid.keys])
    if not has.any():
        return out
    idx = np.flatnonzero(has)
    gd = np.array([np.datetime64(gdates[j]) for j in rows[idx]], dtype="datetime64[D]")[:, None]
    tau1 = years_between(grid.ref_start[idx], gd)
    tau2 = years_between(grid.ref_end[idx], gd)
    fw = window_forward_bp(params[rows[idx]], tau1, tau2)
    nf = len(FRONT)
    out[idx] = fw[:, nf:].mean(axis=1) - fw[:, :nf].mean(axis=1)
    return out


def build_panel(q: pd.DataFrame, gsw: pd.DataFrame, iv: pd.DataFrame) -> Panel:
    """Compute S_fut, S_fwd, C for every signal session (R2-R9)."""
    days = session_days(q)
    root_of = ["GE" if d < STIR_SWITCH else "SR3" for d in days]
    grid = contract_grid(q, days)
    nf = len(FRONT)
    s_fut = grid.rate_bp[:, nf:].mean(axis=1) - grid.rate_bp[:, :nf].mean(axis=1)
    t1t2_back, t1t2_front = t1t2_means(grid, days)

    params = gsw.loc[:, list(GSW_PARAMS)].to_numpy(dtype=float)
    ok = np.isfinite(params).all(axis=1) & (params[:, 4] > 0)
    gdates = [pd.Timestamp(x).date() for x in gsw["date"]]
    y7 = gsw["SVENPY07"].to_numpy(dtype=float)
    ok7 = ok & np.isfinite(y7)

    rows_prev = gsw_row_before(gdates, ok7, days)
    rows_pub = gsw_row_published(gsw["available_at"], ok7, mark_at_utc(days))
    s_fwd = slope_fwd(grid, params, gdates, rows_prev)
    s_fwd_lag = slope_fwd(grid, params, gdates, rows_pub)

    # IV known by 15:00 New York of the session; y7 from the R6 row
    iv_av = iv["available_at"].to_numpy(dtype="datetime64[ns]")
    order = np.argsort(iv_av, kind="stable")
    at = mark_at_utc(days).to_numpy(dtype="datetime64[ns]")
    pos = np.searchsorted(iv_av[order], at, side="right") - 1
    ivv = np.where(
        pos >= 0, iv["atm_iv_ann"].to_numpy(dtype=float)[order][np.clip(pos, 0, None)], np.nan
    )
    y7s = np.where(rows_prev >= 0, y7[np.clip(rows_prev, 0, None)], np.nan)
    sig_n = sigma_normal(ivv, y7s)
    sig_l = sigma_literal(ivv, y7s)
    c_n = convexity_bp(sig_n, t1t2_back, t1t2_front)
    c_l = convexity_bp(sig_l, t1t2_back, t1t2_front)

    rates = q.pivot_table(
        index="trade_date", columns="contract_key", values="rate_pct", aggfunc="first"
    ).sort_index()
    ticks = q.pivot_table(
        index="trade_date", columns="contract_key", values="tick_px", aggfunc="first"
    ).sort_index()
    key_root = dict(zip(q["contract_key"].astype(str), q["root"].astype(str), strict=False))
    return Panel(
        days=tuple(days),
        root=tuple(root_of),
        keys=grid.keys,
        s_fut=s_fut,
        s_fwd=s_fwd,
        s_fwd_lag=s_fwd_lag,
        c_normal=c_n,
        c_literal=c_l,
        sigma_n=sig_n,
        rates=(rates * 100.0).reindex(list(days)),
        ticks=(ticks * 100.0).reindex(list(days)),
        key_root=key_root,
    )


def residual(p: Panel, arm: Arm) -> FloatArray:
    """Return e = S_fut - S_fwd - C with the arm's convexity and GSW timing (R9)."""
    fwd = p.s_fwd_lag if arm.gsw_lag else p.s_fwd
    match arm.convexity:
        case "normal":
            c = p.c_normal
        case "literal":
            c = p.c_literal
        case "none":
            c = np.zeros(len(p.days))
        case other:
            msg = f"unknown convexity variant {other!r}"
            raise ValueError(msg)
    return p.s_fut - fwd - c


# ------------------------------------------------------------------ trades


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One pack-vs-pack trade."""

    signal_idx: int
    entry_idx: int
    exit_idx: int
    side: int  # +1 long back / short front (futures flattener), -1 the opposite
    pieces: dict[int, float]  # session index -> gross bp (both legs)
    cost_in: float
    cost_out: float
    stress_in: float
    stress_out: float
    stale_exit: bool

    @property
    def gross(self) -> float:
        """Gross bp per USD 3k DV01 per leg (sum of the two legs)."""
        return float(sum(self.pieces.values()))

    @property
    def cost(self) -> float:
        """tick-v1 round trip, both legs."""
        return self.cost_in + self.cost_out

    @property
    def stress(self) -> float:
        """Stress round trip, both legs."""
        return self.stress_in + self.stress_out

    @property
    def hold(self) -> int:
        """Sessions from entry to exit."""
        return self.exit_idx - self.entry_idx


def leg_side_cost(
    keys: Sequence[str], tick_row: pd.Series, key_root: Mapping[str, str], mult: float
) -> float:
    """One order side of one leg: mean over its contracts of tick-v1 (or stress) (R14)."""
    vals = []
    for k in keys:
        tb = float(tick_row.get(k, np.nan))
        if not math.isfinite(tb):
            tb = float(np.nanmedian(np.array([tick_row.get(x, np.nan) for x in keys], dtype=float)))
        vals.append(marks.stir_outright_order_cost_bp(key_root[k], tb, tick_multiple=mult))
    return float(np.mean(vals))


def order_cost(
    legs: Sequence[Sequence[str]], tick_row: pd.Series, key_root: Mapping[str, str], mult: float
) -> float:
    """One order side of the whole trade (both legs), bp per USD 3k DV01 per leg (R14)."""
    return float(sum(leg_side_cost(leg, tick_row, key_root, mult) for leg in legs))


def simulate(p: Panel, z: FloatArray, arm: Arm) -> tuple[list[Trade], dict[str, int]]:
    """Trades of one arm (R10-R14)."""
    n = len(p.days)
    rates = p.rates.to_numpy(dtype=float)
    col = {str(c): i for i, c in enumerate(p.rates.columns)}
    trades: list[Trade] = []
    counts = {"signals": 0, "no_entry_marks": 0, "dropped_seal": 0, "stale_exit": 0}
    nf = len(FRONT)
    s = 0
    while s < n:
        zs = z[s]
        if not (math.isfinite(zs) and abs(zs) > arm.enter and p.keys[s] is not None):
            s += 1
            continue
        counts["signals"] += 1
        entry = s + arm.lag
        if entry >= n:
            counts["dropped_seal"] += 1
            break
        keys = p.keys[s]
        assert keys is not None
        cols = [col[k] for k in keys]
        if not np.isfinite(rates[entry, cols]).all():
            counts["no_entry_marks"] += 1
            s += 1
            continue
        side = (1 if zs > 0 else -1) * arm.direction
        stop = entry + MAX_HOLD
        exit_idx = stop
        for j in range(entry, min(stop, n)):
            if math.isfinite(z[j]) and abs(z[j]) < arm.exit:
                exit_idx = min(j + arm.lag, stop)
                break
        if exit_idx >= n:
            counts["dropped_seal"] += 1
            break
        # MTM with each held contract's last settlement carried over gaps (R11)
        block = pd.DataFrame(rates[entry : exit_idx + 1, cols]).ffill().to_numpy()
        stale = not np.isfinite(rates[exit_idx, cols]).all()
        d_rate = np.diff(block, axis=0)  # rows: sessions entry+1..exit
        leg_side = np.array([-side] * nf + [side] * (len(keys) - nf), dtype=float)
        # long futures earn -drate; P&L per leg = mean over its contracts
        front = (-(d_rate[:, :nf]) * leg_side[:nf]).mean(axis=1)
        back = (-(d_rate[:, nf:]) * leg_side[nf:]).mean(axis=1)
        pieces = {entry + 1 + i: float(v) for i, v in enumerate(front + back) if math.isfinite(v)}
        ti, tx = p.ticks.iloc[entry], p.ticks.iloc[exit_idx]
        legs = (keys[:nf], keys[nf:])
        trades.append(
            Trade(
                signal_idx=s,
                entry_idx=entry,
                exit_idx=exit_idx,
                side=side,
                pieces=pieces,
                cost_in=order_cost(legs, ti, p.key_root, 1.0),
                cost_out=order_cost(legs, tx, p.key_root, 1.0),
                stress_in=order_cost(legs, ti, p.key_root, 2.0),
                stress_out=order_cost(legs, tx, p.key_root, 2.0),
                stale_exit=stale,
            )
        )
        counts["stale_exit"] += int(stale)
        s = exit_idx  # flat from the exit session: its z may open the next trade
    return trades, counts


# ------------------------------------------------------------------ statistics


def booked(trade: Trade, cost_col: str = "cost") -> dict[int, float]:
    """Daily net of one trade by session index (R15)."""
    out = dict(trade.pieces)
    if cost_col == "cost":
        c_in, c_out = trade.cost_in, trade.cost_out
    elif cost_col == "stress":
        c_in, c_out = trade.stress_in, trade.stress_out
    else:
        c_in = c_out = 0.0
    out[trade.entry_idx] = out.get(trade.entry_idx, 0.0) - c_in
    out[trade.exit_idx] = out.get(trade.exit_idx, 0.0) - c_out
    return out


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
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) (R15)."""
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


def window_idx(days: Sequence[date], lo: date, hi: date) -> IntArray:
    """Session indices of a window."""
    return np.array([i for i, d in enumerate(days) if lo <= d <= hi], dtype=np.int64)


def daily_net(
    trades: Sequence[Trade], sessions: IntArray, n: int, cost_col: str = "cost"
) -> FloatArray:
    """Daily series of the trades on ``sessions`` plus their later sessions (R15)."""
    full = np.zeros(n)
    used = np.zeros(n, dtype=bool)
    used[sessions] = True
    for t in trades:
        for j, v in booked(t, cost_col).items():
            full[j] += v
            used[j] = True
    return full[np.flatnonzero(used)]


def full_daily(trades: Sequence[Trade], n: int, cost_col: str = "cost") -> FloatArray:
    """Daily series of all trades on the whole calendar."""
    out = np.zeros(n)
    for t in trades:
        for j, v in booked(t, cost_col).items():
            out[j] += v
    return out


def window_stats(
    trades: Sequence[Trade], days: Sequence[date], lo: date, hi: date
) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only)."""
    sess = window_idx(days, lo, hi)
    tr = [t for t in trades if lo <= days[t.signal_idx] <= hi]
    n = len(tr)
    out: dict[str, Any] = {"trades": n, "sessions": len(sess)}
    if n == 0 or len(sess) == 0:
        return out | {"gross": math.nan, "net": math.nan, "t_floored": math.nan}
    gross = np.array([t.gross for t in tr])
    cost = np.array([t.cost for t in tr])
    stress = np.array([t.stress for t in tr])
    hold = np.array([t.hold for t in tr], dtype=float)
    net = gross - cost
    nd = len(days)
    daily = daily_net(tr, sess, nd)
    daily_s = daily_net(tr, sess, nd, "stress")
    daily_g = daily_net(tr, sess, nd, "none")
    years = np.array([days[t.signal_idx].year for t in tr])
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
    ex5 = np.sort(daily)[: max(len(daily) - BEST_N, 0)]
    side = np.array([t.side for t in tr])
    sd_daily = float(daily.std(ddof=1)) if len(daily) > 1 else math.nan
    out |= {
        "gross": r4(float(gross.mean())),
        "net": r4(float(net.mean())),
        "gross_over_rt": r4(float(gross.mean() / cost.mean())),
        "net_stress": r4(float((gross - stress).mean())),
        "mean_hold": r4(float(hold.mean())),
        "time_stop_share": r4(float((hold >= MAX_HOLD).mean())),
        "t_floored": r4(floored_t(daily)),
        "t_floored_gross": r4(floored_t(daily_g)),
        "t_floored_stress": r4(floored_t(daily_s)),
        "sd_net_trade": r4(float(net.std(ddof=1))) if n > 1 else math.nan,
        "hit_rate": r4(float((net > 0).mean())),
        "daily_sessions": len(daily),
        "daily_mean": r4(float(daily.mean())),
        "daily_mean_ex_best5": r4(float(ex5.mean())) if len(ex5) else math.nan,
        "sharpe_annual": r4(float(daily.mean() / sd_daily * math.sqrt(252)))
        if sd_daily > 0
        else math.nan,
        "trades_per_year": r4(n / (len(sess) / 252.0)),
        "max_year_share": r4(max(shares)) if shares else math.nan,
        "by_year": by_year,
        "flattener_after_steep": {
            "n": int((side > 0).sum()),
            "net": r4(float(net[side > 0].mean())) if (side > 0).any() else math.nan,
        },
        "steepener_after_flat": {
            "n": int((side < 0).sum()),
            "net": r4(float(net[side < 0].mean())) if (side < 0).any() else math.nan,
        },
    }
    return out


def subperiods(trades: Sequence[Trade], days: Sequence[date]) -> dict[str, float]:
    """Development net per trade by sub-period (signal date)."""
    out: dict[str, float] = {}
    for k, (a, b) in SUBPERIODS.items():
        v = [t.gross - t.cost for t in trades if a <= days[t.signal_idx] <= b]
        out[k] = r4(float(np.mean(v))) if v else math.nan
    return out


def l0_gates(dev: Mapping[str, Any], sub: Mapping[str, float]) -> dict[str, Any]:
    """PROCESS section 1 gates on development (R16)."""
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
    """Batch 16 admission plus the recent check (R17)."""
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


def eom_proxy(zn: pd.DataFrame) -> pd.Series:
    """EOM-1 proxy on the ZN calendar: long ZN into the last three sessions of each month."""
    z = zn.sort_values("session_date").reset_index(drop=True)
    days = list(z["session_date"])
    month = np.array([d.year * 12 + d.month for d in days], dtype=np.int64)
    rank = np.zeros(len(days), dtype=np.int64)
    for i in range(len(days) - 2, -1, -1):
        rank[i] = rank[i + 1] + 1 if month[i] == month[i + 1] else 0
    dv_prev = z["dv01_bp"].shift(1).to_numpy(dtype=float)
    r = (z["mark_px"].to_numpy(dtype=float) - z["prev_px"].to_numpy(dtype=float)) * 100.0 / dv_prev
    r = np.where(np.isfinite(r) & (rank <= 2), r, 0.0)
    return pd.Series(r, index=days)


def series_stats(
    x: FloatArray, days: Sequence[date], windows: Mapping[str, tuple[date, date]]
) -> dict[str, Any]:
    """Mean and sd of a per-session series by window (finite values)."""
    out: dict[str, Any] = {}
    for w, (lo, hi) in windows.items():
        v = np.array([x[i] for i, d in enumerate(days) if lo <= d <= hi], dtype=float)
        v = v[np.isfinite(v)]
        out[w] = {
            "n": len(v),
            "mean": r4(float(v.mean())) if len(v) else math.nan,
            "sd": r4(float(v.std(ddof=1))) if len(v) > 1 else math.nan,
        }
    return out


# ------------------------------------------------------------------ CLOCKWF-1


def _load_frozen() -> ModuleType:
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b50m", FROZEN_PATH)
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


def arm_results(
    p: Panel, arm: Arm, cfg: Config, eom: pd.Series | None, cw: pd.Series | None
) -> tuple[dict[str, Any], list[Trade]]:
    """Trades and every statistic of one arm."""
    e = residual(p, arm)
    z = rolling_z(e)
    trades, counts = simulate(p, z, arm)
    days = p.days
    st = {w: window_stats(trades, days, lo, hi) for w, (lo, hi) in cfg.windows.items()}
    a: dict[str, Any] = {
        "windows": st,
        "counts": counts,
        "e_bp": series_stats(e, days, cfg.windows),
        "z_abs_gt_enter_share": series_stats(
            (np.abs(z) > arm.enter).astype(float) + np.where(np.isfinite(z), 0.0, np.nan),
            days,
            cfg.windows,
        ),
    }
    if cfg.post_pass:
        return a, trades
    assert eom is not None
    assert cw is not None
    full = pd.Series(full_daily(trades, len(days)), index=list(days))
    sub = subperiods(trades, days)
    a["subperiods_dev"] = sub
    a["l0"] = l0_gates(st["development"], sub)
    lo, hi = WINDOWS["development"][0], WINDOWS["validation"][1]
    ez = eom.loc[[lo <= d <= hi for d in eom.index]]
    mine = full.reindex(ez.index).fillna(0.0)
    a["admission"] = admission(st, corr(mine.to_numpy(), ez.to_numpy(dtype=float)))
    mine_cw = full.reindex(cw.index).fillna(0.0)
    c = corr(mine_cw.to_numpy(), cw.to_numpy(dtype=float))
    a["clockwf1_corr_2019_2024"] = r4(c)
    a["all_gates_pass"] = bool(
        a["l0"]["pass"]
        and a["admission"]["batch16_admitted"]
        and a["admission"]["recent_net_gt_0"]
        and math.isfinite(c)
        and c < ADMIT_CORR
    )
    return a, trades


def run(cfg: Config) -> dict[str, Any]:
    """The screen (default sealed run or the post-pass read)."""
    gsw = load_gsw_sealed(cfg.end)
    q = load_strip(cfg.end)
    iv = load_iv(cfg.end)
    p = build_panel(q, gsw, iv)
    eom = None if cfg.post_pass else eom_proxy(load_zn(cfg, gsw))
    cw = None if cfg.post_pass else clockwf1_book()
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "code_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "cost_id": COST_ID,
        "unit": "rate bp per USD 3k DV01 per leg (trade = front leg + back leg)",
        "post_pass_read": cfg.post_pass,
        "rulings": list(RULINGS),
        "data": {
            "signal_sessions": len(p.days),
            "sessions_with_e": int(np.isfinite(p.s_fut - p.s_fwd - p.c_normal).sum()),
            "sessions_missing_contracts": int(sum(k is None for k in p.keys)),
            "convexity_C_normal_bp": series_stats(p.c_normal, p.days, cfg.windows),
            "convexity_C_literal_bp": series_stats(p.c_literal, p.days, cfg.windows),
            "sigma_normal_bp_per_year": series_stats(p.sigma_n * 1e4, p.days, cfg.windows),
            "s_fut_minus_s_fwd_bp": series_stats(p.s_fut - p.s_fwd, p.days, cfg.windows),
        },
        "cards": {},
    }
    cres: dict[str, Any] = {}
    for name, arm in ARMS.items():
        cres[name], _ = arm_results(p, arm, cfg, eom, cw)
    for w in cfg.windows:
        ps = {k: p_two(cres[k]["windows"][w].get("t_floored", math.nan)) for k in ARMS}
        adj = holm(ps)
        for k in ARMS:
            cres[k]["windows"][w]["holm_p"] = adj.get(k, math.nan)
    if not cfg.post_pass:
        cres["card_pass"] = bool(cres["H1"]["all_gates_pass"])  # H1 alone decides (R19)
    results["cards"][CARD] = cres
    if not cfg.post_pass:
        results["sensitivity"] = {
            name: arm_results(p, arm, cfg, eom, cw)[0] for name, arm in SENSITIVITIES.items()
        }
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
    ("net_stress", "bp", "mean net bp/trade, one extra tick per side"),
    ("mean_hold", "sessions", "mean holding period"),
    ("sharpe_annual", "ratio", "annualised Sharpe of the daily net"),
)


def trial_rows(results: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """trials.jsonl rows (finite values only, status ok); sensitivities say so in the note."""
    rows: list[dict[str, Any]] = []
    groups = [(results["cards"][CARD], "")]
    if "sensitivity" in results:
        groups.append((results["sensitivity"], "sensitivity, "))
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
                            "note": f"L0 batch 50 screen M: {tag}{note}",
                        }
                    )
    return rows


def parse_args(argv: Sequence[str] | None = None) -> argparse.Namespace:
    """Command line: ``--post-pass-read`` (default off)."""
    p = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    p.add_argument(
        "--post-pass-read",
        action="store_true",
        help="the card's single later read (2025-01-01..2026-11-30); refused without an H1 pass",
    )
    return p.parse_args(argv)


def main(argv: Sequence[str] | None = None, *, out_dir: Path = HERE) -> int:
    """Run the default screen, or the post-pass read when its flag is given and allowed."""
    args = parse_args(argv)
    if args.post_pass_read and not post_pass_allowed(out_dir / OUT_DEFAULT):
        msg = f"post-pass read refused: {OUT_DEFAULT} records no {CARD} H1 pass (R20)"
        raise PostPassRefusedError(msg)
    cfg = make_config(post_pass=args.post_pass_read)
    results = _clean(run(cfg))
    (out_dir / cfg.out_name).write_text(json.dumps(results, indent=1) + "\n")
    if not cfg.post_pass:
        rows = trial_rows(results, results["code_sha256"])
        (out_dir / TRIALS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    print(f"wrote {cfg.out_name}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
