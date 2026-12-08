"""Point-in-time coupon issue and Treasury delivery decisions for the cash lane."""

from bisect import bisect_left
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta
from typing import cast

import numpy as np
import pandas as pd

from ustalpha.cashrv.curve import HEDGE_ROOTS, ISSUE_TENORS, excluded_issues
from ustalpha.cashrv.pnl import BasisHedge, Entry, FairHedge, FutureEndpoint
from ustalpha.cashrv.windows import EARLY_CLOSES, development_holidays, ny_clock
from ustalpha.data import basis
from ustalpha.risk.dv01 import quote_relative_duration
from ustalpha.studies.roll2 import cbot_holidays, first_notice_day


@dataclass(frozen=True, slots=True, kw_only=True)
class Delivery:
    """A quarterly contract month and its cash-calendar entry and exit offsets."""

    month: date
    notice: date
    entry: date
    due: date


def event_calendar(start: date, end: date) -> tuple[date, ...]:
    """Scheduled development survey sessions, with a short pre-window calendar for issue offsets."""
    earlier = start - timedelta(days=14)
    holidays = development_holidays() | cbot_holidays(earlier.year)
    return tuple(day for day in pd.bdate_range(earlier, end).date if day not in holidays)


def delivery_window(month: date, sessions: Sequence[date]) -> Delivery:
    """Return FND, FND-10 and FND-1 from CBOT rules and scheduled cash session labels."""
    notice = first_notice_day(month.year, month.month)
    index = bisect_left(sessions, notice)
    if month.day != 1 or index < 10 or sessions[-1] < notice:
        msg = "The quarterly notice date needs ten preceding cash sessions in the calendar"
        raise ValueError(msg)
    return Delivery(month=month, notice=notice, entry=sessions[index - 10], due=sessions[index - 1])


def new_coupon_issues(auctions: pd.DataFrame) -> pd.DataFrame:
    """Keep original nominal auctions, using the same tenor rounding as cash.on_the_run."""
    tenor = auctions["term_years"].round()
    keep = (
        auctions["security_type"].isin(("note", "bond"))
        & ~auctions["reopening"]
        & ~auctions["cash_management_bill"]
        & tenor.isin(ISSUE_TENORS)
        & (tenor.ne(20) | auctions["auction_date"].ge(pd.Timestamp("2020-05-01")))
    )
    return auctions.loc[keep].assign(tenor=tenor[keep].astype(int))


def old_otr_at(issues: pd.DataFrame, day: date) -> pd.DataFrame:
    """Latest publicly known issued CUSIP and its issued predecessor by tenor at 13:00 NY."""
    stop = ny_clock([day], 13)[0]
    release = pd.DatetimeIndex(issues["results_at_utc"])
    if release.tz is None:
        msg = "Auction releases must be timezone-aware"
        raise ValueError(msg)
    known = issues.loc[
        (release <= stop)
        & issues["auction_date"].le(pd.Timestamp(day))
        & issues["issue_date"].le(pd.Timestamp(day))
    ].sort_values(["issue_date", "auction_date", "cusip"])
    known = known.drop_duplicates("cusip")
    old = known.groupby("tenor")["cusip"].shift()
    return (
        known.assign(old_cusip=old)
        .drop_duplicates("tenor", keep="last")
        .set_index("tenor")[["cusip", "issue_date", "old_cusip"]]
    )


def known_survey(rows: pd.DataFrame) -> pd.DataFrame:
    """Keep only the 11:30 contract baskets observable by 13:00 on their session, in UTC."""
    days = pd.DatetimeIndex(rows["session_date"]).date
    available = pd.DatetimeIndex(rows["available_at"])
    marked = pd.DatetimeIndex(rows["futures_mark_at"])
    if available.tz is None or marked.tz is None:
        msg = "Basis publication and futures bar-end timestamps must be timezone-aware"
        raise ValueError(msg)
    return rows.loc[(available <= ny_clock(days, 13)) & (marked == ny_clock(days, 11, 30))]


def front_ctd_risk(baskets: pd.DataFrame, survey: pd.DataFrame) -> pd.DataFrame:
    """Survey front CTD risk by (date, root), in price bp per yield bp and duration years."""
    known = known_survey(baskets)
    winners = known.loc[
        known["contract_position"].eq("front")
        & known["cusip"].eq(known["ctd_cusip"])
        & known["n_implied_repo"].eq(known["n_deliverables"])
        & np.isfinite(known["futures_dv01_usd"])
        & known["futures_dv01_usd"].gt(0)
    ].assign(date=lambda f: pd.DatetimeIndex(f["session_date"]).date)
    source = survey[["date", "cusip", "buy_px"]]
    out = winners.merge(source, on=["date", "cusip"], validate="many_to_one")
    # The basis table stores points per 100 rather than duplicating the source quotes.
    px = (out["buy_px"] - out["gross_basis_pts"]) / out["conversion_factor"]
    dv01 = out["futures_dv01_usd"] * 10_000 / out["root"].map(basis.CONTRACT_FACE_USD)
    risk: pd.DataFrame = out.assign(
        dv01_bp=dv01, duration=quote_relative_duration(px, dv01)
    ).set_index(["date", "root"])
    if not risk.index.is_unique:
        msg = "The basis survey has multiple front CTDs on one root and date"
        raise ValueError(msg)
    return risk


@dataclass(frozen=True, slots=True, kw_only=True)
class EventEntry:
    """A frozen instruction and its diagnostic event labels."""

    entry: Entry
    cohort: str
    event_day: date
    repo_gap: str = ""


@dataclass(frozen=True, slots=True, kw_only=True)
class Decisions:
    """13:00 instructions and counts of absent signals or out-of-window holds."""

    entries: tuple[EventEntry, ...]
    skips: dict[str, int]


def _cash_pair(rows: pd.DataFrame, main: pd.Series, deliverable: set[str]) -> FairHedge | None:
    eligible = rows.loc[~rows["cusip"].isin(deliverable | {str(main["cusip"])})]
    ordered = eligible.sort_values(["maturity_years", "cusip"], ascending=[True, True])
    low = ordered.loc[ordered["maturity_years"].lt(main["maturity_years"])].sort_values(
        ["maturity_years", "cusip"], ascending=[False, True]
    )
    high = ordered.loc[ordered["maturity_years"].gt(main["maturity_years"])]
    if low.empty or high.empty:
        return None
    shorter, longer = str(low["cusip"].iloc[0]), str(high["cusip"].iloc[0])
    return FairHedge(nearest=shorter, shorter=shorter, longer=longer)


def _ctd_choice(basket: pd.DataFrame) -> tuple[pd.Series, str] | None:
    ranked = basket.loc[np.isfinite(basket["implied_repo_bp"])].sort_values(
        ["implied_repo_bp", "cusip"], ascending=[False, True]
    )
    if ranked.empty or len(ranked) != len(basket):
        return None
    ctd = ranked.iloc[0]
    if ctd["cusip"] != ctd["ctd_cusip"] or len(ranked) != ctd["n_deliverables"]:
        msg = "Published CTD or basket count differs from the survey implied-repo ranking"
        raise ValueError(msg)
    gap = "no runner-up"
    if len(ranked) >= 2:
        levels = ranked["implied_repo_bp"]
        gap = "gap ≤ 5 bp" if levels.iloc[0] - levels.iloc[1] <= 5 else "gap > 5 bp"
    return ctd, gap


def ctd_entries(
    deliveries: Sequence[Delivery],
    baskets: pd.DataFrame,
    survey: pd.DataFrame,
    securities: pd.DataFrame,
    auctions: pd.DataFrame,
    *,
    futures_hedge: bool,
) -> Decisions:
    """Select CTD delivery entries using 13:00 BUY risk and dated basis only."""
    days = {event.entry for event in deliveries}
    visible = known_survey(baskets)
    quoted = survey.loc[survey["date"].isin(days) & ~survey["stale"]]
    wings: dict[date, pd.DataFrame] = {}
    if not futures_hedge:
        excluded = excluded_issues(auctions, sorted(days))
        cash_keys = pd.MultiIndex.from_frame(quoted[["date", "cusip"]])
        wings = {
            cast("date", day): rows
            for day, rows in quoted.loc[~cash_keys.isin(excluded)].groupby("date")
        }
    cash = quoted.set_index(["date", "cusip"], drop=False)
    by_delivery = dict(iter(visible.groupby(["session_date", "contract_month", "root"])))
    entries: list[EventEntry] = []
    skipped: Counter[str] = Counter()
    for event in deliveries:
        for root in basis.ROOTS:
            if event.entry in EARLY_CLOSES:
                skipped["scheduled entry is an early close"] += 1
                continue
            contract = by_delivery.get((pd.Timestamp(event.entry), pd.Timestamp(event.month), root))
            if contract is None or not contract["contract_position"].eq("front").all():
                skipped[f"{root} missing or non-front delivery survey"] += 1
                continue
            choice = _ctd_choice(contract)
            if choice is None:
                skipped["incomplete survey implied-repo ranking"] += 1
                continue
            ctd, gap = choice
            key = (event.entry, str(ctd["cusip"]))
            if key not in cash.index:
                skipped["CTD missing eligible BUY survey"] += 1
                continue
            hedge, fair = None, None
            if futures_hedge:
                hedge = BasisHedge(
                    symbol=str(ctd["symbol"]),
                    conversion_factor=float(ctd["conversion_factor"]),
                    dv01_bp=float(ctd["futures_dv01_usd"]) * 10_000 / basis.CONTRACT_FACE_USD[root],
                )
            else:
                # Only announced reopenings of already-issued CUSIPs can change the hedge list.
                label = pd.Timestamp(event.entry)
                potential = basis.deliverable_basket(
                    root,
                    event.month,
                    securities.loc[securities["issue_date"].le(label)],
                    auctions.loc[auctions["announcement_date"].lt(label)],
                )
                deliverable = set(contract["cusip"]) | set(
                    potential.loc[potential["eligible_from"].le(ctd["last_delivery_date"]), "cusip"]
                )
                main = cast("pd.Series", cash.xs(key))
                day_wings = wings.get(event.entry)
                fair = _cash_pair(day_wings, main, deliverable) if day_wings is not None else None
                if fair is None:
                    skipped["no eligible non-deliverable cash bracket"] += 1
                    continue
            entries.append(
                EventEntry(
                    entry=Entry(
                        cusip=key[1],
                        entry_day=event.entry,
                        due=event.due,
                        root=root,
                        style="future_cf" if futures_hedge else "cash_bracket_strict",
                        basis_hedge=hedge,
                        fair=fair,
                    ),
                    cohort=root,
                    event_day=event.notice,
                    repo_gap=gap,
                )
            )
    return Decisions(entries=tuple(entries), skips=dict(skipped))


def _future_bracket(
    bond: pd.Series, day: date, root: str, risk: pd.DataFrame
) -> tuple[FutureEndpoint, FutureEndpoint] | None:
    main = cast("pd.Series", risk.xs((day, root)))
    step = 1 if bond["maturity"] >= main["maturity"] else -1
    position = HEDGE_ROOTS.index(root) + step
    if 0 <= position < len(HEDGE_ROOTS):
        neighbour = HEDGE_ROOTS[position]
        if (day, neighbour) in risk.index:
            adjacent = cast("pd.Series", risk.xs((day, neighbour)))
            return (
                FutureEndpoint(name=root, duration=float(main["duration"])),
                FutureEndpoint(name=neighbour, duration=float(adjacent["duration"])),
            )
    return None


def old_otr_entries(
    auctions: pd.DataFrame,
    survey: pd.DataFrame,
    risk: pd.DataFrame,
    calendar: Sequence[date],
    *,
    start: date,
    end: date,
    offset: int,
) -> Decisions:
    """Buy each newly replaced issue after the registered offset and hold ten cash sessions."""
    issues = new_coupon_issues(auctions)
    slate = issues.loc[
        issues["issue_date"].between(pd.Timestamp(calendar[0]), pd.Timestamp(end))
    ].sort_values(["issue_date", "tenor", "cusip"])
    pos = {day: i for i, day in enumerate(calendar)}
    cash = survey.loc[~survey["stale"]].set_index(["date", "cusip"], drop=False)
    skipped: Counter[str] = Counter()
    entries: list[EventEntry] = []
    for issue in slate.itertuples(index=False):
        issued = cast("pd.Timestamp", issue.issue_date).date()
        tenor = cast("int", issue.tenor)
        if issued not in pos:
            skipped["issue date is not a cash session"] += 1
            continue
        i = pos[issued] + offset
        if i >= len(calendar) or calendar[i] < start:
            continue
        day = calendar[i]
        if i + 10 >= len(calendar) or calendar[i + 10] > end:
            skipped["scheduled exit outside development"] += 1
            continue
        if day in EARLY_CLOSES:
            skipped["scheduled entry is an early close"] += 1
            continue
        known = old_otr_at(issues, day)
        if tenor not in known.index or str(known.loc[tenor, "cusip"]) != str(issue.cusip):
            skipped["replacement not public and current on the issue clock"] += 1
            continue
        old = str(known["old_cusip"].fillna("").loc[tenor])
        if not old:
            skipped["no original issue predecessor"] += 1
            continue
        if (day, old) not in cash.index:
            skipped["old issue missing eligible BUY survey"] += 1
            continue
        bond = cast("pd.Series", cash.xs((day, old)))
        root = str(bond["root"])
        if (day, root) not in risk.index:
            skipped["missing decision-time bucket CTD risk"] += 1
            continue
        entries.append(
            EventEntry(
                entry=Entry(
                    cusip=old,
                    entry_day=day,
                    due=calendar[i + 10],
                    root=root,
                    style="future_ctd",
                    futures_bracket=_future_bracket(bond, day, root, risk),
                ),
                cohort=f"{tenor}y",
                event_day=issued,
            )
        )
    return Decisions(entries=tuple(entries), skips=dict(skipped))
