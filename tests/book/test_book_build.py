from datetime import date

import numpy as np
import pandas as pd
import pytest
from sklearn.covariance import ledoit_wolf as sk_ledoit_wolf

from ustalpha.book.build import (
    book_pnl,
    build_book,
    calendar_windows,
    equal_risk_weights,
    leave_one_out,
    ledoit_wolf,
    risk_shares,
    shared_contract_sessions,
    shrunk_correlation,
)


def test_ledoit_wolf_matches_scikit_learn():
    rng = np.random.default_rng(1)
    x = rng.normal(size=(300, 6)) @ rng.normal(size=(6, 6))
    cov, shrink = ledoit_wolf(x)
    sk_cov, sk_shrink = sk_ledoit_wolf(x)
    assert shrink == pytest.approx(sk_shrink)
    assert np.allclose(cov, sk_cov)
    assert 0 <= shrink <= 1


def test_shrunk_correlation_pulls_towards_identity_and_uses_shared_rows():
    rng = np.random.default_rng(2)
    common = rng.normal(size=400)
    wide = pd.DataFrame(
        {
            "a": common + rng.normal(size=400),
            "b": common + rng.normal(size=400),
            "c": rng.normal(size=400),
        }
    )
    wide.loc[:49, "c"] = np.nan
    corr, shrink, shared = shrunk_correlation(wide)
    assert shared == 350
    raw = wide.dropna().corr().loc["a", "b"]
    assert 0 < corr.loc["a", "b"] <= raw
    assert np.allclose(np.diag(corr), 1.0)
    assert shrink >= 0


def test_equal_risk_weights_without_correlation_equalise_risk():
    sd = pd.Series([1.0, 2.0, 4.0, 0.5, 1.0], index=list("abcde"))
    corr = pd.DataFrame(np.eye(5), index=sd.index, columns=sd.index)
    result = equal_risk_weights(sd, corr)
    assert result.weights.sum() == pytest.approx(1.0)
    assert np.allclose(result.risk_share, 0.2)
    assert result.cap_feasible
    assert np.ptp((result.weights * sd).to_numpy()) < 1e-12


def test_risk_cap_binds_on_a_correlated_cluster():
    names = list("abcdefg")
    sd = pd.Series(1.0, index=names)
    corr = pd.DataFrame(np.eye(7), index=names, columns=names)
    corr.loc["a", "b"] = corr.loc["b", "a"] = 0.9
    corr.loc["a", "c"] = corr.loc["c", "a"] = 0.9
    corr.loc["b", "c"] = corr.loc["c", "b"] = 0.9
    uncapped = risk_shares(np.full(7, 1 / 7), corr.to_numpy())
    capped = equal_risk_weights(sd, corr, cap=0.15)
    assert uncapped.max() > 0.15
    assert capped.cap_binding
    assert capped.risk_share.max() <= 0.15 + 1e-6
    assert capped.risk_share.sum() == pytest.approx(1.0)


def test_cap_infeasible_with_fewer_than_five_sleeves():
    sd = pd.Series([1.0, 2.0, 3.0], index=list("abc"))
    corr = pd.DataFrame(np.eye(3), index=sd.index, columns=sd.index)
    result = equal_risk_weights(sd, corr, cap=0.2)
    assert not result.cap_feasible
    assert not result.cap_binding
    assert np.allclose(result.risk_share, 1 / 3)


def test_book_pnl_treats_uncovered_sleeves_as_flat_and_skips_empty_days():
    wide = pd.DataFrame(
        {"a": [1.0, np.nan, np.nan, 2.0], "b": [np.nan, 1.0, np.nan, -1.0]},
        index=[date(2020, 1, d) for d in (2, 3, 6, 7)],
    )
    pnl = book_pnl(wide, pd.Series([0.5, 0.5], index=["a", "b"]))
    assert list(pnl.index) == [date(2020, 1, 2), date(2020, 1, 3), date(2020, 1, 7)]
    assert pnl.to_list() == pytest.approx([0.5, 0.5, 0.5])


def test_build_book_and_leave_one_out():
    rng = np.random.default_rng(3)
    days = pd.bdate_range("2015-01-01", "2020-12-31").date
    wide = pd.DataFrame(
        rng.normal(0.05, 1.0, size=(len(days), 5)), index=days, columns=list("abcde")
    )
    sd = wide.std()
    windows = calendar_windows(days[0], date(2019, 1, 1), days[-1])
    book = build_book(wide, sd, windows)
    assert set(book.stats) == {"development", "validation"}
    assert book.stats["development"].sessions + book.stats["validation"].sessions == len(days)
    assert book.weights.weights.sum() == pytest.approx(1.0)
    assert book.stats["validation"].sharpe > 0
    loo = leave_one_out(wide, sd, windows)
    assert set(loo) == set("abcde")
    assert all(len(b.sleeves) == 4 for b in loo.values())


def test_shared_contract_sessions_only_counts_common_roots():
    active = pd.DataFrame({"a": [True, True, False], "b": [True, False, True], "c": [True] * 3})
    out = shared_contract_sessions(active, {"a": ["ZN"], "b": ["ZN", "ZF"], "c": ["UB"]})
    assert out == {("a", "b"): 1}
