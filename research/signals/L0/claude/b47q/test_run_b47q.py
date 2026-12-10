"""Known-answer tests of screen Q of L0 batch 47 (``run_b47q.py``: CLOCKVOL-1, CLOCKENS-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b47q -q``. Synthetic data only, except the
last tests, which read the written ``results.json`` / ``trials.jsonl``. They fix: the frozen
machine is checked by hash; the per-event leg builder equals the frozen one at unit size; the
volatility factor uses only changes known at entry and a v_ref from training events only, capped at
2x; every ensemble machine selects from earlier years only; the 1/21 scale; and the seal (a test
year after 2024 is refused before anything is read; written outputs stay before 2025).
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

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b47q.py"
    spec = importlib.util.spec_from_file_location("run_b47q_q", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


Q = _load()
F = Q.F
SLOTS = F.Slots((510, 600, 780, 840))


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _cal() -> object:
    return F.make_calendar(_weekdays(date(2010, 1, 4), date(2014, 12, 31)))


def _base(name: str, r: np.ndarray, has: np.ndarray | None = None) -> object:
    n = len(r)
    return F.make_base(
        name,
        r=r,
        has_mark=np.ones(n, dtype=bool) if has is None else has,
        side=np.zeros(n),
        roll_unit=np.zeros(n),
        into=np.zeros((n, 1), dtype=np.int64),
        after=np.zeros((n, 1), dtype=np.int64),
        pre=np.zeros((len(SLOTS.minutes), n)),
        post=np.zeros((len(SLOTS.minutes), n)),
    )


def _cell(cal: object, gross: np.ndarray, d: np.ndarray, window: str = "W4") -> object:
    sp = F.spans(F.Clock(name="month_end", d=d, slot=np.full(len(d), -1)), window, cal.n, SLOTS)
    return F.Cell(
        clock="month_end",
        window=window,
        instrument="ZN",
        sp=sp,
        gross=gross,
        cost=np.full(len(d), 0.1),
        valid=sp.ok.copy(),
    )


def test_frozen_machine_is_hash_checked(tmp_path: Path) -> None:
    """The frozen script loads only with the pre-registered sha256."""
    assert Q.file_sha256(Q.FROZEN_PATH) == Q.FROZEN_SHA256
    assert Q.FROZEN_SHA256.startswith("8a0b623d")
    fake = tmp_path / "clockwf1_frozen.py"
    fake.write_bytes(Q.FROZEN_PATH.read_bytes() + b"\n# edited\n")
    with pytest.raises(Q.FrozenMismatchError):
        Q.load_frozen(fake)


def test_unit_legs_equal_the_frozen_builder_and_scale() -> None:
    """At multiplier 1 the per-event leg builder is the frozen one; ``scale`` multiplies sizes."""
    cal = _cal()
    d = np.arange(5, cal.n - 3, 5, dtype=np.int64)
    cell = _cell(cal, np.ones(len(d)), d)
    pair = F.Cell(**{**{k: getattr(cell, k) for k in F.Cell.__slots__}, "instrument": "ZT/ZF"})
    held = [
        F.Held(cell=c, year=2013, sign=s, t=3.0, n_train=40, sd=1.0, conc=1, weight=w, test=c.valid)
        for c, s, w in ((cell, 1, 0.4), (pair, -1, 0.7))
    ]
    ref = F.book_legs(held)
    got = Q.legs_of([Q.unit(h) for h in held])
    for k in ("base", "kind", "a", "b", "d", "slot", "size"):
        assert np.array_equal(getattr(ref, k), getattr(got, k))
    third = Q.legs_of([Q.unit(h) for h in held], scale=1 / 21)
    assert np.allclose(third.size, ref.size / 21)
    mult = np.linspace(0.5, 2.0, len(d))
    scaled = Q.legs_of([Q.Sized(held=held[0], mult=mult)])
    assert np.allclose(scaled.size, 0.4 * mult[held[0].test])


def test_trailing_sd_skips_missing_marks_and_needs_42() -> None:
    """Trailing sd of the valid changes of the last 63 sessions; undefined under 42 valid ones."""
    rng = np.random.default_rng(3)
    x = rng.standard_normal(200)
    x[[100, 110, 150]] = np.nan
    sd = Q.trailing_sd(x)
    for i in (80, 120, 160, 199):
        w = x[i - 62 : i + 1]
        assert sd[i] == pytest.approx(float(np.nanstd(w, ddof=1)))
    assert np.isnan(sd[40])  # 41 values
    assert np.isfinite(sd[41])
    y = x.copy()
    y[60:100] = np.nan
    assert np.isnan(Q.trailing_sd(y)[110])  # only 23 valid of 63


def test_instrument_changes_pairs_and_missing_marks() -> None:
    """Pair change = 0.5 leg1 - 0.5 leg2; a session without a mark on any leg is NaN."""
    n = 30
    r1, r2 = np.arange(n, dtype=float), np.full(n, 2.0)
    has2 = np.ones(n, dtype=bool)
    has2[5] = False
    bases = {"ZT": _base("ZT", r1), "ZF": _base("ZF", r2, has2)}
    out = Q.instrument_changes(bases, "ZT/ZF", n)
    assert out[3] == pytest.approx(0.5 * 3 - 0.5 * 2)
    assert np.isnan(out[5])
    assert np.array_equal(Q.instrument_changes(bases, "ZT", n), r1)


@pytest.mark.parametrize("window", ["W1", "W2", "W3", "W4"])
def test_vol_uses_only_changes_known_at_entry(window: str) -> None:
    """v_t is unchanged by any change after the entry (W3: from the event session on)."""
    cal = _cal()
    rng = np.random.default_rng(7)
    d = np.arange(100, cal.n - 3, 9, dtype=np.int64)
    timed = window in {"W2", "W3"}
    slot = np.full(len(d), SLOTS.index[510] if timed else -1, dtype=np.int64)
    sp = F.spans(F.Clock(name="x", d=d, slot=slot), window, cal.n, SLOTS)
    r = rng.standard_normal(cal.n)
    known = Q.known_session(sp)
    entry_session = sp.entry_t // F.DAY
    if window == "W3":
        assert (known == d - 1).all()
        assert (entry_session == d).all()
    else:
        assert (known == sp.a).all()
        assert (entry_session == sp.a).all()
    base_vol = Q.event_vol(sp, Q.trailing_sd(r))
    for j in range(0, len(d), 5):
        k = int(known[j])
        poisoned = r.copy()
        poisoned[k + 1 :] = 1e6  # everything after the last change known at entry
        assert Q.event_vol(sp, Q.trailing_sd(poisoned))[j] == pytest.approx(base_vol[j])
        touched = r.copy()
        touched[k] = 50.0  # the last known change is inside the window
        assert Q.event_vol(sp, Q.trailing_sd(touched))[j] != pytest.approx(base_vol[j])


def test_vol_factor_reference_from_training_only_and_cap() -> None:
    """v_ref = median v_t of training events; test events' v_t never move it; cap 2x; 1 if NaN."""
    vt = np.array([1.0, 2.0, 3.0, 4.0, 5.0, 0.5, 9.0, np.nan])
    train = np.array([True, True, True, True, True, False, False, False])
    fac, v_ref, undef = Q.vol_factor(vt, train)
    assert v_ref == pytest.approx(3.0)
    assert fac[0] == pytest.approx(2.0)  # 3 / 1 = 3, capped at 2
    assert fac[2] == pytest.approx(1.0)
    assert fac[5] == pytest.approx(2.0)  # 3 / 0.5 = 6, capped
    assert fac[6] == pytest.approx(3.0 / 9.0)  # no floor
    assert fac[7] == 1.0
    assert undef[7]
    vt2 = vt.copy()
    vt2[~train] = 100.0
    assert Q.vol_factor(vt2, train)[1] == pytest.approx(v_ref)
    f3, r3, u3 = Q.vol_factor(np.array([1.0, 2.0]), np.array([False, False]))
    assert math.isnan(r3)
    assert (f3 == 1.0).all()
    assert u3.all()


def test_vol_training_mask_is_the_selection_training_set() -> None:
    """The v_ref events are the frozen selection's training events (exit before 1 January Y)."""
    cal = _cal()
    d = np.arange(5, cal.n - 3, 5, dtype=np.int64)
    cell = _cell(cal, np.ones(len(d)), d)
    m = Q.training_mask(cell, cal, 2013)
    exit_year = cal.year[np.clip(cell.sp.b, 0, cal.n - 1)]
    assert np.array_equal(m, cell.valid & (exit_year < 2013))
    assert (cal.year[cell.sp.b[m]] < 2013).all()


def test_every_ensemble_machine_selects_from_earlier_years_only() -> None:
    """All 21 machines pick the same cell, sign and weight when later events are poisoned."""
    cal = _cal()
    rng = np.random.default_rng(0)
    d = np.arange(5, cal.n - 3, 5, dtype=np.int64)
    gross = 2.0 + 0.5 * rng.standard_normal(len(d))
    cell = _cell(cal, gross, d)
    exit_year = cal.year[np.clip(cell.sp.b, 0, cal.n - 1)]
    bad = gross.copy()
    bad[exit_year >= 2013] = -50.0
    poisoned = F.Cell(**{**{k: getattr(cell, k) for k in F.Cell.__slots__}, "gross": bad})
    inp = SimpleNamespace(cal=cal, footprints=())
    keys = []
    for lag in Q.ENS_LAGS:
        for t in Q.ENS_T:
            a = Q.select_all([cell], inp, [2013], lag, t)[2013]
            b = Q.select_all([poisoned], inp, [2013], lag, t)[2013]
            assert [(h.sign, h.t, h.weight) for h in a] == [(h.sign, h.t, h.weight) for h in b]
            assert all(h.sign == 1 for h in a)
            keys.append(Q.machine_label(lag, t))
    assert len(set(keys)) == 21
    assert F.T_MIN == 2.5  # restored after every machine


def test_t_threshold_changes_eligibility_and_restores() -> None:
    """The threshold is the only change; it is restored even after an error."""
    cal = _cal()
    rng = np.random.default_rng(1)
    d = np.arange(5, cal.n - 3, 5, dtype=np.int64)
    cell = _cell(cal, 0.4 + rng.standard_normal(len(d)), d)
    inp = SimpleNamespace(cal=cal, footprints=())
    m = Q.training_mask(cell, cal, 2013)
    _, t, _, agree = F.train_screen(cell.gross[m], cell.cost[m], "auto")
    assert agree
    assert t > 0
    held_lo = Q.select_all([cell], inp, [2013], "auto", t - 0.01)[2013]
    held_hi = Q.select_all([cell], inp, [2013], "auto", t + 0.01)[2013]
    assert len(held_lo) == 1
    assert len(held_hi) == 0
    seen: list[float] = []

    def fail() -> None:
        with Q.t_threshold(9.0):
            seen.append(F.T_MIN)
            raise RuntimeError

    with pytest.raises(RuntimeError):
        fail()
    assert seen == [9.0]
    assert F.T_MIN == 2.5


def test_refuses_years_after_2024_before_reading() -> None:
    """A test year after 2024 is refused by the frozen config before any input is read."""
    before = dict(F.LOADED)
    with pytest.raises(ValueError, match="sealed"):
        Q.main(["--test-years", "2024-2025"])
    with pytest.raises(ValueError, match="sealed"):
        Q.run((2025,))
    assert dict(F.LOADED) == before
    cfg = F.make_config(None, post_pass=False)
    assert cfg.test_years == Q.TEST_YEARS
    assert cfg.data_end == date(2024, 12, 31)
    with pytest.raises(F.SealError):
        F.guard("x", [date(2025, 1, 2)], date(2024, 12, 31))


def test_written_results_stay_before_the_seal() -> None:
    """results.json: every input before 2025; no absolute path; CLOCKWF-1 reproduced."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results not written yet")
    text = path.read_text()
    res = json.loads(text)
    assert res["seal"]["last_readable"] == "2024-12-31"
    assert max(res["seal"]["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["data"]["last_session"] <= "2024-12-31"
    assert res["config"]["test_years"] == list(Q.TEST_YEARS)
    assert res["data"]["cells_defined"] == 972
    wf = res["cards"]["CLOCKWF-1"]["full"]
    for p, ref in Q.WF_RECORD.items():
        assert wf[p]["sharpe"] == pytest.approx(ref, abs=Q.REPRO_TOL)
    assert res["cards"]["CLOCKENS-1"]["machines"]["lag=auto,t=2.5"]["2019-2024"]["sharpe"] == (
        pytest.approx(wf["2019-2024"]["sharpe"])
    )
    for name in ("results.json", "REPORT.md", "trials.jsonl"):
        p = HERE / name
        if p.exists():
            assert "/" + "Users/" not in p.read_text()
    assert "/" + "Users/" not in text


def test_trials_rows() -> None:
    """trials.jsonl: the two ids, both samples, the run id, status ok, finite values only."""
    path = HERE / "trials.jsonl"
    if not path.exists():
        pytest.skip("trials not written yet")
    rows = [json.loads(x) for x in path.read_text().splitlines() if x.strip()]
    assert {r["candidate_id"] for r in rows} == set(Q.IDS.values())
    assert {r["sample"] for r in rows} == {"development", "validation"}
    assert {r["run_id"] for r in rows} == {"claude-r1-20261210"}
    assert {r["status"] for r in rows} == {"ok"}
    assert all(math.isfinite(r["value"]) for r in rows)
