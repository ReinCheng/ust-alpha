"""Known-answer tests of the L0 batch-42 screen B (``run_b42b.py``, CLOCKWF-1).

Run: ``uv run --locked pytest research/signals/L0/claude/b42b -q``. Synthetic data only, except the
last test, which reads the written ``results.json`` seal record. The tests fix: windows end before
the event (time codes and the 1-minute price query), window P&L and costs, the walk-forward split
(only events that ended in earlier years train a year), the direction-specific net, netting, the
OPS-1 footprint, placebo calendars (off every real clock date, same count per year and weekday) and
the seal.
"""

import importlib.util
import json
import sys
from collections.abc import Sequence
from datetime import date, timedelta
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np
import pandas as pd
import pytest


def _load() -> ModuleType:
    path = Path(__file__).resolve().parent / "run_b42b.py"
    spec = importlib.util.spec_from_file_location("l0b42b_claude_run", path)
    if spec is None or spec.loader is None:
        msg = f"cannot load {path.name}"
        raise ImportError(msg)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = mod
    spec.loader.exec_module(mod)
    return mod


R = _load()
S = len(R.SLOTS)


def _weekdays(start: date, end: date) -> list[date]:
    out, d = [], start
    while d <= end:
        if d.weekday() < 5:
            out.append(d)
        d += timedelta(days=1)
    return out


def _base(
    n: int,
    *,
    r: Any = None,
    side: float = 0.1,
    roll_at: Sequence[int] = (),
    pre: Any = None,
    post: Any = None,
    name: str = "ZN",
) -> Any:
    r = np.zeros(n) if r is None else np.asarray(r, dtype=float)
    into = np.arange(n, dtype=np.int64)[:, None] * 0 + 7
    after = into.copy()
    roll = np.zeros(n)
    for i in roll_at:  # contract changes at the mark of i
        after[i:] = 8
        into[i + 1 :] = 8
        roll[i] = 2 * side
    return R.make_base(
        name,
        r=r,
        has_mark=np.ones(n, dtype=bool),
        side=np.full(n, side),
        roll_unit=roll,
        into=into,
        after=after,
        pre=np.zeros((S, n)) if pre is None else pre,
        post=np.zeros((S, n)) if post is None else post,
    )


def _clock(d: Any, slot_minute: int | None = None, name: str = "cpi") -> Any:
    d = np.asarray(d, dtype=np.int64)
    s = -1 if slot_minute is None else R.SLOT_OF[slot_minute]
    return R.Clock(name=name, d=d, slot=np.full(len(d), s, dtype=np.int64))


# ------------------------------------------------------------------ windows


def test_windows_end_before_the_event_and_start_after_it() -> None:
    """Windows end before the event and start after it."""
    clock = _clock([10, 20], 510)
    w1 = R.spans(clock, "W1", 40)
    w2 = R.spans(clock, "W2", 40)
    w3 = R.spans(clock, "W3", 40)
    w4 = R.spans(clock, "W4", 40)
    event_t = clock.d * R.DAY + 510
    assert (w1.exit_t < event_t).all()
    assert (w2.exit_t == event_t - 1).all()  # one minute before the release
    assert (w2.entry_t == (clock.d - 1) * R.DAY + R.MARK_MIN).all()
    assert (w3.entry_t == event_t + 1).all()  # one minute after
    assert (w3.exit_t == clock.d * R.DAY + R.MARK_MIN).all()
    assert (w4.entry_t > event_t).all()
    assert (w4.b == clock.d + 2).all()
    assert (w1.a == clock.d - 3).all()
    assert (w1.b == clock.d - 1).all()


def test_untimed_clock_w2_is_mark_to_mark_and_w3_undefined() -> None:
    """Untimed clock w2 is mark to mark and w3 undefined."""
    clock = _clock([10])
    w2 = R.spans(clock, "W2", 40)
    assert w2.kind == R.KIND_MM
    assert (w2.a == 9).all()
    assert (w2.b == 10).all()
    assert R.spans(clock, "W3", 40) is None


def test_slot_query_takes_prices_strictly_around_the_minute(tmp_path: Path) -> None:
    """Slot query takes prices strictly around the minute."""
    day = date(2015, 3, 13)
    ny = pd.date_range(f"{day} 08:00", f"{day} 09:00", freq="1min", tz="America/New_York")
    close = np.arange(len(ny), dtype=float)  # close = minutes after 08:00
    part = tmp_path / "root=XX" / "year=2015"
    part.mkdir(parents=True)
    pd.DataFrame(
        {
            "ts": ny.tz_convert("UTC"),
            "session_date": pd.Timestamp(day),
            "instrument_id": np.uint32(5),
            "close": close,
        }
    ).to_parquet(part / "p.parquet")
    out = R.slot_prices(tmp_path / "root=XX", "ts")
    row = out.loc[out["slot"].eq(510)].iloc[0]
    assert row["pre_px"] == 28.0  # bar starting 08:28 closes at 08:29: last price before 08:30
    assert row["post_px"] == 30.0  # bar starting 08:30 closes at 08:31
    late = out.loc[out["slot"].eq(540)].iloc[0]
    assert late["pre_px"] == 58.0
    assert late["post_px"] == 60.0


def test_leg_stats_known_answers_and_roll_cost() -> None:
    """Leg stats known answers and roll cost."""
    n = 20
    r = np.arange(n, dtype=float)
    pre = np.zeros((S, n))
    post = np.zeros((S, n))
    pre[R.SLOT_OF[510], 10] = 1.5
    post[R.SLOT_OF[510], 10] = -0.25
    base = _base(n, r=r, side=0.1, roll_at=[8], pre=pre, post=post)
    clock = _clock([10], 510)
    g, c, v = R.leg_stats(base, R.spans(clock, "W1", n))  # marks 7 -> 9: r[8] + r[9]
    assert g[0] == pytest.approx(17.0)
    assert c[0] == pytest.approx(0.1 + 0.1 + 0.2)  # entry, exit, roll at interior mark 8
    assert v[0]
    g, c, _ = R.leg_stats(base, R.spans(clock, "W4", n))  # 10 -> 12, no roll inside
    assert g[0] == pytest.approx(23.0)
    assert c[0] == pytest.approx(0.2)
    g, c, _ = R.leg_stats(base, R.spans(clock, "W2", n))
    assert g[0] == pytest.approx(1.5)
    g, c, _ = R.leg_stats(base, R.spans(clock, "W3", n))
    assert g[0] == pytest.approx(-0.25)
    base_nan = _base(n, r=np.where(np.arange(n) == 8, np.nan, r))
    assert not R.leg_stats(base_nan, R.spans(clock, "W1", n))[2][0]
    edge = R.leg_stats(base, R.spans(_clock([1]), "W1", n))
    assert not edge[2][0]  # D-3 before the data


# ------------------------------------------------------------------ walk-forward


def _cal(y0: int = 2010, y1: int = 2016) -> Any:
    return R.make_calendar(_weekdays(date(y0, 1, 1), date(y1, 12, 31)))


def _cell(
    cal: Any,
    d: Any,
    gross: Any,
    *,
    cost: float = 0.0,
    window: str = "W4",
    clock: str = "cpi",
    timed: bool = False,
) -> Any:
    sp = R.spans(_clock(d, 510 if timed else None, clock), window, cal.n)
    gross = np.asarray(gross, dtype=float)
    return R.Cell(
        clock=clock,
        window=window,
        instrument="ZN",
        sp=sp,
        gross=gross,
        cost=np.full(len(gross), cost),
        valid=sp.ok.copy(),
    )


def test_walk_forward_trains_only_on_events_that_ended_before_the_year() -> None:
    """Walk forward trains only on events that ended before the year."""
    cal = _cal()
    d = np.arange(5, cal.n - 5, 5)
    rng = np.random.default_rng(0)
    gross = rng.normal(0, 1, len(d))
    future = cal.year[d] == 2015
    gross[future] += 10.0  # a huge effect that exists only in 2015
    cell = _cell(cal, d, gross)
    assert R.select_year([cell], cal, 2015) == []  # 2015 itself is never in its own training
    held = R.select_year([cell], cal, 2016)
    assert len(held) == 1
    assert held[0].sign == 1
    exit_year = cal.year[cell.sp.exit_session]
    first_2016 = int(np.flatnonzero(cal.year == 2016)[0])
    assert (cell.sp.exit_session[exit_year < 2016] < first_2016).all()
    assert held[0].n_train == int((exit_year < 2016).sum())
    entry_year = cal.year[cell.sp.entry_session]
    assert (entry_year[held[0].test] == 2016).all()


def test_an_event_that_exits_in_the_test_year_does_not_train_it() -> None:
    """An event that exits in the test year does not train it."""
    cal = _cal(2012, 2014)
    last_2012 = int(np.flatnonzero(cal.year == 2012)[-1])
    d = np.r_[np.arange(5, last_2012 - 5, 6), last_2012]  # W4 of the last: exits in 2013
    gross = np.ones(len(d))
    gross[::2] = 2.0
    cell = _cell(cal, d, gross)
    held = R.select_year([cell], cal, 2013)
    assert held
    assert held[0].n_train == len(d) - 1


def test_direction_net_charges_cost_to_shorts_and_halves_rule() -> None:
    """Direction net charges cost to shorts and halves rule."""
    cost = np.full(100, 0.5)
    sign, t, _, agree = R.train_screen(np.zeros(100) + 1e-9, cost)
    assert t < 0
    assert not agree  # a cost-only series is never a significant short
    g = -np.r_[np.full(50, 2.0), np.full(50, 3.0)] + np.tile([0.1, -0.1], 50)
    sign, t, _, agree = R.train_screen(g, cost)
    assert sign == -1
    assert t > 2.5
    assert agree
    flip = np.r_[np.full(50, 2.0), np.full(50, -0.1)] + np.tile([0.1, -0.1], 50)
    assert not R.train_screen(flip, np.zeros(100))[3]  # second half has the wrong sign


def test_one_cell_per_clock_highest_t_and_weight_cap() -> None:
    """One cell per clock highest t and weight cap."""
    cal = _cal()
    d = np.arange(5, cal.n - 5, 5)
    rng = np.random.default_rng(1)
    weak = _cell(cal, d, rng.normal(0.4, 1, len(d)), window="W4")
    strong = _cell(cal, d, rng.normal(1.0, 1, len(d)), window="W1")
    other = _cell(cal, d, rng.normal(0.02, 0.01, len(d)), window="W4", clock="ppi")
    held = R.select_year([weak, strong, other], cal, 2016)
    keys = [h.cell.key for h in held]
    assert keys == ["cpi/W1/ZN", "ppi/W4/ZN"]
    assert held[1].weight == pytest.approx(1.0)  # 1/sd would be ~100 units: capped at one unit
    assert held[0].weight == pytest.approx(1.0 / held[0].sd)


def test_max_concurrency() -> None:
    """Max concurrency."""
    e = np.array([0, 5, 9, 20])
    x = np.array([10, 12, 11, 25])
    assert R.max_concurrency(e, x) == 3
    assert R.max_concurrency(np.array([0, 10]), np.array([10, 20])) == 1


# ------------------------------------------------------------------ book


def test_netting_same_instrument_same_minute() -> None:
    """Netting same instrument same minute."""
    n = 20
    base = _base(n, r=np.ones(n), side=0.1)
    bases = [base if b == "ZN" else _base(n, name=b) for b in R.BASES]
    cal = R.make_calendar(_weekdays(date(2015, 1, 5), date(2015, 1, 30)))
    a = _cell(cal, [10], [2.0], window="W1")  # marks 7 -> 9
    b = _cell(cal, [10], [1.0], window="W2", clock="month_end")  # untimed: marks 9 -> 10
    held = [
        R.Held(cell=c, year=2015, sign=1, t=3.0, n_train=40, sd=1.0, conc=1, weight=1.0,
               test=np.array([True]))
        for c in (a, b)
    ]  # fmt: skip
    gross, cost = R.ledger(bases, R.book_legs(held), n)
    assert gross.sum() == pytest.approx(3.0)  # r[8] + r[9] + r[10]
    assert cost.sum() == pytest.approx(0.2)  # exit at 9 and entry at 9 net: one entry, one exit
    assert cost[9] == 0.0
    gross, cost = R.ledger(bases, R.book_legs(held, frozenset({"month_end"})), n)
    assert cost.sum() == pytest.approx(0.2)
    assert gross.sum() == pytest.approx(2.0)


def test_ops_footprint_overlap() -> None:
    """Ops footprint overlap."""
    fp = [((19 - 1) * R.DAY + R.MARK_MIN, 19 * R.DAY + 840)]  # op on session 19, 14:00 close
    w4 = R.spans(_clock([10, 17, 20], 510), "W4", 40)  # 17: marks 17 -> 19 spans the op
    assert R.ops_excluded(w4, fp).tolist() == [False, True, False]
    w3 = R.spans(_clock([18, 19], 840), "W3", 40)  # 19: 14:01 -> 15:00, after the close
    assert R.ops_excluded(w3, fp).tolist() == [False, False]
    w1 = R.spans(_clock([10, 21], 510), "W1", 40)  # 21: marks 18 -> 20 spans the op
    assert R.ops_excluded(w1, fp).tolist() == [False, True]


# ------------------------------------------------------------------ placebo and seal


def test_placebo_dates_avoid_real_dates_and_keep_year_weekday_counts() -> None:
    """Placebo dates avoid real dates and keep year weekday counts."""
    cal = _cal(2012, 2014)
    me = R.month_end_sessions(cal)
    real = {
        "month_end": R.Clock(name="month_end", d=me, slot=np.full(len(me), -1)),
        "cpi": _clock(np.arange(12, cal.n - 5, 21), 510),
    }
    used = set(me.tolist()) | set(real["cpi"].d.tolist())
    for seed in range(5):
        fake, short = R.placebo_clocks(real, cal, np.random.default_rng(seed))
        assert short == 0
        for name, c in real.items():
            f = fake[name]
            assert not set(f.d.tolist()) & used
            assert len(set(f.d.tolist())) == len(f.d)
            key = lambda idx: sorted(zip(cal.year[idx], cal.weekday[idx], strict=True))  # noqa: E731
            assert key(f.d) == key(c.d)
            for y in np.unique(cal.year[c.d]):
                assert sorted(f.slot[cal.year[f.d] == y]) == sorted(c.slot[cal.year[c.d] == y])


def test_calendar_clocks() -> None:
    """Calendar clocks."""
    cal = _cal(2015, 2015)
    me = R.month_end_sessions(cal)
    assert [cal.days[i] for i in me][:2] == [date(2015, 1, 30), date(2015, 2, 27)]
    assert cal.days[R.quarter_end_sessions(cal)[0]] == date(2015, 3, 31)
    c15 = R.coupon15_sessions(cal)
    assert cal.days[c15[1]] == date(2015, 2, 16)  # the 15th is a Sunday
    assert R._hhmm("01:00 PM") == 780
    assert R._hhmm("11:30 AM") == 690
    assert R._hhmm("08:30") == 510


def test_guard_raises_on_sealed_dates() -> None:
    """Guard raises on sealed dates."""
    R.guard("unit-test", [date(2024, 12, 31)])
    assert R.LOADED["unit-test"] == "2024-12-31"
    with pytest.raises(R.SealError):
        R.guard("unit-test", [date(2024, 6, 1), date(2025, 1, 1)])


def test_written_results_respect_the_seal() -> None:
    """Written results respect the seal."""
    path = Path(__file__).resolve().parent / "results.json"
    if not path.is_file():
        pytest.skip("results.json not written yet")
    res = json.loads(path.read_text())
    latest = res["seal"]["latest_date_loaded"]
    assert latest
    assert max(latest.values()) < "2025-01-01"
    assert res["data"]["last_session"] <= "2024-12-31"
