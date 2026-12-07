"""Synthetic timing, scope and arithmetic checks for GAM-1."""

import math
from datetime import UTC, date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from gam1 import (
    HOLD_MIN,
    Rule,
    Tape,
    black76_gamma,
    build_tape,
    decisions,
    event_days,
    execute,
    gamma_rank,
    large_move_threshold,
    morning_gamma,
    prior_volatility,
    summarize_mechanism,
    summarize_rule,
)

from ustalpha.eval.lookahead import assert_causal


def _oi_row(
    received_at: str,
    *,
    trade_date: date = date(2018, 3, 9),
    expiry: str = "2018-03-23 19:00",
    oi: int = 10,
    strike: float = 100.0,
    underlying_id: int = 1,
    settle: float = 100.0,
    settle_at: str = "2018-03-09 21:00",
    series: str = "OZNH8",
    option_root: str = "OZN",
    side: str = "C",
) -> dict[str, object]:
    return {
        "trade_date": trade_date,
        "available_at": pd.Timestamp(received_at, tz=UTC),
        "option_root": option_root,
        "series": series,
        "expiry_at": pd.Timestamp(expiry, tz=UTC),
        "underlying": f"ZN{underlying_id}",
        "underlying_id": underlying_id,
        "strike_px": strike,
        "side": side,
        "open_interest": oi,
        "future_settle_px": settle,
        "future_settle_at": pd.Timestamp(settle_at, tz=UTC),
    }


def test_black76_gamma_known_value() -> None:
    """Match the analytic ATM gamma for 100 points, 20% vol and a quarter year."""
    gamma = black76_gamma(np.array([100.0]), np.array([100.0]), np.array([0.25]), 0.20)
    assert gamma[0] == pytest.approx(0.0398443914094764, abs=1e-14)


def test_morning_oi_and_settlement_cutoffs() -> None:
    """Enforce strict 08:00 NY receipt, each series' underlying and expiry endpoints."""
    session = pd.DatetimeIndex(["2018-03-12"], tz=UTC)
    cutoff = pd.Timestamp("2018-03-12 12:00", tz=UTC)  # 08:00 after DST starts.
    rows = [
        _oi_row("2018-03-12 11:59"),
        _oi_row("2018-03-12 12:00", oi=100_000),
        _oi_row("2018-03-12 12:01", strike=101.0, oi=100_000),
        _oi_row(
            "2018-03-12 11:30",
            trade_date=date(2018, 3, 12),
            oi=20,
            settle=150.0,
            settle_at="2018-03-12 12:00",
            side="P",
        ),
        _oi_row(
            "2018-03-12 11:58",
            expiry="2018-04-26 19:00",
            underlying_id=2,
            strike=120,
            settle=120,
            series="ZN4J8",
            option_root="ZN4",
        ),
        _oi_row(
            "2018-03-12 11:58", expiry="2018-03-13 00:00", oi=100_000, series="X0"
        ),  # Same local date.
        _oi_row("2018-03-12 11:58", expiry="2018-04-27 19:00", oi=100_000, series="X46"),
        _oi_row(
            "2018-03-12 11:50",
            expiry="2018-03-13 19:00",
            series="WN1H8",
            underlying_id=3,
            settle_at="2018-03-12 12:30",
        ),
    ]
    actual = morning_gamma(pd.DataFrame(rows), pd.Series([0.2], index=session)).iloc[0]
    years = np.array(
        [
            (pd.Timestamp(expiry, tz=UTC) - cutoff).total_seconds() / (365.0 * 86_400)
            for expiry in ("2018-03-23 19:00", "2018-04-26 19:00")
        ]
    )
    futures = np.array([100.0, 120.0])
    expected = np.sum(
        np.array([30.0, 10.0]) * black76_gamma(futures, futures, years, 0.2) * futures**2 * 10.0
    )
    assert actual["gamma_usd"] == pytest.approx(expected)
    assert actual["series"] == 2
    assert actual["weekly_series"] == 1
    assert actual["option_rows"] == 3
    assert actual["rows_without_settle"] == 1


def test_gamma_feature_causal() -> None:
    """Corrupt and truncate future OI while preserving past morning gamma."""
    published = pd.date_range("2018-01-08 12:00", periods=15, freq="D", tz=UTC)
    feeds = pd.DataFrame({"oi_input": np.linspace(1.0, 30.0, len(published))}, index=published)

    def feature(frame: pd.DataFrame) -> pd.Series:
        available = pd.DatetimeIndex(frame.index)
        inputs = pd.DataFrame(
            [
                _oi_row(
                    ts.strftime("%Y-%m-%d %H:%M"),
                    trade_date=(ts - pd.Timedelta(days=1)).date(),
                    expiry="2018-02-05 20:00",
                    oi=round(100.0 * abs(value)),
                )
                for ts, value in zip(available, frame["oi_input"].to_numpy(), strict=True)
            ]
        )
        vol = pd.Series(0.20, index=available.normalize())
        return morning_gamma(inputs, vol)["gamma_usd"].set_axis(available + pd.Timedelta(hours=1))

    assert_causal(feature, feeds)


def test_rank_uses_prior_valid_sessions_only() -> None:
    """Require 200 prior observations and discard observations beyond the 250-session cap."""
    idx = pd.date_range("2017-01-01", periods=300, tz=UTC)
    gamma = pd.Series(np.arange(1.0, 301.0), index=idx)
    gamma.iloc[50] = np.nan
    gamma.iloc[201] = 100.0
    gamma.iloc[-1] = 35.0
    rank = gamma_rank(gamma)
    assert math.isnan(rank.iloc[200])
    assert rank.iloc[201] == pytest.approx(99 / 200)
    assert rank.iloc[-1] == 0.0
    assert_causal(lambda data: gamma_rank(data["gamma"]), gamma.to_frame("gamma"))


def test_move_threshold_uses_prior_sessions_only() -> None:
    """Use absolute returns, require 40 past values and cap history at 60 sessions."""
    idx = pd.date_range("2017-01-01", periods=70, tz=UTC)
    moves = pd.Series(np.arange(1.0, 71.0) * (-1.0) ** np.arange(70), index=idx)
    threshold = large_move_threshold(moves)
    assert math.isnan(threshold.iloc[39])
    assert threshold.iloc[[40, 60, 61]].to_list() == [41.0, 61.0, 63.0]
    assert_causal(lambda data: large_move_threshold(data["r60"]), moves.to_frame("r60"))


def _tape(n: int = 68) -> Tape:
    idx = pd.date_range("2017-01-03", periods=n, freq="B", tz=UTC)
    slopes_bp = np.where(np.arange(n) < 60, 1.0, 3.0)
    minute_return = slopes_bp[:, None] * np.arange(1441) * (-6.3 / 10_000 / 60)
    close_px = 100.0 * np.exp(minute_return)
    return Tape(front_id=pd.Series(1, index=idx), close_px=close_px)


def test_prior_volatility_is_causal_no_cross_roll_returns() -> None:
    """Exclude the current mark and keep the roll level jump out of volatility."""
    idx = pd.date_range("2017-01-03", periods=33, freq="B", tz=UTC)
    px = 100.0 * np.exp(np.cumsum(np.arange(33) / 10_000))
    px[25:] *= 1.1
    frame = pd.DataFrame({"px": px, "id": np.where(np.arange(33) < 25, 1, 2)}, index=idx)

    def feature(data: pd.DataFrame) -> pd.Series:
        grid = np.full((len(data), 1441), np.nan)
        grid[:, 900] = np.abs(data["px"].to_numpy()) + 1.0
        return prior_volatility(Tape(front_id=data["id"], close_px=grid))

    assert_causal(feature, frame)
    logged = np.log(px + 1.0)
    known = np.diff(logged)[5:25]
    assert feature(frame).iloc[26] == pytest.approx(known[:-1].std(ddof=1) * math.sqrt(252.0))


def test_bar_start_aligns_to_next_minute() -> None:
    """A 10:59 NY start has a close available at 11:00 NY."""
    rolls = pd.DataFrame({"session_date": [date(2018, 3, 12)], "front_id": [42]})
    bars = pd.DataFrame(
        {
            "session_date": [date(2018, 3, 12)],
            "ts": [pd.Timestamp("2018-03-12 14:59", tz=UTC)],
            "close": [103.0],
            "instrument_id": [42],
        }
    )
    tape = build_tape(bars, rolls)
    assert math.isnan(tape.close_px[0, 659])
    assert tape.close_px[0, 660] == 103.0


def test_entry_exit_yield_sign_and_single_position() -> None:
    """Use c+1 and c+61 exactly and block the adjacent decision on each fill."""
    tape = _tape(61)
    tape.close_px[-1, 661] = 100.8
    tape.close_px[-1, 721] = 100.5
    hi = pd.Series(0.9, index=tape.front_id.index)
    high = execute(tape, decisions(tape, hi, set(), set()), Rule.HIGH_FADE, 0.1)
    assert high.ledger["clock_minute"].to_list() == [660, 780]
    assert high.ledger["r60_sign"].to_list() == [1, 1]
    gross = 10_000.0 / 6.3 * math.log(100.5 / 100.8)
    assert high.ledger["net_bp"].iloc[0] == pytest.approx(gross - 0.1)
    assert high.path_bp[0, 0] == 0.0
    assert high.path_bp[0, HOLD_MIN] == pytest.approx(gross)
    lo = hi * 0.1
    low = execute(tape, decisions(tape, lo, set(), set()), Rule.LOW_FOLLOW, 0.1)
    assert low.ledger["clock_minute"].to_list() == [660, 780]
    assert low.ledger["gross_bp"].iloc[0] == pytest.approx(-gross)


def test_exclusions_and_gap_boundaries() -> None:
    """Apply each scheduled, tape and roll exclusion with exact gap limits."""
    tape = _tape()
    days = pd.DatetimeIndex(tape.front_id.index)
    tape.close_px[62, 13 * 60 + 16 :] = np.nan
    tape.front_id.iloc[63:] = 2
    tape.close_px[64, 680:686] = np.nan
    tape.close_px[65, 680:685] = np.nan
    tape.close_px[66, 661] = np.nan
    tape.close_px[67, 600] = np.nan
    ranks = pd.Series(0.9, index=days)
    signal = decisions(tape, ranks, {days[60].date()}, {days[61].date()})
    trades = execute(tape, signal, Rule.HIGH_FADE, 0.1).ledger
    assert trades.groupby("slot")["clock_minute"].agg(list).to_dict() == {
        61: [660],
        64: [780],
        65: [660, 780],
        66: [720, 840],
        67: [720, 840],
    }
    assert tape.close_px[66, 901] > 0  # The 14:00 trade has its registered 15:01 close.


def test_calendar_scope_and_scheduled_flag(tmp_path: Path) -> None:
    """Keep scheduled development events and stop at the date fence."""
    calendar = tmp_path / "events.csv"
    calendar.write_text("date,scheduled\n2018-01-01,0\n2018-01-02,1\n2019-01-01,1\nignored")
    assert event_days(calendar, scheduled_fomc=True) == {date(2018, 1, 2)}


def test_benchmark_and_s2_payoffs() -> None:
    """Include unranked benchmark days and compare fades on the two regime schedules."""
    tape = _tape()
    idx = tape.front_id.index
    ranks = pd.Series(np.nan, index=idx)
    ranks.iloc[[60, 62, 64]] = 0.9
    ranks.iloc[[61, 63, 65]] = 0.1
    inputs = decisions(tape, ranks, set(), set())
    high = execute(tape, inputs, Rule.HIGH_FADE, 0.1)
    low = execute(tape, inputs, Rule.LOW_FOLLOW, 0.1)
    benchmark = execute(tape, inputs, Rule.BENCHMARK, 0.1)
    windows = {"development": range(len(idx))}
    stats = summarize_rule(benchmark, windows)
    s2 = summarize_mechanism(high, low, windows)
    assert stats.windows["development"].n == 16
    assert stats.impulse_path[60]["mean_bp"] == pytest.approx(-3.0)
    assert s2.windows["development"].summary.gross_bp_per_trade == pytest.approx(0.0, abs=1e-12)
    assert s2.impulse_path[60]["n_high"] == s2.impulse_path[60]["n_low"] == 6
