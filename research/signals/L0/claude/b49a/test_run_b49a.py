"""Known-answer tests of the CLOCKEB-1 screen A (``run_b49a.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b49a -q``. Synthetic data only, except the
last test, which reads the written ``results.json`` and ``trials.jsonl``. The tests fix: the
James-Stein factor and the shrunk weights, one unit of training risk per clock, the reduction to the
frozen sizing with one cell per clock, the walk-forward split (only earlier years train), and the
seal (nothing dated 2025-01-01 or later is read; later test years are refused before any read).
"""

import hashlib
import importlib.util
import json
import math
import sys
from dataclasses import replace
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

from ustalpha.eval import desk_cost

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b49a.py"
    spec = importlib.util.spec_from_file_location("run_b49a_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F
SLOTS = F.Slots((510,))


def _cal() -> Any:
    out, d = [], date(2010, 1, 4)
    while d <= date(2014, 12, 31):
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return F.make_calendar(out)


def _cells(
    cal: Any, name: str, grosses: list[np.ndarray], step: int = 5, costs: list[float] | None = None
) -> list[Any]:
    """Cells of one untimed clock (window W4, distinct instruments) with the given gross."""
    d = np.arange(5, 5 + step * len(grosses[0]), step, dtype=np.int64)
    sp = F.spans(F.Clock(name=name, d=d, slot=np.full(len(d), -1)), "W4", cal.n, SLOTS)
    insts = list(F.INSTRUMENTS)
    return [
        F.Cell(
            clock=name,
            window="W4",
            instrument=insts[i],
            sp=sp,
            gross=g,
            cost=np.full(len(d), costs[i] if costs else 0.0),
            valid=sp.ok.copy(),
        )
        for i, g in enumerate(grosses)
    ]


def test_frozen_machine_is_the_frozen_file() -> None:
    """The imported machine is the frozen file (sha256 8a0b623d...)."""
    assert hashlib.sha256(R.FROZEN_PATH.read_bytes()).hexdigest() == R.FROZEN_SHA
    assert R.FROZEN_SHA.startswith("8a0b623d")


def test_james_stein_factor_known_answers() -> None:
    """B = max(0, 1 - (K - 2) / sum t^2); none below three cells."""
    assert R.js_factor(np.array([3.0, 4.0, 0.0])) == pytest.approx(1.0 - 1.0 / 25.0)
    assert R.js_factor(np.array([2.0, -2.0, 2.0, -2.0])) == pytest.approx(1.0 - 2.0 / 16.0)
    assert R.js_factor(np.array([0.5, 0.5, 0.5])) == 0.0  # 1 - 1/0.75 < 0: positive part
    assert R.js_factor(np.array([5.0, 5.0])) == 0.0  # K < 3
    assert R.js_factor(np.array([])) == 0.0


def test_nw_se_matches_the_frozen_training_t() -> None:
    """Mean / se is desk_cost.nw_t (the frozen automatic-lag training t)."""
    x = np.random.default_rng(3).standard_normal(77) + 0.2
    assert float(x.mean()) / R.nw_se(x) == pytest.approx(desk_cost.nw_t(x))
    assert math.isnan(R.nw_se(np.ones(5)))


def test_shrunk_weights_and_unit_training_risk() -> None:
    """u_k = B m_k / s_k^2 for positive shrunk means with agreeing halves; clock sd = 1."""
    cal = _cal()
    rng = np.random.default_rng(7)
    n = 60
    flip = np.r_[np.full(n // 2, 1.0), np.full(n - n // 2, -1.0)]
    grosses = [
        3.0 + rng.standard_normal(n),  # strong, long
        -2.0 + 2.0 * rng.standard_normal(n),  # strong, short
        rng.standard_normal(n) + 0.05,  # weak
        4.0 * flip + 0.5 * rng.standard_normal(n),  # halves disagree
    ]
    cells = _cells(cal, "cpi", grosses, step=4)
    stats = [R.cell_stat(c, cal, 2015) for c in cells]
    assert all(s is not None for s in stats)
    costs_x = [s.sign * s.cell.gross - s.cell.cost for s in stats]
    t = np.array([s.t for s in stats])
    b = 1.0 - (len(t) - 2) / float(np.sum(t**2))
    b_got, w = R.clock_weights(stats, n)
    assert b_got == pytest.approx(b)
    assert stats[1].sign == -1
    assert not stats[3].halves_agree
    assert w[3] == 0.0
    u = np.array([b * s.m / s.se**2 if (b * s.m > 0 and s.halves_agree) else 0.0 for s in stats])
    nz = u != 0
    ratio = np.array(w)[nz] / u[nz]
    assert np.allclose(ratio, ratio[0])  # proportional to the shrunk mean / se^2
    book = sum(wk * x for wk, x in zip(w, costs_x, strict=True))
    assert float(np.std(book, ddof=1)) == pytest.approx(1.0)  # one unit of training risk
    # a clock whose shrinkage is complete holds nothing
    flat = _cells(cal, "ppi", [rng.standard_normal(n) * 0.01 for _ in range(4)], step=4)
    fs = [R.cell_stat(c, cal, 2015) for c in flat]
    b0, w0 = R.clock_weights(fs, n)
    if b0 == 0.0:
        assert not any(w0)


def test_one_cell_per_clock_reduces_to_the_frozen_sizing() -> None:
    """With one weighted cell per clock the weights equal the frozen size_year (r / sd)."""
    cal = _cal()
    rng = np.random.default_rng(11)
    n = 255
    # two losing cells per clock: tiny gross, cost 0.5, so their directional net is negative
    lose = [0.01 * rng.standard_normal(n) for _ in range(2)]
    costs = [0.0, 0.5, 0.5]
    a = _cells(cal, "month_end", [1.0 + 0.8 * rng.standard_normal(n), *lose], step=5, costs=costs)
    b = _cells(cal, "coupon15", [2.0 + 3.0 * rng.standard_normal(n), *lose], step=5, costs=costs)
    year = 2014
    held, fits = R.select_year_eb([*a, *b], cal, year)
    assert sorted(h.cell.clock for h in held) == ["coupon15", "month_end"]
    assert all(h.test.any() for h in held)
    assert all(len(f.held) == 1 for f in fits)
    frozen = F.size_year([replace(h, weight=math.nan) for h in held])
    for h, fz in zip(held, frozen, strict=True):
        assert h.weight == pytest.approx(fz.weight)
    assert max(h.weight * h.conc for h in held) == pytest.approx(1.0)


def test_walk_forward_trains_on_earlier_years_only() -> None:
    """Training for year Y uses only events that exited before Y; poisoning later ones is inert."""
    cal = _cal()
    rng = np.random.default_rng(5)
    n = 240
    grosses = [1.5 + rng.standard_normal(n) for _ in range(4)]
    cells = _cells(cal, "nfp", grosses, step=5)
    year = 2013
    held, _ = R.select_year_eb(cells, cal, year)
    exit_year = cal.year[np.clip(cells[0].sp.b, 0, cal.n - 1)]
    late = exit_year >= year
    poisoned = [replace(c, gross=np.where(late, -80.0, c.gross)) for c in cells]
    held_p, _ = R.select_year_eb(poisoned, cal, year)
    assert len(held) == 4
    assert all(h.test.any() for h in held)
    assert [h.weight for h in held] == pytest.approx([h.weight for h in held_p])
    assert [h.sign for h in held] == [h.sign for h in held_p]
    for h in held:
        assert h.n_train == int((h.cell.valid & ~late).sum())
        entry_year = cal.year[np.clip(h.cell.sp.a, 0, cal.n - 1)]
        assert (h.test == (h.cell.valid & (entry_year == year))).all()


def test_refuses_years_after_2024_before_any_read() -> None:
    """A test year after 2024 is refused before anything is read; the default ends 2024-12-31."""
    F.LOADED.clear()
    with pytest.raises(ValueError, match="sealed"):
        R.make_config((2024, 2025))
    with pytest.raises(ValueError, match="sealed"):
        R.main(["--test-years", "2025-2026"])
    assert not F.LOADED
    cfg = R.make_config()
    assert cfg.test_years == tuple(range(2013, 2025))
    assert cfg.data_end == date(2024, 12, 31)
    assert not cfg.post_pass
    with pytest.raises(F.SealError):
        F.guard("x", [date(2025, 1, 2)], date(2024, 12, 31))


def test_written_results_and_trials() -> None:
    """Results stay inside the seal; trials carry the agreed ids and finite values only."""
    res_path, tr_path = HERE / "results.json", HERE / "trials.jsonl"
    if not (res_path.exists() and tr_path.exists()):
        pytest.skip("results not written yet")
    res = json.loads(res_path.read_text())
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["data"]["last_session"] <= "2024-12-31"
    assert res["data"]["cells_defined"] == 972
    wf = {p: res["periods"][p]["CLOCKWF-1"]["sharpe"] for p in R.PERIODS}
    assert wf == R.WF_EXPECTED
    rows = [json.loads(x) for x in tr_path.read_text().splitlines()]
    assert rows
    assert {r["candidate_id"] for r in rows} == {"CLOCKEB-1/H1/b49a"}
    assert {r["run_id"] for r in rows} == {"claude-r0-20261210"}
    assert {r["sample"] for r in rows} == {"development", "validation"}
    assert {r["status"] for r in rows} == {"ok"}
    assert all(math.isfinite(r["value"]) for r in rows)
