import math
from datetime import date

import numpy as np
import pandas as pd
import pytest

from ustalpha.book.ledger import (
    HOLDOUT_CHECK,
    Candidate,
    HoldoutEvidence,
    HoldoutLeakError,
    SleeveStats,
    admit,
    check_no_forbidden,
    covered_sessions,
    nw_lag,
    nw_t,
    sleeve_daily,
    sleeve_stats,
    window_set,
    year_share,
)
from ustalpha.combo.panel import cme_sessions

SECTION = {
    "declared": "2026-12-01",
    "development": ["2015-01-01", "2016-12-31"],
    "validation": ["2017-01-01", "2017-12-31"],
    "holdout": ["2018-01-01", "2018-12-31"],
    "forward": ["2019-06-01", "2019-12-31"],
}


def _sessions() -> pd.Index:
    days = cme_sessions()
    return days[(days >= date(2015, 1, 1)) & (days <= date(2019, 12, 31))]


def _trades(*rows: tuple[str, str, float]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "entry_day": [date.fromisoformat(a) for a, _, _ in rows],
            "exit_day": [date.fromisoformat(b) for _, b, _ in rows],
            "gross_bp": [v + 0.1 for _, _, v in rows],
            "net_bp": [v for _, _, v in rows],
        }
    )


def test_unrun_holdout_and_forward_are_forbidden():
    ws = window_set("x", SECTION, holdout_run=False)
    assert ws.spent_holdout is None
    assert (date(2018, 1, 1), date(2018, 12, 31)) in ws.forbidden
    assert (date(2019, 6, 1), date(2019, 12, 31)) in ws.forbidden
    assert ws.label(date(2018, 6, 1)) is None
    assert ws.label(date(2017, 6, 1)) == "validation"


def test_run_holdout_is_spent_but_forward_stays_forbidden():
    ws = window_set("x", SECTION, holdout_run=True)
    assert ws.spent_holdout == (date(2018, 1, 1), date(2018, 12, 31))
    assert ws.forbidden == ((date(2019, 6, 1), date(2019, 12, 31)),)
    assert ws.label(date(2018, 6, 1)) == "holdout_spent"


@pytest.mark.parametrize(
    "row",
    [
        ("2018-03-01", "2018-03-02", 1.0),  # inside the unrun holdout
        ("2017-12-28", "2018-01-02", 1.0),  # a validation trade that exits into it
        ("2019-07-01", "2019-07-01", 1.0),  # inside the forward window
        ("2016-06-01", "2019-07-01", 1.0),  # spans every window
    ],
)
def test_no_date_of_an_unrun_holdout_can_enter(row):
    ws = window_set("x", SECTION, holdout_run=False)
    trades = _trades(("2016-03-01", "2016-03-02", 0.5), row)
    with pytest.raises(HoldoutLeakError):
        check_no_forbidden(trades, ws)
    with pytest.raises(HoldoutLeakError):
        sleeve_daily(trades, _sessions(), ws)


def test_covered_sessions_never_include_forbidden_dates_even_when_spent_requested():
    ws = window_set("x", SECTION, holdout_run=False)
    labels = covered_sessions(_sessions(), ws, include_spent=True)
    assert set(labels) == {"development", "validation"}
    assert max(labels.index) <= date(2017, 12, 31)
    ran = window_set("x", SECTION, holdout_run=True)
    spent = covered_sessions(_sessions(), ran, include_spent=True)
    assert max(spent.index) == date(2018, 12, 31)
    assert not any(date(2019, 6, 1) <= day <= date(2019, 12, 31) for day in spent.index)


def test_development_overlapping_a_forbidden_window_is_refused():
    bad = {**SECTION, "holdout": ["2016-06-01", "2018-12-31"]}
    with pytest.raises(ValueError, match="overlaps"):
        window_set("x", bad, holdout_run=False)


def test_daily_books_on_exit_marks_activity_and_fills_flats():
    ws = window_set("x", SECTION, holdout_run=False)
    trades = _trades(
        ("2016-03-01", "2016-03-03", 2.0),
        ("2016-03-03", "2016-03-03", -0.5),
        ("2017-02-01", "2017-02-01", 1.0),
    )
    daily = sleeve_daily(trades, _sessions(), ws, start=date(2016, 1, 4))
    assert daily.index[0] == date(2016, 1, 4)
    assert daily.loc[date(2016, 3, 3), "net_bp"] == pytest.approx(1.5)
    assert daily.loc[date(2016, 3, 3), "n_trades"] == 2
    assert daily.loc[date(2016, 3, 2), "net_bp"] == 0.0
    assert bool(daily.loc[date(2016, 3, 2), "active"])
    assert not bool(daily.loc[date(2016, 3, 4), "active"])
    assert daily.loc[date(2017, 2, 1), "window"] == "validation"
    assert daily["net_bp"].sum() == pytest.approx(2.5)
    assert set(daily["window"]) == {"development", "validation"}


def test_trade_outside_covered_windows_is_refused():
    ws = window_set("x", SECTION, holdout_run=True)
    trades = _trades(("2018-02-01", "2018-02-01", 1.0))
    with pytest.raises(ValueError, match="outside the covered"):
        sleeve_daily(trades, _sessions(), ws)
    daily = sleeve_daily(trades, _sessions(), ws, include_spent=True)
    assert daily.loc[date(2018, 2, 1), "window"] == "holdout_spent"


def test_nw_lag_has_a_floor_of_two_and_t_matches_iid_case():
    assert nw_lag(10) == 2
    assert nw_lag(2000) == math.floor(4 * 20 ** (2 / 9))
    rng = np.random.default_rng(0)
    x = rng.normal(0.1, 1.0, 5000)
    iid_t = x.mean() / (x.std() / math.sqrt(len(x)))
    assert nw_t(x) == pytest.approx(iid_t, rel=0.1)
    assert math.isnan(nw_t([1.0] * 5))


def test_year_share_and_ex_best_five():
    days = [date(2015, 1, 5), date(2015, 1, 6), date(2016, 1, 5), date(2016, 1, 6)]
    net = pd.Series([3.0, 1.0, -1.0, 1.0], index=days)
    share, year = year_share(net)
    assert share == pytest.approx(4.0 / 4.0)
    assert year == 2015
    assert math.isnan(year_share(-net)[0])

    idx = list(_sessions()[:20])
    values = [10.0, 9.0, 8.0, 7.0, 6.0] + [-0.1] * 15
    daily = pd.DataFrame({"net_bp": values, "active": [True] * 20, "n_trades": [1] * 20}, index=idx)
    stats = sleeve_stats(daily)
    assert stats.sessions == 20
    assert stats.mean_ex_best5_bp == pytest.approx(-0.1)
    assert stats.mean_bp > 0
    assert stats.sharpe == pytest.approx(stats.mean_bp / stats.sd_bp * math.sqrt(252))


def _stats(mean: float, t: float, ex5: float | None = None) -> SleeveStats:
    return SleeveStats(
        sessions=1000,
        active=100,
        trades=100,
        mean_bp=mean,
        sd_bp=1.0,
        sharpe=mean * math.sqrt(252),
        nw_t=t,
        mean_ex_best5_bp=mean if ex5 is None else ex5,
        year_share=0.2,
        top_year=2015,
    )


def _candidate(name: str, dev_t: float, **kw: object) -> Candidate:
    base: dict[str, object] = {
        "development": _stats(0.1, dev_t),
        "validation": _stats(0.05, 0.8),
        "pooled_year_share": 0.2,
        "mechanism": True,
        "preregistered": True,
    }
    base.update(kw)
    return Candidate(name=name, **base)


def test_admission_order_checks_and_correlation():
    candidates = [
        _candidate("low", 1.2),
        _candidate("high", 3.0),
        _candidate("twin", 2.0),
        _candidate("weak", 0.9),
        _candidate("lumpy", 2.5, pooled_year_share=0.6),
        _candidate("loser", 1.5, validation=_stats(-0.01, -0.2)),
        _candidate("story", 1.8, mechanism=False),
        _candidate("tail", 1.6, development=_stats(0.1, 1.6, ex5=-0.01)),
    ]
    names = [c.name for c in candidates]
    corr = pd.DataFrame(0.0, index=names, columns=names)
    corr.loc["twin", "high"] = corr.loc["high", "twin"] = 0.35
    corr.loc["low", "high"] = corr.loc["high", "low"] = np.nan
    result = {a.name: a for a in admit(candidates, corr)}
    assert [a.name for a in sorted(result.values(), key=lambda a: a.order)][:2] == ["high", "lumpy"]
    assert result["high"].admitted
    assert not result["twin"].admitted
    assert result["twin"].corr_partner == "high"
    assert any("corr" in f for f in result["twin"].failed)
    assert result["low"].admitted
    assert result["low"].notes
    assert "dev NW t >= 1" in result["weak"].failed
    assert any("year" in f for f in result["lumpy"].failed)
    assert "val mean > 0" in result["loser"].failed
    assert "mechanism" in result["story"].failed
    assert "dev mean ex best 5 > 0" in result["tail"].failed


def test_failed_holdout_sleeve_cannot_be_admitted_and_frees_its_twin():
    failed = HoldoutEvidence(status="failed", nw_t=-1.25, verdict="rejected", source="synthetic")
    passed = HoldoutEvidence(status="passed", nw_t=1.2, verdict="validated", source="synthetic")
    candidates = [
        _candidate("spent", 5.0, holdout=failed),  # best on every other check
        _candidate("twin", 3.0),  # blocked only by "spent" if "spent" were admitted
        _candidate("kept", 2.0, holdout=passed),
        _candidate("weak", 0.5, holdout=passed),  # a passed holdout never rescues a failing sleeve
    ]
    names = [c.name for c in candidates]
    corr = pd.DataFrame(0.0, index=names, columns=names)
    corr.loc["twin", "spent"] = corr.loc["spent", "twin"] = 0.9
    result = {a.name: a for a in admit(candidates, corr)}
    assert not result["spent"].admitted
    assert result["spent"].failed == (HOLDOUT_CHECK,)
    assert result["twin"].admitted
    assert result["kept"].admitted
    assert not result["weak"].admitted
    assert HOLDOUT_CHECK not in result["weak"].failed


def test_holdout_status_is_checked():
    with pytest.raises(ValueError, match="unknown holdout status"):
        HoldoutEvidence(status="maybe", nw_t=None, verdict="", source="")
