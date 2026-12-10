"""Known-answer tests of the L0 batch 51 screen R (``run_b51r.py``, MPS-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b51r -q``. Synthetic data, except
the ``localdata`` tests, which read the written ``results.json`` and ``trials.jsonl``. The
tests fix: the news window ends at the 15:00 mark of the session before the statement; the
trailing sd uses only earlier windows; the chained front series across a roll; entry and exit
prices use only bars starting before the entry and exit times; the S1 and S2 trade arithmetic;
the statistics; the seal; and the refusal of the post-pass read without a recorded H1 pass.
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
    """Import run_b51r.py as a module."""
    path = HERE / "run_b51r.py"
    spec = importlib.util.spec_from_file_location("run_b51r_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def _sessions(n: int, start: date = date(2015, 1, 5)) -> list[date]:
    """Weekday sessions from ``start``."""
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ prices and marks


def test_price_before_uses_only_bars_starting_before_t() -> None:
    """Price before uses only bars starting before t."""
    t0 = 14 * 60
    minutes = np.array([t0 - 12, t0 - 11, t0 - 10, t0 + 19, t0 + 20], dtype=float)
    closes = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    # entry: the bar starting T-11 closes at T-10; the bar starting at T-10 is not used
    assert R.price_before(minutes, closes, t0 + R.ENTRY_OFF) == 2.0
    # exit: the bar starting T+19 closes at T+20; the bar starting at T+20 is not used
    assert R.price_before(minutes, closes, t0 + R.EXIT_OFF) == 4.0
    # nothing in the 15-minute lookback -> missing
    assert math.isnan(R.price_before(minutes, closes, t0 - 30))


def test_mark_1500_is_the_last_14h_bar() -> None:
    """Mark 1500 is the last 14h bar."""
    minutes = np.array([13 * 60 + 59, 14 * 60 + 10, 14 * 60 + 58, 15 * 60, 15 * 60 + 1], float)
    closes = np.array([1.0, 2.0, 3.0, 9.0, 9.0])
    assert R.mark_1500(minutes, closes) == 3.0
    assert math.isnan(R.mark_1500(np.array([15 * 60.0]), np.array([1.0])))


# ------------------------------------------------------------------ news window


def test_news_window_ends_at_the_mark_of_the_session_before_the_statement() -> None:
    """News window ends at the mark of the session before the statement."""
    sess = _sessions(40)
    stm = [sess[5], sess[20], sess[35]]
    b = R.window_bounds(stm, sess)
    assert b[0] is None
    assert b[1] == (sess[6], sess[19])
    assert b[2] == (sess[21], sess[34])
    # the window change uses marks through the session before the statement only:
    fronts = dict.fromkeys(sess, 1)
    marks = {(d, 1): 100.0 + i for i, d in enumerate(sess)}
    own = R.own_sessions(marks, fronts)
    base = R.chained_log_change(marks, fronts, own, *b[2])
    assert base == pytest.approx(math.log(marks[(sess[34], 1)] / marks[(sess[21], 1)]))
    marks2 = dict(marks)
    marks2[(sess[35], 1)] = 1e6  # the statement day's 15:00 mark
    marks2[(sess[21 - 1], 1)] = 1e-3  # the statement-k-1 day's mark
    assert R.chained_log_change(marks2, fronts, own, *b[2]) == pytest.approx(base)


def test_chained_change_across_a_roll_never_differences_two_contracts() -> None:
    """Chained change across a roll never differences two contracts."""
    sess = _sessions(4)
    fronts = {sess[0]: 1, sess[1]: 1, sess[2]: 2, sess[3]: 2}
    marks = {
        (sess[0], 1): 100.0,
        (sess[1], 1): 101.0,
        (sess[1], 2): 90.0,
        (sess[2], 2): 91.0,
        (sess[3], 2): 92.0,
    }
    own = R.own_sessions(marks, fronts)
    want = math.log(101 / 100) + math.log(91 / 90) + math.log(92 / 91)
    assert R.chained_log_change(marks, fronts, own, sess[0], sess[3]) == pytest.approx(want)
    # new front unmarked on the day before: the held contract prices the link
    marks_b = {k: v for k, v in marks.items() if k != (sess[1], 2)}
    marks_b[(sess[2], 1)] = 102.0
    want_b = math.log(101 / 100) + math.log(102 / 101) + math.log(92 / 91)
    assert R.chained_log_change(marks_b, fronts, own, sess[0], sess[3]) == pytest.approx(want_b)
    # neither contract prices the link -> missing
    marks_c = {k: v for k, v in marks.items() if k != (sess[1], 2)}
    assert math.isnan(R.chained_log_change(marks_c, fronts, own, sess[0], sess[3]))


def test_trailing_sd_uses_only_earlier_windows() -> None:
    """Trailing sd uses only earlier windows."""
    rng = np.random.default_rng(7)
    x = rng.normal(size=40)
    sd = R.trailing_sd(x)
    assert np.isnan(sd[: R.N_SD]).all()
    for k in range(R.N_SD, 40):
        assert sd[k] == pytest.approx(np.std(x[k - R.N_SD : k], ddof=1))
    y = x.copy()
    y[25:] += 100.0  # change the current and later windows
    assert R.trailing_sd(y)[25] == pytest.approx(sd[25])
    z = x.copy()
    z[20] = np.nan
    sz = R.trailing_sd(z)
    assert np.isnan(sz[21 : 21 + R.N_SD]).all()
    assert np.isfinite(sz[21 + R.N_SD])


def test_signal_and_position() -> None:
    """Signal and position."""
    c = R.signal_c(np.array([2.0, -0.4, 0.0]), np.array([1.0, -0.2, 0.0]))
    assert c.tolist() == pytest.approx([1.5, -0.3, 0.0])
    s = R.position(c)
    assert s.tolist() == pytest.approx([-1.0, 0.3, 0.0])


# ------------------------------------------------------------------ trades


def test_s2_trade_books_marks_and_costs() -> None:
    """S2 trade books marks and costs."""
    sess = _sessions(4)
    t = R.s2_trade(
        d=sess[0],
        s=-0.5,
        p0=100.0,
        path=[100.5, 100.25, 101.0, 100.75],
        days=sess,
        bp_per_pt=50.0,
        rt=0.2,
        rt_stress=0.4,
    )
    assert t is not None
    assert t.gross == pytest.approx(-0.5 * 0.75 * 50.0)
    assert sum(t.book.values()) == pytest.approx(t.gross - 0.2)
    assert t.book[sess[0]] == pytest.approx(-0.5 * 0.5 * 50.0 - 0.1)
    assert t.book[sess[3]] == pytest.approx(-0.5 * -0.25 * 50.0 - 0.1)
    assert (
        R.s2_trade(
            d=sess[0],
            s=1.0,
            p0=1.0,
            path=[1.0, None, 1.0, 1.0],
            days=sess,
            bp_per_pt=1.0,
            rt=0.0,
            rt_stress=0.0,
        )
        is None
    )


def test_s1_trade_pack_rate_bp() -> None:
    """S1 trade pack rate bp."""
    d = date(2016, 3, 16)
    q0 = np.array([98.0, 97.9, 97.8, 97.7])
    q1 = q0 + np.array([0.04, 0.05, 0.06, 0.05])  # rates down 5 bp on average
    t = R.s1_trade(d=d, s=0.5, q0=q0, q1=q1, tick_bp=0.5)
    assert t is not None
    assert t.gross == pytest.approx(0.5 * 5.0)
    assert t.cost == pytest.approx(0.5 * (0.5 + 0.1))
    assert t.stress == pytest.approx(0.5 * (1.0 + 0.1))
    assert t.book == {d: pytest.approx(t.gross - t.cost)}
    q1n = q1.copy()
    q1n[2] = np.nan
    assert R.s1_trade(d=d, s=0.5, q0=q0, q1=q1n, tick_bp=0.5) is None


# ------------------------------------------------------------------ statistics


def test_floored_t_takes_the_largest_se() -> None:
    """Floored t takes the largest se."""
    rng = np.random.default_rng(3)
    x = rng.normal(0.1, 1.0, 500)
    t = R.floored_t(x)
    assert t <= x.mean() / (x.std(ddof=1) / math.sqrt(len(x))) + 1e-12
    assert math.isnan(R.floored_t(np.zeros(5)))
    assert R.floored_t(np.zeros(50)) == 0.0


def test_holm() -> None:
    """Holm."""
    out = R.holm({"a": 0.01, "b": 0.04, "c": 0.03, "d": math.nan})
    assert out["a"] == pytest.approx(0.03)
    assert out["c"] == pytest.approx(0.06)
    assert out["b"] == pytest.approx(0.06)
    assert math.isnan(out["d"])


# ------------------------------------------------------------------ seal and post-pass


def test_guard_raises_after_the_seal() -> None:
    """Guard raises after the seal."""
    R.guard("unit_test_ok", [date(2024, 12, 31)], R.SEAL_END)
    assert R.LOADED["unit_test_ok"] == "2024-12-31"
    with pytest.raises(R.SealError):
        R.guard("unit_test_bad", [date(2024, 12, 30), date(2025, 1, 1)], R.SEAL_END)


def test_post_pass_refused_without_a_recorded_pass(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Post pass refused without a recorded pass."""
    assert not R.post_pass_allowed(tmp_path / "results.json")
    (tmp_path / "results.json").write_text(json.dumps({"verdict": {"h1_pass": False}}))
    assert not R.post_pass_allowed(tmp_path / "results.json")
    monkeypatch.setattr(R, "HERE", tmp_path)
    monkeypatch.setattr(R, "run", lambda **_: pytest.fail("run must not start"))
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"])
    (tmp_path / "results.json").write_text(json.dumps({"verdict": {"h1_pass": True}}))
    assert R.post_pass_allowed(tmp_path / "results.json")


# ------------------------------------------------------------------ written outputs

RESULTS = HERE / "results.json"
TRIALS = HERE / "trials.jsonl"
needs_outputs = pytest.mark.skipif(not RESULTS.is_file(), reason="results.json not written")


@pytest.mark.localdata
@needs_outputs
def test_seal_record_is_before_2025() -> None:
    """Seal record is before 2025."""
    res = json.loads(RESULTS.read_text())
    assert res["seal"]["last_readable"] == "2024-12-31"
    latest = res["seal"]["latest_date_loaded"]
    assert latest
    assert max(latest.values()) < "2025-01-01"
    assert res["post_pass_read"] is False


@pytest.mark.localdata
@needs_outputs
def test_year_files_never_open_2025(monkeypatch: pytest.MonkeyPatch) -> None:
    """Year files never open 2025."""
    files = R.year_files("ZT", R.SEAL_END)
    assert files
    assert all("year=2025" not in f and "year=2026" not in f for f in files)


@pytest.mark.localdata
@needs_outputs
def test_trials_are_valid() -> None:
    """Trials are valid."""
    rows = [json.loads(line) for line in TRIALS.read_text().splitlines() if line.strip()]
    assert rows
    ids = {r["candidate_id"] for r in rows}
    assert ids == {f"MPS-1/{a}/b51r" for a in ("H1", "S1", "S2", "S3", "D1")}
    for r in rows:
        assert validate_trial(r) == [], r
        assert r["run_id"] == "claude-r1-20261210"
        assert r["status"] == "ok"
        assert r["sample"] in {"development", "validation", "recent"}
        assert math.isfinite(r["value"])
        assert r["candidate_id"].split("/")[0].count("-") == 1


@pytest.mark.localdata
@needs_outputs
def test_outputs_hold_no_local_paths() -> None:
    """Outputs hold no local paths."""
    bad = "/" + "Users"
    for name in ("results.json", "trials.jsonl", "REPORT.md", "run_b51r.py"):
        assert bad not in (HERE / name).read_text(), name
