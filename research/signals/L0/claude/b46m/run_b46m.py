# ruff: noqa: PLR0911, PLR0912, PLR0915, PLR0917
"""SPTONE-1 and FAILS-1 (L0 batch 46, screen M): Claude, run ``claude-r0-20261209``.

Binding text: ``research/signals/L0/batch_2026-12-09_b46_data.md`` (pre-registration, pass rules),
its common rules ``research/signals/L0/batch_2026-12-08_b31_clocks.md`` ("Common rules") and the
"Card 2 · SPTONE-1" and "Card 3 · FAILS-1" sections of
``research/ideas/round46_2026-12-09/SCOUT_DATA.md``. Every data ruling and public-time assumption
is in ``RULINGS`` below and in ``REPORT.md`` (written before any return was computed).

- SPTONE-1 (futures): the tone of the full Board speech text, scored with a frozen two-list
  hawk/dove lexicon (``LEXICON``; sha256 asserted, no LLM), standardised against the speaker's
  own history; ZF short after a hawkish item, long after a dovish one, from P(S+16m) to the next
  session's 15:00 mark.
- FAILS-1 (cash): weekly FR 2004 Treasury fails to deliver (public with a 9-day lag) -> a
  continuous position in the on-the-run minus first off-the-run spreads of the 2-, 5- and 10-year
  notes on FedInvest end-of-day prices (carry, GC financing, SOMA fee on shorts).

Run from the repository root::

    uv run --locked python research/signals/L0/claude/b46m/run_b46m.py           # full run
    uv run --locked python research/signals/L0/claude/b46m/run_b46m.py --signals # no prices

Nothing dated 2025-01-01 or later is read: every input is cut at read time and passes ``guard``;
the run fails if any loaded date is later. Outputs are aggregates only (no price level, no cost
parameter): ``results.json`` and ``trials.jsonl`` in this folder.
"""

import argparse
import csv
import hashlib
import importlib.util
import itertools
import json
import math
import re
import sys
import tempfile
import time
from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path
from statistics import NormalDist
from types import ModuleType
from typing import Any, Final
from zoneinfo import ZoneInfo

import duckdb
import numpy as np
import numpy.typing as npt
import pandas as pd
import pyarrow.parquet as pq
from bs4 import BeautifulSoup

from ustalpha.book import ledger
from ustalpha.cashrv import financing, windows
from ustalpha.cashrv.pnl import _cash_marks
from ustalpha.config import DATA_DIR, REPO_ROOT
from ustalpha.data import cash, funding, store
from ustalpha.data.gsw import GSW_PATH, load_gsw_curve
from ustalpha.data.stir_strip import read_stir_strip
from ustalpha.eval import desk_cost
from ustalpha.screen import marks as smarks

type FloatArray = npt.NDArray[np.float64]
type IntArray = npt.NDArray[np.int64]
type BoolArray = npt.NDArray[np.bool_]

NY: Final = ZoneInfo("America/New_York")
OUT: Final = Path(__file__).resolve().parent
BUILD: Final = "b46m"
RUN_ID: Final = "claude-r0-20261209"
COST_ID: Final = "desk-v1"
COST_ID_STIR: Final = "tick-v1"
SEAL: Final = date(2025, 1, 1)
LAST_READABLE: Final = date(2024, 12, 31)
DECISION_K: Final = desk_cost.DECISION_K  # USD 3k DV01 per order
NOTE: Final = "L0 batch 46 screen M (Claude); rulings in L0/claude/b46m/REPORT.md"

FUT_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2010, 6, 7), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
CASH_WINDOWS: Final[dict[str, tuple[date, date]]] = {
    "development": (date(2011, 7, 1), date(2018, 12, 31)),
    "validation": (date(2019, 1, 1), date(2022, 12, 31)),
    "recent": (date(2023, 1, 1), date(2024, 12, 31)),
}
SUBPERIODS: Final[dict[str, tuple[date, date]]] = {
    "2010-12": (date(2010, 6, 7), date(2012, 12, 31)),
    "2013-15": (date(2013, 1, 1), date(2015, 12, 31)),
    "2016-18": (date(2016, 1, 1), date(2018, 12, 31)),
}
T_GATE: Final = 2.0
ADMIT_T: Final = 1.0
GROSS_MULTIPLE: Final = 3.0
UNDERPOWERED_N: Final = 100
ADMIT_DEV_SHARE: Final = 0.40
ADMIT_VAL_SHARE: Final = 0.60
ADMIT_CORR: Final = 0.30
BEST_N: Final = 5
DAYS_PER_YEAR: Final = 252

LOADED: dict[str, str] = {}  # input name -> latest date loaded (seal evidence)


class SealError(ValueError):
    """An input row is dated 2025-01-01 or later."""


def guard(name: str, days: Any) -> None:
    """Record the latest date of an input; raise if it is in the sealed holdout."""
    s = pd.Series(days).dropna()
    if s.empty:
        LOADED.setdefault(name, "none")
        return
    v = s.iloc[0]
    if isinstance(v, pd.Timestamp | datetime):
        idx = pd.DatetimeIndex(s)
        if idx.tz is not None:
            idx = idx.tz_convert(NY)
        top = max(idx).date()
    elif isinstance(v, date):
        top = max(s)
    else:
        top = max(pd.to_datetime(s.astype(str)).dt.date)
    if top >= SEAL:
        msg = f"{name}: a row dated {top} is in the sealed holdout"
        raise SealError(msg)
    LOADED[name] = top.isoformat()


RULINGS: Final[dict[str, tuple[str, ...]]] = {
    "common": (
        "C1 Seal. Nothing dated 2025-01-01 or later is read. Parquet inputs are filtered on their "
        "date (and hive year) at read time; the speech CSV, the GSW curve CSV and the release "
        "calendars are streamed row by row and rows dated 2025 or later are discarded before "
        "they enter any frame; no speech text of 2025 or later is opened. Every input passes "
        "guard(); results.json records the latest date loaded per input and a test asserts it "
        "is before 2025-01-01.",
        "C2 Windows (batch 46 table). SPTONE-1: development 2010-06-07..2018-12-31, validation "
        "2019-2022, recent 2023-2024 (by speech date). FAILS-1: development 2011-07-01..2018-12-31 "
        "(FedInvest history starts 2011-07-01), validation 2019-2022, recent 2023-2024. Each "
        "window is simulated on its own from flat to flat and all three are reported apart.",
        "C3 Costs. desk-v1 at USD 3k DV01 per order through ustalpha.eval.desk_cost (futures at "
        "the root, cash at the remaining-maturity bucket UST2YR..UST30YR), tick-v1 for the "
        "SR3/ED pack (ustalpha.screen.marks.stir_order_cost_bp), never written. Stress: futures "
        "arms one tick per side plus USD 1.25 per contract per side instead of desk-v1 (ZF tick "
        "1/128 point; packs: one extra tick per side on top of tick-v1); cash arms 2x every "
        "order cost (same holdings; the SOMA fee is carry and is not doubled).",
        "C4 Statistics. Daily net series on the window's sessions (zero when flat). Floored t = "
        "mean / max(iid SE, Newey-West lag 10 SE, Newey-West lag 21 SE) of the daily net. Trades: "
        "SPTONE-1 = one per traded item; FAILS-1 = a maximal run of sessions with a nonzero "
        "position of one sign (a rebalance or an on-the-run switch stays in the trade). Gross per "
        "trade excludes all costs; net = gross - order costs - SOMA fee. G/RT = mean gross per "
        "trade / mean order cost per trade (all orders of the trade: entry, exit, rebalances, "
        "switches, rolls); for a one-order-in one-order-out trade it is gross over round trip.",
        "C5 L0 gates (development; PROCESS section 1 as batch 31): floored t >= 2.0; net > 0 in 2 "
        "of 3 sub-periods (2010-06-07..2012 (cash: 2011-07-01..2012), 2013-15, 2016-18); G/RT >= "
        "3; validation MDE per trade = 2.0 x sd(net per trade) / sqrt(4 x development trades a "
        "year) <= development mean net per trade; under 100 development trades the arm is "
        "underpowered and cannot pass (batch 31).",
        "C6 Book admission (batch 16 + batch 31): mean daily net > 0 in development and in "
        "validation; development floored t >= 1.0; mean daily net without the five best days > 0 "
        "in each of the two windows; the largest calendar year <= 40% of development net and <= "
        "60% of validation net (ustalpha.book.ledger.year_share); daily correlation with the "
        "EOM-1 proxy < 0.3 on the pooled development and validation sessions both series hold; "
        "and recent mean daily net > 0. Only H1 can be admitted; secondaries are reported.",
        "C7 EOM-1 proxy. Long ZN from the 15:00 mark of E-3 to the 15:00 mark of E (E = last ZN "
        "marked session of the calendar month), booked as daily 15:00-to-15:00 held-contract "
        "returns on E-2, E-1 and E; zero elsewhere; no cost.",
        "C8 Holm. Within each card over H1 and its secondaries (SPTONE-1: H1, S1-S5; FAILS-1: H1, "
        "S0-S4), per window, two-sided normal p of the floored t. Information only.",
        "C9 CLOCKWF-1. Its 2019-2024 daily book is recomputed with the frozen script "
        "research/signals/L0/claude/b42_recon/clockwf1_frozen.py (sha256 asserted; load_inputs, "
        "run_machine; test years 2019-2024, primary lag, OPS-1 footprint). Correlation = Pearson "
        "of the two daily nets on 2019-2024 sessions both calendars hold.",
        "C10 Public times. FR 2004: the file's available_at (Thursday 16:15 New York of the "
        "following week, 8.8-9.9 days after the Wednesday as-of date; Friday after a holiday). "
        "Speech text: public at S, the release time on the item's cover (time_source = pdf). "
        "Futures minute bars: a bar is known at its close. FedInvest eod: about 15:30 New York "
        "(cash library mark check). GSW curve for futures DV01: the last row strictly before "
        "the session (library). SOMA lending fees: operations published by 13:00 New York.",
    ),
    "SPTONE-1": (
        "T1 Items scored. Every Board item (speech or testimony) dated before 2025 by the Chair, a "
        "Vice Chair, a Governor or the Vice Chair for Supervision with a text page on disk "
        "(staff excluded, as the card). They are ordered by release time (ts_utc, then url).",
        "T2 Text. The article body of the item's page (div col-xs-12 col-sm-8 col-md-8 inside "
        "id=article): its <p> paragraphs in order, stopping at a paragraph or heading reading "
        "References, Footnotes or Notes, skipping footnote paragraphs (those containing 'Return "
        "to text'). No PDF fallback is needed: every 2010-2024 item has a page; an item whose body "
        "has under 200 characters is listed and not scored.",
        "T3 Lexicon (frozen; LEXICON in the code and REPORT.md; sha256 asserted). Neither "
        "candidate list named by the card (Gardner-Scotti-Vega 2022; Apel and Blix Grimaldi "
        "2012) is on disk and there is no network for this screen, so the list is this build's "
        "own, written in the Apel-Blix Grimaldi noun-modifier style before any price was loaded: "
        "(a) policy phrases (hawk / dove) counted directly, longest match first, non-overlapping; "
        "(b) after removing (a), a direction modifier (up / down) within 4 tokens of an economic "
        "noun (rise is hawkish: inflation, prices, wages, growth, activity, employment, labor "
        "market, ...; rise is dovish: unemployment, slack, ...) counts once per noun occurrence "
        "with the nearest modifier (ties: the preceding one). Hawk = up x hawkish noun or down x "
        "dovish noun; dove = the reverse. Negation is not handled.",
        "T4 Tone. Sentences are split at . ! ? followed by space and an upper-case letter, digit, "
        "quote or bracket, and at paragraph ends. Only sentences containing an anchor word "
        "(inflation, rate, rates, policy, accommodation, tightening, labor market, employment; "
        "whole words, case-insensitive, hyphens read as spaces) are counted. T = (H - D) / (H + D "
        "+ 1); an item with no anchor sentence has T = 0.",
        "T5 Novelty. History = scored items released strictly before S. sd = sample sd (ddof 1) "
        "of T over the last 50 history items (all speakers); reference mean = mean T of the "
        "speaker's last 10 history items when the speaker (last name) has at least 5 history "
        "items, else the mean of the last 50 all-speaker items. z = (T - reference) / sd; at "
        "least 20 history items are required (the first items of 2010 have fewer), else no z.",
        "T6 Trade filter (card rule 1 + SPK-1). Roles as T1; not in_blackout; time_source = pdf "
        "(time_usable is True on every row of the file, so it filters nothing; the cover time is "
        "SPK-1's definition of a usable time; feed-only clocks often record the posting time); "
        "08:00 <= S <= 14:45 New York; no 08:30 BLS release (us_bls_0830_2009_2026.csv) or 10:00 "
        "release (us_1000_rule_releases.csv, any status) with its time inside [S-5m, S+16m]; not "
        "pre-recorded; the date is a ZF session with the prices below. |z| >= 1 trades.",
        "T7 Prices. ZF front contract of the session of S (rates_1m panel v2). P(t) = close of the "
        "last one-minute bar of that contract starting strictly before t and at or after t-5m on "
        "the same New York date; missing -> the item is listed, not traded. Entry P(S+16m) (the "
        "bar starting at S+15m, one bar of latency after the S+15 decision; SPK-1). The contract "
        "entered is held to the exit (never rolled): its 15:00 mark on a session = close of its "
        "last bar starting 14:00-14:59 New York (norm ohlcv-1m, same contract). H1 exit = that "
        "mark on the next ZF marked session after the session of S. A missing exit mark: listed, "
        "not traded.",
        "T8 P&L. Position -sign(z) units of USD 3k DV01 (short ZF when hawkish). Yield bp = "
        "position x price change x 100 / dv01_bp, dv01_bp = library synthetic-CTD DV01 "
        "(ustalpha.risk.dv01 via ustalpha.screen.marks, GSW curve cut at 2024-12-31) of the "
        "session at the start of each interval. Booked daily at the 15:00 marks: entry -> mark of "
        "the session of S, then mark to mark (a missing intermediate mark spans). Cost: two "
        "desk-v1 ZF orders (entry booked on the entry session, exit on the exit session). "
        "Reported beside the stress: SPK-1's event-time cost (entry order at 4x).",
        "T9 Secondaries. S1: exit at the 15:00 mark of the fifth ZF marked session after the "
        "session of S. S2: the red pack (quarterly forward positions 5-8, the strip's ranking on "
        "the session of S; GE before 2022-06-06, SR3 from it), entry at each leg's P(S+16m), exit "
        "at each leg's 15:00 mark (last 14:00-14:59 bar) on the next session, equal-weight rate bp "
        "per USD 3k DV01, tick-v1 cost (tick = strip tick of each leg), stress one more tick per "
        "side. S3: H1 trades where the ZF yield move from P(S) to P(S+15m) opposed the tone "
        "(yield fell after a hawkish item or rose after a dovish one) or its absolute size was "
        "below the median absolute move over all earlier H1-eligible items with prices (at least "
        "20 earlier; strictly earlier). S4: role Chair only. S5: kind testimony only.",
    ),
    "FAILS-1": (
        "F1 Series. Fails to deliver, Treasury: PDFASUFDA (level, as-of 2001-07-04..2013-03-27; "
        "PDFASUFDC on file equals its weekly change, checked) then PDFTD-USTET (Treasury "
        "excluding TIPS, 2013-04-03 on). S3 uses fails to receive (PDFASUFRA, PDFTR-USTET). "
        "The only definitional break used is 2013-04 (the keyid changes). The new series' "
        "SBN2015, SBN2022 and SBN2024 flags keep the same keyid and description and are treated "
        "as continuous, as the card's own counts do (405 new-series weeks 2013-04..2020 and 47 "
        "z >= 1.5 weeks 2014-04..2020).",
        "F2 Signal. z of as-of week k = (log fails_k - mean of the 52 previous weekly log values) "
        "/ their sd (ddof 1), the current week excluded. Old-series weeks use old-series "
        "history. New-series week j (0-based) with j < 52 uses the level-spliced history (the "
        "last 52 - j old values followed by the j new ones); from j = 52 only new values. S0 "
        "('drop those weeks'): the position is flat while the latest known week is one of those "
        "52 spliced weeks.",
        "F3 Publication lag. At each decision the latest as-of week with available_at strictly "
        "before 15:00 New York of the decision session is used (a Thursday 16:15 release is "
        "known on Friday; a Friday release after a holiday is not known that Friday). A test "
        "checks the as-of week used is at least 8 days before the decision.",
        "F4 Decision sessions. Weekly: the last FedInvest master session of each calendar week "
        "(normally Friday; Thursday when Friday is not a session). w = -clip(z/2, -1, 1); the "
        "book trades to w at that session's eod only when |w - w_held| >= 0.5 (from flat at the "
        "start of each window).",
        "F5 Position. w units of the basket: for each tenor (H1: 2, 5, 10) long w x USD 3k DV01 of "
        "the on-the-run and short w x USD 3k DV01 of the first off-the-run (DV01-neutral; w < 0 "
        "shorts the on-the-run). Equal risk is read as equal DV01 per pair (the card fixes 3k per "
        "leg). On-the-run identity as of each date: the newest original issue of the term whose "
        "first FedInvest eod price is on or before the session (no when-issued prices on "
        "FedInvest; for every 2011-2024 issue that is its issue date); first off-the-run = the "
        "issue auctioned before it. When the identity changes the legs move at that eod (orders "
        "on every changed CUSIP). Orders are netted per CUSIP.",
        "F6 Marks and carry. Cash library marks (pnl._cash_marks: eod price checked against the "
        "11:15-11:45 survey published by 15:30, within 10 bp). Long P&L of one unit between "
        "consecutive usable marks j -> i of a CUSIP, yield bp: (clean + accrued at T+1 + coupons "
        "paid between the settlement dates - dirty_j - dirty_j x GC financing) / DV01_j; GC = "
        "SOFR from 2018-04-02, EFFR before (cashrv.financing); short legs earn it. SOMA fee on "
        "short legs: the SOMA lending weighted-average fee above 5 bp on nights the CUSIP was "
        "lent in an operation published by 13:00 (cashrv.financing.soma_charges), via dirty_j / "
        "DV01_j. Holdings are constant in DV01 between marks. Specialness beyond the SOMA fee is "
        "not modelled.",
        "F7 Missing marks. An order is executed only on a session where every CUSIP it touches "
        "(held before or after) has a usable mark; otherwise it waits for the next such session "
        "(a later decision replaces it). The P&L of a held CUSIP without a usable mark is booked "
        "at its next usable mark. At the window's last session everything is closed.",
        "F8 Secondaries. S0: H1 flat during the 52 spliced weeks. S1 (event): at a decision with "
        "z >= 1.5 and no open position, w = -1 for 20 master sessions (exit at that eod), no "
        "stacking. S2: 10-year pair only. S3: fails to receive. S4: the 30-year bucket only (the "
        "30-year on-the-run against its first off-the-run).",
    ),
}


# ================================================================== statistics


def nw_se(v: FloatArray, lag: int) -> float:
    """Newey-West (Bartlett) standard error of the mean."""
    n = len(v)
    if n < 2:
        return math.nan
    e = v - v.mean()
    s = float(e @ e) / n
    for k in range(1, min(lag, n - 1) + 1):
        s += 2 * (1 - k / (lag + 1)) * float(e[k:] @ e[:-k]) / n
    return math.sqrt(s / n) if s > 0 else math.nan


def floored_t(x: npt.ArrayLike) -> float:
    """Mean / max(iid SE, NW lag 10 SE, NW lag 21 SE) of a daily series."""
    v = np.asarray(x, dtype=float)
    v = v[np.isfinite(v)]
    if len(v) < 3 or not np.any(v):
        return math.nan
    iid = float(v.std(ddof=1)) / math.sqrt(len(v))
    se = max(iid, nw_se(v, 10), nw_se(v, 21))
    return float(v.mean()) / se if se > 0 else math.nan


def p_two_sided(t: float) -> float:
    """Two-sided normal p of a t statistic."""
    if not math.isfinite(t):
        return math.nan
    return 2.0 * (1.0 - NormalDist().cdf(abs(t)))


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm-adjusted p-values (NaN entries stay NaN and do not count)."""
    items = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(items)
    out = dict.fromkeys(ps, math.nan)
    running = 0.0
    for i, (p, k) in enumerate(items):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def ex_best(v: FloatArray, n: int = BEST_N) -> float:
    """Mean of a daily series without its ``n`` best days."""
    s = np.sort(v[np.isfinite(v)])
    return float(s[:-n].mean()) if len(s) > n else math.nan


def corr(a: pd.Series, b: pd.Series, min_obs: int = 100) -> tuple[float, int]:
    """Pearson correlation on shared index values; NaN under ``min_obs`` or zero variance."""
    j = pd.concat([a.rename("a"), b.rename("b")], axis=1, join="inner").dropna()
    if len(j) < min_obs or j["a"].std() == 0 or j["b"].std() == 0:
        return math.nan, len(j)
    return float(j["a"].corr(j["b"])), len(j)


@dataclass(frozen=True, slots=True, kw_only=True)
class ArmRun:
    """One arm in one window: daily series and the trade list."""

    daily: pd.DataFrame  # index session dates; gross, cost, fee, net, stress_net (+ extra)
    trades: pd.DataFrame  # gross, cost, fee, net, stress_net, entry, exit (+ extra)
    extra: dict[str, Any] = field(default_factory=dict)


def window_stats(run: ArmRun, window: tuple[date, date], *, dev: bool) -> dict[str, Any]:
    """Statistics of one arm in one window (C4, C5)."""
    d, tr = run.daily, run.trades
    net = d["net"].to_numpy(dtype=float)
    n_tr = len(tr)
    years = ((window[1] - window[0]).days + 1) / 365.25
    out: dict[str, Any] = {
        "sessions": len(d),
        "active_sessions": int((d["held"] != 0).sum()) if "held" in d else None,
        "trades": n_tr,
        "trades_per_year": n_tr / years,
        "gross_bp_per_trade": float(tr["gross"].mean()) if n_tr else math.nan,
        "cost_bp_per_trade": float(tr["cost"].mean()) if n_tr else math.nan,
        "fee_bp_per_trade": float(tr["fee"].mean()) if n_tr else math.nan,
        "net_bp_per_trade": float(tr["net"].mean()) if n_tr else math.nan,
        "net_bp_sum": float(net.sum()),
        "mean_daily_net_bp": float(net.mean()) if len(net) else math.nan,
        "mean_daily_gross_bp": float(d["gross"].mean()) if len(d) else math.nan,
        "floored_t": floored_t(net),
        "floored_t_gross": floored_t(d["gross"].to_numpy(dtype=float)),
        "trade_iid_t": (
            float(tr["net"].mean() / (tr["net"].std(ddof=1) / math.sqrt(n_tr)))
            if n_tr > 2 and tr["net"].std(ddof=1) > 0
            else math.nan
        ),
        "sharpe_annual": (
            float(net.mean() / net.std(ddof=1) * math.sqrt(DAYS_PER_YEAR))
            if len(net) > 2 and net.std(ddof=1) > 0
            else math.nan
        ),
        "gross_over_cost": (
            float(tr["gross"].mean() / tr["cost"].mean())
            if n_tr and tr["cost"].mean() > 0
            else math.nan
        ),
        "hit_rate": float((tr["net"] > 0).mean()) if n_tr else math.nan,
        "stress_net_bp_per_trade": float(tr["stress_net"].mean()) if n_tr else math.nan,
        "stress_floored_t": floored_t(d["stress_net"].to_numpy(dtype=float)),
        "stress_mean_daily_net_bp": float(d["stress_net"].mean()) if len(d) else math.nan,
        "long_trades": int((tr["direction"] > 0).sum()) if n_tr else 0,
        "long_net_bp_per_trade": (
            float(tr.loc[tr["direction"] > 0, "net"].mean())
            if n_tr and (tr["direction"] > 0).any()
            else math.nan
        ),
        "short_net_bp_per_trade": (
            float(tr.loc[tr["direction"] < 0, "net"].mean())
            if n_tr and (tr["direction"] < 0).any()
            else math.nan
        ),
        "ex_best5_mean_daily_net_bp": ex_best(net),
        **run.extra,
    }
    if "event4x_net" in tr:
        out["event4x_net_bp_per_trade"] = float(tr["event4x_net"].mean()) if n_tr else math.nan
        out["event4x_floored_t"] = floored_t(d["event4x_net"].to_numpy(dtype=float))
    idx = pd.Index(d.index)
    if dev:
        subs = {k: (max(a, window[0]), b) for k, (a, b) in SUBPERIODS.items() if b >= window[0]}
    else:
        subs = {
            str(y): (date(y, 1, 1), date(y, 12, 31))
            for y in range(window[0].year, window[1].year + 1)
        }
    sub_out = {}
    for k, (a, b) in subs.items():
        m = (idx >= a) & (idx <= b)
        tm = (tr["exit"] >= a) & (tr["exit"] <= b) if n_tr else np.array([], dtype=bool)
        sub_out[k] = {
            "mean_daily_net_bp": float(net[m].mean()) if m.any() else math.nan,
            "net_bp_sum": float(net[m].sum()),
            "trades": int(tm.sum()),
            "net_bp_per_trade": float(tr.loc[tm, "net"].mean()) if tm.any() else math.nan,
        }
    out["subperiods" if dev else "years"] = sub_out
    if dev:
        sd_tr = float(tr["net"].std(ddof=1)) if n_tr > 1 else math.nan
        n_val = n_tr / years * 4.0
        mde = 2.0 * sd_tr / math.sqrt(n_val) if n_val > 0 else math.nan
        signs = [v["net_bp_sum"] > 0 for v in sub_out.values()]
        gates = {
            "floored_t_ge_2": bool(out["floored_t"] >= T_GATE),
            "net_positive_2_of_3_subperiods": sum(signs) >= 2,
            "gross_ge_3x_round_trip": bool(out["gross_over_cost"] >= GROSS_MULTIPLE),
            "validation_mde_le_dev_mean": bool(mde <= out["net_bp_per_trade"]),
            "at_least_100_trades": n_tr >= UNDERPOWERED_N,
        }
        out["validation_mde_bp_per_trade"] = mde
        out["l0_gates"] = gates
        out["l0_pass"] = all(gates.values())
    return out


def admission(
    runs: Mapping[str, ArmRun], eom: pd.Series, windows_: Mapping[str, tuple[date, date]]
) -> dict[str, Any]:
    """Batch 16 + batch 31 book admission of one arm (C6)."""
    dn = runs["development"].daily["net"].astype(float)
    vn = runs["validation"].daily["net"].astype(float)
    rn = runs["recent"].daily["net"].astype(float)
    dev_share, dev_year = ledger.year_share(dn)
    val_share, val_year = ledger.year_share(vn)
    pooled = pd.concat([dn, vn])
    c, n_c = corr(pooled, eom)
    dev_t = floored_t(dn.to_numpy(dtype=float))
    checks = {
        "dev_mean_net_gt_0": (float(dn.mean()), float(dn.mean()) > 0),
        "val_mean_net_gt_0": (float(vn.mean()), float(vn.mean()) > 0),
        "dev_floored_t_ge_1": (dev_t, dev_t >= ADMIT_T),
        "dev_ex_best5_gt_0": (ex_best(dn.to_numpy()), ex_best(dn.to_numpy()) > 0),
        "val_ex_best5_gt_0": (ex_best(vn.to_numpy()), ex_best(vn.to_numpy()) > 0),
        "dev_year_share_le_40pct": (dev_share, dev_share <= ADMIT_DEV_SHARE),
        "val_year_share_le_60pct": (val_share, val_share <= ADMIT_VAL_SHARE),
        "corr_eom1_proxy_lt_0.3": (c, c < ADMIT_CORR),
        "recent_mean_net_gt_0": (float(rn.mean()), float(rn.mean()) > 0),
    }
    return {
        "checks": {k: {"value": v, "pass": bool(ok)} for k, (v, ok) in checks.items()},
        "dev_top_year": dev_year,
        "val_top_year": val_year,
        "corr_sessions": n_c,
        "book_candidate": all(ok for _, ok in checks.values()),
        "windows": {k: [a.isoformat(), b.isoformat()] for k, (a, b) in windows_.items()},
    }


# ================================================================== shared market data


def sealed_gsw() -> pd.DataFrame:
    """The GSW curve rows dated before 2025-01-01 (the CSV is streamed and cut)."""
    lines: list[str] = []
    with GSW_PATH.open(encoding="utf-8-sig", newline="") as src:
        in_data = False
        for line in src:
            if not in_data:
                lines.append(line)
                if line.split(",", 1)[0].strip().upper() == "DATE":
                    in_data = True
                continue
            head = line.split(",", 1)[0].strip()
            if not head:
                continue
            if date.fromisoformat(head) >= SEAL:
                break
            lines.append(line)
    with tempfile.TemporaryDirectory() as tmp:
        p = Path(tmp) / "gsw_sealed.csv"
        p.write_text("".join(lines), encoding="utf-8")
        g = load_gsw_curve(p)
    guard("gsw_curve", g["date"])
    return g


_GSW_CACHE: list[pd.DataFrame] = []


def install_sealed_gsw() -> None:
    """Route the screen library's DV01 conversions through the sealed GSW curve."""
    if not _GSW_CACHE:
        _GSW_CACHE.append(sealed_gsw())
    g = _GSW_CACHE[0]
    smarks._gsw = lambda: g  # DV01 from the sealed curve only (C1)
    smarks._treasury_root.cache_clear()


def futures_marks(root: str) -> pd.DataFrame:
    """15:00 marks of one Treasury root 2010-2024 (library; sealed by the recent window)."""
    install_sealed_gsw()
    m = smarks.treasury_marks([root], date(2010, 1, 1), LAST_READABLE, sample="recent")
    guard(f"futures_marks:{root}", m["session_date"])
    return m.reset_index(drop=True)


_ALL_MARKS_SQL: Final = """
SELECT session_date, instrument_id, arg_max(close, ts_event) AS px
FROM read_parquet($path, hive_partitioning = true)
WHERE year BETWEEN $y0 AND $y1 AND session_date BETWEEN $d0 AND $d1
    AND hour(timezone('America/New_York', ts_event)) = 14
    AND CAST(timezone('America/New_York', ts_event) AS DATE) = session_date
    AND list_contains($ids, instrument_id)
GROUP BY session_date, instrument_id
"""

_BARS_SQL: Final = """
SELECT b.session_date, b.instrument_id, epoch_ns(b.{ts}) AS ts_ns, b.close
FROM read_parquet($path, hive_partitioning = true) b
WHERE b.year BETWEEN $y0 AND $y1 AND b.session_date BETWEEN $d0 AND $d1
    AND list_contains($days, b.session_date)
    AND list_contains($ids, b.instrument_id)
    AND hour(timezone('America/New_York', b.{ts})) BETWEEN 7 AND 15
    AND CAST(timezone('America/New_York', b.{ts}) AS DATE) = b.session_date
ORDER BY b.instrument_id, b.{ts}
"""


def contract_marks(root: str, ids: Sequence[int]) -> dict[tuple[date, int], float]:
    """15:00 mark of every listed contract on every session (last 14:00-14:59 bar, norm 1m)."""
    path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}" / "**" / "*.parquet"
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        df = con.execute(
            _ALL_MARKS_SQL,
            {
                "path": str(path),
                "y0": 2010,
                "y1": LAST_READABLE.year,
                "d0": date(2010, 1, 1),
                "d1": LAST_READABLE,
                "ids": [int(i) for i in ids],
            },
        ).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    guard(f"contract_marks:{root}", df["session_date"])
    return {
        (d, int(i)): float(p)
        for d, i, p in zip(df["session_date"], df["instrument_id"], df["px"], strict=True)
    }


def intraday_bars(
    path: Path, ts_col: str, days: Sequence[date], ids: Sequence[int]
) -> dict[tuple[date, int], tuple[IntArray, FloatArray]]:
    """07:00-15:59 New York one-minute bars (start ns, close) per (session, instrument)."""
    if not days:
        return {}
    with duckdb.connect() as con:
        con.execute("SET TimeZone = 'UTC'")
        df = con.execute(
            _BARS_SQL.format(ts=ts_col),
            {
                "path": str(path / "**" / "*.parquet"),
                "y0": 2010,
                "y1": LAST_READABLE.year,
                "d0": min(days),
                "d1": min(max(days), LAST_READABLE),
                "days": sorted(set(days)),
                "ids": [int(i) for i in ids],
            },
        ).df()
    df["session_date"] = pd.to_datetime(df["session_date"]).dt.date
    guard(f"intraday:{path.name}", df["session_date"])
    out: dict[tuple[date, int], tuple[IntArray, FloatArray]] = {}
    for (d, i), g in df.groupby(["session_date", "instrument_id"], sort=False):
        out[(d, int(i))] = (
            g["ts_ns"].to_numpy(dtype=np.int64),
            g["close"].to_numpy(dtype=float),
        )
    return out


def price_before(bars: tuple[IntArray, FloatArray] | None, t_ns: int) -> float:
    """Close of the last bar starting strictly before t and at or after t - 5 minutes."""
    if bars is None:
        return math.nan
    ts, px = bars
    k = int(np.searchsorted(ts, t_ns, side="left")) - 1
    if k < 0 or ts[k] < t_ns - 300 * 1_000_000_000:
        return math.nan
    return float(px[k])


def eom_proxy(zn: pd.DataFrame) -> pd.Series:
    """EOM-1 proxy daily series on ZN marked sessions (C7)."""
    days = list(zn["session_date"])
    r = zn["long_ret_bp"].to_numpy(dtype=float)
    month = np.array([d.year * 12 + d.month for d in days])
    last = np.r_[month[1:] != month[:-1], True]
    out = np.zeros(len(days))
    for e in np.flatnonzero(last):
        for k in (e - 2, e - 1, e):
            if k >= 1 and np.isfinite(r[k]):
                out[k] = r[k]
    return pd.Series(out, index=pd.Index(days))


# ================================================================== SPTONE-1: text and lexicon

ROLES: Final = ("Chair", "Vice Chair", "Vice Chair for Supervision", "Governor")
SPEECH_CSV: Final = DATA_DIR / "speeches" / "fed_board_speeches.csv"
PAGES: Final = DATA_DIR / "speeches" / "raw" / "pages"
MIN_TEXT: Final = 200
HIST_MIN: Final = 20
HIST_ALL: Final = 50
HIST_SPK: Final = 10
SPK_MIN: Final = 5
Z_TRADE: Final = 1.0
S_FIRST: Final = 8 * 60
S_LAST: Final = 14 * 60 + 45
PAIR_WINDOW: Final = 4

LEXICON: Final[dict[str, tuple[str, ...]]] = {
    "anchor": (
        "inflation",
        "rate",
        "rates",
        "policy",
        "accommodation",
        "tightening",
        "labor market",
        "employment",
    ),
    "hawk_phrases": (
        "raise rates",
        "raising rates",
        "raise interest rates",
        "raising interest rates",
        "raise the federal funds rate",
        "raising the federal funds rate",
        "raise the target range",
        "raising the target range",
        "increase in the federal funds rate",
        "increases in the federal funds rate",
        "increase the federal funds rate",
        "increasing the federal funds rate",
        "rate increase",
        "rate increases",
        "rate hike",
        "rate hikes",
        "policy tightening",
        "monetary tightening",
        "tightening of policy",
        "tightening of monetary policy",
        "tighten policy",
        "tighter policy",
        "tighter monetary policy",
        "firming of policy",
        "remove accommodation",
        "removing accommodation",
        "removal of accommodation",
        "removal of policy accommodation",
        "withdraw accommodation",
        "withdrawing accommodation",
        "withdrawal of accommodation",
        "withdrawal of policy accommodation",
        "reduce accommodation",
        "reducing accommodation",
        "reduction in accommodation",
        "less accommodative",
        "normalization of policy",
        "normalization of monetary policy",
        "policy normalization",
        "normalize policy",
        "normalizing policy",
        "reduce the balance sheet",
        "reducing the balance sheet",
        "shrink the balance sheet",
        "shrinking the balance sheet",
        "balance sheet runoff",
        "taper",
        "tapering",
        "reduce the pace of purchases",
        "reduce the pace of asset purchases",
        "slow the pace of purchases",
        "restrictive",
        "sufficiently restrictive",
        "overheating",
        "overheat",
        "inflation pressures",
        "inflationary pressures",
        "upside risks to inflation",
        "de-anchoring",
    ),
    "dove_phrases": (
        "accommodative",
        "highly accommodative",
        "accommodative policy",
        "additional accommodation",
        "further accommodation",
        "continued accommodation",
        "maintain accommodation",
        "substantial accommodation",
        "lower rates",
        "lower interest rates",
        "cut rates",
        "cutting rates",
        "rate cut",
        "rate cuts",
        "lower the federal funds rate",
        "lowering the federal funds rate",
        "reduce the federal funds rate",
        "reductions in the federal funds rate",
        "lower the target range",
        "lowering the target range",
        "easing",
        "ease policy",
        "policy easing",
        "monetary easing",
        "additional asset purchases",
        "further asset purchases",
        "expand asset purchases",
        "expanding asset purchases",
        "large-scale asset purchases",
        "patient",
        "patience",
        "exceptionally low",
        "extended period",
        "lower for longer",
        "low for long",
        "stimulus",
        "stimulate",
        "support the recovery",
        "headwinds",
        "downside risks",
        "disinflation",
        "deflation",
        "deflationary",
        "considerable slack",
        "shortfall",
        "shortfalls",
    ),
    "nouns_rise_hawkish": (
        "inflation",
        "inflation expectations",
        "core inflation",
        "prices",
        "price pressures",
        "wages",
        "wage growth",
        "labor costs",
        "growth",
        "economic growth",
        "economy",
        "economic activity",
        "activity",
        "spending",
        "consumer spending",
        "demand",
        "employment",
        "job gains",
        "payrolls",
        "hiring",
        "labor market",
        "labor markets",
        "resource utilization",
        "output",
    ),
    "nouns_rise_dovish": (
        "unemployment",
        "unemployment rate",
        "slack",
        "underemployment",
        "underutilization",
        "layoffs",
    ),
    "modifiers_up": (
        "higher",
        "high",
        "rising",
        "rise",
        "rises",
        "rose",
        "risen",
        "increase",
        "increases",
        "increased",
        "increasing",
        "elevated",
        "strong",
        "stronger",
        "strengthening",
        "strengthened",
        "robust",
        "solid",
        "faster",
        "accelerating",
        "accelerated",
        "accelerate",
        "firming",
        "firmed",
        "upward",
        "upside",
        "tight",
        "tighter",
        "above",
        "pick",
        "picked",
        "picking",
    ),
    "modifiers_down": (
        "lower",
        "low",
        "falling",
        "fall",
        "falls",
        "fell",
        "fallen",
        "decline",
        "declines",
        "declined",
        "declining",
        "decrease",
        "decreased",
        "decreasing",
        "weak",
        "weaker",
        "weakening",
        "weakened",
        "subdued",
        "soft",
        "softer",
        "softening",
        "slow",
        "slower",
        "slowing",
        "slowed",
        "sluggish",
        "muted",
        "modest",
        "downward",
        "downside",
        "contained",
        "below",
        "fragile",
        "disappointing",
    ),
}
LEXICON_SHA256: Final = "e3a130e1e0dd81c68f773dbb4ff2a9f3cf727854aa6dfe3ee9d826171c4d5887"


def lexicon_hash(lex: Mapping[str, Sequence[str]] = LEXICON) -> str:
    """sha256 of the canonical JSON of the lexicon."""
    canon = json.dumps({k: list(v) for k, v in lex.items()}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(canon.encode()).hexdigest()


_DASHES: Final = "".join(chr(c) for c in (0x2010, 0x2011, 0x2012, 0x2013, 0x2014))


def _norm(text: str) -> str:
    t = text.lower()
    for a, b in ((chr(0x2019), "'"), (chr(0x2018), "'"), (chr(0x201C), '"'), (chr(0x201D), '"')):
        t = t.replace(a, b)
    t = re.sub(r"(?<=[a-z])[-" + _DASHES + r"](?=[a-z])", " ", t)
    return " ".join(t.split())


def _phrase_re(phrases: Sequence[str]) -> str:
    return r"\b(?:" + "|".join(re.escape(_norm(p)).replace(r"\ ", r"\s+") for p in phrases) + r")\b"


@dataclass(frozen=True, slots=True)
class Scorer:
    """Compiled lexicon (T3, T4)."""

    anchor: re.Pattern[str]
    phrases: re.Pattern[str]
    phrase_side: dict[str, int]
    compounds: re.Pattern[str]
    noun_side: dict[str, int]
    mod_side: dict[str, int]


def make_scorer(lex: Mapping[str, Sequence[str]] = LEXICON) -> Scorer:
    """Compile the lexicon."""
    side: dict[str, int] = {}
    for p in lex["dove_phrases"]:
        side[_norm(p)] = -1
    for p in lex["hawk_phrases"]:
        side[_norm(p)] = 1
    ordered = sorted(side, key=lambda s: (-len(s), s))
    nouns: dict[str, int] = {}
    for n in lex["nouns_rise_hawkish"]:
        nouns[_norm(n).replace(" ", "_")] = 1
    for n in lex["nouns_rise_dovish"]:
        nouns[_norm(n).replace(" ", "_")] = -1
    multi = sorted((n.replace("_", " ") for n in nouns if "_" in n), key=lambda s: (-len(s), s))
    mods = {_norm(m): 1 for m in lex["modifiers_up"]} | {
        _norm(m): -1 for m in lex["modifiers_down"]
    }
    return Scorer(
        anchor=re.compile(_phrase_re(lex["anchor"])),
        phrases=re.compile(_phrase_re(ordered)),
        phrase_side=side,
        compounds=re.compile(_phrase_re(multi)),
        noun_side=nouns,
        mod_side=mods,
    )


_SENT_SPLIT: Final = re.compile(r"(?<=[.!?])[\"')\]]*\s+(?=[A-Z0-9\"'(\[" + chr(0x201C) + "])")


def sentences(paragraphs: Sequence[str]) -> list[str]:
    """Sentences of the paragraphs (T4)."""
    out: list[str] = []
    for p in paragraphs:
        out.extend(s for s in _SENT_SPLIT.split(p) if s.strip())
    return out


def score_sentence(sent: str, sc: Scorer) -> tuple[int, int]:
    """Hawk and dove counts of one normalised sentence (T3)."""
    h = d = 0
    pieces: list[str] = []
    last = 0
    for m in sc.phrases.finditer(sent):
        key = " ".join(m.group(0).split())
        if sc.phrase_side.get(key, 0) > 0:
            h += 1
        else:
            d += 1
        pieces.append(sent[last : m.start()])
        pieces.append(" xphrasex ")
        last = m.end()
    pieces.append(sent[last:])
    rest = "".join(pieces)
    rest = sc.compounds.sub(lambda m: "_".join(m.group(0).split()), rest)
    toks = re.findall(r"[a-z_]+", rest)
    mod_pos = [(i, sc.mod_side[t]) for i, t in enumerate(toks) if t in sc.mod_side]
    for j, t in enumerate(toks):
        ns = sc.noun_side.get(t)
        if ns is None or not mod_pos:
            continue
        best: tuple[int, int, int] | None = None  # (distance, after?, side)
        for i, ms in mod_pos:
            dist = abs(i - j)
            if dist == 0 or dist > PAIR_WINDOW:
                continue
            cand = (dist, int(i > j), ms)
            if best is None or cand < best:
                best = cand
        if best is None:
            continue
        if best[2] * ns > 0:
            h += 1
        else:
            d += 1
    return h, d


def tone(paragraphs: Sequence[str], sc: Scorer) -> tuple[float, int, int, int]:
    """T = (H - D) / (H + D + 1) over anchor sentences; also H, D and the anchor count."""
    h = d = n = 0
    for s in sentences(paragraphs):
        ns = _norm(s)
        if not sc.anchor.search(ns):
            continue
        n += 1
        a, b = score_sentence(ns, sc)
        h += a
        d += b
    return (h - d) / (h + d + 1), h, d, n


def speech_paragraphs(path: Path) -> list[str]:
    """Body paragraphs of one Board item page (T2)."""
    soup = BeautifulSoup(path.read_bytes(), "lxml")
    art = soup.find(id="article")
    if art is None:
        return []
    bodies = art.find_all("div", class_="col-xs-12 col-sm-8 col-md-8")
    if not bodies:
        return []
    out: list[str] = []
    for el in bodies[-1].find_all(["p", "h2", "h3", "h4", "h5"]):
        t = " ".join(el.get_text(" ").split())
        if t.lower().rstrip(":") in {"references", "footnotes", "notes"}:
            break
        if el.name != "p" or not t or "return to text" in t.lower():
            continue
        out.append(t)
    return out


def read_speeches() -> pd.DataFrame:
    """Speech table rows dated before 2025 (the CSV is streamed and cut, C1)."""
    with SPEECH_CSV.open(encoding="utf-8", newline="") as src:
        lines = (ln for ln in src if not ln.startswith("#"))
        rows = [r for r in csv.DictReader(lines) if date.fromisoformat(r["date"]) < SEAL]
    df = pd.DataFrame(rows)
    for c in ("time_usable", "prerecorded", "in_blackout"):
        df[c] = df[c].eq("True")
    df["date"] = [date.fromisoformat(x) for x in df["date"]]
    df["ts"] = pd.to_datetime(df["ts_utc"], utc=True)
    df["s_min"] = [int(t[:2]) * 60 + int(t[3:5]) for t in df["time_et"]]
    df["speaker_key"] = df["speaker"].str.split().str[-1]
    guard("speeches", df["date"])
    return df


def release_times() -> dict[date, list[int]]:
    """08:30 BLS and 10:00 release clocks per date before 2025 (minutes after midnight)."""
    out: dict[date, list[int]] = {}
    for f in ("us_bls_0830_2009_2026.csv", "us_1000_rule_releases.csv"):
        with (REPO_ROOT / "configs" / "events" / f).open(encoding="utf-8", newline="") as src:
            for r in csv.DictReader(src):
                d = date.fromisoformat(r["date"])
                if d >= SEAL:
                    continue
                h, m = r["time_et"].split(":")
                out.setdefault(d, []).append(int(h) * 60 + int(m))
    guard("release_calendars", list(out))
    return out


def novelty(items: pd.DataFrame) -> pd.Series:
    """Z of every scored item (T5): strictly earlier items only."""
    it = items.sort_values(["ts", "url"], kind="stable")
    ts = pd.DatetimeIndex(it["ts"]).as_unit("ns").asi8
    tone_v = it["T"].to_numpy(dtype=float)
    spk = it["speaker_key"].to_numpy()
    z = np.full(len(it), np.nan)
    for i in range(len(it)):
        k = int(np.searchsorted(ts, ts[i], side="left"))  # items strictly earlier
        if k < HIST_MIN:
            continue
        hist = tone_v[max(0, k - HIST_ALL) : k]
        sd = float(np.std(hist, ddof=1))
        if not sd > 0:
            continue
        own = tone_v[:k][spk[:k] == spk[i]]
        ref = float(own[-HIST_SPK:].mean()) if len(own) >= SPK_MIN else float(hist.mean())
        z[i] = (tone_v[i] - ref) / sd
    return pd.Series(z, index=it.index).reindex(items.index)


def score_items(sp: pd.DataFrame) -> pd.DataFrame:
    """Scored items (T1-T5) with T, H, D, anchors and z."""
    if lexicon_hash() != LEXICON_SHA256:
        msg = f"lexicon changed: sha256 {lexicon_hash()} != frozen {LEXICON_SHA256}"
        raise RuntimeError(msg)
    sc = make_scorer()
    it = sp.loc[sp["role"].isin(ROLES) & sp["url"].ne("")].copy()
    files = [PAGES / u.split("/")[-2] / u.split("/")[-1] for u in it["url"]]
    rows = []
    for f in files:
        paras = speech_paragraphs(f) if f.is_file() else []
        n_char = sum(len(p) for p in paras)
        if n_char < MIN_TEXT:
            rows.append((math.nan, 0, 0, 0, n_char))
            continue
        t, h, d, n = tone(paras, sc)
        rows.append((t, h, d, n, n_char))
    it[["T", "H", "D", "anchor_sentences", "chars"]] = pd.DataFrame(rows, index=it.index)
    it = it.loc[it["T"].notna()].copy()
    it["z"] = novelty(it)
    return it


# ================================================================== SPTONE-1: prices and arms


@dataclass(frozen=True, slots=True, kw_only=True)
class FutData:
    """ZF calendar, held-contract marks, DV01 and the front of each session."""

    days: list[date]
    pos: dict[date, int]
    dv01: FloatArray
    front: dict[date, int]
    mark: dict[tuple[date, int], float]
    zf_cost: float
    tick_cost_side: FloatArray  # one tick + fee per side, yield bp per 3k unit, per session


def load_fut(desk: Mapping[str, desk_cost.DeskCost]) -> FutData:
    """ZF 15:00 marks, DV01 and contract marks 2010-2024."""
    zf = futures_marks("ZF")
    days = list(zf["session_date"])
    dv01 = zf["dv01_bp"].to_numpy(dtype=float)
    front = dict(zip(days, zf["instrument_id"].astype(np.int64), strict=True))
    ids = sorted({int(i) for i in front.values()})
    mark = contract_marks("ZF", ids)
    tick_bp = (1 / 128) * 100.0 / dv01
    fee_bp = 1.25 / (100_000 * dv01 / 1e4)
    return FutData(
        days=days,
        pos={d: i for i, d in enumerate(days)},
        dv01=dv01,
        front=front,
        mark=mark,
        zf_cost=float(desk["ZF"].order_cost_bp(DECISION_K)),
        tick_cost_side=tick_bp + fee_bp,
    )


def ny_ns(d: date, minute: int) -> int:
    """UTC epoch nanoseconds of New York wall clock ``minute`` on ``d``."""
    t = datetime(d.year, d.month, d.day, minute // 60, minute % 60, tzinfo=NY)
    return int(pd.Timestamp(t).tz_convert("UTC").value)


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One tradable SPTONE item with its prices."""

    key: str
    day: date
    s_min: int
    z: float
    role: str
    kind: str
    inst: int
    p_s: float
    p_s15: float
    p_entry: float
    entry_ns: int


def speech_events(it: pd.DataFrame, fut: FutData) -> tuple[list[Event], dict[str, int]]:
    """H1-eligible items with prices (T6, T7) and the exclusion census."""
    rel = release_times()
    census = {"scored_items": len(it)}
    m = it["role"].isin(ROLES)
    lo = FUT_WINDOWS["development"][0]
    m &= it["date"].map(lambda d: lo <= d <= LAST_READABLE)
    census["in_windows"] = int(m.sum())
    steps: list[tuple[str, Callable[[pd.DataFrame], pd.Series]]] = [
        ("in_blackout", lambda f: ~f["in_blackout"]),
        ("feed_only_time", lambda f: f["time_source"].eq("pdf")),
        ("outside_0800_1445", lambda f: f["s_min"].between(S_FIRST, S_LAST)),
        (
            "release_in_signal_window",
            lambda f: pd.Series(
                [
                    not any(s - 5 <= t <= s + 16 for t in rel.get(d, []))
                    for d, s in zip(f["date"], f["s_min"], strict=True)
                ],
                index=f.index,
            ),
        ),
        ("prerecorded", lambda f: ~f["prerecorded"]),
        ("not_a_zf_session", lambda f: f["date"].isin(set(fut.pos))),
        ("no_z", lambda f: f["z"].notna()),
    ]
    cur = it.loc[m]
    for name, fn in steps:
        keep = fn(cur)
        census[f"dropped_{name}"] = int((~keep).sum())
        cur = cur.loc[keep]
    days = sorted(set(cur["date"]))
    version = store.latest_version("rates_1m", DATA_DIR)
    panel = DATA_DIR / "panels" / "rates_1m" / str(version) / "root=ZF"
    ids = sorted({fut.front[d] for d in days})
    bars = intraday_bars(panel, "ts", days, ids)
    events: list[Event] = []
    no_px = 0
    for r in cur.itertuples():
        d = r.date
        inst = fut.front[d]
        b = bars.get((d, inst))
        s_ns = ny_ns(d, r.s_min)
        p_s = price_before(b, s_ns)
        p15 = price_before(b, s_ns + 15 * 60 * 1_000_000_000)
        entry_ns = s_ns + 16 * 60 * 1_000_000_000
        pe = price_before(b, entry_ns)
        if not math.isfinite(pe):
            no_px += 1
            continue
        events.append(
            Event(
                key=str(r.url),
                day=d,
                s_min=int(r.s_min),
                z=float(r.z),
                role=str(r.role),
                kind=str(r.kind),
                inst=inst,
                p_s=p_s,
                p_s15=p15,
                p_entry=pe,
                entry_ns=entry_ns,
            )
        )
    census["dropped_no_entry_price"] = no_px
    census["eligible_with_prices"] = len(events)
    return events, census


@dataclass(frozen=True, slots=True, kw_only=True)
class Booked:
    """One trade booked on the session calendar."""

    key: str
    day: date
    direction: int
    entry: date
    exit: date
    gross_by_day: dict[date, float]
    cost_entry: float
    cost_exit: float
    stress_side: float
    event4x_extra: float


def book_futures(ev: Event, fut: FutData, hold: int, direction: int) -> Booked | None:
    """Book one ZF trade from P(S+16m) to the 15:00 mark ``hold`` sessions later (T7, T8)."""
    i0 = fut.pos[ev.day]
    ix = i0 + hold
    if ix >= len(fut.days):
        return None
    exit_day = fut.days[ix]
    if (exit_day, ev.inst) not in fut.mark:
        return None
    gross: dict[date, float] = {}
    prev_px = ev.p_entry
    prev_i = i0
    first = i0 if ev.entry_ns <= ny_ns(ev.day, 15 * 60) else i0 + 1  # entry after the mark
    for i in range(first, ix + 1):
        d = fut.days[i]
        px = fut.mark.get((d, ev.inst))
        if px is None:
            continue
        k = 100.0 / fut.dv01[prev_i]
        gross[d] = direction * (px - prev_px) * k
        prev_px, prev_i = px, i
    return Booked(
        key=ev.key,
        day=ev.day,
        direction=direction,
        entry=ev.day,
        exit=exit_day,
        gross_by_day=gross,
        cost_entry=fut.zf_cost,
        cost_exit=fut.zf_cost,
        stress_side=float(fut.tick_cost_side[i0]),
        event4x_extra=3.0 * fut.zf_cost,
    )


def assemble(booked: Sequence[Booked], days: Sequence[date], window: tuple[date, date]) -> ArmRun:
    """Daily series and trade list of the trades whose item date lies in ``window``."""
    sel = [b for b in booked if window[0] <= b.day <= window[1]]
    cal = [d for d in days if window[0] <= d <= window[1]]
    pos = {d: i for i, d in enumerate(cal)}
    n = len(cal)
    g = np.zeros(n)
    c = np.zeros(n)
    st = np.zeros(n)
    e4 = np.zeros(n)
    held = np.zeros(n)
    rows = []
    last_cal = cal[-1] if cal else window[1]
    for b in sel:
        for d, v in b.gross_by_day.items():
            # a trade entered in the window and exiting after it books its tail on the
            # window's last session (the window is flat to flat)
            k = pos.get(min(d, last_cal))
            if k is not None:
                g[k] += v
        ke, kx = pos[b.entry], pos.get(min(b.exit, last_cal))
        if kx is None:
            continue
        c[ke] += b.cost_entry
        c[kx] += b.cost_exit
        st[ke] += b.stress_side
        st[kx] += b.stress_side
        e4[ke] += b.event4x_extra
        held[ke:kx] += 1
        tot = float(sum(b.gross_by_day.values()))
        cost = b.cost_entry + b.cost_exit
        rows.append(
            {
                "key": b.key,
                "entry": b.entry,
                "exit": b.exit,
                "direction": b.direction,
                "gross": tot,
                "cost": cost,
                "fee": 0.0,
                "net": tot - cost,
                "stress_net": tot - 2 * b.stress_side,
                "event4x_net": tot - cost - b.event4x_extra,
            }
        )
    daily = pd.DataFrame(
        {
            "gross": g,
            "cost": c,
            "fee": np.zeros(n),
            "net": g - c,
            "stress_net": g - st,
            "event4x_net": g - c - e4,
            "held": held,
        },
        index=pd.Index(cal),
    )
    cols = ["key", "entry", "exit", "direction", "gross", "cost", "fee", "net", "stress_net"]
    trades = pd.DataFrame(rows, columns=[*cols, "event4x_net"])
    return ArmRun(daily=daily, trades=trades)


@dataclass(frozen=True, slots=True, kw_only=True)
class PackLeg:
    """One leg of the red pack on one session."""

    inst: int
    tick_bp: float


def red_packs(days: Sequence[date]) -> dict[date, list[PackLeg]]:
    """Red-pack legs (forward positions 5-8) on each session in ``days`` (T9 S2)."""
    need = sorted(set(days))
    if not need:
        return {}
    parts = []
    for root in ("GE", "SR3"):
        lo = date(2010, 1, 1) if root == "GE" else date(2018, 1, 1)
        s = read_stir_strip(root, lo, SEAL)
        guard(f"stir_strip:{root}", s["trade_date"])
        parts.append(s.loc[s["family"].eq("quarterly")])
    q = pd.concat(parts, ignore_index=True)
    legs = smarks.pack_legs(q, 5, 8)
    key_inst = dict(zip(q["contract_key"], q["instrument_id"].astype(np.int64), strict=False))
    ticks = q.groupby("contract_key")["tick_px"].median() / smarks.INDEX_POINTS_PER_BP
    out: dict[date, list[PackLeg]] = {}
    for d in need:
        root = "GE" if d < smarks.STIR_SWITCH else "SR3"
        keys = legs.get((root, d))
        if keys is None:
            continue
        out[d] = [PackLeg(inst=int(key_inst[k]), tick_bp=float(ticks[k])) for k in keys]
    return out


def book_pack(evs: Sequence[Event], fut: FutData) -> tuple[list[Booked], dict[str, int]]:
    """S2 trades on the red pack (T9)."""
    nxt = {d: fut.days[i + 1] for i, d in enumerate(fut.days[:-1])}
    evs = [e for e in evs if e.day in nxt]
    packs = red_packs([e.day for e in evs])
    census = {"no_pack": sum(1 for e in evs if e.day not in packs)}
    evs = [e for e in evs if e.day in packs]
    out: list[Booked] = []
    for root, lo, hi in (
        ("GE", date(2010, 1, 1), smarks.STIR_SWITCH - timedelta(days=1)),
        ("SR3", smarks.STIR_SWITCH, LAST_READABLE),
    ):
        sub = [e for e in evs if lo <= e.day <= hi]
        if not sub:
            continue
        ids = sorted({leg.inst for e in sub for leg in packs[e.day]})
        path = DATA_DIR / "norm" / "v1" / "ohlcv-1m" / f"root={root}"
        days = sorted({e.day for e in sub} | {nxt[e.day] for e in sub})
        bars = intraday_bars(path, "ts_event", days, ids)
        marks_ = contract_marks(root, ids)
        miss = 0
        for e in sub:
            legs = packs[e.day]
            d1 = nxt[e.day]
            ent, m0, m1 = [], [], []
            for leg in legs:
                ent.append(price_before(bars.get((e.day, leg.inst)), e.entry_ns))
                m0.append(marks_.get((e.day, leg.inst), math.nan))
                m1.append(marks_.get((d1, leg.inst), math.nan))
            if not (np.isfinite(ent).all() and np.isfinite(m1).all()):
                miss += 1
                continue
            direction = -1 if e.z > 0 else 1
            per = 1.0 / smarks.INDEX_POINTS_PER_BP / len(legs)
            gross: dict[date, float] = {}
            if np.isfinite(m0).all():
                gross[e.day] = direction * float(np.sum(np.subtract(m0, ent))) * per
                gross[d1] = direction * float(np.sum(np.subtract(m1, m0))) * per
            else:
                gross[d1] = direction * float(np.sum(np.subtract(m1, ent))) * per
            tick = float(np.mean([leg.tick_bp for leg in legs]))
            side = float(smarks.stir_order_cost_bp(tick))
            out.append(
                Booked(
                    key=e.key,
                    day=e.day,
                    direction=direction,
                    entry=e.day,
                    exit=d1,
                    gross_by_day=gross,
                    cost_entry=side,
                    cost_exit=side,
                    stress_side=side + tick,
                    event4x_extra=3.0 * side,
                )
            )
        census[f"missing_leg_price_{root}"] = miss
    return out, census


def run_sptone(desk: Mapping[str, desk_cost.DeskCost], *, signals_only: bool) -> dict[str, Any]:
    """SPTONE-1: scores, events, arms, statistics."""
    sp = read_speeches()
    it = score_items(sp)
    sig: dict[str, Any] = {
        "lexicon_sha256": lexicon_hash(),
        "items_scored": len(it),
        "items_short_text": int((sp["role"].isin(ROLES) & sp["url"].ne("")).sum() - len(it)),
        "items_with_z": int(it["z"].notna().sum()),
        "share_no_anchor_sentence": float((it["anchor_sentences"] == 0).mean()),
        "mean_hawk_per_item": float(it["H"].mean()),
        "mean_dove_per_item": float(it["D"].mean()),
        "T_mean": float(it["T"].mean()),
        "T_sd": float(it["T"].std(ddof=1)),
        "share_abs_z_ge_1": float((it["z"].abs() >= Z_TRADE).mean()),
    }
    if signals_only:
        return {"signal": sig}
    fut = load_fut(desk)
    events, census = speech_events(it, fut)
    trade_ev = [e for e in events if abs(e.z) >= Z_TRADE]
    census["abs_z_ge_1"] = len(trade_ev)

    # S3 filter: opposed or below the running median absolute S->S+15 move (strictly earlier)
    ev_sorted = sorted(events, key=lambda e: (e.entry_ns, e.key))
    moves: list[float] = []
    s3_keys: set[str] = set()
    for e in ev_sorted:
        k = 100.0 / fut.dv01[fut.pos[e.day]]
        dy = -(e.p_s15 - e.p_s) * k if math.isfinite(e.p_s) and math.isfinite(e.p_s15) else math.nan
        if abs(e.z) >= Z_TRADE and math.isfinite(dy) and len(moves) >= HIST_MIN:
            med = float(np.median(np.abs(moves)))
            if (dy * e.z < 0) or (abs(dy) < med):
                s3_keys.add(e.key)
        if math.isfinite(dy):
            moves.append(dy)

    arms_booked: dict[str, list[Booked]] = {a: [] for a in ("H1", "S1", "S3", "S4", "S5")}
    dropped_exit = dict.fromkeys(arms_booked, 0)
    for e in trade_ev:
        direction = -1 if e.z > 0 else 1
        for arm, hold, ok in (
            ("H1", 1, True),
            ("S1", 5, True),
            ("S3", 1, e.key in s3_keys),
            ("S4", 1, e.role == "Chair"),
            ("S5", 1, e.kind == "testimony"),
        ):
            if not ok:
                continue
            b = book_futures(e, fut, hold, direction)
            if b is None:
                dropped_exit[arm] += 1
                continue
            arms_booked[arm].append(b)
    s2, s2_census = book_pack(trade_ev, fut)
    arms_booked["S2"] = s2
    census["dropped_no_exit_mark"] = dropped_exit
    census["S2"] = s2_census
    census["S3_trades_all_windows"] = len(arms_booked["S3"])

    runs: dict[str, dict[str, ArmRun]] = {}
    for arm in ("H1", "S1", "S2", "S3", "S4", "S5"):
        runs[arm] = {w: assemble(arms_booked[arm], fut.days, rng) for w, rng in FUT_WINDOWS.items()}
    sig["z_trade_share_by_window"] = {
        w: float(np.mean([abs(e.z) >= Z_TRADE for e in events if lo <= e.day <= hi]))
        for w, (lo, hi) in FUT_WINDOWS.items()
    }
    return {"signal": sig, "census": census, "runs": runs, "calendar": fut.days}


# ================================================================== FAILS-1: signal

PD_KEYS: Final = {
    "deliver": ("PDFASUFDA", "PDFTD-USTET"),
    "receive": ("PDFASUFRA", "PDFTR-USTET"),
}
NEW_START: Final = date(2013, 4, 1)
Z_WINDOW: Final = 52
REBAL: Final = 0.5
EVENT_Z: Final = 1.5
EVENT_HOLD: Final = 20


def read_fails() -> pd.DataFrame:
    """FR 2004 fails series as-of 2024-12-31 or earlier (pyarrow filter at read)."""
    keys = [k for v in PD_KEYS.values() for k in v] + ["PDFASUFDC"]
    t = pq.read_table(
        funding.PD_PATH,
        filters=[
            ("asof_date", "<=", pd.Timestamp(LAST_READABLE, tz="UTC")),
            ("keyid", "in", keys),
            ("available_at", "<", pd.Timestamp(SEAL, tz="UTC")),
        ],
    ).to_pandas()
    guard("fr2004", t["asof_date"])
    guard("fr2004_available_at", t["available_at"])
    return t


def fails_z(raw: pd.DataFrame, kind: str) -> pd.DataFrame:
    """Weekly z per as-of date (F1, F2): columns asof, available_at, z, spliced, series."""
    old_k, new_k = PD_KEYS[kind]
    parts = []
    for k, label in ((old_k, "old"), (new_k, "new")):
        s = raw.loc[raw["keyid"].eq(k), ["asof_date", "value_usd_mn", "available_at"]]
        s = s.sort_values("asof_date").assign(series=label)
        if label == "old":
            s = s.loc[s["asof_date"] < pd.Timestamp(NEW_START, tz="UTC")]
        else:
            s = s.loc[s["asof_date"] >= pd.Timestamp(NEW_START, tz="UTC")]
        parts.append(s)
    old, new = parts
    lo = np.log(old["value_usd_mn"].to_numpy(dtype=float))
    ln = np.log(new["value_usd_mn"].to_numpy(dtype=float))
    rows = []
    for i in range(len(lo)):
        h = lo[max(0, i - Z_WINDOW) : i]
        z = (lo[i] - h.mean()) / h.std(ddof=1) if len(h) == Z_WINDOW else math.nan
        rows.append((z, False))
    for j in range(len(ln)):
        if j < Z_WINDOW:
            h = np.r_[lo[len(lo) - (Z_WINDOW - j) :], ln[:j]]
            spliced = True
        else:
            h = ln[j - Z_WINDOW : j]
            spliced = False
        z = (ln[j] - h.mean()) / h.std(ddof=1)
        rows.append((z, spliced))
    both = pd.concat([old, new], ignore_index=True)
    both["z"] = [r[0] for r in rows]
    both["spliced"] = [r[1] for r in rows]
    both["asof"] = pd.DatetimeIndex(both["asof_date"]).date
    return both


def decision_sessions(days: Sequence[date]) -> list[int]:
    """Index of the last master session of each calendar week (F4)."""
    out = []
    for i, d in enumerate(days):
        nxt = days[i + 1] if i + 1 < len(days) else None
        if nxt is None or nxt.isocalendar()[:2] != d.isocalendar()[:2]:
            out.append(i)
    return out


def known_week(z: pd.DataFrame, days: Sequence[date], dec: Sequence[int]) -> pd.DataFrame:
    """Latest as-of week known at 15:00 New York of each decision session (F3)."""
    av = pd.DatetimeIndex(z["available_at"]).as_unit("ns").asi8
    order = np.argsort(av, kind="stable")
    av_sorted = av[order]
    rows = []
    for i in dec:
        cut = ny_ns(days[i], 15 * 60)
        k = int(np.searchsorted(av_sorted, cut, side="left"))  # available strictly before
        if k == 0:
            rows.append((i, -1))
            continue
        cand = order[:k]
        best = cand[np.argmax(z["asof"].to_numpy()[cand])]
        rows.append((i, int(best)))
    return pd.DataFrame(rows, columns=["session", "row"])


# ================================================================== FAILS-1: cash market


@dataclass(frozen=True, slots=True, kw_only=True)
class CashMarket:
    """Per-CUSIP returns between usable marks, fees, buckets and the identity paths."""

    days: list[date]
    ret: dict[str, FloatArray]  # long P&L per unit at usable marks (NaN elsewhere)
    fee: dict[str, FloatArray]  # short fee per unit booked at usable marks
    usable: dict[str, BoolArray]
    bucket: dict[str, IntArray]
    otr: dict[int, list[str | None]]
    off: dict[int, list[str | None]]
    side_cost: dict[int, float]
    census: dict[str, Any]


def read_cash_px() -> pd.DataFrame:
    """FedInvest nominal coupon prices 2011-07-01..2024-12-31."""
    px = cash.prices(CASH_WINDOWS["development"][0], LAST_READABLE)
    guard("fedinvest", px["date"])
    return px.loc[px["type_raw"].isin(("MARKET BASED NOTE", "MARKET BASED BOND"))].reset_index(
        drop=True
    )


def read_auctions() -> pd.DataFrame:
    """Auction file rows dated on or before 2024-12-31 (filtered at read)."""
    a = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        filters=[("auction_date", "<=", pd.Timestamp(LAST_READABLE))],
    )
    guard("auctions", a["auction_date"])
    return a


def read_rates() -> pd.DataFrame:
    """SOFR and EFFR 2011-2024 (partitions to 2024, rows to 2024-12-31)."""
    terms = [
        ("date", ">=", pd.Timestamp(date(2011, 6, 1), tz="UTC")),
        ("date", "<=", pd.Timestamp(LAST_READABLE, tz="UTC")),
        ("rate_type", "in", ["EFFR", "SOFR"]),
    ]
    rates = pd.concat(
        [
            pd.read_parquet(
                funding.RATES_DIR / f"year={y}" / "part.parquet",
                columns=["date", "available_at", "rate_type", "rate_pct"],
                filters=terms,
            )
            for y in range(2011, LAST_READABLE.year + 1)
        ],
        ignore_index=True,
    )
    guard("rates", rates["date"])
    return rates


def read_lending() -> pd.DataFrame:
    """SOMA securities lending results 2011-07-01..2024-12-31 (library per-sample readers)."""
    with tempfile.TemporaryDirectory() as tmp:
        parts = [
            financing.read_seclending(sample=s, scratch=Path(tmp))
            for s in ("presample", "development", "validation", "recent")
        ]
    out = pd.concat(parts, ignore_index=True)
    guard("soma_lending", out["operation_date"])
    return out


def settlement_calendar(days: Sequence[date]) -> pd.Series:
    """T+1 settlement on the bond-market calendar (library holidays per cash sample)."""
    holidays: set[date] = set()
    for s in ("presample", "development", "validation", "recent"):
        lo, hi = windows.resolve_range(s)
        inside = [d for d in days if lo <= d <= hi]
        holidays |= set(windows.settlement_holidays(inside, sample=s))
    return pd.Series(windows.settle_days(days, holidays), index=pd.Index(list(days)))


def identity_paths(
    issues: Sequence[str], first_price: Mapping[str, date], days: Sequence[date]
) -> tuple[list[str | None], list[str | None]]:
    """On-the-run and first off-the-run CUSIP on each session (F5)."""
    starts = sorted((first_price[c], k) for k, c in enumerate(issues) if c in first_price)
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


def load_cash(desk: Mapping[str, desk_cost.DeskCost], tenors: Sequence[int]) -> CashMarket:
    """Cash marks, returns with carry, SOMA fees and identities (F5-F7)."""
    px = read_cash_px()
    days = list(pd.DatetimeIndex(px.loc[px["eod_px"].notna(), "date"]).unique().sort_values().date)
    n = len(days)
    pos = {d: i for i, d in enumerate(days)}
    settle = settlement_calendar(days)
    auctions = read_auctions()
    issues = {
        t: list(
            cash.on_the_run_history(float(t), auction_table=auctions).sort_values(
                "auction_date", kind="stable"
            )["cusip"]
        )
        for t in tenors
    }
    need = sorted({c for t in tenors for c in issues[t]})
    marks = _cash_marks(px.loc[px["cusip"].isin(need)], settle)
    rates = read_rates()
    fin = financing.financing_fractions(rates, days, list(pd.to_datetime(settle).dt.date))
    gc = fin.fractions["gc_fraction"].reindex(days).to_numpy(dtype=float)
    lending = read_lending()
    soma = financing.soma_charges(lending, fin.nights, cutoff_hour=13)[5]
    soma = soma.reindex(days).fillna(0.0)
    stl = settle.to_numpy(dtype="datetime64[D]")
    ret: dict[str, FloatArray] = {}
    fee: dict[str, FloatArray] = {}
    usable: dict[str, BoolArray] = {}
    bucket: dict[str, IntArray] = {}
    first_price: dict[str, date] = {}
    unchecked = 0
    for c in need:
        mk = marks.get(c)
        if mk is None:
            continue
        mk = mk.loc[[d in pos for d in mk.index]]
        if mk.empty:
            continue
        first_price[c] = min(mk.index)
        good = mk.loc[mk["checked"].eq(True)]
        unchecked += len(mk) - len(good)
        idx = np.array([pos[d] for d in good.index], dtype=np.int64)
        total = np.full(n, np.nan)
        dirty = np.full(n, np.nan)
        dv01 = np.full(n, np.nan)
        bk = np.zeros(n, dtype=np.int64)
        if len(idx):
            maturity = np.full(n, good["maturity"].iloc[0], dtype="datetime64[D]")
            _, _, left = cash.coupon_period(stl, maturity)
            half = float(good["coupon_pct"].iloc[0]) / 2
            paid = half * (left[0] - left)
            dp = good["dirty_px"].to_numpy(dtype=float)
            total[idx] = dp + paid[idx]
            dirty[idx] = dp
            dv01[idx] = good["dv01_usd_per_100"].to_numpy(dtype=float)
            bk[idx] = good["cash_bucket"].to_numpy(dtype=np.int64)
        ok = np.isfinite(total) & np.isfinite(dv01)
        cum_gc = np.cumsum(np.nan_to_num(gc))
        frac = soma[c].to_numpy(dtype=float) if c in soma.columns else np.zeros(n)
        cum_fee = np.cumsum(frac)
        r = np.full(n, np.nan)
        f = np.zeros(n)
        ui = np.flatnonzero(ok)
        for a, b in itertools.pairwise(ui):
            r[b] = (total[b] - total[a] - dirty[a] * (cum_gc[b] - cum_gc[a])) / dv01[a]
            f[b] = (cum_fee[b] - cum_fee[a]) * dirty[a] / dv01[a]
        ret[c], fee[c], usable[c] = r, f, ok
        # bucket on unusable sessions: carry the last known one (cost lookup only)
        bucket[c] = (
            pd.Series(np.where(bk > 0, bk, np.nan))
            .ffill()
            .bfill()
            .fillna(0)
            .to_numpy(dtype=np.int64)
        )
    otr: dict[int, list[str | None]] = {}
    off: dict[int, list[str | None]] = {}
    census: dict[str, Any] = {
        "sessions": n,
        "first_session": days[0].isoformat(),
        "last_session": days[-1].isoformat(),
        "cash_prices_failing_check": unchecked,
    }
    for t in tenors:
        otr[t], off[t] = identity_paths(issues[t], first_price, days)
        census[f"switches_{t}y"] = sum(
            1 for a, b in zip(otr[t][:-1], otr[t][1:], strict=True) if a != b
        )
    side_cost = {
        b: float(desk[f"UST{b}YR"].order_cost_bp(DECISION_K)) for b in (2, 3, 5, 7, 10, 20, 30)
    }
    return CashMarket(
        days=days,
        ret=ret,
        fee=fee,
        usable=usable,
        bucket=bucket,
        otr=otr,
        off=off,
        side_cost=side_cost,
        census=census,
    )


# ================================================================== FAILS-1: simulation


def simulate_cash(
    mkt: CashMarket,
    target: Mapping[int, float],
    tenors: Sequence[int],
    window: tuple[date, date],
    *,
    event_hold: int | None = None,
) -> ArmRun:
    """Simulate one FAILS arm in one window (F4-F7).

    ``target`` maps decision-session index -> desired w (continuous arms: the rebalance band
    applies; event arm: ``event_hold`` set, a nonzero target opens a -1 position when flat).
    """
    idx = [i for i, d in enumerate(mkt.days) if window[0] <= d <= window[1]]
    n = len(idx)
    gross = np.zeros(n)
    cost = np.zeros(n)
    fee = np.zeros(n)
    w_after = np.zeros(n)
    cost_close = np.zeros(n)
    held: dict[str, float] = {}
    w_held = 0.0
    pending: float | None = None
    exit_at: int | None = None
    rebalances = 0
    deferred = 0
    for k, i in enumerate(idx):
        # P&L into this session
        for c, u in held.items():
            if mkt.usable[c][i]:
                gross[k] += u * mkt.ret[c][i]
                if u < 0:
                    fee[k] += -u * mkt.fee[c][i]
        # decisions
        if event_hold is None:
            if i in target:
                tw = target[i]
                pending = tw if abs(tw - w_held) >= REBAL else None
        else:
            if exit_at is not None and k >= exit_at:
                pending = 0.0
                exit_at = None
            if i in target and exit_at is None and (w_held == 0 or pending == 0.0):
                pending = -1.0  # equal to w_held on an exit session: the position is kept
                exit_at = k + event_hold
        last = k == n - 1
        new_w = 0.0 if last else (pending if pending is not None else w_held)
        desired: dict[str, float] = {}
        if new_w != 0:
            for t in tenors:
                a, b = mkt.otr[t][i], mkt.off[t][i]
                if a is None or b is None:
                    desired = {"__missing__": 1.0}
                    break
                desired[a] = desired.get(a, 0.0) + new_w
                desired[b] = desired.get(b, 0.0) - new_w
        if desired == held:
            w_held = new_w
            pending = None
            w_after[k] = w_held
            continue
        touched = set(held) | set(desired)
        can = "__missing__" not in desired and all(mkt.usable[c][i] for c in touched)
        if not can and not last:
            deferred += 1
            w_after[k] = w_held
            continue
        if "__missing__" in desired:  # only on the last session: close everything
            desired = {}
            new_w = 0.0
        flip = new_w == 0 or (w_held != 0 and np.sign(new_w) != np.sign(w_held))
        for c in touched:
            du = desired.get(c, 0.0) - held.get(c, 0.0)
            if du == 0:
                continue
            bk = int(mkt.bucket[c][i])
            unit = mkt.side_cost.get(bk, mkt.side_cost[30] if bk > 30 else mkt.side_cost[2])
            cost[k] += abs(du) * unit
            if flip and held.get(c, 0.0) != 0:
                cost_close[k] += min(abs(du), abs(held[c])) * unit
        if new_w != w_held:
            rebalances += 1
        held = {c: u for c, u in desired.items() if u != 0}
        w_held = new_w
        pending = None
        w_after[k] = w_held
    days = [mkt.days[i] for i in idx]
    stress = gross - 2 * cost - fee
    daily = pd.DataFrame(
        {
            "gross": gross,
            "cost": cost,
            "fee": fee,
            "net": gross - cost - fee,
            "stress_net": stress,
            "held": w_after,
        },
        index=pd.Index(days),
    )
    trades = cash_trades(daily, cost_close, days)
    return ArmRun(
        daily=daily,
        trades=trades,
        extra={"rebalances": rebalances, "deferred_orders": deferred},
    )


def cash_trades(daily: pd.DataFrame, cost_close: FloatArray, days: Sequence[date]) -> pd.DataFrame:
    """Trades = maximal same-sign runs of the held w (C4)."""
    w = daily["held"].to_numpy(dtype=float)
    g = daily["gross"].to_numpy(dtype=float)
    c = daily["cost"].to_numpy(dtype=float)
    f = daily["fee"].to_numpy(dtype=float)
    sgn = np.sign(w)
    rows = []
    n = len(w)
    k = 0
    while k < n:
        if sgn[k] == 0:
            k += 1
            continue
        a = k
        while k + 1 < n and sgn[k + 1] == sgn[a]:
            k += 1
        b = k + 1 if k + 1 < n else k  # exit session (closing orders)
        gross = float(g[a + 1 : b + 1].sum())
        open_cost = float(c[a] - cost_close[a])
        mid = float(c[a + 1 : b].sum())
        close_cost = float(cost_close[b]) if b > a else 0.0
        tot = open_cost + mid + close_cost
        fees = float(f[a + 1 : b + 1].sum())
        rows.append(
            {
                "entry": days[a],
                "exit": days[b],
                "direction": int(sgn[a]),
                "gross": gross,
                "cost": tot,
                "fee": fees,
                "net": gross - tot - fees,
                "stress_net": gross - 2 * tot - fees,
            }
        )
        k += 1
    cols = ["entry", "exit", "direction", "gross", "cost", "fee", "net", "stress_net"]
    return pd.DataFrame(rows, columns=cols)


def run_fails(desk: Mapping[str, desk_cost.DeskCost], *, signals_only: bool) -> dict[str, Any]:
    """FAILS-1: signal, cash market, arms, statistics."""
    raw = read_fails()
    a = raw.loc[raw["keyid"].eq("PDFASUFDA")].set_index("asof_date")["value_usd_mn"]
    c = raw.loc[raw["keyid"].eq("PDFASUFDC")].set_index("asof_date")["value_usd_mn"]
    j = pd.concat([a.diff(), c], axis=1).dropna()
    zd = fails_z(raw, "deliver")
    zr = fails_z(raw, "receive")
    lag_days = (
        pd.DatetimeIndex(zd["available_at"]) - pd.DatetimeIndex(zd["asof_date"])
    ).total_seconds() / 86400
    yrs = pd.DatetimeIndex(zd["asof_date"]).year
    asof = pd.DatetimeIndex(zd["asof_date"])
    sig: dict[str, Any] = {
        "pdfasufdc_equals_diff_of_pdfasufda_share": float(
            (np.abs(j.iloc[:, 0] - j.iloc[:, 1]) < 1).mean()
        ),
        "weeks_old_2010_2013q1": int(((yrs >= 2010) & (zd["series"] == "old")).sum()),
        "weeks_new_2013q2_2020": int(((yrs <= 2020) & (zd["series"] == "new")).sum()),
        "z_ge_1_5_old_2010_2013q1": int(
            ((yrs >= 2010) & (zd["series"] == "old") & (zd["z"] >= EVENT_Z)).sum()
        ),
        "z_ge_1_5_new_2014q2_2020": int(
            (
                (asof >= pd.Timestamp("2014-04-01", tz="UTC"))
                & (yrs <= 2020)
                & (zd["z"] >= EVENT_Z)
            ).sum()
        ),
        "publication_lag_days_min": float(lag_days.min()),
        "publication_lag_days_max": float(lag_days.max()),
        "spliced_weeks": int(zd["spliced"].sum()),
    }
    if signals_only:
        return {"signal": sig}
    tenors_all = (2, 5, 10, 30)
    mkt = load_cash(desk, tenors_all)
    dec = decision_sessions(mkt.days)
    kd = known_week(zd, mkt.days, dec)
    kr = known_week(zr, mkt.days, dec)
    lags = []
    for s, r in zip(kd["session"], kd["row"], strict=True):
        if r >= 0:
            lags.append((mkt.days[s] - zd["asof"].iloc[r]).days)
    sig["decision_sessions"] = len(dec)
    sig["known_week_lag_days_min"] = int(min(lags))
    sig["known_week_lag_days_median"] = float(np.median(lags))

    def targets(kw: pd.DataFrame, zz: pd.DataFrame, *, drop_spliced: bool) -> dict[int, float]:
        out: dict[int, float] = {}
        for s, r in zip(kw["session"], kw["row"], strict=True):
            if r < 0 or not math.isfinite(zz["z"].iloc[r]):
                out[int(s)] = 0.0
                continue
            if drop_spliced and bool(zz["spliced"].iloc[r]):
                out[int(s)] = 0.0
                continue
            out[int(s)] = -float(np.clip(zz["z"].iloc[r] / 2.0, -1.0, 1.0))
        return out

    def events(kw: pd.DataFrame, zz: pd.DataFrame) -> dict[int, float]:
        out: dict[int, float] = {}
        last_row = -1
        for s, r in zip(kw["session"], kw["row"], strict=True):
            fresh = r >= 0 and r != last_row
            last_row = r
            if fresh and zz["z"].iloc[r] >= EVENT_Z:
                out[int(s)] = 1.0
        return out

    t_h1 = targets(kd, zd, drop_spliced=False)
    specs: dict[str, tuple[dict[int, float], tuple[int, ...], int | None]] = {
        "H1": (t_h1, (2, 5, 10), None),
        "S0": (targets(kd, zd, drop_spliced=True), (2, 5, 10), None),
        "S1": (events(kd, zd), (2, 5, 10), EVENT_HOLD),
        "S2": (t_h1, (10,), None),
        "S3": (targets(kr, zr, drop_spliced=False), (2, 5, 10), None),
        "S4": (t_h1, (30,), None),
    }
    runs: dict[str, dict[str, ArmRun]] = {}
    for arm, (tg, ten, hold) in specs.items():
        runs[arm] = {
            w: simulate_cash(mkt, tg, ten, rng, event_hold=hold) for w, rng in CASH_WINDOWS.items()
        }
    census = dict(mkt.census)
    return {"signal": sig, "census": census, "runs": runs, "calendar": mkt.days}


# ================================================================== CLOCKWF-1

FROZEN_PATH: Final = OUT.parent / "b42_recon" / "clockwf1_frozen.py"
FROZEN_SHA256: Final = "8a0b623dc09b970c8c26b78103193b6f2f2326a32d040218463a75be0257fa19"
CW1_YEARS: Final = tuple(range(2019, 2025))


def load_frozen() -> ModuleType:
    """Import ``clockwf1_frozen.py`` unchanged after checking its sha256."""
    digest = hashlib.sha256(FROZEN_PATH.read_bytes()).hexdigest()
    if digest != FROZEN_SHA256:
        msg = f"frozen machine changed: sha256 {digest}"
        raise RuntimeError(msg)
    spec = importlib.util.spec_from_file_location("clockwf1_frozen_b46m", FROZEN_PATH)
    if spec is None or spec.loader is None:
        msg = f"cannot load {FROZEN_PATH.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


def clockwf1_book() -> tuple[pd.Series, float]:
    """CLOCKWF-1's 2019-2024 daily net from the frozen functions (C9) and its Sharpe."""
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
    top = max(fz.LOADED.values())
    if top > LAST_READABLE.isoformat():
        msg = "CLOCKWF-1 inputs breach the seal"
        raise SealError(msg)
    LOADED["clockwf1_frozen_inputs"] = top
    return net, float(fz.sharpe(net.to_numpy(dtype=float)))


# ================================================================== assembly and output


def code_hash() -> str:
    """sha256 of this file."""
    return hashlib.sha256(Path(__file__).read_bytes()).hexdigest()


def card_results(
    card: str,
    res: Mapping[str, Any],
    windows_: Mapping[str, tuple[date, date]],
    eom: pd.Series,
    cw1: pd.Series,
) -> dict[str, Any]:
    """Statistics, gates, admission, Holm and the CLOCKWF-1 correlation of one card."""
    arms: dict[str, Any] = {}
    for arm, by_w in res["runs"].items():
        st = {w: window_stats(r, windows_[w], dev=w == "development") for w, r in by_w.items()}
        net = pd.concat([by_w["validation"].daily["net"], by_w["recent"].daily["net"]])
        c, n_c = corr(net, cw1)
        arms[arm] = {
            "windows": st,
            "admission": admission(by_w, eom, windows_),
            "corr_clockwf1_2019_2024": c,
            "corr_clockwf1_sessions": n_c,
        }
    for w in windows_:
        ps = {a: p_two_sided(v["windows"][w]["floored_t"]) for a, v in arms.items()}
        hp = holm(ps)
        for a in arms:
            arms[a]["windows"][w]["p_two_sided"] = ps[a]
            arms[a]["windows"][w]["holm_p"] = hp[a]
    h1 = arms["H1"]
    return {
        "card": card,
        "signal": res["signal"],
        "census": res["census"],
        "arms": arms,
        "verdict": {
            "h1_l0_pass": h1["windows"]["development"]["l0_pass"],
            "h1_book_candidate": h1["admission"]["book_candidate"],
            "h1_recent_net_gt_0": h1["windows"]["recent"]["mean_daily_net_bp"] > 0,
            "h1_corr_clockwf1_lt_0.3": bool(h1["corr_clockwf1_2019_2024"] < ADMIT_CORR),
        },
    }


TRIAL_METRICS: Final = (
    ("trades", "trades", "count"),
    ("gross_bp_per_trade", "gross_bp_per_trade", "bp"),
    ("net_bp_per_trade", "net_bp_per_trade", "bp"),
    ("cost_bp_per_trade", "cost_bp_per_trade", "bp"),
    ("mean_daily_net_bp", "mean_daily_net_bp", "bp"),
    ("floored_t", "floored_t", "t"),
    ("floored_t_gross", "floored_t_gross", "t"),
    ("sharpe_annual", "sharpe_annual", "ratio"),
    ("gross_over_cost", "gross_over_cost", "ratio"),
    ("stress_net_bp_per_trade", "stress_net_bp_per_trade", "bp"),
    ("stress_floored_t", "stress_floored_t", "t"),
    ("hit_rate", "hit_rate", "share"),
    ("p_two_sided", "p_two_sided", "p"),
    ("holm_p", "holm_p", "p"),
)


def trial_rows(card_res: Mapping[str, Any], code: str) -> list[dict[str, Any]]:
    """Trial rows: candidate_id '<ID>/<arm>/b46m', finite values only, status ok."""
    card = card_res["card"]
    rows: list[dict[str, Any]] = []

    def add(arm: str, sample: str, metric: str, value: float, unit: str, n: int) -> None:
        v = float(value)
        if not math.isfinite(v):
            return
        rows.append(
            {
                "candidate_id": f"{card}/{arm}/{BUILD}",
                "run_id": RUN_ID,
                "sample": sample,
                "metric": metric,
                "value": round(v, 6),
                "unit": unit,
                "n_obs": int(n),
                "cost_id": COST_ID_STIR if (card == "SPTONE-1" and arm == "S2") else COST_ID,
                "code": code,
                "status": "ok",
                "note": NOTE,
            }
        )

    for arm, a in card_res["arms"].items():
        for w, st in a["windows"].items():
            n = st["trades"]
            for key, metric, unit in TRIAL_METRICS:
                add(arm, w, metric, st[key], unit, n if unit != "t" else st["sessions"])
            if w == "development":
                add(arm, w, "l0_pass", float(st["l0_pass"]), "pass", n)
                add(
                    arm,
                    w,
                    "validation_mde_bp_per_trade",
                    st["validation_mde_bp_per_trade"],
                    "bp",
                    n,
                )
                for k, v in st["subperiods"].items():
                    add(
                        arm,
                        w,
                        f"sub_{k}_mean_daily_net_bp",
                        v["mean_daily_net_bp"],
                        "bp",
                        v["trades"],
                    )
            else:
                for k, v in st["years"].items():
                    add(
                        arm,
                        w,
                        f"year_{k}_mean_daily_net_bp",
                        v["mean_daily_net_bp"],
                        "bp",
                        v["trades"],
                    )
        adm = a["admission"]
        n_adm = a["windows"]["development"]["sessions"] + a["windows"]["validation"]["sessions"]
        add(arm, "validation", "book_candidate", float(adm["book_candidate"]), "pass", n_adm)
        add(
            arm,
            "recent",
            "recent_net_gt_0",
            float(adm["checks"]["recent_mean_net_gt_0"]["pass"]),
            "pass",
            a["windows"]["recent"]["trades"],
        )
        add(
            arm,
            "validation",
            "corr_clockwf1_2019_2024",
            a["corr_clockwf1_2019_2024"],
            "corr",
            a["corr_clockwf1_sessions"],
        )
    return rows


def _jsonable(o: Any) -> Any:
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, list | tuple):
        return [_jsonable(v) for v in o]
    if isinstance(o, float | np.floating):
        v = float(o)
        return round(v, 6) if math.isfinite(v) else None
    if isinstance(o, np.integer):
        return int(o)
    if isinstance(o, np.bool_):
        return bool(o)
    if isinstance(o, date):
        return o.isoformat()
    return o


def main(argv: Sequence[str] | None = None) -> int:
    """Command line: ``--signals`` computes the signals only (no price is read)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    ap.add_argument("--signals", action="store_true", help="signals only; no price is read")
    args = ap.parse_args(argv)
    t0 = time.time()
    desk = desk_cost.load()
    sp = run_sptone(desk, signals_only=args.signals)
    print(f"SPTONE done {time.time() - t0:.0f}s", file=sys.stderr)
    fl = run_fails(desk, signals_only=args.signals)
    print(f"FAILS done {time.time() - t0:.0f}s", file=sys.stderr)
    if args.signals:
        print(json.dumps(_jsonable({"SPTONE-1": sp["signal"], "FAILS-1": fl["signal"]}), indent=1))
        print(json.dumps(LOADED, indent=1))
        return 0
    zn = futures_marks("ZN")
    eom = eom_proxy(zn)
    cw1, cw1_sharpe = clockwf1_book()
    print(f"CLOCKWF-1 done {time.time() - t0:.0f}s", file=sys.stderr)
    code = code_hash()
    out_sp = card_results("SPTONE-1", sp, FUT_WINDOWS, eom, cw1)
    out_fl = card_results("FAILS-1", fl, CASH_WINDOWS, eom, cw1)
    if max(LOADED.values()) > LAST_READABLE.isoformat():
        msg = "seal breached"
        raise SealError(msg)
    results = {
        "build": BUILD,
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "code_sha256": code,
        "lexicon_sha256": lexicon_hash(),
        "frozen_clockwf1_sha256": FROZEN_SHA256,
        "rulings": RULINGS,
        "lexicon": LEXICON,
        "seal": {"latest_date_loaded": dict(LOADED), "last_readable": LAST_READABLE.isoformat()},
        "clockwf1": {
            "test_years": list(CW1_YEARS),
            "sessions": len(cw1),
            "sharpe_2019_2024": cw1_sharpe,
        },
        "SPTONE-1": out_sp,
        "FAILS-1": out_fl,
        "runtime_s": round(time.time() - t0, 1),
    }
    (OUT / "results.json").write_text(json.dumps(_jsonable(results), indent=1) + "\n")
    rows = trial_rows(out_sp, code) + trial_rows(out_fl, code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    for card in (out_sp, out_fl):
        for arm, a in card["arms"].items():
            line = [card["card"], arm]
            for w in ("development", "validation", "recent"):
                s = a["windows"][w]
                line.append(
                    f"{w[:3]} n={s['trades']} g={s['gross_bp_per_trade']:.3f} "
                    f"net={s['net_bp_per_trade']:.3f} t={s['floored_t']:.2f}"
                )
            line.append(f"corr={a['corr_clockwf1_2019_2024']:.3f}")
            print(" | ".join(line), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
