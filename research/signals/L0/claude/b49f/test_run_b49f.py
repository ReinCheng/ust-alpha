"""Known-answer tests of the L0 batch 49 screen F (``run_b49f.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b49f -q``. Synthetic data, except the
``localdata`` tests, which read the partition list and the written ``results.json`` and
``trials.jsonl``. The tests fix: the 60/40 weight tracker (known answer, month-end reset, blocked
last three sessions); the event windows use only bars starting before t0 + 20 min; the size
threshold uses only strictly earlier events; the trade ledger; the release clock; the seal; and the
refusal of the post-pass read by default.
"""

import importlib.util
import json
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pytest

from ustalpha.decisions import validate_trial

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b49f.py"
    spec = importlib.util.spec_from_file_location("run_b49f_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


# ------------------------------------------------------------------ weight tracker


def test_tracker_known_answer() -> None:
    """Two 5% equity days drift w from 0.60 to 0.62317: only the 1.5% and 2% books fire."""
    r_es = np.array([0.05, 0.05, 0.0, 0.0])
    r_zn = np.zeros(4)
    no = np.zeros(4, dtype=bool)
    w1 = 0.6 * 1.05 / (0.6 * 1.05 + 0.4)
    w2 = w1 * 1.05 / (w1 * 1.05 + (1 - w1))
    assert w1 == pytest.approx(0.611650, abs=1e-6)
    assert w2 == pytest.approx(0.623175, abs=1e-6)
    for delta, fires in ((0.015, True), (0.020, True), (0.025, False)):
        w, side = R.track(r_es, r_zn, no, no, delta=delta)
        assert w[0] == pytest.approx(w1)
        assert w[1] == pytest.approx(w2)
        assert side[0] == 0
        assert side[1] == (1.0 if fires else 0.0)
        if fires:  # reset to 0.60 after the trigger: flat returns keep it there
            assert w[2] == pytest.approx(0.60)
        else:
            assert w[2] == pytest.approx(w2)


def test_tracker_bond_rally_goes_short_and_blocked_days_do_not_fire() -> None:
    """Bonds outperform -> w < w* -> short; the last three sessions never fire; month-end resets."""
    r_es = np.array([-0.05, 0.0, 0.0])
    r_zn = np.array([0.02, 0.0, 0.0])
    no = np.zeros(3, dtype=bool)
    w, side = R.track(r_es, r_zn, no, no, delta=0.015)
    expect = 0.6 * 0.95 / (0.6 * 0.95 + 0.4 * 1.02)
    assert w[0] == pytest.approx(expect)
    assert 0.6 - expect > 0.015
    assert side[0] == -1.0
    blocked = np.array([True, False, False])
    w, side = R.track(r_es, r_zn, no, blocked, delta=0.015)
    assert side.tolist() == [0.0, -1.0, 0.0]  # the drift is carried to the first open session
    assert w[1] == pytest.approx(expect)
    month_last = np.array([True, False, False])
    w, side = R.track(r_es, r_zn, month_last, blocked, delta=0.015)
    assert (side == 0).all()
    assert w[1] == pytest.approx(0.60)  # reset after the month's last session


def test_tracker_missing_returns_carry_the_weight() -> None:
    """A missing return leaves the weight unchanged and never fires."""
    r_es = np.array([0.05, math.nan, 0.05])
    r_zn = np.zeros(3)
    no = np.zeros(3, dtype=bool)
    w, side = R.track(r_es, r_zn, no, no, delta=0.015)
    assert w[1] == pytest.approx(w[0])
    assert side[1] == 0
    assert side[2] == 1.0


def test_calendar_month_flags() -> None:
    """Last session and last three sessions of each month."""
    days = [date(2020, 1, d) for d in (27, 28, 29, 30, 31)] + [date(2020, 2, 3), date(2020, 2, 4)]
    cal = R.make_calendar(days)
    assert cal.month_last.tolist() == [False, False, False, False, True, False, True]
    assert cal.blocked.tolist() == [False, False, True, True, True, True, True]


# ------------------------------------------------------------------ event windows


def _tape(day: date, iid: int, t0: int, minutes: range, base: float) -> dict:
    ts = np.array([t0 + m * R.MIN_NS for m in minutes], dtype=np.int64)
    cl = base + 0.01 * np.arange(len(ts), dtype=float)
    return {(day, iid): (ts, cl)}


def test_event_window_uses_only_bars_before_t0_plus_20m() -> None:
    """Changing bars that start at or after t0 + 20 min never changes dR or dE."""
    day = date(2019, 3, 20)
    t0 = R.ny_ns(day, 14 * 60)
    legs = [11, 12, 13, 14]
    stir: dict = {}
    for k, iid in enumerate(legs):
        stir |= _tape(day, iid, t0, range(-30, 40), 97.0 + k)
    es = _tape(day, 7, t0, range(-30, 40), 2800.0)
    base = R.event_signal(stir, es, sess=day, legs=legs, es_iid=7, t0_ns=t0)
    assert all(np.isfinite(base))
    # bar starting t0+19 closes at t0+20: it is the last one used
    ts, cl = stir[(day, 11)]
    assert cl[ts < t0 + 20 * R.MIN_NS][-1] == pytest.approx(97.0 + 0.01 * 49)

    def bump(tape: dict, after: int, by: float) -> dict:
        out = {}
        for key, (t, c) in tape.items():
            c2 = c.copy()
            c2[t >= after] += by
            out[key] = (t, c2)
        return out

    late = t0 + 20 * R.MIN_NS
    same = R.event_signal(
        bump(stir, late, 5.0), bump(es, late, 50.0), sess=day, legs=legs, es_iid=7, t0_ns=t0
    )
    assert same == base
    early = t0 + 19 * R.MIN_NS
    moved = R.event_signal(bump(stir, early, 5.0), es, sess=day, legs=legs, es_iid=7, t0_ns=t0)
    assert moved[0] != base[0]
    # dR: rates = 100 - price, mean over legs, bp; each leg's price rose 30 bars x 0.01
    assert base[0] == pytest.approx(-30.0)


def test_price_before_staleness_and_missing() -> None:
    """Only bars starting in [t - 15 min, t) count."""
    day = date(2019, 3, 20)
    t0 = R.ny_ns(day, 10 * 60)
    tape = _tape(day, 1, t0, range(-20, -16), 100.0)  # last bar starts t0 - 17 min
    assert math.isnan(R.price_before(tape, day, 1, t0))
    assert R.price_before(tape, day, 1, t0 - 3 * R.MIN_NS) == pytest.approx(100.03)
    assert math.isnan(R.price_before(tape, day, 2, t0))


def test_size_threshold_strictly_earlier_and_burn_in() -> None:
    """Median of the previous 20 valid |dR|; NaN for the first 20; invalid events skipped."""
    n = 25
    t0 = list(range(n))
    d_r = np.arange(1, n + 1, dtype=float)
    d_r[3] = math.nan
    thr = R.size_thresholds(t0, d_r)
    assert np.isnan(thr[:21]).all()  # 20 valid events are complete only after index 20
    assert thr[21] == pytest.approx(np.median([v for v in d_r[:21] if np.isfinite(v)]))
    # an event's own value never enters its threshold
    d2 = d_r.copy()
    d2[22] = 1e6
    assert R.size_thresholds(t0, d2)[22] == thr[22]
    # order follows t0, not the list order
    perm = np.random.default_rng(0).permutation(n)
    thr_p = R.size_thresholds([t0[i] for i in perm], d_r[perm])
    np.testing.assert_array_equal(thr_p, thr[perm])


def test_shock_classes() -> None:
    """Rates up and equities down is hawkish; same signs are information; zero is none."""
    assert R.shock_of(1.0, -0.01) == "hawkish"
    assert R.shock_of(-1.0, 0.01) == "dovish"
    assert R.shock_of(1.0, 0.01) == "information"
    assert R.shock_of(0.0, 0.01) == "none"
    assert R.shock_of(math.nan, 0.01) == "none"


def test_release_clock() -> None:
    """A Chair event is dropped when 08:30/10:00/13:00/14:00 is in [t0 - 10m, t0 + 25m]."""
    assert R.chair_release_clock(8 * 60 + 5)
    assert not R.chair_release_clock(8 * 60 + 4)
    assert R.chair_release_clock(8 * 60 + 40)
    assert not R.chair_release_clock(8 * 60 + 41)
    assert R.chair_release_clock(10 * 60)
    assert not R.chair_release_clock(9 * 60 + 30)
    assert not R.chair_release_clock(11 * 60)


# ------------------------------------------------------------------ ledger


def test_leg_ledger_and_trade() -> None:
    """Mark-to-market pieces sum to the trade; a missing exit mark drops the trade."""
    idx = np.array([0, 1, 2, 4], dtype=np.int64)
    px = np.array([100.0, 101.0, 100.5, 102.0])
    got = R.leg_ledger(99.0, idx, px, 1, 4)
    assert got is not None
    np.testing.assert_array_equal(got[0], [1, 2, 4])
    np.testing.assert_allclose(got[1], [2.0, -0.5, 1.5])
    assert R.leg_ledger(99.0, idx, px, 1, 3) is None
    mkt = R.Market(marks={"ZN": {5: (idx, px)}}, rt_bp={"ZN": 0.2}, dv01={"ZN": np.full(5, 8.0)})
    book = R.Book()
    leg = R.Leg(root="ZN", iid=5, side=-1.0, entry_px=99.0, dv01_bp=8.0)
    ok = R.add_trade(book, mkt, [leg], first_idx=1, exit_idx=4, entry_idx=0, weight=0.5, info={})
    assert ok
    tr = book.trades[0]
    assert tr["gross"] == pytest.approx(-3.0 * 100.0 / 8.0)
    assert tr["cost"] == pytest.approx(0.2)
    en = np.array(book.entries)
    assert en[:, 2].sum() == pytest.approx(0.5 * tr["gross"])  # weighted ledger
    assert en[:, 3].sum() == pytest.approx(0.5 * 0.2)  # half the cost at entry, half at exit
    assert not R.add_trade(
        book, mkt, [leg], first_idx=1, exit_idx=3, entry_idx=0, weight=1.0, info={}
    )
    assert book.dropped == {"no_exit_mark": 1}


def test_floored_t_is_at_most_iid_t() -> None:
    """The floored t never exceeds the iid t."""
    x = np.random.default_rng(1).normal(0.1, 1.0, 500)
    iid = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    assert R.floored_t(x) <= iid + 1e-12


# ------------------------------------------------------------------ seal and post-pass


def test_default_config_is_sealed_and_post_pass_refused_by_default() -> None:
    """The default run ends 2024-12-31 and reports no 2025+ window; the guard raises after it."""
    cfg = R.make_config()
    assert not cfg.post_pass
    assert cfg.data_end == date(2024, 12, 31)
    assert all(hi < date(2025, 1, 1) for _, hi in cfg.windows.values())
    assert "postpass" not in cfg.windows
    with pytest.raises(R.SealError):
        R.guard("probe", [date(2024, 12, 31), date(2025, 1, 2)], cfg.data_end)
    ap_default = R.make_config(post_pass=False)
    assert ap_default.out_name == "results.json"
    pp = R.make_config(post_pass=True)
    assert pp.data_end == date(2026, 11, 30)
    assert pp.out_name != "results.json"


def test_cli_default_is_not_post_pass(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the flag, main builds the sealed config (the run itself is stubbed)."""
    seen: list = []
    monkeypatch.setattr(R, "run", lambda cfg: seen.append(cfg) or {})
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
    rows = [json.loads(x) for x in tri_path.read_text().splitlines() if x.strip()]
    assert rows
    for r in rows:
        assert validate_trial(r) == []
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
        assert r["run_id"] == "claude-r1-20261210"
        assert r["sample"] in {"development", "validation", "recent"}
        card, arm, variant = r["candidate_id"].split("/")
        assert card.count("-") == 1
        assert arm.isalnum()
        assert variant == "b49f"
    assert "/" + "Users/" not in tri_path.read_text()
    assert "/" + "Users/" not in res_path.read_text()
