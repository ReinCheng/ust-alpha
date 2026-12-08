"""Known-answer and causality tests of the K1 DAILYML-1 screen (batch 25).

Run: ``uv run --locked pytest -q research/signals/L0/claude/b25k1``. Synthetic data except the
``localdata`` test, which perturbs the real inputs after a date and checks that no earlier feature
row changes.
"""

import dataclasses
import importlib.util
import sys
from datetime import date, time, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest
from sklearn.ensemble import GradientBoostingRegressor

from ustalpha.config import DATA_DIR
from ustalpha.screen.engine import LegMarks, simulate, treasury


def _load() -> ModuleType:
    path = Path(__file__).with_name("screen_b25k1.py")
    spec = importlib.util.spec_from_file_location("l0b25k1_claude_screen", path)
    assert spec is not None
    assert spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


K = _load()
NY = "America/New_York"


def _sessions(n: int, start: date = date(2015, 1, 5)) -> list[date]:
    return [d.date() for d in pd.bdate_range(start, periods=n)]


def _synthetic_sources(n: int = 260, seed: int = 1) -> object:
    """Every source of the card on ``n`` weekday sessions with realistic publication clocks."""
    rng = np.random.default_rng(seed)
    days = _sessions(n)
    mark = K.ny_at(days, time(15, 0))
    calendar = pd.DataFrame(
        {"session_date": days, "mark_at": mark, "long_ret_bp": rng.normal(0, 5, n)}
    )
    tsy = []
    for root in K.TSY_ROOTS:
        px = 110 + np.cumsum(rng.normal(0, 0.3, n))
        tsy.append(
            pd.DataFrame(
                {
                    "session_date": days,
                    "root": root,
                    "available_at": mark,
                    "mark_px": px,
                    "prev_px": np.r_[np.nan, px[:-1]],
                    "dv01_bp": 7 + rng.normal(0, 0.1, n),
                }
            )
        )
    settle = [
        pd.DataFrame(
            {
                "trade_date": days,
                "root": root,
                "available_at": K.ny_at(days, time(19, 10)),
                "log_ret": rng.normal(0, 0.01, n),
            }
        )
        for root in K.XASSET
    ]
    next_noon = K.ny_at([d + timedelta(days=1) for d in days], time(12, 0))
    stir = pd.concat(
        [
            pd.DataFrame(
                {
                    "trade_date": days,
                    "point": p,
                    "available_at": next_noon,
                    "change_bp": rng.normal(0, 2, n),
                }
            )
            for p in K.STIR_POINTS
        ],
        ignore_index=True,
    )
    tuesdays = pd.date_range("2011-01-04", days[-1], freq="W-TUE")
    fridays = K.ny_at([d.date() + timedelta(days=3) for d in tuesdays], time(15, 30))
    fields = {
        f"{t}_{s}_contracts": rng.integers(0, 10_000, len(tuesdays)).astype(float)
        for t in K.TFF_TRADERS
        for s in ("long", "short")
    }
    tf = pd.concat(
        [
            pd.DataFrame(
                {
                    "report_date": tuesdays.tz_localize("UTC"),
                    "contract": r,
                    "available_at": fridays,
                    **fields,
                }
            )
            for r in K.TFF_ROOTS
        ],
        ignore_index=True,
    )
    gdays = _sessions(n + 30, days[0] - timedelta(days=42))
    gsw = pd.DataFrame(
        {
            "date": gdays,
            "available_at": K.ny_at([d + timedelta(days=14) for d in gdays], time(0, 0)),
            "s2s10s_bp": 100 + rng.normal(0, 5, len(gdays)),
            "s5s30s_bp": 80 + rng.normal(0, 5, len(gdays)),
        }
    )
    events = pd.DataFrame(
        {
            "kind": ["fomc", "data", "opex", "auction10", "data"],
            "time_utc": K.ny_at([days[30], days[40], days[50], days[60], days[61]], time(8, 30)),
        }
    )
    return K.Sources(
        calendar=calendar,
        treasury=pd.concat(tsy, ignore_index=True),
        settlements=pd.concat(settle, ignore_index=True),
        vix=pd.DataFrame(
            {
                "date": days,
                "vix": 15 + rng.normal(0, 1, n),
                "available_at": K.ny_at([d + timedelta(days=1) for d in days], time(0, 0)),
            }
        ),
        iv=pd.DataFrame(
            {"trade_date": days, "available_at": next_noon, "atm_iv": rng.normal(0.05, 0.005, n)}
        ),
        skew=pd.DataFrame(
            {"trade_date": days, "available_at": next_noon, "rr25": rng.normal(0, 0.004, n)}
        ),
        stir=stir,
        tff=tf,
        gsw=gsw,
        events=events,
    )


MARKET = ("treasury", "settlements", "vix", "iv", "skew", "stir", "tff", "gsw")


def _perturb(src: object, cut: pd.Timestamp, *, drop: bool) -> object:
    """Scale and noise (or drop) every market row published after ``cut``."""
    rng = np.random.default_rng(7)
    changes = {}
    for name in MARKET:
        frame = getattr(src, name).copy()
        after = pd.to_datetime(frame["available_at"], utc=True) > cut
        if drop:
            frame = frame.loc[~after]
        else:
            num = [c for c in frame.select_dtypes("number").columns if c != "available_at"]
            noise = rng.normal(0, 1, (int(after.sum()), len(num)))
            frame.loc[after, num] = frame.loc[after, num].to_numpy() * 3.7 + noise
        changes[name] = frame.reset_index(drop=True)
    return dataclasses.replace(src, **changes)


def _assert_same_past(base: pd.DataFrame, other: pd.DataFrame, cut: pd.Timestamp) -> None:
    past = pd.to_datetime(base["cutoff"], utc=True) <= cut
    a = base.loc[past].drop(columns="cutoff").to_numpy(dtype=float)
    b = other.loc[past].drop(columns="cutoff").to_numpy(dtype=float)
    np.testing.assert_allclose(a, b, rtol=0, atol=1e-9, equal_nan=True)


def test_features_causal_synthetic() -> None:
    """Corrupting or dropping market rows published after a cutoff never moves an earlier row."""
    src = _synthetic_sources()
    base = K.build_features(src)
    assert list(base.columns) == ["cutoff", *K.FEATURES]
    assert base.loc[base.index[-1], K.FEATURES[:16]].notna().all()
    for k in (90, 150, 230):
        cut = pd.Timestamp(base["cutoff"].iloc[k])
        _assert_same_past(base, K.build_features(_perturb(src, cut, drop=False)), cut)
        _assert_same_past(base, K.build_features(_perturb(src, cut, drop=True)), cut)
        later = pd.to_datetime(base["cutoff"], utc=True) > cut
        moved = K.build_features(_perturb(src, cut, drop=False)).loc[later, "tsy_ZN_dy1_bp"]
        assert not np.allclose(moved.to_numpy(), base.loc[later, "tsy_ZN_dy1_bp"].to_numpy())


def test_treasury_feature_uses_previous_mark() -> None:
    """The 1-session ZN change at t is the move into the mark of t-1 (the mark of t is later)."""
    src = _synthetic_sources()
    feats = K.build_features(src)
    zn = src.treasury.loc[src.treasury["root"].eq("ZN")].reset_index(drop=True)
    i = 100
    dv = zn["dv01_bp"].iloc[i - 1 - K.DV01_LAG_SESSIONS]
    expected = -(zn["mark_px"].iloc[i - 1] - zn["mark_px"].iloc[i - 2]) * 100 / dv
    assert feats["tsy_ZN_dy1_bp"].iloc[i] == pytest.approx(expected)


def test_settlement_running_max_clock() -> None:
    """A late settlement row delays every later row of that root until it is public."""
    days = _sessions(30)
    avail = K.ny_at(days, time(19, 0))
    avail = avail.where(np.arange(30) != 20, K.ny_at([days[22]], time(13, 0))[0])
    st = pd.DataFrame(
        {"trade_date": days, "root": "ES", "available_at": avail, "log_ret": np.arange(30.0)}
    )
    st = pd.concat([st.assign(root=r) for r in K.XASSET], ignore_index=True)
    cut = pd.Series(K.ny_at(days, K.CUTOFF_TIME), index=days)
    got = K.settlement_features(st, cut)["xa_ES_r1"]
    assert got.iloc[21] == 19.0  # day 20's settlement is not public on day 21
    assert got.iloc[22] == 21.0  # by 13:00 on day 22 both 20 and 21 are public


def test_asof_tolerance() -> None:
    """Values older than the tolerance are missing, never carried further."""
    src = pd.DataFrame(
        {"available_at": pd.to_datetime(["2015-01-01", "2015-02-01"], utc=True), "v": [1.0, 2.0]}
    )
    cut = pd.Series(pd.to_datetime(["2015-01-05", "2015-01-20", "2015-02-02"], utc=True))
    got = K.asof(cut, src, ["v"], pd.Timedelta(days=10))["v"]
    assert got.iloc[0] == 1.0
    assert np.isnan(got.iloc[1])
    assert got.iloc[2] == 2.0


def test_labels_known_answer() -> None:
    """y_t sums the five session returns after t; known at the mark of t+5."""
    days = _sessions(10)
    cal = pd.DataFrame(
        {
            "session_date": days,
            "mark_at": K.ny_at(days, time(15, 0)),
            "long_ret_bp": [1.0, 2, 3, 4, 5, 6, np.nan, 8, 9, 10],
        }
    )
    lab = K.labels(cal)
    assert lab["y"].iloc[0] == pytest.approx(2 + 3 + 4 + 5 + 6)
    assert lab["y"].iloc[2] == pytest.approx(4 + 5 + 6 + 0 + 8)
    assert lab["y"].iloc[5:].isna().all()
    assert lab["known_at"].iloc[0] == cal["mark_at"].iloc[5]


def test_calendar_flags_window() -> None:
    """Flags count events after the 15:00 mark of t up to the 15:00 mark of t+5."""
    days = _sessions(20)
    cal = pd.DataFrame({"session_date": days})
    ev = pd.DataFrame({"kind": ["fomc"], "time_utc": K.ny_at([days[10]], time(14, 0))})
    got = K.calendar_features(cal, ev)["cal_fomc_in5"].to_numpy()
    assert got[5:10].tolist() == [1.0] * 5  # t = 5..9: 14:00 of day 10 is inside (t, t+5]
    assert got[4] == 0.0
    assert got[10] == 0.0  # 14:00 on t is before the 15:00 mark of t
    month_end = K.calendar_features(cal, ev.iloc[:0])["cal_to_month_end"]
    assert month_end.iloc[-1] == 0.0


def _toy_frames(n: int = 400, seed: int = 3) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(seed)
    days = _sessions(n, date(2012, 1, 2))
    x = rng.normal(0, 1, (n, 4))
    x[rng.random((n, 4)) < 0.02] = np.nan
    cal = pd.DataFrame(
        {
            "session_date": days,
            "mark_at": K.ny_at(days, time(15, 0)),
            "long_ret_bp": np.r_[0.0, 2 * np.nan_to_num(x[:-1, 0])] + rng.normal(0, 1, n),
        }
    )
    feats = pd.DataFrame(x, columns=["a", "b", "c", "d"], index=pd.Index(days))
    feats.insert(0, "cutoff", K.ny_at(days, K.CUTOFF_TIME))
    return feats, K.labels(cal)


def _small_gbm() -> GradientBoostingRegressor:
    return GradientBoostingRegressor(n_estimators=15, max_depth=2, subsample=0.8, random_state=0)


@pytest.mark.parametrize("model", ["ridge", "gbm"])
def test_walk_forward_causal(model: str) -> None:
    """Perturbing features after t and labels known after t's cutoff never changes f(<= t)."""
    feats, lab = _toy_frames()
    kw = {"first_forecast": date(2013, 1, 1), "fit_start": date(2012, 1, 2), "gbm": _small_gbm}
    base = K.walk_forward(feats, lab, model, **kw).forecast
    assert base.index[0] >= date(2013, 1, 1)
    rng = np.random.default_rng(11)
    for k in (5, 40, 90):
        t = base.index[k]
        cut = feats.loc[t, "cutoff"]
        f2, l2 = feats.copy(), lab.copy()
        after = f2["cutoff"] > cut
        cols = ["a", "b", "c", "d"]
        f2.loc[after, cols] = f2.loc[after, cols].to_numpy() * 3.7 + rng.normal(
            0, 1, (int(after.sum()), 4)
        )
        unknown = pd.to_datetime(l2["known_at"], utc=True) >= cut
        l2.loc[unknown, "y"] = l2.loc[unknown, "y"] * -2.0 + 5.0
        got = K.walk_forward(f2, l2, model, **kw).forecast
        past = [d for d in base.index if d <= t]
        np.testing.assert_allclose(got[past].to_numpy(), base[past].to_numpy(), atol=1e-10)


def test_walk_forward_refits_and_purge() -> None:
    """Refits every 21 sessions; no training label is known at or after the refit cutoff."""
    feats, lab = _toy_frames()
    wf = K.walk_forward(
        feats, lab, "ridge", first_forecast=date(2013, 1, 1), fit_start=date(2012, 1, 2)
    )
    days = list(wf.forecast.index)
    assert [f.refit for f in wf.fits] == days[::21]
    first = wf.fits[0]
    i = list(feats.index).index(first.refit)
    assert first.n_train <= i - K.HORIZON  # the five overlapping labels are purged
    assert all(f.alpha in K.RIDGE_ALPHAS for f in wf.fits)


def test_ridge_recovers_signal() -> None:
    """Ridge with CV alpha finds a strong linear signal (known answer, sign and size)."""
    rng = np.random.default_rng(0)
    x = rng.normal(0, 1, (800, 3))
    y = 2.0 * x[:, 0] + rng.normal(0, 0.5, 800)
    alpha = K.ridge_cv_alpha(x, y)
    beta, _ = K.ridge_fit(x, y, alpha)
    assert beta[0] == pytest.approx(2.0, abs=0.1)
    assert abs(beta[1]) < 0.1


def test_threshold_and_tranches() -> None:
    """Flat until 21 forecasts; trade when |f| > trailing median; position = last five tranches."""
    idx = _sessions(40)
    f = pd.Series(np.r_[np.ones(25), 10.0, -10.0, np.ones(13) * 0.5], index=idx)
    side = K.threshold_side(f)
    assert (side.iloc[:20] == 0).all()
    assert side.iloc[25] == 1.0
    assert side.iloc[26] == -1.0
    assert side.iloc[30] == 0.0  # 0.5 is below the median of mostly ones
    pos = K.tranche_position(pd.Series([1.0, 1, 1, 1, 1, 1, -1, 0, 0, 0, 0, 0], index=idx[:12]))
    assert pos.tolist() == pytest.approx(
        [0.2, 0.4, 0.6, 0.8, 1.0, 1.0, 0.6, 0.4, 0.2, 0.0, -0.2, 0.0]
    )


def test_cutoff_row_executes_at_same_day_mark() -> None:
    """A row stamped 14:30 on t trades at the 15:00 mark of t and earns t+1's return."""
    days = _sessions(10)
    marks = K.ny_at(days, time(15, 0))
    ret = np.arange(10.0)
    lm = LegMarks(
        session_date=tuple(days),
        mark_ns=np.asarray(marks.asi8, dtype=np.int64),
        long_ret_bp=ret,
        roll_fraction=np.zeros(10),
        order_cost_bp=np.zeros(10),
    )
    stamp = K.ny_at([days[3], days[4]], K.CUTOFF_TIME)
    target = pd.DataFrame({"ZN": [1.0, 0.0]}, index=stamp)
    sim = simulate(target, {"ZN": treasury("ZN")}, sample="development", marks={"ZN": lm})
    assert sim.daily["units_ZN"].iloc[3] == 1.0
    assert sim.daily["gross_bp"].sum() == pytest.approx(ret[4])


def test_holm() -> None:
    """Holm step-down known answer."""
    got = K.holm({"a": 0.01, "b": 0.04, "c": 0.03})
    assert got == pytest.approx({"a": 0.03, "c": 0.06, "b": 0.06})


@pytest.mark.localdata
def test_features_causal_real_data() -> None:
    """Real inputs: corrupt or drop every market row published after a cutoff; past rows hold."""
    if not (DATA_DIR / "panels" / "rates_1m").exists():
        pytest.skip("local data not available")
    src = K.load_sources("development")
    base = K.build_features(src)
    for day in (date(2013, 6, 14), date(2016, 11, 9)):
        cut = pd.Timestamp(base.loc[day, "cutoff"])
        _assert_same_past(base, K.build_features(_perturb(src, cut, drop=False)), cut)
        _assert_same_past(base, K.build_features(_perturb(src, cut, drop=True)), cut)
