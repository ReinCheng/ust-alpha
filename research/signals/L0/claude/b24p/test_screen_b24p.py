"""Known-answer tests of the batch-24 recent-window run of BILLSR3-1/H1/z175 (Claude agent P).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b24p``. Synthetic data only; the frozen
batch-20 rule has its own tests in ``../b20p``.
"""

import importlib.util
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import windows


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b24p.py")
    spec = importlib.util.spec_from_file_location("l0b24p_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def test_operating_closures_are_unpriced_weekdays_plus_next_new_year() -> None:
    """W3: weekdays without a price date are closures; weekends never; 2025-01-01 added."""
    lo, hi = date(2024, 12, 23), date(2024, 12, 31)
    priced = [date(2024, 12, d) for d in (23, 24, 26, 27, 30, 31)]
    got = M.operating_closures(priced, lo, hi)
    assert got == frozenset({date(2024, 12, 25), date(2025, 1, 1)})


def test_entries_are_masked_before_the_recent_window_only() -> None:
    """W1: issuance before 2023 becomes -inf; values from 2023 on are untouched."""
    days = [date(2022, 12, 29), date(2022, 12, 30), date(2023, 1, 3), date(2023, 1, 4)]
    issuance = pd.Series([5.0, -1.0, 7.0, -2.0], index=pd.Index(days))
    out = M.mask_entries_before(issuance, date(2023, 1, 1))
    assert (out.iloc[:2] == -math.inf).all()
    assert out.iloc[2:].tolist() == [7.0, -2.0]


def test_without_best_five_days() -> None:
    """Removing the five largest days from 1..10 leaves 1 + 2 + 3 + 4 + 5."""
    daily = np.arange(1.0, 11.0)
    assert M.without_best_days(daily) == pytest.approx(15.0)
    assert math.isnan(M.without_best_days(np.ones(5)))


def test_recent_test_gates() -> None:
    """W6 known answers: a positive steady series passes; one year negative fails that gate."""
    rng = np.random.default_rng(20261208)
    years = np.r_[np.full(250, 2023), np.full(250, 2024)]
    daily = 0.2 + 0.1 * rng.standard_normal(500)
    parts = {"trades": 20.0, "gross_bp": 3.0, "round_trip_bp": 1.0, "stress_daily_bp": 0.01}
    assert all(M.recent_test(daily, years, **parts).values())
    bad = daily.copy()
    bad[:250] -= 1.0
    out = M.recent_test(bad, years, **parts)
    assert not out["net_positive_2023_and_2024"]
    thin = {**parts, "gross_bp": 2.9}
    assert not M.recent_test(daily, years, **thin)["gross_ge_3x_round_trip"]
    concentrated = np.zeros(500)
    concentrated[[10, 300, 301, 302, 303]] = 10.0
    concentrated[[5, 400]] = -0.1
    assert not M.recent_test(concentrated, years, **parts)["net_without_best_5_days_positive"]


def test_frozen_rule_is_refused_if_changed(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """The batch-20 rule file is imported only with its screened sha256."""
    copy = tmp_path / "screen_b20p.py"
    copy.write_text(M.FROZEN.read_text() + "\n# edited\n")
    monkeypatch.setattr(M, "FROZEN", copy)
    with pytest.raises(RuntimeError, match="changed"):
        M.load_frozen()


def test_frozen_rule_loads_and_readers_point_at_recent() -> None:
    """Pointing changes readers and calendars only; Good Fridays become early closes."""
    m = M.load_frozen()
    holidays = frozenset({date(2023, 1, 2)})
    M.point_frozen_readers(m, holidays)
    assert m.development_holidays() == holidays
    assert date(2024, 12, 31) == m.DEV_END
    assert m.SAMPLE == "recent"
    assert {date(2023, 4, 7), date(2024, 3, 29)} <= m.EARLY_CLOSES
    assert date(2023, 11, 10) not in m.EARLY_CLOSES
    assert m.Z_WINDOW == 60
    assert pytest.approx(1.75) == m.Z_ENTRY


def test_recent_readers_refuse_2025() -> None:
    """Nothing dated 2025 or later can be requested from the recent sample."""
    with pytest.raises(ValueError, match=r"sealed|outside"):
        windows.resolve_range("recent", end=date(2025, 1, 2))
    assert windows.window("recent").end == date(2024, 12, 31)
    assert M.READ_END - timedelta(days=1) == M.RECENT_END
