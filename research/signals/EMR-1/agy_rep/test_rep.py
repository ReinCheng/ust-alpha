"""Synthetic known-answer unit tests for EMR-1 H1 blind replication (rep.py)."""

import datetime as dt
import math
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))

import rep


def _utc_ts(day: dt.date, hhmm: str) -> pd.Timestamp:
    """Convert a New York local date and HH:MM string to a UTC Timestamp."""
    hour, minute = (int(x) for x in hhmm.split(":"))
    return pd.Timestamp(
        dt.datetime(day.year, day.month, day.day, hour, minute),
        tz=rep.NY_TZ,
    ).tz_convert("UTC")


def _make_es_day_bars(
    day: dt.date,
    inst_id: int,
    symbol: str,
    *,
    first_open: float,
    mark_1454: float,
    mark_1554: float,
    last_close: float,
) -> list[dict[str, object]]:
    """Build minimal synthetic ES 1-minute bars for one New York session."""
    return [
        {
            "ts": _utc_ts(day, "07:00"),
            "session_date": day,
            "instrument_id": inst_id,
            "symbol": symbol,
            "open": first_open,
            "high": first_open,
            "low": first_open,
            "close": first_open,
            "volume": 100,
        },
        {
            "ts": _utc_ts(day, "14:54"),
            "session_date": day,
            "instrument_id": inst_id,
            "symbol": symbol,
            "open": mark_1454,
            "high": mark_1454,
            "low": mark_1454,
            "close": mark_1454,
            "volume": 100,
        },
        {
            "ts": _utc_ts(day, "15:54"),
            "session_date": day,
            "instrument_id": inst_id,
            "symbol": symbol,
            "open": mark_1554,
            "high": mark_1554,
            "low": mark_1554,
            "close": mark_1554,
            "volume": 100,
        },
        {
            "ts": _utc_ts(day, "15:59"),
            "session_date": day,
            "instrument_id": inst_id,
            "symbol": symbol,
            "open": last_close,
            "high": last_close,
            "low": last_close,
            "close": last_close,
            "volume": 100,
        },
    ]


def _make_zf_bar(
    day: dt.date,
    hhmm: str,
    inst_id: int,
    symbol: str,
    price: float,
    *,
    is_front: bool,
) -> dict[str, object]:
    """Build one synthetic ZF 1-minute bar."""
    return {
        "ts": _utc_ts(day, hhmm),
        "session_date": day,
        "instrument_id": inst_id,
        "symbol": symbol,
        "open": price,
        "high": price,
        "low": price,
        "close": price,
        "volume": 50,
        "is_front": is_front,
    }


def test_es_chained_return_drops_only_roll_overnight_gap() -> None:
    """Chained ES return drops old last_close -> new first_open and ignores end last_close."""
    d0 = dt.date(2020, 11, 30)
    d1 = dt.date(2020, 12, 11)
    d2 = dt.date(2020, 12, 14)
    d3 = dt.date(2020, 12, 31)

    es_day = pd.DataFrame(
        [
            {
                "session_date": d0,
                "instrument_id": 10,
                "first_open": 99.0,
                "last_close": 101.0,
                "mark_15": 100.0,
            },
            {
                "session_date": d1,
                "instrument_id": 10,
                "first_open": 102.0,
                "last_close": 110.0,
                "mark_15": 108.0,
            },
            # Contract switches from 10 to 20 on d2 with a huge basis jump (110 -> 200)
            {
                "session_date": d2,
                "instrument_id": 20,
                "first_open": 200.0,
                "last_close": 205.0,
                "mark_15": 204.0,
            },
            {
                "session_date": d3,
                "instrument_id": 20,
                "first_open": 210.0,
                "last_close": 9999.0,  # after 14:54 mark; must NOT enter return
                "mark_15": 220.0,
            },
        ]
    ).set_index("session_date")

    ret = rep.compute_es_chained_return(es_day, d0, d3, "mark_15")
    # Leg 1 (id 10): 110 / 100 = 1.10; Leg 2 (id 20): 220 / 200 = 1.10 -> 1.21 - 1 = 0.21
    assert math.isclose(ret, 0.21, rel_tol=1e-12, abs_tol=1e-12)


def test_lookup_contract_tick_uses_id_symbol_and_date() -> None:
    """Tick lookup disambiguates reused instrument_ids and decade-reused symbols."""
    inst = pd.DataFrame(
        [
            {
                "instrument_id": 100,
                "raw_symbol": "OPT1",
                "min_price_increment": 0.5,
                "first_seen": pd.Timestamp("2015-01-01"),
                "last_seen": pd.Timestamp("2025-01-01"),
            },
            {
                "instrument_id": 100,
                "raw_symbol": "ZFH1",
                "min_price_increment": 0.015625,
                "first_seen": pd.Timestamp("2010-01-01"),
                "last_seen": pd.Timestamp("2011-03-31"),
            },
            {
                "instrument_id": 100,
                "raw_symbol": "ZFH1",
                "min_price_increment": 0.0078125,
                "first_seen": pd.Timestamp("2020-01-01"),
                "last_seen": pd.Timestamp("2021-03-31"),
            },
        ]
    )
    assert rep.lookup_contract_tick(inst, 100, "ZFH1", dt.date(2011, 2, 28)) == 0.015625
    assert rep.lookup_contract_tick(inst, 100, "ZFH1", dt.date(2021, 2, 26)) == 0.0078125
    with pytest.raises(ValueError, match="Expected unique tick"):
        rep.lookup_contract_tick(inst, 100, "ZFH1", dt.date(2016, 1, 1))


def test_nw_t_stat_matches_known_formula() -> None:
    """Verify Bartlett-weighted Newey-West t with lag max(floor(4*(T/100)^(2/9)), 2)."""
    vals = np.array([2.0, -1.0, 3.0, 1.0, 2.0, 0.0, 4.0, -1.0, 2.0, 3.0], dtype=np.float64)
    n = len(vals)
    lag = max(math.floor(4.0 * (n / 100.0) ** (2.0 / 9.0)), 2)
    assert lag == 2
    e = vals - vals.mean()
    s = float(e @ e) / n
    s += 2.0 * (1.0 - 1.0 / 3.0) * float(e[1:] @ e[:-1]) / n
    s += 2.0 * (1.0 - 2.0 / 3.0) * float(e[2:] @ e[:-2]) / n
    expected = float(vals.mean() / math.sqrt(s / n))
    assert math.isclose(rep.nw_t_stat(vals), expected, rel_tol=1e-12, abs_tol=1e-12)


def _build_roll_and_clock_switch_fixture() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Construct synthetic ZF, ES, and instrument frames across the Dec 2020 / Jan 2021 switch."""
    d_nov = dt.date(2020, 11, 30)
    d_dec_e = dt.date(2020, 12, 31)
    d_jan_e1 = dt.date(2021, 1, 4)
    d_jan_e = dt.date(2021, 1, 29)
    d_feb_e1 = dt.date(2021, 2, 1)

    es_df = pd.DataFrame(
        [
            *_make_es_day_bars(
                d_nov,
                1,
                "ESZ0",
                first_open=100.0,
                mark_1454=100.0,
                mark_1554=100.0,
                last_close=100.0,
            ),
            # Dec 2020: ES up at 14:54 (110 > 100 -> short ZF)
            *_make_es_day_bars(
                d_dec_e,
                1,
                "ESZ0",
                first_open=109.0,
                mark_1454=110.0,
                mark_1554=112.0,
                last_close=113.0,
            ),
            # Jan 2021 (16:00 clock): down at 15:54 (100 < 112 -> long), up at 14:54 (115 > 110)
            *_make_es_day_bars(
                d_jan_e,
                1,
                "ESZ0",
                first_open=105.0,
                mark_1454=115.0,
                mark_1554=100.0,
                last_close=120.0,
            ),
            *_make_es_day_bars(
                d_feb_e1,
                1,
                "ESZ0",
                first_open=120.0,
                mark_1454=125.0,
                mark_1554=125.0,
                last_close=125.0,
            ),
        ]
    )

    zf_df = pd.DataFrame(
        [
            _make_zf_bar(d_nov, "15:00", 10, "ZFZ0", 120.0, is_front=True),
            _make_zf_bar(d_nov, "16:00", 10, "ZFZ0", 120.0, is_front=True),
            # Dec 31: ZFZ0 is front, ZFH1 is second; roll happens on Jan 4 (E+1)
            _make_zf_bar(d_dec_e, "15:00", 10, "ZFZ0", 121.0, is_front=True),
            _make_zf_bar(d_dec_e, "15:00", 20, "ZFH1", 100.0, is_front=False),
            _make_zf_bar(d_dec_e, "16:00", 10, "ZFZ0", 121.0, is_front=True),
            _make_zf_bar(d_dec_e, "16:00", 20, "ZFH1", 100.5, is_front=False),
            # Jan 4 (E+1 for Dec 2020): ZFH1 is now front; trade uses ZFH1 15:00 (100 -> 99.5)
            _make_zf_bar(d_jan_e1, "10:00", 20, "ZFH1", 99.7, is_front=True),
            _make_zf_bar(d_jan_e1, "15:00", 20, "ZFH1", 99.5, is_front=True),
            _make_zf_bar(d_jan_e1, "16:00", 20, "ZFH1", 99.4, is_front=True),
            # Jan 29 (E for Jan 2021 at 16:00 clock): ZFH1 front
            _make_zf_bar(d_jan_e, "15:00", 20, "ZFH1", 100.0, is_front=True),
            _make_zf_bar(d_jan_e, "16:00", 20, "ZFH1", 100.0, is_front=True),
            # Feb 1 (E+1 for Jan 2021): ZFH1 moves 100 -> 100.20 (10:00) -> 100.41 (16:00)
            _make_zf_bar(d_feb_e1, "10:00", 20, "ZFH1", 100.20, is_front=True),
            _make_zf_bar(d_feb_e1, "15:00", 20, "ZFH1", 100.10, is_front=True),
            _make_zf_bar(d_feb_e1, "16:00", 20, "ZFH1", 100.41, is_front=True),
            _make_zf_bar(d_feb_e1, "16:30", 20, "ZFH1", 105.00, is_front=True),
        ]
    )

    inst_df = pd.DataFrame(
        [
            {
                "instrument_id": 20,
                "raw_symbol": "ZFH1",
                "min_price_increment": 0.0078125,
                "first_seen": pd.Timestamp("2020-01-01"),
                "last_seen": pd.Timestamp("2021-03-31"),
            }
        ]
    )
    return zf_df, es_df, inst_df


def test_roll_at_entry_clock_switch_pnl_and_causality() -> None:
    """End-to-end synthetic check: roll on E+1, clock switch, P&L, 10:00 split, causality."""
    zf_df, es_df, inst_df = _build_roll_and_clock_switch_fixture()
    desk_rt_bp = 0.10
    market = rep.prepare_market_data(zf_df, es_df)
    trades, exclusions, _ = rep.run_h1_trades(market, inst_df, desk_rt_bp, [(2020, 12), (2021, 1)])
    assert not exclusions
    assert len(trades) == 2

    t_dec, t_jan = trades
    assert t_dec.clock_ny == "15:00"
    assert t_dec.contract_symbol == "ZFH1"
    assert t_dec.rolled_at_entry is True
    assert t_dec.side == -1
    expected_dec_gross = -1.0 * 1e4 * (99.5 / 100.0 - 1.0) / rep.ZF_DURATION
    assert math.isclose(t_dec.gross_bp, expected_dec_gross, rel_tol=1e-12)
    assert math.isclose(t_dec.net_bp, expected_dec_gross - desk_rt_bp, rel_tol=1e-12)
    assert math.isclose(
        t_dec.gross_before_10_bp, -1.0 * 1e4 * (99.7 / 100.0 - 1.0) / rep.ZF_DURATION, rel_tol=1e-12
    )
    assert math.isclose(
        t_dec.gross_after_10_bp, -1.0 * 1e4 * (99.5 / 99.7 - 1.0) / rep.ZF_DURATION, rel_tol=1e-12
    )

    assert t_jan.clock_ny == "16:00"
    assert t_jan.side == 1
    assert t_jan.mark_1455_1555_disagree is True
    assert math.isclose(t_jan.gross_bp, 10.0, rel_tol=1e-12)
    expected_tick_cost = (1e4 * 0.0078125 / 100.0 + 1e4 * 2.50 / (1000.0 * 100.0)) / rep.ZF_DURATION
    assert math.isclose(t_jan.tick_v1_cost_bp, expected_tick_cost, rel_tol=1e-12)
    assert math.isclose(
        0.5 * (t_dec.h1_minus_b_bp + t_jan.h1_minus_b_bp), t_jan.gross_bp, rel_tol=1e-12
    )

    # Causality self-check on future-corrupted bars
    causality = rep.run_causality_self_check(zf_df, es_df, inst_df, desk_rt_bp, trades)
    assert causality["passed"] is True
    assert causality["all_trades_checked"] == 2
    assert causality["max_abs_gross_bp_diff"] == 0.0
    assert causality["max_abs_net_bp_diff"] == 0.0


def test_missing_front_of_next_session_at_e_excludes_with_reason() -> None:
    """If front(E+1) has no mark on E, the month is excluded with a clear reason."""
    d_oct = dt.date(2020, 10, 30)
    d_nov = dt.date(2020, 11, 30)
    d_dec1 = dt.date(2020, 12, 1)

    es_df = pd.DataFrame(
        [
            *_make_es_day_bars(
                d_oct,
                1,
                "ESZ0",
                first_open=100.0,
                mark_1454=100.0,
                mark_1554=100.0,
                last_close=100.0,
            ),
            *_make_es_day_bars(
                d_nov,
                1,
                "ESZ0",
                first_open=101.0,
                mark_1454=102.0,
                mark_1554=102.0,
                last_close=102.0,
            ),
        ]
    )
    zf_df = pd.DataFrame(
        [
            _make_zf_bar(d_oct, "15:00", 10, "ZFZ0", 120.0, is_front=True),
            _make_zf_bar(d_nov, "15:00", 10, "ZFZ0", 120.5, is_front=True),
            # Front switches to 20 on d_dec1, but 20 had NO 15:00 bar on d_nov
            _make_zf_bar(d_dec1, "15:00", 20, "ZFH1", 120.0, is_front=True),
        ]
    )
    inst_df = pd.DataFrame(
        [
            {
                "instrument_id": 20,
                "raw_symbol": "ZFH1",
                "min_price_increment": 0.0078125,
                "first_seen": pd.Timestamp("2020-01-01"),
                "last_seen": pd.Timestamp("2021-03-31"),
            }
        ]
    )
    market = rep.prepare_market_data(zf_df, es_df)
    trades, exclusions, _ = rep.run_h1_trades(market, inst_df, 0.1, [(2020, 11)])
    assert len(trades) == 0
    assert len(exclusions) == 1
    assert "missing_mark_at_E" in exclusions[0].reason
