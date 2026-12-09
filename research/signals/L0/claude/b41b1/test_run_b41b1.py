"""Known-answer tests of the L0 batch-41 screen B1 (``run_b41b1.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b41b1 -q``. Synthetic data except the two
``localdata`` tests (the seal of the written results and the tick sizes). The tests fix the MBS-1
trigger (and its causality), roll-safe returns, event booking and costs, the EOM-1 proxy clock, the
SPK-2 release-clock filter, price lookup, trade rule and its causality, Holm, the gates and the
seal guard.
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b41b1.py"
    spec = importlib.util.spec_from_file_location("l0b41b1_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
HERE = Path(__file__).resolve().parent


def _days(n: int, start: date = date(2015, 1, 5)) -> list[date]:
    return [start + timedelta(days=i) for i in range(n)]


def _marks(long_ret: list[float], iid: list[int] | None = None) -> ModuleType:
    n = len(long_ret)
    return R.Marks(
        days=_days(n),
        iid=np.asarray(iid or [1] * n, dtype=np.int64),
        long_ret_bp=np.asarray(long_ret, dtype=float),
        dv01_bp=np.full(n, 6.0),
        rolls_mismatch=0,
        roll_gaps=0,
    )


# ------------------------------------------------------------------ MBS-1


def test_mbs_signal_up_break_shorts_and_down_break_longs() -> None:
    """Mbs signal up break shorts and down break longs."""
    up = np.r_[np.full(22, 0.5), 9.0]
    sig = R.mbs_signal(up)
    assert sig[-1] == -1
    assert (sig[:-1] == 0).all()
    assert R.mbs_signal(-up)[-1] == 1


def test_mbs_signal_needs_size_break_and_trend() -> None:
    """Mbs signal needs size break and trend."""
    assert R.mbs_signal(np.r_[np.full(22, 0.5), 8.0])[-1] == 0  # not over 8 bp
    assert R.mbs_signal(np.r_[np.full(22, -0.5), 9.0])[-1] == 0  # trend opposite
    # big move that does not break the 20-session high: a +12 spike, then -12, then +9
    dy = np.r_[np.full(22, 0.1), 12.0, -12.0, np.full(3, 0.1), 9.0]
    y = np.cumsum(dy)
    assert y[-1] <= y[-21:-1].max()
    assert R.mbs_signal(dy)[-1] == 0
    assert R.mbs_signal(np.r_[np.full(5, 0.5), 9.0])[-1] == 0  # too little history


def test_mbs_signal_trend_ends_the_session_before() -> None:
    """Mbs signal trend ends the session before."""
    # trailing change to d-1 is negative although the change including d is positive
    dy = np.r_[np.full(21, -0.05), 9.0]
    y = np.cumsum(dy)
    assert y[-1] - y[-21] > 0
    assert R.mbs_signal(dy)[-1] == 0


def test_mbs_signal_is_causal() -> None:
    """Mbs signal is causal."""
    rng = np.random.default_rng(3)
    dy = rng.normal(0, 4, 400)
    idx = pd.date_range("2012-01-02 20:00", periods=400, freq="D", tz="UTC")
    frame = pd.DataFrame({"dy": dy}, index=idx)
    assert (R.mbs_signal(dy) != 0).sum() > 3

    def fn(df: pd.DataFrame) -> pd.Series:
        return pd.Series(R.mbs_signal(df["dy"].to_numpy(dtype=float)), index=df.index, dtype=float)

    assert_causal(fn, frame, cut_points=8)


def test_prev_prices_rolls_to_new_contract_own_mark() -> None:
    """Prev prices rolls to new contract own mark."""
    days = _days(4)
    iid = np.array([1, 1, 2, 2], dtype=np.int64)
    px = np.array([100.0, 101.0, 99.0, 99.5])
    other = {(days[1], 2): 98.5}
    prev = R.prev_prices(days, iid, px, other)
    assert math.isnan(prev[0])
    assert prev[1] == 100.0
    assert prev[2] == 98.5  # contract 2's mark on the roll session, never contract 1's
    assert prev[3] == 99.0
    assert math.isnan(R.prev_prices(days, iid, px, {})[2])  # roll gap


def test_book_mark_events_pnl_costs_and_rolls() -> None:
    """Book mark events pnl costs and rolls."""
    m = _marks([np.nan, 1.0, -2.0, 3.0, 0.5, 0.25], iid=[1, 1, 1, 2, 2, 2])
    stress = np.full(6, 0.1)
    b = R.book_mark_events([(0, -1), (1, 1)], 3, m, 0.02, stress)
    ev = b.events
    assert list(ev["gross"]) == pytest.approx([-(1.0 - 2.0 + 3.0), -2.0 + 3.0 + 0.5])
    # event 0 holds sessions 1..3, roll at session 2 -> 3 (one roll); event 1 holds 2..4, same roll
    assert list(ev["rolls"]) == [1, 1]
    assert list(ev["cost"]) == pytest.approx([0.08, 0.08])
    assert list(ev["stress"]) == pytest.approx([0.4, 0.4])
    assert b.daily_gross[3] == pytest.approx(-3.0 + 3.0)
    assert b.daily_cost[0] == pytest.approx(0.02)
    assert b.daily_cost[1] == pytest.approx(0.02)  # entry of event 1
    assert b.daily_cost[2] == pytest.approx(0.04 + 0.04)  # roll orders of both events
    assert sum(b.daily_gross.values()) == pytest.approx(ev["gross"].sum())
    assert sum(b.daily_cost.values()) == pytest.approx(ev["cost"].sum())


def test_book_mark_events_drops_end_and_gaps() -> None:
    """Book mark events drops end and gaps."""
    m = _marks([np.nan, 1.0, np.nan, 1.0])
    b = R.book_mark_events([(0, 1), (1, 1), (3, 1)], 1, m, 0.02, np.zeros(4))
    assert len(b.events) == 1  # (0): ok; (1): gap at 2; (3): beyond the last session
    assert b.dropped_gap == 1
    assert b.dropped_end == 1


def test_eom_entries_fourth_last_session() -> None:
    """Eom entries fourth last session."""
    days = [d for d in _days(70, date(2016, 1, 1)) if d.weekday() < 5]
    ent = R.eom_entries(days)
    jan = [d for d in days if d.month == 1]
    assert days[ent[0][0]] == jan[-4]
    assert len(ent) == len({(d.year, d.month) for d in days})
    assert all(direction == 1 for _, direction in ent)


def test_stress_order_cost_known_answer() -> None:
    """Stress order cost known answer."""
    # ZN: tick 1/64 point at dv01 6.4 -> 0.015625*100/6.4 bp; fee 1.25 / (6.4/100*1000) bp
    v = R.stress_order_bp("ZN", 6.4)
    assert v == pytest.approx(0.015625 * 100 / 6.4 + 1.25 / 64.0)


# ------------------------------------------------------------------ SPK-2


def _ts(hhmm: str, day: str = "2016-03-02") -> pd.Timestamp:
    return pd.Timestamp(f"{day} {hhmm}", tz="America/New_York").tz_convert("UTC")


def test_release_clear_window_edges() -> None:
    """Release clear window edges."""
    assert not R.release_clear(_ts("08:20"))  # 08:30 in [08:15, 08:36]
    assert not R.release_clear(_ts("08:14"))  # S+16 = 08:30, inclusive
    assert R.release_clear(_ts("08:13"))
    assert not R.release_clear(_ts("08:35"))  # S-5 = 08:30, inclusive
    assert R.release_clear(_ts("08:36"))
    assert not R.release_clear(_ts("13:50"))
    assert R.release_clear(_ts("11:00"))
    assert not R.release_clear(_ts("09:50", "2016-07-06"))  # EDT date


def test_spk_candidates_filters() -> None:
    """Spk candidates filters."""
    base = {
        "kind": "speech",
        "role": "Governor",
        "in_blackout": "False",
        "time_source": "pdf",
        "time_usable": "True",
        "prerecorded": "False",
    }
    rows = [
        {**base, "ts_utc": _ts("11:00").isoformat()},  # kept
        {**base, "ts_utc": _ts("11:00").isoformat(), "role": "Vice Chair"},  # same S: one event
        {**base, "ts_utc": _ts("12:00").isoformat(), "role": "Chair"},
        {**base, "ts_utc": _ts("12:00").isoformat(), "role": "Staff"},
        {**base, "ts_utc": _ts("12:00").isoformat(), "in_blackout": "True"},
        {**base, "ts_utc": _ts("12:00").isoformat(), "time_source": "feed"},
        {**base, "ts_utc": _ts("07:59").isoformat()},
        {**base, "ts_utc": _ts("14:46").isoformat()},
        {**base, "ts_utc": _ts("14:45").isoformat()},  # kept (14:00 is before S-5)
        {**base, "ts_utc": _ts("09:50").isoformat()},  # 10:00 release clock
    ]
    out, counts = R.spk_candidates(pd.DataFrame(rows))
    assert len(out) == 2
    assert counts["distinct_times"] == 2
    assert list(out["session"]) == [date(2016, 3, 2)] * 2


def _bars(start: str, closes: list[float]) -> tuple[np.ndarray, np.ndarray]:
    t0 = _ts(start)
    ts = np.array([(t0 + pd.Timedelta(minutes=i)).value for i in range(len(closes))])
    return ts.astype(np.int64), np.asarray(closes, dtype=float)


def test_price_before_uses_bars_starting_before_t_and_staleness() -> None:
    """Price before uses bars starting before t and staleness."""
    ts, close = _bars("10:00", [1.0, 2.0, 3.0])
    assert R.price_before(ts, close, _ts("10:01")) == 1.0  # bar 10:00 closes at 10:01
    assert R.price_before(ts, close, _ts("10:02")) == 2.0
    assert R.price_before(ts, close, _ts("10:12")) == 3.0  # bar 10:02 is 10 min old: kept
    assert math.isnan(R.price_before(ts, close, _ts("10:13")))  # stale
    assert math.isnan(R.price_before(ts, close, _ts("10:00")))  # nothing before


def test_spk_trade_known_answer() -> None:
    """Spk trade known answer."""
    ts, close = _bars("10:00", [100.0] * 200)  # S = 11:00 is bar index 60
    close[60:75] = 100.1  # P(S+15) uses bar 74 -> 100.1 > P(S) = bar 59 = 100
    close[75:] = 100.2  # entry P(S+16) = bar 75
    close[179:] = 100.5  # exit P(S+120) = bar 179
    direction, dpx, status = R.spk_trade(ts, close, _ts("11:00"))
    assert (direction, status) == (1, "ok")
    assert dpx == pytest.approx(0.3)
    flat = np.full(200, 100.0)
    assert R.spk_trade(ts, flat, _ts("11:00"))[2] == "flat_signal"


def test_spk_trade_no_lookahead() -> None:
    """Spk trade no lookahead."""
    rng = np.random.default_rng(7)
    ts, close = _bars("10:00", list(100 + np.cumsum(rng.normal(0, 0.01, 240))))
    s = _ts("11:00")
    base = R.spk_trade(ts, close, s)
    later = close.copy()
    later[60 + 120 :] += rng.normal(0, 1, len(later) - 180)  # bars starting at or after S+120
    assert R.spk_trade(ts, later, s) == base
    sig_only = close.copy()
    sig_only[60 + 15 :] += 5.0  # bars starting at or after S+15 cannot change the direction
    assert R.spk_trade(ts, sig_only, s)[0] == base[0]


# ------------------------------------------------------------------ statistics and gates


def test_holm_known_answer() -> None:
    """Holm known answer."""
    adj = R.holm([0.01, 0.04, math.nan])
    assert adj[0] == pytest.approx(0.02)
    assert adj[1] == pytest.approx(0.04)
    assert math.isnan(adj[2])
    assert R.holm([0.04, 0.01]) == pytest.approx([0.04, 0.02])


def test_l0_gates_underpowered_cannot_pass() -> None:
    """L0 gates underpowered cannot pass."""
    dev = {
        "events": 50,
        "net_bp_per_event": 5.0,
        "daily_net_floored_t": 3.0,
        "subperiods": {k: {"net_bp_per_event": 1.0} for k in R.SUBPERIODS},
        "net_sd_bp": 1.0,
        "gross_over_round_trip": 50.0,
    }
    out = R.l0_gates(dev)
    assert out["gates_met"] == 4
    assert out["underpowered"]
    assert not out["l0_pass"]
    assert R.l0_gates({**dev, "events": 150})["l0_pass"]


# ------------------------------------------------------------------ seal


def test_guard_raises_on_sealed_dates() -> None:
    """Guard raises on sealed dates."""
    with pytest.raises(ValueError, match="sealed"):
        R.guard([date(2024, 12, 31), date(2025, 1, 1)], "x")
    R.guard([date(2024, 12, 31)], "test-input")
    assert R.LOADED["test-input"] == date(2024, 12, 31)


def test_load_speeches_filters_sealed_rows(tmp_path: Path) -> None:
    """Load speeches filters sealed rows."""
    f = tmp_path / "s.csv"
    f.write_text("# source line\ndate,role\n2024-12-30,Governor\n2025-01-02,Governor\n")
    out = R.load_speeches(f)
    assert list(out["date"]) == ["2024-12-30"]


def test_load_bars_refuses_sealed_sessions() -> None:
    """Load bars refuses sealed sessions."""
    with pytest.raises(ValueError, match="after 2024-12-31"):
        R.load_bars("ZN", [date(2025, 1, 2)])


@pytest.mark.localdata
def test_written_results_never_loaded_past_seal() -> None:
    """Written results never loaded past seal."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    loaded = res["loaded_through"]
    assert loaded
    assert all(date.fromisoformat(v) < date(2025, 1, 1) for v in loaded.values())
    assert {"gsw", "fed_board_speeches", "rates_1m v2 ZN", "rates_1m v2 ZF"} <= set(loaded)


@pytest.mark.localdata
def test_tick_sizes_match_instrument_definitions() -> None:
    """Tick sizes match instrument definitions."""
    path = R.DATA_DIR / "ref" / "v1" / "instruments.parquet"
    if not path.exists():
        pytest.skip("no instrument definitions")
    inst = pd.read_parquet(
        path, columns=["raw_symbol", "root", "expiration", "min_price_increment"]
    )
    inst = inst.loc[inst["expiration"] < pd.Timestamp("2025-04-01")]
    for root, tick in R.TICK_POINTS.items():
        sel = inst.loc[inst["root"].eq(root) & inst["raw_symbol"].str.fullmatch(rf"{root}[HMUZ]\d")]
        assert len(sel) > 50
        assert np.allclose(sel["min_price_increment"].to_numpy(dtype=float), tick)
