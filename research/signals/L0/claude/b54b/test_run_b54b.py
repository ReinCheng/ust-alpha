"""Known-answer tests of build B of ETFWF-1 (``run_b54b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b54b -q``. Synthetic data, except the
tests that read the written ``results.json`` / ``trials.jsonl`` and the local-data test that runs
the frozen CLOCKWF-1 machine. The tests fix: the flow at t uses only shares and NAV dated <= t;
the event day is the session after t; the trailing sd ends at t-1; joining; the placebo shift;
interval averaging in the frozen ledger; walk-forward selection uses only earlier events; the
seal (no return on or after 2025-01-01); CLOCKWF-1's 1.0405 reproduced.
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest

from ustalpha.decisions import validate_trial

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b54b.py"
    spec = importlib.util.spec_from_file_location("run_b54b_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F


def _fund_rows(n: int = 40, seed: int = 0) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    days = [date(2020, 1, 1) + timedelta(days=i) for i in range(n)]
    return pd.DataFrame(
        {
            "date": days,
            "nav": 100 + rng.normal(0, 1, n),
            "split_factor_to_current": np.ones(n),
            "shares_out_split_adj": 1e6 + np.cumsum(rng.normal(0, 1e4, n)),
        }
    )


# ------------------------------------------------------------------ flows


def test_flow_known_answer_gap_split_and_nav_lag() -> None:
    """dDV01 = dS x NAV_t-1 (split-adjusted, forward filled) x D x 1e-4; a null spans the gap."""
    rows = pd.DataFrame(
        {
            "date": [date(2020, 1, d) for d in (2, 3, 6, 7, 8)],
            "nav": [50.0, 52.0, 26.0, np.nan, 27.0],
            "split_factor_to_current": [2.0, 2.0, 1.0, 1.0, 1.0],
            "shares_out_split_adj": [100.0, 110.0, np.nan, 130.0, 125.0],
        }
    )
    f = R.fund_flow(rows, 10.0)
    assert f.days == (date(2020, 1, 2), date(2020, 1, 3), date(2020, 1, 7), date(2020, 1, 8))
    assert np.isnan(f.flow[0])
    # 01-03: (110-100) x NAV 01-02 (50/2) x 10 x 1e-4
    assert f.flow[1] == pytest.approx(10 * 25.0 * 10 * 1e-4)
    # 01-07: spans the null 01-06: (130-110) x latest NAV before 01-07 = 01-06's 26/1
    assert f.flow[2] == pytest.approx(20 * 26.0 * 10 * 1e-4)
    # 01-08: NAV 01-07 is null -> forward filled 26
    assert f.flow[3] == pytest.approx(-5 * 26.0 * 10 * 1e-4)
    assert f.n_prior.tolist() == [0, 1, 2, 3]


def test_flow_at_t_uses_only_rows_dated_up_to_t() -> None:
    """The flow at t computed on all rows equals the flow computed on rows dated <= t."""
    rows = _fund_rows()
    full = R.fund_flow(rows, 7.5)
    for k in range(1, len(rows)):
        part = R.fund_flow(rows.iloc[: k + 1], 7.5)
        assert part.flow[-1] == pytest.approx(full.flow[k])
    # NAV dated t itself does not enter the flow at t (NAV_t-1 is used)
    bumped = rows.assign(nav=rows["nav"].where(rows.index != 10, 999.0))
    assert R.fund_flow(bumped, 7.5).flow[10] == pytest.approx(full.flow[10])
    assert R.fund_flow(bumped, 7.5).flow[11] != pytest.approx(full.flow[11])


def test_segment_join_and_sum() -> None:
    """A fund enters F only with ``join_obs`` earlier observations; F sums joined flows."""
    a = R.fund_flow(_fund_rows(30, 1), 10.0, "A")
    b_rows = _fund_rows(30, 2).iloc[10:]
    b = R.fund_flow(b_rows, -5.0, "B")
    seg = R.segment_flow("X", [a, b], join_obs=5)
    assert len(seg.days) == 30
    exp = np.nan_to_num(np.where(a.n_prior >= 5, a.flow, 0.0))
    exp[10:] += np.nan_to_num(np.where(b.n_prior >= 5, b.flow, 0.0))
    assert np.allclose(seg.flow, exp)
    assert np.allclose(seg.flow[10:15], exp[10:15])  # B not joined yet on its first 5 dates
    assert np.allclose(seg.flow[10:15], np.nan_to_num(a.flow[10:15]))


def test_trailing_sd_ends_at_t_minus_1() -> None:
    """z_j = f_j / sd(f_{j-w}..f_{j-1}); changing f_j changes z_j only through the numerator."""
    rng = np.random.default_rng(3)
    f = rng.normal(0, 1, 40)
    z = R.trailing_z(f, 10)
    assert np.isnan(z[:10]).all()
    for j in range(10, 40):
        assert z[j] == pytest.approx(f[j] / np.std(f[j - 10 : j], ddof=1))
    g = f.copy()
    g[25] = 50.0
    zg = R.trailing_z(g, 10)
    assert zg[25] == pytest.approx(50.0 / np.std(f[15:25], ddof=1))
    assert np.allclose(zg[:25], z[:25], equal_nan=True)


# ------------------------------------------------------------------ events


def test_event_day_is_the_session_after_t() -> None:
    """D = first master session strictly after t; duplicates kept once; past the end dropped."""
    master = [date(2020, 1, 2), date(2020, 1, 3), date(2020, 1, 6), date(2020, 1, 7)]
    days = [date(2020, 1, 2), date(2020, 1, 3), date(2020, 1, 4), date(2020, 1, 5)]
    days += [date(2020, 1, 7)]
    hits = np.array([True, True, True, True, True])
    d = R.event_sessions(days, hits, master)
    # 01-02 -> 01-03 (1); 01-03 (Fri), 01-04, 01-05 -> 01-06 (2) once; 01-07 -> none
    assert d.tolist() == [1, 2]
    assert R.event_sessions(days[:1], np.array([False]), master).tolist() == []


def test_clock_events_thresholds() -> None:
    """IN at z >= thr, OUT at z <= -thr, per segment, on the session after."""
    master = [date(2020, 1, 1) + timedelta(days=i) for i in range(10)]
    z = np.array([np.nan, 1.5, 1.49, -1.5, 0.0, 2.0, -3.0, np.nan, 0.0, 0.0])
    sf = R.SegmentFlow(name="LONG", days=tuple(master), flow=np.zeros(10), z=z)
    zero = R.SegmentFlow(name="MID", days=tuple(master), flow=np.zeros(10), z=np.zeros(10))
    segs = {"LONG": sf, "MID": zero, "SHORT": zero}
    ev = R.clock_events(segs, master)
    assert ev["IN_LONG"].tolist() == [2, 6]
    assert ev["OUT_LONG"].tolist() == [4, 7]
    assert ev["IN_MID"].tolist() == []
    ev2 = R.clock_events(segs, master, threshold=2.0)
    assert ev2["IN_LONG"].tolist() == [6]
    assert ev2["OUT_LONG"].tolist() == [7]


def test_shift_z_circular_and_bounded() -> None:
    """Defined values are rotated by an offset in [250, L-250]; NaN positions stay NaN."""
    z = np.r_[np.full(5, np.nan), np.arange(1000, dtype=float)]
    rng = np.random.default_rng(0)
    s = R.shift_z(z, rng)
    assert np.isnan(s[:5]).all()
    assert sorted(s[5:].tolist()) == sorted(z[5:].tolist())
    off = int((s[5:] == 0.0).nonzero()[0][0])
    assert R.MIN_SHIFT <= off <= 1000 - R.MIN_SHIFT
    assert np.allclose(np.roll(z[5:], off), s[5:])
    with pytest.raises(ValueError, match="too short"):
        R.shift_z(np.arange(100, dtype=float), rng)


# ------------------------------------------------------------------ machine pieces


def test_merge_intervals() -> None:
    """Overlapping or touching intervals merge; disjoint ones stay."""
    a, b = R.merge_intervals(np.array([5, 0, 2, 9]), np.array([8, 3, 5, 10]))
    assert a.tolist() == [0, 9]
    assert b.tolist() == [8, 10]
    a2, b2 = R.merge_intervals(np.array([0, 4]), np.array([3, 6]))
    assert a2.tolist() == [0, 4]
    assert b2.tolist() == [3, 6]


def _base(name: str, r: np.ndarray, side: float = 0.1) -> Any:
    n = len(r)
    ids = np.arange(n, dtype=np.int64)[:, None] * 0 + 7
    return F.make_base(
        name,
        r=r,
        has_mark=np.ones(n, dtype=bool),
        side=np.full(n, side),
        roll_unit=np.zeros(n),
        into=ids,
        after=ids.copy(),
        pre=np.zeros((0, n)),
        post=np.zeros((0, n)),
    )


def test_averaged_book_holds_one_unit() -> None:
    """Two overlapping events of one cell: one unit over the union, two orders (frozen ledger)."""
    n = 20
    r = np.arange(1, n + 1, dtype=float)
    base = _base("ZN", r)
    sp = R.window_spans(np.array([2, 4], dtype=np.int64), 5, n)
    cell = F.Cell(
        clock="IN_LONG",
        window="V3",
        instrument="ZN",
        sp=sp,
        gross=np.zeros(2),
        cost=np.zeros(2),
        valid=np.ones(2, dtype=bool),
    )
    h = F.Held(
        cell=cell,
        year=2020,
        sign=-1,
        t=3.0,
        n_train=30,
        sd=1.0,
        conc=1,
        weight=0.5,
        test=np.ones(2, dtype=bool),
    )
    legs = F.book_legs([R.averaged_held(h)])
    bases = [base if b == "ZN" else _base(b, np.zeros(n)) for b in F.BASES]
    gross, cost = F.ledger(bases, legs, n, F.Slots(()))
    exp = np.zeros(n)
    exp[3:10] = -0.5 * r[3:10]  # open over sessions 3..9 (entry mark 2, exit mark 9)
    assert np.allclose(gross, exp)
    assert np.allclose(cost[[2, 9]], 0.5 * 0.1)
    assert cost.sum() == pytest.approx(2 * 0.5 * 0.1)


def test_selection_uses_only_events_before_the_test_year() -> None:
    """Changing returns from the test year on leaves the year's selection and sizes unchanged."""
    years = np.repeat(np.arange(2010, 2014), 250).astype(np.int64)
    n = len(years)
    ev = np.arange(5, n - 10, 7, dtype=np.int64)
    events = dict.fromkeys(R.CLOCKS, ev)
    rng = np.random.default_rng(5)
    r_zn = rng.normal(0, 1, n)
    r_zn[ev + 1] += 3.0  # strong V1 continuation in ZN
    zeros = {b: rng.normal(0, 1, n) for b in F.BASES}
    zeros["ZN"] = r_zn
    mkt = R.Market(
        bases={b: _base(b, zeros[b], 0.01) for b in F.BASES},
        year=years,
        n=n,
        slots=F.Slots(()),
        footprints=(),
    )
    held = R.select_year(R.build_cells(events, mkt), mkt, 2012)
    assert held
    assert {h.cell.key for h in held} == {f"{c}/V1/ZN" for c in R.CLOCKS}
    assert all(h.sign == 1 and h.conc == 1 for h in held)
    later = years >= 2012
    alt = dict(zeros)
    alt["ZN"] = np.where(later, -r_zn, r_zn)
    mkt2 = R.Market(
        bases={b: _base(b, alt[b], 0.01) for b in F.BASES},
        year=years,
        n=n,
        slots=F.Slots(()),
        footprints=(),
    )
    held2 = R.select_year(R.build_cells(events, mkt2), mkt2, 2012)
    assert [(h.cell.key, h.sign, h.t, h.weight) for h in held] == [
        (h.cell.key, h.sign, h.t, h.weight) for h in held2
    ]
    for h in held:  # test events enter in 2012; training events exit before 2012
        assert (years[h.cell.sp.a[h.test]] == 2012).all()
        assert h.n_train == int((h.cell.valid & (years[h.cell.sp.b] < 2012)).sum())


# ------------------------------------------------------------------ seal


def test_guard_refuses_2025() -> None:
    """Any input row dated on or after 2025-01-01 raises."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2024, 12, 31), date(2025, 1, 2)])
    R.guard("y", [date(2024, 12, 31)])
    assert R.LOADED["y"] == "2024-12-31"


def test_load_etf_cuts_inside_the_scan(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Rows dated after 2024-12-31 never reach the flow code."""
    rows = [
        {
            "date": d,
            "ticker": tk,
            "nav": 1.0,
            "split_factor_to_current": 1.0,
            "shares_out_split_adj": 1.0,
        }
        for tk in R.DURATION
        for d in (date(2024, 12, 30), date(2024, 12, 31), date(2025, 1, 2))
    ]
    p = tmp_path / "etf.parquet"
    pd.DataFrame(rows).to_parquet(p)
    monkeypatch.setattr(R, "ETF_PATH", p)
    df = R.load_etf()
    assert df["date"].max() == date(2024, 12, 31)
    assert len(df) == 2 * len(R.DURATION)


def _results() -> dict[str, Any]:
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    return json.loads(path.read_text())


def test_written_results_inside_seal_and_clean() -> None:
    """No input past 2024-12-31, no return in 2025, CLOCKWF-1 1.0405, no path or ETF level."""
    res = _results()
    assert res["seal"]["max_latest"] <= "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["data"]["last_session"] <= "2024-12-31"
    assert res["config"]["data_end"] == "2024-12-31"
    assert not res["config"]["post_pass_read"]
    assert all(int(y) <= 2024 for y in res["held"]["per_year"])
    cmp = res["comparison_2019_2024"]
    assert cmp["clockwf1_sharpe"] == pytest.approx(R.CLOCKWF1_SHARPE, abs=5e-4)
    assert cmp["clockwf1_reproduced_1.0405"] is True
    assert res["data"]["cells"] == 216
    text = (HERE / "results.json").read_text() + (HERE / "trials.jsonl").read_text()
    for bad in ("/" + "Users", "/" + "tmp", "/" + "private"):
        assert bad not in text


def test_trials_valid() -> None:
    """Every trial row validates, with this build's run id, cost id and candidate ids."""
    _results()
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    assert {r["sample"] for r in rows} == {"development", "validation", "recent"}
    assert {r["candidate_id"] for r in rows} == {
        "ETFWF-1/H1/b54b",
        "ETFWF-1/R1/b54b",
        "ETFWF-1/R2/b54b",
        "ETFWF-1/R3/b54b",
    }
    for r in rows:
        assert validate_trial(r) == []
        assert r["run_id"] == "claude-r1-20261210"
        assert r["cost_id"] == "desk-v1+tick-v1"
        assert math.isfinite(r["value"])


@pytest.mark.localdata
def test_frozen_clockwf1_reproduces_published_sharpe() -> None:
    """The frozen machine on the sealed inputs gives CLOCKWF-1's 2019-2024 Sharpe 1.0405."""
    if not (R.DATA_DIR / "panels" / "rates_1m").exists():
        pytest.skip("local data not available")
    inp = F.load_inputs(F.make_config(None, post_pass=False))
    wf = R.clockwf1_book(inp)
    year = np.asarray(inp.cal.year)
    sh = R.sharpe(wf[np.isin(year, R.PERIODS["2019-2024"])])
    assert math.isclose(sh, 1.0405, abs_tol=5e-4)
    assert max(F.LOADED.values()) <= "2024-12-31"
    assert inp.cal.days[-1] <= date(2024, 12, 31)
