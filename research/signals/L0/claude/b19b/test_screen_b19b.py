"""Known-answer tests for the batch 19b screen: beta, its causality, the beta hedge and output."""

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import financing, pnl
from ustalpha.eval import desk_cost

_PATH = Path(__file__).resolve().parent / "screen_b19b.py"
_SPEC = importlib.util.spec_from_file_location("screen_b19b", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
s19b = importlib.util.module_from_spec(_SPEC)
sys.modules["screen_b19b"] = s19b
_SPEC.loader.exec_module(s19b)
sb = s19b.sb

FAKE_COSTS = {  # synthetic models for the tests only: cost rises with size
    name: desk_cost.DeskCost(name, 0.01, 0.002, 0.5, 10.0, root)
    for name, root in (("UST5YR", None), ("ZF", "ZF"))
}


def _book(days: list[date], clean: list[float], fut: list[float]) -> object:
    settle = pd.Series(
        pd.DatetimeIndex(np.busday_offset(np.asarray(days, dtype="datetime64[D]"), 1)).as_unit(
            "ns"
        ),
        index=pd.Index(days),
    )
    cash_marks = {
        "X": pd.DataFrame(
            {
                "maturity": pd.Timestamp("2025-11-15"),
                "coupon_pct": 2.0,
                "eod_px": clean,
                "dirty_px": clean[0] + 0.5,
                "dv01_usd_per_100": 0.05,
                "checked": True,
                "cash_bucket": 5,
            },
            index=pd.Index(days),
        )
    }
    fractions = pd.DataFrame(
        {"gc_fraction": 0.0, "sofr_per_bp_fraction": 0.0}, index=pd.Index(days, name="date")
    )
    market = pnl.Market(
        sample="development",
        sessions=tuple(days),
        full_sessions=tuple(days),
        settlement=settle,
        cash_marks=cash_marks,
        futures_marks={},
        financing=financing.Financing(fractions=fractions, nights=pd.DataFrame()),
        costs=pnl.OrderCosts(models=FAKE_COSTS),
    )
    calendar = sb.Calendar(sessions=tuple(days), full=frozenset(days), holidays=frozenset())
    return sb.Book(
        market=market,
        calendar=calendar,
        futures={("ZF", date(2020, 12, 1)): pd.Series(fut, index=days)},
    )


def test_beta_known_slope_bounds_and_warmup() -> None:
    """OLS slope of y on x over the previous 60 sessions; 1 in warm-up; clipped to 0.8-1.25."""
    rng = np.random.default_rng(7)
    x = rng.normal(size=200)
    pairs = pd.DataFrame({"y": 1.1 * x + 0.3, "x": x})
    beta = s19b.beta_series(pairs)
    assert (beta.iloc[:60] == 1.0).all()
    assert beta.iloc[60:].to_numpy() == pytest.approx(1.1)
    steep = s19b.beta_series(pairs.assign(y=2 * x))
    flat = s19b.beta_series(pairs.assign(y=0.5 * x))
    assert steep.iloc[100] == 1.25
    assert flat.iloc[100] == 0.8
    sparse = pairs.copy()
    sparse.loc[50:120, "y"] = np.nan  # fewer than 40 valid pairs in the window of 121
    assert s19b.beta_series(sparse).iloc[121] == 1.0


def test_beta_uses_only_earlier_sessions() -> None:
    """Perturbing the pair of day t (and later) leaves beta at t unchanged."""
    rng = np.random.default_rng(11)
    x = rng.normal(size=150)
    pairs = pd.DataFrame({"y": x + 0.1 * rng.normal(size=150), "x": x})
    base = s19b.beta_series(pairs)
    moved = pairs.copy()
    moved.iloc[100:] = 50.0
    assert s19b.beta_series(moved).iloc[:101].equals(base.iloc[:101])


def test_beta_pairs_from_decision_rows() -> None:
    """Pairs are the CTD clean change and CF x the same contract's change, from the day's row."""
    days = [date(2020, 11, d) for d in (2, 3, 4)]
    book = _book(days, [100.0, 100.2, 100.1], [110.0, 110.25, 110.1])
    rows = pd.DataFrame(
        {
            "root": "ZF",
            "day": days[1:],
            "cusip": "X",
            "cm": date(2020, 12, 1),
            "conversion_factor": 0.8,
        }
    )
    pairs = s19b.beta_pairs(book, rows, "ZF")
    assert np.isnan(pairs.iloc[0]).all()
    assert pairs.iloc[1].to_numpy() == pytest.approx([0.2, 0.8 * 0.25])
    assert pairs.iloc[2].to_numpy() == pytest.approx([-0.1, 0.8 * -0.15])


def test_beta_hedged_path_and_costs() -> None:
    """Hedge = -CF x beta x dF; the futures order is costed at beta x 3k and weighted by beta."""
    days = [date(2020, 11, d) for d in (2, 3, 4)]
    book = _book(days, [100.0, 100.0, 100.0], [110.0, 110.5, 110.25])
    intent = sb.Intent(
        root="ZF", day=days[0], contract_month=date(2020, 12, 1), cusip="X", cf=0.8, spread_bp=0.0
    )
    trade = sb.BasisTrade(intent=intent, entry=days[0], exit=days[-1], cap=days[-1])
    beta = 1.2
    path = s19b.b1b_path(book, s19b.Hedged(trade=trade, beta=beta))
    expected_hedge = -0.8 * beta * np.array([0.0, 0.5, -0.25]) / 0.05
    assert path["hedge_bp"].to_numpy() == pytest.approx(expected_hedge)
    assert path["fut_dy_bp"].to_numpy() == pytest.approx(expected_hedge / beta)
    assert (path["overlay_bp"] + path["fut_dy_bp"]).to_numpy() == pytest.approx(expected_hedge)
    cost_3k = 0.01 + 0.002 * 3.0
    fut_order = beta * (0.01 + 0.002 * 3.0 * beta)
    assert path["cost_bp"].iloc[0] == pytest.approx(cost_3k + fut_order)
    assert path["cost_bp"].iloc[-1] == pytest.approx(cost_3k + fut_order)
    unit = s19b.b1b_path(book, s19b.Hedged(trade=trade, beta=1.0))
    assert unit["cost_bp"].sum() == pytest.approx(4 * cost_3k)
    assert path["net_bp"].sum() == pytest.approx(path["gross_bp"].sum() - path["cost_bp"].sum())


def test_output_has_no_nulls(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """Non-finite numbers and None are dropped from results.json and listed by path."""
    monkeypatch.setattr(s19b, "OUT", tmp_path)
    out = s19b.Output(code="x")
    out.results = {"a": float("nan"), "b": {"c": None, "d": 1.5}, "e": [1.0, float("inf")]}
    out.trial("X/H1/y", "m", float("nan"), unit="bp", n_obs=1)
    out.trial("X/H1/y", "m", 2.0, unit="bp", n_obs=1)
    out.save()
    text = (tmp_path / "results.json").read_text()
    assert "null" not in text
    assert "NaN" not in text
    saved = json.loads(text)
    assert saved["b"] == {"d": 1.5}
    assert sorted(saved["non_finite_fields"]) == ["/a", "/b/c", "/e"]
    rows = (tmp_path / "trials.jsonl").read_text().splitlines()
    assert len(rows) == 1
    assert json.loads(rows[0])["run_id"] == "claude-r1-20261208"
