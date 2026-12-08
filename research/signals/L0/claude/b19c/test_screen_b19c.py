"""Known-answer tests for the batch 19c screen: filter, SOFR clock, marking fix, tests, hiking."""

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import windows

_PATH = Path(__file__).resolve().parent / "screen_b19c.py"
_SPEC = importlib.util.spec_from_file_location("screen_b19c", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
s19c = importlib.util.module_from_spec(_SPEC)
sys.modules["screen_b19c"] = s19c
_SPEC.loader.exec_module(s19c)
sb = s19c.sb


def _intent(spread: float) -> object:
    return sb.Intent(
        root="ZN",
        day=date(2022, 3, 1),
        contract_month=date(2022, 6, 1),
        cusip="X",
        cf=0.8,
        spread_bp=spread,
    )


def test_filter_keeps_spreads_at_or_above_20bp() -> None:
    """The threshold is inclusive; missing spreads are dropped."""
    kept = s19c.filter_intents([_intent(19.99), _intent(20.0), _intent(35.0), _intent(np.nan)])
    assert [i.spread_bp for i in kept] == [20.0, 35.0]


def test_sofr_clock_assertion() -> None:
    """A SOFR fixing published after 13:00 New York on the session is refused."""
    day = date(2022, 3, 1)
    ok = pd.DataFrame(
        {"day": [day], "sofr_available_at": [windows.ny_clock([day], 8)[0]]}, index=[0]
    )
    s19c.assert_sofr_clock(ok)
    late = ok.assign(sofr_available_at=[windows.ny_clock([day], 13, 1)[0]])
    with pytest.raises(AssertionError, match="13:00"):
        s19c.assert_sofr_clock(late)


def test_marking_fix_moves_early_close_pnl_forward() -> None:
    """Early-close P&L moves to the next full session; sums are unchanged; tails must be flat."""
    days = [date(2018, 12, d) for d in (21, 24, 26, 27, 31)]
    full = frozenset({days[0], days[2], days[3]})
    series = pd.Series([1.0, 318.0, -340.0, 2.0, 0.0], index=days)
    fixed = s19c.to_full_sessions(series, days, full)
    assert list(fixed.index) == [days[0], days[2], days[3]]
    assert fixed.to_numpy() == pytest.approx([1.0, -22.0, 2.0])
    assert fixed.sum() == pytest.approx(series.sum())
    with pytest.raises(AssertionError, match="trailing early close"):
        s19c.to_full_sessions(series.set_axis(days).replace({0.0: 5.0}), days, full)
    loose = s19c.to_full_sessions(
        series.set_axis(days).replace({0.0: 5.0}), days, full, strict=False
    )
    assert loose.sum() == pytest.approx(series.sum())


def test_score_known_answers() -> None:
    """The five tests on a hand-built two-year book."""
    days = [d.date() for d in pd.bdate_range("2021-01-04", "2022-12-30")]
    full = frozenset(days)
    rng = np.random.default_rng(3)
    net = 0.5 + 0.1 * rng.standard_normal(len(days))
    daily = pd.DataFrame(
        {"gross_bp": net + 0.1, "cost_bp": 0.1, "net_bp": net, "stress_net_bp": net - 0.2},
        index=days,
    )
    trades = pd.DataFrame({"gross_bp": [1.0, 0.8], "cost_bp": [0.1, 0.1], "net_bp": [0.9, 0.7]})
    good = s19c.score(SimpleNamespace(daily=daily, trades=trades), days, full, [2021, 2022])
    assert good["passes_all"]
    assert good["metrics"]["net_daily_t"] > 1.0
    assert good["metrics"]["gross_over_round_trip"] == pytest.approx(9.0)
    # no trading in 2021 -> the 2021 test fails (zero is not positive)
    quiet = daily.assign(net_bp=np.where([d.year == 2021 for d in days], 0.0, net))
    bad = s19c.score(SimpleNamespace(daily=quiet, trades=trades), days, full, [2021, 2022])
    assert not bad["tests"]["every_year_positive"]
    assert bad["metrics"]["net_2021_bp"] == 0.0
    # one huge day carries the mean: the best-five-days test fails
    spike = daily.assign(net_bp=-0.01).copy()
    spike.iloc[100, spike.columns.get_loc("net_bp")] = 1_000.0
    one = s19c.score(SimpleNamespace(daily=spike, trades=trades), days, full, [2021, 2022])
    assert one["metrics"]["net_daily_bp"] > 0
    assert not one["tests"]["net_without_best_5_days_positive"]


def test_hiking_effect_known_answer() -> None:
    """Realized financing 25 bp above the decision SOFR over 30 nights on 100 dirty, DV01 0.05."""
    frame = pd.DataFrame(
        {
            "entry": [date(2022, 6, 1)],
            "root": ["ZN"],
            "realized_pts": [100 * 0.0175 * 30 / 360],
            "dirty": [100.0],
            "dv01": [0.05],
            "nights": [30],
            "realized_rate_bp": [175.0],
        }
    )
    out = s19c.hiking_summary(frame, [150.0])
    expected = 100 * 0.0025 * 30 / 360 / 0.05
    assert out["all"]["financing_drift_bp_per_trade"] == pytest.approx(expected)
    assert out["by_quarter"]["2022Q2"]["mean_realized_minus_decision_sofr_bp"] == pytest.approx(25)


def test_output_has_no_nulls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-finite values and None never reach results.json; trial rows carry the sample."""
    monkeypatch.setattr(s19c, "OUT", tmp_path)
    out = s19c.Output(code="x")
    out.results = {"a": float("nan"), "b": {"c": None, "d": 2.0}}
    out.trial("validation", "m", float("inf"), unit="bp", n_obs=1)
    out.trial("validation", "m", 1.0, unit="bp", n_obs=1)
    out.save()
    text = (tmp_path / "results.json").read_text()
    assert "null" not in text
    assert json.loads(text)["non_finite_fields"] == ["/a", "/b/c"]
    rows = [json.loads(line) for line in (tmp_path / "trials.jsonl").read_text().splitlines()]
    assert len(rows) == 1
    assert rows[0]["sample"] == "validation"
    assert rows[0]["run_id"] == "claude-r2-20261208"
    assert rows[0]["candidate_id"] == "LBASIS-2/H1/irr20"
