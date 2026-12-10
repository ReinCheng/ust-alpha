"""Tests of the CLOCKCASH-1 screen I runner (synthetic data; the seal test also reads the output).

Run from the repository root::

    uv run --locked pytest research/signals/L0/claude/b45i/test_run_b45i.py
"""

import importlib.util
import json
import sys
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pytest

HERE = Path(__file__).resolve().parent


def _load(path: Path, name: str) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load(HERE / "run_b45i.py", "run_b45i_test")
F = R.FROZEN


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _cal() -> Any:
    return F.make_calendar(_weekdays(date(2011, 7, 1), date(2016, 12, 31)))


def _base(name: str, r: np.ndarray, side: float = 0.1) -> Any:
    n = len(r)
    code = np.zeros((n, 1), dtype=np.int64)
    return F.make_base(
        name,
        r=r,
        has_mark=np.ones(n, dtype=bool),
        side=np.full(n, side),
        roll_unit=np.zeros(n),
        into=code,
        after=code.copy(),
        pre=np.zeros((0, n)),
        post=np.zeros((0, n)),
    )


def _bases(n: int, seed: int = 0) -> dict[str, Any]:
    rng = np.random.default_rng(seed)
    return {b: _base(b, rng.normal(0.0, 1.0, n)) for b in R.BASES}


def _monthly_clock(cal: Any, name: str = "month_end") -> Any:
    d = F.month_end_sessions(cal)
    return F.Clock(name=name, d=d, slot=np.full(len(d), -1, dtype=np.int64))


# ------------------------------------------------------------------ frozen machine and seal


def test_frozen_machine_is_the_hashed_file() -> None:
    """The machine imported is the frozen file with the asserted sha256."""
    assert R.FROZEN_SHA256.startswith("8a0b623d")
    assert R.load_frozen().code_hash() == R.FROZEN_SHA256


def test_guard_refuses_any_row_after_2024() -> None:
    """The seal guard raises on a row dated 2025 or later."""
    R.guard("synthetic_ok", [date(2024, 12, 31)])
    with pytest.raises(F.SealError):
        R.guard("synthetic_late", [date(2024, 12, 31), date(2025, 1, 2)])
    assert date(2024, 12, 31) == R.SEAL_END
    assert max(R.TEST_YEARS) == 2024


def test_written_results_stay_inside_the_seal() -> None:
    """Every input of the written run ends by 2024-12-31; trial rows are finite."""
    path = HERE / "results.json"
    if not path.exists():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    seal = res["seal"]
    assert seal["last_readable"] == "2024-12-31"
    assert max(seal["latest_date_loaded"].values()) <= "2024-12-31"
    assert res["data"]["last_session"] <= "2024-12-31"
    rows = [json.loads(x) for x in (HERE / "trials.jsonl").read_text().splitlines()]
    assert {r["sample"] for r in rows} == {"development", "validation"}
    assert all(r["status"] == "ok" and np.isfinite(r["value"]) for r in rows)
    assert {r["candidate_id"] for r in rows} == {"CLOCKCASH-1/H1/b45i"}
    assert {r["run_id"] for r in rows} == {"claude-r0-20261209"}


# ------------------------------------------------------------------ windows


@pytest.mark.parametrize("window", ["W1", "W2", "W4", "W5"])
def test_window_return_uses_only_marks_between_entry_and_exit(window: str) -> None:
    """A window's return is the sum of marks in (entry, exit] and nothing else."""
    cal = _cal()
    clock = _monthly_clock(cal)
    sp = R.cash_spans(clock, window, cal.n)
    lo, hi = R.WINDOWS[window]
    assert (sp.a == clock.d + lo).all()
    assert (sp.b == clock.d + hi).all()
    assert (sp.b > sp.a).all()
    rng = np.random.default_rng(1)
    r = rng.normal(0, 1, cal.n)
    g0, _, v0 = F.leg_stats(_base("X", r), sp)
    k = 20  # one event: change every return outside (a, b]
    a, b = int(sp.a[k]), int(sp.b[k])
    r2 = r.copy()
    r2[: a + 1] += 50.0
    r2[b + 1 :] -= 50.0
    g1, _, _ = F.leg_stats(_base("X", r2), sp)
    assert v0[k]
    assert g1[k] == pytest.approx(g0[k])
    assert g0[k] == pytest.approx(r[a + 1 : b + 1].sum())


def test_windows_end_where_the_card_says() -> None:
    """W1, W2, W4, W5 are the card's session offsets; W1 ends before D."""
    assert R.WINDOWS == {"W1": (-3, -1), "W2": (-1, 0), "W4": (0, 2), "W5": (2, 5)}
    cal = _cal()
    sp = R.cash_spans(_monthly_clock(cal), "W1", cal.n)
    assert (sp.b < sp.d).all()  # W1 is closed before the event session


def test_instruments_are_dv01_neutral_with_one_unit_of_risk() -> None:
    """Every instrument nets to zero DV01 with one unit of absolute DV01."""
    assert len(R.INSTRUMENTS) == 12
    for legs in R.INSTRUMENTS.values():
        assert sum(f for _, f in legs) == pytest.approx(0.0)
        assert sum(abs(f) for _, f in legs) == pytest.approx(1.0)
    assert R.INSTRUMENTS["BASIS30"] == (("OTR30", 0.5), ("UB", -0.5))
    fly = dict(R.INSTRUMENTS["FLY2s5s10s"])
    assert fly["OTR5"] == pytest.approx(-2 * fly["OTR2"])


# ------------------------------------------------------------------ walk-forward


def test_walk_forward_uses_only_events_that_ended_before_the_test_year() -> None:
    """Returns dated in or after the test year never change its selection."""
    cal = _cal()
    c15 = F.coupon15_sessions(cal)
    clocks = {
        "month_end": _monthly_clock(cal),
        "coupon15": F.Clock(name="coupon15", d=c15, slot=np.full(len(c15), -1, dtype=np.int64)),
    }
    n = cal.n
    rng = np.random.default_rng(3)
    bases = {b: _base(b, rng.normal(0.02, 0.3, n), side=0.0) for b in R.BASES}
    # a strong month-end effect on OTR10 so that some cell is held
    me = clocks["month_end"].d
    bases["OTR10"] = _base("OTR10", np.where(np.isin(np.arange(n), me), 1.0, 0.0), side=0.0)
    fees = {b: np.zeros(n) for b in R.BASES}
    cells = R.build_cells(clocks, bases, fees, n)
    year = 2015
    held = R.select_year(cells, cal, year, F.PRIMARY_LAG, [])
    assert held
    # scramble every return dated on or after 1 January of the test year
    late = cal.year >= year
    noisy = {
        b: _base(b, np.where(late, rng.normal(0, 5, n), x.r), side=0.0) for b, x in bases.items()
    }
    held2 = R.select_year(R.build_cells(clocks, noisy, fees, n), cal, year, F.PRIMARY_LAG, [])
    assert [(h.cell.key, h.sign, round(h.t, 9)) for h in held] == [
        (h.cell.key, h.sign, round(h.t, 9)) for h in held2
    ]


def test_training_sign_and_fee_follow_the_frozen_direction() -> None:
    """The fee charged in training falls on the legs short under the training sign."""
    cal = _cal()
    clock = _monthly_clock(cal)
    n = cal.n
    bases = {b: _base(b, np.zeros(n), side=0.0) for b in R.BASES}
    bases["OTR2"] = _base("OTR2", np.where(np.isin(np.arange(n), clock.d), -1.0, 0.0), side=0.0)
    fees = {b: np.zeros(n) for b in R.BASES}
    fees["OFF2"] = np.full(n, 0.01)
    cells = R.build_cells({"month_end": clock}, bases, fees, n)
    cc = next(c for c in cells if c.cell.key == "month_end/W2/OTRvOFF2")
    assert R.training_sign(cc.cell, cal, 2015) == -1  # short OTR2, long OFF2: no fee on OFF2
    assert cc.fee_neg.max() == 0.0
    assert cc.fee_pos.max() == pytest.approx(0.5 * 0.01)  # +1: OFF2 is the short leg


# ------------------------------------------------------------------ book


def test_fee_is_charged_on_short_legs_only_while_held() -> None:
    """The SOMA fee is paid by short legs on sessions a+1..b only."""
    n = 12
    legs = F.LegEvents(
        base=np.array([R.BASE_INDEX["OTR10"], R.BASE_INDEX["OFF10"]], dtype=np.int64),
        kind=np.zeros(2, dtype=np.int64),
        a=np.array([2, 2], dtype=np.int64),
        b=np.array([5, 5], dtype=np.int64),
        d=np.array([3, 3], dtype=np.int64),
        slot=np.full(2, -1, dtype=np.int64),
        size=np.array([0.5, -0.5]),
    )
    fees = {b: np.zeros(n) for b in R.BASES}
    fees["OTR10"] = np.ones(n)
    fees["OFF10"] = np.full(n, 2.0)
    out = R.fee_ledger(legs, fees, n)
    expect = np.zeros(n)
    expect[3:6] = 0.5 * 2.0
    assert out == pytest.approx(expect)


def test_book_legs_carry_sign_weight_and_leg_share() -> None:
    """Book legs are sign x weight x leg share for each traded event."""
    cal = _cal()
    clock = _monthly_clock(cal)
    n = cal.n
    bases = {b: _base(b, np.zeros(n)) for b in R.BASES}
    cells = R.build_cells({"month_end": clock}, bases, {b: np.zeros(n) for b in R.BASES}, n)
    cc = next(c for c in cells if c.cell.key == "month_end/W4/FLY5s10s30s")
    test = np.zeros(len(clock.d), dtype=bool)
    test[30:33] = True
    h = F.Held(
        cell=cc.cell,
        year=2015,
        sign=-1,
        t=3.0,
        n_train=40,
        sd=1.0,
        conc=1,
        weight=0.5,
        test=test,
    )
    legs = R.book_legs([h])
    sizes = {R.BASES[int(b)]: float(s) for b, s in zip(legs.base, legs.size, strict=True)}
    assert sizes == {"OTR5": -0.125, "OTR10": 0.25, "OTR30": -0.125}
    assert len(legs.base) == 9


# ------------------------------------------------------------------ cash data rules


def test_on_the_run_switches_at_the_first_price_date() -> None:
    """On-the-run changes at the new issue's first price; off-the-run is the one before."""
    days = _weekdays(date(2020, 1, 1), date(2020, 1, 31))
    issues = ["A", "B", "C"]
    first = {"A": date(2019, 6, 3), "B": date(2020, 1, 10), "C": date(2020, 1, 24)}
    otr, off = R.identity_paths(issues, first, days)
    pos = {d: i for i, d in enumerate(days)}
    assert otr[pos[date(2020, 1, 9)]] == "A"
    assert off[pos[date(2020, 1, 9)]] is None
    assert otr[pos[date(2020, 1, 10)]] == "B"
    assert off[pos[date(2020, 1, 10)]] == "A"
    assert otr[pos[date(2020, 1, 24)]] == "C"
    assert off[pos[date(2020, 1, 31)]] == "B"


def test_cash_base_rolls_into_the_new_issue_and_charges_two_orders() -> None:
    """A switch rolls into the new issue at the mark with two cash orders."""
    n = 6
    ids = ["A", "A", "A", "B", "B", "B"]
    ret = {"A": np.arange(n, dtype=float), "B": 10 + np.arange(n, dtype=float)}
    usable = {"A": np.ones(n, dtype=bool), "B": np.ones(n, dtype=bool)}
    fee = {"A": np.full(n, 0.1), "B": np.full(n, 0.2)}
    bucket = {"A": np.full(n, 10, dtype=np.int64), "B": np.full(n, 10, dtype=np.int64)}
    base, fee_short, cen = R.cash_base(
        "OTR10",
        ids,
        ret=ret,
        usable=usable,
        fee=fee,
        bucket=bucket,
        codes={},
        side_of={10: 0.3},
    )
    assert cen["switches"] == 1
    assert base.r[3] == 3.0  # the return into the switch session is the old issue's
    assert base.r[4] == 14.0
    assert base.into[3, 0] != base.after[3, 0]
    assert base.roll_unit[3] == pytest.approx(0.6)
    assert base.roll_unit.sum() == pytest.approx(0.6)
    assert fee_short[3] == pytest.approx(0.1)
    assert fee_short[4] == pytest.approx(0.2)


def test_issue_return_is_price_change_plus_coupons_less_financing_per_dv01() -> None:
    """Cash return = total change less financing, per previous DV01."""
    n = 4
    m = R.IssueMarks(
        total=np.array([101.0, 101.5, 101.5, 104.0]),
        dirty=np.array([101.0, 101.5, 101.5, 101.0]),
        dv01=np.array([0.05, 0.05, 0.05, 0.05]),
        bucket=np.full(n, 5, dtype=np.int64),
    )
    gc = np.array([0.0, 0.0001, 0.0002, 0.0])
    r, fee = R.issue_return(m, gc, np.array([0.0, 0.0, 1e-5, 0.0]))
    assert np.isnan(r[0])
    assert r[1] == pytest.approx((0.5 - 101.0 * 0.0001) / 0.05)
    assert r[2] == pytest.approx((0.0 - 101.5 * 0.0002) / 0.05)
    assert r[3] == pytest.approx(2.5 / 0.05)  # a coupon paid: total keeps it, no price jump
    assert fee[2] == pytest.approx(1e-5 * 101.5 / 0.05)
    assert fee[3] == 0.0
