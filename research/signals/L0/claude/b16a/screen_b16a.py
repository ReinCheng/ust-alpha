"""L0 batch 16 sleeve screen (Claude agent A): cards M1 EOMC-1 .. M5 QRASIZE-1.

Cards, windows, clock, costs and both verdicts:
``research/signals/L0/batch_2026-12-07_b16_sleeves.md`` (binding, "The sleeve track"). Engine: the
shared harness ``ustalpha.screen`` (15:00 New York marks, execution at the first mark strictly
after the decision, no return across a roll, USD 3k DV01 per unit per leg, ``desk-v1`` per order).
Run from the worktree root::

    USTALPHA_DATA_DIR=<ust-alpha>/data uv run --locked python \
        research/signals/L0/claude/b16a/screen_b16a.py

Writes ``results.json``, ``trials.jsonl`` and two aggregate figures next to this file (no price
level, no trade ledger, no cost parameter). Development (2010-06-07..2018-12-31) and validation
(2019-2022) are each read once per variant by ``run_card``; nothing dated 2023-01-01 or later is
read (every non-price input is filtered to the run's window end at read time).

Rulings (written before any return was computed; the most literal reading where the card is open)
---------------------------------------------------------------------------------------------------
Common
- C1 Hold clock. "From the 15:00 mark of session X to the 15:00 mark of session Y" = the position is
  held after the marks of X .. Y-1 (it earns the returns into X+1 .. Y) and is flat after Y's mark.
  "Hold N sessions" from X = held after the marks of X .. X+N-1, flat after X+N's mark.
- C2 Sessions. Session counting uses the harness calendar of marked sessions
  (``marks.session_calendar``): ZN's calendar for M1, M2, M3 and M5 (as the EOM-1 reference proxy),
  ZT's for M4 (the only leg). "k sessions before day D" = the k-th marked session dated strictly
  before D; "the session of D" = the first marked session dated on or after D.
- C3 Targets of calendar-known rules (M1-M4) are written with date labels: the position to hold
  after session s's mark is the decision labelled with the previous marked session (known by
  24:00 New York of that day, executed at s's mark). This is causal because the dates involved are
  public in advance (C4). M5 depends on a release, so its rows are tz-aware decision times (M5).
- C4 Advance knowledge of dates. Payroll and CPI dates come from the BLS release calendar
  (``ustalpha.data.events``; BLS publishes the year's schedule in advance). 2-, 5- and 7-year
  auction dates come from Treasury's tentative auction schedule (published quarterly, months ahead);
  only the date is used, never the size or the result. Tax dates are a fixed rule.
- C5 An event is traded only if its whole hold (entry and exit sessions) lies inside the run's
  window calendar; events straddling a window edge are dropped (none of the windows' results then
  depends on an unexecuted half).
- C6 Overlaps. Two holds of the same card on the same leg are merged as a union (the leg holds one
  unit, never two). Legs of different instruments are independent.
- C7 Trades, round trips, NW t, L0 gates and admission checks are the harness's (``verdict``). The
  harness splits a multi-leg position into a new trade whenever any leg's sign changes (M3's three
  staggered tenors therefore form several harness trades per month); per-event diagnostics by leg
  are reported beside it.
- C8 Secondaries. Each card has one secondary as written (M5 none). Holm inside the card over
  {H1, secondary}: two-sided normal p of the daily net Newey-West t (harness ``nw_t_net``), per
  window. H1 alone decides; secondaries are never admitted on their own.
- C9 Candidate ids ``CARD-1/H1/<variant>`` and ``CARD-1/S1/<variant>``; trial rows from
  ``CardResult.trial_rows()`` with run id ``claude-b16a-<date>``.

M1 EOMC-1 (month-end curve flattener)
- The card says "from the 15:00 mark four sessions before the last session of the month to the
  15:00 mark of the last session (the EOM-1 clock)". EOM-1's registered H1 enters three sessions
  before (E-3). The literal text is four sessions: entry at E-4's mark, exit at E's mark (held
  after the marks of E-4..E-1, four returns). E = the last marked ZN session of the calendar month.
- H1: +1 ZB, -1 ZF (each USD 3k DV01; DV01-neutral). S1: +1 UB, -1 ZN.

M2 PREMAC-1 (the sessions before payrolls and CPI)
- Events: every ``empsit`` and ``cpi`` row of the BLS calendar (actual release dates, 08:30 New
  York). R = release date. Entry at the mark of the 2nd marked session before R, exit at the mark
  of the 1st marked session before R: held one session (the card's clock; the title says "two
  sessions", the rule's clock gives one return). +1 ZN.
- The October 2013 shutdown: the September payrolls and CPI were released on 2013-10-22 and
  2013-10-30 (the revised dates were announced on 2013-10-17, before both entries on 2013-10-18
  and 2013-10-28), so they are kept as in the calendar.
- S1: payrolls only.

M3 AUCMID-1 (pre-auction concession, 2y/5y/7y)
- Auctions: ``data/cash/securities/auctions.parquet`` (Fiscal Data), security_type ``note`` and
  ``security_term`` 2-Year, 5-Year or 7-Year (the term offered; reopenings of older 5- and 7-year
  notes offered as 2- or 5-year notes count as that tenor's auction; TIPS and FRN are other types).
  Tenor -> leg: 2-Year ZT, 5-Year ZF, 7-Year ZN. Auctions from 2010-01-01 (the screen's data
  start; older history is not used).
- Excluded: the 2-year auction of 2015-11-04, postponed from 2015-10-27 by the debt limit and
  announced on 2015-10-30, after the would-be entry (2015-10-28); its date was not public five
  sessions before. It is the only 2/5/7 auction of 2010-2022 off the monthly pattern (one per tenor
  per month; asserted at run time).
- H1: -1 unit of the tenor's leg from the mark of the 5th marked session before the auction date A
  to the mark of A's session. S1: the same entry, exit at the mark of the 2nd marked session after
  A's session.

M4 TAXDAY-1 (corporate tax dates)
- Tax date: the 15th of March, June, September and December; if it is a Saturday, Sunday or a US
  federal holiday (``pandas`` USFederalHolidayCalendar) the next business day; then T = the session
  of that date on ZT's calendar (C2).
- H1: -1 ZT from the mark of the 3rd session before T to T's mark. S1: +1 ZT from T's mark to the
  mark of the 3rd session after T.

M5 QRASIZE-1 (refunding size changes)
- Statement: ``configs/calendars/treasury_refunding.csv`` (the REF-1 calendar), ``statement_date``
  and ``statement_time_et`` (one "NOT STATED" row, 2013-02-06, is set to 09:00, the time printed in
  that era; it does not change the execution session).
- "Announced total coupon size" = the sum of ``offering_amt_usd`` of the nominal coupon auctions
  (security_type ``note`` or ``bond``; no TIPS, no FRN) whose ``announcement_date`` equals the
  statement date (the quarterly refunding auctions: 3-, 10- and 30-year), compared with the same sum
  at the previous quarter's statement. These amounts are public at the auction announcement (11:00
  New York, ``ustalpha.data.fiscal_auctions`` convention). Sizes of the monthly 2/5/7-year and
  20-year auctions are announced on other dates and are not part of the statement's total here.
- Decision time = max(statement time, 11:00 New York) of the statement date (tz-aware); the
  harness executes it at the first ZN/ZT 15:00 mark strictly after (the statement date's mark). The
  position is held 10 sessions (flat decision 1 second after the 9th following session's mark).
  Rose: steepener +1 ZT / -1 ZN; fell: flattener -1 ZT / +1 ZN; unchanged: no trade.
"""

import bisect
import itertools
import json
import logging
import math
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from pathlib import Path
from statistics import NormalDist
from typing import Any, Final
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
from pandas.tseries.holiday import USFederalHolidayCalendar

from ustalpha.config import CONFIG_DIR, DATA_DIR
from ustalpha.data.events import load_events
from ustalpha.screen import (
    CardResult,
    LegSpec,
    Window,
    dumps_rows,
    marks,
    run_card,
    treasury,
    window,
)
from ustalpha.screen.windows import DATA_START

LOG = logging.getLogger(__name__)
NY: Final = ZoneInfo("America/New_York")
HERE: Final = Path(__file__).resolve().parent
HOLDOUT_START: Final = date(2023, 1, 1)
AUCTIONS: Final = DATA_DIR / "cash" / "securities" / "auctions.parquet"
REFUNDING: Final = CONFIG_DIR / "calendars" / "treasury_refunding.csv"
TENOR_LEG: Final = {"2-Year": "ZT", "5-Year": "ZF", "7-Year": "ZN"}
POSTPONED: Final = frozenset({(date(2015, 11, 4), "2-Year")})  # ruling M3
ANNOUNCE_TIME: Final = time(11, 0)  # fiscal_auctions announcement convention
DEFAULT_STATEMENT_TIME: Final = time(9, 0)  # ruling M5
TAX_MONTHS: Final = (3, 6, 9, 12)
RUN_ID: Final = f"claude-b16a-{date.today():%Y%m%d}"

type Interval = tuple[date, date]  # (entry session, exit session): held after entry..exit-1


# ------------------------------------------------------------------ calendar helpers (pure)


def nth_before(cal: Sequence[date], day: date, k: int) -> date | None:
    """The k-th marked session dated strictly before ``day`` (k = 1: the last one), or None."""
    i = bisect.bisect_left(cal, day) - k
    return cal[i] if 0 <= i < len(cal) else None


def on_or_after(cal: Sequence[date], day: date, k: int = 0) -> date | None:
    """The marked session on or after ``day``, then ``k`` sessions later, or None."""
    i = bisect.bisect_left(cal, day) + k
    return cal[i] if 0 <= i < len(cal) else None


def held_from_intervals(cal: Sequence[date], intervals: Iterable[Interval]) -> pd.Series:
    """1.0 on sessions held after their mark (entry <= s < exit for some interval), else 0.0.

    Intervals with a session outside ``cal`` or with exit <= entry are ignored (ruling C5).
    """
    days = pd.Index(cal)
    held = np.zeros(len(days), dtype=float)
    pos = {d: i for i, d in enumerate(days)}
    for entry, exit_ in intervals:
        if entry in pos and exit_ in pos and pos[exit_] > pos[entry]:
            held[pos[entry] : pos[exit_]] = 1.0  # union (ruling C6)
    return pd.Series(held, index=days)


def to_labels(held: pd.DataFrame) -> pd.DataFrame:
    """Date-labelled target: the position held after session s's mark is labelled s-1 (ruling C3).

    The first session's position is labelled the calendar day before it (it executes at the
    first mark either way).
    """
    days = list(held.index)
    labels = [days[0] - timedelta(days=1), *days[:-1]]
    return pd.DataFrame(held.to_numpy(dtype=float), index=pd.Index(labels), columns=held.columns)


def calendar(w: Window, root: str = "ZN") -> list[date]:
    """Marked sessions of ``root`` inside the window."""
    return list(marks.session_calendar(w.sample, root=root).index)


# ------------------------------------------------------------------ M1 EOMC-1


def eomc_held(cal: Sequence[date], long_leg: str, short_leg: str, days: int = 4) -> pd.DataFrame:
    """Held after the marks of E-days..E-1 of each month: +1 long leg, -1 short leg (pure)."""
    idx = pd.Index(cal)
    month = pd.Series([d.year * 12 + d.month for d in idx], index=idx)
    to_end = month.groupby(month).cumcount(ascending=False)  # 0 = last session E
    on = to_end.between(1, days).astype(float).to_numpy()
    return pd.DataFrame({long_leg: on, short_leg: -on}, index=idx)


def m1_signal(long_leg: str, short_leg: str) -> Callable[[Window], pd.DataFrame]:
    """EOMC-1: long ``long_leg`` / short ``short_leg`` from E-4's mark to E's mark."""

    def signal(w: Window) -> pd.DataFrame:
        return to_labels(eomc_held(calendar(w), long_leg, short_leg))

    signal.__name__ = f"eomc_{long_leg}_{short_leg}".lower()
    return signal


# ------------------------------------------------------------------ M2 PREMAC-1


def release_dates(kinds: Sequence[str], end: date) -> list[date]:
    """New York dates of the BLS releases of ``kinds`` dated on or before ``end``."""
    if end >= HOLDOUT_START:
        msg = f"end {end} is in the sealed holdout"
        raise ValueError(msg)
    ev = load_events(list(kinds))
    days = sorted({t.tz_convert(NY).date() for t in ev["time_utc"]})
    return [d for d in days if d <= end]


def premac_intervals(cal: Sequence[date], releases: Iterable[date]) -> list[Interval]:
    """(2nd session before R, 1st session before R) for each release R (pure)."""
    out = []
    for r in releases:
        a, b = nth_before(cal, r, 2), nth_before(cal, r, 1)
        if a is not None and b is not None:
            out.append((a, b))
    return out


def m2_signal(kinds: Sequence[str]) -> Callable[[Window], pd.DataFrame]:
    """PREMAC-1: +1 ZN held one session before each release of ``kinds``."""

    def signal(w: Window) -> pd.DataFrame:
        cal = calendar(w)
        held = held_from_intervals(cal, premac_intervals(cal, release_dates(kinds, w.end)))
        return to_labels(held.to_frame("ZN"))

    signal.__name__ = "premac_" + "_".join(kinds)
    return signal


# ------------------------------------------------------------------ M3 AUCMID-1


def read_auctions(end: date) -> pd.DataFrame:
    """Nominal note/bond auctions dated on or before ``end`` (filtered at read time)."""
    if end >= HOLDOUT_START:
        msg = f"end {end} is in the sealed holdout"
        raise ValueError(msg)
    cols = [
        "auction_date", "announcement_date", "security_type", "security_term",
        "reopening", "offering_amt_usd",
    ]  # fmt: skip
    a = pd.read_parquet(
        AUCTIONS,
        columns=cols,
        filters=[
            ("auction_date", "<=", pd.Timestamp(end)),
            ("security_type", "in", ["note", "bond"]),
        ],
    )
    if a.empty or a["auction_date"].max() >= pd.Timestamp(HOLDOUT_START):
        msg = "auction read is empty or reaches the holdout"
        raise ValueError(msg)
    return a.assign(
        auction_date=[t.date() for t in a["auction_date"]],
        announcement_date=[t.date() for t in a["announcement_date"]],
    )


def midcurve_auctions(a: pd.DataFrame) -> pd.DataFrame:
    """2/5/7-year note auctions minus the postponed one; checks one per tenor per month (pure)."""
    x = a.loc[a["security_type"].eq("note") & a["security_term"].isin(list(TENOR_LEG))]
    keep = [
        (d, t) not in POSTPONED for d, t in zip(x["auction_date"], x["security_term"], strict=True)
    ]
    x = x.loc[keep]
    per_month = x.groupby([[(d.year, d.month) for d in x["auction_date"]], "security_term"]).size()
    if (per_month > 1).any():
        msg = f"more than one auction per tenor and month: {per_month[per_month > 1]}"
        raise ValueError(msg)
    return x.sort_values("auction_date").reset_index(drop=True)


def aucmid_intervals(
    cal: Sequence[date], auction_days: Iterable[date], before: int = 5, after: int = 0
) -> list[Interval]:
    """(5th session before A, A's session + ``after`` sessions) per auction day A (pure)."""
    out = []
    for a in auction_days:
        entry, exit_ = nth_before(cal, a, before), on_or_after(cal, a, after)
        if entry is not None and exit_ is not None:
            out.append((entry, exit_))
    return out


def m3_signal(after: int) -> Callable[[Window], pd.DataFrame]:
    """AUCMID-1: short the tenor's future before each 2/5/7-year auction."""

    def signal(w: Window) -> pd.DataFrame:
        cal = calendar(w)
        auc = read_auctions(w.end)
        auc = midcurve_auctions(auc.loc[auc["auction_date"] >= DATA_START])
        cols = {}
        for tenor, leg in TENOR_LEG.items():
            days = auc.loc[auc["security_term"].eq(tenor), "auction_date"]
            cols[leg] = -held_from_intervals(cal, aucmid_intervals(cal, days, after=after))
        return to_labels(pd.DataFrame(cols, index=pd.Index(cal)))

    signal.__name__ = f"aucmid_after{after}"
    return signal


# ------------------------------------------------------------------ M4 TAXDAY-1


def tax_dates(years: Iterable[int]) -> list[date]:
    """15th of Mar/Jun/Sep/Dec rolled to the next business day (weekend or federal holiday)."""
    ys = list(years)
    hol = set(
        USFederalHolidayCalendar().holidays(start=f"{min(ys)}-01-01", end=f"{max(ys)}-12-31").date
    )
    out = []
    for y, m in itertools.product(ys, TAX_MONTHS):
        d = date(y, m, 15)
        while d.weekday() >= 5 or d in hol:
            d += timedelta(days=1)
        out.append(d)
    return out


def taxday_intervals(cal: Sequence[date], taxes: Iterable[date], *, post: bool) -> list[Interval]:
    """Pre: (3rd session before T, T); post: (T, 3rd session after T); T = session of the date."""
    out = []
    for t in taxes:
        tt = on_or_after(cal, t)
        if tt is None:
            continue
        iv = (
            (on_or_after(cal, t, 0), on_or_after(cal, t, 3))
            if post
            else (nth_before(cal, tt, 3), tt)
        )
        if iv[0] is not None and iv[1] is not None:
            out.append((iv[0], iv[1]))
    return out


def m4_signal(*, post: bool) -> Callable[[Window], pd.DataFrame]:
    """TAXDAY-1: short ZT into the tax date (H1) or long ZT after it (S1)."""

    def signal(w: Window) -> pd.DataFrame:
        cal = calendar(w, root="ZT")
        taxes = [d for d in tax_dates(range(w.start.year, w.end.year + 1)) if d <= w.end]
        held = held_from_intervals(cal, taxday_intervals(cal, taxes, post=post))
        return to_labels((held if post else -held).to_frame("ZT"))

    signal.__name__ = "taxday_post" if post else "taxday_pre"
    return signal


# ------------------------------------------------------------------ M5 QRASIZE-1


@dataclass(frozen=True, slots=True, kw_only=True)
class RefundingEvent:
    """One refunding statement and its announced nominal coupon total."""

    statement_date: date
    known_at: pd.Timestamp  # UTC: max(statement time, 11:00 New York)
    total_usd: float
    prev_total_usd: float

    @property
    def side(self) -> int:
        """+1 steepener (size rose), -1 flattener (fell), 0 unchanged."""
        return int(np.sign(self.total_usd - self.prev_total_usd))


def read_refunding(end: date) -> pd.DataFrame:
    """Refunding calendar rows with a statement on or before ``end``."""
    if end >= HOLDOUT_START:
        msg = f"end {end} is in the sealed holdout"
        raise ValueError(msg)
    r = pd.read_csv(REFUNDING, dtype=str)
    r = r.assign(statement_date=[date.fromisoformat(s) for s in r["statement_date"]])
    return r.loc[r["statement_date"] <= end].reset_index(drop=True)


def refunding_events(refunding: pd.DataFrame, auctions: pd.DataFrame) -> list[RefundingEvent]:
    """Statement totals vs the previous quarter (pure; ruling M5)."""
    nominal = auctions.loc[auctions["security_type"].isin(["note", "bond"])]
    totals = nominal.groupby("announcement_date")["offering_amt_usd"].sum()
    out: list[RefundingEvent] = []
    prev: float | None = None
    for _, row in refunding.sort_values("statement_date").iterrows():
        d = row["statement_date"]
        tot = float(totals.get(d, math.nan))
        if not math.isfinite(tot) or tot <= 0:
            msg = f"no nominal coupon auction announced on statement date {d}"
            raise ValueError(msg)
        raw = str(row["statement_time_et"])
        st = DEFAULT_STATEMENT_TIME if raw == "NOT STATED" else time.fromisoformat(raw)
        known = datetime.combine(d, max(st, ANNOUNCE_TIME), tzinfo=NY)
        if prev is not None:
            out.append(
                RefundingEvent(
                    statement_date=d,
                    known_at=pd.Timestamp(known).tz_convert("UTC"),
                    total_usd=tot,
                    prev_total_usd=prev,
                )
            )
        prev = tot
    return out


def qrasize_target(
    events: Iterable[RefundingEvent], mark_at: pd.Series, hold: int = 10
) -> pd.DataFrame:
    """Tz-aware decisions: enter at ``known_at``, flat 1 s after the (hold-1)-th next mark (pure).

    Args:
        events: refunding events.
        mark_at: 15:00 New York mark time (UTC) per marked ZN session (index session dates).
        hold: sessions held.
    """
    if mark_at.empty:
        msg = "no marked sessions"
        raise ValueError(msg)
    times = pd.DatetimeIndex(mark_at.to_numpy()).tz_convert("UTC").as_unit("ns")
    # a flat row before the first mark, so an event-free window is still a valid target
    rows: list[tuple[pd.Timestamp, float, float]] = [(times[0] - pd.Timedelta(hours=1), 0.0, 0.0)]
    for ev in events:
        if ev.side == 0:
            continue
        i = int(np.searchsorted(times.asi8, ev.known_at.as_unit("ns").value, side="right"))
        j = i + hold - 1  # last session held after its mark (entry session = i)
        if j + 1 >= len(times):
            continue  # exit outside the window (ruling C5)
        rows.append((ev.known_at, float(ev.side), -float(ev.side)))
        rows.append((times[j] + pd.Timedelta(seconds=1), 0.0, 0.0))
    idx = pd.DatetimeIndex([r[0] for r in rows])
    return pd.DataFrame({"ZT": [r[1] for r in rows], "ZN": [r[2] for r in rows]}, index=idx)


def m5_events(w: Window) -> list[RefundingEvent]:
    """Refunding events whose statement falls inside the window."""
    evs = refunding_events(read_refunding(w.end), read_auctions(w.end))
    return [e for e in evs if w.contains(e.statement_date)]


def m5_signal(w: Window) -> pd.DataFrame:
    """QRASIZE-1: 2s10s steepener (flattener) for 10 sessions after a size rise (cut)."""
    cal = marks.session_calendar(w.sample, root="ZN")
    return qrasize_target(m5_events(w), cal["mark_at"])


# ------------------------------------------------------------------ the run


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One evaluated variant of a card."""

    card: str
    role: str  # "H1" or "S1"
    card_id: str
    signal: Callable[[Window], pd.DataFrame]
    legs: Mapping[str, LegSpec]
    text: str


def variants() -> list[Variant]:
    """Every variant of cards M1-M5 (H1 first in each card)."""
    t = treasury
    return [
        Variant(card="M1 EOMC-1", role="H1", card_id="EOMC-1/H1/zb_zf",
                signal=m1_signal("ZB", "ZF"), legs={"ZB": t("ZB"), "ZF": t("ZF")},
                text="+ZB -ZF, E-4 mark to E mark"),
        Variant(card="M1 EOMC-1", role="S1", card_id="EOMC-1/S1/ub_zn",
                signal=m1_signal("UB", "ZN"), legs={"UB": t("UB"), "ZN": t("ZN")},
                text="+UB -ZN, E-4 mark to E mark"),
        Variant(card="M2 PREMAC-1", role="H1", card_id="PREMAC-1/H1/nfp_cpi",
                signal=m2_signal(["empsit", "cpi"]), legs={"ZN": t("ZN")},
                text="+ZN, mark R-2 to mark R-1, payrolls and CPI"),
        Variant(card="M2 PREMAC-1", role="S1", card_id="PREMAC-1/S1/nfp",
                signal=m2_signal(["empsit"]), legs={"ZN": t("ZN")},
                text="+ZN, mark R-2 to mark R-1, payrolls only"),
        Variant(card="M3 AUCMID-1", role="H1", card_id="AUCMID-1/H1/to_auction",
                signal=m3_signal(0), legs={"ZT": t("ZT"), "ZF": t("ZF"), "ZN": t("ZN")},
                text="-tenor future (2y ZT, 5y ZF, 7y ZN), mark A-5 to mark A"),
        Variant(card="M3 AUCMID-1", role="S1", card_id="AUCMID-1/S1/to_a_plus2",
                signal=m3_signal(2), legs={"ZT": t("ZT"), "ZF": t("ZF"), "ZN": t("ZN")},
                text="-tenor future, mark A-5 to mark A+2"),
        Variant(card="M4 TAXDAY-1", role="H1", card_id="TAXDAY-1/H1/pre_short_zt",
                signal=m4_signal(post=False), legs={"ZT": t("ZT")},
                text="-ZT, mark T-3 to mark T"),
        Variant(card="M4 TAXDAY-1", role="S1", card_id="TAXDAY-1/S1/post_long_zt",
                signal=m4_signal(post=True), legs={"ZT": t("ZT")},
                text="+ZT, mark T to mark T+3"),
        Variant(card="M5 QRASIZE-1", role="H1", card_id="QRASIZE-1/H1/steep_on_rise",
                signal=m5_signal, legs={"ZT": t("ZT"), "ZN": t("ZN")},
                text="size up: +ZT -ZN; down: -ZT +ZN; 10 sessions from the statement mark"),
    ]  # fmt: skip


def two_sided_p(t: float) -> float:
    """Two-sided normal p of a t statistic (NaN in, NaN out)."""
    return 2 * (1 - NormalDist().cdf(abs(t))) if math.isfinite(t) else math.nan


def holm(ps: Mapping[str, float]) -> dict[str, float]:
    """Holm step-down adjusted p values (NaN p stays NaN and is not counted)."""
    finite = sorted((p, k) for k, p in ps.items() if math.isfinite(p))
    m = len(finite)
    out = dict.fromkeys(ps, math.nan)
    running = 0.0
    for i, (p, k) in enumerate(finite):
        running = max(running, min(1.0, (m - i) * p))
        out[k] = running
    return out


def leg_diagnostics(res: CardResult) -> dict[str, Any]:
    """Per-leg gross/cost/net sums and active sessions per window (no prices)."""
    out: dict[str, Any] = {}
    for sample, r in res.results.items():
        d = r.simulation.daily
        legs = {}
        for leg in r.simulation.legs:
            units = d[f"units_{leg}"]
            entries = int(((units != 0) & (units.shift(1, fill_value=0.0) == 0)).sum())
            g, c = float(d[f"gross_bp_{leg}"].sum()), float(d[f"cost_bp_{leg}"].sum())
            legs[leg] = {
                "entries": entries,
                "gross_sum_bp": g,
                "cost_sum_bp": c,
                "net_sum_bp": g - c,
                "net_per_entry_bp": (g - c) / entries if entries else None,
            }
        out[sample] = legs
    return out


def m5_event_table(windows: Sequence[Window]) -> list[dict[str, Any]]:
    """The refunding events used (dates, sizes in USD bn and side); no returns."""
    return [
        {
            "sample": w.sample,
            "statement_date": e.statement_date.isoformat(),
            "total_bn": e.total_usd / 1e9,
            "prev_total_bn": e.prev_total_usd / 1e9,
            "side": e.side,
        }
        for w in windows
        for e in m5_events(w)
    ]


def run_all() -> dict[str, Any]:
    """Run every variant on development and validation; write results and trial rows."""
    results: dict[str, Any] = {}
    rows: list[dict[str, Any]] = []
    cards: dict[str, list[tuple[Variant, CardResult]]] = {}
    for v in variants():
        LOG.info("running %s", v.card_id)
        res = run_card(v.signal, v.legs, v.card_id, run_id=RUN_ID)
        cards.setdefault(v.card, []).append((v, res))
        rows += res.trial_rows(note=f"b16a {v.role}: {v.text}")
    for card, items in cards.items():
        entry: dict[str, Any] = {"variants": {}}
        for sample in ("development", "validation"):
            ps = {v.card_id: two_sided_p(r.results[sample].verdict.nw_t_net) for v, r in items}
            adj = holm(ps)
            for v, _ in items:
                entry.setdefault("holm", {}).setdefault(sample, {})[v.card_id] = {
                    "p_two_sided": ps[v.card_id],
                    "p_holm": adj[v.card_id],
                }
                rows.append(
                    {
                        "candidate_id": v.card_id,
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": "holm_p_net",
                        "value": adj[v.card_id] if math.isfinite(adj[v.card_id]) else None,
                        "unit": "p",
                        "n_obs": items[0][1].results[sample].verdict.sessions,
                        "cost_id": "desk-v1",
                        "code": items[0][1].code,
                        "status": "ok",
                        "note": f"Holm over {len(items)} variants of {card}",
                    }
                )
        for v, r in items:
            entry["variants"][v.card_id] = {
                "role": v.role,
                "rule": v.text,
                **r.to_json(),
                "legs": leg_diagnostics(r),
            }
        results[card] = entry
    results["M5 QRASIZE-1"]["events"] = m5_event_table(
        [window("development"), window("validation")]
    )
    results["_meta"] = {
        "run_id": RUN_ID,
        "batch": "research/signals/L0/batch_2026-12-07_b16_sleeves.md",
        "units": "yield bp per USD 3k DV01 unit; usd_per_day at 1 unit per leg",
        "windows": {
            "development": "2010-06-07..2018-12-31",
            "validation": "2019-01-01..2022-12-31",
        },
        "excluded_auctions": sorted(f"{d} {t}" for d, t in POSTPONED),
    }
    (HERE / "results.json").write_text(json.dumps(_clean(results), indent=1) + "\n")
    (HERE / "trials.jsonl").write_text(dumps_rows(rows))
    figures(cards)
    return results


def _clean(obj: Any) -> Any:
    if isinstance(obj, dict):
        return {str(k): _clean(v) for k, v in obj.items()}
    if isinstance(obj, list | tuple):
        return [_clean(v) for v in obj]
    if isinstance(obj, float) and not math.isfinite(obj):
        return None
    if isinstance(obj, np.floating | np.integer | np.bool_):
        return _clean(obj.item())
    if isinstance(obj, date):
        return obj.isoformat()
    return obj


def figures(cards: Mapping[str, list[tuple[Variant, CardResult]]]) -> None:
    """Fig 1: cumulative daily net of each H1 (both windows). Fig 2: H1 net by calendar year."""
    import matplotlib as mpl  # noqa: PLC0415 - plotting loaded only when figures are drawn

    mpl.use("Agg")
    import matplotlib.pyplot as plt  # noqa: PLC0415

    h1 = {card: next(r for v, r in items if v.role == "H1") for card, items in cards.items()}
    fig, ax = plt.subplots(figsize=(10, 5.5))
    for card, r in h1.items():
        net = pd.concat([r.dev.simulation.daily["net_bp"], r.val.simulation.daily["net_bp"]])
        ax.plot(pd.to_datetime(net.index), net.cumsum().to_numpy(), label=card, lw=1.2)
    ax.axvline(pd.Timestamp("2019-01-01"), color="grey", ls="--", lw=0.8)
    ax.axhline(0, color="black", lw=0.5)
    ax.set_title("L0 batch 16 M1-M5: cumulative net of each H1 (desk-v1), dev | validation")
    ax.set_xlabel("session date")
    ax.set_ylabel("cumulative net, yield bp per USD 3k DV01 unit")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "fig1_cumulative_net.png", dpi=110)
    plt.close(fig)

    years = list(range(2010, 2023))
    fig, ax = plt.subplots(figsize=(11, 5.5))
    width = 0.8 / len(h1)
    for k, (card, r) in enumerate(h1.items()):
        net = pd.concat([r.dev.simulation.daily["net_bp"], r.val.simulation.daily["net_bp"]])
        by = net.groupby([d.year for d in net.index]).sum().reindex(years, fill_value=0.0)
        ax.bar(np.arange(len(years)) + (k - len(h1) / 2 + 0.5) * width, by.to_numpy(), width,
               label=card)  # fmt: skip
    ax.set_xticks(np.arange(len(years)), [str(y) for y in years])
    ax.axhline(0, color="black", lw=0.5)
    ax.axvline(8.5, color="grey", ls="--", lw=0.8)
    ax.set_title("L0 batch 16 M1-M5: H1 net by calendar year (desk-v1); validation from 2019")
    ax.set_xlabel("year")
    ax.set_ylabel("net, yield bp per USD 3k DV01 unit")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(HERE / "fig2_net_by_year.png", dpi=110)
    plt.close(fig)


def main() -> None:
    """Run the screen and log a one-line summary per variant."""
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    res = run_all()
    for card, entry in res.items():
        if card.startswith("_"):
            continue
        for cid, v in entry["variants"].items():
            d, val = v["samples"]["development"], v["samples"]["validation"]
            LOG.info(
                "%s l0=%s book=%s dev t=%.2f net/day=%.4f | val t=%.2f net/day=%.4f",
                cid, v["l0_passed"], v["book_candidate"], d["nw_t_net"] or math.nan,
                d["net_per_day_bp"] or math.nan, val["nw_t_net"] or math.nan,
                val["net_per_day_bp"] or math.nan,
            )  # fmt: skip


if __name__ == "__main__":
    main()
