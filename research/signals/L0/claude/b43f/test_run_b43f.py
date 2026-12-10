"""Known-answer tests of the L0 batch-43 screen F (CASHPANEL-WF-1, walk-forward cash panel).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b43f``. Synthetic data, except the
seal and output tests, which read local FedInvest data or the run's own ``results.json`` and
``trials.jsonl`` when present. Covers the seal, the past-only walk-forward (embargo), causal
features (residual z, as-of supply snapshots, auction clock), ranking, the placebo shuffle, leg
selection and the P&L arithmetic.
"""

import importlib.util
import json
import sys
from datetime import date
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.lookahead import assert_causal


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b43f.py")
    spec = importlib.util.spec_from_file_location("l0b43f_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
HERE = Path(__file__).parent


# ----------------------------------------------------------------------------------------- seal


def test_check_seal_rejects_2025() -> None:
    """Check seal rejects 2025."""
    assert M.check_seal(["2024-12-31", "2020-01-02"]) == date(2024, 12, 31)
    with pytest.raises(M.SealError):
        M.check_seal(["2024-12-31", "2025-01-01"])
    stamps = pd.Series(pd.to_datetime(["2024-12-31", "2025-01-02"]).tz_localize("UTC"))
    with pytest.raises(M.SealError):
        M.check_seal(stamps)


@pytest.mark.localdata
def test_loaded_prices_end_before_seal() -> None:
    """Loaded prices end before seal."""
    try:
        prices, sessions = M.read_prices()
    except (FileNotFoundError, ValueError) as e:
        pytest.skip(f"FedInvest table unavailable: {e}")
    assert sessions.max() < pd.Timestamp("2025-01-01")
    assert prices["date"].max() < pd.Timestamp("2025-01-01")
    assert sessions.min() >= pd.Timestamp("2011-07-01")


def test_results_record_seal() -> None:
    """Results record seal."""
    path = HERE / "results.json"
    if not path.is_file():
        pytest.skip("results.json not written yet")
    result = json.loads(path.read_text())
    assert date.fromisoformat(result["max_date_loaded"]) < date(2025, 1, 1)
    assert result["seal"] == "2025-01-01"


def test_trials_schema() -> None:
    """Trials schema."""
    path = HERE / "trials.jsonl"
    if not path.is_file():
        pytest.skip("trials.jsonl not written yet")
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    assert rows
    for r in rows:
        assert r["candidate_id"] == "CASHPANEL-WF-1/H1/b43f"
        assert len(r["candidate_id"].split("/")) == 3
        assert r["run_id"] == "claude-r1-20261209"
        assert r["sample"] in {"development", "validation"}
        assert r["cost_id"] == "desk-v1"
        assert np.isfinite(r["value"])


# --------------------------------------------------------------------------------- walk-forward


def _sessions() -> pd.DatetimeIndex:
    return pd.bdate_range("2012-01-02", "2016-12-30")


def _year_last(sessions: pd.DatetimeIndex) -> dict[int, int]:
    years = sessions.year.to_numpy()
    return {int(y): int(np.flatnonzero(years == y).max()) for y in np.unique(years)}


def test_train_rows_end_before_test_year_with_embargo() -> None:
    """Train rows end before test year with embargo."""
    sessions = _sessions()
    last = _year_last(sessions)
    pos = np.arange(len(sessions), dtype=np.int64)
    for year in (2014, 2015, 2016):
        mask = M.train_rows(pos, last, year, 0)
        assert mask.any()
        assert (pos[mask] + M.HOLD <= last[year - 1]).all()
        assert (sessions[pos[mask]].year < year).all()
        # the embargo: the last HOLD sessions of year - 1 are not trained on
        assert not mask[last[year - 1] - M.HOLD + 1 : last[year - 1] + 1].any()
        assert mask[last[year - 1] - M.HOLD]


def test_walk_forward_ignores_future_targets_and_features() -> None:
    """Walk forward ignores future targets and features."""
    rng = np.random.default_rng(0)
    sessions = pd.bdate_range("2012-01-02", "2015-12-31")
    last = _year_last(sessions)
    per_day = 6
    pos = np.repeat(np.arange(len(sessions)), per_day)
    x = rng.uniform(-1, 1, size=(len(pos), len(M.FEATURES)))
    y = x[:, 0] + rng.normal(0, 1, len(pos))
    rows = pd.DataFrame({"pos": pos, "target_bp": y})
    panel = SimpleNamespace(rows=rows, sessions=sessions)
    entries = np.arange(len(sessions), dtype=np.int64)[::5]
    kwargs = {"alpha": 10.0, "years": (2015,), "year_last": last, "first": 0, "entries": entries}
    base = M.walk_forward(panel, x=x, **kwargs)
    future = pos + M.HOLD > last[2014]
    y2 = np.where(future, rng.normal(0, 50, len(pos)), y)
    x2 = x.copy()
    x2[future & (sessions[pos].year < 2015)] *= -1
    rows2 = rows.assign(target_bp=y2)
    out = M.walk_forward(SimpleNamespace(rows=rows2, sessions=sessions), x=x2, **kwargs)
    test = np.isfinite(base)
    assert test.sum() > 0
    assert (sessions[pos[test]].year == 2015).all()
    np.testing.assert_allclose(out[test], base[test])


# ------------------------------------------------------------------------------------- features


def test_residual_z_is_causal() -> None:
    """Residual z is causal."""
    rng = np.random.default_rng(1)
    idx = pd.bdate_range("2020-01-01", periods=150)
    wide = pd.DataFrame(rng.normal(0, 1, (150, 4)), index=idx, columns=list("abcd"))

    def fn(frame: pd.DataFrame) -> pd.DataFrame:
        return pd.concat(M.residual_z(frame), axis=1)

    assert_causal(fn, wide)


def test_residual_z_known_answer() -> None:
    """Residual z known answer."""
    idx = pd.bdate_range("2020-01-01", periods=70)
    values = np.r_[np.tile([1.0, -1.0], 34), 0.0, 5.0]
    z = M.residual_z(pd.DataFrame({"a": values}, index=idx))
    # last row: previous 5 = (-1, 1, -1, 1, 0) has mean 0; sd of the previous 60 ~ 1
    prev = values[-61:-1]
    expect = (5.0 - values[-6:-1].mean()) / prev.std(ddof=1)
    assert z["res_z5"]["a"].iloc[-1] == pytest.approx(expect)


def test_asof_lookup_uses_only_usable_snapshots() -> None:
    """Asof lookup uses only usable snapshots."""
    usable = pd.to_datetime(pd.Series(["2020-01-03", "2020-01-03", "2020-01-10"]))
    cusip = pd.Series(["A", "B", "A"])
    value = pd.Series([1.0, 2.0, 3.0])
    days = pd.to_datetime(pd.Series(["2020-01-02", "2020-01-03", "2020-01-09", "2020-01-10"]))
    keys = pd.Series(["A", "B", "B", "B"])
    out = M.asof_lookup(usable, cusip, value, days, keys, absent=0.0)
    assert np.isnan(out[0])  # before the first usable snapshot
    assert out[1] == 2.0
    assert out[2] == 2.0
    assert out[3] == 0.0  # B absent from the latest snapshot
    a = M.asof_lookup(usable, cusip, value, days, pd.Series(["A"] * 4), absent=0.0)
    assert a[2] == 1.0  # the 2020-01-10 snapshot is not yet usable on 2020-01-09
    assert a[3] == 3.0


def test_next_auction_ignores_unannounced_auctions() -> None:
    """Next auction ignores unannounced auctions."""
    days = pd.DatetimeIndex(["2020-03-02"])
    past = ["2019-11-25", "2019-12-23", "2020-01-27", "2020-02-24"]
    announced_past = ["2019-11-20", "2019-12-18", "2020-01-22", "2020-02-19"]
    auc = pd.Series(pd.to_datetime([*past, "2020-03-24"]))
    projected = M.next_auction_days(
        days, auc, pd.Series(pd.to_datetime([*announced_past, "2020-03-19"]))
    )
    # unannounced: last auction 2020-02-24 + median gap of 28 days = 2020-03-23
    assert projected[0] == np.busday_count("2020-03-02", "2020-03-23")
    moved = pd.Series(pd.to_datetime([*past, "2020-03-05"]))
    unannounced = M.next_auction_days(
        days, moved, pd.Series(pd.to_datetime([*announced_past, "2020-03-03"]))
    )
    assert unannounced[0] == projected[0]
    announced = M.next_auction_days(
        days, moved, pd.Series(pd.to_datetime([*announced_past, "2020-03-02"]))
    )
    assert announced[0] == np.busday_count("2020-03-02", "2020-03-05")


def test_rank_unit_maps_to_unit_interval() -> None:
    """Rank unit maps to unit interval."""
    values = pd.Series([3.0, 1.0, 2.0, np.nan, 5.0, 7.0])
    groups = [pd.Series(["d1"] * 4 + ["d2", "d3"]), pd.Series([0] * 6)]
    out = M.rank_unit(values, groups)
    np.testing.assert_allclose(out.to_numpy(), [1.0, -1.0, 0.0, 0.0, 0.0, 0.0])


def test_bucket_and_front_month() -> None:
    """Bucket and front month."""
    np.testing.assert_array_equal(
        M.bucket_of(np.array([1.4, 1.5, 2.99, 3.0, 9.99, 10.0, 25.0, 30.0, 30.1])),
        [-1, 0, 0, 1, 3, 4, 5, 5, -1],
    )
    assert M.front_month(date(2020, 2, 20)) == date(2020, 3, 1)
    assert M.front_month(date(2020, 2, 25)) == date(2020, 6, 1)
    assert M.front_month(date(2020, 12, 1)) == date(2021, 3, 1)


def test_shuffle_within_keeps_date_blocks() -> None:
    """Shuffle within keeps date blocks."""
    dates = np.array([0, 0, 0, 1, 1, 2, 2, 2, 2])
    order = M.shuffle_within(dates, np.random.default_rng(3))
    assert sorted(order.tolist()) == list(range(len(dates)))
    np.testing.assert_array_equal(dates[order], dates)
    with pytest.raises(ValueError, match="sorted"):
        M.shuffle_within(np.array([1, 0]), np.random.default_rng(0))


# ------------------------------------------------------------------------------------ trading


def test_select_legs_top_and_bottom_three() -> None:
    """Select legs top and bottom three."""
    n = 8
    rows = pd.DataFrame(
        {
            "pos": [5] * n + [5] * 5,
            "date": pd.Timestamp("2020-01-03"),
            "cusip": [f"C{i}" for i in range(n + 5)],
            "bucket": [0] * n + [1] * 5,
            "fee_bp": 0.0,
        }
    )
    forecast = np.r_[np.arange(n, dtype=float), np.arange(5, dtype=float)]
    legs = M.select_legs(rows, forecast)
    assert set(legs["bucket"]) == {0}  # bucket 1 has fewer than 6 candidates
    assert set(legs.loc[legs["side"] > 0, "cusip"]) == {"C7", "C6", "C5"}
    assert set(legs.loc[legs["side"] < 0, "cusip"]) == {"C0", "C1", "C2"}


def test_run_book_known_answer() -> None:
    """Run book known answer."""
    nsess = 15
    sessions = pd.bdate_range("2020-01-06", periods=nsess)
    settle = np.busday_offset(sessions.to_numpy(dtype="datetime64[D]"), 1, roll="backward")
    dirty = np.column_stack([100 + 0.1 * np.arange(nsess), np.full(nsess, 100.0)])
    panel = SimpleNamespace(
        sessions=sessions,
        settle=settle,
        cusips=pd.Index(["L", "S"]),
        dirty=dirty,
        dv01=np.full((nsess, 2), 0.05),
        left=np.full((nsess, 2), 10.0),
        years=np.full((nsess, 2), 5.0),
        coupon=np.array([2.0, 2.0]),
        gc=np.zeros(nsess),
    )
    legs = pd.DataFrame(
        {
            "pos": [1, 1],
            "cusip": ["L", "S"],
            "side": [1.0, -1.0],
            "fee_bp": [0.0, 36.0],
            "bucket": 0,
        }
    )
    book = M.run_book(panel, legs, dict.fromkeys((2, 3, 5, 7, 10, 20, 30), 0.5), years=(2020,))
    # long gains 10 sessions x 0.1 price / 0.05 DV01 = 20 bp
    long_gross = book.positions.set_index("cusip").loc["L", "gross_bp"]
    assert long_gross == pytest.approx(20.0)
    # short pays the 36 bp fee on 100 dirty over the financed nights: 36e-4 * 100 * n / 360 / 0.05
    nights = int((settle[11] - settle[1]).astype(int))
    short_gross = book.positions.set_index("cusip").loc["S", "gross_bp"]
    assert short_gross == pytest.approx(-36e-4 * 100 * nights / 360 / 0.05)
    assert book.cost[2020][1] == pytest.approx(1.0)
    assert book.cost[2020][11] == pytest.approx(1.0)
    assert book.gross[2020].sum() == pytest.approx(long_gross + short_gross)
    stats = M.period_stats(book, (2020,))
    assert stats["n_bucket_tranches"] == 1
    assert stats["gross_bp_per_pair"] == pytest.approx((long_gross + short_gross) / M.LEGS)
