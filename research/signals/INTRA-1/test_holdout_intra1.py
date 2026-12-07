"""Tests of the INTRA-1 holdout A code (``holdout_intra1.py`` and its extract script).

Run: ``uv run --locked python -m pytest research/signals/INTRA-1/test_holdout_intra1.py -q``.

Synthetic data only: no extract, no holdout row and no cost table is read. Known answers for the
half-day list (Good Friday, Thanksgiving, 3 July), the weekend filter, the half-day wrapper of
the engine's session screen and its counts, ``days_to_me`` from the reference roll table
(invariant when the sample is cut at 2026-11-20, where the extract-based count is wrong), the four
gates, Holm's thresholds and order, Amendment A1 and every outcome, money in round trips, the book
stream correlation, the cost scrub, the run guards (flag, existing results, uncommitted or changed
files, missing inputs, exclusive create, the holdout refused outside ``main``), and the extract
script's refusals (a row on or after 2023-01-01, a calendar without 2019-2022 rows, development
rows that differ, an existing output or holdout result).
"""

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


@pytest.fixture
def options_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> tuple[Path, Path, Path]:
    """Synthetic option sources (one table, 2018 and 2019-2022) and a development extract."""
    src, dev, out = tmp_path / "src", tmp_path / "dev", tmp_path / "out"
    years = {y: [f"{y}-03-01", f"{y}-06-01"] for y in range(2018, 2023)}
    _options_tree(src, years)
    _options_tree(dev / "options" / "oi", {2018: years[2018]})
    monkeypatch.setattr(X, "OPTIONS", {"oi": src})
    monkeypatch.setattr(X, "OPTION_YEARS", tuple(range(2018, 2023)))
    out.mkdir()
    return src, dev, out


def test_extract_options_copy_and_check(options_env: tuple[Path, Path, Path]) -> None:
    """The partitions are copied and counted when every check passes."""
    _, dev, out = options_env
    counts = X.copy_options(out, dev)
    assert counts == {"oi": {str(y): 2 for y in range(2018, 2023)}}
    assert (out / "options" / "oi" / "year=2022" / "part.parquet").is_file()


@pytest.mark.parametrize(
    ("year", "days", "match"),
    [
        (2022, ["2022-03-01", "2023-01-03"], "on or after 2023-01-01"),
        (2021, ["2021-03-01", "2022-01-03"], "outside 2021"),
        (2020, [], "no rows"),
        (2018, ["2018-03-01", "2018-06-02"], "differ from intra1"),
    ],
)
def test_extract_options_refusals(
    options_env: tuple[Path, Path, Path], year: int, days: list[str], match: str
) -> None:
    """A 2023 trade date, a wrong year, an empty holdout year or a changed 2018 row is refused."""
    src, dev, out = options_env
    _write_part(src / f"year={year}" / "part.parquet", days)
    with pytest.raises(ValueError, match=match):
        X.copy_options(out, dev)


def test_extract_build_refuses_existing_output_or_result(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """The extract is never overwritten and is not rebuilt once holdout A has run."""
    win = {"holdout": ["2019-01-01", "2022-12-31"]}
    done = tmp_path / "results.json"
    done.write_text("{}")
    monkeypatch.setattr(X, "RESULTS", done)
    with pytest.raises(FileExistsError, match="has run"):
        X.build(tmp_path / "new", win=win)
    monkeypatch.setattr(X, "RESULTS", tmp_path / "absent.json")
    (tmp_path / "exists").mkdir()
    with pytest.raises(FileExistsError, match="never overwritten"):
        X.build(tmp_path / "exists", win=win)
    with pytest.raises(ValueError, match=r"differs from HOLDOUT\.md"):
        X.build(tmp_path / "new", win={"holdout": ["2019-01-01", "2023-06-30"]})
