"""Replay each ledger row on its study's holding dates and valuation convention."""

import json
import math
from collections import Counter
from dataclasses import dataclass, replace
from datetime import date
from functools import cache
from itertools import pairwise
from pathlib import Path
from typing import Final

import numpy as np
import pandas as pd

from ustalpha.book.ledger import ADMISSION_WINDOWS, open_trades
from ustalpha.book.mtm import (
    PNL_COLUMNS,
    TOLERANCE_BP,
    MarkMismatchError,
    MarkUnavailableError,
    TradeTotal,
    apply_booking_delta,
    booking_delta,
    fixed_gross,
    reconcile_trade,
)
from ustalpha.book.mtm_sources import (
    C1,
    CLOSE_MINUTE,
    DURATION,
    OPEN_OR_CLOSE,
    SESSION_CLOSE,
    Extract,
    Fill,
    Leg,
    PricePath,
    Row,
    clock_minute,
    fixed_path,
    marked_grid,
    relative_path,
)
from ustalpha.config import REPO_ROOT
from ustalpha.studies.roll2 import points_to_bp

_ALIASES: Final = {
    "ann1": "att1", "fly1": "carry1", "hlw1": "carry1", "inv1": "carry1",
    "ref1": "seas2", "tsm1": "carry1",
}  # fmt: skip
_FIXED_LONG: Final = {
    "EOM-1": ("ZN", SESSION_CLOSE), "EOM-1 ZF": ("ZF", SESSION_CLOSE),
    "FOMC-1 H1": ("ZN", SESSION_CLOSE), "FOMC-1 H1-ZT": ("ZN", SESSION_CLOSE),
}  # fmt: skip
_FOUR_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB")
# Half an output unit in the study's gross column, or the sum of two for FPUT-1.
_GROSS_ROUNDING_BP: Final = {
    "FOMC-1 H1": 5e-5 / DURATION["ZN"],
    "FPUT-1 H1": 1e-4,
    "MMOM-1 H1": 5e-6,
    **dict.fromkeys(("ANN-1 H1", "CARRY-1 H1", "COI-1 H1", "CYCLE-1 H1", "FLY-1 H1",
                     "HLW-1 H1", "INTL-1 H1", "INV-1 H1", "POL-1 H1", "SUP-1 H1", "TAIL-1 H1",
                     "TSM-1 H1"), 5e-4),
    **dict.fromkeys(("ATT-1 H1", "ATT-1 H2", "AUC-2 H1", "EMR-1 H1", "OPS-1 H1", "OPS-1 R1",
                     "OPS-1 H1 ex-R1", "PFD-1 H1", "ROLL-2 H1", "RREV-1 H2", "SEAS-3 H1",
                     "SEP-1 H1", "SPK-1 H1", "SPK-1 H2", "VOL-1 H1", "VVR-1 H1"), 5e-5),
}  # fmt: skip
_NO_REPLAY: Final = {
    "EQS-1 H1": "monthly aggregate of overlapping GE/SR3 tranches with no per-tranche fills "
    "or contracted weights in the ledger input",
    **dict.fromkeys(
        ("STIR-1 H1", "STIR-1 H2", "STIR-1 H3"),
        "daily and final settlements, with no one-minute SR1 or ZQ bars in the extract",
    ),
    "XMOM-1 H1": "the legacy ledger books net only and has no trade gross to reconcile",
    "ZQ-1 H1": "expiry settlements, with no one-minute ZQ bars in the extract",
}
_MMOM_ROOTS: Final = ("ZT", "ZF", "ZN", "ZB", "UB")


@dataclass(frozen=True, slots=True, kw_only=True)
class RelativeSpec:
    """One portfolio weight and fixed signed legs on a synchronized study mark grid."""

    grid_roots: tuple[str, ...]
    weight: str
    legs: tuple[tuple[str, float], ...]
    mark: Fill = C1
    inferred_exit: bool = False
    weight_rounding: float = 0.0


_RELATIVE: Final = {
    "SUP-1 H1": RelativeSpec(grid_roots=_FOUR_ROOTS, weight="held_w",
                             legs=(("ZN", 1), ("ZT", -1)), inferred_exit=True,
                             weight_rounding=5e-4),
    "POL-1 H1": RelativeSpec(grid_roots=_FOUR_ROOTS, weight="held_w",
                             legs=(("ZN", 1), ("ZT", -1)), inferred_exit=True,
                             weight_rounding=5e-4),
    "CARRY-1 H1": RelativeSpec(grid_roots=_FOUR_ROOTS, weight="h1_position", mark=SESSION_CLOSE,
                               legs=(("ZN", 1), ("ZT", -1)), inferred_exit=True),
    "HLW-1 H1": RelativeSpec(grid_roots=("ZT", "ZF", "ZN"), weight="h1_position",
                             legs=(("ZN", 1), ("ZT", -1)), inferred_exit=True),
    "TSM-1 H1": RelativeSpec(grid_roots=("ZT",), weight="h1_position", legs=(("ZT", 1),)),
    "FLY-1 H1": RelativeSpec(grid_roots=("ZT", "ZF", "ZN"), weight="h1_weight",
                             legs=(("ZT", -1), ("ZF", 2), ("ZN", -1)), weight_rounding=5e-5),
    "INTL-1 H1": RelativeSpec(grid_roots=("ZN",), weight="h1_held_w", legs=(("ZN", 1),),
                              weight_rounding=5e-4),
    "CYCLE-1 H1": RelativeSpec(grid_roots=("ZF",), weight="w", legs=(("ZF", 1),),
                               weight_rounding=5e-4),
    "TAIL-1 H1": RelativeSpec(grid_roots=("ZN",), weight="w", legs=(("ZN", 1),),
                              weight_rounding=5e-4),
    "COI-1 H1": RelativeSpec(grid_roots=("ZN",), weight="w", legs=(("ZN", 1),),
                             weight_rounding=5e-4),
    "VVR-1 H1": RelativeSpec(grid_roots=("ZF",), weight="w", legs=(("ZF", 1),),
                             inferred_exit=True, weight_rounding=5e-7),
    "INV-1 H1": RelativeSpec(grid_roots=("ZN",), weight="w", legs=(("ZN", 1),),
                             weight_rounding=5e-5),
}  # fmt: skip


@cache
def _relative_returns(extract: Extract, spec: RelativeSpec) -> pd.DataFrame:
    grid = marked_grid(extract, spec.grid_roots, spec.mark)
    return pd.DataFrame({
        root: relative_path(extract, root, grid, quotes=extract.quotes(root, spec.mark))
        for root, _ in spec.legs
    })  # fmt: skip


def _day(value: str) -> date:
    return date.fromisoformat(value[:10])


def _held_returns(
    returns: pd.Series[float],
    calendar: pd.Index[date],
    start: date,
    end: date,
    *,
    weight: float,
    weight_rounding: float,
) -> PricePath:
    if start not in returns.index or end not in returns.index:
        msg = "an entry or exit is outside the study's marked grid"
        raise MarkUnavailableError(msg)
    days = calendar[calendar.slice_indexer(start, end)]
    if not len(days) or days[0] != start or days[-1] != end:
        msg = "a study fill is outside the ledger session calendar"
        raise MarkUnavailableError(msg)
    inside = returns.loc[start:end].copy()
    inside.iloc[0] = 0.0
    if not np.isfinite(inside).all():
        msg = "a held contract has no return on the study mark grid"
        raise MarkUnavailableError(msg)
    return PricePath(gross=inside.reindex(days, fill_value=0.0) * weight,
                     missing_marks=len(days) - len(inside),
                     weight_rounding_bp=abs(math.fsum(inside)) * weight_rounding)  # fmt: skip


@cache
def _pfd_returns(extract: Extract) -> pd.Series[float]:
    excluded = _quality_days(extract, "ZN")
    quotes = extract.quotes("ZN")
    quotes = quotes.loc[~quotes.index.get_level_values("session_date").isin(excluded)]
    grid = marked_grid(extract, ("ZN",)).difference(list(excluded))
    return relative_path(extract, "ZN", grid, allow_earlier=True, quotes=quotes)


def _fput_path(extract: Extract, sessions: pd.Index[date]) -> PricePath:
    # FPUT-1 explicitly used the *close* of the 15:00-start bar for its study fills.
    fill = Fill(minute=CLOSE_MINUTE + 1, lookback=61)
    all_fills = extract.quotes("ZT", fill).reset_index(level="symbol")
    fills = all_fills.loc[sessions[0] : sessions[-1]]
    if not fills.index.is_unique or not sessions[[0, -1]].isin(fills.index).all():
        msg = "FPUT-1's filled-contract marks are absent or ambiguous"
        raise MarkUnavailableError(msg)
    ids = fills[["instrument_id", "symbol"]]
    segment = ids.ne(ids.shift()).any(axis=1).cumsum()
    gross = pd.Series(0.0, index=sessions)
    missing = 0
    for _, part in fills.groupby(segment):
        first, last = part["price"].iloc[[0, -1]]
        symbol = part["symbol"].iloc[0]
        days = sessions[sessions.slice_indexer(part.index[0], part.index[-1])]
        quotes = extract.quotes("ZT", SESSION_CLOSE)["price"]
        marks = quotes.reindex(pd.MultiIndex.from_product([days, [symbol]])).set_axis(days)
        missing += int(marks.iloc[1:-1].isna().sum())
        marks.iloc[0] = np.nan
        gross.loc[days] = fixed_gross(marks, entry_px=first, exit_px=last,
                                     bp_per_point=1e4 / first / DURATION["ZT"])  # fmt: skip
    return PricePath(gross=gross, missing_marks=missing)


def _vol_path(extract: Extract, days: pd.Index[date], weight: float) -> PricePath:
    """VOL-1 compounds returns over dated-contract segments, with 15:00-open fill prices."""
    front = extract.front("ZN").loc[days[0] : days[-1]].dropna()
    if len(front) < 2 or front.index[0] != days[0] or front.index[-1] != days[-1]:
        msg = "a VOL-1 fill is outside the study's front grid"
        raise MarkUnavailableError(msg)
    held = front.shift(-1).iloc[:-1]
    starts = held[held.ne(held.shift())]
    marks = extract.quotes("ZN", SESSION_CLOSE)["price"]
    gross = pd.Series(0.0, index=days)
    growth = 1.0
    missing = 0
    cutoffs: list[date] = [*starts.index, days[-1]]
    for a, b in pairwise(cutoffs):
        symbol = starts.loc[a]
        first = extract.fill_price("ZN", symbol, a, OPEN_OR_CLOSE)
        last = extract.fill_price("ZN", symbol, b, OPEN_OR_CLOSE)
        segment = days[days.slice_indexer(a, b)]
        close = marks.reindex(pd.MultiIndex.from_product([segment, [symbol]])).set_axis(segment)
        missing += int(close.iloc[1:-1].isna().sum())
        close.iloc[0] = np.nan
        scale = growth * weight * 1e4 / first / DURATION["ZN"]
        gross.loc[segment] += fixed_gross(close, entry_px=first, exit_px=last, bp_per_point=scale)
        growth *= last / first
    return PricePath(gross=gross, missing_marks=missing)


@cache
def _mmom_returns(extract: Extract) -> pd.DataFrame:
    grid = marked_grid(extract, ("ZN",))
    returns = {}
    for root in _MMOM_ROOTS:
        front = extract.front(root).dropna()
        marks = extract.quotes(root)["price"]
        switches = front[front.ne(front.shift())]
        starts = [(grid[0], switches.iloc[0])]
        lower = front.index[0]
        for previous, switch in pairwise(switches.index.to_list()):
            old, new = switches.loc[previous], switches.loc[switch]
            eligible = grid[(grid >= lower) & (grid < switch)]
            old_keys = pd.MultiIndex.from_product([eligible, [old]])
            new_keys = pd.MultiIndex.from_product([eligible, [new]])
            candidates = eligible[old_keys.isin(marks.index) & new_keys.isin(marks.index)]
            if candidates.empty:
                msg = f"no common {root} mark before a study roll"
                raise MarkUnavailableError(msg)
            starts.append((candidates[-1], new))
            lower = switch
        change = pd.Series(np.nan, index=grid)
        for (a, symbol), b in zip(starts, [*(d for d, _ in starts[1:]), grid[-1]], strict=True):
            days = grid[grid.slice_indexer(a, b)]
            px = marks.reindex(pd.MultiIndex.from_product([days, [symbol]])).set_axis(days)
            gross = px.ffill().pct_change(fill_method=None) * (1e4 / DURATION[root])
            change.loc[days[1:]] = gross.iloc[1:]
        returns[root] = change
    return pd.DataFrame(returns, index=grid)


def _mmom_path(extract: Extract, days: pd.Index[date], row: Row) -> PricePath:
    returns = _mmom_returns(extract).loc[days[0] : days[-1]].copy()
    if not days[[0, -1]].isin(returns.index).all():
        msg = "an MMOM-1 fill is outside the study's marked grid"
        raise MarkUnavailableError(msg)
    returns.iloc[0] = 0.0
    weights = pd.Series({r: row[f"study_w_{r}"] for r in _MMOM_ROOTS}, dtype=float)
    contributing = returns.loc[:, weights.ne(0)]
    if not np.isfinite(contributing.to_numpy()).all():
        msg = "an MMOM-1 holding has missing returns"
        raise MarkUnavailableError(msg)
    gross = contributing.mul(weights[weights.ne(0)]).sum(axis=1)
    return PricePath(gross=gross.reindex(days, fill_value=0.0),
                     missing_marks=len(days) - len(returns),
                     weight_rounding_bp=float(returns.sum().abs().sum()) * 5e-6)  # fmt: skip


@cache
def _quality_days(extract: Extract, root: str) -> frozenset[date]:
    path = extract.directory / "quality.csv"
    if not path.is_file():
        msg = "the study extract has no quality exclusions table"
        raise MarkUnavailableError(msg)
    quality = pd.read_csv(path)
    selected = quality.loc[quality["action"].eq("exclude")
                           & quality["root"].isin(["*", root])
                           & quality["schema"].isin(["*", "ohlcv-1m"])]  # fmt: skip
    spans = selected[["date_from", "date_to"]].itertuples(index=False)
    return frozenset(day for start, end in spans for day in pd.date_range(start, end).date)


@cache
def _roll_settlements(extract: Extract, root: str) -> pd.DataFrame:
    path = extract.directory / "settlements.parquet"
    if not path.is_file():
        msg = "the spread extract has no study settlement fills"
        raise MarkUnavailableError(msg)
    return pd.read_parquet(path, filters=[("root", "=", root)])


def _spread_path(
    extract: Extract, days: pd.Index[date], row: Row, *, quote_sign: float, weight: float
) -> PricePath:
    root, fnd = row["study_root"], _day(row["study_fnd"])
    excluded = _quality_days(extract, root)
    close = extract.quotes(root)["price"]
    spread = row["study_spread_symbol"]
    marks = close.reindex(pd.MultiIndex.from_product([days, [spread]])).set_axis(days) * quote_sign
    marks = marks.where(~days.isin(excluded))
    table = _roll_settlements(extract, root)
    sides = table.loc[table["fnd"].eq(fnd)].pivot_table(
        index="trade_date", columns="leg", values="settle_px", aggfunc="first"
    )
    synth = (sides["front"] - sides["next"]).reindex(days)
    first, last = marks.combine_first(synth).iloc[[0, -1]]
    front_px = close.get((days[0], row["study_front_symbol"]), np.nan)
    if days[0] in excluded or not np.isfinite(front_px):
        front_px = sides["front"].get(days[0], np.nan)
    return PricePath(
        gross=fixed_gross(marks, entry_px=first, exit_px=last,
                          bp_per_point=float(points_to_bp(weight, front_px, root))),
        missing_marks=int(marks.iloc[1:-1].isna().sum()),
    )  # fmt: skip


@cache
def _spread_quote_signs() -> dict[str, float]:
    file = REPO_ROOT / "research" / "signals" / "ROLL-2" / "claude" / "results.json"
    checks = json.loads(file.read_text())["price_convention_check"]
    return {root: 1.0 if info["passes"] else -1.0 for root, info in checks.items()}


def _legs(name: str, extract: Extract, row: Row) -> tuple[Leg, ...]:  # noqa: PLR0911
    if name in _FIXED_LONG:
        root, fill = _FIXED_LONG[name]
        return (Leg(root=root, symbol=row["study_contract"], weight=1, entry=fill, exit=fill),)
    if name == "AUC-2 H1":
        return tuple(
            Leg(root=row[f"study_{leg}_root"], symbol=row[f"study_{leg}_contract"],
                weight=row[f"study_{leg}_dv01_usd"] / 3000)
            for leg in ("lead", "hedge")
        )  # fmt: skip
    if name.startswith("OPS-1 "):
        exit_fill = Fill(minute=clock_minute(row["study_exit_clock"]), lookback=15)
        side = row["study_direction"]
        return tuple(
            Leg(root=root, symbol=extract.contract(root, row["exit_day"]), weight=weight,
                exit=exit_fill)
            for root, weight in ((row["study_f"], side), (row["study_g"], -side))
        )  # fmt: skip
    if name == "SEP-1 H1":
        if any(not row[f"study_src_{k}"].startswith("bar_") for k in ("entry", "exit")):
            msg = "a SEP-1 fill used a settlement outside the minute bar path"
            raise MarkUnavailableError(msg)
        return (Leg(root=row["study_root"], symbol=row["study_contract"].split()[0],
                    weight=-row["study_w"], rate_future=True),)  # fmt: skip
    if name == "ANN-1 H1":
        return (Leg(root="ZN", symbol=row["study_contract"], weight=row["study_h1_position"]),)
    if name == "SEAS-3 H1":
        return (Leg(root="ZN", symbol=row["study_contract"], weight=row["study_position"]),)
    if name == "REF-1 H1":
        leg = row["study_legs"]["ZB"]["contract"]
        return (Leg(root="ZB", symbol=leg, weight=1.0, entry=SESSION_CLOSE, exit=SESSION_CLOSE),)
    if name.startswith("ATT-1 "):
        minute = CLOSE_MINUTE if name.endswith("H1") else 8 * 60 + 45
        entry = Fill(minute=minute, lookback=minute, field="open_or_close")
        return (Leg(root="ZN", symbol=extract.contract("ZN", row["entry_day"]),
                    weight=row["study_side"], entry=entry, exit=OPEN_OR_CLOSE),)  # fmt: skip
    if name == "EMR-1 H1":
        fill = Fill(minute=clock_minute(row["study_clock"]), field="open")
        side = {"long": 1.0, "short": -1.0}[row["study_side"]]
        return (Leg(root="ZF", symbol=row["study_contract"], weight=side,
                    entry=fill, exit=fill),)  # fmt: skip
    if name.startswith("SPK-1 "):
        speech = clock_minute(row["study_clock"])
        if name.endswith("H1"):
            return (Leg(root="ZF", symbol=row["study_contract"], weight=row["study_pos"],
                        entry=Fill(minute=speech + 16, lookback=5),
                        exit=Fill(minute=speech + 120, lookback=5)),)  # fmt: skip
        return (Leg(root="ZN", symbol=row["study_contract"], weight=row["study_pos"],
                    exit=Fill(minute=speech + 30, lookback=5)),)  # fmt: skip
    msg = "the ledger input has no supported dated fill path for this rule"
    raise MarkUnavailableError(msg)


def _holding_days(
    name: str, extract: Extract, row: Row, calendar: pd.Index[date]
) -> pd.Index[date]:
    start, end = row["entry_day"], row["exit_day"]
    if name == "SPK-1 H1":
        # The old ledger inferred the previous session, but the study follows S+16 through S+120.
        start = end
    if name == "SPK-1 H2":
        quotes = extract.quotes("ZN")
        sym = row["study_contract"]
        prior = quotes.index.get_level_values("session_date")
        eligible = prior[(prior < end) & (quotes.index.get_level_values("symbol") == sym)]
        if eligible.empty:
            msg = "SPK-1 lacks the traded contract's preceding 15:00 mark"
            raise MarkUnavailableError(msg)
        start = eligible[-1]
    days = calendar[calendar.slice_indexer(start, end)]
    if not len(days) or days[0] != start or days[-1] != end:
        msg = "a study fill is outside the ledger session calendar"
        raise MarkUnavailableError(msg)
    return days


def _price_path(  # noqa: PLR0911  (dispatches the frozen studies' valuation conventions)
    name: str, extract: Extract, row: Row, calendar: pd.Index[date]
) -> PricePath:
    start, end = row["entry_day"], row["exit_day"]
    if spec := _RELATIVE.get(name):
        returns = _relative_returns(extract, spec)
        if name == "COI-1 H1":
            start = _day(row["study_zn_fill"])
            next_fill = row["study_exit_fill"]
            end = _day(next_fill) if isinstance(next_fill, str) else returns.loc[:end].index[-1]
        elif spec.inferred_exit and end not in returns.index:
            end = returns.loc[:end].index[-1]
        weight = row[f"study_{spec.weight}"]
        signed = pd.Series(dict(spec.legs), dtype=float)
        unit = returns.mul(signed).sum(axis=1, skipna=False)
        return _held_returns(
            unit, calendar, start, end, weight=weight, weight_rounding=spec.weight_rounding
        )
    if name == "PFD-1 H1":
        return _held_returns(
            _pfd_returns(extract),
            calendar,
            start,
            end,
            weight=-row["study_w"],
            weight_rounding=5e-5,
        )
    days = _holding_days(name, extract, row, calendar)
    if name == "FPUT-1 H1":
        return _fput_path(extract, days)
    if name == "VOL-1 H1":
        return _vol_path(extract, days, row["study_pos"])
    if name == "MMOM-1 H1":
        return _mmom_path(extract, days, row)
    if name in {"ROLL-2 H1", "RREV-1 H2"}:
        weight = -1.0 if name == "ROLL-2 H1" else row["study_h2_position"]
        return _spread_path(extract, days, row, quote_sign=_spread_quote_signs()[row["study_root"]],
                            weight=weight)  # fmt: skip
    path = fixed_path(extract, days, _legs(name, extract, row))
    if name == "SEP-1 H1":
        # The committed CSV carries the position to four decimals and a separate unit return.
        unit_bp = math.fsum(path.gross) / row["study_w"]
        if abs(unit_bp - row["study_h1_rate_change_bp"]) > TOLERANCE_BP:
            msg = "SEP-1's fill prices disagree with the published unit rate change"
            raise MarkUnavailableError(msg)
        return replace(path, weight_rounding_bp=abs(unit_bp) * 5e-5)
    return path


@dataclass(frozen=True, slots=True, kw_only=True)
class Marking:
    """Daily MTM views and aggregate evidence for a sleeve, with legacy fallback on failure."""

    book: pd.DataFrame
    admission: pd.DataFrame
    open: pd.Series[int]
    holds: int = 0
    marked: int = 0
    spent: int = 0
    rounded: int = 0
    missing_marks: int = 0
    changed_dates: int = 0
    max_error_bp: float = 0.0
    failures: tuple[str, ...] = ()


def _apply(
    book: pd.DataFrame, admission: pd.DataFrame, delta: pd.DataFrame
) -> tuple[pd.DataFrame, pd.DataFrame]:
    pooled = delta.groupby(level="session_date")[PNL_COLUMNS].sum()
    marked_book = apply_booking_delta(book, pooled)
    parts = []
    for window in admission["window"].unique():
        base = admission.loc[admission["window"].eq(window)]
        if window in delta.index.get_level_values("window"):
            move = delta.xs(window, level="window", axis=0)
            assert isinstance(move, pd.DataFrame)
            extra = move.index.difference(base.index)
            if len(extra):
                zeros = pd.DataFrame({"window": window, "gross_bp": 0.0, "net_bp": 0.0,
                                      "n_trades": 0, "active": False}, index=extra)  # fmt: skip
                base = pd.concat([base, zeros]).sort_index()
            base = apply_booking_delta(base, move)
        parts.append(base)
    return marked_book, pd.concat(parts)


def replay_sleeve(
    name: str, key: str, trades: pd.DataFrame | None, *, data: Path,
    calendar: pd.Index[date], legacy: Marking,
) -> Marking:  # fmt: skip
    """Re-mark all historical multi-day rows, or retain the sleeve's exit-booked streams.

    One absent fill or unexplained discrepancy vetoes the entire development/validation sleeve.
    The spent holdout uses the existing stream, since these study extracts exclude that window.
    """
    if trades is None:
        return legacy
    live = trades["study_window"].isin(ADMISSION_WINDOWS)
    multi = trades["entry_day"].ne(trades["exit_day"])
    selected = trades.loc[live & multi]
    spent = int((trades["study_window"].eq("holdout") & multi).sum())
    if selected.empty:
        return legacy
    if reason := _NO_REPLAY.get(name):
        return replace(legacy, holds=len(selected), spent=spent, failures=(reason,))
    extract = Extract(directory=data / "studies" / _ALIASES.get(key, key))
    deltas = []
    failures: Counter[str] = Counter()
    revised: dict[int, tuple[date, date]] = {}
    rounded, missing, max_error = 0, 0, 0.0
    for ordinal, row in enumerate(selected.to_dict("records")):
        total = TradeTotal(exit_day=row["exit_day"], gross_bp=row["gross_bp"], net_bp=row["net_bp"])
        try:
            path = _price_path(name, extract, row, calendar)
            rounding = _GROSS_ROUNDING_BP.get(name, 0.0) + path.weight_rounding_bp
            marked, error = reconcile_trade(path.gross, total, rounding_bp=rounding)
            dates = (marked.index[0], marked.index[-1])
            if dates != (row["entry_day"], row["exit_day"]):
                revised[ordinal] = dates
            deltas.append(booking_delta(marked, total).assign(window=row["study_window"]))
            rounded += error > TOLERANCE_BP
            missing += path.missing_marks
            max_error = max(max_error, error)
        except MarkMismatchError as exc:
            failures[str(exc)] += 1
            max_error = max(max_error, exc.error_bp)
        except MarkUnavailableError as exc:
            failures[str(exc)] += 1
    if not failures:
        delta = pd.concat(deltas).groupby(["session_date", "window"])[PNL_COLUMNS].sum()
        try:
            book, admission = _apply(legacy.book, legacy.admission, delta)
        except MarkUnavailableError as exc:
            failures[str(exc)] += 1
    if failures:
        summary = tuple(f"{count} rows: {reason}" for reason, count in failures.items())
        return replace(legacy, holds=len(selected), spent=spent, max_error_bp=max_error,
                       failures=summary)  # fmt: skip
    actual = trades.loc[live].copy()
    if revised:
        indices = selected.index[list(revised)]
        actual.loc[indices, ["entry_day", "exit_day"]] = list(revised.values())
    open_ = open_trades(actual, calendar)
    admission = _revise_activity(admission, actual, calendar)
    book = book.assign(active=open_.reindex(book.index).gt(0).where(
        book["window"].isin(ADMISSION_WINDOWS), book["active"]))  # fmt: skip
    return Marking(book=book, admission=admission, open=open_, holds=len(selected),
                   marked=len(deltas), spent=spent, rounded=rounded, missing_marks=missing,
                   changed_dates=len(revised), max_error_bp=max_error)  # fmt: skip


def _revise_activity(
    admission: pd.DataFrame, trades: pd.DataFrame, calendar: pd.Index[date]
) -> pd.DataFrame:
    parts = []
    for window, frame in admission.groupby("window", sort=False):
        if window in ADMISSION_WINDOWS:
            counts = open_trades(trades.loc[trades["study_window"].eq(window)], calendar)
            parts.append(frame.assign(active=counts.reindex(frame.index).gt(0)))
        else:
            parts.append(frame)
    return pd.concat(parts)
