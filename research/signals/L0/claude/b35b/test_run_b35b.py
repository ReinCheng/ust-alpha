"""Known-answer tests of the L0 batch-35 screen B (QEEDGE-1, QEPOST-1, STRIPNET-1).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b35b``. Synthetic data, except the
output tests, which read the run's own ``results.json`` and ``trials.jsonl`` when present.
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


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b35b.py")
    spec = importlib.util.spec_from_file_location("l0b35b_claude_run", path)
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


# ------------------------------------------------------------------------------------- outputs


@pytest.mark.skipif(not (HERE / "results.json").exists(), reason="run not executed")
def test_results_sealed_and_complete() -> None:
    """Results sealed and complete."""
    payload = json.loads((HERE / "results.json").read_text())
    if payload.get("status") == "rulings only":
        pytest.skip("run in progress")
    for sample, prov in payload["provenance"].items():
        for key, value in prov.items():
            if key.startswith("last_") and key.endswith("_date"):
                assert date.fromisoformat(value) < date(2025, 1, 1), (sample, key)
    for cid in payload["decision_variants"]:
        block = payload["results"][cid]
        assert {"development", "validation", "recent", "l0", "book"} <= set(block)


@pytest.mark.skipif(not (HERE / "trials.jsonl").exists(), reason="run not executed")
def test_trials_rows_shape() -> None:
    """Trials rows shape."""
    rows = [json.loads(line) for line in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    for r in rows:
        assert len(r["candidate_id"].split("/")) == 3
        assert r["run_id"] == "claude-r1-20261208"
        assert r["cost_id"] == "desk-v1"
        assert r["status"] == "ok"
        assert r["sample"] in {"development", "validation", "recent"}
        assert len(r["code"]) == 64
        assert all(v is not None for v in r.values())
        assert math.isfinite(r["value"])


def test_seal_constant() -> None:
    """Seal constant."""
    assert date(2025, 1, 1) == M.SEAL
    assert M.LAST_MSPD_MONTH + timedelta(days=32) > M.SEAL - timedelta(days=1)
