"""Known-answer tests of the L0 batch-49 screen B (``run_b49b.py``, CLOCKEB-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b49b -q``. Synthetic data except the
``localdata`` tests of the written ``results.json`` and ``trials.jsonl``. Covered: the NW standard
error, the James-Stein factor and the empirical-Bayes weights (known answers), the reduction to the
frozen CLOCKWF-1 sizing with one cell per clock, the walk-forward past-only training set, and the
seal (years after 2024 refused, later rows raise, written results inside the seal).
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

from ustalpha.eval import desk_cost


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b49b.py"
    spec = importlib.util.spec_from_file_location("l0b49b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F
HERE = Path(__file__).resolve().parent
SLOTS = F.Slots((510, 600))


def _cal() -> object:
    out, d = [], date(2010, 1, 4)
    while d <= date(2014, 12, 31):
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return F.make_calendar(out)


def _cell(cal: object, name: str, gross: np.ndarray, d: np.ndarray, inst: str = "ZN") -> object:
    clock = F.Clock(name=name, d=d, slot=np.full(len(d), -1, dtype=np.int64))
    sp = F.spans(clock, "W4", cal.n, SLOTS)
    return F.Cell(
        clock=name,
        window="W4",
        instrument=inst,
        sp=sp,
        gross=gross,
        cost=np.zeros(len(d)),
        valid=sp.ok.copy(),
    )


# ------------------------------------------------------------------ shrinkage known answers


def test_nw_se_matches_desk_cost_t() -> None:
    """Mean / nw_se is exactly desk_cost.nw_t (same automatic lag)."""
    x = np.random.default_rng(1).normal(0.3, 1.0, 87)
    assert math.isclose(float(x.mean()) / R.nw_se(x), desk_cost.nw_t(x), rel_tol=1e-12)
    assert math.isnan(R.nw_se(x[:9]))


def test_js_factor_known_answers() -> None:
    """B = max(0, 1 - (K-2)/sum t^2), capped at 1."""
    assert math.isclose(R.js_factor(np.array([3.0, 0.0, 1.0, 2.0])), 1 - 2 / 14)
    assert R.js_factor(np.array([0.5, -0.5, 0.5, 0.5])) == 0.0  # 1 - 2/1 < 0
    assert R.js_factor(np.array([5.0, 1.0])) == 1.0  # K <= 2: no shrinkage
    assert R.js_factor(np.zeros(5)) == 0.0


def test_eb_weights_known_answer() -> None:
    """Weights B m / s^2 for cells with m > 0 and agreeing halves; zero otherwise."""
    net = np.zeros(1)

    def cs(m: float, se: float, *, ok: bool = True) -> object:
        return R.CellStat(sign=1, m=m, se=se, t=m / se, sd=1.0, n=40, halves_ok=ok, net=net)

    stats = [cs(0.6, 0.2), cs(0.2, 0.1), cs(-0.3, 0.1), cs(0.5, 0.1, ok=False)]
    # t = 3, 2, -3, 5 -> sum t^2 = 47, B = 1 - 2/47
    b, w = R.eb_raw_weights(stats)
    assert math.isclose(b, 1 - 2 / 47)
    assert np.allclose(w, [b * 0.6 / 0.04, b * 0.2 / 0.01, 0.0, 0.0])


def test_clock_training_risk_and_load() -> None:
    """Clock training sd of the weighted book; max load of overlapping weighted intervals."""
    masks = [np.array([True, True, True, False]), np.array([False, True, True, True])]
    nets = [np.array([1.0, 2.0, 3.0]), np.array([1.0, -1.0, 2.0])]
    w = np.array([2.0, 1.0])
    book = np.array([2.0, 4.0 + 1.0, 6.0 - 1.0, 2.0])
    assert math.isclose(R.clock_training_sd(nets, masks, w), float(book.std(ddof=1)))
    ent = np.array([0, 5, 8], dtype=np.int64)
    ext = np.array([10, 9, 20], dtype=np.int64)
    assert R.max_load(ent, ext, np.array([1.0, 0.5, 0.25])) == 1.75


def test_one_cell_per_clock_reduces_to_frozen_sizing() -> None:
    """With one cell per clock (K = 1, B = 1) the EB weights equal the frozen CLOCKWF-1 weights."""
    cal = _cal()
    rng = np.random.default_rng(7)
    cells = []
    for name, step, off in (("nfp", 9, 10), ("cpi", 1, 11)):  # "cpi" overlaps: concurrency 2
        d = np.arange(off, cal.n - 5, step, dtype=np.int64)
        cells.append(_cell(cal, name, rng.normal(1.0, 1.0 + (name == "cpi"), len(d)), d))
    year = 2013
    frozen = {h.cell.clock: h.weight for h in F.select_year(cells, cal, year, "auto")}
    _, held = R.select_year_eb(cells, cal, year, [])
    got = {h.cell.clock: h.weight for h in held}
    assert set(frozen) == set(got) == {"nfp", "cpi"}
    for k, v in frozen.items():
        assert math.isclose(got[k], v, rel_tol=1e-12)


# ------------------------------------------------------------------ walk-forward past-only


def test_walk_forward_uses_only_events_that_ended_before_the_year() -> None:
    """Changing returns of events exiting in or after the test year leaves the weights unchanged."""
    cal = _cal()
    rng = np.random.default_rng(3)
    d = np.arange(10, cal.n - 5, 6, dtype=np.int64)
    g1, g2 = rng.normal(0.8, 1.0, len(d)), rng.normal(0.5, 1.0, len(d))
    year = 2013
    exit_year = cal.year[d + 2]

    def weights(a: np.ndarray, b: np.ndarray) -> list[float]:
        cells = [_cell(cal, "ppi", a, d, "ZN"), _cell(cal, "ppi", b, d, "ZF")]
        _, held = R.select_year_eb(cells, cal, year, [])
        return [h.weight for h in held]

    base = weights(g1, g2)
    assert base
    future = exit_year >= year
    noisy1, noisy2 = g1.copy(), g2.copy()
    noisy1[future] = rng.normal(-5.0, 9.0, int(future.sum()))
    noisy2[future] = rng.normal(5.0, 9.0, int(future.sum()))
    assert weights(noisy1, noisy2) == base
    past = g1.copy()
    past[~future] = past[~future] * 3.0
    assert weights(past, g2) != base


# ------------------------------------------------------------------ seal


def test_years_after_2024_are_refused() -> None:
    """2025 or later is refused here and by the frozen config without the post-pass flag."""
    with pytest.raises(ValueError, match="sealed"):
        R.check_years([2024, 2025])
    with pytest.raises(ValueError, match="sealed"):
        F.make_config((2025,), post_pass=False)
    assert R.check_years(R.TEST_YEARS) == R.TEST_YEARS
    with pytest.raises(ValueError, match="sealed"):
        R.main(["--test-years", "2013-2025"])


def test_seal_guard_raises_on_2025_rows() -> None:
    """The frozen guard raises on any 2025 row; assert_sealed rejects a later loaded date."""
    with pytest.raises(F.SealError):
        F.guard("x", [date(2024, 12, 31), date(2025, 1, 2)], R.SEAL_END)
    with pytest.raises(ValueError, match="seal"):
        R.assert_sealed({"a": "2024-12-31", "b": "2025-01-01"})
    R.assert_sealed({"a": "2024-12-31"})


@pytest.mark.localdata
def test_written_results_inside_seal_and_trials_finite() -> None:
    """results.json loaded nothing after 2024-12-31; trials rows are finite, ok, two samples."""
    res_path, tr_path = HERE / "results.json", HERE / "trials.jsonl"
    if not res_path.exists() or not tr_path.exists():
        pytest.skip("outputs not written")
    res = json.loads(res_path.read_text())
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["config"]["test_years"] == list(range(2013, 2025))
    rows = [json.loads(x) for x in tr_path.read_text().splitlines()]
    assert {r["sample"] for r in rows} == {"development", "validation"}
    for r in rows:
        assert r["candidate_id"] == "CLOCKEB-1/H1/b49b"
        assert r["run_id"] == "claude-r1-20261210"
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
