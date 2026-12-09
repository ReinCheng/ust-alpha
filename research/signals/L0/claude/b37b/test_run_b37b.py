"""Known-answer tests of the L0 batch-37 screen B (``run_b37b.py``).

Run: ``uv run --locked pytest research/signals/L0/claude/b37b -q``. Synthetic data only. The tests
fix symbol decoding, the FND-3 held-contract rule, settlement knowledge at the decision, event
booking (P&L, costs, tranche weights, the seal), each card's trigger logic, the net-basis
arithmetic, the claims calendar and the statistics helpers.
"""

import importlib.util
import math
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b37b.py"
    spec = importlib.util.spec_from_file_location("l0b37b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()


def _sessions(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if R.roll2.is_business_day(d):
            out.append(d)
        d += timedelta(days=1)
    return out


CAL = R.make_calendar(_sessions(date(2016, 1, 4), date(2016, 12, 30)))


def _root(cal: Any, n_cols: int | None = None, **arrays: np.ndarray) -> Any:
    n = cal.n
    cols = cal.deliveries
    shape = (n, len(cols) if n_cols is None else n_cols)
    base = {
        k: np.full(shape, np.nan)
        for k in (
            "settle",
            "settle_at",
            "prelim",
            "prelim_at",
            "oi",
            "oi_at",
            "mark",
            "mark1530",
            "hi",
            "lo",
        )
    }
    base |= arrays
    rd = R.RootData(
        root="ZN",
        col={d: i for i, d in enumerate(cols)},
        tick=dict.fromkeys(cols, 1 / 64),
        bpp=np.full(n, 10.0),
        **base,
    )
    rd.known1 = np.ones(shape, dtype=bool)
    return rd


def test_decode_delivery_handles_decade_reuse() -> None:
    """Decode delivery handles decade reuse."""
    assert R.decode_delivery("ZNH0", date(2019, 12, 20)) == 202003
    assert R.decode_delivery("ZNZ9", date(2019, 12, 2)) == 201912
    assert R.decode_delivery("ZNM1", date(2011, 5, 31)) == 201106


def test_held_contract_switches_at_fnd_minus_3_and_caps_exit() -> None:
    """Held contract switches at fnd minus 3 and caps exit."""
    f = CAL.fnd_i[201606]  # FND of June 2016 = 2016-05-31
    assert CAL.days[f] == date(2016, 5, 31)
    assert CAL.held(f - 4) == 201606
    assert CAL.held(f - 3) == 201609
    ev = R.make_event(CAL, "ZN", f - 5, 10, 1)
    assert ev.delivery == 201606
    assert ev.exit == f - 3


def test_near_fnd_window() -> None:
    """Near fnd window."""
    f = CAL.fnd_i[201609]
    assert CAL.near_fnd(f - 15, 15, 2)
    assert CAL.near_fnd(f + 2, 15, 2)
    assert not CAL.near_fnd(f + 3, 15, 2)


def test_known_previous_requires_release_before_decision() -> None:
    """Known previous requires release before decision."""
    dec = np.array([100, 200, 300], dtype=np.int64)
    settle = np.array([[1.0], [2.0], [3.0]])
    at = np.array([[150.0], [250.0], [400.0]])
    prelim = np.array([[1.0], [9.0], [3.0]])
    pat = np.array([[90.0], [150.0], [150.0]])
    k = R.known_previous(settle, at, prelim, pat, dec)
    assert not k[0, 0]
    assert k[1, 0]  # final at 150 <= 200
    assert k[2, 0]  # final at 250 <= 300
    at2 = np.array([[150.0], [350.0], [400.0]])
    k2 = R.known_previous(settle, at2, prelim, pat, dec)
    assert not k2[2, 0]  # final late, preliminary early but a different value


def test_book_pnl_costs_weight_and_seal() -> None:
    """Book pnl costs weight and seal."""
    n = CAL.n
    settle = np.full((n, len(CAL.deliveries)), np.nan)
    c = CAL.deliveries.index(201609)
    settle[:, c] = 100.0 + 0.01 * np.arange(n)
    rd = _root(CAL, settle=settle)
    i = CAL.index_of(date(2016, 6, 15))
    ev = R.Event(root="ZN", delivery=201609, entry=i, exit=i + 5, direction=-1, weight=0.2)
    windows = {"development": (date(2016, 1, 1), date(2016, 12, 31))}
    b = R.book([ev], CAL, {"ZN": rd}, {"ZN": 0.02}, windows)
    row = b.events.iloc[0]
    assert row["gross"] == pytest.approx(-0.05 * 10.0)
    assert row["net"] == pytest.approx(-0.5 - 0.04)
    daily = b.daily_net["development"]
    assert daily.sum() == pytest.approx(0.2 * (-0.5 - 0.04))
    assert daily.loc[CAL.days[i]] == pytest.approx(-0.2 * 0.02)
    late = R.Event(root="ZN", delivery=201609, entry=n - 2, exit=n + 1, direction=1)
    assert R.book([late], CAL, {"ZN": rd}, {"ZN": 0.02}, windows).dropped_seal == 1


def test_xrun8_trigger_long_after_run_above_then_close_below() -> None:
    """Xrun8 trigger long after run above then close below."""
    n = CAL.n
    cols = len(CAL.deliveries)
    settle = np.full((n, cols), np.nan)
    mark = np.full((n, cols), np.nan)
    c = CAL.deliveries.index(201609)
    i = CAL.index_of(date(2016, 7, 20))
    px = 100.0 + 0.1 * np.arange(n)  # steady rise: every settlement above its SMA5
    settle[:, c] = px
    mark[:, c] = px
    mark[i, c] = px[i] - 1.0  # the mark of day i falls below SMA5
    rd = _root(CAL, settle=settle, mark=mark)
    sig, _ = R.xrun8_signals(CAL, rd)
    assert sig.get(i) == 1
    assert i - 1 not in sig
    lit, _ = R.xrun8_signals(CAL, rd, literal=True)
    assert i not in lit  # the settlement itself kept rising


def test_rollpres_quintile_sides() -> None:
    """Rollpres quintile sides."""
    hist = np.arange(12, dtype=float)
    assert R.quintile_side(hist, 20.0) == 1
    assert R.quintile_side(hist, -5.0) == -1
    assert R.quintile_side(hist, 5.5) == 0
    assert R.quintile_side(hist[:11], 20.0) == 0  # fewer than 12 previous rolls


def test_oiacc_long_and_short_conditions() -> None:
    """Oiacc long and short conditions."""
    n = CAL.n
    cols = len(CAL.deliveries)
    c = CAL.deliveries.index(201612)
    e = CAL.index_of(date(2016, 10, 12))  # not near an FND, not an FOMC week
    d = e - 1
    hi = np.full((n, cols), np.nan)
    lo = np.full((n, cols), np.nan)
    oi = np.full((n, cols), np.nan)
    oi_at = np.full((n, cols), 0.0)
    hi[d - 2 : d + 1, c] = [100.0, 100.1, 100.3]
    lo[d - 2 : d + 1, c] = [99.0, 99.1, 99.3]
    oi[d - 2 : d + 1, c] = [1000.0, 1010.0, 1030.0]
    settle = np.full((n, cols), 100.0)
    rd = _root(CAL, hi=hi, lo=lo, oi=oi, oi_at=oi_at, settle=settle)
    ev = R.Events(
        rel0830=frozenset(),
        rel1000=frozenset(),
        fomc=frozenset(),
        fomc_sched=frozenset(),
        auctions=frozenset(),
    )
    h1, _, _ = R.oiacc_signals(CAL, rd, ev)
    assert h1.get(e) == 1
    hi[d - 2 : d + 1, c] = [100.3, 100.2, 100.0]
    lo[d - 2 : d + 1, c] = [99.3, 99.2, 99.0]
    h1, _, _ = R.oiacc_signals(CAL, rd, ev)
    assert h1.get(e) == -1
    oi[d - 2 : d + 1, c] = [1000.0, 1020.0, 1030.0]  # rising but decelerating
    h1, _, _ = R.oiacc_signals(CAL, rd, ev)
    assert e not in h1


def test_oishock_trigger_and_confirmation() -> None:
    """Oishock trigger and confirmation."""
    n = CAL.n
    rng = np.random.default_rng(1)
    ret = rng.normal(0, 0.05, n)
    vol = np.full(n, 1000.0)
    i = 100
    ret[i], vol[i] = 0.5, 5000.0
    p0 = np.full(n, 100.0)
    p1 = p0 + ret
    p15 = p0 + 0.6 * ret
    w = R.Window830(days=CAL.days, vol=vol, ret=ret, p0=p0, p1=p1, p15=p15, spike=np.full(n, 1.0))
    ev = R.Events(
        rel0830=frozenset(),
        rel1000=frozenset(),
        fomc=frozenset(),
        fomc_sched=frozenset(),
        auctions=frozenset(),
    )
    trig, _, _ = R.oishock_triggers(w, CAL, ev)
    assert trig == {i: 1}
    p15[i] = 100.2  # keeps only 40% of the move
    w2 = R.Window830(days=CAL.days, vol=vol, ret=ret, p0=p0, p1=p1, p15=p15, spike=np.full(n, 1.0))
    assert R.oishock_triggers(w2, CAL, ev)[0] == {}
    ev2 = R.Events(
        rel0830=frozenset({CAL.days[i]}),
        rel1000=frozenset(),
        fomc=frozenset(),
        fomc_sched=frozenset(),
        auctions=frozenset(),
    )
    assert R.oishock_triggers(w, CAL, ev2)[0] == {}


def test_trading_day_of_month_and_tdm_events() -> None:
    """Trading day of month and tdm events."""
    tdm = R.trading_day_of_month(CAL)
    assert tdm[0] == 1
    evs = R.tdm_events(CAL, "ZN")
    assert len(evs) == 12
    for e in evs:
        assert tdm[e.entry] == 9
        assert tdm[e.exit] == 12
    assert len(R.tdm_events(CAL, "ZN", frozenset({2, 5, 8, 11}))) == 8


def test_net_basis_zero_when_futures_price_is_forward_at_repo() -> None:
    """Net basis zero when futures price is forward at repo."""
    settle = np.array([np.datetime64("2016-03-01")])
    delivery = np.array([np.datetime64("2016-06-30")])
    maturity = np.array([np.datetime64("2023-02-15")])
    clean = np.array([95.0])
    coupon = np.array([0.0])
    income, expo = R.carry_terms(settle, delivery, clean, coupon, maturity)
    days = 121
    assert income[0] == pytest.approx(0.0)
    assert expo[0] == pytest.approx(95.0 * days / 360)
    rate_bp = np.array([50.0])
    cf = np.array([0.8])
    fut = clean * (1 + 0.005 * days / 360) / cf
    irr, nb = R.net_basis_32(clean, fut, cf, income, expo, rate_bp)
    assert irr[0] == pytest.approx(50.0)
    assert nb[0] == pytest.approx(0.0, abs=1e-9)


def test_carry_counts_a_coupon_paid_before_delivery() -> None:
    """Carry counts a coupon paid before delivery."""
    settle = np.array([np.datetime64("2016-01-04")])
    delivery = np.array([np.datetime64("2016-03-31")])
    maturity = np.array([np.datetime64("2022-02-15")])
    income, _ = R.carry_terms(settle, delivery, np.array([100.0]), np.array([2.0]), maturity)
    # accrued 15-Feb..31-Mar (45 of 182 days) minus accrued 15-Aug..4-Jan (142 of 184) plus 1.0
    expected = 1.0 * 45 / 182 - 1.0 * 142 / 184 + 1.0
    assert income[0] == pytest.approx(expected, rel=1e-9)


def test_jobless_claims_move_off_thanksgiving() -> None:
    """Jobless claims move off thanksgiving."""
    days = R.jobless_claims_days(date(2016, 11, 1), date(2016, 11, 30))
    assert date(2016, 11, 23) in days  # Wednesday before Thanksgiving
    assert date(2016, 11, 24) not in days
    assert date(2016, 11, 17) in days


def test_guard_raises_on_sealed_dates() -> None:
    """Guard raises on sealed dates."""
    with pytest.raises(ValueError, match="sealed"):
        R.guard([date(2025, 1, 2)], "x")
    R.guard([date(2024, 12, 31)], "ok")
    assert R.LOADED["ok"] == date(2024, 12, 31)


def test_statistics_helpers() -> None:
    """Statistics helpers."""
    assert R.holm({"a": 0.01, "b": 0.04, "c": 0.5}) == {
        "a": pytest.approx(0.03),
        "b": pytest.approx(0.08),
        "c": pytest.approx(0.5),
    }
    assert R.top_share([5, 1, 1, 1, 1, 1, -5], k=1) == pytest.approx(1.0)
    assert math.isnan(R.top_share([-1.0, -2.0]))
    assert R.ex_best([1, 2, 3, 10, 20, 30, 40], k=5) == pytest.approx(1.5)
    assert math.isnan(R.iid_t([1.0, 1.0]))
    assert R.two_sided_p(None) == 1.0
