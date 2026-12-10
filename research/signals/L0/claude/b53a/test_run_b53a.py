"""Tests of the INTRAGP-1 build A stage 0 (``run_b53a.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b53a -q``. Synthetic data, except the
``localdata`` tests that read the extract to 2024-12-31 or the written ``results.json`` and
``trials.jsonl``. They fix: every input at a decision uses bars closed at or before it; the
target starts at the fill (minute t+1) and its scale uses earlier sessions only; the walk-forward
uses only earlier years; the sign-ensemble and z-scoring; the seal; the stage-0 gate; and the
reproduction of INTRA-1's 2016-2018 M2 IC.
"""

import importlib.util
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType, SimpleNamespace
from typing import Any

import numpy as np
import pandas as pd
import pytest

from ustalpha.decisions import validate_trial
from ustalpha.ta import bars as tabars

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b53a.py"
    spec = importlib.util.spec_from_file_location("run_b53a_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
E = R.E

# Synthetic world: copied from INTRA-1's own tests (research/signals/INTRA-1/claude/test_intra1.py,
# synth_minutes and synth_calendars) so the engine is exercised exactly as there.
ROOTS = (*E.RATES, *E.CROSS)
PRICE0 = {
    "ZN": 125.0,
    "ZT": 108.0,
    "ZF": 118.0,
    "ZB": 150.0,
    "ES": 2000.0,
    "NQ": 4000.0,
    "CL": 60.0,
    "GC": 1200.0,
    "6E": 1.2,
    "6J": 0.009,
}
N_SESS = 10
N_PREV = 3
MIN_OBS = 2


def _sessions(n: int, start: date = date(2017, 3, 1)) -> list[date]:
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def synth_minutes(root: str, sessions: list[date], seed: int) -> pd.DataFrame:
    """One-minute bars in ``minute_bars`` format, every minute 18:01-15:00, one contract."""
    rng = np.random.default_rng(seed)
    frames = []
    p = PRICE0[root]
    for d in sessions:
        start = pd.Timestamp(d - timedelta(days=1)) + pd.Timedelta(hours=18)
        local = start + pd.to_timedelta(np.arange(1, E.OFF_1500 + 1), unit="min")
        close_utc = pd.DatetimeIndex(local).tz_localize(tabars.NY).tz_convert("UTC")
        px = p * np.exp(np.cumsum(rng.normal(0, 2e-5, len(local))))
        p = float(px[-1])
        frames.append(
            pd.DataFrame(
                {
                    "open": px,
                    "high": px * (1 + 1e-5),
                    "low": px * (1 - 1e-5),
                    "close": px,
                    "volume": rng.integers(1, 100, len(local)).astype(float),
                    "session_date": [d] * len(local),
                    "instrument_id": np.int64(100),
                    "n_minutes": 1,
                },
                index=pd.DatetimeIndex(close_utc, name="close_time"),
            )
        )
    return pd.concat(frames)


def synth_calendars(sessions: list[date]) -> Any:
    """A few events on known sessions (engine ``Calendars``)."""
    ev = {
        "bls": {sessions[2]: (870,), sessions[6]: (870,)},
        "auction": {sessions[6]: (1140,)},
        "fomc": {sessions[5]: (1200,)},
        "fedop": {sessions[6]: (1020,)},
    }
    iso = sessions[6].isocalendar()
    return E.Calendars(events=ev, refunding_weeks=frozenset({(iso.year, iso.week)}))


def design_of(minutes: dict[str, pd.DataFrame], cal: Any) -> Any:
    """The build's design on synthetic minutes (short lookbacks so every block is defined)."""
    panels = {r: E.panel_from_minutes(minutes[r], r) for r in minutes}
    bases = {
        r: E.build_base(panels, cal, own=r, beta_sessions=3, rel_sessions=2) for r in R.OWN_ROOTS
    }
    return R.build_design(bases, n_prev=N_PREV, min_obs=MIN_OBS)


def _utc(d: date, off: int) -> pd.Timestamp:
    local = pd.Timestamp(d - timedelta(days=1)) + pd.Timedelta(hours=18, minutes=off)
    return local.tz_localize(tabars.NY).tz_convert("UTC")


def _corrupt(df: pd.DataFrame, mask: np.ndarray, seed: int) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    noise = np.exp(rng.normal(0, 0.01, int(mask.sum())))
    out = df.copy()
    for c in ("open", "high", "low", "close"):
        out.loc[mask, c] = df.loc[mask, c].to_numpy() * noise
    out.loc[mask, "volume"] = rng.integers(1, 10_000, int(mask.sum())).astype(float)
    return out


@pytest.fixture(scope="module")
def world() -> tuple[list[date], dict[str, pd.DataFrame], Any]:
    """Ten synthetic sessions of all ten roots and their calendars."""
    sessions = _sessions(N_SESS)
    minutes = {r: synth_minutes(r, sessions, k) for k, r in enumerate(ROOTS)}
    return sessions, minutes, synth_calendars(sessions)


# ------------------------------------------------------------------ causality


def test_every_input_uses_bars_up_to_the_decision(world: tuple) -> None:
    """Overwrite every bar after t (all roots) with noise: no input at or before t changes."""
    sessions, minutes, cal = world
    base = design_of(minutes, cal)
    cut_sess, cut_off = 7, 1000
    cut = _utc(sessions[cut_sess], cut_off)
    bad = {
        r: _corrupt(df, np.asarray(df.index > cut), k) for k, (r, df) in enumerate(minutes.items())
    }
    corrupt = design_of(bad, cal)
    a, b = base.m, corrupt.m
    assert a.dates == b.dates
    assert a.names == tuple(E.input_names())
    past = (a.sess < cut_sess) | ((a.sess == cut_sess) & (a.offset <= cut_off))
    np.testing.assert_array_equal(a.raw[past], b.raw[past])
    np.testing.assert_array_equal(a.x[past], b.x[past])
    # the corruption is real: later inputs and the targets move
    assert not np.allclose(a.raw[~past], b.raw[~past], equal_nan=True)
    assert not np.allclose(base.level[~past], corrupt.level[~past], equal_nan=True)


def test_target_starts_at_the_fill_and_its_scale_is_past(world: tuple) -> None:
    """Bars at or before t never change the row's target; the bar at t+1 (the fill) does."""
    sessions, minutes, cal = world
    base = design_of(minutes, cal)
    s, g = 6, 1000
    d = sessions[s]
    rows = (base.m.sess == s) & (base.m.offset == g)
    i = int(np.flatnonzero(rows)[0])
    assert np.isfinite(base.level[i])
    early = {}
    for k, (r, df) in enumerate(minutes.items()):
        mask = np.asarray((df["session_date"] == d) & (df.index <= _utc(d, g)))
        early[r] = _corrupt(df, mask, 10 + k)
    e = design_of(early, cal)
    assert e.m.y[i] == base.m.y[i]
    assert e.y_zf[i] == base.y_zf[i]
    assert e.level[i] == base.level[i]
    # the scale of session s uses earlier sessions only
    same_sess = base.m.sess == s
    np.testing.assert_array_equal(e.sd_zn[same_sess], base.sd_zn[same_sess])
    np.testing.assert_array_equal(e.sd_zf[same_sess], base.sd_zf[same_sess])
    # the fill bar t+1 is the target's entry price
    fill = dict(minutes)
    zn = minutes["ZN"]
    fill["ZN"] = _corrupt(zn, np.asarray(zn.index == _utc(d, g + 1)), 99)
    f = design_of(fill, cal)
    assert f.m.y[i] != base.m.y[i]
    assert f.level[i] != base.level[i]
    np.testing.assert_array_equal(f.m.x[i], base.m.x[i])
    # known answer: the ZN target is the return from the close of g+1 to the close of g+31
    day = zn.loc[zn["session_date"] == d, "close"]
    want = (day[_utc(d, g + 31)] / day[_utc(d, g + 1)] - 1) * 1e4 / 6.3
    assert base.m.y[i] == pytest.approx(want, rel=1e-12)


def test_level_target_known_answer(world: tuple) -> None:
    """Level = mean of the two returns scaled by their trailing same-clock sd."""
    _, minutes, cal = world
    d = design_of(minutes, cal)
    j = np.flatnonzero(np.isfinite(d.level))[5]
    want = 0.5 * (d.m.y[j] / d.sd_zn[j] + d.y_zf[j] / d.sd_zf[j])
    assert d.level[j] == pytest.approx(want, rel=1e-12)
    # the first N_PREV sessions have no scale and no level target
    assert np.isnan(d.level[d.m.sess < N_PREV]).all()


def test_trailing_sd_known_answer_and_causal() -> None:
    """Row i is the ddof-1 sd of rows i-n..i-1; rows >= i never change it."""
    rng = np.random.default_rng(3)
    y = rng.normal(size=(30, 4))
    y[12, 1] = np.nan
    out = R.trailing_sd(y, n_prev=5, min_obs=4)
    assert np.isnan(out[:5]).all()
    assert out[9, 0] == pytest.approx(np.std(y[4:9, 0], ddof=1), rel=1e-12)
    assert out[14, 1] == pytest.approx(np.nanstd(y[9:14, 1], ddof=1), rel=1e-12)
    bad = y.copy()
    bad[20:] = rng.normal(size=bad[20:].shape) * 50
    np.testing.assert_array_equal(R.trailing_sd(bad, 5, 4)[:21], out[:21])
    sparse = y.copy()
    sparse[5:8, 2] = np.nan
    assert np.isnan(R.trailing_sd(sparse, 5, 3)[9, 2])  # only 2 finite values in rows 4..8


# ------------------------------------------------------------------ models and walk-forward


def _toy_design(seed: int = 0) -> Any:
    rng = np.random.default_rng(seed)
    dates = tuple(pd.bdate_range("2010-06-07", "2016-12-31", freq="5B").date)
    k, g, p = len(dates), 4, 6
    sess = np.repeat(np.arange(k), g)
    x = rng.normal(size=(k * g, p))
    level = 0.3 * x[:, 0] - 0.2 * x[:, 1] + rng.normal(size=k * g)
    years = np.array([d.year for d in dates])[sess]
    m = SimpleNamespace(x=x, y=level.copy(), sess=sess, dates=dates, year=years)
    return SimpleNamespace(m=m, level=level)


def test_walk_forward_uses_only_earlier_years() -> None:
    """Changing targets of year Y and later, or inputs after Y, leaves year Y's forecast alone."""
    d = _toy_design()
    ft = R.fit_year(d, 2014, models=("ridge", "sign"))
    assert ft.train_last < date(2014, 1, 1)
    assert ft.train_first >= R.FIT_START
    later = d.m.year >= 2014
    after = d.m.year > 2014
    x2 = d.m.x.copy()
    x2[after] = 100.0
    lvl = d.level.copy()
    lvl[later] = -lvl[later] * 7
    d2 = SimpleNamespace(m=SimpleNamespace(**{**vars(d.m), "x": x2}), level=lvl)
    ft2 = R.fit_year(d2, 2014, models=("ridge", "sign"))
    np.testing.assert_allclose(ft2.f, ft.f, rtol=0, atol=1e-12)
    assert ft2.sd_fit == pytest.approx(ft.sd_fit, rel=1e-12)


def test_zscores_and_primary() -> None:
    """Each z is centred and scaled by the in-sample fitted values; f is their mean."""
    d = _toy_design(1)
    ft = R.fit_year(d, 2015, models=("ridge", "sign"))
    np.testing.assert_allclose(ft.f, (ft.z["ridge"] + ft.z["sign"]) / 2, atol=1e-12)
    # the out-of-sample z-scores have about zero mean and unit sd (stationary toy data)
    for z in ft.z.values():
        assert abs(z.mean()) < 0.2
        assert 0.7 < z.std() < 1.3
    assert 0 < ft.sd_fit <= 1.0 + 1e-12  # sd of a mean of unit-sd series


def test_sign_ensemble_known_answer() -> None:
    """Weights are sign(univariate slope) / p; a, b are the OLS of y on the score."""
    rng = np.random.default_rng(5)
    z = rng.normal(size=(5000, 4))
    z[:, 3] = 0.0  # zero variance: weight 0
    y = 0.5 * z[:, 0] - 0.3 * z[:, 1] + rng.normal(size=5000) * 0.1 + 0.2
    se = R.SignEnsemble.fit(z, y)
    assert se.w[0] == 0.25
    assert se.w[1] == -0.25
    assert se.w[3] == 0.0
    s = z @ se.w
    b, a = np.polyfit(s, y, 1)
    assert se.b == pytest.approx(b, rel=1e-9)
    assert se.a == pytest.approx(a, rel=1e-9)


# ------------------------------------------------------------------ gate and seal


def _table(dev: float, rec: float) -> dict[str, Any]:
    pooled = {"2014-2018": {"ic": dev}, "2019-2022": {"ic": 0.5}, "2023-2024": {"ic": rec}}
    return {"ZN": {"primary": {"pooled": pooled}}}


@pytest.mark.parametrize(
    ("dev", "rec", "ok"),
    [(0.02, 0.02, True), (0.0199, 0.03, False), (0.03, 0.0199, False), (float("nan"), 0.03, False)],
)
def test_stage0_gate(dev: float, rec: float, ok: bool) -> None:
    """Both pooled primary ZN ICs must be >= 0.020 (inclusive)."""
    assert R.stage0_gate(_table(dev, rec))["pass"] is ok


def test_seal_refuses_2025() -> None:
    """No data end or loaded row on or after 2025-01-01."""
    with pytest.raises(R.SealError):
        R.check_end(date(2025, 1, 1))
    with pytest.raises(R.SealError):
        R.guard_dates("x", [date(2024, 12, 31), date(2025, 1, 2)])
    assert R.guard_dates("x", [date(2024, 12, 31)]) == date(2024, 12, 31)


def test_calendars_drop_rows_after_the_end(tmp_path: Path) -> None:
    """Schedule rows after the data end are dropped before the engine sees them."""
    cal = tmp_path / "calendars"
    cal.mkdir()
    years = [*R.OOS_YEARS, 2025]
    days = [f"{y}-03-0{k}" for y in years for k in (3, 4)]
    pd.DataFrame({"event": "e", "name": "n", "date": days, "time_et": "08:30"}).to_csv(
        cal / "us_bls_0830.csv", index=False
    )
    pd.DataFrame(
        {
            "auction_date": days,
            "security_type": "Note",
            "security_term": "10-Year",
            "closing_time_comp": "01:00 PM",
            "reopening": "No",
            "inflation_index_security": "No",
            "floating_rate": "No",
        }
    ).to_csv(cal / "coupon_auctions_to_2026.csv", index=False)
    pd.DataFrame({"date": days, "statement_et": "14:00", "scheduled": "1"}).to_csv(
        cal / "fomc_events.csv", index=False
    )
    pd.DataFrame(
        {"operationType": "Outright Treasury", "operationDate": days, "closeTime": "11:00"}
    ).to_csv(cal / "fed_tsy_ops.csv", index=False)
    got = R.read_calendars(tmp_path, R.DATA_END)
    assert R.calendar_last_date(got) == date(2024, 3, 4)
    assert all(d.year <= 2024 for ev in got.events.values() for d in ev)


# ------------------------------------------------------------------ local data and outputs


def _results() -> dict[str, Any]:
    path = HERE / "results.json"
    if not path.is_file():
        pytest.skip("results.json not written yet")
    return json.loads(path.read_text())


@pytest.mark.localdata
def test_extract_reads_stop_before_2025() -> None:
    """Rolls and ZN bars read through the build's loaders end on or before 2024-12-31."""
    if not R.EXTRACT.is_dir():
        pytest.skip("intra1_hb extract not present")
    rolls, _ = R.H.load_rolls(R.EXTRACT, R.DATA_END, weekend_filter=True)
    assert pd.to_datetime(rolls["session_date"]).max() <= pd.Timestamp(R.DATA_END)
    panel = R.H.load_panel(R.EXTRACT, "ZN", R.H.front_map(rolls, "ZN"), R.DATA_END)
    assert max(panel.sessions) <= R.DATA_END
    assert max(panel.sessions) >= date(2024, 12, 1)


@pytest.mark.localdata
def test_results_loaded_nothing_after_2024() -> None:
    """Every latest-loaded date and the last forecast are before the seal."""
    res = _results()
    for name, day in res["data"]["latest_loaded"].items():
        assert date.fromisoformat(day) <= R.DATA_END, name
    assert pd.Timestamp(res["forecast_file"]["last_decision_utc"]) < pd.Timestamp(
        "2025-01-01", tz="UTC"
    )


@pytest.mark.localdata
def test_intra1_m2_ic_reproduced() -> None:
    """INTRA-1's reported 2016-2018 ZN IC for M2 300 (with hygiene) is reproduced within 0.002."""
    res = _results()
    ref = json.loads(R.INTRA1_HOLDOUT_A.read_text())
    want = ref["horizons"]["h30"]["tuning_ic_with_hygiene"]["ic"]
    got = res["intra1_reproduction"]["ic_2016_2018"]
    assert abs(got - want) <= 0.002


@pytest.mark.localdata
def test_trials_valid_and_match_results() -> None:
    """Every trial validates and the pooled primary ZN ICs equal results.json."""
    res = _results()
    lines = (HERE / "trials.jsonl").read_text().splitlines()
    trials = [json.loads(x) for x in lines]
    assert trials
    for t in trials:
        assert validate_trial(t) == [], t
        assert t["candidate_id"] == "INTRAGP-1/IC0/b53a"
        assert t["run_id"] == "claude-r0-20261210"
        assert t["cost_id"] == "desk-v1"
    by = {(t["sample"], t["metric"]): t["value"] for t in trials}
    pooled = res["stage0"]["ic"]["ZN"]["primary"]["pooled"]
    assert by["development", "spearman_ic_zn_primary"] == pytest.approx(
        pooled["2014-2018"]["ic"], abs=1e-6
    )
    assert by["recent", "spearman_ic_zn_primary"] == pytest.approx(
        pooled["2023-2024"]["ic"], abs=1e-6
    )
    gate = res["stage0"]["gate"]
    assert gate["pass"] == (gate["pass_2014_2018"] and gate["pass_2023_2024"])
    if not gate["pass"]:
        assert res["money"] is None
