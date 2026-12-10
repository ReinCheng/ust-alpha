"""Known-answer tests of the batch 50 screen K (``run_b50k.py``, TVRP-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b50k -q``. Synthetic data, except the
tests that read the written ``results.json``, ``trials.jsonl`` and ``REPORT.md`` (seal record,
finite values, id format, no local paths). They fix: the HAR fit uses only earlier years; the IV
is the latest valuation with ``available_at`` at or before the 15:00 mark; z uses the previous 252
sessions only; the 5-minute realised variance; week ends; the simulator's costs per unit of
position change and rolls; the seal; and the refusal of the post-pass read without an H1 pass.
"""

import importlib.util
import json
import math
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b50k.py"
    spec = importlib.util.spec_from_file_location("run_b50k_test", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


# ------------------------------------------------------------------ HAR


def test_har_fit_uses_only_earlier_years() -> None:
    """Changing RV in year Y or later leaves the year-Y fit unchanged; earlier data moves it."""
    days = _weekdays(date(2010, 6, 7), date(2014, 12, 31))
    rng = np.random.default_rng(1)
    rv = rng.gamma(2.0, 1e-6, len(days))
    fit = R.fit_har(days, rv, range(2011, 2015))
    for yr in (2012, 2013, 2014):
        later = rv.copy()
        later[[d.year >= yr for d in days]] *= rng.uniform(
            0.1, 10.0, sum(d.year >= yr for d in days)
        )
        fit2 = R.fit_har(days, later, [yr])
        np.testing.assert_allclose(fit.coef[yr], fit2.coef[yr], rtol=1e-9, atol=1e-15)
        earlier = rv.copy()
        earlier[[d.year == yr - 1 for d in days]] *= 3.0
        assert not np.allclose(fit.coef[yr], R.fit_har(days, earlier, [yr]).coef[yr])


def test_har_rows_targets_end_before_year() -> None:
    """Every training row of the year-Y fit has its 22nd forward session before Y."""
    days = _weekdays(date(2010, 6, 7), date(2012, 12, 31))
    rv = np.full(len(days), 1e-6)
    fit = R.fit_har(days, rv, [2012])
    last_ok = max(i for i in range(len(days) - 22) if days[i + 22].year < 2012)
    first_ok = R.HAR_MIN_M - 1  # RV_m needs 17 finite values
    assert fit.rows[2012] == last_ok - first_ok + 1
    _x, y = R.har_design(rv)
    assert np.isnan(y[-22:]).all()
    assert y[0] == pytest.approx(1e-6)


def test_har_forecast_annualised_with_year_fit() -> None:
    """Constant RV: the forecast equals 252 x RV, using the fit of the session's year."""
    days = _weekdays(date(2010, 6, 7), date(2012, 12, 31))
    rv = np.full(len(days), 2e-6) + np.linspace(0, 1e-9, len(days))
    fit = R.fit_har(days, rv, [2011, 2012])
    f = R.har_forecast(days, rv, fit)
    i = days.index(date(2012, 6, 1))
    assert f[i] == pytest.approx(252 * 2e-6, rel=1e-3)
    assert np.isnan(f[[d.year == 2010 for d in days]]).all()


# ------------------------------------------------------------------ IV timing


def _iv_rows(rows: list[tuple[date, str, float]]) -> pd.DataFrame:
    df = pd.DataFrame(rows, columns=["trade_date", "available_at", "iv"])
    df["available_at"] = pd.DatetimeIndex(
        [pd.Timestamp(t).tz_localize("America/New_York") for t in df["available_at"]]
    ).tz_convert("UTC")
    return df.sort_values("available_at").reset_index(drop=True)


def test_iv_available_at_or_before_mark() -> None:
    """A valuation published at 15:01 is not used at that session's 15:00 mark; 15:00 is."""
    iv = _iv_rows(
        [
            (date(2015, 3, 2), "2015-03-03 12:00", 0.05),
            (date(2015, 3, 3), "2015-03-04 15:01", 0.07),
            (date(2015, 3, 4), "2015-03-05 15:00", 0.09),
        ]
    )
    out = R.iv_at_marks(iv, [date(2015, 3, 3), date(2015, 3, 4), date(2015, 3, 5)])
    assert out.tolist() == pytest.approx([0.05, 0.05, 0.09])


def test_iv_stale_and_missing() -> None:
    """No IV before the first publication; a valuation more than 7 days old is missing."""
    iv = _iv_rows([(date(2015, 3, 2), "2015-03-03 12:00", 0.05)])
    out = R.iv_at_marks(iv, [date(2015, 3, 2), date(2015, 3, 9), date(2015, 3, 10)])
    assert math.isnan(out[0])
    assert out[1] == pytest.approx(0.05)
    assert math.isnan(out[2])


# ------------------------------------------------------------------ z


def test_z_uses_previous_252_sessions_only() -> None:
    """z_t depends on v_t and v_{t-252..t-1} only."""
    rng = np.random.default_rng(2)
    v = rng.normal(size=700)
    z = R.rolling_z(v)
    t = 500
    prev = v[t - 252 : t]
    assert z[t] == pytest.approx((v[t] - prev.mean()) / prev.std(ddof=1))
    for j, changes in ((t + 1, False), (t + 50, False), (t - 253, False), (t - 252, True)):
        w = v.copy()
        w[j] += 5.0
        assert bool(abs(R.rolling_z(w)[t] - z[t]) > 1e-9) is changes
    assert np.isnan(z[: R.Z_MIN]).all()
    assert np.isfinite(z[R.Z_MIN])


def test_z_ignores_missing_values_within_minimum() -> None:
    """Missing values in the window are skipped; fewer than 200 finite gives NaN."""
    v = np.random.default_rng(3).normal(size=400)
    v[100:160] = np.nan
    z = R.rolling_z(v)
    assert math.isnan(z[300])  # 192 finite among the previous 252
    assert np.isfinite(z[399])


# ------------------------------------------------------------------ RV and calendar


def test_daily_rv_known_answer() -> None:
    """One price change inside the grid gives RV = (log ratio)^2; the 15:00 price is the mark."""
    width = R.GRID_END - R.MIN0
    mat = np.full((2, width), 100.0)
    mat[0, (10 * 60 + 2) - R.MIN0 :] = 101.0  # bar starting 10:02 closes higher
    mat[1, :] = np.nan
    mat[1, (14 * 60 + 59) - R.MIN0] = 100.0  # only one bar: too few returns
    rv = R.daily_rv(mat)
    assert rv[0] == pytest.approx(math.log(101 / 100) ** 2)
    assert math.isnan(rv[1])
    last = np.full((1, width), 100.0)
    last[0, -1] = 102.0  # the 14:59 bar (closes at the 15:00 mark)
    assert R.daily_rv(last)[0] == pytest.approx(math.log(1.02) ** 2)


def test_week_last() -> None:
    """Friday is the week's last session; Thursday when Friday is a holiday."""
    days = [date(2015, 3, d) for d in (2, 3, 4, 5, 6, 9, 10, 11, 12)] + [date(2015, 3, 16)]
    wl = R.week_last(days)
    assert [d for d, k in zip(days, wl, strict=True) if k] == [
        date(2015, 3, 6),
        date(2015, 3, 12),
        date(2015, 3, 16),
    ]


def test_units_rules() -> None:
    """H1 clip(z, -2, 2) / 2; S1 sign beyond |z| > 1."""
    z = np.array([-3.0, -1.0, 0.5, 1.5, np.nan])
    np.testing.assert_allclose(R.h1_units(z)[:4], [-1.0, -0.5, 0.25, 0.75])
    np.testing.assert_allclose(R.s1_units(z)[:4], [-1.0, 0.0, 0.0, 1.0])
    assert math.isnan(R.s1_units(z)[4])


# ------------------------------------------------------------------ simulator


def _leg(days: list[date], ret: list[float], roll: list[float]) -> object:
    n = len(days)
    return R.LegMarks(
        root="ZN",
        days=tuple(days),
        inst=np.ones(n, dtype=np.int64),
        ret=np.array(ret, dtype=float),
        roll=np.array(roll, dtype=float),
        dv01=np.full(n, 8.0),
        mark_ns=np.arange(n, dtype=np.int64),
    )


def test_simulate_leg_costs_per_unit_change_and_roll() -> None:
    """P&L = held x return; cost = c x |change|; a roll re-trades the whole position."""
    days = [date(2015, 3, d) for d in (2, 3, 4, 5, 6)]
    lm = _leg(days, [np.nan, 1.0, 2.0, np.nan, 4.0], [0, 0, 1, 0, 0])
    dec = pd.Series([0.5, -0.25], index=[date(2015, 2, 27), date(2015, 3, 4)])
    f = R.simulate_leg(lm, dec, days[0], days[-1], 0.1)
    assert f["units"].tolist() == [0.5, 0.5, -0.25, -0.25, 0.0]
    assert f["gross"].tolist() == pytest.approx([0.0, 0.5, 1.0, 0.0, -1.0])
    # entry 0.5; roll at 03-04 with a change: 0.5 + 0.25 orders; exit 0.25
    assert f["cost"].tolist() == pytest.approx([0.05, 0.0, 0.075, 0.0, 0.025])
    assert f["turnover"].tolist() == pytest.approx([0.5, 0.0, 0.0, 0.0, 0.25])
    st = R.stress_per_order("ZN", np.array([8.0]))[0]
    assert st == pytest.approx((1 / 64 + 1.25 / 1000) * 100 / 8.0)


# ------------------------------------------------------------------ statistics and gates


def test_holm_and_floored_t() -> None:
    """Holm is monotone; the floored t never exceeds the iid t."""
    adj = R.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert adj == {"a": 0.03, "c": 0.06, "b": 0.06}
    x = np.random.default_rng(4).normal(0.1, 1.0, 500)
    iid = x.mean() / (x.std(ddof=1) / math.sqrt(len(x)))
    assert abs(R.floored_t(x)) <= abs(iid) + 1e-12


# ------------------------------------------------------------------ seal and post-pass


def test_guard_raises_after_end() -> None:
    """A row after the last readable date raises; the default run ends 2024-12-31."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2025, 1, 1)], date(2024, 12, 31))
    cfg = R.make_config()
    assert cfg.end == date(2024, 12, 31)
    assert max(hi for _, hi in cfg.windows.values()) < date(2025, 1, 1)
    assert not cfg.post_pass


def test_post_pass_refused_without_h1_pass(tmp_path: Path) -> None:
    """The post-pass read is refused when results.json is missing or records no H1 pass."""
    missing = tmp_path / "none.json"
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"], results_path=missing)
    fail = tmp_path / "fail.json"
    fail.write_text(json.dumps({"card_pass": False, "arms": {"H1": {"pass": False}}}))
    with pytest.raises(R.PostPassRefusedError):
        R.main(["--post-pass-read"], results_path=fail)
    ok = tmp_path / "ok.json"
    ok.write_text(json.dumps({"card_pass": True, "arms": {"H1": {"pass": True}}}))
    assert R.post_pass_allowed(ok)
    assert not R.post_pass_allowed(HERE / R.OUT_DEFAULT) or json.loads(
        (HERE / R.OUT_DEFAULT).read_text()
    ).get("card_pass")


# ------------------------------------------------------------------ written outputs


def test_results_sealed_and_complete() -> None:
    """results.json: nothing loaded on or after 2025-01-01; every arm and window present."""
    res = json.loads((HERE / "results.json").read_text())
    assert res["loaded_max_date"] < "2025-01-01"
    assert all(v < "2025-01-01" for v in res["loaded"].values())
    assert res["run_id"] == "claude-r0-20261210"
    assert not res["post_pass_read"]
    assert set(res["arms"]) == {"H1", "S1", "S2", "S3"}
    for a in res["arms"].values():
        assert set(a["windows"]) == {"development", "validation", "recent"}
    assert max(res["engine_check_max_abs_diff"].values()) <= 1e-6


def test_trials_rows() -> None:
    """trials.jsonl: id format, status ok, finite values, the three samples, the run id."""
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert rows
    pat = re.compile(r"^TVRP-1/[A-Za-z0-9]+/b50k$")
    for r in rows:
        assert pat.match(r["candidate_id"])
        assert r["candidate_id"].count("-") == 1
        assert r["status"] == "ok"
        assert r["run_id"] == "claude-r0-20261210"
        assert r["sample"] in {"development", "validation", "recent"}
        assert math.isfinite(r["value"])
    assert {r["sample"] for r in rows} == {"development", "validation", "recent"}


def test_no_local_paths_in_outputs() -> None:
    """No absolute local home path in any written file of this folder."""
    bad = "/" + "Users"
    for name in ("results.json", "trials.jsonl", "REPORT.md", "run_b50k.py"):
        assert bad not in (HERE / name).read_text()
