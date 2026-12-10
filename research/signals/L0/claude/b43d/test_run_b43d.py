"""Known-answer tests of the L0 batch-43 screen D (``run_b43d.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b43d -q``. Synthetic data except the
``localdata`` seal test of the written results. Covered: the seal guard, the AUCSECT-1 fly legs and
centre mapping, event P&L on the entry contract, exclusions, netting before cost, causality of the
XSROOT-WF-1 features (``assert_causal``), as-of joins, the walk-forward past-only training set, the
placebo permutation, the book's leg choice, Holm and the floored t.
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

from ustalpha.eval.desk_cost import DeskCost
from ustalpha.eval.lookahead import assert_causal


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b43d.py"
    spec = importlib.util.spec_from_file_location("l0b43d_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
HERE = Path(__file__).resolve().parent


def _fake_costs() -> dict[str, DeskCost]:
    # synthetic numbers, not the desk table
    return {
        r: DeskCost(name=r, c1_bp=0.01, c2_bp_per_k=0.0, dv01_min_k=0.5, dv01_max_k=20.0)
        for r in R.ROOTS
    }


def _cal(n: int, start: date = date(2017, 3, 6)) -> object:
    days = [
        start + timedelta(days=i) for i in range(n * 2) if (start + timedelta(days=i)).weekday() < 5
    ]
    return R.Calendar(days=tuple(days[:n]))


# ------------------------------------------------------------------ seal


def test_seal_guard_raises_on_2025_and_returns_latest() -> None:
    """Seal guard raises on 2025 and returns latest."""
    assert R.check_seal([date(2024, 12, 31), date(2020, 1, 1)], "x") == date(2024, 12, 31)
    with pytest.raises(R.SealError):
        R.check_seal([date(2024, 12, 31), date(2025, 1, 1)], "x")
    with pytest.raises(R.SealError):
        R.check_seal([pd.Timestamp("2025-01-02", tz="UTC")], "x")


@pytest.mark.localdata
def test_written_results_loaded_before_seal() -> None:
    """Every input's latest loaded date in results.json is before 2025-01-01."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    latest = [date.fromisoformat(v) for v in res["loaded_through"].values()]
    assert latest
    assert max(latest) < R.SEAL


# ------------------------------------------------------------------ AUCSECT-1


def test_centre_mapping_and_tn_switch() -> None:
    """Centre mapping and TN switch."""
    assert R.centre_root("3-Year", date(2018, 1, 1)) is None
    assert R.centre_root("10-Year", date(2015, 12, 1)) == "ZN"
    assert R.centre_root("10-Year", date(2016, 2, 1)) == "TN"
    assert R.centre_root("20-Year", date(2021, 1, 1)) == "ZB"


def test_fly_legs_are_dv01_neutral_with_listed_neighbours() -> None:
    """Fly legs are DV01-neutral with listed neighbours."""
    pre, post = date(2015, 6, 1), date(2020, 6, 1)
    assert R.fly_legs("ZT", post) == [("ZT", -1.0), ("ZF", 1.0)]
    assert R.fly_legs("UB", post) == [("UB", -1.0), ("ZB", 1.0)]
    assert R.fly_legs("ZF", post) == [("ZF", -1.0), ("ZT", 0.5), ("ZN", 0.5)]
    assert R.fly_legs("ZN", pre) == [("ZN", -1.0), ("ZF", 0.5), ("ZB", 0.5)]
    assert R.fly_legs("TN", post) == [("TN", -1.0), ("ZN", 0.5), ("ZB", 0.5)]
    assert R.fly_legs("ZB", post) == [("ZB", -1.0), ("TN", 0.5), ("UB", 0.5)]
    for c in R.ROOTS:
        assert math.isclose(sum(s for _, s in R.fly_legs(c, post)), 0.0)


def _prices(cal: object, marks: dict[tuple[date, int, int], float]) -> object:
    front = {(r, d): i for i, r in enumerate(R.ROOTS, start=1) for d in cal.days}
    dv01 = {(r, d): 5.0 for r in R.ROOTS for d in cal.days}
    return R.Prices(px=marks, front=front, dv01=dv01, root_of={})


def test_event_pnl_books_daily_on_entry_contract() -> None:
    """Event P&L books daily on the entry contract (short centre ZT, long ZF)."""
    cal = _cal(6)
    d = cal.days
    spec = R.EventSpec(
        t=d[3],
        term="2-Year",
        centre="ZT",
        entry=(d[0], R.M1500),
        exit=(d[3], 12 * 60 + 55),
        legs=(("ZT", -1.0), ("ZF", 1.0)),
    )
    zt, zf = 1, 2
    marks = {
        (d[0], R.M1500, zt): 100.0,
        (d[1], R.M1500, zt): 100.1,
        (d[2], R.M1500, zt): 100.1,
        (d[3], 775, zt): 100.0,
        (d[0], R.M1500, zf): 100.0,
        (d[1], R.M1500, zf): 100.0,
        # d[2] ZF 15:00 missing: its move books on the next mark
        (d[3], 775, zf): 100.2,
    }
    res = R.evaluate_event(spec, cal, _prices(cal, marks))
    assert res is not None
    # yield bp per point = 100 / 5 = 20
    assert math.isclose(res.daily_gross[d[1]], -0.1 * 20)
    assert math.isclose(res.daily_gross[d[3]], 0.1 * 20 + 0.2 * 20)
    assert math.isclose(res.gross, 0.0 * 20 + 0.2 * 20)
    marks.pop((d[3], 775, zf))
    assert R.evaluate_event(spec, cal, _prices(cal, marks)) is None


def test_exclusion_month_end_and_fomc() -> None:
    """An event touching a month's last two sessions or an FOMC window is dropped."""
    cal = R.Calendar(days=tuple(pd.bdate_range("2017-03-20", "2017-04-12").date))
    me = cal.month_end_last2()
    assert date(2017, 3, 30) in me
    assert date(2017, 3, 31) in me
    assert date(2017, 3, 29) not in me
    spec = R.EventSpec(
        t=date(2017, 3, 29),
        term="7-Year",
        centre="ZN",
        entry=(date(2017, 3, 24), R.M1500),
        exit=(date(2017, 3, 29), 775),
        legs=(),
    )
    assert R.excluded_reason(spec, cal, me, set(), set()) is None
    spec2 = R.EventSpec(
        t=date(2017, 3, 30),
        term="7-Year",
        centre="ZN",
        entry=(date(2017, 3, 27), R.M1500),
        exit=(date(2017, 3, 30), 775),
        legs=(),
    )
    assert R.excluded_reason(spec2, cal, me, set(), set()) == "month_end"
    fomc = cal.around([date(2017, 3, 27)], 2, 1)
    assert R.excluded_reason(spec, cal, me, fomc, set()) == "fomc"


def test_netting_before_cost_and_cost_sharing() -> None:
    """Opposite orders on one contract at one clock net to zero cost; un-netted cost stays."""
    day = date(2017, 3, 6)
    key = (day, R.M1500, 7)
    a = R.EventResult(spec=None, gross=0.0, daily_gross={}, orders=[(key, "ZF", 0.5)], stress=0.0)
    b = R.EventResult(spec=None, gross=0.0, daily_gross={}, orders=[(key, "ZF", -0.5)], stress=0.0)
    c = R.EventResult(spec=None, gross=0.0, daily_gross={}, orders=[(key, "ZF", 1.0)], stress=0.0)
    book = R.CostBook(models=_fake_costs())
    R.apply_netted_costs([a, b], book)
    assert a.cost == 0.0
    assert b.cost == 0.0
    assert math.isclose(a.cost_rt_unnetted, 0.5 * 0.01)
    R.apply_netted_costs([a, c], book)
    # net 1.5 shares, cost 1.5 * 0.01, split 1:2
    assert math.isclose(a.cost, 1.5 * 0.01 / 3)
    assert math.isclose(c.cost, 1.5 * 0.01 * 2 / 3)


def test_cost_clip_counted() -> None:
    """Order sizes outside the fitted range are clipped and counted."""
    book = R.CostBook(models=_fake_costs())
    book.order_bp("ZN", 10.0)  # 30k > 20k
    assert book.clips["ZN"] == 1


# ------------------------------------------------------------------ XSROOT-WF-1 causality


def _weekly(n: int = 120, seed: int = 3) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    idx = pd.date_range("2012-01-06", periods=n, freq="W-FRI", tz="UTC")
    return pd.DataFrame(rng.normal(size=(n, 3)), index=idx, columns=["ZT", "ZF", "ZN"])


def test_momentum_is_causal() -> None:
    """Momentum uses only weeks closed by the rebalance."""
    assert_causal(lambda f: R.momentum(f, 4), _weekly(), cut_points=6)
    assert_causal(lambda f: R.momentum(f, 13), _weekly(), cut_points=6)


def test_value_is_causal() -> None:
    """Value uses only weeks closed by the rebalance."""
    assert_causal(R.value, _weekly(), cut_points=6)


def test_centred_rank_is_rowwise_and_neutral_for_missing() -> None:
    """Centred rank is row-wise in [-0.5, 0.5], missing -> 0."""
    f = pd.DataFrame({"a": [1.0, 5.0], "b": [2.0, np.nan], "c": [3.0, 1.0]})
    r = R.centred_rank(f)
    assert r.loc[0].tolist() == [-0.5, 0.0, 0.5]
    assert r.loc[1].tolist() == [0.5, 0.0, -0.5]
    assert_causal(R.centred_rank, _weekly(), cut_points=4)


def test_asof_values_ignore_rows_known_after_cutoff() -> None:
    """As-of join never uses a value published after 15:00 New York of the date."""
    d = date(2019, 3, 1)  # 15:00 EST = 20:00 UTC
    known = pd.DataFrame(
        {
            "known_at": pd.to_datetime(
                ["2019-02-28 18:00", "2019-03-01 19:59", "2019-03-01 20:01"], utc=True
            ),
            "v": [1.0, 2.0, 3.0],
        }
    )
    assert R.asof_values(known, [d], ["v"]).loc[d, "v"] == 2.0
    assert math.isnan(R.asof_values(known.iloc[2:], [d], ["v"]).loc[d, "v"])


# ------------------------------------------------------------------ walk-forward


def _panel(n_weeks: int = 400, n_roots: int = 5, seed: int = 1) -> object:
    rng = np.random.default_rng(seed)
    start = date(2012, 1, 6)
    entries = [start + timedelta(weeks=k) for k in range(n_weeks)]
    e = np.array([d for d in entries for _ in range(n_roots)], dtype=object)
    x = np.array([d + timedelta(weeks=1) for d in entries for _ in range(n_roots)], dtype=object)
    root = np.array(list(R.ROOTS[:n_roots]) * n_weeks, dtype=object)
    feats = rng.uniform(-0.5, 0.5, size=(e.size, len(R.FEATURES)))
    y = feats[:, 0] * 2.0 + rng.normal(size=e.size)
    return R.Panel(entry=e, exit=x, root=root, x=feats, target=y, ret_traded=y.copy())


def test_train_mask_respects_embargo() -> None:
    """Every training week exits at least 35 days before the first test entry."""
    p = _panel()
    first = date(2016, 1, 1)
    m = R.train_mask(p.exit, first)
    assert m.any()
    assert all(x <= first - timedelta(days=35) for x in p.exit[m])
    assert not any(e >= first for e in p.entry[m])


def test_walk_forward_uses_past_only() -> None:
    """Corrupting targets after the training cut leaves a year's forecasts unchanged."""
    p = _panel()
    hp = R.Hyper(alpha=10.0, depth=2, leaf=50)
    pred, _ = R.walk_forward(p, p.x, hp, (2016,))
    te = np.array([e.year == 2016 for e in p.entry])
    first = min(p.entry[te])
    future = np.array([x > first - timedelta(days=35) for x in p.exit])
    y2 = p.target.copy()
    y2[future] = 1e6
    p2 = R.Panel(entry=p.entry, exit=p.exit, root=p.root, x=p.x, target=y2, ret_traded=y2)
    pred2, _ = R.walk_forward(p2, p.x, hp, (2016,))
    np.testing.assert_allclose(pred[te], pred2[te])
    assert np.isnan(pred[~te]).all()


def test_zscore_by_date_constant_is_zero() -> None:
    """A constant forecast within a date scores zero."""
    e = np.array([date(2020, 1, 3)] * 3 + [date(2020, 1, 10)] * 3, dtype=object)
    z = R.zscore_by_date(np.array([1.0, 1.0, 1.0, 1.0, 2.0, 3.0]), e)
    assert np.allclose(z[:3], 0.0)
    assert math.isclose(z[5], -z[3])
    assert z[4] == 0.0


def test_permutation_stays_inside_dates() -> None:
    """The placebo permutes feature rows only across roots of the same date."""
    p = _panel(n_weeks=10)
    xp = R.permute_within_dates(p.x, p.entry, np.random.default_rng(0))
    for d in set(p.entry):
        m = p.entry == d
        assert sorted(map(tuple, xp[m])) == sorted(map(tuple, p.x[m]))
    assert not np.allclose(xp, p.x)


def test_book_goes_long_top_two_short_bottom_two() -> None:
    """The book is long the two highest and short the two lowest forecasts at share 1/2."""
    d = date(2020, 1, 3)
    roots = np.array(R.ROOTS[:5], dtype=object)
    ret = np.array([1.0, 2.0, 3.0, 4.0, 5.0])
    p = R.Panel(
        entry=np.array([d] * 5, dtype=object),
        exit=np.array([d + timedelta(weeks=1)] * 5, dtype=object),
        root=roots,
        x=np.zeros((5, len(R.FEATURES))),
        target=ret - ret.mean(),
        ret_traded=ret,
    )
    pred = np.array([0.1, 0.2, 0.3, 0.4, 0.5])
    fronts = {(r, d): i for i, r in enumerate(R.ROOTS)}
    dv01 = {(r, d): 5.0 for r in R.ROOTS}
    book = R.run_book(p, pred, R.CostBook(models=_fake_costs()), fronts, dv01)
    assert math.isclose(book.gross[0], 0.5 * (5 + 4) - 0.5 * (1 + 2))
    assert math.isclose(book.gross[0] - book.net[0], 4 * 2 * 0.5 * 0.01)
    assert book.net_netted[0] == pytest.approx(book.gross[0] - 4 * 0.5 * 0.01)


# ------------------------------------------------------------------ statistics


def test_holm_and_floored_t() -> None:
    """Holm and floored t."""
    h = R.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert math.isclose(h["a"], 0.03)
    assert math.isclose(h["c"], 0.06)
    assert math.isclose(h["b"], 0.06)
    x = np.array([1.0, -1.0] * 50) + 0.1
    t = R.floored_t(x)
    assert t <= 0.1 / (np.std(x, ddof=1) / math.sqrt(x.size)) + 1e-12
    assert math.isnan(R.floored_t(np.zeros(10)))
