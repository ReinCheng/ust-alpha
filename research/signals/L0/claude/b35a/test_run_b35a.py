"""Known-answer tests of the L0 batch-35 screen A (seal, timing, direction).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b35a``. Synthetic data, plus one
``localdata`` check that the new-file readers stop before the 2025-01-01 seal.
"""

import importlib.util
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import windows
from ustalpha.screen.windows import HoldoutSealedError


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b35a.py")
    spec = importlib.util.spec_from_file_location("l0b35a_claude_run", path)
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


# ------------------------------------------------------------------------------ seal


def test_seal_guards() -> None:
    """Nothing on or after 2025-01-01 and no holdout sample can be read."""
    assert M.assert_sealed([date(2024, 12, 31)], "x") == date(2024, 12, 31)
    with pytest.raises(AssertionError):
        M.assert_sealed([date(2024, 12, 31), date(2025, 1, 2)], "x")
    with pytest.raises(HoldoutSealedError):
        windows.window("holdout")
    with pytest.raises(HoldoutSealedError):
        windows.check_dates([date(2025, 1, 2)], "recent")


def _ops_csv(path: Path) -> Path:
    path.write_text(
        "# source: synthetic\n"
        "operationId,auctionStatus,operationType,operationDate,settlementDate,releaseTime,"
        "closeTime,maturityRangeStart,maturityRangeEnd,operationDirection,"
        "totalParAmtSubmitted,totalParAmtAccepted\n"
        "A,Results,Outright Coupon Purchase,2020-03-02,2020-03-03,10:00,10:30,"
        "2022-01-01,2024-06-30,P,1,2000000000\n"
        "B,Results,Outright TIPS Purchase,2020-03-03,2020-03-04,10:00,10:30,"
        "2022-01-01,2024-06-30,P,1,2000000000\n"
        "C,Results,Outright Coupon Purchase,2024-12-31,2025-01-02,10:00,10:30,"
        "2022-01-01,2024-06-30,P,1,50000000\n"
        "D,Results,Outright Coupon Purchase,2025-01-06,2025-01-07,10:00,10:30,"
        "2026-01-01,2027-06-30,P,1,50000000\n",
        encoding="utf-8",
    )
    return path


def test_operation_reader_filters_the_seal_first(tmp_path: Path) -> None:
    """Rows dated 2025+ never leave the reader, even when a later end date is asked for."""
    path = _ops_csv(tmp_path / "ops.csv")
    ops = M.read_operations(date(2026, 12, 31), path)
    assert list(ops["op_id"]) == ["A", "C"]  # TIPS dropped, 2025 dropped
    assert max(ops["day"]) < M.SEAL
    assert ops.loc[0, "close_min"] == 10 * 60 + 30
    assert ops.loc[0, "lo"] == date(2022, 1, 1)
    dev = M.read_operations(date(2020, 12, 31), path)
    assert list(dev["op_id"]) == ["A"]


def test_strips_reader_filters_the_seal_first(tmp_path: Path) -> None:
    """MSPD rows dated 2025+ are dropped before use; amounts become USD."""
    path = tmp_path / "strips.csv"
    path.write_text(
        "# source: synthetic\n"
        "record_date,cusip,security_class2_desc,portion_stripped_amt,outstanding_amt\n"
        "2024-11-30,P1,912828AA1,100,1000\n"
        "2024-12-31,P1,912828AA1,110,1000\n"
        "2025-01-31,P1,912828AA1,500,1000\n",
        encoding="utf-8",
    )
    got = M.read_strips(date(2030, 1, 1), path)
    assert len(got) == 2
    assert max(got["record_date"]) == date(2024, 12, 31)
    assert got["stripped_usd"].iloc[1] == pytest.approx(110e3)


# ------------------------------------------------------------------------------ timing


def test_offset_and_entry_sessions() -> None:
    """X+k from the first session on or after X; X-1 the last before X; early closes skipped."""
    s = _weekdays(date(2019, 3, 4), 20)
    assert M.offset(s, date(2019, 3, 9), 0) == date(2019, 3, 11)
    assert M.offset(s, date(2019, 3, 12), -1) == date(2019, 3, 11)
    assert M.offset(s, s[-1], 1) is None
    full = frozenset(s) - {s[2]}
    assert M.entry_session(s, full, s[2]) == s[3]
    assert M.entry_session(s, full, s[0] - timedelta(days=1)) is None


def test_sixth_business_day_of_month() -> None:
    """MSPD for month m is usable from the 6th price date of m+1 (R10)."""
    s = _weekdays(date(2019, 1, 28), 40)
    assert M.nth_session_of_month(s, 2019, 2, 6) == date(2019, 2, 8)
    assert M.nth_session_of_month(s, 2019, 2, 25) is None  # February has 20 weekdays
    assert M.nth_session_of_month(s, 2019, 1, 2) is None  # calendar starts late in January
    window = _weekdays(date(2018, 1, 2), 10)  # a window that opens on the first business day
    assert M.nth_session_of_month(window, 2018, 1, 6) == date(2018, 1, 9)


def test_previous_exclusion_respects_release_time() -> None:
    """An E listing counts only once public by 13:00 of the decision day (R7)."""
    results = pd.DataFrame(
        {
            "op_id": ["o1", "o2", "o3"],
            "day": [date(2020, 6, 1), date(2020, 6, 3), date(2020, 6, 3)],
            "release_min": [600, 600, 14 * 60],
            "cusip": ["A", "B", "A"],
            "included": [False, False, True],
            "accepted_usd": [0.0, 0.0, 1e8],
        }
    )
    assert M.previous_excluded(results, date(2020, 6, 2)) == frozenset({"A"})
    # On 2020-06-03 B's 10:00 E listing is public; A's 14:00 re-inclusion is not yet.
    assert M.previous_excluded(results, date(2020, 6, 3)) == frozenset({"A", "B"})
    # A day later the latest listing of A is I.
    assert M.previous_excluded(results, date(2020, 6, 4)) == frozenset({"B"})


def test_recent_auctions_are_causal() -> None:
    """Recent auctions exclude a CUSIP only once the auction is announced."""
    auctions = pd.DataFrame(
        {
            "cusip": ["R1", "R2"],
            "auction_date": pd.to_datetime(["2019-03-12", "2019-03-20"]),
            "announcement_date": pd.to_datetime(["2019-03-07", "2019-03-14"]),
        }
    )
    assert M.recently_auctioned(auctions, date(2019, 3, 13), frozenset()) == frozenset({"R1"})
    assert M.recently_auctioned(auctions, date(2019, 3, 15), frozenset()) == frozenset({"R1", "R2"})


# ------------------------------------------------------------------------------ direction


def _pool(maturities: dict[str, date]) -> pd.DataFrame:
    return pd.DataFrame({"cusip": list(maturities), "maturity": list(maturities.values())})


def test_edge_sets_inside_outside_and_neighbour_rule() -> None:
    """Lo edge: inside at or above lo, outside below it, nearest first; covered ones removed."""
    lo, hi = date(2022, 8, 31), date(2025, 2, 15)
    pool = _pool(
        {
            "IN1": date(2022, 9, 30),
            "IN0": date(2022, 8, 31),
            "OUT1": date(2022, 8, 15),
            "OUT2": date(2022, 5, 31),
            "FAR": date(2021, 12, 31),
        }
    )
    ins, outs = M.edge_sets(pool, edge=lo, side="lo", lo=lo, hi=hi, covered=())
    assert ins == ["IN0", "IN1"]
    assert outs == ["OUT1", "OUT2"]
    covered = [(date(2022, 8, 1), date(2022, 8, 30))]
    _, outs2 = M.edge_sets(pool, edge=lo, side="lo", lo=lo, hi=hi, covered=covered)
    assert outs2 == ["OUT2"]
    hi_pool = _pool({"A": date(2025, 2, 15), "B": date(2025, 2, 28), "C": date(2024, 11, 15)})
    ins3, outs3 = M.edge_sets(hi_pool, edge=hi, side="hi", lo=lo, hi=hi, covered=())
    assert ins3 == ["A", "C"]
    assert outs3 == ["B"]
    assert M.edge_shortfall(2, 2, 0, 1) == "outside set emptied by the d-1..d+1 operation rule"
    assert M.edge_shortfall(0, 2, 2, 1) == "inside set too small"
    assert not M.edge_shortfall(1, 1, 1, 1)


def test_heavy_and_zero_sets() -> None:
    """H: top third by share, share >= 0.5%, accepted > 0; Z: zero accepted (R9)."""
    rows = pd.DataFrame(
        {
            "cusip": list("ABCDEF"),
            "accepted_usd": [9e8, 4e8, 1e8, 0.0, 0.0, 3e8],
            "share": [0.020, 0.010, 0.002, 0.0, 0.0, 0.004],
        }
    )
    heavy, zero = M.heavy_and_zero(rows)
    assert list(heavy["cusip"]) == ["A", "B"]  # ceil(6/3) = 2; F is below 0.5%
    assert set(zero["cusip"]) == {"D", "E"}
    pool = pd.DataFrame(
        {
            "cusip": ["Z2", "Z1", "Z3"],
            "maturity": [date(2024, 5, 1), date(2024, 5, 1), date(2027, 1, 1)],
        }
    )
    assert M.nearest_by_maturity(pool, date(2024, 4, 1), max_days=365) == "Z1"  # tie: CUSIP
    assert M.nearest_by_maturity(pool.iloc[2:], date(2024, 4, 1), max_days=365) is None


def test_net_stripping_sign_reopening_and_three_month_sum() -> None:
    """NS = change in stripped / outstanding; reopened months give NaN; NS3 needs 3 valid months."""
    months = pd.period_range("2019-01", periods=5, freq="M")
    strips = pd.DataFrame(
        {
            "month": list(months) * 2,
            "cusip": ["X"] * 5 + ["Y"] * 5,
            "stripped_usd": [100, 110, 120, 125, 105, 50, 50, 40, 40, 40],
            "outstanding_usd": [1000] * 5 + [1000, 1000, 2000, 2000, 2000],
        }
    )
    ns = M.net_stripping(strips, {"X", "Y"}).set_index(["cusip", "month"])
    assert ns.loc[("X", months[1]), "ns"] == pytest.approx(0.010)
    assert ns.loc[("X", months[4]), "ns"] == pytest.approx(-0.020)
    assert math.isnan(ns.loc[("X", months[0]), "ns"])
    assert math.isnan(ns.loc[("Y", months[2]), "ns"])  # reopened (outstanding changed)
    assert ns.loc[("X", months[3]), "ns3"] == pytest.approx(0.025)
    assert math.isnan(ns.loc[("Y", months[4]), "ns3"])  # month 2 invalid inside the window


def test_spread_change_sign() -> None:
    """Long main, short leg: the spread change is positive when the main richens."""
    days = [date(2020, 1, 2), date(2020, 1, 3)]
    market = SimpleNamespace(
        cash_marks={
            "IN": pd.DataFrame({"yield_pct": [1.50, 1.48]}, index=days),
            "OUT": pd.DataFrame({"yield_pct": [1.45, 1.45]}, index=days),
        }
    )
    trade = SimpleNamespace(
        entry=SimpleNamespace(side=1, cusip="IN", entry_day=days[0]),
        cash_legs=(SimpleNamespace(name="OUT", share=1.0),),
    )
    assert M.spread_change(market, trade, days[1]) == pytest.approx(2.0)


def test_unit_stats_and_weights() -> None:
    """Units weighted 1/n within each unit; CR1 cluster t by date."""
    evs = [
        SimpleNamespace(unit="a", cluster=date(2020, 1, 2)),
        SimpleNamespace(unit="a", cluster=date(2020, 1, 2)),
        SimpleNamespace(unit="b", cluster=date(2020, 1, 3)),
    ]
    w = M.unit_weights(evs)
    assert list(w) == [0.5, 0.5, 1.0]
    vals, _ = M._per_unit(w * np.array([2.0, 4.0, 1.0]), evs)
    assert vals == pytest.approx([3.0, 1.0])
    st = M.unit_stats([3.0, 1.0, 2.0], [1, 2, 2])
    assert st["mean"] == pytest.approx(2.0)
    assert st["clusters"] == 2
    resid_sums = np.array([1.0, -1.0])
    se = math.sqrt(2 / 1 * float(resid_sums @ resid_sums)) / 3
    assert st["t_cr1"] == pytest.approx(2.0 / se)


def _summary(mean: float, t: float, years: dict[str, float]) -> dict[str, object]:
    return {
        "trades": 150,
        "net": {"mean": mean, "t_cr1": t, "se_cr1": mean / t, "clusters": 100.0},
        "daily": {"t_floor": t},
        "gross_over_round_trip": 10.0,
        "delay": {"net_bp": 0.1},
        "by_year": {
            k: {"net_bp_per_event": v, "daily_net_share_of_total": 0.4} for k, v in years.items()
        },
    }


def test_l0_gates_known_answers() -> None:
    """Power line, MDE and year-sign gates on synthetic summaries."""
    good = _summary(1.0, 3.0, {"2018": 1.0, "2019": -0.1, "2020": 0.5})
    assert all(M.l0_gates(good, {"clusters": 64.0}).values())
    weak = _summary(0.3, 2.2, {"2019": 1.0, "2020": -0.5})
    gates = M.l0_gates(weak, {"clusters": 10.0})
    assert gates["t_at_least_2"]
    assert not gates["power_t_at_least_2_45"]
    assert not gates["validation_mde"]  # 2 x 0.136 x sqrt(10) = 0.86 > 0.3
    assert not gates["sign_and_year_share"]  # 2018 has no units, so only one positive year


@pytest.mark.localdata
def test_new_file_readers_stop_before_2025() -> None:
    """The real operation, result and MSPD files are cut at 2024-12-31 or earlier."""
    if not M.OPS_SUMMARY.exists() or not M.MSPD_STRIPS.exists():
        pytest.skip("new free files not available")
    for end in (date(2024, 12, 31), date(2030, 1, 1)):
        assert max(M.read_operations(end)["day"]) < M.SEAL
        assert max(M.read_results(end)["day"]) < M.SEAL
        assert max(M.read_strips(end)["record_date"]) < M.SEAL
