# ruff: noqa: D103, ANN001, ANN202, PLR0917
"""Known-answer tests of the L0 batch-36 screen A (``run_b36a.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b36a -q``. Synthetic data, except the seal
and trial-format checks of ``results.json`` and ``trials.jsonl`` (skipped before the first run).
"""

import importlib.util
import json
import math
import re
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b36a.py"
    spec = importlib.util.spec_from_file_location("l0b36a_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
NS = 1_000_000_000
HERE = Path(__file__).resolve().parent
D0 = R.day_num(date(2015, 3, 10))  # a Tuesday on daylight time


def _tape(ts, o, h, lo, c, sess=D0, root="ZN"):
    n = len(ts)
    return R.Tape(
        root=root,
        ts=np.asarray(ts, dtype=np.int64),
        sess=np.full(n, sess, np.int64),
        iid=np.ones(n, np.int64),
        o=np.asarray(o, dtype=float),
        h=np.asarray(h, dtype=float),
        lo=np.asarray(lo, dtype=float),
        c=np.asarray(c, dtype=float),
        v=np.ones(n),
        tod=np.zeros(n, np.int64),
        nyday=np.full(n, sess, np.int64),
    )


def _t(hhmmss: str) -> int:
    return int(R.ny_ts(D0, R.hms(hhmmss))[0])


# ---- clock ---------------------------------------------------------------------------------


def test_ny_ts_daylight_and_standard() -> None:
    # 08:20 New York is 12:20 UTC in daylight time and 13:20 UTC in standard time
    summer = R.ny_ts(R.day_num(date(2015, 7, 1)), R.hms("08:20"))[0]
    winter = R.ny_ts(R.day_num(date(2015, 1, 7)), R.hms("08:20"))[0]
    assert (summer // NS) % 86400 == 12 * 3600 + 20 * 60
    assert (winter // NS) % 86400 == 13 * 3600 + 20 * 60


def test_clock_px_uses_bars_starting_before_and_staleness() -> None:
    ts = [_t("08:23:00"), _t("08:25:00")]
    tp = _tape(ts, [1, 2], [1, 2], [1, 2], [10.0, 20.0])
    px, i = R.clock_px(tp, D0, _t("08:25:00"))
    assert px[0] == 10.0  # the 08:25 bar starts at T, so it is not "before T"
    assert i[0] == 0
    px2, _ = R.clock_px(tp, D0, _t("08:31:00"))
    assert math.isnan(px2[0])  # last bar more than 300 s old


def test_tokyo_literal_and_correct_clock() -> None:
    d = np.array([R.day_num(date(2015, 7, 7)), R.day_num(date(2015, 1, 7))], dtype=np.int64)
    lit = R.tokyo_start(d, literal=True)
    cor = R.tokyo_start(d, literal=False)
    # literal batch text: 19:00 NY in daylight time (23:00 UTC), 20:00 in standard time (01:00 UTC)
    assert (lit[0] // NS) % 86400 == 23 * 3600
    assert (lit[1] // NS) % 86400 == 1 * 3600
    # 09:00 Tokyo is 00:00 UTC on both dates
    assert (cor // NS % 86400 == 0).all()


# ---- TAILREV ---------------------------------------------------------------------------------


def test_tailrev_signal_two_of_three() -> None:
    pat = np.array([1, 0, 1, 1, -1, -1, 1, -1, -1], dtype=np.int64)
    sig = R.tailrev_signal(pat)
    assert sig[3] == 1  # d-1..d-3 = 1, 0, 1
    assert sig[4] == 0  # bearish today, prior three hold one bearish
    assert sig[8] == -1  # prior three: -1, 1, -1


# ---- zigzag ---------------------------------------------------------------------------------


def test_zigzag_confirms_high_only_after_k_atr_drop() -> None:
    h = [10.0, 11.0, 12.0, 11.5, 10.5, 9.9, 10.0]
    lo = [9.5, 10.5, 11.5, 11.0, 10.0, 9.5, 9.6]
    a = [1.0] * 7
    pv = R.zigzag(h, lo, a, 0, 7, k=2.0)
    # the low of bar 0 is confirmed first (bar 2 high 12 >= 9.5 + 2), then the high of bar 2
    assert pv.kind[:2] == [-1, 1]
    assert pv.tk[0] == 2
    assert pv.price[1] == 12.0
    assert pv.tp[1] == 2
    assert pv.tk[1] == 4  # first low <= 12 - 2 is bar 4 (10.0), never before it


# ---- order resolution -------------------------------------------------------------------------


def test_stop_fills_one_tick_worse_and_wins_ties() -> None:
    tick = 1 / 64
    t0 = _t("10:00:00")
    ts = [t0 - NS, t0, t0 + NS, t0 + 2 * NS]
    # short at px(t0) = 100; second t0 + 1 trades both the stop (101) and the target
    tp = _tape(ts, [100, 100, 100, 100], [100, 100, 101, 100], [100, 100, 98, 100], [100] * 4)
    od = R.Order(arm="x", root="ZN", sess=D0, side=-1, mode="last", t0=t0, stop=101.0, target=99.0,
                 hold_ns=3600 * NS)  # fmt: skip
    f = R.resolve(tp, od, tick)
    assert f is not None
    assert f.reason == "stop"
    assert f.exit == pytest.approx(101.0 + tick)


def test_target_needs_one_tick_through() -> None:
    tick = 1 / 64
    t0 = _t("10:00:00")
    ts = [t0 - NS, t0 + NS, t0 + 2 * NS, t0 + 3 * NS]
    lows = [100, 99.0, 99.0 - tick, 99]
    tp = _tape(ts, [100] * 4, [100] * 4, lows, [100, 99, 99, 99])
    od = R.Order(arm="x", root="ZN", sess=D0, side=-1, mode="last", t0=t0, target=99.0,
                 hold_ns=3600 * NS)  # fmt: skip
    f = R.resolve(tp, od, tick)
    assert f is not None
    assert f.reason == "target"
    assert f.x_clock == ts[2] + NS  # a touch at 99 (second 1) does not fill; second 2 does


def test_limit_fill_needs_trade_through_and_time_exit() -> None:
    tick = 1 / 64
    t0 = _t("11:00:00")
    ts = [t0 + NS, t0 + 2 * NS, t0 + 3 * NS, t0 + 10 * NS]
    tp = _tape(
        ts, [100] * 4, [100.1] * 4, [100.0, 100.0 - tick, 100.0, 100.0], [100, 100, 100.05, 100.08]
    )
    od = R.Order(arm="x", root="ZN", sess=D0, side=1, mode="limit", t0=t0, t1=t0 + 3600 * NS,
                 limit=100.0, stop=99.0, target=105.0, t_hard=t0 + 5 * NS)  # fmt: skip
    f = R.resolve(tp, od, tick)
    assert f is not None
    assert f.entry == 100.0
    assert f.e_idx == 1  # the first bar only touches the limit
    assert f.reason == "time"
    assert f.exit == pytest.approx(100.05)  # last trade before t_hard


def test_skip_when_entry_beyond_stop() -> None:
    t0 = _t("02:00:00")
    tp = _tape([t0 - NS, t0 + NS], [100, 100], [100, 100], [100, 100], [101.0, 101.0])
    od = R.Order(arm="x", root="ZB", sess=D0, side=-1, mode="last", t0=t0, stop=100.5,
                 target_off=6 / 32, hold_ns=3600 * NS)  # fmt: skip
    assert R.resolve(tp, od, 1 / 32) is None


# ---- ONINV / SETLVL -------------------------------------------------------------------------


def test_oninv_side() -> None:
    c = np.full(60, 101.0)
    v = np.ones(60)
    assert R.oninv_side(c, v, 100.0) == -1
    c2 = c.copy()
    c2[0] = 99.0
    v2 = np.ones(60)
    v2[0] = 100.0  # the one bar below carries most volume
    assert R.oninv_side(c2, v2, 100.0) == 0
    assert R.oninv_side(np.full(60, 99.0), v, 100.0) == 1
    assert R.oninv_side(np.full(59, 101.0), np.ones(59), 100.0) == 0  # too few bars


def test_touch_side() -> None:
    tick = 1 / 32
    s = 100.0
    o = np.array([99.5, 99.6, 99.9])
    h = np.array([99.6, 99.8, 100.0 - tick])
    lo = np.array([99.4, 99.5, 99.8])
    c = np.array([99.6, 99.7, 99.9])
    assert R.touch_side(o, h, lo, c, s, tick) == (2, -1)  # from below
    assert R.touch_side(o, h - 1, lo - 1, c - 1, s, tick) == (-1, 0)


# ---- statistics --------------------------------------------------------------------------------


def test_floored_t_and_holm() -> None:
    x = np.array([1.0, -1.0] * 50) + 0.1
    assert R.floored_t(x) <= R.iid_t(x) + 1e-12
    hp = R.holm({"a": 0.01, "b": 0.04, "c": 0.5})
    assert hp == {"a": 0.03, "b": 0.08, "c": 0.5}


def test_check_seal_raises() -> None:
    with pytest.raises(AssertionError):
        R.check_seal([R.day_num(date(2025, 1, 2))])


# ---- outputs (after a run) ------------------------------------------------------------------


@pytest.mark.skipif(not (HERE / "results.json").is_file(), reason="run_b36a.py not run yet")
def test_results_sealed() -> None:
    res = json.loads((HERE / "results.json").read_text())
    assert date.fromisoformat(res["max_session_loaded"]) < date(2025, 1, 1)


@pytest.mark.skipif(not (HERE / "trials.jsonl").is_file(), reason="run_b36a.py not run yet")
def test_trials_format() -> None:
    ids = {a for arms in R.ARMS.values() for a in arms}
    pat = re.compile(r"^[A-Z]+-1/[A-Za-z0-9]+/[a-z0-9-]+$")
    for line in (HERE / "trials.jsonl").read_text().splitlines():
        row = json.loads(line)
        assert row["candidate_id"] in ids
        assert pat.match(row["candidate_id"])
        assert row["candidate_id"].count("/") == 2
        assert row["run_id"] == "claude-r0-20261208"
        assert row["cost_id"] == "desk-v1"
        assert row["status"] == "ok"
        assert len(row["code"]) == 64
        assert all(v is not None for v in row.values())
