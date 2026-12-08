"""Known-answer tests of the L0 batch-34 screen B (``run_b34b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b34b -q``. Synthetic data only. The tests
fix the clock (P(T) uses bars starting strictly before T, same session), causality of the z-score,
the follow-the-push direction, the de minimis threshold and full-year count, the crossing and
straddle events, the never-deliverable rule against the library's CME baskets, the seal and the
floored standard error.
"""

import importlib.util
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.data import basis


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b34b.py"
    spec = importlib.util.spec_from_file_location("l0b34b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def test_price_before_uses_bars_strictly_before_t_in_session() -> None:
    """Price before uses bars strictly before t in session."""
    ts = np.array([10, 11, 12, 100, 101], dtype=np.int64)
    close = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    start = np.array([0, 3], dtype=np.int64)
    stop = np.array([3, 5], dtype=np.int64)
    # T = 12 -> bar at 11; T = 100 in session B -> no bar before it (NaN, not session A's 3.0)
    out = R.price_before(ts, close, start, stop, np.array([12, 100], dtype=np.int64))
    assert out[0] == 2.0
    assert math.isnan(out[1])
    out = R.price_before(ts, close, start, stop, np.array([1000, 102], dtype=np.int64))
    assert out.tolist() == [3.0, 5.0]


def test_zscore_is_causal_and_needs_full_history() -> None:
    """Zscore is causal and needs full history."""
    rng = np.random.default_rng(7)
    s = rng.normal(size=200)
    elig = np.ones(200, dtype=bool)
    z = R.zscore(s, elig, n=60)
    assert np.isnan(z[:60]).all()
    assert np.isfinite(z[60:]).all()
    assert z[60] == pytest.approx(s[60] / np.std(s[:60], ddof=1))
    # changing the future never changes the past
    s2 = s.copy()
    s2[150:] *= 50
    z2 = R.zscore(s2, elig, n=60)
    np.testing.assert_array_equal(z[:150], z2[:150])
    # ineligible days do not enter the history
    elig2 = elig.copy()
    elig2[10] = False
    z3 = R.zscore(s, elig2, n=60)
    assert np.isnan(z3[60])
    assert z3[61] == pytest.approx(s[61] / np.std(np.delete(s[:61], 10), ddof=1))


def test_follow_trades_take_the_sign_of_the_push() -> None:
    """Follow trades take the sign of the push."""
    z = np.array([2.5, -3.0, 1.0, np.nan])
    take = np.array([True, True, True, True])
    entry = np.array([100.0, 100.0, 100.0, 100.0])
    exit_ = np.array([101.0, 99.0, 101.0, 101.0])
    ok, pos, gross = R.follow_trades(z, take, entry, exit_, 5.0)
    assert ok.tolist() == [True, True, False, False]
    assert pos[:2].tolist() == [1.0, -1.0]
    assert gross[0] == pytest.approx(0.01 * 1e4 / 5.0)
    assert gross[1] == pytest.approx(0.01 * 1e4 / 5.0)


def test_full_years_and_threshold() -> None:
    """Full years and threshold."""
    settle = np.array(["2020-03-02", "2020-03-02", "2020-03-02"], dtype="datetime64[D]")
    mat = np.array(["2025-03-02", "2025-03-01", "2022-02-28"], dtype="datetime64[D]")
    n = R.full_years(settle, mat)
    assert n.tolist() == [5, 4, 1]
    assert R.threshold(n).tolist() == [98.75, 99.0, 99.75]
    assert R.side_of(np.array([98.76, 98.75]), np.array([98.75, 98.75])).tolist() == [1.0, -1.0]


def test_crossing_events_need_ten_sessions_on_the_other_side() -> None:
    """Crossing events need ten sessions on the other side."""
    sides = [-1.0] * 10 + [1.0, 1.0, -1.0]
    panel = pd.DataFrame({"A": sides, "B": [np.nan] + [-1.0] * 9 + [1.0, 1.0, 1.0]})
    ev = R.crossing_events(panel, lookback=10)
    # A crosses up at position 10; B has only 9 observed sessions before -> no event;
    # A's flip back at 12 has only two sessions above -> no event
    assert ev[["pos", "cusip", "side"]].to_numpy().tolist() == [[10, "A", 1.0]]


def test_straddle_events() -> None:
    """Straddle events."""
    a = np.array([1.0] * 10 + [-1.0, -1.0])
    b = np.array([1.0] * 12)
    assert R.straddle_events(a, b, lookback=10).tolist() == [10]
    b2 = b.copy()
    b2[3] = np.nan
    assert R.straddle_events(a, b2, lookback=10).tolist() == []


def test_nearest_bracket() -> None:
    """Nearest bracket."""
    pool = pd.DataFrame({"cusip": ["a", "b", "c", "d"], "maturity_years": [1.6, 1.9, 2.4, 3.0]})
    assert R.nearest_bracket(pool, 2.0) == ("b", "c")
    assert R.nearest_bracket(pool, 1.0) is None


def test_never_deliverable_agrees_with_library_baskets() -> None:
    """Never deliverable agrees with library baskets."""
    month = date(2019, 3, 1)
    nxt = R.add_months(month, 3)
    sec = pd.DataFrame(
        {
            "cusip": ["N7OLD", "N10OLD", "B30OLD", "N2ENT", "N10NEW"],
            "security_type": ["note", "note", "bond", "note", "note"],
            "term_years": [7.0, 10.0, 30.0, 5.0, 10.0],
            "coupon_pct": [2.0] * 5,
            "issue_date": pd.to_datetime(
                ["2015-03-31", "2013-02-15", "2003-02-15", "2016-04-30", "2018-11-15"]
            ),
            "dated_date": pd.to_datetime(
                ["2015-03-31", "2013-02-15", "2003-02-15", "2016-04-30", "2018-11-15"]
            ),
            "first_coupon_date": pd.NaT,
            "maturity": pd.to_datetime(
                ["2022-03-31", "2023-02-15", "2033-02-15", "2021-04-30", "2028-11-15"]
            ),
            "call_date": pd.NaT,
        }
    )
    auc = pd.DataFrame(
        {
            "cusip": pd.Series([], dtype=str),
            "security_term": pd.Series([], dtype=str),
            "issue_date": pd.Series([], dtype="datetime64[ns]"),
            "reopening": pd.Series([], dtype=bool),
            "security_type": pd.Series([], dtype=str),
        }
    )
    in_any: set[str] = set()
    for r in R.DLV_ROOTS:
        for m in (month, nxt):
            in_any |= set(basis.deliverable_basket(r, m, sec, auc)["cusip"])
    flags = {
        c: R.never_deliverable(t, y, pd.Timestamp(mat).date(), nxt)
        for c, t, y, mat in zip(
            sec["cusip"], sec["security_type"], sec["term_years"], sec["maturity"], strict=True
        )
    }
    assert flags == {
        "N7OLD": True,
        "N10OLD": True,
        "B30OLD": True,
        "N2ENT": False,
        "N10NEW": False,
    }
    assert not any(flags[c] for c in in_any)
    assert "N2ENT" in in_any


def test_seal() -> None:
    """Seal."""
    assert R.check_sealed([date(2024, 12, 31)], "x") == date(2024, 12, 31)
    with pytest.raises(R.SealError):
        R.check_sealed([date(2025, 1, 1)], "x")
    with pytest.raises(R.SealError):
        R.read_partition("ZN", 2025)


def test_floored_t_uses_the_largest_se() -> None:
    """Floored t uses the largest se."""
    x = np.array([1.0, 2.0, 3.0, 1.0, 2.0, 3.0, 1.0, 2.0])
    t = R.floored_t(x)
    iid = x.mean() / (np.std(x, ddof=1) / math.sqrt(x.size))
    assert t <= iid + 1e-12
    assert math.isnan(R.floored_t(np.zeros(5)))


def test_holm() -> None:
    """Holm."""
    out = R.holm({"a": 0.01, "b": 0.04})
    assert out == {"a": 0.02, "b": 0.04}
