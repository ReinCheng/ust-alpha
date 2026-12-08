"""Known-answer tests of the L0 batch-33 cash screen D (TWINAUC-1, REOPENPRE-1, OTRPRE-1).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b33d``. Synthetic data, except the seal
and output tests, which read the run's own ``results.json`` and ``trials.jsonl``.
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

from ustalpha.cashrv.pnl import OrderCosts
from ustalpha.eval.desk_cost import DeskCost


def _load() -> ModuleType:
    path = Path(__file__).with_name("run_b33d.py")
    spec = importlib.util.spec_from_file_location("l0b33d_claude_run", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


M = _load()
HERE = Path(__file__).parent


def _weekdays(start: date, n: int) -> tuple[date, ...]:
    out: list[date] = []
    day = start
    while len(out) < n:
        if day.weekday() < 5:
            out.append(day)
        day += timedelta(days=1)
    return tuple(out)


def _quotes(rows: list[tuple[str, date, float]]) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "cusip": [r[0] for r in rows],
            "maturity": [r[1] for r in rows],
            "mod_duration": [r[2] for r in rows],
        }
    )


# ----------------------------------------------------------------------------------- brackets


def test_maturity_bracket_picks_nearest_and_matches_duration() -> None:
    """Maturity bracket picks nearest and matches duration."""
    day = date(2019, 1, 2)
    q = _quotes(
        [
            ("A", date(2023, 1, 31), 3.8),
            ("B", date(2023, 12, 31), 4.5),  # nearest shorter
            ("T", date(2024, 1, 31), 4.6),
            ("C", date(2024, 2, 15), 4.7),  # nearest longer
            ("D", date(2025, 1, 31), 5.5),
            ("X", date(2024, 1, 20), 4.55),  # excluded
        ]
    )
    pair = M.bracket_pair(q, date(2024, 1, 31), 4.6, frozenset({"T", "X"}), day)
    assert not isinstance(pair, str)
    lo, hi = pair
    assert (lo.cusip, hi.cusip) == ("B", "C")
    assert lo.share + hi.share == pytest.approx(1.0)
    assert lo.share * 4.5 + hi.share * 4.7 == pytest.approx(4.6)


def test_maturity_bracket_fails_closed_when_duration_not_bracketed() -> None:
    """Maturity bracket fails closed when duration not bracketed."""
    day = date(2019, 1, 2)
    q = _quotes([("B", date(2023, 12, 31), 4.7), ("C", date(2024, 2, 15), 4.8)])
    assert M.bracket_pair(q, date(2024, 1, 31), 4.6, frozenset(), day) == "bracket_duration"
    assert M.bracket_pair(q.iloc[:1], date(2024, 1, 31), 4.6, frozenset(), day) == "no_bracket"


def test_duration_bracket_skips_same_maturity_and_uses_durations() -> None:
    """Duration bracket skips same maturity and uses durations."""
    day = date(2019, 1, 2)
    q = _quotes(
        [
            ("B", date(2023, 12, 31), 4.7),
            ("TW", date(2024, 1, 31), 4.65),  # same maturity: never a bracket leg
            ("C", date(2024, 2, 15), 4.8),
            ("L", date(2022, 6, 30), 3.2),
        ]
    )
    pair = M.bracket_pair(q, date(2024, 1, 31), 4.6, frozenset(), day, "duration")
    assert not isinstance(pair, str)
    assert (pair[0].cusip, pair[1].cusip) == ("L", "B")


def test_bracket_ignores_bonds_under_one_year() -> None:
    """Bracket ignores bonds under one year."""
    day = date(2019, 1, 2)
    q = _quotes(
        [
            ("S", date(2019, 10, 31), 0.8),
            ("T", date(2021, 1, 31), 1.9),
            ("H", date(2021, 3, 31), 2.1),
        ]
    )
    assert M.bracket_pair(q, date(2021, 1, 31), 1.9, frozenset({"T"}), day) == "no_bracket"


# ------------------------------------------------------------------------------- auction book


def _book() -> object:
    auctions = pd.DataFrame(
        {
            "cusip": ["OLD7", "OLD7", "OLD5", "N2", "P2", "N2B"],
            "auction_date": pd.to_datetime(
                ["2014-01-28", "2014-02-26", "2016-01-27", "2018-01-23", "2017-12-20", "2018-02-20"]
            ),
            "announcement_date": pd.to_datetime(
                ["2014-01-23", "2014-02-20", "2016-01-21", "2018-01-18", "2017-12-14", "2018-02-15"]
            ),
            "issue_date": pd.to_datetime(
                ["2014-01-31", "2014-02-28", "2016-01-31", "2018-01-31", "2017-12-31", "2018-02-28"]
            ),
            "maturity": pd.to_datetime(
                ["2021-01-31", "2021-01-31", "2021-01-31", "2020-01-31", "2019-12-31", "2020-02-29"]
            ),
            "security_type": ["note"] * 6,
            "cash_management_bill": [False] * 6,
            "reopening": [False, True, False, False, False, False],
            "term_years": [7.0, 6.9, 5.0, 2.0, 2.0, 2.0],
            "total_accepted_usd": [10e9, 5e9, 20e9, 30e9, 30e9, 30e9],
        }
    )
    securities = pd.DataFrame(
        {
            "cusip": ["OLD7", "OLD5", "N2", "P2", "N2B"],
            "security_type": ["note"] * 5,
            "first_auction_date": pd.to_datetime(
                ["2014-01-28", "2016-01-27", "2018-01-23", "2017-12-20", "2018-02-20"]
            ),
            "call_date": pd.NaT,
            "coupon_pct": 2.0,
            "maturity": pd.to_datetime(
                ["2021-01-31", "2021-01-31", "2020-01-31", "2019-12-31", "2020-02-29"]
            ),
            "issue_date": pd.to_datetime(
                ["2014-01-31", "2016-01-31", "2018-01-31", "2017-12-31", "2018-02-28"]
            ),
        }
    )
    return M.build_book(auctions, securities)


def test_twin_is_largest_outstanding_and_point_in_time() -> None:
    """Twin is largest outstanding and point in time."""
    book = _book()
    assert book.outstanding("OLD7", date(2014, 2, 27)) == pytest.approx(15e9)
    assert book.outstanding("OLD7", date(2014, 2, 26)) == pytest.approx(10e9)
    assert book.twin(date(2021, 1, 31), "NEW", date(2019, 1, 2)) == "OLD5"  # 20 > 15
    assert book.twin(date(2021, 1, 31), "NEW", date(2015, 1, 2)) == "OLD7"  # OLD5 not issued
    assert book.twin(date(2021, 1, 31), "OLD5", date(2019, 1, 2)) == "OLD7"
    assert book.twin(date(2030, 1, 31), "NEW", date(2019, 1, 2)) is None


def test_on_the_runs_keep_outgoing_issue_until_new_issue_settles() -> None:
    """On the runs keep outgoing issue until new issue settles."""
    book = _book()
    otr = book.on_the_runs(date(2018, 2, 22))  # N2B auctioned, not yet issued
    assert {"N2B", "N2"} <= otr
    assert "P2" not in otr
    assert book.on_the_runs(date(2018, 3, 1)) >= {"N2B"}
    assert "N2" not in book.on_the_runs(date(2018, 3, 1))
    assert book.previous_new_issue(2, date(2018, 2, 20)) == "N2"


def test_recently_auctioned_uses_only_announced_future_auctions() -> None:
    """Recently auctioned uses only announced future auctions."""
    book = _book()
    got = book.recently_auctioned(date(2018, 2, 5), date(2018, 2, 14), date(2018, 2, 28))
    assert "N2B" not in got  # announced 2018-02-15, after the entry session
    got = book.recently_auctioned(date(2018, 2, 5), date(2018, 2, 15), date(2018, 2, 28))
    assert "N2B" in got
    got = book.recently_auctioned(date(2018, 1, 20), date(2018, 1, 25), date(2018, 1, 30))
    assert "N2" in got


# ----------------------------------------------------------------------------------- P&L engine


def _marks(
    days: tuple[date, ...], maturity: date, dirty: list[float], usable: list[bool]
) -> pd.DataFrame:
    return pd.DataFrame(
        {
            "maturity": maturity,
            "coupon_pct": 0.0,
            "yield_pct": [2.0 - (d - 100) for d in dirty],
            "dirty_px": dirty,
            "dv01": 0.01,
            "mod_duration": 1.0,
            "has_eod": True,
            "usable": usable,
        },
        index=pd.Index(list(days)),
    )


def _window(days: tuple[date, ...], marks: dict[str, pd.DataFrame], fee_bp: float) -> object:
    settle = {d: d + timedelta(days=1) for d in days}
    span = pd.date_range(pd.Timestamp(days[0]), pd.Timestamp(days[-1]) + pd.Timedelta(days=10))
    zero = pd.Series(np.zeros(len(span)), index=pd.Index(span.date))
    fee = pd.Series(np.arange(len(span)) * fee_bp / 10_000 / 360, index=pd.Index(span.date))
    listed = pd.Series(np.arange(len(span), dtype=float), index=pd.Index(span.date))
    return M.WindowData(
        sample="development",
        sessions=days,
        settle=settle,
        marks=marks,
        notes={},
        cum_financing=zero,
        fee_cum={"S": fee, "listed:S": listed},
        early=frozenset(),
        last_dates={"prices": days[-1]},
        pos={d: i for i, d in enumerate(days)},
    )


def _costs(c1: float) -> OrderCosts:
    model = DeskCost(name="UST2YR", c1_bp=c1, c2_bp_per_k=0.0, dv01_min_k=0.1, dv01_max_k=10.0)
    return OrderCosts(models={f"UST{b}YR": model for b in (2, 3, 5, 7, 10, 20, 30)})


def test_short_pair_pnl_fee_cost_and_joint_marking() -> None:
    """Short pair pnl fee cost and joint marking."""
    days = _weekdays(date(2019, 3, 4), 6)
    mat = date(2021, 3, 31)
    # short S (cheapens: price falls 1 bp of yield a day), long H flat; S unusable on day 2
    s = _marks(
        days, mat, [100.0, 99.99, 99.98, 99.97, 99.96, 99.95], [True, True, False, True, True, True]
    )
    h = _marks(days, mat, [100.0] * 6, [True] * 6)
    data = _window(days, {"S": s, "H": h}, fee_bp=36.0)
    plan = M.Plan(tenor=2, main="S", side=-1, entry_idx=0, due_idx=5, hedge="H")
    trade = M.simulate(data, None, plan, _costs(0.05))
    assert not isinstance(trade, str)
    assert trade.gross_gc == pytest.approx(5.0)
    nights = 7  # settle Mon -> settle next Tue
    assert trade.fee == pytest.approx(100 * 36 / 10_000 / 360 * nights / 0.01)
    assert trade.cost == pytest.approx(4 * 0.05)
    assert trade.net_fee == pytest.approx(5.0 - trade.fee - 0.2)
    assert trade.listed
    assert trade.yield_bp == pytest.approx(5.0)
    steps = [trade.daily_fee_net[d] for d in days]
    assert steps[2] == pytest.approx(0.0)  # S unmarked on day 2: whole trade carries (A1)
    assert sum(steps) == pytest.approx(trade.net_fee)
    assert trade.special_per_100bp == pytest.approx(100 * nights / 360 * 0.01 / 0.01)


def test_delay_shifts_entry_and_exit_and_edges_drop() -> None:
    """Delay shifts entry and exit and edges drop."""
    days = _weekdays(date(2019, 3, 4), 6)
    mat = date(2021, 3, 31)
    s = _marks(days, mat, [100.0] * 6, [True] * 6)
    h = _marks(days, mat, [100.0] * 6, [True] * 6)
    data = _window(days, {"S": s, "H": h}, fee_bp=0.0)
    plan = M.Plan(tenor=2, main="S", side=-1, entry_idx=0, due_idx=4, hedge="H")
    late = M.simulate(data, None, plan, _costs(0.05), shift=1)
    assert not isinstance(late, str)
    assert (late.entry, late.exit) == (days[1], days[5])
    assert M.simulate(data, None, plan, _costs(0.05), shift=2) == "edge"
    zero = M.Plan(tenor=2, main="S", side=-1, entry_idx=3, due_idx=3, hedge="H")
    assert M.simulate(data, None, zero, _costs(0.05)) == "zero_gap"


def test_joint_marks_carries_whole_trade() -> None:
    """Joint marks carries whole trade."""
    out = M.joint_marks(np.asarray([0.0, 1.0, 5.0, 2.0]), np.asarray([True, True, False, True]))
    assert out.tolist() == [0.0, 1.0, 1.0, 2.0]


def test_fee_cumulative_floor_tolerance_and_publication() -> None:
    """Fee cumulative floor tolerance and publication."""
    lending = pd.DataFrame(
        {
            "operation_date": pd.to_datetime(["2019-03-01", "2019-03-08"]).tz_localize("UTC"),
            "available_at": pd.to_datetime(["2019-03-01 22:20", "2019-03-11 22:20"]).tz_localize(
                "UTC"
            ),
            "cusip": ["S", "S"],
            "wavg_fee_bp": [41.0, 500.0],
        }
    )
    cum = M.fee_cumulative(lending, date(2019, 3, 1), date(2019, 3, 10))
    s = cum["S"]
    per_night = (41.0 - 5.0) / 10_000 / 360
    # Fri, Sat, Sun, Mon (3 days later) charged; Tue (4 days later) not; late publication ignored
    assert s[date(2019, 3, 5)] - s[date(2019, 3, 1)] == pytest.approx(4 * per_night)
    assert s[date(2019, 3, 11)] - s[date(2019, 3, 5)] == pytest.approx(0.0)


# ---------------------------------------------------------------------------------- statistics


def test_daily_series_weights_events_equally_and_stress_doubles_cost() -> None:
    """Daily series weights events equally and stress doubles cost."""
    days = _weekdays(date(2019, 3, 4), 3)

    def tr(value: float) -> object:
        return M.Trade(
            event=days[0],
            tenor=2,
            entry=days[0],
            exit=days[2],
            forced=False,
            gross_gc=value,
            fee=0.0,
            cost=0.2,
            yield_bp=value,
            listed=False,
            special_per_100bp=0.0,
            daily_fee_net={days[0]: -0.1, days[1]: value, days[2]: -0.1},
            cost_days=(0.1, 0.1),
        )

    base = M.daily_series([tr(1.0), tr(3.0)], days)
    assert base[days[1]] == pytest.approx(2.0)
    stress = M.daily_series([tr(1.0), tr(3.0)], days, extra_cost=1.0)
    assert stress.sum() == pytest.approx(base.sum() - 0.2)


def test_month_end_flags_last_four_sessions() -> None:
    """Month end flags last four sessions."""
    days = _weekdays(date(2019, 3, 18), 15)  # 2019-03-18 .. 2019-04-05
    pos = {d: i for i, d in enumerate(days)}

    def tr(a: date, b: date) -> object:
        return M.Trade(
            event=a,
            tenor=2,
            entry=a,
            exit=b,
            forced=False,
            gross_gc=0.0,
            fee=0.0,
            cost=0.0,
            yield_bp=0.0,
            listed=False,
            special_per_100bp=0.0,
            daily_fee_net={},
            cost_days=(0, 0),
        )

    flags = M.month_end_flags(
        days, [tr(days[0], days[5]), tr(days[0], days[7]), tr(days[10], days[10])]
    )
    assert pos[date(2019, 3, 26)] == 6  # E-3 of March (E = 2019-03-29)
    assert flags == [False, True, False]


def test_gates_and_holm() -> None:
    """Gates and holm."""
    dev = {
        "floored_daily_t": 2.5,
        "max_year_share": 0.5,
        "gross_over_round_trip": 4.0,
        "delay_net_bp_per_event": 0.1,
        "events": 120,
        "by_year": {"2018": {"daily_net_sum_bp": 1.0}, "2019": {"daily_net_sum_bp": 1.0}},
    }
    g = M.l0_gates(dev)
    assert g["l0_pass"]
    assert not M.l0_gates({**dev, "events": 99})["l0_pass"]
    assert not M.l0_gates({**dev, "floored_daily_t": 2.3})["l0_pass"]  # power gate
    adj = M.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == {"a": 0.03, "c": 0.06, "b": 0.06}


def test_session_helpers() -> None:
    """Session helpers."""
    s = _weekdays(date(2019, 3, 4), 5)  # Mon..Fri
    assert M.session_at(s, date(2019, 3, 6)) == 2
    assert M.session_at(s, date(2019, 3, 9)) is None
    assert M.session_before(s, date(2019, 3, 6)) == 1
    assert M.session_on_or_before(s, date(2019, 3, 9)) == 4


# ---------------------------------------------------------------------------------- run outputs


def _results() -> dict[str, object]:
    path = HERE / "results.json"
    if not path.is_file():
        pytest.skip("results.json not written yet")
    return json.loads(path.read_text())


def test_seal_nothing_loaded_from_2025() -> None:
    """Seal nothing loaded from 2025."""
    res = _results()
    prov = res["provenance"]
    assert isinstance(prov, dict)
    for block in prov.values():
        for key, value in block.items():
            if key.startswith("last_") and key.endswith("_date"):
                assert date.fromisoformat(value) < M.SEAL


def test_trials_rows_have_no_nulls_and_fixed_fields() -> None:
    """Trials rows have no nulls and fixed fields."""
    res = _results()
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    for r in rows:
        assert all(v is not None for v in r.values())
        assert r["run_id"] == "claude-r1-20261208"
        assert r["cost_id"] == "desk-v1"
        assert r["status"] == "ok"
        assert r["code"] == res["code_sha256"]
        assert r["sample"] in {"development", "validation", "recent"}
        assert math.isfinite(r["value"])
