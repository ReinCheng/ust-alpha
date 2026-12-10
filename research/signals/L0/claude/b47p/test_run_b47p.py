"""Known-answer tests of screen P of L0 batch 47 (``run_b47p.py``: CLOCKVOL-1 and CLOCKENS-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b47p -q``. Synthetic data only, except the
last test, which reads the written ``results.json`` and ``trials.jsonl``. The tests fix: the frozen
machine is imported only at its frozen hash; the event volatility uses only daily changes that end
at or before the entry; the vol reference uses only training events and the multiplier is capped;
costs are charged at the scaled size; ensemble members walk forward on earlier years only and the
2.5 / automatic member is the frozen selection; the ensemble nets before cost; any test year after
2024 is refused and no input is read past 2024-12-31.
"""

import importlib.util
import inspect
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

HERE = Path(__file__).resolve().parent


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


P = _load(HERE / "run_b47p.py", "run_b47p_test")
F = P.F
SLOTS = F.Slots((510, 600, 780, 840))


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _cal() -> Any:
    return F.make_calendar(_weekdays(date(2010, 1, 4), date(2014, 12, 31)))


def _bases(n: int, seed: int = 7, drift: float = 0.0) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    out: dict[str, Any] = {}
    for i, b in enumerate(F.BASES):
        mu = drift if b == "ZN" else 0.0
        out[b] = F.make_base(
            b,
            r=rng.normal(mu, 1.0 + 0.2 * i, n),
            has_mark=np.ones(n, dtype=bool),
            side=np.full(n, 0.05),
            roll_unit=np.zeros(n),
            into=np.zeros((n, 1), dtype=np.int64),
            after=np.zeros((n, 1), dtype=np.int64),
            pre=rng.normal(mu / 2, 0.5, (len(SLOTS.minutes), n)),
            post=rng.normal(mu / 2, 0.5, (len(SLOTS.minutes), n)),
        )
    return out


def _clocks(cal: Any) -> dict[str, Any]:
    d1 = np.arange(10, cal.n - 5, 5, dtype=np.int64)
    d2 = np.arange(12, cal.n - 5, 7, dtype=np.int64)
    return {
        "month_end": F.Clock(name="month_end", d=d1, slot=np.full(len(d1), -1, dtype=np.int64)),
        "nfp": F.Clock(name="nfp", d=d2, slot=np.full(len(d2), SLOTS.index[510], dtype=np.int64)),
    }


# ------------------------------------------------------------------ frozen machine and seal


def test_frozen_machine_loaded_only_at_its_hash(tmp_path: Path) -> None:
    """The frozen file is checked against the batch's hash; a changed copy is refused."""
    assert P.FROZEN_SHA256.startswith("8a0b623d")
    copy = tmp_path / "clockwf1_frozen.py"
    copy.write_bytes(P.FROZEN_PATH.read_bytes() + b"\n# edited\n")
    with pytest.raises(ValueError, match="not the frozen"):
        P.load_frozen(copy)


def test_years_after_2024_refused_and_no_post_pass_flag() -> None:
    """Default 2013-2024 read through 2024-12-31; 2025 or later refused before any read."""
    cfg = P.make_config()
    assert cfg.test_years == tuple(range(2013, 2025))
    assert cfg.data_end == date(2024, 12, 31)
    assert not cfg.post_pass
    for years in ([2025], [2024, 2025], [2026]):
        with pytest.raises(ValueError, match="sealed"):
            P.make_config(years)
    assert "post_pass" not in inspect.signature(P.make_config).parameters
    with pytest.raises(SystemExit):
        P.main(["--post-pass-read"])


def test_guard_refuses_a_2025_row() -> None:
    """The frozen guard raises on any row dated 2025-01-01 or later."""
    end = date(2024, 12, 31)
    F.guard("b47p_test_ok", [date(2024, 12, 31)], end)
    with pytest.raises(F.SealError):
        F.guard("b47p_test_late", [date(2024, 6, 3), date(2025, 1, 1)], end)


# ------------------------------------------------------------------ CLOCKVOL-1


def test_vol_uses_only_changes_known_before_entry() -> None:
    """v_t ends at the last mark at or before entry; later changes do not move it."""
    cal = _cal()
    bases = _bases(cal.n)
    clock = _clocks(cal)["nfp"]
    rng = np.random.default_rng(1)
    for w in F.WINDOWS:
        sp = F.spans(clock, w, cal.n, SLOTS)
        anchor = P.vol_anchor(sp)
        assert (anchor * F.DAY + F.MARK_MIN <= sp.entry_t).all()  # change known at entry
        for inst in ("ZN", "ZT/ZF", "PACK"):
            v0 = P.event_vol(sp, P.trailing_vol(P.instrument_change(bases, inst)))
            j = len(sp.d) // 2
            e = int(anchor[j])
            later = {
                b: replace(bs, r=np.r_[bs.r[: e + 1], rng.normal(0, 50, cal.n - e - 1)])
                for b, bs in bases.items()
            }
            v1 = P.event_vol(sp, P.trailing_vol(P.instrument_change(later, inst)))
            assert v1[j] == pytest.approx(v0[j])
            assert np.allclose(v1[: j + 1], v0[: j + 1], equal_nan=True)
    # the change ending at the mark of the event session is after a W3 entry: not used
    w3 = F.spans(clock, "W3", cal.n, SLOTS)
    assert (P.vol_anchor(w3) == w3.d - 1).all()


def test_trailing_vol_window_and_minimum() -> None:
    """63-session sd (ddof 1) of the defined values; NaN under 42 defined values."""
    x = np.arange(100, dtype=float)
    v = P.trailing_vol(x)
    assert math.isnan(v[40])
    assert v[62] == pytest.approx(np.std(x[:63], ddof=1))
    assert v[99] == pytest.approx(np.std(x[37:100], ddof=1))
    y = x.copy()
    y[50:80] = np.nan
    assert math.isnan(P.trailing_vol(y)[85])  # 63-window 23..85 holds 27 + 6 = 33 < 42


def test_vol_multiplier_reference_from_training_only_and_capped() -> None:
    """v_ref = median of training v_t; m = min(v_ref / v_t, 2); undefined -> 1."""
    v = np.array([1.0, 2.0, 4.0, 0.5, np.nan, 8.0])
    train = np.array([True, True, True, False, False, False])
    m = P.vol_multiplier(v, train)
    assert np.allclose(m, [2.0, 1.0, 0.5, 2.0, 1.0, 0.25])
    v2 = v.copy()
    v2[3:] = [100.0, 3.0, 0.01]  # non-training events cannot move the reference
    m2 = P.vol_multiplier(v2, train)
    assert np.allclose(m2[:3], m[:3])
    assert m2.max() <= P.VOL_CAP
    assert np.allclose(P.vol_multiplier(v, np.zeros(6, dtype=bool)), 1.0)


def _held(cal: Any, bases: dict[str, Any], year: int, lag: Any = "auto") -> list[Any]:
    cells = F.build_cells(_clocks(cal), bases, cal.n, SLOTS)
    return F.select_year(cells, cal, year, lag)


def test_costs_at_scaled_size() -> None:
    """Doubling every event's multiplier doubles the gross and the netted cost."""
    cal = _cal()
    bases = _bases(cal.n, drift=0.4)
    held = {2014: _held(cal, bases, 2014)}
    assert held[2014], "synthetic data must hold at least one cell"
    ones = {(2014, h.cell.key): np.ones(len(h.test)) for h in held[2014]}
    twos = {k: 2.0 * v for k, v in ones.items()}
    base_list = [bases[b] for b in F.BASES]
    g0, c0 = F.ledger(base_list, F.book_legs(held[2014]), cal.n, SLOTS)
    g1, c1 = F.ledger(base_list, P.scaled_legs(held, ones), cal.n, SLOTS)
    g2, c2 = F.ledger(base_list, P.scaled_legs(held, twos), cal.n, SLOTS)
    assert np.allclose(g1, g0)
    assert np.allclose(c1, c0)  # unit multipliers reproduce the frozen book
    assert np.allclose(g2, 2 * g1)
    assert np.allclose(c2, 2 * c1)
    assert c1.sum() > 0


# ------------------------------------------------------------------ CLOCKENS-1


def test_member_at_auto_lag_and_2_5_is_the_frozen_selection() -> None:
    """select_year_t(auto, 2.5) equals the frozen select_year (cells, signs, weights)."""
    cal = _cal()
    bases = _bases(cal.n, drift=0.4)
    cells = F.build_cells(_clocks(cal), bases, cal.n, SLOTS)
    for y in (2013, 2014):
        a = F.select_year(cells, cal, y, "auto")
        b = P.select_year_t(cells, cal, y, "auto", 2.5)
        assert [(h.cell.key, h.sign, h.weight) for h in a] == [
            (h.cell.key, h.sign, h.weight) for h in b
        ]
        assert a


def test_members_walk_forward_past_only() -> None:
    """Every member's choice for year Y ignores events that end in Y or later."""
    cal = _cal()
    bases = _bases(cal.n, drift=0.4)
    cells = F.build_cells(_clocks(cal), bases, cal.n, SLOTS)
    rng = np.random.default_rng(3)
    year = 2013
    noisy = []
    for c in cells:
        late = cal.year[np.clip(c.sp.b, 0, cal.n - 1)] >= year
        g = np.where(late, rng.normal(0, 20, len(c.gross)), c.gross)
        k = np.where(late, rng.uniform(0, 5, len(c.cost)), c.cost)
        noisy.append(replace(c, gross=g, cost=k))
    held_any = 0
    for lag in P.ENS_LAGS:
        for t in P.ENS_T:
            a = P.select_year_t(cells, cal, year, lag, t)
            b = P.select_year_t(noisy, cal, year, lag, t)
            assert [(h.cell.key, h.sign, h.t, h.weight) for h in a] == [
                (h.cell.key, h.sign, h.t, h.weight) for h in b
            ]
            held_any += len(a)
    assert held_any > 0


def test_ensemble_nets_before_cost() -> None:
    """Two identical members at 1/2 = one member; opposite members net to zero cost."""
    cal = _cal()
    bases = _bases(cal.n, drift=0.4)
    held = {2014: _held(cal, bases, 2014)}
    flipped = {2014: [replace(h, sign=-h.sign) for h in held[2014]]}
    base_list = [bases[b] for b in F.BASES]
    g1, c1 = F.ledger(base_list, P.scaled_legs(held), cal.n, SLOTS)
    same = P.concat_legs([P.scaled_legs(held, scale=0.5), P.scaled_legs(held, scale=0.5)])
    g2, c2 = F.ledger(base_list, same, cal.n, SLOTS)
    assert np.allclose(g2, g1)
    assert np.allclose(c2, c1)
    opp = P.concat_legs([P.scaled_legs(held, scale=0.5), P.scaled_legs(flipped, scale=0.5)])
    g3, c3 = F.ledger(base_list, opp, cal.n, SLOTS)
    assert np.allclose(g3, 0.0)
    assert np.allclose(c3, 0.0)


def test_ensemble_has_21_members() -> None:
    """7 lags x 3 thresholds, as the card lists."""
    names = {P.member_name(lag, t) for lag in P.ENS_LAGS for t in P.ENS_T}
    assert len(names) == 21
    assert set(P.ENS_LAGS) == {0, 2, 4, "auto", 6, 8, 10}
    assert P.ENS_T == (2.0, 2.5, 3.0)


# ------------------------------------------------------------------ written outputs


def test_written_results_stay_before_the_seal() -> None:
    """results.json: inputs cut at 2024-12-31, test years <= 2024; trials rows well formed."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["config"]["post_pass_read"] is False
    assert max(res["config"]["test_years"]) <= 2024
    assert res["frozen_machine"]["sha256"] == P.FROZEN_SHA256
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert {r["candidate_id"] for r in rows} == set(P.TRIAL_IDS.values())
    assert {r["sample"] for r in rows} == {"development", "validation"}
    for r in rows:
        assert r["run_id"] == "claude-r0-20261210"
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
