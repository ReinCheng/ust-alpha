"""Known-answer tests of the L0 batch-31 MMF397-1 screen (screener C).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b31c``. Synthetic data, plus two
``localdata`` checks that the readers stop before the 2025-01-01 seal.
"""

import importlib.util
import math
import sys
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import windows
from ustalpha.data import cash
from ustalpha.screen.windows import HoldoutSealedError


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b31c.py")
    spec = importlib.util.spec_from_file_location("l0b31c_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _weekdays(start: date, n: int) -> list[date]:
    out, day = [], start
    while len(out) < n:
        if day.weekday() < 5:
            out.append(day)
        day += timedelta(days=1)
    return out


def test_crossing_date_is_397_days_before_maturity() -> None:
    """X is maturity minus 397 calendar days."""
    assert M.crossing_date(date(2019, 2, 28)) == date(2018, 1, 27)
    assert (date(2021, 1, 31) - M.crossing_date(date(2021, 1, 31))).days == 397


def test_event_clock_counts_fedinvest_sessions() -> None:
    """s0 is the first session on or after X; entry and exits count sessions."""
    sessions = _weekdays(date(2018, 1, 1), 60)
    full = frozenset(sessions)
    x = date(2018, 1, 27)  # Saturday: s0 is Monday 29 January
    clock = M.event_clock(sessions, full, x)
    assert clock.s0 == date(2018, 1, 29)
    p = sessions.index(clock.s0)
    assert clock.entry == sessions[p - 10]
    assert clock.due_h1 == sessions[p + 5]
    assert clock.due_s2 == clock.s0


def test_event_clock_moves_early_close_entry_back_and_reports_edges() -> None:
    """An early-close entry moves back; window edges are reported."""
    sessions = _weekdays(date(2018, 1, 1), 40)
    p = 20
    early = sessions[p - 10]
    clock = M.event_clock(sessions, frozenset(sessions) - {early}, sessions[p])
    assert clock.entry == sessions[p - 11]
    assert M.event_clock(sessions, frozenset(sessions), sessions[5]) == "entry before window"
    assert M.event_clock(sessions, frozenset(sessions), sessions[-3]) == "exit after window"
    late = sessions[-1] + timedelta(days=5)
    assert M.event_clock(sessions, frozenset(sessions), late) == "s0 after window"


def test_neighbour_skips_half_month_and_breaks_ties_by_youngest_issue() -> None:
    """The 25-day rule and the youngest-issue tie break."""
    master = pd.DataFrame(
        {
            "cusip": ["C7Y", "C5Y", "C2Y", "MID", "OLD", "TIPS"],
            "security_type": ["note", "note", "note", "note", "note", "tips"],
            "maturity": pd.to_datetime(
                ["2021-01-31", "2021-01-31", "2021-01-31", "2021-02-15", "2020-12-31", "2021-02-28"]
            ),
            "issue_date": pd.to_datetime(
                ["2014-01-31", "2016-01-31", "2019-01-31", "2018-02-15", "2018-12-31", "2016-02-28"]
            ),
            "call_date": pd.NaT,
        }
    )
    nominal = M.nominal_master(master)
    assert "TIPS" not in set(nominal["cusip"])
    # c matures 2021-02-28: 2021-02-15 is 13 days earlier (too close); 2021-01-31 ties three ways
    assert M.neighbour_candidates(nominal, date(2021, 2, 28)) == ("C2Y", "C5Y", "C7Y")
    assert M.neighbour_candidates(nominal, date(2021, 1, 31)) == ("OLD",)
    assert M.neighbour_candidates(nominal, date(2020, 12, 1)) == ()


def test_nearest_bill_excludes_cmb_and_short_bills_and_ties_earlier() -> None:
    """CMBs and bills maturing before the exit are not hedges."""
    bills = pd.DataFrame(
        {
            "cusip": ["B1", "B2", "B3", "CMB", "SHORT"],
            "maturity": [
                date(2020, 1, 20),
                date(2020, 2, 9),
                date(2020, 1, 2),
                date(2020, 1, 30),
                date(2019, 2, 1),
            ],
        }
    )
    target = date(2020, 1, 30)
    assert M.nearest_bill(bills, target, date(2019, 3, 1), frozenset({"CMB"})) == "B1"
    assert M.nearest_bill(bills, target, date(2019, 3, 1), frozenset()) == "CMB"
    assert M.nearest_bill(bills.iloc[:0], target, date(2019, 3, 1), frozenset()) is None


def test_cluster_stats_date_level_and_cr1() -> None:
    """Date-level t and CR1 clustered t against hand calculations."""
    values = np.array([1.0, 3.0, 2.0, 6.0])
    groups = ["a", "a", "b", "c"]
    out = M.cluster_stats(values, groups)
    by = np.array([2.0, 2.0, 6.0])
    assert out["dates"] == 3
    assert out["mean_per_event"] == pytest.approx(by.mean())
    assert out["t_dates"] == pytest.approx(by.mean() / (by.std(ddof=1) / math.sqrt(3)))
    resid = values - values.mean()
    sums = np.array([resid[0] + resid[1], resid[2], resid[3]])
    se = math.sqrt(3 / 2 * float(sums @ sums)) / 4
    assert out["t_cr1"] == pytest.approx(values.mean() / se)


@dataclass
class _FakeMarket:
    sessions: tuple[date, ...]
    settlement: pd.Series


def test_specials_fee_is_ten_bp_act360_per_financed_night() -> None:
    """The specials stress charges 10 bp a year per financed night."""
    sessions = (date(2019, 1, 3), date(2019, 1, 4), date(2019, 1, 7))
    settle = pd.Series(
        pd.to_datetime(["2019-01-04", "2019-01-07", "2019-01-08"]), index=pd.Index(sessions)
    )
    carry = M.specials_carry(_FakeMarket(sessions=sessions, settlement=settle), ["N1", "N1"])
    assert carry.soma is not None
    assert list(carry.soma.columns) == ["N1"]
    nights = np.array([0, 3, 1])
    expected = nights * 0.001 / 360
    assert carry.soma["N1"].to_numpy() == pytest.approx(expected)


def test_near_month_end_window() -> None:
    """Two sessions either side of a month's last session."""
    sessions = _weekdays(date(2019, 1, 21), 15)  # Jan 31 is a Thursday
    assert M.near_month_end(sessions, date(2019, 1, 29))
    assert M.near_month_end(sessions, date(2019, 2, 1))
    assert not M.near_month_end(sessions, date(2019, 1, 24))


def test_gate_sample_labels() -> None:
    """Gate rows carry the sample they are judged on."""
    assert M.gate_sample("validation_mde") == "development"
    assert M.gate_sample("net_val_positive") == "validation"
    assert M.gate_sample("recent_net_positive") == "recent"
    assert M.gate_sample("t") == "development"


def _summary(mean: float, t: float, sd: float, years: dict[str, float]) -> dict[str, object]:
    return {
        "trades": 150,
        "net": {"mean_per_event": mean, "t_dates": t, "sd_dates": sd},
        "daily": {"t_floor": t},
        "gross_over_round_trip": 10.0,
        "by_year": {k: {"net_bp_per_event": v} for k, v in years.items()},
    }


def test_l0_gates_known_answers() -> None:
    """MDE and year-sign gates on synthetic summaries."""
    good = _summary(1.0, 2.5, 2.0, {"2018": 1.0, "2019": -0.1, "2020": 0.5})
    gates = M.l0_gates(good, 48)
    assert all(gates.values())
    weak = _summary(0.3, 2.5, 2.0, {"2018": 1.0, "2019": -0.1, "2020": -0.5})
    gates = M.l0_gates(weak, 48)
    assert not gates["validation_mde"]  # 2 x 2 / sqrt(48) = 0.58 > 0.3
    assert not gates["sign_2_of_3_years"]


def test_seal_guards() -> None:
    """Nothing on or after 2025-01-01 and no holdout sample can be read."""
    assert M.assert_sealed([date(2024, 12, 31)], "x") == date(2024, 12, 31)
    with pytest.raises(AssertionError):
        M.assert_sealed([date(2024, 12, 31), date(2025, 1, 2)], "x")
    with pytest.raises(HoldoutSealedError):
        windows.window("holdout")
    with pytest.raises(HoldoutSealedError):
        windows.check_dates([date(2025, 1, 2)], "recent")


@pytest.mark.localdata
def test_readers_stop_before_2025() -> None:
    """The recent window's readers stop at 2024-12-31."""
    if not any(cash.FEDINVEST_DIR.glob("year=2024/*.parquet")):
        pytest.skip("FedInvest table not available")
    prices = windows.read_cash_prices(sample="recent")
    assert pd.DatetimeIndex(prices["date"]).max() < pd.Timestamp(M.SEAL)
    assert pd.DatetimeIndex(prices["date"]).min() >= pd.Timestamp(2023, 1, 1)
    assert len(M.cmb_set(date(2024, 12, 31))) > 0
