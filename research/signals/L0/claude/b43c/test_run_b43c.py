"""Known-answer, no-lookahead, walk-forward and seal tests of the batch 43 screen C."""

import importlib.util
import json
import math
import sys
from datetime import date, time, timedelta
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from ustalpha.config import DATA_DIR
from ustalpha.eval.lookahead import assert_causal

_PATH = Path(__file__).resolve().parent / "run_b43c.py"
_SPEC = importlib.util.spec_from_file_location("run_b43c", _PATH)
assert _SPEC is not None
assert _SPEC.loader is not None
rb = importlib.util.module_from_spec(_SPEC)
sys.modules["run_b43c"] = rb
_SPEC.loader.exec_module(rb)

HAVE_DATA = (DATA_DIR / "panels" / "rates_1m").exists()
HAVE_COST = rb.desk_cost.PRIVATE_FILE.is_file()


# ------------------------------------------------------------------ synthetic grid


def _grid(n: int = 10, start: date = date(2015, 3, 2)) -> rb.Grid:
    days = tuple(start + timedelta(days=i) for i in range(n))
    nr = len(rb.ROOTS)
    rng = np.random.default_rng(1)
    ret = rng.normal(0, 1, (n, nr))
    mark = np.full((n, nr), 100.0)
    return rb.Grid(
        days=days,
        roots=rb.ROOTS,
        ret=ret,
        mark_px=mark,
        prev_px=np.full((n, nr), 100.0),
        dv01=np.full((n, nr), 100.0),  # 1 point = 1 bp of yield per unit
        roll_out=np.zeros((n, nr), dtype=bool),
        inst=np.ones((n, nr), dtype=np.int64),
        mark_ns=np.array([rb.ny_ns(d, time(15)) for d in days], dtype=np.int64),
    )


def _bars(day: date, *pts: tuple[time, float]) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    ts = np.array([rb.ny_ns(day, t) for t, _ in pts], dtype=np.int64)
    return ts, np.ones(len(pts), dtype=np.int64), np.array([p for _, p in pts])


def _event(g: rb.Grid, i: int, tenor: str = "5-Year") -> rb.Event:
    centre, wings = rb.centre_and_wings(tenor, g.days[i - 3])
    return rb.Event(
        eid=0,
        day=g.days[i],
        tenor=tenor,
        close_ns=rb.ny_ns(g.days[i], time(13)),
        centre=centre,
        wings=wings,
    )


# ------------------------------------------------------------------ AUCSECT-1


def test_candidate_ids_are_three_parts() -> None:
    """Candidate ids are exactly <ID>/<arm>/b43c."""
    assert rb.check_candidate_id("AUCSECT-1/H1/b43c") == "AUCSECT-1/H1/b43c"
    assert rb.check_candidate_id("XSROOT-WF-1/H1/b43c")
    for bad in ("AUCSECT-1/H1", "AUCSECT-1/H1/b43c/x", "AUCSECT-1/H1/b43d", "/H1/b43c"):
        with pytest.raises(ValueError, match="bad candidate"):
            rb.check_candidate_id(bad)


def test_trials_file_ids_and_samples() -> None:
    """Every written trial row has a three-part id and a known sample (when the run exists)."""
    path = rb.OUT / "trials.jsonl"
    if not path.exists():
        pytest.skip("no trials.jsonl yet")
    rows = [json.loads(x) for x in path.read_text().splitlines()]
    assert rows
    for r in rows:
        assert len(r["candidate_id"].split("/")) == 3
        assert r["candidate_id"].endswith("/b43c")
        assert r["sample"] in {"development", "validation", "recent"}
        assert r["run_id"] == "claude-r0-20261209"


def test_centre_and_neighbours() -> None:
    """A2 map before and after TN."""
    pre, post = date(2015, 6, 1), date(2017, 6, 1)
    assert rb.centre_and_wings("2-Year", pre) == ("ZT", ("ZF",))
    assert rb.centre_and_wings("5-Year", pre) == ("ZF", ("ZT", "ZN"))
    assert rb.centre_and_wings("7-Year", pre) == ("ZN", ("ZF", "ZB"))
    assert rb.centre_and_wings("10-Year", pre) == ("ZN", ("ZF", "ZB"))
    assert rb.centre_and_wings("7-Year", post) == ("ZN", ("ZF", "TN"))
    assert rb.centre_and_wings("10-Year", post) == ("TN", ("ZN", "ZB"))
    assert rb.centre_and_wings("20-Year", post) == ("ZB", ("TN", "UB"))
    assert rb.centre_and_wings("30-Year", post) == ("UB", ("ZB",))
    assert rb.centre_and_wings("3-Year", post) is None


def test_fly_is_dv01_neutral() -> None:
    """A3 weights sum to zero."""
    for wings in (("ZF",), ("ZT", "ZN")):
        w = rb.fly_weights("ZF" if len(wings) == 2 else "ZT", wings)
        assert math.isclose(sum(w.values()), 0.0, abs_tol=1e-12)


def test_h1_known_answer() -> None:
    """H1 gross = fly of T-2 and T-1 returns plus the stub to C - 5 min; orders and bookings."""
    g = _grid()
    i = 5
    ev = _event(g, i)  # centre ZF, wings ZT and ZN
    prices = {(r, g.days[i]): _bars(g.days[i], (time(12, 54), 101.0)) for r in ("ZF", "ZT", "ZN")}
    b = rb.book_event(g, ev, "H1", prices, frozenset())
    assert isinstance(b, rb.Booked)
    c = {r: g.col(r) for r in ("ZT", "ZF", "ZN")}
    w = {"ZF": -1.0, "ZT": 0.5, "ZN": 0.5}
    for k in (i - 2, i - 1):
        exp = sum(w[r] * g.ret[k, c[r]] for r in w)
        assert math.isclose(b.gross[g.days[k]], exp)
    assert math.isclose(b.gross[g.days[i]], sum(w.values()) * 1.0)  # each stub +1 bp, fly sums 0
    assert len(b.orders) == 6
    assert {o.day for o in b.orders} == {g.days[i - 3], g.days[i]}
    assert all(o.ts < ev.close_ns for o in b.orders)  # H1 never trades at or after the close


def test_h1_stub_uses_price_before_exit_only() -> None:
    """A bar starting at or after C - 5 min is never used by H1 (no peeking at the auction)."""
    g = _grid()
    i = 5
    ev = _event(g, i)
    day = g.days[i]
    prices = {
        (r, day): _bars(day, (time(12, 50), 100.5), (time(12, 55), 150.0), (time(13, 1), 160.0))
        for r in ("ZF", "ZT", "ZN")
    }
    b = rb.book_event(g, ev, "H1", prices, frozenset())
    assert isinstance(b, rb.Booked)
    assert math.isclose(b.segments["T_pre_close"], 0.0, abs_tol=1e-12)  # 100.5 for every leg
    only_late = {(r, day): _bars(day, (time(12, 56), 101.0)) for r in ("ZF", "ZT", "ZN")}
    assert rb.book_event(g, ev, "H1", only_late, frozenset()) == "no_price"


def test_h2_entry_after_close() -> None:
    """H2 enters on a bar starting at/after C; else the first bar in [C+5, C+10); else no trade."""
    day = date(2015, 3, 2)
    c_ns = rb.ny_ns(day, time(13))
    x = c_ns + 5 * rb.MIN_NS
    book = {("ZF", day): _bars(day, (time(12, 58), 100.0), (time(13, 2), 101.0))}
    assert rb.price_before(book, "ZF", day, 1, x, 5 * rb.MIN_NS) == 101.0
    pre_only = {("ZF", day): _bars(day, (time(12, 58), 100.0), (time(13, 6), 102.0))}
    assert math.isnan(rb.price_before(pre_only, "ZF", day, 1, x, 5 * rb.MIN_NS))
    assert rb.price_after(pre_only, "ZF", day, 1, x, 5 * rb.MIN_NS) == 102.0
    g = _grid()
    i = 5
    ev = _event(g, i)
    none = {(r, g.days[i]): _bars(g.days[i], (time(12, 58), 100.0)) for r in ("ZF", "ZT", "ZN")}
    assert rb.book_event(g, ev, "H2", none, frozenset()) == "no_price"


def test_h2_known_answer_and_exclusion() -> None:
    """H2 = reversed fly from C + 5 to T+2; an excluded P&L session drops the event."""
    g = _grid()
    i = 5
    ev = _event(g, i)
    day = g.days[i]
    prices = {(r, day): _bars(day, (time(13, 3), 99.0)) for r in ("ZF", "ZT", "ZN")}
    b = rb.book_event(g, ev, "H2", prices, frozenset())
    assert isinstance(b, rb.Booked)
    c = {r: g.col(r) for r in ("ZT", "ZF", "ZN")}
    w = {"ZF": 1.0, "ZT": -0.5, "ZN": -0.5}
    for k in (i + 1, i + 2):
        assert math.isclose(b.gross[g.days[k]], sum(w[r] * g.ret[k, c[r]] for r in w))
    assert rb.book_event(g, ev, "H2", prices, frozenset({g.days[i + 2]})) == "excluded"
    assert isinstance(rb.book_event(g, ev, "H2", prices, frozenset({g.days[i - 1]})), rb.Booked)


def test_roll_inside_hold_adds_two_orders() -> None:
    """A roll_out mark inside the hold costs one order in each contract (A8)."""
    g = _grid()
    roll = g.roll_out.copy()
    roll[4, g.col("ZF")] = True
    g2 = rb.Grid(**{f: getattr(g, f) for f in g.__dataclass_fields__} | {"roll_out": roll})
    i = 5
    ev = _event(g2, i)
    prices = {(r, g.days[i]): _bars(g.days[i], (time(12, 54), 100.0)) for r in ("ZF", "ZT", "ZN")}
    b = rb.book_event(g2, ev, "H1", prices, frozenset())
    assert isinstance(b, rb.Booked)
    rolls = [o for o in b.orders if o.roll]
    assert len(rolls) == 2
    assert {o.tag for o in rolls} == {"old", "new"}


def test_netting_allocates_netted_cost() -> None:
    """Opposite orders at one time and root net to zero; allocations sum to the netted cost."""

    def mk(eid: int, qty: float, ts: int) -> rb.Booked:
        o = rb.Order(
            eid=eid,
            ts=ts,
            root="ZF",
            tag="new",
            qty=qty,
            day=date(2015, 1, 5),
            roll=False,
            stress_unit=0.1,
        )
        return rb.Booked(
            eid=eid,
            day=date(2015, 1, 5),
            tenor="5-Year",
            centre="ZF",
            gross={},
            segments={},
            orders=[o],
        )

    a, b, c = mk(0, 1.0, 1), mk(1, -1.0, 1), mk(2, 0.5, 2)
    rb.net_costs([a, b, c], cost_fn=lambda _r, q: 0.04 * q)
    assert sum(a.cost.values()) == 0.0
    assert sum(b.cost.values()) == 0.0
    assert math.isclose(sum(c.cost.values()), 0.02)
    assert math.isclose(sum(c.stress.values()), 0.05)


def test_month_end_and_fomc_sessions() -> None:
    """A7 session sets."""
    days = [date(2015, 1, d) for d in (26, 27, 28, 29, 30)] + [date(2015, 2, d) for d in (2, 3, 4)]
    me = rb.month_end_sessions(days)
    assert me == {date(2015, 1, 29), date(2015, 1, 30), date(2015, 2, 3), date(2015, 2, 4)}
    fo = rb.fomc_sessions(days, [date(2015, 1, 28)])
    assert fo == {date(2015, 1, 26), date(2015, 1, 27), date(2015, 1, 28), date(2015, 1, 29)}


def test_floored_t_and_holm() -> None:
    """Floored t never exceeds the iid t of an autocorrelated series; Holm known answer."""
    rng = np.random.default_rng(0)
    x = np.convolve(rng.normal(0.1, 1, 600), np.ones(5), "same")
    assert abs(rb.floored_t(x)) <= abs(rb.iid_t(x)) + 1e-12
    adj = rb.holm({"a": 0.01, "b": 0.04})
    assert math.isclose(adj["a"], 0.02)
    assert math.isclose(adj["b"], 0.04)


# ------------------------------------------------------------------ XSROOT-WF-1


def test_price_features_are_causal() -> None:
    """X3 value and momentum use only returns up to each session (assert_causal)."""
    rng = np.random.default_rng(3)
    idx = pd.date_range("2012-01-02 20:00", periods=700, freq="B", tz="UTC")
    data = pd.DataFrame({"ret": rng.normal(0, 3, len(idx))}, index=idx)
    data.iloc[50, 0] = np.nan  # a roll gap
    assert_causal(lambda d: rb.price_features(d["ret"]), data)


def test_price_features_known_answer() -> None:
    """mom4 is the sum of the last 20 returns."""
    s = pd.Series(np.arange(300, dtype=float))
    f = rb.price_features(s)
    assert math.isclose(f["mom4"].iloc[-1], float(np.arange(280, 300).sum()))
    assert np.isnan(f["mom52"].iloc[258])
    assert np.isfinite(f["mom52"].iloc[259])


def test_asof_is_strictly_before() -> None:
    """A value published at the mark itself is not yet known."""
    t = np.array([10, 20, 30], dtype=np.int64)
    v = np.array([1.0, 2.0, 3.0])
    assert rb.asof_value(t, v, 30) == 2.0
    assert rb.asof_value(t, v, 31) == 3.0
    assert np.isnan(rb.asof_value(t, v, 10))


def test_rank_scale() -> None:
    """X4: ranks to [-1, 1], missing -> 0."""
    out = rb.rank_scale(np.array([3.0, np.nan, 1.0, 2.0]))
    assert np.allclose(out, [1.0, 0.0, -1.0, 0.0])


def test_auction_cycle_counts_announced_only() -> None:
    """X3: an auction not yet announced at F is not 'next'; since counts sessions."""
    g = _grid(20)
    f = 10
    auctions = [(g.days[4], g.days[0]), (g.days[13], g.days[11]), (g.days[15], g.days[9])]
    nxt, since = rb.auction_cycle(g, f, auctions)
    assert nxt == 5.0  # day 13 is not announced by day 10; day 15 is
    assert since == 6.0


def _synthetic_panel(n_weeks: int = 780, n_roots: int = 5) -> rb.Panel:
    rng = np.random.default_rng(7)
    f_days = tuple(date(2010, 1, 8) + timedelta(weeks=j) for j in range(n_weeks))
    end_days = tuple(d + timedelta(weeks=1) for d in f_days)
    week = np.repeat(np.arange(n_weeks), n_roots)
    root = np.tile(np.arange(n_roots), n_weeks)
    feat = rng.uniform(-1, 1, (len(week), len(rb.FEATURES)))
    y = feat[:, 0] * 0.5 + rng.normal(0, 1, len(week))
    return rb.Panel(
        f_days=f_days,
        end_days=end_days,
        f_idx=tuple(range(n_weeks)),
        end_idx=tuple(range(1, n_weeks + 1)),
        week=week,
        root=root,
        raw=feat,
        feat=feat,
        y=y,
        week_ret=rng.normal(0, 1, (n_weeks, 6)),
        first_row_week=0,
    )


def test_train_mask_is_past_only() -> None:
    """X6: every training row's week ended at least 35 days before the test year."""
    p = _synthetic_panel()
    first = next(d for d in p.f_days if d.year == 2016)
    m = rb.train_mask(p, first)
    ends = np.array([p.end_days[j] for j in p.week[m]])
    assert m.any()
    assert (ends <= first - timedelta(days=35)).all()


def test_walk_forward_ignores_future_targets() -> None:
    """X6: changing targets of weeks that end after a year's cutoff leaves that year's forecasts."""
    p = _synthetic_panel()
    hp = {"alpha": 10.0, "depth": 2, "leaf": 20}
    fc, _ = rb.walk_forward(p, p.feat, hp)
    first = next(d for d in p.f_days if d.year == 2016)
    late = np.array([p.end_days[j] > first - timedelta(days=35) for j in p.week])
    y2 = p.y.copy()
    y2[late] = np.random.default_rng(9).normal(0, 50, int(late.sum()))
    p2 = rb.Panel(**{f: getattr(p, f) for f in p.__dataclass_fields__} | {"y": y2})
    fc2, _ = rb.walk_forward(p2, p2.feat, hp)
    in_2016 = np.array([p.f_days[j].year == 2016 for j in p.week])
    assert np.isfinite(fc[in_2016]).all()
    assert np.allclose(fc[in_2016], fc2[in_2016])
    in_2020 = np.array([p.f_days[j].year == 2020 for j in p.week])
    assert not np.allclose(fc[in_2020], fc2[in_2020])  # later years do see those weeks


def test_positions_top_two_bottom_two() -> None:
    """X7: long the two highest, short the two lowest forecasts; DV01-neutral."""
    p = _synthetic_panel(n_weeks=3)
    fc = np.array([0.1, 0.5, -0.2, 0.9, -0.7] * 3)
    pos = rb.positions(p, fc)
    assert list(pos[0, :5]) == [0.0, 1.0, -1.0, 1.0, -1.0]
    assert (pos.sum(axis=1) == 0).all()


def test_placebo_permutes_within_week() -> None:
    """X8: each week keeps its own feature vectors, only their roots change."""
    p = _synthetic_panel(n_weeks=10)
    xp = rb.permute_within_week(p, p.feat, np.random.default_rng(0))
    for j in range(10):
        m = p.week == j
        a = np.sort(p.feat[m], axis=0)
        b = np.sort(xp[m], axis=0)
        assert np.allclose(a, b)
    assert not np.allclose(xp, p.feat)


def test_weekly_index_last_session_of_week() -> None:
    """X1: the last session of each ISO week."""
    days = [date(2015, 1, d) for d in (5, 6, 7, 8, 9, 12, 13, 14, 15)]  # Mon 5 .. Thu 15
    assert rb.weekly_index(days) == [4, 8]


# ------------------------------------------------------------------ seal


def test_note_read_refuses_sealed_dates() -> None:
    """C4: any input row dated 2025-01-01 or later raises."""
    with pytest.raises(ValueError, match="sealed"):
        rb.note_read("x", date(2025, 1, 1))
    rb.note_read("test_input", date(2024, 12, 31))
    assert rb.SEALED_MAX["test_input"] == date(2024, 12, 31)


@pytest.mark.localdata
@pytest.mark.skipif(not HAVE_DATA, reason="local data absent")
def test_seal_on_real_inputs() -> None:
    """Every reader stops before 2025-01-01 (latest date of each input asserted)."""
    g = rb.load_grid()
    assert max(g.days) < rb.SEAL
    auc = rb.load_auctions()
    assert auc["auction_date"].max() < rb.SEAL
    assert rb.load_tff()["report_date"].max() < pd.Timestamp(rb.SEAL, tz="UTC")
    assert max(rb.load_buybacks()) < rb.SEAL
    assert max(rb.load_fomc()) < rb.SEAL
    assert pd.Timestamp(rb.load_oi("ZN")["trade_date"].max()).date() < rb.SEAL
    assert rb.load_second_px("ZN")["session_date"].max() < rb.SEAL
    bars = rb.load_intraday("ZN", (date(2024, 12, 26),))
    assert all(d < rb.SEAL for d in bars)
    assert all(v < rb.SEAL for v in rb.SEALED_MAX.values())
    res = rb.OUT / "results.json"
    if res.exists():
        sealed = json.loads(res.read_text())["sealed_max"]
        assert all(date.fromisoformat(v) < rb.SEAL for v in sealed.values())


@pytest.mark.localdata
@pytest.mark.skipif(not HAVE_COST, reason="private desk table absent")
def test_desk_cost_order_is_monotone_and_floored() -> None:
    """C3: zero for no order, rising with size, never below the 3k cost per bp."""
    for r in rb.ROOTS:
        assert rb.desk_order_bp(r, 0.0) == 0.0
        one = rb.desk_order_bp(r, 1.0)
        assert rb.desk_order_bp(r, 0.5) >= 0.5 * one - 1e-12
        assert rb.desk_order_bp(r, 2.0) >= one
