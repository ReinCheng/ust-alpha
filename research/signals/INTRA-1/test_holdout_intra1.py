"""Tests of the INTRA-1 holdout A and B code (``holdout_intra1.py`` and its extract script).

Run: ``uv run --locked python -m pytest research/signals/INTRA-1/test_holdout_intra1.py -q``.

Synthetic data only: no extract, no holdout row and no cost table is read. Known answers for the
half-day list (Good Friday, Thanksgiving, 3 July), the weekend filter, the half-day wrapper of
the engine's session screen and its counts, ``days_to_me`` from the reference roll table
(invariant when the sample is cut at 2026-11-20, where the extract-based count is wrong), the four
gates, Holm's thresholds and order, Amendment A1 and every outcome, money in round trips, the book
stream correlation, the cost scrub, the run guards (flag, existing results, uncommitted or changed
files, missing inputs, exclusive create, the holdout refused outside ``main``), and the extract
script's refusals (a row on or after 2023-01-01, a calendar without 2019-2022 rows, development
rows that differ, an existing output or holdout result). Holdout B: the decision of Amendment A1
(gates 1 and 4 only; confirm or close, h15 under the Holm order), gate 4 over 2023-2026 with 2026
partial, the B guards (flag, conflicts, existing result, holdout A's outcome, HOLDOUT_B.md at HEAD,
exclusive create), holdout A refusing a second run on the real repository, and the B extract's
refusals (a row after 2026-11-20, a calendar without 2023-2026 rows, the trimmed 2026 option
partition).
"""

import dataclasses
import datetime as dt
import importlib.util
import json
import math
import sys
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest
from scipy.stats import norm

HERE = Path(__file__).resolve().parent
SCRIPT = HERE.parents[2] / "scripts" / "study_extract_intra1_holdout.py"


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


H = _load("intra1_holdout_under_test", HERE / "holdout_intra1.py")
X = _load("intra1_holdout_extract_under_test", SCRIPT)
E = H.E


# --------------------------------------------------------------------------------------------
# Hygiene 2: the fixed half-day list and the wrapped session screen
# --------------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("year", "easter"),
    [(2000, "2000-04-23"), (2008, "2008-03-23"), (2011, "2011-04-24"), (2038, "2038-04-25")],
)
def test_easter_known_dates(year: int, easter: str) -> None:
    """Easter Sunday on published dates."""
    assert H.easter(year) == dt.date.fromisoformat(easter)


@pytest.mark.parametrize(
    "day", ["2012-04-06", "2015-04-03", "2019-04-19", "2020-04-10", "2021-04-02", "2022-04-15"]
)
def test_good_friday_known_dates(day: str) -> None:
    """Good Friday on the dates CME and SIFMA list (all Fridays)."""
    d = dt.date.fromisoformat(day)
    assert H.good_friday(d.year) == d
    assert d.weekday() == 4


@pytest.mark.parametrize(
    ("year", "day"), [(2010, 25), (2019, 28), (2020, 26), (2021, 25), (2022, 24), (2026, 26)]
)
def test_thanksgiving_fourth_thursday(year: int, day: int) -> None:
    """Thanksgiving is the fourth Thursday of November."""
    assert H.thanksgiving(year) == dt.date(year, 11, day)


def test_half_day_list_2019_2022_exact() -> None:
    """Every date of the list in the holdout years, with its rule (3 July only on weekdays)."""
    got = H.fixed_half_days(dt.date(2019, 1, 1), dt.date(2022, 12, 31))
    want = {
        "2019-04-19": "good_friday",
        "2019-07-03": "jul_3_weekday",
        "2019-11-29": "day_after_thanksgiving",
        "2019-12-24": "dec_24",
        "2019-12-31": "dec_31",
        "2020-04-10": "good_friday",
        "2020-07-03": "jul_3_weekday",
        "2020-11-27": "day_after_thanksgiving",
        "2020-12-24": "dec_24",
        "2020-12-31": "dec_31",
        "2021-04-02": "good_friday",
        "2021-11-26": "day_after_thanksgiving",
        "2021-12-24": "dec_24",
        "2021-12-31": "dec_31",
        "2022-04-15": "good_friday",
        "2022-11-25": "day_after_thanksgiving",
        "2022-12-24": "dec_24",
        "2022-12-31": "dec_31",
    }
    assert {d.isoformat(): r for d, r in got.items()} == want
    assert list(got) == sorted(got)


def test_half_day_list_respects_the_span() -> None:
    """Only dates inside the span; 3 July on a Saturday is not listed."""
    got = H.fixed_half_days(dt.date(2010, 6, 7), dt.date(2010, 12, 30))
    assert [d.isoformat() for d in got] == ["2010-11-26", "2010-12-24"]


def test_fixed_list_marks_only_kept_sessions() -> None:
    """A kept session on the list becomes half_day; the engine's other reasons stay."""
    days = [
        dt.date(2019, 11, 27),
        dt.date(2019, 11, 29),
        dt.date(2019, 12, 24),
        dt.date(2020, 1, 2),
    ]
    reasons = np.array(["kept", "kept", "roll", "kept"], dtype="<U8")
    fixed = H.fixed_half_days(days[0], days[-1])
    got = H.with_fixed_half_days(reasons, days, fixed)
    assert got.tolist() == ["kept", "half_day", "roll", "kept"]
    assert reasons.tolist() == ["kept", "kept", "roll", "kept"]  # input untouched


def test_half_day_counts_by_rule() -> None:
    """List-only, engine-only and both are counted; list dates without a session too."""
    engine = {
        dt.date(2019, 11, 29): "kept",  # on the list, engine kept: list only
        dt.date(2019, 12, 24): "half_day",  # both rules
        dt.date(2019, 7, 3): "coverage",  # engine drops it for another reason
        dt.date(2019, 5, 2): "half_day",  # engine rule only
        dt.date(2018, 12, 24): "half_day",  # both, outside the predicted years
    }
    fixed = H.fixed_half_days(dt.date(2018, 1, 1), dt.date(2019, 12, 31))
    res = H.half_day_counts(engine, fixed, (2019,))
    p = res["predicted_years"]
    assert (p["fixed_list_only"], p["engine_rule_only"], p["both_rules"]) == (1, 1, 1)
    assert p["dropped_half_day_total"] == 3
    assert p["fixed_list_only_dates"] == ["2019-11-29"]
    assert p["fixed_list_only_by_rule"]["day_after_thanksgiving"] == 1
    assert p["list_dates_by_engine_reason"] == {
        "coverage": 1,
        "half_day": 1,
        "kept": 1,
        "no_session": 2,  # Good Friday and 31 December have no session in this map
    }
    assert res["all_years"]["both_rules"] == 2


# --------------------------------------------------------------------------------------------
# Hygiene 1 and 3: weekend rows, days_to_me from the reference roll table
# --------------------------------------------------------------------------------------------


def test_weekend_rows_are_removed_and_counted() -> None:
    """Saturday and Sunday rows leave the rolls before any front map is built."""
    rolls = pd.DataFrame(
        {
            "root": ["ZN", "ZN", "ZN", "ES", "ES"],
            "session_date": pd.to_datetime(
                ["2018-08-03", "2018-08-05", "2018-08-06", "2018-08-04", "2018-08-06"]
            ),
            "front_id": [1.0, 1.0, 1.0, 2.0, 2.0],
        }
    )
    kept, removed = H.drop_weekends(rolls)
    assert removed == {"ES": 1, "ZN": 1}
    assert kept["session_date"].dt.day_of_week.lt(5).all()
    assert H.front_map(kept, "ZN") == {dt.date(2018, 8, 3): 1, dt.date(2018, 8, 6): 1}


def _roll_table(path: Path, last: dt.date) -> list[dt.date]:
    """A synthetic roll table: ZN November 2026 weekdays but Thanksgiving, a Sunday, ES rows."""
    days = [
        d.date() for d in pd.bdate_range("2026-11-02", last) if d.date() != dt.date(2026, 11, 26)
    ]
    rows = [("ZN", d, 1.0) for d in [*days, dt.date(2026, 11, 22)]]
    rows += [("ES", d.date(), 2.0) for d in pd.date_range("2026-11-01", "2026-11-30")]
    pd.DataFrame(
        {
            "root": [r[0] for r in rows],
            "session_date": pd.to_datetime([r[1] for r in rows]),
            "front_id": [r[2] for r in rows],
        }
    ).to_parquet(path)
    return days


def test_days_to_me_from_roll_table_is_invariant_to_truncation(tmp_path: Path) -> None:
    """Cutting the sample at 2026-11-20 leaves the roll-table count unchanged.

    The extract-based count (the engine's, on the sample's own sessions) says 0 sessions are left
    in November on 2026-11-20; the roll table says 5 (23, 24, 25, 27, 30 November).
    """
    path = tmp_path / "rolls_volume.parquet"
    days = _roll_table(path, dt.date(2026, 11, 30))
    ref = H.ref_sessions(path, H.month_end(dt.date(2026, 11, 20)))
    assert dt.date(2026, 11, 22) not in ref  # the Sunday row is ignored
    assert ref == tuple(days)
    full = [d for d in days if d <= dt.date(2026, 11, 30)]
    cut = [d for d in days if d <= dt.date(2026, 11, 20)]
    on_full = E.days_to_month_end(full, ref)
    on_cut = E.days_to_month_end(cut, ref)
    np.testing.assert_array_equal(on_cut, on_full[: len(cut)])
    assert on_cut[-1] == 5.0
    assert E.days_to_month_end(cut, cut)[-1] == 0.0  # Antigravity's finding 1
    assert E.days_to_month_end([dt.date(2026, 11, 30)], ref)[0] == 0.0


def test_engine_hygiene_wraps_and_restores() -> None:
    """Inside the context the engine uses the list and the roll table; after it, its own code."""
    saved = (E.session_reasons, E.days_to_month_end)
    ref = (dt.date(2026, 11, 20), dt.date(2026, 11, 23))
    fixed = {dt.date(2026, 11, 27): "day_after_thanksgiving"}
    with H.engine_hygiene(fixed, ref):
        assert E.days_to_month_end([dt.date(2026, 11, 20)], [dt.date(2026, 11, 20)])[0] == 1.0
        assert E.session_reasons is not saved[0]
    assert (E.session_reasons, E.days_to_month_end) == saved
    with H.engine_hygiene({}, None):
        assert (E.session_reasons, E.days_to_month_end) == saved


def test_month_end() -> None:
    """Last calendar day of the month, December included."""
    assert H.month_end(dt.date(2022, 12, 5)) == dt.date(2022, 12, 31)
    assert H.month_end(dt.date(2024, 2, 1)) == dt.date(2024, 2, 29)
    assert H.month_end(dt.date(2018, 12, 31)) == dt.date(2018, 12, 31)


def test_rolls_reader_stops_at_end(tmp_path: Path) -> None:
    """The rolls reader returns no session after the end it is given."""
    pd.DataFrame(
        {
            "root": ["ZN"] * 3,
            "session_date": pd.to_datetime(["2018-12-31", "2019-01-02", "2018-08-05"]),
            "front_id": [1.0, 1.0, 1.0],
        }
    ).to_parquet(tmp_path / "rolls.parquet")
    r, removed = H.load_rolls(tmp_path, dt.date(2018, 12, 31), weekend_filter=True)
    assert pd.to_datetime(r["session_date"]).max() == pd.Timestamp("2018-12-31")
    assert removed == {"ZN": 1}
    r2, removed2 = H.load_rolls(tmp_path, dt.date(2018, 12, 31), weekend_filter=False)
    assert len(r2) == 2
    assert removed2 == {}


# --------------------------------------------------------------------------------------------
# Gates, Holm, Amendment A1, outcome
# --------------------------------------------------------------------------------------------


def _gi(**kw: Any) -> Any:
    base: dict[str, Any] = {
        "ic": 0.03,
        "ic_t": 2.5,
        "daily_mean_rt": 0.4,
        "daily_nw_t": 2.1,
        "net_per_trade_rt": 0.8,
        "ic_by_year": {"2019": 0.02, "2020": 0.04, "2021": 0.01, "2022": -0.01},
    }
    return H.GateInputs(**(base | kw))


def test_gates_all_pass() -> None:
    """Every gate passes on strong inputs; 3 of 4 positive years is enough."""
    g = H.gates(_gi())
    assert g["all_pass"]
    assert g["failed"] == []
    assert g["values"]["gate_4"]["years_ic_positive"] == 3
    assert not g["ic_without_money"]


@pytest.mark.parametrize(
    ("kw", "failed"),
    [
        ({"ic": -0.01, "ic_t": 3.0}, ["1"]),
        ({"ic_t": 1.99}, ["1"]),
        ({"daily_mean_rt": -0.1}, ["2"]),
        ({"daily_nw_t": 1.64}, ["2"]),
        ({"net_per_trade_rt": 0.49}, ["3"]),
        ({"ic_by_year": {"2019": 0.1, "2020": 0.2, "2021": -0.05, "2022": math.nan}}, ["4"]),
        ({"ic_t": math.nan, "daily_nw_t": math.nan}, ["1", "2"]),
    ],
)
def test_each_gate_fails_alone(kw: dict[str, Any], failed: list[str]) -> None:
    """Each gate fails on its own input only."""
    g = H.gates(_gi(**kw))
    assert g["failed"] == failed
    assert not g["all_pass"]


def test_gate_boundaries_are_inclusive_where_written() -> None:
    """Gate 1 t >= 2.0, NW t >= 1.65 and net >= 0.5 RT pass at equality; IC 0 fails."""
    assert H.gates(_gi(ic_t=2.0, daily_nw_t=1.65, net_per_trade_rt=0.5))["all_pass"]
    assert not H.gates(_gi(ic=0.0))["pass"]["1"]
    assert not H.gates(_gi(daily_mean_rt=0.0))["pass"]["2"]


@pytest.mark.parametrize(
    ("kw", "flag"),
    [
        ({"net_per_trade_rt": 0.1}, True),
        ({"daily_nw_t": 0.3}, True),
        ({"daily_mean_rt": -0.2, "net_per_trade_rt": -0.3}, True),
        ({}, False),  # money passes too: a full pass, not A1
        ({"ic_t": 1.5, "net_per_trade_rt": 0.1}, False),  # gate 1 fails
        ({"ic_by_year": {"2019": 0.1, "2020": -0.1, "2021": -0.1, "2022": 0.1}}, False),
    ],
)
def test_ic_without_money_flag(kw: dict[str, Any], flag: bool) -> None:
    """A1's case: gates 1 and 4 pass while gate 2 or 3 fails."""
    assert H.gates(_gi(**kw))["ic_without_money"] is flag


def test_holm_thresholds_are_half_level() -> None:
    """2.24 and 1.96 are the one-sided normal quantiles at half of 2.5% and 5%."""
    assert (H.T_IC, H.T_NW, H.T_IC_HOLM, H.T_NW_HOLM) == (2.0, 1.65, 2.24, 1.96)
    assert norm.ppf(1 - 0.025 / 2) == pytest.approx(H.T_IC_HOLM, abs=0.005)
    assert norm.ppf(1 - 0.05 / 2) == pytest.approx(H.T_NW_HOLM, abs=0.005)
    assert H.p_one_sided(1.96) == pytest.approx(0.025, abs=1e-4)
    assert H.p_one_sided(math.nan) == 1.0


def test_holm_smaller_p_first_at_strict_thresholds() -> None:
    """h15 has the larger t: tested at 2.24 / 1.96; t 2.2 fails, so h30 is not tested."""
    res = H.holm({30: _gi(ic_t=3.0), 15: _gi(ic_t=3.5)})
    assert res["order"] == [15, 30]
    assert res["first"]["thresholds"] == {"gate_1_ic_t": 2.24, "gate_2_nw_t": 1.96}
    assert res["second"]["thresholds"] == {"gate_1_ic_t": 2.0, "gate_2_nw_t": 1.65}
    assert res["pass"] == {"15": True, "30": True}
    strict = H.holm({30: _gi(ic_t=2.1), 15: _gi(ic_t=2.2)})
    assert strict["pass"] == {"15": False, "30": False}
    assert not strict["second"]["tested"]
    assert strict["second"]["all_pass"]  # it would pass unadjusted, but Holm stops


def test_holm_nw_gate_at_strict_level_and_tie() -> None:
    """Holm's first horizon needs NW t >= 1.96; equal p puts h30 first."""
    res = H.holm({30: _gi(ic_t=3.0, daily_nw_t=1.9), 15: _gi(ic_t=2.5)})
    assert res["order"] == [30, 15]
    assert res["first"]["failed"] == ["2"]
    assert res["pass"] == {"30": False, "15": False}
    assert H.holm({15: _gi(ic_t=2.5), 30: _gi(ic_t=2.5)})["order"] == [30, 15]


def test_holm_ic_for_a1() -> None:
    """A1's IC claim uses the same order: 2.24 first, 2.0 second only after the first passes."""
    money_fails = {"net_per_trade_rt": 0.1, "daily_nw_t": 0.2}
    res = H.holm_ic({30: _gi(ic_t=2.6, **money_fails), 15: _gi(ic_t=2.1, **money_fails)})
    assert res["order"] == [30, 15]
    assert res["pass"] == {"30": True, "15": True}
    stop = H.holm_ic({30: _gi(ic_t=2.1), 15: _gi(ic_t=2.2)})
    assert stop["order"] == [15, 30]
    assert stop["pass"] == {"15": False, "30": False}


def _decide(g30: Any, g15: Any) -> Any:
    inputs = {30: g30, 15: g15}
    return H.decide(H.gates(g30), H.holm(inputs), H.holm_ic(inputs))


def test_decide_watch_on_primary_pass() -> None:
    """An h30 pass gives watch and points to holdout B with all four gates."""
    d = _decide(_gi(ic_t=2.1), _gi(ic_t=1.0))
    assert (d["verdict"], d["passed_horizons"], d["use"]) == ("watch", [30], "none")
    assert "all four gates" in d["next"]


def test_decide_watch_on_h15_only() -> None:
    """An h15 pass under Holm alone gives watch for h15."""
    d = _decide(_gi(ic_t=1.5), _gi(ic_t=2.5))
    assert (d["verdict"], d["passed_horizons"]) == ("watch", [15])


def test_decide_reject_gate_1_both_closes() -> None:
    """Gate 1 failing on both horizons is the efficiency finding; B is not run."""
    d = _decide(_gi(ic_t=1.2), _gi(ic=-0.05))
    assert (d["verdict"], d["use"]) == ("rejected", "none")
    assert "efficiency finding" in d["reason"]
    assert "not run" in d["next"]


def test_decide_a1_on_h30() -> None:
    """IC passes, money fails at h30: forecast-layer candidate, B for gates 1 and 4 only."""
    d = _decide(_gi(net_per_trade_rt=0.1), _gi(ic_t=1.0, net_per_trade_rt=0.1))
    assert (d["verdict"], d["use"]) == ("rejected", "forecast-layer candidate")
    assert d["forecast_layer_horizons"] == [30]
    assert "gates 1 and 4 only" in d["next"]


def test_decide_a1_on_h15_needs_holm() -> None:
    """At h15 the IC claim needs Holm: t 2.1 passes only if h30 passed first."""
    weak = {"net_per_trade_rt": 0.1}
    d = _decide(_gi(ic_t=1.0, **weak), _gi(ic_t=2.3, **weak))  # h15 first, 2.3 >= 2.24
    assert d["forecast_layer_horizons"] == [15]
    d2 = _decide(_gi(ic_t=1.0, **weak), _gi(ic_t=2.1, **weak))  # h15 first, 2.1 < 2.24
    assert d2["use"] == "none"
    assert "efficiency finding" in d2["reason"]  # gate 1 fails at h30 and (Holm) at h15
    d3 = _decide(_gi(ic_t=2.6, **weak), _gi(ic_t=2.1, **weak))  # h30 first passes 1 and 4
    assert d3["forecast_layer_horizons"] == [30, 15]


def test_decide_other_failures_close() -> None:
    """Gate 1 passes but gate 4 fails (and money fails): rejected and closed, no A1."""
    bad_years = {"2019": 0.1, "2020": -0.1, "2021": -0.1, "2022": 0.1}
    d = _decide(
        _gi(ic_by_year=bad_years, net_per_trade_rt=0.1), _gi(ic_t=1.0, net_per_trade_rt=0.1)
    )
    assert (d["verdict"], d["use"]) == ("rejected", "none")
    assert "gates failed" in d["reason"]


def test_decide_pass_with_a1_on_the_other_horizon() -> None:
    """A full pass at h30 with IC-only at h15 is watch, h15 listed as forecast layer."""
    d = _decide(_gi(ic_t=2.6), _gi(ic_t=2.1, net_per_trade_rt=0.1))
    assert d["verdict"] == "watch"
    assert d["passed_horizons"] == [30]
    assert d["forecast_layer_horizons"] == [15]


# --------------------------------------------------------------------------------------------
# Money in round trips, stream correlation, output hygiene
# --------------------------------------------------------------------------------------------


def _matrix(n_sess: int) -> Any:
    days = tuple(d.date() for d in pd.bdate_range("2019-01-02", periods=n_sess))
    k = len(E.GRID)
    sess = np.repeat(np.arange(n_sess, dtype=np.int64), k)
    return E.Matrix(
        names=("a",),
        raw=np.zeros((n_sess * k, 1)),
        x=np.zeros((n_sess * k, 1)),
        y=np.zeros(n_sess * k),
        y_late=np.zeros(n_sess * k),
        sess=sess,
        dates=days,
        year=np.full(n_sess * k, 2019, dtype=np.int64),
        offset=np.tile(E.GRID, n_sess),
        daily_ret=np.linspace(-1.0, 1.0, n_sess),
    )


def test_money_in_round_trips_known_answer() -> None:
    """Gross 3 RT and 1 RT on two of ten sessions; the stress run deducts two round trips."""
    rt = 0.25
    m = _matrix(10)
    k = len(E.GRID)
    trades = pd.DataFrame(
        {"row": [0, 3 * k], "sess": [0, 3], "side": [1, -1], "gross_bp": [3 * rt, 1 * rt]}
    )
    window = np.arange(10, dtype=np.int64)
    mon, daily = H.money_rt(trades, m, window, rt)
    assert mon["gross_per_trade_rt"] == pytest.approx(2.0)
    assert mon["net_per_trade_rt"] == pytest.approx(1.0)
    assert mon["daily_net_mean_rt"] == pytest.approx(0.2)
    assert mon["orders_per_day"] == pytest.approx(0.4)
    assert mon["best_day"]["net_rt"] == pytest.approx(2.0)
    assert mon["best_day"]["date"] == m.dates[0].isoformat()
    assert mon["daily_net_mean_without_best5_rt"] == pytest.approx(0.0)
    assert daily.sum() == pytest.approx(2.0)
    assert len(daily) == 10
    stress, _ = H.money_rt(trades, m, window, rt, stress=2.0)
    assert stress["gross_per_trade_rt"] == pytest.approx(2.0)
    assert stress["net_per_trade_rt"] == pytest.approx(0.0)
    assert stress["daily_net_mean_rt"] == pytest.approx(0.0)
    text = json.dumps(H.clean(mon))
    assert "_bp" not in text  # every amount in round trips
    assert H.cost_leaks(H.clean(mon)) == []


def test_stream_correlation_known_answer() -> None:
    """A linear function of the stream's P&L correlates 1 on the shared active days."""
    days = [d.date() for d in pd.bdate_range("2019-01-02", periods=40)]
    active = np.zeros(40, dtype=bool)
    active[::4] = True
    net = np.where(active, np.arange(40, dtype=float) - 20.0, 0.0)
    streams = pd.DataFrame(
        {"session_date": days, "net_bp": net, "active": active, "sleeve": "S", "window": "v"}
    )
    y = np.where(active, 2.0 * net + 1.0, 0.0)[:36]
    intra = pd.Series(y, index=pd.Index(days[:36]))
    r = H.stream_correlation(intra, streams, "S")
    assert r["common_sessions"] == 36
    assert r["corr_sleeve_active_days"] == pytest.approx(1.0)
    assert r["corr_intra1_trading_days"] == pytest.approx(1.0)
    with pytest.raises(ValueError, match="not found"):
        H.stream_correlation(intra, streams, "absent")


def test_clean_and_cost_scrub() -> None:
    """JSON cleaning and the cost-field scrub."""
    obj = {"a": np.float64(1.5), "b": [np.int64(2), math.nan], "d": dt.date(2020, 1, 2)}
    assert H.clean(obj) == {"a": 1.5, "b": [2, None], "d": "2020-01-02"}
    with pytest.raises(TypeError):
        H.clean({"x": object()})
    assert H.cost_leaks({"money": {"net_per_trade_rt": 1.0}, "cost_id": "desk-v1"}) == []
    assert H.cost_leaks({"m": {"round_trip_cost_bp": 0.1}, "x": [{"usd_per_trade": 3}]}) == [
        "/m/round_trip_cost_bp",
        "/x[0]/usd_per_trade",
    ]


def test_grid_rows() -> None:
    """Row indices of chosen sessions in a session-major matrix."""
    order = [dt.date(2019, 1, d) for d in (2, 3, 4)]
    got = H.grid_rows(order, [order[2], order[0]], 2)
    assert got.tolist() == [4, 5, 0, 1]
    assert H.grid_rows(order, [], 2).size == 0


# --------------------------------------------------------------------------------------------
# Guards of the run
# --------------------------------------------------------------------------------------------


def _no(name: str) -> Any:
    def fail(*a: Any, **k: Any) -> Any:
        pytest.fail(f"{name} reached")

    return fail


def test_guard_needs_the_flag(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Without --run-holdout-once nothing runs and nothing is written."""
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", _no("git"))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main([]) == 2
    assert not any(tmp_path.iterdir())


def test_guard_dev_and_run_flags_conflict(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """The development check never runs together with the holdout."""
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", _no("git"))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-once", "--dev-check"]) == 2


def test_dev_check_reads_the_development_extract_only(monkeypatch: pytest.MonkeyPatch) -> None:
    """``--dev-check`` asks run() for 2016-2018 on intra1, never the holdout extract."""
    calls: list[tuple[Path, dt.date, tuple[int, ...]]] = []

    def fake_run(directory: Path, end: dt.date, years: Any, **k: Any) -> dict[str, Any]:
        calls.append((directory, end, tuple(years)))
        assert not k.get("holdout_confirmed", False)
        return {"decision": {}}

    monkeypatch.setattr(H, "run", fake_run)
    monkeypatch.setattr(H, "git", _no("git"))
    assert H.main(["--dev-check", "--no-codex"]) == 0
    assert calls == [(H.DEV_EXTRACT, H.DEV_END, H.TUNE_YEARS)]
    assert H.DEV_EXTRACT != H.EXTRACT


@pytest.mark.parametrize("existing", ["results.json", "REPORT.md"])
def test_guard_refuses_a_second_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, existing: str
) -> None:
    """An existing result stops the run before any data or git is touched."""
    (tmp_path / existing).write_text("{}")
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", _no("git"))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-once"]) == 2
    assert (tmp_path / existing).read_text() == "{}"
    assert H.refusal(["--run-holdout-once"], tmp_path / "absent") is None


def _fake_git(status: str, tracked: tuple[str, ...], changed: str = "") -> Any:
    def git(*args: str) -> str:
        match args[0]:
            case "status":
                return status
            case "ls-files":
                return "\n".join(tracked)
            case "diff":
                return changed if args[-1] == changed else ""
            case "rev-parse":
                return "0" * 40
        pytest.fail(f"unexpected git {args}")

    return git


@pytest.mark.parametrize(
    ("status", "tracked", "changed"),
    [
        (" M research/signals/INTRA-1/HOLDOUT.md", H.COMMITTED, ""),
        (" M research/signals/INTRA-1/README.md", H.COMMITTED, ""),
        (" M research/signals/INTRA-1/claude/intra1.py", H.COMMITTED, ""),
        ("?? research/signals/INTRA-1/holdout_intra1.py", H.COMMITTED[:2] + H.COMMITTED[3:], ""),
        ("", H.COMMITTED[:-1], ""),
        ("", H.COMMITTED, "research/signals/INTRA-1/claude/intra1.py"),
        ("", H.COMMITTED, "research/signals/INTRA-1/codex/intra1.py"),
    ],
)
def test_guard_refuses_uncommitted_or_changed_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    status: str,
    tracked: tuple[str, ...],
    changed: str,
) -> None:
    """A modified, untracked, missing or changed-since-frozen file stops the run."""
    monkeypatch.setattr(H, "OUT", tmp_path)
    monkeypatch.setattr(H, "git", _fake_git(status, tracked, changed))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-once"]) == 3
    assert not any(tmp_path.iterdir())


def test_committed_list_covers_plan_readme_engine_wrapper() -> None:
    """The files that must equal HEAD include the four HOLDOUT.md names and exist."""
    need = {
        "research/signals/INTRA-1/HOLDOUT.md",
        "research/signals/INTRA-1/README.md",
        "research/signals/INTRA-1/claude/intra1.py",
        "research/signals/INTRA-1/holdout_intra1.py",
    }
    assert need <= set(H.COMMITTED)
    root = HERE.parents[2]
    assert all((root / p).is_file() for p in H.COMMITTED)
    assert H.FROZEN == {
        "research/signals/INTRA-1/claude/intra1.py": "6e46071",
        "research/signals/INTRA-1/codex/intra1.py": "bacd1e0",
    }


def _inputs(tmp_path: Path) -> tuple[Path, Path, Path, Path]:
    out, extract = tmp_path / "holdout_a", tmp_path / "extract"
    streams, ref = tmp_path / "s.parquet", tmp_path / "r.parquet"
    extract.mkdir()
    (extract / "MANIFEST.json").write_text("{}")
    (extract / "desk_cost.toml").write_text("")
    streams.write_bytes(b"x")
    ref.write_bytes(b"x")
    return out, extract, streams, ref


def _point(monkeypatch: pytest.MonkeyPatch, out: Path, extract: Path, s: Path, r: Path) -> None:
    monkeypatch.setattr(H, "OUT", out)
    monkeypatch.setattr(H, "EXTRACT", extract)
    monkeypatch.setattr(H, "BOOK_STREAMS", s)
    monkeypatch.setattr(H, "REF_ROLLS", r)
    monkeypatch.setattr(H, "git", _fake_git("", H.COMMITTED))


@pytest.mark.parametrize("which", ["streams", "ref"])
def test_guard_refuses_missing_inputs(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, which: str
) -> None:
    """A missing book stream or roll table stops the run before it starts."""
    out, extract, streams, ref = _inputs(tmp_path)
    (streams if which == "streams" else ref).unlink()
    _point(monkeypatch, out, extract, streams, ref)
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-once"]) == 4
    assert not out.exists()


def _fake_result() -> dict[str, Any]:
    return {"decision": {"verdict": "rejected", "reason": "test"}}


def test_main_writes_once_and_records_provenance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """With the guards passed: written once, with the commit and the hashes."""
    out, extract, streams, ref = _inputs(tmp_path)
    calls: list[tuple[Path, bool, Path | None]] = []

    def fake_run(
        directory: Path, *, holdout_confirmed: bool = False, streams: Path | None = None
    ) -> dict[str, Any]:
        calls.append((directory, holdout_confirmed, streams))
        return _fake_result()

    _point(monkeypatch, out, extract, streams, ref)
    monkeypatch.setattr(H, "run", fake_run)
    monkeypatch.setattr(H, "report_md", lambda res: "report\n")
    assert H.main(["--run-holdout-once"]) == 0
    assert calls == [(extract, True, streams)]
    res = json.loads((out / "results.json").read_text())
    assert res["git_head"] == "0" * 40
    assert res["frozen_commits"] == {"engine": "6e46071", "codex": "bacd1e0"}
    assert {"holdout_intra1.py", "claude/intra1.py", "HOLDOUT.md"} <= set(res["sha256"])
    assert all(len(v) == 64 for v in res["sha256"].values())
    assert (out / "REPORT.md").read_text() == "report\n"
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-once"]) == 2


def test_exclusive_create_never_overwrites(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """If REPORT.md appears between the guard and the write, the write fails (mode 'x')."""
    out, extract, streams, ref = _inputs(tmp_path)
    out.mkdir()

    def racing_run(directory: Path, **k: Any) -> dict[str, Any]:
        (out / "REPORT.md").write_text("first")
        return _fake_result()

    _point(monkeypatch, out, extract, streams, ref)
    monkeypatch.setattr(H, "run", racing_run)
    monkeypatch.setattr(H, "report_md", lambda res: "second\n")
    with pytest.raises(FileExistsError):
        H.main(["--run-holdout-once"])
    assert (out / "REPORT.md").read_text() == "first"


def test_main_refuses_a_cost_field(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A numeric cost field in the result stops the write."""
    out, extract, streams, ref = _inputs(tmp_path)
    _point(monkeypatch, out, extract, streams, ref)
    monkeypatch.setattr(H, "run", lambda *a, **k: _fake_result() | {"daily_net_usd": 0.1})
    assert H.main(["--run-holdout-once"]) == 5
    assert not out.exists()


@pytest.mark.parametrize(
    ("end", "years"),
    [
        (dt.date(2022, 12, 31), (2019, 2020, 2021, 2022)),
        (dt.date(2019, 1, 1), (2016, 2017, 2018)),
        (dt.date(2018, 12, 31), (2017, 2018, 2019)),
    ],
)
def test_run_refuses_the_holdout_outside_main(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, end: dt.date, years: tuple[int, ...]
) -> None:
    """Holdout years or end need main's confirmation (refused before any data is read)."""
    monkeypatch.setattr(H, "reproduce_round6", _no("reproduce_round6"))
    monkeypatch.setattr(H, "prepare", _no("prepare"))
    with pytest.raises(PermissionError):
        H.run(tmp_path / "nowhere", end, years)


def test_run_refuses_the_holdout_extract_outside_main(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The holdout extract is refused even for development years; so is the default call."""
    monkeypatch.setattr(H, "reproduce_round6", _no("reproduce_round6"))
    with pytest.raises(PermissionError):
        H.run(H.EXTRACT, H.DEV_END, H.TUNE_YEARS)
    with pytest.raises(PermissionError):
        H.run(tmp_path / "nowhere")


def test_frozen_choices() -> None:
    """The frozen model, years, start and streams of HOLDOUT.md."""
    assert H.CHOSEN.label == "M2_iter=300"
    assert (H.CHOSEN.kind, H.CHOSEN.value) == ("M2", 300)
    assert H.HOLDOUT_YEARS == (2019, 2020, 2021, 2022)
    assert dt.date(2010, 6, 7) == H.START
    assert H.SLEEVES == ("EOM-1 ZF", "OPS-1 H1", "FOMC-1 H1")
    assert H.PRIMARY_H == 30
    assert H.MIN_NET_RT == 0.5


# --------------------------------------------------------------------------------------------
# The extract script's refusals (synthetic tables; no 2023+ row may pass)
# --------------------------------------------------------------------------------------------


def test_extract_span_refuses_2023(tmp_path: Path) -> None:
    """A session on or after 2023-01-01 (or before the start) in a table is refused."""
    con = X.connect_utc()
    ok, late, early = tmp_path / "ok.parquet", tmp_path / "late.parquet", tmp_path / "early.parquet"
    for path, days in (
        (ok, ["2010-06-08", "2022-12-30"]),
        (late, ["2022-12-30", "2023-01-03"]),
        (early, ["2010-06-04", "2022-12-30"]),
    ):
        pd.DataFrame({"session_date": pd.to_datetime(days).date}).to_parquet(path)
    assert X.check_span(con, ok, "ok") == ("2010-06-08", "2022-12-30")
    with pytest.raises(ValueError, match="on or after 2023-01-01"):
        X.check_span(con, late, "late")
    with pytest.raises(ValueError, match="before 2010-06-07"):
        X.check_span(con, early, "early")


def _cal(days: list[str]) -> pd.DataFrame:
    return pd.DataFrame({"operationDate": days, "closeTime": ["11:00"] * len(days)})


def test_extract_calendar_checks() -> None:
    """A 2023 row, a missing holdout year, or a changed development row is refused."""
    dev = _cal(["2018-05-01"])
    full = _cal(["2018-05-01", "2019-03-01", "2020-03-01", "2021-03-01", "2022-03-01"])
    assert X.check_calendar(full, "operationDate", dev, "fed_tsy_ops.csv") == 5
    with pytest.raises(ValueError, match="on or after"):
        X.check_calendar(
            _cal([*full["operationDate"], "2023-01-03"]), "operationDate", dev, "fed_tsy_ops.csv"
        )
    with pytest.raises(ValueError, match=r"no rows in \[2021\]"):
        X.check_calendar(
            full.loc[full["operationDate"] != "2021-03-01"], "operationDate", dev, "fed_tsy_ops.csv"
        )
    with pytest.raises(ValueError, match="differ from intra1"):
        X.check_calendar(full, "operationDate", _cal(["2018-05-02"]), "fed_tsy_ops.csv")


def _write_part(path: Path, days: list[str]) -> None:
    trade = [dt.date.fromisoformat(d) for d in days]
    table = pd.DataFrame({"trade_date": pd.Series(trade, dtype="object"), "v": range(len(days))})
    table.astype({"v": "int64"}).to_parquet(path)


def _options_tree(root: Path, years: dict[int, list[str]]) -> None:
    for y, days in years.items():
        d = root / f"year={y}"
        d.mkdir(parents=True)
        _write_part(d / "part.parquet", days)


A_2018: Any = dataclasses.replace(X.A, option_years=tuple(range(2018, 2023)))


@pytest.fixture
def options_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path, Path]:
    """Synthetic option sources (one table, 2018 and 2019-2022) and a development extract."""
    src, dev, out = tmp_path / "src", tmp_path / "dev", tmp_path / "out"
    years = {y: [f"{y}-03-01", f"{y}-06-01"] for y in range(2018, 2023)}
    _options_tree(src, years)
    _options_tree(dev / "options" / "oi", {2018: years[2018]})
    monkeypatch.setattr(X, "OPTIONS", {"oi": src})
    out.mkdir()
    return src, dev, out


def test_extract_options_copy_and_check(options_env: tuple[Path, Path, Path]) -> None:
    """The partitions are copied and counted when every check passes."""
    _, dev, out = options_env
    counts = X.copy_options(out, dev, A_2018)
    assert counts == {"oi": {str(y): 2 for y in range(2018, 2023)}}
    assert (out / "options" / "oi" / "year=2022" / "part.parquet").is_file()


@pytest.mark.parametrize(
    ("year", "days", "match"),
    [
        (2022, ["2022-03-01", "2023-01-03"], "on or after 2023-01-01"),
        (2021, ["2021-03-01", "2022-01-03"], "outside 2021"),
        (2020, [], "no rows"),
        (2018, ["2018-03-01", "2018-06-02"], "rows before 2019-01-01 differ from dev"),
    ],
)
def test_extract_options_refusals(
    options_env: tuple[Path, Path, Path], year: int, days: list[str], match: str
) -> None:
    """A 2023 trade date, a wrong year, an empty holdout year or a changed 2018 row is refused."""
    src, dev, out = options_env
    _write_part(src / f"year={year}" / "part.parquet", days)
    with pytest.raises(ValueError, match=match):
        X.copy_options(out, dev, A_2018)


def test_extract_build_refuses_existing_output_or_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The extract is never overwritten and is not rebuilt once holdout A has run."""
    win = {"holdout": ["2019-01-01", "2022-12-31"]}
    done = tmp_path / "results.json"
    done.write_text("{}")
    assert X.A.results.is_file()  # holdout A has run: the real extract is never rebuilt
    with pytest.raises(FileExistsError, match="has run"):
        X.build(tmp_path / "new", win=win)
    with pytest.raises(FileExistsError, match="has run"):
        X.build(tmp_path / "new", win=win, h=dataclasses.replace(X.A, results=done))
    fresh = dataclasses.replace(X.A, results=tmp_path / "absent.json")
    (tmp_path / "exists").mkdir()
    with pytest.raises(FileExistsError, match="never overwritten"):
        X.build(tmp_path / "exists", win=win, h=fresh)
    with pytest.raises(ValueError, match="differs from the plan"):
        X.build(tmp_path / "new", win={"holdout": ["2019-01-01", "2023-06-30"]}, h=fresh)


# --------------------------------------------------------------------------------------------
# Holdout B: Amendment A1's decision on gates 1 and 4 (HOLDOUT_B.md)
# --------------------------------------------------------------------------------------------

B_YEARS = {"2023": 0.02, "2024": 0.03, "2025": 0.01, "2026": 0.02}
NO_MONEY = {"daily_mean_rt": -1.9, "daily_nw_t": -1.3, "net_per_trade_rt": -0.6}


def _gb(**kw: Any) -> Any:
    """Gate inputs of a holdout B horizon: IC passes, money fails (as on holdout A)."""
    return _gi(**({"ic_by_year": B_YEARS} | NO_MONEY | kw))


def _decide_b(g30: Any, g15: Any) -> Any:
    inputs = {30: g30, 15: g15}
    return H.decide_b(H.gates(g30), H.holm_ic(inputs))


def test_b_frozen_window() -> None:
    """Holdout B predicts 2023-2026 to 2026-11-20 from the A start; the plan and config agree."""
    assert H.HOLDOUT_B_YEARS == (2023, 2024, 2025, 2026)
    assert (dt.date(2023, 1, 1), dt.date(2026, 11, 20)) == (H.HOLDOUT_B_START, H.HOLDOUT_B_END)
    assert H.HOLDOUT_B_DATES == ["2023-01-01", "2026-11-20"]
    assert H.SPAN_B == ["2010-06-07", "2026-11-21"]
    assert (X.B.window, X.B.years, X.B.last) == (
        tuple(H.HOLDOUT_B_DATES),
        H.HOLDOUT_B_YEARS,
        "2026-11-20",
    )
    assert X.B.dev == X.A.output  # checked equal to intra1_ha before 2023
    assert X.B.output == H.EXTRACT_B
    assert H.EXTRACT_B != H.EXTRACT
    assert H.OUT_B.name == "holdout_b"
    assert X.B.results == H.OUT_B / "results.json"
    toml = (HERE.parents[2] / "configs" / "holdouts.toml").read_text()
    assert 'holdout_b = ["2023-01-01", "2026-11-20"]' in toml


def test_b_decide_confirms_both_with_money_failing() -> None:
    """Gates 1 and 4 hold on both horizons: watch, combination candidate; money never decides."""
    d = _decide_b(_gb(ic_t=2.8), _gb(ic_t=4.0))
    assert (d["verdict"], d["stage"], d["use"]) == ("watch", "holdout", "combination candidate")
    assert d["confirmed_horizons"] == [30, 15]
    assert "book input" in d["reason"]
    assert "never as a sleeve" in d["next"]


def test_b_decide_closes_when_neither_confirms() -> None:
    """Gate 1 fails at h30 (t 1.9) and h15 (Holm first, t 2.1 < 2.24): closed."""
    d = _decide_b(_gb(ic_t=1.9), _gb(ic_t=2.1))
    assert (d["verdict"], d["stage"], d["use"]) == ("rejected", "closed", "none")
    assert d["confirmed_horizons"] == []
    assert "efficiency finding" in d["next"]


def test_b_decide_h30_uses_its_unadjusted_threshold() -> None:
    """h30 at t 2.1 confirms on its own 2.0 even though Holm's first step (2.24) fails it."""
    d = _decide_b(_gb(ic_t=2.1), _gb(ic_t=1.5))
    assert d["confirmed_horizons"] == [30]
    assert d["by_horizon"]["15"]["confirmed"] is False
    # h30 first in the Holm order (smaller p) and below 2.24: h15 is not tested
    d2 = _decide_b(_gb(ic_t=2.1), _gb(ic_t=2.05))
    assert d2["confirmed_horizons"] == [30]


def test_b_decide_h15_under_holm() -> None:
    """h15 first needs 2.24; h15 second needs 2.0 after h30 passes 2.24."""
    assert _decide_b(_gb(ic_t=1.0), _gb(ic_t=2.3))["confirmed_horizons"] == [15]
    assert _decide_b(_gb(ic_t=1.0), _gb(ic_t=2.2))["confirmed_horizons"] == []
    assert _decide_b(_gb(ic_t=2.6), _gb(ic_t=2.05))["confirmed_horizons"] == [30, 15]
    assert _decide_b(_gb(ic_t=2.6), _gb(ic_t=1.95))["confirmed_horizons"] == [30]


def test_b_decide_negative_ic_fails_gate_1() -> None:
    """A large negative IC never confirms, whatever its t."""
    d = _decide_b(_gb(ic=-0.03, ic_t=-3.0), _gb(ic=-0.02, ic_t=-4.0))
    assert d["use"] == "none"


@pytest.mark.parametrize(
    ("years", "positive", "ok"),
    [
        ({"2023": 0.02, "2024": 0.03, "2025": 0.01, "2026": -0.01}, 3, True),  # 2026 partial < 0
        ({"2023": -0.02, "2024": 0.03, "2025": 0.01, "2026": 0.004}, 3, True),  # 2026 counts
        ({"2023": -0.02, "2024": 0.03, "2025": 0.01, "2026": -0.001}, 2, False),
        ({"2023": 0.02, "2024": -0.03, "2025": 0.01, "2026": math.nan}, 2, False),  # no 2026
        ({"2023": 0.02, "2024": 0.03, "2025": 0.0, "2026": 0.01}, 3, True),  # IC 0 is not > 0
    ],
)
def test_b_year_gate_with_2026_partial(years: dict[str, float], positive: int, ok: bool) -> None:
    """Gate 4 counts 2026 (to 2026-11-20) as one of the four years; it decides with gate 1."""
    g = H.gates(_gb(ic_by_year=years))
    assert g["values"]["gate_4"]["years_ic_positive"] == positive
    assert g["pass"]["4"] is ok
    d = _decide_b(_gb(ic_by_year=years, ic_t=3.0), _gb(ic_by_year=years, ic_t=3.5))
    assert (d["verdict"] == "watch") is ok


def test_b_half_day_list_to_the_window_end() -> None:
    """The fixed list to 2026-11-20 includes Good Friday 2026 and stops before Thanksgiving."""
    got = H.fixed_half_days(dt.date(2026, 1, 1), H.HOLDOUT_B_END)
    assert [d.isoformat() for d in got] == ["2026-04-03", "2026-07-03"]


def _b_result(verdict: str = "watch") -> dict[str, Any]:
    """A results dict with every field the holdout B report reads (synthetic numbers)."""
    inputs = {30: _gb(ic_t=2.8), 15: _gb(ic_t=4.0)}
    primary, hol, a1 = H.gates(inputs[30]), H.holm(inputs), H.holm_ic(inputs)
    if verdict != "watch":
        inputs = {30: _gb(ic_t=1.0), 15: _gb(ic_t=1.0)}
        primary, hol, a1 = H.gates(inputs[30]), H.holm(inputs), H.holm_ic(inputs)
    money = {
        "trades": 10,
        "trades_per_day": 1.0,
        "hit_rate_gross": 0.5,
        "gross_per_trade_rt": 0.3,
        "net_per_trade_rt": -0.7,
        "daily_net_mean_rt": -0.7,
        "daily_net_nw_t": -1.0,
        "best_day": {"net_rt": 2.0, "date": "2024-01-02"},
        "worst_day": {"net_rt": -2.0, "date": "2024-01-03"},
        "daily_net_mean_without_best5_rt": -0.9,
        "orders_per_day": 2.0,
        "long_share": 0.5,
        "corr_daily_pnl_own_daily_return": 0.0,
        "hit_rate_net": 0.45,
    }
    ic = {"ic": 0.02, "se": 0.007, "t": 2.8, "n": 100, "sessions": 10}
    hz = {
        "ic": ic,
        "ic_by_year": dict.fromkeys(B_YEARS, ic),
        "ic_year_demeaned_diagnostic": 0.02,
        "money_primary": money,
        "money_stress_two_round_trips": money,
        "money_secondary_3rt": money,
        "deciles": [],
    }
    repro = {"ic_chosen": {"pooled": {"ic": 0.0233, "t": 2.57}}, "chosen": "M2_iter=300"}
    half = {
        "dropped_half_day_total": 0,
        "fixed_list_only": 0,
        "engine_rule_only": 0,
        "both_rules": 0,
        "fixed_list_only_dates": [],
    }
    return H.clean(
        {
            "model": "M2_iter=300",
            "decision": H.decide_b(primary, a1),
            "gates_h30_primary": primary,
            "holm": hol,
            "holm_ic_a1": a1,
            "reproduction_round6": {"horizons": {"h15": repro, "h30": repro}},
            "hygiene": {
                "weekend_roll_rows_removed": {},
                "half_days": {"predicted_years": half},
                "days_to_me_differences": {"all_years": 0, "predicted_years": []},
            },
            "zn_session_counts": [],
            "window": {"predicted_years": list(H.HOLDOUT_B_YEARS)},
            "horizons": {"h30": hz, "h15": hz},
            "block_f": {
                h: {
                    "ic_with_f": ic,
                    "ic_with_f_minus_without": {"diff": 0.0, "t": 0.0},
                    "money_primary_with_f": money,
                }
                for h in ("h30", "h15")
            },
            "replication": {},
        }
    )


def test_b_report_shows_the_a1_decision() -> None:
    """The B report leads with gates 1 and 4 and lists gates 2 and 3 as reported only."""
    text = H.report_md(_b_result(), "B")
    assert text.startswith("# INTRA-1 holdout B (2023-01-01..2026-11-20), run once")
    assert "**watch** (stage holdout, use combination candidate)" in text
    assert "| h30 primary (unadjusted) | 0.0300 (t 2.80; needs 2) pass |" in text
    assert "4 of 4 (2023 0.0200, 2024 0.0300, 2025 0.0100, 2026 0.0200) pass | confirmed |" in text
    assert "| h15 Holm first | 0.0300 (t 4.00; needs 2.24) pass |" in text
    assert "Gates 2 and 3 (reported only; they never decide on holdout B)" in text
    closed = H.report_md(_b_result("rejected"), "B")
    assert "**rejected** (stage closed, use none)" in closed
    assert "not tested" in closed or "not confirmed" in closed


# --------------------------------------------------------------------------------------------
# Holdout B guards
# --------------------------------------------------------------------------------------------


def _a_done(out_a: Path, use: str = "forecast-layer candidate") -> Path:
    out_a.mkdir(parents=True, exist_ok=True)
    (out_a / "results.json").write_text(json.dumps({"decision": {"use": use}}))
    return out_a


def _point_b(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path]:
    """Point holdout B at temporary folders with holdout A done and every input present."""
    out_b, extract, streams, ref = _inputs(tmp_path)
    out_b = tmp_path / "holdout_b"
    monkeypatch.setattr(H, "OUT", _a_done(tmp_path / "holdout_a"))
    monkeypatch.setattr(H, "OUT_B", out_b)
    monkeypatch.setattr(H, "EXTRACT_B", extract)
    monkeypatch.setattr(H, "BOOK_STREAMS", streams)
    monkeypatch.setattr(H, "REF_ROLLS", ref)
    monkeypatch.setattr(H, "git", _fake_git("", H.COMMITTED_B))
    return out_b, extract


@pytest.mark.parametrize(
    "argv",
    [
        ["--run-holdout-b-once", "--run-holdout-once"],
        ["--run-holdout-b-once", "--dev-check"],
        ["--run-holdout-b-once", "--reproduce-on-b-extract"],
    ],
)
def test_b_guard_flag_conflicts(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, argv: list[str]
) -> None:
    """Holdout B runs only with its own flag alone."""
    out_b, _ = _point_b(monkeypatch, tmp_path)
    monkeypatch.setattr(H, "git", _no("git"))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(argv) == 2
    assert not out_b.exists()


def test_b_guard_needs_its_flag() -> None:
    """Without --run-holdout-b-once refusal_b refuses; holdout A's flag never starts B."""
    assert "only with --run-holdout-b-once" in str(H.refusal_b([], Path("x"), Path("y")))
    assert "only with --run-holdout-b-once" in str(
        H.refusal_b(["--run-holdout-once"], Path("x"), Path("y"))
    )


@pytest.mark.parametrize("existing", ["results.json", "REPORT.md"])
def test_b_guard_refuses_a_second_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, existing: str
) -> None:
    """An existing holdout B result stops the run before git or data."""
    out_b, _ = _point_b(monkeypatch, tmp_path)
    out_b.mkdir()
    (out_b / existing).write_text("{}")
    monkeypatch.setattr(H, "git", _no("git"))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-b-once"]) == 2
    assert (out_b / existing).read_text() == "{}"


@pytest.mark.parametrize("use", [None, "none", "combination candidate"])
def test_b_guard_needs_holdout_a_with_a1(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, use: str | None
) -> None:
    """Holdout B starts only after holdout A ended in Amendment A1's outcome."""
    out_b, _ = _point_b(monkeypatch, tmp_path)
    out_a = tmp_path / "a_other"
    if use is not None:
        _a_done(out_a, use)
    monkeypatch.setattr(H, "OUT", out_a)
    monkeypatch.setattr(H, "git", _no("git"))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-b-once"]) == 2
    assert not out_b.exists()


def test_b_guard_on_the_real_repository() -> None:
    """In this repository holdout A ran with A1's outcome and holdout B has not run."""
    assert H.refusal_b(["--run-holdout-b-once"], H.OUT_B, H.OUT) is None
    assert json.loads((H.OUT / "results.json").read_text())["decision"]["use"] == H.A_USE


@pytest.mark.parametrize(
    ("status", "tracked", "changed"),
    [
        (" M research/signals/INTRA-1/HOLDOUT_B.md", H.COMMITTED_B, ""),
        (" M research/signals/INTRA-1/HOLDOUT.md", H.COMMITTED_B, ""),
        (" M research/signals/INTRA-1/README.md", H.COMMITTED_B, ""),
        (" M research/signals/INTRA-1/holdout_intra1.py", H.COMMITTED_B, ""),
        (" M research/signals/INTRA-1/claude/intra1.py", H.COMMITTED_B, ""),
        ("?? research/signals/INTRA-1/HOLDOUT_B.md", H.COMMITTED_B[:-2] + H.COMMITTED_B[-1:], ""),
        ("", H.COMMITTED_B[:-1], ""),
        ("", H.COMMITTED_B, "research/signals/INTRA-1/claude/intra1.py"),
    ],
)
def test_b_guard_refuses_uncommitted_or_changed_files(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    status: str,
    tracked: tuple[str, ...],
    changed: str,
) -> None:
    """HOLDOUT_B.md, HOLDOUT.md, the README, the engine and the wrapper must equal HEAD."""
    out_b, _ = _point_b(monkeypatch, tmp_path)
    monkeypatch.setattr(H, "git", _fake_git(status, tracked, changed))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-b-once"]) == 3
    assert not out_b.exists()


def test_b_committed_list() -> None:
    """The B list is A's list plus HOLDOUT_B.md and holdout A's result, all present."""
    assert set(H.COMMITTED) < set(H.COMMITTED_B)
    assert {
        "research/signals/INTRA-1/HOLDOUT_B.md",
        "research/signals/INTRA-1/HOLDOUT.md",
        "research/signals/INTRA-1/README.md",
        "research/signals/INTRA-1/claude/intra1.py",
        "research/signals/INTRA-1/holdout_intra1.py",
        "research/signals/INTRA-1/holdout_a/results.json",
    } <= set(H.COMMITTED_B)
    root = HERE.parents[2]
    assert all((root / p).is_file() for p in H.COMMITTED_B)


def test_b_guard_refuses_missing_extract(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A missing B extract manifest stops the run."""
    out_b, extract = _point_b(monkeypatch, tmp_path)
    (extract / "MANIFEST.json").unlink()
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-b-once"]) == 4
    assert not out_b.exists()


def test_b_main_writes_once_with_provenance(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """B runs the B extract for 2023-2026 to 2026-11-20, writes once, records HOLDOUT_B.md."""
    out_b, extract = _point_b(monkeypatch, tmp_path)
    calls: list[tuple[Any, ...]] = []

    def fake_run(directory: Path, end: dt.date, years: Any, **k: Any) -> dict[str, Any]:
        calls.append((directory, end, tuple(years), k["holdout_confirmed"], k["which"]))
        return _fake_result()

    monkeypatch.setattr(H, "run", fake_run)
    monkeypatch.setattr(H, "report_md", lambda res, which="A": f"report {which}\n")
    assert H.main(["--run-holdout-b-once"]) == 0
    assert calls == [(extract, dt.date(2026, 11, 20), (2023, 2024, 2025, 2026), True, "B")]
    res = json.loads((out_b / "results.json").read_text())
    assert res["git_head"] == "0" * 40
    assert res["run"].startswith("holdout B")
    assert {
        "HOLDOUT_B.md",
        "HOLDOUT.md",
        "README.md",
        "claude/intra1.py",
        "holdout_intra1.py",
    } <= set(res["sha256"])
    assert res["sha256"]["HOLDOUT_B.md"] == H.sha256(H.PLAN_B)
    assert all(len(v) == 64 for v in res["sha256"].values())
    assert (out_b / "REPORT.md").read_text() == "report B\n"
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-b-once"]) == 2


def test_b_exclusive_create(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A results.json appearing during the run is never overwritten (mode 'x')."""
    out_b, _ = _point_b(monkeypatch, tmp_path)

    def racing_run(*a: Any, **k: Any) -> dict[str, Any]:
        out_b.mkdir()
        (out_b / "results.json").write_text("first")
        return _fake_result()

    monkeypatch.setattr(H, "run", racing_run)
    monkeypatch.setattr(H, "report_md", lambda res, which="A": "second\n")
    with pytest.raises(FileExistsError):
        H.main(["--run-holdout-b-once"])
    assert (out_b / "results.json").read_text() == "first"


def test_b_main_refuses_a_cost_field(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """A numeric cost field in the B result stops the write."""
    out_b, _ = _point_b(monkeypatch, tmp_path)
    monkeypatch.setattr(H, "run", lambda *a, **k: _fake_result() | {"rt_cost_bp": 0.1})
    assert H.main(["--run-holdout-b-once"]) == 5
    assert not out_b.exists()


def test_a_refuses_to_run_again_on_the_real_repository(monkeypatch: pytest.MonkeyPatch) -> None:
    """Holdout A's real result exists, so its flag stops before git or data (unchanged path)."""
    assert (H.OUT / "results.json").is_file()
    monkeypatch.setattr(H, "git", _no("git"))
    monkeypatch.setattr(H, "run", _no("run"))
    assert H.main(["--run-holdout-once"]) == 2
    assert H.refusal(["--run-holdout-once"], H.OUT) is not None


def test_run_refuses_the_b_extract_and_b_years_outside_main(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The B extract, B years or B end need main's confirmation."""
    monkeypatch.setattr(H, "reproduce_round6", _no("reproduce_round6"))
    monkeypatch.setattr(H, "prepare", _no("prepare"))
    with pytest.raises(PermissionError):
        H.run(H.EXTRACT_B, H.DEV_END, H.TUNE_YEARS)
    with pytest.raises(PermissionError):
        H.run(tmp_path, H.HOLDOUT_B_END, H.HOLDOUT_B_YEARS, which="B")


def test_run_b_refuses_another_window(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Even confirmed, holdout B runs only on its frozen years and end."""
    monkeypatch.setattr(H, "reproduce_round6", _no("reproduce_round6"))
    monkeypatch.setattr(H, "check_manifest", _no("check_manifest"))
    with pytest.raises(ValueError, match="holdout B is"):
        H.run(tmp_path, dt.date(2026, 11, 30), H.HOLDOUT_B_YEARS, holdout_confirmed=True, which="B")
    with pytest.raises(ValueError, match="holdout B is"):
        H.run(tmp_path, H.HOLDOUT_B_END, (2024, 2025, 2026), holdout_confirmed=True, which="B")


def test_check_manifest_b(tmp_path: Path) -> None:
    """The B extract must carry B's study, span and window; A's extract is not B's."""
    good = {
        "study": "INTRA-1 holdout B",
        "span": ["2010-06-07", "2026-11-21"],
        "windows": {"holdout_b": ["2023-01-01", "2026-11-20"]},
    }
    (tmp_path / "MANIFEST.json").write_text(json.dumps(good))
    assert H.check_manifest(tmp_path, holdout=True, which="B")["study"] == "INTRA-1 holdout B"
    with pytest.raises(ValueError, match="holdout A extract"):
        H.check_manifest(tmp_path, holdout=True, which="A")
    for bad in (
        good | {"study": "INTRA-1 holdout A"},
        good | {"span": ["2010-06-07", "2026-12-01"]},
        good | {"windows": {"holdout_b": ["2023-01-01", "2026-11-30"]}},
    ):
        (tmp_path / "MANIFEST.json").write_text(json.dumps(bad))
        with pytest.raises(ValueError, match="holdout B extract"):
            H.check_manifest(tmp_path, holdout=True, which="B")


# --------------------------------------------------------------------------------------------
# The holdout B extract's refusals (synthetic tables; no row after 2026-11-20 may pass)
# --------------------------------------------------------------------------------------------


def test_b_extract_span_refuses_after_2026_11_20(tmp_path: Path) -> None:
    """A session on 2026-11-21 or later is refused; 2026-11-20 is the last session kept."""
    con = X.connect_utc()
    ok, late = tmp_path / "ok.parquet", tmp_path / "late.parquet"
    pd.DataFrame({"session_date": pd.to_datetime(["2010-06-08", "2026-11-20"]).date}).to_parquet(ok)
    pd.DataFrame({"session_date": pd.to_datetime(["2026-11-20", "2026-11-23"]).date}).to_parquet(
        late
    )
    assert X.check_span(con, ok, "ok", X.B) == ("2010-06-08", "2026-11-20")
    with pytest.raises(ValueError, match="after 2026-11-20"):
        X.check_span(con, late, "late", X.B)
    assert "DATE '2026-11-21'" in X.bars_query("ZN", X.B)


def test_b_extract_calendar_checks() -> None:
    """B calendars: no row after 2026-11-20, rows in each of 2023-2026, rows before 2023 equal."""
    dev = _cal(["2018-05-01", "2022-03-01"])
    full = _cal(
        ["2018-05-01", "2022-03-01", "2023-03-01", "2024-03-01", "2025-03-01", "2026-11-20"]
    )
    assert X.check_calendar(full, "operationDate", dev, "fed_tsy_ops.csv", X.B) == 6
    with pytest.raises(ValueError, match="after 2026-11-20"):
        X.check_calendar(
            _cal([*full["operationDate"], "2026-11-23"]),
            "operationDate",
            dev,
            "fed_tsy_ops.csv",
            X.B,
        )
    with pytest.raises(ValueError, match=r"no rows in \[2026\]"):
        X.check_calendar(
            full.loc[full["operationDate"] != "2026-11-20"],
            "operationDate",
            dev,
            "fed_tsy_ops.csv",
            X.B,
        )
    with pytest.raises(ValueError, match="before 2023-01-01 differ from intra1_ha"):
        X.check_calendar(full, "operationDate", _cal(["2018-05-01"]), "fed_tsy_ops.csv", X.B)
    assert X.file_names(X.B, X.AUCTIONS) == (
        "coupon_auctions_to_2026.csv",
        "coupon_auctions_to_2022.csv",
    )
    assert X.file_names(X.A, X.AUCTIONS) == (
        "coupon_auctions_to_2022.csv",
        "coupon_auctions_to_2018.csv",
    )


B_2021: Any = dataclasses.replace(X.B, option_years=tuple(range(2021, 2027)))


@pytest.fixture
def options_env_b(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path, Path]:
    """Synthetic option sources 2021-2026 (2026 runs past the window end) and an A extract."""
    src, dev, out = tmp_path / "src", tmp_path / "dev", tmp_path / "out"
    years = {y: [f"{y}-03-01", f"{y}-06-01"] for y in range(2021, 2026)}
    years[2026] = ["2026-03-02", "2026-11-20", "2026-11-23", "2026-11-30"]
    _options_tree(src, years)
    _options_tree(dev / "options" / "oi", {y: years[y] for y in (2021, 2022)})
    monkeypatch.setattr(X, "OPTIONS", {"oi": src})
    out.mkdir()
    return src, dev, out


def test_b_extract_trims_the_last_option_year(options_env_b: tuple[Path, Path, Path]) -> None:
    """2026 keeps trade dates to 2026-11-20 only; earlier years are byte copies."""
    src, dev, out = options_env_b
    counts = X.copy_options(out, dev, B_2021)
    assert counts["oi"] == {"2021": 2, "2022": 2, "2023": 2, "2024": 2, "2025": 2, "2026": 2}
    got = pd.read_parquet(out / "options" / "oi" / "year=2026" / "part.parquet")
    assert X.trade_dates(got).tolist() == ["2026-03-02", "2026-11-20"]
    assert got["v"].tolist() == [0, 1]
    same = (out / "options" / "oi" / "year=2025" / "part.parquet").read_bytes()
    assert same == (src / "year=2025" / "part.parquet").read_bytes()


@pytest.mark.parametrize(
    ("year", "days", "match"),
    [
        (2025, ["2025-03-01", "2026-11-23"], "after 2026-11-20"),
        (2024, [], "no rows"),
        (2022, ["2022-03-01", "2022-06-02"], "rows before 2023-01-01 differ from dev"),
    ],
)
def test_b_extract_options_refusals(
    options_env_b: tuple[Path, Path, Path], year: int, days: list[str], match: str
) -> None:
    """A post-window date in another year, an empty B year or a changed 2022 row is refused."""
    src, dev, out = options_env_b
    _write_part(src / f"year={year}" / "part.parquet", days)
    with pytest.raises(ValueError, match=match):
        X.copy_options(out, dev, B_2021)


def test_b_extract_build_guards(tmp_path: Path) -> None:
    """The B extract is not built over an existing one, after B has run, or for another window."""
    win = {"holdout_b": ["2023-01-01", "2026-11-20"]}
    done = tmp_path / "results.json"
    done.write_text("{}")
    with pytest.raises(FileExistsError, match="holdout B has run"):
        X.build(tmp_path / "new", win=win, h=dataclasses.replace(X.B, results=done))
    fresh = dataclasses.replace(X.B, results=tmp_path / "absent.json")
    (tmp_path / "exists").mkdir()
    with pytest.raises(FileExistsError, match="never overwritten"):
        X.build(tmp_path / "exists", win=win, h=fresh)
    with pytest.raises(ValueError, match="differs from the plan"):
        X.build(tmp_path / "new", win={"holdout_b": ["2023-01-01", "2026-11-30"]}, h=fresh)
    with pytest.raises(ValueError, match="differs from the plan"):
        X.build(tmp_path / "new", win={"holdout": ["2019-01-01", "2022-12-31"]}, h=fresh)
