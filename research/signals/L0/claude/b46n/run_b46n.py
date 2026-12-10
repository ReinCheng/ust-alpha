# ruff: noqa: PLR0917, PLR0915, PLR0912
"""L0 batch 46 screen N (Claude, run ``claude-r1-20261209``): SPTONE-1 and FAILS-1.

Binding text: ``research/signals/L0/batch_2026-12-09_b46_data.md`` (windows, pass rules), its
common rules in ``batch_2026-12-08_b31_clocks.md`` and the cards "Card 2 - SPTONE-1" and
"Card 3 - FAILS-1" of ``research/ideas/round46_2026-12-09/SCOUT_DATA.md``. Built independently of
screen M. Every data ruling is in ``RULINGS`` and in ``REPORT.md`` (written before any return).

- SPTONE-1: a FROZEN two-list hawk/dove lexicon (``LEXICON``, sha256 asserted) scores the full
  text of each Board speech or testimony; novelty z against the speaker's and all speakers'
  history; |z| >= 1 trades ZF from P(S + 16m) to the next session's 15:00 mark. No LLM scoring.
- FAILS-1: weekly FR 2004 Treasury fails to deliver (public with the 9-day lag) set a continuous
  weight on an equal-risk basket of 2-, 5- and 10-year on-the-run minus first off-the-run cash
  spreads, traded at Friday FedInvest eod prices.
- Daily correlation of every arm with CLOCKWF-1's 2019-2024 book (frozen machine, test years
  2019-2024).

Run from the repo root::

    uv run --locked python research/signals/L0/claude/b46n/run_b46n.py

Outputs (aggregates only: no price level, no cost parameter): ``results.json`` and
``trials.jsonl`` next to this file. Nothing dated 2025-01-01 or later is read.
"""

import hashlib
import importlib.util
import json
import math
import re
import sys
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, date, datetime, time, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import bs4
import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow as pa
import pyarrow.compute as pc
import pyarrow.dataset as ds
from pypdf import PdfReader

from ustalpha.config import DATA_DIR
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen.marks import stir_outright_order_cost_bp

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

HERE: Final = Path(__file__).resolve().parent
REPO: Final = HERE.parents[4]
L0: Final = HERE.parent
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "claude-r1-20261209"
VARIANT: Final = "b46n"
SEAL: Final = date(2025, 1, 1)  # first unreadable date
SEAL_END: Final = date(2024, 12, 31)
K_DV01: Final = desk_cost.DECISION_K  # USD 3k DV01 per order
MIN_NS: Final = 60_000_000_000
EPOCH: Final = date(1970, 1, 1)

# ------------------------------------------------------------------ helper builds (pinned)

J_PATH: Final = L0 / "b45j" / "run_b45j.py"
J_SHA256: Final = "c6186d83edc45448ccf6ec35f889bc6bed074e8656f83a1642ceaebbc54f696a"


def _load_module(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


def file_sha256(path: Path) -> str:
    """sha256 of a file."""
    return hashlib.sha256(path.read_bytes()).hexdigest()


# b45j (CLOCKCASH-1 screen J, reconciled with screen I) supplies the cash panel (FedInvest legs,
# carry at EFFR/SOFR, SOMA fee, desk cash buckets) and imports the frozen CLOCKWF-1 machine.
J: Final = _load_module("b45j_for_b46n", J_PATH)
F: Final = J.F

# ------------------------------------------------------------------ windows and gates

WINDOWS_FUT: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
WINDOWS_CASH: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2011, 7, 1), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBPERIODS: Final[dict[str, tuple[int, int]]] = {
    "2010-12": (2010, 2012),
    "2013-15": (2013, 2015),
    "2016-18": (2016, 2018),
}
NW_LAGS: Final = (10, 21)
T_GATE: Final = 2.0
GROSS_MULTIPLE: Final = 3.0
MIN_DEV_TRADES: Final = 100
ADMIT_T: Final = 1.0
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5
CLOCKWF_YEARS: Final = tuple(range(2019, 2025))

# ------------------------------------------------------------------ SPTONE-1 constants

SPEECH_CSV: Final = DATA_DIR / "speeches" / "fed_board_speeches.csv"
PAGES: Final = DATA_DIR / "speeches" / "raw" / "pages"
PDFS: Final = DATA_DIR / "speeches" / "raw" / "pdf"
ROLES: Final = ("Chair", "Vice Chair", "Governor", "Vice Chair for Supervision")
S_FIRST_MIN: Final = 8 * 60
S_LAST_MIN: Final = 14 * 60 + 45
ENTRY_MIN: Final = 16
SIGNAL_MIN: Final = 15
RELEASE_LO_MIN: Final = 5
RELEASE_HI_MIN: Final = 16
MARK_HHMM: Final = (15, 0)
LOOKBACK_FUT_MIN: Final = 5
LOOKBACK_STIR_MIN: Final = 30
Z_SPEAKER_N: Final = 10
Z_ALL_N: Final = 50
Z_SPEAKER_MIN: Final = 5
Z_ALL_MIN: Final = 20
Z_TRADE: Final = 1.0
S1_HOLD: Final = 5
S3_MEDIAN_MIN: Final = 20
ZF_DURATION: Final = 4.5  # REL-1 duration proxy (bp of yield per USD 3k DV01)
ZF_TICK: Final = 1 / 128
POINT_USD: Final = 1000.0
FEE_USD_SIDE: Final = 1.25
EVENT_COST_MULT: Final = 4.0  # SPK-1's event-window cost, reported only
STIR_SWITCH: Final = date(2022, 6, 6)  # last GE session (library convention)
RED_PACK: Final = (5, 6, 7, 8)  # forward positions

# The frozen lexicon. Written for this screen before any price was loaded; the sha256 below is
# asserted at import and printed in REPORT.md. Changing one word changes the hash and fails.
LEXICON: Final[dict[str, tuple[str, ...]]] = {
    "anchors": (
        "inflation",
        "rate",
        "rates",
        "policy",
        "accommodation",
        "tightening",
        "labor market",
        "employment",
    ),
    "nouns_hawkish_when_up": (
        "inflation",
        "inflationary",
        "price",
        "prices",
        "wage",
        "wages",
        "growth",
        "economy",
        "demand",
        "activity",
        "spending",
        "employment",
        "hiring",
        "payrolls",
        "jobs",
        "job gains",
        "output",
        "expansion",
        "labor market",
        "labor markets",
    ),
    "nouns_dovish_when_up": (
        "unemployment",
        "unemployed",
        "joblessness",
        "slack",
        "layoffs",
    ),
    "modifiers_up": (
        "rise",
        "rises",
        "rising",
        "rose",
        "risen",
        "increase",
        "increases",
        "increased",
        "increasing",
        "higher",
        "high",
        "strong",
        "stronger",
        "strengthen",
        "strengthened",
        "strengthening",
        "accelerate",
        "accelerated",
        "accelerating",
        "acceleration",
        "faster",
        "robust",
        "solid",
        "elevated",
        "firm",
        "firmer",
        "firming",
        "upward",
        "tight",
        "tighter",
        "pickup",
        "overheating",
        "boost",
        "boosted",
        "surge",
        "surged",
        "surging",
        "above",
    ),
    "modifiers_down": (
        "fall",
        "falls",
        "falling",
        "fell",
        "fallen",
        "decline",
        "declines",
        "declined",
        "declining",
        "decrease",
        "decreases",
        "decreased",
        "decreasing",
        "lower",
        "low",
        "weak",
        "weaker",
        "weaken",
        "weakened",
        "weakening",
        "weakness",
        "slow",
        "slower",
        "slowed",
        "slowing",
        "slowdown",
        "subdued",
        "soft",
        "softer",
        "softening",
        "sluggish",
        "downward",
        "moderate",
        "moderated",
        "moderating",
        "moderation",
        "ease",
        "eased",
        "easing",
        "deteriorate",
        "deteriorated",
        "deteriorating",
        "deterioration",
        "depressed",
        "below",
        "muted",
        "modest",
    ),
    "phrases_hawkish": (
        "remove accommodation",
        "removing accommodation",
        "removal of accommodation",
        "reduce accommodation",
        "reducing accommodation",
        "less accommodative",
        "raise the federal funds rate",
        "raising the federal funds rate",
        "increase in the federal funds rate",
        "increases in the federal funds rate",
        "rate increases",
        "rate hikes",
        "policy firming",
        "firming of policy",
        "tighten policy",
        "tightening of policy",
        "tighter policy",
        "tighter monetary policy",
        "restrictive",
        "normalization",
        "normalize policy",
        "inflationary pressures",
        "inflation pressures",
        "upside risks",
    ),
    "phrases_dovish": (
        "additional accommodation",
        "further accommodation",
        "more accommodative",
        "highly accommodative",
        "accommodative stance",
        "remain accommodative",
        "extended period",
        "considerable period",
        "exceptionally low",
        "lower the federal funds rate",
        "cut the federal funds rate",
        "rate cuts",
        "patient",
        "downside risks",
        "support the recovery",
    ),
}
LEXICON_WINDOW: Final = 3  # a modifier counts within 3 tokens of the noun, same sentence
LEXICON_SHA256: Final = "e036dc9738c45047a605a037b9f6b049e20c707151107c1f32afafbcb62acfef"

# ------------------------------------------------------------------ FAILS-1 constants

PD_PATH: Final = DATA_DIR / "funding" / "nyfed_primary_dealer.parquet"
NEW_SERIES_FROM: Final = date(2013, 4, 1)
FAILS_KEYS: Final[dict[str, tuple[str, str, str]]] = {
    # arm family -> (old level key, old change key, new key)
    "deliver": ("PDFASUFDA", "PDFASUFDC", "PDFTD-USTET"),
    "receive": ("PDFASUFRA", "PDFASUFRC", "PDFTR-USTET"),
}
Z_WEEKS: Final = 52
W_STEP: Final = 0.5
EVENT_Z: Final = 1.5
EVENT_HOLD: Final = 20
RISK_SESSIONS: Final = 260
RISK_MIN: Final = 60
EOD_CUTOFF: Final = time(15, 30)  # FedInvest eod_px ~ 15:30 New York (fill time)
CASH_COST_STRESS: Final = 2.0

RULINGS: Final[tuple[str, ...]] = (
    # common
    "C1 Seal: no row dated 2025-01-01 or later is read. Futures and STIR 1-minute partitions are "
    "read by year (<= 2024) with a session_date filter; the speech table, the FR 2004 table, "
    "auctions, FedInvest, rates and SOMA lending are cut at 2024-12-31 before use; every load is "
    "recorded and guard() raises on a later row; a test asserts the latest date loaded.",
    "C2 Windows: SPTONE-1 development 2010-06-07..2018-12-31, validation 2019-2022, recent "
    "2023-2024 (by the NY date of S). FAILS-1 (cash) development 2011-07-01..2018-12-31, "
    "validation 2019-2022, recent 2023-2024 (by P&L session). One run, reported apart.",
    "C3 Gates: L0 on development = floored daily t >= 2 (SE = max(iid, NW10, NW21) of the daily "
    "net with zeros on flat sessions), >= 2 of 3 development sub-periods (2010-12, 2013-15, "
    "2016-18) with net > 0, gross >= 3x the desk round trip, validation MDE <= development mean, "
    "and >= 100 development trades (FAILS-1 continuous arms: weeks held, ruling F11). Batch 16 "
    "admission on development and validation (net > 0 both, development t >= 1, ex-best-5 "
    "sessions > 0 both, top year share <= 40% / 60%) with the CLOCKWF-1 2019-2024 daily "
    "correlation < 0.3 in place of EOM-1 (batch 46 names CLOCKWF-1), plus recent net > 0. Holm "
    "over every arm of a card on the development two-sided p of the floored t.",
    "C4 CLOCKWF-1 book: frozen machine (b42_recon/clockwf1_frozen.py, sha256 8a0b623d...) "
    "run_machine on its own inputs, test years 2019-2024, primary lag, full book; Pearson "
    "correlation of daily nets on the machine's master sessions 2019-2024 (an arm's P&L on a "
    "date outside the master calendar is dropped; flat = 0).",
    # SPTONE-1
    "S1 Items: fed_board_speeches.csv rows, kind speech or testimony, role Chair, Vice Chair, "
    "Governor or Vice Chair for Supervision (Staff excluded), time_usable True (the card's "
    "flag; time_source is not filtered further), in_blackout False, prerecorded False, S (time_et "
    "on the NY date) in 08:00..14:45 inclusive, the NY date a ZF session.",
    "S2 Release filter: no 08:30 BLS release (configs/events/us_bls_0830_2009_2026.csv) or 10:00 "
    "release (configs/events/us_1000_rule_releases.csv) in [S-5m, S+16m] inclusive. The card "
    "names only 08:30 and 10:00 releases; SPK-1's extra 13:00 auction and 14:00 minutes "
    "exclusions are not applied (literal card).",
    "S3 Text: the HTML page of the item's url (raw/pages/<kind>/<file>); the body is the article "
    "column after the heading block; paragraphs containing 'Return to text' (footnotes) are "
    "dropped and the text stops at a heading starting 'Reference' or 'Related Content'. If the "
    "body has under 500 characters, the PDF (raw/pdf/<kind>/<file>.pdf) is read with pypdf "
    "instead. 'U.S.' is written 'US'; sentences split after . ! ? followed by space.",
    "S4 Lexicon: frozen two-list lexicon written for this screen (LEXICON, sha256 in REPORT.md), "
    "modelled on the Apel and Blix Grimaldi (2012) modifier-noun approach but NOT a copy of "
    "either candidate list (neither paper is on disk; citations unverified). In each sentence "
    "with an anchor word: every noun occurrence takes the direction of the nearest modifier "
    "within 3 tokens on either side (tie of up and down = none); up x hawkish-when-up noun or "
    "down x dovish-when-up noun = H; the reverse = D; each listed policy phrase adds 1 to H or "
    "D. No negation handling, no LLM. T = (H - D) / (H + D + 1).",
    "S5 Novelty: history = every scored item (all non-staff items with text, any time, blackout "
    "included) released strictly before S (items without a usable time are placed at 23:59 of "
    "their date). Speaker = last name. z = (T - mean of the speaker's previous 10 items) / sd "
    "(ddof 1) of the previous 50 items of all speakers; the speaker mean is replaced by the "
    "mean of those 50 when the speaker has fewer than 5 earlier items; at least 20 previous "
    "items are required (else no z).",
    "S6 Prices: P(t) = close of the last 1-minute bar with volume of the session's ZF front "
    "(ref/v1/rolls_volume, previous-session volume) starting strictly before t, at most 5 "
    "minutes back, same session. Entry P(S+16m); the 15:00 mark is P(15:00). Exit at the 15:00 "
    "mark of the next ZF session (S1: the fifth). A trade whose front changes between the "
    "entry and exit sessions is dropped (no trade across a roll); a missing entry or exit price "
    "drops the trade. Position -sign(z) (hawkish = short) when |z| >= 1.",
    "S7 P&L: bp of yield per USD 3k DV01 = pos x (P - P_entry) / P_entry x 1e4 / 4.5 (REL-1 ZF "
    "duration), marked to market at each intermediate session's 15:00 mark (a missing mark "
    "rolls into the next). Cost desk-v1 ZF one order at entry and one at exit (booked on those "
    "sessions); stress = one tick per side plus USD 1.25 per contract per side; SPK-1's 4x "
    "event-window entry cost is reported only.",
    "S8 S2 (red pack): GE until 2022-06-06, SR3 after; forward positions 5-8 on the entry "
    "session (contract identity from the strip, calendar-known); each leg 1/4 of the DV01; P&L "
    "rate bp = pos x mean over legs of (price change / 0.01); price rule as S6 but up to 30 "
    "minutes back; any leg missing drops the trade. tick-v1 cost per leg (one tick plus USD "
    "2.50 per contract per round trip); stress two ticks.",
    "S9 S3: items whose ZF move P(S) to P(S+15m) opposed the tone (hawkish and price up, or "
    "dovish and price down) or whose absolute move is below the median absolute move of all "
    "earlier H1 items with a move (at least 20 earlier; else only the opposed condition).",
    "S10 S4 Chair only; S5 testimony only (both on the H1 trade list).",
    # FAILS-1
    "F1 Fails: FR 2004 from data/funding/nyfed_primary_dealer.parquet. As-of before 2013-04-01: "
    "PDFASUFDA (level, USD mn; its weekly change PDFASUFDC is checked to equal the first "
    "difference); from 2013-04-03: PDFTD-USTET (fails to deliver, Treasury excl. TIPS). The "
    "old series' definition (TIPS in or out) could not be confirmed (the NY Fed pages fetched "
    "carry no definitions; local descriptions are missing): the definition is unverified.",
    "F2 Splice: the only break treated is 2013-04 (the card's); SBN2015, SBN2022 and SBN2024 "
    "keep the same key id and description and are continuous. 'Level-spliced' = the two level "
    "series concatenated without adjustment (no overlap week exists; a ratio from adjacent "
    "single weeks would add noise; a ratio from later new weeks would look ahead).",
    "F3 z: log fails minus the mean of the previous 52 weekly log values, over their sd (ddof "
    "1); the current week excluded. S0 sets w = 0 in the first 52 new-series weeks.",
    "F4 Publication: a weekly value is usable from its available_at (Thursday 16:15 NY, 8-9 days "
    "after the Wednesday as-of; on file). Decision session = the last master session of each "
    "ISO week (normally Friday); it uses the latest value with available_at before 15:30 NY of "
    "that session; the trade fills at that session's FedInvest eod_px (~15:30 NY).",
    "F5 Weight w = -clip(z/2, -1, 1); rebalance only when |w - w_held| >= 0.5. Basket: 2-, 5- and "
    "10-year on-the-run minus first off-the-run (b45j's schedule: latest new issue with issue "
    "date <= session; first off = the new issue before it), each spread +w x weight units of "
    "the on-the-run and -w x weight of the old issue, every unit USD 3k DV01 per leg.",
    "F6 Equal risk: weight_k proportional to 1 / sd of spread k's daily P&L over the previous "
    "260 master sessions (session of the decision excluded, at least 60), normalised to mean 1; "
    "fixed while the position is held, reset at each rebalance.",
    "F7 Legs: at every decision session with a position the legs are re-pointed to the current "
    "on-the-run and first off-the-run if they changed (a roll trade, cost charged, counted "
    "apart). A trade waits a week if any leg to trade has no eod price that session.",
    "F8 Cash P&L (b45j leg_returns): clean + accrued + coupons, financed at EFFR before "
    "2018-04-02 and SOFR after (GC proxies; the card's GC); short legs earn the financing and pay "
    "the SOMA securities-lending fee on nights the CUSIP is listed. Special repo of a short "
    "on-the-run is not in the data: the SOMA fee is the only specialness charge, so the short-"
    "on-the-run side (w < 0) is flattered exactly when fails are high.",
    "F9 Costs: desk-v1 cash bucket of each CUSIP's remaining maturity per order unit (b45j), on "
    "the traded change only; stress 2x cost. Never printed.",
    "F10 Arms: H1; S1 event (z >= 1.5 at a decision while flat: w = -1 for 20 sessions, no "
    "stacking); S2 10-year spread only; S3 fails to receive (PDFASUFRA / PDFTR-USTET); S4 the "
    "30-year spread only; S0 H1 without the 52 spliced weeks.",
    "F11 Per-trade numbers for continuous arms: trades = rebalances (rolls apart); gross and net "
    "per trade = window sums / rebalances; gross / round trip = gross sum / desk cost sum; the "
    "L0 power count is the number of development weeks with a position; the validation MDE is "
    "2 x the development floored SE of the daily mean x sqrt(dev sessions / validation "
    "sessions). Daily book P&L on master sessions with a cash price.",
)

LOADED: dict[str, str] = {}


class SealError(ValueError):
    """A row dated after 2024-12-31 was about to be used."""


def guard(name: str, days: Iterable[Any]) -> None:
    """Raise ``SealError`` on any date >= 2025-01-01; record the latest date per input."""
    vals = [pd.Timestamp(d).date() for d in days if not pd.isna(d)]
    if not vals:
        msg = f"{name}: no dated rows"
        raise ValueError(msg)
    latest = max(vals)
    if latest >= SEAL:
        msg = f"{name}: row dated {latest} is on or after the seal {SEAL}"
        raise SealError(msg)
    prev = LOADED.get(name)
    LOADED[name] = max(prev, latest.isoformat()) if prev else latest.isoformat()


def lexicon_sha256(lex: Mapping[str, Sequence[str]] = LEXICON) -> str:
    """sha256 of the canonical JSON of the lexicon."""
    canon = json.dumps({k: list(v) for k, v in lex.items()}, sort_keys=True)
    return hashlib.sha256(canon.encode()).hexdigest()


# ------------------------------------------------------------------ statistics


def nw_se(x: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    x = np.asarray(x, dtype=float)
    n = x.size
    xc = x - x.mean()
    s = float(xc @ xc) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2.0 * (1.0 - k / (lag + 1.0)) * float(xc[k:] @ xc[:-k]) / n
    return math.sqrt(max(s, 0.0) / n)


def floored_t(x: FloatArray) -> tuple[float, float]:
    """T-stat of the mean with SE = max(iid, NW10, NW21); returns (t, se)."""
    x = np.asarray(x, dtype=float)
    if x.size < 3 or not np.any(x):
        return float("nan"), float("nan")
    se = max(float(np.std(x, ddof=1)) / math.sqrt(x.size), *(nw_se(x, k) for k in NW_LAGS))
    return (float(x.mean() / se) if se > 0 else float("nan")), se


def p_two(t: float) -> float:
    """Two-sided normal p-value (1 when undefined)."""
    if not math.isfinite(t):
        return 1.0
    return 2.0 * (1.0 - NormalDist().cdf(abs(t)))


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values."""
    items = sorted(((p if math.isfinite(p) else 1.0, k) for k, p in ps.items()))
    m = len(items)
    out: dict[str, float] = {}
    run = 0.0
    for i, (p, k) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def corr(a: FloatArray, b: FloatArray) -> float:
    """Pearson correlation (NaN if either side is constant)."""
    a = np.asarray(a, dtype=float)
    b = np.asarray(b, dtype=float)
    if a.size < 3 or np.std(a) == 0 or np.std(b) == 0:
        return float("nan")
    return float(np.corrcoef(a, b)[0, 1])


def fin(x: float | None) -> float | None:
    """Rounded float, or None when missing or not finite."""
    if x is None or not math.isfinite(float(x)):
        return None
    return round(float(x), 6)


# ------------------------------------------------------------------ arm results


@dataclass(frozen=True, slots=True, kw_only=True)
class Arm:
    """Daily books and trade-level numbers of one arm on its session calendar.

    ``daily_*``: bp per session (zero when flat). ``trade_*``: one row per trade (SPTONE) or per
    rebalance (FAILS; gross and cost booked there are not per-trade P&L, see ruling F11).
    """

    days: tuple[date, ...]
    daily_gross: FloatArray
    daily_cost: FloatArray
    daily_stress_cost: FloatArray
    trade_day: tuple[date, ...]
    trade_pos: FloatArray
    trade_gross: FloatArray
    trade_net: FloatArray
    trade_stress_net: FloatArray
    trade_round_trip: FloatArray
    continuous: bool = False
    held_day: BoolArray | None = None
    extra: dict[str, Any] | None = None

    @property
    def daily_net(self) -> FloatArray:
        """Daily net bp."""
        return self.daily_gross - self.daily_cost

    @property
    def daily_stress(self) -> FloatArray:
        """Daily net bp under the cost stress."""
        return self.daily_gross - self.daily_stress_cost


def _years_share(net: FloatArray, years: IntArray) -> float | None:
    total = float(net.sum())
    if total <= 0:
        return None
    return max(float(net[years == y].sum()) / total for y in np.unique(years))


def window_stats(arm: Arm, lo: date, hi: date) -> dict[str, Any]:
    """Aggregates of one window [lo, hi]."""
    dmask = np.array([lo <= d <= hi for d in arm.days])
    tmask = np.array([lo <= d <= hi for d in arm.trade_day], dtype=bool)
    net = arm.daily_net[dmask]
    gross = arm.daily_gross[dmask]
    cost = arm.daily_cost[dmask]
    stress = arm.daily_stress[dmask]
    years = np.array([d.year for d, m in zip(arm.days, dmask, strict=True) if m], dtype=np.int64)
    t, se = floored_t(net)
    ts, _ = floored_t(stress)
    n_tr = int(tmask.sum())
    out: dict[str, Any] = {
        "sessions": int(dmask.sum()),
        "trades": n_tr,
        "daily_net_floored_t": fin(t),
        "daily_net_floored_se_bp": fin(se),
        "daily_net_mean_bp": fin(float(net.mean())) if net.size else None,
        "net_sum_bp": fin(float(net.sum())),
        "gross_sum_bp": fin(float(gross.sum())),
        "stress_net_sum_bp": fin(float(stress.sum())),
        "stress_daily_floored_t": fin(ts),
        "sharpe_daily": fin(float(net.mean() / net.std(ddof=1) * math.sqrt(252)))
        if net.size > 2 and net.std() > 0
        else None,
    }
    if arm.continuous:
        held = arm.held_day[dmask] if arm.held_day is not None else np.zeros(0, dtype=bool)
        cost_sum = float(cost.sum())
        out |= {
            "weeks_held": round(float(held.sum()) / 5.0),
            "sessions_held": int(held.sum()),
            "gross_bp_per_trade": fin(float(gross.sum()) / n_tr) if n_tr else None,
            "net_bp_per_trade": fin(float(net.sum()) / n_tr) if n_tr else None,
            "stress_net_bp_per_trade": fin(float(stress.sum()) / n_tr) if n_tr else None,
            "gross_over_round_trip": fin(float(gross.sum()) / cost_sum) if cost_sum > 0 else None,
            "net_bp_per_session_held": fin(float(net.sum()) / held.sum()) if held.any() else None,
        }
    else:
        g = arm.trade_gross[tmask]
        n = arm.trade_net[tmask]
        sn = arm.trade_stress_net[tmask]
        rt = arm.trade_round_trip[tmask]
        pos = arm.trade_pos[tmask]
        out |= {
            "gross_bp_per_trade": fin(float(g.mean())) if n_tr else None,
            "net_bp_per_trade": fin(float(n.mean())) if n_tr else None,
            "stress_net_bp_per_trade": fin(float(sn.mean())) if n_tr else None,
            "gross_over_round_trip": fin(float(g.mean() / rt.mean())) if n_tr else None,
            "net_sd_bp": fin(float(n.std(ddof=1))) if n_tr > 1 else None,
            "hit_rate": fin(float((n > 0).mean())) if n_tr else None,
            "long_trades": int((pos > 0).sum()),
            "short_trades": int((pos < 0).sum()),
            "long_net_bp_per_trade": fin(float(n[pos > 0].mean())) if (pos > 0).any() else None,
            "short_net_bp_per_trade": fin(float(n[pos < 0].mean())) if (pos < 0).any() else None,
        }
    by_year = {
        str(y): {
            "net_sum_bp": fin(float(net[years == y].sum())),
            "trades": int(
                sum(1 for d, m in zip(arm.trade_day, tmask, strict=True) if m and d.year == y)
            ),
        }
        for y in np.unique(years)
    }
    out["by_year"] = by_year
    out["max_year_share_of_net"] = fin(_years_share(net, years)) if net.size else None
    if net.size:
        order = np.argsort(net)[::-1][:BEST_N]
        rest = np.ones(net.size, dtype=bool)
        rest[order] = False
        out["net_ex_best5_sessions_sum_bp"] = fin(float(net[rest].sum()))
    return out


def subperiod_stats(arm: Arm, dev_lo: date, dev_hi: date) -> dict[str, Any]:
    """Development sub-period net (per trade for event arms, sum for continuous arms)."""
    out: dict[str, Any] = {}
    for name, (a, b) in SUBPERIODS.items():
        lo = max(dev_lo, date(a, 1, 1))
        hi = min(dev_hi, date(b, 12, 31))
        st = window_stats(arm, lo, hi)
        val = st["net_sum_bp"] if arm.continuous else st["net_bp_per_trade"]
        out[name] = {"trades": st["trades"], "net": val, "net_sum_bp": st["net_sum_bp"]}
    return out


def l0_gate(
    arm: Arm, stats: Mapping[str, Any], subs: Mapping[str, Any], dev_years: float
) -> dict[str, Any]:
    """L0 gate on development (ruling C3, F11)."""
    dev, val = stats["development"], stats["validation"]
    t = dev["daily_net_floored_t"]
    pos_sub = sum(1 for v in subs.values() if v["net"] is not None and v["net"] > 0)
    if arm.continuous:
        power_n = dev["weeks_held"]
        se = dev["daily_net_floored_se_bp"]
        n_dev, n_val = dev["sessions"], val["sessions"]
        mde = 2.0 * se * math.sqrt(n_dev / n_val) if (se and n_val) else None
        dev_mean = dev["daily_net_mean_bp"]
    else:
        power_n = dev["trades"]
        sd = dev["net_sd_bp"]
        n_val_exp = dev["trades"] / dev_years * 4.0
        mde = 2.0 * sd / math.sqrt(n_val_exp) if (sd is not None and n_val_exp > 0) else None
        dev_mean = dev["net_bp_per_trade"]
    rules = {
        "dev_power_ge_100": power_n >= MIN_DEV_TRADES,
        "floored_t_ge_2": t is not None and t >= T_GATE,
        "subperiods_2_of_3": pos_sub >= 2,
        "gross_ge_3x_round_trip": dev["gross_over_round_trip"] is not None
        and dev["gross_over_round_trip"] >= GROSS_MULTIPLE,
        "val_mde_le_dev_mean": mde is not None and dev_mean is not None and mde <= dev_mean,
    }
    return {
        "rules": rules,
        "power_count": power_n,
        "validation_mde": fin(mde),
        "positive_subperiods": pos_sub,
        "pass": all(rules.values()),
    }


def admission(stats: Mapping[str, Any], corr_wf: float) -> dict[str, Any]:
    """Batch 16 admission plus recent net > 0 (ruling C3)."""
    dev, val, rec = stats["development"], stats["validation"], stats["recent"]

    def pos(x: Any) -> bool:
        return x is not None and x > 0

    rules = {
        "dev_net_gt_0": pos(dev["net_sum_bp"]),
        "val_net_gt_0": pos(val["net_sum_bp"]),
        "dev_t_ge_1": dev["daily_net_floored_t"] is not None
        and dev["daily_net_floored_t"] >= ADMIT_T,
        "dev_ex_best5_gt_0": pos(dev.get("net_ex_best5_sessions_sum_bp")),
        "val_ex_best5_gt_0": pos(val.get("net_ex_best5_sessions_sum_bp")),
        "dev_top_year_le_40pct": dev["max_year_share_of_net"] is not None
        and dev["max_year_share_of_net"] <= ADMIT_DEV_SHARE,
        "val_top_year_le_60pct": val["max_year_share_of_net"] is not None
        and val["max_year_share_of_net"] <= ADMIT_VAL_SHARE,
        "corr_clockwf1_lt_0_3": math.isfinite(corr_wf) and abs(corr_wf) < ADMIT_CORR,
    }
    batch16 = all(rules.values())
    recent = pos(rec["net_sum_bp"])
    return {
        "rules": rules,
        "batch16_admission": batch16,
        "recent_net_gt_0": recent,
        "book_candidate": batch16 and recent,
    }


# ------------------------------------------------------------------ futures 1-minute tape


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """1-minute bars with volume of one instrument set, sorted by (instrument, ts).

    ``ts``: bar start, UTC ns. ``day``: epoch day of the CME session date.
    """

    ts: IntArray
    iid: IntArray
    close: FloatArray
    day: IntArray
    key: IntArray

    def price_before(
        self, iid: IntArray, day: IntArray, t_ns: IntArray, lookback_min: int
    ) -> FloatArray:
        """Close of the last bar of ``iid`` starting strictly before t (NaN if none).

        Same session, at most ``lookback_min`` minutes back.
        """
        key = self.key
        iid = np.asarray(iid, dtype=np.int64)
        known = np.unique(self.iid)
        code = np.clip(np.searchsorted(known, iid), 0, max(len(known) - 1, 0))
        code = np.where(known[code] == iid, code, -1) if len(known) else np.full(len(iid), -1)
        q = code * (1 << 42) + (np.asarray(t_ns, dtype=np.int64) - 1) // MIN_NS
        # bars strictly before t: start minute <= (t - 1ns) // 1 minute when t is on a minute edge
        j = np.searchsorted(key, q, side="right") - 1
        out = np.full(len(q), np.nan)
        ok = j >= 0
        jj = np.where(ok, j, 0)
        ok &= self.iid[jj] == iid
        ok &= self.day[jj] == day
        ok &= self.ts[jj] < t_ns
        ok &= self.ts[jj] >= np.asarray(t_ns) - lookback_min * MIN_NS
        out[ok] = self.close[jj[ok]]
        return out


def eday(d: date) -> int:
    """Epoch day."""
    return (d - EPOCH).days


def from_eday(k: int) -> date:
    """Date of an epoch day."""
    return EPOCH + timedelta(days=int(k))


def ny_ns(d: date, hh: int, mm: int) -> int:
    """UTC ns of a New York wall-clock time on date d."""
    return int(pd.Timestamp(datetime.combine(d, time(hh, mm)), tz=NY).tz_convert(UTC).value)


def read_1m(
    root: str, year: int, *, days: set[date] | None = None, iids: set[int] | None = None
) -> pd.DataFrame:
    """One root-year 1-minute partition (sessions in that year, before the seal), volume > 0."""
    if year >= SEAL.year:
        msg = f"partition year={year} is sealed"
        raise SealError(msg)
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / f"year={year}"
    if not path.is_dir():
        msg = f"missing 1m partition {root} {year}"
        raise FileNotFoundError(msg)
    flt = (pc.field("session_date") >= pa.scalar(date(year, 1, 1), pa.date32())) & (
        pc.field("session_date") <= pa.scalar(min(date(year, 12, 31), SEAL_END), pa.date32())
    )
    flt &= pc.field("volume") > 0
    if days is not None:
        flt &= pc.field("session_date").isin(pa.array(sorted(days), pa.date32()))
    if iids is not None:
        flt &= pc.field("instrument_id").isin(pa.array(sorted(iids), pa.uint32()))
    tbl = ds.dataset(path, format="parquet").to_table(
        columns=["ts_event", "instrument_id", "close", "session_date"], filter=flt
    )
    df = pd.DataFrame(
        {
            "ts": pc.cast(tbl["ts_event"], pa.int64()).to_numpy(),
            "iid": pc.cast(tbl["instrument_id"], pa.int64()).to_numpy(),
            "close": tbl["close"].to_numpy(),
            "day": pc.cast(pc.cast(tbl["session_date"], pa.int32()), pa.int64()).to_numpy(),
        }
    )
    if len(df):
        guard(f"ohlcv-1m:{root}", [from_eday(int(df["day"].max()))])
    return df


def make_tape(df: pd.DataFrame) -> Tape:
    """Tape sorted by instrument and time."""
    df = df.sort_values(["iid", "ts"], kind="stable")
    return Tape(
        ts=df["ts"].to_numpy(np.int64),
        iid=df["iid"].to_numpy(np.int64),
        close=df["close"].to_numpy(float),
        day=df["day"].to_numpy(np.int64),
        key=np.unique(df["iid"].to_numpy(np.int64), return_inverse=True)[1].astype(np.int64)
        * (1 << 42)
        + df["ts"].to_numpy(np.int64) // MIN_NS,
    )


def load_fronts(root: str) -> pd.Series:
    """Front instrument id per session (rolls_volume; previous-session volume), before the seal."""
    r = pd.read_parquet(DATA_DIR / "ref" / "v1" / "rolls_volume.parquet")
    r = r.loc[r["root"].eq(root) & r["front_id"].notna()]
    d = pd.to_datetime(r["session_date"]).dt.date
    r = r.assign(d=d).loc[d < SEAL]
    guard(f"rolls:{root}", r["d"])
    return pd.Series(r["front_id"].astype(np.int64).to_numpy(), index=list(r["d"]))


def load_zf() -> tuple[Tape, dict[date, int], tuple[date, ...]]:
    """ZF front-contract tape 2010-2024, the front per session and the ZF session list."""
    fronts = load_fronts("ZF")
    parts = []
    for y in range(2010, SEAL.year):
        df = read_1m("ZF", y)
        f = pd.Series(fronts.to_numpy(), index=[eday(d) for d in fronts.index])
        keep = df["iid"].to_numpy() == f.reindex(df["day"].to_numpy()).fillna(-1).to_numpy(np.int64)
        parts.append(df.loc[keep])
    tape = make_tape(pd.concat(parts, ignore_index=True))
    sess = tuple(sorted({from_eday(int(k)) for k in np.unique(tape.day)}))
    front = {d: int(fronts[d]) for d in sess}
    return tape, front, sess


# ------------------------------------------------------------------ SPTONE-1: text and tone


def _tokens(text: str) -> list[str]:
    return re.findall(r"[a-z]+", text.lower())


def _phrase_tokens(items: Iterable[str]) -> list[tuple[str, ...]]:
    return [tuple(p.split()) for p in items]


def _count_seq(toks: Sequence[str], seq: tuple[str, ...]) -> int:
    n = len(seq)
    return sum(1 for i in range(len(toks) - n + 1) if tuple(toks[i : i + n]) == seq)


def split_sentences(text: str) -> list[str]:
    """Sentences: 'U.S.' -> 'US', split after . ! ? followed by whitespace."""
    text = re.sub(r"\s+", " ", text.replace("U.S.", "US")).strip()
    return [s for s in re.split(r"(?<=[.!?])\s+", text) if s]


def score_sentence(
    toks: Sequence[str], lex: Mapping[str, Sequence[str]] = LEXICON
) -> tuple[int, int]:
    """(H, D) counts of one anchor sentence (ruling S4)."""
    up, down = set(lex["modifiers_up"]), set(lex["modifiers_down"])
    nouns = [(seq, +1) for seq in _phrase_tokens(lex["nouns_hawkish_when_up"])]
    nouns += [(seq, -1) for seq in _phrase_tokens(lex["nouns_dovish_when_up"])]
    h = d = 0
    n = len(toks)
    for i in range(n):
        for seq, sign in nouns:
            k = len(seq)
            if tuple(toks[i : i + k]) != seq:
                continue
            best: int | None = None
            dirn = 0
            for dist in range(1, LEXICON_WINDOW + 1):
                cand = []
                for j in (i - dist, i + k - 1 + dist):
                    if 0 <= j < n:
                        if toks[j] in up:
                            cand.append(+1)
                        elif toks[j] in down:
                            cand.append(-1)
                if cand:
                    best = dist
                    dirn = 0 if (+1 in cand and -1 in cand) else cand[0]
                    break
            if best is not None and dirn != 0:
                if dirn * sign > 0:
                    h += 1
                else:
                    d += 1
    for seq in _phrase_tokens(lex["phrases_hawkish"]):
        h += _count_seq(toks, seq)
    for seq in _phrase_tokens(lex["phrases_dovish"]):
        d += _count_seq(toks, seq)
    return h, d


def is_anchor(toks: Sequence[str], lex: Mapping[str, Sequence[str]] = LEXICON) -> bool:
    """Whether a sentence holds an anchor word or phrase."""
    return any(_count_seq(toks, seq) for seq in _phrase_tokens(lex["anchors"]))


def tone(text: str, lex: Mapping[str, Sequence[str]] = LEXICON) -> tuple[float, int, int, int]:
    """T = (H - D) / (H + D + 1) over anchor sentences; returns (T, H, D, anchor sentences)."""
    h = d = na = 0
    for s in split_sentences(text):
        toks = _tokens(s)
        if not is_anchor(toks, lex):
            continue
        na += 1
        hh, dd = score_sentence(toks, lex)
        h += hh
        d += dd
    return (h - d) / (h + d + 1), h, d, na


def html_body(raw: str) -> str:
    """Speech body text of a federalreserve.gov page (ruling S3)."""
    soup = bs4.BeautifulSoup(raw, "lxml")
    art = soup.find("div", id="article")
    if art is None:
        return ""
    cols = [
        c
        for c in art.find_all("div", recursive=False)
        if "col-sm-8" in (c.get("class") or []) and "heading" not in (c.get("class") or [])
    ]
    if not cols:
        return ""
    paras: list[str] = []
    for el in cols[0].find_all(["p", "li", "h3", "h4", "h5", "h6", "strong"]):
        text = el.get_text(" ", strip=True)
        if el.name in {"h3", "h4", "h5", "h6", "strong"}:
            if text.startswith(("Reference", "Related Content")):
                break
            continue
        if el.name == "li" and el.find("p") is not None:
            continue
        if "Return to text" in text:
            continue
        paras.append(text)
    return "\n".join(paras)


def item_text(kind: str, url: str) -> tuple[str, str]:
    """(text, source) of one item: the HTML body, or the PDF when the body is short."""
    name = url.rsplit("/", 1)[-1]
    if not name:
        return "", "none"
    page = PAGES / kind / name
    body = html_body(page.read_text(errors="replace")) if page.is_file() else ""
    if len(body) >= 500:
        return body, "html"
    pdf = PDFS / kind / name.replace(".htm", ".pdf")
    if pdf.is_file():
        text = "\n".join(p.extract_text() or "" for p in PdfReader(pdf).pages)
        return text, "pdf"
    return body, "html_short" if body else "none"


def speaker_key(name: str) -> str:
    """Last name of a speaker string ('Chairman Ben S. Bernanke' -> 'bernanke')."""
    clean = re.sub(r",?\s+Jr\.?$", "", name.strip())
    return clean.split()[-1].lower()


def load_items() -> pd.DataFrame:
    """Every non-staff item before 2025 with its instant (UTC ns) and tone."""
    raw = pd.read_csv(SPEECH_CSV, comment="#", dtype=str, keep_default_na=False)
    raw = raw.loc[raw["date"] < SEAL.isoformat()].reset_index(drop=True)
    guard("speeches", raw["date"])
    raw = raw.loc[raw["role"].isin(ROLES)].reset_index(drop=True)
    s_ns = np.full(len(raw), -1, dtype=np.int64)
    order_ns = np.zeros(len(raw), dtype=np.int64)
    for k, (d, t) in enumerate(zip(raw["date"], raw["time_et"], strict=True)):
        dd = date.fromisoformat(d)
        if t:
            hh, mm = (int(x) for x in t.split(":"))
            s_ns[k] = ny_ns(dd, hh, mm)
            order_ns[k] = s_ns[k]
        else:
            order_ns[k] = ny_ns(dd, 23, 59)
    texts = [item_text(k, u) for k, u in zip(raw["kind"], raw["url"], strict=True)]
    scored = [tone(t) for t, _ in texts]
    return raw.assign(
        day=[date.fromisoformat(d) for d in raw["date"]],
        s_ns=s_ns,
        order_ns=order_ns,
        spk=[speaker_key(s) for s in raw["speaker"]],
        text_source=[src for _, src in texts],
        text_chars=[len(t) for t, _ in texts],
        T=[x[0] for x in scored],
        H=[x[1] for x in scored],
        D=[x[2] for x in scored],
        anchor_sentences=[x[3] for x in scored],
        usable=raw["time_usable"].eq("True"),
        blackout=raw["in_blackout"].eq("True"),
        prerec=raw["prerecorded"].eq("True"),
    )


def novelty_z(
    order_ns: IntArray, spk: Sequence[str], tone_t: FloatArray, scored: BoolArray
) -> FloatArray:
    """Novelty z of each item against scored items released strictly before it (ruling S5)."""
    n = len(order_ns)
    z = np.full(n, np.nan)
    idx = np.argsort(order_ns, kind="stable")
    ts = order_ns[idx]
    for i in idx:
        if not scored[i]:
            continue
        prior = [j for j in idx[: np.searchsorted(ts, order_ns[i], side="left")] if scored[j]]
        if len(prior) < Z_ALL_MIN:
            continue
        last = np.array(prior[-Z_ALL_N:])
        sd = float(np.std(tone_t[last], ddof=1))
        if not sd > 0:
            continue
        own = [j for j in prior if spk[j] == spk[i]]
        if len(own) >= Z_SPEAKER_MIN:
            mu = float(np.mean(tone_t[np.array(own[-Z_SPEAKER_N:])]))
        else:
            mu = float(np.mean(tone_t[last]))
        z[i] = (tone_t[i] - mu) / sd
    return z


def load_releases() -> IntArray:
    """UTC ns of every 08:30 BLS and 10:00-rule release before the seal (sorted)."""
    out: list[int] = []
    for name in ("us_bls_0830_2009_2026.csv", "us_1000_rule_releases.csv"):
        df = pd.read_csv(REPO / "configs" / "events" / name, dtype=str, keep_default_na=False)
        df = df.loc[df["date"] < SEAL.isoformat()]
        guard(f"releases:{name}", df["date"])
        for d, t in zip(df["date"], df["time_et"], strict=True):
            hh, mm = (int(x) for x in t.split(":"))
            out.append(ny_ns(date.fromisoformat(d), hh, mm))
    return np.sort(np.array(out, dtype=np.int64))


def release_hit(rel: IntArray, s_ns: int) -> bool:
    """A release in [S - 5m, S + 16m]."""
    i = np.searchsorted(rel, s_ns - RELEASE_LO_MIN * MIN_NS, side="left")
    return bool(i < len(rel) and rel[i] <= s_ns + RELEASE_HI_MIN * MIN_NS)


def h1_events(
    items: pd.DataFrame, rel: IntArray, sessions: set[date]
) -> tuple[pd.DataFrame, dict[str, int]]:
    """H1-eligible items (before the |z| rule) and the filter counts (ruling S1-S2)."""
    counts: dict[str, int] = {}
    m = pd.Series(True, index=items.index)
    in_range = items["day"].between(WINDOWS_FUT["development"][0], WINDOWS_FUT["recent"][1])
    m &= in_range
    counts["non_staff_items_2010_06_2024"] = int(m.sum())
    for name, cond in (
        ("time_usable", items["usable"] & items["s_ns"].ge(0)),
        ("outside_blackout", ~items["blackout"]),
        ("not_prerecorded", ~items["prerec"]),
    ):
        m &= cond
        counts[f"after_{name}"] = int(m.sum())
    mins = [
        (
            pd.Timestamp(int(s), tz="UTC").tz_convert(NY).hour * 60
            + pd.Timestamp(int(s), tz="UTC").tz_convert(NY).minute
        )
        if s >= 0
        else -1
        for s in items["s_ns"]
    ]
    m &= pd.Series([S_FIRST_MIN <= x <= S_LAST_MIN for x in mins], index=items.index)
    counts["after_0800_1445"] = int(m.sum())
    m &= items["day"].isin(sessions)
    counts["after_zf_session"] = int(m.sum())
    m &= pd.Series(
        [not release_hit(rel, int(s)) if s >= 0 else False for s in items["s_ns"]],
        index=items.index,
    )
    counts["after_release_filter"] = int(m.sum())
    for w, (lo, hi) in WINDOWS_FUT.items():
        counts[f"eligible_{w}"] = int((m & items["day"].between(lo, hi)).sum())
    return items.loc[m].copy(), counts


@dataclass(frozen=True, slots=True, kw_only=True)
class EventTrade:
    """One SPTONE trade: entry instant, held sessions and its per-session marks."""

    item: str
    day: date
    pos: float
    seg_days: tuple[date, ...]  # session of each marked segment end
    seg_pnl: tuple[float, ...]  # bp per segment
    gross: float
    rt_cost: float
    stress_rt: float
    entry4x_extra: float


def zf_trades(
    events: pd.DataFrame,
    tape: Tape,
    front: Mapping[date, int],
    sessions: Sequence[date],
    hold: int,
    order_cost: float,
) -> tuple[list[EventTrade], dict[str, int]]:
    """ZF trades from P(S+16m) to the 15:00 mark ``hold`` sessions later (rulings S6-S7)."""
    pos_of = {d: i for i, d in enumerate(sessions)}
    out: list[EventTrade] = []
    drops = {"no_exit_session": 0, "roll_inside": 0, "no_entry_price": 0, "no_exit_price": 0}
    for r in events.itertuples(index=False):
        d0 = r.day
        k0 = pos_of[d0]
        if k0 + hold >= len(sessions):
            drops["no_exit_session"] += 1
            continue
        held = sessions[k0 : k0 + hold + 1]
        iid = front[d0]
        if any(front[d] != iid for d in held):
            drops["roll_inside"] += 1
            continue
        t_in = int(r.s_ns) + ENTRY_MIN * MIN_NS
        p_in = tape.price_before(
            np.array([iid]), np.array([eday(d0)]), np.array([t_in]), LOOKBACK_FUT_MIN
        )[0]
        if not np.isfinite(p_in):
            drops["no_entry_price"] += 1
            continue
        mark_days = [d for d in held if ny_ns(d, *MARK_HHMM) > t_in]
        t_marks = np.array([ny_ns(d, *MARK_HHMM) for d in mark_days], dtype=np.int64)
        p_marks = tape.price_before(
            np.full(len(mark_days), iid),
            np.array([eday(d) for d in mark_days]),
            t_marks,
            LOOKBACK_FUT_MIN,
        )
        if not mark_days or mark_days[-1] != held[-1] or not np.isfinite(p_marks[-1]):
            drops["no_exit_price"] += 1
            continue
        pos = float(r.pos)
        prev = p_in
        seg_d: list[date] = []
        seg_p: list[float] = []
        for d, p in zip(mark_days, p_marks, strict=True):
            if not np.isfinite(p):
                continue
            seg_d.append(d)
            seg_p.append(pos * (p - prev) / p_in * 1e4 / ZF_DURATION)
            prev = p
        tick_bp = ZF_TICK / p_in * 1e4 / ZF_DURATION
        fee_bp = FEE_USD_SIDE / (p_in * POINT_USD * ZF_DURATION * 1e-4)
        out.append(
            EventTrade(
                item=str(r.url),
                day=d0,
                pos=pos,
                seg_days=tuple(seg_d),
                seg_pnl=tuple(seg_p),
                gross=float(sum(seg_p)),
                rt_cost=2.0 * order_cost,
                stress_rt=2.0 * (tick_bp + fee_bp),
                entry4x_extra=(EVENT_COST_MULT - 1.0) * order_cost,
            )
        )
    return out, drops


def arm_from_trades(trades: Sequence[EventTrade], sessions: Sequence[date]) -> Arm:
    """Daily books (marked to market, costs on entry and exit sessions) and trade rows."""
    pos_of = {d: i for i, d in enumerate(sessions)}
    n = len(sessions)
    g = np.zeros(n)
    c = np.zeros(n)
    s = np.zeros(n)
    for t in trades:
        for d, p in zip(t.seg_days, t.seg_pnl, strict=True):
            g[pos_of[d]] += p
        c[pos_of[t.day]] += t.rt_cost / 2
        c[pos_of[t.seg_days[-1]]] += t.rt_cost / 2
        s[pos_of[t.day]] += t.stress_rt / 2
        s[pos_of[t.seg_days[-1]]] += t.stress_rt / 2
    gross = np.array([t.gross for t in trades])
    rt = np.array([t.rt_cost for t in trades])
    st = np.array([t.stress_rt for t in trades])
    return Arm(
        days=tuple(sessions),
        daily_gross=g,
        daily_cost=c,
        daily_stress_cost=s,
        trade_day=tuple(t.day for t in trades),
        trade_pos=np.array([t.pos for t in trades]),
        trade_gross=gross,
        trade_net=gross - rt,
        trade_stress_net=gross - st,
        trade_round_trip=rt,
        extra={
            "net_bp_per_trade_entry_4x_cost": fin(
                float((gross - rt - np.array([t.entry4x_extra for t in trades])).mean())
            )
            if trades
            else None
        },
    )


def red_pack_trades(
    events: pd.DataFrame, zf_sessions: Sequence[date]
) -> tuple[list[EventTrade], dict[str, int]]:
    """S2: red pack (GE, then SR3; forward positions 5-8), P(S+16m) to the next 15:00 mark."""
    pos_of = {d: i for i, d in enumerate(zf_sessions)}
    need: dict[str, dict[date, list[tuple[int, float]]]] = {"GE": {}, "SR3": {}}
    plan: list[tuple[Any, str, date, list[tuple[int, float]]]] = []
    drops = {"no_exit_session": 0, "no_strip": 0, "no_price": 0}
    strips: dict[str, pd.DataFrame] = {}
    for root in ("GE", "SR3"):
        st = read_stir_strip(root, date(2010, 1, 1), SEAL)
        guard(f"stir_strip:{root}", st["trade_date"])
        strips[root] = st.loc[st["forward_position"].isin(RED_PACK)]
    by_day = {
        root: dict(list(st.groupby(pd.to_datetime(st["trade_date"]).dt.date)))
        for root, st in strips.items()
    }
    for r in events.itertuples(index=False):
        d0 = r.day
        k0 = pos_of[d0]
        if k0 + 1 >= len(zf_sessions):
            drops["no_exit_session"] += 1
            continue
        d1 = zf_sessions[k0 + 1]
        root = "GE" if d0 <= STIR_SWITCH else "SR3"
        g = by_day[root].get(d0)
        if g is None or len(g) != len(RED_PACK) or (root == "GE" and d1 > STIR_SWITCH):
            drops["no_strip"] += 1
            continue
        legs = [(int(i), float(tk)) for i, tk in zip(g["instrument_id"], g["tick_px"], strict=True)]
        plan.append((r, root, d1, legs))
        for d in (d0, d1):
            need[root].setdefault(d, []).extend(legs)
    tapes: dict[str, Tape] = {}
    for root, days in need.items():
        if not days:
            continue
        iids = {i for v in days.values() for i, _ in v}
        frames = [
            read_1m(root, y, days={d for d in days if d.year == y}, iids=iids)
            for y in sorted({d.year for d in days})
        ]
        tapes[root] = make_tape(pd.concat(frames, ignore_index=True))
    out: list[EventTrade] = []
    for r, root, d1, legs in plan:
        d0 = r.day
        iid = np.array([i for i, _ in legs], dtype=np.int64)
        t_in = int(r.s_ns) + ENTRY_MIN * MIN_NS
        tp = tapes[root]
        p_in = tp.price_before(iid, np.full(4, eday(d0)), np.full(4, t_in), LOOKBACK_STIR_MIN)
        t_mk0 = ny_ns(d0, *MARK_HHMM)
        t_mk1 = ny_ns(d1, *MARK_HHMM)
        p1 = tp.price_before(iid, np.full(4, eday(d1)), np.full(4, t_mk1), LOOKBACK_STIR_MIN)
        if not (np.isfinite(p_in).all() and np.isfinite(p1).all()):
            drops["no_price"] += 1
            continue
        pos = float(r.pos)
        seg_d: list[date] = []
        seg_p: list[float] = []
        prev = p_in
        if t_mk0 > t_in:
            p0 = tp.price_before(iid, np.full(4, eday(d0)), np.full(4, t_mk0), LOOKBACK_STIR_MIN)
            if np.isfinite(p0).all():
                seg_d.append(d0)
                seg_p.append(pos * float(np.mean((p0 - prev) / 0.01)))
                prev = p0
        seg_d.append(d1)
        seg_p.append(pos * float(np.mean((p1 - prev) / 0.01)))
        ticks_bp = np.array([tk / 0.01 for _, tk in legs])
        side = np.mean([stir_outright_order_cost_bp(root, float(x)) for x in ticks_bp])
        side2 = np.mean(
            [stir_outright_order_cost_bp(root, float(x), tick_multiple=2.0) for x in ticks_bp]
        )
        out.append(
            EventTrade(
                item=str(r.url),
                day=d0,
                pos=pos,
                seg_days=tuple(seg_d),
                seg_pnl=tuple(seg_p),
                gross=float(sum(seg_p)),
                rt_cost=2.0 * float(side),
                stress_rt=2.0 * float(side2),
                entry4x_extra=0.0,
            )
        )
    return out, drops


def sptone(
    tape: Tape, front: Mapping[date, int], sessions: tuple[date, ...]
) -> tuple[dict[str, Arm], dict[str, Any]]:
    """Every SPTONE-1 arm and the audit."""
    items = load_items()
    scored = items["text_chars"].to_numpy() > 0
    z = novelty_z(
        items["order_ns"].to_numpy(np.int64), list(items["spk"]), items["T"].to_numpy(float), scored
    )
    items = items.assign(z=z)
    rel = load_releases()
    elig, counts = h1_events(items, rel, set(sessions))
    counts["eligible_with_z"] = int(elig["z"].notna().sum())
    ev = elig.loc[elig["z"].abs().ge(Z_TRADE)].copy()
    ev = ev.assign(pos=-np.sign(ev["z"].to_numpy()))
    for w, (lo, hi) in WINDOWS_FUT.items():
        counts[f"signals_{w}"] = int(ev["day"].between(lo, hi).sum())
    order_cost = desk_cost.load()["ZF"].order_cost_bp(K_DV01)
    h1_tr, h1_drop = zf_trades(ev, tape, front, sessions, 1, order_cost)
    s1_tr, s1_drop = zf_trades(ev, tape, front, sessions, S1_HOLD, order_cost)
    s2_tr, s2_drop = red_pack_trades(ev, sessions)
    # S3: the ZF move S -> S+15m on every eligible item with a z (causal median of earlier moves)
    el = elig.loc[elig["z"].notna()].sort_values("s_ns", kind="stable")
    iid = np.array([front[d] for d in el["day"]], dtype=np.int64)
    dd = np.array([eday(d) for d in el["day"]], dtype=np.int64)
    s0 = el["s_ns"].to_numpy(np.int64)
    p_s = tape.price_before(iid, dd, s0, LOOKBACK_FUT_MIN)
    p_15 = tape.price_before(iid, dd, s0 + SIGNAL_MIN * MIN_NS, LOOKBACK_FUT_MIN)
    move = p_15 - p_s
    keep_s3: set[str] = set()
    hist: list[float] = []
    for url, zz, mv in zip(el["url"], el["z"], move, strict=True):
        if abs(zz) >= Z_TRADE and np.isfinite(mv):
            opposed = (zz > 0 and mv > 0) or (zz < 0 and mv < 0)
            small = len(hist) >= S3_MEDIAN_MIN and abs(mv) < float(np.median(hist))
            if opposed or small:
                keep_s3.add(url)
        if np.isfinite(mv):
            hist.append(abs(mv))

    def subset(trades: list[EventTrade], keep: set[str]) -> list[EventTrade]:
        return [t for t in trades if t.item in keep]

    chair = set(ev.loc[ev["role"].eq("Chair"), "url"])
    testi = set(ev.loc[ev["kind"].eq("testimony"), "url"])
    arms = {
        "H1": arm_from_trades(h1_tr, sessions),
        "S1": arm_from_trades(s1_tr, sessions),
        "S2": arm_from_trades(s2_tr, sessions),
        "S3": arm_from_trades(subset(h1_tr, keep_s3), sessions),
        "S4": arm_from_trades(subset(h1_tr, chair), sessions),
        "S5": arm_from_trades(subset(h1_tr, testi), sessions),
    }
    sc = items.loc[scored]
    audit = {
        "lexicon_sha256": lexicon_sha256(),
        "items_non_staff_before_2025": len(items),
        "text_source": items["text_source"].value_counts().to_dict(),
        "anchor_sentences_median": fin(float(sc["anchor_sentences"].median())),
        "H_plus_D_median": fin(float((sc["H"] + sc["D"]).median())),
        "tone_mean": fin(float(sc["T"].mean())),
        "tone_sd": fin(float(sc["T"].std(ddof=1))),
        "z_abs_ge_1_share_eligible": fin(float(elig["z"].abs().ge(1).mean())),
        "counts": counts,
        "drops": {"H1": h1_drop, "S1": s1_drop, "S2": s2_drop},
        "s3_items": len(keep_s3),
        "speakers": int(items["spk"].nunique()),
    }
    return arms, audit


# ------------------------------------------------------------------ FAILS-1


def load_fails(family: str) -> pd.DataFrame:
    """Weekly fails (USD mn) with available_at; old series before 2013-04, new from 2013-04."""
    old_a, old_c, new = FAILS_KEYS[family]
    pd_ = pd.read_parquet(PD_PATH, columns=["asof_date", "keyid", "value_usd_mn", "available_at"])
    pd_ = pd_.loc[pd_["keyid"].isin([old_a, old_c, new])]
    pd_ = pd_.loc[pd_["asof_date"] < pd.Timestamp(SEAL, tz="UTC")]
    guard(f"fr2004:{family}", pd_["asof_date"])
    piv = pd_.pivot_table(
        index="asof_date", columns="keyid", values="value_usd_mn", aggfunc="first", dropna=False
    ).sort_index()
    avail = pd_.groupby("asof_date")["available_at"].max().sort_index()
    asof = piv.index.tz_convert(None).date
    is_new = np.array([d >= NEW_SERIES_FROM for d in asof])
    level = np.where(is_new, piv[new].to_numpy(float), piv[old_a].to_numpy(float))
    old = piv.loc[~is_new, [old_a, old_c]]
    chk = (old[old_c] - old[old_a].diff()).to_numpy()
    chk = chk[np.isfinite(chk)]
    out = pd.DataFrame(
        {
            "asof": asof,
            "level": level,
            "new": is_new,
            "available_at": avail.reindex(piv.index).to_numpy(),
        }
    )
    out = out.loc[np.isfinite(out["level"]) & (out["level"] > 0)].reset_index(drop=True)
    out.attrs["old_change_matches_diff_share"] = float(np.mean(np.abs(chk) < 0.5))
    out.attrs["old_change_mismatch_weeks"] = int(np.sum(np.abs(chk) >= 0.5))
    return out


def fails_z(level: FloatArray, is_new: BoolArray, n: int = Z_WEEKS) -> tuple[FloatArray, BoolArray]:
    """Fails z: log fails vs the previous n weeks (spliced) and the 'spliced window' flag."""
    lg = np.log(level)
    z = np.full(len(lg), np.nan)
    spliced = np.zeros(len(lg), dtype=bool)
    first_new = int(np.argmax(is_new)) if is_new.any() else len(lg)
    for i in range(n, len(lg)):
        w = lg[i - n : i]
        sd = float(np.std(w, ddof=1))
        if sd > 0:
            z[i] = (lg[i] - float(np.mean(w))) / sd
        spliced[i] = bool(is_new[i] and i - n < first_new)
    return z, spliced


def signal_at(fails: pd.DataFrame, z: FloatArray, cutoff: pd.Timestamp) -> tuple[float, int]:
    """Signal z of the latest week with available_at < cutoff (NaN, -1 if none)."""
    av = pd.DatetimeIndex(fails["available_at"]).as_unit("ns")
    if not av.is_monotonic_increasing:
        msg = "available_at must be increasing"
        raise ValueError(msg)
    k = int(np.searchsorted(av.asi8, cutoff.as_unit("ns").value, side="left")) - 1
    if k < 0:
        return float("nan"), -1
    return float(z[k]), k


@dataclass(frozen=True, slots=True, kw_only=True)
class CashBook:
    """Daily book of one FAILS arm."""

    gross: FloatArray
    cost: FloatArray
    fee: FloatArray
    held: BoolArray
    rebalance_days: list[int]
    roll_days: list[int]
    w_at_rebalance: list[float]


def spread_returns(panel: Any, tenor: int) -> FloatArray:
    """Daily P&L of +1 OTR -1 first off-the-run (legs as of the previous session)."""
    otr, off = panel.slot[f"OTR{tenor}"], panel.slot[f"OFF{tenor}"]
    n = panel.r.shape[1]
    out = np.full(n, np.nan)
    for i in range(1, n):
        a, b = otr[i - 1], off[i - 1]
        if a < 0 or b < 0:
            continue
        if not (
            panel.has[a, i - 1] and panel.has[b, i - 1] and panel.has[a, i] and panel.has[b, i]
        ):
            continue
        ra, rb = panel.r[a, i], panel.r[b, i]
        if np.isfinite(ra) and np.isfinite(rb):
            out[i] = ra - rb
    return out


def run_cash_book(
    panel: Any,
    days: Sequence[date],
    tenors: Sequence[int],
    targets: Mapping[int, float],
    *,
    event_mode: bool = False,
    start: date,
    spread_r: Mapping[int, FloatArray],
) -> CashBook:
    """Simulate the weekly-rebalanced basket (rulings F4-F9).

    ``targets``: decision session index -> target w (NaN = no signal; treated as 0). In event
    mode a target of -1 opens a 20-session position when flat.
    """
    n = len(days)
    m = panel.r.shape[0]
    units = np.zeros(m)  # held at the end of the previous session
    gross = np.zeros(n)
    cost = np.zeros(n)
    fee = np.zeros(n)
    held = np.zeros(n, dtype=bool)
    w_held = 0.0
    weights: dict[int, float] = {}
    legs: dict[int, tuple[int, int]] = {}
    exit_at = -1
    rebal: list[int] = []
    rolls: list[int] = []
    w_list: list[float] = []

    def leg_units(
        w: float, wts: Mapping[int, float], lg: Mapping[int, tuple[int, int]]
    ) -> FloatArray:
        u = np.zeros(m)
        for k, (a, b) in lg.items():
            u[a] += w * wts[k]
            u[b] -= w * wts[k]
        return u

    def tradeable(new_u: FloatArray, i: int) -> bool:
        chg = np.flatnonzero(np.abs(new_u - units) > 1e-12)
        return bool(np.all(panel.has[chg, i]) and np.all(np.isfinite(panel.side[chg, i])))

    def trade(new_u: FloatArray, i: int) -> None:
        nonlocal units
        chg = np.abs(new_u - units)
        nz = chg > 1e-12
        cost[i] += float((chg[nz] * panel.side[nz, i]).sum())
        units = new_u

    for i in range(n):
        if units.any():
            r = np.nan_to_num(panel.r[:, i])
            gross[i] = float(units @ r)
            fee[i] = float((np.maximum(-units, 0.0) * panel.fee[:, i]).sum())
            held[i] = True
        if days[i] < start:
            continue
        if event_mode and w_held != 0.0 and i >= exit_at:
            new_u = np.zeros(m)
            if tradeable(new_u, i):
                trade(new_u, i)
                w_held = 0.0
                rebal.append(i)
                w_list.append(0.0)
            continue
        if i not in targets:
            continue
        tgt = targets[i]
        tgt = 0.0 if not math.isfinite(tgt) else tgt
        cur_legs = {
            k: (int(panel.slot[f"OTR{k}"][i]), int(panel.slot[f"OFF{k}"][i])) for k in tenors
        }
        if any(a < 0 or b < 0 for a, b in cur_legs.values()):
            continue
        if event_mode:
            do_rebal = w_held == 0.0 and tgt <= -1.0
        else:
            do_rebal = abs(tgt - w_held) >= W_STEP - 1e-12
        if do_rebal and (tgt == 0.0 and not event_mode):
            new_u = np.zeros(m)
            if tradeable(new_u, i):
                trade(new_u, i)
                w_held = 0.0
                rebal.append(i)
                w_list.append(0.0)
            continue
        if do_rebal:
            new_w = -1.0 if event_mode else tgt
            sd = {}
            for k in tenors:
                hist = spread_r[k][max(0, i - RISK_SESSIONS) : i]
                hist = hist[np.isfinite(hist)]
                sd[k] = float(np.std(hist, ddof=1)) if hist.size >= RISK_MIN else float("nan")
            if not all(math.isfinite(v) and v > 0 for v in sd.values()):
                continue
            inv = {k: 1.0 / v for k, v in sd.items()}
            mean_inv = float(np.mean(list(inv.values())))
            new_wts = {k: v / mean_inv for k, v in inv.items()}
            new_u = leg_units(new_w, new_wts, cur_legs)
            if not tradeable(new_u, i):
                continue
            trade(new_u, i)
            w_held, weights, legs = new_w, new_wts, cur_legs
            rebal.append(i)
            w_list.append(new_w)
            if event_mode:
                exit_at = i + EVENT_HOLD
            continue
        if w_held != 0.0 and cur_legs != legs:
            new_u = leg_units(w_held, weights, cur_legs)
            if tradeable(new_u, i):
                trade(new_u, i)
                legs = cur_legs
                rolls.append(i)
    return CashBook(
        gross=gross,
        cost=cost,
        fee=fee,
        held=held,
        rebalance_days=rebal,
        roll_days=rolls,
        w_at_rebalance=w_list,
    )


def cash_arm(book: CashBook, days: Sequence[date], cash_days: BoolArray) -> Arm:
    """Arm view of a cash book on the master sessions with a cash price."""
    keep = cash_days
    d = tuple(x for x, k in zip(days, keep, strict=True) if k)
    idx = np.flatnonzero(keep)
    pos_map = {i: j for j, i in enumerate(idx)}
    reb = [i for i in book.rebalance_days if i in pos_map]
    return Arm(
        days=d,
        daily_gross=book.gross[keep],
        daily_cost=(book.cost + book.fee)[keep],
        daily_stress_cost=(CASH_COST_STRESS * book.cost + book.fee)[keep],
        trade_day=tuple(days[i] for i in reb),
        trade_pos=np.array(
            [
                w
                for i, w in zip(book.rebalance_days, book.w_at_rebalance, strict=True)
                if i in pos_map
            ]
        ),
        trade_gross=np.zeros(len(reb)),
        trade_net=np.zeros(len(reb)),
        trade_stress_net=np.zeros(len(reb)),
        trade_round_trip=np.zeros(len(reb)),
        continuous=True,
        held_day=book.held[keep],
        extra={
            "roll_trades": {
                w: int(sum(1 for i in book.roll_days if lo <= days[i] <= hi))
                for w, (lo, hi) in WINDOWS_CASH.items()
            },
            "desk_cost_sum_bp": {
                w: fin(float(book.cost[[lo <= x <= hi for x in days]].sum()))
                for w, (lo, hi) in WINDOWS_CASH.items()
            },
            "soma_fee_sum_bp": {
                w: fin(float(book.fee[[lo <= x <= hi for x in days]].sum()))
                for w, (lo, hi) in WINDOWS_CASH.items()
            },
        },
    )


def decision_sessions(days: Sequence[date]) -> list[int]:
    """Index of the last master session of each ISO week."""
    out: list[int] = []
    for i, d in enumerate(days):
        if i + 1 == len(days) or days[i + 1].isocalendar()[:2] != d.isocalendar()[:2]:
            out.append(i)
    return out


def fails(cal: Any) -> tuple[dict[str, Arm], dict[str, Any]]:
    """Every FAILS-1 arm and the audit."""
    days = list(cal.days)
    cdata = J.load_cash(cal)
    panel = cdata.panel
    cash_days = np.array([panel.has[:, i].any() for i in range(len(days))])
    dec = decision_sessions(days)
    start = WINDOWS_CASH["development"][0]
    spread_r = {k: spread_returns(panel, k) for k in (2, 5, 10, 30)}
    series = {fam: load_fails(fam) for fam in FAILS_KEYS}
    zs = {
        fam: fails_z(df["level"].to_numpy(float), df["new"].to_numpy(bool))
        for fam, df in series.items()
    }

    def targets(fam: str, *, drop_spliced: bool = False, event: bool = False) -> dict[int, float]:
        df = series[fam]
        z, spliced = zs[fam]
        out: dict[int, float] = {}
        for i in dec:
            cutoff = pd.Timestamp(datetime.combine(days[i], EOD_CUTOFF), tz=NY).tz_convert(UTC)
            zz, k = signal_at(df, z, cutoff)
            if k < 0 or not math.isfinite(zz):
                out[i] = float("nan")
                continue
            if drop_spliced and spliced[k]:
                out[i] = 0.0
                continue
            if event:
                out[i] = -1.0 if zz >= EVENT_Z else 0.0
            else:
                out[i] = -float(np.clip(zz / 2.0, -1.0, 1.0))
        return out

    specs: dict[str, tuple[tuple[int, ...], dict[int, float], bool]] = {
        "H1": ((2, 5, 10), targets("deliver"), False),
        "S1": ((2, 5, 10), targets("deliver", event=True), True),
        "S2": ((10,), targets("deliver"), False),
        "S3": ((2, 5, 10), targets("receive"), False),
        "S4": ((30,), targets("deliver"), False),
        "S0": ((2, 5, 10), targets("deliver", drop_spliced=True), False),
    }
    arms: dict[str, Arm] = {}
    for name, (tenors, tg, ev) in specs.items():
        book = run_cash_book(panel, days, tenors, tg, event_mode=ev, start=start, spread_r=spread_r)
        arms[name] = cash_arm(book, days, cash_days)
    d_df = series["deliver"]
    z_d, spl = zs["deliver"]
    dev_lo, dev_hi = WINDOWS_CASH["development"]
    in_dev = np.array([dev_lo <= a <= dev_hi for a in d_df["asof"]])
    lags = (
        pd.DatetimeIndex(d_df["available_at"]).tz_convert(NY).tz_localize(None).normalize()
        - pd.DatetimeIndex(pd.to_datetime(d_df["asof"]))
    ).days
    audit = {
        "weeks": {
            "old_2010_to_2013_03": int(((~d_df["new"]) & (d_df["asof"] >= date(2010, 1, 1))).sum()),
            "new_2013_04_to_2018": int((d_df["new"] & (d_df["asof"] <= dev_hi)).sum()),
            "new_2019_2024": int((d_df["asof"] > dev_hi).sum()),
        },
        "old_change_mismatch_weeks": {
            fam: df.attrs["old_change_mismatch_weeks"] for fam, df in series.items()
        },
        "old_change_equals_diff_share": {
            fam: fin(df.attrs["old_change_matches_diff_share"]) for fam, df in series.items()
        },
        "publication_lag_days": {
            "min": int(lags.min()),
            "median": float(np.median(lags)),
            "max": int(lags.max()),
        },
        "dev_weeks_z_ge_1_5": int(np.nansum(z_d[in_dev] >= EVENT_Z)),
        "dev_weeks_z_ge_2": int(np.nansum(z_d[in_dev] >= 2.0)),
        "spliced_weeks": int(spl.sum()),
        "decision_sessions": len(dec),
        "cash": cdata.audit,
    }
    return arms, audit


# ------------------------------------------------------------------ CLOCKWF-1 and output


def clockwf1_book(inp: Any) -> tuple[pd.Series, dict[str, Any]]:
    """CLOCKWF-1's 2019-2024 full daily book (frozen machine) indexed by master session."""
    cal = inp.cal
    wf = F.run_machine(
        inp.clocks,
        inp.bases,
        cal,
        slots=inp.slots,
        years=list(CLOCKWF_YEARS),
        lag=F.PRIMARY_LAG,
        footprints=inp.footprints,
        books={"full": frozenset()},
    )
    x = wf.net["full"]
    m = np.isin(cal.year, list(CLOCKWF_YEARS))
    s = pd.Series(x[m], index=[d for d, k in zip(cal.days, m, strict=True) if k])
    return s, {"sharpe_2019_2024": fin(F.sharpe(x[m])), "sessions": int(m.sum())}


def corr_with(arm: Arm, wf: pd.Series) -> float:
    """Daily Pearson correlation of the arm's net with CLOCKWF-1 on the master sessions."""
    a = pd.Series(arm.daily_net, index=list(arm.days)).groupby(level=0).sum()
    a = a.reindex(wf.index).fillna(0.0)
    return corr(a.to_numpy(float), wf.to_numpy(float))


def card_report(
    card: str, arms: Mapping[str, Arm], windows: Mapping[str, tuple[date, date]], wf: pd.Series
) -> dict[str, Any]:
    """Windows, gates, Holm and CLOCKWF-1 correlation of every arm of a card."""
    dev_lo, dev_hi = windows["development"]
    dev_years = (dev_hi - dev_lo).days / 365.25
    out: dict[str, Any] = {}
    ps: dict[str, float] = {}
    for name, arm in arms.items():
        stats = {w: window_stats(arm, lo, hi) for w, (lo, hi) in windows.items()}
        subs = subperiod_stats(arm, dev_lo, dev_hi)
        c = corr_with(arm, wf)
        out[name] = {
            "candidate_id": f"{card}/{name}/{VARIANT}",
            "windows": stats,
            "subperiods": subs,
            "l0": l0_gate(arm, stats, subs, dev_years),
            "admission": admission(stats, c),
            "corr_clockwf1_2019_2024": fin(c),
            "extra": arm.extra or {},
        }
        t = stats["development"]["daily_net_floored_t"]
        ps[name] = p_two(t if t is not None else float("nan"))
    adj = holm(ps)
    for name in arms:
        out[name]["holm_p_dev"] = fin(adj[name])
        out[name]["raw_p_dev"] = fin(ps[name])
    return out


METRICS: Final[tuple[tuple[str, str], ...]] = (
    ("trades", "count"),
    ("gross_bp_per_trade", "bp"),
    ("net_bp_per_trade", "bp"),
    ("stress_net_bp_per_trade", "bp"),
    ("gross_over_round_trip", "ratio"),
    ("daily_net_floored_t", "t"),
    ("stress_daily_floored_t", "t"),
    ("net_sum_bp", "bp"),
    ("daily_net_mean_bp", "bp"),
)


def trial_rows(res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """One row per (arm, sample, metric); status ok only with finite values."""
    rows: list[dict[str, Any]] = []
    for card, cost_id in (("SPTONE-1", "desk-v1"), ("FAILS-1", "desk-v1")):
        for arm, rep in res["cards"][card].items():
            cid = rep["candidate_id"]
            arm_cost = "tick-v1" if (card == "SPTONE-1" and arm == "S2") else cost_id
            for sample, st in rep["windows"].items():
                n_obs = int(st["trades"])
                metrics = [(k, st.get(k), u) for k, u in METRICS]
                if sample == "development":
                    metrics += [
                        ("l0_pass", float(rep["l0"]["pass"]), "bool"),
                        ("holm_p", rep["holm_p_dev"], "p"),
                    ]
                if sample == "validation":
                    metrics += [
                        ("corr_clockwf1_daily_2019_2024", rep["corr_clockwf1_2019_2024"], "ratio"),
                        ("batch16_admission", float(rep["admission"]["batch16_admission"]), "bool"),
                    ]
                if sample == "recent":
                    metrics += [
                        ("recent_net_gt_0", float(rep["admission"]["recent_net_gt_0"]), "bool")
                    ]
                for metric, value, unit in metrics:
                    ok = value is not None and math.isfinite(float(value))
                    rows.append(
                        {
                            "candidate_id": cid,
                            "run_id": RUN_ID,
                            "sample": sample,
                            "metric": metric,
                            "value": round(float(value), 6) if ok else None,
                            "unit": unit,
                            "n_obs": n_obs,
                            "cost_id": arm_cost,
                            "code": code,
                            "status": "ok" if ok else "undefined",
                            "note": f"L0 b46 screen N (Claude), {card} {arm}; see b46n/REPORT.md",
                        }
                    )
    return rows


def run() -> dict[str, Any]:
    """Load everything (sealed), build both cards, write results.json and trials.jsonl."""
    if lexicon_sha256() != LEXICON_SHA256:
        msg = f"lexicon changed: {lexicon_sha256()}"
        raise RuntimeError(msg)
    if file_sha256(J_PATH) != J_SHA256:
        msg = f"b45j changed: {file_sha256(J_PATH)}"
        raise RuntimeError(msg)
    inp = F.load_inputs(F.make_config(CLOCKWF_YEARS, post_pass=False))
    wf, wf_info = clockwf1_book(inp)
    tape, front, zf_sessions = load_zf()
    sp_arms, sp_audit = sptone(tape, front, zf_sessions)
    fa_arms, fa_audit = fails(inp.cal)
    seal = {
        **LOADED,
        **{f"b45j:{k}": v for k, v in J.LOADED.items()},
        **{f"frozen:{k}": v for k, v in F.LOADED.items()},
    }
    max_latest = max(seal.values())
    if max_latest >= SEAL.isoformat():
        msg = f"seal breached: {max_latest}"
        raise SealError(msg)
    res: dict[str, Any] = {
        "run_id": RUN_ID,
        "code_sha256": file_sha256(Path(__file__)),
        "b45j_sha256": J_SHA256,
        "lexicon_sha256": LEXICON_SHA256,
        "rulings": list(RULINGS),
        "seal": {
            "latest_date_loaded": seal,
            "max_latest": max_latest,
            "first_unreadable": SEAL.isoformat(),
        },
        "clockwf1": wf_info,
        "audit": {"SPTONE-1": sp_audit, "FAILS-1": fa_audit},
        "cards": {
            "SPTONE-1": card_report("SPTONE-1", sp_arms, WINDOWS_FUT, wf),
            "FAILS-1": card_report("FAILS-1", fa_arms, WINDOWS_CASH, wf),
        },
    }
    (HERE / "results.json").write_text(json.dumps(res, indent=1, default=str) + "\n")
    rows = trial_rows(res, res["code_sha256"])
    (HERE / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    return res


def main() -> int:
    """Run and print the headline per arm."""
    res = run()
    for card, arms in res["cards"].items():
        for arm, rep in arms.items():
            line = {
                w: (
                    st["trades"],
                    st["gross_bp_per_trade"],
                    st["net_bp_per_trade"],
                    st["daily_net_floored_t"],
                )
                for w, st in rep["windows"].items()
            }
            print(card, arm, line, "L0", rep["l0"]["pass"], "corr", rep["corr_clockwf1_2019_2024"])
    print("seal max", res["seal"]["max_latest"])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
