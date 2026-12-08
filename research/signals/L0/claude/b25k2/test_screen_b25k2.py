"""Known-answer tests of the L0 batch-25 card K2 FLYCASH-1 screen (Claude agent).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b25k2``. Synthetic data only.
"""

import importlib.util
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv.curve import NSS


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b25k2.py")
    spec = importlib.util.spec_from_file_location("l0b25k2_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _sessions(n: int) -> list[date]:
    return list(pd.bdate_range("2018-01-02", periods=n).date)


# ------------------------------------------------------------------ par yields


def test_par_yield_of_flat_curve_is_semiannual_equivalent() -> None:
    """A flat continuous curve has par yield 2(exp(r/2)-1) at every maturity."""
    fit = NSS(tau1=1.0, tau2=5.0, beta_pct=np.array([3.0, 0.0, 0.0, 0.0]))
    expected = 200 * (np.exp(0.03 / 2) - 1)
    for t in (2, 5, 10, 30):
        assert M.par_yield_pct(fit, float(t)) == pytest.approx(expected, abs=1e-12)


def test_par_yield_prices_a_bond_at_par_on_a_sloped_curve() -> None:
    """A bond paying the fitted par coupon prices at 100 on the same curve."""
    fit = NSS(tau1=1.5, tau2=6.0, beta_pct=np.array([4.0, -2.0, 1.5, -1.0]))
    for t in (2.0, 5.0, 10.0, 30.0):
        c = M.par_yield_pct(fit, t)
        times = np.arange(1, int(2 * t) + 1) / 2
        flows = np.full(len(times), c / 2)
        flows[-1] += 100
        price = fit.prices(times[None, :], flows[None, :])[0]
        assert price == pytest.approx(100, abs=1e-10)
    # upward sloping curve: par yields rise with maturity
    ys = [M.par_yield_pct(fit, t) for t in (2.0, 5.0, 10.0, 30.0)]
    assert ys == sorted(ys)


def test_par_yield_rejects_odd_maturity() -> None:
    """Par maturities must be whole coupon periods."""
    fit = NSS(tau1=1.0, tau2=5.0, beta_pct=np.array([3.0, 0.0, 0.0, 0.0]))
    with pytest.raises(ValueError, match="half a year"):
        M.par_yield_pct(fit, 2.3)


def test_fly_definition() -> None:
    """Fly = 2 x body - wings, in bp."""
    par = pd.DataFrame({"y2": [1.0], "y5": [2.0], "y10": [2.5], "y30": [3.5]})
    assert M.fly_bp(par, M.FLIES[0]).iloc[0] == pytest.approx(100 * (4.0 - 1.0 - 2.5))
    assert M.fly_bp(par, M.FLIES[1]).iloc[0] == pytest.approx(100 * (5.0 - 2.0 - 3.5))


# ------------------------------------------------------------------ weights


@pytest.mark.parametrize("side", [1, -1])
def test_fly_weights_are_dv01_neutral_with_body_twice_each_wing(side: int) -> None:
    """Leg DV01s sum to zero, body is 2x each wing, signs match the side."""
    dv01 = M.leg_dv01_usd(side)
    assert dv01.sum() == pytest.approx(0.0)
    assert abs(dv01[1]) == pytest.approx(2 * abs(dv01[0]))
    assert abs(dv01[0]) == pytest.approx(3000.0)
    assert abs(dv01[2]) == pytest.approx(3000.0)
    futures_dv01 = [38.0, 45.0, 78.0]  # USD per contract
    n = M.contracts(side, futures_dv01)
    # contract DV01 x count sums to zero (futures DV01 is long-price, opposite to yield)
    assert float(np.dot(n, futures_dv01)) == pytest.approx(0.0, abs=1e-9)
    # side +1 = long fly yield = long wings, short body futures
    assert np.sign(n).tolist() == [side, -side, side]


def test_order_cost_units_uses_body_at_twice_the_wing_size() -> None:
    """The body order is costed at 6k and counts twice per unit."""

    class Flat:
        def __init__(self, c: float) -> None:
            self.c = c

        def order_cost_bp(self, k: float) -> float:
            return self.c * k

    costs = {"ZT": Flat(1.0), "ZF": Flat(10.0), "ZN": Flat(100.0)}
    out = M.order_cost_units(M.FLIES[0], costs)
    assert out.tolist() == pytest.approx([3.0, 2 * 60.0, 300.0])


# ------------------------------------------------------------------ z and causality


def test_rolling_z_excludes_today_and_is_causal() -> None:
    """The z-score uses t-60..t-1 only; future values never change the past."""
    rng = np.random.default_rng(1)
    x = pd.Series(rng.normal(size=150))
    z = M.rolling_z(x)
    hist = x.iloc[60:120]
    assert z.iloc[120] == pytest.approx((x.iloc[120] - hist.mean()) / hist.std(ddof=1))
    assert z.iloc[:50].isna().all()
    y = x.copy()
    y.iloc[100:] += 50.0
    pd.testing.assert_series_equal(M.rolling_z(y).iloc[:100], z.iloc[:100])


def _futures(days: list[date], px: np.ndarray, dv01: float = 50.0) -> pd.DataFrame:
    frame = pd.DataFrame(
        {
            "mark_px": px,
            "roll_out": False,
            "next_px": np.nan,
            "dv01_bp": dv01,
            "symbol": "X",
            "next_symbol": None,
        },
        index=pd.Index(days),
    )
    return frame.assign(prev_px=frame["mark_px"].shift(1))


def _market(n: int, seed: int = 3) -> tuple[list[date], dict[str, pd.DataFrame]]:
    days = _sessions(n)
    rng = np.random.default_rng(seed)
    futures = {
        root: _futures(days, 110 + np.cumsum(rng.normal(scale=0.1, size=n)))
        for root in ("ZT", "ZF", "ZN")
    }
    return days, futures


def test_engine_known_answer_one_trade() -> None:
    """One hand-computed trade: gross, costs and net."""
    days, futures = _market(30)
    z = pd.Series(1.0, index=days)
    z.iloc[5] = 2.5  # sell fly yield: long body, short wings
    z.iloc[8] = 0.3  # band exit at session 8
    costs = np.array([0.1, 0.4, 0.1])
    book = M.run_fly(M.FLIES[0], z, sessions=days, full=days, futures=futures, leg_costs=costs)
    assert len(book.trades) == 1
    trade = book.trades[0]
    assert (trade.entry, trade.exit, trade.side, trade.reason) == (days[5], days[8], -1, "band")
    leg = {
        r: 100 * (f["mark_px"].iloc[8] - f["mark_px"].iloc[5]) / 50.0 for r, f in futures.items()
    }
    expected = -1 * (leg["ZT"] - 2 * leg["ZF"] + leg["ZN"])
    assert trade.daily["gross_bp"].sum() == pytest.approx(expected)
    assert trade.daily["cost_bp"].sum() == pytest.approx(2 * costs.sum())
    assert book.daily["net_bp"].sum() == pytest.approx(expected - 2 * costs.sum())


def test_engine_time_exit_crossing_and_no_same_day_reentry() -> None:
    """Time exit after 10 sessions, mean crossing exit, no same-day re-entry."""
    days, futures = _market(40)
    z = pd.Series(3.0, index=days)  # always beyond +2
    z.iloc[:2] = np.nan
    book = M.run_fly(
        M.FLIES[0], z, sessions=days, full=days, futures=futures, leg_costs=np.zeros(3)
    )
    first, second = book.trades[:2]
    assert first.entry == days[2]
    assert first.exit == days[12]
    assert first.reason == "time"
    assert second.entry == days[13]  # not on the exit session
    z2 = pd.Series(0.0, index=days)
    z2.iloc[3] = -2.4
    z2.iloc[4] = 1.2  # crosses the mean without touching the band
    crossed = M.run_fly(
        M.FLIES[0], z2, sessions=days, full=days, futures=futures, leg_costs=np.zeros(3)
    ).trades[0]
    assert (crossed.side, crossed.exit, crossed.reason) == (1, days[4], "crossed")


def test_engine_skips_entries_without_in_window_time_exit() -> None:
    """Entries whose time exit falls outside the window are not taken."""
    days, futures = _market(20)
    z = pd.Series(0.0, index=days)
    z.iloc[15] = 2.5
    book = M.run_fly(
        M.FLIES[0], z, sessions=days, full=days, futures=futures, leg_costs=np.zeros(3)
    )
    assert not book.trades
    assert book.skipped[M.OUTSIDE] == 1


def test_engine_decisions_are_causal() -> None:
    """Changing z and prices after a date leaves earlier trades and P&L unchanged."""
    days, futures = _market(60, seed=9)
    rng = np.random.default_rng(4)
    z = pd.Series(rng.normal(scale=1.6, size=60), index=days)
    base = M.run_fly(
        M.FLIES[0], z, sessions=days, full=days, futures=futures, leg_costs=np.full(3, 0.05)
    )
    cut = 35
    z2 = z.copy()
    z2.iloc[cut:] = pd.Series(rng.normal(scale=3.0, size=60 - cut), index=days[cut:])
    futures2 = {r: f.copy() for r, f in futures.items()}
    for f in futures2.values():
        f.loc[f.index[cut:], "mark_px"] += 5.0
        f["prev_px"] = f["mark_px"].shift(1)
    other = M.run_fly(
        M.FLIES[0], z2, sessions=days, full=days, futures=futures2, leg_costs=np.full(3, 0.05)
    )
    done = [t for t in base.trades if t.exit < days[cut]]
    assert done
    assert [(t.entry, t.exit, t.side) for t in done] == [
        (t.entry, t.exit, t.side) for t in other.trades[: len(done)]
    ]
    pd.testing.assert_frame_equal(base.daily.iloc[:cut], other.daily.iloc[:cut])


def test_causal_ctd_dv01_ignores_rows_released_after_1530() -> None:
    """DV01 uses only rows released by 15:30; on a tie, the later session's row."""
    days = _sessions(3)
    frame = _futures(days, np.array([110.0, 110.1, 110.2]))
    at = [M.windows.ny_clock([d], 13)[0] for d in days]
    # EOD rows are released at 13:00 the next day: a tie with that day's survey row
    late = [M.windows.ny_clock([d], 13)[0] + pd.Timedelta(days=1) for d in days]
    table = pd.DataFrame(
        {
            "root": "ZN",
            "symbol": "X",
            "session_date": [*days, *days],
            "available_at": [*at, *late],
            "futures_dv01_usd": [70.0, 71.0, 72.0, 99.0, 98.0, 97.0],
        }
    )
    dv01 = M.causal_ctd_dv01(frame, table, "ZN")
    assert dv01.tolist() == pytest.approx([70.0 / 100_000 * 10_000, 7.1, 7.2])
