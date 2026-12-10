"""Tests of the L0 batch-43 screen E (CASHPANEL-WF-1): seal, walk-forward, causality, accounting.

Run: ``uv run --locked pytest -q research/signals/L0/claude/b43e``. Synthetic data with known
answers, plus ``localdata`` checks that every reader stops before the 2025-01-01 seal.
"""

import importlib.util
import sys
from datetime import date
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import windows
from ustalpha.data import cash


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b43e.py")
    spec = importlib.util.spec_from_file_location("l0b43e_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()


def _calendar(start: str, end: str) -> object:
    days = pd.bdate_range(start, end)
    return M.Calendar(
        days=days,
        settle=windows.settle_days(days.date, ()),
        holidays=(),
        decisions=M.weekly_decisions(days),
    )


# ------------------------------------------------------------------------------ seal


def test_seal_guard() -> None:
    """Dates on or after 2025-01-01 raise; earlier ones return the latest date."""
    assert M.assert_sealed([date(2024, 12, 31), date(2020, 1, 2)], "x") == date(2024, 12, 31)
    with pytest.raises(AssertionError):
        M.assert_sealed([date(2024, 12, 31), date(2025, 1, 1)], "x")
    assert max(M.TEST_YEARS) == 2024
    assert date(max(M.TEST_YEARS), 12, 31) < M.SEAL


@pytest.mark.localdata
def test_readers_stop_before_seal() -> None:
    """Every source frame the screen reads ends on or before 2024-12-31."""
    if not any(cash.FEDINVEST_DIR.glob("year=*/*.parquet")):
        pytest.skip("no local FedInvest table")
    inputs = M.read_inputs()
    hi = pd.Timestamp(M.LAST_READABLE)
    assert inputs.prices["date"].max() <= hi
    assert inputs.prices["date"].min() >= pd.Timestamp(M.LOAD_START)
    assert inputs.auctions["auction_date"].max() <= hi
    assert inputs.auctions["announcement_date"].max() <= hi
    assert inputs.rates["date"].dt.tz_convert(None).max() <= hi
    assert inputs.lending["operation_date"].dt.tz_convert(None).max() <= hi
    assert inputs.soma["asof"].max() <= hi
    assert inputs.strips["record"].max() <= hi
    assert inputs.buybacks["op"].max() <= hi


# ------------------------------------------------------------------------------ walk-forward


def test_train_mask_is_past_only_with_embargo() -> None:
    """Training rows start 2012-01-01 and their 10-session targets end by the end of Y-1."""
    cal = _calendar("2011-07-01", "2016-12-30")
    k = np.arange(cal.n, dtype=np.int64)
    for year in (2014, 2015, 2016):
        tr = M.train_mask(k, year, cal)
        last = cal.last_index_of_year(year - 1)
        assert (k[tr] + M.HOLD <= last).all()
        assert tr[last - M.HOLD]
        assert not tr[last - M.HOLD + 1]
        assert (cal.days[k[tr]] >= pd.Timestamp(M.TRAIN_START)).all()
        te = M.test_mask(k, year, cal)
        assert (cal.days.year[k[te]] == year).all()
        assert not (tr & te).any()


def test_walk_forward_ignores_future_targets() -> None:
    """Forecasts of a test year do not change when targets after its training cut change."""
    cal = _calendar("2011-07-01", "2016-12-30")
    rng = np.random.default_rng(0)
    k = np.repeat(cal.decisions, 8)
    x = rng.uniform(-1, 1, (len(k), len(M.FEATURES)))
    y = x[:, 0] + rng.normal(0, 1, len(k))
    base = M.walk_forward(x, y, k, years=(2015,), alpha=10.0, cal=cal)
    poisoned = y.copy()
    late = k + M.HOLD > cal.last_index_of_year(2014)
    poisoned[late] = 1e6
    again = M.walk_forward(x, poisoned, k, years=(2015,), alpha=10.0, cal=cal)
    np.testing.assert_allclose(base, again, equal_nan=True)
    assert np.isfinite(base[M.test_mask(k, 2015, cal)]).all()
    assert np.isnan(base[~M.test_mask(k, 2015, cal)]).all()


def test_permute_within_keeps_dates() -> None:
    """The placebo permutation moves rows only within their decision session."""
    k = np.array([5, 5, 5, 9, 9, 12, 12, 12, 12], dtype=np.int64)
    perm = M.permute_within(k, np.random.default_rng(1))
    assert sorted(perm) == list(range(len(k)))
    assert (k[perm] == k).all()


# ------------------------------------------------------------------------------ causal features


def test_residual_z_is_causal() -> None:
    """Changing residuals after t leaves the z at t unchanged; z uses only prior sessions."""
    rng = np.random.default_rng(2)
    wide = pd.DataFrame(rng.normal(size=(80, 3)), columns=["a", "b", "c"])
    t = 65
    base = M.residual_z(wide, 20, 14)
    moved = wide.copy()
    moved.iloc[t + 1 :] = 99.0
    np.testing.assert_allclose(base.iloc[: t + 1], M.residual_z(moved, 20, 14).iloc[: t + 1])
    prior = wide["a"].iloc[t - 20 : t]
    expect = (wide["a"].iloc[t] - prior.mean()) / prior.std(ddof=1)
    assert base["a"].iloc[t] == pytest.approx(expect)


def test_schedule_features_ignore_later_information() -> None:
    """Auction, SOMA, lending, MSPD and GC inputs published after the decision are not used."""
    cal = _calendar("2020-01-01", "2020-06-30")
    t = cal.index_of(date(2020, 3, 13))
    day = np.array([np.datetime64("2020-03-13")])
    auctions = pd.DataFrame(
        {
            "term_years": [5.0, 5.0],
            "auction_date": pd.to_datetime(["2020-02-25", "2020-03-25"]),
            "announcement_date": pd.to_datetime(["2020-02-20", "2020-03-19"]),
        }
    )
    got = M.sessions_to_auction(day, np.array([5.0]), auctions, ())
    # not yet announced: last auction 2020-02-25 + 1 month = 2020-03-25
    assert got[0] == np.busday_count("2020-03-13", "2020-03-25")
    early = auctions.assign(announcement_date=pd.to_datetime(["2020-02-20", "2020-03-12"]))
    early.loc[1, "auction_date"] = pd.Timestamp("2020-03-17")
    assert M.sessions_to_auction(day, np.array([5.0]), early, ())[0] == 2
    soma = pd.DataFrame(
        {
            "asof": pd.to_datetime(["2020-03-04", "2020-03-11", "2020-03-12"]),
            "cusip": ["X", "X", "X"],
            "percentOutstanding": ["0.1", "0.2", "0.9"],
        }
    )
    assert M.soma_share(day, np.array(["X"]), soma)[0] == pytest.approx(0.2)
    stamp = windows.ny_clock([date(2020, 3, 13)], 15, 30)[0]
    lending = pd.DataFrame(
        {
            "available_at": [stamp - pd.Timedelta(hours=1), stamp + pd.Timedelta(minutes=1)],
            "cusip": ["X", "X"],
            "par_accepted_usd": [5.0, 7.0],
        }
    )
    assert M.lending_par(np.array([t]), np.array(["X"]), lending, cal)[0] == 5.0
    strips = pd.DataFrame(
        {
            "record": pd.to_datetime(["2020-01-31", "2020-02-29"]),
            "security_class2_desc": ["X", "X"],
            "outstanding_amt": ["100", "100"],
            "portion_stripped_amt": ["10", "30"],
        }
    )
    # February's MSPD is usable from the 6th session of March (2020-03-09)
    assert M.stripped_share(np.array([t]), np.array(["X"]), strips, cal)[0] == pytest.approx(0.3)
    t_early = cal.index_of(date(2020, 3, 6))
    assert M.stripped_share(np.array([t_early]), np.array(["X"]), strips, cal)[0] == pytest.approx(
        0.1
    )
    rates = pd.DataFrame(
        {
            "date": pd.to_datetime(["2020-03-12", "2020-03-13"]).tz_localize("UTC"),
            "rate_type": ["SOFR", "SOFR"],
            "rate_pct": [1.0, 2.0],
            "available_at": [stamp - pd.Timedelta(hours=7), stamp + pd.Timedelta(hours=17)],
        }
    )
    assert M.gc_at_decision(rates, cal)[t] == 1.0


def test_basket_and_front_contract() -> None:
    """Front contract and CME basket membership with the shortest deliverable flagged 2."""
    assert M.front_delivery(date(2020, 2, 28)) == date(2020, 3, 1)
    assert M.front_delivery(date(2020, 3, 2)) == date(2020, 6, 1)
    assert M.front_delivery(date(2020, 12, 1)) == date(2021, 3, 1)
    rows = pd.DataFrame(
        {
            "maturity": pd.to_datetime(["2027-05-15", "2028-02-15", "2030-01-31", "2045-02-15"]),
            "original_term": [10.0, 10.0, 10.0, 30.0],
        }
    )
    flags = M.basket_ctd(date(2020, 2, 10), rows)
    assert list(flags) == [2.0, 1.0, 2.0, 2.0]  # 2030 is the only TN deliverable


# ------------------------------------------------------------------------------ book mechanics


def test_rank_within_maps_to_unit_interval() -> None:
    """Ranks run from -1 to 1 within each group; missing and singletons are 0."""
    v = np.array([3.0, 1.0, 2.0, np.nan, 5.0])
    g = np.array([0, 0, 0, 0, 1])
    np.testing.assert_allclose(M.rank_within(v, g), [1.0, -1.0, 0.0, 0.0, 0.0])


def test_select_top_and_bottom() -> None:
    """Longs the three highest and shorts the three lowest forecasts of a full group only."""
    f = np.arange(14, dtype=float)
    g = np.array([0] * 8 + [1] * 6)
    tradable = np.ones(14, dtype=bool)
    tradable[7] = False
    side = M.select(f, g, tradable)
    assert list(side[:8]) == [-1, -1, -1, 0, 1, 1, 1, 0]
    assert list(side[8:]) == [-1, -1, -1, 1, 1, 1]
    assert M.select(f[:5], g[:5], tradable[:5]).tolist() == [0] * 5


def test_leg_paths_accounting() -> None:
    """Flat price, no coupon: P&L is minus GC on the dirty price; missing marks carry forward."""
    n_sessions, hold = 15, M.HOLD
    clean = np.full((n_sessions, 1), 99.0)
    clean[4, 0] = np.nan
    marks = {
        "clean": clean,
        "checked": np.ones((n_sessions, 1)),
        "base": np.zeros((n_sessions, 1)),
        "desk": np.full((n_sessions, 1), 5.0),
    }
    rows = pd.DataFrame({"k": [1, 6], "cusip": ["X", "X"], "eod_dirty_px": [100.0, 100.0]}).assign(
        eod_dv01_usd_per_100=0.05
    )
    gc = np.full(n_sessions, 1e-4)
    legs = M.leg_paths(
        rows,
        marks,
        pd.Index(["X"]),
        gc=gc,
        fee=np.zeros((n_sessions, 1)),
        cost_by_bucket={5: 0.1},
        n_sessions=n_sessions,
    )
    assert legs.valid.tolist() == [True, False]  # second row would exit after the last session
    np.testing.assert_allclose(legs.daily[0], np.full(hold, -100 * 1e-4 / 0.05))
    assert legs.cost_in[0] == 0.1
    assert legs.cost_out[0] == 0.1


def test_book_and_stats_signs() -> None:
    """Short legs earn minus the long path and pay the fee; costs land on entry and exit."""
    legs = M.Legs(
        daily=np.full((2, M.HOLD), 0.1),
        fee=np.full((2, M.HOLD), 0.01),
        cost_in=np.array([0.2, 0.2]),
        cost_out=np.array([0.3, 0.3]),
        valid=np.array([True, True]),
    )
    book = M.run_book(np.array([1, -1]), legs, np.array([0, 0]), np.array([0, 0]), 12)
    assert book.gross.sum() == pytest.approx(0.0)
    assert book.fee.sum() == pytest.approx(0.1)
    assert book.cost[0] == pytest.approx(0.4)
    assert book.cost[M.HOLD] == pytest.approx(0.6)


def test_parse_buyback_range_and_buckets() -> None:
    """Buyback maturity text in months; trading buckets by remaining years."""
    assert M.parse_bucket_range("1Mo to 2Y") == (1, 24)
    assert M.parse_bucket_range("7.5Y to 30Y") == (90, 360)
    assert M.parse_bucket_range("null") is None
    years = np.array([1.4, 1.5, 2.99, 3.0, 9.9, 20.0, 30.0, 30.1])
    assert M.trade_bucket(years).tolist() == [-1, 0, 0, 1, 3, 5, 5, -1]


def test_nw_t_matches_iid_for_lag_zero() -> None:
    """With lag 0 the NW t equals mean / (sd / sqrt(n)) with the population variance."""
    x = np.random.default_rng(3).normal(0.1, 1, 500)
    expect = x.mean() / (x.std(ddof=0) / np.sqrt(len(x)))
    assert M.nw_t_lag(x, 0) == pytest.approx(expect)
