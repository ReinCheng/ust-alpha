"""Known-answer and causal boundary checks for the OPS-1 round-two rules."""

from dataclasses import replace
from datetime import date, time, timedelta

import numpy as np
import pandas as pd
import pytest
import round2 as r2
import study as r1

from ustalpha.eval.lookahead import assert_causal
from ustalpha.studies import ops1

OP_DAY = date(2020, 6, 9)
PREV = OP_DAY - timedelta(days=1)
ORDER_BP = {"UB": 0.01, "ZB": 0.02, "TN": 0.03}


def contract(root: str, symbol: str | None = None, month: int = 9) -> r1.Contract:
    """Supply a toy dated future with a one-thirty-second tick."""
    return r1.Contract(
        root=root,
        instrument_id=ops1.ROOTS.index(root) + 10,
        symbol=symbol or f"{root}U0",
        first_date=date(2020, 1, 2),
        expiration=date(2020, month, 22),
        tick_points=0.03125,
    )


def minutes(day: date, closes: dict[time, float]) -> r1.Minutes:
    """Construct a block from explicitly supplied bar-end times and toy quotes."""
    return r1.Minutes(
        ends_utc_s=np.array([r1.epoch(day, clock) for clock in closes], dtype=np.int64),
        closes_points=np.array(list(closes.values()), dtype=float),
    )


@pytest.fixture
def market_pair() -> tuple[r2.Entry, r1.Tape]:
    """One long UB/short ZB pair with an 08:59 fallback and deadline traps."""
    future, hedge = contract("UB"), contract("ZB")
    tapes = {}
    for leg, move in ((future, 1.0), (hedge, 0.0)):
        tapes[(PREV, leg.root, leg.instrument_id, leg.symbol)] = minutes(
            PREV, {time(15): 100.0, time(15, 1): 900.0}
        )
        tapes[(OP_DAY, leg.root, leg.instrument_id, leg.symbol)] = minutes(
            OP_DAY,
            {
                time(8, 58): 100.0 + 0.10 * move,
                time(11): 100.0 + 0.20 * move,
                time(11, 1): 900.0,
                time(15): 100.0 + 0.05 * move,
                time(15, 1): 900.0,
            },
        )
    tape = r1.Tape(calendar=(PREV, OP_DAY), blocks=tapes)
    plan = r1.Plan(
        day=OP_DAY, legs=(future, hedge), direction=1, close=time(11), operation_ids=("x",)
    )
    entry = r2.get_entry(plan, tape)
    assert entry is not None
    return entry, tape


def test_pricing_deadline_split_signed_marks_and_eight_orders(
    market_pair: tuple[r2.Entry, r1.Tape],
) -> None:
    """Reconcile two round trips, costs, the return sign and split from a hand ledger."""
    entry, tape = market_pair
    base = r2.score_pair(entry, tape, ORDER_BP, durations=(10.0, 5.0))
    assert base is not None
    assert base.split is not None
    assert base.pnl.gross_bp == pytest.approx(2.0)
    assert base.pnl.net_bp == pytest.approx(2.0 - 0.06)
    assert base.pnl.stress_bp == pytest.approx(2.0 - 33.75 / 100 - 33.75 / 50)
    assert base.split.overnight_bp == pytest.approx(1.0)
    assert base.split.intraday_bp == pytest.approx(1.0)

    both = r2.score_pair(entry, tape, ORDER_BP, durations=(10.0, 5.0), give_back=True, weight=0.5)
    assert both is not None
    assert both.split is not None
    gross_bp = 2.0 + 150.0 / 100.2
    assert both.pnl.gross_bp == pytest.approx(gross_bp / 2)
    assert both.pnl.net_bp == pytest.approx((gross_bp - 0.12) / 2)
    assert both.pnl.stress_bp == pytest.approx(
        (gross_bp - 33.75 * (1 / 100 + 1 / 100.2 + 2 / 50)) / 2
    )
    assert both.split.overnight_bp == pytest.approx(0.5)
    assert both.split.intraday_bp == pytest.approx((gross_bp - 1.0) / 2)
    assert both.split.after_1500_bp == 0.0

    sell = r2.score_pair(replace(entry, plan=replace(entry.plan, direction=-1)), tape, ORDER_BP)
    buy = r2.score_pair(entry, tape, ORDER_BP)
    assert sell is not None
    assert buy is not None
    assert sell.pnl.gross_bp == -buy.pnl.gross_bp


def test_post_deadline_corruption_and_split_missingness(
    market_pair: tuple[r2.Entry, r1.Tape],
) -> None:
    """Poison all later bars and leave the pair priced when the split mark is absent."""
    entry, tape = market_pair
    cut = r1.epoch(OP_DAY, time(11))
    poisoned = replace(tape, poison_after=cut)
    base = r2.score_pair(entry, tape, ORDER_BP)
    assert r2.score_pair(entry, poisoned, ORDER_BP) == base
    assert r2.get_entry(entry.plan, replace(tape, poison_after=r1.epoch(PREV, time(15)))) == entry

    blocks = {
        key: (
            replace(block, ends_utc_s=block.ends_utc_s[1:], closes_points=block.closes_points[1:])
        )
        if key[0] == OP_DAY
        else block
        for key, block in tape.blocks.items()
    }
    no_split = r2.score_pair(entry, replace(tape, blocks=blocks), ORDER_BP)
    assert no_split is not None
    assert base is not None
    assert no_split.pnl == base.pnl
    assert no_split.split is None


def test_r2_uses_curve_availability_not_observation_date(
    market_pair: tuple[r2.Entry, r1.Tape],
) -> None:
    """An observed curve with a later publication cannot change the entry hedge."""
    entry, _ = market_pair
    mark = pd.Timestamp(r1.epoch(PREV, time(15)), unit="s", tz="UTC")
    observations = pd.DataFrame(
        {
            "date": [mark.normalize() - pd.Timedelta(days=10), mark.normalize()],
            "available_at": [mark, mark + pd.Timedelta(seconds=1)],
            **{column: [6.0, 15.0] for column in r2.PAR_YIELD_COLUMNS},
        }
    )
    curves = r2.available_par_curves(observations)
    durations = r2.entry_durations(entry, curves)
    assert durations == r2.entry_durations(entry, curves.iloc[:1])
    years = (entry.plan.legs[0].sector_maturity - PREV).days / 365.25
    assert durations[0] == pytest.approx((1 - 1.03 ** (-2 * years)) / 0.06)
    assert r2.par_duration(30, 0.06) == pytest.approx(13.837782, abs=1e-6)
    assert r2.par_duration(12, 0.0) == 12


def test_risk_window_and_reference_are_causal() -> None:
    """Check exact lookback, simultaneous entries and future corruption/truncation."""
    clocks = pd.date_range("2012-01-01", periods=130, tz="UTC")
    returns = pd.DataFrame({"UB": np.arange(130, dtype=float), "ZB": np.zeros(130)}, index=clocks)
    sd = r2.trailing_volatility(returns["UB"] - returns["ZB"])
    assert sd.iloc[:60].isna().all()
    assert sd.iloc[60] == pytest.approx(np.arange(60).std(ddof=1))

    def feature(frame: pd.DataFrame) -> pd.Series:
        vol = r2.trailing_volatility(frame["UB"] - frame["ZB"])
        return r2.normalize_risk(1 / vol)

    assert_causal(feature, returns, cut_points=9)
    simultaneous = pd.Series([2.0, 4.0, 3.0, 30.0, 1.0], index=clocks[[0, 0, 1, 1, 2]])
    assert r2.normalize_risk(simultaneous).tolist() == pytest.approx([1, 1, 1, 2, 1 / 3.5])


def test_r7_requires_previous_exchange_session_and_holds_its_front(
    market_pair: tuple[r2.Entry, r1.Tape],
) -> None:
    """A vendor gap and an unmarked old front cannot be filled from another contract or day."""
    entry, tape = market_pair
    future, hedge = entry.plan.legs
    roots = {root: contract(root) for root in ops1.ROOTS}
    prior = {**roots, "UB": future, "ZB": hedge}
    rolled = {**roots, "UB": contract("UB", "UBZ0", month=12), "ZB": hedge}
    ops = (
        r1.Operation(
            operation_id="x",
            day=OP_DAY,
            kind=r1.PURCHASE,
            close=time(11),
            start_maturity=future.sector_maturity,
            end_maturity=future.sector_maturity,
        ),
    )
    fronts = {PREV: prior, OP_DAY: rolled}
    assert r2.repaired_entries(ops, fronts, tape, {OP_DAY: PREV}) == [entry]
    assert r2.prior_sessions((PREV - timedelta(days=3), OP_DAY))[OP_DAY] == PREV
    missing_prev_marks = replace(
        tape, blocks={k: b for k, b in tape.blocks.items() if k[0] == OP_DAY}
    )
    assert r2.repaired_entries(ops, fronts, missing_prev_marks, {OP_DAY: PREV}) == []

    missing_old_exit = replace(
        tape,
        blocks={k: b for k, b in tape.blocks.items() if (k[0], k[1]) != (OP_DAY, "UB")}
        | {(OP_DAY, "UB", future.instrument_id, "UBZ0"): minutes(OP_DAY, {time(11): 115.0})},
    )
    assert r2.score_pair(entry, missing_old_exit, ORDER_BP) is None
    returns = r2.session_returns(missing_old_exit, fronts, {OP_DAY: PREV})
    assert pd.isna(returns["UB"].iloc[0])
    assert returns["ZB"].iloc[0] == 0


def test_r8_counts_union_and_selects_hedge_before_seeing_exit(
    market_pair: tuple[r2.Entry, r1.Tape],
) -> None:
    """Overlapping purchase ranges contribute once and the replacement needs an entry mark."""
    entry, tape = market_pair
    future, hedge = entry.plan.legs
    start = hedge.sector_maturity
    end = date(2045, 9, 1)
    ranges = [
        (start, start + timedelta(days=4)),
        (start + timedelta(days=3), start + timedelta(days=8)),
    ]
    assert r2.basket_overlap(hedge, ranges) == pytest.approx(9 / ((end - start).days + 1))

    buy_range = [(date(2040, 1, 1), date(2046, 1, 1))]
    tn = contract("TN")
    available = {leg.root: leg for leg in (future, hedge, tn, contract("ZN"))}
    assert r2.clean_hedge(entry, available, buy_range, tape) == entry
    with_tn = replace(
        tape,
        blocks=tape.blocks
        | {(PREV, "TN", tn.instrument_id, tn.symbol): minutes(PREV, {time(15): 100.0})},
    )
    replaced = r2.clean_hedge(entry, available, buy_range, with_tn)
    assert replaced.plan.legs == (future, tn)
    assert r2.score_pair(replaced, with_tn, ORDER_BP) is None
    assert r2.clean_hedge(entry, available, [], with_tn) == entry


def test_daily_newey_west_has_flat_days_and_deletion_keeps_date_order() -> None:
    """Use a hand Bartlett calculation with multiple pairs and several zero days."""
    values = [5.0, 0.0, 2.0, -1.0, 3.0, 7.0, -2.0, 6.0, 1.0, 0.0, 4.0, 8.0]
    dates = tuple(date(2014, 1, 1) + timedelta(days=i) for i in range(len(values)))

    def pair(day: date, bp: float) -> r2.Score:
        pnl = r1.Pnl(gross_bp=bp, net_bp=bp, stress_bp=bp)
        return r2.Score(day=day, future="UB", hedge="ZB", direction=1, pnl=pnl)

    rows = [pair(d, bp) for d, bp in zip(dates, values, strict=True) if bp] + [
        pair(dates[0], 1.0),
        pair(dates[0], -1.0),
    ]
    inference = r1.load_inference()
    metrics = r2.performance(rows, dates, inference)
    demeaned = np.array(values) - np.mean(values)
    variance = np.mean(demeaned**2) + 2 * sum(
        (1 - lag / 3) * float(demeaned[lag:] @ demeaned[:-lag]) / len(dates) for lag in (1, 2)
    )
    assert metrics.nw_t == pytest.approx(np.mean(values) / np.sqrt(variance / len(dates)))
    assert metrics.net_bp_per_pair == pytest.approx(sum(values) / len(rows))
    assert metrics.net_bp_per_day == pytest.approx(np.mean(values))

    # The five best dates are 0, 5, 7, 10 and 11.
    excluded = {dates[i] for i in (0, 5, 7, 10, 11)}
    kept = [d for d in dates if d not in excluded]
    expected = r2.performance([row for row in rows if row.day in kept], kept, inference)
    assert r2.without_best_five(rows, dates, inference) == expected


def test_selection_ranks_on_development_and_validation_only_vetoes() -> None:
    """Check stress filtering, the validation veto and the desk-only fallback."""
    empty = r2.performance([], [], r1.load_inference())
    metrics = {
        "H1": replace(empty, nw_t=20.0, tick_net_bp_per_pair=1.0),
        "R1": replace(empty, nw_t=4.0, tick_net_bp_per_pair=0.01),
        "R2": replace(empty, nw_t=3.0, tick_net_bp_per_pair=0.10),
        "R3": replace(empty, nw_t=9.0, tick_net_bp_per_pair=0.0),
    }
    ranked, status = r2.development_order(metrics)
    assert (ranked, status) == (["R1", "R2"], "tick-v1-pass")
    validation = {
        "R1": replace(empty, net_bp_per_pair=0.001, nw_t=-1.0),
        "R2": replace(empty, net_bp_per_pair=1.0, nw_t=10.0),
    }
    assert r2.first_survivor(ranked, validation) == "R1"
    validation["R1"] = replace(validation["R1"], net_bp_per_pair=0.0)
    assert r2.first_survivor(ranked, validation) == "R2"
    assert r2.development_order({"R3": metrics["R3"]}) == (["R3"], "desk-cost-only")
