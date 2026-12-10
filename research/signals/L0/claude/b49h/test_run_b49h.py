"""Known-answer tests of the L0 batch 49b screen H (``run_b49h.py``, REBALDR-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b49h -q``. Synthetic data, except the
``localdata`` tests, which read the partition list and the written ``results.json`` and
``trials.jsonl``. The tests fix: the continuous 60/40 weight tracker (known answer, month-end reset
only, missing returns carried); the position rule (clip, unclipped S2, flat last three sessions);
that a position uses only marks up to its 15:00 mark; the ledger (latency fill, roll, costs); the
seal; and the refusal of the post-pass read.
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from ustalpha.decisions import validate_trial

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b49h.py"
    spec = importlib.util.spec_from_file_location("run_b49h_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


# ------------------------------------------------------------------ tracker and position


def test_tracker_known_answer_no_trigger_reset() -> None:
    """Two 5% equity days: w 0.611650, 0.623175, then carried (no reset after a large drift)."""
    r_es = np.array([0.05, 0.05, 0.0, 0.0])
    r_zn = np.zeros(4)
    w = R.track_continuous(r_es, r_zn, np.zeros(4, dtype=bool))
    w1 = 0.6 * 1.05 / (0.6 * 1.05 + 0.4)
    w2 = w1 * 1.05 / (w1 * 1.05 + (1 - w1))
    assert w[0] == pytest.approx(0.611650, abs=1e-6)
    assert w[1] == pytest.approx(0.623175, abs=1e-6)
    assert w[0] == pytest.approx(w1)
    assert w[2] == pytest.approx(w2)
    assert w[3] == pytest.approx(w2)
    x = R.target_position(w, np.zeros(4, dtype=bool), clip=True)
    np.testing.assert_allclose(x, [(w1 - 0.6) / 0.02, 1.0, 1.0, 1.0])
    s2 = R.target_position(w, np.zeros(4, dtype=bool), clip=False)
    assert s2[1] == pytest.approx((w2 - 0.6) / 0.02)
    assert s2[1] > 1.0


def test_tracker_month_end_reset_and_bond_rally() -> None:
    """Bonds outperform -> w < 0.60 -> short; reset to 0.60 only after the month's last session."""
    r_es = np.array([-0.05, 0.0, 0.0])
    r_zn = np.array([0.02, 0.0, 0.0])
    expect = 0.6 * 0.95 / (0.6 * 0.95 + 0.4 * 1.02)
    w = R.track_continuous(r_es, r_zn, np.zeros(3, dtype=bool))
    np.testing.assert_allclose(w, [expect] * 3)
    x0 = R.target_position(w, np.zeros(3, dtype=bool), clip=True)[0]
    assert x0 == pytest.approx((expect - 0.6) / 0.02)
    assert -1.0 < x0 < -0.85
    w = R.track_continuous(r_es, r_zn, np.array([True, False, False]))
    assert w[0] == pytest.approx(expect)  # the update happens before the reset
    np.testing.assert_allclose(w[1:], [0.6, 0.6])


def test_tracker_missing_returns_carry_the_weight() -> None:
    """A missing return leaves w unchanged."""
    r_es = np.array([0.05, math.nan, 0.05])
    w = R.track_continuous(r_es, np.zeros(3), np.zeros(3, dtype=bool))
    assert w[1] == pytest.approx(w[0])
    assert w[2] > w[1]


def test_position_flat_on_blocked_sessions() -> None:
    """The last three sessions of each month are flat; the band is 2% of weight per unit."""
    w = np.array([0.61, 0.59, 0.65, 0.61])
    blocked = np.array([False, False, True, False])
    x = R.target_position(w, blocked, clip=True)
    np.testing.assert_allclose(x, [0.5, -0.5, 0.0, 0.5])


def test_calendar_month_flags() -> None:
    """Last session and last three sessions of each month."""
    days = [date(2020, 1, d) for d in (27, 28, 29, 30, 31)] + [date(2020, 2, 3), date(2020, 2, 4)]
    cal = R.make_calendar(days)
    assert cal.month_last.tolist() == [False, False, False, False, True, False, True]
    assert cal.blocked.tolist() == [False, False, True, True, True, True, True]


def _synthetic(n: int, seed: int) -> tuple:
    rng = np.random.default_rng(seed)
    days = [date(2019, 1, 2) + timedelta(days=i) for i in range(n)]
    cal = R.make_calendar(days)
    es = 2500.0 * np.cumprod(1 + rng.normal(0, 0.01, n))
    zn = 120.0 * np.cumprod(1 + rng.normal(0, 0.003, n))
    marks = {
        "ES": {(d, 1): float(p) for d, p in zip(days, es, strict=True)},
        "ZN": {(d, 2): float(p) for d, p in zip(days, zn, strict=True)},
    }
    fronts = {("ES", d): 1 for d in days} | {("ZN", d): 2 for d in days}
    return cal, marks, fronts


def _positions(cal, marks, fronts) -> np.ndarray:  # noqa: ANN001
    r_es = R.same_contract_returns(marks["ES"], fronts, "ES", cal)
    r_zn = R.same_contract_returns(marks["ZN"], fronts, "ZN", cal)
    w = R.track_continuous(r_es, r_zn, cal.month_last)
    return np.asarray(R.target_position(w, cal.blocked, clip=False), dtype=float)


def test_position_uses_only_marks_up_to_its_session() -> None:
    """Changing any mark after session t leaves x_0..x_t unchanged; changing mark t moves x_t."""
    cal, marks, fronts = _synthetic(80, 3)
    base = _positions(cal, marks, fronts)
    for t in (5, 20, 40, 61):
        bumped = {r: dict(m) for r, m in marks.items()}
        for (d, i), p in marks["ES"].items():
            if d > cal.days[t]:
                bumped["ES"][(d, i)] = p * 1.3
        for (d, i), p in marks["ZN"].items():
            if d > cal.days[t]:
                bumped["ZN"][(d, i)] = p * 0.9
        got = _positions(cal, bumped, fronts)
        np.testing.assert_array_equal(got[: t + 1], base[: t + 1])
        assert not np.array_equal(got[t + 1 :], base[t + 1 :])
    moved = {r: dict(m) for r, m in marks.items()}
    t = 10
    assert not cal.blocked[t]
    moved["ES"][(cal.days[t], 1)] *= 1.05
    assert _positions(cal, moved, fronts)[t] != base[t]


# ------------------------------------------------------------------ ledger


def test_ledger_known_answer_latency_roll_and_costs() -> None:
    """Hand-computed ledger: open, resize, roll, close; fills one bar after the mark."""
    days = [date(2020, 3, d) for d in (2, 3, 4, 5, 6)]
    x = np.array([0.5, 1.0, 1.0, 0.0, 0.0])
    fronts = [7, 7, 8, 8, 8]
    marks = {
        (days[0], 7): 100.0,
        (days[1], 7): 101.0,
        (days[2], 7): 100.0,
        (days[2], 8): 99.0,
        (days[3], 8): 99.5,
        (days[4], 8): 99.0,
    }
    first = {(days[0], 7): 100.25, (days[1], 7): 101.5, (days[2], 8): 99.25}
    dv = np.full(5, 10.0)
    led = R.build_ledger(
        x,
        fronts=fronts,
        marks=marks,
        first=first,
        days=days,
        dv01_bp=dv,
        order_bp=0.1,
        stress_side=[0.2] * 5,
    )
    k = 100.0 / 10.0  # bp per point per unit
    # session 1: hold 0.5 from mark 0, minus slippage of opening 0.5 at 100.25
    s1 = 0.5 * (101.0 - 100.0) * k - 0.5 * 0.25 * k
    # session 2: hold 1.0 on contract 7, minus slippage of the +0.5 change at 101.5
    s2 = 1.0 * (100.0 - 101.0) * k - 0.5 * 0.5 * k
    # session 3: roll on session 2: close 1.0 of 7 (no first bar: fill at the mark), open 1.0 of 8
    s3 = 1.0 * (99.5 - 99.0) * k - 1.0 * 0.25 * k
    # session 4: close 1.0 of 8 on session 3 (no first bar: at the mark)
    np.testing.assert_allclose(led.gross, [0.0, s1, s2, s3, 0.0])
    np.testing.assert_allclose(led.turnover, [0.0, 0.5, 0.5, 2.0, 1.0])
    np.testing.assert_allclose(led.cost, 0.1 * led.turnover)
    np.testing.assert_allclose(led.stress, 0.2 * led.turnover)
    np.testing.assert_allclose(led.position, x)
    assert led.counts["roll"] == 1
    assert led.counts["fill_at_mark_no_first_bar"] == 2
    d1 = R.build_ledger(
        x,
        fronts=fronts,
        marks=marks,
        first=None,
        days=days,
        dv01_bp=dv,
        order_bp=0.1,
        stress_side=[0.2] * 5,
    )
    np.testing.assert_allclose(d1.gross, [0.0, 0.5 * k, -1.0 * k, 0.5 * k, 0.0])


def test_ledger_missing_next_mark_goes_flat_and_last_session_flat() -> None:
    """No mark on t + 1 sets x_t to 0; the calendar's last session is always flat."""
    days = [date(2020, 3, d) for d in (2, 3, 4)]
    marks = {(days[0], 7): 100.0, (days[2], 7): 101.0}
    led = R.build_ledger(
        np.array([1.0, 1.0, 1.0]),
        fronts=[7, 7, 7],
        marks=marks,
        first=None,
        days=days,
        dv01_bp=np.full(3, 10.0),
        order_bp=0.1,
        stress_side=[0.2] * 3,
    )
    np.testing.assert_allclose(led.position, [0.0, 0.0, 0.0])
    assert led.counts["flat_no_mark"] == 2
    assert led.counts["flat_last_session"] == 1
    assert led.gross.sum() == 0.0


def test_floored_t_is_at_most_iid_t() -> None:
    """The floored t never exceeds the iid t."""
    x = np.random.default_rng(1).normal(0.1, 1.0, 500)
    iid = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    assert R.floored_t(x) <= iid + 1e-12


# ------------------------------------------------------------------ seal and post-pass


def test_default_config_is_sealed() -> None:
    """The default run ends 2024-12-31 and reports no 2025+ window; the guard raises after it."""
    cfg = R.make_config()
    assert not cfg.post_pass
    assert cfg.data_end == date(2024, 12, 31)
    assert all(hi < date(2025, 1, 1) for _, hi in cfg.windows.values())
    with pytest.raises(R.SealError):
        R.guard("probe", [date(2024, 12, 31), date(2025, 1, 2)], cfg.data_end)
    pp = R.make_config(post_pass=True)
    assert pp.data_end == date(2026, 11, 30)
    assert pp.out_name != "results.json"


def test_post_pass_refused_without_pass(tmp_path: Path) -> None:
    """Refused with no sealed results, with no H1 pass, and when the read already happened."""
    sealed, out = tmp_path / "results.json", tmp_path / "results_postpass.json"
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(sealed, out)
    fail = {"arms": {"H1": {"l0": {"pass": False}, "book": {"book_candidate": True}}}}
    sealed.write_text(json.dumps({R.CARD: fail}))
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(sealed, out)
    ok = {"arms": {"H1": {"l0": {"pass": True}, "book": {"book_candidate": True}}}}
    sealed.write_text(json.dumps({R.CARD: ok}))
    R.check_post_pass_allowed(sealed, out)  # allowed once
    out.write_text("{}")
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(sealed, out)


def test_cli_post_pass_refused_and_default_sealed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``--post-pass-read`` never reaches ``run`` without a pass; the default builds the seal."""
    seen: list = []
    monkeypatch.setattr(R, "run", lambda cfg: seen.append(cfg) or {})
    monkeypatch.setattr(R, "HERE", tmp_path)
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"])
    assert seen == []
    monkeypatch.setattr(R, "LOADED", {"x": "2024-12-31"})
    with pytest.raises(KeyError):  # the stub returns no card results
        R.main([])
    assert seen[0].post_pass is False
    assert seen[0].data_end == date(2024, 12, 31)


@pytest.mark.localdata
def test_partitions_after_2024_never_opened() -> None:
    """The default file lists stop at year=2024."""
    try:
        files = R.bar_files("ZN", R.SEAL_END)
    except FileNotFoundError:
        pytest.skip("no local bars")
    assert files
    assert not any("year=2025" in f or "year=2026" in f for f in files)


@pytest.mark.localdata
def test_written_results_and_trials() -> None:
    """Seal record before 2025; trial rows valid, finite, one hyphen in the ID."""
    res_path, tri_path = HERE / "results.json", HERE / "trials.jsonl"
    if not res_path.exists() or not tri_path.exists():
        pytest.skip("not run yet")
    res = json.loads(res_path.read_text())
    assert max(res["seal"]["latest_date_loaded"].values()) < "2025-01-01"
    assert res["config"]["post_pass_read"] is False
    assert not (HERE / "results_postpass.json").exists()
    rows = [json.loads(x) for x in tri_path.read_text().splitlines() if x.strip()]
    assert rows
    for r in rows:
        assert validate_trial(r) == []
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
        assert r["run_id"] == "claude-r1-20261210"
        assert r["sample"] in {"development", "validation", "recent"}
        card, arm, variant = r["candidate_id"].split("/")
        assert card == "REBALDR-1"
        assert card.count("-") == 1
        assert arm.isalnum()
        assert variant == "b49h"
    home = "/" + "Users/"
    for p in (tri_path, res_path, HERE / "REPORT.md"):
        assert home not in p.read_text()
