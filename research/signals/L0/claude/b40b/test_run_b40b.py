"""Known-answer tests of the L0 batch-40 screen B (QEPOST-1R and STRIPNET-1 S1 on 2011-2017).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b40b``. Synthetic data, except the
output tests, which read the run's own ``results.json`` and ``trials.jsonl`` when present. The
batch-35 tests are kept (the code is batch 35's); the batch-40 tests cover the reverse switch,
the event clock (no lookahead), the CTD proxy and the early-close rule.
"""

import importlib.util
import json
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace

import numpy as np
import pandas as pd
import pytest

from ustalpha.cashrv import windows


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b40b.py")
    spec = importlib.util.spec_from_file_location("l0b40b_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
HERE = Path(__file__).parent


def _quotes(rows: list[tuple[str, date, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cusip": [r[0] for r in rows],
            "maturity": [r[1] for r in rows],
            "mod_duration": [r[2] for r in rows],
        }
    )


# ------------------------------------------------------------------------------------ QEEDGE-1


def _edge(side: str, **kw: object) -> object:
    base = {
        "op_day": date(2020, 6, 1),
        "edge": date(2025, 6, 30),
        "side": side,
        "blocked": (),
        "prior_e": frozenset(),
        "width": 1,
    }
    base.update(kw)
    return M.EdgeSpec(**base)


def test_edge_lower_inside_and_outside_nearest() -> None:
    """Edge lower inside and outside nearest."""
    q = _quotes(
        [
            ("IN_NEAR", date(2025, 7, 15), 4.6),
            ("IN_FAR", date(2025, 12, 15), 4.9),
            ("IN_OUT_OF_SPAN", date(2026, 3, 1), 5.0),
            ("OUT_NEAR", date(2025, 6, 15), 4.5),
            ("OUT_FAR", date(2025, 1, 15), 4.2),
            ("OUT_OF_SPAN", date(2024, 12, 1), 4.1),
        ]
    )
    legs = M.edge_legs(_edge("lo"), q, frozenset())
    assert [(p.cusip, p.sign, p.share) for p in legs] == [
        ("IN_NEAR", 1, 1.0),
        ("OUT_NEAR", -1, 1.0),
    ]


def test_edge_upper_respects_blocked_ranges_and_prior_exclusions() -> None:
    """Edge upper respects blocked ranges and prior exclusions."""
    q = _quotes(
        [
            ("IN_A", date(2025, 6, 30), 4.6),
            ("IN_B", date(2025, 5, 31), 4.5),
            ("OUT_BLOCKED", date(2025, 7, 31), 4.7),
            ("OUT_OK", date(2025, 11, 15), 4.9),
        ]
    )
    spec = _edge(
        "hi",
        blocked=((date(2025, 7, 1), date(2025, 8, 31)),),
        prior_e=frozenset({"IN_A"}),
    )
    legs = M.edge_legs(spec, q, frozenset())
    assert [p.cusip for p in legs] == ["IN_B", "OUT_OK"]
    assert M.edge_legs(spec, q, frozenset({"OUT_OK"})) == "no_outside"


def test_edge_two_sided_needs_two_each_and_halves() -> None:
    """Edge two sided needs two each and halves."""
    q = _quotes(
        [
            ("I1", date(2025, 7, 1), 4.6),
            ("I2", date(2025, 8, 1), 4.7),
            ("O1", date(2025, 6, 1), 4.5),
            ("O2", date(2025, 5, 1), 4.4),
        ]
    )
    legs = M.edge_legs(_edge("lo", width=2), q, frozenset())
    assert sorted((p.cusip, p.sign, p.share) for p in legs) == [
        ("I1", 1, 0.5),
        ("I2", 1, 0.5),
        ("O1", -1, 0.5),
        ("O2", -1, 0.5),
    ]
    assert M.edge_legs(_edge("lo", width=2), q.iloc[:3], frozenset()) == "no_outside"


# ------------------------------------------------------------------------------------ QEPOST-1


class _Book:
    def __init__(self, outstanding: dict[str, float]) -> None:
        self._out = outstanding

    def outstanding(self, cusip: str, day: date) -> float:
        return self._out.get(cusip, 0.0)


def test_heavy_top_third_and_share_floor() -> None:
    """Heavy top third and share floor."""
    rows = pd.DataFrame(
        {
            "cusip": ["A", "B", "C", "D", "E", "F", "X"],
            "inclusionIndicator": ["I", "I", "I", "I", "I", "I", "E"],
            "par": [10.0, 8.0, 0.4, 0.0, 0.0, 6.0, np.nan],
        }
    )
    book = _Book(dict.fromkeys("ABCDEFX", 1000.0))
    heavy, zeros = M.heavy_and_zero(rows, book, date(2020, 1, 2))
    # six included, top third = 2 (A 1.0%, B 0.8%); F 0.6% is third; C below the floor
    assert heavy == ["A", "B"]
    assert zeros == ["D", "E"]


def test_post_pairs_nearest_zero_within_a_year_and_twins() -> None:
    """Post pairs nearest zero within a year and twins."""
    q = _quotes(
        [
            ("H", date(2026, 5, 15), 5.0),
            ("Z_TWIN", date(2026, 5, 15), 5.0),
            ("Z_NEAR", date(2026, 6, 15), 5.1),
            ("Z_FAR", date(2028, 5, 15), 7.0),
        ]
    )
    spec = M.PostSpec(
        op_day=date(2020, 1, 2), heavy="H", zeros=("Z_NEAR", "Z_FAR", "Z_TWIN"), twin_only=False
    )
    legs = M.post_legs(spec, q, frozenset())
    assert [(p.cusip, p.sign) for p in legs] == [("H", 1), ("Z_TWIN", -1)]
    legs = M.post_legs(spec, q, frozenset({"Z_TWIN"}))
    assert legs[1].cusip == "Z_NEAR"
    twin = M.PostSpec(op_day=date(2020, 1, 2), heavy="H", zeros=("Z_NEAR",), twin_only=True)
    assert M.post_legs(twin, q, frozenset()) == "no_zero_pair"
    far = M.PostSpec(op_day=date(2020, 1, 2), heavy="H", zeros=("Z_FAR",), twin_only=False)
    assert M.post_legs(far, q, frozenset()) == "no_zero_pair"
    assert M.post_legs(spec, q, frozenset({"H"})) == "heavy_excluded"


# ---------------------------------------------------------------------------------- STRIPNET-1


def test_net_stripping_drops_reopened_and_new_months() -> None:
    """Net stripping drops reopened and new months."""
    mspd = pd.DataFrame(
        {
            "month": pd.PeriodIndex(
                ["2019-01", "2019-02", "2019-03", "2019-02", "2019-03"], freq="M"
            ),
            "cusip": ["A", "A", "A", "B", "B"],
            "outstanding": [100.0, 100.0, 120.0, 50.0, 50.0],
            "stripped": [10.0, 11.0, 13.0, 5.0, 4.0],
        }
    )
    ns = M.net_stripping(mspd)
    assert ns.loc[pd.Period("2019-02", "M"), "A"] == pytest.approx(0.01)
    assert math.isnan(ns.loc[pd.Period("2019-03", "M"), "A"])  # reopened in March
    assert math.isnan(ns.loc[pd.Period("2019-02", "M"), "B"])  # new in February
    assert ns.loc[pd.Period("2019-03", "M"), "B"] == pytest.approx(-0.02)


def test_strip_twins_need_gap() -> None:
    """Strip twins need gap."""
    day = date(2019, 1, 9)
    q = _quotes([("A", date(2031, 2, 15), 10.0), ("B", date(2031, 2, 15), 9.0)])
    spec = M.StripSpec(month=date(2018, 12, 31), twins=(("A", 0.004), ("B", -0.002)))
    legs = M.strip_legs(spec, q, frozenset(), day)
    assert [(p.cusip, p.sign) for p in legs] == [("A", 1), ("B", -1)]
    small = M.StripSpec(month=date(2018, 12, 31), twins=(("A", 0.003), ("B", 0.0)))
    assert M.strip_legs(small, q, frozenset(), day) == "twin_gap"


def test_strip_universe_needs_five_years() -> None:
    """Strip universe needs five years."""
    day = date(2019, 1, 9)
    q = _quotes(
        [
            ("S", date(2022, 1, 15), 2.8),
            ("L", date(2021, 1, 15), 1.9),
            ("H", date(2023, 1, 15), 3.7),
        ]
    )
    spec = M.StripSpec(month=date(2018, 12, 31), cusip="S", sign=1, signal=0.01)
    assert M.strip_legs(spec, q, frozenset(), day) == "universe"


# ------------------------------------------------------------------------------------ brackets


def test_maturity_bracket_weights_and_ties() -> None:
    """Maturity bracket weights and ties."""
    day = date(2020, 1, 2)
    q = _quotes(
        [
            ("T", date(2027, 5, 15), 7.0),
            ("L2", date(2027, 2, 15), 6.6),
            ("L1", date(2027, 2, 15), 6.8),
            ("H", date(2027, 8, 15), 7.4),
        ]
    )
    pair = M.bracket_pair(q, date(2027, 5, 15), 7.0, frozenset({"T"}), day)
    lo, hi = pair
    assert (lo.cusip, hi.cusip) == ("L1", "H")
    assert lo.share * 6.8 + hi.share * 7.4 == pytest.approx(7.0)
    assert lo.share + hi.share == pytest.approx(1.0)
    q2 = _quotes([("L", date(2027, 2, 15), 7.2), ("H", date(2027, 8, 15), 7.4)])
    assert M.bracket_pair(q2, date(2027, 5, 15), 7.0, frozenset(), day) == "bracket_duration"


def test_duration_bracket_skips_same_maturity() -> None:
    """Duration bracket skips same maturity."""
    day = date(2020, 1, 2)
    q = _quotes(
        [
            ("TWIN", date(2027, 5, 15), 6.9),
            ("A", date(2030, 5, 15), 6.5),
            ("B", date(2026, 5, 15), 7.5),
        ]
    )
    lo, hi = M.bracket_pair(q, date(2027, 5, 15), 7.0, frozenset(), day, "duration")
    assert (lo.cusip, hi.cusip) == ("A", "B")


# ------------------------------------------------------------------------------- calendar, P&L


def test_nth_session_of_month() -> None:
    """Nth session of month."""
    days = [date(2019, 1, 31)] + [date(2019, 2, d) for d in (1, 4, 5, 6, 7, 8, 11)]
    assert days[M.nth_session_of_month(days, 2019, 2, 6)] == date(2019, 2, 8)
    assert M.nth_session_of_month(days, 2019, 2, 8) is None
    assert M.nth_session_of_month(days, 2019, 3, 1) is None


def test_on_the_runs_keep_previous_until_issue() -> None:
    """On the runs keep previous until issue."""
    book = M.AuctionBook(
        nominal=pd.DataFrame(),
        maturity={},
        by_cusip={},
        new_issues={
            10: (
                (date(2019, 1, 9), date(2019, 1, 15), "OLD"),
                (date(2019, 2, 13), date(2019, 2, 15), "NEW"),
            )
        },
    )
    assert book.on_the_runs(date(2019, 2, 1)) == frozenset({"OLD"})
    assert book.on_the_runs(date(2019, 2, 14)) == frozenset({"OLD", "NEW"})
    assert book.on_the_runs(date(2019, 2, 15)) == frozenset({"NEW"})


def test_joint_marks_carry_previous() -> None:
    """Joint marks carry previous."""
    out = M.joint_marks(np.asarray([0.0, 1.0, 5.0, 2.0]), np.asarray([True, True, False, True]))
    assert list(out) == [0.0, 1.0, 1.0, 2.0]


def test_cluster_t_matches_cluster_means_when_balanced() -> None:
    """Cluster t matches cluster means when balanced."""
    values = np.asarray([1.0, 1.2, -0.4, -0.2, 2.0, 2.2])
    groups = ["a", "a", "b", "b", "c", "c"]
    means = np.asarray([1.1, -0.3, 2.1])
    assert M.cluster_t(values, groups) == pytest.approx(M.t_stat(means), rel=1e-9)


def test_holm_and_weights() -> None:
    """Holm and weights."""
    adj = M.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})

    def trade(event: str, cluster: str) -> object:
        return M.Trade(
            event=event,
            cluster=cluster,
            tags=frozenset(),
            entry=date(2020, 1, 2),
            exit=date(2020, 1, 3),
            entry_idx=0,
            forced=False,
            gross_gc=0.0,
            fee=0.0,
            cost=0.0,
            cost_days=(0.0, 0.0),
            listed=False,
            daily={},
            path={},
            legs=(),
        )

    ts = [trade("e1", "c1"), trade("e1", "c1"), trade("e2", "c1")]
    assert M.weights_for(ts, "sum") == [1.0, 1.0, 1.0]
    assert M.weights_for(ts, "event") == [0.5, 0.5, 1.0]
    assert M.weights_for(ts, "cluster") == pytest.approx([1 / 3] * 3)


def test_spring_window() -> None:
    """Spring window."""
    assert M.spring(date(2020, 3, 12))
    assert M.spring(date(2020, 4, 30))
    assert not M.spring(date(2020, 5, 1))
    assert M.spring(date(2020, 3, 11)) is False


# ------------------------------------------------------------------------- batch 40: reverse


def test_reverse_switch_flips_both_legs() -> None:
    """The reverse switch flips both legs and keeps the pairing."""
    q = _quotes([("H", date(2026, 5, 15), 5.0), ("Z", date(2026, 6, 15), 5.1)])
    spec = M.PostSpec(op_day=date(2020, 1, 2), heavy="H", zeros=("Z",), twin_only=False)
    rev = M.PostSpec(
        op_day=date(2020, 1, 2), heavy="H", zeros=("Z",), twin_only=False, reverse=True
    )
    assert [(p.cusip, p.sign) for p in M.post_legs(spec, q, frozenset())] == [("H", 1), ("Z", -1)]
    assert [(p.cusip, p.sign) for p in M.post_legs(rev, q, frozenset())] == [("H", -1), ("Z", 1)]


class _Costs:
    def per_order_bp(self, bucket: str, share: float) -> float:
        return 0.05 * share


def _window(fees: dict[str, float]) -> object:
    """Three sessions, two CUSIPs, constant financing and per-night SOMA fees by CUSIP."""
    days = [date(2020, 1, 2), date(2020, 1, 3), date(2020, 1, 6)]
    settle = {days[0]: days[1], days[1]: days[2], days[2]: date(2020, 1, 7)}
    prices = {"H": (100.0, 100.4, 100.9), "Z": (99.0, 99.3, 99.1)}
    marks = {}
    for c, px in prices.items():
        marks[c] = pd.DataFrame(
            {
                "maturity": [date(2026, 5, 15)] * 3,
                "coupon_pct": [2.0] * 3,
                "dirty_px": list(px),
                "dv01": [0.055 if c == "H" else 0.054] * 3,
                "mod_duration": [5.5] * 3,
                "has_eod": [True] * 3,
                "usable": [True] * 3,
            },
            index=pd.Index(days),
        )
    nights = [date(2020, 1, 1) + timedelta(days=k) for k in range(10)]
    cum = pd.Series(np.arange(len(nights)) * 0.015 / 360, index=pd.Index(nights))
    fee_cum = {}
    for c, fee in fees.items():
        fee_cum[c] = pd.Series(np.arange(len(nights)) * fee / 1e4 / 360, index=pd.Index(nights))
        fee_cum[f"listed:{c}"] = pd.Series(np.arange(len(nights)), index=pd.Index(nights))
    notes = pd.DataFrame({"cusip": ["H", "Z"], "maturity": [date(2026, 5, 15), date(2026, 6, 15)]})
    return M.WindowData(
        sample="development",
        sessions=tuple(days),
        settle=settle,
        marks=marks,
        notes={days[0]: notes},
        survey={},
        cum_financing=cum,
        fee_cum=fee_cum,
        ctd={d: frozenset() for d in days},
        early=frozenset(),
        last_dates={},
        pos={d: i for i, d in enumerate(days)},
    )


def _empty_book() -> object:
    nominal = pd.DataFrame({"auction_d": [], "announce_d": [], "cusip": []})
    return M.AuctionBook(nominal=nominal, maturity={}, by_cusip={}, new_issues={})


def test_reverse_switch_negates_gross_and_moves_the_fee() -> None:
    """Reversed gross (GC) is minus the original; the SOMA fee moves to the bought CUSIP."""
    data = _window({"H": 40.0, "Z": 15.0})
    book = _empty_book()

    def intent(reverse: bool) -> object:
        spec = M.PostSpec(
            op_day=date(2020, 1, 2), heavy="H", zeros=("Z",), twin_only=False, reverse=reverse
        )
        return M.Intent(
            event="op1",
            cluster="2020-01-02",
            entry_idx=0,
            due_idx=2,
            tags=frozenset(),
            spec=spec,
        )

    orig = M.simulate(data, book, intent(False), _Costs())
    rev = M.simulate(data, book, intent(True), _Costs())
    assert not isinstance(orig, str)
    assert not isinstance(rev, str)
    assert orig.gross_gc != 0
    assert rev.gross_gc == pytest.approx(-orig.gross_gc, abs=1e-12)
    assert rev.cost == pytest.approx(orig.cost)
    # the synthetic fee series already net of the floor: 40 bp on H (short when reversed), 15 bp
    # on Z (short in the original), each on its own entry dirty price per unit entry DV01
    assert rev.fee / orig.fee == pytest.approx((40 * 100.0 / 0.055) / (15 * 99.0 / 0.054))
    check = M.negation_check([rev], [orig])
    assert check["passed"]
    assert check["same_legs_opposite_sign"]


# --------------------------------------------------------------------- batch 40: event clock


class _Index:
    def __init__(self, ops: pd.DataFrame, det: pd.DataFrame) -> None:
        self.ops = ops
        self.det = det


def test_post_event_clock_has_no_lookahead() -> None:
    """Entry is the eod of d (close <= 14:30) or d+1, never before the results; exit d+5."""
    days = [date(2012, 3, 1) + timedelta(days=k) for k in range(30)]
    days = [d for d in days if d.weekday() < 5]
    ops = pd.DataFrame(
        {
            "operationId": ["early", "late", "sale"],
            "operationType": [M.PURCHASE, M.PURCHASE, M.SALE],
            "day": [days[2], days[4], days[3]],
            "close": [M.time(11, 0), M.time(15, 0), M.time(11, 0)],
            "size": [1e9, 1e9, 1e9],
            "lo": [date(2020, 1, 1)] * 3,
            "hi": [date(2023, 1, 1)] * 3,
        }
    )
    det = pd.DataFrame(
        {
            "operationId": ["early", "early", "late", "late", "sale", "sale"],
            "cusip": ["H1", "Z1", "H2", "Z2", "H3", "Z3"],
            "inclusionIndicator": ["I"] * 6,
            "par": [5e8, 0.0, 5e8, 0.0, 5e8, 0.0],
        }
    )
    data = types_ns(sessions=tuple(days), sample="presample")
    book = _Book(dict.fromkeys(["H1", "Z1", "H2", "Z2", "H3", "Z3"], 1e10))
    v = next(x for x in M.VARIANTS if x.candidate_id == "QEPOST-1R/H1/b40b")
    intents, _ = M.post_intents(v, data, _Index(ops, det), book)
    by_event = {i.event: i for i in intents}
    assert set(by_event) == {"early", "late"}  # the sale is not a purchase
    assert by_event["early"].entry_idx == 2
    assert by_event["late"].entry_idx == 5  # closed after 14:30: entry at d+1
    assert by_event["late"].due_idx == 4 + 5
    for i in intents:
        assert days[i.entry_idx] >= date.fromisoformat(i.cluster)
        assert i.spec.reverse
    twist = next(x for x in M.VARIANTS if x.role == "mirror")
    mirror, _ = M.post_intents(twist, data, _Index(ops, det), book)
    assert [i.event for i in mirror] == ["sale"]
    assert not mirror[0].spec.reverse


def types_ns(**kw: object) -> object:
    """A minimal stand-in for WindowData with only the named fields."""
    return SimpleNamespace(**kw)


def test_twist_window_limits_sales() -> None:
    """Sales outside 2011-09..2012-12 are not in the mirror set."""
    ops = pd.DataFrame(
        {
            "operationType": [M.SALE, M.SALE, M.PURCHASE],
            "day": [date(2012, 6, 1), date(2016, 6, 1), date(2016, 6, 1)],
            "size": [1e9, 1e9, 1e9],
        }
    )
    index = _Index(ops, pd.DataFrame())
    sales = M.window_ops(index, "presample", big=True, op_type=M.SALE)
    assert list(sales["day"]) == [date(2012, 6, 1)]
    buys = M.window_ops(index, "presample", big=True)
    assert list(buys["day"]) == [date(2016, 6, 1)]


def test_strip_entry_after_publication() -> None:
    """STRIPNET-1 S1 enters on the 6th session of m+1, after month m has ended."""
    days = tuple(
        d for d in (date(2013, 1, 1) + timedelta(days=k) for k in range(120)) if d.weekday() < 5
    )
    months = pd.period_range("2012-12", "2013-03", freq="M")
    ns = pd.DataFrame({"A": [0.01, 0.0, 0.02, 0.01], "B": [0.0, 0.0, 0.0, 0.0]}, index=months)
    mat = date(2030, 5, 15)
    marks = {c: pd.DataFrame({"maturity": [mat]}, index=pd.Index([days[0]])) for c in "AB"}
    data = types_ns(sessions=days, marks=marks)
    M._MATURITY.clear()
    v = next(x for x in M.VARIANTS if x.candidate_id == "STRIPNET-1/S1/b40b")
    intents, _ = M.strip_intents(v, data, ns)
    M._MATURITY.clear()
    assert intents
    for i in intents:
        month = pd.Period(i.cluster, freq="M")
        entry = days[i.entry_idx]
        assert entry > month.end_time.date()
        assert (
            sum(1 for d in days if (d.year, d.month) == (entry.year, entry.month) and d <= entry)
            == 6
        )


# --------------------------------------------------------------- batch 40: data-gap rulings


def test_early_close_rule_reproduces_2018_2024() -> None:
    """The G2 rule reproduces the engine's audited 2018-2024 early closes exactly."""
    rule = set().union(*(M.rule_early_closes(y) for y in range(2018, 2025)))
    assert rule == set(windows.EARLY_CLOSES)


def test_early_close_rule_known_presample_dates() -> None:
    """A few 2011-2017 dates (observance shifts) and the session-dependent Good Friday."""
    rule = M.rule_early_closes(2015)
    assert date(2015, 7, 2) in rule  # 4 July on a Saturday, observed Friday 3 July
    assert date(2015, 4, 2) in rule
    assert date(2016, 12, 23) in M.rule_early_closes(2016)  # Christmas on a Sunday
    sessions = [date(2015, 4, 2), date(2015, 4, 3), date(2015, 4, 6)]
    assert date(2015, 4, 3) in M.presample_early_closes(sessions)
    assert date(2015, 4, 3) not in M.presample_early_closes([date(2015, 4, 2), date(2015, 4, 6)])


def test_deliverable_baskets() -> None:
    """CME basket rules used by the CTD proxy."""
    june = date(2014, 6, 1)
    assert M.deliverable("ZN", june, date(2021, 2, 15), "note", 10.0)
    assert not M.deliverable("ZN", june, date(2020, 11, 15), "note", 10.0)  # under 6.5 years
    assert not M.deliverable("ZN", june, date(2021, 2, 15), "bond", 30.0)
    assert M.deliverable("ZT", june, date(2016, 5, 31), "note", 2.0)
    assert not M.deliverable("ZT", june, date(2016, 7, 31), "note", 2.0)  # over 2y from 30 June
    assert not M.deliverable("ZT", june, date(2016, 5, 31), "note", 7.0)
    assert M.deliverable("ZF", june, date(2018, 8, 31), "note", 5.0)
    assert M.deliverable("ZB", june, date(2030, 5, 15), "bond", 30.0)
    assert not M.deliverable("ZB", june, date(2040, 5, 15), "bond", 30.0)
    assert M.deliverable("UB", june, date(2040, 5, 15), "bond", 30.0)
    assert not M.deliverable("TN", june, date(2024, 2, 15), "note", 10.0)  # TN from 2016-03
    assert M.deliverable("TN", date(2016, 6, 1), date(2026, 2, 15), "note", 10.0)
    assert M.delivery_months(date(2014, 2, 28)) == (date(2014, 3, 1), date(2014, 6, 1))
    assert M.delivery_months(date(2014, 3, 1)) == (date(2014, 6, 1), date(2014, 9, 1))


def test_ctd_proxy_is_causal_and_picks_lowest_duration() -> None:
    """The proxy on t uses only t's marks (and the four sessions before), lowest duration."""
    days = [date(2014, 2, 3), date(2014, 2, 4), date(2014, 2, 5)]
    terms = {"A": ("note", 10.0), "B": ("note", 10.0), "C": ("note", 10.0)}

    def marks(dur_c_last: float) -> pd.DataFrame:
        rows = []
        for d in days:
            rows += [
                (d, "A", date(2021, 2, 15), 6.2, True),
                (d, "B", date(2023, 11, 15), 8.0, True),
                (d, "C", date(2020, 11, 15), 5.9 if d < days[2] else dur_c_last, True),
            ]
        return pd.DataFrame(rows, columns=["date", "cusip", "maturity", "mod_duration", "has_eod"])

    base = M.ctd_proxy_sets(marks(5.9), days, terms, k=1)
    moved = M.ctd_proxy_sets(marks(1.0), days, terms, k=1)
    # C matures under 6.5 years from March and June 2014: not deliverable into ZN
    assert "A" in base[days[0]]
    assert "B" not in base[days[0]]
    assert base[days[0]] == moved[days[0]]
    assert base[days[1]] == moved[days[1]]


# ------------------------------------------------------------------------------------- outputs


@pytest.mark.skipif(not (HERE / "results.json").exists(), reason="run not executed")
def test_results_sealed_and_complete() -> None:
    """Results sealed and complete."""
    payload = json.loads((HERE / "results.json").read_text())
    if payload.get("stage") != "presample":
        pytest.skip("run in progress")
    assert payload["development_check"]["passed"]
    for sample, prov in payload["provenance"].items():
        for key, value in prov.items():
            if key.startswith("last_") and key.endswith("_date"):
                assert date.fromisoformat(value) < date(2025, 1, 1), (sample, key)
    for cid in payload["decision_variants"]:
        block = payload["results"][cid]
        assert {"presample", "pass_rule"} <= set(block)


@pytest.mark.skipif(not (HERE / "trials.jsonl").exists(), reason="run not executed")
def test_trials_rows_shape() -> None:
    """Trials rows shape."""
    rows = [json.loads(line) for line in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    ids = {r["candidate_id"] for r in rows}
    assert {"QEPOST-1R/H1/b40b", "STRIPNET-1/S1/b40b"} <= ids
    for r in rows:
        assert len(r["candidate_id"].split("/")) == 3
        assert r["run_id"] == "claude-r1-20261209"
        assert r["cost_id"] == "desk-v1"
        assert r["status"] == "ok"
        assert r["sample"] == "presample"
        assert len(r["code"]) == 64
        assert all(v is not None for v in r.values())
        assert math.isfinite(r["value"])


def test_seal_constant() -> None:
    """Seal constant."""
    assert date(2025, 1, 1) == M.SEAL
    assert M.LAST_MSPD_MONTH + timedelta(days=32) > M.SEAL - timedelta(days=1)
