from datetime import date
from runpy import run_path

import pandas as pd
import pytest

from ustalpha.combo.panel import (
    align_trades,
    cme_sessions,
    combine_pnl,
    desk_net_pnl,
    equal_risk_weights,
    read_panel,
)
from ustalpha.config import REPO_ROOT
from ustalpha.eval.desk_cost import DeskCost


def test_cme_calendar_keeps_shortened_sessions():
    days = cme_sessions()
    assert days.is_unique
    assert days.is_monotonic_increasing
    assert days[0] == date(2010, 1, 4)
    assert days[-1] == date(2026, 12, 31)
    assert all(day.weekday() < 5 for day in days)
    assert date(2018, 12, 5) not in days  # Treasury futures closed for Bush's day of mourning.
    assert date(2025, 1, 9) in days  # Rates traded a shortened session for Carter's.
    assert date(2025, 4, 18) not in days
    assert date(2026, 4, 3) in days  # Good Friday with the payrolls release.
    assert date(2026, 12, 25) not in days


def test_alignment_sums_exits_and_preserves_activity_and_missing_days():
    fri, mon, tue, wed, thu = pd.to_datetime(
        ["2022-07-01", "2022-07-04", "2022-07-05", "2022-07-06", "2022-07-07"]
    ).date
    sessions = pd.Index([fri, mon, tue, wed, thu], name="session_date")
    trades = pd.DataFrame(
        {
            "entry_day": [fri, tue],
            "exit_day": [tue, tue],
            "gross_bp": [1.0, -1.0],
            "desk_net_bp": [0.8, -1.2],
        }
    )
    result = align_trades(sessions, trades, sessions[:-1])

    assert result.index.equals(sessions)
    assert result.loc[mon, "active"]
    assert result.loc[mon, "n_trades"] == 0
    assert result.loc[tue, "gross_bp"] == 0.0
    assert result.loc[tue, "desk_net_bp"] == pytest.approx(-0.4)
    assert result.loc[tue, "n_trades"] == 2
    assert not result.loc[wed, "active"]
    assert result.loc[wed, "desk_net_bp"] == 0.0
    assert result.loc[thu].isna().all()
    with pytest.raises(ValueError, match="fall on covered sessions"):
        align_trades(sessions, trades, sessions[1:])


def test_cost_charges_each_leg_and_absolute_weight_at_decision_size():
    # Nonzero slope distinguishes the fixed base cost from pricing an order at its scaled size.
    costs = {
        "ZN": DeskCost(name="ten", c1_bp=0.01, c2_bp_per_k=0.02, dv01_min_k=1, dv01_max_k=3),
        "ZF": DeskCost(name="five", c1_bp=0.03, c2_bp_per_k=0.01, dv01_min_k=1, dv01_max_k=3),
    }
    weights = pd.DataFrame({"ZN": [-2.0, 0.0, 1.0], "ZF": [0.5, 0.0, 1.0]})
    gross = pd.Series([1.0, 0.0, -1.0])
    assert desk_net_pnl(gross, weights, costs).tolist() == pytest.approx([0.66, 0.0, -1.26])
    assert desk_net_pnl(gross, weights, costs, round_trips=2).tolist() == pytest.approx(
        [0.32, 0.0, -1.52]
    )


def test_reader_preserves_calendar_dates_and_nullable_fields(tmp_path):
    day = date(2026, 1, 5)
    panel = pd.DataFrame(
        {
            "session_date": [day, day],
            "rule": ["available", "missing"],
            "status": ["watch", "watch"],
            "window": ["holdout", "holdout"],
            "gross_bp": [0.0, None],
            "desk_net_bp": [0.0, None],
            "n_trades": [0, None],
            "active": [False, None],
        }
    )
    path = tmp_path / "daily_pnl.parquet"
    panel.to_parquet(path, index=False)
    actual = read_panel(path)
    assert actual["session_date"].tolist() == [day, day]
    assert actual.loc[0, "n_trades"] == 0
    assert pd.isna(actual.loc[1, "n_trades"])
    assert pd.isna(actual.loc[1, "active"])
    panel.assign(rule="same").to_parquet(path, index=False)
    with pytest.raises(ValueError, match="unique"):
        read_panel(path)


def test_combination_fits_only_on_shared_development_and_keeps_fixed_weights():
    d1, d2, d3, v1, v2, v3, v4 = pd.date_range("2022-01-03", periods=7).date
    panel = pd.DataFrame(
        [
            (d1, "A", "development", 0.0, 0.0, False),
            (d1, "B", "development", 0.0, 0.0, False),
            (d2, "A", "development", 3.0, 2.0, True),
            (d2, "B", "development", 2.0, 1.0, True),
            (d3, "A", "development", -1.0, -2.0, True),
            (d3, "B", "development", 0.0, -1.0, True),
            (v1, "A", "validation", 7.0, 6.0, True),
            (v1, "B", "validation", 0.0, 0.0, False),
            (v2, "A", "validation", 0.0, 0.0, True),  # Open risk with no booked exit.
            (v2, "B", "validation", 0.0, 0.0, False),
            (v3, "A", "validation", 0.0, 0.0, False),
            (v3, "B", "validation", 0.0, 0.0, False),
            (v4, "A", "validation", 4.0, 3.0, True),
            (v4, "B", "holdout", 0.0, 0.0, False),
        ],
        columns=["session_date", "rule", "window", "gross_bp", "desk_net_bp", "active"],
    )
    weights = equal_risk_weights(panel, ("A", "B"))
    assert weights.to_dict() == pytest.approx({"A": 1 / 3, "B": 2 / 3})
    perturbed = panel.assign(
        desk_net_bp=panel["desk_net_bp"].where(panel["window"] == "development", 999)
    )
    pd.testing.assert_series_equal(equal_risk_weights(perturbed, ("A", "B")), weights)

    validation = combine_pnl(panel, weights, "validation")
    assert validation.index.to_list() == [v1, v2, v3]
    assert validation["gross_bp"].to_list() == pytest.approx([7 / 3, 0.0, 0.0])
    assert validation["desk_net_bp"].to_list() == pytest.approx([2.0, 0.0, 0.0])
    assert validation.loc[validation["active"]].index.to_list() == [v1, v2]
    assert combine_pnl(panel, weights, "holdout").empty


def test_reconciliation_requires_every_published_field_and_matching_values():
    path = REPO_ROOT / "scripts" / "build_combo1_panel.py"
    reconcile = run_path(str(path))["_reconcile"]
    published = {"n_days": 10, "net_bp": 0.1}

    reconcile("holdout", {"n_days": 10, "net_bp": 0.1 + 1e-14}, published)
    with pytest.raises(ValueError, match=r"holdout.*missing \['net_bp'\]"):
        reconcile("holdout", {"n_days": 10}, published)
    with pytest.raises(ValueError, match=r"holdout\.n_days: replay 9 differs from published 10"):
        reconcile("holdout", {"n_days": 9, "net_bp": 0.1}, published)
