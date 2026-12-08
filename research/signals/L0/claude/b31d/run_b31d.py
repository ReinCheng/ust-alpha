"""L0 batch 31, card MMF397-1: notes richen as they cross 397 days (second independent screen).

Pre-registration: ``research/signals/L0/batch_2026-12-08_b31_clocks.md`` (common rules) and
``research/ideas/gap_scan_2026-12-08/CARDS.md`` section "Rank 3. MMF397-1" (H1, S1, S2). Cash-lane
conventions from batch 18 section 2 and batch 18b (spike rule, settlement, financing). Windows:
development 2018-01-02..2020-12-31, validation 2021-2022, recent 2023-2024, each read through the
``ustalpha.cashrv`` readers, which refuse anything on or after 2025-01-01. Costs are desk-v1 through
``ustalpha.eval.desk_cost``; parameters are never printed or written. Written blind to the other
MMF397-1 screen (``claude/b31c``). The numbered rulings are written to ``results.json`` before the
first trade is simulated.

Run from the repository root::

    USTALPHA_DATA_DIR=<data> uv run --locked python research/signals/L0/claude/b31d/run_b31d.py
"""

import hashlib
import json
import math
from bisect import bisect_left
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd
from numpy.typing import NDArray

from ustalpha.cashrv import curve, financing, windows
from ustalpha.data import cash
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261208"
COST_ID: Final = "desk-v1"
SAMPLES: Final = ("development", "validation", "recent")
SEAL: Final = date(2025, 1, 1)
ELIGIBLE_DAYS: Final = 397
HEDGE_GAP_DAYS: Final = 25
BILL_TARGET_DAYS: Final = 365
PRE: Final = 10
ENTRY_STEPS: Final = 3
EXIT_STEPS: Final = 4
SPIKE_BP: Final = 10.0
SPECIALS_BP: Final = 10.0
COST_BUCKET: Final = "UST2YR"
ORDERS_PER_LEG: Final = 2
MIN_EVENTS: Final = 100
DECISION_HOUR: Final = 13
EOM_TERM_YEARS: Final = 5.0
EOM_LEAD: Final = 3
PATH_OFFSETS: Final = tuple(range(-15, 11))
NOMINAL: Final = ("MARKET BASED NOTE", "MARKET BASED BOND")
BILL: Final = "MARKET BASED BILL"
type FloatArray = NDArray[np.float64]
type Json = dict[str, object]

RULINGS: Final = (
    "R1 Data and seal. Each window is read through ustalpha.cashrv: FedInvest prices with "
    "windows.read_cash_prices(sample) (year partitions and dates filtered before loading), "
    "SOFR/EFFR with financing.read_rates(sample), the bond-market calendar with "
    "windows.settlement_holidays and windows.market_closures. The security master is filtered to "
    "first_auction_date <= window end and only maturity, type, coupon, call date and issue date "
    "are used; auctions.parquet (for the bill cash-management flag) is filtered to auction_date "
    "<= window end. The run asserts the latest price and rate date loaded is before 2025-01-01. "
    "data/macro/sofr.csv is not read: the funding table carries the same SOFR with release times.",
    "R2 Crossings. Every security-master note or bond with a finite coupon and no call date; "
    "X = maturity - 397 calendar days. A crossing belongs to the window whose calendar dates "
    "contain X (matches the card's 161/105/105 counts). X0 = the first FedInvest session on or "
    "after X (the first session on which the note is 397 days or less from maturity). Crossings "
    "with the same X0 are one event.",
    "R3 Sessions and window edges. Session offsets count FedInvest survey sessions of the window. "
    "Entry is due at X0-10 and exit at X0+5 (H1, S1) or X0 (S2). A crossing whose due entry or "
    "exit window (including the exit search of R6) falls outside its own window's sessions is "
    "not traded (counted as 'edge'): no trade spans two windows.",
    "R4 Marks (batch 18 section 2, 18b). Execution at eod_px (the ~15:30 snapshot). A mark is "
    "usable when eod_px gives a finite dirty price and DV01, buy_px was released by 13:00 New "
    "York the same day, and |eod yield - buy yield| <= 10 bp (18b spike rule). Notes and bonds "
    "settle T+1 on the bond-market calendar (cash.yield_from_price street convention). Bills are "
    "priced T+0 (FedInvest bill convention, cash.settlement_date) for yield and DV01; a bill "
    "eod on a session whose next weekday is a full bond-market closure is not usable (the "
    "pre-holiday bill EOD distortion recorded by batch 20b).",
    "R5 Entry. The first of sessions X0-10, X0-9, X0-8 that is not an early close and on which "
    "the crossing note has a usable mark and a hedge (R7, R8) with a usable mark exists. Moving "
    "forward keeps the decision causal. No such session: no trade ('no_entry').",
    "R6 Exit. The first of the due session and the next three that is not an early close and on "
    "which both legs have usable marks; if none, the first of them on which both legs have an "
    "eod price (forced, counted); if none, no trade ('no_exit').",
    "R7 H1 and S2 hedge n. Among nominal fixed-coupon non-callable notes and bonds with a usable "
    "mark on the entry session (bonds count: at one year left they are the same instrument to a "
    "money fund), maturity <= c's maturity - 25 days, the latest maturity; ties to the latest "
    "issue date in the master, then CUSIP. If no CUSIP at the latest maturity has a usable mark "
    "the next earlier maturity is used (counted through the gap statistic).",
    "R8 S1 bill hedge. Among regular bills (first auction not a cash-management bill) with a "
    "usable mark on the entry session and maturing after the last possible exit settlement, the "
    "bill whose maturity is nearest X + 365 days; ties to the earlier maturity, then CUSIP. At "
    "entry no outstanding bill matures as late as X + 365 days (52-week bills have 364 days at "
    "issue), so this is the longest suitable bill, typically some 2-6 weeks short of target.",
    "R9 P&L. Long c, short the hedge, each USD 3k DV01 at entry (DV01 from the entry eod yield, "
    "one-bp bump, fixed for the trade). Each leg: dirty-price change + coupons with entry settle "
    "< coupon date <= exit settle - entry dirty price x ACT/360 financing over the calendar "
    "nights between the two T+1 settlement dates at SOFR (EFFR before 2018-04-02); the short leg "
    "earns that financing (general collateral). Result in bp of yield per unit DV01 (USD = bp x "
    "3,000). Daily mark-to-market at each session's usable eod (an unusable mark carries the "
    "previous value) for the daily series.",
    "R10 Costs. desk-v1 at USD 3k DV01 per order, the 2-year cash bucket for the note, the note "
    "hedge and the bill (batch 20 ruling for bills and coupons under 1.5 years); four orders "
    "per trade, two booked on the entry session and two on the exit session. Stresses (reported, "
    "not gates): all costs doubled; the short leg charged 10 bp a year over its financed nights "
    "on its entry dirty price (specials). The round trip itself is not printed.",
    "R11 Event statistic. The card's 'pair yield change (c minus n) per event' is reported as a "
    "diagnostic (yield_bp = -(change of c's yield - change of the hedge's yield), positive when "
    "c richens). The decision statistic is the carry-inclusive P&L of R9 (the cash-lane "
    "convention), gross and net. A crossing is one trade; an event is the equal-weight mean of "
    "the crossings sharing X0; 'per event' means are over events, and t is mean / (sd / sqrt "
    "N_events), the date-clustered t of an equal-weight-per-date design. Also reported: the "
    "crossing-level mean with a CR1 cluster-by-date t, and a Newey-West (lag 2) t over the "
    "event sequence (neighbouring events overlap in time).",
    "R12 L0 gates (PROCESS section 1, development, H1 decides; secondaries reported): (a) net t "
    ">= 2.0; (b) net positive in at least two of 2018, 2019, 2020 (event years by X0); (c) mean "
    "gross >= 3 x mean round trip; (d) validation MDE = 2.0 x development event sd / sqrt("
    "validation events) <= development mean net. Underpowered: fewer than 100 development "
    "events (dates, the statistical unit; the crossing count is reported too); an underpowered "
    "card cannot pass L0 on t alone, so 'L0 pass' needs (a)-(d) and N >= 100, and a card meeting "
    "(a)-(d) below 100 events is reported as 'gates met, underpowered'.",
    "R13 Book admission (batch 16) on development and validation, plus batch 31's recent rule: "
    "net > 0 in development, validation and recent; development t >= 1.0; mean without the five "
    "best events > 0 in development and validation; no calendar year above 40% of development "
    "net or 60% of validation net (a window whose total net is not positive fails this check); "
    "|daily correlation with EOM-1| < 0.3 on development sessions. EOM-1 is proxied in cash "
    "(no futures data in this brief): long the usable nominal note nearest 5 years to maturity "
    "from the eod of the session three before the month's last session to that session's eod, "
    "unhedged, carry-inclusive, daily marks (batch 18 C0 found this replica correlates 0.99 with "
    "ZF). The correlation over sessions where both are active is reported beside it.",
    "R14 Diagnostics (no gate): by year; events whose X0 is within two sessions of a month's "
    "last session reported apart; a level-exposure regression of event gross on the hedge leg's "
    "yield change; the impulse path of the pair yield spread from X0-15 to X0+10 sessions, "
    "zero at the entry session, mean and standard error across events; drop counts by reason.",
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Variant:
    """One registered rule of the card."""

    key: str
    candidate_id: str
    hedge: str
    post: int


VARIANTS: Final = (
    Variant(key="H1", candidate_id="MMF397-1/H1/note_x10x5", hedge="note", post=5),
    Variant(key="S1", candidate_id="MMF397-1/S1/bill_x10x5", hedge="bill", post=5),
    Variant(key="S2", candidate_id="MMF397-1/S2/note_x10x0", hedge="note", post=0),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class Crossing:
    """A note reaching 397 days to maturity."""

    cusip: str
    maturity: date
    crossing: date


@dataclass(frozen=True, slots=True, kw_only=True)
class WindowData:
    """Marks, quotes, calendar and financing of one window."""

    sample: str
    sessions: tuple[date, ...]
    settle: Mapping[date, date]
    marks: Mapping[str, pd.DataFrame]
    notes: Mapping[date, pd.DataFrame]
    bills: Mapping[date, pd.DataFrame]
    cum_financing: pd.Series
    early: frozenset[date]
    last_price_date: date
    last_rate_date: date


@dataclass(frozen=True, slots=True, kw_only=True)
class LegPath:
    """Carry-inclusive cumulative P&L of one long unit-DV01 leg over a hold."""

    cum_bp: FloatArray
    yield_change_bp: float
    dirty_entry: float
    dv01_entry: float


@dataclass(frozen=True, slots=True, kw_only=True)
class Trade:
    """One crossing traded as a pair."""

    event: date
    cusip: str
    hedge: str
    entry: date
    exit: date
    forced: bool
    gross_bp: float
    cost_bp: float
    net_bp: float
    specials_bp: float
    yield_bp: float
    hedge_dy_bp: float
    hedge_gap_days: int
    daily: dict[date, float]


# ------------------------------------------------------------------------------------ calendar


def crossing_date(maturity: date) -> date:
    """Return the date on which the remaining maturity first equals 397 days."""
    return maturity - timedelta(days=ELIGIBLE_DAYS)


def first_session_on_or_after(sessions: Sequence[date], day: date) -> int | None:
    """Return the index of the first session on or after ``day`` (None past the end)."""
    idx = bisect_left(sessions, day)
    return idx if idx < len(sessions) else None


def next_weekday(day: date) -> date:
    """Return the next Monday-Friday date after ``day``."""
    nxt = day + timedelta(days=1)
    while nxt.weekday() >= 5:
        nxt += timedelta(days=1)
    return nxt


# --------------------------------------------------------------------------------------- data


def crossings_in(master: pd.DataFrame, start: date, end: date) -> tuple[Crossing, ...]:
    """Return the note and bond crossings whose X lies in ``[start, end]`` (R2)."""
    rows = master.loc[
        master["security_type"].isin(("note", "bond"))
        & np.isfinite(master["coupon_pct"])
        & master["call_date"].isna()
        & master["maturity"].notna()
    ]
    out = []
    for cusip, mat in zip(rows["cusip"], pd.DatetimeIndex(rows["maturity"]).date, strict=True):
        x = crossing_date(mat)
        if start <= x <= end:
            out.append(Crossing(cusip=str(cusip), maturity=mat, crossing=x))
    return tuple(sorted(out, key=lambda c: (c.crossing, c.cusip)))


def mark_table(
    prices: pd.DataFrame, settle: Mapping[date, date], closures: frozenset[date]
) -> pd.DataFrame:
    """Return usable-mark flags, yields, dirty prices and DV01 for notes, bonds and bills (R4)."""
    nominal = (
        prices["type_raw"].isin(NOMINAL)
        & np.isfinite(prices["coupon_pct"])
        & prices["call_date"].isna()
    )
    rows = prices.loc[nominal | prices["type_raw"].eq(BILL)].reset_index(drop=True)
    days = pd.DatetimeIndex(rows["date"]).date
    is_bill = rows["type_raw"].eq(BILL).to_numpy()
    t1 = pd.DatetimeIndex([settle[d] for d in days])
    price_settle = pd.Series(np.where(is_bill, pd.DatetimeIndex(days), t1), index=rows.index)
    price_settle = pd.to_datetime(price_settle)
    coupon = rows["coupon_pct"].fillna(0.0)
    risk = curve.cash_risk(rows["eod_px"], coupon, rows["maturity"], price_settle)
    buy_y = cash.yield_from_price(rows["buy_px"], coupon, rows["maturity"], price_settle)
    released = pd.DatetimeIndex(rows["buy_sell_available_at"]) <= windows.ny_clock(
        days, DECISION_HOUR
    )
    has_eod = (
        np.isfinite(risk["dirty_px"].to_numpy(dtype=float))
        & (risk["dv01_usd_per_100"].to_numpy(dtype=float) > 0)
        & np.isfinite(risk["yield_pct"].to_numpy(dtype=float))
    )
    gap_bp = 100 * (risk["yield_pct"].to_numpy(dtype=float) - buy_y)
    pre_holiday = np.asarray([next_weekday(d) in closures for d in days], dtype=bool)
    usable = (
        has_eod
        & np.isfinite(gap_bp)
        & np.asarray(released, dtype=bool)
        & (np.abs(gap_bp) <= SPIKE_BP + 1e-9)
        & ~(is_bill & pre_holiday)
    )
    out = pd.DataFrame(
        {
            "date": days,
            "cusip": rows["cusip"].astype(str),
            "kind": np.where(is_bill, "bill", "note"),
            "maturity": pd.DatetimeIndex(rows["maturity"]).date,
            "coupon_pct": coupon.to_numpy(dtype=float),
            "yield_pct": risk["yield_pct"].to_numpy(dtype=float),
            "dirty_px": risk["dirty_px"].to_numpy(dtype=float),
            "dv01": risk["dv01_usd_per_100"].to_numpy(dtype=float),
            "has_eod": has_eod,
            "usable": usable,
        }
    )
    if out.duplicated(["date", "cusip"]).any():
        msg = "FedInvest marks must be unique by date and CUSIP"
        raise ValueError(msg)
    return out


def cumulative_financing(rates: pd.DataFrame, first: date, last: date) -> pd.Series:
    """Return the sum of nightly ACT/360 rate fractions over nights before each calendar date."""
    before = rates["date"].lt(pd.Timestamp(financing.SOFR_START, tz="UTC"))
    keep = (rates["rate_type"].eq("EFFR") & before) | (rates["rate_type"].eq("SOFR") & ~before)
    use = rates.loc[keep]
    series = pd.Series(
        use["rate_pct"].to_numpy(dtype=float),
        index=pd.DatetimeIndex(use["date"]).tz_convert(None).normalize(),
    ).sort_index()
    grid = pd.date_range(pd.Timestamp(first), pd.Timestamp(last), freq="D")
    nightly = series.reindex(series.index.union(grid)).ffill().reindex(grid)
    if nightly.isna().any():
        msg = "No funding rate for some financed nights"
        raise ValueError(msg)
    frac = nightly.to_numpy(dtype=float) / 100 / 360
    cum = np.r_[0.0, np.cumsum(frac)]
    index = [*grid.date, last + timedelta(days=1)]
    return pd.Series(cum, index=pd.Index(index))


def cmb_bills(auctions: pd.DataFrame) -> frozenset[str]:
    """Return bills whose first auction was a cash-management bill (R8)."""
    bills = auctions.loc[auctions["security_type"].eq("bill")].sort_values(
        ["auction_date", "cusip"]
    )
    first = bills.drop_duplicates("cusip", keep="first")
    flagged = first.loc[first["cash_management_bill"].fillna(False).astype(bool), "cusip"]
    return frozenset(str(c) for c in flagged)


def load_window(sample: str, master: pd.DataFrame, auctions: pd.DataFrame) -> WindowData:
    """Read and prepare one window's FedInvest marks, quotes, calendar and financing."""
    bounds = windows.window(sample)
    prices = windows.read_cash_prices(sample=sample)
    sessions = curve.survey_calendar(prices, sample=sample)
    holidays = windows.settlement_holidays(sessions, sample=sample)
    closures = windows.market_closures(sample)
    settles = windows.settle_days(sessions, holidays)
    settle = dict(zip(sessions, settles.date, strict=True))
    marks = mark_table(prices, settle, closures)
    rates = financing.read_rates(sample=sample)
    last_rate = max(pd.DatetimeIndex(rates["date"]).date)
    cum = cumulative_financing(rates, sessions[0], max(settle.values()) + timedelta(days=7))
    issue = master.set_index("cusip")["issue_date"]
    cmb = cmb_bills(auctions.loc[auctions["auction_date"].le(pd.Timestamp(bounds.end))])
    usable = marks.loc[marks["usable"]].assign(
        issue_date=lambda f: f["cusip"].map(issue),
    )
    notes = {
        d: g.reset_index(drop=True)
        for d, g in usable.loc[usable["kind"].eq("note")].groupby("date", sort=False)
    }
    bills = {
        d: g.reset_index(drop=True)
        for d, g in usable.loc[usable["kind"].eq("bill") & ~usable["cusip"].isin(cmb)].groupby(
            "date", sort=False
        )
    }
    per_cusip = {
        str(c): g.drop(columns="cusip").set_index("date").sort_index()
        for c, g in marks.groupby("cusip", sort=False)
    }
    last_price = max(pd.DatetimeIndex(prices["date"]).date)
    if last_price >= SEAL or last_rate >= SEAL:
        msg = "sealed data (2025 or later) was loaded"
        raise AssertionError(msg)
    return WindowData(
        sample=sample,
        sessions=sessions,
        settle=settle,
        marks=per_cusip,
        notes=notes,
        bills=bills,
        cum_financing=cum,
        early=frozenset(windows.EARLY_CLOSES),
        last_price_date=last_price,
        last_rate_date=last_rate,
    )


# ------------------------------------------------------------------------------------- hedges


def note_hedge(quotes: pd.DataFrame | None, cusip: str, maturity: date) -> str | None:
    """Return the R7 hedge: the latest-maturity usable note at least 25 days before ``maturity``."""
    if quotes is None or quotes.empty:
        return None
    limit = maturity - timedelta(days=HEDGE_GAP_DAYS)
    cand = quotes.loc[
        np.asarray([m <= limit for m in quotes["maturity"]], dtype=bool) & quotes["cusip"].ne(cusip)
    ]
    if cand.empty:
        return None
    issue = pd.to_datetime(cand["issue_date"]).fillna(pd.Timestamp("1900-01-01"))
    ranked = cand.assign(_mat=pd.to_datetime(cand["maturity"]), _iss=issue).sort_values(
        ["_mat", "_iss", "cusip"], ascending=[False, False, True]
    )
    return str(ranked["cusip"].iloc[0])


def bill_hedge(quotes: pd.DataFrame | None, crossing: date, after: date) -> str | None:
    """Return the R8 bill: maturing after ``after``, nearest ``crossing`` + 365 days."""
    if quotes is None or quotes.empty:
        return None
    target = crossing + timedelta(days=BILL_TARGET_DAYS)
    cand = quotes.loc[np.asarray([m > after for m in quotes["maturity"]], dtype=bool)]
    if cand.empty:
        return None
    gap = [abs((m - target).days) for m in cand["maturity"]]
    ranked = cand.assign(_gap=gap, _mat=pd.to_datetime(cand["maturity"])).sort_values(
        ["_gap", "_mat", "cusip"]
    )
    return str(ranked["cusip"].iloc[0])


# ---------------------------------------------------------------------------------------- P&L


def usable_at(data: WindowData, cusip: str, day: date) -> bool:
    """Whether the CUSIP has a usable mark on ``day``."""
    m = data.marks.get(cusip)
    return m is not None and day in m.index and bool(m.loc[day, "usable"])


def eod_at(data: WindowData, cusip: str, day: date) -> bool:
    """Whether the CUSIP has an eod price with finite risk on ``day``."""
    m = data.marks.get(cusip)
    return m is not None and day in m.index and bool(m.loc[day, "has_eod"])


def leg_path(data: WindowData, cusip: str, days: Sequence[date]) -> LegPath:
    """Carry-inclusive cumulative P&L per unit entry DV01 of a long leg (R9)."""
    m = data.marks[cusip]
    entry = days[0]
    dirty_e = float(m.loc[entry, "dirty_px"])
    dv01_e = float(m.loc[entry, "dv01"])
    coupon = float(m.loc[entry, "coupon_pct"])
    maturity = m.loc[entry, "maturity"]
    settle_e = data.settle[entry]
    _, nxt, _ = cash.coupon_period(
        np.asarray([settle_e], dtype="datetime64[D]"), np.asarray([maturity], dtype="datetime64[D]")
    )
    next_coupon = pd.Timestamp(nxt[0]).date()
    cum = data.cum_financing
    values: list[float] = []
    last = 0.0
    for k, day in enumerate(days):
        final = k == len(days) - 1
        if day in m.index and (
            bool(m.loc[day, "usable"]) or (final and bool(m.loc[day, "has_eod"]))
        ):
            settle_d = data.settle[day]
            paid = coupon / 2 if coupon > 0 and settle_e < next_coupon <= settle_d else 0.0
            funding = dirty_e * float(cum[settle_d] - cum[settle_e])
            last = (float(m.loc[day, "dirty_px"]) - dirty_e + paid - funding) / dv01_e
        values.append(last)
    dy = 100 * (float(m.loc[days[-1], "yield_pct"]) - float(m.loc[entry, "yield_pct"]))
    return LegPath(
        cum_bp=np.asarray(values, dtype=float),
        yield_change_bp=dy,
        dirty_entry=dirty_e,
        dv01_entry=dv01_e,
    )


def pick_entry(
    data: WindowData, variant: Variant, crossing: Crossing, i0: int, due: int
) -> tuple[int, str] | str:
    """Return (entry index, hedge CUSIP) under R5, R7 and R8, or a drop reason."""
    sessions = data.sessions
    last_exit = sessions[min(due + EXIT_STEPS - 1, len(sessions) - 1)]
    after = data.settle[last_exit]
    for idx in range(i0 - PRE, i0 - PRE + ENTRY_STEPS):
        day = sessions[idx]
        if day in data.early or not usable_at(data, crossing.cusip, day):
            continue
        hedge = (
            note_hedge(data.notes.get(day), crossing.cusip, crossing.maturity)
            if variant.hedge == "note"
            else bill_hedge(data.bills.get(day), crossing.crossing, after)
        )
        if hedge is not None:
            return idx, hedge
    return "no_entry"


def pick_exit(data: WindowData, legs: Sequence[str], due: int) -> tuple[int, bool] | str:
    """Return (exit index, forced) under R6, or a drop reason."""
    span = [
        idx
        for idx in range(due, min(due + EXIT_STEPS, len(data.sessions)))
        if data.sessions[idx] not in data.early
    ]
    for idx in span:
        if all(usable_at(data, c, data.sessions[idx]) for c in legs):
            return idx, False
    for idx in span:
        if all(eod_at(data, c, data.sessions[idx]) for c in legs):
            return idx, True
    return "no_exit"


def simulate(
    data: WindowData, variant: Variant, crossing: Crossing, order_bp: float
) -> Trade | str:
    """Trade one crossing as long c against its hedge, or return a drop reason."""
    sessions = data.sessions
    i0 = first_session_on_or_after(sessions, crossing.crossing)
    if i0 is None or i0 - PRE < 0 or i0 + variant.post + EXIT_STEPS - 1 >= len(sessions):
        return "edge"
    due = i0 + variant.post
    entry = pick_entry(data, variant, crossing, i0, due)
    if isinstance(entry, str):
        return entry
    e_idx, hedge = entry
    leave = pick_exit(data, (crossing.cusip, hedge), due)
    if isinstance(leave, str):
        return leave
    x_idx, forced = leave
    days = sessions[e_idx : x_idx + 1]
    long = leg_path(data, crossing.cusip, days)
    short = leg_path(data, hedge, days)
    pair = long.cum_bp - short.cum_bp
    steps = np.diff(np.r_[0.0, pair])
    daily = {d: float(v) for d, v in zip(days, steps, strict=True)}
    daily[days[0]] -= ORDERS_PER_LEG * order_bp
    daily[days[-1]] -= ORDERS_PER_LEG * order_bp
    nights = (data.settle[days[-1]] - data.settle[days[0]]).days
    specials = short.dirty_entry * SPECIALS_BP / 10_000 / 360 * nights / short.dv01_entry
    cost = 2 * ORDERS_PER_LEG * order_bp
    hedge_mat = data.marks[hedge].loc[days[0], "maturity"]
    return Trade(
        event=sessions[i0],
        cusip=crossing.cusip,
        hedge=hedge,
        entry=days[0],
        exit=days[-1],
        forced=forced,
        gross_bp=float(pair[-1]),
        cost_bp=cost,
        net_bp=float(pair[-1]) - cost,
        specials_bp=float(specials),
        yield_bp=-(long.yield_change_bp - short.yield_change_bp),
        hedge_dy_bp=short.yield_change_bp,
        hedge_gap_days=(crossing.maturity - hedge_mat).days,
        daily=daily,
    )


# ------------------------------------------------------------------------------- EOM-1 proxy


def eom_daily(data: WindowData) -> pd.Series:
    """Daily P&L of the cash EOM-1 proxy (R13), bp per unit DV01, on every window session."""
    sessions = data.sessions
    last_of_month: dict[tuple[int, int], int] = {}
    for idx, day in enumerate(sessions):
        last_of_month[day.year, day.month] = idx
    out = pd.Series(0.0, index=pd.Index(sessions))
    for me in last_of_month.values():
        start = me - EOM_LEAD
        if start < 0:
            continue
        day = sessions[start]
        quotes = data.notes.get(day)
        if quotes is None or quotes.empty:
            continue
        term = curve.remaining_years(list(quotes["maturity"]), [day] * len(quotes))
        cusip = str(quotes["cusip"].iloc[int(np.argmin(np.abs(term - EOM_TERM_YEARS)))])
        days = sessions[start : me + 1]
        if not eod_at(data, cusip, days[-1]):
            continue
        path = leg_path(data, cusip, days)
        out.loc[list(days)] += np.diff(np.r_[0.0, path.cum_bp])
    return out


# --------------------------------------------------------------------------------- statistics


def t_stat(x: FloatArray) -> float:
    """Return mean / (sd / sqrt(n)), NaN when undefined."""
    if x.size < 2:
        return math.nan
    sd = float(np.std(x, ddof=1))
    return float(np.mean(x)) / (sd / math.sqrt(x.size)) if sd > 0 else math.nan


def cluster_t(values: FloatArray, groups: Sequence[object]) -> float:
    """Return the CR1 cluster-robust t of the mean of ``values`` clustered by ``groups``."""
    n = values.size
    keys = pd.Index(list(groups))
    g = keys.nunique()
    if n < 2 or g < 2:
        return math.nan
    resid = values - values.mean()
    sums = pd.Series(resid).groupby(keys.to_numpy()).sum().to_numpy(dtype=float)
    var = g / (g - 1) * float(np.sum(sums**2)) / n**2
    return float(values.mean()) / math.sqrt(var) if var > 0 else math.nan


def nw_t(x: FloatArray, lags: int) -> float:
    """Return the Newey-West (Bartlett) t of the mean of ``x``."""
    n = x.size
    if n < 2:
        return math.nan
    e = x - x.mean()
    var = float(e @ e) / n
    for lag in range(1, min(lags, n - 1) + 1):
        var += 2 * (1 - lag / (lags + 1)) * float(e[lag:] @ e[:-lag]) / n
    return float(x.mean()) / math.sqrt(var / n) if var > 0 else math.nan


def event_table(trades: Sequence[Trade]) -> pd.DataFrame:
    """Return equal-weight event means of each trade statistic, one row per X0 date."""
    frame = pd.DataFrame(
        {
            "event": [t.event for t in trades],
            "gross": [t.gross_bp for t in trades],
            "net": [t.net_bp for t in trades],
            "cost": [t.cost_bp for t in trades],
            "specials": [t.specials_bp for t in trades],
            "yld": [t.yield_bp for t in trades],
            "hedge_dy": [t.hedge_dy_bp for t in trades],
        }
    )
    grouped = frame.groupby("event", sort=True)
    table = grouped.mean().assign(crossings=grouped.size())
    return table.assign(year=[d.year for d in table.index])


def daily_series(trades: Sequence[Trade], sessions: Sequence[date]) -> pd.Series:
    """Return the equal-weight-per-event daily net P&L on every window session."""
    counts: dict[date, int] = defaultdict(int)
    for t in trades:
        counts[t.event] += 1
    out = pd.Series(0.0, index=pd.Index(list(sessions)))
    for t in trades:
        w = 1.0 / counts[t.event]
        for day, value in t.daily.items():
            out.loc[day] += w * value
    return out


def year_breakdown(table: pd.DataFrame) -> dict[str, Json]:
    """Return events, mean net and share of total net by event year."""
    total = float(table["net"].sum())
    out: dict[str, Json] = {}
    for year, block in table.groupby("year"):
        net_sum = float(block["net"].sum())
        out[str(year)] = {
            "events": len(block),
            "net_bp_per_event": float(block["net"].mean()),
            "gross_bp_per_event": float(block["gross"].mean()),
            "net_sum_bp": net_sum,
            "share_of_net": net_sum / total if total > 0 else math.nan,
        }
    return out


def month_end_flags(data: WindowData, events: Sequence[date]) -> list[bool]:
    """Whether each event's X0 lies within two sessions of its month's last session (R14)."""
    sessions = data.sessions
    last_idx: dict[tuple[int, int], int] = {}
    for idx, day in enumerate(sessions):
        last_idx[day.year, day.month] = idx
    pos = {d: i for i, d in enumerate(sessions)}
    return [abs(pos[e] - last_idx[e.year, e.month]) <= 2 for e in events]


def level_exposure(table: pd.DataFrame) -> Json:
    """OLS of event gross on the hedge leg's yield change (bp); intercept t is iid."""
    y = table["gross"].to_numpy(dtype=float)
    x = table["hedge_dy"].to_numpy(dtype=float)
    if y.size < 3 or float(np.var(x)) == 0:
        return {"beta": math.nan, "r2": math.nan, "intercept_bp": math.nan, "intercept_t": math.nan}
    design = np.column_stack([np.ones_like(x), x])
    coef, *_ = np.linalg.lstsq(design, y, rcond=None)
    resid = y - design @ coef
    s2 = float(resid @ resid) / (y.size - 2)
    cov = s2 * np.linalg.inv(design.T @ design)
    r2 = 1 - float(resid @ resid) / float(((y - y.mean()) ** 2).sum())
    return {
        "beta": float(coef[1]),
        "r2": r2,
        "intercept_bp": float(coef[0]),
        "intercept_t": float(coef[0] / math.sqrt(cov[0, 0])),
    }


def summarize(
    trades: Sequence[Trade], drops: Mapping[str, int], data: WindowData, eom: pd.Series
) -> Json:
    """Return every reported statistic of one variant in one window."""
    if not trades:
        return {"events": 0, "crossings": 0, "drops": dict(drops)}
    table = event_table(trades)
    net = table["net"].to_numpy(dtype=float)
    gross = table["gross"].to_numpy(dtype=float)
    cost = table["cost"].to_numpy(dtype=float)
    ranked = np.sort(net)[::-1]
    total = float(net.sum())
    daily = daily_series(trades, data.sessions)
    active = daily.ne(0) & eom.ne(0)
    flags = np.asarray(month_end_flags(data, list(table.index)), dtype=bool)
    crossing_net = np.asarray([t.net_bp for t in trades], dtype=float)
    return {
        "events": len(table),
        "crossings": len(trades),
        "first_event": str(table.index[0]),
        "last_event": str(table.index[-1]),
        "drops": dict(drops),
        "forced_exits": sum(t.forced for t in trades),
        "gross_bp_per_event": float(gross.mean()),
        "gross_t": t_stat(gross),
        "net_bp_per_event": float(net.mean()),
        "net_sd_bp": float(np.std(net, ddof=1)) if net.size > 1 else math.nan,
        "net_t_date_clustered": t_stat(net),
        "net_t_nw2_events": nw_t(net, 2),
        "net_bp_per_crossing": float(crossing_net.mean()),
        "net_t_crossing_cr1": cluster_t(crossing_net, [t.event for t in trades]),
        "gross_over_round_trip": float(gross.mean() / cost.mean()),
        "net_2x_cost_bp_per_event": float((net - cost).mean()),
        "net_2x_cost_t": t_stat(net - cost),
        "net_specials10_bp_per_event": float((net - table["specials"].to_numpy()).mean()),
        "net_specials10_t": t_stat(net - table["specials"].to_numpy(dtype=float)),
        "yield_bp_per_event": float(table["yld"].mean()),
        "yield_t": t_stat(table["yld"].to_numpy(dtype=float)),
        "top5_share": float(ranked[:5].sum() / total) if total > 0 else math.nan,
        "net_ex_best5_bp_per_event": float(ranked[5:].mean()) if ranked.size > 5 else math.nan,
        "positive_event_share": float((net > 0).mean()),
        "by_year": year_breakdown(table),
        "month_end_events": int(flags.sum()),
        "month_end_net_bp_per_event": float(net[flags].mean()) if flags.any() else math.nan,
        "other_net_bp_per_event": float(net[~flags].mean()) if (~flags).any() else math.nan,
        "level_exposure": level_exposure(table),
        "hedge_gap_days_median": float(np.median([t.hedge_gap_days for t in trades])),
        "hedge_gap_days_max": int(max(t.hedge_gap_days for t in trades)),
        "daily_net_mean_bp": float(daily.mean()),
        "daily_net_nw10_t": nw_t(daily.to_numpy(dtype=float), 10),
        "eom_corr_all_days": float(daily.corr(eom)),
        "eom_corr_joint_days": float(daily[active].corr(eom[active]))
        if int(active.sum()) > 2
        else math.nan,
        "eom_joint_days": int(active.sum()),
    }


def impulse_path(data: WindowData, trades: Sequence[Trade]) -> Json:
    """Mean pair yield-spread path (c richening positive), X0-15..X0+10, zero at entry (R14)."""
    sessions = data.sessions
    pos = {d: i for i, d in enumerate(sessions)}
    paths = []
    for t in trades:
        i0 = pos[t.event]
        mc, mh = data.marks[t.cusip], data.marks[t.hedge]
        base = mc.loc[t.entry, "yield_pct"] - mh.loc[t.entry, "yield_pct"]
        row = []
        for k in PATH_OFFSETS:
            idx = i0 + k
            day = sessions[idx] if 0 <= idx < len(sessions) else None
            ok = day is not None and usable_at(data, t.cusip, day) and usable_at(data, t.hedge, day)
            spread = mc.loc[day, "yield_pct"] - mh.loc[day, "yield_pct"] if ok else math.nan
            row.append(-100 * (spread - base))
        paths.append(row)
    arr = np.asarray(paths, dtype=float)
    counts = np.sum(np.isfinite(arr), axis=0)
    mean = np.nanmean(arr, axis=0)
    sd = np.nanstd(arr, axis=0, ddof=1)
    return {
        "offsets": list(PATH_OFFSETS),
        "mean_bp": [float(v) for v in mean],
        "se_bp": [
            float(s / math.sqrt(c)) if c > 1 else math.nan for s, c in zip(sd, counts, strict=True)
        ],
        "n": [int(c) for c in counts],
    }


# -------------------------------------------------------------------------------------- gates


def l0_gates(dev: Json, val: Json) -> Json:
    """Return the R12 L0 gate results for one variant."""
    mean = float(dev["net_bp_per_event"])
    mde = 2.0 * float(dev["net_sd_bp"]) / math.sqrt(max(int(val["events"]), 1))
    years = dev["by_year"]
    assert isinstance(years, dict)
    positive = sum(1 for y in ("2018", "2019", "2020") if y in years and years[y]["net_sum_bp"] > 0)
    gates = {
        "t_ge_2": float(dev["net_t_date_clustered"]) >= 2.0,
        "sign_2_of_3_years": positive >= 2,
        "gross_ge_3x_round_trip": float(dev["gross_over_round_trip"]) >= 3.0,
        "validation_mde_le_dev_mean": mde <= mean,
    }
    underpowered = int(dev["events"]) < MIN_EVENTS
    met = all(gates.values())
    return {
        **gates,
        "validation_mde_bp": mde,
        "years_positive": positive,
        "underpowered": underpowered,
        "gates_met": met,
        "l0_pass": met and not underpowered,
    }


def max_share(window: Json) -> float:
    """Largest single-year share of a window's net (inf when total net is not positive)."""
    years = window["by_year"]
    assert isinstance(years, dict)
    shares = [float(v["share_of_net"]) for v in years.values()]
    if not shares or any(math.isnan(s) for s in shares):
        return math.inf
    return max(shares)


def book_checks(dev: Json, val: Json, rec: Json) -> Json:
    """Return the R13 book admission checks and the recent rule."""
    checks = {
        "dev_net_gt_0": float(dev["net_bp_per_event"]) > 0,
        "val_net_gt_0": float(val["net_bp_per_event"]) > 0,
        "dev_t_ge_1": float(dev["net_t_date_clustered"]) >= 1.0,
        "dev_ex_best5_gt_0": float(dev["net_ex_best5_bp_per_event"]) > 0,
        "val_ex_best5_gt_0": float(val["net_ex_best5_bp_per_event"]) > 0,
        "dev_year_share_le_40pct": max_share(dev) <= 0.40,
        "val_year_share_le_60pct": max_share(val) <= 0.60,
        "abs_eom_corr_dev_lt_0p3": abs(float(dev["eom_corr_all_days"])) < 0.3,
        "recent_net_gt_0": float(rec["net_bp_per_event"]) > 0,
    }
    return {**checks, "book_candidate": all(checks.values())}


# ------------------------------------------------------------------------------------- output


def clean(value: object) -> object:
    """Replace non-finite floats with None for JSON."""
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [clean(v) for v in value]
    if isinstance(value, np.bool_):
        return bool(value)
    return value


TRIAL_METRICS: Final = (
    ("events", "count"),
    ("crossings", "count"),
    ("gross_bp_per_event", "bp"),
    ("gross_t", "t"),
    ("net_bp_per_event", "bp"),
    ("net_t_date_clustered", "t"),
    ("net_t_crossing_cr1", "t"),
    ("net_2x_cost_bp_per_event", "bp"),
    ("net_specials10_bp_per_event", "bp"),
    ("yield_bp_per_event", "bp"),
    ("top5_share", "ratio"),
    ("net_ex_best5_bp_per_event", "bp"),
    ("eom_corr_all_days", "corr"),
)


def trial_rows(results: Mapping[str, Json], code: str) -> list[Json]:
    """Return trials.jsonl rows (no nulls: non-finite values are skipped)."""
    rows: list[Json] = []
    for variant in VARIANTS:
        block = results[variant.key]
        assert isinstance(block, dict)
        for sample in SAMPLES:
            stats = block[sample]
            n_obs = int(stats["events"])
            for metric, unit in TRIAL_METRICS:
                value = stats.get(metric)
                if value is None or not math.isfinite(float(value)):
                    continue
                rows.append(
                    {
                        "candidate_id": variant.candidate_id,
                        "run_id": RUN_ID,
                        "sample": sample,
                        "metric": metric,
                        "value": float(value),
                        "unit": unit,
                        "n_obs": n_obs,
                        "cost_id": COST_ID,
                        "code": code,
                        "status": "ok",
                        "note": "per event (equal-weight mean of crossings sharing X0)",
                    }
                )
        gates = {
            ("development", "l0_pass"): block["l0"]["l0_pass"],
            ("development", "l0_gates_met"): block["l0"]["gates_met"],
            ("validation", "book_candidate"): block["book"]["book_candidate"],
            ("recent", "recent_net_gt_0"): block["book"]["recent_net_gt_0"],
        }
        for (sample, metric), passed in gates.items():
            rows.append(
                {
                    "candidate_id": variant.candidate_id,
                    "run_id": RUN_ID,
                    "sample": sample,
                    "metric": metric,
                    "value": float(bool(passed)),
                    "unit": "pass",
                    "n_obs": int(block[sample]["events"]),
                    "cost_id": COST_ID,
                    "code": code,
                    "status": "ok",
                    "note": "gate result (1 pass, 0 fail)",
                }
            )
    return rows


def main() -> None:
    """Run H1, S1 and S2 on the three windows and write results.json and trials.jsonl."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    (OUT / "results.json").write_text(
        json.dumps({"run_id": RUN_ID, "rulings": list(RULINGS), "status": "rulings only"}, indent=2)
        + "\n"
    )
    order_bp = desk_cost.load()[COST_BUCKET].order_cost_bp(desk_cost.DECISION_K)
    master_all = cash.securities()
    auctions_all = cash.auctions()
    results: dict[str, Json] = {v.key: {} for v in VARIANTS}
    provenance: dict[str, Json] = {}
    paths: dict[str, Json] = {}
    for sample in SAMPLES:
        bounds = windows.window(sample)
        master = master_all.loc[master_all["first_auction_date"].le(pd.Timestamp(bounds.end))]
        data = load_window(sample, master, auctions_all)
        eom = eom_daily(data)
        crossings = crossings_in(master, bounds.start, bounds.end)
        provenance[sample] = {
            "sessions": len(data.sessions),
            "first_session": str(data.sessions[0]),
            "last_price_date": str(data.last_price_date),
            "last_rate_date": str(data.last_rate_date),
            "crossings_in_master": len(crossings),
            "crossing_dates_in_master": len({c.crossing for c in crossings}),
        }
        for variant in VARIANTS:
            trades: list[Trade] = []
            drops: dict[str, int] = defaultdict(int)
            for c in crossings:
                out = simulate(data, variant, c, order_bp)
                if isinstance(out, str):
                    drops[out] += 1
                else:
                    trades.append(out)
            block = results[variant.key]
            block[sample] = summarize(trades, drops, data, eom)
            if variant.key in {"H1", "S1"}:
                paths[f"{variant.key}_{sample}"] = impulse_path(data, trades)
        print(f"{sample}: done", flush=True)
    for variant in VARIANTS:
        block = results[variant.key]
        dev, val, rec = (block[s] for s in SAMPLES)
        assert isinstance(dev, dict)
        assert isinstance(val, dict)
        assert isinstance(rec, dict)
        block["l0"] = l0_gates(dev, val)
        block["book"] = book_checks(dev, val, rec)
        block["candidate_id"] = variant.candidate_id
    payload = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "card": "MMF397-1",
        "code_sha256": code,
        "rulings": list(RULINGS),
        "provenance": provenance,
        "results": results,
        "impulse_paths": paths,
    }
    (OUT / "results.json").write_text(json.dumps(clean(payload), indent=2) + "\n")
    rows = trial_rows(results, code)
    (OUT / "trials.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    for variant in VARIANTS:
        block = results[variant.key]
        for sample in SAMPLES:
            s = block[sample]
            assert isinstance(s, dict)
            print(
                f"{variant.key} {sample}: events {s['events']} crossings {s['crossings']} "
                f"gross {s.get('gross_bp_per_event', math.nan):+.3f} "
                f"net {s.get('net_bp_per_event', math.nan):+.3f} "
                f"t {s.get('net_t_date_clustered', math.nan):+.2f}"
            )
        print(variant.key, "L0", block["l0"], "BOOK", block["book"])


if __name__ == "__main__":
    main()
