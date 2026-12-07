"""Screen the six registered L0 batch 9 rules on the development extract."""

import csv
import hashlib
import json
import math
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from datetime import UTC, date, datetime, time
from pathlib import Path
from statistics import NormalDist
from typing import Literal, TypedDict
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd

from ustalpha.data._duckdb import connect_utc
from ustalpha.eval import desk_cost
from ustalpha.studies._extract import study_dir
from ustalpha.ta.stats import SUBPERIODS, nw_se, nw_t

DEV_START = date(2010, 6, 7)
DEV_END = date(2018, 12, 31)
DEV_YEARS = ((DEV_END - DEV_START).days + 1) / 365.2425
RUN_ID = "codex-r0-20261207"
COST_ID = "desk-v1"
NW_LAG = 5
NY = ZoneInfo("America/New_York")
DURATION = {"ZT": 1.9, "ZF": 4.5, "ZN": 6.3, "ZB": 15.0, "UB": 22.0}
ROOT_BY_TERM = {
    "2-Year": "ZT",
    "3-Year": "ZF",
    "5-Year": "ZF",
    "7-Year": "ZN",
    "10-Year": "ZN",
    "20-Year": "UB",
    "30-Year": "UB",
}
REL_ROOTS = ("ZT", "ZF", "ZN", "ZB")
MDE_Z = NormalDist().inv_cdf(0.975) + NormalDist().inv_cdf(0.8)

type Exclusion = Literal["no_session", "early_close", "roll", "fomc_statement"]
type Minute = tuple[date, str]
type Marks = Mapping[tuple[str, date, str], Mark]


@dataclass(frozen=True, slots=True, kw_only=True)
class Clock:
    """New York start labels of minute bars whose closes the card uses."""

    reaction_start: str
    reaction_end: str
    entry: str
    exit: str
    path: tuple[str, ...]


AUC = Clock(
    reaction_start="12:59",
    reaction_end="13:02",
    entry="13:05",
    exit="14:55",
    path=("12:45", "12:59", "13:02", "13:05", "13:30", "14:00", "14:30", "14:55"),
)
REL = Clock(
    reaction_start="08:29",
    reaction_end="08:34",
    entry="08:35",
    exit="09:55",
    path=("08:15", "08:29", "08:34", "08:35", "09:00", "09:25", "09:55"),
)


@dataclass(frozen=True, slots=True, kw_only=True)
class SessionFilters:
    """Trading-date eligibility from the exchange session, roll and FOMC files."""

    sessions: frozenset[date]
    early_closes: frozenset[date]
    rolls: frozenset[date]
    statements: frozenset[date]

    def exclusion(self, day: date) -> Exclusion | None:
        """Return the first exclusion for a day, in reporting order."""
        if day not in self.sessions:
            return "no_session"
        if day in self.early_closes:
            return "early_close"
        if day in self.rolls:
            return "roll"
        if day in self.statements:
            return "fomc_statement"
        return None


@dataclass(frozen=True, slots=True, kw_only=True)
class Auction:
    """One qualifying cash auction and the dealer share known by the order."""

    day: date
    term: str
    dealer_share: float

    @property
    def root(self) -> str:
        """Futures root assigned by the original term."""
        return ROOT_BY_TERM[self.term]


@dataclass(frozen=True, slots=True, kw_only=True)
class Mark:
    """Close in contract price points, known one minute after the bar start."""

    close_points: float
    instrument_id: int


@dataclass(frozen=True, slots=True, kw_only=True)
class Order:
    """A selected event with signed direction, including zero for an eligible flat."""

    day: date
    root: str
    side: int


@dataclass(frozen=True, slots=True, kw_only=True)
class EventReturn:
    """Internal event observation in yield bp, including any pre-exit path marks."""

    day: date
    traded: bool
    gross_bp: float
    net_bp: float
    path_bp: tuple[float | None, ...]


@dataclass(frozen=True, slots=True, kw_only=True)
class Summary:
    """Aggregate moments of the event series at the registered order size."""

    n: int
    n_trades: int
    gross_bp_per_event: float | None
    net_bp_per_event: float | None
    gross_bp_per_trade: float | None
    net_bp_per_trade: float | None
    sd_net_bp: float | None
    gross_nw_t: float | None
    nw_t: float | None
    hit_rate_net: float | None
    hit_rate_net_trades: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class PathPoint:
    """Mean signed gross bp and pointwise 95% Newey-West intervals."""

    n: int
    mean_bp: float | None
    lo_bp: float | None
    hi_bp: float | None


@dataclass(frozen=True, slots=True, kw_only=True)
class Result:
    """Aggregate screen statistics for one declared candidate."""

    summary: Summary
    subperiods: dict[str, Summary]
    without_best_five: Summary
    impulse_path: dict[str, dict[str, PathPoint]]
    signal_events: int
    missing_fills: int
    events_per_year: float
    largest_event_share_net: float | None
    gross_over_round_trip: float | None
    development_mde_bp: float | None
    four_year_expected_events: float
    four_year_mde_bp: float | None
    subperiods_same_sign: int
    rules: dict[str, bool]
    all_rules_pass: bool


class Trial(TypedDict):
    """Structured record in the format of the central L0 trial log."""

    candidate_id: str
    run_id: str
    sample: str
    metric: str
    value: float | None
    unit: str
    n_obs: int
    cost_id: str
    code: str
    status: str
    note: str


def _bar_start(day: date, clock: str) -> datetime:
    return datetime.combine(day, time.fromisoformat(clock), tzinfo=NY).astimezone(UTC)


def _calendar_rows(
    path: Path, date_field: str, *, ordered: bool = True
) -> Iterable[tuple[date, dict[str, str]]]:
    with path.open(newline="") as stream:
        for row in csv.DictReader(stream):
            day = date.fromisoformat(row[date_field])
            if day > DEV_END:
                if ordered:
                    break
                msg = f"{path.name} extends beyond its development-only manifest"
                raise ValueError(msg)
            if day >= DEV_START:
                yield day, row


def _read_auctions(path: Path) -> list[Auction]:
    def dealer_share(row: dict[str, str]) -> float:
        dealer, total, soma = (
            row[name] for name in ("primary_dealer_accepted", "total_accepted", "soma_accepted")
        )
        if not (dealer and total and soma):
            return math.nan
        denominator = int(total) - int(soma)
        if denominator <= 0 or not 0 <= int(dealer) <= denominator:
            msg = "invalid dealer allocation or non-SOMA amount"
            raise ValueError(msg)
        return int(dealer) / denominator

    return [
        Auction(day=day, term=row["original_security_term"], dealer_share=dealer_share(row))
        for day, row in _calendar_rows(path, "auction_date")
        if row["inflation_index_security"] == row["floating_rate"] == "No"
        and row["closing_time_comp"] == "01:00 PM"
    ]


def _read_filters(extract: Path) -> SessionFilters:
    with connect_utc() as con:
        sessions = con.execute(
            """
            SELECT session_date, has_last_hour FROM read_parquet(?)
            WHERE session_date BETWEEN ? AND ?
            """,
            [str(extract / "sessions.parquet"), DEV_START, DEV_END],
        ).fetchall()
        rolls = con.execute(
            """
            SELECT CAST(session_date AS DATE) FROM read_parquet(?)
            WHERE rolled AND root IN (SELECT unnest(?))
              AND session_date BETWEEN ? AND ?
            """,
            [str(extract / "rolls.parquet"), list(DURATION), DEV_START, DEV_END],
        ).fetchall()
    fomc = extract / "calendars" / "fomc_dates.csv"
    return SessionFilters(
        sessions=frozenset(day for day, _ in sessions),
        early_closes=frozenset(day for day, has_last_hour in sessions if not has_last_hour),
        rolls=frozenset(day for (day,) in rolls),
        statements=frozenset(
            day for day, row in _calendar_rows(fomc, "date") if row["kind"] == "statement"
        ),
    )


def dealer_surprises(auctions: pd.DataFrame) -> pd.Series[float]:
    """Subtract six strictly earlier same-term dealer shares from each current share.

    Args:
        auctions: Chronological UTC index at the order clock and columns ``term`` and
            ``dealer_share`` (fraction). Two terms may auction concurrently.

    Returns:
        Signed surprise in share units, missing before the six-auction lookback is available.
    """
    if (
        not auctions.index.is_monotonic_increasing
        or auctions.reset_index().duplicated([auctions.index.name or "index", "term"]).any()
    ):
        msg = "auction history must be chronological with unique times per term"
        raise ValueError(msg)
    baseline = auctions.groupby("term")["dealer_share"].transform(
        lambda shares: shares.shift(1).rolling(6).mean()
    )
    return auctions["dealer_share"] - baseline


def surprise_threshold(surprises: pd.Series[float]) -> pd.Series[float]:
    """Median magnitude of 24 strictly earlier eligible auctions, pooled across terms.

    Args:
        surprises: Defined, chronological dealer surprises indexed by UTC order clock.

    Returns:
        Causal magnitude threshold in share units, common to concurrent auctions.
    """
    median = surprises.abs().shift(1).rolling(24).median()
    return median.loc[~median.index.duplicated()].reindex(surprises.index)


def _auction_signals(
    auctions: Sequence[Auction], filters: SessionFilters
) -> tuple[list[tuple[Auction, float, float]], int]:
    frame = pd.DataFrame(
        {"term": [a.term for a in auctions], "dealer_share": [a.dealer_share for a in auctions]},
        index=pd.DatetimeIndex([_bar_start(a.day, AUC.entry) for a in auctions]),
    )
    eligible = np.array([filters.exclusion(a.day) is None for a in auctions], dtype=bool)
    surprise = dealer_surprises(frame)
    defined = eligible & surprise.notna().to_numpy()
    values = surprise.loc[defined]
    rows = [a for a, keep in zip(auctions, defined, strict=True) if keep]
    return list(zip(rows, values, surprise_threshold(values), strict=True)), int(eligible.sum())


def read_marks(path: Path, minutes: set[Minute]) -> dict[Minute, Mark]:
    """Read exact UTC minute starts for requested session/NY clock pairs, front only.

    Args:
        path: One futures root's immutable development Bar Parquet.
        minutes: Only the bar labels required by the rules and pre-exit impulse path.

    Returns:
        Observed closes in native points. A missing bar has no fallback.
    """
    if not minutes:
        return {}
    requested = pd.DataFrame(
        [(day, clock, _bar_start(day, clock)) for day, clock in sorted(minutes)],
        columns=["session_date", "clock_ny", "ts"],
    )
    with connect_utc() as con:
        con.register("requested", requested)
        rows = con.execute(
            """
            SELECT r.session_date, r.clock_ny, b.instrument_id, b.close
            FROM read_parquet(?) b
            INNER JOIN requested r ON b.session_date = r.session_date AND b.ts = r.ts
            WHERE b.is_front AND b.session_date BETWEEN ? AND ?
            """,
            [str(path), DEV_START, DEV_END],
        ).fetchall()
    marks = {
        (day, clock): Mark(close_points=close, instrument_id=contract)
        for day, clock, contract, close in rows
    }
    if len(marks) != len(rows) or any(
        mark.close_points is None or not math.isfinite(mark.close_points) or mark.close_points <= 0
        for mark in marks.values()
    ):
        msg = "front minute closes must be unique, finite and positive"
        raise ValueError(msg)
    return marks


def _read_tape(extract: Path, auctions: Sequence[Auction], releases: Sequence[date]) -> Marks:
    tape: dict[tuple[str, date, str], Mark] = {}
    for root in DURATION:
        auc_minutes = {(a.day, clock) for a in auctions if a.root == root for clock in AUC.path}
        if root in REL_ROOTS:
            clocks = REL.path if root in {"ZN", "ZF"} else (REL.reaction_start, REL.reaction_end)
            rel_minutes = {(day, clock) for day in releases for clock in clocks}
        else:
            rel_minutes = set()
        path = extract / "bars_1m" / f"root={root}" / "part.parquet"
        tape.update(
            {
                (root, *minute): mark
                for minute, mark in read_marks(path, auc_minutes | rel_minutes).items()
            }
        )
    return tape


def _mark_pair(first: Mark | None, last: Mark | None) -> tuple[Mark, Mark] | None:
    if first is None or last is None:
        return None
    if first.instrument_id != last.instrument_id:
        msg = "requested same-session marks span two front contracts"
        raise ValueError(msg)
    return first, last


def _side(delta: float) -> int:
    return int(delta > 0.0) - int(delta < 0.0)


def reaction_side(tape: Marks, root: str, day: date, clock: Clock) -> int | None:
    """Sign of the close-to-close price return known at the reaction bar's end."""
    marks = _mark_pair(
        tape.get((root, day, clock.reaction_start)), tape.get((root, day, clock.reaction_end))
    )
    return _side(marks[1].close_points - marks[0].close_points) if marks is not None else None


def release_sides(reactions: Mapping[str, int | None]) -> tuple[int, int] | None:
    """Agreement continuation and disagreement fade sides at the release decision.

    A missing tenor makes the reaction incomplete. A zero reaction alone cannot disagree.
    """
    signs = [reactions[root] for root in REL_ROOTS]
    zn = reactions["ZN"]
    if None in signs or zn is None:
        return None
    agreement = zn != 0 and all(side == zn for side in signs)
    disagreement = zn != 0 and -zn in signs
    return (zn if agreement else 0, -zn if disagreement else 0)


def evaluate_event(
    order: Order, clock: Clock, tape: Marks, round_trip_bp: float
) -> EventReturn | None:
    """Value exact entry/exit closes in signed yield bp, with zero on a flat event.

    A nonzero order with either fill missing is unscored. Exact clocks are New York bar starts
    and the fills are their closing prices, at the end of each minute.
    """
    if order.side == 0:
        return EventReturn(
            day=order.day, traded=False, gross_bp=0.0, net_bp=0.0, path_bp=(0.0,) * len(clock.path)
        )
    fills = _mark_pair(
        tape.get((order.root, order.day, clock.entry)),
        tape.get((order.root, order.day, clock.exit)),
    )
    if fills is None:
        return None
    entry, exit_ = fills
    scale = order.side * 10_000.0 / (entry.close_points * DURATION[order.root])
    gross_bp = (exit_.close_points - entry.close_points) * scale
    path: list[float | None] = []
    for minute in clock.path:
        if minute > clock.exit:
            msg = "the impulse path cannot extend beyond the exit"
            raise ValueError(msg)
        pair = _mark_pair(entry, tape.get((order.root, order.day, minute)))
        path.append((pair[1].close_points - entry.close_points) * scale if pair else None)
    return EventReturn(
        day=order.day,
        traded=True,
        gross_bp=gross_bp,
        net_bp=gross_bp - round_trip_bp,
        path_bp=tuple(path),
    )


def _auction_orders(
    eligible: Sequence[tuple[Auction, float, float]], tape: Marks
) -> tuple[dict[str, list[Order]], dict[str, int]]:
    h1 = [Order(day=a.day, root=a.root, side=-_side(s)) for a, s, _ in eligible]
    s1 = [
        Order(day=a.day, root=a.root, side=side)
        for a, _, _ in eligible
        if (side := reaction_side(tape, a.root, a.day, AUC)) is not None
    ]
    s2 = [order for order, (_, s, median) in zip(h1, eligible, strict=True) if abs(s) > median]
    return {"H1": h1, "S1": s1, "S2": s2}, {
        "missing_reaction": len(eligible) - len(s1),
        "missing_median_24": sum(not math.isfinite(median) for _, _, median in eligible),
        "s2_below_or_equal_median": sum(abs(s) <= median for _, s, median in eligible),
    }


def _release_orders(
    days: Sequence[date], tape: Marks
) -> tuple[dict[str, list[Order]], dict[str, int]]:
    decisions = [
        (day, release_sides({root: reaction_side(tape, root, day, REL) for root in REL_ROOTS}))
        for day in days
    ]
    complete = [(day, sides) for day, sides in decisions if sides is not None]
    return {
        "H1": [Order(day=day, root="ZN", side=follow) for day, (follow, _) in complete if follow],
        "S1": [Order(day=day, root="ZN", side=fade) for day, (_, fade) in complete if fade],
        "S2": [Order(day=day, root="ZF", side=follow) for day, (follow, _) in complete if follow],
    }, {
        "missing_reaction": len(days) - len(complete),
        "neither_agreement_nor_disagreement": sum(sides == (0, 0) for _, sides in complete),
    }


def _finite(value: float) -> float | None:
    return value if math.isfinite(value) else None


def _summarize(events: Sequence[EventReturn]) -> Summary:
    gross = np.array([e.gross_bp for e in events], dtype=float)
    net = np.array([e.net_bp for e in events], dtype=float)
    traded = np.array([e.traded for e in events], dtype=bool)
    n, n_trades = len(events), int(traded.sum())
    return Summary(
        n=n,
        n_trades=n_trades,
        gross_bp_per_event=float(gross.mean()) if n else None,
        net_bp_per_event=float(net.mean()) if n else None,
        gross_bp_per_trade=float(gross[traded].mean()) if n_trades else None,
        net_bp_per_trade=float(net[traded].mean()) if n_trades else None,
        sd_net_bp=float(net.std(ddof=1)) if n > 1 else None,
        gross_nw_t=_finite(nw_t(gross, NW_LAG)),
        nw_t=_finite(nw_t(net, NW_LAG)),
        hit_rate_net=float((net > 0).mean()) if n else None,
        hit_rate_net_trades=float((net[traded] > 0).mean()) if n_trades else None,
    )


def _path_point(events: Sequence[EventReturn], column: int) -> PathPoint:
    values = [value for event in events if (value := event.path_bp[column]) is not None]
    if not values:
        return PathPoint(n=0, mean_bp=None, lo_bp=None, hi_bp=None)
    mean_bp = float(np.mean(values))
    se = 0.0 if min(values) == max(values) else nw_se(values, NW_LAG)
    margin = NormalDist().inv_cdf(0.975) * se
    return PathPoint(
        n=len(values),
        mean_bp=mean_bp,
        lo_bp=_finite(mean_bp - margin),
        hi_bp=_finite(mean_bp + margin),
    )


def _impulse(events: list[EventReturn], clock: Clock) -> dict[str, dict[str, PathPoint]]:
    regimes = {
        "development": events,
        "2010-15": [e for e in events if e.day.year <= 2015],
        "2016-18": [e for e in events if e.day.year >= 2016],
    }
    return {
        regime: {minute: _path_point(rows, i) for i, minute in enumerate(clock.path)}
        for regime, rows in regimes.items()
    }


def _mde(sd_bp: float | None, n: float) -> float | None:
    return MDE_Z * sd_bp / math.sqrt(n) if sd_bp is not None and n > 0 else None


def _result(
    orders: list[Order], clock: Clock, tape: Marks, costs_bp: Mapping[str, float]
) -> Result:
    events = [
        event
        for order in orders
        if (event := evaluate_event(order, clock, tape, costs_bp[order.root])) is not None
    ]
    summary = _summarize(events)
    subperiods = {
        label: _summarize([e for e in events if start <= e.day.year <= end])
        for label, (start, end) in SUBPERIODS.items()
    }
    net_mean = summary.net_bp_per_event
    same_sign = sum(
        net_mean is not None and net_mean * sub.net_bp_per_event > 0
        for sub in subperiods.values()
        if sub.net_bp_per_event is not None
    )
    total_net_bp = math.fsum(e.net_bp for e in events)
    total_cost_bp = math.fsum(e.gross_bp - e.net_bp for e in events)
    gross_multiple = (
        math.fsum(e.gross_bp for e in events) / total_cost_bp if total_cost_bp > 0 else None
    )
    events_per_year = summary.n / DEV_YEARS
    n_four_year = 4.0 * events_per_year
    four_year_mde = _mde(summary.sd_net_bp, n_four_year)
    best_five = set(sorted(range(len(events)), key=lambda i: events[i].net_bp, reverse=True)[:5])
    rules = {
        "net_t_ge_2": summary.nw_t is not None and summary.nw_t >= 2.0,
        "same_sign_2_of_3": same_sign >= 2,
        "gross_ge_3x_round_trip": gross_multiple is not None and gross_multiple >= 3.0,
        "four_year_mde_le_dev_mean": four_year_mde is not None
        and net_mean is not None
        and four_year_mde <= net_mean,
    }
    return Result(
        summary=summary,
        subperiods=subperiods,
        without_best_five=_summarize([e for i, e in enumerate(events) if i not in best_five]),
        impulse_path=_impulse(events, clock),
        signal_events=len(orders),
        missing_fills=len(orders) - summary.n,
        events_per_year=events_per_year,
        largest_event_share_net=max(e.net_bp / total_net_bp for e in events)
        if total_net_bp
        else None,
        gross_over_round_trip=gross_multiple,
        development_mde_bp=_mde(summary.sd_net_bp, summary.n),
        four_year_expected_events=n_four_year,
        four_year_mde_bp=four_year_mde,
        subperiods_same_sign=same_sign,
        rules=rules,
        all_rules_pass=all(rules.values()),
    )


def _exclusion_counts(days: Sequence[date], filters: SessionFilters) -> dict[str, int]:
    reasons = Counter(filters.exclusion(day) for day in days)
    return {
        "calendar_events": len(days),
        "no_session": reasons["no_session"],
        "early_close": reasons["early_close"],
        "roll": reasons["roll"],
        "fomc_statement": reasons["fomc_statement"],
        "after_session_exclusions": reasons[None],
    }


def _screen(extract: Path) -> tuple[dict[str, dict[str, Result]], dict[str, dict[str, int]]]:
    manifest = json.loads((extract / "MANIFEST.json").read_text())
    if manifest["study"] != "L0 batch 9 (AUC-3, REL-1)":
        msg = "USTALPHA_DATA_DIR must point to the frozen L0 batch 9 extract"
        raise ValueError(msg)
    filters = _read_filters(extract)
    calendars = extract / "calendars"
    auctions = _read_auctions(calendars / "treasury_auctions_notes_bonds.csv")
    release_days = sorted(
        {day for day, _ in _calendar_rows(calendars / "us_bls_0830.csv", "date", ordered=False)}
    )
    releases = [day for day in release_days if filters.exclusion(day) is None]
    eligible, auction_base = _auction_signals(auctions, filters)
    tape = _read_tape(extract, [a for a, _, _ in eligible], releases)
    auc_orders, auc_counts = _auction_orders(eligible, tape)
    rel_orders, rel_counts = _release_orders(releases, tape)
    models = desk_cost.load(extract / "desk_cost.toml")
    costs_bp = {root: models[root].round_trip_bp(desk_cost.DECISION_K) for root in DURATION}
    return {
        card: {key: _result(orders, clock, tape, costs_bp) for key, orders in variants.items()}
        for card, clock, variants in (("AUC-3", AUC, auc_orders), ("REL-1", REL, rel_orders))
    }, {
        "AUC-3": _exclusion_counts([a.day for a in auctions], filters)
        | {
            "missing_dealer_surprise": auction_base - len(eligible),
        }
        | auc_counts,
        "REL-1": _exclusion_counts(release_days, filters) | rel_counts,
    }


def _trial_rows(
    card: str, hypothesis: str, result: Result, counts: dict[str, int], code: str
) -> Iterable[Trial]:
    def row(metric: str, value: float | None, unit: str, n: int = result.summary.n) -> Trial:
        return {
            "candidate_id": f"{card}/{hypothesis}/l0b9",
            "run_id": RUN_ID,
            "sample": "development",
            "metric": metric,
            "value": float(value) if value is not None else None,
            "unit": unit,
            "n_obs": n,
            "cost_id": COST_ID,
            "code": code,
            "status": "ok" if value is not None else "failed",
            "note": "" if value is not None else "undefined for this sample",
        }

    units = {
        "n": "count",
        "n_trades": "count",
        "sd_net_bp": "bp",
        "gross_nw_t": "t",
        "nw_t": "t",
        "gross_bp_per_event": "bp",
        "net_bp_per_event": "bp",
        "gross_bp_per_trade": "bp",
        "net_bp_per_trade": "bp",
        "hit_rate_net": "share",
        "hit_rate_net_trades": "share",
    }
    yield from (row(key, value, units[key]) for key, value in asdict(result.summary).items())
    groups = {f"sub_{label}": sub for label, sub in result.subperiods.items()}
    groups["without_best_five"] = result.without_best_five
    yield from (
        row(f"{prefix}_{key}", value, units[key], summary.n)
        for prefix, summary in groups.items()
        for key, value in asdict(summary).items()
    )
    yield from (
        row(f"impulse_{regime}_{minute}_{key}", value, "count" if key == "n" else "bp", point.n)
        for regime, path in result.impulse_path.items()
        for minute, point in path.items()
        for key, value in asdict(point).items()
    )
    yield from (
        row(key, value, "count", counts["calendar_events"]) for key, value in counts.items()
    )
    yield row("signal_events", result.signal_events, "count", result.signal_events)
    yield row("missing_fills", result.missing_fills, "count", result.signal_events)
    yield row("events_per_year", result.events_per_year, "count/year")
    yield row("largest_event_share_net", result.largest_event_share_net, "share")
    yield row("gross_over_round_trip", result.gross_over_round_trip, "ratio")
    yield row("development_mde_bp", result.development_mde_bp, "bp")
    yield row("four_year_expected_events", result.four_year_expected_events, "count")
    yield row("four_year_mde_bp", result.four_year_mde_bp, "bp")
    yield row("subperiods_same_sign", result.subperiods_same_sign, "count")
    yield from (row(f"rule_{key}", passed, "pass") for key, passed in result.rules.items())
    yield row("rule_all_pass", result.all_rules_pass, "pass")


def main() -> None:
    """Write aggregate results and append trial rows for this source hash."""
    results, counts = _screen(study_dir("l0b9"))
    script = Path(__file__).resolve()
    code = hashlib.sha256(script.read_bytes()).hexdigest()
    output = {
        "run_id": RUN_ID,
        "code": code,
        "sample": "development",
        "sessions": [DEV_START.isoformat(), DEV_END.isoformat()],
        "development_years": DEV_YEARS,
        "cost_id": COST_ID,
        "decision_size_dv01_usd": 3000,
        "nw_lag_events": NW_LAG,
        "sample_counts": counts,
        "candidates": {
            card: {key: asdict(value) for key, value in variants.items()}
            for card, variants in results.items()
        },
        "advance_to_l1": {
            card: variants["H1"].all_rules_pass for card, variants in results.items()
        },
    }
    (script.parent / "results_evt.json").write_text(
        json.dumps(output, indent=2, allow_nan=False) + "\n"
    )
    trial_path = script.parent / "trials_evt.jsonl"
    existing = set(trial_path.read_text().splitlines()) if trial_path.is_file() else set()
    lines = [
        json.dumps(trial, allow_nan=False)
        for card, variants in results.items()
        for hypothesis, variant in variants.items()
        for trial in _trial_rows(card, hypothesis, variant, counts[card], code)
    ]
    with trial_path.open("a") as out:
        out.writelines(line + "\n" for line in lines if line not in existing)


if __name__ == "__main__":
    main()
