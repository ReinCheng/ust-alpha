# ruff: noqa: D103
"""Known-answer tests of the L0 batch-42 screen D (TIPSEOM-1 and EOMSEAS-1).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b42d``. Synthetic data only, except the
output checks, which read the run's own ``results.json`` and ``trials.jsonl`` when present.
"""

import importlib.util
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b42d.py")
    spec = importlib.util.spec_from_file_location("l0b42d_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
HERE = Path(__file__).parent


def _weekdays(start: date, end: date) -> list[date]:
    out, day = [], start
    while day <= end:
        if day.weekday() < 5:
            out.append(day)
        day += timedelta(days=1)
    return out


def test_entry_is_three_sessions_before_month_end() -> None:
    sessions = _weekdays(date(2019, 1, 1), date(2019, 4, 30))
    events = M.month_end_events(sessions, date(2019, 1, 1), date(2019, 4, 1))
    assert [sessions[e.exit] for e in events] == [
        date(2019, 1, 31),
        date(2019, 2, 28),
        date(2019, 3, 29),
        date(2019, 4, 30),
    ]
    for e in events:
        assert e.exit - e.entry == M.LEAD
        assert sessions[e.entry] < sessions[e.exit]
        assert sessions[e.entry].month == sessions[e.exit].month
        # E is the last session of its month
        assert e.exit + 1 == len(sessions) or sessions[e.exit + 1].month != sessions[e.exit].month
    assert sessions[events[0].entry] == date(2019, 1, 28)


def test_beta_uses_only_pre_entry_data() -> None:
    rng = np.random.default_rng(7)
    n, entry = 400, 320
    x = rng.normal(0, 5, n)
    y = 0.7 * x + rng.normal(0, 0.5, n)
    win = M.beta_window(entry)
    assert win.stop == entry  # last change used is E-4's (index entry - 1)
    assert win.stop - win.start == M.BETA_SESSIONS
    (beta,), pairs = M.ols(y[win], x[win])
    assert pairs == M.BETA_SESSIONS
    assert beta == pytest.approx(0.7, abs=0.02)
    y2, x2 = y.copy(), x.copy()
    y2[entry:] = 1e6  # entry session (E-3) and later: must not matter
    x2[entry:] = -1e6
    (beta2,), _ = M.ols(y2[win], x2[win])
    assert beta2 == beta
    y3 = y.copy()
    y3[entry - 1] += 100.0  # E-4: must matter
    (beta3,), _ = M.ols(y3[win], x[win])
    assert beta3 != beta


def test_ols_known_answer_two_regressors() -> None:
    x = np.column_stack([np.arange(10.0), np.arange(10.0) ** 2])
    y = 1.0 + 2.0 * x[:, 0] - 0.5 * x[:, 1]
    coef, n = M.ols(y, x)
    assert n == 10
    assert coef == pytest.approx([2.0, -0.5])


def test_seal_rejects_2025() -> None:
    M.check_seal([date(2024, 12, 31)], "ok")
    with pytest.raises(M.SealError):
        M.check_seal([date(2024, 6, 1), date(2025, 1, 1)], "late")
    with pytest.raises(M.SealError):
        M.check_seal(pd.Series([pd.Timestamp("2025-01-01 15:00", tz="UTC")]), "late utc")
    assert date(2025, 1, 1) == M.SEAL
    assert date(2024, 12, 31) == M.LAST_DAY
    assert max(hi for _, hi in M.WINDOWS.values()) < M.SEAL


def test_reference_cpi_interpolates_three_month_lag() -> None:
    level = {M.month_key(date(2020, 1, 1)): 100.0, M.month_key(date(2020, 2, 1)): 103.0}
    # April 2020 uses January (m-3) and February (m-2); day 16 of 30 is 15/30 of the way
    assert M.reference_cpi(date(2020, 4, 1), level) == 100.0
    assert M.reference_cpi(date(2020, 4, 16), level) == pytest.approx(101.5)


def _lane(clean: list[float], rate_pct: float = 0.0) -> SimpleNamespace:
    n = len(clean)
    sessions = _weekdays(date(2020, 3, 2), date(2020, 3, 20))[:n]
    settle = (*sessions[1:], sessions[-1] + timedelta(days=1))
    days = pd.date_range(sessions[0], settle[-1] + timedelta(days=1)).date
    cum = pd.Series(np.arange(len(days)) * rate_pct / 36_000, index=days)
    arr = np.asarray(clean, dtype=float)[:, None]
    grid = SimpleNamespace(
        col={"X": 0},
        clean=arr,
        accrued=np.zeros((n, 1)),
        ratio=np.ones((n, 1)),
        prev_cpn=np.zeros((n, 1), dtype=np.int64),
        cpn_cash=np.zeros((n, 1)),
        dv01=np.full((n, 1), 0.1),
    )
    return SimpleNamespace(grid=grid, settle=settle, cum_rate=cum, kind={"X": "nominal"})


def test_cash_path_price_change_over_dv01() -> None:
    lane = _lane([100.0, 100.5, np.nan, 101.0])
    path = M.cash_path(lane, "X", 0, 3, M.Counts())
    assert path is not None
    # +1 point over a 0.1-point DV01 is +10 bp; the missing mark carries the price forward
    assert path == pytest.approx([0.0, 5.0, 5.0, 10.0])


def test_cash_path_charges_financing() -> None:
    lane = _lane([100.0, 100.0, 100.0, 100.0], rate_pct=3.6)
    path = M.cash_path(lane, "X", 0, 3, M.Counts())
    assert path is not None
    nights = (lane.settle[3] - lane.settle[0]).days
    assert path[-1] == pytest.approx(-100.0 * nights * 3.6 / 36_000 / 0.1)


def test_daily_series_sums_to_net() -> None:
    ev = M.Event(month=date(2020, 1, 1), entry=2, exit=5)
    t = M.Trade(
        card="H1", event=ev, start=2, stop=5, cum_gross=np.asarray([0, 1.0, 0.5, 2.0]), cost=0.4
    )
    daily = M.daily_series(10, [t])
    assert daily.sum() == pytest.approx(2.0 - 0.4)
    assert daily[2] == pytest.approx(-0.2)  # half the cost on the entry session
    assert daily[:2].sum() == 0
    assert daily[6:].sum() == 0


def test_contract_month_decade() -> None:
    assert M.contract_month("ZNH0", date(2019, 12, 27)) == date(2020, 3, 1)
    assert M.contract_month("ZNU1", date(2011, 7, 1)) == date(2011, 9, 1)
    assert M.contract_month("ZNH2-ZNM2", date(2012, 1, 3)) is None


def test_outputs_have_three_part_ids_and_no_late_dates() -> None:
    trials = HERE / "trials.jsonl"
    if not trials.exists():
        pytest.skip("run_b42d.py has not been run")
    rows = [json.loads(line) for line in trials.read_text().splitlines()]
    assert rows
    for row in rows:
        assert len(row["candidate_id"].split("/")) == 3
        assert row["candidate_id"].endswith("/b42d")
        assert row["run_id"] == "claude-r1-20261209"
        assert row["sample"] in {"development", "validation", "recent"}
    results = json.loads((HERE / "results.json").read_text())
    for lo, hi in results["windows"].values():
        assert date.fromisoformat(hi) < M.SEAL
        assert date.fromisoformat(lo) <= date.fromisoformat(hi)
