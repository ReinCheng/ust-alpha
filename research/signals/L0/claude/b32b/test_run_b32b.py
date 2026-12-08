"""Known-answer tests of the L0 batch-32 screen B (``run_b32b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b32b -q``. Synthetic data only (no data
tree is read). The tests fix the seal guard, the fill clocks (no fill before the signal is known;
MARGIN-1 never enters before the open-interest publication), the option exposure D, the causal
median and z, the calendars, the bill arithmetic and the ledger statistics.
"""

import importlib.util
import math
import sys
from datetime import date, datetime, time, timedelta
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv.windows import EARLY_CLOSES
from ustalpha.eval import desk_cost
from ustalpha.eval.lookahead import assert_causal


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b32b.py"
    spec = importlib.util.spec_from_file_location("l0b32b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
NY = ZoneInfo("America/New_York")
DAY = date(2014, 5, 23)


def _bars(day: date, rows: list[tuple[str, float, float]]) -> pd.DataFrame:
    """Bars of one contract at New York start times ``HH:MM:SS`` with (close, volume)."""
    ts = [
        pd.Timestamp(datetime.combine(day, time.fromisoformat(hms), tzinfo=NY)).tz_convert("UTC")
        for hms, _, _ in rows
    ]
    return pd.DataFrame(
        {
            "ts": pd.DatetimeIndex(ts),
            "close": [c for _, c, _ in rows],
            "volume": [v for _, _, v in rows],
        }
    )


def test_guard_refuses_sealed_rows() -> None:
    """Any loaded row dated 2025-01-01 or later raises; earlier rows are recorded."""
    R.guard([date(2024, 12, 31)], "probe")
    assert R.LOADED["probe"] == date(2024, 12, 31)
    with pytest.raises(ValueError, match="sealed"):
        R.guard([date(2024, 1, 2), date(2025, 1, 1)], "probe")


def test_last_trade_before_respects_both_bounds() -> None:
    """Last traded bar starting before T, never one starting before the signal time."""
    b = _bars(
        DAY,
        [
            ("14:59:58", 100.0, 5),
            ("15:00:10", 101.0, 2),
            ("15:00:59", 102.0, 0),
            ("15:01:00", 9, 1),
        ],
    )
    p = R.last_trade_before(b, R.ny_ts(DAY, 15, 1), R.ny_ts(DAY, 15))
    assert p == 101.0  # zero-volume bar skipped, the 15:01:00 bar is not "at or before"
    only_early = _bars(DAY, [("14:59:58", 100.0, 5)])
    assert R.last_trade_before(only_early, R.ny_ts(DAY, 15, 1), R.ny_ts(DAY, 15)) is None


def test_vwap_proxy_known_answer() -> None:
    """Volume-weighted close of 14:59:30-14:59:59 bars; bars outside the window ignored."""
    b = _bars(
        DAY,
        [
            ("14:59:29", 50.0, 100),
            ("14:59:30", 100.0, 1),
            ("14:59:59", 103.0, 2),
            ("15:00:00", 0, 9),
        ],
    )
    p = R.vwap_proxy(b, R.ny_ts(DAY, 14, 59, 30), R.ny_ts(DAY, 15))
    assert p == pytest.approx((100 * 1 + 103 * 2) / 3)


def test_itm_exposure_drops_strikes_within_one_tick() -> None:
    """Calls below and puts above the proxy count; |K - proxy| <= tick is dropped."""
    opts = pd.DataFrame(
        {
            "cp": ["C", "C", "C", "P", "P", "P"],
            "strike": [120.0, 125.0, 126.0, 125.0, 130.0, 124.0],
            "oi": [10.0, 1000.0, 7.0, 500.0, 3.0, 11.0],
        }
    )
    d = R.itm_exposure(opts, 125.01, 1 / 64)
    assert d == pytest.approx(10.0 - 3.0)


def test_previous_median_excludes_the_current_value() -> None:
    """The median uses the previous n values only and needs all of them."""
    s = pd.Series([1.0, -2.0, 3.0, 100.0])
    m = R.previous_median(s, 3)
    assert math.isnan(m.iloc[2])
    assert m.iloc[3] == pytest.approx(2.0)


def test_zscore_previous_is_causal_and_known() -> None:
    """Z at t uses only earlier eligible values (assert_causal) and matches a direct formula."""
    rng = np.random.default_rng(1)
    idx = pd.date_range("2012-01-02", periods=120, freq="B", tz="UTC")
    data = pd.DataFrame({"x": rng.normal(size=120)}, index=idx)

    def fn(df: pd.DataFrame) -> pd.Series:
        return R.zscore_previous(df["x"], pd.Series(True, index=df.index), 20)

    assert_causal(fn, data)
    z = fn(data)
    h = data["x"].iloc[30:50]
    assert z.iloc[50] == pytest.approx((data["x"].iloc[50] - h.mean()) / h.std(ddof=1))
    elig = pd.Series(True, index=idx)
    elig.iloc[49] = False
    z2 = R.zscore_previous(data["x"], elig, 20)
    h2 = data["x"].iloc[[*range(29, 49)]]
    assert z2.iloc[50] == pytest.approx((data["x"].iloc[50] - h2.mean()) / h2.std(ddof=1))


@pytest.mark.parametrize("seconds", [0, 1, 22, 59])
def test_first_minute_fill_never_before_oi(seconds: int) -> None:
    """MARGIN-1 entry: the first traded minute starting at or after T rounded up (ruling 3)."""
    rows = [(f"10:{m:02d}:00", 100.0 + m, 1.0) for m in range(30)]
    b = _bars(DAY, rows)
    t = R.ny_ts(DAY, 10, 5, seconds)
    p, t0 = R.first_minute_fill(b, t, R.ny_ts(DAY, 14, 59))
    assert t0 >= t
    assert p == 105.0 + (1 if seconds else 0)


def test_mark_1500_uses_1459_bar_then_falls_back() -> None:
    """The 15:00 mark is the close of the bar starting 14:59, else the last 14:xx bar."""
    b = _bars(DAY, [("14:10:00", 1.0, 1), ("14:59:00", 2.0, 1), ("15:00:00", 3.0, 1)])
    assert R.mark_1500(b, DAY) == 2.0
    assert R.mark_1500(b.iloc[[0, 2]], DAY) == 1.0


def test_move_bp_units_and_sign() -> None:
    """Price up 0.063% at D 6.3 is +1 bp of yield for a long."""
    assert R.move_bp(100.0, 100.063, 6.3) == pytest.approx(1.0)
    assert R.move_bp(100.0, 99.937, 6.3) == pytest.approx(-1.0)


def test_tick_stress_known_answer() -> None:
    """One ZN tick at price 125 and D 6.3 plus USD 1.25 per contract, per 3k unit."""
    contracts = 3000 / (0.1 * 125 * 6.3)
    expect = (1 / 64) / 125 * 1e4 / 6.3 + 1.25 * contracts / 3000
    assert R.tick_stress_bp(125.0, 1 / 64, 6.3) == pytest.approx(expect)


def test_sifma_rule_matches_the_audited_list() -> None:
    """The rule-generated early closes equal the cashrv list for 2018-2024."""
    rule = R.sifma_early_closes(range(2018, 2025))
    assert sorted(rule) == sorted(EARLY_CLOSES)
    assert date(2012, 11, 23) in R.sifma_early_closes([2012])


def test_roll_window_zn_and_zt() -> None:
    """[FND - 10 bdays, LTD]: ZN ends 7 bdays before the last bday; ZT on the last bday."""
    bdays = [d.date() for d in pd.bdate_range("2012-01-02", "2012-04-30")]
    zn = R.roll_windows("ZN", bdays)
    w = next(w for w in zn if w[1].month == 3)
    assert w == (date(2012, 2, 15), date(2012, 3, 21))
    zt = R.roll_windows("ZT", bdays)
    assert any(w == (date(2012, 2, 15), date(2012, 3, 30)) for w in zt)


def test_bill_yield_and_dv01() -> None:
    """MMY round trip and DV01 equal to a finite difference of the price."""
    p, n = 99.5, 91
    y = R.bill_mmy(p, n)
    assert 100 / (1 + y / 100 * n / 360) == pytest.approx(p)
    bump = 100 / (1 + (y / 100 - 1e-4) * n / 360) - 100 / (1 + (y / 100 + 1e-4) * n / 360)
    assert R.bill_dv01(p, n) == pytest.approx(bump / 2, rel=1e-6)


def test_bill_partner_prefers_seven_days() -> None:
    """Exactly 7 days wins; else nearest to 7 within 5-9, ties to the earlier maturity."""
    m = date(2019, 4, 11)
    uni = pd.DataFrame(
        {
            "cusip": ["A", "B", "C", "D"],
            "maturity": [m + timedelta(days=k) for k in (6, 8, 7, 14)],
        }
    )
    assert R.bill_partner(m, uni) == "C"
    assert R.bill_partner(m, uni.iloc[[0, 1, 3]]) == "A"
    assert R.bill_partner(m, uni.iloc[[3]]) is None


def test_s1_day_is_next_week() -> None:
    """S1 trades the first session after the expiry week's Friday."""
    sessions = [date(2014, 5, d) for d in (22, 23, 27, 28)]
    assert R.s1_day(date(2014, 5, 23), sessions) == date(2014, 5, 27)
    assert R.s1_day(date(2014, 5, 22), sessions) == date(2014, 5, 27)


def test_summarize_reconciles_and_floors_t() -> None:
    """Daily ledger sums to the events; floored t <= iid t."""
    days = [date(2015, 1, 1) + timedelta(days=i) for i in range(300)]
    rng = np.random.default_rng(3)
    ev = pd.DataFrame(
        {
            "day": days[::10],
            "side": [1, -1] * 15,
            "gross": rng.normal(0.5, 1, 30),
            "cost": 0.1,
        }
    ).assign(net=lambda f: f["gross"] - f["cost"], stress_net=lambda f: f["gross"] - 0.3)
    s = R.summarize(ev, days)
    assert s["daily"].sum() == pytest.approx(ev["net"].sum())
    iid = float(s["daily"].mean()) / (s["daily"].std(ddof=1) / math.sqrt(len(days)))
    assert abs(s["daily_floored_t"]) <= abs(iid) + 1e-12
    assert s["long_short"]["long"]["events"] == 15


def test_costs_clamp_below_fitted_range() -> None:
    """A size below the fitted range takes the smallest fitted size's per-bp cost (counted)."""
    m = desk_cost.DeskCost(name="X", c1_bp=0.1, c2_bp_per_k=0.01, dv01_min_k=1.0, dv01_max_k=10.0)
    c = R.Costs(models={"X": m})
    assert c.order_bp("X", 0.5) == pytest.approx(0.11)
    assert c.clamped == 1
    assert c.order_bp_per_unit("X", 6.0) == pytest.approx(0.16 * 2)


def test_holm() -> None:
    """Holm step-down adjusted p-values."""
    out = R.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert out == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})
