"""L0 batch 20b: IDXOUT-1 second screen and maturity-matched hedges (Claude background agent).

Pre-registration: ``research/signals/L0/batch_2026-12-08_b20b_idxout.md`` (cards H1 replication,
H1b bill hedge, S1b stayer control, diagnostics, decision rule), card E2 and the shared cash rules
of ``batch_2026-12-08_b20_flows.md``, and the 18b rules they reference. Development window
2018-01-02..2020-12-31 only; the cash-lane readers refuse later dates. Costs are desk-v1 through
``ustalpha.eval.desk_cost``; the parameters are never printed or written. The rulings below were
written before any return was computed and are saved to ``results.json`` before the first
simulation. Written blind to the first screener's code and report.

Run from the repository root::

    USTALPHA_DATA_DIR=<data> uv run --locked python research/signals/L0/claude/b20b/screen_b20b.py
"""

import hashlib
import json
import math
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from math import fsum
from pathlib import Path
from typing import Any, Final, cast

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from numpy.typing import NDArray

from ustalpha.cashrv import cards, curve, financing, marks, pnl, windows
from ustalpha.data import basis, cash
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
RUN_ID: Final = "claude-r1-20261208"
COST_ID: Final = "desk-v1"
SAMPLE: Final = "development"
DEV_START: Final = date(2018, 1, 2)
DEV_END: Final = date(2020, 12, 31)
H1_ID: Final = "IDXOUT-1/H1/post5"
H1B_ID: Final = "IDXOUT-1/H1b/billhedge"
S1B_ID: Final = "IDXOUT-1/S1b/control"
HOLD: Final = 5
STAYER_MAX_YEARS: Final = 1.5
MIN_TRADES: Final = 100
STRESS_FUNDING_BP: Final = 10.0
PATH_BEFORE: Final = 5
PATH_AFTER: Final = 10
BILL_TYPE: Final = "MARKET BASED BILL"
DECISION_HOUR: Final = 13
type FloatArray = NDArray[np.float64]
type Row = dict[str, str | int | float]

RULINGS: Final = (
    "R1 Data and window. Only 2018-01-02..2020-12-31 is read: FedInvest prices and note/bond "
    "auction state through the cashrv readers; ZT and ZN 15:00-15:30 marks through "
    "ustalpha.cashrv.marks; SOFR/EFFR through ustalpha.cashrv.financing; basis v1 partitions "
    "2018-2020 filtered to sessions on or before 2020-12-31; the auction table filtered to "
    "auction dates on or before 2020-12-31 (bill cash-management flags and issued amounts). "
    "Nothing dated 2021 or later is read; the last date read per dataset is recorded.",
    "R2 Month end. ME is the last FedInvest survey session of a calendar month. ME+k and ME-k "
    "count survey sessions.",
    "R3 Index exit month. A note maturing on M has remaining maturity below one year from the "
    "day after M minus one calendar year (pandas DateOffset; 29 February maps to 28 February). "
    "The calendar month of that day is its exit month m; it leaves the index at m's ME. A note "
    "whose exit month is later than m is a stayer at m's ME.",
    "R4 H1 universe on ME, known at 13:00. FedInvest MARKET BASED NOTE or BOND, finite coupon, no "
    "call date, exit month equal to the ME month, and a buy_px released by 13:00 on ME. No 18b "
    "stale-quote or on-the-run filter (E2 selects by maturity alone; no on-the-run note is near "
    "one year).",
    "R5 Entry and exit. Long at ME's eod_px (15:30) with the 18b spike rule (|eod - buy yield| "
    "<= 10 bp, else no trade). No entries on early-close sessions (18b): the December MEs (31 "
    "December, 14:00 close) are not traded. Due exit = ME+5 survey sessions, moved to the next "
    "full session if it is an early close; 18b exit rule (next three sessions; the third forced). "
    "A trade whose due exit is after 2020-12-31 is not entered. Exit rules apply jointly to the "
    "note, its cash hedge and its futures marks (library code).",
    "R6 H1 hedge. Short ZT with DV01 equal to the note's entry DV01 (eod yield, one-bp bump). "
    "Futures DV01 = basis v1 CTD futures DV01 of the dated contract held into the next session "
    "(the next contract on a roll session): the EOD snapshot of that session (the 15:30 market, "
    "knowable at execution), else the same session's 11:30 snapshot, else the last earlier "
    "session of the same contract; price bp per 100 = USD DV01 / contract face x 10,000. Fixed "
    "at entry; same-contract 15:30 marks; two roll orders if a roll falls inside the hold. An ME "
    "without a ZT 15:30 mark has no H1 trade (the H1b and S1b trades of that ME stand).",
    "R7 H1b bill. At 13:00 on ME among FedInvest MARKET BASED BILL rows with a buy_px: drop "
    "cash-management bills (CUSIPs whose original auction, always before ME, was a CMB; a "
    "regular bill later reopened as a CMB stays eligible) and bills "
    "maturing on or before the due exit; take the bill with the smallest |bill maturity - note "
    "maturity|, ties to the earlier maturity, then CUSIP. Short with DV01 equal to the note's, "
    "general collateral. Bill yield and DV01 use T+0 settlement (the FedInvest bill convention); "
    "both legs are financed over the market's T+1 settlement nights. A bill EOD on a session whose "
    "next weekday is a full market holiday fails the spike rule (data report doubt 4; price audit "
    "before returns: mean EOD minus BUY yield of 250-370 day bills -0.84 bp on those sessions "
    "against -0.06 bp on others). If the matched bill fails the entry spike rule: no trade.",
    "R8 S1b stayer. At 13:00 on ME among nominal fixed-coupon non-callable notes and bonds with a "
    "buy_px whose exit month is after the ME month and with remaining maturity at ME of at most "
    "1.5 years (actual days / 365.25): the smallest |maturity - note maturity|, ties to the "
    "earlier maturity, then CUSIP. Short with DV01 equal to the note's, general collateral. If "
    "it fails the entry spike rule: no trade. One hedge per trade; trades may share a hedge CUSIP.",
    "R9 Accounting. The 18b library: daily mark-to-market at eod_px (spike days carried), coupons "
    "on entry_settle < coupon <= exit_settle, T+1 settlement on the bond-market calendar, ACT/360 "
    "SOFR financing (EFFR before 2018-04-02), shorts earn general collateral. P&L in yield bp per "
    "unit of the USD 3k main DV01; USD = bp x 3,000. Trade numbers by entry date, daily and "
    "regime numbers by P&L date.",
    "R10 Costs. desk-v1 at USD 3k DV01 per order: the exiting note, the stayer and the bill use "
    "the 2-year cash bucket (batch 20 ruling for bills and coupons under 1.5 years); ZT orders use "
    "the ZT model; two orders per interior roll. Round trips are recorded before returns.",
    "R11 Gates (batch 20 shared rules). (1) daily net mean > 0 and t >= 2.0 with SE = max(iid, NW "
    "lag 10, NW lag 21) over every development survey session including flat days; (2) net "
    "positive in at least two of 2018, 2019, 2020 and positive without March-April 2020; (3) "
    "mean gross per trade >= 3x the mean realised round trip (orders plus rolls); (4) the same "
    "trades shifted one survey session (entry and exit, same instruments and DV01 shares; a "
    "shifted trade that cannot fill counts zero) keep a positive mean gross per original trade, "
    "and the mean session-one gross is at most 50% of the mean full-hold gross (failed when the "
    "full-hold gross is not positive); (5) cost stress: every order and roll cost doubled on all "
    "dates and long cash funded at SOFR + 10 bp (shorts unchanged), stressed daily mean > 0. "
    "Fewer than 100 trades: underpowered, cannot pass on t alone.",
    "R12 Decision rule. 'Passes L0' means all five gates. For H1b and S1b the file's parenthesis "
    "(gross positive with t >= 2) is also checked as floored daily gross t >= 2; a card that "
    "fails all five gates fails L0 whatever its gross t. The branch is applied mechanically.",
    "R13 Diagnostics (no gate). By entry year and by quarter-end versus other month-ends. Gross "
    "path ME-5..ME+10: each event's note minus its ME-chosen hedge (stayer, bill, ZT), daily "
    "carry-inclusive yield bp per unit DV01 with DV01 fixed at ME-5, cumulated and set to zero at "
    "ME; events needing sessions outside the window, or without a valid ME-5 start mark, are "
    "dropped; mean and 2 standard errors "
    "across events. Size: issued par (sum of total_accepted_usd over auctions issued by ME) x "
    "eod_px / 100 of the exiting notes over the same for every FedInvest nominal note and bond "
    "still in the index during the ME month (exit month at or after it); the issued amount "
    "ignores buybacks and SOMA holdings. Exposure: per-trade gross regressed on the ZT yield "
    "change and the ZN minus ZT change over the trade (futures marks, entry DV01). Concentration: "
    "best day and best month share of net, leave-one-year-out daily mean, without the best 1% of "
    "trades.",
)


# --------------------------------------------------------------------------------- selection


def exit_month(maturity: date) -> date:
    """First day of the calendar month in which the remaining maturity first falls below 1y."""
    below = pd.Timestamp(maturity) - pd.DateOffset(years=1) + pd.Timedelta(days=1)
    return date(below.year, below.month, 1)


def month_start(day: date) -> date:
    """First calendar day of the month of ``day``."""
    return date(day.year, day.month, 1)


def month_ends(sessions: Sequence[date]) -> tuple[date, ...]:
    """Last survey session of each calendar month in the sequence."""
    last: dict[date, date] = {}
    for day in sorted(sessions):
        last[month_start(day)] = day
    return tuple(last.values())


def _known_rows(prices: pd.DataFrame, me: date) -> pd.DataFrame:
    """Rows of ``me`` with only the fields released by 13:00 New York (BUY side and terms)."""
    rows = prices.loc[pd.DatetimeIndex(prices["date"]).date == me]
    cutoff = windows.ny_clock([me], DECISION_HOUR)[0]
    released = pd.DatetimeIndex(rows["buy_sell_available_at"]) <= cutoff
    priced = rows["buy_px"].gt(0) & np.isfinite(rows["buy_px"]) & released
    columns = ["cusip", "type_raw", "coupon_pct", "maturity", "call_date"]
    known = rows.loc[priced, columns]
    return cast("pd.DataFrame", known.assign(maturity=pd.DatetimeIndex(known["maturity"]).date))


def _nominal(rows: pd.DataFrame) -> pd.DataFrame:
    fixed = rows["type_raw"].isin(curve.NOMINAL_TYPES) & np.isfinite(rows["coupon_pct"])
    return cast("pd.DataFrame", rows.loc[fixed & rows["call_date"].isna()])


def exiting_notes(prices: pd.DataFrame, me: date) -> pd.DataFrame:
    """Nominal notes and bonds that leave the index at ``me`` (known at 13:00 on ``me``)."""
    rows = _nominal(_known_rows(prices, me))
    leaving = [exit_month(m) == month_start(me) for m in rows["maturity"]]
    return rows.loc[leaving].sort_values(["maturity", "cusip"]).reset_index(drop=True)


def _nearest(candidates: pd.DataFrame, maturity: date) -> str | None:
    if candidates.empty:
        return None
    gap = [abs((m - maturity).days) for m in candidates["maturity"]]
    ranked = candidates.assign(gap=gap).sort_values(["gap", "maturity", "cusip"])
    return str(ranked["cusip"].iloc[0])


def matched_bill(
    prices: pd.DataFrame, me: date, maturity: date, due: date, cmb: frozenset[str]
) -> str | None:
    """Regular bill with a 13:00 quote whose maturity is nearest ``maturity`` (R7)."""
    rows = _known_rows(prices, me)
    bills = rows.loc[
        rows["type_raw"].eq(BILL_TYPE)
        & ~rows["cusip"].isin(cmb)
        & np.asarray([m > due for m in rows["maturity"]], dtype=bool)
    ]
    return _nearest(bills, maturity)


def matched_stayer(prices: pd.DataFrame, me: date, maturity: date) -> str | None:
    """Nearest-maturity index stayer with at most 1.5 years left at ``me`` (R8)."""
    rows = _nominal(_known_rows(prices, me))
    stays = np.asarray([exit_month(m) > month_start(me) for m in rows["maturity"]], dtype=bool)
    years = curve.remaining_years(list(rows["maturity"]), [me] * len(rows))
    return _nearest(rows.loc[stays & (years <= STAYER_MAX_YEARS)], maturity)


def due_date(sessions: Sequence[date], full: Sequence[date], me: date, hold: int) -> date | None:
    """ME+hold survey session, moved to the next full session; None past the window."""
    position = list(sessions).index(me)
    if position + hold >= len(sessions):
        return None
    due = sessions[position + hold]
    later = [day for day in full if day >= due]
    return later[0] if later else None


@dataclass(frozen=True, slots=True, kw_only=True)
class Event:
    """One exiting note at one month end, with its 13:00 hedge choices."""

    me: date
    cusip: str
    maturity: date
    due: date
    bill: str | None
    stayer: str | None
    quarter_end: bool


def build_events(
    prices: pd.DataFrame,
    sessions: Sequence[date],
    full: Sequence[date],
    cmb: frozenset[str],
) -> tuple[tuple[Event, ...], dict[str, int]]:
    """Every exiting note on every full-session month end with an in-window due exit."""
    events: list[Event] = []
    skipped: Counter[str] = Counter()
    full_set = frozenset(full)
    for me in month_ends(sessions):
        notes = exiting_notes(prices, me)
        if me not in full_set:
            skipped["early-close month end"] += len(notes)
            continue
        due = due_date(sessions, full, me, HOLD)
        if due is None or due > DEV_END:
            skipped["due exit outside window"] += len(notes)
            continue
        for row in notes.itertuples(index=False):
            maturity = cast("date", row.maturity)
            events.append(
                Event(
                    me=me,
                    cusip=str(row.cusip),
                    maturity=maturity,
                    due=due,
                    bill=matched_bill(prices, me, maturity, due, cmb),
                    stayer=matched_stayer(prices, me, maturity),
                    quarter_end=me.month in (3, 6, 9, 12),
                )
            )
    return tuple(events), dict(skipped)


def card_entries(events: Sequence[Event], card: str) -> tuple[tuple[pnl.Entry, ...], int]:
    """Library entries for one card; events without a hedge candidate are counted."""
    out: list[pnl.Entry] = []
    missing = 0
    for ev in events:
        base = {"cusip": ev.cusip, "entry_day": ev.me, "due": ev.due, "root": "ZT"}
        match card:
            case "H1":
                out.append(pnl.Entry(**base, style="future_single"))
            case "H1b" | "S1b":
                hedge = ev.bill if card == "H1b" else ev.stayer
                if hedge is None:
                    missing += 1
                    continue
                fair = pnl.FairHedge(nearest=hedge)
                out.append(pnl.Entry(**base, style="cash_single", fair=fair))
            case _:
                msg = f"unknown card {card}"
                raise ValueError(msg)
    return tuple(out), missing


# --------------------------------------------------------------------------------- market


def ctd_dv01_bp(futures: pd.DataFrame, table: pd.DataFrame, root: str) -> FloatArray:
    """R6: CTD futures DV01 (price bp per 100) of the contract held out of each session."""
    face = float(basis.CONTRACT_FACE_USD[root])
    rows = table.loc[table["root"].eq(root)]
    by_key: dict[tuple[str, date, str], float] = {
        (str(sym), cast("date", day), str(snap)): float(value)
        for sym, day, snap, value in zip(
            rows["symbol"],
            rows["session_date"],
            rows["snapshot"],
            rows["futures_dv01_usd"],
            strict=True,
        )
        if np.isfinite(value)
    }
    history: dict[str, list[tuple[date, float]]] = {}
    for (symbol, day, _), value in sorted(by_key.items(), key=lambda kv: (kv[0][1], kv[0][2])):
        history.setdefault(symbol, []).append((day, value))
    out = np.full(len(futures), np.nan)
    held = np.where(futures["roll_out"].astype(bool), futures["next_symbol"], futures["symbol"])
    for i, (label, symbol) in enumerate(zip(futures.index, held, strict=True)):
        day, name = cast("date", label), str(symbol)
        found = by_key.get((name, day, "eod"), by_key.get((name, day, "survey")))
        if found is None:
            earlier = [v for d, v in history.get(name, []) if d < day]
            found = earlier[-1] if earlier else None
        if found is not None:
            out[i] = found / face * 10_000
    return out


def bill_marks(
    prices: pd.DataFrame, holidays: frozenset[date], sessions: Sequence[date]
) -> dict[str, pd.DataFrame]:
    """R7: bill marks in the library's cash-mark layout, T+0 yields and DV01."""
    bills = prices.loc[prices["type_raw"].eq(BILL_TYPE)].assign(
        date=lambda f: pd.DatetimeIndex(f["date"]).date
    )
    settle = pd.Series(pd.DatetimeIndex(bills["date"]), index=bills.index)
    bills = bills.loc[settle.lt(bills["maturity"])]
    settle = settle.loc[bills.index]
    zero = pd.Series(0.0, index=bills.index)
    risk = curve.cash_risk(bills["eod_px"], zero, bills["maturity"], settle)
    buy = cash.yield_from_price(bills["buy_px"], zero, bills["maturity"], settle)
    sell = cash.yield_from_price(bills["sell_px"], zero, bills["maturity"], settle)
    released = pd.DatetimeIndex(bills["buy_sell_available_at"]) <= windows.ny_clock(
        list(bills["date"]), 15, 30
    )
    gap = 100 * (risk["yield_pct"].to_numpy(dtype=float) - buy)
    pre_holiday = np.asarray([_next_weekday(d) in holidays for d in bills["date"]], dtype=bool)
    good = (
        risk["dirty_px"].notna().to_numpy(dtype=bool)
        & released
        & (np.abs(gap) <= 10 + 1e-9)
        & ~pre_holiday
    )
    term = curve.remaining_years(bills["maturity"], list(bills["date"]))
    marked = (
        bills[["date", "cusip", "maturity", "coupon_pct", "eod_px"]]
        .assign(coupon_pct=0.0)
        .join(risk)
        .assign(
            maturity_years=term,
            cash_bucket=curve.cash_bucket(term),
            checked=good,
            gap_bp=gap,
            half_spread_bp=np.where(released, np.maximum(0.0, 100 * (sell - buy)), np.nan),
        )
    )
    known = frozenset(sessions)
    return {
        str(cusip): block.drop(columns="cusip").set_index("date").sort_index()
        for cusip, block in marked.loc[[d in known for d in marked["date"]]].groupby(
            "cusip", sort=False
        )
    }


def _next_weekday(day: date) -> date:
    step = 3 if day.weekday() == 4 else 2 if day.weekday() == 5 else 1
    return day + timedelta(days=step)


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Development market, events and the bookkeeping of what was read."""

    market: pnl.Market
    prices: pd.DataFrame
    events: tuple[Event, ...]
    skipped_events: dict[str, int]
    issued: pd.DataFrame
    last_read: dict[str, str]
    dv01_fallbacks: dict[str, int]


def _read_basis() -> pd.DataFrame:
    cols = ["root", "session_date", "symbol", "snapshot", "futures_dv01_usd"]
    table = pd.concat(
        [
            pd.read_parquet(
                basis.BASIS_PATH / f"year={year}" / "part.parquet",
                columns=cols,
                filters=[
                    ("session_date", "<=", pd.Timestamp(DEV_END)),
                    ("root", "in", ["ZT", "ZN"]),
                ],
            )
            for year in (2018, 2019, 2020)
        ],
        ignore_index=True,
    ).drop_duplicates(["root", "session_date", "symbol", "snapshot"])
    if table["session_date"].max() > pd.Timestamp(DEV_END):
        msg = "a basis row after the development window was read"
        raise AssertionError(msg)
    return table.assign(session_date=pd.DatetimeIndex(table["session_date"]).date)


def _read_auctions() -> pd.DataFrame:
    table = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        columns=[
            "cusip",
            "auction_date",
            "issue_date",
            "security_type",
            "cash_management_bill",
            "total_accepted_usd",
        ],
        filters=[("auction_date", "<=", pd.Timestamp(DEV_END))],
    )
    if pd.DatetimeIndex(table["auction_date"]).max() > pd.Timestamp(DEV_END):
        msg = "an auction after the development window was read"
        raise AssertionError(msg)
    return table


def load_inputs() -> Inputs:
    """Read every development input and build the market (no returns are computed here)."""
    prices = windows.read_cash_prices(sample=SAMPLE)
    holidays = windows.development_holidays()
    sessions = curve.survey_calendar(prices, sample=SAMPLE)
    futures = marks.read_futures_marks(sample=SAMPLE, roots=("ZT", "ZN"))
    table = _read_basis()
    replaced = {}
    fallbacks: dict[str, int] = {}
    for root, frame in futures.items():
        dv01 = ctd_dv01_bp(frame, table, root)
        fallbacks[root] = int(np.isnan(dv01).sum())
        replaced[root] = frame.assign(dv01_bp=dv01)
    rates = financing.read_rates(sample=SAMPLE)
    market = pnl.prepare_market(
        prices,
        replaced,
        rates,
        pnl.OrderCosts(models=desk_cost.load()),
        holidays,
        early=windows.EARLY_CLOSES,
        sample=SAMPLE,
    )
    market = replace(
        market, cash_marks={**market.cash_marks, **bill_marks(prices, holidays, sessions)}
    )
    auctions = _read_auctions()
    events, skipped = build_events(prices, sessions, market.full_sessions, _cmb_set(auctions))
    last = {
        "fedinvest_prices": str(pd.DatetimeIndex(prices["date"]).max().date()),
        "auctions_auction_date": str(pd.DatetimeIndex(auctions["auction_date"]).max().date()),
        "futures_15_30_marks": str(max(max(f.index) for f in futures.values())),
        "basis_v1": str(max(table["session_date"])),
        "sofr_effr_rates": str(pd.DatetimeIndex(rates["date"]).max().date()),
    }
    return Inputs(
        market=market,
        prices=prices,
        events=events,
        skipped_events=skipped,
        issued=auctions,
        last_read=last,
        dv01_fallbacks=fallbacks,
    )


def _cmb_set(auctions: pd.DataFrame) -> frozenset[str]:
    """Bills whose original (first) auction was a cash-management bill (R7)."""
    bills = auctions.loc[auctions["security_type"].eq("bill")].sort_values(
        ["auction_date", "cusip"]
    )
    first = bills.drop_duplicates("cusip", keep="first")
    flagged = first.loc[first["cash_management_bill"].fillna(False).astype(bool), "cusip"]
    return frozenset(str(c) for c in flagged)


# --------------------------------------------------------------------------------- gates


@dataclass(frozen=True, slots=True, kw_only=True)
class CardRun:
    """Base, delayed and stressed simulations of one card."""

    card: str
    plan: cards.Plan
    base: cards.Simulation
    delayed: cards.Simulation
    stressed: cards.Simulation
    missing_hedge: int


def round_trips(plan: cards.Plan) -> dict[str, float]:
    """Mean scheduled round trip (orders plus rolls) per trade, before returns."""
    costs = [float(o.charges.order.sum() + o.charges.roll.sum()) for o in plan.orders]
    rolls = [float(o.charges.roll.sum()) for o in plan.orders]
    n = len(costs)
    return {
        "trades": n,
        "round_trip_bp_mean": fsum(costs) / n if n else math.nan,
        "roll_bp_mean": fsum(rolls) / n if n else math.nan,
    }


def gates(run: CardRun) -> tuple[dict[str, float], dict[str, bool]]:
    """Batch-20 development gates on one card (R11)."""
    daily, trades = run.base.daily, run.base.trades
    n = len(trades)
    info = cards.se_floor(daily["net_bp"])
    gross_info = cards.se_floor(daily["gross_bp"])
    idx = pd.DatetimeIndex(daily.index)
    net = daily["net_bp"].to_numpy(dtype=float)
    years = {y: float(net[idx.year == y].sum()) for y in (2018, 2019, 2020)}
    spring = (idx >= pd.Timestamp(pnl.SPRING_2020[0])) & (idx <= pd.Timestamp(pnl.SPRING_2020[1]))
    ex_spring = float(net[~spring].sum())
    gross = float(trades["gross_bp"].mean()) if n else math.nan
    cost = float(trades["cost_bp"].mean()) if n else math.nan
    shifted = float(run.delayed.daily["gross_bp"].sum()) / n if n else math.nan
    first = fsum(float(f.daily["gross_bp"].iloc[1]) for f in run.base.fills) / n if n else math.nan
    share = first / gross if gross > 0 else math.nan
    stress = run.stressed.daily["gross_bp"] - 2 * run.stressed.daily["cost_bp"]
    stress_mean = float(stress.mean())
    gate = {
        "net_and_t": bool(info.mean_bp > 0 and info.t >= 2.0),
        "regime": bool(sum(v > 0 for v in years.values()) >= 2 and ex_spring > 0),
        "gross_cost": bool(n > 0 and gross >= 3 * cost),
        "delay_and_session_one": bool(shifted > 0 and math.isfinite(share) and share <= 0.5),
        "cost_stress": bool(stress_mean > 0),
    }
    metrics: dict[str, float] = {
        "trades": n,
        "sessions": len(daily),
        "net_daily_bp": info.mean_bp,
        "net_daily_t": info.t,
        "net_iid_se_bp": info.iid_se_bp,
        "net_nw10_se_bp": info.nw10_se_bp,
        "net_nw21_se_bp": info.nw21_se_bp,
        "gross_daily_bp": gross_info.mean_bp,
        "gross_daily_t": gross_info.t,
        "usd_per_day_3k": info.mean_bp * pnl.DV01_USD,
        "gross_bp_per_trade": gross,
        "net_bp_per_trade": float(trades["net_bp"].mean()) if n else math.nan,
        "cash_bp_per_trade": float(trades["cash_bp"].mean()) if n else math.nan,
        "hedge_bp_per_trade": float(trades["hedge_bp"].mean()) if n else math.nan,
        "round_trip_bp_per_trade": cost,
        "gross_over_round_trip": gross / cost if cost > 0 else math.nan,
        "hit_rate_net": float((trades["net_bp"] > 0).mean()) if n else math.nan,
        "net_2018_bp": years[2018],
        "net_2019_bp": years[2019],
        "net_2020_bp": years[2020],
        "net_ex_march_april_2020_bp": ex_spring,
        "shifted_gross_bp_per_trade": shifted,
        "shifted_trades": len(run.delayed.trades),
        "session_1_gross_bp_per_trade": first,
        "session_1_gross_share": share,
        "stress_net_daily_bp": stress_mean,
        "stress18b_net_daily_bp": float(daily["stress_net_bp"].mean()),
        "forced_exits": int(trades["forced"].sum()) if n else 0,
        "missing_hedge_candidate": run.missing_hedge,
    }
    return metrics, gate


def passes(metrics: Mapping[str, float], gate: Mapping[str, bool]) -> bool:
    """All five gates and at least 100 trades."""
    return all(gate.values()) and metrics["trades"] >= MIN_TRADES


def run_card(market: pnl.Market, events: Sequence[Event], card: str) -> CardRun:
    """Plan, simulate, delay and stress one card."""
    entries, missing = card_entries(events, card)
    plan = cards.plan_entries(market, entries)
    return CardRun(
        card=card,
        plan=plan,
        base=cards.simulate(market, plan),
        delayed=cards.simulate(market, cards.delayed_plan(market, plan)),
        stressed=cards.simulate(market, plan, pnl.Carry(add_sofr_bp=STRESS_FUNDING_BP)),
        missing_hedge=missing,
    )


def decision_branch(h1: bool, h1b: bool, s1b: bool) -> str:
    """The file's fixed decision rule."""
    if not h1:
        return "H1 replication fails L0: E2 recorded as not replicated and closed"
    if not (h1b or s1b):
        return (
            "H1 passes but H1b and S1b both fail L0: E2 recorded as a front-end curve effect, "
            "not an index flow, and closed as a sleeve"
        )
    return "H1b or S1b passes L0: IDXOUT-1 goes to Claude's review, then one validation read"


# --------------------------------------------------------------------------------- diagnostics


def _trade_table(run: CardRun, events: Sequence[Event]) -> pd.DataFrame:
    quarter = {(e.me, e.cusip): e.quarter_end for e in events}
    trades = cast(
        "pd.DataFrame", run.base.trades.assign(cusip=[f.trade.entry.cusip for f in run.base.fills])
    )
    return trades.assign(
        quarter_end=[quarter[(e, c)] for e, c in zip(trades["entry"], trades["cusip"], strict=True)]
    )


def by_group(trades: pd.DataFrame, key: pd.Series) -> dict[str, dict[str, float]]:
    """Trades, mean gross and net per trade by a grouping key."""
    out: dict[str, dict[str, float]] = {}
    for label, block in trades.groupby(key, sort=True):
        out[str(label)] = {
            "trades": len(block),
            "gross_bp_per_trade": float(block["gross_bp"].mean()),
            "net_bp_per_trade": float(block["net_bp"].mean()),
        }
    return out


def concentration(run: CardRun, events: Sequence[Event]) -> dict[str, float]:
    """Best day and month shares, leave-one-year-out means, net without the best 1% trades."""
    daily = run.base.daily["net_bp"]
    total = float(daily.sum())
    trades = _trade_table(run, events)
    by_month = trades.groupby("entry")["net_bp"].sum()
    idx = pd.DatetimeIndex(daily.index)
    out = {
        "best_day_share": float(daily.max()) / total if total > 0 else math.nan,
        "best_month_share": float(by_month.max()) / total if total > 0 else math.nan,
    }
    for year in (2018, 2019, 2020):
        out[f"daily_net_mean_without_{year}"] = float(daily[idx.year != year].mean())
    drop = max(1, math.ceil(0.01 * len(trades)))
    kept = trades["net_bp"].sort_values().iloc[:-drop]
    out["net_bp_per_trade_without_best_1pct"] = float(kept.mean())
    return out


def exposure(market: pnl.Market, run: CardRun) -> dict[str, float]:
    """Per-trade gross on ZT yield change and ZN-ZT slope change over the trade (OLS)."""
    rows = []
    for fill in run.base.fills:
        days = pnl.trade_sessions(market, fill.trade)
        try:
            d_zt = -float(pnl.futures_path(market.futures_marks["ZT"], days).sum())
            d_zn = -float(pnl.futures_path(market.futures_marks["ZN"], days).sum())
        except pnl.UnpricedTradeError:
            continue
        rows.append((float(fill.daily["gross_bp"].sum()), d_zt, d_zn - d_zt))
    data = np.asarray(rows, dtype=float)
    if len(data) < 5:
        return {}
    y, x = data[:, 0], np.column_stack([np.ones(len(data)), data[:, 1], data[:, 2]])
    beta, *_ = np.linalg.lstsq(x, y, rcond=None)
    resid = y - x @ beta
    dof = len(y) - x.shape[1]
    cov = float(resid @ resid) / dof * np.linalg.inv(x.T @ x)
    se = np.sqrt(np.diag(cov))
    r2 = 1 - float(resid @ resid) / float(((y - y.mean()) ** 2).sum())
    return {
        "trades": len(y),
        "beta_zt_yield_change": float(beta[1]),
        "beta_zt_t": float(beta[1] / se[1]),
        "beta_zn_minus_zt_change": float(beta[2]),
        "beta_slope_t": float(beta[2] / se[2]),
        "intercept_bp_per_trade": float(beta[0]),
        "intercept_t_iid": float(beta[0] / se[0]),
        "r2": r2,
    }


def gross_paths(market: pnl.Market, events: Sequence[Event]) -> dict[str, FloatArray]:
    """R13 path: cumulative note-minus-hedge gross per event, zero at ME (rows = events)."""
    sessions = list(market.sessions)
    out: dict[str, list[FloatArray]] = {"stayer": [], "bill": [], "zt": [], "note": []}
    for ev in events:
        pos = sessions.index(ev.me)
        if pos < PATH_BEFORE or pos + PATH_AFTER >= len(sessions):
            continue
        days = pd.Index(sessions[pos - PATH_BEFORE : pos + PATH_AFTER + 1])
        try:
            note, _ = pnl._cash_path(market, ev.cusip, days, 1, pnl.GC)
        except pnl.UnpricedTradeError, KeyError, TypeError:
            continue
        legs: dict[str, FloatArray | None] = {"note": np.zeros(len(days))}
        for name, hedge in (("stayer", ev.stayer), ("bill", ev.bill)):
            try:
                legs[name] = (
                    None if hedge is None else pnl._cash_path(market, hedge, days, -1, pnl.GC)[0]
                )
            except pnl.UnpricedTradeError, KeyError, TypeError:
                legs[name] = None
        try:
            legs["zt"] = -pnl.futures_path(market.futures_marks["ZT"], days)
        except pnl.UnpricedTradeError:
            legs["zt"] = None
        for name, hedge_bp in legs.items():
            if hedge_bp is None:
                continue
            cum = np.cumsum(note + hedge_bp)
            if np.isfinite(cum).all():  # a failed spike check at ME-5 leaves no start mark
                out[name].append(cum - cum[PATH_BEFORE])
    return {
        k: np.vstack(v) if v else np.empty((0, PATH_BEFORE + PATH_AFTER + 1))
        for k, v in out.items()
    }


def path_summary(paths: Mapping[str, FloatArray]) -> dict[str, dict[str, Any]]:
    """Mean and 2 SE bands per offset for each hedge."""
    offsets = list(range(-PATH_BEFORE, PATH_AFTER + 1))
    out: dict[str, dict[str, Any]] = {}
    for name, block in paths.items():
        if len(block) < 2:
            continue
        mean = block.mean(axis=0)
        se = block.std(axis=0, ddof=1) / math.sqrt(len(block))
        out[name] = {
            "events": len(block),
            "offsets": offsets,
            "mean_bp": [float(v) for v in mean],
            "se_bp": [float(v) for v in se],
        }
    return out


def size_shares(inputs: Inputs) -> pd.DataFrame:
    """Exiting market value over index market value at each traded month end (R13)."""
    issued = inputs.issued.loc[inputs.issued["security_type"].isin(["note", "bond"])]
    prices = inputs.prices
    rows = []
    for me in sorted({e.me for e in inputs.events}):
        stamp = pd.Timestamp(me)
        par = (
            issued.loc[pd.DatetimeIndex(issued["issue_date"]) <= stamp]
            .groupby("cusip")["total_accepted_usd"]
            .sum()
        )
        day = prices.loc[pd.DatetimeIndex(prices["date"]) == stamp]
        day = _nominal(day.assign(maturity=lambda f: pd.DatetimeIndex(f["maturity"]).date))
        month = month_start(me)
        exits = np.asarray([exit_month(m) for m in day["maturity"]])
        members = day.loc[exits >= month].assign(exiting=exits[exits >= month] == month)
        value = members["cusip"].map(par).fillna(0.0) * members["eod_px"] / 100
        total = float(value.sum())
        rows.append(
            {
                "me": me,
                "exiting_notes": int(members["exiting"].sum()),
                "exiting_share": float(value[members["exiting"]].sum()) / total,
            }
        )
    return pd.DataFrame(rows)


def size_diagnostic(inputs: Inputs, runs: Mapping[str, CardRun]) -> dict[str, Any]:
    """Share statistics and mean event gross by share tercile for each card."""
    shares = size_shares(inputs)
    out: dict[str, Any] = {
        "months": len(shares),
        "share_mean": float(shares["exiting_share"].mean()),
        "share_min": float(shares["exiting_share"].min()),
        "share_max": float(shares["exiting_share"].max()),
    }
    tercile = pd.qcut(shares["exiting_share"], 3, labels=["low", "mid", "high"])
    lookup = dict(zip(shares["me"], tercile.astype(str), strict=True))
    for card, run in runs.items():
        trades = run.base.trades
        per_month = trades.groupby("entry")["gross_bp"].mean()
        frame = pd.DataFrame(
            {"gross": per_month, "share": shares.set_index("me")["exiting_share"]}
        ).dropna()
        out[card] = {
            "corr_month_gross_vs_share": float(frame["gross"].corr(frame["share"])),
            "gross_bp_by_tercile": {
                str(k): float(v)
                for k, v in trades.groupby(trades["entry"].map(lookup))["gross_bp"].mean().items()
            },
        }
    return out


def hedge_distance(inputs: Inputs) -> dict[str, float]:
    """How far the chosen hedges' maturities sit from the exiting notes' (days)."""
    bill = [
        abs((e.maturity - b).days) for e in inputs.events if (b := _maturity(inputs, e.bill, e.me))
    ]
    stay = [
        abs((e.maturity - s).days)
        for e in inputs.events
        if (s := _maturity(inputs, e.stayer, e.me))
    ]
    return {
        "bill_gap_days_median": float(np.median(bill)) if bill else math.nan,
        "bill_gap_days_max": float(np.max(bill)) if bill else math.nan,
        "stayer_gap_days_median": float(np.median(stay)) if stay else math.nan,
        "stayer_gap_days_max": float(np.max(stay)) if stay else math.nan,
    }


def _maturity(inputs: Inputs, cusip: str | None, me: date) -> date | None:
    if cusip is None:
        return None
    frame = inputs.market.cash_marks.get(cusip)
    if frame is None or me not in frame.index:
        return None
    return pd.Timestamp(frame.loc[me, "maturity"]).date()


# --------------------------------------------------------------------------------- outputs


def _figure_paths(summary: Mapping[str, Mapping[str, Any]], path: Path) -> None:
    fig = Figure(figsize=(8, 4.5))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    labels = {"stayer": "minus stayer (S1b)", "bill": "minus bill (H1b)", "zt": "minus ZT (H1)"}
    for name, label in labels.items():
        if name not in summary:
            continue
        s = summary[name]
        x = np.asarray(s["offsets"])
        m, e = np.asarray(s["mean_bp"]), np.asarray(s["se_bp"])
        ax.plot(x, m, marker="o", ms=3, label=f"exiting note {label}, n={s['events']}")
        ax.fill_between(x, m - 2 * e, m + 2 * e, alpha=0.15)
    ax.axhline(0, color="grey", lw=0.8)
    ax.axvline(0, color="grey", lw=0.8, ls="--")
    ax.set_xlabel("survey sessions from month end (ME = 0)")
    ax.set_ylabel("cumulative gross, yield bp per unit DV01")
    ax.set_title("IDXOUT-1: exiting note against hedges, ME-5..ME+10 (development 2018-2020)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)


def _figure_cumulative(runs: Mapping[str, CardRun], path: Path) -> None:
    fig = Figure(figsize=(8, 4.5))
    FigureCanvasAgg(fig)
    ax = fig.add_subplot()
    for card, run in runs.items():
        daily = run.base.daily["net_bp"]
        ax.plot(pd.DatetimeIndex(daily.index), daily.cumsum(), label=f"{card} net")
    ax.axhline(0, color="grey", lw=0.8)
    ax.set_ylabel("cumulative net, yield bp per USD 3k DV01")
    ax.set_title("IDXOUT-1 cards: cumulative daily net P&L (development 2018-2020)")
    ax.legend(fontsize=8)
    fig.tight_layout()
    fig.savefig(path, dpi=130)


def _clean(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_clean(v) for v in value]
    if isinstance(value, (np.floating, float)):
        return float(value) if math.isfinite(float(value)) else None
    if isinstance(value, (np.integer, np.bool_)):
        return value.item()
    if isinstance(value, date):
        return value.isoformat()
    return value


def _write_json(path: Path, payload: Mapping[str, Any]) -> None:
    path.write_text(json.dumps(_clean(dict(payload)), indent=2) + "\n", encoding="utf-8")


def trial_rows(
    candidate: str, metrics: Mapping[str, float], gate: Mapping[str, bool], code: str
) -> list[Row]:
    """Rows in the trials.jsonl format; finite values only."""
    units = {
        "trades": "count",
        "sessions": "count",
        "forced_exits": "count",
        "shifted_trades": "count",
        "missing_hedge_candidate": "count",
        "net_daily_t": "t",
        "gross_daily_t": "t",
        "usd_per_day_3k": "usd",
        "gross_over_round_trip": "ratio",
        "session_1_gross_share": "ratio",
        "hit_rate_net": "ratio",
    }
    n_obs = int(metrics["trades"])
    rows: list[Row] = []
    for name, value in metrics.items():
        if not math.isfinite(float(value)):
            continue
        rows.append(
            {
                "candidate_id": candidate,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": name,
                "value": float(value),
                "unit": units.get(name, "bp"),
                "n_obs": int(metrics["sessions"]) if "daily" in name else n_obs,
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": "daily over all development survey sessions"
                if "daily" in name
                else "per trade or count",
            }
        )
    for name, ok in gate.items():
        rows.append(
            {
                "candidate_id": candidate,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": f"gate_{name}",
                "value": float(ok),
                "unit": "pass=1",
                "n_obs": n_obs,
                "cost_id": COST_ID,
                "code": code,
                "status": "ok",
                "note": "batch 20 shared gate",
            }
        )
    return rows


def main() -> None:
    """Run the three registered cards and the diagnostics; write results and figures."""
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    inputs = load_inputs()
    market = inputs.market
    cards_ = {"H1": H1_ID, "H1b": H1B_ID, "S1b": S1B_ID}
    plans = {}
    pre: dict[str, Any] = {
        "rulings": list(RULINGS),
        "last_date_read": inputs.last_read,
        "events": len(inputs.events),
        "skipped_events": inputs.skipped_events,
        "ctd_dv01_unfilled_sessions": inputs.dv01_fallbacks,
        "hedge_distance": hedge_distance(inputs),
        "round_trips_before_returns": {},
    }
    for card in cards_:
        entries, _ = card_entries(inputs.events, card)
        plans[card] = cards.plan_entries(market, entries)
        pre["round_trips_before_returns"][card] = {
            **round_trips(plans[card]),
            "skipped": plans[card].skipped,
        }
    _write_json(OUT / "results.json", {**pre, "status": "rulings and round trips; no returns yet"})

    runs = {card: run_card(market, inputs.events, card) for card in cards_}
    results: dict[str, Any] = dict(pre)
    passed: dict[str, bool] = {}
    trials: list[Row] = []
    for card, run in runs.items():
        metrics, gate = gates(run)
        passed[card] = passes(metrics, gate)
        trades = _trade_table(run, inputs.events)
        results[card] = {
            "candidate_id": cards_[card],
            "metrics": metrics,
            "gates": gate,
            "underpowered": metrics["trades"] < MIN_TRADES,
            "passes_l0": passed[card],
            "gross_t_at_least_2": bool(
                metrics["gross_daily_t"] >= 2 and metrics["gross_daily_bp"] > 0
            ),
            "by_entry_year": by_group(
                trades, pd.DatetimeIndex(trades["entry"]).year.to_series(index=trades.index)
            ),
            "by_quarter_end": by_group(
                trades, trades["quarter_end"].map({True: "quarter_end", False: "other"})
            ),
            "concentration": concentration(run, inputs.events),
            "exposure": exposure(market, run),
            "skipped": run.plan.skipped,
            "delayed_skipped": run.delayed.plan.skipped,
        }
        trials.extend(trial_rows(cards_[card], metrics, gate, code))
    paths = path_summary(gross_paths(market, inputs.events))
    results["gross_path_me_minus5_to_plus10"] = paths
    results["size"] = size_diagnostic(inputs, runs)
    results["decision_branch"] = decision_branch(passed["H1"], passed["H1b"], passed["S1b"])
    results["status"] = "complete"
    _write_json(OUT / "results.json", results)
    (OUT / "trials.jsonl").write_text(
        "".join(json.dumps(row) + "\n" for row in trials), encoding="utf-8"
    )
    _figure_paths(paths, OUT / "fig1_exit_vs_hedges_path.png")
    _figure_cumulative(runs, OUT / "fig2_cumulative_net.png")


if __name__ == "__main__":
    main()
