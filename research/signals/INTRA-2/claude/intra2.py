"""INTRA-2 round 1 (Claude): event-local walk-forward ridge forecast of ZN after scheduled events.

Pre-registration (binding): ``research/signals/INTRA-2/README.md``; brief:
``runs/briefs/intra2_r1_claude.md``. Development data only (extract ``data/studies/intra1``,
sessions 2010-06-07..2018-12-31). Every reading of the README that needed a choice is listed in
``READINGS`` below and copied into ``REPORT.md``.

Run (from the worktree):
``USTALPHA_DATA_DIR=<intra1 extract> uv run --locked python \
    research/signals/INTRA-2/claude/intra2.py``

Writes next to this file: ``events.csv`` (dates and times only), ``matrix_summary.csv`` (raw
inputs on kept events, per year), ``results.json``, ``trials.jsonl`` and ``REPORT.md``. Money is
written only as multiples of the desk round trip at USD 3k DV01 (the cost itself is never written).

Signs. ``y_h`` and every ``rx_*`` of a Treasury root are yield changes in bp, positive = yield up
(price down): ``-(P1 / P0 - 1) x 1e4 / duration``. A forecast ``f > 0`` predicts a yield rise, so
the trade is SHORT ZN and its gross P&L in yield bp per unit DV01 is ``sign(f) x y_h`` (a long ZN
position earns ``-y_h``).

Event clock (New York minutes; a one-minute bar is stamped at its start and known at its close):
reaction from the close of the bar starting at e-1 (time e) to the close of the bar starting at
e+1 (time e+2); decision at e+2; fill at the close of the bar starting at e+2 (time e+3); exit at
the close of the bar starting at e+2+h (time e+3+h).
"""

import hashlib
import itertools
import json
import math
import re
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time
from pathlib import Path
from typing import Any, Final, Self
from zoneinfo import ZoneInfo

import numpy as np
import numpy.typing as npt
import pandas as pd
from scipy.stats import rankdata
from sklearn.linear_model import Ridge

from ustalpha.config import DATA_DIR
from ustalpha.eval import desk_cost
from ustalpha.ta import bars as tabars
from ustalpha.ta.stats import nw_t

type F64 = npt.NDArray[np.float64]
type I64 = npt.NDArray[np.int64]
type B = npt.NDArray[np.bool_]

OUT: Final = Path(__file__).resolve().parent
NY: Final = ZoneInfo("America/New_York")
RUN_ID: Final = "intra2-claude-r1-20261207"
DEV_START: Final = date(2010, 6, 7)
DEV_END: Final = date(2018, 12, 31)
TUNE_YEARS: Final = (2016, 2017, 2018)
HORIZONS: Final = (15, 30)
CS: Final = (0.001, 0.01, 0.1, 1.0, 10.0)
DURATION: Final[dict[str, float]] = {"ZT": 1.9, "ZF": 4.1, "ZN": 6.3, "ZB": 13.5}
YIELD_ROOTS: Final = ("ZN", "ZT", "ZF", "ZB")
XA_ROOTS: Final = ("ES", "NQ", "CL", "GC", "6E", "6J")
REPLICA_ROOTS: Final = ("ZF", "ZB")
DV01_K: Final = 3.0
SEED: Final = 20261207
DRAWS: Final = 2000
NW_LAG: Final = 5
MIN_NS: Final = 60_000_000_000
LAST_EXIT_START: Final = 14 * 60 + 59  # an exit bar may start at 14:59 at the latest
ON_END: Final = 8 * 60 + 20  # overnight range ends at 08:20
HALF_DAY_FROM: Final = 14 * 60  # no ZN bar starting 14:00-14:59 -> half day
VOL_LOOKBACK: Final = 20
VOL_MIN: Final = 1
RV_LOOKBACK: Final = 20
RV_MIN: Final = 1
TARGET_SD_DDOF = 0  # event-type target sd (reconciliation: ddof 0, as the input z-scores)
SECONDARY_K: Final = 3.0
STRESS_MULT: Final = 2.0

TYPES: Final = ("bls", "auction", "fomc")
INPUTS: Final = (
    # A. reaction
    "rx_ZN",
    "rx_ZT",
    "rx_ZF",
    "rx_ZB",
    "rx_ZN_abs",
    "agree_TFN",
    "twist_TB",
    "vol_rx_rel",
    # B. cross-asset reaction
    "rx_ES",
    "rx_NQ",
    "rx_CL",
    "rx_GC",
    "rx_6E",
    "rx_6J",
    # C. pre-event
    "pre30_ZN",
    "presett_ZN",
    "pre30_ES",
    # D. state
    "rv60_rel",
    "on_range_bp",
    # E. event description
    "is_bls",
    "is_auction",
    "is_fomc",
    "is_nfp",
    "is_cpi",
    "auc_tenor_y",
    "auc_reopen",
    "fomc_sep",
    "fomc_pc",
    "n_prior_events",
    "rx_ZN_x_bls",
    "rx_ZN_x_auction",
    "rx_ZN_x_fomc",
)
M0_INPUTS: Final = ("rx_ZN",)

READINGS: Final = """\
1. **Sister conventions.** The README says INTRA-1's conventions apply unless it says otherwise; I
   read only `research/signals/INTRA-1/README.md` (a pre-registration, not a study folder) for that,
   and nothing else under `research/signals/` except the allowed TA-SCAN loader.
2. **Event minute and clock.** e is the New York minute of the calendar time. Reaction = close of
   the bar starting e-1 (price at time e) to the close of the bar starting e+1 (time e+2). Decision
   e+2, fill at the close of the bar starting e+2 (time e+3), exit at the close of the bar starting
   e+2+h (time e+3+h). "Exit after 14:59" is read as: the exit bar starts after 14:59 (an exit at
   the 15:00 mark itself is allowed). It never binds in 2010-2018 (latest exit bar 14:47).
3. **Same-minute events are one event.** Two calendar rows of the same type at the same minute are
   merged (event_id is date-minute-type): kind joins the codes with "+", the auction tenor is the
   longer one and the reopening flag is set if either is a reopening. Only 2016-09-12 (3-year and
   10-year reopening, both listed at 01:00 PM in the calendar) is merged; no two BLS rows share a
   date. Doubt: the 3-year auction usually closes at 11:30; the calendar is followed.
4. **Overlap rule.** Holding windows are taken at h = 30 (the longest horizon), so one event list
   serves both horizons. A later event is skipped only if its fill is strictly before the exit of
   the last kept event (touching windows, exit = next fill, are allowed). It never binds here.
5. **Drop order** (first reason wins): no ZN session that day; ZN roll on the day (front contract
   differs from the previous session's); half day (no ZN bar starting 14:00-14:59 New York); exit
   after 14:59; a missing ZN bar at e-1, e+1, e+2, e+17 or e+32 (all five are required so the event
   list is the same for both horizons); overlap. The roll day is computed from `rolls.parquet`
   front ids (front differs from the previous session's). The half-day test flags holiday
   sessions with an early halt and the Good Fridays with an NFP release (2012-04-06, 2015-04-03);
   July 3 sessions trade to 17:00 in the data and are kept. Data gap: the extract has no ZN
   session on 2014-10-03 (an NFP day), so that event is dropped as "no_zn_session"; 2017-04-14
   (CPI on Good Friday) has no session either.
6.**Auctions.** Calendar rows with security type Note or Bond, not TIPS, not FRN, competitive close
   01:00 PM. Tenor in years is the calendar term in decimal years, years + months / 12
   (9y10m -> 9.833; reconciled with Codex); reopening from the calendar flag. Auction rows
   closing at 11:30 are not events.
7. **FOMC.** Rows with scheduled = 1 at `statement_et`; `fomc_sep` from the `sep` column;
   `fomc_pc` = a press-conference time is listed.
8. **Returns.** Treasury roots: simple price return x 1e4 / duration, sign flipped to yield
   (README); cross-asset roots: log return x 1e4 (brief). Prices are the close of the last
   front-contract bar of the same session closing at or before the time (as-of); ZN reaction, fill
   and exit bars must exist exactly.
9. **pre30.** "From e-30 to e-1 (bar closes)" is read as the close of the bar starting at e-30 to
   the close of the bar starting at e-1 (29 minutes, ending at time e).
10. **presett_ZN.** From the close of the 14:59 bar of the previous ZN session (fallback: the last
   bar starting 14:00-14:59 of that session, PROCESS 2b C1) to the close of the bar starting at e-1.
11. **vol_rx_rel.** ZN volume of the two bars starting at e and e+1 (the reaction window), divided
   by the median of the same measure over the previous 20 candidate events of the same type
   (kept or not; the window counts events, the median uses those with a value; whatever history
   exists during warm-up, so only the first event of each type is missing). A missing minute bar
   is a minute without trades and counts as volume 0; a day without a ZN session has no value.
   (Reconciled with Codex: candidate history and warm-up adopted from Codex.)
12. **rv60_rel.** Square root of the sum of squared one-minute ZN yield changes on the as-of grid of
   closes at e-60, e-59, ..., e (60 changes), divided by the median of the same measure at the same
   New York minute over the previous 20 ZN sessions (median of those with a value, any number
   during warm-up; reconciled with Codex). No exact endpoint bar is required: the grid uses the
   as-of rule of reading 8.
13. **on_range_bp.** (max high / min low - 1) x 1e4 / 6.3 (the README's price-return
   conversion; reconciled with Codex) over the ZN bars of the session that start before 08:20
   New York (the session opens at 18:00, 18:30 in 2010, the previous evening).
14. **n_prior_events.** Number of candidate events (any type, kept or not) at earlier minutes of the
   same date.
15. **Interactions** are raw rx_ZN times each type dummy, then winsorised and z-scored like every
   input. Dummies are winsorised too (no effect: their 1st/99th percentiles are 0 and 1).
16. **Standardisation.** Per fit: 1st/99th percentiles (numpy linear interpolation) and mean and sd
   (ddof = 0) of the training rows, NaN ignored; a missing value becomes 0 after z-scoring; an input
   with sd 0 after winsorising is set to 0. The target is divided by its event-type sd (ddof = 0)
   in the training rows; the forecast in bp is the fitted value times that sd. The target is not
   winsorised.
17. **Ridge.** `sklearn.linear_model.Ridge(alpha = c x n_train, fit_intercept=True)` on the scaled
   target. The trade threshold is the median of |in-sample fitted forecast| in bp of the same fit.
18. **c choice.** Per horizon, the c with the highest pooled 2016-2018 out-of-sample IC (ties to the
   larger c). M0 is run at every c and compared with the full model at the same c.
19. **Bootstrap.** Calendar weeks (Monday to Sunday) are resampled with replacement, as many as the
   window holds; 2,000 draws, seed 20261207; t = IC / sd of the bootstrap ICs.
20. **Money.** Event-day P&L = sum of net P&L of the trades of a date with at least one kept event
   (no trade = 0); NW t with 5 lags over event-days in date order. Shown only as multiples of the
   ZN round trip at USD 3k DV01 (RT).
21. **ZF and ZB replication.** The frozen pipeline (same inputs, same c per horizon) with the
   target and cost switched to ZF (duration 4.1) or ZB (13.5); events of a ZF/ZB roll day or
   missing a ZF/ZB fill/exit bar are dropped for that root. M0 there is still rx_ZN only.
22. **Not done.** The correlation of event-day P&L with FOMC-1, AUC-1 and OPS-1 needs their
   ledgers, which the brief puts out of reach (independence); left to Claude at intake. The
   regime table of PROCESS 2c is the per-year table of 2016-2018 (the only out-of-sample years).
"""


# ---------------------------------------------------------------------------------------------
# Time helpers and the event clock
# ---------------------------------------------------------------------------------------------


def ny_ns(day: date, minute: int) -> int:
    """UTC nanoseconds of New York ``day`` at ``minute`` after midnight."""
    ts = pd.Timestamp(datetime.combine(day, time(minute // 60, minute % 60)), tz=NY)
    return int(ts.tz_convert("UTC").value)


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """Times (UTC ns) of one event; a bar starting at s closes (and is known) at s + 1 minute."""

    e_ns: int  # event minute = close of the bar starting at e-1 (reaction start)
    decision_ns: int  # close of the bar starting at e+1 (reaction end, decision)
    fill_ns: int  # close of the bar starting at e+2
    exit_ns: Mapping[int, int]  # h -> close of the bar starting at e+2+h
    bars_needed: tuple[int, ...]  # start times (ns) of the ZN bars that must exist

    @classmethod
    def of(cls, day: date, minute: int, horizons: Sequence[int] = HORIZONS) -> Self:
        """The clock of an event at New York ``minute`` of ``day``."""
        e = ny_ns(day, minute)
        exits = {h: e + (3 + h) * MIN_NS for h in horizons}
        starts = (e - MIN_NS, e + MIN_NS, e + 2 * MIN_NS, *(e + (2 + h) * MIN_NS for h in horizons))
        return cls(
            e_ns=e,
            decision_ns=e + 2 * MIN_NS,
            fill_ns=e + 3 * MIN_NS,
            exit_ns=exits,
            bars_needed=starts,
        )


def exit_bar_start_minute(minute: int, h: int) -> int:
    """New York minute at which the exit bar of horizon ``h`` starts."""
    return minute + 2 + h


# ---------------------------------------------------------------------------------------------
# Bars
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Panel:
    """One root's front-contract one-minute bars as arrays sorted by close time."""

    root: str
    close_ns: I64  # bar close (start + 1 minute), UTC ns
    sess: I64  # session date ordinal
    close: F64
    high: F64
    low: F64
    volume: F64

    @classmethod
    def from_minutes(cls, root: str, mins: pd.DataFrame) -> Self:
        """From ``ustalpha.ta.bars.minute_bars`` output (index = close time)."""
        sd = pd.to_datetime(pd.Series(mins["session_date"].to_numpy()))
        return cls(
            root=root,
            close_ns=pd.DatetimeIndex(mins.index).as_unit("ns").asi8.astype(np.int64),
            sess=np.asarray([d.toordinal() for d in sd.dt.date], dtype=np.int64),
            close=mins["close"].to_numpy(dtype=np.float64),
            high=mins["high"].to_numpy(dtype=np.float64),
            low=mins["low"].to_numpy(dtype=np.float64),
            volume=mins["volume"].to_numpy(dtype=np.float64),
        )

    def asof(self, t_ns: I64, sess: I64) -> F64:
        """Close of the last bar closing at or before ``t`` in session ``sess`` (NaN if none)."""
        i = np.searchsorted(self.close_ns, t_ns, side="right") - 1
        j = np.maximum(i, 0)
        ok = (i >= 0) & (self.sess[j] == sess)
        return np.where(ok, self.close[j], np.nan)

    def has_bar(self, start_ns: I64, sess: I64) -> B:
        """Whether a bar starting exactly at ``start_ns`` exists in session ``sess``."""
        t = start_ns + MIN_NS
        i = np.searchsorted(self.close_ns, t, side="left")
        j = np.minimum(i, len(self.close_ns) - 1)
        return np.asarray(
            (i < len(self.close_ns)) & (self.close_ns[j] == t) & (self.sess[j] == sess)
        )

    def volume_between(self, lo_ns: I64, hi_ns: I64, sess: I64) -> F64:
        """Sum of volume of the session's bars closing in ``(lo, hi]``."""
        out = np.zeros(len(lo_ns), dtype=np.float64)
        a = np.searchsorted(self.close_ns, lo_ns, side="right")
        b = np.searchsorted(self.close_ns, hi_ns, side="right")
        for k in range(len(lo_ns)):
            sl = slice(int(a[k]), int(b[k]))
            m = self.sess[sl] == sess[k]
            out[k] = float(self.volume[sl][m].sum())
        return out

    def session_range(self, sess: I64, until_ns: I64) -> tuple[F64, F64]:
        """Max high and min low of the session's bars closing at or before ``until``."""
        first = np.searchsorted(self.sess, sess, side="left")
        last = np.searchsorted(self.close_ns, until_ns, side="right")
        hi = np.full(len(sess), np.nan)
        lo = np.full(len(sess), np.nan)
        for k in range(len(sess)):
            sl = slice(int(first[k]), int(last[k]))
            m = self.sess[sl] == sess[k]
            if m.any():
                hi[k] = float(self.high[sl][m].max())
                lo[k] = float(self.low[sl][m].min())
        return hi, lo


def yield_bp(p0: F64, p1: F64, duration: float) -> F64:
    """Yield change in bp implied by a price move p0 -> p1 (positive = yield up)."""
    return np.asarray(-(p1 / p0 - 1.0) * 1e4 / duration, dtype=np.float64)


def log_bp(p0: F64, p1: F64) -> F64:
    """Log return x 1e4."""
    return np.asarray(np.log(p1 / p0) * 1e4, dtype=np.float64)


# ---------------------------------------------------------------------------------------------
# Data loading (development extract only)
# ---------------------------------------------------------------------------------------------


def load_front(root: str) -> dict[date, int]:
    """Session -> front instrument id (``rolls.parquet``), development sessions only."""
    r = pd.read_parquet(DATA_DIR / "rolls.parquet")
    rr = r.loc[(r["root"] == root) & r["front_id"].notna()]
    days = pd.to_datetime(rr["session_date"]).dt.date
    keep = (days >= DEV_START) & (days <= DEV_END)
    return dict(zip(days[keep], rr.loc[keep, "front_id"].astype(np.int64), strict=True))


def load_panel(root: str) -> Panel:
    """One root's front-contract minute bars from the extract (fails if beyond 2018-12-31)."""
    raw = pd.read_parquet(
        DATA_DIR / "bars_1m" / f"root={root}" / "part.parquet", columns=list(tabars.RAW_COLS)
    )
    sd = pd.to_datetime(raw["session_date"]).dt.date
    if sd.max() > DEV_END:
        msg = f"{root}: the extract holds sessions after {DEV_END}"
        raise ValueError(msg)
    raw = raw.assign(session_date=sd)
    mins = tabars.minute_bars(tabars.front_only(raw, load_front(root)))
    return Panel.from_minutes(root, mins)


def load_calendars() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """BLS, coupon auction and FOMC calendars, rows after 2018-12-31 removed on read."""
    cal = DATA_DIR / "calendars"
    bls = pd.read_csv(cal / "us_bls_0830.csv", dtype=str)
    auc = pd.read_csv(cal / "coupon_auctions_to_2018.csv", dtype=str)
    fomc = pd.read_csv(cal / "fomc_events.csv", dtype=str)
    end = DEV_END.isoformat()
    return (
        bls.loc[bls["date"] <= end],
        auc.loc[auc["auction_date"] <= end],
        fomc.loc[fomc["date"] <= end],
    )


def round_trip_bp(root: str) -> float:
    """Desk-v1 round trip at USD 3k DV01 per order (yield bp; never written out)."""
    cost = desk_cost.parse((DATA_DIR / "desk_cost.toml").read_text())
    return cost[root].round_trip_bp(DV01_K)


# ---------------------------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------------------------

_TERM = re.compile(r"(\d+)-Year(?: (\d+)-Month)?")


def tenor_years(term: str) -> float:
    """Auction term in decimal years: ``9-Year 10-Month`` -> 9.8333."""
    m = _TERM.fullmatch(term.strip())
    if m is None:
        msg = f"unparsed security term {term!r}"
        raise ValueError(msg)
    months = int(m.group(2) or 0)
    return int(m.group(1)) + months / 12


def _hhmm(s: str) -> int:
    t = time.fromisoformat(s.strip())
    return t.hour * 60 + t.minute


def candidate_events(
    bls: pd.DataFrame,
    auctions: pd.DataFrame,
    fomc: pd.DataFrame,
    start: date = DEV_START,
    end: date = DEV_END,
) -> pd.DataFrame:
    """Every candidate event in ``[start, end]`` (README section 1), one row per date-minute-type.

    Returns:
        Columns ``event_id, type, kind, date, minute, e_ny, auc_tenor_y, auc_reopen, fomc_sep,
        fomc_pc, n_prior_events``, sorted by time.
    """
    rows: list[dict[str, Any]] = []
    b = bls.assign(minute=[_hhmm(s) for s in bls["time_et"]])
    for (d, mi), g in b.groupby(["date", "minute"], sort=True):
        kinds = sorted(set(g["event"]))
        rows.append(
            {
                "type": "bls",
                "kind": "+".join(kinds),
                "date": date.fromisoformat(str(d)),
                "minute": int(str(mi)),
                "auc_tenor_y": 0.0,
                "auc_reopen": 0.0,
                "fomc_sep": 0.0,
                "fomc_pc": 0.0,
            }
        )
    a = auctions.loc[
        auctions["security_type"].isin(["Note", "Bond"])
        & (auctions["inflation_index_security"] == "No")
        & (auctions["floating_rate"] == "No")
        & (auctions["closing_time_comp"].str.strip() == "01:00 PM")
    ]
    for d, g in a.groupby("auction_date", sort=True):
        tenors = [tenor_years(t) for t in g["security_term"]]
        rows.append(
            {
                "type": "auction",
                "kind": "+".join(f"{round(t)}y" for t in sorted(tenors)),
                "date": date.fromisoformat(str(d)),
                "minute": 13 * 60,
                "auc_tenor_y": float(max(tenors)),
                "auc_reopen": float((g["reopening"] == "Yes").any()),
                "fomc_sep": 0.0,
                "fomc_pc": 0.0,
            }
        )
    f = fomc.loc[fomc["scheduled"].astype(str).str.strip() == "1"]
    for _, r in f.iterrows():
        pc = r["press_conference_et"]
        rows.append(
            {
                "type": "fomc",
                "kind": "fomc",
                "date": date.fromisoformat(str(r["date"])),
                "minute": _hhmm(str(r["statement_et"])),
                "auc_tenor_y": 0.0,
                "auc_reopen": 0.0,
                "fomc_sep": float(str(r["sep"]).strip() == "1"),
                "fomc_pc": float(isinstance(pc, str) and pc.strip() != ""),
            }
        )
    ev = pd.DataFrame(rows)
    ev = ev.loc[(ev["date"] >= start) & (ev["date"] <= end)]
    ev = ev.sort_values(["date", "minute", "type"], kind="stable").reset_index(drop=True)
    ev["e_ny"] = [
        f"{d.isoformat()} {m // 60:02d}:{m % 60:02d}"
        for d, m in zip(ev["date"], ev["minute"], strict=True)
    ]
    ev["event_id"] = [
        f"{d:%Y%m%d}-{m // 60:02d}{m % 60:02d}-{t}"
        for d, m, t in zip(ev["date"], ev["minute"], ev["type"], strict=True)
    ]
    if not ev["event_id"].is_unique:
        msg = "duplicate event ids"
        raise ValueError(msg)
    ev["n_prior_events"] = (
        ev.groupby("date")["minute"].rank(method="min").astype(float) - 1.0
    ).to_numpy()
    return ev


def overlap_skips(fill_ns: Sequence[int], exit_ns: Sequence[int], alive: Sequence[bool]) -> B:
    """Events (in time order) skipped because their hold overlaps the last kept event's hold.

    An event is skipped if its fill is strictly before the exit of the last kept (alive and not
    skipped) event; events not ``alive`` are ignored.
    """
    out = np.zeros(len(fill_ns), dtype=bool)
    last_exit = np.iinfo(np.int64).min
    for k, (f, x, a) in enumerate(zip(fill_ns, exit_ns, alive, strict=True)):
        if not a:
            continue
        if f < last_exit:
            out[k] = True
        else:
            last_exit = x
    return out


def zn_day_flags(zn: Panel) -> tuple[set[int], I64]:
    """Half days (session ordinals without a ZN bar starting 14:00-14:59 NY) and the ZN sessions."""
    sessions = np.unique(zn.sess)
    days = [date.fromordinal(int(s)) for s in sessions]
    lo = np.asarray([ny_ns(d, HALF_DAY_FROM) for d in days], dtype=np.int64) + MIN_NS
    hi = np.asarray([ny_ns(d, 15 * 60) for d in days], dtype=np.int64)
    a = np.searchsorted(zn.close_ns, lo, side="left")
    b = np.searchsorted(zn.close_ns, hi, side="right")
    half = {int(s) for s, x, y in zip(sessions, a, b, strict=True) if y <= x}
    return half, sessions


def roll_days(front: Mapping[date, int]) -> set[int]:
    """Sessions whose front contract differs from the previous session's."""
    days = sorted(front)
    return {d.toordinal() for p, d in itertools.pairwise(days) if front[d] != front[p]}


def apply_drops(ev: pd.DataFrame, zn: Panel, rolls: set[int], half: set[int]) -> pd.DataFrame:
    """Add ``kept``, ``drop_reason``, ``sess``, ``fill_ns`` and ``exit30_ns`` (README section 1)."""
    sessions = set(np.unique(zn.sess).tolist())
    reason: list[str] = []
    fills: list[int] = []
    exits: list[int] = []
    hmax = max(HORIZONS)
    for d, m in zip(ev["date"], ev["minute"], strict=True):
        s = d.toordinal()
        c = Clock.of(d, m)
        fills.append(c.fill_ns)
        exits.append(c.exit_ns[hmax])
        if s not in sessions:
            reason.append("no_zn_session")
        elif s in rolls:
            reason.append("zn_roll_day")
        elif s in half:
            reason.append("half_day")
        elif exit_bar_start_minute(m, hmax) > LAST_EXIT_START:
            reason.append("exit_after_1459")
        elif not zn.has_bar(
            np.asarray(c.bars_needed, dtype=np.int64),
            np.full(len(c.bars_needed), s, dtype=np.int64),
        ).all():
            reason.append("missing_zn_bar")
        else:
            reason.append("")
    alive = [r == "" for r in reason]
    skip = overlap_skips(fills, exits, alive)
    reason = ["overlap" if k else r for r, k in zip(reason, skip.tolist(), strict=True)]
    return ev.assign(
        sess=[d.toordinal() for d in ev["date"]],
        fill_ns=fills,
        exit30_ns=exits,
        kept=[r == "" for r in reason],
        drop_reason=reason,
    )


# ---------------------------------------------------------------------------------------------
# Inputs and targets
# ---------------------------------------------------------------------------------------------


def _prior_median(values: F64, groups: Sequence[str], lookback: int, min_n: int) -> F64:
    """Median of the finite values among the previous ``lookback`` rows of the same group.

    The window counts rows (events), missing ones included; NaN below ``min_n`` finite values.
    """
    out = np.full(len(values), np.nan)
    hist: dict[str, list[float]] = {}
    for k, (v, g) in enumerate(zip(values.tolist(), groups, strict=True)):
        h = hist.setdefault(g, [])
        prev = np.asarray(h[-lookback:], dtype=np.float64)
        prev = prev[np.isfinite(prev)]
        if len(prev) >= min_n:
            out[k] = float(np.median(prev))
        h.append(v)
    return out


def reaction_volume(ev: pd.DataFrame, zn: Panel) -> F64:
    """ZN volume of the bars starting at e and e+1 (a missing bar traded 0; no session -> NaN)."""
    sess = ev["sess"].to_numpy(dtype=np.int64)
    e = np.asarray(
        [ny_ns(d, m) for d, m in zip(ev["date"], ev["minute"], strict=True)], dtype=np.int64
    )
    vol = zn.volume_between(e, e + 2 * MIN_NS, sess)
    has_session = np.isin(sess, zn.sess)
    return np.asarray(np.where(has_session, vol, np.nan), dtype=np.float64)


def vol_rx_rel(ev: pd.DataFrame, history: pd.DataFrame, zn: Panel) -> F64:
    """Reaction volume over the median of the previous 20 candidate events of the same type.

    ``history`` holds every candidate event (kept or not) in time order and includes the rows of
    ``ev``; rows are matched on (date, minute, type).
    """
    h = history.reset_index(drop=True)
    vol = reaction_volume(h, zn)
    rel = vol / _prior_median(vol, list(h["type"]), VOL_LOOKBACK, VOL_MIN)
    keys = zip(h["date"], h["minute"], h["type"], strict=True)
    look = dict(zip(keys, rel.tolist(), strict=True))
    return np.asarray(
        [look[k] for k in zip(ev["date"], ev["minute"], ev["type"], strict=True)],
        dtype=np.float64,
    )


def rv60(zn: Panel, sess: I64, end_ns: I64) -> F64:
    """sqrt(sum of squared 1-minute ZN yield changes) on the as-of grid end-60 .. end (bp)."""
    grid = end_ns[:, None] + (np.arange(-60, 1, dtype=np.int64) * MIN_NS)[None, :]
    px = zn.asof(grid.ravel(), np.repeat(sess, 61)).reshape(grid.shape)
    dy = yield_bp(px[:, :-1], px[:, 1:], DURATION["ZN"])
    ok = np.isfinite(dy)
    ss = np.where(ok, dy, 0.0) ** 2
    return np.where(ok.any(axis=1), np.sqrt(ss.sum(axis=1)), np.nan)


def rv60_rel(zn: Panel, ev: pd.DataFrame, zn_sessions: I64) -> F64:
    """ZN rv60 before e divided by its median at the same minute over the previous 20 sessions."""
    out = np.full(len(ev), np.nan)
    for minute in sorted(set(ev["minute"].tolist())):
        rows = np.flatnonzero(ev["minute"].to_numpy() == minute)
        need_pos = np.searchsorted(zn_sessions, ev["sess"].to_numpy(dtype=np.int64)[rows])
        lo = max(int(need_pos.min()) - RV_LOOKBACK, 0)
        hi = int(need_pos.max()) + 1
        ss = zn_sessions[lo:hi]
        ends = np.asarray([ny_ns(date.fromordinal(int(s)), minute) for s in ss], dtype=np.int64)
        rv = rv60(zn, ss, ends)
        for r, p in zip(rows.tolist(), need_pos.tolist(), strict=True):
            q = p - lo  # position of the event's session in ss (if it is a ZN session)
            today = rv[q] if q < len(ss) and ss[q] == ev["sess"].iloc[r] else np.nan
            prev = rv[max(q - RV_LOOKBACK, 0) : q]
            prev = prev[np.isfinite(prev)]
            if len(prev) >= RV_MIN and math.isfinite(today):
                med = float(np.median(prev))
                out[r] = today / med if med > 0 else np.nan
    return out


def build_inputs(
    ev: pd.DataFrame,
    panels: Mapping[str, Panel],
    zn_sessions: I64,
    history: pd.DataFrame | None = None,
) -> pd.DataFrame:
    """Raw inputs (README section 1, blocks A-E) of kept events, in ``ev`` order.

    Every value uses only bars closing at or before the decision (close of the bar starting e+1).

    Args:
        ev: kept events in time order (``apply_drops`` output rows with ``kept``).
        panels: front-contract panels of ZN, ZT, ZF, ZB, ES, NQ, CL, GC, 6E, 6J.
        zn_sessions: sorted ZN session ordinals (previous-session lookups).
        history: every candidate event in time order (the vol_rx_rel denominator); ``ev``
            itself when omitted.

    Returns:
        Frame indexed like ``ev`` with the columns of ``INPUTS`` (NaN = missing).
    """
    sess = ev["sess"].to_numpy(dtype=np.int64)
    clocks = [Clock.of(d, m) for d, m in zip(ev["date"], ev["minute"], strict=True)]
    e = np.asarray([c.e_ns for c in clocks], dtype=np.int64)
    dec = np.asarray([c.decision_ns for c in clocks], dtype=np.int64)
    x: dict[str, F64] = {}
    for r in YIELD_ROOTS:
        p = panels[r]
        x[f"rx_{r}"] = yield_bp(p.asof(e, sess), p.asof(dec, sess), DURATION[r])
    for r in XA_ROOTS:
        p = panels[r]
        x[f"rx_{r}"] = log_bp(p.asof(e, sess), p.asof(dec, sess))
    zn = panels["ZN"]
    x["rx_ZN_abs"] = np.abs(x["rx_ZN"])
    signs = np.sign(np.vstack([x["rx_ZT"], x["rx_ZF"], x["rx_ZN"]]))
    same = (signs[0] != 0) & (signs[0] == signs[1]) & (signs[1] == signs[2])
    x["agree_TFN"] = np.where(np.isfinite(signs).all(axis=0), same.astype(float), np.nan)
    x["twist_TB"] = x["rx_ZT"] - x["rx_ZB"]
    x["vol_rx_rel"] = vol_rx_rel(ev, ev if history is None else history, zn)
    # C. pre-event
    t30 = e - 29 * MIN_NS  # close of the bar starting at e-30
    x["pre30_ZN"] = yield_bp(zn.asof(t30, sess), zn.asof(e, sess), DURATION["ZN"])
    x["pre30_ES"] = log_bp(panels["ES"].asof(t30, sess), panels["ES"].asof(e, sess))
    pos = np.searchsorted(zn_sessions, sess)
    prev = np.where(pos > 0, zn_sessions[np.maximum(pos - 1, 0)], -1)
    mark_t = np.asarray(
        [ny_ns(date.fromordinal(int(s)), 15 * 60) if s > 0 else 0 for s in prev], dtype=np.int64
    )
    from_t = (
        np.asarray(
            [ny_ns(date.fromordinal(int(s)), 14 * 60) if s > 0 else 0 for s in prev], dtype=np.int64
        )
        + MIN_NS
    )
    i = np.searchsorted(zn.close_ns, mark_t, side="right") - 1
    j = np.maximum(i, 0)
    mark_ok = (prev > 0) & (i >= 0) & (zn.sess[j] == prev) & (zn.close_ns[j] >= from_t)
    mark = np.where(mark_ok, zn.close[j], np.nan)
    x["presett_ZN"] = yield_bp(mark, zn.asof(e, sess), DURATION["ZN"])
    # D. state
    x["rv60_rel"] = rv60_rel(zn, ev, zn_sessions)
    on_end = np.asarray([ny_ns(d, ON_END) for d in ev["date"]], dtype=np.int64)
    hi, lo = zn.session_range(sess, on_end)
    x["on_range_bp"] = (hi / lo - 1.0) * 1e4 / DURATION["ZN"]
    # E. event description
    typ = ev["type"].to_numpy(dtype=object)
    kind = ev["kind"].astype(str)
    for t in TYPES:
        x[f"is_{t}"] = (typ == t).astype(float)
    x["is_nfp"] = ((typ == "bls") & kind.str.contains("empsit").to_numpy()).astype(float)
    x["is_cpi"] = ((typ == "bls") & kind.str.contains("cpi").to_numpy()).astype(float)
    for col in ("auc_tenor_y", "auc_reopen", "fomc_sep", "fomc_pc", "n_prior_events"):
        x[col] = ev[col].to_numpy(dtype=float)
    for t in TYPES:
        x[f"rx_ZN_x_{t}"] = x["rx_ZN"] * x[f"is_{t}"]
    return pd.DataFrame({k: x[k] for k in INPUTS}, index=ev.index)


def build_targets(
    ev: pd.DataFrame, panel: Panel, duration: float, *, shift: int = 0
) -> pd.DataFrame:
    """Yield change (bp) of ``panel``'s root from the fill to the exit, per horizon (``y_h``).

    Fill and exit prices are the closes of the exact bars starting at e+2(+shift) and
    e+2+h(+shift); a missing bar gives NaN. ``shift`` = 1 is the one-bar-later execution check.
    """
    sess = ev["sess"].to_numpy(dtype=np.int64)
    e = np.asarray(
        [ny_ns(d, m) for d, m in zip(ev["date"], ev["minute"], strict=True)], dtype=np.int64
    )
    fill_start = e + (2 + shift) * MIN_NS
    ok_fill = panel.has_bar(fill_start, sess)
    p0 = np.where(ok_fill, panel.asof(fill_start + MIN_NS, sess), np.nan)
    out = {}
    for h in HORIZONS:
        xs = fill_start + h * MIN_NS
        ok = panel.has_bar(xs, sess)
        p1 = np.where(ok, panel.asof(xs + MIN_NS, sess), np.nan)
        out[f"y_{h}"] = yield_bp(p0, p1, duration)
    return pd.DataFrame(out, index=ev.index)


# ---------------------------------------------------------------------------------------------
# Standardisation, ridge and the walk-forward
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Standardiser:
    """Winsorise at the training 1st/99th percentiles, then z-score with the training moments."""

    lo: F64
    hi: F64
    mean: F64
    sd: F64

    @classmethod
    def fit(cls, x: F64) -> Self:
        """Fit on training rows (NaN ignored; an all-NaN column gets sd 0)."""
        k = x.shape[1]
        lo, hi, mu, sd = (np.zeros(k) for _ in range(4))
        for j in range(k):
            v = x[:, j][np.isfinite(x[:, j])]
            if len(v) == 0:
                continue
            lo[j], hi[j] = np.percentile(v, [1.0, 99.0])
            w = np.clip(v, lo[j], hi[j])
            mu[j], sd[j] = float(w.mean()), float(w.std(ddof=0))
        return cls(lo=lo, hi=hi, mean=mu, sd=sd)

    def transform(self, x: F64) -> F64:
        """Winsorised z-scores; missing -> 0; zero-variance inputs -> 0."""
        w = np.clip(x, self.lo, self.hi)
        safe = np.where(self.sd > 0, self.sd, 1.0)
        z = np.where(self.sd > 0, (w - self.mean) / safe, 0.0)
        return np.asarray(np.where(np.isfinite(z), z, 0.0), dtype=np.float64)


@dataclass(frozen=True, slots=True, kw_only=True)
class FitResult:
    """One annual fit and its out-of-sample forecasts."""

    year: int
    n_train: int
    train_last: date
    coef: F64
    intercept: float
    type_sd: Mapping[str, float]
    threshold_bp: float
    forecast_bp: F64  # test rows
    z_test: F64  # standardised test inputs (for the matrix hash)


def fit_one(
    x_tr: F64,
    y_tr: F64,
    t_tr: Sequence[str],
    x_te: F64,
    t_te: Sequence[str],
    *,
    c: float,
    year: int,
    train_last: date,
) -> FitResult:
    """Fit the ridge on training rows and forecast test rows (yield bp)."""
    st = Standardiser.fit(x_tr)
    z_tr, z_te = st.transform(x_tr), st.transform(x_te)
    t_tr_a = np.asarray(t_tr, dtype=object)
    sds = {t: float(np.std(y_tr[t_tr_a == t], ddof=TARGET_SD_DDOF)) for t in sorted(set(t_tr))}
    s_tr = np.asarray([sds[t] for t in t_tr], dtype=np.float64)
    model = Ridge(alpha=c * len(y_tr), fit_intercept=True)
    model.fit(z_tr, y_tr / s_tr)
    fitted = np.asarray(model.predict(z_tr), dtype=np.float64) * s_tr
    s_te = np.asarray([sds.get(t, float("nan")) for t in t_te], dtype=np.float64)
    fc = np.asarray(model.predict(z_te), dtype=np.float64) * s_te if len(t_te) else np.zeros(0)
    return FitResult(
        year=year,
        n_train=len(y_tr),
        train_last=train_last,
        coef=np.asarray(model.coef_, dtype=np.float64),
        intercept=float(model.intercept_),
        type_sd=sds,
        threshold_bp=float(np.median(np.abs(fitted))),
        forecast_bp=fc,
        z_test=z_te,
    )


def walk_forward(
    data: pd.DataFrame,
    inputs: Sequence[str],
    ycol: str,
    c: float,
    years: Sequence[int] = TUNE_YEARS,
) -> tuple[pd.DataFrame, list[FitResult]]:
    """Annual expanding walk-forward: year Y is forecast by a fit on events dated before Y.

    Args:
        data: kept events with ``date``, ``type``, the ``inputs`` and ``ycol``.
        inputs: input columns.
        ycol: target column (yield bp).
        c: ridge penalty per training event.
        years: predicted calendar years.

    Returns:
        Predictions (``event_id``-aligned rows of the predicted years with ``forecast_bp``,
        ``threshold_bp``, ``fit_year``) and the fits.
    """
    year = np.asarray([d.year for d in data["date"]], dtype=np.int64)
    y = data[ycol].to_numpy(dtype=np.float64)
    x = data.loc[:, list(inputs)].to_numpy(dtype=np.float64)
    types = list(data["type"])
    preds: list[pd.DataFrame] = []
    fits: list[FitResult] = []
    for yr in years:
        tr = (year < yr) & np.isfinite(y)
        te = (year == yr) & np.isfinite(y)
        last = max(d for d, k in zip(data["date"], tr, strict=True) if k)
        fr = fit_one(
            x[tr],
            y[tr],
            [t for t, k in zip(types, tr, strict=True) if k],
            x[te],
            [t for t, k in zip(types, te, strict=True) if k],
            c=c,
            year=int(yr),
            train_last=last,
        )
        fits.append(fr)
        preds.append(
            pd.DataFrame(
                {"forecast_bp": fr.forecast_bp, "threshold_bp": fr.threshold_bp, "fit_year": yr},
                index=data.index[te],
            )
        )
    return pd.concat(preds), fits


# ---------------------------------------------------------------------------------------------
# Statistics
# ---------------------------------------------------------------------------------------------


def spearman(a: F64, b: F64) -> float:
    """Spearman rank correlation (average ranks); NaN below 3 values or with a constant side."""
    if len(a) < 3:
        return math.nan
    ra, rb = rankdata(a), rankdata(b)
    if ra.std() == 0 or rb.std() == 0:
        return math.nan
    return float(np.corrcoef(ra, rb)[0, 1])


def week_keys(days: Sequence[date]) -> I64:
    """Calendar week (Monday) ordinal of each date."""
    return np.asarray([d.toordinal() - d.weekday() for d in days], dtype=np.int64)


def ic_boot(
    f: F64, y: F64, days: Sequence[date], draws: int = DRAWS, seed: int = SEED
) -> dict[str, float]:
    """IC with the calendar-week block bootstrap standard error and t."""
    ic = spearman(f, y)
    wk = week_keys(days)
    uniq, inv = np.unique(wk, return_inverse=True)
    members = [np.flatnonzero(inv == k) for k in range(len(uniq))]
    rng = np.random.default_rng(seed)
    boot = np.empty(draws)
    for b in range(draws):
        pick = rng.integers(0, len(uniq), size=len(uniq))
        idx = np.concatenate([members[k] for k in pick])
        boot[b] = spearman(f[idx], y[idx])
    se = float(np.nanstd(boot, ddof=1))
    return {
        "ic": ic,
        "se": se,
        "t": ic / se if se > 0 else math.nan,
        "n": len(f),
        "weeks": len(uniq),
    }


def trades_frame(
    pred: pd.DataFrame, y: F64, rt: float, *, rule: str = "primary", cost_mult: float = 1.0
) -> pd.DataFrame:
    """Per-event trade outcome in yield bp: ``trade`` flag, ``gross``, ``net`` (0 if no trade).

    ``rule``: ``primary`` (|f| >= median |in-sample fitted|) or ``secondary`` (|f| >= 3 RT).
    """
    f = pred["forecast_bp"].to_numpy(dtype=np.float64)
    thr = pred["threshold_bp"].to_numpy(dtype=np.float64) if rule == "primary" else SECONDARY_K * rt
    trade = (np.abs(f) >= thr) & (f != 0) & np.isfinite(y)
    gross = np.where(trade, np.sign(f) * y, 0.0)
    net = np.where(trade, gross - cost_mult * rt, 0.0)
    side = np.where(trade, -np.sign(f), 0.0)  # +1 = long ZN (forecast: yield down)
    return pd.DataFrame(
        {"trade": trade, "side": side, "gross": gross, "net": net}, index=pred.index
    )


def money(tf: pd.DataFrame, days: Sequence[date], rt: float, n_years: float) -> dict[str, Any]:
    """Money statistics in round-trip multiples (RT) from a ``trades_frame``."""
    t = tf.loc[tf["trade"].to_numpy(dtype=bool)]
    g = t["gross"].to_numpy(dtype=np.float64)
    n = t["net"].to_numpy(dtype=np.float64)
    daily = tf.groupby(pd.Index(list(days), name="date"))["net"].sum().sort_index()
    dn = daily.to_numpy(dtype=np.float64)
    order = np.sort(dn)[::-1]
    ex5 = order[5:] if len(order) > 5 else np.zeros(0)
    pos_total = float(dn.sum())
    return {
        "events": len(tf),
        "trades": len(t),
        "trades_per_year": len(t) / n_years,
        "hit_rate_gross": float((g > 0).mean()) if len(g) else math.nan,
        "long_share": float((t["side"] > 0).mean()) if len(t) else math.nan,
        "gross_per_trade_rt": float(g.mean() / rt) if len(g) else math.nan,
        "gross_trade_t": nw_t(g, NW_LAG) if len(g) > 2 else math.nan,
        "net_per_trade_rt": float(n.mean() / rt) if len(n) else math.nan,
        "event_days": len(dn),
        "eventday_net_mean_rt": float(dn.mean() / rt) if len(dn) else math.nan,
        "eventday_net_nw_t": nw_t(dn, NW_LAG) if len(dn) > 2 else math.nan,
        "best_day_rt": float(order[0] / rt) if len(dn) else math.nan,
        "worst_day_rt": float(order[-1] / rt) if len(dn) else math.nan,
        "best_day_share_of_total": float(order[0] / pos_total) if pos_total != 0 else math.nan,
        "eventday_net_mean_ex_best5_rt": float(ex5.mean() / rt) if len(ex5) else math.nan,
    }


HASH_FORMAT: Final = (
    "SHA-256 of UTF-8 CSV: header event_id + inputs in canonical order, one row per predicted "
    "event in time order, standardised values rounded to 12 decimals (-0 -> 0) printed %.12f, "
    "LF line ends (the format of Codex's build, adopted so the hashes compare)"
)


def matrix_hash(z: F64, event_ids: Sequence[str], inputs: Sequence[str]) -> str:
    """SHA-256 of a standardised matrix in ``HASH_FORMAT``."""
    frame = pd.DataFrame(np.asarray(z, dtype=np.float64), columns=list(inputs)).round(12) + 0.0
    frame.insert(0, "event_id", list(event_ids))
    body = frame.to_csv(index=False, float_format="%.12f", lineterminator="\n")
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------------------------
# Study
# ---------------------------------------------------------------------------------------------


@dataclass(frozen=True, slots=True, kw_only=True)
class Study:
    """Everything the tuning-window analysis needs."""

    events: pd.DataFrame  # every candidate with kept/drop_reason
    data: pd.DataFrame  # kept events: meta + raw inputs + targets (ZN, ZF, ZB, shifted ZN)
    panels: Mapping[str, Panel]


def prepare() -> Study:
    """Load the extract, build events, inputs and targets."""
    bls, auc, fomc = load_calendars()
    roots = (*YIELD_ROOTS, *XA_ROOTS)
    panels = {r: load_panel(r) for r in roots}
    zn = panels["ZN"]
    half, zn_sessions = zn_day_flags(zn)
    rolls = roll_days(load_front("ZN"))
    ev = apply_drops(candidate_events(bls, auc, fomc), zn, rolls, half)
    kept = ev.loc[ev["kept"]].copy()
    x = build_inputs(kept, panels, zn_sessions, history=ev)
    y = build_targets(kept, zn, DURATION["ZN"])
    y1 = build_targets(kept, zn, DURATION["ZN"], shift=1).add_suffix("_late")
    meta = kept.drop(columns=[c for c in INPUTS if c in kept.columns])
    parts = [meta, x, y, y1]
    for r in REPLICA_ROOTS:
        yr = build_targets(kept, panels[r], DURATION[r]).add_prefix(f"{r}_")
        rr = roll_days(load_front(r))
        on_roll = kept["sess"].isin(sorted(rr))
        parts.append(yr.mask(on_roll, axis=0))
    data = pd.concat(parts, axis=1)
    return Study(events=ev, data=data, panels=panels)


def _years(df: pd.DataFrame) -> F64:
    return np.asarray([d.year for d in df["date"]], dtype=np.float64)


def _event_counts(ev: pd.DataFrame) -> dict[str, Any]:
    """Candidate, kept and dropped events per year and type."""
    res: dict[str, Any] = {}
    ev_year = pd.Series([x.year for x in ev["date"]])
    counts: dict[str, Any] = {}
    for yr in sorted(set(ev_year)):
        m = (ev_year == yr).to_numpy()
        e = ev.loc[m]
        counts[str(yr)] = {
            "candidates": {t: int((e["type"] == t).sum()) for t in TYPES},
            "kept": {t: int(((e["type"] == t) & e["kept"]).sum()) for t in TYPES},
            "drops": {
                k: int(v) for k, v in e.loc[~e["kept"], "drop_reason"].value_counts().items()
            },
        }
    res["event_counts"] = counts
    res["event_totals"] = {
        "candidates": len(ev),
        "kept": int(ev["kept"].sum()),
        "drops": {k: int(v) for k, v in ev.loc[~ev["kept"], "drop_reason"].value_counts().items()},
    }
    return res


def _target_sd(d: pd.DataFrame) -> dict[str, Any]:
    """Training-window (to 2015) sd of the ZN target per horizon and event type (bp)."""
    yrs = _years(d)
    train = yrs <= 2015
    return {
        f"y_{h}": {
            "all": float(np.nanstd(d.loc[train, f"y_{h}"], ddof=1)),
            **{
                t: float(np.nanstd(d.loc[train & (d["type"] == t).to_numpy(), f"y_{h}"], ddof=1))
                for t in TYPES
            },
            "n": int(np.isfinite(d.loc[train, f"y_{h}"]).sum()),
        }
        for h in HORIZONS
    }


def _ic_grid(
    d: pd.DataFrame, rt: float
) -> tuple[
    dict[str, Any],
    dict[tuple[str, int, float], tuple[pd.DataFrame, list[FitResult]]],
    list[dict[str, Any]],
]:
    """Walk-forward IC (per year and pooled) and money for every model, horizon and c."""
    grid: dict[str, Any] = {}
    preds: dict[tuple[str, int, float], tuple[pd.DataFrame, list[FitResult]]] = {}
    trials: list[dict[str, Any]] = []
    for h in HORIZONS:
        for model, inputs in (("full", INPUTS), ("M0", M0_INPUTS)):
            for c in CS:
                p, fits = walk_forward(d, inputs, f"y_{h}", c)
                preds[model, h, c] = (p, fits)
                sub = d.loc[p.index]
                f = p["forecast_bp"].to_numpy(dtype=np.float64)
                y = sub[f"y_{h}"].to_numpy(dtype=np.float64)
                days = list(sub["date"])
                row: dict[str, Any] = {"pooled": ic_boot(f, y, days)}
                for yr in TUNE_YEARS:
                    m = _years(sub) == yr
                    row[str(yr)] = ic_boot(
                        f[m], y[m], [x for x, k in zip(days, m, strict=True) if k]
                    )
                tf = trades_frame(p, y, rt)
                mo = money(tf, days, rt, len(TUNE_YEARS))
                row["money"] = mo
                grid[f"{model}/h{h}/c{c:g}"] = row
                trials.append(
                    {
                        "study": "INTRA-2",
                        "agent": "claude",
                        "run_id": RUN_ID,
                        "window": "tuning_2016_2018",
                        "model": model,
                        "horizon_min": h,
                        "c": c,
                        "n_events": row["pooled"]["n"],
                        "ic": row["pooled"]["ic"],
                        "ic_t_weekboot": row["pooled"]["t"],
                        **{f"ic_{yr}": row[str(yr)]["ic"] for yr in TUNE_YEARS},
                        "trades": mo["trades"],
                        "gross_per_trade_rt": mo["gross_per_trade_rt"],
                        "gross_trade_t": mo["gross_trade_t"],
                        "net_per_trade_rt": mo["net_per_trade_rt"],
                        "eventday_net_mean_rt": mo["eventday_net_mean_rt"],
                        "eventday_net_nw_t": mo["eventday_net_nw_t"],
                        "cost_id": "desk-v1",
                        "dv01_k_per_order": DV01_K,
                        "status": "seen_not_evidence",
                    }
                )
    return grid, preds, trials


def _chosen_detail(
    d: pd.DataFrame,
    h: int,
    c: float,
    *,
    preds: Mapping[tuple[str, int, float], tuple[pd.DataFrame, list[FitResult]]],
    grid: Mapping[str, Any],
    rt: float,
) -> dict[str, Any]:
    """Every tuning-window statistic of the brief for the chosen c of one horizon."""
    p, fits = preds["full", h, c]
    p0, fits0 = preds["M0", h, c]
    sub = d.loc[p.index]
    y = sub[f"y_{h}"].to_numpy(dtype=np.float64)
    f = p["forecast_bp"].to_numpy(dtype=np.float64)
    days = list(sub["date"])
    typ = sub["type"].to_numpy(dtype=object)
    yrs_s = _years(sub)
    tf = trades_frame(p, y, rt)
    out: dict[str, Any] = {"c": c}
    out["ic"] = grid[f"full/h{h}/c{c:g}"]["pooled"]
    out["ic_M0_same_c"] = grid[f"M0/h{h}/c{c:g}"]["pooled"]
    out["ic_minus_M0"] = out["ic"]["ic"] - out["ic_M0_same_c"]["ic"]
    out["money_primary"] = money(tf, days, rt, len(TUNE_YEARS))
    out["money_stress_cost_x2"] = money(
        trades_frame(p, y, rt, cost_mult=STRESS_MULT), days, rt, len(TUNE_YEARS)
    )
    out["money_secondary_3rt"] = money(
        trades_frame(p, y, rt, rule="secondary"), days, rt, len(TUNE_YEARS)
    )
    out["money_M0_primary"] = money(
        trades_frame(p0, d.loc[p0.index, f"y_{h}"].to_numpy(dtype=np.float64), rt),
        list(d.loc[p0.index, "date"]),
        rt,
        len(TUNE_YEARS),
    )
    # quintiles of the forecast (pooled)
    q = pd.qcut(pd.Series(f), 5, labels=False).to_numpy()
    out["quintiles"] = [
        {
            "q": int(k + 1),
            "n": int((q == k).sum()),
            "forecast_mean_bp": float(f[q == k].mean()),
            "realised_mean_bp": float(y[q == k].mean()),
            "realised_se_bp": float(y[q == k].std(ddof=1) / math.sqrt((q == k).sum())),
        }
        for k in range(5)
    ]
    by_type: dict[str, Any] = {}
    for t in TYPES:
        m = typ == t
        sel = [x for x, k in zip(days, m, strict=True) if k]
        by_type[t] = {
            "ic": ic_boot(f[m], y[m], sel),
            "money": money(tf.loc[m], sel, rt, len(TUNE_YEARS)),
        }
    out["by_type"] = by_type
    by_year: dict[str, Any] = {}
    for yr in TUNE_YEARS:
        m = yrs_s == yr
        sel = [x for x, k in zip(days, m, strict=True) if k]
        by_year[str(yr)] = {
            "ic": grid[f"full/h{h}/c{c:g}"][str(yr)],
            "money": money(tf.loc[m], sel, rt, 1.0),
        }
    out["by_year"] = by_year
    out["leave_one_year_out_eventday_net_mean_rt"] = {
        str(yr): money(
            tf.loc[yrs_s != yr],
            [x for x, k in zip(days, yrs_s != yr, strict=True) if k],
            rt,
            2.0,
        )["eventday_net_mean_rt"]
        for yr in TUNE_YEARS
    }
    tr_net = tf.loc[tf["trade"], "net"].sort_values(ascending=False)
    k1 = max(1, round(0.01 * len(tr_net)))
    out["net_per_trade_ex_best1pct_rt"] = float(tr_net.iloc[k1:].mean() / rt)
    # execution sensitivity: fill and exit one bar later
    yl = sub[f"y_{h}_late"].to_numpy(dtype=np.float64)
    out["money_fill_one_bar_later"] = money(trades_frame(p, yl, rt), days, rt, len(TUNE_YEARS))
    out["fits"] = [
        {
            "year": fr.year,
            "n_train": fr.n_train,
            "train_last": fr.train_last.isoformat(),
            "intercept": fr.intercept,
            "threshold_bp": fr.threshold_bp,
            "type_sd_bp": dict(fr.type_sd),
            "coef_z": dict(zip(INPUTS, fr.coef.tolist(), strict=True)),
        }
        for fr in fits
    ]
    out["fits_M0"] = [
        {"year": fr.year, "intercept": fr.intercept, "coef_z": {"rx_ZN": float(fr.coef[0])}}
        for fr in fits0
    ]
    # drift and lean: the mean target after the fill, and gross per trade by side and year
    all_y = d[f"y_{h}"].to_numpy(dtype=np.float64)
    all_yr = _years(d)
    out["mean_y_bp"] = {
        "training_2010_2015": float(np.nanmean(all_y[all_yr <= 2015])),
        **{str(yr): float(np.nanmean(all_y[all_yr == yr])) for yr in TUNE_YEARS},
    }
    side = tf["side"].to_numpy(dtype=np.float64)
    gross = tf["gross"].to_numpy(dtype=np.float64)
    out["gross_by_side_year_rt"] = {
        f"{yr}_{name}": {
            "trades": int(((side == s) & (yrs_s == yr)).sum()),
            "gross_per_trade_rt": float(gross[(side == s) & (yrs_s == yr)].mean() / rt)
            if ((side == s) & (yrs_s == yr)).any()
            else math.nan,
        }
        for yr in TUNE_YEARS
        for name, s in (("long", 1.0), ("short", -1.0))
    }
    fd = f.copy()
    for t in TYPES:
        k = typ == t
        if k.any():
            fd[k] = f[k] - f[k].mean()
    out["ic_forecast_demeaned_within_type"] = spearman(fd, y)
    return out


def _replication(
    d: pd.DataFrame, choice: Mapping[str, float], rt: Mapping[str, float]
) -> dict[str, Any]:
    """The frozen pipeline (same inputs, same c per horizon) with ZF or ZB as the target."""
    rep: dict[str, Any] = {}
    for r in REPLICA_ROOTS:
        rr: dict[str, Any] = {}
        for h in HORIZONS:
            c = choice[f"h{h}"]
            col = f"{r}_y_{h}"
            p, _ = walk_forward(d, INPUTS, col, c)
            p0, _ = walk_forward(d, M0_INPUTS, col, c)
            sub = d.loc[p.index]
            y = sub[col].to_numpy(dtype=np.float64)
            f = p["forecast_bp"].to_numpy(dtype=np.float64)
            days = list(sub["date"])
            row = {
                "c": c,
                "ic": ic_boot(f, y, days),
                "ic_M0": ic_boot(
                    p0["forecast_bp"].to_numpy(dtype=np.float64),
                    d.loc[p0.index, col].to_numpy(dtype=np.float64),
                    list(d.loc[p0.index, "date"]),
                ),
                "ic_by_year": {
                    str(yr): spearman(f[_years(sub) == yr], y[_years(sub) == yr])
                    for yr in TUNE_YEARS
                },
                "money_primary_own_rt": money(
                    trades_frame(p, y, rt[r]), days, rt[r], len(TUNE_YEARS)
                ),
                "events_dropped_for_root": int(d.loc[_years(d) >= 2016, col].isna().sum()),
            }
            rr[f"h{h}"] = row
        rep[r] = rr
    return rep


def evaluate(st: Study) -> dict[str, Any]:
    """Every tuning-window statistic of the brief; returns the ``results.json`` payload."""
    d = st.data
    rt = {r: round_trip_bp(r) for r in ("ZN", *REPLICA_ROOTS)}
    res: dict[str, Any] = {
        "run_id": RUN_ID,
        "readme": "research/signals/INTRA-2/README.md",
        "window": "tuning 2016-01-01..2018-12-31 (seen, not evidence)",
        "money_unit": "multiples of the desk-v1 ZN round trip at USD 3k DV01 per order (RT)",
    }
    res |= _event_counts(st.events)
    res["target_sd_training_bp"] = _target_sd(d)
    tr = d.loc[_years(d) <= 2015]
    res["reaction_corr_training"] = {
        f"rx_ZN~{k}": float(np.corrcoef(tr["rx_ZN"], tr[k])[0, 1])
        for k in ("rx_ZT", "rx_ZF", "rx_ZB")
    }
    grid, preds, trials = _ic_grid(d, rt["ZN"])
    res["ic_grid"] = grid
    # ---- choice ---------------------------------------------------------------------------
    choice: dict[str, float] = {}
    for h in HORIZONS:
        best = max(CS, key=lambda c: (grid[f"full/h{h}/c{c:g}"]["pooled"]["ic"], c))
        choice[f"h{h}"] = best
    res["choice"] = {**choice, "rule": "highest pooled 2016-2018 out-of-sample IC (ties: larger c)"}
    # ---- matrix hashes (standardised inputs of each predicted year; Codex's format) --------
    hashes: dict[str, Any] = {"format": HASH_FORMAT}
    for model, inputs in (("full", INPUTS), ("M0", M0_INPUTS)):
        p, fits = preds[model, 30, choice["h30"]]
        hashes[model] = {
            str(fr.year): matrix_hash(
                fr.z_test, list(d.loc[p.index[p["fit_year"] == fr.year], "event_id"]), inputs
            )
            for fr in fits
        }
    res["matrix_hash_standardised_by_year"] = hashes
    res["chosen"] = {
        f"h{h}": _chosen_detail(d, h, choice[f"h{h}"], preds=preds, grid=grid, rt=rt["ZN"])
        for h in HORIZONS
    }
    # ---- impulse path (h = 30, chosen c): forecast-signed ZN yield path around the event ----
    res["impulse_path_h30"] = impulse_path(st, preds["full", 30, choice["h30"]][0])
    res["replication"] = _replication(d, choice, rt)
    res["trials"] = trials
    return res


def impulse_path(st: Study, pred: pd.DataFrame) -> dict[str, Any]:
    """Mean forecast-signed cumulative ZN yield change (bp) from the decision, e-30 .. e+33."""
    d = st.data.loc[pred.index]
    zn = st.panels["ZN"]
    sess = d["sess"].to_numpy(dtype=np.int64)
    e = np.asarray(
        [ny_ns(x, m) for x, m in zip(d["date"], d["minute"], strict=True)], dtype=np.int64
    )
    sgn = np.sign(pred["forecast_bp"].to_numpy(dtype=np.float64))
    p_dec = zn.asof(e + 2 * MIN_NS, sess)
    offsets = list(range(-30, 34))
    mean, se = [], []
    for k in offsets:
        p = zn.asof(e + k * MIN_NS, sess)
        v = sgn * yield_bp(p_dec, p, DURATION["ZN"])
        v = v[np.isfinite(v)]
        mean.append(float(v.mean()))
        se.append(float(v.std(ddof=1) / math.sqrt(len(v))))
    return {
        "offset_min_from_e": offsets,
        "signed_mean_bp": mean,
        "se_bp": se,
        "note": "sign(forecast) x (yield at e+k minus yield at the decision e+2); "
        "positive after e+3 = the forecast direction realised",
    }


# ---------------------------------------------------------------------------------------------
# Outputs
# ---------------------------------------------------------------------------------------------


def matrix_summary(data: pd.DataFrame) -> pd.DataFrame:
    """Per input and year: n (non-missing), mean, sd and share missing of the RAW input."""
    yrs = [d.year for d in data["date"]]
    rows = []
    for col in INPUTS:
        s = pd.Series(data[col].to_numpy(dtype=np.float64))
        for yr in sorted(set(yrs)):
            v = s[np.asarray(yrs) == yr]
            rows.append(
                {
                    "input": col,
                    "year": yr,
                    "n": int(v.notna().sum()),
                    "mean": float(v.mean()),
                    "sd": float(v.std(ddof=1)),
                    "share_missing": float(v.isna().mean()),
                }
            )
    return pd.DataFrame(rows)


def _f(x: Any, nd: int = 3) -> str:
    if x is None or (isinstance(x, float) and not math.isfinite(x)):
        return "n/a"
    return f"{x:.{nd}f}" if isinstance(x, float) else str(x)


def report(res: dict[str, Any]) -> str:
    """REPORT.md from the results payload (every number comes from ``results.json``)."""
    lines = [
        "# INTRA-2 round 1 (Claude): event-local walk-forward forecast for ZN",
        "",
        "Development only (extract `intra1`, sessions to 2018-12-31). **2016-2018 is the tuning "
        "window: it is seen, it chose c, and nothing in this report is evidence.** The "
        "decision is holdout A (2019-2022), run once by Claude. Money is in multiples of the "
        "desk-v1 ZN round trip at USD 3k DV01 per order (RT); the cost itself is not "
        "written. Signs: `y_h` is the ZN yield change (bp, + = yield up); a forecast > 0 "
        "is a short ZN trade earning sign(f) x y_h; a long ZN position earns -y_h.",
        "",
        "## Events",
        "",
        "| year | BLS kept / cand. | auction kept / cand. | FOMC kept / cand. | drops |",
        "|---|---|---|---|---|",
    ]
    for yr, c in res["event_counts"].items():
        drops = ", ".join(f"{k} {v}" for k, v in c["drops"].items()) or "-"
        lines.append(
            f"| {yr} | {c['kept']['bls']} / {c['candidates']['bls']} | "
            f"{c['kept']['auction']} / {c['candidates']['auction']} | "
            f"{c['kept']['fomc']} / {c['candidates']['fomc']} | {drops} |"
        )
    tot = res["event_totals"]
    lines += [
        "",
        f"Total: {tot['candidates']} candidates, {tot['kept']} kept; drops "
        + ", ".join(f"{k} {v}" for k, v in tot["drops"].items())
        + ".",
        "",
    ]
    sd = res["target_sd_training_bp"]
    lines += [
        "Training-window (2010-06..2015) target sd, bp: "
        + "; ".join(
            f"y_{h}: all {_f(sd[f'y_{h}']['all'], 2)} (n {sd[f'y_{h}']['n']}), "
            + ", ".join(f"{t} {_f(sd[f'y_{h}'][t], 2)}" for t in TYPES)
            for h in HORIZONS
        )
        + ".",
        "",
    ]
    lines += [
        "## Out-of-sample IC per c (walk-forward, 2016-2018)",
        "",
        "Spearman IC of forecast vs realised y_h; t from the calendar-week block bootstrap "
        "(2,000 draws).",
        "",
        "| h | c | model | IC 2016 (t) | IC 2017 (t) | IC 2018 (t) | pooled IC (t) | n |",
        "|---|---|---|---|---|---|---|---|",
    ]
    g = res["ic_grid"]
    for h in HORIZONS:
        for model in ("full", "M0"):
            for c in CS:
                r = g[f"{model}/h{h}/c{c:g}"]
                cells = [f"{_f(r[str(y)]['ic'])} ({_f(r[str(y)]['t'], 2)})" for y in TUNE_YEARS]
                lines.append(
                    f"| {h} | {c:g} | {model} | "
                    + " | ".join(cells)
                    + f" | {_f(r['pooled']['ic'])} ({_f(r['pooled']['t'], 2)}) | "
                    f"{r['pooled']['n']} |"
                )
    ch = res["choice"]
    lines += [
        "",
        f"**Choice** ({ch['rule']}): c = {ch['h15']:g} at 15 minutes, c = {ch['h30']:g} "
        "at 30 minutes.",
        "",
    ]
    lines += [
        "Standardised input-matrix hash per predicted year (SHA-256 in Codex's CSV format, "
        "first 16 hex shown, full value in `results.json`): full model "
        + ", ".join(
            f"{k} `{v[:16]}`" for k, v in res["matrix_hash_standardised_by_year"]["full"].items()
        )
        + "; M0 "
        + ", ".join(
            f"{k} `{v[:16]}`" for k, v in res["matrix_hash_standardised_by_year"]["M0"].items()
        )
        + ".",
        "",
    ]
    for h in HORIZONS:
        o = res["chosen"][f"h{h}"]
        mp = o["money_primary"]
        lines += [
            f"## Chosen c = {o['c']:g}, horizon {h} minutes (tuning window, seen)",
            "",
            f"- IC {_f(o['ic']['ic'])} (t {_f(o['ic']['t'], 2)}, n {o['ic']['n']}); M0 at the "
            f"same c {_f(o['ic_M0_same_c']['ic'])} (t {_f(o['ic_M0_same_c']['t'], 2)}); "
            f"full minus M0 {_f(o['ic_minus_M0'])}.",
        ]
        lines += [
            "",
            "| rule | trades | trades/yr | hit (gross) | gross/trade (RT) | gross t | "
            "net/trade (RT) | event-day net mean (RT) | NW t | best day (RT) | worst day "
            "(RT) | ex-best-5 mean (RT) |",
            "|---|---|---|---|---|---|---|---|---|---|---|---|",
        ]
        for name, key in (
            ("primary", "money_primary"),
            ("stress cost x2", "money_stress_cost_x2"),
            ("secondary |f| >= 3 RT", "money_secondary_3rt"),
            ("fill one bar later", "money_fill_one_bar_later"),
            ("M0, primary", "money_M0_primary"),
        ):
            m = o[key]
            lines.append(
                f"| {name} | {m['trades']} | {_f(m['trades_per_year'], 1)} | "
                f"{_f(m['hit_rate_gross'], 3)} | {_f(m['gross_per_trade_rt'], 2)} | "
                f"{_f(m['gross_trade_t'], 2)} | {_f(m['net_per_trade_rt'], 2)} | "
                f"{_f(m['eventday_net_mean_rt'], 3)} | {_f(m['eventday_net_nw_t'], 2)} | "
                f"{_f(m['best_day_rt'], 1)} | {_f(m['worst_day_rt'], 1)} | "
                f"{_f(m['eventday_net_mean_ex_best5_rt'], 3)} |"
            )
        lines += [
            "",
            f"Event days {mp['event_days']}; best day share of total net "
            f"{_f(mp['best_day_share_of_total'], 2)}; net per trade without the best 1% of "
            f"trades {_f(o['net_per_trade_ex_best1pct_rt'], 2)} RT; leave-one-year-out "
            "event-day net mean (RT): "
            + ", ".join(
                f"without {k} {_f(v, 3)}"
                for k, v in o["leave_one_year_out_eventday_net_mean_rt"].items()
            )
            + ".",
            "",
        ]
        lines += [
            "Forecast quintiles (pooled 2016-2018; realised mean y_h, bp; a working forecast "
            "rises from Q1 to Q5):",
            "",
            "| quintile | n | forecast mean bp | realised mean bp (se) |",
            "|---|---|---|---|",
        ]
        for q in o["quintiles"]:
            lines.append(
                f"| Q{q['q']} | {q['n']} | {_f(q['forecast_mean_bp'], 3)} | "
                f"{_f(q['realised_mean_bp'], 3)} ({_f(q['realised_se_bp'], 3)}) |"
            )
        lines += [
            "",
            "| slice | IC (t) | n | trades | gross/trade (RT) | net/trade (RT) | "
            "event-day net mean (RT) | NW t |",
            "|---|---|---|---|---|---|---|---|",
        ]
        slices = [(t, o["by_type"][t]) for t in TYPES] + [
            (y, o["by_year"][y]) for y in o["by_year"]
        ]
        for name, s in slices:
            m = s["money"]
            lines.append(
                f"| {name} | {_f(s['ic']['ic'])} ({_f(s['ic']['t'], 2)}) | "
                f"{s['ic']['n']} | {m['trades']} | {_f(m['gross_per_trade_rt'], 2)} | "
                f"{_f(m['net_per_trade_rt'], 2)} | {_f(m['eventday_net_mean_rt'], 3)} | "
                f"{_f(m['eventday_net_nw_t'], 2)} |"
            )
        lines += [
            "",
            "Coefficients of each annual fit (z-scored inputs, target scaled by its "
            "event-type sd; top 8 by |coef| of the 2018 fit, then the intercept):",
            "",
        ]
        fits = o["fits"]
        top = sorted(INPUTS, key=lambda k: -abs(fits[-1]["coef_z"][k]))[:8]
        lines += [
            "| input | " + " | ".join(f"fit {f['year']} (n {f['n_train']})" for f in fits) + " |",
            "|---|" + "---|" * len(fits),
        ]
        lines += [f"| {k} | " + " | ".join(_f(f["coef_z"][k], 4) for f in fits) + " |" for k in top]
        lines += [
            "| intercept | " + " | ".join(_f(f["intercept"], 4) for f in fits) + " |",
            "| M0 rx_ZN coef | "
            + " | ".join(_f(f["coef_z"]["rx_ZN"], 4) for f in o["fits_M0"])
            + " |",
            "",
            "All coefficients are in `results.json` (`chosen.h*.fits`).",
            "",
        ]
    lines += [
        "## Replication: the frozen pipeline on ZF and ZB (tuning window)",
        "",
        "| root | h | c | IC (t) | M0 IC (t) | IC 2016 / 2017 / 2018 | trades | gross/trade "
        "(own RT) | net/trade (own RT) | event-day net (own RT) | NW t |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    for r, rr in res["replication"].items():
        for h in HORIZONS:
            x = rr[f"h{h}"]
            m = x["money_primary_own_rt"]
            lines.append(
                f"| {r} | {h} | {x['c']:g} | {_f(x['ic']['ic'])} ({_f(x['ic']['t'], 2)}) | "
                f"{_f(x['ic_M0']['ic'])} ({_f(x['ic_M0']['t'], 2)}) | "
                + " / ".join(_f(v) for v in x["ic_by_year"].values())
                + f" | {m['trades']} | {_f(m['gross_per_trade_rt'], 2)} | "
                f"{_f(m['net_per_trade_rt'], 2)} | {_f(m['eventday_net_mean_rt'], 3)} | "
                f"{_f(m['eventday_net_nw_t'], 2)} |"
            )
    lines += ["", "ZF and ZB money is in multiples of each root's own round trip.", ""]
    ip = res["impulse_path_h30"]
    pick = [-30, -10, -1, 0, 1, 2, 3, 5, 10, 18, 25, 33]
    lines += [
        "## Impulse path (h30, chosen c)",
        "",
        "Mean of sign(forecast) x (ZN yield at e+k minus yield at the decision e+2), bp "
        "(se). After e+3 (the fill) a positive value is the forecast direction realised.",
        "",
        "| k (min from e) | " + " | ".join(str(k) for k in pick) + " |",
        "|---|" + "---|" * len(pick),
        "| mean bp (se) | "
        + " | ".join(
            f"{_f(ip['signed_mean_bp'][ip['offset_min_from_e'].index(k)], 3)} "
            f"({_f(ip['se_bp'][ip['offset_min_from_e'].index(k)], 3)})"
            for k in pick
        )
        + " |",
        "",
    ]
    lines += [reconciliation(res), ""]
    lines += [discussion(res), "", "## Readings (every choice the README left open)", "", READINGS]
    return "\n".join(lines) + "\n"


RECONCILIATION: Final = """\
## Reconciliation with Codex

Codex's independent build (`../codex/`) was compared event by event after round 1. Event lists
agree exactly (1,095 kept, same ids). For every input that differed, the cause was traced in both
codes and one reading chosen: the literal README section 1 / brief reading, else (README silent)
the simpler and more causal one.

| input | cause of the difference | agreed reading | side that changes |
|---|---|---|---|
| vol_rx_rel | Claude's denominator used only earlier KEPT events and needed 5 of them; Codex used every earlier candidate event of the type, with whatever history exists | README: "the previous 20 events of the same type", i.e. candidates, kept or not; the window counts events and the median uses those with a value; warm-up uses what exists (README silent; simpler) | Claude (done) |
| vol_rx_rel (missing bar) | a missing one-minute bar at e or e+1: Claude 0 volume, Codex NaN | a missing ohlcv-1m bar is a minute without trades, so its volume is 0 (the data's own value, not a fill); no effect on 2010-2018 values | Codex (no effect on development numbers) |
| rv60_rel (warm-up) | Claude needed 10 of the 20 trailing sessions, Codex 1 | README silent: use what exists (simpler) | Claude (done) |
| rv60_rel (unit) | Claude: simple price return x 1e4 / 6.3 (yield bp); Codex: log returns | README's yield-bp conversion for ZN (median effect 3e-5 relative) | Codex |
| rv60_rel (endpoints) | Codex requires exact bars at e-60 and e (else NaN, also inside the trailing medians); Claude uses the as-of grid throughout | brief: a missing feature bar takes the last bar of the session (as-of); one rule for every feature bar is the simpler one | Codex (2 events NaN, 20100813-0830-bls and 20150814-0830-bls; other ratios move up to 7%) |
| pre30_ZN | Codex requires the exact bar starting at e-30 (NaN otherwise); Claude as-of | same as-of rule as every other feature bar (the brief names only reaction, fill and exit bars as exact) | Codex (2 events: 20110912-1300-auction, 20180828-1300-auction) |
| on_range_bp | Claude log(H/L); Codex H/L - 1 | README: yield bp = price return x 1e4 / 6.3, read literally | Claude (done) |
| auc_tenor_y | Claude rounded to the benchmark (9y10m -> 10); Codex decimal years (9.833) | README "tenor in years": the calendar term converted, no rounding rule (simpler) | Claude (done); 2016-09-12 gives 9.917 and reopening = 1 in both |
| rx_ZT, rx_ZF, rx_ZB, rx_6J, rx_GC, rx_CL, twist_TB, agree_TFN; n of rx_ES, rx_NQ, rx_6E, pre30_ES | not a model difference: the values entering the model agree exactly; Codex's `matrix_summary` reports moments BEFORE its as-of carry (exact-bar values only), Claude's after it | `matrix_summary` describes the input as defined (after the as-of rule, before winsorising) | Codex (summary only) |
| presett_ZN | none: values and missing count (13) agree | - | - |

Not inputs, but they move the model: Codex divides the target by the event-type sd with ddof = 1,
Claude with ddof = 0 (the convention both builds use for the input z-scores). The README is
silent; the agreed reading is ddof = 0, the same convention as the inputs (side that changes:
Codex). The bootstrap draws differ in their random stream (t only, never the IC or the choice).

Cross-check of the model code: fed Codex's raw inputs and ddof = 1, this code reproduces Codex's
round-1 grid (pooled IC 0.1196 at 15 minutes, c = 0.001; 0.0719 at c = 0.001 against 0.0704 at
c = 0.01 at 30 minutes, Codex's own numbers). The two builds therefore differ only by the readings
above, and the different 30-minute choice comes from pre30_ZN, rv60_rel and the ddof. The M0
matrix hashes (rx_ZN only) already agree for every year.
"""  # noqa: E501 (markdown table rows)


def reconciliation(res: dict[str, Any]) -> str:
    """The reconciliation section: the agreed readings plus the comparison numbers."""
    lines = [RECONCILIATION]
    g = res["ic_grid"]
    ic30 = {c: g[f"full/h30/c{c:g}"]["pooled"]["ic"] for c in CS}
    lines += [
        "After the change, the 30-minute choice is a near tie: pooled IC "
        + ", ".join(f"{v:.5f} at c = {c:g}" for c, v in ic30.items() if c < 10)
        + ". The registered rule picks the highest, but differences in the fifth decimal are "
        "noise; whichever of c = 0.001..0.1 is used, the tuning-window reading is the same.",
        "",
    ]
    cmp_ = res.get("codex_comparison", {})
    if "per_input" in cmp_:
        lines += [
            "Per input after the change (raw inputs on kept events; Codex's numbers from its "
            "`matrix_summary.csv`; max over years; for the other roots Codex's moments are before "
            "its as-of carry, see the last column):",
            "",
            "| input | n Claude | n Codex (pre-carry) | Codex share missing after carry | "
            "max abs d(mean) | max rel d(sd) |",
            "|---|---|---|---|---|---|",
        ]
        for col, v in cmp_["per_input"].items():
            lines.append(
                f"| {col} | {v['n_mine']} | {v['n_codex']} | "
                f"{_f(v['codex_share_missing_after_carry'], 4)} | {_f(v['max_abs_dmean'], 5)} | "
                f"{_f(v['max_rel_dsd'], 4)} |"
            )
        lines.append("")
    if "matrix_hash" in cmp_:
        cells = [
            f"{model} {yr}: {'equal' if v['equal'] else 'differs'}"
            for model, per in cmp_["matrix_hash"].items()
            for yr, v in per.items()
        ]
        lines += [
            "Standardised-matrix hashes against Codex's round-1 run (before Codex adopts the "
            "readings above): " + "; ".join(cells) + ".",
            "",
        ]
    return "\n".join(lines)


def discussion(res: dict[str, Any]) -> str:
    """The reading of the tuning-window result (numbers taken from ``res``)."""
    c15, c30 = res["chosen"]["h15"], res["chosen"]["h30"]
    m30, m15 = c30["money_primary"], c15["money_primary"]
    g = res["ic_grid"]
    ic15 = [g[f"full/h15/c{c:g}"]["pooled"]["ic"] for c in CS]
    ic30 = [g[f"full/h30/c{c:g}"]["pooled"]["ic"] for c in CS]
    t30, y30 = c30["by_type"], c30["by_year"]
    rc = res["reaction_corr_training"]
    fit = c30["fits"][-1]["coef_z"]
    rep = res["replication"]
    lo30 = c30["leave_one_year_out_eventday_net_mean_rt"]
    s30 = c30["money_stress_cost_x2"]
    my, gs = c30["mean_y_bp"], c30["gross_by_side_year_rt"]
    return f"""## What this says (tuning window, seen, not evidence)

1. **Tuning IC, positive and weak.** 30 minutes (primary): IC {_f(c30["ic"]["ic"])}
   (t {_f(c30["ic"]["t"], 2)}) at c = {c30["c"]:g}; 15 minutes: IC {_f(c15["ic"]["ic"])}
   (t {_f(c15["ic"]["t"], 2)}) at c = {c15["c"]:g}. Any t near 2 here is optimistic: the same
   three years chose c. Both ICs are close to the README's expectation (section 4: a positive IC
   under t 2 is the most likely result; the holdout MDE is about 0.11, so the 30-minute IC would
   most likely not pass gate 1 on holdout A, and the 15-minute one is at the MDE).
2. **The c choice is weakly determined.** At 30 minutes the pooled IC is flat over c = 0.001..1
   ({", ".join(_f(v) for v in ic30)} for c = {", ".join(f"{c:g}" for c in CS)}): the choice is
   noise between neighbours. At 15 minutes the IC falls monotonically in c
   ({", ".join(_f(v) for v in ic15)}), so the chosen c is at the edge of the registered grid (the
   least shrinkage on offer); the grid does not bracket an optimum.
3. **One year carries it.** At 30 minutes the IC is {_f(y30["2016"]["ic"]["ic"])} in 2016,
   {_f(y30["2017"]["ic"]["ic"])} in 2017 and {_f(y30["2018"]["ic"]["ic"])} in 2018 (2 of 3
   positive; gate 4 asks 3 of 4). Without 2016 the event-day net mean is {_f(lo30["2016"], 3)} RT.
4. **Where the IC lives.** FOMC statements: IC {_f(t30["fomc"]["ic"]["ic"])} on
   {t30["fomc"]["ic"]["n"]} events (t {_f(t30["fomc"]["ic"]["t"], 2)}); BLS
   {_f(t30["bls"]["ic"]["ic"])} and auctions {_f(t30["auction"]["ic"]["ic"])}. The bulk of the
   events (BLS and auctions) carry little forecast, and a few dozen FOMC events cannot support a
   claim on their own.
5. **Not the first-minute ride (on this window).** M0 (the ZN reaction alone) has IC
   {_f(c30["ic_M0_same_c"]["ic"])} at 30 minutes and {_f(c15["ic_M0_same_c"]["ic"])} at 15; the
   full model beats it by {_f(c30["ic_minus_M0"])} and {_f(c15["ic_minus_M0"])}. The impulse path
   shows the forecast sign mostly agrees with the reaction sign (negative values before the
   decision), and the forecast-signed drift after the fill is about +0.1 bp by e+18 and flat after.
6. **What the ridge learnt is a curve composite plus a drift.** In the 2018 fit (30 minutes) the
   largest weights are rx_ZF {_f(fit["rx_ZF"], 3)}, rx_ZN {_f(fit["rx_ZN"], 3)} and rx_ZT
   {_f(fit["rx_ZT"], 3)}: opposite signs on reactions that are correlated
   {_f(rc["rx_ZN~rx_ZF"], 2)} (ZN-ZF) and {_f(rc["rx_ZN~rx_ZT"], 2)} (ZN-ZT) in training, i.e.
   "ride the 5-year's reaction, fade the 10-year's and 2-year's relative to it". The signs are the
   same in all three annual fits, but with this little shrinkage it is the pattern most exposed to
   noise. The intercept is negative in every fit: in 2010-2015 the ZN yield fell after the fill on
   average (mean y_30 {_f(my["training_2010_2015"], 3)} bp, against an sd near 1.7 bp), so the
   model leans long ZN ({_f(m30["long_share"], 2)} of the 30-minute trades are long). That drift
   did not persist (mean y_30 {_f(my["2016"], 3)}, {_f(my["2017"], 3)} and {_f(my["2018"], 3)} bp
   in 2016, 2017 and 2018); long trades grossed {_f(gs["2016_long"]["gross_per_trade_rt"], 2)},
   {_f(gs["2017_long"]["gross_per_trade_rt"], 2)} and {_f(gs["2018_long"]["gross_per_trade_rt"], 2)}
   RT a trade in those years. The ranking does not come from the lean: with each type's mean
   forecast removed (a diagnostic using the pooled window mean) the IC is
   {_f(c30["ic_forecast_demeaned_within_type"])}.
7. **Money (seen).** 30 minutes: {m30["trades"]} trades ({_f(m30["trades_per_year"], 1)} a year),
   gross {_f(m30["gross_per_trade_rt"], 2)} RT and net {_f(m30["net_per_trade_rt"], 2)} RT a
   trade; event-day net mean {_f(m30["eventday_net_mean_rt"], 3)} RT, NW t
   {_f(m30["eventday_net_nw_t"], 2)}; at cost x 2 the net is {_f(s30["net_per_trade_rt"], 2)} RT a
   trade (t {_f(s30["eventday_net_nw_t"], 2)}); without the five best days the event-day mean is
   {_f(m30["eventday_net_mean_ex_best5_rt"], 3)} RT. 15 minutes: net
   {_f(m15["net_per_trade_rt"], 2)} RT a trade, NW t {_f(m15["eventday_net_nw_t"], 2)}, best day
   {_f(m15["best_day_share_of_total"], 2)} of the total net. The money is a few large FOMC and 2016
   days, not a steady edge.
8. **ZF replicates better than ZN; ZB worse.** ZF IC {_f(rep["ZF"]["h30"]["ic"]["ic"])}
   (t {_f(rep["ZF"]["h30"]["ic"]["t"], 2)}) at 30 minutes and {_f(rep["ZF"]["h15"]["ic"]["ic"])}
   (t {_f(rep["ZF"]["h15"]["ic"]["t"], 2)}) at 15; ZB {_f(rep["ZB"]["h30"]["ic"]["ic"])} and
   {_f(rep["ZB"]["h15"]["ic"]["ic"])}. Replication never decides; it fits a belly signal (rx_ZF
   carries the largest weight), and it was read after the ZN choice was made.

Plain statement: 2016-2018 chose c and was read in full; none of these numbers is evidence. The
decision is holdout A."""


def _jsonable(x: Any) -> Any:
    if isinstance(x, dict):
        return {str(k): _jsonable(v) for k, v in x.items()}
    if isinstance(x, list | tuple):
        return [_jsonable(v) for v in x]
    if isinstance(x, float | np.floating):
        v = float(x)
        return v if math.isfinite(v) else None
    if isinstance(x, np.integer):
        return int(x)
    if isinstance(x, np.bool_):
        return bool(x)
    return x


def compare_summary(mine: pd.DataFrame, codex: pd.DataFrame) -> dict[str, Any]:
    """Per input: n, mean and sd of this build's raw inputs against Codex's ``matrix_summary``.

    Codex's ``n/mean/sd`` of the other roots (ZT, ZF, ZB, cross-asset) are BEFORE its as-of
    carry; the inputs that enter the model are after it. ``max_abs_dmean`` and ``max_rel_dsd``
    are over years; ``n_mine``/``n_codex`` sum the years.
    """
    m = mine.set_index(["input", "year"])
    c = codex.set_index(["input", "year"])
    out: dict[str, Any] = {}
    for col in INPUTS:
        a, b = m.loc[col], c.loc[col].reindex(m.loc[col].index)
        rel_sd = (a["sd"] / b["sd"] - 1.0).abs().replace([np.inf], np.nan)
        out[col] = {
            "n_mine": int(a["n"].sum()),
            "n_codex": int(b["n"].sum()),
            "codex_share_missing_after_carry": float(
                (b["share_missing_after_bar_carry"] * b["n_kept"]).sum() / b["n_kept"].sum()
            ),
            "max_abs_dmean": float((a["mean"] - b["mean"]).abs().max()),
            "max_rel_dsd": float(rel_sd.max()) if rel_sd.notna().any() else 0.0,
        }
    return out


def compare_hashes(mine: Mapping[str, Any], codex: Mapping[str, Any]) -> dict[str, Any]:
    """Per predicted year: does this build's standardised-matrix hash equal Codex's (h30 fits)?"""
    out: dict[str, Any] = {}
    for model, key in (("full", "full_fits"), ("M0", "m0_fits")):
        theirs = {
            str(f["predicted_year"]): f["standardized_test_sha256"]
            for f in codex["horizons"]["30"][key]
        }
        out[model] = {
            yr: {"mine": h[:16], "codex": theirs.get(yr, "")[:16], "equal": h == theirs.get(yr)}
            for yr, h in mine[model].items()
        }
    return out


def main(argv: Sequence[str] | None = None) -> None:
    """Run the round-1 study and write every output next to this file.

    ``--codex-summary PATH`` adds the per-input comparison with Codex's ``matrix_summary.csv``.
    """
    args = list(sys.argv[1:] if argv is None else argv)
    codex_path = (
        Path(args[args.index("--codex-summary") + 1]) if "--codex-summary" in args else None
    )
    codex_res = Path(args[args.index("--codex-results") + 1]) if "--codex-results" in args else None
    st = prepare()
    ev = st.events
    ev.loc[:, ["event_id", "type", "kind", "e_ny", "kept", "drop_reason"]].to_csv(
        OUT / "events.csv", index=False
    )
    summary = matrix_summary(st.data)
    summary.to_csv(OUT / "matrix_summary.csv", index=False, float_format="%.6g")
    raw = evaluate(st)
    if codex_path is not None:
        raw["codex_comparison"] = {
            "source": "research/signals/INTRA-2/codex/matrix_summary.csv",
            "per_input": compare_summary(summary, pd.read_csv(codex_path)),
        }
    if codex_res is not None:
        raw.setdefault("codex_comparison", {})["matrix_hash"] = compare_hashes(
            raw["matrix_hash_standardised_by_year"], json.loads(codex_res.read_text())
        )
    res = _jsonable(raw)
    trials = res.pop("trials")
    (OUT / "results.json").write_text(json.dumps(res, indent=1) + "\n")
    (OUT / "trials.jsonl").write_text("".join(json.dumps(t) + "\n" for t in trials))
    (OUT / "REPORT.md").write_text(report(res))


if __name__ == "__main__":
    main()
