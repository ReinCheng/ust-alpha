"""Known-answer tests of the L0 batch-31 screen A (``run_b31a.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b31a -q``. Synthetic data, except the seal
check of ``results.json``. The tests fix the clock (px(T) uses bars starting before T, New York time
through daylight saving), the seal (nothing on or after 2025-01-01), the direction (fade the push)
and the latency (no fill at a price printed before the decision).
"""

import importlib.util
import json
import math
import sys
from datetime import date, datetime
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b31a.py"
    spec = importlib.util.spec_from_file_location("l0b31a_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
NY = ZoneInfo("America/New_York")
UTC = ZoneInfo("UTC")
NS = 1_000_000_000


def _ns(d: date, hhmmss: str) -> int:
    t = datetime.fromisoformat(f"{d.isoformat()}T{hhmmss}").replace(tzinfo=NY)
    return int(t.astimezone(UTC).timestamp()) * NS


def _tape(d: date, bars: dict[str, float]) -> object:
    ts = np.array([_ns(d, k) for k in bars], dtype=np.int64)
    return R.Tape(
        ts=ts,
        cl=np.array(list(bars.values()), dtype=float),
        vol=np.ones(len(bars)),
        sess=np.full(len(bars), R.day_num(d), np.int64),
    )


# ---- clock ----------------------------------------------------------------------------------


def test_ny_clock_follows_daylight_saving() -> None:
    """Test: ny clock follows daylight saving."""
    winter = R.ny_ts(np.array([R.day_num(date(2015, 1, 6))]), R.hms("15:00"))[0]
    summer = R.ny_ts(np.array([R.day_num(date(2015, 7, 7))]), R.hms("15:00"))[0]
    assert datetime.fromtimestamp(winter / NS, UTC).hour == 20
    assert datetime.fromtimestamp(summer / NS, UTC).hour == 19


def test_px_before_uses_bars_starting_before_t() -> None:
    """Test: px before uses bars starting before t."""
    d = date(2015, 7, 7)
    tape = _tape(d, {"14:59:58": 100.0, "14:59:59": 101.0, "15:00:00": 102.0})
    q = np.array([R.day_num(d)])
    p, tb = R.px_before(tape, q, np.array([_ns(d, "14:59:59")]))
    assert p[0] == 100.0  # the 14:59:59 bar itself is not "before 14:59:59"
    assert tb[0] == _ns(d, "14:59:58")
    p, _ = R.px_before(tape, q, np.array([_ns(d, "15:00:00")]))
    assert p[0] == 101.0


def test_px_before_never_crosses_session() -> None:
    """Test: px before never crosses session."""
    d = date(2015, 7, 7)
    tape = _tape(d, {"15:00:00": 100.0})
    p, tb = R.px_before(tape, np.array([R.day_num(d) + 1]), np.array([_ns(d, "16:00:00")]))
    assert math.isnan(p[0])
    assert tb[0] == -1


def test_london_clock_mismatch_weeks() -> None:
    """Test: london clock mismatch weeks."""
    assert R.london_secs(R.day_num(date(2015, 3, 10))) == R.hms("12:00")  # US on DST, UK not
    assert R.london_secs(R.day_num(date(2015, 3, 30))) == R.hms("11:00")
    assert R.london_secs(R.day_num(date(2015, 10, 27))) == R.hms("12:00")  # UK off DST, US on
    assert R.london_secs(R.day_num(date(2015, 11, 3))) == R.hms("11:00")


def test_sifma_rule_reproduces_listed_early_closes() -> None:
    """Test: sifma rule reproduces listed early closes."""
    rule = set().union(*(R.sifma_early_closes(y) for y in range(2018, 2025)))
    listed = {d for d in R.EARLY_CLOSES if 2018 <= d.year <= 2024}
    assert rule == listed


def test_option_expiry_example() -> None:
    """Test: option expiry example."""
    # March 2015: last business day 03-31 (Tue); last Friday >= 2 business days before is 03-27
    assert date(2015, 3, 27) in R.option_expiry_fridays(2015, 2015)


# ---- seal -----------------------------------------------------------------------------------


def test_check_seal_rejects_2025() -> None:
    """Test: check seal rejects 2025."""
    with pytest.raises(AssertionError):
        R.check_seal(np.array([R.day_num(date(2025, 1, 2))]))
    R.check_seal(np.array([R.day_num(date(2024, 12, 31))]))


def test_read_year_refuses_sealed_partition() -> None:
    """Test: read year refuses sealed partition."""
    with pytest.raises(AssertionError):
        R.read_year("ZN", 2025, {})


def test_results_latest_session_before_seal() -> None:
    """Test: results latest session before seal."""
    path = Path(__file__).resolve().parent / "results.json"
    if not path.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert date.fromisoformat(res["max_session_loaded"]) < date(2025, 1, 1)


# ---- latency --------------------------------------------------------------------------------


def test_entry_never_fills_before_decision() -> None:
    """Test: entry never fills before decision."""
    d = date(2015, 7, 7)
    q = np.array([R.day_num(d)])
    dec, ent = np.array([_ns(d, "15:00:00")]), np.array([_ns(d, "15:00:30")])
    # last trade before entry printed before the decision: take the next trade after E
    tape = _tape(d, {"14:59:50": 100.0, "15:00:40": 99.0})
    p, te = R.fill_entry(tape, q, dec, ent)
    assert p[0] == 99.0
    assert te[0] == _ns(d, "15:00:40")
    # a trade between decision and E: px(E)
    tape = _tape(d, {"14:59:50": 100.0, "15:00:10": 101.0, "15:00:40": 99.0})
    p, _ = R.fill_entry(tape, q, dec, ent)
    assert p[0] == 101.0
    # nothing within 60 s after E: no trade
    tape = _tape(d, {"14:59:50": 100.0, "15:02:00": 99.0})
    p, _ = R.fill_entry(tape, q, dec, ent)
    assert math.isnan(p[0])


def test_exit_without_later_trade_is_flat() -> None:
    """Test: exit without later trade is flat."""
    d = date(2015, 7, 7)
    q = np.array([R.day_num(d)])
    tape = _tape(d, {"15:00:10": 101.0})
    p_in, t_in = R.fill_entry(
        tape, q, np.array([_ns(d, "15:00:00")]), np.array([_ns(d, "15:00:30")])
    )
    p_out = R.fill_exit(tape, q, np.array([_ns(d, "15:15:00")]), p_in, t_in)
    assert p_out[0] == p_in[0]


# ---- z and direction ------------------------------------------------------------------------


def test_z_uses_previous_sessions_only() -> None:
    """Test: z uses previous sessions only."""
    rng = np.random.default_rng(0)
    days = np.arange(100, dtype=np.int64)
    s = rng.normal(size=100)
    ok = np.ones(100, bool)
    z1 = R.zscores(days, s, ok, ok)
    s2 = s.copy()
    s2[80] = 50.0  # a shock today changes today's z only through s, not its sd
    z2 = R.zscores(days, s2, ok, ok)
    assert np.all(np.isnan(z1[:60]))
    assert z2[80] == pytest.approx(50.0 / np.std(s[20:80], ddof=1))
    assert np.allclose(z1[60:80], z2[60:80])


def _root_days(n: int, push_day: int, push: float, after: float) -> object:
    rd = R.RootDays(root="ZN")
    rd.days = np.arange(1000, 1000 + n, dtype=np.int64)
    rng = np.random.default_rng(1)
    s_from = np.full(n, 100.0)
    s_to = 100.0 * (1 + rng.normal(scale=1e-5, size=n))
    s_to[push_day] = 100.0 * (1 + push)
    rd.px = {"1455": s_from, "145959": s_to}
    entry = s_to.copy()
    exit_ = s_to.copy()
    exit_[push_day] = s_to[push_day] * (1 + after)
    rd.entry = {"1500>150030": entry}
    rd.exit_px = {"1500>150030>1515": exit_}
    return rd


def test_fade_direction_and_pnl_sign() -> None:
    """Test: fade direction and pnl sign."""
    rd = _root_days(80, 70, 1e-3, -5e-4)  # big up push, then the price gives back
    ok = np.ones(80, bool)
    spec = R.ClockSpec(root="ZN", s_from="1455", s_to="145959", entry="1500>150030", exit="1515")
    tr = R.clock_arm(rd, spec, ok, ok, 0.1)
    row = tr[tr["sess"] == rd.days[70]]
    assert len(row) == 1
    assert row["side"].iloc[0] == -1.0  # fade: short after an up push
    assert row["gross"].iloc[0] == pytest.approx(5e-4 * 1e4 / 6.3, rel=1e-6)
    assert row["cost"].iloc[0] == 0.1


def test_stats_floored_t_and_holm() -> None:
    """Test: stats floored t and holm."""
    x = np.tile([1.0, -1.0], 50) + 0.1  # iid-like: floored SE = iid SE (negative autocorr.)
    assert R.floored_t(x) == pytest.approx(0.1 / (np.std(x, ddof=1) / 10.0))
    h = R.holm({"a": 0.01, "b": 0.04, "c": 0.5})
    assert h["a"] == pytest.approx(0.03)
    assert h["b"] == pytest.approx(0.08)
    assert h["c"] == pytest.approx(0.5)


def test_sweep_windows_cover_news_clocks() -> None:
    """Test: sweep windows cover news clocks."""
    cal = R.Calendars(
        fomc=frozenset(),
        early=frozenset(),
        expiry=frozenset(),
        fed_ops={date(2012, 3, 1): (R.hms("11:00"),)},
        buybacks={},
        auctions={date(2012, 3, 1): (R.hms("13:00"),)},
        coupon_announce=frozenset(),
    )
    w = R.sweep_bad_windows(date(2012, 3, 1), cal)

    def bad(t: str) -> bool:
        return any(lo <= R.hms(t) <= hi for lo, hi in w)

    for t in ("08:30", "08:34", "10:00", "14:58", "13:06", "10:56"):
        assert bad(t), t
    for t in ("08:36", "12:30", "13:08", "15:06"):
        assert not bad(t), t
