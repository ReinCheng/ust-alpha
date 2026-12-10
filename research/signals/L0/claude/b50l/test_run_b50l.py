"""Known-answer tests of the L0 batch 50 screen L (``run_b50l.py``, TVRP-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b50l -q``. Synthetic data, except the
``localdata`` tests, which read the partition lists and the written ``results.json`` and
``trials.jsonl``. The tests fix: realised variance from 5-minute closes; the HAR target and that
each January fit uses only earlier years; that the IV used at a session was available by its 15:00
mark; that z uses the previous 252 sessions only; the weekly hold and sizing; the ledger (latency
fill, roll, costs, curve legs); the seal; and the refusal of the post-pass read.
"""

import importlib.util
import json
import math
import sys
from datetime import date, datetime, time
from pathlib import Path
from types import ModuleType
from zoneinfo import ZoneInfo

import numpy as np
import pandas as pd
import pytest

from ustalpha.decisions import validate_trial

HERE = Path(__file__).resolve().parent
NY = ZoneInfo("America/New_York")


def _load() -> ModuleType:
    path = HERE / "run_b50l.py"
    spec = importlib.util.spec_from_file_location("run_b50l_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def _bdays(a: str, b: str) -> list[date]:
    return [d.date() for d in pd.bdate_range(a, b)]


# ------------------------------------------------------------------ realised variance


def test_rv_known_answer_carry_and_scaling() -> None:
    """Flat path = 0; one 1% jump = log(1.01)^2; a gap carries; a short session is scaled."""
    n = R.RV_N
    c = np.full(n + 1, 100.0)
    assert R.rv_from_closes(c) == 0.0
    c[10:] = 101.0
    assert R.rv_from_closes(c) == pytest.approx(math.log(1.01) ** 2)
    g = c.copy()
    g[8:12] = np.nan  # the move lands in the next interval with a bar
    assert R.rv_from_closes(g) == pytest.approx(math.log(1.01) ** 2)
    short = c.copy()
    short[61:] = np.nan  # spans 60 intervals (early close)
    assert R.rv_from_closes(short) == pytest.approx(math.log(1.01) ** 2 * n / 60)
    no_ref = c.copy()
    no_ref[0] = np.nan
    assert math.isnan(R.rv_from_closes(no_ref))
    too_short = c.copy()
    too_short[30:] = np.nan
    assert math.isnan(R.rv_from_closes(too_short))
    sparse = np.full(n + 1, np.nan)
    sparse[0] = 100.0
    sparse[::4] = 100.0
    sparse[n] = 100.0
    assert math.isnan(R.rv_from_closes(sparse))  # fewer than half the intervals have a bar


# ------------------------------------------------------------------ HAR


def test_har_target_and_features_known_answer() -> None:
    """y_t = mean RV_{t+1..t+22}; features are the 1/5/22-session means up to t."""
    rv = np.arange(60, dtype=float)
    y = R.har_target(rv)
    assert y[0] == pytest.approx(np.mean(rv[1:23]))
    assert y[10] == pytest.approx(np.mean(rv[11:33]))
    assert np.isnan(y[60 - 22 :]).all()
    assert np.isfinite(y[: 60 - 22]).all()
    f = R.har_features(rv)
    assert f[30, 0] == 30.0
    assert f[30, 1] == pytest.approx(np.mean(rv[26:31]))
    assert f[30, 2] == pytest.approx(np.mean(rv[9:31]))
    assert np.isnan(f[2, 1])  # fewer than 4 of 5


def _rv_series(days: list[date], seed: int) -> np.ndarray:
    rng = np.random.default_rng(seed)
    n = len(days)
    out = np.empty(n)
    v = 1e-5
    for i in range(n):
        v = 2e-6 + 0.8 * v + 2e-6 * rng.gamma(2.0)
        out[i] = v * rng.gamma(4.0) / 4.0
    return out


def test_har_fit_uses_only_earlier_years() -> None:
    """Bumping RV from Y-01-01 on leaves the fit of Y unchanged; its last target is before Y."""
    days = _bdays("2010-06-07", "2014-12-31")
    rv = _rv_series(days, 5)
    feats, y = R.har_features(rv), R.har_target(rv)
    for year in (2012, 2013, 2014):
        fit = R.fit_har(feats, y, days, year)
        assert fit.last_target < date(year, 1, 1)
        bumped = rv.copy()
        bumped[[d >= date(year, 1, 1) for d in days]] *= 5.0
        fb = R.fit_har(R.har_features(bumped), R.har_target(bumped), days, year)
        np.testing.assert_allclose(fb.coef, fit.coef)
        assert fb.n_train == fit.n_train
    first = R.fit_har(feats, y, days, 2012)
    assert first.last_target.year == 2011  # 2010-06..2011-12


def test_har_forecast_is_causal_from_2012() -> None:
    """A forecast at t (t in 2012+) is unchanged when RV after t changes."""
    days = _bdays("2010-06-07", "2014-06-30")
    rv = _rv_series(days, 7)
    base, fits = R.har_forecast_ann(rv, days, days[-1])
    assert set(fits) == {2012, 2013, 2014}
    assert np.isnan(base[[d < R.HISTORY_START for d in days]]).all()
    for d0 in (date(2012, 3, 1), date(2013, 1, 2), date(2013, 7, 15), date(2014, 2, 3)):
        t = max(i for i, d in enumerate(days) if d <= d0)
        bumped = rv.copy()
        bumped[t + 1 :] *= 3.0
        got, _ = R.har_forecast_ann(bumped, days, days[-1])
        np.testing.assert_allclose(got[: t + 1], base[: t + 1])


# ------------------------------------------------------------------ implied vol


def _utc(d: date, hh: int, mm: int, tz: ZoneInfo | None = None) -> pd.Timestamp:
    return pd.Timestamp(datetime.combine(d, time(hh, mm), tzinfo=tz or ZoneInfo("UTC")))


def test_iv_used_was_available_by_the_mark() -> None:
    """The IV used at session d has available_at <= 15:00 New York of d (a 15:01 row waits)."""
    d1, d2, d3 = date(2020, 3, 2), date(2020, 3, 3), date(2020, 3, 4)
    iv = pd.DataFrame(
        {
            "trade_date": [date(2020, 2, 28), d1, d2],
            "available_at": [
                _utc(d1, 9, 0, NY),
                _utc(d2, 15, 0, NY),  # exactly at the mark: usable on d2
                _utc(d3, 15, 1, NY),  # one minute late: not usable on d3
            ],
            "atm_iv_ann": [0.05, 0.06, 0.07],
            "cross_underlying": [False] * 3,
        }
    )
    got, counts = R.iv_at_sessions(iv, [d1, d2, d3])
    np.testing.assert_allclose(got, [0.05, 0.06, 0.06])
    assert counts == {"latest": 3, "fallback": 0, "missing": 0}
    # the panel convention: 17:00 UTC the next calendar day is before 15:00 New York
    assert _utc(d2, 17, 0) <= R.mark_time_utc(d2)


def test_iv_fallback_and_age_limit() -> None:
    """A missing latest IV falls back to an earlier finite one at most 7 days old."""
    days = [date(2020, 3, 10), date(2020, 3, 20)]
    iv = pd.DataFrame(
        {
            "trade_date": [date(2020, 3, 5), date(2020, 3, 9), date(2020, 3, 19)],
            "available_at": [
                _utc(date(2020, 3, 6), 17, 0),
                _utc(date(2020, 3, 10), 17, 0),  # 13:00 New York: usable on 2020-03-10
                _utc(date(2020, 3, 20), 17, 0),
            ],
            "atm_iv_ann": [0.05, np.nan, np.nan],
            "cross_underlying": [False] * 3,
        }
    )
    got, counts = R.iv_at_sessions(iv, days)
    assert got[0] == pytest.approx(0.05)  # 5 days old
    assert np.isnan(got[1])  # 15 days old
    assert counts == {"latest": 0, "fallback": 1, "missing": 1}


# ------------------------------------------------------------------ z and positions


def test_z_uses_previous_252_sessions_only() -> None:
    """z_t moves with x_t and x_{t-252..t-1}, not with x_{t-253} or x_{t+1}."""
    x = np.random.default_rng(2).normal(size=700)
    z = R.rolling_z(x)
    t = 500
    prev = x[t - 252 : t]
    assert z[t] == pytest.approx((x[t] - prev.mean()) / prev.std(ddof=1))
    assert np.isnan(z[: R.Z_MIN]).all()
    assert np.isfinite(z[R.Z_MIN])
    for k, moves in ((t - 253, False), (t + 1, False), (t - 252, True), (t - 1, True)):
        y = x.copy()
        y[k] += 10.0
        assert bool(R.rolling_z(y)[t] != z[t]) is moves


def test_weekly_hold_calendar_and_sizing() -> None:
    """Week ends are the last session of each ISO week; positions start in 2012 and are held."""
    days = [date(2011, 12, 29), date(2011, 12, 30), date(2012, 1, 3), date(2012, 1, 6)]
    days += [date(2012, 1, 9), date(2012, 1, 12)]
    cal = R.make_calendar(days)
    assert cal.week_end.tolist() == [False, True, False, True, False, True]
    z = np.array([3.0, 3.0, 0.5, 1.0, -9.0, np.nan])
    h = R.size_h1(z)
    np.testing.assert_allclose(h[:5], [1.0, 1.0, 0.25, 0.5, -1.0])
    x = R.weekly_hold(h, cal.week_end, cal.days)
    np.testing.assert_allclose(x, [0.0, 0.0, 0.0, 0.5, 0.5, 0.0])  # 2011 flat; NaN z -> flat
    s1 = R.size_s1(np.array([1.5, -1.2, 0.9, np.nan]))
    np.testing.assert_allclose(s1[:3], [1.0, -1.0, 0.0])
    assert np.isnan(s1[3])
    d = R.daily_hold(h, cal.days)
    np.testing.assert_allclose(d, [0.0, 0.0, 0.25, 0.5, -1.0, 0.0])


def test_next_week_returns() -> None:
    """Sum of daily returns from the decision mark to the next week-end mark."""
    r = np.array([np.nan, 1.0, 2.0, 3.0, 4.0, np.nan, 6.0])
    we = np.array([True, False, True, False, True, False, True])
    out = R.next_week_returns(r, we)
    assert out[0] == pytest.approx(3.0)
    assert out[2] == pytest.approx(7.0)
    assert np.isnan(out[4])  # a missing component
    assert np.isnan(out[6])


# ------------------------------------------------------------------ ledger


def test_ledger_known_answer_latency_roll_and_costs() -> None:
    """Hand-computed ledger: open, resize, roll, close; fills one bar after the mark."""
    days = [date(2020, 3, d) for d in (2, 3, 4, 5, 6)]
    x = np.array([0.5, 1.0, 1.0, 0.0, 0.0])
    fronts = [7, 7, 8, 8, 8]
    marks = {
        (days[0], 7): 100.0,
        (days[1], 7): 101.0,
        (days[2], 7): 100.0,
        (days[2], 8): 99.0,
        (days[3], 8): 99.5,
        (days[4], 8): 99.0,
    }
    first = {(days[0], 7): 100.25, (days[1], 7): 101.5, (days[2], 8): 99.25}
    dv = np.full(5, 10.0)
    led = R.build_ledger(
        x,
        fronts=fronts,
        marks=marks,
        first=first,
        days=days,
        dv01_bp=dv,
        order_bp=0.1,
        stress_side=[0.2] * 5,
    )
    k = 100.0 / 10.0
    s1 = 0.5 * (101.0 - 100.0) * k - 0.5 * 0.25 * k
    s2 = 1.0 * (100.0 - 101.0) * k - 0.5 * 0.5 * k
    s3 = 1.0 * (99.5 - 99.0) * k - 1.0 * 0.25 * k
    np.testing.assert_allclose(led.gross, [0.0, s1, s2, s3, 0.0])
    np.testing.assert_allclose(led.turnover, [0.0, 0.5, 0.5, 2.0, 1.0])
    np.testing.assert_allclose(led.cost, 0.1 * led.turnover)
    np.testing.assert_allclose(led.stress, 0.2 * led.turnover)
    assert led.counts["roll"] == 1
    d1 = R.build_ledger(
        x,
        fronts=fronts,
        marks=marks,
        first=None,
        days=days,
        dv01_bp=dv,
        order_bp=0.1,
        stress_side=[0.2] * 5,
    )
    np.testing.assert_allclose(d1.gross, [0.0, 0.5 * k, -1.0 * k, 0.5 * k, 0.0])


def test_ledger_closes_on_the_last_session_at_its_mark() -> None:
    """A position held into the calendar's last session is closed there, cost booked there."""
    days = [date(2024, 12, 27), date(2024, 12, 30), date(2024, 12, 31)]
    marks = {(d, 3): p for d, p in zip(days, (100.0, 100.5, 101.0), strict=True)}
    first = {(days[0], 3): 100.25, (days[2], 3): 99.0}
    led = R.build_ledger(
        np.ones(3),
        fronts=[3, 3, 3],
        marks=marks,
        first=first,
        days=days,
        dv01_bp=np.full(3, 10.0),
        order_bp=0.1,
        stress_side=[0.2] * 3,
    )
    np.testing.assert_allclose(led.position, [1.0, 1.0, 0.0])
    np.testing.assert_allclose(led.gross, [0.0, 0.5 * 10 - 0.25 * 10, 0.5 * 10])
    np.testing.assert_allclose(led.turnover, [0.0, 1.0, 1.0])
    assert led.counts["close_on_last_session"] == 1


def test_curve_legs_sum_and_sign() -> None:
    """S2: long ZF / short ZB legs add; turnover and cost count both legs."""
    days = [date(2020, 3, d) for d in (2, 3, 4)]
    x = np.array([1.0, 0.0, 0.0])
    zf = {(days[0], 1): 100.0, (days[1], 1): 100.5, (days[2], 1): 100.5}
    zb = {(days[0], 2): 150.0, (days[1], 2): 151.0, (days[2], 2): 151.0}
    common = {"first": None, "days": days, "order_bp": 0.1, "stress_side": [0.2] * 3}
    a = R.build_ledger(x, fronts=[1, 1, 1], marks=zf, dv01_bp=np.full(3, 5.0), **common)
    b = R.build_ledger(-x, fronts=[2, 2, 2], marks=zb, dv01_bp=np.full(3, 20.0), **common)
    led = R.combine_legs(x, [a, b])
    assert led.gross[1] == pytest.approx(0.5 * 100 / 5.0 - 1.0 * 100 / 20.0)
    np.testing.assert_allclose(led.turnover, [0.0, 2.0, 2.0])
    np.testing.assert_allclose(led.cost, 0.1 * led.turnover)
    np.testing.assert_allclose(led.position, [1.0, 0.0, 0.0])
    assert led.long_gross[1] == pytest.approx(led.gross[1])


def test_floored_t_is_at_most_iid_t() -> None:
    """The floored t never exceeds the iid t."""
    x = np.random.default_rng(1).normal(0.1, 1.0, 500)
    iid = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    assert R.floored_t(x) <= iid + 1e-12


# ------------------------------------------------------------------ seal and post-pass


def test_default_config_is_sealed() -> None:
    """The default run ends 2024-12-31 and reports no 2025+ window; the guard raises after it."""
    cfg = R.make_config()
    assert not cfg.post_pass
    assert cfg.data_end == date(2024, 12, 31)
    assert all(hi < date(2025, 1, 1) for _, hi in cfg.windows.values())
    assert cfg.windows["development"][0] == date(2012, 1, 1)
    with pytest.raises(R.SealError):
        R.guard("probe", [date(2024, 12, 31), date(2025, 1, 2)], cfg.data_end)
    pp = R.make_config(post_pass=True)
    assert pp.data_end == date(2026, 11, 30)
    assert pp.out_name != "results.json"


def test_post_pass_refused_without_pass(tmp_path: Path) -> None:
    """Refused with no sealed results, with no H1 pass, and when the read already happened."""
    sealed, out = tmp_path / "results.json", tmp_path / "results_postpass.json"
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(sealed, out)
    fail = {"arms": {"H1": {"l0": {"pass": False}, "book": {"book_candidate": True}}}}
    sealed.write_text(json.dumps({R.CARD: fail}))
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(sealed, out)
    no_book = {"arms": {"H1": {"l0": {"pass": True}, "book": {"book_candidate": False}}}}
    sealed.write_text(json.dumps({R.CARD: no_book}))
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(sealed, out)
    ok = {"arms": {"H1": {"l0": {"pass": True}, "book": {"book_candidate": True}}}}
    sealed.write_text(json.dumps({R.CARD: ok}))
    R.check_post_pass_allowed(sealed, out)  # allowed once
    out.write_text("{}")
    with pytest.raises(R.PostPassRefusedError):
        R.check_post_pass_allowed(sealed, out)


def test_cli_post_pass_refused_and_default_sealed(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    """``--post-pass-read`` never reaches ``run`` without a pass; the default builds the seal."""
    seen: list = []
    monkeypatch.setattr(R, "run", lambda cfg: seen.append(cfg) or {})
    monkeypatch.setattr(R, "HERE", tmp_path)
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"])
    assert seen == []
    monkeypatch.setattr(R, "LOADED", {"x": "2024-12-31"})
    with pytest.raises(KeyError):  # the stub returns no card results
        R.main([])
    assert seen[0].post_pass is False
    assert seen[0].data_end == date(2024, 12, 31)


@pytest.mark.localdata
def test_partitions_after_2024_never_opened() -> None:
    """The default bar and IV file lists stop at year=2024."""
    try:
        files = R.bar_files("ZN", R.SEAL_END) + R.iv_files(R.SEAL_END)
    except FileNotFoundError:
        pytest.skip("no local data")
    assert files
    assert not any("year=2025" in f or "year=2026" in f for f in files)


@pytest.mark.localdata
def test_written_results_and_trials() -> None:
    """Seal record before 2025; trial rows valid, finite, one hyphen in the ID."""
    res_path, tri_path = HERE / "results.json", HERE / "trials.jsonl"
    if not res_path.exists() or not tri_path.exists():
        pytest.skip("not run yet")
    res = json.loads(res_path.read_text())
    assert max(res["seal"]["latest_date_loaded"].values()) < "2025-01-01"
    assert res["config"]["post_pass_read"] is False
    assert not (HERE / "results_postpass.json").exists()
    rows = [json.loads(x) for x in tri_path.read_text().splitlines() if x.strip()]
    assert rows
    for r in rows:
        assert validate_trial(r) == []
        assert r["status"] == "ok"
        assert math.isfinite(r["value"])
        assert r["run_id"] == "claude-r1-20261210"
        assert r["sample"] in {"development", "validation", "recent"}
        card, arm, variant = r["candidate_id"].split("/")
        assert card == "TVRP-1"
        assert card.count("-") == 1
        assert arm.isalnum()
        assert variant == "b50l"
    home = "/" + "Users/"
    for p in (tri_path, res_path, HERE / "REPORT.md"):
        assert home not in p.read_text()
