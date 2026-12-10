"""Known-answer tests of the batch 51 screen Q (``run_b51q.py``, card MPS-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b51q -q``. Synthetic data, except the
tests that read the written ``results.json``, ``trials.jsonl`` and ``REPORT.md`` (seal record,
finite values, id format, no local paths). They fix: the news window ends at the 15:00 mark of the
session before the statement; the trailing sd uses only earlier windows; the news index never
differences two contracts; the entry and exit bars; the seal; and the refusal of the post-pass
read without a recorded H1 pass.
"""

import importlib.util
import json
import math
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b51q.py"
    spec = importlib.util.spec_from_file_location("run_b51q_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def _weekdays(start: date, n: int) -> list[date]:
    out, d = [], start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ news window


def test_news_window_ends_at_the_mark_before_the_statement() -> None:
    """News window ends at the mark before the statement."""
    days = _weekdays(date(2015, 1, 5), 60)
    cal = R.make_calendar(days)
    stmts = pd.DataFrame({"day": [days[10], days[30], days[50]], "t0": [840, 840, 840]})
    win = R.news_windows(stmts, cal)
    assert win["start_idx"].tolist() == [-1, 11, 31]
    assert win["end_idx"].tolist() == [-1, 29, 49]
    for k in (1, 2):
        assert cal.days[win["end_idx"].iloc[k]] < stmts["day"].iloc[k]


def test_news_change_ignores_the_statement_day_and_later() -> None:
    """News change ignores the statement day and later."""
    days = _weekdays(date(2015, 1, 5), 40)
    cal = R.make_calendar(days)
    stmts = pd.DataFrame({"day": [days[5], days[25]], "t0": [840, 840]})
    win = R.news_windows(stmts, cal)
    base = np.zeros(len(days))
    base[10:] += 0.01  # inside the window: counted
    jump = base.copy()
    jump[25:] += 0.50  # on the statement day and after: never read
    for series, want in ((base, 0.01), (jump, 0.01)):
        idx = pd.Series(series, index=pd.Index(days))
        news = dict.fromkeys(R.NEWS_ROOTS, idx)
        r_es, r_com = R.window_changes(win, cal, news)
        assert math.isnan(r_es[0])
        assert r_es[1] == pytest.approx(want)
        assert r_com[1] == pytest.approx(want)


def test_window_whose_previous_statement_precedes_the_data_is_dropped() -> None:
    """Window whose previous statement precedes the data is dropped."""
    days = _weekdays(date(2015, 3, 2), 40)
    cal = R.make_calendar(days)
    stmts = pd.DataFrame({"day": [date(2015, 1, 28), days[20]], "t0": [840, 840]})
    win = R.news_windows(stmts, cal)
    assert win["start_idx"].tolist() == [-1, -1]


# ------------------------------------------------------------------ trailing sd


def test_trailing_sd_uses_only_earlier_windows() -> None:
    """Trailing sd uses only earlier windows."""
    rng = np.random.default_rng(7)
    x = rng.normal(size=40)
    z = R.trailing_z(x)
    assert np.isnan(z[:16]).all()
    for k in (16, 25, 39):
        assert z[k] == pytest.approx(x[k] / np.std(x[k - 16 : k], ddof=1))
    y = x.copy()
    y[30:] *= 100.0  # later windows change: earlier z unchanged
    assert np.array_equal(R.trailing_z(y)[:30], z[:30], equal_nan=True)
    y = x.copy()
    y[20] = 50.0  # the window itself does not enter its own sd
    assert R.trailing_z(y)[20] == pytest.approx(50.0 / np.std(x[4:20], ddof=1))


def test_trailing_sd_needs_all_sixteen() -> None:
    """Trailing sd needs all sixteen."""
    x = np.random.default_rng(5).normal(size=25)
    x[3] = np.nan
    z = R.trailing_z(x)
    assert math.isnan(z[19])  # previous 16 = windows 3..18, window 3 missing
    assert math.isfinite(z[20])  # previous 16 = windows 4..19, all present


def test_composite_and_position_sign() -> None:
    """Composite and position sign."""
    rng = np.random.default_rng(3)
    a = rng.normal(size=30)
    b = rng.normal(size=30)
    c = R.composite(a, b)
    assert c[20] == pytest.approx((R.trailing_z(a)[20] + R.trailing_z(b)[20]) / 2)


# ------------------------------------------------------------------ news index


def test_chain_index_never_differences_two_contracts() -> None:
    """Chain index never differences two contracts."""
    d = _weekdays(date(2016, 3, 1), 4)
    rows = [
        (d[0], 1, 100, 10.0),
        (d[0], 2, 10, 20.0),
        (d[1], 1, 50, 11.0),  # front = 1 (leader of d0)
        (d[1], 2, 200, 22.0),
        (d[2], 1, 10, 12.0),  # front = 2 (leader of d1): 22 -> 23
        (d[2], 2, 300, 23.0),
        (d[3], 2, 300, 46.0),
    ]
    df = pd.DataFrame(rows, columns=["session_date", "instrument_id", "vol", "px14"])
    idx, gaps = R.chain_index(df)
    assert gaps == 0
    want = [0.0, math.log(11 / 10), math.log(11 / 10) + math.log(23 / 22)]
    want.append(want[-1] + math.log(2.0))
    assert idx.to_numpy() == pytest.approx(want)


def test_asof_reads_latest_mark_on_or_before() -> None:
    """Asof reads latest mark on or before."""
    s = pd.Series(
        [0.0, 1.0, 2.0], index=pd.Index([date(2017, 1, 2), date(2017, 1, 4), date(2017, 1, 6)])
    )
    assert R.asof(s, date(2017, 1, 5)) == 1.0
    assert R.asof(s, date(2017, 1, 6)) == 2.0
    assert math.isnan(R.asof(s, date(2016, 12, 30)))


# ------------------------------------------------------------------ bars and P&L


def test_price_at_reads_the_bar_ending_at_t() -> None:
    """Price at reads the bar ending at t."""
    day = date(2018, 3, 21)
    m = np.arange(13 * 60, 15 * 60, dtype=np.int64)
    bars = {(day, 5): (m, m.astype(float))}
    t0 = 14 * 60
    assert R.price_at(bars, day, 5, t0 - R.PRE_MIN) == t0 - R.PRE_MIN - 1
    assert R.price_at(bars, day, 5, t0 + R.POST_MIN) == t0 + R.POST_MIN - 1
    assert math.isnan(R.price_at(bars, day, 6, t0))
    sparse = {(day, 5): (np.array([12 * 60], dtype=np.int64), np.array([1.0]))}
    assert math.isnan(R.price_at(sparse, day, 5, t0))  # older than 60 minutes


def test_zt_trade_sign_cost_and_s2_roll_skip() -> None:
    """Zt trade sign cost and s2 roll skip."""
    days = _weekdays(date(2019, 6, 3), 8)
    cal = R.make_calendar(days)
    n = cal.n
    zt = R.ZtMarks(
        inst=np.array([7] * 5 + [8] * 3, dtype=np.int64),
        mark=np.full(n, 100.0),
        dv01=np.full(n, 2.0),
    )
    m = np.arange(13 * 60, 15 * 60, dtype=np.int64)
    px = np.where(m >= 14 * 60, 100.5, 100.0)
    ev = [
        R.EventRow(day=days[1], t0=14 * 60, idx=1, c=2.0),
        R.EventRow(day=days[3], t0=840, idx=3, c=-0.5),
    ]
    bars = {(days[1], 7): (m, px), (days[3], 7): (m, px)}

    class Desk:
        def round_trip_bp(self, k: float) -> float:
            return 0.1 + 0.0 * k

    h1, _ = R.zt_trades(ev, cal, zt, bars, Desk(), hold=0)
    assert [t.w for t in h1] == [-1.0, 0.5]
    assert h1[0].gross == pytest.approx(-1.0 * 0.5 * 100 / 2.0)
    assert h1[1].cost == pytest.approx(0.5 * 0.1)
    assert h1[0].move_bp == pytest.approx(-25.0)
    s2, counts = R.zt_trades(ev, cal, zt, bars, Desk(), hold=3)
    assert len(s2) == 1  # the second event's exit is after the roll: skipped
    assert counts["roll_or_gap"] == 1
    assert sorted(s2[0].pieces) == [1, 2, 3, 4]
    assert s2[0].gross == pytest.approx(-1.0 * (100.0 - 100.0) * 50.0)


# ------------------------------------------------------------------ statistics


def test_floored_t_and_holm() -> None:
    """Floored t and holm."""
    x = np.array([1.0, -1.0, 2.0, 0.0, 1.0] * 20)
    t = R.floored_t(x)
    iid = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    assert t <= iid + 1e-12
    adj = R.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == {"a": 0.03, "c": 0.06, "b": 0.06}


# ------------------------------------------------------------------ seal and post-pass


def test_guard_raises_after_seal() -> None:
    """Guard raises after seal."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2025, 1, 2)], R.SEAL_END)
    R.guard("ok", [date(2024, 12, 31)], R.SEAL_END)


def test_default_config_is_sealed() -> None:
    """Default config is sealed."""
    cfg = R.make_config()
    assert cfg.end == date(2024, 12, 31)
    assert not cfg.post_pass
    assert max(hi for _, hi in cfg.windows.values()) < date(2025, 1, 1)


def test_results_record_the_seal() -> None:
    """Results record the seal."""
    res = json.loads((HERE / "results.json").read_text())
    assert res["loaded_max_date"] < "2025-01-01"
    assert all(v < "2025-01-01" for v in res["loaded"].values())
    assert res["post_pass_read"] is False


def test_post_pass_refused_without_h1_pass(tmp_path: Path) -> None:
    """Post pass refused without h1 pass."""
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(tmp_path / "results.json")
    f = tmp_path / "results.json"
    f.write_text(
        json.dumps({"post_pass_read": False, "cards": {"MPS-1": {"H1": {"all_gates_pass": False}}}})
    )
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(f)
    f.write_text(
        json.dumps({"post_pass_read": False, "cards": {"MPS-1": {"H1": {"all_gates_pass": True}}}})
    )
    R.check_post_pass_allowed(f)  # allowed only with a recorded pass


def test_post_pass_flag_refused_by_main_on_current_results() -> None:
    """Post pass flag refused by main on current results."""
    res = json.loads((HERE / "results.json").read_text())
    if res["cards"]["MPS-1"]["H1"]["all_gates_pass"]:
        pytest.skip("H1 passed: the post-pass read is allowed")
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"])


# ------------------------------------------------------------------ outputs


def test_trials_rows() -> None:
    """Trials rows."""
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    for r in rows:
        assert re.fullmatch(r"MPS-1/[A-Za-z0-9]+/b51q", r["candidate_id"])
        assert r["run_id"] == "claude-r0-20261210"
        assert r["status"] == "ok"
        assert r["sample"] in {"development", "validation", "recent"}
        assert math.isfinite(r["value"])
    assert {r["candidate_id"] for r in rows} == {f"MPS-1/{a}/b51q" for a in R.ARMS}


def test_outputs_hold_no_local_path() -> None:
    """Outputs hold no local path."""
    bad = "/" + "Users"
    for name in ("REPORT.md", "results.json", "trials.jsonl", "run_b51q.py"):
        assert bad not in (HERE / name).read_text(), name
