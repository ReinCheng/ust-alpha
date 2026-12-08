"""L0 batch 20, cash cards E1-E4 (CUSIP forced flows): development screen by Claude.

Cards (binding pre-registration ``research/signals/L0/batch_2026-12-08_b20_flows.md``):
E1 IDXIN-1 (new issues into the month-end index rebalance), E2 IDXOUT-1 (notes leaving the
index at one year), E3 REOPEN-1 (after a reopening settles), E4 NEWISS-1 (the new on-the-run's
first weeks). Accounting, financing, 15:30 marks, the spike rule, settlement, the bracket hedge,
windows and costs come from ``ustalpha.cashrv``; the futures DV01 comes from the basis table's
CTD (``ustalpha.data.basis``) as the batch requires.

Run from the repository root (development window 2018-01-02..2020-12-31 only):

    USTALPHA_DATA_DIR=<data> uv run --locked python \
        research/signals/L0/claude/b20s/screen_b20s.py [--costs-only]

``--costs-only`` writes the event counts and round trips (no returns) to ``results.json``.
P&L unit: yield bp per USD 3k DV01 of the main cash position; USD = bp x 3,000.
"""

import argparse
import hashlib
import json
from bisect import bisect_left
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from datetime import date, timedelta
from math import isfinite, sqrt
from pathlib import Path
from typing import Any, Final

import numpy as np
import pandas as pd
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure

from ustalpha.cashrv import cards, financing, marks, pnl, windows
from ustalpha.cashrv.curve import HEDGE_CUTS, HEDGE_ROOTS, NOMINAL_TYPES
from ustalpha.data import basis, cash, stir_strip
from ustalpha.eval import desk_cost

OUT: Final = Path(__file__).resolve().parent
SAMPLE: Final = "development"
RUN_ID: Final = "claude-r0-20261208"
COST_ID: Final = "desk-v1"
DEV_START: Final = date(2018, 1, 2)
DEV_END: Final = date(2020, 12, 31)
YEARS: Final = (2018, 2019, 2020)
TENORS: Final = (2, 3, 5, 7, 10, 20, 30)
REOPEN_ORIGINAL: Final = ("10-Year", "20-Year", "30-Year")
SR3_TICK_BP: Final = 0.5
STRESS_FUNDING_BP: Final = 10.0
BP_TO_DAILY: Final = 1 / 3_600_000
USD_PER_BP: Final = desk_cost.DECISION_K * 1_000
MIN_TRADES: Final = 100
DECISION_HOUR: Final = 13

RULINGS: Final = (
    "R1 Data bounds: prices, futures marks, rates and the basis table are read for "
    "2018-01-02..2020-12-31 only; auction records only with auction_date <= 2020-12-31; the "
    "security master is not read (it lists later issues); the SR3 strip is read with trade dates "
    "before 2021-01-01.",
    "R2 Calendar: sessions are the FedInvest survey dates (checked against weekdays minus the "
    "bond-market holidays of cashrv.windows). ME = last session of a calendar month; ME-k and "
    "ME+k and every hold count sessions on that calendar.",
    "R3 'Has a FedInvest price on day d' = a positive buy_px for the CUSIP on d released by "
    "13:00 New York on d (decision-time data). Execution also needs the 18b spike-checked eod_px "
    "of the entry day; failing it, no trade (counted).",
    "R4 New issues (E1, E4): auctions with reopening False, not a cash-management bill, type note "
    "or bond, original term rounding to 2, 3, 5, 7, 10, 20 or 30 years; tenor = that rounded "
    "term. Auctions that reopen an older CUSIP at a shorter term (2019: two 2-year and two "
    "5-year auctions reopening 7-year notes) are not new issues (library on-the-run convention).",
    "R5 E1: issue date in month m and a price (R3) on ME-5 of m; buy at ME-5, exit ME (H1) or "
    "ME+3 (S1); bracket-hedged by remaining-maturity hedge bucket.",
    "R6 E2: a note or bond leaves in month m = the calendar month of (maturity - 1 year + 1 day), "
    "the month in which remaining maturity first drops below one year (same as a one-year minimum "
    "at the calendar month end). Universe: FedInvest MARKET BASED NOTE/BOND, fixed coupon, not "
    "callable, priced (R3) on the entry day. H1 buys at ME, exits ME+5, hedged with ZT alone at "
    "the CTD-DV01 ratio. S1 (diagnostic only) is a short from ME-5 to ME at general collateral "
    "with no specials charge, ZT-hedged, an upper bound. Tenor = original term of the CUSIP's "
    "first auction.",
    "R7 E3: reopening auctions of notes and bonds whose original term is 10, 20 or 30 years "
    "(this includes a 3-year-term reopening of an original 10-year CUSIP, if any; reopenings of "
    "original 5- or 7-year CUSIPs are excluded). H1 enters on the reopening issue date and holds "
    "10 sessions; S1 enters on the auction date and holds 5 sessions.",
    "R8 E4: entry at the first session on or after the issue date with a price (R3); exit at the "
    "earlier of entry+20 sessions (S1: +10) and the first full session on or after the auction "
    "date of the next new issue of the same tenor (it stops being on-the-run that day). Long only.",
    "R8b E4 and E3 events count only if the entry date lies in the development window; an E4 "
    "issue must be issued on or after 2018-01-02 and priced (R3) within its first five sessions "
    "from the issue date, else it is skipped (counted).",
    "R9 Entries only on full sessions (early closes skipped, counted); an exit due on an early "
    "close moves to the next full session; trades whose exit would fall after 2020-12-31 are not "
    "entered. Trades of one card may overlap; each is USD 3k DV01; no cap.",
    "R10 Hedge: the 18b two-future bracket by hedge bucket (single-future fallbacks logged). "
    "Futures DV01 = basis-table CTD futures DV01 of the contract held after the 15:30 mark (the "
    "next contract on roll sessions): the 11:30 survey snapshot of the entry day if released by "
    "13:00, else the previous session's 15:30 snapshot (released 13:00 on the entry day), else "
    "the synthetic CTD (counted). Price bp per yield bp = USD DV01 / contract face x 10,000.",
    "R11 Costs: desk-v1 per order at its own size and bucket (cash 3k at the nearest bucket; "
    "under 1.5 years the 2-year bucket, which nearest-bucket mapping already gives), futures legs "
    "at their share of 3k, rolls inside a hold at two orders. SR3 diagnostic: 0.5 bp per order "
    "(one 0.005 tick, conservative for the 0.0025-tick front).",
    "R12 Cost stress (gate 5, batch-20 wording): every order at twice desk-v1 and long cash "
    "funded at the overnight rate + 10 bp on every financed night (EFFR nights before 2018-04-02 "
    "included, conservative). The 18b half-spread stress is reported as a diagnostic.",
    "R13 Gates: net daily mean > 0 and t >= 2 with SE = max(iid, NW10, NW21) on all development "
    "sessions (flat days zero); net summed by calendar year positive in >= 2 of 2018-2020 and "
    "positive without 2020-03-01..2020-04-30; mean gross per trade >= 3 x mean round trip; the "
    "one-session-later trade list (same hedge) keeps a positive mean gross per trade and the mean "
    "session-1 gross is <= 50% of the mean gross per trade (fails if mean gross <= 0); stressed "
    "net daily mean > 0. Fewer than 100 trades: 'underpowered'.",
    "R14 Book track: EOM-1 reference = long the ZN front (and separately ZF, the admitted sleeve) "
    "at USD 3k DV01 from ME-3 to ME at the 15:30 marks with desk-v1 cost. |corr| = the largest of "
    "full-sample and joint-active-day (>= 20 days) daily net correlations over both contracts.",
    "R15 E1 size diagnostic: issue size = total accepted of the new issue; denominator = total "
    "accepted par of every nominal note and bond auction issued by ME with maturity >= ME + 1 "
    "year (a par proxy for index size; SOMA holdings are not removed).",
)


# ---------------------------------------------------------------- calendars and events


def month_end_positions(sessions: Sequence[date]) -> dict[tuple[int, int], int]:
    """Position of the last session of each (year, month) in an ascending session list."""
    if list(sessions) != sorted(set(sessions)):
        msg = "sessions must be unique and ascending"
        raise ValueError(msg)
    return {(day.year, day.month): i for i, day in enumerate(sessions)}


def session_at(sessions: Sequence[date], position: int) -> date | None:
    """Session at a position, or None outside the list."""
    return sessions[position] if 0 <= position < len(sessions) else None


def decision_quotes(prices: pd.DataFrame) -> frozenset[tuple[date, str]]:
    """(date, CUSIP) pairs with a positive buy_px released by 13:00 New York that day (R3)."""
    days = pd.DatetimeIndex(prices["date"]).date
    released = pd.DatetimeIndex(prices["buy_sell_available_at"]) <= windows.ny_clock(
        days, DECISION_HOUR
    )
    px = prices["buy_px"].to_numpy(dtype=float)
    ok = np.isfinite(px) & (px > 0) & np.asarray(released)
    return frozenset(zip(days[ok], prices["cusip"].to_numpy(dtype=str)[ok], strict=True))


def new_issues(auctions: pd.DataFrame) -> pd.DataFrame:
    """First issues of nominal coupons by tenor (R4), one row per CUSIP, by auction date."""
    tenor = auctions["term_years"].round()
    keep = (
        auctions["security_type"].isin(("note", "bond"))
        & ~auctions["reopening"].astype(bool)
        & ~auctions["cash_management_bill"].astype(bool)
        & tenor.isin(TENORS)
    )
    out = (
        auctions.loc[keep, ["cusip", "auction_date", "issue_date", "total_accepted_usd"]]
        .assign(tenor=tenor[keep].astype(int))
        .sort_values(["auction_date", "cusip"])
        .drop_duplicates("cusip")
        .reset_index(drop=True)
    )
    return out.assign(
        auction_date=pd.DatetimeIndex(out["auction_date"]).date,
        issue_date=pd.DatetimeIndex(out["issue_date"]).date,
    )


def index_entry_events(
    issues: pd.DataFrame, sessions: Sequence[date], quoted: frozenset[tuple[date, str]]
) -> pd.DataFrame:
    """E1 events: issue date in month m and a price on ME-5 of m (R5)."""
    ends = month_end_positions(sessions)
    rows = []
    for row in issues.itertuples(index=False):
        issue: date = row.issue_date
        pos = ends.get((issue.year, issue.month))
        if pos is None:
            continue
        entry = session_at(sessions, pos - 5)
        if entry is None or issue > entry or (entry, row.cusip) not in quoted:
            continue
        rows.append(
            {
                "cusip": row.cusip,
                "tenor": row.tenor,
                "month": f"{issue.year}-{issue.month:02d}",
                "entry": entry,
                "exit_h1": sessions[pos],
                "exit_s1": session_at(sessions, pos + 3),
                "issue_usd": float(row.total_accepted_usd),
            }
        )
    cols = ["cusip", "tenor", "month", "entry", "exit_h1", "exit_s1", "issue_usd"]
    return pd.DataFrame(rows, columns=cols)


def index_exit_month(maturity: date) -> tuple[int, int]:
    """Calendar month in which remaining maturity first drops below one year (R6)."""
    first_below = (pd.Timestamp(maturity) - pd.DateOffset(years=1) + pd.Timedelta(days=1)).date()
    return first_below.year, first_below.month


def index_exit_events(
    nominal: pd.DataFrame, sessions: Sequence[date], quoted: frozenset[tuple[date, str]]
) -> pd.DataFrame:
    """E2 events: H1 ME -> ME+5 and S1 ME-5 -> ME for each note leaving in month m (R6)."""
    ends = month_end_positions(sessions)
    rows = []
    for row in nominal.itertuples(index=False):
        pos = ends.get(index_exit_month(row.maturity))
        if pos is None:
            continue
        me, pre, post = sessions[pos], session_at(sessions, pos - 5), session_at(sessions, pos + 5)
        rows.append(
            {
                "cusip": row.cusip,
                "tenor": row.tenor,
                "maturity": row.maturity,
                "month": f"{me.year}-{me.month:02d}",
                "entry_h1": me if (me, row.cusip) in quoted else None,
                "exit_h1": post,
                "entry_s1": pre if pre is not None and (pre, row.cusip) in quoted else None,
                "exit_s1": me,
            }
        )
    return pd.DataFrame(rows)


def reopening_events(auctions: pd.DataFrame) -> pd.DataFrame:
    """E3 events: reopenings of original 10-, 20- and 30-year notes and bonds (R7)."""
    keep = (
        auctions["reopening"].astype(bool)
        & auctions["security_type"].isin(("note", "bond"))
        & auctions["original_security_term"].isin(REOPEN_ORIGINAL)
    )
    out = auctions.loc[keep, ["cusip", "auction_date", "issue_date", "security_term"]].assign(
        tenor=auctions.loc[keep, "term_years"].round().astype(int),
        auction_date=pd.DatetimeIndex(auctions.loc[keep, "auction_date"]).date,
        issue_date=pd.DatetimeIndex(auctions.loc[keep, "issue_date"]).date,
    )
    return out.sort_values(["auction_date", "cusip"]).reset_index(drop=True)


def new_issue_events(
    issues: pd.DataFrame, sessions: Sequence[date], quoted: frozenset[tuple[date, str]]
) -> pd.DataFrame:
    """E4 events: first priced session of each new issue and the next same-tenor auction (R8)."""
    rows = []
    for tenor, group in issues.groupby("tenor", sort=True):
        ordered = group.sort_values("auction_date")
        upcoming = [*ordered["auction_date"].iloc[1:], None]
        for row, nxt in zip(ordered.itertuples(index=False), upcoming, strict=True):
            if not sessions or row.issue_date < sessions[0]:
                continue
            start = bisect_left(sessions, row.issue_date)
            first = next(
                (day for day in sessions[start : start + 5] if (day, row.cusip) in quoted), None
            )
            if first is None:
                continue
            rows.append(
                {"cusip": row.cusip, "tenor": int(tenor), "entry": first, "next_auction": nxt}
            )
    if not rows:
        return pd.DataFrame(columns=["cusip", "tenor", "entry", "next_auction"])
    return pd.DataFrame(rows).sort_values(["entry", "cusip"]).reset_index(drop=True)


def capped_due(
    sessions: Sequence[date], entry: date, hold: int, next_auction: date | None
) -> date | None:
    """Exit after ``hold`` sessions or at the next new issue's auction session if sooner (R8)."""
    pos = sessions.index(entry)
    due = session_at(sessions, pos + hold)
    if due is None:
        return None
    if next_auction is not None:
        stop = next((day for day in sessions if day >= next_auction), None)
        if stop is not None and stop < due:
            return stop
    return due


def hedge_root(maturity_years: float) -> str:
    """Hedge bucket future of a remaining maturity in years (18b map)."""
    return HEDGE_ROOTS[int(np.searchsorted(HEDGE_CUTS, maturity_years, side="right"))]


# ---------------------------------------------------------------- futures DV01 from the basis


def read_basis_dv01() -> pd.DataFrame:
    """Contract-level CTD futures DV01 (USD per contract) for 2018-2020 sessions only (R1)."""
    cols = ["session_date", "root", "symbol", "snapshot", "futures_dv01_usd", "available_at"]
    frames = [
        pd.read_parquet(
            basis.BASIS_PATH / f"year={year}" / "part.parquet",
            columns=cols,
            filters=[("session_date", "<=", pd.Timestamp(DEV_END))],
        )
        for year in YEARS
    ]
    table = pd.concat(frames, ignore_index=True).dropna(subset=["futures_dv01_usd"])
    keys = ["session_date", "symbol", "snapshot"]
    unique = table.drop_duplicates([*keys, "futures_dv01_usd", "available_at"])
    if unique.duplicated(keys).any():
        msg = "basis futures DV01 is not unique per session, contract and snapshot"
        raise ValueError(msg)
    return unique.assign(session_date=pd.DatetimeIndex(unique["session_date"]).date)


def ctd_dv01_bp(frame: pd.DataFrame, table: pd.DataFrame, root: str) -> tuple[pd.Series, pd.Series]:
    """Causal CTD DV01 in price bp per yield bp for the contract held after each 15:30 mark (R10).

    Args:
        frame: One root's cashrv 15:30 marks indexed by session date (``symbol``, ``roll_out``,
            ``next_symbol``, ``dv01_bp`` synthetic).
        table: Basis rows (``session_date``, ``symbol``, ``snapshot``, ``futures_dv01_usd``,
            ``available_at`` UTC).
        root: CME root, for the contract face.

    Returns:
        DV01 in price bp per yield bp per 100 face and the source label per session; a value at
        session d uses only basis rows released by 13:00 New York on d.
    """
    days = list(frame.index)
    held = np.where(frame["roll_out"], frame["next_symbol"], frame["symbol"]).astype(str)
    cutoff = windows.ny_clock(days, DECISION_HOUR)
    key = pd.DataFrame(
        {"session_date": days, "symbol": held, "prev": [None, *days[:-1]], "cutoff": cutoff}
    )
    survey = table.loc[table["snapshot"].eq("survey")]
    eod = table.loc[table["snapshot"].eq("eod")].rename(columns={"session_date": "prev"})
    cols = ["futures_dv01_usd", "available_at"]
    same = key.merge(
        survey[["session_date", "symbol", *cols]], on=["session_date", "symbol"], how="left"
    )
    prior = key.merge(eod[["prev", "symbol", *cols]], on=["prev", "symbol"], how="left")
    use_same = same["available_at"].le(same["cutoff"]) & same["futures_dv01_usd"].gt(0)
    use_prior = prior["available_at"].le(prior["cutoff"]) & prior["futures_dv01_usd"].gt(0)
    usd = np.where(
        use_same, same["futures_dv01_usd"], np.where(use_prior, prior["futures_dv01_usd"], np.nan)
    )
    value = usd / basis.CONTRACT_FACE_USD[root] * 10_000
    synthetic = frame["dv01_bp"].to_numpy(dtype=float)
    out = np.where(np.isfinite(value), value, synthetic)
    source = np.where(use_same, "survey", np.where(use_prior, "prior_eod", "synthetic"))
    return (
        pd.Series(out, index=frame.index, name="dv01_bp"),
        pd.Series(source, index=frame.index, name="source"),
    )


# ---------------------------------------------------------------- market and planning


@dataclass(frozen=True, slots=True, kw_only=True)
class Inputs:
    """Development market plus the event inputs read at decision time."""

    market: pnl.Market
    prices: pd.DataFrame
    auctions: pd.DataFrame
    quoted: frozenset[tuple[date, str]]
    dv01_sources: dict[str, dict[str, int]]
    last_read: dict[str, str]
    calendar_mismatch: list[str]


def read_auctions() -> pd.DataFrame:
    """Every auction record dated on or before the development end (R1)."""
    cols = [
        "cusip",
        "auction_date",
        "issue_date",
        "security_type",
        "security_term",
        "original_security_term",
        "reopening",
        "cash_management_bill",
        "term_years",
        "maturity",
        "total_accepted_usd",
    ]
    frame = pd.read_parquet(
        cash.SECURITIES_DIR / "auctions.parquet",
        columns=cols,
        filters=[("auction_date", "<=", pd.Timestamp(DEV_END))],
    )
    if pd.Timestamp(frame["auction_date"].max()).date() > DEV_END:
        msg = "auction reader returned a record after the development end"
        raise ValueError(msg)
    return frame


def load_inputs() -> Inputs:
    """Read every development input once, with the CTD futures DV01 swapped in (R10)."""
    prices = windows.read_cash_prices(sample=SAMPLE)
    auctions = read_auctions()
    holidays = windows.development_holidays()
    futures = marks.read_futures_marks(sample=SAMPLE)
    table = read_basis_dv01()
    swapped: dict[str, pd.DataFrame] = {}
    sources: dict[str, dict[str, int]] = {}
    for root, frame in futures.items():
        dv01, source = ctd_dv01_bp(frame, table.loc[table["root"].eq(root)], root)
        swapped[root] = frame.assign(dv01_bp=dv01)
        sources[root] = {str(k): int(v) for k, v in source.value_counts().items()}
    rates = financing.read_rates(sample=SAMPLE)
    market = pnl.prepare_market(
        prices,
        swapped,
        rates,
        pnl.OrderCosts(models=desk_cost.load()),
        holidays,
        early=windows.EARLY_CLOSES,
        sample=SAMPLE,
    )
    business = pd.bdate_range(DEV_START, DEV_END).date
    expected = {day for day in business if day not in holidays}
    mismatch = sorted(expected.symmetric_difference(market.sessions))
    last_read = {
        "fedinvest_prices": str(pd.Timestamp(prices["date"].max()).date()),
        "futures_marks": str(max(max(frame.index) for frame in futures.values())),
        "basis_table": str(max(table["session_date"])),
        "funding_rates": str(pd.Timestamp(rates["date"].max()).date()),
        "auctions_auction_date": str(pd.Timestamp(auctions["auction_date"].max()).date()),
    }
    return Inputs(
        market=market,
        prices=prices,
        auctions=auctions,
        quoted=decision_quotes(prices),
        dv01_sources=sources,
        last_read=last_read,
        calendar_mismatch=[str(day) for day in mismatch],
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """One card instruction with the metadata used for breakdowns."""

    entry: pnl.Entry
    tenor: int
    label: str


def maturity_of(market: pnl.Market, cusip: str, day: date) -> float:
    """Remaining years of a CUSIP on a day from its cash marks (NaN if unpriced)."""
    rows = market.cash_marks.get(cusip)
    if rows is None or day not in rows.index:
        return float("nan")
    return float(rows.loc[day, "maturity_years"])


def make_order(
    market: pnl.Market,
    cusip: str,
    entry: date | None,
    due: date | None,
    *,
    tenor: int,
    label: str,
    side: int = 1,
    root: str | None = None,
    style: str = "future_bracket",
    skipped: Counter[str],
) -> Order | None:
    """Build an Entry when the entry is a full session with an in-window exit (R9)."""
    if entry is None:
        skipped["event outside the window or unpriced"] += 1
        return None
    if due is None or due > DEV_END:
        skipped["no in-window exit"] += 1
        return None
    if entry not in market.full_sessions:
        skipped["entry on an early close or missing session"] += 1
        return None
    if entry >= due:
        skipped["exit not after entry"] += 1
        return None
    years = maturity_of(market, cusip, entry)
    if not isfinite(years):
        skipped["no cash mark on entry day"] += 1
        return None
    return Order(
        entry=pnl.Entry(
            cusip=cusip,
            entry_day=entry,
            due=due,
            root=root or hedge_root(years),
            style=style,
            side=side,
        ),
        tenor=tenor,
        label=label,
    )


@dataclass(frozen=True, slots=True, kw_only=True)
class CardPlan:
    """Priced orders with their metadata and skip counts."""

    plan: cards.Plan
    meta: tuple[Order, ...]


def price_orders(market: pnl.Market, orders: Iterable[Order], skipped: Counter[str]) -> CardPlan:
    """Price orders with the cashrv engine, counting refusals instead of raising."""
    priced: list[cards.PricedTrade] = []
    meta: list[Order] = []
    for order in orders:
        try:
            trade = pnl.prepare_trade(market, order.entry)
            charges = pnl.trade_costs(market, trade, pnl.trade_sessions(market, trade))
        except (pnl.UnpricedTradeError, pnl.SizeOutsideFitError) as exc:
            skipped[str(exc)] += 1
            continue
        priced.append(cards.PricedTrade(trade=trade, charges=charges))
        meta.append(order)
    return CardPlan(plan=cards.Plan(orders=tuple(priced), skipped=dict(skipped)), meta=tuple(meta))


def nominal_universe(prices: pd.DataFrame, auctions: pd.DataFrame) -> pd.DataFrame:
    """FedInvest fixed-coupon, non-callable nominal notes and bonds with their tenor (R6)."""
    nominal = prices.loc[
        prices["type_raw"].isin(NOMINAL_TYPES)
        & prices["call_date"].isna()
        & np.isfinite(prices["coupon_pct"]),
        ["cusip", "maturity"],
    ].drop_duplicates("cusip")
    first = (
        auctions.sort_values("auction_date")
        .drop_duplicates("cusip")
        .set_index("cusip")["term_years"]
        .round()
    )
    tenor = first.reindex(nominal["cusip"]).fillna(0).astype(int).to_numpy()
    return nominal.assign(maturity=pd.DatetimeIndex(nominal["maturity"]).date, tenor=tenor)


def build_plans(inputs: Inputs) -> dict[str, tuple[CardPlan, Counter[str]]]:
    """All card variants priced before any return is computed."""
    market, sessions = inputs.market, list(inputs.market.sessions)
    issues = new_issues(inputs.auctions)
    plans: dict[str, tuple[CardPlan, Counter[str]]] = {}

    def run(
        cid: str, specs: Iterable[tuple[str, date | None, date | None, int, dict[str, Any]]]
    ) -> None:
        skipped: Counter[str] = Counter()
        orders = [
            order
            for cusip, entry, due, tenor, extra in specs
            if (
                order := make_order(
                    market, cusip, entry, due, tenor=tenor, label=cid, skipped=skipped, **extra
                )
            )
            is not None
        ]
        plans[cid] = (price_orders(market, orders, skipped), skipped)

    e1 = index_entry_events(issues, sessions, inputs.quoted)
    run("IDXIN-1/H1/me5", ((r.cusip, r.entry, r.exit_h1, r.tenor, {}) for r in e1.itertuples()))
    run("IDXIN-1/S1/me3post", ((r.cusip, r.entry, r.exit_s1, r.tenor, {}) for r in e1.itertuples()))

    e2 = index_exit_events(
        nominal_universe(inputs.prices, inputs.auctions), sessions, inputs.quoted
    )
    single = {"root": "ZT", "style": "future_single"}
    run(
        "IDXOUT-1/H1/post5",
        ((r.cusip, r.entry_h1, r.exit_h1, r.tenor, single) for r in e2.itertuples()),
    )
    run(
        "IDXOUT-1/S1/pre5short",
        ((r.cusip, r.entry_s1, r.exit_s1, r.tenor, single | {"side": -1}) for r in e2.itertuples()),
    )

    e3 = reopening_events(inputs.auctions)
    e3 = e3.loc[
        [max(a, b) >= DEV_START for a, b in zip(e3["auction_date"], e3["issue_date"], strict=True)]
    ]
    pos = {day: i for i, day in enumerate(sessions)}

    def after(day: date, hold: int) -> date | None:
        return session_at(sessions, pos[day] + hold) if day in pos else None

    def inside(day: date) -> date | None:
        return day if day in pos else None

    run(
        "REOPEN-1/H1/settle10",
        (
            (r.cusip, inside(r.issue_date), after(r.issue_date, 10), r.tenor, {})
            for r in e3.itertuples()
        ),
    )
    run(
        "REOPEN-1/S1/auction5",
        (
            (r.cusip, inside(r.auction_date), after(r.auction_date, 5), r.tenor, {})
            for r in e3.itertuples()
        ),
    )

    e4 = new_issue_events(issues, sessions, inputs.quoted)
    for cid, hold in (("NEWISS-1/H1/first20", 20), ("NEWISS-1/S1/first10", 10)):
        run(
            cid,
            (
                (r.cusip, r.entry, capped_due(sessions, r.entry, hold, r.next_auction), r.tenor, {})
                for r in e4.itertuples()
            ),
        )
    return plans


def round_trips(market: pnl.Market, card: CardPlan) -> dict[str, Any]:
    """Mean round trip per trade (entry, exit and interior roll orders) by cash bucket."""
    if not card.plan.orders:
        return {"trades": 0}
    costs = np.asarray([o.charges.order.sum() + o.charges.roll.sum() for o in card.plan.orders])
    buckets = np.asarray(
        [
            int(market.cash_marks[o.trade.entry.cusip].loc[o.trade.entry.entry_day, "cash_bucket"])
            for o in card.plan.orders
        ]
    )
    fallbacks = Counter(
        o.trade.fallback or "bracket or registered single" for o in card.plan.orders
    )
    return {
        "trades": len(costs),
        "round_trip_bp": float(costs.mean()),
        "by_bucket": {
            str(b): {
                "trades": int((buckets == b).sum()),
                "round_trip_bp": float(costs[buckets == b].mean()),
            }
            for b in sorted(set(buckets.tolist()))
        },
        "hedge": dict(fallbacks),
    }


# ---------------------------------------------------------------- statistics and gates


def stress_market(market: pnl.Market) -> pnl.Market:
    """Market whose funding stress adds the spread on every financed night (R12)."""
    settle = market.settlement.to_numpy(dtype="datetime64[D]")
    nights = np.r_[0, np.diff(settle).astype(int)]
    fractions = market.financing.fractions.assign(sofr_per_bp_fraction=nights * BP_TO_DAILY)
    return replace(market, financing=replace(market.financing, fractions=fractions))


def session_one_share(sim: cards.Simulation) -> tuple[float, float]:
    """Mean session-1 gross per trade and its share of the mean gross per trade (R13)."""
    if not sim.fills:
        return float("nan"), float("nan")
    first = float(np.mean([float(f.daily["gross_bp"].iloc[1]) for f in sim.fills]))
    gross = float(sim.trades["gross_bp"].mean())
    return first, first / gross if gross > 0 else float("nan")


def year_sums(daily: pd.Series) -> dict[int, float]:
    """Calendar-year sums of a daily series indexed by date."""
    idx = pd.DatetimeIndex(daily.index)
    return {year: float(daily.to_numpy()[idx.year == year].sum()) for year in YEARS}


def ex_spring(daily: pd.Series) -> float:
    """Sum of a daily series without 2020-03-01..2020-04-30."""
    idx = pd.DatetimeIndex(daily.index)
    spring = (idx >= pd.Timestamp(2020, 3, 1)) & (idx <= pd.Timestamp(2020, 4, 30))
    return float(daily.to_numpy()[~spring].sum())


def correlations(card: pd.Series, refs: Mapping[str, pd.Series]) -> dict[str, float]:
    """Full-sample and joint-active-day correlations with each EOM-1 reference (R14)."""
    out: dict[str, float] = {}
    for name, ref in refs.items():
        a, b = card.reindex(ref.index).fillna(0.0), ref
        out[f"{name}_full"] = float(np.corrcoef(a, b)[0, 1]) if a.std() > 0 else float("nan")
        joint = a.ne(0) & b.ne(0)
        if joint.sum() >= 20:
            out[f"{name}_joint"] = float(np.corrcoef(a[joint], b[joint])[0, 1])
            out[f"{name}_joint_days"] = int(joint.sum())
    return out


def eom1_reference(market: pnl.Market, root: str) -> pd.Series:
    """EOM-1 replica: long ``root`` front 3k DV01, ME-3 to ME at 15:30 marks, desk-v1 net (R14)."""
    sessions = list(market.sessions)
    source = market.futures_marks[root]
    full = [day for day in market.full_sessions if day in source.index]
    daily = pd.Series(0.0, index=pd.Index(sessions))
    cost = market.costs.per_order_bp(root, 1.0)
    for pos in month_end_positions(sessions).values():
        entry = session_at(sessions, pos - 3)
        if entry is None or entry not in full:
            continue
        exits = [day for day in full if day >= sessions[pos]]
        if not exits:
            continue
        days = market.settlement.loc[entry : exits[0]].index
        try:
            path = pnl.futures_path(source, days)
        except pnl.UnpricedTradeError:
            continue
        path[0] -= cost
        path[-1] -= cost
        daily.loc[days] += path
    return daily


def gates(
    base: cards.Simulation, delayed: cards.Simulation, stress_daily: pd.Series
) -> tuple[dict[str, Any], dict[str, bool]]:
    """Batch-20 development gates and their numbers (R13)."""
    daily, trades = base.daily, base.trades
    n = len(trades)
    info = cards.se_floor(daily["net_bp"])
    years = year_sums(daily["net_bp"])
    ex = ex_spring(daily["net_bp"])
    gross = float(trades["gross_bp"].mean()) if n else float("nan")
    cost = float(trades["cost_bp"].mean()) if n else float("nan")
    delay = float(delayed.trades["gross_bp"].mean()) if len(delayed.trades) else float("nan")
    first, share = session_one_share(base)
    stressed = float(stress_daily.mean())
    passed = {
        "t": bool(info.mean_bp > 0 and info.t >= 2.0),
        "regime": bool(sum(v > 0 for v in years.values()) >= 2 and ex > 0),
        "gross_3x": bool(n > 0 and gross >= 3 * cost),
        "delay_session_one": bool(delay > 0 and isfinite(share) and share <= 0.5),
        "cost_stress": bool(stressed > 0),
    }
    metrics: dict[str, Any] = {
        "trades": n,
        "underpowered": n < MIN_TRADES,
        "gross_bp_per_trade": gross,
        "round_trip_bp_per_trade": cost,
        "net_bp_per_trade": float(trades["net_bp"].mean()) if n else float("nan"),
        "gross_over_round_trip": gross / cost if cost > 0 else float("nan"),
        "net_daily_bp": info.mean_bp,
        "usd_per_day": info.mean_bp * USD_PER_BP,
        "net_daily_t": info.t,
        "se_iid_bp": info.iid_se_bp,
        "se_nw10_bp": info.nw10_se_bp,
        "se_nw21_bp": info.nw21_se_bp,
        "gross_daily_t": cards.se_floor(daily["gross_bp"]).t,
        "annual_sharpe": info.mean_bp
        / (float(daily["net_bp"].std(ddof=1)) or float("nan"))
        * sqrt(252),
        "net_sum_by_year_bp": {str(k): v for k, v in years.items()},
        "net_sum_ex_mar_apr_2020_bp": ex,
        "delayed_trades": len(delayed.trades),
        "delayed_gross_bp_per_trade": delay,
        "session1_gross_bp_per_trade": first,
        "session1_share": share,
        "stress_net_daily_bp": stressed,
        "hit_rate": float((trades["net_bp"] > 0).mean()) if n else float("nan"),
    }
    return metrics, passed


def breakdown(base: cards.Simulation, meta: Sequence[Order]) -> dict[str, Any]:
    """Per-trade gross and net by entry year and by tenor."""
    if not base.fills:
        return {}
    frame = base.trades.assign(
        year=[f.trade.entry.entry_day.year for f in base.fills], tenor=[o.tenor for o in meta]
    )

    def table(key: str) -> dict[str, dict[str, float]]:
        grouped = frame.groupby(key)
        return {
            str(k): {
                "trades": len(g),
                "gross_bp": float(g["gross_bp"].mean()),
                "net_bp": float(g["net_bp"].mean()),
            }
            for k, g in grouped
        }

    return {"by_year": table("year"), "by_tenor": table("tenor")}


# ---------------------------------------------------------------- diagnostics


def issue_size_ratio(
    auctions: pd.DataFrame, events: pd.DataFrame, sessions: Sequence[date]
) -> pd.Series:
    """E1 issue size over the outstanding nominal par with a year or more left at ME (R15)."""
    nominal = auctions.loc[auctions["security_type"].isin(("note", "bond"))]
    issued = pd.DatetimeIndex(nominal["issue_date"])
    matures = pd.DatetimeIndex(nominal["maturity"])
    par = nominal["total_accepted_usd"].to_numpy(dtype=float)
    ends = month_end_positions(sessions)
    ratios = []
    for row in events.itertuples(index=False):
        year, month = (int(x) for x in row.month.split("-"))
        me = pd.Timestamp(sessions[ends[(year, month)]])
        live = (issued <= me) & (matures >= me + pd.DateOffset(years=1))
        ratios.append(row.issue_usd / float(np.nansum(par[live])))
    return pd.Series(ratios, index=events.index, dtype=float)


def sr3_diagnostic(
    market: pnl.Market, base: cards.Simulation, meta: Sequence[Order]
) -> dict[str, Any]:
    """E2 H1 with the bond hedged by the SR3 forward strip over its remaining life."""
    strip = stir_strip.read_stir_strip("SR3", DEV_START, DEV_END + timedelta(days=1))
    strip = strip.loc[strip["family"].eq("quarterly")]
    rate_bp = strip.pivot_table(
        index="trade_date", columns="contract_key", values="settle_px", aggfunc="first"
    ).sort_index()
    rate_bp = (100 - rate_bp) * 100
    first_strip = min(rate_bp.index)
    cash_cost = 2 * market.costs.per_order_bp("UST2YR", 1.0)
    rows = []
    for fill, order in zip(base.fills, meta, strict=True):
        days = fill.daily.index
        entry = order.entry.entry_day
        if entry < first_strip:
            continue
        mark = market.cash_marks[order.entry.cusip].loc[entry]
        settle = pd.Timestamp(market.settlement.loc[entry]).date()
        maturity = pd.Timestamp(mark["maturity"]).date()
        live = strip.loc[strip["trade_date"].eq(entry) & strip["reference_start"].gt(entry)]
        overlap = np.asarray(
            [
                max(0, (min(r.reference_end, maturity) - max(r.reference_start, settle)).days)
                for r in live.itertuples()
            ],
            dtype=float,
        )
        if overlap.sum() <= 0:
            continue
        weights = pd.Series(overlap / overlap.sum(), index=live["contract_key"].to_numpy())
        weights = weights[weights > 0]
        path = rate_bp.reindex(columns=weights.index).reindex(list(days)).ffill()
        if path.iloc[[0, -1]].isna().any().any():
            continue
        hedge = path.diff().fillna(0.0).to_numpy() @ weights.to_numpy()
        gross = float(fill.daily["cash_bp"].sum() + hedge.sum())
        rows.append(
            {
                "entry": entry,
                "gross": gross,
                "net": gross - cash_cost - 2 * SR3_TICK_BP,
                "zt_gross": float(fill.daily["gross_bp"].sum()),
            }
        )
    if not rows:
        return {"trades": 0}
    frame = pd.DataFrame(rows)
    return {
        "trades": len(frame),
        "first_entry": str(frame["entry"].min()),
        "gross_bp_per_trade": float(frame["gross"].mean()),
        "net_bp_per_trade": float(frame["net"].mean()),
        "zt_hedged_gross_same_trades_bp": float(frame["zt_gross"].mean()),
        "net_trade_t": float(frame["net"].mean() / (frame["net"].std(ddof=1) / sqrt(len(frame)))),
        "last_strip_date": str(max(rate_bp.index)),
    }


def placebo_specs(
    market: pnl.Market, nominal: pd.DataFrame, quoted: frozenset[tuple[date, str]]
) -> list[tuple[str, date | None, date | None, int, dict[str, Any]]]:
    """Unregistered E2 placebo: notes with 1.25-2.0 years left at ME, long ME -> ME+5, ZT hedge."""
    sessions = list(market.sessions)
    specs: list[tuple[str, date | None, date | None, int, dict[str, Any]]] = []
    for pos in month_end_positions(sessions).values():
        me, post = sessions[pos], session_at(sessions, pos + 5)
        for row in nominal.itertuples(index=False):
            years = maturity_of(market, row.cusip, me)
            if 1.25 <= years < 2.0 and (me, row.cusip) in quoted:
                specs.append(
                    (row.cusip, me, post, row.tenor, {"root": "ZT", "style": "future_single"})
                )
    return specs


def decomposition(sim: cards.Simulation) -> dict[str, float]:
    """Mean cash-leg and hedge-leg gross per trade, yield bp per unit DV01."""
    if sim.trades.empty:
        return {}
    return {
        "cash_leg_bp_per_trade": float(sim.trades["cash_bp"].mean()),
        "hedge_leg_bp_per_trade": float(sim.trades["hedge_bp"].mean()),
        "gross_bp_per_trade": float(sim.trades["gross_bp"].mean()),
    }


# ---------------------------------------------------------------- output


@dataclass(slots=True, kw_only=True)
class Recorder:
    """Trial rows in the L0 ledger format."""

    code: str
    rows: list[dict[str, Any]]

    def add(
        self, cid: str, metric: str, value: float, *, unit: str, n_obs: int, note: str = ""
    ) -> None:
        """Append a finite metric."""
        if isinstance(value, bool):
            value = float(value)
        if value is None or not isfinite(float(value)):
            return
        self.rows.append(
            {
                "candidate_id": cid,
                "run_id": RUN_ID,
                "sample": SAMPLE,
                "metric": metric,
                "value": float(value),
                "unit": unit,
                "n_obs": int(n_obs),
                "cost_id": COST_ID,
                "code": self.code,
                "status": "ok",
                "note": note or "batch 20 development screen 2018-01-02..2020-12-31",
            }
        )


def clean(value: Any) -> Any:
    """JSON-safe copy: non-finite floats become null."""
    if isinstance(value, dict):
        return {str(k): clean(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [clean(v) for v in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not isfinite(value):
        return None
    return value


def figures(sims: Mapping[str, cards.Simulation]) -> None:
    """Two aggregate figures: cumulative net USD and mean gross path after entry (H1 only)."""
    fig = Figure(figsize=(9, 4.5))
    ax = fig.add_subplot()
    for cid, sim in sims.items():
        ax.plot(
            pd.DatetimeIndex(sim.daily.index), sim.daily["net_bp"].cumsum() * USD_PER_BP, label=cid
        )
    ax.axhline(0, color="grey", lw=0.8)
    ax.set(
        title="Batch 20 E1-E4 H1: cumulative net P&L, development 2018-2020",
        xlabel="date",
        ylabel="cumulative USD (each trade USD 3k DV01)",
    )
    ax.legend(fontsize=8)
    FigureCanvasAgg(fig).print_png(OUT / "fig1_cumulative_net.png")
    fig = Figure(figsize=(9, 4.5))
    ax = fig.add_subplot()
    for cid, sim in sims.items():
        paths = [f.daily["gross_bp"].cumsum().to_numpy() for f in sim.fills]
        if not paths:
            continue
        width = max(len(p) for p in paths)
        padded = np.vstack([np.r_[p, np.full(width - len(p), p[-1])] for p in paths])
        ax.plot(range(width), padded.mean(axis=0), marker="o", ms=3, label=cid)
    ax.axhline(0, color="grey", lw=0.8)
    ax.set(
        title="Mean cumulative gross by session after entry (H1, hedged)",
        xlabel="sessions after entry",
        ylabel="yield bp per unit DV01",
    )
    ax.legend(fontsize=8)
    FigureCanvasAgg(fig).print_png(OUT / "fig2_gross_path.png")


H1: Final = ("IDXIN-1/H1/me5", "IDXOUT-1/H1/post5", "REOPEN-1/H1/settle10", "NEWISS-1/H1/first20")


def score_cards(
    market: pnl.Market, plans: Mapping[str, tuple[CardPlan, Counter[str]]], rec: Recorder
) -> tuple[dict[str, Any], dict[str, cards.Simulation]]:
    """Simulate every card variant, apply the gates and record trials."""
    stressed = stress_market(market)
    refs = {root: eom1_reference(market, root) for root in ("ZN", "ZF")}
    cards_out: dict[str, Any] = {
        "_eom1_reference_usd_per_day": {
            root: cards.se_floor(series).mean_bp * USD_PER_BP for root, series in refs.items()
        }
    }
    sims: dict[str, cards.Simulation] = {}
    for cid, (card, _) in plans.items():
        base = cards.simulate(market, card.plan)
        delayed = cards.simulate(market, cards.delayed_plan(market, card.plan))
        stress = cards.simulate(stressed, card.plan, pnl.Carry(add_sofr_bp=STRESS_FUNDING_BP))
        metrics, passed = gates(
            base, delayed, stress.daily["gross_bp"] - 2 * stress.daily["cost_bp"]
        )
        corr = correlations(base.daily["net_bp"], refs)
        max_corr = max((abs(v) for k, v in corr.items() if not k.endswith("_days")), default=0.0)
        fails = [k for k, v in passed.items() if not v]
        book = fails == ["t"] and metrics["net_daily_t"] >= 1.0 and max_corr < 0.3
        half_spread = base.daily["stress_net_bp"]
        entry = {
            "metrics": metrics,
            "gates": passed,
            "gates_failed": fails,
            "l0_pass": not fails and not metrics["underpowered"],
            "book_track_flag": bool(book),
            "eom1_correlation": corr,
            "eom1_max_abs_corr": max_corr,
            "stress_18b_half_spread_net_daily_bp": float(half_spread.mean()),
            "stress_18b_unpriced_days": int(half_spread.isna().sum()),
            **breakdown(base, card.meta),
        }
        cards_out[cid] = entry
        if cid in H1:
            sims[cid] = base
        record_card(rec, cid, entry, len(base.daily))
    return cards_out, sims


def record_card(rec: Recorder, cid: str, entry: Mapping[str, Any], sessions_n: int) -> None:
    """Trial rows of one card variant."""
    metrics = entry["metrics"]
    n = metrics["trades"]
    for key, unit, n_obs in (
        ("trades", "count", n),
        ("gross_bp_per_trade", "bp", n),
        ("round_trip_bp_per_trade", "bp", n),
        ("net_bp_per_trade", "bp", n),
        ("net_daily_bp", "bp", sessions_n),
        ("usd_per_day", "usd", sessions_n),
        ("net_daily_t", "t", sessions_n),
        ("gross_daily_t", "t", sessions_n),
        ("annual_sharpe", "ratio", sessions_n),
        ("session1_share", "ratio", n),
        ("delayed_gross_bp_per_trade", "bp", metrics["delayed_trades"]),
        ("stress_net_daily_bp", "bp", sessions_n),
        ("net_sum_ex_mar_apr_2020_bp", "bp", sessions_n),
    ):
        rec.add(cid, key, metrics[key], unit=unit, n_obs=n_obs)
    for year, value in metrics["net_sum_by_year_bp"].items():
        rec.add(cid, f"net_sum_{year}_bp", value, unit="bp", n_obs=sessions_n)
    for gate, ok in entry["gates"].items():
        rec.add(cid, f"gate_{gate}", float(ok), unit="bool", n_obs=n)
    rec.add(cid, "eom1_max_abs_corr", entry["eom1_max_abs_corr"], unit="corr", n_obs=sessions_n)
    rec.add(cid, "book_track_flag", float(entry["book_track_flag"]), unit="bool", n_obs=n)
    for tenor, row in entry.get("by_tenor", {}).items():
        rec.add(
            cid, f"tenor_{tenor}_net_bp_per_trade", row["net_bp"], unit="bp", n_obs=row["trades"]
        )


def idxin_diagnostics(inputs: Inputs, card: CardPlan) -> dict[str, Any]:
    """E1 issue-size terciles (R15)."""
    market = inputs.market
    sim = cards.simulate(market, card.plan)
    if not sim.fills:
        return {}
    first = inputs.auctions.loc[~inputs.auctions["reopening"].astype(bool)].drop_duplicates("cusip")
    size = first.set_index("cusip")["total_accepted_usd"]
    events = pd.DataFrame(
        {
            "month": [f"{o.entry.entry_day.year}-{o.entry.entry_day.month:02d}" for o in card.meta],
            "issue_usd": [float(size[o.entry.cusip]) for o in card.meta],
        }
    )
    ratio = issue_size_ratio(inputs.auctions, events, list(market.sessions))
    terc = pd.qcut(ratio, 3, labels=["small", "mid", "large"])
    net = sim.trades["net_bp"].to_numpy()
    return {
        "IDXIN-1_size_terciles": {
            k: {
                "trades": int((terc == k).sum()),
                "mean_ratio_bp_of_par": float(ratio[terc == k].mean() * 10_000),
                "net_bp_per_trade": float(net[(terc == k).to_numpy()].mean()),
            }
            for k in ("small", "mid", "large")
        },
        "IDXIN-1_size_corr_with_net": float(np.corrcoef(ratio, net)[0, 1]),
    }


def idxout_diagnostics(
    inputs: Inputs, plans: Mapping[str, tuple[CardPlan, Counter[str]]], rec: Recorder
) -> dict[str, Any]:
    """E2 SR3 hedge (registered), leg split and a 1.25-2y placebo (unregistered)."""
    market = inputs.market
    out: dict[str, Any] = {}
    h1 = plans["IDXOUT-1/H1/post5"][0]
    sr3 = sr3_diagnostic(market, cards.simulate(market, h1.plan), h1.meta)
    out["IDXOUT-1_sr3_hedge"] = sr3
    for key, value in sr3.items():
        if isinstance(value, float):
            unit = "bp" if "bp" in key else "t"
            rec.add("IDXOUT-1/D1/sr3hedge", key, value, unit=unit, n_obs=sr3["trades"])
    for cid in ("IDXOUT-1/H1/post5", "IDXOUT-1/S1/pre5short"):
        card = plans[cid][0]
        legs = decomposition(cards.simulate(market, card.plan))
        out[f"{cid}_legs"] = legs
        for key, value in legs.items():
            rec.add(cid, key, value, unit="bp", n_obs=len(card.plan.orders))
    skipped: Counter[str] = Counter()
    nominal = nominal_universe(inputs.prices, inputs.auctions)
    orders = [
        order
        for cusip, entry, due, tenor, extra in placebo_specs(market, nominal, inputs.quoted)
        if (
            order := make_order(
                market, cusip, entry, due, tenor=tenor, label="placebo", skipped=skipped, **extra
            )
        )
        is not None
    ]
    placebo = cards.simulate(market, price_orders(market, orders, skipped).plan)
    placebo_out = {
        "registered": False,
        "trades": len(placebo.trades),
        "net_bp_per_trade": float(placebo.trades["net_bp"].mean()),
        "net_daily_t": cards.se_floor(placebo.daily["net_bp"]).t,
        **decomposition(placebo),
    }
    out["IDXOUT-1_placebo_1y25_2y_notes"] = placebo_out
    for key in (
        "net_bp_per_trade",
        "net_daily_t",
        "cash_leg_bp_per_trade",
        "hedge_leg_bp_per_trade",
    ):
        rec.add(
            "IDXOUT-1/D2/placebo",
            key,
            placebo_out[key],
            unit="t" if key.endswith("_t") else "bp",
            n_obs=placebo_out["trades"],
            note="unregistered diagnostic",
        )
    return out


def main() -> int:
    """Run the screen; with --costs-only stop after the round trips."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--costs-only", action="store_true")
    args = parser.parse_args()
    code = hashlib.sha256(Path(__file__).read_bytes()).hexdigest()
    inputs = load_inputs()
    market = inputs.market
    if inputs.calendar_mismatch:
        msg = f"survey calendar differs from the bond calendar: {inputs.calendar_mismatch[:5]}"
        raise ValueError(msg)
    plans = build_plans(inputs)
    results: dict[str, Any] = {
        "run_id": RUN_ID,
        "cost_id": COST_ID,
        "sample": SAMPLE,
        "code": code,
        "rulings": list(RULINGS),
        "last_date_read": inputs.last_read,
        "futures_dv01_source_sessions": inputs.dv01_sources,
        "round_trips": {cid: round_trips(market, card) for cid, (card, _) in plans.items()},
        "skipped": {cid: dict(skips) for cid, (_, skips) in plans.items()},
    }
    out_json = OUT / "results.json"
    if args.costs_only:
        out_json.write_text(json.dumps(clean(results), indent=2, allow_nan=False) + "\n")
        return 0
    rec = Recorder(code=code, rows=[])
    cards_out, sims = score_cards(market, plans, rec)
    results["eom1_reference_usd_per_day"] = cards_out.pop("_eom1_reference_usd_per_day")
    results["cards"] = cards_out
    results["diagnostics"] = idxin_diagnostics(inputs, plans["IDXIN-1/H1/me5"][0]) | (
        idxout_diagnostics(inputs, plans, rec)
    )
    out_json.write_text(json.dumps(clean(results), indent=2, allow_nan=False) + "\n")
    (OUT / "trials.jsonl").write_text(
        "".join(json.dumps(row, allow_nan=False) + "\n" for row in rec.rows)
    )
    figures(sims)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
