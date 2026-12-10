"""Known-answer tests of the L0 batch-49 screen D (CASHPANEL-GP, partial adjustment).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b49d``. Synthetic data, except the
seal and output tests, which read local FedInvest data or the run's own ``results.json`` and
``trials.jsonl`` when present. Covers the seal and the refused post-pass read, the new rule
(partial adjustment known answer, an aim that uses only data up to t, no-trade days, the daily
book arithmetic and costs at the traded size) and, unchanged from b43f, the past-only
walk-forward, causal features, ranking, the placebo shuffle, leg selection and the old book.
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

from ustalpha.eval.desk_cost import DeskCost
from ustalpha.eval.lookahead import assert_causal


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b49d.py")
    spec = importlib.util.spec_from_file_location("l0b49d_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
HERE = Path(__file__).parent


# ----------------------------------------------------------------------------------------- seal


def test_default_span_is_sealed() -> None:
    """The default span ends before the 2025-01-01 seal."""
    assert M.SEALED.end < date(2025, 1, 1)
    assert M.SEALED.seal == date(2025, 1, 1)
    assert M.SEALED.end == date(2024, 12, 31)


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
        assert r["candidate_id"] == "CASHPANELGP-1/H1/b49d"
        assert len(r["candidate_id"].split("/")) == 3
        assert r["candidate_id"].split("/")[0].count("-") == 1
        assert r["run_id"] == "claude-r1-20261210"
        assert r["status"] == "ok"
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


# ----------------------------------------------------------------------------- post-pass read


def test_post_pass_refused_by_default(monkeypatch: pytest.MonkeyPatch) -> None:
    """Without the flag the post-pass stage refuses before reading anything."""

    def no_read(*_: object, **__: object) -> None:
        raise AssertionError("data was read")

    monkeypatch.setattr(M, "read_all", no_read)
    monkeypatch.setattr(M, "prepare", no_read)
    with pytest.raises(M.PostPassRefusedError):
        M.main(["post-pass"])
    with pytest.raises(M.PostPassRefusedError):
        M.post_pass(flag=False)
    with pytest.raises(SystemExit):
        M.main(["run", M.POST_FLAG])


def test_post_pass_refused_without_recorded_pass(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The flag alone is not enough: results.json must record a pass."""

    def no_read(*_: object, **__: object) -> None:
        raise AssertionError("data was read")

    monkeypatch.setattr(M, "prepare", no_read)
    monkeypatch.setattr(M, "OUT", tmp_path)
    with pytest.raises(M.PostPassRefusedError):
        M.main(["post-pass", M.POST_FLAG])
    (tmp_path / "results.json").write_text(json.dumps({"decision": {"pass": False}}))
    with pytest.raises(M.PostPassRefusedError):
        M.post_pass(flag=True)
    (tmp_path / "results.json").write_text(json.dumps({"decision": {"pass": True}}))
    assert M.recorded_pass(tmp_path / "results.json")


# --------------------------------------------------------------------------- the new rule (GP)


def test_partial_adjust_known_answer() -> None:
    """A constant target from t = 0: aim_t = 1 - lam^(t+1); x_t from the recursion."""
    lam = 0.5 ** (1 / 10)
    w = np.ones((4, 1))
    aim, x = M.partial_adjust(w)
    np.testing.assert_allclose(aim[:, 0], 1 - lam ** np.arange(1, 5))
    expect = []
    h = 0.0
    for a in 1 - lam ** np.arange(1, 5):
        h += 0.10 * (a - h)
        expect.append(h)
    np.testing.assert_allclose(x[:, 0], expect)
    # first two values by hand: aim_0 = 1 - 2^-0.1, x_0 = 0.1 aim_0
    assert aim[0, 0] == pytest.approx(0.0669670084631926)
    assert x[0, 0] == pytest.approx(0.00669670084631926)
    assert x[1, 0] == pytest.approx(0.00669670084631926 + 0.1 * (1 - lam**2 - 0.00669670084631926))
    # the aim's half-life is 10 sessions: an impulse decays to half after 10 steps
    impulse = np.zeros((12, 1))
    impulse[0] = 1.0
    a2, _ = M.partial_adjust(impulse)
    assert a2[10, 0] / a2[0, 0] == pytest.approx(0.5)


def test_aim_and_book_use_only_data_up_to_t() -> None:
    """Changing w* after t leaves aim and x up to t unchanged."""
    rng = np.random.default_rng(5)
    w = rng.choice([-1.0, 0.0, 1.0], size=(60, 7))
    aim, x = M.partial_adjust(w)
    for t in (0, 10, 30, 58):
        w2 = w.copy()
        w2[t + 1 :] = rng.normal(0, 9, size=w2[t + 1 :].shape)
        aim2, x2 = M.partial_adjust(w2)
        np.testing.assert_array_equal(aim2[: t + 1], aim[: t + 1])
        np.testing.assert_array_equal(x2[: t + 1], x[: t + 1])

    def fn(frame: pd.DataFrame) -> pd.DataFrame:
        a, h = M.partial_adjust(frame.to_numpy())
        return pd.DataFrame(np.hstack([a, h]), index=frame.index)

    idx = pd.bdate_range("2020-01-01", periods=60)
    assert_causal(fn, pd.DataFrame(w, index=idx))


def test_frozen_sessions_do_not_trade() -> None:
    """On a frozen (OPS-1 buyback) session x is unchanged; the aim still updates."""
    w = np.ones((5, 2))
    frozen = np.array([False, False, True, False, False])
    aim, x = M.partial_adjust(w, frozen)
    aim0, _ = M.partial_adjust(w)
    np.testing.assert_allclose(aim, aim0)
    np.testing.assert_array_equal(x[2], x[1])
    np.testing.assert_allclose(x[3], x[2] + 0.1 * (aim[3] - x[2]))


def test_target_grid() -> None:
    """w* is +1 on longs and -1 on shorts of the session."""
    legs = pd.DataFrame({"pos": [0, 0, 2], "cusip": ["A", "B", "A"], "side": [1.0, -1.0, -1.0]})
    w = M.target_grid(3, pd.Index(["A", "B", "C"]), legs)
    np.testing.assert_array_equal(w, [[1, -1, 0], [0, 0, 0], [-1, 0, 0]])
    with pytest.raises(ValueError, match="CUSIP"):
        M.target_grid(3, pd.Index(["A"]), legs)


def _models(c1: float, c2: float) -> dict[str, DeskCost]:
    return {f"UST{b}YR": DeskCost(f"UST{b}YR", c1, c2, 1.0, 10.0) for b in (2, 3, 5, 7, 10, 20, 30)}


def test_order_cost_at_traded_size() -> None:
    """Cost = units x (c1 + c2 x 3 units) of the bucket's line; refused above the fitted max."""
    models = _models(0.2, 0.01)
    units = np.array([0.0, 0.1, 1.0, -0.5])
    out = M.order_cost_units(models, np.array([5, 5, 10, 2]), units)
    np.testing.assert_allclose(out, [0.0, 0.1 * (0.2 + 0.003), 1.0 * 0.23, 0.5 * 0.215])
    with pytest.raises(ValueError, match="fitted size"):
        M.order_cost_units(models, np.array([5]), np.array([4.0]))


def test_run_gp_book_known_answer() -> None:
    """P&L of x_t over t -> t+1, short fee on shorts, costs on |x_t - x_{t-1}|."""
    nsess = 6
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
    fee = np.zeros((nsess, 2))
    fee[:, 1] = 36.0
    returns = M.unit_returns(panel, fee)
    np.testing.assert_allclose(returns.move[:, 0], 2.0)  # 0.1 price / 0.05 DV01
    np.testing.assert_allclose(returns.move[:, 1], 0.0)
    w = np.zeros((nsess, 2))
    w[:, 0], w[:, 1] = 1.0, -1.0
    frozen = np.zeros(nsess, dtype=bool)
    book = M.run_gp_book(panel, returns, w, frozen, _models(0.2, 0.0))
    _, x = M.partial_adjust(w)
    nights = np.diff(settle.astype("datetime64[D]").astype(np.int64)).astype(float)
    expect = x[:-1, 0] * 2.0 - (-x[:-1, 1]) * 36e-4 * 100 * nights / 360 / 0.05
    assert book.gross[0] == 0.0
    np.testing.assert_allclose(book.gross[1:], expect)
    trade = np.abs(np.diff(x, axis=0, prepend=0.0)).sum(axis=1)
    np.testing.assert_allclose(book.cost, 0.2 * trade)
    np.testing.assert_allclose(book.traded, trade)
    np.testing.assert_allclose(book.held, np.abs(x).sum(axis=1))
    assert book.missing == 0
    stats = M.gp_stats(book, sessions, (2020,))
    assert stats["n_days"] == nsess
    assert stats["net_usd_total"] == pytest.approx((book.gross - book.cost).sum() * 3000)


def test_run_gp_book_missing_mark_earns_zero() -> None:
    """A held position whose next mark is missing earns 0 and is counted."""
    nsess = 4
    sessions = pd.bdate_range("2020-01-06", periods=nsess)
    settle = np.busday_offset(sessions.to_numpy(dtype="datetime64[D]"), 1, roll="backward")
    dirty = np.array([[100.0], [100.1], [np.nan], [100.3]])
    panel = SimpleNamespace(
        sessions=sessions,
        settle=settle,
        cusips=pd.Index(["L"]),
        dirty=dirty,
        dv01=np.full((nsess, 1), 0.05),
        left=np.full((nsess, 1), 10.0),
        years=np.full((nsess, 1), 5.0),
        coupon=np.array([2.0]),
        gc=np.zeros(nsess),
    )
    returns = M.unit_returns(panel, np.zeros((nsess, 1)))
    book = M.run_gp_book(
        panel, returns, np.ones((nsess, 1)), np.zeros(nsess, dtype=bool), _models(0.0, 0.0)
    )
    assert book.missing == 2  # t=1 -> 2 (next missing) and t=2 -> 3 (this mark missing)
    assert book.gross[2] == 0.0
    assert book.gross[3] == 0.0
