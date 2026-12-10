"""Tests of the INTRAGP-1 build B (``run_b53b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b53b -q``. Synthetic data, except the
``localdata`` tests. The tests fix: every INTRA-1 block A-E input at a decision is unchanged when
every bar after the decision is overwritten with noise; the target starts at the fill (minute
t+1) and ignores bars up to the decision; the same-slot scaling uses earlier sessions only; the
sign-ensemble's known answer; the annual folds train only on labels that exit before the forecast
year; nothing dated 2025-01-01 or later is loaded or written; INTRA-1's reported 2016-2018 ZN IC of
M2 (300 iterations) is reproduced within 0.002.
"""

import importlib.util
import json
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
    path = HERE / "run_b53b.py"
    spec = importlib.util.spec_from_file_location("run_b53b_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
CX = R.CX
WIDTH = CX.LAST_MINUTE - CX.FIRST_MINUTE + 1
N_SESSIONS = 70


def _sessions(n: int) -> tuple[date, ...]:
    out: list[date] = []
    day = date(2015, 1, 5)
    while len(out) < n:
        if day.weekday() < 5:
            out.append(day)
        day += timedelta(days=1)
    return tuple(out)


def _tape(
    rng: np.random.Generator, sessions: tuple[date, ...], level: float, *, state: bool
) -> Any:
    n = len(sessions)
    steps = rng.normal(0.0, level * 2e-4, size=(n, WIDTH))
    prices = level + np.cumsum(steps, axis=1) + rng.normal(0.0, level * 1e-3, size=(n, 1))
    prior = np.r_[np.nan, prices[:-1, CX.MARK - CX.FIRST_MINUTE]]
    st = None
    if state:
        st = CX.StateTape(
            highs=prices + np.abs(rng.normal(0, level * 1e-4, size=prices.shape)),
            lows=prices - np.abs(rng.normal(0, level * 1e-4, size=prices.shape)),
            volume=rng.integers(1, 500, size=prices.shape).astype(float),
            overnight_high=prices[:, 0] + level * 1e-3,
            overnight_low=prices[:, 0] - level * 1e-3,
        )
    return CX.MinuteTape(
        sessions=sessions,
        prices=prices,
        rolled=np.zeros(n, dtype=bool),
        last_close=np.full(n, CX.LAST_MINUTE, dtype=np.int64),
        coverage_count=np.full(n, 400, dtype=np.int64),
        prior_mark=prior,
        state=st,
    )


LEVELS = {"ZN": 125.0, "ZT": 105.0, "ZF": 115.0, "ZB": 150.0, "ES": 2000.0, "NQ": 4000.0}
LEVELS |= {"CL": 60.0, "GC": 1200.0, "6E": 1.1, "6J": 0.009}


def _world(seed: int = 7) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    sessions = _sessions(N_SESSIONS)
    return {
        r: _tape(rng, sessions, LEVELS[r], state=r in CX.TRADED_ROOTS)
        for r in (*CX.TREASURIES, *CX.CROSS_ASSETS)
    }


def _calendar(sessions: tuple[date, ...]) -> Any:
    return CX.Calendar(
        minutes={
            "bls": {sessions[3]: (510.0,), sessions[64]: (510.0,)},
            "auction": {sessions[64]: (780.0,)},
            "fomc": {sessions[10]: (840.0,)},
            "fedop": {sessions[64]: (660.0,)},
        },
        refund_weeks=frozenset({sessions[0]}),
    )


def _panel(tapes: dict[str, Any]) -> Any:
    zn = tapes["ZN"]
    grid = CX.Grid(
        root="ZN",
        dates=zn.sessions,
        all_dates=zn.sessions,
        status=pd.Series("kept", index=pd.Index(zn.sessions)),
        times=CX._local_times(zn.sessions, CX.DECISIONS),
        prices=zn.prices,
    )
    with R.codex_window(date(2024, 12, 31)):
        return CX.build_panels(tapes, grid, _calendar(zn.sessions))[R.H]


def _corrupt(tapes: dict[str, Any], day: int, minute: int, seed: int = 99) -> dict[str, Any]:
    """Overwrite every bar closing after ``minute`` on session ``day`` and all later sessions."""
    rng = np.random.default_rng(seed)
    out = {}
    cut = minute - CX.FIRST_MINUTE + 1
    for root, t in tapes.items():

        def noisy(a: np.ndarray, lvl: float = LEVELS[root]) -> np.ndarray:
            b = a.copy()
            b[day, cut:] = lvl * (1 + rng.normal(0, 0.01, size=b[day, cut:].shape))
            b[day + 1 :] = lvl * (1 + rng.normal(0, 0.01, size=b[day + 1 :].shape))
            return b

        st = t.state
        if st is not None:
            oh, ol = st.overnight_high.copy(), st.overnight_low.copy()
            oh[day + 1 :] += 1.0
            ol[day + 1 :] -= 1.0
            vol = st.volume.copy()
            vol[day, cut:] = 1e6
            vol[day + 1 :] = 1e6
            st = CX.StateTape(
                highs=noisy(st.highs),
                lows=noisy(st.lows),
                volume=vol,
                overnight_high=oh,
                overnight_low=ol,
            )
        prior = t.prior_mark.copy()
        prior[day + 1 :] = LEVELS[root] * 1.5
        out[root] = CX.MinuteTape(
            sessions=t.sessions,
            prices=noisy(t.prices),
            rolled=t.rolled,
            last_close=t.last_close,
            coverage_count=t.coverage_count,
            prior_mark=prior,
            state=st,
        )
    return out


@pytest.mark.parametrize("slot", [0, 1, 13, 40, 71])
def test_every_feature_uses_only_bars_up_to_the_decision(slot: int) -> None:
    """Corrupting every bar after t leaves all inputs at and before t unchanged."""
    tapes = _world()
    day = 64
    base = _panel(tapes)
    bad = _panel(_corrupt(tapes, day, int(CX.DECISIONS[slot])))
    row = day * CX.N_SLOTS + slot
    for frame in ("raw", "filled"):
        a = getattr(base, frame).to_numpy(dtype=float)[: row + 1]
        b = getattr(bad, frame).to_numpy(dtype=float)[: row + 1]
        np.testing.assert_array_equal(a, b)
    # the corruption is real: the next decision's inputs and this decision's target change
    later = base.raw.to_numpy(dtype=float)[row + 1 :] if slot < CX.N_SLOTS - 1 else None
    if later is not None:
        assert not np.allclose(later, bad.raw.to_numpy(dtype=float)[row + 1 :], equal_nan=True)
    assert base.target_bp.reshape(-1)[row] != bad.target_bp.reshape(-1)[row]
    assert base.raw.shape[1] == bad.raw.shape[1] > 60


def test_target_starts_after_the_fill() -> None:
    """The target runs from the close of minute t+1 to t+31; bars up to t do not enter."""
    rng = np.random.default_rng(3)
    prices = 125 + np.cumsum(rng.normal(0, 0.01, size=(3, WIDTH)), axis=1)
    base = R.leg_return(prices, "ZN")
    slot = 20
    t = int(CX.SLOT_COLS[slot])
    moved = prices.copy()
    moved[1, : t + 1] += 0.5  # every bar up to and including the decision bar
    np.testing.assert_array_equal(R.leg_return(moved, "ZN")[1, slot], base[1, slot])
    fill = prices.copy()
    fill[1, t + 1] += 0.5  # the fill bar (close of minute t+1) is the entry
    assert R.leg_return(fill, "ZN")[1, slot] != base[1, slot]
    exit_ = prices.copy()
    exit_[1, t + 1 + R.H] += 0.5
    assert R.leg_return(exit_, "ZN")[1, slot] != base[1, slot]
    expected = (prices[1, t + 1 + R.H] / prices[1, t + 1] - 1) * 1e4 / CX.DURATIONS["ZN"]
    assert base[1, slot] == pytest.approx(expected)


def test_codex_target_equals_the_leg_return() -> None:
    """The Codex panel target equals this build's ZN leg return."""
    tapes = _world()
    panel = _panel(tapes)
    np.testing.assert_array_equal(panel.target_bp, R.leg_return(tapes["ZN"].prices, "ZN"))


def test_scaling_uses_earlier_sessions_only() -> None:
    """The same-slot sd uses the 60 previous sessions only."""
    rng = np.random.default_rng(5)
    x = rng.normal(size=(130, CX.N_SLOTS))
    sd = R.trailing_sd(x)
    assert np.isnan(sd[: R.SD_SESSIONS]).all()
    np.testing.assert_allclose(sd[100, 7], np.std(x[40:100, 7], ddof=1))
    y = x.copy()
    y[100:] *= 50.0
    np.testing.assert_array_equal(R.trailing_sd(y)[:101], sd[:101])


def test_sign_ensemble_known_answer() -> None:
    """Signs follow the training slopes; the map is the training OLS."""
    rng = np.random.default_rng(11)
    x = rng.normal(size=(20000, 4)).astype(np.float32)
    y = 0.3 * x[:, 0] - 0.3 * x[:, 1] + rng.normal(size=20000)
    model = R.fit_sign(x, y)
    assert model.signs[0] == 1.0
    assert model.signs[1] == -1.0
    s = model.score(x)
    np.testing.assert_allclose(s, x.astype(float) @ model.signs / 4)
    slope = np.polyfit(s, y, 1)
    assert model.c == pytest.approx(slope[0], rel=1e-9)
    assert model.a == pytest.approx(slope[1], abs=1e-9)


def test_seal_refused() -> None:
    """Any load ending on or after 2025-01-01 is refused."""
    with pytest.raises(ValueError, match="seal"), R.codex_window(date(2025, 1, 1)):
        pass
    with pytest.raises(ValueError, match="seal"):
        R.load_inputs(Path("unused"), date(2025, 1, 2), hygiene=True)
    assert date(2024, 12, 31) < R.SEAL
    assert max(R.OOS_YEARS) == 2024


def test_fixed_half_days() -> None:
    """The INTRA-1 fixed half-day list."""
    days = R.fixed_half_days(date(2016, 1, 1), date(2016, 12, 31))
    assert date(2016, 3, 25) in days  # Good Friday 2016
    assert date(2016, 11, 25) in days  # day after Thanksgiving
    assert {date(2016, 12, 24), date(2016, 12, 31)} <= days
    assert date(2016, 7, 3) not in days  # a Sunday


def _results() -> dict[str, Any]:
    path = HERE / "results.json"
    if not path.is_file():
        pytest.skip("results.json not written yet")
    return json.loads(path.read_text())


@pytest.mark.localdata
def test_results_respect_the_seal_and_folds() -> None:
    """Written results: seal, fold chronology, forecast file, no local paths."""
    res = _results()
    assert res["max_session_loaded"] < "2025-01-01"
    for fold in res["folds"]:
        assert fold["training_first"] >= "2010-06-07"
        assert fold["training_last"] < f"{fold['predicted_year']}-01-01"
        assert fold["label_ready_last_utc"] < fold["cutoff_utc"]
    forecast = R.REPO_ROOT / "runs" / "b53b" / R.FORECAST_FILE
    if forecast.is_file():
        assert R.sha256(forecast) == res["forecast_sha256"]
        frame = pd.read_parquet(forecast)
        assert frame["decision_utc"].max() < pd.Timestamp("2025-01-01", tz="UTC")
        assert frame["decision_utc"].min() >= pd.Timestamp("2014-01-01", tz="UTC")
    text = (HERE / "results.json").read_text() + (HERE / "trials.jsonl").read_text()
    for marker in ("Users", "tmp", "private"):
        assert "/" + marker not in text


@pytest.mark.localdata
def test_trials_are_valid() -> None:
    """Every trial row validates."""
    path = HERE / "trials.jsonl"
    if not path.is_file():
        pytest.skip("trials.jsonl not written yet")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert rows
    for row in rows:
        assert validate_trial(row) == []
        assert row["candidate_id"].startswith("INTRAGP-1/")
        assert row["cost_id"] == "desk-v1"


@pytest.mark.localdata
def test_intra1_m2_ic_reproduced() -> None:
    """INTRA-1 M2 300 pooled 2016-2018 ZN IC reproduced within 0.002."""
    if not (R.DEV_EXTRACT / "MANIFEST.json").is_file():
        pytest.skip("INTRA-1 development extract absent")
    rep = R.reproduce_intra1_m2()
    assert abs(rep["ic_2016_2018_zn_m2_300"] - R.REPRO_REPORTED_IC) <= R.REPRO_TOL
