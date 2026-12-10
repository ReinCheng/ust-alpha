"""Known-answer tests of the batch 49 screen E (``run_b49e.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b49e -q``. Synthetic data, except the
tests that read the written ``results.json`` and ``trials.jsonl`` (seal record, finite values, id
format). They fix: the 60/40 weight tracker and its triggers; the shock reads no bar starting
after t0 + 19m; the shock classes and the size filter use only earlier events; the one-contract
rule; the statistics helpers; the seal; and the refusal of the post-pass read by default.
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

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b49e.py"
    spec = importlib.util.spec_from_file_location("run_b49e_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


# ------------------------------------------------------------------ REBALTH-1 weight tracker


def test_weight_tracker_known_answer() -> None:
    """ES +10% and ZN flat from 0.60: w = 0.66 / 1.06 (> 1.5% off), long, then reset."""
    r_es = np.array([0.0, 0.10, 0.0, 0.0])
    r_zn = np.zeros(4)
    rank = np.array([10, 9, 8, 7])
    w, sign = R.rebal_triggers(r_es, r_zn, rank, 0.015)
    assert w[1] == pytest.approx(0.66 / 1.06)
    assert sign.tolist() == [0, 1, 0, 0]
    assert w[2] == pytest.approx(0.60)  # reset after the trigger


def test_weight_tracker_short_and_accumulation() -> None:
    """Bonds +8%: w = 0.6 / 1.032, short; small drifts accumulate until they pass delta."""
    r_zn = np.array([0.0, 0.08, 0.0])
    w, sign = R.rebal_triggers(np.zeros(3), r_zn, np.array([9, 8, 7]), 0.015)
    assert w[1] == pytest.approx(0.60 / (0.60 + 0.40 * 1.08))
    assert sign[1] == -1  # equities underweight: rebalancers sell bonds -> short
    r_es = np.array([0.0, 0.05, 0.05, 0.0])
    w2, s2 = R.rebal_triggers(r_es, np.zeros(4), np.array([9, 8, 7, 6]), 0.02)
    first = 0.63 / 1.03
    assert w2[1] == pytest.approx(first)
    assert s2[1] == 0
    assert w2[2] == pytest.approx(first * 1.05 / (first * 1.05 + (1 - first)))
    assert s2[2] == 1


def test_weight_tracker_month_end_rules() -> None:
    """No trigger on the last three sessions; the last session resets the weight."""
    r_es = np.array([0.0, 0.10, 0.0, 0.0, 0.0])
    rank = np.array([4, 2, 1, 0, 5])  # session 1 is third-last of its month
    w, sign = R.rebal_triggers(r_es, np.zeros(5), rank, 0.015)
    assert sign.tolist() == [0, 0, 0, 0, 0]
    assert w[2] == pytest.approx(0.66 / 1.06)  # still drifted
    assert w[4] == pytest.approx(0.60)  # reset at the month's last session


def test_month_rank() -> None:
    """Rank 0 is the last session of each month."""
    cal = R.make_calendar(
        [date(2020, 1, 29), date(2020, 1, 30), date(2020, 1, 31), date(2020, 2, 3)]
    )
    assert cal.month_rank.tolist() == [2, 1, 0, 0]


# ------------------------------------------------------------------ FOMCSIGN-1 signal


def _bars(minutes: list[int], closes: list[float], day: date, inst: int) -> object:
    m = np.array(minutes, dtype=np.int64)
    c = np.array(closes, dtype=float)
    return R.Bars(data={(day, inst): (m, c)})


def test_shock_reads_only_bars_up_to_t0_plus_20() -> None:
    """The shock uses bars ending by t0+20m; bars starting at t0+20m or later change nothing."""
    day, t0 = date(2015, 6, 17), 14 * 60
    mins = list(range(t0 - 70, t0 + 40))
    es_px = [2000.0 + 0.25 * k for k in range(len(mins))]
    pk = [99.0 - 0.001 * k for k in range(len(mins))]
    es = _bars(mins, es_px, day, 1)
    packs = R.Bars(data={(day, i): (np.array(mins), np.array(pk)) for i in (11, 12, 13, 14)})
    s = R.shock(es, packs, day, t0, es_inst=1, legs=[11, 12, 13, 14])
    assert s.last_bar_start <= t0 + R.POST_MIN - 1
    # known answer: price at T is the close of the bar starting at T - 1
    k0, k1 = mins.index(t0 - 11), mins.index(t0 + 19)
    assert s.d_e == pytest.approx(es_px[k1] / es_px[k0] - 1.0)
    assert s.d_r_bp == pytest.approx(-(pk[k1] - pk[k0]) * 100.0)
    # perturb every bar starting at or after t0 + 20m: the signal is unchanged
    later = [m >= t0 + R.POST_MIN for m in mins]
    es2 = _bars(
        mins, [p * (5.0 if lt else 1.0) for p, lt in zip(es_px, later, strict=True)], day, 1
    )
    pk2 = np.array([p - (1.0 if lt else 0.0) for p, lt in zip(pk, later, strict=True)])
    packs2 = R.Bars(data={(day, i): (np.array(mins), pk2) for i in (11, 12, 13, 14)})
    s2 = R.shock(es2, packs2, day, t0, es_inst=1, legs=[11, 12, 13, 14])
    assert (s2.d_r_bp, s2.d_e) == (s.d_r_bp, s.d_e)


def test_price_at_staleness_and_missing() -> None:
    """Last bar ending by T, at most 60 minutes old."""
    day = date(2016, 3, 16)
    b = _bars([600, 650, 700], [0.5, 1.0, 2.0], day, 5)
    assert R.price_at(b, day, 5, 701) == (2.0, 700)
    assert R.price_at(b, day, 5, 700) == (1.0, 650)  # the 700 bar ends at 701
    gap = _bars([600, 700], [0.5, 2.0], day, 5)
    assert math.isnan(R.price_at(gap, day, 5, 690)[0])  # the 600 bar is more than 60 min old
    assert math.isnan(R.price_at(b, day, 6, 701)[0])


def test_classify() -> None:
    """Pure dovish, pure hawkish, information and unclassified shocks."""
    assert R.classify(-1.0, 0.002) == "dovish"
    assert R.classify(1.0, -0.002) == "hawkish"
    assert R.classify(1.0, 0.002) == "information"
    assert R.classify(-1.0, -0.002) == "information"
    assert R.classify(0.0, 0.002) == "none"
    assert R.classify(math.nan, 0.002) == "none"


def test_size_filter_uses_only_earlier_events() -> None:
    """The threshold is the median of earlier events only."""
    x = [float(k) for k in range(1, 31)]
    flags = R.size_pass(x)
    assert flags[: R.SIZE_MIN_PRIOR] == [None] * R.SIZE_MIN_PRIOR
    assert flags[25] is True  # 26 >= median(6..25)
    y = [*x[:25], 0.0, *x[26:]]
    assert R.size_pass(y)[25] is False
    assert R.size_pass(y)[:25] == flags[:25]  # a later value never changes an earlier flag
    z = [*x[:25], 100.0, 100.0, 100.0, 100.0, 100.0]
    assert R.size_pass(z)[:26] == flags[:26]


def test_release_exclusion_window() -> None:
    """Releases in [t0 - 10m, t0 + 25m] exclude; the own statement does not."""
    d = date(2014, 1, 10)
    rel = {d: [8 * 60 + 30]}
    assert R.excluded(d, 8 * 60 + 40, rel, own=None)  # release at t0 - 10m
    assert not R.excluded(d, 8 * 60 + 41, rel, own=None)
    assert R.excluded(d, 8 * 60 + 5, rel, own=None)  # release at t0 + 25m
    assert not R.excluded(d, 8 * 60 + 4, rel, own=None)
    assert not R.excluded(d, 8 * 60 + 30, rel, own=8 * 60 + 30)  # own statement excepted


# ------------------------------------------------------------------ trade arithmetic


def _marks(n: int, roll_at: int | None = None) -> object:
    inst = np.full(n, 7, dtype=np.int64)
    roll = np.zeros(n, dtype=bool)
    nxt = np.full(n, -1, dtype=np.int64)
    nxt_px = np.full(n, np.nan)
    if roll_at is not None:
        roll[roll_at] = True
        inst[roll_at + 1 :] = 8
        nxt[roll_at] = 8
        nxt_px[roll_at] = 50.0
    mark = 100.0 + np.arange(n, dtype=float)
    return R.RootMarks(
        root="ZN",
        has=np.ones(n, dtype=bool),
        inst=inst,
        mark=mark,
        prev=np.r_[np.nan, mark[:-1]],
        roll_out=roll,
        next_inst=nxt,
        next_px=nxt_px,
        dv01=np.full(n, 8.0),
    )


def test_mtm_leg_known_answer_and_roll_rule() -> None:
    """MTM pieces, the one-contract rule and the roll-through sensitivity."""
    rm = _marks(10)
    got = R.mtm_leg(
        rm, side=-1.0, entry_inst=7, entry_px=101.5, dv01_bp=8.0, first_mark=2, exit_idx=4
    )
    assert got is not None
    pieces, rolls = got
    assert rolls == 0
    assert pieces == pytest.approx({2: -0.5 * 100 / 8, 3: -100 / 8, 4: -100 / 8})
    rolled = _marks(10, roll_at=3)
    kw = {"side": 1.0, "entry_inst": 7, "entry_px": 101.0, "dv01_bp": 8.0}
    assert R.mtm_leg(rolled, first_mark=2, exit_idx=5, **kw) is None  # crosses the roll
    assert R.mtm_leg(rolled, first_mark=2, exit_idx=3, **kw) is not None  # exits on the roll mark
    thru = R.mtm_leg(rolled, first_mark=2, exit_idx=5, roll_through=True, **kw)
    assert thru is not None
    assert thru[1] == 1
    assert thru[0][4] == pytest.approx((104.0 - 50.0) * 100 / 8)  # from the next contract's mark


def test_booked_costs_and_weight() -> None:
    """Half the round trip at entry and exit, times the book weight."""
    leg = R.Leg(root="ZN", side=1.0, pieces={3: 2.0, 4: 1.0}, first_mark=2, exit_idx=4, cost=0.4,
                stress=1.0)  # fmt: skip
    t = R.Trade(entry_idx=2, side=1, legs=(leg,), weight=0.5)
    b = R.booked(t)
    assert b == pytest.approx({2: -0.1, 3: 1.0, 4: 0.4})
    assert t.gross == pytest.approx(3.0)
    assert t.cost == pytest.approx(0.4)


def test_stress_ticks() -> None:
    """ZT tick change and the stress round trip."""
    assert R.tick_points("ZT", date(2018, 12, 31)) == 1 / 128
    assert R.tick_points("ZT", date(2019, 1, 14)) == 1 / 256
    assert R.stress_rt("ZN", date(2015, 1, 2), 8.0) == pytest.approx(
        2 * (1 / 64 + 1.25 / 1000) * 100 / 8
    )


def test_floored_t_and_holm() -> None:
    """The floored t is never above the iid t; Holm known answer."""
    rng = np.random.default_rng(1)
    x = rng.normal(0.1, 1.0, 500)
    iid = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    assert abs(R.floored_t(x)) <= abs(iid) + 1e-12
    adj = R.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})


# ------------------------------------------------------------------ seal and post-pass flag


def test_guard_refuses_dates_after_end() -> None:
    """Rows after the seal raise."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2024, 12, 31), date(2025, 1, 1)], R.SEAL_END)


def test_post_pass_read_refused_by_default() -> None:
    """Default config reads nothing after 2024; the flag is off by default."""
    assert R.parse_args([]).post_pass_read is False
    cfg = R.make_config()
    assert cfg.end == date(2024, 12, 31)
    assert not cfg.post_pass
    assert max(hi for _, hi in cfg.windows.values()) <= date(2024, 12, 31)
    pp = R.make_config(post_pass=True)  # configuration only: nothing is read here
    assert pp.end == date(2026, 11, 30)
    assert set(pp.windows) == {"postpass"}
    assert R.parse_args(["--post-pass-read"]).post_pass_read is True


def _results() -> dict[str, object]:
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    out: dict[str, object] = json.loads(path.read_text())
    return out


def test_results_sealed() -> None:
    """The written run loaded nothing dated 2025 or later."""
    res = _results()
    assert res["post_pass_read"] is False
    assert str(res["loaded_max_date"]) < "2025-01-01"
    loaded = res["loaded"]
    assert isinstance(loaded, dict)
    assert all(str(v) < "2025-01-01" for v in loaded.values())


def test_trials_rows() -> None:
    """Trial ids, status, run id, samples and finite values."""
    path = HERE / "trials.jsonl"
    if not path.exists():
        pytest.skip("trials.jsonl not written yet")
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    assert rows
    pat = re.compile(r"^[A-Z0-9]+-[0-9]+/[A-Za-z0-9]+/b49e$")
    for r in rows:
        assert pat.match(r["candidate_id"]), r["candidate_id"]
        assert r["candidate_id"].split("/")[0].count("-") == 1
        assert r["status"] == "ok"
        assert r["run_id"] == "claude-r0-20261210"
        assert r["sample"] in {"development", "validation", "recent"}
        assert math.isfinite(r["value"])
