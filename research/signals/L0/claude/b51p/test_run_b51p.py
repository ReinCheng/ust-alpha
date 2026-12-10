"""Known-answer tests of screen P of RULEWF-1 (``run_b51p.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b51p -q``. Synthetic data only, except the
seal test, which reads the written ``results.json`` and ``trials.jsonl``. The tests fix: trigger
known answers; triggers use only marks up to D; averaged cell positions; the daily cost ledger;
walk-forward training uses only sessions and events before the test year; equal-risk sizing within
one unit; the circular-shift placebo; the seal; the post-pass read is refused.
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
import pytest

from ustalpha.eval import desk_cost

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b51p.py"
    spec = importlib.util.spec_from_file_location("run_b51p_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F


# ------------------------------------------------------------------ trigger known answers


def test_cta_flips_known_answer() -> None:
    """Sign changes of S; a move into S = 0 counts, with d = sign of the change."""
    s = np.array([np.nan, 1 / 3, 1 / 3, -1 / 3, 0.0, 1 / 3, 1.0, -1.0])
    t, d = R.cta_flips(s)
    assert t.tolist() == [3, 4, 5, 7]
    assert d.tolist() == [-1, 1, 1, -1]


def test_blend_flips_known_answer() -> None:
    """Events only when sign(S4) turns non-zero and differs from the previous session's."""
    s = np.array([0.5, 0.0, 0.5, -0.5, 0.0, 0.0, -0.5, 0.5])
    t, d = R.blend_flips(s)
    assert t.tolist() == [2, 3, 6, 7]
    assert d.tolist() == [1, -1, -1, 1]


def test_lookback_blend_known_answer() -> None:
    """S = mean of signs of level changes over the lookbacks; NaN before the longest."""
    level = np.array([0.0, 1.0, 2.0, 1.5, 3.0, 2.0])
    s = R.blend(level, (1, 2))
    assert np.isnan(s[:2]).all()
    # t=2: +1, +1; t=3: sign(1.5-2) = -1, sign(1.5-1) = +1; t=4: +1, +1; t=5: -1, +1
    assert s[2:].tolist() == [1.0, 0.0, 1.0, 0.0]


def test_debounce_first_in_k() -> None:
    """A hit counts only when no hit lies in the previous k-1 sessions."""
    t = np.array([1, 2, 3, 15, 20, 30], dtype=np.int64)
    d = np.ones(6, dtype=np.int64)
    kt, _ = R.debounce(t, d, 10)
    assert kt.tolist() == [1, 15, 30]  # 30: the hit at 20 is 10 sessions earlier
    kt2, _ = R.debounce(np.array([0, 10, 20], dtype=np.int64), np.ones(3, dtype=np.int64), 10)
    assert kt2.tolist() == [0, 10, 20]


def test_donchian_known_answer() -> None:
    """Rising level: new highs every session from n on; one event per 10-session run."""
    n = 5
    level = np.r_[np.zeros(n), np.arange(1, 31, dtype=float)]
    t, d = R.donchian(level, n)
    assert t.tolist() == [n]
    assert d.tolist() == [1]
    # a fall to new lows after the run gives a -1 event; highs and lows debounce separately
    level2 = np.r_[level, level[-1] - np.arange(1, 4, dtype=float) * 100]
    t2, d2 = R.donchian(level2, n)
    assert t2.tolist() == [n, len(level)]
    assert d2.tolist() == [1, -1]


def test_donchian_uses_previous_window_only() -> None:
    """The comparison window is the previous n sessions (equal to the max counts as a hit)."""
    level = np.array([0.0, 2.0, 1.0, 1.0, 2.0, 0.5])
    t, d = R.donchian(level, 3, k=1)
    # t=3: prev (0,2,1) -> 1 neither; t=4: prev (2,1,1) max 2 -> 2 >= 2 hit up; t=5: prev (1,1,2)
    # min 1 -> 0.5 <= 1 hit down
    assert t.tolist() == [4, 5]
    assert d.tolist() == [1, -1]


def test_rv_known_answer() -> None:
    """RV = sd (ddof 1) of the last n returns; NaN when a return in the window is missing."""
    ret = np.array([np.nan, 1.0, -1.0, 1.0, -1.0, 2.0])
    v = R.rv(ret, 3)
    assert np.isnan(v[:3]).all()
    assert v[3] == pytest.approx(np.std([1.0, -1.0, 1.0], ddof=1))
    assert v[5] == pytest.approx(np.std([1.0, -1.0, 2.0], ddof=1))


def test_rv_crossings_known_answer() -> None:
    """Crossing above p80 of the previous window -> d -1; below p20 -> d +1; first in k."""
    v = np.r_[np.tile([1.0, 2.0], 6), 5.0, 5.0, 0.5, 0.4]
    t, d = R.rv_crossings(v, window=10, k=20)
    # p80 of the alternating window is 2 and p20 is 1: 5.0 at 12 crosses up (d -1), 13 stays
    # above; 0.5 at 14 crosses below p20 (d +1), 15 stays below
    assert t.tolist() == [12, 14]
    assert d.tolist() == [-1, 1]


def test_volscale_hits_known_answer() -> None:
    """S unchanged and non-zero over 5 sessions, RV ratio over 5 sessions in the bands."""
    s = np.full(12, 1 / 3)
    s[3] = -1 / 3
    v = np.array([1.0, 1, 1, 1, 1, 1, 1, 1, 1, 1.3, 1.2, 0.7])
    t, d = R.volscale_hits(s, v)
    # t=9: S[4..9] constant, v9/v4 = 1.3 -> de-gross d = -1; t=10: 1.2 no; t=11: 0.7/1 -> +1
    assert t.tolist() == [9, 11]
    assert d.tolist() == [-1, 1]
    s0 = np.zeros(12)
    assert len(R.volscale_hits(s0, v)[0]) == 0


def test_pooled_volscale_skips_opposite_dates() -> None:
    """Dates where roots disagree are skipped, then first in 10 across roots."""
    days = [date(2020, 1, 1) + timedelta(days=i) for i in range(40)]
    a = ([days[2], days[5], days[30]], np.array([1, -1, 1]))
    b = ([days[2], days[25]], np.array([-1, 1]))
    out_days, out_d = R.pooled_volscale([a, b], days)
    # day 2 skipped (opposite); day 5 kept; day 25 kept (20 after 5); day 30 within 10 of 25
    assert out_days == [days[5], days[25]]
    assert out_d.tolist() == [-1, 1]


def _series(seed: int, n: int = 700) -> Any:
    rng = np.random.default_rng(seed)
    days = tuple(date(2010, 6, 1) + timedelta(days=i) for i in range(n))
    ret = rng.normal(0, 0.003, n) * (1 + 0.8 * np.sin(np.arange(n) / 40.0))
    ret[0] = np.nan
    return days, ret


def _all_series(n: int = 700, cut: int | None = None, bump: bool = False) -> dict[str, Any]:
    out = {}
    for k, r in enumerate(("ZN", "ZB", "ZF", "ES")):
        days, ret = _series(10 + k, n)
        if bump and cut is not None:
            ret = ret.copy()
            ret[cut:] = ret[cut:] * -3.0 + 0.01
        if cut is not None and not bump:
            days, ret = days[:cut], ret[:cut]
        out[r] = R.Series(root=r, days=days, ret=ret)
    return out


def test_triggers_use_only_marks_up_to_d() -> None:
    """Every trigger event on or before D is the same when later marks are dropped or changed."""
    n, cut = 700, 520
    full = _all_series(n)
    master = full["ZN"].days
    base = R.build_triggers(full, master)
    trunc = R.build_triggers(_all_series(n, cut=cut), master[:cut])
    changed = R.build_triggers(_all_series(n, cut=cut, bump=True), master)
    last = master[cut - 1]
    total = 0
    for name in R.TRIGGERS:
        ref = [(x, int(dd)) for x, dd in zip(*base[name], strict=True) if x <= last]
        for other in (trunc, changed):
            got = [(x, int(dd)) for x, dd in zip(*other[name], strict=True) if x <= last]
            assert got == ref, name
        total += len(ref)
    assert total > 30  # the synthetic data fire the triggers


# ------------------------------------------------------------------ synthetic market


def _ctx(n_years: int = 8, seed: int = 1, per_year: int = 120) -> Any:
    """Synthetic master calendar and seven bases (every mark present, constant costs)."""
    rng = np.random.default_rng(seed)
    n = n_years * per_year
    year = np.repeat(np.arange(2011, 2011 + n_years), per_year).astype(np.int64)
    bases = {}
    for k, b in enumerate(F.BASES):
        r = rng.normal(0, 3.0, n)
        r[0] = 0.0
        width = 4 if b == "PACK" else 1
        ids = np.full((n, width), 100 + k, dtype=np.int64)
        bases[b] = F.make_base(
            b,
            r=r,
            has_mark=np.ones(n, dtype=bool),
            side=np.full(n, 0.1),
            roll_unit=np.zeros(n),
            into=ids,
            after=ids.copy(),
            pre=np.zeros((0, n)),
            post=np.zeros((0, n)),
        )
    return R.make_ctx(bases, year, 0, [])


def _events(ctx: Any, seed: int = 3) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    out = {}
    for name in R.TRIGGERS:
        idx = np.sort(rng.choice(np.arange(5, ctx.n - 12), size=90, replace=False))
        out[name] = R.Events(d_idx=idx.astype(np.int64), sign=rng.choice([-1, 1], size=90))
    return out


def test_avg_position_known_answer() -> None:
    """Open over (entry, exit]; same-sign overlaps stay at one unit, opposite ones net to zero."""
    ctx = _ctx(n_years=1)
    ev = R.Events(d_idx=np.array([10, 12, 30, 31]), sign=np.array([1, 1, 1, -1]))
    cell = R.event_cell(ev, (0, 4), ctx)
    inc = np.ones(cell.valid.shape, dtype=bool)
    p = R.avg_position(cell, inc, ctx.n)[:, 0]
    assert p[10] == 0.0
    assert p[11:17].tolist() == [1.0] * 6
    assert p[17] == 0.0
    assert p[31] == 1.0
    assert p[32:35].tolist() == [0.0] * 3  # +1 and -1 open: averaged to zero
    assert p[35] == -1.0
    assert p[36] == 0.0
    assert abs(p).max() <= 1.0


def test_daily_cost_equals_explicit_orders() -> None:
    """Cost = |position change| x side at each mark, plus roll on carried units."""
    p = np.array([[0.0], [1.0], [1.0], [0.5], [-0.5], [0.0]])
    r = np.ones((6, 1))
    side = np.full((6, 1), 0.2)
    roll = np.zeros((6, 1))
    roll[2, 0] = 1.0
    g, c = R.daily_gross_cost(p, r, side, roll)
    assert g[:, 0].tolist() == p[:, 0].tolist()
    # marks: 0 -> buy 1 (0.2); 1 -> none; 2 -> sell 0.5 (0.1) + roll on 0.5 carried (0.5)
    # 3 -> sell 1 (0.2); 4 -> buy 0.5 (0.1); 5 -> nothing after
    assert c[:, 0] == pytest.approx([0.2, 0.0, 0.6, 0.2, 0.1, 0.0])


def test_nw_auto_cols_matches_desk_cost() -> None:
    """The vectorised training t equals desk_cost.nw_t column by column."""
    rng = np.random.default_rng(5)
    x = rng.normal(0.1, 1.0, (400, 3))
    t = R.nw_auto_cols(x)
    for j in range(3):
        assert t[j] == pytest.approx(desk_cost.nw_t(x[:, j]))


def test_walk_forward_uses_only_past() -> None:
    """Selection for year Y is unchanged when returns and events from Y on are changed."""
    ctx = _ctx()
    ev = _events(ctx)
    y = 2016
    e = int(np.searchsorted(ctx.year, y))
    cells = R.build_cells(ev, ctx)
    held = R.select_year(cells, ctx, y)
    # change every return from the first session of Y and move events entering from Y
    bases2 = {}
    for b, base in ctx.bases.items():
        r2 = base.r.copy()
        r2[e:] = -5.0 * r2[e:] + 1.0
        bases2[b] = F.make_base(
            b,
            r=r2,
            has_mark=base.has_mark,
            side=base.side,
            roll_unit=base.roll_unit,
            into=base.into,
            after=base.after,
            pre=base.pre,
            post=base.post,
        )
    ctx2 = R.make_ctx(bases2, ctx.year, 0, [])
    ev2 = {}
    for k, v in ev.items():
        keep = v.d_idx < e
        extra = np.arange(e, ctx.n - 12, 7, dtype=np.int64)
        ev2[k] = R.Events(
            d_idx=np.r_[v.d_idx[keep], extra], sign=np.r_[v.sign[keep], np.ones(len(extra), int)]
        )
    held2 = R.select_year(R.build_cells(ev2, ctx2), ctx2, y)
    assert [(h.key, h.sign, round(h.t, 9), h.k) for h in held] == [
        (h.key, h.sign, round(h.t, 9), h.k) for h in held2
    ]


def test_training_excludes_events_ending_in_test_year() -> None:
    """An event whose exit falls in the test year is not a training event."""
    ctx = _ctx(n_years=3)
    e = int(np.searchsorted(ctx.year, 2013))
    ev = R.Events(d_idx=np.array([e - 3, e - 20]), sign=np.array([1, 1]))
    cell = R.event_cell(ev, R.WINDOWS["W3"], ctx)
    c = R.train_cell(cell, ctx, e)
    assert c.k.max() == 1  # only the event that closed before the year


def test_sizing_equal_risk_within_one_unit() -> None:
    """Weights r/sd with r = min sd: equal per-event risk, the largest weight is one unit."""
    ctx = _ctx()
    ev = _events(ctx, seed=11)
    # make one trigger's W1 ZN cell strongly profitable so selection is non-empty
    for name in R.TRIGGERS[:3]:
        v = ev[name]
        r = ctx.bases["ZN"].r
        sign = np.sign(r[np.minimum(v.d_idx + 1, ctx.n - 1)]).astype(np.int64)
        sign[sign == 0] = 1
        ev[name] = R.Events(d_idx=v.d_idx, sign=sign)
    cells = R.build_cells(ev, ctx)
    held = R.select_year(cells, ctx, 2017)
    assert held
    assert max(h.weight for h in held) == pytest.approx(1.0)
    r_y = min(h.sd for h in held)
    assert all(abs(h.weight * h.sd - r_y) < 1e-12 for h in held)
    q = R.book_positions(cells, ctx, held)
    per_cell_max = max(float(np.abs(R.book_positions(cells, ctx, [h])).sum(1).max()) for h in held)
    assert per_cell_max <= 1.0 + 1e-9
    assert np.isfinite(q).all()


def test_placebo_shift_keeps_pairs_and_offset() -> None:
    """The circular shift moves dates by 250..L-250 sessions and keeps each d with its event."""
    first, n = 50, 1500
    span = n - first
    for seed in range(20):
        one = R.shift_events(
            R.Events(d_idx=np.array([100]), sign=np.array([1])),
            first,
            n,
            np.random.default_rng(seed),
        )
        assert R.MIN_SHIFT <= (int(one.d_idx[0]) - 100) % span <= span - R.MIN_SHIFT
    ev = R.Events(d_idx=np.array([100, 400, 900, 1400]), sign=np.array([1, -1, -1, 1]))
    out = R.shift_events(ev, first, n, np.random.default_rng(7))
    assert ((out.d_idx >= first) & (out.d_idx < n)).all()
    assert (np.diff(out.d_idx) > 0).all()
    gaps_in = np.diff(np.r_[ev.d_idx, ev.d_idx[0] + span])
    gaps_out = np.diff(np.r_[out.d_idx, out.d_idx[0] + span])
    k = next(
        j for j in range(4) if np.roll(ev.sign, -j).tolist() == out.sign.tolist()
    )  # the cyclic order of (date, d) pairs is kept
    assert np.roll(gaps_in, -k).tolist() == gaps_out.tolist()


# ------------------------------------------------------------------ seal and post-pass refusal


def test_make_config_refuses_sealed_years() -> None:
    """Years from 2025 need the post-pass flag; the default reads through 2024-12-31 only."""
    with pytest.raises(ValueError, match="sealed"):
        R.make_config([2024, 2025], post_pass=False)
    cfg = R.make_config(None, post_pass=False)
    assert cfg.data_end == date(2024, 12, 31)
    assert cfg.test_years == tuple(range(2014, 2025))
    assert R.make_config(None, post_pass=True).data_end == date(2026, 11, 30)


def test_guard_raises_after_end() -> None:
    """A row dated after the last readable date raises."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2024, 12, 31), date(2025, 1, 1)], date(2024, 12, 31))


def _results(tmp: Path, *, g1: bool, g2: bool, latest: str = "2024-12-31") -> Path:
    p = tmp / "results.json"
    p.write_text(
        json.dumps(
            {"verdict": {"gate1_pass": g1, "gate2_pass": g2}, "seal": {"max_latest": latest}}
        )
    )
    return p


def test_post_pass_refused(tmp_path: Path) -> None:
    """Refused without results, without a recorded pass, with a bad seal, unconfirmed, or reused."""
    out = tmp_path / "postpass.json"
    with pytest.raises(R.PostPassRefusedError, match="no default-run"):
        R.check_post_pass_allowed(tmp_path / "results.json", out, builds_agree=True)
    res = _results(tmp_path, g1=True, g2=False)
    with pytest.raises(R.PostPassRefusedError, match="does not record a pass"):
        R.check_post_pass_allowed(res, out, builds_agree=True)
    res = _results(tmp_path, g1=True, g2=True, latest="2025-01-02")
    with pytest.raises(R.PostPassRefusedError, match="seal"):
        R.check_post_pass_allowed(res, out, builds_agree=True)
    res = _results(tmp_path, g1=True, g2=True)
    with pytest.raises(R.PostPassRefusedError, match="gate 3"):
        R.check_post_pass_allowed(res, out, builds_agree=False)
    out.write_text("{}")
    with pytest.raises(R.PostPassRefusedError, match="already used"):
        R.check_post_pass_allowed(res, out, builds_agree=True)
    out.unlink()
    R.check_post_pass_allowed(res, out, builds_agree=True)  # allowed only with everything


def test_main_post_pass_refused_by_default() -> None:
    """The command line refuses the post-pass read without the lead's confirmation."""
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"])
    assert not (HERE / R.OUT_POSTPASS).exists()


def test_written_results_inside_seal() -> None:
    """results.json: every source's latest loaded date is before 2025; trials rows are clean."""
    res_path = HERE / R.OUT_RESULTS
    if not res_path.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(res_path.read_text())
    latest = res["seal"]["latest_date_loaded"]
    assert latest
    assert max(latest.values()) < "2025-01-01"
    assert res["seal"]["max_latest"] < "2025-01-01"
    assert res["config"]["data_end"] == "2024-12-31"
    assert res["config"]["post_pass_read"] is False
    rows = [json.loads(x) for x in (HERE / R.OUT_TRIALS).read_text().splitlines()]
    assert rows
    for row in rows:
        assert row["candidate_id"] == "RULEWF-1/H1/b51p"
        assert row["run_id"] == "claude-r1-20261210"
        assert row["status"] == "ok"
        assert row["sample"] in {"development", "validation"}
        assert math.isfinite(row["value"])
    text = res_path.read_text() + (HERE / "REPORT.md").read_text()
    assert "/" + "Users" not in text
