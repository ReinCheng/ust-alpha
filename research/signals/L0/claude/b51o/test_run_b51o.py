"""Known-answer tests of the RULEWF-1 screen O (``run_b51o.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b51o -q``. Synthetic data, except the
``localdata`` test that reads the written ``results.json`` and ``trials.jsonl``. The tests fix: each
trigger's known answer; triggers use only marks up to D; the averaged cell position, its daily P&L
and netted cost (and the frozen ledger gives the same book); the walk-forward selection uses only
earlier years; the placebo shift; the seal; and the refusal of the post-pass read.
"""

import importlib.util
import json
import math
import sys
from datetime import date
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pytest

from ustalpha.eval import desk_cost

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b51o.py"
    spec = importlib.util.spec_from_file_location("run_b51o_test", path)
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


def test_cta_flip_known_answer() -> None:
    """Sign changes of S, with 0 counting as a change (d = sign of the change)."""
    s = np.array([np.nan, 1 / 3, 1 / 3, -1 / 3, -1.0, 0.0, 1 / 3, 1.0, 0.0, -1 / 3])
    got = R.flips(s, to_nonzero_only=False)
    np.testing.assert_array_equal(got, [0, 0, 0, -1, 0, 1, 1, 0, -1, -1])
    # trigger 5 reading: only changes to a non-zero sign
    got5 = R.flips(s, to_nonzero_only=True)
    np.testing.assert_array_equal(got5, [0, 0, 0, -1, 0, 0, 1, 0, 0, -1])


def test_blend_of_a_trending_level() -> None:
    """A rising then falling level: the blend turns negative once the short lookback does."""
    level = np.r_[np.arange(300.0), 299.0 - 30.0 * np.arange(1, 40)]
    s = R.blend(level, (21, 63, 252))
    assert np.isnan(s[251])
    assert s[299] == 1.0
    assert s[300] == pytest.approx(1 / 3)  # r21 < 0, r63 and r252 > 0
    ev = R.flips(s, to_nonzero_only=False)
    assert ev[300] == 0  # still positive: no flip
    assert (ev[252:300] == 0).all()


def test_first_in_per_side_and_either_side() -> None:
    """'First in k': per side only same-side conditions block; otherwise any condition."""
    raw = np.array([1, 1, 0, -1, 0, 0, 1, 0, 0, 0, 0, 1], dtype=np.int64)
    np.testing.assert_array_equal(
        R.first_in(raw, 4, per_side=True), [1, 0, 0, -1, 0, 0, 1, 0, 0, 0, 0, 1]
    )
    np.testing.assert_array_equal(
        R.first_in(raw, 4, per_side=False), [1, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1]
    )


def test_donchian_known_answer() -> None:
    """New 3-session closing highs and lows, first in 10 per side."""
    level = np.array([0.0, 1, 2, 3, 2.5, 4, 0.0, -1, 5, 6], dtype=float)
    got = R.donchian(level, 3, k=10)
    # D=3: 3 >= max(0,1,2) -> +1; D=5 +1 blocked (high at 3); D=6 0 <= min(3,2.5,4) -> -1;
    # D=7 -1 blocked; D=8 5 >= max -> blocked by D=3 (6 sessions earlier); D=9 blocked
    np.testing.assert_array_equal(got, [0, 0, 0, 1, 0, 0, -1, 0, 0, 0])


def test_rv_skips_unknown_returns() -> None:
    """RV20 is the sd of the last 20 known returns."""
    r = np.arange(1.0, 31.0)
    r[25] = np.nan
    v = R.rv(r, 20)
    assert np.isnan(v[18])
    assert v[19] == pytest.approx(np.std(r[:20], ddof=1))
    known = r[np.isfinite(r)]
    assert v[25] == v[24]  # unknown return: the last 20 known are unchanged
    assert v[29] == pytest.approx(np.std(known[-20:], ddof=1))


def test_volscale_root_and_pooling() -> None:
    """Vol-scaling condition per root; pooling skips opposite dates; first in 10 across roots."""
    n = 30
    s = np.full(n, 1 / 3)
    vol = np.ones(n)
    vol[10] = 1.3  # ratio vs D-5 = 1.3 -> de-gross, d = -sign(S) = -1
    vol[20] = 0.7  # ratio 0.7 -> re-lever, d = +1
    s[17] = -1 / 3  # S changes inside D-5..D for D = 17..22: no condition at 20
    got = R.volscale_root(s, vol, hold=5)
    # D=10 de-gross; D=15 ratio 1/1.3 re-lever; D=20 S changed inside D-5..D; D=25 ratio 1/0.7
    np.testing.assert_array_equal(np.flatnonzero(got), [10, 15, 25])
    assert (got[10], got[15], got[25]) == (-1, 1, -1)
    a = np.zeros(n, dtype=np.int64)
    b = np.zeros(n, dtype=np.int64)
    a[3], b[3] = 1, -1  # opposite on one date: skipped, but it blocks the next 9 sessions
    a[8] = 1
    a[18] = -1  # D-9..D-1 = 9..17 holds no condition
    pooled = R.volscale_pooled([a, b, np.zeros(n, dtype=np.int64)], k=10)
    assert pooled[3] == 0
    assert pooled[8] == 0
    assert pooled[18] == -1


def test_rv_cross_known_answer() -> None:
    """Crossing above p80 gives -1, below p20 gives +1."""
    n = 400
    vol = np.full(n, 1.0)
    vol[300:305] = 5.0  # cross above p80 at 300
    vol[350:] = 0.1  # cross below p20 at 350
    got = R.rv_cross(vol, window=250, k=20)
    assert got[300] == -1
    assert got[350] == 1
    assert (got[:250] == 0).all()


def test_triggers_use_only_marks_up_to_d() -> None:
    """Changing returns after session j never changes any trigger at or before j."""
    rng = np.random.default_rng(1)
    n = 900
    rets = {k: rng.normal(0, 0.004, n) for k in ("ZN", "ZB", "ZF", "ES")}
    rets["ES"][[100, 400]] = np.nan
    base = R.all_triggers(rets, 0)
    assert sum(int((v != 0).sum()) for v in base.values()) > 50
    for j in (300, 500, 700, 850):
        alt = {k: v.copy() for k, v in rets.items()}
        for v in alt.values():
            v[j + 1 :] = rng.normal(0, 0.02, n - j - 1)
        got = R.all_triggers(alt, 0)
        for t in R.TRIGGERS:
            np.testing.assert_array_equal(got[t][: j + 1], base[t][: j + 1], err_msg=t)


# ------------------------------------------------------------------ cells, P&L, ledger


def test_averaged_positions_known_answer() -> None:
    """Overlapping events are averaged; opposite events net to zero."""
    a = np.array([1, 2, 6], dtype=np.int64)
    b = np.array([4, 5, 8], dtype=np.int64)
    d = np.array([1, -1, 1], dtype=np.int64)
    keep = np.array([[True, True, True], [True, False, True]])
    p = R.averaged_positions(a, b, d, keep, 10)
    np.testing.assert_allclose(p[0], [0, 1, 0, 0, -1, 0, 1, 1, 0, 0])
    np.testing.assert_allclose(p[1], [0, 1, 1, 1, 0, 0, 1, 1, 0, 0])
    assert np.abs(p).max() <= 1.0


def test_cell_daily_matches_a_loop() -> None:
    """Daily gross, netted cost (both sides on a roll) and holding flag."""
    rng = np.random.default_rng(2)
    n = 40
    roll = np.arange(n) == 20
    prep = R.Prepared(
        R=rng.normal(size=(1, n)),
        A=np.where(roll, 0.3, 0.0)[None, :],
        B=np.where(roll, 0.0, 0.2)[None, :],
    )
    p = np.zeros((1, n))
    p[0, 5:9] = 1.0
    p[0, 9:12] = -0.5
    p[0, 18:23] = 1.0
    gross, cost, hold = R.cell_daily(prep, p)
    for j in range(1, n):
        held = p[0, j - 1]
        assert gross[0, j] == pytest.approx(prep.R[0, j] * held)
        if j == 20:  # roll: close the old contract and open the new one
            assert cost[0, j] == pytest.approx(0.3 * (abs(held) + abs(p[0, j])))
        else:
            assert cost[0, j] == pytest.approx(0.2 * abs(p[0, j] - held))
        assert hold[0, j] == (held != 0)


def _base(name: str, r: np.ndarray, side: float) -> object:
    n = len(r)
    codes = np.zeros((n, 1), dtype=np.int64)
    return F.make_base(
        name,
        r=r,
        has_mark=np.ones(n, dtype=bool),
        side=np.full(n, side),
        roll_unit=np.zeros(n),
        into=codes,
        after=codes,
        pre=np.zeros((1, n)),
        post=np.zeros((1, n)),
    )


def test_frozen_ledger_reproduces_the_averaged_path() -> None:
    """One-session pieces through the frozen ledger give p x R and |change| x side."""
    rng = np.random.default_rng(3)
    n = 30
    r = rng.normal(size=n)
    bases = {b: _base(b, r if b == "ZN" else np.zeros(n), 0.1) for b in F.BASES}
    path = np.zeros(n)
    path[3:7] = 1.0
    path[7:9] = 0.5
    path[12:14] = -1.0
    held = SimpleNamespace(cell=SimpleNamespace(instrument="ZN"), sign=-1, weight=0.8)
    legs = R.book_legs([R.HeldCell(held=held, window="W3", path=path)])
    gross, cost = F.ledger([bases[b] for b in F.BASES], legs, n, F.Slots((0,)))
    pos = -0.8 * path
    prev = np.r_[0.0, pos[:-1]]
    np.testing.assert_allclose(gross, prev * r, atol=1e-12)
    np.testing.assert_allclose(cost, 0.1 * np.abs(pos - prev), atol=1e-12)


def test_nw_t_rows_matches_desk_cost() -> None:
    """Row-wise NW t equals desk_cost.nw_t (automatic lag)."""
    rng = np.random.default_rng(4)
    x = rng.normal(0.1, 1, size=(3, 700))
    got = R.nw_t_rows(x)
    for i in range(3):
        assert got[i] == pytest.approx(desk_cost.nw_t(x[i]), rel=1e-9)


def test_walk_forward_uses_only_earlier_years() -> None:
    """Selection for year Y is unchanged when returns and events from Y on are altered."""
    rng = np.random.default_rng(5)
    years_of = np.repeat(np.arange(2011, 2017), 250)
    n = len(years_of)
    cal = SimpleNamespace(n=n, year=years_of)
    k = len(R.INSTRUMENT_NAMES)
    drift = np.zeros((k, n))
    drift[3] = 0.4  # one instrument follows d strongly
    ev = np.zeros(n, dtype=np.int64)
    ev[rng.choice(n - 20, 200, replace=False)] = rng.choice([-1, 1], 200)

    def cells_and_prep(events: np.ndarray, noise: np.ndarray) -> tuple[list, object]:
        sp, dirs = R.event_spans(events, "W1", n)
        cell = R.EventCell(
            trigger="t01_zn_cta_flip",
            window="W1",
            sp=sp,
            direction=dirs,
            valid=np.ones((k, len(dirs)), dtype=bool) & sp.ok[None, :],
        )
        pos = R.averaged_positions(sp.a, sp.b, dirs, cell.valid, n)
        held = np.zeros_like(pos)
        held[:, 1:] = pos[:, :-1]
        rr = noise + drift * held
        return [cell], R.Prepared(R=rr, A=np.zeros((k, n)), B=np.full((k, n), 0.01))

    noise = rng.normal(0, 1, size=(k, n))
    cells, prep = cells_and_prep(ev, noise)
    y = 2015
    y0 = int(np.searchsorted(years_of, y))
    best = R.select(cells, prep, cal, [y], 0)[y]
    assert "t01_zn_cta_flip" in best
    assert best["t01_zn_cta_flip"].inst == 3
    ev2 = ev.copy()
    ev2[y0:] = rng.choice([-1, 0, 1], n - y0)
    noise2 = noise.copy()
    noise2[:, y0:] = rng.normal(0, 5, size=(k, n - y0))
    cells2, prep2 = cells_and_prep(ev2, noise2)
    best2 = R.select(cells2, prep2, cal, [y], 0)[y]
    assert best2 == best


def test_circular_shift_keeps_events_and_offset_bounds() -> None:
    """The placebo shift keeps the events and respects the offset bounds."""
    rng = np.random.default_rng(6)
    ev = np.zeros(2000, dtype=np.int64)
    ev[rng.choice(np.arange(100, 2000), 150, replace=False)] = rng.choice([-1, 1], 150)
    for _ in range(50):
        out, k = R.circular_shift(ev, 100, 2000, rng)
        assert 250 <= k <= 1900 - 250
        assert (out[:100] == ev[:100]).all()
        np.testing.assert_array_equal(out[100:], np.roll(ev[100:], k))
        assert sorted(out.tolist()) == sorted(ev.tolist())


# ------------------------------------------------------------------ seal and post-pass refusal


def test_seal_guard_raises_on_a_2025_row() -> None:
    """Any 2025 row raises; a 2025 test year is refused without the post-pass flag."""
    with pytest.raises(F.SealError):
        R.guard("synthetic", [date(2024, 12, 31), date(2025, 1, 1)], R.SEAL_END)
    with pytest.raises(ValueError, match="sealed"):
        F.make_config((2025,), post_pass=False)


def test_post_pass_read_refused(tmp_path: Path) -> None:
    """The post-pass read needs a recorded pass of this exact file."""
    missing = tmp_path / "results.json"
    with pytest.raises(PermissionError, match="no results"):
        R.check_post_pass_allowed(missing)
    fail = {"verdict": {"pass_this_build": False}, "code_sha256": R.code_hash()}
    missing.write_text(json.dumps(fail))
    with pytest.raises(PermissionError, match="does not record a pass"):
        R.check_post_pass_allowed(missing)
    other = {"verdict": {"pass_this_build": True}, "code_sha256": "0" * 64}
    missing.write_text(json.dumps(other))
    with pytest.raises(PermissionError, match="differs"):
        R.check_post_pass_allowed(missing)
    ok = {"verdict": {"pass_this_build": True}, "code_sha256": R.code_hash()}
    missing.write_text(json.dumps(ok))
    R.check_post_pass_allowed(missing)  # allowed only in this exact case
    args = R.parse_args([])
    assert not args.post_pass_read


@pytest.mark.localdata
def test_written_results_inside_seal() -> None:
    """The written results stay inside the seal; trial rows are finite; no local paths."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert res["seal"]["latest_date_loaded"] <= "2024-12-31"
    assert max(res["seal"]["per_input"].values()) <= "2024-12-31"
    assert res["config"]["data_end"] == "2024-12-31"
    assert not res["config"]["post_pass_read"]
    assert not (HERE / "results_postpass.json").exists()
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert {r["sample"] for r in rows} == {"development", "validation"}
    for r in rows:
        assert r["candidate_id"] == "RULEWF-1/H1/b51o"
        assert r["run_id"] == "claude-r0-20261210"
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
    text = path.read_text() + (HERE / "REPORT.md").read_text()
    assert "/" + "Users" not in text
