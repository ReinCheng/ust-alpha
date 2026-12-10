"""Known-answer tests of the STATEWF-1 screen T (``run_b48t.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b48t -q``. Synthetic data, except two
``localdata`` tests: one rebuilds the real states with data cut at 2020-12-31 and checks that every
state value up to then is unchanged by later data; the other reads the written ``results.json`` and
``trials.jsonl`` (seal record, finite values). The tests fix: states use only data known at the
15:00 mark of D; terciles use trailing sessions only; the walk-forward selection uses only earlier
years; the cell's daily P&L and netted cost; the placebo shift; the seal; and the refusal of the
post-pass read by default.
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

from ustalpha.eval import desk_cost

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b48t.py"
    spec = importlib.util.spec_from_file_location("run_b48t_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ point-in-time states


def test_asof_uses_only_values_known_by_the_mark() -> None:
    """A state value at a mark is the latest-dated observation known by that mark."""
    days = _weekdays(date(2020, 1, 6), date(2020, 3, 31))
    sess = R.to_days(days)
    marks = R.mark_ns(days)
    obs = sess[:30]
    vals = np.arange(30, dtype=float)
    known = R.known_after_sessions(obs, sess, marks, 1)
    x = R.asof(obs, vals, known, marks)
    assert math.isnan(x[0])  # nothing is known at the first mark
    np.testing.assert_array_equal(x[1:31], vals)  # each value appears one session later
    assert (x[31:] == vals[-1]).all()
    # a late revision of an old observation only shows from its own known time on
    known2 = known.copy()
    known2[5] = marks[20]
    y = R.asof(obs, vals, known2, marks)
    assert y[6] == vals[4]  # obs 5 not yet known at session 6: the latest known is obs 4
    assert y[20] == vals[19]  # once known, the latest-dated known value still wins
    # changing anything known after a mark never changes the value at that mark
    vals3 = vals.copy()
    vals3[25:] += 100.0
    z = R.asof(obs, vals3, known, marks)
    np.testing.assert_array_equal(z[:26], x[:26])


def test_publication_lags_in_sessions_and_tff_monday() -> None:
    """Session lags count sessions after the date; TFF is known the Monday after release."""
    days = _weekdays(date(2021, 3, 1), date(2021, 3, 31))
    sess = R.to_days(days)
    marks = R.mark_ns(days)
    fri, sat = R.to_days([date(2021, 3, 5)]), R.to_days([date(2021, 3, 6)])
    mon = days.index(date(2021, 3, 8))
    assert R.known_after_sessions(fri, sess, marks, 1)[0] == marks[mon]
    assert R.known_after_sessions(fri, sess, marks, 2)[0] == marks[mon + 1]
    assert R.known_after_sessions(sat, sess, marks, 1)[0] == marks[mon]
    with pytest.raises(ValueError, match="at least one session"):
        R.known_after_sessions(fri, sess, marks, 0)
    # TFF: Friday 15:30 New York release -> the following Monday 15:00 New York
    rel = R.utc_ns(["2021-03-05 20:30:00"])
    assert R.monday_after(rel)[0] == R.mark_ns([date(2021, 3, 8)])[0]
    # a delayed Tuesday release -> the Monday after it
    rel2 = R.utc_ns(["2021-03-09 20:30:00"])
    assert R.monday_after(rel2)[0] == R.mark_ns([date(2021, 3, 15)])[0]


def test_tercile_rank_uses_trailing_window_only() -> None:
    """Ranks use the trailing 750 sessions only and need 700 known values."""
    rng = np.random.default_rng(1)
    x = rng.normal(size=1200)
    x[100:110] = np.nan
    rk = R.tercile_rank(x, window=750, min_valid=700)
    assert np.isnan(rk[:709]).all()  # fewer than 700 known values before then
    assert np.isfinite(rk[709])
    i = 900
    w = x[i - 749 : i + 1]
    w = w[np.isfinite(w)]
    want = ((w < x[i]).sum() + 0.5 * (w == x[i]).sum()) / len(w)
    assert rk[i] == pytest.approx(want)
    y = x.copy()
    y[i + 1 :] = rng.normal(size=len(y) - i - 1) * 50
    np.testing.assert_array_equal(R.tercile_rank(y)[: i + 1], R.tercile_rank(x)[: i + 1])
    flat = np.zeros(800)
    m = R.tercile_masks(R.tercile_rank(flat))
    assert not m["top"].any()
    assert not m["bottom"].any()  # a flat state is in neither tercile


@pytest.mark.localdata
def test_real_states_unchanged_by_later_data() -> None:
    """States built from data cut at 2020-12-31 equal the full build on every session to then."""
    cfg = R.make_config(R.TEST_YEARS)
    try:
        inp = F.load_inputs(cfg)
    except FileNotFoundError, OSError:
        pytest.skip("local data not available")
    cal = inp.cal
    full = R.build_states(cal, inp.bases, cfg.data_end)
    cut = date(2020, 12, 31)
    m = int(np.searchsorted(np.array(cal.days, dtype=object), cut, side="right"))
    cal_cut = F.make_calendar(cal.days[:m])
    bases_cut = {k: SimpleNamespace(r=np.asarray(inp.bases[k].r)[:m]) for k in ("ZT", "ZF", "ZN")}
    part = R.build_states(cal_cut, bases_cut, cut)
    assert part.n_pre == full.n_pre
    k = part.n_pre + m
    for s in R.STATE_NAMES:
        np.testing.assert_array_equal(part.series[s], full.series[s][:k], err_msg=s)
        np.testing.assert_array_equal(
            R.tercile_rank(part.series[s]), R.tercile_rank(full.series[s])[:k], err_msg=s
        )


# ------------------------------------------------------------------ cells and the machine


def _bases(cal: object, rng: np.random.Generator, boost: np.ndarray | None = None) -> dict:
    n = cal.n
    out = {}
    for i, b in enumerate(F.BASES):
        r = rng.normal(0.0, 3.0, n)
        if boost is not None and b == "ZN":
            r = r + boost
        out[b] = F.make_base(
            b,
            r=r,
            has_mark=np.ones(n, dtype=bool),
            side=np.full(n, 0.02),
            roll_unit=np.where(np.arange(n) % 63 == 62, 0.04, 0.0),
            into=np.full((n, 1), 10 * i, dtype=np.int64) + (np.arange(n)[:, None] // 63),
            after=np.full((n, 1), 10 * i, dtype=np.int64) + ((np.arange(n)[:, None] + 1) // 63),
            pre=np.zeros((0, n)),
            post=np.zeros((0, n)),
        )
    return out


def test_cell_daily_matches_a_loop() -> None:
    """Daily P&L and netted cost of a cell equal a plain loop over positions."""
    cal = F.make_calendar(_weekdays(date(2012, 1, 2), date(2012, 12, 31)))
    rng = np.random.default_rng(3)
    bases = _bases(cal, rng)
    prep = R.prepare(bases, cal.n, [])
    mask = rng.random(cal.n) < 0.4
    for h in R.HORIZONS:
        gross, cost, active = R.cell_daily(prep, mask, h)
        i = R.INSTRUMENT_NAMES.index("ZF/ZN")
        pos = np.zeros(cal.n)  # units held after each mark
        for j in range(cal.n):
            pos[j] = sum(mask[j - k] for k in range(h) if j - k >= 0)
        for j in range(1, cal.n):
            want_g = sum(f * bases[b].r[j] for b, f in F.INSTRUMENTS["ZF/ZN"]) * pos[j - 1]
            assert gross[i, j] == pytest.approx(want_g)
            want_c = 0.0
            for b, f in F.INSTRUMENTS["ZF/ZN"]:
                base = bases[b]
                if base.roll_unit[j] > 0:
                    want_c += abs(f) * base.side[j] * (pos[j - 1] + pos[j])
                else:
                    want_c += abs(f) * base.side[j] * abs(pos[j] - pos[j - 1])
            assert cost[i, j] == pytest.approx(want_c)
            assert active[i, j] == (pos[j - 1] > 0)


def test_nw_t_rows_matches_desk_cost() -> None:
    """The row-wise NW t equals desk_cost.nw_t (automatic lag)."""
    rng = np.random.default_rng(4)
    x = rng.normal(0.1, 1.0, size=(3, 437))
    got = R.nw_t_rows(x)
    for i in range(3):
        assert got[i] == pytest.approx(desk_cost.nw_t(x[i]))


def test_walk_forward_uses_only_earlier_years() -> None:
    """A test year's selection ignores that year and later; a planted cell is found."""
    cal = F.make_calendar(_weekdays(date(2010, 6, 7), date(2016, 12, 30)))
    n = cal.n
    rng = np.random.default_rng(5)
    state = rng.normal(size=n)
    top = state > np.quantile(state, 2 / 3)
    boost = np.zeros(n)
    boost[1:] = np.where(top[:-1], 1.5, 0.0)  # ZN gains the session after a top-tercile day
    bases = _bases(cal, rng, boost)
    prep = R.prepare(bases, n, [])
    masks = {"zn_ret20": {"top": top, "bottom": state < np.quantile(state, 1 / 3)}}
    start = {"zn_ret20": 0}
    years = (2014, 2015, 2016)
    best = R.select(masks, start, prep, cal, years)
    c = best[2015]["zn_ret20"]
    assert c.tercile == "top"
    assert c.h == 1
    assert "ZN" in R.INSTRUMENT_NAMES[c.inst]
    # rewrite every return from 2015 on: the 2015 selection must not move
    y0 = int(np.searchsorted(cal.year, 2015))
    rng2 = np.random.default_rng(9)
    bases2 = {}
    for b, base in bases.items():
        r = base.r.copy()
        r[y0:] = rng2.normal(0.0, 30.0, n - y0)
        bases2[b] = F.make_base(
            b,
            r=r,
            has_mark=base.has_mark,
            side=base.side,
            roll_unit=base.roll_unit,
            into=base.into,
            after=base.after,
            pre=base.pre,
            post=base.post,
        )
    best2 = R.select(masks, start, R.prepare(bases2, n, []), cal, years)
    assert best2[2015] == best[2015]
    assert best2[2014] == best[2014]
    # the book trades the held cell only in its test year, with equal-risk sizing within 1 unit
    held = R.held_year(best[2015], masks, prep, cal, 2015)
    assert len(held) == 1
    h = held[0]
    assert (cal.year[h.test] == 2015).all()
    assert h.weight * h.conc <= 1.0 + 1e-12


def test_circular_shift_keeps_values_and_offset_bounds() -> None:
    """Placebo shifts are circular, at least 250 sessions, on the known span."""
    rng = np.random.default_rng(6)
    x = np.full(2000, np.nan)
    x[300:] = rng.normal(size=1700)
    for k in range(20):
        y, off = R.circular_shift(x, np.random.default_rng(k))
        assert R.PLACEBO_MIN_SHIFT <= off <= 1700 - R.PLACEBO_MIN_SHIFT
        assert np.isnan(y[:300]).all()
        np.testing.assert_array_equal(np.sort(y[300:]), np.sort(x[300:]))
        np.testing.assert_array_equal(y[300:], np.roll(x[300:], off))


# ------------------------------------------------------------------ seal and the post-pass flag


def test_post_pass_read_refused_by_default() -> None:
    """Years after 2024 are refused unless --post-pass-read is given."""
    assert R.parse_args([]).post_pass_read is False
    cfg = R.make_config(R.TEST_YEARS)
    assert cfg.data_end == date(2024, 12, 31)
    assert not cfg.post_pass
    with pytest.raises(ValueError, match="sealed"):
        R.make_config((2025,))
    with pytest.raises(ValueError, match="sealed"):
        R.make_config((2024, 2026))
    pp = R.make_config(None, post_pass=True)  # configuration only: nothing is read
    assert pp.data_end == date(2026, 11, 30)
    assert pp.test_years == (2025, 2026)
    assert R.parse_args(["--post-pass-read"]).post_pass_read is True


def test_seal_guard_raises_on_a_2025_row() -> None:
    """The seal guard raises on any row dated 2025-01-01 or later."""
    with pytest.raises(F.SealError):
        R.guard("synthetic", [date(2024, 12, 31), date(2025, 1, 1)], R.SEAL_END)
    F.LOADED.pop("synthetic", None)


@pytest.mark.localdata
def test_written_results_inside_seal() -> None:
    """The written results stay inside the seal; trial rows are finite."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert res["config"]["post_pass_read"] is False
    assert res["config"]["test_years"] == list(range(2013, 2025))
    latest = res["seal"]["latest_date_loaded"]
    assert latest
    assert max(latest.values()) <= "2024-12-31"
    rows = [json.loads(line) for line in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    assert {r["sample"] for r in rows} == {"development", "validation"}
    for r in rows:
        assert r["candidate_id"] == "STATEWF-1/H1/b48t"
        assert r["run_id"] == "claude-r0-20261210"
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
    assert not (HERE / "results_postpass.json").exists()
