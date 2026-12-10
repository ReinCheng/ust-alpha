"""OPCOVER-1, RESDRAIN-1 and DLEV-1 (L0 batch 46, screen K, Claude, run ``claude-r0-20261209``).

Pre-registration: ``research/signals/L0/batch_2026-12-09_b46_data.md`` (windows, pass rules) with
its common rules from ``batch_2026-12-08_b31_clocks.md``; card texts (binding) in
``research/ideas/round46_2026-12-09/SCOUT_DATA.md`` (Card 1, Card 4, Card 5). Every data ruling
and public-time assumption is in ``RULINGS`` below and is written into ``REPORT.md`` before any
result.

Run from the repository root::

    uv run --locked python research/signals/L0/claude/b46k/run_b46k.py

Nothing dated 2025-01-01 or later is read: CSV rows are dropped while streaming, parquet reads
are filtered on their year partition or date column, the 15:00 marks come from the screen
readers with ``sample="recent"`` (end 2024-12-31), and ``seal`` records the latest date of every
input and raises on a later one. Outputs (aggregates only; no price level, no cost parameter):
``results.json``, ``trials.jsonl`` and ``REPORT.md`` in this folder.
"""

import csv
import hashlib
import importlib.util
import json
import math
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, time, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final

import numpy as np
import numpy.typing as npt
import pandas as pd

from ustalpha.config import DATA_DIR
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen import marks as mk
from ustalpha.screen.reference import eom1_mtm

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]
type WindowMap = Mapping[str, tuple[date, date]]

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r0-20261209"
TAG: Final = "b46k"
NY: Final = "America/New_York"
SEAL: Final = date(2025, 1, 1)
SEAL_END: Final = date(2024, 12, 31)
SEAL_ISO: Final = SEAL.isoformat()
NS: Final = 1_000_000_000

FROZEN_PATH: Final = OUT.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
CW1_YEARS: Final = tuple(range(2019, 2025))

FUT_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
RES_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2014, 1, 1), date(2020, 12, 31)),
    "validation": (date(2021, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SAMPLES: Final = ("development", "validation", "recent")

# gates (PROCESS section 1; batch 16; batch 31; batch 46)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.3
BEST_N: Final = 5
CORR_MIN_OBS: Final = 250

# futures
ROOTS: Final = ("ZT", "ZF", "ZN", "TN", "ZB", "UB")
MIN_TERM_MONTHS: Final = {"ZT": 21, "ZF": 50, "ZN": 78, "TN": 113, "ZB": 180, "UB": 300}
BASKET_END_MONTHS: Final = {"ZT": 24, "ZF": 63, "ZN": 120, "TN": 120, "ZB": 300, "UB": 360}
POINT_USD: Final = {
    "ZT": 2000.0,
    "ZF": 1000.0,
    "ZN": 1000.0,
    "TN": 1000.0,
    "ZB": 1000.0,
    "UB": 1000.0,
}
FEE_USD_SIDE: Final = 1.25
MONTH_CODES: Final = "FGHJKMNQUVXZ"

# OPCOVER-1
OP_WAIT_MIN: Final = 60
OP_Z: Final = 0.67
OP_LOOKBACK: Final = 20
OP_MIN_HIST: Final = 10
OP_HOLD: Final = 2
OP_HOLD_S1: Final = 5

# RESDRAIN-1
RRP_REGULAR: Final = date(2013, 9, 23)
DTS_PUBLIC: Final = time(16, 0)
RES_CHANGE_WEEKS: Final = 4
RES_Z_WEEKS: Final = 104
RES_Z_MIN: Final = 52
RES_Z: Final = 1.0
RES_HOLD: Final = 10
RES_S2_BP: Final = 5.0
OFR_TRI_ON: Final = "REPO-TRI_AR_OO-P"

# DLEV-1
PD_GROWTH_WEEKS: Final = 13
PD_Z_WEEKS: Final = 104
PD_Z_MIN: Final = 52
PD_TRANCHES: Final = 4
PD_HOLD_DAYS: Final = 28
MAX_STALE_DAYS: Final = 7
PD_LENT_PRE: Final = ("PDFSOUSTOC", "PDFSOUSTT")
PD_BORROWED_PRE: Final = ("PDFSIUSTOC", "PDFSIUSTT")
PD_LENT_POST: Final = "PDSOOS-UTSETTOT"
PD_BORROWED_POST: Final = "PDSIOSB-UTSETTOT"
PD_REPO_POST: Final = "PDSORA-UTSETTOT"
PD_POST_START: Final = date(2013, 4, 1)

LOADED: dict[str, str] = {}

RULINGS: Final = (
    "R1 Seal. No input row dated 2025-01-01 or later is read. CSV files (ops, AMBS ops, DTS "
    "operating cash, RRP) are streamed and a row is dropped before parsing when its date field is "
    "2025 or later; partitioned parquet (OFR repo, NY Fed reference rates) is read with a "
    "year <= 2024 partition filter and then cut at 2024-12-31; the primary dealer parquet with a "
    "pyarrow filter asof_date < 2025-01-01; STIR strips with end 2025-01-01 (exclusive); Treasury "
    "15:00 marks through the screen reader with sample 'recent' (end 2024-12-31). seal() records "
    "each input's latest date and raises on a later one; results.json lists them and a test "
    "asserts all are before 2025-01-01. CLOCKWF-1's book is the frozen script's own sealed read.",
    "R2 Windows (batch 46 table). OPCOVER-1 and DLEV-1: development 2010-06-07..2018-12-31, "
    "validation 2019-2022, recent 2023-2024. RESDRAIN-1: development 2014-01-01..2020-12-31 (the "
    "batch table says 2014..2020 and the batch file wins over the card's 2014-09; a 2014-09 start "
    "is reported beside as a sensitivity), validation 2021-2022, recent 2023-2024. All three "
    "windows are read in one run and reported apart. A trade belongs to the window of its entry "
    "session; its daily P&L is booked on its own sessions (so a trade entered on a window's last "
    "days books past the window end; the window's daily series runs to its last exit).",
    "R3 Futures marks and P&L. Sessions = ZN 15:00 marks (close of the last 14:00-14:59 New York "
    "bar of the rates_1m panel's front) 2010-06-08..2024-12-31; every root's mark from the same "
    "screen reader (screen.marks.treasury_marks): long P&L of +1 unit (USD 3k DV01) into a session "
    "= long_ret_bp (yield bp, RISK-1 GSW CTD DV01 at the start of the interval), always inside one "
    "contract; rolls at the reader's roll_out mark (old contract's 15:00 mark, new contract's own "
    "bar). A position held across a roll_out mark strictly inside the hold pays one exit and one "
    "entry order on each rolled leg; a NaN return (roll gap) counts 0 (counted). TN exists from "
    "2016-01-11 only. A trade needs a mark on both legs at entry and exit, else it is dropped "
    "(counted).",
    "R4 Costs. Futures: desk-v1 per order at USD 3k DV01 per leg (ustalpha.eval.desk_cost "
    "DECISION_K; never written). ZQ and SR3: tick-v1, half of (one tick + USD 2.50 per contract) "
    "per order side, tick = the dated contract's tick_px on the order date "
    "(screen.marks.stir_outright_order_cost_bp; never written). One-tick stress: futures = one "
    "tick of the held contract (instrument min_price_increment) per side plus USD 1.25 per "
    "contract per side, converted to yield bp per USD 3k DV01 with the mark's bp_per_point; "
    "ZQ/SR3 = one full tick per side plus USD 1.25 per contract per side. gross/round trip = mean "
    "gross per trade / mean round trip of the entry position (two orders on every leg, no rolls).",
    "R5 Statistics. Daily series = per-session sum of every in-window trade's mark-to-market "
    "gross minus its costs on the sessions of the card's lane calendar (ZN sessions for futures, "
    "the strip's trade dates for ZQ / SR3), zero when flat. Floored daily t = mean / max(iid SE, "
    "NW lag 10 SE, NW lag 21 SE) of that daily net (batch 31 ruling 20). Sub-period signs = the "
    "development trades split into three consecutive blocks of equal count by entry date (all "
    "three cards; OPCOVER-1's operations sit only in 2010-2014, so calendar thirds of the window "
    "would leave a block empty); also by calendar year. Validation MDE = 2 x sd(development net "
    "per trade) / sqrt(N_eff), N_eff = the validation trade count (operation and signal counts, "
    "no returns), divided by 4 for DLEV-1's overlapping four-week tranches. Under 100 development "
    "trades: underpowered, cannot pass L0 on t alone.",
    "R6 Gates. L0 (development): floored t >= 2, 2 of 3 sub-period blocks with net > 0, gross >= "
    "3x round trip, validation MDE <= development net per trade, >= 100 trades. Batch 16 "
    "admission: net > 0 in development and validation (mean daily net), development floored t "
    ">= 1, mean daily net without the five best days > 0 in each, no calendar year above 40% of "
    "development net or 60% of validation net, daily correlation with the EOM-1 H1 proxy "
    "(screen.reference.eom1_mtm, pooled development+validation sessions of the arm) < 0.3, plus "
    "batch 31's recent net > 0 where recent has power (RESDRAIN-1, DLEV-1; OPCOVER-1's 15 recent "
    "operations were declared without power: reported, not a gate) and batch 46's daily "
    "correlation with CLOCKWF-1's 2019-2024 book < 0.3. Holm within each card: all arms run for "
    "the card (H1 and secondaries, information arms included), per window, two-sided normal p "
    "of the floored t.",
    "R7 CLOCKWF-1 book. Recomputed by the frozen script's own functions (make_config, "
    "load_inputs, run_machine with test years 2019-2024, primary lag, OPS-1 footprint; sha256 "
    "asserted). Correlation = Pearson of the arm's daily net (all its trades, every window, "
    "restricted to 2019-2024) and CLOCKWF-1's daily net on the sessions both calendars hold; "
    "fewer than 250 shared sessions or a constant series gives n/a.",
    "O1 OPCOVER-1 universe and public time. data/ops/fed_tsy_ops.csv rows with operationType "
    "'Outright Coupon Purchase' (H1, S1, S2), 'Outright Coupon Sale' (S3) or 'Outright TIPS "
    "Purchase' (S4), status Results, accepted > 0. Small-value test operations are kept (the "
    "card does not exclude them; counted). closeTime is New York; results are assumed public by "
    "closeTime + 60 minutes (the card's wait); entry = the first ZN 15:00 mark at or after "
    "closeTime + 60 minutes (a 14:00 close enters the same day; 14:15 and later enter the next "
    "session). D = the operation date's session; exit = the 15:00 mark of D+2 (S1: D+5) on the "
    "ZN calendar, so a next-day entry holds one session.",
    "O2 OPCOVER-1 target and pair. Deliverable window of a root on day D = [first day of its "
    "front contract's delivery month + minimum remaining term, + maximum] with the OPS-1 terms "
    "(months: ZT 21-24, ZF 50-63, ZN 78-120, TN 113-120, ZB 180-300, UB 300-360); the front is "
    "the marks reader's held contract on D (delivery month from its symbol). Target = the root "
    "(among those with a mark on D; TN from 2016-01-11) with the largest overlap in days between "
    "its window and [maturityRangeStart, maturityRangeEnd]; zero overlap everywhere -> the "
    "nearest window; ties -> the larger share of the root's window covered, then the shorter "
    "root. Pair = the adjacent root (in ZT, ZF, ZN, TN, ZB, UB order among available roots) with "
    "the smaller overlap; a tie -> the neighbour on the side away from the range (range midpoint "
    "above the target window's midpoint -> the shorter neighbour). Several operations on one day "
    "with the same target are summed (submitted, accepted); their pair is recomputed from the "
    "union range; their public time is the latest close.",
    "O3 OPCOVER-1 signal. c = log(submitted / accepted) per (day, target) event; z = (c - mean "
    "of the previous 20 events with the same target) / their sd (ddof 1); expanding below 20, "
    "at least 10 required. History runs across windows and gaps (a 2019 event's history may be "
    "2014 events). H1: z >= +0.67 short target / long pair, z <= -0.67 the reverse, one unit "
    "(USD 3k DV01) per leg. No stacking per unordered root pair: an event whose entry mark is "
    "before the open trade's exit mark on the same pair is skipped (counted); entry on the exit "
    "mark is allowed and both orders are charged. S2: target units -clip(z/2, -1, 1), pair the "
    "opposite. S3: sale operations, own history, sign reversed (z >= 0.67 long target). S4: TIPS "
    "purchases, all ranges pooled in one history, z >= 0.67 short ZB / long ZF (information "
    "only). S5: data/ops/fed_ambs_ops.csv 'Outright TBA Purchase' operations summed per day "
    "(all classes), one history, latest close + 60 minutes, z >= 0.67 short UB / long ZF "
    "(information only; the AMBS file starts 2013-11). S6 (buybacks) excluded by the card.",
    "Q1 RESDRAIN-1 inputs and public time. TGA = DTS Table I closing balance (USD mn / 1000 = "
    "bn): 'Federal Reserve Account' close_today_bal through 2021-09-30, 'Treasury General "
    "Account (TGA)' close_today_bal 2021-10-01..2022-04-15, then the 'Treasury General Account "
    "(TGA) Closing Balance' row, whose value sits in open_today_bal. ON RRP = FRED RRPONTSYD "
    "(USD bn). The Wednesday value is the DTS record date on or before Wednesday (within 7 days) "
    "and RRP on that record date (a missing RRP row is 0 before 2013-09-23, when ON RRP was not "
    "regular, and the last earlier value after). Public time = 16:00 New York of the next DTS "
    "record date after it (DTS posts the next business day at 16:00; the RRP result is public by "
    "13:15 the same day). D = X(W) - X(W-4 weeks) in USD bn; z = (D - mean of the previous 104 "
    "weekly D) / their sd, at least 52.",
    "Q2 RESDRAIN-1 trades. z >= +1: short ZQ m+1 (-1 unit = USD 3k DV01 at entry); z <= -1: "
    "long. Entry = the first ZQ settlement (15:00 New York of a strip trade date) after the "
    "public time (Thursday 16:00 -> Friday's settlement). m+1 = the contract whose month follows "
    "the entry date's month, fixed for the trade; exit = its settlement 10 ZQ trade dates later. "
    "P&L = -(change of 100 - settle in bp) per unit long, so the decaying DV01 of a contract "
    "entering its own month is in the price. No stacking (signals during an open trade are "
    "skipped). S1: SR3 forward_position 1 on the entry date (the first quarterly not yet "
    "accruing), fixed, from the first SR3 strip date (2018-05). S2: trade only when the latest "
    "OFR tri-party overnight average rate (REPO-TRI_AR_OO-P, preliminary vintage, available_at <= "
    "decision time) is at least 5 bp above the latest published target-range bottom (NY Fed "
    "EFFR rows' target_from_pct, available_at <= decision time). S3: drop signal weeks whose "
    "seven days ending on the observation Wednesday contain the 15th or the last calendar day of "
    "March, June, September or December.",
    "P1 DLEV-1 inputs and public time. FR 2004 from data/funding/nyfed_primary_dealer.parquet "
    "(USD mn). H1 'securities lent': PDFSOUSTOC + PDFSOUSTT before 2013-04 (series break "
    "SBP2013), PDSOOS-UTSETTOT after (breaks SBN2013, SBN2015, SBN2022, SBN2024), exactly as "
    "the card writes. Definitions do NOT match: the pre-2013 pair is all Treasury securities "
    "out (repo plus securities lent, of order USD 3 tn), PDSOOS is securities lent only (of "
    "order USD 0.1 tn) and is withheld ('*') in 333 of its 613 sealed weeks; growth is taken "
    "inside each break only, so levels never mix, but the economic series changes at 2013-04. "
    "Information arm I1 (not in the card) keeps the pre-2013 pair and uses PDSORA-UTSETTOT "
    "(repo, Treasury ex TIPS) after, the series that matches the mechanism ('repo "
    "financing'). Public time = the library's available_at: 16:15 New York on the first Thursday "
    "at least 8 days after the as-of Wednesday, moved to the next business day on a holiday.",
    "P2 DLEV-1 signal and trades. g = log(V_w / V_{w-13}) when both weeks are published, are 91 "
    "days apart and share a series break (growth across a break is dropped); z = (g - mean of the "
    "previous 104 weekly g) / sd, at least 52 published g in that span (the span may cross a "
    "break). Each week with a z opens a tranche of -clip(z, -1, 1) / 4 units of ZN (S3: ZB) at "
    "the first 15:00 mark after the public time (Friday), closed at the first mark on or after "
    "entry + 28 days; the four live tranches sum to the card's -clip(z) x USD 3k DV01. A trade "
    "is one tranche; tranche orders are charged unnetted (conservative; netting only lowers "
    "cost). S1: securities borrowed (PDFSIUSTOC + PDFSIUSTT before 2013-04, PDSIOSB-UTSETTOT "
    "after). S2: net = g(lent) - g(borrowed), the growth of the lent/borrowed ratio (a level "
    "difference can change sign, so its log growth is undefined), same z and sign.",
    "R8 (added after the first run as a bug fix, not a result-driven change) Stale signals. The "
    "signal series start before the marks (DLEV-1 in 2001, RESDRAIN-1 in 2006, marks in 2010), "
    "and the first run executed every earlier signal at the first mark. A signal whose first "
    "executable mark or settlement is more than 7 calendar days after its public time is now "
    "dropped (counted). OPCOVER-1 was not affected (an operation day must be a session).",
)


# ------------------------------------------------------------------ seal


def seal(name: str, days: Iterable[date]) -> None:
    """Record the latest date of an input; raise if any is on or after 2025-01-01."""
    ds = [d for d in days if d is not None]
    if not ds:
        return
    last = max(ds)
    if last >= SEAL:
        msg = f"{name}: a row dated {last} is in the sealed holdout"
        raise RuntimeError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, last.isoformat()) if prev else last.isoformat()


def read_csv_sealed(path: Path, date_col: str, name: str) -> pd.DataFrame:
    """Stream a CSV (``#`` comment lines skipped) and keep rows dated before 2025-01-01."""
    with path.open(newline="") as fh:
        reader = csv.DictReader(line for line in fh if not line.startswith("#"))
        rows = [r for r in reader if r[date_col] and r[date_col][:10] < SEAL_ISO]
    frame = pd.DataFrame(rows)
    frame[date_col] = pd.to_datetime(frame[date_col]).dt.date
    seal(name, frame[date_col])
    return frame


def to_ns(day: date, clock: time) -> int:
    """New York wall time on ``day`` as UTC nanoseconds."""
    ts = pd.Timestamp(year=day.year, month=day.month, day=day.day, hour=clock.hour)
    ts = (ts + pd.Timedelta(minutes=clock.minute)).tz_localize(NY)
    return int(ts.tz_convert("UTC").value)


def hhmm(text: str) -> time:
    """``HH:MM`` as a time."""
    h, m = text.strip().split(":")[:2]
    return time(int(h), int(m))


def add_months(first: date, months: int) -> date:
    """First of the month ``months`` after ``first`` (``first`` is a month start)."""
    y, m = divmod(first.month - 1 + months, 12)
    return date(first.year + y, m + 1, 1)


# ------------------------------------------------------------------ trades and statistics


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One trade with its daily rows (gross, cost, stress cost) on its own sessions."""

    entry: date
    exit: date
    side: int  # +1 long the first leg (OPCOVER: the target; STIR/DLEV: the future)
    gross: float
    cost: float
    stress: float
    rt: float
    days: tuple[date, ...]
    d_gross: FloatArray
    d_cost: FloatArray
    d_stress: FloatArray
    gaps: int = 0  # held sessions with a NaN return on a traded leg (roll gaps)

    @property
    def net(self) -> float:
        """Gross minus decision cost."""
        return self.gross - self.cost


def make_trade(
    days: Sequence[date],
    gross: FloatArray,
    cost: FloatArray,
    stress: FloatArray,
    *,
    side: int,
    rt: float,
    gaps: int = 0,
) -> Trade:
    """A ``Trade`` from aligned daily rows (first = entry session, last = exit session)."""
    return Trade(
        entry=days[0],
        exit=days[-1],
        side=side,
        gross=float(gross.sum()),
        cost=float(cost.sum()),
        stress=float(stress.sum()),
        rt=rt,
        days=tuple(days),
        d_gross=gross,
        d_cost=cost,
        d_stress=stress,
        gaps=gaps,
    )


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
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE)."""
    v = np.asarray(x, dtype=float)
    if len(v) < 3:
        return math.nan
    se = max(float(v.std(ddof=1)) / math.sqrt(len(v)), nw_se(v, 10), nw_se(v, 21))
    return float(v.mean() / se) if se > 0 else math.nan


def p_two(t: float) -> float:
    """Two-sided normal p of a t."""
    return 2.0 * (1.0 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values (NaN entries left out)."""
    items = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def r4(x: float) -> float:
    """Round for JSON (NaN kept)."""
    return round(float(x), 4) if math.isfinite(float(x)) else math.nan


def daily_frame(trades: Sequence[Trade], calendar: Sequence[date]) -> pd.DataFrame:
    """Per-session sums of gross, cost and stress cost over ``trades`` on ``calendar``."""
    idx = pd.Index(calendar)
    if not trades:
        z = np.zeros(len(idx))
        return pd.DataFrame({"gross": z, "cost": z, "stress": z}, index=idx)
    rows = pd.DataFrame(
        {
            "day": [d for t in trades for d in t.days],
            "gross": np.concatenate([t.d_gross for t in trades]),
            "cost": np.concatenate([t.d_cost for t in trades]),
            "stress": np.concatenate([t.d_stress for t in trades]),
        }
    )
    agg = rows.groupby("day")[["gross", "cost", "stress"]].sum()
    missing = set(agg.index) - set(idx)
    if missing:
        msg = f"trade rows off the calendar: {sorted(missing)[:3]}"
        raise ValueError(msg)
    return agg.reindex(idx, fill_value=0.0)


def year_share(net: pd.Series) -> float:
    """Largest calendar year's share of the total net (NaN when the total is not positive)."""
    if net.empty:
        return math.nan
    by_year = net.groupby([d.year for d in net.index]).sum()
    total = float(by_year.sum())
    return float(by_year.max() / total) if total > 0 else math.nan


def ex_best(net: FloatArray, n: int = BEST_N) -> float:
    """Mean daily net without the ``n`` best days."""
    v = np.sort(np.asarray(net, dtype=float))[: max(len(net) - n, 0)]
    return float(v.mean()) if len(v) else math.nan


def window_trades(trades: Sequence[Trade], lo: date, hi: date) -> list[Trade]:
    """Trades whose entry session lies in ``lo..hi``."""
    return [t for t in trades if lo <= t.entry <= hi]


def window_daily(
    trades: Sequence[Trade], lo: date, hi: date, calendar: Sequence[date]
) -> pd.DataFrame:
    """Daily rows of the window's trades on the calendar from ``lo`` to the window's last exit."""
    sel = window_trades(trades, lo, hi)
    end = max([hi, *(t.exit for t in sel)])
    days = [d for d in calendar if lo <= d <= end]
    return daily_frame(sel, days)


def window_stats(
    trades: Sequence[Trade], lo: date, hi: date, calendar: Sequence[date]
) -> dict[str, Any]:
    """Every per-window statistic of one arm (aggregates only)."""
    sel = window_trades(trades, lo, hi)
    daily = window_daily(trades, lo, hi, calendar)
    dnet = (daily["gross"] - daily["cost"]).to_numpy(dtype=float)
    dstress = (daily["gross"] - daily["stress"]).to_numpy(dtype=float)
    out: dict[str, Any] = {"trades": len(sel), "sessions": len(daily)}
    if not sel:
        return out | {
            "gross": math.nan,
            "net": math.nan,
            "net_stress": math.nan,
            "t_floored": math.nan,
            "t_floored_stress": math.nan,
            "gross_over_rt": math.nan,
            "daily_mean_net": r4(float(dnet.mean())) if len(dnet) else math.nan,
            "daily_mean_ex_best5": math.nan,
            "max_year_share": math.nan,
        }
    g = np.array([t.gross for t in sel])
    n = np.array([t.net for t in sel])
    st = np.array([t.gross - t.stress for t in sel])
    rt = np.array([t.rt for t in sel])
    side = np.array([t.side for t in sel])
    yrs = np.array([t.entry.year for t in sel])
    net_series = pd.Series(dnet, index=daily.index)
    by_year = {
        str(y): {"n": int((yrs == y).sum()), "net": r4(float(n[yrs == y].mean()))}
        for y in sorted(set(yrs.tolist()))
    }
    return out | {
        "gross": r4(float(g.mean())),
        "net": r4(float(n.mean())),
        "net_stress": r4(float(st.mean())),
        "t_floored": r4(floored_t(dnet)),
        "t_floored_stress": r4(floored_t(dstress)),
        "t_gross_floored": r4(floored_t(daily["gross"].to_numpy(dtype=float))),
        "gross_over_rt": r4(float(g.mean() / rt.mean())) if rt.mean() > 0 else math.nan,
        "sd_net_trade": r4(float(n.std(ddof=1))) if len(n) > 1 else math.nan,
        "hit_rate": r4(float((n > 0).mean())),
        "long": {
            "n": int((side > 0).sum()),
            "net": r4(float(n[side > 0].mean())) if (side > 0).any() else math.nan,
        },
        "short": {
            "n": int((side < 0).sum()),
            "net": r4(float(n[side < 0].mean())) if (side < 0).any() else math.nan,
        },
        "by_year": by_year,
        "daily_mean_net": r4(float(dnet.mean())),
        "daily_mean_ex_best5": r4(ex_best(dnet)),
        "max_year_share": r4(year_share(net_series)),
        "active_sessions": int((daily[["gross", "cost"]].abs().sum(axis=1) > 0).sum()),
    }


def thirds(trades: Sequence[Trade]) -> list[float]:
    """Mean net per trade of three consecutive equal-count blocks by entry date."""
    ordered = sorted(trades, key=lambda t: t.entry)
    blocks = np.array_split(np.array([t.net for t in ordered], dtype=float), 3)
    return [r4(float(b.mean())) if len(b) else math.nan for b in blocks]


def l0_gates(
    dev: Mapping[str, Any], dev_trades: Sequence[Trade], n_val: int, overlap: float
) -> dict[str, Any]:
    """PROCESS section 1 gates on development (R5, R6)."""
    if not dev_trades:
        return {"pass": False, "underpowered": True, "verdict": "no trades"}
    net = np.array([t.net for t in dev_trades])
    sub = thirds(dev_trades)
    pos = sum(1 for v in sub if math.isfinite(v) and v > 0)
    sd = float(net.std(ddof=1)) if len(net) > 1 else math.nan
    n_eff = n_val / overlap
    mde = 2.0 * sd / math.sqrt(n_eff) if n_eff > 0 else math.nan
    gates = {
        "t_ge_2": bool(dev["t_floored"] >= T_GATE),
        "subperiods_2_of_3": pos >= 2,
        "gross_ge_3x_rt": bool(dev["gross_over_rt"] >= GROSS_MULTIPLE),
        "val_mde_le_dev_net": bool(math.isfinite(mde) and mde <= dev["net"]),
    }
    under = len(dev_trades) < UNDERPOWERED_N
    ok = all(gates.values())
    return {
        "gates": gates,
        "subperiod_net_thirds": sub,
        "val_mde": r4(mde),
        "val_n_eff": r4(n_eff),
        "underpowered": under,
        "pass": bool(ok and not under),
        "verdict": ("pass, underpowered" if under else "pass") if ok else "fail",
    }


def corr(a: pd.Series, b: pd.Series, min_obs: int = CORR_MIN_OBS) -> tuple[float, int]:
    """Pearson correlation on shared dates (NaN when too few or constant)."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < min_obs or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan, len(j)
    return float(j["a"].corr(j["b"])), len(j)


def admission(
    st: Mapping[str, Mapping[str, Any]],
    *,
    eom_corr: float,
    cw1_corr: float,
    recent_gate: bool,
) -> dict[str, Any]:
    """Batch 16 admission + batch 31 recent + batch 46 CLOCKWF-1 correlation (R6)."""
    dev, val, rec = st["development"], st["validation"], st["recent"]

    def pos(x: Any) -> bool:
        return bool(math.isfinite(x) and x > 0)

    c: dict[str, bool | None] = {
        "dev_net_gt_0": pos(dev.get("daily_mean_net", math.nan)),
        "val_net_gt_0": pos(val.get("daily_mean_net", math.nan)),
        "dev_t_ge_1": bool(dev.get("t_floored", math.nan) >= ADMIT_T),
        "dev_ex_best5_gt_0": pos(dev.get("daily_mean_ex_best5", math.nan)),
        "val_ex_best5_gt_0": pos(val.get("daily_mean_ex_best5", math.nan)),
        "dev_year_share_le_40": bool(dev.get("max_year_share", math.nan) <= ADMIT_DEV_SHARE),
        "val_year_share_le_60": bool(val.get("max_year_share", math.nan) <= ADMIT_VAL_SHARE),
        "eom1_corr_lt_0p3": bool(math.isfinite(eom_corr) and eom_corr < ADMIT_CORR),
        "clockwf1_corr_lt_0p3": bool(math.isfinite(cw1_corr) and cw1_corr < ADMIT_CORR),
        "recent_net_gt_0": pos(rec.get("net", math.nan)) if recent_gate else None,
    }
    deciding = [v for v in c.values() if v is not None]
    return {
        "checks": c,
        "recent_is_gate": recent_gate,
        "recent_net_gt_0_reported": pos(rec.get("net", math.nan)),
        "batch16_admission": all(
            v
            for k, v in c.items()
            if k not in {"recent_net_gt_0", "clockwf1_corr_lt_0p3"} and v is not None
        ),
        "book_candidate": all(deciding),
        "eom1_corr_devval": r4(eom_corr),
    }


# ------------------------------------------------------------------ futures market


@dataclass(frozen=True, slots=True, kw_only=True)
class Futures:
    """15:00 marks of every root on the ZN session calendar."""

    days: tuple[date, ...]
    mark_ns: IntArray
    has_mark: dict[str, BoolArray]
    ret: dict[str, FloatArray]
    roll_out: dict[str, BoolArray]
    stress: dict[str, FloatArray]
    symbol: dict[str, list[str | None]]
    cost: dict[str, float]

    def index_on_or_after(self, day: date) -> int:
        """First session index on or after ``day`` (``len`` if none)."""
        return int(np.searchsorted(np.array(self.days, dtype="datetime64[D]"), np.datetime64(day)))

    def index_mark_at_or_after(self, t_ns: int) -> int:
        """First session whose 15:00 mark is at or after ``t_ns``."""
        return int(np.searchsorted(self.mark_ns, t_ns, side="left"))

    def index_mark_after(self, t_ns: int) -> int:
        """First session whose 15:00 mark is strictly after ``t_ns``."""
        return int(np.searchsorted(self.mark_ns, t_ns, side="right"))


def tick_map() -> dict[int, float]:
    """Instrument id -> minimum price increment (reference definitions, not market data)."""
    d = pd.read_parquet(
        DATA_DIR / "ref" / "v1" / "instruments.parquet",
        columns=["instrument_id", "root", "instrument_class", "leg_count", "min_price_increment"],
    )
    d = d[d["root"].isin(list(ROOTS)) & (d["leg_count"] == 0) & (d["instrument_class"] == "F")]
    return dict(
        zip(d["instrument_id"].astype(int), d["min_price_increment"].astype(float), strict=True)
    )


def desk_order_costs() -> dict[str, float]:
    """desk-v1 cost of one order of one USD 3k DV01 unit per root (never written)."""
    table = desk_cost.load()
    return {r: float(table[r].order_cost_bp(desk_cost.DECISION_K)) for r in ROOTS}


def load_futures() -> Futures:
    """Marks of ZT, ZF, ZN, TN, ZB, UB, 2010-01-01..2024-12-31 (R3)."""
    m = mk.treasury_marks(list(ROOTS), date(2010, 1, 1), SEAL_END, sample="recent")
    seal("treasury_marks", m["session_date"])
    ticks = tick_map()
    zn = m[m["root"] == "ZN"].sort_values("session_date")
    days = tuple(zn["session_date"])
    mark_ns = np.asarray(pd.DatetimeIndex(zn["available_at"]).as_unit("ns").asi8, dtype=np.int64)
    idx = pd.Index(days)
    has, ret, roll, stress, sym = {}, {}, {}, {}, {}
    for r in ROOTS:
        g = m[m["root"] == r].set_index("session_date").reindex(idx)
        has[r] = g["bp_per_point"].notna().to_numpy(dtype=bool)
        ret[r] = g["long_ret_bp"].to_numpy(dtype=float)
        roll[r] = g["roll_out"].fillna(value=False).to_numpy(dtype=bool)
        tick = g["instrument_id"].map(
            lambda i: ticks.get(int(i), math.nan) if pd.notna(i) else math.nan
        )
        stress[r] = (
            g["bp_per_point"] * (tick.astype(float) + FEE_USD_SIDE / POINT_USD[r])
        ).to_numpy(dtype=float)
        sym[r] = [s if isinstance(s, str) else None for s in g["symbol"]]
    return Futures(
        days=days,
        mark_ns=mark_ns,
        has_mark=has,
        ret=ret,
        roll_out=roll,
        stress=stress,
        symbol=sym,
        cost=desk_order_costs(),
    )


def fut_trade(
    fx: Futures, entry: int, exit_: int, units: Mapping[str, float], side: int
) -> Trade | None:
    """Mark-to-market trade of ``units`` per root from mark ``entry`` to mark ``exit_`` (R3, R4)."""
    if not 0 <= entry < exit_ < len(fx.days):
        return None
    if not all(fx.has_mark[r][entry] and fx.has_mark[r][exit_] for r in units):
        return None
    n = exit_ - entry + 1
    g, c, s = np.zeros(n), np.zeros(n), np.zeros(n)
    rt = 0.0
    gaps = 0
    for r, u in units.items():
        a = abs(u)
        if a == 0:
            continue
        cost, st = fx.cost[r], fx.stress[r]
        held = fx.ret[r][entry + 1 : exit_ + 1]
        gaps += int(np.isnan(held).sum())
        g[1:] += u * np.nan_to_num(held, nan=0.0)
        c[0] += a * cost
        c[-1] += a * cost
        s[0] += a * st[entry]
        s[-1] += a * st[exit_]
        rolls = fx.roll_out[r][entry + 1 : exit_].astype(float)
        c[1:-1] += 2.0 * a * cost * rolls
        s[1:-1] += 2.0 * a * np.nan_to_num(st[entry + 1 : exit_], nan=cost) * rolls
        rt += 2.0 * a * cost
    return make_trade(fx.days[entry : exit_ + 1], g, c, s, side=side, rt=rt, gaps=gaps)


def stale(entry_day: date, public_ns: int) -> bool:
    """True when the first executable mark is over 7 days after the public time (R8)."""
    public_day = pd.Timestamp(public_ns, tz="UTC").tz_convert(NY).date()
    return (entry_day - public_day).days > MAX_STALE_DAYS


# ------------------------------------------------------------------ OPCOVER-1


@dataclass(frozen=True, slots=True, kw_only=True)
class Op:
    """One Fed operation: day, close (New York), maturity range, par submitted / accepted."""

    day: date
    close: time
    start: date
    end: date
    sub: float
    acc: float


@dataclass(frozen=True, slots=True, kw_only=True)
class OpEvent:
    """Operations of one day with one target root, aggregated (O2)."""

    day: date
    close: time
    target: str
    pair: str
    c: float
    n_ops: int


def load_ops(kind: str) -> list[Op]:
    """Treasury operations of one ``operationType`` with status Results and accepted > 0 (O1)."""
    f = read_csv_sealed(DATA_DIR / "ops" / "fed_tsy_ops.csv", "operationDate", "fed_tsy_ops")
    f = f[(f["operationType"] == kind) & (f["auctionStatus"] == "Results")]
    out = [
        Op(
            day=r.operationDate,
            close=hhmm(r.closeTime),
            start=date.fromisoformat(r.maturityRangeStart[:10]),
            end=date.fromisoformat(r.maturityRangeEnd[:10]),
            sub=float(r.totalParAmtSubmitted),
            acc=float(r.totalParAmtAccepted),
        )
        for r in f.itertuples(index=False)
    ]
    return [o for o in out if o.acc > 0 and o.sub > 0]


def load_ambs_days() -> list[tuple[date, time, float, float]]:
    """AMBS 'Outright TBA Purchase' operations summed per day: (day, latest close, sub, acc)."""
    f = read_csv_sealed(DATA_DIR / "ops" / "fed_ambs_ops.csv", "operationDate", "fed_ambs_ops")
    f = f[(f["operationType"] == "Outright TBA Purchase") & (f["auctionStatus"] == "Results")]
    f = f.assign(
        sub=pd.to_numeric(f["totalAmtSubmittedPar"], errors="coerce"),
        acc=pd.to_numeric(f["totalAmtAcceptedPar"], errors="coerce"),
        close=f["closeTime"].map(hhmm),
    )
    g = f.groupby("operationDate").agg(
        sub=("sub", "sum"), acc=("acc", "sum"), close=("close", "max")
    )
    return [
        (d, r["close"], float(r["sub"]), float(r["acc"]))
        for d, r in g.iterrows()
        if r["acc"] > 0 and r["sub"] > 0
    ]


def delivery_first_day(symbol: str, day: date) -> date:
    """First day of the delivery month of a contract symbol like ``ZNU0`` traded on ``day``."""
    month = MONTH_CODES.index(symbol[-2]) + 1
    digit = int(symbol[-1])
    years = [y for y in range(day.year - 1, day.year + 3) if y % 10 == digit]
    return min((date(y, month, 1) for y in years), key=lambda d: abs((d - day).days))


def overlap_days(a0: date, a1: date, b0: date, b1: date) -> int:
    """Days of overlap of two closed date ranges."""
    return max(0, (min(a1, b1) - max(a0, b0)).days)


def baskets(fx: Futures, i: int) -> dict[str, tuple[date, date]]:
    """Deliverable window of each root with a mark on session ``i`` (O2)."""
    out = {}
    for r in ROOTS:
        s = fx.symbol[r][i]
        if not fx.has_mark[r][i] or s is None:
            continue
        first = delivery_first_day(s, fx.days[i])
        out[r] = (add_months(first, MIN_TERM_MONTHS[r]), add_months(first, BASKET_END_MONTHS[r]))
    return out


def choose_target(bk: Mapping[str, tuple[date, date]], start: date, end: date) -> str:
    """Root whose window overlaps the range most (ties and zero overlap: O2)."""

    def key(r: str) -> tuple[int, int, float, int]:
        lo, hi = bk[r]
        ov = overlap_days(start, end, lo, hi)
        gap = 0 if ov > 0 else min(abs((lo - end).days), abs((start - hi).days))
        share = ov / max((hi - lo).days, 1)
        return (-ov, gap, -share, ROOTS.index(r))

    return min(bk, key=key)


def choose_pair(
    bk: Mapping[str, tuple[date, date]], target: str, start: date, end: date
) -> str | None:
    """Adjacent root with the smaller overlap; a tie goes to the side away from the range (O2)."""
    avail = [r for r in ROOTS if r in bk]
    k = avail.index(target)
    nbrs = [avail[j] for j in (k - 1, k + 1) if 0 <= j < len(avail)]
    if not nbrs:
        return None
    if len(nbrs) == 1:
        return nbrs[0]
    ov = {r: overlap_days(start, end, *bk[r]) for r in nbrs}
    if ov[nbrs[0]] != ov[nbrs[1]]:
        return min(nbrs, key=lambda r: ov[r])
    lo, hi = bk[target]
    range_mid = start + (end - start) / 2
    target_mid = lo + (hi - lo) / 2
    return nbrs[0] if range_mid >= target_mid else nbrs[1]


def op_events(ops: Sequence[Op], fx: Futures) -> tuple[list[OpEvent], Counter[str]]:
    """Aggregate operations into (day, target) events with their pair (O2)."""
    notes: Counter[str] = Counter()
    by_key: dict[tuple[date, str], list[Op]] = {}
    for o in sorted(ops, key=lambda o: (o.day, o.close)):
        i = fx.index_on_or_after(o.day)
        if i >= len(fx.days) or fx.days[i] != o.day:
            notes["op_day_not_a_session"] += 1
            continue
        bk = baskets(fx, i)
        by_key.setdefault((o.day, choose_target(bk, o.start, o.end)), []).append(o)
    events = []
    for (day, target), group in sorted(by_key.items()):
        i = fx.index_on_or_after(day)
        start, end = min(o.start for o in group), max(o.end for o in group)
        pair = choose_pair(baskets(fx, i), target, start, end)
        if pair is None:
            notes["no_pair"] += 1
            continue
        events.append(
            OpEvent(
                day=day,
                close=max(o.close for o in group),
                target=target,
                pair=pair,
                c=math.log(sum(o.sub for o in group) / sum(o.acc for o in group)),
                n_ops=len(group),
            )
        )
        notes[f"target_{target}"] += 1
        notes["multi_op_events"] += int(len(group) > 1)
    return events, notes


def history_z(values: Sequence[float], lookback: int, min_hist: int) -> list[float]:
    """Z-score each value against the previous ``lookback`` values (expanding, >= ``min_hist``)."""
    out = []
    for i, v in enumerate(values):
        h = np.asarray(values[max(0, i - lookback) : i], dtype=float)
        if len(h) < min_hist:
            out.append(math.nan)
            continue
        sd = float(h.std(ddof=1))
        out.append((v - float(h.mean())) / sd if sd > 0 else math.nan)
    return out


def event_z(events: Sequence[OpEvent], *, pooled: bool = False) -> list[float]:
    """Z-score each event against earlier events with the same target (pooled: all)."""
    z = [math.nan] * len(events)
    groups: dict[str, list[int]] = {}
    for k, e in enumerate(events):
        groups.setdefault("all" if pooled else e.target, []).append(k)
    for idx in groups.values():
        for k, v in zip(
            idx, history_z([events[k].c for k in idx], OP_LOOKBACK, OP_MIN_HIST), strict=True
        ):
            z[k] = v
    return z


def threshold_pos(z: float, sign: float) -> float:
    """H1 target units: -sign at z >= 0.67, +sign at z <= -0.67, else 0."""
    if not math.isfinite(z):
        return 0.0
    if z >= OP_Z:
        return -sign
    if z <= -OP_Z:
        return sign
    return 0.0


def continuous_pos(z: float) -> float:
    """S2 target units -clip(z / 2, -1, 1)."""
    return 0.0 if not math.isfinite(z) else -float(np.clip(z / 2.0, -1.0, 1.0))


def opcover_trades(
    events: Sequence[OpEvent],
    z: Sequence[float],
    fx: Futures,
    *,
    pos_fn: Callable[[float], float],
    hold: int,
) -> tuple[list[Trade], Counter[str]]:
    """Trades of one OPCOVER-1 arm (O1, O3); no stacking per unordered root pair."""
    notes: Counter[str] = Counter()
    open_until: dict[frozenset[str], int] = {}
    trades = []
    for e, zz in sorted(zip(events, z, strict=True), key=lambda p: (p[0].day, p[0].close)):
        if not math.isfinite(zz):
            notes["z_undefined"] += 1
            continue
        notes["z_defined"] += 1
        pos = pos_fn(zz)
        if pos == 0:
            continue
        notes["signals"] += 1
        public = to_ns(e.day, e.close) + OP_WAIT_MIN * 60 * NS
        entry = fx.index_mark_at_or_after(public)
        exit_ = fx.index_on_or_after(e.day) + hold
        key = frozenset((e.target, e.pair))
        if entry >= exit_ or exit_ >= len(fx.days):
            notes["no_room_to_hold"] += 1
            continue
        if entry < open_until.get(key, -1):
            notes["skipped_stacking"] += 1
            continue
        t = fut_trade(fx, entry, exit_, {e.target: pos, e.pair: -pos}, side=1 if pos > 0 else -1)
        if t is None:
            notes["no_mark"] += 1
            continue
        notes["next_session_entry"] += int(fx.days[entry] != e.day)
        open_until[key] = exit_
        trades.append(t)
    return trades, notes


def fixed_pair_events(
    days: Sequence[tuple[date, time, float, float]], target: str, pair: str
) -> list[OpEvent]:
    """Events with a fixed (target, pair) from daily (day, close, sub, acc) rows."""
    return [
        OpEvent(day=d, close=c, target=target, pair=pair, c=math.log(s / a), n_ops=1)
        for d, c, s, a in sorted(days)
    ]


def ops_by_day(ops: Sequence[Op]) -> list[tuple[date, time, float, float]]:
    """Operations summed per day: (day, latest close, submitted, accepted)."""
    agg: dict[date, list[Op]] = {}
    for o in ops:
        agg.setdefault(o.day, []).append(o)
    return [
        (d, max(o.close for o in g), sum(o.sub for o in g), sum(o.acc for o in g))
        for d, g in sorted(agg.items())
    ]


# ------------------------------------------------------------------ STIR (ZQ, SR3)


@dataclass(frozen=True, slots=True, kw_only=True)
class Strip:
    """Settlements of one STIR root: rate (bp) and tick (bp) per contract and trade date."""

    root: str
    days: tuple[date, ...]
    rate_bp: pd.DataFrame  # trade_date x contract_key
    tick_bp: pd.DataFrame
    month: dict[str, date]  # contract_key -> contract month
    front_fwd: dict[date, str]  # SR3: forward_position 1 contract per trade date

    def index_settle_after(self, t_ns: int) -> int:
        """First trade date whose 15:00 New York settlement is strictly after ``t_ns``."""
        settle = np.array([to_ns(d, time(15, 0)) for d in self.days], dtype=np.int64)
        return int(np.searchsorted(settle, t_ns, side="right"))


def load_strip(root: str) -> Strip:
    """ZQ or SR3 outright settlements 2010-01-01..2024-12-31 (R1, Q2)."""
    s = read_stir_strip(root, date(2010, 1, 1), SEAL)
    seal(f"stir_strip_{root}", s["trade_date"])
    s = s[s["settle_px"].notna()]
    rate = s.pivot_table(
        index="trade_date", columns="contract_key", values="settle_px", aggfunc="last"
    )
    tick = s.pivot_table(
        index="trade_date", columns="contract_key", values="tick_px", aggfunc="last"
    )
    month = dict(zip(s["contract_key"], s["contract_month"], strict=False))
    fwd = s[s["forward_position"] == 1]
    front = dict(zip(fwd["trade_date"], fwd["contract_key"], strict=False))
    days = tuple(sorted(rate.index))
    return Strip(
        root=root,
        days=days,
        rate_bp=((100.0 - rate) * 100.0).reindex(list(days)),
        tick_bp=(tick * 100.0).reindex(list(days)),
        month=month,
        front_fwd=front,
    )


def stir_trade(strip: Strip, entry: int, exit_: int, key: str, units: float) -> Trade | None:
    """Mark-to-market STIR trade on one fixed contract (P&L of +1 unit long = -rate change)."""
    if not 0 <= entry < exit_ < len(strip.days) or key not in strip.rate_bp:
        return None
    days = strip.days[entry : exit_ + 1]
    r = strip.rate_bp[key].iloc[entry : exit_ + 1].to_numpy(dtype=float)
    tk = strip.tick_bp[key].iloc[entry : exit_ + 1].to_numpy(dtype=float)
    if not (
        np.isfinite(r[0]) and np.isfinite(r[-1]) and np.isfinite(tk[0]) and np.isfinite(tk[-1])
    ):
        return None
    r = pd.Series(r).ffill().to_numpy(dtype=float)
    n = len(days)
    g = np.zeros(n)
    g[1:] = -units * np.diff(r)
    a = abs(units)
    c, s = np.zeros(n), np.zeros(n)
    for j in (0, n - 1):
        c[j] += a * float(mk.stir_outright_order_cost_bp(strip.root, float(tk[j])))
        s[j] += a * float(
            mk.stir_outright_order_cost_bp(strip.root, float(tk[j]), tick_multiple=2.0)
        )
    rt = 2.0 * a * float(mk.stir_outright_order_cost_bp(strip.root, float(tk[0])))
    return make_trade(days, g, c, s, side=1 if units > 0 else -1, rt=rt)


def zq_m1_key(day: date) -> str:
    """ZQ contract key of the month after ``day``'s month."""
    nxt = add_months(day.replace(day=1), 1)
    return f"ZQ|{nxt.year}-{nxt.month:02d}"


# ------------------------------------------------------------------ RESDRAIN-1


def load_tga() -> pd.Series:
    """TGA closing balance per DTS record date, USD bn (Q1)."""
    f = read_csv_sealed(
        DATA_DIR / "macro" / "dts_operating_cash.csv", "record_date", "dts_operating_cash"
    )
    close = pd.to_numeric(f["close_today_bal"], errors="coerce")
    open_ = pd.to_numeric(f["open_today_bal"], errors="coerce")
    a = f["account_type"]
    old = (a == "Federal Reserve Account") & (f["record_date"] <= date(2021, 9, 30))
    mid = a == "Treasury General Account (TGA)"
    new = a == "Treasury General Account (TGA) Closing Balance"
    v = pd.concat([close[old | mid], open_[new]])
    days = pd.concat([f.loc[old | mid, "record_date"], f.loc[new, "record_date"]])
    out = pd.Series(v.to_numpy(dtype=float) / 1000.0, index=pd.Index(days.to_numpy())).sort_index()
    if out.index.duplicated().any():
        msg = "TGA: two values on one record date"
        raise ValueError(msg)
    return out.dropna()


def load_rrp() -> pd.Series:
    """FRED RRPONTSYD, USD bn, per date (rows only on operation days)."""
    f = read_csv_sealed(DATA_DIR / "macro" / "rrp.csv", "date", "rrp")
    return (
        pd.Series(
            pd.to_numeric(f["rrp"], errors="coerce").to_numpy(dtype=float),
            index=pd.Index(f["date"]),
        )
        .dropna()
        .sort_index()
    )


def rrp_on(rrp: pd.Series, day: date) -> float:
    """ON RRP on ``day`` (Q1): the row, else 0 before 2013-09-23, else the last earlier value."""
    if day in rrp.index:
        return float(rrp.loc[day])
    if day < RRP_REGULAR:
        return 0.0
    prior = rrp.loc[rrp.index < day]
    return float(prior.iloc[-1]) if len(prior) else 0.0


def drain_signal(tga: pd.Series, rrp: pd.Series) -> pd.DataFrame:
    """Weekly X = TGA + ON RRP (bn), D = 4-week change, z vs the previous 104 weeks, public time."""
    rec = list(tga.index)
    rec_arr = np.array(rec, dtype="datetime64[D]")
    first = rec[0] + timedelta(days=(2 - rec[0].weekday()) % 7)
    weds = pd.date_range(first, SEAL_END, freq="7D").date
    rows = []
    for w in weds:
        k = int(np.searchsorted(rec_arr, np.datetime64(w), side="right")) - 1
        if k < 0 or (w - rec[k]).days > 6:
            rows.append((w, None, math.nan, None))
            continue
        r = rec[k]
        x = float(tga.loc[r]) + rrp_on(rrp, r)
        pub = to_ns(rec[k + 1], DTS_PUBLIC) if k + 1 < len(rec) else None
        rows.append((w, r, x, pub))
    f = pd.DataFrame(rows, columns=["wed", "rec", "x_bn", "public_ns"])
    f["d_bn"] = f["x_bn"] - f["x_bn"].shift(RES_CHANGE_WEEKS)
    hist = f["d_bn"].shift(1).rolling(RES_Z_WEEKS, min_periods=RES_Z_MIN)
    f["z"] = (f["d_bn"] - hist.mean()) / hist.std(ddof=1)
    return f


def quarter_clock_week(wed: date) -> bool:
    """True when the seven days ending on ``wed`` contain a 15th or last day of Mar/Jun/Sep/Dec."""
    for k in range(7):
        d = wed - timedelta(days=k)
        if d.month in {3, 6, 9, 12} and (d.day == 15 or (d + timedelta(days=1)).month != d.month):
            return True
    return False


def load_ofr_gate() -> tuple[pd.DataFrame, pd.DataFrame]:
    """OFR tri-party overnight rate (preliminary) and the target-range bottom, by available_at."""
    o = pd.read_parquet(
        DATA_DIR / "funding" / "ofr_repo",
        filters=[
            ("year", "<=", 2024),
            ("mnemonic", "==", OFR_TRI_ON),
            ("vintage", "==", "preliminary"),
        ],
    )
    o = o[o["date"] <= pd.Timestamp(SEAL_END, tz="UTC")]
    seal("ofr_repo", o["date"].dt.date)
    e = pd.read_parquet(
        DATA_DIR / "funding" / "nyfed_rates",
        filters=[("year", "<=", 2024), ("rate_type", "==", "EFFR")],
    )
    e = e[e["date"] <= pd.Timestamp(SEAL_END, tz="UTC")]
    seal("nyfed_rates", e["date"].dt.date)
    o = o[["available_at", "rate_pct"]].dropna().sort_values("available_at")
    e = e[["available_at", "target_from_pct"]].dropna().sort_values("available_at")
    return o.reset_index(drop=True), e.reset_index(drop=True)


def latest_at(frame: pd.DataFrame, col: str, t_ns: int) -> float:
    """Latest ``col`` with available_at <= ``t_ns``."""
    av = np.asarray(pd.DatetimeIndex(frame["available_at"]).as_unit("ns").asi8, dtype=np.int64)
    k = int(np.searchsorted(av, t_ns, side="right")) - 1
    return float(frame[col].iloc[k]) if k >= 0 else math.nan


def resdrain_trades(
    sig: pd.DataFrame,
    strip: Strip,
    *,
    contract: Callable[[date], str | None],
    keep: Callable[[pd.Series], bool] = lambda _r: True,
) -> tuple[list[Trade], Counter[str]]:
    """Trades of one RESDRAIN-1 arm (Q2); no stacking."""
    notes: Counter[str] = Counter()
    trades: list[Trade] = []
    open_until = -1
    for _, row in sig.iterrows():
        z = float(row["z"])
        if not math.isfinite(z) or row["public_ns"] is None or pd.isna(row["public_ns"]):
            continue
        if abs(z) < RES_Z:
            continue
        notes["signals"] += 1
        if not keep(row):
            notes["filtered"] += 1
            continue
        entry = strip.index_settle_after(int(row["public_ns"]))
        if entry >= len(strip.days):
            notes["no_room"] += 1
            continue
        if stale(strip.days[entry], int(row["public_ns"])):
            notes["stale_before_marks"] += 1
            continue
        if entry < open_until:
            notes["skipped_stacking"] += 1
            continue
        key = contract(strip.days[entry])
        exit_ = entry + RES_HOLD
        if key is None or exit_ >= len(strip.days):
            notes["no_contract_or_room"] += 1
            continue
        t = stir_trade(strip, entry, exit_, key, -1.0 if z >= RES_Z else 1.0)
        if t is None:
            notes["no_settlement"] += 1
            continue
        open_until = exit_
        trades.append(t)
    return trades, notes


# ------------------------------------------------------------------ DLEV-1


def load_pd(keys: Sequence[str]) -> pd.DataFrame:
    """Primary dealer rows of ``keys``, as-of dates before 2025-01-01 (R1)."""
    f = pd.read_parquet(
        DATA_DIR / "funding" / "nyfed_primary_dealer.parquet",
        filters=[("asof_date", "<", pd.Timestamp(SEAL, tz="UTC")), ("keyid", "in", list(keys))],
    )
    seal("nyfed_primary_dealer", f["asof_date"].dt.date)
    return f


def pd_series(f: pd.DataFrame, pre: Sequence[str], post: Sequence[str]) -> pd.DataFrame:
    """Weekly level (sum of ``pre`` keys before 2013-04, of ``post`` keys after), break, public."""
    f = f.assign(day=f["asof_date"].dt.date)
    out = []
    for keys, is_post in ((pre, False), (post, True)):
        sub = f[f["keyid"].isin(list(keys)) & ((f["day"] >= PD_POST_START) == is_post)]
        if sub.empty:
            continue
        wide = sub.pivot_table(
            index="day", columns="keyid", values="value_usd_mn", aggfunc="last", dropna=False
        )
        wide = wide.reindex(columns=list(keys))
        level = wide.sum(axis=1, min_count=len(keys)).where(wide.notna().all(axis=1))
        meta = sub.groupby("day").agg(brk=("series_break", "first"), avail=("available_at", "max"))
        out.append(meta.assign(v=level.reindex(meta.index)))
    return pd.concat(out).sort_index()


def growth_z(s: pd.DataFrame) -> pd.DataFrame:
    """13-week log growth inside a break (P2) and its z vs the previous 104 weeks."""
    v = s["v"].to_numpy(dtype=float)
    brk = s["brk"].to_numpy()
    days = list(s.index)
    g = np.full(len(s), math.nan)
    for i in range(PD_GROWTH_WEEKS, len(s)):
        j = i - PD_GROWTH_WEEKS
        if (
            brk[i] == brk[j]
            and (days[i] - days[j]).days == 7 * PD_GROWTH_WEEKS
            and v[i] > 0
            and v[j] > 0
        ):
            g[i] = math.log(v[i] / v[j])
    out = s.assign(g=g)
    return with_z(out)


def with_z(s: pd.DataFrame) -> pd.DataFrame:
    """Z-score column g against the previous 104 rows (>= 52 finite)."""
    hist = s["g"].shift(1).rolling(PD_Z_WEEKS, min_periods=PD_Z_MIN)
    return s.assign(z=(s["g"] - hist.mean()) / hist.std(ddof=1))


def dlev_trades(s: pd.DataFrame, fx: Futures, root: str) -> tuple[list[Trade], Counter[str]]:
    """Weekly tranches of -clip(z)/4 units held 28 days (P2)."""
    notes: Counter[str] = Counter()
    trades = []
    days_arr = np.array(fx.days, dtype="datetime64[D]")
    for _, row in s.iterrows():
        z = float(row["z"])
        if not math.isfinite(z):
            notes["z_undefined"] += 1
            continue
        u = -float(np.clip(z, -1.0, 1.0)) / PD_TRANCHES
        if u == 0:
            continue
        public = int(pd.Timestamp(row["avail"]).value)
        entry = fx.index_mark_after(public)
        if entry >= len(fx.days):
            notes["no_room"] += 1
            continue
        if stale(fx.days[entry], public):
            notes["stale_before_marks"] += 1
            continue
        exit_ = int(
            np.searchsorted(days_arr, np.datetime64(fx.days[entry] + timedelta(days=PD_HOLD_DAYS)))
        )
        t = fut_trade(fx, entry, exit_, {root: u}, side=1 if u > 0 else -1)
        if t is None:
            notes["no_mark_or_room"] += 1
            continue
        trades.append(t)
    return trades, notes


# ------------------------------------------------------------------ CLOCKWF-1


def load_frozen() -> ModuleType:
    """Import ``clockwf1_frozen.py`` unchanged after checking its sha256."""
    digest = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if digest != FROZEN_SHA256:
        msg = f"frozen machine changed: sha256 {digest}"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b46k", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> tuple[pd.Series, float]:
    """CLOCKWF-1's 2019-2024 daily net (frozen functions, test years 2019-2024) and its Sharpe."""
    fz = load_frozen()
    cfg = fz.make_config(CW1_YEARS, post_pass=False)
    inp = fz.load_inputs(cfg)
    m = fz.run_machine(
        inp.clocks,
        inp.bases,
        inp.cal,
        slots=inp.slots,
        years=cfg.test_years,
        lag=fz.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    net = pd.Series(m.net["full"], index=pd.Index(inp.cal.days))
    net = net.loc[[d.year in CW1_YEARS for d in net.index]]
    if max(net.index) >= SEAL:
        msg = "CLOCKWF-1 book reaches the seal"
        raise RuntimeError(msg)
    LOADED["clockwf1_book"] = max(net.index).isoformat()
    return net, float(fz.sharpe(net.to_numpy(dtype=float)))


# ------------------------------------------------------------------ assembly


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """One arm: its trades, lane calendar, windows and reporting flags."""

    card: str
    name: str
    trades: list[Trade]
    calendar: tuple[date, ...]
    windows: WindowMap
    cost_id: str
    overlap: float
    recent_gate: bool
    info: bool
    description: str
    notes: Mapping[str, int]

    @property
    def candidate_id(self) -> str:
        """``<ID>/<arm>/b46k``."""
        return f"{self.card}/{self.name}/{TAG}"


def full_daily(arm: Arm) -> pd.Series:
    """The arm's daily net over its whole calendar (every trade)."""
    d = daily_frame(arm.trades, arm.calendar)
    return d["gross"] - d["cost"]


def net_of(d: pd.DataFrame) -> pd.Series:
    """Gross minus cost of a daily frame."""
    return d["gross"] - d["cost"]


def score_arm(arm: Arm, eom: pd.Series, cw1: pd.Series) -> dict[str, Any]:
    """Window statistics, gates, admission and correlations of one arm."""
    st = {s: window_stats(arm.trades, *arm.windows[s], arm.calendar) for s in SAMPLES}
    dev_tr = window_trades(arm.trades, *arm.windows["development"])
    gates = l0_gates(st["development"], dev_tr, st["validation"]["trades"], arm.overlap)
    pooled = pd.concat(
        [
            net_of(window_daily(arm.trades, *arm.windows[s], arm.calendar))
            for s in ("development", "validation")
        ]
    )
    pooled = pooled[~pooled.index.duplicated(keep="first")]
    eom_c, eom_n = corr(pooled, eom)
    full = full_daily(arm)
    full = full.loc[[d.year in CW1_YEARS for d in full.index]]
    cw_c, cw_n = corr(full, cw1)
    adm = admission(st, eom_corr=eom_c, cw1_corr=cw_c, recent_gate=arm.recent_gate)
    return {
        "candidate_id": arm.candidate_id,
        "description": arm.description,
        "information_only": arm.info,
        "cost_id": arm.cost_id,
        "windows": {
            s: [arm.windows[s][0].isoformat(), arm.windows[s][1].isoformat()] for s in SAMPLES
        },
        "samples": st,
        "l0": gates,
        "admission": adm,
        "clockwf1_corr_2019_2024": r4(cw_c),
        "clockwf1_shared_sessions": cw_n,
        "eom1_shared_sessions": eom_n,
        "notes": dict(arm.notes),
    }


def build_opcover(fx: Futures) -> tuple[list[Arm], dict[str, Any]]:
    """OPCOVER-1 arms H1, S1-S5 (O1-O3)."""
    cal = fx.days
    purchases = load_ops("Outright Coupon Purchase")
    sales = load_ops("Outright Coupon Sale")
    tips = load_ops("Outright TIPS Purchase")
    ev, ev_notes = op_events(purchases, fx)
    z = event_z(ev)
    sev, _ = op_events(sales, fx)
    sz = event_z(sev)
    tev = fixed_pair_events(ops_by_day(tips), "ZB", "ZF")
    tz = event_z(tev, pooled=True)
    aev = fixed_pair_events(load_ambs_days(), "UB", "ZF")
    az = event_z(aev, pooled=True)
    h1 = lambda x: threshold_pos(x, 1.0)  # noqa: E731
    specs = [
        ("H1", ev, z, h1, OP_HOLD, False, "coupon purchases, |z| >= 0.67, exit D+2"),
        ("S1", ev, z, h1, OP_HOLD_S1, False, "H1 held to D+5"),
        ("S2", ev, z, continuous_pos, OP_HOLD, False, "weight -clip(z/2, -1, 1), exit D+2"),
        (
            "S3",
            sev,
            sz,
            lambda x: threshold_pos(x, -1.0),
            OP_HOLD,
            False,
            "coupon sales (MEP), sign reversed",
        ),
        (
            "S4",
            tev,
            tz,
            h1,
            OP_HOLD,
            True,
            "TIPS purchases, short ZB / long ZF on high cover (info)",
        ),
        (
            "S5",
            aev,
            az,
            h1,
            OP_HOLD,
            True,
            "AMBS TBA purchases, short UB / long ZF on high cover (info)",
        ),
    ]
    arms = []
    for name, e, zz, fn, hold, info, desc in specs:
        trades, notes = opcover_trades(e, zz, fx, pos_fn=fn, hold=hold)
        notes["roll_gaps_held"] = sum(t.gaps for t in trades)
        arms.append(
            Arm(
                card="OPCOVER-1",
                name=name,
                trades=trades,
                calendar=cal,
                windows=FUT_WINDOWS,
                cost_id="desk-v1",
                overlap=1.0,
                recent_gate=False,
                info=info,
                description=desc,
                notes=notes,
            )
        )
    small = sum(1 for o in purchases if o.acc < 1e8)
    diag = {
        "purchase_ops": len(purchases),
        "purchase_ops_by_year": dict(sorted(Counter(str(o.day.year) for o in purchases).items())),
        "purchase_ops_accepted_under_100mn": small,
        "sale_ops": len(sales),
        "tips_ops": len(tips),
        "ambs_days": len(aev),
        "purchase_events": len(ev),
        "event_notes": dict(ev_notes),
        "z_defined_purchase_events": int(np.isfinite(z).sum()),
        "pairs": dict(Counter(f"{e.target}/{e.pair}" for e in ev).most_common()),
    }
    return arms, diag


def build_resdrain() -> tuple[list[Arm], dict[str, Any]]:
    """RESDRAIN-1 arms H1, S1-S3 (Q1, Q2)."""
    sig = drain_signal(load_tga(), load_rrp())
    zq = load_strip("ZQ")
    sr3 = load_strip("SR3")
    ofr, rng = load_ofr_gate()

    def repo_scarce(row: pd.Series) -> bool:
        t = int(row["public_ns"])
        rate, bottom = latest_at(ofr, "rate_pct", t), latest_at(rng, "target_from_pct", t)
        return bool(
            math.isfinite(rate) and math.isfinite(bottom) and (rate - bottom) * 100.0 >= RES_S2_BP
        )

    specs: list[
        tuple[str, Strip, Callable[[date], str | None], Callable[[pd.Series], bool], str]
    ] = [
        ("H1", zq, zq_m1_key, lambda _r: True, "|z| >= 1, ZQ m+1, 10 sessions"),
        ("S1", sr3, sr3.front_fwd.get, lambda _r: True, "SR3 forward_position 1"),
        ("S2", zq, zq_m1_key, repo_scarce, "H1 only when OFR tri-party ON >= bottom + 5 bp"),
        (
            "S3",
            zq,
            zq_m1_key,
            lambda r: not quarter_clock_week(r["wed"]),
            "H1 without tax-date / quarter-end weeks",
        ),
    ]
    arms = []
    for name, strip, contract, keep, desc in specs:
        trades, notes = resdrain_trades(sig, strip, contract=contract, keep=keep)
        arms.append(
            Arm(
                card="RESDRAIN-1",
                name=name,
                trades=trades,
                calendar=strip.days,
                windows=RES_WINDOWS,
                cost_id="tick-v1",
                overlap=1.0,
                recent_gate=True,
                info=False,
                description=desc,
                notes=notes,
            )
        )
    dev = sig[
        (sig["wed"] >= RES_WINDOWS["development"][0])
        & (sig["wed"] <= RES_WINDOWS["development"][1])
    ]
    diag = {
        "weeks_dev": len(dev),
        "weeks_dev_z_defined": int(dev["z"].notna().sum()),
        "weeks_dev_z_ge_1": int((dev["z"] >= RES_Z).sum()),
        "weeks_dev_z_le_m1": int((dev["z"] <= -RES_Z).sum()),
        "first_z_week": str(sig.loc[sig["z"].notna(), "wed"].iloc[0]),
        "sr3_first_front_date": str(min(sr3.front_fwd)) if sr3.front_fwd else None,
    }
    return arms, diag


def build_dlev(fx: Futures) -> tuple[list[Arm], dict[str, Any]]:
    """DLEV-1 arms H1, S1-S3 and the information arm I1 (P1, P2)."""
    keys = (*PD_LENT_PRE, *PD_BORROWED_PRE, PD_LENT_POST, PD_BORROWED_POST, PD_REPO_POST)
    f = load_pd(keys)
    lent = growth_z(pd_series(f, PD_LENT_PRE, (PD_LENT_POST,)))
    borrowed = growth_z(pd_series(f, PD_BORROWED_PRE, (PD_BORROWED_POST,)))
    repo = growth_z(pd_series(f, PD_LENT_PRE, (PD_REPO_POST,)))
    net = with_z(lent.assign(g=lent["g"] - borrowed["g"].reindex(lent.index)))
    specs = [
        ("H1", lent, "ZN", False, "securities lent growth, ZN"),
        ("S1", borrowed, "ZN", False, "securities borrowed growth, ZN"),
        ("S2", net, "ZN", False, "g(lent) - g(borrowed), ZN"),
        ("S3", lent, "ZB", False, "H1 in ZB"),
        ("I1", repo, "ZN", True, "not in card: PDSORA (repo) after 2013-04, ZN (info)"),
    ]
    arms = []
    for name, s, root, info, desc in specs:
        trades, notes = dlev_trades(s, fx, root)
        notes["roll_gaps_held"] = sum(t.gaps for t in trades)
        arms.append(
            Arm(
                card="DLEV-1",
                name=name,
                trades=trades,
                calendar=fx.days,
                windows=FUT_WINDOWS,
                cost_id="desk-v1",
                overlap=float(PD_TRANCHES),
                recent_gate=True,
                info=info,
                description=desc,
                notes=notes,
            )
        )

    def cover(s: pd.DataFrame, lo: date, hi: date) -> dict[str, int]:
        w = s[(s.index >= lo) & (s.index <= hi)]
        return {
            "weeks": len(w),
            "published": int(w["v"].notna().sum()),
            "g": int(w["g"].notna().sum()),
            "z": int(w["z"].notna().sum()),
        }

    diag = {
        f"{n}_{smp}": cover(s, *FUT_WINDOWS[smp])
        for n, s in (("lent", lent), ("borrowed", borrowed), ("repo", repo))
        for smp in SAMPLES
    }
    return arms, diag


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """``trials.jsonl`` rows (finite values only, status ok)."""
    rows: list[dict[str, Any]] = []

    def add(  # noqa: PLR0917
        cid: str, sample: str, metric: str, value: Any, unit: str, n: int, cost_id: str, note: str
    ) -> None:
        v = float(value)
        if not math.isfinite(v):
            return
        rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(v, 4),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": cost_id,
                "code": code,
                "status": "ok",
                "note": f"L0 batch 46 screen K (Claude): {note}",
            }
        )

    for card in res["cards"].values():
        for a in card["arms"].values():
            cid, cost = a["candidate_id"], a["cost_id"]
            for s in SAMPLES:
                w = a["samples"][s]
                n = w["trades"]
                add(cid, s, "trades", n, "count", n, cost, "trades (entry in window)")
                add(cid, s, "gross", w.get("gross", math.nan), "bp", n, cost, "mean gross bp/trade")
                add(
                    cid,
                    s,
                    "net",
                    w.get("net", math.nan),
                    "bp",
                    n,
                    cost,
                    f"mean net bp/trade {cost} 3k",
                )
                add(
                    cid,
                    s,
                    "net_stress",
                    w.get("net_stress", math.nan),
                    "bp",
                    n,
                    cost,
                    "mean net bp/trade, one-tick stress",
                )
                add(
                    cid,
                    s,
                    "t_floored",
                    w.get("t_floored", math.nan),
                    "t",
                    w["sessions"],
                    cost,
                    "daily net t, SE max(iid, NW10, NW21)",
                )
                add(
                    cid,
                    s,
                    "gross_over_rt",
                    w.get("gross_over_rt", math.nan),
                    "ratio",
                    n,
                    cost,
                    "gross / round trip",
                )
                add(
                    cid,
                    s,
                    "holm_p",
                    a["holm_p"].get(s, math.nan),
                    "p",
                    w["sessions"],
                    cost,
                    "Holm within card",
                )
            dn = a["samples"]["development"]["trades"]
            add(
                cid,
                "development",
                "l0_pass",
                float(a["l0"]["pass"]),
                "bool",
                dn,
                cost,
                "L0 gates (PROCESS 1)",
            )
            add(
                cid,
                "validation",
                "book_candidate",
                float(a["admission"]["book_candidate"]),
                "bool",
                dn,
                cost,
                "batch 16 + recent + CLOCKWF-1 corr",
            )
            add(
                cid,
                "validation",
                "corr_clockwf1",
                a["clockwf1_corr_2019_2024"],
                "corr",
                a["clockwf1_shared_sessions"],
                cost,
                "daily corr with CLOCKWF-1 book, 2019-2024 sessions",
            )
    return rows


def fmt(x: Any, nd: int = 2) -> str:
    """Number for the report (n/a for NaN)."""
    if x is None:
        return "n/a"
    v = float(x)
    return "n/a" if not math.isfinite(v) else f"{v:+.{nd}f}"


def write_report(res: Mapping[str, Any]) -> str:
    """REPORT.md: rulings first, then aggregates."""
    lines = [
        "# L0 batch 46, screen K (Claude, `claude-r0-20261209`): OPCOVER-1, RESDRAIN-1, DLEV-1",
        "",
        "Pre-registration: `research/signals/L0/batch_2026-12-09_b46_data.md` (common rules: "
        "`batch_2026-12-08_b31_clocks.md`); cards 1, 4 and 5 of "
        "`research/ideas/round46_2026-12-09/SCOUT_DATA.md`. Code: `run_b46k.py` (own code; "
        "`ustalpha.screen.marks` readers, `ustalpha.eval.desk_cost`, the frozen CLOCKWF-1 "
        "script). Written independently of screen L. Costs desk-v1 (futures) and tick-v1 "
        "(ZQ, SR3) at USD 3k DV01 per leg; no cost parameter and no price level is written.",
        "",
        "## Data rulings and public-time assumptions (fixed before any result)",
        "",
        *[f"- {r}" for r in RULINGS],
        "",
        "## Seal",
        "",
        "Latest date loaded per input (all before 2025-01-01): "
        + ", ".join(f"{k} {v}" for k, v in sorted(res["loaded_max_date"].items()))
        + ".",
        "",
        f"CLOCKWF-1 2019-2024 book recomputed: Sharpe {fmt(res['clockwf1']['sharpe_2019_2024'])}, "
        f"{res['clockwf1']['sessions']} sessions.",
        "",
        "## Results",
        "",
        "Cells: trades, gross / net bp per trade, floored daily t of the net. g/rt = gross over "
        "round trip; stress = net bp per trade and floored t with one tick per side. Holm p is "
        "within the card, development.",
        "",
    ]
    for cid, card in res["cards"].items():
        lines += [f"### {cid}", ""]
        lines += [
            "| arm | development | validation | recent | dev g/rt | dev stress | dev thirds | L0 "
            "| admission | book cand. | Holm p dev | corr CLOCKWF-1 |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for name, a in card["arms"].items():
            cells = []
            for s in SAMPLES:
                w = a["samples"][s]
                cells.append(
                    f"{w['trades']}, {fmt(w.get('gross'))} / {fmt(w.get('net'))} "
                    f"({fmt(w.get('t_floored'))})"
                )
            d = a["samples"]["development"]
            th = a["l0"].get("subperiod_net_thirds", [])
            label = f"{name}{' (info)' if a['information_only'] else ''}"
            lines.append(
                f"| {label} | {cells[0]} | {cells[1]} | {cells[2]} | "
                f"{fmt(d.get('gross_over_rt'), 1)} | "
                f"{fmt(d.get('net_stress'))} ({fmt(d.get('t_floored_stress'))}) | "
                f"{' '.join(fmt(x) for x in th)} | {a['l0']['verdict']} | "
                f"{'yes' if a['admission']['batch16_admission'] else 'no'} | "
                f"{'yes' if a['admission']['book_candidate'] else 'no'} | "
                f"{fmt(a['holm_p'].get('development'), 3)} | {fmt(a['clockwf1_corr_2019_2024'])} |"
            )
        lines.append("")
        h1 = card["arms"]["H1"]
        failed = [k for k, v in h1["admission"]["checks"].items() if v is False]
        rec = h1["samples"]["recent"]
        lines += [
            f"H1 description: {h1['description']}. L0 gates: "
            + ", ".join(
                f"{k} {'ok' if v else 'fail'}" for k, v in h1["l0"].get("gates", {}).items()
            )
            + f"; validation MDE {fmt(h1['l0'].get('val_mde'))} bp vs development net "
            f"{fmt(h1['samples']['development'].get('net'))}. Admission checks failed: "
            + (", ".join(failed) if failed else "none")
            + f". Recent net {fmt(rec.get('net'))} bp over {rec['trades']} trades"
            + (
                " (gate)"
                if h1["admission"]["recent_is_gate"]
                else " (no power: reported, not a gate)"
            )
            + f". EOM-1 correlation {fmt(h1['admission']['eom1_corr_devval'])}.",
            "",
        ]
        if "sensitivity" in card:
            sens = card["sensitivity"]
            lines += [
                f"Sensitivity (development from 2014-09-01, the card's start): {sens['trades']} "
                f"trades, net {fmt(sens.get('net'))} bp, t {fmt(sens.get('t_floored'))}.",
                "",
            ]
        lines += ["Diagnostics: " + json.dumps(card["diagnostics"], sort_keys=True), ""]
    lines += ["## Verdict", "", *res["verdict_lines"], ""]
    return "\n".join(lines)


def main() -> None:
    """Run every arm and write ``results.json``, ``trials.jsonl`` and ``REPORT.md``."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    fx = load_futures()
    cw1, cw1_sharpe = clockwf1_book()
    eom = pd.concat([eom1_mtm(s) for s in SAMPLES])
    eom = eom[~eom.index.duplicated(keep="first")]
    builds = {
        "OPCOVER-1": build_opcover(fx),
        "RESDRAIN-1": build_resdrain(),
        "DLEV-1": build_dlev(fx),
    }
    cards: dict[str, Any] = {}
    verdict_lines = []
    for cid, (arms, diag) in builds.items():
        scored = {a.name: score_arm(a, eom, cw1) for a in arms}
        for s in SAMPLES:
            adj = holm(
                {n: p_two(v["samples"][s].get("t_floored", math.nan)) for n, v in scored.items()}
            )
            for n, v in scored.items():
                v.setdefault("holm_p", {})[s] = r4(adj.get(n, math.nan))
        card: dict[str, Any] = {"arms": scored, "diagnostics": diag}
        if cid == "RESDRAIN-1":
            h1 = next(a for a in arms if a.name == "H1")
            card["sensitivity"] = window_stats(
                h1.trades, date(2014, 9, 1), RES_WINDOWS["development"][1], h1.calendar
            )
        cards[cid] = card
        h = scored["H1"]
        verdict_lines.append(
            f"- {cid} H1: L0 {h['l0']['verdict']}; batch 16 admission "
            f"{'yes' if h['admission']['batch16_admission'] else 'no'}; book candidate "
            f"{'yes' if h['admission']['book_candidate'] else 'no'}; CLOCKWF-1 corr "
            f"{fmt(h['clockwf1_corr_2019_2024'])}."
        )
    res: dict[str, Any] = {
        "run_id": RUN_ID,
        "code_sha256": code,
        "rulings": list(RULINGS),
        "loaded_max_date": dict(LOADED),
        "clockwf1": {"sharpe_2019_2024": r4(cw1_sharpe), "sessions": len(cw1)},
        "cards": cards,
        "verdict_lines": verdict_lines,
    }
    (OUT / "results.json").write_text(
        json.dumps(res, indent=1, sort_keys=False, default=str) + "\n"
    )
    rows = trial_rows(res, code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    (OUT / "REPORT.md").write_text(write_report(res))
    print("\n".join(verdict_lines))


if __name__ == "__main__":
    main()
