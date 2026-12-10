"""Known-answer tests of CLOCKCASH-1 screen J (``run_b45j.py``): timing, walk-forward, seal.

Run: ``uv run --locked pytest research/signals/L0/claude/b45j -q``. Synthetic data only, except
the last test, which reads the written ``results.json`` seal record when it exists.
"""

import hashlib
import importlib.util
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType

import numpy as np
import pandas as pd
import pytest

HERE = Path(__file__).resolve().parent


def _load() -> ModuleType:
    path = HERE / "run_b45j.py"
    spec = importlib.util.spec_from_file_location("run_b45j", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
F = R.F


def _weekdays(start: date, n: int) -> list[date]:
    out: list[date] = []
    d = start
    while len(out) < n:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _panel(r: np.ndarray, slot: np.ndarray, side: float = 0.0) -> object:
    m, n = r.shape
    return R.make_panel(
        [f"C{i}" for i in range(m)],
        r=r,
        has=np.ones((m, n), dtype=bool),
        fee=np.zeros((m, n)),
        side=np.full((m, n), side),
        slot=dict.fromkeys(R.CASH_SLOTS, slot),
    )


def test_windows_offsets_and_order() -> None:
    """W1 and W2 end at or before the event's eod; W4 and W5 start at or after it."""
    clock = F.Clock(name="x", d=np.array([5, 10, 20]), slot=np.full(3, -1))
    for w, (lo, hi) in R.WINDOW_OFFSETS.items():
        sp = R.cash_spans(clock, w, 30)
        assert (sp.a == clock.d + lo).all()
        assert (sp.b == clock.d + hi).all()
        assert (sp.a < sp.b).all()
        assert (sp.entry_t < sp.exit_t).all()
        assert sp.kind == F.KIND_MM
    assert (R.cash_spans(clock, "W2", 30).b == clock.d).all()
    assert (R.cash_spans(clock, "W1", 30).b < clock.d).all()
    assert (R.cash_spans(clock, "W5", 30).a > clock.d).all()


def test_otr_by_issue_date_uses_only_the_past() -> None:
    """The on-the-run on day t is the latest issue settled by t; later issues are never seen."""
    issues = pd.DataFrame(
        {
            "cusip": ["A", "B", "C"],
            "auction_date": pd.to_datetime(["2020-01-10", "2020-02-10", "2020-03-10"]),
            "issue_date": pd.to_datetime(["2020-01-15", "2020-02-15", "2020-03-15"]),
        }
    )
    days = [date(2020, 1, 14), date(2020, 1, 15), date(2020, 2, 14), date(2020, 3, 20)]
    otr, off = R.otr_schedule(issues, days)
    assert otr == ["", "A", "A", "C"]
    assert off == ["", "", "", "B"]
    # Adding a future issue does not change any earlier day.
    more = pd.concat(
        [
            issues,
            pd.DataFrame(
                {
                    "cusip": ["D"],
                    "auction_date": pd.to_datetime(["2020-04-10"]),
                    "issue_date": pd.to_datetime(["2020-04-15"]),
                }
            ),
        ],
        ignore_index=True,
    )
    assert R.otr_schedule(more, days) == (otr, off)


def test_cash_leg_uses_prices_only_inside_the_window() -> None:
    """A leg's gross sums returns in (entry, exit]; returns before entry or after exit are unused.

    The CUSIP is chosen at entry: a slot that switches inside the window keeps the entry CUSIP.
    """
    n = 12
    rng = np.random.default_rng(0)
    r = rng.normal(size=(2, n))
    slot = np.array([0] * 5 + [1] * 7, dtype=np.int64)  # switch at session 5
    clock = F.Clock(name="x", d=np.array([4]), slot=np.array([-1]))
    sp = R.cash_spans(clock, "W4", n)  # entry 4, exit 6
    g, _, v, c = R.cash_leg(_panel(r, slot), "OTR2", sp)
    assert v.all()
    assert c[0] == 0
    assert g[0] == pytest.approx(r[0, 5] + r[0, 6])
    r2 = r.copy()
    r2[:, :5] = 99.0  # before and at entry
    r2[:, 7:] = -99.0  # after exit
    g2, _, _, _ = R.cash_leg(_panel(r2, slot), "OTR2", sp)
    assert g2[0] == pytest.approx(g[0])


def test_cash_leg_invalid_on_unknown_return() -> None:
    """A NaN return inside the window (first price of a CUSIP) invalidates the event."""
    r = np.zeros((1, 10))
    r[0, 5] = np.nan
    clock = F.Clock(name="x", d=np.array([4, 7]), slot=np.full(2, -1))
    sp = R.cash_spans(clock, "W4", 10)
    _, _, v, _ = R.cash_leg(_panel(r, np.zeros(10, dtype=np.int64)), "OTR2", sp)
    assert v.tolist() == [False, True]


def test_leg_returns_known_answer() -> None:
    """Flat clean price, no financing: the long return is the accrual over the DV01."""
    days = np.array(["2020-03-02", "2020-03-03", "2020-03-04"], dtype="datetime64[D]")
    settle = days + np.timedelta64(1, "D")
    px = np.full(3, 100.0)
    zeros = np.zeros(4000)
    r, fee, has = R.leg_returns(
        px, 2.0, np.datetime64("2030-02-15"), settle, R.cum_nights(zeros), R.cum_nights(zeros)
    )
    assert has.all()
    assert np.isnan(r[0])
    # one day of accrual of a 2% coupon = 2/365-ish per 100 over the six-month period
    y = R.cash.yield_from_price(
        px[:1], np.array([2.0]), np.array([np.datetime64("2030-02-15")]), settle[:1]
    )
    up = R.cash.price_from_yield(
        y - 0.01, np.array([2.0]), np.array([np.datetime64("2030-02-15")]), settle[:1]
    )
    dn = R.cash.price_from_yield(
        y + 0.01, np.array([2.0]), np.array([np.datetime64("2030-02-15")]), settle[:1]
    )
    dv01 = float((up - dn)[0] / 2)
    prev, nxt, _ = R.cash.coupon_period(settle[:2], np.full(2, np.datetime64("2030-02-15")))
    acc = 1.0 * (settle[:2] - prev).astype(float) / (nxt - prev).astype(float)
    assert r[1] == pytest.approx((acc[1] - acc[0]) / dv01, rel=1e-9)
    assert (fee == 0).all()


def test_financing_and_fee_signs() -> None:
    """Financing lowers the long return; the SOMA fee is a positive short cost."""
    days = np.array(["2020-03-02", "2020-03-03"], dtype="datetime64[D]")
    settle = days + np.timedelta64(1, "D")
    px = np.full(2, 100.0)
    mat = np.datetime64("2030-02-15")
    k = int(R.night_index(settle[:1])[0])
    rate = np.zeros(4000)
    rate[k] = 0.01
    fee_n = np.zeros(4000)
    fee_n[k] = 0.001
    r0, _, _ = R.leg_returns(
        px, 2.0, mat, settle, R.cum_nights(np.zeros(4000)), R.cum_nights(fee_n)
    )
    r1, f1, _ = R.leg_returns(px, 2.0, mat, settle, R.cum_nights(rate), R.cum_nights(fee_n))
    assert r1[1] < r0[1]
    assert f1[1] > 0


def test_walk_forward_is_past_only() -> None:
    """Changing returns of year Y and later does not change the cells held in year Y."""
    days = _weekdays(date(2012, 1, 2), 260 * 4)
    cal = F.make_calendar(days)
    n = cal.n
    rng = np.random.default_rng(1)
    r = rng.normal(0.3, 1.0, size=(1, n))
    slot = np.zeros(n, dtype=np.int64)
    fut = {
        root: F.make_base(
            root,
            r=rng.normal(size=n),
            has_mark=np.ones(n, dtype=bool),
            side=np.zeros(n),
            roll_unit=np.zeros(n),
            into=np.zeros((n, 1), dtype=np.int64),
            after=np.zeros((n, 1), dtype=np.int64),
            pre=np.zeros((0, n)),
            post=np.zeros((0, n)),
        )
        for root in R.FUT_ROOTS
    }
    me = F.month_end_sessions(cal)
    clocks = {"month_end": F.Clock(name="month_end", d=me, slot=np.full(len(me), -1))}
    mkt = R.Market(panel=_panel(r, slot), futures=fut)
    cells, _ = R.build_cells(clocks, mkt, n)
    held_a = F.select_year(cells, cal, 2015, F.PRIMARY_LAG, ())
    r2 = r.copy()
    r2[:, cal.year >= 2015] = rng.normal(-5, 3, size=int((cal.year >= 2015).sum()))
    mkt2 = R.Market(panel=_panel(r2, slot), futures=fut)
    cells2, _ = R.build_cells(clocks, mkt2, n)
    held_b = F.select_year(cells2, cal, 2015, F.PRIMARY_LAG, ())
    assert [h.cell.key for h in held_a] == [h.cell.key for h in held_b]
    assert [round(h.t, 10) for h in held_a] == [round(h.t, 10) for h in held_b]


def test_short_fees_on_net_short_only() -> None:
    """Fees are charged on the net short position held into each session."""
    n = 6
    panel = R.make_panel(
        ["A"],
        r=np.zeros((1, n)),
        has=np.ones((1, n), dtype=bool),
        fee=np.full((1, n), 0.1),
        side=np.zeros((1, n)),
        slot={s: np.zeros(n, dtype=np.int64) for s in R.CASH_SLOTS},
    )
    i = np.array([0, 0], dtype=np.int64)
    legs = F.LegEvents(
        base=i,
        kind=np.full(2, F.KIND_MM, dtype=np.int64),
        a=np.array([1, 2]),
        b=np.array([3, 4]),
        d=np.array([1, 2]),
        slot=np.full(2, -1),
        size=np.array([-1.0, 0.5]),
    )
    fee = R.short_fees(panel, legs, n)
    # held into 2: -1; into 3: -0.5; into 4: +0.5 (long, no fee)
    assert fee.tolist() == pytest.approx([0, 0, 0.1, 0.05, 0, 0])


def test_seal_guard_and_years() -> None:
    """guard() refuses 2025 rows; test years after 2024 are refused."""
    with pytest.raises(R.SealError):
        R.guard("x", [date(2024, 12, 31), date(2025, 1, 2)])
    R.guard("ok_test_input", [date(2024, 12, 31)])
    with pytest.raises(ValueError, match="test years"):
        R.check_years([2024, 2025])
    with pytest.raises(ValueError, match="test years"):
        R.check_years([2013])
    assert R.check_years([2019, 2014]) == (2014, 2019)


def test_frozen_hash_pinned() -> None:
    """The imported machine is the frozen Amendment 2 file."""
    assert hashlib.sha256(R.FROZEN_PATH.read_bytes()).hexdigest() == R.FROZEN_SHA256


def test_written_results_inside_seal() -> None:
    """Every input's latest loaded date in results.json is on or before 2024-12-31."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    latest = res["seal"]["latest_date_loaded"]
    assert latest
    assert all(v <= "2024-12-31" for v in latest.values())
    assert res["seal"]["max_latest"] <= "2024-12-31"
    assert max(res["config"]["test_years"]) <= 2024
