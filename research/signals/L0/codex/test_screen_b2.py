"""Known-answer fixtures for the batch-2 clock, returns, roll rules and causality."""

from dataclasses import dataclass
from datetime import UTC, time

import numpy as np
import pandas as pd
import pytest
from pandas.testing import assert_frame_equal
from screen_b2 import (
    NY,
    _clock,
    _custody_signal,
    _ftq_signal,
    _nw_se,
    custody_ledger,
    ftq_ledger,
)

from ustalpha.eval.lookahead import assert_causal

COST_BP = 0.25
YIELD_UNIT = 6.3 / 10_000.0
INTENT = ["hypothesis", "available_at", "entry_ts", "position"]


@dataclass(frozen=True, slots=True, kw_only=True)
class Tape:
    """Synthetic market inputs and session dates."""

    dates: pd.DatetimeIndex
    zn: pd.DataFrame
    rolls: pd.DataFrame


def _rolls(dates: pd.DatetimeIndex, root: str) -> pd.DataFrame:
    return pd.DataFrame(
        {"root": root, "session_date": dates, "front_id": 1, "front_symbol": f"{root}H7"}
    )


def _bars(dates: pd.DatetimeIndex, close: np.ndarray, root: str, mark: time) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "ts": _clock(dates, mark) - pd.Timedelta(minutes=1),
            "session_date": dates,
            "instrument_id": 1,
            "symbol": f"{root}H7",
            "close": close,
        }
    )


@pytest.fixture
def ftq_tape() -> tuple[Tape, pd.DataFrame]:
    """Give FTQ one qualifying event after a gradual rise in ZN yields."""
    dates = pd.bdate_range("2017-02-13", periods=28)
    zn_close = 100.0 * (1 - YIELD_UNIT) ** np.arange(len(dates))
    # 1.52 bp qualifies using the prior 20 observations but fails if today's move is included.
    zn_close[21] = zn_close[20] * (1 + 1.52 * YIELD_UNIT)
    zn_close[22] = 100.0 * (1 - 2 * YIELD_UNIT)
    zn_close[25] = zn_close[22] * (1 - 5 * YIELD_UNIT)
    es_close = np.where(np.arange(len(dates)) < 21, 2_000.0, 1_960.0)
    am = _bars(dates, np.full(len(dates), 100.0), "ZN", time(7))
    pm = _bars(dates, zn_close, "ZN", time(15))
    # Force the 15:00 C1 fallback and add prices in the bars starting at both deadlines.
    fallback = pm["session_date"].eq(dates[22])
    pm = pm.assign(ts=pm["ts"].where(~fallback, pm["ts"] - pd.Timedelta(minutes=13)))
    decoys = pd.concat([am, _bars(dates, zn_close, "ZN", time(15))]).assign(
        ts=lambda f: f["ts"] + pd.Timedelta(minutes=1), close=5_000.0
    )
    tape = Tape(
        dates=dates,
        zn=pd.concat([am, pm, decoys], ignore_index=True),
        rolls=pd.concat([_rolls(dates, "ZN"), _rolls(dates, "ES")], ignore_index=True),
    )
    return tape, _bars(dates, es_close, "ES", time(15))


@pytest.fixture
def custody_tape() -> tuple[Tape, pd.DataFrame]:
    """Build a flat custody history followed by one bottom- and one top-quintile event."""
    wednesdays = pd.date_range(end="2017-03-15", periods=162, freq="W-WED")
    levels = np.full(len(wednesdays), 1_000.0)
    levels[-2:] = [900.0, 1_100.0]
    fridays = wednesdays[-2:] + pd.Timedelta(days=2)
    dates = pd.bdate_range(fridays[0], fridays[-1] + pd.Timedelta(days=7))
    zn_close = np.full(len(dates), 100.0)
    zn_close[5] *= 1 - 2 * YIELD_UNIT
    zn_close[10] = zn_close[5] * (1 + 3 * YIELD_UNIT)
    tape = Tape(dates=dates, zn=_bars(dates, zn_close, "ZN", time(7)), rolls=_rolls(dates, "ZN"))
    return tape, pd.DataFrame({"observation_date": wednesdays, "WMTSECL1": levels})


def _after_roll(tape: Tape, on: pd.Series) -> tuple[pd.DataFrame, pd.DataFrame]:
    rolls = tape.rolls.assign(front_symbol=tape.rolls["front_symbol"].mask(on, "ZNM7"))
    changed_dates = rolls.loc[on, "session_date"]
    zn = tape.zn.assign(
        symbol=tape.zn["symbol"].mask(tape.zn["session_date"].isin(changed_dates), "ZNM7")
    )
    return zn, rolls


def _corrupt(bars: pd.DataFrame, after: pd.Timestamp) -> pd.DataFrame:
    future = bars["ts"] + pd.Timedelta(minutes=1) > after
    return bars.assign(close=bars["close"].where(~future, bars["close"] * 1.4))


def test_ftq_marks_and_three_sessions(ftq_tape: tuple[Tape, pd.DataFrame]) -> None:
    """FTQ uses both strict close cutoffs and captures the next session's signed move."""
    tape, es = ftq_tape
    ledger = ftq_ledger(es, tape.zn, tape.rolls, COST_BP).set_index("hypothesis")
    assert ledger.index.tolist() == ["H1", "S1"]
    assert ledger["status"].tolist() == ["traded", "traded"]
    assert ledger["position"].tolist() == [-1, -1]
    assert ledger["gross_bp"].tolist() == pytest.approx([2.0, 5.0])
    assert ledger["net_bp"].tolist() == pytest.approx([1.75, 4.75])
    assert ledger["path_0_bp"].tolist() == [0.0, 0.0]
    assert ledger.loc["S1", "exit_session"] == tape.dates[25]
    assert ledger["available_at"].dt.tz_convert(NY).dt.time.tolist() == [time(15)] * 2
    assert ledger["entry_ts"].dt.tz_convert(NY).dt.time.tolist() == [time(7), time(15)]


def test_ftq_detects_switch_and_switch_back(ftq_tape: tuple[Tape, pd.DataFrame]) -> None:
    """Treat a front switch as a boundary even if both endpoints reuse an ID and symbol."""
    tape, es = ftq_tape
    switched = tape.rolls["root"].eq("ZN") & tape.rolls["session_date"].eq(tape.dates[23])
    zn, rolls = _after_roll(tape, switched)
    ledger = ftq_ledger(es, zn, rolls, COST_BP).set_index("hypothesis")
    assert ledger.attrs["signal_pairs_skipped_roll"] == 2
    assert ledger["status"].tolist() == ["traded", "roll"]
    assert ledger["path_4_roll"].tolist() == [True, True]
    assert ledger["path_4_bp"].isna().all()


def test_ftq_restarts_the_trailing_window_after_roll(ftq_tape: tuple[Tape, pd.DataFrame]) -> None:
    """The event cannot borrow pre-roll returns to meet the 20-change warmup."""
    tape, es = ftq_tape
    switched = tape.rolls["root"].eq("ZN") & tape.rolls["session_date"].ge(tape.dates[19])
    zn, rolls = _after_roll(tape, switched)
    ledger = ftq_ledger(es, zn, rolls, COST_BP)
    assert ledger.empty
    assert ledger.attrs["signal_pairs_skipped_roll"] == 1


def test_custody_weekly_hold_and_dst(custody_tape: tuple[Tape, pd.DataFrame]) -> None:
    """Use Wednesday's release on Friday and hold exactly to the next Friday across DST."""
    tape, custody = custody_tape
    ledger = custody_ledger(custody, tape.zn, tape.rolls, COST_BP).set_index("hypothesis")
    assert ledger.index.tolist() == ["H1", "S1"]
    assert ledger["status"].tolist() == ["traded", "traded"]
    assert ledger["position"].tolist() == [-1, 1]
    assert ledger["gross_bp"].tolist() == pytest.approx([2.0, 3.0])
    assert ledger["net_bp"].tolist() == pytest.approx([1.75, 2.75])
    assert ledger["path_5_bp"].tolist() == pytest.approx([2.0, 3.0])
    assert ledger.loc["H1", "available_at"] == pd.Timestamp("2017-03-09 21:30", tz=UTC)
    assert ledger.loc["H1", "entry_ts"] == pd.Timestamp("2017-03-10 12:00", tz=UTC)
    assert ledger.loc["H1", "exit_ts"] == pd.Timestamp("2017-03-17 11:00", tz=UTC)


def test_custody_counts_roll_and_missing_mark(custody_tape: tuple[Tape, pd.DataFrame]) -> None:
    """Keep the weekly intent and mark an unusable exit without shifting to a different day."""
    tape, custody = custody_tape
    zn, rolls = _after_roll(tape, tape.rolls["session_date"].ge(tape.dates[5]))
    zn = zn.loc[zn["session_date"].ne(tape.dates[10])]
    ledger = custody_ledger(custody, zn, rolls, COST_BP)
    assert ledger["status"].tolist() == ["roll", "missing_mark"]
    assert ledger["position"].tolist() == [-1, 1]
    assert ledger["gross_bp"].isna().all()


def test_custody_zero_history_does_not_warm_up(custody_tape: tuple[Tape, pd.DataFrame]) -> None:
    """Require 156 valid prior changes, even with zero-filled weeks in the extract."""
    tape, custody = custody_tape
    custody = custody.assign(WMTSECL1=custody["WMTSECL1"].mask(custody.index == 0, 0.0))
    ledger = custody_ledger(custody, tape.zn, tape.rolls, COST_BP)
    assert ledger.attrs["zero_levels_masked"] == 1
    assert ledger["hypothesis"].tolist() == ["S1"]


def test_ftq_entry_intent_is_causal(ftq_tape: tuple[Tape, pd.DataFrame]) -> None:
    """Impulse and exit prices may change after entry while earlier FTQ intent stays fixed."""
    tape, es = ftq_tape
    baseline = ftq_ledger(es, tape.zn, tape.rolls, COST_BP)
    for cutoff in baseline["entry_ts"]:
        changed = ftq_ledger(_corrupt(es, cutoff), _corrupt(tape.zn, cutoff), tape.rolls, COST_BP)
        assert_frame_equal(
            changed.loc[changed["entry_ts"].le(cutoff), INTENT],
            baseline.loc[baseline["entry_ts"].le(cutoff), INTENT],
        )


def test_custody_entry_intent_is_causal(custody_tape: tuple[Tape, pd.DataFrame]) -> None:
    """Corrupt prices after each Friday entry and check its position and clock."""
    tape, custody = custody_tape
    baseline = custody_ledger(custody, tape.zn, tape.rolls, COST_BP)
    for cutoff in baseline["entry_ts"]:
        changed = custody_ledger(custody, _corrupt(tape.zn, cutoff), tape.rolls, COST_BP)
        assert_frame_equal(
            changed.loc[changed["entry_ts"].le(cutoff), INTENT],
            baseline.loc[baseline["entry_ts"].le(cutoff), INTENT],
        )


def test_assert_causal_ftq_feature(ftq_tape: tuple[Tape, pd.DataFrame]) -> None:
    """Check FTQ decisions under both corruption and truncation of the feature series."""
    tape, es = ftq_tape
    zn = tape.zn.loc[(tape.zn["ts"].dt.tz_convert(NY).dt.hour == 14)].set_index("session_date")
    aligned = pd.DataFrame(
        {
            "es_close": es["close"].to_numpy(),
            "zn_close": zn["close"].reindex(tape.dates).to_numpy(),
            "es_segment": 1,
            "zn_segment": 1,
        },
        index=_clock(tape.dates, time(15)),
    )
    assert_causal(lambda data: _ftq_signal(data)["position"], aligned)


def test_assert_causal_custody_feature(custody_tape: tuple[Tape, pd.DataFrame]) -> None:
    """Check that future releases cannot enter the historical weekly quintiles."""
    _, custody = custody_tape
    clock = _clock(custody["observation_date"] + pd.Timedelta(days=1), time(16, 30))
    weekly = custody.rename(columns={"WMTSECL1": "holdings_usd_millions"}).set_axis(clock)
    assert_causal(_custody_signal, weekly[["holdings_usd_millions"]], cut_points=12)


def test_nw_uses_session_spacing() -> None:
    """Skip the covariance pair when trades are farther apart than the hold."""
    values = pd.Series([1.0, 2.0, 0.0])
    assert _nw_se(values, pd.Series([0, 1, 5]), 1) == pytest.approx(np.sqrt(2) / 3)
    assert _nw_se(values, pd.Series([0, 1, 2]), 1) == pytest.approx(1 / 3)
