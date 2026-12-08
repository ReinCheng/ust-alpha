"""Known-answer tests of the L0 batch-33 cash screen (screener C).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b33c``. Synthetic data, plus one
``localdata`` check that the readers stop before the 2025-01-01 seal.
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
from ustalpha.data import cash
from ustalpha.screen.windows import HoldoutSealedError


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b33c.py")
    spec = importlib.util.spec_from_file_location("l0b33c_claude_run", path)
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


def test_offset_counts_price_dates() -> None:
    """X+k counts from the first session on or after X; X-1 is the last session before X."""
    s = _weekdays(date(2019, 3, 4), 20)  # Monday
    saturday = date(2019, 3, 9)
    assert M.offset(s, saturday, 0) == date(2019, 3, 11)
    assert M.offset(s, saturday, 5) == date(2019, 3, 18)
    assert M.offset(s, saturday, -1) == date(2019, 3, 8)
    assert M.offset(s, date(2019, 3, 12), -1) == date(2019, 3, 11)
    assert M.offset(s, s[-1], 1) is None
    assert M.offset(s, s[-1] + timedelta(days=3), -1) is None  # beyond the window: no due date
    assert M.offset(s, s[0] - timedelta(days=3), 2) is None


def test_entry_session_skips_early_close_and_non_sessions() -> None:
    """Entries move forward to the next full session."""
    s = _weekdays(date(2019, 3, 4), 10)
    full = frozenset(s) - {s[2]}
    assert M.entry_session(s, full, s[2]) == s[3]
    assert M.entry_session(s, full, date(2019, 3, 9)) == date(2019, 3, 11)
    assert M.entry_session(s, full, s[0] - timedelta(days=1)) is None


def test_month_end_window_and_spans() -> None:
    """E-3..E of each month, and hold overlap."""
    s = _weekdays(date(2019, 1, 21), 15)  # January 31 2019 is a Thursday
    me = M.month_end_sessions(s)
    assert {date(2019, 1, 28), date(2019, 1, 31)} <= me
    assert date(2019, 1, 25) not in me
    assert M.spans(s, me, date(2019, 1, 22), date(2019, 1, 28))
    assert not M.spans(s, me, date(2019, 1, 21), date(2019, 1, 25))


def _master() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cusip": ["OLD5", "OLD7", "NEW2", "LATE"],
            "maturity": [date(2021, 3, 31)] * 4,
            "issue_date": [
                date(2016, 3, 31),
                date(2014, 3, 31),
                date(2019, 3, 29),
                date(2019, 4, 2),
            ],
        }
    )


def _auctions() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cusip": ["OLD5", "OLD7", "OLD7", "NEW2", "LATE"],
            "issue_date": pd.to_datetime(
                ["2016-03-31", "2014-03-31", "2016-05-31", "2019-03-29", "2019-04-02"]
            ),
            "auction_date": pd.to_datetime(
                ["2016-03-28", "2014-03-27", "2016-05-26", "2019-03-26", "2019-03-28"]
            ),
            "announcement_date": pd.to_datetime(
                ["2016-03-21", "2014-03-20", "2016-05-19", "2019-03-21", "2019-03-21"]
            ),
            "total_accepted_usd": [40e9, 30e9, 15e9, 40e9, 99e9],
        }
    )


def test_twin_is_largest_outstanding_issued_before() -> None:
    """OLD7 (45bn over two auctions) beats OLD5 (40bn); N and later issues are excluded."""
    got = M.twin(
        _master(), _auctions(), maturity=date(2021, 3, 31), exclude="NEW2", asof=date(2019, 3, 26)
    )
    assert got == "OLD7"
    # Before OLD7's reopening was issued, OLD5 (40bn) is larger than OLD7 (30bn).
    early = M.twin(
        _master(), _auctions(), maturity=date(2021, 3, 31), exclude="NEW2", asof=date(2016, 4, 1)
    )
    assert early == "OLD5"
    none = M.twin(
        _master(), _auctions(), maturity=date(2022, 3, 31), exclude="NEW2", asof=date(2019, 3, 26)
    )
    assert none is None


def test_twin_ties_go_to_cusip_order() -> None:
    """Equal par: CUSIP order."""
    master = pd.DataFrame(
        {
            "cusip": ["B", "A"],
            "maturity": [date(2025, 1, 15)] * 2,
            "issue_date": [date(2015, 1, 15)] * 2,
        }
    )
    auctions = pd.DataFrame(
        {
            "cusip": ["A", "B"],
            "issue_date": pd.to_datetime(["2015-01-15"] * 2),
            "total_accepted_usd": [10e9, 10e9],
        }
    )
    assert (
        M.twin(master, auctions, maturity=date(2025, 1, 15), exclude="X", asof=date(2020, 1, 1))
        == "A"
    )


def test_current_otrs_and_recent_auctions_are_causal() -> None:
    """OTR by issue date; recent auctions only once announced."""
    issues = pd.DataFrame(
        {
            "cusip": ["A2", "B2", "A5"],
            "tenor": [2, 2, 5],
            "issue_date": pd.to_datetime(["2019-02-28", "2019-03-29", "2019-02-28"]),
            "auction_date": pd.to_datetime(["2019-02-25", "2019-03-26", "2019-02-27"]),
        }
    )
    assert M.current_otrs(issues, date(2019, 3, 27)) == frozenset({"A2", "A5"})
    assert M.current_otrs(issues, date(2019, 3, 29)) == frozenset({"B2", "A5"})
    auctions = pd.DataFrame(
        {
            "cusip": ["R1", "R2", "R3"],
            "auction_date": pd.to_datetime(["2019-03-12", "2019-03-20", "2019-05-01"]),
            "announcement_date": pd.to_datetime(["2019-03-07", "2019-03-14", "2019-04-25"]),
        }
    )
    # On 2019-03-13 the R2 auction is not yet announced, so only R1 is excluded.
    assert M.recently_auctioned(auctions, date(2019, 3, 13), frozenset()) == frozenset({"R1"})
    assert M.recently_auctioned(auctions, date(2019, 3, 15), frozenset()) == frozenset({"R1", "R2"})


def _ctx_for_bracket(
    rows: pd.DataFrame, day: date, mode: str = "maturity", duration: float = 0.0
) -> SimpleNamespace:
    return SimpleNamespace(survey={day: rows}, mode=mode, duration={(day, "MAIN"): duration})


def test_bracket_nearest_each_side_ties_and_curve_end() -> None:
    """Nearest shorter and longer; same-maturity ties to CUSIP; single leg at a curve end."""
    day = date(2019, 6, 3)
    rows = pd.DataFrame(
        {
            "cusip": ["L2", "L1", "H1", "H2", "X"],
            "maturity_years": [4.5, 4.5, 5.5, 6.0, 4.9],
            "mod_duration": [4.3, 4.3, 4.6, 5.4, 4.6],
        }
    )
    ctx = _ctx_for_bracket(rows, day)
    main_maturity = day + timedelta(days=round(5.0 * 365.25))
    got = M.bracket(ctx, day, "MAIN", main_maturity, exclude={"X"})
    assert got == (("L1", "H1"), "L1")
    end = M.bracket(ctx, day, "MAIN", day + timedelta(days=round(7 * 365.25)), exclude={"X"})
    assert end == (("H2",), "H2")
    assert M.bracket(_ctx_for_bracket(rows.iloc[:0], day), day, "M", main_maturity, set()) is None


def test_duration_bracket_orders_by_survey_duration() -> None:
    """R19: legs by modified duration, fallback the leg nearer in duration."""
    day = date(2019, 6, 3)
    rows = pd.DataFrame(
        {
            "cusip": ["A", "B", "C", "D"],
            "maturity_years": [4.9, 5.1, 5.2, 4.0],
            "mod_duration": [4.70, 4.60, 4.85, 3.70],
        }
    )
    ctx = _ctx_for_bracket(rows, day, mode="duration", duration=4.68)
    got = M.bracket(ctx, day, "MAIN", day + timedelta(days=1826), exclude=set())
    assert got == (("B", "A"), "A")  # B has the longer maturity but the lower duration


def test_size_weights_clip_and_need_twelve_previous() -> None:
    """The weight is clip(ratio / median of the 12 previous ratios, 0, 2)."""
    rows = []
    for k in range(14):
        auction = pd.Timestamp(2018, 1, 10) + pd.DateOffset(months=k)
        offering = 30e9 if k == 13 else 5e9
        rows.append((f"R{k}", auction, auction - pd.Timedelta(days=6), offering, True))
    table = pd.DataFrame(
        rows,
        columns=["cusip", "auction_date", "announcement_date", "offering_amt_usd", "reopening"],
    )
    # Prior accepted par of every R is its own original auction: add one per R.
    originals = pd.DataFrame(
        {
            "cusip": [f"R{k}" for k in range(14)],
            "auction_date": [pd.Timestamp(2017, 6, 1)] * 14,
            "announcement_date": [pd.Timestamp(2017, 5, 25)] * 14,
            "offering_amt_usd": [10e9] * 14,
            "reopening": [False] * 14,
        }
    )
    table = pd.concat([table, originals], ignore_index=True).assign(total_accepted_usd=10e9)
    w = M.size_weights(table)
    assert "R11|2018-12-10" not in w  # only 11 previous reopenings
    assert w["R12|2019-01-10"] == pytest.approx(1.0)  # 0.5 / median 0.5
    assert w["R13|2019-02-10"] == pytest.approx(2.0)  # 3.0 / 0.5 = 6, capped at 2


def test_cluster_stats_known_answer() -> None:
    """Date means first, then the t across dates."""
    values = np.array([1.0, 3.0, 2.0, -1.0])
    st = M.cluster_stats(values, ["a", "a", "b", "c"])
    assert st["dates"] == 3
    assert st["mean_per_event"] == pytest.approx((2.0 + 2.0 - 1.0) / 3)
    sd = float(np.std([2.0, 2.0, -1.0], ddof=1))
    assert st["t_dates"] == pytest.approx(1.0 / (sd / math.sqrt(3)))
    assert st["mean_per_trade"] == pytest.approx(1.25)


def _summary(mean: float, t: float, sd: float, years: dict[str, float]) -> dict[str, object]:
    return {
        "trades": 150,
        "net": {"mean_per_event": mean, "t_dates": t, "sd_dates": sd},
        "daily": {"t_floor": t},
        "gross_over_round_trip": 10.0,
        "delay_net_bp_per_trade": 0.1,
        "by_year": {
            k: {"net_bp_per_event": v, "daily_net_share_of_total": 0.4} for k, v in years.items()
        },
    }


def test_l0_gates_known_answers() -> None:
    """Power line, MDE and year-sign gates on synthetic summaries."""
    good = _summary(1.0, 2.5, 2.0, {"2018": 1.0, "2019": -0.1, "2020": 0.5})
    assert all(M.l0_gates(good, 48).values())
    weak = _summary(0.3, 2.2, 2.0, {"2018": 1.0, "2019": -0.1, "2020": -0.5})
    gates = M.l0_gates(weak, 48)
    assert gates["t_at_least_2"]
    assert not gates["power_t_at_least_2_45"]
    assert not gates["validation_mde"]  # 2 x 2 / sqrt(48) = 0.58 > 0.3
    assert not gates["sign_and_year_share"]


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
    auctions = M.read_auctions(date(2024, 12, 31))
    assert pd.DatetimeIndex(auctions["auction_date"]).max() < pd.Timestamp(M.SEAL)
