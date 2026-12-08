"""Known-answer tests of the L0 batch-34 screen A (``run_b34a.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b34a -q``. Synthetic data, except the seal
checks of ``results.json``. The tests fix the futures clock and direction (follow the push, no fill
before the decision, month-end out of the z history), the de minimis threshold and crossing rule,
the original-issue-discount exclusion, the never-deliverable rule and the bracket leg choice.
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
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b34a.py"
    spec = importlib.util.spec_from_file_location("l0b34a_claude_run", path)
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
RESULTS = Path(__file__).resolve().parent / "results.json"
TRIALS = Path(__file__).resolve().parent / "trials.jsonl"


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


# ---- futures clock ---------------------------------------------------------------------------


def test_px_before_uses_bars_starting_before_t() -> None:
    """The 14:59:59 bar is not 'at or before 14:59:59'; px(15:00:00) is."""
    d = date(2019, 7, 9)
    tape = _tape(d, {"14:59:58": 100.0, "14:59:59": 101.0, "15:00:00": 102.0})
    q = np.array([R.day_num(d)])
    p, _ = R.px_before(tape, q, np.array([_ns(d, "14:59:59")]))
    assert p[0] == 100.0
    p, _ = R.px_before(tape, q, np.array([_ns(d, "15:00:00")]))
    assert p[0] == 101.0


def test_entry_never_fills_before_decision() -> None:
    """No trade between 15:00:00 and 15:00:30: fill at the first trade after 15:00:30."""
    d = date(2019, 7, 9)
    tape = _tape(d, {"14:59:58": 100.0, "15:00:45": 100.5})
    q = np.array([R.day_num(d)])
    p, t = R.fill_entry(tape, q, np.array([_ns(d, "15:00:00")]), np.array([_ns(d, "15:00:30")]))
    assert p[0] == 100.5
    assert t[0] == _ns(d, "15:00:45")
    tape2 = _tape(d, {"14:59:58": 100.0, "15:02:00": 100.5})
    p, _ = R.fill_entry(tape2, q, np.array([_ns(d, "15:00:00")]), np.array([_ns(d, "15:00:30")]))
    assert math.isnan(p[0])


def _root_days(s_bp: np.ndarray, move: np.ndarray) -> object:
    n = len(s_bp)
    days = np.arange(n, dtype=np.int64) + R.day_num(date(2019, 1, 1))
    d = R.DURATION["ZN"]
    p1455 = np.full(n, 125.0)
    p1459 = p1455 * (1 + s_bp * d / 1e4)
    p_in = np.full(n, 125.0)
    p_out = p_in * (1 + move * d / 1e4)
    return R.RootDays(
        root="ZN",
        days=days,
        px={"1455": p1455, "145959": p1459},
        entry={"150030": p_in},
        exit_px={"150030>1600": p_out},
    )


def test_setmom_follows_the_push() -> None:
    """A 2-sigma push up gives a long; the gross is the later move up (side +sign(s))."""
    rng = np.random.default_rng(1)
    s = rng.normal(0, 0.1, 80)
    s[70] = 5.0
    move = np.zeros(80)
    move[70] = 0.4
    rd = _root_days(s, move)
    ok = np.ones(80, dtype=bool)
    tr = R.follow_trades(rd, ok, ok, 0.1)
    row = tr.loc[tr["sess"] == rd.days[70]]
    assert len(row) == 1
    assert row["side"].iloc[0] == 1.0
    assert row["gross"].iloc[0] == pytest.approx(0.4, rel=1e-9)
    assert (tr["sess"] >= rd.days[60]).all()  # 60 history sessions first


def test_month_end_out_of_z_history() -> None:
    """A huge month-end s outside the history does not change later z (F3)."""
    s = np.r_[np.tile([0.1, -0.1], 35), 0.25]
    hist = np.ones(71, dtype=bool)
    z_a = R.zscores(np.arange(71, dtype=np.int64), s, hist, hist)[-1]
    s2 = s.copy()
    s2[65] = 50.0
    hist2 = hist.copy()
    hist2[65] = False
    z_b = R.zscores(np.arange(71, dtype=np.int64), s2, hist2, hist2)[-1]
    assert np.isfinite(z_a)
    assert np.isfinite(z_b)
    assert abs(z_b - z_a) < 0.2


def test_month_end_map_last_four_sessions() -> None:
    """E..E-3 are the month's last four sessions."""
    days = np.array(
        [R.day_num(d) for d in pd.bdate_range("2019-01-02", "2019-02-05").date], dtype=np.int64
    )
    m = R.month_end_map(days)
    assert m[R.day_num(date(2019, 1, 31))] == 0
    assert m[R.day_num(date(2019, 1, 28))] == 3
    assert R.day_num(date(2019, 1, 25)) not in m


def test_check_seal_rejects_2025() -> None:
    """Loading a 2025 session fails."""
    with pytest.raises(AssertionError):
        R.check_seal(np.array([R.day_num(date(2025, 1, 2))]))


def test_read_year_refuses_sealed_partition() -> None:
    """The 2025 partition is never opened."""
    with pytest.raises(AssertionError):
        R.read_year("ZN", 2025, {})


# ---- DEMIN-1 ---------------------------------------------------------------------------------


def test_full_years_and_threshold() -> None:
    """Complete years by calendar date; T = 100 - 0.25 k."""
    assert R.full_years(date(2020, 1, 2), date(2022, 1, 1)) == 1
    assert R.full_years(date(2020, 1, 2), date(2022, 1, 2)) == 2
    assert R.full_years(date(2020, 2, 29), date(2030, 2, 28)) == 10
    assert R.threshold([4])[0] == pytest.approx(99.0)


def test_crossings_need_ten_sessions_on_the_other_side() -> None:
    """A down-crossing after ten quoted sessions above; none after only nine."""
    days = list(pd.bdate_range("2019-01-02", periods=13).date)
    buy = pd.DataFrame({"A": [99.5] * 11 + [98.9, 98.8], "B": [99.5] * 9 + [98.0] * 4}, index=days)
    thr = pd.DataFrame(99.0, index=days, columns=["A", "B"])
    side = pd.DataFrame(np.where(buy > thr, 1.0, -1.0), index=days, columns=buy.columns)
    out = R.crossings(buy, thr, side, 10)
    assert list(out["cusip"]) == ["A"]
    assert out["date"].iloc[0] == days[11]
    assert out["side"].iloc[0] == -1
    assert not out["step"].iloc[0]


def test_crossings_flag_threshold_steps() -> None:
    """A crossing caused only by T stepping up is labelled a step."""
    days = list(pd.bdate_range("2019-01-02", periods=11).date)
    buy = pd.DataFrame({"A": [99.2] * 11}, index=days)
    thr = pd.DataFrame({"A": [99.0] * 10 + [99.25]}, index=days)
    side = pd.DataFrame(np.where(buy > thr, 1.0, -1.0), index=days, columns=["A"])
    out = R.crossings(buy, thr, side, 10)
    assert len(out) == 1
    assert out["step"].iloc[0]


def test_crossings_need_quotes_on_all_ten() -> None:
    """A missing quote in the ten prior sessions blocks the event."""
    days = list(pd.bdate_range("2019-01-02", periods=12).date)
    vals = [99.5] * 11 + [98.9]
    vals[5] = np.nan
    buy = pd.DataFrame({"A": vals}, index=days)
    thr = pd.DataFrame(99.0, index=days, columns=["A"])
    side = pd.DataFrame(np.where(buy > thr, 1.0, -1.0), index=days, columns=["A"]).where(
        buy.notna()
    )
    assert R.crossings(buy, thr, side, 10).empty


def test_oid_exclusion_deep_discount_only() -> None:
    """A reopening far below par is excluded from its auction date; a near-par one is not."""
    auctions = pd.DataFrame(
        {
            "cusip": ["X", "X", "Y"],
            "auction_date": pd.to_datetime(["2020-02-10", "2022-05-10", "2020-02-10"]),
            "issue_date": pd.to_datetime(["2020-02-15", "2022-05-15", "2020-02-15"]),
            "maturity": pd.to_datetime(["2030-02-15", "2030-02-15", "2030-02-15"]),
            "coupon_pct": [1.5, 1.5, 1.5],
            "high_yield_pct": [1.52, 3.0, 1.52],
        }
    )
    out = R.oid_excluded_from(auctions)
    assert out == {"X": date(2022, 5, 10)}


# ---- DLVSTAT-1 -------------------------------------------------------------------------------


def test_never_deliverable_rule() -> None:
    """7-year notes after ZN and short old bonds are never deliverable; 5-year notes are not."""
    nxt = date(2019, 6, 1)
    assert R.never_deliverable("note", 7.0, date(2023, 11, 30), nxt)
    assert not R.never_deliverable("note", 5.0, date(2023, 11, 30), nxt)  # enters ZT later
    assert not R.never_deliverable("note", 7.0, date(2026, 5, 31), nxt)  # still ZN eligible
    assert R.never_deliverable("bond", 30.0, date(2031, 2, 15), nxt)
    assert not R.never_deliverable("bond", 30.0, date(2036, 2, 15), nxt)


def test_pick_legs_by_duration_and_curve_end() -> None:
    """Nearest strictly lower and higher duration; a single leg at a curve end."""
    pool = pd.DataFrame(
        {
            "cusip": ["a", "b", "c", "d"],
            "mod_duration": [3.0, 4.5, 5.5, 7.0],
            "maturity_years": [3.2, 6.0, 5.0, 8.0],
        }
    )
    legs, near = R.pick_legs(pool, target_dur=5.0, target_years=5.5, mode="duration")
    assert legs == ("b", "c")
    assert near == "b"
    legs, _ = R.pick_legs(pool, target_dur=5.0, target_years=5.5, mode="maturity")
    assert legs == ("c", "b")
    legs, near = R.pick_legs(pool, target_dur=9.0, target_years=10.0, mode="duration")
    assert legs == ("d",)


# ---- outputs ---------------------------------------------------------------------------------


def test_results_sealed() -> None:
    """Every date read is before 2025-01-01."""
    if not RESULTS.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(RESULTS.read_text())
    assert date.fromisoformat(res["max_session_loaded"]) < date(2025, 1, 1)
    for per in res["cash"]["last_date_read"].values():
        for v in per.values():
            assert date.fromisoformat(v) < date(2025, 1, 1)


def test_trials_rows_complete() -> None:
    """Three-part candidate ids, the run id, no nulls."""
    if not TRIALS.is_file():
        pytest.skip("trials.jsonl not written yet")
    for line in TRIALS.read_text().splitlines():
        row = json.loads(line)
        assert len(row["candidate_id"].split("/")) == 3
        assert row["run_id"] == "claude-r0-20261208"
        assert row["cost_id"] == "desk-v1"
        assert row["status"] == "ok"
        assert all(v is not None for v in row.values())
        assert math.isfinite(row["value"])
